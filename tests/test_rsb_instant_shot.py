"""RSB-75/RCB-140 fire as soon as they are selected during an attack, without breaking the normal fire rate."""
import sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import world
from player_profile import Profile

RSB, RCB, OLD = 'ammunition_laser_rsb-75', 'ammunition_laser_rcb-140', 'ammunition_laser_lcb-10'


class InstantSlowAmmoShot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.p.d['equipment']['laser'] = ['equipment_weapon_laser_lf-3']
        self.p.d['drone_equipment'] = []
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda *_: None, 1)
        self.w.hero = world.Mover(1000, 1000)
        self.npc = world.NPC(91001, '46', 1100, 1000)
        self.w.npcs[self.npc.id] = self.npc
        for ammo in (OLD, RSB, RCB):
            self.p.d['ammunition'][ammo] = 100
        self.p.d['selected']['laser'] = OLD
        self.w.target = self.npc.id
        miss = patch.object(world.random, 'random', return_value=1)    # every shot misses: no damage side effects
        miss.start()
        self.addCleanup(miss.stop)

    def shots(self):
        return [m for m in self.sent if m[0] == 'AttackLaserRunCommand' and m[1]['attackerId'] == self.w.hid]   # the NPC fires back too

    def select(self, ammo, act=1):
        self.w.menu_action(dict(menuItemId=ammo, actionType=act, sourceType=1))

    def attack_after_normal_shot(self):
        """Attacking, a normal salvo has just gone out: the next tick is almost a full interval away."""
        self.w.attacking = True
        self.w.next_laser = time.time() + world.COMBAT['laser_interval_sec'] - 0.05

    def test_selection_during_attack_fires_at_once(self):
        for act in (1, 0):                      # quickslot press and item-bar click
            for ammo in (RSB, RCB):
                with self.subTest(ammo=ammo, act=act):
                    self.p.d['selected']['laser'] = OLD
                    self.w.ammo_ready.clear()
                    self.attack_after_normal_shot()
                    self.sent.clear()
                    before = self.p.ammo(ammo)
                    t = time.time()
                    self.select(ammo, act)
                    self.assertEqual(len(self.shots()), 1)
                    self.assertEqual(self.p.ammo(ammo), before - 1)
                    self.assertEqual(self.p.d['selected']['laser'], ammo)      # stays selected (original game)
                    timers = [m for m in self.sent if m[0] == 'MenuItemCooldownGroupTimerCommand']
                    self.assertEqual(timers[0][1]['cooldownType']['typeValue'], 10)
                    # the next normal salvo waits a full interval from the instant shot
                    self.assertGreaterEqual(self.w.next_laser, t + world.COMBAT['laser_interval_sec'] - 0.01)

    def test_no_extra_shot_before_next_interval(self):
        self.attack_after_normal_shot()
        self.select(RSB)
        self.sent.clear()
        ammo, next_laser = self.p.ammo(RSB), self.w.next_laser
        now = time.time()
        self.w.step(now + 0.5)                   # half an interval later: no salvo
        # only the RSB-75 visual volleys (rapid_volleys: same target, no ammo, no hit roll) go out
        self.assertEqual((self.p.ammo(RSB), self.w.next_laser), (ammo, next_laser))
        self.assertFalse([m for m in self.sent if m[0] in ('AttackHitCommand', 'AttackMissedCommand')
                          and self.npc.id in (m[1].get('targetUserId'), m[1].get('victimId'))])   # the NPC fires back too
        self.sent.clear()
        self.select(RSB)                         # RSB is cooling down: selecting it again does not fire
        self.assertEqual(self.shots(), [])
        self.assertEqual(self.p.ammo(RSB), ammo)

    def test_cooling_ammo_waits_for_the_tick(self):
        self.attack_after_normal_shot()
        self.w.ammo_ready[RSB] = time.time() + 2
        self.sent.clear()
        self.select(RSB)
        self.assertEqual(self.shots(), [])
        self.assertEqual(self.p.d['selected']['laser'], RSB)
        self.assertEqual(self.p.ammo(RSB), 100)

    def test_no_shot_without_attack(self):
        with patch.object(self.w, 'quickslot_on', return_value=False):
            self.select(RSB)
        self.assertEqual(self.shots(), [])
        self.assertFalse(self.w.attacking)
        self.assertEqual(self.p.d['selected']['laser'], RSB)

    def test_quickslot_press_starts_attack_and_fires(self):
        with patch.object(self.w, 'quickslot_on', return_value=True):
            self.select(RSB)
        self.assertTrue(self.w.attacking)
        self.assertEqual(len(self.shots()), 1)
        self.assertEqual(self.p.d['selected']['laser'], RSB)


if __name__ == '__main__':
    unittest.main()
