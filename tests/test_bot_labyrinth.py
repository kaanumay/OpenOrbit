"""Bots in the Frozen Labyrinth (gate hours, real zone populations, who goes in there and why: bot/modes.Labyrinth) and in the event gates
without an entry limit (The Breach: bot/modes.EventGate.wants)."""
import datetime
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import event_calendar as CAL
from bot import agent_tools as AT
from bot import manager as MGR
from bot import modes as MD
from bot import personality as PS
from bot.goals import mode_run as MR
from bot.state import Bot

at = lambda *a: datetime.datetime(*a).timestamp()
SAT_OPEN, SAT_CLOSED = at(2026, 12, 19, 8, 30), at(2026, 12, 19, 4, 56)


def pilot(no=1, strong=True, **traits):
    p = PS.generate_personality(random.Random(no), 'grinder')
    p['traits'].update(traits)
    b = Bot(dict(no=no, name='pilot%d' % no, company=1, personality=p))
    n = 15 if strong else 1
    b.k['level'] = 20 if strong else 12
    b.k['gear'].update(ship='ship_goliath' if strong else 'ship_phoenix', laser={'equipment_weapon_laser_lf-3': n},
                       shield={'equipment_generator_shield_sg3n-b02': n})
    if strong:
        b.k['stock']['ammunition_laser_mcb-50'] = 100000
    b.loadout_changed()
    b.online = True
    return b


class Labyrinth(unittest.TestCase):
    def setUp(self):
        self.m = MD.Labyrinth()
        official = dict(hours=[[7, 9], [10, 14], [17, 19], [21, 23]], hours_weekend=[[8, 10], [11, 13], [15, 19], [21, 23]])
        for p in (patch.dict(MD.Labyrinth.L, official), patch.object(CAL, 'is_active', lambda k, now=None: True), patch.object(CAL, 'forced', lambda k: False)):
            p.start()
            self.addCleanup(p.stop)

    def test_open_in_the_gate_hours(self):
        """The hours are [from, to] pairs: 'hour in pairs' was never true and no bot ever went in."""
        self.assertTrue(self.m.is_open(SAT_OPEN))
        self.assertFalse(self.m.is_open(SAT_CLOSED))
        self.assertFalse(self.m.is_open(at(2026, 12, 19, 10)))
        self.assertTrue(self.m.is_open(at(2026, 12, 23, 13, 59)))        # weekday slot 10-14

    def test_open_around_the_clock_with_all_day_hours(self):
        with patch.dict(self.m.L, hours=[[0, 24]], hours_weekend=[[0, 24]]):
            self.assertTrue(all(self.m.is_open(at(2026, 12, 19, h, 30)) for h in range(24)))
        self.assertEqual(self.m.time_limit, 7200)

    def test_zones_have_their_aliens_and_stop_a_weak_pilot(self):
        waves = self.m.waves(pilot())
        self.assertEqual(len(waves), 4)
        self.assertTrue(all(ehp > 1_000_000 and dps > 0 and reward['credits'] > 0 for ehp, dps, reward in waves))
        self.assertEqual([w[0] for w in waves], sorted(w[0] for w in waves))
        self.assertEqual(MD.value(pilot(strong=False), self.m), 0.0)     # was: all zones in 0 seconds
        self.assertGreater(MD.value(pilot(), self.m), 0.0)

    def test_the_run_pays_the_keys_its_kills_dropped(self):
        b = pilot()
        self.m.finish(b, 4, 4, 600, NS(random=lambda: 0.0, randint=random.randint))     # every alien drops: 4 zones cost 3 keys
        n = sum(c * self.m.L['alien_spawns'][t]['key'][1] for g in self.m.zones() for t, c in g)
        self.assertEqual(b.k['stock']['resource_key_access-flb'], n - 3)
        self.assertIn(self.m.game_map, (430, 431, 432))

    def test_who_goes_depends_on_the_pilot(self):
        keen = [pilot(i, ambition=.95, patience=.95, rivalry=.9, risk=.9) for i in range(200)]
        calm = [pilot(i, ambition=.1, patience=.1, rivalry=.1, risk=.1) for i in range(200)]
        go = lambda v: sum(1 for b in v if self.m.wants(b, SAT_OPEN))
        self.assertGreater(go(keen), 5 * max(1, go(calm)))
        self.assertLess(go(keen), 160)                                   # not everybody, not even among the keen
        for b in keen[:50]:                                              # asking again in the same slot does not change the answer
            self.assertEqual(self.m.wants(b, SAT_OPEN), self.m.wants(b, SAT_OPEN + 1800))
        b = next(b for b in keen if self.m.wants(b, SAT_OPEN))
        self.assertEqual(self.m.wants(b, SAT_OPEN), 'farming')
        b.mood.it(fatigue=0.9)
        self.assertIsNone(self.m.wants(b, SAT_OPEN))

    def test_friends_inside_draw_a_sociable_pilot(self):
        b, o = pilot(1, sociability=.95, ambition=.1, patience=.1, rivalry=.1, risk=.1), pilot(2)
        o.target, o.plan = NS(name='mod'), {'mod': 'labyrinth'}
        b.k['friends'] = [o.name]
        y = NS(bots=[b, o])
        why = self.m.draws(b, y)
        self.assertEqual(max(why, key=why.get), 'friends')
        self.assertEqual(self.m.draws(b, NS(bots=[b]))['friends'], 0.0)

    def test_a_reason_of_its_own_comes_before_the_best_pay(self):
        g, rich, b = MR.ModeRun(), MD.Mod(), pilot()
        ctx = NS(y=NS(bots=[b]), now=SAT_OPEN)
        for why, best in (('farming', self.m), (None, rich)):
            b._mode_next_check = 0
            with patch.object(MD, 'candidates', lambda bot, now: [rich, self.m]), patch.object(MD, 'value', lambda bot, m: 9 if m is rich else 1), \
                    patch.object(MD.Labyrinth, 'wants', lambda *a: why):
                self.assertTrue(g.eligible(b, ctx))
            self.assertIs(b._mode_candidate, best)

    def test_the_maze_never_takes_more_than_its_share(self):
        package = dict(name='t', mode='normal', progression='progressive', settings=dict(catchup_hours=0, signup_sec=0), roster=PS.generate_roster(3, 50))
        lines = []
        y = MGR.Manager(package, None, log=lines.append, now=SAT_OPEN)
        y.now = SAT_OPEN
        g, ready = MR.ModeRun(), pilot()
        for b in y.bots:
            b.online = True
            b.k['level'], b.k['gear'], b.k['stock'] = 20, dict(ready.k['gear']), dict(ready.k['stock'])
            b.loadout_changed()
            b._mode_candidate, b.target, b.plan = self.m, g, {}
            g.start(b, NS(y=y, now=SAT_OPEN))
        inside = self.m.inside(y)
        self.assertEqual(len(inside), int(50 * self.m.crowd))
        for b in inside:                                         # on their way to the entry map they already hold their places
            for _ in range(40):
                if b.plan['phase'] == 'travel':
                    b.en_route_time = 0
                    g.abstract(b, 5, y)
        self.assertTrue(all(b.game_map in (430, 431, 432) and b.plan['why'] for b in inside))
        self.assertEqual(sum('Frozen Labyrinth (' in x for x in lines), len(inside))        # the server log says who and why


class UnlimitedGates(unittest.TestCase):
    def setUp(self):
        self.gates = {m.uid: m for m in MD.modes()}
        self.m = self.gates['egate_breach_easy']

    def test_only_gates_without_an_entry_limit_are_held_back(self):
        self.assertTrue(self.m.unlimited and self.gates['egate_breach'].unlimited)
        for k in ('egate_plutus', 'egate_birthday', 'egate_vortex', 'egate_quarantine', 'egate_start'):
            self.assertFalse(self.gates[k].unlimited, k)
            self.assertEqual(self.gates[k].wants(pilot(), SAT_OPEN), 'value')

    def test_each_run_of_the_day_makes_the_next_less_likely(self):
        pilots = [pilot(i) for i in range(200)]
        go = lambda: sum(1 for b in pilots if self.m.wants(b, SAT_OPEN))
        first = go()
        self.assertTrue(20 < first < 180, first)
        for b in pilots:
            self.m.save(b, 3, 3, SAT_OPEN)
            self.m.save(b, 3, 3, SAT_OPEN)
        self.assertEqual(self.m.runs_today(pilots[0], SAT_OPEN), 2)
        self.assertLess(go(), first / 2)
        MD.state(pilots[0], self.m.uid)['day'] = '2026-01-01'             # a new day: fresh again
        self.assertEqual(self.m.runs_today(pilots[0], SAT_OPEN), 0)

    def test_a_full_gate_takes_nobody_else(self):
        pilots = [pilot(i) for i in range(50)]
        y = NS(bots=pilots)
        for b in pilots[:4]:
            b.target, b.plan = NS(name='mod'), {'mod': self.m.uid}
        self.assertTrue(self.m.full(pilots[9], y))
        self.assertFalse(any(self.m.wants(b, SAT_OPEN, y) for b in pilots))
        pilots[0].plan['finished'] = True
        self.assertFalse(self.m.full(pilots[9], y))

    def test_a_gate_that_filled_up_does_not_close_the_other_modes(self):
        pilots = [pilot(i) for i in range(50)]
        y = NS(bots=pilots, now=SAT_OPEN)
        for b in pilots[:4]:
            b.target, b.plan = NS(name='mod'), {'mod': self.m.uid}
        b = pilots[9]
        b._mode_candidate, b.plan = self.m, {}
        MR.ModeRun().start(b, NS(y=y, now=SAT_OPEN))
        self.assertTrue(b.plan['finished'])
        self.assertLessEqual(b._mode_next_check, SAT_OPEN)                # was: no mode at all for half an hour
        with patch.object(MD, 'candidates', lambda bot, now: [self.m]):
            self.assertFalse(AT.enter_mode(y, pilots[10], self.m.name)['ok'])       # was: ok, and the pilot stayed out
            for o in pilots[:4]:
                o.target = None
            self.assertTrue(AT.enter_mode(y, pilots[10], self.m.name)['ok'])

    def test_runs_of_simulated_hours_do_not_count_as_today(self):
        b = pilot()
        y = NS(now=SAT_OPEN - 86400, speed=lambda bot: 1.0)
        MR.settle(b, dict(mod=self.m.uid, ul=3, top=3, duration=600, reward={}), y)
        self.assertEqual(self.m.runs_today(b, SAT_OPEN - 86400), 1)
        self.assertEqual(self.m.runs_today(b, SAT_OPEN), 0)

    def test_the_log_gives_the_reason_the_pilot_was_chosen_for(self):
        b, y = pilot(), NS(now=SAT_OPEN, bots=[], log=lambda s: None, map_changed=lambda b, old: None)
        ctx = NS(y=y, now=SAT_OPEN)
        with patch.object(MD, 'candidates', lambda bot, now: [self.m]), patch.object(MD.EventGate, 'wants', lambda *a: 'value'):
            self.assertTrue(MR.ModeRun().eligible(b, ctx))
        b.plan = {}
        with patch.object(MD.EventGate, 'wants', lambda *a: None):        # the hour changed on the way: it was not 'asked'
            MR.ModeRun().start(b, ctx)
        self.assertEqual(b.plan['why'], 'value')


if __name__ == '__main__':
    unittest.main()
