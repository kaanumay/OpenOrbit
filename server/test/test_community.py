"""Player-to-player functions on the friend server (community.py, group.py, contacts.py, chat.py whisper, mail, shared map; no client):
- group: a non-existent player, invitation (by name and by id, upper/lower case), double invitation, leader-only mode and mode change, reject, accept,
  group creation and growth, invitation info to a third party, status update, ping and its rate limit, follow, leadership, kick,
  connection loss and return, leaving and disbanding, invitation expiry, the group's chat room;
- group sharing: members see each other anywhere on the map, the kill reward is split, a cargo box goes to every member (the owner's),
  a quest counts for the member and does not break its restriction, a non-member gets no share;
- player selection and health tracking, attack warning on a group member and on the other player, the other player's pilot card;
- contacts: login list, request, double request, accept, mail tab, removing a friend, reject, blocking and the blocked not seeing the blocker, settings,
  going offline;
- whisper (with real chat connections) and leaving a room; mail between players;
- laser end mirrored to the other player's client (so the ship does not stay turned to the target) and old text-based visuals.
The real profile is not used.

Usage: python -I test_community.py
"""
import json, os, socket, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import test_multi_player as TC      # noqa: E402  (fake socket, session, profile; loads game with the guest setting)
import game                         # noqa: E402
import multiplayer as CO           # noqa: E402
import group as GR                   # noqa: E402
import contacts as CT                 # noqa: E402
import shared_maps as OH           # noqa: E402
import chat as CHT                 # noqa: E402
import quest as G                   # noqa: E402
import world                        # noqa: E402
import settings as SET                   # noqa: E402
from legacy_protocol import legacy    # noqa: E402

wait_for, Player = TC.wait_for, TC.Player


def invite(o, name):
    """InvitationCreationRequest (its field is named "name": it clashes with the parameter of Player.req)."""
    o.s.on_packet('InvitationCreationRequest', 0, {'name': name}, None)


def stms(o, i):
    """Keys of the screen texts sent to the player after i (0|A|STM|key|...)."""
    return [str(f['message']).split('|')[3] for f in o.sock.all(i, 'LegacyModule') if str(f['message']).startswith('0|A|STM|')]


def rate():
    """The server's player and two guests on the same map, close to each other."""
    host = TC.new_profile('Sunucu')
    game.PROFILE = host
    out = []
    for i, (name, key) in enumerate((('Misafir', TC.KEY), ('Ucuncu', 'z' * 24))):
        pr = TC.new_profile(name, path=False)
        pr.d['position'].update(x=host.d['position']['x'] + 300 * (i + 1), y=host.d['position']['y'])
        code, r = CO.login(TC.login_body(pr, key), '10.0.0.%d' % (7 + i), game.TEMPLATE.entry.get('seed'), host.user_id)
        assert code == 200, r
        out.append((CO.find(r['session']), r['session']))
    a = Player(TC.LOCAL).ready()
    b = Player(out[0][1], addr='10.0.0.7').ready()
    c = Player(out[1][1], addr='10.0.0.8').ready()
    return host, out, a, b, c


def finish(*players):
    for o in players:
        if o.w:
            o.w.stop()
    CO.GUESTS.clear()
    GR.GROUPS.clear(), GR.MEMBER.clear(), GR.INVITES.clear()
    CT.LAST.clear()


# ------------------------------------------------------------------ group
def group():
    host, guests, a, b, c = rate()
    (mb, sid_b), (mc, _) = guests
    try:
        ha, hb, hc = host.user_id, mb.uid, mc.uid
        # a non-existent player, oneself: "No player exists with this name." (it used to appear on every invitation)
        i = len(a.sock.msgs)
        invite(a, 'yok')
        invite(a, 'Sunucu')
        assert [f['error'] for f in a.sock.all(i, 'InvitationErrorCommand')] == [GR.CANDIDATE_NONEXISTENT] * 2
        # invitation: by name (lowercase), InvitationInitializationCommand and texts to both sides
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        invite(a, 'misafir')
        inv = a.sock.all(i, 'InvitationInitializationCommand')
        assert len(inv) == 1 and inv[0]['inviterId'] == ha and inv[0]['candidateId'] == hb and inv[0]['candidateName'] == 'Misafir'
        assert inv[0]['inviterShip']['shipIcon'] == GR.icon(host.ship()['lootId']) > 1
        assert b.sock.all(j, 'InvitationInitializationCommand') == inv
        assert stms(a, i) == ['msg_grp_inv_sent'] and stms(b, j) == ['msg_grp_inv_received']
        invite(a, 'Misafir')
        assert a.sock.all(i, 'InvitationErrorCommand')[-1]['error'] == GR.DUPLICATE_INVITATION
        # accept: the group is created (the inviter is the leader), both are members (the client expects itself in the list too)
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        b.req('InvitationAcceptRequest', inviterId=ha)
        rem = b.sock.all(j, 'InvitationRemovalCommand')
        assert rem and rem[0]['reason'] == GR.ACKNOWLEDGE and a.sock.all(i, 'InvitationRemovalCommand') == rem
        gi = b.sock.all(j, 'GroupInitializationCommand')
        assert len(gi) == 1 and gi[0]['leaderId'] == ha and [m['id'] for m in gi[0]['members']] == [ha, hb]
        assert a.sock.all(i, 'GroupInitializationCommand') == gi and 'msg_grp_new_member' in stms(a, i)
        m = gi[0]['members'][1]
        assert m['name'] == 'Misafir' and not m['loggedOut'] and m['location']['mapId'] == 1 and m['health']['hp'] > 0
        g = GR.group_of(ha)
        assert g is GR.group_of(hb) and GR.room(g.id) in b.s.social.rooms() and GR.room(g.id) in a.s.social.rooms()
        assert GR.room(g.id) not in c.s.social.rooms()
        # only the leader invites; once the mode is "everyone" a member too
        k = len(b.sock.msgs)
        invite(b, 'Ucuncu')
        assert b.sock.all(k, 'InvitationErrorCommand')[-1]['error'] == GR.BOSS_ONLY
        mode = lambda m: {'_': 'InvitationModeModule', 'mode': m}    # the client sends the group's current mode; the server switches it
        b.req('InvitationModeRequest', mode=mode(GR.MODE_LEADER))    # not the leader: no change
        a.req('InvitationModeRequest', mode=mode(GR.MODE_LEADER))
        assert [f['mode'] for f in b.sock.all(k, 'InvitationModeModule')] == [GR.MODE_EVERYONE]
        a.req('InvitationModeRequest', mode=mode(GR.MODE_EVERYONE))   # back to the leader only, and to everyone again
        invite(b, 'Ucuncu')
        assert b.sock.all(k, 'InvitationErrorCommand')[-1]['error'] == GR.BOSS_ONLY
        a.req('InvitationModeRequest', mode=mode(GR.MODE_LEADER))
        assert [f['mode'] for f in b.sock.all(k, 'InvitationModeModule')] == [GR.MODE_EVERYONE, GR.MODE_LEADER, GR.MODE_EVERYONE]
        # invitation by id (contacts), third-party info to the leader's client; reject
        i, k, n = len(a.sock.msgs), len(b.sock.msgs), len(c.sock.msgs)
        b.req('GroupInvitationRequest', candidateId=hc)
        assert c.sock.all(n, 'InvitationInitializationCommand')[0]['inviterId'] == hb
        assert a.sock.all(i, 'InvitationInitializationCommand')[0]['candidateId'] == hc
        c.req('InvitationRejectRequest', inviterId=hb)
        assert b.sock.all(k, 'InvitationRemovalCommand')[-1]['reason'] == GR.REJECT
        c.req('InvitationRejectRequest', inviterId=hb)
        assert c.sock.all(n, 'InvitationErrorCommand')[-1]['error'] == GR.NO_INVITATION
        # invite again and accept: the new member gets the whole group, the old ones only the new member
        i, k, n = len(a.sock.msgs), len(b.sock.msgs), len(c.sock.msgs)
        invite(b, 'UCUNCU')
        c.req('InvitationAcceptRequest', inviterId=hb)
        assert [x['id'] for x in c.sock.all(n, 'GroupInitializationCommand')[0]['members']] == [ha, hb, hc]
        for o, s in ((a, i), (b, k)):
            assert [x['id'] for x in o.sock.all(s, 'GroupMemberInitializationCommand')] == [hc]
            assert 'msg_grp_new_member' in stms(o, s)
        # status: when a member's health changes, GroupMemberUpdateCommand to the other members
        i = len(a.sock.msgs)
        mc.profile.d['ship']['hitPoints'] -= 100
        GR.update()
        ups = [u for f in a.sock.all(i, 'GroupMemberUpdateCommand') if f['playerId'] == hc for u in f['updates']]
        assert [u['hp'] for u in ups if u['_'] == 'HealthModule'] == [mc.profile.d['ship']['hitPoints']], ups
        GR.update()
        assert not [f for f in a.sock.all(i, 'GroupMemberUpdateCommand') if f['playerId'] == hc][1:]   # nothing is sent if unchanged
        # ping: to the members on the same map; an immediate second one is rejected
        i, k, n = len(a.sock.msgs), len(b.sock.msgs), len(c.sock.msgs)
        a.req('PingPositionRequest', x=1234, y=567)
        a.req('PingPositionRequest', x=1, y=1)
        for o, s in ((a, i), (b, k), (c, n)):
            assert o.sock.all(s, 'PingCommand') == [{'x': 1234, 'y': 567}]
        assert a.sock.all(i, 'GroupErrorCommand') == [{'type': GR.PING_FAILED}] and 'msg_grp_ping_error' in stms(a, i)
        g.ping.clear()
        a.req('PingMemberRequest', memberId=hb)
        bx, by = (int(v) for v in b.w.hero_pos())
        assert a.sock.all(i, 'PingCommand')[-1] == {'x': bx, 'y': by}
        # follow: HeroMoveCommand to the member's position
        a.req('FollowRequest', memberId=hc)
        cx, cy = (int(v) for v in c.w.hero_pos())
        assert a.sock.all(i, 'HeroMoveCommand') == [{'x': cx, 'y': cy}]
        # player selection, again when health changes; no attack on a group member or the other player
        see = lambda o, uid: uid in o.w.players
        assert wait_for(lambda: see(a, hb) and see(b, ha) and see(a, hc)), 'the players do not see each other'
        i = len(a.sock.msgs)
        a.req('ShipSelectRequest', targetId=hb, posX=0, posY=0, radius=0, targetX=0, targetY=0)
        sel = a.sock.all(i, 'ShipSelectionCommand')
        assert sel and sel[0]['userId'] == hb and sel[0]['hitpoints'] == mb.profile.d['ship']['hitPoints'] and a.w.target == hb
        mb.profile.d['ship']['hitPoints'] -= 50
        assert wait_for(lambda: [f for f in a.sock.all(i, 'ShipSelectionCommand') if f['hitpoints'] == mb.profile.d['ship']['hitPoints']])
        a.req('AttackLaserRequest', targetId=hb)
        assert 'msg_grp_attack_impossible' in stms(a, i) and not a.w.attacking
        # the other player's pilot card
        a.req('InternalPilotBioRequest', userId=hb)
        bio = a.sock.all(i, 'InternalPilotBioUserProfileCommand')
        assert bio and bio[-1]['userName'] == 'Misafir' and bio[-1]['userId'] == hb
        # leadership and kick
        i, k, n = len(a.sock.msgs), len(b.sock.msgs), len(c.sock.msgs)
        a.req('KickMemberRequest', memberId=ha)                     # cannot kick oneself
        b.req('ChangeLeaderRequest', memberId=hc)                   # not the leader
        a.req('ChangeLeaderRequest', memberId=hb)
        assert [f['leaderId'] for f in c.sock.all(n, 'LeaderChangeCommand')] == [hb] and g.leader == hb
        b.req('KickMemberRequest', memberId=hc)
        for o, s in ((a, i), (b, k), (c, n)):
            assert o.sock.all(s, 'MemberLeaveCommand') == [{'playerId': hc, 'reason': GR.KICKED}]
        assert GR.group_of(hc) is None and g.members == [ha, hb]
        i = len(a.sock.msgs)
        a.req('AttackLaserRequest', targetId=hc)                    # not in the group; same company, the company's first map (forum 127509)
        assert stms(a, i) in (['no_attack_on_start_maps'], ['friendlyfire'])
        # connection lost: offline; on return it gets the group at login, online
        i = len(a.sock.msgs)
        b.s.run()
        GR.update()
        out = [u for f in a.sock.all(i, 'GroupMemberUpdateCommand') if f['playerId'] == hb for u in f['updates']]
        assert {'_': 'MemberLoggedOutModule', 'loggedOut': True} in out and 'msg_grp_member_logs_out' in stms(a, i)
        i = len(a.sock.msgs)                                        # (the status thread may catch the return earlier too)
        b = Player(sid_b, addr='10.0.0.7').ready()
        gi = b.sock.all(0, 'GroupInitializationCommand')
        assert gi and gi[0]['leaderId'] == hb and [x['id'] for x in gi[0]['members']] == [ha, hb]
        GR.update()
        assert 'msg_grp_member_back' in stms(a, i)
        # leaving: fewer than two remain -> the group disbands
        i, k = len(a.sock.msgs), len(b.sock.msgs)
        a.req('LeaveGroupRequest')
        assert a.sock.all(i, 'MemberLeaveCommand') == b.sock.all(k, 'MemberLeaveCommand') == [{'playerId': ha, 'reason': GR.LEFT}]
        assert b.sock.all(k, 'GroupCloseCommand') == [{}] and 'msg_grp_broken_up' in stms(b, k)
        assert not GR.GROUPS and not GR.MEMBER and GR.room(g.id) not in b.s.social.rooms()
        a.req('LeaveGroupRequest')
        assert a.sock.all(i, 'GroupErrorCommand') == [{'type': GR.NO_GROUP}]
        # invitation expiry
        i, n = len(a.sock.msgs), len(c.sock.msgs)
        invite(a, 'Ucuncu')
        GR.INVITES[(ha, hc)] = time.time() - 1
        GR.update()
        assert a.sock.all(i, 'InvitationRemovalCommand') == c.sock.all(n, 'InvitationRemovalCommand') == \
            [{'inviterId': ha, 'candidateId': hc, 'reason': GR.TIMEOUT}]
        # the one who blocks invitations
        c.req('GroupInvitationBlockToggleRequest')
        invite(a, 'Ucuncu')
        assert a.sock.all(i, 'InvitationErrorCommand')[-1]['error'] == GR.CANDIDATE_BLOCKING
    finally:
        finish(a, b, c)
    print('group: ok')


RESTRICTION = 179                         # "Crossing guard": killing npc 2, 4, 5 is forbidden


def kill_quest(g):
    """An acceptable quest whose only condition is a mapless KILL_NPC, and that alien's type (npc 2, 4 or 5: so that it concerns the RESTRICTION too)."""
    kind = {v.get('npc_id'): t for t, v in world.CFG['types'].items()}
    for q, v in sorted(G.QUESTS.items()):
        cs = list(G.conditions(v['root']))
        if len(cs) == 1 and cs[0]['type'] == G.KILL_NPC and not cs[0]['subConditions'] and cs[0]['matches'] in (['2'], ['4'], ['5']) \
                and not v.get('pool') and g.status(q)[0] == G.NOT_STARTED and int(cs[0]['matches'][0]) in kind:
            return q, kind[int(cs[0]['matches'][0])]
    raise AssertionError('no kill quest')


def group_sharing():
    """Group members on the same map: visibility regardless of distance; the kill reward is split among the stakeholders, a cargo box goes to each (only
    its owner sees and collects it), the quest counts for the member's quest and does not break its restriction; a non-member gets no share."""
    host, guests, a, b, c = rate()
    (mb, _), (mc, _) = guests
    try:
        ha, hb, hc = host.user_id, mb.uid, mc.uid
        invite(a, 'Misafir')
        b.req('InvitationAcceptRequest', inviterId=ha)
        assert GR.group_of(ha) is GR.group_of(hb) is not None and GR.group_of(hc) is None
        pr = mb.profile
        pr.d['quests']['active'].clear()
        # the guest's seed profile has a full cargo (60,000+ ore > 1,680): with a full cargo the box stays in place (world.take_box), so that the box
        # can be collected the cargo ores are emptied (those that do not count toward cargo, like Xenomit, stay)
        pr.d['ores'] = [m for m in pr.d['ores'] if m['oreType']['typeValue'] not in pr.CARGO_ORES]
        COUNT, KIND = kill_quest(b.s.quest)
        for q in (COUNT, RESTRICTION):
            b.s.quest.accept(q)                                     # (the request needs to be next to the quest giver)
        assert all(str(q) in pr.d['quests']['active'] for q in (COUNT, RESTRICTION)), (COUNT, list(pr.d['quests']['active']))
        # visibility: a group member is visible even at the other end of the map, a non-member is not
        hx, hy = (int(v) for v in a.w.hero_pos())
        far = (1000 if hx > a.w.map_w / 2 else a.w.map_w - 1000, 1000 if hy > a.w.map_h / 2 else a.w.map_h - 1000)
        with a.w.lock:
            b.w.hero = world.Mover(*far)
            c.w.hero = world.Mover(far[0], far[1] + 200)
        assert wait_for(lambda: hb in a.w.players and ha in b.w.players and hc not in a.w.players and ha not in c.w.players), \
            (list(a.w.players), list(b.w.players))
        # kill: EP and credits are split between the two stakeholders (each with their own multipliers, rounded up), none for the third
        SET._state['d'] = {'x1_cargo': False}      # cargo from level 10 in their own X-1, no reward from 15 (the guest is level 18)
        pa, pb, pc = host.d['pilot'], pr.d['pilot'], mc.profile.d['pilot']
        ep0, cr0 = [p['ep'] for p in (pa, pb, pc)], [p['credits'] for p in (pa, pb, pc)]
        i, j, k = len(a.sock.msgs), len(b.sock.msgs), len(c.sock.msgs)
        with a.w.lock:
            n = a.w.spawn_npc_at(KIND, hx + 150, hy)
            n.next_think = time.time() + 600
            expected = [-(-w.kill_reward(n)["ep"] // 2) for w in (a.w, b.w)]
            credits = [-(-w.kill_reward(n)['credits'] // 2) for w in (a.w, b.w)]
            assert a.w.stakeholders() == [a.w, b.w]
            a.w.kill(n)
        assert wait_for(lambda: pa["ep"] > ep0[0] and pb["ep"] > ep0[1]), (pa["ep"] - ep0[0], pb["ep"] - ep0[1], expected)
        assert [pa['ep'] - ep0[0], pb['ep'] - ep0[1]] == expected and expected[0] > 0 and pc['ep'] == ep0[2]
        assert [pa['credits'] - cr0[0], pb['credits'] - cr0[1]] == credits and pc['credits'] == cr0[2]
        assert wait_for(lambda: [f for f in b.sock.all(j, 'LegacyModule') if f['message'].startswith('0|LM|ST|EP|%d|' % expected[1])])   # the reward line is collected and sent NOTICE_GAP_SEC later
        # quest: it counted toward b's quest, the "do not kill npc 4" restriction was not broken
        say = next(G.conditions(G.QUESTS[COUNT]['root']))
        assert wait_for(lambda: pr.d['quests']['active'][str(COUNT)].get(str(say['id'])) == 1)
        assert [f for f in b.sock.all(j, 'QuestConditionUpdateCommand') if f['questConditionId'] == say['id']]
        assert str(RESTRICTION) in pr.d['quests']['active'] and not b.sock.all(j, 'QuestFailedCommand')
        # loot: two cargo boxes, owned by the stakeholders; a nearby sees only its own, c none
        owned = lambda: {x['owner']: h for h, x in a.w.boxes.items() if x.get('owner') and x['tip'] in world.CARGO_BOXES}
        assert wait_for(lambda: len(owned()) == 2)
        box = owned()
        assert set(box) == {ha, hb}
        assert [f['hash'] for f in a.sock.all(i, 'AddBoxCommand') if f['hash'] in box.values()] == [box[ha]]
        assert not [f for f in c.sock.all(k, 'AddBoxCommand') if f['hash'] in box.values()]
        # when b comes next to the boxes it sees only its own; cannot collect another's, collects its own
        with a.w.lock:
            b.w.hero = world.Mover(hx + 100, hy)
        assert wait_for(lambda: box[hb] in b.w.seen_items) and box[ha] not in b.w.seen_items
        b.req('CollectBoxRequest', itemHash=box[ha], boxX=0, boxY=0, posX=0, posY=0)
        assert box[ha] in a.w.boxes and not b.w.take_box(box[ha])
        assert b.w.take_box(box[hb]) and box[hb] not in a.w.boxes and box[ha] in a.w.boxes
        # killed by a non-member: the reward and the box are only theirs, the box has no owner (everyone's as before)
        ep0 = [p['ep'] for p in (pa, pb, pc)]
        with a.w.lock:
            cx, cy = (int(v) for v in c.w.hero_pos())
            n = c.w.spawn_npc_at(KIND, cx + 150, cy)
            n.next_think = time.time() + 600
            assert c.w.stakeholders() == [c.w]
            c.w.kill(n)
        assert wait_for(lambda: pc['ep'] > ep0[2] and [x for x in a.w.boxes.values() if not x.get('owner') and x['tip'] in world.CARGO_BOXES
                                                       and abs(x['x'] - cx - 150) < 5])
        assert [pa['ep'], pb['ep']] == ep0[:2]
        # after leaving the group the distant ex-member becomes invisible
        with a.w.lock:
            b.w.hero = world.Mover(*far)
        a.req('LeaveGroupRequest')
        assert wait_for(lambda: hb not in a.w.players and ha not in b.w.players)
    finally:
        SET._state['d'] = {}
        finish(a, b, c)
    print('group sharing: ok')


# ------------------------------------------------------------------ contacts
def contacts():
    host, guests, a, b, c = rate()
    (mb, _), _ = guests
    try:
        ha, hb = host.user_id, mb.uid
        kind = lambda o, s, uid: [[t['entryType'] for t in e['typeCommand']['contactEntryTypes']]
                                 for f in o.sock.all(s, 'ContactListUpdateContactsCommand') for e in f['contacts']
                                 if e['typeCommand']['userId'] == uid]
        init = a.sock.all(0, 'ContactListInitializationCommand')
        assert init and init[0]['contactsCommand']['contacts'] == []
        # request: "outgoing" in the sender's list, "incoming" in the receiver's
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        a.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='misafir')
        assert stms(a, i) == ['log_msg_contact_invite_sent'] and a.sock.all(i, 'ContactUiUnblockCommand') == [{}]
        assert kind(a, i, hb) == [[CT.OUTGOING]] and kind(b, j, ha) == [[CT.INCOMING]]
        a.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='Misafir')
        assert stms(a, i)[-1] == 'log_msg_err_already_requested'
        # accept (from the row: only the id)
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        b.req('ContactRequest', contactRequestType=CT.ACCEPT, userId=ha, userName='')
        assert kind(a, i, hb) == [[CT.FRIEND]] and kind(b, j, ha) == [[CT.FRIEND]]
        assert stms(a, i) == ['log_msg_contact_added'] and stms(b, j) == ['log_msg_contact_added']
        assert host.d['contacts']['friend'] == ['Misafir'] and mb.profile.d['contacts']['friend'] == ['Sunucu']
        attrs = {x['_']: x for f in a.sock.all(i, 'ContactListUpdateContactsCommand') for e in f['contacts']
                 for x in e['attributeCommand']['attributes']}
        assert attrs['ContactListEntryAttributeOnlineModule']['online'] and attrs['ContactListEntryAttributeMapModule']['currentMap'] == 1
        a.req('ContactListRequest', startIndex=0)                   # the contacts tab of the mail window
        cl = a.sock.all(i, 'ContactListCommand')[-1]
        assert cl['total'] == 1 and cl['contactList'][0]['userName'] == 'Misafir' and cl['contactList'][0]['userId'] == hb
        assert cl['contactList'][0]['type'] == 0                     # friend (1: pending request, Accept/Decline)
        # removing a friend: it disappears from both lists
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        a.req('ContactRequest', contactRequestType=CT.REMOVE_FRIEND, userId=hb, userName='Misafir')
        assert a.sock.all(i, 'ContactListRemoveContactsCommand') == [{'contactUserIds': [hb]}]
        assert b.sock.all(j, 'ContactListRemoveContactsCommand') == [{'contactUserIds': [ha]}]
        # reject: the sender sees "rejected"
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        b.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='Sunucu')
        a.req('ContactRequest', contactRequestType=CT.REJECT, userId=hb, userName='Misafir')
        assert kind(b, j, ha)[-1] == [CT.REJECTED] and 'log_msg_contact_declined' in stms(b, j)
        b.req('ContactRequest', contactRequestType=CT.DELETE_REQUEST, userId=ha, userName='Sunucu')
        assert b.sock.all(j, 'ContactListRemoveContactsCommand')[-1] == {'contactUserIds': [ha]}
        # blocking: the blocked one's request does not reach the blocker; once removed the list is empty
        i = len(a.sock.msgs)
        a.req('ContactRequest', contactRequestType=CT.BLOCK, userId=0, userName='Misafir')
        assert kind(a, i, hb) == [[CT.BLOCKED]] and stms(a, i) == ['log_msg_contact_blocked']
        b.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='Sunucu')
        assert not host.d['contacts']['incoming'] and mb.profile.d['contacts']['outgoing'] == ['Sunucu']
        a.req('ContactRequest', contactRequestType=CT.UNBLOCK, userId=hb, userName='Misafir')
        assert a.sock.all(i, 'ContactListRemoveContactsCommand')[-1] == {'contactUserIds': [hb]}
        # settings and invitation blocking in the profile
        a.req('ContactListBlockInvitationsModule', blockAllInvitations=True)
        a.req('ContactListSettingsModule', showClanMembers=False, showRequests=True, showBlacklistPlayers=True, showFriends=True)
        assert a.sock.all(i, 'ContactListBlockInvitationsModule') == [{'blockAllInvitations': True}]
        assert host.d['contacts']['invite_block'] and host.d['contacts']['filters']['showBlacklistPlayers']
        c.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='Sunucu')
        assert not host.d['contacts']['incoming']                       # the one blocking invitations does not see
        # a name that is not registered
        n = len(c.sock.msgs)
        c.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='nobody')
        assert stms(c, n) == ['msg_grp_inv_err_candidate_nonexistant']
        # when a friend goes offline the row is updated
        host.d['contacts']['invite_block'] = False
        a.req('ContactRequest', contactRequestType=CT.CREATE, userId=0, userName='Ucuncu')
        c.req('ContactRequest', contactRequestType=CT.ACCEPT, userId=ha, userName='Sunucu')
        i = len(a.sock.msgs)
        c.s.run()
        CT.update()
        on = [x['online'] for f in a.sock.all(i, 'ContactListUpdateContactsCommand') for e in f['contacts']
              for x in e['attributeCommand']['attributes'] if x['_'] == 'ContactListEntryAttributeOnlineModule']
        assert on == [False], on
    finally:
        finish(a, b, c)
    print('contacts: ok')


# ------------------------------------------------------------------ whisper and mail
class ChatClient:
    def __init__(self, port):
        self.c = socket.create_connection(('127.0.0.1', port))
        self.c.settimeout(3)
        self.c.sendall(CHT.HANDSHAKE)
        intro = self.c.recv(5)
        self.c.recv(int.from_bytes(intro[1:5], 'big'))
        self.dec, self.got = CHT.FrameDecoder(), []
        self.send({'space': 'achat', 't': 3, 'role': 'chatter', 'data': {'version': 'v1.04.02cs'}})
        self.ep = self.recv()[0]['endpointObject']['endpoint']

    def send(self, obj):
        self.c.sendall(CHT.client_frame(obj))

    def recv(self, n=1):
        while len(self.got) < n:
            self.got += [b for k, b in self.dec.feed(self.c.recv(65536)) if k == CHT.P_JSON]
        out, self.got = self.got[:n], self.got[n:]
        return out


def whisper_mail():
    srv = CHT.Chat(lambda *a: None, port=0)
    port = srv.start()
    try:
        x, y = ChatClient(port), ChatClient(port)
        ux = {'userId': 'Sunucu', 'id': '1', 'globalId': '1', 'role': 'chatter', 'clanTag': '', 'factionId': '1', 'instanceId': '1'}
        uy = dict(ux, userId='Misafir', id='2', globalId='2')
        assert srv.authenticate(x.ep, ux, [('global', 'global', 'local'), ('group', 'group', 'group_5')])
        assert srv.authenticate(y.ep, uy, [('global', 'global', 'local'), ('group', 'group', 'group_5')])
        x.recv(3), y.recv(3)                                         # loggedIn and two rooms
        y.send({'t': 15, 'handlerType': 'Message', 'path': '/whisper/1_Misafir/', 'requestId': 4})
        assert y.recv() == [{'t': 2, 'requestId': 4}]
        x.send({'t': 8, 'path': '/whisper/1_misafir/', 'data': {'msg': 'greeting'}, 'requestId': 7})
        assert x.recv() == [{'t': 2, 'requestId': 7}]
        got = y.recv()[0]
        assert got['path'] == '/whisper/1_Misafir/' and got['data']['msg'] == 'greeting' and got['endpointObject']['data'] == ux
        x.send({'t': 8, 'path': '/whisper/175_misafir/', 'data': {'msg': 'naber'}, 'requestId': 11})    # another instance id
        assert x.recv() == [{'t': 2, 'requestId': 11}] and y.recv()[0]['data']['msg'] == 'naber'
        x.send({'t': 8, 'path': '/whisper/1_kimse/', 'data': {'msg': 'greeting'}, 'requestId': 8})
        r = x.recv()[0]
        assert r['requestId'] == 8 and r.get('errorReason'), r                # the client writes "user does not exist or is offline"
        # one who left the group no longer listens to the group's room
        for o, rid in ((x, 9), (y, 10)):
            o.send({'t': 15, 'handlerType': 'Message', 'path': '/room/group/group_5/', 'requestId': rid})
            o.recv()
        srv.room_drop('2', 'group', 'group_5')
        assert srv.broadcast('/room/group/group_5/', 'merhaba', x.ep, ux) == 1
    finally:
        srv.stop()
    # mail: to the other player's inbox, a letter icon if connected; error for a non-existent recipient
    host, guests, a, b, c = rate()
    (mb, _), _ = guests
    try:
        i, j = len(a.sock.msgs), len(b.sock.msgs)
        a.req('UserMessageSendRequest', recipients=['misafir'], subject='Merhaba', body='nasılsın dostum', recipientType='user')
        r = a.sock.all(i, 'UserMessageSendCommand')[-1]
        assert r['success'] and r['messageInfoCommand']['recipientIds'] == [mb.uid], r
        got = mb.profile.d['mailer']['incoming'][0]
        assert got['subject'] == 'Merhaba' and got['sender'] == 'Sunucu' and got['sender_id'] == host.user_id
        new = b.sock.all(j, 'UserMessageNewCommand')
        assert new and new[-1]['userMessageInfoCommand']['subject'] == 'Merhaba'
        assert host.d['mailer']['outgoing'][0]['subject'] == 'Merhaba' and host.d['mailer']['incoming'][0]['subject'] != 'Merhaba'
        a.req('UserMessageSendRequest', recipients=['nobody'], subject='Merhaba', body='nasılsın dostum', recipientType='user')
        assert not a.sock.all(i, 'UserMessageSendCommand')[-1]['success']
    finally:
        finish(a, b, c)
    print('whisper and mail: ok')


# ------------------------------------------------------------------ mirrored visuals
def reflection():
    assert OH.uid_list(('AttackAbortLaserCommand', {'uid': 5})) == [5]
    assert OH.uid_list(legacy('0|v|5|6|1|2')) == [5, 6]
    assert OH.uid_list(legacy('0|n|SMB|5')) == [5]
    assert OH.uid_list(legacy('0|n|SD|A|9|0|5|6|7')) == [5, 6, 7]
    assert OH.uid_list(legacy('0|n|A|S|3|5')) == [5]
    assert OH.uid_list(legacy('0|n|ECI|1|5|6|7')) == [5, 6, 7]
    assert OH.uid_list(legacy('0|A|STM|x')) is None and OH.uid_list(('HitpointInfoCommand', {})) is None
    assert OH.uid_list(('AbilityStopCommand', {'activatorId': 5, 'targetIds': [6, 7]})) == [5, 6, 7]
    assert OH.uid_list(('AddMineCommand', {'hash': 'M5_1'})) == [] and OH.uid_list(('AddMineCommand', {'hash': 'U9_1'})) is None
    assert OH.uid_list(legacy('0|n|MIN|M5_1')) == [] and OH.uid_list(legacy('0|n|MIN|U9_1')) is None
    assert OH.uid_list(legacy('0|n|FWG|F5_1|F5_2')) == [] and OH.uid_list(legacy('0|A|HL|5|6|HPT|10|2')) == [5, 6]
    spray = {'_': 'AssetTypeModule', 'typeValue': 69}
    assert OH.uid_list(('AssetCreateCommand', {'type': spray})) == [] and OH.uid_list(('AssetRemoveCommand', {'assetType': spray})) == []
    assert OH.uid_list(('AssetCreateCommand', {'type': dict(spray, typeValue=35)})) is None
    host, guests, a, b, c = rate()
    try:
        assert wait_for(lambda: host.user_id in b.w.players), 'the guest does not see the server player'
        # the other player killed the alien it was attacking: the laser end also goes to the other player's client (the ship stayed turned to the target so its nose
        # did not turn and no engine effect appeared; the path found live: shared_view silently dropped the target)
        j = len(b.sock.msgs)
        with a.w.lock:
            hx, hy = a.w.hero_pos()
            n = a.w.spawn_npc_at('84', hx + 200, hy)
            n.next_think = time.time() + 600
            n.hp = n.d['hp'] = 10 ** 7
            a.w.target, a.w.attacking = n.id, True
        assert wait_for(lambda: a.w.fire)
        with a.w.lock:
            b.w.kill(n)
        assert wait_for(lambda: {'uid': host.user_id} in b.sock.all(j, 'AttackAbortLaserCommand'))
        assert not a.w.attacking
        a.req('AttackAbortLaserRequest')
        assert wait_for(lambda: len([f for f in b.sock.all(j, 'AttackAbortLaserCommand') if f['uid'] == host.user_id]) == 2)
        # old text-based visual (Smart Bomb): goes to the one who recognizes it
        a.w.send([legacy('0|n|SMB|%d' % host.user_id)])
        assert wait_for(lambda: [f for f in b.sock.all(j, 'LegacyModule') if f['message'] == '0|n|SMB|%d' % host.user_id])
        a.w.send([('EmoteActivationCommand', {'userId': host.user_id, 'lootId': 'x'})])
        assert wait_for(lambda: {'userId': host.user_id, 'lootId': 'x'} in b.sock.all(j, 'EmoteActivationCommand'))
        # P.E.T.: visible in the other players' client (the id depends on the player), removed when it stops; the owner's ship is not rebuilt
        import pet as PT
        k = len(b.sock.msgs)
        with a.w.lock:
            host.d['pet'] = PT.new_pet(host)
            a.s.pet.launch()
        pid = a.s.pet.pid
        assert pid == PT.PID_SHARED + host.user_id % 10 ** 7
        assert wait_for(lambda: [f for f in b.sock.all(k, 'PetActivationCommand') if f['ownerId'] == host.user_id and f['petId'] == pid])
        assert b.w.knows(pid) and not c.w.knows(7001)
        with a.w.lock:
            a.s.pet.deactivate()
        assert wait_for(lambda: {'userId': pid} in b.sock.all(k, 'ShipRemoveCommand'))
        assert {'userId': host.user_id} not in b.sock.all(k, 'ShipRemoveCommand') and not b.w.knows(pid)
    finally:
        finish(a, b, c)
    print('mirrored visuals: ok')


def main():
    group()
    group_sharing()
    contacts()
    whisper_mail()
    reflection()
    print('ALL OK')


if __name__ == '__main__':
    main()
