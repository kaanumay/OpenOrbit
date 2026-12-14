"""Game settings extension test (2026-10-19; without a client, at session level, on 2-1):
- schema: each setting's slider range (min..max) and the limit that can be typed by hand (limit); above the recommended is accepted, clipping at the limit, infinite,
  option descriptions and colors, groups, presets; price() and version();
- ship: health, shield, speed multipliers (shop.stats) and their application while the game is open (world.settings_tick), shield filling, repair
  robot, hit (laser/rocket), repair on the spot;
- aliens: speed, aggression, notice distance, hit;
- economy and progress: ore price, drone points, booster effect, Skylab production/storage/fees;
- rewards: shop.prize (money with its own multiplier, stacked items with mode_reward, a single item unchanged);
- sub-settings (by source, SET.SUBS): the effective multiplier parent x child, the name in the summary, prize's source, alien kills, the wave
  alien's health, the shop's credit and uridium price, the Skylab fee, durations;
- gates: energy and health price, wave waits, gate health, health not being spent, duplicate parts, entry limits.
No real profile or settings file is used.

Usage: python -I test_game_settings.py
"""
import math, os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_game_settings_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import booster as BOOSTER     # noqa: E402
import world                  # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
from player_profile import Profile     # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')
SET.REFRESH_SEC = 0


def set_settings(**kw):
    SET.write(SETTINGS, kw)
    SET._state['mtime'] = None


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

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()
            return True
        time.sleep(0.05)
    return False


# ------------------------------------------------------------------ schema
def schema():
    SET.configure(path=False)
    keys = [s['key'] for s in SET.SCHEMA]
    assert len(keys) == len(set(keys)) and len(keys) >= 70
    groups = {k for k, _ in SET.GROUPS}
    for s in SET.SCHEMA:
        assert s['group'] in groups, s['key']
        if s['type'] in ('multiplier', 'number'):
            assert s['min'] <= s['default'] <= s['max'] <= s['cap'], s['key']
        if s['type'] == 'level':
            assert len(s.get('option_description') or s['options']) == len(s['options'])
            assert len(s.get('colors') or s['options']) == len(s['options'])
    for p in SET.PRESETS.values():
        assert SET.clean(p['values']) == p['values'], p
    # above the recommended range is accepted (user request: more than 50 uridium), clipped at the safety limit
    c = SET.clean({'uridium': 500, 'credits': 1e12, 'npc_damage': 5000, 'max_quests': float('inf'), 'gate_bonus_count': 50,
                  'ship_speed': 0, 'npc_hp': -3, 'on_spot_protection': 900.4, 'drop': float('inf')})
    assert c == {'uridium': 500.0, 'credits': 100000.0, 'npc_damage': 1000.0, 'max_quests': 100, 'gate_bonus_count': 11,
                 'ship_speed': 0.25, 'npc_hp': 0.1, 'on_spot_protection': 900, 'drop': 1000.0}, c
    assert all(SET.BY_KEY[k]['max'] < v for k, v in c.items() if k in ('uridium', 'npc_damage', 'on_spot_protection'))
    # sub-settings: behind their parent, the range, limit, group and application come from it, default x1
    for s in SET.SCHEMA:
        if s.get('parent'):
            u = SET.BY_KEY[s['parent']]
            assert keys.index(s['parent']) < keys.index(s['key']) and s['default'] == 1.0 and s['type'] == 'multiplier', s['key']
            assert [s[k] for k in ('min', 'max', 'cap', 'group', 'apply_mode')] == [u[k] for k in ('min', 'max', 'cap', 'group', 'apply_mode')]
    assert len(SET.SUB) == sum(len(v) for v in SET.SUBS.values()) and SET.clean({'uridium_npc': 1e9}) == {'uridium_npc': 100000.0}
    # price() and version()
    SET.configure(path=SETTINGS)
    set_settings(service_price=2.5)
    v1 = SET.version()
    assert SET.price('service_price', 1000) == 2500 and SET.price('service_price', 0) == 0
    set_settings(service_price=1e6)
    assert SET.price('service_price', 10 ** 9) == SET.I32
    time.sleep(0.02)
    set_settings()
    assert SET.version() == os.stat(SETTINGS).st_mtime_ns and v1 is not None
    SET.configure(path=False)
    assert SET.version() is None
    print('schema: OK (%d settings)' % len(keys))


def main():
    SET.configure(path=SETTINGS)
    set_settings()
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(credits=5000000, uridium=2000000)
    pr.d['ores'] = []
    pr.sync_cargo()
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w, m, g = s.world, s.shop, pr.d['ship']
    try:
        ship(s, w, m, g, sock)
        aliens(w)
        economy(s, w, m, pr)
        rewards(m, pr)
        sub_settings(s, w, m, pr)
        free_shop(m, pr)
        gates(s, pr)
    finally:
        set_settings()
        w.stop()


# ------------------------------------------------------------------ ship
def ship(s, w, m, g, sock):
    base = m.stats()
    assert base['hp_max'] and base['display']
    set_settings(ship_hp=2, ship_shield=3, ship_speed=1.5)
    x = m.stats()
    assert x['hp_max'] == 2 * base['hp_max'] and x['shield_max'] == int(base['shield_max'] * 3)
    assert x['display'] == int(base['display'] * 1.5)
    # while the game is open: the world loop sees that the settings file changed, sends the values
    i = len(sock.msgs)
    assert wait_for(lambda: g.get('hitMax') == x['hp_max'] and g.get('speed') == x['speed']), (g.get('hitMax'), x)
    assert wait_for(lambda: (sock.last(i, 'HitpointInfoCommand') or {}).get('hitpointsMax') == x['hp_max'])
    assert sock.last(i, 'AttributeShipSpeedUpdateCommand')['displaySpeed'] == x['display']
    set_settings()
    assert wait_for(lambda: g.get('hitMax') == base['hp_max'] and g.get('speed') == base['speed'])
    # shield filling (outside combat; 0: does not fill)
    with w.lock:
        old = (g.get('shield', 0), g.get('shieldMax', 0))
        g['shieldMax'], g['shield'] = 100000, 0
        w.last_combat, w.next_shield = 0, 0
        set_settings(shield_regen=0)
        w.shield_tick(time.time())
        assert g['shield'] == 0
        set_settings(shield_regen=2)
        w.shield_tick(time.time())
        assert g['shield'] == 8000, g['shield']                   # 4% x 2 (the game's value: recording and fandom Shield)
        g['shield'], g['shieldMax'] = old
        set_settings()
    # repair robot, hit
    r1 = w.repair_rate()
    set_settings(repair_speed=3)
    assert r1 and abs(w.repair_rate() - 3 * r1) < 1e-6
    set_settings()
    rocket = 'ammunition_rocket_r-310'
    h1 = w.rocket_hit(rocket)
    set_settings(player_hit_chance=0.5)
    assert abs(w.rocket_hit(rocket) - h1 * 0.5) < 1e-9
    set_settings(player_hit_chance=1.5)
    assert w.rocket_hit(rocket) == 1.0                     # R-310 70% x 1.5: at most 100%
    set_settings()
    print('ship: OK')


# ------------------------------------------------------------------ aliens
def aliens(w):
    T = world.CFG['types']
    moving = next(k for k, t in T.items() if t.get('speed', 0) > 100 and t.get('aggressive') and not t.get('friendly'))
    calm = next(k for k, t in T.items() if t.get('speed', 0) > 100 and not t.get('aggressive') and not t.get('friendly'))
    with w.lock:
        a = w.spawn_npc(moving, announce=False)
        b = w.spawn_npc(calm, announce=False)
    v = a.speed()
    set_settings(npc_speed=2)
    assert a.speed() == int(2 * v)
    set_settings(npc_speed=0.1)
    assert a.speed() == max(1, int(0.1 * v))
    set_settings()
    assert a.speed() == v
    assert w.aggressive(a) and not w.aggressive(b)
    set_settings(npc_aggression=1)
    assert w.aggressive(a) and w.aggressive(b)
    set_settings(npc_aggression=2)
    assert not w.aggressive(a) and not w.aggressive(b)
    set_settings()
    # notice distance: an aggressive alien does not notice at 1,500 units (the game's value 1,000), with x2 it does
    plain = next(k for k, t in T.items() if t.get('speed', 0) > 100 and t.get('aggressive') and not t.get('friendly')
                 and 'notice_distance' not in t)
    with w.lock:
        old_hero = w.hero
        hx, hy = next((x, y) for x in range(3000, w.map_w - 3000, 500) for y in range(3000, w.map_h - 3000, 500)
                      if not w.in_peace(x, y) and not w.in_peace(x + 1500, y))
        w.hero = world.Mover(hx, hy)
        far = w.spawn_npc(plain, announce=False)
        far.mover = world.Mover(hx + 1500, hy)
        far.engaged = False
        w.think(far, time.time())
        assert not far.engaged
        set_settings(npc_notice=2)
        w.think(far, time.time())
        assert far.engaged
        set_settings()
        w.hero = old_hero
    # firing range (PR #14): the kind's value x the panel multiplier (laser, rocket, bomb and guards from npc_range)
    base = w.npc_range(a)
    assert base == (a.d.get('range') or world.COMBAT['npc_range'])
    set_settings(npc_range=0.5)
    assert w.npc_range(a) == base * 0.5
    set_settings()
    assert w.npc_range(a) == base
    # at short range (x0.5) an alien between 225-450 does not wait, it approaches where it will be in range
    with w.lock:
        old_hero = w.hero
        w.hero = world.Mover(hx, hy)
        nearby = w.spawn_npc(plain, announce=False)
        nearby.mover = world.Mover(hx + 400, hy)
        nearby.engaged, nearby.next_think = True, 0
        set_settings(npc_range=0.5)
        w.think(nearby, time.time())
        assert math.hypot(nearby.mover.x1 - hx, nearby.mover.y1 - hy) <= w.npc_range(nearby), (nearby.mover.x1 - hx, nearby.mover.y1 - hy)
        set_settings()
        w.hero = old_hero
    print('aliens: OK')


# ------------------------------------------------------------------ economy and progress
def economy(s, w, m, pr):
    p1 = world.ore_prices(0)
    set_settings(ore_price=3)
    assert world.ore_prices(0) == {t: v * 3 for t, v in p1.items()}
    set_settings()
    # booster effect (the upper limit too)
    BOOSTER.add(pr, 'booster_dmg-b01', seconds=3600)
    v1 = BOOSTER.values(pr)['DAMAGE']
    set_settings(booster_power=2)
    assert BOOSTER.values(pr)['DAMAGE'] == 2 * v1
    set_settings(booster_power=0.5)
    assert BOOSTER.values(pr)['DAMAGE'] == v1 * 0.5
    cap = BOOSTER.B['cap']['DAMAGE']
    BOOSTER.B['cap']['DAMAGE'] = v1 / 2                                # the cap scales too
    try:
        set_settings()
        assert BOOSTER.values(pr)['DAMAGE'] == v1 / 2
        set_settings(booster_power=2)
        assert BOOSTER.values(pr)['DAMAGE'] == v1
    finally:
        BOOSTER.B['cap']['DAMAGE'] = cap
    set_settings()
    # drone points
    saved = pr.d.get('drones')
    pr.d['drones'] = [{'lootId': 'drone_flax', 'level': 1, 'points': 0}]
    T = world.CFG['types']
    n = type('N', (), {})()
    order, ship = world.DRONE_POINTS['_ship_order'], pr.ship()['lootId']
    col = order.index(ship) if ship in order else len(order) - 1
    name = next(k for k, v in world.DRONE_POINTS.items() if not k.startswith('_') and 0 < v[col] < 20)
    n.d = {'name': name}
    with w.lock:
        w.drone_points(n)
        p1_ = pr.d['drones'][0]['points']
        set_settings(drone_xp=3)
        w.drone_points(n)
        assert pr.d['drones'][0]['points'] - p1_ == 3 * p1_ and p1_ > 0, (p1_, pr.d['drones'])
    set_settings()
    pr.d['drones'] = saved
    # Skylab: production, storage, fees
    skylab = s.skylab
    key = next(iter(sk_collectors()))
    skylab.module(key)['level'] = max(1, skylab.level(key))
    skylab.module('STORAGE_MODULE')['level'] = max(1, skylab.level('STORAGE_MODULE'))
    pr1, cap1 = skylab.production(key), skylab.capacity(next(iter(sk_ores())))
    set_settings(skylab_production=4, skylab_storage=2.5)
    assert skylab.production(key) == int(pr1 * 4) and skylab.capacity(next(iter(sk_ores()))) == int(cap1 * 2.5)
    set_settings()
    up = next(k for k in sk_modules() if skylab.upgrade_cost(k))
    c1 = skylab.upgrade_cost(up)
    set_settings(service_price=0)
    c0 = skylab.upgrade_cost(up)
    assert c0['credits'] == 0 and c0['uridium'] == 0 and c0.get('source') == c1.get('source')
    set_settings()
    print('economy and progress: OK')


def sk_collectors():
    import skylab as SKY
    return SKY.COLLECTORS


def sk_ores():
    import skylab as SKY
    return SKY.ORES


def sk_modules():
    import skylab as SKY
    return SKY.MODULES


# ------------------------------------------------------------------ rewards
def rewards(m, pr):
    pl = pr.d['pilot']
    u0 = pl['uridium']
    set_settings(uridium=3)
    m.prize('currency_uridium', 100)
    assert pl['uridium'] - u0 == 300
    ammo = 'ammunition_laser_lcb-10'
    a0 = pr.d['ammunition'].get(ammo, 0)
    set_settings(mode_reward=2)
    m.prize(ammo, 100)
    assert pr.d['ammunition'][ammo] - a0 == 200
    u0 = pl['uridium']
    m.prize('currency_uridium', 100)                                     # money is not affected by mode_reward
    assert pl['uridium'] - u0 == 100
    set_settings(mode_reward=0)
    assert m.prize(ammo, 100) == [] and pr.d['ammunition'][ammo] - a0 == 200
    set_settings()
    m.reward(ammo, 10)                                                   # the shop/package path does not scale
    assert pr.d['ammunition'][ammo] - a0 == 210
    print('rewards: OK')


# ------------------------------------------------------------------ sub-settings (by source)
def sub_settings(s, w, m, pr):
    pl = pr.d['pilot']
    set_settings(uridium=2, uridium_npc=3, uridium_gate=5, mode_reward_quest=3)
    assert SET.multiplier('uridium', 'npc') == 6 and SET.multiplier('uridium', 'box') == 2 and SET.multiplier('uridium') == 2
    assert SET.multiplier('uridium', 'none') == 2 and SET.multiplier('ship_hp', 'npc') == 1          # the source has no sub-setting: only the parent
    assert ('Uridium gain › Aliens', 'x3') in SET.summary() and ('Uridium gain', 'x2') in SET.summary()
    # quest, gate, mode reward: prize's source (default mode)
    u0 = pl['uridium']
    m.prize('currency_uridium', 100)
    assert pl['uridium'] - u0 == 200
    u0 = pl['uridium']
    m.prize('currency_uridium', 100, 'gate')
    assert pl['uridium'] - u0 == 1000
    ammo = 'ammunition_laser_lcb-10'
    a0 = pr.d['ammunition'].get(ammo, 0)
    m.prize(ammo, 100, 'quest')
    m.prize(ammo, 100, 'gate')
    assert pr.d['ammunition'][ammo] - a0 == 400
    # alien kills: only the aliens sub-setting; credits do not change
    T = world.CFG['types']
    tip = next(k for k, t in T.items() if t['reward'].get('uridium', 0) > 0 and t['reward'].get('credits', 0) > 0 and not t.get('friendly'))
    with w.lock:
        n = w.spawn_npc(tip, announce=False)
        set_settings()
        o1 = w.kill_reward(n)
        set_settings(uridium_npc=4, credits_box=9)
        o2 = w.kill_reward(n)
        assert o2['uridium'] == 4 * o1['uridium'] and o2['credits'] == o1['credits'] and o2['ep'] == o1['ep'], (o1, o2)
        # the alien's health: gate and mode wave separate
        set_settings(npc_hp_wave=3)
        hp = T[tip]['hp']
        a = w.spawn_npc_at(tip, 1000, 1000)
        b = w.spawn_npc_at(tip, 1000, 1000, wave=True)
        assert a.d['hp'] == hp and b.d['hp'] == 3 * hp, (hp, a.d['hp'], b.d['hp'])
        for x in (n, a, b):
            w.npcs.pop(x.id, None)
    # shop: credit and uridium prices separate
    price = lambda cur: next(l for l in m.catalog if (m.price(l) or ('', 0))[0] == cur and m.price(l)[1] > 0)
    cr, ur = price('credits'), price('uridium')
    set_settings(shop_price=2, shop_price_credits=0.5)
    assert m.buy_price(cr) == ('credits', m.price(cr)[1] * 1.0) and m.buy_price(ur) == ('uridium', m.price(ur)[1] * (2.0 * (1 - m.discount())))
    # service fees: the Skylab sub-setting does not affect the P.E.T.
    skylab = s.skylab
    up = next(k for k in sk_modules() if skylab.upgrade_cost(k))
    set_settings(service_price_pet=0)
    assert skylab.upgrade_cost(up)['uridium'] or skylab.upgrade_cost(up)['credits']
    set_settings(service_price_skylab=0)
    assert skylab.upgrade_cost(up)['uridium'] == 0 and skylab.upgrade_cost(up)['credits'] == 0
    # durations: the sub-setting only in its own source
    set_settings(cooldown=2, cooldown_dispatch=0.5)
    assert SET.duration(100, 'dispatch') == 100 and SET.duration(100, 'assembly') == 200 and SET.duration(100) == 200
    set_settings()
    # infinite technology (PR #14): when enabled it is not spent, the cooldown still works; when off one is used
    import technology as TECH
    leech = 'tech_energy-leech'
    TECH.add(pr, leech, 2 - TECH.count(pr, leech))
    TECH.state(pr).pop(leech, None)
    set_settings(infinite_technology=True)
    assert w.tech.activate(leech) and TECH.count(pr, leech) == 2
    assert not w.tech.activate(leech) and TECH.count(pr, leech) == 2          # duration/cooldown continues
    TECH.state(pr).pop(leech, None)
    set_settings()
    assert w.tech.activate(leech) and TECH.count(pr, leech) == 1
    assert SET.PRESETS['creative']['values']['infinite_technology'] is True
    print('sub-settings: OK')


# ------------------------------------------------------------------ free shop
def client_max(it, bal):
    """The client's quantity limit (UIShopSystem.ReturnAmountNum): price[0] float32 -> Decimal (7 digits), balance / price rounded down, maxAmount."""
    import struct
    from decimal import Decimal
    f = struct.unpack('>f', struct.pack('>f', it['price'][0]))[0]
    d = Decimal('%.7g' % f)
    n = 0 if bal <= 0 or f <= 0 else min(2 ** 31 - 1, int(Decimal(bal) / d))
    if it['maxAmount'] != -1 and n > it['maxAmount']:
        n = it['maxAmount']
    return n, d


def free_shop(m, pr):
    """The panel's shop price 0 ("Creative"): on products with a quantity selector the client opens Buy (when the price was 0 the quantity that could be bought was 0, user
    2026-10-25), the displayed price and amount 0, purchase without money; when the setting is default the list does not change."""
    import shop as SHP
    import pet as PETM
    bal = {'real': pr.d['pilot']['uridium'], 'virtual': pr.d['pilot']['credits']}
    set_settings()
    normal = {(c, it['lootId']): it['price'] for c in m.lists for it in m.shop_list(c)[1]['itemList']}
    assert SHP.FREE_PRICE not in {p[0] for p in normal.values() if p}
    set_settings(shop_price=0)
    n = 0
    for cat in m.lists:
        for it in m.shop_list(cat)[1]['itemList']:
            if not normal.get((cat, it['lootId'])) or it.get('cost') == 'Payment' or it.get('isPaymentItem'):
                continue
            assert it['cost'] in ('0 U.', '0 C.'), (it['lootId'], it['cost'])
            if it.get('amountsSelectable'):
                k, d = client_max(it, bal[it['currency']])
                assert k >= 1 and round(d * k, 2) == 0, (it['lootId'], k, d)
                assert cat != 'ammunition' or it['maxAmount'] == SHP.FREE_COUNT, it['lootId']
                n += 1
            if PETM.level_prices(it['lootId']) and it.get('LevelDataList'):          # level row: the price in the recording did not remain
                assert all(r['price'] == 0 and r['cost'] == '0 U.' for r, u in zip(it['LevelDataList'], PETM.level_prices(it['lootId']))
                           if u), it['lootId']
    assert n > 100, n
    u0, c0 = pr.d['pilot']['uridium'], pr.d['pilot']['credits']
    lf3 = 'equipment_weapon_laser_lf-3'
    k0 = sum(v == lf3 for v in pr.d['items'].values())
    msgs = m.buy(lf3, 5, 'laser', 'laser')
    assert next(f for nm, f in msgs if nm == 'ShopItemBuyCommand')['resultId'] == 1
    assert sum(v == lf3 for v in pr.d['items'].values()) == k0 + 5
    a0 = pr.d['ammunition'].get('ammunition_laser_lcb-10', 0)
    m.buy('ammunition_laser_lcb-10', 10000, 'ammunition', 'ammunition')
    assert pr.d['ammunition']['ammunition_laser_lcb-10'] == a0 + 10000
    assert (pr.d['pilot']['uridium'], pr.d['pilot']['credits']) == (u0, c0)
    set_settings()
    print('free shop: OK (%d products with a quantity selector)' % n)


# ------------------------------------------------------------------ gates
def gates(s, pr):
    k = s.gates
    e1, _ = k.energy_price()
    set_settings(gate_price=0)
    assert k.energy_price()[0] == 0
    set_settings(gate_price=2)
    assert abs(k.energy_price()[0] - 2 * e1) <= 1
    set_settings(wave_wait=0.5)
    assert GALAXY.pace('wave_break_sec') == int(round(GALAXY.K['wave_break_sec'] * 0.5))
    set_settings(wave_wait=0)
    assert GALAXY.pace('intro_wait_sec') == 0
    set_settings()
    assert GALAXY.pace('wave_break_sec') == GALAXY.K['wave_break_sec']
    # gate health and health price: when Alpha is built and prepared
    G = k.gate('alpha')
    G['parts'] = list(range(1, GALAXY.GATES['alpha']['part'] + 1))
    set_settings(gate_lives=3, gate_price=0.5)
    k.setup({'gateId': GALAXY.GATES['alpha']['uid']})
    assert G['ready'] and G['hp'] == 3 * GALAXY.GATES['alpha']['hp'], G
    assert k.life_price('alpha') == int(round(GALAXY.K['life_prices'][0] * 0.5))
    # health is not spent
    sent = []
    run = GALAXY.Run.__new__(GALAXY.Run)
    run.phase, run.k, run.key, run.g = 'fight', k, 'alpha', GALAXY.GATES['alpha']
    run.w = type('W', (), {'send': lambda self, msgs: sent.extend(msgs), 'log': lambda self, *a: None})()
    set_settings(infinite_lives=True)
    left = run.on_death()
    assert G['hp'] == 3 * GALAXY.GATES['alpha']['hp'] and left == G['hp']
    set_settings()
    run.on_death()
    assert G['hp'] == 3 * GALAXY.GATES['alpha']['hp'] - 1
    # duplicate part: 100% turns into a missing one (no duplicate comes from an unbuilt gate). Alpha/Beta/Gamma shared wheel: the part falls to one of the three,
    # the one that falls to the ready (on the map) Alpha becomes the next gate's part (report 2026-10-27)
    B, C = k.gate('beta'), k.gate('gamma')
    B['parts'] = [1]
    c0 = len(C['parts'])
    set_settings(duplicate_to_missing=100, gate_part=1000)
    k.d['energy'] = 10
    out = dict(k.spin({'gateId': GALAXY.GATES['beta']['uid'], 'spinAmount': 10}))['GalaxyGateBuilderMultiEnergyCommand']
    parts = [it for it in out['items'] if it['type'] == GALAXY.PART]
    to = lambda key: [it for it in parts if it['gate_id'] == GALAXY.GATES[key]['uid']]
    assert out['errorCode'] == 0 and parts and not any(it['duplicate'] for it in to('beta') + to('gamma')), out['items']
    assert G['ready'] and not any(it['duplicate'] for it in to('alpha')) and len(G.get('next', [])) == len(to('alpha'))
    assert len(B['parts']) == 1 + len(to('beta')) and len(C['parts']) == c0 + len(to('gamma'))
    set_settings()
    # event gate entry limits (cooldown time)
    import event_gate as EKP
    extra = s.event_gates
    key = 'vortex'                                                      # Halloween's gate: 12 hours cooldown
    ev = {EKP.GATES[key]['event']: 'on'}
    extra.gate(key).update(ready=False, last_end=time.time())
    set_settings(events=ev)
    assert extra.allowed(key) == (False, extra.allowed(key)[1]) and extra.allowed(key)[1].startswith('cooldown'), extra.allowed(key)
    set_settings(no_entry_limit=True, events=ev)
    assert extra.allowed(key)[0], extra.allowed(key)
    set_settings()
    print('gates: OK')


if __name__ == '__main__':
    schema()
    main()
    print('OK: game settings (schema and limits, ship, aliens, economy and progress, rewards, sub-settings, gates)')
