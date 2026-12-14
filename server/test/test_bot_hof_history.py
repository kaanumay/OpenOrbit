"""Hall of Fame with bots (PR #43, bot/society.rank_history): weekly / climbers / monthly lists count a bot's gain from its daily record,
not its whole EP and honor. A pack of bots with big totals and a small gain this week; the player with a bigger gain must lead the weekly
EP list. Temp save, no real profile. Usage: python -I test_bot_hof_history.py"""
import os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_cbs as TC                    # noqa: E402  (temp save, game, world, protocol)
import game                              # noqa: E402
import ranks as RT                       # noqa: E402
import community as TP                   # noqa: E402
from bot import personality as PS        # noqa: E402
from bot import society as TB            # noqa: E402
from bot import manager as MGR           # noqa: E402

DAY = 86400
random.seed(5)
pr = TC.new_profile('hof_host', map_id=5)
game.PROFILE = pr
package = dict(name='hof', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(5, 10, (1, 1, 1), 'en'))
y = MGR.Manager(package, None, log=lambda *x: None)
MGR.ACTIVE = y
TB.register(y, None)
y.society = True
for b in y.bots:
    b.k['registered'] = True
    b.online = True
bots = [b for b in y.bots if b.saved][:3]
assert len(bots) == 3, len(y.bots)

now = time.time()
# old totals: the bots are far ahead in total, but gained only 1,000 EP / 10 honor this week
for i, b in enumerate(bots):
    b.k.update(ep=50_000_000 + i, honor=200_000 + i)
    for d in range(20, 0, -1):                                  # their records of the last 20 days, made at the time
        b.k['ep'], b.k['honor'] = 50_000_000 + i - d * 100, 200_000 + i - d
        TB.rank_history(b, now - d * DAY)
    b.k.update(ep=50_000_000 + i, honor=200_000 + i)
    TB.profile(b)
h = bots[0].k['rank_history']
assert len(h) == 21 and h[RT.today(now - 20 * DAY)]['ep'] == 50_000_000 - 2000, h            # first value of each day kept
TB.rank_history(bots[0], now - 20 * DAY + 60)                                                 # later the same day: not replaced
assert h[RT.today(now - 20 * DAY)]['ep'] == 50_000_000 - 2000
assert bots[0].profile.d['rank']['history'] is h

# the player: small total, gained 5,000 EP this week
pr.d['pilot'].update(ep=5000, honourPoints=500)
pr.d.setdefault('rank', {})['history'] = {RT.today(now - 8 * DAY): dict(points=0, ep=0, honor=0)}

week_ep = RT._since(bots[0].profile, 'ep', 7, now)
assert week_ep == 700, week_ep                              # 7 days x 100 (was the whole 50,000,000 without a record)
assert RT._since(bots[0].profile, 'honor', 7, now) == 7
assert RT._since(bots[0].profile, 'ep', 30, now) == 2000     # the oldest record when the history is shorter than the span

out = RT.hof_top(pr, {'type': 6}, now)[0][1]                 # 6: weekly EP
top = out['allRankList']
assert top[0]['userName'] == pr.d['pilot']['userName'] and top[0]['value'] == 5000, top[:4]
assert all(r['value'] == 700 for r in top[1:4]), top[:4]
out = RT.hof_top(pr, {'type': 4}, now)[0][1]                 # 4: total EP: the bots stay ahead
assert out['allRankList'][0]['userName'] != pr.d['pilot']['userName']

# 31 days kept at most (the monthly list looks 30 days back); only EP and honor; a new day replaces the dict (the save dumps it under the lock)
b1 = bots[1]
b1.k['rank_history'] = {}
for d in range(60, -1, -1):
    b1.k['ep'] = 1_000_000 + (60 - d) * 10
    prev = b1.k['rank_history']
    TB.rank_history(b1, now - d * DAY)
    assert b1.k['rank_history'] is not prev and RT.today(now - d * DAY) not in prev
h1 = b1.k['rank_history']
assert len(h1) == 31 and min(h1) == RT.today(now - 30 * DAY), sorted(h1)[:2]
assert all(set(v) == {'ep', 'honor'} for v in h1.values()), h1[min(h1)]
TB.profile(b1)
assert RT._since(b1.profile, 'ep', 30, now) == 300, RT._since(b1.profile, 'ep', 30, now)    # a full month: 30 days x 10
# the record goes into the bot's save
assert 'rank_history' in bots[2].save()
print('hof bots: ok (daily record, weekly/monthly gain, player leads the weekly EP list, 31-day trim, saved)')
