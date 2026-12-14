"""Event wave 2026-11-23, agent EV: what a PvE run or event put on the map is back after the map reload (a respawn on the same map, a
ship change: world.repair / world.reload_ship -> ShipInitializationCommand refreshMap, the client runs SceneChangeHelper.ChangeMapClearData
and rebuilds the hero's unit; ReadyRequest -> world.resend), and the Mimesis Mutiny run is not a Frozen Labyrinth (same map numbers)."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_ev1_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402  (temporary save, profile, world, session; the calendar independent of the date)
sys.argv = _ARGV
import world as W                # noqa: E402
import settings as SET           # noqa: E402
import map_links as H            # noqa: E402
import event_gate as EKP         # noqa: E402
import vortex as VG              # noqa: E402
import world_boss as WB          # noqa: E402
import mimesis as MM             # noqa: E402
import apotheosis as APO         # noqa: E402
import title_hunt as TH          # noqa: E402
import echoes as EC              # noqa: E402
import pve_modes as PM           # noqa: E402

H.JUMP_DELAY_SEC = 0.3


def enter(test, events, dest, settings=None, setup=None):
    """A session on X-1, then a map change to dest (the real ReadyRequest flow: start_world, the systems' attach)."""
    T.events(*events)
    SET._state['d'] = dict(settings or {})
    test.addCleanup(lambda: (T.events(), SET._state.__setitem__('d', {})))
    o = T.Session(T.new_profile('ev1_%s_%d' % (test._testMethodName[-20:], int(time.time() * 1000) % 100000), level=30))
    test.addCleanup(o.stop)
    if setup:
        setup(o)
    o.s.change_map(dest, None)
    o.req('ReadyRequest', readyTypeStr='', readyType=1)
    W.sync()
    return o


def ready(o, i):
    """The client's ReadyRequest after the ShipInitializationCommand (refreshMap) -> what the server sent from mark i on."""
    o.req('ReadyRequest', readyTypeStr='', readyType=1)
    W.sync()
    return o.sock.msgs[i:]


def die(w):
    with w.lock:
        m = []
        w.hero_death(m)
        w.send(m)


def pois(msgs):
    return [f['poiId'] for n, f in msgs if n == 'MapAddPOICommand']


class Reload(unittest.TestCase):
    def test_vortex_free_respawn_restores_the_score_above_the_ship(self):
        """StrikeAndExitScoreCommand writes the score into the hero's unit (UnitInfo.SaeScore); the reload builds a new unit: the coins a
        Vanguard keeps after a death were not shown again until the next box."""
        o = enter(self, ['vortex_of_greed'], VG.MAP, {'session_always_open': True})
        w = o.w
        run = w.gate
        self.assertIsInstance(run, VG.VogRun)
        o.pr.add_resource(VG.D.get('vip_item', 'resource_vog-vanguard'), 1)
        run.score = 1000
        die(w)
        kept = run.score
        self.assertGreater(kept, 0)
        w.death_time -= VG.D['spawn_cooldown_sec'] + 1
        i = o.mark()
        o.req('KillScreenRepairRequest', selection={'repairTypeValue': VG.REPAIR_SAE})
        self.assertTrue(w.reload_pending)
        got = [f for n, f in ready(o, i) if n == 'StrikeAndExitScoreCommand']
        self.assertTrue(got and got[-1]['score'] == kept and got[-1]['uid'] == w.hid, got)

    def test_vortex_ship_change_keeps_the_treasure_spotlight(self):
        o = enter(self, ['vortex_of_greed'], VG.MAP, {'session_always_open': True})
        w = o.w
        w.gate.holder = True
        i = o.mark()
        w.reload_ship()
        vm = [f for n, f in ready(o, i) if n == 'VisualModifierCommand' and f['modifier'] == VG.SPOT_LIGHT]
        self.assertTrue(vm and vm[-1]['activated'] and vm[-1]['userId'] == w.hid, vm)

    def test_world_boss_healing_beacon_after_reload(self):
        o = enter(self, ['world_boss'], WB.MAP, {'session_always_open': True})
        w = o.w
        self.assertIsInstance(w.gate, WB.WbRun)
        i = o.mark()
        w.reload_ship()
        self.assertIn(WB.POI_HEAL, pois(ready(o, i)))

    def test_echoes_hall_hangar_after_ship_change(self):
        """The hall's hangar building (pve_modes.attach sent it once): world.resend -> world.mode_resend -> PveModes.resend_msgs."""
        o = enter(self, [], EC.D['hall'])
        w = o.w
        i = o.mark()
        w.reload_ship()
        self.assertIn(EC.HANGAR_ID, [f.get('assetId') for n, f in ready(o, i) if n == 'AssetCreateCommand'])

    def mimesis(self):
        """Through the X-1 portal (portal_window sets pending) to the company's Escort map."""
        def pend(o):
            o.s.extra.mimesis.pending = ('k', time.time() + 900)
        f = T.new_profile('ev1_mm_f').d['pilot']['factionId']
        o = enter(self, ['mimesis_mutiny'], next(m for m, c in MM.MAPS.items() if c == f), {'session_always_open': True}, setup=pend)
        self.assertIsInstance(o.w.gate, MM.MmRun)
        return o

    def test_mimesis_respawn_in_place_restores_the_protection_zone(self):
        """The zone was sent again only when the freighter moved; a pilot who died outside it (radiation) and respawned there never saw it."""
        o = self.mimesis()
        w = o.w
        die(w)
        i = o.mark()
        o.req('KillScreenRepairRequest', selection={'repairTypeValue': W.REPAIR_LOCATION})
        self.assertTrue(w.reload_pending)
        self.assertIn(MM.POI_ZONE, pois(ready(o, i)))

    def test_mimesis_run_is_not_a_frozen_labyrinth(self):
        """The Escort maps (433, 436, 430) are Frozen Labyrinth map numbers: the session set the labyrinth up on them, so every escort
        run had the labyrinth's 57 aliens, Iceterion's mines and 20 labyrinth portals."""
        o = self.mimesis()
        w = o.w
        self.assertIsNone(w.labyrinth)
        self.assertFalse([n.tip for n in w.npcs.values() if n.tip.startswith('lab_')])
        self.assertFalse([g['gateId'] for g in w.gates if g.get('gate') == 'labyrinth'])
        removed = {f['gateId'] for n, f in o.sock.msgs if n == 'JumpGateRemoveCommand'}
        created = {f['gateId'] for n, f in o.sock.msgs if n == 'JumpgateCreateCommand' and f['gateId'] // 100000 == 1529}   # LAB.PORTAL_BASE
        self.assertLessEqual(created, removed)                 # whatever the client was shown of it is gone again


class Headless(unittest.TestCase):
    """The runs' resend_msgs on a world without a client loop."""

    def setUp(self):
        T.events()
        SET._state['d'] = {}

    def test_event_gate_space_uncertainty_circles_after_reload(self):
        pr = T.new_profile('ev1_eg', level=30)
        k = EKP.EventGates(pr, lambda s: None)
        key = 'plutus'
        w, sent = T.world(pr, EKP.GATES[key]['maps'][0])
        self.addCleanup(w.stop)
        with w.lock:
            run = EKP.Run(k, w, key)
            w.gate = run
            run.radio_start(None, dict(circle=3, distance=[800, 2000], radius=600, warning_sec=3, duration_sec=10), time.time())
        before = [p for p in pois(sent) if p.startswith('plutusSpaceUncertainty')]
        self.assertEqual(len(before), 3)
        sent.clear()
        w.resend()
        self.assertEqual(sorted(p for p in pois(sent) if p.startswith('plutusSpaceUncertainty')), sorted(before))

    def test_apotheosis_radiation_guide_after_reload(self):
        pr = T.new_profile('ev1_apo', level=30)
        a = APO.Apotheosis(pr, T.shop(pr), EKP.EventGates(pr, lambda s: None), lambda s: None)
        w, sent = T.world(pr, APO.MAP)
        self.addCleanup(w.stop)
        with w.lock:
            run = APO.ApoRun(a, w)
            w.gate = run
            run.radiation(time.time())
        self.assertTrue(run.guide)
        sent.clear()
        w.resend()
        vm = [f for n, f in sent if n == 'VisualModifierCommand' and f['modifier'] == APO.GUIDE]
        self.assertTrue(vm and vm[-1]['activated'] and vm[-1]['additionalAttribute'] == '%d|%d' % run.guide, vm)

    def test_prestige_title_above_the_underling_after_reload(self):
        """The Underling's title (legacy 0|n|t) is not in its ShipCreateCommand: it was sent only after a map entry."""
        pr = T.new_profile('ev1_th', level=30)
        th = TH.TitleHunt(pr, T.shop(pr), lambda s: None)
        w, sent = T.world(pr, 5)
        self.addCleanup(w.stop)
        th.attach(w)
        with w.lock:
            n = w.spawn_npc_at(next(t for t in w.CFG_TYPES if t.startswith(TH.CARRIER)), 3000, 3000)
        n.titles = {th.key: '1'}
        th.st['titles'] = {'1': {'owner': 'npc', 'class_name': H.map_class(w.map_id), 'map': 5, 'name': '', 'start': time.time()}}
        now = time.time() + 3
        th.carriers(now)                                     # entry: shown once
        self.assertFalse(th.carriers(now + 1))
        getattr(th, 'resend_msgs', lambda w: [])(w)          # the reload (ExtraEvents.resend_msgs)
        got = th.carriers(time.time() + 3)
        self.assertIn('0|n|t|%d|%d|' % (n.id, TH.TITLE_ID_BASE), str(got))

    def test_echoes_hall_hangar_after_reload(self):
        pr = T.new_profile('ev1_ec', level=30)
        pm = PM.PveModes(pr, None, EKP.EventGates(pr, lambda s: None), lambda s: None)
        w, sent = T.world(pr, EC.D['hall'])
        self.addCleanup(w.stop)
        with w.lock:
            pm.attach(w)
        self.assertIn(EC.HANGAR_ID, [f.get('assetId') for n, f in sent if n == 'AssetCreateCommand'])
        msgs = getattr(pm, 'resend_msgs', lambda w: [])(w)
        self.assertIn(EC.HANGAR_ID, [f.get('assetId') for n, f in msgs if n == 'AssetCreateCommand'])


if __name__ == '__main__':
    unittest.main()
