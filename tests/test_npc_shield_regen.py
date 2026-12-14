"""An alien's own shield refill runs only out of combat (World.npc_shield_regen)."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from world import World, ITEMS


class NpcShieldRegen(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.w = SimpleNamespace(target=None, send=lambda msgs: None)

    def npc(self, **kw):
        n = SimpleNamespace(id=7, d={'shield': 10000}, shield=1000, next_shield_regen=0.0, engaged=False,
                            bot_target=None, last_hit=0.0)
        vars(n).update(kw)
        return n

    def test_refills_out_of_combat(self):
        n = self.npc()
        World.npc_shield_regen(self.w, n, self.now)
        self.assertGreater(n.shield, 1000)

    def test_no_refill_while_chasing_player(self):
        n = self.npc(engaged=True)
        World.npc_shield_regen(self.w, n, self.now)
        self.assertEqual(n.shield, 1000)

    def test_no_refill_while_fighting_bot(self):
        n = self.npc(bot_target=5)
        World.npc_shield_regen(self.w, n, self.now)
        self.assertEqual(n.shield, 1000)

    def test_no_refill_until_cooldown_after_hit(self):
        n = self.npc(last_hit=self.now - ITEMS['regen_cooldown_sec'] + 1)
        World.npc_shield_regen(self.w, n, self.now)
        self.assertEqual(n.shield, 1000)
        World.npc_shield_regen(self.w, n, self.now + 1)
        self.assertGreater(n.shield, 1000)


if __name__ == '__main__':
    unittest.main()
