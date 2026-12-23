"""AROL-X and RL-LB1 fire on their own cooldowns during a laser attack, not together with the laser salvo."""
import sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import combat_items as CIT
import world
from player_profile import Profile

ROCKET, ECO = 'ammunition_rocket_r-310', 'ammunition_rocketlauncher_eco-10'


class AutoWeaponsCooldown(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.p.d['equipment']['laser'] = ['equipment_weapon_laser_lf-3']
        self.p.d['drone_equipment'] = []
        self.p.d['selected'].update(laser='ammunition_laser_lcb-10', rocket=ROCKET, launcher=ECO)
        self.p.d['ammunition'].update({'ammunition_laser_lcb-10': 100, ROCKET: 10, ECO: 0})
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda *_: None, 1)
        self.w.hero = world.Mover(1000, 1000)
        self.a, self.b = world.NPC(91001, '46', 1100, 1000), world.NPC(91002, '46', 1200, 1000)
        self.w.npcs = {n.id: n for n in (self.a, self.b)}
        self.cpus = {'equipment_extra_cpu_arol-x'}
        for patcher in (patch.object(world.random, 'random', return_value=1),      # every shot misses: no damage side effects
                        patch.object(CIT, 'toggled', side_effect=lambda p, item: item in self.cpus),
                        patch.object(CIT, 'capacity', return_value=5)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.now = time.time()
        self.attack(self.a)

    def attack(self, n):
        """The attack runs, a salvo has just gone out: the laser is cooling down."""
        self.w.target, self.w.attacking = n.id, True
        self.w.next_laser = self.now + 60

    def rockets(self):
        prefix = '0|v|%d|' % self.w.hid
        return [m for m in self.sent if m[0] == 'LegacyModule' and str(m[1].get('message', '')).startswith(prefix)]

    def lasers(self):
        return [m for m in self.sent if m[0] == 'AttackLaserRunCommand' and m[1]['attackerId'] == self.w.hid]

    def test_rocket_fires_during_the_laser_cooldown(self):
        self.w.step(self.now)
        self.assertEqual((len(self.rockets()), len(self.lasers())), (1, 0))
        self.assertEqual(self.p.ammo(ROCKET), 9)

    def test_new_target_after_a_switch_gets_the_ready_rocket(self):
        self.w.step(self.now)
        self.w.rocket_ready = 0
        self.w.select({'targetId': self.b.id})
        self.attack(self.b)
        self.w.step(self.now + 0.1)
        self.assertEqual(len(self.rockets()), 2)
        self.assertIn('|%d|' % self.b.id, self.rockets()[1][1]['message'])

    def test_rocket_keeps_its_own_cooldown(self):
        self.w.step(self.now)
        ready = self.w.rocket_ready
        self.w.step(ready - 0.5)
        self.assertEqual(self.p.ammo(ROCKET), 9)

    def test_launcher_fires_during_the_laser_cooldown(self):
        self.cpus = {'equipment_extra_cpu_rllb-x'}
        self.p.d['launcher_loaded'] = [ECO, 5]
        self.w.step(self.now)
        self.assertEqual(len([m for m in self.sent if m[0] == 'HellstormAttackCommand']), 1)
        self.assertEqual(self.lasers(), [])

    def markers(self):
        return [m for m in self.sent if m[0] == 'AttackRangeExceededCommand']

    def test_out_of_laser_range_does_nothing(self):
        self.a.mover = world.Mover(1000 + self.w.laser_range() + 50, 1000)
        self.w.step(self.now)
        self.assertEqual((self.p.ammo(ROCKET), self.markers()), (10, []))

    def test_out_of_rocket_range_marker_is_limited_and_does_not_delay_the_shot(self):
        self.a.mover = world.Mover(1000 + CIT.rocket_range(ROCKET) + 50, 1000)
        for i in range(5):
            self.w.items.auto_weapons_tick(self.now + i * 0.1)
        self.assertEqual((self.p.ammo(ROCKET), len(self.markers())), (10, 1))
        self.a.mover = world.Mover(1100, 1000)
        self.w.items.auto_weapons_tick(self.now + 0.5)
        self.assertEqual(self.p.ammo(ROCKET), 9)

    def test_no_shot_without_attack(self):
        self.w.attacking = False
        self.w.step(self.now)
        self.assertEqual(self.p.ammo(ROCKET), 10)

    def test_empty_rocket_warning_is_not_repeated_every_step(self):
        for r in world.ITEMS['rockets']:
            self.p.d['ammunition'][r] = 0
        with patch.object(self.w, 'ammo_out', return_value=(None, [])) as out:
            for i in range(10):                      # 0.9 s of loop steps
                self.w.step(self.now + i * 0.1)
            self.assertEqual(out.call_count, 1)
            self.w.step(self.now + CIT.AUTO_NOTICE_SEC + 0.01)
            self.assertEqual(out.call_count, 2)


if __name__ == '__main__':
    unittest.main()
