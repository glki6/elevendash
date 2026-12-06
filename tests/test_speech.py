"""A speech server of your own for the trainer's tips (speech.py, app.py /api/speak) and Restart the app.
A fake speech server runs on a free local port; nothing goes online."""
import http.client
import http.server
import json
import os
import re
import socketserver
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))

from elevendash import app, backup, diagnose, sample, speech, workspace  # noqa: E402

SOUND = b'ID3\x04fake mp3 bytes'


class FakeSpeech:
    """A speech server in OpenAI's shape: POST …/audio/speech; remembers what it was sent."""

    def __init__(self, status=200, ctype='audio/mpeg', redirect=None):
        self.seen = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n) if n else b''
                outer.seen.append({'method': self.command, 'path': self.path, 'auth': self.headers.get('Authorization'),
                                   'body': json.loads(body) if body else None})
                if redirect:
                    self.send_response(302)
                    self.send_header('Location', redirect)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                data = SOUND if status == 200 else b'{"error": "no"}'
                self.send_response(status)
                self.send_header('Content-Type', ctype if status == 200 else 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_GET = _answer

        self.server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), H)
        self.server.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}/v1'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Addresses(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(speech.endpoint('127.0.0.1:8880'), 'http://127.0.0.1:8880/v1/audio/speech')
        self.assertEqual(speech.endpoint('http://pc:8880/v1/'), 'http://pc:8880/v1/audio/speech')
        self.assertEqual(speech.endpoint('https://api.openai.com/v1'), 'https://api.openai.com/v1/audio/speech')
        self.assertEqual(speech.endpoint('http://h/x/v1/audio/speech?a=1'), 'http://h/x/v1/audio/speech?a=1')
        self.assertEqual(speech.endpoint(''), '')
        for bad in ('ftp://h/v1', 'http://user:pw@h/v1', 'http://h:port/v1', 'http://'):
            with self.assertRaises(ValueError, msg=bad):
                speech.endpoint(bad)

    def test_local_or_online(self):
        for url in ('localhost:8880', 'http://127.0.0.1:8880', 'http://192.168.1.5:8880', 'http://100.101.1.2', 'http://nas.local',
                    'http://mypc:8000', 'http://pc.tail1234.ts.net'):
            self.assertTrue(speech.is_local(url), url)
        for url in ('https://api.openai.com/v1', 'http://8.8.8.8/v1', 'http://example.com'):
            self.assertFalse(speech.is_local(url), url)

    def test_clean(self):
        self.assertEqual(speech.clean({'speech_url': ' http://pc:8880/v1 ', 'speech_key': ''}), {'speech_url': 'http://pc:8880/v1'})
        self.assertEqual(speech.clean({'speech_key': 'sk-123'}), {'speech_key': 'sk-123'})
        self.assertEqual(speech.clean({'speech_forget': True}), {k: '' for k in speech.FIELDS})
        self.assertEqual(speech.clean({'hand': 'left'}), {})
        # a key is never sent to a server it was not given for: another host with the key box empty drops it
        saved = {'speech_url': 'http://pc:8880/v1', 'speech_key': 'sk-123'}
        self.assertEqual(speech.clean({'speech_url': 'http://pc:8880/v1/audio/speech', 'speech_key': ''}, saved), {'speech_url': 'http://pc:8880/v1/audio/speech'})
        self.assertEqual(speech.clean({'speech_url': 'https://api.example.com/v1', 'speech_key': ''}, saved),
                         {'speech_url': 'https://api.example.com/v1', 'speech_key': ''})
        self.assertEqual(speech.clean({'speech_url': 'https://api.example.com/v1', 'speech_key': 'k2'}, saved)['speech_key'], 'k2')
        self.assertEqual(speech.clean({'speech_voice': 'nova'}, saved), {'speech_voice': 'nova'})
        for bad in ({'speech_url': 'ftp://h'}, {'speech_voice': 'a\nb'}, {'speech_model': 'x' * 81}, {'speech_voice': 3}):
            with self.assertRaises(ValueError, msg=str(bad)):
                speech.clean(bad)

    def test_view_keeps_the_key(self):
        c = {'speech_url': 'https://api.openai.com/v1', 'speech_voice': 'nova', 'speech_key': 'sk-secret-value'}
        v = speech.view(c)
        self.assertEqual((v['on'], v['key'], v['local'], v['voice']), (True, True, False, 'nova'))
        self.assertNotIn('sk-secret-value', json.dumps(v))
        self.assertEqual(speech.view(c, remote=True), {'on': True})


class Speak(unittest.TestCase):
    def test_sends_the_tip_and_gets_the_sound(self):
        f = FakeSpeech()
        try:
            c = {'speech_url': f.url, 'speech_voice': 'af_heart', 'speech_voice_zh': 'zf_xiaobei', 'speech_key': 'sk-local-key'}
            sound, ctype = speech.speak(c, '  Aim   higher. ', 'en')
            self.assertEqual((sound, ctype), (SOUND, 'audio/mpeg'))
            sent = f.seen[-1]
            self.assertEqual(sent['path'], '/v1/audio/speech')
            self.assertEqual(sent['auth'], 'Bearer sk-local-key')
            self.assertEqual(sent['body'], {'model': 'tts-1', 'input': 'Aim higher.', 'voice': 'af_heart', 'response_format': 'mp3'})
            speech.speak(c, '瞄高一點。', 'zh')
            self.assertEqual(f.seen[-1]['body']['voice'], 'zf_xiaobei')
            speech.speak({'speech_url': f.url}, 'x', 'zh')                  # no voice set: OpenAI's default name
            self.assertEqual((f.seen[-1]['body']['voice'], f.seen[-1]['auth']), ('alloy', None))
            with self.assertRaises(ValueError):
                speech.speak(c, 'x' * (speech.MAX_TEXT + 1))
        finally:
            f.close()

    def test_problems_in_plain_words(self):
        for status, want in ((401, 'check the key'), (404, 'check the address'), (422, 'check the model and voice'), (500, 'answered 500')):
            f = FakeSpeech(status=status)
            try:
                with self.assertRaisesRegex(speech.SpeechError, want):
                    speech.speak({'speech_url': f.url}, 'x')
            finally:
                f.close()
        f = FakeSpeech(ctype='text/html')
        try:
            with self.assertRaisesRegex(speech.SpeechError, 'did not send back sound'):
                speech.speak({'speech_url': f.url}, 'x')
        finally:
            f.close()
        gone = FakeSpeech()
        url = gone.url
        gone.close()
        with self.assertRaisesRegex(speech.SpeechError, 'does not answer'):
            speech.speak({'speech_url': url}, 'x')
        with self.assertRaisesRegex(speech.SpeechError, 'No speech server'):
            speech.speak({}, 'x')

    def test_key_not_passed_on_to_a_redirect(self):
        other = FakeSpeech()
        f = FakeSpeech(redirect=other.url + '/audio/speech')
        try:
            speech.speak({'speech_url': f.url, 'speech_key': 'sk-local-key'}, 'x')
            self.assertEqual(f.seen[-1]['auth'], 'Bearer sk-local-key')
            self.assertIsNone(other.seen[-1]['auth'])
        finally:
            f.close()
            other.close()


class InTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = workspace.init(os.path.join(cls.tmp.name, 'ws'))
        sample.write_logs(cls.ws.logs)
        cls.fake = FakeSpeech()
        cls.app = app.App(cls.ws, port=0, idle_exit=0, open_browser=False).bind()
        cls.thread = threading.Thread(target=cls.app.serve, daemon=True)
        cls.thread.start()
        cls.app._bind_phone({'ip': '127.0.0.1', 'name': 'pc.example.ts.net'})

    @classmethod
    def tearDownClass(cls):
        cls.app.server.shutdown()
        cls.thread.join(10)
        cls.fake.close()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, phone=False):
        port = self.app.phone_port if phone else self.app.port
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
        h = {'Host': f'pc.example.ts.net:{port}' if phone else f'127.0.0.1:{port}', 'X-Elevendash': self.app.token}
        if phone:
            h['Cookie'] = 'ed_phone=' + self.app.phone_key()
        raw = None
        if body is not None:
            raw = json.dumps(body).encode('utf-8')
            h['Content-Type'] = 'application/json'
        c.request(method, path, body=raw, headers=h)
        r = c.getresponse()
        data, ctype = r.read(), r.getheader('Content-Type')
        c.close()
        return r.status, ctype, data

    def test_1_set_then_speak(self):
        code, _, data = self.call('GET', '/api/status')
        self.assertEqual(json.loads(data)['speech']['on'], False)
        code, _, data = self.call('POST', '/api/speak', {'text': 'Aim higher.'})
        self.assertEqual(code, 502)
        self.assertIn('No speech server', json.loads(data)['error'])
        code, _, data = self.call('POST', '/api/settings', {'speech_url': self.fake.url, 'speech_voice': 'af_heart',
                                                           'speech_key': 'sk-app-test-key'})
        self.assertEqual(code, 200, data)
        s = json.loads(data)
        self.assertEqual((s['speech']['on'], s['speech']['key'], s['speech']['local']), (True, True, True))
        self.assertNotIn('sk-app-test-key', data.decode('utf-8'))      # the key is never sent back
        code, ctype, data = self.call('POST', '/api/speak', {'text': 'Aim higher.', 'lang': 'en'})
        self.assertEqual((code, ctype, data), (200, 'audio/mpeg', SOUND))
        self.assertEqual(self.fake.seen[-1]['auth'], 'Bearer sk-app-test-key')
        # saving again with the key box empty keeps the key
        self.call('POST', '/api/settings', {'speech_url': self.fake.url, 'speech_voice': 'af_bella'})
        self.assertEqual(self.ws.config().get('speech_key'), 'sk-app-test-key')
        self.assertEqual(self.call('POST', '/api/settings', {'speech_url': 'ftp://nope'})[0], 400)
        # pointed at another server with the key box empty: the key is dropped, not sent there
        self.call('POST', '/api/settings', {'speech_url': 'http://localhost:9/v1'})
        self.assertFalse(self.ws.config().get('speech_key'))
        self.call('POST', '/api/settings', {'speech_url': self.fake.url, 'speech_key': 'sk-app-test-key'})
        self.assertEqual(self.ws.config().get('speech_key'), 'sk-app-test-key')

    def test_2_phone_speaks_but_sets_nothing(self):
        code, _, data = self.call('GET', '/api/status', phone=True)
        self.assertEqual(json.loads(data)['speech'], {'on': True})       # neither the address nor the key
        code, ctype, data = self.call('POST', '/api/speak', {'text': 'Aim higher.'}, phone=True)
        self.assertEqual((code, data), (200, SOUND))
        for body in ({'speech_url': 'http://10.9.8.7/v1'}, {'speech_key': 'x' * 10}, {'speech_forget': True}):
            self.assertEqual(self.call('POST', '/api/settings', body, phone=True)[0], 403, body)
        self.assertEqual(self.call('POST', '/api/restart', phone=True)[0], 403)
        self.assertNotEqual(self.ws.config().get('speech_url'), 'http://10.9.8.7/v1')
        # a server that does not answer: the computer is told where, the phone is not
        gone = FakeSpeech()
        url, host = gone.url, gone.url.split('/')[2]
        gone.close()
        self.ws.set(speech_url=url)
        try:
            code, _, data = self.call('POST', '/api/speak', {'text': 'Aim higher.'}, phone=True)
            self.assertEqual(code, 502)
            self.assertEqual(json.loads(data)['error'], 'The speech server does not answer. Is it running?')
            code, _, data = self.call('POST', '/api/speak', {'text': 'Aim higher.'})
            self.assertIn(host, json.loads(data)['error'])
        finally:
            self.ws.set(speech_url=self.fake.url)

    def test_3_key_left_out_of_backups_and_reports(self):
        with self.app.logs_held():      # as the app's own backup: its start-up packing may still be moving the logs
            path, _ = backup.make(self.ws, os.path.join(self.tmp.name, 'b.zip'))
        with zipfile.ZipFile(path) as z:
            kept = json.loads(z.read(workspace.CONFIG))
        self.assertFalse(any(k.startswith('speech') for k in kept))
        text = '\n'.join(diagnose.settings(self.ws))
        self.assertIn('speech_key: set', text)
        self.assertNotIn('sk-app-test-key', text)

    def test_4_forget(self):
        code, _, data = self.call('POST', '/api/settings', {'speech_forget': True})
        self.assertEqual(json.loads(data)['speech'], {'on': False, 'url': '', 'model': '', 'voice': '', 'voice_zh': '', 'key': False,
                                                     'local': True})
        self.assertFalse(self.ws.config().get('speech_key'))


class Restart(unittest.TestCase):
    def test_command(self):
        with mock.patch.object(app.subprocess, 'Popen') as popen:
            app.start_again('C:/somewhere', 8737)
        args, kw = popen.call_args
        self.assertEqual(args[0][-6:], ['--dir', 'C:/somewhere', 'app', '--no-browser', '--port', '8737'])
        self.assertEqual(kw['cwd'], 'C:/somewhere')
        if os.name == 'nt':
            self.assertTrue(kw['creationflags'] & app.subprocess.DETACHED_PROCESS)
        else:
            self.assertTrue(kw['start_new_session'])

    def test_restart_stops_then_starts_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            started = []
            with mock.patch.object(app, 'start_again', lambda root, port: started.append((root, port))), \
                    mock.patch.object(app, 'lower_priority', lambda: None):
                t = threading.Thread(target=app.run, args=(ws.root,), kwargs={'port': 0, 'open_browser': False, 'say': lambda *a: None},
                                     daemon=True)
                t.start()
                state = os.path.join(ws.root, app.STATE)
                for _ in range(100):
                    if os.path.exists(state):
                        break
                    t.join(0.1)
                with open(state, encoding='utf-8') as f:
                    port = json.load(f)['port']
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
                c.request('GET', '/api/hello', headers={'Host': f'127.0.0.1:{port}'})
                self.assertEqual(json.loads(c.getresponse().read())['pid'], os.getpid())
                c.request('GET', '/', headers={'Host': f'127.0.0.1:{port}'})
                token = re.search(r'"token": ?"([^"]+)"', c.getresponse().read().decode('utf-8')).group(1)
                c.request('POST', '/api/restart', headers={'Host': f'127.0.0.1:{port}', 'X-Elevendash': token})
                self.assertEqual(c.getresponse().status, 200)
                c.close()
                t.join(15)
            self.assertFalse(t.is_alive())
            self.assertEqual(started, [(ws.root, port)])
            self.assertFalse(os.path.exists(state))           # let go of before the new app starts


if __name__ == '__main__':
    unittest.main()
