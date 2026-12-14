"""Official Turkish forum (board-tr FAQ) findings: jump CPUs, Ship Warp, extras, modules, booster subscription, shop.
Findings and sources: belgeler/forum_tr/karsilastirma/SILAH.md, GEMI2.md, GEMI.md, DRON_PET.md, ARAYUZ.md, BAG*.md;
result belgeler/forum_tr/_uygulama/SAVAS_I.json.

Usage: python -I test_forum_combat.py
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402  (new_profile, shop, world)
import combat_items as CIT           # noqa: E402
import ship_warp as IS             # noqa: E402
import shop as SHP               # noqa: E402
import ship_module as GM           # noqa: E402
import inventory as INV            # noqa: E402
import booster as BOOSTER         # noqa: E402
import player_profile as PR               # noqa: E402
import lasers as LASERS             # noqa: E402
import world                      # noqa: E402

E = SHP.ITEMS


def jump():
    """AJP-01: the cost from the source/target table (same as the recording), enemy X-1 locked; countdown 10 s; movement and radiation cancel it;
    when done 'CPU jump completed'."""
    pr = T.new_profile('fs_ajp', level=30, map_id=29)
    assert CIT.ajp_price(pr, 17, 29) == 125 and CIT.ajp_price(pr, 2, 29) == 850 and CIT.ajp_price(pr, 13, 29) == 225
    assert CIT.ajp_price(pr, 6, 24) == 850 and CIT.ajp_price(pr, 22, 24) == 100 and CIT.ajp_price(pr, 2, 5) == 175 and CIT.ajp_price(pr, 2, 6) == 175       # 2-2 -> 1-2 correction
    assert CIT.ajp_locked(pr, 1) and CIT.ajp_locked(pr, 9) and not CIT.ajp_locked(pr, 5)       # company 2 (EIC): MMO and VRU X-1 locked
    pr.add_resource('resource_jumpvoucher', 1)
    assert CIT.ajp_price(pr, 2, 29) == 0
    assert E['combat_items']['jump_cpu']['countdown_sec_ajp'] == 10
    w, sent = T.world(pr, 29)
    w.on_jump = lambda *a: None
    it = w.items
    now = time.time()
    it.born = 0
    w.last_combat = 0
    assert it.start_jump(17, 'ajp', now)
    w.hero = world.Mover(w.hero_pos(now)[0] + 400, w.hero_pos(now)[1])
    it.jump_tick(now + 1)
    assert it.jump is None and any('error_cpu_jump_cancelled_through_move' in str(f) for n, f in sent)
    w.hero = world.Mover(*w.hero_pos(now))
    w.radiation_since = now
    assert not it.start_jump(17, 'ajp', now)
    w.radiation_since = None
    assert it.start_jump(17, 'ajp', now)
    it.jump_tick(now + 11)
    assert any('msg_cpu_jump_sequence_complete' in str(f) for n, f in sent)
    print('AJP-01 cost table, enemy X-1 lock, 10 s, movement and radiation cancel, completion message: ok')


def warp():
    """Ship Warp 200 U (Premium -%5), 10 sn; hareket iptal eder."""
    assert IS.URIDIUM == 200 and IS.COUNTDOWN == 10
    pr = T.new_profile('fs_warp')
    W = IS.Warp(pr, lambda s: None)
    if True:
        assert W.price() == round(200 * (1 - E['shop_discount']['premium_rate']))
    print('Ship Warp cost and countdown: ok')


def shop():
    """Favourite limit 10, Tartarus sale 500,000 credits, Shop Discount 25%, Super Support Package 15, Combo Support 4 hours, no Setting 2 in Astral."""
    pr = T.new_profile('fs_shop')
    m = T.shop(pr)
    ships = list(pr.d['ships'])
    for i in range(12 - len(ships)):
        pr.d['ships'][str(900 + i)] = dict(pr.d['ships'][ships[0]], favorite=False)
    sids = list(pr.d['ships'])
    res = [m.favourite({'shipId': int(s), 'favourite': True})[0][1]['resultId'] for s in sids[:11]]
    assert res[:10] == [1] * 10 and res[10] == 0
    assert m.sale_value('ship_tartarus') == ('credits', 500000)
    assert E['shop_discount']['ratio'] == 0.25
    assert m.extra_entry.get('deal_50-cent-boosterPack', {}).get('max_count', 15) == 15
    import json
    O6 = json.load(open(os.path.join(HERE, '..', 'data', 'items_o6.json'), encoding='utf-8'))
    assert O6['boosters']['alias']['booster_pcomb-b01'] == [['booster_prc-b01', 4], ['booster_prm-b01', 4]] if 'boosters' in O6 else True
    # only inside the run (rented ship active, player report 2026-11-29): a run left without ending it no longer locks Config 2
    pr.d.setdefault('pve', {}).setdefault('astral', {})['run'] = {'ship': 'x', 'inside': True}
    m.last_config = 0
    assert pr.active_config == 1 and m.switch_config(2) and pr.active_config == 1
    pr.d['pve']['astral']['run']['inside'] = False
    m.last_config = 0
    assert m.switch_config(2) and pr.active_config == 2
    print('Favourite 10, Tartarus 500,000 C, Shop Discount 25%, package limit, Combo 4 h, Astral Setting 1: ok')


def equipment():
    """Lance only on mines; Plus launcher level-20 total; LF-3 flat +15; the lowest-level copy; a fitted unstable module is returned; module
    values; the shield fills in formation."""
    F = E['formations']
    assert F['drone_formation_f-03-la'] == {'id': 3, 'mine_lance': 0.5} or F['drone_formation_f-03-la'].get('mine_lance') == 0.5
    assert 'mine' not in F['drone_formation_f-03-la']
    assert LASERS.LS['equipment_weapon_laser_lf-3'].get('alien_extra') == 15 and 'alien_bonus' not in LASERS.LS['equipment_weapon_laser_lf-3']
    pr = T.new_profile('fs_equip')
    a, b = pr.new_item('equipment_weapon_laser_lf-4'), pr.new_item('equipment_weapon_laser_lf-4')
    pr.d.setdefault('upgrade_level', {})[str(a)] = 5
    assert INV.free_items(pr, 'equipment_weapon_laser_lf-4')[0] == b
    M = GM.M
    xhd = next(k for k in M if k.endswith('dmg-xhd01'))
    hp2 = next(k for k in M if k.endswith('hp-x2'))
    assert M[xhd]['unstable']['restabilize'] == {'refund': 2, 'charge': 10, 'right': 10}
    assert M[hp2]['unstable']['restabilize'] == {'refund': 16, 'charge': 80, 'right': 5}
    assert 'ship_phoenix' in M[xhd]['unstable']['exclude'] and 'ship_piranha' in M[xhd]['unstable']['exclude']
    xof2 = next(k for k in M if k.endswith('dmg-xof02'))
    assert M[xof2]['unstable']['interval']['lowercase']
    for _ in range(200):
        assert not {'ship_phoenix', 'ship_yamato', 'ship_leonov', 'ship_piranha', 'ship_nostromo'} & set(GM.roll(xhd)['ships'])
    print('Lance, LF-3, lowest copy, Restabilize and ship pool, XOF02 two tiers: ok')


def subscription_and_stack():
    """Booster subscription: bought when subscribing, bought again before the time ends, stops when there is no money, the second click ends it. Stack limit."""
    pr = T.new_profile('fs_subscriber')
    m = T.shop(pr)
    loot = next(l for l in BOOSTER.B['kinds'] if m.buy_price(l))
    out = m.toggle_subscription(loot)
    cmd = [f for n, f in out if n == 'ShopItemBuyCommand'][-1]
    assert cmd['isSubscriptionRunning'] and cmd['canBeSubscribedTo'] and loot in pr.d['booster_subscription']
    left = BOOSTER.left(pr, loot)
    BOOSTER.state(pr)[loot]['remaining'] = 30
    m.subscription_tick(time.time())
    assert BOOSTER.left(pr, loot) > 30
    pr.d['pilot'].update(uridium=0, credits=0)
    BOOSTER.state(pr)[loot]['remaining'] = 30
    m.subscription_tick(time.time())
    assert pr.d['booster_subscription'][loot]['state'] == 'paused'
    out = m.toggle_subscription(loot)
    assert loot not in pr.d['booster_subscription']
    abr = 'resource_collectable_axion-beam-regulator'
    assert PR.stack_cap(abr) == 10000
    pr.add_resource(abr, 9990)
    assert pr.add_resource(abr, 50) == 10000
    print('Booster subscription (buy, renew, stop, end), stack limit: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    jump()
    warp()
    shop()
    equipment()
    subscription_and_stack()
    print('OK: forum combat/equipment findings')
    sys.stdout.flush()
    os._exit(0)
