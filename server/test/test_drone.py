"""Drone test (without a client, at session level), at the 2-1 station:
- shop: Flax (credits) and Iris (uridium) prices, a price that rises with each drone, buying a formation, the same-formation and at-most-8-drones rule;
- drones in space ("0|n|d|..." old text command), at login and on purchase;
- hangar: the drone list, drone equipment per config, attaching and removing laser/shield generators on drones, slot count, item kind;
- formation: switching from the shortcut bar, bar state, bonuses (shield, health, laser damage);
- combat: drone lasers take part in the damage and spend ammunition; drone points and level-up on a kill.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_drone.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_drone_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import shop                 # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

LF1, LF2 = 'equipment_weapon_laser_lf-1', 'equipment_weapon_laser_lf-2'
PRV, SPEED = 'equipment_generator_shield_sg3n-b00', 'equipment_generator_speed_g3n-7900'


def key(m):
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

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)

    def legacy(self, i, prefix):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule' and f['message'].startswith(prefix)]


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=19000, y=2000)            # at the station (NPCs do not attack)
    pr.d['pilot'].update(credits=5000000, uridium=100000)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    buy = lambda loot: req('ShopItemBuyRequest', lootId=loot, category='drone', level='1', buyCategory='drone', amount=1,
                           action='purchase', petName='')
    uid, hangar = pr.user_id, s.shop.hangar_id
    try:
        w = s.world
        assert wait_for(lambda: w.near_assets is not None)       # the world's first step (station messages) must not mix into the replies
        assert not sock.legacy(0, '0|n|d|')                   # with no drone there is no drone command in space

        # shop list: Flax 100,000 C, Iris 15,000 U (recording), formations
        i = len(sock.msgs)
        req('ShopItemListRequest', category='drone')
        items = {it['lootId']: it for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        assert (items['drone_flax']['price'], items['drone_flax']['cost']) == ([100000.0], '100,000 C.'), items['drone_flax']
        assert (items['drone_iris']['price'], items['drone_iris']['cost']) == ([14250.0], '14,250 U.'), items['drone_iris']     # 15,000 U, Premium -5%
        assert 'drone_formation_f-01-tu' in items and 'drone_formation_f-11-he' in items

        # buy Flax: credits drop, a drone appears in space, the next Flax is 200,000 C
        i = len(sock.msgs)
        buy('drone_flax')
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 1 and pr.d['pilot']['credits'] == 4900000
        assert sock.legacy(i, '0|LM|ST|LOT|') == ['0|LM|ST|LOT|drone_flax|1']
        assert sock.legacy(i, '0|n|d|') == ['0|n|d|%d|0|1|1|0|0' % uid], sock.legacy(i, '0|n|d|')
        items = {it['lootId']: it for it in sock.last(i, 'ShopItemListCommand')['itemList']}
        assert items['drone_flax']['price'] == [200000.0] and items['drone_flax']['cost'] == '200,000 C.'
        # buy Iris (uridium): two drones
        i = len(sock.msgs)
        buy('drone_iris')
        assert pr.d['pilot']['uridium'] == 85750
        assert sock.legacy(i, '0|n|d|') == ['0|n|d|%d|0|1|1|0|0|2|1|0|0' % uid]
        flax, iris = (x['uid'] for x in pr.d['drones'])

        # formation: Heart 100,000 U is not enough; Turtle 1,000,000 C; the same cannot be bought twice
        i = len(sock.msgs)
        buy('drone_formation_f-11-he')
        assert key(sock.first(i, 'ShopItemBuyCommand')['errorMessage']) == 'not_enough_uridium'
        i = len(sock.msgs)
        buy('drone_formation_f-01-tu')
        assert pr.d['formations'] == ['drone_formation_f-01-tu'] and pr.d['pilot']['credits'] == 3900000
        st = next(f for t, n, f in sock.msgs[i:] if n == 'MenuItemStatusCommand' and f['menuItemId'] == 'drone_formation_f-01-tu')
        assert st['visible'] and st['available'] and not st['selected'], st
        assert 'ttip_item_not_owned' not in [l['baseKey'] for l in st['toolTipItemBar']['commandList']]
        i = len(sock.msgs)
        buy('drone_formation_f-01-tu')
        assert key(sock.first(i, 'ShopItemBuyCommand')['errorMessage']) == 'items_drone_formation_already_in_use'
        assert not pr.menu_status('drone_formation_f-02-ar')['visible']        # one that is not owned is invisible (recording)

        # hangar list: the drones in order, level 1, the next level at 100 points
        i = len(sock.msgs)
        req('HangarListRequest')
        views = sock.first(i, 'HangarShipsCommand')['drones']
        assert [(v['position'], v['droneId'], v['level'], v['lootId'], v['nextLevel'], v['droneTypeId']) for v in views] == \
            [(0, flax, 1, 'drone_flax', 100, 1), (1, iris, 1, 'drone_iris', 100, 2)], views

        # attaching to drones (client: source inventory, target drone + droneId, slot set "default")
        lf2, sg1, sg2, spd = pr.new_item(LF2), pr.new_item(PRV), pr.new_item(PRV), pr.new_item(SPEED)
        lf1 = pr.config()['laser'][0]

        def move(ids, src, dst, drone=0, cid=1):
            i = len(sock.msgs)
            req('HangarShipMoveItemsRequest', items=[float(x) for x in ids], source=src, hangarId=hangar, destination=dst,
                droneId=drone, index=0, configId=cid, slotSet='default' if 'drone' in (src, dst) else 'lasers')
            r = sock.first(i, 'HangarShipMoveItemsCommand')
            return i, r['result'], r['errorMessage'] and key(r['errorMessage'])

        i, ok, err = move([lf2], 'inventory', 'drone', flax)
        assert ok == 1, err
        eq = sock.first(i, 'HangarShipEquipmentCommand')
        dc = {c['setId']: c for c in eq['droneConfigs']}
        assert [d['defaults'] for d in dc[1]['setDroneEquipment']] == [[lf2], []] and dc[1]['active'] and not dc[2]['active']
        assert [d['defaults'] for d in dc[2]['setDroneEquipment']] == [[], []]       # config 2 separate
        assert [(d['droneId'], d['position'], d['level']) for d in dc[1]['setDroneEquipment']] == [(flax, 0, 1), (iris, 1, 1)]
        upd = [f['item'] for t, n, f in sock.msgs[i:] if n == 'InventoryItemUpdatedCommand']
        assert [(u['itemId'], u['hangarId']) for u in upd] == [(lf2, hangar)] and pr.hangar_map()[lf2] == hangar
        assert move([sg1], 'inventory', 'drone', flax)[1:] == (0, 'error_can_not_equip_to_slot')     # Flax has a single slot
        assert move([spd], 'inventory', 'drone', iris)[1:] == (0, 'error_can_not_equip_to_slot')     # a speed generator cannot go on a drone
        # two shield generators on Iris: shield 2 x 9,000
        i, ok, err = move([sg1, sg2], 'inventory', 'drone', iris)
        assert ok == 1 and pr.drone_config()[str(iris)] == [sg1, sg2], err
        sh = sock.last(i, 'AttributeShieldUpdateCommand')
        assert sh['shieldMax'] == 18000 and pr.d['ship']['shieldMax'] == 18000, sh
        # drone -> inventory, from the ship to the drone (taken from the ship slot)
        i, ok, err = move([sg2], 'drone', 'inventory', iris)
        assert ok == 1 and pr.drone_config()[str(iris)] == [sg1] and sock.last(i, 'AttributeShieldUpdateCommand')['shieldMax'] == 9000
        i, ok, err = move([lf1], 'ship', 'drone', iris)
        assert ok == 1 and pr.config()['laser'] == [] and pr.drone_config()[str(iris)] == [sg1, lf1], (err, pr.config())

        # combat: no laser on the ship; the drone lasers (LF-2 140 + LF-1 65) deal damage, 2 rounds per shot
        assert w.lasers() == [] and sorted(w.drone_lasers()) == sorted([LF1, LF2])
        dmgs = [w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(200)]
        assert 0.76 * 205 - 1 <= min(dmgs) and max(dmgs) <= 205, (min(dmgs), max(dmgs))
        n = next(x for x in w.npcs.values())
        with w.lock:
            w.target, w.attacking, w.next_laser = n.id, True, 0
            w.hero = world.Mover(*n.mover.pos(time.time()))
            before = pr.ammo('ammunition_laser_lcb-10')
            w.hero_laser(time.time())
            assert pr.ammo('ammunition_laser_lcb-10') == before - 2
            w.laser_stop(notify=False)

        # formation switch (shortcut bar): Turtle -> shield +10%, damage -7.5%
        i = len(sock.msgs)
        with w.lock:                                                            # with the 10% shield: it does not fill on the switch, the amount is kept (2026-11-07)
            pr.d['ship']['shield'] = pr.d['ship']['shieldMax'] // 10
            w.last_hurt = time.time()      # the loop's shield refill (15 s after the last damage) must not change the value in between
        req('MenuActionRequest', menuItemId='drone_formation_f-01-tu', actionType=0, sourceType=0)
        assert sock.first(i, 'DroneFormationChangeCommand') == {'uid': uid, 'selectedFormationId': 1}
        cd = sock.first(i, 'MenuItemCooldownGroupTimerCommand')                 # 2 s between two switches (PR #8)
        assert cd['cooldownType']['typeValue'] == 47 and cd['maxTime'] == 2000, cd
        sts = {f['menuItemId']: f for t, nm, f in sock.msgs[i:] if nm == 'MenuItemStatusCommand'}
        assert sts['drone_formation_f-01-tu']['selected'] and not sts['drone_formation_default']['selected'], sts.keys()
        assert sock.legacy(i, '0|n|d|') == ['0|n|d|%d|1|1|1|0|0|2|1|0|0' % uid]
        assert sock.last(i, 'AttributeShieldUpdateCommand') == {'shieldNow': 900, 'shieldMax': 9900}
        dmgs = [w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(200)]
        assert max(dmgs) <= int(205 * 0.925), max(dmgs)
        # a formation that is not owned: does not change
        i = len(sock.msgs)
        req('MenuActionRequest', menuItemId='drone_formation_f-11-he', actionType=0, sourceType=0)
        # (the alien attacked above answers from the world thread: only the formation messages are looked at)
        assert not sock.first(i, 'DroneFormationChangeCommand') and not sock.legacy(i, '0|n|d|') and pr.d['formation'] == 1
        # Heart: health +20% (Liberator 116,000 -> 139,200); goes back when returning to standard
        pr.d['formations'].append('drone_formation_f-11-he')
        i = len(sock.msgs)
        req('MenuActionRequest', menuItemId='drone_formation_f-11-he', actionType=0, sourceType=0)   # while on cooldown: does not change
        assert not sock.first(i, 'DroneFormationChangeCommand') and pr.d['formation'] == 1
        pr.d['cooldown_groups'].pop('47')                                       # the cooldown ended
        i = len(sock.msgs)
        req('MenuActionRequest', menuItemId='drone_formation_f-11-he', actionType=0, sourceType=0)       # Heart needs 6 drones (wiki; ITEMS2): it is not selected with 2 drones
        assert not sock.first(i, 'DroneFormationChangeCommand') and pr.d['formation'] == 1
        while len(pr.d['drones']) < 6:
            pr.add_drone('drone_flax')
        i = len(sock.msgs)
        req('MenuActionRequest', menuItemId='drone_formation_f-11-he', actionType=0, sourceType=0)
        hp = sock.last(i, 'HitpointInfoCommand')
        assert hp['hitpointsMax'] == 139200 and pr.d['ship']['hitMax'] == 139200, hp
        pr.d['cooldown_groups'].pop('47')
        i = len(sock.msgs)
        req('MenuActionRequest', menuItemId='drone_formation_default', actionType=0, sourceType=0)
        assert sock.last(i, 'HitpointInfoCommand')['hitpointsMax'] == 116000 and pr.d['formation'] == 0
        del pr.d['drones'][2:]                                                  # the four drones added for Heart (below it is two drones)

        # drone points: Lordakia 2 points with a Liberator, Streuner 0 (wiki table); level 2 at 100 points
        for x in pr.d['drones']:
            x['points'] = 99
        assert w.drone_points(world.NPC(1, '84', 0, 0)) == [] and pr.d['drones'][0]['points'] == 99
        msgs = w.drone_points(world.NPC(2, '71', 0, 0))
        assert [(x['level'], x['points']) for x in pr.d['drones']] == [(2, 101), (2, 101)]
        assert ('LegacyModule', {'message': '0|n|d|%d|0|1|2|0|0|2|2|0|0' % uid}) in msgs, msgs
        sh = dict(msgs).get('AttributeShieldUpdateCommand')
        assert sh and sh['shieldMax'] == int(9000 * 1.04), msgs                  # level 2: shield generator +4%
        assert pr.d['drone_equipment'][1][0] == 2
        dmgs = [w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(300)]
        assert max(dmgs) > 205 and max(dmgs) <= int(205 * 1.02), max(dmgs)     # level 2: laser +2%
        # comes with the kill's reward (Boss Lordakia counts as Lordakia too)
        boss = w.spawn_npc('24', announce=False)
        i = len(sock.msgs)
        with w.lock:
            w.send(w.kill(boss))
        assert wait_for(lambda: pr.d['drones'][0]['points'] == 103), pr.d['drones']

        # drones in space at login (after the ready bundle)
        sock2 = FakeSock()
        s2 = game.Session(sock2, ('test', 1))
        s2.on_packet('LoginRequest', 7, {}, None)
        s2.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert sock2.legacy(0, '0|n|d|') == ['0|n|d|%d|0|1|2|0|0|2|2|0|0' % uid]
        assert sock2.first(0, 'DroneFormationChangeCommand')['selectedFormationId'] == 0
        s2.world.stop()

        # at most 8 drones
        while len(pr.d['drones']) < 8:
            pr.add_drone('drone_flax')
        i = len(sock.msgs)
        buy('drone_iris')
        err = sock.first(i, 'ShopItemBuyCommand')['errorMessage']      # the equivalent text the client loads (H89)
        assert err['type'] == 1 and err['argsList'][-1]['value'] == ':res:items_drone_have_max' and len(pr.d['drones']) == 8
    finally:
        if s.world:
            s.world.stop()
    print('OK: buying drones (rising price, formation, at most 8), drones in space, hangar (drone list, attach/remove, slot, kind), '
          'formation bonuses, drone lasers, drone points and level (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
