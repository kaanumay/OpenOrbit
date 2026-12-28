"""Equipment depth test (roadmap stage 6; no client):
- data: the client's item data (upgrade and Disassembly classes, sale values, ship data), 33 new ships, ship abilities
  (the client's durations, new effects), ship modules, the looks of the P.E.T. designs, the HEAT table;
- upgrade: level upgrade in Assembly (material, time, skip, collect, upgradeLevel, damage multiplier), the Upgrade Hour discount,
  Disassembly (fee, what is given back, a fitted item is not disassembled);
- ship modules: slot count (Plus 4), a normal module only for its own ships and its effect, an unstable module (attributes, Restabilize:
  shard, return to the previous attributes, recycling), fitting in the hangar;
- ships: a Plus ship in Assembly (the base ship is spent, the active ship is not), new ship reward and the hangar list, the ship's own
  ability durations; Apis/Zeus (one each on top of eight, not sold); the lock of the Spartan recipe (Kronos);
- P.E.T.: HEAT (warm-up, fast in combat, AI-AH, level bonuses to the ship only while in space, cooling delay and level-by-level cooling),
  HEAT slots (opening price, active from level 4, LF-PX01 bonus), designs (look slot, look id, moving the ones in storage to the
  inventory), G-HP1 (health per level), the level requirement when buying a leveled gear, G-HR1 (HEAT drops, health is spent, damage,
  cooldown), AI-CR1 cargo; the HEAT gauge at login.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_equipment.py
"""
import datetime, json, os, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_equipment_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import world                  # noqa: E402
import assembly as ASM        # noqa: E402
import inventory as INV        # noqa: E402
import upgrades as UPG        # noqa: E402
import ship_module as GM       # noqa: E402
import ship_ability as SA     # noqa: E402
import shop as SHP           # noqa: E402
import galaxy_gates as GT             # noqa: E402
import pet as PETM            # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
LF3 = 'equipment_weapon_laser_lf-3'
GHR, AIAH, AICR = 'equipment_petgear_g-hr1', 'equipment_aiprotocol_ai-ah1', 'equipment_aiprotocol_ai-cr1'
PX01, P01 = 'equipment_weapon_laser_lf-px01', 'equipment_weapon_laser_lf-p01'


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def enc(msgs):
    send(msgs)
    return [n for n, f in msgs]


def first(msgs, name):
    return next((f for n, f in msgs if n == name), None)


def texts(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    m.gates.m = m
    return m


def grant(pr, need):
    """Give the materials (money to the pilot field, the rest to the resource store)."""
    for loot, n in need.items():
        if loot in INV.CURRENCY:
            continue
        pr.add_resource(loot, n)


# ------------------------------------------------------------------ data
def data_checks():
    assert len(UPG.UP) == 18 and len(UPG.DIS) == 9          # + Erebus, Xeno Resonator recycling (1.1.119)
    assert UPG.UP_OF[LF3] == 'upgrade_upgrade-class1' and UPG.max_level(LF3) == 15
    assert abs(UPG.factor(LF3, 4, UPG.LASER) - 1.02) < 1e-9 and UPG.factor(LF3, 4, UPG.SHIELD) == 1.0
    assert UPG.ITEMS[LF3]['selling'] == 25000
    E = SHP.ITEMS
    new = [k for k, g in E['ships'].items() if g.get('source') == 'client']
    assert len(E['ships']) == 84 and len(new) == 35 and {'ship_admin', 'ship_police'} <= set(new) and {'ship_paladin', 'ship_goliath-x', 'ship_citadel-plus'} <= set(new)
    pal = E['ships']['ship_paladin']
    assert pal['hp'] > 0 and pal['laser'] > 0 and pal['generators'] > 0
    # 54 ships + E4's design rows (Centurion's 10 ability designs, Hammerclaw Plus's 10 designs)
    assert len(SA.ABILITIES) == 63 and sum(1 for g in SA.SHIPS.values() if g.get('special')) == 74
    keys = set()
    for a in SA.ABILITIES.values():
        keys |= set(a.get('effect', {}))
    for g in SA.SHIPS.values():
        for o in g.get('special', {}).values():
            keys |= set(o.get('effect', {}))
    # E5: Charge Shot's instant hit (target hit) became a charge-up; load, shield off/melt, triangle blast
    assert {'area_damage', 'reload', 'target_freeze', 'chain_damage', 'undying', 'last_stand', 'rage_hp', 'mirror', 'absorb_hp',
            'area_slow', 'target_slow', 'reverse', 'cargo', 'target_shield_off', 'shield_melt', 'triangle_blast'} <= keys
    assert len(GM.M) == 145 and GM.slots('ship_citadel') == 3 and GM.slots('ship_citadel-plus') == 4
    assert len(PETM.DESIGNS) == 125 and PETM.DESIGNS['pet_designs_pet-centurion-neon'] == 402 and PETM.DESIGNS['pet_designs_pet-cyborg'] == 191 and PETM.DESIGNS['pet_designs_frozen'] == 160
    assert PETM.DESIGNS['pet_designs_pet-a-elite-dusklight'] == 401                                       # 1.1.115
    assert [r['threshold'] for r in PETM.HEAT_ROWS] == [0, 75, 150, 225, 300, 375]       # recording: at level 0 the bar's maximum is 75 (ESYA2)
    assert PETM.heat_bonus(5) == {'npc': 0.2, 'hp': 0.2, 'shield_penetration': 0.05, 'pvp_damage': 0.2, 'evasion': 0.05, 'laser_hit_chance': 0.1}
    assert 'none' not in PETM.GEARS[GHR] and PETM.HEAT_RELEASE in PETM.WORKING
    # P.E.T. messages with the client's protocol
    enc([('PetHeatUpdateCommand', dict(heatState=2, petHeatAmountMax=750.0, heatLevel=3, petHeatAmount=512.5))])
    back = SENT[-1][1]
    assert (back['heatState'], back['heatLevel'], back['petHeatAmount']) == (2, 3, 512.5)


# ------------------------------------------------------------------ upgrade and Disassembly
def upgrades():
    pr = new_profile('upgrade')
    m = shop(pr)
    a = ASM.Assembly(pr, lambda s: None)
    a.m = m
    iid = pr.new_item(LF3)
    key = UPG.UP_OF[LF3]
    need, secs = a.up.cost(key, 0, 2, now=0)
    assert need == {'resource_collectable_axion-beam-regulator': 8, 'currency_uridium': 316 + 384} and secs == 40 + 293
    grant(pr, need)
    u0 = pr.d['pilot']['uridium']
    msgs = a.handle('AssemblyBuildRequest', {'recipeLootId': key, 'targetItemId': iid, 'amount': 2})
    enc(msgs)
    st = first(msgs, 'AssemblyRecipeStatusUpdateCommand')
    assert st['targetItemId'] == iid and st['status']['_'] == 'AssemblyRecipeBuildStatusModule' and st['status']['buildAmount'] == 2
    # a targeted row is added with the recipe list (live test H39)
    rc = first(msgs, 'AssemblyRecipeContentModule')
    assert rc and any(r['recipeLootId'] == key and r['targetItemId'] == iid for r in rc['recipes'])
    off = UPG.bonus_hour()
    assert pr.d['pilot']['uridium'] == u0 - (700 if not off else 525)
    assert pr.resource('resource_collectable_axion-beam-regulator') == 0
    assert a.handle('AssemblyBuildRequest', {'recipeLootId': key, 'targetItemId': iid, 'amount': 1})[0][1]['status']['_'] == \
        'AssemblyRecipeBuildStatusModule'                                    # no second upgrade on the same item
    enc(a.handle('AssemblyCollectRequest', {'recipeLootId': key, 'targetItemId': iid}))
    assert UPG.item_level(pr, iid) == 0                                       # the time is not up
    # skipping the time: the client data's Isochronate x the ratio of the remaining time (live test H58; first uridium per minute)
    ISO = 'resource_collectable_isochronate'
    b = a.up.st['%s|%d' % (key, iid)]
    full = sum(r['jump_to'][ISO] for r in UPG.UP[key]['levels'][:2])
    assert a.up.skip_cost(key, b, now=b['end_time'] - secs) == {ISO: full}
    assert a.up.skip_cost(key, b, now=b['end_time'] - secs / 2) == {ISO: int(full / 2 + 0.5)}
    u1 = pr.d['pilot']['uridium']
    enc(a.handle('AssemblySkipRequest', {'recipeLootId': key, 'targetItemId': iid}))
    assert pr.d['pilot']['uridium'] == u1 and '%s|%d' % (key, iid) in a.up.st and time.time() < b['end_time']     # no Isochronate
    pr.add_resource(ISO, full)
    msgs = a.handle('AssemblySkipRequest', {'recipeLootId': key, 'targetItemId': iid})
    enc(msgs)
    assert pr.d['pilot']['uridium'] == u1 and 0 <= pr.resource(ISO) <= 1 and time.time() >= b['end_time']
    assert first(msgs, 'AssemblyRecipeStatusUpdateCommand')['status']['_'] == 'AssemblyRecipeReadyToCollectStatusModule'
    assert first(msgs, 'AssemblyRecipeContentModule')        # the panel is redrawn with the recipe list (H61)
    msgs = a.handle('AssemblyCollectAllRequest', {'allRequests': [{'_': 'AssemblyRecipeKeyModule', 'lootId': key, 'targetId': iid}]})
    enc(msgs)
    assert first(msgs, 'AssemblyRecipeContentModule')
    assert UPG.item_level(pr, iid) == 2
    e = pr.d['logbook'][0]                                             # logbook (MSJ-10): the name from info, the level from count
    assert (e['infoText'], e['info'], e['count']) == ('upgraded_item', LF3, 2), e
    # amount is the target level (the client sends one less than the counter): from 2, amount 3 is a single level; 2 or less is rejected (H60)
    need3, secs3 = a.up.cost(key, 2, 1)
    grant(pr, need3)
    assert a.handle('AssemblyBuildRequest', {'recipeLootId': key, 'targetItemId': iid, 'amount': 2})[0][1]['status']['_'] ==         'AssemblyRecipeAvailableStatusModule'
    st = a.handle('AssemblyBuildRequest', {'recipeLootId': key, 'targetItemId': iid, 'amount': 3})
    enc(st)
    bs = first(st, 'AssemblyRecipeStatusUpdateCommand')['status']
    assert bs['buildAmount'] == 3 and abs(bs['remainingTimeMillis'] - secs3 * 1000) < 2000
    assert a.up.st['%s|%d' % (key, iid)]['count'] == 1
    del a.up.st['%s|%d' % (key, iid)]
    inv = [f['item'] for n, f in msgs if n == 'InventoryItemUpdatedCommand' and f['item']['itemId'] == iid]
    assert inv and inv[0]['upgradeLevel'] == 2
    assert m.hangar_item(iid, LF3, 1)['level'] == 2
    # level badge (inventory, slots, Synthesis): the client writes it from UpgradeLevel's "key,displayed level" row and hides the badge when the list
    # is empty; the collect pack has the badge too (level 2 is 3 in the client)
    pk = [it for n, f in msgs if n == 'InventoryItemPack' for it in f['items'] if it['itemid'] == iid]
    assert pk and pk[0]['UpgradeLevel'] == ['damageUpgradeLevel,3'], pk
    assert m.hangar_item(iid, LF3, 1)['UpgradeLevel'] == ['damageUpgradeLevel,3']
    assert m.hangar_item(pr.new_item(LF3), LF3, 1)['UpgradeLevel'] == []                 # not upgraded: no badge
    enc([m.pack([m.hangar_item(iid, LF3, 1)])])
    assert UPG.badge('equipment_generator_shield_sg3n-b02', 19) == ['shieldUpgradeLevel,20']
    assert UPG.badge('equipment_weapon_rocketlauncher_hst-2', 4) == ['damageUpgradeLevel,5']
    assert UPG.badge('equipment_weapon_cannon_c-helios', 1) == ['cannonDamageUpgradeLevel,2']
    assert UPG.badge('equipment_lens_gl-omega', 7) == ['driveDefUpgradeLevel,8'] and UPG.badge('module_hulm-1', 3) == []
    # the fitted laser's damage follows the level
    pr.config().setdefault('laser', []).append(iid)
    pr.sync_equipment()
    assert pr.d['equipment_level']['laser'][-1] == 2
    # Upgrade Hour (E8): 19-20 on the 1st and 3rd Friday of the month; 19:30 is discounted, 20:30 and two days later are not
    sell = datetime.datetime(2026, 10, 16, 19, 30)
    assert sell.weekday() == 4 and UPG.bonus_hour(sell.timestamp()) == 0.25
    assert UPG.bonus_hour((sell + datetime.timedelta(hours=1)).timestamp()) == 0
    assert UPG.bonus_hour((sell + datetime.timedelta(days=2)).timestamp()) == 0
    base = UPG.UP[key]['levels'][2]['cost']['currency_uridium']
    assert a.up.cost(key, 2, 1, now=sell.timestamp())[0]['currency_uridium'] == base * 75 // 100     # rounded down like the client
    prem, pr.premium, a.up.m = pr.premium, True, m      # Premium 5% (shop.discount) is added to Upgrade Hour: client 316 -> 221
    assert a.up.cost(key, 2, 1, now=sell.timestamp())[0]['currency_uridium'] == base * 70 // 100
    assert a.up.cost(key, 2, 1, now=0)[0]['currency_uridium'] == base * 95 // 100
    pr.premium, a.up.m = prem, None
    got = []
    a.up.send, a.up.hour_on, a.up.m = got.extend, False, m
    a.up.tick(sell.timestamp())
    assert texts(got) == ['0|A|CSTM|bn_upgradeBounsHour_content|-1']           # not in flashres: CSTM (live test H24)
    # the discount percentage to the client (UserInventoryModule; live test H40); 0 when it ends
    ui = first(got, 'UserInventoryModule')
    enc(got)
    assert ui['activeHappyUpgradeDiscount'] == 25 and ui['inventoryItemModules']
    got.clear()
    a.up.tick((sell + datetime.timedelta(hours=1)).timestamp())
    assert first(got, 'UserInventoryModule')['activeHappyUpgradeDiscount'] == 0 and not texts(got)
    # Disassembly: not disassembled while fitted; once removed, the cost of its level is paid, ABR comes back, the item goes
    dkey = UPG.DIS_OF[LF3]
    msgs = a.handle('DisassemblyRequest', {'recipeLootId': dkey, 'itemId': iid})
    assert '0|A|STM|msg_cannot_disassemble_equipped_item' in texts(msgs) and str(iid) in pr.d['items']
    pr.config()['laser'].remove(iid)
    u2 = pr.d['pilot']['uridium']
    msgs = a.handle('DisassemblyRequest', {'recipeLootId': dkey, 'itemId': iid})
    enc(msgs)
    assert str(iid) not in pr.d['items'] and str(iid) not in pr.d.get('upgrade_level', {})
    assert pr.d['pilot']['uridium'] == u2 - 1000 and pr.resource('resource_collectable_axion-beam-regulator') == 2
    assert (pr.d['logbook'][0]['infoText'], pr.d['logbook'][0]['info']) == ('disassembled_item', LF3)
    # an item with no level (0) is not disassembled
    j = pr.new_item(LF3)
    a.handle('DisassemblyRequest', {'recipeLootId': dkey, 'itemId': j})
    assert str(j) in pr.d['items']
    # sale: the client's value (credits)
    assert m.sale_value(LF3) == ('credits', 25000)


# ------------------------------------------------------------------ ship modules
def modules():
    pr = new_profile('module')
    m = shop(pr)
    mo = GM.Modules(pr, lambda s: None)
    mo.m = m
    cit = pr.add_ship('ship_citadel')
    gol = pr.add_ship('ship_goliath')
    pr.d['active_ship'] = str(gol)
    normal = 'equipment_shipupgrade_dmg-gp01'                                # Goliath family: PvP damage +10%
    iid = pr.new_item(normal)
    assert GM.equip_allowed(pr, iid, 'ship_goliath') and not GM.equip_allowed(pr, iid, 'ship_citadel')
    hid = pr.ship(gol)['hangarId']
    msgs = m.move({'items': [iid], 'source': 'inventory', 'destination': 'ship', 'hangarId': hid, 'configId': 1})
    enc(msgs)
    assert first(msgs, 'HangarShipMoveItemsCommand')['result'] == 1 and iid in pr.config()['upgrades']
    assert pr.mods().get('pvp', 0) >= 0.1
    mm = first(msgs, 'ShipUpgradeModuleUpdateCommand')
    assert mm and mm['max'] == 3 and mm['moduleTypeIds'] == [SHP.MODULE_TYPE_IDS['DAMAGE']]
    j = pr.new_item(normal)
    res = m.move({'items': [j], 'source': 'inventory', 'destination': 'ship', 'hangarId': pr.ship(cit)['hangarId'], 'configId': 1})
    assert first(res, 'HangarShipMoveItemsCommand')['result'] == 0                 # not fitted to the Citadel
    # one module of each type (official FAQ; user report 2026-10-25): a second DAMAGE is not fitted, SHIELD is; the effect of a
    # second DAMAGE fitted before the rule is not counted
    for loot, ok in (('equipment_shipupgrade_dmg-gp01', 0), ('equipment_shipupgrade_dmg-sg01', 0), ('equipment_shipupgrade_shd-gol01', 1)):
        x = pr.new_item(loot)
        res = m.move({'items': [x], 'source': 'inventory', 'destination': 'ship', 'hangarId': hid, 'configId': 1})
        enc(res)
        assert first(res, 'HangarShipMoveItemsCommand')['result'] == ok, loot
        if not ok:
            assert 'type' in first(res, 'HangarShipMoveItemsCommand')['errorMessage']['stringBasekey'] or \
                'türden' in first(res, 'HangarShipMoveItemsCommand')['errorMessage']['stringBasekey']
    assert [pr.d['items'][str(x)] for x in pr.config()['upgrades']] == [normal, 'equipment_shipupgrade_shd-gol01']
    dup = pr.new_item('equipment_shipupgrade_dmg-sg01')
    assert GM.mods(pr, 'ship_goliath', [iid, dup]) == GM.mods(pr, 'ship_goliath', [iid])
    # a module that arrives as a reward is not fitted if it is not the active ship's or its type is already fitted (user report: it fitted every module)
    m.reward('equipment_shipupgrade_dmg-cht01', 1)                              # Cyborg/Hecate/Tempest
    m.reward('equipment_shipupgrade_dmg-sg01', 1)                               # DAMAGE is already fitted
    assert len(pr.config()['upgrades']) == 2
    m.reward('equipment_shipupgrade_spc-spd01', 1)                              # Goliath's SPECIAL: into the empty slot
    assert pr.d['items'][str(pr.config()['upgrades'][-1])] == 'equipment_shipupgrade_spc-spd01'
    with pr.lock:
        pr.config()['upgrades'] = [iid]
    # unstable module
    un = 'equipment_shipupgrade_dmg-x1'
    k = pr.new_item(un)
    rec = GM.state(pr, k)
    R = GM.restab(un)                                                          # X1: refund 2, cost 10, right 10 (real recording/wiki; ESYA1)
    assert (R['refund'], R['charge'], R['right']) == (2, 10, 10)
    assert rec['right'] == R['right'] and 1 <= len(rec['ships']) <= 3 and 1 <= len(rec['attribute']) <= 3
    assert all(0.01 <= v <= 0.05 for a, v in rec['attribute']) and any(0.02 <= v <= 0.05 for a, v in rec['attribute'])      # main 2-5%, secondary 1-3%
    lst = GM.list_cmd(pr)
    enc([lst])
    assert lst[1]['allModules'][0]['itemId'] == k and lst[1]['shardCommand']['shardsLeft'] == 0
    hi = m.hangar_item(k, un, 1)
    assert hi['isUnstableShipUpgrade'] is True
    # tooltip (TooltipPreparerFactory.ReturnShips / ReturnModifiers): ships are numeric ids, attributes "NAME,percent"; when empty "Type:" was blank
    ids = [int(s) for s in hi['ships'].split(',')]
    assert ids == [GM.ITEMS[s]['uid'] for s in rec['ships']] and all(GM.ITEMS[s]['uid'] == GM.ITEMS[s]['model'] for s in rec['ships'])
    parts = [x.split(',') for x in hi['modifiers'].split(';')]
    assert [(a.lower(), int(v)) for a, v in parts] == [(a, max(1, int(round(v * 100)))) for a, v in rec['attribute']]
    assert all(a.isupper() and 1 <= int(v) <= 5 for a, v in parts)                        # main 2-5%, secondary 1-3%
    enc([m.ships_cmd()])
    # when it comes from the shop/reward the Restabilize list comes too (live test H41)
    got = m.reward(un, 1)
    ul = [f for n, f in got if n == 'UnstableModulesListCommand']
    assert ul and len(ul[-1]['allModules']) == 2, [n for n, f in got]
    msgs = mo.handle('UnstableModuleRerollRequest', {'itemId': k})
    assert '0|A|STM|msg_reroll_error_shards' in texts(msgs)
    pr.add_resource(GM.SHARD, 40)
    before = json.loads(json.dumps(rec))
    msgs = mo.handle('UnstableModuleRerollRequest', {'itemId': k})
    enc(msgs)
    res = first(msgs, 'UnstableModuleRestabilizeResultCommand')
    assert res['success'] and res['itemId'] == k and pr.resource(GM.SHARD) == 40 - R['charge']
    assert pr.d['logbook'][0]['infoText'] == 'his_rerolled_unstable_module' and pr.d['logbook'][0]['count'] == R['charge']
    assert GM.state(pr, k)['right'] == R['right'] - 1 and GM.state(pr, k)['previous']['attribute'] == before['attribute']
    assert GM.state(pr, k)['ships'] == before['ships']                    # only the attributes (official FAQ)
    # Salvage: return to the previous attributes (Salvage Core + Polychromium)
    msgs = mo.handle('UnstableModuleRestabiliseRequest', {'itemId': k, 'isSalvage': True})
    assert '0|A|STM|msg_reroll_error_salvage' in texts(msgs)
    grant(pr, GM.RETAIN)
    msgs = mo.handle('UnstableModuleRestabiliseRequest', {'itemId': k, 'isSalvage': True})
    enc(msgs)
    assert GM.state(pr, k)['attribute'] == before['attribute'] and 'previous' not in GM.state(pr, k)
    assert all(pr.resource(l) == 0 for l in GM.RETAIN)
    # its effect only on its own ships
    ship0 = GM.state(pr, k)['ships'][0]
    other = next(s for s in GM.all_ships() if s not in GM.state(pr, k)['ships'])
    assert GM.mods(pr, ship0, [k]) and not GM.mods(pr, other, [k])
    # it fits only its own ships (live round 2: DMG-XSP01 was fitted to Solaris Plus)
    assert GM.equip_allowed(pr, k, ship0) and not GM.equip_allowed(pr, k, other)
    sh = pr.add_ship(other)
    res = m.move({'items': [k], 'source': 'inventory', 'destination': 'ship', 'hangarId': pr.ship(sh)['hangarId'], 'configId': 1})
    assert first(res, 'HangarShipMoveItemsCommand')['result'] == 0 and k not in pr.config(sid=sh).get('upgrades', [])
    # recycling: the shard comes back, the item goes
    s0 = pr.resource(GM.SHARD)
    msgs = mo.handle('UnstableModuleRecycleRequest', {'itemId': k})
    enc(msgs)
    assert str(k) not in pr.d['items'] and pr.resource(GM.SHARD) == s0 + R['refund']
    assert pr.d['logbook'][0]['infoText'] == 'his_recycled_unstable_module'
    assert first(msgs, 'UnstableModuleRecycleResultCommand')['shardCommand']['shardsLeft'] == s0 + R['refund']


# ------------------------------------------------------------------ ships, abilities, drones
def ships():
    pr = new_profile('ships')
    m = shop(pr)
    a = ASM.Assembly(pr, lambda s: None)
    a.m = m
    # Plus ship: the base ship is spent (not the active one)
    key = 'recipe_blueprint-ship-citadel-plus'
    assert ASM.T[key]['parts']['ship_citadel'] == 1 and key in a.visible()
    grant(pr, ASM.T[key]['parts'])
    cnt = lambda loot, msgs: [f['item']['amount'] for n, f in msgs if n == 'InventoryItemUpdatedCommand' and f['item']['lootId'] == loot]
    assert cnt('ship_citadel', m.count_msgs()) == []                      # no ship: the counter is not sent
    msgs = m.reward('ship_citadel', 1)
    assert cnt('ship_citadel', msgs) == [1]                               # when the ship arrives, the client's Assembly counter
    sid = next(int(k) for k, s in pr.d['ships'].items() if s['lootId'] == 'ship_citadel')
    pr.d['active_ship'] = str(sid)
    # counter at login: including the active ship (the client knows the base ship only from this counter; Plus recipes showed it as missing)
    assert cnt('ship_citadel', m.count_msgs()) == [1]
    msgs = a.build({'recipeLootId': key})
    enc(msgs)
    assert INV.missing(pr, {'ship_citadel': 1}) and 'ship_citadel' in {s['lootId'] for s in pr.d['ships'].values()}
    assert '0|A|STM|assembly_warning_ship_in_use' in texts(msgs)             # active ship: the game's warning
    other = next(k for k, s in pr.d['ships'].items() if k != sid)
    pr.d['active_ship'] = str(other)
    u0 = pr.d['pilot']['uridium']
    msgs = a.build({'recipeLootId': key})
    enc(msgs)
    assert 'ship_citadel' not in {s['lootId'] for s in pr.d['ships'].values()} and pr.d['pilot']['uridium'] == u0 - 1000000
    assert cnt('ship_citadel', msgs) == [0]                               # the spent base ship drops from the counter
    msgs = a.collect({'recipeLootId': key}, now=time.time() + 43201)
    enc(msgs)
    assert 'ship_citadel-plus' in {s['lootId'] for s in pr.d['ships'].values()}
    e = pr.d['logbook'][0]                                          # logbook: %recipename% is the name of the result (info)
    assert (e['infoText'], e['info'], e['count']) == ('his_assembly_recipe_collected', 'ship_citadel-plus', 1), e
    # new ship reward: to the hangar list
    msgs = m.reward('ship_paladin', 1)
    enc(msgs)
    assert 'ship_paladin' in {s['lootId'] for s in pr.d['ships'].values()}
    # the ship's own ability durations (the client's ship data)
    raw = pr.add_ship('ship_hammerclaw')
    pr.d['active_ship'] = str(raw)
    assert SA.duration(pr, 'ability_aegis_shield-repair') == 3.0 and SA.cooldown(pr, 'ability_aegis_shield-repair') == 60.0
    pr.d['active_ship'] = str(pr.add_ship('ship_aegis'))
    assert SA.duration(pr, 'ability_aegis_shield-repair') == 5.0 and SA.cooldown(pr, 'ability_aegis_shield-repair') == 30.0
    # Apis/Zeus: one each on top of eight drones, not sold
    for _ in range(8):
        pr.add_drone('drone_flax')
    assert not m.drone_room('drone_iris') and m.drone_room('drone_apis')
    enc(m.reward('drone_apis', 1))
    enc(m.reward('drone_apis', 1))
    assert sum(1 for x in pr.d['drones'] if x['lootId'] == 'drone_apis') == 1 and m.drone_room('drone_zeus')
    # Spartan recipe: when the Kronos gate is finished
    assert 'recipe_blueprint-spartan' not in a.visible()
    pr.d.setdefault('gates', {}).setdefault('gates', {})['kronos'] = {'done': 1}
    assert 'recipe_blueprint-spartan' in a.visible()


# ------------------------------------------------------------------ P.E.T.
class FakeNpc:
    def __init__(self, nid, x, y):
        self.id, self.alive, self.mover = nid, True, world.Mover(x, y)


class FakeWorld:
    def __init__(self):
        self.target = None
        self.out, self.hits, self.npcs = [], [], {}
        self.last_combat = self.last_hurt = 0.0
        self.lock = threading.RLock()
        self.hero_dead = self.jumping = False
        self.money_msgs = None

    def send(self, msgs):
        send(msgs)
        self.out += msgs

    def hit_npc(self, nid, dmg, kind, attacker=None, **kw):
        self.hits.append((nid, dmg, attacker))


def pet_checks():
    pr = new_profile('pet')
    pr.add_resource('pet_designs_pet-cyborg', 1)                            # a design stored in the depot before Stage 6
    m = shop(pr)
    pet = m.pet
    enc(m.buy('pet_pet10', 1, 'petgear', 'petgear'))
    assert pet.owned and pet.d['heat'] == 0
    cyb = [int(k) for k, v in pr.d['items'].items() if v == 'pet_designs_pet-cyborg']
    assert len(cyb) == 1 and not pr.resource('pet_designs_pet-cyborg')    # the design in the depot moved to the inventory
    hid = pr.ship()['hangarId']
    move = lambda ids, slot='': m.move({'items': ids, 'source': 'inventory', 'destination': 'pet', 'hangarId': hid, 'configId': 1,
                                       'slotSet': slot})
    # design: look slot, the look in space; the second replaces the first
    msgs = move(cyb)
    enc(msgs)
    assert pet.config()['visual'] == cyb and pet.ship_type() == 191
    pc = first(msgs, 'HangarShipEquipmentCommand')['petConfigs'][0]
    assert pc['visual'] == cyb and pc['heat'] == []
    enc(m.reward('pet_designs_frozen', 1))
    fro = [int(k) for k, v in pr.d['items'].items() if v == 'pet_designs_frozen']
    enc(move(fro))
    assert pet.config()['visual'] == fro and pet.ship_type() == 160 and cyb[0] not in pr.equipped_ids()
    assert m.contents('pet_designs_frozen', 2) == [('pet_designs_frozen', 2)]
    # level requirement when buying a leveled gear (level 2: P.E.T. 4, level 3: 8)
    msgs = m.buy(GHR, 1, 'petgear', 'petgear', level=2)
    assert first(msgs, 'ShopItemBuyCommand')['resultId'] == 0
    assert first(msgs, 'ShopItemBuyCommand')['errorMessage']['enumBaseKey'] is not None
    pet.d['level'] = 8
    enc(m.buy(GHR, 1, 'petgear', 'petgear', level=3))
    ghr = [int(k) for k, v in pr.d['items'].items() if v == GHR]
    assert len(ghr) == 1 and pr.item_level(ghr[0]) == 3
    # G-HP1: +10,000 health per P.E.T. level
    pet.d['level'] = 2
    assert pet.hull_price() == 5000 and pet.hp_max() == 50000
    lst = m.shop_list('petgear')
    enc([lst])
    hull = next(it for it in lst[1]['itemList'] if it['lootId'] == PETM.HULL)
    assert hull['price'] == [5000.0] and hull['category'] == 'petgear'
    # the detail panel and the confirmation window (LevelDataList) show the price paid: not the 2,500 of the G-REP1 template (live 2026-10-24);
    # also with Shop Discount
    assert {(r['price'], r['cost']) for r in hull['LevelDataList']} == {(5000, '5,000 U.')}
    pr.d['shop_discount'] = time.time() + 60
    hull = next(it for it in m.shop_list('petgear')[1]['itemList'] if it['lootId'] == PETM.HULL)
    u = int(hull['price'][0])
    assert u < 5000 and {(r['price'], r['cost']) for r in hull['LevelDataList']} == {(u, '{:,} U.'.format(u))}
    pr.d['shop_discount'] = 0
    # the price of the level buttons is the same as the one charged (G-HR1: 32,000 / 55,000 instead of the recording's 15,000 / 32,000)
    for it in lst[1]['itemList']:
        if PETM.level_prices(it['lootId']):
            sold = [u for u in PETM.level_prices(it['lootId']) if u]      # 0: an unsold tier (the recording's row stays)
            assert [(r['price'], r['cost']) for r in it['LevelDataList'][:len(sold)]] == \
                [(u, '{:,} U.'.format(u)) for u in sold], it['lootId']
    assert m.price(GHR, 2) == ('uridium', next(it for it in lst[1]['itemList'] if it['lootId'] == GHR)['LevelDataList'][1]['price'])
    # level buttons are open by P.E.T. level (client: button i <= maxAmount; it stayed at 1 in the recording, user 2026-10-18)
    tops = {}
    for lv in (0, 3, 4, 7, 8, 15):
        pet.d['level'] = lv
        rows = {it['lootId']: it for it in m.shop_list('petgear')[1]['itemList'] + m.shop_list('protocol')[1]['itemList']
                if PETM.level_prices(it['lootId'])}
        assert len({(it['maxAmount'], it['maxlevel']) for it in rows.values()}) == 1, lv
        tops[lv] = rows[GHR]['maxAmount']
        # gears with a sold 4th tier have a "3X" button (recording: G-EL1/G-RL1 [1,2,3,3X]); protocols [1,2,3]
        assert all(it['levelGrades'] == ('[1,2,3,3X]' if l in PETM.GEARS and len(PETM.level_prices(l)) > 3 and PETM.level_prices(l)[3]
                                         else '[1,2,3]') for l, it in rows.items())
    assert tops == {0: 1, 3: 1, 4: 2, 7: 2, 8: 3, 15: 3}, tops
    pet.d['level'] = 2
    u0 = pr.d['pilot']['uridium']
    enc(m.buy(PETM.HULL, 3, 'petgear', 'petgear'))
    assert pet.hp_max() == 60000 and pr.d['pilot']['uridium'] == u0 - 5000 and pet.hull_price() == 10000
    enc(m.buy(PETM.HULL, 1, 'petgear', 'petgear'))
    assert pet.hp_max() == 70000 and pet.hull_price() is None
    msgs = m.buy(PETM.HULL, 1, 'petgear', 'petgear')
    assert first(msgs, 'ShopItemBuyCommand')['resultId'] == 0 and pet.hp_max() == 70000
    assert PETM.HULL not in {it['lootId'] for it in m.shop_list('petgear')[1]['itemList']}
    # HEAT slot: the first costs 20,000 U; laser/generator can be fitted, active from level 4
    pet.d['level'] = 8
    u0 = pr.d['pilot']['uridium']
    msgs = pet.unlock({'slotset': 'heat'})
    enc(msgs)
    assert msgs[0][1]['resultId'] == 1 and pr.d['pilot']['uridium'] == u0 - 20000 and pet.open_slots('heat') == 1
    assert msgs[0][1]['nextHeatSlotUridium'] == 50000 and pet.view()['maxHeatSlots'] == 1 and pet.view()['petHeatSlotPrice'] == 50000
    px = pr.new_item(PX01)
    p01 = pr.new_item(P01)
    enc(move([p01], 'pet'))
    enc(move([px], 'heat'))
    assert pet.config()['heat'] == [px] and pet.config()['lasers'] == [p01]
    res = move([pr.new_item(PX01)], 'heat')
    assert first(res, 'HangarShipMoveItemsCommand')['result'] == 0             # the single HEAT slot is full
    assert pet.lasers() == [P01]                                              # HEAT 0: the slot is not active
    pet.d['heat'] = float(PETM.HEAT_ROWS[4]['threshold'])
    pet.d['heat_cooldown'] = time.time() + 900
    assert pet.heat_lv() == 4 and pet.lasers() == [P01, PX01]
    assert abs(pet.laser_damage() - (280 + 280 * 1.04)) < 1e-6              # LF-PX01: HEAT 4 -> +%4
    pet.d['heat'] = 0.0
    # HEAT: warming up in space, level bonus to the ship
    w = FakeWorld()
    pet.w, pet.active, pet.mover = w, True, world.Mover(1000, 1000)
    pet.next_second = pet.tick_t = time.time()
    now = time.time()
    for k in range(60):
        pet.each_second(now + k)
    unstable = PETM.HEAT['gain_per_min']                                               # real recording: +1.8957 per minute
    assert unstable == 1.8957 and abs(pet.d['heat'] - unstable) < 1e-6
    w.last_combat = now + 100
    pet.each_second(now + 100)
    assert abs(pet.d['heat'] - (unstable + unstable / 60.0)) < 1e-6                         # no extra gain in combat (not seen in the recording)
    aiah = pr.new_item(AIAH, 3)
    pet.config()['protocols'].append(aiah)
    h0 = pet.d['heat']
    pet.each_second(now + 200)
    assert abs(pet.d['heat'] - h0 - (unstable / 60.0) * 1.03 * 1.1) < 1e-6          # AI-AH level 3 +3%; +10% per fitted part (forum 156747)
    off, pm0 = pr.mods(), pet.hp_max()
    pet.d['heat'] = PETM.HEAT_ROWS[2]['threshold'] - 0.01
    w.out = []
    hp0 = pr.d['ship']['hitMax']
    w.last_combat = now + 300
    pet.each_second(now + 300)
    hm = first(w.out, 'PetHeatUpdateCommand')
    assert hm and hm['heatLevel'] == 2 and hm['heatState'] == PETM.HEATING
    on = pr.mods()
    assert abs(on.get('npc', 0) - off.get('npc', 0) - 0.10) < 1e-9 and on.get('hp', 0) == off.get('hp', 0)
    assert pr.d['ship']['hitMax'] == hp0 and pet.hp_max() > pm0                               # the HP bonus goes to the P.E.T. (E5)
    assert first(w.out, 'PetHitpointsUpdateCommand')['hitpointsMax'] == pet.hp_max()
    # G-HR1: when selected, 4 s of HEAT -7/s, P.E.T. health -3,750/s, 13,000/s to aliens in range (250)
    pet.config()['gears'].append(ghr[0])
    w.npcs = {901: FakeNpc(901, 1100, 1000), 902: FakeNpc(902, 3000, 1000)}
    pet.d['hp'] = pet.hp_max()
    w.out = []
    pet.select(PETM.HEAT_RELEASE)
    vm = first(w.out, 'VisualModifierCommand')
    assert vm == {'userId': pet.pid, 'modifier': 107, 'attribute': 0, 'additionalAttribute': '', 'count': 0, 'activated': True}
    assert pet.d['gear'] == PETM.HEAT_RELEASE and pet.release_end
    h1, c1 = pet.d['heat'], pet.d['hp']
    pet.each_second(time.time())
    assert abs(pet.d['heat'] - (h1 - 7)) < 1e-6 and pet.d['hp'] == c1 - 3750 and w.hits == [(901, 13000, pet.pid)]
    assert pr.mods().get('npc', 0) == off.get('npc', 0) + 0.05                # HEAT dropped to 1: the bonus decreased
    for k in range(5):
        pet.each_second(time.time() + 1 + k)
    assert not pet.release_end and pet.d['gear'] == PETM.GUARD and len(w.hits) == 4
    w.out = []
    pet.select(PETM.HEAT_RELEASE)                                             # cooldown running
    assert '0|A|STM|msg_pet_heat-release-gear_cooldown_not_ready' in texts(w.out) and not pet.release_end
    pet.release_ready = 0
    w.out = []
    pet.each_second(time.time() + 10)
    assert '0|A|STM|msg_pet_heat-release-gear_cooldown_ready' in texts(w.out)
    # cooling: a delay when it stops, 0.5 per second when it ends; when it drops to a lower level that level's delay
    pet.d['heat'] = 330.0                                                       # level 4 (300) + 30
    w.out = []
    pet.deactivate()
    t0 = time.time()
    assert first(w.out, 'PetHeatUpdateCommand')['heatState'] == PETM.STABLE and pr.mods().get('npc', 0) == off.get('npc', 0)
    pet.cool(t0 + 899)
    assert pet.d['heat'] == 330.0
    pet.cool(t0 + 920)
    assert abs(pet.d['heat'] - 320.0) < 0.01 and pet.heat_state(t0 + 920) == PETM.COOLING
    pet.cool(t0 + 980)
    assert PETM.heat_level(pet.d['heat']) == 3 and pet.d['heat'] > 299.9 and pet.heat_state(t0 + 980) == PETM.STABLE
    pet.cool(t0 + 980 + 86400 - 100)
    assert PETM.heat_level(pet.d['heat']) == 3                                 # the delay of level 3 is 24 hours
    pet.cool(t0 + 1000 + 3 * 86400 + 12 * 3600 + 3600)
    assert pet.d['heat'] == 0
    # AI-CR1: cargo, even when the P.E.T. is not in space
    base = SHP.ITEMS['ships'][pr.ship()['lootId']]['cargo']
    c0 = pr.d['ship']['cargoSpaceMax']
    cr = pr.new_item(AICR, 3)
    pet.config()['protocols'].append(cr)
    m.apply_stats()
    assert pr.d['ship']['cargoSpaceMax'] == int(c0 * 1.12) or pr.d['ship']['cargoSpaceMax'] == int(base * 1.12)
    return pr


def session():
    pr = new_profile('session')
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pet'] = PETM.new_pet(pr)
    pr.d['pet'].update(heat=100.0, heat_cooldown=time.time() + 3600, heat_time=time.time())
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
        s.on_packet('LoginRequest', 7, {}, None)
        i = len(sock.msgs)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        hm = sock.first(i, 'PetHeatUpdateCommand')
        assert hm == {'heatState': PETM.STABLE, 'petHeatAmountMax': 150.0, 'heatLevel': 1, 'petHeatAmount': 100.0}, hm       # the bar's maximum is the next threshold
        i = len(sock.msgs)
        s.on_packet('HangarListRequest', 0, {}, None)
        pv = sock.first(i, 'HangarShipsCommand')['petView']
        assert pv['maxHeatSlots'] == 0 and pv['petHeatSlotPrice'] == 20000
    finally:
        if s.world:
            s.world.stop()
    return len(sock.msgs)


def drone_info():
    """The hangar's drone info (CreateItemInfo: "Effect: weaponEffect%/shieldEffect%", ...Bouns > 0 blue): level + design, as in combat."""
    pr = new_profile('drone_info')
    m = shop(pr)
    pr.d['drones'] = [dict(uid=k, lootId='drone_iris', level=6, points=0) for k in (1, 2)]
    for x in pr.d['drones']:
        pr.set_drone_design(x, 'design', pr.new_item('drone_designs_havoc'), 1)
    row = lambda: [(d['weaponEffect'], d['shieldEffect'], d['weaponBouns'], d['shieldBouns'])
                   for d in m.drone_config_msg(1, True)['setDroneEquipment']]
    assert row() == [(20.0, 20.0, 10.0, 0.0)] * 2, row()          # level 6: laser 10%, shield 20%; Havoc set: drone laser +10%
    pr.set_drone_design(pr.d['drones'][1], 'design', pr.new_item('drone_designs_hercules'), 1)   # the set breaks; Hercules: +15% to its shield
    assert row() == [(10.0, 20.0, 0.0, 0.0), (10.0, 38.0, 0.0, 18.0)], row()
    # also by an Assembly upgrade (user report 2026-10-24): Iris damage 0.5% per level (official Assembly FAQ), shield 1%; "Upgrade lvl." is level + 1
    pr.d['drones'][0]['upgrade'] = 5
    msg = m.drone_config_msg(1, True)['setDroneEquipment'][0]
    assert row()[0] == (round(110 * 1.025 - 100, 2), 26.0, round(110 * 1.025 - 110, 2), 6.0), row()
    assert (msg['damageUpgradeLevel'], msg['shieldUpgradeLevel']) == (6, 6)


def configs():
    """User reports (2026-10-24): drone designs per config, the Slot CPU's slot in the config it is fitted in, several from the same P.E.T.
    protocol, Iris/Apis/Zeus upgraded in Assembly, a config switch refreshes the CPUs and the look of the drones."""
    HAVOC, HERC, SLE = 'drone_designs_havoc', 'drone_designs_hercules', 'equipment_extra_cpu_sle-02'
    REP, FILL = 'equipment_extra_repbot_rep-1', 'equipment_extra_cpu_anti-z1'     # FILL: to fill a slot
    pr = new_profile('configs')
    m = shop(pr)
    sid, hid = pr.d['active_ship'], pr.ship()['hangarId']
    for c in pr.ship()['configs'].values():          # the seed's extras (JP-01, REP-2) fill the slots
        c['extra'] = []
    pr.sync_equipment()
    mv = lambda ids, src, dst, cid, **kw: m.move(dict(items=ids, source=src, destination=dst, hangarId=hid, configId=cid, **kw))
    res = lambda msgs: first(msgs, 'HangarShipMoveItemsCommand')['result']
    # one repair robot per config (user report 2026-10-24: two could be fitted); the client's text
    r1, r2 = pr.new_item(REP), pr.new_item('equipment_extra_repbot_rep-4')
    assert res(mv([r1], 'inventory', 'ship', 1)) == 1
    msgs = mv([r2], 'inventory', 'ship', 1)
    enc(msgs)
    err = first(msgs, 'HangarShipMoveItemsCommand')['errorMessage']
    assert res(msgs) == 0 and pr.config(1)['extra'] == [r1] and err['argsList'][-1]['value'] == ':res:items_special_generic_hint', err
    assert res(mv([r2], 'inventory', 'ship', 2)) == 1                                # one in the other config
    assert res(mv([r1], 'ship', 'inventory', 1)) == 1 and res(mv([r2], 'inventory', 'ship', 1)) == 1      # when removed it is fitted in its place
    assert res(mv([r2], 'ship', 'inventory', 1)) == 1 and res(mv([r2], 'ship', 'inventory', 2)) == 1
    assert not pr.config(1)['extra'] and not pr.config(2)['extra']
    # old saves: the design was on the drone itself (the same in two configs), later per config on the drone; P.E.T. gear in the P.E.T.'s
    # record -> everything into the active ship's record (user report 2026-10-25: after Transfer System it stayed fitted on the old ship)
    old, old2 = pr.new_item(HAVOC), pr.new_item(HAVOC)
    pr.d['drones'] = [dict(uid=1, lootId='drone_iris', level=1, points=0, design=old, appearance=None),
                       dict(uid=2, lootId='drone_iris', level=1, points=0, design={'2': old2}, appearance={})]
    pr.ship()['saved_drone_design'] = {'2': {'design': {'1': old2}, 'appearance': {}}}
    pr._migrate()
    assert all('design' not in x and 'appearance' not in x for x in pr.d['drones']), pr.d['drones']
    assert pr.ship()['drone_design'] == {'1': {'1': {'design': old}}, '2': {'1': {'design': old}, '2': {'design': old2}}}
    assert pr.ship()['saved_drone_design'] == {'1': {'2': {'design': old2}}}
    assert pr.hangar_map()[old] == hid and pr.hangar_map()[old2] == hid
    pr.ship()['drone_design'], pr.ship()['saved_drone_design'] = {}, {}
    # 10 Havoc in config 1, 10 Hercules in config 2: one does not change the other
    pr.d['drones'] = [dict(uid=k, lootId='drone_iris', level=1, points=0) for k in range(1, 11)]
    havoc, herc = [pr.new_item(HAVOC) for _ in range(10)], [pr.new_item(HERC) for _ in range(10)]
    for k, (a, b) in enumerate(zip(havoc, herc), 1):
        assert res(mv([a], 'inventory', 'drone', 1, droneId=k, slotSet='design')) == 1
        assert res(mv([b], 'inventory', 'drone', 2, droneId=k, slotSet='design')) == 1
    msgs = [m.equipment_cmd()]
    enc(msgs)
    got = {c['setId']: [x['design'] for x in c['setDroneEquipment']] for c in msgs[0][1]['droneConfigs']}
    assert got == {1: [[i] for i in havoc], 2: [[i] for i in herc]}, got
    assert abs(pr.mods()['drone_laser'] - 0.10) < 1e-9                         # active config 1: Havoc set
    assert all(m.hangar_item(i, HERC, 1, pr.hangar_map().get(i, 0))['hangarId'] == hid for i in herc)     # shown as fitted
    # config switch: Hercules's bonus, the drones in space with the Hercules look, the config's CPU in the shortcut bar
    tpl = next(x for x in game.TEMPLATE.entry.get('ready', []) if x['_m'] == 'MenuInitializationCommand')
    pr.patch_template('MenuInitializationCommand', tpl)
    cpu = 'equipment_extra_cpu_ajp-01'
    assert cpu in pr.menu_status_cache
    assert res(mv([pr.new_item(cpu)], 'inventory', 'ship', 2)) == 1
    m.last_config = 0
    msgs = m.switch_config(2)
    enc(msgs)
    assert not pr.mods().get('drone_laser') and pr.mods().get('hp', 0) >= 0.2 - 1e-9, pr.mods()
    hid_ = SHP.DESIGNS[HERC]['id']
    assert any(t.startswith('0|n|d|') and ('|%d|' % hid_) in t for t in texts(msgs)), texts(msgs)
    st = [f for n, f in msgs if n == 'MenuItemStatusCommand' and f['menuItemId'] == cpu]
    assert st and st[0]['visible'], [f['menuItemId'] for n, f in msgs if n == 'MenuItemStatusCommand']
    # wiping config 2 moves only config 2's designs to the inventory
    msgs = m.clear_config({'wipe': True, 'configId': 2, 'shipId': int(sid)})
    enc(msgs)
    assert all(not pr.drone_design_id(x, 'design', 2) for x in pr.d['drones'])
    assert [pr.drone_design_id(x, 'design', 1) for x in pr.d['drones']] == havoc
    m.last_config = 0
    m.switch_config(1)

    # Slot CPU: its slot is in the config it is fitted in (also while the other config is active); one per config; it cannot be removed while the slots it opened are full
    base = m.capacity('extra', sid, 1)
    sle = pr.new_item(SLE)
    assert res(mv([sle], 'inventory', 'ship', 2)) == 1
    cmd = m.equipment_cmd()[1]
    assert (cmd['extrasSlotsSize1'], cmd['extrasSlotsSize2']) == (base, base + 4), cmd
    # forum 127576: each extra type once per config -> fill the slots with separate CPUs
    fills = [l for l in ('equipment_extra_cpu_anti-z1', 'equipment_extra_cpu_anti-z1-xl', 'equipment_extra_cpu_rok-t01',
                         'equipment_extra_cpu_min-t01', 'equipment_extra_cpu_min-t02', 'equipment_extra_cpu_alb-x', 'equipment_extra_cpu_rb-x',
                         'equipment_extra_cpu_fb-x', 'equipment_extra_cpu_rd-x', 'equipment_extra_cpu_aim-01', 'equipment_extra_cpu_aim-02',
                         'equipment_extra_cpu_ish-01', 'equipment_extra_cpu_smb-01', 'equipment_extra_cpu_arol-x', 'equipment_extra_cpu_rllb-x',
                         'equipment_extra_cpu_cl04k-xs', 'equipment_extra_cpu_cl04k-m', 'equipment_extra_cpu_cl04k-xl')]
    reps = [pr.new_item(l) for l in fills[:base + 4]]
    dup = pr.new_item(FILL)
    assert res(mv([reps[0]], 'inventory', 'ship', 2)) == 1 and res(mv([dup], 'inventory', 'ship', 2)) == 0      # no second Anti-Z1
    assert res(mv([reps[0]], 'ship', 'inventory', 2)) == 1
    assert res(mv(reps[:base + 3], 'inventory', 'ship', 2)) == 1 and len(pr.config(2)['extra']) == base + 4
    assert res(mv(reps[base + 3:], 'inventory', 'ship', 2)) == 0                    # slots are full
    assert res(mv(reps[:base], 'inventory', 'ship', 1)) == 1
    assert res(mv([reps[base]], 'inventory', 'ship', 1)) == 0                       # no Slot CPU in config 1
    msgs = mv([pr.new_item(SLE)], 'inventory', 'ship', 2)
    enc(msgs)
    assert res(msgs) == 0                                                          # a second Slot CPU
    msgs = mv([sle], 'ship', 'inventory', 2)
    enc(msgs)
    err = first(msgs, 'HangarShipMoveItemsCommand')['errorMessage']
    assert res(msgs) == 0 and sle in pr.config(2)['extra'] and err['argsList'][-1]['value'] == ':res:drone_slotCPUinUse', err
    assert res(mv(reps[:base + 2], 'ship', 'inventory', 2)) == 1                    # it comes out when the slots are empty
    assert res(mv([sle], 'ship', 'inventory', 2)) == 1 and pr.config(2)['extra'] == [reps[base + 2]]
    assert m.equipment_cmd()[1]['extrasSlotsSize2'] == base
    # Transfer System and loading a record: the extras of a config with a Slot CPU fit
    assert res(mv([sle] + reps[:base + 2], 'inventory', 'ship', 2)) == 1
    m.save_config({'shipId': int(sid)})
    m.clear_config({'configId': 2, 'shipId': int(sid)})
    msgs = m.load_config({'shipId': int(sid)})
    enc(msgs)
    assert len(pr.config(2)['extra']) == base + 4, pr.config(2)['extra']
    # the client's inventory too: the loaded ones are fitted (not shown a second time in the inventory)
    hids = lambda msgs: {f['item']['itemId']: f['item']['hangarId'] for n, f in msgs if n == 'InventoryItemUpdatedCommand'}
    assert hids(msgs).get(sle) == hid and first(msgs, 'InventoryItemPack'), hids(msgs)
    sid2 = str(pr.add_ship('ship_liberator'))
    msgs = m.import_config({'originShipId': int(sid), 'targetShipId': int(sid2)})
    enc(msgs)
    assert first(msgs, 'HangarShipImportConfigCommand')['resultId'] == 1 and len(pr.config(2, sid2)['extra']) == base + 4
    assert hids(msgs).get(sle) == pr.ship(sid2)['hangarId'], hids(msgs)

    # P.E.T.: several of the same protocol can be fitted, one of the same gear
    m.grant_pet()
    pr.d['pet']['slot'].update(protocols=3, gears=2)
    radar = [pr.new_item('equipment_aiprotocol_ai-r1') for _ in range(3)]
    assert res(mv(radar, 'inventory', 'pet', 1, slotSet='protocols')) == 1 and m.pet.config(1)['protocols'] == radar
    gears = [pr.new_item('equipment_petgear_g-al1') for _ in range(2)]
    msgs = mv(gears, 'inventory', 'pet', 1, slotSet='gears')
    assert m.pet.config(1)['gears'] == gears[:1], m.pet.config(1)

    # Iris/Apis/Zeus: Assembly's Upgrade tab lists those in the inventory; upgraded by the drone id
    a = ASM.Assembly(pr, lambda s: None)
    a.m = m
    pr.d['drones'].append(dict(uid=11, lootId='drone_apis', level=1, points=0))
    inv = {f['item']['itemId']: f['item'] for n, f in m.count_msgs() if n == 'InventoryItemUpdatedCommand'}
    assert inv[1]['lootId'] == 'drone_iris' and inv[11]['lootId'] == 'drone_apis' and inv[11]['upgradeLevel'] == 0
    # the drone's level is InventoryItemAttributeKey.LEVEL (1): the Upgrade tab's bonus row comes from the "drone_iris<level-1>" data; when empty
    # a white icon and "-1%" (user report 2026-10-24)
    assert inv[1]['inventoryItemAttributes'] == [{'_': 'InventoryItemAttributeModule', 'key': 1, 'value': '1'}], inv[1]
    pr.drone(11)['level'] = 6
    it = m.drone_item(pr.drone(11))
    enc([it])
    assert it[1]['item']['inventoryItemAttributes'][0]['value'] == '6'
    pr.drone(11)['level'] = 1
    key = UPG.UP_OF['drone_apis']
    grant(pr, a.up.cost(key, 0, 1)[0])
    msgs = a.handle('AssemblyBuildRequest', {'recipeLootId': key, 'targetItemId': 11, 'amount': 1})
    assert first(msgs, 'AssemblyRecipeStatusUpdateCommand')['status']['_'] == 'AssemblyRecipeBuildStatusModule'
    a.up.st['%s|11' % key]['end_time'] = 0
    msgs = a.handle('AssemblyCollectRequest', {'recipeLootId': key, 'targetItemId': 11})
    enc(msgs)
    up = [f['item'] for n, f in msgs if n == 'InventoryItemUpdatedCommand' and f['item']['itemId'] == 11]
    assert UPG.drone_level(pr.drone(11)) == 1 and up and up[0]['upgradeLevel'] == 1, up


def transfer():
    """Transfer System (user reports 2026-10-24/25: lasers and generators fitted to drones, designs, P.E.T. gear and a module that could
    not be fitted to the target stayed on the old ship): the ship slots of both configs, drone slots, drone designs and P.E.T. gear go to
    the target, the target's old ones to the inventory; a module that cannot be fitted to the target goes to the inventory (a warning on
    screen); nothing stays fitted on the source; no item is duplicated or lost; transferring back restores the setup exactly; when the
    ship changes the AJP-01 state goes to the client."""
    LF4, B02, HAVOC = 'equipment_weapon_laser_lf-4', 'equipment_generator_shield_sg3n-b02', 'drone_designs_havoc'
    MOD = 'equipment_shipupgrade_dmg-gp01'                   # only the Goliath family (G-Champion ...), not fitted to Spectrum
    pr = new_profile('transfer')
    m = shop(pr)
    a, b = str(pr.add_ship('ship_goliath')), str(pr.add_ship('ship_spectrum'))
    pr.d['active_ship'] = a
    ha, hb = pr.ship(a)['hangarId'], pr.ship(b)['hangarId']
    pr.d['drones'] = [dict(uid=k, lootId='drone_iris', level=1, points=0) for k in range(1, 9)]
    pr._migrate()
    mv = lambda ids, dst, cid, hid, **kw: m.move(dict(items=ids, source='inventory', destination=dst, hangarId=hid, configId=cid, **kw))
    res = lambda msgs: first(msgs, 'HangarShipMoveItemsCommand')['result']
    drone_items, ship_items = {}, {}
    for c in (1, 2):
        for k in range(1, 9):
            ids = [pr.new_item(LF4 if (c + k) % 2 else B02) for _ in range(2)]
            assert res(mv(ids, 'drone', c, ha, droneId=k, slotSet='default')) == 1, (c, k)
            drone_items[(c, k)] = ids
        ship_items[c] = [pr.new_item(LF4) for _ in range(4)] + [pr.new_item(B02) for _ in range(3)]
        assert res(mv(ship_items[c], 'ship', c, ha)) == 1
    mod = pr.new_item(MOD)
    assert res(mv([mod], 'ship', 1, ha)) == 1 and pr.config(1, a)['upgrades'] == [mod]
    havoc = pr.new_item(HAVOC)
    assert res(mv([havoc], 'drone', 1, ha, droneId=1, slotSet='design')) == 1
    m.grant_pet()
    proto = pr.new_item('equipment_aiprotocol_ai-r1')
    assert res(mv([proto], 'pet', 1, ha, slotSet='protocols')) == 1
    old_b = pr.new_item(LF4), pr.new_item(B02), pr.new_item(HAVOC), pr.new_item('equipment_aiprotocol_ai-r1')   # the target's items
    assert res(mv([old_b[0]], 'ship', 1, hb)) == 1 and res(mv([old_b[1]], 'drone', 2, hb, droneId=3, slotSet='default')) == 1
    assert res(mv([old_b[2]], 'drone', 1, hb, droneId=2, slotSet='design')) == 1 and res(mv([old_b[3]], 'pet', 2, hb, slotSet='protocols')) == 1
    # the design and P.E.T. gear are tied to the ship: not fitted on the other ship, cannot be fitted there
    assert pr.drone_design_id(pr.drone(1), 'design', 1, b) is None and m.pet.config(1, b)['protocols'] == []
    assert res(mv([havoc], 'drone', 1, hb, droneId=1, slotSet='design')) == 0 and res(mv([proto], 'pet', 1, hb, slotSet='protocols')) == 0
    before_a = {c: {s: list(v) for s, v in cfg.items()} for c, cfg in pr.ship(a)['configs'].items()}
    items0 = dict(pr.d['items'])

    def equipped():
        """Duplication check: an item in at most one place in a config, in at most one ship across all configs (the same item may be fitted
        in both configs of one ship: the seed's ship) -> the fitted ids."""
        owner = {}
        for sid_ in pr.d['ships']:
            for c in ('1', '2'):
                ids = pr.ship_items(sid_, c)
                assert len(ids) == len(set(ids)), ('twice in config %s' % c, [i for i in set(ids) if ids.count(i) > 1])
                for i in ids:
                    assert owner.setdefault(i, sid_) == sid_, ('in two ships', i)
        return list(owner)

    msgs = m.import_config({'originShipId': int(a), 'targetShipId': int(b)})
    enc(msgs)
    assert first(msgs, 'HangarShipImportConfigCommand') == {'shipId': int(b), 'errorMessage': None, 'resultId': 1}
    for c in ('1', '2'):
        want = {s: [i for i in v if i != mod] for s, v in before_a[c].items()}
        assert pr.ship(b)['configs'][c] == want, (c, pr.ship(b)['configs'][c], want)
        assert pr.drone_config(c, b) == {str(k): drone_items[(int(c), k)] for k in range(1, 9)}, pr.drone_config(c, b)
    assert not pr.ship_items(a), pr.ship_items(a)                     # nothing stayed fitted on the old ship (the module too)
    eq = equipped()
    assert set(eq) <= set(int(i) for i in pr.d['items']), [i for i in eq if str(i) not in pr.d['items']]
    assert pr.d['items'] == items0                                                           # no item was deleted
    hm = pr.hangar_map()
    assert all(hm.get(i) == hb for ids in drone_items.values() for i in ids)
    assert not any(i in hm for i in old_b + (mod,))                          # the target's old items and the unfittable module are in the inventory
    # the design and P.E.T. gear are also on the new ship, the drones in space and the P.E.T. use it (when the active ship changes)
    assert pr.drone_design_id(pr.drone(1), 'design', 1, b) == havoc and m.pet.config(1, b)['protocols'] == [proto]
    assert pr.drone_design_id(pr.drone(1), 'design', 1, a) is None and m.pet.config(1, a)['protocols'] == []
    assert hm[havoc] == hm[proto] == hb
    # client: the target's drone slots and designs, P.E.T. slots in HangarShipEquipmentCommand, inventory items with the new hangar
    eqc = first(msgs, 'HangarShipEquipmentCommand')
    got = {c['setId']: {x['droneId']: x['defaults'] for x in c['setDroneEquipment']} for c in eqc['droneConfigs']}
    assert got[1][1] == drone_items[(1, 1)] and got[2][8] == drone_items[(2, 8)], got
    assert [x['design'] for x in eqc['droneConfigs'][0]['setDroneEquipment'] if x['droneId'] == 1] == [[havoc]]
    assert [c['protocol'] for c in eqc['petConfigs'] if c['setId'] == 1] == [[proto]], eqc['petConfigs']
    hids = {f['item']['itemId']: f['item']['hangarId'] for n, f in msgs if n == 'InventoryItemUpdatedCommand'}
    assert hids[drone_items[(2, 5)][0]] == hb and hids[ship_items[1][0]] == hb and hids[havoc] == hids[proto] == hb, hids
    assert all(hids[i] == 0 for i in old_b + (mod,)), hids
    # a warning on screen for the unfittable module
    notes = [f['messageModule']['message']['baseKey'] for n, f in msgs if n == 'MessageCommand']
    assert notes == [SHP.REASONS['transfer_inventory'][0]], notes
    assert pr.d['drone_equipment'] and not any(loots for lv, loots in pr.d['drone_equipment'])      # the active (source) ship's drones are empty
    # transfer back: the setup returns exactly (the module stayed in the inventory); no insufficient slot, no warning
    msgs = m.import_config({'originShipId': int(b), 'targetShipId': int(a)})
    enc(msgs)
    assert first(msgs, 'HangarShipImportConfigCommand')['resultId'] == 1 and not first(msgs, 'MessageCommand')
    for c in ('1', '2'):
        back = {s: sorted(v) for s, v in pr.ship(a)['configs'][c].items() if v}
        assert back == {s: sorted(i for i in v if i != mod) for s, v in before_a[c].items() if [i for i in v if i != mod]}, (c, back)
        assert pr.drone_config(c, a) == {str(k): drone_items[(int(c), k)] for k in range(1, 9)}
    assert all(lv and loots for lv, loots in pr.d['drone_equipment'])                          # the drones on the active ship are equipped again
    assert pr.drone_design_id(pr.drone(1), 'design', 1) == havoc and m.pet.config(1)['protocols'] == [proto]
    assert not pr.ship_items(b)
    equipped()
    assert pr.d['items'] == items0 and mod not in pr.hangar_map()
    # if the target's slots are not enough (Goliath's 4 lasers -> Phoenix's 1 slot) no transfer happens, nothing changes
    lib = str(pr.add_ship('ship_phoenix'))
    snap = json.dumps(pr.d['ships'], sort_keys=True)
    msgs = m.import_config({'originShipId': int(a), 'targetShipId': int(lib)})
    enc(msgs)
    assert first(msgs, 'HangarShipImportConfigCommand')['resultId'] == 0 and json.dumps(pr.d['ships'], sort_keys=True) == snap
    # ship change: the new ship's AJP-01 goes to the space map's jump panel (user report 2026-10-25: the old ship's
    # state stayed, apply_stats's messages were dropped)
    tpl = next(x for x in game.TEMPLATE.entry['entry'] if isinstance(x, dict) and x.get('_m') == 'CPUInitializationCommand')
    pr.patch_template('CPUInitializationCommand', {k: v for k, v in tpl.items() if k != '_m'})
    assert pr.cpu_init_sent['advancedJumpCPUEquipped'] is False
    assert res(mv([pr.new_item('equipment_extra_cpu_ajp-01')], 'ship', 1, hb)) == 1
    msgs, changed = m.activate({'shipId': int(b)})
    enc(msgs)
    assert changed and first(msgs, 'CPUInitializationCommand') == {'advancedJumpCPUEquipped': True, 'radarCPUEquipped': False}, msgs
    msgs, changed = m.activate({'shipId': int(a)})
    assert first(msgs, 'CPUInitializationCommand')['advancedJumpCPUEquipped'] is False
    print('Transfer System: ship and drone slots, two configs, design and P.E.T., unfittable module to the inventory, no duplication/loss, '
          'transfer back, insufficient slot, AJP-01 on ship change: ok')


def claim_all():
    """Assembly Claim All of many finished upgrades on fitted lasers (player report: the more items claimed at once, the longer the game froze):
    each item's inventory update, but the ship's equipment and the hangar grid pack once, carrying every item's new level,
    and the recipes' new states in one recipe list."""
    pr = new_profile('claim_all')
    m = shop(pr)
    a = ASM.Assembly(pr, lambda s: None)
    a.m = m
    key, n = UPG.UP_OF[LF3], 20
    ids = [pr.new_item(LF3) for _ in range(n)]
    pr.config()['laser'] = list(ids)
    pr.sync_equipment()
    for iid in ids:
        a.up.st['%s|%d' % (key, iid)] = dict(count=1, end_time=0, target=iid, level=1, paid={})
    reqs = [{'_': 'AssemblyRecipeKeyModule', 'lootId': key, 'targetId': iid} for iid in ids]
    msgs = a.handle('AssemblyCollectAllRequest', {'allRequests': reqs})
    enc(msgs)
    names = [k for k, f in msgs]
    assert all(UPG.item_level(pr, iid) == 1 for iid in ids)
    assert names.count('InventoryItemUpdatedCommand') == n and 'AssemblyRecipeStatusUpdateCommand' not in names
    assert names.count('HangarShipEquipmentCommand') == 1 and names.count('InventoryItemPack') == 1, names
    pk = first(msgs, 'InventoryItemPack')['items']
    assert sorted(it['itemid'] for it in pk) == sorted(ids) and all(it['level'] == 1 for it in pk)
    assert names.index('InventoryItemPack') > max(i for i, k in enumerate(names) if k == 'InventoryItemUpdatedCommand')
    assert names[-1] == 'AssemblyRecipeContentModule' and names.count(names[-1]) == 1
    # the collected rows are in the list as available: without them the client keeps showing the items as ready to collect
    rows = {r['targetItemId']: r['status']['_'] for r in msgs[-1][1]['recipes'] if r['recipeLootId'] == key}
    assert all(rows.get(iid) == 'AssemblyRecipeAvailableStatusModule' for iid in ids), rows
    # crafted recipes the same way; one that drops off the list with the claim (its event ended) is still removed from the client
    made = 'recipe_blueprint-module-laserlr'
    a.st['production'][made] = dict(count=1, end_time=0, previous=0)
    a.visible = lambda v=a.visible: [k for k in v() if k != made]
    a.shown = {made}
    msgs = a.handle('AssemblyCollectAllRequest', {'allRequests': [{'lootId': made, 'targetId': 0}]})
    enc(msgs)
    row = next(r for r in msgs[-1][1]['recipes'] if r['recipeLootId'] == made)
    assert row['status']['_'] != 'AssemblyRecipeReadyToCollectStatusModule' and made in a.shown, row


def main():
    data_checks()
    upgrades()
    claim_all()
    modules()
    drone_info()
    configs()
    transfer()
    ships()
    pet_checks()
    n = session()
    print('OK: data (upgrade/Disassembly classes, sale values, 33 new ships, ability durations and new effects, modules, '
          'P.E.T. designs, HEAT table), upgrade (Assembly, skip, collect, upgradeLevel, Upgrade Hour), Disassembly, '
          'ship modules (normal, unstable, Restabilize, Salvage, recycling), Plus ship (base ship is spent), new ship, '
          'Apis/Zeus, Spartan lock, P.E.T. (designs, level requirement, G-HP1, HEAT slots, LF-PX01, warm-up, bonuses, G-HR1, '
          'cooling, AI-CR1), session (HEAT at login, petView) (%d + %d messages)' % (len(SENT), n))


if __name__ == '__main__':
    main()
