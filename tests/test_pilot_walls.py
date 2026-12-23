"""Auto Mode around the walls of the pirate maps (pilot/walls.py): the ship at a wall's edge flies out on its own side instead of aiming
at the free place behind the wall, and the 256-unit passages of 5-1 and 5-3 are open to it."""
import math
import os
import random
import sys
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import map_layout as ML                   # noqa: E402
import map_links as H                     # noqa: E402
from pilot import walls as WALLS          # noqa: E402
from pilot.act.base import Base           # noqa: E402
from world import Mover                   # noqa: E402

PIRATE, BLACKLIGHT = (91, 92, 93), (306, 307, 308)      # 5-1, 5-2, 5-3; 1-BL, 2-BL, 3-BL


def crossed(map_id, start, pts):
    """The first leg that goes through a wall (touching its edge is no crossing), or None."""
    for a, b in zip([start] + pts, pts):
        if not ML.clear(map_id, *a, *b, -1):
            return a, b
    return None


def fly(map_id, start, goal, seconds=400):
    """Auto Mode's own movement (server mode), the ship held where it is when the next bit of the line is inside a wall, as the client's
    collision does. -> the distance to the goal at the end."""
    w, h = H.map_size(map_id)
    hero = Mover(*start)
    world = SimpleNamespace(map_id=map_id, map_w=w, map_h=h, hid=1, hero=hero, hero_pos=hero.pos, shared=None, send=lambda m: None,
                            p=SimpleNamespace(d=dict(ship=dict(speed=500), position={}), dirty=False))
    act, now, at = Base(world, 'server'), 1000.0, start
    for _ in range(int(seconds / 0.2)):
        act.follow(now)
        act.move_to(*goal, now=now)
        now += 0.2
        x, y = hero.pos(now)
        if not ML.clear(map_id, *at, x, y, -1):
            world.hero = hero = Mover(*at)
            world.hero_pos = hero.pos
        else:
            at = (x, y)
        if math.dist(at, goal) < 60:
            break
    return math.dist(at, goal)


class Walls(unittest.TestCase):
    def test_no_way_through_a_wall_from_its_edge(self):
        """5-1's Maze57 / Maze51 with 256 units between them, and every map's places close to a wall."""
        self.assertIsNone(crossed(91, (18428, 8177), WALLS.route(91, *H.map_size(91), 18428, 8177, 17605, 3587)))
        rnd = random.Random(3)
        for m in PIRATE:
            w, h = H.map_size(m)
            n = 0
            while n < 40:
                a, b = [(rnd.randint(0, w), rnd.randint(0, h)) for _ in range(2)]
                if not ML.blocked(m, *a, WALLS.PAD) or ML.blocked(m, *a) or ML.blocked(m, *b, WALLS.PAD):
                    continue
                n += 1
                pts = WALLS.route(m, w, h, *a, *b)
                self.assertIsNone(crossed(m, a, pts), (m, a, b))
                self.assertEqual(pts[-1], b, (m, a))

    def test_target_by_a_wall_is_approached_on_its_own_side(self):
        """The aliens of the pirate maps fly through the walls: a target can be right at one."""
        rnd = random.Random(4)
        for m in PIRATE:
            w, h = H.map_size(m)
            n = 0
            while n < 40:
                a, b = [(rnd.randint(0, w), rnd.randint(0, h)) for _ in range(2)]
                if ML.blocked(m, *a, WALLS.PAD) or not ML.blocked(m, *b, WALLS.PAD) or ML.blocked(m, *b):
                    continue
                n += 1
                end = WALLS.route(m, w, h, *a, *b)[-1]
                self.assertTrue(ML.clear(m, *end, *b, -1), (m, a, b, end))

    def test_every_free_place_is_in_reach(self):
        for m in PIRATE + BLACKLIGHT:
            g, nx, ny = WALLS._grid(m, *H.map_size(m))
            free = {(x, y) for y in range(ny) for x in range(nx) if not g[y][x]}
            todo = [free.pop()]
            while todo:
                x, y = todo.pop()
                for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if c in free:
                        free.remove(c)
                        todo.append(c)
            self.assertFalse(free, (m, len(free)))

    def test_ship_flies_away_from_a_wall(self):
        for m, start, goal in ((91, (18428, 8177), (17605, 3587)), (91, (22876, 18985), (24683, 4881)),
                               (92, (10935, 7176), (12773, 3955)), (93, (31252, 11140), (22989, 17187))):
            self.assertLess(fly(m, start, goal), 60, (m, start, goal))


if __name__ == '__main__':
    unittest.main()
