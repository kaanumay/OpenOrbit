"""Player reports and requests (October 30):
- shield: firing does not stop the refill, only damage taken restarts the cooldown;
- attacking a bot in a safe zone: the "Saldırıya-Korumalı-Bölge" message (before "Group members cannot be attacked");
- attacking a cloaked bot: the laser stops, the selection and the red target marker go away; a new attack request on a cloaked bot is rejected;
- auction: bots give priority to CPUs and good ships, defend their outbid bids; no virtual rival while bots exist;
- rank: with bots the order within the company (Chief General 1, General 2, Basic General 3, Chief Colonel 5, Colonel 20, then percentages);
  thresholds are a cap.
(The clan war treasury message: test_forum_clan.py; alien mechanics when bots attack: test_bot_mob.py.)
No real save is used (temporary folder). Usage: python -I test_reports_20261030.py
"""
import collections, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T          # (temporary save, profile, world)
import settings as SET                        # noqa: E402
import auction as MZ                    # noqa: E402
import ranks as RT                       # noqa: E402
from bot import active_items as AC              # noqa: E402
from bot import extras as EX             # noqa: E402
from bot import ship as BG              # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import society as TB             # noqa: E402
from bot import playstyle as PL             # noqa: E402
from bot import manager as MGR           # noqa: E402

names = lambda sent: [n for n, f in sent]
stm = lambda sent: [f['message'] for n, f in sent if n == 'LegacyModule' and '|STM|' in f.get('message', '')]


def rate():
    random.seed(7)
    pr = T.new_profile('notification', level=20, map_id=5)
    w, sent = T.world(pr, 5)
    package = dict(name='notification', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(9, 30, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    b = y.bots[0]
    hx, hy = w.hero_pos(time.time())
    n = BG.BotShip(b, hx + 3000, hy, time.time())
    w.npcs[n.id] = n
    b.body = n
    return w, sent, y, n


def shield(w):
    g = w.p.d['ship']
    g['shieldMax'] = g.get('shieldMax') or 10000
    now = time.time()
    w.p.set_hull(shield=0)
    w.last_combat, w.last_hurt, w.next_shield = now, now - 20, 0     # it is firing, has taken no damage for 20 s
    w.shield_tick(now)
    assert g['shield'] > 0, 'the shield did not fill while firing'
    w.p.set_hull(shield=0)
    w.last_hurt, w.next_shield = now - 5, 0                          # hit 5 s ago
    w.shield_tick(now)
    assert g['shield'] == 0, 'the shield filled right after taking damage'
    print('shield: fills while firing, waits when damaged: OK')


def safe_zone(w, sent, n):
    old = BG._in_peace
    BG._in_peace = lambda w, x, y, bot=None: True
    try:
        assert BG.attack_error(w, n) == [('LegacyModule', {'message': '0|A|STM|peacearea'})] or \
            [f['message'] for _, f in BG.attack_error(w, n)] == ['0|A|STM|peacearea']
    finally:
        BG._in_peace = old
    print('attack on a bot in a safe zone: "Saldırıya-Korumalı-Bölge": OK')


def cloak(w, sent, n):
    now = time.time()
    # the bot cloaks (assumed to have the CPU): the selection and attack of the player who selected it continue (wiki: "Cloaked ships can still be attacked
    # (if targeted)"; player report 2026-10-31)
    old = EX.cloak
    EX.cloak = lambda bot: True
    try:
        w.target, w.attacking = n.id, True
        del sent[:]
        assert AC.cloak(w, n, now)
    finally:
        EX.cloak = old
    assert w.attacking and w.target == n.id and 'ShipDeselectionCommand' not in names(sent)
    old = BG.attack_error
    BG.attack_error = lambda w, n, now=None: []          # so that no other rule (starting map, company) rejects: only cloaking
    try:
        assert BG.was_hit(w, n)                                # the hit of the one who selected it works
        # the attack request of a player who did not select it is rejected
        w.target, w.attacking = None, False
        del sent[:]
        w.laser_start({'targetId': n.id})
        assert not w.attacking and w.target is None and names(sent) == ['ShipDeselectionCommand'], sent
        assert not BG.was_hit(w, n)
    finally:
        BG.attack_error = old
    AC.decloak(w, n)
    print('cloaked bot: the one who selected it continues attacking, the attack of one who did not is rejected: OK')


def auction(y):
    b = y.bots[1]
    b.k['personality']['archetype'] = 'grinder'
    b.k['gear']['ship'] = 'ship_vengeance'
    b.k['gear']['extras'] = {}
    b.k['credits'] = 400000000
    b.k.setdefault('auction', {'bids': {}})          # in the game it builds community.profile
    b.k['personality']['traits'].update(ambition=0.9, rivalry=0.9)
    PL.state(b)['auction'] = True                   # this session it looks at the auction (playstyle.on_login; some pilots never do)
    offers = {}
    old_bids = MZ.bids
    MZ.bids = lambda lot, end, skip=None: list(offers.get((lot['type'], lot['loot']), ()))
    try:
        counter = collections.Counter()
        for i in range(2400):                          # it looks at the lots in ~15% of the rounds (society.auction)
            b.k['auction']['bids'].clear()
            once = b.k['credits']
            TB.auction(y, b, time.time())
            for key in b.k['auction']['bids']:
                kind, loot = key.split('|', 1)
                counter[TB.lot_importance(b, MZ.LOTS[(kind, loot)])] += 1
            b.k['credits'] = once
        total = sum(counter.values())
        assert total > 50 and (counter[3] + counter[4]) > 0.6 * total, counter
        print('auction: %d bids, %%%d of them for CPUs and ships (%s): OK' % (total, 100 * (counter[3] + counter[4]) // total, dict(counter)))
        # the outbid bid is defended (without probability, in every social round)
        lot = MZ.LOTS[('week', 'ship_spectrum')]
        end = MZ.period_end('week', time.time())
        b.k['auction']['bids'].clear()
        b.k['auction']['bids']['week|ship_spectrum'] = {'bid': 5000000, 'end_time': end, 'time': int(time.time())}
        offers[('week', 'ship_spectrum')] = [(6000000, int(time.time()), 'Kaan', 7)]
        b.r = random.Random(1)
        b.r.random = lambda: 0.99                                     # the browsing probability is disabled: only defense
        TB.auction(y, b, time.time())
        new_ = b.k['auction']['bids']['week|ship_spectrum']['bid']
        assert new_ > 6000000, new_
        print('auction: the outbid bid was defended (%s -> %s credits): OK' % ('{:,}'.format(5000000), '{:,}'.format(new_)))
    finally:
        MZ.bids = old_bids
    # virtual rivals: off while bots exist
    old = SET.get
    SET.get = lambda k, *a: 4 if k == 'auction_rivals' else old(k, *a)
    try:
        assert MZ.rival_level() == 0
        MGR.ACTIVE = None
        assert MZ.rival_level() == 4
    finally:
        MGR.ACTIVE = y
        SET.get = old
    print('auction: no virtual rival while bots exist: OK')


def rank(w, y):
    n = 1000
    c = collections.Counter(RT.place_rank(i, n) for i in range(n))
    assert [c[r] for r in (21, 20, 19, 18, 17)] == [1, 2, 3, 5, 20], c
    assert c[16] == 9 and c[1] == 195 and sum(c.values()) == n
    p = w.p
    company = int(p.d['pilot']['factionId'])
    points = RT.R['thresholds'][-1] + 1000                       # Chief General by the threshold
    RT._RANKING[company] = (time.time(), [(points + 5000 - i, 900 + i) for i in range(3)] + [(10, 950 + i) for i in range(40)])
    assert RT.rank_of(p, points) == 19                         # 3 people ahead: Basic General
    RT._RANKING[company] = (time.time(), [(10, 950 + i) for i in range(40)])
    assert RT.rank_of(p, points) == 21                         # the company's first
    assert RT.rank_of(p, 3000) == 21                         # no threshold cap (2026-11-02): the company's first is Chief General even with few points
    old = SET.get
    SET.get = lambda k, *a: True if k == 'level_rank_threshold' else old(k, *a)     # Level Based Rank Threshold: the old system
    try:
        assert RT.rank_of(p, 3000) == 2 and RT.rank_of(p, points) == 21              # threshold cap: even when first with few points, 2
        assert TB.rank(y.bots[0]) <= RT.rank_for(TB.points(y.bots[0]))
        m = RT.ranking_points(p)
        r = m['yourRanking']
        assert m['belowPoints'] == (RT.R['thresholds'][r - 2] if r > 1 else 0), m    # lower rank: threshold
        assert r == 21 or m['abovePoints'] >= RT.R['thresholds'][r] - m['rankPoints'], m
    finally:
        SET.get = old
    own = RT.breakdown(p)['rankPoints']
    RT._RANKING[company] = (time.time(), [(own + 1000 + i, 900 + i) for i in range(31)] + [(i, 950 + i) for i in range(9)])
    m = RT.ranking_points(p)
    assert m['yourRanking'] == 12 and m['abovePoints'] == 1001, m      # rank 32: to get the next rank up one must pass the 31st pilot
    assert m['belowPoints'] == 8, m                                     # the best pilot in the lower rank (not the threshold)
    # for the next rank up one must pass the company's boundary pilot
    RT._RANKING[company] = (time.time(), [(points + 5000, 900)] + [(10, 950 + i) for i in range(40)])
    assert RT.rank_of(p, points) == 20 and RT.points_to_pass(p, 21) == points + 5000
    # the bots' visible rank too: at most one Chief General in the company
    RT._RANKING.clear()
    for b in y.bots:
        b.k['ep'] = 10 ** 12                                 # all in the top rank by the threshold
    for f in (1, 2, 3):
        r = collections.Counter(TB.rank(b) for b in y.bots if b.company == f)
        assert r[21] == 1 and r[20] <= 2 and r[19] <= 3, (f, r)
    MGR.ACTIVE = None
    assert RT.rank_of(p, points) == 21 and RT.company_rank(p.user_id, company, points) is None      # no bots: thresholds
    MGR.ACTIVE = y
    print('rank: company order (1/2/3/5/20 + percentages), threshold cap, next-rank score, bots: OK')


def main():
    w, sent, y, n = rate()
    shield(w)
    safe_zone(w, sent, n)
    cloak(w, sent, n)
    auction(y)
    rank(w, y)
    print('OK: October 30 reports')


if __name__ == '__main__':
    main()
