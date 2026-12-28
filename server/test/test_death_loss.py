"""Losses on death (death_loss.py, the panel's death settings) without a client, at session level on 2-1:
- all off (default): a death costs nothing;
- ship: lost with the repair at the station, saved by the repair on the spot; the next ship is a favourite or the strongest, else a new Phoenix;
  the items return to the inventory, the designs wait for the next ship of that type;
- equipment: everything fitted on the ship, its drones and P.E.T. (both configs) is gone, also after a paid repair; spare items, drones, P.E.T. and
  an item being upgraded stay; a pilot without any laser gets an LF-1;
- level: level 1, no EP, honor or rank points; on a map that level 1 cannot leave only the station repair, which leads to X-1;
- paid repairs off: only the station, also with coupons;
- quitting while destroyed does not save the ship; an Astral run and a mode that revives the pilot itself cost nothing;
- bots: the same rules on the bot's record.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_death_loss.py
"""
import os, sys, time, tempfile
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_death_loss_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL.configure(['x', '--event=none'])
import settings as SET        # noqa: E402
import death_loss as DL       # noqa: E402
import ranks as RT            # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

LF2, LF3, SHIELD = 'equipment_weapon_laser_lf-2', 'equipment_weapon_laser_lf-3', 'equipment_generator_shield_sg3n-b01'
HAVOC, DESIGN = 'drone_designs_havoc', 'ship_goliath_design_goliath-enforcer'
BASE, GATE, SPOT = world.REPAIR_BASE, world.REPAIR_GATE, world.REPAIR_LOCATION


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


def rules(**on):
    SET._state.update(route=None, mtime=1, read_at=time.monotonic() + 10 ** 6, d=on)


def login(pr):
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    return s, sock


def player():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=12000, y=4000)                # 2-1, in space
    pr.d['pilot'].update(uridium=10 ** 6, ep=10 ** 7, level=12, honourPoints=5000, factionId=2)
    s, sock = login(pr)
    errors = []

    def die(kind=None):
        """Destroyed, then the repair -> (death screen options, message index)."""
        w, i = s.world, len(sock.msgs)
        w.step_error = errors.append
        with w.lock:
            msgs = []
            pr.set_hull(hp=0)
            w.hero_death(msgs)
            w.send(msgs)
        world.sync()
        options = {o['repairType']['repairTypeValue'] for o in sock.last(i, 'KillScreenPostCommand')['options']}
        if kind is not None:
            w.kill_screen_repair({'selection': {'repairTypeValue': kind}})
            world.sync()
            assert not w.hero_dead and pr.d['ship']['hitPoints'] > 0 and DL.KEY not in pr.d
        assert not errors, errors
        return options, i

    def fit():
        """The active ship with a laser and a shield in each config, one laser on a drone, the P.E.T.'s laser and a drone design -> item ids."""
        ids = [pr.new_item(LF2), pr.new_item(SHIELD), pr.new_item(LF2), pr.new_item(LF2), pr.new_item(HAVOC)]
        sid = pr.d['active_ship']
        ship = pr.ship()
        ship['configs'] = {'1': {'laser': [ids[0]], 'generators': [ids[1]]}, '2': {'laser': [ids[0]]}}
        ship['drone_config'] = {'1': {str(flax): [ids[2]]}, '2': {}}
        ship['pet_config'] = {'1': {'lasers': [ids[3]]}, '2': {}}
        ship['drone_design'] = {'1': {str(flax): {'design': ids[4]}}, '2': {}}
        pr.sync_equipment()
        assert set(ids) <= set(pr.ship_items(sid))
        return ids

    has = lambda ids: [str(i) in pr.d['items'] for i in ids]
    flax = pr.add_drone('drone_flax')
    try:
        # off by default: nothing is marked, nothing changes
        assert not DL.rules() and SET.get('paid_repair') is True
        first = pr.d['active_ship']
        fitted = fit()
        options, _ = die(BASE)
        assert options == {BASE, GATE, SPOT} and pr.d['active_ship'] == first and all(has(fitted)) and pr.d['pilot']['level'] == 12

        # ship: a repair on the spot saves it, the station repair does not
        rules(death_ship_loss=True)
        goliath, leonov = str(pr.add_ship('ship_goliath')), str(pr.add_ship('ship_leonov'))
        i = die(SPOT)[1]
        assert first in pr.d['ships'] and pr.d['active_ship'] == first
        assert any('unless you repair it' in str(m) for m in sock.msgs[i:])
        i = die(BASE)[1]
        assert first not in pr.d['ships'] and pr.d['active_ship'] == goliath                    # the strongest of the two
        assert all(has(fitted)) and not set(fitted) & pr.equipped_ids() and len(pr.d['drones']) == 1      # the items are in the inventory
        assert pr.d['ship']['typeId'] == 'ship_goliath' and pr.d['ship']['hitPoints'] == pr.d['ship']['hitMax']
        assert sock.last(i, 'ShipInitializationCommand')['typeId'] == 'ship_goliath'
        assert {x['shipId'] for x in sock.last(i, 'HangarShipsCommand')['ships']} == {int(goliath), int(leonov)}
        # a favourite comes before a stronger ship; the lost ship's design waits for the next Goliath
        phoenix = str(pr.add_ship('ship_phoenix'))
        pr.ship(phoenix)['favorite'] = True
        pr.ship()['designs'] = [DESIGN]
        die(BASE)
        assert pr.d['active_ship'] == phoenix and set(pr.d['ships']) == {phoenix, leonov} and pr.resource(DESIGN) == 1
        die(BASE)
        assert set(pr.d['ships']) == {leonov}
        # no other ship: a new Phoenix, again and again
        die(BASE)
        assert [x['lootId'] for x in pr.d['ships'].values()] == ['ship_phoenix'] and pr.d['active_ship'] in pr.d['ships']
        old = pr.d['active_ship']
        die(BASE)
        assert [x['lootId'] for x in pr.d['ships'].values()] == ['ship_phoenix'] and pr.d['active_ship'] != old

        # equipment: also after a paid repair; the ship stays with this setting alone
        rules(death_item_loss=True)
        fitted, spare, busy = fit(), pr.new_item(LF3), pr.new_item(SHIELD)
        pr.config()['generators'].append(busy)
        pr.d.setdefault('assembly', {}).setdefault('upgrade', {})['x|%d' % busy] = {'end_time': time.time() + 3600}
        pr.d.setdefault('upgrade_level', {})[str(fitted[0])] = 5
        ship = pr.d['active_ship']
        i = die(SPOT)[1]
        assert not any(has(fitted)) and has([spare, busy]) == [True, True] and pr.d['active_ship'] == ship
        assert pr.ship_items() == [busy] and str(fitted[0]) not in pr.d['upgrade_level']
        assert {f['itemId'] for n, f in sock.msgs[i:] if n == 'InventoryItemRemovedCommand'} >= set(fitted)
        assert len(pr.d['drones']) == 1 and pr.d['equipment']['laser'] == []
        pr.d['assembly']['upgrade'].clear()
        # everything at once, nothing left: a Phoenix with an LF-1
        for i_ in [i_ for i_, loot in pr.d['items'].items() if '_laser_' in loot]:
            del pr.d['items'][i_]
        rules(death_ship_loss=True, death_item_loss=True)
        die(BASE)
        assert pr.ship()['lootId'] == 'ship_phoenix' and pr.d['equipment']['laser'] == [DL.LF1]
        assert pr.loadout(cid=2)['laser'] == [DL.LF1]

        # level and rank
        rules(death_level_loss=True)
        pl = pr.d['pilot']
        RT.event(pr, 'kill', npc=1)
        RT.counters(pr)['quest'] = 500
        points = RT.breakdown(pr)['rankPoints']
        assert points > 50000
        options, _ = die(SPOT)                                       # 2-1 needs no level
        assert options == {BASE, GATE, SPOT}
        assert (pl['level'], pl['ep'], pl['honourPoints']) == (1, 0, 0)
        assert RT.breakdown(pr)['rankPoints'] < 2000 and RT.counters(pr)['quest'] == 0 and pl['dailyRank'] == RT.rank_icon(pr, 1)
        pl['honourPoints'] = -900                                    # an outlaw stays one
        die(BASE)
        assert pl['honourPoints'] == -900
        # on 2-8 (level 12) level 1 would be locked in: only the station, and that is X-1
        pl.update(level=12, ep=10 ** 7, honourPoints=0)
        s.change_map(24, None, pos=(10000, 6000))
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        assert int(s.world.map_id) == 24 and s.world.home_station()
        assert die(BASE)[0] == {BASE} and pr.d['position']['mapId'] == 5 and pl['level'] == 1
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)

        # paid repairs off, coupons included
        pr.d.setdefault('gates', {})['voucher'] = 3
        rules(paid_repair=False)
        assert die(BASE)[0] == {BASE} and pr.d['gates']['voucher'] == 3

        # spared: an Astral run (rented ship), a mode with its own respawn
        rules(death_ship_loss=True, death_item_loss=True, death_level_loss=True)
        pr.d.setdefault('pve', {})['astral'] = {'run': {'inside': True}}
        assert DL.mark(pr) == set() and DL.KEY not in pr.d
        del pr.d['pve']['astral']
        assert DL.mark(pr, SimpleNamespace(repair_offers=dict)) == set() and DL.mark(pr, SimpleNamespace()) == {'ship', 'items', 'level'}

        # quitting on the death screen: the loss comes at the next login
        rules(death_ship_loss=True)
        old = pr.d['active_ship']
        die()
        assert old in pr.d['ships'] and pr.d[DL.KEY] == ['ship']
        s.world.stop()
        s, sock = login(pr)
        assert old not in pr.d['ships'] and pr.ship()['lootId'] == 'ship_phoenix' and DL.KEY not in pr.d
        assert pr.d['ship']['hitPoints'] == pr.d['ship']['hitMax'] > 0
    finally:
        rules()
        SET.configure(path=False)
        if s.world:
            s.world.stop()


def bots():
    from bot import abstract_sim as SIM, catalog as K, personality as PS
    from bot.state import Bot
    import random
    r = random.Random(4)

    def bot(map_id=5):
        b = Bot(dict(no=1, name='Rival', company=2, personality=PS.generate_personality(r, 'grinder')))
        b.k.update(level=12, ep=10 ** 7, honor=5000, uridium=10 ** 7, map=map_id, quest={'id': 1, 'conditions': {}})
        b.k['gear'].update(ship='ship_goliath', laser={LF3: 20, LF2: 5}, shield={SHIELD: 20}, speed={}, drone={'drone_flax': 2},
                           extras={'equipment_extra_repbot_rep-3': 1}, pet={'ep': 0, 'level': 1})
        b.k['stats'].update(npc_points=9000, quest=50)
        b.loadout_changed()
        return b

    rules()
    b = bot()
    before = repr(b.k['gear'])
    SIM.death(b, None)
    assert repr(b.k['gear']) == before and b.level == 12

    rules(death_ship_loss=True)
    b = bot()
    b.lose(repaired=True)
    assert b.k['gear']['ship'] == 'ship_goliath'
    SIM.death(b, None)                                               # on its home map: the free station repair
    assert b.k['gear']['ship'] == 'ship_phoenix' and b.k['gear']['laser'] == {LF3: 20, LF2: 5} and b.level == 12
    assert b.value()['hp'] == K.ITEMS['ships']['ship_phoenix']['hp']

    rules(death_item_loss=True)
    b = bot()
    slots, gens = K.ITEMS['ships']['ship_goliath']['laser'] + 2, len(K.outfit(b.k['gear'], b.shield_share())['shield'])
    left = 25 - K.outfit(b.k['gear'])['laser_slots']
    assert K.outfit(b.k['gear'])['laser_slots'] >= slots
    SIM.death(b, None)
    e = b.k['gear']
    assert e['ship'] == 'ship_goliath' and sum(e['laser'].values()) == left and e['laser'].get(LF2) == min(5, left)      # the best were fitted
    assert e['shield'] == {SHIELD: 20 - gens} and 'extras' not in e and e['drone'] == {'drone_flax': 2} and e['pet']
    for _ in range(3):
        SIM.death(b, None)
    assert b.k['gear']['laser'] == {DL.LF1: 1}

    rules(death_level_loss=True)
    b = bot(24)
    assert all(SIM.pick_repair(b, None, 'x') == 'station' for _ in range(200))          # level 1 could not leave 2-8
    SIM.death(b, None)
    assert (b.level, b.k['ep'], b.k['honor'], b.k['quest'], b.k['stats']['npc_points'], b.game_map) == (1, 0, 0, None, 0, 5)

    far = bot(7)
    rules()
    assert any(SIM.pick_repair(far, None, 'x') != 'station' for _ in range(400))
    rules(paid_repair=False)
    assert all(SIM.pick_repair(far, None, 'x') == 'station' for _ in range(400))
    rules()


def main():
    SET.configure(path=False)
    bots()
    player()
    print('OK: losses on death: ship, equipment, level and rank, paid repairs off, quitting while destroyed, spared modes, bots')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
