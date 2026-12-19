"""Play-with-friends test (multiplayer.py, shared_maps.py; no client):
- guest registration: version, password, key and registration check, temporary id (in the id fields) and its return, resuming with the
  same key, the guest limit, long polling (new version, waiting), leaving and the last state of the ended session;
- HTTP on the game port: info, login with a gzip body, wrong password, kicking out a guest only from local and with the key; a game
  connection with an unknown session is rejected;
- sessions: the server's player (local session) and a guest on the same normal map: shared aliens, seeing each other (ShipCreateCommand,
  not npc), the reflection of movement, the owners of the aliens, when a guest leaves his ship is removed and his last state is
  published; a gate map is not shared; the chat announcement only to the player himself.
No real profile is used.

Usage: python -I test_multi_player.py
"""
import gzip, http.client, http.server, json, os, socket, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
TMP = tempfile.mkdtemp(prefix='oo_friends_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import multiplayer as CO     # noqa: E402
import gm_console as GMC       # noqa: E402
import shared_maps as OH     # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

KEY = 'y' * 24
LOCAL = 'w' * 24                 # the session of the server's own player (the panel's token)
CO.configure(json.dumps({'password': 'hidden', 'max_count': 2, 'key': KEY, 'code': 'test', 'local': LOCAL}), lambda *a: None)


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()
        self.closed = False

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            with self.lock:
                self.msgs.append((name, f))

    def recv(self, n):
        return b''                    # run(): the connection closed -> the session closes

    def shutdown(self, how):
        self.closed = True

    close = lambda self: setattr(self, 'closed', True)

    def all(self, i, name):
        with self.lock:
            return [f for n, f in self.msgs[i:] if n == name]


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()
            return True
        time.sleep(0.05)
    return False


def new_profile(name, path=True):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json') if path else None)
    pr.d['pilot'].update(userName=name, level=10, clanId=0, clanTag='')
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'] + 1500, y=st['posY'] + 1500)    # 1-1: a normal map, outside the base
    pr.d['pilot']['factionId'] = st['type']
    return pr


class Player:
    def __init__(self, sid, addr='127.0.0.1'):
        self.sock = FakeSock()
        self.s = game.Session(self.sock, (addr, 0), wait=True)
        self.req('VersionRequest', version='x')
        self.req('LoginRequest', sessionID=sid)

    def ready(self):
        self.req('ReadyRequest', readyTypeStr='', readyType=1)
        assert wait_for(lambda: self.s.world and self.s.world.running)
        return self

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world


def login_body(pr, key, **kw):
    return dict({'version': CO.PROTOCOL, 'password': 'hidden', 'key': key, 'address': '10.0.0.5',
                 'profile': json.loads(json.dumps(pr.d))}, **kw)


# ------------------------------------------------------------------ guest registration
def save():
    host = new_profile('Sunucu')
    game.PROFILE = host
    seed = game.TEMPLATE.entry.get('seed')
    pr = new_profile('Misafir', path=False)
    original = pr.user_id
    pr.d['test_ids'] = {'who': original, 'sender_id': original, 'recipient_ids': [original, 7], 'credits': original, 'flag': True}
    assert CO.login(login_body(pr, KEY, version=99), '1.2.3.4', seed, host.user_id)[0] == 409
    assert CO.login(login_body(pr, KEY, password='wrong'), '1.2.3.4', seed, host.user_id)[0] == 403
    assert CO.login(login_body(pr, 'short'), '1.2.3.4', seed, host.user_id)[0] == 400
    # a wrong password is limited per address (the right password resets the counter): after the 5th wrong one the right one is also 429 until the lock ends; another
    # address is not affected. A non-ASCII password does not raise TypeError
    assert CO.login(login_body(pr, KEY, password='şifre'), '1.2.3.4', seed, host.user_id)[0] == 403
    for _ in range(CO.ATTEMPT_LIMIT - 1):
        assert CO.login(login_body(pr, KEY, password='wrong'), '1.2.3.4', seed, host.user_id)[0] == 403
    code, out = CO.login(login_body(pr, KEY), '1.2.3.4', seed, host.user_id)
    assert code == 429 and out['error'] == 'wait', (code, out)
    assert CO.login(login_body(pr, KEY, version=99), '1.2.3.5', seed, host.user_id)[0] == 409
    CO.FAILED['1.2.3.4'][1] = 0                                              # the lock ended
    corrupt = login_body(pr, KEY)
    del corrupt['profile']['position']
    code, out = CO.login(corrupt, '1.2.3.4', seed, host.user_id)
    assert code == 400 and out['error'] == 'profile', out
    code, out = CO.login(login_body(pr, KEY), '1.2.3.4', seed, host.user_id)
    assert code == 200 and not out['ongoing'] and CO.UID_LOWER <= out['uid'] < CO.UID_UPPER, out
    m = CO.find(out['session'])
    assert m and m.profile.user_id == out['uid'] and m.profile.user_id != host.user_id
    t = m.profile.d['test_ids']
    assert t['who'] == t['sender_id'] == out['uid'] and t['recipient_ids'] == [out['uid'], 7]
    assert t['credits'] == original and t['flag'] is True                 # kimlik olmayan alanlara dokunulmaz
    back = m.export()
    assert back['pilot']['userId'] == original and back['test_ids']['recipient_ids'] == [original, 7]
    # the same key: the same session continues
    code, again = CO.login(login_body(pr, KEY), '1.2.3.9', seed, host.user_id)
    assert code == 200 and again['ongoing'] and again['session'] == out['session'] and again['uid'] == out['uid']
    # limit (at most 2)
    assert CO.login(login_body(new_profile('Iki', False), 'b' * 20), 'x', seed, host.user_id)[0] == 200
    assert CO.login(login_body(new_profile('Uc', False), 'c' * 20), 'x', seed, host.user_id)[0] == 503
    # long polling: when there is no new version, when the time is up; at once when the record changes
    q = {'session': out['session'], 'key': KEY, 'version': str(m.version), 'wait': '0.3'}
    t0 = time.time()
    code, p = CO.poll_profile(q)
    assert code == 200 and 'profile' not in p and time.time() - t0 >= 0.25
    assert CO.poll_profile(dict(q, key='z' * 24))[0] == 404
    assert CO.poll_profile(dict(q, key='ğ' * 24))[0] == 404                # a non-ASCII key: not a TypeError
    threading.Timer(0.2, lambda: (m.profile.d["pilot"].update(credits=12345), setattr(m.profile, "dirty", True), m.profile.save())).start()
    t0 = time.time()
    code, p = CO.poll_profile(dict(q, wait='5'))
    assert code == 200 and time.time() - t0 < 3 and p['profile']['pilot']['credits'] == 12345, p.keys()
    assert p['profile']['pilot']['userId'] == original
    # leaving: the session ends, the last state can be fetched, the game cannot be entered; a place opens
    code, c = CO.exit({'session': out['session'], 'key': KEY}, game.close_session)
    assert code == 200 and c['finished'] and c['profile']['pilot']['userId'] == original
    assert CO.find(out['session']) is None
    code, p = CO.poll_profile(dict(q, version='0', wait='5'))
    assert code == 200 and p['finished'] and p['profile']['pilot']['credits'] == 12345
    assert CO.login(login_body(new_profile('Uc', False), 'c' * 20), 'x', seed, host.user_id)[0] == 200
    for x in CO.entries():
        CO.finish(x, game.close_session, 'test')
    CO.GUESTS.clear()
    print('guest registration: ok')


# ------------------------------------------------------------------ oyun portunda HTTP
def http_path():
    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(8)
    port = srv.getsockname()[1]

    def accept():
        while True:
            try:
                c, addr = srv.accept()
            except OSError:
                return
            threading.Thread(target=game.handle, args=(c, addr), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()

    def request(method, path, body=None, gz=False):
        h = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        data, hdr = None, {}
        if body is not None:
            data = json.dumps(body).encode('utf8')
            if gz:
                data, hdr['Content-Encoding'] = gzip.compress(data), 'gzip'
        h.request(method, path, data, hdr)
        r = h.getresponse()
        out = json.loads(r.read().decode('utf8'))
        h.close()
        return r.status, out
    try:
        game.PROFILE = new_profile('Sunucu')
        code, info = request('GET', '/misafir/bilgi')
        assert code == 200 and info['password'] and info['place'] and info['protokol'] == CO.PROTOCOL and info['pilot'] == 'Sunucu', info
        pr = new_profile('Uzak', path=False)
        assert request('POST', '/misafir/giris', login_body(pr, KEY, password='x'))[0] == 403
        code, out = request('POST', '/misafir/giris', login_body(pr, KEY), gz=True)
        assert code == 200 and CO.find(out['session']), out
        code, p = request('GET', '/misafir/profil?session=%s&key=%s&version=0&wait=0' % (out['session'], KEY))
        assert code == 200 and p['profile']['pilot']['userName'] == 'Uzak'
        assert request('POST', '/yonetim/kick', {'key': 'wrong' * 4, 'session': out['session'][:8]})[0] == 404
        assert request('POST', '/yonetim/kick', {'key': KEY, 'session': out['session'][:8]})[0] == 200
        assert CO.find(out['session']) is None
        assert request('GET', '/yok')[0] == 404
        # game connection: a login with an unknown session key is rejected (the connection closes)
        c = socket.create_connection(('127.0.0.1', port), timeout=5)
        c.sendall(P.frame(P.encode_message('LoginRequest', {'sessionID': 'unknown', 'userID': 1})))
        assert c.recv(100) == b''
        c.close()
    finally:
        srv.close()
        CO.GUESTS.clear()
    print('HTTP on the game port: ok')


# ------------------------------------------------------------------ shared map
def shared():
    host = new_profile('Sunucu')
    game.PROFILE = host
    pr = new_profile('Misafir', path=False)
    pr.d['position'].update(x=host.d['position']['x'] + 300, y=host.d['position']['y'])
    code, out = CO.login(login_body(pr, KEY), '10.0.0.7', game.TEMPLATE.entry.get('seed'), host.user_id)
    assert code == 200
    m = CO.find(out['session'])
    assert Player(LOCAL, addr='10.0.0.7').sock.closed           # the server's player only from this computer
    assert Player('localtest').sock.closed                     # no fixed session (over a tunnel connections appear from 127.0.0.1)
    a = Player(LOCAL)
    b = Player(out['session'], addr='10.0.0.7')
    try:
        assert a.s.profile is host and b.s.profile is m.profile and m.session is b.s
        assert b.s.social.chat_host == '10.0.0.5:%d' % CO.CHAT_PORT      # chat: the address the guest connected to
        a.ready()
        b.ready()
        assert a.w.shared is b.w.shared and a.w.npcs is b.w.npcs and a.w.shared.members == [a.w, b.w]
        assert a.w.npcs, 'no alien on the map'
        # seeing each other: a non-npc ship, with its own id
        see = lambda o, uid: [f for f in o.sock.all(0, 'ShipCreateCommand') if f['userId'] == uid]
        assert wait_for(lambda: see(a, m.uid) and see(b, host.user_id)), 'the players do not see each other'
        f = see(b, host.user_id)[0]
        assert f['npc'] is False and f['userName'] == 'Sunucu' and f['typeId'] == host.d['ship']['typeId']
        # movement: MoveCommand to the other player
        i = len(b.sock.msgs)
        x, y = host.d['position']['x'], host.d['position']['y']
        a.req('MoveRequest', targetX=x + 200, targetY=y, positionX=x, positionY=y)
        assert wait_for(lambda: [f for f in b.sock.all(i, 'MoveCommand') if f['userId'] == host.user_id])
        assert not [f for f in a.sock.all(0, 'MoveCommand') if f['userId'] == host.user_id]
        # the aliens' owners are one of the two worlds; each alien has a single owner
        own = a.w.shared.owners(time.time() + 1)
        assert set(own) == set(a.w.npcs) and set(own.values()) <= {a.w, b.w}
        # the chat announcement only to the player himself
        assert b.s.social.announcement('x') == 0
        # half-open connection: the guest reconnected before the old one closed -> the old world stops at once, once on the map
        b2 = Player(out['session'], addr='10.0.0.7')
        assert b.sock.closed and not b.w.running and a.w.shared.members == [a.w]
        b2.ready()
        assert a.w.shared.members == [a.w, b2.w]
        b.s.run()                                    # the old connection's read ends later: it does not touch the new session
        assert m.session is b2.s and a.w.shared.members == [a.w, b2.w] and b2.w.running
        b = b2
        # the leader runs the map event but the alien's drop belongs to the killer; the timed drifter's record is also with the leader (so it does not respawn)
        e, loot = a.w.event, 'resource_collectable_bifenon'
        assert e is b.w.event and e.w is a.w
        e.here = lambda now=None: [('trial', {'maps': [e.mc], 'drop': {'event_trial': {loot: 2}}})]
        n = types.SimpleNamespace(tip='event_trial', id=-1, d={'name': 'Trial'})
        assert [m for m in e.on_kill(n, 0, 0, w=b.w) if loot in str(m)]
        assert b.s.profile.resource(loot) >= 2 and not host.resource(loot)
        del e.here
        b.w.drifter_killed(types.SimpleNamespace(ab={'scheduled': '1|trial|0'}))
        assert '1|trial|0' in host.d['scheduled'] and '1|trial|0' in m.profile.d['scheduled']
        # GM console only for the server's player (even if the server's setting is on)
        import admin_mode as YM                      # the GM console reads the player's own save's setting (admin_mode._setting)
        get = YM.SET.get
        YM.SET.get = lambda k: True if k == 'gm_console' else get(k)
        try:
            assert 'CCInitCommand' in str(a.s.gm.handle('CCInitRequest', {}))
            refused = str(b.s.gm.handle('CCInitRequest', {}))
            assert 'CCInitCommand' not in refused and 'console is disabled' in refused
            assert host.ship_init()['dailyRank'] == GMC.ADMIN_RANK != m.profile.ship_init()['dailyRank']
        finally:
            YM.SET.get = get
        # the guest left: his ship is removed, his last state is published, the server's player continues on the map
        lv = m.version
        b.s.run()
        assert m.session is None and m.version > lv and b.s not in game.SESSIONS
        assert a.w.shared.members == [a.w] and a.w.running
        assert wait_for(lambda: [f for f in a.sock.all(0, 'ShipRemoveCommand') if f['userId'] == m.uid])
        # reconnecting: the same record continues
        b2 = Player(out['session'], addr='10.0.0.7')
        assert b2.s.profile is m.profile and m.session is b2.s
        b2.s.run()
    finally:
        for o in (a, b):
            if o.w:
                o.w.stop()
        CO.GUESTS.clear()
    assert not OH.MAPS, OH.MAPS
    # a gate map is not shared; on a single-player server no map is shared
    assert all(str(k) not in game.SHARED for k in list(game.GALAXY.BY_MAP) + list(game.EKP.BY_MAP))
    assert '1' in game.SHARED
    print('shared map: ok')


# ------------------------------------------------------------------ the panel's guest side (panel/friends.py)
def panel_guest():
    sys.path.insert(0, os.path.join(HERE, '..', 'panel'))
    import friends as FR
    from saves import Saves
    from config import PanelConfig
    assert FR.PROTOCOL == CO.PROTOCOL
    assert FR.resolve_address(' http://192.168.1.20/ ') == ('192.168.1.20', 8081) and FR.resolve_address('ev.ornek.com:9000') == ('ev.ornek.com', 9000)
    for bad in ('', 'a b', '1.2.3.4:0', '1.2.3.4:99999', '-x'):
        try:
            FR.resolve_address(bad)
            raise AssertionError(bad)
        except FR.FriendError:
            pass
    assert [FR.ip_kind(x) for x in ('192.168.1.5', '10.0.0.2', '26.1.2.3', '100.101.1.1', '85.100.20.30')] == \
        ['local', 'local', 'radmin', 'tailscale', 'general']

    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(8)
    port = srv.getsockname()[1]

    def accept():
        while True:
            try:
                c, addr = srv.accept()
            except OSError:
                return
            threading.Thread(target=game.handle, args=(c, addr), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()

    class Manager:
        def __init__(self):
            self.web, self.stopped, self.close = None, 0, 0
            self.alive = False

        def start_guest_web(self, profile, slot, args):
            self.web = (profile, slot, args)

        def stop_servers(self):
            self.stopped += 1

        def client_alive(self):
            return self.alive

        def stop_client(self):
            self.close += 1

    root = os.path.join(TMP, 'panel')
    cfg = PanelConfig(os.path.join(root, 'panel.json'))
    saves = Saves(cfg, root=os.path.join(root, 'slots'), trash=os.path.join(root, 'trash'), legacy=os.path.join(root, 'missing.json'))
    slot = 'guest'
    os.makedirs(saves.dir(slot))
    pr = new_profile('Misafir', path=False)
    original = pr.user_id
    with open(saves.profile(slot), 'w', encoding='utf8') as fh:
        json.dump(pr.d, fh)
    direction = Manager()
    friends = FR.Friend(cfg, saves, direction, lambda *a: None, 'test')
    saves.in_use = friends.in_use
    game.PROFILE = new_profile('Sunucu')
    address = '127.0.0.1:%d' % port

    def wait(state):
        assert wait_for(lambda: friends.m['state'] == state, 10), (friends.m['state'], friends.m['steps'])

    def local():
        return json.load(open(saves.profile(slot), encoding='utf8'))
    try:
        info = friends.attempt(address)
        assert info['compatible'] and info['password'] and info['pilot'] == 'Sunucu'
        try:
            friends.attempt('127.0.0.1:1')
            raise AssertionError('closed port')
        except FR.FriendError:
            pass
        # redirects are not followed (so the session and key do not go to another address)
        class Redirect(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header('Location', 'http://%s%s' % (address, self.path))
                self.end_headers()
            log_message = lambda self, *a: None
        yy = http.server.HTTPServer(('127.0.0.1', 0), Redirect)
        threading.Thread(target=yy.serve_forever, daemon=True).start()
        try:
            friends.attempt('127.0.0.1:%d' % yy.server_address[1])
            raise AssertionError('redirect was followed')
        except FR.FriendError:
            pass
        finally:
            yy.shutdown()
            yy.server_close()
        # a client with a different protocol is rejected (a version with the same protocol, COMPATIBLE, joins below; in 1.1.119 the list is empty: with 1.1.117)
        friends.killer(address, 'hidden', slot, '1.1.110', lambda: None)
        wait('error')
        assert '1.1.110' in friends.m['error'] and not CO.entries()
        # wrong password: no session opens
        friends.killer(address, 'wrong', slot, info['client'], lambda: None)
        wait('error')
        assert 'şifre' in friends.m['error'].lower() and not CO.entries() and direction.web is None
        # joining: backup, sending, web.py arguments, client
        opened = []
        FR.IST.COMPATIBLE = ("1.1.117",)
        friends.killer(address, 'hidden', slot, '1.1.117', lambda: opened.append(1))
        wait('in_game')
        assert opened and saves.in_use(slot) and saves.backup_files(slot)
        m = CO.entries()[0]
        assert direction.web[1] == slot and '--session=%s' % m.token in direction.web[2] and '--uid=%d' % m.uid in direction.web[2]
        assert '--remote=%s' % address in direction.web[2] and '--chat=127.0.0.1:%d' % CO.CHAT_PORT in direction.web[2]
        assert saves.meta(slot)['friend']['session'] == m.token
        # while the game saves it is written to the slot (with its own id)
        m.profile.d['pilot']['credits'] = 777
        m.profile.dirty = True
        m.profile.save()
        assert wait_for(lambda: local()['pilot']['credits'] == 777, 10)
        assert local()['pilot']['userId'] == original and friends.m['last_sync']
        # the client closed: the last state is written, the session ends, the web server closes
        m.profile.d['pilot']['credits'] = 888
        assert friends.client_closed()
        wait('finished')
        assert local()['pilot']['credits'] == 888 and direction.stopped and not saves.meta(slot).get('friend') and not saves.in_use(slot)
        assert not CO.entries()
        # an unfinished session (the panel closed): on the next join the last state on the server is taken
        friends.killer(address, 'hidden', slot, info['client'], lambda: None)
        wait('in_game')
        m = CO.entries()[0]
        m.profile.d['pilot']['credits'] = 999
        m.profile.dirty = True
        m.profile.save()
        assert wait_for(lambda: local()['pilot']['credits'] == 999, 10)
        m.profile.d['pilot']['credits'] = 1234
        m.profile.dirty = True
        m.profile.save()
        friends.m['session'] = None                      # the panel died: syncing stops, the session stays on the server
        friends.m['state'] = 'none'
        time.sleep(0.3)
        if local()['pilot']['credits'] == 1234:     # if syncing caught up with the last version, return the local file to the old version
            d = local()
            d['pilot']['credits'] = 999
            with open(saves.profile(slot), 'w', encoding='utf8') as fh:
                json.dump(d, fh)
            meta = saves.meta(slot)['friend']
            meta.update(version=meta['version'] - 1, file=[os.stat(saves.profile(slot)).st_mtime_ns, os.stat(saves.profile(slot)).st_size])
            saves.set_meta(slot, friend=meta)
        friend2 = FR.Friend(cfg, saves, direction, lambda *a: None, 'test')
        friend2.killer(address, 'hidden', slot, info['client'], lambda: None)
        assert wait_for(lambda: friend2.m['state'] == 'in_game', 10), friend2.m['steps']
        assert local()['pilot']['credits'] == 1234 and m.finished
        # if the local record changed afterwards (played alone), the state of the unfinished session is not written
        m2 = next(x for x in CO.entries())
        m2.profile.d['pilot']['credits'] = 5555
        m2.profile.dirty = True
        m2.profile.save()
        assert wait_for(lambda: local()['pilot']['credits'] == 5555, 10)
        m2.profile.d['pilot']['credits'] = 6666
        m2.profile.dirty = True
        friend2.m['session'], friend2.m['state'] = None, 'none'
        m2.profile.save()
        time.sleep(0.3)
        d = local()
        d['pilot']['credits'] = 42                  # played alone
        with open(saves.profile(slot), 'w', encoding='utf8') as fh:
            json.dump(d, fh)
        friend3 = FR.Friend(cfg, saves, direction, lambda *a: None, 'test')
        friend3.killer(address, 'hidden', slot, info['client'], lambda: None)
        assert wait_for(lambda: friend3.m['state'] == 'in_game', 10), friend3.m['steps']
        assert local()['pilot']['credits'] == 42 and m2.finished
        friend3.m['address'] = '127.0.0.1:1'             # when leaving the server could not be reached: the unfinished session's info stays
        friend3.detach()
        assert wait_for(lambda: friend3.m['state'] == 'finished', 10)
        assert (saves.meta(slot).get('friend') or {}).get('session') and friend3.m['not']
    finally:
        srv.close()
        CO.GUESTS.clear()
    print('the panel\'s guest side: ok')


def main():
    save()
    http_path()
    shared()
    panel_guest()
    print('ALL OK')


if __name__ == '__main__':
    main()
