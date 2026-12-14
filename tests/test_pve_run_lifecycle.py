"""Event wave 2026-11-23, agent EV (round 2): the lifecycle of the PvE runs.
- The calendar switching an event off: a run or battle that began while the event was on finishes under the rules it began with (an
  adaptation; only new entries are refused): Vortex of Greed's Vanguard, World Boss's battle state, Mimesis Mutiny's trip and edition
  ranking, the Gauntlet of Plutus' event points.
- Relog in the middle (logout / disconnect, login): the World Boss battle and the Apotheosis fight resume from the profile; a pilot who
  logs in on a Mimesis Escort map outside a run is not left in a Frozen Labyrinth and goes home.
- The end-of-event rewards come exactly once."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_ev3_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402
sys.argv = _ARGV
import world as W                # noqa: E402
import settings as SET           # noqa: E402
import map_links as H            # noqa: E402
import event_gate as EKP         # noqa: E402
import event_points as OP        # noqa: E402
import vortex as VG              # noqa: E402
import world_boss as WB          # noqa: E402
import mimesis as MM             # noqa: E402
import apotheosis as APO         # noqa: E402
import invasion as IS            # noqa: E402

H.JUMP_DELAY_SEC = 0.3
LOG = lambda s: None


def names(msgs):
    return [n for n, f in msgs]


class Base(unittest.TestCase):
    def setUp(self):
        SET._state['d'] = {'session_always_open': True}

    def tearDown(self):
        T.events()
        SET._state['d'] = {}

    def world(self, pr, map_id):
        pr.d['position'].update(mapId=map_id, x=10000, y=6500)
        w, sent = T.world(pr, map_id)
        self.addCleanup(w.stop)
        return w, sent


class EventEnd(Base):
    def test_vortex_vanguard_stays_for_the_session_in_progress(self):
        T.events('vortex_of_greed')
        pr = T.new_profile('ev3_vg', level=20)
        v = VG.Vortex(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        vip = VG.D.get('vip_item', 'resource_vog-vanguard')
        pr.add_resource(vip, 1)
        w, _ = self.world(pr, VG.MAP)
        with w.lock:
            v.attach(w)
        run = w.gate
        run.score = 1000
        T.events()                                              # the calendar ends the event mid-session
        v.tick(time.time())
        self.assertEqual(pr.resource(vip), 1)
        with w.lock:
            run.evacuate()
        self.assertEqual(v.st['earnings'], int(1000 * VG.D['vip_earnings']))
        v.tick(time.time())                                     # the run is over: now the Vanguard goes
        self.assertEqual(pr.resource(vip), 0)

    def test_world_boss_battle_keeps_its_state_after_the_event_end(self):
        T.events('world_boss')
        pr = T.new_profile('ev3_wb', level=20)
        b = WB.WorldBoss(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        w, _ = self.world(pr, WB.MAP)
        with w.lock:
            b.attach(w)
        b.tick(time.time())
        b.st['total'] = 1234
        T.events()
        b.tick(time.time())
        self.assertEqual(b.st.get('total'), 1234)
        self.assertIsNotNone(pr.d['world_boss'].get('period'))
        b.run.phase = 'closed'                                  # the battle is over: the event end goes on
        b.tick(time.time())
        self.assertEqual(pr.d['world_boss'], {})

    def test_mimesis_trip_of_the_run_counts_and_the_ranking_comes_after_it(self):
        T.events('mimesis_mutiny')
        pr = T.new_profile('ev3_mm', level=20)
        mm = MM.Mimesis(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        mm.pending = ('k', time.time() + 900)
        w, _ = self.world(pr, mm.my_map())
        with w.lock:
            mm.attach(w)
        mm.tick(time.time())                                    # the edition's period
        mm.st['trips'] = [500]
        T.events()
        self.assertEqual(mm.tick(time.time()), [])
        self.assertIsNotNone(pr.d['mimesis'].get('period'))
        run = w.gate
        run.score = 300
        with w.lock:
            run.fail('msg_mutiny_escort_failed_time')
        self.assertIn(300, pr.d['mimesis']['trips'])
        paid = mm.tick(time.time())
        self.assertIn('EventRewardConfirmationCommand', names(paid))
        self.assertEqual(pr.d['mimesis'], {})
        self.assertEqual(mm.tick(time.time()), [])               # once

    def test_plutus_points_of_a_run_in_progress_are_not_wiped(self):
        T.events('plutus')
        pr = T.new_profile('ev3_pl', level=20)
        k = EKP.EventGates(pr, LOG)
        with patch.object(EKP.CAL, 'period', lambda *a, **kw: (1000.0, 2000.0)):     # the edition (a forced event has no period)
            k.add_points('plutus', 50)
        T.events()
        with patch.object(EKP.CAL, 'period', lambda *a, **kw: None):     # past the event's dates: no period any more
            out = k.add_points('plutus', 7)
        self.assertEqual(k.score('plutus')['points'], 57)
        self.assertEqual(out[0][1]['score'], 57)


class Relog(Base):
    def test_world_boss_battle_resumes_after_a_relog(self):
        T.events('world_boss')
        pr = T.new_profile('ev3_wbr', level=20)
        b = WB.WorldBoss(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        w, _ = self.world(pr, WB.MAP)
        with w.lock:
            b.attach(w)
            run = w.gate
            run.boss_at = time.time() - 1
            run.tick(time.time())
        f = run.fortress
        self.assertIsNotNone(f)
        f.hp = f.d['hp'] // 2
        run.dealt = 12345
        with w.lock:
            run.tick(time.time() + WB.RESUME_SAVE_SEC + 1)
        b2 = WB.WorldBoss(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)       # a new session (the old one's memory is gone)
        w2, _ = self.world(pr, WB.MAP)
        with w2.lock:
            b2.attach(w2)
        r2 = w2.gate
        self.assertEqual(r2.dealt, 12345)
        self.assertIsNotNone(r2.fortress)
        self.assertAlmostEqual(r2.fortress.hp / float(r2.fortress.d['hp']), 0.5, places=2)
        self.assertNotIn('resume', b2.st)

    def test_apotheosis_fight_resumes_after_a_relog(self):
        T.events('kristallon_apotheosis')
        pr = T.new_profile('ev3_apr', level=20)
        a = APO.Apotheosis(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        a.ensure()
        a.st.update(state='boss', boss_start=time.time() - APO.D['cooldown_sec'] - 1)
        w, _ = self.world(pr, APO.MAP)
        with w.lock:
            a.attach(w)
        run = w.gate
        self.assertIsNotNone(run.boss)
        run.boss.hp = run.boss.d['hp'] // 2
        run.dealt = 777
        with w.lock:
            run.tick(time.time())
        a2 = APO.Apotheosis(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        w2, _ = self.world(pr, APO.MAP)
        with w2.lock:
            a2.attach(w2)
        r2 = w2.gate
        self.assertEqual(r2.dealt, 777)
        self.assertAlmostEqual(r2.boss.hp / float(r2.boss.d['hp']), 0.5, places=2)

    def test_login_on_an_escort_map_without_a_run(self):
        """The session builds the labyrinth there (no pending run), and send_home leaves a labyrinth alone: the pilot stayed in a Frozen
        Labyrinth full of its aliens outside its event."""
        T.events('mimesis_mutiny')
        f = T.new_profile('ev3_mmf').d['pilot']['factionId']
        escort = next(m for m, c in MM.MAPS.items() if c == f)
        pr = T.new_profile('ev3_mml', level=20, map_id=escort)
        pr.d['position'].update(x=10000, y=6500)
        o = T.Session(pr)
        self.addCleanup(o.stop)
        W.sync()
        self.assertEqual(int(o.w.map_id), escort)
        self.assertIsNone(o.w.labyrinth)
        self.assertFalse([n.tip for n in o.w.npcs.values() if n.tip.startswith('lab_')])
        end = time.time() + 6
        while time.time() < end and int(pr.d['position']['mapId']) == escort:
            time.sleep(0.2)
        self.assertNotEqual(int(pr.d['position']['mapId']), escort)


class Once(Base):
    def test_event_points_end_reward_once(self):
        ev = OP.events()[0]
        T.events(ev)
        pr = T.new_profile('ev3_op', level=20)
        e = OP.EventPoints(pr, T.shop(pr), LOG)
        now = time.time()
        e.tick(now)
        OP.score(pr, ev, 10)
        T.events()
        first, second = e.tick(now + 10), e.tick(now + 20)
        self.assertEqual(names(first).count('EventRewardConfirmationCommand'), 1)
        self.assertEqual(second, [])

    def test_invasion_end_reward_once(self):
        T.events('invasion')
        pr = T.new_profile('ev3_inv', level=12)
        k = EKP.EventGates(pr, LOG)
        i = IS.Invasion(pr, T.shop(pr), k, LOG)
        i.tick(time.time())
        T.events()
        first = i.tick(time.time())
        self.assertTrue(first)
        self.assertEqual(i.tick(time.time()), [])


if __name__ == '__main__':
    unittest.main()
