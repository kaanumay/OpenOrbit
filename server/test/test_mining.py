"""Mining test (without a client, at session level), on 2-1:
- map ores: kinds and quantities by map class, clusters, outside the safe zones; Terbium on 2-2, none on 4-x;
- collecting (HarvestRequest): the reply order in the recording, cargo, not collected from afar, respawn; a warning if the cargo is full;
- a cargo box as much as fits into the cargo;
- station: clickable on approaching the refinery, a marker on leaving the station; TradeRequest -> prices (by honor);
- selling (TradeSellOreRequest): cargo and credits; not sold outside the station, and not more than owned;
- no MoveCommand is sent for the player's own movement (as in the recording).
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_mining.py
"""
import os, sys, time, math, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_mining_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import world                  # noqa: E402
import map_links as H            # noqa: E402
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

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    world.ORE['respawn_sec'] = [0.3, 0.4]
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['ores'] = []
    pr.d['pilot'].update(credits=800, honourPoints=0)
    pr.premium = False      # the counts below assume the Liberator's 400 units: since ship stats are recomputed at login (5f6ab8a3) Premium adds 500
    pr.sync_cargo()
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    si = sock.first(0, 'ShipInitializationCommand')
    assert (si['cargoSpace'], si['cargoSpaceMax']) == (400, 400), si
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w = s.world
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    try:
        # ores: X-1 Prometium 45 + Endurium 35, in clusters, outside the safe zones
        adds = sock.all(0, 'AddOreCommand')
        types = [o['tip'] for o in w.ores.values()]
        assert len(w.ores) == 80 and (types.count(0), types.count(1)) == (45, 35), (len(w.ores), types.count(0), types.count(1))
        # view (recording: ~1,000 units): at login only the nearby ores are announced
        hx, hy = w.hero_pos()
        assert {a['hash'] for a in adds} <= set(w.ores) and all(math.hypot(a['x'] - hx, a['y'] - hy) <= 1000 for a in adds)
        assert all(not w.in_peace(o['x'], o['y']) for o in w.ores.values())
        assert all(min(math.hypot(o['x'] - cx, o['y'] - cy) for cx, cy in w.ore_fields) <= world.ORE['cluster_radius'] + 1
                   for o in w.ores.values())
        assert H.map_class(6) == 'X-2' and H.map_class(8) == 'X-4' and H.map_class(13) == '4-1'
        w6 = world.World(pr, lambda m: None, lambda s: None, 6, None)
        w6.spawn_ores()
        assert {o['tip'] for o in w6.ores.values()} == {0, 1, 2}
        w13 = world.World(pr, lambda m: None, lambda s: None, 13, None)
        w13.spawn_ores()
        assert not w13.ores

        # station objects: clickable on approaching the refinery (the format in the recording), not when moving away
        trade = next(a for a in w.assets if a[3] == 'ttip_ore_trade')
        assert {a[3] for a in w.assets} == {'ttip_company_hq', 'ttip_hangar', 'ttip_ore_trade', 'ttip_instant_repair'}, w.assets   # O1
        i = len(sock.msgs)
        with w.lock:
            w.hero = world.Mover(trade[1], trade[2] + 100)
        assert wait_for(lambda: any(f['mapAssetId'] == trade[0] and f['state'] == 0 for f in sock.all(i, 'MapAssetActionAvailableCommand')))
        on = next(f for f in sock.all(i, 'MapAssetActionAvailableCommand') if f['mapAssetId'] == trade[0])
        assert on['activatable'] and on['toolTip']['commandList'][0]['baseKey'] == 'ttip_ore_trade', on
        # refinery prices (recording: base prices; type 1 at the station)
        i = len(sock.msgs)
        req('TradeRequest')
        ti = sock.first(i, 'OreTradeInfoCommand')
        assert (ti['type'], ti['prometiumPrice'], ti['enduriumPrice'], ti['terbiumPrice'], ti['prometidPrice'], ti['promeriumPrice'],
                ti['sepromPrice'], ti['osmiumPrice']) == (1, 10, 15, 25, 200, 500, 750, 3000), ti
        pr.d['pilot']['honourPoints'] = 100000                      # rises with honor, capped (wiki)
        assert world.ore_prices(100000)[0] == 12 and world.ore_prices(100000)[1] == 18 and world.ore_prices(10 ** 7)[0] == 20

        # collecting: HarvestRequest next to the ore -> the order in the recording after ~0.5 s
        h, o = next((h, o) for h, o in w.ores.items() if o['tip'] == 0)
        i = len(sock.msgs)
        with w.lock:
            w.hero = world.Mover(o['x'] + 40, o['y'])
        assert wait_for(lambda: any(not f['inStation'] for f in sock.all(i, 'BeaconCommand')))     # marker on leaving the station
        for bar in pr.d.get('ui', {}).get('featureBars', []):         # the hangar is open: its grid's pack goes (not while closed, PR #57)
            for it in bar.get('featureBarItems', []):
                if it.get('itemId') == 'hangar':
                    it['maximized'] = True
        i = len(sock.msgs)
        req('HarvestRequest', itemHash=h)
        assert wait_for(lambda: 'RemoveCollectableCommand' in sock.names(i))
        seq = [n for n in sock.names(i) if n in ('InventoryItemPack', 'MapEventOreCommand', 'AttributeOreCountUpdateCommand',
                                                 'RemoveCollectableCommand')]
        assert seq == ['InventoryItemPack', 'MapEventOreCommand', 'AttributeOreCountUpdateCommand', 'RemoveCollectableCommand'], seq
        assert sock.first(i, 'MapEventOreCommand') == {'eventType': 1, 'oreType': {'_': 'OreTypeModule', 'typeValue': 0}, 'hash': ''}
        assert sock.first(i, 'RemoveCollectableCommand') == {'collected': True, 'hash': h}
        item = sock.first(i, 'InventoryItemPack')['items'][0]
        assert (item['lootId'], item['itemCount'], item['lootType']) == ('resource_ore_prometium', 1, 'net.bigpoint.darkorbit.asset.resource.OreType')
        assert pr.ore_count(0) == 1 and pr.d['ship']['cargoSpace'] == 399 and h not in w.ores
        assert any(a['hash'] == h for a in sock.all(0, 'AddOreCommand'))                              # had been shown on approach
        assert wait_for(lambda: len(w.ores) == 80)                                                   # a new one spawns in its place
        # a far ore is not collected; the same ore is not collected twice
        h2, o2 = max(w.ores.items(), key=lambda x: math.hypot(x[1]['x'] - o['x'], x[1]['y'] - o['y']))
        i = len(sock.msgs)
        req('HarvestRequest', itemHash=h2)
        req('HarvestRequest', itemHash=h)
        time.sleep(0.8)
        assert 'MapEventOreCommand' not in sock.names(i) and h2 in w.ores and pr.ore_count(0) == 1

        # cargo full: a warning, the ore stays in place (MapEventOreCommand COLLECTION_FAILED_CARGO_FULL + the "Ambar dolu" text)
        pr.add_ores({1: pr.cargo_free()})
        assert pr.cargo_free() == 0 and pr.d['ship']['cargoSpace'] == 0
        h3, o3 = next((k, v) for k, v in w.ores.items() if v['tip'] == 1)
        with w.lock:
            w.hero = world.Mover(o3['x'], o3['y'])
        i = len(sock.msgs)
        req('HarvestRequest', itemHash=h3)
        ev = sock.first(i, 'MapEventOreCommand')
        assert ev and ev['eventType'] == 2 and ev['hash'] == h3 and h3 in w.ores, ev
        assert '0|A|STM|loadfull' in [f['message'] for f in sock.all(i, 'LegacyModule')]
        # the cargo box is not collected either; when space opens, as much as fits
        bh = w.drop_box('FROM_SHIP', o3['x'], o3['y'], {'0': 10, '1': 10}, None)
        i = len(sock.msgs)
        req('CollectBoxRequest', itemHash=bh, boxX=o3['x'], boxY=-o3['y'], posX=o3['x'], posY=-o3['y'])
        assert bh in w.boxes and 'LegacyModule' in sock.names(i) and 'LMCollectResourcesCommand' not in sock.names(i) \
            and bh not in [f['hash'] for f in sock.all(i, 'RemoveCollectableCommand')], sock.names(i)   # view and combat messages are not counted
        # 1) when 5 spaces open 5 are taken, the rest stays in the box on the ground (report 2026-10-26: the whole box was being deleted); proportionally, not in order
        # (report 2026-11-03: Prometium filled the cargo first and the Endurium to refine it stayed on the ground): 3 Prometium + 2 Endurium
        pr.remove_ores({1: 5})
        i = len(sock.msgs)
        req('CollectBoxRequest', itemHash=bh, boxX=o3['x'], boxY=-o3['y'], posX=o3['x'], posY=-o3['y'])
        assert bh in w.boxes and w.boxes[bh]['contents'] == {'0': 7, '1': 8} and pr.cargo_free() == 0 and pr.ore_count(0) == 4, (pr.d['ores'], w.boxes.get(bh))
        assert bh not in [f['hash'] for f in sock.all(i, 'RemoveCollectableCommand')] and 'LMCollectResourcesCommand' in sock.names(i), sock.names(i)   # the view messages of the other ores are not counted
        # 2) 7 more spaces: 3 Prometium + 4 Endurium are taken, 4 + 4 stay in the box
        pr.remove_ores({1: 7})
        req('CollectBoxRequest', itemHash=bh, boxX=o3['x'], boxY=-o3['y'], posX=o3['x'], posY=-o3['y'])
        assert bh in w.boxes and w.boxes[bh]['contents'] == {'0': 4, '1': 4} and pr.cargo_free() == 0 and pr.ore_count(0) == 7
        # 3) 8 more spaces: the last part is taken, the box goes away (RemoveCollectableCommand now goes out)
        pr.remove_ores({1: 8})
        i = len(sock.msgs)
        req('CollectBoxRequest', itemHash=bh, boxX=o3['x'], boxY=-o3['y'], posX=o3['x'], posY=-o3['y'])
        assert bh not in w.boxes and pr.cargo_free() == 0 and pr.ore_count(0) == 11, (pr.d['ores'], pr.cargo_free())
        assert 'RemoveCollectableCommand' in sock.names(i), sock.names(i)
        pr.remove_ores({0: 5})                      # the cargo back to its old state for the next sections (6 Prometium, 394 Endurium, full)
        pr.add_ores({1: 5})
        # Xenomit takes no space in the cargo (the client's cargo total; user report): even when the cargo is full everything is taken from the box
        xh = w.drop_box('FROM_SHIP', o3['x'], o3['y'], {'3': 50}, None)
        req('CollectBoxRequest', itemHash=xh, boxX=o3['x'], boxY=-o3['y'], posX=o3['x'], posY=-o3['y'])
        assert xh not in w.boxes and pr.ore_count(3) == 50 and pr.cargo_free() == 0, (pr.d['ores'], pr.cargo_free())
        pr.remove_ores({3: 50})
        # Settings > Gameplay "Auto-refine raw materials" (H84): when an ore is collected with the cargo full, the raw material is first refined to Prometid
        # (20 Prometium + 10 Endurium), space opens and the ore is taken; with not enough raw material (6 Prometium above) there is no refining
        ores0 = list(pr.d['ores'])
        pr.remove_ores({1: 34})
        pr.add_ores({0: 34})
        assert pr.cargo_free() == 0 and pr.ore_count(0) == 40
        i = len(sock.msgs)
        req('HarvestRequest', itemHash=h3)
        assert wait_for(lambda: h3 not in w.ores), sock.names(i)
        assert pr.ore_count(4) == 2 and pr.ore_count(0) == 0 and pr.ore_count(1) == 394 - 34 - 20 + 1, pr.d['ores']
        assert '0|A|STM|auto_ore_update' in [f['message'] for f in sock.all(i, 'LegacyModule')]
        pr.d['ores'] = ores0
        pr.sync_cargo()
        # from here on keep the cargo full: the world loop (auto_tick) refines a full cargo by itself (H93)
        pr.d['settings'].setdefault('gameplaySettingsModule', {})['autoRefinement'] = False

        # selling: not outside the station
        i = len(sock.msgs)
        req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': 10})
        assert [n for n in sock.names(i) if n not in view] == [] and pr.ore_count(1) == 394     # no reply apart from the view messages
        req('TradeRequest')
        assert sock.first(i, 'OreTradeInfoCommand')['type'] == 0                                  # trading is not active
        # at the station: Endurium 100 units (honor 100,000 -> 18 C) -> the cargo empties, credits arrive (the order in the recording)
        j = len(sock.msgs)
        with w.lock:
            w.hero = world.Mover(trade[1], trade[2])
        assert wait_for(lambda: any(f['inStation'] for f in sock.all(j, 'BeaconCommand')))      # the station markers go away
        time.sleep(0.25)
        i = len(sock.msgs)
        req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': 100})
        names = [n for n in sock.names(i) if n != 'QuestConditionUpdateCommand']   # the day's Season Pass quest may be "sell ore"
        assert names[:2] == ['AttributeOreCountUpdateCommand', 'LegacyModule'], names
        assert sock.first(i, 'LegacyModule')['message'] == '0|LM|ST|CRE|1800|2600'
        assert pr.ore_count(1) == 294 and pr.d['pilot']['credits'] == 2600 and pr.cargo_free() == 100
        cur = [it['item'] for it in sock.all(i, 'InventoryItemUpdatedCommand') if it['item']['lootId'] == 'currency_credits']
        assert cur and cur[0]['amount'] == 2600
        # sell all: the kind drops from the list (recording)
        i = len(sock.msgs)
        req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': 294})
        assert [m['oreType']['typeValue'] for m in sock.first(i, 'AttributeOreCountUpdateCommand')['oreCountList']] == [0]
        # more than owned is not sold
        i = len(sock.msgs)
        req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 0}, 'count': 7})
        assert sock.names(i) == [] and pr.ore_count(0) == 6

        # no MoveCommand is sent for the player's own movement (recording); the client sends HarvestRequest itself on reaching the ore
        i = len(sock.msgs)
        req('MoveRequest', positionX=trade[1], positionY=trade[2], targetX=trade[1] + 500, targetY=trade[2] + 500)
        assert not any(f['userId'] == pr.user_id for f in sock.all(i, 'MoveCommand'))
        ui = lambda i: [f['message'] for f in sock.all(i, 'LegacyModule') if f['message'].startswith('0|UI|')]
        assert ui(i) == ['0|UI|W|MIW|ore_trade']                       # E9 (PRT-2): on the first movement after the sale
        i = len(sock.msgs)
        req('MoveRequest', positionX=trade[1], positionY=trade[2], targetX=trade[1] + 400, targetY=trade[2] + 400)
        assert ui(i) == []                                             # only once

        # view: a far ore is shown on approach, removed (uncollected) on moving away (recording: ~1,000 units)
        with w.lock:
            w.view_tick(time.time())                     # the view is current (nothing left from earlier teleports)
            hx, hy = w.hero_pos()
            mem, of = max(((h, o) for h, o in w.ores.items() if 2500 < o['x'] < 18500 and 2000 < o['y'] < 11000),
                         key=lambda x: math.hypot(x[1]['x'] - hx, x[1]['y'] - hy))
            assert mem not in w.seen_items
            i = len(sock.msgs)
            w.hero = world.Mover(of['x'] - 800, of['y'])
        assert wait_for(lambda: any(f['hash'] == mem for f in sock.all(i, 'AddOreCommand')))
        with w.lock:
            i = len(sock.msgs)
            w.hero = world.Mover(of['x'] - 1300, of['y'])
        assert wait_for(lambda: {'collected': False, 'hash': mem} in sock.all(i, 'RemoveCollectableCommand'))
        assert mem in w.ores and mem not in w.seen_items

        # on a map change the boxes and ores the client knows are removed
        with w.lock:
            removes = {m[1]['hash'] for m in w.cleanup_msgs() if m[0] == 'RemoveCollectableCommand'}
            assert removes == {h for h in list(w.boxes) + list(w.ores) if h in w.seen_items}
    finally:
        if s.world:
            s.world.stop()
    print('OK: map ores (kind/quantity/cluster), collecting and cargo, cargo full, as much as fits from a box, refinery proximity, '
          'prices, selling, no movement reply (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
