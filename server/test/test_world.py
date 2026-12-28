"""World simulation test (without a client): spawning, selecting, laser, death, reward, box collection, rocket.
Every message sent is passed through protocol.encode_message (a message that cannot be encoded = an error).

Usage: python -I test_world.py
"""
import os, sys, json, math, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
import protocol as P          # noqa: E402
from player_profile import Profile     # noqa: E402
import world                  # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)

SENT = []
LOCK = threading.Lock()


def fake_send(msgs):
    with LOCK:
        for n, f in msgs:
            raw = P.encode_message(n, f)
            mid, name, back, left, err = P.decode_message(raw)
            assert name == n and not left and not err, (n, left, err)
            SENT.append((time.time(), n, back))


def names_since(i):
    with LOCK:
        return [n for t, n, f in SENT[i:]]


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def main():
    # fast test values
    world.COMBAT.update(laser_interval_sec=0.1, laser_hit_chance=1.0, box_delay_sec=0.2, npc_hit_chance=1.0, rocket_hit_chance=1.0)
    for r in world.ITEMS['rockets'].values():
        r.pop('hit', None)                  # the rockets' own hit too (R-310 70%): all base 1.0
    gp = (__import__('paths').template('login.json') or '')
    entry = json.load(open(gp, encoding='utf8')) if os.path.exists(gp) else {}
    seed = entry.get('seed')
    path = os.path.join(tempfile.gettempdir(), 'do_test_dunya_profil.json')
    if os.path.exists(path):
        os.remove(path)
    pr = Profile(seed, path)
    pr.d['position'].update(mapId=5, x=10000, y=6000)
    # the shortcut menu template (cache for the ammunition counters) - filled with the ready bundle in a session
    menu = next((m for m in entry.get('ready', []) if m['_m'] == 'MenuInitializationCommand'), None)
    if menu:
        pr.patch_template('MenuInitializationCommand', menu)

    # equipment damage: 1x LF-1 (65) + LCB-10 (x1) -> 49..65 (recording: 50-64)
    w0 = world.World(pr, lambda m: None, lambda s: None, 5, None)
    # the portals added later are inside the map and not overlapping (live test H46: the event portal on 2-1 at x=21,681, y=-1,806)
    w0.add_gate(dict(gateId=999001, x=21681, y=1195, target=450, designId=235))
    w0.add_gate(dict(gateId=999002, x=21445, y=900, target=432, designId=83))
    w0.add_gate(dict(gateId=999003, x=17771, y=-1806, target=0, designId=306))
    gs = {g['gateId']: g for g in w0.gates}
    assert all(800 <= gs[i]['x'] <= w0.map_w - 800 and 800 <= gs[i]['y'] <= w0.map_h - 800 for i in (999001, 999002, 999003)), gs
    assert math.hypot(gs[999001]['x'] - gs[999002]['x'], gs[999001]['y'] - gs[999002]['y']) >= 700
    dmgs = [w0.laser_damage('ammunition_laser_lcb-10')[0] for _ in range(300)]
    assert pr.d['equipment']['laser'] == ['equipment_weapon_laser_lf-1'] and 49 <= min(dmgs) and max(dmgs) <= 65, (min(dmgs), max(dmgs))
    assert all(60 * 3 * 0.75 <= w0.laser_damage('ammunition_laser_mcb-50')[0] <= 195 for _ in range(50))
    assert w0.laser_damage('ammunition_laser_sab-50')[0] == 0 and w0.laser_damage('ammunition_laser_sab-50')[1] > 0
    # laser appearance (AttackLaserRunCommand.laserColor = the client's laser kind): x1 red, blue if all the ship's laser slots are
    # LF-3 and above (mixed too); x2 blue, x3 green, x4 white, SAB blue absorber, RSB "pommes" with every set
    cap = world.ITEMS['ships'][pr.ship()['lootId']]['laser']
    lf = lambda name, n: ['equipment_weapon_laser_' + name] * n

    def color(lasers, ammo):
        pr.d['equipment']['laser'] = lasers
        return w0.laser_color('ammunition_laser_' + ammo)
    assert [color(lf('lf-4', cap), a) for a in ('lcb-10', 'mcb-25', 'mcb-50', 'ucb-100')] == [1, 1, 2, 3]
    assert [color(lf('lf-3', cap), a) for a in ('lcb-10', 'mcb-25', 'mcb-50', 'ucb-100', 'rsb-75', 'sab-50')] == [1, 1, 2, 3, 6, 4]
    assert [color(lf('lf-1', 1), a) for a in ('lcb-10', 'mcb-25', 'mcb-50', 'ucb-100')] == [0, 1, 2, 3]      # any laser: MCB-25 blue, MCB-50 green
    if cap > 1:
        assert color(lf('lf-3', cap - 1) + lf('lf-4', 1), 'lcb-10') == 1              # adding LF-4 to the LF-3 set stays blue
        assert color(lf('pr-l', cap - 1) + lf('lf-5', 1), 'lcb-10') == 1
    assert color(lf('lf-3', cap - 1) + lf('sll-03', 1), 'lcb-10') == 0                # SLL below LF-3: red
    assert color(lf('lf-3', cap - 1) + lf('lf-2', 1), 'lcb-10') == 0                  # one slot another laser: red
    if cap > 1:
        assert color(lf('lf-3', cap - 1), 'lcb-10') == 0                                  # with an empty slot it does not count as a set
    pr.d['equipment']['laser'] = lf('lf-1', 1)
    # on X-1 at a high level the NPC cargo decreases (fandom Hall of Fame: L7 50%, L8 25%, L9 13%, L10+ none); not on X-2
    st = w0.spawn_npc('84', announce=False)
    lv0 = pr.d['pilot'].get('level', 1)
    full = dict(st.d['cargo'])
    cargo = {}
    for lv in (1, 7, 8, 10):
        pr.d['pilot']['level'] = lv
        cargo[lv] = w0.cargo_of(st)
    w6 = world.World(pr, lambda m: None, lambda s: None, 6, None)
    assert cargo[1] == full and cargo[7] == {k: v // 2 for k, v in full.items()} and cargo[10] == {}, cargo
    assert sum(cargo[8].values()) < sum(cargo[7].values()) and w6.cargo_of(st) == full
    pr.d['pilot']['level'] = lv0
    # the on-screen rows of a kill reward: consecutive kills are collected into a single report (player report 2026-11-04: in the real game two
    # Streuner "2 Uridium"); NOTICE_GAP_SEC after the first kill, a single row per kind (2026-10-25: so they do not overlap on screen)
    notes = []
    w4 = world.World(pr, notes.extend, lambda s: None, 5, None)
    kill = lambda k: [world.legacy('0|LM|ST|EP|%d|%d|3' % (k, 1000 + k)), ('LevelUpCommand', {'uid': 1, 'newLevel': 3}),
                      world.legacy('0|LM|ST|CRE|%d|%d' % (1000 * k, 5000 + k))]
    lm = lambda msgs: [f['message'] for n2, f in msgs if n2 == 'LegacyModule' and f['message'].startswith('0|LM|ST|')]
    t0 = len(w4.timers)
    t_k = time.time()                                                    # under load the next steps can be delayed: measure by the call moment
    out = w4.kill_notice(kill(1))
    assert not lm(out) and [n2 for n2, f in out] == ['LevelUpCommand'] and len(w4.timers) == t0 + 1
    for k in (2, 3):
        out = w4.kill_notice(kill(k))
        assert not lm(out) and [n2 for n2, f in out] == ['LevelUpCommand'] and len(w4.timers) == t0 + 1    # a single pending display
    when, fn = w4.timers.pop()
    assert world.NOTICE_GAP_SEC - 0.05 <= when - t_k <= world.NOTICE_GAP_SEC + 0.3
    fn()
    fake_send(notes)                                                     # encoded with the client's protocol
    assert lm(notes) == ['0|LM|ST|EP|6|1003|3', '0|LM|ST|CRE|6000|5003'] and w4.notice is None    # earnings total, last totals
    # RSB-75's 3 s cooldown belongs only to itself (wiki guide "x6 (cooldown 3 sec.)"): when switching to UCB-100 in between it fires
    shots = []
    w2 = world.World(pr, shots.extend, lambda s: None, 5, None)
    t = time.time()
    hx, hy = w2.hero_pos(t)
    nb = w2.spawn_npc_at('45', hx + 200, hy)                 # UberKristallon: does not die in a few shots
    w2.target, w2.attacking = nb.id, True
    pr.d['ammunition'].update({'ammunition_laser_rsb-75': 100, 'ammunition_laser_ucb-100': 100})
    fired = lambda: sum(1 for n2, f in shots if n2 == 'AttackLaserRunCommand')

    def fire(ammo, at):
        pr.d['selected']['laser'] = ammo
        k = fired()
        w2.hero_laser(at)
        return fired() > k
    n_t = len(w2.timers)
    assert fire('ammunition_laser_rsb-75', t)
    assert len(w2.timers) - n_t >= 3                                          # fast salvo: the remaining 3 visual shots (0.5 s apart; 4 commands from the official video's sound envelope)
    assert not fire('ammunition_laser_rsb-75', t + 1.2)                       # RSB on cooldown
    assert fire('ammunition_laser_ucb-100', t + 1.2)                          # another ammunition fires
    assert not fire('ammunition_laser_rsb-75', t + 2.5) and fire('ammunition_laser_rsb-75', t + 3.05)
    assert [f['laserColor'] for n2, f in shots if n2 == 'AttackLaserRunCommand'] == [6, 3, 6]
    # radiation (outside the map border): BeaconCommand.inRadiationZone, warning, 1% of the maximum health to the hull every second, +1% every 3 s (at most
    # 5%); ends on returning inside; dying there the death screen's cause is radiation (DestructionCause 2)
    rad = []
    w3 = world.World(pr, rad.extend, lambda s: None, 5, None)
    g = pr.d['ship']
    hp_max, hp_save = g['hitMax'], g['hitPoints']
    g['hitPoints'] = hp_max
    beacons = lambda: [f['inRadiationZone'] for n2, f in rad if n2 == 'BeaconCommand']
    t = time.time()
    w3.hero = world.Mover(-300, 5000)
    w3.radiation_tick(t)
    assert beacons() == [True] and any(n2 == 'MessageCommand' and f['messageModule']['message']['baseKey'] == 'msg_radiation_warning'
                                       for n2, f in rad)
    lost = []
    for k in range(1, 8):
        h0 = g['hitPoints']
        w3.radiation_tick(t + k)
        lost.append(round((h0 - g['hitPoints']) / hp_max, 3))
    assert lost == [0.01, 0.01, 0.02, 0.02, 0.02, 0.03, 0.03], lost
    w3.hero = world.Mover(300, 5000)
    w3.radiation_tick(t + 8)
    h0 = g['hitPoints']
    w3.radiation_tick(t + 9)
    assert beacons() == [True, False] and g['hitPoints'] == h0 and w3.radiation_since is None
    w3.hero = world.Mover(21300, 5000)
    for k in range(10, 200):
        w3.radiation_tick(t + k)
        if w3.hero_dead:
            break
    ks = [f for n2, f in rad if n2 == 'KillScreenPostCommand']
    assert w3.hero_dead and ks and ks[-1]['cause']['cause'] == world.DESTRUCTION_RADIATION, ks[-1:]
    g['hitPoints'] = hp_save
    # strong equipment for a fast kill (ammunition: 1 per laser)
    pr.d['equipment']['laser'] = ['equipment_weapon_laser_lf-4'] * 4
    pr.d['ammunition']['ammunition_laser_ucb-100'] = 500
    pr.d['selected']['laser'] = 'ammunition_laser_ucb-100'
    start_ep, start_cr = pr.d['pilot'].get('ep', 0), pr.d['pilot'].get('credits', 0)
    station = {'posX': 19000, 'posY': 2000, 'peaceRadius': 1800}
    w = world.World(pr, fake_send, lambda s: None, 5, station)
    w.start()
    try:
        creates = [f for t, n, f in SENT if n == 'ShipCreateCommand']
        boxes = [f for t, n, f in SENT if n == 'AddBoxCommand']
        # view distance (recording: ~2,000 units): at login only the nearby NPCs are announced
        hx, hy = w.hero_pos()
        assert len(w.npcs) == 45 and len(w.boxes) == 20, (len(w.npcs), len(w.boxes))       # 20 bonus (Perseus' Blessing during the event, E8)
        # the boxes also by view (recording: ~1,000 units)
        assert {b['hash'] for b in boxes} <= set(w.boxes) and all(math.hypot(b['x'] - hx, b['y'] - hy) <= 1000 for b in boxes)
        assert {c['userId'] for c in creates} == w.visible and len(creates) < 45
        assert all(math.hypot(c['x'] - hx, c['y'] - hy) <= 2000 for c in creates)
        assert all(c['npc'] and c['typeId'] in ('84', '152', '153') for c in creates)
        # the visible laser count by kind (npc.json expansion; official server recording): Streuner 1, Annihilator 3
        assert w.ship_create(next(iter(w.npcs.values())))[1]['expansionStage'] == 1
        assert w.ship_create(world.NPC(1, '114', 0, 0))[1]['expansionStage'] == 3
        # ShipCreateCommand on approach, ShipRemoveCommand on moving away; the movement of an invisible NPC does not go
        with w.lock:
            far = next(x for x in w.npcs.values() if x.id not in w.visible and 3000 < x.mover.pos(time.time())[0] < 18000)
            fx, fy = far.mover.pos(time.time())
            far.mover, far.next_think, far.engaged = world.Mover(fx, fy), time.time() + 999, False
            i = len(SENT)
            w.send([('MoveCommand', dict(userId=far.id, x=1, y=1, timeToTarget=10))])
            assert len(SENT) == i
            w.hero = world.Mover(fx - 1500, fy)
        assert wait_for(lambda: any(n2 == 'ShipCreateCommand' and f['userId'] == far.id for t, n2, f in SENT[i:]))
        with w.lock:
            w.hero = world.Mover(fx - 2600, fy)
        assert wait_for(lambda: any(n2 == 'ShipRemoveCommand' and f['userId'] == far.id for t, n2, f in SENT[i:]))
        assert far.id not in w.visible and far.id in w.npcs
        with w.lock:
            w.hero = world.Mover(hx, hy)

        # go next to the Streuner, select, hit with the laser
        n = next(x for x in w.npcs.values() if x.tip == '84')
        nx, ny = n.mover.pos(time.time())
        n.mover = world.Mover(nx, ny); n.next_think = time.time() + 999
        w.hero = world.Mover(nx + 100, ny)
        i = len(SENT)
        w.select({'targetId': n.id})
        assert names_since(i) == ['ShipSelectionCommand']
        w.laser_start({'targetId': n.id})
        assert wait_for(lambda: 'ShipRemoveCommand' in names_since(i)), names_since(i)
        seq = names_since(i)
        for k in ('AttackLaserRunCommand', 'AttackHitCommand', 'ShipDestroyedCommand', 'ShipDeselectionCommand', 'ShipRemoveCommand'):
            assert k in seq, (k, seq)
        assert wait_for(lambda: any(n2 == 'AddBoxCommand' and f['boxType'] == 'FROM_SHIP' for t, n2, f in SENT[i:]))
        assert wait_for(lambda: any(n2 == 'LegacyModule' and f['message'].startswith('0|LM|ST|EP|') for t, n2, f in SENT[i:]))
        leg =[f['message'] for t, n2, f in SENT[i:] if n2 == 'LegacyModule']
        assert any(m.startswith('0|LM|ST|EP|400|') for m in leg) and any(m.startswith('0|LM|ST|CRE|400|') for m in leg), leg
        assert pr.d['pilot']['ep'] == start_ep + 400 and pr.d['pilot']['credits'] == start_cr + 400
        # ammunition: drops by the number of lasers per shot, the counter and inventory update go out
        shots = sum(1 for t, n2, f in SENT[i:] if n2 == 'AttackLaserRunCommand' and f['attackerId'] == pr.user_id)
        assert {f['laserColor'] for t, n2, f in SENT[i:] if n2 == 'AttackLaserRunCommand' and f['attackerId'] == pr.user_id} == {3}
        assert pr.ammo('ammunition_laser_ucb-100') == 500 - 4 * shots, (pr.ammo('ammunition_laser_ucb-100'), shots)
        inv = [f['item'] for t, n2, f in SENT[i:] if n2 == 'InventoryItemUpdatedCommand' and f['item']['lootId'] == 'ammunition_laser_ucb-100']
        assert inv and inv[-1]['amount'] == pr.ammo('ammunition_laser_ucb-100'), inv[-1:]
        if menu:
            st = [f for t, n2, f in SENT[i:] if n2 == 'MenuItemStatusCommand' and f['menuItemId'] == 'ammunition_laser_ucb-100']
            assert st and st[-1]['counterValue'] == pr.ammo('ammunition_laser_ucb-100'), st[-1:]

        # ammunition selection and running out (with the shortcut attack setting off: selection does not start an attack; the setting below)
        legs = lambda j: [f['message'] for t, n4, f in SENT[j:] if n4 == 'LegacyModule']
        gs = pr.d.setdefault('settings', {}).setdefault('gameplaySettingsModule', {})
        gs['quickslotStopAttack'] = False
        pr.d['ammunition']['ammunition_laser_mcb-50'] = 0
        i = len(SENT)
        w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': 'ammunition_laser_mcb-50'})   # the count is 0: not selected
        assert pr.d['selected']['laser'] == 'ammunition_laser_ucb-100' and names_since(i) == []
        pr.d['ammunition']['ammunition_laser_lcb-10'] = 2
        w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': 'ammunition_laser_lcb-10'})
        assert pr.d['selected']['laser'] == 'ammunition_laser_lcb-10'
        if menu:
            assert names_since(i).count('MenuItemStatusCommand') == 2, names_since(i)
        n3 = next(x for x in w.npcs.values() if x.alive)
        nx, ny = n3.mover.pos(time.time())
        n3.mover = world.Mover(nx, ny); n3.next_think = time.time() + 999
        w.hero = world.Mover(nx + 100, ny)
        gs['autoChangeAmmo'] = False         # the player's setting is off: when the ammunition runs out the attack stops
        i = len(SENT)
        w.laser_start({'targetId': n3.id})   # 4 lasers, 2 rounds -> no shot, the attack stops
        assert wait_for(lambda: 'AttackAbortLaserCommand' in names_since(i)), names_since(i)
        assert not w.attacking and pr.ammo('ammunition_laser_lcb-10') == 2
        assert '0|W|L|0|1' in legs(i), legs(i)      # the client's warning: attack cancelled, change the laser kind (H85)
        gs['autoChangeAmmo'] = True          # on: switches to the strongest ordinary ammunition in hand (UCB-100), the attack continues
        i = len(SENT)
        w.laser_start({'targetId': n3.id})
        assert wait_for(lambda: pr.d['selected']['laser'] == 'ammunition_laser_ucb-100') and 'MenuItemStatusCommand' in names_since(i)
        assert wait_for(lambda: '0|A|STM|chgbat|%!|UCB-100' in legs(i)), legs(i)
        w.laser_stop()

        # Settings > Gameplay "Start and stop attacks using the shortcut bar" (quickslotStopAttack, H87): with a target selected the laser ammunition selected in the shortcut
        # starts the attack, pressing again stops it; it also starts when another ammunition is selected. While the setting is off or while
        # Omega AutoTactic runs (it also selects ammunition with a shortcut request) only the selection
        n3.hp = n3.shield = 10 ** 8
        w.target = n3.id
        act = lambda item: w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': item})
        gs['quickslotStopAttack'] = True
        act('ammunition_laser_ucb-100')
        assert w.attacking
        act('ammunition_laser_ucb-100')
        assert not w.attacking
        gs['quickslotStopAttack'] = False
        act('ammunition_laser_ucb-100')
        assert not w.attacking
        gs['quickslotStopAttack'] = True
        pr.d.setdefault('autopilot', {})['state'] = 0
        act('ammunition_laser_ucb-100')
        assert not w.attacking
        pr.d['autopilot']['state'] = 1
        pr.d['ammunition']['ammunition_laser_mcb-25'] = 5000
        act('ammunition_laser_mcb-25')
        assert w.attacking and pr.d['selected']['laser'] == 'ammunition_laser_mcb-25'
        w.laser_stop()
        gs['quickslotStopAttack'] = False
        pr.d['selected']['laser'] = 'ammunition_laser_lcb-10'
        # out of range: once AttackRangeExceededCommand to the client (the range effect)
        w.hero = world.Mover(nx + 1500, ny)                    # outside the laser range, inside the view (1,800)
        i = len(SENT)
        w.laser_start({'targetId': n3.id})
        time.sleep(0.5)
        w.laser_stop()
        ex = [f for t, nm, f in SENT[i:] if nm == 'AttackRangeExceededCommand']
        assert len(ex) == 1 and ex[0] == {'uid': n3.id, 'maxRange': world.COMBAT['laser_range'], 'type': world.RANGE_LASER}, ex   # client: LASER 0 (audit S2, K4a-1)
        w.hero = world.Mover(nx + 100, ny)
        pr.d['equipment']['laser'] = ['equipment_weapon_laser_lf-4'] * 4
        pr.d['selected']['laser'] = 'ammunition_laser_ucb-100'

        # repair robot (REP-2: full repair 120 s -> hitMax/120 per second; Premium double)
        g = pr.d['ship']
        pr.set_hull(hp=g['hitMax'] // 2)
        w.last_combat = time.time() - 20                     # the repair robot works 15 s after the last combat
        with w.lock:
            for x in w.npcs.values():
                x.engaged = False; x.next_think = time.time() + 999
                x.pend_dmg = 0                   # the damage that will go in the last shot's per-second tick must not stop the repair (npc_hit_tick)
        i = len(SENT)
        w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': 'equipment_extra_repbot_rep'})
        assert w.repairing
        bc = next(f for t, n2, f in SENT[i:] if n2 == 'BeaconCommand')
        assert bc['repairRobotActive'] is True and bc['repairRobotLootId'] == 'equipment_extra_repbot_rep-2', bc
        hp0 = g['hitPoints']
        assert wait_for(lambda: 'HitpointInfoCommand' in names_since(i), 6)     # in a parallel run the world loop can slow down
        hi = next(f for t, n2, f in SENT[i:] if n2 == 'HitpointInfoCommand')
        assert abs(hi['hitpoints'] - (hp0 + 2 * g['hitMax'] / 120)) <= 2, (hi, hp0)
        w.last_combat = time.time()          # it stops on entering combat
        assert wait_for(lambda: not w.repairing, 6)
        # it does not work while in combat
        i = len(SENT)
        w.menu_action({'actionType': 1, 'sourceType': 1, 'menuItemId': 'equipment_extra_repbot_rep'})
        assert not w.repairing and names_since(i) == ['UIItemRemoveHighlightCommand'], names_since(i)

        # collect the cargo box: the distance is measured with the server's ship position; the 2D client always sends posY 0 (H80)
        h, b = next((h, b) for h, b in w.boxes.items() if b['tip'] == 'FROM_SHIP')
        w.seen_items.add(h)                  # the client sees the box (only a visible box is clickable)
        req2d = {'itemHash': h, 'boxX': b['x'], 'boxY': -b['y'], 'posX': b['x'], 'posY': 0}
        w.hero = world.Mover(b['x'] + 2000, b['y'])
        i = len(SENT)
        w.collect(req2d)                     # the ship is far and not going to the box: not taken, the request waits
        assert h in w.boxes and 'RemoveCollectableCommand' not in names_since(i) and w.collect_wish[0] == h
        w.collect_wish = (h, time.time() - 1)
        assert wait_for(lambda: w.collect_wish is None, 6) and h in w.boxes     # time up: the request dropped
        with w.lock:                         # the ship is on its way to the box: taken on arrival
            w.collect(req2d)
            w.hero.go(b['x'], b['y'], 4000, time.time())
        assert h in w.boxes
        i = len(SENT)
        assert wait_for(lambda: h not in w.boxes, 3)
        seq = names_since(i)
        assert 'RemoveCollectableCommand' in seq and 'LMCollectResourcesCommand' in seq and 'AttributeOreCountUpdateCommand' in seq, seq
        ores = {m['oreType']['typeValue']: m['count'] for m in pr.d['ores']}
        assert ores.get(0, 0) >= 10 and ores.get(1, 0) >= 10, ores

        # bonus box
        h, b = next((h, b) for h, b in w.boxes.items() if b['tip'] == 'BONUS_BOX')
        w.seen_items.add(h)                  # the client sees the box
        w.hero = world.Mover(b['x'] + 120, b['y'] - 80)
        i = len(SENT)
        w.collect({'itemHash': h, 'boxX': b['x'], 'boxY': -b['y'], 'posX': b['x'], 'posY': 0})     # 2D: taken at once
        assert 'RemoveCollectableCommand' in names_since(i) and h not in w.boxes

        # Settings > Gameplay "Auto-refine raw materials" (autoRefinement, H84): if the cargo box will not fit the raw materials are refined into Prometid and
        # Duranium, the box is taken ("auto_ore_update"); while the setting is off the cargo is full, the box stays in place
        ores0 = list(pr.d['ores'])
        pr.d['ores'] = []
        pr.sync_cargo()
        free = pr.cargo_free()
        third = free // 3
        pr.add_ores({0: third, 2: third, 1: free - 2 * third})
        assert pr.cargo_free() == 0
        hx, hy = w.hero_pos()
        with w.lock:
            h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'0': 5}, None)
        gs['autoRefinement'] = False
        i = len(SENT)
        w.collect({'itemHash': h, 'boxX': int(hx), 'boxY': -int(hy), 'posX': int(hx), 'posY': 0})
        assert h in w.boxes and '0|A|STM|loadfull' in legs(i) and pr.ore_count(4) == 0, legs(i)
        gs['autoRefinement'] = True
        i = len(SENT)
        w.collect({'itemHash': h, 'boxX': int(hx), 'boxY': -int(hy), 'posX': int(hx), 'posY': 0})
        assert h not in w.boxes and '0|A|STM|auto_ore_update' in legs(i), legs(i)
        p4, p5 = pr.ore_count(4), pr.ore_count(5)                 # recipes: 20 Prometium + 10 Endurium, 20 Terbium + 10 Endurium
        assert p4 >= third // 20 - 1 and p5 >= third // 20 - 1 and pr.cargo_free() > 0, pr.d['ores']
        assert pr.ore_count(2) == third - 20 * p5 and pr.ore_count(1) == free - 2 * third - 10 * (p4 + p5), pr.d['ores']
        assert pr.ore_count(0) - (third - 20 * p4) >= 5, pr.d['ores']     # the box's Prometium entered too
        pr.d['ores'] = ores0
        pr.sync_cargo()

        # rocket: cooldown and delayed hit
        n2 = next(x for x in w.npcs.values() if x.alive)
        nx, ny = n2.mover.pos(time.time())
        n2.mover = world.Mover(nx, ny); n2.next_think = time.time() + 999
        w.hero = world.Mover(nx + 100, ny)
        i = len(SENT)
        r0 = pr.ammo('ammunition_rocket_r-310')
        w.rocket({'targetId': n2.id})
        w.rocket({'targetId': n2.id})          # the second must be ignored during the cooldown
        assert names_since(i).count('MenuItemCooldownGroupTimerCommand') == 1, names_since(i)
        assert pr.ammo('ammunition_rocket_r-310') == r0 - 1
        assert wait_for(lambda: any(n3 == 'AttackHitCommand' and f['attackType']['attackTypeValue'] == 0 for t, n3, f in SENT[i:]))
        # when the rockets run out (H85): with autoChangeAmmo off no shot, the client's warning 0|W|R|0|1 (another kind exists); when on it switches to the strongest
        # ordinary rocket in hand and the same shot ("chgrok"); with no rocket at all 0|W|R ("buy")
        for r in world.ITEMS['rockets']:
            pr.d['ammunition'][r] = 0
        pr.d['ammunition']['ammunition_rocket_plt-2026'] = 3
        pr.d['selected']['rocket'] = 'ammunition_rocket_r-310'
        gs['autoChangeAmmo'] = False
        w.rocket_ready = 0
        i = len(SENT)
        w.rocket({'targetId': n2.id})
        assert '0|W|R|0|1' in legs(i) and pr.ammo('ammunition_rocket_plt-2026') == 3, legs(i)
        gs['autoChangeAmmo'] = True
        i = len(SENT)
        w.rocket({'targetId': n2.id})
        assert pr.d['selected']['rocket'] == 'ammunition_rocket_plt-2026' and pr.ammo('ammunition_rocket_plt-2026') == 2
        assert '0|A|STM|chgrok|%!|PLT-2026' in legs(i) and 'MenuItemStatusCommand' in names_since(i), legs(i)
        pr.d['ammunition']['ammunition_rocket_plt-2026'] = 0
        w.rocket_ready = 0
        i = len(SENT)
        w.rocket({'targetId': n2.id})
        assert '0|W|R' in legs(i) and '0|W|R|0|1' not in legs(i), legs(i)
        pr.d['ammunition']['ammunition_rocket_r-310'] = 100
        pr.d['selected']['rocket'] = 'ammunition_rocket_r-310'

        # the attacked NPC fights back
        i = len(SENT)
        n2.next_think = 0
        assert wait_for(lambda: any(n3 == 'AttackHitCommand' and f['victimId'] == pr.user_id for t, n3, f in SENT[i:]), 4), names_since(i)[:20]
    finally:
        w.stop()
        os.remove(path)
    print('OK: %d messages produced and encoded (spawning, selecting, equipment damage, ammunition, repair, death, reward, box, rocket, counterattack)' % len(SENT))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
