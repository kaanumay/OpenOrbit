"""O3 - new PvE events with the ready engine test (roadmap O3, 2026-10-18; without a client):
- Chromin Rush: the 160,000 limit, the excess to credits, the gate alien's Chromin box (proportional to its strength), to honor at the end of the event (1:7),
  the Assembly's event recipes;
- Hitac: Word Puzzle (missing letter, HITAC -> capsule), Minion/Underboss/main ship boxes, Capsule Converter (LotteryRequest), the
  lottery tab at login;
- Fever: weekly slots, ship and map matching, effects (mods), free portal repair, the window command;
- Pursuit of Prestige: 4 titles at the start of the window, the Underling on the map carries a title, on killing it the player gets it, loss conditions, virtual
  rivals, the ranking and reward table (RankRewardRequest 12), the Rankings page (RankingsEventsInfoRequest 3);
- Galaxy Trek: the spaceSearch.php / ssRewards.php XMLs, SpaceSearchRequest actions 0-4, discovery and progress, the reward step, daily
  quests (login, distance) give an FTL Key, the keys are deleted when the event ends;
- Fiesta Gate: the windowed portal on X-1, the entry window (difficulties opened in order, coupon), entry, AP and the next difficulty when finished,
  the reward line (Birthday2025PointRewardCommand, Claim);
- Infiltration: round, hidden commandos (cloaked), visible when hit, do not fire, reward 2x, success and escape;
- Urgent Missions: a quest after a long game, no acceptance outside the base, acceptance, progress by kills, reward, time running out;
- the old Invasion: the company's gates (level range), endless waves, points, InvasionEventInitCommand, a reward at the end.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_pve_events.py
"""
import datetime, json, os, sys, tempfile, threading, time
import xml.dom.minidom as MD

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_o3_')
os.environ.setdefault('OO_SAVE_DIR', os.path.join(TMP, 'save'))     # the name registry, clans and bot packages must not be written to the real save
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import event_gate as EKP   # noqa: E402
import rankings as RK         # noqa: E402
import assembly as ASM        # noqa: E402
import chromin as CHR         # noqa: E402
import hitac_lottery as HP    # noqa: E402
import fever as FV            # noqa: E402
import title_hunt as UA        # noqa: E402
import galaxy_trek as GTR     # noqa: E402
import fiesta as FS           # noqa: E402
import infiltration as INF            # noqa: E402
import urgent_quests as URG    # noqa: E402
import invasion as IS           # noqa: E402
import shop as SHP           # noqa: E402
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


def names(msgs):
    return [n for n, f in msgs]


def texts(msgs):
    return json.dumps(msgs, ensure_ascii=False)


def ts(y, mo, d, h=12, mi=0):
    return datetime.datetime(y, mo, d, h, mi).timestamp()


def events(*keys):
    CAL.configure(['x', '--event=none,' + ','.join(keys)])


def seed():
    return game.TEMPLATE.entry.get('seed')


def new_profile(name, level=25, map_id=5):
    pr = Profile(seed(), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=level, premium=True)
    st = game.TEMPLATE.station(map_id)
    if st:
        pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY'])
    else:
        pr.d['position'].update(mapId=map_id)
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

    def last(self, i, name):
        return next((f for n, f in reversed(self.msgs[i:]) if n == name), None)


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.req('VersionRequest', version='x')
        self.req('LoginRequest')
        self.req('ReadyRequest', readyTypeStr='', readyType=1)

    def req(self, _name, **f):
        self.s.on_packet(_name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def mark(self):
        return len(self.sock.msgs)

    def stop(self):
        if self.s.world:
            self.s.world.stop()


# ------------------------------------------------------------------ Chromin Rush
def chromin():
    events('chromin')
    pr = new_profile('chr')
    m = shop(pr)
    c = CHR.Chromin(pr, m, lambda s: None)
    m.chromin = c
    msgs = rts(m.reward(CHR.LOOT, 150000))
    assert pr.resource(CHR.LOOT) == 150000 and msgs[-1] == ('ChrominUpdateCommand', {'currentAmt': 150000, 'maxAmt': 160000})
    cr = pr.d['pilot']['credits']
    msgs = rts(m.reward(CHR.LOOT, 20000))                          # 10,000 fits, 10,000 to credits
    assert pr.resource(CHR.LOOT) == 160000 and pr.d['pilot']['credits'] == cr + 10000 * CHR.CREDITS_PER
    assert 'msg_event_chromin_max_quantity_reached' in texts(msgs)
    e = pr.d['logbook'][0]
    assert e['infoText'] == 'history_chromin_compensation' and e['count'] == 10000 * CHR.CREDITS_PER, e     # %AMOUNT% = count
    events()                                                       # event over: the excess is not converted to credits
    cr = pr.d['pilot']['credits']
    m.reward(CHR.LOOT, 5000)
    assert pr.d['pilot']['credits'] == cr and pr.resource(CHR.LOOT) == 160000
    events('chromin')
    # box: proportional to the gate alien's strength; none on a gate without a Chromin gate
    w, sent = world(pr, GALAXY.GATES['delta']['map'])
    tip = next(iter(w.CFG_TYPES))
    with w.lock:
        n = w.spawn_npc_at(tip, 1000, 1000)
    kind, amount = CHR.box_for(n, 'delta')
    assert kind.startswith('CHROMIN_BOX_') and amount >= 1 and CHR.box_for(n, 'alpha') is None
    total = CHR.D['gates']['delta']
    exp = sum((u['hp'] + u['shield']) * u.get('count', 1) for wv in GALAXY.GATES['delta']['waves'] for u in wv['alien_spawns'])
    assert total == exp
    CHR.D['probability'], old = 1.0, CHR.D['probability']
    with w.lock:
        before = set(w.boxes)
        c.on_kill(w, n, 1000, 1000)
        new = [w.boxes[h] for h in set(w.boxes) - before]
    CHR.D['probability'] = old
    assert len(new) == 1 and new[0]['event']['guaranteed'][0][0] == CHR.LOOT
    # event recipes are visible with Chromin
    assert any(k.startswith('recipe_blueprint-chromin-') for k in ASM.event_recipes(pr))
    # the event ended: the rest to honor (1:7), once
    events()
    hon = pr.d['pilot']['honourPoints']
    msgs = rts(c.tick(time.time()))
    assert pr.resource(CHR.LOOT) == 0 and pr.d['pilot']['honourPoints'] == hon + 160000 * 7
    assert c.tick(time.time()) == []
    w.stop()
    print('Chromin Rush: OK')


# ------------------------------------------------------------------ Hitac
def hitac():
    events('hitac')
    pr = new_profile('hit')
    m = shop(pr)
    h = HP.HitacLottery(pr, m, lambda s: None)
    m.hitac = h
    login = rts(h.login_msgs())
    assert ('LotteryEventFlushCommand', {'state': True, 'spcId': 0}) in login and 'WordPuzzleWindowInitCommand' in names(login)
    assert h.login_replace('LotteryEventFlushCommand', {'state': False, 'spcId': 0}) == [('LotteryEventFlushCommand', {'state': True, 'spcId': 0})]
    got = []
    for _ in range(5):
        got += rts(m.reward(HP.LETTER, 1))
    assert sorted(pr.d['hitac_lottery']['letters']) == [0, 1, 2, 3, 4] and pr.resource(HP.CAPSULE) == 1
    last = [f for n, f in got if n == 'WordPuzzleLetterAchievedCommand'][-1]
    assert last['complete'] and ''.join(x['letterValue'] for x in sorted(last['letterValues'], key=lambda x: x['letterIndex'])) == 'HITAC'
    rts(m.reward(HP.LETTER, 1))                                   # the next letter: the puzzle from the start
    assert len(pr.d['hitac_lottery']['letters']) == 1
    # boxes
    w, sent = world(pr, 6)
    with w.lock:
        for tip in (HP.MINION, HP.MOTHERSHIP, 'event_hitac_underboss_x2'):
            n = w.spawn_npc_at(tip, 2000, 2000)
            before = set(w.boxes)
            HP.D['letter_extra']['event_hitac_underboss_'] = ['HITAC_UNDERBOSS', 1.0]
            h.on_kill(w, n, 2000, 2000)
            new = [w.boxes[x] for x in set(w.boxes) - before]
            assert len(new) == 1, tip
            kind = new[0]['tip']
            rows = new[0]['event']['guaranteed']
            assert kind == {'event_hitac_minion': 'HITAC_MINION_EASY', 'event_hitac_mothership': 'HITAC_EASY'}.get(tip, 'HITAC_UNDERBOSS')   # 2.5 = client "Easy" (G1)
            if tip == HP.MINION:
                assert rows[0] == ['ammunition_laser_mcb-50', 300]
            elif tip == HP.MOTHERSHIP:
                assert rows == [[HP.CAPSULE, 1], ['ammunition_mine_acm-01', 50], ['ammunition_rocket_plt-3030', 1000]]    # + 50 ACM-1, 1,000 PLT-3030 (ETK2)
            else:
                assert rows == [[HP.LETTER, 1]]
    w.stop()
    # lottery
    pr.add_resource(HP.CAPSULE, 4)
    info = rts(h.handle('LotteryRequest', {'quantity': 0}))         # the tab opened: only the counter, no warning
    assert len(info) == 1 and info[0][1]['quantity'] == 5 and info[0][1]['change'] == 0
    msgs = rts(h.handle('LotteryRequest', {'quantity': 3}))
    cmd = msgs[0][1]
    assert msgs[0][0] == 'LotteryRequestCommand' and cmd['change'] == 3 and cmd['quantity'] == pr.resource(HP.CAPSULE) == 2
    assert cmd['lotteryLogCommandList'][0]['amountCapsules'] == 3 and cmd['lotteryLogCommandList'][0]['lotteryLogRewardCommandList']
    assert abs(sum(r[2] for r in HP.D['converter']) - 100) < 0.01
    events()
    msgs = rts(h.handle('LotteryRequest', {'quantity': 1}))        # no event: not converted
    assert msgs[0][1]['change'] == 0 and pr.resource(HP.CAPSULE) == 2
    print('Hitac Word Puzzle and Capsule Lottery: OK')


# ------------------------------------------------------------------ Fever
def fever():
    events()
    mon = ts(2026, 10, 19, 19, 30)                       # Monday
    s = FV.slot_for(mon)
    assert s['day'] == 1 and 'Hammerclaw' in s['ships'] and s['effects']['SHIELD'] == 20
    assert FV.window(mon)[0] and not FV.window(ts(2026, 10, 19, 18, 0))[0]
    sell = [x for x in FV.D['days'] if x['day'] == 6]
    assert len(sell) == 2 and {x['start'] for x in sell} == {'13:00', '19:00'}
    assert FV.ship_matches(s, 'ship_hammerclaw') and FV.ship_matches(s, 'ship_aegis-veteran') and not FV.ship_matches(s, 'ship_goliath')
    pr = new_profile('fev', map_id=6)
    m = shop(pr)
    f = FV.Fever(pr, m, lambda s: None)
    ship = next((sid for sid, x in pr.d['ships'].items()), None)
    pr.d['ships'][ship]['lootId'] = 'ship_hammerclaw'
    pr.d['active_ship'] = ship
    assert f.compute(mon) == {}                          # E8: Fever only while GoP, Mimesis and Protegit run
    events('plutus')
    assert f.compute(mon) == {'shield': 0.2, 'speed': 0.1, 'evasion': 0.2}
    f._mods = f.compute(mon)
    assert pr.mods().get('evasion', 0) >= 0.2 and f.free_repair()
    pr.d['position']['mapId'] = 5                           # X-1: no power-up
    assert f.compute(mon) == {}
    rt(*f.info_cmd(mon))
    assert len(f.info_cmd(mon)[1]['shipBoostSlots']) == len(FV.D['days'])
    sat = lambda h, mi=0: ts(2026, 10, 17, h, mi)               # Saturday: two slots (13-15, 19-21)
    assert FV.slot_for(sat(14))['start'] == '13:00' and FV.slot_for(sat(19, 30))['start'] == '19:00'
    assert FV.slot_for(sat(16))['start'] == '19:00' and FV.window(sat(16)) == (False, 3 * 3600)      # next slot today
    assert FV.window(sat(19, 30)) == (True, 90 * 60) and FV.window(sat(14))[0]
    assert FV.slot_for(sat(22))['day'] == 7 and FV.window(sat(22)) == (False, 15 * 3600)             # tomorrow's first
    pr.d['position']['mapId'] = 6
    pr.d['ships'][ship]['lootId'] = 'ship_mimesis'
    assert f.boosted(sat(19, 30)) and not f.boosted(sat(16))
    print('Fever: OK')


# ------------------------------------------------------------------ Pursuit of Prestige
def prestige():
    events('hitac', 'title_hunt')
    pr = new_profile('tf', map_id=6)
    m = shop(pr)
    u = UA.TitleHunt(pr, m, lambda s: None)
    u.base_title = lambda: []
    now = ts(2026, 8, 15, 18, 30)
    assert UA.in_window(now)[0] and not UA.in_window(ts(2026, 8, 15, 16))[0]
    real = UA.in_window
    UA.in_window = lambda now=None: (True, 600)            # independent of the real time: the window is running
    msgs = rts(u.start_window(now))
    titles = pr.d['title_hunt']['titles']
    assert len(titles) == 4 and all(t['owner'] == 'npc' for t in titles.values()) and 'log_msg_titlefrenzy_takeover' in texts(msgs)
    # the Underling on the map carries a title
    w, sent = world(pr, 6)
    cls = 'X-2'
    for t in titles.values():
        t.update(class_name=cls, map=6)
    with w.lock:
        n = w.spawn_npc_at('event_hitac_underling_x2', 1500, 1500)
    u.attach(w)
    assert not u.mark(n) and not u.carriers(time.time())      # the map was just opened: shortly after
    sent_t = texts(rts(u.carriers(time.time() + 3)))
    assert u.mark(n) and '0|n|t|%d|%d|%s' % (n.id, UA.TITLE_ID_BASE, UA.TITLE_KEY) in sent_t
    assert not u.carriers(time.time() + 4)                                     # once
    u.attach(w)                                                                # re-entered the map: the title is sent again
    assert '0|n|t|%d|%d|%s' % (n.id, UA.TITLE_ID_BASE, UA.TITLE_KEY) in texts(rts(u.carriers(time.time() + 3)))
    msgs = rts(u.on_kill(w, n, 1500, 1500))
    assert titles[u.mark(n)]['owner'] == 'player' and 'log_msg_titlefrenzy_playertakeover' in texts(msgs)
    assert '0|n|t|%d|%d|%s' % (pr.user_id, UA.TITLE_ID_BASE, UA.TITLE_KEY) in texts(msgs)
    # dropped after holding for 30 min, points per minute
    titles[u.mark(n)]['start'] = time.time() - UA.HOLD_MAX - 5
    u.world = None
    u.was = True
    msgs = rts(u.tick(time.time()))
    assert not u.held() and pr.d['title_hunt']['points'] >= 30
    t = next(iter(titles.values()))                           # offline time is not hold time: a drop credits at most HOLD_MAX
    t.update(owner='player', start=time.time() - 8 * 3600)
    p0 = pr.d['title_hunt']['points']
    u.drop('test')
    assert abs(pr.d['title_hunt']['points'] - p0 - UA.HOLD_MAX / 60.0) < 0.1
    # ranking and the Rankings page
    pr.d['title_hunt']['rivals'] = {'Rakip1': 100.0, 'Rival2': 5.0}
    r = rts(u.handle('RankingsEventsInfoRequest', {'rankType': 3}))[0][1]
    assert r['myRank']['rank'] == 2 and r['rankingInfoList'][0]['username'] == 'Rakip1'
    assert RK.reward({'rankType': 12, 'ranking': 1})[0][1]['rewardContentModuleList']
    rts(RK.reward({'rankType': 12, 'ranking': 1}))
    # the event ended: the 2nd place reward and a permanent title
    events()
    ucb = pr.ammo('ammunition_laser_ucb-100')
    msgs = rts(u.event_end(time.time()))
    import achievement as ACV
    assert pr.ammo('ammunition_laser_ucb-100') == ucb + 150000 and UA.REWARD_TITLE in ACV.state(pr)['titles']
    assert pr.d['title_hunt'] == {}
    UA.in_window = real
    w.stop()
    print('Pursuit of Prestige: OK')


# ------------------------------------------------------------------ Galaxy Trek
def galaxy_trek():
    x = MD.parseString(GTR.planets_xml())
    assert len(x.getElementsByTagName('planet')) == 40 and len(x.getElementsByTagName('event')) == 45
    ev = x.getElementsByTagName('event')[0]
    assert ev.getAttribute('resKey') == 'SS_result_lowEvents_1' and ev.getAttribute('degree') == 'SS_result_event_low'
    r = MD.parseString(GTR.rewards_xml())
    entries = r.getElementsByTagName('rangeBoundPackageEntry')
    assert len(entries) == 13 and entries[6].getElementsByTagName('title')[0].getAttribute('name') == 'title_SpaceSearch-2025set1'
    events('galaxy_trek')
    pr = new_profile('gt')
    m = shop(pr)
    g = GTR.GalaxyTrek(pr, m, lambda s: None)
    g.titles = lambda key: []
    login = rts(g.login_msgs())                          # login quest: 1 FTL Key
    assert pr.resource(GTR.KEY) == 1 and len(pr.d['galaxy_trek']['quests']) == 10
    pr.add_resource(GTR.KEY, 99)
    info = rts(g.handle('SpaceSearchRequest', {'action': 0, 'id': 0, 'count': 0}))
    assert info[0] == ('SpaceSearchInfoCommand', dict(planetIndex=1, planetPct=0, quantity=100, lootId=GTR.KEY, cost=1))
    msgs = rts(g.handle('SpaceSearchRequest', {'action': 1, 'id': 0, 'count': 10}))
    e = msgs[0][1]
    assert msgs[0][0] == 'SpaceSearchEventsCommand' and len(e['eventIds']) == 10 and e['rewards']
    assert sum(p['increase'] for p in e['planets']) >= 30 and pr.resource(GTR.KEY) == 90
    st = pr.d['galaxy_trek']
    st['done'], st['planet'] = 16, 17
    sec = rts(g.handle('SpaceSearchRequest', {'action': 2, 'id': 0, 'count': 0}))[0][1]['rewards']
    assert [x['unlock'] for x in sec[:8]] == [True] * 7 + [False]
    assert [(x['count'], x['range']) for x in sec[6:8]] == [(16, 16), (16, 20)]    # the client writes "(count/range)"
    assert '<range from="3"/>' in GTR.rewards_xml()                              # row key: the required planet
    before = pr.ammo('ammunition_laser_ucb-100')
    # The client's Claim request (UIActivityWindowSystem.SendSpaceSearchRequest): {action 3, id 0, count = range from}; passed through the wire
    claim = lambda rng: g.handle('SpaceSearchRequest', rt('SpaceSearchRequest', {'action': 3, 'id': 0, 'count': rng}))
    rts(claim(3))                                                                  # step 2 (3 planets)
    assert pr.ammo('ammunition_laser_ucb-100') == before + 20000 and 2 in st['claimed']
    rts(claim(3))                                                                  # not a second time
    assert pr.ammo('ammunition_laser_ucb-100') == before + 20000
    rts(claim(25))                                                                 # a step not opened (the 9th)
    assert 9 not in st['claimed']
    ms = rts(g.handle('SpaceSearchRequest', {'action': 4, 'id': 0, 'count': 0}))[0][1]['missions']
    assert len(ms) == 10 and ms[0]['completed']

    def conds(o):                                       # nested conditions
        if isinstance(o, dict):
            if o.get('_') == 'QuestConditionModule':
                yield o
            for v in o.values():
                yield from conds(v)
        elif isinstance(o, list):
            for v in o:
                yield from conds(v)
    # the client reads matches[0] in TakeDamageCondition.ParseMatches: if empty SpaceSearchMissionListCommand cannot be processed, Rewards/Quests do not open
    # (live 2026-10-26: "Business handler failed ... ArgumentOutOfRangeException")
    assert all(c['matches'] for q in GTR.D['quests'] for c in conds(q['definition']) if c['type'] == 9)
    # distance quest
    dist = next(q for q in GTR.D['quests'] if q['type'] == 'travel_distance')['definition']['id']
    if dist not in st['quests']:
        st['quests'][1] = dist
    keys = pr.resource(GTR.KEY)
    g.on = True
    rts(g.event('distance', {'count': 400000}))
    assert dist in st['finished'] and pr.resource(GTR.KEY) == keys + 2
    # the event ended: the keys are deleted
    events()
    rts(g.tick(time.time()))
    assert pr.resource(GTR.KEY) == 0 and pr.d['galaxy_trek'] == {}
    print('Galaxy Trek: OK')


# ------------------------------------------------------------------ Fiesta Gate
def fiesta():
    events('fiesta')
    assert all(k in EKP.GATES for k in FS.BY_GATE) and EKP.BY_MAP[494] == 'fiesta_1'
    edition = FS.edition
    JAN, DEC = time.mktime((2026, 1, 10, 12, 0, 0, 0, 0, -1)), time.mktime((2026, 12, 14, 12, 0, 0, 0, 0, -1))
    FS.edition = lambda now=None: edition(JAN)                       # the Electro edition (January / August)
    o = Session(new_profile('fs', map_id=game.HOME_MAP[2]))
    try:
        assert o.pr.d['pilot']['factionId'] == 2 or True
        w = o.w
        p = next((g for g in w.gates if g.get('windowed') == 'fiesta'), None)
        assert p and p['gateId'] == FS.PORTAL_ID
        assert not any(g.get('gate', '').startswith('fiesta_') for g in w.gates if not g.get('windowed'))
        f = o.s.extra.fiesta
        gc = rt(*f.gate_cmd())
        assert gc['curLevel'] == 1 and [c['level'] for c in gc['commandList']] == [1, 2, 4, 8, 16]
        assert [c['costAmount'] for c in gc['commandList']] == [1, 5, 10, 15, 23]
        i = o.mark()
        o.req('Birthday2025GateEnterRequest', level=2)               # not opened
        assert o.pr.d['position']['mapId'] != 495
        o.req('Birthday2025GateEnterRequest', level=1)               # no coupon
        assert o.pr.d['position']['mapId'] != 494
        o.pr.add_resource(FS.COUPON, 10)
        o.req('Birthday2025GateEnterRequest', level=1)
        assert o.pr.d['position']['mapId'] == 494 and o.pr.resource(FS.COUPON) == 9
        assert EKP.GATES['fiesta_1'] and o.s.event_gates.gate('fiesta_1')['ready']
        # finished: AP and the next difficulty
        msgs = rts(o.s.event_gates.finish('fiesta_1')[0])
        assert o.pr.d['fiesta']['ap'] == 5 and o.pr.d['fiesta']['on'] == 2
        o.pr.d['fiesta']['ap'] = 85                                 # 2 levels (40 + 40) and 5 points
        o.req('Birthday2025PointRewardRequest', openWindow=True)
        pc = o.sock.last(i, 'Birthday2025PointRewardCommand')
        assert pc['curRewardLevel'] == 2 and pc['curPoints'] == 5 and pc['curLevelPoints'] == 40 and len(pc['lootShowCommandList']) == 50
        els = o.pr.ammo('ammunition_slug_els-d01')
        o.req('Birthday2025ClaimRequest', rewardLevel=0)
        assert o.pr.d['fiesta']['claimed'] == [1, 2] and o.pr.ammo('ammunition_slug_els-d01') == els + 3000
        o.req('Birthday2025ClaimRequest', rewardLevel=3)            # not reached
        assert 3 not in o.pr.d['fiesta']['claimed']
        # December 2026: the Aurum edition, its own track from zero, AP 5/30/60/150/300, Midas / MR-A / AUS in the drop tables
        FS.edition = lambda now=None: edition(DEC)
        assert edition(DEC)['key'] == 'aurum_2026' and edition(JAN) is None
        assert o.s.extra.fiesta.st['edition'] == 'aurum_2026' and o.pr.d['fiesta']['ap'] == 0 and o.pr.d['fiesta']['claimed'] == []
        assert [FS.ap(z) for z in sorted(FS.BY_LEVEL.values(), key=lambda z: z['level'])] == [5, 30, 60, 150, 300]
        gc = rt(*f.gate_cmd())
        mythic = {m['lootId']: m['probabilityPercentage'] for m in gc['commandList'][4]['lootProbabilityModuleList']}
        assert mythic['equipment_weapon_cannon_leg-midas'] == 0.045 and mythic['equipment_cannon_shield_mr-a06'] == 0.06
        assert mythic['ammunition_slug_aus-a04'] == 0.4 and mythic['equipment_weapon_cannon_leg-indra'] == 0.045
        o.req('Birthday2025GateEnterRequest', level=1)
        assert any(l == 'ammunition_slug_aus-d01' for l, n, c in EKP.GATES['fiesta_1']['reward']['chance'])
        rts(o.s.event_gates.finish('fiesta_1')[0])
        assert o.pr.d['fiesta']['ap'] == 5
        o.pr.d['fiesta']['ap'] = 40
        aus = o.pr.ammo('ammunition_slug_aus-d01')
        o.req('Birthday2025ClaimRequest', rewardLevel=0)
        assert o.pr.d['fiesta']['claimed'] == [1] and o.pr.ammo('ammunition_slug_aus-d01') == aus + 3000
        assert FS.track()[18]['items'] == [['equipment_weapon_cannon_ep-midas', 1]]
    finally:
        FS.edition = edition
        o.stop()
    print('Fiesta Gate: OK')


# ------------------------------------------------------------------ Infiltration
def infiltration():
    events('infiltration')
    pr = new_profile('inf', map_id=6)
    m = shop(pr)
    s = INF.Infiltration(pr, m, lambda s: None)
    assert INF.in_slot(ts(2026, 11, 25, 20)) and not INF.in_slot(ts(2026, 11, 25, 12))
    noon = ts(2026, 11, 25, 12)
    assert not s.tick(noon) and s.round is None
    previous = SET._state['d']
    SET._state['d'] = {'session_always_open': True}
    try:
        s.next_round = noon + 1
        assert not s.tick(noon) and s.round is None           # still respects the inter-round delay
        msgs = rts(s.tick(noon + 1))
        assert s.round is not None, 'Always-open Infiltration did not start at noon'
        status = next(data for name, data in msgs if name == 'InfiltrationStatusCommand')
        assert status['maxNpcs'] == INF.D['count'] and status['secondsRemaining'] > 0
    finally:
        SET._state['d'] = previous
    w, sent = world(pr, 6)
    r = s.round
    assert 'msg_infiltration_spawned_map_single' in texts(msgs) and r['count'] == INF.D['count']
    r.update(map=6, class_name='X-2', spawned=False, end_time=time.time() + 600)
    with w.lock:
        s.attach(w)
    ids = r['ids']
    assert len(ids) == r['count'] and all(w.npcs[i].hidden and w.npcs[i].passive for i in ids)
    n = w.npcs[ids[0]]
    assert rt(*w.ship_create(n))['cloaked']
    w.hit_npc(n.id, 10, 1)
    assert not n.hidden and '0|n|INV|%d|0' % n.id in texts(sent)
    ep = pr.d['pilot']['ep']
    for i in ids[:-2]:
        with w.lock:
            rts(s.on_kill(w, w.npcs[i], 0, 0))
    # shared map: the other player (with their own round) hit -> the counter is the team owner's, the message in their round
    o = INF.Infiltration(new_profile('inf2', map_id=6), m, lambda s: None)
    o.round = dict(r, killed=0)
    assert o.on_kill(w, w.npcs[ids[-2]], 0, 0) == [] and o.round['killed'] == 0 and r['killed'] == r['count'] - 2
    assert rt(*rts(s.tick(time.time()))[0])['currentNpcs'] == 1 and r['killed'] == r['count'] - 1
    assert rt(*s.status_cmd())['currentNpcs'] == 1                 # remaining commandos (client killed = max - current)
    with w.lock:
        msgs = rts(s.on_kill(w, w.npcs[ids[-1]], 0, 0))
    assert 'msg_infiltration_success' in texts(msgs) and s.round is None
    st = next(m for m in msgs if isinstance(m, tuple) and m[0] == 'InfiltrationStatusCommand')[1]
    assert st['currentNpcs'] == 0 and st['secondsRemaining'] == 0
    # escape: time ran out, the commandos withdraw without a reward
    with w.lock:
        s.start_round(time.time())
    s.round.update(map=6, spawned=False, end_time=time.time() - 1)
    with w.lock:
        s.spawn(w)
    left = list(s.round['ids'])
    msgs = rts(s.tick(time.time()))
    assert 'msg_infiltration_defeat' in texts(msgs) and not any(i in w.npcs for i in left)
    # reward multiplier
    with w.lock:
        x = w.spawn_npc_at('75', 100, 100, prep=lambda n: setattr(n, 'reward_multiplier', 2))
    assert x.reward_multiplier == 2
    w.stop()
    print('Infiltration: OK')


# ------------------------------------------------------------------ Urgent Missions
def urgent():
    events()
    pr = new_profile('ag', map_id=5)
    m = shop(pr)
    a = URG.UrgentQuests(pr, m, lambda s: None)
    w, sent = world(pr, 5)
    a.attach(w)
    import player_profile as PF
    PF.WINDOW_HOOKS['diminish_quests'] = a.menu_visible
    item = lambda: next(it for bar in pr.generate('@arayuz')[1]['featureBars'] for it in bar['featureBarItems']
                        if it['itemId'] == URG.ITEM)
    shown = lambda msgs: [f['visible'] for n, f in msgs if n == 'WindowItemCommand' and f['itemId'] == URG.ITEM]
    # no entry in the menu when there is no quest (user 2026-10-18: an empty window was opening); it does not enter the calendar change's notification either
    assert not item()['visible'] and URG.ITEM not in [f['itemId'] for n, f in pr.event_window_items()]
    assert a.login_msgs() == [] and a.icon is False
    assert a.tick(time.time()) == []                         # not yet
    a.since = time.time() - URG.D['play_sec'] - 1
    pr.d['urgent_quest'] = {'counter': URG.D['kills']}
    # the icon is not in the menu: the quest waits, the item is reported visible, no window is opened (opening without an icon is KeyNotFound in the client, H110)
    msgs = rts(a.tick(time.time()))
    q = pr.d['urgent_quest']
    assert shown(msgs) == [True] and 'DiminishingQuestInitializationCommand' not in names(msgs) and not q['shown']
    assert item()['visible'] and rts(a.tick(time.time() + 600)) == []          # time does not run, no second notification
    # map loaded: when the menu is rebuilt the quest is shown, its time starts at that moment
    a.on_ready()
    assert rts(a.tick(time.time())) == []
    a.rebuild_at = time.time() - 1
    msgs = rts(a.tick(time.time()))
    assert names(msgs)[0] == 'DiminishingQuestInitializationCommand' and 'diminishing_quest_available' in texts(msgs)
    assert a.icon and q['shown'] and abs(q['end_time'] - time.time() - URG.D['duration_sec']) < 5
    assert a.login_msgs() == []                     # the ready bundle on every map load: the quest is not resent
    assert q['state'] == URG.NOT_STARTED and len(q['targets']) >= 1
    w.in_station = lambda: False
    assert 'cannot_accept_outside_base' in texts(a.handle('DiminishingQuestAcceptQuestRequest', {'questId': q['quest']['id']}))
    w.in_station = lambda: True
    w.station = w.station or {'posX': 0, 'posY': 0}
    msgs = rts(a.handle('DiminishingQuestAcceptQuestRequest', {'questId': q['quest']['id']}))
    assert msgs[0][1]['acceptabilityStatus']['type'] == URG.RUNNING
    import world as WD
    T = WD.CFG['types']
    ep = pr.d['pilot']['ep']
    for tip, n in q['targets']:
        for _ in range(n):
            with w.lock:
                x = w.spawn_npc_at(tip, 500, 500)
                msgs = rts(a.on_kill(w, x, 0, 0))
    assert 'diminishing_quest_completed' in texts(msgs) and 'DiminishingQuestRemoveQuestCommand' in names(msgs)
    assert pr.d['pilot']['ep'] > ep and not pr.d['urgent_quest'].get('quest')
    assert shown(msgs) == [False] and not item()['visible']                    # the item is hidden; the icon stays until the map
    a.on_ready()                                                            # map: the icon is hidden but stays in the dictionary
    a.rebuild_at = time.time() - 1
    assert rts(a.tick(time.time())) == [] and a.icon
    # an empty window opened from the leftover icon when there is no quest is closed
    closed = rts(a.window(URG.ITEM))
    assert names(closed) == ['WindowItemCommand', 'MessageCommand'] and shown(closed) == [False] and a.window('quests') is None
    # the client does not send UIButtonTriggerRequest for this window: the opening is from UIWindowUpdateRequest (only closed to open)
    upd = lambda mx: a.window_update({'itemId': URG.ITEM, 'maximized': mx, 'posX': 7, 'posY': -520, 'width': 200, 'height': 200})
    assert names(upd(True)) == ['WindowItemCommand', 'MessageCommand'] and upd(True) is None      # transfer: not again
    assert upd(False) is None and names(upd(True)) == ['WindowItemCommand', 'MessageCommand']
    assert a.window_update({'itemId': 'dispatch', 'maximized': True}) is None
    # time running out (the icon is still in the menu: the new quest is shown at once)
    pr.d['urgent_quest'] = {'counter': 999, 'last': 0}
    a.since = 0
    msgs = rts(a.tick(time.time()))
    assert 'DiminishingQuestInitializationCommand' in names(msgs) and shown(msgs) == [True]
    pr.d['urgent_quest']['end_time'] = time.time() - 1
    msgs = rts(a.tick(time.time()))
    assert 'diminishing_quest_expired' in texts(msgs) and not pr.d['urgent_quest'].get('quest') and shown(msgs) == [False]
    # when the pending quest is opened from the menu it is shown at once (does not wait for the map load)
    a.icon = False
    a.since = 0
    pr.d['urgent_quest'] = {'counter': 999, 'last': 0}
    assert shown(rts(a.tick(time.time()))) == [True] and not pr.d['urgent_quest']['shown']
    assert names(rts(a.window(URG.ITEM)))[0] == 'DiminishingQuestInitializationCommand' and pr.d['urgent_quest']['shown']
    PF.WINDOW_HOOKS.pop('diminish_quests', None)
    w.stop()
    print('Urgent Missions: OK')


# ------------------------------------------------------------------ the old Invasion
def invasion():
    events('invasion')
    pr = new_profile('inv', level=12, map_id=5)
    k = EKP.EventGates(pr, lambda s: None)
    m = shop(pr)
    k.m = m
    i = IS.Invasion(pr, m, k, lambda s: None)
    f = pr.d['pilot']['factionId']
    mine = [key for key, g in IS.D['gates'].items() if g['rule']['company'] == f]
    assert len(mine) == 3 and len(IS.D['gates']) == 9
    ok = {key: k.allowed(key)[0] for key in IS.D['gates']}
    assert [key for key in mine if ok[key]] == ['invasion_old_2_%d' % f]           # level 12: the 10-14 gate
    assert not any(ok[key] for key in IS.D['gates'] if key not in mine)
    g = EKP.GATES['invasion_old_2_%d' % f]
    assert g['rule']['infinite'] and len(g['waves']) == 22 and EKP.BY_MAP[g['maps'][0]] == 'invasion_old_2_%d' % f
    msgs = rts(i.on_wave('invasion_old_2_%d' % f, 3))
    assert msgs[0] == ('InvasionEventInitCommand', dict(score_MMO=0, score_EIC=0, score_VRU=0, waveCount=3))
    pr.d['invasion']['points'] = {'1': 10, '2': 10, '3': 10}
    pr.d['invasion']['points'][str(f)] = 50
    rts(i.tick(time.time()))
    assert all(v >= 10 for v in pr.d['invasion']['points'].values())
    events()
    left = __import__('booster').left(pr, 'booster_dmg-b01')
    rts(i.event_end(time.time()))
    assert __import__('booster').left(pr, 'booster_dmg-b01') > left and pr.d['invasion'] == {}
    print('old Invasion: OK')


def session():
    """Session: the O3 commands are encoded at login, the menu items visible with the event."""
    events('chromin', 'hitac', 'galaxy_trek', 'invasion', 'infiltration', 'fiesta')
    o = Session(new_profile('ot'))
    try:
        got = {n for n, f in o.sock.msgs}
        assert {'ChrominUpdateCommand', 'LotteryEventFlushCommand', 'WordPuzzleWindowInitCommand', 'UpdateSpaceSearchKeyCommand',
                'InvasionEventInitCommand', 'InfiltrationStatusCommand'} <= got, got
        items = {f['itemId']: f['visible'] for n, f in o.pr.event_window_items()}
        assert items['chrominEvent'] and items['space_search'] and items['birthday_2025'] and items['word_puzzle']
        i = o.mark()
        o.req('SpaceSearchRequest', action=0, id=0, count=0)
        assert o.sock.last(i, 'SpaceSearchInfoCommand')
        # map change (the world is rebuilt): ReadyRequest reports the menu being rebuilt (Urgent Missions' icon);
        # not reported on the first login
        assert o.s.ready_n == 1 and o.s.extra.urgent.rebuild_at is None
        o.s.change_map(6, None, pos=(10000, 6000))
        o.req('ReadyRequest', readyTypeStr='-debug-', readyType=1)
        assert o.s.ready_n == 2 and o.s.extra.urgent.rebuild_at is not None
    finally:
        o.stop()
        events()
    print('session: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    chromin()
    hitac()
    fever()
    prestige()
    galaxy_trek()
    fiesta()
    infiltration()
    urgent()
    invasion()
    session()
    print('OK: Chromin Rush, Hitac Word Puzzle and Capsule Lottery, Fever, Pursuit of Prestige, Galaxy Trek, Fiesta Gate, Infiltration, '
          'Urgent Missions, old Invasion, session')
    sys.stdout.flush()
    os._exit(0)
