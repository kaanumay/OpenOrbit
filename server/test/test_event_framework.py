"""Quest and event framework test (roadmap stage 7; without a client):
- calendar: yearly and weekly events (in local time), the player's choice (--event), EventUpdateCommand, achievement groups,
  Upgrade Hour / Dispatch Day / gate discount / Kronos day / gold box links;
- timed and restricted quests: time condition, QuestFailedCommand when time runs out, failure on death;
- Season Pass: the windows at login, quest selection (daily 3+2, weekly 5+3, seasonal), progress and points from events, the "finish N daily"
  quest, collecting rewards (no Gold reward without Gold), Gold Pass (pending Gold quest points), level purchase, refresh (free/paid),
  day change, season end (uncollected rewards are given);
- Battle Pass: no window outside an event, quest progress, collecting, Battle Pass purchase (keys), key exchange and limit;
- Mini Client, Monthly Deluxe, the Unity client reward;
- map events: event aliens, summon quota and bosses, drops, Trick or Treat on the Curcubitor (not both at once;
  no cargo box), the CANDY_CARGO cargo box at Halloween, bosses fleeing, the indicator,
  summoner aliens (Agatus, Ice Meteoroid), no spawning and cleanup when the event ends, event recipes;
- session: the login bundle and requests.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_event_framework.py
"""
import datetime, json, os, random, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_event_framework_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import world as world_module                  # noqa: E402
import map_links as H            # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
import achievement as ACV         # noqa: E402
import season as SZN           # noqa: E402
import battle_pass as BPS    # noqa: E402
import daily_rewards as DRW     # noqa: E402
import quest as GR            # noqa: E402
import quest_tracker as GT      # noqa: E402
import assembly as ASM        # noqa: E402
import upgrades as UPG        # noqa: E402
import dispatch as DSP        # noqa: E402
import loot as LOOT          # noqa: E402
import shop as SHP           # noqa: E402
import galaxy_gates as KG             # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()


def ts(*a):
    return datetime.datetime(*a).timestamp()


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def enc(msgs):
    send(msgs)
    return [n for n, f in msgs]


def first(msgs, name):
    return next((f for n, f in msgs if n == name), None)


def texts(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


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

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = KG.Gates(pr, lambda s: None)
    m.gates.m = m
    return m


# ------------------------------------------------------------------ calendar
def calendar():
    CAL.configure(['x'])
    oct15 = ts(2026, 10, 15, 12)                                                    # Thursday
    weekly = {k for k, e in CAL.EVENTS.items() if 'periods' not in e}
    assert CAL.active(oct15) - weekly == {'halloween', 'vortex_of_greed'}            # E8: ToT Oct 14 - Nov 1, VoG Oct 1-15 (2026)
    assert CAL.active(oct15) & weekly == {'urgent_quests', 'rb_booty', 'subscription_sale'}   # bp-calendar 2026-10-15; Fever only while GoP, Mimesis, Protegit run
    # Sunday: ToT's last day; VoG after the last known day (Oct 22): 52 weeks after the November 2025 run (Oct 31 - Nov 14)
    assert CAL.active(ts(2026, 11, 1, 12)) - weekly == {'halloween', 'return_of_hero', 'vortex_of_greed', 'kristallon_apotheosis'}
    assert CAL.active(ts(2026, 11, 1, 12)) & weekly == {'urgent_quests', 'gate_weekend', 'gg_double_reward', 'lf4_day', 'apocalypse_booty',
                                                        'gg_weekend_1', 'levelup_sale'}      # bp-calendar 2026-11-01
    fri = ts(2026, 10, 16, 19, 30)                                                  # the 3rd Friday of the month 19-20: Upgrade Hour
    assert CAL.is_active('upgrade_hour', fri) and UPG.bonus_hour(fri) == 0.25
    assert not CAL.is_active('upgrade_hour', ts(2026, 10, 16, 20, 30)) and not CAL.is_active('upgrade_hour', ts(2026, 10, 23, 19, 30))
    sell = ts(2026, 10, 17, 20, 30)
    assert {'gate_weekend', 'kronos_day'} <= CAL.active(sell) and 'upgrade_hour' not in CAL.active(sell)
    assert DSP.dispatch_day(ts(2026, 10, 19, 9)) and not DSP.dispatch_day(ts(2026, 10, 20, 9))      # Monday, Tuesday
    fri = [ts(2026, 10, 16, 12), ts(2026, 10, 23, 12)]                                 # the 3rd and 4th Friday of the month
    assert [CAL.is_active('gold_booty_box', t) for t in fri] == [False, True]
    assert LOOT.BOXES['PIRATE_BOOTY_GOLD'].get('calendar') and LOOT.active('PIRATE_BOOTY_GOLD', fri[1]) and not LOOT.active('PIRATE_BOOTY_GOLD', fri[0])
    assert CAL.period('halloween', oct15) == (ts(2026, 10, 14), ts(2026, 11, 2)) and int(CAL.time_left('halloween', oct15)) == 17 * 86400 + 12 * 3600
    assert CAL.active(ts(2026, 12, 24, 10)) >= {'winter'} and CAL.active(ts(2026, 2, 14, 10)) >= {'immortal_union'}
    CAL.configure(['x', '--event=agatus,winter'])
    assert {'agatus', 'winter'} <= CAL.active(ts(2026, 6, 1, 12)) and 'halloween' not in CAL.active(ts(2026, 6, 1, 12))
    CAL.configure(['x', '--event=none'])
    assert CAL.active(oct15) - weekly == set() and CAL.is_active('rb_booty', oct15)              # the weeklies continue
    CAL.configure(['x', '--event=all'])
    on = CAL.active(ts(2026, 6, 1, 12))
    # of the overlapping ones (N1: those with a Battle Pass, the same map decoration, the cargo appearance) only one: the one that started first
    assert {'agatus', 'winter'} <= on and len(on & CAL.CONFLICTS['hitac'] | on & {'hitac'}) == 1, on
    assert all(not (CAL.CONFLICTS[k] & on) for k in on)
    CAL.configure(['x'])
    n, f = CAL.event_cmd(oct15)
    enc([(n, f)])
    types = [e['type'] for e in f['activeCommands']]
    assert {'UridiumBank', 'SeasonPass', 'GhostBosses', 'BattlePass', 'MiniClientReward'} <= set(types) and len(types) == len(set(types))
    assert next(e for e in f['activeCommands'] if e['type'] == 'GhostBosses')['timeLeft'] == int(CAL.time_left('halloween', oct15))
    # achievements: counted while the Halloween group is active
    assert ACV.set_events(CAL.achievement_groups(oct15)) and 'EVENT_HALLOWEEN' in ACV.ACTIVE_EVENTS
    pumpkin = next(a for a, x in ACV.ACH.items() if x['group'] == 'EVENT_HALLOWEEN' and x['levels'][0]['class_name'] == 'AvatarTypeKill')
    assert pumpkin in ACV.BY_KIND['kill']
    ACV.set_events(CAL.achievement_groups(ts(2026, 6, 1, 12)))
    assert pumpkin not in ACV.BY_KIND.get('kill', [])


# ------------------------------------------------------------------ timed quests
def timed_quests():
    pr = new_profile('quest')
    pr.d['pilot']['level'] = 30
    g = GR.Quests(pr, lambda s: None)
    got = []
    g.send = got.extend
    q = 108007                                                                  # School of Lordakia: 30 Lordakia, 5 dk
    assert GR.QUESTS[q]['duration_sec'] == 300
    pr.d['quests']['done'] = sorted(set(pr.d['quests']['done']) | set(GR.QUESTS[q]['previous']))
    msgs = g.accept(q)
    enc(msgs)
    d = first(msgs, 'QuestInitializationCommand')['quest']
    haste = [c for c in GR.conditions(d['rootCase']) if c['type'] == GR.HASTE]
    assert haste and haste[0]['targetValue'] == 300000 and haste[0]['state']['currentValue'] < 5000
    g.tick(time.time())
    enc(got)
    assert first(got, 'QuestConditionUpdateCommand')['questConditionId'] == haste[0]['id']
    pr.d['quests']['active'][str(q)][GR.START] = time.time() - 301
    got.clear()
    g.next_tick = 0
    g.tick(time.time())
    enc(got)
    assert first(got, 'QuestFailedCommand') == {'id': q} and str(q) not in pr.d['quests']['active']
    assert g.status(q)[0] == GR.NOT_STARTED                                     # can be taken again
    # without dying: failed on death
    v = 121012
    assert GR.QUESTS[v]['failed'] == [{'type': 'death'}]
    pr.d['quests']['done'] = sorted(set(pr.d['quests']['done']) | set(GR.QUESTS[v]['previous']))
    enc(g.accept(v))
    msgs = g.broken('death')
    enc(msgs)
    assert first(msgs, 'QuestFailedCommand') == {'id': v}
    assert g.broken('death') == []


# ------------------------------------------------------------------ Season Pass
def season():
    CAL.configure(['x'])
    pr = new_profile('season')
    m = shop(pr)
    s = SZN.Season(pr, lambda x: None)
    s.m = m
    got = []
    s.send = got.extend
    msgs = s.login_msgs()
    assert enc(msgs) == ['SeasonPassStatusCommand', 'SeasonPassMissionInfoCommand', 'SeasonPointsInfoCommand', 'SeasonPassRewardInfoCommand']
    st = pr.d['season']
    assert st['period'] == SZN.seasons()[-1] and len(st['daily']) == 5 and len(st['weekly']) == 8 and len(st['seasonal']) == 20
    codes = {it['questDefinitionModule']['id']: it['missionStatus']['type'] for it in first(msgs, 'SeasonPassMissionInfoCommand')['missionItems']}
    assert sorted(codes[q] for q in st['daily']) == [0, 0, 0, 2, 2]                       # Gold quest: needs the Gold Pass
    status = first(msgs, 'SeasonPassStatusCommand')
    assert len(status['pointsCost']) == 90 and status['timeToEventEnd'] > 0 and not status['goldPass']
    # the intro (showTips) once per season: the client opens the window at login (H56)
    assert status['showTips'] is True and first(s.login_msgs(), 'SeasonPassStatusCommand')['showTips'] is False
    # free reward; the Gold reward is not collected without Gold
    u0 = pr.d['pilot']['uridium']
    msgs = s.claim({'level': 0, 'goldPass': False, 'extGoldPass': False})
    enc(msgs)
    assert first(msgs, 'SeasonPassRewardClaimCommand') == {'extGoldPass': False, 'goldPass': False, 'claimed': True, 'level': 0}
    assert pr.resource('resource_collectable_schism') == 5
    assert texts(s.claim({'level': 0, 'goldPass': True})) == ['0|A|STM|sp_error_no-claimable-rewards']
    assert texts(s.claim({'level': 0})) == ['0|A|STM|sp_error_no-claimable-rewards']           # not a second time
    # quest progress: CARGO 20 (701005 in the recording) and TIMER 15 min (701002)
    rest = sorted((q for q in st['daily'] if q not in (701005, 701002)), key=lambda q: not SZN.MISSIONS[q]['gold'])   # the Gold quest needs it below
    st['daily'][:] = [701005, 701002] + rest[:3]   # if it is already in the day's selection it must not count twice
    for _ in range(19):
        s.event('cargo')
    assert st['value']['701005']['70100501'] == 19 and 701005 not in st['done']
    got.clear()
    s.event('cargo')
    enc(got)
    assert '0|A|STM|sp_daily-mission-completed' in texts(got) and first(got, 'QuestCompletedCommand') == {'id': 701005, 'rating': 0}
    assert st['points'] == 25 and first(got, 'SeasonPointsInfoCommand') == {'points': 25}
    assert not first(got, 'SeasonPassRewardInfoCommand')                  # level unchanged: the grid is not sent
    lv_msgs = s.add_points(200)                                         # on level-up the grid too (live test H44)
    assert [n for n, f in lv_msgs] == ['SeasonPointsInfoCommand', 'SeasonPassRewardInfoCommand']
    with pr.lock:
        st['points'] -= 200
    assert st['value']['700026']['70002601'] == 1                       # seasonal quest: finish 200 daily quests (match 5)
    for _ in range(15):
        s.event('minute')
    # (the other minute quests in the pool finish too: the wiki pool; the Gold quests' points when the Gold Pass comes)
    assert 701002 in st['done'] and st['points'] == sum(SZN.points_of(q) for q in st['done'] if not SZN.MISSIONS[q]['gold'])
    score0 = st['points']
    # a Gold quest finishes without Gold: the points when the Gold Pass comes
    gold_q = next(q for q in st['daily'] if SZN.MISSIONS[q]['gold'])
    for c in GR.conditions(SZN.MISSIONS[gold_q]['definition']['rootCase']):
        st['value'].setdefault(str(gold_q), {})[str(c['id'])] = c['targetValue'] - 1
    root = SZN.MISSIONS[gold_q]['definition']['rootCase']
    with pr.lock:
        for c in GR.conditions(root):
            st['value'][str(gold_q)][str(c['id'])] = c['targetValue']
    enc(s.complete(gold_q))
    assert s.status_code(gold_q) == 5 and st['points'] == score0
    msgs = s.grant('resource_gold-pass', 1)
    enc(msgs)
    assert st['gold'] and s.status_code(gold_q) == 4 and st['points'] == score0 + SZN.points_of(gold_q)
    assert first(msgs, 'SeasonPassStatusCommand')['goldPass'] is True
    # level purchase
    lv, u0 = s.level(), pr.d['pilot']['uridium']
    msgs = s.buy_levels({'amount': 2})
    enc(msgs)
    assert first(msgs, 'SeasonPassLevelPurchaseCommand') == {'success': True} and s.level() == lv + 2
    assert pr.d['pilot']['uridium'] == u0 - sum(SZN.UCOST[lv + 1:lv + 3])
    # collect all: free and Gold
    msgs = s.claim_all({'spcId': 0})
    enc(msgs)
    assert set(st['claimed']['gold']) == {x[0] for x in SZN.S['reward']['gold'] if x[0] <= s.level()}
    # refresh: 1 free per day, then 500 U; a finished quest is not refreshed
    q0 = next(q for q in st['daily'] if q not in st['done'])
    u0 = pr.d['pilot']['uridium']
    enc(s.refresh({'questId': q0, 'costType': 0}))
    assert q0 not in st['daily'] and pr.d['pilot']['uridium'] == u0
    q1 = next(q for q in st['daily'] if q not in st['done'])
    enc(s.refresh({'questId': q1, 'costType': 1}))
    assert q1 not in st['daily'] and pr.d['pilot']['uridium'] == u0 - SZN.refresh_price(0)
    assert s.refresh({'questId': 701005}) and 701005 in st['daily']
    # day change: new dailies, refresh reset
    tomorrow = time.time() + 86400
    old = list(st['daily'])
    s.ensure(tomorrow)
    assert st['day'] == SZN.day_id(tomorrow) and st['renewal']['day'] == 0 and not (set(st['done']) & set(old) - set(st['daily']))
    # season end: uncollected rewards are given, the season resets
    st['points'] = SZN.threshold(5)
    nxt = s.end() + 3600
    msgs = s.ensure(nxt)
    enc(msgs)
    assert '0|A|STM|sp_season-has-ended_description' in texts(msgs)
    assert pr.d['season']['period'] == SZN.seasons(nxt)[-1] and pr.d['season']['points'] == 0 and not pr.d['season']['gold']
    assert pr.d['season']['start'] == nxt
    # shop: Gold Pass and point packages
    assert m.contents('resource_gold-pass', 1) == [('resource_gold-pass', 1)]
    assert m.contents('package_event-deal-double-goldpass', 1) == [('resource_gold-pass', 1), ('resource_ext-gold-pass', 1)]
    m.tickets = (s, None, None)
    enc(m.reward('resource_season-pass-point', 300))
    assert pr.d['season']['points'] == 300


# ------------------------------------------------------------------ Battle Pass
def battle_pass():
    pr = new_profile('ticket')
    m = shop(pr)
    b = BPS.BattlePass(pr, lambda x: None)
    b.m = m
    m.tickets = (None, b, None)
    got = []
    b.send = got.extend
    CAL.configure(['x', '--event=none'])
    assert b.login_msgs() == [] and not b.active()
    CAL.configure(['x', '--event=none,halloween'])
    msgs = b.login_msgs()
    assert enc(msgs) == ['BattlePassInfoCommand', 'BattlePassKeyExchangeInfoCommand', 'BattlePassWindowSettingsModule']
    info = first(msgs, 'BattlePassInfoCommand')
    assert info['filename'] == 'pass_halloween2026.xml' and len(info['battlePassQuestModuleList']) == 28
    assert pr.d['battle_pass']['period'] == 'halloween-%d' % time.localtime().tm_year
    for _ in range(3):
        b.event('kill', npc=34)                                              # 500373: 3 x npc 34
    enc(got)
    st = pr.d['battle_pass']
    assert 500373 in st['done'] and st['to_collect'] == [500373] and first(got, 'QuestCompletedCommand') == {'id': 500373, 'rating': 0}
    assert st['value'][str(500382)]                                          # "finish 16 quests" advanced
    msgs = b.collect()
    enc(msgs)
    assert pr.ammo('ammunition_specialammo_emote_alien-horror') == 20 and pr.resource(BPS.KEY) == 0 and st['collected'] == [500373]
    msgs = m.reward('resource_battle-pass', 1)
    enc(msgs)
    assert st['purchased'] and pr.resource(BPS.KEY) == 1                         # the collected quest's key
    msgs = b.exchange({'exchangeReward': 'pet-fuel-x1000'})
    enc(msgs)
    up = first(msgs, 'BattlePassKeyExchangeUpdateCommand')
    assert up['claimCount'] == 1 and up['numOfKeys'] == 0 and pr.resource(BPS.KEY) == 0
    up = first(b.exchange({'exchangeReward': 'pet-fuel-x1000'}), 'BattlePassKeyExchangeUpdateCommand')
    assert up['claimCount'] == 1                                             # no key
    pr.add_resource(BPS.KEY, 100)
    for _ in range(12):
        b.exchange({'exchangeReward': 'pet-fuel-x1000'})
    assert st['exchange']['pet-fuel-x1000'] == BPS.EXCHANGE['pet-fuel-x1000']['limit']
    b.set_filter({'battlePassWindowSettingsModule': {'battlePassItemFilters': ['special']}})
    assert st['filters'] == ['special']


# ------------------------------------------------------------------ daily rewards
def daily_rewards():
    CAL.configure(['x', '--event=none,halloween'])
    pr = new_profile('reward')
    m = shop(pr)
    o = DRW.DailyReward(pr, lambda x: None)
    o.m = m
    m.tickets = (None, None, o)
    got = []
    o.send = got.extend
    msgs = o.login_msgs()
    assert enc(msgs) == ['MonthlyDeluxeInfoCommand', 'EventUnityClientRewardQuestCommand', 'MiniClientRewardInfoCommand']
    assert first(msgs, 'MiniClientRewardInfoCommand')['isClaimable'] and first(msgs, 'MonthlyDeluxeInfoCommand')['dayInfoCommand']['today'] == -1
    msgs = o.mini_claim()
    enc(msgs)
    assert first(msgs, 'MiniClientRewardDayInfoCommand') == {'isClaimable': False, 'daysClaimed': 1}
    assert pr.resource('resource_collectable_golden-candy-corn') == 30
    assert first(o.mini_claim(), 'MiniClientRewardDayInfoCommand')['daysClaimed'] == 1         # received today
    # H155: its data does not open the window, the layout opens the window at login: with --reklamsiz the data goes, the window is closed; the icon during the event
    import player_profile as PRF
    item = lambda ui: next(i for b in ui['featureBars'] for i in b['featureBarItems'] if i.get('itemId') == 'miniclient_reward')
    lay = pr.generate('@arayuz')
    assert item(lay[1])['maximized'] is True and item(lay[1])['visible'] is True
    game.NO_POPUPS = True
    try:
        out = game.no_popups([lay, o.mini_info()])
    finally:
        game.NO_POPUPS = False
    assert [n for n, f in out] == ['UILayoutCommand', 'MiniClientRewardInfoCommand'] and item(out[0][1])['maximized'] is False
    assert item(game.no_popups([pr.generate('@arayuz')])[0][1])['maximized'] is True
    CAL.configure(['x', '--event=none'])
    assert not PRF.event_window_visible('miniclient_reward') and item(pr.generate('@arayuz')[1])['visible'] is False
    assert o.mini_info() is None
    CAL.configure(['x', '--event=none,halloween'])
    # Monthly Deluxe: package (10,000 U + 28 days)
    u0 = pr.d['pilot']['uridium']
    enc(m.buy('package_event-deal-month-deluxe', 1, 'extras', 'extras'))
    assert pr.d['monthly_deluxe']['start'] == DRW.today().isoformat() and pr.d['pilot']['uridium'] > u0 - 10 ** 6
    msgs = o.deluxe_claim()
    enc(msgs)
    assert first(msgs, 'MonthlyDeluxeDayInfoCommand') == {'today': 0, 'daysClaimed': [0], 'isClaimable': False}
    assert first(o.deluxe_claim(), 'MonthlyDeluxeDayInfoCommand')['daysClaimed'] == [0]
    # Unity client reward: login, level, "loading"
    o.event('login')
    o.event('level', value=10)
    o.event('recharge')
    enc(got)
    st = pr.d['unity_reward']
    assert sorted(st['done']) == [501000, 501001, 501002]
    assert first(got, 'EventQuestCompletedCommand') == {'eventType': 'UnityClientReward', 'repeatableType': 'DAILY'}
    u0 = pr.d['pilot']['uridium']
    msgs = o.unity_claim({'questId': 501000})
    enc(msgs)
    assert pr.d['pilot']['uridium'] == u0 + 5000 and 501000 in st['claimed']
    assert o.unity_claim({'questId': 501000}) == [o.unity_cmd()] and pr.d['pilot']['uridium'] == u0 + 5000
    assert o.unity_claim({'questId': 501005}) and 501005 not in st['claimed']                  # the next day's quest
    st['start'] = (DRW.today() - datetime.timedelta(days=1)).isoformat()
    cmd = o.unity_cmd()[1]
    assert [q['module']['id'] for q in cmd['nowQuests']['quests']] == [501005, 501004, 501003] and len(cmd['beforeQuests']) == 1


# ------------------------------------------------------------------ map events
def world(pr, name):
    mid = next(m for m in range(1, 120) if H.name(m) == name)
    w = world_module.World(pr, send, lambda s: None, mid, None)
    w.hero = world_module.Mover(10000, 6000)
    return w


def map_events():
    pr = new_profile('map')
    CAL.configure(['x', '--event=none,halloween'])
    w = world(pr, '1-5')
    i = len(SENT)
    w.event.tick(time.time())
    cur = [n for n in w.npcs.values() if n.tip.startswith('event_')]
    assert len(cur) == 12 and {n.tip for n in cur} == {'event_curcubitor_x5'}
    info = [f for n, f in SENT[i:] if n == 'NpcEventInfoCommand'][-1]
    assert info['textKey'] == 'curcubitor' and info['npcID'] == 109 and info['bossInfoCommand']['leftToKill'] == 30
    kill = lambda n: w.hit_npc(n.id, 10 ** 10, 1)

    def flush():                                         # delayed jobs (reward, cargo box) at once
        while w.timers:
            w.timers.pop(0)[1]()

    kinds = lambda: sorted(b['tip'] for b in w.boxes.values() if b['tip'] not in ('MINI_PUMPKIN', 'GIANT_PUMPKIN', 'BONUS_BOX'))
    rnd = random.random
    random.random = lambda: 0.0                          # Trick every time: an uncollectable mine, no chest (not both)
    try:
        i = len(SENT)
        for _ in range(29):
            kill(w.spawn_npc_at('event_curcubitor_x5', 10300, 6000))
        flush()
        assert w.event.state('halloween')['counter'] == 29 and len(w.items.mines) == 29
        assert all(m['owner'] != w.hid for m in w.items.mines.values())             # alien mine: explodes with the player
        # the client's curcubitorMine model (typeId 20), goes away after 15 s (official server recording 2026-10-27)
        assert {f['typeId'] for n, f in SENT[i:] if n == 'AddMineCommand'} == {20}
        assert all(13 < m['end_time'] - time.time() <= 15 for m in w.items.mines.values())
        assert kinds() == [], kinds()                    # no chest on Trick; the Curcubitor never drops a cargo box
    finally:
        random.random = rnd
    random.random = lambda: 0.99                         # Treat every time: a chest, no mine under it
    try:
        kill(w.spawn_npc_at('event_curcubitor_x5', 10300, 6000))                     # the 30th: the bosses come
        for _ in range(4):
            kill(w.spawn_npc_at('event_curcubitor_x5', 10300, 6000))
        flush()
    finally:
        random.random = rnd
    assert len(w.items.mines) == 29 and kinds() == ['CURCUBITOR_BOX'] * 5, kinds()
    st = w.event.state('halloween')
    assert st['counter'] == 0 and len(st['boss']) == 5 and '0|A|STM|curcubitor_boss_spawn' in texts(SENT[i:])
    assert all(w.npcs[b].tip == 'event_boss_curcubitor_x5' for b in st['boss'])
    assert [f for n, f in SENT if n == 'NpcEventInfoCommand'][-1]['bossInfoCommand']['bossCount'] == 5
    treats = [h for h, b in w.boxes.items() if b['tip'] == 'CURCUBITOR_BOX']          # Treat: Candy Corn box (stage 7b)
    w.items.mines.clear()
    for h in treats:
        assert w.take_box(h)
    assert pr.resource('resource_collectable_candy-corn') >= 5 * 20
    c0 = pr.resource('resource_collectable_candy-corn')
    kill(w.npcs[st['boss'][0]])
    flush()
    assert len(st['boss']) == 4 and kinds() == ['CURCUBITOR_BOSS_BOX'], kinds()   # the boss also drops only its chest
    w.take_box(next(h for h, b in w.boxes.items() if b['tip'] == 'CURCUBITOR_BOSS_BOX'))
    assert pr.resource('resource_collectable_candy-corn') >= c0 + 400
    # CandyCargo (Halloween): an ordinary alien's cargo box is CANDY_CARGO (recording: from a Streuner; the content is ore, counts as a cargo quest)
    reg = w.spawn_npc_at('84', 10300, 6000)                                    # ordinary alien (with cargo)
    kill(reg)
    flush()
    candy = [h for h, b in w.boxes.items() if b['tip'] == 'CANDY_CARGO']
    assert len(candy) == 1 and w.boxes[candy[0]]['contents'], kinds()
    ores0 = {t: pr.ore_count(t) for t in range(7)}
    assert w.take_box(candy[0]) and any(pr.ore_count(t) > ores0[t] for t in range(7))
    st['end_time'] = time.time() - 1
    w.event.next_tick = 0
    i = len(SENT)
    w.event.tick(time.time())
    assert '0|A|STM|msg_curcubitor_ran_away' in texts(SENT[i:]) and not st['boss']
    assert not any(n.tip.startswith('event_boss') for n in w.npcs.values())
    # the event ends: the remaining aliens go, those that die do not respawn
    CAL.configure(['x', '--event=none'])
    w.event.next_tick = 0
    w.event.tick(time.time())
    assert not any(n.tip.startswith('event_') and n.alive for n in w.npcs.values())
    w.pending = [[0, 'npc', 'event_curcubitor_x5']]
    w.respawn_tick(time.time())
    assert not any(n.tip.startswith('event_') for n in w.npcs.values())
    reg = w.spawn_npc_at('84', 10300, 6000)                                    # ordinary alien (with cargo)
    kill(reg)
    flush()
    assert any(b['tip'] == 'FROM_SHIP' for b in w.boxes.values()) and not any(b['tip'] == 'CANDY_CARGO' for b in w.boxes.values())
    # Agatus: Spinel quota, the Agatus summons Spinel under attack
    CAL.configure(['x', '--event=none,agatus'])
    w = world(pr, '1-4')
    w.event.tick(time.time())
    assert {n.tip for n in w.npcs.values() if n.tip.startswith('event_')} == {'event_spinel_x4'}
    for _ in range(30):
        kill(w.spawn_npc_at('event_spinel_x4', 10300, 6000))
    net = w.npcs[w.event.state('agatus')['boss'][0]]
    assert net.tip == 'event_agatus_x4' and 0 <= pr.resource('resource_collectable_agate-splinter') <= 30 * 4     # Spinel X-4: 2-4 with a 20% chance (ETK2)
    assert [f for n, f in SENT if n == 'AgatusEventInfoCommand'][-1]['bossInfoCommand']['bossCount'] == 1
    net.engaged = True
    w.event.calls[net.id] = 0
    w.event.next_tick = 0
    w.event.tick(time.time())
    assert len([c for c in net.children if w.npcs[c].tip == 'event_spinel_x4']) == 3
    # indicator countdown (official record 2026-10-27): toEnd = end of the spawn window open now, toNext = start of the next one
    import event_maps as EM
    CAL.configure(['x', '--event=none'])
    s = CAL.EVENTS['agatus']['map']                                  # spawn hours 08-24
    day = CAL.upcoming('agatus', ts(2026, 1, 1))[0][0] + datetime.timedelta(days=1)
    at = lambda h: (day + datetime.timedelta(hours=h)).timestamp()
    assert EM.spawn_times('agatus', s, at(9.5)) == (52200, 81000), EM.spawn_times('agatus', s, at(9.5))
    assert EM.spawn_times('agatus', s, at(7)) == (0, 3600), EM.spawn_times('agatus', s, at(7))
    CAL.configure(['x', '--event=none,agatus'])
    assert EM.spawn_times('agatus', s, at(7))[1] == 0                  # forced open: no windows, the event's end only
    # Ice Meteoroid (winter): does not fire; fandom: "Releases Icys that defend the Ice Meteoroid when it is attacked", "can be compared to
    # the Cubikon and its Protegits", Base Speed 200 (Icy 475). Left alone it releases nothing; hit, a Cubikon-like swarm (20, at most 30)
    # that stays around it
    CAL.configure(['x', '--event=none,winter'])
    w = world(pr, '2-6')
    w.event.tick(time.time())
    met = next(n for n in w.npcs.values() if n.tip == 'event_ice_meteoroid')
    assert met.d['damage'] == 0 and met.d['speed'] == 200 and w.CFG_TYPES['event_icy']['speed'] == 475
    # Kappa and both Breach difficulties use the same ships as the winter event.
    for filename, keys in [('gates', ['kappa']), ('event_gates', ['breach_easy', 'breach'])]:
        with open(os.path.join(SERVER, 'data', filename + '.json'), encoding='utf8') as f:
            gates = json.load(f)['gates']
        for key in keys:
            speeds = {'Icy': 475} if key == 'kappa' else {'Icy': 475, 'Ice Meteoroid': 200, 'Super Ice Meteoroid': 200}
            copies = [(a['name'], a['speed']) for wave in gates[key]['waves'] for a in wave['alien_spawns'] if a['name'] in speeds]
            assert set(copies) == set(speeds.items()), (key, copies)
    w.event.calls[met.id] = 0
    w.event.next_tick = 0
    w.event.tick(time.time() + 120)
    assert not met.children, 'not attacked: no Icy (it used to release 2 every 30 s)'
    w.timers.clear()
    w.hit_npc(met.id, 1000, 1)
    assert not met.children and len(w.timers) == 1                     # the swarm comes 5.4 s after the first hit
    met.next_summon = 0
    while w.timers:
        w.timers.pop(0)[1]()
    icys = [w.npcs[c] for c in met.children]
    assert len(icys) == 20 and all(c.tip == 'event_icy' and c.engaged and w.ward_of(c) is met for c in icys)
    met.next_summon = 0
    w.hit_npc(met.id, 1000, 1)
    while w.timers:
        w.timers.pop(0)[1]()
    assert len(met.children) == 30                                      # at most 30
    sup = w.spawn_npc_at('event_super_ice_meteoroid', 3000, 3000)
    assert sup.behavior['summon_on_hit']['type'] == 'event_icy' and sup.d['speed'] == 200   # fandom: "do not launch Super Icys"
    # event recipes: while the event runs or when the money is in hand
    CAL.configure(['x', '--event=none'])
    p2 = new_profile('recipe')
    a = ASM.Assembly(p2, lambda s: None)
    base = set(a.visible())
    CAL.configure(['x', '--event=none,agatus'])
    ag_recipes = set(a.visible()) - base
    assert ag_recipes and all('resource_collectable_agate-splinter' in ASM.T[k]['parts'] for k in ag_recipes)
    CAL.configure(['x', '--event=none'])
    p2.add_resource('resource_collectable_agate-splinter', 1)
    assert ag_recipes <= set(a.visible())


# ------------------------------------------------------------------ session
def session():
    CAL.configure(['x', '--event=none,halloween'])
    pr = new_profile('session')
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    try:
        s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
        i = len(sock.msgs)
        s.on_packet('LoginRequest', 7, {}, None)
        names = sock.names(i)
        for n in ('SeasonPassStatusCommand', 'SeasonPassMissionInfoCommand', 'SeasonPointsInfoCommand', 'SeasonPassRewardInfoCommand',
                  'BattlePassInfoCommand', 'BattlePassKeyExchangeInfoCommand', 'MonthlyDeluxeInfoCommand', 'MiniClientRewardInfoCommand',
                  'EventUnityClientRewardQuestCommand', 'EventUpdateCommand'):
            assert names.count(n) == 1, (n, names.count(n))
        assert 'NpcEventInfoCommand' not in names                                   # the map event instead of the one in the recording
        assert 'EVENT_HALLOWEEN' in ACV.ACTIVE_EVENTS
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert 501000 in pr.d['unity_reward']['done']                                # the "enter the game" quest at login
        req = lambda name, **f: s.on_packet(name, 0, f, None)
        i = len(sock.msgs)
        req('SeasonPassRewardClaimRequest', level=0, goldPass=False, extGoldPass=False)
        assert sock.first(i, 'SeasonPassRewardClaimCommand')['claimed']
        i = len(sock.msgs)
        req('MiniClientRewardClaimRequest')
        assert sock.first(i, 'MiniClientRewardDayInfoCommand')['daysClaimed'] == 1
        i = len(sock.msgs)
        req('ClaimUnityClientRewardRequest', questId=501000)
        assert sock.first(i, 'EventUnityClientRewardQuestCommand')
        i = len(sock.msgs)
        req('BattlePassCollectRequest')
        assert sock.first(i, 'BattlePassInfoCommand')
        i = len(sock.msgs)
        req('SeasonPassRefreshRequest', questId=pr.d['season']['daily'][0], costType=0)
        assert sock.first(i, 'SeasonPassMissionInfoCommand')
    finally:
        if s.world:
            s.world.stop()
    return len(sock.msgs)


def main():
    calendar()
    timed_quests()
    season()
    battle_pass()
    daily_rewards()
    map_events()
    n = session()
    CAL.configure(['x'])
    print('OK: calendar (yearly/weekly, selection, EventUpdateCommand, achievement groups, weekly rules), timed and restricted quests, '
          'Season Pass (windows, quest selection, progress, points, Gold Pass, level, rewards, refresh, day and season change), '
          'Battle Pass (quest, collecting, purchase, key exchange), Mini Client, Monthly Deluxe, Unity reward, map events '
          '(aliens, quota, bosses, drops, Trick, fleeing, summoners, end), event recipes, session (%d + %d messages)' % (len(SENT), n))


if __name__ == '__main__':
    main()
