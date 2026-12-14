"""Where a bot's ship appears when the player comes onto a map the bot reached while abstract (player reports 2026-10-31 and 2026-11-03).

A bot that came onto the map (portal jump, death at the station, login) while the player was elsewhere did not move while abstract: when the
player arrived, all of them appeared together at the station or the portal, waited there, and set off at the same moment
(2-1: 20-30 bots at the station flying to the bottom-left portal at once; 2-2: the bots that had crossed were waiting at the portal).
Now the ship appears where it would be after the time since its arrival, and its takeoff wait counts from the arrival.
No real save (temporary folder). Usage: python -I test_bot_portal_arrival.py
"""
import math, os, sys, time
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import map_links as H                     # noqa: E402
from bot import ship as G                 # noqa: E402
from bot import abstract_sim as S         # noqa: E402
from bot import manager as MGR            # noqa: E402

SPOT = (10500, 6500)                      # the world's random_spot (sentinel)
STATION = {'type': 2, 'posX': 18500, 'posY': 2000}


def world(map_id, station=None):
    return NS(map_id=str(map_id), map_w=21000, map_h=13100, station=station, random_spot=lambda: SPOT)


def bot(arrival, en_route=None, company=2):
    return NS(arrival=arrival, company=company, k={'x': 0, 'y': 0}, en_route=en_route, value=lambda: {'speed': 320})


def spawn_points():
    now = time.time()
    gx, gy = H.arrival(6, 5, 2)                                                   # 2-1's portal from 2-2 (bottom-left)
    b = bot((6, now - 2))
    x, y, since = G.spawn_point(w := world(5, STATION), b, now)
    assert math.hypot(x - gx, y - gy) <= 400 and since == now - 2 and b.arrival is None, (x, y, gx, gy, since)
    print('jumped 2 s ago: at the arrival portal, takeoff counted from the jump: ok')

    x, y, since = G.spawn_point(w, bot((6, now - 120)), now)
    assert (x, y) == SPOT, (x, y)
    print('jumped 2 min ago, grinding: anywhere on the map, not at the portal: ok')

    # 2-2: came from 2-1 (top-right portal) 30 s ago, on its way to 2-3 (bottom-left portal): on the way between them
    ax, ay = H.arrival(5, 6, 2)
    tx, ty = next((g['x'], g['y']) for g in H.gates(6, 2) if g['target'] == 7)
    x, y, since = G.spawn_point(world(6), bot((5, now - 30), en_route=[7]), now)
    assert math.hypot(x - ax, y - ay) > 3000 and math.hypot(x - tx, y - ty) > 1000, (x, y)
    assert abs((x - ax) * (ty - ay) - (y - ay) * (tx - ax)) / math.hypot(tx - ax, ty - ay) < 600, (x, y)
    print('en route 30 s after the jump: between the portals, not at either: ok')

    sx, sy = STATION['posX'], STATION['posY']
    x, y, since = G.spawn_point(w, bot((None, now - 2)), now)
    assert math.hypot(x - sx, y - sy) <= 1700 and since == now - 2, (x, y)
    x, y, since = G.spawn_point(w, bot((None, now - 300)), now)
    assert (x, y) == SPOT, (x, y)
    print('respawned at the station: there just after, spread over the map 5 min later: ok')

    k = NS(k={'map': 6, 'x': 5, 'y': 5})
    S.jump_to(k, 5, None, now=now)
    assert k.arrival == (6, now) and k.k['map'] == 5
    print('an abstract jump records where and when the bot arrived: ok')


def ship_and_manager():
    w, sent, n = TM.rate()
    b, y = n.bot, MGR.ACTIVE
    now = time.time()
    gate = next(g for g in H.gates(5, b.company) if g['target'] == 6)
    nx, ny = n.mover.pos(now)
    b.en_route, b.en_route_time = [6], now - 100                                 # its abstract jump time had long passed
    G.remove(w, n)
    flight = math.hypot(gate['x'] - nx, gate['y'] - ny) / b.value()['speed']
    assert abs(b.en_route_time - (now + flight)) < 2, (b.en_route_time - now, flight)
    print('leaving mid-route: the abstract jump waits for the rest of the flight to the portal: ok')

    b.k['uridium'] = 0                                                         # station repair (no paid repair)
    with y.lock:
        S.death(b, y, now=now)
    assert b.arrival == (None, b.dead_until) and b.k['x'] is None, b.arrival
    print('death at the station records the respawn time: ok')

    b.en_route, b.dead_until, b.online = None, 0, True
    b.k['map'], b.k['x'], b.k['y'] = 5, 0, 0
    b.arrival = (6, now - 6)
    y.on_map.setdefault(5, set()).add(b)
    w._bot_t = 0
    G.tick(w, now)
    assert b.body is not None and b.body.spawn == now - 6, getattr(b.body, 'spawn', None)
    print('the ship of a bot that jumped 6 s ago spawns with its takeoff counted from the jump: ok')


def main():
    spawn_points()
    ship_and_manager()
    print('OK: bot portal arrival')


if __name__ == '__main__':
    main()
