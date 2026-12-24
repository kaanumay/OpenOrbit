"""Spaceball: pilots who like it sign up for the running match, fly to 4-4 and shoot the ball to their company's portal until the match ends
(server/spaceball.py; on the player's map bot/tactics.py spaceball_bots steers them). At most data 'squad' pilots per company, fewer in a
small population."""
import spaceball as SB
from ..brain import Goal, target
from .. import abstract_sim as S
from .. import catalog as K

ONLINE_SHARE = 0.25               # at most this share of a company's online pilots plays at the same time (at least MIN_SQUAD)
MIN_SQUAD = 2


def keen(bot, start):
    """Whether this pilot feels like playing the match that began at start: decided once per match, by personality."""
    if bot.__dict__.get('sb_match', (None,))[0] != start:
        want = 0.3 + 0.3 * bot.o('sociability') + 0.25 * bot.o('rivalry') + 0.15 * bot.o('aggression')
        bot.sb_match = (start, bot.r.random() < want)
    return bot.sb_match[1]


def has_room(bot, y):
    """Whether the company's squad has a free place."""
    mates = [x for x in y.bots if x.online and x.company == bot.company]
    playing = sum(1 for x in mates if x is not bot and x.target is not None and x.target.name == SB.EVENT)
    return playing < min(SB.MATCH['squad'], max(MIN_SQUAD, int(len(mates) * ONLINE_SHARE)))


@target
class Spaceball(Goal):
    name = SB.EVENT
    permission = 'event'
    urgent = True                 # the match does not wait for the alien hunt to end

    def eligible(self, bot, b):
        m = SB.match(b.now)
        if m is None or b.y is None or not keen(bot, m[0]) or (bot.target is not None and bot.target.name == 'duel'):
            return False
        home = SB.D['map']
        return K.can_enter(home, bot.company, bot.level) and bool(K.route(bot.game_map, home, bot.company, bot.level)) and has_room(bot, b.y)

    def points(self, bot, b):
        return 2.0                                    # it has made up its mind (keen)

    def start(self, bot, b):
        m = SB.match(b.now)
        bot.plan.update(map=SB.D['map'], min=max(0, m[1] - b.now) if m else 0)      # committed until the match ends
        S.go(bot, SB.D['map'], b.y, b.now)

    def _return(self, bot, y, now):
        """Shot down or driven off the map: flies back."""
        if not bot.en_route and bot.game_map != SB.D['map'] and SB.active(now) and not S.go(bot, SB.D['map'], y, now):
            bot.plan['finished'] = True

    def abstract(self, bot, dt, y):
        self._return(bot, y, y.now)
        if not S.journey(bot, y):
            S.farm(bot, dt, y)                        # off the player's map only its result counts (spaceball.scorer)

    def concrete(self, bot, g, w, now):
        from .. import manager as MGR
        self._return(bot, MGR.ACTIVE, now)
        return False                                  # the body flies its route and fires at the ball

    def finished(self, bot, b):
        return bot.plan.get('finished', False) or not SB.active(b.now)
