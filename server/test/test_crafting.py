"""Crafting and economy test (roadmap stage 5; without a client):
- data: the client's recipes and the Dispatch collectors, Skylab tables (with the upgrade costs in the recording), keyed boxes,
  package contents, the encoding of the Skylab robot fields (the raw maxActive value in the recording is 12);
- Assembly: visible recipes, production (materials are spent, time, result on collection), the usage limit (USABLE_ONCE), skipping with uridium,
  the technology item result, the Silver Booty Key recipe;
- Dispatch: send fee, collecting when not ready, finishing at once with a Prime Coupon, rewards, slot purchase, the possible-reward list,
  gate dispatch (1 GGEU) and the gate's completion reward;
- Uridium Bank: earned uridium accumulates (sales and the bank itself do not count, cap), bought with credits;
- Skylab: the starting window in the recording, upgrade errors (main module level, credits, resources), production over time and the storage limit,
  upgrade completion, the energy rule, refinery inputs, the Xeno module, robots (12 active, the surplus in storage, in place of an expired one),
  transport (normal, instant, finishing the one on the way, cargo limit), cancel, on/off, the module window;
- loot boxes: distribution across maps, collecting without a key, automatic purchase of the green key, opening with a key (HUD counter, flight
  log), the P.E.T. does not collect, an owned design in the Black Light Cache -> 10,000 U;
- shop: package contents (technology, resource, hourly booster, a design without a ship in storage), a package with a ship that the server lacks is hidden,
  Assembly materials and the key are bought, the sale value of an item not in the shop, the PRC-B00 probability;
- session: the profile's Dispatch slots in the login bundle, bank accumulation and key counters; Skylab/Dispatch/Assembly/bank requests.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_crafting.py
"""
import json, os, sys, time, tempfile, threading
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import local_only  # noqa: E402
TMP = tempfile.mkdtemp(prefix='oo_crafting_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import world                  # noqa: E402
import assembly as ASM        # noqa: E402
import dispatch as DSP        # noqa: E402
import bank as BANK          # noqa: E402
import settings as SET        # noqa: E402
import skylab as SKY          # noqa: E402
import loot as LOOT          # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
import technology as TECH        # noqa: E402
import booster as BOOSTER     # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
REC = os.path.join(SERVER, 'recording', 'kayitlar', 'do_20261015_185112_mesajlar.jsonl')


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def enc(msgs):
    """The messages can be encoded with the client's protocol -> their names."""
    send(msgs)
    return [n for n, f in msgs]


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def texts(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


def first(msgs, name):
    return next((f for n, f in msgs if n == name), None)


def codes(msgs, kind='sucessId'):
    """The text codes in the Skylab receipt. Because the client shows only errorId, the successes are there too (live test H37): sucessId
    is always empty; when 'sucessId' is requested the success codes (SUCCESS), when 'errorId' is requested the error codes."""
    r = [f for n, f in msgs if n == 'SkylabUnifiedReceiptCommand']
    if not r:
        return None
    assert r[-1]['sucessId'] == []
    allc = [c['enumBaseKey'] for c in r[-1]['errorId']]
    return [c for c in allc if (c in SUCCESS) == (kind == 'sucessId')]


SUCCESS = {37, 38, 40, 43, 45, 46, 52, 53}           # Skylab's success/history texts (BaseKey)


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

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def legacy(self, i):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule']


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    m.gates.m = m
    return m


# ------------------------------------------------------------------ data
def data_checks():
    T = ASM.T
    assert len(T) == 657 and sum(1 for r in T.values() if "recorded" in r) == 186          # + 7 Neon designs (1.1.120); + C-Strike/C-Aegis Resonator (1.1.119); + Season XV Helios (game.xml 1.1.116); official server recording 2026-10-25
    assert T['recipe_blueprint-booty-key-silver']['parts'] == {'resource_collectable_darksilver-coin': 25}
    assert len(DSP.R) == 21 and DSP.R['1']['code'] == 'A-01' and DSP.R['1']['fee'] == {'currency_credits': 200000}
    S = SKY.S
    assert len(S['levels']) == 20 and S['levels'][0]['solar'] == 170 and S['levels'][0]['energy'] == 16
    c = S['costs']['collectors'][1]                     # recording: collector 1 -> 2
    assert (c['credits'], c['source'], c['uridium'], c['duration_sec'] // 60) == (13081, 566, 1189, 138)
    b = S['costs']['basicSolarStorage'][1]              # recording: main module 1 -> 2
    assert (b['credits'], b['source'], b['uridium'], b['duration_sec'] // 60) == (16352, 707, 1487, 138)
    assert S['levels'][17]['production']['promerium'] == 1730 and S['levels'][19]['production']['prometid_duranium'] == 20806
    assert set(LOOT.BOXES) == {'PIRATE_BOOTY', 'PIRATE_BOOTY_GOLD', 'PIRATE_BOOTY_RED', 'PIRATE_BOOTY_BLUE', 'BLACK_BOOTY_BOX',
                             'PIRATE_BOOTY_SILVER', 'UNSTABLE_BLACKLIGHT_CACHE', 'BLACKLIGHT-CRYPT',
                             'EMPYRIAN_BOOTY_BOX', 'PROSPEROUS_BOOTY_BOX', 'LUCENT_ALIEN_EGG_BOOTY_BOX',      # event boxes (stage 7b)
                             'GREEN_ECHO_BOX', 'BLUE_ECHO_BOX', 'PURPLE_ECHO_BOX', 'RED_ECHO_BOX',            # Echo chests (stage 9)
                             'ASTRAL_BOOTY_BOX', 'ASTRAL_PRIME_BOOTY_BOX', 'MASQUE_BOOTY_BOX', 'PERSEUS_BLESSING_BOOTY_BOX',
                             'PROMETHEUS_BOOTY_BOX', 'LAUREL_BOX', 'BATTLEPASS',                               # E7, E8
                             'APOTHEOSIS'}                                                                     # 1.1.115
    assert not any(k in ('EMPYRIAN_BOOTY_BOX', 'PROSPEROUS_BOOTY_BOX', 'LUCENT_ALIEN_EGG_BOOTY_BOX') for k, n in LOOT.spawns('1-2'))
    assert LOOT.CODES['BK'] == 'PIRATE_BOOTY' and LOOT.BOXES['PIRATE_BOOTY_GOLD']['key'] == 'resource_booty-key'
    # the client's AssembleBootyKeysUpdate (Hero.BootyKeys*Amount): BK green, BKP Prosperous, BKPR Prometheus, BKE* Echo (the green BKP
    # was going out, the User window's hint said "Prosperous Fragment": user report 2026-10-24)
    assert (LOOT.CODES['BKP'], LOOT.CODES['BKPR'], LOOT.CODES['BKEG'], LOOT.CODES['BKER']) == ('PROSPEROUS_BOOTY_BOX', 'PROMETHEUS_BOOTY_BOX',
                                                                                    'GREEN_ECHO_BOX', 'RED_ECHO_BOX')
    red = LOOT.BOXES['PIRATE_BOOTY_RED']['reward']
    assert abs(sum(r[2] for r in red) - 100) < 0.01 and ['ammunition_laser_mcb-25', 30000, 7.0] in red
    assert len(LOOT.BOXES['UNSTABLE_BLACKLIGHT_CACHE']['reward']) == 50
    pk = SHP.ITEMS['payment_packages']
    assert pk['package_event-deal-halloween-tech'] == [['tech_battle-repair-bot2', 5], ['tech_shield-backup2', 10],
                                                       ['tech_energy-leech', 10], ['tech_frost-field', 10], ['resource_ore_osmium', 1000]]
    assert pk['package_event-deal-dmg-npc-boosters'][0] == ['booster_npc-b01', 10]
    # the hand-found encoding of the Skylab robot window: the raw 50331648 in the recording = 12 (at most per collector)
    raw = P.encode_message('SkylabViewModuleBackCommand', dict(moduleName='X', productivity=dict(
        _='SkylabModuleProductivityCommand', maxActive=12, bonus=4, inStorage=3)))
    prod = P.decode_message(raw)[2]['productivity']
    assert (prod['maxActive'], prod['bonus'], prod['inStorage']) == (12, 4, 3)
    if not local_only.missing('server/recording/kayitlar/do_20261015_185112_mesajlar.jsonl'):
        for line in open(REC, encoding='utf8'):
            if '"SkylabViewModuleBackCommand"' in line and '"PROMETIUM_COLLECTOR"' in line:
                pid = json.loads(line)['id']
                break
        assert pid


# ------------------------------------------------------------------ Assembly
def assembly():
    pr = new_profile('asm')
    m = shop(pr)
    a = ASM.Assembly(pr, lambda s: None)
    a.m = m
    vis = a.visible()
    extra = ASM.event_recipes(pr)                               # the ones not in the recording (E3; test_material_chain.py)
    # d8501e4b: the reference recording's (2026-10-25) AssemblyRecipeContentModule has 211 recipes; Saturn Transmitter is visible too (forum 127576): 186
    assert len(vis) == 186 + len(extra) and vis[0] == min(ASM.T, key=lambda k: ASM.T[k].get('recorded', 10 ** 9))
    content = a.content()
    assert enc([content]) == ['AssemblyRecipeContentModule'] and len(content[1]['recipes']) == 213 + len(extra)   # + upgrade class2-erebus, disassemble-xenoresonator (1.1.119)
    key = 'recipe_blueprint-tech-backupshield-uridium'          # 2,800 U -> 1 Backup Shield
    u0 = pr.d['pilot']['uridium']
    msgs = a.build({'recipeLootId': key, 'amount': 3})
    enc(msgs)
    st = first(msgs, 'AssemblyRecipeStatusUpdateCommand')['status']
    assert st['_'] == 'AssemblyRecipeBuildStatusModule' and st['buildAmount'] == 3 and pr.d['pilot']['uridium'] == u0 - 8400 * (100 - round(m.discount() * 100)) // 100      # less Premium 5% as the client shows
    assert a.collect({'recipeLootId': key})[0][1]['status']['_'] == 'AssemblyRecipeBuildStatusModule'      # time not up
    msgs = a.collect({'recipeLootId': key}, now=time.time() + 60)
    enc(msgs)
    assert TECH.count(pr, 'tech_backup-shields') == 3 and pr.d['assembly']['counter'][key] == 3
    # on an unlimited recipe the client's "Crafting Limit" counter is 0 (MaxUses is the most a production can yield; live test H32)
    st = a.status(key)
    assert st['_'] == 'AssemblyRecipeAvailableStatusModule' and st['currentBuildCount'] == 0, st
    # skipping time: 1 U per remaining minute
    a.build({'recipeLootId': key, 'amount': 1})
    pr.d['assembly']['production'][key]['end_time'] = time.time() + 600
    u1 = pr.d['pilot']['uridium']
    enc(a.skip({'recipeLootId': key}))
    assert pr.d['pilot']['uridium'] == u1 - 10 and a.status(key)['_'] == 'AssemblyRecipeReadyToCollectStatusModule'
    a.collect({'recipeLootId': key})
    # once: Bastion (Nano Case, Prismatic Socket, Nano Condenser) -> ship; then unusable
    key = 'recipe_blueprint-bastion'
    for l, n in ASM.T[key]['parts'].items():
        pr.add_resource(l, n)
    enc(a.build({'recipeLootId': key}))
    enc(a.collect({'recipeLootId': key}, now=time.time() + 60))
    assert 'ship_g-bastion' in {s['lootId'] for s in pr.d['ships'].values()}
    assert a.status(key) == {'_': 'AssemblyRecipeUnavailableStatusModule', 'type': ASM.ALREADY_USED}
    assert a.build_count(key) == 1
    assert a.build({'recipeLootId': key})[0][1]['status']['_'] == 'AssemblyRecipeUnavailableStatusModule'
    # not enough material: nothing is spent; Silver Booty Key recipe (25 Darksilver Coin)
    key = 'recipe_blueprint-booty-key-silver'
    pr.add_resource('resource_collectable_darksilver-coin', 24)
    a.build({'recipeLootId': key})
    assert key not in pr.d['assembly']['production'] and pr.resource('resource_collectable_darksilver-coin') == 24
    pr.add_resource('resource_collectable_darksilver-coin', 1)
    a.build({'recipeLootId': key})
    enc(a.collect({'recipeLootId': key}, now=time.time() + 60))
    assert pr.resource('resource_booty-key-silver') == 1 and pr.resource('resource_collectable_darksilver-coin') == 0
    import achievement as ACV                    # 3+ different items assembled: Assembly Neophyte (2), not yet Tinkerer (4)
    made = sum(1 for v in pr.d['assembly']['counter'].values() if v > 0)
    has = set(ACV.state(pr)['titles'])
    assert ('title_achievement_assembly_item-crafting-1' in has) == (made >= 2) and ('title_achievement_assembly_item-crafting-2' in has) == (made >= 4), (made, has)
    # timer: a finished production is reported to the client
    got = []
    a.send = got.extend
    a.build({'recipeLootId': 'recipe_blueprint-tech-chainpulse-uridium'})
    a.next_tick = 0
    a.tick(time.time() + 60)
    assert got and got[0][1]['status']['_'] == 'AssemblyRecipeReadyToCollectStatusModule'


# ------------------------------------------------------------------ Dispatch and bank
def dispatch_bank():
    pr = new_profile('dsp')
    m = shop(pr)
    d = DSP.Dispatch(pr, m.gates, lambda s: None)
    d.m = m
    assert d.slot_info()[1] == {'currentMaxSlotCount': 2, 'availableSlotCount': 2}
    lst = d.retriever_list(DSP.AVAILABLE)
    assert enc(lst) == ['DispatchGetRetrieverListCommand', 'DispatchActiveEventCommand'] and len(lst[0][1]['retrieverList']) == 21
    c0 = pr.d['pilot']['credits']
    msgs = d.send({'dispatchId': 1})
    enc(msgs)
    assert first(msgs, 'DispatchMessageCommand')['messageType'] == DSP.SUCCESS_SEND_RETRIEVER and pr.d['pilot']['credits'] == c0 - 200000
    assert d.slot_info()[1]['availableSlotCount'] == 1
    # sending from the Available tab: no list in the reply (on every list the client draws the running dispatches from its cache onto the open tab:
    # the running list was drawn onto Available, H34; the Available list showed the old cache, user 2026-10-18)
    assert first(msgs, 'DispatchGetRetrieverListCommand') is None
    lst = d.retriever_list(DSP.IN_PROGRESS)[0][1]['retrieverList']           # the IN PROGRESS tab's request: a new dispatch
    assert [(x['id'], x['slotId']) for x in lst] == [(1, 1)] and 0 < lst[0]['duration'] <= DSP.R['1']['duration_sec']
    assert d.collect({'slotId': 1})[0][1]['messageType'] == DSP.ERROR_NOT_READY
    msgs = d.instant({'slotId': 1})                                           # no Prime Coupon
    assert msgs[0][0] == 'DispatchLootMessageCommand' and msgs[0][1]['messageType'] == DSP.NO_RESOURCE
    pr.add_resource('resource_collectable_quickcoupon', 1)
    enc(d.instant({'slotId': 1}))
    msgs = d.collect({'slotId': 1})
    enc(msgs)
    loots = first(msgs, 'DispatchLootMessageCommand')
    assert loots['messageType'] == DSP.COLLECTED and len(loots['loots']) == 5 and not pr.d['dispatch']['sent']
    pr.d['pilot']['credits'] = 0
    msgs = d.send({'dispatchId': 1})                                          # the "not enough resources" reply in the recording
    assert msgs[0][1]['messageType'] == DSP.NO_RESOURCE and msgs[0][1]['loots'][0]['lootId'] == 'currency_credits'
    pr.d['pilot']['credits'] = 10 ** 9
    u0 = pr.d['pilot']['uridium']
    enc(d.buy_slot())
    assert pr.d['dispatch']['slot'] == 3 and pr.d['pilot']['uridium'] == u0 - 50000
    pkg = d.reward_package({'dispatchId': 1})
    assert enc(pkg) == ['DispatchGetRewardPackageCommand'] and pkg[0][1]['rewards']
    # gate dispatch: built Alpha (wave 1), 1 GGEU -> completion reward after 1 hour
    g = m.gates.gate('alpha')
    g['parts'] = list(range(GT.GATES['alpha']['part']))
    assert any(x['gateId'] == 1 for x in d.gate_list()[0][1]['gateList'])            # visible in the list (report 2026-10-28) but
    assert d.send_gate({'gateId': 1})[0][1]['messageType'] == DSP.ERROR_INCOMPLETE_GATE   # a gate that has never been completed is not sent (forum 160334)
    g['done'] = 1
    assert any(x['gateId'] == 1 and x['status'] == DSP.AVAILABLE and x['timeLeft'] == DSP.D['gate']['duration_sec'] for x in d.gate_list()[0][1]['gateList'])
    assert d.send_gate({'gateId': 1})[0][1]['messageType'] == DSP.NO_RESOURCE
    pr.add_resource('resource_collectable_ggeu', 1)
    g['next'] = [3]                                                           # a part spun while the built gate waited
    enc(d.send_gate({'gateId': 1}))
    # the gate goes with the dispatch: not built any more (can't be prepared and played meanwhile); parts spun now build the next one and
    # stay after the collection (player report 2026-11-02)
    g = m.gates.gate('alpha')
    assert not m.gates.built('alpha') and g['parts'] == [3] and not g['ready'] and g['done'] == 1
    g['parts'].append(5)
    assert d.collect_gate({'gateId': 1})[0][1]['messageType'] == DSP.ERROR_NOT_READY
    u0 = pr.d['pilot']['uridium']
    msgs = d.collect_gate({'gateId': 1}, now=time.time() + 4000)
    enc(msgs)
    done = [f for n, f in msgs if n == 'DispatchLootMessageCommand']
    assert done and done[-1]['messageType'] == DSP.COLLECTED and pr.d['pilot']['uridium'] >= u0 + GT.GATES['alpha']['reward']['uridium']
    g = m.gates.gate('alpha')
    assert {3, 5} <= set(g['parts']) and g['done'] == 2 and 'dispatched' not in g

    # Uridium Bank
    pr = new_profile('bank')
    assert BANK.value(pr) == 0
    pr.gain(uridium=1500, reason='collect_bonusbox')
    pr.gain(uridium=700, reason='sell_ore')                                   # a sale does not count
    assert BANK.value(pr) == 1500
    info = BANK.info_cmd(pr)
    assert enc([info]) == ['UridiumBankInfoCommand'] and info[1]['maxValue'] == 34500 and info[1]['price'] == '150000 C'
    pr.gain(uridium=10 ** 6, reason='quest_won')
    assert BANK.value(pr) == 34500
    pr.d['pilot']['credits'] = 0
    BANK.claim(pr, log=lambda s: None)
    assert BANK.value(pr) == 34500
    pr.d['pilot']['credits'] = 4 * 10 ** 6
    u0 = pr.d['pilot']['uridium']
    enc(BANK.claim(pr, log=lambda s: None))
    assert BANK.value(pr) == 0 and pr.d['pilot']['uridium'] == u0 + 34500 and pr.d['pilot']['credits'] == 4 * 10 ** 6 - 3450000


# ------------------------------------------------------------------ Skylab
def skylab():
    pr = new_profile('sky')
    m = shop(pr)
    lab = SKY.Skylab(pr, lambda s: None)
    lab.m = m
    t0 = time.time()
    msgs = lab.handle('SkylabActionRequest', {'subaction': ''})
    assert enc(msgs) == ['SkylabMainViewCommand', 'SkylabUnifiedReceiptCommand']
    if not local_only.missing('server/recording/kayitlar/do_20261015_185112_mesajlar.jsonl'):                                                    # the starting window in the recording, exactly
        rec = next(json.loads(l)['fields'] for l in open(REC, encoding='utf8') if '"SkylabMainViewCommand"' in l)
        strip = lambda x: [{k: v for k, v in e.items() if k != '_'} for e in x]
        assert strip(msgs[0][1]['listModule']) == strip(rec['listModule'])
        assert strip(msgs[0][1]['oreList']) == strip(rec['oreList'])
        assert msgs[1][1]['transportPrice'] == 1250
    # errors in the recording: a collector cannot pass the main module (31), not enough credits for the main module (32)
    assert codes(lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'PROMETIUM_COLLECTOR'}), 'errorId') == [31]
    c = pr.d['pilot']['credits']
    pr.d['pilot']['credits'] = 1000
    assert codes(lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'BASE_MODULE'}), 'errorId') == [32]
    pr.d['pilot']['credits'] = c
    assert codes(lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'BASE_MODULE'}), 'errorId') == [33]
    # production: 2,200 raw materials per hour (level 1), storage limit 105,600
    lab.st['last'] = t0
    lab.advance(t0 + 3600)
    assert lab.amount('1') == 2400 and lab.amount('2') == 2400 and lab.amount('11') == 0
    lab.advance(t0 + 3600 * 60)
    assert lab.amount('1') == 105600
    t = t0 + 3600 * 60
    # main module upgrade: credits + 707 of each resource, 138 min; the same module cannot be done twice, the other modules can be upgraded at the same time
    c = pr.d['pilot']['credits']
    err, ok = lab.upgrade('BASE_MODULE', t)
    assert ok == [40] and pr.d['pilot']['credits'] == c - 16352 and lab.amount('3') == 105600 - 707 and lab.state('BASE_MODULE') == 'UPGRADE'
    assert lab.check_upgrade('BASE_MODULE') == 42 and lab.check_upgrade('SOLAR_MODULE') != 42
    out = lab.render(lab.advance(t + 138 * 60 + 1))
    enc(out)
    assert lab.level('BASE_MODULE') == 2 and lab.state('BASE_MODULE') == 'ACTIVE' and codes(out) == [46]
    st = [f for n, f in out if n == 'SkylabUnifiedReceiptCommand'][-1]['errorId'][0]
    args = {a['key']: a['value'] for a in st['argsList']}
    assert args[SHP.ARG_KEYS['_module_']] == ':res:skylab_base_module' and args[SHP.ARG_KEYS['_level_']] == '2', args
    t += 138 * 60 + 1
    # refinery: Prometid 20 Prometium + 10 Endurium; instant setup with uridium
    u = pr.d['pilot']['uridium']
    err, ok = lab.instant_upgrade('PROMETID_REFINERY', t)
    assert ok == [45] and lab.level('PROMETID_REFINERY') == 1 and pr.d['pilot']['uridium'] == u - 750 and lab.working('PROMETID_REFINERY')
    lab.advance(t + 3600)
    t += 3600
    made = lab.st['storage']['11']
    assert abs(made - 110) < 0.01 and lab.amount('1') > 105600 - 400            # the collector refills what was spent
    # energy: sun 170; main module 19 at level 2, the others 16: Xeno, Duranium and Seprom fit (163), Promerium does not (39)
    for k in ('XENO_MODULE', 'DURANIUM_REFINERY', 'SEPROM_REFINERY'):
        assert lab.instant_upgrade(k, t)[1] == [45], k
    assert lab.consumption() == 163 and lab.solar() == 170
    assert lab.instant_upgrade('PROMERIUM_REFINERY', t)[1] == [45] and not lab.module('PROMERIUM_REFINERY')['enabled']
    assert lab.toggle('PROMERIUM_REFINERY', True) == ([39], [])
    assert lab.toggle('SEPROM_REFINERY', False) == ([], [37]) and lab.toggle('PROMERIUM_REFINERY', True) == ([], [38])
    assert lab.toggle('BASE_MODULE', False) == ([], []) and lab.working('BASE_MODULE')
    # the Xeno module provides Xenomit, the Promerium refinery spends Prometid + Duranium + Xenomit
    lab.advance(t + 3600)
    t += 3600
    assert abs(lab.st['storage']['13'] - 11) < 0.01 and lab.amount('4') == 0          # 11 Xenomit per hour, all to Promerium
    view = lab.view('XENO_MODULE', t)
    assert enc([view]) == ['SkylabViewModuleBackCommand'] and view[1]['xenoInfo']['activeEfficiency'] == 11
    # robots: 250 credits (+1%) / 50 uridium (+4%); 12 active, the surplus in storage and in place of an expired one
    for i in range(13):
        enc(lab.buy_robot({'construction': 'PROMETIUM_COLLECTOR', 'robotType': 2 if i == 0 else 1}, t))
    assert len(lab.st['robots']['PROMETIUM_COLLECTOR']) == 12 and lab.st['backup']['PROMETIUM_COLLECTOR'] == [1]
    assert lab.efficiency('PROMETIUM_COLLECTOR') == 100 + 4 + 11 and lab.production('PROMETIUM_COLLECTOR') == int(2200 * 1.15)
    v = lab.view('PROMETIUM_COLLECTOR', t)[1]['productivity']
    assert (v['active'], v['inStorage'], v['maxActive'], v['bonus']) == (12, 1, 12, 15)
    lab.advance(t + 48 * 3600 + 1)
    t += 48 * 3600 + 1
    assert len(lab.st['robots']['PROMETIUM_COLLECTOR']) == 1 and not lab.st['backup']['PROMETIUM_COLLECTOR']
    # transport: cargo limit, normal (1 hour), finishing the one on the way, instant sending
    pr.d['ship']['cargoSpaceMax'] = 1000
    pr.sync_cargo()
    assert lab.transport({'countPrometium': 5000}, t)[0] == [50]
    assert lab.transport({}, t)[0] == [49]
    err, ok, extra = lab.transport({'countPrometium': 300, 'countPrometid': 20}, t)
    assert ok == [52] and not extra and lab.st['transport']['cargo'] == {'1': 300, '11': 20}
    assert lab.transport({'countTerbium': 10}, t)[0] == [48]
    out = lab.render(lab.advance(t + 3601))
    enc(out)
    assert pr.ore_count(0) == 300 and pr.ore_count(4) == 20 and codes(out) == [53] and not lab.st['transport']
    err, ok, extra = lab.transport({'countEndurium': 100}, t)
    u = pr.d['pilot']['uridium']
    err, ok, extra = lab.transport({'transportMode': 'instantFinish'}, t)
    out = lab.render(extra)
    assert ok == [53] and pr.ore_count(1) == 100 and pr.d['pilot']['uridium'] == u - 1250
    msgs = lab.handle('SkylabActionRequest', {'subaction': 'startTransport', 'transportMode': 'fast', 'countTerbium': 50})
    enc(msgs)
    assert pr.ore_count(2) == 50 and codes(msgs) == [52, 53]
    # cancel: what was spent does not come back (the client's warning)
    lab.st['last'] = time.time()
    c = pr.d['pilot']['credits']
    lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'SOLAR_MODULE'})
    msgs = lab.handle('SkylabActionRequest', {'subaction': 'abortUpgrade', 'construction': 'SOLAR_MODULE'})
    enc(msgs)
    assert codes(msgs) == [43] and lab.level('SOLAR_MODULE') == 1 and pr.d['pilot']['credits'] == c - 16352
    # finishing a running upgrade with uridium
    msgs = lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'STORAGE_MODULE'})
    # after the operation the module page does not go away: the client closes the page and returns to the main page (it used to reopen with the old state)
    assert 'SkylabViewModuleBackCommand' not in enc(msgs) and lab.state('STORAGE_MODULE') == 'UPGRADE'
    assert [f for n, f in msgs if n == 'SkylabMainViewCommand']
    msgs = lab.handle('SkylabActionRequest', {'subaction': 'instantFinishUpgrade', 'construction': 'STORAGE_MODULE'})
    assert 'SkylabViewModuleBackCommand' not in enc(msgs)
    assert lab.level('STORAGE_MODULE') == 2 and codes(msgs) == [45, 46] and lab.capacity('1') == SKY.LEVELS[1]['storage']['raw']
    # on a robot purchase the page stays open (SendBuyRobot does not close the page): the module page does not go away (when opening it the client
    # switched the tab to Info), the Productivity tab is refreshed with its own command; the notice says "Skylab robots bought" (no "Ok" window without text)
    msgs = lab.handle('SkylabPurchaseRobotRequest', {'construction': 'PROMETIUM_COLLECTOR', 'robotType': 1})
    names = enc(msgs)
    assert 'SkylabViewModuleBackCommand' not in names and 'SkylabModuleProductivityCommand' in names
    rc = next(f for n, f in msgs if n == 'SkylabUnifiedReceiptCommand')
    assert rc['construction'] == 'PROMETIUM_COLLECTOR' and rc['errorId'][0]['argsList'][0]['value'] == ':res:skylab_history_robots_bought'
    # a notice without text (toggling a module that does not close, cancelling when no upgrade is running) does not open a window: construction empty
    for sub, key in (('setInactive', 'BASE_MODULE'), ('abortUpgrade', 'PROMETIUM_COLLECTOR')):
        rc = next(f for n, f in lab.handle('SkylabActionRequest', {'subaction': sub, 'construction': key})
                  if n == 'SkylabUnifiedReceiptCommand')
        assert rc['construction'] == '' and not rc['errorId'], (sub, rc)
    # the price in Productivity is the price paid (the panel's service fee multiplier)
    import settings as SET
    SET._state['d']['service_price'] = 2.0
    try:
        p2 = lab.productivity('PROMETIUM_COLLECTOR')
        assert p2['type1Price']['value'] == 500 and p2['type2Price']['value'] == 100, p2
    finally:
        SET._state['d'].pop('service_price')
    # timer: a finished upgrade is reported
    got = []
    lab.send = got.extend
    lab.handle('SkylabActionRequest', {'subaction': 'upgrade', 'construction': 'TERBIUM_COLLECTOR'})
    lab.st['modules']['TERBIUM_COLLECTOR']['upgrade'] = time.time() - 1
    lab.next_tick = 0
    lab.tick(time.time())
    assert lab.level('TERBIUM_COLLECTOR') == 2 and any(n == 'SkylabUnifiedReceiptCommand' for n, f in got)
    enc(got)


# ------------------------------------------------------------------ loot boxes
def open_now(w, h):
    """Loot box opening (the opening time constant) without waiting: the ship is next to the box, the time has elapsed -> did the opening start."""
    w.hero = world.Mover(w.boxes[h]['x'], w.boxes[h]['y'])
    if not w.take_box(h):
        return False
    w.opening['end_time'] = 0
    w.booty_tick(time.time())
    return True


def booty():
    assert LOOT.spawns('1-1') == []                                         # E8: Perseus' Blessing (X-1..X-8) only during the event (calendar closed)
    day = lambda d: time.mktime((2026, 10, d, 12, 0, 0, 0, 0, -1))
    s12 = dict(LOOT.spawns('1-2', now=day(22)))                                  # Thursday Oct 22: Obsidian (bp-calendar rotation), no gold
    assert s12 == {'PIRATE_BOOTY': 3, 'BLACK_BOOTY_BOX': 1, 'ASTRAL_BOOTY_BOX': 1, 'ASTRAL_PRIME_BOOTY_BOX': 1}         # E7
    assert {'PIRATE_BOOTY_RED', 'PIRATE_BOOTY_BLUE'} <= set(dict(LOOT.spawns('1-2', now=day(17)))) - {'BLACK_BOOTY_BOX'}   # Saturday: R&B
    assert 'MASQUE_BOOTY_BOX' in dict(LOOT.spawns('1-2', now=day(19))) and 'BLACK_BOOTY_BOX' not in dict(LOOT.spawns('1-2', now=day(19)))
    assert 'PIRATE_BOOTY_GOLD' in dict(LOOT.spawns('2-5', now=day(23)))          # the 4th Friday of the month (the 3rd is Upgrade Hour)
    assert 'PIRATE_BOOTY_GOLD' not in dict(LOOT.spawns('2-5', now=day(16)))
    assert 'BLACK_BOOTY_BOX' not in dict(LOOT.spawns('1-2', now=day(17)))
    assert dict(LOOT.spawns('4-2'))['PIRATE_BOOTY'] == 3 and 'BLACK_BOOTY_BOX' not in dict(LOOT.spawns('4-2'))
    assert dict(LOOT.spawns('5-4')) == {'PIRATE_BOOTY_SILVER': 6} and set(dict(LOOT.spawns('BL-2'))) == {'UNSTABLE_BLACKLIGHT_CACHE',
                                                                                                      'BLACKLIGHT-CRYPT'}
    CAL.configure(['x', '--event=rb_booty'])                                   # R&B boxes today too (independent of the rotation)
    pr = new_profile('box')
    m = shop(pr)
    pr.d['position'].update(mapId=2, x=10000, y=6000)
    w = world.World(pr, send, lambda s: None, 2, game.TEMPLATE.station(2))
    w.grant = m.reward
    w.auto_buy = m.auto_buy
    w.start()
    try:
        kinds = [b['tip'] for b in w.boxes.values() if b.get('keyed')]
        expect = dict(LOOT.spawns('1-2'))
        assert sorted(kinds) == sorted(k for k, n in expect.items() for _ in range(n)), kinds
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'PIRATE_BOOTY')
        i = len(SENT)
        assert not w.take_box(h) and h in w.boxes
        assert '0|A|STM|msg_booty-key-green_auto_buy_not_active' in [f['message'] for f in since(i, 'LegacyModule')]
        assert not w.take_box(h, by_pet=True) and h in w.boxes                  # the P.E.T. does not collect keyed boxes
        # automatic purchase on: one key is bought at the shop price (1,500 U) and spent
        pr.d['settings'].setdefault('gameplaySettingsModule', {})['autoBuyGreenBootyKeys'] = True
        u0 = pr.d['pilot']['uridium']
        i = len(SENT)
        with w.lock:
            # opening (user report 2026-10-24: it opened instantly): a beam with a 3 s countdown, in the log "Collecting pirate booty.";
            # the box and key stay in place until the time is up, the second click "Collecting box already"
            w.hero = world.Mover(w.boxes[h]['x'], w.boxes[h]['y'])
            assert w.take_box(h) and h in w.boxes and w.opening['h'] == h and pr.resource('resource_booty-key') == 1
            assert not w.take_box(h)
            lines = [f['message'] for f in since(i, 'LegacyModule')]
            assert '0|LM|ST|SLA' in lines and '0|A|SLA|0|%d|3' % w.hid in lines and '0|LM|ST|BAH' in lines, lines
            assert 2.9 <= w.opening['end_time'] - time.time() <= 3.0
            w.hero = world.Mover(w.boxes[h]['x'] + 1000, w.boxes[h]['y'])            # moved away: cancelled, the box and key stay
            w.booty_tick(time.time())
            assert w.opening is None and h in w.boxes and pr.resource('resource_booty-key') == 1
            assert '0|A|SLC' in [f['message'] for f in since(i, 'LegacyModule')]
            assert open_now(w, h) and h not in w.boxes
        # Premium -5% on purchases with uridium (the client's "5% off all Uridium items!"; items.json shop discount premium ratio): 1,425 U
        assert pr.resource('resource_booty-key') == 0 and pr.d['pilot']['uridium'] <= u0 - 1500 * (1 - m.discount())
        lines = [f['message'] for f in since(i, 'LegacyModule')]
        assert '0|A|BK|0' in lines and pr.d['logbook'][0]['infoText'] in ('booty_key_green_used', 'received_item')
        assert any(p[1] == 'booty' and p[2] == 'PIRATE_BOOTY' for p in w.pending)
        # red key: the keyless text, then it opens
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'PIRATE_BOOTY_RED')
        i = len(SENT)
        assert not w.take_box(h) and '0|A|STM|msg_loot_failed_no_booty-key-red' in [f['message'] for f in since(i, 'LegacyModule')]
        pr.add_resource('resource_booty-key-red', 2)
        i = len(SENT)
        with w.lock:
            assert open_now(w, h)
        assert pr.resource('resource_booty-key-red') == 1 and '0|A|BKR|1' in [f['message'] for f in since(i, 'LegacyModule')]
        assert any(e['infoText'] == 'booty_key_red_used' for e in pr.d['logbook'][:3])
    finally:
        w.stop()
        CAL.configure(['x'])
    # Black Light Cache: if the design is already owned 10,000 U; unique rewards are not drawn while owned
    for loot, n, wgt in LOOT.BOXES['UNSTABLE_BLACKLIGHT_CACHE']['reward']:
        pr.add_resource(loot, 1)
    assert LOOT.pick(pr, 'UNSTABLE_BLACKLIGHT_CACHE') == ('currency_uridium', 10000)
    for _ in range(200):
        loot, n = LOOT.pick(pr, 'PIRATE_BOOTY')
        assert loot != 'ship_diminisher' or not LOOT.owned(pr, loot)
    have = {s['lootId'] for s in pr.d['ships'].values()}                  # an opened pirate box can give the Diminisher
    unowned = next(l for l in ('ship_diminisher', 'ship_spectrum', 'ship_sentinel', 'ship_venom') if l not in have)
    assert LOOT.owned(pr, next(iter(have))) and not LOOT.owned(pr, unowned)


# ------------------------------------------------------------------ shop
def shop_checks():
    pr = new_profile('shop')
    m = shop(pr)
    assert m.contents('package_event-deal-paladin', 1) == [('ship_paladin', 1)]  # the ship added in stage 6
    assert m.contents('resource_prismatic-socket', 2) == [('resource_prismatic-socket', 2)]
    assert m.contents('resource_booty-key', 5) == [('resource_booty-key', 5)]
    assert m.contents('booster_prc-b00', 1) == [('booster_prc-b00', 1)]
    assert m.contents('drone_designs_drone-champion-turkey', 1) == [('drone_designs_drone-champion-turkey', 1)]
    u0 = pr.d['pilot']['uridium']
    msgs = m.buy('package_event-deal-halloween-tech', 1)
    enc(msgs)
    assert TECH.count(pr, 'tech_battle-repair-bot2') == 5 and TECH.count(pr, 'tech_frost-field') == 10
    assert pr.d['pilot']['uridium'] < u0 and not any(l.startswith('tech_') for l in pr.d['items'].values())
    enc(m.buy('package_event-deal-dmg-npc-boosters', 1))
    assert 10 * 3600 - 5 <= BOOSTER.left(pr, 'booster_npc-b01') <= 10 * 3600
    enc(m.buy('package_event-deal-dse-key-b-m', 1))
    assert pr.resource('resource_echo-key-blue') == 5 and pr.resource('resource_collectable_luminaflux-alloy') == 3500
    # a design package without a ship: the designs wait in storage, given when the ship arrives
    enc(m.buy('package_deal-spectrumChroma', 1))
    assert pr.resource('ship_spectrum_design_spectrum-blaze') == 1
    enc(m.reward('ship_spectrum', 1))
    sid = next(k for k, s in pr.d['ships'].items() if s['lootId'] == 'ship_spectrum')
    assert 'ship_spectrum_design_spectrum-blaze' in pr.ship(sid)['designs'] and not pr.resource('ship_spectrum_design_spectrum-blaze')
    # money in the package: uridium to the account, not counted for the bank
    b0, u0 = BANK.value(pr), pr.d['pilot']['uridium']
    enc(m.reward('currency_uridium', 1000))
    assert pr.d['pilot']['uridium'] == u0 + 1000 and BANK.value(pr) == b0
    # a reward entering the resource storage: the total with InventoryItemUpdatedCommand (the Assembly material counters; live test H31)
    got = m.reward('resource_micro-transistors', 4)
    enc(got)
    inv = [f['item'] for n, f in got if n == 'InventoryItemUpdatedCommand']
    assert inv and inv[-1]['lootId'] == 'resource_micro-transistors' and inv[-1]['amount'] == pr.resource('resource_micro-transistors')
    # money and the counters of the materials in hand at login (Assembly; live test H33)
    cm = {f['item']['lootId']: f['item']['amount'] for n, f in m.count_msgs()}
    enc(m.count_msgs())
    assert cm['currency_uridium'] == pr.d['pilot']['uridium'] and cm['resource_micro-transistors'] == pr.resource('resource_micro-transistors')
    # ships: only those that are base ships in recipes, the owned count (active included); it was never sent, Plus recipes showed "none"
    owned = {s['lootId'] for s in pr.d['ships'].values()}
    assert {k for k in cm if k.startswith('ship_')} == owned & ASM.INGREDIENTS and cm['ship_spectrum'] == 1, cm
    # resources that do not appear in recipes too (the upgrade's ABR, the jump's Isochronate; live test H59)
    pr.add_resource('resource_collectable_isochronate', 7)
    cm = {f['item']['lootId']: f['item']['amount'] for n, f in m.count_msgs()}
    assert cm['resource_collectable_isochronate'] == 7
    # equipment instances too (the Upgrade tab fills with these; live test H38)
    eq = [f['item'] for n, f in m.count_msgs() if f['item']['lootId'].startswith('equipment_')]
    assert eq and all(int(x['itemId']) > 0 for x in eq) and {x['lootId'] for x in eq} <= set(pr.d['items'].values())
    # sale: the client's item value (credits; stage 6), LF-4 included though not in the shop
    lf3 = m.sale_value('equipment_weapon_laser_lf-3')
    cur, v = m.sale_value('equipment_weapon_laser_lf-4')
    assert (cur, v) == ('credits', 50000) and m.price('equipment_weapon_laser_lf-4') is None
    iid = pr.new_item('equipment_weapon_laser_lf-4')
    c0 = pr.d['pilot']['credits']
    enc(m.sell({'itemList': [{'itemId': iid, 'quantity': 1}]}))
    assert str(iid) not in pr.d['items'] and pr.d['pilot']['credits'] == c0 + v
    assert lf3 == ('credits', 25000)
    assert m.sale_value('ammunition_laser_ucb-100')[0] in ('credits', 'uridium')          # without a client value: the old rule
    # PRC-B00: Hybrid Alloy / Indoctrine Oil probability x1.2
    BOOSTER.add(pr, 'booster_prc-b00', 1)
    assert abs(BOOSTER.mods(pr)['special_chance'] - 0.2) < 1e-9
    import random
    random.seed(1)
    hits = sum(world.extra_count({'count': 1, 'probability': 0.5}, 1.2) for _ in range(4000))
    assert 2200 < hits < 2600, hits


# ------------------------------------------------------------------ session
def session():
    pr = new_profile('session')
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.add_resource('resource_booty-key', 4)
    pr.gain(uridium=2500, reason='collect_bonusbox')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    i = len(sock.msgs)
    s.on_packet('LoginRequest', 7, {}, None)
    assert sock.first(i, 'DispatchSlotInfoCommand') == {'currentMaxSlotCount': 2, 'availableSlotCount': 2}
    assert sock.first(i, 'UridiumBankInfoCommand')['currentValue'] == 2500
    assert '0|A|BK|4' in sock.legacy(i) and '0|A|BKR|0' in sock.legacy(i) and '0|A|BKP|0' in sock.legacy(i)
    assert len(sock.first(i, 'AssemblyRecipeContentModule')['recipes']) == 213 + len(ASM.event_recipes(pr))      # 211 of the recording (Saturn Transmitter open)
    # a full list at login, then two empty lists (the official server's order; d8501e4b) and three filters
    assert [len(c['recipes']) for c in sock.all(i, 'AssemblyRecipeContentModule')[1:]] == [0, 0]
    assert len(sock.all(i, 'AssemblyRecipeContentModule')) == 3
    assert [c['filterType'] for c in sock.all(i, 'AssemblyWindowSettingsModule')] == [2, 1, 0]
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    try:
        i = len(sock.msgs)
        req('SkylabActionRequest', subaction='', construction='', transportMode='')
        assert sock.first(i, 'SkylabMainViewCommand') and sock.first(i, 'SkylabUnifiedReceiptCommand')
        i = len(sock.msgs)
        req('SkylabViewModuleRequest', moduleName='SOLAR_MODULE')
        assert sock.first(i, 'SkylabViewModuleBackCommand')['upgrade']['credits'] == 16352
        i = len(sock.msgs)
        req('DispatchGetRetrieverListRequest', statusType=0)
        assert len(sock.first(i, 'DispatchGetRetrieverListCommand')['retrieverList']) == 21
        i = len(sock.msgs)
        req('AssemblyBuildRequest', recipeLootId='recipe_blueprint-tech-chainpulse-uridium', targetItemId=0, amount=1)
        assert sock.first(i, 'AssemblyRecipeStatusUpdateCommand')
        # bank: uridium earned in the game accumulates, the timer notifies the client; bought with credits
        pr.gain(uridium=500, reason='quest_won')
        s.bank_next = 0
        i = len(sock.msgs)
        s.tick(time.time())
        assert sock.first(i, 'UridiumBankInfoCommand')['currentValue'] == 3000
        u0 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        req('UridiumBankClaimRequest')
        assert pr.d['pilot']['uridium'] == u0 + 3000 and sock.first(i, 'UridiumBankInfoCommand')['currentValue'] == 0

        # the panel's auto-buy: only a full bank, only with enough credits, not while the setting is off
        def bank_tick():
            s.bank_next = 0
            j = len(sock.msgs)
            s.tick(time.time())
            return [m['currentValue'] for m in sock.all(j, 'UridiumBankInfoCommand')]
        full, cost = BANK.B['maximum'], BANK.B['maximum'] * 100      # the default price
        pilot, get = pr.d['pilot'], SET.get
        pilot['credits'] = cost
        pr.gain(uridium=full, reason='quest_won')
        u0 = pilot['uridium']
        assert bank_tick() == [full] and pilot['uridium'] == u0                 # off by default
        with mock.patch.object(SET, 'get', lambda k: True if k == 'auto_uridium_bank' else get(k)):
            pilot['credits'] = cost - 1
            assert bank_tick() == [] and pilot['uridium'] == u0                 # too few credits: waits
            pilot['credits'] = cost
            pr.d['bank'] = full - 1
            assert bank_tick() == [full - 1] and pilot['uridium'] == u0         # not full yet
            pr.d['bank'] = full
            assert bank_tick() == [0]
            assert pilot['uridium'] == u0 + full and pilot['credits'] == 0 and BANK.value(pr) == 0
        # the panel's price: the open window hears of a change at once; 0 is free, for the click and the auto-buy
        assert SET.DEFAULTS['uridium_bank_price'] == 100
        prices = {'uridium_bank_price': 7}
        with mock.patch.object(SET, 'get', lambda k: prices[k] if k in prices else get(k)):
            pr.d['bank'] = 2000
            assert bank_tick() == [2000] and sock.all(0, 'UridiumBankInfoCommand')[-1]['price'] == '14000 C'
            prices['uridium_bank_price'] = 0
            assert bank_tick() == [2000] and sock.all(0, 'UridiumBankInfoCommand')[-1]['price'] == '0 C'
            u0 = pilot['uridium']
            req('UridiumBankClaimRequest')
            assert pilot['uridium'] == u0 + 2000 and pilot['credits'] == 0 and BANK.value(pr) == 0
            prices['auto_uridium_bank'] = True
            pr.d['bank'] = full
            assert bank_tick() == [0] and pilot['uridium'] == u0 + 2000 + full and pilot['credits'] == 0
    finally:
        if s.world:
            s.world.stop()
    return len(sock.msgs)


def main():
    data_checks()
    assembly()
    dispatch_bank()
    skylab()
    booty()
    shop_checks()
    n = session()
    print('OK: data (recipes, collectors, Skylab tables, boxes, packages, encoding of the robot fields), Assembly (production, '
          'collection, skipping, a one-time recipe, the Silver key), Dispatch (sending, coupon, rewards, slot, gate dispatch), Uridium Bank, '
          'Skylab (the window in the recording, errors, production, upgrade, energy, refineries, Xeno, robots, transport, cancel), loot boxes '
          '(distribution, key, automatic purchase, HUD, log, Black Light Cache), shop (packages, key and material purchase, sale '
          'value, PRC-B00), session (login bundle, requests, bank notice) (%d + %d messages)' % (len(SENT), n))


if __name__ == '__main__':
    main()
