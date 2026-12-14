"""Progress systems test (no client, session level):
- daily login calendar: from the profile at login (day, claimed or not, month, time left in the month), claiming today and the reward (the client's rewards.xml), no second
  claim on the same day, the next reward the next day, start over when the month changes, a premium reward on the last day, an item unknown to the server counts in the profile;
- pilot skill tree: list, log disk reward and converting to pilot points (30, 33 ...), prerequisites, spending points/credits/Seprom, effects
  (Ship Hull health, Engineering repair, Logistics cargo space, Greed kill credits, Luck bonus box uridium, Tractor Beam cargo
  box), reset (points back, the uridium fee doubles), stored in the profile;
- achievements: list (in progress/completed/next), counters from events (kills, kills in radiation, NPC type set, earnings, map
  set, quest, ones reset on death, distance and time counters, shots, formation, level, P.E.T. box), several levels at once, the earned
  notification (0|A|ACG|...) and the current list, earning/choosing/removing a title (0|n|t|...), event achievements off, stored in the profile.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_progress.py
"""
import datetime, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_progress_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import login_calendar as GL           # noqa: E402
import shop as SHP           # noqa: E402
import skill_tree as SKL          # noqa: E402
import ranks as RT            # noqa: E402
import achievement as BS          # noqa: E402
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

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=19000, y=2000)
    pr.d['pilot'].update(credits=10 ** 7, uridium=10 ** 6)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    try:
        # ---------------------------------------------- daily login
        g = s.daily
        day0 = datetime.date(2026, 10, 16)
        g.today = lambda: day0
        dl = sock.first(0, 'DailyLoginRewardDayCommand')
        assert dl and dl['day'] == 0 and dl['claimed'] is False and dl['month'] == datetime.date.today().month, dl
        assert 0 < dl['nextMonthSeconds'] <= 31 * 86400
        i = len(sock.msgs)
        req('DailyLoginRewardDayRequest')
        assert sock.first(i, 'DailyLoginRewardDayCommand')['month'] == 10
        # claim today: October day 1, EP-DLB (3-hour booster)
        reward = GL.DATA['months']['10'][0]
        assert reward == {'item': 'booster_ep-dlb', 'count': 3}, reward
        i = len(sock.msgs)
        req('DailyLoginClaimTodayRequest')
        ct = sock.first(i, 'DailyLoginClaimTodayCommand')
        assert ct == {'err': '', 'claimed': True, 'day': 0}, ct              # day: today's box (from 0)
        assert pr.d['boosters']['booster_ep-dlb']['remaining'] == 3 * 3600 and sock.first(i, 'AttributeBoosterUpdateCommand')
        assert (sock.last(i, 'DailyLoginRewardDayCommand')['claimed'], sock.last(i, 'DailyLoginRewardDayCommand')['day']) == (True, 0)
        # no second claim on the same day
        i = len(sock.msgs)
        req('DailyLoginClaimTodayRequest')
        assert sock.first(i, 'DailyLoginClaimTodayCommand')['claimed'] is False and pr.d['daily_login']['day'] == 1
        # from the profile at login
        lg = dict(game.login_batch('entry'))['DailyLoginRewardDayCommand']
        assert (lg['day'], lg['claimed']) == (0, True), lg
        # if today was claimed the calendar does not open by itself at login (live trial: it opened on every login); it comes when requested from the menu
        assert 'DailyLoginRewardDayCommand' not in dict(s.with_quests(game.login_batch('entry')))
        # the next day: the 2nd reward (Wiz-X rocket, 20)
        g.today = lambda: day0 + datetime.timedelta(days=1)
        w0 = pr.ammo('ammunition_specialammo_wiz-x')
        i = len(sock.msgs)
        req('DailyLoginClaimTodayRequest')
        assert sock.first(i, 'DailyLoginClaimTodayCommand') == {'err': '', 'claimed': True, 'day': 1}
        assert pr.ammo('ammunition_specialammo_wiz-x') == w0 + 20
        # day 3: 15 free gate energy
        g.today = lambda: day0 + datetime.timedelta(days=2)
        e0 = s.gates.d['energy']
        req('DailyLoginClaimTodayRequest')
        assert s.gates.d['energy'] == e0 + 15
        # one with no counterpart on the server (an Assembly resource) counts in the profile; the premium reward on the last day too
        with s.world.lock:
            pr.d['daily_login'].update(day=7, last='')
        g.today = lambda: day0 + datetime.timedelta(days=3)
        req('DailyLoginClaimTodayRequest')                                    # day 8: 50 ABR
        assert pr.d['other_items']['resource_collectable_axion-beam-regulator'] == 50
        with s.world.lock:
            pr.d['daily_login'].update(day=24, last='')
        g.today = lambda: day0 + datetime.timedelta(days=4)
        i = len(sock.msgs)
        req('DailyLoginClaimTodayRequest')                                    # day 25: SG3N-P01 + premium discount coupon
        assert sock.first(i, 'DailyLoginClaimTodayCommand')['day'] == 24                # the 25th box (from 0)
        assert 'equipment_generator_shield_sg3n-p01' in pr.d['items'].values()
        assert pr.d['shop_discount'] > time.time() + 6.9 * 86400                     # Shop Discount: a one-week discount (E4)
        assert sock.last(i, 'DailyLoginRewardDayCommand')['end'] is True
        g.today = lambda: day0 + datetime.timedelta(days=5)
        i = len(sock.msgs)
        req('DailyLoginClaimTodayRequest')
        assert sock.first(i, 'DailyLoginClaimTodayCommand')['claimed'] is False             # the calendar is over
        # start over when the month changes
        g.today = lambda: datetime.date(2026, 11, 1)
        i = len(sock.msgs)
        req('DailyLoginRewardDayRequest')
        nov = sock.first(i, 'DailyLoginRewardDayCommand')
        assert (nov['day'], nov['month'], nov['claimed'], nov['end']) == (0, 11, False, False), nov

        # ---------------------------------------------- pilot skill tree
        w, g = s.world, pr.d['ship']
        st = SKL.state(pr)
        i = len(sock.msgs)
        req('SkillTreeListRequest')
        lc = sock.first(i, 'SkillTreeListCommand')
        assert lc and len(lc['list']) == 25 and all(x['curLevel'] == 0 for x in lc['list']), lc
        assert (lc['researchPoints'], lc['required'], lc['resetPrice'], lc['resetCount']) == (0, 30, 1000, 0), lc
        assert lc['logFiles'] == s.gates.d['log_disk']
        # log disk reward (quest, gate, calendar) goes to the gate builder's counter
        with w.lock:
            s.gates.d['log_disk'] = 0
        s.shop.reward('resource_logfile', 70)
        assert s.gates.d['log_disk'] == 70
        # pilot points: first 30, then 33 log disks; none when insufficient
        for left, pts in ((40, 1), (7, 2)):
            i = len(sock.msgs)
            req('ConvertResearchPointsRequest')
            cv = sock.first(i, 'ConvertResearchPointsCommand')
            assert cv['success'] is True and (cv['logfiles'], cv['researchPoints']) == (left, pts), cv
        assert cv['required'] == 36
        i = len(sock.msgs)
        req('ConvertResearchPointsRequest')
        assert sock.first(i, 'ConvertResearchPointsCommand')['success'] is False and s.gates.d['log_disk'] == 7
        # prerequisite: Engineering (13) needs a total of 1 point in 5a/2/18a
        c0, hp0 = pr.d['pilot']['credits'], g['hitMax']
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='13')
        ul = sock.first(i, 'UpLevelSkillTreeCommand')
        assert ul['success'] is False and ul['curLevel'] == 0 and ul['stack'] and pr.d['pilot']['credits'] == c0, ul
        # Ship Hull I: +5,000 health (absolute), 10,000 credits, 1 point
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='18a')
        ul = sock.first(i, 'UpLevelSkillTreeCommand')
        assert (ul['success'], ul['curLevel'], ul['researchPoints'], ul['id']) == (True, 1, 1, '18a'), ul
        assert pr.d['pilot']['credits'] == c0 - 10000 and g['hitMax'] == hp0 + 5000
        assert sock.first(i, 'HitpointInfoCommand')['hitpointsMax'] == hp0 + 5000
        req('UpLevelSkillTreeRequest', id='13')                               # now open: repair +5%
        assert SKL.level(pr, '13') == 1 and abs(pr.mods()['repair'] - 0.05) < 1e-9 and st['points'] == 0
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='2')                                # no points
        assert sock.first(i, 'UpLevelSkillTreeCommand')['success'] is False and SKL.level(pr, '2') == 0
        # Logistics (4) two levels: cargo space +8%
        base = SHP.ITEMS['ships'][pr.ship()['lootId']]['cargo']
        with w.lock:
            st['points'] += 3
        req('UpLevelSkillTreeRequest', id='4')
        req('UpLevelSkillTreeRequest', id='4')
        assert SKL.level(pr, '4') == 2 and g['cargoSpaceMax'] == int((base + SHP.PREMIUM_CARGO) * 1.08), (g['cargoSpaceMax'], base)   # Premium +500 (everyone)
        # Luck I (23a; needs 2 points in Logistics): 100,000 credits + 100 Seprom
        if pr.ore_count(SKL.SEPROM):
            pr.remove_ores({SKL.SEPROM: pr.ore_count(SKL.SEPROM)})
        s.skylab.st['storage'][SKL.SKYLAB_SEPROM] = 0
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='23a')
        ul = sock.first(i, 'UpLevelSkillTreeCommand')                                   # no Seprom: the client's text
        assert ul['success'] is False and ul['stack']['argsList'][-1]['value'] == ':res:tf_message_not_enough_seprom', ul
        c1 = pr.d['pilot']['credits']
        with w.lock:
            pr.d['pilot']['credits'] = 50000
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='23a')                                        # no credits (before Seprom)
        ul = sock.first(i, 'UpLevelSkillTreeCommand')
        assert ul['success'] is False and ul['stack']['enumBaseKey'] == SHP.BASEKEY['not_enough_credits'], ul
        with w.lock:
            pr.d['pilot']['credits'] = c1
        # Seprom first from the cargo, the rest from the Skylab storage (user request 2026-10-25)
        pr.add_ores({SKL.SEPROM: 60})
        s.skylab.st['storage'][SKL.SKYLAB_SEPROM] = 70
        i = len(sock.msgs)
        req('UpLevelSkillTreeRequest', id='23a')
        assert sock.first(i, 'UpLevelSkillTreeCommand')['success'] is True and pr.ore_count(SKL.SEPROM) == 0
        assert s.skylab.st['storage'][SKL.SKYLAB_SEPROM] == 30
        assert pr.d['pilot']['credits'] == c1 - 100000 and sock.first(i, 'AttributeOreCountUpdateCommand')
        pr.add_ores({SKL.SEPROM: 50})
        # spending uridium is the Passes' "Make a payment" (RECHARGE_AMOUNT) event; spending credits and earning uridium are not
        # (user request 2026-10-25: Galaxy Trade stayed at 0/1)
        calls, ach = [], pr.ach
        pr.ach = lambda kind, **kw: calls.append(kind) or []
        RT.money(pr, 'uridium', -100, 'buy_SPECIAL')
        RT.money(pr, 'credits', -100, 'buy_SPECIAL')
        RT.money(pr, 'uridium', 100, 'buy_SPECIAL')
        pr.ach = ach
        assert calls == ['recharge'], calls
        # effects: Greed (kill credits), Luck (bonus box uridium), Tractor Beam I (cargo box)
        with w.lock:
            st['level'].update({'9': 1, '14': 5})
        m = pr.mods()
        assert abs(m['credits'] - 0.04) < 1e-9 and abs(m['bonus_uridium'] - 0.02) < 1e-9 and abs(m['cargo_box'] - 0.06) < 1e-9
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            n = w.spawn_npc_at('45', hx + 300, hy)
            decision = n.d['reward']['credits']
            c2 = pr.d['pilot']['credits']
            w.kill(n)
        t = time.time()
        while pr.d['pilot']['credits'] == c2 and time.time() - t < 5:
            time.sleep(0.05)
        assert decision and pr.d['pilot']['credits'] - c2 == int(decision * 1.04), (pr.d['pilot']['credits'] - c2, decision)
        u2 = pr.d['pilot']['uridium']
        with w.lock:
            w.boxes['tb1'] = dict(tip='BONUS_BOX', x=hx, y=hy, contents=('uridium', 100), end_time=None)
            w.boxes['tb2'] = dict(tip='FROM_SHIP', x=hx, y=hy, contents={'1': 100}, end_time=None)
            o1 = pr.ore_count(1)
        assert w.take_box('tb1') and pr.d['pilot']['uridium'] - u2 == int(100 * 1.02 * w.x1_reward())   # in their own X-1 at level 7: the box is 80% (x1_reward)
        assert w.take_box('tb2') and pr.ore_count(1) - o1 == 106
        # reset: all levels go, the spent points return (credits/Seprom do not), 1,000 U; the next one 2,000
        lv_sum, p0, u3, hpm = sum(st['level'].values()), st['points'], pr.d['pilot']['uridium'], g['hitMax']
        i = len(sock.msgs)
        req('ResetSkillTreeRequest')
        rs = sock.first(i, 'ResetSkillTreeCommand')
        assert rs['success'] is True and (rs['resetPrice'], rs['resetCount'], rs['researchPoints']) == (2000, 1, p0 + lv_sum), rs
        assert all(x['curLevel'] == 0 for x in rs['list']) and pr.d['pilot']['uridium'] == u3 - 1000
        assert g['hitMax'] == hpm - 5000 and g['cargoSpaceMax'] == base + SHP.PREMIUM_CARGO and 'credits' not in pr.mods()
        i = len(sock.msgs)
        req('ResetSkillTreeRequest')                                          # no spent points
        assert sock.first(i, 'ResetSkillTreeCommand')['success'] is False and pr.d['pilot']['uridium'] == u3 - 1000
        # stays in the profile
        pr.save()
        assert Profile(seed, os.path.join(TMP, 'profile.json')).d['skills']['points'] == p0 + lv_sum

        # ---------------------------------------------- achievements and titles
        b = s.achievement
        bst = BS.state(pr)
        legacies = lambda i, pre: [f['message'] for t, n, f in sock.msgs[i:] if n == 'LegacyModule' and f['message'].startswith(pre)]
        info = lambda lst, aid: next((x for x in lst if x['achievementId'] == aid), None)
        # the earlier ones were counted too: kills from the skill test (destroy_aliens), boxes, earnings
        assert bst['score'].get('achievement_destroy_aliens', 0) >= 1 and '37' in bst['set']['achievement_misc_destroy-npc-all-types']
        assert bst['score'].get('achievement_collect_bonusboxes', 0) >= 1
        i = len(sock.msgs)
        req('AchievementListRequest', displayTitleId=0)
        take = sock.first(i, 'AchievementListCommand')
        # a single title: Uses3D (the display setting is 3D at login; E6)
        assert take['displayTitleId'] == -1 and take['unlockAchievements2'] == [], take
        assert [t['key'] for t in take['titleCommandList']] == ['title_achievement_multi-dimensional-pilot'], take['titleCommandList']
        da = info(take['unlockAchievements1'], 'achievement_destroy_aliens')
        assert da and da['level'] == 1 and da['score'] == bst['score']['achievement_destroy_aliens'] and da['lastUpdate'], da
        assert len(take['nextAchievements']) <= 7 and all(info(take['unlockAchievements1'], x['achievementId']) for x in take['nextAchievements'])
        assert not any(x['achievementId'].startswith(('achievement_event_', 'achievement_seasonpass')) for x in take['unlockAchievements1'])
        # credits: 1 million -> level 1; 7.5 million at once -> levels 2 and 3 and the title (id 325, as in the record)
        with w.lock:                                  # so that the earnings of the earlier sections (daily rewards ...) are not counted
            bst['score']['achievement_collect_credits'] = 0
            bst['level'].pop('achievement_collect_credits', None)
        i = len(sock.msgs)
        pr.gain(credits=1000000)
        assert legacies(i, '0|A|ACG|') == ['0|A|ACG|achievement_collect_credits_1|1000000'], legacies(i, '0|A|ACG|')
        assert sock.last(i, 'AchievementListCommand') is None       # the list does not go by itself (record; it crashed if the pilot page was closed)
        pushed = b.list_cmd()[1]
        assert info(pushed['list'], 'achievement_collect_credits')['level'] == 1
        assert info(pushed['unlockAchievements1'], 'achievement_collect_credits') == dict(
            info(pushed['unlockAchievements1'], 'achievement_collect_credits'), level=2, score=1000000)
        i = len(sock.msgs)
        pr.gain(credits=7000000)
        assert legacies(i, '0|A|ACG|') == ['0|A|ACG|achievement_collect_credits_2|5000000', '0|A|ACG|achievement_collect_credits_3|7500000']
        assert bst['titles'] == ['title_achievement_multi-dimensional-pilot', 'title_achievement_collect_credits-1']
        assert b.level('achievement_collect_credits') == 3
        # title: one not owned cannot be chosen; an owned one is shown over the ship (0|n|t|...); -1 removes it
        i = len(sock.msgs)
        req('AchievementListRequest', displayTitleId=304)
        assert sock.first(i, 'AchievementListCommand')['displayTitleId'] == -1 and not legacies(i, '0|n|t|')
        i = len(sock.msgs)
        req('AchievementListRequest', displayTitleId=325)
        take = sock.first(i, 'AchievementListCommand')
        assert take['displayTitleId'] == 325 and take['titleCommandList'][-1:] == [{'_': 'AchievementTitleCommand', 'key':
                                                                                 'title_achievement_collect_credits-1', 'id': 325}], take
        assert legacies(i, '0|n|t|') == ['0|n|t|%d|325|title_achievement_collect_credits-1' % pr.user_id]
        assert b.title_msgs() == [('LegacyModule', {'message': '0|n|t|%d|325|title_achievement_collect_credits-1' % pr.user_id})]
        i = len(sock.msgs)
        req('AchievementListRequest', displayTitleId=-1)
        assert bst['title'] == -1 and b.title_msgs() == []
        assert legacies(i, '0|n|trm|') == ['0|n|trm|%d' % pr.user_id]       # the title on the ship goes away
        req('AchievementListRequest', displayTitleId=325)
        # kill in radiation (inner condition InRadiation) and the NPC type set
        r0 = bst['score'].get('achievement_misc_destroy-npc-radiation', 0)
        with w.lock:
            n = w.spawn_npc_at('45', hx + 300, hy)
            w.radiation_since = time.time()
            w.kill(n)
            w.radiation_since = None
        t = time.time()
        while bst['score'].get('achievement_misc_destroy-npc-radiation', 0) == r0 and time.time() - t < 5:
            time.sleep(0.05)
        assert bst['score']['achievement_misc_destroy-npc-radiation'] == r0 + 1
        # set: home maps 1, 5, 9 (count 3)
        i = len(sock.msgs)
        for m_ in (1, 5, 9, 5):
            pr.ach('map', map=m_)
        assert legacies(i, '0|A|ACG|achievement_discover_homemaps') == ['0|A|ACG|achievement_discover_homemaps_1|3']
        assert sorted(bst['set']['achievement_discover_maps'], key=int) == ['1', '5', '9']
        # in the earned line the XML's grade (Century Falcon a single level, grade 2; live test H29: an empty notification box)
        i = len(sock.msgs)
        pr.ach('kill', npc='120', avatar='NPC')
        got = legacies(i, '0|A|ACG|achievement_destroy_centuryfalcon')
        assert got == ['0|A|ACG|achievement_destroy_centuryfalcon_2|1'], got
        assert BS.ACH['achievement_destroy_centuryfalcon']['levels'][0]['grade'] == 2
        # reset on death (QuestDeathless); the Quest counter stays
        # the Season Pass daily/weekly pool was renewed per the wiki (ETK1): if the list drawn with the day's seed has a "log in" quest it
        # finishes at login and counts a Quest (game.pass_event('login')); so that the counter reset on death starts from three in this test, a death first
        pr.ach('death', npc=None, reason='MISC')
        q0 = bst['score'].get('achievement_quest_quests', 0)
        for q in (1, 2, 3):
            pr.ach('quest', id=q)
        assert bst['score']['achievement_quest_quests-deathless'] == 3 and bst['score']['achievement_quest_quests'] == q0 + 3
        pr.ach('death', npc=None, reason='MISC')
        assert bst['score']['achievement_quest_quests-deathless'] == 0 and bst['score']['achievement_quest_quests'] == q0 + 3
        # distance and play time (the world's counter): a position difference each second, one minute per 60 seconds
        d0, m0 = bst['score'].get('achievement_discover_distance', 0), bst['score'].get('achievement_playtime', 0)
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            w.ach_pos, w.ach_next, w.ach_secs, w.ach_dist = (hx - 750.5, hy), 0, 59, 0.0
            w.ach_tick(time.time())
        assert bst['score']['achievement_discover_distance'] - d0 in (750, 751) and bst['score']['achievement_playtime'] == m0 + 1
        with w.lock:
            w.ach_pos, w.ach_next = (hx - 5000, hy), 0                # teleporting is not counted
            w.ach_tick(time.time())
        assert bst['score']['achievement_discover_distance'] - d0 in (750, 751)
        # shots, damage, formation, level (store=false: value), P.E.T. bonus box
        l0 = bst['score'].get('achievement_lasershots', 0)
        pr.ach('shot', weapon='LASER')
        pr.ach('shot', weapon='MINE')
        assert bst['score']['achievement_lasershots'] == l0 + 1 and bst['score']['achievement_mines'] == 1
        pr.ach('formation', drone=8)
        assert bst['score']['achievement_drone_formation-drones'] == 8 and b.level('achievement_drone_formation-drones') == 1
        pl0 = b.level('achievement_playerlevel')                 # the ones coming from the profile's level at login (sync)
        assert pl0 == sum(1 for c in BS.ACH['achievement_playerlevel']['levels'] if pr.d['pilot']['level'] >= c['value'])
        i = len(sock.msgs)
        pr.ach('level', value=16)
        assert b.level('achievement_playerlevel') == 3 and len(legacies(i, '0|A|ACG|achievement_playerlevel')) == 3 - pl0
        assert 'title_achievement_playerlevel-1' in bst['titles']
        pb = bst['score'].get('achievement_pet_bonusboxes', 0)
        pr.ach('box', tip='BONUS_BOX', pet=True)
        pr.ach('box', tip='BONUS_BOX', pet=False)
        assert bst['score']['achievement_pet_bonusboxes'] == pb + 1
        # an event achievement does not progress when there is no event (Halloween: cargo box)
        pr.ach('box', tip='FROM_SHIP')
        assert 'achievement_event_halloween-sweet-tooth' not in bst['score']
        # stays in the profile
        pr.save()
        saved = Profile(seed, os.path.join(TMP, 'profile.json')).d['achievements']
        assert saved['title'] == 325 and saved['level']['achievement_collect_credits'] == 3
    finally:
        if s.world:
            s.world.stop()
    print('OK: daily login (from the profile at login, claiming and rewards: booster, rocket, gate energy, stored item, premium; no second '
          'claim, next day, end of the calendar, new month); skill tree (log disk -> points, prerequisite, cost, health/repair/cargo/credit/box '
          'effects, reset, save); achievements (events, levels, notification, titles, events off, save) (%d messages)'
          % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
