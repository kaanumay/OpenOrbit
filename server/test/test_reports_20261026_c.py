"""Player reports C (2026-10-26) test, no client:
- #9 the Moth and 3D Wheel shield melts outside combat too: when the passive refill (shield_tick) and the formation effect (form_shield_tick) work
  together it falls 5% per second (before, the passive refill erased the melting); the Diamond/Dome/standard refill is unchanged;
- #8 drone slots accept the extras the client calls 'DRONE' (CPUs, repair robot); they do not take the speed generator, rocket launcher, AGS-X,
  RG-SL and Slot CPUs; the extra's effect works on the drone too (extras.equipped, repair robot); one of each extra per config
  (ship + drones), repair robot and slot rules; when a saved config is loaded the drone extras come back;
- #10 NPC Nuke without needing a target hits the aliens around the ship every 10 s for 100,000 (6 hits, 600,000), does not touch outside the radius, the used
  message goes out, the item is consumed, cooldown 120 s.
Every message sent is encoded and decoded with protocol.py. The real profile is not used.

Usage: python -I test_reports_20261026_c.py
"""
import itertools, json, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_report_c_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
os.makedirs(os.environ['OO_SAVE_DIR'], exist_ok=True)
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
import extras as EX           # noqa: E402
import shop as SHP           # noqa: E402
import technology as TECH        # noqa: E402
import paths                 # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK, COUNTER = [], threading.Lock(), itertools.count()
JP, SMB, ISH = 'equipment_extra_cpu_jp-01', 'equipment_extra_cpu_smb-01', 'equipment_extra_cpu_ish-01'
REP1, REP4 = 'equipment_extra_repbot_rep-1', 'equipment_extra_repbot_rep-4'
SPEED, LAUNCHER = 'equipment_generator_speed_g3n-7900', 'equipment_weapon_rocketlauncher_hst-1'
AGS, RGSL, SLE = 'equipment_extra_cpu_ags-x', 'equipment_extra_cpu_rg-sl', 'equipment_extra_cpu_sle-01'
LF4, PRV = 'equipment_weapon_laser_lf-4', 'equipment_generator_shield_sg3n-b02'


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def rate(map_id=6, x=10000, y=6000):
    entry = json.load(open(paths.template('login.json'), encoding='utf8'))
    pr = Profile(entry.get('seed'), os.path.join(TMP, 'profile%d.json' % next(COUNTER)))
    pr.d['position'].update(mapId=map_id, x=x, y=y)
    menu = next(m for m in entry['ready'] if m['_m'] == 'MenuInitializationCommand')
    pr.patch_template('MenuInitializationCommand', menu)
    pr.d['drone_equipment'] = []
    w = world.World(pr, send, lambda s: None, map_id, None)
    w.stats_msgs = lambda: []
    w.npcs.clear()
    w.hero = world.Mover(x, y)
    return pr, w


def first(msgs, name):
    return next((f for n, f in msgs if n == name), None)


def moth_wheel_melts():
    pr, w = rate()
    g = pr.d['ship']
    t0 = time.time() + 1000                       # counts as out of combat (last_combat in the past)

    def series(form, start, in_combat=False, n=3):
        pr.d['formation'] = form
        g.update(shieldMax=100000, shield=start)
        w.last_combat, w.last_hurt, w.next_shield, w.next_form_shield = 0, 0, 0, 0
        out = []
        for k in range(n):
            t = t0 + k * 1.0
            if in_combat:
                w.last_combat = w.last_hurt = t      # taking damage (firing alone does not stop the refill: 2026-10-30)
            w.shield_tick(t)                      # the order in the world loop: passive refill, then the formation effect
            w.form_shield_tick(t)
            out.append(int(g['shield']))
        return out

    for form, name in ((9, 'Moth'), (18, 'Wheel')):
        assert series(form, 100000) == [95000, 90000, 85000], (name, 'must melt out of combat')
        assert series(form, 50000) == [45000, 40000, 35000], (name, 'melting, not refilling')
        assert series(form, 100000, in_combat=True) == [95000, 90000, 85000], (name, 'in combat')
    assert series(0, 50000) == [54000, 58000, 62000]                       # standard: refills 4%/s out of combat
    assert series(0, 50000, in_combat=True) == [50000, 50000, 50000]         # does not refill in combat
    assert series(7, 50000) == [55000, 60000, 65000]                       # Diamond: 4% passive + 1% formation
    assert series(7, 50000, in_combat=True) == [51000, 52000, 53000]         # Diamond 1% in combat too
    assert series(17, 50000) == [54500, 59000, 63500]                      # Dome: 4% passive + 0.5%
    pr.d['formation'] = 0


def regeneration():
    """Out-of-combat regeneration as in the real game: 15 s after the last combat, 4% of the maximum shield per second; the repair robot 5 s after the last combat (f1d09b83)."""
    E = world.ITEMS
    assert (E['shield_regen_sec'], E['regen_cooldown_sec']) == (0.04, 15)
    pr, w = rate()
    g = pr.d['ship']
    g.update(shieldMax=100000, shield=0)
    T0 = time.time() + 1000
    w.last_hurt, w.next_shield = T0, 0                 # the last damage taken (firing does not delay: 2026-10-30)
    w.shield_tick(T0 + 14.9)
    assert g['shield'] == 0, 'the shield must not refill before 15 s'
    w.shield_tick(T0 + 15.0)
    assert g['shield'] == 4000
    w.shield_tick(T0 + 15.5)                                             # one step per second
    assert g['shield'] == 4000
    w.shield_tick(T0 + 16.0)
    assert g['shield'] == 8000
    # repair robot (REP-2 on the default ship): starts repair_cooldown_sec (5 s) after the last combat
    assert E['repair_cooldown_sec'] == 5
    g.update(hitPoints=g['hitMax'] // 2)
    w.last_combat = time.time() - 4
    w.start_repair()
    assert not w.repairing
    w.last_combat = time.time() - 6
    w.start_repair()
    assert w.repairing
    w.stop_repair()
    w.last_combat = time.time() - 4
    w.repairing = True
    w.repair_tick(time.time())
    assert not w.repairing, 'repair does not continue before 5 s after combat'


def drone_extras():
    pr, w = rate()
    pr.d['pilot'].update(credits=10 ** 9, uridium=10 ** 7)
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.world = lambda: w
    iris, iris2, flax = pr.add_drone('drone_iris'), pr.add_drone('drone_iris'), pr.add_drone('drone_flax')
    pr.config()['extra'].clear()                 # remove the JP-01 and REP-2 of the default ship
    pr.sync_equipment()
    hid = m.hangar_id
    res = lambda msgs: first(msgs, 'HangarShipMoveItemsCommand')['result']
    err = lambda msgs: first(msgs, 'HangarShipMoveItemsCommand')['errorMessage']
    to_drone = lambda ids, d: m.move(dict(items=[float(i) for i in ids], source='inventory', hangarId=hid, destination='drone',
                                          droneId=d, index=0, configId=1, slotSet='default'))
    to_ship = lambda ids: m.move(dict(items=[float(i) for i in ids], source='inventory', hangarId=hid, destination='ship', configId=1))
    back = lambda ids, d: m.move(dict(items=[float(i) for i in ids], source='drone', hangarId=hid, destination='inventory',
                                      droneId=d, index=0, configId=1, slotSet='default'))
    new = pr.new_item

    # what fits in the slots
    assert SHP.drone_ok(LF4) and SHP.drone_ok(PRV) and SHP.drone_ok(JP) and SHP.drone_ok(REP4)
    assert not any(SHP.drone_ok(x) for x in (SPEED, LAUNCHER, AGS, RGSL, SLE)), 'speed generator, launcher, AGS-X, RG-SL, Slot CPU are not allowed'
    assert not SHP.drone_ok('equipment_extra_hmd-07'), 'HM-7 in a drone slot crashes the client hangar drawing (live: SetImageSprite NRE)'
    jp, smb = new(JP), new(SMB)
    assert res(to_drone([jp, smb], iris)) == 1 and pr.drone_config()[str(iris)] == [jp, smb]
    for loot in (SPEED, LAUNCHER, AGS, RGSL, SLE):
        i = new(loot)
        r = to_drone([i], iris2)
        assert res(r) == 0 and pr.drone_config()[str(iris2)] == [], (loot, r)
    assert err(to_drone([new(SPEED)], iris2))                            # SSS: the speed generator is not allowed on a drone (same as test_dron.py)
    # Flax has a single slot
    ish = new(ISH)
    assert res(to_drone([ish], flax)) == 1 and pr.drone_config()[str(flax)] == [ish]
    assert res(to_drone([new(LF4)], flax)) == 0 and pr.drone_config()[str(flax)] == [ish]       # the single slot is full

    # effect: an extra fitted on the drone is effective too (extras.equipped)
    assert JP in EX.equipped(pr) and SMB in EX.equipped(pr) and ISH in EX.equipped(pr)
    assert EX.has(pr, 'smart_bomb') and EX.has(pr, 'insta_shield')
    assert pr.d['equipment']['extra'] == []                                 # does not mix with the ship's slots

    # one of each extra per config: ship + drones
    assert res(to_ship([new(JP)])) == 0                                  # the drone has JP-01, a second on the ship is not allowed
    assert res(to_drone([new(SMB)], iris2)) == 0                         # the same on another drone is not allowed
    ship_cpu = new('equipment_extra_cpu_rd-x')
    assert res(to_ship([ship_cpu])) == 1
    assert res(to_drone([new('equipment_extra_cpu_rd-x')], iris2)) == 0  # the same as the one on the ship is not allowed on the drone
    # repair robot: a single one for ship + drones together
    rep4 = new(REP4)
    assert res(to_drone([rep4], iris2)) == 1 and REP4 in EX.equipped(pr)
    assert res(to_ship([new(REP1)])) == 0 and res(to_drone([new(REP1)], iris)) == 0 and res(to_drone([new(REP4)], iris2)) == 0
    assert w.repair_rate() > 0, 'the repair robot fitted on the drone must work'
    assert pr.beacon()['repairRobotLootId'] == REP4
    # when removed the effect ends and another robot can be fitted on the ship
    assert res(back([rep4], iris2)) == 1 and REP4 not in EX.equipped(pr) and w.repair_rate() == 0
    assert res(to_ship([new(REP1)])) == 1 and REP1 in EX.equipped(pr)
    assert res(to_drone([new(REP4)], iris2)) == 0
    # an extra on the ship can be moved to the drone's slot (it does not count itself)
    assert res(to_drone([ship_cpu], iris2)) == 1 and ship_cpu not in pr.config()['extra']

    # saved config: the drone extras come back
    sid = pr.d['active_ship']
    m.save_config({'shipId': int(sid)})
    before = {k: list(v) for k, v in pr.drone_config().items()}
    m.clear_config({'configId': 1, 'shipId': int(sid)})
    r = m.load_config({'shipId': int(sid)})
    assert first(r, 'HangarShipLoadConfigCommand')['resultId'] == 1, first(r, 'HangarShipLoadConfigCommand')
    assert {k: list(v) for k, v in pr.drone_config().items() if v} == {k: v for k, v in before.items() if v}, pr.drone_config()
    assert JP in EX.equipped(pr) and EX.has(pr, 'smart_bomb')


def nuke():
    pr, w = rate()
    world.COMBAT.update(laser_hit_chance=1.0, npc_hit_chance=1.0, rocket_hit_chance=1.0)
    T = world.CFG['types']
    c = TECH.ITEMS['tech_npc-nuke']
    assert (c['duration_sec'], c['interval_sec'], c['damage'], c['cooldown_sec'], c['radius']) == (60, 10, 100000, 120, 700) and 'range' not in c
    # a slow, non-attacking alien type with plenty of health (600,000 does not kill it)
    tip = next(k for k, v in sorted(T.items(), key=lambda kv: kv[1]['hp'])
               if v['hp'] >= 2000000 and v['shield'] >= 100000 and not v.get('aggressive') and not v.get('behavior') and 'hit' not in v)
    hx, hy = 10000, 6000
    nearby = [w.spawn_npc_at(tip, hx + 200 + 150 * i, hy + 100) for i in range(3)]
    far = w.spawn_npc_at(tip, hx + 3000, hy)
    for n in nearby + [far]:
        n.d = dict(n.d)
        n.next_think = 1e18                       # must not move or attack
    damage = lambda n: n.d['hp'] + n.d['shield'] - n.hp - n.shield
    TECH.add(pr, 'tech_npc-nuke', 1)
    w.target = None                               # no target selected: still works
    i0 = len(SENT)
    t0 = time.time()
    assert w.tech.activate('tech_npc-nuke', t0)
    assert TECH.count(pr, 'tech_npc-nuke') == 0, 'the item must be consumed'
    with LOCK:
        new_ = SENT[i0:]
    assert any(n == 'LegacyModule' and f['message'] == '0|A|CSTM|tech_used_NNK|-1' for n, f in new_), 'the used message must go out (resource.json key: the old protocol CSTM message resolves it)'
    assert not any(n == 'MessageCommand' for n, f in new_), 'MessageCommand cannot find the tech_used_NNK key, it does not show on screen'
    st = TECH.state(pr)['tech_npc-nuke']
    assert (st['duration_ms'], st['cooldown_ms']) == (60000, 120000)
    assert not w.tech.activate('tech_npc-nuke', t0 + 1)                    # cooldown running / no item
    hit, wave = [], []
    for k in range(0, 750):                      # 75 s, 0.1 s step, with tick delay (the last hit must still land)
        t = t0 + k * 0.1 + 0.03
        j = len(SENT)
        previous = [damage(n) for n in nearby]
        if abs(t - (t0 + 25)) < 0.05:
            nearby[2].alive = False                # if an alien dies in between, the other hits continue
        with w.lock:
            w.tech.tick(t)
        if any(damage(n) != o for n, o in zip(nearby[:2], previous[:2])):
            hit.append(round(k * 0.1, 1))
        with LOCK:
            wave += [f['message'] for n, f in SENT[j:] if n == 'LegacyModule' and f['message'].startswith('0|n|NNK|')]
    assert hit == [10.0, 20.0, 30.0, 40.0, 50.0, 60.0], hit           # 6 hits, the first at +10 s
    assert wave == ['0|n|NNK|%d' % w.hid] * 6, wave                     # the shock wave is on the ship's id
    assert [damage(n) for n in nearby[:2]] == [600000, 600000], [damage(n) for n in nearby]
    assert damage(nearby[2]) == 200000, damage(nearby[2])                      # the one that died at 25 s took only the first two hits
    assert damage(far) == 0, 'the alien outside the radius took damage'
    assert w.tech.nuke is None and 'tech_npc-nuke' not in w.tech.ending


def nuke_map_change():
    """When the map changes (new World) the remaining hits of NPC Nuke continue: 25 s after activation 4 hits remain."""
    pr, w = rate()
    world.COMBAT.update(laser_hit_chance=1.0, npc_hit_chance=1.0, rocket_hit_chance=1.0)
    T = world.CFG['types']
    tip = next(k for k, v in sorted(T.items(), key=lambda kv: kv[1]['hp'])
               if v['hp'] >= 2000000 and v['shield'] >= 100000 and not v.get('aggressive') and not v.get('behavior') and 'hit' not in v)
    now = time.time()
    TECH.state(pr)['tech_npc-nuke'] = dict(end_time=now + 35, ready=now + 155, duration_ms=60000, cooldown_ms=120000)    # started 25 s ago
    w2 = world.World(pr, send, lambda s: None, 6, None)                    # new map: new world, new Technology
    w2.stats_msgs = lambda: []
    w2.npcs.clear()
    w2.hero = world.Mover(10000, 6000)
    n = w2.spawn_npc_at(tip, 10200, 6100)
    n.d = dict(n.d)
    n.next_think = 1e18
    nk = w2.tech.nuke
    assert nk and nk['remaining'] == 4 and abs(nk['next'] - (now + 5)) < 1, nk                # the hits at 30, 40, 50, 60 s
    assert 'tech_npc-nuke' in w2.tech.ending
    t0, hit = time.time(), []
    for k in range(0, 400):
        t = t0 + k * 0.1 + 0.03
        previous = n.hp + n.shield
        with w2.lock:
            w2.tech.tick(t)
        if n.hp + n.shield != previous:
            hit.append(round(k * 0.1))
    assert hit == [5, 15, 25, 35], hit
    assert n.d['hp'] + n.d['shield'] - n.hp - n.shield == 400000
    assert w2.tech.nuke is None and 'tech_npc-nuke' not in w2.tech.ending
    # an effect whose time has run out is not rebuilt
    TECH.state(pr)['tech_npc-nuke'] = dict(end_time=time.time() - 1, ready=time.time() + 100, duration_ms=60000, cooldown_ms=120000)
    assert world.World(pr, send, lambda s: None, 6, None).tech.nuke is None


def main():
    moth_wheel_melts()
    regeneration()
    drone_extras()
    nuke()
    nuke_map_change()
    print('OK: Moth/Wheel melting out of combat, out-of-combat regeneration (15 s, %%4), extras in drone slots (accept, reject, effect, uniqueness, '
          'saved config), NPC Nuke area damage and its continuing on a map change (%d messages)' % len(SENT))


if __name__ == '__main__':
    main()
