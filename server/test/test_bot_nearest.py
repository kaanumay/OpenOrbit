"""What a bot takes for "the nearest" on maps with walls (5-X, Black Light), and aliens its ammo cannot hurt.

- fleeing, logging out, repairing at a portal and collecting Palladium: the place the ship reaches first around the walls, not the one
  nearest in a straight line;
- hunting: an alien in sight comes before one a little nearer behind a wall;
- the Referee-Bot takes damage from CBO-100 and CBR only: a bot without them leaves it alone, one with CBO-100 fires that.
No real save (temporary folder). Usage: python -I test_bot_nearest.py
"""
import math, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import test_bot_walls as TW               # noqa: E402  (a stub world with walls)
import map_layout as ML                   # noqa: E402
import map_links as H                     # noqa: E402
from bot import abstract_sim as S         # noqa: E402
from bot import palladium as PD           # noqa: E402
from bot import ship as G                 # noqa: E402
from bot import weapons as WP             # noqa: E402
from pilot import walls as WALLS          # noqa: E402

REFEREE = 'event_referee_x5'


def misled(company=1):
    """A place on a Black Light map whose nearest portal by the way is another one than by the straight line -> (map, spot, by way, by line)."""
    r = random.Random(3)
    for m in (306, 307, 308):
        w, h = H.map_size(m)
        gates = [g for g in H.gates(m, company) if not g.get('fee')]
        for _ in range(400):
            a = r.uniform(800, w - 800), r.uniform(800, h - 800)
            if ML.blocked(m, *a, 90):
                continue
            line = min(gates, key=lambda g: math.dist(a, (g['x'], g['y'])))
            if WALLS.sees(m, *a, line['x'], line['y']):
                continue
            way = {id(g): WALLS.length(m, w, h, *a, g['x'], g['y']) for g in gates}
            best = min(gates, key=lambda g: way[id(g)])
            if way[id(line)] > way[id(best)] * 1.3:
                return m, a, best, line
    raise AssertionError('no place where the walls change the nearest portal')


def place(n, at):
    n.mover, n.movement, n.way, n.target = G.WD.Mover(*at), None, None, None
    n.shelter = n.exit = n.escape = n.ore = None
    n.approach_points.clear()


def portals(n):
    m, at, best, line = misled(n.bot.company)
    b = n.bot
    w = TW.world(m)
    now = time.time()
    place(n, at)
    b.k['map'], b.logout_ready = m, False
    G.go_logout(w, n, now)
    assert math.dist(n.movement, (best['x'], best['y'])) < 200, (m, at, n.movement, best, line)
    print('logging out: to the portal it reaches first: ok')

    real = S.pick_repair
    S.pick_repair = lambda *a: 'portal'
    try:
        b.k['x'], b.k['y'] = at
        S.death(b, None, now=now)
    finally:
        S.pick_repair = real
    assert math.dist((b.k['x'], b.k['y']), (best['x'], best['y'])) < 300, (b.k['x'], b.k['y'], best)
    print('repair at the nearest portal: by the way too: ok')

    old = G.shelters, G._exits, G.portala
    try:
        G.shelters = lambda w, b: [(g['x'], g['y'], 500) for g in (line, best)]
        place(n, at)
        assert G.flee(w, n, now) and n.shelter[:2] == (best['x'], best['y']), (n.shelter, best)
        G.shelters = lambda w, b: []                      # no zone: escapes through a portal
        G._exits = lambda w, b: [dict(g, target=t) for g, t in ((line, 1), (best, 2))]
        G.portala = lambda *a, **k: None
        place(n, at)
        assert G.flee(w, n, now) and b.en_route == [2], b.en_route
        place_keeps = n.escape
        n.mover = G.WD.Mover(line['x'], line['y'])        # the winding way passes the other portal: it does not turn back
        G.flee(w, n, now)
        assert n.escape == place_keeps == 2 and b.en_route == [2]
    finally:
        G.shelters, G._exits, G.portala = old
        b.en_route = None
    print('fleeing: to the zone or portal it reaches first, and it keeps to it: ok')


def ore(n):
    """Palladium right behind a thin wall of 5-1 and a piece farther off in sight."""
    r = random.Random(1)
    w = TW.world(91)
    w.map_id = 91
    for x0, y0, x1, y1 in ML.walls(91):
        up = y1 - y0 < x1 - x0
        a, b = (((x0 + x1) / 2, y0 - 100), ((x0 + x1) / 2, y1 + 100)) if up else ((x0 - 100, (y0 + y1) / 2), (x1 + 100, (y0 + y1) / 2))
        if min(x0, y0) < 1000 or ML.blocked(91, *a, 90) or ML.blocked(91, *b, 90):
            continue
        d = math.dist(a, b)
        c = next((c for c in ((a[0] + math.cos(t) * d * 1.3, a[1] + math.sin(t) * d * 1.3) for t in (r.uniform(0, 6.3) for _ in range(60)))
                  if WALLS.clear(91, *a, *c) and not ML.blocked(91, *c, 90)), None)
        if c and WALLS.length(91, w.map_w, w.map_h, *a, *b) > d * 2:
            break
    else:
        raise AssertionError('no thin wall on 5-1')
    now = time.time()
    keep = PD.collecting, PD.quest_needs
    PD.collecting = PD.quest_needs = lambda b: True
    try:
        n.bot.k['cargo'] = {}
        w.ores = {'behind': dict(x=b[0], y=b[1], tip=PD.PALLADIUM), 'seen': dict(x=c[0], y=c[1], tip=PD.PALLADIUM)}
        place(n, a)
        assert G.collect_palladium(w, n, now) and n.ore == 'seen', n.ore
    finally:
        PD.collecting, PD.quest_needs = keep
    print('Palladium: the piece it reaches first: ok')
    return a, b, c


def hunt(w, n, a, b, c):
    """The same three points: an alien behind the wall, one in sight a little farther."""
    stub = TW.world(91)
    stub.map_id = 91
    now = time.time()
    behind, seen = TM.mob(w, '84', n), TM.mob(w, '84', n)
    for m, at in ((behind, b), (seen, c)):
        m.mover, m.engaged, m.bot_target = G.WD.Mover(*at), False, None
    stub.npcs = {n.id: n, behind.id: behind, seen.id: seen}
    kill, prof = G.can_kill, G.PL.profile
    G.can_kill, G.PL.profile = (lambda *k: True), (lambda bot: dict(prof(bot), target='nearest'))
    try:
        place(n, a)
        n.bot.k['map'] = 91
        G.go_hunt(stub, n, now)
        assert n.target == seen.id, (n.target, behind.id, seen.id)
        stub.npcs.pop(seen.id)
        place(n, a)
        G.go_hunt(stub, n, now)
        assert n.target == behind.id                      # nothing else: it flies around for that one
    finally:
        G.can_kill, G.PL.profile = kill, prof
        for m in (behind, seen):
            w.npcs.pop(m.id, None)
    print('hunting: an alien in sight before one behind a wall: ok')


def referee(w, n):
    b = n.bot
    m = TM.mob(w, REFEREE, n)
    b.loadout_changed()
    b.value()['dps'] = 50000                              # strong enough for it, were it not for its immunity
    b.value()['ehp'] = 10 ** 9
    b.k['stock'] = {WP.LCB: 100000}
    assert not G.can_kill(b, m)
    b.k['stock']['ammunition_laser_cbo-100'] = 5000
    assert G.can_kill(b, m)
    hp, before = m.hp + m.shield, dict(b.k['stock'])
    ammo = G._ammo(n, m.id, m, None)
    assert ammo == 'ammunition_laser_cbo-100' and b.k['stock'][ammo] < before[ammo], ammo
    G.hit_npc(w, n, m, 5000, time.time(), 1, ammo=ammo)
    assert m.hp + m.shield < hp
    other = TM.mob(w, '84', n)
    assert G._ammo(n, other.id, other, None) == WP.LCB    # the rest is not wasted on ordinary aliens
    b.loadout_changed()

    from bot import events as EV
    sec = [('spacecup', {'maps': ['X-1'], 'alien_spawns': [{'type': REFEREE, 'count': 3}]})]
    old = EV.sections
    EV.sections = lambda game_map: sec
    try:
        b.value()['dps'], b.value()['ehp'] = 50000, 10 ** 9
        assert EV.event_types(b, 1) == {REFEREE}
        b.k['stock'] = {WP.LCB: 100000}
        assert not EV.event_types(b, 1)
    finally:
        EV.sections = old
        b.loadout_changed()
    print('Referee-Bot: only with CBO-100: ok')


def main():
    w, sent, n = TM.rate()
    portals(n)
    a, b, c = ore(n)
    hunt(w, n, a, b, c)
    n.mover = G.WD.Mover(5000, 5000)
    referee(w, n)
    print('OK: what bots take for the nearest')


if __name__ == '__main__':
    main()
