"""O7 - uridium-powered store windows test (roadmap O7, 2026-10-18; no client):
- Mileage Market: info at login, the token package once in the shop during the event, discount (5% per token, at most 5, once), discounted purchase,
  InsufficientResources when short, "Buy now" is info only, tokens are deleted when the event ends;
- VIP Merchant Exchange: no exchange when not VIP, VIP package from the shop -> packagesBought, exchange and the row limit;
- Returnee Login: the campaign when not logged in for 14 days, the welcome reward once, one calendar reward a day, packages during the campaign, hidden when the time ends;
- Pre-Prometheus Day: the number of different packages; Return of Hero: View, linking by code, a key from a quest event, exchange with the key;
- Stellar Pathfinder: level 5 and above (no upper limit, the Solaris package is visible) and once; no *BuyCommand (payment page) is sent.
Every message sent is encoded and decoded with protocol.py. The real profile is not used.

Usage: python -I test_stores.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_o7_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import shop as SHP           # noqa: E402
import stores as STO        # noqa: E402
import player_profile as PF           # noqa: E402
import inventory as INV        # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
PAY = ('MileageMarketBuyCommand', 'VIPMerchantExchangeBuyCommand', 'ReturneeLoginBundleBuyCommand')


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def rts(msgs):
    for n, f in msgs:
        assert n not in PAY, n                                           # the payment page does not open
        rt(n, f)
    return msgs


def names(msgs):
    return [n for n, f in msgs]


def setup(name, level=20):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, level=level, premium=True, factionId=2)
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    d = STO.Stores(pr, m, lambda s: None)
    return pr, m, d


def listed(m, loot, cat='extras'):
    lst = m.shop_list(cat)
    return any(it['lootId'] == loot for it in lst[1]['itemList']) if lst else False


def mileage():
    pr, m, d = setup('m1')
    coin = STO.MM['token_packages'][0]['lootId']
    assert not listed(m, coin) and not names(d.login_msgs())             # not outside the event
    CAL.FORCED.add('mileage_market')
    info = rt(*d.login_msgs()[0])
    assert info['coinCount'] == 0 and len(info['exchangePackages']) == len(STO.MM['discount_packages'])
    assert info['packageList'][0] == STO.MM['token_packages'][0]['id'] and info['timeToEventEnd'] > 0
    # Buy now: no package is identified -> uridium is not deducted, info
    u0 = pr.d['pilot']['uridium']
    out = rts(d.handle('MileageMarketEventBuyRequest', {}))
    assert pr.d['pilot']['uridium'] == u0 and 'Shop > Extras' in json.dumps(out)
    # token packages once in the shop
    for r in STO.MM['token_packages'][:4]:
        assert listed(m, r['lootId'])
        out = rts(m.buy(r['lootId'], 3, 'extras'))
        assert 'MileageMarketInfoCommand' in names(out) and not listed(m, r['lootId'])
    coins = sum(dict(r['contents'])['resource_collectable_mileage-coin'] for r in STO.MM['token_packages'][:4])
    assert d.mm_coins() == coins == 8, d.mm_coins()
    assert m.buy(STO.MM['token_packages'][0]['lootId'], 1, 'extras')[0][1]['resultId'] == 0      # not a second time
    # discount: 6 steps not allowed, 3 tokens -> 15%
    r = STO.MM['discount_packages'][0]
    assert names(d.handle('MileageMarketExchangeRequest', {'packageId': r['id'], 'claimedDiscountSteps': 6})) == \
        ['MileageMarketInsufficientResourcesCommand']
    assert names(d.handle('MileageMarketPackageBuyRequest', {'packageId': r['id']})) == ['MileageMarketInsufficientResourcesCommand']
    out = rts(d.handle('MileageMarketExchangeRequest', {'packageId': r['id'], 'claimedDiscountSteps': 3}))
    upd = next(f for n, f in out if n == 'MileageMarketPackageUpdateCommand')
    assert upd == {'isBought': False, 'claimedDiscountSteps': 3, 'packageID': r['id'], '_': upd.get('_')} or upd['claimedDiscountSteps'] == 3
    assert d.mm_coins() == 5
    assert names(d.handle('MileageMarketExchangeRequest', {'packageId': r['id'], 'claimedDiscountSteps': 1})) == \
        ['MileageMarketInsufficientResourcesCommand']                     # once
    u0 = pr.d['pilot']['uridium']
    out = rts(d.handle('MileageMarketPackageBuyRequest', {'packageId': r['id']}))
    assert pr.d['pilot']['uridium'] == u0 - int(r['uridium'] * 0.85)
    assert next(f for n, f in out if n == 'MileageMarketPackageUpdateCommand')['isBought']
    mod = next(x for x in rt(*d.mm_info())['exchangePackages'] if x['packageId'] == r['id'])
    assert mod['isBought'] and mod['claimedDiscountSteps'] == 3 and mod['packagePrice'] == '<link=%d>%%PRICE%% U.</link>' % r['uridium']
    assert names(d.handle('MileageMarketPackageBuyRequest', {'packageId': r['id']})) == ['MileageMarketInsufficientResourcesCommand']
    # event over: tokens are deleted
    CAL.FORCED.discard('mileage_market')
    d.login_msgs()
    assert d.mm_coins() == 0
    print('Mileage Market: ok')


def vip():
    pr, m, d = setup('v1')
    CAL.FORCED.add('vip_merchant')
    info = rt(*d.vip_info())
    assert info['packagesBought'] == 0 and len(info['exchangeList']) == len(STO.VIP['exchange'])
    row = next(r for r in STO.VIP['exchange'] if r['reward'][0] == 'resource_collectable_ggeu')
    assert names(d.handle('VIPMerchantExchangeRequest', {'lootId': 'resource_collectable_ggeu'})) == \
        ['VIPMerchantExchangeInsufficientResourcesCommand']               # not VIP
    assert 'Shop > Extras' in json.dumps(rts(d.handle('VIPMerchantExchangeBuyRequest', {})))
    out = rts(m.buy(STO.VIP['packages'][0]['lootId'], 1, 'extras'))
    assert next(f for n, f in out if n == 'VIPMerchantExchangePackageUpdateCommand')['packagesBought'] == 1
    u0 = pr.d['pilot']['uridium']
    out = rts(d.handle('VIPMerchantExchangeRequest', {'lootId': 'resource_collectable_ggeu'}))
    assert pr.d['pilot']['uridium'] == u0 - dict(row['charge'])['currency_uridium'] and INV.count(pr, 'resource_collectable_ggeu') >= 1
    line = next(x for x in rt(*d.vip_info())['exchangeList'] if x['reward']['lootId'] == 'resource_collectable_ggeu')
    assert line['claimCount'] == 1 and line['costs'][0]['amountOwned'] == pr.d['pilot']['uridium']
    for _ in range(row['cap'] - 1):
        d.handle('VIPMerchantExchangeRequest', {'lootId': 'resource_collectable_ggeu'})
    assert names(d.handle('VIPMerchantExchangeRequest', {'lootId': 'resource_collectable_ggeu'})) == \
        ['VIPMerchantExchangeInsufficientResourcesCommand']               # row limit
    CAL.FORCED.discard('vip_merchant')
    print('VIP Merchant Exchange: ok')


def returnee():
    pr, m, d = setup('r1')
    now = time.time()
    pkg = STO.RL['packages'][0]['lootId']
    assert not d.returnee_active() and not listed(m, pkg) and not PF.event_window_visible('returnee_login') if \
        PF.WINDOW_HOOKS.get('returnee_login') is None else True
    assert not d.returnee_check(now - 3 * 86400, now)                     # 3 days: no campaign
    assert d.returnee_check(now - 20 * 86400, now) and d.returnee_active()
    PF.WINDOW_HOOKS['returnee_login'] = d.returnee_active
    assert PF.event_window_visible('returnee_login') and d.p.window_item('returnee_login') is not None
    msgs = rts(d.login_msgs())
    assert names(msgs) == ['ReturneeLoginInitialRewardInfoCommand', 'ReturneeLoginRewardInfoCommand', 'ReturneeLoginBundleInfoCommand']
    assert msgs[1][1]['timeToEndEvent'] > 14 * 86400 and msgs[1][1]['isClaimable']
    out = rts(d.handle('ReturneeLoginRewardClaimRequest', {'isClaimDaily': False}))
    assert ('ReturneeLoginInitialRewardClaimableInfoCommand', {'isClaimable': False}) in [(n, {k: v for k, v in f.items() if k != '_'}) for n, f in out]
    assert d.handle('ReturneeLoginRewardClaimRequest', {'isClaimDaily': False}) == []          # once
    out = rts(d.handle('ReturneeLoginRewardClaimRequest', {'isClaimDaily': True}))
    day = next(f for n, f in out if n == 'ReturneeLoginRewardDayInfoCommand')
    assert day['daysClaimed'] == 1 and not day['isClaimable']
    assert d.handle('ReturneeLoginRewardClaimRequest', {'isClaimDaily': True}) == []           # once a day
    assert listed(m, pkg) and 'Shop > Extras' in json.dumps(d.handle('ReturneeLoginBundleBuyRequest', {'packageId': '|'}))
    rts(m.buy(pkg, 1, 'extras'))
    assert not listed(m, pkg)
    # when the time ends the client's hide request
    d.returnee_state()['start'] = now - 16 * 86400
    out = d.handle('ReturneeLoginHideUIItemRequest', {})
    assert not d.returnee_active() and d.returnee_state()['off'] and (not out or not out[0][1]['visible'])
    assert not d.returnee_check(now - 30 * 86400, now)                    # no new campaign before 60 days are up
    print('Returnee Login: ok')


def pre_bf_and_stellar():
    pr, m, d = setup('p1')
    CAL.FORCED.add('pre_prometheus')
    assert rt(*d.window('preBlackFridaySales')[0])['packBought'] == 0
    for r in STO.PB['packages'][:2]:
        out = rts(m.buy(r['lootId'], 1, 'extras'))
        assert 'PreBlackFridaySalesInfoCommand' in names(out)
    assert rt(*d.pb_info())['packBought'] == 2
    CAL.FORCED.discard('pre_prometheus')
    assert not listed(m, STO.PB['packages'][2]['lootId'])
    # Stellar Pathfinder: level 5 and above (no upper limit: Solaris's only way), once
    sp = STO.SP['packages'][0]['lootId']
    assert listed(m, sp)                                                  # level 20
    assert any(l == 'ship_solaris' for r in STO.SP['packages'] if listed(m, r['lootId']) for l, _ in r['contents'])
    pr.d['pilot']['level'] = 4
    assert not listed(m, sp)
    pr.d['pilot']['level'] = 8
    assert listed(m, sp)
    u0 = pr.d['pilot']['uridium']
    cost = m.price(sp)[1]                                                 # market balance (data/prices.json)
    rts(m.buy(sp, 1, 'extras'))
    assert pr.d['pilot']['uridium'] == u0 - cost and not listed(m, sp)
    print('Pre-Prometheus Day, Stellar Pathfinder: ok')


def partial_package():
    """Parts of a package that cannot be given (P.E.T., an owned ship, a full drone place) are skipped, the rest is given; if it all exists already there is no purchase."""
    pr, m, d = setup('k1', level=15)
    m.grant_pet()
    for _ in range(5):
        pr.add_drone('drone_flax')                                       # 5 of 8 places are full: 3 Iris fit
    sp = next(r['lootId'] for r in STO.SP['packages'] if any(l == 'ship_solaris' for l, _ in r['contents']))
    assert listed(m, sp)
    pet0, u0, cost = json.dumps(pr.d['pet']), pr.d['pilot']['uridium'], m.buy_price(sp)[1]
    out = rts(m.buy(sp, 1, 'extras'))
    assert any(n == 'ShopItemBuyCommand' and f['resultId'] == 1 for n, f in out)
    assert 'ship_solaris' in {s['lootId'] for s in pr.d['ships'].values()}
    assert sum(1 for x in pr.d['drones'] if x['lootId'] == 'drone_iris') == 3 and len(pr.d['drones']) == 8
    assert json.dumps(pr.d['pet']) == pet0 and 'PetPurchasedCommand' not in names(out)        # P.E.T. stayed the same
    assert pr.d['pilot']['uridium'] == u0 - cost
    assert any(n == 'MessageCommand' and 'P.E.T.' in json.dumps(f) and '5x Iris' in json.dumps(f) for n, f in out)
    assert not listed(m, sp)                                              # once
    # all 8 Iris of the package (before, only 1 drone was given)
    pr, m, d = setup('k2', level=15)
    rts(m.buy(sp, 1, 'extras'))
    assert sum(1 for x in pr.d['drones'] if x['lootId'] == 'drone_iris') == 8 and pr.d.get('pet')
    # all of its contents already exist: no purchase, no money deducted
    pr, m, d = setup('k3', level=15)
    m.grant_pet()
    for _ in range(8):
        pr.add_drone('drone_flax')
    pr.add_ship('ship_solaris')
    SHP.ITEMS['payment_packages']['package_test-full'] = [['ship_solaris', 1], ['drone_iris', 8], ['pet_pet10', 1]]
    m.catalog['package_test-full'] = dict(m.catalog[sp], lootId='package_test-full')
    u0 = pr.d['pilot']['uridium']
    out = rts(m.buy('package_test-full', 1, 'extras'))
    assert out[0][1]['resultId'] == 0 and pr.d['pilot']['uridium'] == u0
    del SHP.ITEMS['payment_packages']['package_test-full']
    print('partial package delivery: ok')


def large_inventory():
    """An inventory with more than 255 items: the hangar list is split into 255-item InventoryItemPacks and encoded (byte counter; live 2026-10-19:
    after the Stellar package HangarListRequest failed with 268 items)."""
    pr, m, d = setup('b1', level=15)
    for _ in range(300):
        pr.new_item('equipment_weapon_laser_lf-4-unstable')
    n = len(m.inventory_items())
    cmd = m.ships_cmd()
    out = rt(*cmd)
    packs = [len(p['items']) for p in out['items']]
    assert n > 300 and all(k <= SHP.PACK_MAX for k in packs) and sum(packs) == n and len(packs) == -(-n // SHP.PACK_MAX), (n, packs)
    pr, m, d = setup('b2', level=15)                                     # empty inventory: a single empty pack (the format in the record)
    pr.d['items'].clear(), pr.d['ammunition'].clear(), pr.d['ores'].clear()
    assert len(rt(*m.ships_cmd())['items']) == 1
    print('large inventory: ok')


def return_of_hero():
    pr, m, d = setup('h1')
    assert d.handle('EventReturnOfHeroActionRequest', {'actionType': 0}) == []                  # outside the event
    CAL.FORCED.add('return_of_hero')
    out = rts(d.handle('EventReturnOfHeroActionRequest', {'actionType': 0, 'id': 0, 'exchange': ''}))
    cmd = out[0][1]
    assert cmd['activityStatus'] == 2 and cmd['returnType'] == 1 and len(cmd['eventReturnOfHeroQuestCommand']['noRepeatQuests']) == 13
    assert len(cmd['eventReturnOfHeroQuestCommand']['dailyQuests']) == 5 and out[1][1]['exchangeType'] == 2
    # SSS: exchange list (41 rows), linking within 24 hours of the first login in the event
    assert len(out[1][1]['rewardList']) == 41 and STO.RH_X['prometheus-laser']['cost'] == 56 and STO.RH_X['r-ic3-x60']['limit'] == 15
    assert 'first_login' in STO.Stores(pr, m, lambda s: None).rh()                # at login while the event is running
    d.rh()['first_login'] = time.time() - STO.CT['link_duration_sec'] - 1
    out = rts(d.handle('EventReturnOfHeroActionRequest', {'actionType': 1, 'id': 12345, 'exchange': ''}))
    assert out[0][1]['returnType'] == 0 and not d.rh().get('connected') and out[0][1]['errorMessage']['type'] == 1
    d.rh()['first_login'] = time.time()
    out = rts(d.handle('EventReturnOfHeroActionRequest', {'actionType': 1, 'id': 12345, 'exchange': ''}))
    assert out[0][1]['returnType'] == 2 and out[0][1]['activityStatus'] == 4 and out[0][1]['inviterName']
    # quest: finishes with the event, gives a key
    q = STO.CT['quests'][0]
    st = d.rh()
    import quest_tracker as GT
    real = GT.advance
    GT.advance = lambda p, root, vals, kind, kw, map_id=None, notify=True: ([], root is q['rootCase'])
    try:
        out = rts(d.event('kill', {'npc': 'x'}))
    finally:
        GT.advance = real
    assert q['id'] in st['done'] and INV.count(pr, STO.CT['key']) == STO.CT['key_reward']['once']
    assert 'EventQuestCompletedCommand' in names(out)
    # exchange
    row = min(STO.CT['exchange'], key=lambda r: r['cost'])
    pr.add_resource(STO.CT['key'], 50)
    k0 = INV.count(pr, STO.CT['key'])
    out = rts(d.handle('EventReturnOfHeroActionRequest', {'actionType': 2, 'id': 0, 'exchange': row['exchangeReward']}))
    upd = next(f for n, f in out if n == 'BattlePassKeyExchangeUpdateCommand')
    assert upd['claimCount'] == 1 and INV.count(pr, STO.CT['key']) == k0 - row['cost'] and upd['numOfKeys'] == k0 - row['cost']
    pr.d['other_items'][STO.CT['key']] = 0
    out = rts(d.handle('EventReturnOfHeroActionRequest', {'actionType': 2, 'id': 0, 'exchange': row['exchangeReward']}))
    assert out[0][1]['returnType'] == 0                                   # not enough keys: error
    CAL.FORCED.discard('return_of_hero')
    print('Return of Hero: ok')


def session():
    """Session: requests are served in the O3 container; windows are visible during the event."""
    CAL.FORCED.add('mileage_market')
    vis = PF.event_window_visible('mileageMarket')
    CAL.FORCED.discard('mileage_market')
    assert vis and not PF.event_window_visible('mileageMarket')
    import extra_events as EXE
    pr, m, d = setup('o1')
    extra = EXE.ExtraEvents(pr, m, None, lambda s: None)
    extra.add(d)
    assert all(extra.handles(r) for r in STO.Stores.REQUESTS)
    print('session: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    mileage()
    vip()
    returnee()
    pre_bf_and_stellar()
    partial_package()
    large_inventory()
    return_of_hero()
    session()
    print('OK: Mileage Market, VIP Merchant Exchange, Returnee Login, Pre-Prometheus Day, Stellar Pathfinder, partial package delivery, '
          'large inventory, Return of Hero, session')
    sys.stdout.flush()
    os._exit(0)
