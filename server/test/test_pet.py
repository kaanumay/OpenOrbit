"""P.E.T. and drone designs test (no client, at session level), on 2-1:
- shop: P.E.T.-10 (50,000 U, one only), gears and protocols to the inventory; Havoc/Hercules designs (extras shop, uridium);
- hangar: petView and petConfigs; fitting laser/generator/gear/protocol to the P.E.T., a full slot, the same gear, opening a slot
  (uridium), the name;
- space: launching (PetHeroActivationCommand, state, gear list), following (MoveCommand), firing in protection mode and ammunition,
  EP share and level, fuel use/running out/buying, damage from NPC shots, destruction and repair, automatic box and ore collection,
  re-appearing on a map change, PetInitializationCommand at login; the enemy locator's target list (client NPC ids, no friendly or
  id-less ones, refreshed when it changes) and the position update;
- drone designs: the "design"/"visual" slots, the string in space, Havoc set laser +10%, Hercules generator +15%.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_pet.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_pet_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import shop                 # noqa: E402
import world                  # noqa: E402
import pet as PETM            # noqa: E402
import vortex                 # noqa: E402
from player_profile import Profile     # noqa: E402

LF2, PRV = 'equipment_weapon_laser_lf-2', 'equipment_generator_shield_sg3n-b00'
AL, TL, REP = 'equipment_petgear_g-al1', 'equipment_petgear_g-ar1', 'equipment_petgear_g-rep1'
EL = 'equipment_petgear_g-el1'
LM, HP = 'equipment_aiprotocol_ai-lm1', 'equipment_aiprotocol_ai-hp1'
HAVOC, HERC, BAT = 'drone_designs_havoc', 'drone_designs_hercules', 'drone_designs_bat-silver'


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

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def legacy(self, i, prefix):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule' and f['message'].startswith(prefix)]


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
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(credits=5000000, uridium=2000000)
    pr.d['ores'] = []
    pr.sync_cargo()
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    assert sock.first(0, 'PetInitializationCommand')['hasPet'] is False
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    # the recorded other player's P.E.T. (it looked motionless on every map) is not in the template
    assert not [f for t, n, f in sock.msgs if n == 'PetActivationCommand' and f['ownerId'] != pr.user_id]
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    buy = lambda loot, cat, n=1, level='1', name='': req('ShopItemBuyRequest', lootId=loot, category=cat, level=level, buyCategory=cat,
                                                        amount=n, action='purchase', petName=name)
    pet, w = s.pet, s.world
    w.in_station = lambda now=None: True        # S4: equipment changes only at a station (shop.STATION_ONLY); the test ship stays in space
    hangar = s.shop.hangar_id
    move = lambda ids, src, dst, **kw: req('HangarShipMoveItemsRequest', items=[float(x) for x in ids], source=src, hangarId=hangar,
                                           destination=dst, droneId=kw.get('drone', 0), index=0, configId=kw.get('cfg', 1),
                                           slotSet=kw.get('slot', ''))
    ids_of = lambda loot: [int(k) for k, v in pr.d['items'].items() if v == loot]
    try:
        # ------------------------------------------------ shop
        i = len(sock.msgs)
        req('ShopItemListRequest', category='petgear')        # in the recording in the same list as the P.E.T. gears
        items = {it['lootId']: it for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        assert {'pet_pet10', AL, TL, REP} <= set(items) and items[AL]['price'] == [7500.0, 17500.0, 37500.0, 50000.0]   # per level (wiki); 3X forum 127074 'special sale' (single player: in the shop)
        # a P.E.T. is also given by the reward routes (Assembly, box, package); a second one is not given when owned (live test H43)
        saved = pr.d.get('pet')
        got = s.shop.reward('pet_pet10', 1)
        assert 'PetPurchasedCommand' in [n for n, f in got] and pr.d.get('pet') and not pr.resource('pet_pet10')
        assert s.shop.reward('pet_pet10', 1) == []
        pr.d['pet'] = saved
        u0 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        buy('pet_pet10', 'petgear', name='Kartal')             # the P.E.T. name field in the shop
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 1 and pr.d['pilot']['uridium'] == u0 - 50000
        assert 'PetPurchasedCommand' in sock.names(i) and sock.first(i, 'PetInitializationCommand') == {
            'hasPet': True, 'hasFuel': True, 'petIsAlive': True}
        assert pr.d['pet']['fuel'] == 10000 and pr.d['pet']['level'] == 0 and pr.d['pet']['name'] == 'Kartal'
        assert sock.first(i, 'UILayoutCommand')                 # the P.E.T. icon becomes visible in the bar
        i = len(sock.msgs)
        buy('pet_pet10', 'petgear')
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 0 and pr.d['pilot']['uridium'] == u0 - 50000
        i = len(sock.msgs)
        req('ShopItemListRequest', category='petgear')        # an owned P.E.T. is not in the list
        assert 'pet_pet10' not in {it['lootId'] for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        for loot in (AL, TL):
            buy(loot, 'petgear')
        u2 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        buy(REP, 'petgear', level='2')                          # level 0 P.E.T.: level 2 cannot be bought (wiki: level 4 is needed)
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 0 and pr.d['pilot']['uridium'] == u2 and not ids_of(REP)
        pr.d['pet']['level'] = 4
        buy(REP, 'petgear', level='2')                          # level 2: 6,000 U
        assert pr.d['pilot']['uridium'] == u2 - 6000 and pr.item_level(ids_of(REP)[0]) == 2
        pr.d['pet']['level'] = 20                              # the 3X button sends "3X": the 4th tier, 50,000 U (level 1 was given and 7,500 charged)
        u3 = pr.d['pilot']['uridium']
        buy(AL, 'petgear', level='3X')
        al3 = [x for x in ids_of(AL) if pr.item_level(x) == 4]
        assert pr.d['pilot']['uridium'] == u3 - 50000 and len(al3) == 1
        pr.d['items'].pop(str(al3[0])), pr.d['item_level'].pop(str(al3[0]))       # the counts below are without 3X
        pr.d['pet']['level'] = 0                               # (the fitting requirement is tried below)
        buy(AL, 'petgear')                                    # the second: the same gear is not fitted twice
        buy(LM, 'protocol')
        buy(HP, 'protocol')
        assert all(ids_of(l) for l in (AL, TL, REP, LM, HP)) and len(ids_of(AL)) == 2
        i = len(sock.msgs)
        req('ShopItemListRequest', category='customization')
        cust = {it['lootId']: it for it in sock.first(i, 'ShopItemListCommand')['itemList']}
        assert cust[HAVOC]['price'] == [100000.0] and cust[HERC]['price'] == [100000.0] and BAT in cust

        # ------------------------------------------------ hangar
        i = len(sock.msgs)
        req('HangarListRequest')
        pv = sock.last(i, 'HangarShipsCommand')['petView']
        assert pv['rootId'] == 'pet_pet10' and pv['maxLaserSlots'] == 1 and pv['maxGearSlots'] == 1 and pv['petLasersSlotPrice'] == 3000, pv
        i = len(sock.msgs)
        req('HangarShipEquipmentRequest', shipId=float(pr.d['active_ship']))
        pc = sock.last(i, 'HangarShipEquipmentCommand')['petConfigs']
        assert [c['setId'] for c in pc] == [1, 2] and pc[0]['active'] and pc[0]['laser'] == []
        l1, l2 = pr.new_item(LF2), pr.new_item(LF2)
        g1 = pr.new_item(PRV)
        i = len(sock.msgs)
        move([l1], 'inventory', 'pet', slot='lasers')
        move([g1], 'inventory', 'pet', slot='generators')
        move([ids_of(AL)[0]], 'inventory', 'pet', slot='gears')
        move([ids_of(LM)[0], ids_of(HP)[0]], 'inventory', 'pet', slot='protocols')
        assert pet.loadout() == {'lasers': [LF2], 'generators': [PRV], 'gears': [AL], 'protocols': [LM, HP], 'visual': [], 'heat': []}, pet.loadout()
        assert all(r['result'] == 1 for r in sock.all(i, 'HangarShipMoveItemsCommand'))
        assert sock.last(i, 'HangarShipEquipmentCommand')['petConfigs'][0]['gear'] == [ids_of(AL)[0]]
        i = len(sock.msgs)
        move([l2], 'inventory', 'pet', slot='lasers')                           # 1 laser slot is full
        move([ids_of(TL)[0]], 'inventory', 'pet', slot='gears')                 # 1 gear slot is full
        assert [r['result'] for r in sock.all(i, 'HangarShipMoveItemsCommand')] == [0, 0]
        # open a slot: laser 2nd slot 3,000 U, gear 2nd slot 10,000 U
        u1 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        req('HangarShipUnlockSlotRequest', slotset='lasers')
        req('HangarShipUnlockSlotRequest', slotset='gears')
        assert [r['resultId'] for r in sock.all(i, 'HangarShipUnlockSlotCommand')] == [1, 1]
        assert pr.d['pilot']['uridium'] == u1 - 13000 and pet.open_slots('lasers') == 2 and pet.open_slots('gears') == 2
        assert sock.last(i, 'HangarShipUnlockSlotCommand')['nextLasersSlotUridium'] == 5000
        i = len(sock.msgs)
        move([l2], 'inventory', 'pet', slot='lasers')
        move([ids_of(AL)[1]], 'inventory', 'pet', slot='gears')                 # the same gear: no
        move([ids_of(REP)[0]], 'inventory', 'pet', slot='gears')                # a level 2 gear: P.E.T. level 4 is needed
        move([ids_of(TL)[0]], 'inventory', 'pet', slot='gears')
        res = sock.all(i, 'HangarShipMoveItemsCommand')
        assert [r['result'] for r in res] == [1, 0, 0, 1] and key(res[2]['errorMessage']) == 'pet_gear_requirement'
        assert res[1]['errorMessage']['stringBasekey'] == shop.REASONS['pet_already'][0]       # the reason (English client; K4)
        inv = {it['itemid']: it for it in sock.last(0, 'HangarShipsCommand')['items'][0]['items']}
        assert inv[ids_of(REP)[0]]['level'] == 2 and inv[ids_of(AL)[0]]['level'] == 1      # the client shows it as it is ("Level: 2")
        assert pet.loadout()['lasers'] == [LF2, LF2] and pet.loadout()['gears'] == [AL, TL]
        # a P.E.T. item not fitted to the ship is seen in the inventory with the active ship's hangar; it is taken back to the inventory
        assert pr.hangar_map()[l2] == hangar
        move([g1], 'pet', 'inventory')
        assert pet.loadout()['generators'] == [] and g1 not in pr.hangar_map()
        move([g1], 'inventory', 'pet', slot='generators')
        i = len(sock.msgs)
        s.on_packet('HangarShipRenamePetRequest', 0, {'name': 'Sahin'}, None)
        s.on_packet('HangarShipRenamePetRequest', 0, {'name': 'Kartal'}, None)
        assert sock.first(i, 'HangarShipRenamePetCommand')['resultId'] == 1 and pr.d['pet']['name'] == 'Kartal'

        # ------------------------------------------------ space: launching
        assert pet.hp_max() == int(50000 * 1.01) and pet.shield_max() == 9000
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.LAUNCH)
        act = sock.first(i, 'PetHeroActivationCommand')
        assert act and act['petId'] == pet.pid and act['shipType'] == 12 and act['petLevel'] == 0 and act['petName'] == 'Kartal', act
        stt = sock.first(i, 'PetStatusCommand')
        assert stt['petHitPointsMax'] == pet.hp_max() and stt['petMaxFuel'] == 100000 and stt['petExperiencePointsUntilNextLevel'] == 8000
        gears = {g['gearType']['typeValue']: g['enabled'] for g in sock.all(i, 'PetGearAddCommand')}
        assert gears == {1: True, 2: True, 4: True, 5: True}, gears
        assert sock.first(i, 'PetGearSelectCommand')['gearType']['typeValue'] == PETM.PASSIVE        # notice 2026-10-28: it comes out passive
        assert pet.active and '0|A|STM|msg_pet_activated' in sock.legacy(i, '0|A|STM|')          # E9: the client's text
        i = len(sock.msgs)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.GUARD}, optParam=0)
        assert sock.legacy(i, '0|A|STM|') == ['0|A|STM|msg_pet_guard_mode_activated']

        # following: when the ship moves away the P.E.T. follows with MoveCommand
        i = len(sock.msgs)
        with w.lock:
            hx, hy = w.hero_pos()
            w.hero.go(hx + 1500, hy, pr.d['ship']['speed'], time.time())
        assert wait_for(lambda: any(f['userId'] == pet.pid for f in sock.all(i, 'MoveCommand')))
        # it stays behind even when it is in front in the direction the ship will go, it does not fly ahead of the ship; when the ship stops it is the follow distance behind (user
        # report 2026-10-24: it went to where the ship would arrive at the same speed by a shorter path and flew ahead)
        with w.lock:
            t0, spd, gap = time.time(), pet.speed(), PETM.PET['follow_distance']
            hx, hy = (int(v) for v in w.hero_pos(t0))
            w.hero, pet.mover, pet.next_follow = world.Mover(hx, hy), world.Mover(hx + gap, hy), 0
            w.hero.go(hx + 3000, hy, spd, t0)
            lead = []
            for k in range(int((w.hero.t1 - t0) / 0.5) + 6):
                pet.follow(t0 + k * 0.5)
                lead.append(pet.pos(t0 + k * 0.5 + 0.5)[0] - w.hero.pos(t0 + k * 0.5 + 0.5)[0])
            px, py = pet.pos(t0 + 60)
            w.hero, pet.mover, pet.next_follow = world.Mover(hx + 3000, hy), world.Mover(int(px), int(py)), 0
        assert all(-gap - 60 <= d <= 1 for d in lead[1:]), lead       # on arrival a moment a little further behind
        assert abs(px - (hx + 3000 - gap)) < 2 and abs(py - hy) < 2, (px, py)

        # protection: it fires at the ship's target, spends ammunition per laser; on a kill 5% of EP
        n = next(x for x in w.npcs.values() if x.d['hp'] < 3000)
        with w.lock:
            nx, ny = n.mover.pos(time.time())
            w.hero = world.Mover(int(nx) + 100, int(ny))
            pet.mover = world.Mover(int(nx) - 100, int(ny))
            n.next_think = time.time() + 600
            w.target, w.attacking = n.id, True
            w.next_laser = time.time() + 600                  # only the P.E.T. fires
            ammo = pr.d['selected']['laser']
            a0 = pr.ammo(ammo)
            pet.next_shot = 0
            i = len(sock.msgs)
            pet.fight(time.time())
        run = [f for f in sock.all(i, 'AttackLaserRunCommand') if f['attackerId'] == pet.pid]
        assert run and run[0]['targetId'] == n.id and pr.ammo(ammo) == a0 - 2, (run, pr.ammo(ammo), a0)
        # laser color: the ship's, with every ammo (LCB-10 red, blue with a full LF-3 set; MCB-25 blue, MCB-50 green, UCB-100 white, SAB, RSB,
        # event ammo); RSB-75 is a rapid salvo of 4 volleys that costs one shot of ammunition and ends when the P.E.T. stops firing
        ship_lasers, cap = pr.d['equipment']['laser'], pr.ship_row()['laser']
        hp, pr.d['ammunition'] = n.hp, dict(pr.d['ammunition'])

        def pet_colors(name, lasers, stop=False):
            key = 'ammunition_laser_' + name
            with w.lock:
                pr.d['equipment']['laser'], pr.d['selected']['laser'] = lasers, key
                pr.d['ammunition'][key] = 100
                n.hp, pet.next_shot, t0, k = 10 ** 6, 0, len(w.timers), len(sock.msgs)
                pet.fight(time.time())
                late = [t for t in w.timers[t0:] if t[1].__qualname__.startswith('World.rapid_volleys')]
                w.timers[:] = [t for t in w.timers if t not in late]
                if stop:
                    pet.stop_shooting()
                for _, fn in late:
                    fn()
                assert pr.ammo(key) == 98, (name, pr.ammo(key))
            return [f['laserColor'] for f in sock.all(k, 'AttackLaserRunCommand') if f['attackerId'] == pet.pid]
        lf1, lf3 = ['equipment_weapon_laser_lf-1'], ['equipment_weapon_laser_lf-3'] * cap
        assert pet_colors('lcb-10', lf1) == [0] and pet_colors('lcb-10', lf3) == [1]
        for name, want in PETM.ITEMS['laser_colors']['ammunition'].items():
            name = name.replace('ammunition_laser_', '')
            if name != 'lcb-10':
                assert pet_colors(name, lf1) == [want] * (4 if name == 'rsb-75' else 1), name
        assert [PETM.ITEMS['laser_colors']['ammunition']['ammunition_laser_' + a] for a in ('mcb-25', 'mcb-50', 'sab-50', 'rsb-75')] == [1, 2, 4, 6]
        assert pet_colors('rsb-75', lf1, stop=True) == [6]
        pr.d['equipment']['laser'], pr.d['selected']['laser'], n.hp = ship_lasers, ammo, hp
        pet.shooting = n.id                                   # as before the color checks
        ep = n.d['reward']['ep']
        i = len(sock.msgs)
        with w.lock:
            w.target = n.id                                   # the damage number shows only on the selected target
            w.hit_npc(n.id, 10 ** 6, 1, attacker=pet.pid)
        assert sock.first(i, 'AttackHitCommand')['attackerId'] == pet.pid
        # when the target dies the P.E.T.'s salvo stops (AttackAbortLaserCommand; the client has no handler for PetLaserAttackStopCommand):
        # otherwise the P.E.T. fired at a dead unit, off the map
        assert pet.shooting is None and any(f['uid'] == pet.pid for f in sock.all(i, 'AttackAbortLaserCommand'))
        assert wait_for(lambda: sock.first(i, 'PetExperiencePointsUpdateCommand'))
        assert pr.d['pet']['ep'] == int(ep * 0.05) and sock.first(i, 'PetExperiencePointsUpdateCommand')['maxExperiencePoints'] == 8000
        with w.lock:
            w.attacking, w.target = False, None
            msgs = pet.gain_xp(200000)                        # +10,000 -> level 1
        names = [m[0] for m in msgs]
        assert 'PetLevelUpdateCommand' in names and pr.d['pet']['level'] == 1 and pet.open_slots('lasers') == 2
        lvl = dict(msgs)['PetLevelUpdateCommand']
        assert lvl['petLevel'] == 1 and lvl['petExperiencePointsUntilNextLevel'] == 64000 and lvl['designId'] == 12

        # hangar (while the P.E.T. is in space): fitting a laser to the ship does not renew the P.E.T.; fitting to the P.E.T. renews the gears but if the look is the same
        # there is no PetLevelUpdateCommand (the client showed it with a level-up effect; user report 2026-10-19)
        l3 = pr.new_item(LF2)
        i = len(sock.msgs)
        move([l3], 'inventory', 'lasers')
        assert l3 in pr.config()['laser'] and 'HangarShipMoveItemsCommand' in sock.names(i)
        assert not {'PetLevelUpdateCommand', 'PetGearResetCommand'} & set(sock.names(i)), sock.names(i)
        move([l3], 'laser', 'inventory')
        assert not {'PetLevelUpdateCommand', 'PetGearResetCommand'} & set(sock.names(i)), sock.names(i)
        i = len(sock.msgs)
        move([l2], 'pet', 'inventory')                                    # the P.E.T.'s laser comes out, put back
        assert l2 not in pet.config(1)['lasers'] and 'PetGearResetCommand' in sock.names(i), sock.names(i)
        move([l2], 'inventory', 'pet', slot='lasers')
        assert l2 in pet.config(1)['lasers'] and sock.names(i).count('PetGearResetCommand') == 2
        assert 'PetLevelUpdateCommand' not in sock.names(i), sock.names(i)
        pet.look = None                                                   # the look counts as changed: the unit is rebuilt once (PR #12)
        i = len(sock.msgs)
        with w.lock:
            msgs = pet.refresh() + pet.refresh()
        names = [m[0] for m in msgs]
        assert names.count('PetHeroActivationCommand') == 1 and 'PetLevelUpdateCommand' not in names, names
        assert names.index('ShipRemoveCommand') < names.index('PetHeroActivationCommand') and dict(msgs)['PetHeroActivationCommand']['shipType'] == 12

        # fuel: spent per minute; 1,000 is bought with the shortcut (250 uridium, credits untouched: real recording); it stops when it runs out
        with w.lock:
            f0 = pr.d['pet']['fuel']
            pet.tick_t = time.time() - 60
            pet.tick(time.time())
        minutes = PETM.PET['levels'][1]['fuel_per_min']
        assert pr.d['pet']['fuel'] == f0 - minutes and minutes == 10, (f0, pr.d['pet']['fuel'])      # level 1: 10 per minute (recorded level 7: 33)
        c0, u0 = pr.d['pilot']['credits'], pr.d['pilot']['uridium']
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.HOTKEY_BUY_FUEL)
        assert pr.d['pet']['fuel'] == f0 - minutes + 1000 and pr.d['pilot']['credits'] == c0 and pr.d['pilot']['uridium'] == u0 - 250
        assert '0|A|STM|log_msg_bought_fuel_hotkey' in sock.legacy(i, '0|A|STM|')
        # also in the shop's PET/GEAR tab, at the shortcut's unit price (user report 2026-10-25: it was bought only automatically); at
        # most the depot's free room, the excess is not charged; not bought when the depot is full
        i = len(sock.msgs)
        req('ShopItemListRequest', category='petgear')
        it = {x['lootId']: x for x in sock.first(i, 'ShopItemListCommand')['itemList']}['resource_pet-fuel']
        f1, u1 = pr.d['pet']['fuel'], pr.d['pilot']['uridium']
        unit = s.shop.buy_price('resource_pet-fuel')[1]               # unit 0.25 U (5% off with Premium): not rounded up
        assert it['currency'] == 'real' and it['price'] == [round(unit, 4)] and 0.2 < it['price'][0] <= 0.25, it
        assert it['maxAmount'] == PETM.PET['max_fuel'] - f1, it
        i = len(sock.msgs)
        buy('resource_pet-fuel', 'petgear', n=500)
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 1 and sock.first(i, 'PetFuelUpdateCommand')['petFuelNow'] == f1 + 500
        assert pr.d['pet']['fuel'] == f1 + 500 and pr.d['pilot']['uridium'] == u1 - math.ceil(unit * 500 - 1e-9)
        assert pr.d['pilot']['credits'] == c0
        u2 = pr.d['pilot']['uridium']
        room = PETM.PET['max_fuel'] - pr.d['pet']['fuel']
        buy('resource_pet-fuel', 'petgear', n=10 ** 6)
        assert pr.d['pet']['fuel'] == PETM.PET['max_fuel'] and pr.d['pilot']['uridium'] == u2 - math.ceil(unit * room - 1e-9)
        u3 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        buy('resource_pet-fuel', 'petgear', n=10)
        assert sock.first(i, 'ShopItemBuyCommand')['resultId'] == 0 and pr.d['pilot']['uridium'] == u3
        with w.lock:
            pr.d['pet']['fuel'] = f1

        # aliens do not fire at the P.E.T. (in the real game only enemy players; user report 2026-10-24)
        n2 = next(x for x in w.npcs.values() if x.d['damage'] > 0)
        with w.lock:
            n2.mover = world.Mover(int(pet.pos(time.time())[0]) + 50, int(pet.pos(time.time())[1]))
            n2.next_think = time.time() + 600
            hp0, sh0 = pr.d['pet']['hp'], pr.d['pet']['shield']
            i = len(sock.msgs)
            for _ in range(20):
                w.npc_shoot(n2, time.time())
        assert not [f for f in sock.all(i, 'AttackLaserRunCommand') if f['targetId'] == pet.pid]
        assert (pr.d['pet']['hp'], pr.d['pet']['shield']) == (hp0, sh0)
        # the player can select and hit his own P.E.T. (for Kamikaze's health threshold): the shield first; when the health runs out it is destroyed, no reward
        ep0, cr0, ach0 = pr.d['pilot']['ep'], pr.d['pilot']['credits'], dict(pr.d.get('counters', {}).get('npc', {}))
        with w.lock:
            for x in w.npcs.values():
                x.next_think = time.time() + 600
            w.hero = world.Mover(*(int(v) for v in pet.pos(time.time())))
        i = len(sock.msgs)
        req('ShipSelectRequest', targetId=pet.pid, posX=0, posY=0, radius=0, targetX=0, targetY=0)
        sel = sock.first(i, 'ShipSelectionCommand')
        assert w.target == pet.pid and sel['userId'] == pet.pid and sel['hitpoints'] == hp0 and sel['hitpointsMax'] == pet.hp_max()
        req('AttackLaserRequest', targetId=pet.pid)
        assert w.attacking
        real_hit = world.COMBAT['laser_hit_chance']
        world.COMBAT['laser_hit_chance'] = 10.0
        with w.lock:
            w.next_laser = 0
            w.hero_laser(time.time())
        hits = [f for f in sock.all(i, 'AttackHitCommand') if f['victimId'] == pet.pid and f['attackerId'] == w.hid]
        assert hits and sock.last(i, 'PetHitpointsUpdateCommand') and sock.last(i, 'PetShieldUpdateCommand')
        assert pr.d['pet']['shield'] < sh0 or pr.d['pet']['hp'] < hp0
        # destruction and repair (level 1 is free)
        with w.lock:
            pr.d['pet']['hp'], pr.d['pet']['shield'] = 1, 0
            i = len(sock.msgs)
            for _ in range(5):
                w.next_laser, w.ammo_ready = 0, {}
                w.hero_laser(time.time())
        world.COMBAT['laser_hit_chance'] = real_hit
        assert not pet.active and pr.d['pet']['destroyed'] and not w.attacking
        assert any(f['uid'] == w.hid for f in sock.all(i, 'AttackAbortLaserCommand'))
        assert (pr.d['pilot']['ep'], pr.d['pilot']['credits']) == (ep0, cr0) and pr.d.get('counters', {}).get('npc', {}) == ach0
        assert sock.first(i, 'PetIsDestroyedCommand')['destroyedType'] == 0 and sock.first(i, 'PetUIRepairButtonCommand')['enabled']
        assert sock.last(i, 'PetInitializationCommand')['petIsAlive'] is False
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.LAUNCH)            # does not launch while destroyed
        assert not pet.active and not sock.first(i, 'PetHeroActivationCommand')
        req('PetRequest', petRequestType=PETM.REPAIR_DESTROYED)
        assert 'PetRepairCompleteCommand' in sock.names(i) and not pr.d['pet']['destroyed']
        assert pr.d['pet']['hp'] == int(pet.hp_max() * PETM.PET['repair_hp'])          # returns with the maximum health times repair_hp

        # automatic box collector: goes to a box in range and takes it
        with w.lock:
            hx, hy = (int(v) for v in w.hero_pos())
            w.hero = world.Mover(hx, hy)
            for x in w.npcs.values():
                x.engaged = False
        req('PetRequest', petRequestType=PETM.LAUNCH)
        assert pet.active
        with w.lock:
            w.boxes.clear()                                   # the map's random boxes: a nearer one was taken too and its credits counted
            c1 = pr.d['pilot']['credits']
            h = w.drop_box('BONUS_BOX', hx + 300, hy, ('credits', 777), None)
            i = len(sock.msgs)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.AUTO_LOOT}, optParam=0)
        assert sock.first(i, 'PetGearSelectCommand')['gearType']['typeValue'] == PETM.AUTO_LOOT
        assert wait_for(lambda: h not in w.boxes, 8), 'the box was not collected'
        assert pr.d['pilot']['credits'] == c1 + 777
        assert any(f['userId'] == pet.pid and f['x'] == hx + 300 for f in sock.all(i, 'MoveCommand'))
        # the collection beam is from the P.E.T., with the beam sound (mode 1); it used to go from the ship and with the last clicked object's sound (0 = laser)
        beams = [m for m in sock.legacy(i, '0|A|SLA|')]
        assert beams and all(b == '0|A|SLA|1|%d' % pet.pid for b in beams), beams
        # automatic ore collector
        with w.lock:
            w.ores.clear()
            w.ore_fields = [(hx, hy)]
            oh = w.add_ore(0)
            w.ores[oh].update(x=hx - 250, y=hy)
            c0 = pr.ore_count(0)                              # earlier cargo boxes may have brought ore too
        i = len(sock.msgs)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.AUTO_RESOURCE}, optParam=0)
        assert wait_for(lambda: oh not in w.ores and pr.ore_count(0) > c0, 8), 'the ore was not collected'
        assert '0|A|SLA|1|%d' % pet.pid in sock.legacy(i, '0|A|SLA|')                      # the beam is from the P.E.T. for ore too
        # an unusable gear cannot be selected (the repair gear is not fitted)
        i = len(sock.msgs)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.REPAIR_PET}, optParam=0)
        assert pr.d['pet']['gear'] == PETM.AUTO_RESOURCE

        # enemy locator (G-EL): the target list is the client NPC ids of the enemies on the map (the client names the value NPC id; the ship model showed another ship:
        # Streuner's model 84 = "Saturn Vengeance"); friendly and id-less ones are absent
        buy(EL, 'petgear')
        move([ids_of(TL)[0]], 'pet', 'inventory')
        i = len(sock.msgs)
        move([ids_of(EL)[0]], 'inventory', 'pet', slot='gears')
        assert pet.loadout()['gears'] == [AL, EL]
        loc = [f for f in sock.all(i, 'PetLocatorGearInitializationCommand') if f['locatorType']['typeValue'] == PETM.ENEMY_LOCATOR]
        with w.lock:
            want = sorted({int(x.d['npc_id']) for x in w.npcs.values() if x.alive and x.d.get('npc_id') and not x.d.get('friendly')})
            models = sorted({int(x.model) for x in w.npcs.values()})
        assert loc and loc[-1]['possibleTargetValues'] == want and want != models, (loc, want, models)
        assert any(x.tip == '84' for x in w.npcs.values()) and 1 in want and 84 not in want      # Streuner: npcId 1
        with w.lock:
            hx, hy = (int(v) for v in w.hero_pos())
            assert pet.locator_msgs(changed=True) == []                                   # unchanged: not sent
            friendly = w.spawn_npc_at(vortex.ZONE_TYPE, hx + 300, hy)                            # Vortex's invisible friendly anchor
            assert pet.locator_msgs(changed=True) == []
            cub = w.spawn_npc_at('80', hx + 600, hy)                                      # a type not on the map: Cubikon (13)
            cub.next_think = time.time() + 600
            msgs = pet.locator_msgs(changed=True)
        assert [m[0] for m in msgs] == ['PetLocatorGearInitializationCommand'] and 13 in msgs[0][1]['possibleTargetValues']
        assert 13 not in want
        i = len(sock.msgs)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.ENEMY_LOCATOR}, optParam=13)
        sel = sock.first(i, 'PetGearSelectCommand')
        assert sel['gearType']['typeValue'] == PETM.ENEMY_LOCATOR and sel['optionalParams'] == [13]
        with w.lock:
            i = len(sock.msgs)
            pet.each_second(time.time())
        cx, cy = cub.mover.pos(time.time())
        assert sock.last(i, 'PetGearLocatorUpdate') == {'x': int(cx), 'y': int(cy)}, sock.all(i, 'PetGearLocatorUpdate')
        with w.lock:
            w.remove_npc(cub)
            w.remove_npc(friendly)
            assert pet.locate_target(PETM.ENEMY_LOCATOR, 13) is None
            msgs = pet.locator_msgs(changed=True)
        assert len(msgs) == 1 and msgs[0][1]['possibleTargetValues'] == want

        # stopping: if the player fires at his P.E.T. his laser stops too (otherwise the fire at the shield unit goes on)
        req('ShipSelectRequest', targetId=pet.pid, posX=0, posY=0, radius=0, targetX=0, targetY=0)
        req('AttackLaserRequest', targetId=pet.pid)
        assert w.attacking and w.target == pet.pid
        w.last_combat = time.time()                          # forum 127074: it cannot be closed while in combat
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.DEACTIVATE)
        assert pet.active and '0|A|STM|msg_pet_in_combat' in sock.legacy(i, '0|A|STM|')
        w.last_combat = pet.last_fight = 0
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.DEACTIVATE)
        assert not pet.active and sock.first(i, 'PetDeactivationCommand')['petId'] == pet.pid
        assert '0|A|STM|msg_pet_deactivated' in sock.legacy(i, '0|A|STM|')
        with w.lock:
            w.next_laser = 0
            w.hero_laser(time.time())
        assert not w.attacking and any(f['uid'] == w.hid for f in sock.all(i, 'AttackAbortLaserCommand'))
        req('PetRequest', petRequestType=PETM.TOGGLE)
        assert pet.active and pet.d['gear'] == PETM.PASSIVE        # notice 2026-10-27: E always launches in passive mode
        # when closed, R (protection shortcut) and the gear key launch the P.E.T. with that gear
        for kind, how, want in ((PETM.HOTKEY_GUARD, None, PETM.GUARD), (None, PETM.AUTO_LOOT, PETM.AUTO_LOOT)):
            pet.deactivate()
            i = len(sock.msgs)
            if kind is not None:
                req('PetRequest', petRequestType=kind)
            else:
                req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': how}, optParam=0)
            assert pet.active and pet.d['gear'] == want and sock.first(i, 'PetHeroActivationCommand'), (kind, how)
        req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': PETM.GUARD}, optParam=0)

        # map change: it comes out again when ready
        g = w.gates[0]
        i = len(sock.msgs)
        s.change_map(g['target'], g)
        assert not pet.active
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert pet.active and s.world is not w and pet.w is s.world and sock.first(i, 'PetHeroActivationCommand')
        assert sock.first(i, 'PetInitializationCommand')['hasPet'] is True        # the template in the login bundle comes from the profile
        assert '0|A|STM|msg_pet_activated' not in sock.legacy(i, '0|A|STM|')             # no line on re-launch
        w = s.world

        # a warning when fuel runs low (10% of the maximum)
        with w.lock:
            pr.d['pet']['fuel'] = 10001
            pet.fuel_clock, pet.tick_t = 2, time.time()
            i = len(sock.msgs)
            pet.tick(time.time())
        assert pet.active and sock.legacy(i, '0|A|STM|') == ['0|A|STM|msg_pet_running_out_of_fuel']

        # it stops when the fuel runs out
        with w.lock:
            pr.d['pet']['fuel'] = 1
            pet.tick_t = time.time() - 60
            i = len(sock.msgs)
            pet.tick(time.time())
        assert not pet.active and 'PetOutOfFuelCommand' in sock.names(i) and sock.first(i, 'PetDeactivationCommand')
        assert '0|A|STM|msg_pet_out_of_fuel' in sock.legacy(i, '0|A|STM|')
        i = len(sock.msgs)
        req('PetRequest', petRequestType=PETM.LAUNCH)
        assert not pet.active and '0|A|STM|msg_pet_no_fuel_to_launch' in sock.legacy(i, '0|A|STM|')

        # ------------------------------------------------ drone designs
        for _ in range(8):
            pr.add_drone('drone_flax')
        u2 = pr.d['pilot']['uridium']
        for _ in range(8):
            buy(HAVOC, 'customization')
        buy(BAT, 'customization')
        assert pr.d['pilot']['uridium'] == u2 - 800000 - 50000 and len(ids_of(HAVOC)) == 8
        drones = [x['uid'] for x in pr.d['drones']]
        i = len(sock.msgs)
        for d, iid in zip(drones[:7], ids_of(HAVOC)):
            move([iid], 'inventory', 'drone', drone=d, slot='design')
        assert pr.mods().get('drone_laser', 0) == 0                                  # 7/8: no set bonus
        move([ids_of(HAVOC)[7]], 'inventory', 'drone', drone=drones[7], slot='design')
        assert abs(pr.mods()['drone_laser'] - 0.10) < 1e-9 and not pr.mods().get('laser')     # only to the drones' lasers
        move([ids_of(BAT)[0]], 'inventory', 'drone', drone=drones[0], slot='visual')
        assert pr.drone_design_id(pr.drone(drones[0]), 'visual') == ids_of(BAT)[0]
        assert sock.legacy(i, '0|n|d|')[-1].startswith('0|n|d|%d|%d|1|1|1|12|1|1|1|0' % (pr.user_id, pr.d.get('formation', 0)))
        dc = sock.last(i, 'HangarShipEquipmentCommand')['droneConfigs'][0]['setDroneEquipment'][0]
        assert dc['design'] == [ids_of(HAVOC)[0]] and dc['visual'] == [ids_of(BAT)[0]]
        # a design is fitted only to a drone; when put back in the inventory the set breaks
        i = len(sock.msgs)
        move([ids_of(HAVOC)[0]], 'drone', 'inventory')
        assert pr.mods().get('drone_laser', 0) == 0 and not pr.drone_design_id(pr.drone(drones[0]), 'design')
        move([ids_of(HAVOC)[0]], 'inventory', 'pet', slot='gears')
        assert sock.last(i, 'HangarShipMoveItemsCommand')['result'] == 0
        # Hercules: +15% to that drone's shield generator
        buy(HERC, 'customization')
        g2 = pr.new_item(PRV)
        move([g2], 'inventory', 'drone', drone=drones[0], slot='default')
        sh0 = s.shop.stats()['shield_max']
        move([ids_of(HERC)[0]], 'inventory', 'drone', drone=drones[0], slot='design')
        sh1 = s.shop.stats()['shield_max']
        assert sh1 - sh0 == int(9000 * 0.15) or abs((sh1 - sh0) - 9000 * 0.15) <= 1, (sh0, sh1)

        # the P.E.T. state at login comes from the profile
        login = dict(s.with_quests(game.login_batch('entry')))
        pi = login['PetInitializationCommand']
        assert (pi['hasPet'], pi['hasFuel'], pi['petIsAlive']) == (True, False, True), pi
    finally:
        if s.world:
            s.world.stop()
    print('OK: P.E.T. purchase, gear/protocol/design purchase, hangar (look, config, fitting, full slot, same gear, opening a slot, name), '
          'launching and gears, following, protection fire and ammunition, EP share and level, fuel (use, buying, running out), damage, '
          'destruction and repair, automatic box/ore, enemy locator, stopping, map change, drone designs (slots, string, Havoc set, Hercules) '
          '(%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
