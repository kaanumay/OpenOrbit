"""Economy test (no client, session level):
- boosters: buying from the shop (10,000 U, 10 hours; several pieces add to the duration), the indicator (AttributeBoosterUpdateCommand: type values and
  time left), from the profile at login, effects (damage, health, EP, hit chance), the type's cap, expiry when time runs out, a booster dropped by an alien
  (BoosterFoundOnMapCommand; its time only runs down online);
- selling: an unequipped item (InventoryItemRemovedCommand, 10% of the price), an equipped item is not sold, ammunition (by quantity), a drone (the
  items on it return to the inventory).
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_economy.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_economy_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import booster as BOOSTER     # noqa: E402
import shop                 # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)


def attrs(cmd):
    return {m['attributeType']: m['value'] for m in cmd['boostedAttributes']}


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.d['position'].update(mapId=5, x=19000, y=2000)           # at the station
    pr.d['pilot'].update(credits=10 ** 7, uridium=10 ** 6)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    buy = lambda loot, n=1: req('ShopItemBuyRequest', lootId=loot, category='booster', level='1', buyCategory='booster', amount=n,
                                action='purchase', petName='')
    m = s.shop
    try:
        w = s.world
        # indicator at login: the 10 types in the save, all 0
        a0 = sock.first(0, 'AttributeBoosterUpdateCommand')
        assert a0 and len(a0['boostedAttributes']) == 10 and not any(attrs(a0).values()) and a0['boostedDetailsUpdate'] == []
        dmg0 = sum(w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(400)) / 400
        hp0, ep_mul0 = pr.d['ship']['hitMax'], pr.mods().get('ep', 0)

        # ---------------------------------------------- booster from the shop
        u0 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        buy('booster_dmg-b01')
        bc = sock.first(i, 'ShopItemBuyCommand')
        assert bc['resultId'] == 1 and pr.d['pilot']['uridium'] == u0 - 10000, bc
        up = sock.last(i, 'AttributeBoosterUpdateCommand')
        assert attrs(up)['DAMAGE'] == 10.0 and [(d['lootId'], d['_']) for d in up['boostedDetailsUpdate']] == [
            ('booster_dmg-b01', 'BoosterPlayerDetailModule')]
        assert 35990 <= up['boostedDetailsUpdate'][0]['secondsLeft'] <= 36000
        # several pieces: the durations add up, the value stays the same
        i = len(sock.msgs)
        buy('booster_dmg-b01', 2)
        up = sock.last(i, 'AttributeBoosterUpdateCommand')
        assert attrs(up)['DAMAGE'] == 10.0 and up['boostedDetailsUpdate'][0]['secondsLeft'] > 3 * 36000 - 20
        assert pr.d['pilot']['uridium'] == u0 - 30000
        # other types accumulate: B02 and H01 to damage, H01 to hit chance; the health booster raises health
        buy('booster_dmg-b02')
        buy('booster_dmg-h01')
        buy('booster_hp-b01')
        i = len(sock.msgs)
        buy('booster_ep-b01')
        up = sock.last(i, 'AttributeBoosterUpdateCommand')
        a = attrs(up)
        assert (a['DAMAGE'], a['HITPOINTS'], a['EXPERIENCE_POINTS']) == (22.0, 10.0, 10.0), a
        mods = pr.mods()
        assert abs(mods['laser'] - 0.22) < 1e-9 and abs(mods['rocket'] - 0.22) < 1e-9 and abs(mods['hit'] - 0.08) < 1e-9
        assert abs(mods['ep'] - ep_mul0 - 0.10) < 1e-9
        assert pr.d['ship']['hitMax'] == int(hp0 * 1.1), (pr.d['ship']['hitMax'], hp0)
        dmg1 = sum(w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(400)) / 400
        assert 1.15 < dmg1 / dmg0 < 1.30, (dmg0, dmg1)
        # the type's cap (wiki: damage 35%)
        saved = BOOSTER.B['cap']['DAMAGE']
        BOOSTER.B['cap']['DAMAGE'] = 15
        assert BOOSTER.values(pr)['DAMAGE'] == 15
        BOOSTER.B['cap']['DAMAGE'] = saved
        # also from the profile at login
        lg = dict(game.login_batch('entry'))['AttributeBoosterUpdateCommand']
        assert attrs(lg)['DAMAGE'] == 22.0 and {d['lootId'] for d in lg['boostedDetailsUpdate']} >= {'booster_dmg-b01', 'booster_hp-b01'}

        # ---------------------------------------------- dropped when time runs out
        with w.lock:
            pr.d['boosters']['booster_hp-b01'].update(end_time=0, remaining=0)
            i = len(sock.msgs)
            w.next_booster = 0
            w.booster_tick(time.time())
        up = sock.last(i, 'AttributeBoosterUpdateCommand')
        assert [d['lootId'] for d in up['boostedDetailsRemove']] == ['booster_hp-b01'] and attrs(up)['HITPOINTS'] == 0.0
        assert up['boostedDetailsRemove'][0]['_'] == 'BoosterPlayerDetailModule'      # the client removes by class id (live trial)
        assert 'booster_hp-b01' not in pr.d['boosters'] and pr.d['ship']['hitMax'] == hp0

        # ---------------------------------------------- dropped by an alien (Boss/Uber); its time only runs down online
        saved_prob = dict(BOOSTER.B['drop']['probability'])
        BOOSTER.B['drop']['probability'].update(boss=1.0)
        before = {l: BOOSTER.left(pr, l) for l in BOOSTER.state(pr)}          # a drop of a type bought above adds to its time
        try:
            with w.lock:
                boss = w.spawn_npc('23', announce=False)          # ..::{ Boss Streuner }::..
                i = len(sock.msgs)
                msgs = w.booster_drop(boss)
                w.send(msgs)
        finally:
            BOOSTER.B['drop']['probability'].update(saved_prob)
        fd = sock.first(i, 'BoosterFoundOnMapCommand')
        short_thought = BOOSTER.B['drop']
        assert fd and fd['lootId'] in short_thought['kinds'] + short_thought['kinds_1h'] and 1 <= fd['hours'] <= 10, fd
        assert fd['hours'] == 1 or fd['lootId'] in short_thought['kinds'], fd           # DLB / NPC-B / REP-S01 types are a fixed 1 h (ESYA2 EKIPMAN-4)
        e = pr.d['boosters'][fd['lootId']]
        k0 = e['remaining']
        assert k0 - before.get(fd['lootId'], 0) == fd['hours'] * 3600, (k0, before, fd)
        BOOSTER.tick(pr, time.time(), 2.0)
        assert e['remaining'] == k0 - 2.0                                      # 2 s online
        # a shop booster also only runs down online (player report 2026-11-02: it used to run out during an offline night)
        BOOSTER.add(pr, 'booster_dmg-b01')
        k1 = BOOSTER.left(pr, 'booster_dmg-b01')
        assert BOOSTER.left(pr, 'booster_dmg-b01', time.time() + 86400) == k1      # a day offline: same time
        BOOSTER.tick(pr, time.time(), 5.0)
        assert BOOSTER.left(pr, 'booster_dmg-b01') == k1 - 5.0
        # old save: the time left by wall clock turns into online time
        pr.d['boosters']['booster_hon-b01'] = {'end_time': time.time() + 3600, 'remaining': 0}
        assert 3590 < BOOSTER.state(pr)['booster_hon-b01']['remaining'] <= 3600 and not pr.d['boosters']['booster_hon-b01']['end_time']
        assert BOOSTER.drop_for('-=[ Streuner ]=-') is None                # an ordinary alien does not drop one

        # ---------------------------------------------- selling items
        laser = pr.new_item('equipment_weapon_laser_lf-2')                  # in the inventory, not equipped
        cur, unit = 'credits', shop.UPG.ITEMS['equipment_weapon_laser_lf-2']['selling']    # the client's "sellable" value, credits
        c0 = pr.d['pilot'][cur]
        i = len(sock.msgs)
        req('HangarShipSellItemRequest', itemList=[{'_': 'InventoryItemSellPack', 'quantity': 1, 'itemId': laser}])
        assert sock.first(i, 'HangarShipSellItemCommand')['resultId'] == 1
        assert sock.first(i, 'InventoryItemRemovedCommand') == {'itemId': laser} and str(laser) not in pr.d['items']
        assert pr.d['pilot'][cur] == c0 + int(unit), (pr.d['pilot'][cur], c0, unit)
        # an equipped item is not sold
        on = pr.config()['laser'][0]
        i = len(sock.msgs)
        m.lang = 'tr'                                                         # the reason is raw text in the client's language (K4)
        req('HangarShipSellItemRequest', itemList=[{'_': 'InventoryItemSellPack', 'quantity': 1, 'itemId': on}])
        r = sock.first(i, 'HangarShipSellItemCommand')
        assert r['resultId'] == 0 and str(on) in pr.d['items']
        assert r['errorMessage']['type'] == 1 and r['errorMessage']['stringBasekey'] == shop.REASONS['equipped_sale'][1]
        m.lang = None
        # ammunition: by quantity
        pr.d['ammunition']['ammunition_laser_lcb-10'] = 1000
        cur, unit = 'credits', shop.UPG.ITEMS['ammunition_laser_lcb-10']['selling']
        c0 = pr.d['pilot'][cur]
        i = len(sock.msgs)
        req('HangarShipSellItemRequest', itemList=[{'_': 'InventoryItemSellPack', 'quantity': 400, 'itemId': m.item_id('ammunition_laser_lcb-10')}])
        assert sock.first(i, 'HangarShipSellItemCommand')['resultId'] == 1 and pr.ammo('ammunition_laser_lcb-10') == 600
        assert pr.d['pilot'][cur] == c0 + int(unit * 400)

        # ---------------------------------------------- selling a drone: the laser on it returns to the inventory
        did = pr.add_drone('drone_flax')
        dl = pr.new_item('equipment_weapon_laser_lf-1')
        pr.drone_config()[str(did)] = [dl]
        pr.sync_equipment()
        c0 = pr.d['pilot']['credits']
        i = len(sock.msgs)
        req('HangarShipSellDroneRequest', droneId=did)
        spec = sock.first(i, 'HangarShipSellDroneCommand')
        assert spec['resultId'] == 1 and did not in [x['droneId'] for x in spec['drones']] and pr.drone(did) is None
        assert dl not in pr.equipped_ids() and str(dl) in pr.d['items']
        assert pr.d['pilot']['credits'] == c0 + 100000                       # the client's value
        i = len(sock.msgs)
        req('HangarShipSellDroneRequest', droneId=999999)
        assert sock.first(i, 'HangarShipSellDroneCommand')['resultId'] == 0
    finally:
        if s.world:
            s.world.stop()
    print('OK: buying boosters (price, adding time), indicator, accumulation and cap, effects (damage, health, EP, hit chance), at login '
          'from the profile, expiry, booster dropped by an alien, selling items/ammunition/drones, equipped item not sold (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
