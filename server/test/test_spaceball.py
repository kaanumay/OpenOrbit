"""Spaceball (spaceball.py; darkorbitwiki events/space-ball):
- on 4-4 the ball appears (model 442-444), cannot be destroyed, the world's alien AI leaves it alone;
- the company with the most damage of the last 10 s leads it to its portal to its X-5 (speed 1-3 by the lead; a tie stops it);
- a bot pilot's hit counts for its company; the bots near the ball shoot it;
- a goal: the score, "%COMPANY% has just scored a goal!", the cargo boxes at the portal (the wiki's prizes), the ball back to the middle;
- the day's winner company gets the next day's bonus (EP, cargo selling, bonus box).
No real save is used (temporary folder). Usage: python -I test_spaceball.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import event_calendar as CAL              # noqa: E402
import spaceball as SB                    # noqa: E402
from bot import ship as BG                # noqa: E402


def enc(msgs):
    for n, f in msgs:
        if n != 'LegacyModule':
            P.decode_message(P.encode_message(n, f))


def main():
    CAL.configure(['x', '--event=none,spaceball'])
    assert SB.active()
    w0, sent0, botship = TM.rate()                       # a manager with a real bot ship (on 2-1)
    pr = T.new_profile('sb', level=20, map_id=16)
    pr.d['pilot'].update(factionId=2)
    sh = T.shop(pr)
    sb = SB.Spaceball(pr, sh, log=lambda *a: None)
    w, sent = T.world(pr, 16)
    msgs = sb.attach(w)
    enc(msgs)
    assert msgs[0][0] == 'SpaceBallInitializeScoreCommand' and set(sb.goal_at) == {1, 2, 3}
    for _, fn in list(w.timers):
        fn()
    w.timers = []
    ball = sb.ball
    assert ball is not None and ball.id in w.npcs and ball.model in ('442', '443', '444')
    now = time.time()
    hp = ball.hp
    w.think(ball, now)                                      # the alien AI leaves it alone
    assert ball.mover.t1 <= now
    # the player's company (EIC) hits harder: the ball heads for the EIC portal
    sb.hit(2, 50000)
    sb.hit(1, 10000)
    sb.next_step = 0
    out = sb.tick(now)
    enc(out)
    assert sb.owner == 2 and sb.speed >= 2 and out and out[0][0] == 'SpaceBallUpdateSpeedCommand'
    gx, gy, _ = sb.goal_at[2]
    assert (ball.mover.x1, ball.mover.y1) == (gx, gy)
    ball.hp = 1
    sb.next_step = 0
    sb.tick(now)
    assert ball.hp == hp                                    # cannot be destroyed
    sb.hits.clear()
    sb.hit(1, 10000)
    sb.hit(3, 10000)
    sb.next_step = 0
    sb.tick(now)
    assert sb.owner == 0                                    # a tie stops it
    # a bot pilot's hit counts for its company
    botship.bot.k['company'] = 3
    ball.mover = type(ball.mover)(*botship.mover.pos(now))
    sb.hits.clear()
    BG.hit_npc(w, botship, ball, 20000, now, 1)
    assert sb.hits and sb.hits[-1][1] == 3
    # the bots near the ball shoot it
    w.npcs[botship.id] = botship
    import random
    random.seed(1)
    for _ in range(20):
        sb.bots(w, ball, now)
    assert botship.target == ball.id
    del w.npcs[botship.id]
    # a goal
    sb.hits.clear()
    sb.hit(2, 30000)
    ball.mover = type(ball.mover)(gx + 100, gy)
    sent.clear()
    sb.next_step = 0
    out = sb.tick(time.time())
    enc(out)
    assert any(m[0] == 'SpaceBallUpdateScoreCommand' and m[1]['factionId'] == 2 and m[1]['score'] == 1 for m in out)
    assert any(m[0] == 'LegacyModule' and 'msg_spaceball_company_scored' in m[1]['message'] for m in out)
    boxes = [h for h, b in w.boxes.items() if b['tip'] == 'FROM_SPACEBALL']
    assert len(boxes) == len(SB.D['prizes'])
    got = []
    w.grant_loot = lambda loot, n, *a, **k: got.append((loot, n)) or []
    h = next(h for h in boxes if w.boxes[h]['event']['contents'][0][0] == 'ammunition_laser_sab-50')
    w.hero = type(w.hero)(w.boxes[h]['x'], w.boxes[h]['y'])
    w.take_box(h)
    assert got == [('ammunition_laser_sab-50', 457)], got
    assert SB.state(pr)['scores']['2'] == 1 and sb.owner == 0
    # the day's winner: EIC led yesterday -> the bonus
    st = SB.state(pr)
    import datetime                                  # yesterday by the calendar (now - 86400 s is two days back after a DST change: SW3)
    st['day'] = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()     # (an older day gives no bonus: audit S6)
    SB.roll_day(pr, 2)
    assert pr.mods().get('ep', 0) >= 0.1 and st['scores'] == {'1': 0, '2': 0, '3': 0}
    print('OK: Spaceball (ball, AI off, lead and speed, tie, bot hits, bots shoot, goal, boxes, prize, day bonus)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
