"""Audit 2026-11-22 (PS, panel sweep): the leftovers of P1a, P1b, P2 and P3 closed.

No real client, Wine, ports or saves: temp folders (the runner's OO_SAVE_DIR) and fakes.
"""
import io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_ps_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
os.environ.pop('OO_WORLD', None)
ROOT = Path(__file__).resolve().parents[1]
PANEL_DIR = ROOT / 'server' / 'panel'
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(PANEL_DIR))
import game_data as DATA      # noqa: E402
import processes as PR        # noqa: E402
import worlds as WLD          # noqa: E402
import panel as PN            # noqa: E402


# ------------------------------------------------------------------ processes (P1b-09, P1b-12, listeners once)
class Processes(unittest.TestCase):
    def test_descendants_walks_the_tree(self):
        out = '  10   1\n  11  10\n  12  11\n  13   1\n  14  10\n'
        with mock.patch.object(PR.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, out, '')):
            self.assertEqual(sorted(PR.descendants(10)), [11, 12, 14])

    def test_forced_stop_signals_the_children_off_windows(self):
        """Linux/macOS: the server is terminated, then the children read before it (llama-server) get SIGTERM."""
        p = PR.Process('game', ['x'], os.path.join(tempfile.mkdtemp(), 'c.log'))
        p.proc = mock.Mock(pid=10)
        p.proc.poll.return_value = None
        p.proc.wait.side_effect = [None]
        killed = []
        with mock.patch.object(PR.os, 'name', 'posix'), mock.patch.object(PR, 'descendants', return_value=[11, 12]), \
                mock.patch.object(PR.os, 'kill', lambda pid, sig: killed.append(pid), create=True):
            p.stop(timeout=0)
        p.proc.terminate.assert_called_once()
        self.assertEqual(killed, [11, 12])

    def test_console_handle_closed_when_start_fails(self):
        d = tempfile.mkdtemp()
        p = PR.Process('web', ['nope'], os.path.join(d, 'web_console.log'))
        with mock.patch.object(PR.subprocess, 'Popen', side_effect=OSError('no python')):
            with self.assertRaises(OSError):
                p.start()
        os.replace(p.console, p.console + '.x')                 # Windows: fails while a handle is open
        shutil.rmtree(d, True)

    def test_status_reads_the_port_table_once(self):
        n = []
        with mock.patch.object(PR, 'listeners', lambda: n.append(1) or {}):
            PN.status()
        self.assertEqual(len(n), 1)


# ------------------------------------------------------------------ client, updater, Discord, markers
class Infrastructure(unittest.TestCase):
    def test_client_found_under_a_bracket_folder(self):
        import client as IST
        root = os.path.join(tempfile.mkdtemp(), 'proj [1]')
        c = os.path.join(root, 'DarkOrbit_Version1.1.119')
        os.makedirs(os.path.join(c, 'DarkOrbit_Data'))
        open(os.path.join(c, 'DarkOrbit.exe'), 'wb').close()
        with mock.patch.object(IST, 'ROOT', root):
            found = [os.path.normcase(x['route']) for x in IST.candidates()]
        self.assertIn(os.path.normcase(os.path.normpath(c)), found)

    def test_failed_zip_install_restores_the_old_version(self):
        import updater as G
        root = tempfile.mkdtemp()
        old = {'OpenOrbit Panel.pyw': b'pyw', 'server/panel/panel.py': b'panel v1', 'server/game.py': b'game v1', 'server/a.py': b'a1'}
        new = {'OpenOrbit Panel.pyw': b'pyw', 'server/panel/panel.py': b'panel v2', 'server/game.py': b'game v2', 'server/b.py': b'b2'}
        for rel, data in old.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            open(os.path.join(root, rel), 'wb').write(data)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            for rel, data in new.items():
                z.writestr('top/' + rel, data)
        u = G.Updater(root, os.path.join(root, 'server', 'save'), log=lambda s: None, go=None)
        u._download = lambda sha: buf.getvalue()
        u.tree = lambda sha: set(old)
        u.installed = lambda fresh=False: {'version': 'a' * 40, 'date': None, 'style': 'zip'}
        real, n = os.replace, []

        def replace(a, b):
            n.append(1)
            if len(n) == 3:                              # the third rename fails (a locked file)
                raise PermissionError('locked')
            return real(a, b)
        with mock.patch.object(G.os, 'replace', replace):
            with self.assertRaises(PermissionError):
                u._install_zip({'version': 'b' * 40})
        for rel, data in old.items():
            self.assertEqual(open(os.path.join(root, rel), 'rb').read(), data, rel)
        self.assertFalse(os.path.exists(os.path.join(root, 'server', 'b.py')))
        left = [f for dp, dn, fn in os.walk(root) for f in fn if f.endswith('.guncelleme')]
        self.assertEqual(left, [])

    @unittest.skipUnless(os.name == 'nt', 'Windows named pipe')
    def test_discord_pipe_read_times_out(self):
        import discord_rp as DRP
        from multiprocessing.connection import Listener
        name = r'\\.\pipe\oo_ps_%d' % os.getpid()
        ls = Listener(name, family='AF_PIPE')
        held = []
        threading.Thread(target=lambda: held.append(ls.accept()), daemon=True).start()
        c = DRP.Connection()
        c.TIMEOUT = 0.5
        for _ in range(50):
            try:
                c.f = open(name, 'r+b', buffering=0)
                break
            except OSError:
                time.sleep(0.05)
        t = time.time()
        with self.assertRaises(OSError):
            c.request(0, {'v': 1})                      # Discord never answers the handshake
        self.assertLess(time.time() - t, 3)
        c.close()
        ls.close()

    def test_install_markers_written_whole(self):
        import client_patch as PATCH
        import llm_setup as LLMS
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'BepInEx'))
        PATCH._write_registry(d, {'bepinex': 'x'})
        self.assertEqual(PATCH._registry(d)['bepinex'], 'x')
        self.assertEqual(os.listdir(os.path.join(d, 'BepInEx')), ['openorbit.json'])
        s = LLMS.LlmSetup(lambda *a: None)
        os.makedirs(s.folder(), exist_ok=True)
        s._write({'version': 'v'})
        self.assertEqual(json.load(open(os.path.join(s.folder(), 'install.json'), encoding='utf8')), {'version': 'v'})
        self.assertFalse(os.path.exists(os.path.join(s.folder(), 'install.json.tmp')))

    def test_shutdown_closes_the_warm_up_client(self):
        import client_patch as PATCH
        p = mock.Mock()
        PATCH.WARMING.append(p)
        try:
            with mock.patch.object(PATCH.PR, 'close_client') as close, mock.patch.object(PATCH, 'warmup_processes', return_value=[]):
                PATCH.stop_warm_up()
            close.assert_called_once_with(p)
        finally:
            PATCH.WARMING.remove(p)

    def test_protocol_version_folder_name_is_usable(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'il2cpp'))
        import protocol_update as PU
        seen = {}
        with mock.patch.object(PU, 'version_of', return_value=None), mock.patch.object(PU, 'generate', lambda f, out, log: seen.update(out=out)), \
                mock.patch.object(PU, 'normalize', return_value=([], [])), mock.patch.object(PU, 'compare', return_value={}), \
                mock.patch.object(PU, 'write_report'), mock.patch.object(PU, 'server_names', return_value=[]):
            r = PU.run(os.path.join(tempfile.mkdtemp(), 'DarkOrbit Unity (2)'), log=lambda *a: None)
        self.assertRegex(r['version'], r'^[0-9A-Za-z._-]+$')          # protocol_builds.activate accepts it


# ------------------------------------------------------------------ panel core (P1a)
class PanelCore(unittest.TestCase):
    def test_dead_routes_are_gone(self):
        for path in ('/api/save_profile', '/api/item_list'):
            with self.assertRaises(PN.Error):
                PN.h_get(path, {'id': 'x'})
        with self.assertRaises(PN.Error):
            PN.h_post('/api/saves/edit', {'id': 'x', 'values': {}})
        self.assertFalse(hasattr(PN.SAV, 'edit') or hasattr(PN.SAV, 'loot_list'))

    def test_bad_log_row_is_a_translated_error(self):
        with self.assertRaises(PN.Error):
            PN.h_get('/api/log', {'name': 'gs.log', 'row': 'abc'})

    def test_config_errors_in_the_panel_language(self):
        import config as C
        import lang as D
        old = D._selected
        D.bind(lambda: 'tr')
        try:
            with self.assertRaises(ValueError) as e:
                C.clean('no_such_setting', 1)
            self.assertEqual(str(e.exception), D.mapping('tr')['Invalid value: %s'] % 'no_such_setting')
        finally:
            D.bind(old)

    def test_launch_claimed_once(self):
        o = PN.STATE['play']
        o['running'] = False
        started = []
        with mock.patch.object(PN, 'launch', lambda *a: (started.append(1), time.sleep(0.3), o.update(running=False))):
            errs = []

            def go():
                try:
                    PN.start_launch()
                except PN.Error as e:
                    errs.append(e)
            ts = [threading.Thread(target=go) for _ in range(8)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            time.sleep(0.4)
        self.assertEqual(len(started), 1)
        self.assertEqual(len(errs), 7)

    def test_banners_fetched_by_one_thread(self):
        PN.BANNERS.update(names={'s1': 'nope_banner'}, missing=set(), thread=None)
        n = []
        gate = threading.Event()

        def fetch(names):
            n.append(1)
            PN.BANNERS['thread'] = threading.Thread(target=gate.wait, daemon=True)
            PN.BANNERS['thread'].start()
        with mock.patch.object(PN, 'fetch_banners', fetch):
            ts = [threading.Thread(target=PN.season_banners) for _ in range(6)]
            [t.start() for t in ts]
            [t.join() for t in ts]
        gate.set()
        self.assertEqual(len(n), 1)

    def test_window_language_only_when_chosen(self):
        got = []
        with mock.patch.object(PN, 'browser', return_value=sys.executable), mock.patch.object(PN.subprocess, 'Popen', lambda a, **k: got.append(a)):
            with mock.patch.object(PN.CFG, 'get', lambda k: None if k == 'lang' else PN.CFG.d.get(k)):
                PN.open_window('http://x/')
            with mock.patch.object(PN.CFG, 'get', lambda k: 'en' if k == 'lang' else PN.CFG.d.get(k)):
                PN.open_window('http://x/')
        self.assertFalse(any(a.startswith('--lang') for a in got[0]))
        self.assertIn('--lang=en-US', got[1])

    def test_lone_web_server_blocks_the_update(self):
        s = mock.Mock(alive=True)
        with mock.patch.dict(PN.MANAGER.servers, {'web': s}, clear=True):
            self.assertFalse(PN.idle())

    def test_wine_log_rotated_off_windows(self):
        src = (PANEL_DIR / 'panel.py').read_text(encoding='utf8')
        i = src.index('launcher.rotate_logs(PTH.LOGS')
        self.assertIn("('wine.log',)", src[i:src.index('\n', i + 120)])        # PLAY's rotation list (launch)

    def test_newer_save_format_warned(self):
        import save_migration as SM
        p = os.path.join(PN.PTH.SAVE, SM.STAMP)
        old = open(p, encoding='utf8').read() if os.path.isfile(p) else None
        os.makedirs(PN.PTH.SAVE, exist_ok=True)
        json.dump({'version': SM.VERSION + 1}, open(p, 'w', encoding='utf8'))
        try:
            self.assertTrue(any(str(SM.VERSION + 1) in w['text'] for w in PN.warnings(None, {})))
        finally:
            if old is None:
                os.remove(p)
            else:
                open(p, 'w', encoding='utf8').write(old)

    def test_game_channel_bot_reasons(self):
        os.makedirs(PN.PTH.LOGS, exist_ok=True)
        json.dump({'port': 1, 'key': 'k'}, open(os.path.join(PN.PTH.LOGS, 'panel_channel.json'), 'w'))
        for code, reason, want in ((409, 'bots are not on', 'The bots are still loading: try again in a moment.'),
                                   (404, 'no such bot', 'This bot was added while the game was running: it can be edited once the server restarts.'),
                                   (409, 'game not connected', 'Opens once you have logged in to the game.')):
            err = HTTPError('http://x', code, 'x', {}, io.BytesIO(json.dumps({'error': reason}).encode()))
            with mock.patch.object(PN.MANAGER, 'running', return_value=True), mock.patch.object(PN, 'urlopen', side_effect=err):
                with self.assertRaises(PN.Error) as e:
                    PN.game_channel('/bot/edit', {})
            self.assertEqual(str(e.exception), PN._(want))

    def test_malformed_world_request_is_400(self):
        did = WLD.create('PS malformed')
        qid = next(iter(WLD.raw('quests.json')['quests']))
        with self.assertRaises(PN.Error):                       # c['id'] of an int: TypeError before, a 500 "Unexpected error"
            PN.h_post('/api/world/quest', {'world': did, 'id': qid, 'changes': {'conditions': [5]}})


# ------------------------------------------------------------------ World Editor (P2 S-01 … S-10)
class Worlds(unittest.TestCase):
    def setUp(self):
        self.did = WLD.create('PS %d' % id(self))
        self.std_quest = next(k for k, q in WLD.raw('quests.json')['quests'].items() if WLD._leaves(q['root']))

    def test_imported_alien_cannot_bring_its_own_behavior(self):
        bad = {'summon_on_hit': {'type': 'no_such_type', 'count': 5}}
        base = WLD.raw('npc.json')['types']['84']
        data = {'openorbit_world': 1, 'name': 'Bad aliens', 'patches': {'npc.json': {
            '/types/84': dict(base, hp=1234, behavior=bad, npc_id='x'),
            '/types/custom_1': dict(base, name='C', model='84', behavior=bad, range='far'),
            '/types/evil': dict(base, model='84')}}}
        did, report = WLD.import_(data)
        t = WLD.world_data(did, 'npc.json')['types']
        self.assertEqual(t['84']['hp'], 1234)
        self.assertEqual(t['84'].get('behavior'), base.get('behavior'))
        self.assertEqual(t['84'].get('npc_id'), base.get('npc_id'))
        self.assertNotIn('behavior', t['custom_1'])
        self.assertNotIn('range', t['custom_1'])
        self.assertNotIn('evil', t)

    def test_imported_quest_tree_is_the_games(self):
        q = WLD.raw('quests.json')['quests'][self.std_quest]
        c = WLD._leaves(q['root'])[0]
        junk = {'root': {'modifier': [{'condition': {'id': c['id'], 'targetValue': 7, 'type': 'x'}}, {'condition': 5}]},
                'level': 3, 'rewards': [['no_such_loot', 5], ['currency_credits', 10]], 'previous': ['abc', 99999999]}
        did, report = WLD.import_({'openorbit_world': 1, 'name': 'Bad quest', 'patches': {'quests.json': {'/quests/' + self.std_quest: junk}}})
        w = WLD.world_data(did, 'quests.json')['quests'][self.std_quest]
        self.assertEqual(len(WLD._leaves(w['root'])), len(WLD._leaves(q['root'])))
        self.assertEqual(WLD._leaves(w['root'])[0]['targetValue'], 7)
        self.assertEqual(WLD._leaves(w['root'])[0]['type'], c['type'])
        self.assertEqual(w['rewards'], [['currency_credits', 10]])
        self.assertEqual(w['previous'], [])
        self.assertEqual(w['level'], 3)

    def test_prerequisite_cycle_refused(self):
        a = WLD.new_quest(self.did, 'A', 1, [{'type': 'box', 'target': 1}], [])
        b = WLD.new_quest(self.did, 'B', 1, [{'type': 'box', 'target': 1}], [])
        WLD.save_quest(self.did, b, {'previous': [a]})
        with self.assertRaises(WLD.WorldError):
            WLD.save_quest(self.did, a, {'previous': [b]})

    def test_new_quest_ids_differ_between_worlds(self):
        other = WLD.create('PS other %d' % id(self))
        a = WLD.new_quest(self.did, 'A', 1, [{'type': 'box', 'target': 1}], [])
        b = WLD.new_quest(other, 'B', 1, [{'type': 'box', 'target': 1}], [])
        self.assertNotEqual(a, b)
        did, _r = WLD.import_(WLD.export(self.did))                 # the import gets a free id too
        mine = [int(DATA.path_parts(y)[1]) for y in WLD.read(did)['patches']['quest_extras.json']]
        self.assertNotIn(a, mine)
        self.assertNotIn(b, mine)

    def test_sub_map_id_fits_in_32_bits(self):
        q = WLD.new_quest(self.did, 'M', 1, [{'type': 'box', 'target': 1, 'map': ['1-1']}], [])
        root = WLD.world_data(self.did, 'quest_extras.json')['quests'][str(q)]['root']
        ids = [s['id'] for c in WLD._leaves(root) for s in c['subConditions']] + [c['id'] for c in WLD._leaves(root)]
        self.assertTrue(ids and all(0 < i < 2 ** 31 for i in ids), ids)
        self.assertEqual(len(set(ids)), len(ids))

    def test_event_periods(self):
        ev = WLD.raw('events.json')['events']
        key = next(k for k, e in ev.items() if any(not str(r[0])[:4].isdigit() and len(r[0]) != 5 for r in e.get('periods', [])))
        rows = [r[:2] for r in ev[key]['periods']]
        WLD.patch(self.did, 'events.json', '/events/' + key, {'world_status': 'on', 'periods': rows})     # the game's own rows pass
        self.assertEqual(WLD.world_data(self.did, 'events.json')['events'][key]['world_status'], 'on')
        with self.assertRaises(WLD.WorldError):
            WLD.patch(self.did, 'events.json', '/events/' + key, {'periods': rows + [['2030-05-10', '2030-05-01']]})

    def test_level_thresholds_capped_at_signed_64_bit(self):
        lv = [x[1] for x in WLD.raw('levels.json')['levels']]
        lv[-1] = 10 ** 20
        WLD.patch(self.did, 'levels.json', '/levels', lv)
        self.assertLessEqual(WLD.world_data(self.did, 'levels.json')['levels'][-1][1], 2 ** 62)

    def test_map_routes_need_a_game_map_id(self):
        self.assertFalse(WLD.allowed('map_layout.json', '/maps/x'))
        self.assertFalse(WLD.allowed('npc.json', '/maps/x/npc'))
        for f, y, v in (('map_layout.json', '/maps/99999', {}), ('npc.json', '/maps/99999/bonus_boxes', 3), ('map_layout.json', '/maps/5', {DATA.DELETE: True})):
            with self.assertRaises(WLD.WorldError, msg=y):
                WLD.patch(self.did, f, y, v)

    def test_world_file_rename_retried_when_locked(self):
        real, n = os.replace, []

        def replace(a, b):
            n.append(1)
            if len(n) < 3:
                raise PermissionError('reader')
            return real(a, b)
        with mock.patch.object(WLD.os, 'replace', replace):
            WLD.update(self.did, name='Renamed')
        self.assertEqual(WLD.read(self.did)['name'], 'Renamed')


# ------------------------------------------------------------------ saves and editor (S-05, S-06, booster alias)
class SavesEditor(unittest.TestCase):
    def test_card_progress_uses_the_saves_world(self):
        did = WLD.create('PS levels')
        lv = [x[1] * 2 for x in WLD.raw('levels.json')['levels']]
        WLD.patch(did, 'levels.json', '/levels', lv)
        sid = PN.SAV.create('PS lv', 'PsLevel', 1)
        PN.SAV.set_meta(sid, world=did)
        s = PN.SAV.summary(sid)
        self.assertEqual(s['next_level'], lv[s['level']])                # level n+1's threshold (index n)

    def fake(self, d):
        pr = mock.Mock(d=d)
        pr.equipped_ids.return_value = set()
        return pr, mock.Mock()

    def test_deleted_item_records_go_too(self):
        import save_editor as SE
        d = {'items': {'5': 'x'}, 'item_level': {'5': 1}, 'unstable': {'5': {}}, 'particle': {'5': 1}, 'qfc': {'5': {}}, 'resonators': {'5': {}}}
        pr, m = self.fake(d)
        SE.op_delete(pr, m, {'items': [5]})
        self.assertEqual([k for k, v in d.items() if '5' in v], [])

    def test_booster_alias_stored_as_its_kinds(self):
        import save_editor as SE
        import booster as BOOSTER
        alias, parts = next(iter(BOOSTER.ALIAS.items()))
        d = {'boosters': {alias: {'end_time': 0, 'remaining': 5.0}}}
        pr, m = self.fake(d)
        SE.op_booster(pr, m, {'durations': {alias: 3600}})
        self.assertEqual(sorted(d['boosters']), sorted(x for x, _h in parts))
        self.assertTrue(all(BOOSTER.B['kinds'].get(k) is not None for k in d['boosters']))
        SE.op_booster(pr, m, {'durations': {alias: 0}})
        self.assertEqual(d['boosters'], {})


# ------------------------------------------------------------------ bots (P3-10, P3-14)
class Bots(unittest.TestCase):
    def test_damaged_pack_listed_and_deletable(self):
        import bots as BT
        os.makedirs(BT.folder(), exist_ok=True)
        p = os.path.join(BT.folder(), 'ps_broken.json')
        json.dump({'name': 'x', 'world': 'standard'}, open(p, 'w', encoding='utf8'))       # no roster, no mode
        e = {x['id']: x for x in PN.h_get('/api/bots', {})['entries']}
        self.assertTrue(e['ps_broken']['corrupt'])
        self.assertNotEqual(BT.world_pack('standard'), 'ps_broken')                # never given to the server
        PN.h_post('/api/bot/delete', {'id': 'ps_broken'})
        self.assertFalse(os.path.exists(p))

    def test_live_rename_keeps_the_server(self):
        import bots as BT
        path = os.path.join(tempfile.mkdtemp(), 'pack.json')
        open(path, 'w').write('{"a": 1}')
        old_bot = getattr(PN.MANAGER, 'bot', None)
        PN.MANAGER.bot = PR.bot_signature(path)
        try:
            with mock.patch.object(BT, 'file_path', return_value=path), mock.patch.object(PN, 'is_pack_running', return_value=True), \
                    mock.patch.object(BT, 'bot_name', lambda *a, **k: open(path, 'w').write('{"a": 2}')), \
                    mock.patch.object(PN, 'game_channel', return_value={}), mock.patch.object(PN, 'bot_get', return_value={}):
                PN.bot_post('/api/bot/name', {'id': 'p', 'no': 1, 'name': 'N'})
            self.assertEqual(PN.MANAGER.bot, PR.bot_signature(path))      # no "restart needed" for a change already in the game
        finally:
            PN.MANAGER.bot = old_bot


# ------------------------------------------------------------------ panel.js (P1a-18, P1a-21)
HARNESS = r"""
const vm = require('vm'), fs = require('fs');
class El {
  constructor(tag) { this.tagName = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.value = ''; this.disabled = false;
    this.style = { setProperty() {} }; this.classList = { add() {}, remove() {}, toggle() {}, contains() { return false; } }; }
  setAttribute(k, v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } getAttribute(k) { return this.attrs[k]; }
  addEventListener() {} removeEventListener() {} append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; } querySelector() { return null; } querySelectorAll() { return this.kids || []; }
  remove() {} focus() { ctx.document.activeElement = this; } scrollIntoView() {} set innerHTML(v) {} get firstChild() { return this.children[0] || null; }
  getClientRects() { return [1]; } get isConnected() { return false; }
}
const content = new El('div'), toasts = new El('div'), timeouts = [];
const document = { body: new El('body'), documentElement: {}, visibilityState: 'visible', activeElement: null,
  querySelector: s => s.startsWith('meta') ? { content: 't' } : s === '#content' ? content : s === '#toasts' ? toasts : null,
  querySelectorAll: () => [], addEventListener() {}, createElement: t => new El(t), createElementNS: (n, t) => new El(t), createTextNode: s => new El('#text') };
const ctx = vm.createContext({ document, navigator: { languages: ['en'] }, location: { hash: '', reload() {} }, history: { replaceState() {} },
  Node: El, console, fetch: () => Promise.resolve({ status: 500, ok: false, json: async () => ({ error: 'boom' }) }), addEventListener() {},
  innerWidth: 1200, innerHeight: 800, setTimeout: fn => { timeouts.push(fn); return 1; }, clearTimeout() {}, setInterval: () => 1, clearInterval() {} });
ctx.window = ctx;
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx, { filename: 'panel.js' });
ctx.out = {}; ctx.El = El;
vm.runInContext(`(async () => {
  renderChrome = () => {};
  await poll();
  out.error = [S.offline, S.statusError];
  fetch = () => Promise.reject(new Error('down'));
  await poll();
  out.down = [S.offline, S.statusError];
  const box = new El('div'), a = new El('button'), b = new El('button'), outside = new El('button');
  box.kids = [a, b];
  const ev = shift => ({ shiftKey: shift, prevented: false, preventDefault() { this.prevented = true; } });
  b.focus(); let e = ev(false); trapTab(e, box); out.wrap = [e.prevented, document.activeElement === a];
  a.focus(); e = ev(true); trapTab(e, box); out.back = [e.prevented, document.activeElement === b];
  a.focus(); e = ev(false); trapTab(e, box); out.inside = e.prevented;
  outside.focus(); e = ev(false); trapTab(e, box); out.outside = [e.prevented, document.activeElement === a];
  out.money = formatMoney('credits', 5).endsWith(' C.') && formatMoney('uridium', 5).endsWith(' U.');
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

    def test_status_error_is_not_panel_closed(self):
        self.assertEqual(self.out['error'], [False, 'boom'])
        self.assertEqual(self.out['down'], [True, None])

    def test_tab_stays_in_the_dialog(self):
        self.assertEqual(self.out['wrap'], [True, True])
        self.assertEqual(self.out['back'], [True, True])
        self.assertFalse(self.out['inside'])
        self.assertEqual(self.out['outside'], [True, True])

    def test_format_money(self):
        self.assertTrue(self.out['money'])


if __name__ == '__main__':
    unittest.main()
