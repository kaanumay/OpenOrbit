"""Portal and map change test (without a client, at session level): login -> 2-1 -> approach the portal -> jump -> 2-2 -> back.
The fake socket collects the bytes sent; every frame is decoded with protocol.py. No real profile is used (temporary copy).

Usage: python -I test_portal.py
"""
import os, sys, json, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_portal_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import map_links as H            # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402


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


def wait_for(pred, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    H.JUMP_DELAY_SEC = 0.3
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=5000, y=9000)
    game.PROFILE = pr
    world.CFG['maps']['5']['bonus_boxes'] = 2
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    try:
        w = s.world
        assert w and w.map_id == '5' and len(w.npcs) == 45, w and len(w.npcs)
        assert [g['gateId'] for g in w.gates if not g.get('gate')] == [150000183]          # the mode portals are on X-1 too (stage 8)

        # approach the portal: BeaconCommand(nearJumpGate) + MapAssetActionAvailableCommand(state 0, active)
        i = len(sock.msgs)
        w.hero = world.Mover(2300, 11400)
        assert wait_for(lambda: 'MapAssetActionAvailableCommand' in sock.names(i))
        near = [f for t, n, f in sock.msgs[i:] if n in ('BeaconCommand', 'MapAssetActionAvailableCommand')]
        assert near[0]['nearJumpGate'] is True and near[1]['mapAssetId'] == 150000183 and near[1]['activatable'] is True, near
        # the hint "This Jump Gate takes you to %MAP%.": as in the recording %MAP% = the target map id (type 6)
        rep = near[1]['toolTip']['commandList'][0]['wildCardReplacements']
        assert [(r['wildcard'], r['replacement'], r['replacementType']['typeValue']) for r in rep] == [('%MAP%', '6', 6)], rep

        # jump: JumpInitiatedCommand -> JumpToServerCommand + cleanup (the NPCs the client knows) + the new map's login bundle
        vis = set(w.visible)
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        assert wait_for(lambda: 'ShipInitializationCommand' in sock.names(i)), sock.names(i)[:10]
        seq = sock.names(i)
        assert seq[0] == 'JumpInitiatedCommand' and seq.index('JumpToServerCommand') < seq.index('ShipInitializationCommand'), seq[:12]
        ji = sock.msgs[i][2]
        assert ji == {'mapId': 6, 'gateId': 150000183}, ji
        assert seq.count('AssetRemoveCommand') == 23 and seq.count('ShipRemoveCommand') >= len(vis), (seq.count('AssetRemoveCommand'), seq.count('ShipRemoveCommand'))
        si = next(f for t, n, f in sock.msgs[i:] if n == 'ShipInitializationCommand')
        assert (si['mapId'], si['x'], si['y'], si['refreshMap']) == (6, 18500, 2000, True), si
        bc = next(f for t, n, f in sock.msgs[i:] if n == 'BeaconCommand')
        assert bc['nearJumpGate'] is True and bc['inPeaceArea'] is True and bc['inStation'] is False, bc   # around the portal is safe (recording)
        assert s.world is None and s.map_pending
        # the windows that open at login (daily bonus, hints, Season Pass) only at login; they do not reopen on a map change
        popups = set(game.POPUP_MSGS) - {'CommandCenterDontShowInfoCommand'}
        assert {'DailyLoginRewardDayCommand', 'SeasonPassStatusCommand', 'HintWindowAddComand'} <= set(sock.names(0)[:i])
        assert not popups & set(seq), popups & set(seq)

        # the new map loaded: the ready bundle with the 2-2 portals, the world with the 2-2 NPCs
        i = len(sock.msgs)
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        gates = {f['gateId'] for t, n, f in sock.msgs[i:] if n == 'JumpgateCreateCommand'}
        assert {150000182, 150000177, 150000184} <= gates, gates
        w2 = s.world
        types = {n.tip for n in w2.npcs.values()}
        assert w2.map_id == '6' and {'71', '24', '23', '84'} <= types, (w2.map_id, types)
        assert w2.near_gate == 150000182, w2.near_gate

        # go back: 2-2 (18500,2000) -> 2-1 (2000,11500)
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        assert wait_for(lambda: 'ShipInitializationCommand' in sock.names(i))
        si = next(f for t, n, f in sock.msgs[i:] if n == 'ShipInitializationCommand')
        assert (si['mapId'], si['x'], si['y']) == (5, 2000, 11500), si
        assert pr.d['position']['mapId'] == 5

        # a jump request when not near the portal goes unanswered
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        s.world.hero = world.Mover(10000, 6000)
        time.sleep(0.3)
        i = len(sock.msgs)
        s.on_packet('JumpRequest', 10, {}, None)
        time.sleep(0.5)
        assert 'JumpInitiatedCommand' not in sock.names(i)
    finally:
        if s.world:
            s.world.stop()
    print("OK: 2-1 -> 2-2 -> 2-1 jump, portal approach signals, cleanup, 2-2 NPCs (%d messages)" % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
