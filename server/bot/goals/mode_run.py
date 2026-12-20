"""Mode run: event-specific and PvE modes (bot/modes.py). With the bot on, it picks the mode with the highest expected value among those it
can enter and pass, pays the cost (ticket, key, CPU), moves to the mode's map (leaving your map); when time is up it gets a reward
according to how far it got, then returns to base."""
from ..brain import Goal, target
from .. import catalog as K
from .. import modes as MD
from .. import abstract_sim as S


@target
class ModeRun(Goal):
    name = 'mod'
    permission = 'modes'
    min_sec = 3600 * 2

    def eligible(self, bot, b):
        if bot.level < 8:
            return False
        if b.now < bot.__dict__.get('_mode_next_check', 0):
            return bool(bot.__dict__.get('_mode_candidate'))
        bot._mode_next_check = b.now + 300                     # checks the mode list once every 5 minutes
        why = {m: m.wants(bot, b.now, b.y) for m in MD.candidates(bot, b.now)}
        own = [m for m, w in why.items() if w and w != 'value']       # a reason of its own comes before the best pay
        a = own or [m for m, w in why.items() if w]
        bot._mode_candidate = max(a, key=lambda m: MD.value(bot, m)) if a else None
        bot._mode_why = why.get(bot._mode_candidate)
        return bot._mode_candidate is not None

    def points(self, bot, b):
        return 0.7 + 0.5 * bot.o('ambition') + 0.3 * bot.o('rivalry') - 0.5 * bot.mood['fatigue'] + 0.2 * bot.mood['boredom']

    def start(self, bot, b):
        m = bot.__dict__.get('_mode_candidate')
        if m is not None and m.full(bot, b.y):                 # filled up since it was chosen: another mode may do (nothing was paid)
            bot.plan['finished'] = True
            bot._mode_candidate, bot._mode_next_check = None, 0
            return
        if m is None or not m.cost(bot):
            bot.plan['finished'] = True
            bot._mode_candidate, bot._mode_next_check = None, b.now + 1800   # could not enter: looks at other things for half an hour (so it does not idle)
            return
        why = bot.__dict__.get('_mode_why') or 'asked'      # 'asked': the enter_mode tool sent it
        ul, top, duration, reward = MD.run(bot, m, bot.r)
        bot.plan.update(mod=m.uid, why=why, ul=ul, top=top, duration=duration, reward=reward, end_time=b.now + duration)
        bot.k['mode_run'] = dict(bot.plan)                      # paid for: a restart mid-run settles it on load (settle), not lost
        bot._mode_candidate = None
        bot._mode_next_check = 0
        game_map = m.game_map
        if game_map:
            S.jump_to(bot, game_map, b.y)                 # the mode's map: leaves your map
        bot.event('entered_mode', mod=m.name)
        if why != 'value' and b.y is not None:
            b.y.log('   bots: %s enters %s (%s)' % (bot.name, m.name, why))

    def abstract(self, bot, dt, y):
        if bot.plan.get('finished') or y.now < bot.plan.get('end_time', 0):
            return
        settle(bot, bot.plan, y)
        if bot.game_map not in K.MAPS:
            S.jump_to(bot, K.ev(bot.company), y)
        bot.plan['finished'] = True

    def concrete(self, bot, g, w, now):
        return False

    def finished(self, bot, b):
        return bot.plan.get('finished', False)


def settle(bot, plan, y):
    """The run's reward (decided when it started: MD.run) and its record; from abstract at its end time, or from Manager.load for a run
    a restart interrupted (the ticket, key or CPU was already paid)."""
    bot.k.pop('mode_run', None)
    m = next((x for x in MD.modes() if x.uid == plan.get('mod')), None)
    if m is None:
        return
    o = plan.get('reward') or {}
    bot.reward('npc', y.speed(bot), ep=o.get('ep', 0), credits=o.get('credits', 0), uridium=o.get('uridium', 0), honor=o.get('honor', 0))
    m.finish(bot, plan['ul'], plan['top'], plan['duration'], bot.r)
    m.save(bot, plan['ul'], plan['top'], y.now)
    bot.ist('mode_run')
    bot.event('mode_done', mod=m.name, progress='%d/%d' % (plan['ul'], plan['top']))
