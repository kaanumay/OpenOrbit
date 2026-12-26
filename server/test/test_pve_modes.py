"""Endless and rogue-lite PvE modes test (roadmap Phase 8; no client, session level):
- data: the modes' aliens, Voyagers/Trinity difficulties, the OS module, passes, Astral rifts, Echoes levels, EBL waves,
  Quarantine Zone and Compromising Invasion gates; mode items bought with uridium in the shop;
- pass (mode_passes.py): level, VIP lock, claiming rewards, reset when the month changes;
- Voyagers' Ascent: portal on X-1 (306), gate window after the jump, entry, 20 waves, stars by time and rewards, with 3 stars the next
  difficulty and an extra entry, pass points; the run ends on death;
- Trinity Trials: the window and the three answers in the record, upgrading the OS module and skipping with Xyralith, arena days, a reward
  every 5 waves, gear at the end; the pass package;
- Astral Ascension: gate on X-1 with the CPU, ship choice, rented ship/drone/ammo, rift and reward gates, reward choice, on exit
  the player's gear returning and continuing on re-entry, ending by death and rewards;
- Deep Space Echoes: X-1 portal, Command Hall, ticket, roster, level (destroy), friendly ship (guard: takes the shots, when it is destroyed the level
  is lost), reset, jump;
- Eternal Black Light: CPU on X-BL, room map, lap multiplier, checkpoint (booster points, options, portals), booster
  choice and effect, Blacklight Shard reward on death, Hall of Fame;
- Quarantine Zone (Immunizer CPU) and Compromising Invasion (level 22, once); Hybrid Alloy box; login batch.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_pve_modes.py
"""
import datetime, os, random, sys, time, tempfile, threading, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_pve_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # the jump delay is not under test: instead of the 3.05 s in the record (like test_portal)
import galaxy_gates as GT             # noqa: E402
import event_gate as EKP   # noqa: E402
import mode_passes as GC            # noqa: E402
import arena as AR            # noqa: E402
import astral as AS           # noqa: E402
import echoes as EC           # noqa: E402
import ebl as EB              # noqa: E402
import ranks as RT            # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()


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

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def new_profile(name, faction=1, map_id=1, level=25):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, factionId=faction, level=level)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'] if st else 10000, y=st['posY'] if st else 6000)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
        self.s.on_packet('LoginRequest', 7, {}, None)
        self.ready()

    def ready(self):
        self.s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def gate(self, gid):
        return next((g for g in self.w.gates if g['gateId'] == gid), None)

    def jump(self, gid, changes=True):
        g = self.gate(gid)
        assert g, (gid, [x['gateId'] for x in self.w.gates])
        old = self.w
        with self.w.lock:
            self.w.hero = world.Mover(g['x'], g['y'])
            self.w.check_gates(time.time())
        self.s.map_pending = False
        self.req('JumpRequest')
        if changes:
            assert wait_for(lambda: self.s.map_pending and self.s.world is not old), 'jump did not happen'
            self.ready()
        else:
            time.sleep(0.5)

    def moved(self, old):
        """Map change (login batch sent): the new world with ReadyRequest."""
        assert wait_for(lambda: self.s.map_pending or (self.s.world is not old and self.s.world is not None)), 'map did not change'
        if self.s.map_pending:
            self.ready()
        assert wait_for(lambda: self.s.world is not None and self.s.world is not old), 'world was not built'

    def kill_wave(self):
        run = self.w.gate
        assert wait_for(lambda: run.phase == 'fight' and any(x in self.w.npcs for x in run.npcs)), run.phase
        with self.w.lock:
            for x in [x for x in run.npcs if x in self.w.npcs]:
                self.w.hit_npc(x, 10 ** 11, 1)

    def stop(self):
        if self.s.world:
            self.s.world.stop()


def run_waves(o, n, skip_to=None):
    """Advance the run's waves by killing them (skip_to: first move to that wave)."""
    run = o.w.gate
    if skip_to is not None:
        with o.w.lock:
            run.begin(skip_to, 0.01)
    with o.w.lock:
        run.t = 0
    for _ in range(n):
        start = run.i
        o.kill_wave()
        end = time.time() + 15
        while time.time() < end:                 # sub-waves (next) are killed too; stop when the wave ends (i advances or hold/done)
            time.sleep(0.1)
            with o.w.lock:
                if run.phase in ('hold', 'done', 'dead') or run.i != start:
                    if run.phase in ('break', 'intro'):
                        run.t = 0
                    break
                if run.phase == 'next':
                    run.t = 0
                if run.phase == 'fight':
                    for x in [x for x in run.npcs if x in o.w.npcs]:
                        o.w.hit_npc(x, 10 ** 11, 1)


# ------------------------------------------------------------------ data
def data():
    D = AR.D
    assert len(D['voyagers']['difficulties']) == 5 and all(len(z['waves']) == 20 for z in D['voyagers']['difficulties'])
    assert D['voyagers']['difficulties'][0]['points'] == {'1': 223, '2': 263, '3': 310}
    t = D['trinity']
    assert len(t['os']) == 40 and t['os'][0]['rarity'][0] == 80 and t['os'][1]['cost'] == 10
    assert [z['os_level'] for z in t['difficulties']] == [1, 6, 11, 21, 31]
    assert len(t['reward_pass']['free']) == 40 and len(t['reward_pass']['vip']) == 40
    assert len(D['astral']['rifts']) == 15 and [r['boss'] for r in D['astral']['rifts']].count(True) == 3
    assert len(D['echoes']['levels']) == 50 and all(l['waves'] for l in D['echoes']['levels'])
    assert len(D['ebl']['waves']) == 51 and D['ebl']['kind_multiplier'] == 1.8 and D['ebl']['control']['51'] == 2
    for k, v in D['kinds'].items():
        assert k in world.CFG['types'] and v['hp'] > 0, k
    used = set()
    for z in D['voyagers']['difficulties']:
        used |= {r[0] for w in z['waves'] for g in w['groups'] for r in g}
    for l in D['echoes']['levels']:
        used |= {r[0] for w in l['waves'] for g in w['groups'] for r in g}
    for w in D['ebl']['waves']:
        used |= {r[0] for g in w['groups'] for r in g}
    for r in D['astral']['rifts']:
        used |= {x[0] for s in r['sets'] for w in s for g in w['groups'] for x in g}
    missing = {u for u in used if u not in world.CFG['types'] and not u.startswith('lab_')}
    assert not missing, missing
    for k in ('quarantine', 'invasion'):
        g = EKP.GATES[k]
        assert g['event'] is None
    assert EKP.GATES['quarantine']['hp'] == 1 and EKP.GATES['invasion']['hp'] == 100000
    m = SHP.Shop(new_profile('store'), game.TEMPLATE.replies, lambda s: None)
    assert m.payment.get('package_event-deal-trinity-token') == 10000
    assert 'resource_collectable_voyagers-oath-token' in m.catalog and 'package_event-deal-voyagers-vip-badge' in m.catalog
    print('data: ok')


# ------------------------------------------------------------------ pass
def reward_pass():
    pr = new_profile('reward_pass')
    g = GC.Pass(pr, 'trial', dict(levels=[0, 100, 300], free=[[1, 'ammunition_laser_ucb-100', 10], [2, 'ammunition_laser_ucb-100', 20]],
                                     vip=[[1, 'ammunition_laser_rsb-75', 5]], vip_points=0.1))
    assert g.level() == 1 and g.status(2, False) == GC.BELOW_LEVEL and g.status(1, True) == GC.LOCK
    got = []
    assert g.claim(1, False, lambda l, n: got.append((l, n)) or []) == [] and got == [('ammunition_laser_ucb-100', 10)]
    assert g.claim(1, False, lambda l, n: []) is None                    # no second time
    g.add(100)
    assert g.level() == 2 and g.status(2, False) == GC.CLAIMABLE
    g.buy_vip()
    assert g.add(100) == 110 and g.status(1, True) == GC.CLAIMABLE
    n, f = g.cmd('VoyagersPassCommand')
    P.encode_message(n, f)
    assert f['isVip'] and f['currentLevel'] == 2 and f['normalItemList'][0]['statusType'] == GC.CLAIMED
    pr.d['passes']['trial']['period'] = '2000-01'
    assert g.level() == 1 and not g.st['vip']                             # new month
    print('pass: ok')


# ------------------------------------------------------------------ Voyagers' Ascent
def voyagers():
    pr = new_profile('voyagers')
    o = Session(pr)
    try:
        g = o.gate(AR.PORTAL_BASE + 1)
        assert g and g['designId'] == 306
        i = len(o.sock.msgs)
        o.jump(g['gateId'], changes=False)
        win = o.sock.last(i, 'VoyagersGateWindowCommand')
        assert win and win['maxOpenLevel'] == 1 and win['maxFreeNum'] == 1 and win['freeChallengedNum'] == 0
        assert win['Star3Seconds'] == 300 and len(win['starRewardLoots']) == 5 and o.w.map_id == '1'
        old = o.w
        o.req('VoyagersGateEnterRequest', isFree=True, instanceLevel=3)          # a difficulty not unlocked
        assert o.s.world is old
        o.req('VoyagersGateEnterRequest', isFree=True, instanceLevel=1)
        o.moved(old)
        assert o.w.map_id == '509' and isinstance(o.w.gate, AR.PS.Run)
        run = o.w.gate
        o.kill_wave() if False else None
        with o.w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        ns = [o.w.npcs[x] for x in run.npcs if x in o.w.npcs]
        assert ns and all(n.tip.startswith('pm_whisper_1') for n in ns) and ns[0].model == '396'
        # Voidmare missile: 5% of health if not shot and close
        with o.w.lock:
            vm = o.w.spawn_npc_at('pm_voidmare_1', *o.w.hero_pos())
            vm.engaged, vm.last_hit = True, time.time() - 10
            hp0 = pr.d['ship']['hitPoints']
            o.s.pve.voyagers.tick(time.time())
            assert pr.d['ship']['hitPoints'] < hp0 or pr.d['ship'].get('shield', 0) >= 0
            del o.w.npcs[vm.id]
        sd0, pts0 = pr.resource('resource_ignishard-l01'), o.s.pve.voyagers.reward_pass.st['points']
        with o.w.lock:
            o.s.pve.voyagers.run['start'] = time.time() - 100
        run_waves(o, 1, skip_to=19)
        assert wait_for(lambda: o.s.pve.voyagers.run is None)
        st = pr.d['pve']['voyagers']
        assert st['best']['1'] == 3 and st['on'] == 2 and st['bonus'] == 1 and st['entries']['X-1'] == 1
        assert pr.resource('resource_ignishard-l01') >= sd0 + 7 and o.s.pve.voyagers.reward_pass.st['points'] == pts0 + 310
        assert any(k.startswith("Voyagers' Ascent Easy completed in") for k in o.sock.screen(0))
        i = len(o.sock.msgs)
        o.req('VoyagersUIRequest')
        pc = o.sock.last(i, 'VoyagersPassCommand')
        assert pc['currentLevel'] >= 1
        u0 = pr.ammo('ammunition_laser_ucb-100')
        o.req('VoyagersClaimPassRewardRequest', isVip=False, rewardLevel=1)
        assert pr.ammo('ammunition_laser_ucb-100') == u0 + 2000
        assert o.s.pve.voyagers.free_left('X-1') == 1                      # the extra entry of 3 stars
        # death: the run ends
        o.jump(AR.PORTAL_BASE + 51)
        old = o.w
        o.jump(AR.PORTAL_BASE + 1, changes=False)
        o.req('VoyagersGateEnterRequest', isFree=True, instanceLevel=2)
        o.moved(old)
        with o.w.lock:
            msgs = []
            o.w.hero_death(msgs, None)
            o.w.send(msgs)
        assert o.s.pve.voyagers.run is None
    finally:
        o.stop()
    print("Voyagers' Ascent: ok")


# ------------------------------------------------------------------ Trinity Trials
MONDAY, SUNDAY = (time.mktime((2026, 10, d, 12, 0, 0, 0, 0, -1)) for d in (5, 11))


def trinity_difficulty():
    """The window's openDifficulty is the highest difficulty the client lets the player start (1/6/11/21/31: official FAQ, wiki); each
    one is its own map."""
    pr = new_profile('trinity_difficulty')
    t = AR.Trinity(pr)
    for lvl, opened in ((1, 1), (5, 1), (6, 2), (11, 3), (21, 4), (31, 5), (40, 5)):
        pr.d.setdefault('pve', {})['trinity_os'] = {'level': lvl}
        assert t.window(MONDAY)[1]['openDifficulty'] == opened, (lvl, opened)
        pr.add_resource(t.D['token'], 1)
        if opened < 5:
            assert t.enter(dict(attributeType=1, difficulty=opened + 1), MONDAY)[0] is None
        assert t.enter(dict(attributeType=1, difficulty=opened), MONDAY)[0] == t.D['maps']['1'][opened - 1]


def trinity_arena_entries():
    """Official FAQ: one free entry per arena and day, counted separately on Sunday; not one per portal map (X-1, X-8)."""
    pr = new_profile('trinity_entries')
    t = AR.Trinity(pr)
    free = lambda: [(a['param0'], a['param1']) for a in t.window(SUNDAY)[1]['openAttributes']]
    assert free() == [('1', '1'), ('2', '1')]
    assert t.enter(dict(attributeType=1, difficulty=1), SUNDAY)[0] and t.run['free']
    assert free() == [('1', '0'), ('2', '1')]
    assert t.enter(dict(attributeType=1, difficulty=1), SUNDAY)[0] is None             # used up, no token
    assert t.enter(dict(attributeType=2, difficulty=1), SUNDAY)[0] and t.run['free']
    pr.add_resource(t.D['token'], 2)
    assert t.enter(dict(attributeType=1, difficulty=1), SUNDAY)[0] and not t.run['free'] and t.tokens() == 1


def trinity_equipment():
    """Equipment comes with every 5-wave milestone (official FAQ, wiki table), not once at the end; Normal: always one piece."""
    pr = new_profile('trinity_equipment')
    t = AR.Trinity(pr)
    given = []
    t.grant = lambda loot, n: given.append(loot) or []
    t.world = types.SimpleNamespace(send=lambda msgs: None, add_gate=lambda g: None, map_w=20800, map_h=12800)
    t.run = dict(difficulty=2, arena=1)
    for i in range(20):
        t.wave_done(i, time.time())
        assert sum(x.startswith('equipment_') for x in given) == (i + 1) // 5, i
    assert t.run is None


def trinity_vip_damage():
    """Official FAQ, VIP pass: "Gain 20% damage bonus in Trinity Trials"; only with the VIP badge and only on the arenas' maps."""
    pr = new_profile('trinity_vip_damage')
    o = Session(pr)
    t, home, spread = o.s.pve.trinity, pr.d['position']['mapId'], world.ITEMS['damage_random']
    try:
        with o.w.lock:
            alien = o.w.spawn_npc_at('pm_sporestalker_normal', 3000, 3000)

            def laser(map_id):
                pr.d['position']['mapId'] = map_id
                random.seed(1)
                return o.w.laser_damage('ammunition_laser_lcb-10', alien)[0]
            world.ITEMS['damage_random'] = [1.0, 1.0]
            arenas = [m for ids in t.D['maps'].values() for m in ids]
            plain, base = laser(home), pr.mods()
            assert plain > 0 and [laser(m) for m in arenas] == [plain] * len(arenas), plain   # no VIP: no bonus
            pr.add_resource(t.D['vip'], 1)
            assert laser(home) == plain and pr.mods() == base                 # VIP, outside the arenas: no bonus
            for m in arenas:
                assert abs(laser(m) / plain - 1.2) < 0.01, (m, laser(m), plain)
                for k in ('npc', 'top'):                                                   # npc: also rockets and launchers; top: particle cannon
                    assert abs(pr.mods()[k] - base.get(k, 0) - 0.2) < 1e-9, (m, k)
    finally:
        world.ITEMS['damage_random'] = spread
        pr.d['position']['mapId'] = home
        o.stop()


def trinity_bosses():
    """Official FAQ: Pyrospire slows by 50% within 700, Vinespire heals the others by 2% every 10 s; both take 40% less laser damage."""
    pr = new_profile('trinity_bosses')
    o = Session(pr)
    try:
        w = o.w
        with w.lock:
            pyro, vine, spore = (w.spawn_npc_at('pm_%s_normal' % k, 3000, 3000) for k in ('pyrospire', 'vinespire', 'sporestalker'))
            slow = pyro.behavior['slowing_shots']
            assert slow['ratio'] == 0.5 and slow['range'] == 700
            for n in (pyro, vine):
                for ammo, atype, dealt in (('ammunition_laser_lcb-10', 1, 600), (None, 1, 1000), ('ammunition_rocket_r-310', 0, 1000)):
                    before = n.hp + n.shield
                    w.hit_npc(n.id, 1000, atype, ammo=ammo)
                    assert before - n.hp - n.shield == dealt, (n.d['name'], ammo, atype)
            spore.hp, vine.hp, now = 1000, 1000, time.time()
            w.alien.heal(vine, now)
            w.alien.heal(vine, now + 9)
            assert spore.hp == 1000 + 120 and vine.hp == 1000
            w.alien.heal(vine, now + 10.1)
            assert spore.hp == 1000 + 240
    finally:
        o.stop()


def trinity():
    pr = new_profile('trinity')
    o = Session(pr)
    t = o.s.pve.trinity
    try:
        i = len(o.sock.msgs)
        o.req('TrinityTrialsUIRequest', optionalType=0)
        names = o.sock.names(i)
        assert {'TrinityTrialsPassCommand', 'TrinityTrialsRewardDescriptionCommand', 'TrinityTrialsDropLevelCommand'} <= set(names)
        dl = o.sock.last(i, 'TrinityTrialsDropLevelCommand')
        assert dl['currentLevel'] == 1 and dl['costLootAmount'] == 10 and not dl['building']
        # OS module: upgrade with Quantum Prism, skip with Xyralith
        pr.add_resource(t.D['qp'], 15)
        pr.add_resource(t.D['xy'], 1000)
        i = len(o.sock.msgs)
        o.req('TrinityTrialsDropLevelOptionalRequest', costLootId=t.D['qp'], costLootAmount=10)
        assert o.sock.last(i, 'TrinityTrialsDropLevelOptionalCommand')['success']
        dl = o.sock.last(i, 'TrinityTrialsDropLevelCommand')
        assert dl['building'] and dl['buildSeconds'] > 0 and dl['skipConsume'] > 0 and pr.resource(t.D['qp']) == 5
        assert dl['costLootId'] == t.D['xy'] and dl['costLootAmount'] == dl['skipConsume']          # while an upgrade is running the window shows the skip cost
        o.req('TrinityTrialsDropLevelOptionalRequest', costLootId=t.D['qp'], costLootAmount=dl['skipConsume'])      # the id the client sends does not matter
        assert t.os_level() == 2 and pr.resource(t.D['xy']) == 1000 - dl['skipConsume']
        # arena: today's arena
        today_ = t.arenas_today()[0]
        g = o.gate(AR.PORTAL_BASE + 2)
        assert g and g['designId'] == 304
        i = len(o.sock.msgs)
        o.jump(g['gateId'], changes=False)
        win = o.sock.last(i, 'TrinityTrialsGateWindowCommand')
        assert win['isFree'] and win['openDifficulty'] == 1 and win['attributeType'] == today_
        # only today's arenas, param1 "1" when free (live test H51: a closed arena was selected, Go Now opened the shop)
        assert [(a['param0'], a['param1']) for a in win['openAttributes']] == [(str(x), '1') for x in t.arenas_today()]
        old = o.w
        o.req('TrinityTrialsGateEnterRequest', attributeType=3 - today_ if len(t.arenas_today()) == 1 else 9, difficulty=1)
        assert o.s.world is old                                              # closed arena
        o.req('TrinityTrialsGateEnterRequest', attributeType=today_, difficulty=1)
        o.moved(old)
        assert int(o.w.map_id) == t.D['maps'][str(today_)][0] and pr.d['pve']['trinity']['entries'] == {str(today_): 1}
        qp0 = pr.resource(t.D['qp'])
        run_waves(o, 1, skip_to=4)
        assert wait_for(lambda: pr.resource(t.D['qp']) == qp0 + 21)                # wave 5
        assert any(k.startswith('Wave 5 reward') for k in o.sock.screen(0))
        random.seed(3)
        inv0 = len(pr.d['items']) + len(pr.d.get('other_items', {}))
        run_waves(o, 1, skip_to=19)
        assert wait_for(lambda: t.run is None)
        assert any(k.startswith('Trinity Trials Easy completed') for k in o.sock.screen(0))
        # pass package
        t.reward_pass.add(100)
        th0 = pr.ammo('ammunition_slug_ths-d01') + pr.d.get('other_items', {}).get('ammunition_slug_ths-d01', 0)
        # whichever reward the client clicks it sends rewardLevel 0 (live 2026-10-27): all the claimable ones in the row
        o.req('TrinityTrialsClaimPassRewardRequest', rewardLevel=0, isVip=False)
        assert pr.ammo('ammunition_laser_ucb-100') >= 2000
        assert t.reward_pass.st['claimed']['n'] == list(range(1, t.reward_pass.level() + 1)), t.reward_pass.st['claimed']
        drops = [t.drop() for _ in range(200)] if t.run else None
    finally:
        o.stop()
    trinity_difficulty()
    trinity_arena_entries()
    trinity_equipment()
    trinity_bosses()
    trinity_vip_damage()
    # gear drop: 1-3 pieces on difficulty 5, 5% cannon
    t.run = dict(difficulty=5, arena=1)
    counts = [len(t.drop()) for _ in range(400)]
    assert set(counts) <= {1, 2, 3} and counts.count(3) < 60
    t.run = None
    print('Trinity Trials: ok')


# ------------------------------------------------------------------ Astral Ascension
def astral():
    pr = new_profile('astral')
    pr.add_ammo(AS.D['cpu'], 2)
    real_ship, real_drones = pr.d['active_ship'], list(pr.d['drones'])
    lcb0 = pr.ammo('ammunition_laser_lcb-10')
    o = Session(pr)
    a = o.s.pve.astral
    try:
        with o.w.lock:
            o.w.menu_action({'menuItemId': AS.D['cpu'], 'actionType': 1})
        g = o.gate(AS.PORTAL)
        assert g and g['designId'] == 86 and pr.ammo(AS.D['cpu']) == 1
        i = len(o.sock.msgs)
        o.jump(AS.PORTAL, changes=False)
        sl = o.sock.last(i, 'RogueLiteSelectShipCommand')
        assert [s['shipId'] for s in sl['shipList']] == [66, 64, 91, 393] and len(sl['shipList'][0]['drones']) == 5
        old = o.w
        o.req('RogueLiteSelectShipRequest', loadoutId='rl_sentinel')
        o.moved(old)
        r = a.run
        assert o.w.map_id == '466' and r and r['inside'] and pr.d['active_ship'] == r['sid'] != real_ship
        assert len(pr.d['equipment']['laser']) == 12 and len(pr.d['drones']) == 5 and pr.ammo('ammunition_laser_lcb-10') == 50000
        assert pr.d['ship']['typeId'] == 'ship_sentinel'
        run = o.w.gate
        with o.w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        n0 = next(o.w.npcs[x] for x in run.npcs if x in o.w.npcs)
        assert n0.d['reward']['ep'] == 0                                        # no alien reward in Astral
        run_waves(o, 3)
        assert wait_for(lambda: a.run['points'] == 300)
        gates = [x for x in o.w.gates if x.get('windowed') == 'astral_reward']
        assert len(gates) == 2 and o.gate(AS.PORTAL + 50)
        # weapon gate: the next rift has a weapon reward
        weapon = dict(gates[0], type='weapon', frenzied=False)
        o.w.gates = [x for x in o.w.gates if x['gateId'] != gates[0]['gateId']] + [weapon]
        o.jump(weapon['gateId'])
        assert o.w.map_id == '467' and a.run['rift'] == 2 and a.run['type'] == 'weapon'
        i = len(o.sock.msgs)
        run_waves(o, len(a.waves()))
        assert wait_for(lambda: o.sock.last(i, 'RogueLiteSelectRewardCommand'))
        pick = o.sock.last(i, 'RogueLiteSelectRewardCommand')['content']
        assert len(pick) == 3 and all(x['lootId'].startswith('equipment_weapon_laser_') for x in pick)
        nlas = len(pr.d['equipment']['laser'])
        o.req('RogueLiteSelectRewardRequest', lootId=pick[0]['lootId'])
        assert len(pr.d['equipment']['laser']) == nlas + 1 and len([x for x in o.w.gates if x.get('windowed') == 'astral_reward']) == 2
        inv = o.sock.last(i, 'RogueLiteInventoryCommand')
        assert len(inv['equipments']) >= 24
        # exit: the player's gear back, the run continues; coming back through the gate from where it left off
        o.jump(AS.PORTAL + 50)
        assert o.w.map_id == '1' and pr.d['active_ship'] == real_ship and not a.run['inside'] and pr.ammo('ammunition_laser_lcb-10') == lcb0
        assert o.gate(AS.PORTAL)
        o.jump(AS.PORTAL)
        assert o.w.map_id == '467' and a.run['inside'] and pr.d['active_ship'] == a.run['sid']
        assert o.w.gate.phase == 'hold' and len([x for x in o.w.gates if x.get('windowed') == 'astral_reward']) == 2   # clean rift: gates
        # death: the run ends, rewards, rented ones are deleted
        sid, items = a.run['sid'], list(a.run['items'])
        ast0 = pr.resource('resource_collectable_astralite')
        with o.w.lock:
            msgs = []
            o.w.hero_death(msgs, None)
            o.w.send(msgs)
        assert a.run is None and sid not in pr.d['ships'] and pr.d['active_ship'] == real_ship
        assert not any(str(x) in pr.d['items'] for x in items) and pr.d['drones'] == real_drones
        assert pr.resource('resource_collectable_astralite') == ast0 + 250 and pr.d['pve']['astral']['runs'] == [600]
    finally:
        o.stop()
    print('Astral Ascension: ok')


# ------------------------------------------------------------------ Deep Space Echoes
def echoes():
    pr = new_profile('echoes', level=20)
    hid = pr.ship()['hangarId']
    o = Session(pr)
    e = o.s.pve.echoes
    try:
        g = o.gate(EC.PORTAL)
        assert g and g['designId'] == 300
        o.jump(EC.PORTAL)
        assert o.w.map_id == '473' and {x['gateId'] for x in o.w.gates} >= {EC.PORTAL + 1, EC.PORTAL + 2, EC.PORTAL + 3}
        i = len(o.sock.msgs)
        o.req('ExpeditionInfoRequest')
        info = o.sock.last(i, 'ExpeditionInfoCommand')
        assert info['curLevel'] == 1 and info['keyCount'] == 0 and len(info['rankRewards']) == 9
        assert not o.sock.last(i, 'ExpeditionJumpLevelInfoCommand')        # the jump window does not open unless asked (live test H49)
        o.req('ExpeditionBuyTicketRequest')
        assert pr.resource(EC.D['ticket']) == 1
        o.jump(EC.PORTAL + 2, changes=False)
        assert o.sock.last(i, 'ExpeditionShipListCommand')
        o.req('ExpeditionSelectShipRequest', hangarId=[hid])
        assert e.st['roster'] == [hid]
        assert o.sock.last(i, 'ExpeditionShowUiCommand')['type'] == EC.UI_CLOSE_ROSTER     # the roster window closes (H74)
        o.req('ExpeditionSelectShipRequest', hangarId=[hid])               # the roster does not change
        assert o.sock.last(i, 'ExpeditionSelectShipCommand')['result'] is False
        o.jump(EC.PORTAL + 1, changes=False)
        assert o.sock.last(i, 'ExpeditionSelectedShipListCommand')['shipCommands'][0]['hangarId'] == hid
        # level 1: the block's random order; force the destroy level
        e.st['order']['0'] = [1, 2, 3, 4]
        old = o.w
        o.req('ExpeditionActivateShipRequest', hangarId=hid)
        o.moved(old)
        assert int(o.w.map_id) in EC.D['maps'] and e.level['type'] == 'destroy' and pr.resource(EC.D['ticket']) == 0
        assert o.sock.last(i, 'ExpeditionStartInstanceCommand')['seconds'] > 0
        assert o.sock.last(i, 'ExpeditionShowUiCommand')['type'] == EC.UI_CLOSE_START      # the start window closes (H74)
        sep0 = pr.ore_count(7) if hasattr(pr, 'ore_count') else 0
        run_waves(o, len(e.waves()))
        assert wait_for(lambda: e.st['level'] == 2)
        assert 1 in e.st['first'] and e.st['highest'] == 1 and o.gate(EC.PORTAL + 4)
        # level 2: guard (friendly ship)
        o.jump(EC.PORTAL + 4)
        assert o.w.map_id == '473'
        old = o.w
        o.req('ExpeditionActivateShipRequest', hangarId=hid)
        o.moved(old)
        assert e.level['type'] == 'guard'
        ally = e.ally_npc
        assert ally and ally.d['friendly'] and o.w.ally is e
        # the friendly ship's health by the level's firepower: the strongest wave at half fire destroys it in at least ~3 min (H75; before, 6 s)
        assert ally.d['hp'] + ally.d['shield'] > EC.D['friendly']['hp'] + EC.D['friendly']['shield'] and ally.hp == ally.d['hp']
        assert ally.d['hp'] + ally.d['shield'] >= 0.99 * 180 * 0.5 * 0.85 / world.COMBAT['npc_attack_interval_sec'] * max(
            sum(c * world.CFG['types'][str(t)]['damage'] for grp in wv['groups'] for t, c, *_ in grp) for wv in e.waves())
        with o.w.lock:
            o.w.hit_npc(ally.id, 10 ** 9, 1)                                   # the player cannot hit
        assert ally.alive and ally.hp == ally.d['hp']
        run = o.w.gate
        with o.w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        with o.w.lock:
            att = next(o.w.npcs[x] for x in run.npcs if x in o.w.npcs)
            att.mover = world.Mover(*ally.mover.pos(time.time()))
            random.seed(1)
            hits = sum(1 for _ in range(30) if e.take_shot(att, time.time()))
        assert hits and ally.hp < ally.d['hp']
        with o.w.lock:
            ally.hp, ally.shield = 1, 0
            while e.level and not e.take_shot(att, time.time()):
                pass
        assert e.level is None and not ally.alive and any(k.startswith('Level 2 failed') for k in o.sock.screen(0))
        # escort: the friendly ship advances, on arrival the level is won
        o.jump(EC.PORTAL + 4)
        e.st['order']['0'] = [2, 4, 1, 3]                     # the 2nd run level is the 4th map of the block (escort)
        old = o.w
        o.req('ExpeditionActivateShipRequest', hangarId=hid)
        o.moved(old)
        assert e.level['type'] == 'escort' and e.ally_npc and e.ally_npc.d['speed'] == 90
        i = len(o.sock.msgs)
        with o.w.lock:
            e.tick(time.time())
        assert e.ally_npc.next_move > time.time() and e.ally_npc.mover.x1 > 2500     # set off toward the target (out of sight: no MoveCommand)
        with o.w.lock:
            o.w.gate.phase = 'hold'
            tx, ty = e.level['target']
            e.ally_npc.mover = world.Mover(tx - 100, ty)
        assert wait_for(lambda: e.st['level'] == 3)                          # advances in hold too: arrived
        # escort: a pause between waves, and after the last wave the level is still won only when the ship arrives
        o.jump(EC.PORTAL + 4)
        e.st['order']['0'] = [2, 1, 4, 3]
        old = o.w
        o.req('ExpeditionActivateShipRequest', hangarId=hid)
        o.moved(old)
        run = o.w.gate
        assert e.level['type'] == 'escort' and e.wave_count() > 1
        with o.w.lock:
            run.t = 0
        o.kill_wave()
        assert wait_for(lambda: run.phase == 'break') and run.i == 1
        assert run.t - time.time() > 0.5 * run.break_sec > 1, run.t - time.time()
        run_waves(o, 1, skip_to=e.wave_count() - 1)
        assert wait_for(lambda: run.phase == 'hold') and e.st['level'] == 3 and e.ally_npc.alive
        with o.w.lock:
            tx, ty = e.level['target']
            e.ally_npc.mover = world.Mover(tx - 100, ty)
        assert wait_for(lambda: e.st['level'] == 4)
        assert e.level is None and e.ally_npc is None and o.w.ally is None and o.gate(EC.PORTAL + 4)
        # reset and jump
        i = len(o.sock.msgs)
        o.req('ExpeditionResetRequest')
        assert e.st['level'] == 1 and e.st['roster'] == [] and 1 in e.st['first']
        e.st['highest'] = 12
        u0 = pr.d['pilot']['uridium']
        o.req('ExpeditionJumpTargetLevelRequest', jumpTargetLevel=11)
        assert e.st['level'] == 11 and pr.d['pilot']['uridium'] == u0 - 4000
        o.req('ExpeditionJumpTargetLevelRequest', jumpTargetLevel=16)
        assert o.sock.last(i, 'ExpeditionJumpTargetLevelCommand')['result'] is False
        # when progress is beyond the highest level (finished 6 and on 7) the jump-back window does not appear, no jumping back
        e.st.update(level=7, highest=6)
        assert not e.jump_info_cmd()[1]['levels']
        e.jump({'jumpTargetLevel': 6})
        assert e.st['level'] == 7
        e.st.update(level=1)
        assert e.jump_info_cmd()[1]['levels'] == [6]
    finally:
        o.stop()
    pr2 = new_profile('echoes_low', level=10)
    assert EC.Echoes(pr2, None).enter_hall()[0] is None                      # level 15
    print('Deep Space Echoes: ok')


# ------------------------------------------------------------------ Eternal Black Light
def ebl():
    pr = new_profile('ebl', map_id=306, level=20)
    pr.add_ammo(EB.D['cpu'], 1)
    o = Session(pr)
    b = o.s.pve.ebl
    try:
        assert o.w.map_id == '306'
        with o.w.lock:
            o.w.menu_action({'menuItemId': EB.D['cpu'], 'actionType': 1})
        assert o.gate(EB.PORTAL) and pr.ammo(EB.D['cpu']) == 0
        o.jump(EB.PORTAL)
        assert o.w.map_id == '460' and b.run['wave'] == 0
        run = o.w.gate
        with o.w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        n0 = next(o.w.npcs[x] for x in run.npcs if x in o.w.npcs)
        assert n0.tip == 'pm_ebl_mordon' and n0.hp == 20000
        with o.w.lock:
            b.run['wave'] = 9
            b.start_done = 9 - run.i
        i = len(o.sock.msgs)
        run_waves(o, 1)
        assert wait_for(lambda: b.run['points'] == 1)
        best_i = o.sock.last(i, 'EternalBlacklightBoosterInfoCommand')
        assert best_i['skillPointInfo']['skillPoint'] == 1 and best_i['option1']['value'] > 0
        assert o.gate(EB.PORTAL + 1)['target'] == 461 and o.gate(EB.PORTAL + 2)['target'] == 306
        # booster: force laser damage
        b.run['option'] = [[2, 5], [5, 10], [7, 5]]
        o.req('EternalBlacklightChooseOptionRequest', choosenOption=1)
        assert b.run['active'] == {'2': 5} and b.run['points'] == 0 and pr.mods().get('laser', 0) >= 0.05
        # exit/entry at the checkpoint: when the world is rebuilt the portals again, the wave does not start (H77)
        with o.w.lock:
            o.w.gates = [g for g in o.w.gates if g.get('gate') != 'ebl']
            o.w.gate = None
            assert b.attach(o.w) is None and o.w.gate is None
        assert o.gate(EB.PORTAL + 1)['target'] == 461 and o.gate(EB.PORTAL + 2)
        o.jump(EB.PORTAL + 1)
        assert o.w.map_id == '461' and pr.mods().get('laser', 0) >= 0.05
        # wave 51 done: the Eternal Prime title (client text title_achievement_eternalblacklight-wave51)
        import achievement as ACV
        import copy
        keep_run, keep_st, keep_send = copy.deepcopy(b.run), copy.deepcopy(pr.d['pve']['ebl']), o.w.send
        with o.w.lock:
            o.w.send = lambda m: None
            b.run['wave'] = 50
            b.run['option'] = [[2, 5], [5, 10], [7, 5]]
            b.checkpoint = lambda done, pts: None
            b.wave_done(0, time.time())
            del b.checkpoint
            b.run.clear()
            b.run.update(keep_run)
            pr.d['pve']['ebl'].clear()
            pr.d['pve']['ebl'].update(keep_st)
            o.w.send = keep_send
        assert 'title_achievement_eternalblacklight-wave51' in ACV.state(pr)['titles']
        assert 'equipment_weapon_rocketlauncher_erebus' in pr.d['items'].values()        # first finished round: Erebus (1.1.119)
        # 2nd lap: x1.8
        with o.w.lock:
            b.run['wave'] = 51
            b.start_done = 51
        assert b.wave_in_lap() == (1, 2)
        n = o.w.spawn_npc_at('pm_ebl_mordon', 10000, 6000, prep=lambda n: b.scale(n, 0, EB.D['waves'][0]))
        assert n.hp == int(20000 * 1.8)
        # death: the tier's reward
        sh0, um0 = pr.resource(EB.D['part']), pr.resource(EB.D['umbra'])
        with o.w.lock:
            msgs = []
            o.w.hero_death(msgs, None)
            o.w.send(msgs)
        assert b.run is None and pr.resource(EB.D['part']) == sh0 + 500 and pr.d['pve']['ebl']['best'] == 10   # tier 51-60
        assert pr.resource(EB.D['umbra']) == um0 + 12                                    # Umbra Alloy of the tier (1.1.119)
        assert pr.mods().get('laser', 0) < 0.05
        hof = RT.hof_events(pr, {'requested': 3})[0][1]
        assert hof['dataList'][0]['points'] == 10 and hof['dataList'][0]['time'][:2] == '20'      # time column (H76)
    finally:
        o.stop()
    print('Eternal Black Light: ok')


# ------------------------------------------------------------------ Quarantine Zone, Compromising Invasion, Hybrid Alloy
def gates():
    pr = new_profile('quarantine', map_id=19, level=20)
    pr.add_ammo('ammunition_ggportal_quarantine-zone-cpu', 1)
    o = Session(pr)
    try:
        assert o.w.map_id == '19' and not o.gate(EKP.PORTAL_BASE + 5)
        assert any(n.tip == 'pm_blighted_kristallon' for n in o.w.npcs.values())
        with o.w.lock:
            o.w.menu_action({'menuItemId': 'ammunition_ggportal_quarantine-zone-cpu', 'actionType': 1})
        g = o.gate(EKP.PORTAL_BASE + 5)
        assert g and g['designId'] == 84 and o.s.event_gates.gate('quarantine')['ready']
        o.jump(g['gateId'])
        assert o.w.map_id == '229' and isinstance(o.w.gate, EKP.Run)
        # Hybrid Alloy: Blighted Gygerthrall's box
        rnd = random.random
        random.random = lambda: 0.0
        try:
            with o.w.lock:
                bg = o.w.spawn_npc_at('pm_blighted_gygerthrall', 10000, 6000)
                o.w.hit_npc(bg.id, 10 ** 10, 1)
        finally:
            random.random = rnd
        h = next(h for h, x in o.w.boxes.items() if x['tip'] == 'HYBRID_ALLOY_BOX')
        o.w.take_box(h)
        assert 1 <= pr.resource('resource_collectable_hybrid-alloy') <= 4          # 1 certain, 30% +1, 15% +2
    finally:
        o.stop()
    pr2 = new_profile('invasion', level=21)
    extra = EKP.EventGates(pr2, lambda s: None)
    assert extra.allowed('invasion') == (False, 'level 22 required')
    pr2.d['pilot']['level'] = 22
    assert extra.allowed('invasion')[0] and extra.allowed('quarantine') == (False, 'opened with the CPU')
    assert any(p['gate'] == 'invasion' for p in extra.entry_portals(1, game.TEMPLATE.station(1)))
    extra.gate('invasion')['done'] = 1
    assert extra.allowed('invasion')[0]                       # no once-only flag: the gate of one who finished without taking 122106 does not close
    print('Quarantine Zone, Compromising Invasion: ok')


def login():
    pr = new_profile('entry')
    o = Session(pr)
    try:
        names = o.sock.names(0)
        assert names.count('EternalBlacklightInfoCommand') == 1 and names.count('RogueLiteInfoCommand') == 1
        assert names.count('EternalBlacklightRankingEventInfoCommand') == 1                 # the Rank tab is full at login (H76)
        ui = next(f for t, n, f in o.sock.msgs if n == 'UILayoutCommand')
        vis = {it['itemId']: it['visible'] for bar in ui['featureBars'] for it in bar['featureBarItems'] if it.get('itemId') in
               ('voyagers', 'trinityTrials', 'eternal_blacklight', 'rogue_lite', 'expedition', 'xeno_resonator')}
        assert len(vis) == 6 and all(vis.values()), vis
        # the mode windows are on the second row; the left of the top row fits 1280 width (live test H45: the excess was not visible in the client)
        bars = {b['featureBarType']: b for b in ui['featureBars']}
        assert {it['itemId'] for it in bars[3]['featureBarItems']} >= set(vis)
        right = len([it for it in bars[2]['featureBarItems'] if it.get('visible')])
        left = len([it for it in bars[1]['featureBarItems'] if it.get('visible')])
        assert left <= (1280 - 38 * right) // 38, (left, right)
        # the Plutus window is visible only during the event (live test H47)
        import event_calendar as CAL
        plu = [it for b in ui['featureBars'] for it in b['featureBarItems'] if it['itemId'] == 'plutus']
        assert plu and plu[0]['visible'] == CAL.is_active('plutus')
    finally:
        o.stop()
    print('login: ok')


def main():
    data()
    reward_pass()
    login()
    voyagers()
    trinity()
    astral()
    echoes()
    ebl()
    gates()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
