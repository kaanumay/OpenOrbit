"""Audit 2026-11-22 (S1): game server core (session, wire, web login, profile, friend mode). No client, ports or real saves."""
import json, os, sys, tempfile, time, unittest
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_s1_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
TMP = tempfile.mkdtemp(prefix='oo_s1_logs_')
sys.argv = ['game.py', TMP]                      # web.py and game.py take the log folder from argv on import

import protocol as P          # noqa: E402
import web                    # noqa: E402
import name_log as NL         # noqa: E402
import multiplayer as CO      # noqa: E402


class Wire(unittest.TestCase):
    def test_first_packet_split_by_tcp(self):
        """VersionRequest has a 4-byte length; when its first bytes come alone it was read as a 3-byte length (empty payload, then garbage)."""
        payload = P.encode_message('VersionRequest', {'version': '1.1.119'})
        data = len(payload).to_bytes(4, 'big') + payload
        for cut in (1, 3, 5):
            fr = P.Framer(client_side=True)
            self.assertEqual(fr.feed(data[:cut]) + fr.feed(data[cut:]), [payload], cut)
        fr = P.Framer(client_side=True)                    # later packets: 3-byte length as before
        ka = P.encode_message('KeepAlive', {})
        self.assertEqual(fr.feed(data + P.frame(ka)), [payload, ka])

    def test_string_longer_than_client_int16(self):
        """The client reads every string length with ReadInt16: 32768+ bytes would be negative there; the encoder refuses (logged, skipped)."""
        P.encode_message('LegacyModule', {'message': 'x' * 32767})
        with self.assertRaises(P.EncodeError):
            P.encode_message('LegacyModule', {'message': 'x' * 32768})
        mid, name, f, left, err = P.decode_message(P.encode_message('LegacyModule', {'message': 'a\U0001F680b'}))
        self.assertEqual((f['message'], err, left), ('a\U0001F680b', None, 0))     # non-BMP: plain UTF-8 (Encoding.UTF8 in the client)


class Web(unittest.TestCase):
    def test_cdn_drive_part_cannot_leave_the_folder(self):
        """Windows: os.path.join treats 'C:..' as a drive-relative part; '/C:../secret' read files outside the CDN folder (CORS *)."""
        base = tempfile.mkdtemp(prefix='oo_s1_cdn_')
        cdn = os.path.join(base, 'cdn')
        os.makedirs(os.path.join(cdn, 'do_img'))
        open(os.path.join(base, 'secret.txt'), 'w').write('save')
        open(os.path.join(cdn, 'do_img', 'a.png'), 'wb').write(b'png')
        drive = os.path.splitdrive(base)[0] or 'C:'
        with mock.patch.object(web, 'CDN_DIR', cdn), mock.patch.object(web, 'cdn_fetch', lambda rel, p: False):
            self.assertEqual(web.cdn_file('/do_img/a.png'), ('image/png', b'png'))
            for path in ('/%s../secret.txt' % drive, '/do_img/%s../%s../secret.txt' % (drive, drive), '/../secret.txt',
                         '/%s/Windows/win.ini' % ('D:' if drive.upper() == 'C:' else 'C:')):
                self.assertIsNone(web.cdn_file(path), path)

    def _node(self, d):
        p = os.path.join(tempfile.mkdtemp(prefix='oo_s1_web_'), 'profile.json')
        json.dump(d, open(p, 'w', encoding='utf8'))
        return web.login_node(('localtest', p, None))

    def test_launcher_faction_and_ship(self):
        """K2-01/K2-03: hangars.data.faction is the client's "mmo"/"eic"/"vru" (LaunchShow.UpdateJob; recording "eic"); the ship strip's
        name and model as in the recording (Sentinel Carbonite 424, G-Bastion 59)."""
        d = {'pilot': {'userId': 7, 'factionId': 2}, 'ship': {'typeId': 'ship_sentinel_design_sentinel-carbonite'}, 'position': {'mapId': 5}}
        h = self._node(d)['hangars']['data']
        self.assertEqual(h['faction'], 'eic')
        self.assertEqual((h['hangars'][0]['shipName'], h['hangars'][0]['modelId']), ('Sentinel Carbonite', 424))
        d['pilot']['factionId'], d['ship']['typeId'] = 3, 'ship_g-bastion'
        h = self._node(d)['hangars']['data']
        self.assertEqual((h['faction'], h['hangars'][0]['shipName'], h['hangars'][0]['modelId']), ('vru', 'G-Bastion', 59))
        self.assertEqual(web.ship_name('ship_a-elite_design_a-elite-blaze'), 'A-Elite Blaze')
        self.assertEqual(web.ship_name('ship_goliath'), 'Goliath')


class NameLog(unittest.TestCase):
    def test_add_keeps_an_event_another_process_just_wrote(self):
        """The game's add() used the 1 s cache: an event the panel had written within that second was overwritten (lost, sequence reused)."""
        NL.add([{'type': 'delete', 'name': 'a'}])
        NL.read()                                         # cached now
        p = NL.file()
        d = json.load(open(p, encoding='utf8'))
        d['events'].append({'type': 'delete', 'name': 'panel', 'n': d['events'][-1]['n'] + 1, 't': time.time()})
        json.dump(d, open(p, 'w', encoding='utf8'))       # the panel's write (another process)
        os.utime(p, ns=(time.time_ns(), time.time_ns() + 10 ** 7))
        n = NL.add([{'type': 'name', 'old': 'b', 'new': 'c'}])
        ev = json.load(open(p, encoding='utf8'))['events']
        self.assertIn('panel', [e.get('name') for e in ev])
        self.assertEqual([e['n'] for e in ev], list(range(1, n + 1)))


    def test_emptied_bot_clan_loses_its_battle_station(self):
        """S6: a bot clan emptied from the panel was deleted but its station kept the dead clan id (nameless, modules to nobody)."""
        import clan as KL, cbs as CB
        from types import SimpleNamespace
        k = {'id': 77, 'name': 'Gone', 'tag': 'GN', 'leader': 'botx', 'members': {'botx': {'name': 'botx', 'uid': 1800000005}}}
        host = SimpleNamespace(d={'cbs': {'asteroids': {'3': {'owner': 'bot', 'clan': 77, 'state': 'built'},
                                                        '4': {'owner': 'bot', 'clan': 78, 'state': 'built'}}}})
        calls = []
        with mock.patch.object(KL, 'CLANS', {77: k}), mock.patch.object(KL, 'DELETED', {}), mock.patch.object(KL, 'save', lambda: None), \
                mock.patch.object(KL, 'BOT_NAME_N', NL.last()), mock.patch.object(CB, 'shared', lambda: host), \
                mock.patch.object(CB, 'bot_demolish', lambda aid, *a, **kw: calls.append(aid)):
            NL.add([{'type': 'delete', 'name': 'botx'}])
            NL.apply_clans(KL)
            self.assertNotIn(77, KL.CLANS)
        self.assertEqual(calls, [3])


class FriendMode(unittest.TestCase):
    def test_guest_name_with_separator_refused(self):
        """A '|' in the name breaks the old text lines that carry it (%NAME%|<name>); the in-game rename forbids it too."""
        d = {'pilot': {'userId': 1, 'userName': 'a|b'}, 'ship': {}, 'position': {'mapId': 1, 'x': 0, 'y': 0}}
        self.assertIn('|', CO.valid_profile(d))
        d['pilot']['userName'] = 'ab'
        self.assertIsNone(CO.valid_profile(d))


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            self.msgs.append((name, f))

    def recv(self, n):
        return b''

    def shutdown(self, how):
        pass

    def close(self):
        pass


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import game
        cls.game = game

    def session(self):
        from player_profile import Profile
        pr = Profile(self.game.TEMPLATE.entry.get('seed'), os.path.join(tempfile.mkdtemp(prefix='oo_s1_pr_'), 'profile.json'))
        pr.d['position'].update(mapId=5, x=18500, y=2000)
        self.game.PROFILE = pr
        sock = FakeSock()
        return self.game.Session(sock, ('test', 0)), sock, pr

    def test_recycle_dont_show_again_sent_back(self):
        """K2-02: RerollWindowSettingsRequest was stored but never sent; the client's DontShowPopup started false on every login."""
        s, sock, pr = self.session()
        pr.d['reroll_settings'] = {'_': 'RerollWindowSettingsModule', 'rerollPopupSettings': True}
        req = lambda name, **f: s.on_packet(name, 0, f, None)
        try:
            req('VersionRequest', version='x')
            req('LoginRequest')
            req('ReadyRequest', readyTypeStr='', readyType=1)
            self.assertIn(('RerollWindowSettingsModule', {'rerollPopupSettings': True}), sock.msgs)
        finally:
            if s.world:
                s.world.stop()

    def test_exit_countdown_does_not_outlive_the_session(self):
        """The logout timer kept running after the connection closed: save, 0|l and close on the dead session seconds later."""
        s, sock, pr = self.session()
        with mock.patch.object(self.game, 'LOGOUT_SEC', 30.0):
            s.logout_start()
        s.on_packet('LogoutCancelRequest', 0, {}, None)    # the recording: 0|t after the player's cancel (NetConnectionHelper "t")
        self.assertIsNone(s.logout_timer)
        self.assertEqual(sock.msgs[-1], ('LegacyModule', {'message': '0|t'}))
        with mock.patch.object(self.game, 'LOGOUT_SEC', 30.0):
            s.logout_start()
        t = s.logout_timer
        closed = []
        def close():                                       # S6/S7: ExtraEvents.close (TDM/SC match, CTB raid); its error must not break teardown
            closed.append(1)
            raise RuntimeError('boom')
        s.extra.close = close
        s.run()                                            # recv returns b'': the client closed
        self.assertIsNone(s.logout_timer)
        self.assertEqual(closed, [1])
        self.assertNotIn(s, self.game.SESSIONS)            # teardown went on after the error
        t.join(1)
        self.assertFalse(t.is_alive())


if __name__ == '__main__':
    unittest.main()
