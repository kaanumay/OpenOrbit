"""Group: after joining a group, go to the leader's map (or the group player's map) and hunt next to them; attacks what the leader attacks.
Acceptance is in society.invitations (this goal gets stronger as an intent). In a group with a human player the group order holds
(group_orders.py: brain.decision keeps this goal while it lasts): the bot goes to the order's map, hunts the ordered aliens next to the
player and follows the player from map to map. In a bot-only group it is chosen while commitment lasts, after which the bot may get bored
and leave."""
import math

from ..brain import Goal, target
from .. import catalog as K
from .. import abstract_sim as S
from .. import group_orders as GO


def leader(bot):
    """The person to follow in the group (human player first, otherwise the leader) -> community.Person or None."""
    import group as GR
    import community as TP
    g = GR.group_of(bot.uid)
    if g is None:
        return None
    # a bot member from the pack's cached directory; community.all_() builds the whole server's directory (O(pack)) and ran for every
    # grouped bot at every decision and abstract step (1500 bots: the bot lock's mean hold per tick 150 -> 86 ms, audit 2026-11-22)
    bots = TP.BOTS() if TP.BOTS is not None else {}
    get = lambda u: bots[u] if u in bots else TP.find(uid=u)
    members = [get(u) for u in g.members if u != bot.uid]
    members = [k for k in members if k is not None and k.session is not None]
    human = [k for k in members if k.uid < 1800000000 or k.uid >= 1900000000]
    if not human and g.leader == bot.uid:
        return None                                       # it leads a bot group: the others follow it, it plays on
    return (human or [get(g.leader)] or [None])[0] if (human or members) else None


@target
class Group(Goal):
    name = 'group'
    permission = 'group'
    min_sec = 300

    def eligible(self, bot, b):
        return leader(bot) is not None and bot.__dict__.get('order_break', 0) <= bot.hour()   # not during a break (group_orders.on_break)

    def points(self, bot, b):
        return 0.5 + 0.4 * bot.o('sociability') + 0.3 * bot.o('loyalty')

    def start(self, bot, b):
        o = GO.active(bot, b.y)
        if o is not None:
            bot.plan['order_t'] = o.get('t', 0)
            if o.get('aliens'):
                bot.plan['tip'] = o['aliens'][0]        # ship.go_hunt prefers this type when it hunts on its own
        self._head_to(bot, b.y, b.now)

    def _target_map(self, bot, y=None):
        """Where to be: the group order's map (group_orders.destination) or the leader's map."""
        o = GO.active(bot, y)
        if o is not None:
            m = GO.destination(bot, o)
            if m:
                return m
        k = leader(bot)
        return int(k.profile.d['position'].get('mapId', bot.game_map)) if k is not None else None

    def _head_to(self, bot, y, now=None):
        k = leader(bot)
        if k is None:
            bot.plan['finished'] = True
            return
        m = self._target_map(bot, y)
        bot.plan.update(leader=k.uid, map=m)
        if m and m in K.MAPS and K.can_enter(m, bot.company, bot.level):     # already there: S.go clears a stale route
            S.go(bot, m, y, now)

    def abstract(self, bot, dt, y):
        if S.journey(bot, y):
            return
        k = leader(bot)
        if k is None:
            bot.plan['finished'] = True
            return
        if self._target_map(bot, y) != bot.game_map:
            self._head_to(bot, y)
            return
        o = GO.active(bot, y)
        wanted = [t for t in (o or {}).get('aliens') or [] if t in GO.map_types(bot.game_map)]
        S.farm(bot, dt, y, wanted[0] if wanted else None)

    def concrete(self, bot, g, w, now):
        """Stay next to the leader; if the leader is this world's hero and is attacking, attack its target; otherwise, with a group order,
        hunt the ordered aliens near the leader."""
        uid = bot.plan.get('leader')
        if uid != w.hid or w.hero_dead:
            return False
        if bot.en_route:
            return False                                  # on its way to the order's map: the portal flight (ship.think) goes on
        if w.attacking and w.target in w.npcs and w.npcs[w.target].bot is None:
            g.target = w.target
        o = GO.active(bot)
        if g.target is None and o is not None and o.get('aliens'):
            hx, hy = w.hero_pos(now)
            wanted = set(o['aliens'])
            nearby = [(math.hypot(hx - p[0], hy - p[1]), u) for u, m in list(w.npcs.items())
                      if m.bot is None and m.alive and m.tip in wanted and not getattr(m, 'hidden', False)
                      for p in (m.mover.pos(now),)]
            nearby = [x for x in nearby if x[0] < GO.NEAR_HERO]
            if nearby:
                g.target = min(nearby)[1]
                return False                              # ship.think approaches and fires (same as any target)
        from .. import ship as G
        if g.target is None and G.is_gate_world(w):        # gate filler: to the alien nearest to the hero (clears the wave together)
            hx, hy = w.hero_pos(now)
            nearby = [(math.hypot(hx - p[0], hy - p[1]), u) for u, m in list(w.npcs.items())
                     if m.bot is None and m.alive for p in (m.mover.pos(now),)]
            nearby = [x for x in nearby if x[0] < 2200]
            if nearby:
                g.target = min(nearby)[1]
        hx, hy = w.hero_pos(now)
        nx, ny = g.mover.pos(now)
        if g.target is None and math.hypot(hx - nx, hy - ny) > K.COMBAT['laser_range']:
            from .. import ship as G
            G._go_to(w, g, hx + bot.r.uniform(-300, 300), hy + bot.r.uniform(-300, 300), now)
            return True
        return False

    def finished(self, bot, b):
        if leader(bot) is None:
            return True
        if GO.active(bot, b.y) is not None:
            return False                                  # the order holds until the player says otherwise
        return bot.plan.get('finished', False)
