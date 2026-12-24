"""Alien mechanics when bots attack an alien (bot/ship.hit_npc, world.npc_summon, alien.on_hit / bot_abilities):
- Cubikon: when a bot hits it, it summons Protegits; the swarm spawns around the bot and attacks the bot (not the player);
- Battleray: while its helpers live, the bot cannot damage it either;
- Invoke XVI: the summon at the health threshold also on a bot's hit;
- reversed controls: if a bot triggers it, the far player's controls are not reversed;
- abilities against the bot: StreuneR's rocket, the Kamikaze Mimesis's blast, Strokelight's periodic summon against the bot;
- the player's hit as before: the Cubikon's swarm attacks the player.
No real save is used (temporary folder). Usage: python -I test_bot_mob.py
"""
import math, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T          # noqa: E402  (temporary save, profile, world)
from bot import ship as BG              # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import manager as MGR           # noqa: E402
import swarm as SW                       # noqa: E402

CUBIKON, BATTLERAY, INVOKE, STREUNER, KAMIKAZE, STROKELIGHT = '80', '115', '221', '85', 'event_kamikaze_mimesis', '320'


_REAL = time.time
_SHIFT = [0.0]
time.time = lambda: _REAL() + _SHIFT[0]           # the test's clock: fast-forwards over time


def advance_time(w, sec=20, step=1.0):
    """Fast-forward the clock by seconds and run the timers that are due in the world's order (delayed calls, the rocket's arrival)."""
    last = _SHIFT[0] + sec
    while _SHIFT[0] < last:
        _SHIFT[0] += step
        now = time.time()
        is_due = [t for t in w.timers if t[0] <= now]
        w.timers = [t for t in w.timers if t[0] > now]
        for _, fn in is_due:
            fn()
        SW.tick(w, now)                                # the Cubikon's swarm (world.step)


def rate():
    random.seed(5)
    pr = T.new_profile('mob', level=20, map_id=5)
    w, sent = T.world(pr, 5)
    package = dict(name='mob', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(3, 6, (0, 1, 0), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    b = y.bots[0]
    b.k['gear']['ship'] = 'ship_goliath'
    b.k['gear']['laser'] = {'equipment_weapon_laser_lf-3': 15}
    b.loadout_changed()
    hx, hy = w.hero_pos(time.time())
    bx, by = (2000 if hx > w.map_w / 2 else w.map_w - 2000), w.map_h / 2     # at the other end of the map: far from the player
    n = BG.BotShip(b, bx, by, time.time())
    w.npcs[n.id] = n
    b.body = n
    return w, sent, n


def mob(w, tip, n, aliens=300):
    bx, by = n.mover.pos(time.time())
    return w.spawn_npc_at(tip, bx + aliens, by)


def main():
    w, sent, n = rate()
    now = time.time()
    hx, hy = w.hero_pos(now)
    bx, by = n.mover.pos(now)

    # Cubikon: summons against the bot
    c = mob(w, CUBIKON, n)
    BG.hit_npc(w, n, c, 1000, now, 1)
    advance_time(w)
    child = [w.npcs[i] for i in c.children if i in w.npcs]
    assert child, 'the Cubikon did not summon Protegits when a bot hit it'
    for p in child:
        px, py = p.mover.pos(time.time())
        w.think(p, time.time())
        assert p.prey == ('b', n.id) and p.bot_target == n.id and not p.engaged, (p.prey, p.bot_target, p.engaged)
        assert math.hypot(px - bx, py - by) < math.hypot(px - hx, py - hy), ('the swarm spawned next to the player', (px, py), (bx, by), (hx, hy), n.mover.pos(time.time()))
    print('Cubikon: %d Protegits around the bot, attacking the bot: OK' % len(child))

    # Battleray: invulnerable while its helpers live
    br = mob(w, BATTLERAY, n, 500)
    BG.hit_npc(w, n, br, 1000, time.time(), 1)
    advance_time(w)
    assert br.children, 'the Battleray did not summon'
    hp = (br.hp, br.shield)
    BG.hit_npc(w, n, br, 50000, time.time(), 1)
    assert (br.hp, br.shield) == hp, 'the bot damaged the Battleray while its helpers lived'
    print('Battleray: invulnerable while its helpers live: OK')

    # Invoke XVI: summon at the health threshold
    inv = mob(w, INVOKE, n, 700)
    once = len(inv.children)
    inv.shield = 0
    BG.hit_npc(w, n, inv, int(inv.hp * 0.9), time.time(), 1)
    assert len(inv.children) > once and all(w.npcs[i].bot_target == n.id for i in inv.children if i in w.npcs)
    print('Invoke XVI: summon at the health threshold (against the bot): OK')

    # reversed controls: not applied to a far player
    import alien as ALN
    reverse = next(t for t, v in T.world_module.CFG['types'].items() if 'reverse_controls' in ALN.of(v))
    tk = mob(w, reverse, n, 900)
    tk.shield = 0
    BG.hit_npc(w, n, tk, int(tk.hp * 0.95), time.time(), 1)
    assert w.alien.mirror_end == 0, "the far player's controls were reversed"
    print('reversed controls (%s): not applied to the far player: OK' % T.world_module.CFG['types'][reverse]['name'])

    # abilities against the bot: rocket
    st = mob(w, STREUNER, n, 400)
    st.bot_target = n.id
    hp = n.hp + n.shield
    for _ in range(20):
        st.ab['rocket'] = 0
        w.alien.bot_abilities(st, time.time())
        advance_time(w)
        if n.hp + n.shield < hp:
            break
    assert n.hp + n.shield < hp, 'the StreuneR rocket did not damage the bot'
    print('StreuneR rocket against the bot: OK')

    # kamikaze: blows up at a nearby bot
    km = mob(w, KAMIKAZE, n, 50)
    km.bot_target = n.id
    hp = n.hp + n.shield
    w.alien.bot_abilities(km, time.time())
    assert km.id not in w.npcs and n.hp + n.shield < hp, 'the Kamikaze Mimesis did not blow up at the bot'
    print('Kamikaze Mimesis blew up at the bot: OK')

    # periodic summon against the bot
    sl = mob(w, STROKELIGHT, n, 600)
    sl.bot_target = n.id
    w.alien.bot_abilities(sl, time.time())
    assert sl.children and all(w.npcs[i].bot_target == n.id for i in sl.children if i in w.npcs)
    print("Strokelight's periodic summon against the bot: OK")

    # the player's hit: the swarm goes for the player
    c2 = w.spawn_npc_at(CUBIKON, hx + 400, hy)
    w.hit_npc(c2.id, 1000, 1)
    advance_time(w)
    child = [w.npcs[i] for i in c2.children if i in w.npcs]
    for p in child:
        w.think(p, time.time())
    assert child and all(p.engaged and p.bot_target is None for p in child)
    print("the player's hit: the Cubikon's swarm goes for the player: OK")
    aggro(w, n)
    print('OK: alien mechanics when bots attack')


def aggro(w, n):
    """Player report 2026-11-02: aliens almost never attacked bots, they always targeted the player."""
    now = time.time()
    hx, hy = w.hero_pos(now)
    # an attacking alien notices a nearby bot too (before, only the player's distance was looked at)
    m = mob(w, STREUNER, n)
    m.d = dict(m.d, aggressive=True)
    m.next_think = m.blocked = 0
    w.think(m, now)
    assert m.bot_target == n.id and not m.engaged, (m.bot_target, m.engaged)
    # while fighting the player the bot hits and the bot is closer: it turns to the bot
    m2 = mob(w, STREUNER, n, 200)
    m2.engaged, m2.bot_target = True, None
    BG.hit_npc(w, n, m2, 1, now, 1)
    assert m2.bot_target == n.id and BG.npc_to_bot(w, m2, now) and not m2.engaged
    # the player is closer: it continues with the player, the bot stays in mind
    m3 = w.spawn_npc_at(STREUNER, hx + 300, hy)
    m3.engaged = True
    BG.hit_npc(w, n, m3, 1, now, 1)
    assert m3.bot_target == n.id and not BG.npc_to_bot(w, m3, now) and m3.engaged
    print('alien target: a nearby bot is noticed, it attacks whichever of the player and the bot is closer: OK')


if __name__ == '__main__':
    main()
