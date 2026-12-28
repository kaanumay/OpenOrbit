"""E6 quest test (no client, session level; roadmap E6, EKSIK_TARAMASI.md section 7: archived, belgeler/arsiv/OZET.md):
- data: daily (27), weekly (11), event (5), challenge (42) and sourceless quests; condition types in the forms proven in the record;
- daily/weekly selection (the record's days 306007/311007/314007 and 606002/606006/606009; next day and week), renewed when the period ends;
- list: tabs, the event quest's separate slot (maxEventQuests), no "Steal ... resources" of the player's own company;
- a single measurement point: damage in main quests (DAMAGE_NPCS), distance (TRAVEL), gate (FINISH_GALAXY_GATES), level (LEVEL), staying
  (ENDURANCE, Blacklight position), the gate coming from the session's achievement event (ach_event);
- challenge: can be taken again, points are time, personal best in the quest info; restrictions: damage limit (AVOID_DAMAGE), forbidden alien.
The real profile is not used.

Usage: python -I test_quest_gaps.py
"""
import datetime, json, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix='do_quest_e6_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_weekend_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import quest as G             # noqa: E402
import quest_tracker as GT      # noqa: E402
import map_links as H            # noqa: E402
from player_profile import Profile     # noqa: E402
from test_quest import FakeSock      # noqa: E402

PROVEN = {2, 3, 6, 8, 9, 10, 12, 13, 28, 29, 30, 34, 51, 53, 55, 62, 67, 77, 80, 85}
# darkorbitwiki quests: condition types not seen in the record, read from the client's ParseMatches (header of tools/quest_extras.py)
FROM_CLIENT = {7, 11, 19, 21, 22, 23, 24, 27, 35, 40, 52, 63, 72, 75, 89}


def ts(day):
    return time.mktime(datetime.date.fromisoformat(day).timetuple()) + 12 * 3600


def names(msgs):
    return [m[0] for m in msgs]


def data():
    extra = json.load(open(os.path.join(SERVER, 'data', 'quest_extras.json'), encoding='utf8'))['quests']
    by = {}
    for q, v in extra.items():
        by[v['kinds'][0]] = by.get(v['kinds'][0], 0) + 1
        types = {c['type'] for c in G.conditions(v['root'])} | {s['type'] for c in G.conditions(v['root']) for s in c['subConditions']}
        assert types <= PROVEN | FROM_CLIENT, (q, types - PROVEN - FROM_CLIENT)
        assert not types & FROM_CLIENT or v['source'] == 'darkorbitwiki' or v['source'].startswith('official Turkish forum'), q
        for c in G.conditions(v['root']):
            if c['type'] == G.KILL_NPC:
                assert len(c['matches']) == 1, q                        # the client reads the first item (an empty list crashes)
            for s in c['subConditions']:
                assert s['type'] != G.ON_MAP or all(G.maps_for(x[1:], 2) for x in s['matches']), (q, s['matches'])
    assert by == {3: 52, 6: 11, 5: 154, 4: 63, 2: 213}, by    # +1 Birthday Gate daily (version_120); +18 Prometheus storyline (version_119); +117077 Kill On Sight (forum 149871); +83 old event quests of the forum                       # GOREV2: +25 level-pool daily, +44 event, +107 epic/elite; DEVIR: +3 Permafrost
    assert {G.QUESTS[q]['rewards'][0][0] for q in G.POOLS[('daily', 0)]} == {'resource_collectable_tetrathrin'}
    assert [G.QUESTS[q]['rewards'][0][1] for q in (306000, 311000, 314000, 606000, 606003, 606004, 606007)] == [8, 16, 40, 40, 80, 80, 160]
    assert G.QUESTS[606006]['name'] == 'Clean out the Kuiper Gate' and G.QUESTS[606006]['root']['modifier'][0]['condition']['matches'] == \
        ['1', 'STREUNER', '300']
    assert G.QUESTS[306007]['level'] == 6 and G.QUESTS[306007]['portrait'] == 'questgiver_hull' and G.QUESTS[314000]['level'] == 14
    # Blacklight and 1-X positions
    assert G.maps_for('own X-BL', 2) == [307] and sorted(G.maps_for('enemy X-BL', 2)) == [306, 308]
    assert sorted(H.name(m) for m in G.maps_for('1-X', 2)) == ['1-%d' % n for n in range(1, 9)]
    # selection: the record's day, the next day, the next week (Monday)
    leveled = {q for pool in G.LEVEL_POOLS.values() for q in pool}             # the level-pool dailies (GOREV2) are tested separately
    plain = lambda day: G.offered(ts(day)) - leveled
    assert plain('2026-10-15') == {306007, 311007, 314007, 606002, 606006, 606009}
    assert plain('2026-10-16') == {306008, 311008, 314008, 606002, 606006, 606009}
    assert plain('2026-10-17') == {306000, 311000, 314000, 606002, 606006, 606009}
    assert G.offered(ts('2026-10-19')) & set(G.POOLS[('weekly', 0)] + G.POOLS[('weekly', 1)] + G.POOLS[('weekly', 2)]) == \
        {606000, 606003, 606010}
    assert G.period_key(306007, ts('2026-10-15')) == '2026-10-15' and G.period_key(606002, ts('2026-10-15')) == '2026-W42'


def achievements(s, pr):
    """Achievement conditions: Uses3D (display setting), EggTriggerCount (the client's request), PublicWorldBoss (in the World Boss event, this
    year's), champion (personal record), ability tags (Neutralizing Marker, JAMX Creed)."""
    import achievement as B
    b = s.achievement
    lv = b.level
    st = B.state(pr)
    b.sync()                                                                    # as at login: the template's displayUse2d is false (3D)
    assert lv('achievement_misc_3d') == 1
    st['level'].pop('achievement_misc_3d')
    st['score'].pop('achievement_misc_3d')
    s.on_packet('DisplaySettingsRequest', 0, {'displayUse2d': True}, None)
    assert lv('achievement_misc_3d') == 0
    s.on_packet('DisplaySettingsRequest', 0, {'displayUse2d': False}, None)
    assert lv('achievement_misc_3d') == 1
    s.on_packet('EggTriggerRequest', 0, {'eggTriggerType': 1}, None)
    assert lv('achievement_event_easter-eggs-going-round-the-map') == 1 and lv('achievement_event_easter-eggs-minimap-ping') == 0
    s.on_packet('EggTriggerRequest', 0, {'eggTriggerType': 3}, None)
    assert lv('achievement_event_easter-eggs-rainbow-laser') == 1
    year = time.localtime().tm_year
    heal, hurt = 'achievement_worldboss_recoverhp-%d06' % year, 'achievement_worldboss_takedamage-%d06' % year
    b.event('wb_heal', count=5000000)
    assert lv(heal) == 0                                                        # event off
    try:
        B.set_events(set(B.ACTIVE_EVENTS) | {'EVENT_PUBLIC_WORLD_BOSS'})
        b.event('wb_heal', count=4000000)
        b.event('wb_damage', count=4000000)
        assert lv(heal) == 0 and b.score(heal) == 4000000 and b.score(hurt) == 4000000
        b.event('wb_heal', count=1000000)
        assert lv(heal) == 1 and lv(hurt) == 0 and lv('achievement_worldboss_recoverhp-%d06' % (year - 1)) == 0
    finally:
        B.set_events(set(B.ACTIVE_EVENTS) - {'EVENT_PUBLIC_WORLD_BOSS'})
    assert 'EVENT_PUBLIC_WORLD_BOSS' in CAL.EVENTS['world_boss']['achievement']
    b.event('record_ebl')
    assert lv('achievement_event_eternalgate-champion') == 1 and lv('achievement_event_gauntletofplutus-champion') == 0
    b.event('record_plutus')
    assert lv('achievement_event_gauntletofplutus-champion') == 1
    b.event('ability', type='NEUTRALIZING_MARKER')
    b.event('ability', type='JAMX_CREED')
    assert b.score('achievement_ability_mark-target') == 1 and b.score('achievement_ability_ultimate-emp') == 1
    import ship_ability as SA
    assert SA.ABILITIES['ability_spearhead-plus_jamx-creed']['achievement'] == 'JAMX_CREED'


def rankings(s, pr):
    """Rankings' Events page (World Boss today/yesterday/event; 3 Title Frenzy stays) and Hall of Fame (Mimesis Mutiny, Payload
    Escort, World Boss)."""
    import ranks as R
    wb = s.extra.boss
    rank = lambda t: s.extra.handle('RankingsEventsInfoRequest', {'rankType': t})
    out = rank(0)
    assert names(out) == ['WorldBossRankingInfoCommand'] and out[0][1]['myRank'] is None and out[0][1]['rankingInfoList'] == []
    assert names(rank(3)) == ['TitleFrenzyRankingInfoCommand']
    old = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    wb.st['days'] = {old: {'damage': 1}, yesterday: {'damage': 700}}
    wb.add_damage(1000)
    wb.st['last'] -= 30                                                          # hit 30 s ago: battle time
    wb.tally(500)
    wb.tally(rank=11)
    wb.tally(rank=6)
    assert sorted(wb.st['days']) == sorted([yesterday, datetime.date.today().isoformat()])
    me = rank(0)[0][1]['myRank']
    assert (me['score'], me['rank'], me['timeTaken'], me['username']) == (1500, 6, 30, pr.d['pilot']['userName']), me
    me = rank(1)[0][1]['myRank']
    assert (me['score'], me['rank'], me['timeTaken']) == (700, 51, 0), me                # yesterday: no battle rank, the lowest virtual rank
    assert rank(2)[0][1]['rankingInfoList'][0]['score'] == 1500
    pr.d['mimesis'] = {'trips': [5, 9, 1] + [2] * 10}
    hof = lambda t: R.hof_events(pr, {'requested': t})[0][1]['dataList']
    assert hof(4)[0]['points'] == 9 + 5 + 2 * 8 and hof(5)[0]['points'] == 9 and hof(6)[0]['points'] == 1500 and hof(1) == []
    wb.st['event']['damage'] = 5 * 10 ** 9                                     # a 14-day event can exceed int32
    assert hof(6)[0]['points'] == 2 ** 31 - 1 and rank(2)[0][1]['myRank']['score'] == 2 ** 31 - 1
    pr.d['mimesis'], pr.d['world_boss'] = {}, {}


def season_end(s, pr, sock):
    """Season Pass: season months, captain reward when the roster is full (SeasonPassCaptainLimitCommand), end-of-season window
    (SeasonPassRewardUnclaimedInfoCommand, its button Claim All); event-end congratulation window (EventRewardConfirmationCommand)."""
    import nova as NV
    import season as SZN
    t = lambda *a: datetime.datetime(*a).timestamp()
    assert SZN.season_id(t(2026, 10, 22)) == '2026-08' and SZN.season_id(t(2026, 1, 31)) == '2025-11'
    assert datetime.date.fromtimestamp(SZN.season_end(t(2026, 12, 1))) == datetime.date(2027, 1, 25)      # Season XV FAQ: until 24.01.2027
    assert datetime.date.fromtimestamp(SZN.season_end(t(2026, 2, 1))) == datetime.date(2026, 5, 1)
    z = s.season
    z.ensure()
    st = z.st
    st.update(gold=True, ext=True, points=SZN.threshold(30))
    cap = NV.D['max_roster']
    roster = s.new_.nova.d['roster']
    keep = list(roster)
    roster[:] = [{'id': 0}] * cap
    try:
        assert names(z.claim({'level': 12, 'goldPass': True})) == ['SeasonPassCaptainLimitCommand'] and 12 not in st['claimed']['gold']
        out = z.claim_all()
        assert 'SeasonPassCaptainLimitCommand' in names(out) and 11 in st['claimed']['gold'] and 12 not in st['claimed']['gold']
        assert len(roster) == cap                                                # not converted to uridium, waiting
        st['start'] = time.time() - SZN.duration() - 1                            # the season is over
        z.ensure()
        assert z.st['pending'] == [['captain_captain-generic', 1], ['captain_captain-gen3-ups', 1], ['captain_captain-generic', 1],
                                    ['captain_captain-generic', 2]], z.st['pending']
        name, info = z.login_msgs()[-1]
        assert name == 'SeasonPassRewardUnclaimedInfoCommand'
        assert (info['captainPending'], info['captainOwned'], info['captainLimit'], info['captainWarning']) == (5, cap, cap, True), info
        out = z.claim_all({'spcId': 0})
        assert 'SeasonPassCaptainLimitCommand' in names(out) and len(z.st['pending']) == 4
        n0 = len(sock.msgs)
        s.send(out + z.unclaimed_msgs(), 'test')                               # encoder: empty command, long field
        assert 'SeasonPassRewardUnclaimedInfoCommand' in sock.names(n0) and 'SeasonPassCaptainLimitCommand' in sock.names(n0)
        roster[:] = []
        out = z.claim_all({'spcId': 0})
        assert z.st['pending'] == [] and len(roster) == 5 and 'SeasonPassCaptainLimitCommand' not in names(out)
        assert z.unclaimed_msgs() == []
    finally:
        roster[:] = keep
    z.st.update(period='2026-Q4', points=7)                                        # old format: the season of the quarter's first day
    z.st.pop('start')
    z.ensure(t(2026, 10, 22))
    assert z.st['period'] == '2026-08' and z.st['points'] == 7 and z.st['start'] == t(2026, 10, 22)      # progress stays, the season is from today
    pr.d['mimesis'] = {'period': 1, 'trips': [300, 200]}
    out = s.extra.mimesis.event_end()
    conf = [f for n, f in out if n == 'EventRewardConfirmationCommand']
    assert len(conf) == 1 and conf[0]['ranking'] == 1 and conf[0]['rewardType'] == 6 and conf[0]['reward'], conf
    n0 = len(sock.msgs)
    s.send(out, 'test')
    assert 'EventRewardConfirmationCommand' in sock.names(n0)


def main():
    data()
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(level=30, factionId=2)
    pr.d['quests']['active'] = {}
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    g = s.quest
    granted = []
    g.grant = lambda loot, n: granted.append((loot, n)) or []
    try:
        lst = g.list_cmd()[1]
        shown = {q['questId']: q for q in lst['list']}
        tabs = {t['type'] for q in lst['list'] for t in q['types']}
        assert {1, 2, 3, 4, 5, 6} <= tabs, tabs
        today = G.offered()
        assert {q for q in shown if 3 in [t['type'] for t in shown[q]['types']]} == {q for q in today if q < 600000}
        assert 49 in shown and 131 in shown and 130 not in shown                  # EIC: MMO and VRU sources
        assert shown[306007 if 306007 in shown else min(q for q in today if 306000 <= q < 307000)]['portraitId'] == 'questgiver_hull'
        assert lst['maxEventQuests'] == 1 and lst['maxQuests'] == 5

        # daily: today's easy quest; kill, reward (Tetrathrin), completed within the period
        daily = min(q for q in today if 306000 <= q < 311000)                    # the level-pool dailies (30xxxx) are separate in GOREV2
        npc = int(next(G.conditions(G.QUESTS[daily]['root']))['matches'][0])
        assert names(g.accept(daily))[:2] == ['QuestInitializationCommand', 'QuestListCommand']
        assert g.values(daily)[G.PERIOD] == G.period_key(daily)
        n = next(G.conditions(G.QUESTS[daily]['root']))['targetValue']
        for _ in range(n - 1):
            g.event('kill', npc=npc, map=5)
        out = g.event('kill', npc=npc, map=5)
        assert 'QuestCompletedCommand' in names(out) and granted[-2:] == [tuple(x) for x in G.QUESTS[daily]['rewards']]
        assert g.status(daily)[0] == G.COMPLETED and daily not in pr.d['quests']['done']
        pr.d['quests']['period'][str(daily)] = '2026-01-01'                     # another day: can be taken again
        assert g.status(daily)[0] == G.NOT_STARTED
        # a quest outside the period cannot be taken; if one past its period is running it fails
        other = next(q for q in G.POOLS[('daily', 0)] if q not in today)
        assert names(g.accept(other)) == ['QuestListCommand'] and str(other) not in pr.d['quests']['active']
        g.accept(daily)
        pr.d['quests']['active'][str(daily)][G.PERIOD] = '2026-01-01'
        sent = []
        g.send, g.next_tick = sent.extend, 0
        g.tick(time.time())
        # forum 129125: an accepted GG ore quest does not drop when the period ends (weekly 14 days)
        assert 'QuestFailedCommand' not in names(sent) and str(daily) in pr.d['quests']['active']
        g.cancel(daily)

        # weekly: finishing a gate (FINISH_GALAXY_GATES) from the session's achievement event
        weekly = next(q for q in today if q >= 600000 and G.QUESTS[q]['root']['modifier'][0]['condition']['targetValue'] == 1)
        gate = G.QUESTS[weekly]['root']['modifier'][0]['condition']['matches'][1]
        g.accept(weekly)
        i = len(sock.msgs)
        s.ach_event('gate', type='%s_GATE' % gate, dispatch=True)                # Dispatch's gate does not count for a quest
        s.ach_event('gate', type='ALPHA_GATE' if gate != 'ALPHA' else 'BETA_GATE')
        wid = G.QUESTS[weekly]['root']['modifier'][0]['condition']['id']
        assert wid not in [f['questConditionId'] for f in sock.all(i, 'QuestConditionUpdateCommand')]      # the Season Pass ones may be there
        assert g.status(weekly)[0] == G.RUNNING
        s.ach_event('gate', type='%s_GATE' % gate)
        assert sock.first(i, 'QuestCompletedCommand') == {'id': weekly, 'rating': 0} and granted[-1][0] == 'resource_collectable_kyhalon'
        assert g.status(weekly)[0] == G.COMPLETED

        # event quest: separate slot (1); a second one is not taken, the main slots are not affected
        assert g.list_cmd()[1]['maxEventQuests'] == 1
        g.accept(501024)
        lst = g.list_cmd()[1]
        assert lst['maxEventQuests'] == 0 and lst['maxQuests'] == 5
        assert names(g.accept(501025)) == ['QuestListCommand']
        out = g.event('distance', count=3000000)                                    # forum 176933: 3,000,000 distance
        assert 'QuestCompletedCommand' in names(out) and 501024 in pr.d['quests']['done']

        # main quest: damage (DAMAGE_NPCS), distance (TRAVEL), level (LEVEL), sequential
        pr.d['quests']['done'] += G.QUESTS[409001]['previous'] + G.QUESTS[415001]['previous']
        g.accept(415001)
        for m in ('5-1',):
            g.event('map', map=next(k for k, v in H.NAMES.items() if v == m))
        c = [c for c in G.conditions(G.QUESTS[415001]['root'])]
        assert g.values(415001)[str(c[0]['id'])] == 1
        pr.d['quests']['active']['415001'].update({str(x['id']): x['targetValue'] for x in c[:-1]})
        out = g.event('damage', count=20000, npc=62)
        assert out and g.values(415001)[str(c[-1]['id'])] == 20000
        out = g.event('damage', count=20000, npc=61)                               # another alien does not count
        assert g.values(415001)[str(c[-1]['id'])] == 20000
        out = g.event('damage', count=20000, npc=62)
        assert 'QuestCompletedCommand' in names(out) and ('ammunition_mine_ddm-01', 20) in granted
        g.accept(409001)
        c = list(G.conditions(G.QUESTS[409001]['root']))
        pr.d['quests']['active']['409001'].update({str(x['id']): x['targetValue'] for x in c[:-1]})
        g.event('distance', count=30000)
        out = g.event('distance', count=30000)
        assert c[-1]['type'] == 13 and 'QuestCompletedCommand' in names(out)
        pr.d['pilot']['level'] = 12
        assert '502003' not in pr.d['quests']['active'] and 'QuestCompletedCommand' not in names(g.accept(502003))   # campaign not chosen: invisible
        pr.d['campaign'] = int(time.time())                                     # chosen in a new save: the first 30 days
        assert 'QuestCompletedCommand' in names(g.accept(502003))                # Level 10: the current level is enough
        pr.d['pilot']['level'] = 6
        g.accept(502004)
        assert g.status(502004)[0] == G.RUNNING
        assert 'QuestCompletedCommand' in names(g.event('level', value=15))
        pr.d['pilot']['level'] = 30

        # "Travel to X-3" opened later in a sequential quest: if already on that map it advances at once (A Daring Rescue; without leaving and re-entering the map)
        pr.d['quests']['done'] += G.QUESTS[405001]['previous']
        x3 = int(g.resolve(['@own X-3'])[0])
        g.map_id = x3
        g.accept(405001)
        c = list(G.conditions(G.QUESTS[405001]['root']))
        assert c[0]['type'] == G.COLLECT_BONUS_BOX and c[1]['type'] == G.VISIT_MAP and not g.values(405001).get(str(c[1]['id']))
        for _ in range(9):
            g.event('bonus', map=x3)
        out = g.event('bonus', map=x3)
        assert g.values(405001)[str(c[1]['id'])] == 1 and (c[1]['id'], 1, False, True) in [
            (m[1]['questConditionId'], m[1]['state']['currentValue'], m[1]['state']['active'], m[1]['state']['completed'])
            for m in out if m[0] == 'QuestConditionUpdateCommand'], out
        g.cancel(405001)
        g.map_id = 5

        # Blacklight: staying on the enemy X-BL (ENDURANCE, position tick: 60000 ms per minute) - BL-1 and BL-3 for EIC
        pr.d['quests']['active']['124007'] = {}
        g.map_id = 307
        assert not g.event('pos', x=0, y=0, ms=60000)
        g.map_id = 306
        for _ in range(19):
            g.event('pos', x=0, y=0, ms=60000)
        assert 'QuestCompletedCommand' in names(g.event('pos', x=0, y=0, ms=60000))
        g.map_id = 5

        # challenge: time points, can be taken again, best time in the quest info
        g.accept(16)
        pr.d['quests']['active']['16'][G.START] -= 95
        g.event('kill', npc=3, map=5)
        out = g.event('kill', npc=3, map=5)
        done = next(m[1] for m in out if m[0] == 'QuestCompletedCommand')
        assert done['id'] == 16 and 95 <= done['rating'] <= 97 and g.status(16)[0] == G.NOT_STARTED
        g.accept(16)
        pr.d['quests']['active']['16'][G.START] -= 200
        for _ in range(12):
            out = g.event('kill', npc=1, map=5)
        assert next(m[1] for m in out if m[0] == 'QuestCompletedCommand')['rating'] >= 200
        info = g.info(16)[0][1]
        assert info['playersRating']['rank'] == 1 and info['playersRating']['rating'] == done['rating'] and info['ratings']
        assert g.info(23)[0][1]['playersRating']['rank'] == 0

        # restrictions: damage limit (Crush the Cubikons 100,000) and forbidden alien (Crossing guard)
        g.accept(39)
        cid = 3996
        out = g.event('damage_taken', count=60000)
        assert ('QuestConditionUpdateCommand', {'questConditionId': cid, 'state': G.mod('QuestConditionStateModule', currentValue=60000,
                                                                                         active=True, completed=False)}) in out
        assert g.definition(39)['rootCase']['modifier'][-1]['condition']['state']['currentValue'] == 60000
        out = g.event('damage_taken', count=50000)
        assert 'QuestFailedCommand' in names(out) and '39' not in pr.d['quests']['active']
        g.accept(179)
        assert not any(n == 'QuestFailedCommand' for n in names(g.event('kill', npc=1, map=5)))
        out = g.event('kill', npc=4, map=5)
        assert 'QuestFailedCommand' in names(out)
        g.accept(179)
        out = g.event('damage', count=60000, npc=5)
        assert 'QuestCompletedCommand' in names(out)
        assert GT.measure({'type': 42, 'matches': [], 'subConditions': []}, 'jump', {}) == 1
        assert GT.measure({'type': 56, 'matches': ['20001'], 'subConditions': []}, 'quest', {'id': 20001}) == 1
        achievements(s, pr)
        rankings(s, pr)
        season_end(s, pr, sock)
    finally:
        if s.world:
            s.world.stop()
    print('OK: data (daily 27, weekly 11, event 5, challenge 42, sourceless 79), selection and period, tabs and event '
          'slot, gate (from the session), damage, distance, level, staying (Blacklight), challenge points, damage limit, forbidden alien; '
          'achievements (3D, egg, World Boss, champion, ability); rankings (World Boss today/yesterday/event, Hall of Fame 4/5/6); Season Pass (season months, captain limit, '
          'end-of-season window); event-end congratulation window')


if __name__ == '__main__':
    main()
