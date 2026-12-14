"""Bot jumping through a portal keeps its HP, shield and cooldowns (player report 2026-11-02: a jump refilled the bot's HP).
Regenerates only for the time away; after death the next ship is repaired. No real save (temporary folder).
Usage: python -I test_bot_portal_carry.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
from bot import ship as BG              # noqa: E402
from bot import abstract_sim as S       # noqa: E402
from bot import manager as MGR          # noqa: E402


def main():
    w, sent, n = TM.rate()
    b = n.bot
    b.k['gear']['shield'] = {'equipment_generator_shield_sg3n-b02': 6}
    b.loadout_changed()
    d = b.value()
    assert d['shield'] > 0
    now = time.time()
    n.hp, n.shield, n.last_damage = d['hp'] * 0.3, 0, now
    n.cd_ish, n.rocket_ready = now + 60, now + 3
    BG.remove(w, n)

    m = BG.BotShip(b, 5000, 5000, now)
    BG.resume(m, now)
    assert abs(m.hp - d['hp'] * 0.3) < 1 and m.shield == 0, (m.hp, m.shield)
    assert m.cd_ish == now + 60 and m.rocket_ready == now + 3 and m.last_damage == now
    print('HP, shield and cooldowns carry over the jump: ok')

    BG.remove(w, m)
    later = now + BG.COMBAT_SEC + 10
    k = BG.BotShip(b, 5000, 5000, later)
    BG.resume(k, later)
    idle = 10                                    # 18 s away, the first COMBAT_SEC (8) after the last hit still in combat
    assert abs(k.hp - d['hp'] * (0.3 + BG.REGEN_RATE * idle)) < d['hp'] * 0.01, (k.hp, d['hp'])
    assert abs(k.shield - d['shield'] * 2 * BG.REGEN_RATE * idle) < d['shield'] * 0.01, (k.shield, d['shield'])
    print('regenerates only for the time away: ok')

    BG.remove(w, k)
    with MGR.ACTIVE.lock:
        S.death(b, MGR.ACTIVE, now=later)
    r = BG.BotShip(b, 5000, 5000, later)
    BG.resume(r, later)
    assert r.hp == d['hp'] and r.shield == d['shield'] and not hasattr(r, 'cd_ish')
    print('after death the ship is repaired: ok')
    print('OK: bot portal carry')


if __name__ == '__main__':
    main()
