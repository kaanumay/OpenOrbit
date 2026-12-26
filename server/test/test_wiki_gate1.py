"""Wiki audit GATE1 flow test (gate and PvE value fixes; no client, at session level):
- gate data (data/gates.json <- tools/gates.py): the wiki row values of the Delta, Zeta, Kappa, Kronos, Kuiper aliens
  (health, reward, cargo, count); Kappa MultiBooster chance, Assembly resources (Diametrion + one of three resources) and gate titles;
- gate.finish: no event gate reward or Schism in Dispatch, lucky resources, the gate title (titles callback), the first-completion bonus
  pool (amount range, Cyborg / Hammerclaw / Mimesis ship or 10,000 uridium), a full Nano Hull does not drop;
- PvE modes (data/pve_modes.json <- tools/pve_modes.py): Deep Space Echoes CC-C first rewards and ranking titles (Cosmic Tyrant to the
  first at the end of the period), Trinity Trials pass points (the Pass advances) and Xyralith, the pm_* cargo, the Voyagers VIP rows (the same as the official
  recording), Fiesta Gate Epoch Lit;
- event gates (data/event_gates.json): Invasion VII Evil Clone = Kronos Evil You, Gygerim Overlord Indoctrine Oil,
  Plutus Cubi Portal chance, Demon Drone Box Inferno design; Hitac ranking XT10 (extra_events.json title_hunt);
- monthly ranking (ranks.py): Champion Token tiers and General of the Month / Acclaimed Pilot.
No real profile or settings are used.
Usage: python -I test_wiki_gate1.py
"""
import json, os, random, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_wiki_gate1_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
import achievement as BS          # noqa: E402
import event_gate as EKP   # noqa: E402
import arena as AR            # noqa: E402
import echoes as EC           # noqa: E402
import fiesta as FS           # noqa: E402
import ranks as RT            # noqa: E402
import rankings as RK         # noqa: E402
import title_hunt as UA        # noqa: E402
from player_profile import Profile     # noqa: E402

K = GT.GATES
ORE = {'Pm': '0', 'En': '1', 'Tb': '2', 'Xe': '3', 'Pd': '4', 'Du': '5', 'Pr': '6', 'Se': '7'}


def setup(name):
    SET.configure(path=False)
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    k.info_tpl = next((x for e in game.TEMPLATE.replies.get('GalaxyGateBuilderInfoRequest', []) for x in e['response']
                       if x['_m'] == 'GalaxyGateBuilderInfoCommand'), None)
    return pr, m, k


def take(gate, wave, name, nth=0):
    """The alien record in the gate's wave (there may be several sub-wave rows with the same name)."""
    w = next(w for w in K[gate]['waves'] if w['name'] == wave)
    return [a for a in w['alien_spawns'] if a['name'] == name][nth]


def count(gate, wave, name):
    w = next(w for w in K[gate]['waves'] if w['name'] == wave)
    return sum(a.get('count', 1) for a in w['alien_spawns'] if a['name'] == name)


def check(a, hp=None, shield=None, dmg=None, ep=None, honor=None, credits=None, uri=None, no_cargo=False, **cargo):
    """Is the alien row the same as the wiki values (those given); cargo: Pm=..., Tb=... (if given exactly these ores; no_cargo: no cargo)."""
    for got, want, what in ((a['hp'], hp, 'hp'), (a['shield'], shield, 'shield'), (a['damage'], dmg, 'damage'), (a['reward']['ep'], ep, 'ep'),
                            (a['reward']['honor'], honor, 'honor'), (a['reward']['credits'], credits, 'credits'), (a['reward']['uridium'], uri, 'uridium')):
        assert want is None or got == want, (a['name'], what, got, want)
    if cargo or no_cargo:
        want = {ORE[k]: v for k, v in cargo.items() if v}
        assert {k: v for k, v in a['cargo'].items() if v} == want, (a['name'], a['cargo'], want)


# ------------------------------------------------------------------ gate data
def delta():
    check(take('delta', 'IV', 'Lordakia'), 8000, 8000, 240, 3200, 16, 3200, 8, Pm=80, Tb=80, En=80)
    for wave in ('VII', 'VIII'):
        check(take('delta', wave, 'Kristallin'), 150000, 120000, 4950, 19200, 96, 38400, 48, Pm=300, Tb=300, En=300, Pd=48, Du=48, Pr=3)
    check(take('delta', 'III', 'Saimon'), ep=3200, honor=16, credits=3200, uri=8, Pm=80, Tb=80, En=80, Pd=4, Du=4, Pr=2)
    tot = [0, 0, 0, 0]                                           # the total of the wiki rows (the page's own total is 12,800 EP low: an internal wiki inconsistency)
    for w in K['delta']['waves']:
        for a in w['alien_spawns']:
            for i, f in enumerate(('ep', 'honor', 'credits', 'uridium')):
                tot[i] += a['reward'][f] * a.get('count', 1)
    assert tot == [2042400, 10980, 8048800, 5646], tot
    print('Delta: ok (Lordakia IV, Kristallin VII-VIII, Saimon III, row total)')


def zeta():
    check(take('zeta', 'X', 'Streuner'), ep=800, honor=4, credits=800, uri=2, Pm=20, Tb=20)
    check(take('zeta', 'X', 'StreuneR'), ep=3200, honor=16, credits=6400, uri=8, Pm=80, En=80, Tb=80, Pd=8, Du=8, Pr=8)
    check(take('zeta', 'X', 'Uber StreuneR'), ep=25600, honor=128, credits=51200, uri=64, Pm=640, En=640, Tb=640, Xe=8, Pd=64, Du=64, Pr=8)
    assert take('zeta', 'X', 'Uber Lordakia')['reward']['honor'] == 32 and take('zeta', 'X', 'Boss Lordakia')['reward']['honor'] == 16
    assert take('zeta', 'I', 'Infernal')['reward']['ep'] == 8000          # the wiki's 8,800 is a typo (aliens.md and the Kappa page say 8,000)
    assert count('zeta', 'X', 'Boss Lordakia') == 3 and take('zeta', 'X', 'Boss Lordakia')['_count_source']       # darkorbitwiki 2, fandom 3
    print('Zeta: ok (wave X Streuner family, Uber Lordakia honor)')


def kappa():
    check(take('kappa', 'I', 'Streuner'), ep=800, honor=8, credits=800, uri=2, Pm=20, Tb=20)
    check(take('kappa', 'I', 'Vagrant'), ep=4000, honor=4, credits=15000, uri=8)
    check(take('kappa', 'I', 'Infernal'), ep=8000, honor=4, credits=25000, uri=16, Pm=100, Tb=100, En=100, Pd=16, Du=16, Pr=2, Se=1)
    assert take('kappa', 'II', 'Boss Mordon')['cargo']['6'] == 10
    assert take('kappa', 'III', 'Outcast')['cargo'] == {'0': 100, '2': 100, '1': 100, '4': 16, '5': 16, '3': 2}
    assert take('kappa', 'VI', 'Annihilator')['cargo']['3'] == 12
    check(take('kappa', 'VIII', 'Kucurbium'), Pm=600, Tb=600, En=600, Pd=256, Du=256, Pr=32, Xe=64)
    check(take('kappa', 'IX', 'DemaNeR'), Pm=300, Tb=300, En=300, Pd=126, Du=126, Pr=44, Xe=22)
    check(take('kappa', 'X', 'Boss Kucurbium'), Pm=1200, Tb=1200, En=1200, Pd=512, Du=512, Pr=64, Xe=128)
    print('Kappa: ok (reward and cargo per alien, DemaNeR, Kucurbium, Annihilator, Outcast)')


def kronos():
    sell = {('I', 'Saturn Phoenix'): (100, 1, 400, 5), ('I', 'Saturn Yamato'): (200, 2, 800, 7), ('II', 'Saturn Defcom'): (1600, 16, 3200, 12),
           ('II', 'Saturn Liberator'): (200, 2, 800, 7), ('III', 'Saturn Nostromo'): (6400, 64, 6400, 18),
           ('III', 'Saturn Piranha'): (6400, 64, 6400, 15), ('IV', 'Saturn Bigboy'): (25600, 256, 12800, 56),
           ('V', 'Saturn Vengeance'): (12800, 128, 25600, 28), ('V', 'Saturn Goliath'): (51200, 512, 45000, 100),
           ('VI', 'Saturn Leonov'): (12800, 65, 25600, 25), ('VII', 'Saturn Venom'): (51200, 512, 45000, 100),
           ('X', 'Saturn Bastion'): (12800, 128, 25600, 28), ('XI', 'Saturn Spearhead'): (7500, 75, 20000, 20),
           ('XI', 'Saturn Citadel'): (120000, 1200, 80000, 175), ('XI', 'Saturn Aegis'): (25000, 250, 50000, 56),
           ('XII', 'Saturn Jade'): (51200, 512, 45000, 100)}
    for (wave, name), (ep, honor, credits, uri) in sell.items():
        a = take('kronos', wave, name)
        check(a, ep=ep, honor=honor, credits=credits, uri=uri)
        assert a['cargo'] and a['_reward_source'] == 'wiki gate', (name, a['cargo'])             # cargo now exists (it did not before)
    check(take('kronos', 'I', 'Saturn Phoenix'), Pm=45, Tb=45, En=45, Pd=20, Du=20)
    check(take('kronos', 'IV', 'Saturn Bigboy'), Pm=150, Tb=150, En=150, Pd=100, Du=100, Pr=12)
    check(take('kronos', 'XIII', 'Evil Clone Of Your Ship'), 750000, 500000, 35000, 250000, 2000, 150000, 500,
          Pm=400, Tb=400, En=400, Pd=200, Du=200, Pr=25)
    check(take('kronos', 'XIII', 'Evil Iris'), ep=6400, honor=32, credits=12800, uri=16, Pm=100, Tb=100, En=100, Pd=16, Du=16, Pr=2)
    print('Kronos: ok (samples of the 26 Saturn ships, Evil You, Evil Iris)')


def kuiper():
    check(take('streuner', 'I', 'Streuner Rocketeer'), ep=3200, honor=6, credits=6400, uri=10, no_cargo=True)
    check(take('streuner', 'II', 'Streuner Soldier'), ep=12000, honor=40, credits=100000, uri=80, Pm=166, Tb=166, En=166, Pd=16, Du=16, Pr=1, Xe=4)
    check(take('streuner', 'III', 'Streuner Specialist'), 300000, 300000, 5000, 20000, 70, 200000, 200, no_cargo=True)
    check(take('streuner', 'IV', 'Streuner Turret'), ep=18000, honor=50, credits=180000, uri=100, no_cargo=True)
    check(take('streuner', 'V', 'Streuner Emperor'), ep=300000, honor=150, credits=400000, uri=6000, no_cargo=True)
    check(take('streuner', 'II', 'Uber StreuneR'), ep=48000, honor=240, credits=96000, uri=120, Pm=1200, Tb=1200, En=1200, Xe=16, Pd=230, Du=230, Pr=8)
    check(take('streuner', 'II', 'Uber StreuneR'), Pm=1200, Tb=1200, En=1200, Xe=16, Pd=230, Du=230, Pr=8)
    assert count('streuner', 'V', 'Streuner Specialist') == 6          # forum 127494: in V 1 + 2 + 2 + 1
    print('Kuiper: ok (Rocketeer, Soldier, Specialist x6, Turret, Emperor, Uber StreuneR)')


# ------------------------------------------------------------------ lucky rewards and titles
def lucky_sources():
    lucky = {'resource_collectable_diametrion'}
    for key in ('alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'kappa', 'lambda', 'streuner'):
        rows = [s for s in K[key]['reward']['chance'] if s['item'] in lucky]
        assert len(rows) == 1, key
        s = rows[0]
        assert s['probability'] == 0.01 and (s['count'], s['max_count']) == (70, 80), (key, s)
        assert {r[0] for r in s['together']} == {'resource_collectable_kyhalon', 'resource_collectable_tetrathrin', 'resource_collectable_bifenon'}
    assert not [s for s in K['hades']['reward']['chance'] if s['item'] in lucky]                     # not in Hades
    import web as WEB                                                                             # the gate guide (min = least count) is not broken
    assert 'id="resource_collectable_diametrion" chance="1" min="70"' in WEB.gate_rewards_xml()
    pr, m, k = setup('chance')
    got = []
    m.prize = lambda loot, n, source=None: got.append((loot, n)) or []
    real = random.random
    random.random = lambda: 0.0                                                   # let all the lucky rewards drop
    try:
        msgs, info = k.finish('alpha')
    finally:
        random.random = real
    dia = [n for l, n in got if l == 'resource_collectable_diametrion']
    extra = [(l, n) for l, n in got if l in ('resource_collectable_kyhalon', 'resource_collectable_tetrathrin', 'resource_collectable_bifenon')]
    # one from the Diametrion bundle + one from the gate's ore package (forum 129125)
    assert len(dia) == 1 and 70 <= dia[0] <= 80 and len(extra) == 2 and all(6 <= n <= 14 for l, n in extra), (dia, extra)
    assert 'resource_collectable_diametrion' in info['chance'] and extra[0][0] in info['chance']
    print('Lucky resources: ok (Diametrion 1% + one of three, except Hades; finish)')


def kappa_booster():
    rows = [s for s in K['kappa']['reward']['chance'] if s['item'] == 'booster_kappa-b01']
    assert len(rows) == 1 and rows[0]['probability'] == 0.25 and rows[0]['count'] == 5          # KAPPA-B01 5 hours, 25%
    pr, m, k = setup('kappa_booster')
    got = []
    m.prize = lambda loot, n, source=None: got.append((loot, n)) or []
    real = random.random
    random.random = lambda: 0.7          # forum 127534: a single draw Hercules 37.5% + LF-4 25% + MultiBooster 25% -> 0.625-0.875
    try:
        k.finish('kappa')
    finally:
        random.random = real
    assert ('booster_kappa-b01', 5) in got and not {'drone_designs_hercules', 'equipment_weapon_laser_lf-4'} & {l for l, n in got}
    assert not [s for s in K['lambda']['reward']['chance'] if s['item'] == 'booster_kappa-b01']       # only in Kappa
    print('Kappa MultiBooster: ok (25%, 5 hours)')


def titles():
    assert (K['kappa']['title'], K['lambda']['title'], K['hades']['title']) == ('title_204', 'title_205', 'title_event_gg-hades')
    assert not any(K[g].get('title') for g in ('alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'kronos', 'streuner'))
    pr, m, k = setup('title')
    k.finish('kappa')                                                              # titles not connected: no error
    ua = UA.TitleHunt(pr, m, lambda s: None)
    k.titles = ua.grant_title
    k.finish('delta')
    assert not BS.state(pr)['titles']
    k.finish('kappa')
    k.finish('lambda')
    k.finish('hades')
    k.finish('kappa')                                                              # non-repeating
    assert BS.state(pr)['titles'] == ['title_204', 'title_205', 'title_event_gg-hades']
    assert all(BS.TITLES[x] for x in BS.state(pr)['titles'])                     # selectable in the achievement window
    print('Gate titles: ok (All-Star, Boss of Bosses, Emperor of Hades)')


def bonus_pool():
    B = GT.K['bonus']
    pool = {l: a for l, a in B['rewards']}
    for loot in ('resource_collectable_rinusk', 'resource_collectable_indoctrineoil', 'resource_ore_seprom', 'ammunition_laser_rsb-75',
                 'ammunition_laser_ucb-100', 'equipment_weapon_laser_lf-4', 'equipment_weapon_laser_lf-4-hp', 'equipment_weapon_laser_lf-4-md',
                 'equipment_weapon_laser_lf-4-pd', 'equipment_weapon_laser_lf-p01', 'equipment_weapon_laser_lf-px01',
                 'equipment_generator_shield_sg3n-p01', 'equipment_generator_shield_sg3n-px01', 'equipment_shipupgrade_hp-vp01',
                 'equipment_shipupgrade_dmg-vp01', 'equipment_shipupgrade_dmg-t01', 'equipment_shipupgrade_dmg-t02',
                 'equipment_shipupgrade_spc-spd01', 'pet_designs_pet-berserker-borealis', 'pet_designs_pet-phoenix',
                 'pet_designs_pet-g-champion-lava', 'pet_designs_pet-diminisher-lava', 'pet_designs_pet-sentinel-lava',
                 'pet_designs_green'):
        assert loot in pool, loot
    assert pool['currency_experience'] == [14580000, 16200000] and pool['currency_honour'] == [900000, 1500000]
    assert (pool['resource_collectable_rinusk'], pool['resource_collectable_indoctrineoil'], pool['resource_ore_seprom']) == (3000, 45, 10000)
    assert (pool['ammunition_laser_rsb-75'], pool['ammunition_laser_ucb-100'], pool['equipment_weapon_laser_lf-4']) == (15000, 100000, 3)
    assert B['ship_chance']['ships'] == ['ship_cyborg', 'ship_hammerclaw', 'ship_mimesis'] and B['ship_chance']['fallback_uridium'] == 10000
    # EP and honor range: chosen with the period's seed (fixed within the period), in the range
    keep = B
    GT.K['bonus'] = dict(keep, gates=['alpha', 'beta', 'gamma'], rewards=[['currency_experience', [14580000, 16200000]]])
    try:
        sel = GT.bonus_selection(1000000)
        assert all(l == 'currency_experience' and 14580000 <= n <= 16200000 for l, n in sel.values()) and sel == GT.bonus_selection(1000001)
        # ship chance: a ship not owned is given, 10,000 uridium instead of an owned one
        pr, m, k = setup('bonus_ship')
        calls = []
        m.reward = lambda loot, n: calls.append(('reward', loot, n)) or []
        m.prize = lambda loot, n, source=None: calls.append(('prize', loot, n)) or []
        GT.K['bonus'] = dict(keep, gates=['alpha'], rewards=[['currency_uridium', 50000]], ship_chance=dict(keep['ship_chance'], ships=['ship_cyborg']))
        real = random.random
        random.random = lambda: 0.0
        try:
            msgs, bonus, ship = k.claim_bonus('alpha')
            assert bonus == ('currency_uridium', 50000) and ship == ('ship_cyborg', False) and ('reward', 'ship_cyborg', 1) in calls
            pr.d['ships']['9999'] = {'lootId': 'ship_cyborg'}
            k.bonus_taken().clear()
            calls.clear()
            msgs, bonus, ship = k.claim_bonus('alpha')
            assert ship == ('ship_cyborg', True) and ('prize', 'currency_uridium', 10000) in calls and ('reward', 'ship_cyborg', 1) not in calls
        finally:
            random.random = real
    finally:
        GT.K['bonus'] = keep
    print('Bonus pool: ok (wiki list, EP/honor range, ship chance and 10,000 uridium)')


def dispatch():
    pr, m, k = setup('dispatch')
    got, grants = [], []
    m.prize = lambda loot, n, source=None: got.append(loot) or []
    real_give = k.give
    k.give = lambda g, note=True: grants.append(g) or real_give(g, note)
    real_rewards, real_always = CAL.gate_rewards, CAL.ALWAYS
    CAL.gate_rewards = lambda key: [('resource_booty-key-empyrian', 3, 1.0)]
    CAL.ALWAYS = set(real_always) | {'AllGatesSchism'}
    try:
        k.finish('alpha')
        assert 'resource_booty-key-empyrian' in got and grants[-1]['booty'].get('schism')
        got.clear()
        k.finish('alpha', dispatch=True)
        assert 'resource_booty-key-empyrian' not in got and not grants[-1]['booty'].get('schism')     # Dispatch: no event reward or Schism
    finally:
        CAL.gate_rewards, CAL.ALWAYS = real_rewards, real_always
        k.give = real_give
    print('Dispatch: ok (no event gate reward or Schism)')


def nano():
    pr, m, k = setup('nano')
    gm = pr.d['ship']
    gm.update(nanoHull=0, maxNanoHull=100000)
    random.seed(7)
    seen = {r['type'] for _ in range(600) for r in k.draw('alpha', False, {})}
    assert GT.HITPOINTS in seen                                                      # comes out when empty
    gm.update(nanoHull=100000, maxNanoHull=100000)
    seen = {r['type'] for _ in range(600) for r in k.draw('alpha', False, {})}
    assert GT.HITPOINTS not in seen and seen                                         # does not come out when full, other rewards instead
    print('Nano Hull: ok (not drawn when the ship is full)')


# ------------------------------------------------------------------ PvE modes
def echoes():
    L = EC.LEVELS
    assert L[44]['first'] == [['ammunition_laser_spacecup_group-c', 7000]] and L[49]['first'] == [['ammunition_laser_spacecup_group-c', 9000]]
    assert all(L[n]['first'] for n in range(1, 51))                                    # every level has a first reward
    rows = {r['from_']: r.get('title') for r in EC.D['ranking']}
    assert (rows[1], rows[2], rows[3], rows[4], rows[6]) == ('title_expedition_202505_01', 'title_expedition_202505_02',
                                                          'title_expedition_202505_02', 'title_expedition_202505_03', 'title_expedition_202505_03')
    assert not rows[11] and not rows[26] and not rows[51] and not rows[101]
    # end of period: the player who passed a level last month (1st in the single-player ranking) gets Cosmic Tyrant, once
    pr, m, k = setup('echoes')
    pr.d.setdefault('pve', {})['echoes'] = dict(period='2000-01', level=9, highest=12, duration=100, first=[], roster=[], none=[], order={}, run=False)
    e = EC.Echoes(pr, m, lambda s: None)
    titles = []
    e.titles = lambda key: titles.append(key) or []
    e.info_cmd()
    e.info_cmd()
    assert titles == ['title_expedition_202505_01'] and e.st['highest'] == 0 and 'title_pending' not in e.st
    pr2 = setup('echoes2')[0]
    e2 = EC.Echoes(pr2, None, lambda s: None)
    e2.titles = lambda key: titles.append('wrong') or []
    pr2.d.setdefault('pve', {})['echoes'] = dict(period='2000-01', level=1, highest=0, duration=0, first=[], roster=[], none=[], order={}, run=False)
    e2.info_cmd()
    assert titles == ['title_expedition_202505_01']                                  # no title for one who did not pass a level
    print('Deep Space Echoes: ok (level 44 and 49 CC-C, ranking titles, Cosmic Tyrant at the end of the period)')


def trinity():
    t = AR.Trinity(setup('trinity')[0])
    want = {'Easy': [42, 42, 43, 43], 'Normal': [43, 43, 44, 45], 'Hard': [44, 45, 45, 46], 'Expert': [46, 47, 48, 49],
            'Nightmare': [49, 50, 50, 51]}
    for z in t.D['difficulties']:
        k = z['milestones']
        assert [k[w]['points'] for w in ('5', '10', '15', '20')] == want[z['name']], (z['name'], k)
        assert [k[w]['xy'] for w in ('5', '10', '15', '20')] == [2, 2, 2, 3] and all(k[w]['qp'] == 21 for w in k)
    # a pass point is added every 5 waves (before, 0 was added and the Pass did not advance)
    pr, m, k = setup('trinity2')
    t = AR.Trinity(pr)
    t.m, t.world = m, types.SimpleNamespace(send=lambda msgs: None)
    t.run = dict(difficulty=1, arena=1)
    assert t.wave_done(4, time.time()) == 'pause' and t.reward_pass.st['points'] == 42
    assert t.wave_done(9, time.time()) == 'pause' and t.reward_pass.st['points'] == 84
    assert t.wave_done(14, time.time()) == 'pause' and t.reward_pass.st['points'] == 127
    assert t.reward_pass.level() >= 1                                                    # the Pass level advances
    print('Trinity Trials: ok (pass points, Xyralith wave 20 = 3, the Pass advances)')


def pm_cargo():
    D = json.load(open(os.path.join(SERVER, 'data', 'pve_modes.json'), encoding='utf8'))['kinds']
    assert D['pm_magmastalker_easy']['cargo'] == {'0': 4, '1': 4, '2': 4}
    assert D['pm_magmastalker_nightmare']['cargo'] == {'0': 33, '1': 33, '2': 33, '4': 4, '5': 4}
    assert D['pm_pyrospire_normal']['cargo'] == {'0': 6, '1': 6, '2': 6, '4': 1, '5': 1}
    for lvl in ('easy', 'normal', 'hard', 'expert', 'nightmare'):
        for nm in ('magmastalker', 'pyrospire', 'sporestalker', 'vinespire'):
            assert D['pm_%s_%s' % (nm, lvl)]['cargo'], (nm, lvl)
    print('pm_* cargo: ok (Trinity aliens carry ore)')


def voyagers_vip():
    """ILERLEME-9 wrong finding: the official server recording (20261025_152841_gercek VoyagersPassCommand) VIP 25 = GL-Omega, 29 = 50 Horizon Shard."""
    vip = {r[0]: (r[1], r[2]) for r in AR.Voyagers(setup('voyagers')[0]).D['reward_pass']['vip']}
    assert vip[25] == ('equipment_lens_gl-omega', 1) and vip[29] == ('resource_collectable_horizon-shard', 50)
    assert vip[5] == ('equipment_lens_gl-chron', 1) and vip[15] == ('equipment_lens_gl-chron', 1)
    print('Voyagers VIP: ok (same as the recording: 25 GL-Omega, 29 50 Horizon Shard)')


def fiesta():
    pr, m, k = setup('fiesta')
    extra = types.SimpleNamespace(finish_hooks=[])
    f = FS.Fiesta(pr, m, extra, lambda s: None)
    titles = []
    f.titles = lambda key: titles.append(key) or []
    f.on_finish('fiesta_2')
    assert titles == []
    f.on_finish('fiesta_1')                                                          # Tranquil
    assert titles == ['title_fiestagate_dec2025']
    f.titles = None
    f.on_finish('fiesta_1')                                                          # not connected: no error
    print('Fiesta Gate: ok (Epoch Lit when Tranquil is completed)')


# ------------------------------------------------------------------ event gates
def event_gates():
    G = EKP.GATES
    kronos = take('kronos', 'XIII', 'Evil Clone Of Your Ship')
    clone = next(a for a in G['invasion']['waves'][6]['alien_spawns'] if a['name'] == 'Evil Clone Of Your Ship')
    for f in ('hp', 'shield', 'damage', 'reward', 'cargo', 'behavior', 'type'):
        assert clone[f] == kronos[f], f
    assert (clone['hp'], clone['shield'], clone['damage'], clone['behavior']['rocket']['damage']) == (750000, 500000, 35000, 1000)
    # Gygerim Overlord: kill reward 0-1 Indoctrine Oil (copied to the type, world.extra_loot gives it); 0-20 of the gate box is separate
    boss = next(a for a in G['quarantine']['waves'][1]['alien_spawns'] if a['name'] == 'Gygerim Overlord')
    assert boss['extra_reward'] == {'resource_collectable_indoctrineoil': [0, 1]}
    assert G['quarantine']['reward']['rolls'][0] == 'resource_collectable_indoctrineoil'     # forum: roulette table (ETKKAPI_I)
    types = {}
    EKP.register_npcs(types)
    assert types[EKP.npc_type('quarantine', 1, 1)]['extra_reward'] == {'resource_collectable_indoctrineoil': [0, 1]}
    # Plutus Cubi Portal CPU (adaptation probability), Demon Drone Box Inferno (0.25%)
    assert G['plutus']['reward']['chance'] == [['ammunition_specialammo_cubi-portal', 1, 0.02]]
    assert G['plutus_easy']['reward']['chance'] == [['ammunition_specialammo_cubi-portal', 1, 0.01]]
    boxes = [a['box'] for w in G['vortex']['waves'] for a in w['alien_spawns'] if a.get('box', {}).get('type') == 'DEMON_BOX']
    assert boxes and all([r[0], r[2]] == ['drone_designs_drone-inferno', 0.25] for b in boxes for r in b['contents']
                         if r[0] == 'drone_designs_drone-inferno')
    assert all(any(r[0] == 'drone_designs_drone-inferno' for r in b['contents']) and any(r[0] == 'drone_designs_frost' for r in b['contents'])
               for b in boxes)
    # Plutus Box's modules: the current gate page (2026-01-16) lists XHD01, XU01 is only on the 2023 box page
    pl = [a['box'] for w in G['plutus']['waves'] for a in w['alien_spawns'] if a.get('box', {}).get('type') == 'GOP_NORMAL_BOX']
    assert pl and all(any(r[0] == 'equipment_shipupgrade_dmg-xhd01' for r in b['contents']) for b in pl)
    print('Event gates: ok (Invasion VII Evil You, Overlord oil, Plutus Cubi Portal, Demon Box Inferno)')


def hitac_ranking():
    """MODULLER-21 wrong finding: the Hitac Assault (Pursuit of Prestige) ranking is in the TITLE_FRENZY table of title_hunt (rankType 12)."""
    t = RK.TABLES[UA.RANK_TYPE]['ranges']
    top = next(r for r in t if r['from_'] == 1)
    assert {l for l, n in top['items']} >= {'equipment_shipupgrade_dmg-xt10', 'equipment_shipupgrade_hp-xt10',
                                              'equipment_shipupgrade_shd-xt10', 'equipment_shipupgrade_spc-xt10'}
    assert [l for l, n in next(r for r in t if r['from_'] == 11)['items'] if 'xt10' in l] == ['equipment_shipupgrade_dmg-xt10']
    print('Hitac ranking: ok (the XT10 modules are already in the table)')


# ------------------------------------------------------------------ monthly ranking
def monthly_ranking():
    now = time.mktime((2026, 10, 1, 12, 0, 0, 0, 0, -1))
    expected = {21: (100, 'title_monthlyranking-general', 'monthly_general'), 20: (80, 'title_monthlyranking-pilot', 'monthly_pilot'),
                18: (80, 'title_monthlyranking-pilot', 'monthly_pilot'), 17: (60, 'title_monthlyranking-pilot', 'monthly_pilot'),
                15: (60, 'title_monthlyranking-pilot', 'monthly_pilot'), 14: (40, 'title_monthlyranking-pilot', 'monthly_pilot'),
                11: (40, 'title_monthlyranking-pilot', 'monthly_pilot'), 10: (20, 'title_monthlyranking-pilot', 'monthly_pilot'),
                6: (20, 'title_monthlyranking-pilot', 'monthly_pilot'), 5: (0, None, None), 1: (0, None, None)}
    for rank, (tokens, title, kind) in expected.items():
        pr = setup('monthly%d' % rank)[0]
        fired = []
        pr.ach = lambda k, **kw: fired.append(k) or []
        pr.d['rank'] = dict(ay='2026-09', rank=rank, day='2026-09-30',
                             history={'2026-08-31': dict(points=100, ep=0, honor=0), '2026-09-15': dict(points=200, ep=0, honor=0)})
        RT.daily_rank(pr, now)
        assert pr.resource(RT.CHAMPION) == tokens and fired == ([kind] if kind else []), (rank, tokens, fired)
        assert BS.state(pr)['titles'] == ([title] if title else []), rank
    assert BS.SERVER_SIDE['achievement_monthlyranking-general'] == 'monthly_general'
    assert BS.SERVER_SIDE['achievement_monthlyranking-pilot'] == 'monthly_pilot'
    print('Monthly ranking: ok (100/80/60/40/20 Champion Token, General of the Month, Acclaimed Pilot, none outside the top 50)')


def main():
    delta()
    zeta()
    kappa()
    kronos()
    kuiper()
    lucky_sources()
    kappa_booster()
    titles()
    bonus_pool()
    dispatch()
    nano()
    echoes()
    trinity()
    pm_cargo()
    voyagers_vip()
    fiesta()
    event_gates()
    hitac_ranking()
    monthly_ranking()
    print('OK: wiki audit GATE1 (Delta, Zeta, Kappa, Kronos, Kuiper values, lucky resources, titles, bonus pool, Dispatch, '
          'Nano Hull, Echoes, Trinity, pm_ cargo, Fiesta, Invasion VII, Overlord, Plutus, Demon Box, monthly ranking)')


if __name__ == '__main__':
    main()
