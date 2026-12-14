"""Event wave 2026-11-23, agent EP, round 2: the team modes wired to the bots' own queues and matches (bot/modes.py, agent BK).

  - the lobby rows (Team Deathmatch, Sector Control) are the bots' queues and matches of the band (pvp_rows), an empty standby without
    them; overview and detail agree; a finished bot match's points count once for the event score;
  - joining: the bots waiting for that match come into the player's queue (pvp_take); joining the bots' running Sector Control match
    takes it over (its pilots, its tickets) and the bots' abstract match neither goes on nor pays;
  - pick_bots: the fewest matches in the last hour first, the level band kept;
  - the release events tdm_done / sc_done say won= on every path;
  - Capture the Beacon's simulated deliveries go to the companies of the level 13+ bot pilots on the X-2 maps.
"""
import time, unittest
from unittest import mock

import test_team_modes_lifecycle as E                    # (temporary save, paths, the shared harness)
import bot.modes as MD  # noqa: E402
from bot.brain import GOALS  # noqa: E402

TDM, SC, CB = E.TDM, E.SC, E.CB


def run_lobby(mode, band, mid, teams, now, score, start=None, end=None):
    """The bots' own running match as bot/modes._start leaves it (pilots on the mode map, plan 'abstract')."""
    key = (mode, band, mid)
    start, end = (now - 450) if start is None else start, (now + 450) if end is None else end
    MD.LOBBY[key] = dict(state='run', teams=teams, start=start, end=end, size={c: len(v) for c, v in teams.items()},
                         res=dict(score=score, winner=None, kd={}, victims={}, sec=end - start))
    for v in teams.values():
        for b in v:
            b.target, b.plan = GOALS['pvp_match'], {'abstract': key, 'match': band, 'end': end}
    return key


def wait_lobby(mode, band, mid, teams):
    key = (mode, band, mid)
    MD.LOBBY[key] = dict(state='wait', teams=teams, ready=None)
    for v in teams.values():
        for b in v:
            b.target, b.plan = GOALS['pvp_event'], {'lobby': key}
    return key


class Round2(E.Base):
    events = 'sector_control,team_deathmatch,capture_the_beacon'

    def setUp(self):
        super().setUp()
        MD.LOBBY.clear()
        self.addCleanup(MD.LOBBY.clear)
        for b in self.y.bots:
            b.target, b.plan, b.online, b.dead_until = None, {}, True, 0
            b.k['matches'] = []
            b.events.clear()

    def side(self, c, n, skip=()):
        return [b for b in self.y.bots if b.company == c and b not in skip][:n]

    # ------------------------------------------------------------ 1. the lobby rows
    def test_tdm_rows_are_the_bots_queue_or_an_empty_standby(self):
        td = self.x.tdm
        rows = {r['matchId']: r for r in td.overview()[1]['overviewModules']}
        self.assertTrue(all(r['playersInOwnTeam'] == r['playersInQueue'] == 0 for r in rows.values()), rows)
        wait_lobby('tdm', 82, 1, {1: self.side(1, 2), 2: self.side(2, 3)})
        r = {r['matchId']: r for r in td.overview()[1]['overviewModules']}[1]
        self.assertEqual((r['matchState'], r['playersInOwnTeam'], r['playersInQueue']), (TDM.MATCH_MAKING, 2, 5))
        d = td.detail(1)[0][1]
        self.assertEqual((d['playersInOwnTeam'], d['playersInOpponentTeam']), (2, 3))

    def test_tdm_running_bot_match_in_lobby_detail_and_event_score(self):
        td = self.x.tdm
        now = time.time()
        run_lobby('tdm', 82, 3, {1: self.side(1, 6), 3: self.side(3, 7)}, now, {1: 40, 3: 20})      # MMO-VRU, half way
        r = {r['matchId']: r for r in td.overview()[1]['overviewModules']}[3]
        self.assertEqual((r['matchState'], r['playersInOwnTeam'], r['pointsOfOwnTeam'], r['pointsOfOpponentTeam']), (TDM.RUNNING, 6, 20, 10))
        d = td.detail(3)[0][1]
        self.assertEqual((d['playersInOwnTeam'], d['playersInOpponentTeam'], d['pointsOfOwnTeam']), (6, 7, 20))
        self.assertAlmostEqual(d['remainingTimeInSecs'], 450, delta=3)
        before = dict(TDM.state(self.pr)['overall'])
        MD.LOBBY[('tdm', 82, 3)]['end'] = now - 1                       # over: its final points, once
        for _ in range(2):
            TDM.sim(TDM.state(self.pr), now)
        after = TDM.state(self.pr)['overall']
        self.assertEqual((after['1'] - before['1'], after['3'] - before['3']), (40, 20))

    def test_sc_rows_are_the_bots_match(self):
        sc = self.x.sc
        now = time.time()
        run_lobby('sc', 202, 2, {1: self.side(1, 7), 2: self.side(2, 6)}, now, {1: 400, 2: 100})
        r = {r['matchId']: r for r in sc.overview()[1]['overviewModules']}
        self.assertEqual((r[2]['matchState'], r[2]['playersOfOwnFaction']), (SC.RUNNING, 7))
        self.assertAlmostEqual(r[2]['remainingTickets'], 450, delta=2)
        self.assertEqual((r[1]['matchState'], r[1]['playersOfOwnFaction'], r[1]['playersInQueue']), (SC.MATCH_MAKING, 0, 0))
        d = sc.detail(2)[0][1]
        self.assertEqual({m['faction']['faction']: m['playerCount'] for m in d['playerCounts']}, {1: 7, 2: 6, 3: 0})
        t = {m['faction']['faction']: m['ticketCount'] for m in d['ticketCounts']}
        self.assertTrue(abs(t[1] - 450) <= 2 and abs(t[2] - 300) <= 2 and t[3] == 0, t)
        self.assertAlmostEqual(d['runningTimeInSecs'], 450, delta=3)

    # ------------------------------------------------------------ 2. joining
    def test_tdm_join_takes_the_waiting_bots(self):
        a, b = self.side(1, 2), self.side(2, 3)
        key = wait_lobby('tdm', 82, 1, {1: a, 2: b})
        w, sent = self.enter(1, station=True)
        self.x.tdm.handle('TeamDeathMatchJoinRequest', {'matchId': 1})
        q = self.x.tdm.queue
        self.assertEqual(([x.uid for x in q['own']], [x.uid for x in q['opp']]), ([x.uid for x in a], [x.uid for x in b]))
        self.assertNotIn(key, MD.LOBBY)

    def test_sc_join_takes_the_waiting_bots(self):
        t = {1: self.side(1, 3), 2: self.side(2, 4), 3: self.side(3, 1)}
        key = wait_lobby('sc', 202, 1, t)
        w, sent = self.enter(1)
        self.x.sc.handle('SectorControlMatchJoinRequest', {'matchId': 1})
        self.assertEqual({c: [x.uid for x in v] for c, v in self.x.sc.queue['teams'].items()}, {c: [x.uid for x in v] for c, v in t.items()})
        self.assertNotIn(key, MD.LOBBY)

    def test_sc_join_running_takes_the_bots_match_over(self):
        now = time.time()
        t = {1: self.side(1, 5), 2: self.side(2, 6)}
        key = run_lobby('sc', 202, 1, t, now, {1: 400, 2: 100})
        w, sent = self.enter(1)
        out = self.x.sc.handle('SectorControlMatchJoinRequest', {'matchId': 1})
        self.assertIn('SectorControlDraftConfirmationCommand', E.names(out))
        self.assertIn(key, MD.LOBBY)                                       # not before the confirmation
        self.x.sc.handle('SectorControlDraftConfirmationRequest', {'accepted': True})
        g = self.x.sc.match
        self.assertNotIn(key, MD.LOBBY)
        self.assertEqual(set(g.stats), {b.uid for v in t.values() for b in v})
        self.assertLessEqual(abs(g.tickets[1] - 450) + abs(g.tickets[2] - 300), 3)       # (half way through the bots' match)
        honor = {b.uid: b.k['honor'] for v in t.values() for b in v}
        self.y.now = now + 1000                                             # past the bots' match's end: nothing settles
        for v in t.values():
            for b in v:
                b.target.abstract(b, 5, self.y)
        self.assertFalse([o for v in t.values() for b in v for o in b.events if o['type'] == 'sc_done'])
        self.assertEqual(honor, {b.uid: b.k['honor'] for v in t.values() for b in v})

    # ------------------------------------------------------------ 3. pick_bots
    def test_pick_bots_fewest_recent_matches_first(self):
        band = TDM.bracket(20)
        now = time.time()
        mine = self.side(1, 99)
        tired = mine[:len(mine) - 2]
        for b in tired:
            b.k['matches'] = [dict(t=now - 300, mode='tdm', won=True, k=1, d=1)]
        for _ in range(10):
            got = TDM.pick_bots(1, band, 20, now, set())
            self.assertEqual({x.uid for x in got[:2]}, {x.uid for x in mine[-2:]})
        low = mine[-1]
        self.addCleanup(low.k.__setitem__, 'level', low.k['level'])
        low.k['level'] = 3                                                 # out of the band: after every pilot in it
        self.assertIs(TDM.pick_bots(1, band, 20, now, set())[-1], low)

    # ------------------------------------------------------------ 4. won= on every release path
    def won(self, bots, kind):
        return [next((o.get('won') for o in reversed(b.events) if o['type'] == kind), 'none') for b in bots]

    def tdm_match(self):
        own, opp = self.side(1, 3), self.side(2, 3)
        g = self.x.tdm.match = TDM.Match(self.x.tdm, 1, 82, 1, 2, own, opp, time.time())
        self.enter(82)
        return g, own, opp

    def test_tdm_release_says_who_won(self):
        g, own, opp = self.tdm_match()
        g.score = {1: 100, 2: 40}
        g.tick(time.time())
        self.assertTrue(g.over)
        self.assertEqual((self.won(own, 'tdm_done'), self.won(opp, 'tdm_done')), ([True] * 3, [False] * 3))

    def test_tdm_release_when_left_early(self):
        g, own, opp = self.tdm_match()
        g.score = {1: 3, 2: 7}
        g.close('left')
        self.assertEqual((self.won(own, 'tdm_done'), self.won(opp, 'tdm_done')), ([False] * 3, [True] * 3))

    def test_sc_release_says_who_won(self):
        g = self.sc_match()
        self.enter(202)
        bots = {c: [s['bot'] for s in g.stats.values() if s['company'] == c] for c in SC.COMPANIES}
        g.tickets[3] = 0
        g.check_tickets(time.time())
        self.assertEqual(self.won(bots[3], 'sc_done'), [False] * len(bots[3]))
        g.tickets[2] = 0
        g.check_tickets(time.time())
        self.assertEqual(self.won(bots[2], 'sc_done'), [False] * len(bots[2]))
        self.assertEqual(self.won(bots[1], 'sc_done'), [True] * len(bots[1]))

    def test_sc_release_when_left_early(self):
        g = self.sc_match()
        self.enter(202)
        bots = {c: [s['bot'] for s in g.stats.values() if s['company'] == c] for c in SC.COMPANIES}
        g.tickets.update({1: 100, 2: 300, 3: 200})
        g.close('left')
        self.assertEqual([self.won(bots[c], 'sc_done') for c in SC.COMPANIES],
                         [[False] * len(bots[1]), [True] * len(bots[2]), [False] * len(bots[3])])

    # ------------------------------------------------------------ 6. Capture the Beacon's simulated deliveries
    def test_ctb_deliveries_by_the_raiders_on_the_x2_maps(self):
        ctb = self.x.ctb
        st = CB.state(self.pr)
        on = {m: set() for m in CB.X2.values()}
        for b in self.side(2, 4):
            on[CB.X2[1]].add(b)                                         # EIC pilots (level 20) on MMO's X-2
        with mock.patch.dict(self.y.on_map, on):
            for _ in range(20):
                st['sim_next'] = 0
                ctb.tick(time.time())
        self.assertEqual(st['scores'], {'1': 0, '2': 20, '3': 0})
        with mock.patch.dict(self.y.on_map, {m: set() for m in CB.X2.values()}):
            st['sim_next'] = 0
            ctb.tick(time.time())
        self.assertEqual(st['scores']['2'], 20)                         # nobody there: no delivery


if __name__ == '__main__':
    unittest.main()
