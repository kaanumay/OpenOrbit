"""Audit 2026-11-22 (X2): load-time and step performance (A1-P02 shared data parse, A1-P06 settings lookups). No client, fixed ports or real saves."""
import copy, json, os, sys, tempfile, time, types, unittest
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_x2_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
TMP = tempfile.mkdtemp(prefix='oo_x2_logs_')
sys.argv = ['game.py', TMP]                      # web.py and game.py take the log folder from argv on import

import protocol as P          # noqa: E402
import game_data as GD        # noqa: E402
import game                   # noqa: E402
FILES = ('extra_events.json', 'items.json', 'client_items.json', 'tickets.json', 'pve_modes.json')
MTIME = {f: os.path.getmtime(os.path.join(GD.DATA, f)) for f in FILES}      # data agents may rewrite a file while the suite runs


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            self.msgs.append((name, f))

    def recv(self, n):
        return b''

    def shutdown(self, how):
        pass

    def close(self):
        pass


def session(map_id=5):
    from player_profile import Profile
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(tempfile.mkdtemp(prefix='oo_x2_pr_'), 'profile.json'))
    pr.d['position'].update(mapId=map_id, x=18500, y=2000)
    pr.d['pilot'].update(credits=10 ** 9, uridium=10 ** 8)
    game.PROFILE = pr
    s = game.Session(FakeSock(), ('test', 0))
    return s, pr


def req(s, name, **f):
    s.on_packet(name, 0, f, None)


class SharedData(unittest.TestCase):
    """A1-P02: one parse of the big data files shared by the modules that only read them; the modules that change their table keep their own."""

    def test_readers_share_one_parse_and_writers_keep_their_own(self):
        import shop, lasers, pet, extras, technology, upgrades, inventory, ship_module, qfc, particle, assembly
        import season, battle_pass, return_pass, daily_rewards, reward_renewal, arena, astral, ebl, echoes
        import chromin, hitac_lottery, fever, title_hunt, galaxy_trek, fiesta, infiltration, urgent_quests, invasion, galactic_strife
        import event_schedule, booster, combat_items, player_profile, world, resonator
        ex, it, ci, tk, pv = (GD.shared(f) for f in FILES)
        same = lambda a, b, what: self.assertTrue(a is b, what)          # (assertIs would print megabytes)
        for what, v in (('shop', shop.ITEMS), ('lasers', lasers._E), ('pet', pet.ITEMS), ('extras', extras.E)):
            same(v, it, what)
        same(technology.T, it['technology'], 'technology')
        same(upgrades.HOUR, it['upgrade_hour'], 'upgrades.HOUR')
        same(assembly.DRONES, it['drones'], 'assembly')
        same(upgrades.D, ci, 'upgrades.D')
        for what, v in (('inventory', inventory._CLIENT), ('ship_module', ship_module.ITEMS), ('qfc', qfc.ITEMS), ('particle', particle.ITEMS)):
            same(v, ci['items'], what)
        self.assertEqual(resonator._model('ship_goliath'), ci['items']['ship_goliath'].get('model'))
        same(resonator._CL, ci['items'], 'resonator')
        import admin_mode
        self.assertEqual(ship_module.all_ships(), sorted(l for l in it['ships'] if l not in admin_mode.MOD_SHIPS))
        same(daily_rewards.D, tk, 'daily_rewards')
        same(reward_renewal.TICKETS, tk, 'reward_renewal')
        same(season.S, tk['season'], 'season')
        same(battle_pass.B, tk['battle_pass'], 'battle_pass')
        same(return_pass.R, tk['return_pass'], 'return_pass')
        same(arena.D, pv, 'arena')
        for m, k in ((astral, 'astral'), (ebl, 'ebl'), (echoes, 'echoes')):
            same(m.D, pv[k], k)
        for m in (chromin, hitac_lottery, fever, title_hunt, galaxy_trek, fiesta, infiltration, urgent_quests, invasion, galactic_strife):
            same(m.D, ex[m.__name__], m.__name__)
        same(event_schedule.EX, ex, 'event_schedule')
        # they change their table at import (booster: O6 kinds, combat_items: event gate CPUs) or tests patch it (player_profile), or the
        # World Editor patches it (world): their own copy
        for what, v, o in (('booster', booster.B, it['boosters']), ('combat_items', combat_items._E, it), ('player_profile', player_profile.item(), it),
                           ('world', world.ITEMS, it)):
            self.assertFalse(v is o, what)
        self.assertGreater(len(booster.B['kinds']), len(it['boosters']['kinds']))          # booster's additions stay in its own copy
        self.assertGreater(len(combat_items.ALIEN_CPUS), len(it['combat_items']['alien_cpu']))

    def test_import_left_the_shared_data_as_on_disk(self):
        for f in FILES:
            if os.path.getmtime(os.path.join(GD.DATA, f)) != MTIME[f]:
                continue                                          # rewritten by someone else since the import: not comparable
            self.assertTrue(GD.shared(f) == GD.raw(f), f)

    def test_workload_leaves_the_shared_data_unchanged(self):
        """Login, map change, kills with rewards, shop lists and purchases, hangar, Season/Battle Pass/daily windows, quest progress, a Galaxy
        Gate and an event gate start, event ticks with every calendar event open, a World Editor live reload: no shared object changes."""
        import event_calendar as CAL, galaxy_gates as GALAXY, event_gate as EKP, fiesta
        snap = {f: copy.deepcopy(GD.shared(f)) for f in FILES}
        s, pr = session()
        self.addCleanup(lambda: s.world and s.world.stop())
        req(s, 'VersionRequest', version='x')
        req(s, 'LoginRequest')
        req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        w = s.world
        ep = pr.d['pilot']['ep']
        for n in [x for x in w.npcs.values() if x.d.get('reward', {}).get('ep')][:6]:     # kills: reward, loot, quests, season/battle pass
            with w.lock:
                n.tag = (('h', w.hid), time.time())        # the hero's tag: the reward is his
                w.kill(n)
        end = time.time() + 5
        while pr.d['pilot']['ep'] == ep and time.time() < end:  # the reward follows the explosion (world.later)
            time.sleep(0.05)
        self.assertGreater(pr.d['pilot']['ep'], ep)
        for c in list(s.shop.lists):
            s.shop.shop_list(c)
        s.shop.ships_cmd(), s.shop.equipment_cmd(), s.shop.detail_cmd()
        lcb = pr.d['ammunition'].get('ammunition_laser_lcb-10', 0)
        for loot, n, cat in (('ammunition_laser_lcb-10', 1000, 'ammo'), ('ammunition_rocket_plt-2026', 100, 'ammo'), ('drone_flax', 1, 'drones')):
            s.shop.buy(loot, n, cat)
        self.assertEqual(pr.d['ammunition'].get('ammunition_laser_lcb-10', 0), lcb + 1000)
        s.season.status_cmd(), s.season.reward_cmd(), s.season.mission_cmd(), s.season.points_cmd()
        s.ticket.status_cmd()
        if s.ticket.ensure():                         # the pass windows only while an event opens a pass (as login_msgs)
            s.ticket.info_cmd(), s.ticket.exchange_cmd()
        s.reward.deluxe_day_cmd(), s.reward.unity_cmd()
        s.season.event('kill', npc=84, map=5), s.ticket.event('kill', npc=84), s.reward.event('kill', npc=84)
        s.pve.astral.ship_list()
        now = time.time()
        with mock.patch.object(CAL, 'is_active', lambda k, now=None: True):
            for i in range(5):
                s.extra.tick(now + i * 61)
                s.tick(now + i * 61)
                with w.lock:
                    w.step(now + i * 61)
        gk = next(iter(GALAXY.BY_MAP.values()))                     # a Galaxy Gate run starts on its map
        s.change_map(next(m for m, k in GALAXY.BY_MAP.items() if k == gk), None, pos=(1000, 1000))
        req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        self.assertIsInstance(s.world.gate, GALAXY.Run)
        key = next(iter(fiesta.D['gates']))                         # an event gate with shared data (Fiesta: extra_events.json)
        s.event_gates.enter(key)
        s.change_map(s.event_gates.dest(key), None, pos=(1000, 1000))
        req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        self.assertIsInstance(s.world.gate, EKP.Run)
        w = s.world
        for i in range(30):
            with w.lock:
                w.step(time.time() + i * 0.5)
        for n in list(w.npcs.values())[:4]:
            with w.lock:
                if n.alive and n.id in w.npcs:
                    w.kill(n)
        LiveReload.reload(self, {'items.json': {'/ores/respawn_sec': 1}})
        for f in FILES:
            self.assertTrue(GD.shared(f) == snap[f], f)


class LiveReload(unittest.TestCase):
    """The World Editor's live reload (game.watch_world: data.LIVE = shop prices and sales, auction lots) still reaches the shop and the
    auction; the shared parse is the standard world (as the modules' own json.load was) and a live reload never touches it."""

    def reload(self, extra=None):
        import shop as SHP, auction as MZ
        loot = next(iter(MZ.LOTS.values()))
        lot = [loot['loot'], loot['group'], loot['type'], loot['count'], loot['instant'], 4321]
        f = os.path.join(tempfile.mkdtemp(prefix='oo_x2_world_'), 'w.json')
        json.dump({'name': 'x2', 'patches': {}}, open(f, 'w', encoding='utf8'))
        old = (GD._WORLD, GD._MTIME)
        os.environ['OO_WORLD'] = f
        GD._WORLD, GD._MTIME = None, None
        GD.world()
        items_before = copy.deepcopy(GD.shared('items.json'))
        patches = {'shop': {'/products/ammunition_laser_lcb-10': {'price': 7, 'currency': 'C', 'on_sale': True}},
                   'social.json': {'/auction/lots': [lot]}}
        patches.update(extra or {})
        time.sleep(0.05)
        json.dump({'name': 'x2', 'patches': patches}, open(f, 'w', encoding='utf8'))
        os.utime(f, (time.time() + 5, time.time() + 5))
        calls = iter([None])

        def sleep(sec):                                         # one pass of the watcher loop
            if next(calls, 'stop') == 'stop':
                raise KeyboardInterrupt
        fake_time = types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time) if not k.startswith('_')})
        fake_time.sleep = sleep
        try:
            with mock.patch.object(game, 'time', fake_time):
                with self.assertRaises(KeyboardInterrupt):
                    game.watch_world()
            self.assertEqual(SHP.WORLD_SHOP.get('ammunition_laser_lcb-10'), {'price': 7, 'currency': 'C', 'on_sale': True})
            self.assertEqual(MZ.LOTS[(lot[2], lot[0])]['price'], 4321)
            self.assertTrue(GD.shared('items.json') == items_before)          # not a live file: never patched into the shared parse
        finally:
            del os.environ['OO_WORLD']
            GD._WORLD, GD._MTIME = old
            SHP.refresh(), MZ.refresh()

    def test_live_reload_reaches_shop_and_auction(self):
        self.reload()

    def test_world_patch_reaches_load_users_not_the_shared_parse(self):
        p = {'/ores/respawn_sec': 12345}
        self.assertEqual(GD.load('items.json', p)['ores']['respawn_sec'], 12345)
        self.assertNotEqual(GD.shared('items.json')['ores'].get('respawn_sec'), 12345)


class SettingsLookup(unittest.TestCase):
    """A1-P06: settings lookups (~1,500 per world step at 270 aliens) take no lock while the last read is fresh; a setting saved from the
    panel still applies from the first step after settings re-reads it (REFRESH_SEC, unchanged)."""

    def setUp(self):
        import settings as SET
        self.SET = SET
        self.path = os.path.join(tempfile.mkdtemp(prefix='oo_x2_set_'), 'settings.json')
        SET.write(self.path, {})
        SET.configure(path=self.path)
        self.addCleanup(SET.configure, path=False)

    def test_fresh_read_takes_no_lock(self):
        SET = self.SET
        self.assertEqual(SET.get('npc_range'), 1.0)
        boom = mock.MagicMock()
        boom.__enter__.side_effect = AssertionError('lock taken')
        with mock.patch.object(SET, '_lock', boom):
            for _ in range(100):
                self.assertEqual(SET.multiplier('npc_range'), 1.0)
        SET._state['read_at'] -= SET.REFRESH_SEC + 1             # stale: the next look takes the lock and checks the file
        with mock.patch.object(SET, '_lock', boom), self.assertRaises(AssertionError):
            SET.get('npc_range')

    def test_setting_changed_between_two_steps_applies_at_the_next_step(self):
        import world
        from player_profile import Profile
        SET = self.SET
        pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(tempfile.mkdtemp(prefix='oo_x2_w_'), 'p.json'))
        w = world.World(pr, lambda m: None, lambda s: None, 5, game.TEMPLATE.station(5))
        w.start()
        w.running = False
        self.addCleanup(w.stop)
        time.sleep(0.15)
        hx, hy = w.map_w // 2, w.map_h // 2
        n = next(x for x in w.npcs.values() if x.d['damage'] > 0 and x.d['speed'] > 0)
        base = w.npc_range(n)
        with w.lock:
            w.invulnerable, w.hero = True, world.Mover(hx, hy)
            n.mover, n.engaged, n.next_think, n.next_shot = world.Mover(int(hx + base * 1.5), hy), True, 1e18, 0.0
            w.step(time.time())
        self.assertFalse(n.firing)                               # out of range at x1
        SET.write(self.path, {'npc_range': 2.0})                 # the panel saves while the game runs
        time.sleep(SET.REFRESH_SEC + 0.05)
        with w.lock:
            n.mover, n.next_shot = world.Mover(int(hx + base * 1.5), hy), 0.0
            w.step(time.time())
        self.assertEqual(w.npc_range(n), base * 2)
        self.assertTrue(n.firing or n.next_shot > 0)             # the very next step fires from the longer range


if __name__ == '__main__':
    unittest.main()
