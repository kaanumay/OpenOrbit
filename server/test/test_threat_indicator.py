"""Minimap threat indicator (0|n|w|<n>, the client's MapEventsAssemblyHelper.AssembleEnemyWarning, capped at 5): hostile bot ships
within THREAT_RADIUS count; a bot of the pilot's own company, a hidden or a far one does not; the value goes only when it changes.
No real save is used (temporary folder). Usage: python -I test_threat_indicator.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import world as WD                        # noqa: E402


def main():
    w, sent, n = TM.rate()
    pilot = w.p.d['pilot']
    now = time.time()
    hx, hy = w.hero_pos(now)
    pilot['factionId'], n.bot.k['company'] = 1, 2
    pilot['clanId'] = 0
    n.mover = type(n.mover)(hx + 800, hy)
    n.hidden = False
    assert w.threat_count(now) == 1, w.threat_count(now)
    n.bot.k['company'] = 1
    assert w.threat_count(now) == 0, 'a bot of the pilot\'s own company counted'
    n.bot.k['company'] = 2
    n.mover = type(n.mover)(hx + WD.THREAT_RADIUS + 500, hy)
    assert w.threat_count(now) == 0, 'a far bot counted'
    n.mover = type(n.mover)(hx + 800, hy)
    n.hidden = True
    assert w.threat_count(now) == 0, 'a cloaked bot counted'
    n.hidden = False
    w.is_group_member = lambda uid: uid == n.bot.uid
    assert w.threat_count(now) == 0, 'a group-member bot counted'
    w.is_group_member = lambda uid: False

    msgs = []
    w.send = lambda m: msgs.extend(m)
    w.threat_shown, w.next_threat = 0, 0.0
    w.threat_tick(now)
    w.next_threat = 0.0
    w.threat_tick(now)                                   # unchanged: nothing more
    assert [f['message'] for _, f in msgs] == ['0|n|w|1'], msgs
    n.bot.k['company'] = 1
    w.next_threat = 0.0
    w.threat_tick(now)
    assert [f['message'] for _, f in msgs][-1] == '0|n|w|0', msgs
    print('OK: threat indicator (enemy bot, own company, distance, cloak, sent on change)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
