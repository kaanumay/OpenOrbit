"""The 18 transferable titles (stealable_titles.py; official forum, thread 882 "Titles FAQ"): the data (names, colours), one of each on
random aliens, the carrier over the ship, won and lost by a kill (alien, pilot, bot), the losses without a death (48 h without a login, 2 h in a
DMZ or gate, 8 daily quests per 48 h), the title worn and the one before it, the announcements, the save. Without a client; no real profile.

Usage: python -I test_stealable_titles.py
"""
import json, os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
TMP = tempfile.mkdtemp(prefix='oo_titles_')
os.environ.setdefault('OO_SAVE_DIR', os.path.join(TMP, 'save'))
sys.argv = ['game.py', TMP]
import protocol as P                      # noqa: E402
import game                               # noqa: E402
import event_calendar as CAL              # noqa: E402
CAL.configure(['x', '--event=none'])
import achievement as ACV                 # noqa: E402
import community as TP                    # noqa: E402
import settings as SET                    # noqa: E402
import stealable_titles as ST             # noqa: E402
import world as WD                        # noqa: E402
from player_profile import Profile        # noqa: E402

SET.configure(path=False)
HOUR = 3600


def rts(msgs):
    """Every message is encoded and decoded with the client's protocol."""
    for n, f in msgs:
        _mid, _name, _f, left, err = P.decode_message(P.encode_message(n, f))
        assert not err and not left, (n, err, left)
    return msgs


def lines(msgs):
    return [f['message'] for n, f in rts(msgs) if n == 'LegacyModule']


def profile(name, map_id=6):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(userName=name, level=20)
    pr.d['position'].update(mapId=map_id, x=9000, y=6000)
    return pr


def setup(name, map_id=6):
    """A server whose own player is this one, on a map: (profile, session system, world, sent)."""
    pr = profile(name, map_id)
    game.PROFILE = pr
    r = ST.register()
    for t in r.titles:                                    # nothing on the test map unless the test puts it there
        r.titles[t] = ST.on_alien(1, '84')
    s = ST.StealableTitles(pr, lambda x: None)
    sent = []
    w = WD.World(pr, lambda m: sent.extend(rts(m)), lambda x: None, map_id, None)
    s.attach(w)
    s.attached = 0.0
    return pr, s, w, sent


def rest(w, on):
    w.in_pvp_peace = lambda *a, **k: on


class Bot:
    def __init__(self, uid, name, map_id=6):
        self.uid, self.name, self.game_map = uid, name, map_id


def data():
    assert sorted(ST.KEYS) == list(range(1, 19)) and ST.TITLES['title_1']['name']['en'] == 'Master of the Orbit'
    assert ST.TITLES['title_18']['name']['en'] == 'The Legend' and ST.TITLES['title_4']['name']['de'] == 'Imperator'
    assert all('colour' not in ST.TITLES[k] for k in ST.IDS)                       # the transferable ones are yellow
    assert ST.TITLES['title_222']['colour'] == '3b5998' and ST.TITLES['title_200']['colour'] == 'cd7f32'
    for k, t in ST.TITLES.items():
        assert t['name']['en'] and t['kind'] in ('stealable', 'achievement', 'event') and set(t['name']) <= {
            'en', 'tr', 'de', 'es', 'fr', 'pl', 'pt', 'ru'}, k
        assert len(t.get('colour', 'ffffff')) == 6 and int(t.get('colour', '0'), 16) >= 0, k
    assert len(set(ACV.TITLES.values())) == len(ACV.TITLES)
    keys = set(json.load(open(os.path.join(HERE, '..', 'data', 'flashres_keys.json'), encoding='utf8'))['keys'])
    assert {'log_msg_title_takeover', 'log_msg_title_playertakeover', 'log_title_is_secured', 'log_missions_to_retain_title'} <= keys
    print('data: OK')


def start():
    reg = ST.load({})
    assert len(reg) == 18 and all(x['owner'] == 'npc' for x in reg.values())
    for x in reg.values():
        assert x['map'] in ST.maps() and x['tip'] in dict(ST.population(x['map'])), x
    assert not {42, 94, 200} & set(ST.maps()) and len({x['map'] for x in reg.values()}) > 3
    bad = ST.load({ST.FIELD: {'1': {'owner': 'npc', 'map': 6, 'tip': 'gone', 'since': 1}, '2': 'x', '3': {'owner': 'player', 'since': 5}}})
    assert bad['1']['tip'] != 'gone' and bad['2']['owner'] == 'npc' and bad['3']['quests'] == 0
    print('start: OK')


def carrier_and_kill():
    pr, s, w, sent = setup('killer')
    r = ST.register()
    now = time.time()
    r.titles['5'] = ST.on_alien(6, '71', now)
    a, b = (w.spawn_npc_at(t, 9000, 6100) for t in ('84', '71'))
    w.visible |= {a.id, b.id}
    s.tick(now)
    assert b.stolen[0] == 5 and not getattr(a, 'stolen', None)                     # an alien of its type
    line = '0|n|t|%d|5|title_5' % b.id
    s.shown = {}
    assert line in lines(s.tick(now + 1)) and line not in lines(s.tick(now + 2))      # once
    assert line in lines(w.show(b, now))                                            # again whenever it comes into view
    s.resend_msgs(w)
    assert line in lines(s.tick(now + 3))                                           # the client rebuilt the map
    ACV.state(pr).update(titles=['title_achievement_honor-1'], title=ACV.TITLES['title_achievement_honor-1'])
    msgs = s.on_kill(w, b, 0, 0)
    out = lines(msgs)
    assert '0|n|t|%d|5|title_5' % pr.user_id in out, out
    assert '0|A|STM|log_msg_title_playertakeover|%NAME%|killer|%MAP%|2-2' in out, out
    secured = [f for n, f in msgs if n == 'MessageCommand'][0]['messageModule']['message']
    wild = {x['wildcard']: (x['replacement'], x['replacementType']['typeValue']) for x in secured['wildCardReplacements']}
    assert secured['baseKey'] == 'log_title_is_secured' and wild == {'%TITLE%': ('title_5', 5), '%TIME%': ('48', 0)}, wild
    assert r.titles['5']['owner'] == 'player' and s.on_kill(w, b, 0, 0) == []        # the carrier pays once
    # the achievements window: listed with its id, can be taken off and put on, others cannot
    ach = ACV.Achievements(pr, lambda x: None)
    listed = {t['key']: t['id'] for t in ach.list_cmd()[1]['titleCommandList']}
    assert listed == {'title_achievement_honor-1': ACV.TITLES['title_achievement_honor-1'], 'title_5': 5}
    assert '0|n|trm|%d' % pr.user_id in lines(ach.request({'displayTitleId': -1}))
    s.tick(now + 4)
    assert ACV.state(pr)['title'] == -1                                            # taken off stays off
    ach.request({'displayTitleId': 6})
    assert ACV.state(pr)['title'] == -1
    assert '0|n|t|%d|5|title_5' % pr.user_id in lines(ach.request({'displayTitleId': 5}))
    # a Prestige title over the ship is not replaced
    s.covered = lambda: True
    r.titles['6'] = ST.on_player(pr, True, 6)
    assert not [x for x in lines(s.own(r, now)) if x.startswith('0|n|t|')] and ACV.state(pr)['title'] == 6
    print('carrier and kill: OK')


def deaths():
    pr, s, w, sent = setup('victim')
    r = ST.register()
    old = ACV.TITLES['title_achievement_honor-1']

    def hold(*tids):
        ACV.state(pr).update(titles=['title_achievement_honor-1'], title=old)
        for t in tids:
            r.titles[str(t)] = ST.on_player(pr, True, 6)
        s.own(r, time.time())
        assert ACV.state(pr)['title'] == tids[-1]
    s.tick(time.time())
    hold(1, 2)
    n = w.spawn_npc_at('71', 9000, 6100)
    out = lines(s.hero_killed(w, n, None))                                           # an alien: it wears one of them now
    assert '0|n|t|%d|%d|title_achievement_honor-1' % (pr.user_id, old) in out, out      # the title of before is back
    assert sum('log_msg_title_takeover' in x for x in out) == 2, out
    assert [r.titles[t]['owner'] for t in '12'] == ['npc'] * 2 and r.titles['1']['map'] == 6 and n.stolen[0] == 1
    hold(3)
    s.hero_killed(w, None, None)                                                    # radiation: a random alien
    assert r.titles['3']['owner'] == 'npc' and ACV.state(pr)['title'] == old
    hold(3)
    b = Bot(77, 'Rival')
    n.bot = b
    s.hero_killed(w, n, None)
    assert (r.titles['3']['owner'], r.titles['3']['uid']) == ('bot', 77) and ST.bot_title(b) == 'title_3'
    hold(3)

    class Other:
        p = profile('guest')
    s.hero_killed(w, None, Other)                                                   # another pilot on the server
    assert ST.held_keys(Other.p) == ['title_3'] and ST.held_keys(pr) == []
    ST.renamed(Other.p, 'guest', 'newname')
    Other.p.d['pilot']['userName'] = 'newname'
    assert ST.held_keys(Other.p) == ['title_3']
    # a gate leaves it, the Invasion Gate and Team Deathmatch do not
    import invasion as IS
    hold(4)
    w.gate = object()
    assert s.hero_killed(w, None, None) == [] and ST.held_keys(pr) == ['title_4']
    w.map_id = min(IS.MAPS)
    assert s.hero_killed(w, None, None) and ST.held_keys(pr) == []
    print('deaths: OK')


def rules():
    pr, s, w, sent = setup('rules')
    r = ST.register()
    t0 = time.time()
    rest(w, False)

    def hold(now):
        r.titles['7'] = ST.on_player(pr, True, 6, now)
        s.rest_since, s.last = None, None
        return r.titles['7']
    # the hold time: online, outside DMZs
    x = hold(t0)
    for i in range(11):
        s.tick(t0 + i)
    assert abs(x['held'] - 10) < 0.01
    rest(w, True)
    for i in range(11, 21):
        s.tick(t0 + i)
    assert abs(x['held'] - 10) < 0.01
    # 2 h at a time in a DMZ; a break starts it over
    x = hold(t0)
    s.tick(t0)
    x['seen'] = t0 + 2 * HOUR - 10
    s.tick(t0 + 2 * HOUR - 10)
    rest(w, False)
    s.tick(t0 + 2 * HOUR - 5)
    rest(w, True)
    s.tick(t0 + 2 * HOUR)
    s.tick(t0 + 3 * HOUR)
    assert r.titles['7'] is x
    s.tick(t0 + 4 * HOUR + 1)
    assert r.titles['7']['owner'] == 'npc'
    # 48 h without a login
    rest(w, False)
    x = hold(t0)
    s.tick(t0 + 47 * HOUR)
    assert r.titles['7'] is x
    s.tick(t0 + 96 * HOUR)
    assert r.titles['7']['owner'] == 'npc'
    # the first 48 h are free, then 8 daily quests per 48 h
    import quest as Q
    daily = next(k for k, q in Q.QUESTS.items() if (q.get('pool') or {}).get('type') == 'daily')
    other = next(k for k, q in Q.QUESTS.items() if not q.get('pool') and not q.get('repeat'))
    import season as SE
    assert ST.is_daily(daily) and not ST.is_daily(other) and not ST.is_daily(None)
    assert ST.is_daily(next(k for k, q in SE.MISSIONS.items() if q['type'] == SE.DAILY))
    assert not ST.is_daily(next(k for k, q in SE.MISSIONS.items() if q['type'] == SE.WEEKLY))
    x = hold(t0)

    def key(msgs):
        return [f['messageModule']['message']['baseKey'] for n, f in rts(msgs) if n == 'MessageCommand']
    assert s.event('quest', {'id': daily}) == []                                     # still free
    for h in (24, 49):
        s.tick(t0 + h * HOUR)
    assert r.titles['7'] is x and not x['grace'] and x['quests'] == 0
    assert key(s.login_msgs()) == ['log_missions_to_retain_title']
    assert s.event('quest', {'id': other}) == [] and s.event('death', {}) == []
    got = [key(s.event('quest', {'id': daily})) for _i in range(9)]
    assert got == [['log_missions_to_retain_title']] * 7 + [['log_title_is_secured'], []], got
    for h in (90, 97):
        s.tick(t0 + h * HOUR)
    assert r.titles['7'] is x and x['quests'] == 0                                  # secured, a new window
    for h in (140, 145):
        s.tick(t0 + h * HOUR)
    assert r.titles['7']['owner'] == 'npc'
    print('rules: OK')


def bots():
    pr, s, w, sent = setup('bots')
    r = ST.register()
    a, b = Bot(1001, 'Alpha'), Bot(1002, 'Beta')
    r.titles['8'] = ST.on_alien(6, '71')
    n = w.spawn_npc_at('71', 9000, 6100)
    s.tick(time.time())
    assert n.stolen[0] == 8
    real, random.random = random.random, lambda: 0.0
    try:
        ST.bot_farmed(a, '71', 3)                       # the player's map shows the carrier: only its real kill counts
        assert r.titles['8']['owner'] == 'npc'
        r.live.clear()
        ST.bot_farmed(a, '84', 3)                       # another type
        ST.bot_farmed(Bot(1, 'x', 7), '71', 3)          # another map
        assert r.titles['8']['owner'] == 'npc'
        ST.bot_farmed(a, '71', 3)
        assert ST.bot_title(a) == 'title_8'
    finally:
        random.random = real
    s.tick(time.time())
    assert not n.stolen and 'title' not in n.images     # the alien no longer wears it
    ST.bot_destroyed(a, by_bot=b)
    assert (ST.bot_title(a), ST.bot_title(b)) == (None, 'title_8')
    ST.bot_destroyed(b, npc='71')
    assert r.titles['8']['owner'] == 'npc' and r.titles['8']['map'] == 6
    ST.bot_killed_alien(b, n)                           # no longer the carrier
    assert ST.bot_title(b) is None
    s.tick(time.time())
    c = next(x for x in w.npcs.values() if getattr(x, 'stolen', None))
    ST.bot_killed_alien(b, c)
    assert ST.bot_title(b) == 'title_8'
    ST.bot_destroyed(b, by_player=pr, map_id=6)
    assert ST.held_keys(pr) == ['title_8']
    # a bot that is gone does not keep it (after the bots had time to load)
    r.titles['8'] = ST.on_bot(a, 6)
    old, TP.BOTS = TP.BOTS, lambda: {}
    try:
        now = time.time()
        r.next_sweep = 0
        r.sweep(now)
        assert ST.bot_title(a) == 'title_8'
        r.started, r.next_sweep = now - 1000, 0
        r.sweep(now)
        assert r.titles['8']['owner'] == 'npc'
    finally:
        TP.BOTS = old
    print('bots: OK')


def saved():
    pr, s, w, sent = setup('saved')
    r = ST.register()
    r.titles['9'] = ST.on_player(pr, True, 6)
    s.tick(time.time())
    s.close()
    d = json.loads(json.dumps(pr.d))
    assert ST.load(d) == r.titles
    # taken by someone while this pilot was offline: the ship starts without it, the tick puts the state right
    assert ACV.state(pr)['title'] == 9
    r.titles['9'] = ST.on_alien(1, '84')
    ach = ACV.Achievements(pr, lambda x: None)
    assert ach.title_msgs() == []
    s2 = ST.StealableTitles(pr, lambda x: None)
    s2.attach(w)
    out = lines(s2.tick(time.time()))
    assert ACV.state(pr)['title'] == -1 and '0|n|trm|%d' % pr.user_id in out and not any('takeover' in x for x in out)
    print('saved: OK')


if __name__ == '__main__':
    for t in (data, start, carrier_and_kill, deaths, rules, bots, saved):
        t()
    print('OK')
    sys.stdout.flush()
    os._exit(0)
