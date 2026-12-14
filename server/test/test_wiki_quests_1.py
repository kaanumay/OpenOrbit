"""Wiki scan QUEST1 test (main quests, challenges, epic and Blacklight quests; no client):
- reward items (ILERLEME-20, GOREVLER-1, 2, 4, 6-11): the Extra Energy / Log Disk / Jump Voucher /
  Repair Voucher of New Company Policy and Proven Pilot, Lab CPU-2, darkorbitwiki's EP / honor values, the EPHON-100 recipe of Edges of Reality; level 0 (GOREVLER-3, 5);
  new reward ids are in the client's catalog;
- challenge additions (GOREVLER-12, 13, 14, 193-208): staying 10 min in A mixed bag of rocks, point quests (Endurium shortage, Far reaches,
  One-minute Streuner; finishing score = the number killed, the best is kept), with coordinates (Death race), with MISCELLANEOUS sub-conditions (Test of
  courage, Foreign territory, Blind man's bluff), ammunition-restricted (Laser malfunction, Lordakians, Martyr), the "all damage" and "ammunition record"
  displays, SALVAGE (Gather ore), KILL_NPCS (Dead easy), company-specific copies (Explore your home galaxy, Wormhole research,
  The navigator: visible only to a pilot of that company);
- measurement (GOREVLER-16): COORDINATES (radius, map, per-second position event), ENDURANCE (position tick ms; the minute event does not count), SALVAGE
  (only a cargo box and the right ore), SELL_ORE with the old ore id (after the first 4 ores too), USE_ORE_UPDATE (upgrade in the
  laboratory), IN_CLAN, FINISH_STARTER_GATE, STEAL (not measured: there is no rival player cargo);
- Blacklight (GOREVLER-17-30): 13 new quests (Assembly recipe, Blacklight Trace, upgrade, Mindfire Behemoth damage), Kill On Sight
  is deliberately absent;
- epic (GOREVLER-37-50): 14 new chain-end quests, their rewards, some flows (Ultimate Sacrifice death, Thin Red Line time limit,
  Justifiable Xen-icide gate alien, Deus Ex Management), the "own 4-2" and "5-X" positions;
- Preemptive Strike Force (GOREVLER-31) and Audacity (GOREVLER-32);
- world (session): the per-second position tick goes to the quests, MISCELLANEOUS state, laboratory upgrade, cargo box.
The real profile is not used.

Usage: python -I test_wiki_quests_1.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix='do_wiki_quest1_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import world                  # noqa: E402
import quest as G             # noqa: E402
import quest_tracker as GT      # noqa: E402
import map_links as H            # noqa: E402
from player_profile import Profile     # noqa: E402
from test_quest import FakeSock      # noqa: E402

DATA = os.path.join(SERVER, 'data')
SUFFIXES = json.load(open(os.path.join(DATA, 'quest_extras.json'), encoding='utf8'))
CLIENT = json.load(open(os.path.join(DATA, 'client_items.json'), encoding='utf8'))['items']

EIC, MMO, VRU = 2, 1, 3
BL_OWN, BL_ENEMY = 307, 306          # BL-2 and BL-1 for the EIC
TRACE = 'resource_collectable_blacklight-trace'
GRANTED = []
T = {}                               # session: pr (profile), g (quests)


def rate(with_world=False):
    """Session (without a world; with a world via ReadyRequest at 2-1). Level 30, EIC; quest rewards are written to GRANTED."""
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profil%d.json' % with_world))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(level=30, factionId=EIC)
    pr.d['quests']['active'] = {}
    pr.d['ores'] = []
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    if with_world:
        s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
        end = time.time() + 5
        while s.world.near_assets is None and time.time() < end:
            time.sleep(0.05)
        world.sync()
    else:
        s.quest.grant = lambda loot, n: GRANTED.append((loot, n)) or []
    return pr, sock, s


def names(msgs):
    return [m[0] for m in msgs]


def cs(q):
    return list(G.conditions(G.QUESTS[q]['root']))


def cond(q, t, n=0):
    return [c for c in cs(q) if c['type'] == t][n]


def val(q, c):
    return T['g'].values(q).get(str(c['id']), 0)


def start(q, game_map=5, state=None):
    """Starts q as the only active quest (the earlier quests are done); state: the MISCELLANEOUS instantaneous state."""
    pr, g = T['pr'], T['g']
    with pr.lock:
        pr.d['quests']['active'] = {}
        pr.d['quests']['done'] = sorted((set(pr.d['quests']['done']) | {x for x in G.QUESTS[q]['previous'] if x in G.QUESTS}) - {q})
        pr.d['pilot']['level'] = max(30, G.QUESTS[q]['level'])
    g.map_id = game_map
    g.state = lambda: dict(state or {})
    msgs = g.accept(q)
    assert g.status(q)[0] == G.RUNNING, (q, g.status(q))
    return msgs


def click(n, ms=1000, game_map=None, x=0, y=0):
    """n position ticks (the world's per-second 'pos' event; ms: time elapsed per tick) -> the messages of all the ticks."""
    out = []
    for _ in range(n):
        out += T['g'].event('pos', x=x, y=y, ms=ms, map=game_map or T['g'].map_id)
    return out


def finished(msgs):
    return 'QuestCompletedCommand' in names(msgs)


def failed(msgs):
    return 'QuestFailedCommand' in names(msgs)


# ------------------------------------------------------------------ rewards and levels
def rewards():
    """ILERLEME-20, GOREVLER-1, 2, 4, 6-11: the dropped reward items and darkorbitwiki values."""
    r = lambda q: {l: n for l, n in G.QUESTS[q]['rewards']}
    new_ = r(20014)
    assert (new_['resource_extra-energy'], new_['resource_logfile'], new_['resource_jumpvoucher'], new_['resource_repairvoucher']) == \
        (100, 2, 2, 20), new_                                                              # New Company Policy (premium days are skipped)
    assert 'ship_piranha' in new_ and new_['equipment_extra_cpu_jp-01'] == 1 and len(new_) == 22
    assert r(20008)['resource_jumpvoucher'] == 2                                              # Proven Pilot
    assert r(110005)['equipment_extra_cpu_nc-awr-x'] == 1                                     # Race to a Rescue: Lab CPU-2
    assert (r(407001)['currency_experience'], r(409001)['currency_experience'], r(415001)['currency_experience'],
            r(413001)['currency_experience']) == (2600, 106200, 13000000, 3850000)        # forum 149871 + fandom
    assert r(124009)['currency_honour'] == 35000000                                           # Stay on the Line
    assert r(124019)['recipe_blueprint-ephon100-blacklight'] == 1                             # Edges of Reality
    assert G.QUESTS[105010]['level'] == 0 and G.QUESTS[105011]['level'] == 0               # record: minLevel 0
    # every reward of the new quests is money, in the client's catalog or (the only exception) the EPHON-100 recipe
    events_since = [q for q in SUFFIXES['quests'] if SUFFIXES['quests'][q]['source'] == 'darkorbitwiki'] + ['20012', '120027', '20014', '110005']
    for q in events_since:
        for loot, n in G.QUESTS[int(q)]['rewards']:
            assert n > 0 and (loot.startswith('currency_') or loot in CLIENT or loot == 'recipe_blueprint-ephon100-blacklight'), (q, loot)
    print('rewards: ok (ILERLEME-20, GOREVLER-1-11)')


# ------------------------------------------------------------------ challenge additions
def mixed_bag():
    """GOREVLER-12: staying 10 minutes beside 10/10/10 ores (no time limit)."""
    q = G.QUESTS[12]
    assert 'duration_sec' not in q and q['source'] == 'darkorbitwiki'
    start(12)
    stay = cond(12, G.ENDURANCE)
    assert stay['targetValue'] == 600000
    for ore in ('prometium', 'endurium', 'terbium'):
        msgs = T['g'].event('loot', loot='resource_ore_' + ore, amount=10)
    assert not finished(msgs)
    msgs = click(9, ms=60000)
    assert not finished(msgs) and val(12, stay) == 540000
    assert T['g'].event('minute') == []                                          # the minute event no longer counts (the position tick does)
    GRANTED.clear()
    assert finished(click(1, ms=60000)) and ('currency_credits', 2000) in GRANTED
    print('A mixed bag of rocks: ok')


def point_quests():
    """GOREVLER-13, 14, 203: finishing score = the number killed, the personal best is the highest score; can be taken again."""
    pr, g = T['pr'], T['g']
    for q, npc, target in ((26, 2, lambda: g.event('loot', loot='resource_ore_endurium', amount=15)),
                          (193, 1, None), (10, 1, None)):
        sc = G.QUESTS[q]
        assert sc['points'] and sc['challenge'] and not sc['rewards']
        pid = sc['points'][0]
        assert next(c for c in cs(q) if c['id'] == pid)['mandatory'] is False
        best = 0
        for once, count in enumerate((3, 5, 1)):
            start(q)
            for _ in range(count):
                g.event('kill', npc=npc)
            if q == 26:
                msgs = target()
            elif q == 193:
                g.event('distance', count=15000)
                g.event('loot', loot='resource_ore_prometium', amount=5)
                msgs = g.event('loot', loot='resource_ore_endurium', amount=5)
            else:
                msgs = click(1, ms=60000)
            assert finished(msgs), (q, once)
            done = next(m[1] for m in msgs if m[0] == 'QuestCompletedCommand')
            assert done['rating'] == count                                              # this round's score
            best = max(best, count)
            assert pr.d['quests']['score'][str(q)] == best                                  # personal best: most kills
    assert G.QUESTS[26]['duration_sec'] == 240 and G.QUESTS[26]['failed'] == [{'type': 'death'}]
    # Far reaches: three sequential conditions + a continuously open point condition
    assert G.QUESTS[193]['root']['mandatoryCount'] == 1
    print('point quests: ok (Endurium shortage, Far reaches, One-minute Streuner)')


# ------------------------------------------------------------------ coordinates, ENDURANCE, MISCELLANEOUS
def coordinate():
    """GOREVLER-16 (COORDINATES), 196 (Death race), 43 (Front Lines): radius, map and per-second position event."""
    g = T['g']
    q = G.QUESTS[44]
    assert q['failed'] == [{'type': 'death'}] and not q['rewards']
    start(44, game_map=16)
    payment = cond(44, G.VISIT_MAP)
    sub = next(s for s in payment['subConditions'] if s['type'] == G.COORDINATES)
    assert sub['matches'] == ['21000', '13500', '500']                                       # [x*100, y*100, radius]
    d = g.definition(44)
    assert any(s['type'] == G.COORDINATES and s['matches'] == ['21000', '13500', '500']
               for c in G.conditions(d['rootCase']) for s in c['subConditions'])             # goes to the client as it is
    assert g.event('map', map=16) == []                                                      # a map visit alone is not enough
    assert g.event('pos', map=16, x=21600, y=13500) == []                                    # outside the radius (600)
    assert g.event('pos', map=15, x=21000, y=13500) == []                                    # another map
    assert val(44, payment) == 0
    g.event('pos', map=16, x=21300, y=13200)                                                 # 424 units
    assert val(44, payment) == 1
    for x, y in ((28000, 1400), (28000, 25600), (7000, 13500)):
        msgs = g.event('pos', map=16, x=x, y=y)
    assert finished(msgs)
    start(44, game_map=16)
    assert failed(g.broken('death'))                                                       # dying breaks it
    # Front Lines: sequential; aliens, PvP, coordinates, then 5 minutes at 4-4
    start(411001, game_map=16)
    for npc, n in ((5, 10), (20, 3)):
        for _ in range(n):
            g.event('kill', npc=npc)
    for _ in range(10):
        g.event('kill_player', faction=MMO, ship=10, map=16)
    stay = cond(411001, G.ENDURANCE)
    click(5, ms=60000)
    assert val(411001, stay) == 0                                                              # staying without the coordinates does not count
    g.event('pos', map=16, x=20500, y=12900)
    assert not finished(click(4, ms=60000, x=20500, y=12900)) and val(411001, stay) == 240000
    assert finished(click(1, ms=60000, x=20500, y=12900))
    print('coordinates: ok (COORDINATES, Death race, Front Lines)')


def state_conditions():
    """GOREVLER-16, 198, 202, 204, 193: the MISCELLANEOUS sub-condition looks at the instantaneous state (hidden, radiation, low health)."""
    g = T['g']
    # Test of courage: fly 10,000 units in a radiation zone, 60 s time, without dying
    q = G.QUESTS[42]
    assert q['duration_sec'] == 60 and q['failed'] == [{'type': 'death'}]
    uc = cond(42, 13)
    assert [s['matches'] for s in uc['subConditions'] if s['type'] == G.MISCELLANEOUS] == [['5']]
    start(42, state={'radiation': False})
    g.event('distance', count=5000)
    assert val(42, uc) == 0                                                                    # does not count outside radiation
    g.state = lambda: {'radiation': True}
    g.event('distance', count=9000)
    assert val(42, uc) == 9000
    assert finished(g.event('distance', count=1000))
    # Foreign territory: staying visible on the enemy X-1 (15 min), without exceeding 400,000 damage
    assert G.QUESTS[172]['failed'] == [{'type': 'damage', 'cap': 400000}]
    start(172, game_map=1, state={'hidden': True})
    stay = cond(172, G.ENDURANCE)
    assert [s['matches'] for s in stay['subConditions'] if s['type'] == G.MISCELLANEOUS] == [['3']]
    click(5, ms=60000)
    assert val(172, stay) == 0                                                                 # does not count while hidden
    g.state = lambda: {'hidden': False}
    click(5, ms=60000, game_map=9)                                                               # 3-1 is an enemy X-1 too
    assert val(172, stay) == 300000
    click(5, ms=60000, game_map=5)                                                               # its own map does not count
    assert val(172, stay) == 300000
    assert failed(g.event('damage_taken', count=400000))
    # Blind man's bluff: first take 523,000 damage (the company's X-5s), then be visible at 4-4 with low health for 3 min; without dying
    start(180, game_map=21, state={})
    damage, stay = cond(180, 9), cond(180, G.ENDURANCE)
    assert [s['matches'] for s in stay['subConditions'] if s['type'] == G.MISCELLANEOUS] == [['3'], ['7']]
    g.event('damage_taken', count=523000, map=21)
    assert val(180, damage) == 523000
    g.map_id = 16
    for state in ({'hidden': False, 'low_hp': False}, {'hidden': True, 'low_hp': True}):
        g.state = lambda d=state: d
        click(10, ms=60000)
        assert val(180, stay) == 0, state
    g.state = lambda: {'hidden': False, 'low_hp': True}
    assert finished(click(3, ms=60000))
    print('MISCELLANEOUS: ok (Test of courage, Foreign territory, Blind man\'s bluff)')


def displays_and_ammo():
    """GOREVLER-16, 200-205: DAMAGE ('all damage') and SAVE_AMMUNITION display, ammunition restriction (fails when used)."""
    g = T['g']
    # Crystal dust: damage is recorded, the condition is not completed
    start(27)
    damage = cond(27, G.DAMAGE)
    assert not damage['mandatory'] and damage['targetValue'] == 0
    g.event('damage_taken', count=1234)
    assert val(27, damage) == 1234
    msgs = []
    for npc, n in ((9, 12), (10, 6), (22, 1), (37, 1)):
        for _ in range(n):
            msgs = g.event('kill', npc=npc)
    assert finished(msgs)
    # Laser malfunction I/II: laser ammunition forbidden, rockets free; the ammunition counter 0 (infinite ammunition setting) does not break the restriction
    for q in (183, 184, 185):
        assert {'type': 'ammunition', 'ammo_class': '1'} in G.QUESTS[q]['failed']
        start(q)
        hour = cond(q, 21)
        assert hour['targetValue'] == 0 and not hour['mandatory'] and hour['matches'] == ['1', '0']
        assert not failed(g.event('ammo', loot='ammunition_rocket_r-310', count=1))
        assert not failed(g.event('ammo', loot='ammunition_laser_lcb-10', count=0))
        assert failed(g.event('ammo', loot='ammunition_laser_lcb-10', count=2)), q
    assert {'type': 'damage', 'cap': 10000} in G.QUESTS[185]['failed'] and {'type': 'death'} in G.QUESTS[185]['failed']
    # Martyr: no weapon at all (laser, rocket, mine), damage is recorded; one minute each on 1-4, 2-4 and 3-4
    assert {'type': 'ammunition', 'ammo_class': '0'} in G.QUESTS[175]['failed']
    for loot in ('ammunition_laser_lcb-10', 'ammunition_rocket_r-310', 'ammunition_mine_ddm-01'):
        start(175)
        assert failed(g.event('ammo', loot=loot, count=1)), loot
    start(175)
    assert not failed(g.event('ammo', loot='ammunition_specialammo_emp-01', count=1))      # special ammunition does not count as a weapon
    hour = cond(175, 21)
    assert hour['matches'] == ['0', '0'] and not hour['mandatory']
    print('displays and ammunition restriction: ok')


def salvage_and_kill_npcs():
    """GOREVLER-16 (SALVAGE, KILL_NPCS), 199 (Gather ore), 195 (Dead easy)."""
    g = T['g']
    c = {'type': 23, 'matches': ['0', '0', '0', '0', '1'], 'subConditions': []}
    assert GT.measure(c, 'loot', {'loot': 'resource_ore_prometium', 'amount': 7, 'box': True}) == 7
    assert GT.measure(c, 'loot', {'loot': 'resource_ore_prometium', 'amount': 7}) == 0               # not a box: mining, reward
    assert GT.measure(c, 'loot', {'loot': 'resource_ore_endurium', 'amount': 7, 'box': True}) == 0  # another ore
    assert GT.measure(dict(c, matches=['0', '0', '0', '0', '0']), 'loot', {'loot': 'resource_ore_terbium', 'amount': 3, 'box': True}) == 3
    assert GT.measure(dict(c, matches=['1', '0', '0', '0', '0']), 'loot', {'loot': 'resource_ore_terbium', 'amount': 3, 'box': True}) == 0
    # Gather ore: 20,000 Prometium from boxes, then Streuner (sequential)
    start(166)
    lv = cond(166, 23)
    assert lv['targetValue'] == 20000
    g.event('loot', loot='resource_ore_prometium', amount=20000)
    assert val(166, lv) == 0
    g.event('loot', loot='resource_ore_prometium', amount=20000, box=True)
    assert val(166, lv) == 20000
    streuner = int(cond(166, G.KILL_NPC)['matches'][0])
    assert not finished(g.event('kill', npc=streuner, map=1))                                    # another company's X-1 does not count
    assert finished(g.event('kill', npc=streuner, map=5))
    # Dead easy: Streuner + Lordakia + Mordon (whichever) 25 total, 10 Prometium, 10 Endurium
    start(20)
    location = cond(20, 27)
    assert location['matches'] == ['1', '2', '3'] and location['targetValue'] == 25
    g.event('kill', npc=4)
    assert val(20, location) == 0
    for npc in (1, 2, 3):
        for _ in range(8):
            g.event('kill', npc=npc)
    assert val(20, location) == 24
    g.event('loot', loot='resource_ore_prometium', amount=10)
    g.event('loot', loot='resource_ore_endurium', amount=10)
    assert finished(g.event('kill', npc=1))
    print('SALVAGE and KILL_NPCS: ok (Gather ore, Dead easy)')


def sell_and_upgrade():
    """GOREVLER-16: SELL_ORE with the old ore id (Prometid/Duranium/Seprom/Palladium too), USE_ORE_UPDATE, IN_CLAN, STEAL."""
    sell = lambda old: {'type': 52, 'matches': [old], 'subConditions': []}
    for ore, old in ((0, '1'), (1, '2'), (4, '11'), (5, '12'), (6, '13'), (7, '14'), (8, '15'), (28, '42')):
        assert GT.measure(sell(old), 'sell', {'ore': ore, 'amount': 5}) == 5, (ore, old)
        other = '1' if old != '1' else '2'
        assert GT.measure(sell(other), 'sell', {'ore': ore, 'amount': 5}) == 0
    up = {'type': 72, 'matches': ['LASER', 'PROMERIUM'], 'subConditions': []}
    assert GT.measure(up, 'ore_update', {'type': 'LASER', 'ore': 'resource_ore_promerium'}) == 1
    assert GT.measure(up, 'ore_update', {'type': 'ROCKET', 'ore': 'resource_ore_promerium'}) == 0
    assert GT.measure(up, 'ore_update', {'type': 'LASER', 'ore': 'resource_ore_prometid'}) == 0
    assert GT.measure({'type': 66, 'matches': [], 'subConditions': []}, 'clan', {}) == 1                 # IN_CLAN
    steal = {'type': 24, 'matches': ['0', '0'], 'subConditions': []}
    assert GT.measure(steal, 'loot', {'loot': 'resource_ore_prometium', 'amount': 5, 'box': True}) == 0  # no rival player cargo (STEAL)
    assert any(c['type'] == 24 for c in cs(418001)) and G.QUESTS[418001]['pvp']                          # the definition exists, waiting for a bot player
    print('SELL_ORE, USE_ORE_UPDATE, IN_CLAN, STEAL: ok')


# ------------------------------------------------------------------ company-specific copies
def company_copies():
    """GOREVLER-197, 206, 207: visible only to a pilot of that company (the EIC versions in the record 186, 181, 191)."""
    pr, g = T['pr'], T['g']
    groups = {MMO: (17, 170, 190), EIC: (186, 181, 191), VRU: (187, 182, 192)}
    for fac, qs in groups.items():
        pr.d['pilot']['factionId'] = fac
        for f2, q2 in groups.items():
            for q in q2:
                assert g.visible(q, G.offered()) == (f2 == fac), (fac, q)
                assert G.QUESTS[q]['company'] == f2
    pr.d['pilot']['factionId'] = EIC
    for a, b in ((17, 186), (187, 186), (170, 181), (182, 181), (190, 191), (192, 191)):
        assert G.QUESTS[a]['level'] == G.QUESTS[b]['level'] and G.QUESTS[a]['icon'] == G.QUESTS[b]['icon']
    # Explore your home galaxy: sequential, coordinates on their own X-1; Wormhole research: coordinates at 4-5, then their own X-1
    wr = cs(181)
    assert wr[0]['matches'] == ['@4-5'] and [s['matches'] for s in wr[0]['subConditions'] if s['type'] == G.COORDINATES] == [['21000', '13000', '500']]
    print('company copies: ok')


def maps():
    """'own 4-2' (the company's PvP map), '5-X' (5-1..5-4) positions."""
    for fac, name in ((MMO, '4-1'), (EIC, '4-2'), (VRU, '4-3')):
        assert [H.name(m) for m in G.maps_for('own 4-2', fac)] == [name]
    assert [H.name(m) for m in G.maps_for('5-X', EIC)] == ['5-1', '5-2', '5-3', '5-4']
    assert [H.name(m) for m in G.maps_for('2-X', EIC)] == ['2-%d' % n for n in range(1, 9)]
    print('map positions: ok')


# ------------------------------------------------------------------ starter quests
def beginning():
    """GOREVLER-31 (Preemptive Strike Force), 32 (Audacity)."""
    g = T['g']
    q = G.QUESTS[20012]
    assert q['previous'] == [471] and q['level'] == 0 and q['rewards'] == [['resource_extra-energy', 100]] and q['kinds'] == [2]
    assert [c['type'] for c in cs(20012)] == [68, G.VISIT_QUEST_GIVER]
    start(20012)
    gate = cond(20012, 68)
    g.event('gate', type='ALPHA')
    assert val(20012, gate) == 0                                                               # only the starter gate
    g.event('giver')
    assert val(20012, cond(20012, G.VISIT_QUEST_GIVER)) == 0                                     # sequential: the attack first
    g.event('gate', type='STARTER_GATE')
    assert val(20012, gate) == 1
    GRANTED.clear()
    assert finished(g.event('giver')) and ('resource_extra-energy', 100) in GRANTED
    # Audacity: reach the enemy X-1 (100/70) and stay 5 min, then the same on the enemy X-8
    q = G.QUESTS[120027]
    assert q['level'] == 20 and ['resource_logfile', 20] in q['rewards'] and ['currency_experience', 75000000] in q['rewards']
    start(120027, game_map=1)
    v1, v8 = cond(120027, G.VISIT_MAP, 0), cond(120027, G.VISIT_MAP, 1)
    assert [s['matches'] for s in v1['subConditions']] == [['10000', '7000', '500']]
    g.event('pos', map=1, x=10000, y=7000)
    assert val(120027, v1) == 1
    click(5, ms=60000, game_map=1)
    assert val(120027, cond(120027, G.ENDURANCE, 1)) == 0                                        # sequential: the second stay is not active yet
    g.event('pos', map=20, x=10000, y=7000)                                                    # 1-8: enemy X-8
    assert val(120027, v8) == 1
    assert finished(click(5, ms=60000, game_map=20))
    print('starter quests: ok (Preemptive Strike Force, Audacity)')


# ------------------------------------------------------------------ Blacklight
def blacklight():
    """GOREVLER-17-30: 13 new Blacklight quests."""
    g = T['g']
    new_ = (117041, 117052, 117053, 117055, 117057, 117059, 117076, 117078, 117079, 124001, 124002, 124024)
    assert all(q in G.QUESTS and G.QUESTS[q]['source'] == 'darkorbitwiki' for q in new_)
    assert 117077 in G.QUESTS and dict(G.QUESTS[117077]['rewards'])['currency_experience'] == 55000000     # forum 149871: Kill On Sight              # Kill On Sight: no condition / reward in the source
    assert not set(map(str, new_)) & set(SUFFIXES['_skipped'])
    # recipe collecting (Assembly): COLLECT_BUILT_RECIPE with the recipe's id
    for q, recipe in ((117052, 'recipe_blueprint-prometheus-laser'), (117053, 'recipe_blueprint-a-bl-laser-ammo'),
                     (117055, 'recipe_blueprint-blacklight-cipher'), (124024, 'recipe_blueprint-ephon100-blacklight')):
        c = cond(q, 85)
        assert c['matches'] == [recipe]
        start(q, game_map=BL_OWN)
        g.event('assembly_collect', recipe='recipe_blueprint-baska', count=1)
        assert val(q, c) == 0
    assert cond(124024, 85)['targetValue'] == 5 and G.QUESTS[124024]['rewards'][0] == ['currency_experience', 200000000]
    start(117055, game_map=BL_OWN)
    GRANTED.clear()
    assert finished(g.event('assembly_collect', recipe='recipe_blueprint-blacklight-cipher', count=1))
    assert ('resource_booty-key-blacklight-cipher', 2) in GRANTED
    # 117052: 4,000 Rinusk + the Prometheus Laser recipe
    start(117052, game_map=BL_OWN)
    g.event('loot', loot='resource_collectable_rinusk', amount=4000)
    assert finished(g.event('assembly_collect', recipe='recipe_blueprint-prometheus-laser', count=1))
    # Blacklight Trace: 117057 (7 min), 117059 (1 hour), 124001 (enemy X-BL), 124002
    assert G.QUESTS[117057]['duration_sec'] == 420 and G.QUESTS[117059]['duration_sec'] == 3600
    start(117057, game_map=BL_OWN)
    assert finished(g.event('loot', loot=TRACE, amount=100))
    start(117059, game_map=BL_OWN)
    assert not finished(g.event('loot', loot=TRACE, amount=999)) and finished(g.event('loot', loot=TRACE, amount=1))
    start(124001, game_map=BL_OWN)
    g.event('loot', loot=TRACE, amount=200)
    assert val(124001, cond(124001, 67)) == 0                                                   # does not count on their own X-BL
    g.map_id = BL_ENEMY
    assert finished(g.event('loot', loot=TRACE, amount=200))
    start(124002, game_map=BL_ENEMY)
    g.event('loot', loot='resource_collectable_rinusk', amount=2000)
    assert finished(g.event('loot', loot=TRACE, amount=400))
    # Within the Limits: 10 Impulse II (on their own X-BL) + upgrade laser and rocket with Promerium
    start(117041, game_map=BL_OWN)
    impulse = int(cond(117041, G.KILL_NPC)['matches'][0])
    for _ in range(10):
        g.event('kill', npc=impulse)
    g.event('ore_update', type='LASER', ore='resource_ore_promerium')
    assert val(117041, cond(117041, 72, 1)) == 0
    assert finished(g.event('ore_update', type='ROCKET', ore='resource_ore_promerium'))
    # Indoctrine Infection: 75 million damage to the Mindfire Behemoth (on the X-BL maps)
    start(117076, game_map=BL_ENEMY)
    dc = cond(117076, 29)
    npc = dc['matches'][1]
    g.event('damage', npc=int(npc) + 1, count=10 ** 8)
    assert val(117076, dc) == 0
    assert finished(g.event('damage', npc=int(npc), count=75000000))
    # Make Some Noise: 100 million NPC damage + 5 million damage taken; Too Little, Too Late: bot players are needed
    start(117078, game_map=BL_OWN)
    g.event('damage', npc=77, count=100000000)
    assert finished(g.event('damage_taken', count=5000000))
    assert G.QUESTS[117079]['pvp'] and G.QUESTS[117079]['level'] == 24
    assert [c['type'] for c in cs(117079)] == [13, 3, 6, 28]
    print('Blacklight: ok (13 quests)')


# ------------------------------------------------------------------ epic
def epics():
    """GOREVLER-37-50: 14 new epic chain ends."""
    g = T['g']
    epic = (405001, 406001, 408001, 410001, 411001, 412002, 414001, 416001, 417001, 418001, 419001, 420001, 420002, 421001)
    for q in epic:
        v = G.QUESTS[q]
        assert v['kinds'] == [2] and v['source'] == 'darkorbitwiki' and v['previous'] == sorted(v['previous']) and v['rewards'], q
        assert str(q) not in SUFFIXES['_skipped']
    assert {q: G.QUESTS[q]['level'] for q in epic} == {405001: 5, 406001: 6, 408001: 8, 410001: 10, 411001: 11, 412002: 12, 414001: 14,
                                                       416001: 16, 417001: 17, 418001: 18, 419001: 19, 420001: 20, 420002: 20, 421001: 21}
    r = lambda q: dict(G.QUESTS[q]['rewards'])
    assert r(405001)['equipment_extra_cpu_jp-01'] == 1 and r(406001)['equipment_generator_shield_sg3n-a02'] == 1
    assert r(408001)['drone_flax'] == 1 and r(410001)['equipment_extra_cpu_sle-01'] == 1
    assert r(412002)['equipment_extra_cpu_min-t01'] == 1 and r(412002)['resource_logfile'] == 30
    assert r(418001)['resource_booty-key'] == 5 and r(419001)['booster_hon-b01'] == 1      # forum 149871: Honor Point Boost
    assert r(421001)['drone_designs_havoc'] == 1 and r(421001)['booster_cd-b01'] == 1
    assert r(420001) == {'currency_experience': 55134000, 'currency_honour': 5000, 'currency_credits': 400000}
    # Ultimate Sacrifice: dying on their own 4-X (DIE + map), does not count before dying
    start(410001, game_map=14)
    die = cond(410001, 35)
    assert [s['matches'] for s in die['subConditions']] == [['@own X-4']]
    assert cond(410001, G.VISIT_MAP)['matches'] == ['@own 4-2'] and g.resolve(['@own 4-2']) == [str(m) for m in G.maps_for('own 4-2', EIC)]
    outbid = lambda *ev: [m for e in ev for m in g.event(e[0], **e[1])]
    assert val(410001, die) == 0 and g.event('death') == []                                  # sequential: death does not count before the earlier conditions finish
    g.map_id = 14
    outbid(('map', {'map': 14}))
    for _ in range(10):
        g.event('bonus')
    for x, y in ((11600, 4000), (2000, 2000), (4000, 9500)):
        g.event('pos', map=14, x=x, y=y)
    g.map_id = 8
    g.event('map', map=8)
    for npc, n in ((4, 15), (5, 1)):
        for _ in range(n):
            g.event('kill', npc=npc)
    g.event('ammo', loot='ammunition_laser_lcb-10', count=2500)
    g.event('damage', npc=20, count=30000)
    g.map_id = 14
    g.event('death')
    assert val(410001, die) == 0                                                            # dying outside their own X-4 does not count
    g.map_id = 8
    g.event('death')
    assert val(410001, die) == 1 and finished(g.event('giver'))
    # Thin Red Line: 1 hour, without dying, 20 players
    assert G.QUESTS[419001]['duration_sec'] == 3600 and G.QUESTS[419001]['pvp'] and G.QUESTS[419001]['failed'] == [{'type': 'death'}]
    start(419001, game_map=16)
    for _ in range(19):
        g.event('kill_player', faction=MMO, ship=10, map=16)
    assert failed(g.broken('death'))
    start(419001, game_map=16)
    for _ in range(19):
        g.event('kill_player', faction=VRU, ship=10, map=16)
    assert finished(g.event('kill_player', faction=MMO, ship=10, map=16))
    # Justifiable Xen-icide: Emperor Kristallon at Hades Gate; Deus Ex Management: Falcon, Battleray, Evil Clone
    start(420001, game_map=int(G.maps_for('Hades Gate', EIC)[0]))
    extra = cond(420001, G.KILL_NPC)
    assert extra['matches'] == ['115']
    assert finished(g.event('kill', npc=115))
    start(421001)
    msgs = []
    for npc, n in ((120, 3), (62, 25), (103, 1)):
        for _ in range(n):
            msgs = g.event('kill', npc=npc)
    GRANTED.clear()
    assert finished(msgs)
    # Power Vacuum: laboratory upgrades (Duranium shield, Prometid laser) in order
    start(406001)
    shield, laser = cond(406001, 72, 0), cond(406001, 72, 1)
    assert shield['matches'] == ['SHIELD', 'DURANIUM'] and laser['matches'] == ['LASER', 'PROMETID']
    g.event('ore_update', type='LASER', ore='resource_ore_prometid')
    assert val(406001, laser) == 0                                                            # sequential: the shield first
    g.event('ore_update', type='SHIELD', ore='resource_ore_duranium')
    assert val(406001, shield) == 1
    # Beneath the Terran Flag: 200 ore from boxes, the Melter and Devourer at the Zeta gate
    assert [c['matches'] for c in cs(418001) if c['type'] == G.KILL_NPC and c['subConditions']] == [['65'], ['66']]
    assert cond(418001, 23)['targetValue'] == 200 and cond(418001, 24)['targetValue'] == 30
    # Declaration of War: selling Prometid with the old id, laser upgrade with Seprom
    assert cond(414001, G.SELL_ORE)['matches'] == ['11'] and cond(414001, 72)['matches'] == ['LASER', 'SEPROM']
    print('epic: ok (14 quests)')


# ------------------------------------------------------------------ world
def world_part():
    """World (2-1): the per-second position tick goes to the quests, MISCELLANEOUS state, laboratory upgrade, cargo box."""
    pr, sock, s = rate(with_world=True)
    w, g = s.world, s.quest
    g.grant = lambda loot, n: GRANTED.append((loot, n)) or []
    try:
        with w.lock:
            assert w.quest_state() == {'hidden': False, 'radiation': False, 'low_hp': False}
            pr.d['ship']['hitPoints'] = 1
            assert w.quest_state()['low_hp'] is True
            pr.d['ship']['hitPoints'] = pr.d['ship']['hitMax']
        assert g.state()['hidden'] is False                                                      # the session state reads from the world
        # per-second position tick: the "stay 10 minutes" condition advances at least two seconds in about two seconds
        g.accept(12)
        stay = cond(12, G.ENDURANCE)
        assert _wait(lambda: g.values(12).get(str(stay['id']), 0) >= 2000)
        # laboratory: laser and rocket with Promerium
        g.accept(117041)
        laser, rocket = cond(117041, 72, 0), cond(117041, 72, 1)
        pr.add_ores({6: 5})
        ore = lambda t, n: {'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': t}, 'count': n}
        s.on_packet('LabUpdateItemRequest', 0, {'itemToUpdate': {'_': 'LabItemModule', 'itemValue': 0}, 'updateWith': ore(6, 1)}, None)
        assert g.values(117041).get(str(laser['id']), 0) == 1 and g.values(117041).get(str(rocket['id']), 0) == 0
        s.on_packet('LabUpdateItemRequest', 0, {'itemToUpdate': {'_': 'LabItemModule', 'itemValue': 1}, 'updateWith': ore(6, 1)}, None)
        assert g.values(117041).get(str(rocket['id']), 0) == 1
        # cargo box: SALVAGE (Gather ore) counts with the box mark
        g.accept(166)
        lv = cond(166, 23)
        with w.lock:
            x, y = w.hero_pos()
            h = w.drop_box('FROM_SHIP', x, y, {0: 7}, 60)
        assert w.take_box(h)
        assert g.values(166).get(str(lv['id']), 0) == 7, g.values(166)
        # clan: IN_CLAN event (the current state on accepting the quest)
        events = []
        original = g.event
        g.event = lambda kind, **kw: events.append(kind) or original(kind, **kw)
        pr.d['clan'] = 'x'
        s.quest_state_events()
        g.event = original
        assert 'clan' in events
    finally:
        if s.world:
            s.world.stop()
    print('world: ok (position tick, state, laboratory, cargo box, clan)')


def _wait(pred, sec=8.0):
    end = time.time() + sec
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return False


def main():
    rewards()
    pr, sock, s = rate()
    T.update(pr=pr, g=s.quest)
    mixed_bag()
    point_quests()
    coordinate()
    state_conditions()
    displays_and_ammo()
    salvage_and_kill_npcs()
    sell_and_upgrade()
    company_copies()
    maps()
    beginning()
    blacklight()
    epics()
    world_part()
    print('OK: QUEST1 (%d quests, %d extra quests)' % (len(G.QUESTS), len(SUFFIXES['quests'])))


main()
