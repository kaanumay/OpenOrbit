"""O5 - Clan Battle Station test (roadmap O5, 2026-10-18; without a client):
- CBS-1: data (23 asteroids, 11 modules), turning the modules in storage into instances, the asteroid presence on the map, the window data on approach
  (clanless: NoClan), module attach rules (center/satellite slot, kind limit, a single setup at a time, on another asteroid, destroyed),
  setup time, progress, Build, build time, the center and satellites once built, the galaxy map (StarmapStationCommand);
- CBS-2: deflector (fills while off, prime time x5, turns on, Deactivate, forced off when it ends), boosters (from 1% to the maximum
  in 20 hours; honor and EP everywhere, damage on the station's map), ore sale at the station (10%), emergency repair, module swap (4 min),
  removal, repair of a destroyed module in the hangar;
- CBS-3: a raid at prime time while the deflector is off, aliens hit the modules, weapon modules fire, the station falls when the center is destroyed;
- CBS-4: a virtual rival advances and builds a station, hits on the rival station (deflector), module and center destruction rewards;
- the clan tab and the log, the GM console, requests in the session.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_cbs.py
"""
import json, math, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_o5_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import shop as SHP           # noqa: E402
import cbs as CBS             # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def rts(msgs):
    for n, f in msgs:
        rt(n, f)
    return msgs


def names(msgs):
    return [n for n, f in msgs]


def texts(msgs):
    return json.dumps(msgs, ensure_ascii=False)


def new_profile(name, map_id=5, clan=True):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, level=25, premium=True, factionId=2)
    pr.d['position'].update(mapId=map_id)
    if clan:
        pr.d['clan'] = {'id': 77, 'tag': 'TST', 'name': 'Test Clan', 'company': 2, 'treasury': 0}
        pr.d['pilot'].update(clanId=77, clanTag='TST')                  # like the clan login sync (CBS boosters need a clan)
    pr.hint = lambda kind: []
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    return m


def world(pr, map_id):
    sent = []
    w = world_module.World(pr, lambda m: sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, None)
    return w, sent


def at(w, aid, dx=0):
    x, y = CBS.position(aid)
    w.hero = world_module.Mover(x + dx, y)


def give_set(pr):
    for loot, md in CBS.MODS.items():
        pr.add_resource(loot, 8 if md['max_count'] > 1 else 1)


def by_loot(c, loot):
    return [int(i) for i, m in sorted(c.st['modules'].items(), key=lambda kv: int(kv[0])) if m['loot'] == loot]


def fill(c, aid, now=None):
    """All slots: 0 Hull, 1 Deflector, 2-9 satellites (the setup finishes at once)."""
    loots = ['module_hulm-1', 'module_defm-1', 'module_ltm-lr', 'module_ltm-mr', 'module_ltm-hr', 'module_ram-la', 'module_ram-ma',
             'module_repm-1', 'module_honm-1', 'module_xpm-1']
    used = set()
    for slot, loot in enumerate(loots):
        iid = next(i for i in by_loot(c, loot) if i not in used and not c.where(i))
        used.add(iid)
        out = rts(c.equip(aid, iid, slot, False))
        assert names(out)[0] in ('AsteroidProgressCommand', 'BattleStationStatusCommand'), (slot, out)
        c.ast(aid)['slots'][str(slot)]['install_end'] = 0


def cbs1():
    assert len(CBS.ASTEROIDS) == 23 and len(CBS.MODS) == 11 and CBS.BY_MAP[5] == [] if 5 in CBS.BY_MAP else True
    aid = next(k for k, a in CBS.ASTEROIDS.items() if H.name(a['map']) == '2-3')            # Fornax
    pr = new_profile('c1', map_id=CBS.ASTEROIDS[aid]['map'])
    m = shop(pr)
    c = CBS.Cbs(pr, m, lambda s: None)
    give_set(pr)
    assert len(c.st['modules']) == 3 + 8 * 5 + 3 and not any(l in pr.d.get('other_items', {}) for l in CBS.MODS)
    w, sent = world(pr, CBS.ASTEROIDS[aid]['map'])
    msgs = rts(c.attach(w))
    assert [f['type']['typeValue'] for n, f in msgs if n == 'AssetCreateCommand'] == [CBS.ASTEROID]
    assert msgs[-1][1]['assetId'] == CBS.asset_id(aid) and msgs[-1][1]['designId'] == 1
    # window data on approach
    at(w, aid, 2000)
    assert not rts(c.tick(time.time()))
    at(w, aid, 100)
    out = rts(c.tick(time.time()))
    ui = next(f for n, f in out if n == 'BattleStationBuildingUiInitializationCommand')
    assert ui['battleStationId'] == aid and len(ui['availableModules']['modules']) == 46 and 'MapAssetActionAvailableCommand' in names(out)
    at(w, aid, 3000)
    out = rts(c.tick(time.time()))
    assert ('OutOfBattleStationRangeCommand', {'battleStationId': CBS.asset_id(aid)}) in out
    at(w, aid)
    c.tick(time.time())
    # attach rules
    hull = by_loot(c, 'module_hulm-1')[0]
    laser = by_loot(c, 'module_ltm-lr')
    assert rt(*c.equip(aid, laser[0], 0, False)[0])['type'] == CBS.E['HUB_ONLY']
    assert rt(*c.equip(aid, hull, 3, False)[0])['type'] == CBS.E['SATELLITE_ONLY']
    rts(c.equip(aid, hull, 0, False))
    assert c.where(hull) == (aid, 0)
    assert rt(*c.equip(aid, laser[0], 2, False)[0])['type'] == CBS.E['EQUIP_OF_SAME_PLAYER_RUNNING']      # a single setup at a time
    c.ast(aid)['slots']['0']['install_end'] = 0
    assert abs(c.own_progress(aid) - 0.1) < 1e-9
    rep = by_loot(c, 'module_repm-1')[0]
    rts(c.equip(aid, rep, 2, False))
    assert 'msg_station_module_install_aborted' in texts(c.unequip(aid, rep))      # E9: removed while the setup was running
    rts(c.equip(aid, rep, 2, False))
    c.ast(aid)['slots']['2']['install_end'] = 0
    rep2 = dict(c.module(rep))
    c.st['order'] += 1
    c.st['modules'][str(CBS.ITEM_BASE + 999)] = rep2
    assert rt(*c.equip(aid, CBS.ITEM_BASE + 999, 3, False)[0])['type'] == CBS.E['MAX_NUMBER_OF_MODULE_TYPE_EXCEEDED']
    del c.st['modules'][str(CBS.ITEM_BASE + 999)]
    rts(c.unequip(aid, rep))
    assert not c.where(rep)
    # all slots, Build
    rts(c.unequip(aid, hull))
    fill(c, aid)
    assert c.own_progress(aid) == 1.0
    p = rt(*c.progress_msg(aid))
    assert p['buildButtonActive'] and p['ownProgress'] == 1.0 and len(p['state']['modules']) == 10
    out = rts(c.build(aid, 15))
    assert out[0][0] == 'BattleStationBuildingStateCommand' and out[0][1]['totalSeconds'] == 900
    assert rt(*c.build(aid, 15)[0])['type'] == CBS.E['STATION_ALREADY_BUILDING']
    assert names(c.ui_msgs(aid)) == ['BattleStationBuildingStateCommand']
    c.ast(aid)['build_end'] = time.time() - 1
    sent.clear()
    out = rts(c.tick(time.time()))
    a = c.ast(aid)
    assert a['state'] == 'built' and a['deflector']['on'] and a['deflector']['sec'] == 1440 * 60     # forum 127469: open, 1440 min
    kinds = [f['type']['typeValue'] for n, f in out if n == 'AssetCreateCommand']
    assert kinds.count(CBS.BATTLESTATION) == 1 and kinds.count(CBS.SATELLITE) == 8 and 'msg_station_accomplished' in texts(out)
    satellite = next(f for n, f in out if n == 'AssetCreateCommand' and f['type']['typeValue'] == CBS.SATELLITE)
    assert satellite['designId'] in (3, 4, 5, 6, 7, 8, 9, 11) and satellite['clanTag'] == 'TST'
    assert names(c.ui_msgs(aid)) == ['BattleStationManagementUiInitializationCommand', 'AvailableModulesCommand']
    # galaxy map
    tpl = next(mm for mm in game.TEMPLATE.entry['entry'] if mm.get('_m') == 'StarmapStationCommand')
    rep_ = rts(c.login_replace('StarmapStationCommand', tpl))[0][1]
    row = next(s for s in rep_['stations'] if s['asteroidName'] == CBS.ASTEROIDS[aid]['name'])
    assert row['status'] == CBS.OWN and row['clanName'] == 'Test Clan' and row['owningFaction']['faction'] == 2
    # another clan's station: the color comes from diplomacy (player report 2026-11-02: clans that were neither friend nor enemy were red); the attack rule is the same
    import clan as KL_
    real = KL_.clan_relation
    c.mine, c.clan = (lambda a: False), (lambda: {'id': 77})
    try:
        for dip, status in ((0, CBS.NEUTRAL), (1, CBS.NEUTRAL), (2, CBS.NEUTRAL), (3, CBS.HOSTILE)):
            KL_.clan_relation = lambda a, b, d=dip: d
            row = next(s for s in rts(c.login_replace('StarmapStationCommand', tpl))[0][1]['stations']
                       if s['asteroidName'] == CBS.ASTEROIDS[aid]['name'])
            hub = next(cmd for _i, k, cmd in c.map_assets(aid) if k == CBS.BATTLESTATION)[1]
            assert row['status'] == status and hub['clanRelation']['type'] == dip, (dip, row['status'], hub['clanRelation'])
            assert c.at_war(c.ast(aid)) == (dip == 3)     # attack rule: company allegiance and war (official FAQ), not 'no diplomacy'
    finally:
        KL_.clan_relation = real
        del c.mine, c.clan
    # in unowned rows the saved account's change time does not remain (E10)
    by_name = {a['name']: k for k, a in CBS.ASTEROIDS.items()}
    free = [s for s in rep_['stations'] if s['asteroidName'] in by_name and c.ast(by_name[s['asteroidName']])['state'] not in ('built', 'building')]
    assert free and all(s['lastChangedTimestamp'] == 0 for s in free) and row['lastChangedTimestamp'] > 0
    assert names(c.starmap_msgs()) == ['StarmapStationCommand']        # again when the state changes (the template from login)
    # clanless player
    pr2 = new_profile('c1b', map_id=CBS.ASTEROIDS[aid]['map'], clan=False)
    c2 = CBS.Cbs(pr2, shop(pr2), lambda s: None)
    assert names(c2.ui_msgs(aid)) == ['BattleStationNoClanUiInitializationCommand']
    assert rt(*c2.handle('BuildStationRequest', {'battleStationId': aid, 'buildTimeInMinutes': 5})[0])['type'] == CBS.E['NO_CLAN']
    w.stop()
    print('CBS-1 build: OK')
    return pr, m, c, aid


def cbs2(pr, m, c, aid):
    w, sent = world(pr, CBS.ASTEROIDS[aid]['map'])
    c.attach(w)
    at(w, aid)
    c.tick(time.time())
    a = c.ast(aid)
    now = time.time()
    # deflector: fills while off (normal 120 min/h = 2 s/s), turns on when the time ends
    real_prime = CBS.prime_time
    CBS.prime_time = lambda now=None: False
    a['deflector'].update(on=False, sec=0, last=now - 100, closed_until=now + 999)
    c.deflector_tick(aid, a, now)
    assert abs(a['deflector']['sec'] - 200) < 1 and not a['deflector']['on']
    CBS.prime_time = lambda now=None: True
    a['deflector'].update(last=now - 10)
    c.deflector_tick(aid, a, now)
    assert abs(a['deflector']['sec'] - 300) < 1                       # prime time x5
    CBS.prime_time = lambda now=None: False
    a['deflector']['closed_until'] = 0
    c.deflector_tick(aid, a, now)
    assert a['deflector']['on']
    st = rt(*c.status_msg(aid))
    assert st['deflectorShieldActive'] and st['deflectorShieldRate'] == 120 and st['deflectorShieldSecondsMax'] == 172800
    out = rts(c.deflector_off(aid, 60))
    assert not a['deflector']['on'] and abs(a['deflector']['closed_until'] - now - 3600) < 5
    assert rt(*c.deflector_off(aid, 60)[0])['type'] == CBS.E['DEFLECTOR_ALREADY_OFF']
    a['deflector'].update(on=True, sec=5, last=now - 10)
    c.deflector_tick(aid, a, now)                                    # the time ended: 120 min forced off
    assert not a['deflector']['on'] and a['deflector']['closed_until'] > now + 7100
    c.prime = False                                                  # E9: the n|MSG row in the save on the Prime Time transition
    CBS.prime_time = lambda now=None: True
    assert '0|n|MSG|1|1|msg_primetime_started|' in texts(c.tick(time.time()))
    CBS.prime_time = lambda now=None: False
    out = texts(c.tick(time.time()))
    assert '0|n|MSG|1|1|msg_primetime_ended|' in out and 'msg_primetime_started' not in out
    CBS.prime_time = real_prime
    # boosters: from 1% to the maximum in 20 hours; damage on the station's map
    for y in a['slots'].values():
        y['install_end'] = now - 10 * 3600
    a['founded'] = now - 10 * 3600
    pct = c.booster_pct(aid, 'honor', now)
    assert abs(pct - 2.0) < 0.05                                      # L1 maximum 3%: halfway 2%
    mods = c.mods()
    assert abs(mods['honor'] - pct / 100) < 1e-6 and 'ep' in mods and 'laser' not in mods            # no damage booster attached
    pr.cbs_mods = c.mods
    assert pr.mods().get('honor', 0) >= mods['honor']
    # ore sale at the station
    assert c.trade_mult() == 1.1
    w.at_trade = lambda: False
    info = rt(*w.trade_info())
    assert info['type'] == 4
    pr.d['ores'] = [{'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': 0}, 'count': 100}]
    pr.sync_cargo()
    k0 = pr.d['pilot']['credits']
    base = world_module.ore_prices(pr.d['pilot'].get('honourPoints', 0))[0]
    w.sell_ore({'toSell': {'oreType': {'typeValue': 0}, 'count': 100}})
    assert pr.d['pilot']['credits'] - k0 >= int(base * 1.1) * 100 - 1
    # emergency repair
    hull = a['slots']['0']
    mh = c.mx(c.module(hull['iid']))[0]
    c.module(hull['iid'])['hp'] = mh - 200000
    u0 = pr.d['pilot']['uridium']
    out = rts(c.emergency(aid, 0))
    assert pr.d['pilot']['uridium'] == u0 - 500 and 'msg_emergency_repair_started' in texts(out)
    assert rt(*c.emergency(aid, 0)[0])['type'] == CBS.E['REPAIR_ALREADY_RUNNING']
    c.repair_tick(aid, a, time.time())
    assert c.module(hull['iid'])['hp'] > mh - 200000
    # module swap: 4 min
    new = next(i for i in by_loot(c, 'module_ltm-lr') if not c.where(i))
    old = a['slots']['2']['iid']
    rts(c.equip(aid, new, 2, True))
    assert a['slots']['2']['install_sec'] == 240 and not c.where(old)
    a['slots']['2']['install_end'] = 0
    # repair of a destroyed module in the hangar
    c.module(old)['hp'] = 0
    u0 = pr.d['pilot']['uridium']
    out = rts(c.hangar_repair(old))
    assert out[0][1]['resultId'] == 1 and c.module(old)['hp'] == c.mx(c.module(old))[0] and pr.d['pilot']['uridium'] < u0
    w.stop()
    print('CBS-2 management: OK')


def cbs3(pr, m, c, aid):
    w, sent = world(pr, CBS.ASTEROIDS[aid]['map'])
    c.attach(w)
    at(w, aid, 3000)
    a = c.ast(aid)
    real_prime = CBS.prime_time
    CBS.prime_time = lambda now=None: True
    a['deflector'].update(on=False, closed_until=time.time() + 9999)
    c.next_raid.clear()
    with w.lock:
        out = rts(c.raid_tick(time.time()))
    raiders = [i for i, k in c.raiders.items() if k == aid]
    assert raiders and 'msg_object_under_attack' in texts(out)                     # E9: the client's text (%ASSET_NAME%)
    hp_each, dmg_each = c.raid_power(aid, len(raiders), time.time())  # power by station (the kind's values are not shared)
    for i in raiders:
        n = w.npcs[i]
        base = world_module.CFG['types'][n.tip]
        assert abs(n.d['hp'] + n.d['shield'] - hp_each) <= 2 and n.d['station_damage'] >= int(dmg_each) - 1
        assert n.d['damage'] == base['damage'] and n.d is not base                # the kind's damage to the player
    x, y = CBS.position(aid)
    for i in raiders:                                                # let the aliens have reached the station
        w.npcs[i].mover = world_module.Mover(x + 200, y)
    satellite = next(s for s, slot_info in a['slots'].items() if int(s) > 1)
    before = sum(c.module(slot_info['iid'])['hp'] + c.module(slot_info['iid'])['shield'] for slot_info in a['slots'].values())
    hp_npc = sum(w.npcs[i].hp + w.npcs[i].shield for i in raiders)
    for _ in range(20):
        c.next_shot.clear()
        with w.lock:
            rts(c.raid_fight(aid, a, time.time()))
    after = sum(c.module(slot_info['iid'])['hp'] + c.module(slot_info['iid'])['shield'] for slot_info in a['slots'].values())
    assert after < before                                            # the modules took damage
    assert sum(w.npcs[i].hp + w.npcs[i].shield for i in raiders if i in w.npcs) < hp_npc      # the weapons fired
    left = [w.npcs[i] for i in raiders if i in w.npcs]
    assert left and not any(n.engaged for n in left)                   # the satellite's hit does not return to the player (live: they were dispersing)
    stray = left[0]
    assert stray.firing                                                # it opened a laser on the station
    aborts = lambda: [f['uid'] for m, f in sent if m == 'AttackAbortLaserCommand']
    assert not aborts(), 'no abort while firing continues'
    stray.mover = world_module.Mover(x + 5000, y)                             # a raider that breaks off from the player and moves away returns to the station
    c.next_shot.clear()
    with w.lock:
        rts(c.raid_fight(aid, a, time.time()))
    assert math.hypot(stray.mover.x1 - x, stray.mover.y1 - y) <= 400 and stray.next_think > time.time() + 1000
    assert not stray.firing and aborts() == [stray.id], aborts()       # laser ended: AttackAbortLaserCommand to the client (it does not stay locked)
    # when the center is destroyed the station falls, the modules go to the inventory as destroyed
    hull = a['slots']['0']['iid']
    with w.lock:
        out = rts(c.damage_module(aid, 0, 10 ** 9, 'Saimon'))
    b = c.ast(aid)
    assert b['state'] == 'vacant' and not b['slots'] and c.module(hull)['hp'] == 0 and not c.where(hull)
    assert [f['type']['typeValue'] for n, f in out if n == 'AssetCreateCommand'] == [CBS.ASTEROID]
    assert rt(*c.equip(aid, hull, 0, False)[0])['type'] == CBS.E['ITEM_HITPOINTS_ZERO']
    assert c.st['stats']['demolished'] == 1
    CBS.prime_time = real_prime
    w.stop()
    print('CBS-3 raids: OK')


def cbs4(pr, m, c):
    aid = next(k for k, a in CBS.ASTEROIDS.items() if H.name(a['map']) == '2-4')
    a = c.ast(aid)
    a.update(rival='Iron Veil', rival_progress=0.95, rival_speed=0.01, rival_company=1, rival_last=time.time() - 10)
    w, sent = world(pr, CBS.ASTEROIDS[aid]['map'])
    c.attach(w)
    at(w, aid)
    pr.d['ship'].update(hitMax=10 ** 9, hitPoints=10 ** 9)           # the rival's weapons hit at full damage (rival damage multiplier 1.0)
    p = rt(*c.progress_msg(aid))
    assert abs(p['bestProgress'] - 0.95) < 1e-6 and p['bestProgressClanName'] == 'Iron Veil' and not p['buildButtonActive']
    with w.lock:
        out = rts(c.tick(time.time()))
    a = c.ast(aid)
    assert a['state'] == 'built' and a['owner'] == 'rival' and len(a['slots']) == 10
    star = next(f for n, f in out if n == 'StarmapStationCommand')     # enemy station on the starmap
    assert next(s for s in star['stations'] if s['asteroidName'] == CBS.ASTEROIDS[aid]['name'])['status'] == CBS.HOSTILE
    hub = next(f for n, f in out if n == 'AssetCreateCommand' and f['type']['typeValue'] == CBS.BATTLESTATION)
    assert hub['clanRelation']['type'] == 3 and hub['factionId'] == 1
    assert not c.ui_msgs(aid)
    logs = []
    c.log = logs.append
    with w.lock:                                                     # next step on an established rival (live: KeyError 'sn' stopped the loop)
        rts(c.tick(time.time()))
    assert not logs and c.near == aid
    c.log = lambda s: None
    # deflector open outside prime time: cannot be hit, and the warning names the deflector, not one's own station (player report)
    real_prime = CBS.prime_time
    CBS.prime_time = lambda now=None: False
    c.rival_tick(aid, a, time.time())
    assert c.hit_asset(CBS.asset_id(aid, 3), 1000) == [GALAXY.screen(CBS.DEFLECTOR_PROTECTS)]
    CBS.prime_time = lambda now=None: True
    c.rival_tick(aid, a, time.time())
    # the world's entity target (live: click ShipSelectRequest, double click AttackLaserRequest): select, laser, hit
    satellite = CBS.asset_id(aid, 2)
    sx, sy = CBS.satellite_pos(aid, 2)
    y2 = a['slots']['2']
    assert y2['maximum'] == int(CBS.level_value(CBS.MODS[y2['loot']]['hp'], 0) * CBS.D['rival']['hp_multiplier'])
    w.hero = world_module.Mover(sx - 300, sy)
    sent.clear()
    w.select({'targetId': satellite})
    assert w.target == satellite and [n for n, f in sent][:1] == ['AssetInfoCommand']      # the client's BuildSelect selects with AssetInfo
    w.laser_start({'targetId': satellite})
    assert w.attacking
    before = y2['hp'] + y2['shield']
    real_hit = world_module.COMBAT['laser_hit_chance']
    world_module.COMBAT['laser_hit_chance'] = 10.0
    for _ in range(3):
        w.next_laser = 0
        with w.lock:
            w.hero_laser(time.time())
    world_module.COMBAT['laser_hit_chance'] = real_hit
    assert y2['hp'] + y2['shield'] < before and any(n == 'AttackHitAssetCommand' and f['assetId'] == satellite for n, f in sent)
    assert any(n == 'AttackLaserRunCommand' and f['targetId'] == satellite and f['attackerId'] == w.hid for n, f in sent)
    w.laser_stop()
    # the rival's weapon satellites fire at a player in range (while the deflector is off)
    g = pr.d['ship']
    hp0 = g['hitPoints'] + g.get('shield', 0)
    sent.clear()
    for _ in range(10):
        c.next_shot.clear()
        with w.lock:
            c.rival_fire(time.time())
    assert g['hitPoints'] + g.get('shield', 0) < hp0
    assert any(n == 'AttackLaserRunCommand' and f['targetId'] == w.hid and f['attackerId'] // 100 == CBS.asset_id(aid) // 100 for n, f in sent)
    pr.set_hull(hp=g.get('hitMax', 100000), shield=g.get('shieldMax', 0))
    u0 = pr.d['pilot']['uridium']
    out = rts(c.hit_asset(CBS.asset_id(aid, 3), 10 ** 8))           # satellite destroyed: uridium
    assert pr.d['pilot']['uridium'] > u0 and 'satellite_destruction_reward' in texts(out)
    for s in range(2, 10):
        c.hit_asset(CBS.asset_id(aid, s), 10 ** 8)
    u1 = pr.d['pilot']['uridium']
    out = rts(c.hit_asset(CBS.asset_id(aid), 10 ** 9))              # center: 5,000 U + 50,000 credits, asteroid empty
    assert pr.d['pilot']['uridium'] >= u1 + 5000 and c.ast(aid)['state'] == 'vacant' and 'hub_destruction_reward' in texts(out)
    CBS.prime_time = real_prime
    w.stop()
    # clan tab, log, GM
    info = rt(*c.clan_info())
    assert info['allStations'] >= 1 and info['destroyedStations'] >= 1
    h = rt(*c.history(0))
    assert h['total'] >= 5 and h['commandList'][0]['type'] in ('DESTROYED', 'MODULE_DESTROYED')
    for row in h['commandList']:                                     # the client expects the values fields as text (live: InvalidCast)
        assert all(isinstance(v, str) for v in json.loads(row['values']).values()), row
    md = next(r for r in h['commandList'] if r['type'] == 'MODULE_DESTROYED')
    assert json.loads(md['values'])['moduleLevel'] == '1'               # from level 1
    assert all(r['userName'] for r in h['commandList'] if r['type'] in CBS.Cbs.USER_KINDS)
    assert info['stationOwnedLongestTime'].isdigit()                 # seconds
    assert any(e['type'] == 'BUILD_START' and e['buildSeconds'] == 900 for e in c.st['daily'])
    out = rts(c.gm(['modules'], {}))
    assert 'module set' in texts(out)
    c.near = aid                                                     # GM rival: can be built twice (live: KeyError 'iid')
    c.gm(['rival'], {})
    c.gm(['rival'], {})
    assert c.ast(aid)['owner'] == 'rival' and all('maximum' in y for y in c.ast(aid)['slots'].values())
    own = next(k for k, v in c.st['asteroids'].items() if v['state'] == 'built' and v.get('owner') != 'rival') \
        if any(v['state'] == 'built' and v.get('owner') != 'rival' for v in c.st['asteroids'].values()) else None
    if own:                                                          # a rival is not built on top of its own station
        c.near = int(own)
        assert 'your own station' in texts(rts(c.gm(['rival'], {}))) and c.ast(int(own)).get('owner') != 'rival'
    c.near = None
    print('CBS-4 rivals, clan tab, GM: OK')


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            with self.lock:
                self.msgs.append((name, f))


def assembly_claim():
    """A module crafted or upgraded in Assembly is in the station window's inventory at once (player report: the window kept the old
    list until several map jumps). The client takes availableModules from the window's UiInitialization only the first time, so the list
    comes as an AvailableModulesCommand: after the collect while at the station, and on every click/approach."""
    import assembly as ASM
    aid = next(k for k, a in CBS.ASTEROIDS.items() if H.name(a['map']) == '2-3')
    pr = new_profile('claim', map_id=CBS.ASTEROIDS[aid]['map'])
    m = shop(pr)
    c = CBS.Cbs(pr, m, lambda s: None)
    m.cbs = c
    pr.add_resource('module_hulm-1', 1)
    w, _sent = world(pr, CBS.ASTEROIDS[aid]['map'])
    try:
        rts(c.attach(w))
        at(w, aid, 100)
        out = rts(c.tick(time.time()))
        assert c.near == aid and 'AvailableModulesCommand' in names(out), names(out)
        asm = ASM.Assembly(pr, lambda s: None)
        asm.m = m

        def listed(msgs):
            lists = [f['modules'] for n, f in msgs if n == 'AvailableModulesCommand']
            assert lists, names(msgs)
            return {x['itemId']: x['upgradeLevel'] for x in lists[-1]}

        # crafted: the recipe's module is in the list
        key = 'recipe_blueprint-module-laserlr'
        asm.st['production'][key] = dict(count=1, end_time=0, previous=0)
        out = rts(asm.handle('AssemblyCollectRequest', {'recipeLootId': key, 'targetItemId': 0}))
        laser = by_loot(c, 'module_ltm-lr')
        assert len(laser) == 1 and laser[0] in listed(out), names(out)
        items = [f['item'] for n, f in out if n == 'InventoryItemUpdatedCommand' and f['item']['lootId'] == 'module_ltm-lr']
        assert [x['itemId'] for x in items] == laser, items                      # in Assembly's Upgrade tab too, without a new login
        # upgraded: the new level is in the list
        up = 'upgrade_upgrade-class3-cbs'
        asm.up.st['%s|%d' % (up, laser[0])] = dict(level=3, end_time=0)
        out = rts(asm.handle('AssemblyCollectRequest', {'recipeLootId': up, 'targetItemId': laser[0]}))
        assert c.module(laser[0])['level'] == 3 and listed(out)[laser[0]] == 3, out
        # Claim All: every module is in the Upgrade tab, the station's list comes once and has them all
        keys = [key, 'recipe_blueprint-module-lasermr']
        for k in keys:
            asm.st['production'][k] = dict(count=2, end_time=0, previous=0)
        had = set(c.st['modules'])
        out = rts(asm.handle('AssemblyCollectAllRequest', {'allRequests': [{'lootId': k, 'targetId': 0} for k in keys]}))
        new = {int(i) for i in c.st['modules'] if i not in had}
        assert len(new) == 4 and names(out).count('AvailableModulesCommand') == 1 and new <= set(listed(out)), names(out)
        assert {f['item']['itemId'] for n, f in out if n == 'InventoryItemUpdatedCommand'} >= new, names(out)
        # clicking the station again also brings the current list
        out = rts(c.handle('MapAssetActivationRequest', {'mapAssetId': CBS.asset_id(aid)}))
        assert listed(out)[laser[0]] == 3, names(out)
    finally:
        w.stop()
    print('Assembly claim: OK')


def session():
    """Session: requests to CBS, the clan tab, the galaxy map at login."""
    aid = next(k for k, a in CBS.ASTEROIDS.items() if H.name(a['map']) == '2-5')
    pr = new_profile('ot', map_id=CBS.ASTEROIDS[aid]['map'])
    x, y = CBS.position(aid)
    pr.d['position'].update(x=x, y=y)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        for name, f in (('VersionRequest', {'version': 'x'}), ('LoginRequest', {}), ('ReadyRequest', {'readyTypeStr': '', 'readyType': 1})):
            s.on_packet(name, 0, f, None)
        assert s.cbs and s.social.clan.cbs is s.cbs
        got = {n for n, f in sock.msgs}
        assert 'StarmapStationCommand' in got and any(n == 'AssetCreateCommand' and f['assetId'] == CBS.asset_id(aid)
                                                      for n, f in sock.msgs)
        time.sleep(1.5)
        i = len(sock.msgs)
        s.on_packet('MapAssetActivationRequest', 0, {'mapAssetId': CBS.asset_id(aid)}, None)
        s.on_packet('ClanBattleStationInfoRequest', 0, {}, None)
        s.on_packet('BattleStationHistoryListRequest', 0, {'startIndex': 0}, None)
        s.on_packet('BuildStationRequest', 0, {'battleStationId': aid, 'buildTimeInMinutes': 5}, None)
        time.sleep(0.3)
        got = [n for n, f in sock.msgs[i:]]
        for want in ('BattleStationBuildingUiInitializationCommand', 'ClanBattleStationInfoCommand', 'BattleStationHistoryListCommand',
                     'BattleStationErrorCommand'):
            assert want in got, (want, got)
    finally:
        if s.world:
            s.world.stop()
    print('session: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    pr, m, c, aid = cbs1()
    cbs2(pr, m, c, aid)
    cbs3(pr, m, c, aid)
    cbs4(pr, m, c)
    assembly_claim()
    session()
    print('OK: CBS-1 build, CBS-2 management, CBS-3 alien raids, CBS-4 virtual rivals, Assembly claim, clan tab, GM console, session')
    sys.stdout.flush()
    os._exit(0)
