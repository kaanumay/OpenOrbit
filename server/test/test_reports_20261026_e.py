"""Reports E (2026-10-26) - Galaxy Trek Claim, partial pickup of a cargo box, the P.E.T. Cargo Trader and the HM-7 trade window:
- #5  the client sends the Claim request as {action 3, id 0, count = required planets} (UIActivityWindowSystem.SendSpaceSearchRequest);
- #6  the contents of a box that do not fit the cargo stay in the box on the ground (the box is not deleted, no RemoveCollectableCommand); counters when the box empties;
- #16 on selecting G-TRA OreTradeInfoCommand (TradeType.PET); the HM-7 icon opens OreTradeInfoCommand (TradeType.DRONE, remaining uses);
      G-AL stays passive when idle (a single mode in the real game; decision: not changed).
Reproduction scripts and evidence: bildirimler/2026-10-26/E_trek_kargo_pet.md (archived: belgeler/arsiv/OZET.md).

Usage: python -I test_reports_20261026_e.py
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import test_pve_events as T   # (shared layout: fake socket, Session, new_profile, world)
import protocol as P              # noqa: E402
import galaxy_trek as GTR         # noqa: E402
import world                      # noqa: E402
import pet as PETM                # noqa: E402
import extras as EX               # noqa: E402
import combat_items as CIT           # noqa: E402


def trek():
    """#5: Claim {action 3, id 0, count N} (passed through the wire); the old assumption (id = N) no longer gives a reward."""
    T.events('galaxy_trek')
    pr = T.new_profile('be_trek')
    g = GTR.GalaxyTrek(pr, T.shop(pr), lambda s: None)
    g.titles = lambda key: []
    g.login_msgs()
    st = pr.d['galaxy_trek']
    st['done'], st['planet'] = 16, 17
    wire = P.decode_message(P.encode_message('SpaceSearchRequest', {'action': 3, 'id': 0, 'count': 3}))[2]
    assert wire.get('count') == 3 and not wire.get('id'), wire
    before = pr.ammo('ammunition_laser_ucb-100')
    T.rts(g.handle('SpaceSearchRequest', {'action': 3, 'id': 3, 'count': 0}))             # the old assumption: id alone gives no reward
    assert pr.ammo('ammunition_laser_ucb-100') == before and not st['claimed']
    T.rts(g.handle('SpaceSearchRequest', wire))                                           # the client's real request
    assert pr.ammo('ammunition_laser_ucb-100') == before + 20000 and st['claimed'] == [2], st['claimed']
    T.rts(g.handle('SpaceSearchRequest', wire))                                           # not a second time
    assert pr.ammo('ammunition_laser_ucb-100') == before + 20000 and st['claimed'] == [2]
    T.rts(g.handle('SpaceSearchRequest', P.decode_message(P.encode_message('SpaceSearchRequest', {'action': 3, 'id': 0, 'count': 16}))[2]))
    assert st['claimed'] == [2, 7], st['claimed']                                           # 16 planets: step 7 (title)
    T.events()
    print('#5 Galaxy Trek Claim: OK')


def cargo():
    """#6: as much as fits the cargo is taken, the rest stays in the box on the ground; counters when the box empties."""
    T.events()
    pr = T.new_profile('be_cargo')
    pr.d.setdefault('settings', {}).setdefault('gameplaySettingsModule', {})['autoRefinement'] = False    # pure state
    w, sent = T.world(pr, 5)
    try:
        calls, aches = [], []
        quest, ach = w.quest, pr.ach
        w.quest = lambda kind, **kw: (calls.append((kind, kw)), quest(kind, **kw))[1]
        pr.ach = lambda *a, **kw: (aches.append((a, kw)), ach(*a, **kw))[1]
        cap = pr.d['ship']['cargoSpaceMax']
        pr.add_ores({1: cap - 100})                                                   # 100 spaces free
        hx, hy = w.hero_pos()
        with w.lock:
            h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'0': 150, '2': 100}, None)      # 250 units
            w.seen_items.add(h)

        def take():
            i = len(sent)
            w.collect({'itemHash': h, 'boxX': int(hx), 'boxY': -int(hy), 'posX': int(hx), 'posY': 0})
            return [n for n, f in sent[i:]], [f['message'] for n, f in sent[i:] if n == 'LegacyModule']

        ns, leg = take()                                                                 # 1) 100 fits: in proportion, 60 Prometium + 40 Terbium
        assert h in w.boxes and w.boxes[h]['contents'] == {'0': 90, '2': 60}, w.boxes.get(h)
        assert pr.ore_count(0) == 60 and pr.ore_count(2) == 40 and pr.cargo_free() == 0
        assert 'RemoveCollectableCommand' not in ns and 'LMCollectResourcesCommand' in ns, ns
        assert '0|A|STM|loadfull' in leg, leg                                          # "Cargo bay is full."
        assert not [c for c in calls if c[0] == 'cargo'] and not aches, (calls, aches)    # the box did not empty: no counter
        assert sum(c[1]['amount'] for c in calls if c[0] == 'loot') == 100, calls      # the ore taken still counts
        ns, leg = take()                                                                 # no space: the box stays in place, only a warning
        assert w.boxes[h]['contents'] == {'0': 90, '2': 60} and 'RemoveCollectableCommand' not in ns and '0|A|STM|loadfull' in leg
        pr.remove_ores({1: 100})                                                       # 2) 100 room: 60 Prometium + 40 Terbium again
        ns, leg = take()
        assert w.boxes[h]['contents'] == {'0': 30, '2': 20} and pr.ore_count(0) == 120 and pr.ore_count(2) == 80 and 'RemoveCollectableCommand' not in ns, (w.boxes.get(h), pr.ore_count(0), pr.ore_count(2))
        pr.remove_ores({1: 100})                                                       # 3) 100 spaces: the last part, the box goes away
        ns, leg = take()
        assert h not in w.boxes and 'RemoveCollectableCommand' in ns and pr.ore_count(0) == 150 and pr.ore_count(2) == 100, (w.boxes.get(h), ns)
        assert len([c for c in calls if c[0] == 'cargo']) == 1 and len(aches) == 1 and aches[0][0][0] == 'box'
        # bonus multiplier (Tractor Beam, x1.5): the base units deducted from the box are proportional to the ore taken (the total does not vanish)
        mods = pr.mods
        pr.mods = lambda: dict(mods(), cargo_box=0.5)
        pr.remove_ores({1: 10})                                                        # free space 50 -> 60
        assert pr.cargo_free() == 60
        with w.lock:
            h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'0': 100}, None)            # 100 x 1.5 = 150 Prometium
            w.seen_items.add(h)
        ns, leg = take()
        assert w.boxes[h]['contents'] == {'0': 60} and pr.ore_count(0) == 210, (w.boxes.get(h), pr.ore_count(0))   # 60 taken, 40 base units deducted
        pr.mods = mods
    finally:
        w.stop()
    print('#6 Partial cargo box pickup: OK')


def pet_and_hm7():
    """#16: on selecting G-TRA the trade window (TradeType.PET = 3); the HM-7 icon the trade window (TradeType.DRONE = 2); G-AL passive."""
    T.events()
    pr = T.new_profile('be_pet', level=25, map_id=5)
    pr.d['pet'] = PETM.new_pet(pr)
    pr.d['pet']['level'] = 10
    pr.d['pet']['fuel'] = 50000
    o = T.Session(pr)
    try:
        s, w, pet = o.s, o.s.world, o.s.pet
        cfg = pet.config()
        cfg['lasers'].append(pr.new_item('equipment_weapon_laser_lf-3'))
        for loot, lv in (('equipment_petgear_g-al1', 3), ('equipment_petgear_g-tra1', 3)):
            cfg['gears'].append(pr.new_item(loot, lv))
        with w.lock:
            w.hero = world.Mover(15000, 8000)                                          # open space: outside the station
        assert not w.at_trade()
        names_ = lambda i: [n for n, f in o.sock.msgs[i:]]
        info = lambda i: [f for n, f in o.sock.msgs[i:] if n == 'OreTradeInfoCommand']
        sec = lambda gear: o.req('PetGearActivationRequest', gearTypeToActivate={'_': 'PetGearTypeModule', 'typeValue': gear}, optParam=0)
        # on selecting G-TRA the OreTradeInfoCommand (TradeType.PET) that opens the client's trade window goes out
        o.req('PetRequest', petRequestType=PETM.LAUNCH)
        assert pet.active
        i = o.mark()
        sec(PETM.TRADE_POD)
        assert 'PetTradeWindowShowCommand' in names_(i) and len(info(i)) == 1, names_(i)
        assert info(i)[0]['type'] == world.TRADE_PET == 3 and info(i)[0]['remainingCharges'] == 0
        sell = lambda n=10: o.req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': n})
        legacy_ = lambda i: [f['message'] for n, f in o.sock.msgs[i:] if n == 'LegacyModule']
        assert pet.trade_fuel() == 50 and pet.gear(PETM.TRADE_POD)['trade_fuel'] == 50           # a one-time cost (adaptation, items.json)
        pr.add_ores({1: 10})
        c0 = pr.d['pilot']['credits']
        pet.d['fuel'] = 40000
        sell()
        assert pr.d['pilot']['credits'] > c0 and pet.trading and pet.trade_ready == 0     # sale; the window stays open (sells as much as wanted)
        pet.trade_close(time.time())                                                   # window closed: Passive mode and cooldown (pet.trade_close)
        assert pet.d['gear'] == PETM.PASSIVE and pet.trade_ready > time.time()
        assert 39948 <= pet.d['fuel'] <= 39950, pet.d['fuel']                         # the sale took 50 fuel (+ driving consumption < 2)
        i = o.mark()
        sec(PETM.TRADE_POD)                                                            # on cooldown: the selection is rejected, the window does not open
        assert not info(i), info(i)
        # if the fuel is not enough the selection is rejected (the client's msg_pet_no_fuel_to_activate), the window does not open
        pet.trade_ready, pet.d['fuel'] = 0, 49
        i = o.mark()
        sec(PETM.TRADE_POD)
        assert not info(i) and not pet.trading and pet.d['gear'] != PETM.TRADE_POD and '0|A|STM|msg_pet_no_fuel_to_activate' in legacy_(i), names_(i)
        # if the fuel runs out while selected the sale is rejected: credits, ore and fuel stay the same, the gear stays selected
        pet.d['fuel'] = 5000
        sec(PETM.TRADE_POD)
        assert pet.trading and pet.d['gear'] == PETM.TRADE_POD
        pet.d['fuel'] = 49
        pr.add_ores({1: 10})
        c0, ore0, i = pr.d['pilot']['credits'], pr.ore_count(1), o.mark()
        sell()
        assert pr.d['pilot']['credits'] == c0 and pr.ore_count(1) == ore0 and pet.trading and pet.trade_ready == 0
        assert '0|A|STM|msg_pet_no_fuel_to_activate' in legacy_(i) and pet.d['fuel'] <= 49
        pet.d['fuel'] = 100                                                           # the fuel is enough: the sale happens, 50 drops
        i = o.mark()
        sell()
        assert pr.d['pilot']['credits'] > c0 and 48 <= pet.d['fuel'] <= 50 and pet.trading, pet.d['fuel']
        assert 'PetFuelUpdateCommand' in names_(i)                                      # the fuel gauge updates at once
        i = o.mark()
        sec(PETM.AUTO_LOOT)                                                            # another module ends the trade: the P.E.T. is hidden, locked
        assert not info(i) and not pet.trading and not pet.active and pet.trade_ready > time.time()
        pet.trade_ready = 0                                                            # the cooldown ended: the lock opens, it is brought out again
        with w.lock:
            pet.tick(time.time())
        assert not pet.trade_wait
        o.req('PetRequest', petRequestType=PETM.LAUNCH)
        i = o.mark()
        sec(PETM.AUTO_LOOT)
        assert pet.active and not info(i) and pet.d['gear'] == PETM.AUTO_LOOT
        # G-AL is a single mode (official Pet 10 FAQ): with a target but no box the P.E.T. does not fire (decision: not changed)
        with w.lock:
            hx, hy = w.hero_pos()
            n = w.spawn_npc_at(next(iter(w.CFG_TYPES)), hx + 400, hy)
            n.engaged = True
            n.next_think = time.time() + 600
            w.target, w.attacking = n.id, True
            w.boxes.clear()
        for k in range(6):
            with w.lock:
                pet.tick(time.time() + k * 0.3)
        assert pet.shooting is None
        # HM-7 trade drone: if it is not in the inventory either the icon is not visible, no window on click; when bought it works even if not attached
        hm7 = CIT.HM7
        assert not pr.menu_status(hm7)['visible'] and not pr.menu_status(hm7)['activatable']
        i = o.mark()
        o.req('MenuActionRequest', menuItemId=hm7, actionType=0)
        assert not info(i)
        pr.new_item(hm7)                                                               # in the inventory (not attached)
        st = pr.menu_status(hm7)
        assert st['visible'] and st['available'] and st['activatable'] and st['counterValue'] == 100, st
        assert all(l.get('baseKey') != 'ttip_cpu_not_equipped' for l in st['toolTipItemBar']['commandList'])
        i = o.mark()
        o.req('MenuActionRequest', menuItemId=hm7, actionType=0)
        assert len(info(i)) == 1 and info(i)[0]['type'] == world.TRADE_DRONE == 2 and info(i)[0]['remainingCharges'] == 100, info(i)
        assert w.trade_info()[1]['prometiumPrice'] > 0
        pr.add_ores({1: 10})
        c0 = pr.d['pilot']['credits']
        o.req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': 10})
        assert pr.d['pilot']['credits'] > c0 and EX.uses(pr, hm7) == 99
        EX.use(pr, hm7, 98)                                                            # last use: a sale makes the icon passive at once
        pr.add_ores({1: 10})
        i = o.mark()
        o.req('TradeSellOreRequest', toSell={'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 1}, 'count': 10})
        st = [f for n, f in o.sock.msgs[i:] if n == 'MenuItemStatusCommand' and f['menuItemId'] == hm7]
        assert EX.uses(pr, hm7) == 0 and st and not st[-1]['activatable'], (EX.uses(pr, hm7), st)
        i = o.mark()                                                                   # the uses ran out: the window does not open, the icon closes
        o.req('MenuActionRequest', menuItemId=hm7, actionType=0)
        assert not info(i) and not pr.menu_status(hm7)['activatable']
    finally:
        o.stop()
    print('#16 Cargo Trader window, HM-7 trade window, Auto Looter passive: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    trek()
    cargo()
    pet_and_hm7()
    print('OK: Galaxy Trek Claim, partial cargo box pickup, P.E.T. Cargo Trader, HM-7, Auto Looter passive')
    sys.stdout.flush()
    os._exit(0)
