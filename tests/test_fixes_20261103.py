"""Bug fixes 2026-11-03: Assembly of owned unique results, upgrade payments kept while the target is sold / synthesised / disassembled,
auction win of an owned item, infinite ammo vs crafting costs, save during a write, upgrade refund at the paid price, ship id reuse."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import assembly as ASM
import auction as MZ
import inventory as INV
import settings as SET
import synthesis as SYN
import upgrades as UPG
from player_profile import Profile
from shop import Shop

DESIGN = 'recipe_blueprint-a-elite-legend'
DESIGN_SHIP = 'ship_a-elite_design_a-elite-legend'
ITEM = 'equipment_generator_shield_fs-01'
UP_KEY = 'upgrade_upgrade-class0'
DRONE_UP_KEY = 'upgrade_upgrade-class0-drone'
ABR = 'resource_collectable_axion-beam-regulator'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        SET.configure(path=False)                    # defaults, no settings file
        self.addCleanup(SET.configure, path=False)
        self.p = Profile(path=str(self.dir / 'profile.json'))
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            defaults = json.load(stream)
        tpl = next(row for row in defaults['ready'] if row['_m'] == 'MenuInitializationCommand')
        self.p.patch_template('MenuInitializationCommand', tpl)
        with (ROOT / 'server/data/defaults/responses.json').open(encoding='utf8') as stream:
            replies = json.load(stream)
        self.shop = Shop(self.p, copy.deepcopy(replies), lambda *args: None)

    def upgrading(self, key, tid):
        self.p.d.setdefault('assembly', {}).setdefault('upgrade', {})['%s|%d' % (key, tid)] = dict(
            count=1, end_time=time.time() - 5, target=tid, level=1)       # the timer ended, not collected yet


class AssemblyOwned(Base):
    def test_unique_result_already_owned_is_refused_without_spending(self):
        asm = ASM.Assembly(self.p, lambda *a: None)
        asm.m = self.shop
        for loot, n in ASM.T[DESIGN]['parts'].items():
            self.p.add_resource(loot, n)
        next(iter(self.p.d['ships'].values())).setdefault('designs', []).append(DESIGN_SHIP)
        before = dict(self.p.d['other_items'])
        out = asm.build({'recipeLootId': DESIGN, 'amount': 1})
        self.assertEqual(self.p.d['other_items'], before)
        self.assertNotIn(DESIGN, asm.st['production'])
        self.assertEqual(out[0][1]['status']['type'], ASM.ALREADY_OWNS)


class UpgradeGuard(Base):
    def test_sale_of_an_item_with_an_upgrade_entry_is_refused(self):
        iid = self.p.new_item(ITEM)
        self.upgrading(UP_KEY, iid)
        out = self.shop.sell({'itemList': [{'itemId': iid, 'quantity': 1}]})
        self.assertIn(str(iid), self.p.d['items'])
        self.assertEqual(out[-1][1]['resultId'], 0)

    def test_drone_with_an_upgrade_entry_is_not_sold(self):
        uid = self.p.add_drone('drone_flax')
        self.upgrading(DRONE_UP_KEY, uid)
        self.assertTrue(UPG.busy(self.p, uid, drone=True))
        self.assertFalse(UPG.busy(self.p, uid))
        out = self.shop.sell_drone({'droneId': uid})
        self.assertTrue(self.p.drone(uid))
        self.assertEqual(out[0][1]['resultId'], 0)

    def test_disassembly_and_synthesis_skip_an_item_waiting_to_be_collected(self):
        iid = self.p.new_item(ITEM)
        self.upgrading(UP_KEY, iid)
        up = UPG.Upgrade(self.p, lambda *a: None)
        key = next(k for k, c in UPG.DIS.items() if ITEM in c['items'])
        up.disassemble({'recipeLootId': key, 'itemId': iid})
        self.assertIn(str(iid), self.p.d['items'])
        sy = SYN.Synthesis(self.p, lambda *a: None)
        SYN.SOURCES.add(ITEM)
        self.addCleanup(SYN.SOURCES.discard, ITEM)
        self.assertNotIn(iid, sy.free_items())
        del self.p.d['assembly']['upgrade']
        self.assertIn(iid, sy.free_items())


class Auction(Base):
    def test_won_ship_already_owned_refunds_the_bid(self):
        auction = MZ.Auction(self.p)
        auction.m = self.shop
        self.p.add_ship('ship_leonov')
        now = time.time()
        auction.d['bids']['hour|ship_leonov'] = dict(bid=50000, end_time=now - 1, time=int(now) - 100)
        with MZ.LOCK:
            MZ.RESULT[('hour', 'ship_leonov', now - 1)] = (50000, int(now) - 100, 'me', self.p.user_id)
        credits = self.p.d['pilot']['credits']
        auction.settle(now)
        self.assertEqual(self.p.d['pilot']['credits'], credits + 50000)
        self.assertEqual(sum(1 for s in self.p.d['ships'].values() if s['lootId'] == 'ship_leonov'), 1)

    def test_instant_buy_refunds_the_own_standing_bid(self):
        auction = MZ.Auction(self.p)
        auction.m = self.shop
        now = time.time()
        auction.d['bids']['hour|ship_leonov'] = dict(bid=50000, end_time=MZ.period_end('hour', now), time=int(now))
        self.p.d['pilot']['uridium'] = 10 ** 7
        credits = self.p.d['pilot']['credits']
        out = auction.quick({'lootId': 'ship_leonov', 'type': 'hour'}, now)
        self.assertTrue(out[0][1]['success'], out)
        self.assertNotIn('hour|ship_leonov', auction.d['bids'])
        self.assertEqual(self.p.d['pilot']['credits'], credits + 50000)


class Ammo(Base):
    def test_crafting_cost_in_ammo_is_paid_with_infinite_ammo(self):
        loot = 'ammunition_laser_lcb-10'
        start = self.p.add_ammo(loot, 100)
        SET._state['d']['infinite_ammo'] = True
        self.assertEqual(self.p.use_ammo(loot, 10), start)        # firing stays free
        INV.spend(self.p, {loot: 40})
        self.assertEqual(self.p.ammo(loot), start - 40)


class Save(Base):
    def test_change_flagged_during_the_write_stays_dirty(self):
        self.p.dirty = True
        real = os.replace

        def replace(a, b):
            self.p.dirty = True                      # another thread flags a change while the file is written
            return real(a, b)
        os.replace = replace
        self.addCleanup(setattr, os, 'replace', real)
        self.p.save()
        self.assertTrue(self.p.dirty)

    def test_failed_write_keeps_the_profile_dirty(self):
        self.p.dirty = True
        real = os.replace

        def replace(a, b):
            raise OSError('disk')
        os.replace = replace
        self.addCleanup(setattr, os, 'replace', real)
        with self.assertRaises(OSError):
            self.p.save()
        self.assertTrue(self.p.dirty)


class UpgradeRefund(Base):
    def test_refund_uses_the_price_paid_not_the_current_setting(self):
        iid = self.p.new_item(ITEM)
        up = UPG.Upgrade(self.p, lambda *a: None)
        self.p.add_resource(ABR, 5)
        self.p.d['pilot']['credits'] = 10 ** 7
        up.build({'recipeLootId': UP_KEY, 'targetItemId': iid, 'amount': 1}, now=1000.0)
        up.collect({'recipeLootId': UP_KEY, 'targetItemId': iid}, now=10 ** 9)
        self.assertEqual(UPG.item_level(self.p, iid), 1)
        paid = UPG.spent(self.p, iid)
        self.assertEqual(paid, {ABR: 1, 'currency_credits': 24341})
        SET._state['d']['legacy_upgrade'] = True
        self.assertEqual(UPG.spent(self.p, iid), paid)
        self.p.d['upgrade_paid'].clear()                          # an old save: computed with the current setting
        self.assertEqual(list(UPG.spent(self.p, iid)), ['currency_uridium'])


class ShipIds(Base):
    def test_ship_and_hangar_ids_are_not_reused_after_removal(self):
        a = self.p.add_ship('ship_leonov')
        h = self.p.d['ships'][str(a)]['hangarId']
        del self.p.d['ships'][str(a)]
        b = self.p.add_ship('ship_leonov')
        self.assertGreater(b, a)
        self.assertGreater(self.p.d['ships'][str(b)]['hangarId'], h)


if __name__ == '__main__':
    unittest.main()
