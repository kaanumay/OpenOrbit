"""Event appearances test (no client; data data/event_appearances.json <- tools/event_appearances.py, server
event_appearances.py):
- data: each of the E11 and E4 Holo designs is either shop-only (always in the shop) or an event appearance; every event
  appearance has at least one path, every path is set up on the server (key exchange row, box contents, gate choice, map box, Season
  Pass track) and the path's event runs on the calendar in the next two years: no design is unreachable while the setting is off;
- shop: they are sold while the panel's setting is on (default), absent from the list and the purchase is rejected while it is off; the
  shop's own designs and the shop-only ones are always sold;
- Galactic Strife: on the calendar (2026, 2027 with the 52-week repeat), its Battle Pass (24 missions, 176 keys, the written XML), in the key
  exchange the designs come before the recorded list, design purchase and its limit (a ship once, a drone 10 times);
- box: a design row is given when drawn, an owned one (ship design in storage, P.E.T. design in the inventory) is not drawn;
- gate: at GG Special Rewards Weekend a design from Zeta and Kappa, an owned one is not drawn;
- map box: Goal Rush every year (25 June - 27 July) in the football box with the SpaceCup designs, December's gift box;
- Season Pass: the seasons' designs in order (2026-08 the recorded Cerevisia, 2026-11 Mobius, 2024-08 Samurai and the Shogun ship design),
  the season's design when the reward is claimed.
The messages sent are encoded and decoded with protocol.py. No real profile is used.
Usage: python -I test_event_appearances.py
"""
import collections, datetime, json, os, random, re, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
ROOT = os.path.join(SERVER, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import local_only                    # noqa: E402
TMP = tempfile.mkdtemp(prefix='oo_appearances_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import event_appearances as EG  # noqa: E402
import event_maps as EVT  # noqa: E402
import loot as LOOT          # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
import battle_pass as BPS    # noqa: E402
import season as SZN           # noqa: E402
from player_profile import Profile     # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')
ITEMS = EG.ITEMS
GG = ('gg_weekend_1', 'gg_weekend_3', 'gg_weekend_4')


def ts(*a):
    return datetime.datetime(*a).timestamp()


def update(**v):
    SET.write(SETTINGS, v)
    SET.configure(path=SETTINGS)


def only(*keys, **v):
    update(events={k: 'on' if k in keys else 'off' for k in CAL.EVENTS}, **v)


def rt(msgs):
    out = []
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
        out.append((n, back))
    return out


def setup(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    return pr, m, k


def shown(m, cat):
    return [it['lootId'] for it in rt([m.shop_list(cat)])[0][1]['itemList']]


def runs_within(active, days=730, start=None):
    """Whether it is active at noon on some day within the next 'days' days."""
    t0 = (start or time.time()) // 86400 * 86400 + 12 * 3600
    return any(active(t0 + d * 86400) for d in range(days))


# ------------------------------------------------------------------ data: every event appearance has a working path
def data():
    CAL.configure(['x'])
    SET.configure(path=False)
    E = SHP.ITEMS
    cands = [x['lootId'] for c in ('shipdesign', 'customization') for x in E['extra_shop'][c] if x.get('_tool') in ('cosmetic', 'e4')]
    assert set(ITEMS) <= set(cands) and len(ITEMS) >= 340, len(ITEMS)
    wiki = os.path.join(ROOT, 'belgeler', 'wiki', 'tasarim_kaynaklari.json')      # local input (the tool's source)
    if not local_only.missing('belgeler/wiki/tasarim_kaynaklari.json'):
        W = json.load(open(wiki, encoding='utf8'))['tasarimlar']
        for l in cands:
            assert (l in ITEMS) == (not W[l]['magaza'] or bool(W[l]['etkinlikler'])), l
    kinds = collections.Counter()
    ex = {ev: {r['listOfloot'][0]['lootId']: r for r in rows.values()} for ev, rows in BPS.EVENT_EXCHANGE.items()}
    for loot, x in ITEMS.items():
        assert x['paths'] and SHP.Shop.contents(loot, 1) == [(loot, 1)], loot
        for y in x['paths']:
            kinds[y['route']] += 1
            ev = y['event']
            if y['route'] == 'exchange':
                r = ex[ev][loot]
                assert 'BattlePass' in CAL.EVENTS[ev]['kinds'] and ev in BPS.PASSES and r['cost'] == y['charge'] > 0, loot
            elif y['route'] == 'box':
                box = LOOT.BOXES[y['box']]
                if y.get('table'):                      # in the wiki table (a row or part of an Epic package): no extra row
                    assert any(loot == r[0] or r[0] == LOOT.PACKAGE and loot in [x[0] for x in r[1]] for r in box['reward']), loot
                    assert [loot, 1, y['weight']] not in box['local'], loot
                else:                                   # a local design row (shares the design bucket in loot.pick_all)
                    assert [loot, 1, y['weight']] in box['local'] and y['weight'] > 0, loot
            elif y['route'] == 'gate':
                for k in GG:
                    s = next(s for s in CAL.EVENTS[k]['gate_reward'] if s.get('non_repeating') and [loot, 1] in s['choice'])
                    assert set(s['gates']) <= set(GT.GATES) and s['probability'] > 0, loot
            elif y['route'] == 'map':
                e = CAL.EVENTS[ev]
                assert any(b['type'] == y['box'] and [loot, 1, y['weight']] in b['contents']
                           for s in ([e['map']] if 'map' in e else []) + e.get('map_extra', []) for b in s.get('boxes', [])), loot
            else:
                assert y['route'] == 'season' and any(loot in {r[1] for k in ('free', 'gold', 'ext')
                                                            for r in EG.season_track(k, SZN.S['reward'][k], '%d-%02d' % (2027 + i // 4, 2 + i % 4 * 3))}
                                                   for i in range(len(EG.SEASONS))), loot
    # the paths' events run in the next two years (box: the box's calendar; map: the box's section)
    events = {y['event'] for x in ITEMS.values() for y in x['paths'] if y['route'] == 'exchange'}
    for ev in sorted(events):
        assert runs_within(lambda t: CAL.is_active(ev, t)), ev
    for box in sorted({y['box'] for x in ITEMS.values() for y in x['paths'] if y['route'] == 'box'}):
        assert runs_within(lambda t: LOOT.active(box, t)), box
    for k in GG:
        assert runs_within(lambda t: CAL.is_active(k, t), 60), k
    for ev, box in sorted({(y['event'], y['box']) for x in ITEMS.values() for y in x['paths'] if y['route'] == 'map'}):
        assert runs_within(lambda t: any(k == ev and any(b['type'] == box for b in s.get('boxes', [])) for k, s in EVT.specs(t))), ev
    print('data: ok (%d appearances, paths %s)' % (len(ITEMS), dict(kinds)))


# ------------------------------------------------------------------ shop: the panel's setting
def shop():
    pr, m, k = setup('shop')
    pr.add_ship('ship_cyborg')
    ev_ship = 'ship_cyborg_design_cyborg-arios'                       # Galactic Strife
    ev_drone = next(l for l in sorted(ITEMS) if l.startswith('drone_designs_'))
    ev_pet = next(l for l in sorted(ITEMS) if l.startswith('pet_designs_'))
    shop_only = 'ship_cyborg_design_cyborg-elysium'                   # wiki: SHOP (PAYMENTS)
    assert ev_ship in ITEMS and shop_only not in ITEMS and shop_only in m.extra_entry
    SET.configure(path=False)                                          # default: on
    assert SET.get('event_looks_in_shop') is True
    cust, ships = shown(m, 'customization'), shown(m, 'shipdesign')
    assert {ev_drone, ev_pet} <= set(cust) and {ev_ship, shop_only} <= set(ships)
    update(event_looks_in_shop=False)
    try:
        cust, ships = shown(m, 'customization'), shown(m, 'shipdesign')
        assert not set(ITEMS) & (set(cust) | set(ships)), set(ITEMS) & (set(cust) | set(ships))
        assert shop_only in ships and 'drone_designs_demon-silver' in cust and 'ship_cyborg' not in ships     # the recorded design is always there
        u0 = pr.d['pilot']['uridium']
        out = rt(m.buy(ev_drone, 1, 'customization', 'customization'))
        assert out[0][1]['resultId'] == 0 and out[0][1]['errorMessage'] and pr.d['pilot']['uridium'] == u0 and ev_drone not in pr.d['items'].values()
        rt(m.buy(shop_only, 1, 'shipdesign', 'shipdesign'))
        assert shop_only in pr.ship(next(i for i, s in pr.d['ships'].items() if s['lootId'] == 'ship_cyborg'))['designs']
    finally:
        SET.configure(path=False)
    print('shop: ok (setting on: sold; off: %d appearances not in the list, purchase rejected)' % len(ITEMS))


# ------------------------------------------------------------------ Galactic Strife and key exchange
def galactic_strife():
    CAL.configure(['x'])
    SET.configure(path=False)
    p26, p27 = CAL.period('galactic_strife', ts(2026, 9, 20, 12)), CAL.period('galactic_strife', ts(2027, 9, 20, 12))
    day = lambda p: (datetime.date.fromtimestamp(p[0]), datetime.date.fromtimestamp(p[1] - 1))
    assert day(p26) == (datetime.date(2026, 9, 16), datetime.date(2026, 9, 30)) and day(p27)[0].weekday() == 2   # Wednesday
    assert BPS.event_key(ts(2027, 4, 20, 12)) == 'galactic_strife-2027' and not CAL.is_active('galactic_strife', ts(2027, 6, 1))
    bp = BPS.PASSES['galactic_strife']
    assert bp['file'] == 'pass_offline_galactic_strife.xml' and len(bp['quests']) == 26
    assert sum(r['key'] for r in bp['rewards'].values()) == 176
    xml = open(os.path.join(SERVER, 'cdn', 'xml', 'events', 'battlepass', bp['file']), encoding='utf8').read()
    assert sorted(map(int, re.findall(r'questId="(\d+)"', xml))) == sorted(bp['quests']) == list(range(500316, 500342))
    assert 'strife202609' in xml and 'galactic_strife' in LOOT.BOXES['BATTLEPASS']['calendar']
    pr, m, k = setup('gs')
    b = BPS.BattlePass(pr, lambda x: None)
    b.m, m.tickets = m, (None, b, None)
    only('galactic_strife')
    try:
        msgs = rt(b.login_msgs())
        rows = next(f for n, f in msgs if n == 'BattlePassKeyExchangeInfoCommand')['rewardList']
        rows_ids = [r['exchangeReward'] for r in rows]
        gs = [r['exchangeReward'] for r in EG.exchange_rows('galactic_strife')]
        assert [r['exchangeReward'] for r in rows] == list(BPS.PASS_EXCHANGE['galactic_strife']) and len(gs) >= 40   # its own table (wiki), designs at the end
        assert set(gs) <= set(rows_ids)
        ship, drone = 'arios-hecate-plus-ship-design', 'dogma-goliath-drone-design'          # with the client's names
        assert ship in gs and drone in gs
        pr.add_resource(BPS.KEY, 100)
        rt(b.exchange({'exchangeReward': ship}))
        assert pr.resource('ship_hecate-plus_design_hecate-plus-arios') == 1 and pr.resource(BPS.KEY) == 75   # no ship: in storage
        out = rt(b.exchange({'exchangeReward': ship}))                    # limit 1
        assert pr.resource(BPS.KEY) == 75 and out[-1][1]['claimCount'] == 1
        for _ in range(2):
            rt(b.exchange({'exchangeReward': drone}))
        assert list(pr.d['items'].values()).count('drone_designs_drone-goliath-dogma') == 2 and pr.resource(BPS.KEY) == 45
        assert BPS.EVENT_EXCHANGE['galactic_strife'][drone]['limit'] == 10
        only('halloween')                                                 # Galactic Strife's row is not in another event
        assert b.exchange({'exchangeReward': ship}) == [] and 'phantasm' in ' '.join(r['exchangeReward'] for r in b.exchange_cmd()[1]['rewardList'][:30])
    finally:
        SET.configure(path=False)
    print('Galactic Strife: ok (calendar, 26-mission pass, key exchange with %d designs)' % len(gs))


# ------------------------------------------------------------------ box and gate
class Pick:
    """Instead of random: picks 'target' if it is in the pool."""
    def __init__(self, target):
        self.target = target

    def choices(self, pool, weights):
        return [next((r for r in pool if r[0] == self.target), pool[0])]

    def randint(self, a, b):
        return a


def box_gate():
    pr, m, k = setup('box')
    pet = next(l for l, y in EG.paths('box') if y['box'] == 'PIRATE_BOOTY_RED')
    ship = next(l for l, y in EG.paths('box') if y['box'] == 'BLACK_BOOTY_BOX' and l.startswith('ship_'))
    for box, loot in (('PIRATE_BOOTY_RED', pet), ('BLACK_BOOTY_BOX', ship)):
        assert LOOT.pick(pr, box, Pick(loot)) == (loot, 1), loot
        rt(m.reward(loot, 1))
        assert LOOT.owned(pr, loot) and LOOT.pick(pr, box, Pick(loot))[0] != loot, loot     # an owned one is not drawn
    assert pet in pr.d['items'].values()                            # the P.E.T. design is in the inventory
    gg = [l for l, y in EG.paths('gate')]
    rnd = random.random
    random.random = lambda: 0.0
    try:
        only('gg_weekend_1')
        got = k.finish('zeta')[1]['chance']
        assert got and got[-1] in gg, got
        left = next(l for l in gg if l != got[-1])                    # the only one not owned: Kappa gives it
        for l in gg:
            if l not in (left, got[-1]):
                pr.add_resource(l, 1) if '_design_' in l else pr.new_item(l)
        chance = k.finish('kappa')[1]['chance']
        assert chance[-1] == left, (chance, left)
        assert k.finish('lambda')[1]['chance'][-1].startswith(('drone_designs_enigma-', 'pet_designs_mirage-'))      # the other choices are unchanged (+ Mirage, ETK2)
    finally:
        random.random = rnd
        SET.configure(path=False)
    print('box and gate: ok (%d box rows, %d gate designs)' % (len(EG.paths('box')), len(gg)))


# ------------------------------------------------------------------ map boxes
def game_map():
    CAL.configure(['x'])
    SET.configure(path=False)
    t = ts(2027, 7, 1, 12)
    assert CAL.is_active('goal_rush', t) and not CAL.is_active('goal_rush', ts(2027, 8, 10))
    s = next(s for k, s in EVT.specs(t) if k == 'goal_rush')
    box = s['boxes'][0]
    cup = [l for l, y in EG.paths('map') if y['event'] == 'goal_rush']
    assert box['type'] == 'FOOTBALL_BOX' and 'ship_cyborg_design_cyborg-celestial' in cup and len(cup) == 10
    ch = random.choices
    random.choices = lambda rows, weights: [next(r for r in rows if r[0] == cup[0])]
    try:
        assert EVT.roll(box) == [(cup[0], 1)]
    finally:
        random.choices = ch
    w = [l for l, y in EG.paths('map') if y['event'] == 'winter']
    assert any(any(b['type'] == 'GIFT_BOXES' and {x[0] for x in b['contents']} >= set(w) for b in s.get('boxes', []))
               for k, s in EVT.specs(ts(2026, 12, 9, 12)) if k == 'winter') and 'ship_mimesis_design_mimesis-frost' in w
    print('map boxes: ok (Goal Rush every year, %d SpaceCup designs; %d in the December gift box)' % (len(cup), len(w)))


# ------------------------------------------------------------------ Season Pass
def season():
    # Season XV (2026-11) Helios from the client's game.xml 1.1.116; after it the order starts again
    assert [EG.season(s)['name'] for s in ('2023-05', '2024-08', '2026-08', '2026-11', '2027-02', '2027-05')] == \
        ['Mobius', 'Samurai', 'Cerevisia', 'Helios', 'Mobius', 'Horus']
    rec = EG.season_track('gold', SZN.S['reward']['gold'], '2026-08')
    assert rec == SZN.S['reward']['gold']                                # the recorded season as it is
    sam = EG.season_track('gold', SZN.S['reward']['gold'], '2024-08')
    assert sam[-1][1] == 'ship_citadel-plus_design_citadel-plus-shogun' and [r[0] for r in sam] == [r[0] for r in rec]
    pr, m, k = setup('season')
    s = SZN.Season(pr, lambda x: None)
    s.m = m
    s.ensure(ts(2026, 11, 10, 12))
    st = pr.d['season']
    assert st['period'] == '2026-11'
    assert rt([s.status_cmd()])[0][1]['seasonName'] == 'sp_season-name_3'          # "Waning Gibbous" (official window)
    free = rt([s.reward_cmd()])[0][1]['freeRewardItems']
    assert {r['lootId'] for r in free} >= {'drone_designs_drone-goliath-helios', 'pet_designs_pet-goliath-helios'}
    assert not {r['lootId'] for r in free} & {'drone_designs_drone-hyperion-cerevisia', 'pet_designs_pet-hyperion-cerevisia'}
    st['points'] = SZN.threshold(50)
    rt(s.give('free', 29) + s.give('free', 49))
    es = list(pr.d['items'].values())
    assert 'drone_designs_drone-goliath-helios' in es and 'pet_designs_pet-goliath-helios' in es
    st['period'] = '2026-08'
    assert s.name() == 'sp_season-name_2'                                          # Waxing Gibbous
    print('Season Pass: ok (%d season tracks; 2026-11 Helios)' % len(EG.SEASONS))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    data()
    shop()
    galactic_strife()
    box_gate()
    game_map()
    season()
    print('ALL OK')
