"""Audit 2026-11-22 (S9, bot simulation core): regressions for the fixed findings."""
import json
import math
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import event_calendar as CAL_
CAL_.configure(['x', '--event=none'])
import world as world_module
from player_profile import Profile
from bot import catalog as K
from bot import personality as PS
from bot import manager as MGR
from bot import ship as BG
from bot import playstyle as PL
from bot.brain import GOALS

T0 = 1_800_000_000.0


def package(count=4, seed=3, **setting):
    return dict(name='t', mode='normal', progression='progressive', settings=dict(dict(catchup_hours=0, signup_sec=0), **setting),
                roster=PS.generate_roster(seed, count))


def quiet(*_):
    pass


class PvpMatchRelease(unittest.TestCase):
    """S6 cross-domain: a drafted bot (team_deathmatch.draft_bots) kept pvp_match forever when the match was never closed."""

    def draft(self, y, b, now, map_id=81):
        y.entry(b, now, silent=True)
        b.session_end = now + 10 ** 6
        from bot import abstract_sim as S
        S.jump_to(b, map_id, y, now)
        b.target, b.goal_start, b.plan = GOALS['pvp_match'], now, {'min': 3600 * 3, 'match': map_id}

    def test_match_never_closed_sends_the_bot_home_after_the_hold(self):
        y = MGR.Manager(package(), None, log=quiet, now=T0)
        b = y.bots[0]
        self.draft(y, b, T0)
        b.next_decision = T0
        y.bot_tick(b, T0 + 60)
        self.assertEqual((b.target.name, b.game_map), ('pvp_match', 81))       # the match still holds it
        b.next_decision = 0
        y.bot_tick(b, T0 + 3600 * 3 + 5)
        self.assertNotEqual(getattr(b.target, 'name', None), 'pvp_match')
        self.assertEqual(b.game_map, K.ev(b.company))

    def test_bot_moved_off_the_match_map_drops_the_goal(self):
        y = MGR.Manager(package(), None, log=quiet, now=T0)
        b = y.bots[0]
        self.draft(y, b, T0)
        from bot import abstract_sim as S
        S.jump_to(b, K.ev(b.company), y, T0)
        b.next_decision = 0
        y.bot_tick(b, T0 + 30)
        self.assertNotEqual(getattr(b.target, 'name', None), 'pvp_match')

    def test_bot_saved_on_a_mode_map_loads_at_home(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'state.json')
        y = MGR.Manager(package(), path, log=quiet, now=T0)
        b = y.bots[0]
        b.k.update(map=81, x=5000, y=3000, target='pvp_match')
        y.save(T0)
        y2 = MGR.Manager(package(online_ratio=0), path, log=quiet, now=T0 + 30)      # offline: no login moves it
        b2 = next(x for x in y2.bots if x.k['no'] == b.k['no'])
        self.assertFalse(b2.online)
        self.assertEqual(b2.game_map, K.ev(b2.company))


class Persistence(unittest.TestCase):
    def test_one_broken_record_does_not_keep_the_pack_away(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'state.json')
        y = MGR.Manager(package(), path, log=quiet, now=T0)
        y.bots[1].k['credits'] = 777
        y.save(T0)
        with open(path, encoding='utf8') as f:
            st = json.load(f)
        st['bots'][str(y.bots[0].k['no'])]['gear'] = None               # hand edit / old format
        with open(path, 'w', encoding='utf8') as f:
            json.dump(st, f)
        logs = []
        y2 = MGR.Manager(package(), path, log=logs.append, now=T0 + 30)
        self.assertEqual(len(y2.bots), 4)
        self.assertEqual(y2.bots[1].k['credits'], 777)
        self.assertTrue(any('unusable' in str(x) for x in logs))

    def test_unreadable_state_is_kept_aside(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'state.json')
        with open(path, 'w', encoding='utf8') as f:
            f.write('{"version": 1, "bots": {"1": {"lev')
        y = MGR.Manager(package(), path, log=quiet, now=T0)
        y.save(T0 + 60)
        self.assertTrue(os.path.exists(path + '.unreadable'))
        with open(path + '.unreadable', encoding='utf8') as f:
            self.assertIn('"lev', f.read())

    def test_concurrent_saves_leave_a_whole_file(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'state.json')
        y = MGR.Manager(package(120), path, log=quiet, now=T0)
        errors = []

        def run():
            for _ in range(15):
                try:
                    y.save()
                except Exception as e:
                    errors.append(e)
        ts = [threading.Thread(target=run) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errors, [])
        with open(path, encoding='utf8') as f:
            self.assertEqual(len(json.load(f)['bots']), 120)

    def test_shutdown_save_is_bounded_behind_a_long_tick(self):
        d = tempfile.mkdtemp()
        y = MGR.Manager(package(), os.path.join(d, 'state.json'), log=quiet, now=T0)
        logs = []
        y.log = logs.append
        held, release = threading.Event(), threading.Event()

        def long_tick():
            with y.lock:
                held.set()
                release.wait(30)
        t = threading.Thread(target=long_tick, daemon=True)
        t.start()
        held.wait(5)
        a = time.time()
        y.stop()
        release.set()
        self.assertLess(time.time() - a, MGR.STOP_WAIT_SEC + MGR.STOP_SAVE_SEC + 1.0)
        # SW5: not skipped (it only logged): the bots thread has stopped, the records are written without the lock
        self.assertTrue(any('saving without it' in str(m) for m in logs))
        self.assertTrue(os.path.exists(y.state_path))
        with open(y.state_path, encoding='utf8') as f:
            self.assertEqual(len(json.load(f)['bots']), len(y.bots))
        y.stop()                                                            # once the lock is free the save goes through as before
        self.assertTrue(os.path.exists(y.state_path))

    def test_close_stops_the_language_model_even_if_the_save_fails(self):
        class Fake:
            llm_stopped = False

            def stop(self):
                raise RuntimeError('boom')
        f = Fake()
        f.llm = type('L', (), {'stop': lambda s: setattr(f, 'llm_stopped', True)})()
        old, MGR.ACTIVE = MGR.ACTIVE, f
        try:
            with self.assertRaises(RuntimeError):
                MGR.close()
        finally:
            MGR.ACTIVE = old
        self.assertTrue(f.llm_stopped)

    def test_malformed_pack_is_logged_not_a_silent_thread_death(self):
        d = tempfile.mkdtemp()
        route = os.path.join(d, 'bad.json')
        with open(route, 'w', encoding='utf8') as f:
            json.dump({'name': 'bad', 'mode': 'normal', 'roster': [{'no': 1}]}, f)
        logs, done = [], threading.Event()
        seen = MGR.ACTIVE

        def log(m):
            logs.append(m)
            done.set()
        MGR.server(route, log)
        done.wait(10)
        self.assertTrue(any('could not start' in str(m) for m in logs), logs)
        self.assertIs(MGR.ACTIVE, seen)


class Ranges(unittest.TestCase):
    """The combat agent moved the laser range to 600 and rocket ranges per rocket (npc.json combat): the bots follow the data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(factionId=1, userName='Nova')
        self.sent = []
        self.y = MGR.Manager(package(3, seed=21), None, log=quiet)
        MGR.ACTIVE = self.y
        self.addCleanup(setattr, MGR, 'ACTIVE', None)

    def world(self, map_id, x=10000, y=6000):
        self.p.d['position'].update(mapId=map_id, x=x, y=y)
        w = world_module.World(self.p, self.sent.extend, lambda t: None, map_id)
        w.hero = world_module.Mover(x, y)
        return w

    def embody(self, w, b, x, y):
        now = time.time()
        b.k['map'] = int(w.map_id)
        b.k['x'], b.k['y'] = x, y
        self.y.entry(b, now)
        b.session_end = now + 1e6
        w._bot_t = 0
        BG.tick(w, now)
        return b.body

    def test_long_range_pilot_closes_into_laser_range(self):
        w = self.world(1, 3000, 3000)
        b = self.y.bots[0]
        b.k['company'] = 1
        b.k['personality']['traits']['aggression'] = 0.0
        PL.profile(b)['range'] = 1.6
        n = self.embody(w, b, 12000, 6000)
        for d in (650, 900):
            n.mover = world_module.Mover(12000, 6000)
            n.movement = None
            BG.approach(w, n, (12000 + d, 6000), time.time())
            self.assertIsNotNone(n.movement, d)                             # it moves in (before: held 650 and 900 off, never fired)
            gx, gy = n.movement
            self.assertLessEqual(math.hypot(gx - 12000 - d, gy - 6000), K.COMBAT['laser_range'])

    def test_rocket_obeys_its_own_range(self):
        from bot import weapons as WP
        import combat_items as CI
        w = self.world(1, 3000, 3000)
        b = self.y.bots[0]
        b.k['company'] = 1
        n = self.embody(w, b, 12000, 6000)
        b.k['stock'] = {WP.ROCKETS[0]: 10}                                 # R-310: 450
        r = CI.rocket_range(WP.ROCKETS[0])
        self.assertLess(r, K.COMBAT['rocket_range'])
        m = world_module.NPC(91001, '84', 12000 + r + 40, 6000)
        w.npcs[m.id] = m
        with w.lock:
            BG.rocket(w, n, m.id, m, None, time.time())
        self.assertEqual(b.k['stock'][WP.ROCKETS[0]], 10)                   # out of its range: not fired
        m.mover = world_module.Mover(12000 + r - 40, 6000)
        with w.lock:
            BG.rocket(w, n, m.id, m, None, time.time())
        self.assertEqual(b.k['stock'][WP.ROCKETS[0]], 9)


    def test_world_step_does_not_wait_for_a_long_bot_tick(self):
        w = self.world(3)
        b = self.y.bots[0]
        b.k.update(map=3, x=10300, y=6000)
        self.y.entry(b, time.time())
        b.session_end = time.time() + 1e6
        held, release = threading.Event(), threading.Event()

        def long_tick():
            with self.y.lock:
                held.set()
                release.wait(10)
        threading.Thread(target=long_tick, daemon=True).start()
        held.wait(5)
        w._bot_t = 0
        a = time.time()
        BG.tick(w, a)
        self.assertLess(time.time() - a, 0.5)                               # before: the step waited the whole tick
        self.assertIsNone(b.body)
        release.set()
        time.sleep(0.05)
        BG.tick(w, time.time())                                             # next step: synced
        self.assertIsNotNone(b.body)

    def test_ship_left_behind_by_a_draft_does_not_overwrite_the_match_state(self):
        from bot import abstract_sim as S
        w = self.world(3)
        b = self.y.bots[0]
        n = self.embody(w, b, 10300, 6000)
        n.hp = 1                                                            # damaged before the draft
        now = time.time()
        b.body.alive = False                                                # team_deathmatch.draft_bots
        b.body = None
        S.jump_to(b, 81, self.y, now)
        b.k['x'] = b.k['y'] = 0
        b.__dict__.pop('carry', None)
        w._bot_t = 0
        BG.tick(w, now)                                                     # the old map's world removes the ship
        self.assertNotIn(n.id, w.npcs)
        self.assertNotIn('carry', b.__dict__)                               # the match ship spawns repaired, at the mode's spawn
        self.assertEqual((b.k['x'], b.k['y']), (0, 0))


class Wallet(unittest.TestCase):
    def test_server_off_for_a_month_pays_one_week_at_most(self):
        y = MGR.Manager(package(40, seed=9), None, log=quiet, now=T0)
        b = next((x for x in y.bots if PL.profile(x).get('wallet_week')), None)
        if b is None:
            self.skipTest('no paying pilot in this roster')
        PL.state(b)['paid'] = T0 - 30 * 86400
        u = b.k['uridium']
        PL.on_login(b, T0)
        self.assertLessEqual(b.k['uridium'] - u, PL.profile(b)['wallet_week'])


if __name__ == '__main__':
    unittest.main()
