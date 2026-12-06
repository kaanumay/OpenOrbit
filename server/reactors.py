"""Reactors of Dark Dominion (user request 2026-11-23: "add the reactors from DD to OpenOrbit, with all the mechanics").

A reactor is the pilot's own base that he places on a map (Dark Dominion /wiki/reactor and /wiki/techfactory; DarkDominionOffline
server/reactors.py): XENO-R01 / SEP-R01 / OSM-R01 produce Xenomit / Seprom / Osmium (the game's own ores) while placed - also while the
pilot is offline - up to their cargo: the level's base plus the cargo generators GEM-XI / GEM-AC / GEM-ACC / GEM-AC+ in 5 cargo slots.
Levels 1-20 are the wiki table (hitpoints, shield, damage, production per minute, cargo, repair and upgrade uridium, the "Reactor Overall"
research the next level needs). Six research lines (Dark Dominion data/h5/research.json, a level costs ore and time and needs a pilot level):
Reactor Overall (the upgrade gate), reactor damage / hitpoints / shields (+%), Ship Reactor Shields (less reactor damage to the ship),
Damage to Reactors (more damage from the ship to reactors).
Bought by order (ore cost and delivery hours; the panel's Crafting and waiting times > Reactors) or at once (reactors for uridium,
cargo generators for credits; Dark Dominion's shop of 2026-11-20). A spare cargo generator sells for its Dark Dominion value.
Placing, collecting and the fight on the map: reactor_world.py. The window: the plugin's ReactorWindow.cs through panel_channel.py
(GET /reactors, POST /reactor/action). Numbers and texts: data/reactors.json.

State: profile['reactors'] = {'types': {t: {owned, level, active, destroyed, map, x, y, hp, shield, stored, since, slots[5], placed_at,
collected_at}}, 'gems': {key: count}, 'orders': [{id, kind, key, ready}], 'research': {line: level}, 'running': {line, level, ready} | None,
'log': [{pilot, type, reactor, amount, time}]}. hp / shield None = full.
"""
import time

import game_data as DATA
import inventory as INV
import settings as SET

D = DATA.load('reactors.json')
TYPES = D['types']
LEVELS = D['levels']
MAX_LEVEL = len(LEVELS)
GEMS = D['gems']
SLOTS = int(D['slots'])
RESEARCH = D['research']
ALLOWED = set(D['allowed_maps'])
TEXTS = D['texts']
KEY = 'reactors'
ORES = ('resource_ore_promerium', 'resource_ore_xenomit', 'resource_ore_seprom', 'resource_ore_osmium')
PLACE_COOLDOWN = float(D['place']['cooldown_sec'])
COLLECT_COOLDOWN = float(D['collect_cooldown_sec'])


# ---------------------------------------------------------------- texts
def lang_of(shop):
    """The client's language for the window and the messages: one of the panel's eight (data texts, 2026-12-06; Russian and English
    before), English otherwise."""
    s = str(getattr(shop, 'lang', '') or '').lower()[:2]
    return s if s in TEXTS else 'en'


def loc(d, lang):
    """A {lang: text} name in the language, English when it lacks it (a world may keep older names)."""
    return (d or {}).get(lang) or (d or {}).get('en') or ''


def text(lang, key, *args):
    s = (TEXTS.get(lang) or TEXTS['en']).get(key) or TEXTS['en'].get(key, key)
    try:
        return s % args if args else s
    except (TypeError, ValueError):
        s = TEXTS['en'].get(key, key)
        return s % args if args else s


def amount_text(n):
    return '{:,}'.format(int(n)).replace(',', ' ')


def duration_text(sec):
    sec = max(0, int(round(sec)))
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


COST_NAMES = {           # the game's own names for ores and currencies in the panel's eight languages
    'currency_uridium': dict(en='uridium', ru='уридий', tr='uridium', de='Uridium', es='uridio', fr='uridium', pl='uridium', pt='urídio'),
    'currency_credits': dict(en='credits', ru='кредитов', tr='kredi', de='Credits', es='créditos', fr='crédits', pl='kredytów', pt='créditos'),
    'resource_ore_promerium': dict(en='Promerium', ru='Прометиум', tr='Promerium', de='Promerium', es='Promerio', fr='Promérium', pl='Promerium',
                                   pt='Promério'),
    'resource_ore_xenomit': dict(en='Xenomit', ru='Ксеномит', tr='Xenomit', de='Xenomit', es='Xenomit', fr='Xénomit', pl='Xenomit', pt='Xenomit'),
    'resource_ore_seprom': dict(en='Seprom', ru='Сепром', tr='Seprom', de='Seprom', es='Seprom', fr='Seprom', pl='Seprom', pt='Seprom'),
    'resource_ore_osmium': dict(en='Osmium', ru='Осмий', tr='Osmiyum', de='Osmium', es='Osmio', fr='Osmium', pl='Osm', pt='Ósmio'),
}


def cost_text(cost, lang):
    """{lootId: count} -> '100 000 Promerium, 25 000 uridium' (the game's own names for ores and currencies)."""
    return ', '.join('%s %s' % (amount_text(n), loc(COST_NAMES.get(k), lang) or k) for k, n in cost.items())


# ---------------------------------------------------------------- state
def state(p):
    r = p.d.setdefault(KEY, {})
    ts = r.setdefault('types', {})
    for t in TYPES:
        n = ts.setdefault(t, {})
        for k, v in (('owned', False), ('level', 1), ('active', False), ('destroyed', False), ('map', ''), ('x', 0), ('y', 0),
                     ('hp', None), ('shield', None), ('stored', 0), ('since', 0.0), ('placed_at', 0.0), ('collected_at', 0.0)):
            n.setdefault(k, v)
        s = n.setdefault('slots', [None] * SLOTS)
        while len(s) < SLOTS:
            s.append(None)
        while len(s) > SLOTS:                       # fewer slots in the world (World Editor): a generator in a slot gone goes back to stock
            g = s.pop()
            if g:
                gems = r.setdefault('gems', {})
                gems[g] = int(gems.get(g, 0)) + 1
            p.dirty = True
    r.setdefault('gems', {})
    r.setdefault('orders', [])
    r.setdefault('research', {})
    r.setdefault('running', None)
    r.setdefault('log', [])
    return r


def node(p, t):
    return state(p)['types'][t]


def row(level):
    return LEVELS[max(1, min(MAX_LEVEL, int(level))) - 1]


def pilot_level(p):
    return int(p.d['pilot'].get('level', 1))


def level_ok(p, need):
    """Dark Dominion's pilot level for a reactor, generator or research level; the panel's No level restrictions lifts it."""
    return bool(SET.get('no_level_limit')) or pilot_level(p) >= int(need)


def owned(p, t):
    return bool(node(p, t)['owned'])


def research_level(p, line):
    return int(state(p)['research'].get(line, 0))


def research_bonus(p, line):
    """The line's bonus in % (the sum of the levels reached)."""
    return sum(float(x['bonus']) for x in RESEARCH[line]['levels'][:research_level(p, line)])


def research_needed(t, level):
    """'Reactor Overall' level the reactor's level needs (XENO has its own column in the wiki table)."""
    r = row(level)
    return int(r['overall_xeno'] if t == 'xeno' else r['overall_other'])


def stats(p, t, level=None):
    r = row(level or node(p, t)['level'])
    hb, sb, db = research_bonus(p, 'reactor_hitpoints'), research_bonus(p, 'reactor_shields'), research_bonus(p, 'reactor_damage')
    return {'level': r['level'], 'hitpoints': int(r['hitpoints'] * (1 + hb / 100.0)), 'shield': int(r['shield'] * (1 + sb / 100.0)),
            'damage': int(r['damage'] * (1 + db / 100.0)), 'rate': r['rate'], 'cargo': r['cargo'], 'repair': r['repair'],
            'upgrade': r['upgrade'], 'hitpoints_bonus': hb, 'shield_bonus': sb, 'damage_bonus': db}


def capacity(p, t):
    n = node(p, t)
    return row(n['level'])['cargo'] + sum(GEMS[g]['capacity'] for g in n['slots'] if g in GEMS)


def stored(p, t, now=None):
    """What is in the reactor now: the stored amount plus what it made since 'since' while placed, up to its cargo."""
    n = node(p, t)
    v = int(n['stored'])
    if n['active'] and not n['destroyed']:
        now = now or time.time()
        v += int(max(0.0, now - float(n['since'] or now)) * row(n['level'])['rate'] / 60.0)
    return min(capacity(p, t), v)


def settle(p, t, now=None):
    now = now or time.time()
    n = node(p, t)
    n['stored'], n['since'] = stored(p, t, now), now
    p.dirty = True


def hp_of(p, t):
    n, st = node(p, t), stats(p, t)
    hp = st['hitpoints'] if n.get('hp') is None else min(st['hitpoints'], int(n['hp']))
    sh = st['shield'] if n.get('shield') is None else min(st['shield'], int(n['shield']))
    return hp, sh


def wait_sec(sec):
    """A delivery or research time with the panel's Crafting and waiting times > Reactors multiplier."""
    return max(0.0, float(sec) * SET.multiplier('cooldown', 'reactor'))


def name_of(kind, key):
    return (TYPES[key] if kind == 'reactor' else GEMS[key])['name']


# ---------------------------------------------------------------- orders and research that end by themselves
def deliver(p, now=None):
    """Due orders and a finished research -> [('delivered', kind, key) | ('research', line, level)] (the caller tells the pilot)."""
    now = now or time.time()
    r = state(p)
    done = []
    for o in [o for o in r['orders'] if now >= o['ready']]:
        r['orders'].remove(o)
        _grant(p, o['kind'], o['key'])
        done.append(('delivered', o['kind'], o['key']))
    run = r['running']
    if run and now >= run['ready']:
        r['research'][run['line']] = max(research_level(p, run['line']), int(run['level']))
        r['running'] = None
        done.append(('research', run['line'], int(run['level'])))
    if done:
        p.dirty = True
    return done


def done_texts(done, lang):
    out = []
    for kind, key, extra in done:
        if kind == 'delivered':
            out.append(text(lang, 'msg_delivered', name_of(key, extra)))
        else:
            out.append(text(lang, 'msg_research_done', loc(RESEARCH[key]['name'], lang), extra))
    return out


def _grant(p, kind, key):
    r = state(p)
    if kind == 'reactor':
        r['types'][key]['owned'] = True
    else:
        r['gems'][key] = int(r['gems'].get(key, 0)) + 1


def _item(kind, key):
    return TYPES.get(key) if kind == 'reactor' else GEMS.get(key) if kind == 'gem' else None


def _pay(p, cost, detail):
    """-> (None, spent loots) or ('not_enough', {lootId: shortfall})."""
    miss = INV.missing(p, cost)
    if miss:
        return 'not_enough', miss
    INV.spend(p, cost, reason='buy_SPECIAL', detail=detail)
    return None, list(cost)


# ---------------------------------------------------------------- actions (-> (error key, error arguments) or (None, info))
def order(p, kind, key, now=None):
    """Order for ore: delivered after its hours (panel multiplier; 0 = at once)."""
    now = now or time.time()
    item = _item(kind, key)
    if item is None:
        return 'msg_not_owned', ()
    if not level_ok(p, item['pilot_level']):
        return 'msg_level', (item['pilot_level'],)
    r = state(p)
    if kind == 'reactor' and owned(p, key):
        return 'msg_already_owned', ()
    if kind == 'reactor' and any(o['kind'] == 'reactor' and o['key'] == key for o in r['orders']):
        return 'msg_busy_order', ()
    err, miss = _pay(p, item['order']['cost'], 'reactor order %s' % key)
    if err:
        return 'msg_not_enough', (miss,)
    sec = wait_sec(item['order']['hours'] * 3600)
    if sec <= 0:
        _grant(p, kind, key)
        p.dirty = True
        return None, {'spent': miss, 'seconds': 0}
    r['orders'].append({'id': int(now * 1000), 'kind': kind, 'key': key, 'ready': now + sec})
    p.dirty = True
    return None, {'spent': miss, 'seconds': sec}


def buy(p, kind, key):
    """At once: reactors for uridium, cargo generators for credits."""
    item = _item(kind, key)
    if item is None:
        return 'msg_not_owned', ()
    if not level_ok(p, item['pilot_level']):
        return 'msg_level', (item['pilot_level'],)
    if kind == 'reactor' and owned(p, key):
        return 'msg_already_owned', ()
    err, miss = _pay(p, item['buy'], 'reactor buy %s' % key)
    if err:
        return 'msg_not_enough', (miss,)
    _grant(p, kind, key)
    p.dirty = True
    return None, {'spent': miss}


def sell(p, key):
    """A spare cargo generator for its value in credits."""
    r = state(p)
    if key not in GEMS or int(r['gems'].get(key, 0)) <= 0:
        return 'msg_no_gem', ()
    r['gems'][key] = int(r['gems'][key]) - 1
    p.dirty = True
    p.gain(credits=int(GEMS[key]['sell']), reason='sell', detail='reactor %s' % key)
    return None, {'spent': ['currency_credits'], 'credits': int(GEMS[key]['sell'])}


def gem_in(p, t, key, index=None, now=None):
    r = state(p)
    if not owned(p, t):
        return 'msg_not_owned', ()
    if key not in GEMS or int(r['gems'].get(key, 0)) <= 0:
        return 'msg_no_gem', ()
    s = node(p, t)['slots']
    i = int(index) if index is not None and 0 <= int(index) < SLOTS and not s[int(index)] else next((j for j, g in enumerate(s) if not g), -1)
    if i < 0:
        return 'msg_slot_full', ()
    settle(p, t, now)                                 # what it made so far counts with the old cargo
    s[i] = key
    r['gems'][key] = int(r['gems'][key]) - 1
    p.dirty = True
    return None, {'slot': i}


def gem_out(p, t, index, now=None):
    r = state(p)
    if not owned(p, t):
        return 'msg_not_owned', ()
    s = node(p, t)['slots']
    i = int(index) if index is not None else -1
    if not 0 <= i < SLOTS or not s[i]:
        return 'msg_no_gem', ()
    settle(p, t, now)
    key, s[i] = s[i], None
    r['gems'][key] = int(r['gems'].get(key, 0)) + 1
    n = node(p, t)
    n['stored'] = min(int(n['stored']), capacity(p, t))          # what does not fit any more is lost (Dark Dominion)
    p.dirty = True
    return None, {'gem': key}


def upgrade(p, t, now=None):
    n = node(p, t)
    lv = int(n['level'])
    if not owned(p, t):
        return 'msg_not_owned', ()
    if lv >= MAX_LEVEL:
        return 'msg_max_level', ()
    need = research_needed(t, lv + 1)
    if research_level(p, 'reactor_overall') < need:
        return 'msg_research_needed', (need,)
    err, miss = _pay(p, {'currency_uridium': row(lv)['upgrade']}, 'reactor upgrade %s %d' % (t, lv + 1))
    if err:
        return 'msg_not_enough', (miss,)
    settle(p, t, now)
    n['level'] = lv + 1
    n.update(hp=None, shield=None)
    p.dirty = True
    return None, {'level': lv + 1, 'spent': miss}


def repair(p, t, now=None):
    n = node(p, t)
    if not owned(p, t):
        return 'msg_not_owned', ()
    if not n['destroyed']:
        return 'msg_not_destroyed', ()
    err, miss = _pay(p, {'currency_uridium': row(n['level'])['repair']}, 'reactor repair %s' % t)
    if err:
        return 'msg_not_enough', (miss,)
    n.update(destroyed=False, hp=None, shield=None, since=now or time.time())
    p.dirty = True
    return None, {'spent': miss}


def research_start(p, line, now=None):
    now = now or time.time()
    r = state(p)
    if line not in RESEARCH:
        return 'msg_research_max', ()
    if r['running']:
        return 'msg_research_busy', ()
    lv = research_level(p, line) + 1
    if lv > int(RESEARCH[line]['max']):
        return 'msg_research_max', ()
    step = RESEARCH[line]['levels'][lv - 1]
    if not level_ok(p, step['pilot_level']):
        return 'msg_level', (step['pilot_level'],)
    err, miss = _pay(p, step['cost'], 'reactor research %s %d' % (line, lv))
    if err:
        return 'msg_not_enough', (miss,)
    sec = wait_sec(step['seconds'])
    if sec <= 0:
        r['research'][line] = lv
    else:
        r['running'] = {'line': line, 'level': lv, 'ready': now + sec}
    p.dirty = True
    return None, {'level': lv, 'seconds': sec, 'spent': miss}


def place(p, t, map_id, x, y, now=None):
    """The reactor stands at (x, y) of the map from now (reactor_world checks the map, the safe zone and the cooldown)."""
    now = now or time.time()
    settle(p, t, now)
    node(p, t).update(active=True, map=str(map_id), x=int(x), y=int(y), since=now, placed_at=now)
    p.dirty = True


def collect(p, t, free, now=None):
    """Up to free units of what it holds -> the amount taken (reactor_world puts it in the cargo)."""
    now = now or time.time()
    settle(p, t, now)
    n = node(p, t)
    got = max(0, min(int(n['stored']), int(free)))
    n['stored'] = int(n['stored']) - got
    n['collected_at'] = now
    p.dirty = True
    return got


def destroy(p, t, by, now=None):
    """Destroyed on its map -> the uncollected amount (it goes to the attacker); a logbook line."""
    now = now or time.time()
    settle(p, t, now)
    n = node(p, t)
    lost = int(n['stored'])
    n.update(destroyed=True, active=False, stored=0, hp=0, shield=0, since=now)
    r = state(p)
    r['log'].insert(0, {'pilot': by, 'type': t, 'reactor': TYPES[t]['name'], 'amount': lost, 'time': now})
    del r['log'][int(D['log_max']):]
    p.dirty = True
    return lost


# ---------------------------------------------------------------- the window (GET /reactors)
def view(p, lang, now=None, here=None):
    """Everything the plugin's window draws; times as seconds from now. here: {'map', 'name', 'allowed', 'in_space'} of the pilot."""
    now = now or time.time()
    r = state(p)
    for t in TYPES:
        settle(p, t, now)
    pending = {(o['kind'], o['key']): max(0.0, o['ready'] - now) for o in r['orders']}
    out_types = []
    for t, info in TYPES.items():
        n, st = node(p, t), stats(p, t)
        hp, sh = hp_of(p, t)
        lv = int(n['level'])
        nxt = None
        if lv < MAX_LEVEL:
            ns = stats(p, t, lv + 1)
            nxt = {'level': lv + 1, 'hitpoints': ns['hitpoints'], 'shield': ns['shield'], 'damage': ns['damage'], 'rate': ns['rate'],
                   'cargo': ns['cargo'], 'research_needed': research_needed(t, lv + 1), 'cost': {'currency_uridium': row(lv)['upgrade']}}
        out_types.append({
            'type': t, 'name': info['name'], 'atlas': info['atlas'], 'resource': loc(info['resource'], lang), 'loot': info['loot'],
            'owned': bool(n['owned']), 'level': lv, 'max_level': MAX_LEVEL, 'active': bool(n['active']) and not n['destroyed'],
            'destroyed': bool(n['destroyed']), 'map': n['map'] if n['active'] else '', 'map_name': map_name(n['map']) if n['active'] else '',
            'hitpoints': hp, 'hitpoints_max': st['hitpoints'], 'shield': sh, 'shield_max': st['shield'], 'damage': st['damage'],
            'rate': st['rate'], 'stored': int(n['stored']), 'capacity': capacity(p, t), 'cargo_base': st['cargo'],
            'slots': list(n['slots']), 'next': nxt, 'repair_cost': {'currency_uridium': st['repair']},
            'place_in': max(0.0, float(n['placed_at']) + PLACE_COOLDOWN - now), 'collect_in': max(0.0, float(n['collected_at']) + COLLECT_COOLDOWN - now),
            'pilot_level': info['pilot_level'], 'order': {'cost': info['order']['cost'], 'seconds': wait_sec(info['order']['hours'] * 3600)},
            'buy': info['buy'], 'delivery_in': pending.get(('reactor', t))})
    gems = [{'key': k, 'name': g['name'], 'capacity': g['capacity'], 'count': int(r['gems'].get(k, 0)), 'pilot_level': g['pilot_level'],
             'order': {'cost': g['order']['cost'], 'seconds': wait_sec(g['order']['hours'] * 3600)}, 'buy': g['buy'], 'sell': g['sell'],
             'icon': g['icon'], 'deliveries': [max(0.0, o['ready'] - now) for o in r['orders'] if o['kind'] == 'gem' and o['key'] == k]}
            for k, g in GEMS.items()]
    run = r['running']
    lines = []
    for line, d in RESEARCH.items():
        lv = research_level(p, line)
        step = d['levels'][lv] if lv < int(d['max']) else None
        lines.append({'line': line, 'name': loc(d['name'], lang), 'description': loc(d['description'], lang), 'icon': d['icon'], 'level': lv,
                      'max': int(d['max']), 'bonus': research_bonus(p, line),
                      'next': {'level': step['level'], 'pilot_level': step['pilot_level'], 'seconds': wait_sec(step['seconds']),
                               'cost': step['cost'], 'bonus': step['bonus']} if step else None,
                      'running_in': max(0.0, run['ready'] - now) if run and run['line'] == line else None})
    pl = p.d['pilot']
    return {'lang': lang, 'texts': TEXTS.get(lang) or TEXTS['en'], 'level': pilot_level(p),
            'no_level_limit': bool(SET.get('no_level_limit')),
            'wallet': {'currency_credits': int(pl.get('credits', 0)), 'currency_uridium': int(pl.get('uridium', 0)),
                       **{k: INV.count(p, k) for k in ORES}},
            'reactors': out_types, 'gems': gems, 'research': lines, 'running': bool(run),
            'orders': [{'kind': o['kind'], 'key': o['key'], 'name': name_of(o['kind'], o['key']), 'ready_in': max(0.0, o['ready'] - now)}
                       for o in r['orders']],
            'log': [dict(e, ago=max(0.0, now - e['time'])) for e in r['log']], 'here': here or {}}


def map_name(mid):
    try:
        import map_links as H
        return H.name(str(mid)) if mid else ''
    except Exception:
        return str(mid)
