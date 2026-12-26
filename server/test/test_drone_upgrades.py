"""Drone levels, Assembly upgrades and the Pilot Bio in the ship's laser damage and maximum shield (without a client).
Expected values: per-item multipliers of the official tables: drone level +2% damage / +4% shield, Assembly +0.5% / +1% per level (Flax shield
+0.4%; board-de topic 123239, May 2026), and the charts' stacking: levels x Pilot Bio x boosters (board-en topics 888, 889).

Usage: python -I test_drone_upgrades.py
"""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
TMP = tempfile.mkdtemp(prefix='oo_drone_upgrades_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import booster as BOOSTER     # noqa: E402
import shop as SHP            # noqa: E402
import upgrades as UPG        # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

LF4, B02 = 'equipment_weapon_laser_lf-4', 'equipment_generator_shield_sg3n-b02'       # both up to level 20
DRONES = ('drone_flax', 'drone_iris', 'drone_apis', 'drone_zeus')


def session():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'p.json'))
    s = SHP.Shop(pr, game.TEMPLATE.replies, lambda x: None)
    w = world.World(pr, lambda *a, **k: None, lambda x: None, 1, None)
    return pr, s, w


def equip(pr, loot, drone=None, level=6, upgrade=15, item_level=19):
    """Only this item, on the ship or on one drone. The stored levels start at 0 (shown as 1)."""
    iid = pr.new_item(loot)
    pr.d.setdefault('upgrade_level', {})[str(iid)] = item_level
    cfg = pr.config()
    cfg['laser'], cfg['generators'] = [], []
    pr.d['drones'] = []
    pr.drone_config().clear()
    if drone:
        pr.d['drones'] = [dict(uid=1, lootId=drone, level=level, points=0, upgrade=upgrade)]
        pr.drone_config()['1'] = [iid]
    else:
        cfg['laser' if loot == LF4 else 'generators'] = [iid]
    pr.sync_equipment()


def damage(w, pvp=False):
    return w.laser_damage('ammunition_laser_lcb-10', pvp=pvp)[0]


def rates():
    for d in DRONES:
        assert abs(UPG.factor(d, 15, UPG.DRONE_DAMAGE) - 1.075) < 1e-9, d
        assert abs(UPG.factor(d, 15, UPG.DRONE_SHIELD) - (1.06 if d == 'drone_flax' else 1.15)) < 1e-9, d
    for g in ('a01', 'a02', 'b00', 'b01'):
        assert abs(UPG.factor('equipment_generator_shield_sg3n-' + g, 15, UPG.SHIELD) - 1.15) < 1e-9, g
    # the client's own data has the old rates: its windows get the applied ones at login
    lines = [f['message'] for _, f in UPG.client_overrides()]
    assert '0|OOU|bonus|drone_iris|DRONE_DAMAGE_UPGRADE|0.5' in lines and '0|OOU|bonus|drone_flax|DRONE_DAMAGE_UPGRADE|0.5' in lines, lines
    # a world's own value still wins
    UPG.BONUS['drone_iris'] = {UPG.DRONE_DAMAGE: 2.0}
    try:
        assert UPG.percent('drone_iris', UPG.DRONE_DAMAGE) == 2.0 and UPG.percent('drone_iris', UPG.DRONE_SHIELD) == 1.0
        assert '0|OOU|bonus|drone_iris|DRONE_DAMAGE_UPGRADE|2.0' in [f['message'] for _, f in UPG.client_overrides()]
    finally:
        del UPG.BONUS['drone_iris']


def whole_ship():
    pr, s, w = session()
    shield = lambda: s.stats()['shield_max']
    world.ITEMS['damage_random'] = [1.0, 1.0]
    dmg, shd = world.ITEMS['lasers'][LF4]['damage'], SHP.ITEMS['shield_generators'][B02]['shield']
    pr.d['skills'] = {'level': {}, 'points': 0, 'converted': 0, 'resets': 0}
    pr.d['boosters'] = {}
    base_mods = pr.mods()
    assert not any(base_mods.get(k) for k in ('laser', 'npc', 'npc_laser', 'pvp_laser', 'pvp_damage', 'shield')), base_mods
    # (place, damage and shield multiplier of the levels, the same with the Pilot Bio and both boosters)
    table = [(None, 1.095, 1.19, 1.47168, 2.23125), ('drone_flax', 1.2948375, 1.51368, 1.7402616, 2.83815)]
    table += [(d, 1.2948375, 1.6422, 1.7402616, 3.079125) for d in DRONES[1:]]
    for full in (False, True):
        if full:
            pr.d['skills']['level'] = {'11': 5, '17': 5, '22a': 2, '22b': 3}
            for b in ('dmg-b01', 'dmg-b02', 'shd-b01', 'shd-b02'):
                BOOSTER.add(pr, 'booster_' + b)
        for place, d0, s0, d1, s1 in table:
            equip(pr, LF4, place)
            for pvp in (False, True):
                assert abs(damage(w, pvp) - dmg * (d1 if full else d0)) <= 1, (place, full, pvp, damage(w, pvp))
            equip(pr, B02, place)
            assert abs(shield() - shd * (s1 if full else s0)) <= 1, (place, full, shield())
    # each drone level with the skills off
    pr.d['skills']['level'], pr.d['boosters'] = {}, {}
    for level in range(1, 7):
        equip(pr, LF4, 'drone_iris', level, 0, 0)
        assert abs(damage(w) - dmg * (1 + 0.02 * (level - 1))) <= 1, level
        equip(pr, B02, 'drone_iris', level, 0, 0)
        assert abs(shield() - shd * (1 + 0.04 * (level - 1))) <= 1, level


def main():
    rates()
    whole_ship()
    print('OK: Assembly rates per drone and generator, client overrides, ship and drone multipliers with levels, Pilot Bio and boosters')


if __name__ == '__main__':
    main()
