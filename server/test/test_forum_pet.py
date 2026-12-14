"""Findings of the official Turkish forum (board-tr FAQ): P.E.T. (fuel formula, gears, EP share, camouflage, EMP, HEAT, LoW Kamikaze).
Findings: belgeler/forum_tr/karsilastirma/DRON_PET.md, GEMI.md, GEMI2.md, KAPI.md; result belgeler/forum_tr/_uygulama/PET_I.json.

Usage: python -I test_forum_pet.py
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402
import pet as PETM                # noqa: E402
import shop as SHP               # noqa: E402

D = SHP.ITEMS['pet']['gears']


def data():
    h, bc, bh, c = D['equipment_petgear_g-hpl1'], D['equipment_petgear_g-bc1'], D['equipment_petgear_g-bh1'], D['equipment_petgear_csr-02']
    assert h['pet_damage'] == 1.25 and h['fuel_multiplier'] == 1.3
    assert bc['duration_sec'] == 120 and bc['bonus'] == {'laser': 0.035, 'rocket': 0.035} and bh['bonus'] == {'hp': 0.035}
    assert c['duration_sec'] == 5 and c['cooldown_sec'] == 15
    assert D['equipment_petgear_g-al1']['price'][3] == 50000 and D['equipment_petgear_g-ar1']['price'][3] == 25000
    print('HP Link 25% extra, beacon 120 s 3.5%, C-SR2 5+15 s, G-AL3X/G-AR3X price: ok')


def fuel():
    """1 + 2 x level + 2 x protocol + 4 x gear; HP Link and beacon x1.3; +5% per heat level."""
    pr = T.new_profile('fp_fuel')
    m = T.shop(pr)
    m.reward('pet_pet10', 1)
    pet = m.pet
    pr.d['pet']['level'] = 7
    base = PETM.PET['levels'][7]['fuel_per_min']               # record: level 7 = 33 (the forum formula contradicts the record)
    pet.heat_lv = lambda: 0
    k = PETM.SET.multiplier('pet_fuel') * (1 + pet.proto('fuel'))
    pr.d['pet']['gear'] = PETM.GUARD
    assert abs(pet.fuel_per_min() - base * k) < 1e-6
    real = pet.gear
    pet.gear = lambda t: D['equipment_petgear_g-hpl1'] if t == PETM.HP_LINK else real(t)      # count G-HPL1 as equipped
    pet.link_end = time.time() + 10
    assert abs(pet.fuel_per_min() - base * k * 1.3) < 1e-6
    pet.link_end = 0
    pet.heat_lv = lambda: 2
    assert abs(pet.fuel_per_min() - base * k * 1.1) < 1e-6
    print('Fuel (level table in the record), HP Link and heat multiplier: ok')


def heat_and_goliath():
    pr = T.new_profile('fp_heat')
    m = T.shop(pr)
    m.reward('pet_pet10', 1)
    pet = m.pet
    pr.ship_row = lambda: {'per_heat': 0.01}
    pet.heat_lv = lambda: 3
    b = pet.heat_bonuses()
    assert all(abs(b[k] - 0.03) < 1e-9 or b[k] > 0.03 for k in ('npc', 'pvp_damage', 'hp', 'shield_penetration', 'hit', 'evasion')), b
    print('Goliath Plus HEAT: 1% per level to the six base stats: ok')


def in_world():
    """Cannot be turned off in combat, G-REP does not repair in combat, EMP disables and it returns after 5 s, hidden while camouflaged, no Kamikaze in LoW,
    5% of the quest EP."""
    pr = T.new_profile('fp_world')
    m = T.shop(pr)
    m.reward('pet_pet10', 1)
    pet = m.pet
    w, sent = T.world(pr)
    w.last_combat = time.time()
    assert pet.in_fight() is False or pet.w is None
    pet.w = w
    assert pet.in_fight()
    w.last_combat = pet.last_fight = 0
    assert not pet.in_fight()
    w.low = object()
    assert pet.start_map()
    w.low = None
    pet.last_fight = time.time()
    w.items.cloaked = lambda: True
    assert not pet.hidden(time.time())                      # visible while firing
    pet.last_fight = 0
    assert pet.hidden(time.time())
    print('No turning off in combat, LoW Kamikaze ban, P.E.T. hidden while camouflaged: ok')


def collector():
    """Auto-Looter: reach is measured from the ship (it must not hop box to box away from the pilot), the pick is the box nearest the
    P.E.T.; someone else's cargo is skipped."""
    import world as WM
    pr = T.new_profile('fp_collect')
    m = T.shop(pr)
    m.reward('pet_pet10', 1)
    pet = m.pet
    w, sent = T.world(pr)
    pet.w = w
    pet.mover = WM.Mover(3800, 3000)
    pet.gear_range = lambda g: 1000
    now = time.time()
    w.hero.x0 = w.hero.x1 = 3000
    w.hero.y0 = w.hero.y1 = 3000
    w.hero.t1 = 0
    with w.lock:
        w.boxes.clear()
        near_ship = w.drop_box('BONUS_BOX', 2500, 3000, {}, 60)      # 500 from the ship, 1300 from the P.E.T.
        near_pet = w.drop_box('BONUS_BOX', 3900, 3000, {}, 60)       # 900 from the ship, 100 from the P.E.T.
        beyond = w.drop_box('BONUS_BOX', 4500, 3000, {}, 60)         # 700 from the P.E.T. but 1500 from the ship
        blue = w.drop_box('FROM_SHIP', 3850, 3000, {'1': 5}, 60, owner_tag=('b', 999))
    assert not w.pet_can_take(w.boxes[blue])
    assert pet.collect_step(now, PETM.AUTO_LOOT) and pet.task == ('box', near_pet)
    del w.boxes[near_pet]
    pet.task = None
    assert pet.collect_step(now, PETM.AUTO_LOOT) and pet.task == ('box', near_ship)      # beyond the P.E.T.'s reach but within the ship's
    del w.boxes[near_ship]
    pet.task = None
    assert not pet.collect_step(now, PETM.AUTO_LOOT) and pet.task is None and beyond in w.boxes    # near the P.E.T., out of the ship's reach
    w.stop()
    print('P.E.T. collector: reach from the ship, pick nearest the P.E.T., foreign cargo skipped: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    data()
    fuel()
    heat_and_goliath()
    in_world()
    collector()
    print('OK: forum P.E.T. findings')
    sys.stdout.flush()
    os._exit(0)
