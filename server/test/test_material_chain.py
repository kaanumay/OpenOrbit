"""Material and recipe chain test (E3, 2026-10-22 gap scan; no client): alien family materials (Mucosum, Scrap, Prismatium,
Plasmide, Aurus; Bifenon of Cubikon and Uber Kristallin/Kristallon, Tetrathrin of Uber pirates); recipes in Assembly that are not in the record
(with an event currency, with Champion Token, permanent) and a source for every material of every visible recipe; timed recipes
(time left, removal command when the event ends); the event period of "once per period" recipes; the monthly reward of Champion Token;
Ouroboros Alloy of the Retriever; converting the currencies left over at the end of an event into honor. The messages sent are encoded with protocol.py
and decoded. The real profile is not used.

Usage: python -I test_material_chain.py
"""
import glob, json, os, random, re, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_material_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import assembly as ASM        # noqa: E402
import dispatch as DSP        # noqa: E402
import world                  # noqa: E402
import event_end as ES    # noqa: E402
import shop as SHP           # noqa: E402
import ranks as RT            # noqa: E402
from player_profile import Profile     # noqa: E402

DATA = os.path.join(SERVER, 'data')
load = lambda n: json.load(open(os.path.join(DATA, n), encoding='utf8'))
CANDY = 'resource_collectable_candy-corn'
# not counted as sources: the client's lists, the records, and code that only mentions the recipes
NOT_SOURCES = {'recipes.json', 'client_items.json', 'protocol.json', 'protocol_read.json', 'login.json', 'responses.json',
               'maps.json', 'message_keys.json', 'flashres_keys.json', 'items_o6.json', 'ship_modules.json',
               'assembly.py', 'upgrades.py'}
KNOWN_MISSING = set()                         # the input of the Retiarus Plus recipe has been in the extra shop since E4


def roundtrip(msgs):
    """Can the messages go to the client: encode, decode."""
    for name, f in msgs:
        (pkt,) = P.Framer(client_side=False).feed(P.frame(P.encode_message(name, f)))
        mid, n, g, left, err = P.decode_message(pkt)
        assert not err and not left, (name, err)


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    return pr


def legs(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


# ------------------------------------------------------------------ family materials
def family():
    npc = load('npc.json')['types']
    want = {'71': ('mucosum', 2), '24': ('mucosum', 6), '41': ('mucosum', 10), '75': ('scrapium', 2), '31': ('scrapium', 6),
            '78': ('prismatium', 1), '45': ('prismatium', 5), '72': ('boltrum', 1), '47': ('boltrum', 5), '111': ('aurus', 1),
            '115': ('aurus', 3), '256': ('aurus', 15)}
    for k, (m, n) in want.items():
        assert npc[k]['extra_reward']['resource_collectable_' + m] == n, (k, npc[k].get('extra_reward'))
    assert npc['80']['extra_reward']['resource_collectable_bifenon'] == 2 and npc['42']['extra_reward']['resource_collectable_bifenon'] == 1
    assert all(npc[k]['extra_reward']['resource_collectable_tetrathrin'] == 1 for k in ('257', '255', '258'))
    assert 'extra_reward' not in npc['84'] and 'extra_reward' not in npc['36']            # the Streuner family has no material
    # the extra reward of aliens.md is kept; UZAYLILAR-26: the wiki's "CHANCE:" line is {count, probability 0.25} (the same rate as in the gates)
    assert npc['257']['extra_reward']['resource_collectable_bifenon'] == {'count': 1, 'probability': 0.25}
    # the dead alien's material goes to the storage, to the loot log
    pr = new_profile('family')
    w = world.World(pr, [].extend, lambda s: None, 1, None)
    msgs = w.extra_loot(types.SimpleNamespace(d=npc['72']))
    assert pr.resource('resource_collectable_boltrum') >= 1
    assert any(m.startswith('0|LM|ST|LOT|resource_collectable_boltrum|') for m in legs(msgs))
    print('family materials: Mucosum, Scrap, Prismatium, Plasmide, Aurus; Bifenon and Tetrathrin extras')


# ------------------------------------------------------------------ recipes
def sources(visible):
    """Items that have a source: as a value in the server's data (appearing as a key is a definition: items.json ships ...) or appearing in its code
    (outside the client lists), the extra rewards of aliens and the results of the visible recipes."""
    js = py = ''
    for p in glob.glob(os.path.join(DATA, '*.json')) + glob.glob(os.path.join(SERVER, '*.py')):
        if os.path.basename(p) not in NOT_SOURCES:
            text = open(p, encoding='utf8').read()
            js, py = (js + text, py) if p.endswith('.json') else (js, py + text)
    loots = {l for k in visible for l in ASM.T[k]['parts']}
    out = {l for l in loots if re.search(r'"%s"(?!\s*:)' % re.escape(l), js) or re.search(r'[\'"]%s[\'"]' % re.escape(l), py)}
    out |= {l for t in load('npc.json')['types'].values() for l in t.get('extra_reward', {})}
    return out | {l for k in visible for l in ASM.T[k]['result']}


def recipes():
    pr = new_profile('recipe')
    a = ASM.Assembly(pr, lambda s: None)
    vis = a.visible()
    rec = sorted((k for k, r in ASM.T.items() if 'recorded' in r and k not in ASM.BOT), key=lambda k: ASM.T[k]['recorded'])
    assert vis[:len(rec)] == rec and len(rec) == 186                  # the official server's 186 recipes (Saturn Transmitter is open: forum, Saturn aliens count as players)
    extra = vis[len(rec):]
    assert len(extra) > 100 and not any(k.startswith(ASM.TEST) or set(ASM.T[k]['parts']) & ASM.NO_SOURCE for k in vis)
    for k in ('recipe_blueprint-goliath-x-regular', 'recipe_blueprint-pusat-legend', 'recipe_blueprint-ancient',
              'recipe_blueprint-abr-atlas'):
        assert k in extra, k                                     # designs, ONLY_WHEN_OWNED blueprints, permanent mod currencies
    assert 'recipe_blueprint-spartan' not in vis                 # with a condition (Kronos)
    # event currency: while the event runs or when held
    wb, inf = 'recipe_blueprint-abr-worldboss', 'resource_collectable_infiltrator-fragment'
    assert wb not in vis
    CAL.configure(['x', '--event=none,world_boss'])
    assert wb in a.visible() and 'recipe_blueprint-indra-cyborg' not in a.visible()
    CAL.configure(['x', '--event=none,fiesta,mimesis_mutiny'])
    assert 'recipe_blueprint-indra-cyborg' in a.visible() and 'recipe_blueprint-aa-1' in a.visible()
    CAL.configure(['x', '--event=none'])
    pr.add_resource(inf, 1)
    assert wb in a.visible()
    pr.add_resource(inf, -1)
    # Champion Token: when a token is held
    ch = 'recipe_blueprint-champion-ship-cyborg-seraph'
    assert ch not in a.visible()
    pr.add_resource(ASM.CHAMPION, 1)
    assert ch in a.visible()
    # done criterion: with all events on, every material of every visible recipe has a source
    CAL.configure(['x', '--event=all'])
    vis = a.visible()
    loots = {l for k in vis for l in ASM.T[k]['parts']}
    missing = loots - sources(vis)
    assert missing == KNOWN_MISSING, sorted(missing)
    CAL.configure(['x', '--event=none'])
    print('recipes: %d not in the record; event currency, Champion Token, no material without a source (%d recipes, %d materials)' % (
        len(extra), len(vis), len(loots)))


def timed():
    CAL.configure(['x', '--event=none,halloween'])
    pr = new_profile('timed')
    sent = []
    a = ASM.Assembly(pr, lambda s: None)
    a.send = sent.extend
    c = a.content()
    roundtrip([c])
    temp = {r['recipeLootId']: r['type']['remainingTimeMillis'] for r in c[1]['recipes']
            if r['type']['_'] == 'AssemblyRecipeTemporaryTypeModule'}
    rec = {k for k in temp if not ASM.recipe_event(k)}              # timed on the official server (recipes.json temporary: season, the end in the record)
    assert rec and all(ASM.recorded_end(k) and abs(temp[k] - (ASM.recorded_end(k) - time.time()) * 1000) <= 2000 for k in rec)
    temp = {k: ms for k, ms in temp.items() if k not in rec}
    assert temp and all(set(ASM.T[k]['parts']) & {CANDY, 'resource_collectable_golden-candy-corn'} for k in temp)
    assert all(abs(ms - CAL.time_left('halloween') * 1000) <= 2000 for ms in temp.values())
    regular = [r for r in c[1]['recipes'] if r['type']['_'] == 'AssemblyRecipeRegularTypeModule' and r['recipeLootId'] in ASM.T]
    assert regular and not any(set(ASM.T[r['recipeLootId']]['parts']) & {CANDY} for r in regular)
    gone_keys = sorted(k for k in temp if 'recorded' not in ASM.T[k])
    busy = gone_keys.pop()                                  # a recipe in production stays in the list even when the event ends
    a.st['production'][busy] = dict(count=1, end_time=time.time() + 999, previous=0)
    CAL.configure(['x', '--event=none'])
    a.next_tick = a.next_list = 0
    a.tick(time.time())
    roundtrip(sent)
    rm = [f for n, f in sent if n == 'AssemblyRecipeRemoveCommand']
    assert len(rm) == 1 and sorted(r['lootId'] for r in rm[0]['recipes']) == gone_keys and busy in a.visible()
    assert not any(n == 'AssemblyRecipeContentModule' for n, f in sent)
    kept = [k for k in temp if 'recorded' in ASM.T[k]]
    assert kept and all(a.recipe(k)['type']['_'] == 'AssemblyRecipeRegularTypeModule' for k in kept)
    # when an event starts a new list
    sent.clear()
    CAL.configure(['x', '--event=none,agatus'])
    a.next_tick = a.next_list = 0
    a.tick(time.time())
    assert [n for n, f in sent] == ['AssemblyRecipeContentModule']
    CAL.configure(['x', '--event=none'])
    print('timed recipes: the event\'s time left; when it ends %d recipes were removed, the one in production stayed' % len(gone_keys))


def period():
    CAL.configure(['x'])                                          # by the calendar
    y = 2026                                                     # E8: Trial of Terrors 14 Oct - 1 Nov 2026
    t1, t3 = time.mktime((y, 10, 15, 12, 0, 0, 0, 0, -1)), time.mktime((y, 11, 5, 12, 0, 0, 0, 0, -1))
    key = next(k for k, r in sorted(ASM.T.items()) if r['usage'] == 'USABLE_ONCE_PER_SCHEDULE' and CANDY in r['parts'])
    per = ASM.period_of(key, t1)
    assert per == ASM.period_of(key, t1 + 86400) == 'halloween:%d-10-14' % y
    assert ASM.period_of(key, t3) == ASM.today(t3)               # outside the event the calendar day
    assert ASM.period_of('recipe_blueprint-tech-backupshield-uridium', t1) == ASM.today(t1)
    # the production counter with the period
    CAL.configure(['x', '--event=none,halloween'])
    pr = new_profile('period')
    pr.add_resource(CANDY, 10 ** 6)
    pr.add_resource('resource_collectable_golden-candy-corn', 10 ** 4)
    a = ASM.Assembly(pr, lambda s: None)
    a.m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    assert a.limit_left(key) == 1
    a.build({'recipeLootId': key, 'amount': 1})
    assert a.st['daily'][key] == [ASM.period_of(key), 1] and a.limit_left(key) == 0
    CAL.configure(['x', '--event=none'])
    print('once per period: the event\'s period (%s), outside it the calendar day' % per)


# ------------------------------------------------------------------ sources
def champion():
    pr = new_profile('champion')
    now = time.time()
    prev = time.strftime('%Y-%m', time.localtime(now - 40 * 86400))
    pr.d['rank'] = dict(ay=prev, rank=21, day='2000-01-01',
                         history={prev + '-02': dict(points=10, ep=0, honor=0), prev + '-20': dict(points=50, ep=0, honor=0)})
    RT.daily_rank(pr, now)
    assert pr.resource(RT.CHAMPION) == RT.CHAMPION_MAX
    RT.daily_rank(pr, now, force=True)                           # same month: not given again
    assert pr.resource(RT.CHAMPION) == RT.CHAMPION_MAX
    pr2 = new_profile('champion2')                                # a month that did not pass active (points did not increase): no token
    pr2.d['rank'] = dict(ay=prev, rank=21, day='2000-01-01',
                          history={'2000-01-01': dict(points=50, ep=0, honor=0), prev + '-02': dict(points=50, ep=0, honor=0)})
    RT.daily_rank(pr2, now)
    assert pr2.resource(RT.CHAMPION) == 0
    print('Champion Token: at the end of the active month by rank (%d)' % RT.CHAMPION_MAX)


def ouroboros():
    D = load('dispatch.json')
    alloy = 'resource_collectable_ouroboros-alloy'
    pools = [k for k, v in D['rewards'].items() if alloy in v]
    assert pools and pools == [k for k, v in D['rewards'].items() if 'resource_collectable_hydra-alloy' in v]
    assert D['base_count'][alloy] == D['base_count']['resource_collectable_hydra-alloy'] and alloy in D['sparse']
    rid = next(k for k, r in D['collectors'].items() if r['code'] == 'R-06')
    random.seed(3)
    assert any(alloy in DSP.Dispatch.rewards(None, rid) for _ in range(400))
    print('Ouroboros Alloy: Retriever pools %s' % ', '.join(pools))


def event_end():
    CAL.configure(['x', '--event=none,halloween,empyrian'])
    pr = new_profile('end')
    s = ES.EventEnd(pr, SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None), lambda s: None)
    assert s.tick(time.time()) == [] and set(pr.d['event_end']) == {'halloween', 'empyrian'}
    held = {CANDY: 100, 'resource_collectable_golden-candy-corn': 2, 'resource_battle-pass-key': 3,
            'resource_collectable_luminium': 50000, 'resource_collectable_styxus-shard': 5}
    for l, n in held.items():
        pr.add_resource(l, n)
    h0 = pr.d['pilot']['honourPoints']
    CAL.configure(['x', '--event=none'])
    msgs = s.tick(time.time())
    roundtrip(msgs)
    assert pr.d['pilot']['honourPoints'] - h0 == 100 + 2 * 20000 + 3 * 5000 + 10000        # Luminium at most 10,000
    assert all(pr.resource(l) == 0 for l in held if 'styxus' not in l)
    assert pr.resource('resource_collectable_styxus-shard') == 5                           # Immortal Union was not seen
    assert sum('|HON|' in m for m in legs(msgs)) == 3 and pr.d['event_end'] == {}
    texts = {e['infoText'] for e in pr.d['logbook']}
    assert {'history_msg_event_halloweenoct2020_honor_converted', 'history_msg_event_battle_pass_key_honor_converted',
            'history_msg_event_luminium_honor_converted'} <= texts
    assert {e['count'] for e in pr.d['logbook'] if e['infoText'].endswith('_honor_converted')} == {100 + 2 * 20000, 3 * 5000, 10000}
    assert s.tick(time.time()) == []                                                      # once
    print('event end: Candy Corn, Golden Candy Corn, Battle Pass Key, Luminium into honor')


def main():
    family()
    recipes()
    timed()
    period()
    champion()
    ouroboros()
    event_end()
    print('ALL OK')


if __name__ == '__main__':
    main()
