"""Player reports #11, #12, #13 test (no client, at session level):
- #11 returning home from a gate: the exit portals have 'arrival' = 'station' (change_map lands at the target's station, not the centre); the
  EBL exit to Black Light is an exception;
- #12 Jump CPU: JP-01/JP-02 to the station, AJP-01 to a random place on the target map;
- #13 LoW: the entrance is in the bottom-left corner, the relays are at fixed places and the first is visible from the entrance on, waves
  at the spawn points on the route, a relay is not activated before its turn, the first relay opens the HQ healing zone (independent of the
  repair robot and of combat), the boss at HQ, the radio narrative (transmission_groupgate_* STM), red no-fly zones (NO_ACCESS POIs, aliens pass).
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_reports_20261026_d.py
"""
import inspect, json, math, os, re, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_reports_d_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import map_links as H            # noqa: E402
import map_layout as ML    # noqa: E402
import labyrinth as LAB        # noqa: E402
import low as LOW             # noqa: E402
from player_profile import Profile     # noqa: E402

L = LOW.L
STM = '0|A|STM|'


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))


def new_profile(name, map_id=5, faction=2):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, premium=True, factionId=faction)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY'])
    pr.sync_cargo()
    return pr


# ------------------------------------------------------------------ #11 and #12: return home, jump CPU
def return_from_gate():
    # every instance exit portal is the 'exit' gate that returns home and lands at the station; the EBL exit goes to Black Light, not the station
    src = {f: open(os.path.join(SERVER, f), encoding='utf8').read() for f in
           ('galaxy_gates.py', 'event_gate.py', 'arena.py', 'astral.py', 'mimesis.py', 'apotheosis.py', 'world_boss.py', 'ebl.py')}
    for f, text in src.items():
        calls = re.findall(r'exit=True[^)]*\)', text)
        assert calls, f
        for c in calls:
            assert ("arrival='station'" in c) == (f != 'ebl.py'), (f, c)
    pm = open(os.path.join(SERVER, 'pve_modes.py'), encoding='utf8').read()
    assert re.search(r"ExpeditionBackRequest':\s+return self\.jump\(GALAXY\.HOME_MAP[^\n]*, 'station'\)", pm)       # from Echoes home
    homes = [g for g in LAB.portals(430, 5) if g['target'] == 5]            # the return-home portal in the middle of each zone
    assert len(homes) == len(LAB.ZONES) and all(g['arrival'] == 'station' for g in homes), homes
    assert all(g['arrival'] != 'station' for g in LAB.portals(430, 5) if g['target'] != 5)

    pr = new_profile('exit')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    try:
        st = game.TEMPLATE.station(5)
        pos = lambda: (pr.d['position']['x'], pr.d['position']['y'])
        # from the gate home: to the station (not the middle of the map)
        s.change_map(5, dict(gateId=1, target=5, gate='alpha', exit=True, arrival='station'))
        assert pos() == (st['posX'], st['posY']) and not pr.d['position'].get('at_portal')
        assert pos() != H.arrival(51, 5, 2)
        # at a target without a station it lands next to the portal (old behaviour)
        s.change_map(200, dict(gateId=1, target=200, arrival='station'))
        assert pos() == H.arrival(5, 200, 2)
        # the old forms are not broken: the 'arrival' coordinate, an explicit position
        s.change_map(5, dict(gateId=1, target=5, arrival=(1234, 2345)))
        assert pos() == (1234, 2345)
        s.change_map(5, None, 'station')
        assert pos() == (st['posX'], st['posY'])
        # LoW's X-3 portals: bottom-left corner
        for m in (3, 7, 11):
            g = next(g for g in H.GATES[m] if g['target'] == 200)
            assert g['arrival'] == H.LOW_START == (1000, 11800), (m, g)
        s.change_map(200, next(g for g in H.GATES[7] if g['target'] == 200))
        assert pos() == H.LOW_START

        # #12: AJP-01 random on the target; JP-01/JP-02 to the station
        w5, h5 = H.map_size(5)
        seen = set()
        for _ in range(6):
            s.change_map(5, None, 'random')
            x, y = pos()
            assert 2000 <= x <= w5 - 2000 and 2000 <= y <= h5 - 2000 and (x, y) != (st['posX'], st['posY'])
            seen.add((x, y))
        assert len(seen) > 1, seen                                           # a different place at every jump
        s.change_map(5, None, 'station')
        assert pos() == (st['posX'], st['posY'])
    finally:
        if s.world:
            s.world.stop()
    print('return home from a gate (station), jump CPU (AJP random, JP station), LoW entrance: ok')


# ------------------------------------------------------------------ #13: LoW
def low_world(name):
    sent = []
    pr = new_profile(name)
    pr.d['ship'].update(hitMax=300000, hitPoints=300000)
    w = world.World(pr, sent.extend, lambda s: None, LOW.MAP, None)
    w.npcs.clear()
    w.hero = world.Mover(*H.LOW_START)
    return pr, w, sent


def stm(sent):
    return [f['message'][len(STM):] for n, f in sent if n == 'LegacyModule' and f['message'].startswith(STM)]


def asset_xy(f):
    return f['posX'], f['posY']


def low_data():
    # route: seven waves in order, four relays in order, the boss; spawn points and relays inside the map, outside the red zones
    route = L['route']
    assert [s[1] for s in route if s[0] == 'wave'] == list(range(len(L['waves']))) == list(range(len(L['spawn_points'])))
    assert [s[1] for s in route if s[0] == 'role'] == list(range(L['role']['count'])) == list(range(len(L['role']['places']))) and route[-1] == ['boss']
    assert [s[0] for s in route[:3]] == ['wave', 'wave', 'role']                  # wiki route: 2, 3 spawns -> 4 relays
    w, h = H.map_size(200)
    cx, cy = w // 2, h // 2
    for x, y in L['spawn_points'] + L['role']['places'] + [list(H.LOW_START), [cx, cy]]:
        assert 0 < x < w and 0 < y < h and not ML.blocked(200, x, y), (x, y)
    assert [tuple(p) for p in L['role']['places']] == [(2500, 2000), (6200, 11700), (18300, 10900), (18200, 4000)]
    assert L['role']['center']['radius'] == 1200 and 'adaptation' in L['_adaptation'] and 'heal_hp_per_sec' in L['_adaptation']
    # red no-fly zones: NO_ACCESS to the client, aliens pass (no wandering)
    pois = [m for m in game.TEMPLATE.map_world(200)['ready'] if m['_m'] == 'MapAddPOICommand']
    assert len(pois) == 6 and {m['poiType']['typeValue'] for m in pois} == {5}, pois
    assert sorted(m['poiId'] for m in pois) == ['LoWA', 'LoWB', 'LoWC', 'LoWD', 'LoWE', 'LoWF'] and not ML.navigates(200)
    assert all(len(m['shapeCoordinates']) == 8 for m in pois)
    st = [m for m in game.TEMPLATE.map_world(200)['ready'] if m['_m'] == 'SpaceStationCommand']
    assert [(m['type'], m['posX'], m['posY']) for m in st] == [(4, cx, cy)]
    # the left edge corridor is open: the straight path from the start to the first relay does not enter a red zone
    assert ML.clear(200, 1000, 11800, 2500, 2000)
    print('LoW data (route, spawn points, relay places, red zones): ok')


def low_flow():
    pr, w, sent = low_world('low_flow')
    low = LOW.Low(w)
    cx, cy = low.hq()
    assert (cx, cy) == (10500, 6550)
    # entrance narrative (radio from HQ) and the first relay visible at the entrance
    assert stm(sent)[:3] == ['groupgate_map_started', 'transmission_groupgate_mission_start_1', 'transmission_groupgate_mission_start_2']
    assert (low.relay['x'], low.relay['y']) == (2500, 2000) and not low.relay['defender'] and not low.alive()
    am = low.asset_msgs()
    assert [(n, asset_xy(f)) for n, f in am] == [('AssetCreateCommand', (2500, 2000))] and am[0][1]['type']['typeValue'] == LOW.RELAY_STATION
    assert [n for n, f in low.cleanup_msgs()] == ['AssetRemoveCommand']
    # a relay is not activated before the waves end (even when there is no pirate on the map): the client's text
    assert [f['message'] for n, f in low.asset_attackable(low.relay['uid'])] == [STM + 'msg_groupgate_cant_activate_relay_because_npcs_are_alive']
    assert low.step() == ('wave', 0)

    # waves 1 and 2: at the spawn points on the route (not around the player)
    for i in (0, 1):
        low.t = 0
        low.tick(time.time())
        tip, cnt = L['waves'][i]
        px, py = L['spawn_points'][i]
        assert pr.d['low']['wave'] == i + 1 and len(low.alive()) == cnt
        for x in low.alive():
            n = w.npcs[x]
            assert n.tip == tip and math.hypot(n.mover.pos(time.time())[0] - px, n.mover.pos(time.time())[1] - py) <= 250 + 40 * cnt + 1
        assert math.hypot(px - w.hero_pos()[0], py - w.hero_pos()[1]) > 2000
        low.t = 0
        low.tick(time.time())
        assert pr.d['low']['wave'] == i + 1                                  # a new one does not come while the previous ones live
        for x in list(low.alive()):
            w.kill(w.npcs[x])
    assert low.step() == ('role', 0)

    # first relay: the defender spawns when its turn comes; when the defender dies it can be hit (narrative: relay_station_1, then _2)
    low.t = 0
    low.tick(time.time())
    assert pr.d['low']['stage'] == 'role' and low.relay['defender'] and len(low.alive()) == 1
    assert 'transmission_groupgate_relay_station_1' in stm(sent) and 'transmission_groupgate_relay_station_2' not in stm(sent)
    rid = low.relay['uid']
    assert low.asset_attackable(rid)
    for x in list(low.alive()):
        w.kill(w.npcs[x])
    low.relay_tick(time.time())
    assert stm(sent).count('transmission_groupgate_relay_station_2') == 1 and low.asset_attackable(rid) == []
    # the HQ healing zone does not exist before the first relay
    zone_of = lambda: [f for n, f in sent if n == 'MapAddPOICommand' and f['poiId'] == LOW.POI_HQ]
    assert low.zone_msgs() == [] and zone_of() == []
    low.heal_next = 0
    pr.set_hull(hp=1000)
    w.hero = world.Mover(cx, cy)
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 1000
    # when a relay is full: the next relay appears at its fixed place, the HQ zone opens, narrative
    low.asset_hit(rid, L['role']['damage'])
    assert pr.d['low']['role'] == 1 and (low.relay['x'], low.relay['y']) == (6200, 11700) and low.relay['uid'] == rid + 1
    assert 'transmission_groupgate_relay_station_bypassed' in stm(sent) and 'msg_relaisstation_activated' in stm(sent)
    zone = zone_of()
    assert len(zone) == 1 and zone[0]['poiType']['typeValue'] == 4 and zone[0]['shapeCoordinates'] == [10500, 6550, 1200], zone
    assert any(n == 'AssetCreateCommand' and asset_xy(f) == (6200, 11700) for n, f in sent)
    assert [n for n, f in low.asset_msgs()] == ['AssetCreateCommand', 'MapAddPOICommand'] and low.step() == ('wave', 2)
    assert [n for n, f in low.cleanup_msgs()] == ['AssetRemoveCommand', 'MapRemovePOICommand']

    # HQ zone: heals without the repair robot, in the middle of combat too; does not heal outside the zone
    w.last_combat = time.time()
    assert not hasattr(low, 'regen') and 'low' not in inspect.getsource(world.World.repair_rate)      # not the robot's multiplier, a separate zone
    low.heal_next = 0
    pr.set_hull(hp=1000)
    i = len(sent)
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 1000 + L['role']['center']['heal_hp_per_sec']
    assert 'HitpointInfoCommand' in [n for n, f in sent[i:]] and stm(sent).count('transmission_groupgate_hq_1') == 1
    assert 'transmission_groupgate_hq_2' in stm(sent)
    low.heal_next = 0
    low.save(role=2)                                                         # each extra active relay increases the healing
    pr.set_hull(hp=1000)
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 1000 + int(L['role']['center']['heal_hp_per_sec'] * (1 + L['role']['center']['relay_increase']))
    low.heal_next = 0
    pr.set_hull(hp=1000)
    w.hero = world.Mover(cx + L['role']['center']['radius'] + 50, cy)
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 1000
    low.heal_next = 0
    w.hero = world.Mover(cx, cy)
    pr.set_hull(hp=300000)
    low.heal_tick(time.time())
    assert pr.d['ship']['hitPoints'] == 300000                               # no healing at full health (upper limit)

    # relay 2's turn: HQ's combat narrative (hq_fight)
    low.save(role=1, wave=6)
    low.relay = None
    low.show_relay()
    low.t = 0
    low.tick(time.time())
    assert low.step() == ('role', 1) and 'transmission_groupgate_hq_fight' in stm(sent), (low.step(), stm(sent))
    print('LoW flow (entrance, first relay, route, HQ zone, narrative): ok')


def low_boss():
    pr, w, sent = low_world('low_boss')
    low = LOW.Low(w)
    cx, cy = low.hq()
    low.save(stage='boss', role=4, wave=7)
    low.relay = None
    low.t = 0
    low.tick(time.time())
    assert low.step() == ('boss',) and low.boss in w.npcs and len(low.alive()) == 1 + L['escort'][1]
    fal = w.npcs[low.boss]
    assert fal.model == L['boss'] and math.hypot(fal.mover.pos(time.time())[0] - cx, fal.mover.pos(time.time())[1] - cy) <= 300
    assert all(math.hypot(w.npcs[x].mover.pos(time.time())[0] - cx, w.npcs[x].mover.pos(time.time())[1] - cy) <= 250 + 40 * L['escort'][1] + 1
               for x in low.alive())
    assert 'transmission_groupgate_boss_arrival' in stm(sent) and 'msg_boss_adds_spawn' in stm(sent)
    for x in list(low.alive()):
        w.kill(w.npcs[x])
    low.t = 0
    low.tick(time.time())
    assert pr.d['low']['stage'] == 'finished' and 'transmission_groupgate_mission_end' in stm(sent)
    assert any(g['gateId'] == LOW.EXIT_ID for g in w.gates)
    # the route derives from the counters: old records (seven waves done, relays continuing) carry on where they were
    assert low.step() is None
    for wave, role, step in ((0, 0, ('wave', 0)), (2, 0, ('role', 0)), (2, 1, ('wave', 2)), (5, 1, ('role', 1)), (7, 2, ('role', 2)),
                              (7, 3, ('role', 3)), (7, 4, ('boss',)), (7, 2, ('role', 2))):
        low.save(stage='wave', wave=wave, role=role)
        assert low.step() == step, (wave, role, low.step())
    print('LoW boss at HQ, around its escort, ending narrative, route derives from counters: ok')


def main():
    return_from_gate()
    low_data()
    low_flow()
    low_boss()
    print('OK: report #11 (return home from a gate to the station), #12 (AJP random, JP station), #13 (LoW: corner entrance, fixed relays, route, '
          'HQ healing zone, boss at HQ, narrative, red zones)')


if __name__ == '__main__':
    main()
