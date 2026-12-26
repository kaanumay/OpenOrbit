"""The Cubikon's defense (swarm.py), with the world's own steps on a shifted clock:
- release: only damage starts it; one wave up to the maximum, then closed; replacements only for the missing ones, only after fresh damage;
- targets: the first attacker; a Protegit turns to the next attacker in its range after three failed attacks in a row; the main target
  follows once the whole swarm did, or when it leaves the area (a player who comes back has to attack again);
- the end: the Cubikon's last place is defended, then the Protegits fly between the center and the outside and vanish one by one;
- the client's open / closed Cubikon, also for the other player on a shared map; a bot ship as an attacker; leaving the map.
Behaviour from a player's written description of the encounter; no real save is used. Usage: python -I test_cubikon_swarm.py
"""
import math, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T          # noqa: E402  (temporary save, profile, world)
from bot import manager as MGR           # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import ship as BG              # noqa: E402

W = T.world_module
_REAL, _SHIFT = time.time, [0.0]
time.time = lambda: _REAL() + _SHIFT[0]           # the test's clock: fast-forwards over time
MAP, CX, CY = '18', 13400, 7900                   # 1-6, one of the Cubikon's own places (npc.json fixed_spots)
MAX = 30
_count = [0]


def run(ws, sec, each=None):
    """The worlds' own loop steps (0.1 s) for sec seconds."""
    for _ in range(int(round(sec * 10))):
        _SHIFT[0] += 0.1
        for w in ws:
            w.step(time.time())
        if each:
            each()


def setup(players=1, x=CX + 400, y=CY):
    """Worlds of the players on 1-6 with nothing but one Cubikon -> worlds, Cubikon, what each client got."""
    ws, got = [], []
    for i in range(players):
        _count[0] += 1
        pr = T.new_profile('swarm%d' % _count[0], map_id=18)
        pr.d['pilot']['userID'] = pr.d['pilot'].get('userID', 1) + i
        out = []
        w = W.World(pr, lambda m, out=out: out.extend((n, T.rt(n, f)) for n, f in m), lambda s: None, MAP, None, shared=players > 1)
        w.invulnerable = w.running = True
        w.hero = W.Mover(x, y)
        ws.append(w)
        got.append(out)
        if w.shared:
            w.shared.members.append(w)
    for i, w in enumerate(ws):
        if i:
            w.__class__ = type('World%d' % i, (W.World,), {'hid': property(lambda self, i=i: ws[0].hid + i)})
    c = ws[0].spawn_npc_at('80', CX, CY)
    c.d = dict(c.d, speed=0)                          # it stays where it is (it follows its attacker slowly)
    run(ws, 0.2)
    return ws, c, got


def teardown(ws):
    for w in ws:
        w.running = False
        if w.shared:
            w.shared.members.clear()
            w.shared.npcs.clear()
    W.OH.MAPS.clear()


def kids(w):
    return [n for n in w.npcs.values() if n.tip == '81']


def shoot(w, c, dmg=1000):
    w.hit_npc(c.id, dmg, 1)


def visual(out, c):
    """What the client was told about the Cubikon: open ('0|n|s|<id>') and close ('0|n|s|end|<id>')."""
    names = {'0|n|s|%d' % c.id: 'open', '0|n|s|end|%d' % c.id: 'close'}
    return [names[f['message']] for n, f in out if n == 'LegacyModule' and f['message'] in names]


def is_open(c):
    return 'swarm' in (getattr(c, 'images', None) or {})


def full(ws, c, by=0):
    shoot(ws[by], c)
    run(ws, 22)
    assert len(kids(ws[0])) == MAX and not is_open(c), (len(kids(ws[0])), is_open(c))


def test_start():
    ws, c, got = setup()
    w = ws[0]
    w.target = c.id
    run(ws, 15)                                        # selected and passed by
    assert not kids(w) and not is_open(c) and not visual(got[0], c)
    w.hit_npc(c.id, 0, 1)                              # a shot without damage
    run(ws, 8)
    assert not kids(w)
    shoot(w, c)
    run(ws, 5)
    assert not kids(w) and not is_open(c)              # 5.4 s: official server recording 2026-10-27
    peak = []
    run(ws, 1, lambda: peak.append((len(kids(w)), is_open(c))))
    assert any(k and o for k, o in peak), peak
    assert all(k.engaged and k.prey == ('h', w.hid) and k.summoned and w.ward_of(k) is c for k in kids(w))
    run(ws, 16, lambda: peak.append((len(kids(w)), is_open(c))))
    assert max(k for k, _ in peak) == MAX == len(kids(w)) and not is_open(c)
    assert visual(got[0], c) == ['open', 'close']
    assert all(math.hypot(k.mover.x1 - CX, k.mover.y1 - CY) <= 1601 for k in kids(w))
    teardown(ws)
    print('passed by / no damage: closed; first damage: one wave up to %d, then closed: OK' % MAX)


def test_replacements():
    ws, c, got = setup()
    w = ws[0]
    full(ws, c)
    run(ws, 6)                                         # the check after the last hit is over
    for k in kids(w)[:3]:
        w.hit_npc(k.id, 10 ** 9, 1)
    before = {k.id for k in kids(w)}
    run(ws, 15)
    assert {k.id for k in kids(w)} == before and len(before) == MAX - 3 and visual(got[0], c) == ['open', 'close']
    shoot(w, c)
    assert len(kids(w)) == MAX - 3                     # not at once: at the next check
    run(ws, 6.5)
    assert len(kids(w)) == MAX and before < {k.id for k in kids(w)}
    run(ws, 2)
    assert visual(got[0], c) == ['open', 'close'] * 2 and not is_open(c)
    # damage while the swarm is full does not count for a later loss
    shoot(w, c)
    run(ws, 6)
    w.hit_npc(kids(w)[0].id, 10 ** 9, 1)
    run(ws, 12)
    assert len(kids(w)) == MAX - 1
    # one that dies during the check's own time and three fresh hits: exactly the missing one
    for _ in range(3):
        shoot(w, c)
    run(ws, 8)
    assert len(kids(w)) == MAX
    teardown(ws)
    print('replacements: none without fresh damage, exactly the missing ones with it: OK')


def test_targets():
    ws, c, got = setup(2)
    a, b = ws
    A, B = ('h', a.hid), ('h', b.hid)
    assert a.hid != b.hid
    full(ws, c)
    assert visual(got[0], c) == visual(got[1], c) == ['open', 'close']       # the other player sees it too
    assert all(k.prey == A for k in kids(a))
    b.hit_npc(kids(a)[0].id, 1000, 1)                  # shooting a Protegit makes nobody an attacker
    run(ws, 5)
    assert all(k.prey == A for k in kids(a)) and c.swarm.attackers == [A]
    shoot(b, c)
    run(ws, 10)
    assert c.swarm.attackers == [A, B] and all(k.prey == A for k in kids(a)), [k.prey for k in kids(a)]
    # one Protegit cannot reach A three times: only that one turns to B, who is in its range
    n = kids(a)[0]

    def hold():                                        # it stays far from A (1,000) and next to B
        n.mover, n.next_think = W.Mover(CX - 600, CY), time.time() + 5
    b.hero = W.Mover(CX - 500, CY)
    n.due, n.fails, n.blocked = 0.0, 0, 0.0
    hold()
    run(ws, 0.2, hold)                                 # it is engaged again if a zone had just turned it back
    n.due, n.fails = 0.0, 0
    run(ws, 1.0, hold)
    assert n.prey == A and n.fails == 1, (n.prey, n.fails)                    # attacks are counted, not steps
    run(ws, 2.5, hold)
    assert n.prey == B and n.fails == 0 and all(k.prey == A for k in kids(a) if k is not n) and c.swarm.main == A
    run(ws, 1.5, hold)
    assert n.engaged and n.foe is b
    assert any(f['attackerId'] == n.id and f['targetId'] == b.hid for m, f in got[1] if m == 'AttackLaserRunCommand')
    # it dies while others are still after A: the replacement attacks A
    a.hit_npc(n.id, 10 ** 9, 1)
    old = {k.id for k in kids(a)}
    shoot(b, c)
    run(ws, 7)
    new = [k for k in kids(a) if k.id not in old]
    assert len(new) == 1 and new[0].prey == A and c.swarm.main == A
    # every living one is after B: B is the main target, also for the next replacement
    now = time.time()
    for k in kids(a)[1:]:
        c.swarm.aim(a, k, B, now)
    run(ws, 0.2)
    assert c.swarm.main == A                           # a majority is not enough
    c.swarm.aim(a, kids(a)[0], B, now)
    run(ws, 0.2)
    assert c.swarm.main == B
    a.hit_npc(kids(a)[0].id, 10 ** 9, 1)
    old = {k.id for k in kids(a)}
    shoot(a, c)
    run(ws, 7)
    new = [k for k in kids(a) if k.id not in old]
    assert len(new) == 1 and new[0].prey == B
    # the main target leaves the area: the earliest remaining attacker; it comes back: a new arrival
    for k in kids(a):
        k.fails = 2
    chasing = [k for k in kids(a) if k.prey == B]
    b.hero = W.Mover(CX - 2500, CY)
    run(ws, 0.1)
    assert c.swarm.attackers == [A] and c.swarm.main == A and all(k.prey == A for k in kids(a))
    assert chasing and all(k.fails == 0 for k in chasing)
    b.hero = W.Mover(CX - 500, CY)
    run(ws, 5)
    assert c.swarm.attackers == [A] and all(k.prey == A for k in kids(a))
    teardown(ws)
    print('targets: first attacker, three failed attacks, agreement, main target gone: OK')


def test_no_other_in_reach():
    ws, c, _ = setup()
    w = ws[0]
    full(ws, c)
    n = kids(w)[0]

    def hold():
        n.mover, n.next_think = W.Mover(CX - 600, CY), time.time() + 5
    n.blocked = 0.0
    hold()
    run(ws, 7, hold)
    assert n.fails >= 3 and n.prey == ('h', w.hid) and n.engaged       # goes on after the one it has
    n.mover, n.next_think = W.Mover(CX + 300, CY), time.time() + 5
    run(ws, 1.5)
    assert n.fails == 0
    # the normal hit-and-run on a pilot standing still is no row of failures
    worst = [0]
    run(ws, 30, lambda: worst.__setitem__(0, max([worst[0]] + [k.fails for k in kids(w)])))
    assert worst[0] < 3, worst
    teardown(ws)
    print('no other attacker in reach: keeps its target; hit-and-run does not count as failing: OK')


def test_leave_and_return():
    ws, c, got = setup()
    w = ws[0]
    shoot(w, c)
    run(ws, 8)                                         # in the middle of the wave
    n = len(kids(w))
    assert 0 < n < MAX and is_open(c)
    w.hero = W.Mover(CX + 1700, CY)
    run(ws, 0.3)
    assert not is_open(c) and visual(got[0], c) == ['open', 'close'] and c.swarm.main is None and not c.swarm.attackers
    w.hero = W.Mover(CX + 400, CY)
    shots = len([1 for m, f in got[0] if m == 'AttackLaserRunCommand'])
    run(ws, 5)
    assert len(kids(w)) == n and all(k.passive and not k.engaged and k.prey is None for k in kids(w))
    w.hit_npc(kids(w)[0].id, 100, 1)                   # nor does a hit on one of them
    run(ws, 2)
    assert not any(k.engaged for k in kids(w)) and len([1 for m, f in got[0] if m == 'AttackLaserRunCommand']) == shots
    left = {k.id for k in kids(w)}
    shoot(w, c)                                        # a new attack: the ones left are on it at once and stay
    assert all(k.prey == ('h', w.hid) and 'lifetime' not in k.ab for k in kids(w))
    run(ws, 22)
    assert len(kids(w)) == MAX and left <= {k.id for k in kids(w)}
    # death ends it as well
    w.hero_dead = True
    run(ws, 0.3)
    assert not c.swarm.attackers and all(k.passive for k in kids(w))
    counts = []
    run(ws, 21, lambda: counts.append(len(kids(w))))
    assert counts[0] == MAX and counts[-1] == 0 and len(set(counts)) > 10, sorted(set(counts))       # one by one
    teardown(ws)
    print('leaving the area: closed, forgotten, a new attack starts it again: OK')


def test_cloak_and_emp():
    ws, c, _ = setup()
    w = ws[0]
    full(ws, c)
    cloaked = [True]
    w.items.cloaked = lambda: cloaked[0]
    run(ws, 3)
    assert all(k.engaged for k in kids(w))             # attacking ones ignore the cloak (player report)
    now = time.time()
    for k in kids(w):                                  # EMP-01 (combat_items.emp)
        k.engaged, k.blocked = False, now + 3
    run(ws, 5)
    assert not any(k.engaged for k in kids(w))         # the lock is gone, no new one on a cloaked ship
    cloaked[0] = False
    run(ws, 0.3)
    assert all(k.engaged for k in kids(w))
    teardown(ws)
    print('EMP and cloak: OK')


def test_cubikon_dies():
    ws, c, _ = setup()
    w = ws[0]
    full(ws, c)
    swarm = kids(w)
    shoot(w, c, 10 ** 9)
    assert not c.alive and len(kids(w)) == MAX
    run(ws, 25)
    assert kids(w) == swarm and all(k.engaged and 'lifetime' not in k.ab for k in swarm)      # defend the place, nothing new
    assert all(math.hypot(k.mover.x1 - CX, k.mover.y1 - CY) <= 1601 for k in swarm)
    w.hero = W.Mover(CX + 3000, CY)
    run(ws, 0.3)
    assert all(k.passive and k.prey is None for k in swarm)
    w.hero = W.Mover(CX + 300, CY)                     # flies through: ignored
    k = max(swarm, key=lambda n: n.ab['lifetime'])
    k.ab['lifetime'] += 30
    legs, counts = [], []

    def watch():
        counts.append(len(kids(w)))
        d = math.hypot(k.mover.x1 - CX, k.mover.y1 - CY)
        if not legs or legs[-1][:2] != (k.mover.x1, k.mover.y1):
            legs.append((k.mover.x1, k.mover.y1, d))
        assert not any(n.engaged for n in kids(w))
    run(ws, 21, watch)
    assert counts[0] == MAX and counts[-1] == 1 and len(set(counts)) > 10
    out = [d for _, _, d in legs]
    assert len(out) >= 6 and all(d == 0 for d in out[0::2]) and all(249 <= d <= 751 for d in out[1::2]), out
    run(ws, 35)
    assert not kids(w)
    teardown(ws)
    # everyone was gone already
    ws, c, _ = setup()
    w = ws[0]
    full(ws, c)
    w.hero = W.Mover(CX + 1700, CY)
    shoot(w, c, 10 ** 9)
    assert len(kids(w)) == MAX and all(n.passive for n in kids(w))
    run(ws, 21)
    assert not kids(w)
    teardown(ws)
    print('Cubikon destroyed: last place defended, then center and outward, vanishing one by one: OK')


def test_two_cubikons():
    ws, c, _ = setup()
    w = ws[0]
    c2 = w.spawn_npc_at('80', CX + 800, CY)
    full(ws, c)
    assert c2.swarm is None and all(k.guard[0] == c.id for k in kids(w))
    teardown(ws)
    print('a second Cubikon stays closed: OK')


def test_bot():
    ws, c, got = setup(x=CX, y=CY + 3000)
    w = ws[0]
    package = dict(name='swarm', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(3, 6, (0, 1, 0), 'tr'))
    MGR.ACTIVE = y = MGR.Manager(package, None, log=lambda *x: None)
    b = y.bots[0]
    b.k['gear']['ship'] = 'ship_goliath'
    b.loadout_changed()
    n = BG.BotShip(b, CX + 300, CY, time.time())
    w.npcs[n.id] = n
    b.body = n
    think, tick = BG.think, BG.tick
    BG.think = BG.tick = lambda *a: None                # it stands still; not on the manager's list of this map
    try:
        BG.hit_npc(w, n, c, 1000, time.time(), 1)
        run(ws, 7)
        assert kids(w) and all(k.prey == ('b', n.id) and k.bot_target == n.id and not k.engaged for k in kids(w))
        n.hp = n.shield = 10 ** 9
        run(ws, 5)
        assert n.hp + n.shield < 2 * 10 ** 9
        n.mover = W.Mover(CX + 2500, CY)
        run(ws, 0.3)
        assert all(k.passive and k.bot_target is None for k in kids(w)) and not is_open(c)
    finally:
        BG.think, BG.tick, MGR.ACTIVE = think, tick, None
    teardown(ws)
    print('a bot ship as the attacker: OK')


def test_map_left():
    ws, c, _ = setup()
    w = ws[0]
    full(ws, c)
    w.keep_state = True
    w.save_state()
    w2 = W.World(w.p, lambda m: None, lambda s: None, MAP, None, keep_state=True)
    assert w2.restore_state()
    w2.invulnerable = w2.running = True
    w2.hero = W.Mover(CX + 300, CY)
    run([w2], 21)
    assert not kids(w2) and not is_open(c) and c.id in w2.npcs
    shoot(w2, c)
    run([w2], 22)
    assert len(kids(w2)) == MAX
    print('leaving the map ends the encounter: OK')


def main():
    random.seed(7)
    test_start()
    test_replacements()
    test_targets()
    test_no_other_in_reach()
    test_leave_and_return()
    test_cloak_and_emp()
    test_cubikon_dies()
    test_two_cubikons()
    test_bot()
    test_map_left()
    print('OK: the Cubikon and its Protegits')


if __name__ == '__main__':
    main()
