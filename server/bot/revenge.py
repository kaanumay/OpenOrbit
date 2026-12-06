"""Revenge for a friendly kill (player request 2026-11-28: "if you kill some bot from your own company he will try to kill you back if that
ship is not strong enough he will call friends if he has friends on list and try to kill you or he will call clan members and they will help
him to kill you").

A pilot who destroys a bot of their own company (the panel's "Attacking your own company" on; never on X-1 / X-2, where it cannot happen
either) gets a vendetta from it, b.k['revenge'] = {'name', 'end_time', 'caller'}:
- the bot hunts the pilot for VENDETTA_SEC (goals/pvp.py: it goes to the pilot's map, ship.pvp_target attacks although the pilot is of its
  own company, can_attack_player lets it);
- weaker than the pilot (its power < the pilot's x CALL_RATIO) it calls for help: the friends on its contact list first, then its clan's
  members: online bots of the same company that may enter the pilot's map and are not in the pilot's clan, until their power together
  reaches the pilot's x HELP_POWER (at most HELPERS). Each gets the same vendetta (caller = the bot) and heads for the map; the caller
  writes in its clan chat (or to its friends) and one helper answers;
- it ends when one of them destroys the pilot (finished: the killer says so), when the time runs out or when the pilot is no longer of
  their company.
Before, a bot never attacked a pilot of its own company first (pvp_target skipped them), and the revenge hunt looked for its killer only
among the bots (manager.online_name)."""
import time

from . import catalog as K
from . import speech as SPC

VENDETTA_SEC = 30 * 60          # how long the bot and its helpers hunt the pilot
CALL_RATIO = 1.0               # weaker than the pilot (power): it calls for help
HELP_POWER = 1.3               # helpers until the side reaches the pilot's power x this
HELPERS = 4                    # the most helpers one bot calls


def active(b, now=None):
    """The bot's running vendetta {'name', 'end_time', 'caller'} or None (an ended one is dropped)."""
    v = b.k.get('revenge')
    if not v:
        return None
    if (now or time.time()) >= v.get('end_time', 0):
        b.k['revenge'] = None
        return None
    return v


def against(b, name, now=None):
    """Is the bot on a vendetta against this pilot (name, case-insensitive)?"""
    v = active(b, now)
    return v is not None and v.get('name') == str(name or '').lower()


def _members(b):
    """Names of the bot's clan members (lower case) without itself."""
    import clan as KL
    c = KL.CLANS.get(b.k.get('clan')) if b.k.get('clan') else None
    return [str(u).lower() for u in (c or {}).get('members', ()) if str(u).lower() != b.name.lower()]


def _friends(b):
    return [str(u).lower() for u in ((b.k.get('contacts') or {}).get('friend') or ()) if str(u).lower() != b.name.lower()]


def start(y, b, name, power, game_map, clan_id, now):
    """The pilot `name` (power `power`, on game_map, in clan clan_id) destroyed the bot b of its own company: vendetta, help if weaker.
    Runs in the bots' thread (ship.was_killed -> bots_do). The vendetta keeps the name in lower case (comparisons); the chat lines say it
    as the pilot writes it (live 2026-11-28: "ᵀᴹcrysisᵀᴹ[war]" for "ᵀᴹCRYSISᵀᴹ[WAR]")."""
    shown = str(name or '')
    name = shown.lower()
    if not name or not y.permission('pvp') or not b.permission.get('pvp', True):
        return []
    end = now + VENDETTA_SEC
    b.k['revenge'] = {'name': name, 'end_time': end, 'caller': None}
    b.event('vendetta', name=shown)
    import map_links as H
    if b.r.random() < 0.7 and _whisper_free(y, name, now):
        y.speak(b, 'whisper', SPC.template(b, 'revenge_threat', name=shown), recipient=shown, now=now + b.r.uniform(2, 8))
    own = max(0.5, b.value()['power'])
    if own >= power * CALL_RATIO:
        return []
    helpers, side = [], own
    for group, names in (('friend', _friends(b)), ('clan', _members(b))):
        for u in names:
            x = y.name_index.get(u)
            if x is None or x is b or x in helpers or not x.online or x.company != b.company or x.dead_until > now:
                continue
            if clan_id and x.k.get('clan') == clan_id:
                continue                                    # the pilot's own clan mates do not hunt them
            if game_map and not (K.can_enter(game_map, x.company, x.level) and K.route(x.game_map, game_map, x.company, x.level)):
                continue
            if not x.permission.get('pvp', True) or not _can_hunt(y, x, now):
                continue
            helpers.append(x)
            side += x.value()['power']
            if side >= power * HELP_POWER or len(helpers) >= HELPERS:
                break
        if side >= power * HELP_POWER or len(helpers) >= HELPERS:
            break
    if not helpers:
        return []
    for x in helpers:
        x.k['revenge'] = {'name': name, 'end_time': end, 'caller': b.name}
        if game_map:
            x.k['intent'] = {'target': 'pvp', 'plan': {'map': int(game_map)}, 'end_time': end}     # goals/pvp.start goes there
        x.next_decision = min(x.next_decision, now + x.r.uniform(5, 30))   # it reacts soon (brain.force decides at once; a human reads first)
        x.event('vendetta_help', name=shown, caller=b.name)
    where = H.name(game_map) if game_map else '?'
    text = SPC.template(b, 'revenge_call', name=shown, map=where)
    if b.k.get('clan') and any(x.k.get('clan') == b.k.get('clan') for x in helpers):
        y.speak(b, 'clan', text, now=now + b.r.uniform(3, 10))
        first = next(x for x in helpers if x.k.get('clan') == b.k.get('clan'))
        y.speak(first, 'clan', SPC.template(first, 'revenge_help', name=shown), now=now + b.r.uniform(12, 25))
    for x in helpers:
        if x.k.get('clan') != b.k.get('clan') or not b.k.get('clan'):
            y.speak(b, 'whisper', text, recipient=x.name, now=now + b.r.uniform(3, 10))
    return helpers


def finished(y, killer, name, now=None):
    """A bot destroyed the pilot `name`: every vendetta against them ends; the killer (if it had one) says so to the pilot."""
    shown = str(name or '')
    name = shown.lower()
    had = against(killer, name, now)
    for x in (y.bots if y is not None else ()):
        if x.k.get('revenge') and x.k['revenge'].get('name') == name:
            x.k['revenge'] = None
            if (x.k.get('intent') or {}).get('target') == 'pvp':
                x.k['intent'] = None
    if had and y is not None and _whisper_free(y, name, now or time.time()):
        y.speak(killer, 'whisper', SPC.template(killer, 'revenge_done', name=shown), recipient=shown,
                now=(now or time.time()) + killer.r.uniform(2, 6))
    return had


def _can_hunt(y, x, now):
    """Can this bot go on the PvP hunt at all (goals/pvp.PvpHunt.eligible: the pack's PvP level, power 8, laser ammo, no PvP warning)? A
    helper that cannot never comes (live 2026-11-28: a level 3 friend was called and stayed on its event)."""
    from . import admin_warnings as AW
    from . import weapons as WP
    level = (y.setting('pvp_level', 6) if hasattr(y, 'setting') else 6) or 1
    return x.level >= level and x.value()['power'] >= 8 and WP.has_laser(x) and not AW.active(x, 'pvp', now)


def _whisper_free(y, name, now):
    """At most one bot whisper a minute to the same pilot (the chat engine's own rule, chat_engine._last_whisper): the threat or the
    "told you" takes the place of the death / kill whisper the bot would send too."""
    last = y.__dict__.setdefault('_last_whisper', {})
    if now - last.get(name, 0) < 60:
        return False
    last[name] = now
    return True
