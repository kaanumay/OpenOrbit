"""Audit 2026-11-22 (P1a, panel core): panel.py handler and API fixes, panel.js polling / timer / navigation fixes.

- refresh_shortcut renews a Windows shortcut that still points to the old icon (server/panel/arayuz/simge.ico);
- the server cannot be stopped or restarted while PLAY is starting the game (launch thread);
- the Logs card's line count reaches the backend (query parameter name);
- POSTs from a foreign page (Origin of another site) are refused, also the token-free /api/closed and /api/show;
- panel.js (run in node with a minimal fake DOM): an exception while drawing does not stop the status poll; re-rendering the Server, Client,
  Panel and Auction pages does not stack intervals; an in-game page answered after the user left does not overwrite the new page.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PANEL_DIR = ROOT / 'server' / 'panel'
if not os.environ.get('OO_SAVE_DIR'):                     # a direct run: never the real save
    _tmp = tempfile.mkdtemp(prefix='oo_p1a_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_tmp, 'save'), os.path.join(_tmp, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(PANEL_DIR))
import panel as PN  # noqa: E402


class Shortcut(unittest.TestCase):
    def test_old_icon_path_is_renewed(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        old = PN.desktop_dir
        PN.desktop_dir = lambda: d
        self.addCleanup(setattr, PN, 'desktop_dir', old)
        if os.name == 'nt':
            name, body = PN.SHORTCUT, ('C:\\oo\\server\\panel\\arayuz\\simge.ico,0').encode('utf-16-le')
        elif sys.platform == 'darwin':
            self.skipTest('macOS: the app bundle copies the icon')
        else:
            name, body = 'openorbit.desktop', b'Icon=/oo/server/panel/arayuz/simge.png\n'
        with open(os.path.join(d, name), 'wb') as fh:
            fh.write(b'\x00' * 16 + body)
        made = []
        self.assertTrue(PN.refresh_shortcut(create=lambda: made.append(1)))
        self.assertEqual(made, [1])
        with open(os.path.join(d, name), 'wb') as fh:       # an up-to-date shortcut is left alone
            fh.write(os.path.join(str(PANEL_DIR), 'ui', 'icon.ico').encode('utf-16-le'))
        self.assertFalse(PN.refresh_shortcut(create=lambda: made.append(2)))
        self.assertEqual(made, [1])


class LaunchGuard(unittest.TestCase):
    def test_stop_and_restart_refused_while_launching(self):
        o = PN.STATE['play']
        was = o['running']
        o['running'] = True
        self.addCleanup(o.__setitem__, 'running', was)
        old = PN.shutdown
        PN.shutdown = lambda: None                              # without the guard /api/close would end this process
        self.addCleanup(setattr, PN, 'shutdown', old)
        for path in ('/api/server/stop', '/api/server/restart', '/api/close'):   # close: BepInEx's hidden warm-up client would be left running
            with self.assertRaises(PN.Error, msg=path) as e:
                PN.h_post(path, {})
            self.assertEqual(str(e.exception), PN._('Launch in progress.'))


class LogLines(unittest.TestCase):
    def test_ui_line_count_reaches_backend(self):
        src = (PANEL_DIR / 'ui' / 'panel.js').read_text(encoding='utf8')
        i = src.index("'/api/log?name='")
        line = src[i:src.index('\n', i)]
        params = [p.split('=')[0].lstrip('&') for p in line.split("'") if p.startswith('&')]
        self.assertEqual(len(params), 1, line)
        os.makedirs(PN.PTH.LOGS, exist_ok=True)
        with open(os.path.join(PN.PTH.LOGS, 'gs.log'), 'w', encoding='utf8') as fh:
            fh.write(''.join('line %d\n' % n for n in range(1500)))
        r = PN.h_get('/api/log', {'name': 'gs.log', params[0]: '200'})
        self.assertEqual(len(r['lines']), 200)
        self.assertEqual(r['lines'][-1], 'line 1499')


class ForeignOrigin(unittest.TestCase):
    def setUp(self):
        self.srv = PN.Server(('127.0.0.1', 0), PN.Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.opened = []
        old = PN.open_window
        PN.open_window = lambda url: self.opened.append(url)
        self.addCleanup(setattr, PN, 'open_window', old)

    def post(self, path, origin, token=None):
        h = {'Content-Type': 'text/plain'}
        if origin:
            h['Origin'] = origin
        if token:
            h['X-Panel-Token'] = token
        try:
            with urlopen(Request('http://127.0.0.1:%d%s' % (self.port, path), data=b'{}', headers=h, method='POST'), timeout=5) as r:
                return r.status
        except HTTPError as e:
            return e.code

    def test_foreign_page_refused(self):
        PN.STATE['window_watched'] = False
        beat = PN.STATE['heartbeat'] = time.monotonic()
        self.assertEqual(self.post('/api/closed', 'https://evil.example'), 403)
        self.assertEqual(PN.STATE['heartbeat'], beat)                  # the window is not considered closed
        self.assertEqual(self.post('/api/show', 'https://evil.example'), 403)
        self.assertEqual(self.post('/api/status', 'https://evil.example', PN.TOKEN), 403)
        time.sleep(0.2)
        self.assertEqual(self.opened, [])

    def test_own_page_and_second_launch_allowed(self):
        PN.STATE['window_watched'] = False
        self.assertEqual(self.post('/api/closed', 'http://127.0.0.1:%d' % self.port), 200)     # sendBeacon from the panel's page
        self.assertEqual(self.post('/api/show', None), 200)                                     # second launch (urlopen: no Origin)
        PN.STATE['heartbeat'] = time.monotonic()


HARNESS = r"""
const vm = require('vm'), fs = require('fs');
class El {
  constructor(tag) { this.tagName = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.replaced = 0; this.value = '';
    this.style = { setProperty() {} }; this.classList = { add() {}, remove() {}, toggle() {}, contains() { return false; } }; }
  setAttribute(k, v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } getAttribute(k) { return this.attrs[k]; }
  addEventListener() {} removeEventListener() {} append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; this.replaced++; } querySelector() { return null; } querySelectorAll() { return []; }
  remove() {} focus() {} scrollIntoView() {} set innerHTML(v) {} get firstChild() { return this.children[0] || null; }
  get isConnected() { return false; }
}
const content = new El('div'), toasts = new El('div'), timeouts = [], intervals = new Set();
let next = 1;
const document = { body: new El('body'), documentElement: {}, visibilityState: 'visible',
  querySelector: s => s.startsWith('meta') ? { content: 't' } : s === '#content' ? content : s === '#toasts' ? toasts : null,
  querySelectorAll: () => [], addEventListener() {}, createElement: t => new El(t), createElementNS: (n, t) => new El(t), createTextNode: s => new El('#text') };
const ctx = vm.createContext({ document, navigator: { languages: ['en'] }, location: { hash: '', reload() {} }, history: { replaceState() {} },
  Node: El, console, fetch: () => Promise.reject(new Error('offline')), addEventListener() {}, innerWidth: 1200, innerHeight: 800,
  setTimeout: (fn) => { timeouts.push(fn); return next++; }, clearTimeout() {},
  setInterval: () => { const id = next++; intervals.add(id); return id; }, clearInterval: id => intervals.delete(id) });
ctx.window = ctx;
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx, { filename: 'panel.js' });
ctx.out = {}; ctx.timeouts = timeouts; ctx.intervals = intervals; ctx.content = content;
vm.runInContext(`(async () => {
  // 1. an exception while drawing must not stop the status poll
  const draw = renderChrome;
  api = async () => ({ panel: {} });
  renderChrome = () => { throw new Error('draw'); };
  await poll().catch(() => {});
  out.poll_rescheduled = timeouts.includes(poll);
  renderChrome = draw;
  // 2. re-rendering a page does not stack its intervals
  const count = async (page, fn, n) => { S.page = page; S.timers.forEach(clearInterval); S.timers = []; for (let i = 0; i < n; i++) await fn(); return S.timers.length; };
  api = async p => p === '/api/panel_settings' ? { when_client_closes: 'close', when_window_closes: 'wait', rotate_logs: true }
    : p === '/api/about' ? { discord: '', root: '', saves: '', logs: '', settings: '', panel: '', version: '1', python: '3', port: 1, old_shortcut: false }
    : p === '/api/game/auction' ? { remaining: { hour: 60, day: 600, week: 6000 }, events: [], lots: [], history: [], credits: 0, uridium: 0, in_station: true, rival: true, increase: 10000, min_value: 10000 }
    : Promise.reject(new Error('none'));
  out.server = [await count('server', renderServer, 1), await count('server', renderServer, 3)];
  out.panel = [await count('panel', renderPanel, 1), await count('panel', renderPanel, 3)];
  const client = { control: { valid: true, compatible: true, issues: [], exe: true, data: true, route: 'C:/x' }, download: { state: 'vacant' }, patch: { required: false },
    settings: { width: 1440, height: 900, window_mode: 'windowed', monitor: 0, extra_args: '', fast_download: false, multi_client: true, multi_client_max: 3 },
    candidates: [], resolutions: [[1440, 900]], screen: null, command: ['x'], runner: null, selected: null, supported: '1.1.119' };
  out.client = [await count('client', () => renderClient(client), 1), await count('client', () => renderClient(client), 3)];
  out.auction = [await count('auction', renderAuction, 1), await count('auction', renderAuction, 3)];
  // 3. an in-game page answered after the user left does not overwrite the page they are on
  const left = {};
  for (const [page, fn] of [['shop', renderShop], ['hangar', renderHangar], ['skylab', renderSkylab], ['auction', renderAuction]]) {
    S.page = 'play'; const before = content.replaced;
    api = async () => { throw new Error('not in game'); };
    await fn();
    left[page] = content.replaced === before;
  }
  S.page = 'play'; const before = content.replaced;
  api = async p => p === '/api/game/auction' ? { remaining: {}, events: [], lots: [], history: [], credits: 0, uridium: 0, in_station: true, rival: true, increase: 1, min_value: 1 } : {};
  await renderAuction();
  left.auction_answered = content.replaced === before;
  out.left = left;
})()`, ctx).then(() => console.log(JSON.stringify(ctx.out)), e => { console.error(e && e.stack || e); process.exit(2); });
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class PanelJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'harness.js')
            with open(p, 'w', encoding='utf8') as fh:
                fh.write(HARNESS)
            r = subprocess.run(['node', p, str(PANEL_DIR / 'ui' / 'panel.js')], capture_output=True, text=True, encoding='utf8', timeout=60)
        finally:
            shutil.rmtree(d, True)
        assert r.returncode == 0, r.stderr
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_poll_survives_draw_error(self):
        self.assertTrue(self.out['poll_rescheduled'])

    def test_rerender_does_not_stack_intervals(self):
        for page in ('server', 'panel', 'client', 'auction'):
            once, thrice = self.out[page]
            self.assertGreater(once, 0, page)
            self.assertEqual(thrice, once, page)

    def test_game_page_does_not_overwrite_after_leaving(self):
        self.assertEqual(self.out['left'], {'shop': True, 'hangar': True, 'skylab': True, 'auction': True, 'auction_answered': True})


if __name__ == '__main__':
    unittest.main()
