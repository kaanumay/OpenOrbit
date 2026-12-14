"""Reports G (2026-10-28) - reports from four players and developer notes:
- Hellstorm reload: the icon and dot colour are those of the loaded rocket (counterStyle); the GalaxyTrek FTL package updates the open window's counter;
- Dispatch: the Gate tab lists every gate, rejects a gate that is not set up / not completed;
- 4-5 wormhole: fixed in the middle of the white hole, to a random map or by chance to Cubikon Graveyard;
- the target lock does not drop when moving away, another target cuts the attack; no DMZ text while someone attacks in the DMZ; passive aliens follow;
- EMP-01: drops the lock at any distance, not usable in a safe zone; the radiation damage number (AttackHitCommand RADIATION);
- hangar: every ship stays where it was left, on activation it comes there; the teleport window is the ship's map; the P.E.T. launches passive;
- Protegits return to Cubikon when the attack is dropped; no attack on a cloaked player after a kamikaze; Battleray rage (RSB-75);
- Echoes: the Command Hall portals are close, the level 45 boss is strong, obstacle and ambush in DSE 3;
- Season Pass / Battle Pass specific to the record (duration, day 1, progress order); overlapping events; record-specific game settings.
Evidence and decisions: bildirimler/2026-10-28/RAPOR.md (archived: belgeler/arsiv/OZET.md).

Usage: python -I test_reports_20261028.py
"""
import math, os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import test_pve_events as T   # common layout: new_profile, world, shop
import world                      # noqa: E402
import settings as SET                 # noqa: E402
import dispatch as DSP            # noqa: E402
import echoes as EC               # noqa: E402
import galaxy_trek as GTR         # noqa: E402
import map_links as H                # noqa: E402
import map_layout as ML        # noqa: E402
import galaxy_gates as GALAXY               # noqa: E402
import alien as ALN               # noqa: E402
import battle_pass as BPS        # noqa: E402
import combat_items as CIT           # noqa: E402
import season as SZN               # noqa: E402
import event_calendar as CAL               # noqa: E402


def names(msgs):
    return [n for n, f in msgs]


def hellstorm_and_ftl():
    pr = T.new_profile('bg_hst')
    pr.d.setdefault('equipment', {})['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    for ammo, color in (('ammunition_rocketlauncher_eco-10', 4), ('ammunition_rocketlauncher_hstrm-01', 3),
                        ('ammunition_rocketlauncher_ubr-100', 1)):
        pr.d['launcher_loaded'] = [ammo, 3]
        st = CIT.menu_status(pr, CIT.S['launcher']['menu'], {})
        assert st['iconLootId'] == ammo and st['counterStyle'] == color and st['counterValue'] == 3, st
    m = T.shop(pr)
    g = GTR.GalaxyTrek(pr, m, lambda s: None)
    assert g.bought in m.on_bought
    got = g.bought('package_event-deal-ftl-xxl', 1)
    assert names(got) == ['UpdateSpaceSearchKeyCommand'] and g.bought('ammunition_laser_lcb-10', 1) == []
    print('Hellstorm colour, FTL counter: ok')


def dispatch_gates():
    pr = T.new_profile('bg_dsp')
    d = DSP.Dispatch(pr, GALAXY.Gates(pr, lambda s: None), lambda s: None)
    d.m = T.shop(pr)
    lst = d.gate_list()[0][1]['gateList']
    assert len(lst) == len(d.gate_keys()) > 5 and all(x['status'] == DSP.AVAILABLE for x in lst)     # the tab is not empty (img3)
    out = d.send_gate({'gateId': lst[0]['gateId']})
    assert out == [('DispatchMessageCommand', {'messageType': DSP.ERROR_NO_GATE})], out              # a gate that is not set up
    print('Dispatch gate tab: ok')


def wormhole():
    pr = T.new_profile('bg_wh', map_id=29)
    w, sent = T.world(pr, 29)
    try:
        w.move_wormhole(time.time())
        g = w.wormhole[0]
        assert (g['x'], g['y']) == (15600, 14100) and g['hidden'] and w.wormhole[1] == float('inf')      # fixed in the middle of the white hole
        random.seed(3)
        dest = [w.wormhole_dest() for _ in range(1000)]
        share = dest.count(42) / len(dest)
        assert 0.15 < share < 0.25, share
        assert all(d == 42 or (d in H.NAMES and d not in H.SPECIAL and d != 29) for d in dest)
    finally:
        w.stop()
    print('4-5 wormhole: ok')


def combat():
    pr = T.new_profile('bg_combat', map_id=5)
    w, sent = T.world(pr, 5)
    try:
        hx, hy = w.hero_pos()
        with w.lock:
            # the target lock does not drop when moving away
            n = w.spawn_npc_at('84', hx + 300, hy)
            w.visible.add(n.id)
            w.target = n.id
            n.mover = world.Mover(hx + 5000, hy)
            assert w.in_view(n, time.time())
            # choosing another target cuts the attack
            n2 = w.spawn_npc_at('84', hx + 400, hy)
            w.attacking = True
            w.select({'targetId': n2.id})
            assert not w.attacking and w.target == n2.id
            # EMP: the lock of a far attacking alien drops; not usable in a safe zone
            far = w.spawn_npc_at('84', hx + 4000, hy)
            far.engaged = True
            emp = CIT.S['emp']['menu']
            pr.add_ammo(emp, 2 - pr.ammo(emp))
            w.items.ready = lambda *a: True
            g = next(g for g in w.gates if not g.get('hidden'))
            w.hero = world.Mover(g['x'], g['y'])
            assert w.in_pvp_peace(g['x'], g['y'])
            w.items.emp(time.time())
            assert far.engaged and pr.ammo(emp) == 2                               # not used at the portal
            x, y = next((x, y) for x in range(2000, 20000, 500) for y in range(2000, 12000, 500) if not w.in_pvp_peace(x, y))
            w.hero = world.Mover(x, y)
            far.mover = world.Mover(x + 6000, y)
            w.items.emp(time.time())
            assert not far.engaged and far.blocked > time.time() and pr.ammo(emp) == 1      # the far one also loses its lock
        # radiation: damage number (official recording: AttackHitCommand attackType 3, attacker 0)
        pr.set_hull(hp=pr.d['ship']['hitMax'])
        w.hero = world.Mover(-500, -500)
        now = time.time()
        w.radiation_tick(now)
        i = len(sent)
        w.radiation_tick(now + 1.01)
        hit = [f for n_, f in sent[i:] if n_ == 'AttackHitCommand']
        assert hit and hit[0]['attackType']['attackTypeValue'] == 3 and hit[0]['attackerId'] == 0 and hit[0]['damage'] > 0, sent[i:]
    finally:
        w.stop()
    print('target lock, EMP-01, radiation: ok')


def aliens():
    Y = ALN.ABILITIES
    assert Y[62]['anger']['laser_color'] == 6 and 'anger' in Y[121]                # Battleray, Deadly Battleray get angry
    pr = T.new_profile('bg_uz', map_id=5)
    w, sent = T.world(pr, 5)
    try:
        hx, hy = w.hero_pos()
        with w.lock:
            # a cloaked player's hit does not make the alien attack (kamikaze damage)
            n = w.spawn_npc_at('84', hx + 300, hy)
            w.hidden = lambda now=None: True
            w.hit_npc(n.id, 10, 1, attacker=w.hid)
            assert not n.engaged
    finally:
        w.stop()
    print('Battleray rage, cloaking: ok')


def hangar():
    pr = T.new_profile('bg_hangar', map_id=5)
    m = T.shop(pr)
    a, b = pr.d['active_ship'], str(pr.add_ship('ship_phoenix'))
    pr.d['ships'][b]['position'] = {'mapId': 13, 'x': 1000, 'y': 2000}
    pr.d['position'].update(mapId=5, x=3000, y=4000)
    _, ok = m.activate({'shipId': b}, in_station=True, travel=True)
    assert ok and pr.d['position']['mapId'] == 13 and (pr.d['position']['x'], pr.d['position']['y']) == (1000, 2000)
    assert pr.d['ships'][a]['position'] == {'mapId': 5, 'x': 3000, 'y': 4000}            # the old ship is where it was left
    _, ok = m.activate({'shipId': a}, in_station=True)                                  # teleport: the ship comes to the pilot
    assert ok and pr.d['position']['mapId'] == 13 and pr.d['ships'][b]['position']['mapId'] == 13
    print('hangar positions: ok')


def echoes():
    pts = (EC.HALL_START, EC.HALL_SHIPS, EC.HALL_EXIT)                       # img1: start on the left, ship in the middle, exit on the right; close
    assert pts[0][0] < pts[1][0] < pts[2][0] and max(math.dist(p, q) for p in pts for q in pts) < 1600
    pr = T.new_profile('bg_ec')
    w, sent = T.world(pr, EC.D['hall'])
    try:
        ec = EC.Echoes(pr, T.shop(pr), lambda s: None)
        for g in ec.portals(EC.D['hall']):
            w.add_gate(g)
        ec.attach(w)
        made = [f['gateId'] for n_, f in sent if n_ == 'JumpgateCreateCommand']
        hangar = [f for n_, f in sent if n_ == 'AssetCreateCommand' and f['assetId'] == EC.HANGAR_ID]
        assert EC.PORTAL + 2 not in made and EC.PORTAL + 1 in made                # ship selection is not a portal: the EXPEDITION_HOME building
        assert hangar and hangar[0]['type']['typeValue'] == 74 and (hangar[0]['posX'], hangar[0]['posY']) == EC.HALL_SHIPS
        got = [(g['x'], g['y']) for g in w.gates if g['gateId'] in (EC.PORTAL + 1, EC.PORTAL + 2, EC.PORTAL + 3)]
        assert got == list(pts), got                                          # they stay side by side (fit_gate does not shift)
    finally:
        w.stop()
    assert EC.LEVELS[45]['hp'] > 1                                           # Emperor Sibelon: more health
    d = ML.of(476)
    assert ML.blocked(476, 10000, 6000) and not ML.blocked(476, *H.center(476)) and len(d['ambush']['waypoints']) == 2
    assert H.arrival(473, 476) == tuple(d['center'])
    print('Echoes: ok')


def tickets_and_conflict():
    # Season Pass: in the record from day 1, the newest season; the first season in the progressive one
    pr = T.new_profile('bg_sp')
    s = SZN.Season(pr, lambda x: None)
    s.m = T.shop(pr)
    t0 = time.time()
    s.ensure(t0)
    assert pr.d['season']['period'] == SZN.seasons()[-1] and abs(pr.d['season']['start'] - t0) < 1
    pr2 = T.new_profile('bg_sp2')
    pr2.d['progressive'] = True
    s2 = SZN.Season(pr2, lambda x: None)
    s2.m = T.shop(pr2)
    s2.ensure(t0)
    assert pr2.d['season']['period'] == SZN.seasons()[0]
    # overlapping events: one of those with Battle Pass
    assert 'hitac' in CAL.CONFLICTS['halloween'] and 'prometheus' in CAL.CONFLICTS['pre_prometheus']
    path = os.path.join(tempfile.mkdtemp(), 'settings.json')
    SET.write(path, {'events': {'halloween': 'on', 'hitac': 'on'}})
    SET.configure(path=path)
    CAL.configure(['x'])
    try:
        on = CAL.active()
        assert len(on & {'halloween', 'hitac'}) == 1 and CAL.is_active('halloween') != CAL.is_active('hitac'), on
        # Battle Pass: the record's pass keeps the event going from day 1 for the duration
        SET.write(path, {'events': {'halloween': 'on'}})
        SET.configure(path=path)
        pr3 = T.new_profile('bg_bp')
        b = BPS.BattlePass(pr3, lambda x: None)
        now = time.time()
        assert b.ensure(now) and pr3.d['battle_pass']['start'] == now and CAL.PASS_RUNS['halloween'] == (now, now + BPS.duration())
        assert not CAL._pass_run('halloween', now - 1)                          # does not keep it going before the pass starts
    finally:
        SET.configure(path=False)
        CAL.PASS_RUNS.clear()
    print('Season Pass, Battle Pass, overlaps: ok')


def record_specific_settings():
    sys.path.insert(0, os.path.join(HERE, '..', 'panel'))
    import saves as SAV
    root = tempfile.mkdtemp()
    k = SAV.Saves({}, root=os.path.join(root, 'slots'), trash=os.path.join(root, 'trash'), legacy=os.path.join(root, 'missing.json'))
    for s in ('a', 'b'):
        os.makedirs(os.path.join(k.root, s))
        open(k.profile(s), 'w').write('{}')
    pa = k.settings('a')
    assert os.path.isfile(pa) and os.path.dirname(pa) == k.dir('a')
    import settings as SET
    SET.write(pa, {'season_duration': 30, 'events': {'halloween': 'on'}})
    k.copy_settings('a', 'b')
    assert SET.read(k.settings('b'))['season_duration'] == 30 and SET.read(k.settings('b'))['events'] == {'halloween': 'on'}
    print('record-specific settings: ok')


if __name__ == '__main__':
    hellstorm_and_ftl()
    dispatch_gates()
    wormhole()
    combat()
    aliens()
    hangar()
    echoes()
    tickets_and_conflict()
    record_specific_settings()
    print('ALL OK')
