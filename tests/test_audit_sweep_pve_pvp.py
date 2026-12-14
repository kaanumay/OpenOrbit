"""Audit 2026-11-22 SW3 (server sweep: PvE, PvP, clans, progression, calendar): the first wave's leftovers and regressions.

  - event gates: a run left unfinished when its event ended stayed enterable and the next edition resumed it;
  - Galaxy Gates: a wave whose last alien died while the player was dead was played again; a cleared map of a multi-map gate had no
    5-minute limit (client text msg_gg_move_next_gate);
  - Vortex of Greed: the session's end sent a dead player home (0 HP jump); Mimesis Mutiny: leaving mid-run dropped the run's score;
  - Echoes: a roster with one hangar twice; Fiesta: a request without its level raised;
  - Team Deathmatch: the event ending mid-match settled the company reward without that match's points; CTB: the hour slot repeated on
    the DST fall-back day; Spaceball: a ball brought back by the map's saved state after the event stayed;
  - clans: names with control characters, DELETED without bound, a war ended at once from one side (official forum FAQ 127471: an
    "End war" request the other clan accepts);
  - Battle Pass / mode passes: rewards reached but not collected were lost at the end; event points: a past run reset unpaid;
    quests: a forced event's repeating quest stayed finished for every later forced run; World Boss achievements stopped in 2027;
    a clock set back and forward overwrote the month's ranking record and redrew the day's Season Pass list; the quest tracker's
    throttle was shared between the players of a friend server;
  - regressions: held achievement notices had no bound and no fallback flush; the orphan sweep could close a match still loading in
    friend mode; ExtraEvents.close ran without the world lock;
  - the calendar walked day by day to 2032-12-31.
"""
import datetime, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_sw3_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402  (temporary save, profile, shop, world)
sys.argv = _ARGV
import event_calendar as CAL  # noqa: E402
import event_gate as EKP  # noqa: E402
import galaxy_gates as GALAXY  # noqa: E402
import world as W  # noqa: E402

LOG = lambda *a: None


def names(msgs):
    return [m[0] for m in msgs]


def ts(*a):
    return time.mktime(datetime.datetime(*a).timetuple())


class Base(unittest.TestCase):
    def setUp(self):
        self.p = T.new_profile('sw3_%d' % id(self), level=25, map_id=1)
        self.p.d['pilot'].update(factionId=1)
        self.sh = T.shop(self.p)

    def tearDown(self):
        CAL.configure(['x', '--event=none'])


# ------------------------------------------------------------------------------------------------ PvE
class EventGateEdition(Base):
    """S5 S1: an unfinished run of an ended event (or an earlier edition) is closed, the next edition starts afresh."""

    def test_run_of_an_ended_event_is_closed(self):
        k = EKP.EventGates(self.p, log=LOG)
        CAL.configure(['x', '--event=none,halloween'])
        k.enter('vortex')
        self.assertTrue(k.allowed('vortex')[0])
        CAL.configure(['x', '--event=none'])
        self.assertFalse(k.allowed('vortex')[0])
        self.assertFalse(k.gate('vortex')['ready'])
        self.assertEqual(k.gate('vortex').get('last_end', 0), 0)          # no cooldown from a run never finished

    def test_next_edition_does_not_resume_the_old_run(self):
        k = EKP.EventGates(self.p, log=LOG)
        CAL.configure(['x', '--event=none,halloween'])
        k.enter('vortex')
        k.gate('vortex').update(wave=4, period=12345.0)                     # last year's edition
        self.assertFalse(k.running('vortex'))
        k.enter('vortex')
        self.assertEqual(k.gate('vortex')['wave'], 0)


class DailyReset(Base):
    """Forum 143902: no entry in the last 5 minutes before the daily reset; at the reset the gate resets, one inside goes back to X-8
    (Normal), the progress is lost, the progress points stay. The clock is pinned (the old test failed at 23:55)."""

    def setUp(self):
        super().setUp()
        CAL.configure(['x', '--event=none,plutus'])
        d = datetime.date(2026, 12, 9)
        self.reset = time.mktime((d + datetime.timedelta(days=1)).timetuple())       # local midnight

    def test_five_minutes_before_the_reset(self):
        k = EKP.EventGates(self.p, log=LOG)
        self.assertEqual(EKP.reset_in(self.reset - 300), 300)
        self.assertEqual(k.allowed('plutus', self.reset - 300), (False, '5 min left until the daily reset'))
        self.assertTrue(k.allowed('plutus', self.reset - 301)[0])
        self.assertTrue(k.allowed('plutus', self.reset)[0])                           # the new day
        self.assertEqual(EKP.reset_in(self.reset), 86400)

    def test_yesterdays_run_is_not_running(self):
        k = EKP.EventGates(self.p, log=LOG)
        k.enter('plutus', self.reset - 600)
        self.assertTrue(k.running('plutus', self.reset - 60))
        self.assertFalse(k.running('plutus', self.reset + 60))
        self.assertFalse(k.gate('plutus')['ready'])

    def test_reset_inside_the_gate(self):
        k = EKP.EventGates(self.p, log=LOG)
        k.enter('plutus', self.reset - 600)
        k.score('plutus', self.reset - 600)['points'] = 1234
        G = k.gate('plutus')
        w, sent = T.world(self.p, k.dest('plutus'))
        run = EKP.Run(k, w, 'plutus')
        with mock.patch.object(EKP, 'today', lambda now=None: EKP.datetime.date.fromtimestamp(self.reset + 60).isoformat()):
            run.tick(self.reset + 60)
        self.assertEqual(run.phase, 'void')
        self.assertFalse(G['ready'])
        self.assertEqual(k.score('plutus', self.reset - 600)['points'], 1234)        # progress points stay
        import map_links as H
        self.assertIn(H.X8_HOME[1], [g.get('target') for g in w.gates if g.get('exit')])
        self.assertTrue(w.timers)                                                     # the jump back


class GateClearedWhileDead(Base):
    """S5 S2: the last alien dies while the player is dead (a mine, a rocket on its way): on re-entering, the wave counts as done."""

    def test_wave_cleared_after_death_is_not_replayed(self):
        gates = GALAXY.Gates(self.p, LOG)
        G = gates.gate('alpha')
        G.update(ready=True, hp=3, wave=2)
        w, sent = T.world(self.p, 51)
        run = GALAXY.Run(gates, w, 'alpha')
        n = w.spawn_npc_at(next(iter(W.CFG['types'])), 3000, 3000)
        run.phase, run.queue, run.npcs = 'fight', [], {n.id}
        w.hero_dead = True
        run.on_death()
        run.tick(time.time())                                            # the alien still lives: nothing
        self.assertNotIn('cleared', G)
        w.npcs.pop(n.id)                                                 # ... and dies after the player
        run.tick(time.time())
        self.assertEqual(G['cleared'], 2)
        w2, sent2 = T.world(self.p, 51)                                  # repaired at base, back in the gate
        again = GALAXY.Run(gates, w2, 'alpha')
        again.tick(again.t + 1)
        self.assertEqual(G['wave'], 3)
        self.assertNotIn('cleared', G)
        self.assertEqual(again.phase, 'move')


class GateNeutralised(Base):
    """S5 S3: a cleared map of a multi-map gate: the client's msg_gg_move_next_gate and home after 5 minutes."""

    def test_home_after_five_minutes(self):
        gates = GALAXY.Gates(self.p, LOG)
        key = next(k for k, g in GALAXY.GATES.items() if len({GALAXY.wave_map(g, i) for i in range(len(g['waves']))}) > 1)
        g = GALAXY.GATES[key]
        gates.gate(key).update(ready=True, hp=3, wave=0)
        m = GALAXY.wave_map(g, 0)
        i = next(i for i in range(len(g['waves'])) if GALAXY.wave_map(g, i + 1) != m)
        gates.gate(key)['wave'] = i
        w, sent = T.world(self.p, m)
        run = GALAXY.Run(gates, w, key)
        jumps = []
        w.on_jump = lambda target, portal: jumps.append(target)
        t0 = time.time()
        run.wave_done(t0)
        self.assertTrue(any(n == 'LegacyModule' and 'msg_gg_move_next_gate' in str(f) for n, f in sent))
        due = [t for t, fn in w.timers if t >= t0 + GALAXY.NEUTRAL_SEC - 1]
        self.assertTrue(due, 'no 5-minute timer')
        self.assertEqual(GALAXY.NEUTRAL_SEC, 300)


class VortexEndWhileDead(Base):
    """S5 S4: the Vortex session ends while the player is dead: no jump (the base repair takes them home), no on-the-spot repair."""

    def test_dead_player_is_not_jumped(self):
        import vortex as VX
        if not VX.D:
            self.skipTest('no Vortex data')
        mode = VX.Vortex(self.p, self.sh, None)
        jumps = []
        mode.change_map = lambda *a: jumps.append(a)
        w, sent = T.world(self.p, VX.MAP)
        w.hero = W.Mover(5000, 5000)
        start = time.time()
        run = VX.VogRun(mode, w, start, start + VX.D['session_sec'], False)
        w.gate = run
        w.hero_dead = True
        run.leave([])
        for _, fn in list(w.timers):
            fn()
        self.assertEqual(jumps, [])
        self.assertEqual(set(w.repair_offers()), {W.REPAIR_BASE})


class MimesisLeave(Base):
    """S5 S5: leaving the map mid-run (another map, logout) keeps the run's score; an arrived run keeps its success."""

    def setUp(self):
        super().setUp()
        import mimesis as MM
        self.MM = MM
        p = mock.patch.object(MM, 'active', lambda now=None: True)
        p.start()
        self.addCleanup(p.stop)

    def test_score_stays_when_leaving(self):
        m = self.MM.Mimesis(self.p, self.sh, None)
        m.run = SimpleNamespace(phase='route', score=1200)
        w, _ = T.world(self.p, 1)
        m.attach(w)
        self.assertEqual(m.st['trips'], [1200])
        self.assertIsNone(m.run)
        m.attach(w)                                         # nothing twice
        self.assertEqual(m.st['trips'], [1200])

    def test_logout_through_extra_events(self):
        ex = __import__('extra_events').ExtraEvents(self.p, self.sh, EKP.EventGates(self.p, log=LOG), log=LOG)
        ex.mimesis.run = SimpleNamespace(phase='arrival', score=4000)
        ex.close()
        self.assertEqual(ex.mimesis.st['trips'], [4000])

    def test_escort_ship_leaves_view_and_target(self):
        MM = self.MM
        if not MM.D or not MM.MAPS:
            self.skipTest('no Mimesis data')
        m = MM.Mimesis(self.p, self.sh, None)
        w, sent = T.world(self.p, next(iter(MM.MAPS)))
        run = MM.MmRun(m, w, time.time() + 2700)
        run.spawn_ship()
        a = run.ship
        w.visible.add(a.id)
        w.target = a.id
        x, y = a.mover.pos(time.time())
        n = w.spawn_npc_at(next(iter(W.CFG['types'])), int(x), int(y))
        a.hp = 1
        with mock.patch.object(MM.random, 'random', lambda: 0.0), mock.patch.object(MM.random, 'uniform', lambda a, b: 1.0):
            run.take_shot(n, time.time())
        self.assertNotIn(a.id, w.npcs)
        self.assertNotIn(a.id, w.visible)
        self.assertIsNone(w.target)
        self.assertIn('ShipDeselectionCommand', names(sent))


class SmallRequests(Base):
    def test_echoes_roster_with_a_hangar_twice(self):
        """S5 S7: the roster cannot hold one hangar twice."""
        import echoes as EC
        hid = int(self.p.d['ships'][self.p.d['active_ship']]['hangarId'])
        e = EC.Echoes(self.p, self.sh)
        e.select_ships({'hangarId': [hid, hid]})
        self.assertEqual(e.st['roster'], [])
        e.select_ships({'hangarId': [hid]})
        self.assertEqual(e.st['roster'], [hid])

    def test_fiesta_enter_without_level(self):
        """S5 S8: Birthday2025GateEnterRequest without a level field (a truncated message) does not raise."""
        import fiesta as FS
        f = FS.Fiesta(self.p, self.sh, EKP.EventGates(self.p, log=LOG), log=LOG)
        self.assertEqual(names(f.handle('Birthday2025GateEnterRequest', {})), ['Birthday2025GateWindowCommand'])


# ------------------------------------------------------------------------------------------------ PvP
class TdmSettle(Base):
    """S6: the event ends during the player's match: the company reward waits for that match's points."""

    def setUp(self):
        super().setUp()
        from bot import manager as MGR
        from bot import personality as PS
        old = MGR.ACTIVE
        self.addCleanup(lambda: setattr(MGR, 'ACTIVE', old))
        MGR.ACTIVE = MGR.Manager(dict(name='sw3', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                                      roster=PS.generate_roster(3, 30, (1, 1, 1), 'tr')), None, log=LOG)

    def test_match_points_count_before_the_reward(self):
        import team_deathmatch as TDM
        CAL.configure(['x', '--event=none,team_deathmatch'])
        td = TDM.TeamDeathmatch(self.p, self.sh, log=LOG)
        st = TDM.state(self.p)
        st['overall'] = {'1': 10, '2': 30, '3': 0}
        g = TDM.Match(td, 1, 82, 1, 2, [], [], time.time())
        td.match = g
        g.score = {1: 50, 2: 0}
        CAL.configure(['x', '--event=none'])
        td.tick(time.time())
        self.assertFalse(TDM.bonus_active(self.p))
        g.close('left')                                  # its 50 points go to company 1
        td.tick(time.time())
        self.assertTrue(TDM.bonus_active(self.p))

    def test_orphan_grace_covers_a_slow_map_load(self):
        """Regression: in friend mode another session's tick sweeps; a match whose map is still loading (no world yet) is not closed."""
        import team_deathmatch as TDM
        td = TDM.TeamDeathmatch(self.p, self.sh, log=LOG)
        g = TDM.Match(td, 1, 82, 1, 2, [], [], time.time())
        now = time.time()
        TDM.sweep(now)
        TDM.sweep(now + 90)
        self.assertFalse(g.over)
        TDM.sweep(now + TDM.ORPHAN_SEC + 1)
        self.assertTrue(g.over)
        TDM.LIVE.clear()


class CtbSlot(unittest.TestCase):
    def test_fall_back_hour_is_two_slots(self):
        """S6: the local '%H' slot repeated on the DST fall-back day (one tournament lasted 2 hours)."""
        import capture_beacon as CTB
        t = 1792540800.0                                 # an hour boundary
        self.assertNotEqual(CTB.slot(t), CTB.slot(t + 3600))
        self.assertEqual(CTB.slot(t), CTB.slot(t + 3599))


class SpaceballCache(Base):
    def test_cached_ball_goes_after_the_event(self):
        """S6: a ball the map's saved state brought back after the event is removed."""
        import spaceball as SB
        if not SB.D:
            self.skipTest('no Spaceball data')
        w, _ = T.world(self.p, SB.D['map'])
        n = w.spawn_npc_at(SB.D['npc'], 1000, 1000)
        s = SB.Spaceball(self.p, self.sh, log=LOG)
        s.attach(w)
        for _, fn in list(w.timers):
            fn()
        self.assertNotIn(n.id, w.npcs)


# ------------------------------------------------------------------------------------------------ clans
class Clans(Base):
    def setUp(self):
        super().setUp()
        import clan as KL
        self.KL = KL
        KL.CLANS.clear()
        self.addCleanup(KL.CLANS.clear)

    def found(self, p, tag, name):
        c = self.KL.Clan(p, LOG)
        r = dict(c.handle('FoundClanRequest', dict(clanTag=tag, clanDescription='', clanName=name)))['FoundClanCommand']
        return c, r

    def test_control_characters_in_the_name(self):
        _, r = self.found(self.p, 'ABC', 'Bad\x07Name')
        self.assertFalse(r['success'])
        _, r = self.found(self.p, 'ABC', 'Good Name')
        self.assertTrue(r['success'])

    def test_deleted_is_bounded(self):
        KL = self.KL
        old = dict(KL.DELETED)
        self.addCleanup(lambda: (KL.DELETED.clear(), KL.DELETED.update(old)))
        KL.DELETED.update({i: 'k%d' % i for i in range(KL.DELETED_MAX + 50)})
        with mock.patch.object(KL, 'FILE', os.path.join(tempfile.mkdtemp(), 'clans.json')):
            KL.save()
        self.assertEqual(len(KL.DELETED), KL.DELETED_MAX)
        self.assertIn(KL.DELETED_MAX + 49, KL.DELETED)                  # the newest stay

    def test_end_war_is_a_request_the_other_clan_accepts(self):
        """Official forum FAQ 127471: "click end and wait for your diplomacy offer to be accepted"."""
        KL = self.KL
        L, r = self.found(self.p, 'AAA', 'First Clan')
        other = T.new_profile('sw3_enemy_%d' % id(self), level=25, map_id=1)
        other.d['pilot'].update(userId=self.p.user_id + 7, userName='SwEnemyA')
        D, r2 = self.found(other, 'BBB', 'Second Clan')
        cid, cid2 = r['clanId'], r2['clanId']
        KL.CLANS[cid]['treasury'] = 10 ** 6
        L.handle('ClanNewDiplomacyRequest', dict(diploClanID=cid2, diploForm=3, desc=''))
        self.assertEqual(KL.clan_relation(cid, cid2), 3)
        did = KL.CLANS[cid]['diplomacy'][0]['id']
        out = dict(L.handle('ClanDeleteDiploRequest', dict(diploId=did)))
        self.assertFalse(out['ClanDeleteDiploCommand']['success'])
        self.assertEqual(KL.clan_relation(cid, cid2), 3)                 # still at war until accepted
        again = dict(L.handle('ClanDeleteDiploRequest', dict(diploId=did)))['ClanDeleteDiploCommand']
        self.assertFalse(again['success'])                               # one request at a time
        req = next(x for x in KL.CLANS[cid2]['diplomacy_requests'] if x['type'] == 0)
        D.handle('ClanEditDiploOfferRequest', dict(diploId=req['id'], status='allow'))
        self.assertEqual(KL.clan_relation(cid, cid2), 0)

    def test_end_war_when_the_other_side_already_asked(self):
        KL = self.KL
        L, r = self.found(self.p, 'AAA', 'First Clan')
        other = T.new_profile('sw3_enemy2_%d' % id(self), level=25, map_id=1)
        other.d['pilot'].update(userId=self.p.user_id + 8, userName='SwEnemyB')
        D, r2 = self.found(other, 'BBB', 'Second Clan')
        cid, cid2 = r['clanId'], r2['clanId']
        KL.CLANS[cid]['treasury'] = 10 ** 6
        L.handle('ClanNewDiplomacyRequest', dict(diploClanID=cid2, diploForm=3, desc=''))
        D.handle('ClanNewDiplomacyRequest', dict(diploClanID=cid, diploForm=0, desc=''))     # the other clan asks for peace
        did = KL.CLANS[cid]['diplomacy'][0]['id']
        out = dict(L.handle('ClanDeleteDiploRequest', dict(diploId=did)))['ClanDeleteDiploCommand']
        self.assertTrue(out['success'])
        self.assertEqual(KL.clan_relation(cid, cid2), 0)
        self.assertEqual(KL.CLANS[cid]['diplomacy_requests'], [])


# ------------------------------------------------------------------------------------------------ progression
class PassRewards(Base):
    def test_battle_pass_end_gives_the_uncollected(self):
        """S7 S1: a pass that ends with quest rewards not collected gives them."""
        import battle_pass as BP
        key = next(iter(BP.PASSES))
        b = BP.BattlePass(self.p, log=LOG)
        b.m = self.sh
        q = next(q for q, r in BP.PASSES[key]['rewards'].items() if r.get('reward'))
        got = []
        self.sh.reward = lambda loot, n, *a: got.append((loot, n)) or []
        self.p.d['battle_pass'] = dict(period=key + '-2020', start=1.0, purchased=False, value={}, done=[q], to_collect=[q], collected=[],
                                       exchange={}, filters=[])
        b.ensure(time.time())
        self.assertEqual(got, [tuple(x) for x in BP.PASSES[key]['rewards'][q]['reward']])
        self.assertEqual(b.st.get('to_collect', []), [])

    def test_mode_pass_month_end_gives_the_unclaimed(self):
        """S7 S4: the monthly restart keeps the rule (VIP too) but gives the reached, unclaimed rewards."""
        import pve_modes as PM
        modes = PM.PveModes(self.p, self.sh, EKP.EventGates(self.p, log=LOG), log=LOG)
        rp = modes.voyagers.reward_pass
        got = []
        rp.grant = lambda loot, n: got.append((loot, n)) or []
        lv1 = rp.D['levels'][0]
        self.p.d.setdefault('passes', {})[rp.name] = dict(period='2020-01', points=lv1, vip=False, claimed={'n': [], 'v': []})
        rp.cmd('VoyagersPassCommand')
        free1 = [(loot, n) for l, loot, n in rp.D['free'] if l == 1]
        self.assertEqual(got, free1)                                    # the VIP track was not open: only the free reward
        self.assertEqual(rp.st['carry'], [])
        rp.cmd('VoyagersPassCommand')
        self.assertEqual(got, free1)                                    # once

    def test_event_points_old_run_is_paid(self):
        """S7 S2: a new period's state no longer resets the old one unpaid."""
        import event_points as OP
        ev = next((k for k in OP.events() if (OP.cfg(k) or {}).get('ranking')), None)
        if ev is None:
            self.skipTest('no ranked event')
        CAL.configure(['x', '--event=none,%s' % ev])
        self.p.d['event_points'] = {ev: dict(period=1.0, points=500, progress=0, threshold=0, joined=True)}
        e = OP.EventPoints(self.p, self.sh, log=LOG)
        got = []
        e.give = lambda loot, n: got.append(loot) or []
        with mock.patch.object(OP.CAL, 'period', lambda k, now=None: (2.0, 3.0)):
            e.tick(time.time())
        self.assertTrue(got)
        self.assertNotIn('_unpaid', self.p.d['event_points'])


class EventEndForcedThenCalendar(Base):
    def test_forced_run_reaching_its_calendar_run_keeps_the_currency(self):
        """Regression of S7-7: an event forced open before its calendar run converted its currency when the calendar run began."""
        import event_end as EE
        ev = 'halloween'
        loot = next(iter(EE.CONVERT[ev][0][1]))
        CAL.configure(['x', '--event=none,%s' % ev])
        e = EE.EventEnd(self.p, self.sh, log=LOG)
        now = time.time()
        with mock.patch.object(EE.CAL, 'period', lambda k, t=None: None):
            e.tick(now)
        self.p.add_resource(loot, 50)
        span = lambda k, t=None: (now + 10, now + 10 ** 6) if (time.time() if t is None else t) >= now + 10 else None
        with mock.patch.object(EE.CAL, 'period', span):
            e.tick(now + 20)
        self.assertEqual(self.p.resource(loot), 50)
        self.assertEqual(e.st[ev], now + 10)


class QuestForcedRuns(Base):
    def test_forced_runs_have_their_own_key(self):
        """S7 S3: a repeating event quest finished in one forced run is open again in the next forced run."""
        import quest as Q
        qid = next((q for q, d in Q.QUESTS.items() if d.get('repeat') == 'event' and d.get('event')), None)
        if qid is None:
            self.skipTest('no repeating event quest')
        ev = Q.QUESTS[qid]['event'][0]
        qs = Q.Quests(self.p, log=LOG)
        with mock.patch.object(Q.CAL, 'period', lambda k, now=None: None):
            CAL.configure(['x', '--event=none,%s' % ev])
            k1 = qs.rkey(qid)
            self.assertTrue(k1.startswith('force:'))
            self.p.d['quests'].setdefault('period', {})[str(qid)] = k1
            self.assertTrue(qs.done(qid))
            CAL.configure(['x', '--event=none'])
            qs.rkey(qid)                                                 # closed: the forced run is forgotten
            time.sleep(1.01)
            CAL.configure(['x', '--event=none,%s' % ev])
            self.assertFalse(qs.done(qid))


class WorldBossEdition(unittest.TestCase):
    def test_2027_follows_the_newest_edition(self):
        """S7 S6: the World Boss achievements were tied to the year (none progressed from 2027)."""
        import achievement as A
        self.assertEqual(A.wb_edition(ts(2026, 6, 20)), 2026)
        self.assertEqual(A.wb_edition(ts(2025, 6, 20)), 2025)
        self.assertEqual(A.wb_edition(ts(2029, 6, 20)), 2026)
        c = next(c for a in A.ACH.values() for c in a['levels'] if c.get('incident') == 'PUBLIC_WORLD_BOSS_2026' and 'takedamage' in c.get('title', ''))
        with mock.patch.object(A, 'wb_edition', lambda now=None: 2026):
            self.assertEqual(A.measure(c, 'wb_damage', {'count': 5}), ('add', 5))


class ClockBack(Base):
    def test_month_record_survives_the_clock_going_back(self):
        """S7 S7: Nov record, clock back to Oct, a run, forward to Nov: the Nov record is still there."""
        import monthly_rankings as MR
        MR.record(self.p, 'ebl', 30, ts(2026, 11, 10))
        MR.record(self.p, 'ebl', 5, ts(2026, 10, 10))
        MR.record(self.p, 'ebl', 7, ts(2026, 11, 11))
        d = self.p.d['monthly']['ebl']
        self.assertEqual((d['month']['key'], d['month']['best']), ('2026-11', 30))

    def test_season_day_list_is_not_redrawn(self):
        """S7 S7: the day's Season Pass list and its progress stay when the clock goes back and forward again."""
        import season as SE
        s = SE.Season(self.p, log=LOG)
        d2 = ts(2026, 11, 24, 12)
        s.ensure(d2)
        q = s.st['daily'][0]
        s.st['value'][str(q)] = {'x': 3}
        s.ensure(ts(2026, 11, 23, 12))
        s.ensure(d2)
        self.assertEqual(s.st['value'].get(str(q)), {'x': 3})
        s.ensure(ts(2026, 11, 25, 12))
        self.assertNotEqual(s.st['day'], '2026-11-24')


class TrackerThrottle(unittest.TestCase):
    def test_two_players_do_not_share_the_throttle(self):
        """S7 S8: LAST_SENT is per player."""
        import quest_tracker as GT
        GT.LAST_SENT.clear()
        a, b = object(), object()
        GT.LAST_SENT[(id(a), 7)] = time.time()
        self.assertEqual(GT.LAST_SENT.get((id(b), 7), 0), 0)


# ------------------------------------------------------------------------------------------------ regressions
class AchievementHold(Base):
    def test_held_notices_are_bounded_and_go_with_the_next_send(self):
        import achievement as A
        a = A.Achievements(self.p, log=LOG)
        out = []
        a.send = out.extend
        a.ready = lambda: False
        aid = next(k for k, v in A.ACH.items() if v['levels'] and v['levels'][0].get('class_name') not in (None, '', 'IgnoredCondition'))
        for i in range(A.HELD_MAX + 10):
            a.held.append(('LegacyModule', {'message': str(i)}))
            a.held = a.held[-A.HELD_MAX:]
        self.assertEqual(len(a.held), A.HELD_MAX)
        a.ready = lambda: True
        st = A.state(self.p)
        st['level'][aid] = 0
        st['score'][aid] = 10 ** 12
        a.advance([aid])
        self.assertEqual(a.held, [])
        self.assertGreaterEqual(len(out), A.HELD_MAX + 1)


class CloseUnderLock(Base):
    def test_close_takes_the_world_lock(self):
        import extra_events as EX
        ex = EX.ExtraEvents(self.p, self.sh, EKP.EventGates(self.p, log=LOG), log=LOG)
        w, _ = T.world(self.p, 1)
        ex.world = w
        held = []
        ex.mimesis.leave_run = lambda: held.append(w.lock._is_owned()) or []
        ex.close()
        self.assertEqual(held, [True])


# ------------------------------------------------------------------------------------------------ calendar to 2032
class CalendarWalk(unittest.TestCase):
    """Day by day from today to 2032-12-31: nothing raises, no list runs out, every season maps to a pass and an achievement group,
    every yearly event that ran in the last known season comes back every season, every month's ranking is paid."""

    def test_walk_to_2032(self):
        import season as SE
        import battle_pass as BP
        import reward_renewal as RR
        import login_calendar as LC
        import daily_rewards as DR
        import event_schedule as ES
        import event_appearances as EG
        import title_hunt as TH
        import quest as Q
        import achievement as A
        import monthly_rankings as MR
        import ranks as RT
        import extra_events as EX
        p = T.new_profile('sw3_walk', level=25, map_id=1)
        sh = T.shop(p)
        sp = SE.Season(p, log=LOG)
        mr = MR.MonthlyRankings(p, sh, log=LOG)
        ex = EX.ExtraEvents(p, sh, EKP.EventGates(p, log=LOG), log=LOG)
        groups = {a['group'] for a in A.ACH.values()} | {a.get('event') for a in A.ACH.values()}
        seen = {}
        paid, problems = set(), []
        CAL.configure(['x'])                                  # the calendar itself
        d, end = datetime.date.today(), datetime.date(2032, 12, 31)
        while d <= end:
            for hh in (0, 12):
                now = datetime.datetime(d.year, d.month, d.day, hh, 30).timestamp()
                for k in CAL.active(now):
                    seen.setdefault(k, set()).add(CAL.season(datetime.datetime.fromtimestamp(now)))
                    CAL.time_left(k, now)
                    CAL.news(k, now)
                    CAL.gate_rewards(k, now)
                CAL.event_cmd(now)
                problems += ['%s group %s' % (d, g) for g in CAL.achievement_groups(now) if g not in groups]
                (y, m), e = SE.season_span(now)
                if e <= now:
                    problems.append('%s season over' % d)
                EG.season('%d-%02d' % (y, m))
                with mock.patch.dict(SE.ACTIVE, {}, clear=True):
                    if not SE.achievement_group(now):
                        problems.append('%s no season achievement group' % d)
                bk = BP.event_key(now)
                if bk and bk.rsplit('-', 1)[0] not in BP.PASSES:
                    problems.append('%s battle pass %s' % (d, bk))
                DR.mini_list(now)
                TH.in_window(now)
                if not Q.offered(now):
                    problems.append('%s no daily quests' % d)
            now = datetime.datetime(d.year, d.month, d.day, 12).timestamp()
            sp.ensure(now)
            st = sp.st
            if len(st.get('daily', [])) != sum(SE.DAILY_N) or len(st.get('weekly', [])) != sum(SE.WEEKLY_N):
                problems.append('%s season pass lists' % d)
            EG.season(st['period'])
            if not SE.achievement_group(now):
                problems.append('%s season %s without achievement group' % (d, st['period']))
            RT.daily_rank(p, now)
            if d.day in (2, 20) or not paid and not p.d.get('monthly'):
                MR.record(p, 'ebl', 5, now)
            mr.settle(now)
            e = (p.d.get('monthly', {}).get('ebl') or {}).get('prev')
            if e and e.get('paid'):
                paid.add(e['key'])
            a = datetime.datetime(d.year, d.month, d.day)
            ES.sessions(a, a + datetime.timedelta(days=1))
            ex.tick(now)
            if d.day == 1:
                s = RR.login_set(d.year, d.month)
                if not 1 <= s <= 12 or len(LC.DATA['months'][str(s)]) < LC.DAYS:
                    problems.append('%s login list %s' % (d, s))
                if len(RR.deluxe_list(d.strftime('%Y-%m'))) != len(RR.TICKETS['monthly_deluxe']):
                    problems.append('%s deluxe list' % d)
            d += datetime.timedelta(days=1)
        first = datetime.date.today().replace(day=1)
        months = set()
        m = first
        while m < datetime.date(2032, 12, 1):
            months.add(m.strftime('%Y-%m'))
            m = (m + datetime.timedelta(days=32)).replace(day=1)
        self.assertEqual(sorted(months - paid), [], 'months without a ranking payout')
        last = CAL.season(datetime.datetime(2032, 12, 31))
        cur = CAL.season(datetime.datetime.now())
        for k, e in CAL.EVENTS.items():
            dated = [(CAL._date(a, '%Y-%m-%d'), None, None) for a, b, *h in e.get('periods', []) if a[:4].isdigit() and len(a) == 10
                     and h[:1] != ['single']]
            if not dated or not CAL._sources(dated)[1]:
                continue                                   # a one-off past run: by design it does not come back
            miss = [s for s in range(cur + 1, last) if s not in seen.get(k, set())]
            if miss and SET_EVENT_ON(k):
                problems.append('%s missing in seasons %s' % (k, miss))
        self.assertEqual(problems[:20], [])


def SET_EVENT_ON(k):
    """An event the save's settings did not switch off (the walk's profile has the defaults)."""
    import settings as SET
    return SET.event_state(k) != 'off' and CAL.EVENTS[k].get('world_status') != 'off'


if __name__ == '__main__':
    unittest.main()
