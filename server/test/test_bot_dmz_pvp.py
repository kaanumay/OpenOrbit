"""DMZ rules between the pilot and bot ships (player report 2026-11-04; the client's FAQ dmz_main_p, fandom Demilitarized zone):
an enemy can be attacked from inside one's own DMZ, a ship that fights (pilot or alien) has no DMZ protection, an attack begun outside
runs on when the target flees into its DMZ, and a DMZ protects only on its own company's maps.
No real save is used (temporary folder). Usage: python -I test_bot_dmz_pvp.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
from bot import ship as BG              # noqa: E402

STREUNER = '85'


def main():
    w, sent, n = TM.rate()                       # 2-1: EIC's map
    pilot = w.p.d['pilot']
    g = w.peace_gates(2)[0]
    gx, gy = g['x'], g['y']
    now = time.time()

    # the pilot (EIC) at its own portal attacks an MMO bot just outside: allowed (before: "Demilitarized zone")
    pilot['factionId'] = 2
    w.hero = type(w.hero)(gx, gy)
    n.bot.k['company'] = 1
    n.mover = type(n.mover)(gx + 1500, gy)
    assert w.in_pvp_peace(gx, gy), 'the pilot is not in its DMZ'
    assert BG.attack_error(w, n, now) == [], BG.attack_error(w, n, now)
    # the MMO bot on EIC's portal has no protection either (enemy company's map)
    n.mover = type(n.mover)(gx, gy)
    assert BG.attack_error(w, n, now) == [], 'an enemy bot was protected on a foreign portal'
    print('attack from inside one\'s own DMZ, enemy bot on a foreign portal: ok')

    # an EIC bot at its own portal: protected while it does not fight; shooting an alien or a pilot voids it
    pilot['factionId'] = 3
    w.hero = type(w.hero)(gx + 1500, gy)
    n.bot.k['company'] = 2
    n.target = None
    n.__dict__.pop('attack_until', None)
    assert 'peacearea' in str(BG.attack_error(w, n, now)), 'a bot at peace in its DMZ was attackable'
    alien = w.spawn_npc_at(STREUNER, gx + 200, gy)
    n.target = alien.id
    assert BG.attack_error(w, n, now) == [], 'a bot shooting aliens in its DMZ was protected'
    n.target = None
    n.attack_until = now + 5
    assert BG.attack_error(w, n, now) == [], 'a bot that just fired was protected'
    assert 'peacearea' in str(BG.attack_error(w, n, now + 6)), 'the protection did not come back after the fight'
    # an attack begun outside runs on into the DMZ; a new one does not start there
    w.attacking, w.target = True, n.id
    assert BG.attack_error(w, n, now + 6) == [], 'the chase stopped at the DMZ'
    w.attacking = False
    assert 'peacearea' in str(BG.attack_error(w, n, now + 6))
    print('bot DMZ void while fighting, chase runs on: ok')

    # the bot attacks the pilot: the pilot's DMZ protects only while the pilot does not fight
    pilot['factionId'] = 2
    n.bot.k['company'] = 1
    w.hero = type(w.hero)(gx, gy)
    n.mover = type(n.mover)(gx + 400, gy)
    w.invuln_until, w.invulnerable, w.running = 0, False, True
    w.attacking, w.attack_until = False, 0
    assert not BG.can_attack_player(w, n, w, now + 6), 'the bot attacked a pilot at peace in the DMZ'
    w.attacking = True
    assert BG.can_attack_player(w, n, w, now + 6), 'a fighting pilot was protected from the bot'
    w.attacking = False
    n.target, n.chase, n.attack_until = w.hid, w.hid, now + 11
    assert BG.can_attack_player(w, n, w, now + 6), 'the bot\'s chase stopped at the pilot\'s DMZ'
    print('pilot DMZ against bots: ok')

    # bot against bot: only the target's zone and its fight count
    other = MGR_bot(n)
    if other is not None:
        m = BG.BotShip(other, gx, gy, now)
        w.npcs[m.id] = m
        other.k['company'], n.bot.k['company'] = 2, 1
        other.k['clan'] = n.bot.k['clan'] = None
        n.target = None
        n.mover = type(n.mover)(gx + 300, gy)
        assert not BG.can_attack_bot(w, n, m, now + 20), 'a bot at peace in its DMZ was attacked by a bot'
        m.attack_until = now + 25
        assert BG.can_attack_bot(w, n, m, now + 20), 'a fighting bot was protected from a bot'
        print('bot against bot: ok')
    print('OK: DMZ rules between the pilot and bots')


def MGR_bot(n):
    """Another bot of the roster (a second pilot for bot-vs-bot)."""
    return next((b for b in BG.MGR.ACTIVE.bots if b is not n.bot), None)


if __name__ == '__main__':
    main()
