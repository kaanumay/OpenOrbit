"""Map layout test (no client; map_layout.py, data/map_layout.json): the pirate (5-1, 5-2, 5-3) and Black Light (1-BL, 2-BL,
3-BL) maps:
- obstacles are NO_ACCESS rectangles in the ready bundle (four corners), the fog of the Palladium area; it is encoded;
- portal places and the arrival places tied to the portal (5-X), the 5-4 portal at the top right, a random place from 5-3 to 4-4 (jump
  in a session); in X-BL the arrival is next to the return portal; portals and arrival places are outside the obstacles;
- 5-1: aliens spawn outside the obstacles, Palladium in the foggy area, mine fields (they hit the player, a new one is laid in the field);
- 5-2: the safe zone of the pirate base (BeaconCommand inPeaceArea; aliens do not spawn or attack);
- X-BL: in the Invoke and Mindfire lairs, an alien walks around the wall (waypoints do not cut the wall, the target is reached), the
  portal safe zone is small, the quest giver "!" is in place.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_map_layout.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_map_layout_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import map_links as H            # noqa: E402
import map_layout as ML    # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]


def wait_for(pred, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()
            return True
        time.sleep(0.05)
    return False


def encode_all(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, err)


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    tpl = game.TEMPLATE.maps.get('5')

    # ------------------------------------------------ obstacles: in the ready bundle, the official server's rectangle form (recording 2026-10-25)
    counts = {91: 59, 92: 51, 93: 87, 306: 20, 307: 46, 308: 32}
    for mid, n in counts.items():
        pois = [m for m in H.map_world(mid, tpl)['ready'] if m['_m'] == 'MapAddPOICommand' and m['poiType']['typeValue'] == ML.NO_ACCESS]
        assert len(pois) == n, (mid, len(pois))
        for m in pois:
            c = m['shapeCoordinates']
            if m['shape'] == ML.POLYGON:                                          # the body of the 5-2 station, an island of BL-2
                assert mid in (92, 307) and len(c) == 8, m
                continue
            assert m['shape'] == ML.RECTANGLE and len(c) == 8 and c[0] < c[2] and c[1] < c[5], m
            assert (c[3], c[4], c[6], c[7]) == (c[1], c[2], c[0], c[5]), m           # (x0,y0),(x1,y0),(x1,y1),(x0,y1)
        assert {m['design']['designValue'] for m in pois} == ({3, 0} if mid == 92 else {4} if mid == 91 else {3} if mid == 93 else {14}), mid
        encode_all(game.TEMPLATE.world_msgs(mid, 'ready'))
    for mid, mines in ((91, 2), (93, 1)):
        hz = H.map_world(mid, tpl)['ready']
        neb = [m for m in hz if m['_m'] == 'MapAddPOICommand' and m['poiId'] == 'ShieldDamage']
        assert len(neb) == 1 and neb[0]['poiType']['typeValue'] == ML.SHIELD_DAMAGE and neb[0]['design']['designValue'] == ML.NEBULA, neb
        assert [m['poiId'] for m in hz if m['_m'] == 'MapAddPOICommand' and m['poiType']['typeValue'] == ML.MINES] == \
            ['Mines%d' % (i + 1) for i in range(mines)], mid
    ez = [m for m in H.map_world(92, tpl)['ready'] if m['_m'] == 'MapAddPOICommand' and m['poiId'] == 'Equippable Zone']
    assert len(ez) == 1 and ez[0]['shape'] == 0 and ez[0]['shapeCoordinates'] == [10500, 6750, 750], ez
    assert not [m for m in H.map_world(29, tpl)['ready'] if m['_m'] == 'MapAddPOICommand']

    # ------------------------------------------------ portals and arrival places (official server recording)
    g = {x['key']: x for m in (29, 91, 92, 93) for x in H.GATES[m]}
    assert (g[91921]['x'], g[91921]['y'], g[91921]['arrival']) == (5200, 20600, (18200, 3600))          # MMO: alttaki
    assert (g[91923]['x'], g[91923]['y'], g[91923]['arrival']) == (5200, 6800, (18200, 10900))          # VRU: the upper one
    assert (g[92933]['x'], g[92933]['y'], g[92933]['arrival']) == (2800, 3600, (33900, 2500))
    assert g[29911]['arrival'] == (36800, 6800) and g[920040]['arrival'] == 'random'
    assert (g[990001]['x'], g[990001]['y']) == (19300, 3400)                    # 5-4: top right, every company's portal
    assert [(g[k]['x'], g[k]['y'], g[k]['only_company']) for k in (990006, 990007)] == [(19300, 1400, 1), (19300, 5400, 3)]
    assert all(g[k]['design'] == H.ENTRY_DESIGN and g[k]['decorations'] == [f]
               for k, f in ((29911, 1), (29912, 2), (91922, 2), (92933, 3), (920038, 1), (990001, 2)))
    assert 'design' not in g[80] and 'only_company' not in g[29911]       # 4-5: not a company portal; the 5-1 entrances are open to everyone
    old_faction = H.PLAYER_FACTION
    H.PLAYER_FACTION = 2
    try:
        jg = {f['gateId']: f for f in H.map_world(91, tpl)['ready'] if f['_m'] == 'JumpgateCreateCommand'}
        assert len(jg) == 6, jg                                                   # 3 entrances + 3 one-way arrivals
        seen = sorted((f['designId'], f['decoratorAssetTypes'][0], f['isVisibleOnMinimap'], f['showBubble']) for f in jg.values())
        assert seen == [(51, 1, False, False), (51, 2, True, True), (51, 3, False, False),
                        (52, 1, False, False), (52, 2, False, False), (52, 3, False, False)], seen
        assert {(f['x'], f['y']) for f in jg.values() if f['designId'] == 52} == {(36800, 6800), (39100, 13700), (36800, 20600)}
        assert H.gates(91, 2)[0]['key'] == 91922                                  # its own company's first (the other companies' are skipped too)
        assert all(f['isVisibleOnMinimap'] for f in H.map_world(29, tpl)['ready'] if f['_m'] == 'JumpgateCreateCommand'
                   and f['designId'] == H.ENTRY_DESIGN)
    finally:
        H.PLAYER_FACTION = old_faction
    for k, dest in ((91921, 92), (91922, 92), (91923, 92), (92931, 93), (92932, 93), (92933, 93), (29911, 91), (29912, 91),
                    (29913, 91)):
        assert not ML.blocked(dest, *g[k]['arrival'], 300), (k, g[k]['arrival'])
    for mid in counts:
        for x in H.GATES[mid]:
            assert not ML.blocked(mid, x['x'], x['y'], 300), (mid, x)
    for _ in range(30):
        x, y = H.random_arrival(16)
        assert 2000 <= x <= 40000 and 2000 <= y <= 24200, (x, y)
    # X-BL: portals in their places on the mini map, the arrival next to the return portal
    assert H.arrival(20, 306) == (700, 11550) and H.arrival(307, 306) == (7600, 1350) and H.arrival(306, 308) == (1450, 12450)
    assert H.arrival(24, 307) == (593, 5884) and H.arrival(307, 24) == (11084, 11084) and H.arrival(28, 308) == (14050, 3200)
    for mid, kind in ((306, 34), (307, 34), (308, 34), (92, 52)):         # the quest giver "!" and the pirate trader in their places in the layout
        a = next(a for a in H.map_world(mid, tpl)['entry'] if a['_m'] == 'AssetCreateCommand')
        pos = ML.structure_asset(mid)[0] or ML.structure_pos(mid)
        assert a['type']['typeValue'] == kind and (a['posX'], a['posY']) == pos, (mid, a)
        zone = [m for m in H.map_world(mid, tpl)['ready'] if m['_m'] == 'MapAddPOICommand' and m['poiId'].endswith('-%d' % a['assetId'])
                or m['_m'] == 'MapAddPOICommand' and m['poiId'] == 'questGiver_%d' % a['assetId']]
        assert len(zone) == 1 and zone[0]['shapeCoordinates'] == [pos[0], pos[1], 290 if mid == 92 else 150], (mid, zone)
    st = next(m for m in H.map_world(92, tpl)['ready'] if m['_m'] == 'SpaceStationCommand')
    assert (st['posX'], st['posY'], st['peaceRadius'], st['type']) == (10500, 6750, 1500, 6), st

    # ------------------------------------------------ 2-8 outpost (official server recording: the 2-1 base rotated by -45 degrees)
    w24 = H.map_world(24, tpl)
    real = {'HQ': (10500, 2000), 'Hangar': (11263, 2763), 'RepairDock': (11263, 1236), 'OreTrade': (9736, 1236),
            'Reginald Crowley': (9736, 2763), 'StationTurret_Small_13': (12300, 2000), 'StationTurret_Large_1': (10812, 3772)}
    got = {a['userName']: a for a in w24['entry'] if a['_m'] == 'AssetCreateCommand'}
    for n, (x, y) in real.items():
        assert abs(got[n]['posX'] - x) <= 2 and abs(got[n]['posY'] - y) <= 2, (n, got[n])
    assert got['Reginald Crowley']['factionId'] == 0 and got['Reginald Crowley']['designId'] == 7 and got['HQ']['factionId'] == 2
    zones = {m['poiId']: m['shapeCoordinates'] for m in w24['ready'] if m['_m'] == 'MapAddPOICommand'}
    assert len(zones) == 6 and zones['questGiver_%d' % got['Reginald Crowley']['assetId']][2] == 200, zones
    assert zones['mapAssetRangeZone-%d' % got['Hangar']['assetId']][2] == 212
    assert [(f['x'], f['y']) for f in w24['ready'] if f['_m'] == 'JumpgateCreateCommand' and f['gateId'] == H.GATE_ID_BASE + 70004] == \
        [(11084, 11084)]
    # gate and mode portals in their places on the official server by design (2-1, 2-8)
    w5 = world.World(pr, lambda m: None, lambda s: None, 5, game.TEMPLATE.station(5))
    for design, pos in ((306, (17000, 6900)), (2, (16500, 2000)), (54, (16700, 4400)), (307, (17100, 5000)), (304, (10700, 3000))):
        f = w5.fit_gate(dict(gateId=1000 + design, x=9300, y=3000, designId=design))
        assert (f['x'], f['y']) == pos, (design, f)
    w24w = world.World(pr, lambda m: None, lambda s: None, 24, game.TEMPLATE.station(24))
    assert (lambda f: (f['x'], f['y']))(w24w.fit_gate(dict(gateId=1, x=9300, y=10100, designId=306))) == (13500, 6500)
    assert not [m for m in game.TEMPLATE.world_msgs(5, 'ready') if m[0] == 'JumpgateCreateCommand' and m[1]['designId'] in (300, 304)]

    # ------------------------------------------------ 5-1: spawning, Palladium, mine fields
    sent = []
    w = world.World(pr, sent.extend, lambda s: None, 91, None)
    w.start()
    try:
        assert not ML.navigates(91)                                            # on the pirate map aliens go straight as before
        with w.lock:                                                           # where they spawned (the start of their first move):
            assert all(not ML.blocked(91, n.mover.x0, n.mover.y0, 300) for n in w.npcs.values())   # a busy machine lets them fly on
        pal = [o for o in w.ores.values() if o['tip'] == 8]
        a = ML.of(91)['palladium']['area']
        assert len(pal) == 50 and all(a[0] <= o['x'] <= a[2] and a[1] <= o['y'] <= a[3] and not ML.blocked(91, o['x'], o['y'], 150)
                                      for o in pal), len(pal)
        mines = {h: m for h, m in w.items.mines.items() if m.get('area')}
        assert 250 <= len(mines) <= 300, len(mines)
        assert all(ML.mine_field_of(91, m['x'], m['y']) and not ML.blocked(91, m['x'], m['y']) for m in mines.values())
        assert len([f for n, f in sent if n == 'AddMineCommand' and f['typeId'] == 1]) == len(mines)
        encode_all([m for m in sent if m[0] == 'AddMineCommand'][:3])
        h, m = next(iter(mines.items()))
        hp0 = pr.d['ship']['hitPoints']
        i = len(sent)
        with w.lock:
            w.hero = world.Mover(m['x'] + 50, m['y'])
            w.items.mine_tick(time.time())
        assert h not in w.items.mines and pr.d['ship']['hitPoints'] < hp0
        assert any(n == 'LegacyModule' and f['message'] == '0|n|MIN|%s' % h for n, f in sent)
        assert any(n == 'AttackHitCommand' and f['attackerId'] == 0 for n, f in sent)
        boom = len([f for n, f in sent[i:] if n == 'LegacyModule' and f['message'].startswith('0|n|MIN|')])   # the mine next to it can explode too

        def area_mines():
            with w.lock:
                return [x for x in w.items.mines.values() if x.get('area')]

        with w.lock:
            left = len(area_mines())
            w.hero = world.Mover(38000, 13000)
            w.timers = [(0, f) if getattr(f, '__name__', '') == 'again' else (t, f) for t, f in w.timers]
        assert wait_for(lambda: len(area_mines()) == left + boom, 3)
        new = area_mines()[-1]
        assert ML.mine_field_of(91, new['x'], new['y']) == ML.mine_field_of(91, m['x'], m['y'])
        assert len(w.items.mine_msgs()) == left + boom                            # again when the map is reloaded
    finally:
        w.stop()

    # ------------------------------------------------ 5-2: the safe zone of the pirate base
    sent = []
    w = world.World(pr, sent.extend, lambda s: None, 92, game.TEMPLATE.station(92))
    w.map_msgs = lambda: game.TEMPLATE.world_msgs(92, 'entry')
    w.start()
    try:
        cx, cy = ML.structure_pos(92)
        assert w.in_peace(cx, cy) and w.in_peace(cx + 1400, cy) and not w.in_peace(cx + 1600, cy)
        assert all(not ML.in_safe(92, *n.mover.pos(time.time()), 700) for n in w.npcs.values())
        assert not w.items.mines                                                 # no mine field in 5-2
        with w.lock:                                                             # the start is in the portal's zone: first outside the zone
            w.hero = world.Mover(cx + 2500, cy)
            w.check_gates(time.time())
        assert not w.gate_peace
        i = len(sent)
        with w.lock:
            w.hero = world.Mover(cx + 1000, cy)
            w.check_gates(time.time())
        bc = [f for n, f in sent[i:] if n == 'BeaconCommand'][-1]
        assert bc['inPeaceArea'] is True, bc
        x = next(n for n in w.npcs.values() if w.aggressive(n))
        with w.lock:
            x.mover, x.engaged, x.next_think = world.Mover(cx + 1900, cy), False, 0
            w.think(x, time.time())
        assert not x.engaged                                                     # does not attack the player on the base
        i = len(sent)
        with w.lock:
            w.hero = world.Mover(cx + 2500, cy)
            w.check_gates(time.time())
        assert [f for n, f in sent[i:] if n == 'BeaconCommand'][-1]['inPeaceArea'] is False
    finally:
        w.stop()

    # ------------------------------------------------ X-BL: lairs, walking around, the small portal safe zone
    for mid in (306, 307, 308):
        w = world.World(pr, lambda m: None, lambda s: None, mid, None)
        w.start()
        try:
            L = ML.lairs(mid)
            inv = sorted((n.mover.x1, n.mover.y1) for n in w.npcs.values() if n.tip == '221')
            mf = [(n.mover.x1, n.mover.y1) for n in w.npcs.values() if n.tip == '225']
            assert inv == sorted(tuple(p) for p in L['221']) and mf == [tuple(L['225'][0])], (mid, inv, mf)
            # where they spawn is 300 from the wall (random_spot); while walking around they can come up to NAV_PAD, they do not enter the wall
            assert all(not ML.blocked(mid, *n.mover.pos(time.time()), 0) for n in w.npcs.values() if n.tip not in ('221', '225'))
        finally:
            w.stop()
    assert ML.navigates(306)
    x, y, tx, ty = 3000, 4000, 12000, 4000              # 1-BL: from the left of the vertical wall to the right (the way is through the gap at the bottom)
    assert not ML.clear(306, x, y, tx, ty)
    for step in range(60):
        nx, ny = ML.waypoint(306, 21000, 13100, x, y, tx, ty)
        assert ML.clear(306, x, y, nx, ny, ML.NAV_PAD), (step, (x, y), (nx, ny))
        x, y = nx, ny
        if (x, y) == (tx, ty):
            break
    assert (x, y) == (tx, ty), (x, y)
    sent = []
    w = world.World(pr, sent.extend, lambda s: None, 306, None)
    w.start()
    try:
        imp = next(n for n in w.npcs.values() if n.tip == '213')
        with w.lock:
            imp.mover, imp.engaged, imp.next_think = world.Mover(5900, 3000), True, 0
            w.hero = world.Mover(7300, 3000)
            w.view_tick(time.time())
            i = len(sent)
            w.think(imp, time.time())
        mv = [f for n, f in sent[i:] if n == 'MoveCommand' and f['userId'] == imp.id][-1]
        assert ML.clear(306, 5900, 3000, mv['x'], mv['y'], ML.NAV_PAD) and mv['y'] > 4000, mv        # does not cut the wall: walks around from below
    finally:
        w.stop()
    # 2-BL (live 2026-10-25): the player is above the horizontal wall strip, the alien below; the chase point fell on the wall on the alien's side,
    # the alien waited below the wall (the grid's margin also closed the 300-unit passage at the left edge, and when no path was found
    # it went through the wall). Now the first waypoint is the left passage; no step cuts the wall (it gives up the chase beyond 2,500 units
    # like every alien).
    sent = []
    w = world.World(pr, sent.extend, lambda s: None, 307, None)
    w.start()
    try:
        imp = next(n for n in w.npcs.values() if n.tip == '213')
        x, y = 5000, 10450
        with w.lock:
            w.hero = world.Mover(5000, 9450)
        moves = []
        for step in range(30):
            with w.lock:
                imp.mover, imp.next_think = world.Mover(x, y), 0
                if step == 0:
                    imp.engaged = True
                w.view_tick(time.time())
                i = len(sent)
                w.think(imp, time.time())
            mv = [f for n, f in sent[i:] if n == 'MoveCommand' and f['userId'] == imp.id]
            if not mv:
                break
            assert ML.clear(307, x, y, mv[-1]['x'], mv[-1]['y'], pad=0), (step, (x, y), mv[-1])
            x, y = mv[-1]['x'], mv[-1]['y']
            moves.append((x, y))
        bw = next(e for e in ML.of(307)['obstacles'] if e[0] == 'BottomWall1')      # it starts 471 units inside from the left edge
        assert moves and moves[0][0] <= bw[1] and moves[0][1] > bw[4], moves[:3]    # the first waypoint: the mouth of the left passage
    finally:
        w.stop()
    own = {1: 306, 2: 307, 3: 308}[pr.d['pilot']['factionId']]
    w = world.World(pr, lambda m: None, lambda s: None, own, None)
    gx, gy = w.gates[0]['x'], w.gates[0]['y']
    assert w.near_gate_peace(gx, gy + 400) and not w.near_gate_peace(gx, gy + 700)      # "very small" (FR70)

    # ------------------------------------------------ session: a random place from 5-3 to 4-4
    pr.d['pilot']['level'] = 30
    gate = next(x for x in H.gates(93, pr.d['pilot']['factionId']))
    pr.d['position'].update(mapId=93, x=gate['x'], y=gate['y'])
    game.PROFILE = pr
    H.JUMP_DELAY_SEC = 0.3
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    try:
        assert s.world.map_id == '93'
        hz = [f for t, n, f in sock.msgs if n == 'MapAddPOICommand']
        assert len([f for f in hz if f['poiType']['typeValue'] == ML.NO_ACCESS]) == 87, len(hz)    # sent to the client
        assert wait_for(lambda: s.world.near_gate is not None, 3)
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        assert wait_for(lambda: 'ShipInitializationCommand' in sock.names(i)), sock.names(i)[:10]
        si = next(f for t, n, f in sock.msgs[i:] if n == 'ShipInitializationCommand')
        assert si['mapId'] == 16 and (si['x'], si['y']) != (21000, 13100) and 2000 <= si['x'] <= 40000, si
    finally:
        if s.world:
            s.world.stop()
    print('OK: obstacle POIs (5-X, X-BL), Palladium fog, portal and arrival places, 5-4 portal, 5-1 spawn/Palladium/mine '
          'fields, 5-2 pirate base safe zone, X-BL lairs and walking around, portal safe zone, 5-3 -> 4-4 random arrival')


if __name__ == '__main__':
    main()
