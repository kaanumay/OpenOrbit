"""O4 - big PvE content test (roadmap O4, 2026-10-18; without a client):
- Vortex of Greed: sessions (09/13/20, double session, "always open"), the X-1 portal (level 13), the map run: waves (15 boxes, aliens
  topped up to 12/6/3, earlier boxes vanish), money boxes (the P.E.T. cannot collect), Deadly Battleray and the treasure owner, evacuation zones
  (10 s), crediting to the account (double, Vanguard, weekly limit, treasure reward), money dropping on death (Vanguard 30%), the death screen's
  STRIKE_AND_EXIT option (10 s), session end, the shop (list, taking, period limits, Vanguard March), the end of the event;
- Treacherous Domain: windows, the X-1/X-8 portal, preparation (Harbinger, Dreadfyre Box), the Fortress and Guardians (phase 1 takes no damage,
  a Guardian falls at 1 HP, shields 25% each), phases 2-4, progress rewards (3 per day), tiers, the last hit and titles, fleeing,
  virtual ranking, Info/Raid/Rank commands, the parts go to honor when the event ends;
- Mimesis Mutiny: expedition hours and "always open", entry with an Escort Key, the expedition: ship health, the protection zone (radiation hook, POI),
  waves and points at the waypoints, shots aimed at the ship, arrival and the expedition tier reward, time and the ship's destruction, the Freighter
  Protection daily key, the ranking table (RankRewardRequest 5);
- world hooks: the box's collection function, health floor, damage reduction and its counter, ammunition bonus, death screen; the size of maps 430-445.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_pve_content.py
"""
import datetime, json, math, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_o4_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import event_gate as EKP   # noqa: E402
import rankings as RK         # noqa: E402
import shop as SHP           # noqa: E402
import vortex as VG           # noqa: E402
import world_boss as WB    # noqa: E402
import mimesis as MM          # noqa: E402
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


def new_profile(name, level=25, map_id=5):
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


def world(pr, map_id=5):
    sent = []
    w = world_module.World(pr, lambda m: sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, None)
    return w, sent


class Gate:                     # portal window: go(target, position)
    def __init__(self):
        self.went = None

    def __call__(self, dest, pos=None):
        self.went = (dest, pos)


def kill(w, n):
    with w.lock:
        return w.kill(n)


# ------------------------------------------------------------------ world hooks and maps
def hooks():
    assert H.map_size(430) == (42000, 26200) and H.map_size(445) == (42000, 26200)        # client 1.1.120: the Frozen Labyrinth block is live again (scaleFactor 2)
    assert H.map_size(446) == (21000, 13100)
    assert H.map_size(16) == (42000, 26200)
    pr = new_profile('hook')
    w, sent = world(pr, 6)
    with w.lock:
        n = w.spawn_npc_at('84', 1000, 1000)
    # health floor and hook
    hits, floor = [], []
    n.hp_floor = 1
    n.at_floor = lambda x: floor.append(x.id)
    n.damage_hook = hits.append
    w.hit_npc(n.id, 10 ** 7, 1)
    assert n.alive and n.hp == 1 and floor == [n.id] and hits
    # damage reduction
    n.hp_floor = 0
    n.hp, n.shield = 100000, 0
    n.damage_reduction = lambda: 1.0
    w.hit_npc(n.id, 5000, 1)
    assert n.hp == 100000
    n.damage_reduction = lambda: 0.5
    w.hit_npc(n.id, 5000, 1)
    assert n.hp == 97500
    # ammunition bonus
    n.d = dict(n.d, ammo_multiplier={'ammunition_laser_ucb-100': 100})
    big = w.laser_damage('ammunition_laser_ucb-100', n)[0]
    small = w.laser_damage('ammunition_laser_lcb-10', n)[0]
    assert big > small * 20
    # the box's collection function, the P.E.T. cannot collect
    with w.lock:
        h = w.drop_box('SAE_SMALL_BOX', 2000, 2000, None, 60)
    got = []
    w.boxes[h]['al'] = lambda b: got.append(1) or [GALAXY.screen('x')]
    w.boxes[h]['no_pet'] = True
    assert w.take_box(h, by_pet=True) is False and h in w.boxes
    assert w.take_box(h) and got == [1] and h not in w.boxes
    w.stop()
    print('world hooks: OK')


# ------------------------------------------------------------------ Vortex of Greed
def vortex():
    D = VG.D
    # sessions
    o = VG.session(ts(2026, 10, 13, 20, 5))                  # Tuesday 20:05: double session
    assert o[0] and o[3] and o[2] - o[1] == 900
    o = VG.session(ts(2026, 10, 14, 9, 14))                  # Wednesday 09:14
    assert o[0] and not o[3]
    o = VG.session(ts(2026, 10, 14, 10, 0))
    assert not o[0] and o[4] == ts(2026, 10, 14, 13, 0)
    SET._state['d'] = {'session_always_open': True}
    assert VG.session(ts(2026, 10, 14, 10, 7))[0]
    SET._state['d'] = {}
    events('vortex_of_greed')
    pr = new_profile('vog', level=12)
    m = shop(pr)
    v = VG.Vortex(pr, m, EKP.EventGates(pr, lambda s: None), lambda s: None)
    titles = []
    v.titles = lambda k: titles.append(k) or []
    st = game.TEMPLATE.station(5)
    gates = v.portals(5, st)
    assert gates and gates[0]['windowed'] == 'vortex' and not v.portals(6, game.TEMPLATE.station(6))
    w, sent = world(pr, 5)
    go = Gate()
    v.portal_window(gates[0], w, go)
    assert go.went is None                                   # level 12
    pr.d['pilot']['level'] = 15
    SET._state['d'] = {'session_always_open': True}
    v.portal_window(gates[0], w, go)
    assert go.went and go.went[0] == VG.MAP
    w.stop()
    # map run
    pr.d['position'].update(mapId=VG.MAP, x=10000, y=6500)
    w, sent = world(pr, VG.MAP)
    with w.lock:
        msgs = rts(v.attach(w))
    run = w.gate
    assert isinstance(run, VG.VogRun) and names(msgs) == ['StrikeAndExitScoreCommand', 'StrikeAndExitMapInfoCommand']
    now = time.time()
    run.start = now - 1
    run.end = now + 899
    run.next_wave = now - 1
    with w.lock:
        run.tick(now)
    assert len(run.wave_boxes) == 15 and run.counts() == [12, 6, 3]
    info = rt(*run.map_info(now))
    assert info['npcTypes'] == [551, 552, 553] and info['boxRemainingQuantity'] == 15 and info['bossType'] == 554
    first = set(run.wave_boxes)
    b0 = next(iter(first))
    assert w.take_box(b0) and run.score == D['box_sc']
    ints = [w.npcs[i] for i in run.npcs if w.npcs[i].d['npc_id'] == 551]
    with w.lock:
        w.kill(ints[0])
        out = run.on_kill(ints[0], 3000, 3000)
    coin = [h for h, b in w.boxes.items() if b['tip'] == 'SAE_MEDIUM_BOX']
    assert coin and w.take_box(coin[0]) and run.score == D['box_sc'] + 20
    run.next_wave = now
    with w.lock:
        run.tick(now + 0.1)
    assert not (first - {b0}) & set(w.boxes) and run.counts() == [12, 6, 3]      # earlier boxes vanished, aliens topped up
    # boss and treasure
    run.start = now - 601
    with w.lock:
        run.tick(now)
    assert run.boss_id and 'strikeandexit_message_boss_spawn' in texts(sent)
    boss = w.npcs[run.boss_id]
    assert boss.model == '115' and boss.d['npc_id'] == 554 and boss.d['hp'] == int(world_module.CFG['types']['npc121']['hp'] * 1.5)
    with w.lock:
        out = rts(run.on_kill(boss, 100, 100))
    assert run.holder and 'strikeandexit_message_user_bounty' in texts(out)
    assert rt(*run.map_info())['spotLightUserName'] == pr.d['pilot']['userName']
    # evacuation zones: 2 at the 8th minute, 1 at the 10th (start 601 s ago: all three)
    assert len(run.zones) == 3 and 'strikeandexit_message_escape_zone_spawn' in texts(sent)
    # not on the minimap and drawn only in sight: the nearest one's distance and direction (player report 2026-11-02: "no way to extract")
    assert 'Nearest evacuation zone: ' in texts(sent)
    x0, y0, _ = run.zones[0]
    zones, run.zones = run.zones, run.zones[:1]
    assert run.zone_hint(x0 - 4000, y0, time.time()) == []                                   # again only 30 s later
    run.next_hint = 0
    assert 'Nearest evacuation zone: 4,000 units to the east.' in texts(run.zone_hint(x0 - 4000, y0, time.time()))
    run.next_hint = 0
    assert 'units to the north.' in texts(run.zone_hint(x0, y0 + 4000, time.time()))
    run.zones = zones
    zx, zy, _ = run.zones[0]
    w.hero = world_module.Mover(zx, zy)
    run.score = 1000
    run.double = True
    pr.add_resource(D['vip_item'], 1)                         # Vanguard: x1.5
    changed = []
    v.change_map = lambda *a: changed.append(a)
    w.later = lambda sec, fn: fn()
    with w.lock:
        run.tick(time.time())
        run.inside_since = time.time() - 11
        run.tick(time.time())
    assert run.left and changed and changed[0][2] == 'station'
    assert pr.resource(VG.COIN) == 3000 + 500 and v.st['earnings'] == 3500                # 1,000 x2 x1.5 + treasure 500
    assert pr.resource('resource_collectable_cryo-nano-coolant') == 1 and titles == ['title_strikeandexit-aug2025']
    # weekly limit
    v.st['earnings'] = D['vip_limit'] - 100
    out = rts(v.credit(1000, False))
    assert v.st['earnings'] == D['vip_limit'] and 'strikeandexit_message_coin_limit' in texts(out)
    w.stop()
    # death: the money drops (Vanguard keeps 30%), the death screen
    pr.d['position'].update(mapId=VG.MAP, x=10000, y=6500)
    w, sent = world(pr, VG.MAP)
    with w.lock:
        v.attach(w)
    run = w.gate
    run.score = 1000
    with w.lock:
        w.hero_death([])
    ship_box = [b for b in w.boxes.values() if b['tip'] == 'SAE_SHIP_BOX']
    assert run.score == 300 and ship_box
    opts = rt('KillScreenPostCommand', dict(killerName='', killerEpppLink='', playerShipAlias=pr.ship_look(),
                                            cause=world_module.mod('DestructionTypeModule', cause=4), options=w.repair_options()))['options']
    kinds = sorted(o_['repairType']['repairTypeValue'] for o_ in opts)
    assert kinds == [world_module.REPAIR_BASE, VG.REPAIR_SAE]
    w.kill_screen_repair({'selection': {'repairTypeValue': VG.REPAIR_SAE}})
    assert w.hero_dead                                        # 10 s not up
    w.death_time = time.time() - 11
    w.kill_screen_repair({'selection': {'repairTypeValue': VG.REPAIR_SAE}})
    assert not w.hero_dead and pr.d['ship']['hitPoints'] == pr.d['ship']['hitMax']
    # session end: what is carried is lost
    run.end = time.time() - 1
    run.score = 50
    with w.lock:
        run.tick(time.time())
    assert run.left and run.score == 0 and 'StrikeAndExitRemoveScoreCommand' in names(sent)
    w.stop()
    # shop
    pr.add_resource(VG.COIN, 2000 - pr.resource(VG.COIN))
    lst = rts(v.handle('ExchangeShopRequest', {'eId': 0, 'eventName': 'StrikeAndExit', 'action': 0, 'shopId': ''}))[0][1]
    assert [i['eid'] for i in lst['items']] == list(range(1, 10)) and lst['assets'][0]['amount'] == 2000 and lst['shopId'] == '2'   # + ABR, 6 resonators (1.1.119)
    out = rts(v.handle('ExchangeShopRequest', {'eId': 1, 'eventName': 'StrikeAndExit', 'action': 1, 'shopId': '2'}))
    assert pr.resource('resource_collectable_cryo-nano-coolant') == 2 and pr.resource(VG.COIN) == 2000 - 887     # FAQ 2026: 887 SC
    assert out[0][1]['items'][0]['limit'] == 1
    for _ in range(6):
        pr.add_resource(VG.COIN, 887)
        v.handle('ExchangeShopRequest', {'eId': 1, 'eventName': 'StrikeAndExit', 'action': 1, 'shopId': '2'})
    assert pr.resource('resource_collectable_cryo-nano-coolant') == 4                  # monthly 3 (FAQ 2026)
    market = rts(v.handle('ExchangeShopRequest', {'eId': 0, 'eventName': 'StrikeAndExitVIP', 'action': 0, 'shopId': ''}))[0][1]
    assert market['isVIPShop'] and market['isVIP'] and len(market['items']) == 17
    info = rts(v.handle('StrikeAndExitInfoRequest', {}))[0][1]
    assert info['vip'] and info['StellarCoinLimit'] == D['vip_limit'] and info['inSession']
    # the event ended: Vanguard drops
    events()
    v.tick(time.time())
    assert pr.resource(D['vip_item']) == 0
    SET._state['d'] = {}
    print('Vortex of Greed: OK')


# ------------------------------------------------------------------ Treacherous Domain
def world_boss():
    D = WB.D
    o = WB.window(ts(2026, 6, 20, 16, 10))
    assert o[0] and o[2] - o[1] == 1800
    assert not WB.window(ts(2026, 6, 20, 17, 0))[0]
    events('world_boss')
    SET._state['d'] = {'session_always_open': True}
    pr = new_profile('wb')
    m = shop(pr)
    b = WB.WorldBoss(pr, m, EKP.EventGates(pr, lambda s: None), lambda s: None)
    titles = []
    b.titles = lambda k: titles.append(k) or []
    assert b.portals(5, game.TEMPLATE.station(5)) and b.portals(8 if H.map_class(8) == 'X-8' else
                                                               next(mm for mm in H.NAMES if H.map_class(mm) == 'X-8' and H.company(mm) == 2),
                                                               {'posX': 1000, 'posY': 1000})
    # Info + delayed Raid/Rank
    later = []
    b.send = lambda ms: later.extend(ms)
    info = rts(b.handle('PublicWorldBossRequest', {'action': 0}))[0][1]
    assert len(info['publicWorldBossTierList']) == 20 and info['raiding'] and info['currTier'] == 0
    time.sleep(0.7)
    rts(later)
    assert names(later) == ['PublicWorldBossRaidCommand', 'PublicWorldBossRankCommand']
    assert [r['intensity'] for r in later[0][1]['raidlist']] == [1, 2, 3, 4, 5] and len(later[1][1]['ranklist']) == 8
    # preparation: Harbingers, box (the window just opened)
    real_window = WB.window
    WB.window = lambda now=None: (True, time.time(), time.time() + 1800, time.time() + 1800)
    pr.d['position'].update(mapId=WB.MAP, x=10500, y=8000)
    w, sent = world(pr, WB.MAP)
    with w.lock:
        msgs = rts(b.attach(w))
    run = w.gate
    assert isinstance(run, WB.WbRun) and run.phase == 'prep' and len(run.harbingers) == D['harbinger_prep']
    assert 'MapAddPOICommand' in names(msgs) and any(g['gateId'] == WB.EXIT_ID for g in w.gates)
    run.buff_box(10500, 8000)
    bh = [h for h, x in w.boxes.items() if x['tip'] == 'DREADFYRE_HARBINGER_BOX'][0]
    assert w.take_box(bh)
    # the Fortress comes: phase 1
    run.boss_at = time.time() - 1
    with w.lock:
        run.tick(time.time())
    f = run.fortress
    assert run.phase == 1 and f and len(run.guardians) == 4 and not run.harbingers
    assert f.model == 'DREADFYRE_FORTRESS' and f.d['npc_id'] == 501 and f.d['ammo_multiplier']['ammunition_laser_ucb-100'] == 6
    hp0 = f.hp + f.shield
    w.hit_npc(f.id, 10 ** 6, 1)
    assert f.hp + f.shield == hp0                              # phase 1: takes no damage
    for g in run.guardians:
        w.hit_npc(g.id, 10 ** 9, 1)
        assert g.alive and g.hp == 1 and g.downed
    assert run.phase == 2 and len(run.harbingers) == 4 * D['harbinger_summon']             # a summon on the first hit
    # phase 2: Guardian shield
    run.revive_guardians(1)
    assert abs(f.damage_reduction() - 0.25) < 1e-9
    for g in run.guardians:
        if not g.downed:
            w.hit_npc(g.id, 10 ** 9, 1)
    assert f.damage_reduction() == 0
    # progress reward (10%) and phase 3 (50%)
    u0 = pr.d['pilot']['uridium']
    f.damage_hook(int(run.fortress_max() * 0.1))
    assert '1' in b.st['claimed'] and pr.d['pilot']['uridium'] >= u0 + 100
    f.hp = int(f.d['hp'] * 0.4)
    f.shield = 0
    f.damage_hook(1)
    assert run.phase == 3 and 0.5 in run.mines_done and 0.8 in run.mines_done
    f.hp = int(run.fortress_max() * 0.05)
    f.damage_hook(1)
    assert run.phase == 4 and all(not g.downed and g.hp_floor == 0 for g in run.guardians)
    for g in list(run.guardians):
        w.hit_npc(g.id, 10 ** 9, 1)
    assert not any(g.alive for g in run.guardians)
    # tier
    b.st['total'] = 0
    out = b.add_damage(b.tier_need(1) + 1)
    assert b.st['tier'] == 1
    # last hit
    with w.lock:
        w.kill(f)
        out = rts(run.on_kill(f, 0, 0))
    assert run.phase == 'finished' and 'title_worldboss_kill_june2026' in titles and 'title_worldboss_rank_1_june2026' in titles
    assert pr.ammo('ammunition_laser_ucb-100') >= 777 and 'log_msg_worldboss_boss_killed' in texts(out)
    w.stop()
    # Fortress already fell in this window: re-entering does not respawn the boss (no second rewards)
    assert b.st['done_end'] > time.time()
    wx, _ = world(pr, WB.MAP)
    with wx.lock:
        b.attach(wx)
    assert b.run is None and wx.gate is None
    wx.stop()
    b.st.pop('done_end')                                      # a new window
    # leaving and returning in the same window the fight continues (health, fallen Guardians, phase)
    w, sent = world(pr, WB.MAP)
    with w.lock:
        b.attach(w)
    run = w.gate
    run.boss_at = time.time() - 1
    with w.lock:
        run.tick(time.time())
    for g in run.guardians:
        w.hit_npc(g.id, 10 ** 9, 1)
    f = run.fortress
    f.hp = f.d['hp'] // 2
    run.dealt = 12345
    w2, _ = world(pr, 5)
    b.attach(w2)                                              # left the map
    assert b.saved and b.saved['phase'] == 2
    w.stop()
    w3, sent3 = world(pr, WB.MAP)
    with w3.lock:
        b.attach(w3)
    r3 = w3.gate
    assert r3.phase == 2 and r3.dealt == 12345 and abs(r3.fortress.hp - r3.fortress.d['hp'] // 2) <= 1
    assert all(g.downed for g in r3.guardians) and b.saved is None
    w2.stop()
    w3.stop()
    # fleeing: virtual ranking, no 1st title
    titles.clear()
    w, sent = world(pr, WB.MAP)
    with w.lock:
        b.attach(w)
    run = w.gate
    run.boss_at = time.time() - 1
    with w.lock:
        run.tick(time.time())
    run.dealt = int(run.fortress_max() * 0.5)
    run.escape_at = time.time() - 1
    with w.lock:
        run.tick(time.time())
    assert run.ended == 'escape' and 'title_worldboss_rank_1_june2026' not in titles and 'log_msg_worldboss_boss_escape' in texts(sent)
    w.stop()
    WB.window = real_window
    # the event ended: the parts go to honor
    pr.add_resource(D['part'], 500 - pr.resource(D['part']))
    b.tick(time.time())                                       # while the event runs the period is written
    h0 = pr.d['pilot']['honourPoints']
    events()
    rts(b.tick(time.time()))
    assert pr.resource(D['part']) == 0 and pr.d['pilot']['honourPoints'] == h0 + 500 and pr.d['world_boss'] == {}
    SET._state['d'] = {}
    print('Treacherous Domain: OK')


# ------------------------------------------------------------------ Mimesis Mutiny
def mimesis():
    D = MM.D
    # editions: March Retiarus Plus Asimov + 202603, November 2026 Guardian Goliath Plus + 202611 (version_119)
    mar, nov = MM.edition(ts(2026, 3, 20, 12, 0))['ranges'], MM.edition(ts(2026, 11, 20, 12, 0))['ranges']
    assert mar[0]['items'][0][0] == 'ship_retiarus-plus_design_retiarus-plus-asimov' and mar[0]['title'] == 'title_mimesisMutiny202603-points-1'
    assert all(r['items'][0][0] == 'ship_goliath-plus_design_goliath-plus-guardian' for r in nov[:5]) and nov[0]['title'] == 'title_mimesisMutiny202611-points-1'
    assert nov[1]['title'] == 'title_mimesisMutiny202611-points-2' and nov[5]['title'] is None
    k = MM.run_state(ts(2026, 3, 15, 14, 3))
    assert k[1] and k[0] == '2026-03-15-14' and abs(k[2] - 120) < 1
    k = MM.run_state(ts(2026, 3, 15, 14, 10))
    assert not k[1] and abs(k[3] - 50 * 60) < 1
    assert not MM.run_state(ts(2026, 3, 15, 9, 0))[1]
    events('mimesis_mutiny')
    SET._state['d'] = {'session_always_open': True}
    pr = new_profile('mm')
    pr.d['pilot']['factionId'] = 2
    m = shop(pr)
    mm = MM.Mimesis(pr, m, EKP.EventGates(pr, lambda s: None), lambda s: None)
    titles = []
    mm.titles = lambda k_: titles.append(k_) or []
    info = rt(*mm.info_cmd())
    assert info['keyInfoCommand']['keyCount'] == 0 and len(info['playerRankRanges']) == 8 and info['timeInfoCommand']['timeToGateClose'] > 0
    gates = mm.portals(5, game.TEMPLATE.station(5))
    assert gates and gates[0]['tooltip'] == 'ttip_jumpgate_escort'
    w, sent = world(pr, 5)
    go = Gate()
    mm.portal_window(gates[0], w, go)
    assert go.went is None and 'msg_mutiny_escort_no_key' in texts(sent)
    pr.add_resource(MM.KEY, 2)
    real_state = MM.run_state
    MM.run_state = lambda now=None: ('2026-03-15-14', True, 200, 0, time.time() + 2700)    # hourly expedition
    mm.portal_window(gates[0], w, go)
    assert go.went[0] == 436 and mm.keys() == 1
    mm.portal_window(gates[0], w, Gate())                      # no re-entry to the same expedition
    assert mm.keys() == 1 and 'msg_mutiny_escort_too_late' in texts(sent)
    MM.run_state = real_state
    assert MM.run_state()[0] != MM.run_state(time.time() + 1)[0]          # "always open": every entry is a new expedition
    w.stop()
    # expedition
    pr.d['position'].update(mapId=436, x=2000, y=6800)
    w, sent = world(pr, 436)
    with w.lock:
        msgs = rts(mm.attach(w))
    run = w.gate
    assert isinstance(run, MM.MmRun) and w.ally is run and names(msgs)[0] == 'PayloadEscortInfoCommand' and msgs[0][1]['isInSession']
    ship = run.ship
    assert ship.model == '277' and ship.d['npc_id'] == 240 and ship.hp >= D['ship']['min_hp'] and run.wave
    # protection zone: safe inside, radiation outside
    sx, sy = run.ship_pos()
    assert run.safe_at(sx + 100, sy, time.time()) and not run.safe_at(sx + 5000, sy, time.time())
    # half of the shots go to the ship
    n = w.npcs[next(iter(run.wave))]
    n.mover = world_module.Mover(int(sx) + 200, int(sy))
    hp0 = ship.hp
    hits = sum(1 for _ in range(40) if run.take_shot(n, time.time() + 1000))
    assert 0 < hits < 40 and ship.hp < hp0
    ship.hp = ship.d['hp']
    # when the player is outside the zone the ship stops, when inside it advances
    w.hero = world_module.Mover(int(sx) + 3000, int(sy))
    for i in list(run.wave):
        if i in w.npcs:
            with w.lock:
                w.kill(w.npcs[i])
    run.wave.clear()
    run.next_trickle = time.time() + 999
    with w.lock:
        run.tick(time.time())
    assert run.ship_pos() == (sx, sy)
    # move the ship to the waypoint: wave and points
    w.hero = world_module.Mover(int(sx), int(sy))
    run.ship.mover = world_module.Mover(*MM.route(w.map_id)[1])
    w.hero = world_module.Mover(*MM.route(w.map_id)[1])
    run.next_move = 0
    with w.lock:
        run.tick(time.time())
    assert run.phase == 'point' and run.leg == 1 and run.alive_wave()
    with w.lock:
        run.tick(time.time())                                 # while the wave lives: the ship stops, "disrupted"
    assert 'msg_mutiny_escort_disrupted' in texts(sent) and run.phase == 'point'
    s0 = run.score
    for i in list(run.wave):
        if i in w.npcs:
            nn = w.npcs[i]
            with w.lock:
                w.kill(nn)
                run.on_kill(nn, 0, 0)
    assert run.score > s0
    with w.lock:
        run.tick(time.time())
        run.tick(time.time())
    assert run.phase == 'route' and run.score >= s0 + D['waypoint_points']
    # beacon: arrival and success
    run.leg = len(MM.route(w.map_id)) - 2
    run.ship.mover = world_module.Mover(*MM.route(w.map_id)[-1])
    w.hero = world_module.Mover(*MM.route(w.map_id)[-1])
    run.next_move = 0
    with w.lock:
        run.tick(time.time())
    assert run.phase == 'beacon'
    for i in list(run.wave):
        if i in w.npcs:
            with w.lock:
                w.kill(w.npcs[i])
    run.score = 8500 - D['arrival_bonus']
    w.later = lambda sec, fn: fn()
    ucb = pr.ammo('ammunition_laser_ucb-100')
    with w.lock:
        run.tick(time.time())
    assert run.success and run.phase == 'finished' and 'msg_mutiny_escort_succeeded' in texts(sent)
    assert pr.ammo('ammunition_laser_ucb-100') == ucb + 100 and mm.st['trips'][0] >= 8000            # the 8,000+ tier
    assert any(g['gateId'] == MM.EXIT_ID for g in w.gates) and not run.safe_at(10000, 6000, time.time())
    w.stop()
    # time ran out
    pr.d['position'].update(mapId=436, x=2000, y=6800)
    mm.pending = ('x', time.time() - 1)
    w, sent = world(pr, 436)
    with w.lock:
        mm.attach(w)
        w.gate.tick(time.time())
    assert w.gate.phase == 'finished' and not w.gate.success and 'msg_mutiny_escort_failed_time' in texts(sent)
    w.stop()
    # Freighter Protection: 10,000 units in radiation -> 1 key (one per day)
    w, sent = world(pr, 5)
    mm.world = w
    w.radiation_since = time.time()
    k0 = mm.keys()
    for i in range(12):
        w.hero = world_module.Mover(-2000 - i * 1000, 100)
        mm.protection_mission(time.time())
    assert mm.keys() == k0 + 1 and mm.st['key_day'] == mm.st['day']
    for i in range(12):
        w.hero = world_module.Mover(-2000 - i * 1000, 500)
        mm.protection_mission(time.time())
    assert mm.keys() == k0 + 1
    w.stop()
    # ranking reward table
    r = rts(RK.reward({'rankType': 5, 'ranking': 1}))[0][1]
    assert r['rankType'] == 5 and r['rewardContentModuleList']
    # end of the event: the 1st place reward
    mm.world = None
    rts(mm.tick(time.time()))                                 # while the event runs the period is written
    events()
    rts(mm.tick(time.time()))
    assert ('title_mimesisMutiny2026%s-points-1' % ('11' if time.localtime().tm_mon == 11 else '03')) in titles and pr.d['mimesis'] == {}   # November edition (version_119)
    SET._state['d'] = {}
    print('Mimesis Mutiny: OK')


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
    """Session: Mimesis info at login, the menu items visible with the event, Vortex and World Boss requests."""
    events('vortex_of_greed', 'world_boss', 'mimesis_mutiny')
    pr = new_profile('ot')
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        for name, f in (('VersionRequest', {'version': 'x'}), ('LoginRequest', {}), ('ReadyRequest', {'readyTypeStr': '', 'readyType': 1})):
            s.on_packet(name, 0, f, None)
        got = {n for n, f in sock.msgs}
        assert 'PayloadEscortInfoCommand' in got, got
        items = {f['itemId']: f['visible'] for n, f in pr.event_window_items()}
        assert items['strikeAndExit'] and items['publicWorldBoss'] and items['payload_escort']
        i = len(sock.msgs)
        s.on_packet('StrikeAndExitInfoRequest', 0, {}, None)
        s.on_packet('ExchangeShopRequest', 0, {'eId': 0, 'eventName': 'StrikeAndExit', 'action': 0, 'shopId': ''}, None)
        s.on_packet('PublicWorldBossRequest', 0, {'action': 0}, None)
        s.on_packet('RankRewardRequest', 0, {'ranking': 1, 'rankType': 5}, None)
        time.sleep(0.8)
        got = [n for n, f in sock.msgs[i:]]
        for want in ('StrikeAndExitInfoCommand', 'ExchangeShopCommand', 'PublicWorldBossInfoCommand', 'PublicWorldBossRaidCommand',
                     'PublicWorldBossRankCommand', 'RankRewardCommand'):
            assert want in got, (want, got)
        assert any(g['gateId'] == VG.PORTAL_ID for g in s.world.gates) and any(g['gateId'] == MM.PORTAL_ID for g in s.world.gates)
    finally:
        if s.world:
            s.world.stop()
        events()
    print('session: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    hooks()
    vortex()
    world_boss()
    mimesis()
    session()
    print('OK: world hooks and map sizes, Vortex of Greed, Treacherous Domain, Mimesis Mutiny, session')
    sys.stdout.flush()
    os._exit(0)
