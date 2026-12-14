"""Wiki audit BOX test (keyed booty boxes, Battle Pass Box, event boxes and packages; no client; the real profile
is not used):
- Red / Blue Box: the 15 P.E.T. designs of the current page (KUTULAR-1, 2, DRON_PET-11), the old pool is a local row;
- Epic packages (Prometheus, Empyrian, Prosperous: KUTULAR-13, 14, 15, DRON_PET-12): four packages x 0.025, when opened all of the parts,
  an owned part is skipped, a package of which everything is owned does not come out; local design rows share the design bucket (KUTULAR-39);
- single-row additions: Prime Coupon, Perseus (Travel Permit, XV02), Laurel (CC-C, Booster Package), Lucent Eostrana, Prosperous
  Blaze Phantom / Lava Berserker, Empyrian Borealis Mirage (KUTULAR-10, 11, 12, 14, 15, 16, MODULLER-19, EKIPMAN-11);
- Battle Pass Box: the Trial of Terrors, Hitac, Plutus, Immortal Union, Frozen Labyrinth, Mimesis Mutiny, Galactic Strife, Protegit
  columns, the new Astral Ascension and Space Cup (KUTULAR-3..9, MODULLER-17, 18, 72..86, EKIPMAN-10, 12, 23);
- event boxes: Chaos Omen 14 rows, Thanksgiving 20 rows and the Turkey Cargo Box look, the December gift box 15 rows,
  Luminium (BL maps, gate reward), Ice Box (Labyrinth Key), Empyrian Reward Package, Prosperous Package 8% (KUTULAR-18, 21, 22,
  23, 27, 31, 32, 33);
- generator helper (if present locally): package texts.
The messages sent are encoded and decoded with protocol.py.

Usage: python -I test_wiki_box.py
"""
import datetime, os, random, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
ROOT = os.path.join(SERVER, '..')
sys.path.insert(0, SERVER)
sys.path.append(HERE)        # for local_only
TMP = tempfile.mkdtemp(prefix='do_box_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import world as world_module                  # noqa: E402
import event_appearances as EG  # noqa: E402
import event_maps as EVT  # noqa: E402
import loot as LOOT          # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GT             # noqa: E402
import labyrinth as LB         # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402
import local_only             # noqa: E402

SET.configure(path=False)
K = LOOT.BOXES
BP = K['BATTLEPASS']['reward_event']
EV = CAL.EVENTS
SENT, LOCK = [], threading.Lock()


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def new_profile(name, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, factionId=1)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'] if st else 10000, y=st['posY'] if st else 6000)
    pr.d['ores'] = []
    pr.sync_cargo()
    pr.hint = lambda kind: []
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    m.gates.m = m
    return m


def world(pr, name):
    mid = next(m for m in range(1, 120) if H.name(m) == name)
    w = world_module.World(pr, send, lambda s: None, mid, None)
    w.hero = world_module.Mover(10000, 6000)
    w.grant = shop(pr).reward
    return w


def own(pr, loot):
    """Give the single reward to the profile (a ship design in the depot, P.E.T. and drone designs in the inventory)."""
    pr.add_resource(loot, 1) if loot.startswith('ship_') else pr.new_item(loot)


def row(rows, loot):
    return [r for r in rows if r[0] == loot]


def has(rows, loot, amount, weight):
    assert [loot, amount, weight] in [list(r) for r in rows], (loot, amount, weight)


class Rng:
    """Instead of random: picks the row with the target lootId (the package's part if it is a package), records the pool and weights."""
    def __init__(self, target=None):
        self.target, self.pool, self.weights = target, None, None

    def choices(self, pool, weights):
        self.pool, self.weights = list(pool), list(weights)
        hit = [r for r in pool if r[0] == self.target or r[0] == LOOT.PACKAGE and self.target in [p[0] for p in r[1]]]
        return [hit[0] if hit else pool[0]]

    def choice(self, rows):
        return rows[0]

    def randint(self, a, b):
        return a


# ------------------------------------------------------------------ Red / Blue Box and the design share
def red_blue():
    new = ['pet_designs_chimera-red', 'pet_designs_red', 'pet_designs_mirage-green', 'pet_designs_pet-goliath-x-sandstorm',
           'pet_designs_pet-spectrum-poison', 'pet_designs_pet-a-elite-poison', 'pet_designs_chimera-ocean', 'pet_designs_pet-spectrum-blaze']
    rare = ['pet_designs_chimera-argon', 'pet_designs_pet-diminisher-carbonite', 'pet_designs_pet-hammerclaw-poison',
            'pet_designs_pet-diminisher-phantasm']
    legend = [('pet_designs_pet-a-elite-dusklight', 1.02, 1.36), ('pet_designs_pet-diminisher-legend', 0.99, 1.32),
              ('pet_designs_mirage-legend', 0.99, 1.32)]
    for box, std, rar, leg in (('PIRATE_BOOTY_RED', 2.5, 1.75, 0), ('PIRATE_BOOTY_BLUE', 3.0, 3.0, 1)):
        rows = K[box]['reward']
        pets = [r for r in rows if r[0].startswith('pet_designs_')]
        assert [r[0] for r in pets] == new + rare + [l for l, *_ in legend], box           # the 15 designs of the current page
        assert all(r[1] == 1 for r in pets) and abs(sum(r[2] for r in rows) - 100) < 0.01, box
        assert [r[2] for r in pets[:8]] == [std] * 8 and [r[2] for r in pets[8:12]] == [rar] * 4, box
        assert [r[2] for r in pets[12:]] == [l[1 + leg] for l in legend], box
        assert not row(rows, 'pet_designs_pet-cyborg') and not row(rows, 'pet_designs_mirage-red')   # the old pool is not in the table
        assert len(K[box]['local']) == 32 and len({r[0] for r in K[box]['local']}) == 32, box          # the local rows do not collide
        assert not {r[0] for r in rows} & {r[0] for r in K[box]['local']}, box                        # there is no extra row in the table
        assert row(K[box]['local'], 'pet_designs_pet-cyborg') and row(K[box]['local'], 'pet_designs_mirage-red'), box   # the old pool
        assert abs(sum(r[2] for r in K[box]['local']) - 15.0) < 0.1 and all(r[2] == K[box]['local'][0][2] for r in K[box]['local'])
    assert EG.D['box_extra'].keys() == {'PIRATE_BOOTY_RED', 'PIRATE_BOOTY_BLUE'} and len(EG.D['box_extra']['PIRATE_BOOTY_RED']) == 15
    # Red's design in Blue too, the ones in the table are the 'table' path (not extra rows)
    for loot, x in EG.ITEMS.items():
        boxes = {y['box'] for y in x['paths'] if y['route'] == 'box'}
        if 'PIRATE_BOOTY_RED' in boxes:
            assert 'PIRATE_BOOTY_BLUE' in boxes, loot
    print('Red / Blue Box: ok (15 designs, weights, old pool local, no collision)')


def pay():
    """Local design rows share the design bucket with the table's designs; the chance of the other rows does not change (KUTULAR-39)."""
    pr = new_profile('pay')
    box = 'PIRATE_BOOTY_RED'
    rows = K[box]['reward']
    nd = sum(r[2] for r in rows if not LOOT.design(r))
    wd = sum(r[2] for r in rows if LOOT.design(r))
    rng = Rng('ammunition_laser_mcb-25')
    assert LOOT.pick_all(pr, box, rng) == [('ammunition_laser_mcb-25', 30000)]
    assert len(rng.pool) == len(rows) + 32
    assert abs(sum(w for r, w in zip(rng.pool, rng.weights) if not LOOT.design(r)) - nd) < 1e-9            # the other rows as they are
    assert abs(sum(w for r, w in zip(rng.pool, rng.weights) if LOOT.design(r)) - wd) < 1e-9               # the bucket total as in the wiki
    loc = [w for r, w in zip(rng.pool, rng.weights) if r in K[box]['local']]
    assert abs(sum(loc) - wd * 15.0 / (wd + 15.0)) < 0.01                                                 # local share = W_l / (W_l + W_d)
    # an owned table design is not drawn, the bucket is recalculated; an owned local row is not in the pool
    own(pr, 'pet_designs_chimera-red')
    own(pr, 'pet_designs_pet-cyborg')
    rng = Rng('ammunition_laser_mcb-25')
    LOOT.pick_all(pr, box, rng)
    assert not row(rng.pool, 'pet_designs_chimera-red') and not row(rng.pool, 'pet_designs_pet-cyborg')
    wd2 = sum(r[2] for r in rows if LOOT.design(r)) - 2.5
    assert abs(sum(w for r, w in zip(rng.pool, rng.weights) if LOOT.design(r)) - wd2) < 1e-9
    # if a local row is drawn (loot, 1)
    assert LOOT.pick_all(pr, box, Rng('pet_designs_pet-pusat-ocean')) == [('pet_designs_pet-pusat-ocean', 1)]
    assert LOOT.pick(pr, box, Rng('pet_designs_pet-pusat-ocean')) == ('pet_designs_pet-pusat-ocean', 1)
    # Obsidian: the look paths are local rows (the ones that are not 'table'), the ones in the table are not extras
    for loot, y in EG.paths('box'):
        assert bool(row(K[y['box']]['local'], loot)) == (not y.get('table')), (loot, y)
    print('design share: ok (bucket total constant, the other rows do not change, an owned one does not come out)')


# ------------------------------------------------------------------ Epic packages
def packages():
    for box, n in (('PROMETHEUS_BOOTY_BOX', 38),     # + 2 Prometheus designs (1.1.119)
                    ('EMPYRIAN_BOOTY_BOX', 36), ('PROSPEROUS_BOOTY_BOX', 42)):
        rows = K[box]['reward']
        pk = [r for r in rows if r[0] == LOOT.PACKAGE]
        assert len(rows) == n and len(pk) == 4 and all(r[2] == 0.025 for r in pk), box           # package group 0.1%, each 25%
        assert all(len(r[1]) >= 3 and all(LOOT.unique(l) and isinstance(c, int) for l, c in r[1]) for r in pk), box
        assert abs(sum(r[2] for r in rows) - {'PROMETHEUS_BOOTY_BOX': 99.9, 'EMPYRIAN_BOOTY_BOX': 100.0,
                                                'PROSPEROUS_BOOTY_BOX': 100.4}[box]) < 0.01, box
    prom = [r[1] for r in K['PROMETHEUS_BOOTY_BOX']['reward'] if r[0] == LOOT.PACKAGE]
    assert prom[0] == [['ship_spectrum_design_spectrum-inferno', 1], ['pet_designs_pet-hammerclaw-inferno', 1], ['drone_designs_drone-inferno', 2]]
    assert prom[3][3] == ['drone_designs_drone-goliath-x-lava', 1]
    emp = [r[1] for r in K['EMPYRIAN_BOOTY_BOX']['reward'] if r[0] == LOOT.PACKAGE]
    assert ['ship_spectrum_design_spectrum-lava', 1] in emp[3] and ['pet_designs_pet-cyborg-carbonite', 1] in emp[2]  # FAQ 130486 (November 2026)
    pro = [r[1] for r in K['PROSPEROUS_BOOTY_BOX']['reward'] if r[0] == LOOT.PACKAGE]
    assert [l for l, c in pro[3]] == ['drone_designs_skull-red', 'drone_designs_reaper-red', 'drone_designs_drone-spectrum-blaze']
    # DRON_PET-12 / KUTULAR-14, 15: single rows
    has(K['PROSPEROUS_BOOTY_BOX']['reward'], 'drone_designs_phantom-red', 1, 3.24)
    has(K['PROSPEROUS_BOOTY_BOX']['reward'], 'ship_berserker_design_berserker-lava', 1, 2.4)
    has(K['EMPYRIAN_BOOTY_BOX']['reward'], 'pet_designs_mirage-green', 1, 2.808)
    has(K['LUCENT_ALIEN_EGG_BOOTY_BOX']['reward'], 'drone_designs_drone-champion-eostrana', 1, 0.5)
    # engine: when a package comes out all of the parts, an owned part is skipped
    pr = new_profile('package')
    parts = K['PROMETHEUS_BOOTY_BOX']['reward']
    first = next(r[1] for r in parts if r[0] == LOOT.PACKAGE)
    got = LOOT.pick_all(pr, 'PROMETHEUS_BOOTY_BOX', Rng(first[0][0]))
    assert got == [tuple(p) for p in first], got                                 # ship + P.E.T. + 2 drone designs together
    own(pr, first[0][0])
    got = LOOT.pick_all(pr, 'PROMETHEUS_BOOTY_BOX', Rng(first[0][0]))
    assert got == [tuple(p) for p in first[1:]], got                             # an owned ship design is skipped
    for l, c in first:
        if not LOOT.owned(pr, l):
            own(pr, l)
    rng = Rng(first[0][0])
    got = LOOT.pick_all(pr, 'PROMETHEUS_BOOTY_BOX', rng)
    assert not [r for r in rng.pool if r[0] == LOOT.PACKAGE and r[1] == first], 'a package of which everything is owned does not come out'
    assert not any(l == first[0][0] for l, c in got)
    print('Epic packages: ok (4 packages x 0.025, all together, an owned one is skipped, does not come out if all are owned)')


def opening():
    """Opening a keyed box's package: all the parts are given by the shop's reward function (world.finish_booty)."""
    CAL.configure(['x', '--event=none,prometheus'])
    pr = new_profile('opening')
    w = world(pr, '1-2')
    box = K['PROMETHEUS_BOOTY_BOX']
    pkg = next(r for r in box['reward'] if r[0] == LOOT.PACKAGE)
    old = box['reward'], box['local']
    box['reward'], box['local'] = [pkg], []
    try:
        pr.add_resource(box['key'], 1)
        with w.lock:
            w.spawn_booty('PROMETHEUS_BOOTY_BOX')
            h, b = next((h, b) for h, b in w.boxes.items() if b['tip'] == 'PROMETHEUS_BOOTY_BOX')
            w.hero = world_module.Mover(b['x'], b['y'])
            assert w.open_booty(h, b)
            w.opening['end_time'] = 0
            w.booty_tick(time.time())
        assert h not in w.boxes and pr.resource(box['key']) == 0
        assert all(LOOT.owned(pr, l) for l, c in pkg[1]), [l for l, c in pkg[1] if not LOOT.owned(pr, l)]
    finally:
        box['reward'], box['local'] = old
        CAL.configure(['x', '--event=none'])
    print('package opening: ok (key spent, ship + P.E.T. + drone designs given)')


# ------------------------------------------------------------------ single-row additions
def single_row():
    has(K['ASTRAL_PRIME_BOOTY_BOX']['reward'], 'resource_collectable_quickcoupon', 1, 1)                 # Prime Coupon (KUTULAR-10)
    perseus = K['PERSEUS_BLESSING_BOOTY_BOX']['reward']
    assert len(perseus) == 42 and abs(sum(r[2] for r in perseus) - 122.4) < 0.01      # + the forum's Permit Plus and 'other items' (7 x 2)
    has(perseus, 'resource_key_access-dse', 1, 2)                                                         # Travel Permit (KUTULAR-11)
    for m in ('dmg', 'spc', 'hp', 'shd'):
        has(perseus, 'equipment_shipupgrade_%s-xv02' % m, 1, 2)                                           # XHV02 = XV02 (MODULLER-19, EKIPMAN-11)
    laurel = K['LAUREL_BOX']['reward']
    has(laurel, 'ammunition_laser_spacecup_group-c', 1000, 10)                                            # CC-C (KUTULAR-12)
    has(laurel, 'booster_dmg-b01', 10, 1.5)                                                               # Booster Package (10 hours, adaptation)
    print('single-row additions: ok (Prime Coupon, Perseus, Laurel)')


# ------------------------------------------------------------------ Battle Pass Box
def battle_pass():
    assert set(BP) == {'galactic_strife', 'halloween', 'hitac', 'immortal_union', 'labyrinth', 'mimesis_mutiny', 'plutus', 'protegit',
                       'world_boss', 'astral_ascension', 'spacecup'}
    assert set(K['BATTLEPASS']['calendar']) == set(BP)
    tot = lambda ev: round(sum(r[2] for r in BP[ev]), 3)
    # Trial of Terrors (KUTULAR-3, EKIPMAN-12): board-en FAQ 130444, two emotes and two sprays 1.20 each (were 1.25: total 100.2)
    h = BP['halloween']
    assert len(h) == 27 and tot('halloween') == 100.0
    has(h, 'ammunition_laser_spacecup_group-a', 1000, 5)                                                   # "CC-A" (wiki: icon CC-C, id unclear)
    has(h, 'ammunition_specialammo_emote_alien-cry', 20, 0.5)
    has(h, 'resource_booty-key', 5, 16.55)
    has(h, 'equipment_weapon_laser_am-l', 1, 0.15)
    has(h, 'equipment_weapon_laser_pr-l', 1, 0.15)
    for m in ('dmg', 'spc', 'hp', 'shd'):
        has(h, 'equipment_shipupgrade_%s-xv03' % m, 1, 0.5)
        has(h, 'equipment_shipupgrade_%s-zpvp02' % m, 1, 1)
        assert not row(h, 'equipment_shipupgrade_%s-xh01' % m)                                             # the rows left over from the old table are gone
    # Hitac Assault (KUTULAR-4, MODULLER-72): wiki 100.0 + DMG-A01 0.4 (adaptation)
    t = BP['hitac']
    assert len(t) == 23 and tot('hitac') == 100.4
    has(t, 'ammunition_laser_spacecup_group-c', 1000, 8)
    has(t, 'equipment_weapon_laser_lf-5-mf', 1, 0.1)
    for s in ('solaris', 'citadel', 'solace'):
        has(t, 'ship_%s-plus_design_%s-plus-epion' % (s, s), 1, 1)
    has(t, 'equipment_shipupgrade_dmg-a01', 1, 0.4)
    # Gauntlet of Plutus (KUTULAR-5, MODULLER-77..79)
    has(BP['plutus'], 'equipment_lens_gl-chron', 1, 0.15)
    for loot in ('dmg-nos01', 'shd-sen01', 'spc-tar01'):
        has(BP['plutus'], 'equipment_shipupgrade_' + loot, 1, 0.4)
    # Immortal Union (KUTULAR-6, MODULLER-80)
    has(BP['immortal_union'], 'ammunition_specialammo_emote_alien-cry', 20, 0.5)
    has(BP['immortal_union'], 'ammunition_specialammo_spray_ko', 20, 0.5)
    has(BP['immortal_union'], 'equipment_shipupgrade_dmg-sdz01', 1, 0.4)
    # Frozen Labyrinth (KUTULAR-7, MODULLER-18, 86)
    has(BP['labyrinth'], 'equipment_shipupgrade_hp-xu02', 1, 1)
    has(BP['labyrinth'], 'equipment_shipupgrade_hp-xu03', 1, 1)
    assert not [r for r in BP['labyrinth'] if r[0].endswith('-xw01')]                  # official forum (winter FAQ): XW01 is not in the box (it is in the shop)
    has(BP['labyrinth'], 'ship_citadel-plus_design_citadel-plus-frost', 1, 0.5)          # forum: Citadel Plus Frost 0.5%
    # Mimesis Mutiny (EKIPMAN-10), Galactic Strife (MODULLER-73..76), Protegit (MODULLER-81, 82)
    has(BP['mimesis_mutiny'], 'equipment_generator_shield_fs-04', 1, 0.25)
    for loot in ('dmg-gp01', 'dmg-kd01', 'hp-d01', 'spc-vp01'):
        has(BP['galactic_strife'], 'equipment_shipupgrade_' + loot, 1, 0.4)
    for loot in ('dmg-st01', 'shd-gol01'):
        has(BP['protegit'], 'equipment_shipupgrade_' + loot, 1, 0.4)
    # new events (ETK1 handover: KUTULAR-8, 9, MODULLER-17, EKIPMAN-23)
    a = BP['astral_ascension']
    assert len(a) == 24 and tot('astral_ascension') == 100.0                              # forum: Mucosum 5%, Astral Pusat Plus 1%
    has(a, 'resource_collectable_mucosum', 100, 5.0)
    has(a, 'ship_pusat-plus_design_pusat-plus-astral', 1, 1.0)
    has(a, 'ammunition_laser_ucb-100', 500, 5)
    has(a, 'ammunition_laser_spacecup_group-c', 1000, 5)
    has(a, 'resource_collectable_polychromium', 100, 6.8)
    for m in ('dmg', 'spc', 'hp', 'shd'):
        has(a, 'equipment_shipupgrade_%s-xa01' % m, 1, 1.25)
    s = BP['spacecup']
    assert len(s) == 24 and tot('spacecup') == 100.0
    has(s, 'ammunition_laser_a-bl', 800, 15)
    has(s, 'resource_collectable_scrapium', 50, 6.7)
    has(s, 'resource_collectable_scrapium', 70, 5.5)
    assert len([r for r in s if r[0].startswith('ammunition_laser_spacecup_group-')]) == 8
    for m in ('dmg', 'spc', 'hp', 'shd'):
        has(s, 'equipment_shipupgrade_%s-xof02' % m, 1, 1.2)
    for c in ('firestar', 'starscream', 'celestial', 'maelstrom', 'sunstorm'):
        has(s, 'ship_cyborg_design_cyborg-' + c, 1, 0.4)
    assert EV['astral_ascension']['periods'] == [['09-01', '09-10']] and EV['spacecup']['periods'] == [['12-01', '12-14']]
    pr = new_profile('bp')
    CAL.configure(['x', '--event=none,spacecup'])
    try:
        assert LOOT.box_event('BATTLEPASS') == 'spacecup'
        assert LOOT.pick(pr, 'BATTLEPASS', Rng('ammunition_laser_a-bl')) == ('ammunition_laser_a-bl', 800)
    finally:
        CAL.configure(['x', '--event=none'])
    ts = lambda *a: datetime.datetime(*a).timestamp()
    CAL.configure(['x'])
    try:
        assert LOOT.box_event('BATTLEPASS', ts(2026, 9, 2, 12)) == 'astral_ascension' and LOOT.box_event('BATTLEPASS', ts(2026, 12, 2, 12)) == 'spacecup'
    finally:
        CAL.configure(['x', '--event=none'])
    print('Battle Pass Box: ok (11 columns, Astral Ascension and Space Cup, module and emote rows)')


# ------------------------------------------------------------------ event boxes
def event_boxes():
    def box(ev, kind):
        specs = [s for s in EV[ev].get('map_extra', []) if any(b['type'] == kind for b in s.get('boxes', []))]
        return next(b for s in specs for b in s['boxes'] if b['type'] == kind)

    chaos = box('chaos_omen', 'SOLAR_CLASH')                                                               # KUTULAR-18
    assert len(chaos['contents']) == 14
    assert [r for r in chaos['contents'] if r[0] == 'resource_extra-energy'] == [['resource_extra-energy', [5, 9], 1]]
    assert not [r for r in chaos['contents'] if r[0] in ('ammunition_laser_lcb-10', 'ammunition_rocketlauncher_ubr-100',
                                                       'resource_booty-key', 'resource_logfile')]
    thanks = box('thanksgiving', 'SOLAR_CLASH')                                                            # KUTULAR-21
    ids = [r[0] for r in thanks['contents']]
    assert len(ids) == 20 and {'ammunition_specialammo_spray_turkeydinner', 'ammunition_specialammo_emote_like-turkey',
                               'ammunition_specialammo_emote_eat-turkey'} <= set(ids)
    gift = box('winter', 'GIFT_BOXES')                                                                        # KUTULAR-23
    plain = [r for r in gift['contents'] if not r[0].startswith(('ship_', 'pet_', 'drone_'))]               # +5 event looks (map path)
    assert len(plain) == 15 and ['ammunition_rocketlauncher_bdr1212', [4, 20], 1] in plain
    assert [r for r in gift['contents'] if r[0] == 'ammunition_specialammo_emp-01'] == [['ammunition_specialammo_emp-01', 1, 1]]
    assert not [r for r in gift['contents'] if r[0] == 'ammunition_laser_lcb-10']                            # not the Thanksgiving list
    # Thanksgiving: the ore boxes in the Turkey Cargo Box look (KUTULAR-22)
    spec = next(s for s in EV['thanksgiving']['map_extra'] if s.get('cargo_kind'))
    assert spec['cargo_kind'] == 'TURKEY_CARGO' and {'X-2', 'X-8', '4-1', '5-3'} <= set(spec['maps'])
    # Empyrian: Luminium (KUTULAR-27) on the BL maps and per gate; Reward Package (KUTULAR-32)
    em = EV['empyrian']
    lum = next(s for s in em['map_extra'] if s.get('box_drop'))
    assert {'BL-1', 'BL-2', 'BL-3', 'X-2', '4-5'} <= set(lum['maps']) and len(lum['box_drop']) == 48
    assert {lum['box_drop'][t]['type'] for t in ('213', '214', '217', '221', '225')} == {'LUMINIUM', 'LUMINIUM_2', 'LUMINIUM_4', 'LUMINIUM_5'}
    gates = {k: [(l, n) for ls in em['gate_reward'] if k in ls['gates'] and not ls.get('choice') for l, n, c in ls['items']]
             for k in ('alpha', 'beta', 'gamma')}
    assert gates == {'alpha': [('resource_booty-key-empyrian', 2), ('resource_collectable_luminium', 500)],
                     'beta': [('resource_booty-key-empyrian', 2), ('resource_collectable_luminium', 1800)],
                     'gamma': [('resource_booty-key-empyrian', 2), ('resource_collectable_luminium', 3000)]}, gates
    rp = next(s for s in em['gate_reward'] if s.get('choice'))
    assert rp['probability'] == 0.05 and rp['non_repeating'] and set(rp['gates']) == {'alpha', 'beta', 'gamma'}
    assert [(r[0].split('_design_')[1], r[2]) for r in rp['choice']] == [('berserker-inferno', 25), ('solace-inferno', 25), ('sentinel-inferno', 30),
                                                                         ('hecate-plus-empyrian', 15), ('orcus-empyrian', 5)]
    # Prosperous Package (KUTULAR-33)
    pb = next(s for s in EV['prosperous']['gate_reward'] if s.get('package'))
    assert pb['probability'] == 0.08 and pb['package'] == 'package_event_reward-prosperous-alphabetagamma-sub'
    assert [(r[0].split('_')[-1], r[1], r[2]) for r in pb['items']] == [('credits', 88888, 1.0), ('uridium', 8888, 0.8), ('extra-energy', 8, 0.008),
                                                                          ('indoctrineoil', 8, 0.008), ('indoctrine-accelerator', 8, 0.008),
                                                                          ('diametrion', 8, 0.008)]
    has(K['PROSPEROUS_BOOTY_BOX']['reward'], 'equipment_shipupgrade_dmg-ven01', 1, 0.4)                       # MODULLER-85
    # Ice Box (KUTULAR-31)
    ice = next(s for s in EV['labyrinth']['map_extra'] if any(b['type'] == 'ICY_BOX' for b in s.get('boxes', [])))
    b = ice['boxes'][0]
    assert ice['maps'] == [str(m) for m in range(430, 446)] and b['guaranteed'] == [['resource_key_access-flb', 1]] and len(b['contents']) == 16
    print('event boxes: ok (Chaos Omen 14, Thanksgiving 20, gift 15, Luminium BL and gate, Reward Package, Prosperous 8%, Ice Box)')


def gate_rewards():
    # Empyrian Reward Package: weighted choice, an owned one does not come out
    CAL.configure(['x', '--event=none,empyrian'])
    pr = new_profile('gate_emp')
    m = shop(pr)
    rp = next(s for s in CAL.gate_choices('beta') if s.get('non_repeating') and s['probability'] == 0.05)
    loots = [r[0] for r in rp['choice']]
    rnd = random.random
    random.random = lambda: 0.0
    try:
        seen = []
        for _ in range(5):
            got = [l for l in m.gates.finish('beta')[1]['chance'] if l in loots]
            assert len(got) == 1 and got[0] not in seen, (got, seen)
            seen.append(got[0])
        assert not [l for l in m.gates.finish('beta')[1]['chance'] if l in loots] and set(seen) == set(loots)
    finally:
        random.random = rnd
    # Prosperous Package: 8%, when it drops the items with their own probabilities; when it does not drop there are no 88,888 credits
    CAL.configure(['x', '--event=none,prosperous'])
    pr = new_profile('gate_pro')
    m = shop(pr)
    assert not [r for r in CAL.gate_rewards('alpha') if r[0] == 'currency_credits'] and len(CAL.gate_bundles('alpha')) == 1
    random.random = lambda: 0.99
    try:
        cr = pr.d['pilot']['credits']
        assert 'currency_credits' not in m.gates.finish('alpha')[1]['chance'] and pr.d['pilot']['credits'] < cr + 88888
        random.random = lambda: 0.0
        cr = pr.d['pilot']['credits']
        chance = m.gates.finish('alpha')[1]['chance']
        assert 'currency_credits' in chance and 'resource_collectable_diametrion' in chance and pr.d['pilot']['credits'] >= cr + 88888
    finally:
        random.random = rnd
        CAL.configure(['x', '--event=none'])
    # an unweighted choice stays equal (the GG Special Rewards Weekend rows have two elements)
    CAL.configure(['x', '--event=none,gg_weekend_1'])
    try:
        assert any(len(s['choice'][0]) == 2 for s in CAL.gate_choices('zeta'))
    finally:
        CAL.configure(['x', '--event=none'])
    print('gate rewards: ok (Empyrian Reward Package weighted and non-repeating, Prosperous Package 8%)')


# ------------------------------------------------------------------ Turkey Cargo Box and Ice Box
def cargo():
    pr = new_profile('cargo')
    assert 'TURKEY_CARGO' in world_module.CARGO_BOXES
    CAL.configure(['x', '--event=none'])
    w = world(pr, '1-2')
    assert w.event.cargo_kind() is None
    CAL.configure(['x', '--event=none,thanksgiving'])
    try:
        w = world(pr, '1-2')
        assert w.event.cargo_kind() == 'TURKEY_CARGO'
        n = w.spawn_npc_at('84', 10300, 6000)
        w.hit_npc(n.id, 10 ** 10, 1)
        for _, fn in list(w.timers):                      # the cargo box delay and reward
            fn()
        cargo = [b for b in w.boxes.values() if b['tip'] in world_module.CARGO_BOXES]
        assert cargo and all(b['tip'] == 'TURKEY_CARGO' for b in cargo), [b['tip'] for b in cargo]
        ore, c0 = next(iter(cargo[0]['contents'])), pr.ore_count(int(next(iter(cargo[0]['contents']))))
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'TURKEY_CARGO')
        w.take_box(h)                                     # the contents are collected like a normal cargo box
        assert h not in w.boxes and pr.ore_count(int(ore)) > c0
        CAL.configure(['x', '--event=none,halloween'])
        assert world(pr, '1-2').event.cargo_kind() is None                    # Halloween's CANDY_CARGO with its own logic
    finally:
        CAL.configure(['x', '--event=none'])
    print('Turkey Cargo Box: ok (TURKEY_CARGO throughout Thanksgiving, same contents, collected)')


def ice_box():
    pr = new_profile('ice')
    CAL.configure(['x', '--event=none,labyrinth'])
    try:
        spec = next(b for k, s in EVT.specs() if k == 'labyrinth' for b in s.get('boxes', []) if b['type'] == 'ICY_BOX')
        for _ in range(20):
            got = EVT.roll(spec)
            assert got[0] == ('resource_key_access-flb', 1) and len(got) == 2                      # 1 key in every box + one reward from the list
        assert EVT.MapEvents(types.SimpleNamespace(map_id=430)).here()[0][0] == 'labyrinth'
        w = world(pr, '1-2')
        h = w.drop_box('ICY_BOX', 10000, 6000, None, None)
        w.boxes[h]['event'] = spec
        i = len(SENT)
        k0 = LB.keys(pr)
        assert w.take_box(h) and h not in w.boxes
        assert LB.keys(pr) == k0 + 1 and pr.resource('resource_key_access-flb') == 0               # the counter in the profile, not the resource depot
        assert [f for n, f in SENT[i:] if n == 'FrozenLabyrinthKeyInfoCommand'][-1]['labyrinthKeys'] == k0 + 1
        # the key an alien drops goes the same way (labyrinth.on_kill -> add_keys)
        assert LB.add_keys(pr, 3)[0] == ('FrozenLabyrinthKeyInfoCommand', {'labyrinthKeys': k0 + 4}) and LB.keys(pr) == k0 + 4
    finally:
        CAL.configure(['x', '--event=none'])
    print('Ice Box: ok (maps 430..445, 1 Labyrinth Key per box to the profile counter)')


def bl_luminium():
    CAL.configure(['x', '--event=none,empyrian'])
    try:
        for name in ('BL-1', 'BL-3', '1-5', '4-3'):
            mid = next(m for m in range(1, 400) if H.name(m) == name)
            e = EVT.MapEvents(types.SimpleNamespace(map_id=mid))
            assert any(k == 'empyrian' and s.get('box_drop') for k, s in e.here()), name
        mid = next(m for m in range(1, 400) if H.name(m) == '1-1')
        assert not [1 for k, s in EVT.MapEvents(types.SimpleNamespace(map_id=mid)).here() if s.get('box_drop')]
    finally:
        CAL.configure(['x', '--event=none'])
    print("Luminium: ok (drops on BL-1..3 with X-2..X-8 and 4-X maps, not on X-1)")


# ------------------------------------------------------------------ generator helper
def generator():
    # tools/ is local-only (not in the repository)
    if local_only.missing('tools/item_names.py'):
        print('generator helper: skipped (tools/ is not in the repository)')
        return
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import item_names as IN
    c = IN.ItemResolver(ROOT)
    assert c.package('Package: Argon Venom Ship Design + Argon Berserker P.E.T. Design + Argon Enigma Drone Design') == \
        [['ship_venom_design_venom-argon', 1], ['pet_designs_pet-berserker-argon', 1], ['drone_designs_enigma-argon', 1]]
    assert c('Blaze Phantom Drone Design') == 'drone_designs_phantom-red' and c('Eostrana Drone Design') == 'drone_designs_drone-champion-eostrana'
    assert c('Turkey Spray') == 'ammunition_specialammo_spray_turkeydinner' and c('BDR-1212') == 'ammunition_rocketlauncher_bdr1212'
    print('generator helper: ok (package text, new mappings)')


def main():
    red_blue()
    pay()
    packages()
    opening()
    single_row()
    battle_pass()
    event_boxes()
    gate_rewards()
    cargo()
    ice_box()
    bl_luminium()
    generator()
    print('OK: wiki audit BOX (Red / Blue, design share, Epic packages, single rows, Battle Pass Box, event boxes, gate '
          'rewards, Turkey Cargo Box, Ice Box, Luminium)')
    sys.stdout.flush()
    os._exit(0)


if __name__ == '__main__':
    main()
