"""Singularity Drive against another player on a shared map with Aegis Resonators, and Stagnation's slow (official FAQ, board-en 130532)."""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import particle as PC
import player_combat as PVP
import resonator as RS
from player_profile import Profile
from world import Mover, World

GSP = 'ammunition_spool_gsp-30'


class DrivePvp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = time.time()
        self.a, self.b, self.c = (self.pilot(i, faction) for i, faction in ((1, 1), (2, 2), (3, 1)))
        shared = SimpleNamespace(members=[self.a, self.b, self.c], mirror=lambda w, m: None)
        for w in shared.members:
            w.shared, w.running = shared, True
            w.players = {o.hid: None for o in shared.members if o is not w}
        hit = patch.dict(PC.DR, hit=1.0)                       # no misses
        hit.start()
        self.addCleanup(hit.stop)
        self.a.p.new_item('equipment_weapon_drive_igd-p')
        drive = next(int(i) for i, l in self.a.p.d['items'].items() if l == 'equipment_weapon_drive_igd-p')
        self.a.p.config()['drive'] = [drive]
        PC.ensure(self.a.p, drive)['attribute'] = []
        self.a.p.ammo = lambda item: 1000
        self.a.p.use_ammo = lambda item, n: 1000
        self.a.target = self.b.hid
        self.hits = []
        self.hit = PVP._hit
        self.addCleanup(setattr, PVP, '_hit', self.hit)
        PVP._hit = lambda w, o, now, dmg, shield=0, atype=1: self.hits.append((o.hid, dmg, atype))

    def pilot(self, i, faction):
        p = Profile(path=str(Path(self.tmp.name) / ('p%d.json' % i)))
        p.d['pilot'].update(factionId=faction, userId=1000 + i, clanId=0)
        w = World(p, lambda msgs: None, lambda *a: None, '16')
        w.hero = Mover(5000 + 10 * i, 5000)
        w.in_peace = w.in_pvp_peace = lambda *a: False
        w.invuln_until, w.invulnerable = 0, False
        return w

    def fit(self, w, kind, level='ul', effect=0, tier=0):
        iid = w.p.new_item('equipment_xenoresonator_%s-%s-resonator' % (level, kind))
        RS.ensure(w.p, iid).update(effect=effect, tier=tier, ship=0, ship_bp=0)
        w.p.config()[RS.SLOT_SET] = [iid]

    def fire(self):
        self.assertTrue(self.a.particle.fire_drive(self.b, self.now, GSP))
        return self.a.particle.zones[-1]

    def run_field(self, step=0.1, seconds=8.0):
        t = 0.0
        while t < seconds:
            t = round(t + step, 3)
            self.a.particle.tick(self.now + t)

    def test_field_hits_the_enemy_but_not_a_company_bystander(self):
        self.fire()
        self.run_field()
        self.assertEqual({h[0] for h in self.hits}, {self.b.hid})
        self.assertEqual([h[1:] for h in self.hits], [(150, PC.DRIVE_ATTACK)] * 8)      # IgniDrive Prime 150, once per second for 8 s

    def test_the_enemy_loses_hull_and_shield(self):
        PVP._hit = self.hit
        ship, sent = self.b.p.d['ship'], []
        self.b.send = sent.extend
        self.b.p.set_hull(hp=ship['hitMax'], shield=0)
        self.fit(self.b, 'aegis')
        before = ship['hitPoints']
        self.fire()
        self.assertEqual(before - ship['hitPoints'], int(150 * 0.86))
        hit = next(f for n, f in sent if n == 'AttackHitCommand')
        self.assertEqual((hit['attackerId'], hit['victimId'], hit['damage']), (self.a.hid, self.b.hid, 129))
        self.assertEqual((self.a.last_pvp, self.b.last_pvp), (self.now, self.now))

    def test_menu_and_ags_x_fire_at_a_player(self):
        with patch.object(self.a.particle, 'fire_drive') as fire:
            self.a.particle.menu(GSP, 1, self.now)
            fire.assert_called_once_with(self.b, self.now, GSP)
        import combat_items as CIT
        with patch.object(self.a.particle, 'fire_drive') as fire, patch.object(PVP, 'laser'), \
                patch.object(CIT, 'toggled', lambda p, cpu: cpu == PC.CPU_DRIVE):
            self.a.attacking = True
            self.a.hero_laser(self.now)
            self.assertIs(fire.call_args[0][0], self.b)
            self.a.attacking = False

    def test_protected_target_costs_no_ammo(self):
        self.b.in_pvp_peace = lambda *a: True
        used = []
        self.a.p.use_ammo = lambda *a: used.append(a)
        self.assertFalse(self.a.particle.fire_drive(self.b, self.now, GSP))
        self.assertEqual((used, self.a.particle.zones), ([], []))

    def test_pvp_sub_attributes(self):
        drive = self.a.p.config()['drive'][0]
        PC.ensure(self.a.p, drive)['attribute'] = [['drive_damage_npc', 50], ['drive_damage_pvp', 4], ['drive_damage_factions', 6]]
        zone = self.fire()
        self.assertAlmostEqual(zone['damage'], 225)
        self.assertEqual(self.hits[0][1], 165)                                             # 150 x (1 + 4% + 6%), the NPC bonus is not used

    def test_aegis_level_reduces_the_damage(self):
        self.fit(self.b, 'aegis')
        self.fire()
        self.assertEqual(self.hits[0][1], int(150 * 0.86))                                 # UL: -14%

    def test_aegis_attributes(self):
        taken = lambda effect, tier, **kw: round(100 * (1 - RS.damage_taken(
            {'defense': 14.0, RS.EFFECTS['aegis'][effect]['name']: RS.effect_value(RS.EFFECTS['aegis'][effect], tier)}, **kw)), 6)
        self.assertEqual(taken(7, 10, first=5, since=5), 34)                               # Grav-Tolerance 20% ...
        self.assertEqual(taken(7, 10, first=5, since=5, dot=False), 14)                    # ... of the damage over time only
        self.assertEqual([taken(8, 10, first=t, since=0) for t in (0, 1.9, 2.0)], [44, 44, 14])       # Entry-Buffer 30% for 2 s
        self.assertEqual([taken(9, 10, first=t, since=t) for t in (0, 0.5, 1, 3, 8)], [14, 19, 24, 44, 44])     # +5% per 0.5 s, cap 30%

    def test_zone_adaptation_resets_and_entry_buffer_does_not(self):
        zone = self.fire()
        self.a.particle.tick(self.now + 1.5)
        self.b.hero = Mover(9000, 9000)
        self.a.particle.tick(self.now + 2)
        self.assertNotIn(self.b.hid, zone['inside'])
        self.b.hero = Mover(5020, 5000)
        self.a.particle.tick(self.now + 3)
        self.assertEqual((zone['first'][self.b.hid], zone['inside'][self.b.hid]), (self.now, self.now + 3))

    def test_adhesion_follows_a_player_unless_detachment_resists(self):
        self.fit(self.a, 'strike', effect=6, tier=10)
        zone = self.fire()
        self.b.hero = Mover(8000, 5000)
        self.a.particle.tick(self.now + 0.1)
        self.assertEqual(zone['x'], 8000)
        self.a.particle.clear()
        self.b.hero = Mover(5020, 5000)
        self.fit(self.b, 'aegis', effect=11, tier=11)                                      # 50%
        with patch.object(PC.random, 'random', return_value=0.49), patch.object(self.a.particle, 'ready', return_value=True):
            self.assertNotIn('follow', self.fire())
        self.a.particle.clear()
        with patch.object(PC.random, 'random', return_value=0.51), patch.object(self.a.particle, 'ready', return_value=True):
            self.assertIn('follow', self.fire())

    def test_stagnation_ends_on_leaving_and_slowing_resistance_halves_it(self):
        self.fit(self.a, 'strike', effect=5, tier=10)                                      # 40%
        self.fit(self.b, 'aegis', effect=10, tier=10)                                      # 50% less
        self.fire()
        self.assertAlmostEqual(self.b.hero_effects.slow(self.now + 0.1), 0.2)
        self.b.hero = Mover(9000, 9000)
        self.a.particle.tick(self.now + 0.1)
        self.assertEqual(self.b.hero_effects.slow(self.now + 0.1), 0)

    def test_stagnation_on_an_alien_ends_on_leaving_and_with_the_field(self):
        self.fit(self.a, 'strike', effect=5, tier=1)
        self.a.shared = None
        n = self.a.spawn_npc_at('80', 5000, 5000)
        n.mover = Mover(5000, 5000)
        with patch.object(self.a, 'hit_npc'):
            self.assertTrue(self.a.particle.fire_drive(n, self.now, GSP))
            self.assertAlmostEqual(n.effect.slow(self.now + 0.1), 0.13)
            n.mover = Mover(9000, 9000)
            self.a.particle.tick(self.now + 0.1)
            self.assertEqual(n.effect.slow(self.now + 0.1), 0)
            n.mover = Mover(5000, 5000)
            self.a.particle.tick(self.now + 1)
            self.assertAlmostEqual(n.effect.slow(self.now + 1), 0.13)
            self.a.particle.clear()
            self.assertEqual(n.effect.slow(self.now + 1), 0)


if __name__ == '__main__':
    unittest.main()
