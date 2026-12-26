"""Bots' Season Pass and Battle Pass (bot/passes.py, bot/goals/pass_quest.py): the player's quests, moved by what the bot really does.

- the day's and the week's quests are the player's; play time alone does not finish a kill or ammo quest;
- kills, damage, ammo, cargo, gates and lab loads move the quests that count them, with the player's rules;
- points -> levels -> rewards; a Gold quest pays only with the Gold Pass, buying it later pays the waiting ones;
- a Battle Pass quest gives its reward and, with the pass bought, its key; quests on certain maps count only there;
- the free refresh swaps a daily quest it cannot do; Promerium is loaded into the laser for a quest that asks for it;
- the brain flies out for a quest it can do: the right map, the right alien; an asked gate comes first;
- old saves (play-time counters) keep their level and their finished quests.
No real save (temporary folder). Usage: python -I test_bot_passes.py
"""
import os, random, sys, tempfile, types

os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
os.environ.setdefault('OO_LOG_DIR', tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import battle_pass as BP                   # noqa: E402
import season as SE                        # noqa: E402
from bot import abstract_sim as S          # noqa: E402
from bot import brain as B                 # noqa: E402
from bot import catalog as K               # noqa: E402
from bot import galaxy_gates as GT         # noqa: E402
from bot import lab as LB                  # noqa: E402
from bot import passes as P                # noqa: E402
from bot import personality as PS          # noqa: E402
from bot import weapons as WP              # noqa: E402
from bot.goals import quest as Q           # noqa: E402
from bot.state import Bot                  # noqa: E402

NOW = 1790000000.0                         # a fixed day: the same lists on every run
PASS = [None]
P.active_pass = lambda: PASS[0]


def pilot(level=14, **traits):
    b = Bot(dict(no=1, name='pass', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
    b.k['level'] = level
    b.k['gear'].update(ship='ship_goliath', laser={'equipment_weapon_laser_lf-3': 15}, shield={'equipment_generator_shield_sg3n-b02': 15})
    b.k['personality']['traits'].update(dict(ambition=0.5, frugality=0.5), **traits)
    b.loadout_changed()
    b.hour = lambda: NOW
    b.permission = {}
    P.season(b, NOW)
    return b


def only(b, daily=(), weekly=()):
    """These quests are the lists (each test checks its own)."""
    st = b.k['season']
    st.update(daily=list(daily), weekly=list(weekly))
    b._pass_index = b._pass_wish = None
    return st


def find(kind, qtype=SE.DAILY, gold=False, matches=None):
    """A quest with a single condition of this type."""
    for q in SE.pool(qtype, gold):
        c = P._conditions('season', q, {})
        if c[0]['type'] == kind and (matches is None or c[0]['matches'] == matches):
            return q, c[0]
    raise AssertionError((kind, qtype, gold, matches))


def measured(b, dt=0):
    b._pass_time = -1e18
    P.tick(b, dt)


def lists():
    b = pilot()
    st = b.k['season']
    period = SE.season_id(NOW)
    assert st['daily'] == SE.pick(SE.DAILY, '%s|%s' % (period, SE.day_id(NOW)), SE.DAILY_N)
    assert st['weekly'] == SE.pick(SE.WEEKLY, '%s|%s' % (period, SE.week_id(NOW)), SE.WEEKLY_N)
    old, week = list(st['daily']), list(st['weekly'])
    st['done'], st['values'] = [old[0], week[0]], {str(old[1]): {'1': 5}}
    P.season(b, NOW + 86400)
    assert st['daily'] != old and (SE.week_id(NOW) != SE.week_id(NOW + 86400) or st['done'] == [week[0]]) and not st['values']
    P.season(b, NOW)                                      # a clock set back does not draw again
    assert st['day'] == SE.day_id(NOW + 86400)
    print("the player's daily and weekly lists: ok")


def play_time():
    b = pilot()
    q, c = find(20, matches=['1', '0'])
    st = only(b, [q])
    for _ in range(600):
        P.tick(b, 60)                                     # ten hours in the hangar
    assert q not in st['done'] and not st['values'].get(str(q))
    b.k['stock'] = {WP.LCB: c['targetValue'] + 50}
    WP.spend(b, WP.LCB, c['targetValue'] - 1)
    measured(b)
    assert q not in st['done']
    before = b.k['stats'].get('season_quest', 0)
    WP.spend(b, WP.LCB, 1)
    measured(b)
    assert q in st['done'] and st['points'] >= SE.points_of(q) and b.k['stats']['season_quest'] == before + 1
    print('play time alone does not do an ammo quest, the shots do: ok')

    t, c = find(1)
    st = only(b, [t])
    b._pass_notes = None
    b.__dict__.pop('_pass_notes')
    for _ in range(int(c['targetValue'] / 1000 / 7) + 2):
        P.tick(b, 7)                                      # parts of a minute add up
    measured(b)
    assert t in st['done']
    print('the play time quest counts every second: ok')


def kills():
    b = pilot(ambition=0.5)
    q = SE.pool(SE.DAILY, True)[0]                        # a Gold quest: one of three alien kinds
    c = P._conditions('season', q, {})[1]
    tip = Q.npc_types(c['matches'][0])[0]
    st = only(b, [q])
    y = types.SimpleNamespace()
    from bot.manager import Manager
    Manager.npc_killed(y, b, tip, c['targetValue'])
    measured(b)
    assert q in st['done'] and st['points'] == 0          # done, but the Gold Pass is missing
    b.k['personality']['traits'].update(ambition=0.95, frugality=0.1)
    b.k['uridium'] = 2000000
    measured(b)
    assert st['gold'] and b.k['uridium'] == 1600000 and st['points'] == SE.points_of(q), (st, b.k['uridium'])
    print('a Gold quest pays with the Gold Pass, also when it is bought later: ok')

    st['points'] = 0
    st['level'] = st['gold_level'] = 0
    stock = dict(b.k['stock'])
    P.points(b, st, SE.threshold(12))
    assert st['level'] == st['gold_level'] == 12 and b.k['stats']['season_level'] >= 12 and b.k['stock'] != stock
    assert not any(l.startswith(('package_seasonpass', 'captain_')) for l in b.k['stock']), b.k['stock']
    stock = dict(b.k['stock'])
    P.points(b, st, 0)
    assert b.k['stock'] == stock                          # a level pays once
    print('levels give the rewards of the free and the Gold track once: ok')


def battle():
    PASS[0] = 'halloween'
    try:
        b = pilot(ambition=0.5)
        measured(b)
        p, st = BP.PASSES['halloween'], b.k['pass']
        q = next(q for q in p['quests'] if P._conditions('pass', q, st)[0]['type'] == 6 and p['rewards'].get(q, {}).get('key')
                 and not P._conditions('pass', q, st)[0]['subConditions'] and Q.npc_types(P._conditions('pass', q, st)[0]['matches'][0]))
        c = P._conditions('pass', q, st)[0]
        for _ in range(3):
            P.tick(b, 3600)
        assert q not in st['done']
        P.killed(b, Q.npc_types(c['matches'][0])[0], c['targetValue'])
        measured(b)
        assert q in st['done'] and b.k['stock'].get(P.KEY, 0) == 0 and not st['purchased']
        b.k['personality']['traits'].update(ambition=0.65, frugality=0.1)
        b.k['uridium'] = 1000000
        spent = []
        old, P.exchange = P.exchange, lambda *a: spent.append(1)
        try:
            measured(b)
        finally:
            P.exchange = old
        assert st['purchased'] and b.k['stock'][P.KEY] >= p['rewards'][q]['key'] and spent
        print('Battle Pass: the kills finish the quest, the keys come with the pass: ok')

        PASS[0] = 'galactic_strife'                       # another event: its own pass, its quests count on 4-1..4-4 only
        measured(b)
        st = b.k['pass']
        assert st['period'] == 'galactic_strife' and st['done'] == []
        q = next(q for q in BP.PASSES['galactic_strife']['quests'] if P._conditions('pass', q, st)[0]['type'] == 12)
        c = P._conditions('pass', q, st)[0]
        P.note(b, 'distance', c['targetValue'], game_map=1)
        measured(b)
        assert q not in st['done'] and not st['values'].get(str(q))
        P.note(b, 'distance', c['targetValue'], game_map=16)
        measured(b)
        assert q in st['done']
        print('a quest on certain maps counts only there: ok')

        w = None
        b._pass_wish = None
        w = P.wish(b)
        assert w and w['quest'][0] == 'pass' and set(w['maps']) <= {13, 14, 15, 16}, w
        print('the event map draws it: ok')
    finally:
        PASS[0] = None


def hangar():
    b = pilot()
    q, c = find(72, matches=['LASER', 'PROMERIUM'])
    st = only(b, [q])
    st['refreshed'] = st['day']
    b.k['cargo'] = {str(LB.PROMERIUM): c['targetValue'] - 1}
    P.chores(b)
    assert not LB.lab_data(b)                             # not enough for the quest: it waits
    b.k['cargo'] = {str(LB.PROMERIUM): 3 * c['targetValue'] + 5}
    P.chores(b)
    P.chores(b)                                           # the next decision, before the load is measured: not a second time
    measured(b)
    assert q in st['done'] and b.k['cargo'][str(LB.PROMERIUM)] == 2 * c['targetValue'] + 5 and LB.lab_data(b)[str(LB.LASER)][0] == LB.PROMERIUM
    print('Promerium goes into the laser for the quest: ok')

    hard = q                                              # no ore this time: it cannot do this one
    st = only(b, [hard])
    st['done'] = []
    b.k['cargo'], st['refreshed'] = {}, ''
    P.chores(b)
    assert st['daily'] != [hard] and st['refreshed'] == st['day']
    now = list(st['daily'])
    st['daily'] = [hard]
    P.chores(b)
    assert st['daily'] == [hard] and now                  # one free refresh a day
    print('the free refresh swaps a quest it cannot do: ok')


def brain():
    b = pilot(ambition=0.9, frugality=0.9)
    b.k['season']['gold'] = True
    q = 703011                                            # 25 of one kind (1-2, 2-2, 3-2), 5 or 3 of harder ones
    st = only(b, [q])
    w = P.wish(b)
    assert w and w['quest'] == ('season', q), w
    goal = B.GOALS['pass']
    ctx = B.Context(b, None, NOW)
    assert goal.eligible(b, ctx) and goal.points(b, ctx) > 0
    b.target, b.plan = goal, {}
    goal.start(b, ctx)
    m, tip = b.plan['map'], b.plan['tip']
    wanted = {t for c in P._conditions('season', q, st) for i in c['matches'] for t in Q.npc_types(i)}
    assert tip in wanted and any(v['tip'] == tip for v, _ in K.map_npcs(m)), b.plan
    assert b.game_map == m or b.en_route and b.en_route[-1] == m
    while b.en_route:
        S.jump_to(b, b.en_route.pop(0), None)
    b.k['stock'][WP.LCB] = 10 ** 7
    for _ in range(720):                                  # an hour there at most (dead bots wait in Manager.bot_tick)
        if goal.finished(b, ctx):
            break
        # Manager.npc_killed is the hook of both simulations
        y = types.SimpleNamespace(npc_killed=lambda bot, tip, n=1: P.killed(bot, tip, n), speed=lambda bot: 1.0, on_map={}, now=NOW,
                                  mode='normal', bot_died=lambda *a: None, map_changed=lambda *a: None, setting=lambda n, v=None: v)
        goal.abstract(b, 5.0, y)
        measured(b)
    assert q in st['done'] and goal.finished(b, ctx), (st, b.plan, b.game_map)
    print('it flies out for a quest, hunts the right alien and stops when it is done: ok')

    weak = pilot(level=1)
    weak.k['gear'].update(laser={'equipment_weapon_laser_lf-1': 1}, shield={}, ship='ship_phoenix')
    weak.loadout_changed()
    weak.k['season']['gold'] = True
    only(weak, [703051])                                  # Black Light aliens
    assert P.wish(weak) is None and not goal.eligible(weak, B.Context(weak, None, NOW))
    print('a quest beyond its strength is not chased: ok')

    q, c = find(80, SE.WEEKLY)
    only(b, [], [q])
    asked = P.wanted_gates(b)
    assert {'beta', 'delta', 'kappa'} <= asked
    GT.state(b)['built'] = ['alpha', 'beta']
    est, GT.estimate = GT.estimate, lambda bot, k: (100, 0)
    try:
        assert GT.can_run(b) == 'beta'
        assert GT.target_gate(b) in asked
    finally:
        GT.estimate = est
    done = P.happened
    GT.grant_reward(b, 'beta')
    measured(b)
    assert done and (q in b.k['season']['done'] or b.k['season']['values'][str(q)][str(c['id'])] == 1)
    print('the gate a quest asks for comes first and counts: ok')


def old_saves():
    b = pilot()
    b.k['season'] = {'period': SE.season_id(NOW), 'points': 7.5, 'level': 5}
    b.k['pass'] = {'period': 'halloween', 'done': 3, 'purchased': True, 'duration': 100.0, 'exchange': {}}
    b._pass_index = None
    PASS[0] = 'halloween'
    try:
        measured(b)
    finally:
        PASS[0] = None
    st = b.k['season']
    assert st['level'] == 5 and st['points'] >= SE.threshold(5) + 7 and st['daily'], st
    assert b.k['pass']['done'][:3] == list(BP.PASSES['halloween']['rewards'])[:3] and b.k['pass']['purchased'], b.k['pass']
    b.k['season'] = {'period': '2020-02', 'points': 7.5, 'level': 5}
    measured(b)
    assert b.k['season']['level'] == 0
    b.permission = {'event': False}
    b.k.pop('season')
    measured(b, 60)
    assert 'season' not in b.k                            # events switched off for this pack
    b.permission, b._past = {}, True
    P.killed(b, '84', 5)
    assert not b.__dict__.get('_pass_notes')              # a new pack's simulated history
    print('old saves, events off, simulated past: ok')


def main():
    random.seed(3)
    lists()
    play_time()
    kills()
    battle()
    hangar()
    brain()
    old_saves()
    print('OK: bot passes')


if __name__ == '__main__':
    main()
