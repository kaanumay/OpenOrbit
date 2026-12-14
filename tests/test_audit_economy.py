"""Audit 2026-11-22 (S4): economy, inventory and crafting (shop.py, inventory.py, skylab.py, dispatch.py, items.json extra shop).

- Black Friday / Cyber Monday 2026 packages (tools/version_119.py) were in the extra shop with "uridium": 0: their price lived only in
  payment_prices.special, which prices the recorded list's "Payment" items, so they were free (280,000 U of designs, unlimited resources).
- Equipment changed anywhere in space: the client shows its own "not close enough to a Station with a Hangar" panel for
  eqt_error_playerMayNotEquip2 (HangarShipMoveItemsCommandHandler); the server never refused.
- inventory.free_items (Assembly ingredients) offered an item with a running upgrade: the upgrade's payment was lost.
- Dispatch instant complete took the Prime Coupon again for a retriever that had already finished.
- Skylab instant finish / abort / on-off with an unknown module name wrote that name into the save.
- Booster subscription started though its purchase failed (booster time still running).
- A package with an already owned ship design: the design was skipped silently (no "Already owned" line).
"""
import copy, json, os, sys, tempfile, time, unittest

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_s4_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import settings as SET          # noqa: E402
import shop as SHP              # noqa: E402
import inventory as INV         # noqa: E402
import skylab as SKY            # noqa: E402
import dispatch as DSP          # noqa: E402
import booster as BOOSTER       # noqa: E402
from player_profile import Profile   # noqa: E402

LASER = 'equipment_weapon_laser_lf-4'
UP_KEY = SHP.UPG.UP_OF[LASER]


class FakeWorld:
    def __init__(self, docked):
        self.docked = docked

    def in_station(self, now=None):
        return self.docked


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        SET.configure(path=False)
        self.addCleanup(SET.configure, path=False)
        self.p = Profile(path=os.path.join(self.dir, 'profile.json'))
        with open(os.path.join(ROOT, 'server', 'data', 'defaults', 'login.json'), encoding='utf8') as f:
            tpl = next(r for r in json.load(f)['ready'] if r['_m'] == 'MenuInitializationCommand')
        self.p.patch_template('MenuInitializationCommand', tpl)
        with open(os.path.join(ROOT, 'server', 'data', 'defaults', 'responses.json'), encoding='utf8') as f:
            self.shop = SHP.Shop(self.p, copy.deepcopy(json.load(f)), lambda *a: None)


class FreePackages(Base):
    def test_no_package_is_free(self):
        free = [l for l in self.shop.catalog if l in SHP.ITEMS['payment_packages'] and self.shop.contents(l, 1)
                and (self.shop.price(l) or (None, 0))[1] <= 0]
        self.assertEqual(free, [])

    def test_black_friday_price_matches_its_special_price(self):
        loot = 'package_event-deal-bfnov2026-set-all'
        self.assertEqual(self.shop.price(loot), ('uridium', SHP.ITEMS['payment_prices']['special'][loot]))


class StationOnly(Base):
    def item(self):
        iid = self.p.new_item(LASER)
        return iid

    def move(self, iid):
        return self.shop.handle('HangarShipMoveItemsRequest', {'items': [iid], 'source': 'inventory', 'destination': 'ship',
                                                                'hangarId': self.p.ship()['hangarId'], 'configId': 1})

    def test_move_refused_in_space(self):
        iid = self.item()
        self.shop.world = lambda: FakeWorld(False)
        out = self.move(iid)
        cmd = next(f for n, f in out if n == 'HangarShipMoveItemsCommand')
        self.assertEqual(cmd['result'], 0)
        self.assertEqual(cmd['errorMessage']['enumBaseKey'], SHP.BASEKEY['eqt_error_playerMayNotEquip2'])
        self.assertNotIn(iid, self.p.equipped_ids())

    def test_move_at_station_and_without_world(self):
        iid = self.item()
        self.shop.world = lambda: FakeWorld(True)
        self.assertEqual(next(f for n, f in self.move(iid) if n == 'HangarShipMoveItemsCommand')['result'], 1)
        self.assertIn(iid, self.p.equipped_ids())
        iid2 = self.item()
        self.shop.world = lambda: None
        self.assertEqual(next(f for n, f in self.move(iid2) if n == 'HangarShipMoveItemsCommand')['result'], 1)

    def test_clear_load_import_refused_in_space(self):
        iid = self.item()
        self.move(iid)
        self.shop.world = lambda: FakeWorld(False)
        sid = self.p.d['active_ship']
        out = self.shop.handle('HangarShipClearConfigRequest', {'wipe': 0, 'configId': 1, 'shipId': sid})
        self.assertEqual(next(f for n, f in out if n == 'HangarShipClearConfigCommand')['resultId'], 0)
        self.assertIn(iid, self.p.equipped_ids())
        out = self.shop.handle('HangarShipLoadConfigRequest', {'shipId': sid})
        self.assertEqual(next(f for n, f in out if n == 'HangarShipLoadConfigCommand')['resultId'], 0)
        out = self.shop.handle('HangarShipImportConfigRequest', {'originShipId': sid, 'targetShipId': sid})
        self.assertEqual(next(f for n, f in out if n == 'HangarShipImportConfigCommand')['resultId'], 0)


class UpgradeKept(Base):
    def test_item_under_upgrade_is_not_spent(self):
        busy = self.p.new_item(LASER)
        self.p.d.setdefault('assembly', {}).setdefault('upgrade', {})['%s|%d' % (UP_KEY, busy)] = dict(
            count=1, end_time=time.time() + 60, target=busy, level=1)
        self.assertEqual(INV.count(self.p, LASER), 0)
        self.assertIsNone(INV.spend(self.p, {LASER: 1}))
        self.assertIn(str(busy), self.p.d['items'])
        other = self.p.new_item(LASER)
        self.assertEqual(INV.spend(self.p, {LASER: 1}), [other])
        self.assertIn(str(busy), self.p.d['items'])


class DispatchInstant(Base):
    def test_finished_retriever_is_not_paid_again(self):
        d = DSP.Dispatch(self.p, log=lambda *a: None)
        rid, r = next((k, v) for k, v in DSP.R.items() if v['instant'])
        for l, n in r['instant'].items():
            self.p.add_resource(l, n)
        d.st['sent']['1'] = dict(id=int(rid), end_time=time.time() - 1)
        before = {l: INV.count(self.p, l) for l in r['instant']}
        d.instant({'slotId': 1})
        self.assertEqual({l: INV.count(self.p, l) for l in r['instant']}, before)


class SkylabNames(Base):
    def test_unknown_module_is_not_saved(self):
        s = SKY.Skylab(self.p, log=lambda *a: None)
        for sub in ('instantFinishUpgrade', 'abortUpgrade', 'setActive', 'setInactive'):
            s.action({'construction': 'NO_SUCH_MODULE', 'subaction': sub})
        self.assertNotIn('NO_SUCH_MODULE', s.st['modules'])


class Subscription(Base):
    def test_failed_purchase_does_not_subscribe(self):
        loot = next(l for l in self.shop.catalog if BOOSTER.is_booster(l) and self.shop.price(l))
        BOOSTER.add(self.p, loot, 1)                       # time still running from an earlier purchase
        self.p.d['pilot']['uridium'] = self.p.d['pilot']['credits'] = 0
        out = self.shop.toggle_subscription(loot)
        self.assertNotIn(loot, self.p.d.get('booster_subscription', {}))
        self.assertTrue(all(f['resultId'] == 0 for n, f in out if n == 'ShopItemBuyCommand'))


class OwnedDesign(Base):
    def test_owned_design_in_a_package_is_reported(self):
        loot = 'package_event-deal-bf26-set-asimov'
        base = 'ship_solaris'
        sid = self.p.add_ship(base)
        self.p.ship(sid).setdefault('designs', []).append('ship_solaris_design_solaris-asimov')
        fit, skipped = self.shop.package_fit(self.shop.contents(loot, 1), {s['lootId'] for s in self.p.d['ships'].values()})
        self.assertIn('ship_solaris_design_solaris-asimov', [g for g, n, k in skipped])
        self.assertNotIn('ship_solaris_design_solaris-asimov', [g for g, n in fit])


class PremiumItems(Base):
    def test_premium_days_are_not_stored(self):
        for loot in ('resource_premium-days-2', 'resource_premium-weeks-1'):
            out = self.shop.reward(loot, 1)
            self.assertNotIn(loot, self.p.d.get('other_items', {}))
            self.assertTrue(self.p.d['pilot']['premium'])
            self.assertTrue(out)


if __name__ == '__main__':
    unittest.main()
