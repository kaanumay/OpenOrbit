"""Mods on the game server (mods.py), with the example mod of docs/modding/example_mod:
- mod.json checks; data patches in files read with raw(), shared() and load(); the order mods < world; later mods win; protocol files stay out;
- a mod with a broken data file, broken code or unapproved code does not stop the server and is named in the log line;
- the web server's do_img/ images from a mod, only from its own folder;
- data.py, its imports from the mod's folder, and the data back as it was if it fails;
- events, requests and messages changed or stopped, chat commands, patches to functions (undone when a mod's setup fails), other mods;
- a full session: the portal at the home station, the jump, three waves, rewards, the mod's save data, the way home; an error in a mode's
  method and the text channel to the client's part.

Usage: python -I test_mods.py
"""
import json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
TMP = tempfile.mkdtemp(prefix='oo_mods_')
EXAMPLE = os.path.join(HERE, '..', '..', 'docs', 'modding', 'example_mod')


def make(name, files, code=True, settings=None, **about):
    """A mod folder in TMP -> its OO_MODS entry."""
    d = os.path.join(TMP, name)
    for rel, text in dict({'mod.json': json.dumps(dict({'id': name, 'api': 1}, **about))}, **files).items():
        p = os.path.join(d, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf8') as fh:
            fh.write(text if isinstance(text, str) else json.dumps(text))
    return {'id': name, 'path': d, 'code': code, 'settings': settings or {}}


shutil.copytree(EXAMPLE, os.path.join(TMP, 'example-arena'))
SECOND = make('second', {
    'data/bank.json': {'/maximum': 77777}, 'data/booster.json': '{broken', 'data/protocol.json': {'/x': 1},
    'data/npc.json': {'/types/84/shield': 11, '/types/71/hp': 5, '/no/such/path': 1},
    'assets/do_img/global/test.png': 'image', 'secret.txt': 'no',
    'data.py': '''
from .values import HP
def change(file, data):
    if file == 'npc.json':
        for t in data['types'].values():
            if t.get('hp') == 1200: t['hp'] = HP
    if file == 'low.json':
        data.clear(); raise ValueError('half done')
''',
    'values.py': 'HP = 1300',
    'server.py': '''
from mods import Mode
class Faulty(Mode):
    def init(self): self.seen, self.events = [], []
    def portals(self, map_id, station): raise RuntimeError('faulty portals')
    def on_client(self, text): self.seen.append(text); self.send_client('answer ' + text)
    def on_join(self): self.events.append('join')
    def on_leave(self): self.events.append('leave')
    def on_action(self, kind, values): self.events.append(kind)
def setup(mod):
    mod.mode(Faulty)
    calls = mod.exports['calls'] = []
    @mod.on('kill')
    def kill(player, npc): player.fire('second:kill', npc.tip)
    @mod.on('second:kill')
    def own(player, tip): calls.append(tip)
    @mod.on('hit')
    def hit(player, damage, killer, player_id): calls.append(('hit', damage))
    @mod.on_request('AttackAbortLaserRequest')
    def request(player, f): calls.append('request'); return False
    @mod.on_message('MessageCommand')
    def message(player, f):
        text = f['messageModule']['message']
        if text['baseKey'] == 'secret': return False
        text['baseKey'] = text['baseKey'].replace('plain', 'changed')
        if text['baseKey'] == 'broken': text['baseKey'] = 'lost'; raise ValueError('faulty message')
    @mod.patch('bank.limit_for_test')
    def limit(original, a): return original(a) + 1
    @mod.patch('bank.Box.get')
    def get(original, box): raise ValueError('faulty patch')
    @mod.patch('bank.Box.make')
    def make(original, a): return original(a) * 2
'''})
os.environ['OO_MODS'] = json.dumps([
    {'id': 'example-arena', 'path': os.path.join(TMP, 'example-arena'), 'code': True, 'settings': {'strength': 2}}, SECOND,
    make('unapproved', {'server.py': 'raise SystemExit("must not run")'}, code=False),
    make('crash', {'server.py': 'def setup(mod):\n    mod.patch("bank.limit_for_test")(lambda o, a: 0)\n    import no_such_module'}), {'id': 'gone', 'path': os.path.join(TMP, 'gone'), 'code': True}])
WORLD = os.path.join(TMP, 'world.json')
with open(WORLD, 'w', encoding='utf8') as fh:
    json.dump({'name': 'Test', 'patches': {'npc.json': {'/types/71/hp': 6}}}, fh)
os.environ['OO_WORLD'] = WORLD

import mods as M              # noqa: E402
import test_pve_modes as T    # noqa: E402  (its session helpers: the module's own tests run only as a script)
import bank, game_data as GD, web      # noqa: E402


class Box:
    def get(self):
        return 'own'

    @staticmethod
    def make(a):
        return a


bank.limit_for_test, bank.Box = (lambda a: a), Box


def about():
    ok = M.read(os.path.join(TMP, 'example-arena'))
    assert ok['name'] == 'Example Arena' and ok['requires'] == [] and ok['api'] == 1, ok
    for bad in ({'id': '../x'}, {'id': 'Up'}, {'id': 'x1', 'api': M.API + 1}, {'id': 'x1', 'api': '1'}, {'id': 'x1', 'api': 1, 'requires': 'a'},
                {'id': 'x1', 'api': 1, 'settings': {'a': {'type': 'number', 'default': 'x'}}}):
        make('bad', {'mod.json': bad})
        try:
            M.read(os.path.join(TMP, 'bad'))
        except M.ModError:
            continue
        raise AssertionError('accepted: %r' % bad)
    print('ok  mod.json')


def data():
    assert bank.B['maximum'] == 77777                         # read at import with raw(); the later mod wins
    types = GD.shared('npc.json')['types']
    assert types['84']['hp'] == 1300 and types['84']['shield'] == 11 and types['example_guard']['name'] == 'Arena Guard' and types['example_guard']['model'] in types
    assert types['71']['hp'] == 5 and GD.load('npc.json')['types']['71']['hp'] == 6
    assert M.patches('protocol.json') == []
    assert len(GD.raw('low.json')) > 1         # data.py failed half way: the data as before it
    M.patches('booster.json')                                 # not valid JSON: skipped, named in the log line
    print('ok  data: mods < world, later mods win')


def images():
    assert web.cdn_file('do_img/global/test.png')[1] == b'image'
    assert M.web_file('do_img/../../secret.txt') is None and M.web_file('secret.txt') is None
    print('ok  web images')


def session():
    log = []
    assert [m.id for m in M.load(log.append)] == ['example-arena', 'second'], M.summary()
    s = T.Session(T.new_profile('mods', map_id=1))
    assert T.wait_for(lambda: s.w and s.w.running)
    arena = next(x.player for x in s.s.extra.mods if isinstance(x.player, M.Mode) and x.mod.id == 'example-arena')
    g = next(g for g in s.w.gates + s.w.extra_gates if g.get('gate') == 'mod')
    assert any(f.get('gateId') == g['gateId'] for t, n, f in s.sock.msgs if n == 'JumpgateCreateCommand')
    s.s.change_map(g['target'], g)
    s.ready()
    assert T.wait_for(lambda: s.w and s.w.running and int(s.w.map_id) == 474) and s.w.gate
    T.time.sleep(4)                                       # a map of one of the game's own modes sends a player without a match home after 2 s
    assert s.w and int(s.w.map_id) == 474
    ep, end = s.pr.d['pilot'].get('ep', 0), T.time.time() + 60
    while arena.store.get('won') != 1 and T.time.time() < end:
        w = s.w
        with w.lock:
            w.gate.t = 0                                     # no waiting between the waves
            for n in list(w.npcs.values()):
                if n.gate:
                    w.hit_npc(n.id, 10 ** 7, 1)
        T.time.sleep(0.1)
    assert arena.store == {'won': 1} and s.pr.d['mods'] == {'example-arena': {'won': 1}} and arena.kills == 16, (arena.store, arena.kills)
    assert s.pr.d['pilot'].get('ep', 0) > ep
    assert T.wait_for(lambda: 'Arena cleared: 16 aliens' in s.sock.screen(0)) and 'Wave 3 / 3' in s.sock.screen(0)
    assert T.wait_for(lambda: s.pr.d['position']['mapId'] in (1, 5, 9), 10), s.pr.d['position']
    M.from_client(s.s, ['OOM', 'second', 'a', 'b'])
    faulty = next(x.player for x in s.s.extra.mods if isinstance(x.player, M.Mode) and x.mod.id == 'second')
    assert faulty.seen == ['a|b']
    assert any(f.get('message') == '0|OOM|second|answer a|b' for t, n, f in s.sock.msgs if n == 'LegacyModule')
    second = next(m for m in M.load() if m.id == 'second')
    assert second.exports['calls'].count('example_guard') == 11 and faulty.events[0] == 'join' and 'jump' in faulty.events, faulty.events
    print('ok  session: portal, waves, rewards, save data, home, client texts')


def interfaces():
    """Events, messages, requests, commands and patches of the 'second' mod on a new session."""
    s = T.Session(T.new_profile('mods2', map_id=1))
    assert T.wait_for(lambda: s.w and s.w.running)
    m = next(m for m in M.load() if m.id == 'second')
    p = next(x for x in m.players() if x.session is s.s)
    assert p.name == s.pr.d['pilot']['userName'] and p.map_id == 1 and m.other('example-arena') and not m.other('crash')
    i = len(s.sock.msgs)
    for text in ('secret', 'plain text', 'broken'):
        p.say(text)
    T.wait_for(lambda: 'broken' in s.sock.screen(i))
    assert s.sock.screen(i) == ['changed text', 'broken'], s.sock.screen(i)
    assert not M.request(s.s, 'AttackAbortLaserRequest', {}) and M.request(s.s, 'KeepAlive', {})
    assert bank.limit_for_test(1) == 2 and bank.Box().get() == 'own' and bank.Box.make(4) == 8       # the patch of 'crash' was taken back
    u = s.pr.d['pilot'].get('uridium', 0)
    p.gain(uridium=70)
    assert s.pr.d['pilot']['uridium'] == u + 70
    p.give('ammunition_laser_ucb-100', 10)
    a = p.spawn('example_guard', 2, prepare=lambda n: setattr(n, 'marked', True))
    assert len(a) == 2 and all(n.id in s.w.npcs and n.marked for n in a)
    with s.w.lock:
        s.w.hurt_hero(50, a[0])
    assert ('hit', 50) in m.exports['calls'], m.exports['calls'][-3:]
    assert M.chat(s.s, '/arena go') and not M.chat(s.s, '/unknown') and not M.chat(s.s, 'arena')
    assert T.wait_for(lambda: p.map_id == 474, 5)
    s.s.extra.close()
    assert next(x.player for x in s.s.extra.mods if type(x.player).__name__ == 'Faulty').events[-1] == 'leave'
    print('ok  events, requests, messages, commands, patches, other mods')


def summary():
    t = M.summary()
    for part in ('unapproved (code not approved)', 'mod crash could not be loaded', 'no_such_module', 'data/booster.json', 'data.py: low.json'):
        assert part in t, (part, t)
    assert '/no/such/path' in GD.summary(), GD.summary()
    print('ok  log line')


for test in (about, data, images, session, interfaces, summary):
    test()
print('OK')
sys.stdout.flush()
shutil.rmtree(TMP, ignore_errors=True)
os._exit(0)                 # the world threads of the session
