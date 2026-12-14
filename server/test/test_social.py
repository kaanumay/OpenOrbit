"""Social section test (roadmap Phase 10; no client, session level):
- chat: the APlay frame and binary JSON (imitating the client's encoder), the Infinicast stream over TCP (endpoint, handler
  registration, login with ChatAuthenticateUserRequest, rooms, the message reflected to the room, a pending system announcement), the clan room;
  the chat address in the login batch is local, the templates have no official server address;
- mail: welcome messages, boxes and page, read state, sending to oneself, recipient and length errors, deleting, attachments,
  notes (limit), black list, contact list;
- clan: founding info while clanless, founding (cost, insufficient credits, tag rule), ship tag, Hall of Fame clan list, window
  info, search, editing info and tag, news, ranks and their rights, clan mail, tax, treasury, the leader not being able to leave,
  diplomacy, deleting;
- auction: period ends, list, bid rules (minimum, increment, credits), credit escrow, delivery and history at period end, confirmation
  mail, instant buy;
- ship warp: when there is no other ship, window, free at a station, voucher and uridium, forbidden in combat and on a special map, countdown,
  cancel by attack.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_social.py
"""
import calendar, json, os, socket, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_social_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import chat as CHT           # noqa: E402
import mail as PS            # noqa: E402
import clan as KL             # noqa: E402
import auction as MZ         # noqa: E402
import ship_warp as IS         # noqa: E402
import world                  # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            with self.lock:
                self.msgs.append((name, f))

    def last(self, i, name):
        return next((f for n, f in reversed(self.msgs[i:]) if n == name), None)

    def all(self, i, name):
        return [f for n, f in self.msgs[i:] if n == name]

    def legacy(self, i):
        return [f['message'] for n, f in self.msgs[i:] if n == 'LegacyModule']


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def new_profile(name, credits=10 ** 9):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=credits, level=25, premium=True, clanId=0, clanTag='')
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    pr.d['pilot']['factionId'] = st['type']   # the pilot is from this base's company (E7: no service at an enemy base)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.req('VersionRequest', version='x')
        self.req('LoginRequest')
        self.req('ReadyRequest', readyTypeStr='', readyType=1)

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def mark(self):
        return len(self.sock.msgs)

    def stop(self):
        if self.s.world:
            self.s.world.stop()


class ChatClient:
    """The client's AChat connection: sends binary JSON, receives plain JSON."""
    def __init__(self, port):
        self.c = socket.create_connection(('127.0.0.1', port))
        self.c.settimeout(3)
        self.c.sendall(CHT.HANDSHAKE)                        # like the real client: '*' + version at the start of the connection (live trial)
        intro = self.c.recv(5)                            # InitConnector is not sent before the server's introduction (0x10) arrives
        assert intro[0] == CHT.P_INTRO, intro
        self.c.recv(int.from_bytes(intro[1:5], 'big'))
        self.dec = CHT.FrameDecoder()
        self.got = []

    def send(self, obj):
        self.c.sendall(CHT.client_frame(obj))

    def recv(self, n=1):
        while len(self.got) < n:
            self.got += [b for k, b in self.dec.feed(self.c.recv(65536)) if k == CHT.P_JSON]
        out, self.got = self.got[:n], self.got[n:]
        return out

    def connect(self):
        self.send({'space': 'achat', 't': 3, 'role': 'chatter', 'data': {'version': 'v1.04.02cs'}})
        init = self.recv()[0]
        assert init['t'] == 3 and init['endpointObject']['path'] == '/endpoint/%s/' % init['endpointObject']['endpoint']
        self.ep = init['endpointObject']['endpoint']
        for i, p in enumerate(('serverStatus/', 'changePredefinedRoom/')):
            self.send({'t': 15, 'handlerType': 'Message', 'path': '/endpoint/%s/%s' % (self.ep, p), 'requestId': i + 2})
        assert self.recv(2) == [{'t': 2, 'requestId': 2}, {'t': 2, 'requestId': 3}]
        return self.ep

    def close(self):
        self.c.close()


# ------------------------------------------------------------------ chat
def codec():
    obj = {'t': 15, 'handlerType': 'Message', 'path': '/room/global/x/', 'requestId': 7, 'ok': True, 'no': False, 'n': None,
           'f': 1.5, 'list': [1, 'a', {'b': 2}], 'tr': 'şğüİ'}
    data = CHT.client_frame(obj)
    assert data[0] == 0x53 and int.from_bytes(data[1:5], 'big') == len(data) - 5
    got = CHT.FrameDecoder()
    assert got.feed(data[:7]) == [] and got.feed(data[7:]) == [(0x53, obj)]
    srv = CHT.FrameDecoder(handshake=True)                         # server: the client's introduction (2 bytes, may also arrive piece by piece) is skipped
    assert srv.feed(CHT.HANDSHAKE[:1]) == [] and srv.feed(CHT.HANDSHAKE[1:] + data[:3]) == [] and srv.feed(data[3:]) == [(0x53, obj)]
    fr = CHT.frame({'t': 3, 'x': 'ü'})
    assert fr[0] == 0x50 and json.loads(fr[5:].decode('utf8')) == {'t': 3, 'x': 'ü'}
    ping = CHT.ping_frame(123)
    assert ping[0] == 0x11 and int.from_bytes(ping[1:5], 'big') == 12 and len(ping) == 17
    print('chat codec: ok')


def chat():
    srv = CHT.Chat(log=lambda *a: None, port=0)
    port = srv.start()
    old = game.CHAT
    game.CHAT = srv
    pr = new_profile('chat')
    o = Session(pr)
    cl = ChatClient(port)
    try:
        # the chat address in the login batch is local (earlier the official server in the record)
        cp = o.sock.last(0, 'ChatParamCommand')
        assert cp, 'no ChatParamCommand'
        ips = {m['param0']: m['param1'] for m in cp['moduleList']}
        assert ips['chat_ip'] == '127.0.0.1:%d' % port and 'darkorbit' not in json.dumps(cp)
        for n, f in o.sock.msgs:
            assert 'darkorbit.com' not in json.dumps(f), n                 # no official server address in any message
        ep = cl.connect()
        i = o.mark()
        o.req('ChatAuthenticateUserRequest', endpointId=ep, language='tr')
        assert o.mark() == i                                                # no reply on the game connection (as in the record)
        st, rooms = cl.recv(), cl.recv(2)
        assert st[0]['path'] == '/endpoint/%s/serverStatus/' % ep and st[0]['data']['type'] == 'loggedIn'
        names = {(r['data']['roomType'], r['data']['newRoomName']) for r in rooms}
        assert names == {('global', 'local'), ('faction', str(pr.d['pilot']['factionId']))}, names
        # room registration: the pending welcome announcement comes (system user, in place of the "Sistem" text)
        cl.send({'t': 15, 'handlerType': 'Message', 'path': '/room/global/local/', 'requestId': 9})
        ack, hello = cl.recv(2)
        assert ack == {'t': 2, 'requestId': 9}
        assert hello['endpointObject']['data']['role'] == 'system' and hello['path'] == '/room/global/local/'
        parts = hello['data']['msg'].split('|')
        assert parts[0] == 'dochat.chat.system' and parts[1] == 'Sistem' and 'hoş geldin' in parts[2]
        # the player's message returns to the room, the sender info with the client's ChatUserVo fields (userId = name, id = id)
        cl.send({'t': 8, 'path': '/room/global/local/', 'data': {'msg': 'greeting'}, 'requestId': 10})
        echo, ack = cl.recv(2)
        assert ack == {'t': 2, 'requestId': 10}
        u = echo['endpointObject']['data']
        assert echo['data']['msg'] == 'greeting' and u['userId'] == pr.d['pilot']['userName'] and u['id'] == str(pr.user_id)
        assert u['globalId'] and u['role'] == 'chatter' and echo['data']['sentAt'].isdigit()
        # /users (GetListeningList, t 30): the room's listeners in data.list (the client's ListenerQueryExecutor; live trial)
        cl.send({'t': 30, 'path': '/room/global/local/', 'data': {'role': 'chatter'}, 'requestId': 12})
        lst = cl.recv()[0]
        assert lst['requestId'] == 12 and [(x['endpoint'], x['data']['userId']) for x in lst['data']['list']] ==             [(ep, pr.d['pilot']['userName'])], lst
        # a connection that has not logged in gets no broadcast even if it registers to the room (the chat port is open to the network on the friend server)
        listener = ChatClient(port)
        listener.connect()
        listener.send({'t': 15, 'handlerType': 'Message', 'path': '/room/global/local/', 'requestId': 5})
        cl.send({'t': 8, 'path': '/room/global/local/', 'data': {'msg': 'hidden'}, 'requestId': 13})
        assert cl.recv(2)[0]['data']['msg'] == 'hidden'
        listener.c.settimeout(0.5)
        hear_gossip = []
        try:
            while True:
                hear_gossip += listener.recv()
        except socket.timeout:
            pass
        assert not [m for m in hear_gossip if m.get('t') == CHT.T_MESSAGE], hear_gossip
        listener.close()
        # a private room name with the client's prefix ('private_'); a name without the prefix gets an error reply (private rooms are in test_forum_pvp)
        cl.send({'t': 1, 'path': '/roomSvc/usr/createRoom/', 'data': {'roomName': 'x'}, 'requestId': 11})
        assert cl.recv() == [{'t': 2, 'requestId': 11, 'errorReason': 'invalid', 'errorMsg': 'invalid room name',
                              'errorPath': '/roomSvc/usr/createRoom/'}]
        # reconnecting (map change): the rooms again, the welcome is not repeated
        cl2 = ChatClient(port)
        ep2 = cl2.connect()
        o.req('ChatAuthenticateUserRequest', endpointId=ep2, language='tr')
        assert len(cl2.recv(3)) == 3
        cl2.send({'t': 15, 'handlerType': 'Message', 'path': '/room/global/local/', 'requestId': 4})
        assert cl2.recv() == [{'t': 2, 'requestId': 4}]
        cl2.c.settimeout(0.5)
        try:
            extra = cl2.recv()
        except socket.timeout:
            extra = []
        assert extra == [], extra
        cl2.close()
        assert wait_for(lambda: len(srv.conns) == 1)
        # announcement: the language is known (tr) -> a single pair
        assert o.s.social.announcement('Test|duyuru') == 1
        d = cl.recv()[0]['data']['msg'].split('|')
        assert d == ['dochat.chat.system', 'Sistem', 'Test/duyuru']
        # when a clan is founded the clan room and tag
        o.req('FoundClanRequest', clanTag='YRL', clanDescription='', clanName='Yerel Klan')
        room = cl.recv()[0]
        assert room['data']['roomType'] == 'clan' and room['data']['newRoomName'] == str(pr.d['clan']['id'])
        cl.send({'t': 8, 'path': '/room/global/local/', 'data': {'msg': 'tag'}})
        assert cl.recv()[0]['endpointObject']['data']['clanTag'] == 'YRL'
    finally:
        cl.close()
        o.stop()
        srv.stop()
        game.CHAT = old
    print('chat: ok')


# ------------------------------------------------------------------ mail
def mail():
    pr = new_profile('mailer')
    o = Session(pr)
    try:
        i = o.mark()
        o.req('UserMessageInitRequest')
        init = o.sock.last(i, 'UserMessageInitCommand')
        assert init == {'unreadCount': 1, 'outboxCount': 0, 'inboxCount': 1, 'noteLimit': 50}      # only the client's greeting; Premium 50 notes (forum)
        new = o.sock.last(0, 'UserMessageNewCommand')                     # the unread count in the login batch from the profile
        assert new['unreadCount'] == 1
        o.req('UserMessageGetTargetRequest')
        assert len(o.sock.last(i, 'UserMessageGetTargetCommand')['commandList']) == 4
        o.req('UserMessageInboxListRequest', startIndex=0)
        box = o.sock.last(i, 'UserMessageInboxListCommand')['userMessageInfoCommandList']
        kinds = sorted(m['type'] for m in box)
        assert kinds == [PS.INFO] and all(m['status'] == PS.UNREAD and m['isReceived'] == 0 for m in box)   # no attachment: no icon
        info = next(m for m in box if m['type'] == PS.INFO)
        assert info['subject'] == 'messaging_systemMessage_1_subject'
        # read
        o.req('UserMessageUpdateStatusRequest', inbox=True, status=3, ids=[float(info['boxId'])])
        st = o.sock.last(i, 'UserMessageUpdateStatusCommand')
        assert st['success'] and st['unreadCount'] == 0 and o.s.social.mailer.unread() == 0
        # sending: to oneself is allowed, to someone else and a short subject/text are not
        for f, key in (({'recipients': ['someone_else'], 'subject': 'Merhaba', 'body': 'nasılsın'}, 'messaging_errorLayer_noRecipient_text'),
                       ({'recipients': [], 'subject': 'Merhaba', 'body': 'nasılsın'}, 'messaging_errorLayer_noRecipient_text'),
                       ({'recipients': [pr.d['pilot']['userName']], 'subject': 'ab', 'body': 'nasılsın'},
                        'messaging_errorLayer_subjectTooShort_text'),
                       ({'recipients': [pr.d['pilot']['userName']], 'subject': 'Merhaba', 'body': 'abc'},
                        'messaging_errorLayer_bodyTooShort_text')):
            j = o.mark()
            o.req('UserMessageSendRequest', recipientType='user', parentType=0, parentId=0, hCaptchaToken='', **f)
            r = o.sock.last(j, 'UserMessageSendCommand')
            assert not r['success'] and r['textCommand']['enumBaseKey'] == SHP.BASEKEY[key], (f, r)
        j = o.mark()
        o.req('UserMessageSendRequest', recipientType='user', recipients=[pr.d['pilot']['userName'].upper()], parentType=0, parentId=0,
              body='kendime bir not', hCaptchaToken='', subject='Hatırlatma')
        r = o.sock.last(j, 'UserMessageSendCommand')
        assert r['success'] and r['messageInfoCommand']['isReceived'] == 0 and r['messageInfoCommand']['subject'] == 'Hatırlatma'
        nw = o.sock.last(j, 'UserMessageNewCommand')
        assert nw['unreadCount'] == 1 and nw['userMessageInfoCommand']['senderName'] == pr.d['pilot']['userName']
        o.req('UserMessageOutboxListRequest', startIndex=0)
        assert len(o.sock.last(j, 'UserMessageOutboxListCommand')['userMessageInfoCommandList']) == 1
        # page: 15 per page
        for k in range(20):
            o.s.social.mailer.add(PS.USER, 'konu %d' % k, 'text', sender='x')
        o.req('UserMessageInboxListRequest', startIndex=15)
        page = o.sock.last(j, 'UserMessageInboxListCommand')
        assert page['startIndex'] == 15 and len(page['userMessageInfoCommandList']) == 7          # 22 mesaj: 15 + 7
        # attachment: the reward path
        # attachment: the reward path. The client shows attachments only in the info (70) message: a message with an attachment is added with that type; isReceived 1 = "Claim"
        extra = o.s.social.mailer.add(PS.SYSTEM, '', '', attachments=[('booster_ep-b01', 1), ('currency_uridium', 500)])
        assert extra['type'] == PS.INFO
        j = o.mark()
        o.req('UserMessageInboxListRequest', startIndex=0)
        got = next(m for m in o.sock.last(j, 'UserMessageInboxListCommand')['userMessageInfoCommandList'] if m['boxId'] == extra['id'])
        assert got['isReceived'] == 1 and len(got['attachments']) == 2, got
        u0 = pr.d['pilot']['uridium']
        j = o.mark()
        o.req('UserMessageLootRequest', ids=[float(extra['id'])])
        assert o.sock.last(j, 'UserMessageLootCommand')['ids'] == [extra['id']] and pr.d['pilot']['uridium'] == u0 + 500
        # the client does not process the Loot reply: the page comes again, the attachment shows "Claimed" (isReceived 2)
        got = next(m for m in o.sock.last(j, 'UserMessageInboxListCommand')['userMessageInfoCommandList'] if m['boxId'] == extra['id'])
        assert got['isReceived'] == 2 and len(got['attachments']) == 2, got
        o.req('UserMessageLootRequest', ids=[float(extra['id'])])                                     # not given a second time
        assert pr.d['pilot']['uridium'] == u0 + 500
        o.req('UserMessageInboxListRequest', startIndex=0)
        got = next(m for m in o.sock.last(j, 'UserMessageInboxListCommand')['userMessageInfoCommandList'] if m['boxId'] == extra['id'])
        assert got['isReceived'] == 2 and got['type'] == PS.INFO
        # delete
        o.req('UserMessageDeleteRequest', inbox=True, deleteIds=[float(extra['id']), 99999.0])
        dl = o.sock.last(j, 'UserMessageDeleteCommand')
        assert dl['success'] and dl['deleteIds'] == [extra['id']] and dl['count'] == 22
        # the client rebuilds the list from this (live trial: when sent empty the list emptied): the first page of the rest
        ids = [m['boxId'] for m in dl['messageInfoCommands']]
        assert len(ids) == 15 and extra['id'] not in ids, ids
        # notes
        for k in range(50):                                    # Premium: 50 notes (official forum; 10 without premium)
            o.req('UserMessageNoteAddRequest', subject='not %d' % k, body='text')
        j = o.mark()
        o.req('UserMessageNoteAddRequest', subject='extra', body='text')
        r = o.sock.last(j, 'UserMessageNoteAddCommand')
        assert not r['success'] and len(r['commandList']) == 50
        nid = r['commandList'][0]['noteId']
        o.req('UserMessageNoteUpdateRequest', noteId=nid, subject='new', body='yeni metin')
        assert o.sock.last(j, 'UserMessageNoteUpdateCommand')['noteInfoCommandList'][0]['subject'] == 'new'
        o.req('UserMessageNoteDeleteRequest', noteId=nid)
        assert len(o.sock.last(j, 'UserMessageNoteDeleteCommand')['commandList']) == 49
        o.req('UserMessageNoteListRequest')
        assert len(o.sock.last(j, 'UserMessageNoteListCommand')['noteInfoCommandList']) == 49
        # black list and contact list
        o.req('BlackListAddRequest', blackUserId=555)
        assert o.sock.last(j, 'BlackListAddCommand')['blackList'] == [555]
        o.req('BlackListAddRequest', blackUserId=pr.user_id)
        assert not o.sock.last(j, 'BlackListAddCommand')['success']
        o.req('BlackListDeleteRequest', blackUserId=555)
        o.req('BlackListGetRequest')
        assert o.sock.last(j, 'BlackListGetCommand')['blackList'] == []
        o.req('ContactListRequest', startIndex=0)
        assert o.sock.last(j, 'ContactListCommand') == {'contactList': [], 'startIndex': 0, 'total': 0}
        # a new session does not add the welcome message again; the old save's Turkish "Yerel sunucu" greeting is deleted
        pr.d['mailer']['incoming'].append({'id': 9999, 'type': PS.USER, 'state': PS.UNREAD, 'date': PS.stamp(), 'subject': 'Yerel sunucu',
                                       'text': 'Bu sunucu tek oyunculu ve yereldir', 'sender': 'DarkOrbit', 'sender_id': 0,
                                       'attachments': [], 'attachment_claimed': True})
        PS.Mail(pr, lambda *a: None)
        assert len(pr.d['mailer']['incoming']) == 22 and all(r['subject'] != 'Yerel sunucu' for r in pr.d['mailer']['incoming'])
    finally:
        o.stop()
    print('mail: ok')


# ------------------------------------------------------------------ clan
def clan():
    KL.CLANS.clear()                   # the clan of the chat test (same pilot name: membership is by name)
    KL.DELETED.clear()
    pr = new_profile('clan', credits=100000)
    o = Session(pr)
    try:
        i = o.mark()
        o.req('LoginInitClanRequest')
        assert o.sock.last(i, 'LoginInitMyApplyCommand')['foundCost'] == KL.FOUNDING_COST
        o.req('ClanFilterSearchRequest', memberType=0, orderType=0, recruitionType=0, start=0, factionType=0, range=20, lookup='',
              rankType=0, desc=True)
        assert o.sock.last(i, 'ClanFilterSearchInfoCommand') == {'list': [], 'count': 0}       # the clans in the record do not come
        # company ranking from the profile: no other players' clans (H79)
        o.req('CompanyHierarchyRequest')
        h = o.sock.last(i, 'CompanyHierarchyInitializationCommand')
        assert h['mmoRanking'] == h['eicRanking'] == h['vruRanking'] == [] and h['ownRanking']['clanId'] == -1
        o.req('FoundClanRequest', clanTag='YRL', clanDescription='açıklama', clanName='Yerel')
        r = o.sock.last(i, 'FoundClanCommand')
        assert not r['success'] and r['errorMsg']['enumBaseKey'] == SHP.BASEKEY['clan_errmsg_user_not_enough_money']
        pr.d['pilot']['credits'] = 10 ** 6
        o.req('FoundClanRequest', clanTag='UZUN-ETIKET', clanDescription='', clanName='Yerel')
        assert o.sock.last(i, 'FoundClanCommand')['errorMsg']['enumBaseKey'] == SHP.BASEKEY['clan_errmsg_clantag_not_allowed']
        j = o.mark()
        o.req('FoundClanRequest', clanTag='YRL', clanDescription='açıklama', clanName='Yerel')
        r = o.sock.last(j, 'FoundClanCommand')
        assert r['success'] and r['clanId'] == pr.d['clan']['id'] and pr.d['pilot']['credits'] == 10 ** 6 - KL.FOUNDING_COST
        assert pr.d['pilot']['clanTag'] == 'YRL' and pr.d['pilot']['clanId'] == r['clanId']
        tag = o.sock.last(j, 'ClanTagChangedCommand')
        assert tag == {'clanTag': 'YRL', 'clanId': r['clanId'], 'userId': pr.user_id}
        allinfo = o.sock.last(j, 'JoinClanCommand')['clanAllInfoCommand']
        assert allinfo['clanInfoCommand']['clanLeaderId'] == pr.user_id and allinfo['clanInfoCommand']['memberCount'] == 1
        assert allinfo['clanMemberInfoCommandList'][0]['userId'] == pr.user_id and allinfo['clanNewsInfoCommands'][0]['type'] == 'user'
        assert pr.d['pilot']['userName'] in allinfo['clanNewsInfoCommands'][0]['context']     # the text the server wrote, with the name (clan.NEWS_TEXT)
        assert pr.ship_init()['clanTag'] == 'YRL'                                                # ship tag
        k = o.mark()
        o.req('CompanyHierarchyRequest')
        h = o.sock.last(k, 'CompanyHierarchyInitializationCommand')
        mine = h[{1: 'mmoRanking', 2: 'eicRanking', 3: 'vruRanking'}[int(pr.d['pilot']['factionId'])]]
        assert [x['clanName'] for x in mine] == ['Yerel'] and h['ownRanking']['rank'] == 1
        o.req('HallOfFameTopRequest', type=12)                                                   # Hall of Fame clan list
        hof = o.sock.last(j, 'HallOfFameTopDataListCommand')['allRankList']
        assert [(h['userId'], h['userName']) for h in hof] == [(r['clanId'], '[YRL] Yerel')]
        o.req('FoundClanRequest', clanTag='XX', clanDescription='', clanName='İkinci')
        assert o.sock.last(j, 'FoundClanCommand')['errorMsg']['enumBaseKey'] == SHP.BASEKEY['err_user_in_clan']
        o.req('LoginInitClanRequest')
        assert o.sock.last(j, 'LoginInitClanCommand')['clanAllInfoCommand']['clanInfoCommand']['clanTag'] == 'YRL'
        o.req('ClanFilterSearchRequest', memberType=0, orderType=0, recruitionType=0, start=0, factionType=0, range=20, lookup='yr',
              rankType=0, desc=True)
        assert o.sock.last(j, 'ClanFilterSearchInfoCommand')['count'] == 1
        o.req('ClanSearchNameTagRequest', lookup='yer')
        assert o.sock.last(j, 'ClanSearchNameTagCommand')['infoCommandList'][0]['tag'] == 'YRL'
        # info and tag
        k = o.mark()
        o.req('EditClanInfoRequest', clanName='Yerel Klan', clanHp=0, clanTS='ts', newFraction=0, recuritingInfo=1, recruitingStatus=1,
              clanTag='YK')
        assert o.sock.last(k, 'EditClanInfoCommand')['clanInfoCommand']['clanTag'] == 'YK' and pr.d['pilot']['clanTag'] == 'YK'
        assert o.sock.last(k, 'ClanTagChangedCommand')['clanTag'] == 'YK'
        o.req('ChangeClanDescriptionRequest', desc='yeni açıklama')
        assert o.sock.last(k, 'ChangeClanDescriptionCommand')['desc'] == 'yeni açıklama'
        # news, rank, mail, tax, treasury
        o.req('ClanAddNewsRequest', newsMessage='announcement')
        nw = o.sock.last(k, 'ClanAddNewsCommand')['clanNewsInfoCommand']
        assert (nw['type'], nw['context']) == ('user', 'announcement'), nw                   # "user": plain text (client)
        o.req('ClanNewRankRequest', newRank='Subay')
        args = o.sock.last(k, 'ClanNewRankCommand')['errorMsg']['argsList']      # "A new rank was created: XXX." -> Subay
        assert [(a['key'], a['value']) for a in args] == [(SHP.ARG_KEYS['XXX'], 'Subay')], args
        # empty news: the required field name is translated in the client (":res:<key>"; live test H36)
        o.req('ClanAddNewsRequest', news='')
        em = o.sock.last(k, 'ClanAddNewsCommand').get('errorMsg') or {}
        assert [a['value'] for a in em.get('argsList', [])] in ([], [':res:diplo_hl_bewerbungstext']), em
        o.req('ClanNewRankRequest', newRank='subay')
        assert not o.sock.last(k, 'ClanNewRankCommand')['success']
        rid = pr.d['clan']['ranks'][0]['id']
        o.req('EditClanRanksRequest', ranks=[{'_': 'ClanRankInfoCommand', 'rankId': rid, 'clanId': 0, 'rankName': 'Komutan',
                                              'rights': ['news', 'tax', 'bogus']}])
        rocket = o.sock.last(k, 'EditClanRanksCommand')['command']['ranks'][0]
        assert rocket['rankName'] == 'Komutan' and rocket['rights'] == ['news', 'tax']
        o.req('EditClanMemberRequest', memberId=pr.user_id, rankId=rid)
        assert o.sock.last(k, 'EditClanMemberCommand')['command']['ranksId'] == rid
        o.req('ClanDeleteRankRequest', deleteRankId=rid)
        assert o.sock.last(k, 'ClanDeleteRankCommand')['clanRankListCommand']['ranks'] == []
        assert pr.d['clan']['members'][KL.name(pr)]['rank'] == 0
        o.req('ClanSendAllMessageRequest', msgText='herkese', subject='Toplantı')
        assert o.sock.last(k, 'ClanSendAllMessageCommand')['clanMessageInfoCommand']['subject'] == 'Toplantı'
        o.req('ClanSendMessageRequest', toUserId=12345, subject='x', msgText='y')
        assert not o.sock.last(k, 'ClanSendMessageCommand')['success']
        mid = pr.d['clan']['messages'][0]['id']
        o.req('ClanDeleteMessageRequest', messageId=mid)
        assert o.sock.last(k, 'ClanDeleteMessageCommand')['success'] and pr.d['clan']['messages'] == []
        o.req('ChangeClanTaxRequest', tax=5)
        assert o.sock.last(k, 'ChangeClanTaxCommand')['tax'] == 5
        o.req('ChangeClanTaxRequest', tax=50)
        assert not o.sock.last(k, 'ChangeClanTaxCommand')['success'] and pr.d['clan']['tax'] == 5
        o.req('PayoutClanRequest', reason='', amount=1000, payoutUserId=pr.user_id)
        assert not o.sock.last(k, 'PayoutClanCommand')['success']
        KL.CLANS[pr.d['clan']['id']]['treasury'] = 5000
        c0 = pr.d['pilot']['credits']
        o.req('PayoutClanRequest', reason='maaş', amount=1000, payoutUserId=pr.user_id)
        assert o.sock.last(k, 'PayoutClanCommand')['success'] and pr.d['pilot']['credits'] == c0 + 900 and pr.d['clan']['treasury'] == 4000
        o.req('LeaveClanRequest')
        assert not o.sock.last(k, 'LeaveClanCommand')['success']
        o.req('ClanNewDiplomacyRequest', diploClanID=1, diploForm=1, diploId=0, status='', desc='', clanId=pr.d['clan']['id'])
        assert not o.sock.last(k, 'ClanNewDiplomacyCommand')['success']
        o.req('ClanBattleStationInfoRequest')
        assert o.sock.last(k, 'ClanBattleStationInfoCommand')['stations'] == 0
        # delete
        cid = pr.d['clan']['id']
        o.req('DeleteClanRequest')
        assert o.sock.last(k, 'DeleteClanCommand')['success'] and o.sock.last(k, 'ClearClanCommand')['clanId'] == cid
        assert pr.d['clan'] is None and pr.d['pilot']['clanTag'] == '' and o.sock.last(k, 'ClanTagChangedCommand')['clanTag'] == ''
        o.req('LoginInitClanRequest')
        assert o.sock.last(k, 'LoginInitMyApplyCommand')
    finally:
        o.stop()
    print('clan: ok')


# ------------------------------------------------------------------ auction
def auction():
    t = calendar.timegm((2026, 10, 15, 15, 59, 35, 0, 0, 0))             # the moment of the auction list in the record (UTC)
    assert MZ.period_end('hour', t) - t == 1825 and MZ.period_end('day', t) - t == 23425 and MZ.period_end('week', t) - t == 282625
    assert len(MZ.LOTS) == 87
    pr = new_profile('auction', credits=50000)
    o = Session(pr)
    m = o.s.social.auction
    try:
        now = time.time()
        i = o.mark()
        o.req('AuctionListRequest', auctionType='')
        lst = o.sock.last(i, 'AuctionListCommand')
        assert len(lst['auctionList']) == 87 and lst['myBidList'] == [] and 0 < lst['hourSubSec'] <= 3600
        assert lst['historyList'] == []                          # rivals off (default): no virtual winner
        assert o.sock.last(i, 'GetNamFlagCommand') == {'open': False}
        # rivals off (default; the leveled virtual rivals are in test_panel.py): an hourly booster lot
        assert MZ.rival_level() == 0
        lot = next(l for l in MZ.LOTS.values() if l['type'] == 'hour' and l['loot'].startswith('booster_'))
        bid = lambda p: o.req('AuctionBidRequest', lootId=lot['loot'], type='hour', price=p)
        bid(5000)
        assert o.sock.last(i, 'AuctionBidCommand')['stack']['enumBaseKey'] == SHP.BASEKEY['auction_bid_minBid_not_reached']
        assert o.sock.last(i, 'AuctionBidCommand')['stack']['argsList'][0]['value'] == '10,000'                 # %MINIMUM_BID%
        bid(60000)
        assert o.sock.last(i, 'AuctionBidCommand')['stack']['enumBaseKey'] == SHP.BASEKEY['auction_bid_credits_to_little']
        j = o.mark()
        bid(10000)
        r = o.sock.last(j, 'AuctionBidCommand')
        assert r['success'] and r['myBid']['myBid'] == 10000 and r['curBid']['highestBidderId'] == pr.user_id
        assert pr.d['pilot']['credits'] == 40000
        assert [b['id'] for b in o.sock.last(j, 'AuctionListCommand')['myBidList']] == [lot['loot']]
        bid(15000)
        assert not o.sock.last(j, 'AuctionBidCommand')['success']                               # the increment is at least 10,000
        bid(20000)
        assert o.sock.last(j, 'AuctionBidCommand')['success'] and pr.d['pilot']['credits'] == 30000    # only the difference is deducted
        # no rival: the minimum bid is enough on a daily lot, the highest bid is the player's
        # a period that does not end at the same time as the hourly one (UTC 21:30-22:30: hourly and daily both end at 22:30)
        kind2 = next((k for k in ('day', 'week') if MZ.period_end(k, now) > MZ.period_end('hour', now) + 1), 'day')
        rl = next(l for l in MZ.LOTS.values() if l['type'] == kind2)
        pr.d['pilot']['credits'] = 10 ** 6
        o.req('AuctionBidRequest', lootId=rl['loot'], type=kind2, price=10000)
        r = o.sock.last(j, 'AuctionBidCommand')
        assert r['success'] and r['curBid']['highestBid'] == 10000 and r['curBid']['highestBidderId'] == pr.user_id
        # confirmation mail on; at period end: the item is given, written to history and mail
        o.req('UpdateNamFIagRequest', open=True)
        assert o.sock.last(j, 'UpdateNamFIagCommand')['open'] is True
        end = MZ.period_end('hour', now)
        b0 = pr.d['boosters'] if 'boosters' in pr.d else None
        k = o.mark()
        msgs = m.settle(end + 1)
        won = next(h for h in pr.d['auction']['history'] if h['loot'] == lot['loot'] and h['type'] == 'hour')
        assert msgs and won['bid'] == 20000
        # Sunday 21:30-22:30 UTC: the weekly lot ends at the same time too, so its mail may come first
        mail = next(x for x in pr.d['mailer']['incoming'] if x.get('lootId') == lot['loot'])
        assert mail['type'] == PS.AUCTION and mail['msgType'] == 2 and mail['lootId'] == lot['loot'] and mail['amount'] == 20000
        assert any(n == 'UserMessageNewCommand' for n, f in msgs)
        assert '%s|%s' % ('hour', lot['loot']) not in pr.d['auction']['bids']
        if MZ.period_end(kind2, now) > end + 1:
            assert '%s|%s' % (kind2, rl['loot']) in pr.d['auction']['bids']           # daily/weekly continues
        hist = m.list_cmd(end + 1)[1]['historyList']
        assert any(h['winnerId'] == pr.user_id and h['lootId'] == lot['loot'] for h in hist)
        # if the client's list request catches the period end (it asks when its counter ends): the winner's messages before the reply (H176)
        e2 = MZ.period_end(kind2, now)
        if e2 > end + 1:
            names = [n for n, f in m.handle('AuctionListRequest', {'auctionType': ''}, now=e2 + 1)]
            assert 'UserMessageNewCommand' in names and names.index('UserMessageNewCommand') < names.index('AuctionListCommand')
            assert '%s|%s' % (kind2, rl['loot']) not in pr.d['auction']['bids']
        # instant buy
        u0 = pr.d['pilot']['uridium']
        ql = next(l for l in MZ.LOTS.values() if l['instant'] and l['loot'].startswith('ammunition_laser'))
        a0 = pr.ammo(ql['loot'])
        o.req('AuctionQuickBuyRequest', lootId=ql['loot'], type=ql['type'])
        assert o.sock.last(k, 'AuctionQuickBuyCommand')['success']
        assert pr.d['pilot']['uridium'] == u0 - ql['price'] and pr.ammo(ql['loot']) == a0 + ql['count']
        nl = next(l for l in MZ.LOTS.values() if not l['instant'])
        o.req('AuctionQuickBuyRequest', lootId=nl['loot'], type=nl['type'])
        r = o.sock.last(k, 'AuctionQuickBuyCommand')
        assert not r['success'] and r['stack']['enumBaseKey'] == SHP.BASEKEY['auction_buy_instant_invalid']
    finally:
        o.stop()
    print('auction: ok')


# ------------------------------------------------------------------ ship warp
def warp():
    IS.COUNTDOWN = 0.3
    pr = new_profile('warp')
    o = Session(pr)

    def calm():
        """The map's aliens stand still: an alien that happened to attack the hero canceled the warp (flaky in the full run, 2026-11-05)."""
        with o.w.lock:
            for n in o.w.npcs.values():
                n.engaged, n.next_think = False, time.time() + 600
    try:
        i = o.mark()
        o.req('UIButtonTriggerRequest', itemId='ship_warp')
        o.req('UIButtonTriggerRequest', itemId='ship_warp')        # the client sends it twice at startup; the reply once (record)
        assert ' '.join(o.sock.legacy(i)).count('msg_swnoactiveships') == 1 and o.sock.last(i, 'ShipWarpNotAllowedCommand') is not None
        o.s.social.last_window = (None, 0.0)
        o.s.shop.reward('ship_goliath', 1)
        sid = next(s for s, x in pr.d['ships'].items() if x['lootId'] == 'ship_goliath')
        old = pr.ship()['lootId']
        # only favorite ships warp (the client's text); favorite from the hangar (HangarShipFavouriteRequest)
        o.s.social.last_window = (None, 0.0)
        j = o.mark()
        o.req('UIButtonTriggerRequest', itemId='ship_warp')
        assert o.sock.last(j, 'ShipWarpNotAllowedCommand') is not None
        for s in pr.d['ships']:
            o.req('HangarShipFavouriteRequest', favourite=True, shipId=int(s))
            assert o.sock.last(j, 'HangarShipFavouriteCommand')['resultId'] == 1
        assert all(x['favorite'] for x in pr.d['ships'].values())
        j = o.mark()
        o.s.social.last_window = (None, 0.0)
        o.req('UIButtonTriggerRequest', itemId='ship_warp')
        win = o.sock.last(j, 'ShipWarpWindowCommand')
        assert win['isNearSpacestation'] and [s['typeId'] for s in win['ships']] == ['ship_goliath']
        assert win['ships'][0]['uridiumPrice'] == 0 and win['ships'][0]['voucherPrice'] == 0
        # forbidden in combat
        o.w.last_combat = time.time()
        calm()
        o.req('ShipWarpRequest', shipId=int(sid))
        assert any('msg_swnotallowed_fight' in x for x in o.sock.legacy(j))
        o.w.last_combat = 0
        # free at a station: countdown, then the ship changes
        u0 = pr.d['pilot']['uridium']
        k = o.mark()
        IS.COUNTDOWN = 2                                                   # E9: a countdown each second
        calm()
        o.req('ShipWarpRequest', shipId=int(sid))
        assert any('msg_swcountdown_p|%SECONDS%' in x for x in o.sock.legacy(k)) and o.sock.last(k, 'ShipWarpWindowCloseCommand') is not None
        assert wait_for(lambda: o.sock.last(k, 'ShipWarpCompletedCommand') is not None)
        IS.COUNTDOWN = 0.3
        assert [x for x in o.sock.legacy(k) if 'msg_swcountdown' in x] == ['0|A|STM|msg_swcountdown_p|%SECONDS%|2', '0|A|STM|msg_swcountdown_s']
        note = pr.d['logbook'][0]
        assert note['infoText'] == 'ship_warp_completed_%s' % o.w.map_id and note['info'] == 'ship_goliath', note   # the client's format
        assert o.sock.last(k, 'ShipWarpCompletedCommand')['currentShipLootId'] == 'ship_goliath' and pr.d['active_ship'] == sid
        assert pr.d['pilot']['uridium'] == u0 and o.sock.last(k, 'ShipInitializationCommand') is not None      # map again
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        # outside a station: voucher, otherwise uridium
        back = next(s for s, x in pr.d['ships'].items() if x['lootId'] == old)
        x, y = o.w.hero_pos()
        o.w.hero = world.Mover(x + 6000, y + 3000)
        assert not o.w.in_station()
        pr.add_resource(IS.VOUCHER, 1)
        k = o.mark()
        o.s.social.last_window = (None, 0.0)
        o.req('UIButtonTriggerRequest', itemId='ship_warp')
        win = o.sock.last(k, 'ShipWarpWindowCommand')
        assert not win['isNearSpacestation'] and win['jumpVoucherCount'] == 1 and \
            win['ships'][0]['uridiumPrice'] == round(IS.URIDIUM * (1 - SHP.ITEMS['shop_discount']['premium_rate']))     # Premium discount
        calm()
        o.w.last_combat = 0.0                # a hit before calm() (a busy machine) would refuse it as "in combat"
        o.req('ShipWarpRequest', shipId=int(back))
        assert wait_for(lambda: o.sock.last(k, 'ShipWarpCompletedCommand') is not None)
        assert pr.resource(IS.VOUCHER) == 0 and pr.d['pilot']['uridium'] == u0 and pr.d['active_ship'] == back
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        o.w.hero = world.Mover(x + 6000, y + 3000)
        k = o.mark()
        calm()
        o.w.last_combat = 0.0                # a hit before calm() (a busy machine) would refuse it as "in combat"
        o.req('ShipWarpRequest', shipId=int(sid))
        assert wait_for(lambda: o.sock.last(k, 'ShipWarpCompletedCommand') is not None)
        assert pr.d['pilot']['uridium'] == u0 - round(IS.URIDIUM * (1 - SHP.ITEMS['shop_discount']['premium_rate'])) and pr.d['active_ship'] == sid
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        # attack during the countdown: canceled, no fee charged
        o.w.hero = world.Mover(x + 6000, y + 3000)
        k = o.mark()
        calm()
        o.req('ShipWarpRequest', shipId=int(back))
        o.w.last_combat = time.time() + 0.01
        assert wait_for(lambda: o.sock.last(k, 'ShipWarpCanceledCommand') is not None)
        assert pr.d['active_ship'] == sid and pr.d['pilot']['uridium'] == u0 - round(IS.URIDIUM * (1 - SHP.ITEMS['shop_discount']['premium_rate']))
        assert any('msg_swblocked' in x for x in o.sock.legacy(k))
        # forbidden on a special map
        o.w.last_combat = 0
        pr.d['position']['mapId'] = 200
        k = o.mark()
        calm()
        o.req('ShipWarpRequest', shipId=int(back))
        assert any('msg_swnotallowed_map' in x for x in o.sock.legacy(k))
        pr.d['position']['mapId'] = 1
    finally:
        o.stop()
    print('ship warp: ok')


# ------------------------------------------------------------------ templates
def templates():
    """Official server addresses in the login templates and recorded replies: only the chat address (login_replace changes it)."""
    raw = open((__import__('paths').template('login.json') or ''), encoding='utf8').read()
    hosts = {h for h in ('ingrid-chat-prod.darkorbit.com', 'bpsecure.com', 'www.darkorbit.com') if h in raw}
    assert hosts <= {'ingrid-chat-prod.darkorbit.com'}, hosts
    raw = open((__import__('paths').template('responses.json') or ''), encoding='utf8').read()
    assert 'darkorbit.com' not in raw
    web = open(os.path.join(SERVER, 'web.py'), encoding='utf8').read()
    assert 'for p in (843, 9339, 8082)' in web                                                # 7771 is in the game process
    # other players' clans are not in the templates: stations empty, the clan search and company ranking lists empty (H79)
    g = json.load(open((__import__('paths').template('login.json') or ''), encoding='utf8'))
    st = [s for m in g['entry'] + g['ready'] if m.get('_m') == 'StarmapStationCommand' for s in m['stations']]
    assert st and all(s['clanName'] == '' and s['status'] == 0 for s in st)
    y = json.load(open((__import__('paths').template('responses.json') or ''), encoding='utf8'))
    for e in y.get('CompanyHierarchyRequest', []) + y.get('ClanFilterSearchRequest', []) + y.get('LoginInitClanRequest', []):
        for m in e['response']:
            assert not any(m.get(k) for k in ('mmoRanking', 'eicRanking', 'vruRanking', 'list')), m['_m']
    print('templates: ok')


def main():
    codec()
    chat()
    mail()
    clan()
    auction()
    warp()
    templates()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
