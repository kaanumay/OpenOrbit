"""Aliens while the bot is in a protected zone (bot/ship.npc_to_bot): like the player's rule (world.npc_retaliating, 2026-11-03), if the
bot keeps fighting in the zone (its target is a live ship) every alien chasing it attacks; if it is not fighting (it fled, no target)
they all let go. Outside the zone a helper attacks.
No real save is used (temporary folder). Usage: python -I test_bot_safe.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
from bot import ship as BG              # noqa: E402

STREUNER = '85'


def main():
    w, sent, n = TM.rate()
    g = w.peace_gates()[0]                       # the portal's safe zone
    sx, sy = g['x'], g['y']
    now = time.time()
    n.mover = type(n.mover)(sx, sy)              # the bot is in the portal's safe zone
    assert w.in_peace(*n.mover.pos(now)), 'bot is not in the safe zone'

    victim = w.spawn_npc_at(STREUNER, sx + 150, sy)
    BG.hit_npc(w, n, victim, 10, now, 1)
    n.target = victim.id                            # the bot keeps fighting in the zone
    assert victim.bot_target == n.id
    assert BG.npc_to_bot(w, victim, time.time() + 1) and victim.bot_target == n.id, 'the alien hit by the fighting bot let go in the zone'
    is_helping = w.spawn_npc_at(STREUNER, sx + 250, sy)
    is_helping.bot_target = n.id                    # a summoned helper (alien helper attack): the bot did not hit it but it chases
    assert BG.npc_to_bot(w, is_helping, time.time() + 1) and is_helping.bot_target == n.id, 'the helper chasing the fighting bot let go'
    print('every alien chasing a bot that fights in the zone attacks: ok')

    n.target = None                                 # it stopped attacking (fled)
    hp = n.hp + n.shield
    for m in (victim, is_helping):
        assert not BG.npc_to_bot(w, m, time.time() + 2) and m.bot_target is None, 'attacks a non-fighting bot in the zone'
    assert n.hp + n.shield == hp
    print('all let go of a non-fighting bot in the zone: ok')

    dis = w.spawn_npc_at(STREUNER, 2000, 2000)
    t2 = BG.BotShip(n.bot, 2300, 2000, time.time())
    w.npcs[t2.id] = t2
    assert not w.in_peace(2300, 2000)
    dis.bot_target = t2.id
    assert BG.npc_to_bot(w, dis, time.time() + 1) and dis.bot_target == t2.id, 'the helper did not attack outside the zone'
    print('helper attacks outside the zone: ok')
    print('OK: aliens vs the bot in a safe zone')


if __name__ == '__main__':
    main()
