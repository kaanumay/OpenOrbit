"""The repair robot keeps working, and stays visible, while the pilot flies: only combat or full HP ends it."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp(prefix='oo_repair_'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import world as world_module
from player_profile import Profile

HOME = (10000, 6000)
RADIUS = 1800


class RepairRobotFlight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        p.d['position'].update(mapId=6, x=HOME[0], y=HOME[1])
        p.config()['extra'] = [p.new_item('equipment_extra_repbot_rep-1')]
        p.sync_equipment()
        self.ship = p.d['ship']
        self.ship.update(hitMax=100000, hitPoints=50000, speed=300)
        self.sent = []
        self.w = w = world_module.World(p, self.sent.extend, lambda text: None, 6)
        w.npcs.clear()
        w.gates = []
        w.station = dict(posX=HOME[0], posY=HOME[1], peaceRadius=RADIUS, type=p.d['pilot']['factionId'])
        w.hero = world_module.Mover(*HOME)
        w.last_combat = 0.0
        w.check_gates(time.time())
        w.start_repair()
        self.assertTrue(w.repairing)
        self.sent.clear()

    def beacons(self):
        return [f for name, f in self.sent if name == 'BeaconCommand']

    def fly_out(self):
        """A real MoveRequest out of the station; every step of the flight as the world loop runs it."""
        w, now = self.w, time.time()
        w.on_move(dict(positionX=HOME[0], positionY=HOME[1], targetX=HOME[0] + RADIUS + 1500, targetY=HOME[1]))
        for i in range(1, 16):
            w.check_gates(now + i)
            w.repair_tick(now + i)
        self.assertFalse(w.station_inside)          # the flight crossed the zone's edge

    def test_robot_stays_visible_when_flying_out_of_the_station(self):
        self.fly_out()
        beacons = self.beacons()
        self.assertTrue(beacons)
        # the client removes the robots at any BeaconCommand with repairRobotActive false
        self.assertEqual([b['repairRobotActive'] for b in beacons], [True] * len(beacons))

    def test_repair_continues_during_the_flight(self):
        before = self.ship['hitPoints']
        self.fly_out()
        self.assertTrue(self.w.repairing)
        self.assertGreater(self.ship['hitPoints'], before)

    def test_combat_still_ends_the_repair(self):
        self.w.last_combat = time.time()
        self.w.repair_tick(time.time())
        self.assertFalse(self.w.repairing)
        self.assertIs(self.beacons()[-1]['repairRobotActive'], False)

    def test_full_hp_still_ends_the_repair(self):
        self.ship['hitPoints'] = self.ship['hitMax'] - 1
        self.w.repair_tick(time.time() + 2)
        self.assertFalse(self.w.repairing)
        self.assertIs(self.beacons()[-1]['repairRobotActive'], False)

    def test_zone_change_without_repair_shows_no_robot(self):
        self.w.stop_repair()
        self.sent.clear()
        self.fly_out()
        self.assertFalse(any(b['repairRobotActive'] for b in self.beacons()))


if __name__ == '__main__':
    unittest.main()
