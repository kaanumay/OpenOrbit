"""Audit 2026-11-22 S5 (PvE modes, galaxy gates, PvE events): client units and handlers, double charges, lost keys, boss dupes."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
from player_profile import Profile
import world as W
import event_gate as EKP
import galaxy_gates as GALAXY


class Shop:
    """The parts of the shop the modes call (rewards are recorded, messages empty)."""

    def __init__(self):
        self.prizes = []
        self.on_bought = []

    def prize(self, loot, n, *a):
        self.prizes.append((loot, n))
        return []

    reward = prize

    def resource_msgs(self, *a):
        return []

    def money_msgs(self):
        return []

    def apply_stats(self):
        return []

    def activate(self, f):
        return []


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.shop = Shop()


class PlutusTimes(Base):
    """K4b-1: PlutusStatusCommand.timeLeft is read as milliseconds (PlutusUIData.UpdateStatus: (int)timeLeft / 1000)."""

    def status(self, key='plutus', now=None):
        return EKP.EventGates(self.p).plutus_cmds(key, now)[0][1]

    def test_running_time_is_milliseconds(self):
        k = EKP.EventGates(self.p)
        now = time.time()
        k.gate('plutus').update(ready=True, start=now - 100)
        st = k.plutus_cmds('plutus', now)[0][1]['status']
        self.assertEqual(st['mode'], EKP.PLUTUS_RUNNING)
        self.assertEqual(st['timeLeft'], 100000)

    def test_open_time_fits_the_client_int(self):
        st = self.status()['status']                   # no period: 30 days (forced open) = 2.59e9 ms > int32
        self.assertEqual(st['mode'], EKP.PLUTUS_OPEN)
        self.assertTrue(0 < st['timeLeft'] <= 2 ** 31 - 1)

    def test_easy_run_shows_the_normal_records(self):
        k = EKP.EventGates(self.p)
        k.gate('plutus')['durations'] = [700, 900]
        entries = k.plutus_cmds('plutus_easy')[0][1]['scoreEntriesList']
        self.assertEqual(sorted(e['timeInSeconds'] for e in entries), [700, 900])


class FeverStatus(Base):
    """K4b-2: the boost change sends the info command (the window reads only Hero.ShipBoostEventInfoCommand)."""

    def test_boost_change_sends_info(self):
        import fever as FV
        f = FV.Fever(self.p, self.shop)
        f.enabled = lambda: True
        f.active = lambda now=None: True
        f.boosted = lambda now=None: True
        f.compute = lambda now=None: {}
        f.was, f.boosted_was = True, False
        names = [m[0] for m in f.tick(time.time())]
        self.assertIn('ShipBoostEventInfoCommand', names)
        self.assertNotIn('ShipBoostEventBoostInfoCommand', names)


class EchoesRoster(Base):
    """K4b-3: a failed roster selection also opens the client's SELECT_ERR tip (ExpeditionSelectShipCommand has an empty handler)."""

    def test_failed_selection_shows_error(self):
        import echoes as EC
        msgs = EC.Echoes(self.p, self.shop).select_ships({'hangarId': []})
        ui = [f['type'] for m, f in msgs if m == 'ExpeditionShowUiCommand']
        self.assertEqual(ui, [6])


class AstralRank(Base):
    """K4b-4: lastUpdateTime is 0 for the placeholder row (the client shows "-"), the player's real time otherwise."""

    def test_placeholder_row_has_no_time(self):
        import astral as AS
        info = AS.Astral(self.p, self.shop).rank_cmd()[1]['rankInfoCommand']
        self.assertEqual(info['myRank']['lastUpdateTime'], 0)

    def test_player_row_has_the_run_time(self):
        import astral as AS
        a = AS.Astral(self.p, self.shop)
        a.st['run'] = dict(sid='999', items=[], inventory=[], points=700, atlas=0, inside=False, rift=3)
        t0 = int(time.time() * 1000)
        a.end_run(3)
        time.sleep(0.05)
        info = a.rank_cmd()[1]['rankInfoCommand']
        self.assertTrue(t0 <= info['myRank']['lastUpdateTime'] <= t0 + 2000)
        self.assertEqual([r['lastUpdateTime'] for r in info['topRankers']], [info['myRank']['lastUpdateTime']])


class FiestaReentry(Base):
    """Fiesta Gate: re-entering a running difficulty continues it without charging the coupons again."""

    def test_running_gate_is_not_charged_twice(self):
        import fiesta as FS
        if not FS.BY_LEVEL:
            self.skipTest('no Fiesta data')
        FS.active = lambda now=None: True
        self.addCleanup(lambda: setattr(FS, 'active', lambda now=None: FS.EVENT in FS.CAL.active(now)))
        FS.CAL.configure(['x', '--event=none,' + FS.EVENT])            # the gate's run belongs to the running event (SW3: EventGates.running)
        self.addCleanup(lambda: FS.CAL.configure(['x', '--event=none']))
        k = EKP.EventGates(self.p)
        f = FS.Fiesta(self.p, self.shop, k)
        z = FS.BY_LEVEL[1]
        self.p.add_resource(FS.COUPON, 3 * z['voucher'])
        f.enter(1)
        self.assertEqual(self.p.resource(FS.COUPON), 2 * z['voucher'])
        self.assertTrue(k.gate(z['gate'])['ready'])
        f.enter(1)
        self.assertEqual(self.p.resource(FS.COUPON), 2 * z['voucher'])


class TrekKeys(Base):
    """Galaxy Trek: explorations after the last planet is finished cost no FTL Key."""

    def test_keys_only_for_done_explorations(self):
        import galaxy_trek as GT
        g = GT.GalaxyTrek(self.p, self.shop)
        g.st.update(planet=GT.PLANETS, percent=99, done=GT.PLANETS - 1)
        self.p.add_resource(GT.KEY, 10)
        g.explore(10)
        self.assertEqual(g.st['done'], GT.PLANETS)
        self.assertEqual(self.p.resource(GT.KEY), 10 - GT.D.get('cost', 1))


class VortexBoss(Base):
    """Vortex of Greed: the Deadly Battleray is killed once per session; re-entering the same session does not bring a new one."""

    def test_no_second_boss_in_the_same_session(self):
        import vortex as VX
        if not VX.D:
            self.skipTest('no Vortex data')
        mode = VX.Vortex(self.p, self.shop, None)
        mode.m = self.shop
        sent = []
        w = W.World(self.p, sent.extend, lambda *_: None, VX.MAP)
        w.hero = W.Mover(5000, 5000)
        start = time.time() - VX.D['boss']['time_sec'] - 5
        run = VX.VogRun(mode, w, start, start + VX.D['session_sec'], False)
        run.spawn_boss()
        boss = w.npcs[run.boss_id]
        x, y = boss.mover.pos(time.time())
        run.on_kill(boss, x, y)
        again = VX.VogRun(mode, w, start, start + VX.D['session_sec'], False)
        self.assertTrue(again.boss_done)
        other = VX.VogRun(mode, w, start + 3600, start + 3600 + VX.D['session_sec'], False)
        self.assertFalse(other.boss_done)


class GateSetup(Base):
    """GalaxyGateBuilderSetupGateCommand: the client ignores errorCode (HandlePrepareJumpComplete: parts 0, "jump created"),
    so a failed preparation must not send it."""

    def test_failed_setup_sends_no_setup_command(self):
        k = GALAXY.Gates(self.p)
        names = [m[0] for m in k.setup({'gateId': GALAXY.GATES['alpha']['uid']})]
        self.assertNotIn('GalaxyGateBuilderSetupGateCommand', names)
        self.assertIn('GalaxyGateBuilderInfoCommand', names)
        self.assertFalse(k.gate('alpha')['ready'])


class MimesisAfterEnd(Base):
    """Mimesis Mutiny: a run that ends after the event's end does not leak its score into the next edition's total."""

    def test_trip_after_event_end_is_not_kept(self):
        import mimesis as MM
        real = MM.active
        self.addCleanup(lambda: setattr(MM, 'active', real))
        m = MM.Mimesis(self.p, self.shop, None)
        MM.active = lambda now=None: False
        self.p.d['mimesis'] = {}                       # event_end cleared the period
        m.finish_run(900, False)
        self.assertEqual(m.st['trips'], [])
        MM.active = lambda now=None: True
        m.finish_run(900, False)
        self.assertEqual(m.st['trips'], [900])


if __name__ == '__main__':
    unittest.main()
