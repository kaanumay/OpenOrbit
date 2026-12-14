"""Refining and ore upgrades test (no client, at session level), on 2-1:
- upgrade state at login (LabUpdateItemCommand), LabUpdateRequest;
- refining: Prometid, Duranium, Promerium recipes; not possible with missing raw material;
- upgrade: laser (Prometid +15% damage, spent per round), rocket, engine (Duranium speed +10%), shield (shield +10%);
  the same ore adds, a different ore deletes the previous one; an unsuitable ore and an insufficient amount are rejected;
  when it ends it returns to its old state.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_refining.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_refining_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

PRV = 'equipment_generator_shield_sg3n-b00'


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

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)


def ore(t, n):
    return {'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': t}, 'count': n}


def ups(cmd):
    return {u['itemToUpdate']['itemValue']: (u['oreCountToUpdateWith']['oreType']['typeValue'], u['oreCountToUpdateWith']['count'])
            for u in cmd['itemsUpdatedInfo']}


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['ores'] = []
    pr.add_ores({0: 200, 1: 200, 2: 200, 3: 2})
    pr.d['settings'].setdefault('gameplaySettingsModule', {})['autoRefinement'] = False    # the cargo is full: the world must not refine by itself
    pr.d['upgrades'] = {'3': [5, 3]}          # loaded at login: shield, Duranium 3 minutes
    gid = pr.new_item(PRV)
    pr.config()['generators'].append(gid)
    pr.sync_equipment()
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    w = s.world
    end = time.time() + 5
    while w.near_assets is None and time.time() < end:          # the world's first step (station messages) must not mix into the replies
        time.sleep(0.05)
    world.sync()
    try:
        assert ups(sock.first(0, 'LabUpdateItemCommand')) == {3: (5, 3)}           # in the login bundle from the profile
        i = len(sock.msgs)
        req('LabUpdateRequest')
        assert ups(sock.first(i, 'LabUpdateItemCommand')) == {3: (5, 3)}

        # refine: 2 Prometid (40 Prometium + 20 Endurium), 2 Duranium (20 Endurium + 40 Terbium)
        i = len(sock.msgs)
        req('LabRefinementRequest', toProduce=ore(4, 2))
        req('LabRefinementRequest', toProduce=ore(5, 2))
        assert (pr.ore_count(0), pr.ore_count(1), pr.ore_count(2), pr.ore_count(4), pr.ore_count(5)) == (160, 160, 160, 2, 2)
        assert 'InventoryItemPack' not in sock.names(i) and sock.last(i, 'AttributeOreCountUpdateCommand')     # hangar closed (PR #57)
        # Promerium: 10 Prometid + 10 Duranium + 1 Xenomit -> missing, not possible
        req('LabRefinementRequest', toProduce=ore(6, 1))
        assert pr.ore_count(6) == 0 and pr.ore_count(4) == 2
        req('LabRefinementRequest', toProduce=ore(4, 8))
        req('LabRefinementRequest', toProduce=ore(5, 8))
        req('LabRefinementRequest', toProduce=ore(6, 1))
        assert (pr.ore_count(4), pr.ore_count(5), pr.ore_count(6), pr.ore_count(3)) == (0, 0, 1, 1)
        req('LabRefinementRequest', toProduce=ore(0, 5))                                 # raw material is not refined
        assert pr.ore_count(0) == 160 - 8 * 20

        # laser upgrade: Prometid +15%, 10 rounds per ore (official Resources FAQ), 1 spent per round
        pr.add_ores({4: 30, 5: 20})
        base = [w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(300)]
        i = len(sock.msgs)
        req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 0}, updateWith=ore(4, 3))
        assert ups(sock.last(i, 'LabUpdateItemCommand'))[0] == (4, 30) and pr.ore_count(4) == 27
        assert '0|A|STM|lab_upgrade_laser' in [f['message'] for t, n, f in sock.msgs[i:] if n == 'LegacyModule']
        up = [w.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(300)]
        assert max(up) > max(base) and max(up) <= int(max(base) * 1.15) + 1, (max(base), max(up))
        req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 0}, updateWith=ore(4, 2))      # the same ore: added
        assert pr.d['upgrades']['0'] == [4, 50]
        pr.d['upgrades']['0'] = [4, 5]
        n = next(iter(w.npcs.values()))
        with w.lock:
            w.target, w.attacking, w.next_laser = n.id, True, 0
            w.hero = world.Mover(*n.mover.pos(time.time()))
            for _ in range(5):
                w.hero_laser(time.time())
            w.laser_stop(notify=False)
        assert '0' not in pr.d['upgrades'] and pr.lab_bonus(0) == 0                  # ended in 5 rounds
        # automatic lab CPU (NC-AWL): Settings > Gameplay "Automatic weapons upgrade by activating lab CPU" (autoBoost)
        # when off it does not reload when the upgrade ends, when on it loads with the Prometid in the cargo (H86)
        pr.d['equipment']['extra'] = list(pr.d['equipment'].get('extra', [])) + ['equipment_extra_cpu_nc-awl-x']
        gs = pr.d['settings'].setdefault('gameplaySettingsModule', {})
        for auto in (False, True):
            gs['autoBoost'] = auto
            pr.d['upgrades']['0'] = [4, 1]
            with w.lock:
                n.hp = n.shield = 10 ** 8
                w.target, w.attacking, w.next_laser = n.id, True, 0
                w.hero = world.Mover(*n.mover.pos(time.time()))
                w.hero_laser(time.time())
                w.laser_stop(notify=False)
            assert ('0' in pr.d['upgrades']) == auto, (auto, pr.d['upgrades'])
        assert pr.d['upgrades'].pop('0')[0] == 4
        pr.d['equipment']['extra'].remove('equipment_extra_cpu_nc-awl-x')
        # unsuitable: Duranium for the laser, too large an amount, Prometid for the engine upgrade
        # (the alien hit above answers from the world thread: the requests go with the world lock, so the battle's shield messages must not mix in)
        world.sync()
        with w.lock:
            i = len(sock.msgs)
            req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 0}, updateWith=ore(5, 1))
            req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 2}, updateWith=ore(4, 1))
            req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 2}, updateWith=ore(5, 999))
        lab = {n for n in sock.names(i) if n.startswith(('Lab', 'Attribute', 'Inventory'))}
        assert lab == {'LabUpdateItemCommand'} and pr.ore_count(5) == 20, sock.names(i)

        # engine upgrade: Duranium speed +10% (shown speed), it ends when the minutes run out
        g = pr.d['ship']
        speed0, disp0 = g['speed'], s.shop.stats()['display']
        i = len(sock.msgs)
        req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 2}, updateWith=ore(5, 1))
        assert pr.d['upgrades']['2'] == [5, 10]                    # 1 ore = 10 minutes (laser/rocket 10 rounds)
        sp = sock.last(i, 'AttributeShipSpeedUpdateCommand')
        assert sp and sp['displaySpeed'] == int(disp0 * 1.1) and g['speed'] == sp['displaySpeed'] - 56, (sp, disp0)
        # minutes run in real time, also while the player is offline (player report 2026-11-04): on a parked ship 25 minutes since the lab clock
        with w.lock:
            pr.d['upgrades']['2'][1] = 30
            pr.d['lab_clock']['2'] = time.time() - 25 * 60 - 1
            w.lab_time(time.time())
        assert pr.d['upgrades']['2'] == [5, 5], pr.d['upgrades']
        with w.lock:
            pr.d['upgrades']['2'][1] = 1
            pr.d['lab_clock']['2'] = time.time() - 61
            i = len(sock.msgs)
            w.lab_time(time.time())
        assert '2' not in pr.d['upgrades'] and g['speed'] == speed0
        assert sock.last(i, 'AttributeShipSpeedUpdateCommand')['displaySpeed'] == disp0

        # shield upgrade: the Duranium from login (shield +10%); a different ore (Promerium) deletes the previous, +20%
        assert g['shieldMax'] == int(9000 * 1.1), g['shieldMax']
        i = len(sock.msgs)
        req('LabUpdateItemRequest', itemToUpdate={'_': 'LabItemModule', 'itemValue': 3}, updateWith=ore(6, 1))
        assert pr.d['upgrades']['3'] == [6, 10] and g['shieldMax'] == int(9000 * 1.2) and pr.ore_count(6) == 0
        assert sock.last(i, 'AttributeShieldUpdateCommand')['shieldMax'] == int(9000 * 1.2)
        # minutes are also spent outside combat
        with w.lock:
            pr.d['upgrades']['3'][1] = 1
            pr.d['lab_clock']['3'] = time.time() - 61
            w.lab_time(time.time())
        assert '3' not in pr.d['upgrades'] and g['shieldMax'] == 9000
    finally:
        if s.world:
            s.world.stop()
    print('OK: upgrade state at login and on request, refining (Prometid, Duranium, Promerium; missing raw material), laser/engine/shield '
          'upgrades, adding and replacing, spending and ending (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
