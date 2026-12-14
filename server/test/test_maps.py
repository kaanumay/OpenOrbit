"""All-maps test (no client): NPC spawning and encoding on every map, maps with a station, big maps,
a stationary NPC, the loop on a map without NPCs, the safe zone around a portal (NPCs do not attack, do not wait), the 2-2 -> 2-4 jump and
on death in 2-4 repair at the station on the death screen: spawning at the 2-1 station.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_maps.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_maps_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import map_links as H            # noqa: E402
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
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def encode_all(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, err)


def main():
    H.JUMP_DELAY_SEC = 0.3
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    cfg = world.CFG

    # the training portal of 2-1 (designId 55 in the record; there is no training map, the jump says "Jump not possible"): not sent after level 10
    # (user report 2026-10-24)
    pr.d['position']['mapId'] = 5
    frugality = lambda: [f for n, f in game.TEMPLATE.batch('ready', pr) if n == 'JumpgateCreateCommand' and f['gateId'] == H.TUTORIAL_GATE]
    pr.d['pilot']['level'] = 9
    assert frugality() and frugality()[0]['designId'] == 55
    pr.d['pilot']['level'] = 10
    gates = [f['gateId'] for n, f in game.TEMPLATE.batch('ready', pr) if n == 'JumpgateCreateCommand']
    assert not frugality() and len(gates) == 1, gates                                   # 2-2 (the server adds Echoes and Trinity)

    # every map: types, counts, models, positions inside the map, messages encode
    total = 0
    for mid, m in sorted(cfg['maps'].items(), key=lambda x: int(x[0])):
        sent = []
        w = world.World(pr, sent.extend, lambda s: None, int(mid), game.TEMPLATE.station(mid))
        w.start()
        try:
            want = sum(g['count'] for g in m['npc'])
            assert len(w.npcs) == want and want > 0, (mid, len(w.npcs), want)
            assert all(0 < n.mover.x1 < w.map_w and 0 < n.mover.y1 < w.map_h for n in w.npcs.values()), mid
            creates = [f for n, f in sent if n == 'ShipCreateCommand']
            assert {c['userId'] for c in creates} == w.visible, mid                 # those within sight
            assert {n.model for n in w.npcs.values()} == {cfg['types'][g['tip']].get('model', g['tip']) for g in m['npc']}, mid
            encode_all(sent)
            encode_all([w.ship_create(n) for n in w.npcs.values()])
            encode_all([w.selection(next(iter(w.npcs.values())))])
            encode_all(game.TEMPLATE.world_msgs(mid, 'entry') + game.TEMPLATE.world_msgs(mid, 'ready'))
            total += len(w.npcs)
        finally:
            w.stop()
    assert len(cfg['maps']) == 37            # + 5-4 and the Cubikon Graveyard (Phase 4)

    # structures outside the station (wiki): Mission Control (quest giver) in X-5 and X-BL, Trader in 5-2 (refinery; trade next to it)
    tpl = game.TEMPLATE.maps.get('5')
    for mid, kind in ((17, 34), (21, 34), (25, 34), (306, 34), (307, 34), (308, 34), (92, 52)):        # 52: invisible refinery
        assets = [a for a in H.map_world(mid, tpl)['entry'] if a['_m'] == 'AssetCreateCommand']
        assert [a['type']['typeValue'] for a in assets] == [kind], (mid, assets)
        gs = H.gates(mid)
        # official server record 2026-10-27: 1-5's Mission Control is 1,500 units from the 4-4 portal (harita_duzeni.json structures)
        assert min(math.hypot(assets[0]['posX'] - g['x'], assets[0]['posY'] - g['y']) for g in gs) >= 1500, mid
    # the Trader of 5-2 is a visible pirate station (station_6; the refinery alone is not drawn, live trial); not a repair place; its safe zone
    # (user report 2026-10-25); its position, safe zone (1,500) and trade point are as in the official server record
    ss = [m for m in H.map_world(92, tpl)['ready'] if m['_m'] == 'SpaceStationCommand']
    tr0 = next(a for a in H.map_world(92, tpl)['entry'] if a['_m'] == 'AssetCreateCommand')
    assert [(m['type'], m['peaceRadius'], m['posX'], m['posY']) for m in ss] == [(6, 1500, 10500, 6750)], ss
    assert (tr0['posX'], tr0['posY']) == (9990, 6622), tr0
    assert game.TEMPLATE.station(92) is None and game.TEMPLATE.station(5)['type'] == 2
    tw = world.World(pr, lambda m: None, lambda s: None, 92, game.TEMPLATE.station(92))
    tw.map_msgs = lambda: game.TEMPLATE.world_msgs(92, 'entry')
    tw.start()
    try:
        tr = next(a for a in tw.assets if a[3] == 'ttip_ore_trade')
        with tw.lock:
            tw.hero = world.Mover(tr[1] + 200, tr[2])
            assert tw.at_trade() and tw.trade_info()[1]['type'] == world.TRADE_PIRATE      # pirate trader (Palladium exchange)
            tw.hero = world.Mover(tr[1] + 1500, tr[2])
            assert not tw.at_trade()
    finally:
        tw.stop()
    # X-BL models (the client's Unity game.xml npcId -> model): Purpose XXI 214 (the official server sends 213), Attend IX 217,
    # Invoke XVI 221, Behemoth 225; the names have two backslashes (record 2026-10-25)
    tip = cfg['types']
    assert (tip['214']['name'], tip['214']['npc_id'], tip['214']['model']) == ('\\\\ Purpose XXI //', 174, '213')
    assert tip['213']['npc_id'] == 175
    assert [tip[k]['npc_id'] for k in ('217', '221', '225')] == [176, 177, 178] and tip['npc121']['model'] == '115'

    # stations: X-1 and X-8, company by map; the safe zone around the station
    for mid, fac in H.STATION_MAPS.items():
        st = game.TEMPLATE.station(mid)
        hq = next(m for m in game.TEMPLATE.map_world(mid)['entry'] if m.get('userName') == 'HQ')
        assert st and hq['factionId'] == fac and (hq['posX'], hq['posY']) == (st['posX'], st['posY']), (mid, st, hq)
        w = world.World(pr, lambda m: None, lambda s: None, mid, st)
        own = fac == pr.d['pilot'].get('factionId')                  # the base of an enemy company is not a safe zone (E7)
        assert w.in_peace(st['posX'], st['posY']) == own and not w.in_peace(10500, 6500), mid
    assert game.TEMPLATE.station(8) is None and game.TEMPLATE.station(16) is None

    # big maps (scaleFactor 2): size and portals double
    w = world.World(pr, lambda m: None, lambda s: None, 91, None)
    assert (w.map_w, w.map_h) == (42000, 26200)
    assert max(g['x'] for g in H.gates(29)) > 21000

    # stationary NPC (Cubikon): does not wander
    sent = []
    w = world.World(pr, sent.extend, lambda s: None, 22, None)
    w.start()
    try:
        cub = next(n for n in w.npcs.values() if n.tip == '80')
        cub.next_think = 0
        i = len(sent)
        w.think(cub, time.time())
        assert not [f for n, f in sent[i:] if n == 'MoveCommand' and f['userId'] == cub.id]
    finally:
        w.stop()

    # the loop also works on a map without an NPC list (for portals)
    saved = cfg['maps'].pop('8')
    try:
        w = world.World(pr, lambda m: None, lambda s: None, 8, None)
        w.start()
        assert w.running and not w.npcs
        w.stop()
    finally:
        cfg['maps']['8'] = saved

    # session: jump from 2-2 to 2-4; on death in 2-4 spawn at the 2-1 station
    pr.d['position'].update(mapId=6, x=18500, y=11500)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    try:
        assert s.world.map_id == '6'
        # level limit (the client's maps-config.xml: X-3 level 2 for your own company): no jump at level 1, the client's text
        pr.d['pilot']['level'] = 1
        assert H.level_required(8, 2) == 2 and H.level_required(4, 2) == 5 and H.level_required(1, 2) == 16
        assert H.level_required(16, 2) == 9 and H.level_required(51, 2) == 0
        assert wait_for(lambda: s.world.near_gate is not None, 3)
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        time.sleep(0.3)
        assert 'JumpInitiatedCommand' not in sock.names(i) and not s.world.jumping
        assert [f['message'] for t, n, f in sock.msgs[i:] if n == 'LegacyModule'] == ['0|A|STM|jumplevelfalse|%!|2']
        pr.d['pilot']['level'] = 2
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        assert wait_for(lambda: 'ShipInitializationCommand' in sock.names(i)), sock.names(i)[:10]
        si = next(f for t, n, f in sock.msgs[i:] if n == 'ShipInitializationCommand')
        assert si['mapId'] == 8, si
        i = len(sock.msgs)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        w = s.world
        assert w.map_id == '8' and w.station is None
        types = {f['typeId'] for t, n, f in sock.msgs[i:] if n == 'ShipCreateCommand'}
        allt = {n.model for n in w.npcs.values()}
        assert allt == {'71', '73', '74', '75', '25', '46'} and types <= allt, (allt, types)   # Lordakia, Mordon, Sibelon, Saimon, Boss Saimon, Boss Sibelon
        assert 'SpaceStationCommand' not in sock.names(i)
        # safe zone around the portal (record: inPeaceArea true at 818 units, false at 1171): an aggressive NPC does not attack
        bc = [f for t, n, f in sock.msgs if n == 'BeaconCommand'][-1]
        assert bc['inPeaceArea'] is True and bc['nearJumpGate'] is True, bc
        gx, gy = pr.d['position']['x'], pr.d['position']['y']
        lord = next(n for n in w.npcs.values() if n.tip == '71')
        lord.mover = world.Mover(gx + 300, gy)
        lord.next_think = 0
        with w.lock:
            w.view_tick(time.time())                 # the moved NPC comes into sight (its movement goes to the client)
        assert lord.id in w.visible
        i = len(sock.msgs)
        w.think(lord, time.time())
        assert not lord.engaged and w.in_peace(gx + 900, gy) and not w.in_peace(gx + 1300, gy)
        def leaves(i):
            """The first MoveCommand of the Lordakia going away from the zone. If the route to a randomly chosen target crosses the zone the NPC stays
            in place on that step (world.think: stop_npc_motion, timeToTarget 0, thinks again after 2 s), the world loop picks a new target: at most 40 steps."""
            for _ in range(40):
                mv = next((f for t, n, f in sock.msgs[i:] if n == 'MoveCommand' and f['userId'] == lord.id and f['timeToTarget'] > 0), None)
                if mv:
                    return mv
                lord.next_think = 0
                w.think(lord, time.time())
            raise AssertionError('the NPC did not move away from the zone')
        # an NPC inside the zone does not wait in front of the portal: it goes away from the safe zone and from the player
        mv = leaves(i)
        assert not w.near_zone(mv['x'], mv['y'], 500) and abs(mv['x'] - gx) + abs(mv['y'] - gy) > 2000, mv
        # a chasing NPC lets go and moves away when the player enters the zone
        lord.mover, lord.engaged, lord.next_think = world.Mover(gx + 1300, gy), True, time.time() + 5
        i = len(sock.msgs)
        w.think(lord, time.time())
        assert not lord.engaged
        # an NPC that lets go because of the zone does not flee far: it goes to the edge of the zone (real record: 91-150 units beyond) and waits 6-13 s
        # (report #14, 2026-10-26; details in the 2026-10-26 report tests); once waiting it wanders a short way from the zone
        mv = leaves(i)
        gate = min(w.gates, key=lambda g: math.hypot(g['x'] - gx, g['y'] - gy))
        edge = math.hypot(mv['x'] - gate['x'], mv['y'] - gate['y']) - H.GATE_PEACE_RADIUS
        assert 89 <= edge <= 151 and not w.in_peace(mv['x'], mv['y']), (edge, mv)
        assert 6 <= lord.next_think - time.time() <= 13, lord.next_think - time.time()
        assert all(not w.in_peace(*n.mover.pos(time.time())) or n is lord for n in w.npcs.values())    # does not spawn in the safe zone
        i = len(sock.msgs)
        w.hero = world.Mover(gx + 1500, gy)
        assert wait_for(lambda: any(n == 'BeaconCommand' and f['inPeaceArea'] is False for t, n, f in sock.msgs[i:]), 3)
        lord.mover = world.Mover(gx + 1800, gy)
        w.think(lord, time.time())
        assert lord.engaged
        # Sibelon is aggressive too; it notices at 1000 units and chases even when frozen (--near-npc)
        sib = next(n for n in w.npcs.values() if n.tip == '74')
        with w.lock:                     # keep the world loop out (it too may start the chase and send the movement)
            sib.mover, sib.next_think, sib.engaged = world.Mover(gx + 1500, gy + 800), time.time() + 600, False
            w.view_tick(time.time())
            i = len(sock.msgs)
            w.think(sib, time.time())
        assert sib.engaged and any(n == 'MoveCommand' and f['userId'] == sib.id for t, n, f in sock.msgs[i:])
        for n in w.npcs.values():
            n.engaged = False; n.next_think = time.time() + 999
        with w.lock:
            msgs = []
            w.hero_death(msgs, sib)
        ks = dict(msgs)['KillScreenPostCommand']
        assert [o['repairType']['repairTypeValue'] for o in ks['options']] == [1, 2, 3]       # at the station, at the portal, in place
        encode_all(msgs)
        # repair at the station: on a map without a station, at the company's main map
        i = len(sock.msgs)
        s.on_packet('KillScreenRepairRequest', 255, {'selection': {'_': 'KillScreenOptionTypeModule', 'repairTypeValue': 1},
                                                     'requestModule': None}, None)
        assert wait_for(lambda: 'ShipInitializationCommand' in sock.names(i), 8), sock.names(i)[:10]
        si = next(f for t, n, f in sock.msgs[i:] if n == 'ShipInitializationCommand')
        st = game.TEMPLATE.station(5)
        assert (si['mapId'], si['x'], si['y']) == (5, st['posX'], st['posY']), si
        assert si['hitPoints'] == si['hitMax'], si
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert s.world.map_id == '5' and s.world.in_station()
    finally:
        if s.world:
            s.world.stop()
    print('OK: %d maps, %d NPCs spawned and encoded; 6 maps with a station, big maps, stationary NPC, map without NPCs, '
          'safe zone of the portal (NPCs do not attack, do not wait), the 2-2 -> 2-4 jump and respawn on the main map (%d messages)' % (len(cfg['maps']), total, len(sock.msgs)))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
