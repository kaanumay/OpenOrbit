"""Audit 2026-11-22, S11 (Auto Mode, server/pilot): the settings file's temporary name per writer, the rocket range per rocket
(npc.json combat.rocket_ranges), the way out of overlapping zones, a sale quest that sells only its ore, the mines of a "lay mines"
quest bought within the resupply budget."""
import json
import os
import sys
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import threading
import time
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import paths as PTH                       # noqa: E402
import world as world_module              # noqa: E402
import combat_items as CIT                # noqa: E402
from player_profile import Profile        # noqa: E402
from pilot import config as C, walls as WALLS     # noqa: E402
from pilot.system import Pilot            # noqa: E402
from pilot.tasks import quests as TQ      # noqa: E402


class Settings(unittest.TestCase):
    def test_every_writer_has_its_own_temporary_file(self):
        """The panel process and the game process (and two threads of one) both write pilot.json: one shared pilot.json.tmp let two
        writers truncate and interleave the same file."""
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'pilot.json')
        seen, gate = [], threading.Barrier(2)
        real = os.replace

        def replace(src, dst):
            seen.append(src)
            gate.wait(5)                    # both writers hold their temporary file at the same time
            return real(src, dst)
        with unittest.mock.patch.object(C.os, 'replace', replace):
            ts = [threading.Thread(target=C.write_json, args=(path, {'n': i})) for i in range(2)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(10)
        self.assertEqual(len(set(seen)), 2)
        self.assertIn(json.loads(Path(path).read_text(encoding='utf8'))['n'], (0, 1))


class Walls(unittest.TestCase):
    def test_way_out_of_two_overlapping_zones_ends(self):
        """Out of zone A lands in zone B, out of B lands back in A: route() recursed until RecursionError (every step, no move)."""
        zones = ((5000, 5000, 300), (5650, 5000, 300))
        pts = WALLS.route(1, 21000, 13100, 5100, 5000, 9000, 5000, zones)
        self.assertEqual(pts[-1], (9000, 5000))


class LiveWorld(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / 'slot').mkdir()
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            entry = json.load(stream)
        self.p = Profile(entry.get('seed'), path=str(self.dir / 'slot' / 'profile.json'))
        self.p.d['position'].update(mapId=1, x=10000, y=6000)
        self.w = world_module.World(self.p, lambda m: None, lambda s: None, 1, None)
        self.w.npcs.clear()
        self.w.boxes.clear()
        self.logs = []
        self._logs, PTH.LOGS = PTH.LOGS, str(self.dir / 'logs')
        self.addCleanup(lambda: setattr(PTH, 'LOGS', self._logs))
        self.pilot = Pilot(SimpleNamespace(profile=self.p, send=lambda *a: None), log=self.logs.append)
        self.pilot.attach(self.w)

    def enable(self, **kw):
        c = C.load(self.pilot.cfg_path)
        c.update(enabled=True, **kw)
        C.save(self.pilot.cfg_path, c)
        self.pilot.tick(time.time())

    def shop(self):
        import shop as SH
        s = self.pilot.session.shop = SH.Shop(self.p, {}, log=lambda *a: None)
        return s

    def test_rocket_only_within_the_selected_rockets_range(self):
        """npc.json combat.rocket_ranges (the client's table, the recordings): R-310 reaches 450, not the old 900 nor the default 525."""
        self.p.d['ammunition']['ammunition_rocket_r-310'] = 50
        self.p.d['selected']['rocket'] = 'ammunition_rocket_r-310'
        n = self.w.spawn_npc_at('84', 10500, 6000)
        self.assertEqual(CIT.rocket_range('ammunition_rocket_r-310'), 450)
        self.assertFalse(self.pilot.act.fire_rocket(n.id, 500, time.time()))
        self.assertEqual(self.p.ammo('ammunition_rocket_r-310'), 50)

    def test_pet_repair_waits_for_the_uridium(self):
        """pet.repair without the uridium only sends "not enough uridium" again: Auto Mode asked every 10 s, forever."""
        calls = []
        self.w.pet = SimpleNamespace(owned=True, d={'destroyed': True}, repair_cost=lambda: 500, repair=lambda: calls.append(1))
        self.p.d['pilot']['uridium'] = 100
        self.assertIsNone(self.pilot.act.pet_repair())
        self.assertEqual(calls, [])

    def test_sale_quest_sells_only_its_ore(self):
        """A "sell Prometium" quest sold every ore of the cargo (Seprom, Promerium ...) though only Prometium counts."""
        self.shop()
        self.p.add_ores({0: 30, 7: 20})
        self.w.at_trade = lambda: True
        self.w.home_station = lambda: {'posX': 10000, 'posY': 6000, 'peaceRadius': 1000}
        self.w.at_station = lambda: True
        s = dict(map=1, hero=(10000, 6000))
        TQ.sell(self.pilot, s, dict(ore=0, need=30, qid=1, cid=1), time.time())
        self.assertEqual(self.p.ore_count(0), 0)
        self.assertEqual(self.p.ore_count(7), 20)

    def test_mines_of_a_quest_are_bought_within_the_budget(self):
        """The "lay mines" quest bought 10 mines with no regard to the resupply budget and without counting them."""
        mine, act = 'ammunition_mine_acm-01', self.pilot.act
        cur, unit = 'uridium', 100
        act.buy_price = lambda loot: (cur, unit)

        def buy(loot, n):
            self.p.d['ammunition'][loot] = self.p.ammo(loot) + n
            return True
        act.buy = buy
        self.p.d['pilot'].update(credits=10 ** 9, uridium=10 ** 9)
        for m in CIT.MINES:
            self.p.d['ammunition'].pop(m, None)
        self.enable(supply=dict(rules=[], max_credits=0, max_uridium=0))
        self.pilot.start(time.time())
        g = dict(maps=None, qid=1, cid=1)
        s = dict(map=1, hero=(10000, 6000), bounds=(21000, 13100))
        TQ.mine(self.pilot, s, g, time.time())
        self.assertEqual(self.p.ammo(mine), 0)                       # no budget: nothing bought
        self.assertIn((1, 1), self.pilot.quest_skip)
        self.enable(supply=dict(rules=[], max_credits=10 ** 9, max_uridium=10 ** 9))
        TQ.mine(self.pilot, s, g, time.time())
        self.assertGreater(self.pilot.stats['spent_' + cur], 0)       # within the budget: bought and counted
        self.assertEqual(self.pilot.stats['spent_' + cur], int(round(unit * TQ.MINE_BUY)))


if __name__ == '__main__':
    unittest.main()
