"""Share logs (server/panel/log_report.py, /api/log/report*): one .zip for Discord and GitHub, without personal data."""
import json
import os
import random
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):                     # a direct run: never the real save
    _tmp = tempfile.mkdtemp(prefix='oo_log_report_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_tmp, 'save'), os.path.join(_tmp, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import log_report as LR  # noqa: E402
import panel as PN  # noqa: E402


class Cleaning(unittest.TestCase):
    def setUp(self):
        self.clean = LR.Cleaner({'hunter22': LR.GONE, '1234': LR.GONE, 'friend.example.org': '[friend-address]', '': 'x'}, home='/home/thomas')

    def test_personal_data_is_removed(self):
        for text, gone in ((r'client started: C:\Users\Jane Doe\Games\DarkOrbit.exe', 'Jane'), (r"FileNotFoundError: 'C:\\Users\\Jane\\x.json'", 'Jane'),
                           ('C:/Users/Jane/save', 'Jane'), ('/Users/jane/OpenOrbit', 'jane'), (r'Z:\home\jane\game', 'jane'),
                           ('/home/thomas/OpenOrbit/server', 'thomas'), ('guest joined: Pilot (8.8.4.4), id', '8.8.4.4'),
                           ('http 2001:4860:4860::8888: reset', '4860'), ('password is hunter22.', 'hunter22'),
                           ('joined friend server: friend.example.org:8081', 'example'), ('mail jane@example.com', 'jane'),
                           ("GET :8090 /x cookie=dosid=abcdef; a=b body=b'' -> 200", 'abcdef'), ('http://127.0.0.1:8090/?session=Ab_c-1234567#x', 'Ab_c'),
                           ('{"password": "s3cret99"}', 's3cret99'), ('12:00:00 chat: whisper 5 -> /whisper/1_bob/: meet me: now', 'meet'),
                           ('chat: whisper -> bot /whisper/1_bob/: hi there', 'hi there')):
            self.assertNotIn(gone, self.clean(text), text)

    def test_technical_content_stays(self):
        for text in ('12:34:56 <- MoveRequest position=(1,2) target=(51234,4)', 'http 127.0.0.1: reset', 'LAN 192.168.1.20:8081',
                     'GET :8090 /x cookie=None body=b\'\' -> 404', 'chat: /room/1_global/: hello', 'driver 31.0.15.3623', 'client 1.1.121',
                     r'C:\Users\Public\x', 'KeyError: 5'):
            self.assertEqual(self.clean(text), text)

    def test_same_address_keeps_its_number(self):
        self.assertEqual(self.clean('8.8.4.4 1.1.1.1 8.8.4.4'), '[ip-1] [ip-2] [ip-1]')


class Archive(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        Path(p).write_text(text, encoding='utf8', newline='\n')
        return name, p

    def build(self, paths, **kw):
        r = LR.build(os.path.join(self.dir, 'reports'), paths, [('OpenOrbit', 'abc'), ('Runner', None)], **kw)
        with zipfile.ZipFile(r['route']) as z:
            return r, {n: z.read(n).decode('utf8') for n in z.namelist()}

    def test_contents(self):
        self.write('gs.1.log', 'ValueError: previous run\n')
        r, z = self.build([self.write('gs.log', 'Traceback (most recent call last):\n  File "x"\nKeyError: 5\nKeyError: 5\n'), self.write('http.log', ''),
                           ('wine.log', os.path.join(self.dir, 'missing.log'))], details='settings')
        self.assertEqual(list(z), ['report.txt', 'gs.log', 'gs.1.log'])          # empty and missing logs are left out
        self.assertIn('OpenOrbit: abc\n', z['report.txt'])
        self.assertNotIn('Runner', z['report.txt'])
        self.assertTrue(r['facts'].endswith('- gs.log: KeyError: 5 (x2)\n- gs.1.log: ValueError: previous run'), r['facts'])      # newest first

    def test_big_logs_fit_the_upload_limit(self):
        noise = random.Random(1)
        lines = ['%032x' % noise.getrandbits(128) for _k in range(60000)]
        path = self.write('gs.log', 'first line\n' + '\n'.join(lines) + '\nlast line\n')
        r, z = self.build([path], zip_limit=300000)
        self.assertLessEqual(r['size'], 300000)
        self.assertTrue(z['gs.log'].startswith('first line\n'))
        self.assertTrue(z['gs.log'].endswith('last line\n'))
        self.assertIn('bytes left out', z['gs.log'])
        self.assertTrue(all(len(x) == 32 for x in z['gs.log'].splitlines()[1:-1] if x and 'left out' not in x))      # no half lines
        self.assertGreater(os.path.getsize(path[1]), 1000000)                     # the log itself is not touched

    def test_only_the_last_reports_are_kept(self):
        os.makedirs(os.path.join(self.dir, 'reports'))
        for k in range(5):
            self.write('reports/OpenOrbit-logs-2020010%d-000000.zip' % k, 'x')
        self.write('reports/mine.zip', 'x')
        r, z = self.build([self.write('gs.log', 'x\n')])
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, 'reports'))),
                         ['OpenOrbit-logs-20200103-000000.zip', 'OpenOrbit-logs-20200104-000000.zip', r['name'], 'mine.zip'])


class Message(unittest.TestCase):
    def test_fits_one_discord_message(self):
        text = LR.facts([('System', 'x')], ['gs.log: E%d %s' % (k, '`' * 400) for k in range(9)])
        self.assertLessEqual(len(text) + 600 + 20, 2000)          # with the longest description (panel.js maxlength) and the code block
        self.assertNotIn('`', text)
        self.assertIn('E8', text)                                 # the newest error first

    def test_issue_address_stays_openable(self):
        for description in ('It crashed', 'Игра закрылась ' * 40):
            url = LR.issue_url('a/b', description, LR.facts([('System', 'x')], ['gs.log: KeyError: %s' % ('é' * 150)] * 4))
            self.assertLessEqual(len(url), LR.URL_LIMIT)
            self.assertTrue(url.startswith('https://github.com/a/b/issues/new?body='))
            body = parse_qs(urlparse(url).query)['body'][0]
            self.assertIn(description[:20], body)
            self.assertEqual(body.count('```'), 2)


class Api(unittest.TestCase):
    def test_report_and_its_actions(self):
        PN.STATE.pop('report', None)
        with self.assertRaises(PN.Error):
            PN.h_post('/api/log/report_show', {})
        PN.CFG.update({'friend_password': 'hunter22', 'friend_last_address': 'friend.example.org:8081'})
        self.addCleanup(PN.CFG.update, {'friend_password': '', 'friend_last_address': ''})
        Path(PN.PTH.LOGS, 'gs.log').write_text('joined friend.example.org with hunter22 key %s\n' % PN.FRD.key, encoding='utf8')
        r = PN.h_post('/api/log/report', {})
        json.dumps(r)
        with zipfile.ZipFile(r['route']) as z:
            text = '\n'.join(z.read(n).decode('utf8') for n in z.namelist())
        for secret in ('hunter22', 'example.org', PN.FRD.key):
            self.assertNotIn(secret, text)
        for part in ('OpenOrbit: ', 'System: ', 'Client: ', 'Servers: web off, game off', 'Panel settings:', 'gs.log'):
            self.assertIn(part, text + ' '.join(r['files']))
        with mock.patch.object(PN.LR, 'show_file') as show, mock.patch.object(PN.LR, 'copy_file', return_value=False):
            self.assertEqual(PN.h_post('/api/log/report_copy', {}), {'copied': False})
            show.assert_called_once_with(r['route'])              # no clipboard tool: the folder opens instead
        with mock.patch('webbrowser.open') as browser:
            PN.h_post('/api/log/report_issue', {'description': 'It crashed'})
            self.assertIn('github.com/kaanumay/OpenOrbit/issues/new?body=It%20crashed', browser.call_args[0][0])


if __name__ == '__main__':
    unittest.main()
