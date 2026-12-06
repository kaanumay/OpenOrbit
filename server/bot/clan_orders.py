"""Clan orders (player request 2026-10-31): you give the bots in your clan jobs from clan chat (or by whisper), like a real clan.

  focus   "everyone farm / do quests / go pvp / do gates / sell ore", "herkes görev yapsın"   -> weight on that job for 2 hours (brain intent)
  git     "defend 4-4", "3 of you go to 2-4", "herkes 4-5'e"                               -> goes to that map and fights the enemy
  come    "come help me", "regroup", "recall", "yanıma gelin"                              -> comes to your map
  us      "defend our base / cbs / station"                                                -> the map of the clan's station (cbs.py)
  al      "get lf-3", "buy iris", "sg3n-b02 alın"                                          -> saves up for it and buys it (shopping savings)
  ship    "use goliath", "fly vengeance", "goliath'a geçin"                                -> saves up for that ship, flies it once bought; it becomes their taste
  structure "full shield", "full speed", "balanced"                                        -> distributes generators to shield/speed (shield_share)
  hunt    "hunt Kaan", "x destroyed me, find them", "kill <name>", "<name>'i avlayın"      -> looks for that person and attacks (30 min)
  clan_focus "focus [TAG]", "prioritize <clan>", "focus clan X over Y"                      -> for 2 hours that clan's members get priority like a grudge
  halt    "stop", "dismissed", "serbest"                                                   -> orders are lifted
The "N of you" / "3 kişi" / "трое" count: the N most loyal bots. The chance of obeying depends on loyalty, relation to you and leadership (if you
are the leader); a tired bot may refuse. The reply is a short template (order_done, order_refuse, coming). Permission 'clan_order'.
Russian orders too (user request 2026-11-23): "все на 4-4", "хант в 4-4" (PvP hunt on that map), "охота на мобов в 4-4" / "фарм мобов на
2-4" (aliens on that map), "все ко мне", "убейте X", "стоп". A general (respect.py: Basic General, General, Chief General) is obeyed almost
always, and their order also reaches the company's bots outside their clan: in company chat (respect.COMPANY_ORDER of them, or the number
given) and by whisper to one bot (go / come / focus / hunt / clan focus / stop).
"""
import re

import map_links as H
from . import brain as B
from . import catalog as K
from . import respect as RS
from . import speech as SPC

FOCUS_SEC = 7200
GO_SEC = 1800
BASE_SEC = 3600
_NUMBER_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'bir': 1, 'iki': 2, 'üç': 3, 'uc': 3, 'dört': 4, 'dort': 4,
             'beş': 5, 'bes': 5, 'один': 1, 'одного': 1, 'два': 2, 'двое': 2, 'двоих': 2, 'три': 3, 'трое': 3, 'троих': 3,
             'четыре': 4, 'четверо': 4, 'пять': 5, 'пятеро': 5}
_NUMBER = re.compile(r'\b(\d{1,2}|one|two|three|four|five|bir|iki|üç|uc|dört|dort|beş|bes)\s+(of\s+)?(you|u|ya|guys|kişi\w*|kisi\w*|'
                   r'tane\w*|biriniz|kişiniz)\b', re.I)
_NUMBER_RU = re.compile(r'\b(\d{1,2}|один|одного|два|три|четыре|пять)\s+(из вас|человек\w*|пилот\w*|бот\w*)\b|'
                      r'\b(двое|двоих|трое|троих|четверо|пятеро)\b', re.I)
_STOP = re.compile(r"\b(stop|dismissed|as you were|at ease|carry on|free now|cancel|nevermind|serbest|bırakın|birakin|dağılın|"
                  r"dagilin|iptal|стоп|отбой|отставить|свободны|вольно|разойдись)\b", re.I)
_COME = re.compile(r"\b(come (to me|here|back|help)|help me|regroup|recall|rally|back to me|to me|bana gel\w*|yan[ıi]ma gel\w*|"
                  r"gelin|toplan\w*|yard[ıi]m edin|ко мне|сюда|помогите|помоги|на помощь|сбор|выручайте|спасите)\b", re.I)
_DEFEND = re.compile(r'\b(defend|protect|guard|hold|savun\w*|koru\w*|go to|go|head to|move to|git\w*|gidin|gelin|'
                     r'лети|летите|летим|иди|идите|идём|идем|двигай\w*|все на|го|гоу|защищай\w*|охраняй\w*|держите)\b', re.I)
_US = re.compile(r'\b(base|cbs|station|battle ?station|[üu]s(s[üu]m[üu]z|[üu]m[üu]z|s[üu])?|istasyon\w*|базу|базе|база|станци\w*|кбс)\b', re.I)
_FOCUS = (('gate', re.compile(r'\b(gates?|gg|galaxy gates?|kap[ıi]\w*|alpha|beta|gamma|delta|epsilon|zeta|kappa|lambda|kuiper|'
                             r'hades|врат\w*|гг|гейт\w*)\b', re.I)),
         ('quest', re.compile(r'\b(quests?|missions?|g[öo]rev\w*|квест\w*|задани\w*|миссии|миссию)\b', re.I)),
         ('pvp', re.compile(r'\b(pvp|hunt\w*|enem(y|ies)|kill (players|enemies)|d[üu][şs]man\w*|avla\w*|пвп|хант\w*|'
                           r'охот\w* на (игрок|враг|вражин)\w*|враг\w*|вражин\w*)\b', re.I)),
         ('selling', re.compile(r'\b(sell\w*|ore|cargo|cevher\w*|kargo\w*|прода\w*|руд\w*|груз\w*)\b', re.I)),
         ('mod', re.compile(r'\b(events?|etkinli\w*|ивент\w*|событи\w*)\b', re.I)),
         ('grinding', re.compile(r'\b(farm\w*|grind\w*|npcs?|aliens?|uzayl[ıi]\w*|kas[ıi]n|kas[ıi]l\w*|kasma\w*|фарм\w*|кач\w*|'
                                r'моб\w*|нпс|нпц|пришельц\w*|чужих|чужаков|алиен\w*)\b', re.I)))
_LAYOUT = (('shield', re.compile(r'\b(full|all|max)\s*(shields?|shd|kalkan)|\b(tam|full)\s*kalkan|'
                                 r'\b(фулл?|полн\w*|все в|максимум)\s*щит\w*', re.I)),
         ('speed', re.compile(r'\b(full|all|max)\s*(speed|spd|h[ıi]z)|\b(tam|full)\s*h[ıi]z|\b(фулл?|полн\w*|все в|максимум)\s*скорост\w*', re.I)),
         ('baseline', re.compile(r'\b(balanced|half|hybrid|dengeli|yar[ıi] yar[ıi]ya|баланс\w*|пополам)\b', re.I)))
_SHIP_VERB = re.compile(r'\b(use|fly|switch|ride|change to|kullan\w*|u[çc]un|ge[çc]in|binin|пересядь\w*|пересаживай\w*|используй\w*|'
                        r'летай на|летайте на)\b', re.I)
_BUY = re.compile(r'\b(get|buy|equip|grab|save (up )?for|al[ıi]n|alsın|biriktir\w*|tak[ıi]n|купи\w*|покупай\w*|копи\w*|возьми\w*|берите)\b',
                  re.I)
# the words that make a focus an order ("everyone farm", "herkes görev"; Russian imperatives: "фармите", "все на гг", "давайте квесты")
_FOCUS_ORDER = re.compile(r'\b(focus|everyone|all|go|let\'?s|herkes|hepiniz|odaklan\w*|yap[ıi]n|gidin|все|всем|давайте|давай|идите|'
                          r'летите|го|гоу|фокус\w*|фармите|качайтесь|качайте|займитесь|делайте)\b', re.I)
COMPANY_ORDERS = ('git', 'come', 'focus', 'hunt', 'halt', 'clan_focus')     # what a general may order the company's bots outside their clan
LAYOUT_SHARE = {'shield': 0.95, 'speed': 0.3, 'baseline': 0.6}
HUNT_SEC = GO_SEC
CLAN_FOCUS_SEC = FOCUS_SEC
_NAME = r"([\w.\-]{2,20}?)"
_HUNT_EN = re.compile(r"\b(?:hunt|kill|get|find|destroy|attack|chase|murder|take out|go after)\s+(?:down\s+)?(?:the\s+)?(?:player\s+)?([\w.\-]{2,20})", re.I)
_HUNT_EN_PERSON = re.compile(r"\b([\w.\-]{2,20})\s+(?:just\s+)?(?:destroyed|killed|shot|ganked|attacked|blew up|murdered|got)\s+me\b", re.I)
_HUNT_TR = re.compile(_NAME + r"(?:['’][a-zçğıöşü]*)?\s+(?:avla\w*|bulun|bul|öldür\w*|oldur\w*|yakalay\w*|gebert\w*|vurun)\b", re.I)
_HUNT_TR_PERSON = re.compile(_NAME + r"\s+beni\s+(?:öldürdü|oldurdu|vurdu|patlattı|patlatti)\b", re.I)
_HUNT_PERSON_VERB = re.compile(r"\b(destroyed|killed|shot|ganked|attacked|blew up|murdered)\s+me\b|\bbeni\s+(öldürdü|oldurdu|vurdu|"
                           r"patlatt[ıi])|\bменя\s+(убил|слил|сбил|завалил)\b|\b(убил|слил|сбил|завалил)\s+меня\b", re.I)
_HUNT_VERB = re.compile(r"\b(hunt|kill|get|find|destroy|chase|avla\w*|bulun|bul|öldür\w*|oldur\w*|убей\w*|убить|найди\w*|"
                        r"охоться|охотьтесь|атакуй\w*|валите|вали|слейте|слей|мочите|мочи)\b", re.I)
_HUNT_RU = re.compile(r"\b(?:убей|убейте|убить|найди|найдите|охоться на|охотьтесь на|атакуй|атакуйте|вали|валите|слей|слейте|мочи|мочите)"
                      r"\s+([\w.\-]{2,20})", re.I)
_HUNT_RU_PERSON = re.compile(r"\b([\w.\-]{2,20})\s+(?:меня\s+)?(?:убил|слил|сбил|завалил)(?:\s+меня)?\b", re.I)
_NOT_NAMES = {'enemies', 'enemy', 'players', 'player', 'aliens', 'alien', 'npcs', 'npc', 'them', 'him', 'her', 'it', 'the', 'all', 'everyone',
           'anyone', 'someone', 'somebody', 'us', 'you', 'me', 'my', 'our', 'some', 'any', 'those', 'these', 'that', 'this', 'down', 'pvp',
           'pve', 'more', 'on', 'in', 'at', 'to', 'out', 'ready', 'up', 'a', 'an', 'one', 'ones', 'now', 'there', 'here', 'lf-3', 'beni',
           'onu', 'onlari', 'hepsini', 'herkesi', 'dusmanlari', 'düşmanları', 'bir', 'bunu', 'şunu', 'sunu', 'bu', 'o', 'şu', 'su',
           'его', 'её', 'ее', 'их', 'всех', 'врага', 'врагов', 'мобов', 'моба', 'нпс', 'нпц', 'игрока', 'игроков', 'меня', 'тебя',
           'нас', 'вас', 'кого', 'это', 'там', 'тут', 'на', 'в', 'всё', 'все', 'пришельцев', 'чужих', 'он', 'она', 'они', 'кто'}
_CLAN_FOCUS = re.compile(r"\b(focus|prioriti[sz]e|target|go for|[öo]ncelik\w*|odaklan\w*|hedef al\w*|фокус\w*|приоритет\w*)\b", re.I)
_CLAN_AFTER = re.compile(r"\b(over|instead of|rather than|before|not|then|yerine|ya[çc]|ama|вместо|а не|потом|затем)\b", re.I)


def hunt_name(s, known=None, names=()):
    """The person's name in a hunt order ("hunt Kaan", "x destroyed me, find them", "Kaan'ı avlayın") or None. known(name): is there
    such a person (so that ordinary chat like "herkes düşman avlasın" is not taken for an order; if not given, any name is accepted).
    names: the known online names; while a hunt verb is present, the longest name in the text (player names can contain #, *, (),
    spaces, symbols: "#Platonik", "亗TÜRK亗"; live 2026-11-01)."""
    candidates = [m.group(1) for rx in (_HUNT_EN, _HUNT_TR, _HUNT_RU) for m in rx.finditer(s)]
    verb = _HUNT_VERB.search(s) or _HUNT_PERSON_VERB.search(s)
    if _HUNT_VERB.search(s):
        candidates += [m.group(1) for rx in (_HUNT_EN_PERSON, _HUNT_TR_PERSON, _HUNT_RU_PERSON) for m in [rx.search(s)] if m]
    for a in candidates:
        if a.lower() not in _NOT_NAMES and not SPC.MAP_RE.fullmatch(a) and (known is None or known(a)):
            return a
    if verb:
        lower = s.lower()
        for a in sorted((str(x) for x in names if len(str(x).strip()) >= 3), key=len, reverse=True):
            i = lower.find(a.lower())
            if i >= 0 and not (i and lower[i - 1].isalnum()) and not lower[i + len(a):i + len(a) + 1].isalnum():
                return a
    return None


def find_clan(s, own=None):
    """The clan mentioned in the text (tag [TAG] or name), or X for "X over Y"; your own clan excluded -> clan record or None."""
    import clan as KL
    after = _CLAN_AFTER.search(s)
    s = s[:after.start()] if after and after.start() > 2 else s
    en = None
    with KL.LOCK:
        clans = [c for c in KL.CLANS.values() if c['id'] != own]
    for c in clans:
        for rx in (r'\[\s*%s\s*\]' % re.escape(c.get('tag', '') or '\0'),
                   (r'(?<![\w])%s(?![\w])' % re.escape(c['tag'])) if len(c.get('tag', '')) >= 3 else None,
                   (r'(?<![\w])%s(?![\w])' % re.escape(c['name'])) if len(c.get('name', '')) >= 3 else None):
            m = re.search(rx, s, re.I) if rx else None
            if m and (en is None or m.start() < en[0]):
                en = (m.start(), c)
    return en[1] if en else None


def _items():
    """Short name -> loot: "lf-3", "sg3n-b02", "iris", "goliath" (ships without a design)."""
    out = {}
    for group in ('lasers', 'shield_generators', 'speed_generators', 'drones'):
        for loot in K.ITEMS[group]:
            out.setdefault(loot.rsplit('_', 1)[-1].lower(), loot)
    for loot in K.ships():
        out.setdefault(loot[len('ship_'):].lower(), loot)
    return out


_ITEMS = None


def find_item(text):
    global _ITEMS
    if _ITEMS is None:
        _ITEMS = _items()
        _ITEMS['rx'] = re.compile(r'(?<![\w-])(%s)(?![\w-])' % '|'.join(re.escape(k) for k in sorted(_ITEMS, key=len, reverse=True)), re.I)
    m = _ITEMS['rx'].search(text)
    return _ITEMS[m.group(1).lower()] if m else None


def parse(text, own_clan=None, known=None, names=()):
    """Clan order -> {'type', 'map'?, 'target'?, 'item'?, 'structure'?, 'number'?} or None (not an order: ordinary chat). own_clan: the clan of
    whoever gave the order (excluded in a clan focus); known: the function that checks the name in a hunt order exists (hunt_name)."""
    s = str(text or '')
    if s.rstrip().endswith('?'):
        return None                                      # a question is not an order ("gates?" "kim kapı yapar?")
    m = _NUMBER.search(s)
    count = (int(m.group(1)) if m.group(1).isdigit() else _NUMBER_WORDS.get(m.group(1).lower())) if m else None
    if not count:
        m = _NUMBER_RU.search(s)                         # "3 из вас", "трое на 4-4"
        w = (m.group(1) or m.group(3) or '') if m else ''
        count = int(w) if w.isdigit() else _NUMBER_WORDS.get(w.lower())
    e = {'number': count} if count else {}
    hm = SPC.MAP_RE.search(s)
    game_map = ('%s-%s' % (hm.group(1), hm.group(2).upper() if hm.group(2).isalpha() else hm.group(2))) if hm else None
    if _STOP.search(s):
        return dict(e, type='halt')
    for name, rx in _LAYOUT:
        if rx.search(s):
            return dict(e, type='structure', structure=name)
    item = find_item(s) if _BUY.search(s) or _SHIP_VERB.search(s) else None     # "nice goliath" is not an order
    if item:
        return dict(e, type='ship' if item.startswith('ship_') else 'al', item=item)
    if _CLAN_FOCUS.search(s):
        c = find_clan(s, own_clan)
        if c is not None:
            return dict(e, type='clan_focus', clan=c['id'])
    hunt = hunt_name(s, known, names)
    if hunt:
        return dict(e, type='hunt', target=hunt)
    if _DEFEND.search(s) and _US.search(s) and not game_map:
        return dict(e, type='us')
    if _COME.search(s) and not game_map:
        return dict(e, type='come')
    # a map with a hunt or alien job: "хант в 4-4" (PvP there), "охота на мобов в 4-4", "go farm npcs on 2-4" (aliens there)
    kind = next((name for name, rx in _FOCUS if name in ('pvp', 'grinding') and rx.search(s)), None) if game_map else None
    if game_map and (_DEFEND.search(s) or _COME.search(s) or kind or e.get('number')          # "трое на 4-4": a count with a map
                     or re.search(r"\b(everyone|all|herkes|hepiniz|все|всем)\b", s, re.I)):
        return dict(e, type='git', map=game_map, **({'focus': kind} if kind else {}))
    if _FOCUS_ORDER.search(s):
        for name, rx in _FOCUS:
            if rx.search(s):
                return dict(e, type='focus', target=name)
    return None


def base_map(profile):
    """The map of the clan's built (or being built) station, or None."""
    import cbs as CB
    import clan as KL
    k = KL.clan_of(profile)
    for source in (CB.shared(), profile):
        if source is None:
            continue
        for aid, a in ((source.d.get('cbs') or {}).get('asteroids') or {}).items():
            if (isinstance(a, dict) and a.get('owner') != 'rival' and a.get('state') in ('built', 'building')
                    and a.get('clan') in (None, (k or {}).get('id'))):
                ast = CB.ASTEROIDS.get(int(aid))
                if ast:
                    return int(ast['map'])
    return None


def will_obey(b, name, leader, now):
    p = 0.45 + 0.4 * b.o('loyalty') + 0.4 * b.memory.relation(name, now) + (0.15 if leader else 0) - 0.25 * b.mood['fatigue']
    return b.r.random() < RS.floor(name, p, now)            # a general is obeyed almost always (respect.py)


def ordered_by(b, name):
    """Is the bot carrying out an order of this person (a company bot outside their clan stops only for its own orderer's "stop")."""
    a = str(name or '').lower()
    for key in ('order', 'hunt_order', 'clan_focus'):
        if str((b.k.get(key) or {}).get('who') or '').lower() == a:
            return True
    return str(((b.k.get('intent') or {}).get('plan') or {}).get('name') or '').lower() == a


def apply(y, b, e, name, person, now):
    """An order on one bot -> (template, fields). If it does not obey: ('order_refuse', {})."""
    kind = e['type']
    if kind == 'halt':
        b.k['intent'] = None
        b.k.pop('order', None)
        b.k.pop('hunt_order', None)
        b.k.pop('clan_focus', None)
        b.next_decision = now
        return 'order_done', {}
    if kind == 'structure':
        b.k['structure'] = e['structure']
        b.loadout_changed()
        return 'order_done', {}
    if kind in ('al', 'ship'):
        if b.k['gear'].get('ship') == e['item']:
            return 'order_done', {}
        b.k['savings'] = e['item']                      # shopping saves up only for that (shopping.candidate)
        b._candidates = None
        if kind == 'ship':
            family = e['item'][len('ship_'):].split('-')[0]
            b.k['personality']['taste'] = family               # from now on it likes that ship family
        b.k['order'] = {'type': kind, 'item': e['item'], 'who': name, 't': now}
        return 'order_done', {}
    if kind == 'focus':
        B.force(b, e['target'], plan={}, pay=1.3, duration=FOCUS_SEC, now=now)
        b.k['order'] = {'type': 'focus', 'target': e['target'], 'who': name, 't': now}
        return 'order_done', {}
    if kind == 'hunt':
        from .goals import pvp as PV
        t = PV.find_target(y, e['target'])
        if t is None or t[0].lower() == name.lower() or t[0].lower() == b.name.lower():
            return 'order_refuse', {}
        if t[1] == b.company:
            return 'duel_same', {}                    # cannot attack its own company
        if t[3] is not None and t[3] == b.k.get('clan'):
            return 'order_refuse', {}                       # clan mate
        if not y.permission('pvp') or t[4] and not y.permission('attack_player') or b.level < (y.setting('pvp_level', 6) or 1):
            return 'order_refuse', {}
        b.k['hunt_order'] = {'name': t[0].lower(), 'end_time': now + HUNT_SEC, 'who': name}
        B.force(b, 'pvp', plan={}, pay=1.6, duration=HUNT_SEC, now=now)
        return 'order_hunt', {'name': t[0]}
    if kind == 'clan_focus':
        import clan as KL
        c = KL.CLANS.get(e['clan'])
        if c is None or c['id'] == b.k.get('clan') or b.level < (y.setting('pvp_level', 6) or 1) or not y.permission('pvp'):
            return 'order_refuse', {}
        b.k['clan_focus'] = {'clan': c['id'], 'end_time': now + CLAN_FOCUS_SEC, 'who': name}
        B.force(b, 'pvp', plan={}, pay=1.0, duration=CLAN_FOCUS_SEC, now=now)
        return 'order_clan_focus', {'clan': c.get('tag') and '[%s]' % c['tag'] or c['name']}
    m = None
    if kind == 'git':
        from .agent_tools import _game_map
        m = _game_map(e['map'])
    elif kind == 'come':
        m = int(person.profile.d['position'].get('mapId', 0)) if person is not None else None
    elif kind == 'us':
        m = base_map(person.profile) if person is not None else None
        if m is None:
            return 'order_no_base', {}
    if not m or m not in K.MAPS or not K.can_enter(m, b.company, b.level) or not K.route(b.game_map, m, b.company, b.level):
        return 'cant_come', {}
    if kind == 'git' and e.get('focus') == 'grinding':          # "охота на мобов в 4-4": kills aliens on that map
        B.force(b, 'grinding', plan={'map': int(m)}, pay=1.6, duration=GO_SEC, now=now)
        b.k['order'] = {'type': 'git', 'focus': 'grinding', 'map': int(m), 'who': name, 't': now}
        return 'coming', {'map': H.name(m)}
    if kind == 'git' and e.get('focus') == 'pvp':               # "хант в 4-4": hunts the enemy company's pilots on that map
        if not y.permission('pvp') or b.level < (y.setting('pvp_level', 6) or 1):
            return 'order_refuse', {}
        B.force(b, 'pvp', plan={'map': int(m)}, pay=1.6, duration=GO_SEC, now=now)
        b.k['order'] = {'type': 'git', 'focus': 'pvp', 'map': int(m), 'who': name, 't': now}
        return 'coming', {'map': H.name(m)}
    B.force(b, 'assist', plan={'map': int(m), 'name': name}, pay=1.6, duration=BASE_SEC if kind == 'us' else GO_SEC, now=now)
    b.memory.event(name, 'i_helped', now)
    return 'coming', {'map': H.name(m)}


def handle(y, channel, msg, who, listener, now):
    """From the chat engine: if a message in clan chat (or a whisper to the bot) is a clan order, carries it out and has the bots reply -> was it
    handled. A general's (respect.py) order also goes to the company's bots outside their clan: in company chat (respect.COMPANY_ORDER of them
    or the number given) and by whisper to such a bot; "stop" there stops only the bots carrying out their order."""
    if not y.permission('clan_order') or channel not in ('clan', 'whisper', 'company'):
        return False
    import clan as KL
    import community as TP
    from .goals import pvp as PV
    name = who.get('userId', '')
    if name.lower() in y.name_index:
        return False
    person = TP.find(name=name)
    kl = KL.clan_of(person.profile) if person is not None else None
    rk = RS.level(name, now)
    if (kl is None and not rk) or (channel == 'company' and not rk):
        return False
    names = [b.name for b in y.bots if b.online] + [k.name for k in TP.all_().values()]
    e = parse(msg, kl['id'] if kl is not None else None, lambda a: PV.find_target(y, a) is not None, names)
    if e is None:
        return False
    alive = [b for b in listener if b.online and b.dead_until <= now]
    members = [b for b in alive if kl is not None and b.k.get('clan') == kl['id']] if channel != 'company' else []
    scope, limit = 'clan', e.get('number')
    if not members:
        if not rk or e['type'] not in COMPANY_ORDERS:
            return False
        fac = int(person.profile.d['pilot'].get('factionId') or 0) if person is not None else int(who.get('factionId') or 0)
        from .interaction import BUSY_INSTANCE
        members = [b for b in alive if b.company == fac and not (b.target is not None and b.target.name in BUSY_INSTANCE)]
        if e['type'] == 'halt':
            members = [b for b in members if ordered_by(b, name)]
        scope = 'company'
        if e['type'] != 'halt':
            limit = e.get('number') or (RS.COMPANY_ORDER[rk] if channel == 'company' else 1)
    if not members:
        return False
    leader = kl is not None and kl['leader'] == name.lower()
    mate = lambda b: kl is not None and b.k.get('clan') == kl['id']
    order = sorted(members, key=lambda b: (not mate(b), -(b.o('loyalty') + b.memory.relation(name, now)) * b.r.uniform(0.8, 1.2)))
    accept = 0
    said = 'whisper' if channel == 'whisper' else channel
    for i, b in enumerate(order):
        if limit and accept >= limit:
            break
        if e['type'] == 'halt' or will_obey(b, name, leader, now):
            template, area = apply(y, b, e, name, person, now)
            accept += template not in ('cant_come', 'duel_same', 'order_refuse', 'order_no_base')
        else:
            template, area = 'order_refuse', {}
        if i < 4 or template == 'coming':                 # not everyone writes: the first few and those who set off
            y.speak(b, said, SPC.template(b, template, **area), recipient=name if channel == 'whisper' else None,
                    now=now + b.r.uniform(0.5, 3) * (i + 1), priority=True)
    y.log('   bots: %s order %s%s: %s -> %d/%d bots' % (scope, name, ' (rank %d)' % rk if rk else '', e, accept, len(members)))
    return True
