"""Ship designs, drone designs and formations in the laser damage, maximum shield and HP (without a client).
Expected values: the official laser and shield charts (board-en topics 888, 889), the drone design FAQ (board-de topic 123536, October 2026),
the ship FAQ (board-de topic 123274, May 2026) and its Centurion table (attachment 6882).

Usage: python -I test_design_bonuses.py
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_drone_upgrades as T   # noqa: E402
import booster as BOOSTER         # noqa: E402
import map_links as H             # noqa: E402

LF4, B02, E = T.LF4, T.B02, T.SHP.ITEMS
FORMATIONS = {k: v['id'] for k, v in E['formations'].items() if isinstance(v, dict)}

# design -> (per drone, set bonus) of the official drone design FAQ. Lepus's "cannon" is the particle cannon (top, cannon_hit).
DRONE_DESIGNS = {
    'havoc': ({}, {'drone_laser': 0.10}),
    'hercules': ({}, {'hp': 0.20}),
    'spartan': ({'hp': 0.01, 'laser': 0.01}, {'hp': 0.05, 'shield': 0.10}),
    'hermes': ({'hp': 0.02, 'laser': 0.005}, {'cooldown': 0.10, 'rocket_cooldown': -0.10, 'mine_cooldown': -0.10, 'launcher_cooldown': -0.10}),
    'demon-silver': ({'rocket': 0.01}, {'rocket_cooldown': -0.05}),
    'demon-epic': ({'rocket': 0.01}, {'rocket_cooldown': -0.05}),
    'cerberus': ({'npc': 0.01}, {'evasion': 0.10, 'drone_laser': 0.05}),
    'cerberus-inferno': ({'npc': 0.015}, {'drone_laser': 0.08, 'hit': 0.10, 'cooldown': 0.10, 'rocket_cooldown': -0.10}),
    'artemis': ({'npc': 0.01}, {'hit': 0.10}),
    'archeron': ({'npc': 0.01}, {'shield': 0.10, 'cooldown': 0.08}),
    'lepus': ({'npc': 0.01, 'hp': 0.015}, {'top': 0.10, 'cannon_hit': 0.05})}

# the ships and designs with a permanent bonus
SHIPS = {
    'laser': {'diminisher': .05, 'venom': .05, 'cyborg': .10, 'g-enforcer': .05, 'g-referee': .05, 'g-champion': .05, 'g-surgeon': .06,
              'goliath-x': .02, 'v-lightning': .05, 'v-revenge': .05, 'a-elite': .05, 'c-elite': .05, 's-elite': .05, 'hecate': .07},
    'pvp_damage': {'g-peacemaker': .07, 'g-sovereign': .07, 'g-vanquisher': .07},
    'shield': {'solace': .10, 'sentinel': .10, 'spectrum': .25, 'mimesis': .10, 'g-bastion': .10, 'g-kick': .10, 'v-avenger': .10,
               'solace-plus': .15, 'spectrum-plus': .25, 'hecate': .10},
    'hp': {'g-saturn': .20, 'g-centaur': .10, 'hammerclaw': .25}}

# the Centurion table: series -> its positive value, then the negative sides of designs 1-10
D, S, HP, EV, SP, GEN, LAS, ROC = ({'laser': -.05, 'rocket': -.05}, {'shield': -.10}, {'hp': -.15}, {'evasion': -.05}, {'base_speed': -10},
                                   {'generators': -1}, {'laser_slots': -1}, {'rocket_slots': -1})
CENTURION = {
    'damage': (lambda n: {'laser': .08, 'rocket': .08} if n < 7 else {'laser': .12, 'rocket': .12},
               [[S], [HP], [SP], [EV], [GEN], [ROC], [HP, S], [S, SP], [EV, SP], [GEN, S]]),
    'shield': (lambda n: {'shield': .12 if n < 7 else .20}, [[D], [HP], [SP], [EV], [LAS], [ROC], [HP, D], [D, SP], [EV, SP], [LAS, D]]),
    'hp': (lambda n: {'hp': .15 if n < 7 else .35}, [[D], [S], [SP], [EV], [GEN], [ROC], [S, D], [D, SP], [EV, SP], [GEN, S]]),
    'speed': (lambda n: {'base_speed': 10 if n < 7 else 15}, [[S], [HP], [D], [EV], [LAS], [ROC], [HP, S], [S, D], [EV, D], [LAS, S]])}


def near(a, b):
    return abs(a - b) <= 1


def ship(pr, name, design=None):
    sid = str(pr.add_ship('ship_' + name))
    pr.d['active_ship'] = sid
    if design:
        pr.ship()['design'] = design


def clean(pr):
    pr.d['skills'] = {'level': {}, 'points': 0, 'converted': 0, 'resets': 0}
    pr.d['boosters'], pr.d['upgrades'], pr.d['formation'] = {}, {}, 0
    pr.d['position']['mapId'] = 16                          # 4-4: no home advantage


def boost(pr, *names):
    pr.d['boosters'] = {}
    for b in names:
        BOOSTER.add(pr, 'booster_' + b)


def wear(pr, design, n=None):
    for x in pr.d['drones'][:n]:
        pr.set_drone_design(x, 'design', pr.new_item('drone_designs_' + design))


def laser_chart(pr, w):
    """LF-4 with the chart's 6% laser upgrade (12 steps): 212 on the ship, 233 on a level 6 drone."""
    level = pr.d['skills']['level']
    for name, two, skill, want in (('goliath', 0, 0, 212), ('g-enforcer', 0, 0, 223), ('goliath', 1, 0, 254), ('g-enforcer', 1, 0, 267),
                                   ('goliath', 0, 1, 237), ('goliath', 1, 1, 285), ('g-enforcer', 1, 1, 299)):
        ship(pr, name)
        T.equip(pr, LF4, item_level=12)
        boost(pr, *(('dmg-b01', 'dmg-b02') if two else ()))
        for pvp, skills in ((False, {'11': 5}), (True, {'22a': 2, '22b': 3})):
            level.clear()
            level.update(skills if skill else {})
            assert near(T.damage(w, pvp), want), (name, two, skill, pvp, T.damage(w, pvp), want)
    level.clear()
    boost(pr)
    ship(pr, 'goliath')
    for upgrade, plain, havoc in ((0, 233, 254), (12, 247, 270)):                            # the drone without and with its own upgrade
        pr.ship().pop('drone_design', None)
        T.equip(pr, LF4, 'drone_iris', 6, upgrade, 12)
        assert near(T.damage(w), plain), (upgrade, T.damage(w))
        wear(pr, 'havoc')
        assert near(T.damage(w), havoc), (upgrade, T.damage(w))


def shield_chart(pr, s):
    """SG3N-B02 with the chart's 15% upgrade: 11,500 on the ship, 13,800 on a level 6 drone."""
    shield = lambda: s.stats()['shield_max']
    for name, two, want in (('goliath', 0, 11500), ('sentinel', 0, 12650), ('goliath', 1, 17250), ('sentinel', 1, 18975)):
        ship(pr, name)
        T.equip(pr, B02, item_level=15)
        boost(pr, *(('shd-b01', 'shd-b02') if two else ()))
        assert near(shield(), want), (name, two, shield(), want)
    boost(pr)
    ship(pr, 'goliath')
    for upgrade, plain, hercules in ((0, 13800, 15870), (15, 15870, 18251)):
        pr.ship().pop('drone_design', None)
        T.equip(pr, B02, 'drone_iris', 6, upgrade, 15)
        assert near(shield(), plain), (upgrade, shield())
        wear(pr, 'hercules')
        assert near(shield(), hercules), (upgrade, shield())
        x = s.drone_config_msg(pr.active_config, True)['setDroneEquipment'][0]               # the hangar shows the same
        assert near(11500 * (1 + x['shieldEffect'] / 100), hercules), x


def leonov(pr, s, w):
    """At home the lasers and generators on the ship count double, those on the drones do not."""
    pr.d['pilot']['factionId'] = 1
    maps = [next(m for m in range(1, 40) if H.company(m) == c and H.map_class(m) == 'X-1') for c in (1, 2)]
    ship(pr, 'leonov')
    for place, k in ((None, 2), ('drone_iris', 1)):
        got = []
        for m in maps:
            pr.d['position']['mapId'] = m
            T.equip(pr, LF4, place)
            hit = T.damage(w)
            friend = w.laser_damage('ammunition_laser_lcb-10', pvp=True, ev=False)[0]
            T.equip(pr, B02, place)
            got.append((hit, s.stats()['shield_max'], friend))
        (hit, shd, friend), away = got
        assert near(hit, k * away[0]) and near(shd, k * away[1]) and friend == away[2], (place, got)
    pr.d['position']['mapId'] = 16


def drone_designs(pr, s, w):
    """Every drone design with a bonus: per drone, and the set bonus only with all ten."""
    table = {k[len('drone_designs_'):]: v for k, v in E['drone_designs'].items() if v.get('per_drone') or v.get('set_bonus') or v.get('drone_shield')}
    assert set(table) == set(DRONE_DESIGNS), set(table) ^ set(DRONE_DESIGNS)
    assert {k: v['drone_shield'] for k, v in table.items() if v.get('drone_shield')} == {'hercules': 0.15}
    ship(pr, 'goliath')
    iid = {}
    for loot in (LF4, B02):
        iid[loot] = [pr.new_item(loot) for _ in range(10)]

    def ten(design, n):
        pr.config().update(laser=[], generators=[])
        pr.d['drones'] = [dict(uid=k + 1, lootId='drone_iris', level=6, points=0, upgrade=0) for k in range(10)]
        pr.drone_config().clear()
        pr.ship().pop('drone_design', None)
        for k in range(10):
            pr.drone_config()[str(k + 1)] = [iid[LF4][k], iid[B02][k]]
        if design:
            wear(pr, design, n)
        pr.sync_equipment()
        st = s.stats()
        return T.damage(w), T.damage(w, True), st['shield_max'], st['hp_max']

    base = ten(None, 0)
    laser, gen, hp = E['lasers'][LF4]['damage'], E['shield_generators'][B02]['shield'], pr.ship_row()['hp']
    assert near(base[0], laser * 11) and near(base[2], gen * 12) and base[3] == hp, base
    for name, (per, full) in DRONE_DESIGNS.items():
        for n in (9, 10):
            want = {k: v * n for k, v in per.items()}
            for k, v in (full if n == 10 else {}).items():
                want[k] = want.get(k, 0) + v
            got = ten(name, n)
            mods = pr.design_mods()
            assert set(mods) == set(want) and all(abs(mods[k] - v) < 1e-9 for k, v in want.items()), (name, n, mods, want)
            g = lambda k: want.get(k, 0)
            drone = laser * 10 * (1.10 + g('drone_laser'))
            shield = gen * 12 * (1 + 0.15 * n / 10 * (name == 'hercules')) * (1 + g('shield'))
            for a, b in zip(got, (drone * (1 + g('laser') + g('npc')), drone * (1 + g('laser')), shield, hp * (1 + g('hp')))):
                assert near(a, b), (name, n, got, b)
    pr.ship().pop('drone_design', None)


def ship_designs(pr, s, w):
    """The ships' and designs' own bonus: values and effect on the damage, shield and HP."""
    for key, rows in SHIPS.items():
        for name, v in rows.items():
            ship(pr, name)
            assert abs(pr.ship_bonus()[key] - v) < 1e-9, (name, key, pr.ship_bonus())
            boost(pr, 'dmg-b01', 'shd-b01')
            T.equip(pr, LF4, item_level=0)
            hit = E['lasers'][LF4]['damage'] * 1.1
            if key in ('laser', 'pvp_damage'):
                assert near(T.damage(w, True), hit * (1 + v)) and near(T.damage(w), hit * (1 + v * (key == 'laser'))), (name, T.damage(w))
            T.equip(pr, B02, item_level=0)
            st = s.stats()
            if key == 'shield':
                assert near(st['shield_max'], E['shield_generators'][B02]['shield'] * (1 + BOOSTER.mods(pr)['shield']) * (1 + v)), (name, st)
            if key == 'hp':
                assert near(st['hp_max'], pr.ship_row()['hp'] * (1 + v)), (name, st)
    boost(pr)
    base = E['ships']['ship_centurion']
    for series, (plus, minus) in CENTURION.items():
        for n, sides in enumerate(minus, 1):
            want = {}
            for part in [plus(n)] + sides:
                for k, v in part.items():
                    want[k] = want.get(k, 0) + v
            ship(pr, 'centurion', 'ship_centurion_design_centurion-%s%d' % (series, n))
            row = pr.ship_row()
            got = dict(row.get('bonus', {}))
            for key, k in (('base_speed', 'base_speed'), ('generators', 'generators'), ('laser_slots', 'laser'), ('rocket_slots', 'rocket')):
                if row[k] != base[k]:
                    got[key] = row[k] - base[k]
            assert set(got) == set(want) and all(abs(got[k] - v) < 1e-9 for k, v in want.items()), (series, n, got, want)


def formations(pr, s, w):
    """A formation is a factor of its own as well: Drill +20%, and 3D X deals no damage to players whatever else is active."""
    ship(pr, 'g-enforcer')
    boost(pr, 'dmg-b01', 'dmg-b02', 'shd-b01', 'shd-b02')
    pr.d['skills']['level'].update({'11': 5, '22a': 2, '22b': 3, '17': 5})
    T.equip(pr, LF4, item_level=0)
    pr.d['formation'] = FORMATIONS['drone_formation_f-3d-dr']
    assert near(T.damage(w), 200 * 1.05 * 1.12 * 1.2 * 1.2) and near(T.damage(w, True), 200 * 1.05 * 1.12 * 1.2 * 1.2), T.damage(w)
    pr.d['formation'] = FORMATIONS['drone_formation_f-3d-x']
    assert T.damage(w, True) == 0 and near(T.damage(w), 200 * 1.05 * 1.12 * 1.2 * 1.05), (T.damage(w, True), T.damage(w))
    T.equip(pr, B02, item_level=0)
    pr.d['formation'] = FORMATIONS['drone_formation_f-3d-rg']
    assert near(s.stats()['shield_max'], 10000 * 1.25 * 1.5 * 1.85), s.stats()


def main():
    pr, s, w = T.session()
    T.world.ITEMS['damage_random'] = [1.0, 1.0]
    clean(pr)
    laser_chart(pr, w)
    shield_chart(pr, s)
    leonov(pr, s, w)
    drone_designs(pr, s, w)
    ship_designs(pr, s, w)
    formations(pr, s, w)
    print('OK: official laser and shield charts, Leonov at home, %d drone designs, ship and Centurion designs, formations' % len(DRONE_DESIGNS))


if __name__ == '__main__':
    main()
