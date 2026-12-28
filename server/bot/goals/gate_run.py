"""Gate run: enters a built Galaxy Gate and finishes the waves (bot/galaxy_gates.py). The bot first flies to its X-1, where the gate portals
stand next to the base (galaxy_gates.home_portal), and jumps in there when nobody is hitting it; it does not vanish from another map or in
the middle of a fight (player report, issue 79). While in a gate the bot is on the gate map (leaves your map); time and success depend on its
power; when done, the reward and the return to base."""
import math
import time

from ..brain import Goal, target
from .. import galaxy_gates as GT
from .. import catalog as K
from .. import abstract_sim as S

ENTRY_RANGE = 900           # it jumps in within this distance of its base (the gate portals stand around it: galaxy_gates.home_portal)


def travel(bot, y, now):
    """Abstract: flies to the run's entry map (bot.plan['entry']) -> True once it is there. No route: the run is given up."""
    if S.journey(bot, y, now):
        return False
    if bot.game_map == bot.plan.get('entry'):
        return True
    if not bot.en_route and not S.go(bot, bot.plan.get('entry'), y, now):
        bot.plan['finished'] = True
    return False


def concrete_entry(goal, bot, g, w, now):
    """Concrete: on the entry map, when nobody is hitting it, it flies to its base and jumps into the run there (goal.enter) -> True while it
    steers. On the way, or under fire, the body flies its route and fights as usual."""
    plan = bot.plan
    if plan.get('phase') != 'travel' or plan.get('finished'):
        return False
    if plan.get('entering'):
        return True
    if bot.en_route or bot.game_map != plan.get('entry') or any(now - t < 6 for t in g.attacker.values()):
        return False
    from .. import ship as BG, manager as MGR
    s = w.station
    if s:
        nx, ny = g.mover.pos(now)
        if math.hypot(s['posX'] - nx, s['posY'] - ny) > ENTRY_RANGE:
            BG._route(w, g, s['posX'], s['posY'], now, threshold=300)
            return True
    plan['entering'] = True
    w.send(BG.remove(w, g))
    y = MGR.ACTIVE

    def jump(now=None):
        if bot.plan is plan and not plan.get('finished'):     # a new goal meanwhile: no jump
            goal.enter(bot, y, now or time.time())
    if y is not None:
        BG.bots_do(y, bot, jump)
    else:
        jump()
    return True


@target
class GateRun(Goal):
    name = 'gate'
    permission = 'gate'
    min_sec = 3600 * 3          # does not switch to other work while in a gate

    def eligible(self, bot, b):
        return bot.level >= 10 and GT.can_run(bot) is not None

    def points(self, bot, b):
        from .. import passes as PASS
        p = 0.9 + 0.4 * bot.o('ambition') + 0.2 * bot.o('rivalry') - 0.5 * bot.mood['fatigue']
        if GT.on_day(bot, 'gg_double_reward'):
            p += 0.25                                     # everyone runs gates on the double day
        elif GT.double_day_soon(b.now) and bot.o('patience') > 0.55 and bot.o('ambition') > 0.5:
            p -= 0.7                                      # tomorrow it pays twice: the built gate waits
        return p + (0.2 if PASS.wanted_gates(bot) & set(GT.state(bot)['built']) else 0)      # a Season Pass quest asks for it

    def start(self, bot, b):
        k = GT.can_run(bot)
        success, duration = GT.run_result(bot, k, bot.r)
        bot.plan.update(gate=k, success=success, duration=duration, phase='travel', entry=K.ev(bot.company))
        if not GT.GATES[k].get('map'):
            self.enter(bot, b.y, b.now)
        elif not S.go(bot, bot.plan['entry'], b.y, b.now):
            bot.plan['finished'] = True

    def enter(self, bot, y, now):
        """At the gate portal: the run starts (the gate map: leaves your map)."""
        k = bot.plan['gate']
        bot.plan.update(phase='run', end_time=now + bot.plan['duration'])
        game_map = GT.GATES[k].get('map')
        if game_map:
            S.jump_to(bot, game_map, y, now)
        bot.event('entered_gate', gate=GT.GATES[k]['name'])

    def abstract(self, bot, dt, y):
        if bot.plan.get('finished'):
            return
        if bot.plan.get('phase') == 'travel':
            if travel(bot, y, y.now):
                self.enter(bot, y, y.now)
            return
        if y.now < bot.plan.get('end_time', 0):
            return
        k = bot.plan.get('gate')
        st = GT.state(bot)
        if k in st['built']:
            st['built'].remove(k)
            st['part'].pop(k, None)
        if k == 'kronos':
            st['kronos'] = 0
        if bot.plan.get('success'):
            GT.grant_reward(bot, k, y.speed(bot))
            GT.record_duration(bot.k, k, bot.plan.get('duration') or 0)
        else:
            bot.ist('gate_lost')
            bot.event('gate_lost', gate=GT.GATES[k]['name'])
        S.jump_to(bot, K.ev(bot.company), y)                 # the gate's exit: X-1
        bot.plan['finished'] = True

    def concrete(self, bot, g, w, now):
        return concrete_entry(self, bot, g, w, now)

    def finished(self, bot, b):
        return bot.plan.get('finished', False)
