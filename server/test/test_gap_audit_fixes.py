"""Test of the gap audit fixes (no client):
- world: Boss/Uber/Cubikon/Behemoth respawn times, the range of a stationary alien, cargo in 1-BL (the X-1 penalty only in X-1),
  the Galaxy Gate portal is not a safe zone, nano hull damage, SAB-50 shield gain, target-specific ammunition (SBL-100 x8 on Sibelon),
  LF-3 alien bonus, 4-X rich bonus box, 5-X level 12 and company-specific portals, the level-up command;
- shop: items it cannot give are not in the list, log disk purchase, an owned ship is skipped in a package, a P.E.T.-only item is not fitted to the ship,
  ship design reward (kept if there is no ship, given when it arrives), ore reward at the cargo limit, resources kept in the inventory, design
  ship bonus (G-Enforcer), Leonov's X-1..X-4 bonus;
- progress: the Ship Hull II prerequisite (2 in Ship Hull I), the "laser show" and starting quests achievement, storing gate loot with its lootId
  (an old profile is migrated).
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_gap_audit_fixes.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_audit_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
import map_links as H            # noqa: E402
import shop as SHP           # noqa: E402
import skill_tree as SKL          # noqa: E402
import achievement as BS          # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def map_id(name):
    return next(k for k, v in H.NAMES.items() if v == name)


def world_checks(seed):
    pr = Profile(seed, os.path.join(TMP, 'world.json'))
    sent = []
    send = lambda msgs: sent.extend((n, P.decode_message(P.encode_message(n, f))[2]) for n, f in msgs)
    w = world.World(pr, send, lambda s: None, 5, None)
    npc = lambda key: world.NPC(9000 + len(sent), key, 5000, 5000)
    T = world.CFG['types']
    # respawn and range
    boss = next(k for k, v in T.items() if v['name'].startswith('..::{'))
    uber = next(k for k, v in T.items() if 'Uber' in v['name'])
    assert w.respawn_range(npc(boss)) == [90, 180] and w.respawn_range(npc(uber)) == [180, 360]
    assert w.respawn_range(npc('80')) == [120, 180] and w.respawn_range(npc('225')) == [900, 960]    # Behemoth 15-16 dk (fandom; c57e0af5)
    assert w.respawn_range(npc('84')) == world.COMBAT['respawn_sec']
    assert w.npc_range(npc('225')) == 1000 and w.npc_range(npc('84')) == world.COMBAT['npc_range'] and T['221']['speed'] == 0
    # X-1 cargo penalty only in X-1 (even though 1-BL ends with "-1")
    pr.d['pilot']['level'] = 20
    st = next(k for k, v in T.items() if v.get('cargo'))
    full = world.World(pr, send, lambda s: None, 6, None).cargo_of(npc(st))          # 2-2: no penalty
    assert full and world.World(pr, send, lambda s: None, 1, None).cargo_of(npc(st)) == {}
    assert world.World(pr, send, lambda s: None, 306, None).cargo_of(npc(st)) == full
    # the Galaxy Gate portal is not a safe zone
    w.gates = [dict(gateId=1, x=3000, y=3000, target=6), dict(gateId=2, x=9000, y=3000, target=51, gate='alpha')]
    assert w.near_gate_peace(3100, 3000) and not w.near_gate_peace(9100, 3000)
    # nano hull: after the shield, before the hull; the hit is forced
    g = pr.d['ship']
    pr.set_hull(hp=g['hitMax'], shield=0)
    g.update(nanoHull=50000, maxNanoHull=100000)
    old = dict(world.COMBAT)
    world.COMBAT['npc_hit_chance'] = 2
    try:
        n = npc('72')
        w.npc_shoot(n, time.time())
        w.npc_hit_flush(n)                       # the hit's damage goes on the per-second tick (npc_hit_tick)
        hit = next(f for nm, f in reversed(sent) if nm == 'AttackHitCommand')
        assert g['hitPoints'] == g['hitMax'] and g['nanoHull'] == 50000 - hit['damage'] and hit['victimNanoHull'] == g['nanoHull'], hit
        # SAB-50: from the target's shield into the player's shield
        world.COMBAT['laser_hit_chance'] = 2
        g['shieldMax'] = 100000
        pr.set_hull(shield=0)
        n = npc('72')
        w.npcs[n.id] = n
        w.target, w.attacking = n.id, True
        w.hero = world.Mover(n.mover.x0 + 100, n.mover.y0)
        pr.d['ammunition']['ammunition_laser_sab-50'] = 100
        pr.d['selected']['laser'] = 'ammunition_laser_sab-50'
        sh0 = n.shield
        w.hero_laser(time.time())
        assert sh0 - n.shield > 0 and g['shield'] == sh0 - n.shield, (sh0, n.shield, g['shield'])
    finally:
        world.COMBAT.clear()
        world.COMBAT.update(old)
    # target-specific ammunition and the LF-3 bonus (randomness fixed)
    rnd = world.ITEMS['damage_random']
    world.ITEMS['damage_random'] = [1.0, 1.0]
    try:
        sib = next(k for k, v in T.items() if v['name'] == '-=[ Sibelon ]=-')
        sibit = next(k for k, v in T.items() if 'Sibelonit' in v['name'])
        d_sib = w.laser_damage('ammunition_laser_sbl-100', npc(sib))[0]
        assert d_sib == w.laser_damage('ammunition_laser_sbl-100', npc(sibit))[0]           # x8 on Sibelonit too (client data; E5)
        w.lasers = lambda: ['equipment_weapon_laser_lf-3']
        lf3 = world.ITEMS['lasers']['equipment_weapon_laser_lf-3']
        assert w.laser_damage('ammunition_laser_lcb-10')[0] == lf3['damage']                   # without a target: no flat extra
        assert w.laser_damage('ammunition_laser_lcb-10', npc(sib))[0] == lf3['damage'] + lf3['alien_extra'] == lf3['damage'] + 15   # forum: +15 on an alien
    finally:
        world.ITEMS['damage_random'] = rnd
    # 4-X box
    w4 = world.World(pr, send, lambda s: None, map_id('4-1'), None)
    w4.spawn_bonus_box()
    assert list(w4.boxes.values())[-1]['contents'] in world.CFG['bonus_box_4x']
    # 5-X: level 12, each company sees its own portal
    assert all(H.level_required(map_id(nm), 1) == 12 for nm in ('5-1', '5-2', '5-3'))
    m52 = map_id('5-2')
    H.PLAYER_FACTION = 2
    eic = [g_['gateId'] for g_ in H.gates(m52)]
    H.PLAYER_FACTION = 1
    mmo = [g_['gateId'] for g_ in H.gates(m52)]
    H.PLAYER_FACTION = None
    assert eic[0] != mmo[0] and sorted(eic) == sorted(mmo)     # its own portal first; the others are hidden but skipped (map_links.gates, player report 2026-10-27)
    # level up
    msgs = w.reward_msgs(dict(ep=1, honor=0, credits=0, uridium=0, level=7, leveled_up=True), ep=1)
    assert ('LevelUpCommand', {'uid': w.hid, 'newLevel': 7}) in msgs


def session_checks(seed):
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=18500, y=2000)
    pr.d['pilot'].update(credits=10 ** 8, uridium=10 ** 7)
    pr.d['gates'] = {'energy': 0, 'multiplier': 0, 'spin': 1, 'log_disk': 0, 'voucher': 0, 'gates': {}, 'booty': {'abr': 5}}
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    m = s.shop
    try:
        # the old profile's gate loot was moved to storage with its lootId
        s.gates.d
        assert 'booty' not in pr.d['gates'] and pr.d['other_items']['resource_collectable_axion-beam-regulator'] == 5
        assert any(it['lootId'] == 'resource_collectable_axion-beam-regulator' for it in m.inventory_items())
        # shop: an item it cannot give is not in the list
        for cat in ('extras', 'customization', 'special'):
            lst = m.shop_list(cat)
            if lst:
                assert all(m.contents(it['lootId'], 1) is not None for it in lst[1]['itemList']), cat
        # log disk
        u0, ld0 = pr.d['pilot']['uridium'], s.gates.d['log_disk']
        m.buy('resource_logfile', 10)
        assert s.gates.d['log_disk'] == ld0 + 10 and pr.d['pilot']['uridium'] < u0
        # up to 10,000 log disks in one purchase (the client cuts the amount to maxAmount, 200 in the recording); other extras keep their limit
        rows = {it['lootId']: it for it in m.shop_list('extras')[1]['itemList']}
        assert rows['resource_logfile']['maxAmount'] == 10000 and rows['equipment_extra_cpu_ajp-01']['maxAmount'] == 200
        pr.d['pilot']['uridium'], price = 5000000, m.buy_price('resource_logfile')[1]
        req('ShopItemBuyRequest', lootId='resource_logfile', category='extras', level='1', buyCategory='special', amount=10000,
            action='purchase', petName='')
        assert s.gates.d['log_disk'] == ld0 + 10010 and pr.d['pilot']['uridium'] == 5000000 - round(price * 10000)
        pr.d['pilot']['uridium'] = u0
        # package: an owned ship is skipped
        m.buy('ship_yamato', 1)
        n_ships = len(pr.d['ships'])
        m.buy('package_s-os-01', 1)
        owned = [x['lootId'] for x in pr.d['ships'].values()]
        assert len(pr.d['ships']) == n_ships + 1 and owned.count('ship_yamato') == 1 and 'ship_defcom' in owned
        # a P.E.T.-only laser is not fitted to the ship automatically
        lasers0 = list(pr.config().get('laser', []))
        m.reward('equipment_weapon_laser_lf-p01', 1)
        assert pr.config().get('laser', []) == lasers0
        # ship design reward: kept if there is no ship, given when the ship arrives
        design = 'ship_goliath_design_amber'
        assert not any(x['lootId'] == 'ship_goliath' for x in pr.d['ships'].values())
        m.reward(design, 1)
        assert pr.d['other_items'][design] == 1
        m.reward('ship_goliath', 1)
        gol = next(x for x in pr.d['ships'].values() if x['lootId'] == 'ship_goliath')
        assert design in gol.get('designs', []) and design not in pr.d['other_items']
        # ore reward exceeds the cargo limit (official Skylab FAQ; Assembly's 5,000 Seprom used to disappear)
        free, sep = pr.cargo_free(), pr.ore_count(7)
        m.reward('resource_ore_seprom', free + 500)
        assert pr.cargo_free() == 0 and pr.ore_count(7) == sep + free + 500 and pr.cargo_used() == pr.d['ship']['cargoSpaceMax'] + 500
        # design ship bonus and Leonov
        sid = pr.add_ship('ship_g-enforcer')
        with pr.lock:
            pr.d['active_ship'] = sid
        assert pr.ship_mods() == {'laser': 0.05, 'rocket': 0.05}
        sid = pr.add_ship('ship_leonov')
        with pr.lock:
            pr.d['active_ship'] = sid
        pr.d['position']['mapId'] = 5
        assert pr.ship_mods()['hp_flat'] == 96000
        pr.d['position']['mapId'] = map_id('2-5')
        assert pr.ship_mods() == {}
        pr.d['position']['mapId'] = 5
        # skill tree: 2 points in Ship Hull I for Ship Hull II
        st = SKL.state(pr)
        st['level'].update({'22a': 1, '23a': 1, '18a': 1})
        assert not SKL.requirements_met(pr, '18b')
        st['level']['18a'] = 2
        assert SKL.requirements_met(pr, '18b')
        # achievements: laser show (6 base ammunition types within 60 s), starting quests
        pr.ach('laser_types', items=[1, 2, 3])
        assert s.achievement.level('achievement_misc_lasershow') == 0
        pr.ach('laser_types', items=[1, 2, 3, 4, 5, 6])
        assert s.achievement.level('achievement_misc_lasershow') == 1
        pr.ach('tutorial')
        assert s.achievement.level('achievement_tutorial-finished') == 1
        assert 'achievement_misc_lasershow' in BS.BY_KIND['laser_types']
    finally:
        if s.world:
            s.world.stop()
    return len(sock.msgs)


def main():
    seed = game.TEMPLATE.entry.get('seed')
    world_checks(seed)
    n = session_checks(seed)
    print('OK: respawn, stationary alien range, X-1/1-BL cargo, gate portal, nano hull, SAB-50, target multiplier, LF-3, 4-X box, '
          '5-X rules, level up; shop filter, log disk, package, P.E.T. item, design reward, ore limit, ship bonuses; '
          'Ship Hull II, achievements, gate loot (%d messages)' % n)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
