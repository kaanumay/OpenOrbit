"""Wiki scan ITEMS1 test (ship abilities, unstable modules, Premium, design bonuses; no client):
- unstable modules (URETIM-3, MODULLER-1..6): Restabilize values by series (rights/cost/recycling: the real record and the wiki), retention
  cost, whole-number percent attributes, 1-3 attributes and 1-3 ships, the series' large/small chance ranges, no EP in SPECIAL, an old profile's
  extra rights drop to the series maximum, module_msg fields;
- Plus ship rule (GEMILER-5, MODULLER-7): the base ship's stable module also fits the Plus version (29 ship-module pairs + DMG-RET01);
- Centurion Black Light design bonuses (MODULLER-22..71): 46 designs, the worn design is added to the ship's bonus;
- Premium (GEMILER-3, ILERLEME-1, EKIPMAN-21): +500 cargo (before multipliers), -5% on uridium items (adds up with Shop Discount);
- event designs (DRON_PET-16, ETKINLIKLER-30): the NPC laser bonus of the Apocalypse designs only while the event runs, per fitted piece
  (legendary 0.6%, rare 0.3%, standard 0.2%); the Goal Rush one is deliberately absent;
- ship abilities (session): Weaken Shields (damage to the shield +50%, its own shield -30% when it ends; Centurion ability3/10 the same definition),
  Revenge (damage taken 5%, raw damage is reflected), Sleight (teleports to the target, the target slows), A-Elite Repair Pod 270,000/15 s,
  the CPU cloak ends an active Ultimate Cloaking.
The real profile is not used.

Usage: python -I test_wiki_items_1.py
"""
import math, os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_wiki_items1_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
import ship_module as GM       # noqa: E402
import ship_ability as SA     # noqa: E402
import shop as SHP           # noqa: E402
import player_profile as PF           # noqa: E402
from player_profile import Profile     # noqa: E402

E = world.ITEMS
MOD = 'equipment_shipupgrade_'
STATION = (18500, 2000)        # the 2-1 station
OUT = (9000, 7000)             # outside the safe zone


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.d['ores'] = []
    pr.hint = lambda kind: []
    return pr


def shop(pr):
    return SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)


# ------------------------------------------------------------------ unstable modules
def unstable_constants():
    """URETIM-3 / MODULLER-1, 2: recycling per series, the re-roll cost and right; the retention cost is the same on every module."""
    R = lambda s: tuple(GM.restab(MOD + s)[k] for k in ('refund', 'charge', 'right'))
    assert R('dmg-xt10') == (30, 150, 2) and R('spc-xt10') == (30, 150, 2)                  # the real record (DMG-XT10)
    assert R('dmg-xsp01') == (20, 100, 4) and R('shd-xsp01') == (20, 100, 4)
    assert R('dmg-x1') == (2, 10, 10) and R('hp-xw01') == (2, 10, 10)
    for s in ('dmg-x2', 'hp-xv01', 'shd-zpve', 'spc-xof02', 'dmg-xh01', 'dmg-xa01', 'hp-xa01', 'shd-xa01', 'spc-xa01', 'spc-xu03',
              'dmg-x3', 'dmg-xv03'):
        assert R(s) == (4, 20, 8), s
    # official Turkish forum 159371/162335 tables: XHD01 2/10/10, on X2 HP 16/80/5 and Special 2/10/10
    assert R('dmg-xhd01') == (2, 10, 10) and R('hp-x2') == (16, 80, 5) and R('spc-x2') == (2, 10, 10)                                                       # XH01/XA01/XU03 in the record and X3/XV03 not in the table
    assert GM.RETAIN == {'resource_collectable_salvage-core': 200, 'resource_collectable_axion-beam-regulator': 38,
                         'resource_collectable_indoctrineoil': 6}
    print('unstable constants: ok')


def unstable_values():
    """MODULLER-3..6: roll() whole-number percent, 1-3 attributes, 1-3 ships, the main attribute in the series' range, no EP."""
    rng = random.Random(20261026)
    unstable_all = [l for l in GM.M if GM.unstable(l)]
    assert len(unstable_all) == 80
    secondary = set(GM.SECONDARY)
    counter = {1: 0, 2: 0, 3: 0}
    ship_count = {1: 0, 2: 0, 3: 0}
    saw_small = False
    for loot in unstable_all:
        info = GM.M[loot]
        unstable = info['unstable']
        for _ in range(40):
            r = GM.roll(loot, rng)
            vals = r['attribute']
            counter[len(vals)] += 1
            ship_count[len(r['ships'])] += 1
            assert 1 <= len(vals) <= 3 and 1 <= len(r['ships']) <= 3 and set(r['ships']) <= set(GM.all_ships()), r
            assert len({a for a, v in vals}) == len(vals) and 'experience' not in {a for a, v in vals}, r
            pcts = []
            for a, v in vals:
                assert abs(v * 100 - round(v * 100)) < 1e-9, (loot, a, v)               # the boostValues in the record are whole numbers
                pcts.append((a, int(round(v * 100))))
            # main attribute: from the module's family and in the large or small range of the series (of the attribute)
            def in_range(a, p):
                ar = unstable['interval']
                ar = ar.get('attribute', {}).get(a) or ar
                return any(lo <= p <= hi for lo, hi in ([ar['caps']] + ([ar['lowercase']] if ar.get('lowercase') else [])))
            assert any(a in GM.POOL[info['type']] and in_range(a, p) for a, p in pcts), (loot, pcts)
            for a, p in pcts:
                assert in_range(a, p) or (a in secondary and 1 <= p <= max(3, unstable['interval']['caps'][1])), (loot, a, p)  # secondary: 1..above the large range (0373b37d)
            if any(unstable['interval'].get('lowercase') and unstable['interval']['lowercase'][0] <= p for a, p in pcts if a in GM.POOL[info['type']]):
                saw_small = True
    assert min(counter.values()) > 0 and min(ship_count.values()) > 0 and saw_small, (counter, ship_count)
    # no EP in the SPECIAL pool (the client text: laser/rocket hit, evasion, speed, shield penetration)
    assert 'experience' not in GM.POOL['SPECIAL'] and 'dmg_npc' not in GM.POOL['SPECIAL']
    print('unstable values: ok (%d modules x 40; attribute counts %s, ship counts %s)' % (len(unstable_all), counter, ship_count))


def unstable_range_data():
    """MODULLER-6: the wiki's numbers (large/small chance) are in ship_modules.json."""
    A = lambda s: GM.M[MOD + s]['unstable']['interval']
    assert A('dmg-x3')['caps'] == [3, 27] and A('shd-x3')['caps'] == [1, 30] and A('hp-x3')['caps'] == [1, 10] and A('hp-x3')['lowercase'] == [20, 36]
    assert A('spc-x3')['caps'] == [1, 20] and A('spc-x3')['attribute']['shield_penetration']['caps'] == [1, 25]
    assert A('dmg-xu01')['caps'] == [5, 10] and A('dmg-xu01')['lowercase'] == [16, 24] and A('hp-xu01')['lowercase'] == [25, 32]
    assert A('dmg-xsp01')['caps'] == [9, 18] and A('dmg-xsp01')['lowercase'] == [19, 22]
    assert A('dmg-xv01')['caps'] == [4, 8] and A('dmg-xv01')['lowercase'] == [15, 23]
    assert A('dmg-xt10')['caps'][0] == 10 and A('dmg-xa01')['caps'][0] == 4 and A('hp-xa01')['caps'][0] == 5   # "at least N%"
    print('unstable ranges: ok')


def unstable_record():
    """An old profile's extra rights drop to the series maximum; module_msg carries the real record's fields."""
    pr = new_profile('unstable')
    k = pr.new_item(MOD + 'dmg-xt10')
    rec = GM.state(pr, k)
    assert rec['right'] == 2
    rec['right'] = 5                                                         # the old fixed 5 rights
    assert GM.state(pr, k)['right'] == 2
    m = GM.module_msg(pr, k)
    assert (m['recycleReturns'], m['rerollsMax'], m['rerollCost'], m['rerollsLeft']) == (30, 2, 150, 2), m
    assert {(c['lootId'], c['amount']) for c in m['retainCost']} == set(GM.RETAIN.items())
    assert all(a['boostValue'] == int(a['boostValue']) for a in m['attributes'])
    # Restabilize cost by series
    mo = GM.Modules(pr)
    pr.add_resource(GM.SHARD, 149)
    msgs = mo.handle('UnstableModuleRerollRequest', {'itemId': k})
    assert '0|A|STM|msg_reroll_error_shards' in [f['message'] for n, f in msgs if n == 'LegacyModule'] and pr.resource(GM.SHARD) == 149
    pr.add_resource(GM.SHARD, 1)
    msgs = mo.handle('UnstableModuleRerollRequest', {'itemId': k})
    assert pr.resource(GM.SHARD) == 0 and GM.state(pr, k)['right'] == 1
    k2 = pr.new_item(MOD + 'dmg-x1')
    msgs = mo.handle('UnstableModuleRecycleRequest', {'itemId': k2})
    assert pr.resource(GM.SHARD) == 2                                      # X1: 2 shards on recycling
    print('unstable record: ok')


# ------------------------------------------------------------------ Plus ship rule
def plus_ships():
    """GEMILER-5 / MODULLER-7: the base ship's stable module also fits the Plus version (29 ship-module pairs + DMG-RET01)."""
    pairs = {
        'ship_hammerclaw-plus': 'hp-ham01 shd-bach01', 'ship_hecate-plus': 'spc-spd01', 'ship_pusat-plus': 'dmg-vp01 hp-vp01 spc-vp01',
        'ship_solace-plus': 'dmg-npc01 hp-sol01 shd-sl01 spc-sl01 spc-spd01', 'ship_solaris-plus': 'dmg-sdz01 spc-roc01',
        'ship_spearhead-plus': 'dmg-sh01 hp-s01 shd-sh01 shd-sh02 shd-sk01', 'ship_spectrum-plus': 'dmg-st01 shd-sk01 spc-roc01 spc-spe01',
        'ship_tartarus-plus': 'dmg-st01 dmg-t01 dmg-t02 hp-t01 shd-t01 spc-roc01 spc-tar01', 'ship_retiarus-plus': 'dmg-ret01'}
    pr = new_profile('plus')
    n = 0
    for ship, mods in pairs.items():
        for s in mods.split():
            loot = MOD + s
            n += 1
            assert ship in GM.M[loot]['ships'], (ship, loot)
            iid = pr.new_item(loot)
            assert GM.equip_allowed(pr, iid, ship) and GM.mods(pr, ship, [iid]), (ship, loot)
    assert n == 30
    # rule: if the stable module's list has the base ship, the Plus is there too; unstable modules stay with the ships they were drawn for
    for loot, info in GM.M.items():
        if GM.unstable(loot):
            continue
        for s in info['ships']:
            if s + '-plus' in E['ships']:
                assert s + '-plus' in info['ships'], (loot, s)
    # wiki mistakes are not applied: SHD-CHT01 does not fit the Citadel, SPC-XP01 does not fit the Goliath Plus (the client list is valid)
    assert 'ship_citadel' not in GM.M[MOD + 'shd-cht01']['ships'] and 'ship_goliath-plus' not in GM.M[MOD + 'spc-xp01']['ships']
    print('Plus ship modules: ok (%d pairs)' % n)


# ------------------------------------------------------------------ Centurion Black Light designs
def centurion_designs():
    """MODULLER-22..71: the bonus of 46 designs; the worn design is added to the ship's bonus."""
    T = E['designs']
    pre = 'ship_centurion_design_centurion-'
    c = lambda k: T[pre + k]['bonus']
    assert c('damage3') == {'laser': 0.08, 'rocket': 0.08} and c('damage7') == {'laser': 0.12, 'rocket': 0.12, 'hp': -0.15, 'shield': -0.1}
    assert c('hp1') == {'laser': -0.05, 'rocket': -0.05, 'hp': 0.15} and c('hp10') == {'hp': 0.35, 'shield': -0.1}
    assert c('shield10') == {'laser': -0.05, 'rocket': -0.05, 'shield': 0.2} and c('shield4') == {'shield': 0.12, 'evasion': -0.05}
    assert c('speed7') == {'hp': -0.15, 'shield': -0.1} and c('speed3') == {'laser': -0.05, 'rocket': -0.05}
    assert c('ability3') == {'shield': -0.1} and c('ability10') == {'evasion': -0.25} and c('ability9')['evasion'] == -0.15
    assert sum(1 for k, v in T.items() if k.startswith(pre) and 'bonus' in v) == 47                  # + Tyrannos
    assert all('bonus' not in T.get(pre + k, {}) for k in ('ability5', 'ability7', 'speed5', 'speed6'))   # no wiki row / contradictory
    pr = new_profile('centurion')
    sid = str(pr.add_ship('ship_centurion'))
    pr.d['active_ship'] = sid
    base, m = dict(pr.ship_mods()), shop(pr)
    hp0 = m.stats()['hp_max']
    pr.ship(sid)['design'] = pre + 'damage1'                                          # UC-DMG-SHD: laser and rocket +8%, shield -10%
    now = pr.ship_mods()
    assert round(now['laser'] - base.get('laser', 0), 9) == 0.08 and round(now['rocket'] - base.get('rocket', 0), 9) == 0.08
    assert round(now['shield'] - base.get('shield', 0), 9) == -0.1
    pr.ship(sid)['design'] = pre + 'hp1'                                              # UC-HP-DMG: health +15%
    assert 1.14 < m.stats()['hp_max'] / hp0 < 1.16                                     # the bonus really applies to the ship
    pr.ship(sid)['design'] = pre + 'tyrannos'
    assert round(pr.ship_mods()['laser'] - base.get('laser', 0), 9) == 0.1              # Tyrannos did not break
    print('Centurion designs: ok')


# ------------------------------------------------------------------ Premium
def premium():
    """GEMILER-3 / ILERLEME-1 / EKIPMAN-21: +500 cargo and -5% on uridium items."""
    pr = new_profile('premium')
    sid = str(pr.add_ship('ship_goliath'))
    pr.d['active_ship'] = sid
    m = shop(pr)
    base = E['ships']['ship_goliath']['cargo']
    assert pr.premium is True
    m.apply_stats()
    assert pr.d['ship']['cargoSpaceMax'] == base + SHP.PREMIUM_CARGO == 2000
    pr.premium = False
    m.apply_stats()
    assert pr.d['ship']['cargoSpaceMax'] == base                                       # not added if not Premium
    pr.premium = True
    # multipliers (Logistics, cargo CPU) multiply the 500 too: the wiki (base + Premium 500) x2
    pr.d['skills'] = {'points': 0, 'level': {'4': 2}}
    try:
        m.apply_stats()
        assert pr.d['ship']['cargoSpaceMax'] == int((base + 500) * (1 + pr.mods().get('cargo_space', 0))), pr.d['ship']['cargoSpaceMax']
    finally:
        pr.d.pop('skills', None)
    # Leonov: the +500 on their own maps stays separately
    lid = str(pr.add_ship('ship_leonov'))
    pr.d['active_ship'] = lid
    m.apply_stats()
    assert pr.d['ship']['cargoSpaceMax'] >= E['ships']['ship_leonov']['cargo'] + 500
    # uridium discount (on a profile that does not own the Goliath)
    pr = new_profile('premium_discount')
    m = shop(pr)
    assert m.discount() == 0.05 and m.buy_price('ship_goliath') == ('uridium', 47500.0)
    row = next(it for it in m.shop_list('ship')[1]['itemList'] if it['lootId'] == 'ship_goliath')
    assert row['price'] == [47500.0] and row['cost'] == '47,500 U.'
    u0 = pr.d['pilot']['uridium']
    pr.premium = False
    assert m.discount() == 0 and m.buy_price('ship_goliath') == ('uridium', 50000.0)
    pr.premium = True
    pr.d['shop_discount'] = time.time() + 60
    assert m.discount() == 0.30 and m.buy_price('ship_goliath') == ('uridium', 35000.0)      # 25% + Premium 5% (forum 133611)         # adds up with Shop Discount
    pr.d['shop_discount'] = 0
    m.buy('ship_goliath', 1, 'ship', 'ship')
    assert pr.d['pilot']['uridium'] == u0 - 47500                                     # the real purchase price is discounted too
    assert [x[1]['activePremiumDiscount'] for x in m.login_msgs() if x[0] == 'UserInventoryModule'] == [5]
    print('Premium: ok (cargo +500, uridium -5%)')


# ------------------------------------------------------------------ event designs
def event_designs():
    """DRON_PET-16 / ETKINLIKLER-30: the Apocalypse designs give a temporary NPC laser damage per fitted piece while the event runs; the Goal Rush one
    (Champion, Eostra) is deliberately absent (events.json goal_rush._kaynak)."""
    D = E['drone_designs']
    pre = 'drone_designs_'
    ads = [k for k, v in D.items() if 'per_event' in v]
    assert len(ads) == 16 and all(D[k]['slot'] == 'visual' and D[k]['per_event']['event'] == 'apocalypse_booty' for k in ads)
    assert [D[pre + k]['per_event']['npc_laser'] for k in ('drone-diminisher-legend', 'enigma-legend', 'phantom-legend')] == [0.006] * 3
    assert [D[pre + k]['per_event']['npc_laser'] for k in ('phantom-argon', 'drone-diminisher-lava', 'drone-diminisher-carbonite',
                                                                 'drone-enigma-carbonite', 'drone-g-champion-dusklight')] == [0.003] * 5
    assert [D[pre + k]['per_event']['npc_laser'] for k in ('drone-pusat-blaze', 'drone-spectrum-blaze', 'drone-berserker-borealis',
                                                                 'phantom-ocean', 'drone-pusat-sandstorm', 'phantom-poison',
                                                                 'drone-spectrum-poison', 'drone-a-elite-sandstorm')] == [0.002] * 8
    for k in ('drone-champion-turkey', 'drone-eostra', 'drone-champion-eostrana', 'champion', 'drone-g-champion-silver', 'havoc', 'hercules'):
        assert 'per_event' not in D[pre + k], k                                   # no Goal Rush bonus; Havoc/Hercules with their own bonuses
    pr = new_profile('event')
    sid = str(pr.add_ship('ship_goliath'))
    pr.d['active_ship'] = sid
    pr.d['drones'] = [{'uid': i} for i in range(1, 11)]
    bonus = lambda: round(pr.design_mods().get('npc_laser', 0), 6)

    def equip(loots):
        for x, loot in zip(pr.d['drones'], loots):
            pr.set_drone_design(x, 'visual', pr.new_item(loot) if loot else None)

    PF._EVENT_OPEN.clear()
    PF._EVENT_OPEN['apocalypse_booty'] = (time.time(), False)
    equip([pre + 'drone-diminisher-legend'] * 10)
    assert bonus() == 0 and pr.mods().get('npc_laser', 0) == 0                          # outside the event only the look
    PF._EVENT_OPEN['apocalypse_booty'] = (time.time(), True)
    assert bonus() == 0.06                                                              # 10 legendary: 6.0%
    assert abs(pr.mods()['npc_laser'] - 0.06) < 1e-9                                    # enters the profile bonus (world.py laser damage)
    equip([pre + 'drone-diminisher-carbonite'] * 10)
    assert bonus() == 0.03                                                              # 10 rare: 3.0%
    equip([pre + 'drone-pusat-blaze'] * 10)
    assert bonus() == 0.02                                                              # 10 standard: 2.0%
    equip([pre + 'drone-diminisher-legend', pre + 'drone-diminisher-carbonite', pre + 'drone-pusat-blaze'] + [None] * 7)
    assert bonus() == 0.011                                                             # 0.6 + 0.3 + 0.2
    PF._EVENT_OPEN['goal_rush'] = (time.time(), True)
    equip([pre + 'drone-champion-turkey'] * 5 + [pre + 'drone-eostra'] * 5)
    assert bonus() == 0                                                                 # even if Goal Rush is on, Champion/Eostra have no bonus
    # from the calendar: the query is off while the event is off, on when it opens (when the cache refreshes)
    PF._EVENT_OPEN.clear()
    assert PF.event_on('goal_rush') is False                                            # --event=none
    CAL.configure(['x', '--event=all'])
    try:
        PF._EVENT_OPEN.clear()
        assert PF.event_on('goal_rush') is True
    finally:
        CAL.configure(['x', '--event=none'])
        PF._EVENT_OPEN.clear()
    print('event designs: ok (Apocalypse; Goal Rush without a bonus)')


# ------------------------------------------------------------------ ship abilities (session)
class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def abilities():
    """GEMILER-1, 2, 4, 6, 12: Weaken Shields (Centurion designs included), Revenge, Repair Pod, Sleight, CPU cloak."""
    # data: Centurion ability3/ability10 use the same ability definition
    ab = SA.ABILITIES['ability_diminisher']
    assert ab['effect'] == {'target_shield_damage': 1.5, 'shield_loss': 0.3} and ab['targeted'] is True
    for d in ('ability3', 'ability10'):
        r = SA.SHIPS['ship_centurion_design_centurion-' + d]
        assert r['skills'][0] == 'ability_diminisher' and r['special']['ability_diminisher'] == {'duration_sec': 3.0, 'cooldown_sec': 240.0}
    rv = SA.ABILITIES['ability_berserker_rvg']['effect']
    assert rv['mirror'] == 1.0 and rv['mods'] == {'speed': -0.05, 'damage_taken': -0.95}
    sl = SA.ABILITIES['ability_keres_sle']
    assert sl['targeted'] is True and sl['effect'] == {'teleport_to_target': True, 'target_slow': 0.6}
    assert SA.ABILITIES['ability_hammerclaw-plus_reallocate']['effect'] == {}                  # GEMILER-7: no group, stays without effect
    A = SA.SHIPS['ship_a-elite']['special']
    assert A['ability_aegis_repair-pod'] == {'duration_sec': 15.0, 'cooldown_sec': 120.0, 'effect': {'hp_repair': 270000}}
    assert 'effect' not in A['ability_aegis_hp-repair'] and 'effect' not in A['ability_aegis_shield-repair']
    assert SA.ABILITIES['ability_aegis_repair-pod']['effect']['hp_repair'] == 180000            # Aegis itself does not change

    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'yetenek.json'))
    pr.d['position'].update(mapId=5, x=STATION[0], y=STATION[1])
    pr.d['pilot'].update(credits=10 ** 7, uridium=10 ** 6)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    w = s.world
    use = lambda item: req('MenuActionRequest', menuItemId=item, actionType=1)
    g = pr.d['ship']

    def ship(loot):
        with w.lock:
            w.hero = world.Mover(*STATION)
            w.last_combat = 0
        sid = pr.add_ship(loot)
        req('HangarShipActivateShipRequest', shipId=int(sid))
        assert pr.ship()['lootId'] == loot
        req('ReadyRequest', readyTypeStr='', readyType=1)
        with w.lock:
            w.hero = world.Mover(*OUT)
            pr.set_hull(hp=g['hitMax'], shield=g.get('shieldMax', 0))

    def npc(key, d=300):
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            n = w.spawn_npc_at(key, hx + d, hy)
            w.target = n.id
            return n

    def kill(n):
        with w.lock:
            w.kill(n)

    try:
        # ---------------------------------------------- Revenge: damage taken 5%, the reflected amount is raw damage
        ship('ship_berserker')
        n = npc('72')
        use('ability_berserker_rvg')
        assert SA.is_active(pr, 'ability_berserker_rvg')
        assert abs(pr.mods()['damage_taken'] + 0.95) < 1e-9
        hero0, npc0 = g['shield'] + g['hitPoints'], n.shield + n.hp
        with w.lock:
            w.hurt_hero(1000, killer=n)
        assert hero0 - (g['shield'] + g['hitPoints']) == 50, hero0 - (g['shield'] + g['hitPoints'])      # 5% of the damage
        assert npc0 - (n.shield + n.hp) == 1000                                                          # all of the raw damage returns
        kill(n)
        print('Revenge: ok')

        # ---------------------------------------------- Sleight: teleport to the target, the target slows 60% (no range limit)
        ship('ship_keres')
        n = npc('72', d=2500)
        hx0, hy0 = w.hero_pos(time.time())
        tx, ty = n.mover.pos(time.time())
        assert math_dist((hx0, hy0), (tx, ty)) > 2000
        use('ability_keres_sle')
        assert SA.is_active(pr, 'ability_keres_sle')
        hx, hy = w.hero_pos(time.time())
        nx, ny = n.mover.pos(time.time())
        assert math_dist((hx, hy), (nx, ny)) < 30, ((hx, hy), (nx, ny))
        assert abs(n.effect.slow(time.time()) - 0.6) < 1e-9
        kill(n)
        print('Sleight: ok')

        # ---------------------------------------------- Weaken Shields: damage to the shield +50%, its own shield -30% when it ends
        ship('ship_diminisher')
        n = npc('72')
        sh0, hp0 = n.shield, n.hp
        use('ability_diminisher')
        assert n.shield == sh0                                                          # at the start the target's shield is not wiped
        assert abs(n.effect.shield_damage(time.time()) - 1.5) < 1e-9
        w.hit_npc(n.id, 1000, 1)
        assert sh0 - n.shield == 1050 and hp0 - n.hp == 300                              # normally 700/300
        # while the shield runs out: less passes to the hull, only as much as the remaining shield covers
        with w.lock:
            n.shield = 300
            hp1 = n.hp
        w.hit_npc(n.id, 1000, 1)
        assert n.shield == 0 and hp1 - n.hp == 1000 - 200                                # 300 shield = 200 normal damage
        # mine (split): the shield share melts 1.5 times
        with w.lock:
            n.shield = 2000
            hp1 = n.hp
        w.hit_npc(n.id, 0, 3, split=(400, 100))
        assert 2000 - n.shield == 600 and hp1 - n.hp == 100
        kill(n)
        print('Weaken Shields: ok')

        # ---------------------------------------------- A-Elite: Repair Pod 15 s, 18,000 per second (Aegis rate)
        ship('ship_a-elite')
        assert SA.duration(pr, 'ability_aegis_repair-pod') == 15 and SA.effect_def(pr, 'ability_aegis_repair-pod')['hp_repair'] == 270000
        assert SA.effect_def(pr, 'ability_aegis_hp-repair')['hp_repair'] == 140000 and SA.duration(pr, 'ability_aegis_hp-repair') == 6
        assert SA.effect_def(pr, 'ability_aegis_shield-repair')['shield_repair'] == 75000 and SA.duration(pr, 'ability_aegis_shield-repair') == 4
        print('A-Elite: ok')

        # ---------------------------------------------- the CPU cloak ends an active Ultimate Cloaking
        ship('ship_spearhead')
        use('ability_spearhead_ultimate-cloak')
        assert w.abilities.cloaked() and SA.is_active(pr, 'ability_spearhead_ultimate-cloak')
        pr.d['equipment'].setdefault('extra', []).append('equipment_extra_cpu_cl04k-m')
        req('MenuActionRequest', menuItemId='equipment_extra_cpu_cl04k', actionType=0)
        assert w.items.cloaked() and not w.abilities.cloaked() and not SA.is_active(pr, 'ability_spearhead_ultimate-cloak')
        print('CPU cloak / Ultimate Cloaking: ok')
    finally:
        pass


def math_dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def main():
    unstable_constants()
    unstable_values()
    unstable_range_data()
    unstable_record()
    plus_ships()
    centurion_designs()
    premium()
    event_designs()
    abilities()
    print('OK: unstable modules (constants, values, ranges, record), Plus ship modules, Centurion designs, Premium, event designs, '
          'ship abilities (Weaken Shields, Revenge, Sleight, A-Elite, CPU cloak)')


if __name__ == '__main__':
    main()
