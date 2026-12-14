"""Wiki audit ALIEN flow test (belgeler/wiki/tam/_uygulama/ALIEN_bulgular.json; no client):
- alien abilities: Kuiper (the Streuner Specialist healing wave, Turret reverse fire, the Rocketeer's Seeker Rocket: player speed + 20,
  6,000 area damage on contact, falling off with distance), Mimesis (Medic heals, Obscured EMP each time its shield ends, Mirror clone, Marker
  sticky bomb interval), Aider Streuner (heals, follows the Recruit), Hitac Underboss (slow, EMP), Spookfish (critical EMP),
  Strokelight Barrage (periodic Abide + Steadfast), Hooligan (player speed at critical health);
- low health: flee, park, regeneration, return; exempt ones; the Kristallon/Kristallin range increase;
- data: the Stinger reward and respawn, Darksilver pirate values, Find VII, lucky extra rewards, A-BL, Binary Bot types, Chaos packages;
- map: spawning at X-8, the 4-X PvP portal lock, hiding in the Palladium fog, arrival at 5-4, free repair at Cubikon Graveyard,
  the level reduction of the X-1 bonus box.
The real profile is not used.

Usage: python -I test_wiki_alien.py
"""
import math, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_wiki_alien_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import map_links as H            # noqa: E402
import map_layout as ML    # noqa: E402
import galaxy_gates as GT             # noqa: E402
import alien as ALN           # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
T = world.CFG['types']
M = world.CFG['maps']
MAPID = {H.name(m): m for m in list(range(1, 30)) + [42, 91, 92, 93, 94]}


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


def gate_type(key, npc_id):
    g = GT.GATES[key]
    return next(GT.npc_type(key, n, i) for n, w in enumerate(g['waves']) for i, a in enumerate(w['alien_spawns'])
                if a['npc_id'] == npc_id)


def new_world(pr, map_id, level=25, faction=1, pos=(10000, 6000)):
    pr.d['pilot'].update(level=level, factionId=faction)
    pr.d['position'].update(mapId=map_id, x=pos[0], y=pos[1])
    w = world.World(pr, send, lambda s: None, map_id, None)
    w.hero = world.Mover(*pos)
    g = pr.d['ship']
    g.update(hitMax=10 ** 8)
    pr.set_hull(hp=10 ** 8, shield=0)
    return w


def hull(pr):
    return pr.d['ship']['hitPoints']


def tick(w, n=None):
    """The ability step (alien.tick) and, if asked, the thinking of a single alien."""
    now = time.time()
    w.alien.tick(now)
    if n is not None:
        w.think(n, now)


# ---------------------------------------------------------------------------------------------------------------- data
def data_checks():
    # UZAYLILAR-20: The Stinger's normal reward + the reward for the top 8 damage dealers (in single player both together)
    assert T['330']['reward'] == {'ep': 6000000, 'honor': 16000, 'credits': 20000000, 'uridium': 7000}, T['330']['reward']
    # HARITALAR-5: the Stinger respawns in 2 hours (fandom Stinger)
    assert world.COMBAT['respawn_special']['330'] == [7200, 7200]

    class N:           # respawn_range looks only at the type key and the name
        tip, d = '330', T['330']
    assert world.World.respawn_range(N) == [7200 * world.SET.multiplier('npc_respawn')] * 2
    # UZAYLILAR-40: Darksilver pirates shield absorb 90%, hit 70% (Pike 80%), range 375 (Pike 400); the Stinger's range is the default
    for k in ('330', '331', '332', '333', '334'):
        assert T[k]['shield_absorb'] == 0.9, k
    assert [T[k]['hit'] for k in ('330', '331', '332', '333', '334')] == [0.7, 0.85, 0.7, 0.7, 0.7]     # Pike 85% (official forum, UZAYLI-1)
    assert [T[k].get('range') for k in ('330', '331', '332', '333', '334')] == [800, 400, 375, 375, 375]    # Stinger 800 (forum, UZAYLI-1)
    # UZAYLILAR-28: Find VII hp 1,000,000 / average damage 16,000 (fandom What's new; darkorbitwiki "?")
    assert (T['220']['hp'], T['220']['damage'], T['220']['shield']) == (1000000, 16000, 0) and 'fandom' in T['220']['_source']
    assert (T['216']['hp'], T['216']['damage']) == (2000000, 20000)                      # Capital I was not touched
    # UZAYLILAR-26: "CHANCE:" extra rewards are probabilistic; the guaranteed ones (Uber Annihilator's 4 Palladium, Pike's 5 coins) as they are
    ch = lambda a: {'count': a, 'probability': 0.25}
    sub = lambda d, ks: {k: d[k] for k in ks}
    assert sub(T['254']['extra_reward'], ['resource_ore_palladium', 'resource_collectable_bifenon', 'resource_collectable_kyhalon',
                                     'resource_collectable_tetrathrin', 'resource_collectable_darksilver-coin']) == {
        'resource_ore_palladium': 4, 'resource_collectable_bifenon': ch(1), 'resource_collectable_kyhalon': ch(1),
        'resource_collectable_tetrathrin': ch(1), 'resource_collectable_darksilver-coin': ch(1)}, T['254']['extra_reward']
    assert T['257']['extra_reward']['resource_ore_palladium'] == ch(2) and T['258']['extra_reward']['resource_ore_palladium'] == ch(3)
    assert sub(T['331']['extra_reward'], ['resource_collectable_darksilver-coin', 'resource_booty-key-silver']) == {
        'resource_collectable_darksilver-coin': 5, 'resource_booty-key-silver': ch(1)}
    assert T['332']['extra_reward']['resource_collectable_darksilver-coin'] == ch(3) and T['334']['extra_reward']['resource_collectable_darksilver-coin'] == ch(1)
    assert T['111']['extra_reward']['resource_collectable_bifenon'] == {'count': 1, 'probability': 0.2} and T['114']['extra_reward']['resource_collectable_bifenon'] == ch(1)       # Interceptor 20% (forum, SILAH-9)
    assert T['330']['extra_reward']['resource_collectable_darksilver-coin'] == 75                  # top-8 reward: guaranteed
    cnt = [world.extra_count(ch(1)) for _ in range(400)]
    assert 40 < sum(cnt) < 160 and set(cnt) == {0, 1}
    # UZAYLILAR-21 / SILAHLAR-16: Strokelight Barrage drops 86-96 A-BL (as ammunition: extra_loot goes to grant)
    assert T['320']['extra_reward']['ammunition_laser_a-bl'] == [86, 96]
    # UZAYLILAR-8: the Seeker Rocket type (npcId 159), no reward; its abilities 159
    sr = T['seeker_rocket']
    assert (sr['npc_id'], sr['model'], sr['damage'], sr['reward']['ep']) == (159, '159', 0, 0)
    ab = ALN.of(sr)
    assert ab['explode_on_contact'] == {'damage': 6000, 'radius': 500, 'at_edge': 0.5} and ab['player_speed'] == {'extra': 20}
    # UZAYLILAR-35 / HARITALAR-8: Binary Bot scaled to X-2..X-8 and 4-5 (darkorbitwiki Binary Bot = Santa Bot table)
    for k, (hp, ep, honor, credits, ur) in {'x2': (100000, 25600, 78, 204800, 64), 'x4': (300000, 51200, 156, 409600, 128),
                                         '4_5': (400000, 76800, 234, 614400, 192), 'x8': (800000, 256000, 780, 2048000, 640)}.items():
        b = T['event_binary_' + k]
        assert (b['hp'], b['reward']) == (hp, dict(ep=ep, honor=honor, credits=credits, uridium=ur)) and (b['model'], b['npc_id']) == ('104', 57), k
    assert [T['event_binary_x%d' % i]['hp'] for i in range(2, 9)] == sorted(T['event_binary_x%d' % i]['hp'] for i in range(2, 9))
    assert T['event_binary_x8']['damage'] == 9000 and T['event_binary_x8']['shield'] == 1200000
    # UZAYLILAR-9: clones are weak and rewardless, they do not carry Mirror's ability
    clone = T['event_mirror_clone']
    assert clone['reward'] == dict(ep=0, honor=0, credits=0, uridium=0) and 'npc_id' not in clone and not ALN.of(clone)
    assert clone['hp'] == 300000 and clone['shield'] == 200000 and clone['damage'] == 2500
    # EKIPMAN-6: Chaos Alien CPU packages (wiki protegit-pandemonium ranges); the undecided modules are separate low-probability rows (test_wiki_devir.py)
    package = lambda tip: {k: v for k, v in T[tip]['extra_reward'].items() if not k.startswith('equipment_shipupgrade_')}
    com, rare, leg = package('event_saimon_aberration'), package('event_boss_saimon_aberration'), package('event_awakened_lordakium')
    assert com['resource_collectable_chaos-fragment'] == [6, 40] and com['ammunition_laser_mcb-50'] == [82, 286]
    assert rare['ammunition_laser_ucb-100'] == [2034, 9247] and rare['resource_extra-energy'] == [10, 35]
    assert leg['ammunition_rocket_bdr-1211'] == [1358, 14634] and leg['tech_npc-nuke'] == [1, 4] and leg['resource_collectable_permit'] == 2
    assert package('event_sheer_chaos_annihilator') == leg and package('event_kristallon_oddity') == com
    assert all(isinstance(v, dict) and v['count'] == 1 for t in T.values() for k, v in t.get('extra_reward', {}).items() if 'shipupgrade' in k)
    cb = T['event_cubikon_chaos']
    assert package('event_cubikon_chaos') == {'resource_collectable_chaos-fragment': [337, 348], 'ammunition_laser_rsb-75': 1400,
                                         'ammunition_rocketlauncher_ubr-100': 7293}
    assert cb['npc_id'] == 13 and cb['hp'] == int(round(T['80']['hp'] * 1.25)) and ALN.of(cb)['summon_on_hit']['type'] == '81'
    assert 'extra_reward' not in T['80'] or 'resource_collectable_chaos-fragment' not in T['80']['extra_reward']      # an ordinary Cubikon does not give a package
    # HARITALAR-6 / -4: rules
    assert M['42']['free_repair'] is True
    print('ok: data (Stinger, pirates, Find VII, lucky extra rewards, A-BL, Seeker Rocket, Binary Bot, clone, Chaos packages)')


# ---------------------------------------------------------------------------------------------------------------- abilities
def abilities(pr):
    w = new_world(pr, 22)                                   # 2-6 (X-6)
    hx, hy = 10000, 6000
    npc = lambda key, dx=300, dy=0: w.spawn_npc_at(key, hx + dx, hy + dy)
    now = time.time()
    spd = lambda: int(pr.d['ship'].get('speed', 300))

    # ---- UZAYLILAR-8: Streuner Specialist heals the hull 6,000 every 3 s, does not heal itself; official forum 127494: only Soldiers
    sp_t, so_t, ro_t, tu_t = gate_type('streuner', 149), gate_type('streuner', 150), gate_type('streuner', 158), gate_type('streuner', 148)
    sp, sp2, rocketeer, soldier = npc(sp_t, 100, 0), npc(sp_t, 200, 0), npc(ro_t, 300, 0), npc(so_t, 250, 0)
    for n in (sp, sp2, rocketeer, soldier):
        n.hp = n.d['hp'] - 10000
    w.alien.tick(now)
    assert sp.hp == sp.d['hp'] - 10000 and sp2.hp == sp2.d['hp'] - 10000, 'Specialist does not heal a Specialist (forum: only Soldier)'
    assert rocketeer.hp == rocketeer.d['hp'] - 10000, 'Rocketeer is not healed'
    assert soldier.hp == soldier.d['hp'], 'both Specialists heal (the hull does not exceed max health)'
    w.remove_npc(sp2)
    soldier.hp = 1
    far = npc(so_t, 3000, 0)
    far.hp = 1
    w.alien.tick(now + 0.5)
    assert soldier.hp == 1 and sp.hp == sp.d['hp'] - 10000, '3 s wait'
    w.alien.tick(now + 3.2)
    assert soldier.hp == 1 + 6000, 'the wait passed: heals 6,000'
    assert sp.hp == sp.d['hp'] - 10000, 'does not heal itself'
    assert far.hp == 1, 'out of range (1,500)'
    # ---- Streuner Turret: a beam that hits reverses the controls for 4 s (8 s cooldown)
    tu = npc(tu_t, 300, 0)
    i = len(SENT)
    w.alien.after_shot(tu, now, False)
    assert not [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS], 'a miss does not reverse'
    w.alien.after_shot(tu, now, True)
    on = [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS and f['activated']]
    assert len(on) == 1 and abs(w.alien.mirror_end - (time.time() + 4)) < 1, 'the beam reverses for 4 s'
    w.alien.after_shot(tu, now + 1, True)
    assert len([f for f in since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS and f['activated']]) == 1, 'cooldown'
    w.alien.after_shot(tu, now + 9, True)
    w.alien.mirror_end = 0
    # ---- Rocketeer: calls a Seeker Rocket while fighting (at most 2)
    for n in list(w.npcs.values()):
        if n is not rocketeer:
            w.remove_npc(n)
    rocketeer.hp = rocketeer.d['hp']
    rocketeer.engaged = True
    rocketeer.mover = world.Mover(hx + 1500, hy)              # so the Seekers appear far from the player (the contact trial is below)
    t0 = time.time()
    w.alien.tick(t0)
    kids = [w.npcs[c] for c in rocketeer.children]
    assert [k.tip for k in kids] == ['seeker_rocket'] and kids[0].summoned and kids[0].engaged
    rocketeer.ab['periodic'] = 0
    w.alien.tick(t0 + 1)
    rocketeer.ab['periodic'] = 0
    w.alien.tick(t0 + 2)
    assert len(rocketeer.children) == 2, 'at most 2 rockets'
    # Seeker Rocket: speed player + 20; on contact 6,000, 3,000 at the radius edge, then it goes away
    s = kids[0]
    w.alien.tick(time.time())
    assert s.ab['speed'] == spd() + 20 and s.speed() == spd() + 20
    s.mover = world.Mover(hx + 400, hy)                        # 400 units: 6000 * (1 - 0.5 * 400 / 500) = 3600
    h0 = hull(pr)
    w.alien.tick(time.time())
    lost = h0 - hull(pr)
    assert 3500 <= lost <= 3700 and s.id not in w.npcs, (lost, s.id in w.npcs)
    s2 = w.npcs[next(iter(rocketeer.children - {s.id}))] if len(rocketeer.children - {s.id}) else None
    if s2 is not None and s2.alive:
        s2.mover = world.Mover(hx + 10, hy)
        h0 = hull(pr)
        w.alien.tick(time.time())
        assert 5800 <= h0 - hull(pr) <= 6000 and s2.id not in w.npcs
    # ---- UZAYLILAR-14: Aider Streuner heals nearby aliens and follows the Recruit Streuner
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    aider, recruit, lord = npc('153', 200, 0), npc('152', 900, 0), npc('71', 300, 0)
    lord.hp = lord.d['hp'] - 1000
    w.alien.tick(time.time())
    assert lord.hp == lord.d['hp'] - 850, 'Aider heals 150 in 3 s'
    assert aider.guard and aider.guard[0] == recruit.id and aider.guard[1]['radius'] == [150, 450]
    aider.hp = aider.d['hp'] - 5
    aider.ab.pop('improvement', None)
    w.alien.tick(time.time() + 3.1)
    assert aider.hp == aider.d['hp'] - 5, 'does not heal itself'
    print('ok: Kuiper (Specialist wave, Turret reverse fire, Rocketeer/Seeker Rocket), Aider Streuner')

    # ---- UZAYLILAR-9: Mimesis
    assert {'mm_medic', 'mm_obscured', 'mm_mirror', 'mm_marker', 'mm_hardy'} <= set(T)
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    medic, hardy = npc('mm_medic', 300, 0), npc('mm_hardy', 600, 0)
    hardy.hp = hardy.d['hp'] - 1000000
    w.alien.tick(time.time())
    assert hardy.hp == hardy.d['hp'] - 1000000 + int(hardy.d['hp'] * 0.05), 'Medic heals 5%'
    # Obscured: EMP each time the shield ends
    obscured = npc('mm_obscured', 300, 0)
    pr.d['cpu_hidden'] = True
    w.target = obscured.id
    obscured.shield = 1000
    i = len(SENT)
    w.hit_npc(obscured.id, 100, 1)
    assert '0|n|EMP|%d' % w.hid not in texts(i), 'no EMP while the shield lasts'
    obscured.shield = 10
    w.hit_npc(obscured.id, 100000, 1)
    assert obscured.shield == 0 and '0|n|EMP|%d' % w.hid in texts(i) and w.target is None and not pr.d['cpu_hidden']
    i = len(SENT)
    w.hit_npc(obscured.id, 100, 1)
    assert '0|n|EMP|%d' % w.hid not in texts(i), 'one EMP at the same shield end'
    obscured.shield = 5000                                          # the shield was renewed and took a hit: it is rebuilt
    w.hit_npc(obscured.id, 100, 1)
    assert obscured.shield > 0 and '0|n|EMP|%d' % w.hid not in texts(i)
    obscured.shield = 10
    w.hit_npc(obscured.id, 100000, 1)
    assert '0|n|EMP|%d' % w.hid in texts(i), 'again when the shield ends again'
    # Mirror: two weak clones when hit
    mm = npc('mm_mirror', 300, 0)
    w.hit_npc(mm.id, 1000, 1)
    cl = [w.npcs[c] for c in mm.children]
    assert len(cl) == 2 and all(c.tip == 'event_mirror_clone' and c.summoned and not c.d['reward']['ep'] for c in cl)
    # Marker: sticky bomb 100-300 thousand, 2 s delay, at intervals
    mk = npc('mm_marker', 300, 0)
    mk.engaged = True
    t = time.time()
    w.alien.tick(t)                                           # the first bomb after the interval
    assert mk.ab['bomb'] > t + 29
    mk.ab['bomb'] = 0
    h0, n0 = hull(pr), len(w.timers)
    w.alien.tick(t)
    assert len(w.timers) == n0 + 1
    when, fn = w.timers.pop()
    fn()
    assert 100000 <= h0 - hull(pr) <= 300000, h0 - hull(pr)
    print('ok: Mimesis (Medic, Obscured, Mirror, Marker)')

    # ---- UZAYLILAR-19: Hitac Underboss slows and hurls an EMP Impulse
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    ub = npc(next(k for k, v in T.items() if v.get('npc_id') == 300), 200, 0)
    w.alien.after_shot(ub, time.time(), True)
    assert pr.mods()['max_speed'] == 120
    w.hero_effects.remove('speed_limit')
    ub.engaged = True
    i = len(SENT)
    w.alien.tick(time.time())
    assert '0|n|EMP|%d' % w.hid in texts(i)
    i = len(SENT)
    w.alien.tick(time.time())
    assert '0|n|EMP|%d' % w.hid not in texts(i), '30 s wait'
    print('ok: Hitac Underboss (slow, EMP)')

    # ---- UZAYLILAR-27: Spookfish EMP-01 at critical health (once)
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    scale_factor = npc('334', 300, 0)
    scale_factor.shield = 0
    scale_factor.hp = int(scale_factor.d['hp'] * 0.25)
    i = len(SENT)
    w.hit_npc(scale_factor.id, 1000, 1)
    assert '0|n|EMP|%d' % w.hid not in texts(i)
    scale_factor.hp = int(scale_factor.d['hp'] * 0.19)
    w.hit_npc(scale_factor.id, 1000, 1)
    assert '0|n|EMP|%d' % w.hid in texts(i)
    i = len(SENT)
    w.hit_npc(scale_factor.id, 1000, 1)
    assert '0|n|EMP|%d' % w.hid not in texts(i)
    print('ok: Spookfish critical EMP')

    # ---- UZAYLILAR-21: Strokelight Barrage while fighting (even if not hit) calls Abide I and Steadfast III
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    sb = npc('320', 400, 0)
    sb.engaged = True
    w.alien.tick(time.time())
    kinds = sorted(w.npcs[c].tip for c in sb.children)
    assert kinds == ['npc268', 'npc268', 'npc269'], kinds
    sb.ab['periodic'] = 0
    w.alien.tick(time.time())
    assert sorted(w.npcs[c].tip for c in sb.children) == ['npc268'] * 4 + ['npc269'] * 2, 'at most 4 Abide + 2 Steadfast'
    sb.ab['periodic'] = 0
    w.alien.tick(time.time())
    assert len(sb.children) == 6, 'no new one while full'
    print('ok: Strokelight Barrage periodic summoning')

    # ---- UZAYLILAR-11: Hooligan sets its speed equal to the player's at critical health
    for n in list(w.npcs.values()):
        w.remove_npc(n)
    ho = npc('96', 400, 0)
    w.alien.tick(time.time())
    assert 'speed' not in ho.ab and ho.speed() == ho.d['speed']
    ho.hp = int(ho.d['hp'] * 0.15)
    w.alien.tick(time.time())
    assert ho.speed() == spd() and not w.alien.flees(ho)
    print('ok: Hooligan (player speed at critical health)')
    w.stop()


def low_health(pr):
    w = new_world(pr, 22)
    hx, hy = 10000, 6000
    k = w.spawn_npc_at('78', hx + 300, hy)                      # Kristallin: in the map population
    assert any(e['tip'] == '78' for e in w.rules['npc'])
    k.hp = int(k.d['hp'] * 0.15)
    k.engaged = True
    i = len(SENT)
    now = time.time()
    w.think(k, now)
    st = k.ab['flee']
    assert st['state'] == 'flee'
    corners = [(x, y) for x in (700, w.map_w // 2, w.map_w - 700) for y in (700, w.map_h // 2, w.map_h - 700)
               if (x, y) != (w.map_w // 2, w.map_h // 2)]
    assert tuple(st['target']) in corners
    assert max(math.hypot(x - hx, y - hy) for x, y in corners) == math.hypot(st['target'][0] - hx, st['target'][1] - hy), 'the farthest from the player'
    mv = [f for f in since(i, 'MoveCommand') if f['userId'] == k.id]
    assert mv and (mv[-1]['x'], mv[-1]['y']) == tuple(int(v) for v in st['target'])
    # if in range while fleeing it fires
    k.next_shot, k.mover = 0.0, world.Mover(hx + 200, hy)
    st['target'] = (hx + 200, hy + 5000)
    w.think(k, time.time())
    assert k.next_shot > now, 'fires while fleeing'
    # parks on arrival: does not retaliate, regenerates unless hit
    k.mover = world.Mover(*st['target'])
    k.next_shot = 0.0
    k.last_hit = time.time() - 10
    hp0, sh0 = k.hp, k.shield
    k.shield = 0
    w.think(k, time.time())
    assert st['state'] == 'park' and not k.engaged and k.next_shot == 0.0
    assert k.hp == hp0 + int(k.d['hp'] * 0.01) and k.shield == int(k.d['shield'] * 0.05), (k.hp - hp0, k.shield)
    t1 = time.time()
    w.think(k, t1)
    hp1 = k.hp
    w.think(k, t1 + 1.1)
    assert k.hp == hp1 + int(k.d['hp'] * 0.01), '1% per second'
    k.last_hit = time.time()                                   # was hit: regeneration stops, no retaliation
    hp2 = k.hp
    w.think(k, t1 + 2.2)
    assert k.hp == hp2 and not k.engaged
    # when fully regenerated normal AI
    k.hp, k.shield = k.d['hp'], k.d['shield']
    w.think(k, t1 + 3.3)
    assert 'flee' not in k.ab
    # exempt: Cubikon (mothership), gate/summoned, Barracuda, 5-X, Hooligan
    cub = w.spawn_npc_at('80', hx + 300, hy)
    cub.hp = int(cub.d['hp'] * 0.1)
    assert not w.alien.flees(cub)
    s = w.spawn_npc_at('78', hx + 300, hy)
    s.summoned = True
    assert not w.alien.flees(s)
    s2 = w.spawn_npc_at('78', hx + 300, hy)
    s2.gate = True
    assert not w.alien.flees(s2)
    assert w.alien.flees(w.spawn_npc_at('78', hx + 300, hy))
    w.rules = dict(w.rules, npc=list(w.rules['npc']) + [{'tip': '112', 'count': 1}, {'tip': '96', 'count': 1}])       # even if they were on the map
    assert not w.alien.flees(w.spawn_npc_at('112', hx + 300, hy)) and not w.alien.flees(w.spawn_npc_at('96', hx + 300, hy)), 'Barracuda explodes, Hooligan speeds up'
    # Kristallon/Kristallin: the range increases while fleeing (x1.2); not on the Lordakia
    location, lo = w.spawn_npc_at('79', hx + 300, hy), w.spawn_npc_at('71', hx + 300, hy)
    base = w.npc_range(location)
    assert abs(w.alien.flee_range(location) - base * 1.2) < 1e-6 and w.alien.flee_range(lo) == w.npc_range(lo)
    w.stop()
    pirate = new_world(pr, 91, pos=(20000, 13000))             # 5-1: pirate map
    icon = pirate.spawn_npc_at('111', 20300, 13000)
    icon.hp = int(icon.d['hp'] * 0.1)
    assert not pirate.alien.flees(icon)
    pirate.stop()
    print('ok: low health (flee, fire, park, regeneration, return, exempt, range increase)')


# ---------------------------------------------------------------------------------------------------------------- map
def maps(pr):
    # ---- HARITALAR-1: on death spawn at the X-8 base (level 12+, upper maps and 4-4)
    fac_x8 = {1: 20, 2: 24, 3: 28}
    for f, x8 in fac_x8.items():
        assert H.name(x8) == '%d-8' % f
        assert H.x8_home(f, 12, 16) == x8 and H.x8_home(f, 12, 29) == x8                  # 4-4, 4-5
        assert H.x8_home(f, 11, 16) is None and H.x8_home(f, 12, 13) is None             # level 11, 4-1
    assert H.x8_home(2, 30, 17) == 24 and H.x8_home(3, 30, 27) == 28 and H.x8_home(1, 30, 22) == 20      # X-5 (MMO map), X-7, X-6
    assert H.x8_home(2, 30, 3) is None and H.x8_home(2, 30, 92) is None and H.x8_home(2, 30, 91) is None   # X-3, 5-2, 5-1: X-1
    s = game.Session.__new__(game.Session)
    s.profile = pr
    got = []
    s.change_map = lambda dest, gate, pos=None: got.append(dest)
    pr.d['pilot'].update(level=12, factionId=2)
    pr.d['position'].update(mapId=21)                                                       # 2-5
    game.Session.respawn_home(s)
    assert got == [24], got
    pr.d['pilot']['level'] = 11
    game.Session.respawn_home(s)
    assert got == [24, 5], got                                                           # level 11: the EIC's X-1
    pr.d['pilot']['level'] = 20
    pr.d['position'].update(mapId=16)                                                       # 4-4
    pr.d['ship'].update(hitPoints=0, hitMax=5000, shieldMax=0)
    game.Session.revive_on_login(s)
    assert pr.d['position']['mapId'] == 24 and pr.d['ship']['hitPoints'] == 5000
    pr.d['ship']['hitPoints'] = 0
    pr.d['position'].update(mapId=3)                                                        # 1-3: X-1
    game.Session.revive_on_login(s)
    assert pr.d['position']['mapId'] == 5
    print('ok: spawning at the X-8 base on death')

    # ---- HARITALAR-2: a portal cannot be used while PvP continues on 4-X
    w = new_world(pr, 13, level=25, faction=1, pos=(10000, 6000))                        # 4-1
    g = w.gates[0]
    w.near_gate = g['gateId']
    w.on_jump = None
    w.last_pvp = time.time()
    i = len(SENT)
    assert w.jump() is True and not w.jumping
    assert not since(i, 'JumpInitiatedCommand') and 'jumpgate_failed_pvp_map' in str(texts(i))
    w.last_pvp = time.time() - 6
    w.jump()
    assert w.jumping and since(i, 'JumpInitiatedCommand'), 'PvP is free after 5 s'
    w.stop()
    # 4-5 (2026-11-07): while PvP continues the X-5 portal is locked, the one going to the pirate map (5-1) is open (DarkOrbit Reloaded wiki 4-5)
    w = new_world(pr, 29, level=25, faction=1, pos=(10000, 6000))
    w.on_jump = None
    for pref, open_ in (('1-', False), ('5-', True)):
        g = next(x for x in w.gates if not x.get('hidden') and H.name(x['target']).startswith(pref))
        w.near_gate, w.jumping, w.last_pvp = g['gateId'], False, time.time()
        i = len(SENT)
        w.jump()
        assert w.jumping is open_ and (open_ or 'jumpgate_failed_pvp_map' in str(texts(i))), (pref, H.name(g['target']))
    w.stop()
    w = new_world(pr, 22)                                                                # X-6: no lock
    w.gates and setattr(w, 'near_gate', w.gates[0]['gateId'])
    w.last_pvp = time.time()
    if w.gates:
        w.jump()
        assert w.jumping
    w.stop()
    # player_combat.py: laser and rocket both record the last PvP moment of both sides (the attack check is bypassed: the separate player setup is in test_multi_player)
    import player_combat as OS
    a = new_world(pr, 13)
    b = type('B', (), {})()
    b.last_pvp, b.hid, b.hero_dead, b.hero_pos = 0.0, 999, False, lambda now=None: (10100, 6000)
    a.side_laser = lambda *x, **k: None
    old = OS.attack_error
    OS.attack_error = lambda w, other, now: []
    try:
        OS.laser(a, b, 1234.5)
        assert a.last_pvp == b.last_pvp == 1234.5, (a.last_pvp, b.last_pvp)
        a.last_pvp = b.last_pvp = 0.0
        rocket = 'ammunition_rocket_plt-2021'
        pr.d['selected']['rocket'] = rocket
        pr.add_ammo(rocket, 5)
        a.rocket_ready = 0
        assert OS.rocket(a, b, time.time()) is True
        assert a.last_pvp > 0 and a.last_pvp == b.last_pvp, 'the rocket records it too'
    finally:
        OS.attack_error = old
    a.stop()
    print('ok: 4-X portal lock')

    # ---- HARITALAR-3 / EKIPMAN-20: hiding in the Palladium fog is off
    w = new_world(pr, 93, pos=(20000, 22000))                                            # 5-3: fog area (11857,18000)-(32315,25560)
    pr.d['cpu_hidden'] = True
    w.next_rules = 0
    w.rules_tick(time.time())
    assert not pr.d['cpu_hidden'], 'hiding ends inside the fog'
    w.hero = world.Mover(2000, 2000)
    pr.d['cpu_hidden'] = True
    w.next_rules = 0
    w.rules_tick(time.time())
    assert pr.d['cpu_hidden'], 'continues outside the fog'
    w.stop()
    w = new_world(pr, 91, pos=(21000, 13700))                                            # 5-1: middle (18700,11800)-(23300,15600)
    pr.d['cpu_hidden'] = True
    w.next_rules = 0
    w.rules_tick(time.time())
    assert not pr.d['cpu_hidden']
    w.stop()
    src = open(os.path.join(SERVER, 'game.py'), encoding='utf8').read()
    assert "w.items.reveal()      # changing ship at the base ends the cloak CPU" in src      # EKIPMAN-20: hangar ship change
    print('ok: hiding in the Palladium fog')

    # ---- HARITALAR-4: after landing on 5-4 from 5-2, next to the broken portals on the right side
    arr = {g['key']: g['arrival'] for g in H.GATES[92] if g['target'] == 94}
    assert arr == {990006: (38200, 6600), 990001: (39400, 12400), 990007: (33900, 2500)}, arr
    assert all(x > 30000 for x, y in arr.values()) and [g['x'] for g in H.GATES[94]] == [4000]      # the exit portal on the left
    print('ok: 5-4 arrival place')

    # ---- HARITALAR-6: repairs are free at Cubikon Graveyard (the voucher is not spent either)
    w = new_world(pr, 42, pos=(10000, 6000))
    pr.d.setdefault('gates', {})['voucher'] = 2
    w.hero_dead = True
    offers = w.repair_offers()
    assert offers[world.REPAIR_LOCATION] == 0 and w.rules['free_repair']
    w.death_pos = (10000, 6000)
    pr.d['ship'].update(hitPoints=0)
    w.kill_screen_repair({'selection': {'repairTypeValue': world.REPAIR_LOCATION}})
    assert not w.hero_dead and hull(pr) > 0 and pr.d['gates']['voucher'] == 2, 'the voucher was not spent'
    w.stop()
    pr.d['gates']['voucher'] = 0
    w = new_world(pr, 22)
    w.hero_dead = True
    assert w.repair_offers()[world.REPAIR_LOCATION] > 0                                  # on an ordinary map in-place repair is paid
    w.stop()
    print('ok: Cubikon Graveyard free repair')

    # ---- HARITALAR-7: at a high level the bonus box in their own X-1 also decreases (L9 60%, L15+ empty)
    got = {}
    for lv in (5, 9, 15):
        pr.d['pilot'].update(credits=0)
        w = new_world(pr, 1, level=lv, faction=1, pos=(10000, 6000))
        w.drop_box('BONUS_BOX', 10000, 6000, ('credits', 1000), None)
        h = next(iter(w.boxes))
        c0 = pr.d['pilot'].get('credits', 0)
        w.take_box(h)
        got[lv] = pr.d['pilot'].get('credits', 0) - c0
        w.stop()
    assert got[5] == 1000 and got[9] == 600 and got[15] == 0, got
    print('ok: X-1 bonus box level reduction')


# ---------------------------------------------------------------------------------------------------------------- extra reward
def loot(pr):
    w = new_world(pr, 22)
    granted = []
    w.grant = lambda loot, n: granted.append((loot, n)) or []
    ch = w.spawn_npc_at('event_awakened_lordakium', 10300, 6000)
    w.extra_loot(ch)
    g = dict(granted)
    assert 126 <= pr.resource('resource_collectable_chaos-fragment') <= 375
    assert 815 <= g['ammunition_laser_ucb-100'] <= 2420 and 1 <= g['tech_npc-nuke'] <= 4 and 'resource_collectable_permit' not in g, g
    assert pr.resource('resource_collectable_permit') == 2                      # resource: to the depot
    assert 1358 <= g['ammunition_rocket_bdr-1211'] <= 14634 and 'ammunition_laser_rsb-75' in g
    granted.clear()
    cb = w.spawn_npc_at('event_cubikon_chaos', 10500, 6000)
    w.extra_loot(cb)
    g = dict(granted)
    # undecided modules (each 2%, tools/etkinlik_uzaylilari.py MODUL_SANS) appear randomly: the certain rewards complete, 1 piece if there is a module
    chance = {k for k, v in cb.d['extra_reward'].items() if isinstance(v, dict)}
    assert chance and {k: v for k, v in g.items() if k not in chance} == {'ammunition_laser_rsb-75': 1400,
                                                                       'ammunition_rocketlauncher_ubr-100': 7293}, g
    assert all(g[k] == 1 for k in g if k in chance), g
    granted.clear()
    sl = w.spawn_npc_at('320', 10600, 6000)
    w.extra_loot(sl)
    assert 86 <= dict(granted)['ammunition_laser_a-bl'] <= 96            # A-BL as ammunition (not a depot resource)
    granted.clear()
    ra = w.spawn_npc_at('event_boss_saimon_aberration', 10700, 6000)
    w.extra_loot(ra)
    assert 10 <= dict(granted)['resource_extra-energy'] <= 35           # gate energy via grant
    w.stop()
    print('ok: extra rewards (Chaos packages, A-BL, EE) via grant')


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=22, x=10000, y=6000)
    data_checks()
    abilities(pr)
    low_health(pr)
    maps(pr)
    loot(pr)
    print('OK: wiki ALIEN flow (%d messages)' % len(SENT))


if __name__ == '__main__':
    main()
