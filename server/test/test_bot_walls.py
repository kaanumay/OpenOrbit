"""Bots on the pirate maps (5-1, 5-2, 5-3), user report: bots flew straight through the walls, and appeared (and repaired) in the middle of
5-1 out of nowhere, also after they were killed near the portals.

- a bot ship flies around the walls, as the player's ship has to, and reaches its goal;
- a chased target behind a wall is reached around it, a box behind a wall is left alone;
- a bot that comes from 4-5 (5-1, 5-2 ...) appears at its company's arrival point, like the player, not at the map's centre;
- one that arrives while the player is on the map never pops up in the open.
No real save (temporary folder). Usage: python -I test_bot_walls.py
"""
import math, os, random, sys, time
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import map_layout as ML                   # noqa: E402
import map_links as H                     # noqa: E402
from bot import ship as G                 # noqa: E402

SPOT = (21000, 13100)                     # the world's random_spot (sentinel)
# map_layout.json arrival_portals (official server record 2026-10-25): company -> the one-way portal it arrives at
DOORS = {m: {f: (x, y) for x, y, f in ML.one_way_gates(m)} for m in (91, 92, 93)}


def world(map_id, **more):
    w, h = H.map_size(map_id)
    return NS(map_id=str(map_id), map_w=w, map_h=h, station=None, random_spot=lambda: SPOT, visible=set(), npcs={}, boxes={},
              send=lambda m: None, target=None, **more)


def fly(n, w, goal, step=0.1, think=1.0, seconds=300):
    """The ship under _go_to every `think` s and _follow every step -> (walls crossed, distance left, seconds with no movement)."""
    now, at, crossed, idle = time.time(), n.mover.pos(0), 0, 0.0
    now = max(now, n.mover.t1)
    next_think, end = now, now + seconds
    at = n.mover.pos(now)
    while now < end and math.dist(at, goal) > 60:
        G._follow(w, n, now)
        if now >= next_think:
            w._bot_way_t = 0.0                            # simulated time runs faster than the clock of the computing share
            G._go_to(w, n, *goal, now)
            next_think = now + think
        now += step
        p = n.mover.pos(now)
        crossed += not ML.clear(w.map_id, *at, *p, -1)
        idle += step if p == at else 0
        at = p
    return crossed, math.dist(at, goal), idle


def walls(n):
    r = random.Random(4)
    straight = 0
    for m in (91, 92, 93):
        w = world(m)
        for _ in range(12):
            a, b = (ML.free_spot(m, (600, 600, w.map_w - 600, w.map_h - 600)) for _ in range(2))
            straight += not ML.clear(m, *a, *b, -1)
            n.mover, n.movement, n.way = G.WD.Mover(*a), None, None
            crossed, left, idle = fly(n, w, b)
            assert not crossed and left <= 60, (m, a, b, crossed, left)
            assert idle < 2, 'stops at the corners: %s' % ((m, a, b, idle),)
        # beside a wall: a box or ore there is still reached
        x0, y0, x1, y1 = r.choice([k for k in ML.walls(m) if k[0] > 1000 and k[1] > 1000 and k[3] < w.map_h - 1000])
        spot = next(((x, y) for x, y in ((x0 - 20, y0 - 20), (x1 + 20, y1 + 20), (x0 - 20, y1 + 20), (x1 + 20, y0 - 20))
                     if not ML.blocked(m, x, y)), None)
        if spot:
            assert fly(n, w, spot)[:2] <= (0, 60), (m, spot)
    assert straight > 10, 'the test flights need walls in between: %d' % straight
    print('bots fly around the walls of 5-1, 5-2 and 5-3 and arrive: ok')


def behind(n):
    """The two sides of a thin wall of 5-1, closer to each other than a bot notices boxes."""
    for x0, y0, x1, y1 in ML.walls(91):
        if y1 - y0 < x1 - x0:
            a, b = ((x0 + x1) / 2, y0 - 100), ((x0 + x1) / 2, y1 + 100)
        else:
            a, b = (x0 - 100, (y0 + y1) / 2), (x1 + 100, (y0 + y1) / 2)
        if min(x0, y0) > 1000 and math.dist(a, b) < 750 and not ML.blocked(91, *a, 90) and not ML.blocked(91, *b, 90):
            break
    else:
        raise AssertionError('no thin wall on 5-1')
    w = world(91)
    w.boxes = {'near': {'tip': 'BONUS_BOX', 'x': b[0], 'y': b[1]}}
    now = time.time()
    n.mover, n.movement, n.way, n.target = G.WD.Mover(*a), None, None, None
    assert not G.collect_box(w, n, now) and n.movement is None
    assert math.dist(a, b) < 900 * G.PL.box_factor(n.bot) ** 0.7, 'the box must be near enough to be noticed'
    w.boxes['near'].update(x=a[0] + 70, y=a[1])
    if ML.clear(91, *a, a[0] + 70, a[1], -1):
        assert G.collect_box(w, n, now) and n.movement is not None
    print('a box behind a wall is left alone, one in sight is taken: ok')

    # the goal moves along with a chased ship: the way is kept, no new search each thought
    n.mover, n.movement, n.way = G.WD.Mover(*a), None, None
    w._bot_way_t = 0.0
    G._go_to(w, n, *b, now)
    assert len(n.way[1]) > 1
    w._bot_way_t = float('inf')                           # no search allowed any more
    G._go_to(w, n, b[0] + 100, b[1] + 100, now + 0.1)
    assert n.movement == (b[0] + 100, b[1] + 100) and n.way[1][-1] == n.movement
    print('a goal that moves a little keeps the way: ok')

    n.mover = G.WD.Mover(5000, 5000)                      # Sleight: thrown elsewhere
    G._follow(w, n, now + 0.2)
    assert n.way is None and n.mover.pos(now + 1) == (5000, 5000)
    print('a ship moved by something else drops its way: ok')


def pilot(src, now, company, en_route=None):
    return NS(arrival=(src, now), company=company, k={'x': 0, 'y': 0}, en_route=en_route, value=lambda: {'speed': 320})


def arrivals():
    now = time.time()
    for src, dst in ((29, 91), (91, 92), (92, 93)):
        for c in (1, 2, 3):
            assert H.arrival(src, dst, c) == DOORS[dst][c], (src, dst, c, H.arrival(src, dst, c))
            x, y, _ = G.spawn_point(world(dst), pilot(src, now, c), now)
            assert math.dist((x, y), DOORS[dst][c]) <= 400 and not ML.blocked(dst, x, y), (src, dst, c, x, y)
    x, y = H.arrival(93, 16, 1)                            # 5-3's exits: a random place on 4-4
    assert 0 < x < H.map_size(16)[0] and 0 < y < H.map_size(16)[1]
    print("5-1, 5-2, 5-3: a bot arrives at its company's one-way portal, like the player: ok")

    x, y, _ = G.spawn_point(world(91), pilot(None, now, 2), now)
    assert math.dist((x, y), DOORS[91][2]) <= 400, (x, y)
    print('origin unknown (login): at the arrival portal, not in the open: ok')

    # it arrived a minute ago but only appears now (the ship limit): the player was there all the time
    x, y, since = G.spawn_point(world(91, entered=now - 300), pilot(29, now - 60, 1), now)
    assert math.dist((x, y), DOORS[91][1]) <= 400 and since == now, (x, y)
    x, y, _ = G.spawn_point(world(91, entered=now), pilot(29, now - 60, 1), now)
    assert (x, y) == SPOT, (x, y)                          # the player came later: it has flown on meanwhile, as before
    print('appears at the portal while the player is on the map: ok')

    for _ in range(30):                                    # on its way to 5-2: somewhere on the way around the walls
        x, y, _ = G.spawn_point(world(91, entered=now), pilot(29, now - random.uniform(10, 90), 1, en_route=[92]), now)
        assert not ML.blocked(91, x, y), (x, y)
    print('en route: never inside a wall: ok')


def main():
    w, sent, n = TM.rate()
    walls(n)
    behind(n)
    arrivals()
    print('OK: bot walls')


if __name__ == '__main__':
    main()
