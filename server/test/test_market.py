"""Market balance test (data/prices.json <- tools/market_balance.py; 2026-10-18; no client):
- every product's price is positive; a package containing uridium costs at least 125% of its uridium (no buy-sell gap);
- the ones priced in credits are only the credit class (emotes); package families get more expensive as they grow (S < M < L < XL);
- the shop price comes from the balance and is charged in the right currency (a uridium package, a credit emote); Mileage discount packages come from the balance;
- event currencies (FTL Key, Galaxy Coupon, Hitac capsule) with the expected value, in the shop only while the event runs.
Usage: python -I test_market.py
"""
import json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_market_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import shop as SHP           # noqa: E402
import stores as STO        # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
D = json.load(open(os.path.join(SERVER, 'data', 'prices.json'), encoding='utf8'))
F, EXCHANGE_RATE = D['prices'], D['exchange_rate']
E = json.load(open(os.path.join(SERVER, 'data', 'items.json'), encoding='utf8'))


def u_of(r):
    return r['price'] / (EXCHANGE_RATE if r['currency'] == 'C' else 1)


def rules():
    assert len(F) > 250
    for loot, r in F.items():
        assert r['price'] > 0 and r['currency'] in ('U', 'C'), loot
        pack = E['payment_packages'].get(loot) or []
        uri = sum(n for l, n in pack if l == 'currency_uridium')
        assert u_of(r) >= uri * D['protection'] - 1, (loot, r, uri)
        if r['currency'] == 'C':
            assert loot.startswith('ammunition_specialammo_emote_') or all(l.startswith('ammunition_specialammo_emote_') for l, n in pack), loot
    fam = lambda pre, suf: [u_of(F[pre + s]) for s in suf]
    for pre, suf in (('package_event-deal-mileage-coin-', ['starter', 's', 'm', 'l', 'xl', 'xxl', 'xxxl']),
                     ('package_event-deal-returnee-', ['s', 'm', 'l', 'xl']), ('package_event-deal-pre-bf-', ['1', '2', '3', '4', '5']),
                     ('package_event-deal-dse-key-r-', ['s', 'm', 'l']), ('package_event-deal-levelup-', ['s', 'm', 'l', 'xl']),
                     ('package_event-deal-special-gear-', ['s', 'm', 'l', 'xl']), ('package_event-deal-mileage-gg-', ['s', 'm', 'l'])):
        v = fam(pre, suf)
        assert v == sorted(v) and len(set(v)) == len(v), (pre, v)
    assert F['package_event-deal-halloween-discovery']['price'] >= 150000 * D['protection']     # contains 150,000 U (it used to be 25,000 U)
    print('rules: ok')


def shop():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'p.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 10)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    loot = 'package_event-deal-dmg-npc-boosters'
    assert m.price(loot) == ('uridium', F[loot]['price'])
    u0 = pr.d['pilot']['uridium']
    m.buy(loot, 1, 'extras')
    assert pr.d['pilot']['uridium'] == u0 - F[loot]['price']
    emote = 'ammunition_specialammo_emote_bunny-sad'
    c0, u0 = pr.d['pilot']['credits'], pr.d['pilot']['uridium']
    m.buy(emote, 3, 'ammunition')
    assert pr.d['pilot']['credits'] == c0 - 3 * F[emote]['price'] and pr.d['pilot']['uridium'] == u0 and pr.ammo(emote) == 3
    row = next(x for x in m.shop_list('extras')[1]['itemList'] if x['lootId'] == loot)
    assert row['cost'] == '{:,} U.'.format(F[loot]['price']) and row['currency'] == 'real'
    # Mileage discount packages (window only) from the balance
    r = STO.MM['discount_packages'][0]
    assert r['uridium'] == F[r['lootId']]['price']
    # every product with a price has a counterpart on the server (the Voyagers token and VIP badge used not to show in the shop)
    assert all(SHP.Shop.contents(l, 1) for l in F), [l for l in F if not SHP.Shop.contents(l, 1)]
    for loot in ('resource_collectable_voyagers-oath-token', 'package_event-deal-voyagers-vip-badge'):   # the badge with the client's package (PR #11)
        assert any(x['lootId'] == loot for x in m.shop_list('extras')[1]['itemList']), loot
    # Stellar 2022 packages: a level 3 G-KK1 and 327,680,000 EP (the client's package texts)
    loot = 'package_event-deal-stellar2022-2'
    m.shop_gate = None
    ep0 = pr.d['pilot']['ep']
    m.buy(loot, 1, 'extras')
    kk = [i for i, l in pr.d['items'].items() if l == 'equipment_petgear_g-kk1']
    assert kk and pr.item_level(int(kk[-1])) == 3, [(i, pr.item_level(int(i))) for i in kk]
    assert pr.d['pilot']['ep'] - ep0 == 327680000, pr.d['pilot']['ep'] - ep0
    assert ('ammunition_laser_spacecup_group-a', 4000) in SHP.Shop.contents('package_event-deal-halloween-ammo-pack', 1)
    # recorded-but-empty packages whose contents are written in the client's text (Voyagers, AML triple, BP Halloween, Helios energy)
    sbl0, bpk0 = pr.ammo('ammunition_laser_sbl-100'), pr.resource('resource_battle-pass-key')
    m.buy('package_event-deal-bp-halloween', 1, 'extras')
    assert pr.ammo('ammunition_laser_sbl-100') - sbl0 == 3500 and pr.resource('resource_battle-pass-key') - bpk0 >= 5
    m.buy('package_event-deal-voyagers-resource-s', 1, 'extras')
    assert pr.resource('resource_collectable_containment-node') >= 50 and pr.resource('resource_collectable_horizon-shard') >= 500
    assert SHP.Shop.contents('package_event-deal-laser-aml-triple', 1) == [('equipment_weapon_laser_am-l', 3)]
    rows = {x['lootId'] for c in ('special', 'extras') for x in (m.shop_list(c) or [None, {'itemList': []}])[1]['itemList']}
    assert 'package_event-deal-bp-halloween' in rows, 'the recorded package is still hidden'
    print('shop: ok')


def event_currencies():
    """FTL Key, Galaxy Coupon, Hitac capsule: priced with the expected value, in the shop only while the event runs, on purchase into the resource."""
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'e.json'))
    pr.d['pilot'].update(uridium=10 ** 7)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    STO.Stores(pr, m, lambda s: None)
    listed = lambda loot: any(x['lootId'] == loot for x in m.shop_list('extras')[1]['itemList'])
    for loot, ev in (('resource_ftl-key', 'galaxy_trek'), ('resource_collectable_galaxy-coupon', 'fiesta'), ('resource_lottery-capsule', 'hitac')):
        r = F[loot]
        assert r['currency'] == 'U' and abs(r['price'] - D['values'][loot]) / D['values'][loot] < 0.06, (loot, r)   # 2 digits
        assert not listed(loot), loot                                    # no event: not sold
        CAL.FORCED.add(ev)
        assert listed(loot) and m.price(loot) == ('uridium', r['price']), loot
        u0, n0 = pr.d['pilot']['uridium'], pr.resource(loot)
        m.buy(loot, 3, 'extras')
        assert pr.resource(loot) == n0 + 3 and pr.d['pilot']['uridium'] == u0 - 3 * r['price'], loot
        CAL.FORCED.discard(ev)
    assert 5000 < F['resource_ftl-key']['price'] < 20000 and 300 < F['resource_collectable_galaxy-coupon']['price'] < 2000
    print('event currencies: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    rules()
    shop()
    event_currencies()
    print('OK: market balance rules, shop prices and event currencies')
    sys.stdout.flush()
    os._exit(0)
