"""Audit 2026-11-22 S3 (combat and ship systems): ranges from the client and the recordings, range marker types, Emperor Sibelon
capsules, ability visuals the client draws only from AbilityEffectActivationCommand, booster aliases in the save."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
from player_profile import Profile
import world as W
import combat_items as CIT
import player_combat as PVP
import ship_ability as SA
import alien as ALN
import booster as BOOSTER
import galaxy_gates as GT

R310, PLT26, PLT21 = 'ammunition_rocket_r-310', 'ammunition_rocket_plt-2026', 'ammunition_rocket_plt-2021'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.sent = []
        self.w = W.World(self.p, self.sent.extend, lambda *_: None, 4)
        self.w.hero = W.Mover(5000, 5000)
        self.p.d['equipment']['laser'] = ['equipment_weapon_laser_lf-3'] * 2
        for r in (R310, PLT26, PLT21):
            self.p.d['ammunition'][r] = 100

    def npc(self, kind, x, y):
        n = self.w.spawn_npc_at(kind, x, y)
        n.next_think = 1e18
        return n

    def since(self, name):
        return [f for m, f in self.sent if m == name]


class Ranges(Base):
    """K4a-4: laser 600 (AutopilotInfoCommand.laserRange, AttackRangeExceededCommand LASER), rockets by the client's Ammunition table."""

    def test_laser_range_is_the_recorded_600(self):
        self.assertEqual(W.COMBAT['laser_range'], 600)
        self.assertEqual(self.w.laser_range(), 600)

    def test_rocket_range_per_rocket(self):
        self.assertEqual([CIT.rocket_range(r) for r in (R310, PLT26, PLT21, 'ammunition_rocket_plt-3030')], [450, 488, 525, 525])
        self.assertEqual(CIT.rocket_range('ammunition_specialammo_r-ic3'), 700)
        self.assertEqual(CIT.rocket_range('ammunition_rocket_agt-500'), W.COMBAT['rocket_range'])

    def test_pvp_rocket_marker_is_rocket_type_with_the_rocket_range(self):
        """K4a-1 call site player_combat.rocket: type ROCKET (1), maxRange of the selected rocket; no ammo spent."""
        other = SimpleNamespace(hid=777, hero_pos=lambda now: (5000 + 500, 5000))
        self.p.d['selected']['rocket'] = PLT26
        with patch.object(PVP, 'attack_error', return_value=[]):
            self.assertTrue(PVP.rocket(self.w, other, time.time()))
        self.assertEqual(self.since('AttackRangeExceededCommand'), [{'uid': 777, 'maxRange': 488, 'type': W.RANGE_ROCKET}])
        self.assertEqual(W.RANGE_ROCKET, 1)
        self.assertEqual(self.p.ammo(PLT26), 100)

    def test_launcher_marker_is_hellstorm_type(self):
        """AttackRangeExceededCommand.AttackType HELLSTORM = 2 (OutOfRangeEffect3D "Hellstorm"); it used to send LASER 0."""
        self.p.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
        self.p.d['launcher_loaded'] = ['ammunition_rocketlauncher_eco-10', 5]
        n = self.npc('84', 5000 + 2000, 5000)
        self.w.items.launcher_fire(time.time(), n)
        self.assertEqual(self.since('AttackRangeExceededCommand'), [{'uid': n.id, 'maxRange': 650, 'type': 2}])
        self.assertEqual(CIT.loaded(self.p)[1], 5)


class SibelonCapsules(Base):
    """K4a-3: StartCapsuleCollectCommand.timer is seconds (CollectorBeamEffect countdown). K3-01: buffCapsule_33/34/35 designs."""

    def emperor(self):
        GT.register_npcs(W.CFG['types'])               # game.py registers the gate aliens at import
        key = next(GT.npc_type('hades', n, i) for n, w in enumerate(GT.GATES['hades']['waves'])
                   for i, a in enumerate(w['alien_spawns']) if a['npc_id'] == 113)
        s = self.npc(key, 5300, 5000)
        s.engaged, s.shield = True, 0
        return s

    def test_capsule_design_and_collect_timer(self):
        s = self.emperor()
        self.w.alien.speed_skill(s, time.time())
        aid, cap = next(iter(self.w.alien.capsules.items()))
        made = self.since('AssetCreateCommand')
        self.assertEqual(made[0]['designId'], ALN.CAPSULE_DESIGN[cap['type']])
        self.assertEqual({k: 33 + i for i, k in enumerate(('damage', 'shield', 'hp'))}, ALN.CAPSULE_DESIGN)
        self.assertEqual([m[1]['designId'] for m in self.w.alien.capsule_msgs()], [ALN.CAPSULE_DESIGN[cap['type']]])
        s.mover = W.Mover(cap['x'], cap['y'])
        self.w.alien.speed_skill(s, time.time())
        self.assertEqual(self.since('StartCapsuleCollectCommand'), [{'collectorId': s.id, 'assetId': aid, 'timer': 3}])


class AbilityVisuals(Base):
    """The client's AbilityStartCommandHandler ignores 105-109: Target Marker (106) and Citadel Protection (108) need
    AbilityEffectActivationCommand; VisualModifier 9 (PROTECT_OWNER) has no case in VisualModifierAssemblyHelper."""

    def ship(self, loot):
        sid = self.p.add_ship(loot)
        self.p.d['active_ship'] = sid

    def test_target_marker_activation_on_the_target(self):
        self.ship('ship_spearhead')
        n = self.npc('84', 5300, 5000)
        self.w.target = n.id
        self.assertTrue(self.w.abilities.activate('ability_spearhead_target-marker'))
        act = self.since('AbilityEffectActivationCommand')
        self.assertEqual([(f['selectedAbilityId'], f['targetIds']) for f in act], [(106, [n.id])])

    def test_citadel_protection_activation_and_stop(self):
        self.ship('ship_citadel')
        self.assertTrue(self.w.abilities.activate('ability_citadel_protection'))
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityEffectActivationCommand')], [108])
        self.assertFalse([f for f in self.since('VisualModifierCommand') if f['modifier'] == 9])
        self.w.abilities.end_now('ability_citadel_protection', time.time())
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityStopCommand')], [108])


class Boosters(Base):
    def test_alias_written_into_the_save_does_not_break_mods(self):
        """panel save editor (op_booster) stores any is_booster() loot as is, aliases included: mods() raised KeyError."""
        alias = next(iter(BOOSTER.ALIAS))
        self.p.d['boosters'] = {alias: {'end_time': 0, 'remaining': 3600.0}}
        self.assertEqual(BOOSTER.mods(self.p), {})


if __name__ == '__main__':
    unittest.main()
