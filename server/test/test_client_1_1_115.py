"""1.1.115 - test of the client's new content (2026-10-23; no client):
- Kristallon Apotheosis: windows (Monday-Saturday 08/14/20, none on Sunday, "always open" slices), collecting (aliens on X-2, points,
  respawn, the aliens are withdrawn at the target), the 1-1 portal and its window, map 510: waiting, exit gate, boss (level
  multiplier), stages, rift / ice / radiation (VisualModifierCommand, delayed damage and slowdown), defeat (participation, defeat and
  last-hit rewards, box with 20 keys, level +1), the boss's health after leaving the map and returning, escape, weekly rank reward,
  ApotheosisProgressCommand, the BKAPO counter in the HUD;
- Recall Battle Pass: INACTIVE without the event, View (cumulative thresholds, lists of the same size), reward results (locked,
  claimed, VIP), Claim All, the VIP badge and pending VIP points, level offer and purchase (old points, price, uridium), mission
  list, refresh (free, 500 U, finished mission), mission event;
- profile: new menu items appear with the event; shop: event packages only during the event; world: choice of the string-model boss;
  session: BKAPO at login, the requests of the two windows.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_client_1_1_115.py
"""
import datetime, json, math, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_115_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import event_gate as EKP   # noqa: E402
import loot as LOOT          # noqa: E402
import shop as SHP           # noqa: E402
import stores as STO        # noqa: E402
import payment as PAY            # noqa: E402
import apotheosis as APO      # noqa: E402
import return_pass as RP       # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def rts(msgs):
    for n, f in msgs:
        rt(n, f)
    return msgs


def texts(msgs):
    return json.dumps(msgs, ensure_ascii=False)


def names(msgs):
    return [n for n, f in msgs]


def ts(y, mo, d, h=12, mi=0, s=0):
    return datetime.datetime(y, mo, d, h, mi, s).timestamp()


def events(*keys):
    CAL.configure(['x', '--event=none,' + ','.join(keys)])


def new_profile(name, level=25, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=level, premium=True)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, **({'x': st['posX'], 'y': st['posY']} if st else {}))
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    return m


def world(pr, map_id):
    sent = []
    w = world_module.World(pr, lambda m: sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, None)
    return w, sent


def run_timers(w):
    """Delayed functions (explosions, respawn) without waiting."""
    with w.lock:
        due, w.timers = w.timers, []
        for _, fn in due:
            fn()
    return len(due)


def vms(sent, modifier):
    return [f for n, f in sent if n == 'VisualModifierCommand' and f['modifier'] == modifier]


class Gate:                     # portal window: go(destination, position)
    def __init__(self):
        self.went = None

    def __call__(self, dest, pos=None):
        self.went = (dest, pos)


# ------------------------------------------------------------------ Kristallon Apotheosis
def apotheosis():
    D = APO.D
    # windows: Monday 26 October 2026
    o = APO.window(ts(2026, 10, 26, 9, 0))
    assert o[0] and o[2] - o[1] == 7200 and o[3] == ts(2026, 10, 26, 14)
    assert not APO.window(ts(2026, 10, 26, 12, 0))[0] and APO.window(ts(2026, 10, 26, 12, 0))[3] == ts(2026, 10, 26, 14)
    assert APO.window(ts(2026, 10, 31, 21, 59))[0]                                 # Saturday
    assert not APO.window(ts(2026, 10, 25, 9, 0))[0]                               # none on Sunday
    assert APO.window(ts(2026, 10, 31, 23, 0)) == (False, None, None, ts(2026, 11, 2, 8))
    SET._state['d'] = {'session_always_open': True}
    o = APO.window(ts(2026, 10, 25, 3, 10))
    assert o[0] and o[2] - o[1] == APO.SLICE and o[1] <= ts(2026, 10, 25, 3, 10) < o[2]
    SET._state['d'] = {}
    # period: it continues after Return of Hero ends (official server recording: end of 2027)
    assert CAL.period('kristallon_apotheosis', ts(2026, 12, 15, 12))[1] == ts(2028, 1, 1, 0)

    events('kristallon_apotheosis')
    pr = new_profile('apo')
    m = shop(pr)
    a = APO.Apotheosis(pr, m, EKP.EventGates(pr, lambda s: None), lambda s: None)
    titles = []
    a.titles = lambda k: titles.append(k) or []
    real_window, real_scale = APO.window, APO.scale
    t0 = time.time() - 60
    APO.window = lambda now=None: (True, t0, t0 + 7200, t0 + 6 * 3600)
    APO.scale = lambda p, w, target=None: 1.0
    try:
        msgs = rts(a.ensure())
        assert a.st['state'] == 'collecting' and a.st['level'] == 1 and 'kristallon_apotheosis_start_event' in texts(msgs)
        cmd = rt(*a.handle('ApotheosisProgressRequest', {})[0])
        assert cmd['phase'] == APO.COLLECTING and cmd['totalPoints'] == D['target_points'] and cmd['currentPoints'] == 0
        assert cmd['bossLevel'] == 1 and 0 < cmd['remainingSeconds'] <= 7200 and len(cmd['participationReward']['rewards']) == 4
        assert not a.portals(1, game.TEMPLATE.station(1))                          # collecting is under way: no portal
        assert texts(a.login_msgs()).count('0|A|BKAPO|0') == 1 and LOOT.key_line(pr, 'APOTHEOSIS') == '0|A|BKAPO|0'

        # collecting: X-2 (1-2)
        pr.d['position'].update(mapId=2)
        w, sent = world(pr, 2)
        with w.lock:
            a.attach(w)
        rows = D['collecting']['X-2']
        assert len(a.spawned) == sum(n for _, _, n in rows)
        n = w.npcs[next(iter(a.spawned))]
        assert n.gate and n.tip.startswith('apo_') and n.apo in [(t, p) for t, p, _ in rows]
        # the client model is the original type's ("apo_79" was not drawn, live 2026-10-24)
        assert all(str(w.npcs[i].model).isdigit() for i in a.spawned), {w.npcs[i].model for i in a.spawned}
        assert {world_module.CFG['types']['apo_' + t].get('model') for t, _, _ in rows} <= {str(t.get('model', k)) for k, t in world_module.CFG['types'].items()}
        with w.lock:
            w.kill(n)
            out = rts(a.on_kill(w, n, 0, 0))
        assert a.st['points'] == n.apo[1] and 'Kristallon Apotheosis: +%d' % n.apo[1] in texts(out) and n.id not in a.spawned
        k = len(a.spawned)
        assert run_timers(w) >= 1 and len(a.spawned) == k + 1                   # respawned
        a.st['points'] = D['target_points'] - 1
        n = w.npcs[next(iter(a.spawned))]
        with w.lock:
            w.kill(n)
            out = rts(a.on_kill(w, n, 0, 0))
        assert a.st['state'] == 'boss' and 'kristallon_apotheosis_start_portal' in texts(out)
        assert not a.spawned and not any(x.tip.startswith('apo_') and x.alive for x in w.npcs.values())
        assert a.phase() == APO.FIGHT
        w.stop()

        # portals: in 1-1, none in 1-2; the window leads to 510
        gs = a.portals(1, game.TEMPLATE.station(1))
        assert len(gs) == 1 and gs[0]['gateId'] == APO.PORTAL_ID and gs[0]['hint_target'] == APO.MAP and gs[0]['designId'] == 307
        assert not a.portals(2, game.TEMPLATE.station(2))
        go = Gate()
        a.portal_window(gs[0], w, go)
        assert go.went[0] == APO.MAP

        # map 510: waiting, boss
        pr.d['position'].update(mapId=APO.MAP, x=10500, y=9000)
        w, sent = world(pr, APO.MAP)
        with w.lock:
            msgs = rts(a.attach(w))
        run = w.gate
        assert isinstance(run, APO.ApoRun) and run.phase == 'cooldown' and any(g['gateId'] == APO.EXIT_ID for g in w.gates)
        assert 'Emperor Kristallon arrives' in texts(msgs)
        with w.lock:
            run.boss_at = time.time() - 1
            run.tick(time.time())
        b = run.boss
        assert run.phase == 'combat' and b.model == 'EMPEROR_KRISTALLON_BOSS_2' and b.d['npc_id'] == 518 and run.stage == 1
        assert abs(run.s - 1.0) < 1e-9 and b.damage_hook == run.boss_hit
        assert rt(*w.selection(b))['shipType'] == 518                           # string-model boss: npcId
        pc = rt(*a.progress_cmd())
        d = datetime.date.today()
        monday = datetime.datetime.combine(d + datetime.timedelta(days=7 - d.weekday()), datetime.time()).timestamp()
        assert pc['nextResetTime'] == monday * 1000                               # reset time, ms (recording)
        # stages
        with w.lock:
            b.shield, b.hp = 0, int(run.boss_max() * 0.6)
            run.boss_hit(1)
            assert run.stage == 2
            b.hp = int(run.boss_max() * 0.3)
            run.boss_hit(1)
        assert run.stage == 3 and a.st['damage'] == run.dealt == 2 and 'phase 3' in texts(sent)
        assert rt(*a.progress_cmd())['hpPercent'] == 30
        # attacks: all three at once, then the explosions
        hurt, eff = [], []
        w.hurt_hero = lambda dmg, *x, **kw: hurt.append(dmg) or []
        w.hero_effect = lambda *x, **kw: eff.append(x)
        sent.clear()
        hx, hy = w.hero_pos()
        with w.lock:
            w.timers = []
            b.mover = world_module.Mover(hx, hy - 3000)                          # out of range: no ice is thrown
            run.next = dict(rift=time.time() + 60, ice=0, radiation=time.time() + 60)
            run.tick(time.time())
        assert not vms(sent, APO.ICE) and not w.timers
        with w.lock:
            b.mover = world_module.Mover(hx + 600, hy)
            run.next = dict(rift=0, ice=0, radiation=0)
            run.tick(time.time())
            b.mover = world_module.Mover(hx + 5000, hy)                          # moving away after the throw does not save you
        rift, ice, guide = vms(sent, APO.RIFT), vms(sent, APO.ICE), vms(sent, APO.GUIDE)
        assert len(rift) == len(ice) == len(guide) == 1 and all(v['activated'] for v in rift + ice + guide)
        assert rift[0]['userId'] == ice[0]['userId'] == b.id and guide[0]['userId'] == w.hid and ice[0]['attribute'] == w.hid
        assert len(rift[0]['additionalAttribute'].split('|')) == 4 and run.guide and \
            guide[0]['additionalAttribute'] == '%d|%d' % run.guide
        far = math.hypot(hx - run.guide[0], hy - run.guide[1]) > D['attacks']['radiation']['safe_radius']
        assert run_timers(w) == 3 and not run.guide
        mx = pr.d['ship']['hitMax']
        want = [int(mx * 0.2), int(mx * 0.12)] + ([int(mx * 0.3)] if far else [])
        assert hurt == want, (hurt, want)                                       # rift: the player is on the line
        assert eff == [('slow', 4, 0.5)]
        assert not any(v['activated'] for v in vms(sent, APO.RIFT)[1:] + vms(sent, APO.ICE)[1:] + vms(sent, APO.GUIDE)[1:])
        del w.hurt_hero, w.hero_effect

        # after leaving the map and returning the boss keeps its health
        ratio = run.left()
        w2, _ = world(pr, 1)
        a.attach(w2)
        assert a.saved and abs(a.saved['ratio'] - ratio) < 1e-6 and abs(rt(*a.progress_cmd())['hpPercent'] - ratio * 100) <= 1
        w.stop()
        w2.stop()
        w, sent = world(pr, APO.MAP)
        with w.lock:
            a.attach(w)
        run = w.gate
        b = run.boss
        assert run.phase == 'combat' and abs(run.left() - ratio) < 0.01 and run.dealt == 2 and a.saved is None

        # defeat
        k0 = pr.resource(APO.KEY)
        SET._state['d'] = {'mode_reward': 10}                                     # the panel's reward multiplier: the text carries the received amount
        with w.lock:
            x, y = b.mover.pos(time.time())
            w.kill(b)
            out = rts(run.on_kill(b, x, y))
        SET._state['d'] = {}
        st = a.st
        assert run.phase == 'finished' and st['state'] == 'finished' and st['defeats'] == 1 and st['level'] == 2
        assert st['last_hit'] == 1 and st['participation'] == 1 and D['last_hit']['title'] in titles
        assert pr.resource(APO.KEY) == k0 + 10 and 'booty-key-apotheosis_received_p|%AMOUNT%|10' in texts(out)
        assert 'kristallon_apotheosis_completed' in texts(out) and 'kristallon_apotheosis_finisher' in texts(out)
        boxes = [h for h, x in w.boxes.items() if x['tip'] == 'APOTHEOSIS']
        assert len(boxes) == D['box']['count'] == 20
        pr.add_resource(APO.KEY, 1 - pr.resource(APO.KEY))
        w.hero = world_module.Mover(w.boxes[boxes[0]]['x'], w.boxes[boxes[0]]['y'])
        assert w.take_box(boxes[0]) and pr.resource(APO.KEY) == 1 and boxes[0] in w.boxes         # opening starts (booty.OPEN_SEC)
        w.opening['end_time'] = 0
        w.booty_tick(time.time())
        assert pr.resource(APO.KEY) == 0 and boxes[0] not in w.boxes                                # opens with the key
        assert not w.take_box(boxes[1]) and boxes[1] in w.boxes                                      # out of keys
        with w.lock:
            run.close_at = time.time() - 1
            run.tick(time.time())
        assert run.phase == 'closed'
        w.stop()
        assert rt(*a.progress_cmd())['phase'] == APO.WAITING

        # new window: boss level 2 (+15%), escape: participation only
        t0 = time.time() - 30
        rts(a.ensure())
        assert st['state'] == 'collecting' and st['points'] == 0
        with pr.lock:
            st.update(state='boss', boss_start=time.time())
        w, sent = world(pr, APO.MAP)
        with w.lock:
            a.attach(w)
            run = w.gate
            run.boss_at = time.time() - 1
            run.tick(time.time())
        assert run.lv == 2 and abs(run.s - 1.15) < 1e-9
        b = run.boss
        with w.lock:
            run.dealt = int(run.boss_max() * 0.02)
            run.end = time.time() - 1
            run.tick(time.time())
        assert run.phase == 'finished' and st['state'] == 'finished' and st['participation'] == 2 and st['defeats'] == 1 and not b.alive
        assert 'Emperor Kristallon has escaped' in texts(sent)
        w.stop()
        # 510 without a fight: to the base
        w, sent = world(pr, APO.MAP)
        with w.lock:
            a.attach(w)
        assert w.gate is None
        w.stop()

        # the week changed: virtual rank reward, reset
        st.update(week='2000-W01', defeats=3)
        titles.clear()
        msgs = rts(a.ensure())
        row = APO.rank_row(1)
        assert row['title'] in titles and 'weekly rank: 1' in texts(msgs)
        assert st['level'] == 1 and st['defeats'] == 0 and st['week'] == APO.week_id()
    finally:
        APO.window, APO.scale = real_window, real_scale
    # no event: no portal, the window is waiting
    events()
    assert not a.portals(1, game.TEMPLATE.station(1)) and rt(*a.progress_cmd())['phase'] == APO.WAITING
    print('Kristallon Apotheosis: ok')


# ------------------------------------------------------------------ Recall Battle Pass
def return_pass():
    th = RP.thresholds()
    assert RP.MAX_LEVEL == 30 == len(RP.UCOST) == len(RP.LEVELS) and all(b > a for a, b in zip(th, th[1:]))
    assert all(m['points'] > 0 for m in RP.MISSIONS.values())
    # official server recording: 25 missions, level 1 at 0 points, last level 7600; specialId 16296
    assert len(RP.REAL) == 25 and th[0] == 0 and th[-1] == 7600 and RP.SPECIAL == 16296 and RP.UCOST[1] == 67500
    assert RP.LEVELS[30] == [['resource_collectable_plasmatic-equalization-plate', 50], ['equipment_weapon_laser_am-l', 1],
                             ['equipment_weapon_laser_lf-5-mf', 1]]
    assert all(q == 1000000 + m['source'] for q, m in RP.REAL.items()) and all(q > RP.OFS for q in RP.MISSIONS if q not in RP.REAL)
    pr = new_profile('rbp')
    m = shop(pr)
    r = RP.ReturnPass(pr, m, lambda s: None)
    events()
    out = rts(r.handle('RecallBattlePassActionRequest', {'action': 0, 'requestId': 5, 'specialId': 0}))
    assert names(out) == ['RecallBattlePassActionResultCommand'] and out[0][1]['result'] == 0 and out[0][1]['requestId'] == 5
    assert r.event('kill', {}) == [] and 'return_pass' not in pr.d

    events('return_of_hero')
    out = rts(r.handle('RecallBattlePassActionRequest', {'action': 0, 'requestId': 7}))
    assert names(out) == ['RecallBattlePassViewCommand', 'RecallBattlePassPointsInfoCommand'] and r.open
    v = rt(*out[0])
    assert v['requestId'] == 7 and v['specialId'] == RP.SPECIAL > 0 and v['heroState'] == 2 and v['returnEligible']   # PR #15: the returning hero
    assert len(v['levels']) == len(v['pointsCost']) == len(v['uridiumCost']) == 30
    assert [x['requiredExperience'] for x in v['levels']] == th and not v['vipOwned'] and v['vipPurchaseEnabled']
    st = r.st
    assert st['daily'] == RP.listed(3) and len(st['daily']) == 5 and len(st['weekly']) == 8 and len(st['seasonal']) == 12

    claim = lambda t, lv: rt(*r.handle('RecallBattlePassRewardClaimRequest', {'requestId': 1, 'track': {'type': t}, 'level': lv})[-1])
    assert r.level() == 1 and claim(RP.FREE, 2)['result'] == 5                  # level 1 (0 points)
    r.returning = False                                                         # not a returning hero (HeroState FALSE)
    assert rt(*r.view_cmd(1))['heroState'] == 1 and claim(RP.RETURN, 1)['result'] == 6
    r.returning = True
    r.hero = lambda: True
    v = rt(*r.view_cmd(1))
    assert v['heroState'] == 4 and v['returnEligible']
    assert names(r.add_points(th[1])) == ['RecallBattlePassPointsInfoCommand'] and r.level() == 2
    got = rts(r.handle('RecallBattlePassRewardClaimRequest', {'requestId': 1, 'track': {'type': RP.FREE}, 'level': 1}))
    assert got[-1][1]['result'] == 0 and len(got) > 1 and 1 in st['claimed']['0']
    assert claim(RP.FREE, 1)['result'] == 1 and claim(RP.VIP, 1)['result'] == 7 and claim(RP.RETURN, 3)['result'] == 5
    assert claim(RP.RETURN, 1)['result'] == 0 and claim(9, 1)['result'] == 4
    out = rts(r.handle('RecallBattlePassRewardClaimAllRequest', {'requestId': 2}))
    assert out[-1][1]['claimedCount'] == 2 and st['claimed']['0'] == [1, 2] and st['claimed']['1'] == [1, 2]

    # VIP badge: the points of the pending VIP mission
    gold = next(q for q in st['weekly'] if RP.MISSIONS[q]['gold'])
    st['done'].append(gold)
    p0 = st['points']
    pr.add_resource(RP.VIP_ITEM, 1)
    r.ensure()
    assert st['vip'] and pr.resource(RP.VIP_ITEM) == 0 and st['points'] == p0 + RP.MISSIONS[gold]['points']
    lv = r.level()
    out = rts(r.handle('RecallBattlePassRewardClaimAllRequest', {'requestId': 3}))
    assert out[-1][1]['claimedCount'] == 3 * lv - 4 and st['claimed']['2'] == list(range(1, lv + 1))

    # level purchase
    cur, pts = r.level(), st['points']
    q = rt(*r.handle('RecallBattlePassLevelPurchaseRequest', {'requestId': 4, 'amount': 3, 'quoteOnly': True})[0])
    cost = sum(RP.UCOST[cur:cur + 3])
    assert q['success'] and q['targetLevel'] == cur + 3 and q['uridiumCost'] == cost and q['resultingPoints'] == th[cur + 2]
    buy = lambda **f: rt(*r.handle('RecallBattlePassLevelPurchaseRequest', dict(requestId=4, amount=3, **f))[0])
    assert buy(expectedPoints=pts + 1, maxUridium=cost)['result'] == 6
    assert buy(expectedPoints=pts, maxUridium=cost - 1)['result'] == 7
    u0 = pr.d['pilot']['uridium']
    pr.d['pilot']['uridium'] = cost - 1
    assert buy(expectedPoints=pts, maxUridium=cost)['result'] == 8
    pr.d['pilot']['uridium'] = u0
    res = buy(expectedPoints=pts, maxUridium=cost)
    assert res['success'] and res['result'] == 0 and st['points'] == th[cur + 2] and r.level() == cur + 3
    assert pr.d['pilot']['uridium'] == u0 - cost
    st['points'] = th[-1]
    assert buy(expectedPoints=th[-1], maxUridium=10 ** 9)['result'] == 5 and not rt(*r.view_cmd(1))['levelPurchaseEnabled']

    # missions
    out = rts(r.handle('RecallBattlePassMissionRequest', {'requestId': 6}))
    mi = rt(*out[0])
    items = mi['missionItems']
    assert mi['requestId'] == 6 and len(items) == 5 + 8 + len(st['seasonal'])
    assert {x['period'] for x in items} == {0, 1, 2} and all(x['nextReset'] > x['periodStart'] > 10 ** 9 for x in items if x['period'] < 2)
    assert all(x['nextReset'] == x['periodStart'] == 0 for x in items if x['period'] == 2)               # seasonal (recording)
    assert items[0]['sourceQuestId'] == 701003 and items[0]['questDefinitionModule']['id'] == 1701003 and items[0]['experience'] == 35
    assert {x['missionStatus']['type'] for x in items} <= {0, 1, 4} and \
        next(x for x in items if x['sourceQuestId'] == RP.MISSIONS[gold]['source'])['missionStatus']['type'] == 4
    assert mi['refreshInfo']['dailyLeft'] == 1
    # refresh: the first is free, then 500 U, a finished mission cannot be refreshed
    q1 = st['daily'][0]
    u0 = pr.d['pilot']['uridium']
    out = rts(r.handle('RecallBattlePassMissionRefreshRequest', {'requestId': 8, 'questId': q1}))
    assert out[-1][1]['result'] == 0 and q1 not in st['daily'] and pr.d['pilot']['uridium'] == u0
    q2 = st['daily'][1]
    out = rts(r.handle('RecallBattlePassMissionRefreshRequest', {'requestId': 8, 'questId': RP.MISSIONS[q2]['source']}))   # by source id
    assert out[-1][1]['result'] == 0 and q2 not in st['daily'] and pr.d['pilot']['uridium'] == u0 - RP.REFRESH_U
    st['done'].append(st['daily'][2])
    out = rts(r.handle('RecallBattlePassMissionRefreshRequest', {'requestId': 8, 'questId': st['daily'][2]}))
    assert out[-1][1]['result'] == 3
    # mission event: finished missions give points
    real = RP.GT.advance
    RP.GT.advance = lambda *x, **kw: ([], True)
    try:
        st['points'] = 0
        todo = [q for q in st['daily'] + st['weekly'] + st['seasonal'] if q not in st['done']]
        out = rts(r.event('kill', {}))
    finally:
        RP.GT.advance = real
    snapshot = rts(r.tick(time.time()))
    assert len(snapshot) == 1 and snapshot[0][1]['requestId'] == 0
    assert not r.tick(time.time())
    assert set(todo) <= set(st['done']) and st['points'] == sum(RP.MISSIONS[q]['points'] for q in todo)
    assert names(out) == ['RecallBattlePassPointsInfoCommand'] * len(todo)
    events()
    print('Recall Battle Pass: ok')


# ------------------------------------------------------------------ menu items, shop, payment button
def menu_shop():
    events('kristallon_apotheosis', 'return_of_hero')
    pr = new_profile('menu')
    items = {f['itemId']: f for n, f in rts(pr.event_window_items())}
    assert items['apotheosis']['visible'] and items['recallBattlePass']['visible']
    assert items['apotheosis']['windowTitle'] == 'title_kristallon_apotheosis' and not items['apotheosis']['maximized']
    m = shop(pr)
    STO.Stores(pr, m, lambda s: None)
    pk = ['package_event-deal-ap-boody-key-s', 'package_event-deal-ap-boody-key-m', 'package_event-deal-return-pass-vip-badge',
          'package_event-deal-return-vip-special']
    lst = {it['lootId']: it for it in m.shop_list('extras')[1]['itemList']}
    assert all(p in lst for p in pk) and lst[pk[2]]['maxAmount'] == 1
    assert SHP.Shop.contents(pk[1], 1) == [(APO.KEY, 20)] or SHP.Shop.contents(pk[1], 1) == [[APO.KEY, 20]]
    assert all(p in m.catalog for p in PAY.PRODUCTS['recallBattlePass'][1])
    events('return_of_hero')
    lst = {it['lootId'] for it in m.shop_list('extras')[1]['itemList']}
    assert pk[0] not in lst and pk[2] in lst
    events()
    items = {f['itemId']: f for n, f in pr.event_window_items()}
    assert not items['apotheosis']['visible'] and not items['recallBattlePass']['visible']
    lst = {it['lootId'] for it in m.shop_list('extras')[1]['itemList']}
    assert not any(p in lst for p in pk)
    print('menu items and shop: ok')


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


def session():
    events('kristallon_apotheosis', 'return_of_hero')
    pr = new_profile('ot')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        for name, f in (('VersionRequest', {'version': 'x'}), ('LoginRequest', {}), ('ReadyRequest', {'readyTypeStr': '', 'readyType': 1})):
            s.on_packet(name, 0, f, None)
        assert '0|A|BKAPO|0' in texts(sock.msgs)
        i = len(sock.msgs)
        s.on_packet('ApotheosisProgressRequest', 0, {}, None)
        s.on_packet('RecallBattlePassActionRequest', 0, {'action': 0, 'requestId': 3, 'specialId': 0}, None)
        s.on_packet('RecallBattlePassMissionRequest', 0, {'requestId': 4, 'specialId': RP.SPECIAL}, None)
        time.sleep(0.3)
        got = [n for n, f in sock.msgs[i:]]
        for want in ('ApotheosisProgressCommand', 'RecallBattlePassViewCommand', 'RecallBattlePassPointsInfoCommand',
                     'RecallBattlePassMissionInfoCommand'):
            assert want in got, (want, got)
    finally:
        if s.world:
            s.world.stop()
        events()
    print('session: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    apotheosis()
    return_pass()
    menu_shop()
    session()
    print('OK: Kristallon Apotheosis, Recall Battle Pass, menu items and shop, session')
    sys.stdout.flush()
    os._exit(0)
