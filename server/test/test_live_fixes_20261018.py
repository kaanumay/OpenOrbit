"""Live test fixes (2026-10-18; no client):
- error text: keys in a resource the client does not load (drone_have_max: resource_item_old) and ones that do not exist at all
  (clan_errmsg_desc_to_long) are resolved with the equivalents that do load; it imitates the client's ShowCallBackText.ReturnTipString;
- gate tooltip: %MAP% is never empty for gates whose target is 0 (the ones that open a window); the modes' own sentences, Astral rifts,
  labyrinth, exit gates, galaxy maps; the message is encoded;
- purchase: the "equip it?" question after the shop list (also in test_shop.py);
- advanced jump list: the format the client parses (key | map;...;);
- auto-refining: also when the cargo fills by another route (the world loop's auto_tick), not when the setting is off; after every pickup
  (ore, cargo box; also when the cargo is empty) everything as far as the recipes allow: Prometid, Duranium and from them Promerium with
  Xenomit (including the newly produced); raw material that is not enough stays.

Usage: python -I test_live_fixes_20261018.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
import protocol as P          # noqa: E402
import shop as SHP           # noqa: E402
import map_links as H            # noqa: E402
import combat_items as CIT       # noqa: E402
import world                  # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
from player_profile import Profile     # noqa: E402
CAL.configure(['x', '--event=none'])
TMP = tempfile.mkdtemp(prefix='oo_live_fixes_')
ARG_NAMES = {v: k for k, v in SHP.ARG_KEYS.items()}
BASE_NAMES = {v: k for k, v in SHP.BASEKEY.items()}


def seed():
    gp = (__import__('paths').template('login.json') or '')
    return json.load(open(gp, encoding='utf8')).get('seed') if os.path.exists(gp) else None


def client_text(res, loc):
    """The client's ShowCallBackText.ReturnTipString (Ghidra analysis): type 0 -> the text of the BaseKey name, otherwise stringBasekey;
    arguments from last to first: if the value is ':res:<key>' the key's text, otherwise the value itself replaces the placeholder."""
    if res['type'] == 0:
        text = loc.get(BASE_NAMES[res['enumBaseKey']], '')
    else:
        text = res['stringBasekey']
    for a in reversed(res['argsList']):
        name = ARG_NAMES[a['key']]
        ph = '%' + name[1:-1] + '%' if name.startswith('_') and name.endswith('_') else name
        val = a['value']
        if ':' in val:
            parts = val.split(':')
            if parts[1] != 'res':
                continue
            val = loc.get(parts[-1], '')
        text = text.replace(ph, val)
    return text


def error_messages():
    loc = {'items_drone_have_max': 'Daha fazla diroit alman mümkün değil.', 'clan_errmsg_to_long': '%NAME% çok uzun, lütfen kısalt.',
           'label_description': 'Açıklama', 'auction_bid_saved': 'Teklif kaydedildi.'}
    r = SHP.stack_msg('drone_have_max')
    assert r['type'] == 1 and r['stringBasekey'] == 'XXX' and client_text(r, loc) == loc['items_drone_have_max'], r
    r = SHP.stack_msg('clan_errmsg_desc_to_long')
    assert client_text(r, loc) == 'Açıklama çok uzun, lütfen kısalt.', client_text(r, loc)
    r = SHP.stack_msg('auction_bid_saved')
    assert r['type'] == 0 and client_text(r, loc) == 'Teklif kaydedildi.'
    msg = SHP.Shop.buy_cmd(type('M', (), {'p': type('P', (), {'d': {}})(), 'hangar_id': 0})(), 'drone_flax', 'drone', 'drone', 0,
                            error=SHP.stack_msg('drone_have_max'))
    raw = P.encode_message(*msg)
    assert P.decode_message(raw)[2]['errorMessage']['argsList'][-1]['value'] == ':res:items_drone_have_max'
    print('error texts: ok')


def gate_hints():
    cases = [
        (dict(gateId=1, target=0, gate='voyagers', designId=306, x=0, y=0), ('ttip_jumpgate_voyagersascentrial', [])),
        (dict(gateId=1, target=0, gate='trinity', designId=304, x=0, y=0), ('ttip_jumpgate_trinitytrials', [])),
        (dict(gateId=1, target=0, gate='astral', designId=86, x=0, y=0), ('ttip_jumpgate_astralascension', [])),
        (dict(gateId=1, target=0, gate='astral', designId=92, x=0, y=0), ('ttip_jumpgate_astralascension_ammo_2', [])),
        (dict(gateId=1, target=0, gate='astral', designId=100, x=0, y=0), ('ttip_jumpgate_astralascension_finalboss', [])),
        (dict(gateId=1, target=461, gate='ebl', designId=14, x=0, y=0), ('ttip_jumpgate_eternal_blacklight', [])),
        (dict(gateId=1, target=433, gate='labyrinth', designId=83, x=0, y=0), ('ttip_jumpgate_frozenLabyrinth', [])),
        (dict(gateId=1, target=1, gate='labyrinth', designId=1, x=0, y=0), ('ttip_jumpgate', [('1', 6)])),          # return home
        (dict(gateId=1, target=473, gate='echoes', designId=300, x=0, y=0), ('ttip_jumpgate', [('window_dse_title', 5)])),
        (dict(gateId=1, target=410, gate='plutus', designId=24, x=0, y=0), ('ttip_jumpgate', [('title_plutus', 5)])),
        (dict(gateId=1, target=51, gate='alpha', designId=2, x=0, y=0), ('ttip_jumpgate', [('51', 6)])),
        (dict(gateId=1, target=230, gate='vortex', designId=81, x=0, y=0), ('ttip_jumpgate', [('230', 6)])),
        (dict(gateId=1, target=8, gate='astral', designId=1, exit=True, x=0, y=0), ('ttip_jumpgate', [('8', 6)])),
        (dict(gateId=1, target=6, designId=1, x=0, y=0), ('ttip_jumpgate', [('6', 6)])),
        (dict(gateId=1, target=0, designId=1, x=0, y=0), ('faq_jumpgate', [])),
        (dict(gateId=1, target=0, designId=1, tooltip='ttip_jumpgate', hint_target=5, x=0, y=0), ('ttip_jumpgate', [('5', 6)])),
        (dict(gateId=1, target=94, designId=1, tooltip='ttip_jumpgate_hiddenPirateMap', x=0, y=0), ('ttip_jumpgate_hiddenPirateMap', [])),
    ]
    for g, want in cases:
        assert H.gate_tip(g) == want, (g, H.gate_tip(g), want)
        n, f = H.gate_available(g, True)
        P.decode_message(P.encode_message(n, f))
        reps = f['toolTip']['commandList'][0]['wildCardReplacements']
        assert all(r['replacement'] for r in reps)                   # %MAP% does not go with an empty value
    # all gate types: a gate whose target is 0 carries no tooltip with %MAP%
    import pve_modes as PVM, galaxy_gates as GALAXY, event_gate as EKP
    for key, g in EKP.GATES.items():
        tip = H.gate_tip(dict(target=g['waves'][0]['map'], gate=key, designId=g['portal']))
        assert tip[0] != 'ttip_jumpgate' or tip[1], (key, tip)
    print('gate tooltips: ok')


def jump_list():
    pr = Profile(seed(), os.path.join(TMP, 'jcpu.json'))
    pr.d['pilot'].update(level=15, factionId=2, uridium=5000)
    pr.d['position']['mapId'] = 5
    msg = CIT.jcpu_list(pr)[1]['message'].split('|')
    assert msg[:4] == ['0', 'A', 'JCPU', 'I']
    groups, rest = {}, msg[4:]
    for k, v in zip(rest[0::2], rest[1::2]):                      # client: a part without ';' is a key, the next is the map list
        assert ';' not in k and v.endswith(';'), (k, v)
        groups[k] = [int(x) for x in v.split(';') if x]
    assert 5 not in sum(groups.values(), []) and 6 in groups[str(CIT.ajp_price(pr, 6, 5))] and 1 in groups['-1']   # 1-1 level 16; cost table (forum)
    assert not any(H.name(m).startswith(('5-', 'BL-')) for m in sum(groups.values(), []))
    pr.d['pilot']['uridium'] = 0
    groups = dict(zip(CIT.jcpu_list(pr)[1]['message'].split('|')[4::2], CIT.jcpu_list(pr)[1]['message'].split('|')[5::2]))
    assert '-2' in groups and '1000' not in groups                 # not enough uridium
    print('jump list: ok')


def auto_refine():
    pr = Profile(seed(), os.path.join(TMP, 'refining.json'))
    pr.d['position'].update(mapId=5, x=10000, y=6000)
    sent = []
    w = world.World(pr, lambda m: sent.extend(m), lambda s: None, 5, None)
    pr.d['ores'] = []
    cap = pr.d['ship']['cargoSpaceMax']
    third = cap // 3
    pr.add_ores({0: third, 1: third, 2: cap - 2 * third})            # Prometium, Endurium, Terbium: the cargo is completely full
    assert pr.cargo_free() == 0
    pr.d['settings'].setdefault('gameplaySettingsModule', {})['autoRefinement'] = False
    w.next_auto = 0
    w.auto_tick(time.time())
    assert pr.cargo_free() == 0 and not sent                        # setting off: untouched
    pr.d['settings']['gameplaySettingsModule']['autoRefinement'] = True
    w.next_auto = 0
    w.auto_tick(time.time())
    assert pr.cargo_free() > 0 and pr.ore_count(4) > 0 and pr.ore_count(5) > 0, (pr.cargo_free(), pr.d['ores'])
    assert any(n == 'AttributeOreCountUpdateCommand' for n, f in sent)
    assert any(n == 'LegacyModule' and 'auto_ore_update' in f.get('message', '') for n, f in sent)

    # after every pickup, also when the cargo is empty (user report 2026-10-18: it refined only when the cargo was full and without Promerium)
    gs = pr.d['settings']['gameplaySettingsModule']
    PROMETIUM, ENDURIUM, TERBIUM, XENOMIT, PROMETID, DURANIUM, PROMERIUM = 0, 1, 2, 3, 4, 5, 6
    counts = lambda: {t: pr.ore_count(t) for t in range(7) if pr.ore_count(t)}

    def ore_at_hero(tip):
        hx, hy = w.hero_pos()
        h = 'test_%d_%d' % (tip, len(w.ores))
        w.ores[h] = dict(tip=tip, x=int(hx), y=int(hy), busy=True)
        return h

    pr.d['ores'] = []
    pr.add_ores({PROMETIUM: 39, ENDURIUM: 15, TERBIUM: 12, XENOMIT: 2, PROMETID: 9, DURANIUM: 9})
    assert pr.cargo_free() > 100
    gs['autoRefinement'] = False
    del sent[:]
    w.finish_harvest(ore_at_hero(PROMETIUM))
    assert counts() == {PROMETIUM: 40, ENDURIUM: 15, TERBIUM: 12, XENOMIT: 2, PROMETID: 9, DURANIUM: 9}   # setting off: not refined
    assert not any(n == 'LegacyModule' and 'auto_ore_update' in f.get('message', '') for n, f in sent)
    gs['autoRefinement'] = True
    del sent[:]
    w.finish_harvest(ore_at_hero(TERBIUM))                         # Terbium 13: not enough for Duranium; enough for Prometid
    # 40 Prometium + 15 Endurium -> 1 Prometid (Endurium uses 10, the remaining 5 is not enough for a second); with 9+1 Prometid 9 Duranium
    # not enough for Promerium
    assert counts() == {PROMETIUM: 20, ENDURIUM: 5, TERBIUM: 13, XENOMIT: 2, PROMETID: 10, DURANIUM: 9}, counts()
    assert any(n == 'LegacyModule' and 'auto_ore_update' in f.get('message', '') for n, f in sent)
    # cargo box: Endurium and Terbium come -> new Prometid and Duranium, and from them Promerium with Xenomit
    del sent[:]
    hx, hy = w.hero_pos()
    with w.lock:
        h = w.drop_box('FROM_SHIP', int(hx), int(hy), {str(ENDURIUM): 20, str(TERBIUM): 7}, None)
    assert w.take_box(h)
    # Endurium 25: 20 Prometium + 10 -> Prometid 11; 20 Terbium + 10 -> Duranium 10; 10 + 10 + 1 Xenomit -> 1 Promerium
    assert counts() == {ENDURIUM: 5, XENOMIT: 1, PROMETID: 1, PROMERIUM: 1}, counts()
    upd = [f for n, f in sent if n == 'AttributeOreCountUpdateCommand'][-1]['oreCountList']
    assert {m['oreType']['typeValue']: m['count'] for m in upd} == counts(), upd
    # chain in a single pickup: Prometid and Duranium from raw material, Promerium from them (as much as Xenomit allows)
    pr.d['ores'] = []
    pr.add_ores({PROMETIUM: 200, ENDURIUM: 200, TERBIUM: 199, XENOMIT: 3})
    del sent[:]
    w.finish_harvest(ore_at_hero(TERBIUM))
    # 10 Prometid (200 Prometium, 100 Endurium) + 10 Duranium (200 Terbium, 100 Endurium) -> 1 Promerium; 2 Xenomit left
    assert counts() == {XENOMIT: 2, PROMERIUM: 1}, counts()
    pr.d['ores'] = []
    pr.add_ores({PROMETIUM: 400, ENDURIUM: 400, TERBIUM: 400, XENOMIT: 1})
    w.finish_harvest(ore_at_hero(XENOMIT))
    assert counts() == {PROMERIUM: 2}, counts()                     # 20 Prometid + 20 Duranium + 2 Xenomit
    pr.d['ores'] = []
    pr.add_ores({PROMETIUM: 400, ENDURIUM: 400, TERBIUM: 400})
    w.finish_harvest(ore_at_hero(PROMETIUM))
    assert counts() == {PROMETIUM: 1, PROMETID: 20, DURANIUM: 20}, counts()      # no Xenomit: no Promerium
    # a box bigger than the cargo is taken proportionally (notice 2026-11-03: taking in order, 1,500 Prometium filled the cargo and the Endurium/Terbium that would refine it
    # were left on the ground): everything is taken, refining makes room in one go
    pr.d['ship']['cargoSpaceMax'] = 1500
    pr.d['ores'] = []
    with w.lock:
        h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'0': 1500, '1': 1500, '2': 1500}, None)
    assert w.take_box(h) and h not in w.boxes
    assert counts() == {PROMETID: 75, DURANIUM: 75}, counts()
    pr.d['ores'] = []
    pr.add_ores({PROMETIUM: 1500})                                  # the cargo is full of Prometium: Endurium and Terbium are still taken
    with w.lock:
        h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'1': 1500, '2': 1500}, None)
    assert w.take_box(h) and h not in w.boxes
    assert counts() == {PROMETID: 75, DURANIUM: 75}, counts()
    gs['autoRefinement'] = False                                    # setting off: no refining, an equal share of each ore
    pr.d['ores'] = []
    with w.lock:
        h = w.drop_box('FROM_SHIP', int(hx), int(hy), {'0': 1500, '1': 1500, '2': 1500}, None)
    w.take_box(h)
    assert counts() == {PROMETIUM: 500, ENDURIUM: 500, TERBIUM: 500} and w.boxes[h]['contents'] == {'0': 1000, '1': 1000, '2': 1000}, counts()
    gs['autoRefinement'] = True
    print('auto-refining: ok')


def dark():
    """Flashlight in the Trial of Terrors maps: when the world is built and on reload; none on another map and when the setting is off."""
    import event_gate as EKP
    import settings as SET
    assert EKP.DARK_MAPS == {227, 230, 231, 232, 233, 234, 235, 236}, EKP.DARK_MAPS
    pr = Profile(seed(), os.path.join(TMP, 'dark.json'))
    pr.d['position'].update(mapId=227, x=10000, y=6000)
    for dark, setting, want in ((True, True, True), (False, True, False), (True, False, False)):
        SET.configure(path=os.path.join(TMP, 'ay.json'))
        SET.write(os.path.join(TMP, 'ay.json'), {'dark': setting})
        SET._state['mtime'] = None
        sent = []
        w = world.World(pr, lambda m: sent.extend(m), lambda s: None, 227, None)
        w.dark = dark
        w.start()
        try:
            lit = [f for n, f in sent if n == 'VisualModifierCommand' and f['modifier'] == world.FLASHLIGHT]
            assert bool(lit) == want and all(f['activated'] and f['userId'] == w.hid for f in lit), (dark, setting, lit)
            P.decode_message(P.encode_message('VisualModifierCommand', lit[0])) if lit else None
            sent.clear()
            w.resend()
            assert bool([1 for n, f in sent if n == 'VisualModifierCommand' and f['modifier'] == world.FLASHLIGHT]) == want
        finally:
            w.stop()
    SET.configure(path=False)
    print('dark maps: ok')


def data_fixes():
    """Data fixes from the audit (2026-10-18): gate wave counts, reward errors, Compromising Invasion, the Quarantine box."""
    K = json.load(open(os.path.join(SERVER, 'data', 'gates.json'), encoding='utf8'))['gates']
    E = json.load(open(os.path.join(SERVER, 'data', 'event_gates.json'), encoding='utf8'))['gates']
    N = json.load(open(os.path.join(SERVER, 'data', 'npc.json'), encoding='utf8'))['types']
    want = [40, 40, 40, 80, 20, 80, 20, 80, 16, 30]
    for g in ('alpha', 'beta', 'gamma'):
        counts = [w['alien_spawns'][0]['count'] for w in K[g]['waves']]
        assert counts == want, (g, counts)
        assert all(sum(n for grp in w['groups'] for _, n in grp) == w['alien_spawns'][0]['count'] for w in K[g]['waves'])
    for w in K['hades']['waves']:
        assert [a['count'] for a in w['alien_spawns']] == [30, 10, 4, 1], [a['count'] for a in w['alien_spawns']]
    dem = next(a for w in K['kappa']['waves'] for a in w['alien_spawns'] if a['name'] == 'DemaNeR')
    assert dem['reward'] == {'ep': 51200, 'honor': 512, 'credits': 409600, 'uridium': 256}
    assert all(a['reward']['ep'] > 1000 for w in K['streuner']['waves'] for a in w['alien_spawns'] if a['name'] == 'Streuner Specialist')
    assert next(a for a in K['beta']['waves'][3]['alien_spawns'])['reward']['uridium'] == 8
    every = [a for src in (K, E) for g in src.values() for w in g['waves'] for a in w['alien_spawns'] if a['name'] == 'Boss Sibelon']
    assert every and not any(a['reward']['honor'] in (1256, 628) for a in every) and N['46']['reward']['honor'] == 256
    assert N['event_chaos_protegit_x7']['reward']['credits'] == 32000
    sp = next(a for a in E['invasion']['waves'][1]['alien_spawns'] if a['name'] == 'Saturn Spearhead')
    assert (sp['hp'], sp['shield'], sp['reward']['ep']) == (400000, 480000, 30000), sp
    tot = E['vortex']
    assert tot['name'] == 'Trial of Terrors' and tot['dark'] and tot['messages']['done']['caps'].startswith('key:')
    q = E['quarantine']['reward']
    assert sorted(l for l, n, p in q['one_of']) == ['ammunition_laser_mcb-50', 'ammunition_laser_rsb-75', 'ammunition_laser_ucb-100',
                                                   'ammunition_rocketlauncher_ubr-100'], q['one_of']
    assert q['rolls'][0] == 'resource_collectable_indoctrineoil'           # forum: Indoctrine Oil with the roulette table (ETKKAPI_I)
    print('data fixes: ok')


def kronos_iris():
    """Kronos's Evil Iris wave equals the player's Iris drone count (at most the data count)."""
    import galaxy_gates as GALAXY
    src = open(os.path.join(SERVER, 'galaxy_gates.py'), encoding='utf8').read()
    assert "a['name'] == 'Evil Iris'" in src and 'drone_iris' in src
    wave = next(w for w in GALAXY.GATES['kronos']['waves'] if any(a['name'] == 'Evil Iris' for a in w['alien_spawns']))
    assert sum(n for grp in wave['groups'] for i, n in grp if wave['alien_spawns'][i]['name'] == 'Evil Iris') == 8
    print('Kronos Evil Iris: ok')


if __name__ == '__main__':
    error_messages()
    gate_hints()
    jump_list()
    auto_refine()
    dark()
    data_fixes()
    kronos_iris()
    print('OK: error texts, gate tooltips, advanced jump list, auto-refining, dark maps, data fixes, '
          'Kronos Evil Iris')
