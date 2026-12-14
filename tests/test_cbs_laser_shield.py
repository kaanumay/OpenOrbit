"""Hero SAB/CBO salvos preserve CBS shield leech and normal damage separately."""
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs
import world
from player_profile import Profile


class CbsLaserShield(unittest.TestCase):
    def setUp(self):
        hold = patch.object(world, 'HIT_WINDOW', 0)     # each hit alone: these tests read the salvo's parts (merging: test_reports_20261104)
        hold.start(); self.addCleanup(hold.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.p = Profile(path=str(Path(temporary.name) / 'pilot.json'))
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda _: None, 4)
        self.c = cbs.Cbs(self.p, None, lambda _: None)
        self.module = dict(loot='module_hulm-1', level=0, hp=100000, shield=5000, maximum=100000)
        self.c.ast(2).update(state='built', owner='rival', slots={'0': self.module}, deflector={'on': False})
        self.c.attach(self.w)
        self.uid = cbs.asset_id(2)
        self.w.target = self.uid
        self.w.hero = world.Mover(*cbs.position(2))
        self.p.d['equipment']['laser'] = ['equipment_weapon_laser_lf-4'] * 2
        self.p.d['equipment_level'] = {}
        self.p.d['drone_equipment'] = []
        self.p.d['ship'].update(shield=100, shieldMax=1000)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(world.random, 'random', return_value=0))
        stack.enter_context(patch.object(world.random, 'uniform', return_value=1))
        stack.enter_context(patch.object(self.p, 'mods', return_value={}))
        stack.enter_context(patch.object(self.p, 'lab_bonus', return_value=0))
        self.sent.clear()

    def fire(self, ammo):
        self.p.d['selected']['laser'] = ammo
        self.p.d['ammunition'][ammo] = 100
        self.w.asset_laser(time.time())
        self.assertEqual(self.p.ammo(ammo), 98)
        return [f for name, f in self.sent if name == 'AttackHitCommand']

    def test_sab_drains_station_shield_and_returns_actual_drain(self):
        hits = self.fire('ammunition_laser_sab-50')
        self.assertEqual((self.module['hp'], self.module['shield']), (100000, 4200))
        self.assertEqual(self.p.d['ship']['shield'], 900)
        self.assertEqual([hit['damage'] for hit in hits], [800])
        self.assertEqual((hits[0]['attackerId'], hits[0]['victimId']), (self.w.hid, self.uid))

    def test_sab_caps_target_drain_and_attacker_shield_without_hull_damage(self):
        self.module['shield'] = 300
        self.p.d['ship']['shield'] = 900
        hits = self.fire('ammunition_laser_sab-50')
        self.assertEqual((self.module['hp'], self.module['shield']), (100000, 0))
        self.assertEqual(self.p.d['ship']['shield'], 1000)
        self.assertEqual([hit['damage'] for hit in hits], [300])
        self.assertEqual(next(f['shieldNow'] for n, f in self.sent if n == 'AttributeShieldUpdateCommand'), 1000)

    def test_cbo_applies_shield_leech_then_normal_damage_with_correct_feedback(self):
        hits = self.fire('ammunition_laser_cbo-100')
        self.assertEqual((self.module['hp'], self.module['shield']), (99760, 3640))
        self.assertEqual(self.p.d['ship']['shield'], 500)
        self.assertEqual([hit['damage'] for hit in hits], [400, 1200])
        self.assertEqual((hits[-1]['victimHitpoints'], hits[-1]['victimShield']), (99760, 3640))
        self.assertFalse(any(name == 'AssetInfoCommand' for name, _ in self.sent))

    def test_cbo_depleted_shield_does_not_discard_normal_hull_damage_or_overheal(self):
        self.module['shield'] = 200
        hits = self.fire('ammunition_laser_cbo-100')
        self.assertEqual((self.module['hp'], self.module['shield']), (98800, 0))
        self.assertEqual(self.p.d['ship']['shield'], 300)
        self.assertEqual([hit['damage'] for hit in hits], [200, 1200])
