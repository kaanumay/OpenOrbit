"""World test (roadmap E7; no client, session level):
- keyed boxes: Astral, Prime Astral, Apocalypse, Perseus' Blessing on the maps; Prometheus and Laurel do not spawn
  without their events in the calendar; the keyless text, opening with a key, the HUD counter, the money reward (EP); the key counters from the profile at login;
- boss chests: when Invoke XVI and Mindfire Behemoth die 5 / 8 chests from the best tier, contents;
- enemy base (safe zone, station, no refinery; entry beacon), the X-8 outpost (AssetType 47-58), the reward penalty on their own X-1,
  the portal DMZ (the maps of their own company; none on 4-1..4-4, 15 s on 4-5);
- Mimesis invasion (2-3 in Mimesis Mutiny: spawn, clones, Kamikaze at 50%, explosion, Reflector radiation, Mimesis Box),
  the Phasing Cyborg's EBL wave;
- LoW: the relay does not activate while pirates are on the map (the client's texts), HQ in the middle (station_4).
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_world_gaps.py
"""
import json, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_e7_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import loot as LOOT          # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            with self.lock:
                self.msgs.append((name, f))

    def all(self, i, name):
        return [f for n, f in self.msgs[i:] if n == name]

    def legacy(self, i):
        return [f['message'] for n, f in self.msgs[i:] if n == 'LegacyModule']


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()
            return True
        time.sleep(0.05)
    return False


def new_profile(name, map_id=1, level=25):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=level, premium=True)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY'])
    pr.sync_cargo()
    return pr


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.req('VersionRequest', version='x')
        self.req('LoginRequest')
        self.req('ReadyRequest', readyTypeStr='', readyType=1)

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def mark(self):
        return len(self.sock.msgs)

    def stop(self):
        if self.s.world:
            self.s.world.stop()


# ------------------------------------------------------------------ keyed boxes and boss chests
def open_now(w, h, b):
    """Opening a booty box without waiting (loot.OPEN_SEC): the ship is next to the box, the time is up."""
    w.hero = world.Mover(b['x'], b['y'])
    if not w.open_booty(h, b):
        return False
    w.opening['end_time'] = 0
    w.booty_tick(time.time())
    return True


NEW = {'ASTRAL_BOOTY_BOX': ('resource_booty-key-astral', 'BKA'), 'ASTRAL_PRIME_BOOTY_BOX': ('resource_booty-key-astral-prime', 'BKAP'),
       'MASQUE_BOOTY_BOX': ('resource_booty-key-masque', 'BKM'), 'PERSEUS_BLESSING_BOOTY_BOX': ('resource_booty-key-perseus', 'BKPG'),
       'PROMETHEUS_BOOTY_BOX': ('resource_booty-key-prometheus', 'BKPR'), 'LAUREL_BOX': ('resource_booty-key-laurel', 'BKLL')}


def boxes():
    for kind, (key, code) in NEW.items():
        b = LOOT.BOXES[kind]
        assert b['key'] == key and b['code'] == code and b['reward'] and b['missing_message'].endswith(key.split('booty-key-')[1]), kind
        assert all(isinstance(r[0], str) and r[2] > 0 for r in b['reward']), kind
    mon = time.mktime((2026, 10, 19, 12, 0, 0, 0, 0, -1))      # Monday: Apocalypse (E8 Booty rotation)
    kinds = lambda m: {k for k, n in LOOT.spawns(m, now=mon)}
    assert {'ASTRAL_BOOTY_BOX', 'ASTRAL_PRIME_BOOTY_BOX', 'MASQUE_BOOTY_BOX'} <= kinds('1-5') and 'ASTRAL_BOOTY_BOX' not in kinds('1-1')
    assert 'PERSEUS_BLESSING_BOOTY_BOX' not in kinds('1-1') | kinds('1-5')                     # E8: Perseus' Blessing only during the event
    assert 'ASTRAL_BOOTY_BOX' in kinds('4-2') and 'MASQUE_BOOTY_BOX' not in kinds('4-2') and 'MASQUE_BOOTY_BOX' in kinds('5-2')
    assert not any('PROMETHEUS_BOOTY_BOX' in kinds(m) or 'LAUREL_BOX' in kinds(m) for m in ('1-1', '1-5', '4-2', '5-2'))   # E8
    assert 'PIRATE_BOOTY_GOLD' in LOOT.BOXES and LOOT.active('PIRATE_BOOTY') is True
    assert {'BKA', 'BKAP', 'BKM', 'BKPG', 'BKLL'} <= set(LOOT.CODES)
    assert LOOT.BOXES['MASQUE_BOOTY_BOX']['reward'][0][:2] == ['ammunition_laser_mcb-50', 5000]               # wiki count and group probability
    assert any(r[0] == 'drone_designs_drone-diminisher-legend' for r in LOOT.BOXES['MASQUE_BOOTY_BOX']['reward'])

    CAL.configure(['x', '--event=none,apocalypse_booty'])            # the Apocalypse box today too (independent of the rotation)
    pr = new_profile('box', map_id=5)
    pr.add_resource('resource_booty-key-astral', 2)
    o = Session(pr)
    try:
        assert '0|A|BKA|2' in o.sock.legacy(0) and '0|A|BKM|0' in o.sock.legacy(0)        # the counters from the profile at login
        w = o.w
        with w.lock:
            w.spawn_booty('MASQUE_BOOTY_BOX')
            h, b = next((h, b) for h, b in w.boxes.items() if b['tip'] == 'MASQUE_BOOTY_BOX')
            i = o.mark()
            assert w.open_booty(h, b) is False and h in w.boxes
        assert wait_for(lambda: '0|A|STM|msg_loot_failed_no_booty-key-masque' in o.sock.legacy(i))
        pr.add_resource('resource_booty-key-masque', 1)
        with w.lock:
            i = o.mark()
            assert open_now(w, h, b) and h not in w.boxes
        assert wait_for(lambda: '0|A|BKM|0' in o.sock.legacy(i)) and pr.resource('resource_booty-key-masque') == 0
        # Prime Astral's EP reward is counted
        old = LOOT.BOXES['ASTRAL_PRIME_BOOTY_BOX']['reward']
        LOOT.BOXES['ASTRAL_PRIME_BOOTY_BOX']['reward'] = [['currency_experience', 100000, 1]]
        try:
            pr.add_resource('resource_booty-key-astral-prime', 1)
            ep = pr.d['pilot']['ep']
            with w.lock:
                w.spawn_booty('ASTRAL_PRIME_BOOTY_BOX')
                h, b = next((h, b) for h, b in w.boxes.items() if b['tip'] == 'ASTRAL_PRIME_BOOTY_BOX')
                assert open_now(w, h, b)
            assert pr.d['pilot']['ep'] >= ep + 100000
        finally:
            LOOT.BOXES['ASTRAL_PRIME_BOOTY_BOX']['reward'] = old
        # boss chests
        for tip, box, n in (('221', 'INVOKE_XVI_BOX_3', 5), ('225', 'MINDFIRE_BEHEMOTH_BOX_3', 8)):
            with w.lock:
                hx, hy = w.hero_pos()
                npc = w.spawn_npc_at(tip, hx + 3000, hy)
                before = {h for h, b in w.boxes.items() if b['tip'] == box}
                w.kill(npc)
            assert wait_for(lambda: len([h for h, b in w.boxes.items() if b['tip'] == box]) == len(before) + n), box
        rin, u = pr.resource('resource_collectable_rinusk'), pr.d['pilot']['uridium']
        with w.lock:
            h = next(h for h, b in w.boxes.items() if b['tip'] == 'MINDFIRE_BEHEMOTH_BOX_3')
            assert w.take_box(h) is True
        assert 12 <= pr.resource('resource_collectable_rinusk') - rin <= 15 and pr.d['pilot']['uridium'] >= u + 5625
        assert pr.resource('resource_collectable_mindfire-cerebrum') >= 4
    finally:
        o.stop()
    print('keyed boxes and boss chests: ok')


# ------------------------------------------------------------------ enemy base, X-8 outposts, X-1 penalty
def enemy_base():
    types = lambda m: {a['type']['typeValue'] for a in game.TEMPLATE.map_world(m)['entry'] if a['_m'] == 'AssetCreateCommand'}
    assert types(24) == {34, 47, 49, 51, 54, 56, 58} and types(5) == {34, 46, 48, 50, 53, 55, 57}       # 2-8: outpost
    # an EIC pilot on the MMO's X-1 (1-1), in the middle of the enemy station
    o = Session(new_profile('enemy', map_id=1))
    try:
        assert all(not b['inPeaceArea'] for b in o.sock.all(0, 'BeaconCommand'))
        w = o.w
        with w.lock:
            assert w.station and w.home_station() is None and not w.in_station() and not w.at_station() and not w.at_trade()
            assert not w.assets
    finally:
        o.stop()
    o = Session(new_profile('ev8', map_id=24))
    try:
        with o.w.lock:
            assert o.w.home_station() and o.w.at_station() and o.w.at_trade() and o.w.assets
    finally:
        o.stop()
    # X-1 penalty: on their own X-1 it decreases from level 7, none from 15; none on the enemy X-1 and on X-2
    pr = new_profile('x1', map_id=5)
    send = lambda m: None
    for lv, m, f in ((6, 5, 1), (7, 5, 0.8), (12, 5, 0.4), (15, 5, 0), (30, 5, 0), (20, 1, 1), (20, 6, 1)):
        pr.d['pilot']['level'] = lv
        assert world.World(pr, send, lambda s: None, m, None).x1_reward() == f, (lv, m)
    T = world.CFG['types']
    tip = next(k for k, v in T.items() if 'Streuner' in v['name'] and v['reward']['ep'] > 0 and not v.get('chest'))
    o = Session(new_profile('x1o', map_id=5, level=15))
    try:
        w, ep = o.w, o.pr.d['pilot']['ep']
        with w.lock:
            hx, hy = w.hero_pos()
            w.kill(w.spawn_npc_at(tip, hx + 3000, hy))
        time.sleep(0.6)
        world.sync()
        assert o.pr.d['pilot']['ep'] == ep
        o.pr.d['pilot']['level'] = 6
        with w.lock:
            w.kill(w.spawn_npc_at(tip, hx + 3000, hy))
        assert wait_for(lambda: o.pr.d['pilot']['ep'] > ep)
    finally:
        o.stop()
    # portal DMZ (the client's help): only on the maps of their own company; none on 4-1..4-4; 15 s after login on 4-5
    pr.d['pilot']['level'] = 25
    ids = {world.H.name(m): m for m in (1, 5, 13, 29, 92)}
    gates = lambda m: world.World(pr, send, lambda s: None, m, None).peace_gates()
    assert ids['4-1'] == 13 and ids['4-5'] == 29 and not gates(13) and not gates(1) and gates(5) and gates(92)
    w45 = world.World(pr, send, lambda s: None, 29, None)
    assert w45.peace_gates()
    w45.entered -= 16
    assert not w45.peace_gates()
    print("enemy base, X-8 outposts, X-1 penalty, portal DMZ: ok")


# ------------------------------------------------------------------ Mimesis invasion, Phasing Cyborg
MIMESIS = {'event_hexor_mimesis', 'event_raging_mimesis', 'event_cloning_mimesis', 'event_terror_mimesis', 'event_reflector_mimesis'}


def mimesis_invasion():
    T = world.CFG['types']
    assert T['event_terror_mimesis']['reward']['honor'] == 2048 and T['event_reflector_mimesis']['reward']['honor'] == 4096     # wiki typo
    assert T['event_reflector_mimesis']['extra_reward'] == {'resource_collectable_byte-remnant': 50}
    assert T['event_kamikaze_mimesis']['damage'] == 0 and not T['event_cloned_mimesis']['aggressive']
    CAL.configure(['x', '--event=mimesis_mutiny'])
    pr = new_profile('mim', map_id=5)
    pr.d['position'].update(mapId=7, x=10000, y=6000)                  # 2-3
    o = Session(pr)
    try:
        w = o.w
        assert wait_for(lambda: MIMESIS <= {n.tip for n in list(w.npcs.values())})
        with w.lock:
            w.invuln_until = 0
            hx, hy = w.hero_pos()
            c = w.spawn_npc_at('event_cloning_mimesis', hx + 2000, hy)            # 3 clones when hit
            w.hit_npc(c.id, 1000, 1)
            assert len(c.children) == 3 and all(w.npcs[k].tip == 'event_cloned_mimesis' for k in c.children)
            t = w.spawn_npc_at('event_terror_mimesis', hx + 2500, hy)             # 5 Kamikaze at 50% of its health
            t.hp = t.d['hp'] // 2 - 1
            w.alien.on_hit(t, 1, None, time.time())
            kam = [w.npcs[k] for k in t.children]
            assert len(kam) == 5 and all(k.tip == 'event_kamikaze_mimesis' and k.engaged for k in kam)
            k0 = kam[0]                                                          # explodes when it gets close, goes away without a reward
            k0.mover = world.Mover(int(hx + 300), int(hy))
            i = o.mark()
            w.alien.tick(time.time())
            assert k0.id not in w.npcs
        hits = [f for f in o.sock.all(i, 'AttackHitCommand') if f['attackerId'] == k0.id]
        assert hits and hits[0]['damage'] == 20000, hits
        with w.lock:
            r = w.spawn_npc_at('event_reflector_mimesis', hx + 400, hy)           # radiation: 18,000 per second for 10 s, without a vortex (forum 127094)
            r.engaged = True
            i = o.mark()
            w.alien.singularity(r, time.time())
            dot = w.alien.hero_dots[-1]
            assert dot['npc'] == r.id and dot['damage_per_sec'] == 18000 and dot['remaining'] == 180000 and not dot['visual']
            w.alien.hero_dots.clear()
        assert not [f for f in o.sock.all(i, 'VisualModifierCommand') if f['modifier'] == 21]
        br = pr.resource('resource_collectable_byte-remnant')
        with w.lock:
            w.kill(t)                                                            # Mimesis Box (Terror)
        assert wait_for(lambda: any(b['tip'] == 'MIMESIS_AI_TERROR_BOX' for b in list(w.boxes.values())))
        with w.lock:
            h = next(h for h, b in w.boxes.items() if b['tip'] == 'MIMESIS_AI_TERROR_BOX')
            assert w.take_box(h) is True
        assert wait_for(lambda: pr.resource('resource_collectable_byte-remnant') >= br + 5)          # box (5-15)
        # the 35 Byte Remnant of the kill is in the cargo box (report 2026-10-27: not straight to the inventory, collected like a box)
        assert wait_for(lambda: any(b.get('extra', {}).get('resource_collectable_byte-remnant') == 35 for b in list(w.boxes.values())))
        before = pr.resource('resource_collectable_byte-remnant')
        with w.lock:
            h = next(h for h, b in w.boxes.items() if b.get('extra'))
            assert w.take_box(h) is True
        assert pr.resource('resource_collectable_byte-remnant') == before + 35
    finally:
        o.stop()
    assert w.event.active_type('event_reflector_mimesis')                    # can spawn on 2-3
    try:
        for fid, mid in ((1, 2), (2, 6), (3, 10)):                           # 1-2, 2-2, 3-2 (X-2) starting maps: no Mimesis
            pr = new_profile('mim_x2_%d' % fid, map_id=5)
            pr.d['pilot']['factionId'] = fid
            pr.d['position'].update(mapId=mid, x=10000, y=6000)
            o = Session(pr)
            try:
                assert int(o.w.map_id) == mid
                assert not any(o.w.event.active_type(t) for t in MIMESIS), mid
            finally:
                o.stop()
    finally:
        CAL.configure(['x', '--event=none'])
    o = Session(new_profile('mim_none', map_id=5))                            # they do not spawn when there is no event
    try:
        assert not MIMESIS & {n.tip for n in o.w.npcs.values()}
    finally:
        o.stop()
    # Phasing Cyborg (254): at the end of Eternal Black Light's 50th wave (the "Cyborg Annihilation" achievement)
    pv = json.load(open(os.path.join(SERVER, 'data', 'pve_modes.json'), encoding='utf8'))
    w50 = pv['ebl']['waves'][49]
    assert w50['name'] == '50' and w50['groups'][-1] == [['pm_ebl_phasingcyborg', 1]] and pv['kinds']['pm_ebl_phasingcyborg']['npc_id'] == 254
    assert pv['kinds']['pm_reflectormimesis']['reward']['honor'] == 4096
    print('Mimesis invasion, Phasing Cyborg: ok')


# ------------------------------------------------------------------ LoW relay
def low_relay():
    import low as LOW
    sent = []
    pr = new_profile('low', map_id=5)
    w = world.World(pr, sent.extend, lambda s: None, LOW.MAP, None)
    w.npcs.clear()
    low = LOW.Low(w)
    low.save(stage='role', role=0, wave=2)                                      # the two waves before the first relay on the route are done
    low.place_relay(time.time())
    rid, stm = low.relay['uid'], lambda: [f['message'] for n, f in sent if n == 'LegacyModule']
    assert len(low.alive()) == 1                                                 # the relay's defender
    assert [f['message'] for n, f in low.asset_attackable(rid)] == ['0|A|STM|msg_groupgate_cant_activate_relay_because_npcs_are_alive']
    w.hero = world.Mover(low.relay['x'], low.relay['y'])
    low.relay['last'] = time.time() - 30
    low.relay_tick(time.time())
    assert low.relay['progress'] == 0                                            # standing next to it does not work while pirates are there either
    for x in list(low.alive()):
        w.kill(w.npcs[x])
    # PR #58: the role message says where the relay is; a ready relay nobody shoots is told again every REMIND_SEC
    assert (low.where(0, 0), low.where(w.map_w / 2, w.map_h / 2), low.where(w.map_w, w.map_h / 2)) == ('upper left', 'middle', 'right')
    said = lambda t: sum(t in json.dumps(f) for n, f in sent)
    assert said(low.where(low.relay['x'], low.relay['y']) + ' of the map') == 1
    w.hero = world.Mover(low.relay['x'] + 5000, low.relay['y'])
    n0 = said('is ready')
    low.remind = 0
    low.relay_tick(time.time())
    low.relay_tick(time.time())
    assert said('is ready') == n0 + 1                                            # once, then only after REMIND_SEC
    assert low.asset_attackable(rid) == []
    low.asset_hit(rid, LOW.L['role']['damage'])
    assert low.st['role'] == 1 and '0|A|STM|msg_relaisstation_activated' in stm()
    st = [m for m in game.TEMPLATE.map_world(LOW.MAP)['ready'] if m['_m'] == 'SpaceStationCommand']     # LoW HQ (station_4), decoration
    assert [(m['type'], m['peaceRadius']) for m in st] == [(4, 0)] and game.TEMPLATE.station(LOW.MAP) is None
    print('LoW relay: ok')


def main():
    boxes()
    enemy_base()
    mimesis_invasion()
    low_relay()
    print('OK: keyed boxes (Astral, Prime Astral, Apocalypse, Perseus; Prometheus/Laurel E8), boss chests, '
          "enemy base, X-8 outposts, X-1 penalty, portal DMZ, Mimesis invasion, Phasing Cyborg, LoW relay and its HQ")


if __name__ == '__main__':
    main()
