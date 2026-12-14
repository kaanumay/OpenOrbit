"""Xeno Resonator presentation (client 1.1.119): the hangar item's extAttributes and the Singularity field per the packaged texts."""
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from player_profile import Profile
import resonator as RS


class ResonatorPresentationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = Profile(path=str(Path(temporary.name) / 'profile.json'))

    def ext(self, iid):
        return {e['param0']: e['param1'] for e in RS.ext_attributes(self.profile, iid)}

    def test_attribute_and_ship_bonus_as_decimal_strings(self):
        iid = self.profile.new_item('equipment_xenoresonator_ul-strike-resonator')
        RS.ensure(self.profile, iid).update(effect=6, tier=3, ship=245, ship_bp=300)
        self.assertEqual(self.ext(iid), {'xenoEffectId': '6', 'xenoEffectLevel': '3', 'xenoLocked': 'False', 'xenoShipId': '245',
                                         'xenoShipDamageBasisPoints': '300'})
        self.assertEqual(RS.effect_value(RS.EFFECTS['strike'][6], 3), 65.0)            # Adhesion 75% - 2 x 5%

    def test_aegis_without_attribute_has_no_ship_line(self):
        iid = self.profile.new_item('equipment_xenoresonator_c-aegis-resonator')
        self.assertEqual(self.ext(iid), {'xenoEffectId': '0', 'xenoEffectLevel': '0', 'xenoLocked': 'False'})

    def test_duration_and_damage_modifiers_match_packaged_descriptions(self):
        from particle import DR, Shot
        from types import SimpleNamespace
        system = SimpleNamespace(p=self.profile)
        initial = dict(damage=100.0, area=500.0, end_time=100 + DR['duration_sec'])
        # "Duration -10%, total damage +x" / "Duration +50%, total damage +x"
        for name, factor in (('collapse', 0.9), ('evernight', 1.5)):
            with self.subTest(attribute=name), patch.object(RS, 'strike_mods', return_value={name: 10}):
                result = Shot.resonate(system, dict(initial), 100)
                duration = result['end_time'] - 100
                self.assertAlmostEqual(duration, DR['duration_sec'] * factor)
                self.assertAlmostEqual(result['damage'] * duration, 100 * DR['duration_sec'] * 1.10)
        # level +14% on the total; "radius +x"; Aftershock 75/25 with "blast radius +50%"
        with patch.object(RS, 'strike_mods', return_value={'damage': 14.0, 'expansion': 10, 'aftershock': 20, 'stagnation': 25}):
            result = Shot.resonate(system, dict(initial), 100)
            self.assertEqual(result['area'], 550)
            self.assertEqual(result['aftershock_area'], 825)
            total = result['damage'] * DR['duration_sec'] + result['aftershock_dmg']
            self.assertAlmostEqual(total, 100 * DR['duration_sec'] * 1.14 * 1.20)
            self.assertAlmostEqual(result['aftershock_dmg'] / total, 0.25)
            self.assertEqual(result['slow'], 0.25)
        # "Follows the primary target for the remainder of its fixed duration. Damage reduction: x"
        with patch.object(RS, 'strike_mods', return_value={'adhesion': 60.0}):
            result = Shot.resonate(system, dict(initial), 100)
            self.assertEqual(result['follow'], 100 + DR['duration_sec'])
            self.assertAlmostEqual(result['damage'], 40.0)


if __name__ == '__main__':
    unittest.main()
