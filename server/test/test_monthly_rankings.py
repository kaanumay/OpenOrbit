"""Monthly Astral / Eternal Black Light rankings (monthly_rankings.py):
- the month's score (EBL: the furthest wave; Astral: the best three runs) of the player and of the bot players (bot/modes.py);
- the Rank tabs show the month's ranking with the bots; a new month starts the score over and keeps the old one for the payout;
- at the month's end the rank's range pays the table's rewards (ranking_rewards.json 7 / 9) and the top 5 get the month's set title;
  paid once; outside the ranges nothing.
No real save is used (temporary folder). Usage: python -I test_monthly_rankings.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import monthly_rankings as MR             # noqa: E402
import achievement as ACV                 # noqa: E402
from bot import manager as MGR            # noqa: E402
from bot import personality as PS         # noqa: E402
from bot import modes as MD               # noqa: E402


def main():
    pr = T.new_profile('mr', level=20, map_id=5)
    sh = T.shop(pr)
    package = dict(name='mr', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(3, 8, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    sep = time.mktime((2026, 9, 15, 12, 0, 0, 0, 0, -1))
    oct_ = time.mktime((2026, 10, 2, 12, 0, 0, 0, 0, -1))
    # September: the player reaches wave 40, three bots more / less
    MR.record(pr, 'ebl', 30, sep)
    MR.record(pr, 'ebl', 40, sep)
    for b, w in zip(y.bots[:3], (60, 35, 20)):
        MR.record_bot(b, 'ebl', w, sep)
    for pts in (900, 1200, 300, 1500):
        MR.record(pr, 'astral', pts, sep)
    MR.record_bot(y.bots[0], 'astral', 10, sep)                   # 10 rifts x 500 = 5000
    r = MR.rows(pr, 'ebl', '2026-09')
    assert [x[2] for x in r] == [60, 40, 35, 20] and r[1][3], r
    assert MR.rows(pr, 'astral', '2026-09')[1][2] == 1500 + 1200 + 900
    # the Rank tabs (current month)
    import ebl as EBL, astral as AST
    pr2 = T.new_profile('mr2', level=20, map_id=5)
    MR.record(pr2, 'ebl', 12)
    e = EBL.Ebl.__new__(EBL.Ebl)
    e.p = pr2
    cmd = e.rank_cmd()
    P.decode_message(P.encode_message(*cmd))
    assert cmd[1]['rankInfoCommand']['myRank']['waves'] == 12
    a = AST.Astral.__new__(AST.Astral)
    a.p = pr2
    P.decode_message(P.encode_message(*a.rank_cmd()))
    # October: September is paid (rank 2 in EBL, 2 in Astral)
    for b in y.bots[:3]:
        MR.record_bot(b, 'ebl', 5, oct_)                          # the bots' October results keep September as prev
    MR.record(pr, 'ebl', 3, oct_)
    u0 = pr.d['pilot']['uridium']
    got = []
    sh.reward = lambda l, n, level=1: got.append((l, n)) or []
    mr = MR.MonthlyRankings(pr, sh, log=lambda *a: None)
    mr.settle(oct_)
    assert pr.d['pilot']['uridium'] - u0 == 500000 + 400000, pr.d['pilot']['uridium'] - u0       # EBL rank 2 + Astral rank 2
    assert ('ammunition_laser_a-bl', 20000) in got
    titles = ACV.state(pr)['titles']
    assert 'title_blacklightRankings-sep2026set1' in titles, titles
    assert any(t.startswith('title_astralRankings-') for t in titles)
    n = len(got)
    mr.settle(oct_)
    assert len(got) == n                                           # paid once
    print('OK: monthly rankings (scores, bots, Rank tabs, new month, payout, titles, once)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
