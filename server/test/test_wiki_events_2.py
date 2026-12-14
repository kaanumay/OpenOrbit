"""Wiki audit EVT2 test (events: Galaxy Gate weekends, map-based drops, Hitac, Fever, Infiltration, Thanksgiving,
Chromin, Fiesta, the old Invasion; no client; no real profile is used):
- N.O.V.A. weekend: N.E.U. per gate (126 / 99 / 45 / 99) and the extra rewards given separately (designs, Goliath, Kuiper package), an owned
  design does not drop, not given in Dispatch;
- GG Special Rewards Weekend: Chimera / Mirage P.E.T. designs and the 10+1 package (weighted choice);
- Black Light Fever: date-ranged sets (17-23 and 25 September - 1 October 2026), only BL maps, turns Fever on in the calendar;
- Immortal Union quotas, Lanatum / Agatus / Spinel / Chaos Protegit drops (by tier, by alien type);
- Hitac: Underling / Underboss box (a letter + one row from the content), the mothership box (50 ACM-1, 1,000 PLT-3030, lucky technology),
  the end-of-event draw (capsules spent = entitlement, a reward not owned);
- Infiltration: the hidden Boss Kristallon (Uber Kristallon loot, does not respawn); Byte Remnant is deleted 24 hours after the event;
- Thanksgiving: Ice Meteoroids from 24 November, GG double reward from Thanksgiving to Monday; the Snowman window;
- Chromin Rush Kuiper, Valentine boxes, Deadly Battleray and the gate Luminium, Halloween Candy Corn ranges, Prosperous /
  Prometheus / Perseus gate rewards, the Goal Rush football box, the old Invasion Kucurbium tiers and cargo, the Fiesta Mythic cargo.

Usage: python -I test_wiki_events_2.py
"""
import datetime, json, os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_wiki_events_2_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import loot as LOOT          # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
import event_maps as EVT  # noqa: E402
import event_end as ES    # noqa: E402
import fever as FV            # noqa: E402
import fiesta as FS           # noqa: E402
import hitac_lottery as HP    # noqa: E402
import infiltration as INF            # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
DATA = os.path.join(SERVER, 'data')
load = lambda n: json.load(open(os.path.join(DATA, n + '.json'), encoding='utf8'))
EV = load('events')['events']
EX = load('extra_events')
NPC = load('npc')['types']
NEU = 'resource_collectable_neu'


def ts(*a):
    return datetime.datetime(*a).timestamp()


def events(*keys):
    CAL.configure(['x', '--event=none,' + ','.join(keys)] if keys else ['x', '--event=none'])


def new_profile(name, map_id=5):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, premium=True)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY']) if st else pr.d['position'].update(mapId=map_id)
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def gate_setup(name):
    pr = new_profile(name)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    k.info_tpl = next((x for e in game.TEMPLATE.replies.get('GalaxyGateBuilderInfoRequest', []) for x in e['response']
                       if x['_m'] == 'GalaxyGateBuilderInfoCommand'), None)
    return pr, m, k


def world(pr, name):
    mid = next(m for m in range(1, 120) if H.name(m) == name)
    w = world_module.World(pr, lambda m: None, lambda s: None, mid, None)
    w.hero = world_module.Mover(10000, 6000)
    return w


def flush(w):
    while w.timers:
        w.timers.pop(0)[1]()


def kill(w, tip):
    n = w.spawn_npc_at(tip, 10300, 6000)
    w.hit_npc(n.id, 10 ** 10, 1)
    flush(w)
    return n


class Always:
    """random.random() = 0: every probability holds."""
    def __enter__(self):
        self.r = random.random
        random.random = lambda: 0.0

    def __exit__(self, *a):
        random.random = self.r


# ------------------------------------------------------------------ N.O.V.A. weekend
NOVA_DESIGN = {'delta': {'pet_designs_mirage-red': .10, 'pet_designs_chimera-orange': .10, 'pet_designs_chimera-green': .10,
                          'drone_designs_phantom-orange': .23, 'drone_designs_phantom-green': .23, 'drone_designs_enigma-green': .23},
                'epsilon': {'drone_designs_havoc': .25, 'drone_designs_hercules': .25, 'drone_designs_demon-epic': .25,
                            'drone_designs_demon-silver': .25},
                'lambda': {'ship_g-centaur': .15, 'ship_g-peacemaker': .25, 'ship_g-sovereign': .25, 'ship_g-vanquisher': .25,
                           'ship_g-surgeon': .10}}
KUIPER = {'equipment_weapon_laser_lf-4': (1, .15), 'ammunition_laser_ucb-100': (10000, .15),
          'resource_collectable_axion-beam-regulator': (100, .10), 'tech_battle-repair-bot2': (4, .15),
          'tech_burning-trail': (3, .15), 'tech_explosive-charging-blob': (3, .15), 'tech_shield-backup2': (4, .15)}


def nova():
    """ETKINLIKLER-1, KAPILAR_PVE-12, ILERLEME-10 (+ KUTULAR-35, DRON_PET-13: Delta's Chimera / Mirage rows)."""
    n = EV['nova_weekend']
    neu = {r['gates'][0]: r['items'][0] for r in n['gate_reward'] if r.get('items') and r['items'][0][0] == NEU}
    assert neu == {'delta': [NEU, 126, 1.0], 'epsilon': [NEU, 99, 1.0], 'lambda': [NEU, 45, 1.0], 'streuner': [NEU, 99, 1.0]}, neu
    ch = {(r['gates'][0], r['choice'][0][0]): r['probability'] for r in n['gate_reward'] if r.get('choice') and r['choice'][0][0] != 'package'}
    assert ch == {(g, l): p for g, d in NOVA_DESIGN.items() for l, p in d.items()}, ch
    assert all(r.get('non_repeating') for r in n['gate_reward'] if r.get('choice'))                   # an owned design / ship does not drop
    pack = [r for r in n['gate_reward'] if r.get('choice') and r['choice'][0][0] == 'package']
    assert len(pack) == 1 and pack[0]['gates'] == ['delta'] and pack[0]['probability'] == 0.01     # "Chimera Phantom Package" 1%
    assert pack[0]['choice'][0][1] == [['drone_designs_phantom-red', 10], ['pet_designs_chimera-red', 1]]
    kui = {l: (a, c) for r in n['gate_reward'] if r['gates'] == ['streuner'] for l, a, c in r.get('items', []) if l != NEU}
    assert kui == KUIPER, kui
    assert 'adet uyarlama' not in n['_source'] and 'galaxy-gates-events' in n['_source'] and 'guides/n-o-v-a' in n['_source']
    # behaviour: 99 N.E.U. and four drone designs in Epsilon; the second time the designs do not drop since they are owned
    events('nova_weekend')
    pr, m, k = gate_setup('nova')
    with Always():
        n0 = pr.resource(NEU)
        chance = k.finish('epsilon')[1]['chance']
        assert pr.resource(NEU) == n0 + 99 and NEU in chance
        for l in NOVA_DESIGN['epsilon']:
            assert l in chance and LOOT.owned(pr, l), l
        chance = k.finish('epsilon')[1]['chance']
        assert pr.resource(NEU) == n0 + 198 and not set(chance) & set(NOVA_DESIGN['epsilon'])
        chance = k.finish('delta', dispatch=True)[1]['chance']                                         # no N.E.U. or extra reward in Dispatch
        assert pr.resource(NEU) == n0 + 198 and not set(chance) & set(NOVA_DESIGN['delta'])
        # Delta: 126 N.E.U., 3 P.E.T. + 3 drone designs and a 1% package (10 Phantom + 1 Chimera)
        chance = k.finish('delta')[1]['chance']
        assert pr.resource(NEU) == n0 + 198 + 126
        for l in NOVA_DESIGN['delta']:
            assert l in chance and LOOT.owned(pr, l), l
        assert LOOT.owned(pr, 'drone_designs_phantom-red') and LOOT.owned(pr, 'pet_designs_chimera-red')
        assert list(pr.d['items'].values()).count('drone_designs_phantom-red') == 10
        chance = k.finish('delta')[1]['chance']                                                         # all are owned: only N.E.U.
        assert not set(chance) & (set(NOVA_DESIGN['delta']) | {'drone_designs_phantom-red', 'pet_designs_chimera-red'})
        # Lambda: Goliath ships; Kuiper: N.E.U. + seven extra rewards
        chance = k.finish('lambda')[1]['chance']
        assert pr.resource(NEU) == n0 + 198 + 252 + 45 and set(NOVA_DESIGN['lambda']) <= set(chance)
        for l in NOVA_DESIGN['lambda']:
            assert l in {s['lootId'] for s in pr.d['ships'].values()}, l
        chance = k.finish('streuner')[1]['chance']
        assert pr.resource(NEU) == n0 + 198 + 252 + 45 + 99 and set(KUIPER) | {NEU} <= set(chance), chance
    assert load('recipes')['recipes']['recipe_blueprint-captain-gen1-neo']['parts'] == {NEU: 500}   # Neo Division 500 N.E.U. (same as the wiki)
    print('N.O.V.A. weekend: ok (N.E.U. 126/99/45/99, %d extra reward rows)' % len(ch))


# ------------------------------------------------------------------ GG Special Rewards Weekend: Chimera / Mirage
def gg_weekend():
    """ETKINLIKLER-9 (Chimera / Mirage P.E.T. designs and the 10+1 package; exactly the same as the Version III Epsilon and Version I Delta client texts)."""
    chim = {'pet_designs_chimera-%s' % c for c in ('red', 'orange', 'green')}
    mira = {'pet_designs_mirage-%s' % c for c in ('red', 'orange', 'green')}
    phan = {'drone_designs_phantom-%s' % c for c in ('red', 'orange', 'green')}
    enig = {'drone_designs_enigma-%s' % c for c in ('red', 'orange', 'green')}
    sec = lambda ev, g: next(r['choice'] for r in EV[ev]['gate_reward'] if r['gates'] == [g])
    loots = lambda rows: {r[0] for r in rows}
    chim_set, mira_set = phan | chim | {'package'}, enig | mira | {'package'}
    expect = {('gg_weekend_1', 'epsilon'): chim_set, ('gg_weekend_1', 'lambda'): mira_set,
              ('gg_weekend_3', 'streuner'): chim_set, ('gg_weekend_3', 'lambda'): mira_set,
              ('gg_weekend_4', 'delta'): chim_set, ('gg_weekend_4', 'epsilon'): mira_set, ('gg_weekend_4', 'lambda'): chim_set}
    for (ev, g), want in expect.items():
        assert loots(sec(ev, g)) == want, (ev, g)
    for ev, g in (('gg_weekend_1', 'epsilon'), ('gg_weekend_4', 'delta')):
        assert ['package', [['drone_designs_phantom-red', 10], ['pet_designs_chimera-red', 1]], 0.2] in sec(ev, g)
    assert ['package', [['drone_designs_enigma-orange', 10], ['pet_designs_mirage-orange', 1]], 0.2] in sec('gg_weekend_1', 'lambda')
    # the ones that stay the same as the client texts: Version III Epsilon Goliath, Version I Delta LF-4 or UCB-100
    assert loots(sec('gg_weekend_3', 'epsilon')) == {'ship_g-%s' % g for g in ('centaur', 'peacemaker', 'sovereign', 'vanquisher', 'surgeon')}
    assert loots(sec('gg_weekend_1', 'delta')) == {'equipment_weapon_laser_lf-4', 'ammunition_laser_ucb-100'}
    # behaviour: if the weighted choice picks the package, 10 Phantom + 1 Chimera are given; if owned, the package does not drop (gone)
    events('gg_weekend_1')
    pr, m, k = gate_setup('ggw')
    pick, rnd = random.choices, random.random
    random.choices = lambda pool, w, **kw: [next(r for r in pool if r[0] == 'package')]
    random.random = lambda: 0.0
    try:
        chance = k.finish('epsilon')[1]['chance']
        assert 'drone_designs_phantom-red' in chance and 'pet_designs_chimera-red' in chance, chance
        assert list(pr.d['items'].values()).count('drone_designs_phantom-red') == 10 and LOOT.owned(pr, 'pet_designs_chimera-red')
        row = ['package', [['drone_designs_phantom-red', 10], ['pet_designs_chimera-red', 1]], 0.2]
        assert LOOT.gone(pr, row) is True and not LOOT.gone(pr, ['package', [['drone_designs_enigma-orange', 10]], 1])
    finally:
        random.choices, random.random = pick, rnd
    # gate.finish: in non-repeating rows the package is eliminated too (GN.gone) -- like the Goliath package
    src = open(os.path.join(SERVER, 'galaxy_gates.py'), encoding='utf8').read()
    assert 'LOOT.gone(self.p, r)' in src
    print('GG Special Rewards Weekend: ok (Chimera / Mirage and the 10+1 package)')


# ------------------------------------------------------------------ Black Light Fever
def fever_bl():
    """ETKINLIKLER-12: the September 2026 two-week set, only BL maps; turns Fever on in the calendar."""
    bl = EV['fever_black_light']
    assert ['2026-09-17', '2026-09-23'] in bl['periods'] and ['2026-09-25', '2026-10-01'] in bl['periods']    # + the forum's Mimesis weeks
    assert 'fever_black_light' in EV['fever']['together']
    sets = [s for s in EX['fever']['sets'] if s['start'].startswith('2026-09')]
    assert sorted((s['start'], s['bit']) for s in sets) == [('2026-09-17', '2026-09-23'), ('2026-09-25', '2026-10-01')]
    assert all(s['maps'] == ['BL-1', 'BL-2', 'BL-3'] and len(s['days']) == 9 for s in sets)
    assert {s['start'] for s in EX['fever']['sets']} >= {'2021-11-06', '2025-03-12', '2025-11-20', '2026-01-14', '2026-07-25'}    # forum sets
    thu, sell = ts(2026, 9, 17, 19, 30), ts(2026, 9, 26, 13, 30)             # 1st set Thursday; 2nd set Saturday afternoon
    s1, s2 = FV.slot_for(thu), FV.slot_for(sell)
    assert s1['ships'] == ['Basilisk', 'Berserker', 'Citadel Plus', 'Cyborg', 'Diminisher', 'Hecate Plus', 'Mimesis', 'Spearhead Plus', 'Tempest']
    assert s1['effects'] == {'DAMAGE': 25, 'SPEED': 15, 'ABILITY_COOLDOWN_TIME': -25}
    assert s2['ships'] == ['Basilisk', 'Berserker', 'Cyborg', 'Citadel Plus', 'Goliath Plus', 'Hecate Plus', 'Solaris', 'Spearhead Plus', 'Tartarus']
    assert s2['effects'] == {'DAMAGE': 25, 'EVASION': 25, 'ABILITY_COOLDOWN_TIME': -25} and s2['start'] == '13:00'
    assert FV.window(thu)[0] and FV.window(sell)[0] and not FV.window(ts(2026, 9, 17, 18, 0))[0]
    assert FV.ship_matches(s1, 'ship_tempest') and FV.ship_matches(s1, 'ship_citadel-plus') and not FV.ship_matches(s1, 'ship_hammerclaw')
    bl_map = next(m for m in H.NAMES if H.map_class(m) == 'BL-1')
    x2_map = next(m for m in H.NAMES if H.map_class(m) == 'X-2')
    assert FV.map_matches(bl_map, thu) and not FV.map_matches(x2_map, thu)                        # the set only on BL maps
    mon = ts(2026, 10, 19, 19, 30)                                                              # the old team outside the dates
    assert 'Hammerclaw' in FV.slot_for(mon)['ships'] and FV.map_matches(x2_map, mon) and FV.cfg(mon) is FV.D
    assert FV.cfg(ts(2027, 9, 15)) is FV.D and FV.cfg(ts(2027, 9, 16))['start'] == '2026-09-17'      # repeats every 52 weeks (364 days)
    CAL.configure(['x'])
    assert CAL.is_active('fever', ts(2026, 9, 18, 12)) and CAL.is_active('fever', ts(2026, 10, 1, 12))
    assert not CAL.is_active('fever', ts(2026, 9, 24, 12)) and not CAL.is_active('fever', ts(2026, 10, 2, 12))
    events()
    print('Black Light Fever: ok (two sets, only BL maps, 52-week repeat)')


# ------------------------------------------------------------------ quotas and drops
SPL = 'resource_collectable_agate-splinter'
CF = 'resource_collectable_chaos-fragment'


def drop():
    """ETKINLIKLER-10, UZAYLILAR-18 (Immortal Union), ETKINLIKLER-31, UZAYLILAR-16, URETIM-13 (Chaos Fragment), UZAYLILAR-17,
    ILERLEME-18, URETIM-13 (Agatus / Spinel)."""
    iu = EV['immortal_union']['map']
    assert iu['quota'] == {'X-2': 150, 'X-3': 120, 'X-4': 110, 'X-5': 100, 'X-6': 90, 'X-7': 80, 'X-8': 75}
    lan = iu['drop']['event_lanatum']
    assert {'resource_collectable_styxus-shard': [0, 2], 'resource_collectable_charopos-shard': [0, 2]}.items() <= lan.items()
    extra = {'ammunition_rocket_r-310', 'ammunition_rocket_plt-2026', 'ammunition_rocketlauncher_sar-02', 'ammunition_specialammo_pld-8',
             'ammunition_laser_mcb-50', 'ammunition_laser_job-100', 'ammunition_laser_vb-142', 'resource_extra-energy',
             'resource_logfile', 'resource_pet-fuel'}
    assert extra <= set(lan) and all(lan[l]['probability'] == 0.1 for l in extra)
    agatus_drops = EV['agatus']['map']['drop']
    assert 'event_agatus' not in agatus_drops and 'event_spinel' not in agatus_drops
    agatus = {3: (13, 15), 4: (20, 30), 5: (36, 50), 6: (40, 62), 7: (55, 72), 8: (60, 92)}
    spinel = {3: (1, 2), 4: (2, 4), 5: (3, 7), 6: (5, 10), 7: (6, 11), 8: (6, 12)}
    roster_row = EV['agatus']['map']['box_drop']                     # official forum: Agatus's reward is inside AGATUS_BOX (Spinel has no box)
    for t in range(3, 9):
        a, s = roster_row['event_agatus_x%d' % t], agatus_drops['event_spinel_x%d' % t]
        assert 'event_agatus_x%d' % t not in agatus_drops and a['type'] == 'AGATUS_BOX' and a['mod'] == 'all'
        assert a['guaranteed'] == [[SPL, list(agatus[t])]] and s[SPL] == {'count': list(spinel[t]), 'probability': 0.2}, t
        assert s['resource_logfile'] == {'count': 1, 'probability': 0.1}
        assert {l for l, n, p in a['contents']} == {'ammunition_rocket_plt-2021', 'ammunition_rocketlauncher_ubr-100', 'ammunition_rocketlauncher_sar-02',
                                                 'ammunition_specialammo_pld-8', 'ammunition_laser_mcb-50', 'resource_extra-energy'}
        assert all(p == 25 for l, n, p in a['contents'])
    pr_ = EV['protegit']['map']['drop']
    assert 'event_chaos_protegit' not in pr_
    chaos = {2: (1, 2), 3: (3, 4), 4: (5, 10), 5: (8, 15), 6: (12, 20), 7: (13, 25), 8: (18, 30)}
    for t, r in chaos.items():
        assert pr_['event_chaos_protegit_x%d' % t] == {CF: list(r)}, t
    # behaviour: a table by alien type name (event_x3 ...), a type not in the table falls to the base
    events('agatus')
    p = new_profile('agatus')
    w = world(p, '1-3')
    with Always():
        for _ in range(8):
            kill(w, 'event_spinel_x3')
    assert 8 <= p.resource(SPL) <= 16 and p.resource('resource_logfile') == 8, (p.resource(SPL), p.resource('resource_logfile'))   # each time 1-2 + 1 Log Disk
    w.stop()
    events('protegit')
    p = new_profile('protegit')
    w = world(p, '1-4')
    with Always():
        for _ in range(6):
            kill(w, 'event_chaos_protegit_x4')
    assert 6 * 5 <= p.resource(CF) <= 6 * 10, p.resource(CF)
    w.stop()
    events('immortal_union')
    p = new_profile('iu')
    w = world(p, '1-4')
    with Always():
        for _ in range(5):
            kill(w, 'event_lanatum_x4')
    assert 5 * 10 <= p.resource('resource_pet-fuel') <= 5 * 30 and p.resource('resource_logfile') == 5
    w.stop()
    events()
    print('drops: ok (Lanatum quota and special drops, Agatus / Spinel / Chaos Protegit tiered)')


# ------------------------------------------------------------------ Hitac
def hitac():
    """KUTULAR-25, EKIPMAN-13 (Underling / Underboss / mothership box), EKIPMAN-22 (end-of-event draw)."""
    d = EX['hitac_lottery']
    ling, boss = d['letter_extra']['event_hitac_underling_'], d['letter_extra']['event_hitac_underboss_']
    assert ling[:2] == ['HITAC_MINION', 0.005] and boss[:2] == ['HITAC_UNDERBOSS', 0.18]
    assert {r[0] for r in ling[2]} == {'ammunition_laser_mcb-50', 'ammunition_laser_job-100', 'ammunition_rocket_plt-2021',
                                      'ammunition_rocket_plt-2026', 'ammunition_rocketlauncher_sar-02', 'ammunition_rocketlauncher_hstrm-01',
                                      'ammunition_rocketlauncher_eco-10', 'ammunition_specialammo_pld-8', 'resource_extra-energy',
                                      'resource_pet-fuel'}
    assert {r[0] for r in boss[2]} == {'ammunition_laser_ucb-100', 'ammunition_laser_rsb-75', 'ammunition_rocket_plt-2021',
                                      'ammunition_rocketlauncher_sar-02', 'ammunition_specialammo_dcr-250', 'ammunition_specialammo_sr-5',
                                      'ammunition_rocketlauncher_ubr-100', 'resource_extra-energy', 'resource_logfile', 'currency_uridium'}
    ms = d['mothership_box']
    assert ms['guaranteed'] == [['ammunition_mine_acm-01', 50], ['ammunition_rocket_plt-3030', 1000]]
    assert [s[0] for s in ms['chance']] == ['tech_shield-backup2', 'tech_battle-repair-bot2', 'tech_explosive-charging-blob', 'tech_npc-nuke']
    assert d['end_draw']['package'] == 3 and [r[0] for r in d['end_draw']['pool']] == [
        'equipment_generator_shield_fs-04', 'equipment_generator_shield_sg3n-b03', 'equipment_shipupgrade_dmg-xof02',
        'equipment_shipupgrade_hp-xof02', 'equipment_shipupgrade_shd-xof02', 'equipment_shipupgrade_spc-xof02']
    # behaviour: boxes
    events('hitac')
    pr = new_profile('hitac')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    h = HP.HitacLottery(pr, m, lambda s: None)
    m.hitac = h
    w = world(pr, '1-6')

    def drop(tip, rnd):
        r = random.random
        random.random = lambda: rnd
        try:
            with w.lock:
                n = w.spawn_npc_at(tip, 2000, 2000)
                before = set(w.boxes)
                h.on_kill(w, n, 2000, 2000)
        finally:
            random.random = r
        new = [w.boxes[x] for x in set(w.boxes) - before]
        assert len(new) == 1, tip
        return new[0]
    for tip, kind, pool in (('event_hitac_underling_x2', 'HITAC_MINION', ling[2]), ('event_hitac_underboss_x3', 'HITAC_UNDERBOSS', boss[2])):
        box = drop(tip, 0.0)                                         # a letter dropped: the letter + one row from the content
        spec = box['event']
        assert box['tip'] == kind and spec['guaranteed'] == [[HP.LETTER, 1]] and spec['contents'] == pool and spec['mod'] == 'one_of'
        got = EVT.roll(spec)
        assert got[0] == (HP.LETTER, 1) and len(got) == 2 and got[1][0] in {r[0] for r in pool}
        lo, hi = next(r[1] for r in pool if r[0] == got[1][0])
        assert lo <= got[1][1] <= hi
        spec = drop(tip, 0.99)['event']                                  # no letter: the box still drops, one row from the content
        assert spec['guaranteed'] == [] and len(EVT.roll(spec)) == 1
    box = drop('event_hitac_mothership', 0.0)['event']                      # mothership: capsule + 50 ACM-1 + 1,000 PLT-3030, 4 technologies 5%
    assert box['guaranteed'] == [[HP.CAPSULE, 1], ['ammunition_mine_acm-01', 50], ['ammunition_rocket_plt-3030', 1000]]
    assert [(r[0], r[2]) for r in box['contents']] == [(t, 5.0) for t in ('tech_shield-backup2', 'tech_battle-repair-bot2',
                                                                         'tech_explosive-charging-blob', 'tech_npc-nuke')]
    r = random.random
    random.random = lambda: 0.0
    try:
        assert [l for l, n in EVT.roll(box)] == [HP.CAPSULE, 'ammunition_mine_acm-01', 'ammunition_rocket_plt-3030'] + [x[0] for x in box['contents']]
    finally:
        random.random = r
    w.stop()
    # end-of-event draw: capsules spent at the Capsule Converter are written to the draw entitlement counter
    pr.add_resource(HP.CAPSULE, 7)
    h.handle('LotteryRequest', {'quantity': 3})
    assert pr.d['hitac_lottery']['spent'] == 3 and pr.resource(HP.CAPSULE) == 4
    assert h.end_draw() == [] and pr.d['hitac_lottery']['spent'] == 3                            # Hitac is still running: no draw
    events()                                                                                    # Hitac ended
    pool = [r[0] for r in d['end_draw']['pool']]
    pr2 = new_profile('hitac2')
    m2 = SHP.Shop(pr2, game.TEMPLATE.replies, lambda s: None)
    h2 = HP.HitacLottery(pr2, m2, lambda s: None)
    m2.hitac = h2
    assert h2.end_draw() == []                                                                  # no entitlement
    h2.st['spent'] = 1
    h2.end_draw()
    won = [l for l in pool if LOOT.owned(pr2, l)]
    assert len(won) == 3 and h2.st['spent'] == 0                                              # 3 rewards per entitlement
    h2.st['spent'] = 5
    h2.end_draw()
    assert all(LOOT.owned(pr2, l) for l in pool)                                                    # the pool is finished
    n_items = len(pr2.d['items'])
    h2.st['spent'] = 2
    h2.end_draw()
    assert len(pr2.d['items']) == n_items                                                       # an owned reward does not drop again
    # tick: when the event ends while the session continues the draw is paid
    pr3 = new_profile('hitac3')
    m3 = SHP.Shop(pr3, game.TEMPLATE.replies, lambda s: None)
    h3 = HP.HitacLottery(pr3, m3, lambda s: None)
    m3.hitac = h3
    h3.st['spent'] = 1
    h3.tick(time.time())
    assert sum(LOOT.owned(pr3, l) for l in pool) == 3
    print('Hitac: ok (Underling / Underboss content, mothership box, end-of-event draw)')


# ------------------------------------------------------------------ Infiltration and Byte Remnant
def infiltration_and_byte():
    """UZAYLILAR-39 (hidden Boss Kristallon), URETIM-11 (Byte Remnant deleted after 24 hours)."""
    z = EX['infiltration']
    assert z['hidden_boss'] == {'type': 'event_infiltration_boss_kristallon', 'probability': 0.25}
    b, u = NPC['event_infiltration_boss_kristallon'], NPC['45']
    assert b['reward'] == u['reward'] and b['cargo'] == u['cargo'] and b['extra_reward'] == u['extra_reward'] and b['event'] and b['hp'] == NPC['35']['hp']
    events('infiltration')
    pr = new_profile('infiltration')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    s = INF.Infiltration(pr, m, lambda x: None)
    with Always():
        s.start_round(time.time())
    assert s.round['kinds'].count('event_infiltration_boss_kristallon') == 1 and len(s.round['kinds']) == z['count']
    r = random.random
    random.random = lambda: 0.99
    try:
        s.start_round(time.time())
    finally:
        random.random = r
    assert 'event_infiltration_boss_kristallon' not in s.round['kinds']
    w = world(pr, H.name(s.map_for('X-2')))
    s.round['map'], s.round['kinds'] = int(w.map_id), ['event_infiltration_boss_kristallon', '75']
    s.round['count'] = 2
    with w.lock:
        s.spawn(w)
    boss = next(n for n in w.npcs.values() if n.tip == 'event_infiltration_boss_kristallon')
    assert boss.summoned is True and boss.hidden and boss.reward_multiplier == 2 and boss.d['reward'] == u['reward']
    w.stop()
    events()
    # Byte Remnant: the end is written while the event runs; deleted 24 hours after the end (not converted to honor)
    BYTE = 'resource_collectable_byte-remnant'
    CAL.configure(['x'])
    pr = new_profile('byte')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    es = ES.EventEnd(pr, m, lambda x: None)
    t0 = ts(2026, 3, 20, 12)
    assert CAL.is_active('mimesis_mutiny', t0)
    end = CAL.period('mimesis_mutiny', t0)[1]
    pr.add_resource(BYTE, 7)
    es.tick(t0)
    assert pr.d['event_cleanup'] == {'mimesis_mutiny': end}
    honor = pr.d['pilot'].get('honor', 0)
    es.tick(end + 3600)
    es.tick(end + 24 * 3600 - 60)
    assert pr.resource(BYTE) == 7 and 'mimesis_mutiny' in pr.d['event_cleanup']                  # 24 hours had not passed
    msgs = es.tick(end + 24 * 3600 + 60)
    assert pr.resource(BYTE) == 0 and 'mimesis_mutiny' not in pr.d['event_cleanup'] and msgs
    assert pr.d['pilot'].get('honor', 0) == honor                                                 # not converted to honor
    assert es.tick(end + 48 * 3600) == []
    events()
    print('Infiltration and Byte Remnant: ok')


# ------------------------------------------------------------------ Thanksgiving and Snowman
def thanksgiving():
    """ETKINLIKLER-24 (Ice Meteoroid from 24 November, GG double reward from Thanksgiving to Monday), the ETKINLIKLER-23 handover (Snowman)."""
    CAL.configure(['x'])
    ice = lambda *t: CAL.is_active('thanksgiving_ice', ts(*t))
    assert not ice(2026, 11, 22) and ice(2026, 11, 23) and ice(2026, 12, 4, 23) and not ice(2026, 12, 5)
    assert 'map' not in EV['thanksgiving'] and not [s for s in EV['thanksgiving']['map_extra'] if 'ice_meteoroid' in json.dumps(s)]
    assert EV['thanksgiving_ice']['map']['alien_spawns'] == [{'type': 'event_ice_meteoroid', 'count': 1}]
    assert EV['thanksgiving_ice']['map_extra'][0]['alien_spawns'][0]['type'] == 'event_super_ice_meteoroid'
    kinds = lambda *t: {u['type'] for k, s in EVT.specs(ts(*t)) for u in s.get('alien_spawns', [])}
    assert 'event_ice_meteoroid' in kinds(2026, 11, 24, 12) and 'event_ice_meteoroid' not in kinds(2026, 11, 22, 12)
    kind = lambda *t: {s.get('cargo_kind') for k, s in EVT.specs(ts(*t)) if s.get('cargo_kind')}
    assert kind(2026, 11, 30, 12) == {'TURKEY_CARGO'} and not kind(2026, 11, 24, 12)                 # Turkey Cargo after Thanksgiving
    gg = lambda *t: CAL.is_active('gg_double_reward', ts(*t))
    assert gg(2026, 11, 26, 12) and gg(2026, 11, 27, 12) and gg(2026, 11, 30, 12) and not gg(2026, 11, 25, 12) and not gg(2026, 12, 2, 12)
    assert gg(2026, 11, 29, 12) and gg(2026, 12, 6, 12)                                              # the Sunday rule exactly
    assert CAL.period('gg_double_reward', ts(2026, 11, 27, 12))[1] == ts(2026, 12, 1)                     # 27.11 - 01.12 (Monday included)
    assert CAL.time_left('gg_double_reward', ts(2026, 11, 30, 12)) == 12 * 3600
    sec = lambda *t: CAL.is_active('snowman', ts(*t))
    assert sec(2026, 12, 31, 12) and sec(2027, 1, 1, 12) and sec(2027, 1, 4, 12) and not sec(2027, 1, 5, 12) and not sec(2026, 12, 30, 12)
    assert EV['snowman']['periods'] == [['12-31', '12-31'], ['01-01', '01-04']] and EV['snowman']['achievement'] == []
    assert 'Materialiser Discount' in EV['gate_weekend']['_calendar'] and 'kaynak yok' not in EV['gate_weekend']['_calendar']
    events()
    print("Thanksgiving and Snowman: ok (Ice Meteoroid from 24 November, GG double reward to Monday)")


# ------------------------------------------------------------------ other data fixes
def data():
    """ETKINLIKLER-13 (Chromin Kuiper), KUTULAR-24 (Valentine boxes), ETKINLIKLER-20 / URETIM-16 (Deadly Battleray, gate Luminium),
    UZAYLILAR-15 (Candy Corn), KAPILAR_PVE-21 (Mimesis X-2), ETKINLIKLER-14 / KAPILAR_PVE-13 (Prosperous, Prometheus, Perseus),
    KUTULAR-19 (Goal Rush), KAPILAR_PVE-17 / UZAYLILAR-4 (Kucurbium), UZAYLILAR-24 (Fiesta), ILERLEME-4, ETKINLIKLER-8."""
    ch = EX['chromin']
    assert ch['gates'] == {'delta': 29674400, 'epsilon': 46420000, 'zeta': 55589600, 'kappa': 57070000, 'streuner': 64050000,
                             'kronos': 93420000}, ch['gates']
    assert 'Kuiper kapısı sunucuda yok' not in ch['_adaptation'] and 'düşük güven' not in ch['_source'] and 'darkorbitwiki' in ch['_source']
    # Valentine: the Styxus box has a Charopos part, the Charopos box has no Styxus part
    for t in range(2, 9):
        sty = {r[0] for r in NPC['event_styxus_x%d' % t]['box']['contents']}
        cha = {r[0] for r in NPC['event_charopos_x%d' % t]['box']['contents']}
        assert 'resource_collectable_styxus-shard' in sty and 'resource_collectable_charopos-shard' not in sty, t
        assert 'resource_collectable_charopos-shard' in cha and 'resource_collectable_styxus-shard' not in cha, t
        assert len(sty) == len(cha) == 10
    # Empyrian: Deadly Battleray and the gate Luminium
    em = EV['empyrian']
    lum = next(s for s in em['map_extra'] if s.get('box_drop') and 'X-2' in s['maps'])
    assert 'npc121' in lum['box_drop'] and len(lum['box_drop']) == 48
    gate = next(s for s in em['map_extra'] if s.get('maps') == ['51', '52', '53'])
    assert len(gate['box_drop']) == 30 and all(v['probability'] == 0.1 and v['type'] == 'LUMINIUM' for v in gate['box_drop'].values())
    assert 'gg_alpha_0_0' in gate['box_drop'] and 'gg_gamma_9_0' in gate['box_drop']
    # Halloween: Candy Corn by map
    roster_row = next(s for s in EV['halloween']['map_extra'] if s.get('box_drop'))['box_drop']
    cur = {2: (2, 4), 3: (5, 10), 4: (8, 20), 5: (22, 43), 6: (44, 79), 7: (80, 120), 8: (90, 162)}
    empty = {2: (62, 94), 3: (166, 223), 4: (250, 386), 5: (645, 1075), 6: (1364, 2191), 7: (2141, 3232), 8: (2808, 4482)}
    for t in range(2, 9):
        assert roster_row['event_curcubitor_x%d' % t]['guaranteed'] == [['resource_collectable_candy-corn', list(cur[t])]], t
        assert roster_row['event_boss_curcubitor_x%d' % t]['guaranteed'] == [['resource_collectable_candy-corn', list(empty[t])]], t
    # Mimesis Mutiny: the Elite Mimesis team X-3, X-4, 4-1 - 4-4 (Elite Mimesis pages); X-2 is not in the starter maps (54bdaf45)
    maps = EV['mimesis_mutiny']['map_extra'][0]['maps']
    assert maps[0] == 'X-3' and 'X-2' not in maps, maps
    # Prosperous Inferno designs, Prometheus Argon / Cyborg, Perseus Epsilon
    pro = {r['choice'][0][0]: r for r in EV['prosperous']['gate_reward'] if r.get('choice')}
    assert set(pro) == {'ship_spectrum_design_spectrum-inferno', 'ship_sentinel_design_sentinel-inferno'}
    assert all(r['probability'] == 0.1 and r['non_repeating'] and r['gates'] == ['alpha', 'beta', 'gamma'] for r in pro.values())
    pm = {r['choice'][0][0]: r['probability'] for r in EV['prometheus']['gate_reward'] if r.get('choice')}
    assert pm == {'ship_goliath-plus_design_goliath-plus-argon': 0.1, 'ship_cyborg_design_cyborg-prometheus': 0.05}
    assert EV['perseus']['gate_reward'][0]['gates'] == ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'lambda', 'kappa', 'zeta']
    # Goal Rush football box: 28 Champion designs + 16 consumption rows
    fb = next(b for s in EV['goal_rush']['map_extra'] for b in s.get('boxes', []) if b['type'] == 'FOOTBALL_BOX')['contents']
    assert len(fb) == 44 and sum(r[0].startswith('drone_designs_drone-champion-') for r in fb) == 28
    assert ['currency_credits', [200, 1398]] in fb and ['resource_pet-fuel', [17, 29]] in fb and ['resource_jumpvoucher', [2, 3]] in fb
    # old Invasion: Boss Kucurbium tiers and cargo
    ist = EX['invasion']['gates']
    expect = {'invasion_old_1_1': (3200000, 2400000, 1), 'invasion_old_2_1': (10000000, 6000000, 2), 'invasion_old_3_1': (20000000, 20000000, 4)}
    for g, (hp, sh, f) in expect.items():
        boss = next(u for wv in ist[g]['waves'] for u in wv['alien_spawns'] if u['name'] == 'Boss Kucurbium')
        kuc = next(u for wv in ist[g]['waves'] for u in wv['alien_spawns'] if u['name'] == 'Kucurbium')
        assert (boss['hp'], boss['shield']) == (hp, sh), g
        assert boss['cargo'] == {'0': 4800 * f, '1': 4800 * f, '2': 4800 * f, '3': 1024 * f, '4': 2048 * f, '5': 2048 * f, '6': 256 * f}, g
        assert kuc['cargo'] == {'0': 1200 * f, '1': 1200 * f, '2': 1200 * f, '3': 256 * f, '4': 512 * f, '5': 512 * f, '6': 64 * f}, g
    # Fiesta: the Mythic cargo (Standard tiers 0)
    fg = EX['fiesta']['gates']
    spire = next(u for wv in fg['fiesta_5']['waves'] for u in wv['alien_spawns'] if u['name'] == 'Chronospire')
    veil = next(u for wv in fg['fiesta_5']['waves'] for u in wv['alien_spawns'] if u['name'] == 'Veil Stalker')
    assert spire['cargo'] == {'0': 34, '1': 34, '2': 34, '4': 5, '5': 5, '6': 1} and veil['cargo'] == {'0': 33, '1': 33, '2': 33, '4': 4, '5': 4}
    assert all(not u['cargo'] for g in ('fiesta_1', 'fiesta_2', 'fiesta_3', 'fiesta_4') for wv in fg[g]['waves'] for u in wv['alien_spawns'])
    # ILERLEME-4 (KAPI1 applied): the Fiesta Tranquil title; ETKINLIKLER-8 (KUTU flow): Battle Pass Box rows
    assert FS.TITLE_TRANQUIL == 'title_fiestagate_dec2025'
    ev_rewards = load('boxes')['boxes']['BATTLEPASS']['reward_event']
    rows = lambda ev: {r[0]: (r[1], r[2]) for r in ev_rewards[ev]}
    assert rows('hitac')['ammunition_laser_spacecup_group-c'] == (1000, 8) and rows('hitac')['equipment_weapon_laser_lf-5-mf'] == (1, 0.1)
    assert all(rows('hitac')['ship_%s-plus_design_%s-plus-epion' % (s, s)][1] == 1 for s in ('citadel', 'solace', 'solaris'))
    assert rows('halloween')['ammunition_laser_spacecup_group-a'] == (1000, 5) and rows('halloween')['ammunition_specialammo_emote_alien-cry'] == (20, 0.5)
    assert rows('plutus')['equipment_lens_gl-chron'] == (1, 0.15)
    assert rows('immortal_union')['ammunition_specialammo_spray_ko'] == (20, 0.5) and rows('labyrinth')['equipment_shipupgrade_hp-xu03'] == (1, 1)
    print('data: ok (Chromin Kuiper, Valentine, Luminium, Candy Corn, Prosperous / Prometheus / Perseus, Goal Rush, Kucurbium, Fiesta)')


def main():
    nova()
    gg_weekend()
    fever_bl()
    drop()
    hitac()
    infiltration_and_byte()
    thanksgiving()
    data()
    print('OK: wiki audit EVT2 (N.O.V.A., GG weekend, Black Light Fever, drops, Hitac, Infiltration, Byte Remnant, Thanksgiving, '
          'Chromin, Fiesta, Invasion)')


if __name__ == '__main__':
    main()
