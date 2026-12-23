"""Galaxy gates end to end (pilot.json gates): the chosen gate is built in the Galaxy Gate Generator when its parts are missing (spins:
the free energy first, then uridium within build_budget per session), prepared, lives are bought up to min_lives (within life_budget),
the ship flies to the gate's portal on X-1 and jumps in; inside, the waves are fought and the next wave's portal is taken
(system.fight_or_collect). After a death the bot repairs at the base (tasks/recover) and goes back in. When the gate is completed (or cannot
be played: not built, no life, no route) the mode ends (Pilot.mode_end: its 'then', stop or another mode); with repeat a completed gate
starts again (built again if build_budget allows).
Quests mode plays a gate the same way (run(): a quest asking to finish a gate, or to destroy aliens that only gates have); there a gate
that cannot be played only sets the quest's step aside.
leave_lives: once a death brings the gate's lives down to this, the bot does not go back in (the gate keeps its wave, lives and parts)
and the mode ends with its 'then' (another mode or stop) - a ship not strong enough for the gate does not burn every life.
Warning (the server's rule): when the last life is lost the gate and its parts are gone.
Event gates (event_run) need no parts: the bot flies to the entry map and in, as long as the game lets the player enter; a gate whose lives
ran out is not entered again in the round. Deep Space Echoes (echoes_run) plays level after level with the roster the player chose."""

SPINS = 100                   # spins asked at once (the generator's largest amount; it stops by itself once the gate is built)


ECHOES_TRIES = 3              # the same Echoes level started this often without clearing it (time, the protected ship lost): it ends


def lives(pilot, key):
    """Buy lives up to min_lives -> whether the gate has at least one life."""
    c, act = pilot.cfg['gates'], pilot.act
    info = act.gate_info(key)
    while info and info['ready'] and info['lives'] < c['min_lives'] and info['lives_bought'] < info['max_bought']:
        price = info['life_price']
        if price < 0 or price > c['life_budget'] - pilot.stats['spent_uridium_gates'] or price > act.money('uridium'):
            break
        paid = act.gate_buy_life(key)
        if paid is None:
            break
        pilot.stats.add('spent_uridium', paid)
        pilot.stats.add('spent_uridium_gates', paid)
        pilot.note('{0}: life bought ({1} U).', info['name'], paid)
        info = act.gate_info(key)
    return bool(info) and info['lives'] > 0


def build_left(pilot):
    """Uridium left for gate spins in this session."""
    return max(0, pilot.cfg['gates']['build_budget'] - pilot.stats['spent_uridium_build'])


def build(pilot, key):
    """Spins in the generator until the gate is built, the free energy first, then uridium within build_budget -> whether it is built."""
    act = pilot.act
    info = act.gate_info(key)
    while info and not info['built'] and info['producible']:
        n = min(SPINS, info['energy'] + build_left(pilot) // max(1, info['spin_price']))
        if n <= 0 or (n > info['energy'] and act.money('uridium') < (n - info['energy']) * info['spin_price']):
            break
        paid = act.gate_spin(key, n)
        if paid is None:
            break
        pilot.stats.add('spent_uridium', paid)
        pilot.stats.add('spent_uridium_build', paid)
        info = act.gate_info(key)
        pilot.note('{0}: {1}/{2} parts ({3} U spent on spins).', info['name'], info['parts'], info['need'], paid)
    return bool(info) and info['built']


def can_build(pilot, key):
    """The gate is built, ready, or can be built with the spins the budget and the free energy allow (a rough check: at least one spin)."""
    info = pilot.act.gate_info(key)
    if not info:
        return False
    if info.get('event'):
        return info['open']
    if info['ready'] or info['built']:
        return True
    return info['producible'] and (info['energy'] > 0 or build_left(pilot) >= info['spin_price'] <= pilot.act.money('uridium'))


def run(pilot, s, now, key, end):
    """One step toward gate `key`, off its map: build, prepare, buy lives, fly to the X-1 portal and jump -> a label (it took the ship) or
    None (inside: the waves). end(reason): the gate cannot be played (gate_none, gate_done, gate_not_built, gate_lives, gate_no_route)."""
    act = pilot.act
    if act.in_gate():
        if act.in_gate(key):
            info = act.gate_info(key)
            if info and info.get('event'):
                pilot.gate_in = key
            else:
                lives(pilot, key)
        return None                                 # inside: the waves and the next wave's portal
    info = act.gate_info(key)
    if info and info.get('event'):
        return (echoes_run if info.get('echoes') else event_run)(pilot, s, now, key, info, end)
    if info is None:                                # a gate that no longer exists (World Editor) or no gate book
        end('gate_none')
        return 'gate_trip'
    if not info['ready']:
        if not info['built'] and not build(pilot, key):
            pilot.note('{0}: {1}/{2} parts, the gate cannot be prepared.', info['name'], act.gate_info(key)['parts'], info['need'])
            end('gate_not_built')
            return 'gate_trip'
        if not act.gate_prepare(key):
            end('gate_not_built')
            return 'gate_trip'
        pilot.note('{0} prepared.', info['name'])
    if not lives(pilot, key):
        end('gate_lives')
        return 'gate_trip'
    left = pilot.cfg['gates']['leave_lives']
    if left and act.gate_info(key)['lives'] <= left:      # too many deaths for this ship: the gate (and its parts) is kept for later
        end('gate_lives_low')
        return 'gate_trip'
    home = act.gate_home()
    if s['map'] != home:
        st = act.travel_to(home, now)
        if st == 'no_route':
            end('gate_no_route')
        return 'gate_trip'
    g = act.gate_entry(key)
    if g is None:                                   # prepared but no portal on X-1: the builder's PREPARE puts it back (Gates.setup)
        act.gate_prepare(key)
        g = act.gate_entry(key)
    if g is None:                                   # still none: the gate cannot be entered from here
        end('gate_no_route')
        return 'gate_trip'
    st = act.enter_portal(g, now)
    if st == 'jumping':
        pilot.note('Entering the {0}.', info['name'])
    elif st == 'refused':                           # the portal kept refusing the jump (act/travel.REFUSED_SEC)
        end('gate_no_route')
    return 'gate_trip'


def event_run(pilot, s, now, key, info, end):
    """run() for an event gate, off its map."""
    act = pilot.act
    lost, pilot.gate_in = pilot.gate_in == key and not info['running'], None      # was inside, not finished, no run left: out of lives
    if lost:
        end('gate_lives')
        return 'gate_trip'
    if not info['open']:
        end('gate_closed')
        return 'gate_trip'
    left = pilot.cfg['gates']['leave_lives']
    if left and info['running'] and info['lives'] <= left:
        end('gate_lives_low')
        return 'gate_trip'
    entry = act.event_map(key)
    if entry is None:
        end('gate_no_route')
    elif s['map'] != entry:
        if act.travel_to(entry, now) == 'no_route':
            end('gate_no_route')
    else:
        g = act.event_entry(key)
        st = act.enter_portal(g, now) if g else 'refused'
        if st == 'jumping':
            pilot.note('Entering the {0}.', info['name'])
        elif st == 'refused':
            end('gate_no_route')
    return 'gate_trip'


def echoes_run(pilot, s, now, key, info, end):
    """run() for Deep Space Echoes: X-1 -> Command Hall -> the next level; back in the hall after each one. Out of the hall before the
    mode ends (no route leads out of it)."""
    act = pilot.act
    why = info['why']
    if not why and pilot.echoes_try[0] == info['level'] and pilot.echoes_try[1] >= ECHOES_TRIES:
        why = 'echoes_failed'
    if why:
        if act.in_hall():
            if now - act.last_jump_try >= 5:
                act.last_jump_try = now
                act.echoes_leave()
        else:
            pilot.echoes_try = (0, 0)
            end(why)
        return 'gate_trip'
    g = act.echoes_portal()
    if g is None:
        home = act.gate_home()
        if s['map'] == home or act.travel_to(home, now) == 'no_route':
            end('gate_no_route')
    elif not act.in_hall():
        if act.enter_portal(g, now) == 'refused':
            end('gate_no_route')
    elif act.w.near_gate != g['gateId']:
        act.move_to(g['x'], g['y'], now)
    elif act.echoes_start(now):
        pilot.echoes_try = (info['level'], pilot.echoes_try[1] + 1 if pilot.echoes_try[0] == info['level'] else 1)
        pilot.note('Entering the {0}.', info['name'])
    return 'gate_trip'


def gate_list(pilot):
    """The gates of Galaxy gate mode: the checked list (gates.keys, in order), else the single gate (gates.key)."""
    c = pilot.cfg['gates']
    return list(c['keys']) or ([c['key']] if c['key'] else [])


def next_gate(pilot, keys, after):
    """The next gate of the list after `after` (round the list) that can be played: not set aside this round, not completed this round unless
    repeat, and built or buildable -> its key or None."""
    repeat = pilot.cfg['gates']['repeat']
    i = keys.index(after) if after in keys else -1
    for k in keys[i + 1:] + keys[:i + 1]:
        if k in pilot.gate_skipped or (k in pilot.gate_played and not repeat):
            continue
        if can_build(pilot, k):
            return k
    return None


def goal(pilot, s, now):
    """Galaxy gate mode, off the gate map -> a label (it took the ship) or None. With a list of gates (fork): each one in turn; a completed
    gate passes to the next one of the list (round and round with repeat, else once each), a gate that cannot be played (not built, no
    life, no route) is set aside and the next one is played; the mode ends when none is left."""
    keys = gate_list(pilot)
    if not keys:
        pilot.mode_end('gate_none')
        return 'gate_trip'
    if pilot.gate_key not in keys:
        pilot.gate_key = keys[0]
    key = pilot.gate_key
    if pilot.gate_done and not pilot.act.in_gate() and (pilot.act.gate_info(key) or {}).get('echoes'):
        pilot.gate_done = False                     # one level cleared: Echoes goes on until none can be started
    if pilot.gate_done and not pilot.act.in_gate():
        pilot.gate_done, pilot.gate_in = False, None
        pilot.gate_played.add(key)
        pilot.gate_skipped.clear()                  # a new round of tries for the ones set aside (parts or uridium may be there now)
        nxt = next_gate(pilot, keys, key)
        if nxt is None:
            pilot.mode_end('gate_done')
            return 'gate_trip'
        info = pilot.act.gate_info(nxt) or {}
        pilot.note('{0} completed: playing it again.' if nxt == key else 'Next gate: {0}.', info.get('name', nxt))
        pilot.gate_key = key = nxt

    def cannot(reason):                             # this gate cannot be played now: the next one of the list, else the mode ends
        pilot.gate_skipped.add(key)
        nxt = next_gate(pilot, keys, key) if len(keys) > 1 else None
        if nxt is None:
            pilot.mode_end(reason)
            return
        pilot.note('Next gate: {0}.', (pilot.act.gate_info(nxt) or {}).get('name', nxt))
        pilot.gate_key = nxt
    return run(pilot, s, now, key, cannot)
