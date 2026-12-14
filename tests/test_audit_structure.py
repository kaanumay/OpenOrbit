"""Audit 2026-11-22 (X1): structural-analysis fixes (A1). No client, fixed ports or real saves."""
import json, os, sys, tempfile, threading, time, unittest

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_x1_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
TMP = tempfile.mkdtemp(prefix='oo_x1_logs_')
sys.argv = ['game.py', TMP]                      # web.py and game.py take the log folder from argv on import

import protocol as P          # noqa: E402


def new_profile(tag):
    import game
    from player_profile import Profile
    return Profile(game.TEMPLATE.entry.get('seed'), os.path.join(tempfile.mkdtemp(prefix='oo_x1_%s_' % tag), 'profile.json'))


def encode(msgs):
    for name, f in msgs:
        P.decode_message(P.encode_message(name, f))
    return [m[0] for m in msgs]


class DispatchSlots(unittest.TestCase):
    """A1-D01: the client shows slot prices from its own table (DispatchDefaultList.GetSlotCost, RVA 0xF1F350: slot 1-2 0 U, 3rd 50,000 U,
    4th-5th 100,000 U); the server's prices must match it and DispatchBuySlotRequest must charge, count, refuse and persist."""

    def setUp(self):
        import dispatch as DSP
        self.DSP = DSP
        self.pr = new_profile('dsp')
        self.d = DSP.Dispatch(self.pr, None, lambda s: None)

    def test_prices_match_client_table(self):
        client = {3: 50000, 4: 100000, 5: 100000}
        sl = self.DSP.D['slots']
        self.assertEqual((sl['start'], sl['maximum']), (2, 5))
        self.assertEqual({int(k): v for k, v in sl['prices'].items()}, {k: {'currency_uridium': v} for k, v in client.items()})

    def test_login_sends_slot_info_not_cost(self):
        import game
        self.assertFalse(hasattr(self.d, 'slot_costs'))      # the official server never sends DispatchSlotCostCommand (5 recordings)
        self.assertEqual(encode([self.d.slot_info()]), ['DispatchSlotInfoCommand'])

    def test_buy_charges_counts_refuses_and_persists(self):
        DSP, pr, d = self.DSP, self.pr, self.d
        pr.d['pilot']['uridium'] = 50000 + 100000 + 99999
        msgs = d.buy_slot()
        encode(msgs)
        self.assertEqual(msgs[-2][1]['messageType'], DSP.SUCCESS_ADD_SLOT)
        self.assertEqual(msgs[-1], ('DispatchSlotInfoCommand', {'currentMaxSlotCount': 3, 'availableSlotCount': 3}))
        self.assertEqual(pr.d['pilot']['uridium'], 100000 + 99999)
        d.buy_slot()
        self.assertEqual((pr.d['dispatch']['slot'], pr.d['pilot']['uridium']), (4, 99999))
        msgs = d.buy_slot()                                    # 99,999 < 100,000: refused, nothing spent
        self.assertEqual(msgs[0][0], 'DispatchLootMessageCommand')
        self.assertEqual(msgs[0][1]['messageType'], DSP.NO_RESOURCE)
        self.assertEqual((pr.d['dispatch']['slot'], pr.d['pilot']['uridium']), (4, 99999))
        pr.d['pilot']['uridium'] = 10 ** 7
        d.buy_slot()
        self.assertEqual(d.buy_slot(), [('DispatchMessageCommand', {'messageType': DSP.ERROR_MAX_SLOT})])
        self.assertEqual((pr.d['dispatch']['slot'], pr.d['pilot']['uridium']), (5, 10 ** 7 - 100000))
        pr.save()
        from player_profile import Profile
        import game
        again = Profile(game.TEMPLATE.entry.get('seed'), pr.path)
        self.assertEqual(DSP.Dispatch(again, None).slot_info()[1], {'currentMaxSlotCount': 5, 'availableSlotCount': 5})


class GameLogHandle(unittest.TestCase):
    """A1-P04: gs.log stays open; the panel's Clear (another process truncates it) must still work while the game writes, with no gap."""

    def test_open_handle_survives_truncate_from_another_process(self):
        import subprocess, game
        d = tempfile.mkdtemp(prefix='oo_x1_gs_')
        old = (game.LOG_DIR, game._log_fh)
        game.LOG_DIR, game._log_fh = d, None
        try:
            game.log('first ' + 'x' * 500)
            path = os.path.join(d, 'gs.log')
            self.assertIn('first', open(path, encoding='utf8').read())             # flushed per line: the panel's viewer sees it at once
            r = subprocess.run([sys.executable, '-c', "open(%r, 'w').close()" % path])   # /api/log/clear (panel.py) in its own process
            self.assertEqual(r.returncode, 0)
            game.log('second')
            data = open(path, 'rb').read()
            self.assertNotIn(b'\0', data)
            self.assertTrue(data.rstrip().endswith(b'second') and b'first' not in data and len(data) < 40, data)
            threads = [threading.Thread(target=lambda i=i: [game.log('t%d' % i) for _ in range(200)]) for i in range(4)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(len(open(path, encoding='utf8').read().splitlines()), 801)
        finally:
            if game._log_fh:
                game._log_fh.close()
            game.LOG_DIR, game._log_fh = old


class MenuStatusCache(unittest.TestCase):
    """A1-P05: the shortcut-bar status cache keeps its first copy; neither the template nor the cache is changed through a shared reference."""

    def test_cache_built_once_and_never_shared(self):
        import copy, game
        pr = new_profile('menu')
        tpl = next(r for r in json.load(open(os.path.join(ROOT, 'server', 'data', 'defaults', 'login.json'), encoding='utf8'))['ready']
                   if r['_m'] == 'MenuInitializationCommand')
        fields = {k: v for k, v in tpl.items() if k != '_m'}
        orig = copy.deepcopy(fields)
        f1 = pr.patch_template('MenuInitializationCommand', fields)
        cache = dict(pr.menu_status_cache)
        snap = copy.deepcopy(cache)
        self.assertGreater(len(cache), 100)
        pr.add_resource('ammunition_laser_lcb-10', 777)                 # the profile changes: the live state differs, the cached base does not
        f2 = pr.patch_template('MenuInitializationCommand', fields)
        self.assertEqual(fields, orig)                                    # the template is untouched
        self.assertTrue(all(pr.menu_status_cache[k] is v for k, v in cache.items()))     # the first copy is kept (not rebuilt)
        self.assertEqual(pr.menu_status_cache, snap)

        def items(x, out):
            if isinstance(x, dict):
                if x.get('_') == 'MenuItemStatusCommand' and x.get('menuItemId'):
                    out.append(x)
                [items(v, out) for v in x.values()]
            elif isinstance(x, list):
                [items(v, out) for v in x]
            return out
        sent = items(f1, []) + items(f2, [])
        ids = {id(v) for v in pr.menu_status_cache.values()}
        self.assertFalse(ids & {id(x) for x in sent})
        for x in sent:                                                    # whatever a caller does with the sent bundle
            x['counterValue'] = -1
            x.get('toolTipItemBar', {}).get('commandList', []).clear()
        self.assertEqual(pr.menu_status_cache, snap)
        self.assertEqual(fields, orig)
        lcb = next((x for x in items(f2, []) if x['menuItemId'] == 'ammunition_laser_lcb-10'), None)
        if lcb is not None:
            self.assertEqual(pr.menu_status('ammunition_laser_lcb-10')['counterValue'], pr.ammo('ammunition_laser_lcb-10'))


class WhisperReverse(unittest.TestCase):
    """A1-Q01: Voyager's Ascent Whisper below 10% HP reverses the player's controls for 5 s (darkorbitwiki voyagers-ascent), again only after
    the 30 s cooldown (official FAQ, belgeler/arastirma/events_faq_2026_11.md); the client mirrors movement on VisualModifierCommand
    MIRRORED_CONTROLS (27) activated for the hero (MirroredControlsEffect2D/3D -> MoveHelper.MirrorControls)."""

    def test_whisper_reverses_once_per_cooldown(self):
        import game, world, alien as ALN
        sent = []
        pr = new_profile('whisper')
        pr.d['position'].update(mapId=1, x=10000, y=6000)
        w = world.World(pr, lambda msgs: sent.extend(msgs), lambda s: None, 1, None)
        self.addCleanup(w.stop)
        w.hero = world.Mover(10000, 6000)
        for k in ('pm_whisper_%d' % i for i in range(1, 6)):
            self.assertEqual(ALN.of(world.CFG['types'][k])['reverse_controls'], {'hp_ratio': 0.1, 'sec': 5, 'cooldown_sec': 30})
        n = w.spawn_npc_at('pm_whisper_1', 10300, 6000)
        mirror = lambda: [f for m, f in sent if m == 'VisualModifierCommand' and f['modifier'] == ALN.MIRRORED_CONTROLS]
        self.assertEqual(ALN.MIRRORED_CONTROLS, 27)
        now = time.time()
        n.hp = int(n.d['hp'] * 0.2)
        w.alien.on_hit(n, 1, w.hid, now)
        self.assertEqual(mirror(), [])                                   # above 10%: nothing
        n.hp = int(n.d['hp'] * 0.1)
        w.alien.on_hit(n, 1, w.hid, now)
        on = mirror()
        self.assertEqual(len(on), 1)
        self.assertTrue(on[0]['activated'] and on[0]['userId'] == w.hid)
        self.assertLess(abs(w.alien.mirror_end - (time.time() + 5)), 1)   # 5 s
        w.alien.mirror_end = 0
        w.alien.on_hit(n, 1, w.hid, now + 29)                            # within the cooldown: no new cast
        self.assertEqual(len(mirror()), 1)
        w.alien.on_hit(n, 1, w.hid, now + 30)                            # cooldown over, still below 10%: cast again
        self.assertEqual(len([f for f in mirror() if f['activated']]), 2)
        encode([('VisualModifierCommand', f) for f in mirror()])


class PanelPollCache(unittest.TestCase):
    """A1-P01: /api/status reuses the automatic client search and event_list for a few seconds, and recomputes at once on the writes."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, 'server', 'panel'))
        import panel as PN
        cls.PN = PN

    def setUp(self):
        from unittest import mock
        PN = self.PN
        self.calls = []
        self.found = [{'route': 'A'}]
        p = mock.patch.object(PN.IST, 'candidates', lambda: (self.calls.append(1), list(self.found))[1])
        p.start()
        self.addCleanup(p.stop)
        old = PN.CFG.get('client_folder')
        PN.CFG.update({'client_folder': None})
        self.addCleanup(PN.CFG.update, {'client_folder': old})
        PN._AUTO['at'] = -1e9
        PN._EVENTS.clear()

    def test_client_search_cached_and_invalidated(self):
        PN = self.PN
        PN.h_get('/api/status', {})
        PN.h_get('/api/status', {})
        PN.h_get('/api/patch', {})
        self.assertEqual(len(self.calls), 1)
        self.found = [{'route': 'B'}]
        PN.h_post('/api/client/auto', {})                       # "Find automatically": a new search at once
        self.assertEqual(PN.client_folder(), 'B')
        PN.CFG.update({'client_folder': 'C'})                  # a chosen folder is used as is
        self.assertEqual(PN.client_folder(), 'C')
        PN.CFG.update({'client_folder': None})
        self.found = [{'route': 'D'}]
        PN._AUTO['at'] -= PN.POLL_CACHE_SEC + 1                # the TTL ran out (a client unpacked by hand)
        self.assertEqual(PN.client_folder(), 'D')
        self.found = [{'route': 'E'}]
        PN.STATE.pop('old_client', None)
        from unittest import mock
        with mock.patch.object(PN.IST, 'check', lambda f: {'valid': True}), mock.patch.object(PN.PATCHER, 'start', lambda f: None):
            PN._downloaded('E')                                  # a finished download: a new search at once
        self.assertEqual(PN.client_folder(), 'E')

    def test_event_list_cached_until_settings_write_or_ttl(self):
        PN = self.PN
        f = PN.settings_file()
        a = PN.event_list()
        self.assertIs(PN.event_list(), a)
        key = next(e['key'] for e in a if e['type'] == 'yearly')
        r = PN.set_events({'changes': {key: 'on'}})            # the Events page's write: the new state at once
        self.assertTrue(next(e for e in r if e['key'] == key)['enabled'])
        self.assertTrue(next(e for e in PN.event_list() if e['key'] == key)['enabled'])
        import settings as SET
        vals = SET.read(f)
        vals['events'] = {key: 'off'}
        time.sleep(0.01)
        SET.write(f, vals)                                      # any other write (another path, another process): the file's mtime
        self.assertEqual(next(e for e in PN.event_list() if e['key'] == key)['state'], 'off')
        b = PN.event_list()
        PN._EVENTS['at'] -= PN.POLL_CACHE_SEC + 1               # the clock: recomputed after the TTL
        self.assertIsNot(PN.event_list(), b)


if __name__ == '__main__':
    unittest.main()
