"""Infrastructure test (roadmap stage 1; without a client):
- the old text protocol helper (build, parse);
- status effects: slowing on an alien (movement speed), freezing (movement stops, does not fire), hit reduction, poison, invulnerability;
  slowing and freezing on the player (speed indicator, back to the old state when the time ends);
- alien behavior hooks: summoning when hit (at most the limit), invulnerability while the summoned live, spawning on death (does not respawn),
  out-of-combat regeneration; per-kind fire interval, hit, notice distance;
- the resource storage (add, spend, none if not enough) and the aliens' extra rewards (Bifenon, Darksilver Coin, Palladium to cargo);
- storing the map state: on return the same aliens, no collected boxes, pending respawns continue; a new world once the time passes;
- the launcher: profile backup (newest N), daily rotation, port check.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_infrastructure.py
"""
import json, os, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_infrastructure_')
import protocol as P          # noqa: E402
import world                  # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import legacy_protocol as EP    # noqa: E402
import launcher                 # noqa: E402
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
        return [(n, f) for n, f in SENT[i:] if name is None or n == name]


def wait(cond, sec=5):
    t = time.time()
    while not cond() and time.time() - t < sec:
        time.sleep(0.05)
    world.sync()                 # let the messages of the running loop step go out (send collection)
    assert cond()


def main():
    seed = json.load(open((__import__('paths').template('login.json') or ''), encoding='utf8')).get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=6, x=10000, y=6000)
    T = world.CFG['types']

    # ---------------------------------------------- old text protocol
    assert EP.msg('A', 'STM', 'loadfull') == ('LegacyModule', {'message': '0|A|STM|loadfull'})
    assert EP.stm('jumplevelfalse', '%!', 2) == EP.legacy('0|A|STM|jumplevelfalse|%!|2')
    # a parameterless key not in flashres becomes CSTM (in STM the client shows only flashres; live test H24)
    assert EP.stm('lost_invisible_attack') == ('LegacyModule', {'message': '0|A|CSTM|lost_invisible_attack|-1'})
    assert EP.stm('msg_uncloaked') == ('LegacyModule', {'message': '0|A|STM|msg_uncloaked'})
    assert EP.parse({'message': 'S|CFG|2|5|x'})[0] == 'S|CFG' and EP.parse({'message': 'i|533'}) == ('i', ['i', '533'])
    assert EP.text(EP.legacy('0|l')) == '0|l'

    w = world.World(pr, send, lambda s: None, 6, None)
    stats = []
    w.stats_msgs = lambda: stats.append(pr.mods().get('speed', 0)) or []
    npc = lambda key, x=5000, y=5000: w.spawn_npc_at(key, x, y)

    # ---------------------------------------------- status effects: alien
    n = npc('84')
    n.mover.go(9000, 5000, 200, time.time())
    i = len(SENT)
    w.npc_effect(n, 'frozen', 2, source='test')
    assert n.mover.t1 <= time.time() + 0.01 and n.effect.frozen()
    hero = world.Mover(n.mover.x1 + 300, n.mover.y1)
    w.hero = hero
    n.engaged, n.next_shot = True, 0.0
    w.think(n, time.time())                                   # frozen: does not fire
    assert n.next_shot == 0.0
    n.effect.remove('frozen')
    w.npc_effect(n, 'slow', 5, 0.5, 'test')
    assert abs(n.effect.speed_factor() - 0.5) < 1e-9
    n.mover = world.Mover(5000, 5000)
    w.hero = world.Mover(7000, 5000)
    w.visible.add(n.id)                                       # the movement of an invisible one does not go to the client (view filter)
    n.engaged, n.next_think = True, 0
    w.think(n, time.time())
    m = since(i, 'MoveCommand')[-1][1]
    dist = ((m['x'] - 5000) ** 2 + (m['y'] - 5000) ** 2) ** 0.5
    assert abs(m['timeToTarget'] - dist / (n.d['speed'] * 0.5) * 1000) < 100, m           # at half speed
    old = dict(world.COMBAT)
    world.COMBAT['npc_hit_chance'] = 2
    try:
        n.effect.add('hit', 5, 1.0, 'test')                  # hit dropped completely: it can never hit
        g = pr.d['ship']
        for _ in range(5):
            j = len(SENT)
            w.npc_shoot(n, time.time())
            assert not [f for nm, f in since(j, 'AttackHitCommand') if f['victimId'] == pr.user_id]
        n.effect.remove(source='test')
        n2 = npc('84')
        n2.effect.add('immune_until', 5)
        hp = n2.hp
        w.hit_npc(n2.id, 500, 1)
        assert n2.hp == hp
        n2.effect.remove()
        n2.effect.add('poison', 10, 100, 'test', increase=50, max_count=200, remaining=10000, next=time.time())
        w.effects_tick(time.time())
        assert n2.hp == hp - 100 and n2.effect.get('poison')[0]['value'] == 150
    finally:
        world.COMBAT.clear()
        world.COMBAT.update(old)

    # ---------------------------------------------- status effects: player
    w.hero_effect('slow', 0.3, 0.4, 'test')
    assert stats and stats[-1] <= -0.4 + 1e-9                 # the speed indicator was recomputed at once (slowness is in the profile bonus)
    w.hero_effect('frozen', 0.3, source='test')
    assert pr.mods().get('fixed_speed') == 0
    time.sleep(0.35)
    w.effects_tick(time.time())
    assert 'fixed_speed' not in pr.mods() and not w.hero_effects.d

    # ---------------------------------------------- alien behavior hooks
    base = dict(T['84'])
    T['test_summoner'] = dict(base, behavior={'summon_on_hit': {'type': '84', 'count': 2, 'max_count': 2, 'cooldown_sec': 0},
                                              'invulnerable_while_summons_live': True})
    T['test_spore'] = dict(base, behavior={'spawn_on_death': [{'type': '84', 'count': 3}]})
    T['test_regenerating'] = dict(base, behavior={'regeneration': {'hp_sec': 100, 'shield_per_sec': 50, 'cooldown_sec': 0}})
    T['test_configured'] = dict(base, shot_interval_sec=9, hit=0, notice_distance=50, aggressive=True)
    try:
        c = npc('test_summoner')
        hp, sh = c.hp, c.shield
        w.hit_npc(c.id, 100, 1)                               # first hit: takes damage, summons two helpers
        assert (c.hp, c.shield) != (hp, sh) and len(c.children) == 2 and all(w.npcs[k].summoned for k in c.children)
        hp2, sh2 = c.hp, c.shield
        w.hit_npc(c.id, 100, 1)                               # invulnerable while the helpers live; at most 2
        assert (c.hp, c.shield) == (hp2, sh2) and len(c.children) == 2
        for k in list(c.children):
            w.kill(w.npcs[k])
        w.hit_npc(c.id, 100, 1)                               # the helpers died: takes damage again
        assert (c.hp, c.shield) != (hp2, sh2)
        s = npc('test_spore')
        before = set(w.npcs)
        w.kill(s)
        born = [w.npcs[k] for k in set(w.npcs) - before]
        assert len(born) == 3 and all(b.summoned and b.tip == '84' for b in born)
        assert any(p[1] == 'npc' and p[2] == 'test_spore' for p in w.pending)    # it is an ordinary alien itself: respawns
        n_resp = len(w.pending)
        w.kill(born[0])
        assert len(w.pending) == n_resp                       # the spawned one does not respawn
        y = npc('test_regenerating')
        y.hp, y.shield, y.last_hit = 100, 0, 0
        y.next_shield_regen = time.time() + 10                # the general shield refill aside (World.npc_shield_regen)
        w.effects_tick(time.time())
        assert (y.hp, y.shield) == (200, 50)
        a = npc('test_configured')
        assert w.npc_range(a) == world.COMBAT['npc_range']
        world.COMBAT['npc_hit_chance'] = 1
        j = len(SENT)
        w.npc_shoot(a, time.time())
        assert a.next_shot - time.time() > 8 and not [f for nm, f in since(j, 'AttackHitCommand') if f['victimId'] == pr.user_id]
        world.COMBAT.update(old)
        a.mover = world.Mover(5000, 5000)
        w.hero = world.Mover(5100, 5000)
        a.engaged = False
        w.think(a, time.time())                               # notice distance 50: does not see at 100 units
        assert not a.engaged
    finally:
        for k in ('test_summoner', 'test_spore', 'test_regenerating', 'test_configured'):
            T.pop(k, None)

    # ---------------------------------------------- resource storage and extra rewards
    assert pr.add_resource('resource_collectable_bifenon', 5) == 5
    assert not pr.spend_resources({'resource_collectable_bifenon': 3, 'resource_collectable_kyhalon': 1})
    assert pr.resource('resource_collectable_bifenon') == 5
    pr.add_resource('resource_collectable_kyhalon', 1)
    assert pr.spend_resources({'resource_collectable_bifenon': 3, 'resource_collectable_kyhalon': 1})
    assert pr.resource('resource_collectable_bifenon') == 2 and pr.resource('resource_collectable_kyhalon') == 0
    uber = next(k for k, v in T.items() if v.get('extra_reward', {}).get('resource_ore_palladium'))
    ex = T[uber]['extra_reward']
    pal0, b0 = pr.ore_count(8), pr.resource('resource_collectable_bifenon')
    msgs = w.extra_loot(world.NPC(1, uber, 0, 0))             # the messages are sent together with the reward (kill -> reward)
    assert pr.ore_count(8) == pal0 + ex['resource_ore_palladium'] and pr.resource('resource_collectable_bifenon') == b0 + ex['resource_collectable_bifenon']
    assert any(EP.text(m_) and EP.text(m_).startswith('0|LM|ST|LOT|resource_ore_palladium') for m_ in msgs)

    # ---------------------------------------------- storing the map state
    world.WORLD_CACHE.clear()
    w1 = world.World(pr, send, lambda s: None, 6, None, keep_state=True)
    w1.start()
    try:
        with w1.lock:
            ids = sorted(w1.npcs)
            victim = w1.npcs[ids[0]]
            w1.kill(victim)
            h = next(iter(w1.boxes))
            del w1.boxes[h]
            w1.schedule(300, 'bonus')
            pos = {k: w1.npcs[k].mover.pos(time.time()) for k in ids[1:4]}
            objs = {k: w1.npcs[k] for k in ids[1:4]}
            boxes = set(w1.boxes)
    finally:
        w1.stop()
    assert '6' in world.WORLD_CACHE                            # the key is the world's map id (text)
    w2 = world.World(pr, send, lambda s: None, 6, None, keep_state=True)
    w2.start()
    try:
        with w2.lock:
            assert victim.id not in w2.npcs and all(k in w2.npcs for k in ids[1:4])
            assert all(abs(w2.npcs[k].mover.x1 - pos[k][0]) < 300 for k in ids[1:4])
            assert set(w2.boxes) == boxes and h not in w2.boxes
            assert any(p[1] == 'npc' and p[2] == victim.tip for p in w2.pending) and any(p[1] == 'bonus' for p in w2.pending)
    finally:
        w2.stop()
    world.WORLD_CACHE['6']['an'] -= world.WORLD_CACHE_SEC + 1    # the time passed: a new world
    w3 = world.World(pr, send, lambda s: None, 6, None, keep_state=True)
    w3.start()
    try:
        with w3.lock:
            assert not any(w3.npcs.get(k) is o for k, o in objs.items())      # newly spawned aliens (ids start over)
    finally:
        w3.stop()
    w4 = world.World(pr, send, lambda s: None, 6, None)          # the world of tests and tools is not stored
    w4.start()
    w4.stop()
    assert '6' in world.WORLD_CACHE                            # w4 neither used nor overwrote the stored state

    # ---------------------------------------------- launcher
    spec = os.path.join(TMP, 'save')
    os.makedirs(spec)
    open(os.path.join(spec, 'profile.json'), 'w').write('{}')
    for k in range(4):
        assert launcher.backup_profile(spec, keep=3, now=1_700_000_000 + k)
    assert len(os.listdir(os.path.join(spec, 'backups'))) == 3
    ld = os.path.join(TMP, 'logs')
    os.makedirs(ld)
    for k in range(3):
        open(os.path.join(ld, 'gs.log'), 'w').write('x' * 200)
        assert launcher.rotate_logs(ld, limit=100, copies=2) == ['gs.log']
    assert sorted(os.listdir(ld)) == ['gs.1.log', 'gs.2.log']
    assert launcher.listening(1) is False

    # ---------------------------------------------- loop measurement and send collection (Continuous jobs > Performance)
    o = world.Metrics(window_sec=10)
    for k, ms in enumerate([1.0, 3.0, 80.0]):
        o.add(ms, now=1000 + k)
    assert o.summary() == {'step': 3, 'slow': 1, 'avg_ms': 28.0, 'max_ms': 80.0}
    o.add(2.0, now=1020)                                     # the window is 10 s: old ones drop out
    assert o.summary()['avg_ms'] == 2.0 and o.summary()['step'] == 4
    calls = []
    wb = world.World(pr, lambda m: calls.append(list(m)), lambda s: None, 6, None)
    wb._batch = []
    wb.send([('CombatStateCommand', {'combatState': 1})])
    wb.send([('CombatStateCommand', {'combatState': 0})])
    assert not calls and len(wb._batch) == 2                 # accumulates during a step
    batch, wb._batch = wb._batch, None
    wb.send_raw(batch)
    wb.send([('CombatStateCommand', {'combatState': 1})])  # immediately outside a step
    assert [len(c) for c in calls] == [2, 1]
    wb._batch, wb._loop_ident = [], threading.get_ident()     # the session's message inside a step (from the loop's thread) goes to the queue
    assert wb.defer([('CombatStateCommand', {'combatState': 1})]) and len(wb._batch) == 1
    wb._loop_ident = -1                                       # another thread: sent at once
    assert not wb.defer([('CombatStateCommand', {'combatState': 1})])
    wb._batch = None
    assert not wb.defer([('CombatStateCommand', {'combatState': 1})])
    wb.start()
    wait(lambda: wb.perf.step >= 3)                          # the loop steps are being measured
    assert wb.perf.summary()['max_ms'] < 1000
    wb.stop()

    print('OK: old protocol, status effects (alien and player), behavior hooks and per-kind settings, resource storage and extra rewards, '
          'storing the map state, loop measurement and send collection, launcher (backup, daily rotation, port) '
          '(%d messages)' % len(SENT))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
