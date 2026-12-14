"""E11 test (cosmetic sources, no client): ship designs, drone looks and P.E.T. designs without a source are in the extras shop
(tools/cosmetic_sources.py); the ship design tab shows only the extra designs of the ships in the hangar, the current ship's designs
first and capped at 255 products; the customization tab stays under the cap; buying a design gives it to the ship, a drone or
P.E.T. design to the inventory. Every message sent is encoded and decoded with protocol.py. No real profile is used.
Usage: python -I test_cosmetics.py
"""
import collections, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_cosmetics_e11_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import shop as SHP           # noqa: E402
import pet as PETM            # noqa: E402
from player_profile import Profile     # noqa: E402

E = SHP.ITEMS
C = json.load(open(os.path.join(SERVER, 'data', 'client_items.json'), encoding='utf8'))['items']
ROWS = [(cat, x) for cat in ('shipdesign', 'customization') for x in E['extra_shop'][cat] if x.get('_tool') == 'cosmetic']


def rt(msgs):
    out = []
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
        out.append((n, back))
    return out


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    return pr


def shown(m, cat):
    return [it['lootId'] for it in rt([m.shop_list(cat)])[0][1]['itemList']]


def data():
    kinds = collections.Counter(C[x['lootId']]['class_name'] for cat, x in ROWS)
    assert kinds['ShipDesignType'] >= 250 and kinds['DroneCustomizationType'] >= 60 and kinds['PetCustomizationType'] >= 60, kinds
    rec = {it['lootId'] for e in game.TEMPLATE.replies['ShopItemListRequest'] for m in e['response'] if m['_m'] == 'ShopItemListCommand'
           for it in m['itemList']}
    for cat, x in ROWS:
        loot = x['lootId']
        assert loot not in rec and SHP.Shop.contents(loot, 1) == [(loot, 1)], loot
        assert (cat == 'shipdesign') == (C[loot]['class_name'] == 'ShipDesignType'), loot
        assert cat != 'shipdesign' or SHP.design_base(loot) in E['ships'], loot
        want = 40000 if loot.startswith('pet_designs_') else 5000 if loot.startswith('drone_designs_') else None
        assert want is None and x['uridium'] in (20000, 50000, 100000) or x['uridium'] == want, x
    # designs that come from a box or a recipe are not in the shop (examples: the Prometheus box, a visible recipe)
    cosm = {x['lootId'] for cat, x in ROWS}
    assert 'ship_orcus_design_orcus-prometheus' not in cosm and 'ship_mimesis_design_mimesis-empyrian' not in cosm
    # FAQ 130486 took Hyperion / Citadel Plus Empyrian out of the Empyrian box: with no other source they are in the shop now (once)
    assert {'ship_hyperion_design_hyperion-empyrian', 'ship_citadel-plus_design_citadel-plus-empyrian'} <= cosm
    print('data: ok (%s)' % dict(kinds))


def tabs():
    pr = new_profile('tab')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    cosm = collections.defaultdict(set)
    for cat, x in ROWS:
        cosm[SHP.design_base(x['lootId']) or cat].add(x['lootId'])
    # customization: all drone and P.E.T. designs, under the cap
    cust = shown(m, 'customization')
    assert cosm['customization'] <= set(cust) and len(cust) <= SHP.SHOP_MAX, len(cust)
    # ship design: only the extra designs of the ships in the hangar
    base = shown(m, 'shipdesign')
    assert not any(l in base for s in cosm.values() for l in s), 'design of a ship that is not in the hangar'
    pr.add_ship('ship_cyborg')
    got = shown(m, 'shipdesign')
    assert set(got) - set(base) == cosm['ship_cyborg'] and got[:len(base)] == base
    # all ships: cut at 255, the current ship's designs are always in the list
    for loot in sorted(E['ships']):
        if loot not in {s['lootId'] for s in pr.d['ships'].values()}:
            pr.add_ship(loot)
    for target in ('ship_cyborg', 'ship_orcus', 'ship_tempest'):
        pr.d['active_ship'] = next(k for k, s in pr.d['ships'].items() if s['lootId'] == target)
        got = shown(m, 'shipdesign')
        assert len(got) == SHP.SHOP_MAX and cosm[target] and cosm[target] <= set(got), target
    print('tabs: ok')


def purchase():
    pr = new_profile('purchase')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    sid = str(pr.add_ship('ship_cyborg'))
    rows = {x['lootId']: x for cat, x in ROWS}
    ship = next(l for l in sorted(rows) if SHP.design_base(l) == 'ship_cyborg')
    drone = next(l for l in sorted(rows) if l.startswith('drone_designs_'))
    petd = next(l for l in sorted(rows) if l.startswith('pet_designs_'))
    u0 = pr.d['pilot']['uridium']
    out = rt(m.buy(ship, 1, 'shipdesign', 'shipdesign'))
    assert ship in pr.ship(sid)['designs'] and ('ShipDesignAddedCommand', {'lootId': ship}) in out
    rt(m.buy(drone, 1, 'customization', 'customization'))
    rt(m.buy(petd, 1, 'customization', 'customization'))
    assert pr.d['pilot']['uridium'] == u0 - rows[ship]['uridium'] - rows[drone]['uridium'] - rows[petd]['uridium']
    es = list(pr.d['items'].values())
    assert drone in es and petd in es and petd in PETM.DESIGNS
    print('purchase: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    data()
    tabs()
    purchase()
    print('ALL OK')
