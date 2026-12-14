"""Multi-client test (extra clients with the other saves after the panel's PLAY; without a client):
- server (multiplayer.py): extra player registration; an invalid id, outside the save folder, the main save and the same pilot name are rejected; a save whose id
  is the same as the server player's gets a temporary in-memory id fixed per save, written to the file with the real id; a separate id
  does not change; when the same slot is added again the session continues;
- HTTP on the game port: guest off (403), /local/add and /local/remove only with the key, /local/session (web.py's question);
- sessions: the main player and the extra player on the same server (the main does not drop), only from this computer; seeing each other, the community (group, guide,
  whisper, mail) finds both; the payment button goes to the clicking client's session; reconnecting; on release the final state goes to the slot and the
  session ends;
- web.py: the ?session= login page (cookie), login.php the save's id / map, an unknown session does not fall to the main player, the language goes
  beside the save;
- panel (panel/multi_client.py): the main save, an open save, the limit, the server's rejection; the launch backup, arguments (?session=, window mode, its own
  log), releasing the save when the client closes and an early close; close, close all, periodic backup.
No real save is used (temporary folder).

Usage: python -I test_multi_client.py
"""
import http.client, json, os, socket, sys, tempfile, threading, time

TMP = tempfile.mkdtemp(prefix='oo_multi_client_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # paths.py: instead of the real save/
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
os.makedirs(os.path.join(TMP, 'logs'))
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.argv = ['game.py', os.path.join(TMP, 'logs')]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import multiplayer as CO     # noqa: E402
import world                  # noqa: E402
import payment as PAY            # noqa: E402
import community as TP         # noqa: E402
import paths as PTH          # noqa: E402
from player_profile import Profile     # noqa: E402

assert PTH.SAVES == os.path.join(TMP, 'save', 'slots')
KEY = 'k' * 24
LOCAL = 'w' * 24                 # the main player's session (the panel's token)
CO.configure(json.dumps({'address': '127.0.0.1', 'guest': False, 'key': KEY, 'code': 'test', 'local': LOCAL}), lambda *a: None)


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()
        self.closed = False

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            with self.lock:
                self.msgs.append((name, f))

    def recv(self, n):
        return b''

    def shutdown(self, how):
        self.closed = True

    close = lambda self: setattr(self, 'closed', True)

    def all(self, name):
        with self.lock:
            return [f for n, f in self.msgs if n == name]


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()
            return True
        time.sleep(0.05)
    return False


class Player:
    def __init__(self, sid, addr='127.0.0.1'):
        self.sock = FakeSock()
        self.s = game.Session(self.sock, (addr, 0), wait=True)
        self.s.on_packet('VersionRequest', 0, {'version': 'x'}, None)
        self.s.on_packet('LoginRequest', 0, {'sessionID': sid}, None)

    def ready(self):
        self.s.on_packet('ReadyRequest', 0, {'readyTypeStr': '', 'readyType': 1}, None)
        assert wait_for(lambda: self.s.world and self.s.world.running)
        return self


def slot(slot, name, uid=None, dx=1500):
    """save/slots/<slot>/profile.json: on 1-1, outside the base."""
    path = os.path.join(PTH.SAVES, slot, 'profile.json')
    pr = Profile(game.TEMPLATE.entry.get('seed'), path)
    pr.d['pilot'].update(userName=name, level=10, clanId=0, clanTag='')
    if uid:
        pr.d['pilot']['userId'] = uid
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'] + dx, y=st['posY'] + 1500)
    pr.d['pilot']['factionId'] = st['type']
    pr.save(force=True)
    with open(os.path.join(PTH.SAVES, slot, 'slot.json'), 'w', encoding='utf8') as fh:
        json.dump({'name': name.title()}, fh)
    return path


def disk(path):
    return json.load(open(path, encoding='utf8'))


SEED = game.TEMPLATE.entry.get('seed')
MAIN = slot('main', 'Sunucu')
TWO = slot('second', 'Ikinci', dx=1800)                  # the id is the seed's: the same as the main's
THREE = slot('third', 'Ucuncu', uid=123456, dx=2100)
SAME = slot('same', 'SUNUCU', uid=654321)                 # the same pilot name regardless of case
game.PROFILE = Profile(SEED, MAIN)


# ------------------------------------------------------------------ server: extra player registration
def save():
    host = game.PROFILE
    original = host.user_id
    d = disk(TWO)
    assert d['pilot']['userId'] == original
    d['test_ids'] = {'who': original, 'sender_id': original, 'recipient_ids': [original, 7], 'credits': original}
    json.dump(d, open(TWO, 'w', encoding='utf8'))
    extra = lambda save, route: CO.add_local({'record': save, 'route': route}, SEED, host)
    assert extra('A B', TWO)[0] == 400                                          # invalid save id
    os.makedirs(os.path.join(TMP, 'export'))
    export = os.path.join(TMP, 'export', 'profile.json')
    open(export, 'w').write(open(TWO, encoding='utf8').read())
    assert extra('export', export)[0] == 400                                    # outside the save folder
    assert extra('second', os.path.join(PTH.SAVES, 'second', 'yok.json'))[0] == 400
    code, out = extra('main', MAIN)
    assert code == 409 and out['error'] == 'main', out
    code, out = extra('same', SAME)
    assert code == 409 and out['error'] == 'name' and 'SUNUCU' in out['message'], out
    # the id is the same as the main's: temporary in memory (fixed per save), in the id fields; written to the file with the real id
    code, out = extra('second', TWO)
    assert code == 200 and not out['ongoing'] and CO.LOCAL_LOWER <= out['uid'] < CO.LOCAL_UPPER, out
    y = CO.find_local(out['session'])
    assert y and y.profile.user_id == out['uid'] and y.profile.original_uid == original and y.save == 'second'
    t = y.profile.d['test_ids']
    assert t['who'] == t['sender_id'] == out['uid'] and t['recipient_ids'] == [out['uid'], 7] and t['credits'] == original
    y.profile.d['pilot']['credits'] = 4242
    y.profile.save(force=True)
    d = disk(TWO)
    assert d['pilot']['userId'] == original and d['pilot']['credits'] == 4242 and d['test_ids']['recipient_ids'] == [original, 7]
    assert y.profile.user_id == out['uid']                                    # the in-memory id did not change
    # the same slot again (the client was reopened): the session continues
    code, again = extra('second', TWO)
    assert code == 200 and again['ongoing'] and again['session'] == out['session'] and again['uid'] == out['uid']
    # a separate id does not change
    code, o3 = extra('third', THREE)
    assert code == 200 and o3['uid'] == 123456 and CO.find_local(o3['session']).profile.temporary is None
    assert {x.save for x in CO.local_players()} == {'second', 'third'}
    # release: the final state goes to the slot, leaves the save; when added again the temporary id is the same
    assert CO.remove_local({'session': 'none'}, game.close_session)[0] == 404
    y.profile.d['pilot']['credits'] = 5151
    y.profile.dirty = True
    assert CO.remove_local({'session': out['session']}, game.close_session)[0] == 200
    assert CO.find_local(out['session']) is None and out['session'] not in CO.LOCAL_PLAYERS
    d = disk(TWO)
    assert d['pilot']['credits'] == 5151 and d['pilot']['userId'] == original
    code, o4 = extra('second', TWO)
    assert code == 200 and not o4['ongoing'] and o4['session'] != out['session'] and o4['uid'] == out['uid']
    for x in CO.local_players():
        CO.finish_local(x, game.close_session, 'test')
    assert not CO.LOCAL_PLAYERS
    print('extra player registration: OK')


# ------------------------------------------------------------------ HTTP on the game port
def open_server():
    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(8)

    def accept():
        while True:
            try:
                c, addr = srv.accept()
            except OSError:
                return
            threading.Thread(target=game.handle, args=(c, addr), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    return srv, srv.getsockname()[1]


def request(port, method, path, body=None):
    h = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    h.request(method, path, json.dumps(body).encode('utf8') if body is not None else None)
    r = h.getresponse()
    out = json.loads(r.read().decode('utf8'))
    h.close()
    return r.status, out


def http_path(port):
    assert request(port, 'GET', '/misafir/bilgi')[0] == 403                   # multi-client: a guest is not accepted
    assert request(port, 'POST', '/misafir/giris', {'key': KEY})[0] == 403
    body = {'record': 'second', 'route': TWO}
    assert request(port, 'POST', '/local/add', body)[0] == 404                 # without a key
    assert request(port, 'POST', '/local/add', dict(body, key='y' * 24))[0] == 404
    code, out = request(port, 'POST', '/local/add', dict(body, key=KEY))
    assert code == 200 and out['session'], out
    code, o = request(port, 'GET', '/local/session?session=' + out['session'])
    assert code == 200 and o == {'uid': out['uid'], 'route': TWO, 'record': 'second'}, o
    assert request(port, 'GET', '/local/session?session=bilinmeyen')[0] == 404
    assert request(port, 'POST', '/local/remove', {'session': out['session']})[0] == 404     # without a key
    assert request(port, 'POST', '/local/remove', {'session': out['session'], 'key': KEY})[0] == 200
    assert request(port, 'GET', '/local/session?session=' + out['session'])[0] == 404
    print('HTTP on the game port: OK')


# ------------------------------------------------------------------ sessions
def sessions():
    host = game.PROFILE
    code, out = CO.add_local({'record': 'second', 'route': TWO}, SEED, host)
    assert code == 200
    y = CO.find_local(out['session'])
    assert Player(out['session'], addr='10.0.0.7').sock.closed               # the extra player only from this computer
    a = Player(LOCAL)
    b = Player(out['session'])
    try:
        assert a.s.profile is host and b.s.profile is y.profile and y.session is b.s and b.s.local is y
        assert not a.sock.closed and game.CURRENT is a.s                     # the main player does not drop
        a.ready()
        b.ready()
        assert a.s.world.shared is b.s.world.shared
        see = lambda o, uid: [f for f in o.sock.all('ShipCreateCommand') if f['userId'] == uid and f['npc'] is False]
        assert wait_for(lambda: see(a, y.uid) and see(b, host.user_id)), 'the players do not see each other'
        # community: group, guide, whisper and mail find both by name and id
        k = TP.all_()
        assert set(k) >= {host.user_id, y.uid} and k[y.uid].session is b.s and k[host.user_id].session is a.s, k
        assert TP.find(name='ikinci').session is b.s and TP.find(uid=host.user_id).session is a.s
        # the payment button: the connecting client's process is matched with the sessions' clients; if not found the main player
        a.s.client_pid, b.s.client_pid = 100, 200
        pid = [200]
        bp = PAY.connecting_pid
        PAY.connecting_pid = lambda addr, port: pid[0]
        try:
            assert game.payment_session(('127.0.0.1', 5000)) is b.s
            pid[0] = 100
            assert game.payment_session(('127.0.0.1', 5000)) is a.s
            pid[0] = 300
            assert game.payment_session(('127.0.0.1', 5000)) is a.s
        finally:
            PAY.connecting_pid = bp
        # reconnecting: the same save continues, the old connection is handed over
        b2 = Player(out['session'])
        assert b.sock.closed and y.session is b2.s and b2.s.profile is y.profile and not a.sock.closed
        b.s.run()                                    # the end of the old connection does not touch the new session
        assert y.session is b2.s
        b = b2
        # the connection dropped: the session continues (the client can be reopened), the slot is not released
        b.s.run()
        assert y.session is None and CO.find_local(out['session']) is y
        CO.tick(game.close_session)
        assert CO.find_local(out['session']) is y      # just dropped: not counted as idle
        # release while connected: the connection closes, the final state is written, cannot enter
        b = Player(out['session'])
        y.profile.d['pilot']['credits'] = 777
        y.profile.dirty = True
        close = lambda s: (s.close(), threading.Thread(target=s.run, daemon=True).start())
        assert CO.remove_local({'session': out['session']}, close)[0] == 200
        assert b.sock.closed and y.session is None and out['session'] not in CO.LOCAL_PLAYERS
        assert disk(TWO)['pilot']['credits'] == 777
        assert Player(out['session']).sock.closed
        assert set(TP.all_()) == {host.user_id}
    finally:
        for o in (a, b):
            if o.s.world:
                o.s.world.stop()
        CO.LOCAL_PLAYERS.clear()
    print('sessions: OK')


# ------------------------------------------------------------------ shared clan, ranking, company, CBS
def shared():
    """Two clients in the same universe: clan search, application and acceptance, members, leaving, diplomacy and the ships' relation; company counts,
    the Hall of Fame and the pilot card the same in both; company change; CBS asteroids shared (user 2026-10-24)."""
    import clan as KL
    import cbs as CBS
    import shop as SHOP
    KL.CLANS.clear()
    host = game.PROFILE
    host.d['pilot'].update(credits=10 ** 8, uridium=10 ** 6)
    code, out = CO.add_local({'record': 'second', 'route': TWO}, SEED, host)
    assert code == 200
    y = CO.find_local(out['session'])
    y.profile.d['pilot'].update(credits=10 ** 8, uridium=10 ** 6)
    a = Player(LOCAL).ready()
    b = Player(out['session']).ready()
    req = lambda o, name, **f: o.s.on_packet(name, 0, f, None)
    last = lambda o, name: (o.sock.all(name) or [None])[-1]
    try:
        req(a, 'FoundClanRequest', clanTag='ORT', clanDescription='', clanName='Ortak Klan')
        cid = last(a, 'FoundClanCommand')['clanId']
        assert last(a, 'FoundClanCommand')['success'] and host.d['pilot']['clanId'] == cid
        req(b, 'FoundClanRequest', clanTag='ort', clanDescription='', clanName='Baska')        # the tag is in another clan
        assert not last(b, 'FoundClanCommand')['success']
        # company affiliation in the leader's form (newFraction was being ignored): an application to a clan affiliated with another company is rejected
        edit = lambda fr: req(a, 'EditClanInfoRequest', newFraction=fr, clanTag='ORT', clanTS='', recruitingStatus=1, recuritingInfo=0,
                              clanName='Ortak Klan', clanHp=0)
        other = next(x for x in (1, 2, 3) if x != y.profile.d['pilot']['factionId'])
        edit(other)
        assert last(a, 'EditClanInfoCommand')['clanInfoCommand']['company'] == other
        req(b, 'ApplyClanRequest', clanId=cid, message='')
        assert last(b, 'ApplyClanCommand')['errorMsg']['enumBaseKey'] == SHOP.BASEKEY['err_clan_other_fractionID']
        edit(0)
        assert last(a, 'EditClanInfoCommand')['clanInfoCommand']['company'] == 0
        # the second client searches for the clan and sees it (before, each player saw only their own clan)
        req(b, 'ClanFilterSearchRequest', memberType=0, orderType=0, recruitionType=0, start=0, factionType=0, range=20, lookup='',
            rankType=0, desc=False)
        found = last(b, 'ClanFilterSearchInfoCommand')
        assert found['count'] == 1 and found['list'][0]['clanId'] == cid and found['list'][0]['clanLeaderName'] == 'Sunucu', found
        req(b, 'ShowClanInfoRequest', clanId=cid)
        assert last(b, 'ShowClanInfoCommand')['success']
        # application: reaches the leader's window; acceptance: becomes the second member (tag, window), the member list the same in both
        n = len(a.sock.msgs)
        req(b, 'ApplyClanRequest', clanId=cid, message='merhaba')
        ap = last(b, 'ApplyClanCommand')
        assert ap['success'] and ap['applyId']
        req(b, 'ApplyClanRequest', clanId=cid, message='yine')
        assert not last(b, 'ApplyClanCommand')['success']                                   # a second application to the same clan
        assert wait_for(lambda: any(nm == 'LoginInitClanCommand' for nm, f in a.sock.msgs[n:]))
        apps = last(a, 'LoginInitClanCommand')['clanAllInfoCommand']['clanApplyInfoListCommand']['applyClanInfoCommandList']
        assert [x['userName'] for x in apps] == ['Ikinci'] and apps[0]['clanApplyId'] == ap['applyId']
        req(b, 'LoginInitClanRequest')
        assert [c['clanId'] for c in last(b, 'LoginInitMyApplyCommand')['applyClanList']] == [cid]
        req(a, 'ApplyAcceptRequest', applyId=ap['applyId'])
        acc = last(a, 'ApplyAcceptCommand')
        assert acc['success'] and len(acc['command']['memberList']) == 2
        assert wait_for(lambda: last(b, 'JoinClanCommand'))
        assert y.profile.d['pilot']['clanId'] == cid and y.profile.d['pilot']['clanTag'] == 'ORT'
        assert last(b, 'ClanTagChangedCommand')['clanTag'] == 'ORT'
        req(a, 'LoginInitClanRequest')
        req(b, 'LoginInitClanRequest')
        ma = last(a, 'LoginInitClanCommand')['clanAllInfoCommand']
        mb = last(b, 'LoginInitClanCommand')['clanAllInfoCommand']
        names = lambda m: sorted(x['name'] for x in m['clanMemberInfoCommandList'])
        assert names(ma) == names(mb) == ['Ikinci', 'Sunucu'] and ma['clanInfoCommand']['memberCount'] == 2
        assert mb['clanApplyInfoListCommand']['applyClanInfoCommandList'] == []                # only the authorized see the applications
        # company, Hall of Fame and pilot card: the same numbers in both clients (before, each saw only itself)
        ca, cb = ma['companyDateInfoCommand'], mb['companyDateInfoCommand']
        assert ca == cb and ca['members'] == 2, (ca, cb)
        for o in (a, b):
            req(o, 'HallOfFameTopRequest', type=18)
            req(o, 'HallOfFameTopRequest', type=12)
        ha, hb = [f for f in a.sock.all('HallOfFameTopDataListCommand')][-2:], [f for f in b.sock.all('HallOfFameTopDataListCommand')][-2:]
        assert [r['userName'] for r in ha[0]['allRankList']] == [r['userName'] for r in hb[0]['allRankList']]
        assert len(ha[0]['allRankList']) == 2 and ha[0]['myRankList'][0]['userName'] == 'Sunucu'
        assert hb[0]['myRankList'][0]['userName'] == 'Ikinci'
        assert ha[1]['allRankList'] == hb[1]['allRankList'] and ha[1]['allRankList'][0]['userId'] == cid
        bio = a.s.pilot_bio([('InternalPilotBioUserProfileCommand', {'clanMemberCount': 0, 'clanRank': 0, 'ranking': 0, 'clanName': ''})],
                            uid=y.uid)[0][1]
        assert bio['clanMemberCount'] == 2 and bio['clanRank'] == 1 and bio['clanName'] == 'Ortak Klan', bio
        # the tag on the ship: the other client rebuilds the ship
        tag_of = lambda o, uid: [f['clanTag'] for f in o.sock.all('ShipCreateCommand') if f['userId'] == uid]
        assert wait_for(lambda: tag_of(a, y.uid) and tag_of(a, y.uid)[-1] == 'ORT'), tag_of(a, y.uid)
        # clan mail: what goes to a person only goes to them
        req(a, 'ClanSendMessageRequest', toUserId=y.uid, subject='subject', msgText='text')
        assert last(a, 'ClanSendMessageCommand')['success']
        req(b, 'LoginInitClanRequest')
        assert [m['subject'] for m in last(b, 'LoginInitClanCommand')['clanAllInfoCommand']['clanMessageInfoCommands']] == ['subject']
        req(a, 'LoginInitClanRequest')
        assert last(a, 'LoginInitClanCommand')['clanAllInfoCommand']['clanMessageInfoCommands'] == []
        # rights: a member cannot change the tax; the leader pays a member from the treasury
        req(b, 'ChangeClanTaxRequest', tax=5)
        assert not last(b, 'ChangeClanTaxCommand')['success']
        KL.CLANS[cid]['treasury'] = 5000
        c0 = y.profile.d['pilot']['credits']
        req(a, 'PayoutClanRequest', reason='', amount=2000, payoutUserId=y.uid)
        assert last(a, 'PayoutClanCommand')['success'] and y.profile.d['pilot']['credits'] == c0 + 1800
        # leaving: a clanless window, the tag empty; a single member in the leader
        req(b, 'LeaveClanRequest')
        assert last(b, 'LeaveClanCommand')['success'] and y.profile.d['clan'] is None and y.profile.d['pilot']['clanTag'] == ''
        assert last(b, 'LoginInitMyApplyCommand')
        assert list(KL.CLANS[cid]['members']) == ['sunucu']
        y.profile.d['clan_left_at'] = 0                      # after leaving no new clan can be founded for 48 hours (in the wiki_crafting test); removed for this flow
        # diplomacy: war on the second's clan -> the two ships with a war relation to each other (by the viewer)
        req(b, 'FoundClanRequest', clanTag='IKI', clanDescription='', clanName='Ikinci Klan')
        cid2 = last(b, 'FoundClanCommand')['clanId']
        treasury = KL.CLANS[cid]['treasury'] = KL.CLANS[cid]['treasury'] + KL.WAR_COST          # war declaration 500,000 (forum 127321)
        req(a, 'ClanNewDiplomacyRequest', diploClanID=cid2, diploForm=3, diploId=0, status='', desc='', clanId=cid)
        assert last(a, 'ClanNewDiplomacyCommand')['success'] and KL.CLANS[cid]['treasury'] == treasury - KL.WAR_COST
        assert KL.relation(host, y.profile) == KL.relation(y.profile, host) == 3
        rel_of = lambda o, uid: [f['clanDiplomacy']['type'] for f in o.sock.all('ShipCreateCommand') if f['userId'] == uid]
        assert wait_for(lambda: rel_of(a, y.uid)[-1:] == [3] and rel_of(b, host.user_id)[-1:] == [3])
        # an alliance request is not possible during a war; the request to end the war: confirm
        req(b, 'ClanNewDiplomacyRequest', diploClanID=cid, diploForm=0, diploId=0, status='', desc='', clanId=cid2)
        assert last(b, 'ClanNewDiplomacyCommand')['success']
        rid = KL.CLANS[cid]['diplomacy_requests'][0]['id']
        req(a, 'ClanEditDiploOfferRequest', status='allow', diploId=rid)
        assert last(a, 'ClanEditDiploOfferCommand')['success'] and KL.relation(host, y.profile) == 0
        # company change: on X-1, 5,000 U; to the new company's X-1
        u0, fac = y.profile.d['pilot']['uridium'], y.profile.d['pilot']['factionId']
        new = 2 if fac != 2 else 3
        req(b, 'ChangeClanFirmaRequest', firma=new)
        assert last(b, 'ChangeClanFirmaCommand')['errorMsg']['enumBaseKey'] == SHOP.BASEKEY['err_clan_firmchange_closeQuest']
        y.profile.d['quests']['active'] = type(y.profile.d['quests']['active'])()        # when open quests are closed
        req(b, 'ChangeClanFirmaRequest', firma=new)
        r = last(b, 'ChangeClanFirmaCommand')
        assert r['success'] and r['firm'] == new and y.profile.d['pilot']['uridium'] == u0 - KL.COMPANY_CHANGE_COST, r
        assert wait_for(lambda: int(y.profile.d['position']['mapId']) == KL.X1[new])
        # CBS: the asteroids are the same record in both (rival, station)
        aid = sorted(CBS.ASTEROIDS)[0]
        assert a.s.cbs.ast(aid) is b.s.cbs.ast(aid)
        a.s.cbs.ast(aid).update(rival='Rakip', rival_progress=1.0, rival_company=1, rival_speed=0.0, rival_last=time.time())
        a.s.cbs.rival_build(aid, a.s.cbs.ast(aid), time.time())
        assert b.s.cbs.map_assets(aid) == a.s.cbs.map_assets(aid) and b.s.cbs.ast(aid)['owner'] == 'rival'
    finally:
        for o in (a, b):
            if o.s.world:
                o.s.world.stop()
        CO.LOCAL_PLAYERS.clear()
        KL.CLANS.clear()
    print('shared clan, ranking, company, CBS: OK')


# ------------------------------------------------------------------ web.py
def web_login(port):
    sys.argv = ['web.py', os.path.join(TMP, 'logs'), '--profile=' + MAIN, '--session=' + LOCAL]
    import web
    web.GAME_SERVER = '127.0.0.1:%d' % port
    code, out = CO.add_local({'record': 'third', 'route': THREE}, SEED, game.PROFILE)
    assert code == 200
    sid = out['session']
    assert web.session(None) == (LOCAL, MAIN, None) and web.session(LOCAL) == (LOCAL, MAIN, None)
    assert web.session(sid) == (sid, THREE, 123456)
    assert web.session('b' * 24) is None and web.session('<script>') is None
    n = web.login(None)
    assert n['success'] == 1 and n['sessionID'] == LOCAL and n['userID'] == game.PROFILE.user_id
    n = web.login(sid)
    assert n['success'] == 1 and n['sessionID'] == sid and n['userID'] == 123456 and json.loads(n['data'])['sessionID'] == sid
    assert web.login('b' * 24)['success'] == 0                              # an unknown session does not fall to the main player
    assert 'dosid=%s;' % sid in web.redirect_page(sid) and 'dosid=%s;' % LOCAL in web.redirect_page()
    assert 'dosid' not in web.redirect_page('b' * 24)
    # language: the extra client's goes beside its own save; an unknown session writes nowhere
    web.set_lang(b'lang=tr', sid)
    assert web.stored_lang(THREE) == 'tr' and web.stored_lang(MAIN) is None
    web.set_lang(b'lang=de', 'b' * 24)
    assert web.stored_lang(THREE) == 'tr' and web.stored_lang(MAIN) is None
    web.set_lang(b'lang=en')
    assert web.stored_lang(MAIN) == 'en' and web.stored_lang(THREE) == 'tr'
    assert web.login(sid)['lang'] == 'tr' and web.login()['lang'] == 'en'
    # login.php's cookie is empty: an extra session that has just arrived at internalWebGL in the browser (the clients share the browser storage, reading is
    # sometimes empty; live test 2026-10-30), it drops when logging in; a request with an old one and a filled cookie is not affected
    request = lambda c: type('Istek', (), {'headers': {'Cookie': c}})()
    web._browser[sid] = time.time()
    assert web.request_session(request('; PHPSESSID=' + LOCAL)) == LOCAL
    assert web.request_session(request('; PHPSESSID=')) == sid and web.request_session(request('; PHPSESSID='), entry=True) == sid
    assert not web.request_session(request('; PHPSESSID='))
    web._browser[sid] = time.time() - 60
    assert not web.request_session(request(''))
    # when the session is released (when the short retention ends) no entry
    CO.remove_local({'session': sid}, game.close_session)
    web._extra.clear()
    assert web.session(sid) is None and web.login(sid)['success'] == 0
    print('web login: OK')


# ------------------------------------------------------------------ payment: the connecting process
def connected_process():
    if os.name != 'nt':
        print('connecting process: skipped (not Windows)')
        return
    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    c = socket.create_connection(('127.0.0.1', port), timeout=3)
    s, addr = srv.accept()
    try:
        assert PAY.connecting_pid(addr, port) == os.getpid()
        assert PAY.connecting_pid(addr, port + 1) is None
    finally:
        for x in (c, s, srv):
            x.close()
    print('connecting process: OK')


# ------------------------------------------------------------------ panel: multi_client.py
class FakeProc:
    n = 9000

    def __init__(self, args, cwd=None):
        FakeProc.n += 1
        self.pid, self.args, self.code = FakeProc.n, args, None
        self.ev = threading.Event()
        self.terminated = False

    def poll(self):
        return self.code

    def wait(self):
        self.ev.wait()
        return self.code

    def finish(self, code=0):
        self.code = code
        self.ev.set()

    def terminate(self):
        self.terminated = True
        self.finish(1)


def panel_multi():
    sys.path.insert(0, os.path.join(SERVER, 'panel'))
    import multi_client as MC
    from saves import Saves
    from config import PanelConfig
    cfg = PanelConfig(os.path.join(TMP, 'panel.json'))
    cfg.update({'window_mode': 'fullscreen', 'width': 1280, 'height': 720})
    saves = Saves(cfg)
    assert set(saves.slots()) >= {'main', 'second', 'third'}
    folder = os.path.join(TMP, 'DarkOrbit_Version1.1.115')
    os.makedirs(os.path.join(folder, 'DarkOrbit_Data'))
    open(os.path.join(folder, 'DarkOrbit.exe'), 'wb').close()
    direction = type('Yon', (), {'running': lambda self: True})()
    logs = []
    c = MC.MultiClient(cfg, saves, direction, lambda: KEY, os.path.join(TMP, 'logs'), logs.append)
    calls, procs, exits, titles = [], [], [], []
    reply = {'/local/add': (200, {'session': 's' * 24, 'uid': 777, 'ongoing': False}), '/local/remove': (200, {'done': True})}
    c.request = lambda path, body: (calls.append((path, body)), reply[path])[1]
    c.on_exit = lambda: exits.append(1)
    MC.PR.open_client = lambda cwd, args, env, logs: procs.append(FakeProc(args, cwd)) or procs[-1]
    MC.PR.window_title = lambda pid, text: titles.append((pid, text))

    def error(fn, part):
        try:
            fn()
        except MC.MultiClientError as e:
            assert part in str(e), str(e)
            return
        raise AssertionError('an error was expected: ' + part)
    error(lambda: c.open_('main', folder, 'main'), 'ana istemcide')
    error(lambda: c.open_('none', folder, 'main'), 'bulunamadı')
    error(lambda: c.open_('second', os.path.join(TMP, 'vacant'), 'main'), 'geçersiz')
    # launch: backup, registration with the server, arguments (?session=, window mode independent of the setting, its own log), window title
    nb = len(saves.backups('second'))
    d = c.open_('second', folder, 'main')
    p = procs[-1]
    assert calls[-1] == ('/local/add', {'record': 'second', 'route': saves.profile('second')})
    assert len(saves.backups('second')) == nb + 1 and saves.meta('second').get('play_count') == 1
    a = p.args
    assert a[0] == os.path.join(folder, 'DarkOrbit.exe') and a[1] == 'http://127.0.0.1:8090/?session=%s#darkorbit://' % ('s' * 24), a
    assert a[a.index('-screen-fullscreen') + 1] == '0' and '-window-mode' not in a and a[a.index('-screen-width') + 1] == '1280'
    assert a[a.index('-logFile') + 1] == os.path.join(TMP, 'logs', 'client_second.log')
    assert titles[-1] == (p.pid, 'DarkOrbit — Ikinci')
    e = d['clients'][0]
    assert e['record'] == 'second' and e['pilot'] == 'Ikinci' and e['pid'] == p.pid and e['state'] == 'on' and e['uid'] == 777
    assert c.in_use('second') and c.pids() == {p.pid} and c.live() == ['second']
    error(lambda: c.open_('second', folder, 'main'), 'zaten')
    # limit
    cfg.update({'multi_client_max': 1})
    error(lambda: c.open_('third', folder, 'main'), 'En çok 1')
    cfg.update({'multi_client_max': 3})
    # the server's rejection: its message is shown, no space is reserved, the client is not opened
    reply['/local/add'] = (409, {'error': 'name', 'message': 'Sunucuda "Ucuncu" adlı bir pilot zaten var'})
    n = len(procs)
    error(lambda: c.open_('third', folder, 'main'), 'adlı bir pilot zaten var')
    assert len(procs) == n and not c.in_use('third')
    # the client closed by itself (early): the record on the server is released, the close is reported
    p.finish(0)
    assert wait_for(lambda: not c.in_use('second') and exits)
    assert calls[-1] == ('/local/remove', {'session': 's' * 24})
    last = c.state()['last']['second']
    assert last['early'] and last['code'] == 0 and last['end_time'] <= time.time() and not c.state()['clients']
    # close and close all
    reply['/local/add'] = (200, {'session': 't' * 24, 'uid': 778, 'ongoing': False})
    c.open_('third', folder, 'main')
    reply['/local/add'] = (200, {'session': 'u' * 24, 'uid': 779, 'ongoing': True})
    c.open_('second', folder, 'main')
    assert sorted(c.live()) == ['second', 'third']
    error(lambda: c.close('main'), 'açık bir ek istemci yok')
    c.close('third')
    assert wait_for(lambda: c.live() == ['second']) and procs[-2].terminated
    assert ('/local/remove', {'session': 't' * 24}) in calls
    assert not c.state()['last']['third']['early']                         # a close from the panel does not count as an early close
    # periodic backup (while the game runs)
    nb = len(saves.backups('second'))
    c.backup(0)
    assert len(saves.backups('second')) == nb
    c.last_backup['second'] = time.time() - 31 * 60
    c.backup(30)
    assert len(saves.backups('second')) == nb + 1
    c.close_all(wait=3)
    assert not c.live() and procs[-1].terminated and ('/local/remove', {'session': 'u' * 24}) in calls
    print('panel (multi_client.py): OK')


def main():
    save()
    srv, port = open_server()
    try:
        http_path(port)
        sessions()
        shared()
        web_login(port)
    finally:
        srv.close()
    connected_process()
    panel_multi()
    print('ALL OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
