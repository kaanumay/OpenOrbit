"""Map events (user request 2026-11-16): while the Spaceball runs every bot that can enter 4-4 goes there (it shoots the ball, bot/ship and
spaceball.bots); while Hitac runs most bots (75%) hunt on its maps (X-2..X-8: its aliens and the Mothership appear there); other map events
(Curcubitor, Agatus, Valentine ...) take more than half of them (60%). Who goes is decided once per bot, event and day (a stable roll, so a
bot does not flip between the event and grinding). The goal is urgent: it breaks a grinding / shopping commitment (not a gate or mode run).
On an event map the bot grinds as usual (S.farm): the event aliens are in its target list (bot/events.event_types)."""
import time
import zlib

from ..brain import Goal, target
from .. import catalog as K
from .. import abstract_sim as S

SHARE = {'spaceball': 1.0, 'hitac': 0.75}
OTHER_SHARE = 0.6


def _spaceball():
    try:
        import spaceball as SB
        return SB if SB.active() else None
    except Exception:
        return None


def _map_events(now):
    """The active events that put aliens on map classes -> [(event key, [map classes])]."""
    try:
        import event_maps as EM
        out = {}
        for k, s in EM.specs(now):
            out.setdefault(k, set()).update(s.get('maps') or [])
        return [(k, sorted(v)) for k, v in out.items() if v]
    except Exception:
        return []


def _joins(bot, key, share):
    """A stable decision per bot, event and day."""
    day = time.strftime('%Y-%m-%d')
    return (zlib.crc32(('%s|%s|%s' % (bot.name, key, day)).encode()) % 1000) / 1000.0 < share


def pick(bot, b):
    """The event map this bot goes to now -> (event key, map id) or None."""
    if not bot.permission.get('event', True):
        return None
    SB = _spaceball()
    if SB is not None:
        m = int(SB.D.get('map') or 0)
        m = m if m else next((x for x in K.MAPS if K.H.name(x) == '4-4'), 0)
        if m and K.can_enter(m, bot.company, bot.level) and _joins(bot, 'spaceball', SHARE['spaceball']):
            return 'spaceball', m
    for key, classes in _map_events(b.now):
        if not _joins(bot, key, SHARE.get(key, OTHER_SHARE)):
            continue
        # the best grinding map among the event's map classes (strength, risk, route: brain.map_candidates)
        best = next((x[1] for x in b.game_map if K.H.map_class(x[1]) in classes), None)
        if best is not None:
            return key, best
    return None


@target
class EventRush(Goal):
    name = 'event'
    permission = 'event'
    min_sec = 900
    urgent = True

    def eligible(self, bot, b):
        if b.now < bot.__dict__.get('_event_next', 0):
            return bool(bot.__dict__.get('_event_pick'))
        bot._event_next = b.now + 120                       # the event list once every 2 minutes
        bot._event_pick = pick(bot, b)
        return bool(bot._event_pick)

    def points(self, bot, b):
        return 4.0                                           # above every ordinary goal: the event is what most pilots do now

    def start(self, bot, b):
        p = bot.__dict__.get('_event_pick')
        if not p:
            bot.plan['finished'] = True
            return
        key, m = p
        bot.plan.update(event=list(p), map=int(m))
        S.go(bot, m, b.y, b.now)

    def abstract(self, bot, dt, y):
        if S.journey(bot, y):
            return
        S.farm(bot, dt, y)

    def finished(self, bot, b):
        p = bot.plan.get('event')
        if not p or bot.plan.get('finished'):
            return True
        cur = pick(bot, b)
        return cur is None or cur[0] != p[0]                 # the event ended (or this bot's day of it is over)
