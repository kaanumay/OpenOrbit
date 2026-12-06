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
Warning (the server's rule): when the last life is lost the gate and its parts are gone."""

SPINS = 100                   # spins asked at once (the generator's largest amount; it stops by itself once the gate is built)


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
    if info['ready'] or info['built']:
        return True
    return info['producible'] and (info['energy'] > 0 or build_left(pilot) >= info['spin_price'] <= pilot.act.money('uridium'))


def run(pilot, s, now, key, end):
    """One step toward gate `key`, off its map: build, prepare, buy lives, fly to the X-1 portal and jump -> a label (it took the ship) or
    None (inside: the waves). end(reason): the gate cannot be played (gate_none, gate_done, gate_not_built, gate_lives, gate_no_route)."""
    act = pilot.act
    if act.in_gate():
        if act.in_gate(key):
            lives(pilot, key)
        return None                                 # inside: the waves and the next wave's portal
    info = act.gate_info(key)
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


# the gates' order for the "cycle" option (user request 2026-11-15: Alpha, Beta, Gamma ... round and round); keys the server does not have
# are skipped
CYCLE = ('alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'kappa', 'lambda', 'kronos', 'hades')


def next_gate(pilot, cur):
    """After gate `cur` (completed, or it cannot be played): the cycle's next gate that is ready or can be built, else (next_ready)
    another gate that is ready on X-1 -> its key or None."""
    c, act = pilot.cfg['gates'], pilot.act
    order = [k for k in CYCLE if act.gate_info(k)]
    failed = getattr(pilot, 'gate_failed', set())
    if c.get('cycle') and order:
        i = order.index(cur) if cur in order else -1
        for k in order[i + 1:] + order[:i + 1]:
            if k != cur and k not in failed and can_build(pilot, k):
                return k
    if c.get('next_ready'):
        for k in order + [k for k in act_keys(act) if k not in order]:
            info = act.gate_info(k)
            if k != cur and k not in failed and info and info['ready'] and (info['lives'] > 0 or lives(pilot, k)):
                return k
    return None


def act_keys(act):
    import galaxy_gates as GG
    return list(GG.GATES)


def goal(pilot, s, now):
    """Galaxy gate mode, off the gate map -> a label (it took the ship) or None. pilot.gate_key: the gate being played (the settings' gate
    at the start; the next one with next_ready / cycle)."""
    c = pilot.cfg['gates']
    if getattr(pilot, 'gate_start', None) != c['key']:           # the gate chosen in the panel changed: start from it
        pilot.gate_start = pilot.gate_key = c['key']
    key = pilot.gate_key or c['key']
    if not key:
        pilot.mode_end('gate_none')
        return 'gate_trip'
    if pilot.gate_done and not pilot.act.in_gate():
        pilot.gate_done = False
        pilot.gate_failed = set()                    # a gate was completed: every gate may be tried again
        info = pilot.act.gate_info(key)
        nxt = next_gate(pilot, key) if c.get('cycle') or c.get('next_ready') else None
        if nxt:
            pilot.note('{0} completed: on to the {1}.', info['name'] if info else key, pilot.act.gate_info(nxt)['name'])
            pilot.gate_key = key = nxt
        elif not c['repeat'] or info is None or not can_build(pilot, key):
            pilot.mode_end('gate_done')
            return 'gate_trip'
        else:
            pilot.note('{0} completed: playing it again.', info['name'])

    def end(reason):
        # the gate cannot be played (not built, no life, low lives, no route): with next_ready / cycle the next gate instead of stopping
        pilot.gate_failed = getattr(pilot, 'gate_failed', set()) | {key}
        nxt = next_gate(pilot, key) if (c.get('cycle') or c.get('next_ready')) and reason != 'gate_none' else None
        if nxt and nxt != key:
            pilot.note('{0} cannot be played: on to the {1}.', (pilot.act.gate_info(key) or {}).get('name', key), pilot.act.gate_info(nxt)['name'])
            pilot.gate_key = nxt
            return
        pilot.mode_end(reason)
    return run(pilot, s, now, key, end)
