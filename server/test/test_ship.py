"""Ship test (no client, session level): buying ships (one by one and by package), the one-ship-of-each-kind rule, the hangar list,
fitting equipment to another ship, changing ships outside and inside a station, reloading with the new ship, the config 1/2 switch,
getting and wearing a design, hiding the session key in the log. Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_ship.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_ship_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import shop                 # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

SESSION = 'session-key-1234567890'


def key_name(m):
    """BaseStackCommand -> the client's BaseKey name."""
    assert m['_'] == 'BaseStackCommand', m
    return next(k for k, v in shop.BASEKEY.items() if v == m['enumBaseKey'])


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def since(self, i):
        return self.msgs[i:]

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.d['position'].update(mapId=5, x=18500, y=2000)           # the 2-1 station
    pr.d['pilot'].update(credits=100000, uridium=400000)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))

    def shown(i, w):
        """Whether the NPCs shown and not removed since i are the same as the ones the client knows (w.visible) (under the world lock)."""
        with w.lock:
            made = {f['userId'] for t, n, f in sock.msgs[i:] if n == 'ShipCreateCommand' and f.get('npc')}
            gone = {f['userId'] for t, n, f in sock.msgs[i:] if n == 'ShipRemoveCommand'}
            return made - gone == w.visible
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    buy = lambda loot, cat='ship': req('ShopItemBuyRequest', lootId=loot, category=cat, level='1', buyCategory=cat, amount=1,
                                       action='purchase', petName='')
    req('VersionRequest', version='x')
    req('LoginRequest', userID=pr.user_id, sessionID=SESSION, version='x', instanceId=0, lang='tr')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    lib = s.shop.ship_id
    lib_hangar = s.shop.hangar_id
    try:
        w = s.world
        # no real-money shopping windows at login; the Command Center does not open by itself
        assert 'EventPaymentActorCommand' not in sock.names() and 'DisplayOfferCommand' not in sock.names()
        i = len(sock.msgs)
        req('CommandCenterGetDontShowRequest')
        assert sock.first(i, 'CommandCenterDontShowInfoCommand') == {'inspected': True}, sock.names(i)
        # buying a ship: Goliath 50,000 U; the same one cannot be bought a second time (the game's rule)
        i = len(sock.msgs)
        buy('ship_goliath')
        b = sock.first(i, 'ShopItemBuyCommand')
        assert b['resultId'] == 1 and pr.d['pilot']['uridium'] == 350000, b
        assert '0|LM|ST|LOT|ship_goliath|1' in [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        gol = next(int(k) for k, v in pr.d['ships'].items() if v['lootId'] == 'ship_goliath')
        assert gol != lib and pr.ship(gol)['hangarId'] != lib_hangar
        i = len(sock.msgs)
        buy('ship_goliath')
        b = sock.first(i, 'ShopItemBuyCommand')
        assert b['resultId'] == 0 and key_name(b['errorMessage']) == 'items_shop_error_ship_contains_ship'
        assert pr.d['pilot']['uridium'] == 350000
        # package: Yamato + Defcom (market balance, data/prices.json); Phoenix 0 C
        buy('package_s-os-01')
        buy('ship_phoenix')
        assert sorted(v['lootId'] for v in pr.d['ships'].values()) == ['ship_defcom', 'ship_goliath', 'ship_liberator', 'ship_phoenix', 'ship_yamato']
        assert pr.d['pilot']['uridium'] == 350000 - shop.PRICE['package_s-os-01']['price'] and pr.d['pilot']['credits'] == 100000

        # hangar list: 5 ships, Liberator active; Goliath's equipment and info screen
        i = len(sock.msgs)
        req('HangarListRequest')
        dmg = sock.first(i, 'HangarShipsCommand')
        assert len(dmg['ships']) == 5 and len(dmg['allDesignPack']) == 5
        assert [x['lootId'] for x in dmg['ships'] if x['isActive']] == ['ship_liberator']
        req('HangarShipEquipmentRequest', shipId=gol)
        eq = sock.first(i, 'HangarShipEquipmentCommand')
        assert (eq['shipId'], eq['lootId'], eq['hangarId'], eq['extrasSlotsSize1']) == (gol, 'ship_goliath', pr.ship(gol)['hangarId'], 3), eq
        assert all(c['laser'] == [] for c in eq['shipConfigs'])
        req('HangarShipDetailRequest', shipId=gol)
        det = sock.first(i, 'HangarShipDetailCommand')
        assert (det['maxHp'], det['isActive'], det['laserCount'], det['maxSpeed']) == (356000, False, 0, 300), det

        # a laser for the Goliath: the new LF-1 is fitted; the LF-1 fitted on the Liberator cannot be fitted to another ship at the same time
        buy('equipment_weapon_laser_lf-1', 'laser')
        new_lf1 = max(int(k) for k, v in pr.d['items'].items() if v == 'equipment_weapon_laser_lf-1')
        gh = pr.ship(gol)['hangarId']
        i = len(sock.msgs)
        req('HangarShipMoveItemsRequest', items=[float(new_lf1), 98780928.0], source='inventory', hangarId=gh, destination='ship',
            droneId=0, index=0, configId=1, slotSet='lasers')
        assert pr.config(1, gol)['laser'] == [new_lf1] and 98780928 in pr.config(1, lib)['laser']
        upd = sock.first(i, 'InventoryItemUpdatedCommand')['item']
        assert (upd['itemId'], upd['hangarId']) == (new_lf1, gh), upd
        assert 'AttributeShipSpeedUpdateCommand' not in sock.names(i)          # the active ship did not change
        assert pr.d['equipment']['laser'] == ['equipment_weapon_laser_lf-1'] and pr.d['ship']['typeId'] == 'ship_liberator'

        # the ship does not change outside a station
        w.hero = world.Mover(9000, 7000)
        i = len(sock.msgs)
        req('HangarShipActivateShipRequest', shipId=gol)
        a = sock.first(i, 'HangarShipActivateShipCommand')
        assert a['result'] == 0 and key_name(a['errorMessage']) == 'info_text_switch_hangar_station_only' and pr.d['active_ship'] == str(lib)
        # in the station: Goliath active, reload with the new ship
        w.hero = world.Mover(18500, 2000)
        pr.set_hull(hp=100000)
        i = len(sock.msgs)
        req('HangarShipActivateShipRequest', shipId=gol)
        a = sock.first(i, 'HangarShipActivateShipCommand')
        assert a['result'] == 1 and a['currentShipLootId'] == 'ship_goliath' and a['successMessage']['_'] == 'BaseStackCommand', a
        si = sock.first(i, 'ShipInitializationCommand')
        assert (si['typeId'], si['hitMax'], si['hitPoints'], si['speed']) == ('ship_goliath', 356000, 356000, 300 - 56), si
        assert w.reload_pending and pr.ship(lib)['hull']['hitPoints'] == 100000
        assert sock.names(i).count('AssetCreateCommand') == 23      # the station and turrets again (refreshMap clears the map)
        assert pr.d['equipment']['laser'] == ['equipment_weapon_laser_lf-1'] and pr.d['equipment']['generators'] == []
        i = len(sock.msgs)
        req('ReadyRequest', readyTypeStr='', readyType=1)
        assert not w.reload_pending and shown(i, w)
        # re-login is with the Goliath too
        assert dict(game.login_batch('entry'))['ShipInitializationCommand']['typeId'] == 'ship_goliath'
        # return to the Liberator: the damaged hull is kept
        req('HangarShipActivateShipRequest', shipId=lib)
        assert pr.d['ship']['typeId'] == 'ship_liberator' and pr.d['ship']['hitPoints'] == 100000 and pr.d['ship']['speed'] == 294
        req('ReadyRequest', readyTypeStr='', readyType=1)

        # config switch: Liberator config 2 is one G3N-7900 short -> speed 340; when switched back 350
        pr.config(2, lib)['generators'] = [98780931]
        i = len(sock.msgs)
        req('LegacyModule', message='S|CFG|2|%d|%s' % (pr.user_id, SESSION))
        # the world loop's proximity messages (station objects, beacon) may interleave after the reload: filtered out of the sequence
        seq = [n for n in sock.names(i) if n not in ('MapAssetActionAvailableCommand', 'BeaconCommand', 'QuestGiversAvailableCommand')]
        assert seq[:3] == ['RefreshSelectedUICategoryCommand', 'ShipExtensionsCommand', 'HitpointInfoCommand'], seq
        legs = [f['message'] for t, n, f in sock.since(i) if n == 'LegacyModule']
        assert legs == ['0|n|e|%d|0|0' % pr.user_id, '0|n|INV|%d|0' % pr.user_id, '0|S|CFG|2'], legs
        assert sock.first(i, 'AttributeShipSpeedUpdateCommand') == {'newSpeed': 284, 'displaySpeed': 340}
        assert sock.first(i, 'AttributeSkillShieldUpdateCommand') == {'shieldSkillId': 0, 'minSkinShieldTwinkle': 10, 'maxSkinShieldTwinkle': 100}
        assert pr.active_config == 2 and pr.d['equipment']['generators'] == ['equipment_generator_speed_g3n-7900']
        assert dict((n, f) for n, f in game.login_batch('entry') if n == 'LegacyModule' and f['message'].startswith('0|S|CFG|')) \
            == {'LegacyModule': {'_m': 'LegacyModule', 'message': '0|S|CFG|2'}}
        i = len(sock.msgs)
        s.shop.last_config = 0                         # the 5 s wait between config switches (test_session.py)
        req('LegacyModule', message='S|CFG|1|%d|%s' % (pr.user_id, SESSION))
        assert sock.first(i, 'AttributeShipSpeedUpdateCommand') == {'newSpeed': 294, 'displaySpeed': 350} and pr.active_config == 1
        # a fit request to config 2: the active config 1 does not change
        req('HangarShipMoveItemsRequest', items=[98780932.0], source='inventory', hangarId=lib_hangar, destination='ship',
            droneId=0, index=0, configId=2, slotSet='generators')
        assert pr.config(2, lib)['generators'] == [98780931, 98780932] and len(pr.d['equipment']['generators']) == 2

        # designs: Goliath Amber (40,000 U); the same cannot be bought a second time; the design of a ship not owned cannot be bought
        pr.d['pilot']['uridium'] = 100000
        i = len(sock.msgs)
        buy('ship_goliath_design_amber', 'shipdesign')
        b = sock.first(i, 'ShopItemBuyCommand')
        assert b['resultId'] == 1 and pr.d['pilot']['uridium'] == 60000, b
        assert sock.first(i, 'ShipDesignAddedCommand') == {'lootId': 'ship_goliath_design_amber'}
        assert pr.ship(gol)['designs'] == ['ship_goliath_design_amber']
        for loot, key in (('ship_goliath_design_amber', 'items_design_already_in_use'), ('ship_venom_design_venom-frost', 'dse_ship_not_exist'),
                          ('ship_g-champion_design_g-champion-turkey', 'dse_ship_not_exist')):
            i = len(sock.msgs)
            buy(loot, 'shipdesign')
            b = sock.first(i, 'ShopItemBuyCommand')
            assert b['resultId'] == 0 and key_name(b['errorMessage']) == key, (loot, b)
        assert pr.d['pilot']['uridium'] == 60000
        # hangar: Goliath + Amber in the design menu; changing on a non-active ship does not reload
        i = len(sock.msgs)
        req('HangarListRequest')
        packs = dict(zip([x['shipId'] for x in sock.first(i, 'HangarShipsCommand')['ships']],
                         [p['designList'] for p in sock.first(i, 'HangarShipsCommand')['allDesignPack']]))
        assert packs[gol] == ['ship_goliath', 'ship_goliath_design_amber'] and packs[lib] == ['ship_liberator'], packs
        i = len(sock.msgs)
        req('HangarShipChangeShipModelRequest', shipId=gol, lootId='ship_goliath_design_amber')
        assert sock.first(i, 'HangarShipChangeShipModelCommand') == {'resultId': 1, 'errorMessage': None}
        assert 'ShipInitializationCommand' not in sock.names(i) and pr.ship_look(gol) == 'ship_goliath_design_amber'
        req('HangarShipDetailRequest', shipId=gol)
        assert sock.first(i, 'HangarShipDetailCommand')['curDesignLootId'] == 'ship_goliath_design_amber'
        # the ship list and equipment command with the look: the client looks up the slot layout by this name (CreateTabSlot)
        req('HangarListRequest')
        req('HangarShipEquipmentRequest', shipId=gol)
        assert [x['lootId'] for x in sock.first(i, 'HangarShipsCommand')['ships'] if x['shipId'] == gol] == ['ship_goliath_design_amber']
        assert sock.first(i, 'HangarShipEquipmentCommand')['lootId'] == 'ship_goliath_design_amber'
        i = len(sock.msgs)
        req('HangarShipChangeShipModelRequest', shipId=gol, lootId='ship_goliath_design_jade')     # a design not owned
        assert sock.first(i, 'HangarShipChangeShipModelCommand')['resultId'] == 0
        # switch to the Goliath: Amber shows in the game; going back to the old look on the active ship reloads
        i = len(sock.msgs)
        req('HangarShipActivateShipRequest', shipId=gol)
        assert sock.first(i, 'ShipInitializationCommand')['typeId'] == 'ship_goliath_design_amber'
        assert sock.first(i, 'HangarShipActivateShipCommand')['currentShipLootId'] == 'ship_goliath'
        req('ReadyRequest', readyTypeStr='', readyType=1)
        i = len(sock.msgs)
        req('HangarShipChangeShipModelRequest', shipId=gol, lootId='ship_goliath')
        si = sock.first(i, 'ShipInitializationCommand')
        assert si['typeId'] == 'ship_goliath' and w.reload_pending and sock.names(i).count('AssetCreateCommand') == 23, si
        req('ReadyRequest', readyTypeStr='', readyType=1)
        req('HangarShipChangeShipModelRequest', shipId=gol, lootId='ship_goliath_design_amber')
        assert dict(game.login_batch('entry'))['ShipInitializationCommand']['typeId'] == 'ship_goliath_design_amber'
        req('ReadyRequest', readyTypeStr='', readyType=1)

        # no session key in the log
        log = open(os.path.join(TMP, 'gs.log'), encoding='utf8').read()
        assert SESSION not in log and 'S|CFG|2|%d|<gizlendi>' % pr.user_id in log, log[-500:]
    finally:
        if s.world:
            s.world.stop()
    print('OK: buying ships (single, package, 0 C), the same-ship rule, hangar list, fitting to another ship, station rule, changing ships '
          'and reloading, config 1/2 switch, getting and wearing a design, key hidden in the log (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
