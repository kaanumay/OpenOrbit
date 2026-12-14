"""User reports 2026-10-24, second part (no client):
- R&D visuals: Bounty Hunter II 3/3 thick laser; Rocket Fusion 5/5 purple trail; Heat-Seeking Missiles homing on every rocket from the
  first point (including misses); Engineering 5/5 blue repair robot; Shield Engineering / Shield Mechanics 5/5 shield look;
  Explosives 5/5 and Detonation II 3/3 mine visual; the miss granted by Evasive Maneuvers is blue;
- aliens: Lordakium Spore looks like Lordakia and attacks at once; the ones that do not attack unless hit; the type's shield absorption;
  Cubikon summons 20 Protegits, when it dies the Protegits scatter and vanish; Barracuda glows red at 20% health, waits, approaches and
  explodes (the one in Kappa does not explode); Boss StreuneR reverses the controls for 5 s when its shield runs out; Uber StreuneR
  fires PLT-2021;
- maps: the 2-8 base at the top centre, 1-8 and 3-8 at the middle of an edge, the 5-2 market in the centre; the Trinity Trials, Echoes
  and event gate portals in the map's middle column.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_reports_20261024_b.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
TMP = tempfile.mkdtemp(prefix='oo_reports_rnd_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import event_gate as EKP   # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GT             # noqa: E402
import alien as ALN           # noqa: E402
import skill_tree as SKL          # noqa: E402
from player_profile import Profile     # noqa: E402

SENT = []


def send(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
        SENT.append((n, back))


def since(i, name):
    return [f for n, f in SENT[i:] if n == name]


def texts(i):
    return [f['message'] for f in since(i, 'LegacyModule')]


def run_timers(w):
    due, w.timers = w.timers, []
    for _, fn in due:
        fn()


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)

    def sendall(self, data):
        for p in self.fr.feed(data):
            P.decode_message(p)

    def shutdown(self, how):
        pass


def skills(pr, **lv):
    SKL.state(pr)['level'] = {k.replace('_', ''): v for k, v in lv.items()}


def visuals(pr):
    w = world.World(pr, send, lambda s: None, 22, None)          # 2-6 (a mine is not laid in X-1)
    w.hero = world.Mover(10000, 6000)
    n = w.spawn_npc_at('84', 10300, 6000)
    skills(pr, _22b=2)
    assert not w.skilled_laser()
    skills(pr, _22b=3)
    assert w.skilled_laser()                                       # Bounty Hunter II 3/3: thick laser
    skills(pr)
    r = 'ammunition_rocket_plt-2026'
    h0 = w.rocket_hit(r)
    assert w.rocket_msg(n.id, True, 3)[1]['message'].endswith('|H|3|0|0')
    assert w.rocket_msg(n.id, False, 3)[1]['message'].endswith('|M|3|0|0')
    skills(pr, _6=5)
    assert w.rocket_msg(n.id, True, 3)[1]['message'].endswith('|H|3|1|0')         # purple trail (live: 1); no Heat-Seeking: homing 0
    # Heat-Seeking Missiles: the visual starts at the first point, every rocket homes, including a miss (fandom; in the real recording all the rockets of the homing player, including
    # his 6 misses, home; user report 2026-10-26); the hit chance rises with the level
    last = h0
    for lv in (1, 4, 5):
        skills(pr, _20=lv)
        assert w.rocket_hit(r) > last
        last = w.rocket_hit(r)
        assert w.rocket_msg(n.id, True, 3)[1]['message'].endswith('|H|3|0|1'), lv
        assert w.rocket_msg(n.id, False, 3)[1]['message'].endswith('|M|3|0|1'), lv
    skills(pr, _6=5, _20=1)
    assert w.rocket_msg(n.id, True, 3)[1]['message'].endswith('|H|3|1|1')         # the trail and homing are independent of each other
    # after the shield update the shield's look repeats (reference recording; the Shield Engineering shield used to slide off the ship)
    skills(pr, _17=5)
    w.deliver([('AttributeShieldUpdateCommand', {'shieldNow': 1, 'shieldMax': 2})])
    assert [m[0] for m in SENT[-2:]] == ['AttributeShieldUpdateCommand', 'AttributeSkillShieldUpdateCommand'] and \
        SENT[-1][1]['shieldSkillId'] == 1
    skills(pr, _20=0)
    assert w.rocket_hit(r) == h0 and w.rocket_msg(n.id, False, 3)[1]['message'].endswith('|M|3|0|0')

    skills(pr)
    assert not pr.beacon()['repairBotSkilled'] and SKL.shield_cmd(pr)[1]['shieldSkillId'] == 0
    skills(pr, _13=5, _17=5)
    assert pr.beacon()['repairBotSkilled'] and SKL.shield_cmd(pr)[1]['shieldSkillId'] == 1
    skills(pr, _17=5, _8=5)
    assert SKL.shield_cmd(pr)[1]['shieldSkillId'] == 2
    send([SKL.shield_cmd(pr)])
    # Shield Mechanics 5/5: an incoming laser shows a white shield on the hit face of the shield (isDiminishedBySkillShield); the protection is the same
    old = world.COMBAT['npc_hit_chance']
    world.COMBAT['npc_hit_chance'] = 0                                   # miss: only the look of the shot
    try:
        for lv, sh, want in (({'_17': 5, '_8': 5}, 1000, True), ({'_17': 5, '_8': 5}, 0, False), ({'_17': 5, '_8': 4}, 1000, False)):
            skills(pr, **lv)
            pr.d['ship']['shield'] = sh                         # the ship in the recording has no shield (shieldMax 0)
            i = len(SENT)
            w.npc_shoot(n, time.time())
            assert since(i, 'AttackLaserRunCommand')[0]['isDiminishedBySkillShield'] is want, (lv, sh)
    finally:
        world.COMBAT['npc_hit_chance'] = old

    mine = 'ammunition_mine_acm-01'
    for k, (lv, want) in enumerate((({}, (False, False)), ({'_1': 5, '_5b': 3}, (True, True)))):
        skills(pr, **lv)
        pr.add_ammo(mine, 1)
        w.items.mines.clear()
        i = len(SENT)
        w.items.place_mine(mine, time.time() + 3600 * (k + 1))             # the mine cooldown has passed
        am = since(i, 'AddMineCommand')
        assert am and (am[0]['maxSkill1'], am[0]['maxSkill5b']) == want, am

    # Evasive Maneuvers: if a shot that would hit without the skill misses it is blue
    skills(pr, _16a=2, _16b=3)
    w.invuln_until = 0
    g = pr.d['ship']
    g.update(hitMax=10 ** 8)
    pr.set_hull(hp=10 ** 8, shield=0)
    m = pr.mods()
    aim = world.SET.chance('npc_hit_chance', n.d.get('hit', world.COMBAT['npc_hit_chance']))
    k, ks = m.get('evasion', 0), SKL.mods(pr)['evasion']
    rnd = world.random.random
    try:
        for roll, want in ((aim * (1 - k) + aim * ks / 2, world.EVADE_COLOR), (min(0.999, aim + 0.01), world.HERO_MISS_COLOR)):   # a miss on its own ship is pink (2026-11-04)
            world.random.random = lambda: roll
            i = len(SENT)
            w.npc_shoot(n, time.time())
            miss = since(i, 'AttackMissedCommand')
            assert miss and miss[0]['skillColorId'] == want, (roll, miss)
    finally:
        world.random.random = rnd
    skills(pr)
    print('R&D visuals: ok')


def aliens(pr):
    T = world.CFG['types']
    for key in ('77', '28', '41', '79', '35', '45', '254', '255', '258', '256', '214'):
        assert T[key]['aggressive'] is False, key
    assert T['152']['aggressive'] and T['80']['speed'] == 30
    assert [g['count'] for g in world.CFG['maps']['22']['npc'] if g['tip'] == '80'] == [4]

    w = world.World(pr, send, lambda s: None, 22, None)
    w.hero = world.Mover(10000, 6000)
    w.invuln_until = 0
    g = pr.d['ship']
    g.update(hitMax=10 ** 8)
    pr.set_hull(hp=10 ** 8, shield=0)
    npc = lambda key, dx=300, dy=0: w.spawn_npc_at(key, 10000 + dx, 6000 + dy)
    kill = lambda n: w.hit_npc(n.id, 10 ** 10, 1)

    # Lordakium Spore: Lordakia look, attacks at once
    before = set(w.npcs)
    kill(npc('77'))
    spores = [n for i, n in w.npcs.items() if i not in before and n.tip == 'npc173']
    assert len(spores) == 3 and all(s.model == '71' and s.next_think <= time.time() for s in spores)

    # shield absorption: Aider Streuner 90% (default 70%)
    a = npc('153')
    sh = a.shield
    w.hit_npc(a.id, 1000, 1)
    assert sh - a.shield == 900, sh - a.shield
    s0 = npc('84')
    sh = s0.shield
    w.hit_npc(s0.id, 100, 1)
    assert sh - s0.shield == 70

    # Cubikon: 5.4 s after the first hit 20 Protegits (official server recording 2026-10-27); when it dies it wanders instead of chasing, vanishes after 10-20 s (user report
    # 2026-10-25; the first wait is in test_alien)
    c = npc('80')
    c.ab['summon_hit'] = time.time()                                 # the first wait has passed
    w.hit_npc(c.id, 1000, 1)
    run_timers(w)                                                     # the swarm comes out one after another (interval_sec)
    kids = [w.npcs[k] for k in c.children]
    assert len(kids) == 20
    kill(c)
    now = time.time()
    assert all(getattr(k, 'passive', False) and not k.engaged and now + 9 <= k.ab['lifetime'] <= now + 21 for k in kids)
    w.alien.tick(now + 21)
    assert not any(k.id in w.npcs for k in kids)

    # Barracuda: glows red at 20% health and freezes; after the wait it approaches, explodes if in range (no reward, respawns)
    b = npc('112', 2000, 0)
    b.hp = int(b.d['hp'] * 0.25)
    i = len(SENT)
    w.hit_npc(b.id, 1, 1)
    w.alien.tick(time.time())
    assert not since(i, 'VisualModifierCommand')                     # 25%: not yet
    b.hp = int(b.d['hp'] * 0.15)
    w.alien.tick(time.time())
    vm = [f for f in since(i, 'VisualModifierCommand') if f['userId'] == b.id]
    assert vm and vm[-1]['modifier'] == ALN.RED_GLOW and vm[-1]['activated'] and b.effect.frozen(time.time())
    w.alien.tick(time.time() + 1.5)                                  # while waiting it glows again every second (a momentary effect)
    assert [f['activated'] for f in since(i, 'VisualModifierCommand') if f['userId'] == b.id] == [True, True]
    t = time.time() + 6
    w.alien.tick(t)                                                  # far: approaches
    assert b.id in w.npcs and b.engaged and [f['activated'] for f in since(i, 'VisualModifierCommand') if f['userId'] == b.id][-1] is False
    w.alien.tick(t + 6)                                              # could not reach: glows again
    assert [f['activated'] for f in since(i, 'VisualModifierCommand') if f['userId'] == b.id][-1] is True
    from world import Mover
    b.mover = Mover(10300, 6000)
    hp0, pend, left = b.hp, len(w.pending), int(pr.d['ship']['hitPoints'])
    i = len(SENT)
    w.alien.tick(t + 12)
    hits = [f for f in since(i, 'AttackHitCommand') if f['attackerId'] == b.id]
    assert b.id not in w.npcs and hits and hits[0]['damage'] == hp0 and len(w.pending) == pend + 1, (hits, hp0)
    assert since(i, 'ShipDestroyedCommand') or b.id not in w.visible
    kappa = next(a for wv in GT.GATES['kappa']['waves'] for a in wv['alien_spawns'] if a['npc_id'] == 59)
    assert 'kamikaze_threshold' not in ALN.of(kappa) and 'kamikaze_threshold' in ALN.of(T['255'])

    # Boss StreuneR: when its shield runs out 5 s reversed controls (once)
    bs = npc('34')
    i = len(SENT)
    w.hit_npc(bs.id, int(bs.d['shield'] / 0.7) + 10, 1)                 # the shield runs out, the hull stays (70% absorption)
    assert bs.shield == 0 and bs.hp > 0
    rev = [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS]
    assert rev and rev[0]['userId'] == w.hid and rev[0]['activated']
    w.hit_npc(bs.id, 1000, 1)
    run_timers(w)
    rev = [f['activated'] for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS]
    assert rev == [True, False], rev
    # a battle station's or the P.E.T.'s hit does not reverse the pilot's controls (Boss Saimon, player report 2026-11-02); the pilot's own does
    for attacker, engage in ((150000999, False), (w.hid + 7, True)):
        bs = npc('34')
        i = len(SENT)
        w.hit_npc(bs.id, int(bs.d['shield'] / 0.7) + 10, 1, attacker=attacker, engage=engage)
        assert bs.shield == 0 and 'reverse' not in bs.ab
        assert not [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS]
    w.hit_npc(bs.id, 1000, 1)
    assert 'reverse' in bs.ab
    run_timers(w)

    # Uber StreuneR: PLT-2021 (old rocket id 3)
    old = world.COMBAT['rocket_hit_chance']
    world.COMBAT['rocket_hit_chance'] = 1.0
    try:
        us = npc('44')
        us.engaged = True
        i = len(SENT)
        w.alien.rocket(us, time.time())
        assert '0|v|%d|%d|H|3|0|0' % (us.id, w.hid) in texts(i)
    finally:
        world.COMBAT['rocket_hit_chance'] = old
    print('aliens: ok')


def maps(pr):
    st = lambda m: next(x for x in game.TEMPLATE.map_world(m)['ready'] if x['_m'] == 'SpaceStationCommand')
    assert (st(24)['posX'], st(24)['posY']) == (10500, 2000)              # 2-8 top centre (official server recording 2026-10-25)
    hangar = next(x for x in game.TEMPLATE.map_world(24)['entry'] if x['_m'] == 'AssetCreateCommand' and x['type']['typeValue'] == 49)
    assert math.hypot(hangar['posX'] - 11263, hangar['posY'] - 2763) < 3      # the outpost hangar in the recording
    assert (st(20)['posX'], st(20)['posY']) == (2000, 6750) and (st(28)['posX'], st(28)['posY']) == (19000, 6750)   # recording 2026-10-27
    giver = lambda m: next(x for x in game.TEMPLATE.map_world(m)['entry'] if x['_m'] == 'AssetCreateCommand' and x['type']['typeValue'] == 34)
    # the base layout is rotated by map (official server recording 2026-10-27): the quest giver is south in 1-1, north in 3-1, south-east in 1-8
    for m, xy in ((1, (2000, 3080)), (9, (19000, 10420)), (20, (2763, 7513)), (28, (18236, 5986)), (17, (17500, 6000))):
        assert math.hypot(giver(m)['posX'] - xy[0], giver(m)['posY'] - xy[1]) < 3, (m, giver(m))
    assert (st(92)['posX'], st(92)['posY'], st(92)['type']) == (10500, 6750, 6)  # 5-2 market (map_layout.json)

    pr.d['position'].update(mapId=5, x=18500, y=2000)
    game.PROFILE = pr
    s = game.Session(FakeSock(), ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    try:
        station = game.TEMPLATE.station(5)
        tr = s.pve.trinity.portals(5, station)
        assert [(g['x'], g['y']) for g in tr] == [(10700, 3000)]                 # recording: Trinity Trials in 2-1
        assert [(g['x'], g['y']) for g in s.pve.voyagers.portals(5, station)] == [(9300, 3000)]
        if H.company(24) == pr.d['pilot'].get('factionId'):
            assert s.pve.trinity.portals(24, game.TEMPLATE.station(24))[0]['y'] == 13100 - 3000   # the base is top centre: bottom centre
        assert [(g['x'], g['y']) for g in s.pve.echoes.portals(5)] == [(11210, 6310)]
        pr.d['pilot']['level'] = 22
        extra = EKP.EventGates(pr, lambda m: None)
        ps = extra.entry_portals(5, station)
        assert ps and all(1500 < math.hypot(p['x'] - 10500, p['y'] - 6550) < 2600 and p['y'] < 7000 for p in ps), ps
    finally:
        if s.world:
            s.world.stop()
    print('maps: ok')


def main():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=22, x=10000, y=6000)
    visuals(pr)
    aliens(pr)
    maps(pr)
    print('OK: R&D visuals (thick laser, rocket trail and homing, blue robot, shield look, mine, blue miss), aliens (spore, '
          'aggression, shield absorption, Cubikon, Barracuda kamikaze, reversed controls, Uber StreuneR rocket), maps (2-8, 1-8, 3-8, '
          '5-2, Trinity/Voyagers/Echoes and event gate portals) (%d messages)' % len(SENT))


if __name__ == '__main__':
    main()
