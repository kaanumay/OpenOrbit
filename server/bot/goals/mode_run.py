"""Mode run: event-specific and PvE modes (bot/modes.py). With the bot on, it picks the mode with the highest expected value among those it
can enter and pass, flies to the mode's entry map (an event gate's X-n, otherwise its X-1), pays the cost (ticket, key, CPU) there and moves to the
mode's map (leaving your map; it does not vanish from another map or mid-fight: issue 79); when time is up it gets a reward
according to how far it got, then returns to base."""
from ..brain import Goal, target
from .. import catalog as K
from .. import modes as MD
from .. import abstract_sim as S
from . import gate_run as GR


def entry_map(bot, m):
    """The map a mode is entered from: an event gate's own entry (data/event_gates.json "entry": X-1, X-4, X-7, X-8) in the bot's company;
    the other modes from its base X-1 (adaptation: their data names no entry map)."""
    e = (getattr(m, 'g', None) or {}).get('entry')
    if isinstance(e, str) and e.startswith('X-'):
        ids = {v: k for k, v in K.H.NAMES.items()}
        x = ids.get('%d-%s' % (bot.company, e[2:]))
        if x in K.MAPS:
            return x
    return K.ev(bot.company)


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
        entry = entry_map(bot, m) if m is not None else None
        if m is None or not m.affordable(bot) or K.route(bot.game_map, entry, bot.company, bot.level) is None:
            bot.plan['finished'] = True
            bot._mode_candidate, bot._mode_next_check = None, b.now + 1800   # could not enter: looks at other things for half an hour (so it does not idle)
            return
        # on its way it already counts as inside (Mod.inside): its place is not given away. 'asked': the enter_mode tool sent it
        bot.plan.update(mod=m.uid, why=bot.__dict__.get('_mode_why') or 'asked', phase='travel', entry=entry)
        bot._mode_candidate = None
        bot._mode_next_check = 0
        if not m.game_map:
            self.enter(bot, b.y, b.now)
        else:
            S.go(bot, entry, b.y, b.now)                     # to the mode's entry map first (gate_run.travel)

    def enter(self, bot, y, now):
        """At the entry: pays the cost (ticket, key, CPU) and the run starts (the mode's map: leaves your map)."""
        m = next((x for x in MD.modes() if x.uid == bot.plan.get('mod')), None)
        if m is None or not m.cost(bot):
            bot.plan['finished'] = True
            bot._mode_next_check = now + 1800
            return
        ul, top, duration, reward = MD.run(bot, m, bot.r)
        bot.plan.update(phase='run', ul=ul, top=top, duration=duration, reward=reward, end_time=now + duration)
        bot.k['mode_run'] = dict(bot.plan)                      # paid for: a restart mid-run settles it on load (settle), not lost
        game_map = m.game_map
        if game_map:
            S.jump_to(bot, game_map, y, now)                # the mode's map: leaves your map
        bot.event('entered_mode', mod=m.name)
        why = bot.plan.get('why', 'value')
        if why != 'value' and y is not None:
            y.log('   bots: %s enters %s (%s)' % (bot.name, m.name, why))

    def abstract(self, bot, dt, y):
        if bot.plan.get('finished'):
            return
        if bot.plan.get('phase') == 'travel':
            if GR.travel(bot, y, y.now):
                self.enter(bot, y, y.now)
            return
        if y.now < bot.plan.get('end_time', 0):
            return
        settle(bot, bot.plan, y)
        if bot.game_map not in K.MAPS:
            S.jump_to(bot, K.ev(bot.company), y)
        bot.plan['finished'] = True

    def concrete(self, bot, g, w, now):
        return GR.concrete_entry(self, bot, g, w, now)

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
