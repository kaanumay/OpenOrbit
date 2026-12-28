"""An alien drawn on a destroyed P.E.T.'s pooled ship object keeps the P.E.T.'s marker in the client and could not be selected in 2D (player report:
Cubikon with Kamikaze). plugin/ReusedShips.cs takes the old markers off. Only the source is checked: the client does not run here."""
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / 'server' / 'panel' / 'plugin'


class ReusedShipObjects(unittest.TestCase):
    def test_old_markers_go_before_the_client_adds_its_own(self):
        source = (PLUGIN / 'ReusedShips.cs').read_text(encoding='utf8')
        # InstantiateShipRoot hands out the pooled object; the client adds the new unit's marker after it returns
        self.assertIn('nameof(AfterUnitCreateCreateUnitView.InstantiateShipRoot)', source)
        self.assertIn('postfix: new HarmonyMethod(typeof(ReusedShips), nameof(Clean))', source)
        self.assertIn('for (int i = 0; i < 8; i++)', source)                # every kind, not only the first
        self.assertIn('GetComponent<UnitObject>()', source)
        self.assertIn('Object.DestroyImmediate(old)', source)              # gone before the client looks for the marker in the same frame
        self.assertIn('ReusedShips.Apply(h)', (PLUGIN / 'Patches.cs').read_text(encoding='utf8'))


if __name__ == '__main__':
    unittest.main()
