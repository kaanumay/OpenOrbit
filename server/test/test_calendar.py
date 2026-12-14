"""Calendar test (roadmap E8; without a client):
- calendar engine: year-specific periods, Easter / Chinese New Year / Thanksgiving, a 52-week repeat after the last known day (the weekday
  is kept), hours that cross midnight, week of the month, week cycle, 'together' (Fever), forced opening, upcoming periods;
- the 2026 calendar matches the real game's announcements (16 events);
- the windows of the map sections: spawn hours (Curcubitor, Chaos Protegit), the winter Ice Meteoroid / gift box / Santa days,
  no window on a force-opened event, the panel's session_always_open setting removes the hours;
- weekly promotions: Sunday GG Double Rewards (EP and honor doubled, not in Dispatch, galaxyGateDay), LF-4 days, GG Special
  Rewards Weekend editions (the Goliath design does not repeat), N.O.V.A. weekend N.E.U., Booty rotation, Upgrade Hour / Gold Booty;
- Command Center news (BE_<id>, by run; click counters in the profile), event login calendars (Mini Client);
- new events: Prometheus / Perseus / Athena gate keys and boxes, Cosmic Cache, the Goal Rush football box, Battle Pass
  Box (the Battle Pass of the running event), the Hitac 2.0 rover (4-1, 4-2, 4-3), the Valentine Box of Styxus / Charopos;
- map decorations (EventActivationStateCommand: in the ready bundle, opening / closing when the calendar changes), permanent mode types and
  Vortex of Greed's StrikeAndExit (EventUpdateCommand);
- Battle Pass per event: Immortal Union with the official pass_valentine2026.xml, Hitac / Protegit / Mimesis / GoP / Treacherous Domain /
  Frozen Labyrinth with the written XMLs (real key totals; the XMLs' quests are the same as the pass's quests), a new pass
  when the event changes, the remaining keys go to honor at the end of the event.
No real profile is used.

Usage: python -I test_calendar.py
"""
import datetime, os, random, re, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_e8_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
import loot as LOOT          # noqa: E402
import event_maps as EVT  # noqa: E402
import daily_rewards as DRW     # noqa: E402
import world as WD            # noqa: E402
import battle_pass as BPS    # noqa: E402
import event_end as ES    # noqa: E402
from player_profile import Profile     # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')


def ts(*a):
    return datetime.datetime(*a).timestamp()


def day(p):
    return p and (datetime.date.fromtimestamp(p[0]), datetime.date.fromtimestamp(p[1] - 1))


def update(**v):
    SET.write(SETTINGS, v)
    SET.configure(path=SETTINGS)


def only(*keys):
    """Only these events are open (the panel's event selection): gate rewards are independent of today's calendar."""
    update(events={k: 'on' if k in keys else 'off' for k in CAL.EVENTS})


def D(y, m, d):
    return datetime.date(y, m, d)


# ------------------------------------------------------------------ engine
def engine():
    CAL.configure(['x'])
    assert [CAL._easter(y) for y in (2024, 2025, 2026, 2027)] == [D(2024, 3, 31), D(2025, 4, 20), D(2026, 4, 5), D(2027, 3, 28)]
    assert [CAL._thanksgiving(y) for y in (2023, 2025, 2026, 2027)] == [D(2023, 11, 23), D(2025, 11, 27), D(2026, 11, 26), D(2027, 11, 25)]
    assert day(CAL.period('prosperous', ts(2027, 2, 6, 12))) == (D(2027, 2, 5), D(2027, 2, 11))           # Chinese New Year -1..+5
    assert day(CAL.period('spring', ts(2027, 3, 28, 12))) == (D(2027, 3, 25), D(2027, 3, 31))             # Easter -3..+3
    assert day(CAL.period('thanksgiving', ts(2027, 11, 30))) == (D(2027, 11, 25), D(2027, 12, 3))
    assert day(CAL.period('pre_prometheus', ts(2026, 11, 24))) == (D(2026, 11, 23), D(2026, 11, 25))
    # year-specific: only that year; after the last known day (2026-10-22) the runs of the last 52 weeks repeat 52 weeks later (Wednesday is Wednesday again)
    assert day(CAL.period('halloween', ts(2025, 10, 20))) == (D(2025, 10, 15), D(2025, 11, 2))
    p = day(CAL.period('halloween', ts(2027, 10, 20)))
    assert p == (D(2027, 10, 13), D(2027, 10, 31)) and p[0].weekday() == D(2026, 10, 14).weekday() == 2
    assert day(CAL.period('agatus', ts(2026, 11, 27))) == (D(2026, 11, 26), D(2026, 11, 29))             # 2025: Nov 27-30
    assert CAL.period('agatus', ts(2026, 10, 1)) is None and CAL.period('mileage_market', ts(2027, 7, 20)) is None   # one-off
    assert day(CAL.period('labyrinth', ts(2026, 12, 20))) == (D(2026, 12, 16), D(2026, 12, 30))
    # future years use the real seasons in order (2nd year = the 2024-25 season): the Monday 2025-01-20 run is a Monday again in 2028
    assert day(CAL.period('agatus', ts(2028, 1, 20))) == (D(2028, 1, 17), D(2028, 1, 24))
    # no drift: Halloween is always Oct 12-19 in 2030-2060, starting on a Wednesday (with 52-week steps it would be Sept 26 in 2040)
    for y in range(2030, 2061, 3):
        s = next(D(y, 10, d) for d in range(1, 32) if CAL.period('halloween', ts(y, 10, d, 12)))
        assert D(y, 10, 10) <= s <= D(y, 10, 20) and s.weekday() == 2, (y, s)
    assert CAL.period('mileage_market', ts(2030, 7, 20)) is None and CAL.period('athena', ts(2030, 8, 1)) is None    # finished events
    assert CAL.period('prosperous', ts(2045, 2, 17, 12)) is not None                  # Chinese New Year after the table (computed): 2045-02-17
    k = [CAL.period('kristallon_apotheosis', ts(y, m, 1)) for y in (2027, 2028, 2035) for m in (1, 4, 7, 10)]
    assert all(k) and CAL.period('kristallon_apotheosis', ts(2026, 10, 15)) is None      # permanent content: uninterrupted after release
    # hours crossing midnight (Chaos Protegit 18-02), week of the month (Upgrade Hour 1st and 3rd Friday), week cycle (GG weekends)
    prot = CAL.EVENTS['protegit']['map']
    assert CAL.window(prot, ts(2026, 5, 22, 1)) and not CAL.window(prot, ts(2026, 5, 22, 3)) and CAL.window(prot, ts(2026, 5, 22, 18))
    # bp-calendar (real): Upgrade Hour and Gold Booty swap every Friday (2026-10-30 Upgrade Hour, 2026-11-06 Gold Booty)
    assert [CAL.is_active('upgrade_hour', ts(2026, 10, d, 19, 30)) for d in (2, 9, 16, 23, 30)] == [True, False, True, False, True]
    assert [CAL.is_active('gold_booty_box', ts(2026, 10, d, 12)) for d in (2, 9, 16, 23, 30)] == [False, True, False, True, False]
    assert CAL.is_active('gold_booty_box', ts(2026, 11, 6, 12))
    # booty boxes in half-week blocks R&B -> Apocalypse -> Obsidian (2026-10-01..04 Obsidian, 05-07 R&B, 08-11 Apocalypse)
    box = lambda t: [k for k in ('obsidian_booty', 'rb_booty', 'apocalypse_booty') if CAL.is_active(k, t)]
    assert [box(ts(2026, 10, d, 12)) for d in (1, 4, 5, 7, 8, 11, 12)] == [['obsidian_booty']] * 2 + [['rb_booty']] * 2 + [
        ['apocalypse_booty']] * 2 + [['obsidian_booty']]
    # shop discounts (the real 52-week sequence, Thursday-Monday): 2026-10-01..05 Best Subscriptions, 08-12 Level Up
    assert CAL.is_active('subscription_sale', ts(2026, 10, 5, 12)) and CAL.is_active('levelup_sale', ts(2026, 10, 8, 12))
    assert not CAL.is_active('levelup_sale', ts(2026, 10, 13, 12))
    wk = lambda t: sorted(k for k in ('gg_weekend_1', 'gg_weekend_3', 'gg_weekend_4', 'nova_weekend') if CAL.is_active(k, t))
    assert [wk(ts(2026, 10, d, 12)) for d in (24, 31)] + [wk(ts(2026, 11, d, 12)) for d in (7, 14, 21)] == [
        ['nova_weekend'], ['gg_weekend_1'], ['gg_weekend_3'], ['gg_weekend_4'], ['nova_weekend']]
    assert wk(ts(2026, 10, 23, 12)) == [] and CAL.is_active('nova_weekend', ts(2026, 10, 25, 23))
    assert [CAL.is_active(k, ts(2026, 11, 1, 12)) for k in ('lf4_day', 'lf4_enhanced')] == [True, False]
    assert [CAL.is_active(k, ts(2026, 11, 8, 12)) for k in ('lf4_day', 'lf4_enhanced')] == [False, True]
    # Fever only while GoP, Mimesis, Protegit run; also with a force-opened partner
    assert not CAL.is_active('fever', ts(2026, 10, 22, 20)) and CAL.is_active('fever', ts(2026, 7, 20, 20))
    CAL.configure(['x', '--event=protegit'])
    assert CAL.is_active('fever', ts(2026, 10, 22, 20)) and CAL.forced('protegit') and not CAL.forced('halloween')
    CAL.configure(['x'])
    # upcoming periods (panel)
    up = [(a.date(), b.date()) for a, b in CAL.upcoming('empyrian', ts(2026, 10, 22))]
    assert up[:2] == [(D(2026, 11, 4), D(2026, 11, 11)), (D(2027, 1, 6), D(2027, 1, 13))], up
    print('engine: OK')


# ------------------------------------------------------------------ 2026 calendar
REAL_2026 = {
    'halloween': [(10, 14, 11, 1)], 'hitac': [(8, 12, 8, 30)], 'immortal_union': [(2, 4, 2, 18)], 'protegit': [(5, 21, 6, 4)],
    'chaos_omen': [(5, 8, 5, 14)], 'plutus': [(1, 14, 1, 28), (7, 15, 8, 2)], 'prosperous': [(2, 16, 2, 22)], 'spring': [(4, 2, 4, 8)],
    'mimesis_mutiny': [(3, 18, 4, 1)], 'return_of_hero': [(10, 21, 11, 19)], 'world_boss': [(6, 17, 7, 1)],
    'empyrian': [(1, 7, 1, 13), (3, 4, 3, 10), (6, 10, 6, 16), (8, 5, 8, 11), (10, 7, 10, 13)],
    'agatus': [(1, 22, 1, 29), (2, 21, 2, 28), (3, 11, 3, 18), (4, 9, 4, 14), (5, 28, 5, 31), (6, 12, 6, 16), (7, 8, 7, 14),
               (8, 26, 8, 31), (9, 23, 9, 26)],
    'vortex_of_greed': [(1, 1, 1, 15), (2, 1, 2, 22), (3, 1, 3, 20), (4, 1, 4, 15), (5, 1, 5, 15), (6, 1, 6, 16), (8, 1, 8, 25),
                        (9, 1, 9, 15), (10, 1, 10, 15)],
}


def calendar_2026():
    CAL.configure(['x'])
    for k, runs in REAL_2026.items():
        for ma, da, mb, db in runs:
            assert day(CAL.period(k, ts(2026, ma, da, 12))) == (D(2026, ma, da), D(2026, mb, db)), (k, ma, da)
            assert CAL.period(k, ts(2026, ma, da) - 3600) is None or k == 'vortex_of_greed' and (ma, da) == (1, 1), (k, ma, da)
    assert CAL.period('vortex_of_greed', ts(2026, 7, 10)) is None                     # no VoG in July 2026
    assert day(CAL.period('labyrinth', ts(2025, 12, 25))) == (D(2025, 12, 17), D(2025, 12, 31))
    assert day(CAL.period('thanksgiving', ts(2025, 12, 1))) == (D(2025, 11, 27), D(2025, 12, 5))
    assert {'halloween', 'return_of_hero'} <= CAL.active(ts(2026, 10, 22, 12))
    print('2026 calendar: OK (%d events)' % len(REAL_2026))


# ------------------------------------------------------------------ map windows
def game_map():
    CAL.configure(['x'])
    SET.configure(path=False)
    kinds = lambda t: {u['type'] for k, s in EVT.specs(t) for u in s.get('alien_spawns', [])} | {
        b['type'] for k, s in EVT.specs(t) for b in s.get('boxes', [])}
    thu, sell = ts(2026, 10, 22, 12), ts(2026, 10, 24, 12)
    assert 'event_curcubitor_{x}' not in kinds(thu) and 'MINI_PUMPKIN' in kinds(thu)    # on a weekday noon there is no Curcubitor, the boxes are there
    assert 'event_curcubitor_{x}' in kinds(ts(2026, 10, 22, 2)) and 'event_curcubitor_{x}' in kinds(sell)   # 01-04:30; weekend 11-15
    dec = lambda d, h: kinds(ts(2026, 12, d, h))
    assert {'event_ice_meteoroid', 'GIFT_BOXES'} <= dec(8, 12) and 'event_santa_{x}' not in dec(8, 12)   # Dec 8-12 of 2025, 52 weeks
    assert 'event_ice_meteoroid' not in dec(14, 12) and 'event_ice_meteoroid' in dec(14, 20)              # evening block 19-22
    assert 'event_santa_{x}' in dec(25, 13) and 'event_santa_{x}' not in dec(25, 15) and 'event_santa_{x}' not in dec(24, 13)
    assert 'GIFT_BOXES' not in dec(8, 9)                                                         # boxes at 10:00
    update(session_always_open=True)                                                                  # the hours go away, the days stay
    assert 'event_curcubitor_{x}' in kinds(thu) and 'event_ice_meteoroid' not in dec(14, 12)
    SET.configure(path=False)
    CAL.configure(['x', '--event=none,winter,halloween'])                                          # forced opening: no window
    assert {'event_curcubitor_{x}', 'event_ice_meteoroid', 'event_santa_{x}', 'GIFT_BOXES'} <= kinds(thu)
    CAL.configure(['x'])
    print('map windows: OK')


# ------------------------------------------------------------------ weekly promotions
def setup(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    k.info_tpl = next((x for e in game.TEMPLATE.replies.get('GalaxyGateBuilderInfoRequest', []) for x in e['response']
                       if x['_m'] == 'GalaxyGateBuilderInfoCommand'), None)
    return pr, m, k


def weekly():
    CAL.configure(['x', '--event=none'])
    pr, m, k = setup('week')
    R = GT.GATES['alpha']['reward']
    only()
    base = k.finish('alpha')[1]['currency']
    n, f = k.info_cmd()
    assert base == dict(ep=R['ep'], honor=R['honor'], uridium=R['uridium']) and f['galaxyGateDay'] is False
    only('gg_double_reward')                                                              # Sunday: EP and honor doubled, not uridium
    assert k.finish('alpha')[1]['currency'] == dict(ep=2 * R['ep'], honor=2 * R['honor'], uridium=R['uridium'])
    assert k.finish('alpha', dispatch=True)[1]['currency'] == dict(ep=2 * R['ep'], honor=2 * R['honor'], uridium=R['uridium'])   # in Dispatch too (forum 160341)
    n, f = k.info_cmd()
    P.decode_message(P.encode_message(n, f))
    assert f['galaxyGateDay'] is True and f['bonusRewardsDay'] is False          # official server recording (Sunday)
    rnd = random.random
    random.random = lambda: 0.0                                                       # all the probabilities hold
    try:
        dia, together = 'resource_collectable_diametrion', ('resource_collectable_kyhalon', 'resource_collectable_tetrathrin',
                                                           'resource_collectable_bifenon')

        def lambda_chance(**kw):
            """Lambda's own lucky reward (GATE1: Alpha-Kuiper 1% Diametrion 70-80 + one of Kyhalon / Tetrathrin / Bifenon; the probabilities
            always hold here) and the ore package (forum: one of Kyhalon / Tetrathrin / Bifenon, 5%) are verified; the rest = the event's rewards."""
            got = k.finish('lambda', **kw)[1]['chance']
            assert got[:1] == [dia] and got[1] in together and got[2] in together, got
            return got[3:]
        only()
        assert lambda_chance() == []                                                    # with no event only its own lucky reward
        only('lf4_day')
        got = lambda_chance()
        assert len(got) == 1 and got[0] in ('equipment_weapon_laser_lf-4', 'ammunition_laser_ucb-100'), got
        assert lambda_chance(dispatch=True) == []
        only('lf4_enhanced')
        assert k.finish('zeta')[1]['chance'][-1] == 'equipment_weapon_laser_lf-4-md' and k.finish('kappa')[1]['chance'][-1] == 'equipment_weapon_laser_lf-4-pd'
        got = lambda_chance()                                                           # forum: Delta/Epsilon/Lambda/Kuiper HP, MD, PD or 10,000 UCB-100
        assert len(got) == 1 and got[0] in ('equipment_weapon_laser_lf-4-hp', 'equipment_weapon_laser_lf-4-md', 'equipment_weapon_laser_lf-4-pd',
                                            'ammunition_laser_ucb-100'), got
        only('gg_weekend_3')
        assert lambda_chance()[-1].startswith(('drone_designs_enigma-', 'pet_designs_mirage-'))    # Mirage / Enigma (ETK2)
        only('gg_weekend_1')                                                       # Goliath package: an owned one does not drop
        gol = ['ship_g-%s' % g for g in ('centaur', 'peacemaker', 'sovereign', 'vanquisher', 'surgeon')]
        for g in gol[:4]:
            m.prize(g, 1)
        assert gol[3] in {s['lootId'] for s in pr.d['ships'].values()}
        assert k.finish('streuner')[1]['chance'][-1] == gol[4]
        only('nova_weekend')
        n0 = pr.resource('resource_collectable_neu')
        k.finish('epsilon')
        assert pr.resource('resource_collectable_neu') == n0 + 99                  # Epsilon 99 (ETK2: per gate 126 / 99 / 45 / 99)
    finally:
        random.random = rnd
    # Booty rotation (bp-calendar): half-week blocks R&B -> Apocalypse -> Obsidian; 2026-10-19..21 Apocalypse, 22..25 Obsidian
    SET.configure(path=False)
    CAL.configure(['x'])
    on = lambda kind: [LOOT.active(kind, ts(2026, 10, d, 12)) for d in range(19, 26)]             # Monday - Sunday
    assert on('BLACK_BOOTY_BOX') == [False, False, False, True, True, True, True]
    assert on('PIRATE_BOOTY_RED') == on('PIRATE_BOOTY_BLUE') == [False] * 7
    assert on('MASQUE_BOOTY_BOX') == [True, True, True, False, False, False, False]
    assert 'PirateBootyRedAndBlue' not in CAL.ALWAYS and 'PirateBootyRedAndBlue' in CAL.EVENTS['rb_booty']['kinds']
    update(events={'obsidian_booty': 'on'})
    assert all(on('BLACK_BOOTY_BOX'))
    SET.configure(path=False)
    print('weekly promotions: OK')


# ------------------------------------------------------------------ news and login calendars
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


def news():
    CAL.configure(['x'])
    assert CAL.news('agatus', ts(2026, 9, 24, 12)) == ['agatusBreach-202609']
    assert CAL.news('agatus', ts(2027, 9, 23, 12)) == ['agatusBreach']                 # no 2027 news in the client: general news
    assert CAL.news('plutus', ts(2026, 7, 20, 12)) == ['gauntletOfPlutusJul2026', 'battlePass-gop']
    assert CAL.news('obsidian_booty', ts(2026, 9, 16, 12)) == ['obsidianSep2026'] and CAL.news('obsidian_booty', ts(2026, 10, 21, 12)) == []
    assert CAL.news('empyrian', ts(2026, 10, 8, 12)) == ['empyrian_Oct2026'] and CAL.news('gg_double_reward', ts(2026, 10, 25, 12)) == ['ggDouble']
    n, f = CAL.event_cmd(ts(2026, 7, 20, 12))
    P.decode_message(P.encode_message(n, f))
    types = [m['type'] for m in f['activeCommands']]
    assert {'BE_gauntletOfPlutusJul2026', 'BE_battlePass-gop', 'MiniClientReward'} <= set(types) and len(types) == len(set(types))
    types = [m['type'] for m in CAL.event_cmd(ts(2026, 10, 22, 12))[1]['activeCommands']]
    assert {'BE_halloweenoct2026', 'BE_returnofhero2025'} <= set(types) and not any(t.startswith('BE_halloweenoct2025') for t in types)
    # login calendar: also at Prosperous (renewed per period)
    assert DRW.mini_event(ts(2026, 2, 18, 12)) == ('prosperous', 'prosperous-2026') and DRW.mini_event(ts(2026, 9, 1, 12)) == (None, None)
    # Command Center: clicks are counted in the profile, the counters of the client's news go to the info request
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'haber.json'))
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    for name, f in (('VersionRequest', dict(version='x')), ('LoginRequest', {}), ('ReadyRequest', dict(readyTypeStr='', readyType=1))):
        s.on_packet(name, 0, f, None)
    try:
        for _ in range(2):
            s.on_packet('CommandCenterNewsClickedRequest', 0, dict(eventId=13005, newsId='halloweenoct2026'), None)
        i = len(sock.msgs)
        info = [dict(_='CommandCenterNewsClickedRequest', eventId=13005, newsId='halloweenoct2026'),
                dict(_='CommandCenterNewsClickedRequest', eventId=13006, newsId='battlePass')]
        s.on_packet('CommandCenterNewsInfoRequest', 0, dict(newsInfo=info), None)
        got = [f for n, f in sock.msgs[i:] if n == 'CommandCenterInfoCommand']
        assert pr.d['news_read'] == {'halloweenoct2026': 2}
        assert got and [(m['eventId'], m['newsId'], m['clickCount']) for m in got[-1]['ids']] == [(13005, 'halloweenoct2026', 2)], got
    finally:
        if s.world:
            s.world.stop()
    print('news and login calendars: OK')


# ------------------------------------------------------------------ new events
def new_events():
    CAL.configure(['x'])
    SET.configure(path=False)
    # calendar: Prometheus Thanksgiving +1..+6, Perseus in September (in 2027 52 weeks after the 2026 run), Athena / Goal Rush in the past
    assert day(CAL.period('prometheus', ts(2026, 11, 28, 12))) == (D(2026, 11, 27), D(2026, 12, 2))
    assert day(CAL.period('perseus', ts(2027, 9, 10, 12))) == (D(2027, 9, 8), D(2027, 9, 14))
    assert day(CAL.period('athena', ts(2024, 8, 1, 12))) == (D(2024, 7, 26), D(2024, 8, 11)) and CAL.period('athena', ts(2026, 8, 1)) is None
    assert day(CAL.period('goal_rush', ts(2025, 7, 1, 12))) == (D(2025, 6, 25), D(2025, 7, 27))
    # the boxes spawn while the event runs; Cosmic Cache (Perseus) and the football box (Goal Rush) on X maps
    assert LOOT.active('PERSEUS_BLESSING_BOOTY_BOX', ts(2026, 9, 10, 12)) and not LOOT.active('PERSEUS_BLESSING_BOOTY_BOX', ts(2026, 10, 22, 12))
    assert LOOT.active('PROMETHEUS_BOOTY_BOX', ts(2026, 11, 28, 12)) and not LOOT.active('LAUREL_BOX', ts(2026, 10, 22, 12))
    boxes = lambda t, mc: {b['type']: b for k, s in EVT.specs(t) if mc in s['maps'] for b in s.get('boxes', [])}
    assert 'COSMIC_CACHE' in boxes(ts(2026, 9, 10, 12), 'X-1') and 'COSMIC_CACHE' not in boxes(ts(2026, 10, 22, 12), 'X-1')
    fb = boxes(ts(2025, 7, 1, 12), 'X-5').get('FOOTBALL_BOX')
    assert fb and 'FOOTBALL_BOX' not in boxes(ts(2025, 7, 1, 12), 'X-1')
    assert EVT.roll(fb)[0][0] in {r[0] for r in fb['contents']} and sum(r[0].startswith('drone_designs_drone-champion-') for r in fb['contents']) >= 28   # + 16 consumption rows (ETK2)
    assert LOOT.box_event('BATTLEPASS', ts(2026, 10, 22, 12)) == 'halloween' and not LOOT.active('BATTLEPASS', ts(2026, 9, 14, 12))
    assert LOOT.box_event('BATTLEPASS', ts(2026, 9, 1, 12)) == 'astral_ascension'          # 09-01..09-10 (wiki: Astral Ascension's Battle Pass)
    # gate keys
    pr, m, k = setup('new')
    rnd = random.random
    random.random = lambda: 0.0
    try:
        for ev, gate, key, n in (('prometheus', 'alpha', 'resource_booty-key-prometheus', 2), ('perseus', 'zeta', 'resource_booty-key-perseus', 1),
                                 ('athena', 'kappa', 'resource_booty-key-laurel', 1)):
            only(ev)
            n0 = pr.resource(key)
            assert key in k.finish(gate)[1]['chance'] and pr.resource(key) == n0 + n, ev
        only()
        assert not any('booty-key' in x for x in k.finish('alpha')[1]['chance'])
        # Battle Pass Box: the running event's Battle Pass rewards; if the event is over, the key comes back
        only('plutus')
        assert LOOT.pick(pr, 'BATTLEPASS')[0] in {r[0] for r in LOOT.BOXES['BATTLEPASS']['reward_event']['plutus']}
        only()
        assert LOOT.pick(pr, 'BATTLEPASS') == ('resource_battle-pass-key', 1)
    finally:
        random.random = rnd
        SET.configure(path=False)
    # Hitac 2.0: the second rover, 10 minutes each on 4-1 / 4-2 / 4-3
    (k1, g1), (k2, g2) = EVT.rovers('hitac')
    assert (k1, g1['type'], k2, g2['type']) == ('hitac', 'event_hitac_mothership', 'hitac#1', 'event_hitac2_mothership')
    t0 = EVT.ROVER['hitac#1'] = ts(2026, 8, 20, 12)
    assert [EVT.route_at('hitac#1', g2, t0 + i * 600) for i in range(4)] == ['4-1', '4-2', '4-3', '4-1']
    T = WD.CFG['types']
    assert T['event_hitac2_mothership']['behavior']['summon_on_hit']['type'] == 'event_hitac2_minion' and 'event_hitac2_minion' in T
    # Valentine Box: every edition of Styxus and Charopos drops it
    vb = [T[t]['box'] for t in T if t.startswith(('event_styxus_x', 'event_charopos_x'))]
    assert vb and {b['type'] for b in vb} == {'STYXUS_BOX', 'CHAROPOS_BOX'}
    got = EVT.roll(vb[0])
    assert len(got) == 1 and got[0][0] in {r[0] for r in vb[0]['contents']}
    print('new events: OK')


# ------------------------------------------------------------------ map decorations and permanent mode types
def decorations():
    CAL.configure(['x'])
    SET.configure(path=False)
    on = lambda t: [(f['type'], f['active'], [a['value'] for a in f['attributes']]) for n, f in CAL.mood_cmds(CAL.active(t))]
    assert (12, True, []) in on(ts(2026, 11, 28, 12)) and (14, True, []) in on(ts(2026, 4, 5, 12))     # Prometheus Days (PROPAGANDA_ASTEROIDS 12), Paskalya (EASTER2016 14): the client's enum ordinals
    assert on(ts(2026, 12, 20, 12)) == [(10, True, [3]), (13, True, [])] and on(ts(2026, 10, 22, 12)) == []   # big icebergs in winter (ICEBERG 10); the December Fiesta Gate's decoration (13)
    ch = [(f['type'], f['active']) for n, f in CAL.mood_cmds(CAL.active(ts(2026, 12, 3, 12)), CAL.active(ts(2026, 12, 2, 12)))]
    assert (12, False) in ch and not any(t == 10 for t, a in ch)                                             # Prometheus ends, winter continues
    for n, f in CAL.mood_cmds(CAL.active(ts(2026, 12, 20, 12))):
        mid, name, d, left, err = P.decode_message(P.encode_message(n, f))
        assert not err and d['active'] and (d['type'], [a['value'] for a in d['attributes']]) in ((10, [3]), (13, [])), d
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'sus.json'))
    only('winter')
    try:
        names = [(n, f.get('type')) for n, f in game.TEMPLATE.batch('ready', pr) if n == 'EventActivationStateCommand']
        assert names == [('EventActivationStateCommand', 15), ('EventActivationStateCommand', 10)], names
    finally:
        SET.configure(path=False)
    types = lambda t: {m['type'] for m in CAL.event_cmd(t)[1]['activeCommands']}
    assert {'RogueLiteRanking', 'RogueLiteJumpGate', 'Expedition', 'TrinityTrials', 'ArmoryUnlock', 'BonusGGReward'} <= types(ts(2026, 10, 22, 12))
    assert 'StrikeAndExit' in types(ts(2026, 10, 10, 12)) and 'StrikeAndExit' not in types(ts(2026, 10, 22, 12))   # VoG Oct 1-15
    print('map decorations and permanent mode types: OK')


# ------------------------------------------------------------------ Battle Pass
BP_2026 = {'halloween': (ts(2026, 10, 22, 12), 'pass_halloween2026.xml', 28, 182),
           'immortal_union': (ts(2026, 2, 10, 12), 'pass_valentine2026.xml', 26, 176),
           'hitac': (ts(2026, 8, 20, 12), 'pass_offline_hitac.xml', 26, 171), 'protegit': (ts(2026, 5, 25, 12), 'pass_offline_protegit.xml', 25, 157),
           'mimesis_mutiny': (ts(2026, 3, 20, 12), 'pass_offline_mimesis_mutiny.xml', 27, 159),
           'plutus': (ts(2026, 7, 20, 12), 'pass_offline_plutus.xml', 27, 167),
           'world_boss': (ts(2026, 6, 20, 12), 'pass_offline_world_boss.xml', 22, 147),
           'labyrinth': (ts(2026, 12, 20, 12), 'pass_offline_labyrinth.xml', 33, 184)}


def battle_pass():
    CAL.configure(['x'])
    SET.configure(path=False)
    # the login in news() opened today's pass (real date): its run keeps that event open past its period (PASS_RUNS) and would win the
    # conflict with the event checked here (spacecup's pass on 2026-12-11 over the Labyrinth on 12-20)
    CAL.PASS_RUNS.clear()
    for ev, (t, name, n, keys) in BP_2026.items():
        bp = BPS.PASSES[ev]
        assert BPS.event_key(t) == '%s-2026' % ev and bp['file'] == name and len(bp['quests']) == n, ev
        assert sum(r['key'] for r in bp['rewards'].values()) == keys and set(bp['quests']) == set(bp['rewards']), ev
        xml = open(os.path.join(SERVER, 'cdn', 'xml', 'events', 'battlepass', name), encoding='utf8').read()   # the client reads from the CDN
        assert sorted(map(int, re.findall(r'questId="(\d+)"', xml))) == sorted(bp['quests']), ev
        assert {'BattlePass', 'BattlePassKeyExchange'} <= {m['type'] for m in CAL.event_cmd(t)[1]['activeCommands']}, ev
    assert 'BE_battlePass-valentine' in {m['type'] for m in CAL.event_cmd(BP_2026['immortal_union'][0])[1]['activeCommands']}
    pr, m, k = setup('bp')
    b = BPS.BattlePass(pr, lambda x: None)
    b.m, m.tickets = m, (None, b, None)
    only('immortal_union')
    try:
        msgs = b.login_msgs()
        P.decode_message(P.encode_message(*msgs[0]))
        info = msgs[0][1]
        assert info['filename'] == 'pass_valentine2026.xml' and len(info['battlePassQuestModuleList']) == 26
        st = pr.d['battle_pass']
        for _ in range(100):
            b.event('kill', npc=230)                                         # 500434 Golden bloom: 100 Lanatum
        assert st['period'].startswith('immortal_union-') and st['done'] == [500434]
        u0 = pr.ammo('ammunition_laser_ucb-100')
        b.collect()
        m.reward('resource_battle-pass', 1)
        assert pr.ammo('ammunition_laser_ucb-100') == u0 + 4000 and pr.resource(BPS.KEY) == 1    # XML: 4,000 UCB-100, 1 key
        only('hitac')                                                        # the event changed: Hitac's pass, the period anew
        b.event('kill', npc=299)
        assert st['period'].startswith('hitac-') and not st['purchased'] and st['done'] == [] and st['value'].get('500346')
        assert b.info_cmd()[1]['filename'] == 'pass_offline_hitac.xml'
        b.grant_pass(3)                                                      # not purchased yet: one is used, the other two stay in storage
        assert st['purchased'] and pr.resource(BPS.PASS_ITEM) == 2
    finally:
        SET.configure(path=False)
    # the remaining keys at the end of the event go to honor (5,000)
    es = ES.EventEnd(pr, m, lambda x: None)
    es.tick(ts(2026, 2, 10, 12))
    h0 = pr.d['pilot'].get('honourPoints', 0)
    es.tick(ts(2026, 2, 20, 12))
    assert pr.resource(BPS.KEY) == 0 and pr.d['pilot'].get('honourPoints', 0) == h0 + 5000
    print('Battle Pass: OK (%d events)' % len(BP_2026))


def battle_pass_menu():
    """The Objectives (battle_pass) menu item is visible only while a pass runs (user 2026-11-03: after Halloween ended the window opened empty);
    when a pass opens during the game, the item and the pass's window data arrive."""
    CAL.configure(['x'])
    only()
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'bp_menu.json'))
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        for name, f in (('VersionRequest', dict(version='x')), ('LoginRequest', {}), ('ReadyRequest', dict(readyTypeStr='', readyType=1))):
            s.on_packet(name, 0, f, None)
        assert not pr.window_item('battle_pass')['visible'] and not [n for n, f in sock.msgs if n == 'BattlePassInfoCommand']
        s.tick(time.time())
        only('hitac')
        i = len(sock.msgs)
        s.cal_next = 0
        s.tick(time.time())
        got = sock.msgs[i:]
        assert [f['visible'] for n, f in got if n == 'WindowItemCommand' and f['itemId'] == 'battle_pass'] == [True], got
        assert [f['filename'] for n, f in got if n == 'BattlePassInfoCommand'] == ['pass_offline_hitac.xml'], got
    finally:
        SET.configure(path=False)
        CAL.PASS_RUNS.clear()
        if s.world:
            s.world.stop()
    print('Battle Pass menu item: OK')


def battle_pass_closed():
    """The pass of a manually opened event stops, and does not keep the event open, when the event in the panel returns to 'By calendar' (user 2026-11-03: when Mimesis
    Mutiny was closed the pass and the event went on); a pass opened by the calendar continues even if the calendar ends."""
    CAL.configure(['x'])
    pr, m, k = setup('bp_closed')
    b = BPS.BattlePass(pr, lambda x: None)
    t = ts(2026, 11, 3, 12)                                     # Mimesis is not in the calendar
    try:
        update(events={'mimesis_mutiny': 'on'})
        assert b.ensure(t) == 'mimesis_mutiny-2026' and CAL.is_active('mimesis_mutiny', t)
        update(events={})
        assert b.ensure(t) is None and not CAL.is_active('mimesis_mutiny', t) and BPS.event_key(t) is None
        update(events={'mimesis_mutiny': 'on'})                 # when reopened the same pass continues
        assert b.ensure(t) == 'mimesis_mutiny-2026'
        update(events={})
        CAL.PASS_RUNS.clear()
        pr.d.pop('battle_pass')
        assert b.ensure(ts(2026, 3, 30, 12)) == 'mimesis_mutiny-2026'      # opened by the calendar (March 18 - April 1)
        assert b.ensure(ts(2026, 4, 5, 12)) == 'mimesis_mutiny-2026' and CAL.is_active('mimesis_mutiny', ts(2026, 4, 5, 12))
    finally:
        SET.configure(path=False)
        CAL.PASS_RUNS.clear()
    print('Battle Pass closing: OK')


def main():
    engine()
    calendar_2026()
    game_map()
    weekly()
    news()
    new_events()
    decorations()
    battle_pass()
    battle_pass_menu()
    battle_pass_closed()
    print('OK: calendar engine (year-specific, holidays, 52-week repeat, hours, week of the month, week cycle, Fever), 2026 '
          'calendar, map windows, weekly promotions (Sunday double, LF-4 days, GG weekends, N.E.U., Booty rotation), '
          'Command Center news, login calendars, new events (Prometheus, Perseus, Athena, Goal Rush, Battle Pass Box, '
          'Hitac 2.0, Valentine Box), map decorations, permanent mode types, Battle Pass per event')


if __name__ == '__main__':
    main()
