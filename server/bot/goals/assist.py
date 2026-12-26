"""Assist: on a help call in chat (or a request by whisper), go to that map and attack the enemies. Who goes is decided by
manager.py (helpfulness, company, strength, relationship; in Advanced mode the LLM); this is chosen as a goal intent (brain.py).
A clan station's builder (clan_stations.go_to_station) uses it too: plan 'station' with the asteroid's point, where the ship flies and stays."""
import math

from ..brain import Goal, target
from .. import catalog as K
from .. import abstract_sim as S


@target
class Helping(Goal):
    name = 'assist'
    permission = 'assist'
    min_sec = 240

    def eligible(self, bot, b):
        n = bot.k.get('intent') or {}
        return n.get('target') == self.name and bool((n.get('plan') or {}).get('map'))

    def points(self, bot, b):
        return 0.3 + 0.5 * bot.o('helpfulness')

    def start(self, bot, b):
        plan = (bot.k.get('intent') or {}).get('plan') or {}
        bot.plan.update(plan)
        if not S.go(bot, plan['map'], b.y, b.now):
            bot.plan['finished'] = True

    def abstract(self, bot, dt, y):
        if S.journey(bot, y):
            return
        if K.map_npcs(bot.game_map):
            S.farm(bot, dt * 0.5, y)

    def concrete(self, bot, g, w, now):
        """If the one asking for help is this world's hero, go to them (fighting the enemy is in ship.py's PvP logic: as if hunting). A station
        builder flies to the asteroid and stays within its range (cbs.json range)."""
        if g.target is None and bot.plan.get('station') and 'x' in bot.plan:
            import cbs as CB
            nx, ny = g.mover.pos(now)
            if math.hypot(bot.plan['x'] - nx, bot.plan['y'] - ny) > CB.D['range'] * 0.5:
                from .. import ship as G
                G._go_to(w, g, bot.plan['x'] + bot.r.uniform(-150, 150), bot.plan['y'] + bot.r.uniform(-150, 150), now)
                return True
            return False
        if g.target is not None or bot.plan.get('name', '').lower() != str(w.p.d['pilot'].get('userName', '')).lower():
            return False
        hx, hy = w.hero_pos(now)
        nx, ny = g.mover.pos(now)
        if math.hypot(hx - nx, hy - ny) > 600:
            from .. import ship as G
            G._go_to(w, g, hx + bot.r.uniform(-250, 250), hy + bot.r.uniform(-250, 250), now)
            return True
        return False

    def finished(self, bot, b):
        return bot.plan.get('finished', False)
