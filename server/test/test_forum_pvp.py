"""Findings from the official Turkish forum (board-tr FAQ): the PvP reward and pushing, friendly fire, starting map protection, drone points,
the Hall of Fame user score, instant repair, pilot/clan name rules, local info pages, chat private rooms and the report.
Findings: belgeler/forum_tr/karsilastirma/PLATFORM.md, ARAYUZ.md, ILERLEME.md, DRON_PET.md, BAG1.md; result
belgeler/forum_tr/_uygulama/PVP_I.json.

Usage: python -I test_forum_pvp.py
"""
import json, os, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402  (new_profile, world)
import player_combat as OS         # noqa: E402
import ranks as RT                # noqa: E402
import clan as KL                 # noqa: E402
import shop as SHP               # noqa: E402
import world                      # noqa: E402
import web                        # noqa: E402
import chat as CHT               # noqa: E402

E = SHP.ITEMS


def pair(fa=1, fb=2, map_id=4):
    p1, p2 = T.new_profile('fp_a', map_id=map_id), T.new_profile('fp_b', map_id=map_id)
    p1.d['pilot']['factionId'], p2.d['pilot']['factionId'] = fa, fb
    w1, s1 = T.world(p1, map_id)
    w2, s2 = T.world(p2, map_id)
    ns = types.SimpleNamespace(members=[w1, w2], mirror=lambda w, m: None)
    for w in (w1, w2):
        w.shared, w.running = ns, True
    p2.d['pilot']['userId'] = p1.user_id + 1                   # new_profile gives the same id
    w1.players, w2.players = {w2.hid: None}, {w1.hid: None}     # the other player as the client sees it (world.player)
    return p1, p2, w1, w2, s1


def reward_and_pushing():
    """Killing an enemy: the destruction reward of the wiki ship template (by ship class); after 5 per day the same victim gives 15% less each time; at 0
    no reward (official forum 127379, 127509)."""
    p1, p2, w1, w2, _ = pair()
    ep0, hon0 = OS.destroy_reward(p2.ship()['lootId'])         # wiki destroy rewards by ship class (items.json player_kill)
    gains = []
    p1.gain = lambda **kw: gains.append(kw) or kw
    w1.reward_msgs = lambda tot, **kw: []
    w1.pvp_drone_points = lambda ship: []
    for _ in range(5):
        OS.on_kill(w1, w2)
    assert all(g['honor'] == hon0 and g['ep'] == ep0 for g in gains), gains
    msgs = OS.on_kill(w1, w2)                                  # the 6th time: 85%
    assert gains[-1]['honor'] == int(hon0 * 0.85) and any('pusher_info_less_reward' in str(m) for m in msgs)
    for _ in range(6):
        msgs = OS.on_kill(w1, w2)
    assert len(gains) == 11 and any('msg_pusher_no_pushing' in str(m) for m in msgs)     # the 12th time: 1 - 0.15 x 7 < 0
    p1.d['pvp_daily']['day'] = 'dun'                          # when the day changes the counter resets
    OS.on_kill(w1, w2)
    assert gains[-1]['honor'] == hon0
    print('PvP reward (wiki destruction reward), 15% decrease after 5 per day, 0 reward, day reset: OK')


def friendly_fire():
    """Attacking your own company: forbidden on the first two maps, allowed elsewhere with a warning; killing costs a doubling negative honor and -1,000 credits."""
    p1, p2, w1, w2, s1 = pair(1, 1, map_id=1)                   # 1-1 (MMO start)
    now = time.time()
    w2.hero = type(w1.hero)(*w1.hero_pos(now))
    w1.in_pvp_peace = w2.in_pvp_peace = lambda *a: False
    w1.invuln_until = w2.invuln_until = 0
    assert 'no_attack_on_start_maps' in str(OS.attack_error(w1, w2, now))
    for w in (w1, w2):
        w.map_id = 4                                           # 1-4
    assert OS.attack_error(w1, w2, now) == [] and any('friendlyfire' in str(f) for n, f in s1)
    p1.d['pilot']['credits'] = 5000
    gains = []
    p1.gain = lambda **kw: gains.append(kw) or kw
    w1.reward_msgs = lambda tot, **kw: []
    OS.on_kill(w1, w2)
    OS.on_kill(w1, w2)
    assert [g['honor'] for g in gains] == [-100, -200] and gains[0]['credits'] == -1000
    assert RT.counters(p1)['friendly'] == 2
    print('Friendly attack forbidden on the starting map, warning elsewhere; killing a friend -100/-200 honor, -1,000 credits: OK')
    # a member of a clan at war gets no penalty even from their own company, and a reward like an enemy (player report 2026-10-31)
    p1.d['pilot']['clanId'], p2.d['pilot']['clanId'] = 901, 902
    w1.pvp_drone_points = lambda ship: []
    with KL.LOCK:
        KL.CLANS[901] = {'id': 901, 'diplomacy': [{'clan': 902, 'type': 3}]}
        KL.CLANS[902] = {'id': 902, 'diplomacy': [{'clan': 901, 'type': 3}]}
    try:
        OS.on_kill(w1, w2)
    finally:
        with KL.LOCK:
            KL.CLANS.pop(901, None), KL.CLANS.pop(902, None)
    assert gains[-1]['honor'] > 0 and RT.counters(p1)['friendly'] == 2, gains[-1]
    print("A member of a clan at war from one's own company: no penalty, PvP reward: OK")


def drone_points():
    """The drone points table for killing a player: the row is the victim, the column the killer's ship (forum 127526)."""
    t = E['drone_points']['player']
    assert t['ship_goliath'] == [25] * 10 and t['ship_phoenix'][0] == 10 and t['ship_phoenix'][-1] == 0
    p1, p2, w1, w2, _ = pair()
    p1.d['drones'] = [{'type': 'drone_iris', 'level': 1, 'points': 0}]
    got = []
    w1.add_drone_points = lambda n: got.append(n) or []
    p1.ship = lambda: {'lootId': 'ship_goliath'}
    w1.pvp_drone_points('ship_phoenix')
    w1.pvp_drone_points('ship_vengeance')
    w1.pvp_drone_points('ship_unknown')                     # not in the table: Goliath class
    assert got[0] == world.SET.amount('drone_xp', 0) and got[1] == world.SET.amount('drone_xp', 6), got
    assert got[2] == world.SET.amount('drone_xp', 25)
    print('Drone points table for killing a player: OK')


def hall_of_fame():
    """Best user score EP/1000 + HP/100 (real save 416,032,909 EP, 27,810 HP -> 416,311); a ship type not in the table 0;
    instant repair 10 vouchers."""
    pr = T.new_profile('fp_hof')
    pr.d['pilot']['ep'], pr.d['pilot']['honourPoints'] = 416032909, 27810
    assert RT.user_score(pr) == 416310 or RT.user_score(pr) == 416311
    pr.ship()['lootId'] = 'ship_sentinel'
    assert RT.ship_type(pr) == 0
    assert world.REPAIR_VOUCHERS == 10
    print('User score EP/1000 + HP/100, Sentinel type 0, instant repair 10 vouchers: OK')


def names():
    """Pilot name 3-20, forbidden characters (< > @ + ' " & % ; / \\ ? |; space and -- allowed: a single rule with the panel, names.py, PR #59), in use, staff/profanity; 48 h wait;
    a clan name/tag is also rejected by forbidden words (Game Rules 7)."""
    import game
    assert KL.is_banned('Admin_Kaan') and KL.is_banned('d4rk0rbit') and KL.is_banned('GM') and not KL.is_banned('Gemici')
    g = types.SimpleNamespace(profile=T.new_profile('fp_name2'), shop=types.SimpleNamespace(lang='tr'), social=types.SimpleNamespace(chat=None))
    rename = lambda n: game.Session.rename(g, n)[1]
    msg = lambda r: json.dumps(r['baseStackCommand'], ensure_ascii=False, default=str)
    r = rename('ab')
    assert not r['success'] and r['baseStackCommand'] == SHP.stack_msg('change_pilotname_error_signs_number')
    for bad in ('ab<cd', 'ab|cd', "ab'cd", 'ab?cd', 'ab%cd'):
        r = rename(bad)
        assert not r['success'] and r['baseStackCommand'] == SHP.stack_msg('change_pilotname_error_signs_illegal'), bad
    r = rename('Moderator1')
    assert not r['success'] and 'izin verilmiyor' in msg(r)
    r = rename('YeniAd_01')
    assert r['success'] and g.profile.d['pilot']['userName'] == 'YeniAd_01'
    assert r['baseStackCommand'] == SHP.stack_msg('change_pilotname_success')
    r = rename('BaskaAd_02')
    assert not r['success'] and '48 saatte' in msg(r)
    g.profile.d['name_change'] -= 48 * 3600 + 1
    assert rename('BaskaAd_02')['success']
    print('Pilot name rules (3-20, forbidden characters, forbidden name, 48 h) and forbidden clan name: OK')


def connections():
    """Settings -> Support / Account Center: links.php serves local info pages (not 404)."""
    L = web.links()
    assert set(L) == {'forum', 'help', 'credits', 'imprint', 'support', 'accountCenter'}
    assert all(v.startswith(web.BASE + 'info/') for v in L.values())
    assert 'Account Center' in web.info_page('accountCenter') and 'chat_reports' in web.info_page('support')
    old, web.stored_lang = web.stored_lang, lambda path=None: 'tr'                # Turkish login language: the page is Turkish
    try:
        assert 'Hesap Merkezi' in web.info_page('accountCenter') and 'OpenOrbit' in web.info_page('yok')
    finally:
        web.stored_lang = old
    print('links.php local info pages: OK')


class Client:
    def __init__(self, srv, name, uid):
        self.c = CHT.Connection(srv, None, 'ep_' + name)
        self.out = []
        self.c.send = self.out.append
        self.c.user = {'userId': name, 'id': str(uid), 'globalId': 'g' + str(uid), 'role': 'chatter'}
        self.c.handlers.add('/userRoomInvite/7_%s/' % name)
        srv.conns[self.c.ep] = self.c
        self.srv = srv

    def req(self, path, rid, **data):
        self.srv.on_message(self.c, {'t': CHT.T_REQUEST, 'path': path, 'data': data, 'requestId': rid})
        return self.out[-1]


def chat_rooms():
    """/create, /invite, /join, /leave, /close and /report (official forum 127334, 132515; the client's AChatGameClientConnection)."""
    srv = CHT.Chat(log=lambda *a: None, port=0)
    srv.report_path = os.path.join(tempfile.mkdtemp(), 'report.jsonl')
    a, b = Client(srv, 'Ali', 1), Client(srv, 'Veli', 2)
    r = a.req('/roomSvc/usr/createRoom/', 1, roomName='private_kahve')
    assert r == {'t': CHT.T_RESPONSE, 'requestId': 1, 'data': {'success': True}}
    room = a.out[-2]['data']                                   # the room before the reply (the client looks it up with GetRoomByName)
    assert room == {'roomType': 'private_kahve', 'roomClass': 'usr', 'newRoomName': 'private_kahve'}
    assert a.req('/roomSvc/usr/createRoom/', 2, roomName='private_kahve')['errorMsg'] == 'room already exists'
    assert b.req('/roomSvc/usr/inviteUser/', 3, roomName='private_kahve', whisperId='7_Ali')['errorMsg'] == 'Not creator of this channel'
    assert a.req('/roomSvc/usr/inviteUser/', 4, roomName='private_kahve', whisperId='7_Yok')['errorMsg'] == 'user no longer logged in'
    assert b.req('/roomSvc/usr/acceptInvite/', 5, roomName='private_kahve').get('errorMsg') == 'no playerId found'
    assert a.req('/roomSvc/usr/inviteUser/', 6, roomName='private_kahve', whisperId='9_veli') == {'t': CHT.T_RESPONSE, 'requestId': 6, 'data': {'success': True}}
    inv = b.out[-1]
    assert inv['path'] == '/userRoomInvite/7_Veli/' and inv['data']['roomName'] == 'private_kahve'
    assert inv['data']['invitingUserData']['userId'] == 'Ali'
    assert b.req('/roomSvc/usr/acceptInvite/', 7, roomName='private_kahve') == {'t': CHT.T_RESPONSE, 'requestId': 7, 'data': {'success': True}}
    assert b.out[-2]['data']['newRoomName'] == 'private_kahve'
    route = '/room/usr/private_kahve/'
    a.c.handlers.add(route)
    b.c.handlers.add(route)
    srv.relay(a.c, route, {'msg': 'merhaba'})
    assert b.out[-1]['data']['msg'] == 'merhaba'
    b.req('/roomSvc/usr/removeUser/', 8, roomName='private_kahve', whisperId='7_Veli')
    assert route not in b.c.handlers and '2' not in srv.rooms['private_kahve']['members']
    assert a.req('/roomSvc/usr/close/', 9, roomName='private_kahve') == {'t': CHT.T_RESPONSE, 'requestId': 9, 'data': {'success': True}}
    assert 'private_kahve' not in srv.rooms and route not in a.c.handlers
    for i in range(CHT.ROOM_LIMIT):
        a.req('/roomSvc/usr/createRoom/', 20 + i, roomName='private_o%d' % i)
    assert a.req('/roomSvc/usr/createRoom/', 30, roomName='private_extra')['errorMsg'] == 'no more private rooms allowed'
    # /report: the <room path>/reportUser request goes to the server log
    r = a.req('/room/global/local//reportUser', 40, targetUserId='Veli', targetGlobalId='g2', reason='', reasonKey='chat_report_spam',
              message='ads')
    assert r == {'t': CHT.T_RESPONSE, 'requestId': 40, 'data': {'success': True}}
    row = json.loads(open(srv.report_path, encoding='utf8').read().splitlines()[-1])
    assert row['reporter'] == 'Ali' and row['targetUserId'] == 'Veli' and row['reasonKey'] == 'chat_report_spam'
    # server-side flood check
    route = '/room/global/local/'
    b.c.handlers.add(route)
    a.c.joined.add(route)
    n, a.c.history = len(b.out), []
    for i in range(CHT.FLOOD_LIMIT + 3):
        srv.relay(a.c, route, {'msg': 'x%d' % i})
    assert len(b.out) - n == CHT.FLOOD_LIMIT
    print('Chat private rooms (create, invite, join, leave, close, limit), /report log, flood check: OK')


def main():
    reward_and_pushing()
    friendly_fire()
    drone_points()
    hall_of_fame()
    names()
    connections()
    chat_rooms()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
