"""Alien and map content test (roadmap stage 4; without a client):
- data: the new aliens with the client's models and npcIds (Protegit 81/12, Lordakium Spore, Century Falcon 120, Black Light
  strays, 5-4 pirates, Uber Protegit), the 5-4 and Cubikon Graveyard populations, Abide I/Steadfast III on X-BL, extra reward formats;
- abilities: Cubikon (summons Protegits, at most 30; refills when not being hit; fixed points on X-6), Lordakium spores (3/4/5,
  do not respawn, join the wave in the gate), Battleray (Interceptors, invulnerable and repairing while summons live, rage), Invoke XVI
  (8 Impulse II at 75% health, once), Mindfire Behemoth (breaks cloaking, slows, several targets at critical health), the StreuneR
  rocket and the Annihilator launcher, Barb's slowing orb (speed 120, does not stack, EMP removes it), The Stinger's singularity,
  Emperor Lordakium (vanishes, two fakes; a fake blows up, no reward, expires; refills while hidden), Emperor Kristallon (sticky
  bomb, splits by group size), Emperor Sibelon (speeds up, collects capsules, the player destroys the capsule; weakness ends on death), Insta-Shield;
- maps: Cubikon Graveyard (cloaking ends, slowing, decreasing bonus boxes, speed restored on exit), the hidden, relocating
  wormhole on 4-5, the jump CPU deviating to the graveyard, scheduled strays (once at their hour, no more that hour after death);
- session: a quest is accepted only next to the quest giver; Xenomit from the refinery and the gate counts for collecting quests; X-8 StreuneR,
  Epsilon and LoW location quests; Palladium -> gate energy on 5-2 (1 per 15); the 5-4 portal asks for a Silver Booty Key (a coin
  is turned into a key at the Assembly); repair voucher on the death screen; respawn at the gate on Hades (30 s); the Kuiper design (10,000 U if missing) and Kronos's
  Goliath Saturn; LoW (waves, four relay stations, Century Falcon, X-3 portal; return within 5 min after death, repair only at a station).
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_alien.py
"""
import json, math, os, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_alien_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_weekend_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import world                  # noqa: E402
import quest as G             # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # does not test the jump delay: instead of the recorded 3.05 s (like test_portal)
import galaxy_gates as GT             # noqa: E402
import low as LOW             # noqa: E402
import combat_items as CIT       # noqa: E402
import alien as ALN           # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def texts(i):
    return [f['message'] for f in since(i, 'LegacyModule')]


def run_timers(w):
    due, w.timers = w.timers, []
    for _, fn in due:
        fn()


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

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def legacy(self, i):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule']

    def screen(self, i):
        return [f['messageModule']['message']['baseKey'] for t, n, f in self.msgs[i:] if n == 'MessageCommand']


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def gate_type(key, npc_id):
    g = GT.GATES[key]
    return next(GT.npc_type(key, n, i) for n, w in enumerate(g['waves']) for i, a in enumerate(w['alien_spawns'])
                if a['npc_id'] == npc_id)


def data_checks():
    T = world.CFG['types']
    M = world.CFG['maps']
    assert (T['81']['npc_id'], T['81'].get('model')) == (12, None) and T['81']['name'] == '-=[ Protegit ]=-'
    assert (T['npc173']['model'], T['npc173']['npc_id'], T['npc173']['name']) == ('71', 173, '* Lordakium Spore *')   # appearance Lordakia
    assert (T['90']['npc_id'], T['90']['hp'], T['90']['shield']) == (120, 12000000, 9000000)
    assert [(T[k]['npc_id'], T[k].get('model', k)) for k in ('npc179', '215', '216', '218', '219', '220', 'npc268', 'npc269')] == [
        (179, '216'), (180, '215'), (181, '216'), (182, '218'), (183, '219'), (184, '220'), (268, '214'), (269, '217')]
    assert T['216']['hp'] == 2000000 and 'adaptation' in T['216']['_source']                 # wiki: "?"
    assert [(g['tip'], g['count']) for g in M['94']['npc']] == [('330', 1), ('331', 5), ('332', 12), ('333', 25), ('334', 40)]
    assert M['94']['size'] == [42000, 26200] and M['94']['_name'] == '5-4'
    assert [(g['tip'], g['count']) for g in M['42']['npc']] == [('80', 10), ('uber_protegit', 40)] and M['42']['bonus_boxes'] == 200 and M['42']['bonus_ucb_cap'][1] == 100000      # forum 127347, fandom "vast numbers" (2026-10-30)
    assert T['uber_protegit']['model'] == '81' and T['uber_protegit']['npc_id'] == 53      # client NpcNames: 53 "UberProtegit"
    assert {'npc268', 'npc269', '320'} <= {g['tip'] for g in M['306']['npc']} and T['320']['npc_id'] == 266
    assert ALN.of(T['320'])['rocket']['damage'] == 300000
    for mid in ('18', '22', '26'):                                                     # X-6: Cubikon's four points, strays
        assert len(M[mid]['fixed_spots']['80']) == 4 and [z['tip'] for z in M[mid]['scheduled']] == ['npc179', '218']
    assert [z['tip'] for z in M['20']['scheduled']] == ['216', '220'] and [z['tip'] for z in M['93']['scheduled']] == ['215', '219']
    extra = T['330']['extra_reward']
    assert extra['resource_collectable_darksilver-coin'] == 75 and extra['equipment_weapon_laser_caucasus'] == {'count': 1, 'probability': 0.005}
    assert extra['resource_collectable_isochronate'] == {'count': [20, 40], 'probability': 0.45}
    assert T['331']['extra_reward']['resource_booty-key-silver'] == {'count': 1, 'probability': 0.25}      # wiki "CHANCE:" (the rate is an adaptation; UZAYLILAR-26)
    assert T['225']['extra_reward']['resource_collectable_mindfire-cerebrum'] == [31, 41]
    assert world.extra_count(5) == 5 and 2 <= world.extra_count([2, 4]) <= 4
    assert world.extra_count({'count': 3, 'probability': 0}) == 0 and world.extra_count({'count': [7, 7], 'probability': 1}) == 7
    assert ALN.of(T['80'])['summon_on_hit']['type'] == '81' and not any(k.startswith('_') for k in ALN.of(T['80']))
    assert 'disappear' in ALN.of(T[gate_type('hades', 114)]) and 'spawn_on_death' in ALN.of(T[gate_type('hades', 8)])
    assert (H.name(94), H.name(42), H.name(200)) == ('5-4', '???', 'LoW') and H.level_required(94, 2) == 12
    assert any(g['target'] == 94 and g.get('fee') for g in H.gates(92)) and [g['target'] for g in H.gates(94)] == [92]
    assert all(any(g['target'] == 200 for g in H.gates(m)) for m in (3, 7, 11))


def abilities(pr):
    T = world.CFG['types']
    w = world.World(pr, send, lambda s: None, 22, None)          # 2-6
    w.hero = world.Mover(10000, 6000)
    stats = []
    w.stats_msgs = lambda: stats.append(1) or []
    g = pr.d['ship']
    big = lambda: (g.update(hitMax=10 ** 8), pr.set_hull(hp=10 ** 8, shield=0))
    big()
    npc = lambda key, dx=300, dy=0: w.spawn_npc_at(key, 10000 + dx, 6000 + dy)
    kill = lambda n: w.hit_npc(n.id, 10 ** 10, 1)
    now = time.time()

    # Cubikon: fixed points; when hit, 20 Protegits after 5.4 s (official server recording 2026-10-27; attacks immediately; user report 2026-10-25: they used to
    # come out right at the first shot), at most 30; when not hit, 125,000 per second
    pts = [tuple(p) for p in w.rules['fixed_spots']['80']]
    cubs = [w.spawn_npc('80', announce=False) for _ in range(4)]
    assert sorted((c.mover.x1, c.mover.y1) for c in cubs) == sorted(pts)
    c = npc('80')
    t0 = len(w.timers)
    w.hit_npc(c.id, 1000, 1)
    assert not c.children and c.next_summon >= time.time() + 4.9 and len(w.timers) == t0 + 1
    w.hit_npc(c.id, 1000, 1)
    assert not c.children and len(w.timers) == t0 + 1                # continuing to hit does not bring the summon forward
    when, fn = w.timers.pop()
    assert 4.9 <= when - time.time() <= 5.5
    c.next_summon = 0                                             # 5.4 s passed
    w.visible.add(c.id)
    i = len(SENT)
    fn()
    # at the start of the summon the Cubikon opens ("0|n|s|<id>", persistent visual: also for anyone who enters view later); the swarm appears in groups of 2-3 per second
    # within 100-2650 units of the player (official server recording 2026-10-27); the next summon starts after the whole swarm has appeared
    assert [f['message'] for f in since(i, 'LegacyModule') if '|n|s|' in f['message']] == ['0|n|s|%d' % c.id]
    assert w.show(c, time.time())[-1] == world.legacy('0|n|s|%d' % c.id)
    first = len(c.children)
    assert first in (2, 3) and len(w.timers) == t0 + 20 - first
    gaps = sorted(t - time.time() for t, f in w.timers[t0:])
    assert 5.9 <= gaps[-1] <= 9.1 and c.next_summon >= time.time() + gaps[-1] + 0.9, gaps
    secs = [round(g) for g in gaps] + [0] * first
    assert all(2 <= secs.count(x) <= 3 for x in set(secs) if x < max(secs)), secs      # the last group is the remainder
    run_timers(w)
    kids = [w.npcs[k] for k in c.children]
    assert len(kids) == 20 and all(k.tip == '81' and k.summoned and k.engaged and k.next_think <= time.time() for k in kids)
    hx, hy = w.hero_pos()
    assert all(99 <= math.hypot(k.mover.x1 - hx, k.mover.y1 - hy) <= 2651 for k in kids)
    w.hit_npc(c.id, 1000, 1)
    assert len(c.children) == 20                                  # cooldown
    for _ in range(15):
        c.next_summon = 0
        w.hit_npc(c.id, 1000, 1)
    run_timers(w)
    assert len(c.children) == 30 and not c.ab['summon_queued']      # the queued ones count toward 30 at most
    c.hp, c.last_hit, c.next_regen = 1000000, time.time() - 11, 0
    w.npc_regen(c, time.time())
    assert c.hp == 1125000
    # each alien's shield refills by itself, its health does not (player report 2026-11-02: only Cubikon had it, and only health)
    s = w.spawn_npc_at('85', 3000, 3000)
    hp0, s.shield, s.next_shield_regen = s.hp, 0, 0
    w.effects_tick(time.time())
    assert s.shield == max(1, int(s.d['shield'] * 0.0025)) and s.hp == hp0, (s.shield, s.hp)
    w.effects_tick(time.time())                                    # once a second
    assert s.shield == max(1, int(s.d['shield'] * 0.0025))
    # Protegits hit and run (user report 2026-10-27): they come 150-320 units beside the player, wait one or two shots,
    # move away to 450-850 units, come back shortly after; they stay on their own side (the swarm does not bunch up on the ship). While not attacking they roam around
    # the Cubikon; if the player is farther than 1,600 units from the Cubikon they give up the chase (2026-10-25)
    k = kids[0]
    w.visible.add(k.id)                                               # can spawn up to 2,650 units away (outside view)
    assert k.guard[0] == c.id and w.ward_of(k) is c
    cx, cy = c.mover.pos(time.time())
    for hero in ((hx, hy), (cx + 1300, cy)):                          # the second: far from the Cubikon but inside the leash
        w.hero = world.Mover(*hero)
        hx, hy = w.hero_pos()
        k.ab.pop('nearby', None)
        dists = []
        for _ in range(6):
            k.mover = world.Mover(hx + 400, hy + 100)
            k.engaged, k.next_think = True, 0
            i = len(SENT)
            w.think(k, time.time())
            mv = [f for f in since(i, 'MoveCommand') if f['userId'] == k.id]
            assert mv and mv[0]['timeToTarget'] > 0 and k.engaged and k.next_think >= time.time() + 0.5 + 0.7, mv
            dists.append(math.hypot(mv[0]['x'] - hx, mv[0]['y'] - hy))
            assert mv[0]['x'] > hx - 50, mv                              # on its own side (the player's right)
        assert all(148 <= d <= 322 for d in dists[0::2]) and all(448 <= d <= 852 for d in dists[1::2]), dists
    # player report 2026-10-28: when the attack is dropped it does not turn back, it fights until the Cubikon dies (no give-up time)
    c.last_hit = k.last_hit = time.time() - 600
    k.mover = world.Mover(hx + 400, hy + 100)
    k.engaged, k.next_think = True, 0
    w.think(k, time.time())
    assert k.engaged and not w.leashed(k, c, hx, hy, time.time())
    w.hero = world.Mover(cx + 3000, cy)                               # player far from the Cubikon: it gives up the chase and returns to the Cubikon
    hx, hy = w.hero_pos()
    for _ in range(4):
        k.mover = world.Mover(hx - 200, hy + 100)
        k.engaged, k.next_think = True, 0
        i = len(SENT)
        w.think(k, time.time())
        mv = [f for f in since(i, 'MoveCommand') if f['userId'] == k.id]
        assert mv and 249 <= math.hypot(mv[0]['x'] - cx, mv[0]['y'] - cy) <= 751 and not k.engaged, mv
        w.think(k, time.time())
        assert not k.engaged                                          # aggression does not restart
    w.hero = world.Mover(2000, 2000)                                  # player far away: it roams around the Cubikon
    for _ in range(6):
        k.engaged, k.next_think = False, 0
        i = len(SENT)
        w.think(k, time.time())
        mv = [f for f in since(i, 'MoveCommand') if f['userId'] == k.id]
        assert mv and 249 <= math.hypot(mv[0]['x'] - cx, mv[0]['y'] - cy) <= 751 and not k.engaged, mv
        k.mover = world.Mover(mv[0]['x'], mv[0]['y'])
    w.hero = world.Mover(10000, 6000)
    c.alive = False
    assert w.ward_of(k) is None                                        # when the Cubikon dies, like an ordinary alien
    c.alive = True
    # when the Cubikon dies only its own Protegits roam without chasing anyone and vanish within 20 s at most; the other Cubikon's stay
    # (user report 2026-10-25)
    c2 = npc('80', dx=-3000)
    c2.ab['summon_hit'] = time.time()                                # the first cooldown passed
    w.hit_npc(c2.id, 1000, 1)
    run_timers(w)
    kids, kids2 = [w.npcs[x] for x in c.children], [w.npcs[x] for x in c2.children]
    assert len(kids) == 30 and len(kids2) == 20
    kill(c)
    end = time.time()
    assert not c.alive and all(k.passive and not k.engaged and end + 9 <= k.ab['lifetime'] <= end + 20.5 for k in kids)
    assert not any('lifetime' in k.ab for k in kids2)
    w.alien.tick(end + 20.5)
    assert not any(k.id in w.npcs for k in kids) and all(w.npcs.get(k.id) is k and k.alive for k in kids2)
    kill(c2)
    w.alien.tick(time.time() + 20.5)
    assert not any(k.id in w.npcs for k in kids2)

    # Lordakium spores: 3 / 4 / 5; they do not respawn; in the gate they join the wave
    for key, want in (('77', 3), ('28', 4), ('41', 5)):
        before = {n.id for n in w.npcs.values() if n.tip == 'npc173'}
        kill(npc(key))
        spores = [n for n in w.npcs.values() if n.tip == 'npc173' and n.id not in before]
        assert len(spores) == want and all(s.summoned for s in spores), (key, len(spores))
    pend = len(w.pending)
    kill(spores[0])
    assert len(w.pending) == pend                                 # the spore does not respawn

    class Gate:
        npcs = set()
    w.gate = Gate()
    lk = w.spawn_npc_at(gate_type('hades', 8), 10500, 6000)
    lk.gate = True
    w.gate.npcs.add(lk.id)
    kill(lk)
    assert len(w.gate.npcs) == 4 and all(w.npcs[i].gate for i in w.gate.npcs if i in w.npcs)
    w.gate = None

    # Battleray: 3 Interceptors; invulnerable while alive and repairs 600 per second; rage (player + P.E.T.): x1.5, +2 summons, 30,000
    b = npc('115')
    w.hit_npc(b.id, 100, 1)
    assert [w.npcs[k].tip for k in b.children] == ['111'] * 7          # forum 1885: 7 Interceptors per player
    hp0 = (b.hp, b.shield)
    w.hit_npc(b.id, 50000, 1)
    assert (b.hp, b.shield) == hp0                                # instant shield (ISH)
    b.hp, b.ab['repair'] = b.d['hp'] - 50000, 0
    w.alien.summon_repair(b, time.time())
    assert b.hp == b.d['hp'] - 49400
    assert w.alien.laser_factor(b, time.time()) == 1.0
    w.alien.attacked(b, 999, time.time())                          # the P.E.T. attacked too
    assert w.alien.enraged(b, time.time()) and w.alien.laser_factor(b, time.time()) == 1.5
    b.next_summon = 0
    w.hit_npc(b.id, 100, 1)
    assert len(b.children) == 9          # 7 + 2 from the rage
    b.ab['repair'] = 0
    w.alien.summon_repair(b, time.time())
    assert b.hp == b.d['hp'] - 19400
    for k in list(b.children):
        kill(w.npcs[k])
    w.hit_npc(b.id, 50000, 1)
    assert b.hp < b.d['hp'] - 19400                               # the summons take damage when they die

    # Invoke XVI: 8 Impulse II at 75% health, once
    v = npc('221', 0, 500)
    v.hp = int(v.d['hp'] * 0.76)
    w.hit_npc(v.id, 1000000, 1)
    imps = [w.npcs[k] for k in v.children]
    assert len(imps) == 8 and all(x.tip == '213' for x in imps)
    w.hit_npc(v.id, 1000000, 1)
    assert len(v.children) == 8

    # Mindfire Behemoth: breaks cloaking; slows; at critical health also the P.E.T.
    m = npc('225', 0, -900)
    speed0 = pr.mods().get('speed', 0)
    pr.d['cpu_hidden'] = True
    i = len(SENT)
    w.alien.tick(time.time())
    assert not pr.d['cpu_hidden'] and '0|n|INV|%d|0' % w.hid in texts(i)
    w.alien.after_shot(m, time.time(), True)
    assert abs(pr.mods().get('speed', 0) - (speed0 - 0.5)) < 1e-9 and stats
    w.hero_effects.remove('slow')
    assert not w.alien.extra_target(m, time.time())
    m.hp = int(m.d['hp'] * 0.2)
    assert w.alien.extra_target(m, time.time())

    # Barb: slowing orb (speed at most 120; refreshes, does not stack; 300 units); EMP removes it
    bb = npc('332', 200, 0)
    w.alien.after_shot(bb, time.time(), True)
    w.alien.after_shot(bb, time.time(), True)
    assert pr.mods()['max_speed'] == 120 and len(w.hero_effects.get('speed_limit')) == 1
    far = npc('332', 2000, 0)
    w.hero_effects.remove('speed_limit')
    w.alien.after_shot(far, time.time(), True)
    assert 'max_speed' not in pr.mods()
    w.alien.after_shot(bb, time.time(), True)
    assert not any('SAB_SHOT' in m for m in texts(0))                    # Barb: no chasing orb visual
    sb = npc('113', 200, 0)                                                # Saboteur: the slowing orb chases the ship
    i = len(SENT)
    w.alien.after_shot(sb, time.time(), True)
    assert '0|n|SAB_SHOT|%d|%d' % (sb.id, w.hid) in texts(i), texts(i)
    emp = 'ammunition_specialammo_emp-01'
    pr.add_ammo(emp, 1)
    w.menu_action({'menuItemId': emp, 'actionType': 1})
    assert 'max_speed' not in pr.mods()

    # StreuneR rocket, Annihilator launcher: with their own cooldown, after the flight onto the hull/shield
    CMB = world.COMBAT
    old = CMB['rocket_hit_chance']
    CMB['rocket_hit_chance'] = 1.0
    r = npc('85', 300, 0)
    r.engaged = True
    w.hit_until.clear()                                  # outside the frequent-damage window: the hit goes out immediately (merge_hits)
    i = len(SENT)
    w.alien.rocket(r, time.time())
    assert '0|v|%d|%d|H|1|0|0' % (r.id, w.hid) in texts(i)
    w.alien.rocket(r, time.time())
    assert texts(i).count('0|v|%d|%d|H|1|0|0' % (r.id, w.hid)) == 1    # cooldown
    run_timers(w)
    hit = [f for f in since(i, 'AttackHitCommand') if f['attackerId'] == r.id]
    assert hit and hit[0]['attackType']['attackTypeValue'] == 0 and 2550 <= hit[0]['damage'] <= 3000, hit
    a = npc('114', -300, 0)
    a.engaged = True
    i = len(SENT)
    w.alien.rocket(a, time.time())
    dmg = since(i, 'HellstormAttackCommand')
    assert dmg and dmg[0]['attackerId'] == a.id and dmg[0]['targetId'] == w.hid and dmg[0]['currentLoad'] == 3   # fandom: 3 rockets
    run_timers(w)
    assert len(since(i, 'HellstormAttackCommand')) == 1                                    # a curved salvo with a single command
    run_timers(w)                                    # rockets falling in the same window merge into one count (merge_hits)
    assert any(f['attackerId'] == a.id and f['damage'] >= 10200 for f in since(i, 'AttackHitCommand'))
    CMB['rocket_hit_chance'] = old

    # The Stinger: singularity 20,000 per second, at most 300,000, range 800
    st = npc('330', 500, 0)
    st.engaged = True
    t0 = time.time()
    i = len(SENT)
    w.alien.singularity(st, t0)
    vm = [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == 21]                # vortex (live test H30)
    assert vm and vm[-1]['activated'] and vm[-1]['userId'] == w.hid
    i = len(SENT)
    for k in range(1, 20):
        w.hit_until.clear()                              # each second in its own window (merge_hits)
        w.alien.dot_tick(t0 + k + 0.01)
    dots = [f['damage'] for f in since(i, 'AttackHitCommand') if f['attackerId'] == st.id]
    assert 260000 <= sum(dots) <= 300000 and set(dots) == {20000}, dots
    assert not w.alien.hero_dots
    assert [f['activated'] for f in since(i, 'VisualModifierCommand') if f['modifier'] == 21] == [False]

    # Elite Mimesis (forum board-en 127094): in-game HP/shield/per-hit damage, Raging/Cloning/Cloned/Kamikaze/Reflector passive,
    # Escort Key chance rising with difficulty
    stats_ = {k: (T['event_%s_mimesis' % k]['hp'], T['event_%s_mimesis' % k]['shield'], T['event_%s_mimesis' % k]['damage'],
                  T['event_%s_mimesis' % k]['aggressive']) for k in ('hexor', 'raging', 'cloning', 'cloned', 'terror', 'kamikaze', 'reflector')}
    assert stats_ == {'hexor': (300000, 200000, 6000, True), 'raging': (900000, 600000, 9000, False),
                      'cloning': (1800000, 1200000, 38000, False), 'cloned': (300000, 200000, 6500, False),
                      'terror': (2700000, 1800000, 80000, True), 'kamikaze': (300000, 200000, 0, False),
                      'reflector': (3750000, 2500000, 0, False)}, stats_
    keys_ = [T['event_%s_mimesis' % k]['extra_reward']['resource_key_access-escort']['probability'] for k in ('hexor', 'raging', 'cloning')]
    assert keys_ == sorted(keys_) and T['event_cloning_mimesis']['double_chance'] > 0
    # Hexor: slow (DCR-250) / ice (R-IC3) rockets, no rocket damage
    CMB['rocket_hit_chance'] = 1.0
    hx_ = npc('event_hexor_mimesis', 300, 0)
    hx_.engaged = True
    i = len(SENT)
    w.alien.rocket(hx_, time.time())
    run_timers(w)
    CMB['rocket_hit_chance'] = old
    assert any(t_ in ('0|v|%d|%d|H|10|0|0' % (hx_.id, w.hid), '0|v|%d|%d|H|18|0|0' % (hx_.id, w.hid)) for t_ in texts(i)), texts(i)
    assert (w.hero_effects.get('slow') or w.hero_effects.get('frozen')) and not [f for f in since(i, 'AttackHitCommand') if f['attackerId'] == hx_.id]
    w.hero_effects.remove('slow')
    w.hero_effects.remove('frozen')
    # Reflector: radiation 18,000/s for 10 s (180,000), 6 s cooldown after it; EMP removes it; reversed controls below 50% HP
    rf = npc('event_reflector_mimesis', 500, 0)
    rf.engaged = True
    t0 = time.time()
    w.alien.singularity(rf, t0)
    assert w.alien.hero_dots[-1]['damage_per_sec'] == 18000 and w.alien.hero_dots[-1]['remaining'] == 180000 and rf.ab['singularity'] == t0 + 16
    pr.add_ammo(emp, 1)
    w.items.ready = lambda *a: True
    w.menu_action({'menuItemId': emp, 'actionType': 1})
    del w.items.ready
    assert not w.alien.hero_dots
    rf.shield, rf.hp = 0, rf.d['hp'] // 2 + 1000
    w.alien.mirror_end = 0.0
    w.hit_npc(rf.id, 5000, 1)
    assert rf.ab.get('reverse') and w.alien.mirror_end > time.time() + 4
    # Kamikaze: the blast's shield/hull split is inverted (80/20 generators -> 20/80); cloaking breaks its lock
    sm_ = g.get('shieldMax')
    g['shieldMax'] = 10 ** 6
    pr.set_hull(hp=10 ** 8, shield=10 ** 6)
    pr.d['shield_absorb'] = 0.8
    kz = npc('event_kamikaze_mimesis', 100, 0)
    kz.engaged = True
    hp0_, sh0_ = g['hitPoints'], g['shield']
    w.alien.kamikaze(kz, time.time())
    assert sh0_ - g['shield'] == 4000 and hp0_ - g['hitPoints'] == 16000 and kz.id not in w.npcs, (sh0_ - g['shield'], hp0_ - g['hitPoints'])
    kz = npc('event_kamikaze_mimesis', 100, 0)
    kz.engaged = True
    w.abilities.cloaked = lambda now=None: True
    w.alien.kamikaze(kz, time.time())
    del w.abilities.cloaked
    assert not kz.engaged and kz.id in w.npcs
    g['shieldMax'] = sm_
    big()
    # Cloning: 3 clones once
    cl = npc('event_cloning_mimesis', 400, 0)
    w.hit_npc(cl.id, 1000, 1)
    assert len(cl.children) == 3
    for c_ in [w.npcs[x] for x in cl.children]:
        kill(c_)
    w.hit_npc(cl.id, 1000, 1)
    assert not [x for x in cl.children if x in w.npcs and w.npcs[x].alive]
    # Terror: below 50% and 25% HP it flees to repair, launching 5 Kamikaze each time
    tr = npc('event_terror_mimesis', 400, 0)
    tr.engaged, tr.shield, tr.hp = True, 0, tr.d['hp'] // 2 + 1000
    w.hit_npc(tr.id, 5000, 1)
    assert len(tr.children) == 5 and w.alien.low_health(tr, time.time()) == 'flee'
    del tr.ab['flee']
    assert w.alien.low_health(tr, time.time()) is None                 # once per threshold
    tr.hp = tr.d['hp'] // 4 + 1000
    w.hit_npc(tr.id, 5000, 1)
    assert len(tr.children) == 10 and w.alien.low_health(tr, time.time()) == 'flee'

    # Emperor Lordakium (Hades): vanishes after losing 1,280,000 hull (shield damage does not count), appears in different directions within the player's view
    # with two fakes; a fake blows up and gives no reward; refills while hidden; expires (player report 2026-10-30)
    ekey = gate_type('hades', 114)
    e = npc(ekey, 400, 0)
    e.gate = True
    w.target = e.id
    w.hit_npc(e.id, 1300000, 1)
    assert not e.ab.get('hidden') or e.shield == 0          # damage that goes to the shield does not count while it has a shield
    e.ab.pop('loss', None)
    e.ab.pop('last_hp', None)
    e.shield = 0
    e.hp = e.d['hp']
    i = len(SENT)
    w.hit_npc(e.id, 1300000, 1)
    ex, ey = e.mover.pos(time.time())
    assert 1000 <= math.hypot(ex - 10000, ey - 6000) <= world.COMBAT["sight_range"] and e.ab.get("hidden") and w.target is None
    fakes = [n for n in w.npcs.values() if n.tip == 'fake_' + ekey]
    assert len(fakes) == 2 and all(f.d['name'] == e.d['name'] and f.model == '123' and f.hp == 1 for f in fakes)
    assert 'ShipDeselectionCommand' in [n for n, f in SENT[i:]]
    e.hp -= 100000
    hp1 = e.hp
    w.alien.hidden_regen(e, time.time())
    assert e.hp == hp1 + 40000
    f0 = fakes[0]
    w.hero = world.Mover(*[int(v) for v in f0.mover.pos(time.time())])
    timers0 = len(w.timers)
    w.hit_until.clear()                                  # in its own window (merge_hits)
    i = len(SENT)
    kill(f0)
    boom = [f for f in since(i, 'AttackHitCommand') if f['attackerId'] == f0.id]
    assert boom and boom[0]['damage'] == 60000 and len(w.timers) == timers0     # explosion; no reward and no boxes
    fakes[1].ab['lifetime'] = time.time() - 1
    w.alien.tick(time.time())
    assert fakes[1].id not in w.npcs
    w.hero = world.Mover(10000, 6000)

    # Emperor Kristallon: sticky bomb every 30 s; single player: 300,000 / 4
    k = npc(gate_type('hades', 115), 300, 0)
    k.engaged = True
    w.alien.bomb(k, time.time())
    assert k.ab['bomb'] > time.time() + 29
    k.ab['bomb'] = time.time() - 1
    i = len(SENT)
    w.alien.bomb(k, time.time())
    run_timers(w)
    assert [f['damage'] for f in since(i, 'AttackHitCommand') if f['attackerId'] == k.id] == [75000]

    # Emperor Sibelon: 380 when its shield runs out; a capsule appears, the Emperor collects it (damage: +10% to itself, -10% to the player); the player destroys it
    s = npc(gate_type('hades', 113), 300, 0)
    s.engaged = True
    s.shield = 0
    i = len(SENT)
    w.alien.speed_skill(s, time.time())
    assert s.speed() == 380 and len(w.alien.capsules) == 1
    aid, cap = next(iter(w.alien.capsules.items()))
    open_ = since(i, 'AssetCreateCommand')
    assert open_ and open_[0]['type']['typeValue'] == ALN.BUFF_CAPSULE and open_[0]['assetId'] == aid
    assert any(f['userId'] == s.id for f in since(i, 'MoveCommand'))
    cap['type'] = 'damage'
    s.mover = world.Mover(cap['x'], cap['y'])
    w.alien.speed_skill(s, time.time())
    assert since(i, 'StartCapsuleCollectCommand')[0] == {'collectorId': s.id, 'assetId': aid, 'timer': 3}   # seconds (audit S3, K4a-3)
    cap['collecting'] = time.time() - 1
    las = pr.mods().get('laser', 0)
    w.alien.speed_skill(s, time.time())
    assert aid not in w.alien.capsules and s.ab['damage_bonus'] == 0.1 and abs(pr.mods().get('laser', 0) - (las - 0.1)) < 1e-9
    assert since(i, 'AssetRemoveCommand')[0]['uid'] == aid
    s.ab['capsule_at'] = 0
    w.alien.speed_skill(s, time.time())
    aid2, cap2 = next(iter(w.alien.capsules.items()))
    w.hero = world.Mover(cap2['x'] + 50, cap2['y'])
    w.alien.capsule_tick(time.time())
    assert not w.alien.capsules                                    # passed by the player
    w.hero = world.Mover(10000, 6000)
    kill(s)
    assert abs(pr.mods().get('laser', 0) - las) < 1e-9             # the weakness ends when the Emperor dies

    # Insta-Shield: all damage to the alien (rocket, bomb ...) is zero; equipment in the alien's extra reward
    w.hero_effect('immune_until', 5)
    assert w.hurt_hero(5000, k)[-1][1]['damage'] == 0
    w.hero_effects.remove('immune_until')
    got, events = [], []
    w.grant = lambda loot, n: got.append((loot, n)) or []
    w.quest_event = lambda kind, **kw: events.append((kind, kw)) or []
    T['test_stinger'] = dict(T['330'], extra_reward={'equipment_weapon_laser_caucasus': {'count': 1, 'probability': 1},
                                                'resource_collectable_darksilver-coin': 75})
    ts = npc('test_stinger')
    coins = pr.resource('resource_collectable_darksilver-coin')
    w.extra_loot(ts)
    assert got == [('equipment_weapon_laser_caucasus', 1)] and pr.resource('resource_collectable_darksilver-coin') == coins + 75
    assert ('loot', {'loot': 'resource_collectable_darksilver-coin', 'amount': 75, 'map': 22}) in events
    del T['test_stinger']

    # the jump CPU deviates to the graveyard (chance from the item settings; 100% in the test)
    jumps = []
    w.on_jump = lambda dest, gate, pos=None: jumps.append((dest, pos))
    old = CIT.S['jump_cpu']['graveyard_chance']
    CIT.S['jump_cpu']['graveyard_chance'] = 1.0
    w.last_combat = 0
    w.items.jump = dict(target=5, time=0, cpu='equipment_extra_cpu_jp-01', start=time.time(), voucher=False)
    w.items.jump_tick(time.time())
    CIT.S['jump_cpu']['graveyard_chance'] = old
    assert jumps == [(42, None)] and CIT.jump_allowed('equipment_extra_cpu_jp-01', 42) and not CIT.jump_allowed('equipment_extra_cpu_jp-01', 200)
    w.jumping = False

    # scheduled stray (X-6: Urge IV): once at its hour; after death it does not spawn again that hour; none if the hour passed
    hm = time.strftime('%H:%M', time.localtime(time.time() - 60))
    w.rules = dict(w.rules, scheduled=[{'tip': 'npc179', 'hours': [hm]}])
    w.next_drifter = 0
    w.drifter_tick(time.time())
    urge = [n for n in w.npcs.values() if n.tip == 'npc179']
    assert len(urge) == 1 and urge[0].summoned and urge[0].ab['scheduled']
    w.next_drifter = 0
    w.drifter_tick(time.time())
    assert len([n for n in w.npcs.values() if n.tip == 'npc179']) == 1
    kill(urge[0])
    assert urge[0].ab['scheduled'] in pr.d['scheduled']
    w.next_drifter = 0
    w.drifter_tick(time.time())
    assert not [n for n in w.npcs.values() if n.tip == 'npc179']
    w.rules['scheduled'] = [{'tip': 'npc179', 'hours': [time.strftime('%H:%M', time.localtime(time.time() - 7300))]}]
    w.next_drifter = 0
    w.drifter_tick(time.time())
    assert not [n for n in w.npcs.values() if n.tip == 'npc179']
    big()


def maps(pr):
    # Cubikon Graveyard: cloaking ends, slowing; bonus boxes 1,000 UCB-100, 500 UCB-100, 500 MCB-50 ...; on exit the speed returns to its former value
    pr.d['cpu_hidden'] = True
    w = world.World(pr, send, lambda s: None, 42, None)
    base_speed = pr.mods().get('speed', 0)
    speeds = []
    w.stats_msgs = lambda: speeds.append(pr.mods().get('speed', 0)) or []
    w.hero = world.Mover(10500, 6550)
    w.start()
    try:
        assert not pr.d['cpu_hidden'] and abs(pr.mods().get('speed', 0) - base_speed) < 1e-9      # forum 127347: no permanent slowing (Uber Protegit shot)
        assert sorted(n.tip for n in w.npcs.values()).count('80') == 10 and not w.gates
        assert set(w.repair_offers()) == {world.REPAIR_BASE, world.REPAIR_LOCATION}
        boxes = [h for h, b in w.boxes.items() if b['tip'] == 'BONUS_BOX']
        assert len(boxes) == 200
        ucb, mcb = pr.ammo('ammunition_laser_ucb-100'), pr.ammo('ammunition_laser_mcb-50')
        f = 1 + pr.mods().get('bonus_box', 0)                              # Tractor Beam (pilot skill)
        for h in boxes[:3]:
            w.take_box(h)
        assert pr.ammo('ammunition_laser_ucb-100') == ucb + 3 * int(1000 * f)          # forum 127347: 100.000'e dek 1.000'er UCB-100
        w.boxes_taken = 100
        w.take_box(boxes[3])
        assert pr.ammo('ammunition_laser_ucb-100') == ucb + 3 * int(1000 * f)          # LCB-10 after the cap
        pr.d['cpu_hidden'] = True
        w.next_rules = 0
        w.rules_tick(time.time())
        assert not pr.d['cpu_hidden']                              # cloaking cannot be used in the graveyard
    finally:
        w.stop()
    assert pr.mods().get('speed', 0) == base_speed and (not speeds or speeds[-1] == base_speed)

    # the hidden wormhole on 4-5: invisible on the minimap, not a safe zone, relocates
    i = len(SENT)
    w = world.World(pr, send, lambda s: None, 29, None)
    w.start()
    try:
        g = next(x for x in w.gates if x['gateId'] == world.WORMHOLE_ID)
        assert g['target'] == 42 and g['hidden'] and g not in w.peace_gates()
        jc = [f for f in since(i, 'JumpgateCreateCommand') if f['gateId'] == world.WORMHOLE_ID]
        assert jc and jc[0]['isVisibleOnMinimap'] is False
        with w.lock:
            w.wormhole = (g, time.time() - 1)
            w.next_rules = 0
            w.rules_tick(time.time())
        g2 = next(x for x in w.gates if x['gateId'] == world.WORMHOLE_ID)
        assert g2 is not g and w.wormhole[1] > time.time() + 500
    finally:
        w.stop()

    # Palladium: ore on 5-1 and 5-3
    w = world.World(pr, send, lambda s: None, 93, None)
    w.spawn_ores()
    assert w.ores and {o['tip'] for o in w.ores.values()} == {8}


def session(pr):
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 8, factionId=2, level=30)
    pr.d['ores'] = []
    pr.sync_cargo()
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    qp = s.gates

    def goto(map_id, pos):
        s.change_map(map_id, None, pos)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        return s.world

    def jump_through(g):
        with s.world.lock:
            s.world.hero = world.Mover(g['x'], g['y'])
            s.world.check_gates(time.time())
        req('JumpRequest')

    def ready_after_jump():
        assert wait_for(lambda: s.map_pending, 6), 'the jump did not happen'
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        return s.world

    try:
        w = s.world
        # ------------------------------------------------ proximity to the quest giver
        pr.d['quests']['done'] += [20000]
        q = 118012                                                                # Alien Ore: collect 100 Xenomit
        assert G.QUESTS[q]['name'] == 'Alien Ore' and s.quest.status(q)[0] == G.NOT_STARTED
        with w.lock:
            w.hero = world.Mover(10000, 6000)
        assert wait_for(lambda: w.near_giver is None)
        i = len(sock.msgs)
        req('QuestAcceptRequest', questId=q)
        assert '0|A|STM|msg_maybe_quest_at_nyx' in sock.legacy(i) and str(q) not in pr.d['quests']['active']
        giver = w.givers[0]
        with w.lock:
            w.hero = world.Mover(giver[1] + 200, giver[2])
        assert wait_for(lambda: w.near_giver == giver[0])
        for qq in (q, 108006):                                                     # + Breakthrough: 50 Prometid
            req('QuestAcceptRequest', questId=qq)
            assert str(qq) in pr.d['quests']['active'], qq
        # the gate's Xenomit and the refinery count toward collecting quests
        msgs = qp.give({'xenomit': 30})
        assert any(n == 'QuestConditionUpdateCommand' and f['state']['currentValue'] == 30 for n, f in msgs)
        pr.add_ores({0: 200, 1: 100})
        i = len(sock.msgs)
        req('LabRefinementRequest', toProduce={'oreType': {'typeValue': 4}, 'count': 5})
        assert any(f['state']['currentValue'] == 5 for f in sock.all(i, 'QuestConditionUpdateCommand'))
        # another company's base and X-5 (EIC pilot): the quest giver and base objects cannot be used, the template's clickable HQ closes
        # (user report 2026-10-25: could use the VRU/MMO base and the quest tower of the X-5s)
        for mid in (1, 17):
            i = len(sock.msgs)
            w = goto(mid, None)
            assert not w.givers and w.foreign_assets, (mid, w.givers, w.foreign_assets)
            assert wait_for(lambda: {f['mapAssetId'] for f in sock.all(i, 'MapAssetActionAvailableCommand')
                                     if f['state'] == 1 and not f['activatable']} >= set(w.foreign_assets))
            gx, gy = next((a['posX'], a['posY']) for n, a in s.TEMPLATE.world_msgs(mid, 'entry') if n == 'AssetCreateCommand'
                          and a['type']['typeValue'] == 34) if hasattr(s, 'TEMPLATE') else \
                next((a['posX'], a['posY']) for n, a in game.TEMPLATE.world_msgs(mid, 'entry') if n == 'AssetCreateCommand'
                     and a['type']['typeValue'] == 34)
            with w.lock:
                w.hero = world.Mover(gx + 100, gy)
            time.sleep(0.4)
            assert w.near_giver is None and not any(f['questGivers'] for f in sock.all(i, 'QuestGiversAvailableCommand'))
        w = goto(5, None)
        assert w.givers
        # X-8 StreuneR, Epsilon and LoW locations
        x8 = next(k for k, v in G.QUESTS.items() if v['name'] == 'Threat Level Upgraded')
        assert next(G.conditions(G.QUESTS[x8]['root']))['matches'] == ['11']
        assert G.maps_for('Epsilon Gate', 2) == [70] and G.maps_for('LoW', 2) == [200]

        # ------------------------------------------------ death screen: repair voucher
        with w.lock:
            qp.d['voucher'] = 2
            w.hero = world.Mover(10000, 6000)
            pr.set_hull(hp=0)
            w.hero_death([], None)
            opts = {o['repairType']['repairTypeValue']: o for o in w.repair_options()}
        assert opts[world.REPAIR_LOCATION]['price']['amount'] == 0 and opts[world.REPAIR_GATE]['price']['amount'] == 0
        assert opts[world.REPAIR_LOCATION]['buttonKey']['baseKey'] == 'btn_killscreen_repair_voucher'
        assert opts[world.REPAIR_LOCATION]['descriptionKey']['baseKey'] == 'desc_killscreen_repair_voucher_p'
        u0 = pr.d['pilot']['uridium']
        req('KillScreenRepairRequest', selection={'repairTypeValue': world.REPAIR_LOCATION})
        assert not s.world.hero_dead and qp.d['voucher'] == 1 and pr.d['pilot']['uridium'] == u0
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        i = len(sock.msgs)
        req('HangarShipDetailRequest', shipId=int(pr.d['active_ship']))
        d = sock.first(i, 'HangarShipDetailCommand')
        assert d is None or d['repairVouchers'] == 1

        # ------------------------------------------------ 5-2: Palladium -> gate energy; the keyed portal of 5-4
        w = goto(92, (18000, 6000))
        tr = next(a for a in w.assets if a[3] == 'ttip_ore_trade')
        with w.lock:
            w.hero = world.Mover(tr[1] + 200, tr[2])
        pr.add_ores({8: 31})
        i = len(sock.msgs)
        req('TradeRequest')
        ti = sock.first(i, 'OreTradeInfoCommand')
        assert ti['type'] == world.TRADE_PIRATE and ti['palladiumExchangeRate'] == 15
        e0 = qp.d['energy']
        req('TradeSellOreRequest', toSell={'oreType': {'typeValue': 8}, 'count': 31})
        assert qp.d['energy'] == e0 + 2 and pr.ore_count(8) == 1
        # the client's real path: the EXCHANGE button sends "XCP|<count>" in the old protocol (live trial)
        pr.add_ores({8: 15})
        req('LegacyModule', message='XCP|16')
        assert qp.d['energy'] == e0 + 3 and pr.ore_count(8) == 1
        gate54 = next(g for g in w.gates if g['target'] == 94)
        pr.add_resource('resource_collectable_darksilver-coin', -pr.resource('resource_collectable_darksilver-coin'))
        i = len(sock.msgs)
        jump_through(gate54)
        assert '0|A|STM|msg_hidden_pirate_map_no_silverkey' in sock.legacy(i) and not sock.first(i, 'JumpInitiatedCommand')
        pr.add_resource('resource_collectable_darksilver-coin', 30)
        i = len(sock.msgs)
        jump_through(gate54)                                                     # the coin alone is not enough (the key is at the Assembly)
        assert '0|A|STM|msg_hidden_pirate_map_no_silverkey' in sock.legacy(i) and not sock.first(i, 'JumpInitiatedCommand')
        pr.add_resource('resource_booty-key-silver', 1)
        jump_through(gate54)
        w = ready_after_jump()
        assert w.map_id == '94' and pr.resource('resource_booty-key-silver') == 0
        assert pr.resource('resource_collectable_darksilver-coin') == 30
        assert len(w.npcs) == 83 and {n.model for n in w.npcs.values()} == {'330', '331', '332', '333', '334'}
        back = next(g for g in w.gates if g['target'] == 92)
        jump_through(back)
        w = ready_after_jump()
        pr.add_resource('resource_booty-key-silver', 1)
        jump_through(next(g for g in w.gates if g['target'] == 94))
        w = ready_after_jump()
        assert w.map_id == '94' and pr.resource('resource_booty-key-silver') == 0
        assert pr.resource('resource_collectable_darksilver-coin') == 30         # the coin is not spent

        # ------------------------------------------------ gate rewards: the Kuiper design, Kronos's Goliath Saturn
        w = goto(5, (st['posX'], st['posY']))
        for key in ('streuner', 'kronos'):
            chance = GT.GATES[key]['reward']['chance']
            olds = [x['probability'] for x in chance]
            for x in chance:
                x['probability'] = 1.0
            real_sel, GT.bonus_selection = GT.bonus_selection, lambda now=None: {}     # timed gate bonus (Cyborg/Hammerclaw/Mimesis chance depending on the period) must not disturb the count
            try:
                ships0 = {x['lootId'] for x in pr.d['ships'].values()}
                with w.lock:
                    GT.Run(qp, w, key).complete()
                ships1 = {x['lootId'] for x in pr.d['ships'].values()}
                if key == 'streuner':
                    opts = chance[0]['options']
                    assert len(ships1 - ships0) == 1 and ships1 - ships0 <= set(opts), ships1 - ships0
                    for x in opts:                                                # when all are present: 10,000 uridium
                        if x not in ships1:
                            pr.add_ship(x)
                    u1 = pr.d['pilot']['uridium']
                    with w.lock:
                        GT.Run(qp, w, key).complete()
                    assert pr.d['pilot']['uridium'] == u1 + GT.GATES[key]['reward']['uridium'] + 10000
                else:
                    assert 'ship_g-saturn' in ships1 - ships0
            finally:
                for x, o in zip(chance, olds):
                    x['probability'] = o
                GT.bonus_selection = real_sel
            with w.lock:
                qp.d['gates'][key] = GT.fresh(GT.GATES[key])
        assert world.ITEMS['ships']['ship_g-saturn']['bonus'] == {'hp': 0.2} and world.ITEMS['ships']['ship_g-saturn']['base'] == 'ship_goliath'

        # ------------------------------------------------ Hades: respawn at the gate (within 30 s)
        with w.lock:
            qp.gate('hades').update(parts=list(range(1, GT.GATES['hades']['part'] + 1)), ready=True, wave=0, hp=5)
        w = goto(203, (5250, 3275))
        run = w.gate
        assert run.key == 'hades'
        with w.lock:
            guard = w.spawn_npc_at('84', 1000, 1000)
            guard.gate = True
            run.npcs.add(guard.id)
            run.phase = 'fight'
            pr.set_hull(hp=0)
            w.hero_death([], None)
            opts = {o['repairType']['repairTypeValue']: o for o in w.repair_options()}
        assert set(opts) == {world.REPAIR_BASE, world.REPAIR_RAID_GATE} and run.phase == 'dead' and qp.gate('hades')['hp'] == 4
        assert opts[world.REPAIR_RAID_GATE]['toolTipKey']['baseKey'] == 'ttip_killscreen_repair_hadesgate'
        req('KillScreenRepairRequest', selection={'repairTypeValue': world.REPAIR_RAID_GATE})
        assert not w.hero_dead and run.phase == 'fight' and s.world is w and w.map_id == '203'
        with w.lock:
            pr.set_hull(hp=0)
            w.hero_death([], None)
            w.death_time -= 31
            assert set(w.repair_offers()) == {world.REPAIR_BASE}                # the time passed: only X-1
            w.hero_dead = False
            pr.set_hull(hp=pr.d['ship']['hitMax'])

        # ------------------------------------------------ LoW: the portal on X-3, waves, relays, Century Falcon, return to X-3
        w = goto(7, (10000, 3000))
        lg = next(g for g in w.gates if g['target'] == 200)
        i0 = len(sock.msgs)
        jump_through(lg)
        w = ready_after_jump()
        w.invulnerable = True
        assert w.map_id == '200' and w.low and pr.d['low']['stage'] == 'wave'
        L = w.low
        assert any(a['assetId'] == LOW.RELAY_BASE + 1 and a['type']['typeValue'] == LOW.RELAY_STATION
                   for a in sock.all(i0, 'AssetCreateCommand')), 'the first relay must go to the client on entry (live: it did not)'
        sizes = []
        assert w.hero_pos() == H.LOW_START == (1000, 11800)                      # entry: bottom left corner
        assert L.relay and (L.relay['x'], L.relay['y']) == tuple(LOW.L['role']['places'][0])    # the first relay is visible since entry
        with w.lock:
            L.t = 0
        for st in LOW.L['route']:
            if st[0] == 'role':                              # route: relays between the waves (four relays, fixed places)
                no = st[1] + 1
                assert wait_for(lambda: L.relay and L.relay['defender'] and pr.d['low']['role'] == no - 1), no
                with w.lock:
                    assert (L.relay['x'], L.relay['y']) == tuple(LOW.L['role']['places'][no - 1])
                    for x in list(L.alive()):
                        w.hit_npc(x, 10 ** 10, 1)
                    w.hero = world.Mover(L.relay['x'], L.relay['y'])
                    L.relay['progress'] = LOW.L['role']['sec'] - 0.5
                    L.relay['last'] = time.time()
                assert wait_for(lambda: pr.d['low']['role'] == no), no
                with w.lock:
                    pir = list(L.alive())                    # forum 126411: pirates around the 2nd-4th relays
                    assert len(pir) == (LOW.L['role']['pirates'][1] if no >= 2 else 0), (no, len(pir))
                    for x in pir:
                        w.hit_npc(x, 10 ** 10, 1)
                    L.t = 0
                continue
            if st[0] == 'boss':
                break
            n = st[1]
            tip, cnt = LOW.L['waves'][n]
            assert wait_for(lambda: len(L.alive()) == cnt and pr.d['low']['wave'] == n + 1), (n, len(L.alive()))
            with w.lock:
                assert {w.npcs[x].tip for x in L.alive()} == {tip}
                sizes.append(len(L.alive()))
                for x in list(L.alive()):
                    w.hit_npc(x, 10 ** 10, 1)
                L.t = 0
            if n == 2:                                       # death: when returning from X-3 within the return time, from where it left off
                with w.lock:
                    pr.set_hull(hp=0)
                    w.hero_death([], None)
                    assert set(w.repair_offers()) == {world.REPAIR_BASE}
                req('KillScreenRepairRequest', selection={'repairTypeValue': world.REPAIR_BASE})
                assert wait_for(lambda: s.map_pending)
                s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
                assert s.world.map_id == '5' and pr.d['low']['death']
                w = goto(7, (10000, 3000))
                jump_through(next(g for g in w.gates if g['target'] == 200))
                w = ready_after_jump()
                w.invulnerable = True
                L = w.low
                assert pr.d['low']['wave'] == 3 and pr.d['low']['death'] is None, (pr.d['low'], w.map_id)
                with w.lock:
                    L.t = 0
        assert sizes == [c for t, c in LOW.L['waves']] and pr.d['low']['role'] == 4
        assert wait_for(lambda: pr.d['low']['stage'] == 'boss')
        with w.lock:
            L.t = 0
        assert wait_for(lambda: L.boss and L.boss in w.npcs)
        fal = w.npcs[L.boss]
        assert fal.model == '90' and fal.d['npc_id'] == 120 and len(L.alive()) == 1 + LOW.L['escort'][1]
        with w.lock:
            for x in list(L.alive()):
                w.hit_npc(x, 10 ** 10, 1)
        assert wait_for(lambda: pr.d['low']['stage'] == 'finished')
        ex = next(g for g in w.gates if g['gateId'] == LOW.EXIT_ID)
        assert ex['target'] == 5 and ex['arrival'] == 'station'          # forum 126411: the company's X-1
        # when the return time has passed, from the start
        pr.d['low'] = dict(LOW.fresh(), wave=5, death=time.time() - 400)
        L2 = LOW.Low(w)
        assert pr.d['low']['wave'] == 0
    finally:
        if s.world:
            s.world.stop()
    return len(sock.msgs)


def main():
    world.HIT_WINDOW = 0                     # each alien hit goes alone here (merging the hero's frequent damage: test_reports_20261104)
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=22, x=10000, y=6000)
    data_checks()
    abilities(pr)
    maps(pr)
    n = session(pr)
    print('OK: data (new aliens, 5-4, graveyard, strays, extra rewards), abilities (Cubikon, spores, Battleray, Invoke XVI, '
          'Mindfire Behemoth, rockets, slowing orb, singularity, three Emperors, Insta-Shield), maps (graveyard, wormhole, '
          'jump CPU, schedule, Palladium), session (quest giver proximity, collecting events, 5-2 Palladium exchange, 5-4 '
          'key, repair voucher, Kuiper/Kronos designs, respawn on Hades, LoW) (%d + %d messages)' % (len(SENT), n))


if __name__ == '__main__':
    main()
