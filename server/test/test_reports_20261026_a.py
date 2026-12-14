"""Player reports A (2026-10-26) - safe zone and P.E.T. combat (no client, temporary profile):
- #3 (rule changed on 2026-11-03): in a protected zone (home station, portal, the safe zone of the 5-2 base) if the hero is not fighting
  (no laser attack, or cancelled) nobody can attack and the chasers let go too; if he keeps fighting the zone is void for him, all the
  chasing aliens shoot; when he cancels the attack they all let go; death and jumping end the fight, cloaking does not;
  only the P.E.T.'s hit does not count as fighting; the aliens' abilities follow the same rule;
- #14: an alien that lets go because of the zone goes to the edge of the zone (radius + 90-150), waits 6-13 s, then wanders a short way
  away from the zone; if the hero leaves the zone, normal aggression; death/jump/wave aliens as before;
- #4: the P.E.T.'s shot, the Heat Release hit and the P.E.T. being hit do not renew the hero's combat time (w.last_combat): the repair
  robot and shield regeneration work; the P.E.T.'s own shield and HEAT depend on its own fight (Pet.last_fight).
Every message sent is encoded and decoded with protocol.py. No real profile is used; no server or client is started.

Usage: python -I test_reports_20261026_a.py
"""
import math, os, sys, tempfile, threading, time
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_reports_a_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # does not test the jump delay: instead of the recorded 3.05 s (like test_portal)
import map_layout as ML    # noqa: E402
import pet as PETM            # noqa: E402
import extras as EX           # noqa: E402
from player_profile import Profile     # noqa: E402

LORDAKIA = '71'                # attacking, 242 units/s
ITEMS = world.ITEMS


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def new_profile(name, map_id=5):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, premium=False)
    st = game.TEMPLATE.station(map_id)
    if st:
        pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY'])
        pr.d['pilot']['factionId'] = st['type']
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


class Scene:
    """A world (no loop) + a shot counter."""
    def __init__(self, name, map_id=5, profile_map=5):
        self.pr = new_profile(name, profile_map)
        self.sent = []
        st = game.TEMPLATE.station(map_id)
        self.w = world.World(self.pr, lambda m: self.sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, st)
        self.w.entered = time.time() - 5
        self.shots = []
        orig = self.w.npc_shoot

        def spy(n, now):
            self.shots.append(n.id)
            return orig(n, now)
        self.w.npc_shoot = spy

    def npc(self, uid, x, y, tip=LORDAKIA, engaged=True):
        n = world.NPC(uid, tip, int(x), int(y))
        n.next_think = 0
        n.engaged = engaged
        self.w.npcs[uid] = n
        self.w.visible.add(uid)
        return n

    def hero_at(self, x, y):
        self.w.hero = world.Mover(int(x), int(y))
        self.w.check_gates(time.time())

    def think(self, *ns, now=None):
        now = time.time() if now is None else now
        for n in ns:
            n.next_think = n.next_shot = 0
            self.w.think(n, now)

    def moves(self, uid, start=0):
        return [f for m, f in self.sent[start:] if m == 'MoveCommand' and f['userId'] == uid]

    def hp(self):
        g = self.pr.d['ship']
        return g['hitPoints'] + g.get('shield', 0)


def gate_scene(name):
    s = Scene(name)
    g = s.w.gates[0]
    return s, g, ML.gate_peace_radius(5, H.GATE_PEACE_RADIUS)


# ------------------------------------------------------------------ #3: nobody can attack, the one hit retaliates
def zone_retaliation(kind):
    """kind: 'portal' | 'station' | '5-2 base'. The hero is in the zone; he hit A, did not hit B."""
    if kind == '5-2 base':
        s = Scene('b3_92', 92)
        cx, cy, r = ML.safe_zones(92)[0]
        hx, hy = cx + r - 100, cy
    else:
        s = Scene('b3_' + kind[:3])
        if kind == 'portal':
            g = s.w.gates[0]
            cx, cy, r = g['x'], g['y'], ML.gate_peace_radius(5, H.GATE_PEACE_RADIUS)
        else:
            st = s.w.station
            cx, cy, r = st['posX'], st['posY'], st['peaceRadius']
        hx, hy = cx + r * 0.3, cy
    s.hero_at(hx, hy)
    assert s.w.in_peace(hx, hy), kind
    a = s.npc(9001, hx + 300, hy)
    b = s.npc(9002, hx - 330, hy + 100)
    c = s.npc(9005, hx + 250, hy - 200, engaged=False)      # a non-chasing attacker: does not start a new attack in the zone
    s.w.target, s.w.attacking = a.id, True
    s.w.hit_npc(a.id, 50, 1)                                  # the hero hits A (laser on)
    assert s.w.npc_retaliating(a) and s.w.npc_retaliating(b) and not s.w.npc_retaliating(c), kind
    hp0 = s.hp()
    for _ in range(6):
        s.w.hit_npc(a.id, 50, 1)                               # ... and keeps hitting
        s.think(a, b, c)
        time.sleep(0.01)
    assert a.engaged and s.shots.count(a.id) >= 5, (kind, a.engaged, s.shots)       # the one hit retaliates
    assert b.engaged and s.shots.count(b.id) >= 5, (kind, b.engaged, s.shots)       # the other chaser fires too
    assert not c.engaged and c.id not in s.shots, (kind, c.engaged, s.shots)
    s.w.npc_hit_flush(a)                                     # the hits' damage goes in the per-second tick (npc_hit_tick)
    assert s.hp() < hp0, kind
    s.w.attacking = False                                     # attack cancelled: when the last hit's window (out_of_combat_sec) ends the zone protects again
    n0 = len(s.shots)
    s.think(a, b, now=time.time() + world.ITEMS['out_of_combat_sec'] + 0.5)
    assert not a.engaged and not b.engaged and len(s.shots) == n0, (kind, a.engaged, b.engaged)
    print('   %s: while fighting A %d, B %d shots; both let go when the attack was cancelled' % (kind, s.shots.count(a.id), s.shots.count(b.id)))


def enter_zone_without_attacking(kind):
    """When the hero enters without attacking the attacking aliens also let go and do not fire."""
    if kind == '5-2 base':
        s = Scene('b3s_92', 92)
        cx, cy, r = ML.safe_zones(92)[0]
        hx, hy = cx + r - 100, cy
    else:
        s, g, r = gate_scene('b3s')
        hx, hy = g['x'] + 300, g['y']
    s.hero_at(hx, hy)
    n = s.npc(9003, hx + 300, hy)
    hp0 = s.hp()
    for _ in range(4):
        s.think(n)
    assert not n.engaged and not s.shots and s.hp() >= hp0, (kind, n.engaged, s.shots)
    # an attacking alien outside does not start a new attack on the hero in the zone either
    far = s.npc(9004, hx + 900, hy, engaged=False)
    s.think(far)
    assert not far.engaged, kind
    print('   %s: nobody fired when he entered without attacking' % kind)


def permit_removed():
    """Death and jumping delete the permission: when the hero respawns in the zone the alien does not come back. Cloaking does not delete it: the attacking alien
    does not give up until EMP-01 (player report, f925eb81)."""
    s, g, r = gate_scene('permission')
    hx, hy = g['x'] + 300, g['y']
    s.hero_at(hx, hy)
    for name, open_, close in (('death', lambda: setattr(s.w, 'hero_dead', True), lambda: setattr(s.w, 'hero_dead', False)),
                          ('jump', lambda: setattr(s.w, 'jumping', True), lambda: setattr(s.w, 'jumping', False))):
        n = s.npc(9010, hx + 300, hy)
        s.w.target, s.w.attacking = n.id, True
        s.w.hit_npc(n.id, 5, 1)
        assert s.w.npc_retaliating(n), name
        open_()
        s.think(n)
        assert not n.engaged, name
        close()
        s.w.attacking = False                                       # death and jumping end the laser attack (laser_stop)
        s.think(n)
        assert not n.engaged and not s.w.npc_retaliating(n), name       # in the zone and not fighting: does not come back
    n = s.npc(9011, hx + 300, hy)
    s.w.target, s.w.attacking = n.id, True
    s.w.hit_npc(n.id, 5, 1)
    s.w.abilities.flags['cloak'] = True
    s.think(n)
    assert n.engaged and s.w.npc_retaliating(n)                       # cloaking does not stop the attacker
    s.w.abilities.flags['cloak'] = False
    s.w.attacking = False
    s.shots.clear()
    print('   death and jumping end the fight; cloaking does not')


def pet_hit_denies_permit():
    s, g, r = gate_scene('petpermit')
    hx, hy = g['x'] + 300, g['y']
    s.hero_at(hx, hy)
    n = s.npc(9020, hx + 300, hy, engaged=False)
    s.w.hit_npc(n.id, 5, 1, attacker=1234567)                      # the P.E.T.'s hit (attacker = P.E.T. id)
    assert n.engaged and not s.w.npc_retaliating(n)
    s.think(n)
    assert not n.engaged and not s.shots
    m = s.npc(9021, hx + 300, hy, engaged=False)
    s.w.target, s.w.attacking = m.id, True
    s.w.hit_npc(m.id, 5, 1)                                        # the hero's own attack
    assert s.w.npc_retaliating(m)
    s.w.attacking = False
    print('   only the P.E.T. hit does not count as fighting, an attack by the hero does')


def skill_same_rule():
    """The aliens' abilities (rocket) follow the same rule at the portal too (alien.hero_open)."""
    s, g, r = gate_scene('yet')
    s.hero_at(g['x'], g['y'])
    n = world.NPC(9030, '114', int(g['x'] + 400), int(g['y']))     # Annihilator
    s.w.npcs[n.id] = n
    n.engaged = True
    assert not s.w.alien.hero_open(time.time(), n)                 # the hero is not fighting: cannot fire
    s.w.target, s.w.attacking = n.id, True
    s.w.hit_npc(n.id, 1, 1)
    assert s.w.alien.hero_open(time.time(), n)                     # fighting: retaliates
    other = world.NPC(9031, '114', int(g['x'] + 400), int(g['y']))
    other.engaged = True
    assert s.w.alien.hero_open(time.time(), other)                 # the other chaser too
    s.w.attacking = False
    assert s.w.alien.hero_open(time.time(), other)                 # cancelled: the last hit's window continues
    assert not s.w.alien.hero_open(time.time() + world.ITEMS['out_of_combat_sec'] + 0.5, other)    # the window ended: neither can
    print('   alien abilities follow the same rule')


# ------------------------------------------------------------------ #14: wait at the edge, then wander a short way
def waits_at_edge():
    s, g, r = gate_scene('b14')
    cx, cy = g['x'], g['y']
    hx, hy = cx + r + 400, cy
    s.hero_at(hx, hy)
    n = s.npc(9040, hx + 120, hy)
    s.think(n)
    assert n.engaged
    s.hero_at(cx + 300, cy)                                        # the hero entered the zone, not attacking
    i, t = len(s.sent), time.time()
    s.think(n, now=t)
    assert not n.engaged and n.park == (cx, cy) and not n.flee, (n.engaged, n.park, n.flee)
    mv = s.moves(n.id, i)
    assert len(mv) == 1, mv
    d = math.hypot(mv[0]['x'] - cx, mv[0]['y'] - cy)
    assert r + 89 <= d <= r + 151, d                               # recording: 91-150 units beyond the edge
    wait = n.next_think - t
    assert 6 <= wait <= 13, wait                                   # recording: 6.9 / 8.9 / 12.7 s
    assert not w_near_zone(s, mv[0]['x'], mv[0]['y'])
    # when the wait ends it wanders a short way away from the zone (does not flee)
    i, t2 = len(s.sent), n.next_think + 0.01
    pos = n.mover.pos(t2)
    n.next_shot = 0
    s.w.think(n, t2)
    mv = s.moves(n.id, i)
    assert n.park is None and len(mv) == 1 and not n.flee, (n.park, mv)
    step = math.hypot(mv[0]['x'] - pos[0], mv[0]['y'] - pos[1])
    assert step <= 1201, step
    assert not w_near_zone(s, mv[0]['x'], mv[0]['y'])
    assert math.hypot(mv[0]['x'] - cx, mv[0]['y'] - cy) > r
    print('   %d units to the edge, wait %.1f s, then a short wander of %d units' % (d - r, wait, step))


def w_near_zone(s, x, y):
    return s.w.near_zone(x, y, 0)


def waiting_at_edge_attacks_on_exit():
    s, g, r = gate_scene('b14b')
    cx, cy = g['x'], g['y']
    s.hero_at(cx + r + 400, cy)
    n = s.npc(9041, cx + r + 520, cy)
    s.hero_at(cx + 300, cy)
    s.think(n)
    assert n.park and not n.engaged
    x, y = n.mover.pos(n.next_think)                               # it reached the edge
    n.mover = world.Mover(int(x), int(y))
    s.hero_at(int(x) + 250, int(y))                                # the hero left the zone and came next to the alien
    assert not s.w.in_peace(*s.w.hero_pos(time.time()))
    s.think(n)
    assert n.engaged, 'normal aggression towards a hero who leaves the zone'
    print('   the alien waiting at the edge attacks again when the hero leaves the zone')


def flees_like_before():
    """No waiting for lets-go not caused by the zone (death, jump, wave alien)."""
    s, g, r = gate_scene('b14c')
    cx, cy = g['x'], g['y']
    hx, hy = cx + r + 400, cy
    for name in ('death', 'jump'):
        s.hero_at(hx, hy)
        n = s.npc(9050, hx + 120, hy)
        setattr(s.w, 'hero_dead' if name == 'death' else 'jumping', True)
        s.think(n)
        setattr(s.w, 'hero_dead' if name == 'death' else 'jumping', False)
        assert not n.engaged and n.park is None, name
    s.hero_at(cx + 300, cy)
    h = s.npc(9051, hx + 120, hy)
    h.hunt = True                                                  # wave alien: waits in place
    s.think(h)
    assert h.park is None
    f = s.npc(9052, hx + 120, hy)
    with patch.object(s.w, 'near_zone', return_value=True):        # the edge point is in another zone: moves away as before
        s.think(f)
    assert not f.engaged and f.park is None
    print('   as before for death, jump, wave alien and no suitable edge')


def laser_end_goes_to_client():
    """User report 2026-10-26: an alien that let go stayed locked on the player and flew backwards (the client keeps the nose of a ship that opened its laser
    towards the old target until AttackAbortLaserCommand comes; H166). Every let-go path sends abort once, does not send while it continues."""
    def aborts(s, i):
        return [f['uid'] for m, f in s.sent[i:] if m == 'AttackAbortLaserCommand']
    s, g, r = gate_scene('abort')
    cx, cy = g['x'], g['y']
    hx, hy = cx + r + 400, cy
    s.hero_at(hx, hy)
    n = s.npc(9070, hx + 200, hy)
    i = len(s.sent)
    s.think(n)
    assert n.firing and n.id in s.shots and not aborts(s, i), (n.firing, s.shots, aborts(s, i))      # no abort while the fire continues
    # zone: the hero entered without attacking -> the alien lets go and exactly one abort
    s.hero_at(cx + 300, cy)
    i = len(s.sent)
    s.think(n)
    assert not n.engaged and not n.firing and aborts(s, i) == [n.id], (n.engaged, n.firing, aborts(s, i))
    s.think(n)
    assert aborts(s, i) == [n.id], 'not sent again'
    # the alien keeps firing at a hero fighting in the zone: no abort
    s.hero_at(cx + 300, cy)
    a = s.npc(9071, cx + 300 + 250, cy)
    s.w.target, s.w.attacking = a.id, True
    s.w.hit_npc(a.id, 5, 1)
    i = len(s.sent)
    s.think(a)
    s.think(a)
    assert a.firing and a.engaged and not aborts(s, i), (a.firing, a.engaged, aborts(s, i))
    s.w.jumping = True                                              # jumping: lets go, abort
    s.think(a)
    s.w.jumping, s.w.attacking = False, False
    assert not a.firing and aborts(s, i) == [a.id], aborts(s, i)
    # death: lets go, abort
    s.hero_at(hx, hy)
    m = s.npc(9072, hx + 200, hy)
    s.think(m)
    assert m.firing
    i = len(s.sent)
    s.w.hero_dead = True
    s.think(m)
    s.w.hero_dead = False
    assert not m.firing and aborts(s, i) == [m.id], aborts(s, i)
    # cloaking: the attacking alien does not give up until EMP-01 (player report, f925eb81): the fire continues, no abort
    m = s.npc(9074, hx + 200, hy)
    s.think(m)
    i = len(s.sent)
    s.w.abilities.flags['cloak'] = True
    s.think(m)
    s.w.abilities.flags['cloak'] = False
    assert m.firing and m.engaged and not aborts(s, i), aborts(s, i)
    # out of range: the hero moved away (closer than 2,500 units, far from the zone)
    s.hero_at(hx, hy)
    m = s.npc(9073, hx + 200, hy)
    s.think(m)
    assert m.firing
    s.hero_at(hx + 1200, hy)
    i = len(s.sent)
    s.think(m)
    assert m.engaged and not m.firing and aborts(s, i) == [m.id], (m.engaged, m.firing, aborts(s, i))
    # donuk (EMP, dondurma)
    s.hero_at(hx, hy)
    m = s.npc(9074, hx + 200, hy)
    s.think(m)
    assert m.firing
    i = len(s.sent)
    with patch.object(m.effect, 'frozen', return_value=True):
        s.think(m)
    assert not m.firing and aborts(s, i) == [m.id], aborts(s, i)
    # low health: when the escape ends and it parks
    s.hero_at(hx, hy)
    m = s.npc(9075, hx + 200, hy)
    s.think(m)
    assert m.firing
    i = len(s.sent)
    with patch.object(s.w.alien, 'low_health', return_value='park'):
        s.think(m)
    assert not m.firing and aborts(s, i) == [m.id], aborts(s, i)
    # a shot at a friendly ship (Echoes, Mimesis escort: w.ally.take_shot): the laser state opens, abort on let-go
    class Friendly:
        take_shot = staticmethod(lambda n, now: True)
    s.hero_at(hx, hy)
    m = s.npc(9077, hx + 200, hy)
    s.w.ally = Friendly()
    s.think(m)
    s.w.ally = None
    assert m.firing, 'a shot at a friend also opens the laser state'
    s.hero_at(hx + 1200, hy)
    i = len(s.sent)
    s.think(m)
    assert not m.firing and aborts(s, i) == [m.id], aborts(s, i)
    # leaving the map resets the state
    m = s.npc(9076, hx + 200, hy)
    s.think(m)
    s.w.keep_state, s.w.gate = True, None
    s.w.save_state()
    assert not m.firing
    print('   zone, jump, death, cloaking, out of range, frozen, park: AttackAbortLaserCommand once; none while fire continues')


def no_loop_when_path_closes():
    """Live: an attacking alien behind a structure (asteroid, portal zone) near the hero, with the chase path closed, attacked and let go
    at every step (0.1 s): 10 MoveCommand(stop)/s and "You escaped the attack" flooded. Now it lets go once and does not attack again for 6 s
    (if its path is closed while wandering, stop every 2 s)."""
    s = Scene('b14_path')
    s.hero_at(7900, 8000)
    n = s.npc(9500, 7100, 8000, engaged=False)
    t0 = time.time()
    i = len(s.sent)
    with patch.object(s.w, 'zone_circles', return_value=[(7500, 8000, 250)]):         # a structure in between: the path to the target point is closed
        for k in range(50):                                                      # 5 s, in 0.1 s steps
            s.w.think(n, t0 + k * 0.1)
        moves = [f for m, f in s.sent[i:] if m == 'MoveCommand' and f['userId'] == n.id]
        escaped = [f for m, f in s.sent[i:] if m == 'CombatStateCommand']
        assert len(moves) <= 3 and len(escaped) <= 1 and not n.engaged, (len(moves), len(escaped), n.engaged)    # before: 50 (every step)
        assert n.blocked > t0 + 5, 'the re-attack wait'
    print('   attacker with a closed path: at most 3 stop commands in 5 s (before: 50), a single "you escaped" message')


def state_record_resets():
    s, g, r = gate_scene('b14d')
    n = s.npc(9060, g['x'] + r + 300, g['y'], engaged=False)
    n.park = (g['x'], g['y'])
    s.w.keep_state, s.w.gate = True, None
    s.w.save_state()
    assert n.park is None
    print('   the wait is reset on leaving the map')


# ------------------------------------------------------------------ #4: P.E.T. combat does not put the hero in combat
def pet_scene(name):
    pr = new_profile(name, 5)
    pr.d['pet'] = PETM.new_pet(pr)
    sock = FakeSock()
    game.PROFILE = pr
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w, pet = s.world, s.pet
    pet.lasers = lambda: ['equipment_weapon_laser_lf-2'] * 2
    pet.shield_max = lambda: 9000
    with w.lock:
        pet.launch()
        for k in list(w.npcs):                                      # another alien must not touch the hero
            del w.npcs[k]
            w.visible.discard(k)
        w.hero = world.Mover(10000, 6500)                           # outside the protected zone (otherwise the loop lets the alien go)
        hx, hy = w.hero_pos(time.time())
        n = world.NPC(9101, LORDAKIA, int(hx + 600), int(hy))      # outside the NPC range (450), inside the P.E.T. range (1000)
        n.hp = n.d['hp'] = 10 ** 7
        n.shield = 10 ** 7
        n.next_think = time.time() + 3600
        n.engaged = True
        w.npcs[n.id] = n
        w.visible.add(n.id)
        pet.mover = world.Mover(int(hx + 450), int(hy))
        w.attacking, w.target, w.last_combat, w.last_hurt = False, None, 0.0, 0.0
        g = pr.d['ship']
        g['shieldMax'] = 40000
        pr.set_hull(hp=g['hitMax'] // 2, shield=20000)
        pet.next_shot = 0
    return s, sock, w, pet, n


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
                self.msgs.append((time.time(), name, f))


def pet_shot_does_not_put_hero_in_combat():
    s, sock, w, pet, n = pet_scene('b4')
    try:
        g = s.profile.d['ship']
        with w.lock:
            t = time.time()
            assert pet.fight(t) and pet.shooting == n.id
            assert w.last_combat == 0.0, w.last_combat               # the hero's combat time was not renewed
            assert pet.last_fight > 0                                # (the loop may have fired too)
            assert w.last_hurt == 0.0
        w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': 'equipment_extra_repbot_rep'})
        assert w.repairing, 'the repair robot must start while the P.E.T. fires'
        w.stop_repair()
        with w.lock:
            sh0 = g['shield']
            w.next_shield = 0
            w.shield_tick(time.time())
            assert g['shield'] > sh0, (sh0, g['shield'])            # the shield regenerates
        orig_has = EX.has
        EX.has = lambda p, key, sid=None: True if key == 'auto_repair' else orig_has(p, key, sid)
        try:
            with w.lock:
                w.next_auto = 0
                w.auto_tick(time.time())
            assert w.repairing, 'NC-RRB must start'
        finally:
            EX.has = orig_has
        print('   P.E.T. shot: last_combat=0, repair and shield work')
    finally:
        w.stop()


def pet_tied_to_own_combat():
    s, sock, w, pet, n = pet_scene('b4b')
    try:
        with w.lock:
            t = time.time()
            pet.d['shield'] = 0
            pet.last_fight = t                                       # the P.E.T. was just hit / fired
            pet.each_second(t)
            assert pet.d['shield'] == 0, 'the shield of the P.E.T. does not fill in its own fight'
            pet.each_second(t + ITEMS['out_of_combat_sec'] + 0.1)
            assert pet.d['shield'] > 0, 'it fills when out of combat'
            # the hero's own fight also keeps delaying the P.E.T.'s shield (old behaviour)
            pet.d['shield'] = 0
            pet.last_fight = 0.0
            w.last_combat = t
            pet.each_second(t)
            assert pet.d['shield'] == 0
        # the P.E.T. being hit does not put the hero in combat
        with w.lock:
            w.last_combat = 0.0
            pet.last_fight = 0.0
            assert pet.station_hit(10, 157000202, now=t) > 0
            assert pet.last_fight == t and w.last_combat == 0.0
        print('   P.E.T.: shield depends on its own fight, being hit does not put the hero in combat')
    finally:
        w.stop()


def heat_release_does_not_put_hero_in_combat():
    s, sock, w, pet, n = pet_scene('b4c')
    try:
        with w.lock:
            now = time.time()
            px, py = pet.pos(now)
            n.mover = world.Mover(int(px + 50), int(py))
            pet.gear = lambda t: dict(heat_sec=1, hp_sec=1, range=800, damage_per_sec=10) if t == PETM.HEAT_RELEASE else {}     # no fitted gear needed
            pet.release_end = now + 4
            pet.d['heat'] = 1000
            pet.release_step(now)
            assert pet.last_fight == now and w.last_combat == 0.0, (pet.last_fight, w.last_combat)
        print('   a Heat Release hit does not put the hero in combat')
    finally:
        w.stop()


def main():
    print('#3 retaliation in a protected zone')
    for kind in ('portal', 'station', '5-2 base'):
        zone_retaliation(kind)
        enter_zone_without_attacking(kind)
    permit_removed()
    pet_hit_denies_permit()
    skill_same_rule()
    print('#14 waiting at the edge')
    waits_at_edge()
    waiting_at_edge_attacks_on_exit()
    flees_like_before()
    state_record_resets()
    laser_end_goes_to_client()
    no_loop_when_path_closes()
    print('#4 P.E.T. combat')
    pet_shot_does_not_put_hero_in_combat()
    pet_tied_to_own_combat()
    heat_release_does_not_put_hero_in_combat()
    print('ALL OK')
    sys.stdout.flush()
    os._exit(0)


if __name__ == '__main__':
    main()
