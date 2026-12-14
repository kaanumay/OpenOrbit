"""Dev wave 2026-11-23, agent BA: behavior lab diagnostics for low-level map crowding (item 27) and loadout variety (item 28)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'tools' / 'behavior_lab'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import event_calendar as CAL_
CAL_.configure(['x', '--event=none'])
import local_only              # noqa: E402
if not local_only.missing('tools/behavior_lab/judge.py'):
    import judge as J          # noqa: E402
from bot import personality as PS
from bot import playstyle as PL
from bot import brain as B
from bot import catalog as K
from bot.state import Bot
from bot.goals import quest as QG

T0 = 1_800_000_000.0


def bot(level=6, company=1, game_map=1, name='Tester'):
    p = PS.generate_personality(__import__('random').Random(name), archetype='hunter')
    b = Bot(dict(no=1, name=name, company=company, personality=p))
    b.hour = lambda: T0
    b.k['level'], b.k['map'] = level, game_map
    b.k['gear'] = dict(ship='ship_piranha', laser={'equipment_weapon_laser_sll-01': 6}, shield={'equipment_generator_shield_sg3n-a02': 6},
                       speed={'equipment_generator_speed_g3n-3310': 2}, drone={}, ammunition=K.AMMO[0])
    b.loadout_changed()
    return b


class Y:
    """The few manager fields the goals read."""
    def __init__(self, on_map=None):
        self.on_map, self.now, self.mode = on_map or {}, T0, 'normal'

    def speed(self, b):
        return 1.0

    def map_changed(self, b, old):
        pass

    def npc_killed(self, b, tip, n=1):
        pass

    def setting(self, name, default=None):
        return default

    def bot_died(self, b, killer):
        pass


@local_only.needs('tools/behavior_lab/judge.py', why='needs the local behavior lab')
class LowLevelMaps(unittest.TestCase):
    def test_own_x1_pays_less_at_a_higher_level(self):
        """npc.json x1_reward: the kill reward on one's own X-1 drops from level 7 (0.4 at 11); the map choice ignored it."""
        def utility(level, m):
            b = bot(level)
            return next(u for u, x, _ in B.map_candidates(b, b.value()) if x == m)
        self.assertAlmostEqual(utility(11, 1) / utility(6, 1), 0.4, places=3)
        self.assertAlmostEqual(utility(11, 2), utility(6, 2), places=6)

    def test_quest_map_spreads_by_crowd(self):
        """A quest that accepts 1-3 and 1-4 sent every quester of the company to the nearest one (1-3)."""
        b = bot(7)
        types = ['73']                                         # Mordon: as many on 1-3 as on 1-4
        self.assertEqual(QG.pick_map(b, [3, 4], types, Y()), 3)
        self.assertEqual(QG.pick_map(b, [3, 4], types, Y({3: set(range(5))})), 4)
        self.assertEqual(QG.pick_map(b, [3, 4], [], Y({3: set(range(5))})), 3)       # a visit: the nearest, crowd or not


@local_only.needs('tools/behavior_lab/judge.py', why='needs the local behavior lab')
class Loadout(unittest.TestCase):
    def test_lf3_flat_alien_extra_counts(self):
        """items.json: LF-3 does 175 + 15 flat against aliens (lasers.flat_extra, after the ammo); the bots weighed it at 175."""
        g = lambda l: dict(ship='ship_phoenix', laser={l: 1}, shield={}, speed={}, drone={}, ammunition=K.AMMO[0])
        lf3, sll2 = K.values(g('equipment_weapon_laser_lf-3')), K.values(g('equipment_weapon_laser_sll-02'))
        self.assertAlmostEqual(lf3['dps'] / sll2['dps'], 190 / 165.0, places=6)
        x2 = dict(g('equipment_weapon_laser_lf-3'), ammunition=K.AMMO[1])
        self.assertAlmostEqual(K.values(x2)['dps'] / lf3['dps'], (175 * 2 + 15) / 190.0, places=6)


def snap(t, lv, m, lz=None, gs=None, on=1, goal='grinding'):
    return dict(t=t, on=on, lv=lv, map=m, goal=goal, route=0, dead=0, lz=lz, gs=gs)


@local_only.needs('tools/behavior_lab/judge.py', why='needs the local behavior lab')
class Diagnostics(unittest.TestCase):
    def trace(self):
        gear = dict(ship='ship_phoenix', laser={}, shield={'x': 1}, speed={'y': 1}, drone={})
        bots = {1: dict(company=1, gear=gear), 2: dict(company=1, gear=gear), 3: dict(company=2, gear=gear)}
        snaps = {1: [snap(600 * i, 1, 1, {'lf-1': 2}, [2, 0, 2, 0.8]) for i in range(40)],
                 2: [snap(600 * i, 1, 2 if i % 4 else 1, {'lf-1': 1, 'mp-1': 1}, [1, 1, 2, 0.5]) for i in range(40)],
                 3: [snap(600 * i, 3, 5 + i % 2) for i in range(40)]}
        return dict(bots=bots, snaps=snaps, events=[[1200, 1, 'death', {}]], meta={})

    def test_map_spread_against_the_level_gates(self):
        d = J.diagnostics(self.trace())
        m = d['maps']['1/1-1']
        self.assertEqual(m['n'], 80)
        self.assertEqual(m['allowed'], 2.0)                    # level 1 of company 1: 1-1 and 1-2 only (map_links)
        self.assertAlmostEqual(m['top1'], 0.625)               # 40 + 10 snapshots on 1-1
        self.assertEqual(m['top2'], 1.0)
        self.assertEqual(d['gate_violations'], 0)
        self.assertIn('2/2-4', d['maps'])
        self.assertEqual(d['maps']['2/2-4']['allowed'], 4.0)
        self.assertGreater(d['deaths_per_h']['1-1'], 0)

    def test_expected_ep_includes_the_x1_cut(self):
        """The skill checks compare realized EP with the snapshot's expected EP: on one's own X-1 from level 7 that must include the cut."""
        self.assertEqual(J._x1(dict(map=1, lv=11), 1), 0.4)
        self.assertEqual(J._x1(dict(map=1, lv=6), 1), 1.0)
        self.assertEqual(J._x1(dict(map=5, lv=11), 1), 1.0)           # another company's X-1
        self.assertEqual(J._x1(dict(map=3, lv=11), 1), 1.0)

    def test_laser_and_generator_mix(self):
        d = J.diagnostics(self.trace())
        la = d['lasers']['1-4']
        self.assertEqual(la['n'], 14)                         # every 6th snapshot of the two bots with 2 fitted lasers
        self.assertAlmostEqual(la['all_same'], 0.5)
        self.assertAlmostEqual(la['kinds'], 1.5)
        g = d['generators']
        self.assertEqual(g['n'], 2)
        self.assertEqual(g['shield_only'], 0.5)


if __name__ == '__main__':
    unittest.main()
