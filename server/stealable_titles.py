"""The 18 transferable titles (Master of the Orbit ... The Legend; official forum, thread 882 "Titles FAQ" and its update of 2023-08-30).

Rules (forum): there is one of each on the server. Whoever destroys the alien or the pilot wearing one gets it (own company too); a pilot
destroyed by an alien loses it to that alien. A pilot loses a title to a random alien on a random map after 48 h without logging in or more
than 2 h at a time in a DMZ. The first 48 h are free, then 8 daily quests are needed in every 48 h. In a Galaxy Gate a death does not
cost the title (the time there counts as time in a DMZ); in an Invasion Gate, Team Deathmatch and Spaceball it does. The hold time runs
only online, outside DMZs and gates. A change of holder is announced to everyone.
Client: title keys title_1 ... title_18 (yellow: GameDefineSystem.GetTitleColor's default), "0|n|t|<unit>|<id>|<key>" puts one over a ship or an
alien, "0|n|trm|<unit>" removes it; texts log_msg_title_takeover, log_msg_title_playertakeover, log_title_is_secured, log_missions_to_retain_title.

Single-player adaptations: bot pilots hold and lose titles like players, but the daily quests and the DMZ time are not asked of them (they
do quests abstractly); a bot away from the player's map takes a title with the chance that the alien it destroyed was the carrier. A pilot
with several titles loses all of them at once. Death by radiation or a mine without an owner gives the title to a random alien.

The register is the server's, one for all players: in the profile of the server's own player (stealable_titles {id: record}). Record: owner
'npc' | 'player' | 'bot', name, map, since, and for an alien tip; for a bot uid, seen; for a player host (the server's own player; the others are known by
name, their id changes at every join), held (s), seen, window (start of the 48 h), grace, quests. The register's lock is a leaf: nothing
else is locked under it, so the bots' and the worlds' threads can use it. The sessions write it to the profile and send the messages (tick).
"""
import collections, copy, random, threading, time

import achievement as ACV
import community as TP
import game_data as DATA
import map_links as H
from legacy_protocol import legacy

DAY2 = 48 * 3600
LOGIN_SEC = DAY2                  # without a login
WINDOW_SEC = DAY2                 # the daily quests' window
QUESTS = 8                        # daily quests per window
REST_SEC = 2 * 3600               # at a time in a DMZ or a gate
TITLES = DATA.shared('titles.json')['titles']
KEYS = {int(k.split('_')[1]): k for k, t in TITLES.items() if t['kind'] == 'stealable'}
IDS = {k: i for i, k in KEYS.items()}
FIELD = 'stealable_titles'
SWEEP_SEC = 30
BOTS_WAIT_SEC = 180               # the bots load after the server starts: a title of theirs is not taken back before
SAVE_SEC = 60                     # times that only run on (seen, held) are written this often
LIVE_SEC = 5                      # a carrier that a player's map has shown in this time is out of the abstract bots' reach
CARRIER_DELAY = 2.0               # after a map opens (its aliens are created on the client first; like title_hunt)
NEWS_MAX = 3                      # announcements per second

ACV.TITLES.update(IDS)
ACV.TITLE_KEYS.update(KEYS)


# ---------------------------------------------------------------------------------------------------------------- aliens
def population(map_id):
    """[(alien type, count)] of an ordinary map (npc.json)."""
    m = DATA.shared('npc.json')['maps'].get(str(map_id)) or {}
    return [(str(x['tip']), x['count']) for x in m.get('npc') or [] if x['count'] > 0]


def maps():
    """Maps whose aliens can carry a title: every ordinary map with aliens of its own; not the Graveyard, LoW and 5-4 (a key or a random portal)."""
    return [m for m in H.NAMES if m not in (42, 94, 200) and population(m)]


def npc_name(tip):
    return str((DATA.shared('npc.json')['types'].get(str(tip)) or {}).get('name') or 'Alien').replace('|', ' ')


def on_alien(map_id=None, tip=None, now=None):
    """A title's record on an alien: of the given type and map, or a random one on a random map."""
    if map_id is None or not any(t == str(tip) for t, _n in population(map_id)):
        map_id = random.choice(maps())
        pop = population(map_id)
        tip = random.choices([t for t, _n in pop], [n for _t, n in pop])[0]
    return {'owner': 'npc', 'map': int(map_id), 'tip': str(tip), 'name': npc_name(tip), 'since': time.time() if now is None else now}


def on_player(p, host, map_id, now=None):
    now = time.time() if now is None else now
    return {'owner': 'player', 'host': bool(host), 'name': p.d['pilot'].get('userName', ''), 'map': int(map_id or 0), 'since': now, 'seen': now,
            'held': 0.0, 'window': now, 'grace': True, 'quests': 0}


def load(d):
    """The register in a profile's data -> {id (text): record}; a missing or damaged title starts on a random alien."""
    old = d.get(FIELD) if isinstance(d.get(FIELD), dict) else {}
    out = {}
    for tid in KEYS:
        r = old.get(str(tid))
        ok = isinstance(r, dict) and r.get('owner') in ('npc', 'player', 'bot') and isinstance(r.get('since'), (int, float))
        if ok and r['owner'] == 'npc':
            ok = any(t == r.get('tip') for t, _n in population(r.get('map')))        # the map lost this alien (another world, an update)
        if ok and r['owner'] == 'player':
            r = dict({'host': False, 'name': '', 'map': 0, 'seen': r['since'], 'held': 0.0, 'window': r['since'], 'grace': True, 'quests': 0}, **r)
        out[str(tid)] = copy.deepcopy(r) if ok else on_alien()
    return out


# ---------------------------------------------------------------------------------------------------------------- the register
class Register:
    def __init__(self, host):
        self.host = host                             # the profile of the server's own player
        self.lock = threading.RLock()
        self.titles = load(host.d)
        self.news = collections.deque(maxlen=50)     # (number, kind, name, map): the sessions announce the ones they have not yet
        self.count = 0
        self.live = {}                               # id -> last time a player's map had the carrier
        self.started = time.time()
        self.next_sweep = 0.0
        self.changed, self.saved = True, 0.0

    def is_mine(self, r, p):
        if r['owner'] != 'player':
            return False
        if r.get('host') or p is self.host:
            return bool(r.get('host')) and p is self.host
        return r['name'].strip().lower() == str(p.d['pilot'].get('userName', '')).strip().lower()

    def of_player(self, p):
        """[(id, record)] of the player, the latest one last."""
        with self.lock:
            return sorted(((int(t), r) for t, r in self.titles.items() if self.is_mine(r, p)), key=lambda x: (x[1]['since'], x[0]))

    def of_bots(self):
        """bot id -> title id (the latest one)."""
        with self.lock:
            rows = sorted((r['since'], int(t), r['uid']) for t, r in self.titles.items() if r['owner'] == 'bot')
        return {uid: t for _s, t, uid in rows}

    def put(self, tid, record):
        """The title changes hands and it is announced."""
        with self.lock:
            self.titles[str(tid)] = record
            self.live.pop(int(tid), None)
            self.count += 1
            self.news.append((self.count, record['owner'], record['name'], record['map']))
            self.changed = True

    def carried(self, mark):
        """Is an alien's mark (id, since) still right."""
        r = self.titles.get(str(mark[0]))
        return bool(r) and r['owner'] == 'npc' and r['since'] == mark[1]

    def take(self, mark, record):
        """The carrier was destroyed: the title goes to the new holder, once."""
        with self.lock:
            if not self.carried(mark):
                return False
            self.put(mark[0], record)
            return True

    def lose(self, tids, make):
        with self.lock:
            for t in tids:
                self.put(t, make())

    def sweep(self, now):
        """Holders who are gone: a pilot who has not logged in for 48 h, a bot that no longer exists or has been offline that long."""
        with self.lock:
            if now < self.next_sweep:
                return
            gap = now - self.next_sweep if self.next_sweep else 0.0
            self.next_sweep = now + SWEEP_SEC
            rows = [(t, r) for t, r in self.titles.items() if r['owner'] != 'npc']
        bots = TP.BOTS() if TP.BOTS is not None else {}
        with self.lock:
            for t, r in rows:
                if self.titles.get(t) is not r:
                    continue
                if r['owner'] == 'player':
                    if now - r['seen'] > LOGIN_SEC:
                        self.put(t, on_alien(now=now))
                    continue
                if now - self.started < BOTS_WAIT_SEC:
                    r['seen'] = now
                    continue
                k = bots.get(r['uid'])
                if gap > 10 * SWEEP_SEC or (k is not None and k.session is not None):          # nobody was connected: the bots' time stood still
                    r['seen'] = now
                if k is None or now - r.get('seen', now) > LOGIN_SEC:
                    self.put(t, on_alien(now=now))
                elif r['name'] != k.name:                  # renamed in the panel
                    r['name'], self.changed = k.name, True

    def save(self, now, force=False):
        """Into the profile (only from a session: the profile's lock is not taken by the bots' thread)."""
        with self.lock:
            if not force and not self.changed and now - self.saved < SAVE_SEC:
                return
            self.changed, self.saved = False, now
            data = copy.deepcopy(self.titles)
        with self.host.lock:
            self.host.d[FIELD] = data
            self.host.dirty = True


_register = None


def register():
    """The server's register, or None where there is no server (the panel's tools, a test without game.py)."""
    global _register
    host = getattr(TP.GAME, 'PROFILE', None)
    if host is None:
        return None
    if _register is None or _register.host is not host:
        _register = Register(host)
    return _register


def wear(st, have):
    """The achievement state after the held titles changed (have: ids, the latest one last): a new one is put on, after the loss of the one
    worn the title of before comes back. -> the new ids."""
    new = [t for t in have if t not in (st.get('stealable') or [])]
    if new:
        if st['title'] not in KEYS:
            st['title_before'] = st['title']
        st['title'] = new[-1]
    elif st['title'] in KEYS and st['title'] not in have:
        back = st.pop('title_before', -1)
        for k in st['titles']:
            ACV.title_id(k)                                   # an event title gets its id
        st['title'] = have[-1] if have else back if ACV.TITLE_KEYS.get(back) in st['titles'] else -1
    if have:
        st['stealable'] = list(have)
    else:
        st.pop('stealable', None)
    return new


def held_keys(p):
    """The transferable titles the player holds, the latest one last."""
    r = register()
    return [KEYS[t] for t, _r in r.of_player(p)] if r else []


def renamed(p, old, new):
    """A guest's new name (the server's own player is not known by name)."""
    r = register()
    if r is None:
        return
    with r.lock:
        for x in r.titles.values():
            if x['owner'] == 'player' and (p is r.host if x.get('host') else p is not r.host and x['name'].strip().lower() == str(old).strip().lower()):
                x['name'], r.changed = new, True


# ---------------------------------------------------------------------------------------------------------------- bots
def on_bot(bot, map_id, now=None):
    now = time.time() if now is None else now
    return {'owner': 'bot', 'uid': bot.uid, 'name': bot.name, 'map': int(map_id or 0), 'since': now, 'seen': now}


def bot_title(bot):
    """The key of the transferable title the bot wears, or None."""
    r = register()
    return KEYS.get(r.of_bots().get(bot.uid)) if r else None


def bot_killed_alien(bot, npc):
    """The bot destroyed (or had tagged) an alien on a player's map."""
    r, mark = register(), getattr(npc, 'stolen', None)
    if r and mark:
        r.take(mark, on_bot(bot, r.titles[str(mark[0])]['map']))


def bot_farmed(bot, tip, n):
    """n aliens of this type destroyed out of the players' sight: was the carrier among them."""
    r = register()
    if r is None:
        return
    now = time.time()
    with r.lock:
        for t, x in list(r.titles.items()):
            if x['owner'] != 'npc' or x['map'] != bot.game_map or x['tip'] != str(tip) or now - r.live.get(int(t), 0) < LIVE_SEC:
                continue
            count = dict(population(x['map'])).get(x['tip'], 1)
            if random.random() < 1 - (1 - 1.0 / count) ** n:
                r.put(t, on_bot(bot, x['map'], now))


def bot_destroyed(bot, by_bot=None, by_player=None, npc=None, map_id=None, w=None):
    """The bot was destroyed: its titles go to the pilot or the alien that did it. w: the player's map it happened on, if any."""
    r = register()
    if r is None or (w is not None and safe_death(w)):
        return
    with r.lock:
        tids = [t for t, x in r.titles.items() if x['owner'] == 'bot' and x['uid'] == bot.uid]
        if not tids:
            return
        m = bot.game_map if map_id is None else map_id
        if by_player is not None:
            r.lose(tids, lambda: on_player(by_player, by_player is r.host, m))
        elif by_bot is not None:
            r.lose(tids, lambda: on_bot(by_bot, m))
        else:
            to_killer(r, tids, npc, m)


def to_killer(r, tids, npc, map_id):
    """Destroyed by an alien: it wears the title from now on (npc: the alien, or only its type key). None or an alien that is not
    the map's own (a gate, a summoned one): a random alien."""
    tip = npc if isinstance(npc, str) else npc.tip if npc is not None else None
    for i, t in enumerate(tids):
        r.put(t, on_alien(map_id if tip else None, tip))
        x = r.titles[str(t)]
        if i == 0 and tip and not isinstance(npc, str) and x['tip'] == tip and x['map'] == int(map_id) and can_carry(npc):
            put_mark(npc, int(t), x['since'])


# ---------------------------------------------------------------------------------------------------------------- maps
def map_number(w):
    try:
        return int(w.map_id)
    except (TypeError, ValueError):
        return 0


def in_gate(w):
    """A gate or mode map (Galaxy Gate, event gate, LoW, Team Deathmatch)."""
    return getattr(w, 'gate', None) is not None or getattr(w, 'low', None) is not None or map_number(w) not in H.NAMES


def safe_death(w):
    """Does a death here leave the title: a gate, except the Invasion Gate and Team Deathmatch."""
    import invasion as IS
    import team_deathmatch as TDM
    return in_gate(w) and map_number(w) not in IS.MAPS and not isinstance(getattr(w, 'gate', None), TDM.Match)


def can_carry(n):
    return n.alive and n.bot is None and not n.gate and not n.summoned and not n.d.get('uncounted') and not n.d.get('friendly') \
        and not getattr(n, 'titles', None) and not getattr(n, 'stolen', None)             # titles: Pursuit of Prestige (title_hunt.py)


def put_mark(n, tid, since):
    """The alien wears the title; it is among its permanent visuals, so it goes out again whenever it comes into view (world.show)."""
    n.stolen = (tid, since)
    n.images = dict(getattr(n, 'images', None) or {}, title=title_line(n.id, tid))


def clear_mark(n):
    n.stolen = None
    n.images = {k: v for k, v in (getattr(n, 'images', None) or {}).items() if k != 'title'}


def title_line(uid, tid):
    return legacy('0|n|t|%d|%d|%s' % (uid, tid, KEYS[tid]))


def text(key, tid, **wild):
    """On-screen message with the title's name in the client's own language (replacementType 5: a text key)."""
    import galaxy_gates as GALAXY
    msg = GALAXY.screen('key:' + key, TITLE=KEYS[tid], **wild)
    for x in msg[1]['messageModule']['message']['wildCardReplacements']:
        if x['wildcard'] == '%TITLE%':
            x['replacementType']['typeValue'] = 5
    return msg


def is_daily(qid):
    """A daily quest: the Season Pass' or a quest giver's."""
    import quest as Q
    import season as SE
    q = Q.QUESTS.get(qid)
    if q:
        return (q.get('pool') or {}).get('type') == 'daily' or q.get('repeat') == 'daily'
    return (SE.MISSIONS.get(qid) or {}).get('type') == SE.DAILY


class StealableTitles:
    """The player's session (extra_events.py): its messages, its pilot's rules, the carriers on its map."""

    def __init__(self, profile, log=print):
        self.p, self.log = profile, log
        self.world = None
        self.attached = 0.0
        self.shown = {}                        # unit -> title id on the client (aliens and bots in view)
        self.rest_since = None                 # in a DMZ or a gate without a break since
        self.last = None
        self.told = None                       # the last announcement sent
        self.covered = lambda: False           # is a Prestige title over the ship instead (title_hunt.py)

    # ------------------------------------------------------------ the session's calls
    def attach(self, world):
        self.world, self.attached, self.shown = world, time.time(), {}
        world.death_hooks.append(self.hero_killed)
        return []

    def resend_msgs(self, world):
        if world is self.world:
            self.shown = {}
        return []

    def login_msgs(self):
        r = register()
        return [self.status(t, x, time.time()) for t, x in r.of_player(self.p)] if r else []

    def tick(self, now):
        r = register()
        if r is None:
            return []
        r.sweep(now)
        self.rules(r, now)
        msgs = self.own(r, now) + self.carriers(r, now) + self.news(r)
        r.save(now)
        return msgs

    def close(self):
        r = register()
        if r:
            r.save(time.time(), force=True)

    def on_kill(self, w, npc, x, y):
        r, mark = register(), getattr(npc, 'stolen', None)
        if not r or not mark or not r.take(mark, on_player(self.p, self.p is r.host, w.map_id)):
            return []
        self.log('   title %s taken from %s (%s)' % (KEYS[mark[0]], npc.d.get('name'), H.name(w.map_id)))
        return self.own(r, time.time()) + self.news(r)

    def hero_killed(self, w, killer, source_player):
        r = register()
        if r is None or safe_death(w):
            return []
        with r.lock:
            tids = [t for t, _x in r.of_player(self.p)]
            if not tids:
                return []
            if source_player is not None:
                r.lose(tids, lambda: on_player(source_player.p, source_player.p is r.host, w.map_id))
            elif getattr(killer, 'bot', None) is not None:
                r.lose(tids, lambda: on_bot(killer.bot, w.map_id))
            else:
                to_killer(r, tids, killer, w.map_id)
        self.log('   titles lost: %s' % ', '.join(KEYS[t] for t in tids))
        return self.own(r, time.time()) + self.news(r)

    def event(self, kind, kw):
        """A finished daily quest counts for every title held."""
        r = register()
        if r is None or kind != 'quest' or not is_daily(kw.get('id')):
            return []
        msgs = []
        with r.lock:
            for t, x in r.of_player(self.p):
                x['quests'] += 1
                r.changed = True
                if not x['grace'] and x['quests'] <= QUESTS:
                    msgs.append(self.status(t, x, time.time()))
        return msgs

    # ------------------------------------------------------------ the pilot
    def status(self, tid, x, now):
        """How long the title is secured, or how many daily quests it still needs."""
        if x['grace'] or x['quests'] >= QUESTS:
            return text('log_title_is_secured', tid, TIME=max(1, int(-(-(x['window'] + WINDOW_SEC - now) // 3600))))
        return text('log_missions_to_retain_title', tid, COUNT=QUESTS - x['quests'])

    def rules(self, r, now):
        """What costs the pilot a title besides being destroyed, and the hold time."""
        w = self.world
        dt = 0.0 if self.last is None else max(0.0, min(5.0, now - self.last))
        self.last = now
        resting = w is not None and (in_gate(w) or w.in_pvp_peace(*w.hero_pos()))
        self.rest_since = None if not resting else now if self.rest_since is None else self.rest_since
        with r.lock:
            for t, x in r.of_player(self.p):
                why = None
                if now - x['seen'] > LOGIN_SEC:
                    why = 'no login'
                elif self.rest_since is not None and now - max(self.rest_since, x['since']) >= REST_SEC:
                    why = 'too long in a DMZ or gate'
                while why is None and now >= x['window'] + WINDOW_SEC:
                    if not x['grace'] and x['quests'] < QUESTS:
                        why = 'daily quests'
                    x.update(window=x['window'] + WINDOW_SEC, grace=False, quests=0)
                    r.changed = True
                if why:
                    self.log('   title %s lost (%s)' % (KEYS[t], why))
                    r.put(t, on_alien(now=now))
                    continue
                x['seen'] = now
                x['name'] = self.p.d['pilot'].get('userName', '')
                if not resting and w is not None:
                    x['held'] += dt

    def own(self, r, now):
        """The titles won and lost since the last look (also while offline): the ship's title follows (wear)."""
        st = ACV.state(self.p)
        rows = r.of_player(self.p)
        have = [t for t, _x in rows]
        if have == (st.get('stealable') or []) and (st['title'] not in KEYS or st['title'] in have):
            return []
        with self.p.lock:
            before = st['title']
            new = wear(st, have)
            self.p.dirty = True
        msgs = [] if self.covered() or st['title'] == before else \
            [legacy('0|n|t|%d|%d|%s' % (self.p.user_id, st['title'], ACV.TITLE_KEYS[st['title']])) if st['title'] in ACV.TITLE_KEYS
             else legacy('0|n|trm|%d' % self.p.user_id)]
        return msgs + [self.status(t, x, now) for t, x in rows if t in new]

    # ------------------------------------------------------------ the map
    def carriers(self, r, now):
        """The titles on this map's aliens go to a living one of that type; what the client shows over the units in view follows."""
        w = self.world
        if w is None or now - self.attached < CARRIER_DELAY or in_gate(w):
            return []
        m, msgs = map_number(w), []
        with w.lock:
            npcs = [n for n in w.npcs.values() if n.alive]
            with r.lock:
                here = {int(t): x for t, x in r.titles.items() if x['owner'] == 'npc' and x['map'] == m}
                marked = set()
                for n in npcs:
                    mark = getattr(n, 'stolen', None)
                    if mark and (not r.carried(mark) or mark[0] in marked):
                        clear_mark(n)
                    elif mark:
                        marked.add(mark[0])
                types = {t for t, _n in population(m)}
                for t, x in here.items():
                    if t not in marked:
                        free = [n for n in npcs if n.tip in types and can_carry(n)]
                        free = [n for n in free if n.tip == x['tip']] or free
                        if not free:
                            continue
                        n = random.choice(free)
                        if n.tip != x['tip']:                    # none of that type is alive now
                            x['tip'], x['name'], r.changed = n.tip, npc_name(n.tip), True
                        put_mark(n, t, x['since'])
                    r.live[t] = now
            bots, shown = r.of_bots(), {}
            for n in npcs:
                if n.id not in w.visible:
                    continue
                t = bots.get(n.bot.uid) if n.bot is not None else (getattr(n, 'stolen', None) or (None,))[0]
                if t:
                    shown[n.id] = t
                if self.shown.get(n.id) != t:
                    msgs.append(title_line(n.id, t) if t else self.usual(n))
            self.shown = shown
        return msgs

    def usual(self, n):
        """The unit no longer has a transferable title: the bot's own title, or none."""
        line = None
        if n.bot is not None:
            from bot import appearance as GR
            line = GR.title_msg(n)
        return line or legacy('0|n|trm|%d' % n.id)

    def news(self, r):
        """Announcements since the last look (those of before the login are not repeated)."""
        with r.lock:
            told, self.told = self.told, r.count
            rows = [] if told is None else [x for x in r.news if x[0] > told][-NEWS_MAX:]
        return [legacy('0|A|STM|%s|%%NAME%%|%s|%%MAP%%|%s' % ('log_msg_title_takeover' if kind == 'npc' else 'log_msg_title_playertakeover',
                                                            name, H.name(m))) for _i, kind, name, m in rows]
