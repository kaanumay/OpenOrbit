"""Bot play styles (server/bot/playstyle.py): static profile, learning, motivation, breaks, wallet, and the hooks in the decision
engine, shopping, abstract simulation and bot-only groups."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import event_calendar as CAL_
CAL_.configure(['x', '--event=none'])
from bot import personality as PS
from bot import playstyle as PL
from bot import manager as MGR
from bot import brain as B
from bot.state import Bot

T0 = 1_800_000_000.0


def bot(name='Tester', archetype='grinder', **traits):
    p = PS.generate_personality(__import__('random').Random(name), archetype=archetype)
    p['traits'].update(traits)
    k = dict(no=1, name=name, company=2, personality=p)
    b = Bot(k)
    b.hour = lambda: T0
    return b


class Profile(unittest.TestCase):
    def test_deterministic_and_stored(self):
        a, b = bot('Alpha'), bot('Alpha')
        self.assertEqual(PL.profile(a), PL.profile(b))
        self.assertIs(PL.profile(a), a.k['personality']['play'])
        self.assertNotEqual(PL.profile(bot('Beta'))['talent'], PL.profile(a)['talent'])

    def test_roster_stream_untouched(self):
        """Adding play styles must not change existing rosters (names, traits)."""
        r1 = PS.generate_roster(5, 20)
        for x in r1:
            PL.profile(dict(x['personality'], _name=x['name']))
        self.assertEqual([x['name'] for x in r1], [x['name'] for x in PS.generate_roster(5, 20)])

    def test_population_variety(self):
        ps = [PL.generate(dict(PS.generate_personality(__import__('random').Random(i)), _name='p%d' % i)) for i in range(400)]
        for d in PL.DOMAINS:
            v = [p['talent'][d] for p in ps]
            self.assertGreater(max(v) - min(v), 0.5, d)
        self.assertGreater(sum(1 for p in ps if p['quirks']) / len(ps), 0.3)
        self.assertEqual({p['spend'] for p in ps}, {'saver', 'balanced', 'spender', 'impulsive'})
        whales = sum(1 for p in ps if p['wallet'] == 'whale') / len(ps)
        self.assertTrue(0.01 < whales < 0.1, whales)
        for p in ps:
            self.assertFalse({'kamikaze', 'coward'} <= set(p['quirks']))
            self.assertLessEqual(len(p['quirks']), 2)
            self.assertTrue(p['summary'])

    def test_archetype_shapes_talent_and_likes(self):
        import random
        mean = lambda a, f: sum(f(PL.generate(dict(PS.generate_personality(random.Random(a + str(i)), archetype=a), _name=a + str(i))))
                                for i in range(150)) / 150
        self.assertGreater(mean('hunter', lambda p: p['talent']['pvp']), mean('social', lambda p: p['talent']['pvp']) + 0.1)
        self.assertGreater(mean('trader', lambda p: p['talent']['economy']), mean('casual', lambda p: p['talent']['economy']) + 0.1)
        self.assertGreater(mean('quester', lambda p: p['likes']['quest']), mean('hunter', lambda p: p['likes']['quest']) * 1.6)


class Learning(unittest.TestCase):
    def test_practice_moves_toward_talent(self):
        b = bot('Learner')
        pl, st = PL.profile(b), PL.state(b)
        s0 = st['skill']['combat']
        self.assertAlmostEqual(s0, pl['talent']['combat'] * pl['start'], places=3)
        for _ in range(200):
            PL.practice(b, 'grinding', 3600)
        self.assertGreater(st['skill']['combat'], s0)
        self.assertLessEqual(st['skill']['combat'], pl['talent']['combat'] + 1e-9)
        self.assertAlmostEqual(st['skill']['combat'], pl['talent']['combat'], places=2)
        self.assertEqual(st['skill']['pvp'], round(pl['talent']['pvp'] * pl['start'], 4))       # untrained domain stays

    def test_skill_changes_efficiency_and_pvp(self):
        b = bot('Eff')
        st = PL.state(b)
        st['skill'].update(combat=0.1, focus=0.1, pvp=0.1, survival=0.1)
        low = PL.combat_efficiency(b), PL.pvp_factor(b), PL.death_factor(b)
        st['skill'].update(combat=0.9, focus=0.9, pvp=0.9, survival=0.9)
        high = PL.combat_efficiency(b), PL.pvp_factor(b), PL.death_factor(b)
        self.assertGreater(high[0], low[0] * 1.7)
        self.assertGreater(high[1], low[1] * 1.7)
        self.assertLess(high[2], low[2] * 0.5)


class Migration(unittest.TestCase):
    def test_old_bot_counts_its_play_time_as_practice(self):
        new, old = bot('Same'), bot('Same')
        old.k['stats']['duration_sec'] = 200 * 3600
        pl = PL.profile(old)
        for d in PL.DOMAINS:
            self.assertGreater(PL.state(old)['skill'][d], PL.state(new)['skill'][d] - 1e-9)
            self.assertLessEqual(PL.state(old)['skill'][d], pl['talent'][d] + 1e-9)


class PanelEdit(unittest.TestCase):
    def test_bot_window_shows_and_edits_play_style(self):
        from bot import edit as ED
        p = PS.generate_personality(__import__('random').Random(7), archetype='trader')
        row = dict(no=5, name='Editable', company=1, personality=p)
        k = dict(no=5, name='Editable', company=1, personality=p, stats={})
        view = ED.appearance(k, row)['play']
        self.assertEqual(set(view['skill']), set(PL.DOMAINS))
        self.assertEqual(set(view['likes']), set(PL.ACTIVITIES))
        self.assertNotIn('play', p)                              # viewing does not freeze the profile into the roster
        ED.apply(None, row, {'likes': {'pvp': 2.4}, 'talent': {'economy': 0.9}, 'spend': 'saver'})
        self.assertEqual((p['play']['likes']['pvp'], p['play']['talent']['economy'], p['play']['spend']), (2.4, 0.9, 'saver'))
        self.assertIn('saver', p['play']['summary'])
        ED.apply(k, row, {'skill': {'pvp': 0.66}, 'motivation': 0.3})
        self.assertEqual((k['play']['skill']['pvp'], k['play']['motivation']), (0.66, 0.3))
        with self.assertRaises(ED.EditError):
            ED.apply(None, row, {'spend': 'whatever'})
        with self.assertRaises(ED.EditError):
            ED.apply(None, row, {'likes': {'dancing': 1.0}})


class Motivation(unittest.TestCase):
    def test_events_and_break(self):
        b = bot('Moody')
        st = PL.state(b)
        m0 = st['motivation']
        b.event('level', T0, level=2)
        self.assertGreater(st['motivation'], m0)
        for _ in range(40):
            b.event('death', T0, killer='Ganker')
        self.assertLess(st['motivation'], 0.1)
        b.r.random = lambda: 0.0
        PL.on_logout(b, T0)
        self.assertGreater(st['brk'], T0 + 86400 * 0.9)
        self.assertEqual(PL.online_factor(b, T0 + 3600), 0.0)
        self.assertGreater(PL.online_factor(b, st['brk'] + 1), 0.0)

    def test_wallet_topup(self):
        b = bot('Whale')
        pl = PL.profile(b)
        pl.update(wallet='whale', wallet_week=70000)
        PL.state(b)['paid'] = T0
        u0 = b.k['uridium']
        PL.on_login(b, T0 + 3 * 86400)
        self.assertAlmostEqual(b.k['uridium'] - u0, 30000, delta=10)
        PL.on_login(b, T0 + 3 * 86400 + 600)                    # just paid: nothing more
        self.assertAlmostEqual(b.k['uridium'] - u0, 30000, delta=10)


class Hooks(unittest.TestCase):
    def test_goal_factor_follows_likes_and_theme(self):
        b = bot('Fan')
        pl, st = PL.profile(b), PL.state(b)
        pl['likes'].update(pvp=2.0, quest=0.5)
        self.assertGreater(PL.goal_factor(b, 'pvp'), 1.5)
        self.assertLess(PL.goal_factor(b, 'quest'), 0.7)
        st['theme'] = 'quest'
        self.assertGreater(PL.goal_factor(b, 'quest'), 0.5 ** 0.8 * 1.4)
        self.assertEqual(PL.goal_factor(b, 'shopping'), 1.0)

    def test_spend_style_shapes_shopping(self):
        b = bot('Saver', frugality=0.5)
        PL.profile(b)['spend'] = 'saver'
        PL.profile(b)['quirks'] = []
        saver = PL.thrift(b), PL.shop_horizon(b)[0], PL.impulse_chance(b)
        PL.profile(b)['spend'] = 'impulsive'
        imp = PL.thrift(b), PL.shop_horizon(b)[0], PL.impulse_chance(b)
        self.assertGreater(saver[0], imp[0])
        self.assertGreater(saver[1], imp[1])
        self.assertLess(saver[2], imp[2])

    def test_manager_runs_and_bots_differ(self):
        pack = dict(name='t', mode='normal', settings=dict(catchup_hours=0, signup_sec=0), roster=PS.generate_roster(4, 30))
        y = MGR.Manager(pack, None, log=lambda *a: None, now=T0)
        now = T0
        for _ in range(int(3 * 3600 / 5)):
            now += 5
            y.tick(now)
        played = [b for b in y.bots if b.k['stats'].get('duration_sec', 0) > 1800]
        self.assertGreater(len(played), 8)
        for b in played:
            st = PL.state(b)
            self.assertTrue(any(st['xp'][d] > 0 for d in PL.DOMAINS))
            self.assertTrue(all(0 <= v <= 1 for v in st['skill'].values()))
        eff = sorted(PL.combat_efficiency(b) for b in played)
        self.assertGreater(eff[-1] / eff[0], 1.4)


class BotGroups(unittest.TestCase):
    def test_bots_group_among_themselves(self):
        import types, time as _time
        import game
        import clan as KL
        import community as TP
        import group as GR
        from player_profile import Profile
        from bot import society
        clock = [T0]

        class VT:
            def __getattr__(self, k):
                return getattr(_time, k)

            @staticmethod
            def time():
                return clock[0]
        saved = {m: m.time for m in (society, GR)}
        for m in saved:
            m.time = VT()
        try:
            p = Profile(path=os.path.join(tempfile.mkdtemp(), 'p.json'))
            p.d['pilot'].update(factionId=2, userName='Watcher')

            class Ses:
                world = social = shop = None
                profile = p

                def send(self, *a, **k):
                    pass
            game.PROFILE, game.CURRENT, KL.FILE = p, Ses(), None
            roster = PS.generate_roster(9, 24, company_distribution=(0, 1, 0))
            for x in roster:
                x['personality']['traits']['sociability'] = 0.95
            y = MGR.Manager(dict(name='g', mode='normal', settings=dict(catchup_hours=0, signup_sec=0, online_ratio=3.0), roster=roster),
                            None, log=lambda *a: None, now=T0)
            society.register(y, None)
            y.society = True
            for b in y.bots:
                PL.profile(b)['likes']['social'] = 2.5
                if not b.online:
                    y.entry(b, T0, silent=True)
                b.session_end = T0 + 1e7
            for a in y.bots:
                for b in y.bots:
                    if a is not b:
                        a.memory.event(b.name, 'hunted_together', T0)
                        a.memory.event(b.name, 'hunted_together', T0)
            now = T0
            joined = 0
            for i in range(int(2 * 3600 / 5)):
                now += 5
                clock[0] = now
                if i % 12 == 0:
                    society._PEOPLE['t'] = 0
                y.tick(now)
            joined = sum(1 for b in y.bots for e in b.events if e['type'] == 'joined_group') + \
                sum(b.k['stats'].get('x', 0) for b in y.bots)
            groups = {id(GR.group_of(b.uid)) for b in y.bots if GR.group_of(b.uid) is not None}
            self.assertTrue(joined > 0 or groups, 'no bot-only group formed')
            y.exit(y.bots[0], now)
            self.assertIsNone(GR.group_of(y.bots[0].uid))
        finally:
            for m, t in saved.items():
                m.time = t
            GR.GROUPS.clear() if hasattr(GR, 'GROUPS') else None


if __name__ == '__main__':
    unittest.main()
