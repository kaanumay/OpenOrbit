"""Rank, counters and records test (roadmap stage 3; no client):
- data: alien and ship points, ship types (Liberator 5), 21 ranks and thresholds; the formula gives the recorded 5,200 points;
- counters (aliens killed, deaths, radiation, missions) and their effect on rank points; rank thresholds; the daily rank (once a day,
  ShipInitializationCommand.dailyRank), the outlaw icon;
- Hall of Fame: the Your Rank page (the parts of the formula, rank, the points needed for the next rank, the alien and ship point pages),
  the main page, EP/honor/points lists (total and weekly difference), clan (empty), paged lists, events (empty);
- logbook (alien kill order, 12 per page) and account history (plus/minus, credits/uridium, description keys);
- session: requests are answered from the profile (other players in the recording do not go), alien kill, death, bonus box, ore sale,
  shop purchase and sale, mission reward are entered in the records; rank on the pilot card; Alien Hunter only for lasers;
  Detonation/Explosives for mines.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_ranks.py
"""
import json, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_ranks_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import world                  # noqa: E402
import ranks as RT            # noqa: E402
import skill_tree as SKL          # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))

    def shutdown(self, how):
        pass

    def first(self, i, name):
        return next((f for n, f in self.msgs[i:] if n == name), None)


def enc(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
    return msgs


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=18500, y=2000)

    # ---------------------------------------------- data and formula
    R = RT.R
    assert len(R['npc_points']) == 299 and R['npc_points']['3']['points'] == 4 and R['npc_points']['1']['points'] == 0
    assert R['ship_points']['ship_goliath']['points'] == 20 and R['ship_points']['ship_phoenix']['points'] == 1
    assert R['ship_type']['ship_liberator'] == 5 and R['ship_type']['ship_goliath'] == 10 and R['ship_type']['ship_g-champion'] == 10
    assert R['ship_type']['ship_citadel'] == 11 and R['ship_type']['ship_yamato-ronin'] == 2 and len(R['thresholds']) == 21
    assert [r['name'] for r in R['ranks']][:2] == ['Basic Space Pilot', 'Space Pilot'] and R['ranks'][-1]['name'] == 'Chief General'
    assert pr.ship()['lootId'] == 'ship_liberator' and pr.d['pilot']['level'] == 1
    pr.d.setdefault('quests', {})['done'] = [20000]
    pr.d.pop('counters', None)
    b = RT.breakdown(pr)
    assert b['rankPoints'] == 5200 and b['missionsCompleted'] == 1 and b['yourShipType'] == 5, b      # the recorded 5,200
    # counters
    for _ in range(3):
        RT.event(pr, 'kill', avatar='NPC', npc=3)                 # Devolarium 4 points
    RT.event(pr, 'kill', avatar='NPC', npc=1)                     # Streuner 0
    RT.event(pr, 'death', reason='NPC')
    RT.event(pr, 'death', reason='RADIATION')
    RT.event(pr, 'quest', id=1)
    b = RT.breakdown(pr)
    assert b['npcShotPoints'] == 12 and b['DestroyedByEnemies'] == 1 and b['DestroyedByRadiationZone'] == 1
    assert b['rankPoints'] == 5200 + 6 + 100 - 4 - 8, b['rankPoints']
    pr.d['pilot'].update(ep=1000000, honourPoints=500)
    assert RT.breakdown(pr)['rankPoints'] == 5294 + 10 + 5
    # thresholds and daily rank
    assert RT.rank_for(0) == 1 and RT.rank_for(2999) == 1 and RT.rank_for(3000) == 2 and RT.rank_for(10 ** 7) == 21
    t0 = time.time()
    assert RT.daily_rank(pr, t0) == 2 and pr.d['pilot']['dailyRank'] == 2
    pr.d['pilot']['level'] = 20
    assert RT.daily_rank(pr, t0) is None and pr.d['pilot']['dailyRank'] == 2          # same day: unchanged
    assert RT.daily_rank(pr, t0 + 86400) == 2 + 1 and pr.d['rank']['points'] == 7215    # next day: +1,900 for level, +6 days
    pr.d['pilot']['honourPoints'] = -600
    assert RT.daily_rank(pr, t0 + 86400, force=True) == 5000                           # outlaw icon
    pr.d['pilot'].update(honourPoints=500, level=1)
    RT.daily_rank(pr, t0, force=True)
    # monthly ranking achievement: in the first account of the new month, if the rank points rose last month
    fired = []
    pr.ach = lambda kind, **kw: fired.append(kind) or []
    st = pr.d['rank']
    st.update(ay='2026-09', day='2026-09-30', rank=21)          # the top rank: virtual 1st place (General of the Month, 100 Champion Token)
    st['history'].update({'2026-08-31': dict(points=100, ep=0, honor=0), '2026-09-15': dict(points=200, ep=0, honor=0)})
    RT.daily_rank(pr, time.mktime((2026, 10, 1, 12, 0, 0, 0, 0, -1)))
    assert fired == ['monthly_general'] and st['ay'] == '2026-10'
    assert pr.resource(RT.CHAMPION) == 100 and 'title_monthlyranking-general' in pr.d['achievements']['titles']
    st.update(ay='2026-09', day='2026-09-30')
    st['history']['2026-09-15']['points'] = 100                     # no increase last month
    RT.daily_rank(pr, time.mktime((2026, 10, 1, 12, 0, 0, 0, 0, -1)))
    assert fired == ['monthly_general']
    for prev_rank, tokens, kind in ((20, 80, 'monthly_pilot'), (18, 80, 'monthly_pilot'), (17, 60, 'monthly_pilot'), (15, 60, 'monthly_pilot'),
                                    (14, 40, 'monthly_pilot'), (11, 40, 'monthly_pilot'), (10, 20, 'monthly_pilot'), (6, 20, 'monthly_pilot'),
                                    (5, 0, None)):                 # 2nd-5th, 6th-10th, 11th-25th, 26th-50th place; outside the top 50: no token and no title
        fired.clear()
        before = pr.resource(RT.CHAMPION)
        st.update(ay='2026-09', day='2026-09-30', rank=prev_rank)
        st['history']['2026-09-15']['points'] = 200
        RT.daily_rank(pr, time.mktime((2026, 10, 1, 12, 0, 0, 0, 0, -1)))
        assert fired == ([kind] if kind else []) and pr.resource(RT.CHAMPION) - before == tokens, (prev_rank, fired)
    assert 'title_monthlyranking-pilot' in pr.d['achievements']['titles']
    pr.ach = lambda kind, **kw: []
    RT.daily_rank(pr, t0, force=True)
    import achievement as BS
    pb = Profile(seed, os.path.join(TMP, 'profil_b.json'))
    ba = BS.Achievements(pb, log=lambda s: None)
    ba.event('monthly_general')
    assert ba.level('achievement_monthlyranking-general') == 1 and ba.level('achievement_monthlyranking-pilot') == 0
    for _ in range(4):
        ba.event('monthly_pilot')
    assert ba.level('achievement_monthlyranking-pilot') == 0       # Acclaimed Pilot 5 times
    ba.event('monthly_pilot')
    assert ba.level('achievement_monthlyranking-pilot') == 1 and ba.level('achievement_monthlyranking-general') == 1

    # ---------------------------------------------- Hall of Fame
    rp = RT.hof_top(pr, {'type': 17})
    enc(rp)
    c = rp[0][1]
    m = c['myRankingPoints']
    assert m['rankPoints'] == RT.breakdown(pr)['rankPoints'] and m['yourRanking'] == 2 and m['yourShipType'] == 5
    assert m['abovePoints'] == R['thresholds'][2] - m['rankPoints'] and m['shipsCategoryName'] == 'Liberator'
    # the client's "The rank directly below yours ... Space pilots with this rank have approx. belowPoints rank points.": the lower rank's
    # threshold (before, more than the player's own threshold went)
    assert m['belowPoints'] == R['thresholds'][0] and m['belowRanking'] == 1
    npcs = [d for pg in c['pages'] if pg['pageType'] == 'npcPointsDetails' for d in pg['dataList']]
    ships = [d for pg in c['pages'] if pg['pageType'] == 'playerPointsDetails' for d in pg['dataList']]
    assert len(npcs) == 299 and [len(pg['dataList']) for pg in c['pages']] == [250, 49, 83]
    assert next(d for d in npcs if d['userId'] == 3)['value'] == 3 and len(ships) == 83
    main_page = RT.hof_top(pr, {'type': 18})[0][1]
    assert main_page['allRankList'][0]['value'] == pr.d['pilot']['factionId'] and main_page['myRankList'][0]['rank'] == 1
    assert RT.hof_top(pr, {'type': 5})[0][1]['allRankList'][0]['value'] == 1000000
    assert RT.hof_top(pr, {'type': 9})[0][1]['allRankList'][0]['value'] == 500
    pr.d['rank']['history'][RT.today(time.time() - 8 * 86400)] = dict(points=0, ep=400000, honor=100)
    assert RT.hof_top(pr, {'type': 6})[0][1]['allRankList'][0]['value'] == 600000                  # last week
    assert RT.hof_top(pr, {'type': 19})[0][1]['allRankList'] == [] and RT.hof_top(pr, {'type': 13})[0][1]['myRankList'] == []
    for t in range(20):
        enc(RT.hof_top(pr, {'type': t}))
    pg = enc(RT.hof_pages(pr, {'type': 2, 'page': 1}))[0][1]
    assert pg['dataList'][0]['points'] == 1000000 and pg['dataList'][0]['value'] == pr.d['pilot']['dailyRank']
    assert enc(RT.hof_events(pr, {'requested': 6}))[0][1] == dict(dataList=[], type=6, pages=[], myList=[])

    # ---------------------------------------------- logbook and account history
    pr.d['logbook'] = []
    RT.note_kill(pr, 3, 400, 2)
    assert [e['infoText'] for e in pr.d['logbook']] == ['kill_npcID_3', 'experience_points_400', 'honour_points_2']
    for k in range(20):
        RT.note(pr, 'received_item', 'equipment_weapon_laser_lf-3', 1)          # equipment: a row each
    lb = enc(RT.logbook(pr, {'startIndex': 1}))[0][1]
    assert lb['total'] == 23 and len(lb['list']) == 11 and lb['startIndex'] == 1 and lb['list'][-1]['infoText'] == 'honour_points_2'
    assert len(RT.logbook(pr, {'startIndex': 0})[0][1]['list']) == 12
    assert lb['list'][0]['insertDate'].endswith('.0') and len(lb['list'][0]['insertDate']) == 21
    # collected resources and ammo add up in one row (on top again) for LOGBOOK_MERGE_SEC; other items and older rows are left alone
    pr.d['logbook'] = []
    now = time.time()
    for n, dt in ((5, -RT.LOGBOOK_MERGE_SEC - 60), (10, -30), (20, -20)):
        RT.note(pr, 'received_item', 'resource_ore_prometium', n, t=now + dt)
        RT.note(pr, 'received_item', 'resource_ore_endurium', 1, t=now + dt)
    RT.note_kill(pr, 3, 400, 0)
    RT.note(pr, 'received_item', 'resource_ore_prometium', 30, t=now)
    RT.note(pr, 'gg_extra_energy_got', count=1, t=now)
    RT.note(pr, 'gg_extra_energy_got', count=2, t=now)
    assert [(e['infoText'], e['info'][13:], e['count']) for e in pr.d['logbook']] == [
        ('gg_extra_energy_got', '', 3), ('received_item', 'prometium', 60), ('kill_npcID_3', '', 0), ('experience_points_400', '', 0),
        ('received_item', 'endurium', 2), ('received_item', 'endurium', 1), ('received_item', 'prometium', 5)], pr.d['logbook']
    pr.d['account_history'] = []
    pr.gain(credits=400, uridium=1, reason='bonus_abschussAlien')
    pr.gain(uridium=-50, reason='repair_ship')
    pr.gain(ep=10)                                                # no reason (EP): no record
    h = pr.d['account_history']
    assert [(e['amountType'], e['amount'], e['description']) for e in h] == [
        ('PEARL_MINUS', 50, 'repair_ship'), ('PEARL_PLUS', 1, 'bonus_abschussAlien'), ('GOLD_PLUS', 400, 'bonus_abschussAlien')]
    for k in range(60):
        RT.money(pr, 'credits', -10, 'buy_BATTERY_id', 'ammunition_laser_lcb-10', 1)
    bl = enc(RT.balance(pr, {'page': 2}))[0][1]
    assert bl['pageCount'] == 2 and bl['page'] == 2 and len(bl['list']) == 63 - 50
    # the descriptions with _id of old records become without _id when displayed (the placeholders stayed raw in the client; live test H27)
    assert {e['description'] for e in bl['list'] if e['internalInfo'] == 'ammunition_laser_lcb-10'} == {'buy_BATTERY'}
    assert pr.d['account_history'][0]['description'] == 'buy_BATTERY_id'                     # the record does not change
    assert RT.buy_desc('ammunition_laser_ucb-100') == 'buy_BATTERY' and RT.buy_desc('ship_goliath') == 'buy_SHIP'
    assert RT.buy_desc('ammunition_specialammo_dcr-250') == 'buy_ROCKET' and RT.sell_desc('drone_iris') == 'sell_drone'
    assert RT.buy_desc('equipment_weapon_laser_lf-3') == 'buy_LASER' and RT.buy_desc('equipment_extra_cpu_alb-x') == 'buy_CPU'
    assert not any(v.endswith('_id') for v in RT.DESC_FIX.values())
    assert RT.ore_desc(1) == 'sellOre_ENDURIUM'

    # ---------------------------------------------- abilities: Alien Hunter only for lasers, Detonation/Explosives for mines
    SK = SKL.SKILLS
    assert SK['11']['effect'] == 'npc_laser' and SK['5a']['effect'] == SK['5b']['effect'] == 'mine' and SK['1']['effect'] == 'mine_radius'

    # ---------------------------------------------- session
    pr2 = Profile(seed, os.path.join(TMP, 'profil2.json'))
    pr2.d['position'].update(mapId=5, x=18500, y=2000)
    game.PROFILE = pr2
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    i = len(sock.msgs)
    req('LoginRequest')
    si = sock.first(i, 'ShipInitializationCommand')
    assert si['dailyRank'] == pr2.d['pilot']['dailyRank'] == RT.rank_for(RT.breakdown(pr2)['rankPoints'])
    req('ReadyRequest', readyTypeStr='', readyType=1)
    w = s.world
    try:
        # on days when the Season Pass daily pool has the "enter the game" mission (703171; ETK1) the mission ends at login and writes 10 Armory Token to the ledger:
        # it can be nothing but this single row; it is deleted so the later checks start from an empty ledger (the test is independent of the day)
        with pr2.lock:
            assert all(e['info'] == 'resource_collectable_armory-token' and e['count'] == 10 for e in pr2.d.setdefault('logbook', [])), pr2.d['logbook']
            pr2.d['logbook'].clear()
        # requests from the profile: the other players' names in the recording do not go
        i = len(sock.msgs)
        for t in (18, 17, 5, 9, 1, 13):
            req('HallOfFameTopRequest', type=t)
        req('HallOfFamePagesRequest', type=1, page=1)
        req('HallOfFameDataListRequest', requested=6)
        req('LogbookDataListRequest', startIndex=0)
        req('BalanceInfoListRequest', page=1)
        names = {n for n, f in sock.msgs[i:]}
        assert {'HallOfFameTopDataListCommand', 'HallOfFamePages', 'HallOfFameDataListCommand', 'LogbookDataListCommand',
                'BalanceInfoListCommand'} <= names, names
        users = {d['userName'] for n, f in sock.msgs[i:] if n == 'HallOfFameTopDataListCommand' and f['type'] != 17
                 for d in f['allRankList'] + f['myRankList']}
        assert users == {pr2.d['pilot']['userName']}, users
        assert sock.first(i, 'LogbookDataListCommand')['total'] == 0
        # alien kill: counter, logbook, account history
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            n = w.spawn_npc_at('84', hx + 300, hy)
            w.send(w.kill(n))
        deadline = time.time() + 3
        while time.time() < deadline and not pr2.d.get('logbook'):
            time.sleep(0.05)
        texts = [e['infoText'] for e in pr2.d['logbook']]
        assert texts[0] == 'kill_npcID_%d' % n.d['npc_id'] and texts[1].startswith('experience_points_'), texts
        assert pr2.d['counters']['npc'] == {str(n.d['npc_id']): 1}
        assert any(e['description'] == 'bonus_abschussAlien' for e in pr2.d['account_history'])
        # bonus box credits, ore sale
        with w.lock:
            w.boxes['tb'] = dict(tip='BONUS_BOX', x=hx, y=hy, contents=('credits', 500), end_time=None)
        w.take_box('tb')
        assert pr2.d['account_history'][0]['description'] == 'collect_bonusbox' and pr2.d['account_history'][0]['amountType'] == 'GOLD_PLUS'
        pr2.add_ores({1: 10})
        with w.lock:
            w.at_trade = lambda: True
        w.sell_ore({'toSell': {'oreType': {'typeValue': 1}, 'count': 10}})
        assert pr2.d['account_history'][0]['description'] == 'sellOre_ENDURIUM' and pr2.d['account_history'][0]['infoText'] == 10
        # shop purchase and sale
        pr2.d['pilot']['credits'] = 1000000
        i = len(sock.msgs)
        req('ShopItemBuyRequest', lootId='ammunition_laser_lcb-10', amount=100, category='ammunition', buyCategory='')
        e = pr2.d['account_history'][0]
        assert (e['amountType'], e['description'], e['internalInfo'], e['infoText']) == (
            'GOLD_MINUS', 'buy_BATTERY', 'ammunition_laser_lcb-10', 100), e
        # mission reward
        s.quest_reward('currency_credits', 1234)
        assert pr2.d['account_history'][0]['description'] == 'quest_won' and pr2.d['account_history'][0]['amount'] == 1234
        # death: logbook and counter
        with w.lock:
            k = w.spawn_npc_at('84', hx + 300, hy)
            w.hero_death([], k)
        assert pr2.d['logbook'][0]['infoText'] == 'killed_by_npc_%d' % k.d['npc_id'] and pr2.d['counters']['death_by_enemy'] == 1
        # pilot card: rank
        i = len(sock.msgs)
        req('InternalPilotBioRequest', userId=pr2.d['pilot']['userId'])
        bio = sock.first(i, 'InternalPilotBioUserProfileCommand')
        assert bio and bio['rank'] == pr2.d['pilot']['dailyRank'], bio
    finally:
        if s.world:
            s.world.stop()
    print('OK: data and formula (the recorded 5,200), counters, rank thresholds, daily rank, outlaw icon, Hall of Fame (Your Rank, '
          'main page, lists, weekly difference, pages, events), logbook, account history, session (requests, kill, box, '
          'sale, purchase, mission reward, death, pilot card), ability effects')


if __name__ == '__main__':
    main()
