"""Audit 2026-11-22, SW4 (Auto Mode sweep after S11): the cargo sold only as the settings say (Quests mode), Skylab upgrades within the
resupply budget, no endless wait (no repair robot, a key the Assembly cannot build, a portal refusing the jump, a shop refusing the ammo,
a quest step without progress, a laboratory part that is full, an enemy camping by the safe zone), the way out of overlapping zones
without crossing them, pick_target's threat sum from a grid (the same values), a dip into a short rocket range, stale temporary files."""
import json
import os
import random
import sys
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import time
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import paths as PTH                       # noqa: E402
import world as world_module              # noqa: E402
from player_profile import Profile        # noqa: E402
from pilot import brain as B, config as C, walls as WALLS     # noqa: E402
from pilot.system import Pilot            # noqa: E402
from pilot.act import travel as AT        # noqa: E402
from pilot.tasks import economy as ECON, modes as MODES, players as PLAYERS, quests as TQ, stop as STOP     # noqa: E402


class Settings(unittest.TestCase):
    def test_stale_temporary_files_are_removed_on_load(self):
        """Every writer has its own pilot.json.<pid>.<thread>.tmp (S11): one left by a crashed process stayed for ever."""
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'pilot.json')
        C.save(path, {})
        old, fresh = path + '.111.222.tmp', path + '.333.444.tmp'
        for f in (old, fresh):
            Path(f).write_text('{', encoding='utf8')
        os.utime(old, (time.time() - 3600, time.time() - 3600))
        C.load(path)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(fresh))                       # a writer at work right now keeps its file

    def test_failed_write_leaves_no_temporary_file(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'pilot.json')
        with unittest.mock.patch.object(C.os, 'replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                C.write_json(path, {'a': 1})
        self.assertEqual([f for f in os.listdir(d) if f.endswith('.tmp')], [])


class Walls(unittest.TestCase):
    def test_way_out_of_overlapping_zones_crosses_none_of_them(self):
        """S11 dropped the zone the ship was still in after three exits: the way to the east then flew over that mine's center."""
        zones = ((5000, 5000, 300), (5650, 5000, 300))
        pts = WALLS.route(1, 21000, 13100, 5100, 5000, 9000, 5000, zones)
        self.assertEqual(pts[-1], (9000, 5000))
        self.assertFalse(WALLS.in_zone(*pts[0], zones))              # the first point is already outside both
        for a, b in zip(pts, pts[1:]):
            self.assertTrue(WALLS.clear(1, *a, *b, zones), (a, b))
        self.assertLess(len(pts), 6)                                 # no flight back and forth between the two


def npc(i, x, y, **kw):
    d = dict(id=i, tip='71', name='n%d' % i, x=x, y=y, px=x, py=y, engaged=False, aggressive=False, notice=1000, fire_range=450,
             hp=1000, hp_max=1000, ok=True, allowed=True, forbidden=False, priority=False, damage=80)
    d.update(kw)
    return d


def cfg(**kw):
    c = dict(C.clean({}), aliens=[], priority=[], hunting=True, forbid=(), work=None, avoid=[], ignore=set(), ignore_boxes=set())
    c.update(kw)
    return c


def snap(npcs, hero=(5000, 5000)):
    return dict(hero=hero, R=600, hp=100000, hp_max=100000, shield=50000, shield_max=50000, bounds=(21000, 13100), map=1,
                in_peace=False, npcs=list(npcs), boxes=[], safe=[], ores=[], statics=())


def old_pick_target(s, c):
    """pick_target before SW4 (threats() for every candidate), the reference for the equivalence test."""
    ignore = c.get('ignore') or ()
    cand = [n for n in s['npcs'] if n['ok'] and n['allowed'] and n['id'] not in ignore and B.takes(n['x'], n['y'], c)]

    def score(n, d):
        d -= B.PRIORITY_W if n.get('priority') else 0
        return d + B.DANGER_W * B.danger(n['x'], n['y'], B.threats(s, c, n['id'])) if c['avoid_aggressive'] else d
    return B.by_way(s, cand, score)


class Brain(unittest.TestCase):
    def random_snap(self, rnd, n):
        out = []
        for i in range(n):
            out.append(npc(i + 1, rnd.uniform(0, 21000), rnd.uniform(0, 13100), engaged=rnd.random() < 0.3,
                           aggressive=rnd.random() < 0.5, notice=rnd.choice((0, 500, 1000)), fire_range=rnd.choice((450, 550, 0)),
                           ok=rnd.random() < 0.9, priority=rnd.random() < 0.05, static=rnd.random() < 0.03, allowed=rnd.random() < 0.95))
        return snap(out, hero=(rnd.uniform(0, 21000), rnd.uniform(0, 13100)))

    def test_grid_threat_sum_is_the_same_value(self):
        """S11-16: the sum over the nearby zones only, term by term in the same order: equal to the float bit."""
        rnd = random.Random(7)
        for k in range(30):
            s = self.random_snap(rnd, rnd.choice((5, 60, 300)))
            c = cfg(threat_margin=rnd.choice((0, 150, 900)), avoid_aggressive=rnd.random() < 0.8)
            f = B.danger_but(s, c)
            for n in s['npcs']:
                self.assertEqual(f(n['x'], n['y'], n['id']), B.danger(n['x'], n['y'], B.threats(s, c, n['id'])))

    def test_pick_target_picks_what_it_picked_before(self):
        rnd = random.Random(11)
        for k in range(60):
            s = self.random_snap(rnd, rnd.choice((3, 40, 300)))
            c = cfg(threat_margin=rnd.choice((0, 150)), avoid_aggressive=rnd.random() < 0.8)
            a, b = B.pick_target(s, c), old_pick_target(s, c)
            self.assertEqual(a and a['id'], b and b['id'])

    def test_pick_target_is_fast_with_many_aliens(self):
        s = self.random_snap(random.Random(3), 300)
        c = cfg()
        t = time.perf_counter()
        B.pick_target(s, c)
        new = time.perf_counter() - t
        t = time.perf_counter()
        old_pick_target(s, c)
        self.assertLess(new, (time.perf_counter() - t) / 3)

    def test_dip_into_a_short_rocket_range(self):
        """S11-12: R-310 reaches 450, the band starts at 480: a lone aggressive alien the ship takes easily is approached for the shot."""
        c = cfg()
        t = npc(1, 5520, 5000, aggressive=True, engaged=True)
        s = snap([t])
        band = B.rocket_band(s, c, t, B.threats(s, c, 1), 450)
        self.assertLessEqual(band['kite_max'] * 600, 450)
        self.assertIs(B.rocket_band(s, c, t, B.threats(s, c, 1), 525), c)                  # PLT-2021: the band reaches it
        self.assertIs(B.rocket_band(s, c, t, B.threats(s, c, 1), 0), c)                    # not ready
        p = npc(1, 5520, 5000, aggressive=False, engaged=True)
        self.assertIs(B.rocket_band(snap([p]), c, p, [], 450), c)                         # a passive one stays out of range
        s2 = snap([t, npc(2, 6200, 5000, aggressive=True, engaged=True)])                   # another one by it: no dip
        self.assertIs(B.rocket_band(s2, c, t, B.threats(s2, c, 1), 450), c)
        s3 = dict(s, hp=50000)                                                             # 50 % HP
        self.assertIs(B.rocket_band(s3, c, t, B.threats(s3, c, 1), 450), c)


class LiveBase(unittest.TestCase):
    MAP = 1

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / 'slot').mkdir()
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            entry = json.load(stream)
        self.p = Profile(entry.get('seed'), path=str(self.dir / 'slot' / 'profile.json'))
        self.p.d['position'].update(mapId=self.MAP, x=10000, y=6000)
        self.w = world_module.World(self.p, lambda m: None, lambda s: None, self.MAP, None)
        self.w.npcs.clear()
        self.w.boxes.clear()
        self.logs = []
        self._logs, PTH.LOGS = PTH.LOGS, str(self.dir / 'logs')
        self.addCleanup(lambda: setattr(PTH, 'LOGS', self._logs))
        self.pilot = Pilot(SimpleNamespace(profile=self.p, send=lambda *a: None), log=self.logs.append)
        self.pilot.attach(self.w)
        self.t = time.time()

    def enable(self, **kw):
        c = C.load(self.pilot.cfg_path)
        c.update(enabled=True, **kw)
        C.save(self.pilot.cfg_path, c)
        self.pilot.tick(time.time())

    def noted(self, part):
        return any(part in line for line in self.logs)


class LiveWorld(LiveBase):

    # ------------------------------------------------------------ S11-10
    def test_quest_mode_sells_the_cargo_only_with_the_sale_ticked(self):
        """A quest's ore goal sold every cargo ore (refined ones too) although the player had not ticked the sale."""
        g = dict(qid=1, cid=1, kind='ore', box=None, sell=False, room=True, ore=0, name='Q', maps=None)
        self.enable(mode='quest', ore=dict(C.clean({})['ore'], sell=False))
        self.pilot.start(self.t)
        self.pilot.quest_goal, self.pilot.quest_at = g, self.t
        self.assertFalse(MODES.allows(self.pilot, 'sell'))
        self.pilot.act.cargo_free = lambda: 0
        s = dict(map=1, hero=(10000, 6000))
        self.assertIsNone(TQ.goal(self.pilot, s, self.t))
        self.assertIn((1, 1), self.pilot.quest_skip)                 # nothing can make room: set aside, with the reason
        self.assertTrue(self.noted('selling is off'))
        self.enable(mode='quest', ore=dict(C.clean({})['ore'], sell=True))
        self.assertTrue(MODES.allows(self.pilot, 'sell'))
        self.enable(mode='hunt', ore=dict(C.clean({})['ore'], sell=False))
        self.pilot.set_mode('hunt')
        self.assertFalse(MODES.allows(self.pilot, 'sell'))

    # ------------------------------------------------------------ S11-11
    def test_skylab_upgrade_within_the_resupply_budget(self):
        import skylab as SK
        sk = self.pilot.session.skylab = SK.Skylab(self.p, log=lambda *a: None)
        sk.st['storage'] = {'1': 10 ** 6, '2': 10 ** 6, '3': 10 ** 6}
        self.p.d['pilot']['credits'] = 10 ** 7
        g = dict(qid=1, cid=1, action=('skylab', 'BASE_MODULE', sk.level('BASE_MODULE') + 1), need=1)
        self.enable(supply=dict(rules=[], max_credits=0, max_uridium=0))
        self.pilot.start(self.t)
        TQ.action(self.pilot, {}, g, self.t)
        self.assertNotEqual(sk.state('BASE_MODULE'), 'UPGRADE')      # over the budget: not started
        self.assertEqual(self.p.d['pilot']['credits'], 10 ** 7)
        self.assertIn((1, 1), self.pilot.quest_skip)
        self.enable(supply=dict(rules=[], max_credits=10 ** 7, max_uridium=0))
        TQ.action(self.pilot, {}, g, self.t + 2)
        self.assertEqual(sk.state('BASE_MODULE'), 'UPGRADE')
        self.assertEqual(self.pilot.stats['spent_credits'], 10 ** 7 - self.p.d['pilot']['credits'])
        self.assertGreater(self.pilot.stats['spent_credits'], 0)

    # ------------------------------------------------------------ S11-13
    def test_no_repair_robot_stops_instead_of_waiting_for_ever(self):
        self.enable()
        self.pilot.start(self.t)
        act = self.pilot.act
        act.repair, act.can_heal = (lambda now=None: False), (lambda now: False)
        s = act.snapshot(self.t, self.pilot.hunt_cfg(self.t))
        s.update(in_peace=True, hp=100)
        self.pilot.safety(s, self.pilot.hunt_cfg(self.t), self.t)
        self.assertEqual(self.pilot.reason, 'no_repair_robot')
        self.pilot.safety(dict(s, hp=300), self.pilot.hunt_cfg(self.t), self.t + 50)      # healing by something else: it waits
        self.assertTrue(self.pilot.cfg['enabled'])
        self.pilot.safety(dict(s, hp=300), self.pilot.hunt_cfg(self.t), self.t + 50 + 61)
        self.assertFalse(self.pilot.cfg['enabled'])
        self.assertEqual(self.pilot.stats['stop_reason'], 'no_repair')

    # ------------------------------------------------------------ S11-14 and every portal
    def test_portal_refusing_the_jump_is_given_up(self):
        act = self.pilot.act
        self.p.d['pilot']['level'] = 20
        g = act.portal_to(2)
        self.w.near_gate = g['gateId']
        self.w.jump = lambda f=None: True                             # refused (World.jump answers True without jumping)
        out = [act.travel_to(2, self.t + i * 16) for i in range(10)]
        self.assertEqual(out[0], 'blocked')
        self.assertIn('no_route', out)                                    # after REFUSED_SEC: the caller notes it and gives the way up
        self.assertLessEqual(out.index('no_route') * 16, AT.REFUSED_SEC + 16)

    def test_lab_part_full_sets_the_step_aside(self):
        import shop as SH
        self.pilot.session.shop = SH.Shop(self.p, {}, log=lambda *a: None)
        self.p.add_ores({4: 50})
        self.p.d['upgrades'] = {'0': [4, SH.LAB['maximum']]}
        g = dict(qid=1, cid=1, action=('upgrade', 0, 4), need=10)
        TQ.action(self.pilot, {}, g, self.t)
        self.assertIn((1, 1), self.pilot.quest_skip)
        self.assertEqual(self.p.ore_count(4), 50)

    # ------------------------------------------------------------ S11-15
    def test_low_ammo_stop_once_the_shop_keeps_refusing(self):
        act, loot = self.pilot.act, 'ammunition_laser_lcb-10'
        self.enable(supply=dict(rules=[dict(loot=loot, below=10 ** 8, amount=100)], max_credits=10 ** 9, max_uridium=0),
                    stop=dict(C.clean({})['stop'], ammo_below=10 ** 8), laser_ammo=loot)
        self.pilot.start(self.t)
        self.p.d['pilot']['credits'] = 10 ** 9
        act.buy_price, act.buy = (lambda l: ('credits', 1)), (lambda l, n: False)
        self.assertEqual(STOP.check(self.pilot, self.t), '')         # a purchase is due: the stop waits for it
        for i in range(ECON.SUPPLY_REFUSALS):
            ECON.supply(self.pilot, self.t + i * (ECON.SUPPLY_FAIL_SEC + 1))
        self.assertEqual(STOP.check(self.pilot, self.t + 300), 'ammo')

    # ------------------------------------------------------------ other waits
    def test_quest_step_without_progress_is_set_aside(self):
        g = dict(qid=1, cid=1, kind='point', name='Q', maps=[1], need=1, point=(30000, 30000, 100))
        self.enable(mode='quest')
        self.pilot.start(self.t)
        act = self.pilot.act
        act.quest_goal = lambda only, now, skip, order: None if (1, 1) in skip else dict(g)
        act.rules = lambda: dict(forbid=set(), no_laser=False, no_rocket=False, no_death=False)
        TQ.update(self.pilot, self.t)
        self.assertEqual(self.pilot.quest_goal['kind'], 'point')
        TQ.update(self.pilot, self.t + TQ.STUCK_SEC / 2)
        self.assertNotIn((1, 1), self.pilot.quest_skip)
        TQ.update(self.pilot, self.t + TQ.STUCK_SEC + 1)
        self.assertIn((1, 1), self.pilot.quest_skip)
        self.assertTrue(self.noted('no progress'))

    def test_enemy_camping_by_the_safe_zone_ends_the_hiding(self):
        self.enable(players=dict(C.clean({})['players'], enabled=True, action='flee', distance=2000))
        self.pilot.start(self.t)
        self.pilot.act.hostiles = lambda now: [dict(id=9, name='x', x=10100, y=6000, attacking=False, kind='bot')]
        s = dict(hero=(10000, 6000), in_peace=True, safe=[(10000, 6000, 1000)], map=1)
        self.assertEqual(PLAYERS.run(self.pilot, s, self.t), 'hide')
        self.assertEqual(PLAYERS.run(self.pilot, s, self.t + PLAYERS.HIDE_MAX_SEC / 2), 'hide')
        self.assertTrue(self.pilot.cfg['enabled'])
        PLAYERS.run(self.pilot, s, self.t + PLAYERS.HIDE_MAX_SEC + 1)
        self.assertFalse(self.pilot.cfg['enabled'])
        self.assertEqual(self.pilot.stats['stop_reason'], 'players')


class KeyPortal(LiveBase):
    MAP = 92

    def test_key_the_assembly_cannot_build_is_no_route(self):
        """5-2 -> 5-4 with 25 Darksilver Coins and no Assembly to build the key: the ship waited at the portal for ever ('blocked')."""
        p, act = self.p, self.pilot.act
        p.d['pilot']['level'] = 20
        p.add_resource(AT.KEY_COIN, 25)
        self.assertEqual(act.keys(), 1)
        self.assertEqual(act.route(94)[-1], 94)
        g = act.portal_to(94)
        self.w.near_gate = g['gateId']
        self.assertEqual(act.travel_to(94, self.t), 'no_route')
        self.assertEqual(act.keys(), 0)                                   # the coins no longer count for a while
        self.assertIsNone(act.route(94))


if __name__ == '__main__':
    unittest.main()
