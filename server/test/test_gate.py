"""Galaxy Gates test (no client, session level), on 2-1:
- builder: info (template in the record, parts/multiplier/energy/uridium from the profile), spin (free energy first, then 100 U), insufficient
  uridium, result rows, part list, spinning stops when the gate is built, no spin on a built gate;
- preparation: SetupGateCommand (5 lives, 5,000 U), the gate portal next to the base on 2-1 (design 2), buying a life (the price doubles);
- gate: jumping through the portal (map 51), entry wait, sub-waves (5 Streuner x4), when a wave ends GateWaveUpdateCommand and the exit
  portal, rewards and GateCompleteCommand on the last wave, the gate resets (the 1 part in the reward stays), return home through the exit portal;
- screen messages (MessageCommand): entry, countdown, wave started (the client's "%NAME% - Wave %WAVE%" text), group finished,
  aliens left, wave over ("Attack wave 1 survived!"), last wave, completion (the client's log_msg_gg_completed_alpha text);
- death: losing a life in the gate (GateLifeLostCommand), only a free repair at the base on the death screen; when the lives run out the gate disappears;
- free energy from a bonus box.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_gate.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_gate_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # not testing the jump delay: instead of the 3.05 s in the record (like test_portal)
import galaxy_gates as GT             # noqa: E402
import settings as SET             # noqa: E402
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

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def legacy(self, i, prefix):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule' and f['message'].startswith(prefix)]

    def screen(self, i, big=None):
        """Screen messages: (big or not, text or key, {placeholder: value})."""
        out = []
        for t, n, f in self.msgs[i:]:
            if n == 'MessageCommand':
                m = f['messageModule']['message']
                reps = {r['wildcard']: r['replacement'] for r in m['wildCardReplacements']}
                if big is None or (f['displayStyle'] == 0) == big:
                    out.append((f['displayStyle'] == 0, m['baseKey'], reps))
        return out


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    SET._state['d'] = {'gate_bonus_count': 0}     # timed gate bonus off: the selection depends on the day, so expect the same rewards every day
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(uridium=50000, credits=1000000, factionId=2)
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
    spin = lambda n, gid=1, mult=False: req('GalaxyGateBuilderMultiEnergyRequest', spinAmount=n, useMultiplier=mult, gateId=gid)
    try:
        # ------------------------------------------------ builder
        i = len(sock.msgs)
        req('GalaxyGateBuilderInfoRequest')
        info = sock.first(i, 'GalaxyGateBuilderInfoCommand')
        gates = {g['id']: g for g in info['gates']}
        assert gates[1]['mode'] == 'alpha' and gates[1]['currPart'] == 0 and gates[1]['livesLeft'] == -1
        assert {2, 3, 4, 12} <= set(gates) and info['money'] == 50000 and info['samples'] == 0
        assert info['energy_cost'] in (95, 80) and info['spinAmounts'] == [1, 5, 10, 100]     # premium -5%, weekend -15%
        price = info['energy_cost']
        # free energy first: 3 free + 2 x price
        qp.d['energy'] = 3
        i = len(sock.msgs)
        spin(5)
        me = sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')
        assert me['errorCode'] == 0 and me['samples'] == 0 and me['money'] == 50000 - 2 * price, me
        assert sum(it.get('spins', 1) for it in me['items']) == 5, me['items']
        for it in me['items']:
            assert it['_'] == {1: 'GalaxyGateBuilderBatteryItemModule', 6: 'GalaxyGateBuilderPartItemModule'}.get(it['type'], 'GalaxyGateBuilderLootItemModule'), it
            assert it['type'] in (GT.BATTERY, GT.ROCKET, GT.MINE, GT.ORE, GT.VOUCHER, GT.PART, GT.HITPOINTS, GT.LOGFILE), it
        # insufficient uridium
        pr.d['pilot']['uridium'] = 50
        i = len(sock.msgs)
        spin(10)
        assert sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')['errorCode'] == GT.ERR_MONEY
        # spin until the gate is built (it stops once built, the remaining energy is not spent)
        pr.d['pilot']['uridium'] = 10 ** 8
        ammo0 = pr.ammo('ammunition_laser_mcb-25') + pr.ammo('ammunition_laser_mcb-50')
        n, seen = 0, {}
        while not qp.built('alpha'):
            u0 = pr.d['pilot']['uridium']
            i = len(sock.msgs)
            spin(100)
            me = sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')
            for it in me['items']:
                if it['type'] == GT.PART:
                    seen[it['gate_id']] = it['current']
            spent = u0 - pr.d['pilot']['uridium']
            used = spent // price
            assert spent == used * price and 0 < used <= 100
            assert sum(it.get('spins', 1) for it in me['items']) >= used     # parts with the multiplier: several part rows in one spin
            n += used
            assert n < 5000
        assert len(qp.gate('alpha')['parts']) == 34 and me['gatePartIds'] == list(range(1, 35))
        assert pr.ammo('ammunition_laser_mcb-25') + pr.ammo('ammunition_laser_mcb-50') > ammo0
        assert qp.d['multiplier'] <= 5
        # shared ABG spin (user report 2026-10-24): parts from Alpha's spin also go to Beta and Gamma, into their own progress
        assert set(seen) == {1, 2, 3}, seen
        assert all(seen[GT.GATES[k]['uid']] == len(qp.gate(k)['parts']) for k in ('beta', 'gamma')), seen
        with pr.lock:
            for k in ('beta', 'gamma'):
                qp.gate(k)['parts'] = []
        # a spin on a built gate too (user report: "An unidentified error"): all the energy is spent, the parts are duplicates
        u0 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        spin(100)
        me = sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')
        parts = [it for it in me['items'] if it['type'] == GT.PART]
        # (a part falling to Beta/Gamma with the multiplier is several rows)
        assert me['errorCode'] == 0 and sum(it.get('spins', 1) for it in me['items']) >= 100 and u0 - pr.d['pilot']['uridium'] == 100 * price
        assert all(it['duplicate'] and it['current'] == 34 and it['state'] == GT.FINISHED for it in parts if it['gate_id'] == 1), parts
        assert all(it['current'] <= len(qp.gate(GT.BY_ID[it['gate_id']])['parts']) for it in parts if it['gate_id'] != 1), parts
        assert len(qp.gate('alpha')['parts']) == 34 and parts                    # the chance of no part in 100 spins is ~1e-6
        i = len(sock.msgs)
        req('GalaxyGateBuilderGetGatePartsRequest', gateId=1)
        assert sock.first(i, 'GalaxyGateBuilderGetGatePartsCommand')['gatePartIds'] == list(range(1, 35))
        # when the window is reopened: the client has the same info (the spin's reply carried the build), if FINISHED were sent again the "ALPHA gate
        # completed" notification appeared on every open (live round 2) -> no reply; when the info changes it is sent again
        req('GalaxyGateBuilderInfoRequest')
        assert sock.first(i, 'GalaxyGateBuilderInfoCommand') is None
        qp.d['energy'] += 1
        req('GalaxyGateBuilderInfoRequest')
        a = next(g for g in sock.last(i, 'GalaxyGateBuilderInfoCommand')['gates'] if g['id'] == 1)
        assert a['currPart'] == 34 and a['state'] == GT.FINISHED                  # built, not prepared: "Prepare jump"
        i = len(sock.msgs)
        req('GalaxyGateBuilderInfoRequest')
        assert sock.first(i, 'GalaxyGateBuilderInfoCommand') is None

        # ------------------------------------------------ preparation and lives
        w = s.world
        i = len(sock.msgs)
        req('GalaxyGateBuilderSetupGateRequest', gateId=1)
        sg = sock.first(i, 'GalaxyGateBuilderSetupGateCommand')
        assert sg == {'livesLeft': 5, 'lifePrice': 5000, 'id': 1, 'errorCode': 0}, sg
        world.sync()                     # the portal goes out with the loop step that was running (send batching)
        jc = sock.first(i, 'JumpgateCreateCommand')
        assert jc and jc['designId'] == 2 and jc['gateId'] == GT.PORTAL_BASE + 1, (jc, [m for m in sock.msgs[i:]][:12])
        assert ((jc['x'] - st['posX']) ** 2 + (jc['y'] - st['posY']) ** 2) ** 0.5 > 1500        # next to the base
        u0 = pr.d['pilot']['uridium']
        i = len(sock.msgs)
        req('GalaxyGateBuilderBuyLifeRequest', gateId=1)
        bl = sock.first(i, 'GalaxyGateBuilderBuyLifeCommand')
        assert bl['livesLeft'] == 6 and bl['lifePrice'] == 10000 and pr.d['pilot']['uridium'] == u0 - 5000
        j = len(sock.msgs)
        req('GalaxyGateBuilderSetupGateRequest', gateId=2)                                     # Beta is not built
        # the client ignores errorCode (HandlePrepareJumpComplete: parts 0, "jump created"): the real gate state instead (audit S5)
        assert sock.first(j, 'GalaxyGateBuilderSetupGateCommand') is None and sock.first(j, 'GalaxyGateBuilderInfoCommand')
        # a prepared gate is "in progress" in the window: so the client does not show the "construction finished" notification on every open; spins likewise
        i = len(sock.msgs)
        req('GalaxyGateBuilderInfoRequest')
        a = next(g for g in sock.last(i, 'GalaxyGateBuilderInfoCommand')['gates'] if g['id'] == 1)
        # real record: in the played Zeta currPart is 0 (on a ready gate the parts of the next gate; report 2026-10-27)
        assert a['currPart'] == 0 and a['state'] == GT.IN_PROGRESS and a['livesLeft'] == 6
        qp.d['energy'] = 10
        i = len(sock.msgs)
        spin(10)
        me = sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')
        assert me['errorCode'] == 0 and me['samples'] == 0 and len(qp.gate('alpha')['parts']) == 34
        assert all(it['state'] == GT.IN_PROGRESS for it in me['items'] if it['type'] == GT.PART)
        nxt = {k: list(qp.gate(k).get('next', [])) for k in ('alpha', 'beta', 'gamma')}
        cur = [it['current'] for it in me['items'] if it['type'] == GT.PART and it['gate_id'] == 1]    # the count at the moment of the spin
        assert cur == sorted(cur) and (cur[-1] if cur else 0) == len(nxt['alpha']), (cur, nxt['alpha'])
        qp.gate('alpha')['next'] = [1, 2, 3]                       # when the gate ends the next parts are in the new gate
        assert GT.fresh(GT.GATES['alpha'], qp.gate('alpha'))['parts'] == [1, 2, 3]
        qp.gate('alpha')['next'] = nxt['alpha']

        # ------------------------------------------------ jumping into the gate
        def jump_through(gid):
            g = next(x for x in s.world.gates if x['gateId'] == gid)
            with s.world.lock:
                s.world.hero = world.Mover(g['x'], g['y'])
                s.world.check_gates(time.time())
            req('JumpRequest')
            assert wait_for(lambda: s.map_pending, 6), 'the jump did not happen'
            s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)

        i0 = len(sock.msgs)
        jump_through(GT.PORTAL_BASE + 1)
        w = s.world
        assert (False, 'Galaxy Gate Alpha: 10 attack waves.', {}) in sock.screen(i0), sock.screen(i0)
        assert not sock.legacy(i0, '0|A|STM|lifes_left')                       # lives at the start of the wave (after the countdown)
        # countdown: before the wave, at the countdown seconds of data/gates.json, once per second (the real game's "-=- 5 -=-" format)
        with w.lock:
            i = len(sock.msgs)
            run = w.gate
            run.t = time.time() + 4.5
            run.countdown(time.time())
            run.countdown(time.time())
        assert [x[1] for x in sock.screen(i)] == ['-=- 5 -=-']
        assert pr.d['position']['mapId'] == 51 and w.map_id == '51' and w.gate and w.gate.phase == 'intro'
        assert (pr.d['position']['x'], pr.d['position']['y']) == (10500, 6550)
        run = w.gate
        # wave I: 40 Streuner (4 groups x 10)
        i = len(sock.msgs)
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        assert sock.first(i, 'GalaxyGateBuilderGateWaveUpdateCommand') == {'gateId': 1, 'currWave': 0}
        assert '0|A|STM|atk_wave_started|%COUNT%|1' in sock.legacy(i, '0|A|STM|')
        # end of the countdown, remaining lives, the wave's name (the user's real game footage: "-=- 0 -=-", "{5} lives left", "Map Alpha - Wave 5")
        texts = [m[1] for m in sock.screen(i, big=False)]
        assert texts.index('-=- 0 -=-') < texts.index('Map Alpha - Wave 1'), texts
        assert sock.legacy(i, '0|A|STM|lifes_left') == ['0|A|STM|lifes_left|%!|6']           # E9: the client's "%! lives left" text

        def alive():
            return [w.npcs[x] for x in run.npcs if x in w.npcs]

        def kill_all(ns):
            with w.lock:
                for x in ns:
                    w.hit_npc(x.id, 10 ** 6, 1)

        def flush():                       # all the queued ones now
            with w.lock:
                while run.queue:
                    run.due = 0
                    run.trickle(time.time())

        # they spawn one by one, far away, 1-2 s apart (user report 2026-10-28: a ring spawn all at once caused crowding and stuck aliens)
        assert len(run.groups) == 4 and len(alive()) == 1 and len(run.queue) == 39, (len(alive()), len(run.queue))
        assert 0 < run.due - time.time() <= 2                                   # 1-2 s later (the time elapsed since the wave start is deducted)
        ns = alive()
        assert all(x.gate and x.hunt and x.d['hp'] == 800 and x.d['aggressive'] and x.model == '84' for x in ns)
        hx, hy = w.hero_pos()
        for _ in range(5):
            with w.lock:
                run.due = 0
            n0 = len(alive())
            assert wait_for(lambda: len(alive()) == n0 + 1)
        ds = [math.hypot(px - hx, py - hy) for px, py in (x.mover.pos(time.time()) for x in alive())]
        assert all(1400 <= d <= 2100 for d in ds), ds                 # far away (spawns at 1500-2000; may have walked a little under load)
        for _ in range(50):
            x, y = GT.far_spot(hx, hy, w.map_w, w.map_h)
            assert 1500 <= math.hypot(x - hx, y - hy) <= 2000
        x, y = GT.far_spot(400, 400, w.map_w, w.map_h)                                     # in a corner: towards the inside of the map
        assert math.hypot(x - 400, y - 400) >= 1500 and 300 <= x <= w.map_w - 300 and 300 <= y <= w.map_h - 300
        ns = alive()
        # a wave alien does not give up the chase (user report 2026-10-22: in the gate the aliens went far away, off the map)
        with w.lock:
            x, (hx, hy) = ns[0], w.hero_pos()
            assert all(n.hunt for n in ns)
            x.mover, x.next_think = world.Mover(hx + 6000, hy), 0
            w.think(x, time.time())
            assert x.engaged and not x.flee and abs(x.mover.x1 - hx) + abs(x.mover.y1 - hy) < 900, (x.mover.x1, x.mover.y1)
            w.hero_dead, x.next_think = True, 0
            w.think(x, time.time())
            assert not x.engaged and not x.flee                       # the player is dead: it waits, does not flee
            to, x.next_think = (x.mover.x1, x.mover.y1), 0
            w.think(x, time.time())
            assert (x.mover.x1, x.mover.y1) == to                    # it does not wander off either
            w.hero_dead = False
            w.think(x, time.time())
            assert x.engaged                                           # when revived it chases again
            w.hero, x.next_think = world.Mover(-800, hy), 0            # the player is off the map (radiation)
            w.think(x, time.time())
            assert 300 <= x.mover.x1 <= w.map_w - 300 and 300 <= x.mover.y1 <= w.map_h - 300, (x.mover.x1, x.mover.y1)
            w.hero = world.Mover(hx, hy)
        # even if the spawned ones die early the queued ones come; the wave ends only when all have spawned and died
        kill_all(alive())
        time.sleep(0.3)
        assert run.phase == 'fight' and run.queue and not any(x['gateId'] == GT.PORTAL_BASE + 101 for x in w.gates)
        # the window's counter: a group whose aliens have all spawned and died is counted
        j = len(sock.msgs)
        flush()
        assert len(run.queue) == 0 and len(alive()) == 34
        with w.lock:
            g0 = [w.npcs[x] for x in run.groups[0] if x in w.npcs]
        kill_all(g0)
        assert wait_for(lambda: sock.last(j, 'GalaxyGateBuilderGateWaveUpdateCommand') == {'gateId': 1, 'currWave': 1})
        ns = alive()
        kill_all(ns[:-3])
        assert wait_for(lambda: 'Aliens left in this wave: 3' in [m[1] for m in sock.screen(j)])
        assert run.phase == 'fight' and not any(x['gateId'] == GT.PORTAL_BASE + 101 for x in w.gates)   # no portal while aliens remain
        kill_all(ns[-3:])
        assert wait_for(lambda: run.phase == 'move')
        big = [m[1] for m in sock.screen(i, big=True)]
        assert 'Attack wave 1 survived!' in big, big
        assert any(m[1].startswith('Two portals are open in the center of the map') for m in sock.screen(i, big=False))
        assert qp.gate('alpha')['wave'] == 1
        wu = sock.last(i, 'GalaxyGateBuilderGateWaveUpdateCommand')
        assert wu == {'gateId': 1, 'currWave': 4}                        # sub-wave unit (client: Alpha 40)
        # wave over: two portals in the center (user report 2026-10-24: there was only the way home), the left one to the next wave
        jc = {m['gateId']: m for m in sock.all(i, 'JumpgateCreateCommand')}
        nx, ex = jc[GT.PORTAL_BASE + 101], jc[GT.PORTAL_BASE + 51]
        assert nx['designId'] == GT.GATES['alpha']['portal'] and (nx['x'], nx['y']) == (9800, 6550), nx
        assert ex['designId'] == 1 and (ex['x'], ex['y']) == (11200, 6550), ex
        gs = {g['gateId']: g for g in w.gates}
        assert gs[GT.PORTAL_BASE + 101]['target'] == 51 and gs[GT.PORTAL_BASE + 51]['target'] == 5
        time.sleep(0.3)
        assert not any(x.gate for x in w.npcs.values())                                       # gate NPCs do not respawn
        with w.lock:
            run.t = 0
        time.sleep(0.3)
        assert run.phase == 'move' and not run.npcs                                          # the wave does not start by itself
        # the left portal: same map, wave II with a countdown
        i = len(sock.msgs)
        jump_through(GT.PORTAL_BASE + 101)
        w = s.world
        assert w.map_id == '51' and w.gate is not run and w.gate.phase == 'intro'
        assert (pr.d['position']['x'], pr.d['position']['y']) == (10500, 6550)
        assert 'Welcome back! The gate continues from wave 2/10.' in [m[1] for m in sock.screen(i)], sock.screen(i)
        run = w.gate
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        assert all(w.npcs[x].d['hp'] == 2000 for x in run.npcs if x in w.npcs)               # Lordakia (gate values)
        # skip to the last wave: rewards and completion
        with w.lock:
            for x in list(run.npcs):
                if x in w.npcs:
                    w.hit_npc(x, 10 ** 6, 1)
            qp.gate('alpha')['wave'] = 9
            run.sub, run.phase, run.t = 0, 'break', time.time() + 600     # go to the last wave via the break (start messages)
            run.npcs.clear()
        ep0, ucb0, xen0, free0 = pr.d['pilot']['ep'], pr.ammo('ammunition_laser_ucb-100'), pr.ore_count(3), pr.cargo_free()
        i = len(sock.msgs)
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight')
        flush()
        with w.lock:
            for x in [x for x in run.npcs if x in w.npcs]:
                assert w.npcs[x].model == '81'                                              # Protegit
                w.hit_npc(x, 10 ** 6, 1)
        assert wait_for(lambda: run.phase == 'done')
        gc = sock.first(i, 'GalaxyGateBuilderGateCompleteCommand')
        # completion gives one part; the Alpha parts dropped by the aliens killed during the run also count for the next gate (player report 2026-10-27)
        assert gc == {'gateId': 1, 'currPart': len(qp.gate('alpha')['parts'])} and gc['currPart'] >= 1, gc
        big = [m[1] for m in sock.screen(i, big=True)]
        assert 'log_msg_gg_completed_alpha' in big and 'Attack wave 10 survived!' not in big, big      # one big notification: the completion
        small = [m[1] for m in sock.screen(i, big=False)]
        assert 'Attack wave 10 survived!' in small and 'Alpha Gate completed! You will be sent home in 5 seconds.' in small, small
        assert 'Final wave! Destroy all aliens to complete the gate.' in [m[1] for m in sock.screen(i, big=False)]
        decision = [(m[1], m[2]['%COUNT%']) for m in sock.screen(i, big=False) if m[1].startswith('log_msg_gg_reward_kronos_part_')]
        assert decision in ([('log_msg_gg_reward_kronos_part_s', '1')], [('log_msg_gg_reward_kronos_part_p', '2')]), decision   # E9: Kronos part
        assert pr.d['pilot']['ep'] >= ep0 + 4000000 and pr.ammo('ammunition_laser_ucb-100') == ucb0 + 20000
        assert pr.ore_count(3) == xen0 + 200 and pr.cargo_free() == free0                       # Xenomit does not take up cargo space
        G = qp.gate('alpha')
        assert not G['ready'] and G['wave'] == 0 and len(G['parts']) == gc['currPart'] and G['done'] == 1
        # gate rings bit mask (user report 2026-10-25: after Gamma Alpha's ring, after Alpha only Beta's ring appeared):
        # bit 0-3 Alpha..Delta, 4-5 Epsilon/Zeta, 6 Kronos; a second completion does not change the ring
        assert GT.rings(pr) == 1 and pr.ship_init()['galaxyGatesDone'] == 1
        with w.lock:
            qp.gate('gamma')['done'] = 1
        assert GT.rings(pr) == 1 | 4 and pr.ship_init()['galaxyGatesDone'] == 5
        G['done'] = 2
        assert GT.rings(pr) == 5
        with w.lock:
            for k in ('beta', 'delta', 'epsilon', 'zeta', 'kronos', 'kappa', 'hades'):
                qp.gate(k)['done'] = 1
        assert GT.rings(pr) == 127                                         # seven: the crown (Kappa, Hades have no ring)
        with w.lock:
            for k in ('beta', 'gamma', 'delta', 'epsilon', 'zeta', 'kronos', 'kappa', 'hades'):
                qp.gate(k)['done'] = 0
            G['done'] = 1
        # home through the exit portal
        jump_through(GT.PORTAL_BASE + 51)
        w = s.world
        assert pr.d['position']['mapId'] == 5 and not w.gate
        assert (pr.d['position']['x'], pr.d['position']['y']) == (st['posX'], st['posY'])            # report #11: going home goes to the station, not the center
        assert not any(x['gateId'] == GT.PORTAL_BASE + 1 for x in w.gates)                     # no ready gate: no portal in X-1

        # ------------------------------------------------ death and losing a life (Beta)
        with s.world.lock:
            qp.gate('beta').update(parts=list(range(1, 49)))
        req('GalaxyGateBuilderSetupGateRequest', gateId=2)
        assert any(x['gateId'] == GT.PORTAL_BASE + 2 and x['designId'] == 3 for x in s.world.gates)
        qp.gate('beta')['hp'] = 2
        jump_through(GT.PORTAL_BASE + 2)
        w = s.world
        assert w.map_id == '52' and w.gate.key == 'beta'
        i = len(sock.msgs)
        with w.lock:
            msgs = []
            w.hero_death(msgs, None)
            w.send(msgs)
        assert sock.first(i, 'GalaxyGateBuilderGateLifeLostCommand') == {'gateId': 2, 'livesLeft': 1}
        ks = sock.first(i, 'KillScreenPostCommand')
        assert [o['repairType']['repairTypeValue'] for o in ks['options']] == [world.REPAIR_BASE]
        assert ks['options'][0]['price']['amount'] == 0
        assert ks['options'][0]['descriptionKey']['baseKey'] == 'desc_killscreen_free_repair_cause_galaxygate_lives'
        req('KillScreenRepairRequest', selection={'_': 'KillScreenOptionTypeModule', 'repairTypeValue': world.REPAIR_BASE})
        assert wait_for(lambda: s.map_pending, 3)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert pr.d['position']['mapId'] == 5 and qp.gate('beta')['ready'] and qp.gate('beta')['hp'] == 1
        assert any(x['gateId'] == GT.PORTAL_BASE + 2 for x in s.world.gates)                   # the gate is kept
        jump_through(GT.PORTAL_BASE + 2)
        w = s.world
        with w.lock:
            msgs = []
            w.hero_death(msgs, None)
            w.send(msgs)
        assert not qp.gate('beta')['ready'] and qp.gate('beta')['parts'] == []             # the lives ran out: the gate disappeared
        req('KillScreenRepairRequest', selection={'_': 'KillScreenOptionTypeModule', 'repairTypeValue': world.REPAIR_BASE})
        assert wait_for(lambda: s.map_pending, 3)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert not any(x['gateId'] == GT.PORTAL_BASE + 2 for x in s.world.gates)

        # ------------------------------------------------ energy from a bonus box
        w = s.world
        e0 = qp.d['energy']
        with w.lock:
            hx, hy = (int(v) for v in w.hero_pos())
            h = w.drop_box('BONUS_BOX', hx, hy, ('energy', 1), None)
            i = len(sock.msgs)
            w.take_box(h)
        assert qp.d['energy'] == e0 + 1
        assert '0|A|STM|log_msg_gather_extra-energy_s_collected' in sock.legacy(i, '0|A|STM|')
    finally:
        if s.world:
            s.world.stop()
    print('OK: builder (info, free energy and uridium, insufficient money, results, parts, build), preparation and the X-1 portal, '
          'buying a life, jumping into the gate, sub-waves, wave update and exit portal, last wave rewards and reset, return home, '
          'screen messages (countdown, remaining lives, wave started/over, aliens left, completion), spawning one by one far away, losing a life on death and losing the gate, '
          'energy from a bonus box (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
