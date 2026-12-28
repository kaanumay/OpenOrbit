"""What the Xeno Resonator items cost and drop (official FAQs, board-en 130532 Xeno Resonators and 130529 Vortex of Greed)."""
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import resonator as RS
import vortex


class ResonatorEconomy(unittest.TestCase):
    def test_battleray_drops_one_item_by_the_faq_rates(self):
        rates = dict(vortex.D['boss']['drops'])
        self.assertAlmostEqual(sum(rates.values()), 100)
        rng, n, got = random.Random(7), 20000, {}
        with patch.object(vortex.SET, 'multiplier', return_value=1.0):
            for _ in range(n):
                drop = vortex.boss_drops(rng)
                self.assertEqual(len(drop), 1)
                got[drop[0]] = got.get(drop[0], 0) + 1
        for quality, pct in (('uc', 5.7), ('r', 10), ('ep', 19), ('ma', 15)):
            for kind in RS.KINDS:
                self.assertAlmostEqual(100 * got['equipment_xenoresonator_%s-%s-resonator' % (quality, kind)] / n, pct, delta=1.2)

    def test_panel_drop_multiplier_scales_the_number_of_items(self):
        for factor, counts in ((0, {0}), (0.5, {0, 1}), (2, {2}), (1000, {len(vortex.D['boss']['drops'])})):
            with self.subTest(factor=factor), patch.object(vortex.SET, 'multiplier', return_value=factor):
                self.assertEqual({len(vortex.boss_drops()) for _ in range(100)}, counts)

    def test_vanguard_mart_sells_ten_dcr_250(self):
        row = next(i for i in vortex.D['store']['StrikeAndExitVIP']['items'] if i['reward'] == 'ammunition_specialammo_dcr-250')
        self.assertEqual((row['count'], row['price'], row['cap']), (10, 50, 20))


if __name__ == '__main__':
    unittest.main()
