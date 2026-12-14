"""Capture the Beacon (capture_beacon.py; darkorbitwiki events/capture-the-beacon):
- an X-2 gets its two beacon places (CTBSetHomeZonesCommand) and the window's data (positions, scores);
- on an enemy X-2 the pilot (level 13+) takes the beacon of their colour by clicking it (AddBeaconCommand, CollectBoxRequest): on the ship, cloak off, slowed;
  their own map's beacons cannot be taken; below level 13 nothing;
- the beacon goes along through a map change; delivered at the matching place on the own X-2: a point, the beacon home;
- the carrier's death sends the beacon home;
- an enemy bot raids the player's X-2: it takes the beacon and escapes through a portal (its company scores) unless destroyed;
- the hour's winner gets the next hour's prize.
No real save is used (temporary folder). Usage: python -I test_capture_beacon.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import event_calendar as CAL              # noqa: E402
import capture_beacon as C                # noqa: E402
import world as WD                        # noqa: E402
from bot import manager as MGR            # noqa: E402
from bot import personality as PS         # noqa: E402
from bot import ship as BG                # noqa: E402


def enc(msgs):
    for n, f in msgs:
        if n != 'LegacyModule':
            P.decode_message(P.encode_message(n, f))


def names(msgs):
    return [m[0] for m in msgs]


def main():
    CAL.configure(['x', '--event=none,capture_the_beacon'])
    assert C.active()
    pr = T.new_profile('ctb', level=20, map_id=6)
    pr.d['pilot'].update(factionId=1)                       # MMO
    ctb = C.CaptureBeacon(pr, T.shop(pr), log=lambda *a: None)
    enc(ctb.login_msgs())
    # an enemy X-2 (EIC 2-2): its places
    w, sent = T.world(pr, 6)
    msgs = ctb.attach(w)
    enc(msgs)
    zones = {f['beaconId'] for n, f in msgs if n == 'CTBSetHomeZonesCommand'}
    assert zones == {121, 123}, zones
    b = C.beacon(2, 1)                                      # the MMO-coloured beacon on EIC's X-2
    assert {f['beaconId'] for n, f in msgs if n == 'AddBeaconCommand'} == {121, 123}        # the beacons at rest (G1: clicked to take)
    pr.d['pilot']['level'] = 10
    w.hero = WD.Mover(*C.zone(b))
    w.collect({'itemHash': C.HASH % b})
    assert ctb.carrying is None                                                            # below level 13
    pr.d['pilot']['level'] = 20
    assert not any(n == 'CTBBeaconCapturedCommand' for n, f in ctb.tick(time.time()))     # flying into the place does not take it
    w.hero = WD.Mover(*C.zone(C.beacon(2, 3)))
    w.collect({'itemHash': C.HASH % C.beacon(2, 3)})
    assert ctb.carrying is None                                                            # VRU's colour: not ours
    w.hero = WD.Mover(*C.zone(b))
    del sent[:]
    w.collect({'itemHash': C.HASH % b})
    out = list(sent)
    assert ctb.carrying == b and ('CTBBeaconCapturedCommand' in names(out))
    assert w.hero_effects.slow() > 0
    print('take: the places, level 13, only our colour, on the ship, slowed')
    # to our own X-2 (1-2): the beacon goes along, delivered at the matching place
    w2, sent2 = T.world(pr, 2)
    msgs = ctb.attach(w2)
    assert any(n == 'CTBBeaconPositionCommand' and f['beaconId'] == b and f['mapId'] == 2 for n, f in msgs)
    assert w2.hero_effects.slow() > 0
    w2.hero = WD.Mover(*C.zone(C.beacon(1, 2)))
    out = ctb.tick(time.time())
    enc(out)
    assert ctb.carrying is None and C.state(pr)['scores']['1'] >= 1
    assert any(n == 'CTBBeaconPositionCommand' and f['beaconId'] == b and f['mapId'] == 0 for n, f in out)
    print('deliver: along through the jump, a point, the beacon home')
    # the carrier's death
    ctb.attach(w)
    w.hero = WD.Mover(*C.zone(b))
    w.collect({'itemHash': C.HASH % b})
    assert ctb.carrying == b
    w.hero_death([], killer=None)
    assert ctb.carrying is None and not ctb.where.get(b)
    print('death: the beacon goes home')
    # an enemy bot raid on our X-2
    package = dict(name='ctb', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(4, 12, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    for x in y.bots:
        x.k['level'] = 15
    w3, sent3 = T.world(pr, 2)
    ctb.attach(w3)
    w3.hero = WD.Mover(19000, 12000)
    ctb.next_raid = 0
    ctb.raid_tick(w3, time.time())
    r = ctb.raider
    assert r is not None and r['bot'].company != 1 and r['bot'].target.name == 'pvp_match'
    zx, zy = C.zone(r['beacon'])
    n = BG.BotShip(r['bot'], zx, zy, time.time())
    w3.npcs[n.id] = n
    r['bot'].body = n
    assert ctb.bot_think(w3, n, time.time()) is True and r['carrying']
    gates = WD.H.gates(2, n.bot.company)
    g = gates[0]
    n.mover = type(n.mover)(g['x'] + 50, g['y'])
    before = C.state(pr)['scores'][str(n.bot.company)]
    ctb.bot_think(w3, n, time.time())
    assert C.state(pr)['scores'][str(n.bot.company)] == before + 1 and ctb.raider is None
    # a raider destroyed: the beacon home
    ctb.next_raid = 0
    ctb.raid_tick(w3, time.time())
    r = ctb.raider
    n = BG.BotShip(r['bot'], *C.zone(r['beacon']), time.time())
    w3.npcs[n.id] = n
    r['bot'].body = n
    ctb.bot_think(w3, n, time.time())
    assert r['carrying']
    BG.was_killed(w3, n)
    assert ctb.raider is None and not ctb.where.get(r['beacon'])
    print('raid: an enemy bot takes it and escapes (a point for it); destroyed: the beacon home')
    # the hour's winner
    st = C.state(pr)
    st['scores'] = {'1': 5, '2': 1, '3': 0}
    st['slot'] = '2000-01-01 00'
    C.state(pr)
    assert pr.mods().get('honor', 0) >= 0.05
    print('OK: Capture the Beacon (places, take, deliver, death, raid, prize)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
