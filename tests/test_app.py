"""The app (elevendash app): its guard against other websites, importing logs from files, notes and settings.
Runs a real server on a free port with generated logs; no browser and no Quest needed."""
import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elevendash import app, logstore, sample, workspace  # noqa: E402


class AppServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.src = os.path.join(cls.tmp.name, 'from-headset')
        os.makedirs(cls.src)
        cls.names = sample.write_logs(cls.src)
        cls.ws = workspace.init(os.path.join(cls.tmp.name, 'ws'))
        cls.app = app.App(cls.ws, port=0, idle_exit=0, open_browser=False).bind()
        cls.port = cls.app.port
        cls.thread = threading.Thread(target=cls.app.serve, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.app.server.shutdown()
        cls.thread.join(10)
        cls.tmp.cleanup()

    def call(self, method, path, body=None, key=True, host=None, headers=None, raw=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        h = {'Host': host or f'127.0.0.1:{self.port}'}
        if key:
            h['X-Elevendash'] = self.app.token
        if body is not None:
            raw = json.dumps(body).encode('utf-8')
            h['Content-Type'] = 'application/json'
        h.update(headers or {})
        c.request(method, path, body=raw, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data.decode('utf-8'))
        except ValueError:
            return r.status, data.decode('utf-8')

    def wait(self):
        """Until the job is done and the logs it copied in are compressed (that runs after it, in the background)."""
        for _ in range(600):
            code, s = self.call('GET', '/api/status')
            if not s['busy'] and not s['packing']:
                return s
            time.sleep(0.5)
        self.fail('the job did not finish')

    def upload(self, name):
        with open(os.path.join(self.src, name), 'rb') as f:
            return self.call('POST', '/api/upload?name=' + name, raw=f.read())

    def test_1_guard(self):
        self.assertEqual(self.call('GET', '/api/hello', key=False)[0], 200)
        self.assertEqual(self.call('GET', '/api/status', key=False)[0], 403)
        self.assertEqual(self.call('GET', '/api/status', headers={'X-Elevendash': 'wrong'}, key=False)[0], 403)
        self.assertEqual(self.call('GET', '/', host='attacker.example:%d' % self.port)[0], 403)
        self.assertEqual(self.call('GET', '/api/status', headers={'Origin': 'https://attacker.example'})[0], 403)
        code, s = self.call('GET', '/api/status')
        self.assertEqual(code, 200)
        self.assertFalse(s['built'])
        self.assertEqual(s['logs'], 0)

    def test_2_welcome(self):
        code, html = self.call('GET', '/', key=False)
        self.assertEqual(code, 200)
        self.assertIn('ed-welcome', html)
        self.assertIn(self.app.token, html)        # the page carries its key; other sites cannot read it
        # its own look and language switches, a tab icon, and an address box named in the page's language
        for bit in ('id="ed-w-theme"', 'id="ed-w-lang"', 'rel="icon"', 'aria-labelledby="ed-guide-quest-name"'):
            self.assertIn(bit, html)
        self.assertNotIn('Quest address · ', html)

    def test_3_no_quest(self):
        code, s = self.call('POST', '/api/import', {'source': 'quest'})
        self.assertEqual(code, 202)
        s = self.wait()
        self.assertEqual(s['result']['code'], 'need_quest')
        # the ball machine and the trainer also need the Quest's address, and say so
        code, v = self.call('GET', '/api/machine')
        self.assertEqual((code, v['items'], v['quest'], v['undo']), (200, [], False, ''))
        code, v = self.call('POST', '/api/machine', {'action': 'put'})
        self.assertEqual(code, 400)
        self.assertIn('No Quest address', v['error'])
        self.assertEqual(self.call('POST', '/api/machine', {'action': 'delete'})[0], 400)
        # changes: shown only on a file read, and written only with both files' sha256 the preview gave
        code, v = self.call('POST', '/api/machine', {'action': 'edit', 'changes': [{'do': 'remove', 'key': 'ABCDEF'}]})
        self.assertEqual(code, 400)
        self.assertIn('Read the Quest first', v['error'])
        for bad in ({'changes': 'x'}, {'changes': [{}] * 501}, {'changes': [], 'base': 'a' * 64},
                    {'changes': [], 'base': 'a' * 64, 'result': 'short'}, {'changes': [], 'result': 'a' * 64}):
            code, v = self.call('POST', '/api/machine', dict(bad, action='edit'))
            self.assertEqual(code, 400, bad)
            self.assertIn('changes must be a list', v['error'])
        for bad in ('steady', [1], ['x' * 41], ['a'] * 51):
            code, v = self.call('POST', '/api/machine', {'action': 'put', 'items': bad})
            self.assertEqual((code, v['error']), (400, 'items must be a list of plan item keys'))
        self.assertEqual(self.call('POST', '/api/live', {'on': True})[0], 400)
        self.assertEqual(self.call('POST', '/api/live', {'on': 'yes'})[0], 400)
        code, v = self.call('GET', '/api/live?since=x')
        self.assertEqual((code, v['on'], v['tips']), (200, False, []))

    def test_4_bad_names(self):
        code, s = self.call('POST', '/api/upload?name=..%5Cevil.log', raw=b'x')
        self.assertEqual(code, 400)
        code, s = self.call('POST', '/api/upload?name=notes.txt', raw=b'x')
        self.assertEqual(code, 400)
        self.assertEqual(self.call('POST', '/api/import', {'source': 'elsewhere'})[0], 400)
        # a name with a newline after it, a negative length, a key with letters outside ASCII: refused, not stuck
        self.assertEqual(self.call('POST', '/api/upload?name=ALL-01.05.2026.6.30.00.PM.log%0A', raw=b'x')[0], 400)
        self.assertEqual(self.call('POST', '/api/settings', headers={'Content-Length': '-1'})[0], 400)
        self.assertEqual(self.call('GET', '/api/status', key=False, headers={'X-Elevendash': 'café'})[0], 403)

    def test_4b_a_refusal_keeps_its_reason(self):
        """A file is refused by its name, before it has come in. The bar still gets the reason, not a cut connection."""
        with socket.create_connection(('127.0.0.1', self.port), timeout=20) as c:
            c.sendall(f'POST /api/upload?name=notes.txt HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n'
                      f'X-Elevendash: {self.app.token}\r\nContent-Length: 200000\r\n\r\n'.encode('ascii'))
            time.sleep(0.3)                     # the answer is out, the file is not in yet
            c.sendall(b'x' * 200_000)
            time.sleep(0.1)
            with c.makefile('rb') as f:
                answer = f.read().decode('utf-8')
        self.assertIn('400', answer.split('\r\n')[0])
        self.assertIn('not a game log name', answer)

    def test_5_import_files(self):
        for name in self.names:
            self.assertEqual(self.upload(name)[0], 200)
        self.assertEqual(self.call('POST', '/api/import', {'source': 'files'})[0], 202)
        s = self.wait()
        self.assertTrue(s['result']['ok'], s['lines'])
        self.assertTrue(s['result']['changed'])
        self.assertEqual(s['result']['new'], len(self.names))
        self.assertTrue(s['result']['headline'][0].startswith('SESSION'))
        self.assertTrue(s['built'])
        self.assertEqual(s['logs'], len(self.names))
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, app.INCOMING)))
        code, html = self.call('GET', '/', key=False)
        self.assertIn('id="ed-app"', html)
        self.assertIn('id="dash-root"', html)
        self.assertLess(html.index('__elevendashApp'), html.index('window.__elevendash.start()'))
        # the same files again: nothing new, nothing rebuilt
        self.upload(self.names[0])
        self.call('POST', '/api/import', {'source': 'files'})
        s = self.wait()
        self.assertEqual(s['result']['code'], 'nothing')

    def test_6_notes(self):
        self.assertEqual(self.call('GET', '/api/notes')[1], {})
        notes = {'2026-01-29 15:00:00': {'text': 'Long backhand returns', 'at': '2026-01-29T16:00:00'},
                 'empty': {'text': '   '}, 'junk': 5,
                 'journal|2026-01-29|equipment|k1': {'text': 'New rubber', 'at': '2026-01-29T16:05:00'}}      # a journal entry
        self.assertEqual(self.call('PATCH', '/api/notes', notes)[0], 200)
        got = self.call('GET', '/api/notes')[1]
        self.assertEqual(list(got), ['2026-01-29 15:00:00', 'journal|2026-01-29|equipment|k1'])
        self.assertEqual(got['journal|2026-01-29|equipment|k1']['text'], 'New rubber')
        self.assertEqual(got['2026-01-29 15:00:00']['text'], 'Long backhand returns')
        self.assertTrue(os.path.isfile(os.path.join(self.ws.root, app.NOTES)))
        # another page writes one note and removes one: the note it does not name stays
        self.assertEqual(self.call('PATCH', '/api/notes', {'goal|k2': {'text': 'Ten rallies', 'at': ''}, '2026-01-29 15:00:00': None})[0], 200)
        self.assertEqual(list(self.call('GET', '/api/notes')[1]), ['journal|2026-01-29|equipment|k1', 'goal|k2'])

    def test_6b_a_save_cut_short_and_a_damaged_file(self):
        """Neither costs you a note: the save is refused, and the file stays as it was."""
        path = os.path.join(self.ws.root, app.NOTES)

        def on_disk():
            with open(path, 'rb') as f:
                return f.read()
        self.assertEqual(self.call('PATCH', '/api/notes', {'2026-01-29 15:00:00': {'text': 'Long backhand returns', 'at': ''}})[0], 200)
        was = on_disk()
        with socket.create_connection(('127.0.0.1', self.port), timeout=20) as c:      # the page goes away between a save's headers and its body
            c.sendall(f'PATCH /api/notes HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n'
                      f'X-Elevendash: {self.app.token}\r\nContent-Length: 900\r\n\r\n'.encode('ascii'))
            c.shutdown(socket.SHUT_WR)
            with c.makefile('rb') as f:
                self.assertIn(b'400', f.readline())
        self.assertEqual(on_disk(), was)
        with open(path, 'wb') as f:
            f.write(was[:-9])
        self.assertEqual(self.call('PATCH', '/api/notes', {'goal|k3': {'text': 'One more', 'at': ''}})[0], 400)
        self.assertEqual(on_disk(), was[:-9])
        os.remove(path)

    def test_6c_saves_and_reads_at_the_same_moment(self):
        """Two tabs, or the phone and the computer: every note is there in the end, and no save or read is refused."""
        got = []

        def busy(n):
            for k in range(6):
                got.append(self.call('PATCH', '/api/notes', {f'{n}.{k}': {'text': f'{n} ' * 400, 'at': ''}})[0])
                got.append(self.call('GET', '/api/notes')[0])
        crowd = [threading.Thread(target=busy, args=(n,)) for n in range(8)]
        for t in crowd:
            t.start()
        for t in crowd:
            t.join()
        self.assertEqual(got, [200] * (2 * 6 * 8))
        self.assertLessEqual({f'{n}.{k}' for n in range(8) for k in range(6)}, set(self.call('GET', '/api/notes')[1]))

    def test_7_settings(self):
        self.assertEqual(self.call('POST', '/api/settings', {'hand': 'both'})[0], 400)
        self.assertEqual(self.call('POST', '/api/settings', {'quest': 'not a host!'})[0], 400)
        code, s = self.call('POST', '/api/settings', {'quest': 'http://192.168.1.20/'})
        self.assertEqual(code, 200)
        self.assertEqual(s['quest'], '192.168.1.20:8090')
        self.assertIsNone(s['started'])
        # how often the trainer looks at the Quest's log: one of the choices, kept, nothing rebuilt
        self.assertEqual(s['settings']['trainer_every'], '10')
        for bad in ('7', 30, ''):
            self.assertEqual(self.call('POST', '/api/settings', {'trainer_every': bad})[0], 400)
        code, s = self.call('POST', '/api/settings', {'trainer_every': '30'})
        self.assertEqual((code, s['settings']['trainer_every'], s['started']), (200, '30', None))
        self.assertEqual(self.app.trainer.every(), 30.0)
        self.call('POST', '/api/settings', {'trainer_every': '10'})

    def test_8_second_start_finds_the_first(self):
        self.assertEqual(app.running_port(self.ws), self.port)

    def test_9a_check_the_headset(self):
        """The welcome screen's check stops at the first step that fails, and passes against a File Sharing stand-in."""
        import http.server
        steps = lambda r: [(x['step'], x['ok']) for x in r['steps']]
        code, r = self.call('POST', '/api/check', {'quest': 'not an address!'})
        self.assertEqual((code, r['ok'], steps(r)), (200, False, [('address', False)]))
        with __import__('socket').socket() as free:        # a port nothing listens on
            free.bind(('127.0.0.1', 0))
            closed = free.getsockname()[1]
        r = self.call('POST', '/api/check', {'quest': f'127.0.0.1:{closed}'})[1]
        self.assertEqual(steps(r), [('address', True), ('reach', False)])
        # this app answers, but it is not File Sharing
        r = self.call('POST', '/api/check', {'quest': f'127.0.0.1:{self.port}'})[1]
        self.assertEqual(steps(r)[-1], ('sharing', False))
        seen = []

        class Sharing(http.server.BaseHTTPRequestHandler):
            files = []

            def do_GET(self):
                seen.append(self.path)
                body = json.dumps({'output': self.files}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(('127.0.0.1', 0), Sharing)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            host = f'127.0.0.1:{srv.server_address[1]}'
            r = self.call('POST', '/api/check', {'quest': 'http://' + host + '/'})[1]
            self.assertEqual((r['ok'], r['host'], steps(r)[-1]), (False, host, ('logs', False)))
            Sharing.files = [{'name': self.names[0], 'type': 'file', 'size': 5}, {'name': 'notes.txt', 'type': 'file', 'size': 5},
                             {'name': 'ALL-old', 'type': 'dir'}]
            r = self.call('POST', '/api/check', {'quest': host})[1]
            self.assertEqual((r['ok'], r['logs'], len(r['steps'])), (True, 1, 4))
            self.assertEqual(set(seen), {'/getListing?path=logs'})      # the list of logs is all it asks the headset for
        finally:
            srv.shutdown()
            srv.server_close()

    def test_9b_import_report(self):
        """A log that reads oddly is listed after the build, in both languages, and the list outlives a restart."""
        s = self.call('GET', '/api/status')[1]
        self.assertEqual(s['report']['problems'], {})
        stored = logstore.path(self.ws.logs, self.names[0])      # kept compressed once an import has run
        with logstore.open_text(stored, newline='') as f:
            text = f.read()
        os.remove(stored)
        path = os.path.join(self.ws.logs, self.names[0])
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(text.replace('postCollisionState:', 'stateAfter:'))
        self.assertEqual(self.call('POST', '/api/import', {'source': 'rebuild'})[0], 202)
        s = self.wait()
        self.assertTrue(s['result']['ok'], s['lines'])
        found = s['report']['problems']
        self.assertEqual(list(found), [self.names[0]])
        self.assertIn('after a hit is missing', found[self.names[0]][0]['en'])
        self.assertIn('擊球後', found[self.names[0]][0]['zh'])
        self.assertEqual(app.App(self.ws, port=0, open_browser=False).report, s['report'])

    def test_9c_backup_and_export(self):
        code, r = self.call('POST', '/api/backup')
        self.assertEqual((code, r['logs']), (200, len(self.names)))
        self.assertEqual(os.path.dirname(r['file']), os.path.join(self.ws.root, 'backups'))
        self.assertEqual(os.path.getsize(r['file']), r['bytes'])
        self.assertEqual(self.call('POST', '/api/export', {'format': 'xml'})[0], 400)
        code, r = self.call('POST', '/api/export', {'format': 'csv'})
        self.assertEqual((code, r['dir']), (200, os.path.join(self.ws.root, 'export')))
        self.assertEqual(sorted(r['files']), ['columns.txt', 'matches.csv', 'points.csv', 'shots.csv'])
        self.assertTrue(all(os.path.isfile(os.path.join(r['dir'], n)) for n in r['files']))
        code, r = self.call('POST', '/api/diagnose')
        self.assertEqual((code, os.path.dirname(r['file'])), (200, os.path.join(self.ws.root, 'diagnose')))
        self.assertIn(f'Game logs: {len(self.names)}', r['text'])
        # a backup goes into an empty workspace only
        with open(self.call('POST', '/api/backup')[1]['file'], 'rb') as f:
            self.assertEqual(self.call('POST', '/api/restore', raw=f.read())[0], 400)

    def test_9c3_coaching_brief(self):
        """Shown to copy with nothing written; kept, with the facts it gives, only when asked; the phone gets no paths."""
        folder = os.path.join(self.ws.root, 'export', 'coaching')
        shutil.rmtree(folder, ignore_errors=True)
        code, v = self.call('GET', '/api/coach')
        self.assertEqual(code, 200)
        self.assertEqual(sorted(v), ['brief', 'history', 'length', 'lengths', 'plans', 'sizes'])
        self.assertEqual((v['length'], v['lengths'], v['plans'], v['history']), ('standard', ['short', 'standard', 'detailed'], [], []))
        b = v['brief']
        self.assertTrue(b['text'].startswith('# Table tennis coaching brief (standard)'))
        self.assertEqual((b['length'], b['saved'], b['new']), ('standard', False, False))
        self.assertFalse(os.path.isdir(folder))
        # every length's size in words, to pick from before copying
        self.assertEqual(v['sizes']['standard'], b['words'])
        self.assertTrue(v['sizes']['short'] < v['sizes']['standard'] < v['sizes']['detailed'])
        code, d = self.call('GET', '/api/coach?length=detailed')
        self.assertEqual((code, d['length'], d['brief']['length'], d['brief']['words']), (200, 'detailed', 'detailed', v['sizes']['detailed']))
        self.assertEqual(self.call('GET', '/api/coach?length=huge')[1]['length'], 'standard')    # an unknown length falls back
        self.assertEqual(self.call('POST', '/api/coach', {'length': 'huge'})[1]['length'], 'standard')
        shutil.rmtree(folder, ignore_errors=True)
        code, r = self.call('POST', '/api/coach', {})
        self.assertEqual((code, r['new'], r['saved'], r['text']), (200, True, True, b['text']))
        self.assertEqual(r['file'], os.path.join(folder, b['name'] + '.md'))
        self.assertTrue(os.path.isfile(os.path.join(folder, b['name'] + '.json')))
        code, r2 = self.call('POST', '/api/coach', {})
        self.assertEqual((code, r2['new'], r2['file']), (200, False, r['file']))
        self.assertEqual(sorted(os.listdir(folder)), [b['name'] + '.json', b['name'] + '.md'])
        self.assertTrue(self.call('GET', '/api/coach')[1]['brief']['saved'])
        code, r4 = self.call('POST', '/api/coach', {'length': 'detailed'})
        self.assertEqual((code, r4['new'], r4['name'], r4['text']), (200, True, d['brief']['name'], d['brief']['text']))
        self.assertTrue(r4['name'].endswith('-detailed'))
        self.assertEqual(len(os.listdir(folder)), 4)
        # the old way in (the Export button) keeps the standard brief again
        code, r3 = self.call('POST', '/api/export', {'format': 'coach'})
        self.assertEqual((code, r3['new'], r3['name'], r3['file']), (200, False, b['name'], r['file']))
        self.assertNotIn('file', self.app.coach_brief(remote=True))       # the phone is not told where it is
        self.assertIn('file', self.app.coach_brief())
        shutil.rmtree(folder, ignore_errors=True)

    def test_9c4_plan_pasted_back(self):
        """An AI's plan is checked against the brief it names: broken or failing ones are told how to be fixed and
        are not kept (unless asked); a good one is kept as R1 with its progress, and can be withdrawn."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from coachkit import changed, fenced, valid_plan
        from elevendash import coach, plans
        folder = os.path.join(self.ws.root, 'export', 'coaching')
        shutil.rmtree(folder, ignore_errors=True)
        store = os.path.join(self.ws.root, plans.FILE)
        page = os.path.join(self.ws.build, plans.PAGE + '.json')
        if os.path.exists(store):
            os.remove(store)
        try:
            self.assertEqual(self.call('POST', '/api/plan', {'text': ''})[0], 400)
            self.assertEqual(self.call('POST', '/api/plan', {'text': '   '})[0], 400)
            self.assertEqual(self.call('POST', '/api/plan', {})[0], 400)
            self.assertEqual(self.call('GET', '/api/plan')[1], {'plans': [], 'history': []})
            # no brief kept yet: the plan has nothing to be checked against
            code, r = self.call('POST', '/api/plan', {'text': '{"a": 1}'})
            self.assertEqual(code, 400)
            self.assertIn('copy a brief first', r['error'])
            name = self.call('POST', '/api/coach', {})[1]['name']
            pack = coach.kept(self.ws.root, name)['pack']
            good = valid_plan(pack, name)
            # not readable
            code, r = self.call('POST', '/api/plan', {'text': 'Sorry, I cannot do that.'})
            self.assertEqual((code, r['ok'], r['fix'], r['plan'], r['kept']), (200, False, plans.BROKEN, None, None))
            self.assertEqual(self.call('POST', '/api/plan', {'text': '{"a": [1, 2}', 'keep': True})[1]['kept'], None)
            self.assertFalse(os.path.exists(store))
            # a plan that fails the checks: the errors, a message for the AI, and nothing kept
            bad = changed(good, lambda rx: rx['focus'][0].update(drills=[]))
            code, r = self.call('POST', '/api/plan', {'text': fenced(bad)})
            self.assertEqual((code, r['ok'], r['kept'], r['brief']), (200, False, None, name))
            self.assertTrue(any('no drill' in e for e in r['errors']))
            self.assertTrue(r['fix'].startswith('The dashboard checked your plan'))
            self.assertEqual(r['note'], '')
            self.assertFalse(os.path.exists(store))
            self.assertEqual(self.call('GET', '/api/plan')[1], {'plans': [], 'history': []})
            # unless the player asks to keep it
            code, r = self.call('POST', '/api/plan', {'text': fenced(bad), 'keep': True})
            self.assertEqual((code, r['ok'], r['kept']), (200, False, 'R1'))
            # stopped, it leaves the plans used, and stays in the history as stopped
            r = self.call('POST', '/api/plan/withdraw', {'id': 'R1'})[1]
            self.assertEqual((r['plans'], r['page']), ([], []))
            self.assertEqual([(h['id'], h['used'], h['newest'], h['ended_by']) for h in r['history']], [('R1', False, False, 'stopped')])
            self.wait()
            # valid JSON of another shape is answered with what to fix, never a dropped connection
            for edit in (lambda rx: rx['focus'][0].update(observations='You miss a lot.'),
                         lambda rx: rx['focus'][0]['targets'][0].update(min_tries='150 tries'),
                         lambda rx: rx['focus'][0]['drills'][0].update(progression=7),
                         lambda rx: rx.update(focus={'P1': 'more lift'})):
                code, r = self.call('POST', '/api/plan', {'text': fenced(changed(good, edit))})
                self.assertEqual((code, r['ok'], r['kept']), (200, False, None))
                self.assertTrue(r['errors'] and r['fix'])
            # a valid plan is kept, written out beside the briefs, and listed with how its targets went
            code, r = self.call('POST', '/api/plan', {'text': fenced(good)})
            self.assertEqual((code, r['ok'], r['errors'], r['kept'], r['brief'], r['note']), (200, True, [], 'R2', name, ''))
            self.assertTrue(any(n.startswith('plan-R2-') and n.endswith('.md') for n in os.listdir(folder)))
            # and steers the dashboard: the open page gets its rows, the saved one is redrawn with them, quietly
            self.assertEqual([(g['plan'], g['item'], g['key']) for g in r['page']], [('R2', 'P1', pack['plan'][0]['key'])])
            with open(page, encoding='utf-8') as f:
                self.assertEqual(json.load(f)['rows'], r['page'])
            s = self.wait()
            self.assertEqual((s['kind'], s['result']['ok'], s['result']['changed']), ('site', True, False))
            with open(self.app.site_file(), encoding='utf-8') as f:
                self.assertRegex(f.read(), r'data-ed="ai_plan"|"ai_plan":')
            code, listed = self.call('GET', '/api/plan')
            self.assertEqual(code, 200)
            self.assertEqual([p['id'] for p in listed['plans']], ['R2'])
            p = listed['plans'][0]
            self.assertEqual((p['brief'], p['ok']), (name, True))
            self.assertEqual([(g['focus'], g['metric'], g['status']) for g in p['progress']], [('P1', pack['plan'][0]['key'], 'not played yet')])
            # the follow-up: R2 in use, nothing played since; R1 before it, stopped
            h = listed['history']
            self.assertEqual([(x['id'], x['used'], x['newest']) for x in h], [('R2', True, True), ('R1', False, False)])
            self.assertEqual((h[0]['upto'], h[0]['matches'], h[0]['first']), (None, 0, None))
            self.assertEqual([(t['focus'], t['metric'], t['status'], t['runs']) for t in h[0]['targets']],
                             [('P1', pack['plan'][0]['key'], 'not played yet', [])])
            self.assertEqual(self.call('GET', '/api/coach')[1]['plans'][0]['id'], 'R2')
            self.assertEqual([x['id'] for x in self.call('GET', '/api/coach')[1]['history']], ['R2', 'R1'])
            self.assertIn('EARLIER PLANS AND WHAT HAPPENED SINCE', self.call('GET', '/api/coach')[1]['brief']['text'])
            # the same plan pasted again is the plan kept, not a copy
            self.wait()
            code, r = self.call('POST', '/api/plan', {'text': fenced(good)})
            self.assertEqual((code, r['ok'], r['kept']), (200, True, 'R2'))
            self.assertEqual([p['id'] for p in plans.load(self.ws.root)], ['R1', 'R2'])
            self.wait()
            # a page that cannot take the plan now does not fail the paste: the plan is kept, the next build shows it
            from unittest import mock
            with mock.patch.object(plans, 'to_build', side_effect=TypeError('odd plan')):
                self.assertIsNone(self.app._plan_page())
            # a plan that names no brief is checked against the newest one, and says so
            anon = {k: v for k, v in good.items() if k != 'brief'}
            code, r = self.call('POST', '/api/plan', {'text': fenced(anon)})
            self.assertEqual((code, r['ok'], r['kept'], r['brief']), (200, True, 'R3', name))
            self.assertIn('names no brief', r['note'])
            self.assertIn(name, r['note'])
            # one that names a brief that is not kept here, likewise
            other = dict(good, brief='brief-2000-01-01-0000-standard')
            code, r = self.call('POST', '/api/plan', {'text': fenced(other)})
            self.assertEqual((code, r['ok'], r['brief']), (200, True, name))
            self.assertIn('not kept here', r['note'])
            # withdrawing takes a plan out of the list (and the next brief); an unknown one is refused
            code, after = self.call('POST', '/api/plan/withdraw', {'id': 'R2'})
            self.assertEqual((code, [p['id'] for p in after['plans']]), (200, ['R4', 'R3']))
            self.assertEqual({g['plan'] for g in after['page']}, {'R4'})        # the newest still used steers now
            self.assertEqual([p['id'] for p in self.call('GET', '/api/plan')[1]['plans']], ['R4', 'R3'])
            code, r = self.call('POST', '/api/plan/withdraw', {'id': 'R99'})
            self.assertEqual(code, 400)
            self.assertIn('no plan R99', r['error'])
            self.assertEqual(self.call('POST', '/api/plan/withdraw', {})[0], 400)
            # the plan is still in plans.json, marked as withdrawn
            self.assertEqual([r['id'] for r in plans.load(self.ws.root) if r.get('withdrawn')], ['R1', 'R2'])
        finally:
            self.wait()
            shutil.rmtree(folder, ignore_errors=True)
            for path in (store, page):
                if os.path.exists(path):
                    os.remove(path)

    def test_9c5_books(self):
        """Your coaching books: added as a job from the file picked, listed, corrected, the brief's mode, removed. A
        file it cannot take is refused before it is kept; the books are the computer's alone."""
        book = ('# A Made-up Book\n\n## Chapter 1. Blocking\n\n' + ' '.join(['Against a fast topspin attack hold the bat in '
                'front of the body, close the angle and let the speed of the ball do the work.'] * 8) + '\n')
        code, v = self.call('GET', '/api/books')
        self.assertEqual((code, v['books'], v['mode']), (200, [], 'passages'))
        self.assertIn('.epub', v['formats'])
        code, r = self.call('POST', '/api/books/add?name=notes.docx', raw=b'some bytes')
        self.assertEqual((code, r['error']), (400, 'a book must be EPUB, PDF, Markdown (.md) or text (.txt)'))
        self.assertEqual(self.call('POST', '/api/books/add?name=empty.md', raw=b'')[0], 400)
        with mock.patch.object(app.books, 'MAX_BYTES', 10):
            code, r = self.call('POST', '/api/books/add?name=big.md', raw=book.encode())
        self.assertEqual(code, 400)
        self.assertIn('too large', r['error'])
        code, s = self.call('POST', '/api/books/add?name=' + 'My%20Book.md', raw=book.encode())
        self.assertEqual((code, s['kind']), (202, 'book'))
        s = self.wait()
        self.assertEqual((s['result']['code'], s['result']['title'], s['result']['passages']), ('book', 'A Made-up Book', 1))
        self.assertFalse(s['result']['changed'])
        folder = os.path.join(self.ws.root, 'books')
        self.assertFalse([n for n in os.listdir(folder) if n.startswith('.upload')])      # the upload is read in, then gone
        code, v = self.call('GET', '/api/books')
        one = v['books'][0]
        self.assertEqual((one['title'], one['file'], one['format'], one['passages']), ('A Made-up Book', 'My Book.md', 'markdown', 1))
        self.assertNotIn('sha256', one)
        # the same book again: the job says so in plain words
        self.call('POST', '/api/books/add?name=again.md', raw=book.encode())
        s = self.wait()
        self.assertEqual((s['result']['ok'], s['result']['code']), (False, 'error'))
        self.assertIn('added already', s['result']['message'])
        code, v = self.call('POST', '/api/books', {'action': 'edit', 'id': one['id'], 'title': 'Renamed', 'author': 'Someone'})
        self.assertEqual((code, v['books'][0]['title'], v['books'][0]['author']), (200, 'Renamed', 'Someone'))
        self.assertEqual(self.call('POST', '/api/books', {'action': 'mode', 'mode': 'all'})[0], 400)
        code, v = self.call('POST', '/api/books', {'action': 'mode', 'mode': 'own'})
        self.assertEqual((code, v['mode'], self.ws.config()['books_mode']), (200, 'own', 'own'))
        code, b = self.call('GET', '/api/coach')
        self.assertEqual(b['brief']['books'], {'mode': 'own', 'books': 1, 'passages': 0})
        code, v = self.call('POST', '/api/books', {'action': 'mode', 'mode': 'passages'})
        code, b = self.call('GET', '/api/coach')
        self.assertEqual(b['brief']['books']['mode'], 'passages')
        self.assertEqual(self.call('POST', '/api/books', {'action': 'remove', 'id': '../logs'})[0], 400)
        self.assertEqual(self.call('POST', '/api/books', {'action': 'burn'})[0], 400)
        code, v = self.call('POST', '/api/books', {'action': 'remove', 'id': one['id']})
        self.assertEqual((code, v['books']), (200, []))
        self.assertEqual(os.listdir(folder), [])

    def test_9c2_the_bar_keeps_to_its_own_names(self):
        """The bar is put into the dashboard's page: an id of the bar's that the dashboard also uses breaks one of them
        (v0.18.0's ed-data was the dashboard's own data element)."""
        import re
        web = os.path.join(os.path.dirname(os.path.abspath(app.__file__)), 'web')
        with open(os.path.join(web, 'app.html'), encoding='utf-8') as f:
            bar = re.findall(r'id="([^"]+)"', f.read())
        self.assertEqual(len(bar), len(set(bar)))
        with open(self.app.site_file(), encoding='utf-8') as f:
            page = f.read()
        used = set(re.findall(r'id="([^"]+)"', page)) | set(re.findall(r"""getElementById\(['"]([^'"]+)['"]\)""", page))
        self.assertEqual(sorted(set(bar) & used), [])
        with open(os.path.join(web, 'app.js'), encoding='utf-8') as f:
            made = re.findall(r"""\.id = '([^']+)'""", f.read())
        self.assertEqual(sorted(set(made) & (used | set(bar))), [])

    def test_9d_share_some_matches(self):
        with open(os.path.join(self.ws.build, 'matches.json'), encoding='utf-8') as f:
            keys = [r['key'] for r in json.load(f)['rows']]
        self.assertEqual(self.call('POST', '/api/share', {'matches': []})[0], 400)
        self.assertEqual(self.call('POST', '/api/share', {'matches': 'all'})[0], 400)
        before = os.path.getmtime(os.path.join(self.ws.build, 'matches.json'))
        self.assertEqual(self.call('POST', '/api/share', {'matches': keys[:3] + ['2001-01-01 00:00:00']})[0], 202)
        s = self.wait()
        r = s['result']
        self.assertEqual((r['ok'], r['code'], r['n'], r['changed']), (True, 'shared', 3, False), s['lines'])
        self.assertEqual(os.path.dirname(r['file']), os.path.join(self.ws.root, 'share'))
        self.assertTrue(os.path.isfile(r['file']))
        self.assertEqual(os.path.getmtime(os.path.join(self.ws.build, 'matches.json')), before)     # your own data is as it was
        self.assertEqual([n for n in os.listdir(self.ws.root) if n.startswith('.share-')], [])
        # the phone is not told where the file is
        seen = json.dumps(self.app.status(remote=True), ensure_ascii=False)
        self.assertNotIn(json.dumps(self.ws.root)[1:-1], seen)
        self.assertIn('Shared dashboard', seen)
        self.assertEqual(self.call('POST', '/api/share', {'matches': ['2001-01-01 00:00:00']})[0], 202)
        r = self.wait()['result']
        self.assertFalse(r['ok'])
        self.assertIn('None of the matches you picked', r['message'])
        self.assertNotIn('--help', r['message'])

    def test_9e_export_logs(self):
        code, v = self.call('GET', '/api/logs')
        self.assertEqual(code, 200)
        rows = v['logs']
        self.assertEqual(sorted(r['name'] for r in rows), sorted(logstore.names(self.ws.logs)))
        self.assertEqual([r['when'] for r in rows], sorted((r['when'] for r in rows), reverse=True))   # newest first
        self.assertTrue(all(r['bytes'] > 0 for r in rows))
        self.assertEqual(self.call('POST', '/api/logs', {'keep': 'some'})[0], 400)
        self.assertEqual(self.call('POST', '/api/logs', {'keep': 'game', 'logs': []})[0], 400)
        self.assertEqual(self.call('POST', '/api/logs', {'keep': 'game', 'logs': ['../notes.json']})[0], 400)
        pick = [rows[0]['name'], rows[-1]['name']]
        self.assertEqual(self.call('POST', '/api/logs', {'keep': 'dashboard', 'logs': pick, 'lang': 'en'})[0], 202)
        s = self.wait()
        r = s['result']
        self.assertEqual((r['ok'], r['code'], r['keep'], r['n']['logs'], r['changed']), (True, 'logs', 'dashboard', 2, False), s['lines'])
        self.assertEqual(os.path.dirname(r['file']), os.path.join(self.ws.root, 'export', 'logs'))
        with zipfile.ZipFile(r['file']) as z:
            self.assertEqual(sorted(z.namelist()), sorted(pick + ['README.txt']))
        self.assertEqual(self.call('POST', '/api/logs', {})[0], 202)            # all logs, game lines
        r = self.wait()['result']
        self.assertEqual((r['code'], r['keep'], r['n']['logs']), ('logs', 'game', len(rows)))

    def test_9f_logs_compressed_after_the_dashboard(self):
        """An import reads the logs it copies in plain; they are compressed after, in the background. Anything that
        needs the logs stops that first, and it goes on afterwards."""
        s = self.wait()
        self.assertFalse(s['packing'])
        self.assertFalse(logstore.to_pack(self.ws.logs))           # the imports so far were all compressed after
        # an import copies the logs in plain, builds, and only then starts compressing them
        order = []
        real_build, real_pack = app.cli.do_build, logstore.compress_all

        def build(ws, *a, **k):
            order.append(('build', logstore.to_pack(ws.logs)))
            return real_build(ws, *a, **k)

        def pack(logs_dir, say=None, stop=None):
            order.append(('pack', os.path.isfile(self.app.site_file())))
            return real_pack(logs_dir, say, stop)
        name = self.names[1]
        stored = logstore.path(self.ws.logs, name)
        os.remove(stored)                                           # so this log comes in again, as new
        self.assertEqual(self.upload(name)[0], 200)
        with mock.patch.object(app.cli, 'do_build', build), mock.patch.object(logstore, 'compress_all', pack):
            self.assertEqual(self.call('POST', '/api/import', {'source': 'files'})[0], 202)
            s = self.wait()
        self.assertTrue(s['result']['ok'], s['lines'])
        self.assertEqual(order, [('build', True), ('pack', True)])  # read plain, then compressed once the page is built
        self.assertFalse(logstore.to_pack(self.ws.logs))
        self.assertEqual(logstore.path(self.ws.logs, name), stored)

        # a long compression is stopped by a job that needs the logs, and goes on after it
        with logstore.open_bytes(stored) as f:
            data = f.read()
        os.remove(stored)
        with open(os.path.join(self.ws.logs, name), 'wb') as f:
            f.write(data)                                           # left plain, as an import leaves it
        calls = []

        def slow(logs_dir, say=None, stop=None):
            if calls:
                return real_pack(logs_dir, say, stop)
            calls.append('start')
            for _ in range(600):                                    # runs until it is stopped (30 s at most)
                if stop and stop():
                    calls.append('stopped')
                    return {}
                time.sleep(0.05)
            calls.append('never stopped')
            return {}
        with mock.patch.object(logstore, 'compress_all', slow):
            self.app.pack_soon()
            self.assertTrue(self.call('GET', '/api/status')[1]['packing'])
            self.assertEqual(self.call('POST', '/api/import', {'source': 'rebuild'})[0], 202)
            s = self.wait()
        self.assertTrue(s['result']['ok'], s['lines'])
        self.assertEqual(calls, ['start', 'stopped'])
        self.assertFalse(logstore.to_pack(self.ws.logs))           # compressed after the rebuild
        with logstore.open_bytes(stored) as f:
            self.assertEqual(f.read(), data)
        # a backup waits for it the same way, and nothing is packed while one holds the logs
        with open(os.path.join(self.ws.logs, name), 'wb') as f:
            f.write(data + b'more\n')                               # the log grew: a longer plain copy
        with self.app.logs_held():
            self.app.pack_soon()                                    # cannot start: the logs are held
            self.assertFalse(self.call('GET', '/api/status')[1]['packing'])
            self.assertTrue(logstore.to_pack(self.ws.logs))
        self.app.pack_soon()
        self.wait()
        self.assertFalse(logstore.to_pack(self.ws.logs))
        with logstore.open_bytes(logstore.path(self.ws.logs, name)) as f:
            self.assertEqual(f.read(), data + b'more\n')


class NoMatches(unittest.TestCase):
    """Logs that hold no finished match yet: the welcome screen stays, and says why, instead of an empty dashboard."""
    setUpClass = classmethod(AppServer.setUpClass.__func__)
    tearDownClass = classmethod(AppServer.tearDownClass.__func__)
    call, wait = AppServer.call, AppServer.wait

    def test_welcome_stays(self):
        name = self.names[0]
        with open(os.path.join(self.src, name), encoding='utf-8') as f:
            head = ''.join(f.readlines()[:20])          # the start of a log, before any match
        self.assertEqual(self.call('POST', '/api/upload?name=' + name, raw=head.encode('utf-8'))[0], 200)
        self.assertEqual(self.call('POST', '/api/import', {'source': 'files'})[0], 202)
        s = self.wait()
        self.assertTrue(s['result']['ok'], s['lines'])
        self.assertEqual(s['result']['code'], 'no_matches')
        self.assertFalse(s['result']['changed'])
        self.assertEqual((s['logs'], s['matches']), (1, 0))
        self.assertIn('ed-welcome', self.call('GET', '/', key=False)[1])

    def test_welcome_follows_settings(self):
        self.assertEqual(self.call('POST', '/api/settings', {'lang': 'zh', 'theme': 'light'})[0], 200)
        html = self.call('GET', '/', key=False)[1]
        self.assertIn('data-theme="light"', html)
        self.assertIn('document.documentElement.lang="en";', html)       # English only while page.CHINESE is False
        with mock.patch.object(app, 'CHINESE', True):                    # the saved language is followed once Chinese is shown
            html = self.call('GET', '/', key=False)[1]
        self.assertIn('document.documentElement.lang="zh-Hant"', html)
        self.call('POST', '/api/settings', {'lang': 'en', 'theme': 'dark'})


class PlainWords(unittest.TestCase):
    def test_messages(self):
        with self.assertRaises(ValueError) as e:
            app.fetch.normalize_host('hello world')
        self.assertNotIn('host:port', str(e.exception))
        self.assertEqual(app._sentence('that is not an elevendash backup'), 'That is not an elevendash backup.')
        for kind in ('quest', 'share', 'rebuild', 'nothing like it'):
            for text in ('None of those matches are in your data. Pick matches from the dashboard, or see "elevendash share --help".',
                         'No game logs in /x yet. Run "elevendash fetch" or "elevendash import" first.', 'Something else'):
                self.assertNotIn('elevendash ', app._plain_exit(kind, text))


class Restore(unittest.TestCase):
    """A new computer: the welcome screen takes a backup, and the dashboard is there."""

    def test_restore(self):
        from elevendash import backup
        with tempfile.TemporaryDirectory() as tmp:
            old = workspace.init(os.path.join(tmp, 'old'), '192.168.1.20:8090')
            names = sample.write_logs(old.logs)
            old.set(phone=True, phone_key='not for another computer', hand='left')
            with open(os.path.join(old.root, app.NOTES), 'w', encoding='utf-8') as f:
                json.dump({'2026-01-29 15:00:00': {'text': 'Long backhand returns', 'at': ''}}, f)
            path, n = backup.make(old)
            new = workspace.init(os.path.join(tmp, 'new'))
            a = app.App(new, port=0, idle_exit=0, open_browser=False).bind()
            t = threading.Thread(target=a.serve, daemon=True)
            t.start()
            try:
                def call(method, url, raw=None):
                    c = http.client.HTTPConnection('127.0.0.1', a.port, timeout=120)
                    c.request(method, url, body=raw, headers={'Host': f'127.0.0.1:{a.port}', 'X-Elevendash': a.token})
                    r = c.getresponse()
                    out = r.status, json.loads(r.read().decode('utf-8'))
                    c.close()
                    return out
                self.assertEqual(call('POST', '/api/restore', b'not a zip')[0], 202)        # taken, then refused by the job
                for _ in range(100):
                    s = call('GET', '/api/status')[1]
                    if not s['busy']:
                        break
                    time.sleep(0.2)
                self.assertFalse(s['result']['ok'])
                self.assertIn('not an elevendash backup', s['result']['message'])
                self.assertFalse(os.path.exists(os.path.join(new.root, app.RESTORE)))
                with open(path, 'rb') as f:
                    self.assertEqual(call('POST', '/api/restore', f.read())[0], 202)
                for _ in range(600):
                    s = call('GET', '/api/status')[1]
                    if not s['busy']:
                        break
                    time.sleep(0.5)
                self.assertTrue(s['result']['ok'], s['lines'])
                self.assertEqual((s['result']['new'], s['logs'], s['built'], s['quest']), (len(names), len(names), True, '192.168.1.20:8090'))
                c = new.config()
                self.assertEqual(c.get('hand'), 'left')
                self.assertNotIn('phone_key', c)
                self.assertNotIn('phone', c)
                self.assertIn('2026-01-29 15:00:00', a.read_notes())
            finally:
                a.server.shutdown()
                t.join(10)


class AfterAnUpdate(unittest.TestCase):
    """The app opened on a dashboard that another version made builds it again by itself. An import would not: the logs
    that version could not read are already copied, so it finds nothing new."""

    def opened(self, ws):
        a = app.App(ws, port=0, idle_exit=0, open_browser=False).bind()
        t = threading.Thread(target=a.serve, daemon=True)
        t.start()
        try:
            for _ in range(1200):
                if a.job.seq or not (a.job.busy or a.outdated()):
                    break
                time.sleep(0.05)
            return a.job.view()['result']
        finally:
            a.server.shutdown()
            t.join(10)

    def test_rebuilt_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            for name in sorted(sample.write_logs(ws.logs))[1:]:
                os.remove(os.path.join(ws.logs, name))
            app.cli.do_build(ws, say=lambda *a: None)
            app.cli.do_site(ws, say=lambda *a: None)
            now = app.__version__
            seen = lambda: app.App(ws, port=0, open_browser=False).page_version()
            self.assertEqual((self.opened(ws), seen()), (None, now))        # this version made it
            page = os.path.join(ws.site, 'index.html')
            for before in ('elevendash 2.9.0', 'elevendash'):               # versions before 3.0 did not say which
                with open(page, encoding='utf-8') as f:
                    text = f.read()
                with open(page, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text.replace(f'content="elevendash {now}"', f'content="{before}"'))
                self.assertNotEqual(seen(), now)
                # built, but the page could not be written (or the app was closed before it was): the next start tries again
                with mock.patch.object(app.cli, 'do_site', side_effect=OSError('no')):
                    self.assertFalse(self.opened(ws)['ok'])
                self.assertNotEqual(seen(), now)
                r = self.opened(ws)
                self.assertEqual((r['ok'], r['changed'], seen()), (True, True, now))
                self.assertIsNone(self.opened(ws))                          # and not again at the next start
            # a page drawn again from data that another version built still says so
            with open(os.path.join(ws.build, 'version.txt'), 'wb') as f:
                f.write(b'\xff"2.9.0"\n')
            app.cli.do_site(ws, say=lambda *a: None)
            self.assertEqual(seen(), '2.9.0')


class PatchPick(unittest.TestCase):
    """The patches a level counts, saved from the picker beside it: kept, and the level worked out again."""

    def test_saved_and_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            names = sorted(sample.write_logs(ws.logs))
            for name, patch in zip(names, ('0.231.5', '0.231.5', '0.468.2', '0.469.0')):
                path = os.path.join(ws.logs, name)
                with open(path, encoding='utf-8') as f:
                    text = f.read()
                with open(path, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text[:21] + f'Beginning of log "ALL" -- application version -- {patch}\n' + text)
            for name in names[4:]:
                os.remove(os.path.join(ws.logs, name))
            app.cli.do_build(ws, say=lambda *a: None)
            a = app.App(ws, port=0, idle_exit=0, open_browser=False).bind()
            on = lambda: {r['patch']: r['on'] for r in app.facts._rows(ws.build, 'patches') if r['level'] == 100}
            try:
                self.assertEqual(on(), {'0.469.0': 1, '0.468.2': 0})
                for bad in ({}, [], {'100': []}, {'100': ['0.231.5']}, {'100': '0.469.0'}, {'85': ['0.469.0']}, {'1100': ['0.468.2']}):
                    with self.assertRaises(ValueError, msg=bad):
                        a.save_settings({'patches': bad})
                ws.set(patches='edited by hand')            # no pick, and no reason to refuse the next one
                self.assertEqual(a.save_settings({'patches': {'100': ['0.468.2', '0.469.0']}}), 'patches')
                with self.assertRaises(ValueError):
                    a.save_settings({'patches': {'100': ['0.468.2']}})          # the first is still being worked out
                shown = [0]             # how far it is, as the page asks for it
                for _ in range(1200):
                    v = a.status()
                    if not v['busy']:
                        break
                    shown.append(v['done'] or 0)
                    time.sleep(0.05)
                self.assertEqual(shown, sorted(shown))
                self.assertTrue(shown[-1] < 100 and a.job.done > 90, (shown, a.job.done))
                self.assertEqual(a.job.view()['result'].get('changed'), True)
                self.assertEqual(on(), {'0.469.0': 1, '0.468.2': 1})
                self.assertTrue(os.path.isfile(os.path.join(ws.site, 'index.html')))
                # another level's pick leaves this one as it is
                a.save_settings({'patches': {'75': ['0.231.5']}})
                while a.job.busy:
                    time.sleep(0.1)
                kept, counted = ws.config()['patches'], on()
                self.assertEqual({lv: p['on'] for lv, p in kept.items()}, {'75': ['0.231.5'], '100': ['0.468.2', '0.469.0']})
                # a pick whose page could not be written does not stay: settings and match data are as the page shows them
                with mock.patch.object(app.cli, 'do_site', side_effect=OSError('disk full')):
                    a.save_settings({'patches': {'100': ['0.468.2']}})
                    while a.job.busy:
                        time.sleep(0.05)
                self.assertFalse(a.job.view()['result']['ok'])
                self.assertEqual((ws.config()['patches'], on()), (kept, counted))
                with mock.patch.object(a, 'start_job', return_value=False), self.assertRaises(ValueError):    # an import began just now
                    a.save_settings({'patches': {'100': ['0.468.2']}})
                self.assertEqual(ws.config()['patches'], kept)
            finally:
                a.server.server_close()


class Phone(unittest.TestCase):
    """The phone server, bound here to 127.0.0.1 in place of a Tailscale address: it needs the phone key."""
    NAME = 'pc.example.ts.net'

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = workspace.init(os.path.join(cls.tmp.name, 'ws'))
        cls.app = app.App(cls.ws, port=0, idle_exit=0, open_browser=False).bind()
        cls.thread = threading.Thread(target=cls.app.serve, daemon=True)
        cls.thread.start()
        cls.app._bind_phone({'ip': '127.0.0.1', 'name': cls.NAME})
        cls.pport = cls.app.phone_port

    @classmethod
    def tearDownClass(cls):
        cls.app.server.shutdown()
        cls.thread.join(10)
        cls.tmp.cleanup()

    def call(self, method, path, port=None, host=None, token=True, cookie=None):
        port = port or self.pport
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        h = {'Host': host or (f'{self.NAME}:{port}' if port == self.pport else f'127.0.0.1:{port}')}
        if token:
            h['X-Elevendash'] = self.app.token
        if cookie:
            h['Cookie'] = f'other=1; ed_phone={cookie}'
        body = None
        if isinstance(path, tuple):
            path, data = path
            body = json.dumps(data).encode('utf-8')
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read().decode('utf-8')
        c.close()
        return r.status, r.getheader('Set-Cookie') or '', data

    def test_1_key_needed(self):
        code, _, html = self.call('GET', '/')
        self.assertEqual(code, 403)
        self.assertIn('new key', html)
        self.assertNotIn(self.app.token, html)
        self.assertEqual(self.call('GET', '/api/status')[0], 403)
        self.assertEqual(self.call('GET', '/api/status', cookie='wrong')[0], 403)
        self.assertEqual(self.call('GET', '/?k=' + self.app.phone_key(), host='evil.example:%d' % self.pport)[0], 403)

    def test_2_link_sets_cookie(self):
        key = self.app.phone_key()
        code, cookie, html = self.call('GET', '/?k=' + key)
        self.assertEqual(code, 200)
        self.assertIn('ed_phone=' + key, cookie)
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Strict', cookie)
        code, _, body = self.call('GET', '/api/status', cookie=key)
        self.assertEqual(code, 200)
        s = json.loads(body)
        self.assertTrue(s['remote'])
        self.assertNotIn('home', s)                         # where the data lives stays on the computer
        for path in ('/api/phone', '/api/folder', '/api/shortcut', '/api/quit', '/api/backup', '/api/restore', '/api/export', '/api/share',
                     '/api/diagnose', '/api/machine', '/api/logs', '/api/books', '/api/books/add', '/api/ai/try'):
            self.assertEqual(self.call('POST', path, cookie=key)[0], 403, path)
        self.assertEqual(self.call('GET', '/api/logs', cookie=key)[0], 403)        # the logs stay on the computer
        self.assertEqual(self.call('GET', '/api/books', cookie=key)[0], 403)       # so do your coaching books
        self.assertEqual(self.call('GET', '/api/phone', cookie=key)[0], 403)
        self.assertEqual(self.call('GET', '/api/machine', cookie=key)[0], 403)     # writing to the Quest: the computer only
        # the trainer is the phone's too (it shows and reads out tips); without a Quest address it does not start
        code, _, body = self.call('GET', '/api/live', cookie=key)
        self.assertEqual((code, json.loads(body)['on']), (200, False))
        self.assertEqual(self.call('POST', ('/api/live', {'on': True}), cookie=key)[0], 400)
        self.assertFalse(self.app.trainer.on)
        # the phone never points the computer at another address, nor has it try one
        self.assertEqual(self.call('POST', ('/api/settings', {'quest': '10.9.8.7'}), cookie=key)[0], 403)
        self.assertEqual(self.call('POST', ('/api/check', {'quest': '10.9.8.7'}), cookie=key)[0], 403)
        self.assertNotIn('10.9.8.7', json.dumps(self.app.ws.config()))
        # nor at another AI, nor is it told the AI's address or key (Ask my AI)
        self.app.ws.set(ai_url='http://10.9.8.6:11434/v1', ai_key='sk-phone-test')
        try:
            for change in ({'ai_url': 'http://10.9.8.7/v1'}, {'ai_key': 'x'}, {'ai_model': 'm'}, {'ai_forget': True}):
                self.assertEqual(self.call('POST', ('/api/settings', change), cookie=key)[0], 403, change)
            body = self.call('GET', '/api/status', cookie=key)[2]
            self.assertEqual(json.loads(body)['ai'], {'on': True, 'local': True})
            self.assertNotIn('10.9.8.6', body)
            self.assertNotIn('sk-phone-test', body)
        finally:
            self.app.ws.set(ai_url='', ai_key='')
        # nor is it told where things are, however a message spells the path
        root = self.app.ws.root
        for form in (root, root.replace('\\', '\\\\'), root.replace('\\', '/')):
            self.assertNotIn(root.split(os.sep)[-2], self.app.hide(f'could not write {form}{os.sep}x'))

    def test_3_computer_side(self):
        code, _, body = self.call('GET', '/api/phone', port=self.app.port)
        self.assertEqual(code, 200)
        v = json.loads(body)
        self.assertTrue(v['listening'])
        self.assertTrue(v['url'].startswith(f'http://127.0.0.1:{self.pport}/?k='))     # the address: browsers force https on ts.net
        self.assertTrue(v['qr'].startswith('<svg'))
        s = json.loads(self.call('GET', '/api/status', port=self.app.port)[2])
        self.assertFalse(s['remote'])
        self.assertIn('home', s)

    def test_4_new_key_ends_old_link(self):
        old = self.app.phone_key()
        code, _, body = self.call('POST', ('/api/phone', {'new_key': True}), port=self.app.port)
        self.assertEqual(code, 200)
        self.assertNotIn(old, json.loads(body)['url'])
        self.assertEqual(self.call('GET', '/api/status', cookie=old)[0], 403)
        self.assertEqual(self.call('GET', '/api/status', cookie=self.app.phone_key())[0], 200)

    def test_5_quit(self):
        self.assertEqual(self.call('POST', '/api/quit', port=self.app.port)[0], 200)
        self.thread.join(10)
        self.assertFalse(self.thread.is_alive())
        self.assertIsNone(self.app.phone_server)            # the phone server stops with it
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, app.STATE)))


class Bits(unittest.TestCase):
    def test_command(self):
        exe, args = app.launch_command('C:/somewhere')
        self.assertTrue(os.path.isabs(exe))
        self.assertEqual(args[-3:], ['--dir', 'C:/somewhere', 'app'])
        self.assertEqual(app.launch_command('C:/somewhere', ('--no-browser',))[1][-4:], ['--dir', 'C:/somewhere', 'app', '--no-browser'])

    def test_tailscale_range(self):
        self.assertTrue(app.is_tailscale_ip('100.98.1.2'))
        self.assertTrue(app.is_tailscale_ip('100.64.0.1'))
        self.assertFalse(app.is_tailscale_ip('100.128.0.1'))
        self.assertFalse(app.is_tailscale_ip('192.168.1.20'))
        self.assertFalse(app.is_tailscale_ip('fd7a:115c:a1e0::1'))
        self.assertFalse(app.is_tailscale_ip('nonsense'))

    def test_qr(self):
        # checked against the qrcode library (byte mode, level M, the same mask): 288 codes, none differing
        import hashlib
        from elevendash import qr
        m = qr.matrix('http://pc.example.ts.net:8737/?k=abcdefghijklmnopqrstuv', mask=3)
        self.assertEqual(len(m), 33)
        bits = ''.join('1' if c else '0' for row in m for c in row)
        self.assertEqual(hashlib.sha256(bits.encode()).hexdigest(), 'f2ffe8113b7bcc5ae889916474d14fd4bf0167d25386fccd70c83129a8b95e2d')
        self.assertTrue(qr.svg('x').startswith('<svg'))
        with self.assertRaises(ValueError):
            qr.matrix('x' * 300)


if __name__ == '__main__':
    unittest.main()
