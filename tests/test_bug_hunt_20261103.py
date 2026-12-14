"""Regression tests for the 2026-11-03 bug hunt: P.E.T. (HEAT PvP key, persisted cooldowns, relaunch while active, beacon race, out-of-range
laser), world (dealt damage to the damage hook, auto-buy fuel needs an active P.E.T.), Astral pending pick, Apotheosis window roll."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import apotheosis
import astral
import extras
import pet
import world
from player_profile import Profile


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda text: None, 1)
        self.w.hero = world.Mover(1000, 1000)
        self.p.d['pet'] = pet.new_pet(self.p)
        self.pet = pet.Pet(self.p, lambda text: None)
        self.w.pet = self.pet
        self.pet.attach(self.w)


class PetFixes(Base):
    def test_heat_pvp_bonus_uses_the_key_combat_reads(self):
        self.pet.launch()
        self.pet.heat_lv = lambda: 5
        mods = self.pet.heat_mods()
        self.assertGreater(mods.get('pvp_damage', 0), 0)
        self.assertNotIn('pvp', mods)

    def test_beacon_race_does_not_raise(self):
        self.pet.launch()
        self.pet.in_beacon, self.pet.beacon = True, None
        self.pet.heat_mods()

    def test_cooldowns_survive_a_relogin(self):
        now = time.time()
        self.pet.ready[pet.KAMIKAZE] = now + 100
        self.pet.release_ready = now + 200
        self.pet.csr_ready = now + 50
        self.pet.trade_ready, self.pet.trade_wait = now + 300, True
        self.pet.cooldown_step(now)
        json.dumps(self.p.d['pet'])
        again = pet.Pet(self.p, lambda text: None)
        self.assertAlmostEqual(again.ready[pet.KAMIKAZE], now + 100)
        self.assertAlmostEqual(again.release_ready, now + 200)
        self.assertAlmostEqual(again.csr_ready, now + 50)
        self.assertTrue(again.trade_wait and abs(again.trade_ready - (now + 300)) < 1e-6)
        self.pet.ready.clear()
        self.pet.cooldown_step(now)
        self.assertEqual(pet.Pet(self.p, lambda text: None).ready, {})

    def test_launch_request_keeps_the_gear_of_an_active_pet(self):
        self.pet.launch()
        self.pet.d['gear'] = pet.GUARD
        self.assertTrue(self.pet.active)
        self.pet.request({'petRequestType': pet.LAUNCH})
        self.assertEqual(self.pet.d['gear'], pet.GUARD)

    def test_out_of_range_npc_stops_the_laser(self):
        self.pet.launch()
        hx, hy = self.w.hero_pos(time.time())

        class Npc:
            id, alive, engaged, d = 7, True, True, {'name': 'x'}
            mover = type('M', (), {'pos': staticmethod(lambda now: (hx + 900, hy))})

        self.w.npcs = {7: Npc}
        self.w.target, self.w.attacking = 7, True
        self.pet.lasers = lambda: ['l']
        self.pet.shooting = 7
        self.pet.fight(time.time())
        self.assertIsNone(self.pet.shooting)


class WorldFixes(Base):
    def test_damage_hook_gets_dealt_damage_not_requested(self):
        tip = next(iter(self.w.CFG_TYPES))
        with self.w.lock:
            n = self.w.spawn_npc_at(tip, 1500, 1500)
        got = []
        n.damage_hook = got.append
        total = n.hp + n.shield
        self.w.hit_npc(n.id, 10 ** 9, 1)
        self.assertEqual(sum(got), total)

    def test_auto_buy_fuel_needs_an_active_pet(self):
        bought = []
        self.pet.buy_fuel = bought.append
        orig = extras.props
        extras.props = lambda p, k, *a: [('equipment_extra_cpu_fb-x', {'type': 'fuel', 'threshold': 10 ** 9, 'count': 1000})] \
            if k == 'auto_pickup' else orig(p, k, *a)
        try:
            for active in (False, True):
                self.pet.active = active
                self.w.next_auto, self.w.auto_wait = 0, {}
                self.w.auto_tick(time.time())
        finally:
            extras.props = orig
        self.assertEqual(bought, [1000])


class AstralFix(unittest.TestCase):
    def test_pending_pick_is_kept_in_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Profile(path=str(Path(tmp) / 'pilot.json'))
            a = astral.Astral(p, None, lambda text: None)
            a.pending = [['x', 1]]                                   # no run: nothing to keep, no error
            self.assertIsNone(a.pending)
            a.st['run'] = {'items': [], 'inventory': []}
            a.pending = [['equipment_weapon_laser_lf-4', 3]]
            self.assertEqual(astral.Astral(p, None, lambda text: None).pending, [['equipment_weapon_laser_lf-4', 3]])
            a.pending = None
            self.assertNotIn('pending', a.st['run'])


class ApotheosisFix(unittest.TestCase):
    def test_new_window_does_not_reset_a_boss_fight(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Profile(path=str(Path(tmp) / 'pilot.json'))
            a = apotheosis.Apotheosis(p, None, None, lambda text: None)
            now = time.time()
            a.st.update(week=apotheosis.week_id(now), windowed=1, state='boss', boss_start=now - 10)
            orig = apotheosis.window
            apotheosis.window = lambda n=None: (True, 2, now + 600, now + 9999)
            try:
                a.ensure(now)
            finally:
                apotheosis.window = orig
            self.assertEqual((a.st['state'], a.st['windowed']), ('boss', 1))


if __name__ == '__main__':
    unittest.main()
