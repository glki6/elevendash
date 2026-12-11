"""Ask my AI (model.py): the brief sent to an OpenAI-style chat server connected in the app, its answer checked and kept,
the fix message sent back once when it does not pass. A fake chat server on 127.0.0.1 stands in for the AI."""
import contextlib
import http.client
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))
sys.path.insert(0, HERE)
from coachkit import changed, fenced, old_six_builds, valid_plan  # noqa: E402
from elevendash import app as appmod, cli, coach, model, plans, workspace  # noqa: E402


class FakeModel:
    """A chat server on 127.0.0.1 that answers from a list, one answer a request, and keeps what it was sent."""

    def __init__(self, answers=(), status=200, delay=0.0, reply=None, usage=None):
        self.answers, self.status, self.delay, self.seen = list(answers), status, delay, []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)))
                outer.seen.append({'path': self.path, 'body': body, 'auth': self.headers.get('Authorization')})
                time.sleep(outer.delay)
                if outer.status != 200:
                    data = json.dumps({'error': {'message': 'no such model'}}).encode()
                    self.send_response(outer.status)
                else:
                    text = outer.answers.pop(0) if outer.answers else 'ready'
                    message = reply(text) if reply else {'role': 'assistant', 'content': text}
                    got = {'choices': [{'message': message}]}
                    if usage:
                        got['usage'] = usage(body)
                    data = json.dumps(got).encode()
                    self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError:
                    pass            # the app stopped waiting

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.srv.server_address[1]}/v1'

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


HI = [{'role': 'user', 'content': 'hi'}]


class Addresses(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(model.endpoint('127.0.0.1:11434'), 'http://127.0.0.1:11434/v1/chat/completions')
        self.assertEqual(model.endpoint('http://localhost:1234/v1/'), 'http://localhost:1234/v1/chat/completions')
        self.assertEqual(model.endpoint('https://api.example.com/v1/chat/completions'), 'https://api.example.com/v1/chat/completions')
        self.assertEqual(model.endpoint(''), '')
        for bad in ('ftp://x/v1', 'http://user:pw@host/v1', 'http://host:port/v1'):
            with self.assertRaises(ValueError):
                model.endpoint(bad)

    def test_local_or_online(self):
        self.assertTrue(model.is_local('127.0.0.1:8080'))
        self.assertTrue(model.is_local('http://192.168.1.20:11434/v1'))
        self.assertTrue(model.is_local('http://gpu-box.local:1234'))
        self.assertFalse(model.is_local('https://api.example.com/v1'))
        self.assertFalse(model.is_local('ftp://nowhere'))

    def test_clean_keeps_the_key_unless_removed(self):
        self.assertEqual(model.clean({'ai_url': ' http://127.0.0.1:8080 ', 'ai_key': ''}), {'ai_url': 'http://127.0.0.1:8080'})
        self.assertEqual(model.clean({'ai_forget': True}), {'ai_url': '', 'ai_model': '', 'ai_key': ''})
        self.assertEqual(model.clean({'other': 1}), {})
        # a saved key never follows the address to another server
        saved = {'ai_url': 'https://one.example/v1', 'ai_key': 'k1'}
        self.assertEqual(model.clean({'ai_url': 'https://two.example/v1', 'ai_key': ''}, saved),
                         {'ai_url': 'https://two.example/v1', 'ai_key': ''})
        self.assertEqual(model.clean({'ai_url': 'https://one.example/v1/', 'ai_key': ''}, saved), {'ai_url': 'https://one.example/v1/'})
        self.assertEqual(model.clean({'ai_url': 'https://two.example/v1', 'ai_key': 'k2'}, saved)['ai_key'], 'k2')
        for bad in ({'ai_url': 'ftp://nowhere'}, {'ai_model': 7}, {'ai_key': 'a\nb'}, {'ai_model': 'm' * 121}):
            with self.assertRaises(ValueError):
                model.clean(bad)

    def test_view_never_shows_the_key(self):
        c = {'ai_url': 'https://api.example.com/v1', 'ai_model': 'm', 'ai_key': 'sk-secret'}
        self.assertNotIn('sk-secret', json.dumps(model.view(c)))
        self.assertEqual(model.view(c, remote=True), {'on': True, 'local': False})      # the phone is warned too
        v = model.view(c)
        self.assertEqual((v['on'], v['key'], v['local'], v['host']), (True, True, False, 'api.example.com'))
        self.assertEqual(model.view({})['on'], False)


class Talking(unittest.TestCase):
    def test_ask_sends_the_model_and_key_and_reads_the_answer(self):
        fake = FakeModel(['hello there'])
        try:
            got = model.ask({'ai_url': fake.url, 'ai_model': 'qwen3', 'ai_key': 'k1'}, HI)
        finally:
            fake.close()
        self.assertEqual(got, 'hello there')
        seen = fake.seen[0]
        self.assertEqual(seen['path'], '/v1/chat/completions')
        self.assertEqual((seen['body']['model'], seen['body']['messages'], seen['body']['stream']), ('qwen3', HI, False))
        self.assertEqual(seen['auth'], 'Bearer k1')

    def test_no_key_no_model(self):
        fake = FakeModel(['ok'])
        try:
            model.ask({'ai_url': fake.url}, HI)
        finally:
            fake.close()
        self.assertIsNone(fake.seen[0]['auth'])
        self.assertNotIn('model', fake.seen[0]['body'])

    def test_thinking_and_parts(self):
        fake = FakeModel(['<think>\nweigh it {"not": "this"}\n</think>\n{"a": 1}'])
        try:
            self.assertEqual(model.ask({'ai_url': fake.url}, HI).strip(), '{"a": 1}')
        finally:
            fake.close()
        fake = FakeModel(['x'], reply=lambda t: {'role': 'assistant', 'content': [{'type': 'text', 'text': 'one '}, {'type': 'text', 'text': 'two'}]})
        try:
            self.assertEqual(model.ask({'ai_url': fake.url}, HI), 'one two')
        finally:
            fake.close()
        fake = FakeModel(['x'], reply=lambda t: {'role': 'assistant', 'content': '', 'reasoning_content': 'in here'})
        try:
            self.assertEqual(model.ask({'ai_url': fake.url}, HI), 'in here')
        finally:
            fake.close()

    def test_errors_in_plain_words(self):
        fake = FakeModel(status=404)
        try:
            with self.assertRaises(model.ModelError) as e:
                model.ask({'ai_url': fake.url}, HI)
        finally:
            fake.close()
        self.assertIn('404: check the address and the model', str(e.exception))
        self.assertIn('no such model', str(e.exception))
        fake = FakeModel(['x'], reply=lambda t: {'role': 'assistant', 'content': '  '})
        try:
            with self.assertRaises(model.ModelError) as e:
                model.ask({'ai_url': fake.url}, HI)
        finally:
            fake.close()
        self.assertIn('empty answer', str(e.exception))
        with self.assertRaises(model.ModelError) as e:
            model.ask({'ai_url': 'http://127.0.0.1:9'}, HI, timeout=5)
        self.assertIn('does not answer', str(e.exception))
        with self.assertRaises(model.ModelError):
            model.ask({}, HI)

    def test_a_cut_brief_is_said(self):
        brief = [{'role': 'user', 'content': ' '.join(['word'] * 8000)}]
        fake = FakeModel(['{}', '{}'], usage=lambda body: {'prompt_tokens': 4096, 'completion_tokens': 9})
        try:
            with self.assertRaises(model.ModelError) as e:
                model.ask({'ai_url': fake.url}, brief)
            self.assertIn('read only 4,096 tokens of 8,000 words', str(e.exception))
            self.assertIn('Raise it to 16,000 tokens', str(e.exception))
            self.assertEqual(model.ask({'ai_url': fake.url}, HI), '{}')      # a short question is not cut
        finally:
            fake.close()
        fake = FakeModel(['{}'], usage=lambda body: {'prompt_tokens': 11000})
        try:
            self.assertEqual(model.ask({'ai_url': fake.url}, brief), '{}')     # read whole
        finally:
            fake.close()

    def test_conversation_sends_the_fix_once(self):
        fake = FakeModel(['first', 'second', 'third'])
        checked = []

        def check(t):
            checked.append(t)
            return {'ok': False, 'fix': 'fix ' + t}
        try:
            answer, rounds, got = model.conversation({'ai_url': fake.url}, 'the brief', check, 1)
        finally:
            fake.close()
        self.assertEqual((answer, rounds, checked), ('second', 2, ['first', 'second']))
        self.assertEqual(len(fake.seen), 2)
        self.assertEqual(fake.seen[1]['body']['messages'], [
            {'role': 'user', 'content': 'the brief'}, {'role': 'assistant', 'content': 'first'},
            {'role': 'user', 'content': 'fix first'}])
        # a pass, or nothing to fix, ends it at once
        fake = FakeModel(['fine'])
        try:
            self.assertEqual(model.conversation({'ai_url': fake.url}, 'b', lambda t: {'ok': True}, 1)[1], 1)
        finally:
            fake.close()


class AskMyAI(unittest.TestCase):
    """The app's Ask my AI, through its real server, on a demo workspace."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = os.path.join(cls.tmp.name, 'demo')
        old_six_builds(cls)         # the coach still measures the plan's old six items (coachkit.py)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['demo', root])
        cls.ws = workspace.Workspace(root)
        cls.app = appmod.App(cls.ws, port=0, idle_exit=0, open_browser=False).bind()
        cls.thread = threading.Thread(target=cls.app.serve, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.idle()
        cls.app.server.shutdown()
        cls.thread.join(10)
        cls.tmp.cleanup()

    @classmethod
    def idle(cls):
        for _ in range(240):
            if not cls.app.job.busy and not cls.app.asking['busy']:
                return
            time.sleep(0.5)

    def setUp(self):
        self.idle()
        store = os.path.join(self.ws.root, plans.FILE)
        if os.path.exists(store):
            os.remove(store)
        self.ws.set(ai_url='', ai_model='', ai_key='')

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.app.port, timeout=60)
        h = {'Host': f'127.0.0.1:{self.app.port}', 'X-Elevendash': self.app.token}
        raw = None
        if body is not None:
            raw = json.dumps(body).encode('utf-8')
            h['Content-Type'] = 'application/json'
        c.request(method, path, body=raw, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data.decode('utf-8'))

    def good(self, length='short'):
        """A plan that passes, for the brief Ask my AI is about to send (kept now, so its facts are known)."""
        name = self.call('POST', '/api/coach', {'length': length})[1]['name']
        return name, valid_plan(coach.kept(self.ws.root, name)['pack'], name)

    def connect(self, fake, key='sk-test-1'):
        code, s = self.call('POST', '/api/settings', {'ai_url': fake.url, 'ai_model': 'fake-model', 'ai_key': key})
        self.assertEqual(code, 200)
        return s

    def asked(self, length='short'):
        code, a = self.call('POST', '/api/ask', {'length': length})
        self.assertEqual(code, 202, a)
        for _ in range(240):
            code, a = self.call('GET', '/api/ask')
            if not a['busy']:
                return a['result']
            time.sleep(0.25)
        self.fail('the ask did not end')

    def test_not_connected(self):
        code, r = self.call('POST', '/api/ask', {})
        self.assertEqual(code, 400)
        self.assertIn('connect your AI first', r['error'])
        self.assertEqual(self.call('GET', '/api/status')[1]['ai'], {'on': False, 'url': '', 'model': '', 'key': False,
                                                                   'local': True, 'host': ''})

    def test_settings_and_try_keep_the_key_out_of_the_page(self):
        fake = FakeModel(['ready'])
        try:
            s = self.connect(fake)
            code, t = self.call('POST', '/api/ai/try')
        finally:
            fake.close()
        self.assertEqual((s['ai']['on'], s['ai']['key'], s['ai']['local'], s['ai']['model']), (True, True, True, 'fake-model'))
        self.assertNotIn('sk-test-1', json.dumps(s))
        self.assertEqual((code, t), (200, {'ok': True, 'reply': 'ready'}))
        self.assertEqual(fake.seen[0]['auth'], 'Bearer sk-test-1')
        # an empty key box keeps the key; Remove takes everything
        s = self.call('POST', '/api/settings', {'ai_url': fake.url, 'ai_key': ''})[1]
        self.assertTrue(s['ai']['key'])
        # but not when the address now points at another server: the key is not sent where it was not given
        s = self.call('POST', '/api/settings', {'ai_url': 'http://127.0.0.1:9/v1', 'ai_key': ''})[1]
        self.assertFalse(s['ai']['key'])
        self.assertNotIn('sk-test-1', json.dumps(self.ws.config()))
        s = self.call('POST', '/api/settings', {'ai_forget': True})[1]
        self.assertEqual((s['ai']['on'], s['ai']['key']), (False, False))
        self.assertEqual(self.call('POST', '/api/settings', {'ai_url': 'ftp://x'})[0], 400)

    def test_a_good_answer_is_kept(self):
        name, good = self.good()
        fake = FakeModel([fenced(good)])
        try:
            self.connect(fake)
            r = self.asked()
        finally:
            fake.close()
        self.assertEqual((r['ok'], r['kept'], r['rounds'], r['sent'], r['brief'], r['note']), (True, 'R1', 1, name, name, ''))
        self.assertEqual(r['answer'], fenced(good))
        sent = fake.seen[0]['body']
        with open(os.path.join(self.ws.root, coach.FOLDER, name + '.md'), encoding='utf-8') as f:
            self.assertEqual(sent['messages'], [{'role': 'user', 'content': f.read()}])
        self.assertEqual((sent['model'], fake.seen[0]['auth']), ('fake-model', 'Bearer sk-test-1'))
        self.assertEqual([p['id'] for p in plans.load(self.ws.root)], ['R1'])

    def test_a_failing_answer_gets_the_fix_once(self):
        name, good = self.good()
        bad = changed(good, lambda rx: rx['focus'][0].update(drills=[]))
        fake = FakeModel([fenced(bad), fenced(good)])
        try:
            self.connect(fake)
            r = self.asked()
        finally:
            fake.close()
        self.assertEqual((r['ok'], r['kept'], r['rounds']), (True, 'R1', 2))
        talk = fake.seen[1]['body']['messages']
        self.assertEqual([m['role'] for m in talk], ['user', 'assistant', 'user'])
        self.assertEqual(talk[1]['content'], fenced(bad))
        self.assertTrue(talk[2]['content'].startswith('The dashboard checked your plan'))
        self.assertIn('no drill', talk[2]['content'])
        # failing twice: nothing kept, and the page gets the answer and its problems to decide
        self.setUp()
        fake = FakeModel([fenced(bad), fenced(bad), fenced(good)])
        try:
            self.connect(fake)
            r = self.asked()
        finally:
            fake.close()
        self.assertEqual((r['ok'], r['kept'], r['rounds'], len(fake.seen)), (False, None, 2, 2))
        self.assertTrue(any('no drill' in e for e in r['errors']))
        self.assertEqual(r['answer'], fenced(bad))
        self.assertIsNotNone(r['plan'])
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, plans.FILE)))

    def test_server_trouble_is_said(self):
        fake = FakeModel(status=500)
        try:
            self.connect(fake)
            r = self.asked()
        finally:
            fake.close()
        self.assertIn('answered 500', r['error'])
        self.assertIn('no such model', r['error'])

    def test_stop_waiting(self):
        name, good = self.good()
        fake = FakeModel([fenced(good)], delay=3)
        try:
            self.connect(fake)
            self.assertEqual(self.call('POST', '/api/ask', {'length': 'short'})[0], 202)
            code, a = self.call('POST', '/api/ask', {'length': 'short'})
            self.assertEqual((code, a['busy']), (409, True))
            self.assertTrue(self.call('GET', '/api/status')[1]['ask']['busy'])
            a = self.call('POST', '/api/ask/stop')[1]
            self.assertEqual((a['busy'], a['result']), (False, {'stopped': True}))
            time.sleep(4)               # the answer comes after all, and is dropped
        finally:
            fake.close()
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, plans.FILE)))
        self.assertEqual(self.call('GET', '/api/ask')[1]['result'], {'stopped': True})

    def test_the_phone_is_not_told_the_address(self):
        self.ws.set(ai_url='http://192.168.1.20:11434/v1')
        with self.app.ask_lock:
            self.app.asking['result'] = {'error': 'Your AI at 192.168.1.20:11434 does not answer. Is it running?'}
        self.assertEqual(self.app.ask_view(remote=True)['result'], {'error': 'Your AI does not answer. Is it running?'})
        self.assertIn('192.168.1.20', self.app.ask_view()['result']['error'])
        self.assertEqual(model.view(self.ws.config(), remote=True), {'on': True, 'local': True})
        # an address changed since the error, and a path in one
        self.ws.set(ai_url='http://10.0.0.5:1234/v1')
        with self.app.ask_lock:
            self.app.asking['result'] = {'error': 'The server at 192.168.1.20:11434 did not answer as an OpenAI-style chat server'}
        self.assertNotIn('192.168.1.20', self.app.ask_view(remote=True)['result']['error'])
        with self.app.ask_lock:
            self.app.asking['result'] = {'error': f'Could not write {self.ws.root}{os.sep}export'}
        self.assertNotIn(self.ws.root, self.app.ask_view(remote=True)['result']['error'])

    def test_command_line(self):
        name, good = self.good('standard')
        bad = changed(good, lambda rx: rx['focus'][0].update(drills=[]))
        fake = FakeModel([fenced(bad), fenced(good)])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = cli.main(['--dir', self.ws.root, 'ask', '--url', fake.url, '--model', 'm1'])
        finally:
            fake.close()
        said = out.getvalue()
        self.assertEqual(code, 0, said)
        self.assertIn('sending it the fix message', said)
        self.assertIn('passes the checks after one fix', said)
        self.assertIn('Kept as R1', said)
        self.assertEqual(fake.seen[0]['body']['model'], 'm1')
        # failing twice: the answer is left to correct and check by hand
        self.setUp()
        fake = FakeModel([fenced(bad), fenced(bad)])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = cli.main(['--dir', self.ws.root, 'ask', '--url', fake.url])
        finally:
            fake.close()
        self.assertEqual(code, 1)
        path = os.path.join(self.ws.root, coach.FOLDER, name + '-answer.md')
        with open(path, encoding='utf-8') as f:
            self.assertEqual(f.read(), fenced(bad))
        self.assertIn('run elevendash plan on it', out.getvalue())


if __name__ == '__main__':
    unittest.main()
