"""Event wave 2026-11-23, agent BK round 2: the bots' own team mode queues behave like a lobby (a forming queue draws pilots, company mates
follow each other, waiting grows with the queue but never for hours) and Sector Control matches last by the mode's ticket rule."""
import random
import unittest

import test_bot_team_modes as T1
from bot import brain as B, modes as MD


class Lobby(T1.Base):
    def test_a_queue_with_pilots_draws_more_than_an_empty_one(self):
        self.force('sector_control')
        b = self.side(1, 6)[5]
        ctx = B.Context(b, self.y, self.now)
        g = B.GOALS['pvp_event']
        empty = g.points(b, ctx)
        self.assertEqual(MD.pvp_join(b, ['sc'], self.now, look=True), 0.0)
        self.queue(self.side(2, 3), 'sc')
        three = g.points(b, ctx)
        self.queue(self.side(2, 5)[3:] + self.side(1, 4), 'sc')         # one side ready, the bot's side one short: it would make it start
        near = g.points(b, ctx)
        self.assertGreater(three, empty * 1.3)
        self.assertGreater(near, three * 1.5)

    def test_friends_and_clan_mates_in_a_queue_draw_more(self):
        a, b, c = self.side(1, 3)
        L = dict(state='wait', teams={1: [a], 2: [], 3: []})
        size = {1: 2, 2: 0, 3: 0}
        plain = MD._appeal(b, 'sc', L, size)
        b.k['friends'] = [a.name]
        self.assertAlmostEqual(MD._appeal(b, 'sc', L, size) - plain, MD.QUEUE_MATE)
        c.k['clan'] = a.k['clan'] = 77
        self.assertAlmostEqual(MD._appeal(c, 'sc', L, size) - plain, MD.QUEUE_MATE)

    def test_with_no_queue_each_pilot_opens_the_mode_it_likes(self):
        self.force('team_deathmatch', 'sector_control')
        opened = set()
        for b in self.y.bots[:12]:
            MD.LOBBY.clear()                                                # every pilot alone: only its taste (and a little chance)
            opened.add(MD.pvp_join(b, ['tdm', 'sc'], self.now)[0])
        self.assertEqual(opened, {'tdm', 'sc'})

    def test_a_forming_queue_calls_free_company_mates_of_its_band(self):
        self.force('sector_control')
        waiting = self.side(1, 2) + self.side(2, 5)
        key = self.queue(waiting, 'sc')
        free = [b for b in self.y.bots if b.company == 1 and b not in waiting]
        free[0].k['friends'] = [waiting[0].name]
        for b in free:
            b.k['intent'] = None
            b.r = T1.Low(1)
        busy = free[-1]
        busy.target = B.GOALS['pvp_match']
        MD._recruit(self.y, key, MD.LOBBY[key], self.now)
        called = [b for b in self.y.bots if (b.k.get('intent') or {}).get('target') == 'pvp_event']
        self.assertTrue(called)
        self.assertTrue(all(b.company == 1 and b in free for b in called), [b.name for b in called])
        self.assertLessEqual(len(called), 3)                                 # company 1 needs 3 more for the minimum (5)
        self.assertNotIn(busy, called)
        b = called[0]
        b.target, b.plan = B.GOALS['pvp_event'], {}
        B.GOALS['pvp_event'].start(b, B.Context(b, self.y, self.now))
        self.assertEqual(b.plan['lobby'], key)                              # goes to the queue it was called to

    def test_waiting_grows_with_the_queue_but_never_for_hours(self):
        self.force('sector_control')
        b = self.side(1, 1)[0]
        b.target, b.plan = B.GOALS['pvp_event'], {}
        B.GOALS['pvp_event'].start(b, B.Context(b, self.y, self.now))
        key, joined = b.plan['lobby'], b.plan['joined']
        until0 = b.plan['until']
        self.assertLessEqual(until0 - joined, MD.QUEUE_SEC[1])
        others = [x for x in self.y.bots if x.company != 1]
        t = self.now
        for i in range(30):                                                 # a pilot joins every 2.5 minutes for over an hour
            t += 150
            MD.LOBBY[key]['teams'][others[i % len(others)].company].append(others[i % len(others)])
            MD.LOBBY[key]['joins'] += 1
            self.y.now = t
            if b.plan.get('finished'):
                break
            b.target.abstract(b, 5, self.y)
        self.assertTrue(b.plan.get('finished'))
        left = next(o for o in b.events if o['type'] == 'pvp_queue_left')
        self.assertGreater(left['waited'], until0 - joined)                 # it waited longer than it would have for a dead queue
        self.assertLessEqual(left['waited'], MD.QUEUE_MAX_SEC + 150)


class Strife(T1.Base):
    def test_a_bots_reputation_milestone_pays_its_items_once(self):
        import galactic_strife as GS
        from bot import society as SO
        b = self.side(1, 1)[0]
        self.force('galactic_strife')
        st = GS.state(SO.profile(b), self.now)
        st['rep'] = 760                                                    # past the first milestone (750)
        stock0 = dict(b.k.get('stock') or {})
        self.assertEqual(MD.strife_milestones(b, self.now), 1)
        items = dict(GS.milestones(760))[750]
        for loot, n in items:
            self.assertGreaterEqual((b.k.get('stock') or {}).get(loot, 0) - stock0.get(loot, 0), n if loot.startswith('ammunition') else 0)
        self.assertEqual(MD.strife_milestones(b, self.now), 0)              # once


class Rules(T1.Base):
    def test_sector_control_lasts_by_the_ticket_rule(self):
        teams = {1: self.side(1, 5), 2: self.side(2, 6), 3: self.side(3, 3)}
        for seed in range(8):
            r = MD._play('sc', teams, random.Random(seed))
            self.assertGreater(r['sec'], 600)
            self.assertLess(r['sec'], 40 * 60)                              # 500 tickets, x5 bleed after 15 min: no match runs for hours
            self.assertEqual(r['winner'], max(r['score'], key=r['score'].get))
            self.assertEqual(sum(v[0] for v in r['kd'].values()), sum(v[1] for v in r['kd'].values()))
            self.assertEqual(sum(1 for v in r['score'].values() if v > 0), 1)


if __name__ == '__main__':
    unittest.main()
