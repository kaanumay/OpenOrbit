"""Audit 2026-11-22 (P3): the game server's panel link (server/control.py, server/panel_channel.py).

- control.py speaks one JSON object per line with no key: a web page in any browser on the machine could POST to 127.0.0.1:8099 and have
  its body lines run as commands ('py' = Python in the server). The first line of such a request is the HTTP request line, never JSON:
  the channel must drop the connection there.
- panel_channel.py read a POST body before checking the key: an unauthenticated request with a huge Content-Length held a handler
  thread reading. The key is checked first now.
"""
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import control          # noqa: E402
import panel_channel    # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def exchange(port, data, timeout=3.0):
    """Sends data, reads until the server closes or the timeout -> the bytes received."""
    c = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    out = b''
    try:
        c.sendall(data)
        end = time.time() + timeout
        while time.time() < end:
            try:
                d = c.recv(65536)
            except socket.timeout:
                break
            if not d:
                break
            out += d
    finally:
        c.close()
    return out


class ControlChannel(unittest.TestCase):
    def setUp(self):
        self.game = types.SimpleNamespace(CURRENT=None, PROFILE=None, log=lambda *a: None)
        self.port = free_port()
        control.Control(self.game, self.port).start()
        end = time.time() + 5
        while time.time() < end:
            try:
                socket.create_connection(('127.0.0.1', self.port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)

    def test_json_lines_still_work(self):
        out = exchange(self.port, b'{"command": "last"}\n{"command": "py", "code": "G.marker = 7\\n_ = G.marker"}\n')
        rows = [json.loads(x) for x in out.decode('utf8').splitlines()]
        self.assertEqual(len(rows), 2, out)
        self.assertTrue(rows[0]['done'] and rows[1]['done'], rows)
        self.assertEqual(rows[1]['result']['value'], 7)

    def test_http_request_from_a_browser_runs_nothing(self):
        body = b'\n{"command": "py", "code": "G.pwned = True"}\n'
        req = (b'POST / HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: text/plain\r\nOrigin: http://evil.example\r\n'
               b'Content-Length: %d\r\n\r\n' % (self.port, len(body))) + body
        exchange(self.port, req)
        time.sleep(0.2)
        self.assertFalse(hasattr(self.game, 'pwned'), 'a browser POST ran a command')


class PanelChannelKeyFirst(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        port, panel_channel.PORT = panel_channel.PORT, 0
        self.addCleanup(setattr, panel_channel, 'PORT', port)
        server = panel_channel.start(types.SimpleNamespace(CURRENT=None), temporary.name, lambda *a: None)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]
        with open(Path(temporary.name) / 'panel_channel.json', encoding='utf8') as fh:
            self.key = json.load(fh)['key'].encode()

    def test_no_key_is_refused_before_the_body_is_read(self):
        out = exchange(self.port, b'POST /shop/buy HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 1000000000\r\n\r\n{')
        self.assertIn(b' 403 ', out[:20], out[:80])

    def test_bad_content_length_gets_an_answer(self):
        out = exchange(self.port, b'POST /shop/buy HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Anahtar: %s\r\nContent-Length: abc\r\n\r\n' % self.key)
        self.assertIn(b' 400 ', out[:20], out[:80])


if __name__ == '__main__':
    unittest.main()
