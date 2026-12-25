"""Findings of the official Turkish forum (board-tr FAQ): ship abilities, caps, Leonov, Demon set, Amor/Psyche, group and PvP effects.
Findings: belgeler/forum_tr/karsilastirma/GEMI.md, GEMI2.md, DRON_PET.md, BAG2.md, BAG4.md; result belgeler/forum_tr/_uygulama/YETENEK_I.json.

Usage: python -I test_forum_skill.py
"""
import os, sys, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402
import ship_ability as SA         # noqa: E402
import shop as SHP               # noqa: E402
import player_combat as OS         # noqa: E402

E = SHP.ITEMS


def bounds():
    """Evasion and cooldown reduction at most 75%; the mixed Demon set; the Leonov home advantage under a separate key; Zephyr 200."""
    pr = T.new_profile('fy_limit')
    real = pr.design_mods
    pr.design_mods = lambda *a, **k: {'evasion': 0.9, 'cooldown': 0.9, 'rocket_cooldown': -0.9}
    m = pr.mods()
    assert m['evasion'] == 0.75 and m['cooldown'] == 0.75 and m['rocket_cooldown'] == -0.75
    pr.design_mods = real
    D = E['drone_designs']
    assert D['drone_designs_demon-silver']['set_group'] == D['drone_designs_demon-epic']['set_group'] == 'demon'
    hb = E['ships']['ship_leonov']['map_bonus']['bonus']
    assert hb['home_laser'] == hb['home_shield'] == 1.0 and hb['enemy_rocket'] == 1.0 and not {'laser', 'shield'} & set(hb)
    assert SA.ABILITIES['ability_zephyr_tbr']['effect']['triangle_blast']['radius'] == 200
    print('Evasion/cooldown 75% cap, Demon set, Leonov home keys, Zephyr 200: ok')


def two_players():
    """Solace/Aegis repair on a group member; Ripper damage on an enemy player; Amor/Psyche pairing; Hecate beam on the marker tower."""
    p1, p2 = T.new_profile('fy_a'), T.new_profile('fy_b')
    w1, s1 = T.world(p1)
    w2, s2 = T.world(p2)
    ns = types.SimpleNamespace(members=[w1, w2], mirror=lambda w, m: None)
    for w in (w1, w2):
        w.shared, w.running = ns, True
    w2.hero = type(w1.hero)(*w1.hero_pos())
    now = time.time()
    w1.is_group_member = lambda uid: uid == w2.hid
    assert w1.abilities.mates(now) == [w2]
    g = p2.d['ship']
    p2.set_hull(hp=1000)
    w1.abilities.heal_mates('ability_aegis_hp-repair', 'hp_repair', 6, now)
    assert g['hitPoints'] > 1000
    # Amor/Psyche
    p1.ship()['design'] = 'ship_cyborg_design_cyborg-amor'
    p2.ship()['design'] = 'ship_cyborg_design_cyborg-psyche'
    assert w1.pair_mods() == {'shield': 0.10, 'hp': 0.05}
    w1.is_group_member = lambda uid: False
    assert w1.pair_mods() == {} and w1.abilities.mates(now) == []
    # area damage on an enemy player (the attack rule counts as valid)
    real = OS.attack_error
    OS.attack_error = lambda a, b, n: []
    try:
        assert w1.abilities.foes(now, None, 500) == [w2]
        p2.set_hull(hp=100000, shield=0)
        OS._hit(w1, w2, now, 5000)
        assert g['hitPoints'] < 100000
    finally:
        OS.attack_error = real
    # Hecate: only on the marker tower (and on players)
    assert SA.HECATE_BEAM['ability_hecate_particle-beam']['first'] == 8050
    print('Group repair, Amor/Psyche, area damage on an enemy player, Hecate beam data: ok')


def tick_again():
    """Hyper Charge Shot and Incinerate Plus end when pressed again while active."""
    assert set(SA.REPEAT_END) == {'ability_retiarus-plus_chsp', 'ability_solaris-plus_incinerate-plus'}
    pr = T.new_profile('fy_tick')
    w, sent = T.world(pr)
    item = 'ability_solaris-plus_incinerate-plus'
    ended = []
    w.abilities.end_now = lambda i, now: ended.append(i)
    real = SA.ship_items, SA.is_active
    SA.ship_items, SA.is_active = (lambda p: [item]), (lambda p, i, now=None: True)
    try:
        assert w.abilities.activate(item) and ended == [item]
    finally:
        SA.ship_items, SA.is_active = real
    print('Early end when pressed again: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    bounds()
    two_players()
    tick_again()
    print('OK: forum ability findings')
    sys.stdout.flush()
    os._exit(0)
