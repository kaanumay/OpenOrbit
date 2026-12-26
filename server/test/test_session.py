"""Session details test (no client): the exit countdown, its cancel and its interruption under attack (0|l, the connection closes),
re-sending an unknown NPC with "i|<id>", silence for requests the real server does not answer either, fixed replies matching only the suitable record (Hall of Fame type, Skylab
module), the Skylab window, writing the mission window filter to the profile, the config transition wait, the pilot card, group invite block
and error, key reset, no leftovers from the record and no repeated window items in the login bundle (E10).
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_session.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_session_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.closed = False

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def shutdown(self, how):
        self.closed = True

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def legacy(self, i):
        return [f['message'] for t, n, f in self.msgs[i:] if n == 'LegacyModule']


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=18500, y=2000)
    game.PROFILE = pr
    game.LOGOUT_SEC = 0.3
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    w = s.world
    try:
        # requests the real server does not answer either: nothing goes
        i = len(sock.msgs)
        for name in ('TrackVariableRequest', 'AutopilotStatus', 'Birthday2025PointRewardRequest', 'HintWindowClosedRequest'):
            req(name)
        req('LegacyModule', message='LF|c')
        req('LegacyModule', message='JCPU|GET')
        assert all(n in ('MoveCommand', 'BeaconCommand', 'MapAssetActionAvailableCommand', 'ShipCreateCommand', 'ShipRemoveCommand',
                         'QuestGiversAvailableCommand', 'AttributeShieldUpdateCommand') for n in sock.names(i)), sock.names(i)
        # a closed tooltip (live trial: it reopened at every login) stays in the profile; it does not open at login, it moves to the archive list
        lb = dict(s.with_quests(game.login_batch('entry')))
        assert lb['HintWindowAddComand']['window']['content'] == 12
        req('HintWindowClosedRequest', closedWindow={'_': 'HintWindowModule', 'content': 12}, wasOpenedFromArchive=False)
        req('HintWindowClosedRequest', closedWindow={'_': 'HintWindowModule', 'content': 13}, wasOpenedFromArchive=True)
        assert pr.d['hints_closed'] == [12]
        lb = dict(s.with_quests(game.login_batch('entry')))
        assert 'HintWindowAddComand' not in lb and [w['content'] for w in lb['HintWindowListInitCommand']['windows']] == [13, 14, 12]
        # E10: no leftovers from the record's account (R-Zone, CTB, 0|TR, 0|8); window items once at login, with the profile's place and
        # visibility, none in the ready bundle and on map change (an open Contacts / Ship Warp used to close); JV from the vouchers
        req('UIWindowUpdateRequest', itemId='contacts', posX=321, posY=123, width=320, height=400, maximized=True)
        for kind in ('entry', 'ready'):
            b = game.login_batch(kind)
            assert not {n for n, f in b} & game.DEAD_TEMPLATE
            assert not [f for n, f in b if n == 'LegacyModule' and f['message'] in game.DEAD_LEGACY]
        names = [n for n, f in game.login_batch('ready')]                  # the look of the zones (the obstacles' asteroids) with this
        assert names.count('POIReadyCommand') == 1 and names.index('POIReadyCommand') > max(
            (k for k, n in enumerate(names) if n == 'MapAddPOICommand'), default=-1)
        b = game.login_batch('entry')
        wins = [f for n, f in b if n == 'WindowItemCommand']
        assert len(wins) == len({f['itemId'] for f in wins}) and not any(f['maximized'] for f in wins)
        c = next(f for f in wins if f['itemId'] == 'contacts')
        assert (c['posX'], c['posY'], c['visible']) == (321, 123, True)
        assert not [n for n, f in game.login_batch('ready') + game.login_batch('entry', first=False) if n == 'WindowItemCommand']
        jv = [f['message'] for n, f in b if n == 'LegacyModule' and f['message'].startswith('0|A|JV|')]
        assert jv == [dict(game.CIT.vouchers_msg(pr)[1])['message']]
        # the Assembly filter comes back at login
        s.assembly.set_filter({'filterType': 1, 'assemblyWindowSettingsModule': {'_': 'AssemblyWindowSettingsModule', 'filterType': 1}})
        assert ('AssemblyWindowSettingsModule', {'filterType': 1}) in s.with_quests(game.login_batch('entry'))
        # i|<id>: an NPC the client does not know is re-sent
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            n = w.spawn_npc_at('84', hx + 400, hy)
            w.visible.discard(n.id)
        i = len(sock.msgs)
        req('LegacyModule', message='i|%d' % n.id)
        assert sock.first(i, 'ShipCreateCommand')['userId'] == n.id and n.id in w.visible
        # fixed reply: only the 8 used records are loaded (E10; Hall of Fame, logbook, Skylab are in code); a field difference cuts the reply,
        # a news list difference (LOOSE_FIELDS) does not cut
        assert set(game.TEMPLATE.replies) <= game.USED_RESPONSES and 'GalaxyGateBuilderInfoRequest' in game.TEMPLATE.replies
        assert game.TEMPLATE.response('HallOfFameTopRequest', {'type': 4}) is None
        assert game.TEMPLATE.response('LogbookDataListRequest', {'startIndex': 20}) is None
        assert game.TEMPLATE.response('CommandCenterNewsInfoRequest', {'newsInfo': []})
        assert game.TEMPLATE.response('InternalPilotBioRequest', {'userId': 1}) is None
        # Skylab window (the reply used to be written to the skill tree request by mistake)
        i = len(sock.msgs)
        req('SkylabActionRequest', countEndurium=0, countPromerium=0, countDuranium=0, countSeprom=0, construction='', countTerbium=0,
            countXenomit=0, transportMode='', subaction='', countPrometid=0, countPrometium=0)
        assert {'SkylabMainViewCommand', 'SkylabUnifiedReceiptCommand'} <= set(sock.names(i))
        i = len(sock.msgs)
        req('SkillTreeListRequest')
        assert sock.first(i, 'SkillTreeListCommand') and not sock.first(i, 'SkylabMainViewCommand')
        # mission window filter in the profile
        req('QuestSettingsRequest', questSettingsModule=None, showAll=False)
        assert 'questSettingsModule' in pr.d['settings']
        # config transition: the second within 5 s is rejected
        i = len(sock.msgs)
        req('LegacyModule', message='S|CFG|2|%d|x' % pr.user_id)
        req('LegacyModule', message='S|CFG|1|%d|x' % pr.user_id)
        assert pr.ship()['active_config'] == 2 and '0|A|STM|config_change_failed_time' in sock.legacy(i)
        s.shop.last_config = 0
        req('LegacyModule', message='S|CFG|1|%d|x' % pr.user_id)
        assert pr.ship()['active_config'] == 1
        # pilot card: the saved info is on the card
        i = len(sock.msgs)
        req('InternalPilotBioUpdateRequest', age=30, interest='space', city='Ankara', country='TR', month=5, day=7, userId=pr.user_id)
        assert sock.first(i, 'InternalPilotBioUpdateResultsCommand')['success'] is True
        i = len(sock.msgs)
        req('InternalPilotBioRequest', userId=pr.user_id)
        bio = sock.first(i, 'InternalPilotBioUserProfileCommand')
        assert (bio['age'], bio['city'], bio['interest']) == (30, 'Ankara', 'space'), bio
        # play time in hours (live test H28: the card always showed 0 hours)
        pr.d['play_sec'] = 3 * 3600 + 5
        i = len(sock.msgs)
        req('InternalPilotBioRequest', userId=pr.user_id)
        assert sock.first(i, 'InternalPilotBioUserProfileCommand')['playTime'] == 3 and pr.d['play_sec'] >= 3 * 3600 + 5
        # group invite block on/off
        i = len(sock.msgs)
        req('GroupInvitationBlockToggleRequest')
        req('GroupInvitationBlockToggleRequest')
        assert [f['active'] for t, nm, f in sock.msgs[i:] if nm == 'InvitationBlockModule'] == [True, False]
        # group invite: no player on an offline server (E10: the client stayed without a reply)
        i = len(sock.msgs)
        s.on_packet('InvitationCreationRequest', 0, {'name': 'one_of'}, None)
        assert sock.first(i, 'InvitationErrorCommand')['error'] == 2
        # Settings > Keyboard > Reset: keys from the seed
        pr.d['key_bindings'] = []
        req('ResetSettingsRequest')
        assert pr.d['key_bindings'] == pr._from_seed(pr.seed)['key_bindings'] and pr.d['key_bindings']
        # ship teleport: the reply in the record
        i = len(sock.msgs)
        req('UIButtonTriggerRequest', itemId='ship_warp')
        assert '0|A|STM|msg_swnoactiveships' in sock.legacy(i) and sock.first(i, 'ShipWarpNotAllowedCommand') is not None
        # exit: nothing happens if cancelled; if not, at the end of the time 0|l and the connection closes
        i = len(sock.msgs)
        req('UIButtonTriggerRequest', itemId='logout')
        req('LogoutCancelRequest')
        time.sleep(0.6)
        assert '0|l' not in sock.legacy(i) and not sock.closed
        # under attack the exit is interrupted: 0|t without the player's own cancel, the client's "Logout not possible" (flashres logoutbreak)
        hit = lambda: w.send(w.hurt_hero(1, n))
        miss = lambda: w.send([('AttackMissedCommand', dict(attackType=game.world.mod('AttackTypeModule', attackTypeValue=1),
                                                            targetUserId=w.hid, skillColorId=0))])
        for attack in (hit, miss):
            i = len(sock.msgs)
            req('UIButtonTriggerRequest', itemId='logout')
            attack()
            attack()                                              # said once: the second shot has no countdown to interrupt
            time.sleep(0.6)
            assert sock.legacy(i).count('0|t') == 1 and '0|l' not in sock.legacy(i) and not sock.closed, sock.legacy(i)
        # not an attack on the hero: radiation (attacker 0), a shot at somebody else; the exit goes on
        i = len(sock.msgs)
        req('UIButtonTriggerRequest', itemId='logout')
        w.send(w.hurt_hero(1))
        w.send([('AttackMissedCommand', dict(attackType=game.world.mod('AttackTypeModule', attackTypeValue=1),
                                                     targetUserId=n.id, skillColorId=0))])
        t = time.time()
        while not sock.closed and time.time() - t < 3:
            time.sleep(0.05)
        assert sock.closed and '0|l' in sock.legacy(i) and os.path.exists(os.path.join(TMP, 'profile.json'))
    finally:
        if s.world:
            s.world.stop()
    print('OK: exit (cancel, under attack, 0|l, record), i|<id>, silent requests, fixed reply matching, Skylab window, mission filter, '
          'config wait, pilot card, invite block and error, key reset, login bundle (E10), ship teleport (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
