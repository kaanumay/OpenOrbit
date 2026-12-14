"""Audit 2026-11-22 (S6): PvP modes, clan battle stations and groups.

  - a TDM / SC match (or a CTB raid) whose session ended (logout, disconnect: no hook releases it) kept its drafted bots on the
    pvp_match goal forever: sweep() releases them once the world has been stopped for ORPHAN_SEC;
  - a Sector Control match closed before its world existed did not release its bots; an orphaned SC match kept the underdog damage
    bonus on the (reused) profile, and closing it later cleared a newer match's bonus;
  - TDM / SC sent a dead player home at the match end (a 0 HP ship at X-1) and accepted the draft confirmation while dead;
  - Capture the Beacon: the event ending kept the carried beacon and its slowing;
  - Galactic Strife: the event ending lost the PvP protection look switch-off (the label removal overwrote it);
  - Spaceball: a lead from days ago still gave today's bonus; the ball kept scoring after the event ended;
  - CBS: a module could be removed while the station was being built (a Hull-less, indestructible station); the deflector without the
    right showed "An unknown error" instead of the client's DEFLECTOR_NO_RIGHTS text;
  - group: when the leader left, a bot could become the leader of a group with another human player.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_s6_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402  (temporary save, profile, world)
sys.argv = _ARGV
import event_calendar as CAL  # noqa: E402
import team_deathmatch as TDM  # noqa: E402
import sector_control as SCM  # noqa: E402
import capture_beacon as CTB  # noqa: E402
import galactic_strife as GS  # noqa: E402
import spaceball as SB  # noqa: E402
import cbs  # noqa: E402
import group as GR  # noqa: E402
from player_profile import Profile  # noqa: E402
from bot import manager as MGR  # noqa: E402
from bot import personality as PS  # noqa: E402


def names(msgs):
    return [n for n, f in msgs]


def bot_manager():
    package = dict(name='s6', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                   roster=PS.generate_roster(7, 30, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    for b in y.bots:
        b.k['level'] = 20
    return y


def drafted(bots):
    return [b for b in bots if b.target is not None and b.target.name == 'pvp_match' and not b.plan.get('finished')]


class Modes(unittest.TestCase):
    def setUp(self):
        self.y = bot_manager()
        self.pr = T.new_profile('s6_%d' % id(self), level=20, map_id=1)
        self.pr.d['pilot'].update(factionId=1, clanId=0)
        self.sh = T.shop(self.pr)
        getattr(TDM, 'LIVE', {}).clear()

    def tearDown(self):
        CAL.configure(['x', '--event=none'])
        getattr(TDM, 'LIVE', {}).clear()

    def pick(self, company, n, taken=()):
        return TDM.pick_bots(company, TDM.bracket(20) or {'min_level': 1, 'max_level': 999}, 20, time.time(), set(taken))[:n]

    # ------------------------------------------------------------ orphaned matches
    def test_tdm_orphan_releases_drafted_bots(self):
        CAL.configure(['x', '--event=none,team_deathmatch'])
        td = TDM.TeamDeathmatch(self.pr, self.sh, log=lambda *a: None)
        own = self.pick(1, 3)
        opp = self.pick(2, 3, [b.uid for b in own])
        now = time.time()
        g = TDM.Match(td, 1, 82, 1, 2, own, opp, now)
        td.match = g
        w, _ = T.world(self.pr, 82)
        td.attach(w)
        self.assertEqual(len(drafted(own + opp)), 6)
        w.stopped = True                                   # the session ended: its world stopped, nothing else happens
        TDM.sweep(now)
        self.assertEqual(len(drafted(own + opp)), 6, 'released before the grace period')
        TDM.sweep(now + TDM.ORPHAN_SEC + 1)
        self.assertEqual(drafted(own + opp), [])
        self.assertTrue(g.over)

    def test_tdm_live_match_is_not_swept(self):
        CAL.configure(['x', '--event=none,team_deathmatch'])
        td = TDM.TeamDeathmatch(self.pr, self.sh, log=lambda *a: None)
        own = self.pick(1, 2)
        g = TDM.Match(td, 1, 82, 1, 2, own, [], time.time())
        w, _ = T.world(self.pr, 82)
        g.attach(w)
        TDM.sweep(time.time() + 3600)
        self.assertEqual(len(drafted(own)), 2)

    def test_sc_close_before_map_releases_bots(self):
        CAL.configure(['x', '--event=none,sector_control'])
        sc = SCM.SectorControl(self.pr, self.sh, log=lambda *a: None)
        a, b = self.pick(1, 2), self.pick(2, 3)
        b = [x for x in b if x not in a]
        g = SCM.Match(sc, 1, SCM.bracket(20)['map'], 1, {1: a, 2: b, 3: []}, time.time())
        self.assertTrue(drafted(a + b))
        g.close('left')
        self.assertEqual(drafted(a + b), [])

    def test_sc_orphan_bonus_and_newer_match(self):
        CAL.configure(['x', '--event=none,sector_control'])
        sc = SCM.SectorControl(self.pr, self.sh, log=lambda *a: None)
        m = SCM.bracket(20)['map']
        g = SCM.Match(sc, 1, m, 1, {1: [], 2: self.pick(2, 2)}, time.time())
        w, _ = T.world(self.pr, m)
        g.attach(w)
        for s in g.sectors:
            s['owner'] = 2                                 # the enemy holds every point: the underdog bonus
        self.assertTrue(g.player_mods())
        w.stopped = True                                   # logged out mid-match: the profile is reused by the next session
        self.assertEqual(g.player_mods(), {})
        g2 = SCM.Match(sc, 2, m, 1, {1: [], 2: []}, time.time())
        w2, _ = T.world(self.pr, m)
        g2.attach(w2)
        now = time.time()
        TDM.sweep(now)
        TDM.sweep(now + TDM.ORPHAN_SEC + 1)
        self.assertTrue(g.over)
        self.assertEqual(self.pr.pvp_mods, g2.player_mods)

    # ------------------------------------------------------------ dead players
    def test_tdm_end_does_not_jump_a_dead_player(self):
        CAL.configure(['x', '--event=none,team_deathmatch'])
        td = TDM.TeamDeathmatch(self.pr, self.sh, log=lambda *a: None)
        went = []
        td.change_map = lambda dest, gate, pos: went.append(dest)
        for dead in (True, False):
            g = TDM.Match(td, 1, 82, 1, 2, [], [], time.time())
            td.match = g
            w, _ = T.world(self.pr, 82)
            td.attach(w)
            w.running, w.hero_dead = True, dead
            g.finish(time.time())
            for _, fn in list(w.timers):
                fn()
            self.assertEqual(bool(went), not dead, dead)

    def test_sc_end_does_not_jump_a_dead_player(self):
        CAL.configure(['x', '--event=none,sector_control'])
        sc = SCM.SectorControl(self.pr, self.sh, log=lambda *a: None)
        went = []
        sc.change_map = lambda dest, gate, pos: went.append(dest)
        m = SCM.bracket(20)['map']
        g = SCM.Match(sc, 1, m, 1, {1: [], 2: []}, time.time())
        sc.match = g
        w, _ = T.world(self.pr, m)
        sc.attach(w)
        w.running, w.hero_dead = True, True
        g.end(time.time(), won=False)
        for _, fn in list(w.timers):
            fn()
        self.assertEqual(went, [])

    def test_confirm_while_dead_starts_no_match(self):
        for mode, ev in ((TDM.TeamDeathmatch, 'team_deathmatch'), (SCM.SectorControl, 'sector_control')):
            CAL.configure(['x', '--event=none,' + ev])
            s = mode(self.pr, self.sh, log=lambda *a: None)
            went = []
            s.change_map = lambda dest, gate, pos: went.append(dest)
            w, _ = T.world(self.pr, 1)
            s.world, w.hero_dead = w, True
            s.queued = 1
            s.queue = {'own': [], 'opp': [], 'teams': {1: [], 2: [], 3: []}, 'at': 0, 'next': 0, 'draft': time.time(), 'band': 82,
                       'opp_company': 2}
            s.confirm(True)
            self.assertIsNone(s.match, ev)
            self.assertIsNone(s.queue, ev)
            self.assertEqual(went, [], ev)

    # ------------------------------------------------------------ open-world modes
    def test_ctb_event_end_drops_carried_beacon(self):
        CAL.configure(['x', '--event=none,capture_the_beacon'])
        self.pr.d['position'].update(mapId=6)
        ctb = CTB.CaptureBeacon(self.pr, self.sh, log=lambda *a: None)
        w, _ = T.world(self.pr, 6)
        ctb.attach(w)
        ctb.next_raid = time.time() + 999
        ctb.take(w, CTB.beacon(2, 1))
        self.assertTrue(any(e['source'] == 'ctb' for e in w.hero_effects.get('slow', time.time())))
        CAL.configure(['x', '--event=none'])
        out = ctb.tick(time.time())
        self.assertIsNone(ctb.carrying)
        self.assertIn('CTBBeaconReleasedCommand', names(out))
        self.assertFalse(any(e['source'] == 'ctb' for e in w.hero_effects.get('slow', time.time())))

    def test_gs_event_end_switches_protection_look_off(self):
        CAL.configure(['x', '--event=none,galactic_strife'])
        gs = GS.GalacticStrife(self.pr, self.sh, log=lambda *a: None)
        w, _ = T.world(self.pr, 13)
        now = time.time()
        gs.world, gs.protect_end, gs.protect_from, gs.labels = w, now + 60, now, {w.hid: 500}
        CAL.configure(['x', '--event=none'])
        out = gs.tick(now)
        self.assertTrue(any(n == 'VisualModifierCommand' and f['modifier'] == GS.VM_PVP_PROTECTION and not f['activated'] for n, f in out), out)
        self.assertTrue(any(n == 'PVPSummerEventReputationUpdateCommand' and f['reputation'] == -1 for n, f in out), out)

    def test_spaceball_old_lead_gives_no_bonus(self):
        st = SB.state(self.pr)
        import datetime                                    # pinned to noon, days by the calendar (now - 86400 s missed a day after DST)
        d0 = datetime.date.today()
        noon = time.mktime(d0.timetuple()) + 12 * 3600
        for days, bonus in ((3, False), (1, True)):
            st.pop('bonus_until', None)
            st.update(day=(d0 - datetime.timedelta(days=days)).isoformat(), scores={'1': 0, '2': 5, '3': 0})
            SB.roll_day(self.pr, 2, noon)
            self.assertEqual(bool(st.get('bonus_until')), bonus, days)

    def test_spaceball_ball_goes_when_event_ends(self):
        CAL.configure(['x', '--event=none,spaceball'])
        self.pr.d['position'].update(mapId=16)
        sb = SB.Spaceball(self.pr, self.sh, log=lambda *a: None)
        w, _ = T.world(self.pr, 16)
        sb.attach(w)
        for _, fn in list(w.timers):
            fn()
        ball = sb.ball
        self.assertIsNotNone(ball)
        CAL.configure(['x', '--event=none'])
        sb.next_step = 0
        sb.tick(time.time())
        self.assertNotIn(ball.id, w.npcs)
        self.assertIsNone(sb.ball)


class Stations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.c = cbs.Cbs(self.p, None, lambda *_: None)
        self.a = self.c.ast(2)

    def test_no_unequip_while_building(self):
        iid = cbs.ITEM_BASE + 1
        self.c.st['modules'][str(iid)] = dict(loot='module_hulm-1', level=0, hp=1000, shield=800)
        self.a.update(state='building', build_end=time.time() + 600, slots={'0': {'iid': iid, 'install_end': 0, 'install_sec': 50}})
        out = self.c.unequip(2, iid)
        self.assertEqual(out[0], ('BattleStationErrorCommand', {'type': cbs.E['STATION_ALREADY_BUILDING']}))
        self.assertIn('0', self.a['slots'])

    def test_deflector_without_right(self):
        self.a.update(state='built', deflector={'on': True, 'sec': 1000.0, 'closed_until': 0.0, 'last': time.time()})
        with patch.object(self.c, 'hp', return_value=False):
            out = self.c.deflector_off(2, 30)
        self.assertEqual(out, [('BattleStationErrorCommand', {'type': 14})])        # client DEFLECTOR_NO_RIGHTS
        self.assertTrue(self.a['deflector']['on'])


class Groups(unittest.TestCase):
    def test_leader_passes_to_a_player_before_a_bot(self):
        g = GR.Group(1)
        g.members = [1, 900, 2]
        GR.GROUPS[g.id] = g
        for u in g.members:
            GR.MEMBER[u] = g.id
        self.addCleanup(lambda: [GR.GROUPS.pop(g.id, None)] + [GR.MEMBER.pop(u, None) for u in (1, 900, 2)])
        with patch.object(GR, 'TP', SimpleNamespace(all_=lambda: {}, BOTS=lambda: {900})):
            GR._leave(1, GR.LEFT, {})
        self.assertEqual(g.leader, 2)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    unittest.main()
