"""Reward paths test (no client, session level): no reward may fall into the invisible depot and be lost.

User report (2026-10-22): the Hyperion Cerevisia drone designs received from the Season Pass did not show in the inventory. The design was not in the server's
catalog; shop.reward writes an item it does not recognize to the depot (other_items), and the depot shows only resources (resource_).
By the same path the Season Pass reserves (package_seasonpass-*), the Assembly's P.E.T. gear/protocols and two boosters were also lost.
- catalog: every drone design the client knows (by game.xml id; tools/drone_designs.py), the P.E.T. design, its gear and protocol are
  recognized in the reward path;
- reward tables: every item found in the data files and recognized by the client is passed through reward(), none stays in the invisible depot
  (if a new reward table or an unrecognized item is added this test fails);
- rescue: designs, protocols, gear and reserves that earlier fell into the depot are moved into place at login; a ship design that arrives while there is no ship and a
  CBS module deliberately stay in the depot;
- when a Season Pass reserve is opened its contents are given; the drone design shows in the inventory (InventoryItemUpdatedCommand).
The real profile is not used.

Usage: python -I test_reward_paths.py
"""
import json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_reward_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_weekend_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import shop as MZ           # noqa: E402
import pet as PETM            # noqa: E402
import season as SE            # noqa: E402
from player_profile import Profile     # noqa: E402

DATA = os.path.join(SERVER, 'data')
CLIENT = json.load(open(os.path.join(DATA, 'client_items.json'), encoding='utf8'))['items']
NOT_REWARDS = {'client_items.json', 'protocol.json', 'protocol_read.json', 'message_keys.json', 'flashres_keys.json',
               'login.json', 'responses.json', 'gm_npc.json'}      # item list, protocol and record templates: not reward tables
PACKAGE = re.compile(r'^(package|deal)_[a-z0-9_.\-]+$')
SHOPS = {'prices.json', 'items.json', 'items_o6.json', 'stores.json'}   # their packages are opened on purchase (shop.buy, contents)
# packages that do not reach reward(): the Trinity pass ones are opened by arena.reward; the achievement's 'reward' and the event's 'package' are only names
OWN = set(json.load(open(os.path.join(DATA, 'pve_modes.json'), encoding='utf8'))['trinity']['packages']) | {
    'package_event_reward-prosperous-alphabetagamma-sub', 'package_event_reward-winterquests'}


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)


def reward_loots():
    """Item ids found in the data files that the client recognizes, and packages outside the shop -> {lootId: {file}}."""
    out = {}

    def walk(o, f):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(k, f)
                walk(v, f)
        elif isinstance(o, list):
            for v in o:
                walk(v, f)
        elif isinstance(o, str) and (o in CLIENT or (PACKAGE.match(o) and f not in SHOPS and o not in OWN)):   # packages are not in the list
            out.setdefault(o, set()).add(f)

    for f in sorted(os.listdir(DATA)):
        if f.endswith('.json') and f not in NOT_REWARDS:
            walk(json.load(open(os.path.join(DATA, f), encoding='utf8')), f)
    return out


def session(pr):
    game.PROFILE = pr
    s = game.Session(FakeSock(), ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    return s


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    return pr


def main():
    # ------------------------------------------------ catalog: designs, gear, protocols the client knows
    for loot, it in CLIENT.items():
        if loot.startswith(('drone_designs_', 'pet_designs_', 'equipment_petgear_', 'equipment_aiprotocol_')):
            assert MZ.loose_item(loot), loot
    d = MZ.DESIGNS['drone_designs_drone-hyperion-cerevisia']
    assert d == {'id': 204, 'slot': 'visual'}, d                    # game.xml <design id="204" assetId="drone_designs_drone-hyperion-cerevisia">
    ids = [v['id'] for v in MZ.DESIGNS.values()]
    assert len(ids) == len(set(ids)), 'the same game.xml id on two designs'
    assert all((v['slot'] == 'design') == (CLIENT.get(k, {}).get('class_name') == 'DroneDesignType') for k, v in MZ.DESIGNS.items())
    assert MZ.hidden('package_seasonpass-gold') and MZ.hidden('drone_designs_x') and not MZ.hidden('resource_booty-key')
    assert not MZ.hidden('ship_berserker_design_berserker-phantasm') and not MZ.hidden('module_hulm-1')

    # ------------------------------------------------ reward tables: no item stays in the invisible depot
    loots = reward_loots()
    assert 'drone_designs_drone-hyperion-cerevisia' in loots and 'package_seasonpass-gold' in loots and len(loots) > 1000, len(loots)
    pr = new_profile('tables')
    s = session(pr)
    lost = {}
    try:
        for loot in sorted(loots):
            before = dict(pr.d.get('other_items', {}))
            with s.world.lock:
                s.shop.reward(loot, 1)
            for k, v in pr.d.get('other_items', {}).items():
                if v > before.get(k, 0) and MZ.hidden(k):
                    lost[k] = sorted(loots.get(k, loots[loot]))
    finally:
        s.world.stop()
    assert not lost, 'rewards that fell into the invisible depot: %s' % lost

    # ------------------------------------------------ rescue: those that earlier fell into the depot, into place at login
    pr = new_profile('salvage')
    stuck = {'drone_designs_drone-hyperion-cerevisia': 10, 'equipment_aiprotocol_ai-r1': 1, 'equipment_petgear_g-fs1': 1,
             'package_seasonpass-free': 2, 'package_seasonpass-gold': 1, 'package_seasonpass-gold-giant': 1,
             'package_seasonpass-bootykey': 1, 'ship_berserker_design_berserker-phantasm': 1}
    for loot, n in stuck.items():
        pr.add_resource(loot, n)
    keys0, items0 = pr.resource('resource_booty-key'), len(pr.d['items'])
    res0 = sum(v for k, v in pr.d.get('other_items', {}).items() if k.startswith('resource_'))
    s = session(pr)
    try:
        depot = pr.d.get('other_items', {})
        assert [k for k in depot if MZ.hidden(k)] == [], depot
        assert depot.get('ship_berserker_design_berserker-phantasm') == 1          # no ship: the design waits (pending_designs)
        es = list(pr.d['items'].values())
        assert es.count('drone_designs_drone-hyperion-cerevisia') == 10 and len(pr.d['items']) == items0 + 12, es
        assert 'equipment_aiprotocol_ai-r1' in es and 'equipment_petgear_g-fs1' in es
        assert pr.resource('resource_booty-key') >= keys0 + 10                       # booty key reserve
        res1 = sum(v for k, v in depot.items() if k.startswith('resource_'))
        assert res1 > res0 + 10, (res0, res1)                                       # the resources of the reserves
        inv = {f['item']['lootId'] for n, f in s.shop.count_msgs() if n == 'InventoryItemUpdatedCommand'}
        assert 'drone_designs_drone-hyperion-cerevisia' in inv and 'equipment_aiprotocol_ai-r1' in inv, sorted(inv)[:20]
        # second login: nothing is left to move
        assert s.shop.rescue_depot() == []

        # ------------------------------------------------ Season Pass reserve and drone design as a reward
        n0 = len(pr.d['items'])
        with s.world.lock:
            msgs = s.shop.reward('drone_designs_drone-hyperion-cerevisia', 2)
        assert len(pr.d['items']) == n0 + 2
        assert sum(1 for n, f in msgs if n == 'InventoryItemUpdatedCommand') == 2, [n for n, f in msgs]
        # it is fitted on the drone (visual slot) and appears in space with the game.xml id (204)
        did = pr.d['drones'][0]['uid'] if pr.d['drones'] else pr.add_drone('drone_iris')
        iid = next(int(i) for i, l in pr.d['items'].items() if l == 'drone_designs_drone-hyperion-cerevisia')
        with s.world.lock:
            s.shop.move({'items': [iid], 'source': 'inventory', 'destination': 'drone', 'droneId': did, 'slotSet': 'visual'})
        assert pr.drone_design_id(pr.drone(did), 'visual') == iid, pr.drone(did)
        line = s.shop.drone_msgs()[0][1]['message']
        assert '|204' in line.split('|%d|' % pr.user_id, 1)[1], line
        for loot, (pool, draws) in SE.RESERVES.items():
            got = SE.reserve(loot, 2)
            assert got and sum(1 for _ in got) <= 2 * draws and all(l.startswith('resource_') and k > 0 for l, k in got), (loot, got)
            most = {}
            for p, q in pool:
                most[p] = max(most.get(p, 0), q)
            assert all(l in most and k <= 2 * draws * most[l] for l, k in got), (loot, got)     # the same row can be drawn several times and merge
        before = dict(pr.d.get('other_items', {}))
        with s.world.lock:
            s.shop.reward('package_seasonpass-gold-giant', 1)
        after = pr.d.get('other_items', {})
        assert 'package_seasonpass-gold-giant' not in after
        assert any(v > before.get(k, 0) for k, v in after.items() if k.startswith('resource_')) or \
            pr.d['gates'].get('energy', 0) > 0, after                             # content (gate energy goes to its own counter)
    finally:
        s.world.stop()

    # ------------------------------------------------ a design whose ship is acquired later (user report 2026-10-24: the Assembly's
    # Spectrum Legend was missing even after the Spectrum was bought from the shop; only a ship that came as a reward gave the pending ones)
    legend, amber, pusat = 'ship_spectrum_design_spectrum-legend', 'ship_goliath_design_amber', 'ship_pusat_design_pusat-legend'
    pr = new_profile('after_ship')
    pr.d['pilot']['uridium'] = 10 ** 9
    # old save: the ship was bought earlier, the design stayed in the depot -> given at login; Astral's rented ship does not count
    gol = str(pr.add_ship('ship_goliath'))
    pr.add_resource(amber, 1)
    s = session(pr)
    try:
        assert amber in pr.ship(gol)['designs'] and pr.resource(amber) == 0
        loan = str(pr.add_ship('ship_pusat'))
        pr.add_resource(pusat, 1)
        pr.d.setdefault('pve', {}).setdefault('astral', {})['run'] = {'sid': loan}
        with s.world.lock:
            assert s.shop.rescue_depot() == []
            s.shop.reward(pusat, 1)
        assert pusat not in pr.ship(loan).get('designs', []) and pr.resource(pusat) == 2
        pr.d['pve']['astral']['run'] = None
        pr.d['ships'].pop(loan)
        with s.world.lock:
            s.shop.reward(legend, 1)                                  # the Assembly's reward: no ship, waits
        assert pr.resource(legend) == 1 and s.shop.own_ship('ship_spectrum') is None
        with s.world.lock:
            msgs = s.shop.buy('ship_spectrum', 1, 'ship', 'ship')
        sid = s.shop.own_ship('ship_spectrum')
        assert sid and legend in pr.ship(sid)['designs'] and pr.resource(legend) == 0, pr.ship(sid)
        assert ('ShipDesignAddedCommand', {'lootId': legend}) in msgs and legend in s.shop.designs(sid)
        enc = [P.encode_message(n, f) for n, f in msgs if n == 'ShipDesignAddedCommand']
        assert enc
    finally:
        s.world.stop()
    print('OK: catalog (%d drone designs, game.xml ids; P.E.T. design/gear/protocol), %d reward items in a visible place, '
          'rescue from the depot (design, protocol, gear, Season Pass reserves; a design without a ship waits), the contents of a reserve, a design whose ship '
          'is acquired later (shop, old save, Astral rental)' % (len(MZ.DESIGNS), len(loots)))


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
