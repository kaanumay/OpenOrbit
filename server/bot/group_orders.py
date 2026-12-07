"""Group orders: the bots in a group with a human player stay with that player and do the job they are given in group chat, until they are
told something else.

Before, the group goal was only one candidate among the others: after a few minutes a bot got bored and went shopping or questing on
its own, and what the player wrote in group chat ("we're farming boss kristallon on 1-7") was answered with words only.

  follow   "follow me", "stay with me", "on me", "regroup"            -> stays next to the player, shoots what the player shoots
  farm     "we're farming boss kristallon on 1-7", "lets kill kristallins", "go 1-7"
                                                                       -> goes to that map (or stays on the player's map) and hunts those
                                                                          aliens next to the player; the player's own target comes first
  free     "stop", "do your own thing", "dismissed"                    -> the bots stay in the group but play on their own again

With no order at all, a bot in a group with a human follows (the implicit order). An order holds for the whole group until a new one
replaces it or the group breaks up; boredom and the decision engine's other goals do not take the bot away (brain.decision). When the
player has reached the order's map and then leaves it, the map part of the order is dropped and the bots follow the player with the same
targets.

Understanding the message: in Advanced mode the language model reads the group chat message (one request: is it an order, which
activity, which map, which aliens, and one or two short acknowledgements in the bots' own voices). If it is not an order, the message
goes back to the normal chat flow. Without a model (Normal mode, the hourly limit reached, the queue full) the rule-based parser below
decides. Alien names from either are resolved against npc.json, so the model can write "boss kristallons" or "Kristallon".

Pack setting 'group_orders' (default on); the 'group' permission must be on.
"""
import difflib, re, time

import map_links as H
from . import catalog as K
from . import speech as SPC

ORDERS = {}                       # group id -> {'type', 'map', 'aliens', 'labels', 'by', 't', 'arrived'}
IMPLICIT = {'type': 'follow', 'map': None, 'aliens': [], 'labels': [], 'by': None, 't': 0.0, 'implicit': True}
ACTIVITIES = ('none', 'follow', 'farm', 'free')
NEAR_HERO = 4000                  # a target for the order is looked for this close to the player (map units)

_STOP = re.compile(r"\b(stop|dismissed|at ease|free now|you('?re| are) free|do (your|ur) (own )?thing|go solo|play solo|you can go|"
                   r"cancel|nevermind|never mind|serbest|b[ıi]rak[ıi]n|da[ğg][ıi]l[ıi]n|iptal)\b", re.I)
_FOLLOW = re.compile(r"\b(follow( me)?|stay (with|near|close to) me|stick (with|to) me|on me|with me|come( here| to me| with me)?|"
                     r"regroup|rally|beni takip\w*|takip edin|yan[ıi]ma gel\w*|gelin)\b", re.I)
_FARM = re.compile(r"\b(farm(ing)?|grind(ing)?|kill(ing)?|hunt(ing)?|camp(ing)?|shoot(ing)?|clear(ing)?|let'?s|lets|we('?re| are)|"
                   r"go(ing)?( to)?|head(ing)? to|move to|kas(al[ıi]m|ıyoruz|iyoruz)?|kesel[ıi]m|avlayal[ıi]m)\b", re.I)


# ------------------------------------------------------------------------------------------------------------ alien names
def clean(name):
    """'..::{ Boss Kristallon }::..' -> 'boss kristallon'."""
    return ' '.join(re.sub(r'[^0-9a-z]+', ' ', str(name or '').lower()).split())


_INDEX = None


def index():
    """{clean name: [type keys]}: every alien that spawns on a map, plus the other non-event types (read once)."""
    global _INDEX
    if _INDEX is None:
        spawning = {str(x['tip']) for m in K.NPC['maps'].values() for x in m.get('npc') or []}
        out = {}
        for key, t in K.NPC['types'].items():
            if t.get('friendly'):
                continue
            n = clean(t.get('name'))
            if len(n) < 4 or (str(key).startswith('event_') and key not in spawning):
                continue
            out.setdefault(n, []).append(str(key))
        _INDEX = out
    return _INDEX


def map_types(map_id):
    """The alien types that spawn on a map."""
    m = K.NPC['maps'].get(str(map_id)) or {}
    return [str(x['tip']) for x in m.get('npc') or []] + [str(x['tip']) for x in m.get('scheduled') or []]


def resolve(names, map_id=None):
    """Alien names written by a person or the model -> ([type keys], [display names]). Plurals and small typos are accepted; when a name
    fits several types, the ones on map_id come first."""
    idx = index()
    keys, labels = [], []
    local = set(map_types(map_id)) if map_id else set()
    for raw in names or []:
        n = clean(raw)
        if not n:
            continue
        hit = idx.get(n) or idx.get(re.sub(r's\b', '', n)) or idx.get(re.sub(r'es\b', '', n))
        if hit is None:
            close = difflib.get_close_matches(n, list(idx), n=1, cutoff=0.82)
            hit = idx[close[0]] if close else None
        if not hit:
            continue
        hit = [k for k in hit if k in local] or hit
        for k in hit:
            if k not in keys:
                keys.append(k)
        label = K.NPC['types'][hit[0]].get('name') or raw
        label = ' '.join(clean(label).split()).title()
        if label not in labels:
            labels.append(label)
    return keys, labels


def find_aliens(text, map_id=None):
    """The alien names in a chat line ('farm boss kristallons' -> Boss Kristallon), longest names first so 'boss kristallon' is not read as
    'kristallon'."""
    s = ' %s ' % clean(text)
    found = []
    for n in sorted(index(), key=len, reverse=True):
        m = re.search(r' %ss? ' % re.escape(n), s)
        if m:
            found.append(n)
            s = s[:m.start()] + ' ' + s[m.end():]
    return resolve(found, map_id)


# ------------------------------------------------------------------------------------------------------------ state
def _group(bot_or_uid):
    import group as GR
    return GR.group_of(getattr(bot_or_uid, 'uid', bot_or_uid))


def _humans(g):
    import group as GR
    return [u for u in g.members if not GR._bot(u)]


def enabled(y):
    return y is None or (y.setting('group_orders', True) and y.permission('group'))


def active(bot, y=None):
    """The order this bot obeys now, or None (not in a group with a human, released with "free", on a break, or the setting is off)."""
    if y is not None and not enabled(y):              # (y None: a caller inside the world loop, after brain.decision already checked)
        return None
    g = _group(bot)
    if g is None or not _humans(g):
        return None
    o = ORDERS.get(g.id)
    if o is not None and o.get('type') == 'free':
        return None
    if on_break(bot):
        return None
    return o or IMPLICIT


BREAK_DEATHS, BREAK_SPAN, BREAK_SEC = 3, 600, 300


def on_break(bot):
    """A bot that dies again and again under the order takes a break, as a player would (repairs, rests, comes back later): BREAK_DEATHS
    deaths within BREAK_SPAN seconds -> BREAK_SEC seconds on its own, said once in group chat (say_break). Without it the order held a weak
    bot next to the player and it died over and over (47 times in 18 minutes in test_bots.Society). -> whether it is on a break now."""
    now, d = bot.hour(), bot.__dict__
    if now < d.get('order_break', 0):
        return True
    since = max(now - BREAK_SPAN, d.get('order_break', 0))          # deaths before or during the last break do not count again
    if sum(1 for e in bot.events if e['type'] == 'death' and e['t'] > since) < BREAK_DEATHS:
        return False
    d['order_break'] = now + BREAK_SEC
    d['order_break_say'] = True
    return True


def say_break(bot, y, now):
    """brain.decision: the break has just started: the bot tells the group and leaves the group goal for the break."""
    if not bot.__dict__.pop('order_break_say', False):
        return
    if bot.target is not None and bot.target.name == 'group':
        bot.plan['finished'] = True
    text = SPC.template(bot, 'order_break')
    if text and y.permission('chat'):
        y.speak(bot, 'group', text, now=now, priority=True)
    y.log('   bots: %s takes a break from the group order (%d deaths in %d min)' % (bot.name, BREAK_DEATHS, BREAK_SPAN // 60))


def person(uid):
    import community as TP
    bots = TP.BOTS() if TP.BOTS is not None else {}
    return bots.get(uid) or TP.find(uid=uid)


def leader_of(g, by=None):
    """The human the bots follow: the one who gave the order if still in the group, else the first human member."""
    humans = [person(u) for u in _humans(g)]
    humans = [k for k in humans if k is not None]
    if by:
        for k in humans:
            if str(k.name).lower() == str(by).lower():
                return k
    return humans[0] if humans else None


def destination(bot, order=None):
    """The map the bot should be on for its order: the order's map until the player has reached it and moved on, else the player's map."""
    g = _group(bot)
    order = order or active(bot)
    if g is None or order is None:
        return None
    k = leader_of(g, order.get('by'))
    lm = int(k.profile.d['position'].get('mapId', 0)) if k is not None and k.profile is not None else None
    m = order.get('map')
    if m and lm == m:
        order['arrived'] = True
    elif m and order.get('arrived') and lm:
        order['map'] = None                          # the player went on elsewhere: follow them, keep the targets
        m = None
    if m and K.can_enter(m, bot.company, bot.level):
        return m
    return lm


def describe(bot):
    """A short English line for the chat prompts (so a bot asked "what are we doing" answers in line with the order), or ''."""
    o = active(bot)
    if o is None:
        return ''
    k = leader_of(_group(bot), o.get('by'))
    who = k.name if k is not None else 'the group'
    if o['type'] == 'farm':
        what = ' '.join(x for x in ('farming', ', '.join(o.get('labels') or []) or 'aliens',
                                    ('on %s' % H.name(o['map'])) if o.get('map') else '') if x)
        return ' Group task: %s with %s (their order, until they say otherwise).' % (what, who)
    return ' Group task: sticking with %s and fighting next to them%s.' % (who, '' if o.get('implicit') else ' (their order)')


def prune():
    import group as GR
    for gid in [gid for gid in ORDERS if gid not in GR.GROUPS]:
        ORDERS.pop(gid, None)


# ------------------------------------------------------------------------------------------------------------ parsing (rules)
def parse(text, map_hint=None):
    """Rule-based reading of a group chat line -> {'type', 'map', 'aliens', 'labels'} or None (not an order)."""
    s = str(text or '').strip()
    if not s or s.endswith('?'):
        return None                                   # a question is not an order ("where are you?", "kristallon?")
    hm = SPC.MAP_RE.search(s)
    map_name = ('%s-%s' % (hm.group(1), hm.group(2).upper() if hm.group(2).isalpha() else hm.group(2))) if hm else None
    from .agent_tools import _game_map
    m = _game_map(map_name) if map_name else None
    if _STOP.search(s) and not re.search(r"\b(don'?t|dont|never)\s+stop\b", s, re.I):
        return {'type': 'free', 'map': None, 'aliens': [], 'labels': []}
    keys, labels = find_aliens(s, m or map_hint)
    verb = _FARM.search(s) or _FOLLOW.search(s)
    if (keys and (verb or m or len(s.split()) <= 3)) or (m and verb):     # "that kristallon almost killed me" is not an order
        return {'type': 'farm', 'map': m, 'aliens': keys, 'labels': labels}
    if _FOLLOW.search(s):
        return {'type': 'follow', 'map': None, 'aliens': [], 'labels': []}
    if re.search(r'\b(farm|grind)\w*\b', s, re.I):
        return {'type': 'farm', 'map': None, 'aliens': [], 'labels': []}       # "lets farm": here, any alien
    return None


# ------------------------------------------------------------------------------------------------------------ parsing (model)
SCHEMA_BASE = {'activity': {'type': 'string', 'enum': list(ACTIVITIES)},
               'map': {'type': 'string', 'maxLength': 8},
               'aliens': {'type': 'array', 'maxItems': 4, 'items': {'type': 'string', 'maxLength': 40}}}


def schema(bot_names):
    return {'type': 'object', 'properties': dict(SCHEMA_BASE, replies={
        'type': 'array', 'maxItems': 2, 'items': {'type': 'object', 'properties': {
            'bot': {'type': 'string', 'enum': list(bot_names)}, 'text': {'type': 'string', 'maxLength': 90}},
            'required': ['bot', 'text']}}), 'required': ['activity', 'map', 'aliens', 'replies']}


def _order_text(o):
    if o is None or o.get('type') == 'free':
        return 'none (the pilots play on their own)'
    if o['type'] == 'farm':
        return 'farm %s%s' % (', '.join(o.get('labels') or []) or 'any alien', (' on %s' % H.name(o['map'])) if o.get('map') else '')
    return 'follow them' + (' (default: nothing was said yet)' if o.get('implicit') else '')


def prompt(y, g, bots, name, msg, route):
    from . import llm as L
    k = leader_of(g, name)
    lm = int(k.profile.d['position'].get('mapId', 0)) if k is not None and k.profile is not None else None
    here = sorted({' '.join(clean(K.NPC['types'][t].get('name')).split()).title() for t in map_types(lm) if t in K.NPC['types']}) if lm else []
    current = ORDERS.get(g.id) or (IMPLICIT if _humans(g) else None)
    return ('%s is the human player leading a group in the game. Their group mates (the pilots below) obey their instructions in group chat.\n'
            'Pilots in the group:\n%s\n\n'
            '%s is on map %s. Aliens there: %s.\n'
            'Current group task: %s.\n\n'
            'Recent group chat (context only):\n%s\n\n'
            'NEWEST message from %s: "%s"\n\n'
            'Decide whether this message gives the group a task, and which:\n'
            '- follow: stay with them / come to them / fight next to them ("follow me", "on me", "come", "stick with me").\n'
            '- farm: a farming job, with the aliens and/or the map if they say them ("we\'re farming boss kristallon on 1-7", '
            '"lets kill kristallins", "go 1-7"). If they only change part of the current task (only the map, only the alien), '
            'repeat the parts that stay the same.\n'
            '- free: they release the group ("stop", "do your own thing", "dismissed", "you can go").\n'
            '- none: anything else: small talk, jokes, greetings, questions, complaints, praise.\n'
            'map: the map name like 1-7 or 4-4, or "" when none is meant. aliens: alien names as written in the game '
            '(e.g. "Boss Kristallon"), [] when none.\n'
            'replies: if it is a task, one or two of the pilots acknowledge it in one short line each, in their own style and chat '
            'language ("omw", "ok kristallon time"). If activity is none, replies is [].') % (
        name, '\n'.join('- %s Style: %s.' % (L.chat_persona(b, y), L.style(b)) for b in bots), name, H.name(lm) if lm else '?',
        ', '.join(here) or 'unknown', _order_text(current), L.chat_history(y, 'group', n=6, sec=900, exclude=msg, route=route), name, msg)


def from_model(r, g, name):
    """The model's JSON -> (order or None, replies)."""
    if not isinstance(r, dict):
        return None, []
    activity = str(r.get('activity') or 'none').lower().strip()
    if activity not in ACTIVITIES or activity == 'none':
        return None, []
    from .agent_tools import _game_map
    m = _game_map(r.get('map')) if r.get('map') else None
    keys, labels = resolve([str(a) for a in (r.get('aliens') or []) if a][:4], m)
    if activity == 'farm' and not keys and not m:
        prev = ORDERS.get(g.id) or {}
        if prev.get('type') == 'farm':                 # "ok same thing", "keep going": the task stays
            keys, labels, m = list(prev.get('aliens') or []), list(prev.get('labels') or []), prev.get('map')
    replies = [x for x in (r.get('replies') or []) if isinstance(x, dict)][:2]
    return {'type': activity, 'map': m if activity == 'farm' else None, 'aliens': keys if activity == 'farm' else [],
            'labels': labels if activity == 'farm' else []}, replies


# ------------------------------------------------------------------------------------------------------------ applying
def apply(y, g, e, name, now, replies=(), msg=None, since=None):
    """Store the order for the group, wake the group's bots so they act on it at once, and have one or two of them acknowledge it."""
    prune()
    order = dict(e, by=name, t=now, arrived=False)
    ORDERS[g.id] = order
    members = [b for b in y.bots if b.uid in g.members and b.online]
    able = []
    for b in members:
        b.next_decision = now                          # brain.decision switches it to the group goal right away
        b.k['intent'] = None
        if e['type'] != 'free' and e.get('map') and not (K.can_enter(e['map'], b.company, b.level)
                                                        and K.route(b.game_map, e['map'], b.company, b.level)):
            continue
        able.append(b)
    if e['type'] == 'farm' and e.get('aliens'):
        for b in members:
            b.plan['tip'] = e['aliens'][0]           # ship.go_hunt prefers this type
    spoken = set()
    order_no = 0
    for x in replies or ():
        b = y.name_index.get(str(x.get('bot', '')).lower())
        if b is None or b not in members or b in spoken:
            continue
        text = y.llm._text(b, x.get('text'), echo=msg) if y.llm is not None else x.get('text')
        if b not in able:
            text = SPC.template(b, 'cant_come')
        if text:
            gap = order_no * b.r.uniform(1.5, 4)
            y.speak(b, 'group', text, now=now + gap, priority=True, since=(since + gap) if since else None)
            spoken.add(b)
            order_no += 1
    if not spoken and members:                         # rule-based path (or the model wrote nothing usable): a short template
        for b in sorted(members, key=lambda b: -b.o('talkativeness') * b.r.random())[:2 if len(members) > 1 else 1]:
            if b not in able:
                template, f = 'cant_come', {}
            elif e['type'] == 'farm' and e.get('map') and e['map'] != b.game_map:
                template, f = 'coming', {'map': H.name(e['map'])}
            else:
                template, f = 'order_done', {}
            gap = order_no * b.r.uniform(1.5, 4)
            y.speak(b, 'group', SPC.template(b, template, **f), now=now + gap, priority=True, since=(since + gap) if since else None)
            order_no += 1
    for b in members:
        if b not in able:
            continue
        b.memory.event(name, 'chat', now)
    y.log('   bots: group order from %s: %s -> %d/%d bots' % (name, _order_text(order), len(able), len(members)))
    return order


def handle(y, g_msg, now):
    """From the chat engine: a human's group chat line. True: taken (an order, or sent to the model which decides); False: normal chat."""
    route, msg, who = g_msg[1], g_msg[2], g_msg[3]
    name = str(who.get('userId', ''))
    if not enabled(y) or not name or name.lower() in y.name_index:
        return False
    import community as TP
    k = TP.find(name=name)
    g = _group(k.uid) if k is not None else None
    if g is None:
        return False
    bots = [b for b in y.bots if b.uid in g.members and b.online]
    if not bots:
        return False
    lm = int(k.profile.d['position'].get('mapId', 0)) if k.profile is not None else None
    rule = parse(msg, lm)
    llm = y.llm
    usable = (llm is not None and llm.ready and y.setting('llm_chat', True) and y.permission('chat') and not llm.at_limit(player=True)
              and time.time() >= getattr(llm.server, 'wait', 0))
    if usable and (rule is not None or len(msg.split()) >= 2):
        def backup():                                  # the model failed or the job went stale: the rules decide
            e = parse(msg, lm)
            if e is not None:
                apply(y, g, e, name, y.now, msg=msg)
            else:
                y.incoming.append(('room', route, msg, who, 'checked'))
        from . import llm as L
        if llm.add(L.WHISPER, {'t': now, 'fn': lambda job: _model_job(y, g, name, msg, route, who, lm, job['t']), 'backup': backup}):
            return True
    if rule is None:
        return False
    apply(y, g, rule, name, now, msg=msg)
    return True


def _model_job(y, g, name, msg, route, who, lm, since=None):
    with y.lock:
        bots = [b for b in y.bots if b.uid in g.members and b.online]
        if not bots:
            return
        k = prompt(y, g, bots, name, msg, route)
        sch = schema([b.name for b in bots])
    r = y.llm.ask(k, sch, max_count=160, temperature=0.4)
    with y.lock:
        import group as GR
        if GR.GROUPS.get(g.id) is not g:
            return                                     # the group broke up meanwhile
        e, replies = from_model(r, g, name)
        rule = parse(msg, lm)
        if e is None and rule is not None and rule.get('aliens') and rule.get('map'):
            e, replies = rule, []                      # the model missed an explicit "aliens on map" order: the rules win
        if e is None:
            y.incoming.append(('room', route, msg, who, 'checked'))     # ordinary chat: the normal reply flow
            return
        apply(y, g, e, name, y.now, replies, msg=msg, since=since)
