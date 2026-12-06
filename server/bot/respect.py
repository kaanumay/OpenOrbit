"""Respect for the top ranks (user request 2026-11-23: "ботам впиши чтобы с уважением относились к топ 3 рангов"): a real player holding one
of the company's three general ranks (19 Basic General, 20 General, 21 Chief General; ranks.json: 3 / 2 / 1 pilots per company, the company
ranking of ranks.company_rank while a bot pack is in the world) is respected by the bots:
  - their requests and orders are refused almost never: the chance to accept never falls below FLOOR (help calls, clan orders, "come to
    2-4 / follow me", group, gate filler, friend requests, their clan application to a bot clan);
  - a general's order also reaches the company's bots that are not in their clan: in company chat (COMPANY_ORDER of them, or the number
    given) and by whisper to one bot ("хант в 4-4", "фарм мобов на 4-4", "все ко мне");
  - more strangers answer their help call (EXTRA_HELPERS);
  - a 1v1 from another company's general is accepted by a bot whose ship is at least a Goliath with every laser slot of the ship holding an
    LF-3 or better (fit_for_duel); a weaker bot answers as before;
  - the highest rank (Chief General) is joined: a clanless bot of the company applies to their clan; a member of another clan leaves it
    and applies depending on its loyalty (a clan leader stays).
Hard limits stay: a map the bot cannot enter or reach, its own company in a duel, the pack's permissions, a bot already in a gate / event.
"""
import time

TOP = (19, 20, 21)
HIGHEST = 21
FLOOR = {19: 0.9, 20: 0.94, 21: 0.97}          # the lowest chance a bot accepts a general's request / order
COMPANY_ORDER = {19: 4, 20: 6, 21: 8}          # company bots that carry out a general's order given in company chat (no number given)
EXTRA_HELPERS = {19: 1, 20: 2, 21: 3}          # strangers that answer a general's help call on top of help_max
CLAN_SWITCH = 0.95                             # Chief General: a clan member's chance to leave its clan for theirs x (1 - 0.6 x loyalty)
GOLIATH = 'ship_goliath'
LF3 = 'equipment_weapon_laser_lf-3'
_CACHE = {}                                   # name -> (time, rank): the rank is looked up on every request of a chat burst
CACHE_SEC = 5.0


def _bot_name(name):
    try:
        from . import manager as MGR
        y = MGR.ACTIVE
        return y is not None and str(name or '').strip().lower() in y.name_index
    except Exception:
        return False


def rank_of(name, now=None):
    """A real player's rank 1-21 by name (the company ranking written to the profile: rank.rank, else the ship's dailyRank icon); 0 for a bot,
    an unknown or offline-unknown name and the outlaw icon."""
    a = str(name or '').strip().lower()
    if not a or _bot_name(a):
        return 0
    now = time.time() if now is None else now
    c = _CACHE.get(a)
    if c is not None and now - c[0] < CACHE_SEC:
        return c[1]
    r = 0
    try:
        import community as TP
        k = TP.find(name=a)
        if k is not None and not (1800000000 <= int(k.uid) < 1900000000):
            d = k.profile.d
            r = int((d.get('rank') or {}).get('rank') or 0)
            if not 1 <= r <= 21:
                icon = int(d['pilot'].get('dailyRank') or 0)
                r = icon if 1 <= icon <= 21 else 0
    except Exception:
        r = 0
    _CACHE[a] = (now, r)
    return r


def level(name, now=None):
    """The general rank (19, 20, 21) of a real player, or 0."""
    r = rank_of(name, now)
    return r if r in TOP else 0


def is_top(name, now=None):
    return level(name, now) > 0


def is_highest(name, now=None):
    return level(name, now) == HIGHEST


def floor(name, p, now=None):
    """The chance p raised to the general's FLOOR (unchanged for anyone else)."""
    r = level(name, now)
    return max(p, FLOOR[r]) if r else p


def fit_for_duel(bot):
    """At least a Goliath (a ship with as much HP or as many laser slots: Goliath designs, Aegis, Citadel, Cyborg ...) whose every ship laser slot
    holds an LF-3 or better ("хотя бы гал с фул лф3")."""
    from . import catalog as K
    ships = K.ITEMS['ships']
    gol = ships.get(GOLIATH) or {}
    g = ships.get(bot.k['gear'].get('ship')) or {}
    if not g or not (g.get('hp', 0) >= gol.get('hp', 1) or g.get('laser', 0) >= gol.get('laser', 99)):
        return False
    lf3 = (K.ITEMS['lasers'].get(LF3) or {}).get('damage', 0)
    good = sum(n for l, n in bot.k['gear'].get('laser', {}).items() if (K.ITEMS['lasers'].get(l) or {}).get('damage', 0) >= lf3 > 0)
    return good >= max(1, int(g.get('laser', 0)))


def note(y, b, name, what):
    """One log line per decision that respect changed (the pack's log)."""
    try:
        y.log('   bots: %s respects %s (rank %d): %s' % (b.name, name, rank_of(name), what))
    except Exception:
        pass
