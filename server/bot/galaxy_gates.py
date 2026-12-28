"""Galaxy Gates: the generator (energy, spin, part, multiplier) and the gate run (the player's rules and tables: galaxy_gates.py,
data/gates.json).

  energy    comes from bonus boxes and rewards (resource_extra-energy); otherwise 100 U per spin (quester and rich bots)
  spin      the probabilities are the game's: ammo 67, Xenomit 12, voucher 3, part 13, Nano Hull 4, daily disc 1; the part of Alpha/Beta/Gamma
            goes to one of the three; a duplicate part raises the multiplier (up to 5), with the game's "duplicate to the missing one" share
  run       when a gate is built the bot (if strong enough) moves to the gate map (leaves your map); time and success come from the
            waves' aliens: total HP / the bot's damage, damage taken / the bot's HP x number of lives. On success the gate's reward and its
            aliens' kill rewards; on failure the gate (with its parts) is lost. The Kronos part comes from the other gates.
  calendar  the player's gate days (event_calendar.py): weekend energy -15%, double Kronos parts on Saturday, GG Double Rewards on Sunday, the
            events' own gate rewards (LF-4 day ...). Rich bots spin more on the cheap days, patient ones keep a built gate for the double day
State bot.k['gate'] = {'part': {gate: count}, 'built': [gate ...], 'multiplier': n, 'kronos': count}.
"""
import random

import game_data as DATA

from . import catalog as K

D = DATA.shared('gates.json')                  # read only (game_data.shared)
GATES = D['gates']
ABG = ('alpha', 'beta', 'gamma')
ORDER = ('alpha', 'beta', 'gamma', 'lambda', 'hades', 'delta', 'epsilon', 'kappa', 'zeta', 'streuner')
ENERGY = 'resource_extra-energy'
PROBABILITY = {c: w for c, w in D['probability']}            # 1 ammo, 2 resource, 3 voucher, 4 part, 5 special, 6 log
SAVE_SEC = 86400.0             # behaviour: a patient pilot keeps a built gate at most this long for the double rewards
_difficulty = {}
_soon = [-1e18, False]


def on_day(bot, key):
    """Is this calendar event on for the bot (not in a new pack's simulated past)."""
    from . import events as EV
    return not bot.__dict__.get('_past') and key in EV._refresh()['active']


def energy_price(bot):
    """The price of one spin: the weekend's discount as for the player (galaxy_gates.Gates.energy_price)."""
    sale = D['weekend_discount'] if on_day(bot, 'gate_weekend') else 0
    return D['energy_price'] * (1 - sale) * bot.game_settings.multiplier('shop_price')


def double_day_soon(now):
    """GG Double Rewards starts within SAVE_SEC and is not on yet."""
    import event_calendar as CAL
    if abs(now - _soon[0]) > 600:
        _soon[:] = now, not CAL.is_active('gg_double_reward', now) and CAL.is_active('gg_double_reward', now + SAVE_SEC)
    return _soon[1]


def state(bot):
    return bot.k.setdefault('gate', {'part': {}, 'built': [], 'multiplier': 0, 'kronos': 0})


def stock(bot):
    from . import weapons as WP
    return WP.stock(bot)


def difficulty(gate):
    """Cache each wave's durability, weapons and movement, and the gate's kill rewards."""
    if gate in _difficulty:
        return _difficulty[gate]
    import ast
    waves = GATES[gate].get('waves') or []
    if isinstance(waves, str):
        waves = ast.literal_eval(waves)
    out, reward = [], {}
    for d in waves:
        ehp, threats = 0.0, []
        for u in d.get('alien_spawns', []):
            n = u.get('count', 1)
            ehp += n * (u.get('hp', 0) + u.get('shield', 0))
            npc = K.NPC['types'].get(u.get('type'), {})
            speed = u.get('speed', npc.get('speed', 0))
            reach = npc.get('range') or K.COMBAT['npc_range' if speed > 0 else 'npc_fixed_range']
            damage = min(n, 2) * u.get('damage', 0) * K.COMBAT['npc_hit_chance'] * 0.6 / K.NPC_INTERVAL
            threats.append((speed, reach, damage))
            for k, v in (u.get('reward') or {}).items():
                reward[k] = reward.get(k, 0) + v * n
        out.append((ehp, threats))
    _difficulty[gate] = (out, reward)
    return _difficulty[gate]


def estimate(bot, gate):
    """Run estimate -> (time s, expected number of deaths). In a gate players use their best ammo (the strongest in stock x2-x4);
    between waves the shield refills and the ship is repaired."""
    from . import weapons as WP
    from . import playstyle
    waves, _ = difficulty(gate)
    d = bot.value()
    s = WP.stock(bot)
    multiplier = max([WP.multiplier(c) for c in ('ammunition_laser_ucb-100', WP.MCB50, WP.MCB25, WP.LCB) if s.get(c, 0) > 1000] or [1])
    dps = max(1.0, d['dps'] * multiplier * 1.15)                 # rockets
    duration = death = 0.0
    distance = playstyle.combat_distance(bot, K.COMBAT['laser_range'])
    skill = playstyle.skill(bot, 'combat')
    for ehp, threats in waves:
        # A pilot that can outrun and outrange a wave avoids fire while holding its orbit.
        incoming_dps = sum(damage * (1 - skill) if d['speed'] >= speed and distance > reach else damage
                           for speed, reach, damage in threats)
        t = ehp / dps
        duration += t
        death += t * incoming_dps / max(1.0, d['ehp'] * 3)
    return duration, death


# ------------------------------------------------------------------------------------------------------------ generator
def draw(bot, gate, n):
    """n spins (energy first, then 100 U) -> the number done."""
    st = state(bot)
    s = stock(bot)
    crafted = 0
    price = energy_price(bot)
    for _ in range(n):
        if s.get(ENERGY, 0) > 0:
            s[ENERGY] -= 1
        elif not bot.pay('U', price):
            break
        crafted += 1
        _draw(bot, st, gate)
        if gate in st['built'] or (gate in ABG and all(k in st['built'] for k in ABG)):
            break
    if s.get(ENERGY) == 0:
        s.pop(ENERGY, None)
    if crafted:
        bot.ist('gate_draw', crafted)
    return crafted


def _draw(bot, st, gate):
    from . import weapons as WP
    r = bot.r
    cat = r.choices(list(PROBABILITY), weights=list(PROBABILITY.values()))[0]
    if cat == 4:
        k = r.choice([x for x in ABG if x not in st['built']] or [gate]) if gate in ABG else gate
        total = GATES[k]['part']
        var = st['part'].get(k, 0)
        missing = (total - var) / total
        new_ = r.random() < missing + (1 - missing) * 0.5 or st['multiplier'] >= D['max_multiplier']
        if new_:
            earn = 1 + (st['multiplier'] if st['multiplier'] >= D['max_multiplier'] else 0)
            st['multiplier'] = 0 if earn > 1 else st['multiplier']
            st['part'][k] = min(total, var + earn)
            if st['part'][k] >= total and k not in st['built']:
                st['built'].append(k)
                bot.event('gate_set_up', gate=GATES[k]['name'])
        else:
            st['multiplier'] = min(D['max_multiplier'], st['multiplier'] + 1)
        return
    if cat == 1:
        loot, _, count = r.choice(D['ammunition'])
        WP.add(bot, loot, count)
    elif cat == 2:
        bot.k.setdefault('cargo', {})
        bot.k['cargo']['3'] = bot.k['cargo'].get('3', 0) + r.randint(*D['xenomit'])
    elif cat == 3:
        stock(bot)['resource_jumpvoucher'] = stock(bot).get('resource_jumpvoucher', 0) + 1
    elif cat == 6:
        stock(bot)['resource_logfile'] = stock(bot).get('resource_logfile', 0) + 1


def target_gate(bot):
    """Choose a passable, unbuilt gate, prioritizing the least completed and using the normal gate order for ties."""
    st = state(bot)
    times = bot.k.get('gate_times', {})
    completed = st.get('done', ())
    from . import passes as PASS
    wanted = PASS.wanted_gates(bot)                      # a gate that an open pass quest asks for first
    # Keep the normal unlock order for ties, then explore other passable gates.
    for k in sorted(ORDER, key=lambda key: (key not in wanted, times.get(key, {}).get('number', int(key in completed)))):
        if k in st['built'] or GATES[k].get('not_producible'):
            continue
        duration, death = estimate(bot, k)
        if death < GATES[k]['hp'] * 1.5:
            return k
    return None


def generator(bot):
    """At decision time: spins if it has energy; a quester and a rich bot also with uridium (permission 'gate', from level 10)."""
    if not bot.permission.get('gate', True) or bot.level < 10:
        return 0
    k = target_gate(bot)
    if not k:
        return 0
    n = stock(bot).get(ENERGY, 0)
    t = bot.o('frugality')
    if bot.o('ambition') + bot.o('rivalry') > 1.1 and bot.k['uridium'] > D['energy_price'] * 300 * (1 + 2 * t):
        share = 0.25 if on_day(bot, 'gate_weekend') else 0.15      # behaviour: more on the cheap days
        n += int(bot.k['uridium'] * share // max(1.0, energy_price(bot)))
    return draw(bot, k, min(n, 200)) if n else 0


# ------------------------------------------------------------------------------------------------------------ run
def run_result(bot, gate, rng=random):
    """Result of the run -> (did it succeed, time s)."""
    duration, death = estimate(bot, gate)
    death = rng.gauss(death, 0.3 * death + 0.2)
    return death < GATES[gate]['hp'], duration * rng.uniform(1.1, 1.6) + 120


def grant_reward(bot, gate, speed=1.0):
    """The gate's completion reward and its aliens' kill rewards; the Kronos part. On GG Double Rewards Day the player's rule (Gates.finish):
    EP, honor, Xenomit, log disks, vouchers, green keys, ammo and lucky items twice; uridium, UCB-100 and the aliens' rewards once."""
    from . import weapons as WP
    x2 = 2 if on_day(bot, 'gg_double_reward') else 1
    o = GATES[gate].get('reward') or {}
    if isinstance(o, str):
        import ast
        o = ast.literal_eval(o)
    _, aliens = difficulty(gate)
    bot.reward('quest', speed, ep=o.get('ep', 0) * x2 + aliens.get('ep', 0), honor=o.get('honor', 0) * x2 + aliens.get('honor', 0),
             uridium=o.get('uridium', 0) + aliens.get('uridium', 0), credits=aliens.get('credits', 0))
    for loot, n in (o.get('ammunition') or {}).items():
        WP.add(bot, loot, n * (1 if loot == WP.UCB else x2))
    if o.get('xenomit'):
        bot.k.setdefault('cargo', {})
        bot.k['cargo']['3'] = bot.k['cargo'].get('3', 0) + o['xenomit'] * x2
    s = stock(bot)
    for loot, n in (('resource_logfile', o.get('log_disk', 0)), ('resource_jumpvoucher', o.get('voucher', 0)),
                    ('resource_booty-key', (o.get('booty') or {}).get('green_key', 0))):
        if n:
            s[loot] = s.get(loot, 0) + n * x2
    st = state(bot)
    for c in o.get('chance') or ():                  # the gate's laser chance (LF-4: Epsilon first run sure, Kappa, Hades): the bots' only source of
        loot = c.get('item', '')                     # lasers above the shop's LF-3 (player report 2026-11-02: rich generals with weak lasers)
        if loot in K.ITEMS['lasers'] and (c.get('first_guaranteed') and gate not in st.get('done', ()) or random.random() < c.get('probability', 0)):
            bot.add(loot, c.get('count', 1) * x2)
    if gate != 'kronos':
        st['kronos'] = min(GATES['kronos']['part'], st['kronos'] + (2 if on_day(bot, 'kronos_day') else 1))
        if st['kronos'] >= GATES['kronos']['part'] and 'kronos' not in st['built']:
            st['built'].append('kronos')
    if gate not in st.setdefault('done', []):
        st['done'].append(gate)                      # gate ring (appearance.rings)
    if not bot.__dict__.get('_past'):
        event_reward(bot, gate)
    bot.ist('gate_done')
    from . import passes as PASS
    PASS.note(bot, 'gate', 1, type='%s_GATE' % gate.upper())
    bot.event('gate_done', gate=GATES[gate]['name'])


def event_reward(bot, gate, rng=random):
    """The running events' rewards for this gate, as for the player: fragments and keys, one of a choice (LF-4 day), a package's items.
    Ships and looks are left out: a bot flies what it bought (goals/shopping.py) and picks its looks itself (appearance.py)."""
    import event_calendar as CAL
    from . import loot as LT
    rows = [(l, n) for l, n, p in CAL.gate_rewards(gate) if rng.random() < p]
    for s in CAL.gate_choices(gate):
        if rng.random() < s['probability']:
            row = rng.choices(s['choice'], [r[2] if len(r) > 2 else 1 for r in s['choice']])[0]
            rows += row[1] if row[0] == LT.LOOT.PACKAGE else [row[:2]]
    for s in CAL.gate_bundles(gate):
        if rng.random() < s['probability']:
            rows += [(l, n) for l, n, p in s['items'] if rng.random() < p]
    for loot, n in rows:
        if not loot.startswith('ship_') and '_designs_' not in loot:
            LT.give(bot, loot, n)


def record_duration(save, key, sec):
    """The gate's completion time (statistics; player request 2026-10-30) -> save['gate_times'][key] {best, last, number} (s)."""
    d = save.setdefault('gate_times', {}).setdefault(key, {'best': 0, 'last': 0, 'number': 0})
    sec = int(max(1, sec))
    d.update(last=sec, number=d['number'] + 1, best=min(d['best'], sec) if d['best'] else sec)
    return d


def can_run(bot):
    """A built and passable gate or None."""
    from . import passes as PASS
    built = state(bot)['built']
    wanted = PASS.wanted_gates(bot) if len(built) > 1 else ()
    for k in sorted(built, key=lambda k: k not in wanted):
        if estimate(bot, k)[1] < GATES[k]['hp']:
            return k
    return None
