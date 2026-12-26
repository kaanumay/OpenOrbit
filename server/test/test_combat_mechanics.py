"""Combat mechanics and values test (E5, the 2026-10-22 gap scan; without a client):
- laser, ammunition, generator: LF-5-MF 452, MP-1 75, SLL-02 165, SG3N-A02 2,000; SBL-100/VB-142/RB-214 target names; CBO-100's half
  Shield Leech; laser-specific hit sources do not apply to rockets; Fusion Shield shield regeneration; Odysseus critical strike;
- Premium: half rocket cooldown, repair robot x2, free P.E.T. repair, 5 s logout; booster values and the client's hour table;
- the II level of pilot skills replaces I; refill after firing on Star; Moth melts outside combat too; alien shot x0.8-1.0;
- ship passives (Cyborg, Mimesis, G-Surgeon, Plus ships ...; a design does not count twice), Orcus module multiplier, Leonov in its own company,
  Pusat Plus Stim Barrier, Tartarus Plus extra rocket; the cargo of four ships;
- ship abilities: Shield Disarray, DDoL, Volt Back-up, the ones that accumulate charge, Triple Barrage, Self Reversal, Charge Shot (+),
  Supercharge Plus, Scramble, Gravitational Anchor, Quantum Amplifier, Prismatic Reflecting;
- P.E.T. and drones: HEAT's health bonus to the P.E.T., Goliath Plus, upgrade level, aliens do not fire at the P.E.T. and the player's
  hit, level 20 EP, the name rule, G-KK1 (repair health, when an enemy approaches), C-SR2, G-TRA1, AI-S1, the 4th level of the protocols, G-HR1 price, fuel overflow, drone set bonuses, Uber drone score;
- gates: sub-wave counter, Kappa/Kuiper rewards in the page total, Beta Streuner, Sandstorm Pusat, the gate aliens' rockets,
  a part by multiplier, energy discount, Schism, Dispatch, Smart Bomb; the LoW relay;
- sourced adaptations: the alien speeds in the recording (gate and event copies too), view 1,800, hit per rocket, the setting up of
  a mine (SLM-01 1 s), EMP 3 s, Burning Trail 10 s, ECB 6 s, Precision Targeter cooldown, Skylab transport, Ufonit.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_combat_mechanics.py
"""
import json, math, os, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_combat_e5_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import booster as BOOSTER     # noqa: E402
import world as world_module                  # noqa: E402
import fever as FEVER         # noqa: E402
import ship_ability as SA     # noqa: E402
import lasers as LASERS         # noqa: E402
import shop as SHP           # noqa: E402
import pet as PETM            # noqa: E402
import combat_items as CIT       # noqa: E402
import skill_tree as SKL          # noqa: E402
import upgrades as UPG        # noqa: E402
import player_profile as PF           # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
E = world_module.ITEMS
LS = E['lasers']
DATA = os.path.join(SERVER, 'data')


def load(name):
    return json.load(open(os.path.join(DATA, name + '.json'), encoding='utf8'))


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def new_profile(name, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.d['position'].update(mapId=map_id, x=10000, y=6000)
    return pr


def world(pr, map_id):
    w = world_module.World(pr, send, lambda s: None, map_id, None)
    w.stats_msgs = lambda: []
    w.npcs.clear()
    hx, hy = next((x, y) for x in range(6000, 15000, 500) for y in range(4000, 9000, 500) if not w.in_peace(x, y))
    w.hero = world_module.Mover(hx, hy)
    return w


class Fixed:
    """Changes the COMBAT/ITEMS values for the duration of the test."""
    def __init__(self, table, **kw):
        self.t, self.kw = table, kw

    def __enter__(self):
        self.old = {k: self.t.get(k) for k in self.kw}
        self.t.update(self.kw)

    def __exit__(self, *a):
        self.t.update(self.old)


# ------------------------------------------------------------------ laser, ammunition, generator
def laser_values():
    assert LS['equipment_weapon_laser_lf-5-mf']['damage'] == 452 and LS['equipment_weapon_laser_mp-1']['damage'] == 75
    assert LS['equipment_weapon_laser_sll-02']['damage'] == 165
    K = E['shield_generators']
    assert K['equipment_generator_shield_sg3n-a02']['shield'] == 2000
    # target names: SBL-100 to Sibelonit and the Uber names without a space, VB-142 to Lanatum, RB-214 case-insensitive
    C = E['laser_ammo']
    name = lambda s: types.SimpleNamespace(d={'name': s})
    sbl = C['ammunition_laser_sbl-100']['target_multiplier']
    for s in ('-=[ Sibelon ]=-', '..::{ Boss Sibelonit }::..', '( UberSibelon )', '( UberSibelonit )', '-=[ Sibelonit ]=-'):
        assert LASERS.name_match(sbl, name(s)) == 8, s
    assert LASERS.name_match(sbl, name('-=[ Kristallon ]=-')) is None
    assert LASERS.name_match(C['ammunition_laser_vb-142']['target_multiplier'], name('-=[ Lanatum ]=-')) == 7
    rb = C['ammunition_laser_rb-214']['target_multiplier']
    assert LASERS.name_match(rb, name('-={ demaNeR Freighter }=-')) == 8 and LASERS.name_match(rb, name('-={ Demaner Corsair }=-')) == 8
    # laser-specific hit sources are in laser_hit_chance; those that say "lasers and rockets" are in hit chance and raise the rocket once
    GM = load('ship_modules')['modules']
    assert GM['equipment_shipupgrade_dmg-leo01']['effects'].get('laser_hit_chance') == 0.2
    assert GM['equipment_shipupgrade_spc-npc01']['effects'].get('laser_hit_chance') == 0.07
    for m in ('spc-c01', 'spc-c02', 'spc-sl01'):
        e = GM['equipment_shipupgrade_' + m]['effects']
        assert 'hit' in e and 'rocket_hit_chance' not in e, m
    assert load('skills')['skills']['19']['effect'] == 'laser_hit_chance'
    assert next(b for b in load('pve_modes')['ebl']['boosters'] if b['type'] == 4)['key'] == 'laser_hit_chance'
    import inspect
    assert "'LASER_HIT_CHANCE': 'laser_hit_chance'" in inspect.getsource(FEVER)
    pr = new_profile('hit', 17)
    w = world(pr, 17)
    rocket = 'ammunition_rocket_r-310'
    base = w.rocket_hit(rocket)
    pr.mods = lambda: {'laser_hit_chance': 0.5}
    assert w.rocket_hit(rocket) == base
    pr.mods = lambda: {'hit': 0.1}
    assert abs(w.rocket_hit(rocket) - min(1.0, base * 1.1)) < 1e-9
    del pr.mods
    # Fusion Shield: shield regeneration +6.25% per attached unit (on the ship and on the drone)
    pr = new_profile('fs')
    pr.d['equipment']['generators'] = ['equipment_generator_shield_fs-01', 'equipment_generator_shield_fs-04',
                                     'equipment_generator_shield_sg3n-b02']
    pr.d['drone_equipment'] = [[1, ['equipment_generator_shield_fs-02']]]
    assert abs(pr.ship_mods().get('shield_regen', 0) - 3 * 0.0625) < 1e-9
    pr.d['equipment']['generators'], pr.d['drone_equipment'] = [], []
    assert 'shield_regen' not in pr.ship_mods()
    # CBO-100: x3 damage and x1 Shield Leech (hits only the shield, to the pulled player's shield); SAB-50 x2 shield only
    pr = new_profile('cbo', 17)
    pr.d['equipment']['laser'] = ['equipment_weapon_laser_lf-4']        # LF-3's flat +15 against an alien must not upset the ratio
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    with Fixed(E, damage_random=[1.0, 1.0]):
        one = w.laser_damage('ammunition_laser_lcb-10')[0]
        assert w.laser_damage('ammunition_laser_cbo-100') == (3 * one, one)
        assert w.laser_damage('ammunition_laser_sab-50') == (0, 2 * one)
        with Fixed(world_module.COMBAT, laser_hit_chance=2):
            g = pr.d['ship']
            g['shieldMax'] = 100000
            pr.set_hull(shield=0)
            hx, hy = w.hero_pos()
            n = w.spawn_npc_at('45', hx + 200, hy)              # UberKristallon: does not die, has a shield
            w.target, w.attacking = n.id, True
            pr.d['ammunition']['ammunition_laser_cbo-100'] = 100
            pr.d['selected']['laser'] = 'ammunition_laser_cbo-100'
            sh0, hp0 = n.shield, n.hp
            i = len(SENT)
            w.hero_laser(time.time())
            hits = since(i, 'AttackHitCommand')
            assert len(hits) == 2 and g['shield'] > 0 and n.hp < hp0, hits
            assert hits[0]['damage'] == one and hits[1]['damage'] == 3 * one, hits
    # Odysseus critical: strike in the hit message
    pr = new_profile('crit', 17)
    pr.d['equipment']['laser'] = ['equipment_weapon_laser_os-l'] * 10
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    with Fixed(world_module.COMBAT, laser_hit_chance=2):
        hx, hy = w.hero_pos()
        n = w.spawn_npc_at('45', hx + 200, hy)
        w.target, w.attacking = n.id, True
        pr.d['ammunition']['ammunition_laser_lcb-10'] = 10 ** 6
        pr.d['selected']['laser'] = 'ammunition_laser_lcb-10'
        strikes = []
        for k in range(40):
            i = len(SENT)
            w.next_laser = 0
            w.hero_laser(time.time() + k)
            strikes += [(h['strike'], w.crit) for h in since(i, 'AttackHitCommand')]
        assert strikes and all(s == c for s, c in strikes) and any(s for s, _ in strikes) and not all(s for s, _ in strikes)
    print('laser, ammunition, generator: values, target names, hit keys, Fusion Shield, CBO-100, Odysseus strike')


# ------------------------------------------------------------------ Premium and boosters
def premium_boosters():
    pr = new_profile('premium', 17)
    assert Profile.premium and pr.ship_init()['premium'] is True and game.LOGOUT_SEC == 5.0
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    hx, hy = w.hero_pos()
    n = w.spawn_npc_at('45', hx + 200, hy)
    pr.d['ammunition']['ammunition_rocket_r-310'] = 100
    pr.d['selected']['rocket'] = 'ammunition_rocket_r-310'

    def rocket_cd(prem):
        pr.premium = prem
        w.rocket_ready = 0
        t = time.time()
        w.rocket({'targetId': n.id})
        return w.rocket_ready - t
    assert abs(rocket_cd(False) / rocket_cd(True) - 2) < 0.05            # rocket cooldown halved
    pr.d['equipment']['extra'] = ['equipment_extra_repbot_rep-1']
    pr.premium = False
    r0 = w.repair_rate()
    pr.premium = True
    assert r0 > 0 and abs(w.repair_rate() - 2 * r0) < 1e-6               # repair robot x2
    pr.d['pet'] = PETM.new_pet(pr)
    pet = PETM.Pet(pr, lambda s: None)
    pet.d['level'] = len(E['pet']['levels']) - 1
    pr.premium = False
    assert pet.repair_cost() > 0
    pr.premium = True
    assert pet.repair_cost() == 0                                          # P.E.T. repair free
    del pr.premium
    # booster values and durations (the client's Booster data)
    T = BOOSTER.B['kinds']
    assert T['booster_sreg-b01'] == {'SHIELD_REGENERATION': 25} and T['booster_hon-dlb'] == {'HONOUR_POINTS': 10}
    assert T['booster_p-ep-b01'] == {'pet_ep': 5} and T['booster_dmg-pvp01']['DAMAGE'] == 1
    pr = new_profile('booster')
    hours = {'booster_dmg-b01': 10, 'booster_dmg-dlb': 1, 'booster_prc-b01': 3, 'booster_kappa-b01': 5, 'booster_ep-50': 24,
             'booster_bb-01': 72, 'booster_p-ep-b01': 10}
    for l in hours:
        BOOSTER.add(pr, l)
    now = time.time()
    for l, h in hours.items():
        assert h * 3600 - 5 <= BOOSTER.left(pr, l, now) <= h * 3600, (l, BOOSTER.left(pr, l, now))
    assert BOOSTER.ALIAS['booster_nbx-b01'] == [['booster_bb-01', 72]] and BOOSTER.ALIAS['booster_pcomb-b01'][0][1] == 4      # forum 154610: Combo Support 4 hours
    assert abs(BOOSTER.mods(pr, now)['laser'] - 0.2) < 1e-9                 # DMG-B01 10 + DMG-DLB 5 + KAPPA-B01 5
    print('Premium (rocket cooldown, repair robot, P.E.T. repair, logout) and boosters (values, hour table)')


# ------------------------------------------------------------------ pilot skills, formations, alien shot
def skill_formation():
    pr = new_profile('skill')
    SKL.state(pr)['level'].update({'18a': 2, '18b': 3, '5a': 2, '5b': 3, '16a': 2, '16b': 3, '21a': 1})
    m = SKL.mods(pr)                                       # II continues I: fully open Ship Hull 50,000, mine 50%, evasion 12%
    assert m['hp_flat'] == 50000 and abs(m['mine'] - 0.5) < 1e-9 and abs(m['evasion'] - 0.12) < 1e-9, m
    assert abs(m['honor'] - 0.04) < 1e-9
    SKL.state(pr)['level']['18b'] = 0
    assert SKL.mods(pr)['hp_flat'] == 10000
    # formations: on Star the refill after firing is also +33%; Moth melts outside combat too; no mines on Turtle
    assert E['formations']['drone_formation_f-01-tu'] == {'id': 1, 'shield': 0.1, 'laser': -0.075, 'rocket': -0.075}
    pr = new_profile('star', 17)
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    hx, hy = w.hero_pos()
    n = w.spawn_npc_at('45', hx + 300, hy)
    w.target = n.id
    eco = 'ammunition_rocketlauncher_eco-10'
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    pr.d['selected']['launcher'] = eco
    pr.d['launcher_loaded'] = [eco, 5]
    pr.d['formation'] = 4
    t = time.time()
    w.items.launcher_fire(t, n)
    assert CIT.loaded(pr)[1] == 0 and abs(w.items.next_load - t - CIT.LAUNCHER_COOLDOWN - CIT.RELOAD_GAP - CIT.S['launcher']['refill_sec'] * 1.33) < 0.01
    pr.d['formation'] = 9                                 # Moth
    g = pr.d['ship']
    g['shieldMax'] = 10000
    pr.set_hull(shield=10000)
    w.last_combat, w.next_form_shield = 0, 0
    w.form_shield_tick(time.time())
    assert g['shield'] == 9500, g['shield']
    pr.d['formation'] = 0
    # alien shot x0.8-1.0 (recording: Streuner 16-20 with 20 damage)
    s = w.spawn_npc_at('84', hx + 100, hy)
    g.update(hitMax=10 ** 7, hitPoints=10 ** 7, shield=0, nanoHull=0)
    with Fixed(world_module.COMBAT, npc_hit_chance=2):
        i = len(SENT)
        for _ in range(80):
            w.hit_until.clear()                                   # every shot in its own window (frequent damage merges into one count: merge_hits)
            w.npc_shoot(s, time.time()); w.npc_hit_flush(s)
        dmg = [h['damage'] for h in since(i, 'AttackHitCommand')]
    assert len(dmg) >= 40 and min(dmg) >= int(s.d['damage'] * 0.8) and max(dmg) <= s.d['damage'], (min(dmg), max(dmg))
    print("pilot skills (II replaces I), formations (Star refill, Moth, Turtle), alien shot x0.8-1.0")


# ------------------------------------------------------------------ ship passives and cargo
def ship_passives():
    G = E['ships']
    assert [G['ship_' + s]['cargo'] for s in ('pusat', 'solace', 'spectrum', 'v-lightning')] == [1000, 1600, 1600, 1100]
    pr = new_profile('passive')

    def ship(loot, design=None):
        sid = str(pr.add_ship(loot))
        pr.d['active_ship'] = sid
        pr.ship()['design'] = design
        pr.config()['upgrades'] = []
        return pr.ship_mods()
    m = ship('ship_cyborg')
    assert abs(m['laser'] - 0.1) < 1e-9 and abs(m['rocket'] - 0.1) < 1e-9
    assert abs(ship('ship_cyborg', 'ship_cyborg_design_cyborg-lava')['laser'] - 0.1) < 1e-9          # a design does not count twice
    m = ship('ship_mimesis')
    assert m['shield'] == 0.1 and m['shield_penetration'] == 0.05
    m = ship('ship_g-surgeon')
    assert m['honor'] == 0.06 and m['ep'] == 0.06 and m['laser'] == 0.06
    assert ship('ship_goliath-x') == {'laser': 0.02, 'ep': 0.02} and ship('ship_hammerclaw-plus')['hp'] == 0.25
    ship('ship_solaris-plus')
    pr.config()['upgrades'] = [1, 2, 3, 4, 5]
    assert abs(pr.ship_mods()['laser'] - 0.12) < 1e-9
    # Holo Black Shield: maximum health +20,000 per attached module, at most 60,000 (official FAQ); on designs too
    assert ship('ship_holo').get('hp_flat', 0) == 0
    pr.config()['upgrades'] = [1, 2]
    assert pr.ship_mods()['hp_flat'] == 40000
    ship('ship_holo', 'ship_holo_design_holo-epion')
    pr.config()['upgrades'] = [1, 2, 3, 4]
    assert pr.ship_mods()['hp_flat'] == 60000
    T = E['designs']
    with_bonus = [k for k, v in T.items() if 'bonus' in v or 'per_module' in v]
    assert 'ship_centurion_design_centurion-tyrannos' in with_bonus and len(with_bonus) == 54       # + the 46 design bonuses of Black Light (ITEMS1); + 7 Neon (Fiesta Gate Dec 2026)
    assert all(k.startswith('ship_centurion_design_centurion-') or T[k].get('bonus_until') == '2026-12-31' for k in with_bonus)
    # Orcus: module attributes x1.75 (the negatives too)
    import ship_module as GM
    old = GM.mods
    GM.mods = lambda *a: {'laser': 0.1, 'hp': -0.04}
    try:
        m = ship('ship_orcus')
        assert abs(m['laser'] - 0.175) < 1e-9 and abs(m['hp'] + 0.07) < 1e-9
        m = ship('ship_cyborg')
        assert abs(m['laser'] - 0.2) < 1e-9
    finally:
        GM.mods = old
    # Leonov: +20 speed, +500 cargo on X-1..X-4 of its own company; none on another company's map
    import map_links as H
    pr.d['pilot']['factionId'] = 1
    ship('ship_leonov')
    shop = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    own = next(m_ for m_ in range(1, 40) if H.company(m_) == 1 and H.map_class(m_) == 'X-1')
    other = next(m_ for m_ in range(1, 40) if H.company(m_) == 2 and H.map_class(m_) == 'X-1')
    pr.d['position']['mapId'] = other
    sp0 = shop.stats()['display']
    shop.apply_stats()
    c0 = pr.d['ship']['cargoSpaceMax']
    assert 'speed_absolute' not in pr.ship_mods()
    pr.d['position']['mapId'] = own
    m = pr.ship_mods()
    assert m['speed_absolute'] == 20 and m['cargo_absolute'] == 500 and m['hp_flat'] == 96000
    sp1 = shop.stats()['display']
    shop.apply_stats()
    assert sp1 > sp0 and pr.d['ship']['cargoSpaceMax'] - c0 >= 500, (sp0, sp1, c0, pr.d['ship']['cargoSpaceMax'])
    # Pusat Plus Stim Barrier: 10% of hull damage is not taken and returns as health (1,000 -> 800 net), with a message
    pr = new_profile('stim', 17)
    sid = str(pr.add_ship('ship_pusat-plus'))
    pr.d['active_ship'] = sid
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    g = pr.d['ship']
    g.update(hitMax=10 ** 6, hitPoints=500000, shield=0, nanoHull=0)
    sb = PF.item()['ships']['ship_pusat-plus']['stim_barrier']        # the profile's own copy (ship_row)
    with Fixed(sb, chance=1.0):
        msgs = w.hurt_hero(1000)
    assert g['hitPoints'] == 500000 - 800 and any(f.get('message', '').endswith('msg_stim_barrier_activated') for n, f in msgs), g
    with Fixed(sb, chance=0.0):
        w.hurt_hero(1000)
    assert g['hitPoints'] == 500000 - 1800
    # Tartarus Plus: +1 rocket in a salvo
    pr = new_profile('tartarus', 17)
    sid = str(pr.add_ship('ship_tartarus-plus'))
    pr.d['active_ship'] = sid
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    hx, hy = w.hero_pos()
    n = w.spawn_npc_at('45', hx + 300, hy)
    eco = 'ammunition_rocketlauncher_eco-10'
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    pr.d['selected']['launcher'] = eco
    for chance, load in ((1.0, 6), (0.0, 5)):
        pr.d['launcher_loaded'] = [eco, 5]
        i = len(SENT)
        with Fixed(PF.item()['ships']['ship_tartarus-plus'], extra_rocket_chance=chance):
            w.items.launcher_cd = 0
            w.items.launcher_fire(time.time(), n)
        w.timers = []
        h = since(i, 'HellstormAttackCommand')       # the salvo is a single command, the rocket count is currentLoad (combat_items.salvo)
        assert len(h) == 1 and h[0]['currentLoad'] == load, h
    print("ship passives: client and wiki bonuses, a design does not count twice, Holo Black Shield, Orcus, Leonov, Stim Barrier, Tartarus Plus; cargo")


# ------------------------------------------------------------------ ship abilities
def skill_world(loot, name):
    pr = new_profile(name, 17)
    pr.d['active_ship'] = str(pr.add_ship(loot))
    pr.d['drone_equipment'] = []
    w = world(pr, 17)
    g = pr.d['ship']
    g.update(hitMax=10 ** 6, hitPoints=10 ** 6, shieldMax=10000, shield=10000, nanoHull=0)
    return pr, w


def target(w, key='45', dx=300, dy=0):
    hx, hy = w.hero_pos()
    n = w.spawn_npc_at(key, hx + dx, hy + dy)
    n.mover = world_module.Mover(hx + dx, hy + dy)
    w.target = n.id
    return n


def tick(w, now):
    w.abilities.next_heal = 0
    w.abilities.tick(now)


def ship_abilities():
    A = SA.ABILITIES
    # Shield Disarray: half the shield is off for the duration, comes back at the end (not removed a second time)
    pr, w = skill_world('ship_disruptor', 'disarray')
    n = target(w)
    sh0 = n.shield
    assert sh0 > 0 and w.abilities.activate('ability_disruptor_shield-disarray')
    assert n.shield == sh0 - int(sh0 * 0.5)
    w.abilities.end_now('ability_disruptor_shield-disarray', time.time())
    assert n.shield == sh0, (n.shield, sh0)
    # DDoL: the target's laser cooldown 3-5 s
    assert w.abilities.activate('ability_disruptor_ddol')
    t = time.time()
    with Fixed(world_module.COMBAT, npc_hit_chance=0):
        w.npc_shoot(n, t)
    assert 3 <= n.next_shot - t <= 5
    # Volt Back-up: on a lethal hit health 1, 3 s invulnerable, the ability ends and the cooldown starts
    pr, w = skill_world('ship_tempest', 'voltbackup')
    item = 'ability_tempest_volt-backup'
    assert w.abilities.activate(item)
    g = pr.d['ship']
    g.update(hitPoints=1000, shield=0)
    w.hurt_hero(5000)
    now = time.time()
    assert g['hitPoints'] == 1 and w.hero_effects.invulnerable(now) and not SA.is_active(pr, item, now)
    assert SA.state(pr)[item]['ready'] > now + 300 and not w.hero_effects.invulnerable(now + 3.1)
    # Volt Discharge: Voltage Link's jumps are charge; cannot be pressed uncharged
    vd = 'ability_tempest_volt-discharge'
    assert not w.abilities.activate(vd)
    for k in range(3):
        target(w, dx=300 + 100 * k)
    w.target = list(w.npcs)[0]
    assert w.abilities.activate('ability_tempest_voltage-link') and SA.state(pr)[vd]['cargo'] == 2
    assert w.abilities.activate(vd) and abs(SA.mods(pr)['laser'] - 2 * 0.0075) < 1e-9 and SA.state(pr)[vd]['cargo'] == 0
    # Momentum: charge per kill, while inactive range +5/charge; when activated speed +1.5%/charge (at most 750), the charges reset
    pr, w = skill_world('ship_zephyr', 'momentum')
    mm = 'ability_zephyr_mmt'
    r0 = w.laser_range()
    assert not w.abilities.activate(mm)
    for _ in range(4):
        SA.charge(pr, 'kills')
    assert w.laser_range() == r0 + 20
    assert w.abilities.activate(mm)
    m = SA.mods(pr)
    assert abs(m['speed'] - 0.06) < 1e-9 and m['max_speed'] == 750 and w.laser_range() == r0
    for _ in range(30):
        SA.charge(pr, 'kills')
    assert SA.state(pr)[mm]['cargo'] == 20
    # Triple Barrage: three explosions behind the target; does not touch an alien beside the ship
    n = target(w, dx=400)
    near = target(w, dx=-200)
    far = target(w, dx=700)                        # in the middle of the two rear corners (300 behind the target)
    w.target = n.id
    before = {x.id: x.hp + x.shield for x in (n, near, far)}
    assert w.abilities.activate('ability_zephyr_tbr')
    got = {x.id: before[x.id] - x.hp - x.shield for x in (n, near, far) if before[x.id] - x.hp - x.shield}   # the number is visible only on the selected one
    assert got.get(n.id) == 20000 and got.get(far.id, 0) >= 20000 and near.id not in got, got
    # Stockpile: shield +0.2%, each charge 0.2% more than the previous
    pr, w = skill_world('ship_hecate-plus', 'stockpile')
    for _ in range(3):
        SA.charge(pr, 'kills')
    assert w.abilities.activate('ability_hecate-plus_stockpile') and abs(SA.mods(pr)['shield'] - 0.002 * 6) < 1e-9
    # Self Reversal: negative module attributes to positive; if there are no negatives +10% damage and speed
    pr, w = skill_world('ship_holo', 'reversal')
    assert w.abilities.activate('ability_holo_self-reversal')
    assert SA.mods(pr) == {'laser': 0.1, 'rocket': 0.1, 'speed': 0.1}
    import ship_module as GM
    old = GM.mods
    GM.mods = lambda *a: {'hp': -0.08, 'laser': 0.05}
    try:
        assert abs(SA.mods(pr)['hp'] - 0.16) < 1e-9 and 'laser' not in SA.mods(pr)
    finally:
        GM.mods = old
    # Charge Shot: charges during the duration, fires when full; when the target leaves range it fires what has accumulated; Plus splits to the surroundings
    pr, w = skill_world('ship_retiarus', 'chargeshot')
    n = target(w)
    t = time.time()
    i = len(SENT)
    assert w.abilities.activate('ability_retiarus_chs') and not since(i, 'AttackHitCommand')
    tick(w, t + 15.1)
    assert [h['damage'] for h in since(i, 'AttackHitCommand')] == [300000]
    SA.state(pr)['ability_retiarus_chs'].update(end_time=0, ready=0)        # time was fast-forwarded
    assert w.abilities.activate('ability_retiarus_chs')
    n.mover = world_module.Mover(n.mover.x0 + 5000, n.mover.y0)
    i = len(SENT)
    tick(w, t + 5)
    dmg = [h['damage'] for h in since(i, 'AttackHitCommand')]
    assert len(dmg) == 1 and 90000 <= dmg[0] <= 110000 and not SA.is_active(pr, 'ability_retiarus_chs', t + 5.1), dmg
    pr, w = skill_world('ship_retiarus-plus', 'chargeshotplus')
    a, b = target(w), target(w, dx=400)
    w.target = a.id
    assert w.abilities.activate('ability_retiarus-plus_chsp') and SA.mods(pr)['speed'] == -0.1
    before = {x.id: x.hp + x.shield for x in (a, b)}
    i = len(SENT)
    tick(w, time.time() + 10.1)
    assert sorted(before[x.id] - x.hp - x.shield for x in (a, b)) == [225000, 225000]
    assert [h['victimId'] for h in since(i, 'AttackHitCommand')] == [a.id]          # the number only on the selected target
    # Supercharge Plus: Particle Cannon cooldown -50%, damage +10%, shield -10% per second (does not shut down)
    assert w.abilities.activate('ability_retiarus-plus_spcp')
    m = SA.mods(pr)
    assert m['top'] == 0.1 and m['cannon_cooldown'] == -0.5
    g = pr.d['ship']
    g.update(shieldMax=10000, shield=500)
    tick(w, time.time() + 1)
    assert g['shield'] == 0 and SA.is_active(pr, 'ability_retiarus-plus_spcp')
    # Scramble: 10% of the maximum shield melts per second, shuts down at 0
    pr, w = skill_world('ship_mimesis', 'scramble')
    sc = 'ability_mimesis_scramble'
    assert w.abilities.activate(sc)
    g = pr.d['ship']
    tick(w, time.time() + 1)
    assert g['shield'] == 9000 and SA.is_active(pr, sc)
    g['shield'] = 500
    tick(w, time.time() + 2)
    assert g['shield'] == 0 and sc not in w.abilities.ending              # finished (finish)
    # Phase Out: PHASE_OUT (4) appearance for the duration, an instant MoveCommand 50 units away at the end; does not work on the pirate map
    po = 'ability_mimesis_phase-out'
    x0, y0 = w.hero_pos()
    i = len(SENT)
    assert w.abilities.activate(po)
    vm = since(i, 'VisualModifierCommand')
    assert vm and vm[0]['modifier'] == 4 and vm[0]['activated'], vm
    i = len(SENT)
    tick(w, time.time() + 3)
    mv = [m for m in since(i, 'MoveCommand') if m['userId'] == w.hid]
    x1, y1 = w.hero_pos()
    # random direction; the new position is rounded down with int() (ship_ability.py): distance 50 +- 1.4 (48.6 ... 51.4)
    assert mv and (mv[0]['x'], mv[0]['y'], mv[0]['timeToTarget']) == (x1, y1, 0) and 48 <= math.hypot(x1 - x0, y1 - y0) <= 52, mv
    assert not since(i, 'VisualModifierCommand')[0]['activated']
    pr, w = skill_world('ship_mimesis', 'phase_pirate')
    w.map_id = 92
    assert not w.abilities.activate(po) and not SA.is_active(pr, po)
    # Gravitational Anchor: the area is at the target's position
    pr, w = skill_world('ship_hyperion', 'anchor')
    near_me = target(w, dx=-100)
    n = target(w, dx=550)                  # within the 600 laser range (audit S3, K4a-4)
    near_it = target(w, dx=800)
    w.target = n.id
    assert w.abilities.activate('ability_hyperion_ga')
    assert n.effect.slow() == 0.8 and near_it.effect.slow() == 0.8 and near_me.effect.slow() == 0
    # Quantum Amplifier: +10% once on the next Singularity Drive shot
    assert SA.take(pr, 'next_gsp') == 0 and w.abilities.activate('ability_hyperion_qa')
    assert SA.take(pr, 'next_gsp') == 0.1 and SA.take(pr, 'next_gsp') == 0
    # Prismatic Reflecting: 70% of an incoming laser returns to the attacker
    pr, w = skill_world('ship_spectrum-plus', 'prismatic')
    s = target(w, key='84', dx=200)
    assert w.abilities.activate('ability_spectrum-plus_prismatic-reflecting')
    with Fixed(world_module.COMBAT, npc_hit_chance=2):
        i = len(SENT)
        w.npc_shoot(s, time.time()); w.npc_hit_flush(s)
    hits = since(i, 'AttackHitCommand')
    to_hero = [h['damage'] for h in hits if h['victimId'] == w.hid]
    back = [h['damage'] for h in hits if h['victimId'] == s.id]
    raw = s.d['damage']                                   # Streuner 20: x0.8-1.0; 30% to the ship, the rest back
    assert to_hero and back and raw * 0.8 - 1 <= to_hero[0] + back[0] <= raw and to_hero[0] <= raw * 0.3, hits
    # Neutralizing Marker is targeted; Rapid Fire Plus only on the launcher; no repair multiplier on A-Elite
    assert A['ability_spearhead-plus_neutralizing-marker'].get('targeted') and A['ability_zephyr_tbr'].get('targeted')
    assert A['ability_tartarus-plus_rapid-fire-plus']['effect']['mods'] == {'launcher_damage': 0.2}
    assert 'multipliers' not in SA.SHIPS['ship_a-elite']
    print('gemi yetenekleri: Shield Disarray, DDoL, Volt Back-up, yük (Volt Discharge, Momentum, Stockpile), Triple Barrage, Self '
          'Reversal, Charge Shot (+), Supercharge Plus, Scramble, Phase Out, Gravitational Anchor, Quantum Amplifier, Prismatic Reflecting')


# ------------------------------------------------------------------ P.E.T. and drones
def pet_drones():
    pr = new_profile('pet', 17)
    sid0 = pr.d['active_ship']
    pr.d['drone_equipment'] = []
    pr.d['pet'] = PETM.new_pet(pr)
    w = world(pr, 17)
    pet = PETM.Pet(pr, lambda s: None)
    w.pet, pet.w, pet.active, pet.mover = pet, w, True, world_module.Mover(*w.hero_pos())
    # HEAT's health bonus goes to the P.E.T.'s health (recording: level 20 x1.10 / x1.20), not to the ship; Goliath Plus +1% per level
    base = pet.hp_max()
    pet.d['heat'] = float(E['pet']['heat']['levels'][3]['threshold'])
    assert pet.hp_max() == int(base * 1.10) and 'hp' not in pet.heat_mods() and abs(pet.heat_mods()['npc'] - 0.10) < 1e-9
    pr.d['active_ship'] = str(pr.add_ship('ship_goliath-plus'))
    assert abs(pet.heat_mods()['npc'] - 0.13) < 1e-9 and abs(pet.hp_max() - base * 1.13) <= 1
    pr.d['active_ship'] = sid0
    # the upgrade level on the P.E.T.'s laser and generator
    lf3, b02 = 'equipment_weapon_laser_lf-3', 'equipment_generator_shield_sg3n-b02'
    l3, g2 = pr.new_item(lf3), pr.new_item(b02)
    pet.config()['lasers'].append(l3)
    pet.config()['generators'].append(g2)
    d0, s0 = pet.laser_damage(), pet.shield_max()
    pr.d.setdefault('upgrade_level', {}).update({str(l3): 10, str(g2): 10})
    assert UPG.factor(lf3, 10, UPG.LASER) > 1 and abs(pet.laser_damage() - d0 * UPG.factor(lf3, 10, UPG.LASER)) < 1e-6
    assert pet.shield_max() > s0
    # aliens do not fire at the P.E.T. (including Mindfire Behemoth's extra target at critical health); the player's hit goes from the shield to the health
    n = target(w)
    n.hp = 1
    n.behavior = dict(n.behavior, multi_target={'hp_ratio': 0.5})
    pet.d.update(hp=pet.hp_max(), shield=1000)
    i = len(SENT)
    w.npc_shoot(n, time.time())
    assert not [f for f in since(i, 'AttackLaserRunCommand') if f['targetId'] == pet.pid] and pet.d['hp'] == pet.hp_max()
    pet.owner_hit(5000)
    hit = since(i, 'AttackHitCommand')[-1]
    assert hit['victimId'] == pet.pid and hit['attackerId'] == w.hid and pet.d['shield'] < 1000 and pet.d['hp'] < pet.hp_max()
    # the selection of the own P.E.T. ends when it is destroyed: after a repair the laser shortcut (and a stale id from the client) does not
    # fire at it again (player report: P.E.T. remains targeted after repair, the client no longer showed it selected)
    w.select({'targetId': pet.pid})
    w.laser_start({'targetId': pet.pid})
    assert w.target == pet.pid and w.attacking
    i = len(SENT)
    pet.owner_hit(10 ** 7)
    assert pet.d['destroyed'] and w.target is None and not w.attacking and since(i, 'ShipDeselectionCommand')
    pet.repair()
    pet.active, pet.mover = True, world_module.Mover(*w.hero_pos())
    i = len(SENT)
    w.quickslot_start()
    w.laser_start({'targetId': pet.pid})
    assert not w.attacking and w.target is None and since(i, 'ShipDeselectionCommand')
    w.select({'targetId': pet.pid})                  # selected again: it can be hit again
    w.laser_start({'targetId': pet.pid})
    assert w.attacking
    w.laser_stop()
    w.target = n.id
    w.remove_npc(n)
    # level 20: the next level's EP is the current EP; name 1-24 letters/digits
    pet.d.update(level=len(E['pet']['levels']) - 1, ep=162132989)
    assert pet.next_xp() == 162132989
    for name, key in (('Ab3', None), ('', 'error_pet_name_length'), ('x' * 25, 'error_pet_name_length'), ('a b', 'error_pet_name_char'),
                      ('P.E.T.', 'error_pet_name_char')):
        msgs = pet.rename({'name': name})
        send(msgs)
        r = msgs[0][1]
        assert (r['resultId'] == 1) == (key is None), name
        assert (r['errorMessage'] or {}).get('enumBaseKey') == (SHP.BASEKEY[key] if key else None), name
    assert pet.d['name'] == 'Ab3'
    # G-KK1: the ship's health triggers it too, cooldown 30 s (level 3), not selectable on the starting map
    pet.d.update(hp=pet.hp_max(), shield=0)
    pet.config()['gears'].append(pr.new_item('equipment_petgear_g-kk1', 3))
    pet.select(PETM.KAMIKAZE)
    assert pet.d['gear'] == PETM.KAMIKAZE
    g = pr.d['ship']
    g.update(hitMax=100000, hitPoints=100000, shield=0, nanoHull=0)
    i, t = len(SENT), time.time()
    w.hurt_hero(85000)
    assert pet.d['destroyed'] and pet.d['gear'] == PETM.GUARD and 29 < pet.ready[PETM.KAMIKAZE] - t < 31
    assert since(i, 'PetIsDestroyedCommand')[0]['destroyedType'] == PETM.DESTROYED_KAMIKAZE
    assert [f['active'] for f in since(i, 'PetGearActivationChangeCommand') if f['gearType']['typeValue'] == PETM.gear_type(PETM.KAMIKAZE)['typeValue']] == [False]
    # the cooldown counts down in the window's buff row (id 5, where the trade buff is), also while the P.E.T. is destroyed
    i = len(SENT)
    pet.tick(time.time())
    buffs = since(i, 'PetBuffCommand')
    assert [(b['effectAction'], b['effectId']) for b in buffs] == [(0, 5)] and 29 <= buffs[0]['addingParameters'][0] <= 30, buffs
    i = len(SENT)
    pet.tick(time.time())
    assert not since(i, 'PetBuffCommand')                                      # sent once
    # destroyed P.E.T.: the cooldown still ends (ready message and the gear's state), not only after repair and launch (player report 2026-11-02)
    pet.ready[PETM.KAMIKAZE] = time.time() - 1
    i = len(SENT)
    pet.tick(time.time())
    assert any(f.get('message', '').endswith('msg_pet_kamikaze-gear_cooldown_ready') for f in since(i)) and PETM.KAMIKAZE not in pet.ready
    assert [(b['effectAction'], b['effectId']) for b in since(i, 'PetBuffCommand')] == [(1, 5)]
    # every P.E.T. activation empties the client's buff list: a cooldown still running is sent again with the seconds left, once
    pet.ready[PETM.KAMIKAZE] = time.time() + 30
    pet.tick(time.time())
    pet.ready[PETM.KAMIKAZE] -= 12                                             # 12 seconds later (the same end for the client)
    pet.buffs_sent[5] = pet.ready[PETM.KAMIKAZE]
    i = len(SENT)
    pet.tick(time.time())
    assert not since(i, 'PetBuffCommand')
    pet.repair()
    pet.launch()
    pet.tick(time.time())
    pet.tick(time.time())
    names = [x[0] for x in SENT[i:]]
    buffs = since(i, 'PetBuffCommand')
    assert [(b['effectAction'], b['effectId']) for b in buffs] == [(0, 5)] and 17 <= buffs[0]['addingParameters'][0] <= 18, buffs
    assert names.index('PetHeroActivationCommand') < names.index('PetBuffCommand')
    # one that ends between the activation and the next tick is still taken off the window
    pet.activation_msg(0, 0)
    pet.ready[PETM.KAMIKAZE] = time.time() - 1
    i = len(SENT)
    pet.tick(time.time())
    assert [(b['effectAction'], b['effectId']) for b in since(i, 'PetBuffCommand')] == [(1, 5)]
    pet.deactivate()
    pet.ready[PETM.KAMIKAZE] = time.time() + 30
    assert [f['active'] for f in [x[1] for x in pet.gear_msgs() if x[0] == 'PetGearActivationChangeCommand']] == [False]   # relaunch: still grey
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active = True
    pet.select(PETM.KAMIKAZE)
    assert pet.d['gear'] == PETM.GUARD                                      # on cooldown
    pet.ready[PETM.KAMIKAZE] = time.time() - 1
    i = len(SENT)
    pet.tick(time.time())
    assert any(f.get('message', '').endswith('msg_pet_kamikaze-gear_cooldown_ready') for f in since(i))
    m0, w.map_id = w.map_id, 1
    i = len(SENT)
    pet.select(PETM.KAMIKAZE)
    assert pet.d['gear'] == PETM.GUARD and any(f.get('message', '').endswith('msg_pet_kamikaze-gear_not_on_start_maps') for f in since(i))
    w.map_id = m0
    # after repair the health is the maximum's repair health (below the Kamikaze threshold): it waits while no enemy is in range, blows up when an enemy approaches
    pet.destroyed(PETM.DESTROYED_NONE)
    pet.repair()
    kamikaze_cfg = pet.gear(PETM.KAMIKAZE)
    assert not pet.d['destroyed'] and pet.d['hp'] == int(pet.hp_max() * PETM.PET['repair_hp']) <= pet.hp_max() * kamikaze_cfg['threshold']
    pet.active, pet.mover = True, world_module.Mover(*w.hero_pos())
    pet.select(PETM.KAMIKAZE)
    assert pet.d['gear'] == PETM.KAMIKAZE
    n = target(w, dx=kamikaze_cfg['range'] + 400)
    w.target = None
    pet.each_second(time.time())
    assert pet.active and not pet.d['destroyed']
    n.engaged = True
    n.mover = world_module.Mover(*(v + kamikaze_cfg['range'] / 2 for v in pet.pos(time.time())))
    i = len(SENT)
    pet.each_second(time.time())
    assert pet.d['destroyed'] and since(i, 'PetIsDestroyedCommand')[0]['destroyedType'] == PETM.DESTROYED_KAMIKAZE
    w.remove_npc(n)
    # an alien attacking the ship sets it off at full HP: it flies at the locked target and explodes there (fandom Kamikaze Gear)
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active, pet.ready, pet.mover = True, {}, world_module.Mover(*w.hero_pos())
    pet.select(PETM.KAMIKAZE)
    g.update(hitPoints=100000)
    n = target(w, dx=kamikaze_cfg['range'] + 600)
    hp0 = n.hp + n.shield
    w.hurt_hero(100, killer=n)
    assert pet.charge_end and not pet.d['destroyed']
    pet.tick(pet.charge_end + 0.01)
    pet.tick(pet.charge_end + 0.02)
    assert pet.d['destroyed'] and not pet.charge_end and n.hp + n.shield < hp0
    w.remove_npc(n)
    # a moving target (a bot, a player): on arrival it flies on to where the target is now (player report 2026-11-02: the blast hit nothing)
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active, pet.ready, pet.mover = True, {}, world_module.Mover(*w.hero_pos())
    pet.select(PETM.KAMIKAZE)
    n = target(w, dx=kamikaze_cfg['range'] + 600)
    hp0 = n.hp + n.shield
    w.hurt_hero(100, killer=n)
    first = pet.charge_end
    nx, ny = n.mover.pos(time.time())
    n.mover = world_module.Mover(nx + 900, ny)                           # it flew away meanwhile
    pet.tick(first + 0.01)
    assert pet.charge_end > first and not pet.d['destroyed'] and pet.charge_hops == 2
    pet.tick(pet.charge_end + 0.01)
    pet.tick(pet.charge_end + 0.02)
    assert pet.d['destroyed'] and n.hp + n.shield < hp0
    w.remove_npc(n)
    # the blast also hits enemy players on the shared map, with the PvP rules (player report 2026-11-02: only NPCs and bots)
    from types import SimpleNamespace
    from unittest.mock import patch
    import player_combat as PVP
    here = pet.pos(time.time())
    near = SimpleNamespace(running=True, hero_dead=False, map_id=w.map_id, hero_pos=lambda now=None: (here[0] + 50, here[1]))
    far = SimpleNamespace(running=True, hero_dead=False, map_id=w.map_id, hero_pos=lambda now=None: (here[0] + 5000, here[1]))
    friend = SimpleNamespace(running=True, hero_dead=False, map_id=w.map_id, hero_pos=lambda now=None: here)
    faction = w.p.d['pilot']['factionId']
    near.p = far.p = SimpleNamespace(d={'pilot': {'factionId': faction % 3 + 1}})
    friend.p = SimpleNamespace(d={'pilot': {'factionId': faction}})
    with patch.object(w, 'shared', SimpleNamespace(members=[w, near, far, friend], mirror=lambda *a: None)), \
            patch.object(PVP.KL, 'relation', return_value=0), patch.object(PVP, 'attack_error', return_value=[]), \
            patch.object(PVP, '_hit') as hit:
        pet.kamikaze(time.time())
    assert [c.args[1] for c in hit.call_args_list] == [near] and hit.call_args.args[3] == kamikaze_cfg['damage'], hit.call_args_list
    pet.d.update(destroyed=False, hp=pet.hp_max())
    pet.active, pet.ready = True, {}
    # C-SR2: extra fuel per repair, not per minute
    pet.config()['gears'].append(pr.new_item('equipment_petgear_csr-02'))
    rate = pet.fuel_per_min()
    pet.d['gear'] = PETM.COMBO_REPAIR
    assert pet.fuel_per_min() == rate
    g.update(hitPoints=50000)
    w.last_hurt = 0
    f0 = pet.d['fuel']
    pet.each_second(time.time())
    assert g['hitPoints'] == 60000 and pet.d['fuel'] == f0 - 200
    pet.d['fuel'] = 100
    pet.each_second(time.time())                                             # forum 127074: fuel once within the 5 s window
    assert g['hitPoints'] == 70000 and pet.d['fuel'] == 100
    pet.csr_end = 0                                                          # the window ended: 15 s cooldown
    pet.each_second(time.time())
    assert g['hitPoints'] == 70000
    pet.csr_ready = 0
    pet.each_second(time.time())
    assert g['hitPoints'] == 70000 and pet.d['fuel'] == 100                 # not enough fuel: does not repair
    pet.d.update(fuel=50000, gear=PETM.GUARD)
    # G-TRA1: sale +30% (level 3)
    pet.config()['gears'].append(pr.new_item('equipment_petgear_g-tra1', 3))
    assert pet.trade_bonus() == 0.3
    pr.add_ores({1: 10})
    pet.trading, c0 = True, pr.d['pilot']['credits']
    w.sell_ore({'toSell': {'oreType': {'typeValue': 1}, 'count': 10}})
    price = world_module.ore_prices(pr.d['pilot'].get('honourPoints', 0))[1]
    assert pr.d['pilot']['credits'] - c0 == 10 * int(price * 1.3) and pet.trading           # cooldown when the window closes (pet.trade_close)
    # AI-S1: only the box the P.E.T. collected
    pet.config()['protocols'].append(pr.new_item('equipment_aiprotocol_ai-s1', 4))
    got = []
    for by_pet in (False, True):
        c0 = pr.d['pilot']['credits']
        w.boxes['e5'] = {'tip': 'BONUS_BOX', 'contents': ('credits', 10000), 'x': 0, 'y': 0}
        assert w.take_box('e5', by_pet=by_pet)
        got.append(pr.d['pilot']['credits'] - c0)
    assert abs(got[1] / got[0] - 1.04) < 1e-3, got
    # the 4th level of the protocols (P.E.T. level 20); in the shop only AI-ECO 4
    PR = PETM.PROTOCOLS
    assert PETM.level_need(4) == 20 and PETM.at_level(PR['equipment_aiprotocol_ai-hp1'], 4)['hp'] == 0.05
    assert PETM.at_level(PR['equipment_aiprotocol_ai-eco1'], 4)['fuel'] == -0.06 and PETM.level_prices('equipment_aiprotocol_ai-eco1')[3] == 105000
    assert PETM.level_prices('equipment_petgear_g-hr1') == [10000, 15000, 32000]
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.pet.d['level'] = 20
    u0 = pr.d['pilot']['uridium']
    r = m.buy('equipment_aiprotocol_ai-hp1', 1, 'pet', level=4)
    assert pr.d['pilot']['uridium'] == u0 and r[0][1]['errorMessage']['enumBaseKey'] == SHP.BASEKEY['pet_gear_shop_level_limit']
    m.buy('equipment_aiprotocol_ai-eco1', 1, 'pet', level=4)
    assert pr.d['pilot']['uridium'] == u0 - 99750                   # 105,000 U, Premium -5%
    m.pet.d['level'] = 19
    r = m.buy('equipment_aiprotocol_ai-eco1', 1, 'pet', level=4)
    assert pr.d['pilot']['uridium'] == u0 - 99750 and r[0][1]['errorMessage']['enumBaseKey'] == SHP.BASEKEY['pet_gear_shop_level_limit']
    # the client's "storage full" message if the reward fuel does not fit in the storage
    pr.d['pet']['fuel'] = E['pet']['max_fuel'] - 500
    msgs = m._reward('resource_pet-fuel', 1000)
    send(msgs)
    assert pr.d['pet']['fuel'] == E['pet']['max_fuel'] and ('PetFuelCargoFullMessage', {}) in msgs
    assert any(f[1].get('message', '').endswith('resource_pet-fuel|500') for f in msgs if f[0] != 'PetFuelCargoFullMessage')
    # drone set bonuses: drone_laser only to the drones' lasers; Uber aliens' (without a space) drone score
    T = E['drone_designs']
    assert T['drone_designs_havoc']['set_bonus'] == {'drone_laser': 0.1} and T['drone_designs_cerberus']['set_bonus']['drone_laser'] == 0.05
    assert T['drone_designs_archeron']['set_bonus']['cooldown'] == 0.08 and T['drone_designs_cerberus-inferno']['set_bonus']['cooldown'] == 0.1
    assert T['drone_designs_hermes']['set_bonus'] == {'cooldown': 0.1, 'mine_cooldown': -0.1, 'rocket_cooldown': -0.1, 'launcher_cooldown': -0.1}
    assert T['drone_designs_lepus']['set_bonus'] == {'top': 0.1, 'cannon_hit': 0.05}
    import inspect, particle
    assert "p.mods().get('cannon_hit', 0)" in inspect.getsource(particle)
    ammo = 'ammunition_laser_lcb-10'
    with Fixed(E, damage_random=[1.0, 1.0]):
        pr.d['equipment']['laser'] = []
        pr.d['drone_equipment'] = [[1, [lf3]]]
        pr.mods = lambda: {}
        d0 = w.laser_damage(ammo)[0]
        pr.mods = lambda: {'drone_laser': 0.1}
        lv = world_module.DRONE_LEVELS[0]['laser']
        assert abs(w.laser_damage(ammo)[0] - d0 * (1 + lv + 0.1) / (1 + lv)) <= 1
        pr.d['equipment']['laser'], pr.d['drone_equipment'] = [lf3], []
        d1 = w.laser_damage(ammo)[0]
        pr.mods = lambda: {}
        assert d1 == w.laser_damage(ammo)[0] > 0                                # the ship's laser does not change
        del pr.mods
    pr.d['active_ship'] = str(pr.add_ship('ship_phoenix'))
    pr.add_drone('drone_flax')
    p0 = pr.d['drones'][-1]['points']
    w.drone_points(types.SimpleNamespace(d={'name': '( UberStreuner )'}))
    assert pr.d['drones'][-1]['points'] - p0 == E['drone_points']['Streuner'][0]
    print('P.E.T. and drones: HEAT health to the P.E.T., Goliath Plus, upgrade level, aliens do not fire at the P.E.T. and the player\'s '
          'hit, level 20 EP, name rule, G-KK1 (repair health, when an enemy approaches), '
          'C-SR2 fuel, G-TRA1, AI-S1, the 4th level of the protocols, G-HR1 price, fuel overflow, drone set bonuses, Uber drone score')


# ------------------------------------------------------------------ Galaxy Gates and LoW
def gates():
    import galaxy_gates as GT, low as LOW, alien as ALN, event_calendar as CAL
    G = GT.GATES
    # the wave counter is in sub-wave units (client GetGateTotalWaves; Delta 29/23 not verified; Kuiper 54 in the client, 53 in the wiki rows:
    # 5 Specialists in wave V -- wiki audit GATE1, formerly 7 -- one sub-wave missing)
    for key, n in (('alpha', 40), ('beta', 40), ('gamma', 40), ('epsilon', 30), ('zeta', 46), ('kappa', 29), ('lambda', 21),
                   ('kronos', 50), ('hades', 12), ('streuner', 54), ('delta', 29)):     # forum 127494/127543: Kuiper 54, Delta 29 (same as the client)
        assert GT.sub_waves(G[key], len(G[key]['waves'])) == n, key
    # Kappa and Kuiper alien rewards in the page total (2%); Beta Streuner honor 4; Sandstorm Pusat 10% on A/B/G. The per-alien rows of the two gates
    # are from the current page (wiki audit GATE1), the page's EP total is behind the rows (Kappa 2,989,200 < 4,452,400 row
    # total; Kuiper 10%) and Kappa's honor / uridium total also deviates -> those columns are skipped
    for key, tot, skip in (('kappa', (2989200, 19518, 29719600, 13833), (0, 1, 3)), ('streuner', (3147600, 12980, 21708970, 21761), (0, 2))):     # Kuiper credits: the forum layout (GATE-3) deviates from the page total
        got = [sum(a['reward'][k] * a['count'] for w in G[key]['waves'] for a in w['alien_spawns']) for k in ('ep', 'honor', 'credits', 'uridium')]
        assert all(i in skip or abs(g - t) <= max(60, t * 0.02) for i, (g, t) in enumerate(zip(got, tot))), (key, got, tot)
    assert next(a for a in G['beta']['waves'][0]['alien_spawns'] if a['name'] == 'Streuner')['reward']['honor'] == 4
    for key in ('alpha', 'beta', 'gamma'):
        assert {'item': 'ship_pusat_design_pusat-sandstorm', 'count': 1, 'probability': 0.1} in G[key]['reward']['chance']
    # gate aliens' behavior: Kappa without an Annihilator launcher, Kronos's rockets, Kuiper Rocketeer only calls Seeker Rockets
    tip = world_module.CFG['types']
    of = lambda key, name: next(ALN.of(tip[GT.npc_type(key, i, j)]) for i, w in enumerate(G[key]['waves'])
                                for j, a in enumerate(w['alien_spawns']) if a['name'] == name)
    assert 'rocket' not in of('kappa', 'Annihilator') and of('kronos', 'Saturn Yamato')['rocket']['damage'] == 1500
    assert of('kronos', 'Saturn Phoenix')['rocket']['damage'] == 1000 and 'rocket' not in of('streuner', 'Streuner Rocketeer') and 'periodic_summon' in of('streuner', 'Streuner Rocketeer')
    assert 'rocket' in ALN.of(tip['114'])                                            # the one on the map keeps the Annihilator's
    # generator: a part by multiplier gives as many new missing parts as the multiplier; when none is missing the surplus becomes ammunition (Delta: the shared draw of ABG is in test_gate)
    pr = new_profile('gate')
    qp = GT.Gates(pr, lambda s: None)
    with Fixed(GT.K, probability=[[GT.CAT_PART, 1]]):
        qp.set_mult('delta', 2)
        grants = {}
        res = qp.draw('delta', True, grants)
        assert len(res) == 3 and qp.mult('delta') == 0 and len(qp.gate('delta')['parts']) == 3 and not grants
        mods = qp.merge(res)
        assert [m['multiplier_used'] for m in mods] == [2, 2, 2] and [m['current'] for m in mods] == [1, 2, 3]
        qp.gate('delta')['parts'] = list(range(1, G['delta']['part']))         # one missing
        qp.set_mult('delta', 5)
        res = qp.draw('delta', False, grants)                                     # on its own at 5
        assert [r['type'] for r in res][0] == GT.PART and res[1]['type'] in (GT.BATTERY, GT.ROCKET, GT.MINE) and len(res) == 2 \
            and res[1]['mult'] == 5 and sum(grants.values()) == res[1]['amount']                  # surplus ammunition (K5: rocket, mine too)
    # energy discounts add up: weekend Premium 80 U
    real = CAL.is_active
    CAL.is_active = lambda key, now=None: key == 'gate_weekend' or real(key, now)
    try:
        assert qp.energy_price() == (80, True)
    finally:
        CAL.is_active = real
    # gates with Schism (AllGatesSchism): Alpha 5-10, on Delta 10-15 above the fixed 6 (forum 160341)
    assert 'AllGatesSchism' in CAL.ALWAYS
    sch = 'resource_collectable_schism'
    for key, lo, hi in (('alpha', 5, 10), ('delta', 16, 21)):
        s0 = pr.d.get('other_items', {}).get(sch, 0)
        qp.finish(key)
        assert lo <= pr.d['other_items'][sch] - s0 <= hi, key
    # Dispatch: no quest event and no N.O.V.A. EP bonus, the achievement counts
    seen = []
    pr.ach = lambda kind, **kw: seen.append((kind, kw))
    pr.mods = lambda: {'gate_ep': 0.5}
    ep = lambda: pr.d['pilot'].get('ep', 0)
    e0 = ep()
    qp.finish('alpha', dispatch=True)
    e1 = ep()
    qp.finish('alpha')
    x2 = 2 if CAL.is_active('gg_double_reward') else 1           # Sunday: GG Double Rewards (not for Dispatch)
    assert e1 - e0 == G['alpha']['reward']['ep'] and ep() - e1 == int(G['alpha']['reward']['ep'] * x2 * 1.5)
    assert ('gate', {'type': 'ALPHA_GATE', 'dispatch': True}) in seen
    del pr.ach, pr.mods
    import inspect
    assert "not kw.get('dispatch')" in inspect.getsource(game)
    # Smart Bomb cannot be thrown in a gate (client ttip_inactive_smb_galaxy_gate)
    assert CIT.gate_map(51) and CIT.gate_map(300) and not CIT.gate_map(1)
    pr = new_profile('smb', 51)
    real_has = CIT.EX.has
    CIT.EX.has = lambda p, k: k == 'smart_bomb' or real_has(p, k)
    try:
        st = CIT.menu_status(pr, CIT.S['smart_bomb']['menu'], {})
        assert not st['available'] and st['toolTipSlotBar']['commandList'][0]['baseKey'] == 'ttip_inactive_smb_galaxy_gate'
    finally:
        CIT.EX.has = real_has
    # LoW: filled by hitting the relay, after the first relay a healing zone opens in the middle; the Vagrants are the wiki's 14
    L = LOW.L
    assert sum(n for t, n in L['waves'] if t == '94') + L['role']['count'] * L['role']['defense'][1] + L['escort'][1] == 14
    pr = new_profile('low', LOW.MAP)
    w = world(pr, LOW.MAP)
    low = LOW.Low(w)
    assert w.asset_targets is low
    low.save(stage='role', role=0)
    low.place_relay(time.time())
    rid = low.relay['uid']
    assert w.asset_at(rid) == (low.relay['x'], low.relay['y'])
    i = len(SENT)
    w.select({'targetId': rid})
    assert since(i, 'AssetInfoCommand')[0]['maxHitpoints'] == L['role']['damage']
    half = L['role']['damage'] // 2
    msgs = low.asset_hit(rid, half)
    send(msgs)
    assert msgs[0][1]['hitpointsNow'] == half and low.st['role'] == 0
    low.asset_hit(rid, half)
    assert low.st['role'] == 1 and low.relay['uid'] != rid
    w.hero = world_module.Mover(w.map_w // 2, w.map_h // 2)
    pr.set_hull(hp=1)
    low.heal_next = 0
    low.heal_tick(time.time())                                  # HQ zone: a fixed health per second even without a repair robot
    assert pr.d['ship']['hitPoints'] == min(pr.d['ship']['hitMax'], 1 + L['role']['center']['heal_hp_per_sec'])
    w.hero = world_module.Mover(300, 300)
    pr.set_hull(hp=1)
    low.heal_next = 0
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 1                       # no healing outside the zone
    print('gates: sub-wave counter, Kappa/Kuiper rewards, Beta Streuner, Sandstorm Pusat, the gate aliens\' rockets, by-multiplier '
          'parts, energy discount, Schism, Dispatch, Smart Bomb; LoW relay')


# ------------------------------------------------------------------ sourced adaptation values (report MEK section E)
def sourced_values():
    import skylab as SKY, technology as TECH
    T, S = world_module.CFG['types'], world_module.COMBAT
    # the speeds in the recording; gate and event aliens are copies of npc.json
    assert (T['84']['speed'], T['71']['speed'], T['153']['speed']) == (172, 242, 212)

    def rows(o):
        if isinstance(o, dict):
            if 'speed' in o and str(o.get('type')) in ('84', '71'):
                yield str(o['type']), o['speed']
            for v in o.values():
                yield from rows(v)
        elif isinstance(o, list):
            for v in o:
                yield from rows(v)
    for f in ('gates', 'extra_events', 'event_gates'):
        got = set(rows(load(f)))
        assert ('84', 172) in got and ('71', 242) in got and not got & {('84', 200), ('71', 260)}, (f, got)
    assert S['sight_range'] == S['view_drop'] == 1800
    # hit per rocket (wikiwiki); special ammunition base
    pr = new_profile('source', 2)
    w = world(pr, 2)
    for r, h in (('ammunition_rocket_r-310', 0.7), ('ammunition_rocket_plt-2026', 0.8), ('ammunition_rocket_plt-2021', 0.9),
                 ('ammunition_rocket_plt-3030', 0.65), ('ammunition_rocket_bdr-1211', 1.0), ('ammunition_specialammo_dcr-250', 0.8)):
        assert abs(w.rocket_hit(r) - h) < 1e-9, (r, w.rocket_hit(r))
    # a mine is set up in 5 s, SLM-01 in 1 s
    now = time.time()
    for loot, sec in (('ammunition_mine_acm-01', 5), ('ammunition_mine_slm-01', 1)):
        pr.add_ammo(loot, 1)
        pr.d.setdefault(CIT.TIMERS, {})[str(CIT.item_cooldown(loot)[0])] = [0, 0]
        w.hero = world_module.Mover(w.hero.pos(now)[0] + 500, w.hero.pos(now)[1])
        w.items.place_mine(loot, now)
        m = next(m for m in w.items.mines.values() if m['loot'] == loot)
        assert abs(m['armed_at'] - now - sec) < 1e-6, (loot, m)
    assert CIT.S['emp']['daze_sec'] == 3
    # technology: Burning Trail 10 s (a charge every 2 s: at most 5 x 40,000), ECB 6 s, Precision Targeter 15 min / cooldown 5 min
    for item, duration, cd in (('tech_burning-trail', 10, 120), ('tech_explosive-charging-blob', 6, 120), ('tech_precision-targeter', 900, 300)):
        TECH.add(pr, item, 1)
        assert w.tech.activate(item, now), item
        st = TECH.state(pr)[item]
        assert abs(st['end_time'] - now - duration) < 1e-6 and abs(st['ready'] - st['end_time'] - cd) < 1e-6, (item, st)
    for _ in range(10):
        w.tech.second('tech_burning-trail', TECH.ITEMS['tech_burning-trail'], now)
    assert len(w.tech.charges) == 5
    # Skylab transport 7.2 s per ore (Premium 3.6: everyone is Premium in single player)
    skylab = SKY.Skylab(pr, log=lambda s: None)
    assert pr.premium and skylab.transport_time({'1': 400, '2': 100}) == 1800
    # Ufonit: fandom reward and speed
    u = load('pve_modes')['kinds']['pm_ufonit']
    assert u['reward'] == {'ep': 6400, 'honor': 32, 'credits': 12800, 'uridium': 32} and u['speed'] == 300 and '_adaptation' not in u
    print('sourced values: alien speeds, view, rocket hit, mine setup, EMP, Burning Trail, ECB, Precision Targeter, Skylab '
          'transport, Ufonit')


def main():
    world_module.HIT_WINDOW = 0                     # each hit goes alone here (merging frequent damage: test_reports_20261104)
    laser_values()
    premium_boosters()
    skill_formation()
    ship_passives()
    ship_abilities()
    pet_drones()
    gates()
    sourced_values()
    print('OK')


if __name__ == '__main__':
    main()
