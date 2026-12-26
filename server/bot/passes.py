"""Season Pass and Battle Pass: bots do the player's own quests (data/tickets.json; season.py, battle_pass.py), not a share of play time.

  quests     the same lists as the player's: the day's and the week's draw (season.pick, the Gold ones too), the season's quests and, while an
             event with a pass is on, all of its pass quests
  progress   what the bot really does is noted where it happens (note: kills, ammo, loot, cargo boxes, gates, lab loads, Assembly ...) and
             measured every half minute by the player's rules (quest_tracker.measure, battle_pass.measure). Notes come from the world's and
             the bots' threads; only the bots' thread touches the quests (tick)
  Season     points -> levels -> the free track's rewards; Gold quests pay only with the Gold Pass, as for the player. A rich and ambitious bot
             buys it (400,000 U): its waiting points and the Gold track up to its level come at once
  Battle     each finished quest gives its reward, with the pass bought (200,000 U) keys too; the keys are spent in the exchange table on the
             reward with the best value / key ratio (within its limit)
  brain      wish(): the open quest that is quickest to finish by flying somewhere on purpose (goals/pass_quest.py); wanted_gates(): gates a
             quest asks for; chores(): the quests done in a hangar (load Promerium into the laser, drop mines); the free daily refresh goes to
             a quest the bot cannot do
State (saved): bot.k['season'] = {period, points (total), level, gold, gold_level, day, week, daily, weekly, values {quest: {condition: value}}, done,
refreshed}, bot.k['pass'] = {period, year, values, done [quest], purchased, exchange {reward: count}}.
"""
import contextlib, time

import battle_pass as BP
import event_calendar as CAL
import quest_tracker as QT
import season as SE
from quest import conditions, evaluate

from . import catalog as K

PASS_PRICE = 200000
KEY = BP.KEY
FLYING = 0.5                     # adaptation: the share of play time a bot's ship is moving (abstract bots have no real path to measure)
MAX_HOURS = 6.0                  # behaviour: a quest that takes longer than this is not chased, it fills up on the side
MEASURE_SEC = 30.0               # the notes add up this long before they are measured (big packs: thousands of bots)
WISH_SEC = 240.0                 # the wished quest is looked up again after this long
HUNT_SHARE = 0.35                # share of the time a hunting ship really fires (as weapons.hourly_ammo)
MINES_PER_CHORE = 5
# condition type -> the notes that can move it (quest_tracker.measure)
KINDS = {1: ('minute', 'login'), 3: ('minute',), 6: ('kill',), 7: ('damage', 'damage_taken'), 9: ('damage_taken',), 12: ('distance',), 13: ('distance',),
         20: ('ammo',), 22: ('ammo',), 27: ('kill',), 29: ('damage',), 30: ('damage_player',), 51: ('cargo',), 52: ('sell',), 55: ('bonus',),
         67: ('loot',), 72: ('ore_update',), 80: ('gate',), 85: ('assembly_collect',), 87: ('objective',), 89: ('spend', 'ammo'),
         95: ('sp_quest',), 96: ('login',)}
AMOUNT = {'damage': 'count', 'damage_taken': 'count', 'damage_player': 'count', 'distance': 'count', 'ammo': 'count', 'spend': 'count',
          'assembly_collect': 'count', 'loot': 'amount', 'ore_update': 'amount', 'sell': 'amount'}      # the others count one per event
KILL, DAMAGE, KILL_ANY = 6, 29, 27
_CONDITIONS = {}


# ------------------------------------------------------------------------------------------------------------ notes
def note(bot, kind, n=1, game_map=None, **kw):
    """Something a pass quest may count happened (n times, or n of it). Not in the simulated past of a new pack (Manager.jumpstart)."""
    if n <= 0 or bot.__dict__.get('_past'):
        return
    key = kind, int(game_map or bot.game_map), tuple(sorted(kw.items()))
    d = bot.__dict__.setdefault('_pass_notes', {})
    d[key] = d.get(key, 0) + n


def killed(bot, tip, n=1):
    """n aliens of this kind: the kill, its HP as damage dealt and what it dealt back while it lived (a hit is not measured one by one)."""
    v = K.npc_value(tip)
    if not v or bot.__dict__.get('_past'):
        return
    uid = str(v['uid'])
    note(bot, 'kill', n, npc=uid)
    note(bot, 'damage', v['ehp'] * n, npc=uid)
    d = bot.value()
    note(bot, 'damage_taken', min(v['dps'] * v['ehp'] / max(1.0, d['dps']), d['ehp']) * n)


def tick(bot, dt):
    """Every abstract step of an online bot: play time and distance; every MEASURE_SEC the noted events move the quests."""
    if not bot.permission.get('event', True):
        bot.__dict__.pop('_pass_notes', None)
        return
    note(bot, 'minute', dt / 60.0)
    if bot.target is None or bot.target.name != 'resting':
        note(bot, 'distance', bot.value()['speed'] * dt * FLYING)
    now = bot.hour()
    if 0 <= now - bot.__dict__.get('_pass_time', -1e18) < MEASURE_SEC:
        return
    bot._pass_time = now
    season(bot, now)
    battle(bot, now)
    notes = bot.__dict__.pop('_pass_notes', None) or {}
    for (kind, game_map, kw), n in list(notes.items()):   # a world thread may still be adding its last one
        whole = int(n + 1e-9)
        if n - whole > 1e-9 and kind not in AMOUNT:       # a part of a minute or of a box waits for the rest
            note(bot, kind, n - whole, game_map, **dict(kw))
        if whole:
            happened(bot, kind, whole, game_map, **dict(kw))


class _Pilot:
    """What quest_tracker.advance needs of a profile."""
    lock = contextlib.nullcontext()

    def __init__(self, bot):
        self.d, self.dirty = {'pilot': {'level': bot.level}}, False


def _root(which, qid, st):
    q = SE.MISSIONS[qid]['definition'] if which == 'season' else BP.PASSES[st['period']]['quests'][qid]
    return q['rootCase']


def _conditions(which, qid, st):
    key = which, st['period'] if which == 'pass' else '', qid
    if key not in _CONDITIONS:
        _CONDITIONS[key] = list(conditions(_root(which, qid, st)))
    return _CONDITIONS[key]


def quests(bot):
    """The unfinished pass quests [(pass, state, quest)]."""
    out = []
    st = bot.k.get('season') or {}
    if st.get('day'):
        out += [('season', st, q) for q in st['daily'] + st['weekly'] + SE.pool(SE.SEASON, False) if q in SE.MISSIONS and q not in st['done']]
    st = bot.k.get('pass') or {}
    if bot.__dict__.get('_pass_on') and isinstance(st.get('done'), list):
        out += [('pass', st, q) for q in BP.PASSES[st['period']]['quests'] if q not in st['done']]
    return out


def _by_kind(bot):
    """note kind -> the unfinished quests it can move (kept until a quest is finished, the lists change or a pass starts)."""
    s, p = bot.k.get('season') or {}, bot.k.get('pass') or {}
    key = (s.get('period'), s.get('day'), s.get('week'), s.get('refreshed'), len(s.get('done') or ()), bot.__dict__.get('_pass_on'),
           len(p['done']) if isinstance(p.get('done'), list) else 0)
    kept = bot.__dict__.get('_pass_index')
    if kept is None or kept[0] != key:
        out = {}
        for which, st, q in quests(bot):
            for kind in {k for c in _conditions(which, q, st) for k in KINDS.get(c['type'], ())}:
                out.setdefault(kind, []).append((which, st, q))
        kept = bot._pass_index = key, out
    return kept[1]


def happened(bot, kind, n=1, game_map=None, **kw):
    """One kind of event moves the quests that count it; the finished ones pay and may move others ("finish 200 daily quests")."""
    if kind in AMOUNT:
        kw, times = dict(kw, **{AMOUNT[kind]: n}), 1
    else:
        times = n
    done = []
    for which, st, q in list(_by_kind(bot).get(kind, ())):
        rule = BP.measure if which == 'pass' else QT.measure

        def measure(c, kind, kw, game_map):
            v = rule(c, kind, kw, game_map)
            return v if isinstance(v, tuple) else v * times
        if not any(measure(c, kind, kw, game_map) for c in _conditions(which, q, st)):
            continue
        vals = st['values'].setdefault(str(q), {})
        if QT.advance(_Pilot(bot), _root(which, q, st), vals, kind, kw, game_map, notify=False, fn=measure)[1]:
            done.append((which, st, q))
    for which, st, q in done:
        if q in st['done']:
            continue
        st['done'].append(q)
        st['values'].pop(str(q), None)
        if which == 'season':
            bot.ist('season_quest')
            if st['gold'] or not SE.MISSIONS[q]['gold']:
                points(bot, st, SE.points_of(q))
            happened(bot, 'sp_quest', 1, game_map, category=QT.SP_CATEGORY[SE.MISSIONS[q]['type']])
        else:
            bot.ist('pass_quest')
            reward(bot, st, q)
            happened(bot, 'objective', 1, game_map)
        if (bot.plan or {}).get('pass_quest') == (which, q):
            bot.plan['finished'] = True


# ------------------------------------------------------------------------------------------------------------ Season Pass
def season(bot, now):
    """The running season's state: a new season, the day's and the week's quests, the Gold Pass."""
    st = bot.k.setdefault('season', {})
    period = SE.season_id(now)
    if st.get('period') != period:
        st.clear()
        st.update(period=period, points=0, level=0)
    if 'values' not in st:                                # new, or an old save: points were the rest above the level (a play-time counter)
        st.update(points=int(SE.threshold(st.get('level', 0)) + st.get('points', 0)) if st.get('level') else int(st.get('points', 0)),
                  gold=False, gold_level=0, day='', week='', daily=[], weekly=[], values={}, done=[], refreshed='')
    day, week = SE.day_id(now), SE.week_id(now)
    if day > st['day']:
        _new_list(st, 'daily', SE.pick(SE.DAILY, '%s|%s' % (period, day), SE.DAILY_N))
        st['day'] = day
    if week > st['week']:
        _new_list(st, 'weekly', SE.pick(SE.WEEKLY, '%s|%s' % (period, week), SE.WEEKLY_N))
        st['week'] = week
    price = (K.price(SE.GOLD_ITEM) or ('U', 0))[1]
    if not st['gold'] and price and bot.level >= 12 and bot.o('ambition') > 0.7 \
            and bot.k['uridium'] > price * (2 + bot.o('frugality')) and bot.pay('U', price * bot.game_settings.multiplier('shop_price')):
        st['gold'] = True
        bot.ist('gold_pass')
        points(bot, st, sum(SE.points_of(q) for q in st['done'] if q in SE.MISSIONS and SE.MISSIONS[q]['gold']))
    return st


def _new_list(st, name, new):
    for q in st[name]:
        st['values'].pop(str(q), None)
    st['done'] = [q for q in st['done'] if q not in st[name]]
    st[name] = new


def points(bot, st, n):
    """Points -> levels and the rewards of the tracks it has."""
    st['points'] += int(round(n * bot.game_settings.multiplier('season_points')))
    level = SE.level_of(st['points'])
    if level > st['level']:
        bot.ist('season_level', level - st['level'])
    for track, key, has in (('free', 'level', True), ('gold', 'gold_level', st['gold'])):
        for lv, loot, count in SE.S['reward'][track] if has else ():
            if st[key] < lv <= level:
                _give(bot, loot, count)
        if has:
            st[key] = max(st[key], level)


def _give(bot, loot, n):
    from . import loot as LT
    if loot.startswith('captain_'):
        return                                           # N.O.V.A. captains: bots have no roster
    for l, k in SE.reserve(loot, n) or [(loot, n)]:       # a Season Pass reserve is opened at once
        LT.give(bot, l, k)


def refresh(bot, st):
    """The day's free refresh: another quest for a daily one it cannot do."""
    if st['refreshed'] == st['day']:
        return
    for i, q in enumerate(st['daily']):
        if q in st['done'] or SE.MISSIONS[q]['gold'] and not st['gold'] or possible(bot, 'season', st, q):
            continue
        others = [x for x in SE.pool(SE.DAILY, SE.MISSIONS[q]['gold']) if x not in st['daily']]
        if others:
            st['daily'][i] = bot.r.choice(others)
            st['values'].pop(str(q), None)
            st['refreshed'] = st['day']
        return


# ------------------------------------------------------------------------------------------------------------ Battle Pass
def active_pass():
    """The event of the pass currently running (the active event that has a pass) or None."""
    from . import events as EV
    active = EV._refresh()['active']
    return next((k for k in BP.PASSES if k in active), None)


def battle(bot, now):
    """The running event's pass: its state, buying it, spending the keys."""
    from . import loot as LT
    k = bot._pass_on = active_pass()
    if not k:
        return None
    st = bot.k.setdefault('pass', {})
    span = CAL.period(k, now)
    year = time.localtime(span[0] if span else now).tm_year
    if st.get('period') != k or st.get('year', year) != year:
        st.clear()
        st.update(period=k, purchased=False, exchange={}, done=0)
    st['year'] = year
    p = BP.PASSES[k]
    if not isinstance(st['done'], list):                  # an old save counted quests by play time: that many are done
        st['done'] = list(p['rewards'])[:st['done']]
        st.pop('duration', None)
    st.setdefault('values', {})
    if not st['purchased'] and not p.get('keyless') and bot.level >= 12 and bot.o('ambition') > 0.6 \
            and bot.k['uridium'] > PASS_PRICE * (2 + bot.o('frugality')) and bot.pay('U', PASS_PRICE * bot.game_settings.multiplier('shop_price')):
        st['purchased'] = True
        bot.ist('battle_pass')
        stock = LT.stock(bot)                             # the keys of the quests finished up to that moment
        stock[KEY] = stock.get(KEY, 0) + sum(p['rewards'].get(q, {}).get('key', 0) for q in st['done'])
    exchange(bot, st)
    return st


def reward(bot, st, q):
    from . import loot as LT
    o = BP.PASSES[st['period']]['rewards'].get(q) or {}
    for loot, n in o.get('reward', []):
        LT.give(bot, loot, n)
    if st['purchased']:
        stock = LT.stock(bot)
        stock[KEY] = stock.get(KEY, 0) + o.get('key', 0)


def exchange(bot, st):
    """Spends Battle Pass keys in the exchange table on the reward with the best value / key ratio (within its limit)."""
    from . import loot as LT
    stock = LT.stock(bot)
    table = BP.PASSES.get(st['period'], {}).get('key_exchange') or BP.B['key_exchange']
    while stock.get(KEY, 0) > 0:
        eligible = [r for r in table if r['cost'] <= stock[KEY] and st['exchange'].get(r['exchangeReward'], 0) < r.get('limit', 99)]
        if not eligible:
            return
        r = max(eligible, key=lambda r: sum(LT.value(l['lootId'], l['amount']) for l in r['listOfloot']) / max(1, r['cost']))
        stock[KEY] -= r['cost']
        note(bot, 'spend', r['cost'], loot=KEY)
        st['exchange'][r['exchangeReward']] = st['exchange'].get(r['exchangeReward'], 0) + 1
        for l in r['listOfloot']:
            LT.give(bot, l['lootId'], l['amount'])
        bot.ist('pass_exchange')


# ------------------------------------------------------------------------------------------------------------ brain
def _open(which, st, q):
    """The conditions that can still move [(condition, what is left)]."""
    vals = st['values'].get(str(q), {})
    flags = evaluate(_root(which, q, st), vals)[0]
    return [(c, c['targetValue'] - vals.get(str(c['id']), 0)) for c in _conditions(which, q, st) if flags[c['id']][0]]


def _maps(bot, y):
    """The maps a quest may send it to: those it can enter, without the ones it keeps dying on."""
    from . import playstyle as PL
    foreign = y.setting('foreign_map', True) if y is not None else True
    return [m for m in K.MAPS if K.can_enter(m, bot.company, bot.level) and not PL.avoided(bot, m, bot.hour())
            and (foreign or K.H.company(m) in (None, 0, bot.company))]


def _aliens(bot, maps):
    """The aliens it is strong enough for: alien -> {map: kills an hour when it hunts just those}."""
    from . import events as EV
    d = bot.value()
    out = {}
    for m in maps:
        for tip, n in K.evaluate_map(m, d['dps'], d['ehp'], 0.6)['kills'].items():
            out.setdefault(tip, {})[m] = n * 1.6                              # as abstract_sim.farm counts a chased kind
        for tip in EV.event_types(bot, m):
            v = K.npc_value(tip)
            out.setdefault(tip, {})[m] = 3600.0 / (v['ehp'] / max(1.0, d['dps']) + K.SEARCH_SEC * 3)
    return out


def _way_to(bot, c, left, maps, aliens):
    """How to move a condition on purpose -> (hours, [maps], [aliens]) or None: nothing to fly to for it."""
    from .goals import quest as Q
    on = [s for s in c.get('subConditions', []) if s['type'] == QT.ON_MAP]
    if on:
        listed = {str(m) for m in on[0]['matches']}
        maps = [m for m in maps if str(m) in listed]
    if not maps or not QT.during_event(c):
        return None
    d, t = bot.value(), c['type']
    if t in (KILL, KILL_ANY, DAMAGE):
        ids = QT.counted([str(x) for x in c['matches']]) if t == DAMAGE else c['matches']
        types = [tip for i in ids for tip in Q.npc_types(i)]
        if types:
            rate = {}
            for tip in types:
                for m, n in aliens.get(tip, {}).items():
                    if m in maps:
                        rate[m] = max(rate.get(m, 0.0), n * (K.npc_value(tip)['ehp'] if t == DAMAGE else 1))
            best = max(rate.values(), default=0.0)
            return (left / best, [m for m, r in rate.items() if r >= 0.4 * best], types) if best > 0 else None
        if not on:
            return None                                  # any alien anywhere: comes by itself
        return left / max(1.0, d['dps'] * 3600 * HUNT_SHARE), maps, []
    if not on:
        return None
    hours = {1: lambda: left / 3.6e6, 3: lambda: left / 3.6e6, 12: lambda: left / (d['speed'] * 3600 * FLYING), 13: lambda: left / (d['speed'] * 3600 * FLYING),
             7: lambda: left / (d['ehp'] * 4.0), 9: lambda: left / (d['ehp'] * 4.0), 30: lambda: left / (d['dps'] * 3600 * 0.05)}.get(t)
    return (hours(), maps, []) if hours and d['dps'] > 0 else None


def wish(bot, y=None):
    """The open pass quest worth flying out for: the most for the hours it still takes -> {quest, maps, types, hours, score} or None."""
    now = bot.hour()
    kept = bot.__dict__.get('_pass_wish')
    if kept is not None and 0 <= now - kept[0] < WISH_SEC and (kept[1] is None or kept[1]['quest'] in {(w, q) for w, _, q in quests(bot)}):
        return kept[1]
    best = maps = None
    for which, st, q in quests(bot):
        m = SE.MISSIONS[q] if which == 'season' else None
        if m and m['gold'] and not st['gold']:
            continue
        if maps is None:
            maps = _maps(bot, y)
            aliens = _aliens(bot, maps)
        ways = [w for w in (_way_to(bot, c, left, maps, aliens) for c, left in _open(which, st, q)) if w]
        if not ways:
            continue
        hours, on, types = min(ways, key=lambda w: w[0])
        value = SE.points_of(q) / 30.0 if m else 1.0      # a Battle Pass quest is worth a good daily one
        score = value / (0.25 + hours)
        if hours <= MAX_HOURS and (best is None or score > best['score']):
            best = dict(quest=(which, q), maps=on, types=types, hours=hours, score=score)
    bot._pass_wish = now, best
    return best


def possible(bot, which, st, q):
    """Can it do this quest at all (one way through it is enough)."""
    p = bot.permission.get
    for c, left in _open(which, st, q):
        t, m = c['type'], c['matches']
        if t == KILL:
            ok = _way_to(bot, c, left, *_reach(bot)) is not None
        elif t == 72:
            ok = p('lab', True) and (m[0] != 'ROCKET' or p('rocket', True)) and _ore(bot, m[1]) >= left
        elif t in (20, 22) and m and m[0] in ('2', '3'):
            ok = p({'2': 'rocket', '3': 'mine'}[m[0]], True)
        elif t == 51:
            ok = p('cargo', True)
        elif t == 89:
            from . import weapons as WP
            ok = any(WP.stock(bot).get(l, 0) >= left for l in m)
        else:
            ok = True
        if ok:
            return True
    return False


def _reach(bot):
    maps = _maps(bot, None)
    return maps, _aliens(bot, maps)


def wanted_gates(bot):
    """The Galaxy Gates an open quest of the week asks for (galaxy_gates.GATES keys); the season's own "13 gates" takes nearly any, in any order."""
    out = set()
    for which, st, q in _by_kind(bot).get('gate', ()) if bot.k.get('season') or bot.k.get('pass') else ():
        if which == 'season' and (SE.MISSIONS[q]['type'] == SE.SEASON or SE.MISSIONS[q]['gold'] and not st['gold']):
            continue
        for c, _ in _open(which, st, q):
            out |= {n.lower() for n in QT.counted([str(x) for x in c['matches']])}
    return out


def _ore(bot, name):
    """How much of a refined ore it has or could refine from its cargo (Seprom comes from the Skylab only)."""
    from . import lab as LB
    index = _ORE[name]
    have = bot.k.get('cargo', {})
    n = have.get(str(index), 0)
    recipe = LB.RECIPES.get(index)
    return n + (min(have.get(str(t), 0) // g for t, g in recipe.items()) if recipe and name == 'PROMERIUM' else 0)


_ORE = {k.rsplit('_', 1)[1].upper(): i for i, k in QT.ORE_LOOT.items()}


def chores(bot):
    """At decision time: what a player does for a quest between two flights."""
    if not bot.permission.get('event', True) or not (bot.k.get('season') or {}).get('day'):
        return
    from . import lab as LB, weapons as WP
    refresh(bot, bot.k['season'])
    waits = any(k[0] == 'ore_update' for k in list(bot.__dict__.get('_pass_notes') or ()))       # just loaded, not measured yet (tick)
    for which, st, q in list(_by_kind(bot).get('ore_update', ())) if bot.permission.get('lab', True) and not waits else ():
        if which == 'season' and SE.MISSIONS[q]['gold'] and not st['gold']:
            continue
        for c, left in _open(which, st, q):
            part = {'LASER': LB.LASER, 'ROCKET': LB.ROCKET}.get(c['matches'][0])
            ore = _ORE.get(c['matches'][1])
            loaded = LB.lab_data(bot).get(str(part))
            if part is None or c['type'] != 72 or _ore(bot, c['matches'][1]) < left or loaded and int(loaded[0]) > ore:
                continue                                  # not enough yet, or it would wipe a better ore off the weapon
            have = bot.k.get('cargo', {}).get(str(ore), 0)
            if have < left:
                LB.refine(bot, ore, left - have)
            LB.load(bot, part, ore, left)                 # noted there
            break                                         # one of the quest's ores is enough
    if bot.permission.get('mine', True) and any(c['type'] in (20, 22) and c['matches'][:1] == ['3'] for w, s, q in _by_kind(bot).get('ammo', ())
                                                for c, _ in _open(w, s, q)):
        mine = WP.pick_mine(bot)                          # lays a few on the aliens it hunts; the rest stays for a chase
        if mine and bot.game_map in K.MAPS and WP.stock(bot)[mine] > MINES_PER_CHORE:
            WP.spend(bot, mine, bot.r.randint(1, MINES_PER_CHORE))
