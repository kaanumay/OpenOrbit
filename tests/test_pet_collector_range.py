"""P.E.T. Auto-Resource Collector and the Radar Protocol (player report 2026-12-19: "appears to have no effect"). The bonus is small on a
level 1 gear (+3% of 700 = 21 units), so the reach is measured here for every protocol level, with one and with three protocols."""
import sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import pet
import world
from player_profile import Profile

GEAR, RADAR = 'equipment_petgear_g-ar1', 'equipment_aiprotocol_ai-r1'


class CollectorRange(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.p.d['pet'] = pet.new_pet(self.p)
        self.w = world.World(self.p, lambda msgs: None, lambda text: None, 1)
        self.w.hero = world.Mover(8000, 6000)
        self.pet = pet.Pet(self.p, lambda text: None)
        self.w.pet = self.pet
        self.pet.attach(self.w)
        self.pet.launch()

    def equip(self, gear_level, radars, radar_level):
        ids = [self.p.new_item(GEAR)] + [self.p.new_item(RADAR) for _ in range(radars)]
        for i, lv in zip(ids, [gear_level] + [radar_level] * radars):
            self.p.d.setdefault('item_level', {})[str(i)] = lv
        self.pet.config().update(gears=ids[:1], protocols=ids[1:])

    def collects(self, distance):
        self.w.boxes.clear()
        self.w.ores.clear()
        self.w.ores[1] = dict(tip=1, x=8000 + distance, y=6000)
        self.pet.task = None
        return self.pet.collect_step(time.time(), pet.AUTO_RESOURCE)

    def test_radar_extends_the_reach_at_every_level(self):
        for gear_level, base in ((1, 700), (2, 1500), (3, 3000)):
            for radars in (0, 1, 3):
                for radar_level, bonus in ((1, .03), (2, .06), (3, .12), (4, .15)):
                    with self.subTest(gear=gear_level, radars=radars, level=radar_level):
                        self.equip(gear_level, radars, radar_level)
                        reach = base * (1 + radars * bonus)
                        self.assertTrue(self.collects(reach - 2))
                        self.assertFalse(self.collects(reach + 2))


if __name__ == '__main__':
    unittest.main()
