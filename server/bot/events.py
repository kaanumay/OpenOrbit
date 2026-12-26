"""Events: bots join the events on the calendar like players (the rules of the game's event_maps.py). The Battle Pass and the Season Pass are
in passes.py.

  event       if the map section of an active event covers the bot's map: it hunts the event aliens it is strong enough for (in the concrete
              case those actually spawned on the map, in the abstract case from the section's list), takes their drops ('drop': event
              currency), collects the keyless event boxes on the map (contents from the game's event_maps.roll); the currency goes to Assembly's
              event recipes (loot.assembly)
"""
import random, time

from . import catalog as K

_on = {'t': 0, 'section': [], 'active': set()}


def _refresh():
    import event_maps as EM, event_calendar as CAL
    t = time.time()
    if t - _on['t'] > 60:
        _on.update(t=t, section=EM.specs(), active=set(CAL.active()))
    return _on


def sections(game_map):
    """Active event map sections covering this map [(event, section)]."""
    import map_links as H
    klass, name = H.map_class(game_map), H.name(game_map)
    return [(k, s) for k, s in _refresh()['section'] if klass in s.get('maps', ()) or name in s.get('maps', ())]


def event_types(bot, game_map):
    """Event alien types it is strong enough for."""
    from . import weapons as WP
    d = bot.value()
    out = set()
    for _, s in sections(game_map):
        for u in s.get('alien_spawns', []):
            tip = str(u['type']).replace('{x}', 'x%s' % map_number(game_map)) if '{x}' in str(u['type']) else str(u['type'])
            v = K.npc_value(tip) or K.npc_value(str(u['type']))
            if v and v['ammo_only'] and not WP.only_ammo(bot, v['ammo_only']):
                continue                                  # the Referee-Bot takes no damage from other ammo
            if v and d['dps'] > 0 and v['ehp'] / d['dps'] < 120 and v['dps'] * v['ehp'] / d['dps'] < d['ehp'] * 0.6:
                out.add(tip if K.npc_value(tip) else str(u['type']))
    return out


def map_number(game_map):
    import map_links as H
    return H.name(game_map).split('-')[-1]


def drop(bot, game_map, tip):
    """The event drops of an event alien (or of the map's alien) to the bot (the game's event_maps.roll)."""
    import world as WD
    import event_maps as EM
    from . import loot as LT
    if not bot.permission.get('event', True):
        return
    b = EM.base(tip)
    for _, s in sections(game_map):
        tab = s.get('drop', {})
        for loot, a in (tab.get(tip) or tab.get(b) or {}).items():
            n = WD.extra_count(a, 1.0)                    # the game's reading: a number, [min, max] or {count, probability} (Agatus)
            if n > 0:
                LT.found(bot, loot, n)
                bot.ist('event_drop', n)
        box_drop = (s.get('box_drop', {}).get(tip) or s.get('box_drop', {}).get(b))
        if box_drop and random.random() < box_drop.get('probability', 1.0) * 0.8:            # mostly picks up the chest that dropped
            for loot, n in EM.roll(box_drop):
                LT.found(bot, loot, n)


def open_box(bot, spec):
    import event_maps as EM
    from . import loot as LT
    got = EM.roll(spec)
    for loot, n in got:
        LT.found(bot, loot, n)
    bot.ist('event_box')
    return got


def abstract(bot, dt, y, dps):
    """Abstract: hunts the event aliens (their drops and kill reward) and comes across the map's event boxes."""
    from . import weapons as WP
    if not bot.permission.get('event', True):
        return
    bl = sections(bot.game_map)
    if not bl:
        return
    speed = y.speed(bot) if y is not None else 1.0
    crowd = max(1.0, 0.3 * len(y.on_map.get(bot.game_map, ()))) if y is not None else 1.0
    kinds = event_types(bot, bot.game_map)
    for k, s in bl:
        for u in s.get('alien_spawns', []):
            tip = next((t for t in kinds if t == str(u['type']) or t.startswith(str(u['type']).split('{')[0])), None)
            v = K.npc_value(tip) if tip else None
            if not v:
                continue
            ratio = min(u.get('count', 1) * dt / 60.0 / crowd, dt * 0.25 * dps / max(1.0, v['ehp']))    # event alien share
            n = int(ratio) + (bot.r.random() < ratio - int(ratio))
            only = WP.only_ammo(bot, v['ammo_only']) if n and v['ammo_only'] else None
            if only:                                      # its special ammo is spent like any other (weapons.consume), and limits the kills
                need = v['ehp'] / max(1.0, dps) / K.LASER_INTERVAL * max(1, len(K.outfit(bot.k['gear'], bot.shield_share())['laser']))
                n = min(n, int(WP.stock(bot).get(only, 0) / max(1.0, need)))
                WP.spend(bot, only, n * need)
            for _ in range(n):
                o = v['reward']
                bot.reward('npc', speed, ep=o.get('ep', 0), credits=o.get('credits', 0), uridium=o.get('uridium', 0), honor=o.get('honor', 0))
                drop(bot, bot.game_map, tip)
            if n:
                bot.ist('event_npc', n)
                if y is not None:
                    y.npc_killed(bot, tip, n)
        for box in s.get('boxes', []):
            respawn = box.get('renew_sec') or [300, 600]
            if bot.r.random() < box.get('count', 1) * dt / (sum(respawn) / 2.0) / crowd:
                open_box(bot, box)
