"""Drone damage on death test (without a client, at session level), on 2-1:
- setting off (default): a death does not touch the drones, a stored damage is not shown and cannot be repaired;
- setting on: 3% per death on every drone, in the hangar's drone list; at 99% the next death destroys the drone and its items return
  to the inventory;
- repair by hand for the drone_repair_price setting, also away from a station: damage 0, one level lower, level 1 stays; from the shortcut
  bar's "Drone repairs" item (a second click confirms) and with HangarShipRepairDroneRequest;
- Drone Repair CPU on the ship or on a drone: DR-02 repairs at 99%, DR-01 at 70%;
- spared: a drone being upgraded in Assembly is not destroyed, the drones of an Astral run take no damage.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_drone_damage.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_drone_damage_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL.configure(['x', '--event=none'])
import settings as SET        # noqa: E402
import combat_items as CIT    # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

LF2, DR1, DR2 = 'equipment_weapon_laser_lf-2', 'equipment_extra_cpu_dr-01', 'equipment_extra_cpu_dr-02'


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))

    def last(self, i, name):
        return next((f for n, f in reversed(self.msgs[i:]) if n == name), None)


def main():
    SET.configure(path=False)
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=12000, y=4000)            # in space, not at the station
    game.PROFILE = pr
    flax, iris = pr.add_drone('drone_flax'), pr.add_drone('drone_iris')
    laser = pr.new_item(LF2)
    pr.drone_config()[str(flax)] = [laser]
    pr.sync_equipment()
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w = s.world
    errors = []
    w.step_error = errors.append                                 # an error in a death hook is caught by the world

    def die():
        i = len(sock.msgs)
        with w.lock:
            msgs = []
            w.hero_death(msgs)
            w.send(msgs)
            w.hero_dead = False
        world.sync()
        assert not errors, errors
        assert sock.last(i, 'KillScreenPostCommand')               # the drones never block the death screen
        return i

    def state():
        return {x['uid']: (x.get('damage', 0), x['level'], x['points']) for x in pr.d['drones']}

    def shown():
        i = len(sock.msgs)
        s.on_packet('HangarListRequest', 0, {}, None)
        return [v['damage'] for v in sock.last(i, 'HangarShipsCommand')['drones']]

    def repair(did):
        i = len(sock.msgs)
        s.on_packet('HangarShipRepairDroneRequest', 20401, {'droneId': did, 'shipId': int(pr.d['active_ship'])}, None)
        return sock.last(i, 'HangarShipRepairDroneCommand')

    def put(damage, level=3, points=250):
        for x in pr.d['drones']:
            x.update(damage=damage, level=level, points=points)
        pr.sync_equipment()

    try:
        # off by default
        assert SET.get('drone_damage') is False
        put(99)
        die()
        assert state() == {flax: (99, 3, 250), iris: (99, 3, 250)} and shown() == [0.0, 0.0]
        assert repair(flax)['resultId'] == 0 and pr.drone(flax)['level'] == 3

        SET._state.update(route=None, mtime=1, read_at=time.monotonic() + 10 ** 6, d={'drone_damage': True})
        assert SET.get('drone_damage') is True
        # 3% per death for every drone
        put(0)
        die()
        die()
        assert state() == {flax: (6, 3, 250), iris: (6, 3, 250)} and shown() == [6.0, 6.0]

        # by hand, in space: 5,000 uridium, one level down, to that level's points
        pl = pr.d['pilot']
        pl['uridium'] = 4999
        r = repair(flax)
        assert (r['resultId'], r['level'], pl['uridium']) == (0, 3, 4999) and state()[flax] == (6, 3, 250)
        pl['uridium'] = 12000
        r = repair(flax)
        assert pl['uridium'] == 7000
        assert (r['resultId'], r['droneId'], r['level'], r['damage']) == (1, flax, 2, 0.0), r
        assert abs(r['weaponEffect'] - 2) < 0.01 and abs(r['shildEffect'] - 4) < 0.01, r        # level 2: laser +2%, shield +4%
        assert state()[flax] == (0, 2, 100) and pr.d['drone_equipment'][0][0] == 2
        assert repair(flax)['resultId'] == 0 and repair(12345)['resultId'] == 0                  # undamaged, unknown
        put(6, level=1, points=40)
        assert repair(flax)['level'] == 1 and state()[flax] == (0, 1, 40)                        # level 1 stays, with its points

        # the shortcut bar's item: the highest damage as counter, the total price in the tooltip
        def click(act=1):
            i = len(sock.msgs)
            s.on_packet('MenuActionRequest', 0, {'menuItemId': CIT.DRONE_REPAIR, 'actionType': act, 'sourceType': 0}, None)
            assert not sock.last(i, 'HangarShipRepairDroneCommand')        # its handler in the client needs the open hangar
            return sock.msgs[i:]
        item = lambda: pr.menu_status(CIT.DRONE_REPAIR)
        put(0)
        assert item()['visible'] and not item()['available']
        put(6)
        pl['uridium'] = 12000
        i = die()
        st = sock.last(i, 'MenuItemStatusCommand')
        assert st['menuItemId'] == CIT.DRONE_REPAIR and st['visible'] and st['available'] and st['counterValue'] == 9, st
        assert "'10,000'" in str(st['toolTipItemBar']) and 'ttip_price_uridium' in str(st['toolTipItemBar'])
        click(0)                                                                                 # selecting it in the item bar does nothing
        assert 'Repair 2 drones for 10,000 uridium' in str(click()) and pl['uridium'] == 12000
        s.shop.repair_asked = s.shop.repair_asked[:2] + (time.time() - 1,)                       # too late: asked again
        assert 'Repair 2 drones' in str(click()) and state()[flax] == (9, 3, 250)
        click()
        assert state() == {flax: (0, 2, 100), iris: (0, 2, 100)} and pl['uridium'] == 2000 and not item()['available']
        put(9)
        pr.drone(iris)['damage'] = 12
        assert 'not_enough_uridium' in str(click())
        pl['uridium'] = 9999                                                                     # enough for one: the most damaged
        click()
        click()
        assert state() == {flax: (9, 3, 250), iris: (0, 2, 100)} and pl['uridium'] == 4999
        SET._state['d']['drone_repair_price'] = 100
        click()
        click()
        assert state()[flax] == (0, 2, 100) and pl['uridium'] == 4899
        pl['uridium'] = 0                                                                        # the CPUs repair for free

        # CPUs: DR-02 on the ship at 99%, DR-01 on a drone at 70%
        cpu = pr.new_item(DR2)
        pr.config()['extra'] = [cpu]
        put(93)
        die()
        assert state()[flax] == (96, 3, 250)
        die()
        assert state() == {flax: (0, 2, 100), iris: (0, 2, 100)}
        pr.config()['extra'] = []
        pr.drone_config()[str(iris)] = [pr.new_item(DR1)]
        put(66)
        die()
        assert state()[flax] == (69, 3, 250)
        die()
        assert state() == {flax: (0, 2, 100), iris: (0, 2, 100)}
        pr.drone_config()[str(iris)] = []

        # spared: Assembly upgrade, Astral run
        put(99)
        pr.d.setdefault('assembly', {}).setdefault('upgrade', {})['x-drone|%d' % iris] = {'end_time': time.time() + 3600}
        pr.d.setdefault('pve', {})['astral'] = {'run': {'inside': True}}
        die()
        assert state() == {flax: (99, 3, 250), iris: (99, 3, 250)}
        del pr.d['pve']['astral']

        # 99%: destroyed, its laser is in the inventory; the one being upgraded stays
        i = die()
        assert state() == {iris: (99, 3, 250)}
        assert any('A drone was destroyed' in str(m) for m in sock.msgs[i:])                     # the notice on the screen
        assert str(laser) in pr.d['items'] and laser not in pr.equipped_ids() and w.drone_lasers() == []
        assert ('InventoryItemRemovedCommand', {'itemId': flax}) in sock.msgs[i:]
        pr.d['assembly']['upgrade'].clear()
        die()                                                                                    # the last drone
        assert pr.d['drones'] == [] and shown() == []
        die()
    finally:
        SET.configure(path=False)
        if s.world:
            s.world.stop()
    print('OK: drone damage on death: setting, 3% per death, repair by hand and by CPU, destruction, spared drones')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
