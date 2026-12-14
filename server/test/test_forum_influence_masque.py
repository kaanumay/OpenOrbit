"""Findings from the official Turkish forum (board-tr FAQ): the Influence War (gate victory influence points -> Influence achievements) and the M.A.S.Q.U.E. Summit
(the Expo design in Kuiper); the 16 postponed old events: Referee-Bot and Space Cup (only CBO-100/CBR, FOOTBALL_BOX, the 11-strong
pirate group on 4-4), Pirate Raid (Uber boxes, respawn, points and ranking), Demaner Freighter Hunt (10 boxes, achievement), Hatching Out
(I-Hitac's eggs, I-Gygerthrall from the egg, Viral Boxes, VPP thresholds), Black Lightning Surge (double points on its own map,
progress rewards, ranking), Europa (participation and ranking), Saimon Rebellion and Astral Discovery (gate rewards, hunt boxes), quest chains
and the Plague Mutation Battle Pass (ticketed rewards). Result belgeler/forum_tr/_uygulama/ETK_YENI_A.json and ETK_YENI_B.json.

Usage: python -I test_forum_influence_masque.py
"""
import glob, json, os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import local_only                 # noqa: E402
import test_calendar as T       # (setup: profile, shop, gates)
import event_calendar as CAL               # noqa: E402
import achievement as ACV             # noqa: E402
import game                       # noqa: E402
import world as WD                # noqa: E402
import map_links as H                # noqa: E402
import event_maps as EVT     # noqa: E402
import event_points as OP           # noqa: E402
import quest as QU                # noqa: E402
import battle_pass as BPS        # noqa: E402

AID = 'achievement_event_battle-for-influence-points'
ROOT = os.path.join(HERE, '..', '..')
CBO, CBR = 'ammunition_laser_cbo-100', 'ammunition_rocketlauncher_cbr'


def only(*keys):
    CAL.configure(['x', '--event=' + ','.join(('none',) + keys)])
    ACV.set_events(game.achievement_groups())


class Always:
    """random.random() = 0: all the probabilities hold."""
    def __enter__(self):
        self.r = random.random
        random.random = lambda: 0.0

    def __exit__(self, *a):
        random.random = self.r


def world(pr, name):
    mid = next(m for m in range(1, 500) if H.name(m) == name)
    w = WD.World(pr, lambda m: None, lambda s: None, mid, None)
    w.hero = WD.Mover(10000, 6000)
    w.event.setup()
    return w


def flush(w):
    while w.timers:
        w.timers.pop(0)[1]()


def alive(w, tip):
    return [n for n in w.npcs.values() if n.alive and n.tip == tip]


def boxes(w, tip):
    return [b for b in w.boxes.values() if b['tip'] == tip and b.get('event')]


def influence():
    only('battle_for_influence')
    pr, m, k = T.setup('fy_influence')
    b = ACV.Achievements(pr, lambda s: None)
    pr.ach = b.event
    for _ in range(42):
        k.finish('kronos')                                   # 42 x 60 = 2,520 >= 2,500 (tier 1)
    assert ACV.state(pr)['score'][AID] == 2520
    k.finish('kronos', dispatch=True)                       # Dispatch does not count
    assert ACV.state(pr)['score'][AID] == 2520
    assert CAL.EVENTS['battle_for_influence']['influence']['hades'] == 40
    only()
    print('Influence War: gate victory points, Influence achievement, Dispatch does not count: OK')


def masque():
    only('masque_expo')
    pr, m, k = T.setup('fy_masque')
    rnd = random.random
    random.random = lambda: 0.99                             # the gate's own lucky rewards do not hold
    try:
        got = k.finish('streuner')[1]['chance']
    finally:
        random.random = rnd
    assert got[-1] in ('ship_yamato_design_yamato-expo2016', 'ship_defcom_design_defcom-expo2016'), got
    only()
    assert not [s for s in k.finish('streuner')[1]['chance'] if 'expo2016' in s]
    print('M.A.S.Q.U.E. Summit: Kuiper Expo design: OK')


# ------------------------------------------------------------------ Space Cup: Referee-Bot and the Roaming Football Pirates
REFEREE = {'x2': (350000, 512000, 1560, 819200, 1280), 'x3': (525000, 768000, 2340, 1228800, 1920), 'x4': (700000, 1024000, 3120, 1638400, 2560),
         '4x': (1050000, 1536000, 4680, 2457600, 3840), 'x5': (1400000, 2048000, 6240, 3276800, 5120),
         'x6': (2100000, 3072000, 9360, 4915200, 7680), 'x7': (2800000, 4096000, 12480, 6553600, 10240),
         'x8': (3500000, 5120000, 15600, 8192000, 12800)}


def referee():
    """BAG1-4, BAG6-6: the forum 135026 table, only CBO-100 and CBR, FOOTBALL_BOX (127757, the 2022 package)."""
    N = WD.CFG['types']
    for k, (hp, ep, honor, credits, uri) in REFEREE.items():
        t = N['event_referee_' + k]
        assert (t['hp'], t['reward']) == (hp, dict(ep=ep, honor=honor, credits=credits, uridium=uri)) and t['npc_id'] == 75, k
        assert t['ammo_only'] == [CBO, CBR] and t['aggressive']
    only('spacecup')
    pr, m, k = T.setup('fy_referee')
    w = world(pr, '1-3')
    (n,) = alive(w, 'event_referee_x3')
    for ammo in (None, 'ammunition_laser_ucb-100', 'ammunition_rocketlauncher_plt-2026'):
        w.hit_npc(n.id, 100000, 1, ammo=ammo)
    w.hit_npc(n.id, 0, 3, split=(5000, 5000))                # a mine does not work either
    assert n.hp == 525000, n.hp
    w.hit_npc(n.id, 100000, 1, ammo=CBO)
    w.hit_npc(n.id, 50000, 0, ammo=CBR)
    assert n.hp == 525000 - 150000, n.hp
    w.hit_npc(n.id, 10 ** 9, 1, ammo=CBO)
    flush(w)
    (b,) = boxes(w, 'FOOTBALL_BOX')
    assert sum(r[2] for r in b['event']['contents']) == 100 and b['event']['mod'] == 'one_of'
    assert {l for l, n_ in EVT.roll(b['event'])} <= {r[0] for r in b['event']['contents']}
    w4 = world(pr, '4-2')
    assert alive(w4, 'event_referee_4x') and not alive(world(pr, '1-1'), 'event_referee_x1') and not alive(world(pr, '5-1'), 'event_referee_4x')
    only()
    print('Referee-Bot: forum table, only CBO-100 / CBR deal damage, FOOTBALL_BOX, X-2..X-8 and 4-X: OK')


def pirate_group():
    """BAG6-7: 11 pirates every 10 minutes on 4-4; the next group only when all are dead."""
    only('spacecup')
    pr, m, k = T.setup('fy_group')
    w = world(pr, '4-4')
    e, now = w.event, time.time()
    e.next_tick = 0
    e.tick(now)
    st = e.state('spacecup')['group']
    first = list(st['members'])
    assert sorted(w.npcs[i].tip for i in first) == sorted(['115'] + ['113'] * 2 + ['112'] * 2 + ['114'] * 2 + ['111'] * 4)
    assert all(w.npcs[i].summoned for i in first)
    e.next_tick = 0
    e.tick(now + 700)                                       # 10 min passed but the group is alive: no new one
    assert st['members'] == first
    for i in first:
        w.hit_npc(i, 10 ** 10, 1)
    flush(w)
    e.next_tick = 0
    e.tick(now + 701)                                       # all died, and 10 min had also passed: a new group at once
    assert len(st['members']) == 11 and set(st['members']).isdisjoint(first)
    second = list(st['members'])
    for i in second:
        w.hit_npc(i, 10 ** 10, 1)
    flush(w)
    e.next_tick = 0
    e.tick(now + 800)                                       # died but 10 min since the last spawn have not passed
    assert st['members'] == []
    e.next_tick = 0
    e.tick(now + 1302)
    assert len(st['members']) == 11 and set(st['members']).isdisjoint(first)
    only()
    print('Space Cup: 11 Roaming Football Pirates on 4-4, the next group when destroyed and after 10 min: OK')


# ------------------------------------------------------------------ Pirate Raid
def raid():
    """BAG6-17: the Uber pirates' raid box, respawn, pirate points, ranking reward and title."""
    only('pirate_raid')
    pr, m, k = T.setup('fy_raid')
    w = world(pr, '5-1')
    n = w.spawn_npc_at('257', 10300, 6000)
    w.hit_npc(n.id, 10 ** 10, 1)
    flush(w)
    (b,) = boxes(w, 'UBERINTERCEPTOR_BOX')
    assert [r[2] for r in b['event']['contents']] == [60, 20, 20]
    bat = w.spawn_npc_at('256', 10300, 6000)
    w.hit_npc(bat.id, 10 ** 10, 1)
    flush(w)
    (b,) = boxes(w, 'UBERBATTLERAY_BOX')
    assert EVT.roll(b['event']) == [('resource_collectable_kyhalon', 5), ('resource_collectable_tetrathrin', 9)]
    assert WD.World.respawn_range(w.spawn_npc_at('255', 0, 0)) == [150, 150]
    assert WD.World.respawn_range(bat) == [300, 300] and WD.World.respawn_range(n) == WD.COMBAT['respawn_special']['uber']
    sysm = OP.EventPoints(pr, m, lambda s: None)
    titles = []
    sysm.titles = lambda t: titles.append(t) or []
    for npc in ('111', '257', '256', 'npc121'):
        sysm.on_kill(w, w.spawn_npc_at(npc, 0, 0), 0, 0)
    assert pr.d['event_points']['pirate_raid']['points'] == 1 + 4 + 32 + 10
    ucb = pr.ammo('ammunition_laser_ucb-100')
    only()
    msgs = sysm.tick(time.time())
    assert titles == ['title_pirateRaid-champion'] and pr.ammo('ammunition_laser_ucb-100') == ucb + 100000
    conf = [f for c, f in msgs if c == 'EventRewardConfirmationCommand']
    assert conf and conf[0]['ranking'] == 1 and 'pirate_raid' not in pr.d['event_points']
    assert WD.World.respawn_range(w.spawn_npc_at('255', 0, 0)) == WD.COMBAT['respawn_special']['uber']     # the event ended
    print('Pirate Raid: Uber boxes, 150/300 s, pirate points, 1st place reward and Raid Warlord: OK')


# ------------------------------------------------------------------ Demaner
def demaner():
    """BAG6-10: Freighter (forum 132357), 10 Special Demaner Boxes, the small Demaner's 30% box, the EVENT_DEMANER_HUNT achievement."""
    t = WD.CFG['types']['event_demaner_freighter']
    assert (t['hp'], t['shield'], t['speed'], t['damage'], t['npc_id'], t['model']) == (20000000, 180000000, 120, 15000, 116, '126')
    only('demaner_hunt')
    pr, m, k = T.setup('fy_demaner')
    b = ACV.Achievements(pr, lambda s: None)
    pr.ach = b.event
    w = world(pr, '2-5')
    (f,) = alive(w, 'event_demaner_freighter')
    assert len(alive(w, 'event_demaner')) == 4
    assert WD.World.respawn_range(f) == [1200, 1200]
    w.hit_npc(f.id, 10 ** 10, 1)
    flush(w)
    bx = boxes(w, 'DEMANER_BOX')
    assert len(bx) == 10 and len({(b_['x'], b_['y']) for b_ in bx}) == 10
    got = [l for l, n in EVT.roll(bx[0]['event'])]
    assert got[-1] in ('currency_uridium', 'resource_logfile', 'ammunition_laser_rb-214', 'ammunition_rocket_plt-2021'), got
    skylab = {a: v for a, v in ACV.state(pr)['score'].items() if 'demaner' in a}
    assert skylab and all(v == 1 for v in skylab.values()), skylab
    with Always():
        d = alive(w, 'event_demaner')[0]
        w.hit_npc(d.id, 10 ** 10, 1)
        flush(w)
    assert len(boxes(w, 'DEMANER_INVADER_BOX')) == 1
    only()
    print('Demaner Freighter Hunt: forum values, 10 boxes, small Demaner box, achievement: OK')


# ------------------------------------------------------------------ Hatching Out
def hatching():
    """BAG6-20: I-Hitac drops a 90 s egg every 30 s, from the egg 50% 2-5 I-Gygerthrall, Viral Boxes, VPP (box, gate 160) and the
    20,000 resetting thresholds."""
    only('hatching_out')
    pr, m, k = T.setup('fy_hatch')
    w = world(pr, '3-6')
    w.grant = m.reward
    (h,) = alive(w, 'event_i_hitac')
    assert len(alive(w, 'event_i_egg')) == 4
    e, now = w.event, time.time()
    e.next_tick = 0
    e.tick(now)
    e.next_tick = 0
    e.tick(now + 31)
    kids = [w.npcs[i] for i in h.children if i in w.npcs]
    assert len(kids) == 1 and kids[0].tip == 'event_i_egg' and abs(kids[0].ab['lifetime'] - (now + 31 + 90)) < 1
    egg = kids[0]
    with Always():
        w.hit_npc(egg.id, 10 ** 9, 1)
        flush(w)
    g = alive(w, 'event_i_gygerthrall')
    assert 2 <= len(g) <= 5 and all(x.engaged and x.summoned for x in g)
    (bx,) = boxes(w, 'VIRAL_BOX_AAA')
    with Always():
        rolled = dict(EVT.roll(bx['event']))
    assert rolled['olay_puani:hatching_out'] == 1 and 'resource_ore_prometium' in rolled
    w.hit_npc(g[0].id, 10 ** 9, 1)
    flush(w)
    assert boxes(w, 'VIRAL_BOX_AA')
    w.hit_npc(h.id, 10 ** 10, 1)
    flush(w)
    (a,) = boxes(w, 'VIRAL_BOX_A')
    assert [r[:2] for r in a['event']['contents'][:2]] == [['olay_puani:hatching_out', 50], ['olay_puani:hatching_out', 25]]
    msgs = w.grant_loot('olay_puani:hatching_out', 50)
    assert any('EPP|50' in str(x) for x in msgs) and pr.d['event_points']['hatching_out']['progress'] == 50
    k.finish('alpha')
    assert pr.d['event_points']['hatching_out']['progress'] == 210
    k.finish('beta', dispatch=True)                         # the shipment does not count
    assert pr.d['event_points']['hatching_out']['progress'] == 210
    got = []
    give = lambda l, n: got.append((l, n)) or []
    OP.add(pr, 'hatching_out', 790, give)
    assert got == [('resource_extra-energy', 100)]
    OP.add(pr, 'hatching_out', 19000, give)
    assert got[-1] == ('equipment_weapon_laser_lf-4', 1) and len(got) == 7          # 1 + 1 + 2 + 2 + 1 items
    st = pr.d['event_points']['hatching_out']
    assert (st['progress'], st['threshold']) == (0, 0)            # when the bar fills, from the start
    only()
    assert OP.add(pr, 'hatching_out', 100, give) == []       # the event ended
    print('Hatching Out: egg lifetime, I-Gygerthrall, Viral Boxes, VPP (box, gate, no Dispatch), thresholds and reset: OK')


# ------------------------------------------------------------------ Black Lightning Surge
def surge():
    """BAG6-15: double points on its own company map, Progress Points, five rewards (once), ranking reward."""
    only('blacklight_surge')
    pr, m, k = T.setup('fy_surge')
    pr.d['pilot']['factionId'] = 1
    got = []
    give = lambda l, n: got.append((l, n)) or []
    bl1 = next(i for i in range(1, 500) if H.name(i) == 'BL-1')
    m28 = next(i for i in range(1, 500) if H.name(i) == '2-8')
    OP.on_kill(pr, bl1, 175, give)
    OP.on_kill(pr, m28, 175, give)
    st = pr.d['event_points']['blacklight_surge']
    assert (st['points'], st['progress']) == (4 + 2, 40)
    OP.add(pr, 'blacklight_surge', 3250, give)
    assert got == [('ammunition_specialammo_sr-5', 100)]
    OP.add(pr, 'blacklight_surge', 400000, give)
    assert got[-2:] == [('ship_centurion_design_centurion-tyrannos', 1), ('resource_premium-weeks-2', 1)] and len(got) == 7
    OP.add(pr, 'blacklight_surge', 400000, give)
    assert len(got) == 7                                     # does not reset
    sysm = OP.EventPoints(pr, m, lambda s: None)
    titles = []
    sysm.titles = lambda t: titles.append(t) or []
    only()
    sysm.tick(time.time())
    assert titles == ['title_blacklightSurge-champion'] and 'blacklight_surge' not in pr.d['event_points']
    print('Black Lightning Surge: double points on its own map, progress rewards once, ranking title: OK')


def europa():
    """ARAYUZ-6: everyone who logs in during the event gets Europa Vanguard and the participation reward, 1st in the ranking: Europa Conqueror."""
    only('europa_ranking')
    pr, m, k = T.setup('fy_europa')
    sysm = OP.EventPoints(pr, m, lambda s: None)
    titles = []
    sysm.titles = lambda t: titles.append(t) or []
    assert sysm.tick(time.time()) == [] and pr.d['event_points']['europa_ranking']['joined']
    u = pr.d['pilot']['uridium']
    only()
    sysm.next = 0
    msgs = sysm.tick(time.time())
    assert titles == ['title_europa-202510-2', 'title_europa-202510-1']
    assert pr.d['pilot']['uridium'] >= u + 100000 + 1000000
    assert [c for c, f in msgs if c == 'EventRewardConfirmationCommand']
    sysm.next = 0
    assert sysm.tick(time.time()) == []                      # once
    p = CAL.EVENTS['europa_ranking']['periods'][0]
    assert p == ['2025-10-29 11:00', '2025-11-28', 'single']                 # a new server event: does not repeat every 52 weeks
    CAL.configure(['x'])                                                    # by the calendar
    at = lambda *d: CAL.is_active('europa_ranking', time.mktime(d + (12, 0, 0, 0, 0, -1)))
    assert at(2025, 11, 1) and not at(2025, 10, 28) and not at(2026, 11, 1)
    only()
    print('Europa: participation reward and title, 1st place reward, once: OK')


# ------------------------------------------------------------------ Saimon Rebellion and Astral Discovery
def saimon():
    """BAG6-19: Alpha Ocean Pusat diroit 100% (does not repeat), Beta P.E.T. 75%, Gamma ship 50%; Saimon Box X-1..X-8."""
    only('saimon_rebellion')
    pr, m, k = T.setup('fy_saimon')
    with Always():
        got = k.finish('alpha')[1]['chance']
    assert 'drone_designs_drone-pusat-ocean' in got, got
    ch = {s['gates'][0]: (s['choice'][0][0], s['probability']) for s in CAL.EVENTS['saimon_rebellion']['gate_reward']}
    assert ch == {'alpha': ('drone_designs_drone-pusat-ocean', 1.0), 'beta': ('pet_designs_pet-pusat-ocean', 0.75),
                  'gamma': ('ship_pusat_design_pusat-ocean', 0.5), 'zeta': ('recipe_blueprint-pusat-legend', 0.25)}
    w = world(pr, '1-1')
    assert len(boxes(w, 'SAIMON_REBELLION')) == 3
    assert sum(r[2] for r in boxes(w, 'SAIMON_REBELLION')[0]['event']['contents']) == 100
    with Always():                                           # 0.015% Legend Spectrum plan box from the Saimon
        n = w.spawn_npc_at('75', 10300, 6000)
        w.hit_npc(n.id, 10 ** 9, 1)
        flush(w)
    (b,) = boxes(w, 'LEGEND_SPECTRUM_BP_BOX')
    assert EVT.roll(b['event']) == [('recipe_blueprint-spectrum-legend', 1)] and b['event']['probability'] == 0.00015
    only()
    print('Saimon Rebellion: Ocean Pusat gate rewards, Saimon Box (14 items, 100%): OK')


def astral():
    """BAG3-12: the Alpha/Beta/Gamma special reward Inferno designs (10,000 U if an owned one comes out), the WIZ-X conversion, Sun Boxes."""
    only('astral_discovery')
    pr, m, k = T.setup('fy_astral')
    inferno = [r[0] for r in CAL.EVENTS['astral_discovery']['gate_reward'][0]['choice']]
    with Always():
        first = k.finish('alpha')[1]['chance']
        assert set(first) & set(inferno), first
        for d in inferno:                                    # owns all four: 10,000 U instead of the design that came out
            m.reward(d, 1)
        u = pr.d['pilot']['uridium']
        second = k.finish('beta')[1]['chance']
    assert 'currency_uridium' in second and not set(second) & set(inferno), second
    assert pr.d['pilot']['uridium'] >= u + 10000
    import combat_items as CIT
    assert CIT.ROCKETS['ammunition_specialammo_wiz-x']['look_chances']['astral_discovery'] == [240, 241, 390, 540]
    assert len(boxes(world(pr, '5-2'), 'SOLAR_CLASH')) == 3
    for q in (506649, 506650, 506651, 506652, 512653, 512654):
        assert 'astral_discovery' in QU.QUESTS[q]['event'] and QU.event_open(QU.QUESTS[q])
    only()
    print('Astral Discovery: Inferno special reward and uridium, WIZ-X, Sun Boxes, quests: OK')


# ------------------------------------------------------------------ quest chains
def quests():
    """BAG6-11, BAG6-19, BAG3-6, BAG6-15: the forum's quests with the client's ids; given while the event is open."""
    ids = {'saimon_rebellion': list(range(506156, 506161)),
           'tenth_anniversary': [q for q in range(506201, 506230) if q not in (506210, 506211, 506212, 506214, 506215, 506216, 506222)]
           + [512210, 512211, 512212, 512214, 512215, 512216],
           'plague_mutation': list(range(506248, 506268)) + list(range(512248, 512268)),
           'blacklight_surge': list(range(517306, 517316))}
    for ev, qs in ids.items():
        for q in qs:
            assert QU.QUESTS[q]['event'] == [ev], q
        only(ev)
        assert all(QU.event_open(QU.QUESTS[q]) for q in qs)
        only()
        assert not any(QU.event_open(QU.QUESTS[q]) for q in qs)
    Q = QU.QUESTS
    assert Q[506157]['previous'] == [506156] and Q[506159]['repeat'] == 'daily' and Q[506158]['repeat'] == 'event'
    assert Q[506249]['previous'] == [506248] and Q[512267]['previous'] == [512266] and Q[512267]['repeat'] == 'daily'
    assert Q[506207]['previous'] == [506224] and Q[517306]['level'] == 17 and Q[512210]['level'] == 12
    assert QU.maps_for('Quarantine Zone', 1) == [229] and QU.maps_for('own X-BL', 2) == [next(i for i in range(1, 500) if H.name(i) == 'BL-2')]
    sub = Q[506218]['root']['modifier'][0]['condition']['subConditions'][0]['matches']
    assert sub == ['10500', '6750', '500'], sub                # 67.5 -> 6750 (integer)
    print('Quests: Saimon 5, 10th Anniversary 28, Epidemic 40, Black Lightning 10; chains, logs, Quarantine Zone: OK')


# ------------------------------------------------------------------ Plague Mutation Battle Pass
def plague():
    """BAG3-7: 22 targets, the normal reward on collecting, the ticketed reward (bpReward) when the Battle Pass is bought; no key and no exchange."""
    only('plague_mutation')
    pr, m, k = T.setup('fy_plague')
    b = BPS.BattlePass(pr, lambda x: None)
    b.m = m
    m.tickets = (None, b, None)
    msgs = b.login_msgs()
    info = next(f for c, f in msgs if c == 'BattlePassInfoCommand')
    assert info['filename'] == 'pass_offline_plague_mutation.xml' and len(info['battlePassQuestModuleList']) == 22
    assert next(f for c, f in msgs if c == 'BattlePassKeyExchangeInfoCommand')['rewardList'] == []
    for _ in range(50):
        b.event('kill', npc=161)                             # Wipe the Floor: 50 Plagued Kristallin
    assert 500507 in pr.d['battle_pass']['done']
    ucb, io = pr.ammo('ammunition_laser_ucb-100'), pr.resource('resource_collectable_indoctrineoil')
    b.collect()
    assert pr.ammo('ammunition_laser_ucb-100') == ucb + 1500 and pr.resource('resource_collectable_indoctrineoil') == io
    m.reward('resource_battle-pass', 1)                      # a ticket bought later: the ticketed reward of a collected target
    assert pr.resource('resource_collectable_indoctrineoil') == io + 20 and pr.ammo('ammunition_mine_im-01') >= 100
    assert pr.resource(BPS.KEY) == 0
    for _ in range(100):
        b.event('kill', npc=155)                             # Whittling Small Fry
    b.collect()
    assert pr.resource('resource_collectable_indoctrineoil') == io + 20 + 10 + 20
    x = open(os.path.join(ROOT, 'server', 'cdn', 'xml', 'events', 'battlepass', 'pass_offline_plague_mutation.xml'), encoding='utf8').read()
    assert x.count('<objective ') == 22 and 'window_objectives_bp_ttip_bpReward-500507' in x and 'battle-pass-key' not in x.split('<flv')[0]
    only()
    print('Plague Mutation Battle Pass: 22 targets, normal and ticketed rewards, no key: OK')


def plague_map():
    """BAG3-6: Epidemic's Gygerthralls on X-3/X-4, Plagued Gygerthrall from the Plagued Kristallin on X-6."""
    only('plague_mutation')
    pr, m, k = T.setup('fy_plague_h')
    assert len(alive(world(pr, '1-3'), 'event_gygerthrall')) == 5
    assert len(alive(world(pr, '2-4'), 'event_plagued_kristallin')) == 2      # forum 154610: on X-4/X-5 only during the event
    w = world(pr, '1-6')
    n = w.spawn_npc_at('252', 10300, 6000)
    w.hit_npc(n.id, 10 ** 9, 1)
    flush(w)
    assert len(alive(w, 'event_plagued_gygerthrall')) == 1
    only()
    print('Epidemic: Gygerthrall and Plagued Gygerthrall: OK')


# ------------------------------------------------------------------ data: item ids in the client
def ids():
    items = {}
    for f in glob.glob(os.path.join(ROOT, 'belgeler', 'istemci', 'metinler', 'loc_en', 'resource_items.json')):
        items.update(json.load(open(f, encoding='utf8')))
    ok = lambda l: l.startswith(('currency_', 'olay_puani:')) or 'items_%s_fullname' % l in items
    bad = set()
    for k in ('saimon_rebellion', 'pirate_raid', 'demaner_hunt', 'hatching_out', 'blacklight_surge', 'astral_discovery',
              'europa_ranking', 'plague_mutation', 'spacecup'):
        e = json.dumps(CAL.EVENTS[k])
        bad |= {l for l in __import__('re').findall(r'"((?:ammunition|resource|equipment|ship|drone|pet|tech|booster|currency|olay_puani)[^"]*)"', e)
                if not ok(l)}
    for q in list(range(506156, 506161)) + list(range(506201, 506230)) + list(range(506248, 506268)) + list(range(512210, 512217)) \
            + list(range(512248, 512268)) + list(range(517306, 517316)):
        for r in QU.QUESTS.get(q, {}).get('rewards', []):
            l = r[0] if isinstance(r, list) else r.get('lootId')
            if not ok(l):
                bad.add(l)
    for r in BPS.PASSES['plague_mutation']['rewards'].values():
        bad |= {l for l, n in r['reward'] + r.get('ticket_reward', []) if not ok(l)}
    assert not bad, bad
    print('Item ids in the client: OK')


def main():
    influence()
    masque()
    referee()
    pirate_group()
    raid()
    demaner()
    hatching()
    surge()
    europa()
    saimon()
    astral()
    quests()
    plague()
    plague_map()
    if not local_only.missing('belgeler/istemci/metinler/loc_en/resource_items.json'):
        ids()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
