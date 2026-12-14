"""Reward renewal (reward_renewal.py, login_calendar.py, daily_rewards.py):
- daily login: 2026 keeps the client's months; from 2027 each year is a permutation of the 12 real lists, the winter lists stay in
  January / December, a month never shows the same list two years running, in ten years a month meets all ten other lists; the claim
  gives the shown list's item and the client is told that list;
- Monthly Deluxe: the recorded month keeps the recorded list; other months keep its shape (uridium days, equipment on the last day),
  change the item days with known real rewards of about the list's day value, the same month always the same list;
- Bonus Calendar: Trial of Terrors 2026 is the recorded list; an event with a currency gets it in place of candy corn, one without gets
  no Halloween items; every year differs; the window and the claim use the list.
No real save is used (temporary folder). Usage: python -I test_reward_renewal.py
"""
import datetime, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import reward_renewal as RR               # noqa: E402
import login_calendar as LC               # noqa: E402
import daily_rewards as DR                # noqa: E402
import event_calendar as CAL              # noqa: E402

HALLOWEEN = set(RR.HALLOWEEN)


def login():
    assert [RR.login_set(2026, m) for m in range(1, 13)] == list(range(1, 13))
    seen = {m: set() for m in range(2, 12)}
    prev = None
    for y in range(2027, 2047):
        row = [RR.login_set(y, m) for m in range(1, 13)]
        assert sorted(row) == list(range(1, 13)) and {row[0], row[11]} == {1, 12}, (y, row)
        if prev:
            assert all(a != b for a, b in zip(row[1:11], prev[1:11])), (y, row, prev)
        prev = row
        if y < 2037:
            for m in range(2, 12):
                seen[m].add(row[m - 1])
    assert all(len(v) == 10 for v in seen.values()), seen
    pr = T.new_profile('rr', level=20, map_id=5)
    got = []
    sh = type('S', (), {'reward': lambda self, l, n: got.append((l, n)) or []})()
    dl = LC.DailyLogin(pr, sh, log=lambda *a: None)
    dl.today = lambda: datetime.date(2027, 2, 10)
    f = dl.info_cmd()[1]
    assert f['month'] == RR.login_set(2027, 2) != 2
    dl.claim()
    first = LC.DATA['months'][str(RR.login_set(2027, 2))][0]
    assert got[0] == (first['item'], first['count'])
    P.decode_message(P.encode_message(*dl.info_cmd()))
    print('daily login: yearly permutation, winter lists, no repeat, claim of the shown list')


def deluxe():
    real = [list(x) for x in DR.D['monthly_deluxe']]
    assert RR.deluxe_list(RR.DELUXE_BASE) == real
    items = T.game.TEMPLATE                                    # noqa: F841  (the item tables are loaded with the game)
    lists = {k: RR.deluxe_list(k) for k in ('2026-12', '2027-01', '2027-02', '2031-07')}
    for k, lst in lists.items():
        assert len(lst) == len(real) and lst == RR.deluxe_list(k)
        assert [x for i, x in enumerate(lst) if real[i][0] == 'currency_uridium'] == [x for x in real if x[0] == 'currency_uridium']
        assert lst[-1][0] in RR.FINALS and lst[-1][1] == 1
        for (l, n), (l0, n0) in zip(lst[:-1], real[:-1]):
            assert n > 0 and RR.kind(l) == RR.kind(l0)
            if RR.kind(l) not in ('currency', 'booster'):
                assert 0.4 <= n * RR.VALUE[l] / RR.DELUXE_DAY <= 2.5, (l, n)
    assert len({str(v) for v in lists.values()}) == len(lists)
    pr = T.new_profile('rr2', level=20, map_id=5)
    d = DR.DailyReward(pr, log=lambda *a: None)
    pr.d['monthly_deluxe'] = {'start': '2027-02-03', 'claimed': []}
    rows = d.deluxe_info(time.mktime((2027, 2, 5, 12, 0, 0, 0, 0, -1)))[1]['rewardList']
    assert [[r['lootId'], r['amount']] for r in rows] == RR.deluxe_list('2027-02')
    print('Monthly Deluxe: recorded month kept, shape, kinds, value, rotation of the last day, window')


def mini():
    assert RR.mini_list('halloween', 2026) == [list(x) for x in DR.MINI]
    pro = RR.mini_list('protegit', 2027, currency=['resource_collectable_chaos-fragment'])
    assert not HALLOWEEN & {l for l, n, s in pro} and 'resource_collectable_chaos-fragment' in {l for l, n, s in pro}
    win = RR.mini_list('winter', 2027)
    assert not HALLOWEEN & {l for l, n, s in win} and len(win) == len(DR.MINI)
    assert [s for l, n, s in win] == [s for l, n, s in DR.MINI]
    assert RR.mini_list('winter', 2028) != win and RR.mini_list('winter', 2027) == win
    hw = RR.mini_list('halloween', 2027)
    assert HALLOWEEN <= {l for l, n, s in hw} and hw != RR.mini_list('halloween', 2026)
    tg = DR.MINI_EVENT['thanksgiving']
    assert RR.mini_list('thanksgiving', 2026, own=(tg, 2026)) == [list(x) for x in tg]
    # the window during Protegit (calendar forced)
    CAL.configure(['x', '--event=none,protegit'])
    lst = DR.mini_list()
    assert not HALLOWEEN & {l for l, n, s in lst}
    CAL.configure(['x'])
    print('Bonus Calendar: recorded Halloween, event currency, no candy corn elsewhere, yearly renewal')


def main():
    login()
    deluxe()
    mini()
    print('OK: reward renewal (daily login, Monthly Deluxe, Bonus Calendar)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
