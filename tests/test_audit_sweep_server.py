"""Audit 2026-11-22 (SW1): server core and world sweep. No client, fixed ports or real saves."""
import io, json, os, socket, sys, tempfile, threading, time, unittest
from types import SimpleNamespace
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_sw1_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
TMP = tempfile.mkdtemp(prefix='oo_sw1_logs_')
sys.argv = ['game.py', TMP]                      # web.py and game.py take the log folder from argv on import

import protocol as P          # noqa: E402
from legacy_protocol import legacy   # noqa: E402


class FakeSock:
    def __init__(self, incoming=b''):
        self.fr = P.Framer(client_side=False)
        self.msgs, self.calls, self.incoming = [], [], [incoming] if incoming else []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            self.msgs.append((name, f))

    def recv(self, n):
        return self.incoming.pop(0) if self.incoming else b''

    def shutdown(self, how):
        self.calls.append('shutdown')

    def close(self):
        self.calls.append('close')


class GameBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import game
        cls.game = game

    def session(self, map_id=5, faction=None, sock=None):
        from player_profile import Profile
        pr = Profile(self.game.TEMPLATE.entry.get('seed'), os.path.join(tempfile.mkdtemp(prefix='oo_sw1_pr_'), 'profile.json'))
        pr.d['position'].update(mapId=map_id, x=18500, y=2000)
        if faction:
            pr.d['pilot']['factionId'] = faction
        self.game.PROFILE = pr
        sock = sock or FakeSock()
        s = self.game.Session(sock, ('test', 0))
        self.addCleanup(lambda: s.world and s.world.stop())
        return s, sock, pr

    @staticmethod
    def req(s, name, **f):
        s.on_packet(name, 0, f, None)


class AchievementHold(GameBase):
    """S7-A1: the client drops 0|A|ACG before its first ShipInitializationCommand (MapInfo.IsMapLoaded/IsHeroLoaded): the notice of a login or a
    map change waits until the map is ready, then follows the ready bundle; nothing stays held."""

    def complete(self, s):
        aid = next(a for a, v in self.game.ACV.ACH.items() if len(v['levels']) >= 3)
        once = iter([True])
        with mock.patch.object(s.achievement, 'met', lambda a, c: a == aid and next(once, False)):
            s.achievement.advance([aid])
        return '0|A|ACG|%s_' % aid

    def acg(self, sock, prefix):
        return [i for i, (n, f) in enumerate(sock.msgs) if n == 'LegacyModule' and f['message'].startswith(prefix)]

    def test_login_and_map_change_notices_wait_for_the_map(self):
        s, sock, pr = self.session()
        self.req(s, 'VersionRequest', version='x')
        self.req(s, 'LoginRequest')
        self.assertFalse(s.achievement.ready())
        key = self.complete(s)
        self.assertEqual(self.acg(sock, key), [])                     # held: the client would drop it here
        self.req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        reroll = max(i for i, (n, f) in enumerate(sock.msgs) if n == 'RerollWindowSettingsModule')    # part of the ready bundle
        self.assertEqual(len(self.acg(sock, key)), 1)
        self.assertGreater(self.acg(sock, key)[0], reroll)
        self.assertEqual(s.achievement.held, [])
        s.change_map(5, None, pos=(1000, 1000))                       # map change: held again until the map's ReadyRequest
        self.assertFalse(s.achievement.ready())
        self.complete(s)
        self.assertEqual(len(self.acg(sock, key)), 1)
        self.req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        self.assertEqual(len(self.acg(sock, key)), 2)
        self.assertEqual(s.achievement.held, [])

    def test_a_late_held_notice_goes_with_the_next_tick(self):
        s, sock, pr = self.session()
        self.req(s, 'VersionRequest', version='x')
        self.req(s, 'LoginRequest')
        self.req(s, 'ReadyRequest', readyTypeStr='', readyType=1)
        s.achievement.held.append(legacy('0|A|ACG|late_1|1'))         # another thread held it right as the map became ready
        s.tick(time.time())
        self.assertEqual(len(self.acg(sock, '0|A|ACG|late_1')), 1)
        self.assertEqual(s.achievement.held, [])


class PortalsByCompany(GameBase):
    """S8-17: map_world bakes in the host's company (PLAYER_FACTION) and is cached: a guest of another company got the host's 5-X portals."""

    def test_5x_portals_follow_the_session_company(self):
        H = self.game.H
        s, sock, pr = self.session(map_id=91, faction=2)
        with mock.patch.object(H, 'PLAYER_FACTION', 1):
            self.game.TEMPLATE.produced.pop('91', None)
            out = self.game.TEMPLATE.batch('ready', pr) + self.game.TEMPLATE.batch('entry', pr)
        gates = {f['gateId']: f for n, f in out if n == 'JumpgateCreateCommand'}
        own = [g for g in H.GATES[91] if g.get('only_company') == 2]
        other = [g for g in H.GATES[91] if g.get('only_company') == 1]
        self.assertTrue(own and other and all(g['gateId'] in gates for g in own + other))
        self.assertTrue(all(gates[g['gateId']]['showBubble'] for g in own))
        self.assertFalse(any(gates[g['gateId']]['showBubble'] or gates[g['gateId']]['isVisibleOnMinimap'] for g in other))


class SessionClose(GameBase):
    def test_pet_in_space_starts_its_heat_delay_on_logout(self):
        """S8-11: logging out with the P.E.T. in space skipped the HEAT cooling delay (cool() used an old heat_cooldown)."""
        s, sock, pr = self.session()
        s.pet.active = True
        with mock.patch.object(s.pet, 'stop_heat') as stop:
            s.run()
        stop.assert_called_once()

    def test_second_single_player_client_takes_over(self):
        """S1-11: a second client of the same pilot in single player bound the same PROFILE beside the first one (two worlds, one profile)."""
        s1, sock1, pr = self.session()
        self.req(s1, 'VersionRequest', version='x')
        self.req(s1, 'LoginRequest')
        self.req(s1, 'ReadyRequest', readyTypeStr='', readyType=1)
        w1 = s1.world
        probe = self.game.Session(FakeSock(), ('test', 1), wait=True)     # as game.handle makes it: a connection that sends nothing
        probe.run()                                                  # (PR #44: a local program probing port 8081 cut the playing client)
        self.assertNotIn('shutdown', sock1.calls)
        self.assertIs(self.game.CURRENT, s1)
        self.assertEqual(pr.ach, s1.ach_event)                       # the profile's hooks stay with the playing session
        s2 = self.game.Session(FakeSock(), ('test', 2), wait=True)
        self.req(s2, 'VersionRequest', version='x')
        self.assertNotIn('shutdown', sock1.calls)
        self.req(s2, 'LoginRequest')                                 # the second client takes over at its login
        self.assertIn('shutdown', sock1.calls)
        self.assertTrue(w1.stopped)
        self.assertIs(s2.profile, pr)
        self.assertIs(self.game.CURRENT, s2)
        self.assertEqual(pr.ach, s2.ach_event)

    def test_request_with_a_decode_error_is_not_handled(self):
        """S1-14: a request whose fields could not all be read went on to on_packet with half the fields."""
        version = P.encode_message('VersionRequest', {'version': '1.1.119'})
        move = P.encode_message('MoveRequest', dict(positionX=1, positionY=2, targetX=3, targetY=4))[:-3]
        sock = FakeSock(len(version).to_bytes(4, 'big') + version + P.frame(move))
        s, _, pr = self.session(sock=sock)
        seen = []
        with mock.patch.object(s, 'on_packet', lambda name, mid, f, err: seen.append((name, err))):
            s.run()
        self.assertEqual(seen, [('VersionRequest', None)])

    def test_ship_activation_without_a_world_is_not_at_the_station(self):
        """S1-15: before the map was ready (login, map change) HangarShipActivateShipRequest counted as 'at the station'."""
        s, sock, pr = self.session()
        self.req(s, 'VersionRequest', version='x')
        self.req(s, 'LoginRequest')
        with mock.patch.object(s.shop, 'activate', return_value=([], False)) as act:
            self.req(s, 'HangarShipActivateShipRequest', hangarId=2)
        self.assertIs(act.call_args.kwargs['in_station'], False)


class GracefulStop(GameBase):
    """The panel kills the server 6 s after the stop file: a stuck bot save must not hold the exit, a failing step must not skip the others."""

    def run_stop(self, save, close, budget=1.0):
        order = []
        stop = os.path.join(tempfile.mkdtemp(prefix='oo_sw1_stop_'), '.stop')
        open(stop, 'w').close()
        llm = SimpleNamespace(stop=lambda: order.append('llm'))
        with mock.patch.object(self.game, 'STOP', stop), mock.patch.object(self.game, 'STOP_SEC', budget), \
                mock.patch.object(self.game, 'CURRENT', None), mock.patch.object(self.game.PROFILE, 'save', lambda force=False: save(order)), \
                mock.patch.object(self.game.BOT, 'close', lambda: close(order)), \
                mock.patch.object(self.game.BOT, 'ACTIVE', SimpleNamespace(llm=llm)), \
                mock.patch.object(self.game.os, '_exit', side_effect=SystemExit):
            t = time.time()
            with self.assertRaises(SystemExit):
                self.game.stop_gracefully()
            return order, time.time() - t

    def test_stuck_bot_save_is_bounded(self):
        order, took = self.run_stop(lambda o: o.append('profile'), lambda o: time.sleep(5))
        self.assertLess(took, 2.0)
        self.assertEqual(order, ['profile', 'llm'])                 # profile first; the LLM child is stopped anyway

    def test_a_failing_profile_save_does_not_skip_the_bots(self):
        def save(o):
            raise OSError('locked')
        order, took = self.run_stop(save, lambda o: o.append('bots'))
        self.assertEqual(order, ['bots'])


class WebSession(unittest.TestCase):
    """S1-12: with an empty cookie login.php took the extra client's session even when the main client's browser came after it."""

    def visit(self, web, dosid):
        h = SimpleNamespace(headers={'Cookie': 'dosid=%s' % dosid if dosid else ''}, path='/indexInternal.es?action=internalWebGL',
                            command='GET', server=SimpleNamespace(server_address=('127.0.0.1', 8090)), rfile=io.BytesIO(),
                            wfile=io.BytesIO(), send_response=lambda *a: None, send_header=lambda *a: None, end_headers=lambda: None)
        web.H._all(h)

    def test_main_browser_after_the_extra_one(self):
        import web
        extra = 'x' * 20
        with mock.patch.object(web, 'extra_session', lambda sid: {'uid': 5, 'route': 'r', 'record': 'b'} if sid == extra else None), \
                mock.patch.dict(web._browser, clear=True):
            self.visit(web, extra)
            time.sleep(0.01)
            self.visit(web, None)                                    # the main client's browser (no or the main key)
            empty = SimpleNamespace(headers={'Cookie': ''})
            self.assertEqual(web.request_session(empty, entry=True), web.SESSION)
            self.assertEqual(web.request_session(empty, entry=True), extra)     # the extra client's own empty-cookie login still finds it


class FriendSockets(unittest.TestCase):
    """S1-13: a guest gone without FIN: _cut's close() alone does not wake a blocked recv on Linux; no keepalive found it at all."""

    def test_cut_shuts_down_before_closing(self):
        import multiplayer as CO
        sock = FakeSock()
        q = CO.SendQueue(sock)
        with q.cond:
            q._cut()
        self.assertEqual(sock.calls, ['shutdown', 'close'])

    def test_keepalive_is_on(self):
        import multiplayer as CO
        s = socket.socket()
        try:
            CO.keepalive(s)
            self.assertEqual(s.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE), 1)
        finally:
            s.close()


class ReadErrors(unittest.TestCase):
    """S1-17/18: a read failure of the settings or the world file used to stand for 'defaults' until the file changed again."""

    def test_settings_keep_the_last_good_values(self):
        import settings as SET
        p = os.path.join(tempfile.mkdtemp(prefix='oo_sw1_set_'), 'settings.json')
        key = next(s['key'] for s in SET.SCHEMA if s['type'] == 'bool')
        SET.write(p, {key: not SET.DEFAULTS[key]})
        SET.configure(path=p)
        self.addCleanup(SET.configure, path=False)
        self.assertEqual(SET.get(key), not SET.DEFAULTS[key])
        os.utime(p, ns=(time.time_ns(), time.time_ns() + 10 ** 9))       # the file changed ...
        real = open
        locked = lambda f, *a, **k: (_ for _ in ()).throw(PermissionError('locked')) if f == p else real(f, *a, **k)
        with mock.patch('builtins.open', locked):
            SET._state['read_at'] = 0.0
            self.assertEqual(SET.get(key), not SET.DEFAULTS[key])      # ... but is locked for a moment: the last good value stays
        SET._state['read_at'] = 0.0
        self.assertEqual(SET.get(key), not SET.DEFAULTS[key])          # read again when it can be

    def test_world_file_failure_is_not_the_standard_world_for_good(self):
        import game_data as GD
        p = os.path.join(tempfile.mkdtemp(prefix='oo_sw1_w_'), 'w.json')
        json.dump({'name': 'mine', 'patches': {'shop': {'/products/x': {'price': 1}}}}, open(p, 'w'))
        saved = (GD._WORLD, GD._MTIME, GD._ERROR)
        self.addCleanup(lambda: setattr(GD, '_WORLD', saved[0]) or setattr(GD, '_MTIME', saved[1]) or setattr(GD, '_ERROR', saved[2]))
        real = open
        locked = lambda f, *a, **k: (_ for _ in ()).throw(PermissionError('locked')) if f == p else real(f, *a, **k)
        with mock.patch.dict(os.environ, {'OO_WORLD': p}), mock.patch('time.sleep'):
            GD._WORLD = None
            with mock.patch('builtins.open', locked):
                self.assertEqual(GD.world(), {})
                self.assertIn('could not be read', GD.summary())
                self.assertEqual(GD.refresh(), [])                    # still locked: the current world stays
            self.assertEqual(GD.refresh(), ['shop'])                   # readable again: the shop patch arrives live
            self.assertEqual(GD.world()['name'], 'mine')

    def test_skipped_patch_is_listed_once(self):
        import game_data as GD
        before = list(GD._SKIPPED)
        self.addCleanup(lambda: GD._SKIPPED.__setitem__(slice(None), before))
        for _ in range(3):
            GD.apply({'a': {}}, {'/nope/x': 1}, 'sw1.json')
        self.assertEqual(GD._SKIPPED.count(('sw1.json', '/nope/x')), 1)


class NameLogPrune(unittest.TestCase):
    """S1-10: save/bots/_name_log.json grew without bound; what every consumer on disk has applied (and is a day old) is pruned."""

    def setUp(self):
        import paths as PTH, name_log as NL
        self.PTH, self.NL = PTH, NL
        root = tempfile.mkdtemp(prefix='oo_sw1_nl_')
        for k, v in dict(SAVE=root, SAVES=os.path.join(root, 'slots'), TRASH=os.path.join(root, 'trash'),
                         LEGACY_PROFILE=os.path.join(root, 'profile.json')).items():
            p = mock.patch.object(PTH, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.root = root
        os.makedirs(os.path.join(root, 'bots'))
        old = time.time() - 3 * 86400
        json.dump({'events': [{'type': 'delete', 'name': 'b%d' % n, 'n': n, 't': old} for n in range(1, 7)]},
                  open(NL.file(), 'w', encoding='utf8'))
        NL._cache['mtime'] = None

    def consumer(self, rel, d):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', encoding='utf8').write(d if isinstance(d, str) else json.dumps(d))

    def ns(self):
        return [e['n'] for e in json.load(open(self.NL.file(), encoding='utf8'))['events']]

    def test_prunes_below_the_slowest_consumer(self):
        self.consumer('slots/a/profile.json', {'bot_name_log': 5})
        self.consumer('slots/b/profile.json', {'bot_name_log': 3})
        self.consumer('bots/p1/state.json', '{"version":1,"t":1,"name_log":4,"bots":{}}')
        self.consumer('bots/p1/clans.json', {'bot_name_log': 6})
        self.assertEqual(self.NL.add([{'type': 'delete', 'name': 'new'}]), 7)
        self.assertEqual(self.ns(), [4, 5, 6, 7])
        self.assertEqual([e['n'] for e in self.NL.events_since(3)], [4, 5, 6, 7])

    def test_a_consumer_at_zero_or_unreadable_keeps_everything(self):
        self.consumer('slots/a/profile.json', {'bot_name_log': 6})
        self.consumer('slots/b/profile.json', '{broken')
        self.NL.add([{'type': 'delete', 'name': 'new'}])
        self.assertEqual(self.ns(), list(range(1, 8)))

    def test_the_sequence_goes_on_when_everything_was_applied(self):
        self.consumer('slots/a/profile.json', {'bot_name_log': 6})
        with mock.patch.object(self.NL, 'KEEP_SEC', 0):
            self.NL.add([{'type': 'delete', 'name': 'new'}])
            self.assertEqual(self.ns(), [7])                          # even 7 was applied by nobody yet: it is the newest, it stays
            self.consumer('slots/a/profile.json', {'bot_name_log': 7})
            self.assertEqual(self.NL.add([{'type': 'delete', 'name': 'next'}]), 8)
        self.assertEqual(self.ns(), [8])


class WorldBase(unittest.TestCase):
    def setUp(self):
        from player_profile import Profile
        import world as W
        self.W = W
        tmp = tempfile.mkdtemp(prefix='oo_sw1_w_')
        self.p = Profile(path=os.path.join(tmp, 'pilot.json'))
        self.sent = []
        self.w = W.World(self.p, self.sent.extend, lambda *_: None, 4)
        self.w.hero = W.Mover(5000, 5000)
        self.p.d['ammunition']['ammunition_rocket_r-310'] = 100
        self.p.d['selected']['rocket'] = 'ammunition_rocket_r-310'

    def npc(self, x, y):
        n = self.w.spawn_npc_at('84', x, y)
        n.next_think = 1e18
        return n


class WorldFixes(WorldBase):
    def test_failed_map_change_does_not_leave_the_ship_jumping(self):
        """S2-16: on_jump (change_map) raising left jumping True: no attack, no portal, no move saved, for good."""
        def boom(*a):
            raise RuntimeError('map change failed')
        self.w.on_jump = boom
        self.w.jumping = True
        self.w.later(0, lambda: self.w.jump_done({'target': 2, 'gateId': 1}))
        self.w.step(time.time() + 1)
        self.assertFalse(self.w.jumping)

    def test_friendly_ship_cannot_be_attacked(self):
        """S2-17: the Echoes/Mimesis friendly ship could be targeted; hit_npc refused the damage but every salvo spent ammo."""
        n = self.npc(5100, 5000)
        n.d = dict(n.d, friendly=True)
        self.w.laser_start({'targetId': n.id})
        self.assertFalse(self.w.attacking)
        before = self.p.d['ammunition']['ammunition_rocket_r-310']
        self.w.rocket({'targetId': n.id})
        self.assertEqual(self.p.d['ammunition']['ammunition_rocket_r-310'], before)

    def test_world_cache_is_safe_between_two_worlds(self):
        """S2-15: two worlds of the friend server storing at once raced in the eviction (min over a changing dict, double del)."""
        W = self.W

        class Slow(dict):
            def __getitem__(self, k):
                time.sleep(0)
                return dict.__getitem__(self, k)
        worlds = [W.World(self.p, lambda m: None, lambda *_: None, 4, keep_state=True) for _ in range(2)]
        errors = []

        def hammer(w, tag):
            try:
                for i in range(300):
                    w.cache_key = '%s:%d' % (tag, i % 7)
                    w.save_state()
                    if i % 3 == 0:
                        w.restore_state()
            except Exception as e:
                errors.append(e)
        with mock.patch.object(W, 'WORLD_CACHE', Slow()), mock.patch.object(W, 'WORLD_CACHE_MAX', 2):
            ts = [threading.Thread(target=hammer, args=(w, t)) for w, t in zip(worlds, 'ab')]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(errors, [])

    def test_kill_reward_due_with_the_jump_still_reaches_the_client(self):
        """Review of S2-4/S2-5: a kill reward due in the same step as the portal jump ran after stop() and its EP/credit lines were dropped
        (closed world); stop() now takes over the step's remaining due timers: the reward goes before the map change, other timers end."""
        ran = []

        def reward():
            self.w.send([('RewardLine', {})])
        reward.on_stop = True
        self.w.later(0, self.w.stop)                                  # the portal jump: the session's change_map stops the world
        self.w.later(0, reward)
        self.w.later(0, lambda: ran.append('other'))
        self.w.step(time.time() + 1)
        self.assertIn('RewardLine', [m[0] for m in self.sent])
        self.assertEqual(ran, [])

    def test_session_tick_changing_the_map_ends_the_step(self):
        """A session system that changes the map in the step (Galactic Strife shuffle) stopped the world, but its aliens still thought."""
        n = self.npc(5100, 5000)
        n.next_think = 0
        self.w.session_tick = lambda now: self.w.stop()
        with mock.patch.object(self.w, 'think') as think:
            self.w.step(time.time())
        think.assert_not_called()


class LoginCloak(WorldBase):
    def test_ultimate_cloak_still_running_hides_the_ship_at_login(self):
        """SW2: the login 0|n|INV template looked only at cpu_hidden; a re-login within Ultimate Cloaking's 30 s drew the ship visible."""
        import ship_ability as SA
        item = 'ability_spearhead_ultimate-cloak'
        msg = lambda: self.p.patch_template('LegacyModule', {'message': '0|n|INV|7|0'})['message']
        with mock.patch.object(SA, 'ship_items', lambda p: [item]):
            self.assertEqual(msg(), '0|n|INV|7|0')
            SA.state(self.p)[item] = {'end_time': time.time() + 30}
            self.assertEqual(msg(), '0|n|INV|7|1')
            SA.state(self.p)[item] = {'end_time': time.time() - 1}
            self.assertEqual(msg(), '0|n|INV|7|0')


class ShotMods(WorldBase):
    """S2-13 performance: npc_shoot took p.mods() (~50-115 us) for every alien shot; once per alien loop now. Equal to an uncached p.mods() at
    the loop, and fresh in the next step after an equipment or effect change."""

    def shooters(self, k=3):
        out = []
        for i in range(k):
            n = self.npc(5050 + 20 * i, 5000)
            n.next_think, n.next_shot, n.engaged = 0, 0, True
            out.append(n)
        return out

    def run_step(self):
        calls, shots = [], []
        real, shoot = self.p.mods, self.w.npc_shoot

        def mods():
            m = real()
            if sys._getframe(1).f_code.co_name == 'npc_shoot':
                calls.append(m)
            return m

        def npc_shoot(n, now):
            shots.append(n.id)
            return shoot(n, now)
        with mock.patch.object(self.p, 'mods', mods), mock.patch.object(self.w, 'npc_shoot', npc_shoot):
            self.w.step(time.time())
        for n in self.w.npcs.values():
            n.next_shot = 0
        return calls, shots, real

    def runs(self):
        return [f for n, f in self.sent if n == 'AttackLaserRunCommand']

    def test_once_per_loop_and_equal_to_uncached(self):
        self.shooters()
        calls, shots, real = self.run_step()
        self.assertGreaterEqual(len(shots), 2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], real())
        self.assertIsNone(self.w.shot_memo)                           # outside the loop nobody reads the memo

    def test_effect_and_equipment_changes_are_seen_next_step(self):
        self.shooters()
        self.run_step()
        self.assertFalse(any(f['isDiminishedBySkillShield'] for f in self.runs()))
        self.sent.clear()
        self.w.hero_effects.add('skill', 60, {'mods': {'laser_taken': -0.5}}, 'sw1')       # Spectrum-like: laser damage taken -50%
        calls, shots, real = self.run_step()
        self.assertTrue(shots and all(f['isDiminishedBySkillShield'] for f in self.runs()))
        self.assertEqual(calls[0], real())
        self.p.d['equipment']['generators'] = []                      # equipment change between steps
        calls, shots, real = self.run_step()
        self.assertEqual(calls[0], real())


if __name__ == '__main__':
    unittest.main()
