"""Event gates and box hunts test (roadmap stage 7b; no client):
- data: Gauntlet of Plutus (Easy/Normal), Trial of Terrors (formerly Vortex of Terror), Birthday Gate, Frozen Labyrinth (16 maps, the 2019
  gate table is two-way), NPC types;
- rules: once a day (Plutus's two modes together), 12 hour cooldown (Vortex), once a year (Birthday), closed outside the event;
  random wave order (boss last), one of the "or" waves;
- session (Gauntlet of Plutus Easy): the portal in X-1 (design 235), the jump, setup, PlutusInfoCommand, aliens at half strength, the wave
  box (GOP_EASY_BOX), the boss map: no damage to Plutus while the towers live, Warhead summoning, the finish reward, time and record;
- Vortex: losing a life, when the lives run out the gate closes and a 12 hour cooldown starts;
- Frozen Labyrinth: the portal in X-1, entering ATLAS, the zone population, a corner portal cannot be passed without a key, can be passed
  with a key, key drop, Synk (spawn, hunt, box, gauge), the keys are deleted when the event ends;
- box hunts: Halloween pumpkins, the Curcubitor Treat box, Luminium and keyed boxes in Empyrian, the event's gate reward
  (Empyrian Fragment), Spring eggs, winter Santa and gift boxes, the route of the Hitac mothership;
- box contents: 'all' and 'one_of'.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_event_gate.py
"""
import datetime, os, random, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_event_gate_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # the jump delay is not tested: instead of the recording's 3.05 s (like test_portal)
import galaxy_gates as GT             # noqa: E402
import event_gate as EKP   # noqa: E402
# the wall clock pinned away from the daily reset: the 5-minute entry lock (and a reset passing during a run) failed the test at 23:55
_DAY = EKP.today()
EKP.reset_in = lambda now=None: 3600.0
EKP.today = lambda now=None: _DAY
import event_maps as EVT  # noqa: E402
import labyrinth as LB         # noqa: E402
import loot as LOOT          # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def ts(*a):
    return datetime.datetime(*a).timestamp()


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)

    def screen(self, i):
        return [f['messageModule']['message']['baseKey'] for t, n, f in self.msgs[i:] if n == 'MessageCommand']


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world_module.sync()                 # let the messages of the running loop step go (collect the sends)
            return True
        time.sleep(0.05)
    return False


def new_profile(name, faction=1, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, factionId=faction)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'] if st else 10000, y=st['posY'] if st else 6000)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    m.gates.m = m
    return m


def world(pr, name):
    mid = next(m for m in range(1, 120) if H.name(m) == name)
    w = world_module.World(pr, send, lambda s: None, mid, None)
    w.hero = world_module.Mover(10000, 6000)
    w.grant = shop(pr).reward
    return w


def kill(w, n):
    w.hit_npc(n.id, 10 ** 10, 1)


# ------------------------------------------------------------------ data
def data():
    G = EKP.GATES
    assert {k for k in G if not k.startswith(('fiesta_', 'invasion_old_'))} == {'plutus_easy', 'plutus', 'vortex', 'birthday',
                                                                             'quarantine', 'invasion', 'permafrost', 'breach_easy',
                                                                             'breach', 'start'}
    # quarantine and invasion have no calendar (Stage 8); permafrost (CPU), breach (winter), start (quest): test_wiki_gate2.py;
    # fiesta_1..5 and invasion_old_* are added to fiesta.py and invasion.py in O3
    for key in ('plutus_easy', 'plutus'):
        g = G[key]
        assert len(g['waves']) == 44 and g['waves'][-1]['name'] == 'Plutus' and g['waves'][-1].get('fixed')
        assert g['hp'] == 5 and g['rule'] == dict(daily=True, group='plutus', random=True, duration=True,
                                                    entry_sec=15 if key == 'plutus_easy' else 1)       # forum 143902: entry cooldown
        assert [w['map'] for w in g['waves']][-1] == g['maps'][-1]
        boss = g['waves'][-1]
        assert [a['name'] for a in boss['alien_spawns']] == ['Turret', 'Plutus'] and boss['alien_spawns'][1]['permanent']
        assert sum(1 for w in g['waves'] for a in w['alien_spawns'] if a.get('box')) >= 5
    assert G['plutus_easy']['portal'] == 235 and G['plutus']['portal'] == 24 and G['plutus']['entry'] == 'X-8'
    e = next(a for w in G['plutus_easy']['waves'] for a in w['alien_spawns'] if a['name'] == 'Cote Lo')
    n = next(a for w in G['plutus']['waves'] for a in w['alien_spawns'] if a['name'] == 'Cote Lo')
    assert e['hp'] * 2 == n['hp'] == 160000 and e['type'] == '260' and e['npc_id'] == 213
    pkg = G['plutus']['waves'][-1]['alien_spawns'][1]['box']
    assert pkg['type'] == 'GOP_NORMAL_BOX' and pkg['probability'] == 0.35 and 'box' not in G['plutus_easy']['waves'][-1]['alien_spawns'][1]
    v = G['vortex']
    assert v['maps'] == [227, 230, 231, 232, 233, 234, 235, 236] and v['rule'] == {'cooldown_sec': 43200, 'random': True, 'portals': 3} and v['entry'] == 'X-4'
    groups = {}
    for w in v['waves']:
        if w.get('option'):
            groups.setdefault(w['option'], []).append(w['name'])
    assert groups == {'4-1': ['4-1a', '4-1b', '4-1c'], '5-1': ['5-1a', '5-1b'], '5-5': ['5-5a', '5-5b'], '6-1': ['6-1a', '6-1b']}
    fr = v['waves'][-1]['alien_spawns'][0]
    assert fr['name'] == 'Frightful Curcubitor' and fr['box']['type'] == 'FRIGHTFUL_CURCUBITOR_BOSS_BOX' and fr['box']['guaranteed']
    b = G['birthday']
    assert len(b['waves']) == 13 and b['maps'] == [57] and b['hp'] == 3 and b['rule'] == {'yearly': True}
    types = {}
    EKP.register_npcs(types)
    assert all(t in world_module.CFG['types'] for t in types)
    assert types['eg_plutus_ek_warhead']['model'] == '266' and 'eg_vortex_ek_curcubitor' in types
    assert types['lab_synk']['aggressive'] is False and types['lab_frozen_icy']['key'] == [0.05, 1]
    # labyrinth: 16 maps, 4 corners + the centre per zone; the gate table is two-way
    assert sorted(LB.MAPS) == list(range(430, 446))
    back = 0
    for mid, m in LB.MAPS.items():
        ps = LB.portals(mid, 1)
        assert len(ps) == 20 and sum(1 for p in ps if p.get('paid')) == 16
        for zi, z in enumerate(LB.ZONES):
            for c, (dest, dz, dc) in m['zones'][z]['gates'].items():
                assert dest in LB.MAPS
                x0, y0, x1, y1 = LB.zone_rect(mid, z)
                gx, gy = LB.corner(mid, z, c)
                assert x0 < gx < x1 and y0 < gy < y1
                if LB.MAPS[dest]['zones'][dz]['gates'][dc][:2] == [mid, z]:
                    back += 1
        for p in ps:
            if p.get('paid'):
                dx, dy = p['arrival']
                assert LB.zone_of(p['target'], dx, dy) in LB.ZONES
    assert back >= 0.9 * 16 * 16, back                       # the 2019 table is two-way (a few cells are uncertain)
    print('data: ok (%d / 256 gates are round-trip)' % back)


# ------------------------------------------------------------------ rules
def rules():
    CAL.configure(['x', '--event=none,plutus,halloween,birthday'])
    pr = new_profile('rules')
    extra = EKP.EventGates(pr, lambda s: None)
    assert extra.allowed('plutus')[0] and extra.allowed('plutus_easy')[0]
    extra.enter('plutus_easy')
    G = extra.gate('plutus_easy')
    assert G['ready'] and len(G['order']) == 44 and sorted(G['order']) == list(range(44))
    waves = EKP.GATES['plutus_easy']['waves']
    maps = [waves[i]['map'] for i in G['order']]
    assert maps == sorted(maps) and waves[G['order'][-1]]['name'] == 'Plutus'
    runs = [tuple(extra.gate('plutus_easy')['order'])]
    assert extra.allowed('plutus_easy') == (True, 'running') and extra.allowed('plutus') == (False, 'entered today')
    extra.end('plutus_easy')
    assert extra.allowed('plutus_easy') == (False, 'entered today')
    G['last_day'] = '2000-01-01'
    assert extra.allowed('plutus')[0]
    for _ in range(3):                                       # the order is reshuffled at every entry
        extra.enter('plutus_easy')
        runs.append(tuple(extra.gate('plutus_easy')['order']))
        extra.end('plutus_easy')
        extra.gate('plutus_easy')['last_day'] = '2000-01-01'
    assert len(set(runs)) > 1
    # Vortex: one of the "or" waves, 12 hour cooldown
    extra.enter('vortex')
    order = extra.gate('vortex')['order']
    names = [EKP.GATES['vortex']['waves'][i]['name'] for i in order]
    assert len(order) == 40 and sum(1 for n in names if n.startswith('4-1')) == 1 and sum(1 for n in names if n.startswith('5-5')) == 1
    # notice 2026-10-27: the maps are shuffled (the last map last), each map once; on entry the first map in the order
    maps = [EKP.GATES['vortex']['waves'][i]['map'] for i in order]
    seen = [m for j, m in enumerate(maps) if not j or maps[j - 1] != m]
    assert sorted(seen) == sorted(EKP.GATES['vortex']['maps']) and seen[-1] == 236 and extra.dest('vortex') == maps[0]
    starts = set()
    for _ in range(12):
        extra.end('vortex')
        extra.gate('vortex').pop('last_end', None)
        extra.enter('vortex')
        starts.add(extra.dest('vortex'))
    assert len(starts) > 1, starts
    ports = extra.next_portals('vortex', 227, 230)
    assert len(ports) == 3 and len({p['gateId'] for p in ports}) == 3 and all(p['target'] == 230 for p in ports)
    assert extra.exit_portal('vortex', 227, side=True)['x'] < min(p['x'] for p in ports)       # the return to the base is on the left
    assert len(extra.next_portals('plutus', 227, 230)) == 1
    extra.end('vortex')
    assert extra.allowed('vortex')[1].startswith('cooldown')
    assert extra.allowed('vortex', time.time() + 12 * 3600 + 5)[0]
    # Birthday: once a year
    extra.enter('birthday')
    extra.end('birthday')
    assert extra.allowed('birthday') == (False, 'entered this year')
    CAL.configure(['x', '--event=none'])
    assert extra.allowed('plutus') == (False, 'no event') and extra.allowed('vortex') == (False, 'no event')
    print('rules: ok')


# ------------------------------------------------------------------ session: Gauntlet of Plutus (Easy)
def plutus_session():
    CAL.configure(['x', '--event=none,plutus'])
    pr = new_profile('plutus')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)

    def jump_through(gid):
        g = next(x for x in s.world.gates if x['gateId'] == gid)
        with s.world.lock:
            s.world.hero = world_module.Mover(g['x'], g['y'])
            s.world.check_gates(time.time())
        req('JumpRequest')
        assert wait_for(lambda: s.map_pending, 6), 'the jump did not happen'
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)

    try:
        w = s.world
        gates = {g['gateId']: g for g in w.gates}
        assert gates[EKP.PORTAL_BASE + 1]['designId'] == 235 and EKP.PORTAL_BASE + 2 not in gates      # Normal is in X-8
        i0 = len(sock.msgs)
        jump_through(EKP.PORTAL_BASE + 1)
        w = s.world
        extra = s.event_gates
        G = extra.gate('plutus_easy')
        assert w.map_id == '450' and isinstance(w.gate, EKP.Run) and G['ready'] and G['hp'] == 5
        pi = sock.last(i0, 'PlutusInfoCommand')
        # while the run is going "Time spent" (mode 3, elapsed time); it was first taken for easy/normal (live test H48)
        assert pi and pi['status']['lifes'] == 5 and pi['status']['mode'] == EKP.PLUTUS_RUNNING and pi['status']['timeLeft'] < 60000   # ms (audit S5)
        assert 'Gauntlet of Plutus: 44 waves in random order.' in sock.screen(i0)
        run = w.gate
        i = len(sock.msgs)
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        assert any(f.get('message') == '0|A|STM|lifes_left|%!|5' for t, n, f in sock.msgs[i:] if n == 'LegacyModule')   # at the start of the wave
        with w.lock:
            assert len(run.npcs) == 1                                 # they spawn one by one (galaxy_gates trickle); the rest are queued (a single alien in 1-8)
            while run.queue:
                run.due = 0
                run.trickle(time.time())
        wave = run.wave()
        ns = [w.npcs[x] for x in run.npcs if x in w.npcs]
        assert ns and all(n.tip.startswith('eg_plutus_easy_') and n.hunt for n in ns)
        assert ns[0].d['hp'] == wave['alien_spawns'][0]['hp'] and ns[0].model == wave['alien_spawns'][0]['type']
        assert any(t.startswith('Map ') and ' - Wave ' in t for t in sock.screen(i))
        # wave box: move to the map's box wave (Uber Lordakium)
        with w.lock:
            for x in list(run.npcs):
                if x in w.npcs:
                    kill(w, w.npcs[x])
            waves = EKP.GATES['plutus_easy']['waves']
            pos = next(k for k, idx in enumerate(G['order']) if waves[idx]['name'] == '1-8')
            G['wave'] = pos
            run.sub, run.phase, run.t = 0, 'break', 0
            run.npcs.clear()
        assert wait_for(lambda: run.phase == 'fight' and any(x in w.npcs for x in run.npcs))
        assert run.wave()['name'] == '1-8'
        with w.lock:
            while run.queue:
                run.due = 0
                run.trickle(time.time())
        with w.lock:
            for x in [x for x in run.npcs if x in w.npcs]:
                kill(w, w.npcs[x])
        assert wait_for(lambda: any(b['tip'] == 'GOP_EASY_BOX' for b in w.boxes.values()))
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'GOP_EASY_BOX')
        assert w.boxes[h]['event']['type'] == 'GOP_EASY_BOX'
        assert w.take_box(h) is not False and h not in w.boxes
        # boss map
        with w.lock:
            G['wave'] = len(G['order']) - 1
        s.change_map(455, {'gate': 'plutus_easy'}, (5000, 3000))
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        w = s.world
        run = w.gate
        assert w.map_id == '455' and run.phase == 'intro' and run.wave()['name'] == 'Plutus'
        i = len(sock.msgs)
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        with w.lock:
            while run.queue:
                run.due = 0
                run.trickle(time.time())
        assert len([x for x in run.npcs if x in w.npcs]) == 5
        assert 'Final wave! Destroy all aliens to complete the gate.' in sock.screen(i)
        assert 'Plutus is protected by his turrets. Destroy the turrets first!' in sock.screen(i)
        boss = next(w.npcs[x] for x in run.keep)
        turrets = [w.npcs[x] for x in run.npcs - run.keep]
        assert boss.d['name'] == '..::{ Plutus }::..' and len(turrets) == 4 and all(t.d['speed'] == 0 for t in turrets)
        with w.lock:
            hp0 = boss.hp
            w.hit_npc(boss.id, 10 ** 6, 1)
            assert boss.alive and boss.hp == hp0                                             # no damage while the towers live
            for t in turrets:
                kill(w, t)
            assert not boss.invulnerable()                                                   # the Warheads do not protect it
        ep0, pib0 = pr.d['pilot']['ep'], pr.ammo('ammunition_laser_pib-100')
        assert any(n.tip == 'eg_plutus_easy_ek_warhead' for n in w.npcs.values())          # when hit it calls a Warhead
        i = len(sock.msgs)
        with w.lock:
            kill(w, boss)
            for x in [x for x in run.npcs if x in w.npcs]:                                  # the remaining Warheads of the wave too
                kill(w, w.npcs[x])
        assert wait_for(lambda: run.phase == 'done')
        assert pr.ammo('ammunition_laser_pib-100') == pib0 + 2000
        assert wait_for(lambda: pr.d['pilot']['ep'] >= ep0 + 2500000, 3)                   # Plutus's reward (half of Easy)
        G = extra.gate('plutus_easy')
        assert not G['ready'] and G['done'] == 1 and G.get('best_sec') is None and not G.get('durations')     # forum 143902: Easy gives no points
        st_ = extra.plutus_cmds('plutus_easy')[0][1]['status']                 # finished today: countdown to tomorrow
        assert st_['mode'] == EKP.PLUTUS_DONE and 0 < st_['timeLeft'] <= 86400 * 1000          # ms (audit S5)
        assert extra.plutus_cmds('plutus')[0][1]['status']['mode'] == EKP.PLUTUS_DONE   # the same group (once a day)
        assert 'log_msg_gg_completed_gop_easy' in sock.screen(i)                       # E9: the client's text
        pi = sock.last(i, 'PlutusInfoCommand')
        # O1: playerPoints is the event score (a range per alien; it was the completion count before), the reward tab's ranges
        assert wait_for(lambda: extra.score('plutus_easy')['points'] >= 2400, 3)       # Plutus's score with the reward (after 0.3 s)
        assert wait_for(lambda: (sock.last(i, 'PlutusPointsUpdateCommand') or {}).get('score') == extra.score('plutus_easy')['points'], 3)
        assert len(pi['playerRanges']) == 8
        assert pi['scoreEntriesList'] == []                                          # the Easy time does not enter the score (forum 143902)
        assert EKP.time_score(0) == 1000 and EKP.time_score(1800) == 500 and EKP.time_score(3700) == 0
        assert not extra.allowed('plutus')[0] and not extra.allowed('plutus_easy')[0]
        jump_through(EKP.PORTAL_BASE + 50 + 1)
        assert s.world.map_id == '1' and not any(g['gateId'] == EKP.PORTAL_BASE + 1 for g in s.world.gates)   # entered today
        st = game.TEMPLATE.station(1)
        assert (pr.d['position']['x'], pr.d['position']['y']) == (st['posX'], st['posY'])      # notice #11: going home returns to the station, not the centre
    finally:
        if s.world:
            s.world.stop()
    print('Gauntlet of Plutus: ok')


# ------------------------------------------------------------------ Vortex: lives
def vortex_lives():
    CAL.configure(['x', '--event=none,halloween'])
    pr = new_profile('vortex')
    extra = EKP.EventGates(pr, lambda s: None)
    extra.enter('vortex')
    mid = EKP.GATES['vortex']['waves'][extra.order('vortex')[0]]['map']
    w = world_module.World(pr, send, lambda s: None, mid, None)
    w.hero = world_module.Mover(10000, 6000)
    run = EKP.Run(extra, w, 'vortex')
    assert run.phase == 'intro' and run.wave_count() == 40
    for left in (4, 3, 2, 1):
        run.phase = 'fight'
        assert run.on_death() == left and run.phase == 'dead'
    run.phase = 'fight'
    assert run.on_death() == 0 and run.phase == 'void'
    assert not extra.gate('vortex')['ready'] and extra.allowed('vortex')[1].startswith('cooldown')
    assert any(f['messageModule']['message']['baseKey'] == 'Trial of Terrors: you lost a life.' for n, f in SENT if n == 'MessageCommand')
    assert any(f.get('message') == '0|A|STM|lifes_left|%!|0' for n, f in SENT if n == 'LegacyModule')
    assert 227 in EKP.DARK_MAPS and 236 in EKP.DARK_MAPS and 410 not in EKP.DARK_MAPS        # flashlight maps
    print('Vortex: ok')


# ------------------------------------------------------------------ Frozen Labyrinth
def labyrinth():
    CAL.configure(['x', '--event=none,labyrinth'])
    pr = new_profile('labyrinth')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)

    def jump_through(gid, ok=True):
        g = next(x for x in s.world.gates if x['gateId'] == gid)
        with s.world.lock:
            s.world.hero = world_module.Mover(g['x'], g['y'])
            s.world.check_gates(time.time())
        req('JumpRequest')
        if not ok:
            time.sleep(0.3)
            return g
        assert wait_for(lambda: s.map_pending, 6), 'the jump did not happen'
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        return g

    try:
        g = next(x for x in s.world.gates if x['gateId'] == EKP.LAB_ENTRY)
        assert g['designId'] == 83 and g['target'] in (430, 431, 432)
        i = len(sock.msgs)
        jump_through(EKP.LAB_ENTRY)
        w = s.world
        lab = w.labyrinth
        assert int(w.map_id) in (430, 431, 432) and lab and w.gate_fee == lab.pay
        info = sock.last(i, 'FrozenLabyrinthInfoCommand')
        assert info and info['labyrinthKeys'] == 0 and info['timeInfo']['timeToEndLabyrinth'] > 0
        assert sock.last(i, 'FrozenLabyrinthSynkInfoCommand')
        pop = sum(n for z in LB.ZONES for t, n in LB.MAPS[int(w.map_id)]['zones'][z]['population'])
        labs = [n for n in w.npcs.values() if n.tip.startswith('lab_') and n.tip != LB.SYNK]
        assert len(labs) == pop, (len(labs), pop)
        for n in labs:                                                     # each in its own zone
            x, y = n.mover.pos(time.time())
            assert LB.zone_of(int(w.map_id), x, y) in LB.ZONES
        # a corner portal without a key cannot be passed
        corner = next(x for x in w.gates if x.get('paid'))
        i = len(sock.msgs)
        jump_through(corner['gateId'], ok=False)
        assert s.world is w and 'log_msg_flb_no_accesskey' in sock.screen(i)          # E9: the client's text
        # key drop
        rnd = random.random
        random.random = lambda: 0.0
        try:
            with w.lock:
                icy = next(n for n in w.npcs.values() if n.tip == 'lab_frozen_icy')
                kill(w, icy)
        finally:
            random.random = rnd
        assert LB.keys(pr) == 1 and sock.last(i, 'FrozenLabyrinthKeyInfoCommand') == {'labyrinthKeys': 1}
        src = int(w.map_id)
        jump_through(corner['gateId'])
        wait_for(lambda: int(s.world.map_id) == corner['target'] and LB.keys(pr) == 0, 5)   # the new world is in the session (a race under load)
        w2 = s.world
        assert int(w2.map_id) == corner['target'] and LB.keys(pr) == 0 and w2.labyrinth
        dx, dy = pr.d['position']['x'], pr.d['position']['y']
        dest, dz, dc = next(LB.MAPS[src]['zones'][z]['gates'][c] for zi, z in enumerate(LB.ZONES) for ci, c in enumerate(LB.ZONES)
                            if corner['gateId'] == LB.PORTAL_BASE + src * 100 + zi * 10 + ci)
        assert LB.zone_of(dest, dx, dy) == dz
        # Synk: on this map, in the TL zone
        lab = w2.labyrinth
        with w2.lock:
            old_sy = w2.npcs.pop(lab.synk_id, None) if lab.synk_id else None     # the first random Synk may have landed on this map
            if old_sy:
                old_sy.alive = False
            lab.synk_id = None
            LB.state(pr)['synk'] = {'map': int(w2.map_id), 'region': 'TL', 'spawn': 0}
            lab.synk_check(time.time())
        sy = w2.npcs[lab.synk_id]
        assert sy.tip == LB.SYNK and LB.zone_of(int(w2.map_id), *sy.mover.pos(time.time())) == 'TL' and not sy.d['aggressive']
        i = len(sock.msgs)
        with w2.lock:
            kill(w2, sy)
        st = LB.state(pr)
        assert st['hunts'] == 1 and st['synk']['spawn'] > time.time() and lab.synk_id is None
        assert 'msg_npc_synk_killed' in sock.screen(i)                                  # E9: "%PLAYER% caught Synk!"
        assert any(b['tip'] == 'FROZEN_LABYRINTH_BOX' for b in w2.boxes.values())
        si = sock.last(i, 'FrozenLabyrinthSynkInfoCommand')
        assert si['respawnInSeconds'] > 0 and not si['isGateActive']
        assert sock.last(i, 'FrozenLabyrinthInfoCommand')['rankInfo']['myRank']['kills'] == 1
        # another player on the server gets the new top ten at once (FrozenLabyrinthTopRankerInfoCommand)
        import community as TP
        got = []
        other_p = type(pr)(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'other_lab.json'))
        other = type('K', (), {'profile': other_p, 'world': True, 'send': lambda self, m, note=None: got.extend(m)})()
        me_k = type('K', (), {'profile': pr, 'world': True, 'send': lambda self, m, note=None: None})()
        old_all = TP.all_
        TP.all_ = lambda: {1: me_k, 2: other}
        try:
            lab.push_top_rankers()
        finally:
            TP.all_ = old_all
        assert got and got[0][0] == 'FrozenLabyrinthTopRankerInfoCommand' and got[0][1]['topRankers'][0]['kills'] == 1, got
        # the event ends: the keys are deleted
        st['key'] = 5
        CAL.configure(['x', '--event=none'])
        assert LB.expire_keys(pr) and LB.keys(pr) == 0
    finally:
        if s.world:
            s.world.stop()
    print('Frozen Labyrinth: ok')


# ------------------------------------------------------------------ box hunts
def boxes():
    pr = new_profile('boxes')
    rnd = random.random
    # Halloween: pumpkins and the Treat box
    CAL.configure(['x', '--event=none,halloween'])
    w = world(pr, '1-2')
    w.event.tick(time.time())
    kinds = [b['tip'] for b in w.boxes.values() if b.get('event')]
    assert kinds.count('MINI_PUMPKIN') == 6 and kinds.count('GIANT_PUMPKIN') == 1
    h = next(h for h, b in w.boxes.items() if b['tip'] == 'MINI_PUMPKIN')
    assert w.take_box(h) is not False and h not in w.boxes and any(p[1] == 'event_box' for p in w.pending)
    c0 = pr.resource('resource_collectable_candy-corn')
    random.random = lambda: 0.5                           # not Trick (30%): the Treat chest
    try:
        kill(w, w.spawn_npc_at('event_curcubitor_x2', 10300, 6000))
    finally:
        random.random = rnd
    h = next(h for h, b in w.boxes.items() if b['tip'] == 'CURCUBITOR_BOX')
    w.take_box(h)
    assert c0 + 2 <= pr.resource('resource_collectable_candy-corn') <= c0 + 4          # Curcubitor X-2: 2-4 Candy Corn (wiki; ETK2)
    # Empyrian: the Luminium box from an ordinary alien, the keyed box, the gate reward
    CAL.configure(['x', '--event=none,empyrian'])
    w = world(pr, '1-2')
    random.random = lambda: 0.0
    try:
        kill(w, w.spawn_npc_at('84', 10300, 6000))
    finally:
        random.random = rnd
    h = next(h for h, b in w.boxes.items() if b['tip'] == 'LUMINIUM')
    w.take_box(h)
    assert 5 <= pr.resource('resource_collectable_luminium') <= 15
    assert ('EMPYRIAN_BOOTY_BOX', 2) in LOOT.spawns('1-2') and ('LUCENT_ALIEN_EGG_BOOTY_BOX', 2) not in LOOT.spawns('1-2')
    wed = ts(2026, 10, 21, 12)      # weekday: --event=none does not switch off the weeklies (Nova gives NEU to Delta at the weekend)
    assert CAL.gate_rewards('alpha', wed) == [('resource_booty-key-empyrian', 2, 1.0), ('resource_collectable_luminium', 500, 1.0)] \
        and CAL.gate_rewards('delta', wed) == []                # Luminium: the wiki's own reward per gate (Alpha 500)
    m = shop(pr)
    m.gates.finish('alpha')
    assert pr.resource('resource_booty-key-empyrian') == 2
    pr.add_resource('resource_booty-key-empyrian', 3)
    got = {LOOT.pick(pr, 'EMPYRIAN_BOOTY_BOX')[0] for _ in range(400)}
    assert 'ammunition_laser_ucb-100' in got and all(not LOOT.unique(l) or not LOOT.owned(pr, l) for l in got)
    assert any(r[0] == 'drone_designs_cerberus' for r in LOOT.BOXES['EMPYRIAN_BOOTY_BOX']['reward'])
    assert 'resource_collectable_luminium' in CAL.EVENTS['empyrian']['currency']
    # Spring: eggs, designs with no source in the Lucent Egg
    CAL.configure(['x', '--event=none,spring'])
    w = world(pr, '1-3')
    w.event.tick(time.time())
    assert sum(1 for b in w.boxes.values() if b['tip'] == 'ALIEN_EGG') == 6
    lucent = {r[0] for r in LOOT.BOXES['LUCENT_ALIEN_EGG_BOOTY_BOX']['reward']}
    assert {'drone_designs_artemis', 'drone_designs_archeron', 'drone_designs_lepus', 'pet_designs_spectrum-eostra'} <= lucent
    assert CAL.gate_rewards('kappa') == [('resource_booty-key-lucent', 1, 0.2)]
    # winter: Santa and gift boxes
    CAL.configure(['x', '--event=none,winter'])
    w = world(pr, '1-2')
    w.event.tick(time.time())
    santa = [n for n in w.npcs.values() if n.tip == 'event_santa_x2']
    assert len(santa) == 1 and santa[0].model == '32' and santa[0].d['reward']['ep'] == 25600
    assert sum(1 for b in w.boxes.values() if b['tip'] == 'GIFT_BOXES') == 4
    # Chaos Omen / Thanksgiving: the sun box
    CAL.configure(['x', '--event=none,chaos_omen'])
    w = world(pr, '4-2')
    w.event.tick(time.time())
    assert sum(1 for b in w.boxes.values() if b['tip'] == 'SOLAR_CLASH') == 5
    # Hitac mothership: on its route
    CAL.configure(['x', '--event=none,hitac'])
    EVT.ROVER['hitac'] = time.time()
    w = world(pr, '1-3')
    i = len(SENT)
    w.event.tick(time.time())
    ms = [n for n in w.npcs.values() if n.tip == 'event_hitac_mothership']
    assert len(ms) == 1 and ms[0].model == '116'
    keys = [f['messageModule']['message']['baseKey'] for n, f in SENT[i:] if n == 'MessageCommand']
    arr = [f['messageModule']['message'] for n, f in SENT[i:] if n == 'MessageCommand']
    assert any(m['baseKey'] == 'msg_npc_spawned_map' and {r['wildcard']: r['replacement'] for r in m['wildCardReplacements']}
               == {'%NPC_NAME%': 'Hitac 2.5', '%MAP%': '1-3'} for m in arr), keys
    EVT.ROVER['hitac'] = time.time() - 600                    # the next leg: 1-4
    w.event.next_tick = 0
    i = len(SENT)
    w.event.tick(time.time())
    assert not any(n.tip == 'event_hitac_mothership' and n.alive for n in w.npcs.values())
    assert 'Hitac 2.5 jumped to 1-4.' in [f['messageModule']['message']['baseKey'] for n, f in SENT[i:] if n == 'MessageCommand']
    w4 = world(pr, '1-4')
    w4.event.tick(time.time())
    mother = next(n for n in w4.npcs.values() if n.tip == 'event_hitac_mothership')
    assert len(mother.children) == 6                          # it arrives with six helpers; while they live the mothership is untouchable
    for c in list(mother.children):
        kill(w4, w4.npcs[c])
    i = len(SENT)
    kill(w4, mother)
    assert EVT.ROVER['hitac'] > time.time() + 1700 and EVT.route_at('hitac', CAL.EVENTS['hitac']['rover'][0], time.time()) is None
    assert 'msg_summoning_boss_killed' in [f['messageModule']['message']['baseKey'] for n, f in SENT[i:] if n == 'MessageCommand']
    # E9: the spawn text and indicators of the Hitac and Immortal Union bosses (Hitac's in E9)
    for ev, minion, text, npc in (('hitac', 'event_hitac_underling_x2', 'npc_hitacAssault', 300),
                                  ('immortal_union', 'event_lanatum_x2', 'npc_valentine', 231)):
        CAL.configure(['x', '--event=none,' + ev])
        w = world(pr, '1-2')
        info = [f for n, f in w.event.info_msgs() if n == 'NpcEventInfoCommand']
        assert len(info) == 1 and info[0]['textKey'] == text and info[0]['npcID'] == npc, info
        w.event.state(ev)['counter'] = CAL.EVENTS[ev]['map']['quota']['X-2'] - 1
        i = len(SENT)
        kill(w, w.spawn_npc_at(minion, 10300, 6000))
        assert '0|A|STM|%s_boss_spawn' % text in [f['message'] for n, f in SENT[i:] if n == 'LegacyModule'], ev
    CAL.configure(['x', '--event=none'])
    print('box hunts: ok')


def contents():
    spec = dict(mod='one_of', guaranteed=[['resource_collectable_candy-corn', [20, 60]]], contents=[['ammunition_laser_ucb-100', 5, 1]])
    got = EVT.roll(spec)
    assert got[0][0] == 'resource_collectable_candy-corn' and 20 <= got[0][1] <= 60 and got[1] == ('ammunition_laser_ucb-100', 5)
    spec = dict(mod='all', contents=[['a', 1, 100], ['b', [2, 3], 0]])
    assert EVT.roll(spec) == [('a', 1)]
    print('box contents: ok')


def main():
    data()
    rules()
    contents()
    vortex_lives()
    boxes()
    plutus_session()
    labyrinth()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
