"""Reactors on the map (state and numbers: reactors.py; Dark Dominion h5/reactorsw.py; user request 2026-11-23).

A reactor stands on the map as an alien of type reactor_xeno / reactor_sep / reactor_osm (speed 0; the carrier model of data/reactors.json
npc.model, over which the plugin's ReactorVisual.cs draws Dark Dominion's reactor, found by its name XENO-R01 / SEP-R01 / OSM-R01). Each
one is its own copy of the type: the level's hitpoints, shield and damage and the name "XENO-R01 (pilot)" (ShipCreateCommand.userName).
It never starts a fight; it fires back at whoever attacks it, range 1,000 x the panel's laser weapon range (since 2026-11-28, so it reaches
as far as the pilot's lasers do: world.npc_range), its level damage about once a second (the aliens' own AI: world.think / npc_shoot; at a
bot: bot.ship.npc_to_bot).
  * the pilot's own reactors: placed or moved from the window (an allowed map, not in a safe zone, 120 s), collected (10 s) into the
    cargo; friendly to the pilot (he cannot hit them; enemy bots can: bot.ship.hit_npc has no friendly check). Now and then a free enemy
    bot on the map goes for one (2 % a second). Destroyed: the logbook line, the uncollected resources drop as a cargo box of the attacker.
  * bots' reactors: 0-2 per allowed map (a daily seed per map), level 1-8, partly filled, owned by bots of the running pack that have
    reached the type's pilot level (23-25; user request 2026-11-27: "удали все реакторы с карты тк никто из ботов не достиг нужного
    уровня для установки"); those of the pilot's company are friendly on X-1 / X-2 only, like their pilots (player_combat.attack_error).
    One destroyed: a cargo box with its resources, EP / honor / credits / uridium x level (Dark Dominion), back after 30 minutes. No
    bots running or none of that level: no bots' reactors.
Research: Damage to Reactors raises the pilot's damage to reactors (world.hit_npc), Ship Reactor Shields lowers reactor damage to his ship
(world.npc_shoot).
"""
import math, random, time

import inventory as INV
import map_links as H
import reactors as RE
import settings as SET
import world as WD                      # world imports this module at its end (its classes exist by then)

B = RE.D['bots']
NPC_CFG = RE.D['npc']
DOWN = {}                               # (map id, slot) -> when a destroyed bot reactor may come back


def _types():
    """The three alien types (only in memory: npc.json stays as the World Editor writes it)."""
    for t, info in RE.TYPES.items():
        WD.CFG['types'].setdefault('reactor_' + t, {
            '_source': 'data/reactors.json', 'name': info['name'], 'hp': RE.LEVELS[0]['hitpoints'], 'shield': RE.LEVELS[0]['shield'],
            'speed': 0, 'damage': RE.LEVELS[0]['damage'], 'aggressive': False, 'cargo': {}, 'npc_id': 0, 'spread': 1,
            'reward': {'ep': 0, 'honor': 0, 'credits': 0, 'uridium': 0}, 'model': str(NPC_CFG['model']), 'range': NPC_CFG['range'],
            'shot_interval_sec': NPC_CFG['shot_interval_sec'], 'hit': NPC_CFG['hit'], 'reactor': t})


_types()


def lang(w=None):
    """The client's language (the world's client_lang: shop.lang from ChatAuthenticateUserRequest): one of the panel's eight that the
    reactor texts have (2026-12-06), English otherwise."""
    f = getattr(w, 'client_lang', None)
    try:
        s = str((f() if f else '') or '').lower()[:2]
    except Exception:
        s = ''
    return s if s in RE.TEXTS else 'en'


def screen(text):
    from galaxy_gates import screen as SCREEN
    return SCREEN(text)


def allowed(w):
    """An allowed map (Dark Dominion's list that the game has: modes and gates have maps of their own) and not a gate or LoW run on it."""
    return w.map_id in RE.ALLOWED and not w.gate and not getattr(w, 'low', None) and not getattr(w, 'labyrinth', None)


def is_reactor(n):
    return getattr(n, 'reactor', None) is not None


def reactors_on(w):
    return [n for n in w.npcs.values() if is_reactor(n) and n.alive]


def _faction(w):
    return w.p.d['pilot'].get('factionId')


def make(w, t, x, y, owner, faction, own, level, hp, hp_max, shield, shield_max, damage, stored=0, slot=None):
    """A reactor alien on this map (announced by spawn_npc_at when in view). A bot's reactor of the pilot's company can be attacked
    where its pilot can (everywhere but X-1 / X-2, the panel's "Attacking your own company"; it used to be friendly everywhere: user
    report 2026-11-27 "почему я не могу открыть огонь по реактору")."""
    friendly = own or (faction == _faction(w) and (H.starter_map(w.map_id) or not SET.get('company_pvp')))

    def prep(n):
        n.d = dict(n.d, name='%s (%s)' % (RE.TYPES[t]['name'], owner), hp=int(hp_max), shield=int(shield_max), damage=int(damage),
                   friendly=friendly)
        n.hp, n.shield = int(hp), int(shield)
        n.reactor = {'type': t, 'own': own, 'owner': owner, 'faction': faction, 'level': int(level), 'stored': int(stored), 'slot': slot}
        n.summoned = True                      # never respawns through the alien table
    x = min(max(int(x), 300), w.map_w - 300)
    y = min(max(int(y), 300), w.map_h - 300)
    return w.spawn_npc_at('reactor_' + t, x, y, prep=prep)


def spawn_own(w, t):
    p = w.p
    msgs = []
    for n in [n for n in reactors_on(w) if n.reactor['own'] and n.reactor['type'] == t]:
        msgs += w.remove_npc(n)
    s, st = RE.node(p, t), RE.stats(p, t)
    hp, sh = RE.hp_of(p, t)
    if msgs:
        w.send(msgs)
    return make(w, t, s['x'], s['y'], p.d['pilot'].get('userName') or 'Pilot', _faction(w), True, s['level'], hp, st['hitpoints'], sh,
                st['shield'], st['damage'])


def populate(w):
    """On entering the map (World.start, under the world lock): the pilot's placed reactors and the bots' ones."""
    if not allowed(w):
        return
    # a stored map state had them: made again from the save. World.start has already shown them to the client (visible_msgs before this),
    # so they go with a ShipRemoveCommand; popped silently they stayed on the client as reactors nobody could select or hit (live
    # 2026-11-28, after a relogin on a map with a stored state)
    msgs = []
    for n in [n for n in w.npcs.values() if is_reactor(n)]:
        msgs += w.remove_npc(n)
    if msgs:
        w.send(msgs)
    p = w.p
    for t in RE.TYPES:
        s = RE.node(p, t)
        if s['owned'] and s['active'] and not s['destroyed'] and s['map'] == w.map_id:
            spawn_own(w, t)
    bot_reactors(w)


def bot_level(b):
    try:
        return int(getattr(b, 'level', 0) or 0)
    except (TypeError, ValueError):
        return 0


def bot_types(b):
    """The reactor types this bot's level allows (data/reactors.json types pilot_level, as for the pilot; the panel's "No level
    restrictions" is the pilot's own setting and does not lift it for bots)."""
    return sorted(t for t, info in RE.TYPES.items() if bot_level(b) >= int(info['pilot_level']))


def bot_reactors(w, now=None):
    try:
        from bot import manager as MGR
        y = MGR.ACTIVE
    except Exception:
        y = None
    bots = sorted((b for b in (y.bots if y is not None else []) if getattr(b, 'name', None) and bot_types(b)), key=lambda b: b.uid)
    if not bots:
        return 0                               # no bot has reached a reactor's level: no bots' reactors on the map
    now = now or time.time()
    rnd = random.Random(int(w.map_id) * 7919 + int(now // 86400))
    count = rnd.choice(B['per_map'])
    made = 0
    for i in range(count):
        b = rnd.choice(bots)
        t, level, f = rnd.choice(bot_types(b)), rnd.randint(*B['levels']), rnd.uniform(*B['filled'])
        x, y_ = w.random_spot()
        if DOWN.get((w.map_id, i), 0) > now or any(n.reactor['slot'] == i and not n.reactor['own'] for n in reactors_on(w)):
            continue
        r = RE.row(level)
        make(w, t, x, y_, b.name, b.company, False, level, r['hitpoints'], r['hitpoints'], r['shield'], r['shield'], r['damage'],
             stored=int(r['cargo'] * f), slot=i)
        made += 1
    return made


# ---------------------------------------------------------------- the window's map actions (under the world lock)
def place(w, t, now=None):
    """-> (messages, error text or None)."""
    now = now or time.time()
    p, lg = w.p, lang(w)
    s = RE.node(p, t)
    if not s['owned']:
        return [], RE.text(lg, 'msg_not_owned')
    if s['destroyed']:
        return [], RE.text(lg, 'msg_destroyed')
    if w.hero_dead or w.jumping:
        return [], RE.text(lg, 'msg_not_space')
    if not allowed(w):
        return [], RE.text(lg, 'msg_map')
    hx, hy = w.hero_pos(now)
    if w.in_peace(hx, hy):
        return [], RE.text(lg, 'msg_zone')
    left = float(s['placed_at']) + RE.PLACE_COOLDOWN - now
    if left > 0:
        return [], RE.text(lg, 'msg_cooldown', int(math.ceil(left)))
    moved = bool(s['active'])
    RE.place(p, t, w.map_id, hx + RE.D['place']['offset'], hy, now)
    spawn_own(w, t)
    txt = RE.text(lg, 'msg_moved' if moved else 'msg_placed', RE.TYPES[t]['name'], H.name(w.map_id))
    w.log('   reactor: %s %s on %s (%d, %d)' % (t, 'moved' if moved else 'placed', w.map_id, s['x'], s['y']))
    return [screen(txt)], None


def remove_from_map(w, t):
    """The pilot's reactor left this map (moved elsewhere): its alien goes."""
    msgs = []
    for n in [n for n in reactors_on(w) if n.reactor['own'] and n.reactor['type'] == t]:
        msgs += w.remove_npc(n)
    return msgs


def collect(w, t, now=None):
    """Into the cargo: Xenomit always fits (it takes no cargo space), Seprom and Osmium up to the free space. -> (messages, error)."""
    now = now or time.time()
    p, lg = w.p, lang(w)
    s = RE.node(p, t)
    if not s['owned']:
        return [], RE.text(lg, 'msg_not_owned')
    if w.hero_dead:
        return [], RE.text(lg, 'msg_not_space')
    left = float(s['collected_at']) + RE.COLLECT_COOLDOWN - now
    if left > 0:
        return [], RE.text(lg, 'msg_cooldown', int(math.ceil(left)))
    loot = RE.TYPES[t]['loot']
    ore = INV.ORES[loot]
    free = p.cargo_free() if ore in p.CARGO_ORES else 10 ** 12
    have = RE.stored(p, t, now)
    if have <= 0:
        return [], RE.text(lg, 'msg_nothing')
    if free <= 0:
        return [WD.legacy('0|A|STM|loadfull')], RE.text(lg, 'msg_cargo_full')
    got = RE.collect(p, t, free, now)
    totals = p.add_ores({ore: got})
    msgs = [('AttributeOreCountUpdateCommand', {'oreCountList': totals})] + ([w.ore_pack([ore])] if w.ore_pack else [])
    msgs.append(screen(RE.text(lg, 'msg_collected', RE.TYPES[t]['name'], RE.amount_text(got), RE.loc(RE.TYPES[t]['resource'], lg))))
    w.log('   reactor: %s collected %d %s (left %d)' % (t, got, loot, RE.node(p, t)['stored']))
    return msgs, None


# ---------------------------------------------------------------- every step (World.step, once a second)
def tick(w, now):
    if now < getattr(w, 'reactor_next', 0):
        return
    w.reactor_next = now + 1.0
    p = w.p
    done = RE.deliver(p, now)
    if done:
        w.send([screen(t) for t in RE.done_texts(done, lang(w))])
    rs = reactors_on(w)
    if not rs:
        return
    me = _faction(w)
    for n in rs:
        info = n.reactor
        if not info['own']:
            continue
        s = RE.node(p, info['type'])
        if (s['hp'], s['shield']) != (int(n.hp), int(n.shield)):
            s['hp'], s['shield'] = int(n.hp), int(n.shield)       # its damage survives leaving the map
            p.dirty = True
        if random.random() < B['attack_chance_per_sec']:
            foes = [b for b in w.npcs.values() if b.bot is not None and b.alive and b.target is None
                    and getattr(b.bot, 'company', me) != me and not getattr(b.bot, 'exit_request', None)]
            if foes:
                nx, ny = n.mover.pos(now)
                foe = min(foes, key=lambda b: math.hypot(b.mover.pos(now)[0] - nx, b.mover.pos(now)[1] - ny))
                foe.target = n.id
                w.log('   reactor: bot %s goes for your %s' % (foe.bot.name, info['type']))


# ---------------------------------------------------------------- combat
def damage_to(w, n, dmg):
    """The pilot's hit on a reactor: + Damage to Reactors research."""
    return int(dmg * (1 + RE.research_bonus(w.p, 'damage_to_reactors') / 100.0)) if is_reactor(n) else dmg


def damage_from(w, n, raw):
    """A reactor's shot at the pilot: - Ship Reactor Shields research."""
    return raw * max(0.0, 1 - RE.research_bonus(w.p, 'ship_reactor_shields') / 100.0) if is_reactor(n) else raw


def last_attacker(w, n):
    """('h', hero id) | ('b', bot id) | None: the one who hit it last."""
    if not n.attackers:
        return None
    uid = max(n.attackers, key=n.attackers.get)
    if uid == w.hid:
        return ('h', uid)
    b = w.npcs.get(uid)
    return ('b', uid) if b is not None and b.bot is not None else None


def killed(w, n):
    """World.kill for a reactor -> messages (None: not a reactor). Under the world lock."""
    info = getattr(n, 'reactor', None)
    if info is None:
        return None
    now = time.time()
    x, y = n.mover.pos(now)
    msgs = w.remove_npc(n)
    if msgs and msgs[-1][0] == 'ShipRemoveCommand':                # it explodes (ShipDestroyedCommand before the removal)
        msgs.insert(len(msgs) - 1, ('ShipDestroyedCommand', dict(destroyedUserId=n.id, explosionTypeId=0)))
    p, lg, t = w.p, lang(w), info['type']
    who = last_attacker(w, n)
    loot = RE.TYPES[t]['loot']
    ore = str(INV.ORES[loot])
    if info['own']:
        name = w.npcs[who[1]].bot.name if who and who[0] == 'b' else 'Unknown'
        lost = RE.destroy(p, t, name, now)
        if lost > 0:
            w.drop_box('FROM_SHIP', x, y, {ore: lost}, WD.COMBAT['box_life_sec'], owner_tag=who if who and who[0] == 'b' else None)
        msgs.append(screen(RE.text(lg, 'msg_lost', name, RE.TYPES[t]['name'], RE.amount_text(lost), RE.loc(RE.TYPES[t]['resource'], lg))))
        w.log('   reactor: your %s destroyed by %s (%d %s lost)' % (t, name, lost, loot))
        return msgs
    DOWN[(w.map_id, info['slot'])] = now + B['respawn_sec']
    if who and who[0] == 'h':
        if info['stored'] > 0:
            w.drop_box('FROM_SHIP', x, y, {ore: int(info['stored'])}, WD.COMBAT['box_life_sec'], owner=w.hid)
        k = B['reward_per_level']
        lv = info['level']
        ep, honor = SET.amount('ep', k['ep'] * lv, 'npc'), SET.amount('honor', k['honor'] * lv, 'npc')
        credits, uridium = SET.amount('credits', k['credits'] * lv, 'npc'), SET.amount('uridium', k['uridium'] * lv, 'npc')
        tot = p.gain(ep=ep, honor=honor, credits=credits, uridium=uridium, reason='npc', detail='reactor %s' % info['owner'])
        msgs += w.reward_msgs(tot, ep=ep, honor=honor, credits=credits, uridium=uridium)
        msgs.append(screen(RE.text(lg, 'msg_kill', n.d.get('name', RE.TYPES[t]['name']))))
        w.log('   reactor: %s of %s destroyed (level %d): +%d EP, +%d honor, +%d credits, +%d uridium, box %d %s' % (
            t, info['owner'], lv, ep, honor, credits, uridium, info['stored'], loot))
    elif who and who[0] == 'b' and info['stored'] > 0:
        w.drop_box('FROM_SHIP', x, y, {ore: int(info['stored'])}, WD.COMBAT['box_life_sec'], owner_tag=who)
    return msgs


# ---------------------------------------------------------------- the window (panel_channel)
def here(s):
    w = getattr(s, 'world', None)
    if w is None or not getattr(w, 'running', False):
        return {'in_space': False, 'map': '', 'name': '', 'allowed': False}
    return {'in_space': not w.hero_dead, 'map': w.map_id, 'name': H.name(w.map_id), 'allowed': allowed(w)}


def action(s, b):
    """POST /reactor/action {op, type, kind, key, slot, line} -> (messages to the client, {'done', 'error'})."""
    p, lg = s.profile, RE.lang_of(getattr(s, 'shop', None))
    op, t = str(b.get('op') or ''), str(b.get('type') or '')
    kind, key = str(b.get('kind') or ''), str(b.get('key') or '')
    now = time.time()
    w = getattr(s, 'world', None)
    in_world = w is not None and getattr(w, 'running', False)
    if t and t not in RE.TYPES:
        return [], {'done': False, 'error': RE.text(lg, 'msg_not_owned')}
    if op in ('place', 'collect'):
        if not in_world:
            return [], {'done': False, 'error': RE.text(lg, 'msg_not_space')}
        with w.lock:
            msgs, err = place(w, t, now) if op == 'place' else collect(w, t, now)
        if err:
            msgs.append(screen(err))
        said = [m[1]['messageModule']['message']['baseKey'] for m in msgs if m[0] == 'MessageCommand']
        return msgs, {'done': err is None, 'error': err, 'message': said[-1] if said and not err else None}
    if op == 'order':
        err, info = RE.order(p, kind, key, now)
        ok = (RE.text(lg, 'msg_ordered', RE.name_of(kind, key), RE.duration_text(info['seconds'])) if info.get('seconds')
              else RE.text(lg, 'msg_delivered', RE.name_of(kind, key))) if not err else None
    elif op == 'buy':
        err, info = RE.buy(p, kind, key)
        ok = RE.text(lg, 'msg_bought', RE.name_of(kind, key)) if not err else None
    elif op == 'sell':
        err, info = RE.sell(p, key)
        ok = RE.text(lg, 'msg_sold', RE.GEMS[key]['name'], RE.amount_text(info['credits'])) if not err else None
    elif op == 'gem_in':
        err, info = RE.gem_in(p, t, key, b.get('slot'), now)
        ok = RE.text(lg, 'msg_installed', RE.GEMS[key]['name'], RE.TYPES[t]['name']) if not err else None
    elif op == 'gem_out':
        err, info = RE.gem_out(p, t, b.get('slot'), now)
        ok = RE.text(lg, 'msg_removed', RE.GEMS[info['gem']]['name'], RE.TYPES[t]['name']) if not err else None
    elif op == 'upgrade':
        err, info = RE.upgrade(p, t, now)
        ok = RE.text(lg, 'msg_upgraded', RE.TYPES[t]['name'], info['level']) if not err else None
        if not err and in_world:
            with w.lock:                                       # the reactor on this map gets its new numbers
                if any(n.reactor['own'] and n.reactor['type'] == t for n in reactors_on(w)):
                    spawn_own(w, t)
    elif op == 'repair':
        err, info = RE.repair(p, t, now)
        ok = RE.text(lg, 'msg_repaired', RE.TYPES[t]['name']) if not err else None
    elif op == 'research':
        line = str(b.get('line') or key)
        err, info = RE.research_start(p, line, now)
        ok = (RE.text(lg, 'msg_research_started', RE.loc(RE.RESEARCH[line]['name'], lg), info['level'], RE.duration_text(info['seconds']))
              if info.get('seconds') else RE.text(lg, 'msg_research_done', RE.loc(RE.RESEARCH[line]['name'], lg), info['level'])) if not err else None
    else:
        return [], {'done': False, 'error': 'op'}
    if err:
        args = info
        if err == 'msg_not_enough':
            args = (RE.cost_text(info[0], lg),)
        return [], {'done': False, 'error': RE.text(lg, err, *args)}
    spent = info.get('spent') or []
    msgs = INV.update_msgs(getattr(s, 'shop', None), p, spent) if spent else []
    msgs.append(screen(ok))
    _log(s, '   reactor: %s %s %s %s -> %s' % (op, t or kind, key, b.get('slot', ''), ok))
    return msgs, {'done': True, 'message': ok}


def _log(s, line):
    w = getattr(s, 'world', None)
    f = getattr(w, 'log', None) if w is not None else None
    if f is None:
        try:
            import game
            f = game.log
        except Exception:
            return
    f(line)
