"""Player reports 2026-11-07: gate multiplier per gate (ABG shared), gate flee corner, formation shield amount, drone recipes at the
limit, booty opening cancelled by moving off, mine/voucher log lines, CPU counters per copy, cloak through a config switch, launcher
reload after the cooldown, shortcut bars per ship."""
import copy
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import alien as AL
import assembly as ASM
import combat_items as CIT
import extras as EX
import galaxy_gates as GG
import legacy_protocol as LP
import settings as SET
from player_profile import Profile
from shop import Shop
from world import World, Mover, COMBAT

JP2 = 'equipment_extra_cpu_jp-02'
IRIS_RECIPE = 'recipe_blueprint-drone-iris'


def legs(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        SET.configure(path=False)
        self.addCleanup(SET.configure, path=False)
        self.p = Profile(path=str(Path(tmp.name) / 'profile.json'))
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            defaults = json.load(stream)
        self.menu = next(row for row in defaults['ready'] if row['_m'] == 'MenuInitializationCommand')
        self.p.patch_template('MenuInitializationCommand', copy.deepcopy(self.menu))
        with (ROOT / 'server/data/defaults/responses.json').open(encoding='utf8') as stream:
            self.replies = json.load(stream)
        self.shop = Shop(self.p, copy.deepcopy(self.replies), lambda *a: None)


class GateMultiplier(Base):
    def test_abg_share_one_multiplier_other_gates_their_own(self):
        g = GG.Gates(self.p, lambda *a: None)
        g.info_tpl = next(r['response'][0] for r in self.replies['GalaxyGateBuilderInfoRequest'])
        g.set_mult('beta', 3)
        g.set_mult('zeta', 5)
        self.assertEqual((g.mult('alpha'), g.mult('gamma'), g.mult('delta'), g.mult('zeta')), (3, 3, 0, 5))
        shown = {m['mode']: m['multiplier'] for m in g.info_cmd()[1]['gates']}
        self.assertEqual((shown['alpha'], shown['beta'], shown['gamma'], shown['delta'], shown['zeta']), (3, 3, 3, 0, 5))

    def test_abg_spin_refreshes_the_other_two_tabs(self):
        g = GG.Gates(self.p, lambda *a: None)
        g.info_tpl = next(r['response'][0] for r in self.replies['GalaxyGateBuilderInfoRequest'])
        g.d['energy'] = 5
        out = g.spin({'gateId': GG.GATES['alpha']['uid'], 'spinAmount': 1})
        sync = [f for n, f in out if n == 'GalaxyGateBuilderBuyLifeCommand']
        self.assertEqual(sorted(f['gateMode'] for f in sync), ['beta', 'gamma'])
        self.assertTrue(all(f['multiplier'] == g.mult('alpha') and f['errorCode'] == 0 for f in sync))


class GateFleeCorner(unittest.TestCase):
    def spot(self, alien_xy, hero_xy):
        w = SimpleNamespace(map_w=20800, map_h=12800, hero_pos=lambda now=None: hero_xy,
                            gate=SimpleNamespace(corners=GG.Run.corners))
        ab = AL.Abilities.__new__(AL.Abilities)
        ab.w = w
        n = SimpleNamespace(gate=True, mover=SimpleNamespace(pos=lambda now: alien_xy))
        return ab.flee_spot(n, time.time())

    def test_alien_at_the_top_right_runs_to_the_bottom_right_corner(self):
        x, y = self.spot((20000, 900), (18500, 1200))          # the reported minimap: both at the top right
        self.assertGreater(x, 10400)
        self.assertGreater(y, 6400)

    def test_alien_on_the_left_runs_to_the_top_left_corner(self):
        x, y = self.spot((3000, 4000), (4000, 5000))
        self.assertLess(x, 10400)
        self.assertLess(y, 6400)


class FormationShield(Base):
    def test_leaving_ring_keeps_the_shield_amount(self):
        g = self.p.d['ship']
        ring = 'drone_formation_f-3d-rg'
        self.p.d['formations'].append(ring)
        for _ in range(8):
            self.p.add_drone('drone_iris')
        self.shop.reward('equipment_generator_shield_sg3n-b02', 4)     # fitted (auto-equip): a shield to scale
        self.shop.change_formation(ring)
        top = g['shieldMax']
        g['shield'] = top * 0.55
        before = g['shield']
        self.shop.change_formation('drone_formation_default')
        self.assertLess(g['shieldMax'], top)
        self.assertEqual(int(g['shield']), int(min(before, g['shieldMax'])))


class DroneRecipeAtLimit(Base):
    def test_iris_recipe_is_refused_at_eight_drones(self):
        for _ in range(8):
            self.p.add_drone('drone_iris')
        asm = ASM.Assembly(self.p, lambda *a: None)
        asm.m = self.shop
        self.assertTrue(asm.owns_results(IRIS_RECIPE))
        self.assertEqual(asm.status(IRIS_RECIPE)['type'], ASM.ALREADY_OWNS)

    def test_iris_recipe_is_open_below_the_limit(self):
        asm = ASM.Assembly(self.p, lambda *a: None)
        asm.m = self.shop
        self.assertFalse(asm.owns_results(IRIS_RECIPE))


class BootyOpening(unittest.TestCase):
    def world(self):
        w = SimpleNamespace(boxes={'h': dict(x=1000, y=1000, tip='PIRATE_BOOTY')}, hero_dead=False, jumping=False, sent=[],
                            opening={'h': 'h', 'end_time': time.time() + 3}, finished=[])
        w.hero = Mover(1000, 1000)
        w.hero_pos = lambda now=None: w.hero.pos(now or time.time())
        w.box_near = lambda h, now=None: World.box_near(w, h, now)
        w.send = w.sent.extend
        w.log = lambda text: None
        w.finish_booty = lambda h, b: w.finished.append(h)
        return w

    def test_moving_off_the_box_cancels_at_once(self):
        w = self.world()
        now = time.time()
        w.hero.go(5000, 1000, 300, now)                        # still within harvest distance this instant
        World.booty_tick(w, now)
        self.assertIsNone(w.opening)
        self.assertIn('0|A|SLC', legs(w.sent))

    def test_staying_on_the_box_opens_it(self):
        w = self.world()
        World.booty_tick(w, w.opening['end_time'] + 0.1)
        self.assertEqual(w.finished, ['h'])


class LogLines(Base):
    def test_mines_without_a_category_text_use_the_mine_text(self):
        # LM|ST|MIN is the client's mine explosion: the mine text instead (the acm/empm categories have no LOT text)
        self.assertIn('0|A|STM|log_msg_gather_mine_p|%COUNT%|5|%TYPE%|ACM-1', legs(self.shop.reward('ammunition_mine_acm-01', 5)))
        self.assertIn('0|A|STM|log_msg_gather_mine_s|%COUNT%|1|%TYPE%|EMP-M01', legs(self.shop.reward('ammunition_mine_empm-01', 1)))
        self.assertIn('0|LM|ST|LOT|ammunition_mine_ddm-01|5', legs(self.shop.reward('ammunition_mine_ddm-01', 5)))

    def test_repair_voucher_has_its_own_text(self):
        self.shop.gates = GG.Gates(self.p, lambda *a: None)
        self.assertIn('0|A|STM|log_msg_gather_repair-voucher_p|%COUNT%|2', legs(self.shop.reward('resource_repairvoucher', 2)))


class CpuCharges(Base):
    def test_counter_shows_the_copy_in_use(self):
        self.p.new_item(JP2)
        self.p.new_item(JP2)
        self.assertEqual(EX.charges(self.p, JP2), 20)
        for _ in range(5):
            EX.use(self.p, JP2)
        self.assertEqual(EX.uses(self.p, JP2), 35)            # the second copy's jumps are still there
        self.assertEqual(EX.charges(self.p, JP2), 15)
        for _ in range(15):
            EX.use(self.p, JP2)
        self.assertEqual(EX.charges(self.p, JP2), 20)


class CloakConfigSwitch(Base):
    def test_cloak_stays_on_through_a_config_switch(self):
        self.p.d['cpu_hidden'] = True
        out = self.shop.switch_config(2)
        self.assertIn('0|n|INV|%d|1' % self.p.user_id, legs(out))


class ShortcutsPerShip(Base):
    def test_each_ship_keeps_its_own_bars(self):
        first = self.p.d['active_ship']
        second = self.p.add_ship('ship_goliath')
        second = str(second) if second is not None else next(k for k in self.p.d['ships'] if k != first)
        self.p.d['shortcuts'] = {'standardSlotBar': {'1': 'ammunition_laser_lcb-10'}}
        self.shop.activate({'shipId': second})
        self.p.d['shortcuts'] = {'standardSlotBar': {'1': 'ammunition_laser_ucb-100'}}
        self.shop.activate({'shipId': first})
        self.assertEqual(self.p.d['shortcuts']['standardSlotBar']['1'], 'ammunition_laser_lcb-10')
        self.shop.activate({'shipId': second})
        self.assertEqual(self.p.d['shortcuts']['standardSlotBar']['1'], 'ammunition_laser_ucb-100')


if __name__ == '__main__':
    unittest.main()
