"""Combat items and CPUs test (roadmap stage 2; no client):
- formations: shield penetration (Moth), shield recharge (Diamond, capped, also in combat), shield melting (Moth, also out of combat), data keys;
- lasers: Unstable LF-4 random, SL-01 extra damage every 5 s and range -25%, Prometheus x3.5 Black Light, LF-4 Paritydrill, Mortifier
  and Asmodeus set bonus, Asmodeus Fervor steps, Odysseus crit, Hyperplasmoid health, Anchorlock slowdown;
- mines: laying (AddMineCommand, 30 s cooldown, Turbo Mine halves it), stacking, none on the start map, when armed it explodes with an
  alien (0|n|MIN), ACM 20% shield and health, Lance +50%, damage to the owner, SL-M01 slowdown, RemoveMineCommand when the life ends;
- Smart Bomb (CPU, 10 ACM + 100 Xenomit, to those in the radius, not the owner), Insta-Shield (3 s no damage), EMP (target reset,
  slowdown lifted);
- cloaking CPU (right, aliens do not attack, ends on attack, hidden at login), aiming CPU (toggle, Xenomit);
- jump CPU (countdown, to the station on the main map, right, cancelled on attack, passive on the main map, map rules), advanced jump
  (map list, selection, with voucher and with uridium);
- rocket launcher (selection, one load per second, Star slows, Rapid Fire fills, unloading when the ammunition changes, salvo, range,
  SAR shield draw), auto rocket and launcher CPUs;
- special rockets (own cooldown, visual id, DCR-250 slowdown and visual, R-IC3 freeze, SP-100X to the hull, SR-5 shield
  steal, WIZ-X look), the visual id of an ordinary rocket;
- the cooldown shown at login and READY at the end; the ammunition choice of the auto-buy CPU; re-buying an extra that has uses left.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_combat_items.py
"""
import json, os, sys, time, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_combat_')
import protocol as P          # noqa: E402
import world                  # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import lasers as LASERS         # noqa: E402
import combat_items as CIT       # noqa: E402
import extras as EX           # noqa: E402
import shop as SHOP       # noqa: E402
import technology as TECH        # noqa: E402
from player_profile import Profile     # noqa: E402

SENT, LOCK = [], threading.Lock()
L = 'equipment_weapon_laser_'
ACM, XEN = 'ammunition_mine_acm-01', 3


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def texts(i):
    return [f['message'] for f in since(i, 'LegacyModule')]


def run_timers(w):
    for _ in range(5):
        with w.lock:
            due, w.timers = w.timers, []
            for _, fn in due:
                fn()


def timer(i, group):
    return [t for t in since(i, 'MenuItemCooldownGroupTimerCommand') if t['cooldownType']['typeValue'] == group]


def main():
    entry = json.load(open((__import__('paths').template('login.json') or ''), encoding='utf8'))
    pr = Profile(entry.get('seed'), os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=6, x=10000, y=6000)
    menu = next(m for m in entry['ready'] if m['_m'] == 'MenuInitializationCommand')
    pr.patch_template('MenuInitializationCommand', menu)
    pr.d['drone_equipment'] = []
    T = world.CFG['types']
    big = next(k for k, v in sorted(T.items(), key=lambda kv: kv[1]['hp'])
               if v['shield'] >= 20000 and v['hp'] >= 60000 and v['speed'] > 0 and 'hit' not in v and not v.get('behavior'))
    agg = next(k for k, v in T.items() if v['aggressive'] and v['speed'] > 0 and 'notice_distance' not in v and not v.get('behavior'))
    assert world.COMBAT['rocket_hit_chance'] == 0.8
    world.COMBAT.update(laser_hit_chance=1.0, npc_hit_chance=1.0, rocket_hit_chance=1.0)
    RKT = {k: v.pop('hit') for k, v in world.ITEMS['rockets'].items() if 'hit' in v}    # the rockets' own hit chance (tested at the end)

    w = world.World(pr, send, lambda s: None, 6, None)
    w.stats_msgs = lambda: []
    w.npcs.clear()
    jumps = []
    w.on_jump = lambda dest, gate, pos=None: jumps.append((dest, gate, pos))
    hx, hy = next((x, y) for x in range(6000, 15000, 500) for y in range(4000, 9000, 500) if not w.in_peace(x, y))
    w.hero = world.Mover(hx, hy)
    npc = lambda x, y, key=big: w.spawn_npc_at(key, x, y)
    g = pr.d['ship']

    # ---------------------------------------------- formations
    F = world.ITEMS['formations']
    assert F['drone_formation_f-04-st']['launcher_cooldown'] == 0.33 and 'rocket_cooldown' not in F['drone_formation_f-04-st']
    assert F['drone_formation_f-03-la']['mine_lance'] == 0.5 and F['drone_formation_f-12-ba']['npc_laser'] == 0.05
    n = npc(hx + 3000, hy)
    absorb = world.COMBAT['npc_shield_absorb']
    for form, pen in ((9, 0.2), (0, 0.0), (5, -0.1)):          # Moth +20%, standard, Pincer -10% (points: 70% -> 50%)
        pr.d['formation'] = form
        n.shield, n.hp = n.d['shield'], n.d['hp']
        w.hit_npc(n.id, 1000, 1)
        assert n.d['shield'] - n.shield == min(n.d['shield'], int(round(1000 * min(1.0, absorb - pen)))), (form, n.d['shield'] - n.shield)
    now = time.time()
    g.update(shieldMax=1000000, shield=0)
    pr.d['formation'] = 7                                       # Diamond: 1%/s, at most 5,000, also in combat
    w.last_combat, w.next_form_shield = now, 0
    w.form_shield_tick(now)
    assert g['shield'] == 5000, g['shield']
    g.update(shieldMax=100000, shield=0)
    w.next_form_shield = 0
    w.form_shield_tick(now)
    assert g['shield'] == 1000
    pr.d['formation'] = 9                                       # Moth: melts 5%/s, also out of combat (E5)
    g['shield'] = 100000
    w.next_form_shield = 0
    w.form_shield_tick(now)
    assert g['shield'] == 95000
    w.last_combat, w.next_form_shield = 0, 0
    w.form_shield_tick(now)
    assert g['shield'] == 90000                                 # melts out of combat too
    pr.d['formation'] = 0
    w.npcs.clear()

    # ---------------------------------------------- lasers
    ammo = 'ammunition_laser_lcb-10'
    old_r = world.ITEMS['damage_random']
    world.ITEMS['damage_random'] = [1.0, 1.0]
    pr.d['equipment']['laser'] = [L + 'lf-4-unstable']
    ds = {w.laser_damage(ammo)[0] for _ in range(400)}
    assert min(ds) >= 128 and max(ds) <= 220 and len(ds) > 30, (min(ds), max(ds), len(ds))
    pr.d['equipment']['laser'] = [L + 'sl-01'] * 2
    t = time.time()
    w.next_overdrive = 0
    assert w.laser_damage(ammo, None, t)[0] == 2 * 125 + 2 * 38
    assert w.laser_damage(ammo, None, t + 1)[0] == 250
    assert w.laser_damage(ammo, None, t + 5.1)[0] == 250 + 76
    assert w.laser_range() == int(world.COMBAT['laser_range'] * 0.75)
    pr.d['equipment']['laser'] = [L + 'pr-l']
    w.next_overdrive = time.time() + 100
    assert w.laser_damage(ammo, world.NPC(901, '213', 0, 0))[0] == int(210 * 3.5)       # Impulse II (Black Light)
    assert w.laser_damage(ammo, world.NPC(902, '84', 0, 0))[0] == 210
    pr.d['equipment']['laser'] = [L + 'lf-4-pd']
    assert w.laser_damage(ammo, world.NPC(903, '84', 0, 0))[0] == 235
    pr.d['equipment']['laser'] = [L + 'lf-5-mf'] * 3
    assert w.laser_damage(ammo)[0] == int(452 * 3 * 1.10)                # LF-5-MF 452 (client data; E5)
    assert LASERS.set_bonus([L + 'lf-5-mf'] * 20) == 0.5 and LASERS.set_bonus([L + 'lf-5-mf'] * 2) == 0
    am = [L + 'am-l'] * 3
    of = LASERS.Fervor()
    assert LASERS.set_bonus(am) == 0.25 and of.bonus(am, 100) == 0
    of.kill(am, 100)
    assert abs(of.bonus(am, 101) - 0.05) < 1e-9
    of.kill(am, 115)                                            # within 20 s of the first kill
    assert abs(of.bonus(am, 116) - 0.26) < 1e-9
    assert of.bonus(am, 126) == 0 and of.level == 0             # no kill in the next 10 s: resets
    for k in range(7):
        of.kill(am, 200 + k)
    assert abs(LASERS.set_bonus(am) + of.bonus(am, 207) - 1.20) < 1e-9                    # 5 steps: total +120%
    os_ = [L + 'os-l'] * 3
    assert abs(LASERS.crit_chance(os_) - 0.18) < 1e-9 and LASERS.crit_chance([L + 'os-l'] * 14) == 0.5
    pr.d['equipment']['laser'] = os_
    ds = [w.laser_damage(ammo)[0] for _ in range(3000)]
    crit = sum(d == 220 * 3 * 2 for d in ds) / len(ds)
    assert set(ds) == {660, 1320} and 0.14 < crit < 0.22, crit
    pr.d['equipment']['laser'] = []
    base = pr.ship_mods().get('hp', 0)
    pr.d['equipment']['laser'] = [L + 'lf-4-hp'] * 4
    assert abs(pr.ship_mods().get('hp', 0) - base - 0.02) < 1e-9
    assert LASERS.slow_proc([L + 'lf-5-al'] * 2) is None and LASERS.slow_proc([L + 'lf-5-al'] * 3) == (0.10, 0.15, 1)
    assert LASERS.slow_proc([L + 'lf-5-al'] * 15) == (0.25, 0.55, 2)
    world.ITEMS['damage_random'] = old_r
    pr.d['equipment']['laser'] = [L + 'lf-1']

    # ---------------------------------------------- fireworks (K6): the box takes the ship's place, ignition fires all of them at once
    FWS = 'ammunition_firework_fwx-s'
    pr.add_ammo(FWS, 2)
    i = len(SENT)
    w.menu_action({'menuItemId': FWS, 'actionType': 1})
    w.menu_action({'menuItemId': FWS, 'actionType': 1})
    w.menu_action({'menuItemId': FWS, 'actionType': 1})                  # used up
    fw = since(i, 'AddFireworkBoxCommand')
    assert len(fw) == 2 and fw[0]['typeId'] == 31 and (fw[0]['x'], fw[0]['y']) == (hx, hy) and pr.ammo(FWS) == 0, fw
    assert all(set(str(f['colourCode'])) <= set('123') and f['eventModifier'] == '' for f in fw)
    i = len(SENT)
    w.menu_action({'menuItemId': 'ammunition_firework_ignite', 'actionType': 1})
    w.menu_action({'menuItemId': 'ammunition_firework_ignite', 'actionType': 1})   # no box left
    assert texts(i) == ['0|n|FWG|%s|%s' % (fw[0]['hash'], fw[1]['hash'])] and not w.items.fireworks
    pr.add_ammo(FWS, 6)                                                    # at most 5 boxes (fandom), no cooldown
    for _ in range(6):
        w.menu_action({'menuItemId': FWS, 'actionType': 1})
    assert len(w.items.fireworks) == CIT.FIREWORK_LIMIT == 5 and pr.ammo(FWS) == 1
    w.items.ignite()

    # ---------------------------------------------- spray (K6): a SPRAY asset on the ground (designId is lib_assets' spray_<n>), removed when it expires
    KO = 'ammunition_specialammo_spray_ko'
    pr.add_ammo(KO, 2)
    i = len(SENT)
    w.menu_action({'menuItemId': KO, 'actionType': 1})
    w.menu_action({'menuItemId': KO, 'actionType': 1})                   # cooldown is running
    sp = since(i, 'AssetCreateCommand')
    assert len(sp) == 1 and sp[0]['designId'] == 2 and sp[0]['type']['typeValue'] == 69, sp
    assert (sp[0]['posX'], sp[0]['posY']) == (hx + CIT.SPRAY_OFFSET[0], hy + CIT.SPRAY_OFFSET[1])
    assert pr.ammo(KO) == 1 and timer(i, 57)[-1]['maxTime'] == 45000
    i = len(SENT)
    w.timers[-1][1]()
    assert since(i, 'AssetRemoveCommand') == [{'assetType': sp[0]['type'], 'uid': sp[0]['assetId']}]
    assert len(CIT.SPRAYS) == 28 and all(pr.menu_status(CIT.SPRAY_PREFIX + s) for s in CIT.SPRAYS)

    # ---------------------------------------------- mines
    pr.add_ammo(ACM, 10)
    i = len(SENT)
    w.menu_action({'menuItemId': ACM, 'actionType': 1})
    add = since(i, 'AddMineCommand')
    assert len(add) == 1 and add[0]['typeId'] == 1 and (add[0]['x'], add[0]['y']) == (hx, hy), add
    assert timer(i, 1)[-1]['maxTime'] == 30000 and timer(i, 1)[-1]['timerState']['timerStateValue'] == 2
    assert pr.ammo(ACM) == 9 and len(w.items.mines) == 1
    i = len(SENT)
    w.menu_action({'menuItemId': ACM, 'actionType': 1})         # waiting
    assert not since(i, 'AddMineCommand') and pr.ammo(ACM) == 9
    pr.d['cooldown_groups'].clear()
    w.menu_action({'menuItemId': ACM, 'actionType': 1})         # same place
    assert 'msg_no_mine_stacking' in ' '.join(texts(i)) and len(w.items.mines) == 1
    pr.d['equipment']['extra'].append('equipment_extra_cpu_min-t02')
    w.hero = world.Mover(hx + 400, hy)
    i = len(SENT)
    w.menu_action({'menuItemId': ACM, 'actionType': 1})
    assert timer(i, 1)[-1]['maxTime'] == 15000 and len(w.items.mines) == 2       # Turbo Mine CPU-2: -50%
    pr.d['equipment']['extra'].remove('equipment_extra_cpu_min-t02')
    # no mines on the start map
    pr.d['cooldown_groups'].clear()
    w.map_id = 1
    i = len(SENT)
    w.menu_action({'menuItemId': ACM, 'actionType': 1})
    assert not since(i, 'AddMineCommand')
    pr.d['position']['mapId'] = 1
    st = pr.menu_status(ACM)
    assert not st['activatable'] and st['toolTipSlotBar']['commandList'][0]['baseKey'] == 'ttip_inactive_mine_start_map'
    pr.d['position']['mapId'], w.map_id = 6, 6
    st = pr.menu_status(ACM)
    assert st['activatable'] and st['counterValue'] == 8 and st['toolTipSlotBar']['commandList'][0]['baseKey'] == 'ttip_explosive'
    P.encode_message('MenuItemStatusCommand', st)
    # when armed it triggers on an alien (local PvE adaptation): ACM does 20% of max HP, split by shield absorption; the player is far away
    (h1, m1), (h2, m2) = sorted(w.items.mines.items(), key=lambda kv: kv[1]['x'])
    w.hero = world.Mover(hx - 3000, hy)
    n = npc(m1['x'] + 50, m1['y'])
    w.target = n.id                                  # the damage number shows only on the selected target
    i = len(SENT)
    w.items.tick(time.time())
    assert not texts(i) or '0|n|MIN|' not in ' '.join(texts(i))                    # not armed yet (2 s)
    m1['armed_at'] = m2['armed_at'] = 0
    w.items.tick(time.time())
    assert '0|n|MIN|%s' % h1 in texts(i) and h1 not in w.items.mines, texts(i)
    total = int(n.d['hp'] * 0.2)
    absorb_rate = n.d.get('shield_absorb', world.CFG['combat']['npc_shield_absorb'])
    assert n.d['shield'] - n.shield == int(total * absorb_rate) and n.d['hp'] - n.hp == total - int(total * absorb_rate)
    hit = since(i, 'AttackHitCommand')[-1]
    assert hit['attackType']['attackTypeValue'] == 2 and hit['victimId'] == n.id
    # the bonus is taken when it is laid (a Lance selected later has no effect); if the owner is in the blast area he is hit too (with the player's shield absorption)
    pr.d['formation'] = 3
    n2 = npc(m2['x'] + 50, m2['y'])
    w.hero = world.Mover(m2['x'] - 100, m2['y'])
    g.update(hitMax=200000, hitPoints=200000, shieldMax=100000, shield=100000)
    i = len(SENT)
    w.items.tick(time.time())
    assert (n2.d['hp'] - n2.hp) + (n2.d['shield'] - n2.shield) == int(n2.d['hp'] * 0.2), n2.d['hp'] - n2.hp
    own = int(200000 * 0.2 * pr.d.get('shield_absorb', 0.8))
    assert g['hitPoints'] == 200000 - (40000 - own) and g['shield'] == 100000 - own, (g['hitPoints'], g['shield'])
    assert any(h['victimId'] == w.hid for h in since(i, 'AttackHitCommand'))
    pr.d['formation'] = 0
    # SL-M01 slows; when its life ends it is removed silently
    pr.add_ammo('ammunition_mine_slm-01', 2)
    pr.d['cooldown_groups'].clear()
    w.hero = world.Mover(hx, hy + 2000)
    w.menu_action({'menuItemId': 'ammunition_mine_slm-01', 'actionType': 1})
    (h3, m3), = w.items.mines.items()
    m3['armed_at'] = 0
    n3 = npc(m3['x'] + 30, m3['y'], agg)
    w.hero = world.Mover(hx - 3000, hy)
    w.items.tick(time.time())
    assert abs(n3.effect.slow() - 0.5) < 1e-9 and n3.hp == n3.d['hp']
    pr.d['cooldown_groups'].clear()
    w.hero = world.Mover(hx - 3000, hy - 2000)
    w.menu_action({'menuItemId': 'ammunition_mine_slm-01', 'actionType': 1})
    (h4, m4), = w.items.mines.items()
    m4['end_time'] = 0
    i = len(SENT)
    w.items.tick(time.time())
    assert since(i, 'RemoveMineCommand') == [{'hash': h4}] and not w.items.mines
    # DDM-01 health only, SABM-01 shield only (50%), IM-01 20% like ACM (with shield absorption) + infection (slow, damage bonus)
    for loot, dh, ds, extra in (('ammunition_mine_ddm-01', 0.2, 0, None), ('ammunition_mine_sabm-01', 0, 0.5, None),
                                ('ammunition_mine_im-01', None, None, 'inf')):
        w.npcs.clear()
        pr.add_ammo(loot, 1)
        pr.d['cooldown_groups'].clear()
        w.hero = world.Mover(hx, hy)
        w.menu_action({'menuItemId': loot, 'actionType': 1})
        (hm, mm), = w.items.mines.items()
        mm['armed_at'] = 0
        nn = npc(mm['x'] + 40, mm['y'])
        w.hero = world.Mover(hx - 3000, hy)
        w.items.tick(time.time())
        if dh is None:
            assert (nn.d['hp'] - nn.hp) + (nn.d['shield'] - nn.shield) == int(nn.d['hp'] * 0.2) and nn.shield < nn.d['shield'], loot
        else:
            assert nn.d['hp'] - nn.hp == int(nn.d['hp'] * dh) and nn.d['shield'] - nn.shield == int(nn.d['shield'] * ds), loot
        if extra:
            assert abs(nn.effect.slow() - 0.1) < 1e-9 and abs(nn.effect.damage_bonus() - 0.1) < 1e-9
    # AGL-M01: it attracts Agatus, the bait does not explode
    w.npcs.clear()
    pr.add_ammo('ammunition_mine_agl-m01', 1)
    w.hero = world.Mover(hx, hy)
    w.menu_action({'menuItemId': 'ammunition_mine_agl-m01', 'actionType': 1})
    (hb, mb), = w.items.mines.items()
    assert mb['end_time'] - time.time() > 290 and pr.d['cooldown_groups']['59'][1] == 300000
    mb['armed_at'] = 0                                    # a laid bait, attracts within a 2,000 unit radius
    net = npc(mb['x'] + 1500, mb['y'], agg)
    net.d = dict(net.d, name='-=[ Agatus ]=-')
    w.visible.add(net.id)
    i = len(SENT)
    w.items.next_lure = 0
    w.items.tick(time.time())
    mv = since(i, 'MoveCommand')
    assert mv and (mv[-1]['x'], mv[-1]['y']) == (int(mb['x']), int(mb['y'])) and hb in w.items.mines
    # an alien's mine triggers on the player: ACM alone does not destroy the ship (1 HP is left), DD-M01 does: death screen
    w.items.mines.clear()
    w.items.mines['NPC1'] = dict(loot=ACM, x=hx, y=hy, owner=net.id, armed_at=0, end_time=time.time() + 60)
    w.hero = world.Mover(hx + 20, hy)
    g.update(hitMax=100000, hitPoints=10000, shieldMax=0, shield=0)
    i = len(SENT)
    w.items.tick(time.time())
    assert '0|n|MIN|NPC1' in texts(i) and g['hitPoints'] == 1 and not w.hero_dead
    w.items.mines['NPC2'] = dict(loot='ammunition_mine_ddm-01', x=hx, y=hy, owner=net.id, armed_at=0, end_time=time.time() + 60)
    i = len(SENT)
    w.items.tick(time.time())
    assert '0|n|MIN|NPC2' in texts(i) and g['hitPoints'] == 0 and w.hero_dead and since(i, 'KillScreenPostCommand')
    w.hero_dead = False
    g.update(hitPoints=200000, hitMax=200000)
    w.npcs.clear()
    # EMP-M01: the cloak of a player in the blast area is lifted (live test H19)
    pr.d['cpu_hidden'] = True
    w.items.mines['E1'] = dict(loot='ammunition_mine_empm-01', x=hx, y=hy, owner=w.hid, armed_at=0, end_time=time.time() + 60)
    w.hero = world.Mover(hx + 20, hy)
    npc(hx + 30, hy)
    i = len(SENT)
    w.items.tick(time.time())
    assert '0|n|MIN|E1' in texts(i) and not w.items.cloaked() and '0|A|STM|msg_uncloaked' in texts(i), texts(i)
    assert g['hitPoints'] == 200000
    w.npcs.clear()

    # ---------------------------------------------- Smart Bomb
    pr.d['cooldown_groups'].clear()
    w.hero = world.Mover(hx, hy)
    pr.add_ammo(ACM, 20)
    pr.add_ores({XEN: 300})
    acm0, xen0 = pr.ammo(ACM), pr.ore_count(XEN)
    near, far = npc(hx + 300, hy), npc(hx + 2000, hy)
    i = len(SENT)
    w.menu_action({'menuItemId': 'ammunition_mine_smb-01', 'actionType': 1})      # no CPU
    assert not texts(i) and near.hp == near.d['hp']
    pr.d['equipment']['extra'].append('equipment_extra_cpu_smb-01')
    st = pr.menu_status('ammunition_mine_smb-01')
    assert st['visible'] and st['counterValue'] == min(acm0 // 10, xen0 // 100)
    g.update(hitPoints=200000, shield=100000)
    w.menu_action({'menuItemId': 'ammunition_mine_smb-01', 'actionType': 1})
    assert '0|n|SMB|%d' % w.hid in texts(i)
    assert near.d['hp'] - near.hp == int(near.d['hp'] * 0.2) and far.hp == far.d['hp']
    assert g['hitPoints'] == 200000 and g['shield'] == 100000                     # does not harm its own ship
    assert pr.ammo(ACM) == acm0 - 10 and pr.ore_count(XEN) == xen0 - 100 and timer(i, 2)[-1]['maxTime'] == 60000

    # ---------------------------------------------- Insta-Shield
    i = len(SENT)
    pr.d['equipment']['extra'].append('equipment_extra_cpu_ish-01')
    w.menu_action({'menuItemId': 'equipment_extra_cpu_ish-01', 'actionType': 1})
    assert '0|n|ISH|%d' % w.hid in texts(i) and w.hero_effects.invulnerable() and timer(i, 3)[-1]['maxTime'] == 30000
    assert pr.ammo(ACM) == acm0 - 20 and pr.ore_count(XEN) == xen0 - 200
    near.engaged = True
    w.hit_until.clear()                                  # in its own window (merge_hits)
    w.npc_shoot(near, time.time()); w.npc_hit_flush(near)
    assert since(i, 'AttackHitCommand')[-1]['damage'] == 0 and g['hitPoints'] == 200000
    w.hero_effects.remove('immune_until')
    w.npcs.clear()
    # when ACM-01 or Xenomit changes by another route the Smart Bomb / Insta-Shield counter updates (live test H20)
    w.items.next_dep = 0
    w.items.dependent_tick(time.time())
    smb_n = pr.menu_status('ammunition_mine_smb-01')['counterValue']
    pr.add_ammo(ACM, 30)
    pr.add_ores({XEN: 300})
    i = len(SENT)
    w.items.next_dep = 0
    w.items.dependent_tick(time.time())
    sts = {s['menuItemId']: s for s in since(i, 'MenuItemStatusCommand')}
    assert set(sts) == {'ammunition_mine_smb-01', 'equipment_extra_cpu_ish-01'}, sts.keys()
    assert sts['ammunition_mine_smb-01']['counterValue'] == min(pr.ammo(ACM) // 10, pr.ore_count(XEN) // 100) > smb_n and sts['equipment_extra_cpu_ish-01']['activatable']
    i = len(SENT)
    w.items.next_dep = 0
    w.items.dependent_tick(time.time())
    assert not since(i, 'MenuItemStatusCommand')                                   # silent when nothing changed
    pr.use_ammo(ACM, 30)
    pr.remove_ores({XEN: 300})

    # ---------------------------------------------- EMP-01
    emp = 'ammunition_specialammo_emp-01'
    pr.add_ammo(emp, 1)
    n = npc(hx + 300, hy, agg)
    n.engaged, n.next_shot = True, 0
    w.hero_effect('slow', 10, 0.5, source='test')
    i = len(SENT)
    w.menu_action({'menuItemId': emp, 'actionType': 1})
    assert '0|n|EMP|%d' % w.hid in texts(i) and not n.engaged and n.next_shot >= time.time() + 2    # stun 3 s
    assert w.hero_effects.slow() == 0 and pr.ammo(emp) == 0 and timer(i, 9)[-1]['maxTime'] == 35000
    w.npcs.clear()

    # ---------------------------------------------- cloaking CPU
    cl = 'equipment_extra_cpu_cl04k'
    assert not pr.menu_status(cl)['visible']
    pr.d['equipment']['extra'].append('equipment_extra_cpu_cl04k-m')
    st = pr.menu_status(cl)
    assert st['visible'] and st['counterValue'] == 10 and st['iconLootId'] == 'equipment_extra_cpu_cl04k-m'
    P.encode_message('MenuItemStatusCommand', st)
    i = len(SENT)
    w.menu_action({'menuItemId': cl, 'actionType': 1})
    assert '0|n|INV|%d|1' % w.hid in texts(i) and EX.uses(pr, 'equipment_extra_cpu_cl04k-m') == 9 and w.items.cloaked()
    assert pr.menu_status(cl)['selected']
    assert pr.patch_template('LegacyModule', {'message': '0|n|INV|5|0'})['message'] == '0|n|INV|5|1'
    n = npc(hx + 200, hy, agg)
    w.think(n, time.time())
    assert not n.engaged                                        # does not see the cloaked player
    i = len(SENT)
    w.laser_start({'targetId': n.id})
    assert '0|n|INV|%d|0' % w.hid in texts(i) and '0|A|CSTM|lost_invisible_attack|-1' in texts(i) and not w.items.cloaked()
    w.laser_stop(notify=False)
    w.npcs.clear()

    # ---------------------------------------------- aiming CPU
    aim = 'equipment_extra_cpu_aim'
    pr.d['equipment']['extra'].append('equipment_extra_cpu_aim-02')
    xen = pr.ore_count(XEN)
    assert w.items.aim(0.6) == 0.6 and not pr.menu_status(aim)['selected']           # off by itself
    w.menu_action({'menuItemId': aim, 'actionType': 1})
    assert pr.menu_status(aim)['selected'] and abs(w.items.aim(0.6) - 0.8) < 1e-9 and pr.ore_count(XEN) == xen - 10
    pr.remove_ores({XEN: pr.ore_count(XEN) - 5})
    i = len(SENT)
    assert w.items.aim(0.6) == 0.6 and w.items.aim(0.6) == 0.6                        # not enough Xenomit
    assert texts(i).count('0|A|STM|aim_cpu_failed_xenomit') == 1                      # E9: the warning once
    w.menu_action({'menuItemId': aim, 'actionType': 1})
    assert not pr.menu_status(aim)['selected']

    # ---------------------------------------------- jump CPU (JP-01, fitted in the profile)
    jp = 'equipment_extra_cpu_jp'
    home = CIT.home_map(pr)
    assert pr.d['equipment']['extra'][0] == 'equipment_extra_cpu_jp-01' and home == {1: 1, 2: 5, 3: 9}[pr.d['pilot']['factionId']]
    st = pr.menu_status(jp)
    assert st['activatable'] and st['counterValue'] == 10 and st['toolTipSlotBar']['commandList'][0]['baseKey'] == 'ttip_jump_cpu'
    i = len(SENT)
    w.items.born = time.time()
    w.menu_action({'menuItemId': jp, 'actionType': 1})
    assert '0|A|STM|jump_cpu_failed_time' in texts(i) and not w.items.jump           # not before 10 s after login
    w.items.born = 0
    w.last_combat = time.time()
    i = len(SENT)
    w.menu_action({'menuItemId': jp, 'actionType': 1})
    assert '0|A|STM|jump_cpu_failed_attack3' in texts(i) and not w.items.jump
    w.last_combat = 0
    w.menu_action({'menuItemId': jp, 'actionType': 1})
    assert not [t for t in texts(i) if t.startswith('0|A|JCPU|S|')] and w.items.jump      # notice 2026-10-27: JP has no countdown
    # 2% of JP-01's jumps are diverted to the Cubikon Graveyard (graveyard_chance, random): the test tries that path separately below,
    # here it is certainly the main map (otherwise it failed once in 50 runs)
    graveyard = CIT.S['jump_cpu']['graveyard_chance']
    CIT.S['jump_cpu']['graveyard_chance'] = 0
    w.items.jump['time'] = 0
    w.items.tick(time.time())
    assert jumps == [(home, None, 'station')] and EX.uses(pr, 'equipment_extra_cpu_jp-01') == 9 and w.jumping
    w.jumping = False
    w.menu_action({'menuItemId': jp, 'actionType': 1})
    w.items.jump['start'] -= 1
    w.last_combat = time.time()                                 # an attack before the jump: cancelled
    i = len(SENT)
    w.items.tick(time.time())
    assert '0|A|STM|jump_cpu_failed_attack3' in texts(i) and not w.items.jump and len(jumps) == 1
    w.last_combat = 0
    CIT.S['jump_cpu']['graveyard_chance'] = 1                     # diversion to the graveyard: 42, not the station, no position
    w.menu_action({'menuItemId': jp, 'actionType': 1})
    w.items.jump['time'] = 0
    w.items.tick(time.time())
    assert jumps[-1] == (42, None, None) and EX.uses(pr, 'equipment_extra_cpu_jp-01') == 8 and w.jumping
    jumps.pop()
    w.jumping = False
    CIT.S['jump_cpu']['graveyard_chance'] = graveyard
    pr.d['position']['mapId'] = home
    st = pr.menu_status(jp)
    assert not st['activatable'] and st['toolTipSlotBar']['commandList'][0]['baseKey'] == 'ttip_inactive_jump_already_on_map'
    pr.d['position']['mapId'] = 6
    for m, key in ((home, 'jump_cpu_failed_ontarget'), (13, 'jump_cpu_failed_map')):   # E9: the main map / JP-01 from 4-1
        w.map_id, i = str(m), len(SENT)
        w.menu_action({'menuItemId': jp, 'actionType': 1})
        assert '0|A|STM|' + key in texts(i) and not w.items.jump, texts(i)
    w.map_id = '6'
    assert CIT.jump_allowed('equipment_extra_cpu_jp-01', 6) and not CIT.jump_allowed('equipment_extra_cpu_jp-01', 13)     # 4-1
    assert CIT.jump_allowed('equipment_extra_cpu_jp-02', 13) and not CIT.jump_allowed('equipment_extra_cpu_jp-02', 91)    # 5-1
    assert not CIT.jump_allowed('equipment_extra_cpu_jp-02', 306) and not CIT.jump_allowed('equipment_extra_cpu_jp-02', 51)  # BL, gate
    # E9: a jump request without a portal, an attack without lasers
    w.near_gate, i = None, len(SENT)
    assert w.jump({}) is False and '0|A|STM|jumpgate_failed_no_gate' in texts(i)
    hx, hy = w.hero_pos()
    n = w.spawn_npc_at('84', hx + 100, hy)
    real = w.lasers, w.drone_lasers
    w.lasers = w.drone_lasers = lambda: []
    i = len(SENT)
    w.laser_start({'targetId': n.id})
    w.hero_laser(time.time())
    w.lasers, w.drone_lasers = real
    assert '0|A|STM|no_lasers_on_board' in texts(i) and not w.attacking
    w.npcs.clear()

    # ---------------------------------------------- advanced jump (AJP-01)
    assert not pr.patch_template('CPUInitializationCommand', {'advancedJumpCPUEquipped': False, 'radarCPUEquipped': False})[
        'advancedJumpCPUEquipped']
    pr.d['equipment']['extra'].append('equipment_extra_cpu_ajp-01')
    assert pr.patch_template('CPUInitializationCommand', {'advancedJumpCPUEquipped': False, 'radarCPUEquipped': False})[
        'advancedJumpCPUEquipped']
    pr.d['pilot']['uridium'] = 5000
    msg = CIT.jcpu_list(pr)[1]['message']
    parts = msg.split('|')
    assert parts[:4] == ['0', 'A', 'JCPU', 'I'] and len(parts) % 2 == 0, msg
    groups = {int(parts[k]): [int(m) for m in parts[k + 1].split(';') if m] for k in range(4, len(parts), 2)}
    allm = sum(groups.values(), [])
    assert all(parts[k + 1].endswith(';') for k in range(4, len(parts), 2))
    # forum 127075: the cost between maps (2-2 -> 2-1 100), the enemy X-1s (1-1, 3-1) are locked regardless of level
    assert 6 not in allm and 91 not in allm and 306 not in allm and 5 in groups[100] and {1, 9} <= set(groups[-1]), groups
    pr.add_resource('resource_jumpvoucher', 1)
    parts = CIT.jcpu_list(pr)[1]['message'].split('|')
    assert 0 in {int(parts[k]) for k in range(4, len(parts), 2)}                      # free with a voucher
    i = len(SENT)
    with w.lock:
        w.items.jcpu(['JCPU', 'S', '5'])
        w.items.jcpu(['JCPU', 'J'])
    assert '0|A|JCPU|C|5|0|1' in texts(i) and '0|A|JCPU|S|10|5' in texts(i), texts(i)          # AJP-01 10 s (forum 127075)
    w.items.jump['time'] = 0
    w.items.tick(time.time())
    assert jumps[-1] == (5, None, 'random') and pr.resource('resource_jumpvoucher') == 0 and '0|A|JV|0' in texts(i)
    w.jumping = False
    i = len(SENT)                                               # forum 127075: 120 s cooldown after a jump
    with w.lock:
        w.items.jcpu(['JCPU', 'S', '5'])
        w.items.jcpu(['JCPU', 'J'])
    assert '0|A|STM|ttip_block_cooldown' in texts(i) and not w.items.jump and 110 < pr.d['ajp_ready'] - time.time() <= 120
    pr.d['ajp_ready'] = 0
    with w.lock:
        w.items.jcpu(['JCPU', 'S', '5'])
        w.items.jcpu(['JCPU', 'J'])
    w.items.jump['time'] = 0
    w.items.tick(time.time())
    assert jumps[-1] == (5, None, 'random') and len(jumps) == 3 and pr.d['pilot']['uridium'] == 4900      # 2-2 -> 2-1: 100 U
    w.jumping = False
    with w.lock:
        w.items.jcpu(['JCPU', 'S', '91'])                       # 5-1: not allowed
    assert texts(len(SENT) - 1)[-1].endswith('|0')

    # ---------------------------------------------- rocket launcher
    hst, eco, sar = 'equipment_weapon_rocketlauncher_hst', 'ammunition_rocketlauncher_eco-10', 'ammunition_rocketlauncher_sar-01'
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    keys = lambda st: [l['baseKey'] for l in st['toolTipItemBar']['commandList']]
    # "No launcher installed" does not appear for a fitted but empty launcher (user report 2026-10-25: "says Hellstorm is fitted but not installed")
    assert keys(pr.menu_status(hst)) == ['ttip_rocketlauncher'], keys(pr.menu_status(hst))
    pr.add_ammo(eco, 20)
    w.menu_action({'menuItemId': eco, 'actionType': 1})
    assert keys(pr.menu_status(hst)) == ['ttip_rocketlauncher', 'ttip_rocketlauncher_loadcount']
    assert pr.d['selected']['launcher'] == eco and pr.menu_status(eco)['selected']
    i = len(SENT)
    for _ in range(7):
        w.items.next_load = w.items.launcher_cd = 0
        w.items.launcher_tick(time.time())
    assert CIT.loaded(pr) == [eco, 5] and pr.ammo(eco) == 15
    assert [t for t in texts(i) if t.startswith('0|RL|S|')] == ['0|RL|S|2|9|%d' % k for k in range(1, 6)]
    st = pr.menu_status(hst)
    assert st['counterValue'] == 5 and st['maxCounterValue'] == 5 and st['activatable']
    P.encode_message('MenuItemStatusCommand', st)
    n = npc(hx + 1000, hy)
    w.target = n.id
    i = len(SENT)
    w.menu_action({'menuItemId': hst, 'actionType': 1})                          # out of range (650)
    assert since(i, 'AttackRangeExceededCommand') == [{'uid': n.id, 'maxRange': 650, 'type': 2}] and CIT.loaded(pr)[1] == 5   # client HELLSTORM (audit S3)
    n.mover = world.Mover(hx + 500, hy)
    w.menu_action({'menuItemId': hst, 'actionType': 1})
    # a salvo is a single command, currentLoad is the rocket count (the client flies them curved, multi-angle; a command per rocket drew a straight line:
    # user report 2026-10-25); damage when the last rocket arrives (salvo_time: 500 units, 5 rockets 1.7 s)
    ha = since(i, 'HellstormAttackCommand')
    assert len(ha) == 1 and ha[0]['currentLoad'] == 5 and ha[0]['rocketType']['typeValue'] == 23 and ha[0]['hit']
    assert '0|RL|S|2|9|0' in texts(i) and CIT.loaded(pr)[1] == 0
    attacks = [t for t, fn in w.timers if fn.__qualname__.startswith('Items.launcher_fire')]
    attacks.sort()
    assert len(attacks) == 1 and abs(attacks[0] - time.time() - CIT.LAUNCHER_HIT_DELAY) < 0.1, attacks      # recording: the whole salvo in one hit ~1.9 s later
    before = n.hp + n.shield
    run_timers(w)
    assert len(since(i, 'HellstormAttackCommand')) == 1
    assert 5 * 2000 * 0.85 - 1 <= before - (n.hp + n.shield) <= 5 * 2000, before - (n.hp + n.shield)
    pr.d['formation'] = 4                                       # Star: loading 33% slower
    t = time.time()
    w.items.next_load = w.items.launcher_cd = 0
    w.items.launcher_tick(t)
    assert abs(w.items.next_load - t - 1.33) < 0.01
    pr.d['formation'] = 0
    pr.add_ammo(sar, 10)
    i = len(SENT)
    w.menu_action({'menuItemId': sar, 'actionType': 1})        # ammunition changed: the loaded ECO-10 is returned
    w.items.launcher_tick(time.time())
    assert pr.ammo(eco) == 14 + 1 and CIT.loaded(pr) == [sar, 0]
    w.abilities.flags['rocket'] = 1000                           # Tartarus Rapid Fire: it fills at once
    w.items.launcher_tick(time.time())
    w.abilities.flags['rocket'] = None
    assert CIT.loaded(pr) == [sar, 5] and pr.ammo(sar) == 5
    n.shield = n.d['shield']
    g.update(shieldMax=100000, shield=0)
    w.menu_action({'menuItemId': hst, 'actionType': 1})
    run_timers(w)
    assert n.d['shield'] - n.shield == 5000 and g['shield'] == 5000, (n.d['shield'] - n.shield, g['shield'])
    # RL-LB1: a full launcher fires by itself on a laser attack; AROL-X the selected rocket
    pr.d['equipment']['extra'] += ['equipment_extra_cpu_rllb-x', 'equipment_extra_cpu_arol-x']
    for _ in range(5):
        w.items.next_load = w.items.launcher_cd = 0
        w.items.launcher_tick(time.time())
    pr.add_ammo('ammunition_rocket_r-310', 5)
    w.rocket_ready = 0
    n.mover = world.Mover(hx + 400, hy)                          # inside R-310's 450 range (npc.json combat.rocket_ranges; audit S2)
    i = len(SENT)
    w.items.auto_weapons(n, time.time())
    assert since(i, 'HellstormAttackCommand') and any(t.startswith('0|v|%d|%d|H|1|' % (w.hid, n.id)) for t in texts(i))
    w.menu_action({'menuItemId': 'equipment_extra_cpu_arol-x', 'actionType': 1})   # switch off
    w.rocket_ready = 0
    i = len(SENT)
    w.items.auto_weapons(n, time.time())
    assert not any(t.startswith('0|v|') for t in texts(i))
    run_timers(w)

    # ---------------------------------------------- special rockets
    dcr = 'ammunition_specialammo_dcr-250'
    pr.add_ammo(dcr, 2)
    w.menu_action({'menuItemId': dcr, 'actionType': 1})
    assert pr.d['selected']['rocket'] == dcr and pr.menu_status(dcr)['selected']
    w.rocket_ready = time.time() + 100                          # the ordinary rocket cooldown does not stop the special rocket
    i = len(SENT)
    w.rocket({'targetId': n.id})
    assert '0|v|%d|%d|H|10|0|0' % (w.hid, n.id) in texts(i) and timer(i, 8)[-1]['maxTime'] == 60000 and pr.ammo(dcr) == 1
    w.rocket({'targetId': n.id})
    assert pr.ammo(dcr) == 1                                    # waiting
    run_timers(w)
    assert abs(n.effect.slow() - 0.3) < 1e-9
    assert '0|n|fx|start|SABOTEUR_DEBUFF|%d' % n.id in texts(i) and '0|n|fx|end|SABOTEUR_DEBUFF|%d' % n.id in texts(i)
    tf = CIT.timer_fields(pr, dcr)
    assert tf and tf['timerState'] == 2 and 55000 < tf['time'] <= 60000
    patched = pr.patch_template('MenuInitializationCommand', menu)
    tm = next(it['timer'] for c in patched['categories'] for it in c['menuItems'] if it['timer']['menuItemId'] == dcr)
    assert tm['timerState']['timerStateValue'] == 2 and not tm['activatable']
    pr.d['cooldown_groups']['8'][0] = time.time() - 1
    w.items.waiting[8] = time.time() - 1
    i = len(SENT)
    w.items.tick(time.time())
    assert timer(i, 8) and timer(i, 8)[-1]['timerState']['timerStateValue'] == 0 and CIT.timer_fields(pr, dcr) is None
    # ammunition not in the recorded account is hidden in the template; visible in the category bar while held, hidden when used up (live test H26)
    ric3 = 'ammunition_specialammo_r-ic3'
    if pr.menu_status_cache.get(ric3) is not None:
        assert not pr.menu_status_cache[ric3]['visible'] and not pr.menu_status(ric3)['visible']
        pr.add_ammo(ric3, 1)
        assert pr.menu_status(ric3)['visible']
        pr.use_ammo(ric3, 1)
        assert not pr.menu_status(ric3)['visible']
    for loot, check in (('ammunition_specialammo_r-ic3', lambda: n.effect.frozen()),
                        ('ammunition_specialammo_sp-100x', None), ('ammunition_specialammo_sr-5', None),
                        ('ammunition_specialammo_wiz-x', None)):
        pr.add_ammo(loot, 1)
        w.menu_action({'menuItemId': loot, 'actionType': 1})
        n.shield, n.hp = n.d['shield'], n.d['hp']
        g.update(shield=0)
        i = len(SENT)
        w.rocket({'targetId': n.id})
        run_timers(w)
        if loot.endswith('r-ic3'):
            assert '0|n|fx|start|ICY_CUBE|%d' % n.id in texts(i) and any(t.startswith('0|v|') and '|H|18|' in t for t in texts(i))
        elif loot.endswith('sp-100x'):
            assert n.shield == n.d['shield'] and 7200 * 0.85 - 1 <= n.d['hp'] - n.hp <= 7200
        elif loot.endswith('sr-5'):
            took = n.d['shield'] - n.shield
            assert took == min(n.d['shield'], 80000) and g['shield'] == int(took * 0.5) and w.hero_effects.slow() == 0.25
        else:
            vm = since(i, 'VisualModifierCommand')
            assert [v['activated'] for v in vm] == [True, False] and vm[0]['modifier'] == 25 and vm[0]['userId'] == n.id
    CAL.configure(['x', '--event=none,thanksgiving'])                   # E8: on Thanksgiving WIZ-X gives the turkey look (120)
    try:
        pr.add_ammo('ammunition_specialammo_wiz-x', 1)
        pr.d['cooldown_groups']['5'][0] = time.time() - 1
        w.items.waiting[5] = w.rocket_ready = time.time() - 1
        i = len(SENT)
        w.rocket({'targetId': n.id})
        run_timers(w)
        assert since(i, 'VisualModifierCommand')[0]['additionalAttribute'] == '120'
    finally:
        CAL.configure(['x', '--event=none'])
    assert LASERS.name_match({'Agatus': 5}, type('N', (), {'d': {'name': '-=[ Agatus ]=-'}})) == 5
    pr.add_ammo('ammunition_rocket_plt-2026', 1)
    w.menu_action({'menuItemId': 'ammunition_rocket_plt-2026', 'actionType': 1})
    w.rocket_ready = 0
    i = len(SENT)
    w.rocket({'targetId': n.id})
    assert '0|v|%d|%d|H|2|0|0' % (w.hid, n.id) in texts(i)
    run_timers(w)

    # ---------------------------------------------- the auto-buy CPU's ammunition, an extra that has uses left
    shop = SHOP.Shop(pr, json.load(open((__import__('paths').template('responses.json') or ''), encoding='utf8')), log=lambda s: None)
    iid = pr.new_item('equipment_extra_cpu_alb-x')
    laser_ammo = next(a for a in ('ammunition_laser_ucb-100', 'ammunition_laser_mcb-50', 'ammunition_laser_mcb-25') if shop.price(a))
    r = shop.auto_buy_ammo({'itemId': iid, 'ammoLootId': 'ammunition_rocket_r-310'})
    assert r[0][1]['result'] == 0
    r = shop.auto_buy_ammo({'itemId': iid, 'ammoLootId': laser_ammo})
    assert r[0][1]['result'] == 1 and r[0][1]['cpuItemId'] == iid and EX.attached(pr, 'equipment_extra_cpu_alb-x') == laser_ammo
    P.encode_message(*r[0])
    assert shop.hangar_item(iid, 'equipment_extra_cpu_alb-x', 1)['attachedAmmo'] == laser_ammo
    # RB-X also takes the launcher rocket (user report 2026-10-25: choosing ECO-10 gave "An error occurred"); it does not take laser ammunition
    rb = pr.new_item('equipment_extra_cpu_rb-x')
    assert shop.auto_buy_ammo({'itemId': rb, 'ammoLootId': 'ammunition_rocketlauncher_eco-10'})[0][1]['result'] == 1
    assert EX.attached(pr, 'equipment_extra_cpu_rb-x') == 'ammunition_rocketlauncher_eco-10'
    assert shop.auto_buy_ammo({'itemId': rb, 'ammoLootId': laser_ammo})[0][1]['result'] == 0
    pr.d['equipment']['extra'].append('equipment_extra_cpu_alb-x')
    bought = []
    w.auto_buy = lambda loot, k: bought.append((loot, k)) or []
    pr.d['ammunition'][laser_ammo] = 0
    w.next_auto, w.auto_wait = 0, {}
    w.auto_tick(time.time())
    assert bought == [(laser_ammo, 10000)], bought
    # every copy of a CPU with uses brings its own, from any source (player report 2026-11-02: a second CL04K-XL showed 0/50)
    pr.d['extra_uses'], pr.d['extra_copies'] = {}, {}
    m, xl = 'equipment_extra_cpu_cl04k-m', 'equipment_extra_cpu_cl04k-xl'
    for iid in [i for i, l in pr.d['items'].items() if l in (m, xl)]:
        del pr.d['items'][iid]
    a, b = pr.new_item(m), pr.new_item(m)
    assert EX.uses(pr, m) == 20 and EX.uses(pr, 'equipment_extra_cpu_aim-01') == 0
    for _ in range(15):
        EX.use(pr, m)
    assert EX.uses(pr, m) == 5
    c = pr.new_item(m)                                  # a quest/pass/box copy, not the shop's
    assert EX.uses(pr, m) == 15
    del pr.d['items'][str(b)], pr.d['items'][str(c)]    # sold: what the copy left can hold
    assert EX.uses(pr, m) == 10
    # the fitted cloak CPU with uses left is used: an empty XL no longer blocks a fitted M
    pr.new_item(xl)
    pr.d['extra_uses'][xl] = 0
    extra = pr.d['equipment']['extra']
    kept = list(extra)
    extra[:] = [l for l in extra if not l.startswith('equipment_extra_cpu_cl04k')] + [xl, m]
    assert CIT.cloak_loot(pr) == m
    pr.d['extra_uses'][m] = 0
    assert CIT.cloak_loot(pr) == xl
    extra[:] = kept
    pr.d['extra_uses'][m] = 10

    # ---------------------------------------------- shortcut bar: actionType follows the item's type (the client's code)
    sel = pr.d['selected']['laser']
    pr.add_ammo('ammunition_laser_mcb-25', 10)
    w.menu_action({'menuItemId': 'ammunition_laser_mcb-25', 'actionType': 0})       # a single click in the item bar: selects, does not fire
    assert pr.d['selected']['laser'] == 'ammunition_laser_mcb-25' != sel and not w.attacking
    w.menu_action({'menuItemId': 'equipment_extra_cpu_cl04k', 'actionType': 0})     # a toggle item sends 0
    assert w.items.cloaked()
    w.items.reveal()
    called, real = [], w.abilities.activate
    w.abilities.activate = called.append
    w.menu_action({'menuItemId': 'ability_citadel_fortify', 'actionType': 0})        # a timer item (ship ability) sends 0
    w.abilities.activate = real
    assert called == ['ability_citadel_fortify']

    # ---------------------------------------------- technology items
    w.npcs.clear()
    w.hero, w.target, w.last_combat = world.Mover(hx, hy), None, 0
    brb = 'tech_battle-repair-bot'
    assert not pr.menu_status(brb)['visible']
    w.menu_action({'menuItemId': brb, 'actionType': 0})                               # not held
    assert not TECH.is_active(pr, brb)
    TECH.add(pr, brb, 2)
    st = pr.menu_status(brb)
    assert st['visible'] and st['activatable'] and st['counterValue'] == 2
    P.encode_message('MenuItemStatusCommand', st)
    g.update(hitMax=200000, hitPoints=50000)
    w.last_combat = time.time()                                 # also works in combat
    i = len(SENT)
    w.menu_action({'menuItemId': brb, 'actionType': 0})
    vm = since(i, 'VisualModifierCommand')
    assert vm and vm[0]['modifier'] == 60 and vm[0]['activated'] and TECH.count(pr, brb) == 1
    tm = since(i, 'MenuItemTimerCommand')[-1]
    assert tm['timerState']['timerStateValue'] == 1 and tm['maxTime'] == 10000
    w.tech.next_tick = 0
    w.tech.tick(time.time())
    assert g['hitPoints'] == 60000
    i = len(SENT)
    w.menu_action({'menuItemId': brb, 'actionType': 0})                               # no repeat while it runs
    assert TECH.count(pr, brb) == 1 and not since(i, 'VisualModifierCommand')
    pr.d['technology_state'][brb]['end_time'] = time.time() - 1
    w.tech.ending[brb] = time.time() - 1
    w.tech.tick(time.time())
    assert since(i, 'VisualModifierCommand')[-1]['activated'] is False
    tm = since(i, 'MenuItemTimerCommand')[-1]
    assert tm['timerState']['timerStateValue'] == 2 and tm['maxTime'] == 120000
    patched = pr.patch_template('MenuInitializationCommand', menu)
    tm = next(it['timer'] for c in patched['categories'] for it in c['menuItems'] if it['timer']['menuItemId'] == brb)
    assert tm['timerState']['timerStateValue'] == 2
    # Backup Shield: not when the shield is full
    TECH.add(pr, 'tech_backup-shields', 1)
    g.update(shieldMax=100000, shield=100000)
    w.menu_action({'menuItemId': 'tech_backup-shields', 'actionType': 0})
    assert TECH.count(pr, 'tech_backup-shields') == 1
    g['shield'] = 10000
    i = len(SENT)
    w.menu_action({'menuItemId': 'tech_backup-shields', 'actionType': 0})
    assert g['shield'] == 85000 and '0|n|A|S|SBU|%d' % w.hid in texts(i) and TECH.count(pr, 'tech_backup-shields') == 0
    # Energy Leech: with ordinary ammunition 10% of the damage goes to health
    TECH.add(pr, 'tech_energy-leech', 1)
    w.menu_action({'menuItemId': 'tech_energy-leech', 'actionType': 0})
    g['hitPoints'] = 50000
    w.tech.leech('ammunition_laser_lcb-10', 1000)
    w.tech.leech('ammunition_laser_sab-50', 1000)
    w.tech.leech('ammunition_laser_a-bl', 1200)
    assert g['hitPoints'] == 50220
    # Precision Targeter: rockets always hit
    world.COMBAT['rocket_hit_chance'] = 0.5
    TECH.add(pr, 'tech_precision-targeter', 1)
    assert w.rocket_hit('ammunition_rocket_r-310') == 0.5
    w.menu_action({'menuItemId': 'tech_precision-targeter', 'actionType': 0})
    assert w.rocket_hit('ammunition_rocket_r-310') == 1.0
    world.COMBAT['rocket_hit_chance'] = 1.0
    pr.d['technology_state']['tech_precision-targeter']['end_time'] = 0
    w.tech.ending.pop('tech_precision-targeter')
    # Chain Impulse: at most 7 nearby aliens, 10,000 each
    TECH.add(pr, 'tech_chain-impulse', 1)
    w.menu_action({'menuItemId': 'tech_chain-impulse', 'actionType': 0})               # no alien nearby
    assert TECH.count(pr, 'tech_chain-impulse') == 1
    ring = [npc(hx + 100 + 60 * k, hy) for k in range(8)]
    far = npc(hx + 3000, hy)
    w.target = ring[0].id                            # the damage number shows only on the selected target
    i = len(SENT)
    w.menu_action({'menuItemId': 'tech_chain-impulse', 'actionType': 0})
    eci = [t for t in texts(i) if t.startswith('0|n|ECI|1|%d|' % w.hid)]
    assert len(eci) == 1 and eci[0].split('|')[5:] == [str(n.id) for n in ring[:7]], eci
    run_timers(w)
    assert all(n.d['hp'] + n.d['shield'] - n.hp - n.shield == 10000 for n in ring[:7])
    assert ring[7].hp == ring[7].d['hp'] and far.hp == far.d['hp']
    assert since(i, 'AttackHitCommand')[-1]['attackType']['attackTypeValue'] == 5
    # NPC Nuke: 100,000 every 10 s to the aliens around the ship, no target needed (client: "area around your ship")
    w.npcs.clear()
    huge = next(k for k, v in sorted(T.items(), key=lambda kv: kv[1]['hp']) if v['hp'] >= 400000 and not v.get('behavior'))
    nb = npc(hx + 300, hy, huge)
    nfar = npc(hx + 3000, hy, huge)
    TECH.add(pr, 'tech_npc-nuke', 1)
    w.target = None
    i = len(SENT)
    w.menu_action({'menuItemId': 'tech_npc-nuke', 'actionType': 0})                    # no target: it still works, the item is used up
    assert TECH.count(pr, 'tech_npc-nuke') == 0 and w.tech.nuke and '0|A|CSTM|tech_used_NNK|-1' in texts(i), 'NPC Nuke did not start without a target'
    i = len(SENT)
    w.tech.nuke['next'] = time.time() - 0.1
    w.tech.tick(time.time())
    assert '0|n|NNK|%d' % w.hid in texts(i) and nb.d['hp'] + nb.d['shield'] - nb.hp - nb.shield == 100000
    assert nfar.hp == nfar.d['hp'] and nfar.shield == nfar.d['shield'], 'an alien outside the radius took damage'
    assert w.tech.nuke['remaining'] == 5
    # Frost Field: those nearby are slowed and take light damage
    TECH.add(pr, 'tech_frost-field', 1)
    w.menu_action({'menuItemId': 'tech_frost-field', 'actionType': 0})
    w.tech.next_tick = 0
    w.tech.tick(time.time())
    assert abs(nb.effect.slow() - 0.3) < 1e-9
    # Anti-AI Emergency Reserves: an alien cannot bring health below 1
    TECH.add(pr, 'tech_anti-ai-emergency-reserves', 1)
    w.menu_action({'menuItemId': 'tech_anti-ai-emergency-reserves', 'actionType': 0})
    g.update(hitPoints=100, shield=0)
    nb.engaged = True
    w.npc_shoot(nb, time.time()); w.npc_hit_flush(nb)
    assert g['hitPoints'] == 1 and not w.hero_dead
    # Anti-Mine Transmitter: an alien's mine does not trigger
    TECH.add(pr, 'tech_anti-mine-transmitter', 1)
    w.menu_action({'menuItemId': 'tech_anti-mine-transmitter', 'actionType': 0})
    w.items.mines['NPC2'] = dict(loot=ACM, x=hx, y=hy, owner=nb.id, armed_at=0, end_time=time.time() + 60)
    w.items.tick(time.time())
    assert 'NPC2' in w.items.mines
    w.items.mines.clear()
    # Speed Burst: at least 1,800 speed for 2 s
    TECH.add(pr, 'tech_speed-burst', 1)
    w.menu_action({'menuItemId': 'tech_speed-burst', 'actionType': 0})
    assert pr.mods().get('floor_speed') == 1800
    # Burning Trail: a charge behind; 40,000 when an alien approaches
    w.npcs.clear()
    TECH.add(pr, 'tech_burning-trail', 1)
    w.menu_action({'menuItemId': 'tech_burning-trail', 'actionType': 0})
    w.tech.next_tick = 0
    w.tech.tick(time.time())
    assert len(w.tech.charges) == 1
    nt = npc(hx + 50, hy, huge)
    i = len(SENT)
    w.tech.tick(time.time())
    assert '0|n|BT|%d' % nt.id in texts(i) and nt.d['hp'] + nt.d['shield'] - nt.hp - nt.shield == 40000 and not w.tech.charges
    # Explosive Charging Blob: if the ship is destroyed it explodes with the current charge
    TECH.add(pr, 'tech_explosive-charging-blob', 1)
    w.menu_action({'menuItemId': 'tech_explosive-charging-blob', 'actionType': 0})
    i = len(SENT)
    before = nt.hp + nt.shield
    w.tech.on_death()
    assert 50000 <= before - (nt.hp + nt.shield) < 60000 and 73 in [v['modifier'] for v in since(i, 'VisualModifierCommand')]
    assert not w.tech.active('tech_frost-field') and pr.d['technology_state']['tech_explosive-charging-blob']['ready'] > time.time()
    # Versus Laser Overdrive: only on Vortex of Greed maps (none)
    TECH.add(pr, 'tech_versus-laser-overdrive', 1)
    w.menu_action({'menuItemId': 'tech_versus-laser-overdrive', 'actionType': 0})
    assert TECH.count(pr, 'tech_versus-laser-overdrive') == 1 and not pr.menu_status('tech_versus-laser-overdrive')['activatable']
    w.npcs.clear()

    # on death: the jump is cancelled, the cloak ends
    w.items.jump = dict(target=5, time=time.time() + 5, cpu='equipment_extra_cpu_jp-01', start=time.time(), voucher=False)
    pr.d['cpu_hidden'] = True
    w.items.on_death()
    assert not w.items.jump and not w.items.cloaked()
    # rocket hit chance: the rocket's own (wikiwiki: R-310 70%, PLT-3030 65%), otherwise base 0.8; BDR-1211 100%; Heat-Seeking Missiles level 5
    # +10%
    for k, v in RKT.items():
        world.ITEMS['rockets'][k]['hit'] = v
    world.COMBAT['rocket_hit_chance'] = 0.8
    assert abs(w.rocket_hit('ammunition_rocket_r-310') - 0.7) < 1e-9 and w.rocket_hit('ammunition_rocket_bdr-1211') == 1.0
    assert abs(w.rocket_hit('ammunition_rocket_plt-3030') - 0.65) < 1e-9 and abs(w.rocket_hit(dcr) - 0.8) < 1e-9
    old_sk = pr.d.get('skills')
    pr.d['skills'] = {'level': {'20': 5}, 'points': 0, 'converted': 0, 'resets': 0}
    assert abs(w.rocket_hit('ammunition_rocket_r-310') - 0.77) < 1e-9, w.rocket_hit('ammunition_rocket_r-310')
    pr.d['skills'] = old_sk or {'level': {}, 'points': 0, 'converted': 0, 'resets': 0}
    print('OK: formation effects, rocket hit chance, laser properties, mines, Smart Bomb, Insta-Shield, EMP, cloaking/aiming/jump/advanced '
          'jump CPUs, actionType, technology items, rocket launcher, auto rocket and launcher, special rockets, cooldowns, auto-buy ammunition '
          '(%d messages)' % len(SENT))


if __name__ == '__main__':
    main()
