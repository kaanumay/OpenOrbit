"""Wiki scan MISSION2 test (level 22 epics and elite missions, level-pool dailies, event-specific missions; no client):
- epic (GOREVLER-53-59) and elite (GOREVLER-61-160): the goals and rewards of 122000-122006, 100 elite missions (122007-122106; every tenth 1.2 billion
  EP / 20 million honor / 13000 Uridium, the others 800 million / 375000 / 3000), hidden until Silent Sabotage is done, reward items;
- level-pool dailies (GOREVLER-163-192, KUTULAR-37): one mission a day from the 3 / 10 / 15 / 17 pools (fixed by date),
  Deep Space Echoes' Echo keys, green key missions, portrait by company, 24 hours from acceptance (REAL_TIME_HASTE) and failure when the time
  runs out, a single mission at a time in the difficulty pool (EXCLUSIVE_POOL_QUEST_RUNNING);
- event missions (GOREVLER-209-257, ILERLEME-5, URETIM-12, ETKINLIKLER-21): when the event is closed not in the list and cannot be accepted, failed
  when the event ends, repeat per day / event, chain prerequisite, the "do not damage players" restriction, SPEND_ITEM (ammunition), the Plus Ultra
  title, Chaos Fragment rewards;
- data invariants: condition ids are mission*100+n, reward items are money or in the client catalogue.
No real profile is used.

Usage: python -I test_wiki_quests_2.py
"""
import datetime, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix='oo_wiki_quests_2_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import achievement as ACV         # noqa: E402
import quest as G             # noqa: E402
from player_profile import Profile     # noqa: E402
from test_quest import FakeSock      # noqa: E402

DATA = os.path.join(SERVER, 'data')
SUFFIXES = json.load(open(os.path.join(DATA, 'quest_extras.json'), encoding='utf8'))
CLIENT = json.load(open(os.path.join(DATA, 'client_items.json'), encoding='utf8'))['items']

MMO, EIC, VRU = 1, 2, 3
GRANTED = []
T = {}                               # session: pr (profile), g (missions)
OPEN, PERIODS = set(), {}            # stand in for the calendar in the event section: open events and their periods


def rate():
    """A session (no world). Level 30, EIC; mission rewards are written to GRANTED."""
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(level=30, factionId=EIC)
    pr.d['quests']['active'] = {}
    game.PROFILE = pr
    s = game.Session(FakeSock(), ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.quest.grant = lambda loot, n: GRANTED.append((loot, n)) or []
    return pr, s


def names(msgs):
    return [m[0] for m in msgs]


def r(q):
    return {l: n for l, n in G.QUESTS[q]['rewards']}


def cs(q):
    return list(G.conditions(G.QUESTS[q]['root']))


def cond(q, t, n=0):
    return [c for c in cs(q) if c['type'] == t][n]


def val(q, c):
    return T['g'].values(q).get(str(c['id']), 0)


def finished(msgs):
    return 'QuestCompletedCommand' in names(msgs)


def failed(msgs):
    return 'QuestFailedCommand' in names(msgs)


def in_list():
    return {q['questId'] for q in T['g'].list_cmd()[1]['list']}


def cleared():
    """Resets active and finished missions (at the start of each section)."""
    pr = T['pr']
    with pr.lock:
        pr.d['quests'].update(active={}, done=[], period={}, score={})
        pr.d['pilot'].update(level=30, factionId=EIC)
    GRANTED.clear()


def start(q, game_map=5):
    """Starts q as the only active mission (prerequisites are not counted as done: the caller sets them)."""
    g = T['g']
    T['pr'].d['quests']['active'] = {}
    g.map_id = game_map
    msgs = g.accept(q)
    assert g.status(q)[0] == G.RUNNING, (q, g.status(q))
    return msgs


def kill(q, n=None, game_map=5):
    """Drives the first KILL_NPC condition of q with a kill event n times (default: the target) -> all the messages."""
    c = cond(q, G.KILL_NPC)
    out = []
    for _ in range(n or c['targetValue']):
        out += T['g'].event('kill', npc=int(c['matches'][0]), map=game_map)
    return out


# ------------------------------------------------------------------ epic and elite missions
def epics():
    """GOREVLER-53-59: 122000-122006."""
    assert [G.QUESTS[q]['name'] for q in range(122000, 122007)] == [
        'Gleaning the Cube', 'Purge the Protegit', 'Interceptor Irritant', 'Annihilation Anthem', 'Silent Sabotage', 'Unlimited Uber',
        'Eradication']
    assert all(G.QUESTS[q]['level'] == 22 and G.QUESTS[q]['source'] == 'darkorbitwiki' for q in range(122000, 122007))
    assert [cond(q, G.KILL_NPC)['targetValue'] for q in range(122000, 122006)] == [3500, 35000, 65000, 10500, 17500, 250]
    assert (r(122000)['currency_experience'], r(122000)['currency_honour'], r(122000)['currency_uridium']) == (750000000, 30000000, 350000)
    assert r(122001)['currency_experience'] == r(122002)['currency_experience'] == 425000000 and r(122004)['currency_honour'] == 20000000
    assert r(122005)['ammunition_laser_ucb-100'] == 350000 and r(122005)['ammunition_laser_rsb-75'] == 75000
    pvp = cond(122006, G.KILL_PLAYERS)                                 # Eradication: killing players (single-player: cannot be completed, recorded)
    assert pvp['targetValue'] == 10000 and r(122006)['currency_honour'] == 25000000      # forum 149871: Honor


def elites():
    """GOREVLER-61-160: 100 elite missions, lock, rewards, progress."""
    g, pr = T['g'], T['pr']
    cleared()
    elite = range(122007, 122107)
    assert len(elite) == 100 and all(str(q) in SUFFIXES['quests'] for q in elite)
    special = {q for q in elite if (q - 122006) % 10 == 0}
    assert len(special) == 10 and 122016 in special and 122106 in special
    for q in elite:
        v = G.QUESTS[q]
        assert v['level'] == 22 and v['hidden'] and v['previous'] == [122004] and v['name'], q
        want = (1200000000, 20000000, 13000) if q in special else (800000000, 375000, 3000)
        assert (r(q)['currency_experience'], r(q)['currency_honour'], r(q)['currency_uridium']) == want, q
    assert len({G.QUESTS[q]['name'] for q in elite}) == 100
    assert G.QUESTS[122007]['name'] == 'Trust is Expected' and G.QUESTS[122106]['name'] == 'Compromising Invasion'
    assert 'ship_cyborg_design_cyborg-scourge' in r(122106) and 'ship_hammerclaw_design_hammerclaw-bane' in r(122106)
    # until Silent Sabotage is done the elite missions are not in the list and cannot be accepted; the epic itself is visible
    ids = in_list()
    assert 122004 in ids and not ids & set(elite)
    assert names(g.accept(122007)) == ['QuestListCommand'] and not g.st['active']
    start(122004)
    assert finished(g.complete(122004))
    assert 122004 in pr.d['quests']['done']
    assert (('currency_experience', 350000000) in GRANTED) and ('currency_honour', 20000000) in GRANTED
    ids = in_list()
    assert set(elite) <= ids
    assert g.status(122007)[0] == G.NOT_STARTED
    msgs = start(122007)
    assert names(msgs)[0] == 'QuestInitializationCommand'
    assert len(kill(122007, 300)) > 0 and val(122007, cond(122007, G.KILL_NPC, 0)) == 300      # 300 x alien number 10
    assert val(122007, cond(122007, G.KILL_NPC, 1)) == 0 and str(122007) in g.st['active']       # the mission continues until the other conditions are done
    g.cancel(122007)
    # 100th mission: finishing the Compromising Invasion gate (event_gate.py:354 sends '%s_GATE' % 'invasion' = INVASION_GATE; the old
    # 'ISTILA_GATE' is no longer emitted anywhere); no other gate counts
    start(122106)
    assert not finished(g.event('gate', type='ALPHA_GATE'))
    GRANTED.clear()
    assert finished(g.event('gate', type='INVASION_GATE')) and ('currency_experience', 1200000000) in GRANTED
    assert ('ship_cyborg_design_cyborg-scourge', 1) in GRANTED and ('ship_hammerclaw_design_hammerclaw-bane', 1) in GRANTED


# ------------------------------------------------------------------ level-pool dailies
def ts(day):
    return time.mktime(datetime.date.fromisoformat(day).timetuple()) + 12 * 3600


def level_pools():
    """GOREVLER-163-192: one mission from each pool, fixed choice; rewards; portrait."""
    g = T['g']
    cleared()
    assert {lv: len(p) for lv, p in G.LEVEL_POOLS.items()} == {3: 12, 10: 6, 15: 2, 17: 5}
    days = [ts('2026-11-%02d' % d) for d in range(1, 31)]
    for t in days:
        o = G.offered(t)
        assert o == G.offered(t)
        for lv, pool in G.LEVEL_POOLS.items():
            assert len(o & set(pool)) == 1, (lv, t)
    for lv, pool in G.LEVEL_POOLS.items():
        pick = {q for t in days for q in G.offered(t) & set(pool)}
        assert len(pick) >= min(len(pool), 2) and pick <= set(pool), lv           # changes between days
    # only today's choice is in the list; those chosen on other days are neither in the list nor acceptable
    today = G.offered()
    q3 = next(iter(today & set(G.LEVEL_POOLS[3])))
    ids = in_list()
    assert q3 in ids and len(ids & set(G.LEVEL_POOLS[3])) == 1
    other = next(q for q in G.LEVEL_POOLS[3] if q != q3)
    assert names(g.accept(other)) == ['QuestListCommand'] and str(other) not in g.st['active']
    # period at acceptance; daily (type 3), 24-hour duration, level rewards
    for lv, ep, honor in ((3, 10000, 1000), (10, 20000, 2000), (17, 30000, 4000)):
        for q in G.LEVEL_POOLS[lv]:
            v = G.QUESTS[q]
            assert v['kinds'] == [3] and v['duration_sec'] == 86400 and v['pool'] == {'type': 'daily', 'level': lv}, q
            assert (r(q)['currency_experience'], r(q)['currency_honour']) == (ep, honor), q
    # KUTULAR-37: green key missions
    key = {q: r(q).get('resource_booty-key', 0) for q in (300015, 300017, 300020, 310023, 310026, 317032, 418001)}
    assert key == {300015: 1, 300017: 1, 300020: 1, 310023: 2, 310026: 2, 317032: 3, 418001: 5}, key
    # Deep Space Echoes / Dive into the echo: Echo keys (KUTULAR-37), level 15
    assert r(318002)['resource_echo-key-green'] == 2 and r(318001)['resource_echo-key-blue'] == 1
    assert G.QUESTS[318001]['pool']['level'] == G.QUESTS[318002]['pool']['level'] == 15
    assert cond(318002, G.KILL_NPC, 0)['targetValue'] == 3
    # portrait: level 3 dailies are the player's company leader, the 10 one is fixed
    for f, p in {MMO: 'questgiver_mmo', EIC: 'questgiver_eic', VRU: 'questgiver_vru'}.items():
        T['pr'].d['pilot']['factionId'] = f
        assert g.portrait(G.QUESTS[300010]) == p and g.slim(300010)['portraitId'] == p and g.definition(300010)['portraitId'] == p
        assert g.portrait(G.QUESTS[310023]) == 'questgiver_amita'
    T['pr'].d['pilot']['factionId'] = EIC


def twenty_four_hours():
    """REAL_TIME_HASTE: remaining time and failure 24 hours after acceptance (not at the day change)."""
    g, pr = T['g'], T['pr']
    cleared()
    q3 = next(iter(G.offered() & set(G.LEVEL_POOLS[3])))
    start(q3)
    c = cond(q3, G.REAL_TIME_HASTE)
    assert c['targetValue'] == 86400000 and not c['mandatory'] and G.QUESTS[q3]['duration_sec'] == 86400
    remaining = lambda: next(x for x in G.conditions(g.definition(q3)['rootCase']) if x['type'] == G.REAL_TIME_HASTE)['state']['currentValue']
    assert 86400000 - remaining() < 5000
    g.st['active'][str(q3)][G.START] -= 3600
    assert abs(remaining() - 82800000) < 5000
    sent = []
    g.send = sent.extend
    now = time.time()
    g.st['active'][str(q3)][G.START] = now - 86000
    g.next_tick = 0
    g.tick(now)
    assert str(q3) in g.st['active'] and not failed(sent)                  # 24 hours had not passed (it continues even if the day changes)
    g.st['active'][str(q3)][G.START] = now - 86401
    g.next_tick = 0
    g.tick(now)
    assert failed(sent) and str(q3) not in g.st['active']
    g.send = None


def single_quest_pool():
    """GOREVLER-168/191: only one at a time in the Tetrathrin dailies (requirementType 6); the other pools are not affected."""
    g = T['g']
    cleared()
    today = G.offered()
    daily = sorted(q for q in today if 'difficulty' in (G.QUESTS[q].get('pool') or {}) and G.QUESTS[q]['pool']['type'] == 'daily')
    weekly = sorted(q for q in today if 'difficulty' in (G.QUESTS[q].get('pool') or {}) and G.QUESTS[q]['pool']['type'] == 'weekly')
    assert len(daily) == 3 and weekly
    a, b = daily[:2]
    start(a)
    state, missing = g.status(b)
    assert state == G.NOT_ACCEPTABLE and [m['requirementType'] for m in missing] == [G.REQ_EXCLUSIVE_POOL], missing
    assert names(g.accept(b)) == ['QuestListCommand'] and str(b) not in g.st['active']
    assert g.status(weekly[0])[0] == G.NOT_STARTED                                 # the Kyhalon pool is separate
    q3 = next(iter(today & set(G.LEVEL_POOLS[3])))
    assert g.status(q3)[0] == G.NOT_STARTED                                          # the level pool is separate too
    g.cancel(a)
    assert g.status(b)[0] == G.NOT_STARTED
    # GOREVLER-191: only one at a time in the Kyhalon (weekly) pool too
    w1, w2 = weekly[0], next(q for q in G.POOLS[('weekly', 0)] + G.POOLS[('weekly', 1)] + G.POOLS[('weekly', 2)] if q != weekly[0]
                               and q in today)
    start(w1)
    assert g.status(w2)[0] == G.NOT_ACCEPTABLE and [m['requirementType'] for m in g.status(w2)[1]] == [G.REQ_EXCLUSIVE_POOL]
    assert g.status(a)[0] == G.NOT_STARTED                                           # the daily pool does not get caught by the weekly
    g.cancel(w1)


# ------------------------------------------------------------------ event missions
def pin_calendar():
    """Event openness is set by OPEN, their periods by PERIODS (independent of the date)."""
    CAL.is_active = lambda key, now=None: key in OPEN
    CAL.period = lambda key, now=None: PERIODS.get(key)


def event_gate():
    """A closed event's mission is not in the list and cannot be accepted; those running fail when it closes; astral_ascension is closed if not in the calendar."""
    g = T['g']
    cleared()
    OPEN.clear()
    q = 506167                                                        # Quick and Dirty (Prometheus Day)
    assert q not in in_list() and names(g.accept(q)) == ['QuestListCommand'] and str(q) not in g.st['active']
    OPEN.add('prometheus')
    assert q in in_list()
    start(q)
    OPEN.clear()
    sent = []
    g.send = sent.extend
    g.next_tick = 0
    g.tick(time.time())
    assert failed(sent) and str(q) not in g.st['active']
    g.send = None
    # multi-event: Chaos Omen or Astral Ascension
    assert not G.event_open(G.QUESTS[506649])
    OPEN.add('chaos_omen')
    assert G.event_open(G.QUESTS[506649]) and G.event_open(G.QUESTS[731002]) and not G.event_open(G.QUESTS[506167])
    OPEN.clear()
    OPEN.add('astral_ascension')
    assert G.event_open(G.QUESTS[512653]) and G.event_open(G.QUESTS[506651])
    OPEN.clear()
    assert 'astral_ascension' in ORIG_EVENTS or not ORIG_ACTIVE('astral_ascension')    # if not in the calendar (MISSION2 handover) it does not count as open


def repeat():
    """repeat = daily: not re-acceptable when finished today, acceptable the next day; repeat = event: acceptable when the event period changes; chain
    prerequisite (done) and the Plus Ultra title."""
    g, pr = T['g'], T['pr']
    cleared()
    OPEN.clear()
    OPEN.add('prometheus')
    q = 506168                                                        # Bloody Retribution
    assert G.QUESTS[q]['repeat'] == 'daily'
    start(q)
    assert finished(kill(q))
    assert g.st['period'][str(q)] == datetime.date.today().isoformat() and q not in pr.d['quests']['done']
    assert g.status(q)[0] == G.COMPLETED and names(g.accept(q)) == ['QuestListCommand']
    g.st['period'][str(q)] = '2000-01-01'
    assert g.status(q)[0] == G.NOT_STARTED
    # event period: Plus Ultra (ILERLEME-5), Empyrian March
    GRANTED.clear()
    OPEN.clear()
    OPEN.add('empyrian')
    PERIODS['empyrian'] = (1000.0, 2000.0)
    q = 506705
    assert G.QUESTS[q]['repeat'] == 'event' and G.QUESTS[q]['title'] == 'title_empyrianMarch-craft-fwx-com'
    start(q)
    assert not g.event('assembly_collect', recipe='recipe_blueprint-other', count=20)
    assert not finished(g.event('assembly_collect', recipe='recipe_blueprint-fwx-com-empyrian', count=19))
    assert finished(g.event('assembly_collect', recipe='recipe_blueprint-fwx-com-multiple-valentine', count=1))
    assert ('currency_honour', 2000) in GRANTED
    assert 'title_empyrianMarch-craft-fwx-com' in ACV.state(pr)['titles']
    assert g.st['period'][str(q)] == '1000' and g.status(q)[0] == G.COMPLETED
    PERIODS['empyrian'] = (3000.0, 4000.0)                             # the next event period
    assert g.status(q)[0] == G.NOT_STARTED
    # chain: Winter Birthday (winter) the next mission waits for the previous to finish; the finish counts in the period
    OPEN.clear()
    OPEN.add('winter')
    PERIODS.pop('winter', None)
    cleared()
    assert 506588 in in_list() and g.status(506588)[0] == G.NOT_ACCEPTABLE
    assert [m['requirementType'] for m in g.status(506588)[1]] == [G.REQ_PRE_QUEST]
    assert g.status(506587)[0] == G.NOT_STARTED
    g.st['period']['506587'] = g.rkey(506587)                         # this forced run's key ("force:<since>", SW3 P-3)
    assert g.status(506588)[0] == G.NOT_STARTED


def limits_and_spending():
    """'Don't damage other players' (player_damage) and SPEND_ITEM (the 'ammo' event: Light Up The Skies)."""
    g = T['g']
    cleared()
    OPEN.clear()
    OPEN.add('prosperous')
    q = 506643                                                        # Stand Down
    assert G.QUESTS[q]['failed'] == [{'type': 'player_damage'}]
    start(q)
    assert not failed(g.event('damage_player', count=0))
    assert not failed(g.event('kill', npc=1, map=5)) and str(q) in g.st['active']
    assert failed(g.event('damage_player', count=40)) and str(q) not in g.st['active']
    q = 506644                                                        # Light Up The Skies: 3 fireworks, on one's own X-1 map
    own = int(G.maps_for('own X-1', EIC)[0])
    away = int(G.maps_for('enemy X-1', EIC)[0])
    c = cond(q, 89)                                                      # SPEND_ITEM
    assert c['targetValue'] == 3 and c['matches'] == ['ammunition_firework_fwx-l']
    start(q, game_map=away)
    g.event('ammo', loot='ammunition_firework_fwx-l', count=3, map=away)
    assert val(q, c) == 0                                              # does not count on another map
    g.map_id = own
    assert val(q, c) == 0 and not finished(g.event('ammo', loot='ammunition_laser_lcb-10', count=3, map=own))
    assert not finished(g.event('ammo', loot='ammunition_firework_fwx-l', count=2, map=own)) and val(q, c) == 2
    assert finished(g.event('ammo', loot='ammunition_firework_fwx-l', count=1, map=own))
    assert ('resource_booty-key-prosperous', 1) in GRANTED


def chaos_and_event_rewards():
    """URETIM-12: Chaos Fragment missions; KUTULAR-37 event keys; ETKINLIKLER-21 examples."""
    assert r(731002)['resource_collectable_chaos-fragment'] == 75                    # Light It Up
    assert r(731003)['resource_collectable_chaos-fragment'] == 100                   # Peace Maker
    assert r(731005)['resource_collectable_chaos-fragment'] == 225                   # Survive Death (It's Getting Dark)
    assert r(506170)['resource_booty-key-prometheus'] == 1 and r(506692)['resource_booty-key-empyrian'] == 1
    assert r(506644)['resource_booty-key-prosperous'] == 1
    assert [G.QUESTS[q]['level'] for q in (731002, 731004)] == [6, 12]                # daily 6, epic 12
    assert cond(731004, 80)['matches'][0] == '3' and cond(731005, 85)['targetValue'] == 2
    assert all(SUFFIXES['quests'][str(q)]['kinds'] == [5] for q in (506167, 506705, 512171, 731000, 731004))
    assert set(SUFFIXES['quests']['506587']['event']) == {'winter'}


# ------------------------------------------------------------------ data invariants
def data():
    """The new missions' condition ids are mission*100+n, their rewards are money or in the client catalogue; event keys in the calendar."""
    new_ = [q for q, v in SUFFIXES['quests'].items()
            if 122000 <= int(q) <= 122106 or v.get('pool', {}).get('level') or v.get('event')]
    assert len(new_) >= 107 + 25 + 44, len(new_)                                   # epic + elite, level pools, new event missions
    uid = set()
    for q in new_:
        v = SUFFIXES['quests'][q]
        assert v['source'] in ('darkorbitwiki', 'client 1.1.119', 'client 1.1.120') or v['source'].startswith('official Turkish forum'), q   # + Prometheus storyline; the forum's old event missions
        for c in G.conditions(v['root']):
            assert c['id'] // 100 == int(q) and c['id'] not in uid, (q, c['id'])
            uid.add(c['id'])
        for loot, n in v['rewards']:
            assert n > 0 and (loot.startswith('currency_') or loot in CLIENT), (q, loot)
        for k in v.get('event', []):
            assert k in ORIG_EVENTS or k == 'astral_ascension', (q, k)             # astral_ascension: to be added to events.json (handover)
    assert not G.QUESTS[300010].get('event') and G.QUESTS[300010].get('pool')


ORIG_ACTIVE, ORIG_PERIOD = CAL.is_active, CAL.period
ORIG_EVENTS = set(CAL.EVENTS)


def main():
    epics()
    pr, s = rate()
    T.update(pr=pr, g=s.quest)
    elites()
    level_pools()
    twenty_four_hours()
    single_quest_pool()
    pin_calendar()
    try:
        event_gate()
        repeat()
        limits_and_spending()
    finally:
        CAL.is_active, CAL.period = ORIG_ACTIVE, ORIG_PERIOD
    chaos_and_event_rewards()
    data()
    print('OK: MISSION2 (epic 7 + elite 100, level pools 25, event missions %d, repeat, 24 hours, single mission pool, restrictions)'
          % sum(1 for v in SUFFIXES['quests'].values() if v.get('event')))


main()
