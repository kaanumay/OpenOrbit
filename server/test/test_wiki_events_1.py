"""Wiki audit EVT1 test (Battle Pass, key exchange, Season Pass, Mini Client; no client; no real profile is used):
- passes: the wiki goals of Galactic Strife, Gauntlet of Plutus, Hitac Assault, Immortal Union, Mimesis Mutiny, Protegit Pandemonium, Frozen
  Labyrinth, Treacherous Domain, Astral Ascension and Space Cup (mission and key counts, the reward and package rows of the XML written,
  the client's mission ids); Halloween's pass from the recording is unchanged;
- key exchange: each event's own table (wiki row counts, costs and limits, priority order), designs absent from the event's table
  at the end, Halloween's old combined list, purchase and limit;
- measurement: the "take damage" goal counts damage taken, the ammunition spending goal counts the ammunition event, Cloak CPU variants are one id;
- pass flow: each event's own goals advance with events (map limit, Escort/Labyrinth Key, Infiltrator Fragment,
  Astralite, Chaos Alien CPU, Astral CPU, EMP-01, Cloak CPU, time);
- game hooks: Cloak CPU, Escort Key, Labyrinth Key (spending and drop), Infiltrator Fragment, Astralite events;
- Season Pass: season calendar (XIV ends on 25.10.2026, XV starts on 26.10.2026), tiered renewal cost, max-level
  overflow to Honor, mission ids removed from the pool, the wiki pool (48 daily, 51 weekly; a multi-condition choose-one mission);
- Mini Client: the 8-day list of Thanksgiving and Prosperous, 15 days for Halloween.
The messages sent are encoded and decoded with protocol.py.

Usage: python -I test_wiki_events_1.py
"""
import datetime, json, os, random, re, sys, tempfile, time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_wiki_events_1_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world                  # noqa: E402
import settings as SET             # noqa: E402
import astral as ASTEROIDS          # noqa: E402
import world_boss as WB    # noqa: E402
import event_appearances as EG  # noqa: E402
import event_gate as EKP   # noqa: E402
import quest as GR            # noqa: E402
import quest_tracker as GT      # noqa: E402
import daily_rewards as DRW     # noqa: E402
import galaxy_gates as KG             # noqa: E402
import labyrinth as LB         # noqa: E402
import shop as SHP           # noqa: E402
import mimesis as MM          # noqa: E402
import battle_pass as BPS    # noqa: E402
import season as SZN           # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
XML_DIR = os.path.join(SERVER, 'cdn', 'xml', 'events', 'battlepass')
REAL_EVENT_KEY = BPS.event_key


def ts(*a):
    return datetime.datetime(*a).timestamp()


def rts(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
    return msgs


def first(msgs, name):
    return next((f for n, f in msgs if n == name), None)


def events(*keys):
    CAL.configure(['x', '--event=none,' + ','.join(keys)])


def new_profile(name, faction=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, factionId=faction)
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = KG.Gates(pr, lambda s: None)
    return m


def recorder(pr):
    """Records the profile's achievement events (p.ach)."""
    rec = []
    pr.ach = lambda kind, **kw: rec.append((kind, kw)) or []
    return rec


def ticket(key, name=None):
    """Binds the Battle Pass to the given event key's pass (including Astral and Space Cup, which are not in the calendar)."""
    pr = new_profile(name or 'b_' + key)
    m = shop(pr)
    b = BPS.BattlePass(pr, lambda x: None)
    b.m = m
    m.tickets = (None, b, None)
    BPS.event_key = lambda now=None: '%s-2026' % key
    b.kept = lambda ev, now: True                 # the event is neither in its calendar nor opened by hand: the pass stays as if it were
    b.ensure()
    return pr, b


def conds(bp, q):
    return list(GR.conditions(bp['quests'][q]['rootCase']))


# ------------------------------------------------------------------ passes: wiki targets
PASS = {'galactic_strife': (26, 176), 'plutus': (27, 167), 'hitac': (26, 171), 'immortal_union': (26, 176), 'mimesis_mutiny': (27, 159),
        'protegit': (25, 157), 'labyrinth': (33, 184), 'world_boss': (22, 147), 'astral_ascension': (26, 170), 'spacecup': (26, 176)}


def passes():
    for k, (n, keys) in PASS.items():
        bp = BPS.PASSES[k]
        assert len(bp['quests']) == n and sum(r.get('key', 0) for r in bp['rewards'].values()) == keys, k
        assert 'wiki' in bp['source'] and bp['adaptation'], k                  # source page and adaptation note
        xml = os.path.join(XML_DIR, bp['file'])
        assert os.path.exists(xml), bp['file']
        assert bp['file'] == ('pass_valentine2026.xml' if k == 'immortal_union' else 'pass_offline_%s.xml' % k), k
        root = ET.parse(xml).getroot()
        objs = {int(o.get('questId')): o for o in root.iter('objective')}
        assert sorted(objs) == sorted(bp['quests']) == sorted(bp['rewards']), k
        for q, o in objs.items():                                                     # the XML and the mission reward and key are the same
            qr, bot_clan = o.find('questReward'), o.find('bpReward')
            rew = bp['rewards'][q]
            assert int(bot_clan.get('amount')) == rew['key'] and bot_clan.get('lootid') == BPS.KEY, (k, q)
            if qr.get('packageid'):
                assert qr.get('packageItemIds').split(',') == [l for l, a in rew['reward']] and qr.get('itemShowTimeInSec') == '3', (k, q)
                assert qr.get('tooltipkey') == 'window_objectives_bp_ttip_questReward-%d' % q, (k, q)
            else:
                assert [[qr.get('lootid'), int(qr.get('amount'))]] == [list(x) for x in rew['reward']], (k, q)
        for q in bp['quests']:                                                      # each mission's conditions are of a type the client knows
            for c in conds(bp, q):
                assert c['type'] in (1, 6, 7, 12, 29, 30, 55, 67, 77, 85, 87, 89) and c['targetValue'] > 0, (k, q, c['type'])
    # the client's mission ids (quest_title): repeated titles and spelling changes
    assert {500337, 500340, 500341} <= set(BPS.PASSES['galactic_strife']['quests'])              # Rampage (two goals), Perserverance
    assert 500541 in BPS.PASSES['plutus']['quests'] and 500362 in BPS.PASSES['hitac']['quests']
    assert 500382 in BPS.PASSES['mimesis_mutiny']['quests']
    assert {500409, 500410} <= set(BPS.PASSES['labyrinth']['quests'])                           # Complete 20 / 25 Objectives
    assert 500716 in BPS.PASSES['world_boss']['quests']                                        # Sticks and Stones
    assert {500665, 500671, 500675, 500678} <= set(BPS.PASSES['astral_ascension']['quests'])
    # Galactic Strife (ETKINLIKLER-18): wiki goals and the 4-1..4-4 map limit
    gs = BPS.PASSES['galactic_strife']
    c = conds(gs, 500316)[0]
    assert (c['type'], c['matches'], c['targetValue']) == (6, ['121'], 3) and c['subConditions'][0]['matches'] == ['13', '14', '15', '16']
    assert [conds(gs, q)[0]['targetValue'] for q in (500324, 500325, 500326)] == [15, 20, 35]    # EMP-01
    assert [conds(gs, q)[0]['targetValue'] for q in (500327, 500328, 500329)] == [10, 20, 40]    # Cloak CPU
    assert [conds(gs, q)[0]['targetValue'] for q in (500330, 500331, 500332)] == [2500000, 5000000, 10000000]
    assert [(conds(gs, q)[0]['type'], conds(gs, q)[0]['displayType']) for q in (500330, 500340)] == [(7, 9), (7, 9)]   # take damage
    assert conds(gs, 500341)[0]['targetValue'] == 2000000 and conds(gs, 500337)[0]['targetValue'] == 90000000
    # Plutus: NPC damage on the Easy 450-455 and Normal 410-415 maps, use RCB-140
    pl = BPS.PASSES['plutus']
    maps = {m for q in pl['quests'] for c in conds(pl, q) for s in c['subConditions'] for m in s['matches']}
    assert maps == {str(m) for m in list(range(410, 416)) + list(range(450, 456))}, maps
    assert any(c['type'] == 89 and c['matches'] == ['ammunition_laser_rcb-140'] for q in pl['quests'] for c in conds(pl, q))
    # Hitac: use JOB-100, take damage; Chaos Fragment/Alien CPU in Immortal Union and Protegit
    assert any(c['type'] == 89 and c['matches'] == ['ammunition_laser_job-100'] for q in BPS.PASSES['hitac']['quests'] for c in conds(BPS.PASSES['hitac'], q))
    pp = BPS.PASSES['protegit']
    assert {tuple(c['matches']) for q in pp['quests'] for c in conds(pp, q) if c['type'] == 89} == {
        ('ammunition_specialammo_alien-cpu-%s' % x,) for x in ('common', 'rare', 'legend', 'cubikon')}
    # Mimesis: Escort Key, EMAA-20, Byte Remnant and staying on the map (433, 436, 430)
    mm = BPS.PASSES['mimesis_mutiny']
    assert [conds(mm, q)[0]['targetValue'] for q in (500467, 500468, 500469)] == [5, 15, 30]
    assert [conds(mm, q)[0]['targetValue'] for q in (500470, 500471, 500472)] == [1250000, 8000000, 18000000]      # 00:20:50, 2:13:20, 5:00:00
    # Frozen Labyrinth: collect/use Labyrinth Key; Infiltrator Fragment in Treacherous Domain
    fl, base_values = BPS.PASSES['labyrinth'], BPS.PASSES['world_boss']
    assert conds(fl, 500583)[0]['matches'] == ['resource_key_access-flb'] and conds(base_values, 500728)[0]['targetValue'] == 24000
    # package rewards (packageid in the XML): Frozen Labyrinth and Astral Ascension
    for k, qs in (('labyrinth', (500394, 500400, 500403)), ('astral_ascension', (500659, 500672))):
        root = ET.parse(os.path.join(XML_DIR, BPS.PASSES[k]['file'])).getroot()
        pk = {int(o.get('questId')) for o in root.iter('objective') if o.find('questReward').get('packageid')}
        assert pk == set(qs), (k, pk)
    assert [l for l, a in BPS.PASSES['astral_ascension']['rewards'][500659]['reward']] == ['resource_extra-energy', 'resource_collectable_polychromium']
    # goal rewards: module and key (MODULLER-9..17, EKIPMAN-9): mission -> (module, key)
    modules = {'hitac': {500586: ('hp-xof01', 15), 500349: ('shd-xof01', 10), 500687: ('dmg-xof01', 15), 500362: ('spc-xof01', 15)},
             'protegit': {500604: ('hp-zpve', 15), 500426: ('shd-zpve', 7), 500605: ('dmg-zpve', 15), 500430: ('spc-zpve', 15)},
             'mimesis_mutiny': {500469: ('hp-zpve', 7), 500703: ('shd-zpve', 7), 500460: ('spc-zpve', 12), 500704: ('dmg-zpve', 15)},
             'plutus': {500640: ('hp-xu01', 7), 500631: ('dmg-xt10', 15), 500574: ('dmg-xhd01', 15), 500547: ('spc-xhd01', 15)},
             'world_boss': {500709: ('shd-zpve', 10), 500727: ('dmg-zpve', 15), 500728: ('hp-zpve', 15)},
             'labyrinth': {500565: ('spc-xt10', 10), 500581: ('dmg-xu02', 7), 500396: ('shd-xt10', 7), 500409: ('spc-xu02', 15), 500410: ('dmg-xu03', 15)},
             'galactic_strife': {500319: ('hp-zpvp', 10), 500339: ('shd-zpvp02', 15), 500323: ('dmg-zpvp', 10), 500338: ('hp-zpvp02', 15),
                                 500336: ('spc-zpvp', 15)},
             'astral_ascension': {500661: ('hp-xa01', 10), 500671: ('spc-xa01', 7), 500674: ('shd-xa01', 7), 500675: ('dmg-xa01', 1)}}
    for k, rows in modules.items():
        for q, (mod_, keys) in rows.items():
            r = BPS.PASSES[k]['rewards'][q]
            assert r['key'] == keys and r['reward'][0][0] == 'equipment_shipupgrade_' + mod_ and r['reward'][0][1] == 1, (k, q, r)
    # Halloween's pass from the recording is unchanged
    ha = BPS.PASSES['halloween']
    assert ha['file'] == 'pass_halloween2026.xml' and len(ha['quests']) == 28 and 500373 in ha['quests']
    # Immortal Union: rewards and keys from the official XML
    iu = ET.parse(os.path.join(XML_DIR, 'pass_valentine2026.xml')).getroot()
    assert len(list(iu.iter('objective'))) == 26
    print('passes: ok (10 events, %d goals, XML and package rewards)' % sum(n for n, k in PASS.values()))


# ------------------------------------------------------------------ key exchange
# official Turkish forum: Plutus has no CC-C row (51), Winter/Labyrinth have N.O.V.A. 8 keys x3 (43)
WIKI_ROWS = {'galactic_strife': 57, 'plutus': 51, 'hitac': 46, 'immortal_union': 45, 'mimesis_mutiny': 48, 'protegit': 45, 'labyrinth': 43,
             'world_boss': 45, 'astral_ascension': 34, 'spacecup': 39}


def row(k, stem):
    return BPS.PASS_EXCHANGE[k][stem]


def exchange():
    assert set(BPS.PASS_EXCHANGE) == set(WIKI_ROWS)
    for k, n in WIKI_ROWS.items():
        rows = BPS.PASSES[k]['key_exchange']
        assert len(rows) == n, (k, len(rows))                                          # the row count in the wiki
        for special in (True, False):                                                  # priority: 1..n within the class
            pr = sorted(r['priority'] for r in rows if r['isSpecial'] == special)
            assert pr == list(range(1, len(pr) + 1)), (k, special)
        assert all(r['claimCount'] == 0 and r['limit'] > 0 and r['cost'] > 0 for r in rows)
        assert len({r['exchangeReward'] for r in rows}) == n
        # designs absent from the event's table (event_appearances) are last and their priorities are in order
        extra = list(BPS.PASS_EXCHANGE[k].values())[n:]
        have = {x['lootId'] for r in rows for x in r['listOfloot']}
        assert all(r['isSpecial'] and r['listOfloot'][0]['lootId'] not in have for r in extra)
        assert [r['priority'] for r in extra] == list(range(max(r['priority'] for r in rows if r['isSpecial']) + 1,
                                                            max(r['priority'] for r in rows if r['isSpecial']) + 1 + len(extra)))
        assert {r['exchangeReward'] for r in extra} == {r['exchangeReward'] for r in EG.exchange_rows(k)
                                                        if r['listOfloot'][0]['lootId'] not in have}
    cs = lambda k, stem: (row(k, stem)['cost'], row(k, stem)['limit'])
    # ETKINLIKLER-7 / EKIPMAN-8: event-specific rows (wiki)
    assert cs('galactic_strife', 'prometheus-laser') == (28, 1) and cs('galactic_strife', 'ouroboros-alloy') == (10, 10)
    assert cs('galactic_strife', 'burning-trail') == (3, 8) and cs('galactic_strife', 'hecate') == (30, 1)      # GEMILER-8
    assert cs('galactic_strife', 'neikos-hecate-plus-ship-design') == cs('galactic_strife', 'arios-hecate-plus-ship-design') == (25, 1)
    assert cs('galactic_strife', 'nova') == (8, 5)                                      # the N.O.V.A. limit in Galactic Strife is 5
    assert cs('plutus', 'ignidrive-lite') == (35, 1) and cs('plutus', 'chronotic-gravitron-lens') == (40, 1) and cs('plutus', 'g-rt1') == (25, 1)
    assert all(cs('plutus', s) == (5, 5) for s in ('dmg-xhd01', 'spc-xhd01', 'hp-xhd01', 'shd-xhd01', 'dmg-xu02', 'spc-xu02', 'hp-xu02', 'shd-xu02'))
    assert cs('hitac', 'hecate') == (30, 1) and all(cs('hitac', s) == (10, 5) for s in ('dmg-xof02', 'spc-xof02', 'hp-xof02', 'shd-xof02'))
    assert cs('immortal_union', 'retiarus') == (30, 1) and cs('immortal_union', 'amor-orcus-ship-design') == (25, 1)
    assert cs('immortal_union', 'psyche-orcus-ship-design') == (25, 1) and cs('immortal_union', 'burning-trail') == (3, 7)
    assert cs('immortal_union', 'npc-nuke') == (3, 7) and all(cs('immortal_union', s) == (10, 5) for s in ('dmg-xv02', 'spc-xv02', 'hp-xv02', 'shd-xv02'))
    assert cs('mimesis_mutiny', 'aa-1') == cs('mimesis_mutiny', 'aap-1') == (2, 5) and cs('mimesis_mutiny', 'burning-trail') == (1, 8)
    assert all(cs('mimesis_mutiny', s) == (20, 5) for s in ('dmg-x3', 'spc-x3', 'hp-x3', 'shd-x3'))
    assert all(cs('mimesis_mutiny', s) == (7, 15) for s in ('dmg-zpve', 'spc-zpve', 'hp-zpve', 'shd-zpve'))
    assert cs('protegit', 'prometheus-laser') == (28, 1) and cs('protegit', 'inferno-solaris-plus-ship-design') == (25, 1)
    assert all(cs('protegit', s) == (10, 5) for s in ('dmg-xu03', 'spc-xu03', 'hp-xu03', 'shd-xu03')) and cs('protegit', 'burning-trail') == (3, 8)
    # ETKINLIKLER-19: Treacherous Domain, Frozen Labyrinth, Astral Ascension
    assert cs('world_boss', 'goliath') == (30, 1) and cs('world_boss', 'xanthos-drone-design') == cs('world_boss', 'erythros-drone-design') == (15, 1)
    assert cs('world_boss', 'lf-5-mortifer') == (225, 1) and all(cs('world_boss', s) == (10, 5) for s in ('dmg-zpve', 'spc-zpve', 'hp-zpve', 'shd-zpve'))
    assert cs('world_boss', 'nova') == (8, 3) and cs('world_boss', 'anti-ai-emergency-reserves') == (3, 8)       # EKIPMAN-8
    assert cs('world_boss', 'anti-mine-transmitter') == (4, 4) and cs('world_boss', 'burning-trail') == (3, 8) and cs('world_boss', 'npc-nuke') == (3, 8)
    assert cs('labyrinth', 'basilisk') == (30, 1) and cs('labyrinth', 'lf-5-mortifer') == (210, 1)
    assert all(cs('labyrinth', s) == (10, 5) for s in ('dmg-xu03', 'spc-xu03', 'hp-xu03', 'shd-xu03'))
    assert cs('astral_ascension', 'zephyr') == (30, 1) and cs('astral_ascension', 'astral-pusat-plus-ship-design') == (25, 1)    # MODULLER-17
    assert all(cs('astral_ascension', s) == (10, 5) for s in ('dmg-xa01', 'spc-xa01', 'hp-xa01', 'shd-xa01'))
    assert all(cs('astral_ascension', s) == (20, 2) for s in ('dmg-xt10', 'spc-xt10', 'hp-xt10', 'shd-xt10'))
    # ETKINLIKLER-32 / ILERLEME-11 / EKIPMAN-23: Space Cup (Tempest 30, siborg designs 5, XOF02 8 x6, XT10 20 x2, RC-100 2 x15)
    assert cs('spacecup', 'tempest') == (30, 1) and cs('spacecup', 'rc-100') == (2, 15)
    assert all(cs('spacecup', s) == (5, 1) for s in ('firestar-cyborg', 'starscream-cyborg', 'celestial-cyborg', 'maelstrom-cyborg', 'sunstorm-cyborg'))
    assert all(cs('spacecup', s) == (8, 6) for s in ('dmg-xof02', 'spc-xof02', 'hp-xof02', 'shd-xof02'))
    assert all(cs('spacecup', s) == (20, 2) for s in ('dmg-xt10', 'spc-xt10', 'hp-xt10', 'shd-xt10'))
    # the recording wins: the real record of Halloween 2026 has FS-04 25/5 (wiki 25/1) and it stays so in Plutus/Hitac too
    assert BPS.EXCHANGE['fs-04']['limit'] == 5 and cs('plutus', 'fs-04') == (25, 5) and cs('hitac', 'fs-04') == (25, 5)
    # Halloween: the combined old list (event designs + the list in the recording)
    pr, b = ticket('halloween')
    assert list(b.exchanges()) == list(BPS.EVENT_EXCHANGE['halloween']) + [x for x in BPS.EXCHANGE if x not in BPS.EVENT_EXCHANGE['halloween']]
    assert 'prometheus-laser' not in b.exchanges() and len(BPS.EXCHANGE) == 51
    # purchase: Tempest once in Space Cup; Prometheus Laser in Galactic Strife (only in its table)
    pr, b = ticket('spacecup')
    pr.add_resource(BPS.KEY, 100)
    msgs = rts(b.exchange({'exchangeReward': 'tempest'}))
    assert pr.resource(BPS.KEY) == 70 and first(msgs, 'BattlePassKeyExchangeUpdateCommand')['claimCount'] == 1
    assert b.st['exchange']['tempest'] == 1
    rts(b.exchange({'exchangeReward': 'tempest'}))                                      # limit 1
    assert pr.resource(BPS.KEY) == 70
    assert b.exchange({'exchangeReward': 'prometheus-laser'}) == [] and pr.resource(BPS.KEY) == 70      # not in this event
    cmd = rts([b.exchange_cmd()])[0][1]
    assert [r['exchangeReward'] for r in cmd['rewardList']] == list(BPS.PASS_EXCHANGE['spacecup']) and cmd['numOfKeys'] == 70
    pr, b = ticket('galactic_strife')
    pr.add_resource(BPS.KEY, 60)
    rts(b.exchange({'exchangeReward': 'prometheus-laser'}))
    assert pr.resource(BPS.KEY) == 32 and b.st['exchange']['prometheus-laser'] == 1
    print('key exchange: ok (tables of 10 events, wiki costs and limits, Halloween old list)')


# ------------------------------------------------------------------ measurement
def measure():
    gs = BPS.PASSES['galactic_strife']
    taken, emp, cloak = conds(gs, 500330)[0], conds(gs, 500324)[0], conds(gs, 500327)[0]
    m = BPS.measure
    assert m(taken, 'damage_taken', dict(count=7), 13) == 7 and m(taken, 'damage', dict(count=7), 13) == 0       # "take damage" counts damage taken
    assert m(taken, 'damage_taken', dict(count=7), 5) == 0                                                      # map limit (4-1..4-4)
    assert m(emp, 'ammo', dict(loot='ammunition_specialammo_emp-01', count=3), 14) == 3                         # ammunition spending by the ammunition event
    assert m(emp, 'spend', dict(loot='ammunition_specialammo_emp-01', count=2), 14) == 2
    assert m(emp, 'ammo', dict(loot='ammunition_specialammo_emp-02', count=3), 14) == 0
    for variant in ('equipment_extra_cpu_cl04k', 'equipment_extra_cpu_cl04k-m', 'equipment_extra_cpu_cl04k-xl', 'equipment_extra_cpu_cl04k-xs'):
        assert m(cloak, 'spend', dict(loot=variant, count=1), 15) == 1, variant                                 # Cloak CPU variants are one id
    assert m(cloak, 'spend', dict(loot='equipment_extra_cpu_jp-01', count=1), 15) == 0
    # the main measurement is unchanged: type 9 counts damage_taken; type 7 counts dealing damage
    dealt = dict(taken, displayType=7)
    assert m(dealt, 'damage', dict(count=4), 13) == 4 and m(dealt, 'damage_taken', dict(count=4), 13) == 0
    print('measurement: ok (take damage, ammunition spending, Cloak CPU variants)')


# ------------------------------------------------------------------ pass flow
def done(b, q):
    return q in b.st['done']


def stream():
    # Galactic Strife: 4-1..4-4 limit, take damage, EMP-01, Cloak CPU, distance
    pr, b = ticket('galactic_strife')
    b.map_id = 5
    for _ in range(3):
        b.event('kill', npc=121)
    assert not done(b, 500316)                                                        # does not count outside the map
    b.map_id = 13
    for _ in range(3):
        b.event('kill', npc=121)
    assert done(b, 500316) and not done(b, 500317)
    b.event('damage', count=10 ** 7, npc=121)                                          # dealt damage does not advance "take damage"
    assert not done(b, 500330) and done(b, 500320) and not done(b, 500322)         # 2.5M NPC damage finishes it, 15M does not
    msgs = b.event('damage_taken', count=2500000)
    assert done(b, 500330) and first(msgs, 'QuestCompletedCommand') == {'id': 500330, 'rating': 0}
    b.event('ammo', loot='ammunition_specialammo_emp-01', count=15)
    assert done(b, 500324)
    for _ in range(10):
        b.event('spend', loot='equipment_extra_cpu_cl04k-m', count=1)
    assert done(b, 500327) and not done(b, 500328)
    b.map_id = 16
    b.event('distance', count=100000)
    assert done(b, 500333)
    b.event('damage', count=90000000, npc=121)
    assert done(b, 500337) and not done(b, 500338)                                    # Rampage (90M); the second Rampage is taking damage
    rts(b.collect())
    assert b.st['collected'] and pr.resource(BPS.KEY) == 0                             # no key unless the Battle Pass is collected
    # Plutus: Normal 410-415, Easy 450-455; RCB-140
    pr, b = ticket('plutus')
    b.map_id = 5
    rcb = sorted((conds(b.bp, q)[0]['targetValue'], q) for q in b.bp['quests'] if conds(b.bp, q)[0]['matches'] == ['ammunition_laser_rcb-140'])
    assert [t for t, q in rcb] == [6000, 15000, 20000]
    b.event('ammo', loot='ammunition_laser_rcb-140', count=6000)
    assert done(b, rcb[0][1]) and not done(b, rcb[1][1])
    # Mimesis Mutiny: Escort Key, Byte Remnant, staying on the map
    pr, b = ticket('mimesis_mutiny')
    b.event('spend', loot='resource_key_access-escort', count=5)
    assert done(b, 500467) and not done(b, 500468)
    b.event('loot', loot='resource_collectable_byte-remnant', amount=15000)
    assert done(b, 500461)
    b.map_id = 5
    for _ in range(21):
        b.event('minute')
    assert not done(b, 500470)
    b.map_id = 436
    for _ in range(21):
        b.event('minute')
    assert done(b, 500470)                                                            # 00:20:50 on the escort map
    # Protegit: Chaos Alien CPU (ammunition event), Chaos Fragment
    pr, b = ticket('protegit')
    b.event('ammo', loot='ammunition_specialammo_alien-cpu-common', count=10)
    b.event('loot', loot='resource_collectable_chaos-fragment', amount=120)
    assert done(b, 500416) and done(b, 500421) and not done(b, 500417)
    # Frozen Labyrinth: collect and use the key; distance on 430-435
    pr, b = ticket('labyrinth')
    b.event('loot', loot='resource_key_access-flb', amount=10)
    b.event('spend', loot='resource_key_access-flb', count=150)
    assert done(b, 500394) and done(b, 500583)
    b.map_id = 431
    b.event('distance', count=100000)
    assert done(b, 500400)
    # Treacherous Domain: Infiltrator Fragment
    pr, b = ticket('world_boss')
    b.event('loot', loot='resource_collectable_infiltrator-fragment', amount=800)
    assert done(b, 500713) and not done(b, 500714)
    # Astral Ascension (not in the calendar): Astral CPU, Astralite, Assembly, bonus box, NPC damage on 466-468
    pr, b = ticket('astral_ascension')
    b.event('ammo', loot='ammunition_ggportal_astral-cpu', count=1)
    assert done(b, 500655) and not done(b, 500656)
    b.event('loot', loot='resource_collectable_astralite', amount=250)
    assert done(b, 500659)
    b.event('assembly_collect', recipe='recipe_blueprint-booty-key-astral', count=1)
    assert done(b, 500666)
    b.map_id = 5
    b.event('damage', count=60000000, npc=1)
    assert not done(b, 500663)
    b.map_id = 467
    b.event('damage', count=60000000, npc=1)
    assert done(b, 500663)
    for _ in range(5):
        b.event('bonus')
    assert done(b, 500669)
    # Space Cup (not in the calendar): EMP-01 on 4-4, time on 4-4
    pr, b = ticket('spacecup')
    b.map_id = 16
    b.event('ammo', loot='ammunition_specialammo_emp-01', count=10)
    for _ in range(30):
        b.event('minute')
    assert done(b, 500615) and done(b, 500621) and not done(b, 500622)
    b.map_id = 5
    b.event('ammo', loot='ammunition_specialammo_emp-01', count=30)
    assert not done(b, 500617)
    # the key of the missions collected when the Battle Pass is bought
    msgs = rts(b.m.reward('resource_battle-pass', 1))
    assert b.st['purchased']
    print('pass flow: ok (the own goals of 10 events advance with events)')


# ------------------------------------------------------------------ game hooks
def hooks():
    # Cloak CPU: activating emits a 'spend' event (with the id of the variant in the slot)
    pr = new_profile('hook_cloak')
    rec = recorder(pr)
    w = world.World(pr, lambda m: None, lambda s: None, 6, None)
    pr.d['equipment']['extra'].append('equipment_extra_cpu_cl04k-m')
    with w.lock:
        w.items.cloak(time.time())
    assert ('spend', dict(loot='equipment_extra_cpu_cl04k-m', count=1)) in rec and pr.d['cpu_hidden']
    w.stop()
    # Escort Key: the Mimesis escort gate
    events('mimesis_mutiny')
    SET._state['d'] = {'session_always_open': True}
    pr = new_profile('hook_mm', faction=2)
    rec = recorder(pr)
    mm = MM.Mimesis(pr, shop(pr), EKP.EventGates(pr, lambda s: None), lambda s: None)
    pr.add_resource(MM.KEY, 2)

    class World:
        def send(self, msgs):
            rts(msgs)
    real = MM.run_state
    MM.run_state = lambda now=None: ('2026-03-15-14', True, 200, 0, time.time() + 2700)
    try:
        mm.portal_window(None, World(), lambda dest, pos=None: None)
    finally:
        MM.run_state = real
    assert rec == [('spend', dict(loot=MM.KEY, count=1))] and mm.keys() == 1
    # Labyrinth Key: spending at the corner portal, gaining on a creature drop
    events('labyrinth')

    class DistCount:
        map_id = 430
        later = staticmethod(lambda *a: None)
        grant_loot = staticmethod(lambda *a: [])
    pr = new_profile('hook_lab')
    rec = recorder(pr)
    lab = LB.Labyrinth.__new__(LB.Labyrinth)
    lab.w, lab.p, lab.map, lab.log = DistCount(), pr, 430, lambda *a: None
    LB.state(pr)['key'] = 3
    ok, msgs = lab.pay(dict(paid=True, target=431))
    assert ok and LB.keys(pr) == 2 and rec == [('spend', dict(loot=LB.FLB_KEY, count=1))]
    del rec[:]
    npc = type('N', (), dict(tip='lab_frozen_icy', d={'key': [1.0, 2], 'drop': [], 'renew_sec': 1}))()
    lab.on_kill(npc, 2000, 2000)
    assert LB.keys(pr) == 4 and rec == [('loot', dict(loot=LB.FLB_KEY, amount=2))]
    # Infiltrator Fragment: World Boss tier reward
    events('world_boss')
    pr = new_profile('hook_wb')
    rec = recorder(pr)
    wb = WB.WorldBoss(pr, shop(pr), EKP.EventGates(pr, lambda s: None), lambda s: None)
    wb.add_damage(wb.tier_need(1))
    assert wb.st['tier'] == 1 and ('loot', dict(loot=WB.D['part'], amount=250)) in rec and pr.resource(WB.D['part']) == 250
    # Astralite: end of an Astral Ascension run
    pr = new_profile('hook_astral')
    rec = recorder(pr)
    a = ASTEROIDS.Astral(pr, shop(pr))
    a.st['run'] = dict(inside=False, sid='999999', items=[], inventory=[], points=100, atlas=0)
    a.end_run(3)
    row_ = next(x for x in ASTEROIDS.D['reward'] if x['min_value'] <= 3 <= x['max_count'])
    assert ('loot', dict(loot='resource_collectable_astralite', amount=row_['astralite'])) in rec
    # events reach the pass (with the battle_pass measurement wrapper)
    pr, b = ticket('astral_ascension')
    b.event('loot', loot='resource_collectable_astralite', amount=row_['astralite'])
    assert b.st['value']['500659']['50065901'] == min(250, row_['astralite']) > 0
    print('game hooks: ok (Cloak CPU, Escort Key, Labyrinth Key, Infiltrator Fragment, Astralite)')


# ------------------------------------------------------------------ Season Pass
def season_calendar():
    assert SZN.S['calendar'][0] == dict(id='2026-08', start='2026-08-01', end_time='2026-10-25')
    assert SZN.season_id(ts(2026, 8, 1, 0, 0, 1)) == '2026-08' and SZN.season_id(ts(2026, 7, 31, 23, 59)) == '2026-05'
    assert SZN.season_id(ts(2026, 10, 25, 23, 59)) == '2026-08' and SZN.season_end(ts(2026, 9, 1)) == ts(2026, 10, 26)     # 86 days
    # Season XV (board-en FAQ 130477): 01.11.2026 - 24.01.2027; the days between two seasons follow the month rule
    assert SZN.season_id(ts(2026, 11, 1, 0, 0, 1)) == '2026-11' and SZN.season_id(ts(2026, 12, 15)) == '2026-11'
    assert SZN.season_end(ts(2026, 11, 2)) == ts(2027, 1, 25) and SZN.season_id(ts(2027, 1, 24, 23)) == '2026-11'
    assert SZN.season_id(ts(2026, 10, 28)) == '2026-08' and SZN.season_end(ts(2026, 10, 28)) == ts(2026, 11, 1)
    assert SZN.season_id(ts(2027, 2, 1, 0, 0, 1)) == '2027-02' and SZN.season_end(ts(2027, 2, 2)) == ts(2027, 5, 1)       # not in the table: the month rule
    assert SZN.season_start(ts(2026, 11, 1, 12)) == (2026, 11)
    # record-specific season (developer note 2026-10-28): from day 1 at first login, the panel's duration (default 90 days); always the newest season
    pr = new_profile('season_calendar')
    s = SZN.Season(pr, lambda x: None)
    s.m = shop(pr)
    t0 = ts(2026, 10, 25, 13, 28)
    s.ensure(t0)
    assert pr.d['season']['period'] == SZN.seasons(t0)[-1] == '2026-08' and pr.d['season']['start'] == t0
    assert rts([s.status_cmd(t0)])[0][1]['timeToEventEnd'] == 90 * 86400
    assert SZN.achievement_group(t0) and SZN.current_end(t0) == t0 + 90 * 86400
    s.ensure(ts(2026, 10, 26, 8))                                       # the calendar's season change does not end the record's season
    assert pr.d['season']['period'] == '2026-08' and pr.d['season']['start'] == t0
    s.ensure(t0 + 90 * 86400 + 5)
    assert pr.d['season']['period'] == '2026-11' and pr.d['season']['start'] == t0 + 90 * 86400 + 5      # new run, the newest season
    # (XV Helios: started on 01.11.2026 in the calendar)
    # progressive record: in order from the first season up to the newest; then the newest
    pr2 = new_profile('season_progressive')
    pr2.d['progressive'] = True
    s2 = SZN.Season(pr2, lambda x: None)
    s2.m = shop(pr2)
    t, seen, stop = t0, [], SZN.duration
    ids = SZN.seasons(ts(2026, 11, 20))
    SZN.duration = lambda: 86400                                        # 1-day seasons: the calendar stays at XV
    try:
        for _ in range(len(ids) + 1):
            s2.ensure(t)
            seen.append(pr2.d['season']['period'])
            t = s2.end() + 1
        assert ids[-1] == '2026-11' and seen == ids + [ids[-1]], seen
        # when a new season is added it opens when its turn comes
        SZN.EG.SEASONS.append(dict(SZN.EG.SEASONS[-1], season='2027-02', name='New'))
        try:
            s2.ensure(t)
            assert pr2.d['season']['period'] != '2027-02'               # not before its real start day
            s2.ensure(max(s2.end() + 1, ts(2027, 2, 2)))
            assert pr2.d['season']['period'] == '2027-02'
        finally:
            SZN.EG.SEASONS.pop()
    finally:
        SZN.duration = stop
    print('Season Pass calendar: ok (calendar functions; record-specific season, duration, progressive order, new season)')


def season_choice():
    """Choosing the season in the panel (user request 2026-11-03): the running season is paused with its level and remaining time and
    continues later; a season whose time ran out is finished and cannot be picked; the panel's tool route changes the save file."""
    import subprocess
    pr = new_profile('season_choice')
    s = SZN.Season(pr, lambda x: None)
    s.m = shop(pr)
    t0 = ts(2026, 11, 3, 12)
    s.ensure(t0)
    st = pr.d['season']
    assert st['period'] == '2026-11'
    s.add_points(SZN.threshold(12))
    switch = lambda sid, t: (SZN.switch_state(pr.d['season'], sid, t), s.ensure(t))[0]     # the panel (game closed), then the login
    how = switch('2023-05', t0 + 3600)                                   # Mobius from day 1, Helios paused at level 12
    assert how == 'started' and st['period'] == '2023-05' and st['start'] == t0 + 3600 and s.level() == 0 and 'begin' not in st
    assert st['saved']['2026-11']['used'] == 3600
    assert rts([s.status_cmd(t0 + 3600)])[0][1]['timeToEventEnd'] == 90 * 86400 and SZN.ACTIVE['sid'] == '2023-05'
    rows = {x['id']: x for x in SZN.catalog(st, t0 + 3600, 90 * 86400)['seasons']}
    assert rows['2023-05']['state'] == 'running' and rows['2026-11']['state'] == 'paused' and rows['2026-11']['level'] == 12
    assert rows['2026-11']['left_sec'] == 90 * 86400 - 3600 and rows['2024-05']['state'] == 'new' and rows['2024-05']['left_sec'] == 90 * 86400
    how = switch('2026-11', t0 + 7200)                                  # back to Helios: level and remaining time as left
    assert how == 'resumed' and s.level() == 12 and s.end() == t0 + 7200 + 90 * 86400 - 3600
    for bad in ('2026-11', '1999-01'):
        try:
            switch(bad, t0 + 7300)
            raise AssertionError(bad)
        except ValueError:
            pass
    s.ensure(s.end() + 1)                                               # Helios runs out: finished, its last level kept; paused Mobius stays
    assert '2026-11' in SZN.finished(st) and st['results']['2026-11'] == {'level': 12, 'gold': False} and '2023-05' in st['saved']
    try:
        SZN.switch_state(st, '2026-11', s.end())
        raise AssertionError('a finished season was picked')
    except ValueError:
        pass
    # progressive save: when the running season ends, the oldest season not finished continues (a paused one with its progress)
    pr2 = new_profile('season_choice2')
    pr2.d['progressive'] = True
    s2 = SZN.Season(pr2, lambda x: None)
    s2.m = shop(pr2)
    s2.ensure(t0)
    s2.add_points(SZN.threshold(3))
    SZN.switch_state(pr2.d['season'], '2024-05', t0 + 10)               # Mobius paused at level 3
    s2.ensure(s2.end() + 1)
    assert pr2.d['season']['period'] == '2023-05' and s2.level() == 3 and '2024-05' in SZN.finished(pr2.d['season'])
    # the panel's tool route (game closed): the save file changes, the answer is the new list
    path = os.path.join(tempfile.mkdtemp(), 'profile.json')
    json.dump(pr.d, open(path, 'w', encoding='utf8'))
    tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'panel', 'profile_tool.py')
    run = lambda *a: json.loads(subprocess.run([sys.executable, '-I', tool] + list(a), capture_output=True, text=True,
                                               encoding='utf8').stdout.strip().splitlines()[-1])
    out = run('season', path, '2024-08', '90')
    assert out['ok'] and out['how'] == 'started', out
    d = json.load(open(path, encoding='utf8'))['season']
    assert d['period'] == '2024-08' and d['begin'] and set(d['saved']) == {'2023-05', '2027-02'}, d     # 2027-02 ran when Helios ended
    assert not run('season', path, '2026-11', '90')['ok']                # finished
    rows = {x['id']: x['state'] for x in run('seasons', path, '90')['seasons']}
    assert rows['2024-08'] == 'running' and rows['2023-05'] == 'paused' and rows['2026-11'] == 'finished'
    print('Season Pass season choice: ok (pause, resume, finished season, progressive order, profile tool)')


def season_refresh_overflow():
    CAL.configure(['x'])
    assert SZN.REFRESH_LADDER == [(4, 500), (7, 1000), (10, 2000), (None, 4000)]
    assert [SZN.refresh_price(i) for i in range(13)] == [500] * 4 + [1000] * 3 + [2000] * 3 + [4000] * 3
    pr = new_profile('season_refresh')
    s = SZN.Season(pr, lambda x: None)
    s.m = shop(pr)
    s.ensure()
    st = pr.d['season']
    pilot = pr.d['pilot']
    info = s.refresh_info()
    assert info['nextDailyUridium'] == -1 and info['dailyLeft'] == 1 and info['nextWeeklyUridium'] == 500
    spent = []
    for i in range(12):                                                               # daily: the first free, then 500x4, 1000x3, 2000x3, 4000
        q = next(x for x in st['daily'] if x not in st['done'] and not SZN.MISSIONS[x]['gold'])
        u0 = pilot['uridium']
        rts(s.refresh({'questId': q, 'costType': 0}))
        assert q not in st['daily']
        spent.append(u0 - pilot['uridium'])
    assert spent == [0] + [500] * 4 + [1000] * 3 + [2000] * 3 + [4000], spent
    assert s.refresh_info()['nextDailyUridium'] == 4000 and st['renewal']['day'] == 12
    spent = []
    for i in range(11):                                                               # weekly: 500 from the start
        q = next(x for x in st['weekly'] if x not in st['done'] and not SZN.MISSIONS[x]['gold'])
        u0 = pilot['uridium']
        rts(s.refresh({'questId': q}))
        spent.append(u0 - pilot['uridium'])
    assert spent == [500] * 4 + [1000] * 3 + [2000] * 3 + [4000], spent
    pilot['uridium'] = 1000                                                           # if not enough it is not renewed, no cost taken
    q = st['daily'][0]
    out = rts(s.refresh({'questId': q}))
    assert st['daily'][0] == q and pilot['uridium'] == 1000 and any('not_enough_uridium' in json.dumps(f) for n, f in out)
    s.ensure(time.time() + 86400 * 8)                                                 # the counter resets at the start of the day and week
    assert s.refresh_info()['nextDailyUridium'] == -1 and s.refresh_info()['nextWeeklyUridium'] == 500
    # overflow: points bought above the max level, 1 point = 10 Honor
    pr = new_profile('season_overflow')
    s = SZN.Season(pr, lambda x: None)
    s.m = shop(pr)
    s.ensure()
    st, top = pr.d['season'], SZN.threshold(SZN.MAX_LEVEL)
    assert SZN.MAX_LEVEL == len(SZN.COST) - 1 and top == sum(SZN.COST)
    st['points'] = top - 5
    h0 = pr.d['pilot'].get('honourPoints', 0)
    msgs = rts(s.grant(SZN.POINT_ITEM, 30))
    assert st['points'] == top and pr.d['pilot']['honourPoints'] - h0 == 250 and s.level() == SZN.MAX_LEVEL
    assert first(msgs, 'SeasonPointsInfoCommand') == {'points': top} and any('HON' in json.dumps(f) for n, f in msgs)
    msgs = rts(s.grant(SZN.POINT_ITEM, 4))                                           # all of it overflows
    assert st['points'] == top and pr.d['pilot']['honourPoints'] - h0 == 290
    rts(s.add_points(40))                                                             # mission points do not overflow, do not turn to Honor
    assert st['points'] == top + 40 and pr.d['pilot']['honourPoints'] - h0 == 290
    st['points'] = top - 5
    rts(s.add_points(30))
    assert st['points'] == top + 25 and pr.d['pilot']['honourPoints'] - h0 == 290
    print('Season Pass: ok (tiered renewal 500/1000/2000/4000, overflow 1 point = 10 Honor)')


def season_pool():
    CAL.configure(['x'])
    d = [q for q, m in SZN.MISSIONS.items() if m['type'] == SZN.DAILY]
    w = [q for q, m in SZN.MISSIONS.items() if m['type'] == SZN.WEEKLY]
    assert len(d) == 48 and len(w) == 51 and len(SZN.MISSIONS) == 119                 # wiki: 48 daily, 50 weekly (+ 700061 in the recording)
    assert len(SZN.pool(SZN.DAILY, True)) == 18 and len(SZN.pool(SZN.WEEKLY, True)) == 22
    pts = {}
    for q in d:
        pts[SZN.points_of(q)] = pts.get(SZN.points_of(q), 0) + 1
    assert pts == {15: 15, 20: 1, 25: 16, 30: 16}, pts                                # the points of the wiki table (pass_points)
    assert {q for q in SZN.MISSIONS if q in (701002, 701005, 701008, 701059, 700040, 701011, 701012, 701014, 701021, 701022, 701045, 702020)} \
        == {701002, 701005, 701008, 701059, 700040, 701011, 701012, 701014, 701021, 701022, 701045, 702020}      # the missions in the recording are kept
    assert not {701901, 701902, 701951, 702901, 702951} & set(SZN.MISSIONS)          # the old guess templates are gone
    # choose-one mission (wiki "Complete 1 of the following tasks"): one of three conditions is enough
    cs = list(GR.conditions(SZN.MISSIONS[703022]['definition']['rootCase']))
    assert [(c['type'], c['matches'], c['targetValue']) for c in cs] == [(6, ['15'], 15), (6, ['16'], 5), (6, ['10'], 3)]
    pr = new_profile('pool')
    vals = {}
    fin = False
    for _ in range(3):
        m, fin = GT.advance(pr, SZN.MISSIONS[703022]['definition']['rootCase'], vals, 'kill', dict(npc=10), None)
    assert fin
    vals = {}
    for _ in range(2):
        m, fin = GT.advance(pr, SZN.MISSIONS[703022]['definition']['rootCase'], vals, 'kill', dict(npc=10), None)
    assert not fin
    # ids removed from the pool (old profile): the list is drawn again, old progress is deleted
    pr = new_profile('pool_old')
    s = SZN.Season(pr, lambda x: None)
    s.m = shop(pr)
    s.ensure()
    st = pr.d['season']
    st['daily'] = [701901, 701902, 701951] + st['daily'][3:]
    st['weekly'] = [702901, 702902] + st['weekly'][2:]
    st['value'].update({'701901': {'70190101': 3}, '702901': {'1': 1}})
    st['done'] += [701901, 702901]
    assert any(q not in SZN.MISSIONS for q in s.missions())
    s.ensure()
    assert all(q in SZN.MISSIONS for q in s.missions()) and len(st['daily']) == 5 and len(st['weekly']) == 8
    assert '701901' not in st['value'] and '702901' not in st['value'] and 701901 not in st['done'] and 702901 not in st['done']
    rts(s.login_msgs())
    print('Season Pass pool: ok (48 daily, 51 weekly, choose-one mission, migration of old ids)')


# ------------------------------------------------------------------ Mini Client
def mini():
    pr = new_profile('mini')
    m = shop(pr)
    o = DRW.DailyReward(pr, lambda x: None)
    o.m = m
    m.tickets = (None, None, o)
    events('thanksgiving')
    info = rts([o.mini_info()])[0][1]
    assert len(info['rewardList']) == 8 and info['rewardList'][0]['lootId'] == 'ammunition_specialammo_emote_like-turkey'
    assert [r['lootId'] for r in info['rewardList']][-1] == 'resource_collectable_diametrion' and info['rewardList'][5]['special'] is True
    for day in range(8):
        pr.d['mini_client']['day'] = None
        out = rts(o.mini_claim())
        assert first(out, 'MiniClientRewardDayInfoCommand')['daysClaimed'] == day + 1
    assert pr.resource('resource_collectable_diametrion') == 20 and pr.resource('resource_collectable_indoctrine-accelerator') == 30
    assert pr.ammo('ammunition_laser_ucb-100') == 2000 and pr.ammo('ammunition_specialammo_emote_like-turkey') == 10
    pr.d['mini_client']['day'] = None
    assert first(rts(o.mini_claim()), 'MiniClientRewardDayInfoCommand') == {'isClaimable': False, 'daysClaimed': 8}      # no 9th day
    events('prosperous')
    pr = new_profile('mini2')
    o = DRW.DailyReward(pr, lambda x: None)
    o.m = shop(pr)
    info = rts([o.mini_info()])[0][1]
    assert [(r['lootId'], r['amount']) for r in info['rewardList']][:2] == [('ammunition_firework_fwx-l', 10), ('resource_collectable_indoctrineoil', 10)]
    assert len(info['rewardList']) == 8 and info['rewardList'][-1]['lootId'] == 'resource_collectable_indoctrine-accelerator'
    events('halloween')                                                              # the list in the recording: 15 days
    pr = new_profile('mini3')
    o = DRW.DailyReward(pr, lambda x: None)
    o.m = shop(pr)
    info = rts([o.mini_info()])[0][1]
    assert len(info['rewardList']) == 15 and info['rewardList'][0]['lootId'] == 'resource_collectable_golden-candy-corn'
    events('fiesta')                                                                 # its list is not in the source: default
    assert len(rts([o.mini_info()])[0][1]['rewardList']) == 15
    assert set(DRW.MINI_EVENT) == {'thanksgiving', 'prosperous'}
    print('Mini Client: ok (Thanksgiving and Prosperous 8 days, Halloween 15 days)')


def main():
    try:
        passes()
        exchange()
        measure()
        stream()
        hooks()
        season_calendar()
        season_choice()
        season_refresh_overflow()
        season_pool()
        mini()
    finally:
        BPS.event_key = REAL_EVENT_KEY
    print('ALL OK')


if __name__ == '__main__':
    main()
