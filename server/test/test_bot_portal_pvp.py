"""Portal lock during PvP for bots (player report: bots jumped through the portals of 4-4, 4-5 ... in the middle of a fight): the pilot's rule
(world.pvp_portal_lock) holds for bot ships too.
- war map (4-X): no jump within 5 s of the last PvP shot fired or taken; the bot waits at the portal and fires back while it is hit;
- 4-5: the portals to the pirate maps stay open; other maps: no lock; an alien's hit does not lock;
- the jump CPU does not work in combat.
No real save is used (temporary folder). Usage: python -I test_bot_portal_pvp.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import map_links as H                     # noqa: E402
from bot import abstract_sim as S         # noqa: E402
from bot import extras as EX              # noqa: E402
from bot import ship as BG                # noqa: E402

STREUNER = '85'


def main():
    w, sent, n = TM.rate()
    b, jumps = n.bot, []
    type(b).level = property(lambda self: 20)                    # may enter every map
    BG.bots_do = lambda y, bot, fn: fn()
    S.jump_to = lambda bot, target, y, now=None: jumps.append(target)
    BG.can_attack_player = lambda *a, **k: True
    ids = {v: k for k, v in H.NAMES.items()}

    def dock(name, prefix):
        """A fresh bot ship at a portal of this map whose waiting time is over -> (ship, target map)."""
        w.map_id = str(ids[name])
        g = next(g for g in H.gates(w.map_id, b.company) if H.name(g['target']).startswith(prefix))
        m = BG.BotShip(b, g['x'], g['y'], time.time() - 60)
        m.portal_time = time.time() - 1
        w.npcs.clear()
        w.npcs[m.id] = m
        b.body, b.en_route = m, [g['target']]
        jumps.clear()
        return m, g['target']

    # taken from the pilot
    for name in ('4-1', '4-4'):
        m, target = dock(name, '')
        now = time.time()
        w.target, w.attacking = m.id, True
        assert BG.was_hit(w, m) and m.last_pvp >= now
        BG.portala(w, m, now, urgent=True)
        assert m.alive and not jumps, 'jumped under attack on %s' % name
        BG.portala(w, m, m.last_pvp + 5.1, urgent=True)
        assert jumps == [target] and not m.alive, 'did not jump after the lock on %s' % name
    print('war map: waits 5 s after a hit taken, then jumps: ok')

    # fired at the pilot (a hit) and at another bot (both sides)
    m, target = dock('4-4', '')
    now = time.time()
    w.hurt_hero(1, killer=m, source_asset=True, now=now)
    BG.portala(w, m, now + 4.9)
    assert m.alive and not jumps
    other = BG.BotShip(BG.MGR.ACTIVE.bots[1], 5000, 5000, now)
    w.npcs[other.id] = other
    m.last_pvp = 0
    BG.bot_damage(w, other, 1, m.id, now, killer_bot=b)
    assert m.last_pvp == other.last_pvp == now
    print('war map: its own shots lock the portal too: ok')

    # an alien's hit is no PvP
    m, target = dock('4-4', '')
    alien = w.spawn_npc_at(STREUNER, 5000, 5000)
    BG.bot_damage(w, m, 1, alien.id, time.time(), npc=alien)
    assert m.last_pvp == 0
    BG.portala(w, m, time.time(), urgent=True)
    assert jumps == [target]
    print('an alien does not lock the portal: ok')

    # 4-5: the pirate portal is open, X-5 is not; an ordinary map has no lock
    for name, prefix, open_ in (('4-5', '5-', True), ('4-5', '2-', False), ('2-3', '', True)):
        m, target = dock(name, prefix)
        m.last_pvp = now = time.time()
        BG.portala(w, m, now, urgent=True)
        assert (jumps == [target]) is open_, (name, H.name(target), jumps)
    print('4-5 pirate portal and ordinary maps open, 4-5 -> X-5 locked: ok')

    # fleeing to a locked portal: fires back from there while it is hit, then holds fire
    m, target = dock('4-4', '')
    m.shelter = 'portal'
    now = m.last_pvp = m.attacker[w.hid] = time.time()
    assert BG.flee(w, m, now) and m.alive and m.target == w.hid, m.target
    assert BG.flee(w, m, now + 4) and m.alive and m.target is None
    assert BG.flee(w, m, now + 5.1) and jumps
    print('fleeing to a locked portal: fires back, then waits and jumps: ok')

    # jump CPU
    m, target = dock('2-3', '')
    b.en_route = [target, 0, 5]
    m.portal_time = 0
    EX.jump, EX.use = (lambda bot, t: 'cpu'), (lambda bot, c: True)
    m.last_damage = now = time.time()
    BG.portala(w, m, now)
    assert m.alive and not jumps, 'the jump CPU worked in combat'
    BG.portala(w, m, now + 5.1)
    assert jumps == [5]
    print('jump CPU: not in combat: ok')
    print('OK: portal lock during PvP for bots')


if __name__ == '__main__':
    main()
