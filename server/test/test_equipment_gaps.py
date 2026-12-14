"""Ineffective and missing equipment test (E4, 2026-10-22 gap scan; no client):
- lasers and Plus launchers: SL-02/03, SLL-03, Caucasus, AA-1/AAP-1, UGS-HP01; Hydra/Neptune/Triskelion/Ouroboros (capacity, rocket
  damage, ship bonus);
- ship designs: the values of the worn design (Tyrannos speed/slots/bonus, Holo health, Solaris Plus Ullrin per module), the ability row
  (Holo cooldown, Hammerclaw Plus Repair Pod), surplus lasers go to the inventory when the design changes;
- ammunition: IDB-125's rising multiplier (x1 ... x6, resets after 3 s), Cosmic Class;
- P.E.T. gears: G-HPL1 (hull damage to the P.E.T., duration, cooldown), G-BC1/G-BH1 (bonus within beacon range), G-RT1/G-MM1 cannot be used;
- CPUs: Chaos Alien CPU (map rule, the spawned alien, the single CPU alien, cooldown), the Ghostifier look; the Saturn Transmitter recipe
  is hidden, the Serum/Radar CPU is not sold;
- boosters (KAPPA-B01, AS-B01 ...), shop: ships/modules/items without a source in the extras shop, tabs capped at 255, SL-01 sale
  value, Shop Discount, DSE Travel Permit.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_equipment_gaps.py
"""
import json, os, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_equipment_e4_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import assembly as ASM        # noqa: E402
import booster as BOOSTER     # noqa: E402
import world as world_module                  # noqa: E402
import ship_ability as SA     # noqa: E402
import lasers as LASERS         # noqa: E402
import shop as SHP           # noqa: E402
import pet as PETM            # noqa: E402
import combat_items as CIT       # noqa: E402
import technology as TECH       # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
E = world_module.ITEMS
LS = E['lasers']


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def texts(i):
    return [f['message'] for f in since(i, 'LegacyModule')]


def new_profile(name, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.d['position'].update(mapId=map_id, x=10000, y=6000)
    return pr


def shop(pr):
    return SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)


def world(pr, map_id):
    w = world_module.World(pr, send, lambda s: None, map_id, None)
    w.stats_msgs = lambda: []
    w.npcs.clear()
    hx, hy = next((x, y) for x in range(6000, 15000, 500) for y in range(4000, 9000, 500) if not w.in_peace(x, y))
    w.hero = world_module.Mover(hx, hy)
    return w


# ------------------------------------------------------------------ lasers and launchers
def lasers():
    sl = 'equipment_weapon_laser_sl-0'
    assert LS[sl + '2'] == {'damage': 142, 'extra_damage_5sec': 75, 'range': -0.25} and LS[sl + '3']['extra_damage_5sec'] == 150
    assert LASERS.overdrive([sl + '2', sl + '3']) == 225 and LASERS.range_factor([sl + '3']) == 0.75
    assert LS['equipment_weapon_laser_sll-03'] == {'damage': 185, 'pvp_damage': 140}
    assert LS['equipment_weapon_laser_caucasus']['damage'] == 200
    mim = types.SimpleNamespace(d={'name': '-=[ Raging Mimesis ]=-'})
    assert abs(LASERS.hit('equipment_weapon_laser_aa-1', mim) - 305) < 0.1 and LASERS.hit('equipment_weapon_laser_aa-1') == 180
    assert LS['equipment_weapon_laser_aap-1']['pet_only']
    assert E['shield_generators']['equipment_generator_shield_ugs-hp01']['shield'] == 30000
    # P.E.T.'in AAP-1'i Mimesis'e x2,33 (525)
    pr = new_profile('pet_lazer')
    pr.d['pet'] = PETM.new_pet(pr)
    pet = PETM.Pet(pr, lambda s: None)
    pet.config()['lasers'].append(pr.new_item('equipment_weapon_laser_aap-1'))
    assert abs(pet.laser_damage(mim) - 525) < 0.1 and pet.laser_damage() == 225
    # Plus launchers: capacity, rocket damage, ship bonus
    pr = new_profile('launcher')
    L = CIT.LAUNCHERS
    assert L['equipment_weapon_rocketlauncher_ouroboros']['capacity'] == 6 and L['equipment_weapon_rocketlauncher_triskelion']['capacity'] == 3
    base = pr.ship_mods()
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_neptune']
    assert CIT.launcher_upgrade(pr) == 1.0 and CIT.capacity(pr) == 5      # rocket_bonus is information (the sum at level 20; forum 161353, SILAH-13)
    assert abs(pr.ship_mods().get('laser', 0) - base.get('laser', 0) - 0.05) < 1e-9
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hydra']
    m = pr.ship_mods()
    assert abs(m['hp'] - base.get('hp', 0) - 0.3) < 1e-9 and abs(m['shield'] - base.get('shield', 0) - 0.25) < 1e-9
    assert CIT.launcher_upgrade(pr) == 1.0
    print('lasers: SL-02/03, SLL-03, Caucasus, AA-1/AAP-1, UGS-HP01; Plus launchers (capacity, rocket damage, bonus)')


# ------------------------------------------------------------------ ship designs
def designs():
    T = E['designs']
    # E5: the base ship's passive (Cyborg +10% ..., Solaris Plus per module) is in ships; in the design the Tyrannos-specific bonus and
    # Black Light's 46 design bonuses for Centurion (ESYA1: ability/damage/hp/shield/speed 1-10; tools/design_values.py CENTURION)
    assert len(T) >= 37 and sum('bonus' in r or 'per_module' in r for r in T.values()) == 54     # + 7 Neon designs (until 31 Dec 2026)
    pr = new_profile('design')
    m = shop(pr)
    sid = str(pr.add_ship('ship_centurion'))
    pr.d['active_ship'] = sid
    cfg = pr.config()
    cfg['laser'] = [pr.new_item('equipment_weapon_laser_lf-3') for _ in range(16)]
    pr.sync_equipment()
    tyr = 'ship_centurion_design_centurion-tyrannos'
    m.reward(tyr, 1)
    msgs, reload = m.change_model({'shipId': sid, 'lootId': tyr})
    send(msgs)
    assert msgs[0][1]['resultId'] == 1 and reload
    assert pr.ship_row()['base_speed'] == 315 and m.capacity('laser') == 15 and len(pr.config()['laser']) == 15
    assert pr.ship_mods()['hit'] == 0.1 and abs(pr.ship_mods()['laser'] - 0.1) < 1e-9
    # Holo design: health 350,000, ability cooldown 300 s (base 150)
    s = pr.ship()
    s['lootId'], s['design'] = 'ship_holo', 'ship_holo_design_holo-epion'
    assert pr.ship_row()['hp'] == 350000 and SA.special(pr, 'ability_holo_self-reversal')['cooldown_sec'] == 300
    s['design'] = None
    assert SA.special(pr, 'ability_holo_self-reversal')['cooldown_sec'] == 150
    # Hammerclaw Plus design: Repair Pod 10 s (base 8), Argon +25% health
    s['lootId'], s['design'] = 'ship_hammerclaw-plus', 'ship_hammerclaw-plus_design_hammerclaw-plus-argon'
    assert SA.special(pr, 'ability_aegis_repair-pod')['duration_sec'] == 10 and pr.ship_mods()['hp'] >= 0.25
    # Solaris Plus Ullrin: +3% per fitted module (at most 4)
    s['lootId'], s['design'] = 'ship_solaris-plus', 'ship_solaris-plus_design_solaris-plus-ullrin'
    pr.config()['upgrades'] = []
    d0 = pr.ship_mods().get('laser', 0)
    pr.config()['upgrades'] = [1, 2, 3, 4, 5]
    assert abs(pr.ship_mods().get('laser', 0) - d0 - 0.12) < 1e-9
    print('ship designs: values, bonuses, ability row, slots when the design changes')


# ------------------------------------------------------------------ cephaneler
def ammo_types():
    C = E['laser_ammo']
    assert C['ammunition_laser_spacecup_group-c'] == {'multiplier': 6.5, 'pvp_multiplier': 4}
    assert all(C['ammunition_laser_spacecup_group-' + g]['pvp_multiplier'] == 4 for g in 'abcdefgh')
    pr = new_profile('ammunition', 17)
    pr.d['equipment'] = {'laser': ['equipment_weapon_laser_lf-3']}
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    old = E['damage_random']
    E['damage_random'] = [1.0, 1.0]
    try:
        t = time.time()
        one = w.laser_damage('ammunition_laser_lcb-10', None, t)[0]
        idb = 'ammunition_laser_idb-125'
        got = [w.laser_damage(idb, None, t + k * 0.5)[0] / one for k in range(6)]
        assert [round(x, 2) for x in got] == [1.0, 2.25, 3.5, 4.75, 6.0, 6.0], got
        assert w.laser_damage(idb, None, t + 2.5 + 3.5)[0] / one == 1.0          # 3 s without firing: x1
        assert abs(w.laser_damage('ammunition_laser_spacecup_group-c', None, t + 9)[0] - one * 6.5) <= 6.5     # rounding to an integer
    finally:
        E['damage_random'] = old
    print('ammunition: IDB-125 x1 -> x6, x1 after 3 s; Cosmic Class C x6.5')


# ------------------------------------------------------------------ P.E.T. gears
def pet_gears():
    G = PETM.GEARS
    assert G['equipment_petgear_g-rt1']['type'] == PETM.RETARGETING and 'none' in G['equipment_petgear_g-rt1']
    assert 'none' not in G['equipment_petgear_g-mm1'] and PETM.MEGA_MINE == 17 and PETM.MEGA_MINE in PETM.WORKING
    pr = new_profile('pet', 17)
    pr.d['pet'] = PETM.new_pet(pr)
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    pet = PETM.Pet(pr, lambda s: None)
    for l in ('equipment_petgear_g-hpl1', 'equipment_petgear_g-bc1', 'equipment_petgear_g-bh1', 'equipment_petgear_g-rt1'):
        pet.config()['gears'].append(pr.new_item(l))
    usable = {t: ok for t, lv, ok in pet.gear_list()}
    assert usable[PETM.HP_LINK] and usable[PETM.COMBAT_BEACON] and usable[PETM.HP_BEACON] and not usable[PETM.RETARGETING]
    hx, hy = w.hero_pos()
    pet.w, pet.active, pet.mover = w, True, world_module.Mover(hx, hy)
    w.pet = pet
    pet.d['hp'] = pet.hp_max()
    # G-HPL1: 20 s of hull damage goes to the P.E.T.
    i = len(SENT)
    pet.select(PETM.HP_LINK)
    vm = since(i, 'VisualModifierCommand')
    assert pet.link_end and pet.d['gear'] == PETM.HP_LINK and vm and vm[0]['modifier'] == 86 and vm[0]['activated']
    g = pr.d['ship']
    g.update(hitPoints=100000, hitMax=100000, shield=0, nanoHull=0)
    c0 = pet.d['hp']
    w.hurt_hero(5000)
    assert g['hitPoints'] == 100000 and pet.d['hp'] == c0 - 5000
    pet.d['hp'] = 1000
    w.hurt_hero(5000)                                        # the P.E.T.'s health is not enough: the rest goes to the ship, the P.E.T. is destroyed
    assert g['hitPoints'] == 96000 and pet.d['destroyed'] and not pet.active and not pet.link_end
    assert PETM.HP_LINK in pet.ready                         # the cooldown started
    # again: not selectable during the cooldown, "ready" when it ends
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active, pet.mover = True, world_module.Mover(hx, hy)
    pet.select(PETM.HP_LINK)
    assert not pet.link_end
    pet.ready[PETM.HP_LINK] = 0
    i = len(SENT)
    pet.each_second(time.time())
    assert '0|A|STM|msg_pet_hp-link-gear_cooldown_ready' in texts(i) and PETM.HP_LINK not in pet.ready
    pet.select(PETM.HP_LINK)
    pet.each_second(pet.link_end + 1)                        # the time is up: it returns to protection
    assert not pet.link_end and pet.d['gear'] == PETM.GUARD
    # G-BC1: within beacon range damage +3.5% (official forum, DRON_PET-22); gear selection does not change
    off = pr.mods().get('laser', 0)
    i = len(SENT)
    pet.select(PETM.COMBAT_BEACON)
    assert pet.beacon and pet.in_beacon and pet.d['gear'] == PETM.GUARD
    assert [m['type']['typeValue'] for m in since(i, 'AssetCreateCommand')] == [72]          # red tower on the map
    assert abs(pr.mods().get('laser', 0) - off - 0.035) < 1e-9
    i = len(SENT)
    pet.select(PETM.COMBAT_BEACON)                           # cooldown
    assert '0|A|STM|msg_pet_combat-beacon-gear_cooldown_not_ready' in texts(i)
    w.hero = world_module.Mover(hx + 3000, hy)
    pet.each_second(time.time())
    assert not pet.in_beacon and abs(pr.mods().get('laser', 0) - off) < 1e-9
    w.hero = world_module.Mover(hx, hy)
    pet.each_second(time.time())
    assert pet.in_beacon
    i = len(SENT)
    pet.each_second(pet.beacon[3] + 1)                       # the time is up
    assert not pet.beacon and not pet.in_beacon and since(i, 'AssetRemoveCommand')           # the tower leaves
    # G-BH1: hull +3.5% (official forum, DRON_PET-22)
    c = pr.mods().get('hp', 0)
    pet.select(PETM.HP_BEACON)
    assert abs(pr.mods().get('hp', 0) - c - 0.035) < 1e-9
    pet.deactivate()                                         # when the P.E.T. goes away the beacon goes too
    assert not pet.beacon and abs(pr.mods().get('hp', 0) - c) < 1e-9
    # G-MM1: the mine explodes 5 times after 2 s (players only: here the target selection is fixed), PMME ring, cooldown 240 s (PetBuff 10)
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active, pet.mover = True, world_module.Mover(hx, hy)
    pet.config()['gears'].append(pr.new_item('equipment_petgear_g-mm1'))
    victim = w.spawn_npc_at('84', hx + 100, hy)
    pet.mine_targets = lambda now, x, y, reach: ([victim], [])
    i = len(SENT)
    t0 = time.time()
    pet.select(PETM.MEGA_MINE)
    made = since(i, 'AddMineCommand')
    assert made and made[-1]['typeId'] == 19 and pet.mine and pet.d['gear'] == PETM.GUARD
    assert PETM.MEGA_MINE in pet.ready and pet.ready[PETM.MEGA_MINE] - t0 >= 239
    hp0 = victim.hp + victim.shield
    for k in range(5):
        pet.tick(pet.mine['next'] + 0.01) if pet.mine else None
    assert not pet.mine and since(i, 'RemoveMineCommand')
    assert texts(i).count('0|n|PMME|%d' % victim.id) == 5 and (not victim.alive or victim.hp + victim.shield < hp0)
    i = len(SENT)
    pet.select(PETM.MEGA_MINE)                               # cooldown
    assert '0|A|STM|msg_pet_mega-mine-gear_cooldown_not_ready' in texts(i) and not pet.mine
    # G-FS1: a group bot's shield below 50%: the P.E.T. explodes, the shield is transferred, the P.E.T. is destroyed, cooldown (PetBuff 7)
    pet.config()['gears'].append(pr.new_item('equipment_petgear_g-fs1'))
    pet.select(PETM.FRIENDLY_SACRIFICE)
    assert pet.d['gear'] == PETM.FRIENDLY_SACRIFICE
    px, py = pet.pos(time.time())
    mate = w.spawn_npc_at('84', px + 150, py)
    mate.bot = type('B', (), {'uid': 4242})()
    mate.d = dict(mate.d, shield=100000)
    mate.shield = 10000
    w.is_group_member = lambda uid: uid == 4242
    pet.shield_max = lambda: 40000                            # the transfer is from the P.E.T.'s maximum shield (30% = 12,000)
    i = len(SENT)
    pet.each_second(time.time())
    fx = since(i, 'PlayVisualEffectCommand')
    assert fx and fx[0]['visualEffect'] == 6 and fx[0]['targetIds'] == [mate.id], fx
    assert mate.shield == 22000 and pet.d['destroyed'] and PETM.FRIENDLY_SACRIFICE in pet.ready, mate.shield
    w.is_group_member = lambda uid: False
    print('P.E.T. gears: G-HPL1, G-BC1, G-BH1, G-MM1, G-FS1; G-RT1 needs an enemy P.E.T.')


# ------------------------------------------------------------------ CPU'lar
def cpus():
    CPU = 'ammunition_specialammo_alien-cpu-common'
    T = world_module.CFG['types']
    for row in CIT.ALIEN_CPUS.values():
        assert row['kinds'] and all(t in T for t in row['kinds'])
    assert T['event_saimon_aberration']['npc_id'] == 200 and T['event_saimon_aberration']['model'] == '229'
    assert T['event_saimon_aberration']['hp'] == int(T['75']['hp'] * 1.25)
    pr = new_profile('cpu', 17)
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    pr.add_ammo(CPU, 3)
    w.map_id = 1                                             # X-1: not used
    w.items.menu(CPU)
    assert not w.npcs and pr.ammo(CPU) == 3
    w.map_id = 17
    i = len(SENT)
    w.items.menu(CPU)
    (n,) = w.npcs.values()
    assert n.tip in CIT.ALIEN_CPUS[CPU]['kinds'] and n.cpu and n.hunt and n.summoned and pr.ammo(CPU) == 2
    tm = [t for t in since(i, 'MenuItemCooldownGroupTimerCommand') if t['cooldownType']['typeValue'] == 56]
    assert tm and tm[0]['maxTime'] == 60000
    w.items.waiting.clear()
    pr.d[CIT.TIMERS] = {}
    i = len(SENT)
    w.items.menu(CPU)                                        # the CPU alien is alive
    assert '0|A|STM|msg_aliencpu_npc_already_exists' in texts(i) and len(w.npcs) == 1
    # Ghostifier: a ghost look for one minute
    gh = 'ammunition_specialammo_ghostifier'
    pr.add_ammo(gh, 1)
    i = len(SENT)
    now = time.time()
    w.items.menu(gh, now)
    vm = since(i, 'VisualModifierCommand')
    assert vm and vm[0]['modifier'] == 26 and vm[0]['activated'] and pr.ammo(gh) == 0
    i = len(SENT)
    w.items.tick(now + 61)
    vm = since(i, 'VisualModifierCommand')
    assert vm and not vm[0]['activated']
    # the Saturn Transmitter recipe is hidden (bot players); the Radar CPU is not sold (the Serum CPU is sold now: test_wiki_items_2)
    assert 'recipe_blueprint-ss-cpu' not in ASM.event_recipes(pr) and 'recipe_blueprint-chaos-alien-cpu-common' in ASM.T
    m = shop(pr)
    for l in SHP.NO_EFFECT:
        assert SHP.Shop.contents(l, 1) is None
    assert not any(it['lootId'] in SHP.NO_EFFECT for it in m.shop_list('extras')[1]['itemList'])
    print("CPUs: Chaos Alien CPU (map, type, single alien, cooldown), Ghostifier; Saturn/Radar left out")


# ------------------------------------------------------------------ boosterlar
def boosters():
    pr = new_profile('booster', 17)
    BOOSTER.add(pr, 'booster_kappa-b01')
    m = BOOSTER.mods(pr)
    assert all(abs(m[k] - 0.05) < 1e-9 for k in ('laser', 'rocket', 'ep', 'shield'))
    for l in ('booster_ep-50', 'booster_hon-50', 'booster_rep-s01', 'booster_rc-b01', 'booster_rm-b01', 'booster_prm-b00',
              'booster_as-b01', 'booster_dropch-b01'):
        assert BOOSTER.is_booster(l)
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    net = 'resource_collectable_agate-splinter'
    w.extra_loot(types.SimpleNamespace(d={}), {net: 3})
    assert pr.resource(net) == 3
    BOOSTER.add(pr, 'booster_as-b01')
    w.extra_loot(types.SimpleNamespace(d={}), {net: 3})
    assert pr.resource(net) == 9
    print('boosterlar: KAPPA-B01, EP-50, HON-50, REP-S01, RC/RM-B01, PRM-B00, AS-B01 (Agate x2), DROPCH-B01')


# ------------------------------------------------------------------ shop
def shop_test():
    pr = new_profile('shop')
    m = shop(pr)
    import stores as STO
    STO.Stores(pr, m, lambda s: None)            # as in the game: event rows only while their event runs (shop_gate)
    for cat in m.lists:
        assert len(m.shop_list(cat)[1]['itemList']) <= SHP.SHOP_MAX, cat      # the tab is capped at 255: the excess was not shown
    shown = {it['lootId'] for cat in m.lists for it in m.shop_list(cat)[1]['itemList']}
    for l in ('ship_tempest', 'ship_holo', 'ship_retiarus', 'ship_disruptor', 'ship_n-diplomat', 'ship_n-envoy',
              'equipment_shipupgrade_dmg-a01', 'equipment_shipupgrade_spc-zpvp', 'tech_explosive-charging-blob',
              'ammunition_rocketlauncher_pir-100', 'ammunition_mine_agl-m01', 'ammunition_specialammo_rc-100',
              'equipment_extra_repbot_rep-s', 'booster_kappa-b01', 'resource_key_access-dse'):
        assert l in shown, l
    for l in ('booster_rc-b01', 'booster_rm-b01'):         # no effect point: not sold
        assert l not in shown, l
    for l in ('booster_dropch-b01', 'booster_rwrddbl-b01'):         # the Proxium effect came in KAPI2: sold (test_wiki_devir.py)
        assert l in shown, l
    u0 = pr.d['pilot']['uridium']
    send(m.buy('ship_tempest', 1, 'ship', 'ship'))
    send(m.buy('tech_explosive-charging-blob', 2, 'extras', 'extras'))
    send(m.buy('resource_key_access-dse', 1, 'extras', 'extras'))
    assert any(s['lootId'] == 'ship_tempest' for s in pr.d['ships'].values())
    assert TECH.count(pr, 'tech_explosive-charging-blob') == 2
    assert pr.resource('resource_key_access-dse') == 1 and pr.d['pilot']['uridium'] == u0 - 250000 - 4000 - 8000
    # SL-01: not sold for more than its purchase price
    assert m.sale_value('equipment_weapon_laser_sl-01') == ('credits', int(3000 * SHP.EXCHANGE_RATE * E['sale_ratio']))
    assert m.sale_value('equipment_weapon_laser_lf-3') == ('credits', 25000)
    # Premium (everyone) -5% on uridium items; Shop Discount (daily login reward) adds 25%: total 30% (official forum 133611)
    assert m.discount() == 0
    pr.premium = True
    assert m.discount() == 0.05 and m.buy_price('ship_goliath') == ('uridium', 47500.0)
    m.reward('resource_shop-discount-week-1', 1)
    assert m.discount() == 0.3 and pr.d['shop_discount'] > time.time() + 6.9 * 86400
    assert m.buy_price('ship_goliath') == ('uridium', 35000.0)
    gol = next(it for it in m.shop_list('ship')[1]['itemList'] if it['lootId'] == 'ship_goliath')   # discounted price in the shop
    assert gol['price'] == [35000.0] and gol['cost'] == '35,000 U.'
    # resources that have no trait (Traits) in the client do not go as items (Assembly's NullReferenceException, live round 2)
    pr.add_resource('resource_gold-pass', 2)
    pr.add_resource('resource_trinity-vip-badge', 1)
    assert [n for n, f in m.resource_msgs('resource_trinity-vip-badge', 1, 1)] == ['LegacyModule']
    msgs = m.login_msgs()
    send(msgs)
    assert [f['activePremiumDiscount'] for n, f in msgs if n == 'UserInventoryModule'] == [30]
    sent = {f['item']['lootId'] for n, f in msgs if n == 'InventoryItemUpdatedCommand'} | {x['lootId'] for x in m.inventory_items()}
    assert not sent & {'resource_gold-pass', 'resource_trinity-vip-badge'} and 'resource_gold-pass' in SHP.NO_TRAITS
    print('shop: ships/modules/items without a source, tab cap, SL-01 sale value, Shop Discount, DSE Travel Permit')


def main():
    lasers()
    designs()
    ammo_types()
    pet_gears()
    cpus()
    boosters()
    shop_test()
    print('OK')


if __name__ == '__main__':
    main()
