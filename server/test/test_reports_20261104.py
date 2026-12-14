"""Test of the fixes from a player's bulk report (2026-11-04, an experienced player; DO = the original game) (without a client):
- the damage number and MISS only on the selected target and on one's own ship; the number of a lethal hit is visible even if the selection drops
- MISS on one's own ship is pink (skillColorId 1), the blue of the evasion skill stays
- frequent damage to one's own ship is a single number per window (total, last health/shield); the killing hit at once
- clicking one's own P.E.T. while fighting ends the attack
- Galaxy Gate: all aliens visible (minimap), at low health it flees to the top left / bottom right corner (the Devourer does not flee), a circle at a fixed distance
- P.E.T. Kamikaze: the nearest takes full, damage decreasing with distance
- Mucosum / Scrap / Prismatium in their own box (MUCOSUM ...), not in the cargo box
- the clan tag of a ship in the same clan is green (clanDiplomacy 1)
(Summing the reward rows: test_world; lab minutes running in real time: test_refining.)

Usage: python tests/run_tests.py report_1104
"""
import json, math, os, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import protocol as P          # noqa: E402
from player_profile import Profile     # noqa: E402
import world                  # noqa: E402
import pet as PET             # noqa: E402
import clan as KL             # noqa: E402
import galaxy_gates as GG     # noqa: E402
import event_calendar as CAL  # noqa: E402
CAL.configure(['x', '--event=none'])

SENT = []


def fake_send(msgs):
    for n, f in msgs:
        raw = P.encode_message(n, f)
        mid, name, back, left, err = P.decode_message(raw)
        assert name == n and not left and not err, (n, left, err)
        SENT.append((n, back))


def since(i, name):
    return [f for n, f in SENT[i:] if n == name]


def run_timers(w):
    while w.timers:
        due, w.timers = sorted(w.timers, key=lambda t: t[0]), []
        for _, fn in due:
            fn()


def profile():
    gp = __import__('paths').template('login.json') or ''
    seed = json.load(open(gp, encoding='utf8')).get('seed') if os.path.exists(gp) else None
    path = os.path.join(tempfile.mkdtemp(), 'pilot.json')
    pr = Profile(seed, path)
    pr.d['position'].update(mapId=5, x=10000, y=6000)
    return pr


def main():
    world.COMBAT.update(npc_hit_chance=1.0, laser_hit_chance=1.0)
    pr = profile()
    w = world.World(pr, fake_send, lambda s: None, 5, None)
    w.npcs.clear()
    w.visible.clear()
    hx, hy = w.hero_pos()

    # ---- the damage number only on the selected target
    a = w.spawn_npc_at('84', hx + 200, hy)
    b = w.spawn_npc_at('84', hx - 200, hy)
    w.target = a.id
    i = len(SENT)
    with w.lock:
        w.hit_npc(b.id, 10, 1, attacker=12345)          # someone else's (bot / P.E.T. / player) hit on an unselected alien
        w.hit_npc(b.id, 10, 1)                          # one's own hit too (Kamikaze, area damage)
    assert not since(i, 'AttackHitCommand') and b.hp + b.shield == b.d['hp'] + b.d['shield'] - 20
    with w.lock:
        w.hit_npc(a.id, 10, 1, attacker=12345)
    assert [f['victimId'] for f in since(i, 'AttackHitCommand')] == [a.id]
    i = len(SENT)
    w.send([('AttackMissedCommand', dict(attackType=world.attack_type(1), targetUserId=b.id, skillColorId=0)),
            ('AttackMissedCommand', dict(attackType=world.attack_type(1), targetUserId=a.id, skillColorId=0))])
    assert [f['targetUserId'] for f in since(i, 'AttackMissedCommand')] == [a.id]
    i = len(SENT)
    with w.lock:
        w.hit_npc(a.id, 10 ** 9, 1)                     # lethal hit: the selection drops but its number is visible
    assert w.target is None and [f['victimHitpoints'] for f in since(i, 'AttackHitCommand')] == [0]
    print('damage number / MISS only on the selected target, a lethal hit is visible')

    # ---- MISS on one's own ship is pink, the evasion's blue stays
    i = len(SENT)
    w.send([('AttackMissedCommand', dict(attackType=world.attack_type(1), targetUserId=w.hid, skillColorId=0)),
            ('AttackMissedCommand', dict(attackType=world.attack_type(1), targetUserId=w.hid, skillColorId=world.EVADE_COLOR))])
    assert [f['skillColorId'] for f in since(i, 'AttackMissedCommand')] == [world.HERO_MISS_COLOR, world.EVADE_COLOR] == [1, 3]
    print('MISS on one\'s own ship pink (1), evasion blue (3)')

    # ---- frequent damage to one's own ship in a single number
    g = pr.d['ship']
    g.update(hitMax=10 ** 7, hitPoints=10 ** 7, shield=0, nanoHull=0)
    w.hit_until, w.timers = {}, []
    i = len(SENT)
    w.send(w.hurt_hero(100, atype=1))                 # after a quiet window: at once
    w.send(w.hurt_hero(200, atype=1))                 # x4
    w.send(w.hurt_hero(300, atype=1))                 # RSB
    hits = since(i, 'AttackHitCommand')
    assert [h['damage'] for h in hits] == [100] and len(w.timers) == 1
    when, fn = w.timers.pop()
    assert 0.9 <= when - time.time() <= 1.05
    fn()
    hits = since(i, 'AttackHitCommand')
    assert [h['damage'] for h in hits] == [100, 500] and hits[-1]['victimHitpoints'] == 10 ** 7 - 600, hits
    w.send(w.hurt_hero(50, atype=1))                  # the window is running: it waits
    g['hitPoints'] = 40
    i = len(SENT)
    msgs = w.hurt_hero(70, atype=1)                   # the hit that blows up the ship goes at once together with the pending one
    w.send([m for m in msgs if m[0] == 'AttackHitCommand'])
    assert [(h['damage'], h['victimHitpoints']) for h in since(i, 'AttackHitCommand')] == [(120, 0)] and not w.hit_pend
    w.hero_dead = False
    g.update(hitPoints=10 ** 7)
    print('frequent damage to one\'s own ship: a single total per window, the killing hit at once')

    # ---- frequent hits on the selected target are also a single number (user 2026-11-04: "the same for the ones we hit ourselves")
    t = w.spawn_npc_at('84', hx + 220, hy + 80)
    t.d = dict(t.d, hp=10 ** 6, shield=0)
    t.hp, t.shield = 10 ** 6, 0
    w.target, w.timers = t.id, []
    w.hit_until.clear()
    i = len(SENT)
    with w.lock:
        w.hit_npc(t.id, 100, 1)                       # laser
        w.hit_npc(t.id, 200, 0)                       # rocket
        w.hit_npc(t.id, 300, 1, attacker=12345)       # someone else's hit
    assert [h['damage'] for h in since(i, 'AttackHitCommand')] == [100] and len(w.timers) == 1
    w.timers.pop()[1]()
    hits = since(i, 'AttackHitCommand')
    assert [h['damage'] for h in hits] == [100, 500] and hits[-1]['victimHitpoints'] == 10 ** 6 - 600, hits
    with w.lock:
        w.hit_npc(t.id, 50, 1)                        # the window is running: it waits
        i = len(SENT)
        w.hit_npc(t.id, 10 ** 7, 1)                   # the killing hit goes at once together with the pending one
    assert [(h['damage'], h['victimHitpoints']) for h in since(i, 'AttackHitCommand')] == [(50 + 10 ** 7, 0)], since(i, 'AttackHitCommand')
    assert t.id not in w.hit_pend
    print('frequent hits on the selected target: a single total per window, the killing hit at once')

    # ---- clicking one's own P.E.T. while fighting ends the attack
    c = w.spawn_npc_at('84', hx + 150, hy)
    w.pet = types.SimpleNamespace(active=True, pid=777000, selection_msg=lambda: ('ShipSelectionCommand', dict(
        userId=777000, shipType=12, shield=0, shieldMax=0, hitpoints=1, hitpointsMax=1, nanoHull=0, maxNanoHull=0, shieldSkill=False)),
        npc_gone=lambda uid: [])
    w.select({'targetId': c.id})
    w.laser_start({'targetId': c.id})
    assert w.attacking and w.target == c.id
    i = len(SENT)
    w.select({'targetId': 777000})
    assert not w.attacking and w.target == 777000 and any(f['uid'] == w.hid for f in since(i, 'AttackAbortLaserCommand'))
    w.pet = None
    print("clicking one's own P.E.T. in combat ends the attack")

    # ---- Galaxy Gate: all visible, fleeing to a corner, circle
    w.gate = types.SimpleNamespace(all_visible=GG.Run.all_visible, ring=GG.Run.ring, corners=GG.Run.corners, keep=set(), key='alpha')
    w.hero = world.Mover(3000, 3000)
    far = w.spawn_npc_at('84', 18000, 11000)
    far.gate = far.hunt = True
    assert w.in_view(far, time.time())
    assert w.alien.flees(far) and w.alien.flee_spot(far, time.time()) == (w.map_w - world.ALN.LOW['edge_margin'], w.map_h - world.ALN.LOW['edge_margin'])
    w.hero = world.Mover(w.map_w - 2000, w.map_h - 2000)
    m = world.ALN.LOW['edge_margin']
    assert w.alien.flee_spot(far, time.time()) == (w.map_w - m, w.map_h - m)   # the corner nearest the alien: bottom right (2026-11-07)
    near = w.spawn_npc_at('84', 2500, 2000)
    near.gate = near.hunt = True
    assert w.alien.flee_spot(near, time.time()) == (m, m)                      # on the left: top left
    w.gate.keep.add(far.id)
    assert not w.alien.flees(far)                                               # the Devourer (persistent) does not flee
    w.gate.keep.clear()
    hx, hy = 8000.0, 6000.0
    w.hero = world.Mover(hx, hy)
    ring = []
    for k in range(6):
        ang = k * math.pi / 3
        n = w.spawn_npc_at('84', hx + math.cos(ang) * (60 + 40 * k), hy + math.sin(ang) * (60 + 40 * k))
        n.gate = n.hunt = n.engaged = True
        n.next_think = 0
        ring.append(n)
    now = time.time()
    with w.lock:
        for n in ring:
            w.think(n, now)
    ends = [math.hypot(n.mover.x1 - hx, n.mover.y1 - hy) for n in ring]
    assert all(abs(d - GG.Run.ring) < 1 for d in ends), ends                   # all at the same distance
    w.gate = None
    loose = w.spawn_npc_at('84', hx + 100, hy)
    loose.engaged, loose.next_think = True, 0
    x1 = loose.mover.x1
    with w.lock:
        w.think(loose, now)
    assert loose.mover.x1 == x1                                                 # if a map alien is nearby it stays in place (the old rule)
    print('Galaxy Gate: all visible, fleeing to the top left / bottom right corner, the Devourer does not flee, a circle at a fixed distance')

    # ---- Kamikaze: the nearest takes full, the rest decreases
    assert PET.blast_damage(75000, 50, 50, 450) == 75000
    assert PET.blast_damage(75000, 250, 50, 450) == 37500
    assert PET.blast_damage(75000, 450, 50, 450) == 0
    assert PET.blast_damage(75000, 0, 0, 450) == 75000
    print('Kamikaze: the nearest target takes full, the others damage decreasing with distance')

    # ---- Mucosum in its own box
    w.target = None
    w.timers = []
    lo = w.spawn_npc_at('71', hx + 300, hy)                                       # Lordakia: 2 Mucosum
    with w.lock:
        w.hit_npc(lo.id, 10 ** 9, 1)
    run_timers(w)
    boxes = {h: b for h, b in w.boxes.items() if abs(b['x'] - (hx + 300)) < 100}
    muc = [h for h, b in boxes.items() if b['tip'] == 'MUCOSUM']
    assert len(muc) == 1 and boxes[muc[0]]['extra'] == {'resource_collectable_mucosum': 2}, boxes
    assert all('resource_collectable_mucosum' not in (b.get('extra') or {}) for h, b in boxes.items() if b['tip'] != 'MUCOSUM')
    have = pr.resource('resource_collectable_mucosum')
    w.hero = world.Mover(boxes[muc[0]]['x'], boxes[muc[0]]['y'])
    assert w.take_box(muc[0]) and pr.resource('resource_collectable_mucosum') == have + 2 and muc[0] not in w.boxes
    print('Mucosum in its own box (MUCOSUM), to storage when collected')
    # Aurus (official recording: AURUS_BOX x1 on 5-2 next to the pirates' cargo)
    w.timers = []
    ic = w.spawn_npc_at('111', hx - 300, hy)                                      # Interceptor: 1 Aurus
    with w.lock:
        w.hit_npc(ic.id, 10 ** 9, 1)
    run_timers(w)
    near = {h: b for h, b in w.boxes.items() if abs(b['x'] - (hx - 300)) < 100}
    au = [h for h, b in near.items() if b['tip'] == 'AURUS_BOX']
    assert len(au) == 1 and near[au[0]]['extra'] == {'resource_collectable_aurus': 1}, near
    print('Aurus in its own box (AURUS_BOX)')

    # ---- same clan green
    q = profile()
    pr.d['pilot']['clanId'] = q.d['pilot']['clanId'] = 4242
    assert KL.shown_relation(pr, q) == 1 and KL.relation(pr, q) == 0
    q.d['pilot']['clanId'] = 0
    assert KL.shown_relation(pr, q) == 0
    print('the tag of a ship in the same clan is green (clanDiplomacy 1)')
    print('OK')


if __name__ == '__main__':
    main()
