"""Shop and hangar test (no client, at session level): ammunition purchase, not enough money, equipment purchase and the fit question,
fitting/removing in the hangar, speed/shield effect, inventory and quick purchase. Every frame sent is decoded with protocol.py.
No real profile is used (temporary copy).

Usage: python -I test_shop.py
"""
import os, sys, json, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_shop_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import shop                 # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402


def key(m):
    """BaseStackCommand -> the client's BaseKey name."""
    assert m['_'] == 'BaseStackCommand', m
    return next(k for k, v in shop.BASEKEY.items() if v == m['enumBaseKey'])


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.own = []                   # whether the message is from the test's thread (the reply to a request) or from the world loop

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))
            self.own.append(threading.current_thread() is threading.main_thread())

    def since(self, i):
        return self.msgs[i:]

    def names(self, i=0):
        """The replies to the requests (so that the world loop's current messages -shield refill, aliens- do not mix in)."""
        return [n for (t, n, f), own in zip(self.msgs[i:], self.own[i:]) if own]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go (collect the sends)
            return True
        time.sleep(0.05)
    return False


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=19000, y=2000)           # at the station (NPCs do not attack)
    pr.d['pilot'].update(credits=800, uridium=2)
    pr.d['ammunition']['ammunition_laser_lcb-10'] = 5485
    pr.d['ammunition']['ammunition_laser_mcb-25'] = 0
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    hangar = s.shop.hangar_id
    try:
        w = s.world
        assert wait_for(lambda: w.near_assets is not None)       # the world's first step (station messages) must not mix into the replies
        # when a CPU is fitted/removed its item on the shortcut bar is refreshed (live test H21: JP-01 was not visible when fitted)
        def mv(iid, src, dst):
            i_ = len(sock.msgs)
            req('HangarShipMoveItemsRequest', items=[float(iid)], source=src, hangarId=pr.ship()['hangarId'], destination=dst,
                droneId=0, index=0, configId=int(pr.ship()['active_config']), slotSet='')
            return {f['menuItemId']: f for t, n, f in sock.since(i_) if n == 'MenuItemStatusCommand'}
        jp, cl = 'equipment_extra_cpu_jp', 'equipment_extra_cpu_cl04k'
        assert pr.menu_status(jp)['visible'] and not pr.menu_status(cl)['visible']
        s.shop.reward('equipment_extra_cpu_cl04k-xs', 1)                       # slots full: to the inventory
        jp_id, cl_id = (next(int(k) for k, v in pr.d['items'].items() if v == l)
                        for l in ('equipment_extra_cpu_jp-01', 'equipment_extra_cpu_cl04k-xs'))
        st = mv(jp_id, 'ship', 'inventory')
        assert jp in st and not st[jp]['visible'] and cl not in st, st.keys()
        st = mv(cl_id, 'inventory', 'ship')
        assert st[cl]['visible'] and st[cl]['iconLootId'] == 'equipment_extra_cpu_cl04k-xs' and jp not in st, st.keys()
        assert not [m for m in s.shop.apply_stats() if m[0] == 'MenuItemStatusCommand']      # not re-sent when unchanged
        mv(cl_id, 'ship', 'inventory')
        hm = 'equipment_extra_hmd-07'                                           # HM-7: its icon changes at once on fit/remove (no map refresh needed)
        s.shop.reward(hm, 1)                                                  # fitted into an empty slot
        hm_id = next(int(k) for k, v in pr.d['items'].items() if v == hm)
        assert pr.menu_status(hm)['visible']
        mv(hm_id, 'ship', 'inventory')                                          # HM-7 can be used in the inventory even when not fitted (official game)
        assert pr.menu_status(hm)['visible'] and pr.menu_status(hm)['activatable']
        mv(hm_id, 'inventory', 'ship')
        assert pr.menu_status(hm)['visible'] and pr.menu_status(hm)['activatable']
        mv(hm_id, 'ship', 'inventory')
        # Settings > Gameplay: if "Auto-equip new items" is off the reward is not fitted into an empty slot (the client patch sends "AEQ|0/1")
        req('LegacyModule', message='AEQ|0')
        assert pr.d['auto_equip'] is False
        s.shop.reward(hm, 1)
        assert not any(pr.d['items'].get(str(i)) == hm for i in pr.config().get('extra', [])), pr.config().get('extra')
        req('LegacyModule', message='AEQ|1')
        assert pr.d['auto_equip'] is True
        # AJP-01: the space map's jump panel opens/closes with CPUInitializationCommand (live test H23)
        msgs = s.shop.reward('equipment_extra_cpu_ajp-01', 1)                  # fitted into an empty slot
        assert [f['advancedJumpCPUEquipped'] for n, f in msgs if n == 'CPUInitializationCommand'] == [True], [n for n, f in msgs]
        ajp_id = next(int(k) for k, v in pr.d['items'].items() if v == 'equipment_extra_cpu_ajp-01')
        i = len(sock.msgs)
        mv(ajp_id, 'ship', 'inventory')
        assert [f['advancedJumpCPUEquipped'] for t, n, f in sock.since(i) if n == 'CPUInitializationCommand'] == [False]
        assert mv(jp_id, 'inventory', 'ship')[jp]['visible']
        # hangar before the shop opens: first the ship list (the client's hangar grid looks at it), then the hangar
        i = len(sock.msgs)
        req('HangarListRequest')
        assert sock.names(i) == ['ShopItemListCommand', 'HangarShipsCommand'] and sock.first(i, 'ShopItemListCommand')['category'] == 'ship'
        # shop list: maxAmount = the number the money affords (recording: 800 C -> LCB-10 80, 2 U -> MCB-25 4, SBL-100 -1)
        i = len(sock.msgs)
        req('ShopItemListRequest', category='ammunition')
        items = {it['lootId']: it for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        assert (items['ammunition_laser_lcb-10']['maxAmount'], items['ammunition_laser_mcb-25']['maxAmount'],
                items['ammunition_laser_sbl-100']['maxAmount']) == (80, 4, -1)

        # ammunition purchase: the order in the recording (LCB-10 x1 -> 790 C, 5486 pieces)
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='ammunition_laser_lcb-10', category='ammunition', level='1', buyCategory='battery', amount=1,
            action='purchase', petName='')
        # the world loop's messages that may interleave are filtered (station proximity; under load, in parallel tests)
        seq = [n for n in sock.names(i) if n not in ('MenuItemStatusCommand', 'MapAssetActionAvailableCommand')]
        assert seq == ['LegacyModule', 'InventoryItemUpdatedCommand', 'InventoryItemUpdatedCommand', 'InventoryItemUpdatedCommand',
                       'LegacyModule', 'ShopItemBuyCommand', 'ShopItemListCommand'], seq      # no InventoryItemPack while the hangar is closed (PR #57)
        leg = [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        assert leg == ['0|A|C|790|2', '0|LM|ST|BAT|ammunition_laser_lcb-10|1'], leg
        inv = [f['item'] for t, n, f in sock.since(i) if n == 'InventoryItemUpdatedCommand']
        assert [(x['lootId'], x['amount']) for x in inv] == [('currency_uridium', 2), ('currency_credits', 790), ('ammunition_laser_lcb-10', 5486)], inv
        buy = sock.first(i, 'ShopItemBuyCommand')
        assert buy['resultId'] == 1 and buy['realBuyAmount'] == 1 and buy['canEquipItemId'] == [] and buy['allowAutoEquip'] == 0, buy
        items = {it['lootId']: it for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        assert items['ammunition_laser_lcb-10']['maxAmount'] == 79
        st = [f for t, n, f in sock.since(i) if n == 'MenuItemStatusCommand' and f['menuItemId'] == 'ammunition_laser_lcb-10']
        assert st and st[-1]['counterValue'] == 5486, st
        assert any(f['menuItemId'].startswith('buy_') for t, n, f in sock.since(i) if n == 'MenuItemStatusCommand')

        # with uridium: 1 of the 0.5 U MCB-25 -> 1 U (recording: 0|A|C|790|1), the first piece -> RefreshSelectedUICategoryCommand
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='ammunition_laser_mcb-25', category='ammunition', level='1', buyCategory='battery', amount=1,
            action='purchase', petName='')
        assert '0|A|C|790|1' in [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        assert 'RefreshSelectedUICategoryCommand' in sock.names(i) and pr.ammo('ammunition_laser_mcb-25') == 1

        # not enough money: LF-2 (5,000 U) -> resultId 0, error text, balance the same
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='equipment_weapon_laser_lf-2', category='laser', level='1', buyCategory='laser', amount=1,
            action='purchase', petName='')
        buy = sock.first(i, 'ShopItemBuyCommand')
        assert sock.names(i) == ['ShopItemBuyCommand'] and buy['resultId'] == 0, sock.names(i)
        assert key(buy['errorMessage']) == 'not_enough_uridium', buy['errorMessage']
        assert buy['errorMessage']['_'] == 'BaseStackCommand'      # another class is an InvalidCastException in the client -> the connection drops
        assert pr.d['pilot']['uridium'] == 1

        # equipment purchase: LF-1 (10,000 C) -> to the inventory, an empty slot exists -> the "auto-equip" question
        pr.d['pilot']['credits'] = 100000
        # the hangar is open: the hangar grid's pack goes (with the hangar closed it does not, PR #57)
        for bar in pr.d.get('ui', {}).get('featureBars', []):
            for it in bar.get('featureBarItems', []):
                if it.get('itemId') == 'hangar':
                    it['maximized'] = True
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='equipment_weapon_laser_lf-1', category='laser', level='1', buyCategory='laser', amount=1,
            action='purchase', petName='')
        buy = sock.first(i, 'ShopItemBuyCommand')
        new = int(buy['canEquipItemId'][0])
        assert buy['resultId'] == 1 and buy['hintEquipTo'] == 'hint_equip_to_ship' and buy['allowAutoEquip'] == 1, buy
        assert buy['emptySlotCount'] == 3 and buy['configId'] == 1 and buy['hangarId'] == hangar, buy
        names = sock.names(i)                  # after the question comes the list: the client hides the purchase window when the list arrives
        assert names.index('ShopItemListCommand') < names.index('ShopItemBuyCommand'), names
        assert pr.d['items'][str(new)] == 'equipment_weapon_laser_lf-1' and pr.d['pilot']['credits'] == 90000
        assert '0|LM|ST|LOT|equipment_weapon_laser_lf-1|1' in [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        pack = sock.first(i, 'InventoryItemPack')['items'][0]
        assert (pack['itemid'], pack['hangarId'], pack['lootType']) == (new, 0, 'net.bigpoint.darkorbit.asset.weapon.LaserType'), pack

        # the client's confirmation: inventory -> ship (UIShopSystem.SendHangarShipMoveItemsRequest)
        i = len(sock.msgs)
        req('HangarShipMoveItemsRequest', items=[float(new)], source='inventory', hangarId=hangar, destination='ship', droneId=0, index=0,
            configId=1, slotSet='')
        assert sock.names(i)[0] == 'HangarShipMoveItemsCommand' and sock.first(i, 'HangarShipMoveItemsCommand')['result'] == 1
        upd = sock.first(i, 'InventoryItemUpdatedCommand')['item']
        assert (upd['itemId'], upd['hangarId']) == (new, hangar), upd
        cfg = sock.first(i, 'HangarShipEquipmentCommand')['shipConfigs']
        assert new in cfg[0]['laser'] and new not in cfg[1]['laser'] and cfg[0]['active'], cfg
        assert sock.first(i, 'ShipExtensionsCommand') == {'userId': pr.user_id, 'extensionStage': 2}
        assert pr.d['equipment']['laser'] == ['equipment_weapon_laser_lf-1'] * 2 and len(w.lasers()) == 2

        # speed generator: G3N-1010 (+2) -> 350 -> 352 (in game 294 -> 296)
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='equipment_generator_speed_g3n-1010', category='generator', level='1', buyCategory='generator',
            amount=1, action='purchase', petName='')
        width = int(sock.first(i, 'ShopItemBuyCommand')['canEquipItemId'][0])
        i = len(sock.msgs)
        req('HangarShipMoveItemsRequest', items=[float(width)], source='inventory', hangarId=hangar, destination='ship', droneId=0, index=0,
            configId=1, slotSet='')
        assert sock.first(i, 'AttributeShipSpeedUpdateCommand') == {'newSpeed': 296, 'displaySpeed': 352}
        assert pr.d['ship']['speed'] == 296

        # shield generator: SG3N-A01 (1,000 shield, 40% absorption) -> shield update, fills outside combat
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='equipment_generator_shield_sg3n-a01', category='generator', level='1', buyCategory='generator',
            amount=1, action='purchase', petName='')
        sg = int(sock.first(i, 'ShopItemBuyCommand')['canEquipItemId'][0])
        w.last_hurt = time.time()                              # so refilling does not start while fitting (S4: last_combat also blocks fitting; last_hurt cuts the refill): under load the world loop could interleave and fill the shield
        i = len(sock.msgs)                                     # from 0 (it occasionally failed in a parallel run)
        req('HangarShipMoveItemsRequest', items=[float(sg)], source='inventory', hangarId=hangar, destination='ship', droneId=0, index=0,
            configId=1, slotSet='')
        assert sock.first(i, 'AttributeShieldUpdateCommand') == {'shieldNow': 0, 'shieldMax': 1000}
        assert abs(pr.d['shield_absorb'] - 0.4) < 1e-9
        w.last_hurt = time.time() - 20                         # the shield refill starts 15 s after the last combat
        assert wait_for(lambda: any(n == 'AttributeShieldUpdateCommand' and f['shieldNow'] > 0 for t, n, f in sock.since(i)), 3)

        # removing: ship -> inventory
        i = len(sock.msgs)
        req('HangarShipMoveItemsRequest', items=[float(new)], source='ship', hangarId=hangar, destination='inventory', droneId=0, index=0,
            configId=1, slotSet='')
        upd = sock.first(i, 'InventoryItemUpdatedCommand')['item']
        assert upd['hangarId'] == 0 and pr.d['equipment']['laser'] == ['equipment_weapon_laser_lf-1']
        assert sock.first(i, 'ShipExtensionsCommand')['extensionStage'] == 1

        # full slot: 4 laser slots (Liberator) -> the 5th laser cannot be fitted
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='equipment_weapon_laser_lf-1', category='laser', level='1', buyCategory='laser', amount=4,
            action='purchase', petName='')
        buy = sock.first(i, 'ShopItemBuyCommand')
        assert buy['realBuyAmount'] == 4 and len(buy['canEquipItemId']) == 3, buy
        lasers = [int(k) for k, v in pr.d['items'].items() if v == 'equipment_weapon_laser_lf-1' and int(k) not in pr.config(1)['laser']]
        i = len(sock.msgs)
        req('HangarShipMoveItemsRequest', items=[float(x) for x in lasers], source='inventory', hangarId=hangar, destination='ship',
            droneId=0, index=0, configId=1, slotSet='')
        mv = sock.first(i, 'HangarShipMoveItemsCommand')
        assert mv['result'] == 1 and len(pr.config(1)['laser']) == 4, (mv, pr.config(1))
        i = len(sock.msgs)
        spare = next(x for x in lasers if x not in pr.config(1)['laser'])
        req('HangarShipMoveItemsRequest', items=[float(spare)], source='inventory', hangarId=hangar, destination='ship', droneId=0, index=0,
            configId=1, slotSet='')
        mv = sock.first(i, 'HangarShipMoveItemsCommand')
        assert mv['result'] == 0 and key(mv['errorMessage']) == 'error_can_not_equip_to_slot', mv
        # the 2nd config is separate: does not change the active config
        req('HangarShipMoveItemsRequest', items=[float(spare)], source='inventory', hangarId=hangar, destination='ship', droneId=0, index=0,
            configId=2, slotSet='')
        assert spare in pr.config(2)['laser'] and len(pr.d['equipment']['laser']) == 4

        # "Payment" items with uridium: price in the list, the package contents to the inventory; a package without contents is rejected
        i = len(sock.msgs)
        req('ShopItemListRequest', category='laser')
        osl = next(it for it in sock.first(i, 'ShopItemListCommand')['itemList'] if it['lootId'] == 'package_event-deal-laser-osl')
        u = -(-shop.PRICE['package_event-deal-laser-osl']['price'] * 95 // 100)   # market balance (data/prices.json), Premium -5%
        assert (osl['currency'], osl['price'], osl['cost'], osl['isPaymentItem']) == ('real', [float(u)], '{:,} U.'.format(u), 0), osl
        pr.d['pilot']['uridium'] = u + 10000
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='package_event-deal-laser-osl', category='laser', level='1', buyCategory='laser', amount=1,
            action='purchase', petName='')
        buy = sock.first(i, 'ShopItemBuyCommand')
        assert buy['resultId'] == 1 and pr.d['pilot']['uridium'] == 10000, buy
        os_l = [int(k) for k, v in pr.d['items'].items() if v == 'equipment_weapon_laser_os-l']
        assert len(os_l) == 1 and buy['canEquipItemId'] == [] and buy['emptySlotCount'] == 0, (os_l, buy)   # laser slots full
        assert '0|LM|ST|LOT|equipment_weapon_laser_os-l|1' in [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='package_dd-rb-02', category='customization', level='1', buyCategory='customization', amount=1,
            action='purchase', petName='')
        buy = sock.first(i, 'ShopItemBuyCommand')
        assert buy['resultId'] == 0 and key(buy['errorMessage']) == 'shop_item_not_found' and pr.d['pilot']['uridium'] == 10000

        # hangar screens from the profile
        i = len(sock.msgs)
        req('HangarListRequest')
        assert sock.names(i)[0] == 'HangarShipsCommand', sock.names(i)[:2]     # the ship list had already been sent in the shop
        req('HangarShipEquipmentRequest', shipId=s.shop.ship_id)
        req('HangarShipDetailRequest', shipId=s.shop.ship_id)
        inv = {it['itemid']: it for it in sock.first(i, 'HangarShipsCommand')['items'][0]['items']}
        assert inv[spare]['hangarId'] == hangar and inv[sg]['hangarId'] == hangar, inv[spare]
        assert inv[98780933]['itemCount'] == pr.ammo('ammunition_laser_lcb-10'), inv[98780933]
        assert not any(it['lootId'] == 'resource_collectable_golden-candy-corn' for it in inv.values())   # not the recorded account's item
        eqc = sock.first(i, 'HangarShipEquipmentCommand')
        assert eqc['shipConfigs'][0]['laser'] == pr.config(1)['laser'] and eqc['shipConfigs'][1]['laser'] == pr.config(2)['laser']
        det = sock.first(i, 'HangarShipDetailCommand')
        assert (det['laserCount'], det['maxSpeed'], det['speedGenerators'], det['shieldGenerators']) == (4, 352, 3, 1), det

        # quick purchase: buy_ammunition_laser_lcb-10 (1,000 pieces, 10,000 C)
        c0, a0 = pr.d['pilot']['credits'], pr.ammo('ammunition_laser_lcb-10')
        # tooltip at login by money (the template had the recorded account's "ttip_currency_missing" row; live K7)
        st = next(f for n, f in s.shop.login_msgs() if n == 'MenuItemStatusCommand' and f['menuItemId'] == 'buy_ammunition_laser_lcb-10')
        assert c0 >= 10000 and st['activatable'] and 'ttip_currency_missing' not in [l['baseKey'] for l in st['toolTipItemBar']['commandList']]
        i = len(sock.msgs)
        req('MenuActionRequest', actionType=0, sourceType=0, menuItemId='buy_ammunition_laser_lcb-10')   # a single click on the item bar: no reply (recording)
        assert sock.names(i) == [] and pr.d['pilot']['credits'] == c0
        req('MenuActionRequest', actionType=1, sourceType=1, menuItemId='buy_ammunition_laser_lcb-10')   # shortcut bar / double click
        assert pr.d['pilot']['credits'] == c0 - 10000 and pr.ammo('ammunition_laser_lcb-10') == a0 + 1000
        assert 'ShopItemBuyCommand' not in sock.names(i) and 'InventoryItemPack' in sock.names(i)
        # if money is not enough nothing happens (no reply, as in the recording)
        pr.d['pilot']['credits'] = 5
        i = len(sock.msgs)
        req('MenuActionRequest', actionType=1, sourceType=1, menuItemId='buy_ammunition_laser_lcb-10')
        assert sock.names(i) == [] and pr.d['pilot']['credits'] == 5
        st = s.shop.quick_buy_status('buy_ammunition_laser_lcb-10')
        assert st['activatable'] is False and st['toolTipSlotBar']['commandList'][-1]['baseKey'] == 'ttip_currency_missing'
        tips = [l['baseKey'] for l in st['toolTipItemBar']['commandList']]               # E9 (MSJ-14): the row in the recording
        assert tips[-2:] == ['ttip_quick_buy_itembar', 'ttip_currency_missing'], tips
        assert 'ttip_quick_buy_itembar' not in [l['baseKey'] for l in st['toolTipSlotBar']['commandList']]

        # shortcut bar: from the item bar to a slot; the reply is MenuInitializationCommand with the new slots (as in the recording); moving within the bar;
        # the same item may be in several slots (the client does not delete the old copy either, H83); the layout at login too
        slots = lambda m: {x['slotId']: x['menuItemId'] for x in m['slotBars'][0]['slots']}
        bar = dict(slotBarIdTo='standardSlotBar')
        i = len(sock.msgs)
        req('SlotBarConfigSetRequest', slotIdTo=4, menuItemId='ammunition_laser_ucb-100', slotBarIdFrom='', slotIdFrom=10, **bar)
        sl = slots(sock.first(i, 'MenuInitializationCommand'))
        assert sl[4] == 'ammunition_laser_ucb-100' and sl[1] == 'ammunition_laser_lcb-10', sl
        i = len(sock.msgs)
        req('SlotBarConfigSetRequest', slotIdTo=1, menuItemId='ammunition_laser_ucb-100', slotBarIdFrom='standardSlotBar', slotIdFrom=4,
            **bar)
        sl = slots(sock.first(i, 'MenuInitializationCommand'))
        assert sl[1] == 'ammunition_laser_ucb-100' and sl[4] == 'ammunition_laser_lcb-10', sl
        i = len(sock.msgs)
        req('SlotBarConfigSetRequest', slotIdTo=6, menuItemId='ammunition_laser_ucb-100', slotBarIdFrom='', slotIdFrom=3, **bar)
        sl = slots(sock.first(i, 'MenuInitializationCommand'))
        assert sl[6] == sl[1] == 'ammunition_laser_ucb-100', sl
        assert slots(dict(game.login_batch('ready'))['MenuInitializationCommand']) == sl
        # premium bars (everyone is premium): premiumSlotBar and proActionBar also come at login (otherwise the Pro Action Bar did not open,
        # H81); offset 0,0 -> the client uses the percentage position; an item is put on the Pro Action Bar, stays at login
        menu = dict(game.login_batch('ready'))['MenuInitializationCommand']
        P.decode_message(P.encode_message('MenuInitializationCommand', menu))
        ids = {b['slotBarId']: b for b in menu['slotBars']}
        assert set(ids) == {'standardSlotBar', 'premiumSlotBar', 'proActionBar'}, list(ids)
        assert all(ids[b]['visible'] and ids[b]['slotBarPosition'].endswith('|0,0') for b in ('premiumSlotBar', 'proActionBar'))
        i = len(sock.msgs)
        req('SlotBarConfigSetRequest', slotIdTo=2, menuItemId='ammunition_rocket_r-310', slotBarIdFrom='', slotIdFrom=1,
            slotBarIdTo='proActionBar')
        pro = next(b for b in sock.first(i, 'MenuInitializationCommand')['slotBars'] if b['slotBarId'] == 'proActionBar')
        assert [(x['slotId'], x['menuItemId']) for x in pro['slots']] == [(2, 'ammunition_rocket_r-310')], pro
        menu = dict(game.login_batch('ready'))['MenuInitializationCommand']
        assert [b['slotBarId'] for b in menu['slotBars']].count('proActionBar') == 1 and slots(menu) == sl
        assert next(b for b in menu['slotBars'] if b['slotBarId'] == 'proActionBar')['slots'] == pro['slots']
        # a single click on the item bar (SELECT) selects the ammunition, does not start an attack; the shortcut bar (ACTIVATE) also selects
        pr.d['ammunition']['ammunition_laser_ucb-100'] = 100
        pr.d['ammunition']['ammunition_laser_mcb-25'] = 100
        i = len(sock.msgs)
        req('MenuActionRequest', actionType=0, sourceType=0, menuItemId='ammunition_laser_mcb-25')
        assert pr.d['selected']['laser'] == 'ammunition_laser_mcb-25' and 'AttackLaserRunCommand' not in sock.names(i)
        i = len(sock.msgs)
        req('MenuActionRequest', actionType=1, sourceType=1, menuItemId='ammunition_laser_ucb-100')
        assert pr.d['selected']['laser'] == 'ammunition_laser_ucb-100'
        st = {f['menuItemId']: f['selected'] for t, n, f in sock.msgs[i:] if n == 'MenuItemStatusCommand'}
        assert st.get('ammunition_laser_ucb-100') is True, st

        # re-login: the speed template and the ship from the profile
        hz = dict(game.login_batch('ready'))['AttributeShipSpeedUpdateCommand']
        assert (hz['newSpeed'], hz['displaySpeed']) == (296, 352), hz
        si = dict(game.login_batch('entry'))['ShipInitializationCommand']
        assert (si['speed'], si['shieldMax'], si['expansionStage']) == (296, 1000, 1), si     # as in the recording, stays 1
        s.shop.inst_sent = s.shop.disc_sent = None          # a new login is a new Session and Shop: nothing sent yet in this session
        lm = [m for m in s.shop.login_msgs() if m[0] not in ('InventoryItemUpdatedCommand', 'MenuItemStatusCommand')]
        assert [m for m in lm if m[0] != 'UserInventoryModule'] == [('ShipExtensionsCommand', {'userId': pr.user_id, 'extensionStage': 3})]
        assert [m[1]['activePremiumDiscount'] for m in lm if m[0] == 'UserInventoryModule'] == [5]      # Premium (everyone): uridium items -5%
        # a map change in the same session with the same items and discounts: neither the instances nor the discount module go again (PR #57)
        n_all = len(s.shop.count_msgs())
        again = s.shop.login_msgs()
        assert not [m for m in again if m[0] == 'UserInventoryModule'], again
        assert len([m for m in again if m[0] == 'InventoryItemUpdatedCommand']) < n_all

        # config clearing (live trial: the request was not processed): the active config's ship slots go to the inventory, success resultId 1
        sid = pr.d['active_ship']
        cid = str(pr.ship()['active_config'])
        before = [i for lst in pr.config(cid, sid).values() for i in lst]
        assert before
        i = len(sock.msgs)
        req('HangarShipClearConfigRequest', wipe=False, configId=int(cid), shipId=int(sid))
        assert sock.first(i, 'HangarShipClearConfigCommand') == {'resultId': 1, 'errorMessage': None}
        assert not any(pr.config(cid, sid).values()), pr.config(cid, sid)        # the other config is not touched
        # config save / load (the client's "Save" and "Load" buttons): the saved one is fitted back, a sold item is "not found"
        req('HangarShipLoadConfigRequest', shipId=int(sid))                      # fails when there is no record
        assert [f['resultId'] for t, n, f in sock.msgs[i:] if n == 'HangarShipLoadConfigCommand'] == [0]
        req('HangarShipMoveItemsRequest', items=before, source='inventory', hangarId=pr.ship()['hangarId'],
            destination='ship', droneId=0, index=0, configId=int(cid), slotSet='')
        req('HangarShipSaveConfigRequest', shipId=int(sid))
        assert pr.ship(sid)['saved_config'][cid] == pr.config(cid, sid)
        req('HangarShipClearConfigRequest', wipe=False, configId=int(cid), shipId=int(sid))
        assert not any(pr.config(cid, sid).values())
        j = len(sock.msgs)
        req('HangarShipLoadConfigRequest', shipId=int(sid))
        lc = [f for t, n, f in sock.msgs[j:] if n == 'HangarShipLoadConfigCommand'][0]
        assert lc['resultId'] == 1 and lc['description']['enumBaseKey'] == shop.BASEKEY['popup_load_success_description']
        assert sorted(i_ for lst in pr.config(cid, sid).values() for i_ in lst) == sorted(pr.ship(sid)['saved_config'][cid]
                                                                                   .get('laser', []) + [x for s_, l_ in pr.ship(sid)['saved_config'][cid].items() if s_ != 'laser' for x in l_])
        # transfer: those in the source go to the target, the source is empty; if the target's slots are not enough it fails
        s.shop.reward('ship_goliath', 1)
        gid = next(k for k, x in pr.d['ships'].items() if x['lootId'] == 'ship_goliath')
        j = len(sock.msgs)
        req('HangarShipImportConfigRequest', originShipId=int(sid), targetShipId=int(gid))
        icon = [f for t, n, f in sock.msgs[j:] if n == 'HangarShipImportConfigCommand'][0]
        assert icon['resultId'] == 1 and icon['shipId'] == int(gid)
        assert not any(pr.config(cid, sid).values()) and any(pr.config(cid, gid).values())
        # favourite
        req('HangarShipFavouriteRequest', favourite=True, shipId=int(sid))
        assert [f['resultId'] for t, n, f in sock.msgs[i:] if n == 'HangarShipFavouriteCommand'] == [1] and pr.ship(sid)['favorite'] is True
    finally:
        if s.world:
            s.world.stop()
    print('OK: ammunition and equipment purchase, not enough money, fit question, fitting/removing in the hangar, full slot, two configs, '
          'speed/shield, inventory, quick purchase (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
