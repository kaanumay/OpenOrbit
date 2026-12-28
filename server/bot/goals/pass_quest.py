"""Pass quest: flies out for an open Battle Pass or Season Pass quest (passes.py) that can be finished on purpose: the aliens it asks for (event
aliens too) or a map it has to be played on. The others fill up on the side, whatever the bot does."""
from ..brain import Goal, target
from .. import abstract_sim as S
from .. import catalog as K
from .. import passes as PASS


@target
class PassQuest(Goal):
    name = 'pass'
    permission = 'event'
    min_sec = 600

    def eligible(self, bot, b):
        from .. import weapons as WP
        return bool(bot.k.get('season')) and WP.has_laser(bot) and PASS.wish(bot, b.y) is not None

    def points(self, bot, b):
        w = PASS.wish(bot, b.y)
        # behaviour: between a quest (0.45-1.15) and grinding (0.35-1.15); a quest nearly done or an event about to be missed pulls more
        p = 0.35 + 0.3 * bot.o('ambition') + 0.25 * min(1.0, w['score'] / 2.0) + (0.2 if bot.archetype == 'quester' else 0)
        return p * (1 - 0.4 * bot.mood['fatigue']) * (1 - 0.3 * bot.mood['boredom'])

    def start(self, bot, b):
        from .quest import pick_map
        w = PASS.wish(bot, b.y)
        if w is None:
            bot.plan['finished'] = True
            return
        m = pick_map(bot, w['maps'], w['types'], b.y)
        tip = next((v['tip'] for v, _ in K.map_npcs(m) if v['tip'] in w['types']), None)
        if tip is None and w['types']:                    # an event alien: it spawns there while the event lasts
            from .. import events as EV
            tip = next(iter(sorted(EV.event_types(bot, m) & set(w['types']))), None)
        bot.plan.update(pass_quest=w['quest'], map=m, tip=tip)
        if not S.go(bot, m, b.y, b.now):
            bot.plan['finished'] = True

    def abstract(self, bot, dt, y):
        if S.journey(bot, y):
            return
        m = bot.plan.get('map')
        if bot.game_map != m:                             # repaired at its base, thrown elsewhere: back there
            if not S.go(bot, m, y):
                bot.plan['finished'] = True
            return
        S.farm(bot, dt, y, target_kind=bot.plan.get('tip'))

    def finished(self, bot, b):
        return bot.plan.get('finished', False) or bot.plan.get('pass_quest') not in {(w, q) for w, _, q in PASS.quests(bot)}
