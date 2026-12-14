"""Galaxy Gates Delta and later test (without a client, at session level), on 2-1:
- generator: all gates with their ids in the recording (Delta 4, Epsilon 5, Zeta 6, Kappa 7, Lambda 8, Kronos 12, Hades 13, Kuiper "streuner" 19); no draw in Kronos,
  progress per gate (MultiGateProgressModule); the gate portals prepared on X-1 do not overlap;
- Delta: portal design 5, map 55, sub-waves in order (5 Lordakia, 15 Saimon, 10 Mordon), last wave rewards (UCB-100,
  coupon, ABR/Schism counter, lucky Hermes design), the Kronos part and the screen message;
- Epsilon: the "5+7+5" split into consecutive groups (Vagrant, the client's ship type 94);
- Zeta: three maps: after the last wave of Z1 the next map's portal in the middle (design 54) and beside it the way home; the portal on X-1
  takes you to the map of the wave you were on; the Devourer (105) takes no damage while the other aliens live (Insta-Shield visual 33, also
  on entering view), then takes it; on wave X the escort groups are a single batch around the Devourer (the five Streuner kinds), when a group ends the shield
  drops for 10 s, the counter counts kinds, if the Devourer dies early the gate ends and the remaining groups do not come;
- Kronos: parts from the other gates (limit per gate), once built the preparation and portal (design 72, map 76); Evil You with the player's
  ship, Evil Iris 108;
- Hades: a half-size map (10500x6550), the entry and exit portal in the middle;
- Kuiper: portal design 82, map 300, after the first wave ends a portal to the next map (301).
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_gate_advanced.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_gate_advanced_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import world                  # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # does not test the jump delay: instead of the recorded 3.05 s (like test_portal)
import galaxy_gates as GT             # noqa: E402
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

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def screen(self, i):
        return [f['messageModule']['message']['baseKey'] for t, n, f in self.msgs[i:] if n == 'MessageCommand']


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(uridium=10 ** 7, credits=1000000, factionId=2)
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

    def build(key):
        with s.world.lock:
            qp.gate(key)['parts'] = list(range(1, GT.GATES[key]['part'] + 1))

    def jump_through(gid):
        g = next(x for x in s.world.gates if x['gateId'] == gid)
        with s.world.lock:
            s.world.hero = world.Mover(g['x'], g['y'])
            s.world.check_gates(time.time())
        req('JumpRequest')
        assert wait_for(lambda: s.map_pending, 6), 'the jump did not happen'
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        return s.world

    def alive(run, w):
        return [w.npcs[x] for x in run.npcs if x in w.npcs]

    def start_wave(run, w):
        """The wave starts; everything that would spawn one by one now spawns (Run.trickle)."""
        with w.lock:
            run.t = 0
        assert wait_for(lambda: run.phase == 'fight' and alive(run, w)), run.phase
        with w.lock:
            while run.queue:
                run.due = 0
                run.trickle(time.time())

    def group(run, w, n):
        return [w.npcs[x] for x in run.groups[n] if x in w.npcs]

    def kill(w, ns):
        with w.lock:
            for x in ns:
                w.hit_npc(x.id, 10 ** 8, 1)

    def go_home(w, gid):
        w = jump_through(gid)
        assert s.world.map_id == '5' and not w.gate
        return w

    def teleport_home():
        """While the wave runs, home (without an exit portal; the respawn path)."""
        s.change_map(5, None, (st['posX'], st['posY']))
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        return s.world

    try:
        # ------------------------------------------------ generator: all gates
        i = len(sock.msgs)
        req('GalaxyGateBuilderInfoRequest')
        info = sock.first(i, 'GalaxyGateBuilderInfoCommand')
        gates = {g['id']: g for g in info['gates']}
        assert {g['mode']: g['id'] for g in info['gates']} == {k: v['uid'] for k, v in GT.GATES.items()}
        decision = gates[12]
        assert decision['probabilityModules'] == [] and [(m['name'], m['total'], m['current']) for m in decision['multiGateProgressModules']] == [
            ('Alpha', 4, 0), ('Beta', 3, 0), ('Gamma', 1, 0), ('Delta', 1, 0), ('Epsilon', 4, 0), ('Zeta', 1, 0), ('Kappa', 2, 0),
            ('Lambda', 5, 0)], decision
        assert len(gates[4]['probabilityModules']) == 6                                                # as in the recording
        # the bonuses are the server's period selection (not the Delta / Epsilon / Kappa remnant in the recording; test_gate_bonus.py)
        sel = GT.bonus_selection()
        assert {GT.BY_ID[g]: (x['bonusGGRewardModules'][0]['lootId'], x['bonusGGRewardModules'][0]['amount'])
                for g, x in gates.items() if g in GT.BY_ID and x['bonusGGRewardModules']} == sel
        i = len(sock.msgs)
        req('GalaxyGateBuilderMultiEnergyRequest', spinAmount=5, useMultiplier=False, gateId=12)
        assert sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')['errorCode'] == GT.ERR_OTHER        # Kronos: no draw
        i = len(sock.msgs)
        req('GalaxyGateBuilderMultiEnergyRequest', spinAmount=5, useMultiplier=False, gateId=4)
        me = sock.first(i, 'GalaxyGateBuilderMultiEnergyCommand')
        assert me['errorCode'] == 0 and me['gateMode'] == 'delta'

        # with all gates ready on X-1 the portals are in separate places, inside the map
        for key in GT.GATES:
            build(key)
            req('GalaxyGateBuilderSetupGateRequest', gateId=GT.GATES[key]['uid'])
        ps = [x for x in s.world.gates if GT.PORTAL_BASE < x['gateId'] < GT.PORTAL_BASE + 50]
        assert len(ps) == len(GT.GATES)
        assert all(500 <= p['x'] <= 20500 and 500 <= p['y'] <= 12600 for p in ps), [(p['x'], p['y']) for p in ps]
        # the places in the real recording (d8501e4b, 2-1's event portals): 700 between Gamma and Lambda
        assert min(math.hypot(a['x'] - b['x'], a['y'] - b['y']) for a in ps for b in ps if a is not b) >= 650, \
            [(p['gateId'] - GT.PORTAL_BASE, p['x'], p['y']) for p in ps]
        assert {p['gateId'] - GT.PORTAL_BASE: p['designId'] for p in ps} == {
            1: 2, 2: 3, 3: 4, 4: 5, 5: 53, 6: 54, 7: 70, 8: 71, 12: 72, 13: 74, 19: 82}

        # ------------------------------------------------ Delta: sequential sub-waves
        w = jump_through(GT.PORTAL_BASE + 4)
        run = w.gate
        assert w.map_id == '55' and run.key == 'delta' and (pr.d['position']['x'], pr.d['position']['y']) == (10500, 6550)
        start_wave(run, w)
        # --invulnerable (a test convenience): the hits go out, health and shield do not drop
        with w.lock:
            w.invulnerable = True
            hull0 = (pr.d['ship']['hitPoints'], pr.d['ship'].get('shield', 0))
            j = len(sock.msgs)
            for _ in range(20):
                _n = alive(run, w)[0]; w.npc_shoot(_n, time.time()); w.npc_hit_flush(_n)
            hull1 = (pr.d['ship']['hitPoints'], pr.d['ship'].get('shield', 0))
            w.invulnerable = False
        assert hull1 == hull0 and sock.all(j, 'AttackHitCommand') and not w.hero_dead
        for n, (model, hp) in enumerate([('71', 4000), ('73', 40000), ('75', 12000)]):     # forum 127543: Lordakia, Mordon, Saimon
            ns = group(run, w, n)
            assert len(ns) == (5, 10, 15)[n] and all(x.model == model and x.d['hp'] == hp for x in ns), (n, [x.model for x in ns])
            assert len({(round(x.spread, 3), round(x.keep)) for x in ns}) == len(ns)            # while chasing everyone's position is separate
            kill(w, ns)
        assert wait_for(lambda: run.phase == 'move') and qp.gate('delta')['wave'] == 1      # two portals; the wave does not start by itself
        # last wave: DemaNeR (11); rewards, the lucky design, the Kronos part
        chance = GT.GATES['delta']['reward']['chance']
        old_p = chance[0]['probability']
        chance[0]['probability'] = 1.0
        with w.lock:
            qp.gate('delta')['wave'] = 9
            run.phase, run.t = 'intro', 0
        assert wait_for(lambda: run.phase == 'fight' and alive(run, w))
        with w.lock:
            while run.queue:
                run.due = 0
                run.trickle(time.time())
        ns = alive(run, w)                                            # forum 127543: X three sub-waves, 1 DemaNeR in each
        assert len(ns) == 3 and all(x.model == '11' and x.d['name'] == '-=[ DemaNeR ]=-' for x in ns)
        kill(w, ns[:2])
        time.sleep(0.3)
        assert run.phase == 'fight'
        ns = alive(run, w)
        assert len(ns) == 1
        ucb0, ep0 = pr.ammo('ammunition_laser_ucb-100'), pr.d['pilot']['ep']
        coupon0 = qp.d['voucher']
        designs0 = sum(1 for v in pr.d['items'].values() if v == 'drone_designs_hermes')
        src = GT.GATES['kronos']['sources']                         # E9: let Delta's be Kronos's last part
        qp.gate('kronos').update(source=dict(src, delta=src['delta'] - 1), parts=list(range(1, GT.KRONOS_PARTS)))
        i = len(sock.msgs)
        kill(w, ns)
        assert wait_for(lambda: run.phase == 'done')
        chance[0]['probability'] = old_p
        assert pr.ammo('ammunition_laser_ucb-100') == ucb0 + 45000 and pr.d['pilot']['ep'] >= ep0 + 9000000
        stats = pr.d['other_items']                                  # the gate loot has a lootId (galaxy_gates.LOOT_IDS)
        x2 = 2 if CAL.is_active('gg_double_reward') else 1                  # Sunday: the GG Double Rewards coupon doubles too
        assert qp.d['voucher'] == coupon0 + 5 * x2 and stats['resource_collectable_axion-beam-regulator'] >= 4 and stats['resource_collectable_schism'] >= 6
        assert sum(1 for v in pr.d['items'].values() if v == 'drone_designs_hermes') == designs0 + (x2 == 1)   # no Hermes on the double day
        assert 'log_msg_gg_completed_delta' in sock.screen(i)
        assert 'log_msg_gg_reward_kronos_part_s' in sock.screen(i) and 'log_msg_gg_build_complete_kronos' in sock.screen(i)
        kro = qp.gate('kronos')
        assert kro['source'] == src and kro['parts'] == list(range(1, GT.KRONOS_PARTS + 1))
        with w.lock:
            kro.update(parts=[], source={}, ready=False)
            qp.kronos_part('alpha')
            qp.kronos_part('alpha')
        assert kro['source']['alpha'] in (2, 4) and kro['parts'] == list(range(1, kro['source']['alpha'] + 1))
        with w.lock:
            for _ in range(5):
                qp.kronos_part('alpha')
        assert kro['source']['alpha'] == 4                                              # at most 4 from Alpha
        i = len(sock.msgs)
        req('GalaxyGateBuilderInfoRequest')
        m = next(g for g in sock.first(i, 'GalaxyGateBuilderInfoCommand')['gates'] if g['id'] == 12)
        assert m['currPart'] == 4 and m['multiGateProgressModules'][0]['current'] == 4 and m['state'] == GT.IN_PROGRESS
        w = go_home(w, GT.PORTAL_BASE + 50 + 4)

        # ------------------------------------------------ Epsilon: "5+7+5" consecutive groups
        w = jump_through(GT.PORTAL_BASE + 5)
        run = w.gate
        assert w.map_id == '70'
        start_wave(run, w)
        for n, cnt in enumerate((5, 7, 5)):
            ns = group(run, w, n)
            assert len(ns) == cnt and all(x.model == '94' and x.d['npc_id'] == 42 for x in ns), (n, len(ns))
            kill(w, ns)
        assert wait_for(lambda: run.phase == 'move')
        w = go_home(w, GT.PORTAL_BASE + 50 + 5)

        # ------------------------------------------------ Zeta: between maps and the Devourer
        with w.lock:
            qp.gate('zeta')['wave'] = 2                            # Z1's last wave (III)
        w = jump_through(GT.PORTAL_BASE + 6)
        run = w.gate
        assert w.map_id == '71' and run.phase == 'intro'
        start_wave(run, w)
        kill(w, alive(run, w))
        assert wait_for(lambda: run.phase == 'move') and qp.gate('zeta')['wave'] == 3
        nxt = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + GT.NEXT_PORTAL + 6)
        home = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + 50 + 6)
        assert nxt['designId'] == 54 and nxt['target'] == 72 and home['x'] != nxt['x']
        w = jump_through(GT.PORTAL_BASE + GT.NEXT_PORTAL + 6)
        run = w.gate
        assert w.map_id == '72' and run.phase == 'intro' and run.key == 'zeta'
        start_wave(run, w)
        assert all(x.model == '99' for x in alive(run, w))          # wave IV: Scorcher
        # after going home and re-entering, the map of the wave you were on
        with w.lock:
            run.phase = 'void'                                      # let the run stop (the world loop must not finish the wave)
            for x in alive(run, w):
                w.kill(x)
            qp.gate('zeta')['wave'] = 8                            # wave IX: Z3
        w = teleport_home()
        zp = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + 6)
        assert zp['target'] == 73
        w = jump_through(GT.PORTAL_BASE + 6)
        run = w.gate
        assert w.map_id == '73'
        i = len(sock.msgs)
        start_wave(run, w)
        dev = [x for x in alive(run, w) if x.model == '105']
        inf = [x for x in alive(run, w) if x.model == '100']
        assert len(dev) == 1 and len(inf) == 6 and dev[0].id in run.keep
        assert 'Devourer cannot be damaged while other aliens are alive. Destroy them first!' in ' '.join(sock.screen(i))
        now = time.time()
        dx, dy = dev[0].mover.pos(now)
        assert all(math.hypot(x.mover.pos(now)[0] - dx, x.mover.pos(now)[1] - dy) <= 1000 for x in inf)   # around the Devourer
        shields = lambda k, on: [f for f in sock.all(k, 'VisualModifierCommand') if f['userId'] == dev[0].id and f['modifier'] == 33
                                 and f['activated'] == on]
        assert dev[0].vm and (shields(i, True) or dev[0].id not in w.visible)               # the Insta-Shield visual (if far, with ShipCreate)
        assert any(m['modifier'] == 33 for m in w.ship_create(dev[0])[1]['modifier'])      # also when re-entering view
        hp0 = dev[0].hp
        with w.lock:
            w.hit_npc(dev[0].id, 10 ** 8, 1)
        assert dev[0].alive and dev[0].hp == hp0                                       # no damage while the others live
        j = len(sock.msgs)
        kill(w, inf)
        assert wait_for(lambda: any(t.endswith('is vulnerable now!') for t in sock.screen(j)))
        assert (shields(j, False) or dev[0].id not in w.visible) and not dev[0].vm      # if far, the visual with ShipCreate (Run.shield)
        assert run.phase == 'fight' and qp.gate('zeta')['wave'] == 8
        kill(w, dev)
        assert not dev[0].alive and wait_for(lambda: run.phase == 'move') and qp.gate('zeta')['wave'] == 9
        # wave X: the second Devourer, the escort groups around it and a single batch (normal, Boss, Uber); when a group ends the shield
        # drops for the shield gap, then the next group; in between its health stops at the next group's threshold, it does not die before the last group
        assert GT.sub_waves(GT.GATES['zeta'], 10) == 46 and GT.sub_waves(GT.GATES['zeta'], 9) == 26
        w = jump_through(GT.PORTAL_BASE + GT.NEXT_PORTAL + 6)
        run = w.gate
        assert w.map_id == '73' and run.phase == 'intro'
        start_wave(run, w)
        dev = [x for x in alive(run, w) if x.model == '105']
        assert len(dev) == 1 and sorted(x.model for x in alive(run, w) if x not in dev) == ['100', '100']
        waves = lambda k: [f['currWave'] for f in sock.all(k, 'GalaxyGateBuilderGateWaveUpdateCommand')]
        for grp, models in enumerate([None, ['99'] * 10, sorted(['84', '85', '23', '36', '44'] * 2)]):
            if models:
                k = len(sock.msgs)
                with w.lock:
                    run.next_group = 1                                  # the shield gap ended
                assert wait_for(lambda: run.guarding and alive(run, w))
                assert sorted(x.model for x in alive(run, w) if x not in dev) == models, grp
                assert dev[0].vm and (shields(k, True) or dev[0].id not in w.visible)    # if far, the visual with ShipCreate (Run.shield)
            j = len(sock.msgs)
            kill(w, [x for x in alive(run, w) if x not in dev])
            assert wait_for(lambda: not run.guarding and run.next_group)
            assert any('Insta-Shield returns in 10 seconds' in t for t in sock.screen(j)) and not dev[0].vm
            assert shields(j, False) or dev[0].id not in w.visible
            assert waves(j)[-1] == 26 + [1, 2, 7][grp]                                # the Streuner group is 5 sub-waves
        hp0 = dev[0].hp
        with w.lock:
            w.hit_npc(dev[0].id, 1000, 1)
        assert dev[0].hp < hp0 or dev[0].shield < dev[0].d['shield']                    # takes damage while the shield is down
        # in the gap its HP stops at the share of the groups still to come and reaching it brings the next group at once: it dies only after
        # the last of the 7 groups (forum 127323; player report 2026-11-02: killed with groups left, the shield never came back)
        total = len(run.wave()['groups'])
        assert total == 7 and run.sub == 2
        k = len(sock.msgs)
        kill(w, dev)
        assert dev[0].alive and dev[0].hp == int(dev[0].d['hp'] * (total - 3) / total) and run.phase == 'fight'
        assert wait_for(lambda: run.guarding and run.sub == 3 and alive(run, w))
        assert dev[0].vm and (shields(k, True) or dev[0].id not in w.visible)
        while run.sub < total - 1:
            kill(w, [x for x in alive(run, w) if x not in dev])
            assert wait_for(lambda: not run.guarding and run.next_group)
            kill(w, dev)                                                             # straight to the next threshold
            assert dev[0].alive and wait_for(lambda: run.guarding or run.sub == total - 1)
        kill(w, [x for x in alive(run, w) if x not in dev])
        assert wait_for(lambda: not run.guarding and not run.next_group) and dev[0].hp_floor == 0
        done = len(sock.msgs)
        kill(w, dev)
        assert wait_for(lambda: run.phase == 'done')
        assert sock.first(done, 'GalaxyGateBuilderGateCompleteCommand') and qp.gate('zeta')['done'] == 1
        time.sleep(0.3)
        assert not alive(run, w) and not [x for x in w.npcs.values() if x.gate and x.alive]
        w = go_home(w, GT.PORTAL_BASE + 50 + 6)

        # ------------------------------------------------ Kronos: Evil You
        with w.lock:
            kro.update(source=dict(GT.GATES['kronos']['sources']), parts=list(range(1, 22)), ready=False)
        i = len(sock.msgs)
        req('GalaxyGateBuilderSetupGateRequest', gateId=12)
        assert sock.first(i, 'GalaxyGateBuilderSetupGateCommand')['errorCode'] == 0
        with w.lock:
            kro['wave'] = 12
        w = teleport_home()
        w = jump_through(GT.PORTAL_BASE + 12)
        run = w.gate
        assert w.map_id == '76' and run.key == 'kronos'
        i = len(sock.msgs)
        start_wave(run, w)
        ns = group(run, w, 0)
        assert len(ns) == 1 and ns[0].model == pr.ship_look() and ns[0].d['name'] == '-=[ Evil You ]=-'
        assert {x.model for x in group(run, w, 1)} == {'108'} and len(group(run, w, 1)) == 8
        assert any(sc['typeId'] == '108' for sc in sock.all(i, 'ShipCreateCommand'))
        w = teleport_home()

        # ------------------------------------------------ Hades: half-size map
        w = jump_through(GT.PORTAL_BASE + 13)
        run = w.gate
        assert w.map_id == '203' and (w.map_w, w.map_h) == (10500, 6550)
        assert (pr.d['position']['x'], pr.d['position']['y']) == (5250, 3275)
        start_wave(run, w)
        ns = group(run, w, 0)
        now = time.time()
        assert len(ns) == 30 and all(x.model == '74' and 250 <= x.mover.pos(now)[0] <= 10250 and 250 <= x.mover.pos(now)[1] <= 6300
                                     for x in ns)
        assert {x.model for x in group(run, w, 1)} == {'46'}                              # Boss Sibelon
        with w.lock:
            for x in alive(run, w):
                w.kill(x)
            qp.gate('hades')['wave'] = 1
            run.npcs.clear()
            run.wave_done(time.time())
        ex = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + 50 + 13)
        nx = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + GT.NEXT_PORTAL + 13)
        assert (ex['x'], ex['y']) == (5950, 3275) and (nx['x'], nx['y']) == (4550, 3275)          # the middle of the half-size map
        w = go_home(w, GT.PORTAL_BASE + 50 + 13)

        # ------------------------------------------------ Kuiper: five maps
        w = jump_through(GT.PORTAL_BASE + 19)
        run = w.gate
        assert w.map_id == '300' and run.key == 'streuner'
        start_wave(run, w)
        for n, (cnt, model) in enumerate([(20, '85'), (5, '85'), (1, '158')]):
            ns = group(run, w, n)
            assert len(ns) == cnt and all(x.model == model for x in ns), (n, len(ns), [x.model for x in ns][:3])
            kill(w, ns)
        assert wait_for(lambda: run.phase == 'move')
        nxt = next(x for x in w.gates if x['gateId'] == GT.PORTAL_BASE + GT.NEXT_PORTAL + 19)
        assert nxt['target'] == 301 and nxt['designId'] == 82
        w = jump_through(GT.PORTAL_BASE + GT.NEXT_PORTAL + 19)
        assert w.map_id == '301' and w.gate.phase == 'intro'
    finally:
        if s.world:
            s.world.stop()
    print('OK: all gates in the generator and the Kronos progress, X-1 portals, Delta (sequential sub-waves, rewards, lucky '
          'design, Kronos part), Epsilon (consecutive groups), Zeta (portal between maps, return to the map you were on, Devourer '
          'protection), Kronos (Evil You, Evil Iris), Hades (half-size map), Kuiper (five maps) (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
