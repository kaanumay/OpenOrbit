"""Wiki audit GATE2 flow test (event gates and big PvE content; without a client, at session level):
- Permafrost Fissure (event_gates.json 'permafrost'): 45 waves over 10 maps, UFO and Ufonit boxes (Proxium; Proxium Drop Booster
  probability +25 points, Proxium Doubler twice), Subglacial CPU (builds the gate on X-1, +2 lives when open, not usable on another map),
  end rewards (a guaranteed 1 hour Proxium Drop Booster, individual boosters and 5 Booty Keys), the Proxium chain appearing in the Assembly;
- The Breach (Cold Wave 2014): Easy (77) and Hard (78, level 16) tied to the winter event, 20 lives, three waves, Easy one fifth the strength and reward, rewards;
- Devolarium Attack (starting gate): only while the "Preemptive Strike Force" quest is running, four waves, the quest's gate condition when it ends;
- Mimesis Mutiny: Byte Remnant (directly from the alien and from the chest), the Mimesis Chest's seven buffs and rules;
- Bountiful Alien CPU (Gauntlet of Plutus): the CPU's alien, maps, limits, drop chance, deletion when the event ends;
- Plutus's Space Uncertainty (a radioactive area when its shield runs out);
- Plutus' Experiments: the beacon tower, the alien by damage, the box by damage tier, Tarnom and Opitite, progress points.
No real profile or settings are used.
Usage: python -I test_wiki_gate2.py
"""
import json, os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import test_pve_modes as TP     # (a fake socket at session level; game, calendar and profile setup)
import test_event_gate as TE   # (direct world)
import settings as SET                 # noqa: E402
import assembly as ASM            # noqa: E402
import booster as BST             # noqa: E402
import world                      # noqa: E402
import event_maps as EVT     # noqa: E402
import event_gate as EKP       # noqa: E402
import event_calendar as CAL               # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_weekend_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)

SET.configure(path=False)
G = EKP.GATES
CPU = 'ammunition_ggportal_permafrost-fissure-cpu'
PROXIUM = 'resource_collectable_proxium'


class Fixed:
    """Pins random.random to a fixed value (inside the block)."""
    def __init__(self, v):
        self.v = v

    def __enter__(self):
        self.old = random.random
        random.random = lambda: self.v

    def __exit__(self, *a):
        random.random = self.old


def flush(w, secs=0.5):
    """If the world's loop is not running, runs the timers (the death reward after 0.3 s) one step."""
    time.sleep(secs)
    with w.lock:
        w.step(time.time())


def alien(gate, wave, name):
    w = next(w for w in G[gate]['waves'] if w['name'] == wave)
    return next(a for a in w['alien_spawns'] if a['name'] == name)


def wave_count(gate, wave, name):
    w = next(w for w in G[gate]['waves'] if w['name'] == wave)
    idx = [i for i, a in enumerate(w['alien_spawns']) if a['name'] == name]
    return sum(c for grp in w['groups'] for i, c in grp if i in idx)


# ------------------------------------------------------------------ Permafrost Fissure
def permafrost_data():
    g = G['permafrost']
    assert g['entry'] == 'X-1' and g['maps'] == [228] and {w['map'] for w in g['waves']} == {228}
    assert g['rule'] == dict(cpu=CPU, cpu_hp=2) and g['event'] is None and len(g['waves']) == 45
    assert [w['name'] for w in g['waves']] == [str(i) for i in range(1, 46)]
    assert all(len(w['groups']) == 1 for w in g['waves'])            # all the aliens in the same wave together (wiki "Spawn Group")
    # total aliens per map (fandom: 62/70/74/79/47/51/73/73/106/147; the wave lists of the third and seventh map are 71 and 74)
    spans = [(1, 5), (6, 10), (11, 14), (15, 18), (19, 22), (23, 25), (26, 29), (30, 33), (34, 37), (38, 45)]
    tot = [sum(c for w in g['waves'][a - 1:b] for grp in w['groups'] for _, c in grp) for a, b in spans]
    assert tot == [62, 70, 71, 79, 47, 51, 74, 73, 106, 147], tot
    # wave contents (the fandom table)
    assert wave_count('permafrost', '1', 'Sibelonit') == 5 and wave_count('permafrost', '1', 'Devolarium') == 2
    assert wave_count('permafrost', '4', 'Uber Devolarium') == 1 and wave_count('permafrost', '5', 'Ufonit') == 1
    assert wave_count('permafrost', '18', 'Saimon') == 30 and wave_count('permafrost', '18', 'Uber Mordon') == 4
    assert wave_count('permafrost', '25', 'UFO') == 1 and wave_count('permafrost', '44', 'UFO') == 1
    assert wave_count('permafrost', '36', 'Saimon') == 40 and wave_count('permafrost', '33', 'Streuner Rocketeer') == 15
    assert wave_count('permafrost', '45', 'Streuner Rocketeer') == 1 and len(g['waves'][44]['alien_spawns']) == 1
    assert wave_count('permafrost', '27', 'Streuner Rocketeer') == 1          # wiki "Rocketeer"
    ufos = [w['name'] for w in g['waves'] if any(a['name'] == 'UFO' for a in w['alien_spawns'])]
    ufonits = [w['name'] for w in g['waves'] if any(a['name'] == 'Ufonit' for a in w['alien_spawns'])]
    assert ufos == ['25', '44'] and ufonits == ['5', '10', '14', '18', '22', '24', '29', '33', '37', '41']
    # UFO and Ufonit (fandom values) and their boxes
    u, f = alien('permafrost', '25', 'UFO'), alien('permafrost', '5', 'Ufonit')
    assert (u['hp'], u['shield'], u['damage'], u['reward']['ep']) == (10000000, 10000000, 5000, 222222)
    assert (f['hp'], f['shield'], f['damage'], f['reward']['ep']) == (60000, 50000, 1000, 6400)
    # official Turkish forum 128431: one of the ammunitions (UFO UCB-100 37.5% ...) and also Proxium (UFO 15 20%, Ufonit 7 10%)
    assert u['box']['type'] == 'PERMAFROST_AAA' and f['box']['type'] == 'PERMAFROST_AA' and u['box']['mod'] == f['box']['mod'] == 'one_of'
    assert u['box']['proxium'] and f['box']['proxium']
    assert u['box']['additional'] == [[PROXIUM, 15, 20]] and f['box']['additional'] == [[PROXIUM, 7, 10]]
    assert ['ammunition_laser_ucb-100', 20000, 37.5] in u['box']['contents'] and ['ammunition_laser_ucb-100', 10000, 2] in f['box']['contents']
    assert len(u['box']['contents']) == 5 and len(f['box']['contents']) == 5
    # end rewards: the guaranteed Proxium Drop Booster (1 hour) and the individual chances
    o = g['reward']
    assert o['items'] == [['booster_dropch-b01', 1]]
    assert {(l, n): c for l, n, c in o['chance']} == {('booster_rwrddbl-b01', 1): 0.05, ('booster_dmg-b01', 1): 0.1, ('booster_ep-b01', 1): 0.2,
                                                    ('booster_shd-b01', 1): 0.2, ('booster_hp-b01', 1): 0.1, ('booster_rep-b01', 1): 0.1,
                                                    ('resource_booty-key', 5): 0.1}
    # the NPC types are registered on the server and carry the boxes
    types = {}
    EKP.register_npcs(types)
    t = types[EKP.npc_type('permafrost', 24, next(i for i, x in enumerate(g['waves'][24]['alien_spawns']) if x['name'] == 'UFO'))]
    assert t['name'] == '-=[ UFO ]=-' and t['box']['type'] == 'PERMAFROST_AAA'
    print('Permafrost Fissure data: OK')


def proxium_box():
    """UFO / Ufonit box: the rows are drawn separately; Proxium Drop Booster +25 points, Proxium Doubler x2 (only the Proxium row)."""
    box = alien('permafrost', '5', 'Ufonit')['box']
    plain = dict(box, proxium=False)
    with Fixed(0.15):
        base = dict(EVT.roll(box))                                      # forum 128431: one of the ammunitions; Proxium 10% separate (does not come out)
        assert len(base) == 1 and PROXIUM not in base
    with Fixed(0.20):
        assert PROXIUM not in dict(EVT.roll(box)) and PROXIUM not in dict(EVT.roll(box, {}))
        got = dict(EVT.roll(box, {'proxium_chance': 0.25}))                # 10% + 25 = 35% > 20
        assert got[PROXIUM] == 7
        got = dict(EVT.roll(box, {'proxium_chance': 0.25, 'proxium': 1.0}))
        assert got[PROXIUM] == 14                                        # Proxium Doubler
        assert PROXIUM not in dict(EVT.roll(plain, {'proxium_chance': 0.25}))         # an unmarked box is not affected
    with Fixed(0.0):
        got = dict(EVT.roll(alien('permafrost', '25', 'UFO')['box'], {'proxium': 1.0}))
        assert got[PROXIUM] == 30 and len(got) == 2                                   # only Proxium doubled; one of the ammunitions
    # the profile's boosters come via mods()
    pr = TE.new_profile('px')
    assert pr.mods().get('proxium_chance', 0) == 0
    BST.add(pr, 'booster_dropch-b01', hours=3)
    BST.add(pr, 'booster_rwrddbl-b01', hours=3)
    m = pr.mods()
    assert abs(m['proxium_chance'] - 0.25) < 1e-9 and abs(m['proxium'] - 1.0) < 1e-9
    print('Permafrost Proxium box: OK')


def permafrost_session():
    CAL.configure(['x', '--event=none'])
    pr = TP.new_profile('permafrost', map_id=1)
    pr.add_ammo(CPU, 3)
    o = TP.Session(pr)
    try:
        pid = EKP.PORTAL_BASE + G['permafrost']['uid']
        extra = o.s.event_gates
        assert o.w.map_id == '1' and not o.gate(pid) and extra.allowed('permafrost') == (False, 'opened with the CPU')
        with o.w.lock:
            o.w.menu_action({'menuItemId': CPU, 'actionType': 1})
        g = o.gate(pid)
        gs = extra.gate('permafrost')
        assert g and g['designId'] == G['permafrost']['portal'] and gs['ready'] and gs['hp'] == 2 and pr.ammo(CPU) == 2
        # when open a second CPU: +2 lives (the client text "If it is already open, adds 2 lives")
        with o.w.lock:
            o.w.menu_action({'menuItemId': CPU, 'actionType': 1})
        assert gs['hp'] == 4 and pr.ammo(CPU) == 1 and o.gate(pid)                 # 2 + 2
        # gate map: move to the UFO's wave (25) and jump
        with o.w.lock:
            gs['wave'] = 24
        o.jump(pid)
        w, run = o.w, o.w.gate
        assert w.map_id == '228' and isinstance(run, EKP.Run) and run.wave()['name'] == '25' and run.wave_count() == 45
        with w.lock:
            run.t = 0
        assert TP.wait_for(lambda: run.phase == 'fight')
        with w.lock:
            while run.queue:                                          # they spawn one by one (galaxy_gates.Run.trickle)
                run.due = 0
                run.trickle(time.time())
        assert len([x for x in run.npcs if x in w.npcs]) == 12
        ns = [w.npcs[x] for x in run.npcs]
        assert sorted(n.d['name'] for n in ns).count('-=[ Saimon ]=-') == 10 and any(n.d['name'] == '-=[ UFO ]=-' for n in ns)
        # when the UFO dies a PERMAFROST_AAA box; collected with the boosters Proxium 30 (everything is drawn: 0.0)
        BST.add(pr, 'booster_rwrddbl-b01', hours=3)
        ufo = next(n for n in ns if n.d['name'] == '-=[ UFO ]=-')
        with Fixed(0.0), w.lock:
            w.hit_npc(ufo.id, 10 ** 12, 1)
        assert TP.wait_for(lambda: any(b['tip'] == 'PERMAFROST_AAA' for b in w.boxes.values()))
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'PERMAFROST_AAA')
        with Fixed(0.0):
            assert w.take_box(h) is not False
        ammo = ('ammunition_laser_ucb-100', 'ammunition_rocketlauncher_cbr', 'ammunition_rocketlauncher_ubr-100', 'ammunition_laser_rsb-75', 'ammunition_rocket_plt-2021')
        assert pr.resource(PROXIUM) == 30 and sum(1 for a in ammo if pr.ammo(a) > 0) >= 1      # Doubler: 15 x 2; one of the ammunitions (forum 128431)
        # last wave: the end reward (everything is drawn)
        with w.lock:
            for x in [x for x in run.npcs if x in w.npcs]:
                w.hit_npc(x, 10 ** 12, 1)
            gs['wave'] = 44
            run.sub, run.phase, run.t = 0, 'break', 0
            run.npcs.clear()
        assert TP.wait_for(lambda: run.phase == 'fight' and run.wave()['name'] == '45' and any(x in w.npcs for x in run.npcs))
        keys0 = pr.resource('resource_booty-key')
        with Fixed(0.0):                                  # the end reward is drawn in the world's loop: let it run until the fixed block ends
            with w.lock:
                for x in [x for x in run.npcs if x in w.npcs]:
                    w.hit_npc(x, 10 ** 12, 1)
            assert TP.wait_for(lambda: run.phase == 'done')
        assert 3500 < BST.left(pr, 'booster_dropch-b01') <= 3600                      # guaranteed: 1 hour Proxium Drop Booster
        for b in ('booster_dmg-b01', 'booster_ep-b01', 'booster_shd-b01', 'booster_hp-b01', 'booster_rep-b01'):
            assert 3500 < BST.left(pr, b) <= 3600, b
        assert 4 * 3600 - 100 < BST.left(pr, 'booster_rwrddbl-b01') <= 4 * 3600      # 3 hours (Doubler) + a 5% chance of a 1 hour reward
        assert pr.resource('resource_booty-key') == keys0 + 5
        assert not gs['ready'] and gs['done'] == 1 and extra.allowed('permafrost') == (False, 'opened with the CPU')
    finally:
        o.stop()
    print('Permafrost Fissure session: OK')


def cpu_wrong_map():
    """The Subglacial CPU is used only on the entry map (X-1); it is not spent on another map."""
    CAL.configure(['x', '--event=none'])
    pr = TP.new_profile('permafrost2', map_id=5)
    pr.add_ammo(CPU, 1)
    o = TP.Session(pr)
    try:
        assert o.w.map_id == '5'
        with o.w.lock:
            o.w.menu_action({'menuItemId': CPU, 'actionType': 1})
        assert pr.ammo(CPU) == 1 and not o.s.event_gates.gate('permafrost')['ready']
    finally:
        o.stop()
    print('Subglacial CPU wrong map: OK')


def proxium_chain():
    """Because it is the source of Proxium, the Proxium / Duothrin / Trittothrin / Quadrothrin recipes are visible in the Assembly."""
    for loot in (PROXIUM, 'resource_collectable_duothrin', 'resource_collectable_trittothrin', 'resource_collectable_quadrothrin'):
        assert loot not in ASM.NO_SOURCE, loot
    pr = TE.new_profile('asm')
    vis = set(ASM.event_recipes(pr))
    for r in ('recipe_blueprint-green-booty-key-20', 'recipe_blueprint-u-lf-4', 'recipe_blueprint-extra-energy-500', 'recipe_blueprint-rsb75-40k',
              'recipe_blueprint-glacial-fragment', 'recipe_blueprint-subglacial-cpu'):
        assert r in vis, r
    print('Proxium chain Assembly: OK')


# ------------------------------------------------------------------ The Breach (Cold Wave 2014)
def breach_data():
    for key, easy in (('breach_easy', True), ('breach', False)):
        g = G[key]
        f = 0.2 if easy else 1.0
        assert g['event'] == 'winter' and g['hp'] == 20 and g['maps'] == [77 if easy else 78] and g['portal'] == 22    # the client's "Breach" portal
        assert g['gate_kind'] == ('COLDWAVE_EASY' if easy else 'COLDWAVE_HARD')
        assert [w['name'] for w in g['waves']] == ['1', '2', '3'] and all(len(w['groups']) == 1 for w in g['waves'])
        assert wave_count(key, '1', 'Icy') == 20 and wave_count(key, '1', 'Ice Meteoroid') == 2
        assert wave_count(key, '2', 'Icy') == 30 and wave_count(key, '2', 'Super Ice Meteoroid') == 1 and wave_count(key, '2', 'Ice Meteoroid') == 2
        assert wave_count(key, '3', 'Skoll') == 1 and wave_count(key, '3', 'Ice Meteoroid') == 1 and wave_count(key, '3', 'Super Ice Meteoroid') == 1   # forum 148945
        icy = alien(key, '1', 'Icy')
        assert (icy['hp'], icy['shield'], icy['damage']) == (int(100000 * f), int(80000 * f), int(2000 * f))
        assert icy['reward']['ep'] == int(6400 * f)
        skylab = alien(key, '3', 'Skoll')
        assert skylab['hp'] == int(15000000 * f) and skylab['reward']['ep'] == int(2000000 * f)
        assert alien(key, '1', 'Ice Meteoroid').get('aggressive') is False
    e, h = G['breach_easy']['reward'], G['breach']['reward']
    assert (e['ep'], e['honor'], e['uridium']) == (3000000, 100000, 5000) and (h['ep'], h['honor'], h['uridium']) == (9000000, 300000, 20000)
    assert ['ammunition_specialammo_r-ic3', 300] in e['items'] and ['resource_collectable_indoctrineoil', 5] in e['items']
    assert ['equipment_weapon_laser_lf-4-pd', 1] in e['items'] and ['equipment_weapon_laser_lf-4-md', 1] not in e['items']
    assert ['ammunition_specialammo_r-ic3', 300] in h['items'] and ['resource_collectable_indoctrineoil', 15] in h['items']
    assert ['equipment_weapon_laser_lf-4-md', 1] in h['items'] and ['pet_designs_pet-phoenix', 1] in h['items']
    assert G['breach']['rule'] == {'level': 16, 'period': [['12-11', '01-01']]} and G['breach_easy']['rule'] == {'period': [['12-11', '01-01']]}   # forum 134831
    print('The Breach data: OK')


def breach_rules():
    pr = TE.new_profile('breach')
    pr.d['pilot']['level'] = 15
    extra = EKP.EventGates(pr, lambda s: None)
    CAL.configure(['x', '--event=none'])
    assert extra.allowed('breach_easy') == (False, 'no event') and extra.allowed('breach') == (False, 'no event')
    CAL.configure(['x', '--event=none,winter'])
    assert extra.allowed('breach_easy')[0] and extra.allowed('breach') == (False, 'level 16 required')       # only Easy up to 15
    pr.d['pilot']['level'] = 16
    assert extra.allowed('breach')[0] and extra.allowed('breach_easy')[0]                                  # 16+ can choose both
    # both portals on X-1 (ids 8 and 9)
    ids = {p['gateId'] for p in extra.entry_portals(1, None)}
    assert {EKP.PORTAL_BASE + 8, EKP.PORTAL_BASE + 9} <= ids
    # when the lives run out 20 lives drop
    extra.enter('breach')
    assert extra.gate('breach')['hp'] == 20
    CAL.configure(['x', '--event=none'])
    print('The Breach rules: OK')


def breach_complete():
    """Easy gate: the end reward (EP, honor, uridium, R-IC3, Indoctrine Oil, Paritydrill LF-4)."""
    CAL.configure(['x', '--event=none,winter'])
    pr = TE.new_profile('breach2')
    extra = EKP.EventGates(pr, lambda s: None)
    extra.m = TE.shop(pr)
    extra.enter('breach_easy')
    ep0, honor0, uri0 = pr.d['pilot']['ep'], pr.d['pilot']['honor'] if 'honor' in pr.d['pilot'] else 0, pr.d['pilot']['uridium']
    extra.finish('breach_easy')
    assert pr.d['pilot']['ep'] >= ep0 + 3000000 and pr.d['pilot']['uridium'] >= uri0 + 5000
    assert pr.ammo('ammunition_specialammo_r-ic3') >= 300 and pr.resource('resource_collectable_indoctrineoil') >= 5
    assert not extra.gate('breach_easy')['ready'] and extra.gate('breach_easy')['done'] == 1
    CAL.configure(['x', '--event=none'])
    print('The Breach completion: OK')


# ------------------------------------------------------------------ Devolarium Attack
def initial_data():
    g = G['start']
    assert g['maps'] == [223] and g['gate_kind'] == 'STARTER_GATE' and g['rule'] == {'quest': 20012} and g['entry'] == 'X-1'
    assert [w['name'] for w in g['waves']] == ['1', '2', '3', '4'] and all(len(w['groups']) == 1 for w in g['waves'])
    assert wave_count('start', '1', 'Streuner') == 5 and wave_count('start', '1', 'Boss Streuner') == 1
    assert wave_count('start', '2', 'Lordakia') == 5 and wave_count('start', '2', 'Boss Lordakia') == 1 and wave_count('start', '2', 'Boss Saimon') == 1
    assert wave_count('start', '3', 'Saimon') == 4 and wave_count('start', '3', 'Mordon') == 1
    assert wave_count('start', '4', 'Boss Saimon') == 3 and wave_count('start', '4', 'Devolarium') == 1
    d = alien('start', '4', 'Devolarium')
    assert d['hp'] == 50000 and d['shield'] == 0 and d['damage'] == 1000                 # x1 but half health, no shield, 1,000 per hit
    assert alien('start', '1', 'Streuner')['hp'] == 800
    o = g['reward']
    assert o['uridium'] == 5000 and sorted(o['items']) == sorted([['ammunition_laser_rsb-75', 300], ['equipment_weapon_laser_lf-2', 1],
                                                                  ['resource_logfile', 2]])
    print('Devolarium Attack data: OK')


def initial_quest():
    """Entered only while "Preemptive Strike Force" (20012) is running; when the gate ends the quest's gate condition (FINISH_STARTER_GATE) is filled."""
    CAL.configure(['x', '--event=none'])
    pr = TE.new_profile('start')
    extra = EKP.EventGates(pr, lambda s: None)
    extra.m = TE.shop(pr)
    pr.d.setdefault('quests', {}).setdefault('active', {})
    assert extra.allowed('start') == (False, 'quest required')
    assert not any(p['gate'] == 'start' for p in extra.entry_portals(1, None))
    pr.d['quests']['active']['20012'] = {}
    assert extra.allowed('start')[0] and any(p['gate'] == 'start' and p['target'] == 223 for p in extra.entry_portals(1, None))
    # the portal's place: the wiki's X-1 coordinate per company (MMO 125/85, EIC 80/85, VRU 80/50; 100 units)
    assert G['start']['position'] == {'1': [12500, 8500], '2': [8000, 8500], '3': [8000, 5000]}
    for fid, map_id, xy in ((1, 1, (12500, 8500)), (2, 5, (8000, 8500)), (3, 9, (8000, 5000))):          # the company's X-1 map
        pr.d['pilot']['factionId'] = fid
        p = next(p for p in extra.entry_portals(map_id, None) if p['gate'] == 'start')
        assert (p['x'], p['y']) == xy, (fid, p['x'], p['y'])
    seen = []
    pr.ach = lambda kind, **kw: seen.append((kind, kw))
    extra.enter('start')
    extra.finish('start')
    assert ('gate', {'type': 'STARTER_GATE'}) in seen
    assert pr.ammo('ammunition_laser_rsb-75') >= 300 and pr.d['pilot']['uridium'] >= 10 ** 7 + 5000
    import quest_tracker as GT
    cond = {'type': 68, 'matches': [], 'subConditions': []}
    assert GT.measure(cond, 'gate', {'type': 'STARTER_GATE'}) == 1 and GT.measure(cond, 'gate', {'type': 'BIRTHDAY'}) == 0
    print('Devolarium Attack quest: OK')


# ------------------------------------------------------------------ Mimesis Mutiny: Byte Remnant and Mimesis Chest
def mimesis_byte():
    import mimesis as MM
    BYTE = MM.BYTE
    assert BYTE == 'resource_collectable_byte-remnant'
    T = MM.D['kinds']
    # wiki aliens: the destruction reward Byte Remnant (per kind; with the cargo box), the one in the box also (half; for elites [half, all])
    assert T['mm_assailant']['byte'] == 4 and T['mm_hardy']['byte'] == 20 and T['mm_piercing']['byte'] == 70 and T['mm_obscured']['byte'] == 90
    assert T['mm_medic']['byte'] == 17 and not T['mm_turret'].get('byte') and not T['mm_inspirit'].get('byte')
    assert world.CFG['types']['mm_hardy']['extra_reward'] == {BYTE: 20} and 'extra_reward' not in world.CFG['types']['mm_turret']
    assert T['mm_hardy']['box']['guaranteed'] == [[BYTE, 10]] and T['mm_hardy']['box']['type'] == 'MIMESIS_AI_HARDY_BOX'
    assert T['mm_piercing']['box']['guaranteed'] == [[BYTE, [35, 70]]] and T['mm_obscured']['box']['guaranteed'] == [[BYTE, [45, 90]]]
    assert T['mm_piercing']['box']['contents'] and T['mm_obscured']['box']['type'] == 'MIMESIS_AI_BOSS_BOX'
    CAL.configure(['x', '--event=none'])
    pr = TE.new_profile('mm1')
    w = TE.world(pr, '1-5')
    try:
        with w.lock:
            n = w.spawn_npc_at('mm_hardy', 1000, 1000)
            TE.kill(w, n)
        flush(w)
        # the alien's own reward in the cargo box (report 2026-10-27: when collected), 10 more in the Mimesis box
        assert pr.resource(BYTE) == 0
        flush(w, 1.0)                                                   # the cargo box after 1.2 s
        h = next(h for h, b in w.boxes.items() if b.get('extra') == {BYTE: 20})
        assert w.take_box(h) is not False and pr.resource(BYTE) == 20
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'MIMESIS_AI_HARDY_BOX')
        with Fixed(0.99):                                               # no buff
            assert w.take_box(h) is not False
        assert pr.resource(BYTE) == 30                                  # 10 more from the box
    finally:
        w.stop()
    print('Mimesis Byte Remnant: OK')


def mimesis_chest():
    import mimesis_chest as MCH
    D = MCH.D
    assert D['probability'] == 0.3 and [e['name'] for e in D['effects']] == ['Heal', 'Flux', 'Heal Field', 'Frost Field', 'Revenge', 'Shield', 'Assimilate']
    assert abs(sum(e['probability'] for e in D['effects']) - 1.0) < 1e-9
    by = {e['name']: e for e in D['effects']}
    assert by['Heal']['hp'] == 120000 and by['Shield']['shield'] == 80000 and by['Heal Field']['hp'] == 50000 and by['Heal Field']['radius'] == 500
    assert by['Flux']['duration_sec'] == 15 and by['Flux']['speed'] == 0.1 and by['Revenge']['duration_sec'] == by['Assimilate']['duration_sec'] == 10
    with Fixed(0.99):
        assert MCH.pick() is None                                       # 30%: 0.99 does not come out
    with Fixed(0.0):
        assert MCH.pick() in D['effects']                               # falls into the 30%; which one: weighted by probability
    pr = TE.new_profile('mm2')
    w = TE.world(pr, '1-5')
    g = pr.d['ship']
    try:
        g['hitMax'], g['shieldMax'] = 300000, 200000
        # Heal / Shield / Heal Field
        g['hitPoints'], g['shield'] = 1000, 0
        assert MCH.apply(w, by['Heal']) and g['hitPoints'] == 121000
        g['hitPoints'] = 299000
        MCH.apply(w, by['Heal'])
        assert g['hitPoints'] == 300000                                 # does not exceed the maximum health
        assert MCH.apply(w, by['Heal']) == []                           # full: no healing
        MCH.apply(w, by['Shield'])
        assert g['shield'] == 80000
        g['hitPoints'] = 1000
        MCH.apply(w, by['Heal Field'])
        assert g['hitPoints'] == 51000
        g['shieldMax'] = 0
        g['shield'] = 0
        assert MCH.apply(w, by['Shield']) == [] and g['shield'] == 0    # gives nothing without a shield generator
        # Flux: 15 s +10% speed; the same effect does not stack, its duration is renewed; it stacks with the other effects
        MCH.apply(w, by['Flux'])
        MCH.apply(w, by['Flux'])
        assert len([e for e in w.hero_effects.get('skill') if e['source'] == 'mimesis_chest:flux']) == 1
        assert abs(w.hero_effects.mods().get('speed', 0) - 0.1) < 1e-9
        # with the effect of the Revenge (reflect) and Assimilate (absorb) ship abilities; they stand together
        MCH.apply(w, by['Revenge'])
        MCH.apply(w, by['Assimilate'])
        assert w.hero_effects.ability('mirror') and w.hero_effects.ability('absorb_hp')
        assert len(w.hero_effects.get('skill')) == 3
        # if the same ship ability is already active it does not trigger (wiki)
        import ship_ability as SA
        n0 = len(w.hero_effects.get('skill'))
        old = SA.is_active
        SA.is_active = lambda p, item, now: True
        try:
            assert MCH.apply(w, by['Revenge']) == [] and len(w.hero_effects.get('skill')) == n0
        finally:
            SA.is_active = old
        # Frost Field: the technology's effect (for the duration)
        msgs = MCH.apply(w, by['Frost Field'])
        assert msgs and getattr(w, '_chest_freeze', 0) > time.time()
        w._chest_freeze = 0
    finally:
        w.stop()
    # when the box is collected 30%: a buff on top of the reward (only Mimesis boxes)
    pr2 = TE.new_profile('mm3')
    w2 = TE.world(pr2, '1-5')
    try:
        pr2.d['ship']['hitPoints'] = 1000
        pr2.d['ship']['hitMax'] = 300000
        with w2.lock:
            n = w2.spawn_npc_at('mm_assailant', 1000, 1000)
            TE.kill(w2, n)
        h = next(h for h, b in w2.boxes.items() if b['tip'] == 'MIMESIS_AI_ASSAILANT_BOX')
        old_choices, random.choices = random.choices, lambda rows, weights=None, **kw: [rows[0]]      # the effect that came out: the first (Heal)
        try:
            with Fixed(0.0):                                            # falls within the 30%
                w2.take_box(h)
        finally:
            random.choices = old_choices
        assert pr2.d['ship']['hitPoints'] > 100000
    finally:
        w2.stop()
    print('Mimesis Chest: OK')


# ------------------------------------------------------------------ Bountiful Alien CPU (Gauntlet of Plutus)
def bountiful():
    import combat_items as CIT
    import event_end as ES
    easy, normal = 'ammunition_specialammo_bountiful-alien-cpu-easy', 'ammunition_specialammo_bountiful-alien-cpu-normal'
    for loot, maps in ((normal, ['X-5', 'X-6', 'X-7', 'X-8']), (easy, ['X-3', 'X-4', 'X-5'])):
        c = CIT.ALIEN_CPUS[loot]
        assert c['maps'] == maps and c['event'] == 'plutus' and c['npc_limit'] == 250 and c['cooldown_group'] == 56
    assert G['plutus']['cpu']['base'] == 0.05 and G['plutus']['cpu']['jig_increment'] == 0.005
    # Aura Dun Jig's kind raises the chance per Jig; the CPU's alien and its box (on Normal LF-PX01 and SG3N-PX01 too)
    jig = next(a for w in G['plutus']['waves'] for a in w['alien_spawns'] if a['name'] == 'Aura Dun Jig')
    assert jig['cpu_increase'] == 0.005
    bn, be = G['plutus']['extra_kinds']['bountiful'], G['plutus_easy']['extra_kinds']['bountiful']
    assert bn['display_name'] == '-=[ Bountiful Lac Lion ]=-' and bn['box']['mod'] == 'one_of'
    assert len(bn['box']['contents']) == len(be['box']['contents']) + 2
    CAL.configure(['x', '--event=none,plutus'])
    pr = TE.new_profile('bf')
    pr.add_ammo(easy, 3)
    w = TE.world(pr, '1-5')
    try:
        now = time.time()
        with w.lock:
            w.items.alien_cpu(easy, now)
        assert pr.ammo(easy) == 2
        cpu_n = [n for n in w.npcs.values() if getattr(n, 'cpu', False)]
        assert len(cpu_n) == 1 and cpu_n[0].d['name'] == '-=[ Bountiful Lac Lion ]=-'
        with w.lock:
            w.items.alien_cpu(easy, now + 100)                           # the CPU's alien is alive: a second cannot be used
        assert pr.ammo(easy) == 2
        with w.lock:
            TE.kill(w, cpu_n[0])
        assert TP.wait_for(lambda: any(b['tip'] == 'GOP_EASY_BOX' for b in w.boxes.values()))
    finally:
        w.stop()
    pr2 = TE.new_profile('bf2')
    pr2.add_ammo(easy, 1)
    w2 = TE.world(pr2, '1-1')                                           # X-1: Easy only on X-3..X-5 and the combat maps
    try:
        with w2.lock:
            w2.items.alien_cpu(easy, time.time())
        assert pr2.ammo(easy) == 1 and not any(getattr(n, 'cpu', False) for n in w2.npcs.values())
    finally:
        w2.stop()
    CAL.configure(['x', '--event=none'])
    pr3 = TE.new_profile('bf3')
    pr3.add_ammo(easy, 1)
    w3 = TE.world(pr3, '1-5')
    try:
        with w3.lock:
            w3.items.alien_cpu(easy, time.time())
        assert pr3.ammo(easy) == 1                                      # no event
    finally:
        w3.stop()
    # the CPU chance in the end reward: base 5% + 0.5% per killed Aura Dun Jig
    CAL.configure(['x', '--event=none,plutus'])
    pr4 = TE.new_profile('bf4')
    extra = EKP.EventGates(pr4, lambda s: None)
    extra.m = TE.shop(pr4)
    extra.enter('plutus')
    with Fixed(0.99):
        extra.finish('plutus')
    assert pr4.ammo(normal) == 0
    extra.enter('plutus')
    extra.gate('plutus')['cpu_increase'] = 0.005 * 10
    with Fixed(0.09):                                                   # 5% + 10 x 0.5% = 10%
        extra.finish('plutus')
    assert pr4.ammo(normal) == 1 and 'cpu_increase' not in extra.gate('plutus')
    # the CPUs are deleted when the event ends (wiki: "Use your Bountiful Alien CPUs before the event ends")
    pr4.add_ammo(easy, 2)
    end = ES.EventEnd(pr4, extra.m, lambda s: None)
    end.tick(time.time())                                              # the event is running: the period is saved
    assert pr4.ammo(easy) == 2
    CAL.configure(['x', '--event=none'])
    end.tick(time.time())
    assert pr4.ammo(easy) == 0 and pr4.ammo(normal) == 0
    print('Bountiful Alien CPU: OK')


# ------------------------------------------------------------------ Plutus: Space Uncertainty
def radioactive():
    CAL.configure(['x', '--event=none,plutus'])
    pr = TE.new_profile('rad')
    extra = EKP.EventGates(pr, lambda s: None)
    extra.m = TE.shop(pr)
    extra.enter('plutus_easy')
    gs = extra.gate('plutus_easy')
    gs['wave'] = len(gs['order']) - 1
    w = world.World(pr, TE.send, lambda s: None, 455, None)
    w.hero = world.Mover(5000, 3000)
    w.grant = extra.m.reward
    try:
        run = EKP.Run(extra, w, 'plutus_easy')
        spec = G['plutus_easy']['waves'][-1]['alien_spawns'][1]['radioactive']
        assert spec['duration_sec'] == 10 and spec['damage_per_sec'] == 20000 and spec['circle'] == 3 and spec['radius'] == 600 and spec['cooldown_sec'] == 45
        assert G['plutus']['waves'][-1]['alien_spawns'][1]['radioactive']['damage_per_sec'] == 40000
        run.t = 0
        with w.lock:
            run.tick(time.time())
        assert run.phase == 'fight'
        boss = w.npcs[next(iter(run.keep))]
        assert boss.d['radioactive'] == spec
        with w.lock:
            for x in [x for x in run.npcs if x not in run.keep]:
                TE.kill(w, w.npcs[x])
        assert boss.shield > 0
        g = pr.d['ship']
        TE.SENT.clear()
        with w.lock:
            run.tick(time.time())
            assert run.rad is None                                      # no area while the shield lasts
            boss.shield = 0
            run.tick(time.time())
            r = run.rad
            assert r and len(r['circles']) == 3
            pois = [f for n, f in TE.SENT if n == 'MapAddPOICommand']
            assert len(pois) == 3 and all(f['shapeCoordinates'][2] == 600 for f in pois)
            # if you are outside the pulse damages (no more than 25% of the maximum health), in the circle you heal
            g['hitMax'], g['hitPoints'], g['shield'] = 116000, 116000, 0
            run.tick(r['next'] + 0.01)
            assert g['hitPoints'] == 116000 - 20000
            cx, cy = r['circles'][0]
            w.hero = world.Mover(int(cx), int(cy))
            g['hitPoints'] = 1000
            run.tick(r['next'] + 1.02)
            assert g['hitPoints'] == 21000
            g['hitMax'], g['hitPoints'] = 40000, 40000                  # pulse cap: 25%
            w.hero = world.Mover(100, 100)
            run.tick(r['next'] + 2.03)
            assert g['hitPoints'] == 40000 - 10000
            run.tick(r['end_time'] + 0.01)
            assert run.rad is None and abs(run.rad_next - (r['end_time'] + 45)) < 1.0
            assert len([1 for n, f in TE.SENT if n == 'MapRemovePOICommand']) == 3
            # no new area while on cooldown
            run.tick(run.rad_next - 1)
            assert run.rad is None
            run.tick(run.rad_next + 0.01)
            assert run.rad is not None
    finally:
        w.stop()
    CAL.configure(['x', '--event=none'])
    print('Plutus Space Uncertainty: OK')


# ------------------------------------------------------------------ Plutus' Experiments
def experiment_data():
    import plutus_experiments as PEX
    Dd = PEX.D
    R = Dd['risks']
    assert list(R) == ['low', 'medium', 'high'] and [len(R[k]['boxes']) for k in R] == [12, 13, 8]
    assert [R[k]['cooldown_sec'] for k in R] == [1200, 1200, 1800] and [R[k]['map_class'] for k in R] == ['X-1', 'X-5', '4-4']
    assert Dd['fire_sec'] == 120 and Dd['wave_sec'] == 45 and PEX.EVENT == 'plutus'      # forum 143093: 45 s
    # the alien's total health = the upper limit of the last tier that alien can drop
    tot = lambda k: [a['hp'] + a['shield'] for a in R[k]['alien_spawns']]
    assert tot('low') == [4800000, 12000000, 14000000, 24000000, 36000000]
    assert tot('medium') == [24000000, 48000000, 72000000, 120000000, 180000000] and tot('high')[0] == 144000000 and tot('high')[1] >= 144000000
    # box table (wiki): the first and last tiers, extras
    lo, me, hi = R['low']['boxes'], R['medium']['boxes'], R['high']['boxes']
    assert (lo[0]['type'], lo[0]['from_'], lo[0]['e'], lo[0]['pp'], lo[0]['guaranteed']) == ('BEACON_LOW_RISK_BOX_0', 10000, 200000, 50, [['resource_collectable_tarnom', 10]])
    assert (lo[-1]['type'], lo[-1]['pp'], lo[-1]['guaranteed']) == ('BEACON_LOW_RISK_BOX_11', 32010, [['resource_collectable_tarnom', 2887]])
    assert [x[0] for x in lo[0]['chance']] == [] and [x[0] for x in lo[1]['chance']] == ['ship_hecate']
    assert (me[0]['type'], me[0]['pp'], me[0]['guaranteed']) == ('BEACON_MED_RISK_BOX_0', 50, [['resource_collectable_tarnom', 5]])
    assert me[-1]['pp'] == 32010 and ['resource_collectable_opitite', 577] in me[-1]['guaranteed'] and ['resource_collectable_tarnom', 2887] in me[-1]['guaranteed']
    assert {x[0] for x in me[-1]['chance']} == {'tech_battle-repair-bot2', 'tech_shield-backup2', 'ship_hecate', 'ship_hecate_design_hecate-dusklight'}
    assert (hi[0]['type'], hi[0]['pp'], hi[0]['guaranteed']) == ('BEACON_HIGH_RISK_BOX_1', 207, [['resource_collectable_opitite', 10]])
    assert hi[-1]['type'] == 'BEACON_HIGH_RISK_BOX_8' and hi[-1]['pp'] == 50000 and hi[-1]['e'] is None
    assert ['tech_battle-repair-bot2', 1] in hi[-1]['guaranteed'] and ['tech_shield-backup2', 1] in hi[-1]['guaranteed'] and ['resource_collectable_opitite', 4000] in hi[-1]['guaranteed']
    assert all(b['guaranteed'][0][0] == 'resource_collectable_opitite' for b in hi) and not any(b['guaranteed'][0][0].endswith('tarnom') for b in hi)   # High: only Opitite
    assert [(r['points'], r['reward'][0][0]) for r in Dd['point_exchange']] == [
        (1000, 'ammunition_laser_spacecup_group-d'), (5000, 'resource_ore_seprom'), (10000, 'ammunition_laser_spacecup_group-c'),
        (20000, 'booster_dmg-dlb'), (50000, 'tech_npc-nuke')]
    assert [k for k, n in Dd['point_exchange'][3]['reward']] == [] or Dd['point_exchange'][3]['reward'] == [['booster_dmg-dlb', 96], ['booster_shd-dlb', 96]]
    # tier and alien selection
    assert PEX.tier('low', 5000) is None and PEX.tier('low', 150000)['type'] == 'BEACON_LOW_RISK_BOX_0'
    assert PEX.tier('low', 3000000)['type'] == 'BEACON_LOW_RISK_BOX_4' and PEX.tier('low', 10 ** 9)['type'] == 'BEACON_LOW_RISK_BOX_11'
    assert PEX.tier('medium', 100000) is None and PEX.tier('medium', 200000)['type'] == 'BEACON_MED_RISK_BOX_0'
    assert PEX.tier('high', 144000001)['type'] == 'BEACON_HIGH_RISK_BOX_8'
    assert [PEX.stage('low', d) for d in (0, 499999, 500000, 1500000, 3000000, 10 ** 9)] == [0, 0, 1, 2, 3, 4]
    assert PEX.stage('high', 5000000) == 1 and PEX.stage('high', 10 ** 9) == 2
    for k, r in R.items():
        for i in range(len(r['alien_spawns'])):
            assert PEX.type_name(k, i) in world.CFG['types']
    assert world.CFG['types'][PEX.BEACON]['speed'] == 0 and not world.CFG['types'][PEX.BEACON]['aggressive']
    # since it is the source of Tarnom and Opitite, 13 recipes are visible in the Assembly
    for loot in ('resource_collectable_tarnom', 'resource_collectable_opitite'):
        assert loot not in ASM.NO_SOURCE
    vis = set(ASM.event_recipes(TE.new_profile('asm2')))
    tarnom = [k for k, r in ASM.T.items() if 'resource_collectable_tarnom' in r['parts']]
    opitite = [k for k, r in ASM.T.items() if 'resource_collectable_opitite' in r['parts']]
    assert len(tarnom) == 6 and len(opitite) == 7 and set(tarnom + opitite) <= vis
    print('Plutus Experiments data: OK')


def experiment_flow():
    import plutus_experiments as PEX
    CAL.configure(['x', '--event=none,plutus'])
    pr = TE.new_profile('experiment')
    w = TE.world(pr, '1-1')
    pd = PEX.PlutusExperiment(pr, TE.shop(pr), lambda s: None)
    w.kill_hooks.append(lambda w_, n, x, y: pd.on_kill(w_, n, x, y))
    box_msgs = []
    try:
        t0 = time.time()
        assert PEX.risk_of(w, 1) == 'low' and pd.attach(w) == []
        msgs = pd.tick(t0)
        e = pd.enc
        beacon = w.npcs[e['tower']]
        assert beacon.tip == PEX.BEACON and e['risk'] == 'low' and pr.d['plutus_experiment']['last']['low'] == t0
        assert msgs and pd.tick(t0 + 1) == [] and pd.enc is e                    # no second tower while on cooldown/tower
        # cooldown: the remaining time on the re-entered map
        assert pd.cooldown_left('low', t0 + 60) == 1140 and pd.cooldown_left('low', t0 + 1200) == 0
        msgs = pd.attach(w) if False else []
        # first shot: Plutus's message; hint at 10 s; warning at 30 s; alien at 35 s
        with w.lock:
            w.hit_npc(beacon.id, 800000, 1)
            w.hit_npc(beacon.id, 10 ** 12, 1)                                   # the tower does not get destroyed (the damage counts, its health refills)
        assert beacon.alive and beacon.hp == beacon.d['hp'] and beacon.dealt == 800000 + 10 ** 12
        with w.lock:
            beacon.dealt = 800000
        t1 = t0 + 10
        assert any('first_shot' in str(m) for m in pd.tick(t1)) and e['first'] == t1
        assert any('10_sec' in str(m) for m in pd.tick(t1 + 10))
        assert any('35_sec' in str(m) for m in pd.tick(t1 + 35))          # forum 143093: the 35th second of the 45 s counter
        assert e['alien'] is None
        pd.tick(t1 + 46)
        alien_ = w.npcs[e['alien']]
        assert alien_.tip == PEX.type_name('low', 1) and 'Boss Saimon Aberration' in alien_.d['name']          # 800,000 >= 500,000: the second step
        assert beacon.id not in w.npcs and alien_.gate and alien_.hunt and alien_.d['hp'] + alien_.d['shield'] == 12000000
        # 3,000,000 damage -> the 2,000,001-4,800,000 tier (BEACON_LOW_RISK_BOX_4); then kill
        with w.lock:
            w.hit_npc(alien_.id, 3000000, 1)
            alien_.hp, alien_.shield = 1, 0
            w.hit_npc(alien_.id, 5, 1)
        flush(w)
        assert not alien_.alive and alien_.dealt == 3000001                    # dealt damage: the last hit counts the 1 HP left
        h = next(h for h, b in w.boxes.items() if b['tip'] == 'BEACON_LOW_RISK_BOX_4')
        tarnom0 = pr.resource('resource_collectable_tarnom')
        assert w.take_box(h) is not False
        assert pr.resource('resource_collectable_tarnom') == tarnom0 + 297 and pr.d['plutus_experiment']['pp'] == 3298
        assert pr.ammo('ammunition_laser_spacecup_group-d') == 15000            # 1,000 point threshold (CC-D)
        pd.tick(t1 + 40)
        assert pd.enc is None                                                   # the alien died: the encounter ended
        assert pd.tick(t1 + 50) == []                                           # cooldown (20 min) running: no new tower
        # the tower flees: no shot for 2 minutes
        pd.st['last']['low'] = 0
        t2 = t1 + 2000
        pd.tick(t2)
        b2 = w.npcs[pd.enc['tower']]
        assert pd.tick(t2 + 119) == [] and b2.id in w.npcs
        msgs = pd.tick(t2 + 121)
        assert any('escaped' in str(m) for m in msgs) and b2.id not in w.npcs and pd.enc is None
        # the tower goes when the event ends
        pd.st['last']['low'] = 0
        pd.tick(t2 + 3000)
        b3 = w.npcs[pd.enc['tower']]
        CAL.configure(['x', '--event=none'])
        pd.tick(t2 + 3001)
        assert b3.id not in w.npcs and pd.enc is None
        # progress point thresholds: each reward once
        CAL.configure(['x', '--event=none,plutus'])
        pd.add_points(w, 4000)
        assert pr.d['plutus_experiment']['pp'] == 7298 and 5000 in pr.d['plutus_experiment']['claimed'] and pr.ammo('ammunition_laser_spacecup_group-d') == 15000
        pd.add_points(w, 3000)
        assert 10000 in pr.d['plutus_experiment']['claimed'] and pr.ammo('ammunition_laser_spacecup_group-c') == 15000
        pd.add_points(w, 50000)
        assert pr.d['plutus_experiment']['claimed'] == [1000, 5000, 10000, 20000, 50000] and pr.ammo('ammunition_laser_spacecup_group-c') == 15000
        assert BST.left(pr, 'booster_dmg-dlb') > 90 * 3600 and BST.left(pr, 'booster_shd-dlb') > 90 * 3600       # 96 hours
    finally:
        w.stop()
    CAL.configure(['x', '--event=none'])
    print('Plutus Experiments flow: OK')


def experiment_maps():
    """The tower only on its own X-1 / X-5 maps and on 4-4; it does not spawn on another map or outside the event."""
    import plutus_experiments as PEX
    CAL.configure(['x', '--event=none,plutus'])
    pr = TE.new_profile('experiment2')
    for name, risk in (('1-1', 'low'), ('1-5', 'medium'), ('4-4', 'high'), ('1-3', None), ('2-1', None), ('2-5', None), ('1-8', None)):
        w = TE.world(pr, name)
        try:
            assert PEX.risk_of(w, 1) == risk, (name, PEX.risk_of(w, 1))
            pd = PEX.PlutusExperiment(pr, TE.shop(pr), lambda s: None)
            pd.attach(w)
            msgs = pd.tick(time.time() + 5000)
            assert (pd.enc is not None) == bool(risk), name
            if risk == 'high':
                assert any('high_risk_spawn' in str(m) for m in msgs)
        finally:
            w.stop()
    CAL.configure(['x', '--event=none'])
    w = TE.world(pr, '1-1')
    try:
        pd = PEX.PlutusExperiment(pr, TE.shop(pr), lambda s: None)
        pd.attach(w)
        pd.tick(time.time() + 9000)
        assert pd.enc is None                                                   # no event
    finally:
        w.stop()
    print('Plutus Experiments maps: OK')


def main():
    permafrost_data()
    proxium_box()
    permafrost_session()
    cpu_wrong_map()
    proxium_chain()
    breach_data()
    breach_rules()
    breach_complete()
    initial_data()
    initial_quest()
    mimesis_byte()
    mimesis_chest()
    bountiful()
    radioactive()
    experiment_data()
    experiment_flow()
    experiment_maps()
    print('OK: wiki audit GATE2')


if __name__ == '__main__':
    main()
