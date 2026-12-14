"""Death screen test (no client, session level), on 2-1:
- on death an explosion and the death screen (KillScreenPostCommand), three repair options;
- an option the player lacks the uridium for is rejected;
- repair at the station, at the portal and in place (in place: 10% of health, attack protection, removed when attacking);
- the session key in the request is not written to the log;
- if the player quits while the ship is destroyed, repair at the station on login.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_death.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_death_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

SECRET = 'SECRET_SESSION_0123456789abcdef'


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def last(self, name, i=0):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)


def wait_for(pred, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def repair_request(kind):
    """As the client sends it: selection + session info (LoginRequest); converted to bytes and decoded back."""
    f = {'selection': {'_': 'KillScreenOptionTypeModule', 'repairTypeValue': kind},
         'requestModule': {'_': 'LoginRequest', 'userID': game.PROFILE.user_id, 'factionID': 2, 'sessionID': SECRET,
                           'version': 'x', 'instanceId': 1, 'isMiniClient': False}}
    mid, name, back, left, err = P.decode_message(P.encode_message('KillScreenRepairRequest', f))
    assert name == 'KillScreenRepairRequest' and not err and not left, err
    return back


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=12000, y=4000)
    pr.d['pilot']['uridium'] = 0
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))

    def shown(i, w):
        """Whether the NPCs shown and not removed since i equal what the client knows (w.visible) (under the world lock)."""
        with w.lock:
            made = {f['userId'] for t, n, f in sock.msgs[i:] if n == 'ShipCreateCommand' and f.get('npc')}
            gone = {f['userId'] for t, n, f in sock.msgs[i:] if n == 'ShipRemoveCommand'}
            return made - gone == w.visible
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w = s.world
    st = game.TEMPLATE.station(5)
    gate = w.gates[0]
    g = pr.d['ship']
    death = world.DEATH

    def die(x, y):
        with w.lock:
            w.hero = world.Mover(x, y)
            killer = next(iter(w.npcs.values()))
            i = len(sock.msgs)
            msgs = []
            w.hero_death(msgs, killer)
            w.send(msgs)
        return i, killer

    def repair(kind):
        i = len(sock.msgs)
        s.on_packet('KillScreenRepairRequest', 255, repair_request(kind), None)
        return i

    def ready():
        i = len(sock.msgs)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert shown(i, s.world)                 # NPCs within sight were announced again
        return i

    try:
        # death: explosion + death screen; without uridium the paid options are disabled
        i, killer = die(12000, 4000)
        # first death of the session: no clearing Update (the client has no KillScreenComponent yet: NullReferenceException, 2026-11-05)
        assert sock.names(i)[-2:] == ['ShipDestroyedCommand', 'KillScreenPostCommand'], sock.names(i)
        assert 'KillScreenUpdateCommand' not in sock.names(i)
        ks = sock.last('KillScreenPostCommand', i)
        assert ks['killerName'] == killer.d['name'] and ks['cause']['cause'] == 1 and ks['playerShipAlias'] == pr.ship_look(), ks
        opts = {o['repairType']['repairTypeValue']: o for o in ks['options']}
        assert list(opts) == [1, 2, 3], list(opts)
        assert opts[1]['price']['amount'] == 0 and opts[1]['affordableForPlayer'] is True
        assert opts[1]['buttonKey']['baseKey'] == 'btn_killscreen_repair_for_free' and opts[1]['toolTipKey']['baseKey'] == 'ttip_killscreen_basic_repair'
        assert (opts[2]['price']['type'], opts[2]['price']['amount'], opts[2]['affordableForPlayer']) == (1, death['portal_uridium'], False)
        assert opts[3]['descriptionKey']['baseKey'] == 'desc_killscreen_repair_location' and opts[3]['affordableForPlayer'] is False
        wc = opts[3]['buttonKey']['wildCardReplacements'][0]
        assert (wc['wildcard'], wc['replacement']) == ('%COUNT%', str(death['in_place_uridium'])), wc
        assert w.hero_dead and not any(n.engaged for n in w.npcs.values())

        # option without enough uridium: stays dead, the options are sent again
        i = repair(3)
        assert w.hero_dead and sock.names(i) == ['KillScreenUpdateCommand'], sock.names(i)

        # repair at the station: spawns at the station with full health
        i = repair(1)
        si = sock.last('ShipInitializationCommand', i)
        assert (si['mapId'], si['x'], si['y']) == (5, st['posX'], st['posY']) and si['hitPoints'] == si['hitMax'], si
        assert not w.hero_dead and w.reload_pending
        ready()
        assert w.in_station()

        # repair at the portal: at the portal nearest to the death spot with full health; uridium is deducted; the portal button arrives
        pr.d['pilot']['uridium'] = 1600
        i, _ = die(4000, 10000)
        # later deaths: the client's leftover options are cleared first (a revive without its repair button left them: 6 options)
        assert sock.names(i)[-3:] == ['ShipDestroyedCommand', 'KillScreenUpdateCommand', 'KillScreenPostCommand'], sock.names(i)
        assert sock.last('KillScreenUpdateCommand', i)['options'] == []
        opts ={o['repairType']['repairTypeValue']: o for o in sock.last('KillScreenPostCommand', i)['options']}
        assert opts[2]['affordableForPlayer'] and opts[3]['affordableForPlayer']
        i = repair(2)
        assert pr.d['pilot']['uridium'] == 1600 - death['portal_uridium']
        assert any(n == 'LegacyModule' and f['message'].startswith('0|A|C|') and f['message'].endswith('|%d' % pr.d['pilot']['uridium'])
                   for t, n, f in sock.msgs[i:]), sock.names(i)
        si = sock.last('ShipInitializationCommand', i)
        assert (si['x'], si['y'], si['hitPoints']) == (gate['x'], gate['y'], si['hitMax']), si
        i = ready()
        assert wait_for(lambda: any(n == 'BeaconCommand' and f['nearJumpGate'] and f['inPeaceArea'] for t, n, f in sock.msgs[i:]), 3)
        assert 'MapAssetActionAvailableCommand' in sock.names(i)

        # in place: at the death spot, 10% of health, shield 0, attack protection
        x, y = 9000, 7000
        assert not w.in_peace(x, y)
        i, _ = die(x, y)
        i = repair(3)
        assert pr.d['pilot']['uridium'] == 1600 - death['portal_uridium'] - death['in_place_uridium']
        si = sock.last('ShipInitializationCommand', i)
        assert (si['x'], si['y']) == (x, y) and si['hitPoints'] == int(g['hitMax'] * death['in_place_hp_ratio']) and si['shield'] == 0, si
        i = ready()
        vm = sock.last('VisualModifierCommand', i)
        assert vm and vm['modifier'] == world.INVINCIBILITY and vm['activated'] is True, vm
        # while protection lasts the NPC next to the player does not fire
        n = next(iter(w.npcs.values()))
        with w.lock:
            n.mover, n.engaged, n.next_shot, n.next_think = world.Mover(x + 100, y), True, 0.0, time.time() + 999
            i = len(sock.msgs)
            w.think(n, time.time())
        assert not any(nm == 'AttackLaserRunCommand' and f['attackerId'] == n.id for t, nm, f in sock.msgs[i:])
        # when the player attacks the protection ends, the NPC fires
        i = len(sock.msgs)
        s.on_packet('AttackLaserRequest', 0, {'targetId': n.id}, None)
        vm = sock.last('VisualModifierCommand', i)
        assert vm and vm['activated'] is False and w.invuln_until == 0, vm
        with w.lock:
            n.engaged, n.next_shot = True, 0.0
            w.think(n, time.time())
        assert any(nm == 'AttackLaserRunCommand' and f['attackerId'] == n.id for t, nm, f in sock.msgs[i:])
        s.on_packet('AttackAbortLaserRequest', 0, {}, None)

        # the session key in the request is not written to the log
        log = open(os.path.join(TMP, 'gs.log'), encoding='utf8').read()
        assert 'KillScreenRepairRequest' in log and SECRET not in log and '<gizlendi>' in log

        # quitting while the ship is destroyed: a dead profile on a map without a station (2-4), at login with full health at the 2-1 station
        w.stop()
        s.world = None
        pr.d['position'].update(mapId=8, x=10000, y=6000)
        pr.set_hull(hp=0)
        sock2 = FakeSock()
        s2 = game.Session(sock2, ('test', 1))
        s2.on_packet('LoginRequest', 7, {}, None)
        si = sock2.last('ShipInitializationCommand')
        assert (si['mapId'], si['x'], si['y']) == (5, st['posX'], st['posY']) and si['hitPoints'] == si['hitMax'] > 0, si
    finally:
        for sess in (s, locals().get('s2')):
            if sess and sess.world:
                sess.world.stop()
    print('OK: death screen (3 options), insufficient uridium, repair at station/portal/in place, attack protection, '
          'secret key, login after quitting dead (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
