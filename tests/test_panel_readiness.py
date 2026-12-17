"""Development wave 2026-11-23 (PB, panel): readiness of the plugin and the game images, sharing a settings template, bot load and the
slow-loop warning on the live card.

- template code: round trip (name, every value type, a full template stays short), whitespace from a chat copy, every refusal (empty, not a
  string, foreign prefix, newer format, truncated, damaged, oversized code, compression bomb, wrong JSON shape), unknown keys and event
  choices dropped, wrong types refused, out-of-range values clamped like settings.clean; the API: export of a template and of the current
  settings, export to a file and import from it (dialogs mocked), name collision only with overwrite, the file name never taken from the code;
- readiness: the state of client / plugin / images from the files; "Prepare the game images" with the BepInEx installer mocked and a fake
  client (python) for the warm-up and the image dump: the whole chain, refusal while a client runs or a launch is in progress, a failed
  install, a client that exits without images, Stop during the dump (nothing half ready, the client closed);
- live status: aliens without bot ships, bot ships on the map, the loop's slow threshold, the bot pack's online count;
- panel.js (node, minimal fake DOM): the readiness card only while something is missing, the slow-loop rule, the history and the live card.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL_DIR = ROOT / 'server' / 'panel'
if not os.environ.get('OO_SAVE_DIR'):                     # a direct run: never the real save
    _tmp = tempfile.mkdtemp(prefix='oo_pb_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_tmp, 'save'), os.path.join(_tmp, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(PANEL_DIR))
import panel as PN  # noqa: E402
import client_patch as PATCH  # noqa: E402
import settings as SET  # noqa: E402
import live_status as LS  # noqa: E402
import world as W  # noqa: E402


def pack(obj, prefix=None, raw=None):
    data = raw if raw is not None else json.dumps(obj).encode('utf8')
    return (prefix or PN.TEMPLATE_PREFIX) + base64.urlsafe_b64encode(zlib.compress(data)).decode().rstrip('=')


class TemplateCode(unittest.TestCase):
    def refused(self, code, text):
        with self.assertRaises(PN.Error) as e:
            PN.read_template_code(code)
        self.assertIn(PN._(text).split('%s')[0], str(e.exception))

    def test_round_trip(self):
        values = {'credits': 5.0, 'npc_count': 1.5, 'immune_until': True, 'own_mine': False, 'auction_rivals': 3, 'season_duration': 30}
        code = PN.template_code('Fast grind', values)
        self.assertTrue(code.startswith('OOT1.'))
        r = PN.read_template_code(code)
        self.assertEqual((r['name'], r['values'], r['dropped'], r['clamped'], r['refused']), ('Fast grind', values, [], [], []))
        wrapped = '  ' + '\n'.join(code[i:i + 30] for i in range(0, len(code), 30)) + ' \r\n'      # a chat client wraps long lines
        self.assertEqual(PN.read_template_code(wrapped)['values'], values)

    def test_full_template_fits_a_discord_message(self):
        full = {}
        for s in SET.SCHEMA:                                  # every setting away from its default
            full[s['key']] = (not s['default'] if s['type'] == 'bool' else len(s['options']) - 1 if s['type'] == 'level'
                              else s['max'] if s['type'] == 'number' else list(s['ids']) if s['type'] == 'list' else round(s['max'] * 0.73, 2))
        code = PN.template_code('Everything changed', full)
        self.assertEqual(PN.read_template_code(code)['values'], SET.clean(full))
        self.assertLess(len(code), 2000, len(code))            # Discord's message limit
        print('\nfull template: %d settings -> %d characters' % (len(full), len(code)), file=sys.stderr)

    def test_refusals(self):
        good = PN.template_code('x', {'credits': 2.0})
        self.refused('', 'Paste a settings code first.')
        self.refused(None, 'Paste a settings code first.')
        self.refused({'v': {}}, 'Paste a settings code first.')
        self.refused('hello there', 'This is not an OpenOrbit settings code (it starts with %s).')
        self.refused('OOT1.abc$%', 'This is not an OpenOrbit settings code (it starts with %s).')
        self.refused(good.replace('OOT1.', 'OOT2.'), 'This code was made by a newer panel (format %s): update the panel to import it.')
        self.refused(good[:-6], 'The code is incomplete or damaged: copy it again in full.')                     # truncated
        self.refused(good[:9] + ('A' if good[9] != 'A' else 'B') + good[10:], 'The code is incomplete or damaged: copy it again in full.')
        self.refused('OOT1.' + 'A' * PN.TEMPLATE_CODE_MAX, 'This code is too long to be a settings template.')
        bomb = pack(None, raw=b'{"n":"b","v":{"credits":1' + b' ' * 200000 + b'}}')          # small code, huge JSON
        self.assertLess(len(bomb), PN.TEMPLATE_CODE_MAX)
        self.refused(bomb, 'This code is too long to be a settings template.')
        for shape in ([1, 2], {'n': 'x'}, {'n': 'x', 'v': [1]}, 'text'):
            self.refused(pack(shape), 'The code is incomplete or damaged: copy it again in full.')
        self.refused(pack(None, raw=b'\xff\xfe not json'), 'The code is incomplete or damaged: copy it again in full.')

    def test_values_checked_against_the_schema(self):
        raw = {'credits': 1e12, 'npc_hp': -3, 'season_duration': -5, 'max_quests': 7.6, 'auction_rivals': 99, 'npc_aggression': 1.5,
               'immune_until': 1, 'ship_hp': True, 'ep': 'lots', 'drop': float('nan'), 'hacked_key': 3, 'events': {'halloween': 'on'},
               'dark': False}
        r = PN.read_template_code(pack({'n': 'mixed', 'v': raw}, raw=json.dumps({'n': 'mixed', 'v': raw}).encode()))
        self.assertEqual(r['dropped'], ['events', 'hacked_key'])                     # event choices are never part of a template
        self.assertEqual(sorted(r['refused']), ['drop', 'ep', 'immune_until', 'npc_aggression', 'ship_hp'])
        self.assertEqual(r['values'], {'credits': SET.BY_KEY['credits']['cap'], 'npc_hp': SET.BY_KEY['npc_hp']['min'], 'season_duration': 1,
                                       'max_quests': 8, 'auction_rivals': 4, 'dark': False})
        self.assertEqual({c[0] for c in r['clamped']}, {'credits', 'npc_hp', 'season_duration', 'max_quests', 'auction_rivals'})
        r = PN.read_template_code(pack({'n': '\x00\x1b[31m' + 'N' * 80, 'v': {}}))
        self.assertEqual(r['name'], '[31m' + 'N' * 36)                              # control characters out, at most 40
        self.assertEqual(PN.read_template_code(pack({'n': '   ', 'v': {}}))['name'], PN._('Imported settings'))


class TemplateApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        PN.write_json(PN.TEMPLATES, {})
        old = PN.dialog
        self.addCleanup(setattr, PN, 'dialog', old)
        self.asked = []

    def answer(self, path):
        PN.dialog = lambda kind, **kw: (self.asked.append((kind, kw)), path)[1]

    def test_export_import_and_collision(self):
        PN.h_post('/api/settings', {'values': {'uridium': 4.0, 'npc_damage': 0.5}})
        PN.h_post('/api/settings/save_template', {'name': 'Mine'})
        x = PN.h_post('/api/settings/export_code', {'name': 'Mine'})
        self.assertEqual((x['name'], x['count']), ('Mine', 2))
        cur = PN.h_post('/api/settings/export_code', {'current': True})
        self.assertEqual(PN.read_template_code(cur['code'])['values'], {'uridium': 4.0, 'npc_damage': 0.5})
        with self.assertRaises(PN.Error):
            PN.h_post('/api/settings/export_code', {'name': 'nope'})
        c = PN.h_post('/api/settings/import_check', {'code': x['code']})
        self.assertTrue(c['exists'])
        self.assertEqual((c['name'], c['count'], c['values']), ('Mine', 2, {'uridium': 4.0, 'npc_damage': 0.5}))
        with self.assertRaises(PN.Error) as e:                                     # a name in use: only after the user agreed
            PN.h_post('/api/settings/import_template', {'code': x['code'], 'name': 'Mine'})
        self.assertIn('Mine', str(e.exception))
        other = PN.template_code('Mine', {'uridium': 9.0})
        PN.h_post('/api/settings/import_template', {'code': other, 'name': 'Mine', 'overwrite': True})
        self.assertEqual(PN.read_json(PN.TEMPLATES, {})['Mine']['values'], {'uridium': 9.0})
        r = PN.h_post('/api/settings/import_template', {'code': other, 'name': '../../evil'})
        self.assertEqual(r['imported'], '../../evil')                               # only a key in settings_templates.json
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(PN.TEMPLATES), '..', '..', 'evil')))
        PN.h_post('/api/settings/presets', {'name': 'Mine'})                        # the imported template applies like any other
        self.assertEqual(PN.game_settings()['uridium'], 9.0)

    def test_file_round_trip(self):
        PN.write_json(PN.TEMPLATES, {'a/b:c': {'name': 'a/b:c', 'description': '', 'values': {'ep': 3.0}}})
        dest = os.path.join(self.tmp, 'out.txt')
        self.answer(dest)
        self.assertEqual(PN.h_post('/api/settings/export_file', {'name': 'a/b:c'}), {'route': dest})
        self.assertEqual(self.asked[-1][1]['initialfile'], 'a_b_c.txt')            # the suggested name holds no path
        self.answer(dest)
        r = PN.h_post('/api/settings/import_file', {})
        self.assertEqual((r['name'], r['values']), ('a/b:c', {'ep': 3.0}))
        with open(dest, 'wb') as fh:                                                # Notepad's BOM and line break
            fh.write(b'\xef\xbb\xbf' + r['code'].encode() + b'\r\n')
        self.assertEqual(PN.h_post('/api/settings/import_file', {})['values'], {'ep': 3.0})
        with open(dest, 'wb') as fh:
            fh.write(b'x' * (2 * PN.TEMPLATE_CODE_MAX + 5))
        with self.assertRaises(PN.Error) as e:
            PN.h_post('/api/settings/import_file', {})
        self.assertEqual(str(e.exception), PN._('This file is too large to be a settings template.'))
        with open(dest, 'wb') as fh:
            fh.write(os.urandom(300))
        with self.assertRaises(PN.Error):
            PN.h_post('/api/settings/import_file', {})
        self.answer('')
        self.assertEqual(PN.h_post('/api/settings/import_file', {}), {'cancelled': True})
        self.assertEqual(PN.h_post('/api/settings/export_file', {'current': True}), {'cancelled': True})


# fake client (the real one is never started): the warm-up (-batchmode -nographics) writes the interop hash, the image start (-batchmode)
# writes an atlas page, dizin.json and then the ship models (OO_FAKE_IMAGES: ok | hang: never finishes | exit: closes at once | nomodels: the
# model dump fails)
FAKE = r"""
import os, sys, time
if sys.argv[-2:] == ['-batchmode', '-nographics']:
    time.sleep(0.6); os.makedirs('BepInEx/interop', exist_ok=True); open('BepInEx/interop/assembly-hash.txt', 'w').write('x'); time.sleep(120)
assert sys.argv[-1] == '-batchmode', sys.argv
mode = os.environ.get('OO_FAKE_IMAGES', 'ok')
if mode == 'exit':
    sys.exit(1)
time.sleep(0.6)
d = 'BepInEx/openorbit/images'
os.makedirs(d, exist_ok=True)
open(os.path.join(d, 'Items.png'), 'wb').write(b'png')
if mode in ('ok', 'nomodels'):
    time.sleep(0.6)
    open(os.path.join(d, 'dizin.json.tmp'), 'w').write('{"surum": "x", "pages": {}, "sprite": {}}')
    os.replace(os.path.join(d, 'dizin.json.tmp'), os.path.join(d, 'dizin.json'))
    d = 'BepInEx/openorbit/models'
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'lib_ships.xml'), 'w').write('<a/>')
    time.sleep(1.2)
    if mode == 'ok':
        open(os.path.join(d, 'index.json'), 'w').write('{"version": "4-3-2-model3", "models": {}, "textures": []}')
    else:
        open(os.path.join(d, 'failed.txt'), 'w').write('error')
time.sleep(120)
"""


class Readiness(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.folder = os.path.join(self.root, 'DarkOrbit_Version1.1.119')
        os.makedirs(os.path.join(self.folder, 'DarkOrbit_Data'))
        open(os.path.join(self.folder, 'DarkOrbit.exe'), 'wb').close()
        self.bundles = os.path.join(self.folder, 'DarkOrbit_Data', 'StreamingAssets', 'aa', 'BuildTarget')
        os.makedirs(self.bundles)
        for name, size in (('ship', 4), ('pet', 3), ('xml', 2)):                  # the model dump's version: their sizes
            with open(os.path.join(self.bundles, name + '_assets_all.bundle'), 'wb') as fh:
                fh.write(b'x' * size)
        self.patch(PN, 'client_folder', lambda: self.folder)
        self.patch(PN.IST, 'running_clients', lambda exclude=(): [])
        self.patch(PN.IST, 'command', lambda cfg, folder, log, *a, **k: ([sys.executable, '-c', FAKE], None))
        self.installs = []
        self.patch(PN.PATCHER, 'wait', self.fake_install)
        self.install_ok = True
        os.environ['OO_FAKE_IMAGES'] = 'ok'
        self.addCleanup(os.environ.pop, 'OO_FAKE_IMAGES', None)
        o = PN.STATE['play']
        self.addCleanup(o.update, dict(o))

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)

    def fake_install(self, folder, step=None):          # the BepInEx installer (download + unpack) mocked: the marker and winhttp.dll
        self.installs.append(folder)
        if step:
            step(50)
        if self.install_ok:
            os.makedirs(os.path.join(folder, 'BepInEx'), exist_ok=True)
            open(os.path.join(folder, 'winhttp.dll'), 'wb').close()
            PATCH._write_registry(folder, {'bepinex': PATCH.BEPINEX['sha256']})
        return PATCH.installed(folder)

    def run_prepare(self, timeout=30):
        PN.start_images()
        end = time.time() + timeout
        while PN.STATE['play']['running'] and time.time() < end:
            time.sleep(0.1)
        self.assertFalse(PN.STATE['play']['running'], PN.STATE['play']['steps'])
        return PN.STATE['play']

    def test_state_from_files(self):
        self.assertEqual(PN.readiness(os.path.join(self.root, 'missing')), {'client': False, 'plugin': False, 'images': False, 'models': False})
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': False, 'images': False, 'models': False})
        self.fake_install(self.folder)
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': False, 'models': False})
        d = os.path.join(self.folder, *PATCH.IMAGES.split('/'))
        os.makedirs(d)
        open(os.path.join(d, 'Items.png'), 'wb').close()                          # pages without the index: not ready
        self.assertFalse(PN.readiness(self.folder)['images'])
        with open(os.path.join(d, 'dizin.json'), 'w') as fh:
            fh.write('{}')
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': True, 'models': False})
        d = os.path.join(self.folder, *PATCH.MODELS.split('/'))
        os.makedirs(d)
        with open(os.path.join(d, 'index.json'), 'w') as fh:
            fh.write('{"version": "4-3-2-%s", "models": {}, "textures": []}' % PATCH.MODEL_FORMAT)
        self.assertEqual(PN.status()['readiness'], {'client': True, 'plugin': True, 'images': True, 'models': True})
        with open(os.path.join(self.bundles, 'ship_assets_all.bundle'), 'ab') as fh:
            fh.write(b'x')                                                         # another client version: the models are read again
        self.assertFalse(PN.readiness(self.folder)['models'])
        source = (PANEL_DIR / 'plugin' / 'ShipModels.cs').read_text(encoding='utf8')
        self.assertIn('FORMAT = "%s"' % PATCH.MODEL_FORMAT, source)

    def test_images_without_models(self):
        """The images of an older version are there: only the models are missing; a failed model dump ends the run at once and says so."""
        os.environ['OO_FAKE_IMAGES'] = 'nomodels'
        t = time.time()
        o = self.run_prepare()
        self.assertLess(time.time() - t, 20)
        self.assertEqual(o['error'], PN._("The images are ready, but the ships' 3D models could not be read from the client: the panel shows the 2D pictures."))
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': True, 'models': False})
        os.environ['OO_FAKE_IMAGES'] = 'ok'
        self.assertIsNone(self.run_prepare()['error'])
        self.assertTrue(PN.readiness(self.folder)['models'])

    def test_whole_chain(self):
        o = self.run_prepare()
        self.assertIsNone(o['error'], o['steps'])
        self.assertTrue(o['images'])
        self.assertEqual(self.installs, [self.folder])
        texts = [s['text'] for s in o['steps']]
        self.assertIn(PN._('Preparing BepInEx for the first launch (about half a minute)'), texts)
        self.assertEqual(texts[-1], PN._('The game images are ready.'))
        dump = next(s for s in o['steps'] if s['text'] == PN._('Preparing the game images'))
        self.assertEqual((dump['progress']['kind'], dump['progress']['stage'], dump['progress']['percent']), ('images', 3, 100))
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': True, 'models': True})
        self.assertTrue(PATCH.ready(self.folder))
        self.assertEqual(PATCH.WARMING, [])
        o = self.run_prepare()                                   # already ready: nothing is started again
        self.assertEqual([s['text'] for s in o['steps']], [PN._('Checking'), PN._('The game images are ready.')])

    def test_refused_while_a_client_runs_or_a_launch_is_in_progress(self):
        self.patch(PN.MANAGER, 'client_alive', lambda: True)
        with self.assertRaises(PN.Error) as e:
            PN.h_post('/api/images/prepare', {})
        self.assertEqual(str(e.exception), PN._('Close the game first: the images are made in a separate start of the client.'))
        self.patch(PN.MANAGER, 'client_alive', lambda: False)
        self.patch(PN.IST, 'running_clients', lambda exclude=(): [1234])           # a client the panel did not open
        with self.assertRaises(PN.Error):
            PN.start_images()
        self.patch(PN.IST, 'running_clients', lambda exclude=(): [])
        PN.STATE['play']['running'] = True
        with self.assertRaises(PN.Error) as e:
            PN.start_images()
        self.assertEqual(str(e.exception), PN._('Launch in progress.'))
        PN.STATE['play']['running'] = False
        self.patch(PN, 'client_folder', lambda: os.path.join(self.root, 'missing'))
        with self.assertRaises(PN.Error):
            PN.start_images()
        self.assertEqual(self.installs, [])

    def test_install_failure_and_client_without_images(self):
        self.install_ok = False
        o = self.run_prepare()
        self.assertTrue(o['error'].startswith(PN._('BepInEx could not be installed: %s', '')[:10]), o['error'])
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': False, 'images': False, 'models': False})
        self.install_ok = True
        os.environ['OO_FAKE_IMAGES'] = 'exit'
        o = self.run_prepare()
        self.assertEqual(o['error'], PN._('The client closed or took too long before the images were written. They are also made at your next PLAY.'))
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': False, 'models': False})
        self.assertEqual(PATCH.WARMING, [])

    def test_stop_during_the_dump(self):
        os.environ['OO_FAKE_IMAGES'] = 'hang'
        PN.start_images()
        o, end = PN.STATE['play'], time.time() + 20
        while time.time() < end and not (o['steps'][-1]['text'] == PN._('Preparing the game images') and o['steps'][-1].get('progress', {}).get('stage') == 1):
            time.sleep(0.1)
        self.assertEqual(o['steps'][-1]['progress']['stage'], 1, o['steps'])       # pages are being written
        p = PATCH.WARMING[0]
        t = time.time()
        PN.h_post('/api/images/stop', {})
        while o['running'] and time.time() < t + 10:
            time.sleep(0.1)
        self.assertFalse(o['running'])
        self.assertLess(time.time() - t, 5)
        self.assertEqual(o['error'], PN._('Stopped: the game images were not prepared.'))
        self.assertIsNotNone(p.poll())                                              # the hidden client is closed
        self.assertEqual(PATCH.WARMING, [])
        self.assertEqual(PN.readiness(self.folder), {'client': True, 'plugin': True, 'images': False, 'models': False})     # back to missing
        os.environ['OO_FAKE_IMAGES'] = 'ok'                                         # and it can be started again
        self.assertIsNone(self.run_prepare()['error'])
        self.assertTrue(PN.readiness(self.folder)['images'])

    def test_stop_before_a_stage_starts_no_client(self):
        stop = threading.Event()
        stop.set()
        opened = []
        self.patch(PATCH.PR, 'open_client', lambda *a: opened.append(a))
        self.assertFalse(PATCH.dump_images(self.folder, [sys.executable], None, self.root, stop=stop))
        self.assertEqual(opened, [])


class LiveStatus(unittest.TestCase):
    def world(self, bots, aliens, slow_steps):
        npc = lambda bot: types.SimpleNamespace(alive=True, bot=bot, d={'name': 'x'})
        w = types.SimpleNamespace(npcs={i: npc(object() if i < bots else None) for i in range(bots + aliens)}, target=None, boxes={}, ores={},
                                  hero_dead=False, in_station=lambda: False, perf=W.Metrics())
        for ms in [10.0] * 5 + [80.0] * slow_steps:
            w.perf.add(ms)
        return w

    def test_world_info(self):
        out = LS._world_info(self.world(3, 7, 2))
        self.assertEqual((out['alien'], out['bot_ships']), (7, 3))
        self.assertEqual((out['loop']['slow'], out['loop']['slow_ms']), (2, W.Metrics.SLOW_MS))
        out = LS._world_info(self.world(0, 4, 0))
        self.assertEqual((out['alien'], out['bot_ships'], out['loop']['slow']), (4, 0, 0))

    def test_bot_pack_counts(self):
        p = types.SimpleNamespace(d={'pilot': {'userName': 'p', 'level': 3}, 'ship': {}, 'position': {'mapId': 1, 'x': 0, 'y': 0}},
                                  cargo_used=lambda: 0)
        game = types.SimpleNamespace(PROFILE=p, CURRENT=None, CO=types.SimpleNamespace(is_open=lambda: False), BOT=types.SimpleNamespace(ACTIVE=None))
        self.assertNotIn('bots', LS.snapshot(game))                                 # no pack running
        y = types.SimpleNamespace(bots=[types.SimpleNamespace(online=i % 3 == 0) for i in range(10)],
                                  setting=lambda k, v=None: {'max_online': 0, 'max_concrete': 25}.get(k, v))
        game.BOT.ACTIVE = y
        self.assertEqual(LS.snapshot(game)['bots'], {'total': 10, 'online': 4, 'max_online': 0, 'max_concrete': 25})


HARNESS = r"""
const vm = require('vm'), fs = require('fs');
class El {
  constructor(tag) { this.tagName = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.value = ''; this.textContent = '';
    this.style = { setProperty() {} }; this.classList = { add() {}, remove() {}, toggle() {}, contains() { return false; } }; }
  setAttribute(k, v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } getAttribute(k) { return this.attrs[k]; }
  addEventListener() {} removeEventListener() {} append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; } querySelector() { return null; } querySelectorAll() { return []; }
  remove() {} focus() {} set innerHTML(v) {} get firstChild() { return this.children[0] || null; } set className(v) { this.attrs.class = v; }
  get text() { return (this.tagName === '#text' ? this.data : '') + this.children.map(c => c.text || '').join(''); }
}
const document = { body: new El('body'), documentElement: {}, visibilityState: 'visible',
  querySelector: s => s.startsWith('meta') ? { content: 't' } : null, querySelectorAll: () => [], addEventListener() {},
  createElement: t => new El(t), createElementNS: (n, t) => new El(t), createTextNode: s => Object.assign(new El('#text'), { data: s }) };
const ctx = vm.createContext({ document, navigator: { languages: ['en'] }, location: { hash: '', reload() {} }, history: { replaceState() {} },
  Node: El, console, fetch: () => Promise.reject(new Error('offline')), addEventListener() {}, innerWidth: 1200, innerHeight: 800,
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {} });
ctx.window = ctx;
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx, { filename: 'panel.js' });
ctx.out = {};
vm.runInContext(`
  const st = (readiness, client) => ({ readiness, play: { running: false }, processes: { servers: { web: { state: 'on' }, game: { state: 'on' } }, client: { state: client } } });
  out.ready_all = readyCard(st({ client: true, plugin: true, images: true, models: true }, 'off'));
  const card = readyCard(st({ client: true, plugin: true, images: false }, 'off'));
  out.ready_models = !!readyCard(st({ client: true, plugin: true, images: true, models: false }, 'off'));
  out.ready_missing = !!card && card.text.includes('Prepare the game images');
  const btnOf = c => { const f = e => e.tagName === 'button' ? e : e.children.map(f).find(Boolean); return f(c); };
  out.ready_enabled = !btnOf(card).disabled;
  out.ready_game_open = !!btnOf(readyCard(st({ client: true, plugin: false, images: false }, 'on'))).disabled;
  const live = (t, avg, slow, bots) => ({ exists: true, age: 1, state: { time: t, connected: true, ship: { name: 'ship_x' }, pilot: {}, position: { map: '1-1', x: 1, y: 1 },
    play_sec: 5, bots, world: { alien: 3, box: 1, ore: 0, bot_ships: 4, loop: { step: 100, slow, avg_ms: avg, max_ms: avg * 2, slow_ms: 50 } } } });
  S.loopHist = [];
  for (const [t, slow] of [[1, 0], [3, 0], [5, 0], [7, 0]]) loopRecord(live(t, 12, slow));
  loopRecord(live(7, 12, 0));                                    // the same file again: not a new reading
  out.hist = S.loopHist.length;
  out.calm = loopSlow(live(7, 12, 0).state.world.loop);
  out.over = loopSlow({ avg_ms: 61, slow_ms: 50, slow: 0 });
  for (const [t, slow] of [[9, 2], [11, 5], [13, 9]]) loopRecord(live(t, 30, slow));
  out.growing = loopSlow(live(13, 30, 9).state.world.loop);
  loopRecord(live(15, 30, 9));
  out.stopped = loopSlow(live(15, 30, 9).state.world.loop);
  loopRecord(live(400, 20, 9));
  out.kept = S.loopHist.map(e => e.t);
  S.live = live(401, 70, 12, { total: 300, online: 120, max_online: 0, max_concrete: 40 }); loopRecord(S.live);
  const c = liveCard(); out.card = c.text;
  S.live = live(402, 70, 12, null); loopRecord(S.live);
  out.card_nobots = liveCard().text;
`, ctx);
console.log(JSON.stringify(ctx.out));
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

    def test_readiness_card(self):
        self.assertIsNone(self.out['ready_all'])
        self.assertTrue(self.out['ready_missing'])
        self.assertTrue(self.out['ready_models'])
        self.assertTrue(self.out['ready_enabled'])
        self.assertTrue(self.out['ready_game_open'])                  # refused while the game runs: the button is off

    def test_slow_loop_rule_and_history(self):
        self.assertEqual(self.out['hist'], 4)
        self.assertFalse(self.out['calm'])
        self.assertTrue(self.out['over'])                             # average over the server's threshold
        self.assertTrue(self.out['growing'])                          # the slow counter rose in each of the last three readings
        self.assertFalse(self.out['stopped'])
        self.assertTrue(all(t >= 100 for t in self.out['kept']), self.out['kept'])   # only the last 5 minutes are kept

    def test_live_card(self):
        self.assertIn('120 / 300', self.out['card'])
        self.assertIn('4 / 40', self.out['card'])
        self.assertIn('Most shown as ships on your map', self.out['card'])
        self.assertIn('Last 5 minutes', self.out['card'])
        self.assertNotIn('4 / 40', self.out['card_nobots'])
        self.assertIn('Alien count', self.out['card_nobots'])


if __name__ == '__main__':
    unittest.main()
