"""Mods: what a mod folder is, the mods that are on in this process, and the API their code uses. Guide for mod authors: docs/modding/README.md.

A mod is a folder in save/mods/<id>/ (the panel installs it and switches it on: panel/mod_store.py):
  mod.json       id, name, version, api, author, description, requires, settings
  assets/        images and sounds that replace the client's (panel/plugin/ModAssets.cs); assets/do_img/ replaces the web server's images
  data/*.json    patches to the files of data/, in the world files' format (JSON Pointer -> full value; game_data.apply)
  data.py        the same with code: change(file, data) gets every data file before the game reads it
  server.py      code on the game server: setup(mod). Events, game modes, chat commands, every message of the protocol, patches to any function
  client/*.dll   code in the client (panel/plugin/Modding.cs)
The panel gives the servers the mods that are on in the OO_MODS environment variable: [{"id", "path", "code", "settings"}], in the order they
apply (a later one wins). code: the player approved exactly this code; otherwise data.py and server.py are not run. Without OO_MODS the game is
the standard one. Order: data/ < mods < the world (World Editor) < the game settings.
An error in a mod's function goes to gs.log with the mod's name and the game goes on. The panel uses this module too (read): standard library only.
"""
import copy, importlib, importlib.util, inspect, json, os, re, sys, traceback, zlib

API = 1                                 # raised when the API changes in a way that breaks mods
ID = re.compile(r'^[a-z0-9][a-z0-9_-]{1,39}$')
NOT_DATA = frozenset({'protocol.json', 'protocol_read.json'})        # generated from the client: a changed table breaks the connection
TEXTS = {'name': 60, 'version': 40, 'author': 60, 'description': 500}
SETTING_TYPES = {'bool': bool, 'number': (int, float), 'text': str, 'choice': str}
EVENTS = ('join', 'leave', 'map', 'tick', 'kill', 'hit', 'death', 'action', 'client')      # what the game fires; mods can fire their own
_ENTRIES = None
_PATCHES = {}                           # file -> [(mod id, patches)]
_CHANGE = {}                            # mod id -> change of its data.py (None: it has none)
_MODS = None                            # the mods whose code runs (load)
_BROKEN = []                            # (mod id, error): for the log


class ModError(ValueError):
    """The folder is not a usable mod."""


def _setting(key, s):
    """A checked entry of mod.json's settings: {type, default, name, help[, min, max | choices]}."""
    kind = s.get('type') if isinstance(s, dict) else None
    if not re.match(r'^[A-Za-z0-9_]{1,40}$', key) or kind not in SETTING_TYPES:
        raise ModError('mod.json: setting "%s" needs a "type": %s' % (key, ', '.join(SETTING_TYPES)))
    out = {'type': kind, 'default': s.get('default'), 'name': str(s.get('name') or key)[:80], 'help': str(s.get('help') or '')[:300]}
    if kind == 'choice':
        out['choices'] = [str(c) for c in s.get('choices') or []][:50]
    for k in ('min', 'max'):
        if kind == 'number' and type(s.get(k)) in (int, float):
            out[k] = s[k]
    if clean_setting(dict(out, default=None), out['default']) != out['default'] or out['default'] is None:
        raise ModError('mod.json: the default of setting "%s" is not a valid value' % key)
    return out


def clean_setting(s, v):
    """The value if the setting can have it (a number is put within its limits), otherwise the default."""
    if not isinstance(v, SETTING_TYPES[s['type']]) or (s['type'] == 'number' and (isinstance(v, bool) or v != v)):
        return s['default']
    if s['type'] == 'choice':
        return v if v in s['choices'] else s['default']
    if s['type'] == 'number':
        return min(s.get('max', v), max(s.get('min', v), v))
    return v[:500] if s['type'] == 'text' else v


def read(folder):
    """The checked mod.json of a mod folder; ModError if it is not a mod this version can use."""
    try:
        with open(os.path.join(folder, 'mod.json'), encoding='utf-8-sig') as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        raise ModError('mod.json: %s' % e)
    if not isinstance(d, dict) or not ID.match(str(d.get('id') or '')):
        raise ModError('mod.json: "id" must be 2 to 40 characters of a-z, 0-9, - and _')
    if type(d.get('api')) is not int or d['api'] < 1:
        raise ModError('mod.json: "api" must be a number (now %d)' % API)
    if d['api'] > API:
        raise ModError('the mod needs a newer OpenOrbit (mod API %d, this version has %d)' % (d['api'], API))
    req, sets = d.get('requires') or [], d.get('settings') or {}
    if not isinstance(req, list) or not all(isinstance(r, str) and ID.match(r) for r in req):
        raise ModError('mod.json: "requires" must be a list of mod ids')
    if not isinstance(sets, dict):
        raise ModError('mod.json: "settings" must be an object')
    out = {'id': d['id'], 'api': d['api'], 'requires': req, 'settings': {k: _setting(k, s) for k, s in sets.items()}}
    for k, n in TEXTS.items():
        out[k] = ' '.join(str(d.get(k) or '').split())[:n]
    out['name'] = out['name'] or d['id']
    return out


def entries():
    """The mods that are on, from OO_MODS."""
    global _ENTRIES
    if _ENTRIES is None:
        try:
            _ENTRIES = [m for m in json.loads(os.environ.get('OO_MODS') or '[]') if os.path.isdir(m['path'])]
        except (ValueError, TypeError, KeyError) as e:
            _ENTRIES = []
            _BROKEN.append(('OO_MODS', repr(e)))
    return _ENTRIES


def patches(file):
    """[(mod id, {JSON Pointer: value})] of the mods that are on to one data file ('shop' and 'upgrades': data/shop.json, data/upgrades.json)."""
    if file not in _PATCHES:
        out = []
        for m in entries() if file not in NOT_DATA else ():
            p = os.path.join(m['path'], 'data', file if file.endswith('.json') else file + '.json')
            if not os.path.isfile(p):
                continue
            try:
                with open(p, encoding='utf-8-sig') as fh:
                    d = json.load(fh)
                if not isinstance(d, dict):
                    raise ValueError('not an object of "/path": value')
                out.append((m['id'], d))
            except (OSError, ValueError) as e:           # one broken file must not keep the server from starting
                _BROKEN.append((m['id'], 'data/%s: %s' % (os.path.basename(p), e)))
        _PATCHES[file] = out
    return _PATCHES[file]


def _run(entry, file):
    """A mod's .py file as a module of the package openorbit_mod_<id>, so that "from . import other" works in it."""
    pack = 'openorbit_mod_' + entry['id'].replace('-', '_')
    if pack not in sys.modules:
        spec = importlib.util.spec_from_loader(pack, None, is_package=True)
        sys.modules[pack] = importlib.util.module_from_spec(spec)
        sys.modules[pack].__path__ = [entry['path']]
    return importlib.import_module('%s.%s' % (pack, file))


def _has_code(entry, file):
    return bool(entry.get('code')) and os.path.isfile(os.path.join(entry['path'], file))


def change(file, data):
    """The mods' changes to a data file that was just read, mod by mod: data/<file>, then data.py -> the changed data."""
    if file in NOT_DATA:
        return data
    import game_data
    for m in entries():
        for mod, p in patches(file):
            if mod == m['id']:
                game_data.apply(data, p, 'mod %s: %s' % (mod, file))
        if m['id'] not in _CHANGE:
            _CHANGE[m['id']] = None                      # also while data.py itself runs, and if it fails
            if _has_code(m, 'data.py'):
                try:
                    _CHANGE[m['id']] = _run(m, 'data').change
                except Exception:
                    _BROKEN.append((m['id'], 'data.py:\n%s' % traceback.format_exc()))
        if _CHANGE[m['id']]:
            before = copy.deepcopy(data)
            try:
                _CHANGE[m['id']](file, data)
            except Exception:                            # half changed: back to the state before this mod's code
                data = before
                if not any(b[0] == m['id'] and b[1].startswith('data.py: ' + file) for b in _BROKEN):
                    _BROKEN.append((m['id'], 'data.py: %s:\n%s' % (file, traceback.format_exc())))
    return data


def web_file(rel):
    """The file a mod gives in place of a do_img/ image of the web server, or None."""
    if not rel.startswith('do_img/'):
        return None
    for m in reversed(entries()):
        root = os.path.realpath(os.path.join(m['path'], 'assets', 'do_img'))
        p = os.path.realpath(os.path.join(root, *rel.split('/')[1:]))
        if os.path.normcase(p).startswith(os.path.normcase(root) + os.sep) and os.path.isfile(p):
            return p
    return None


# ------------------------------------------------------------------ the API of a mod's server.py
class Mod:
    """What setup(mod) gets: the mod itself, for all players. The methods that take a function also work as decorators."""

    def __init__(self, entry, log):
        self.id, self.folder = entry['id'], entry['path']
        self.settings = dict(entry.get('settings') or {})       # mod.json "settings" with the player's values (Mods page)
        self.exports = {}                                       # what other mods may use: other(id).exports
        self.modes, self.handlers, self.requests, self.messages, self.commands, self._undo = [], {}, {}, {}, {}, []
        self._log = log

    def log(self, text):
        self._log('   mod %s: %s' % (self.id, text))

    def data(self, file):
        """A data file as this server uses it (with the mods' and the world's changes): a copy."""
        import game_data
        return game_data.load(file)

    def mode(self, cls):
        """Adds a game mode or rule: a Mode subclass, one object per player."""
        if not (isinstance(cls, type) and issubclass(cls, Mode)):
            raise TypeError('mode() needs a subclass of mods.Mode')
        self.modes.append(cls)
        return cls

    def _add(self, table, key, fn):
        if fn is None:
            return lambda f: self._add(table, key, f)
        table.setdefault(key, []).append(fn)
        return fn

    def on(self, event, fn=None):
        """fn(player, ...) at an event of EVENTS (their values: Mode's on_... methods) or at one that a mod fires (Player.fire)."""
        return self._add(self.handlers, event, fn)

    def on_request(self, name, fn=None):
        """fn(player, fields) before the game handles a message of the client; fields can be changed. Returning False: the game does not get it."""
        return self._add(self.requests, name, fn)

    def on_message(self, name, fn=None):
        """fn(player, fields) before a message goes to the client; fields can be changed. Returning False: it is not sent."""
        return self._add(self.messages, name, fn)

    def command(self, name, fn=None):
        """fn(player, args) when a player writes "/name args" in the chat; the others do not see the line."""
        return self._add(self.commands, name.lstrip('/').lower(), fn)

    def patch(self, target):
        """Replaces any function of the server: @mod.patch('world.World.hit_npc') def hit(original, world, ...). original(...) calls the function
        as it was (or the patch of an earlier mod). The server's insides are not part of the API: a patch may need work after an update."""
        def deco(fn):
            module, *path = target.split('.')
            main = sys.modules.get('__main__')              # the server runs game.py as __main__: a second import would be a second game
            owner = main if os.path.basename(getattr(main, '__file__', None) or '') == module + '.py' else importlib.import_module(module)
            for p in path[:-1]:
                owner = getattr(owner, p)
            before = inspect.getattr_static(owner, path[-1])
            kind = type(before) if isinstance(before, (staticmethod, classmethod)) else (lambda f: f)
            plain = getattr(before, '__func__', before)
            if not callable(plain):
                raise TypeError('%s is not a function' % target)
            inherited = isinstance(owner, type) and path[-1] not in vars(owner)
            setattr(owner, path[-1], kind(self._around(fn, plain)))
            self._undo.append((lambda: delattr(owner, path[-1])) if inherited else (lambda: setattr(owner, path[-1], before)))
            return fn
        return deco

    def _around(self, fn, before):
        def call(*a, **kw):
            done, failed = [], []

            def original(*x, **k):
                try:
                    r = before(*x, **k)
                except BaseException as e:
                    failed.append(e)
                    raise
                done.append(r)
                return r
            try:
                return fn(original, *a, **kw)
            except Exception as e:
                if any(e is f for f in failed):             # the game's own error, as without the patch
                    raise
                self.log('error in %s:\n%s' % (getattr(fn, '__qualname__', fn), traceback.format_exc()))
                return done[-1] if done else before(*a, **kw)
        call.__name__, call.__doc__, call.__wrapped__ = getattr(before, '__name__', 'call'), before.__doc__, before
        return call

    def other(self, mod_id):
        """Another mod that is on and whose code ran before this one (put it in "requires"), or None."""
        return next((m for m in _MODS or () if m.id == mod_id), None)

    def players(self):
        """The players on the server now, as this mod's Player objects."""
        main = sys.modules.get('__main__')
        game = main if hasattr(main, 'SESSIONS') else sys.modules.get('game')
        out = [_part(s, self) for s in list(getattr(game, 'SESSIONS', ()))]
        return [p.player for p in out if p]


class Player:
    """One player on the server, for one mod: what its functions get. Messages are (name, {field: value}) of the client's protocol
    (data/protocol.json). world, session: the server's own objects; everything is reachable through them, but they change without notice."""

    def __init__(self, mod, session):
        self.mod, self.session = mod, session

    # ---------------------------------------------------------------- the player
    @property
    def world(self):
        """The map the player is on (world.World), None between two maps."""
        return self.session.world

    @property
    def map_id(self):
        return int(self.session.profile.d['position']['mapId'])

    @property
    def position(self):
        return tuple(int(v) for v in self.world.hero_pos()) if self.world else None

    @property
    def pilot(self):
        """Level, name, company, money ... (a dict of the save; change money and points with gain)."""
        return self.session.profile.d['pilot']

    @property
    def name(self):
        return self.pilot.get('userName') or ''

    @property
    def store(self):
        """This mod's own dict in the player's save: JSON values only. After a change call save()."""
        return self.session.profile.d.setdefault('mods', {}).setdefault(self.mod.id, {})

    def save(self):
        self.session.profile.dirty = True

    def gain(self, ep=0, honor=0, credits=0, uridium=0):
        """Points and money, shown as a gain; negative values take away."""
        p = self.session.profile
        values = dict(ep=ep, honor=honor, credits=credits, uridium=uridium)
        tot = p.gain(**values)
        self.send(self.world.reward_msgs(tot, **values) if self.world else self.session.shop.money_msgs())

    def give(self, item, count=1, level=1):
        """An item, ammunition, ship, design, booster ... by its loot id ('ammunition_laser_ucb-100')."""
        self.send(self.session.shop.reward(item, count, level))
        self.save()

    # ---------------------------------------------------------------- messages
    def send(self, msgs):
        self.session.send(msgs, 'mod %s' % self.mod.id)

    def say(self, text, big=False):
        """A text on the player's screen."""
        import galaxy_gates
        self.send([galaxy_gates.screen(text, big=big)])

    def send_client(self, text):
        """A text to the mod's client part (ModContext.OnMessage). A client without the plugin or the mod ignores it."""
        from legacy_protocol import legacy
        self.send([legacy('0|OOM|%s|%s' % (self.mod.id, text))])

    def fire(self, event, *values):
        """Fires an event for this player: fn(player, *values) of every mod's on(event). Name it "<mod id>:<event>"."""
        fire(self.session, event, *values)

    def mode(self, cls):
        """The player's object of a Mode class (of any mod), or None."""
        return next((p.player for p in self.session.extra.mods if type(p.player) is cls), None)

    # ---------------------------------------------------------------- the world
    def after(self, seconds, fn, *values):
        """Calls fn(*values) later, unless the player leaves the map before."""
        w = self.world
        if w is not None:
            w.later(seconds, lambda: _guard(self.mod, fn, *values))

    def spawn(self, kind, count=1, x=None, y=None, prepare=None):
        """Aliens of a type of npc.json on the player's map, near the player if no place is given -> the aliens. prepare(npc) runs on each before it
        appears."""
        import galaxy_gates
        w = self.world
        with w.lock:
            px, py = self.position
            places = galaxy_gates.spread(px + 900 if x is None else x, py if y is None else y, count, w.map_w, w.map_h)
            return [w.spawn_npc_at(kind, a, b, prep=prepare) for a, b in places]

    def portal(self, number, x, y, target, design=1):
        """A portal to the map target, for the list that portals() returns; number: 0 to 99, unique in the mod."""
        return dict(gateId=1500000000 + zlib.crc32(self.mod.id.encode()) % 1000000 * 100 + number % 100, x=int(x), y=int(y), target=int(target),
                    designId=design, gate='mod')

    def travel(self, map_id, pos=None):
        """Takes the player to a map; pos: (x, y) or 'station', otherwise a random place."""
        w = self.world
        if w is not None:
            w.later(0.1, lambda: self.session.change_map(int(map_id), None, pos=pos or 'random'))

    def home(self):
        """Takes the player to their company's home map."""
        self.travel({1: 1, 2: 5, 3: 9}[self.pilot.get('factionId') or 1], 'station')

    def waves(self, waves, done, failed=None, scale=None):
        """Starts waves of aliens on the current map: call it at the event map. waves: [[[type, count], ...], ...], one list per wave. done():
        the last wave is cleared; failed(): the player was destroyed (repair only at the home station); scale(npc, wave): changes an alien that
        appears (pve_common.scale_npc)."""
        import pve_common
        self.world.gate = pve_common.Run(self.world, _Waves(self, waves, done, failed, scale), intro_sec=3, break_sec=5)


class Mode(Player):
    """A mod's game mode or rule: one object per player, so that it can keep the player's state. It has all of Player; every method below is
    optional."""

    def init(self):
        """The object was made, before the first event."""

    def portals(self, map_id, station):
        """The portals this mode adds to a map: [self.portal(...)]. station: (x, y) of the map's space station, or None."""

    def on_join(self):
        """The player is in the game (world is ready); on_map follows."""

    def on_leave(self):
        """The player's session ended."""

    def on_map(self, map_id):
        """The player's ship is on a map (world is ready)."""

    def on_tick(self, now):
        """About once a second."""

    def on_kill(self, npc):
        """The player destroyed an alien (npc.tip: its type in npc.json, npc.d: its values,
        npc.mover.pos(time.time()): where it was)."""

    def on_hit(self, damage, killer, player_id):
        """The player's ship takes damage from an alien (killer) or a player."""

    def on_death(self, killer, player_id):
        """The player's ship was destroyed."""

    def on_action(self, kind, values):
        """Anything the game counts for quests and achievements: 'box', 'loot', 'shot', 'damage', 'jump', 'quest', 'gate', 'level', 'spend' ..."""

    def on_client(self, text):
        """The mod's client part sent a text (ModContext.Send)."""


class _Waves:
    """Player.waves as the mode object of pve_common.Run."""

    def __init__(self, player, waves, done, failed, scale):
        self.key, self.name = 'mod', player.mod.id
        self.player, self.done, self.failed, self._scale = player, done, failed, scale
        self.list = [{'groups': [list(w)]} for w in waves]

    def waves(self):
        return self.list

    def wave_count(self):
        return len(self.list)

    def scale(self, n, i, spec):
        if self._scale:
            _guard(self.player.mod, self._scale, n, i)

    def wave_started(self, i):
        self.player.say('Wave %d / %d' % (i + 1, len(self.list)), big=True)

    def wave_done(self, i, now):
        if i + 1 == len(self.list):
            self.player.after(0.5, self.done)               # after the last alien's reward and on_kill (0.3 s)
        return 'pause'

    def on_death(self):
        if self.failed:
            _guard(self.player.mod, self.failed)
        return 0


# ------------------------------------------------------------------ the game server's side
def _guard(mod, fn, *a):
    """Calls a mod's function; an error goes to the log and None comes back."""
    try:
        return fn(*a)
    except Exception:
        mod.log('error in %s:\n%s' % (getattr(fn, '__qualname__', fn), traceback.format_exc()))
        return None


class _Part:
    """A mod's Player or Mode object in a session, as a system of extra_events.ExtraEvents."""

    def __init__(self, player, handlers):
        self.player, self.handlers, self.mod, self.joined = player, handlers, player.mod, False

    def fire(self, event, *a):
        if isinstance(self.player, Mode):
            fn = getattr(self.player, 'on_' + event, None) if event in EVENTS else None
            if fn:
                _guard(self.mod, fn, *a)
        for fn in self.handlers.get(event, ()):
            _guard(self.mod, fn, self.player, *a)

    def portals(self, map_id, station):
        if isinstance(self.player, Mode):
            return _guard(self.mod, self.player.portals, int(map_id), (station['posX'], station['posY']) if station else None) or []

    def attach(self, world):
        world.damage_hooks.append(lambda w, damage, killer, player: self.fire('hit', damage, killer, player))
        world.death_hooks.append(lambda w, killer, player: self.fire('death', killer, player))
        if not self.joined:
            self.joined = True
            self.fire('join')
        self.fire('map', int(world.map_id))

    def tick(self, now):
        self.fire('tick', now)

    def on_kill(self, w, n, x, y):
        self.fire('kill', n)

    def event(self, kind, values):
        if self.joined:                                     # not what the login itself counts: there is no world yet
            self.fire('action', kind, values)

    def close(self):
        self.fire('leave')


def load(log=print):
    """Runs the setup of the mods whose code is approved (once per process) -> [Mod]. A setup that fails leaves nothing of the mod."""
    global _MODS
    if _MODS is None:
        _MODS = []
        for e in entries():
            if not _has_code(e, 'server.py'):
                continue
            m = Mod(e, log)
            try:
                _run(e, 'server').setup(m)
                _MODS.append(m)
            except Exception:
                for undo in reversed(m._undo):
                    undo()
                _BROKEN.append((e['id'], 'server.py:\n%s' % traceback.format_exc()))
    return _MODS


def systems(session, log):
    """The parts of all mods for one player's session: first the one of the mod's functions, then its modes."""
    out = []
    for m in load(log):
        out.append(_Part(Player(m, session), m.handlers))
        for cls in m.modes:
            mode = _guard(m, cls, m, session)
            if mode is not None:
                _guard(m, mode.init)
                out.append(_Part(mode, {}))
    return out


def _parts(session):
    return getattr(getattr(session, 'extra', None), 'mods', ())


def _part(session, mod):
    return next((p for p in _parts(session) if p.mod is mod), None)


def fire(session, event, *a):
    for p in _parts(session):
        p.fire(event, *a)


def request(session, name, fields):
    """The mods' on_request functions for a message of the client -> whether the game handles it."""
    for m in _MODS or ():
        for fn in m.requests.get(name, ()):
            p = _part(session, m)
            if p and _guard(m, fn, p.player, fields) is False:
                return False
    return True


def outgoing(session, msgs):
    """The mods' on_message functions for the messages that go to a client -> the messages to send."""
    active = [m for m in _MODS or () if m.messages]
    if not active:
        return msgs
    out = []
    for name, fields in msgs:
        keep = True
        for m in active:
            for fn in m.messages.get(name, ()):
                p = _part(session, m)
                if p and keep:
                    new = copy.deepcopy(fields)             # the same message can go to several players; a failed function changes nothing
                    r = _guard(m, lambda: (fn(p.player, new),))
                    keep = r != (False,)
                    fields = new if r else fields
        if keep:
            out.append((name, fields))
    return out


def chat(session, text):
    """A chat line of the player -> whether it was a mod's command."""
    name, _, args = text[1:].partition(' ')
    found = False
    for m in (_MODS or ()) if text.startswith('/') else ():
        for fn in m.commands.get(name.lower(), ()):
            p = _part(session, m)
            if p:
                found = True
                _guard(m, fn, p.player, args.strip())
    return found


def from_client(session, parts):
    """OOM|<mod id>|<text> from the client plugin."""
    if len(parts) > 2:
        for p in _parts(session):
            if p.mod.id == parts[1]:
                p.fire('client', '|'.join(parts[2:]))


def summary():
    """Log line: the mods that are on and what could not be loaded."""
    def code(m):
        return any(os.path.isfile(os.path.join(m['path'], f)) for f in ('server.py', 'data.py'))
    out = 'mods: ' + (', '.join(m['id'] + ('' if m.get('code') or not code(m) else ' (code not approved)') for m in entries()) or 'none')
    return out + ''.join('\n   mod %s could not be loaded: %s' % x for x in _BROKEN)
