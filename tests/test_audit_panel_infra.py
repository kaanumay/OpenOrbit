"""Audit 2026-11-22 (P1b): panel infrastructure (processes, client, llm_setup). No real client, Wine, ports or saves: temp folders and fakes."""
import hashlib, io, os, subprocess, sys, tempfile, time, unittest, zipfile
from collections import namedtuple
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_p1b_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, os.path.join(ROOT, 'server', 'panel'))

import processes as PR      # noqa: E402
import client as IST        # noqa: E402
import llm_setup as LLMS    # noqa: E402
import paths as PTH         # noqa: E402


class FakeServer:
    """Stands in for processes.Process: no child process; 'game' in DIES dies at once."""
    DIES = set()

    def __init__(self, name, cmd, console, stop_file=None, env=None):
        self.name, self.cmd, self.console, self.alive = name, cmd, console, False

    def start(self):
        self.alive = self.name not in FakeServer.DIES
        return self

    def stop(self):
        self.alive = False


class ManagerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='oo_p1b_mgr_')
        self.m = PR.Manager(self.tmp, log=lambda *a: None)
        FakeServer.DIES = set()
        listen = lambda port, table=None: any(s.alive and port in PR.PORTS[s.name] for s in self.m.servers.values())
        for p in (mock.patch.object(PR, 'Process', FakeServer), mock.patch.object(PR, 'listening', listen),
                  mock.patch.object(PR, 'port_80_problem', lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_web_left_alone_restarts_with_the_new_save(self):
        """The game server crashed, the web server stayed: PLAY with another save must not keep the web server of the old save."""
        self.m.start_servers('A.json', 's.json')
        self.m.servers['game'].alive = False                       # crash
        self.m.start_servers('B.json', 's.json')
        self.assertIn('--profile=B.json', self.m.servers['web'].cmd)

    def test_server_dying_at_start_does_not_leave_the_other(self):
        FakeServer.DIES = {'game'}
        with self.assertRaises(RuntimeError):
            self.m.start_servers('A.json', 's.json')
        self.assertFalse(self.m.servers['web'].alive)

    def test_failed_web_restart_keeps_a_running_game_server(self):
        """Host with guests: the web server died; a failing web restart must not take the running game server down."""
        self.m.start_servers('A.json', 's.json')
        self.m.servers['web'].alive = False
        FakeServer.DIES = {'web'}
        with self.assertRaises(RuntimeError):
            self.m.start_servers('A.json', 's.json')
        self.assertTrue(self.m.servers['game'].alive)


@unittest.skipUnless(os.name == 'nt', 'Windows: TerminateProcess does not end the children')
class ForcedStopTest(unittest.TestCase):
    def test_forced_stop_ends_the_children(self):
        """A game server that does not answer the stop file is ended with its children (llama-server)."""
        tmp = tempfile.mkdtemp(prefix='oo_p1b_stop_')
        pidf = os.path.join(tmp, 'child.pid')
        code = ('import subprocess, sys, time; c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]); '
                'open(sys.argv[1], "w").write(str(c.pid)); time.sleep(60)')
        p = PR.Process('game', [sys.executable, '-c', code, pidf], os.path.join(tmp, 'c.log'), os.path.join(tmp, '.stop')).start()
        end = time.time() + 20
        while not (os.path.isfile(pidf) and open(pidf).read()) and time.time() < end:
            time.sleep(0.1)
        child = int(open(pidf).read())
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, child)          # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        self.assertTrue(h)
        try:
            p.stop(timeout=0.5)
            gone = k.WaitForSingleObject(h, 5000) == 0
        finally:
            k.CloseHandle(h)
            subprocess.run(['taskkill', '/PID', str(child), '/F'], capture_output=True)
        self.assertTrue(gone, 'the child of the stopped server is still running')


class ClientTest(unittest.TestCase):
    def test_non_numeric_active_version_does_not_crash(self):
        """version.txt names the activated protocol folder; a folder named after the client folder (no digits) must not break check()."""
        tmp = tempfile.mkdtemp(prefix='oo_p1b_ver_')
        vf = os.path.join(tmp, 'version.txt')
        open(vf, 'w', encoding='utf8').write('DarkOrbit\n')
        with mock.patch.object(IST, 'VERSION_FILE', vf):
            self.assertEqual(IST.supported(), IST.SUPPORTED)
        self.assertEqual(IST.vkey('1.1.120-beta'), (1, 1, 120))

    def test_quoted_extra_args_lose_their_quotes(self):
        a = IST.args({'extra_args': '-force-d3d11 -name "two words"', 'width': 1, 'height': 1}, 'c.log')
        self.assertIn('two words', a)
        self.assertNotIn('"two words"', a)
        self.assertIn('-force-d3d11', a)


class Resp:
    def __init__(self, data, start):
        self.data, self.p, self.status = data, start, 206
        self.headers = {'Content-Range': 'bytes %d-%d/%d' % (start, len(data) - 1, len(data)), 'ETag': '"x"'}

    def read(self, n):
        out = self.data[self.p:self.p + n]
        self.p += len(out)
        return out

    def close(self):
        pass


@unittest.skipUnless(LLMS.platform_key(), 'no llama-server build for this processor')
class LlmDiskTest(unittest.TestCase):
    def test_downloaded_model_is_not_counted_again(self):
        """Only the server is missing (e.g. a new llama.cpp version): the 2.5 GB model already on disk must not be asked for again."""
        pk = LLMS.platform_key()
        name = 'llama-server.exe' if sys.platform == 'win32' else 'llama-server'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('build/bin/' + name, b'server')
        data = buf.getvalue()
        fake = dict(url='http://127.0.0.1:9/llama.zip', size=len(data), sha256=hashlib.sha256(data).hexdigest())
        k = os.path.join(PTH.SAVE, 'llm')
        os.makedirs(k, exist_ok=True)
        open(os.path.join(k, LLMS.MODEL['name']), 'wb').write(b'model')
        opener = lambda req, timeout=None: Resp(data, int(req.get_header('Range').split('=')[1].split('-')[0]))
        s = LLMS.LlmSetup(log=lambda *a: None, opener=opener)
        Usage = namedtuple('Usage', 'total used free')
        with mock.patch.dict(LLMS.SERVERS, {pk: fake}), mock.patch.object(LLMS.shutil, 'disk_usage', lambda p: Usage(0, 0, 1 << 30)):
            s._run(pk)
        self.assertEqual(s.d['state'], 'built', s.d['error'])


if __name__ == '__main__':
    unittest.main()
