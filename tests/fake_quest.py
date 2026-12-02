"""A stand-in for Eleven's File Sharing on the Quest, for tests: the same requests (/getListing, /downloadFile,
/uploadFile), files held in memory, and a list of every request it was sent. Runs on 127.0.0.1 on a free port."""
import http.server
import json
import posixpath
import threading
import urllib.parse


class FakeQuest:
    def __init__(self, files=None):
        self.files = dict(files or {})          # 'logs/ALL-....log' -> bytes
        self.requests = []                      # (method, path, query)
        self.lock = threading.Lock()
        quest = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, code, body=b'', ctype='application/octet-stream'):
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(body)

            def _q(self):
                u = urllib.parse.urlsplit(self.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                with quest.lock:
                    quest.requests.append((self.command, u.path, q))
                return u.path, q

            def do_GET(self):
                path, q = self._q()
                with quest.lock:
                    files = dict(quest.files)
                if path == '/getListing':
                    folder = q.get('path', '').strip('/')
                    out = [{'name': posixpath.basename(k), 'path': k, 'type': 'file', 'size': len(v)}
                           for k, v in files.items() if posixpath.dirname(k) == folder]
                    return self._reply(200, json.dumps({'output': out}).encode(), 'application/json')
                if path == '/downloadFile':
                    data = files.get(q.get('path', '').strip('/'))
                    return self._reply(200, data) if data is not None else self._reply(404, b'not found')
                return self._reply(404, b'not found')

            do_HEAD = do_GET

            def do_PUT(self):
                path, q = self._q()
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n)
                if path != '/uploadFile' or not q.get('filename'):
                    return self._reply(404, b'not found')
                with quest.lock:
                    quest.files[posixpath.join(q.get('path', '').strip('/'), q['filename'])] = body
                return self._reply(200, b'ok', 'text/plain')

            def do_DELETE(self):
                self._q()
                return self._reply(405, b'no')

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.server.daemon_threads = True
        self.host = f'127.0.0.1:{self.server.server_address[1]}'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def put(self, path, data):
        with self.lock:
            self.files[path] = data

    def get(self, path):
        with self.lock:
            return self.files.get(path)

    def methods(self):
        with self.lock:
            return [m for m, _, _ in self.requests]

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
