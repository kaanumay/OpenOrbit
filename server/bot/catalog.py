"""The game as the bots know it: ships, lasers, generators, drones (prices from the shop's catalog, values from items.json),
the ship's power values, the difficulty and expected income of maps, the portal network.

Everything is generated from data: when a new ship, laser or alien is added (including through the World Editor) the bots recognize it
on their own. A bot's equipment is a plain dictionary (gear): {'ship': loot, 'laser': {loot: count}, 'kalkan': {loot: count}, 'speed': {loot: count},
'drone': {loot: count}, 'ammunition': loot}. outfit() places the items at hand into the slots in the best way.
"""
import functools, json, math, os
from collections import deque

import game_data as DATA
import paths as PTH
import map_links as H
import settings as SET

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = DATA.load('items.json')            # the world's: the bots fire with the same laser ammo multipliers and rocket damage as the player
NPC = DATA.load('npc.json')
COMBAT = NPC['combat']

# maps the bots roam: X-1..X-8, 4-1..4-5 (pirate maps need a key, gates and mode maps need a ticket)
MAPS = tuple(range(1, 30))
LASER_INTERVAL = COMBAT['laser_interval_sec']
NPC_INTERVAL = COMBAT['npc_attack_interval_sec']
SEARCH_SEC = 9.0             # searching for a target and approaching between two aliens (observed: 6-12 s on 1-x)
JUMP_SEC = 45.0           # flight from portal to portal + jump (average per map)
REPAIR_RATE = 0.012        # share of HP+shield regenerated per second outside combat (shield regeneration + repair robot, roughly)
AMMO = ('ammunition_laser_lcb-10', 'ammunition_laser_mcb-25', 'ammunition_laser_mcb-50')

_price = None


def prices():
    """lootId -> ('C' | 'U', price): the shop's standard catalog, including the World Editor's price and removal from sale."""
    global _price
    if _price is None:
        import shop as SHP
        p = PTH.template('responses.json') if 'responses.json' in PTH.TEMPLATES else os.path.join(HERE, 'data', 'responses.json')
        y = {}
        if p and os.path.exists(p):
            with open(p, encoding='utf8') as f:
                y = json.load(f)
        out = {i['lootId']: (i['currency'], i['price']) for c in SHP.catalog(y).values() for i in c}
        for loot, w in SHP.WORLD_SHOP.items():
            if w.get('on_sale') is False:
                out.pop(loot, None)
            elif w.get('price') is not None and (loot in out or w.get('category')):
                # also the products the World Editor added to the shop (LF-4, LF-5, keys, boosters ...; user request 2026-11-12: bots ignored them)
                out[loot] = (w.get('currency') or (out[loot][0] if loot in out else 'U'), w['price'])
        # packs with one kind of item (LF-5, OS-L, Basilisk, keys ...): the bot buys the item inside at the pack's price per piece
        for pack, rows in ITEMS.get('payment_packages', {}).items():
            if pack in out and isinstance(rows, list) and len(rows) == 1 and rows[0][1] > 0 and rows[0][0] not in out:
                cur, pr = out[pack]
                out[rows[0][0]] = (cur, pr / rows[0][1])
                PACK_OF[rows[0][0]] = pack
        for loot, v in ITEMS['drones'].items():
            out[loot] = ('C' if v['currency'] == 'credits' else 'U', v['prices'][0])
        _price = out
    return _price


PACK_OF = {}                 # item -> the pack it is bought in (prices(); the purchase event names the pack)


def price(loot, owner=0):
    """Purchase price ('C' | 'U', amount) or None. Drones depend on which one it is (owner: the number of the same drone at hand)."""
    d = ITEMS['drones'].get(loot)
    if d:
        if d.get('single') and owner:
            return None
        return ('C' if d['currency'] == 'credits' else 'U'), d['prices'][min(owner, len(d['prices']) - 1)]
    return prices().get(loot)


def ships():
    """Base ships that can be bought (designs excluded) -> items.json values."""
    return {k: v for k, v in ITEMS['ships'].items() if 'base' not in v and price(k)}


def lasers():
    return {k: v['damage'] for k, v in ITEMS['lasers'].items() if price(k) and not v.get('pet_only')}


def shield_generators():
    """For the ship: not the P.E.T.-only generators (SG3N-P01/PX01; a test bot filled its Citadel with them, 2026-11-12)."""
    return {k: v for k, v in ITEMS['shield_generators'].items() if price(k) and not v.get('pet_only')}


def speed_generators():
    return {k: v['speed'] for k, v in ITEMS['speed_generators'].items() if price(k) and not v.get('pet_only')}


def drone_room(drones, loot, n=1):
    """Can n more of this drone be fitted? Flax/Iris share max_drones (8), Apis and Zeus are one each outside it: 10 at most (wiki
    drones; player report 2026-11-02: bots flew 2 Apis + 2 Zeus, the box rewards were added without the single rule)."""
    if ITEMS['drones'][loot].get('single'):
        return drones.get(loot, 0) + n <= 1
    return sum(v for l, v in drones.items() if not ITEMS['drones'].get(l, {}).get('single')) + n <= ITEMS['max_drones']


def fix_drones(drones):
    """An old save's drones within the rule (drone_room): the extra ones are dropped."""
    out = {}
    for loot, n in drones.items():
        while n > 0 and loot in ITEMS['drones'] and drone_room(out, loot):
            out[loot] = out.get(loot, 0) + 1
            n -= 1
    drones.clear()
    drones.update(out)


# ------------------------------------------------------------------------------------------------------------ P.E.T.
# A bot's P.E.T. (user request 2026-11-12): gear['pet'] {'level', 'protocols': [loot], 'gears': [loot]}. It fires the bot's best laser from its
# laser slots, its HP soaks a little damage, protocols add their level-1 bonus, gears a small share (repair, kamikaze, ...).
PET = ITEMS['pet']
PET_LOOT = PET['loot']
PROTOCOL_EFFECT = {'laser': 'dps', 'hit': 'dps', 'alien': 'dps', 'shield': 'shield', 'hp': 'hp', 'evasion': 'ehp'}
GEAR_EFFECT = {'equipment_petgear_g-rep1': ('ehp', 0.03), 'equipment_petgear_csr-02': ('ehp', 0.04), 'equipment_petgear_g-kk1': ('dps', 0.03),
               'equipment_petgear_g-hr1': ('dps', 0.03), 'equipment_petgear_g-fs1': ('ehp', 0.02)}


def pet_slots(gear):
    """The P.E.T.'s slots at its level {'lasers', 'generators', 'gears', 'protocols'} (no P.E.T.: None)."""
    p = gear.get('pet')
    if not p:
        return None
    lv = PET['levels'][max(0, min(len(PET['levels']), int(p.get('level', 1)))) - 1]
    return lv['slot']


def pet_add(gear, loot):
    """The gear with this P.E.T. purchase applied, or None if it does not fit (no P.E.T. yet, slots full, already has it)."""
    p = gear.get('pet')
    if loot == PET_LOOT:
        return None if p else dict(gear, pet={'level': 1, 'protocols': [], 'gears': []})
    if not p:
        return None
    s = pet_slots(gear)
    if (loot.startswith('equipment_aiprotocol_') and loot in PET['protocols'] and len(p['protocols']) < s['protocols']
            and p['protocols'].count(loot) < 2):                      # at most two of a kind (a test bot bought six hit protocols)
        return dict(gear, pet=dict(p, protocols=p['protocols'] + [loot]))
    if loot.startswith('equipment_petgear_') and loot in PET['gears'] and loot not in p['gears'] and len(p['gears']) < s['gears']:
        return dict(gear, pet=dict(p, gears=p['gears'] + [loot]))
    return None


# ------------------------------------------------------------------------------------------------------------ modules, cannons, drives, lenses
# (user request 2026-11-12) gear['modules'] [loot]: ship modules (ship_module.M, not the unstable ones): only on the ships in their list, the
# ship's module slots, one per type (DAMAGE, HP, SHIELD, SPECIAL). gear['cannons'] / ['drives'] / ['lenses'] [loot]: particle items, in the
# ship's own slots of that kind (most ships have none): cannons one of each type and one shot every 4 s for all (particle.py), drives an area
# field, lenses defence against players.
MODULE_EFFECT = {'laser': 'dps', 'npc': 'dps', 'laser_hit_chance': 'dps', 'hp': 'hp', 'shield': 'shield', 'evasion': 'ehp', 'speed': 'speed',
                 'ep': 'income', 'honor': 'income'}
UNSTABLE_EFFECT = {'DAMAGE': 'dps', 'HP': 'hp', 'SHIELD': 'shield', 'SPECIAL': 'speed'}     # an unstable module's main attribute by its type
SPECIAL = ('equipment_shipupgrade_', 'equipment_weapon_cannon_', 'equipment_weapon_drive_', 'equipment_lens_', 'equipment_cannon_shield_')
SPECIAL_KINDS = ('modules', 'cannons', 'drives', 'lenses', 'breakers')


@functools.lru_cache(maxsize=1)
def _special_data():
    import ship_module as GM
    import particle as PC
    return GM, PC


def is_special(loot):
    """P.E.T. items, modules and particle items: the bot keeps them in gear lists (special_add)."""
    return loot == PET_LOOT or loot.startswith(('equipment_aiprotocol_', 'equipment_petgear_') + SPECIAL)


def special_slots(gear, kind):
    GM, PC = _special_data()
    ship = gear['ship']
    if kind == 'modules':
        return GM.slots(ship)
    return PC.slots(ship, {'cannons': 'cannon', 'drives': 'drive', 'lenses': 'lens', 'breakers': 'cannonShield'}[kind])


def module_ok(gear, loot):
    """A normal module only on the ships in its list; an unstable one rolls its ships when bought (counted as valid, see module_effect)."""
    GM, _ = _special_data()
    m = GM.M.get(loot) or {}
    return bool(m) and ('unstable' in m or gear['ship'] in m.get('ships', []))


def module_effect(gear, loot):
    """{effect: share} of a module on the ship it is on. Unstable: the mean of its main attribute's range (mostly the 'caps' range, sometimes
    the higher one), full on the ships it prefers, half elsewhere (its ships are rolled: often not the bot's)."""
    GM, _ = _special_data()
    m = GM.M[loot]
    if 'unstable' not in m:
        return {MODULE_EFFECT[k]: v for k, v in m.get('effects', {}).items() if k in MODULE_EFFECT}
    iv = m['unstable']['interval']
    caps, low = iv.get('caps') or [0, 0], iv.get('lowercase') or iv.get('caps') or [0, 0]
    v = (0.8 * sum(caps) / 2 + 0.2 * sum(low) / 2) / 100.0
    if gear['ship'] not in (m['unstable'].get('preference') or []):
        v *= 0.5
    k = UNSTABLE_EFFECT.get(m['type'])
    return {k: v * (0.5 if k == 'speed' else 1)} if k else {}


def special_add(gear, loot):
    """The gear with this P.E.T. / module / particle purchase, or None if it does not fit."""
    if loot == PET_LOOT or loot.startswith(('equipment_aiprotocol_', 'equipment_petgear_')):
        return pet_add(gear, loot)
    GM, PC = _special_data()
    if loot.startswith('equipment_shipupgrade_'):
        kind = 'modules'
        if not module_ok(gear, loot) or any(GM.M[x]['type'] == GM.M[loot]['type'] for x in gear.get(kind, []) if x in GM.M):
            return None
    elif loot.startswith('equipment_weapon_cannon_'):
        kind = 'cannons'
        c = PC.CANNONS.get(loot)
        limit = PC.same_type_limit()                  # cannons of one type per ship (World Editor; the game: 1, 0 = no limit)
        if not c or (c.get('ship') and c['ship'] != gear['ship']) or (
                limit and sum(PC.CANNONS.get(x, {}).get('type') == c['type'] for x in gear.get(kind, [])) >= limit):
            return None
    elif loot.startswith('equipment_cannon_shield_'):
        kind = 'breakers'
        if loot not in PC.SHIELDS:
            return None
    elif loot.startswith('equipment_weapon_drive_'):
        kind = 'drives'
        if loot not in PC.DRIVES:
            return None
    elif loot.startswith('equipment_lens_'):
        kind = 'lenses'
        if loot not in PC.LENSES:
            return None
    else:
        return None
    have = list(gear.get(kind, []))
    if len(have) >= special_slots(gear, kind):
        return None
    return dict(gear, **{kind: have + [loot]})


def special_bonus(gear, laser_dps):
    """{'dps': share, 'hp', 'shield', 'ehp', 'speed', 'flat_dps': damage/s} from the modules (valid on this ship) and particle items in slots."""
    if not any(gear.get(k) for k in SPECIAL_KINDS):
        return {}
    GM, PC = _special_data()
    out = {}
    seen = set()
    for loot in gear.get('modules', [])[:special_slots(gear, 'modules')]:
        if module_ok(gear, loot) and GM.M[loot]['type'] not in seen:
            seen.add(GM.M[loot]['type'])
            for k, v in module_effect(gear, loot).items():
                out[k] = out.get(k, 0) + v
    if out.get('income'):                          # EP / honor modules: more income, counted as a little more damage (faster progress)
        out['dps'] = out.get('dps', 0) + 0.25 * out.pop('income')
    cannons = [PC.CANNONS[x] for x in gear.get('cannons', [])[:special_slots(gear, 'cannons')] if x in PC.CANNONS]
    if cannons:                                   # one shot every interval_sec for all cannons: the best one fires
        out['flat_dps'] = max(c['base'] for c in cannons) * PC.C['hit'] / PC.C['interval_sec']
    drives = [PC.DRIVES[x] for x in gear.get('drives', [])[:special_slots(gear, 'drives')] if x in PC.DRIVES]
    if drives:                                    # each drive one field per cooldown, hitting once a second for duration_sec
        out['flat_dps'] = out.get('flat_dps', 0) + sum(d['damage'] for d in drives) * PC.DR['hit'] * PC.DR['duration_sec'] / PC.DR['cooldown_sec']
    lenses = [PC.LENSES[x] for x in gear.get('lenses', [])[:special_slots(gear, 'lenses')] if x in PC.LENSES]
    if lenses:
        out['ehp'] = out.get('ehp', 0) + sum(l['defense'] for l in lenses) / 30000.0     # against players only: a small share (0.5% per Omega)
    breakers = [PC.SHIELDS[x] for x in gear.get('breakers', [])[:special_slots(gear, 'breakers')] if x in PC.SHIELDS]
    if breakers:                                  # defence against particle weapons and their extra attributes (damage to aliens of their element)
        out['ehp'] = out.get('ehp', 0) + sum(b['defense'] for b in breakers) / 30000.0
        out['dps'] = out.get('dps', 0) + 0.004 * sum(b.get('extra', 1) for b in breakers)
    return out


def pet_bonus(gear):
    """{'dps': share, 'shield', 'hp', 'ehp'} from the P.E.T.'s protocols, gears and level; {} without a P.E.T."""
    p = gear.get('pet')
    if not p:
        return {}
    out = {}
    lv = PET['levels'][max(0, min(len(PET['levels']), int(p.get('level', 1)))) - 1]
    out['dps'] = lv.get('damage', 0)
    out['shield'] = lv.get('shield', 0)
    for loot in p.get('protocols', []):
        for k, v in PET['protocols'].get(loot, {}).items():
            if k in PROTOCOL_EFFECT and isinstance(v, list) and v:
                out[PROTOCOL_EFFECT[k]] = out.get(PROTOCOL_EFFECT[k], 0) + v[0]
            elif k != 'price' and isinstance(v, list):
                out['other'] = out.get('other', 0) + 0.004          # cargo, range, boxes, fuel, HEAT: a little (bought last)
    for loot in p.get('gears', []):
        k, v = GEAR_EFFECT.get(loot, ('other', 0.006))
        out[k] = out.get(k, 0) + v
    return out


def new_gear():
    return {'ship': 'ship_phoenix', 'laser': {'equipment_weapon_laser_lf-1': 1}, 'shield': {}, 'speed': {}, 'drone': {},
            'ammunition': AMMO[0]}


# ------------------------------------------------------------------------------------------------------------ power
def outfit(gear, shield_share=0.6):
    """Placement of the items at hand into the slots -> {'laser': [damage...], 'kalkan': [(shield, absorption)...], 'speed': [speed...], ...}.
    Laser slots: ship + drones (Flax 1, Iris 2); generator slots are the ship's, shield_share of them go to the shield (by personality)."""
    g = ITEMS['ships'].get(gear['ship']) or ITEMS['ships']['ship_phoenix']
    drone_slots = sum(ITEMS['drones'].get(d, {}).get('slot', 1) * n for d, n in gear.get('drone', {}).items())
    lasers = sorted((ITEMS['lasers'][l]['damage'] for l, n in gear.get('laser', {}).items() for _ in range(n) if l in ITEMS['lasers']),
                reverse=True)[:g['laser'] + drone_slots]
    shields = sorted(((ITEMS['shield_generators'][k]['shield'], ITEMS['shield_generators'][k]['absorb'])
                 for k, n in gear.get('shield', {}).items() for _ in range(n) if k in ITEMS['shield_generators']), reverse=True)
    speeds = sorted((ITEMS['speed_generators'][k]['speed'] for k, n in gear.get('speed', {}).items() for _ in range(n)
                 if k in ITEMS['speed_generators']), reverse=True)
    slot = g['generators']
    nk = min(len(shields), max(int(round(slot * shield_share)), slot - len(speeds)))
    n_speed = min(len(speeds), slot - nk)
    return {'ship': g, 'laser': lasers, 'shield': shields[:nk], 'speed': speeds[:n_speed], 'laser_slots': g['laser'] + drone_slots, 'gen_slot': slot}


def drone_set(gear):
    """Team bonus if all drones share the same bonus design (Havoc, Hercules ...) (same rule as player_profile.design_mods), otherwise {}."""
    n = sum(gear.get('drone', {}).values())
    t = ((gear.get('drone_design') or {}).get('design') or [])[:n]
    return ITEMS['drone_designs'].get(t[0], {}).get('set_bonus', {}) if n and len(t) == n and t[0] and len(set(t)) == 1 else {}


def values(gear, shield_share=0.6):
    """The bot's combat values: dps (damage per second, against an alien), HP, shield, absorption, ehp (effective HP), speed, power score."""
    y = outfit(gear, shield_share)
    multiplier = ITEMS['laser_ammo'].get(gear.get('ammunition'), {}).get('multiplier', 1)
    damage = sum(y['laser']) * multiplier * 0.88 * COMBAT['laser_hit_chance']          # 0.88: the mean of the random roll (0.76-1.0)
    set_bonus = drone_set(gear)
    drone_slots = sum(ITEMS['drones'].get(d, {}).get('slot', 1) * n for d, n in gear.get('drone', {}).items())
    damage *= 1 + set_bonus.get('drone_laser', 0) * min(1.0, drone_slots / max(1, len(y['laser'])))        # Havoc: only to the drone lasers
    dps = damage / LASER_INTERVAL
    shield = sum(k for k, _ in y['shield'])
    absorb = (sum(k * e for k, e in y['shield']) / shield) if shield else 0.0
    hp = y['ship']['hp'] * (1 + set_bonus.get('hp', 0))               # Hercules set: +20% HP
    pb = pet_bonus(gear)
    if pb:                                                    # P.E.T.: its own lasers (the bot's best laser in its slots), HP that soaks some damage
        best = max(y['laser'], default=0)
        dps += pet_slots(gear)['lasers'] * best * multiplier * 0.88 * COMBAT['laser_hit_chance'] / LASER_INTERVAL
        dps *= 1 + pb.get('dps', 0) + pb.get('other', 0)
        shield *= 1 + pb.get('shield', 0)
        hp *= 1 + pb.get('hp', 0)
    sb = special_bonus(gear, dps)
    if sb:                                                    # ship modules, cannons, drives, lenses
        dps = dps * (1 + sb.get('dps', 0)) + sb.get('flat_dps', 0)
        shield *= 1 + sb.get('shield', 0)
        hp *= 1 + sb.get('hp', 0)
    ehp = hp + shield * 2.5 * min(1.0, absorb + 0.2)         # the shield absorbs most of the damage and refills between targets
    if pb:
        ehp = (ehp + PET.get('hp', 0) * 0.3) * (1 + pb.get('ehp', 0))
    if sb.get('ehp'):
        ehp *= 1 + sb['ehp']
    speed = (y['ship']['base_speed'] + sum(y['speed'])) * (1 + sb.get('speed', 0))
    return dict(dps=dps, hp=hp, shield=shield, absorb=absorb, ehp=ehp, speed=speed, power=power_score(dps, ehp),
                laser=len(y['laser']), laser_slots=y['laser_slots'], gen=len(y['shield']) + len(y['speed']), gen_slot=y['gen_slot'])


def power_score(dps, ehp):
    """A single power number: the geometric mean of dps and effective HP (Phoenix + LF-1 ≈ 4, Goliath with LF-3, B02 and 8 Iris ≈ 100)."""
    return math.sqrt(max(dps, 0) * max(ehp, 0)) / 490.0


# ------------------------------------------------------------------------------------------------------------ maps
_npc_cache = {}
_map_npc_cache = {}


def npc_value(tip):
    """The alien's values for the bot (read-only; npc.json is loaded once on import, the result is cached)."""
    if tip in _npc_cache:
        return _npc_cache[tip]
    t = NPC['types'].get(tip)
    v = None if not t else dict(
        tip=tip, name=t['name'], ehp=t['hp'] + t['shield'], dps=t['damage'] * t.get('hit', COMBAT['npc_hit_chance'])
        / t.get('shot_interval_sec', NPC_INTERVAL), aggressive=bool(t.get('aggressive')), reward=t['reward'], speed=t['speed'],
        uid=t.get('npc_id', 0))
    _npc_cache[tip] = v
    return v


def map_npcs(map_id):
    """[(npc value, count)]: the permanent aliens of the map (npc.json maps; read-only, cached)."""
    if map_id in _map_npc_cache:
        return _map_npc_cache[map_id]
    out = []
    for r in (NPC['maps'].get(str(map_id)) or {}).get('npc', []):
        v = npc_value(r['tip'])
        if v and r.get('count', 0) > 0:
            out.append((v, r['count']))
    _map_npc_cache[map_id] = out
    return out


_map_cache = {}


def evaluate_map(map_id, dps, ehp, courage=0.5):
    """A ship of this power grinding aliens on a map -> {ep_per_hour, credits_per_hour, uridium_per_hour, honor_per_hour, deaths_per_hour (expected deaths
    per hour), targets [type], kills {type: kills per hour}, difficulty (0 easy .. 1+ deadly)}. courage (0-1): the most dangerous alien it
    finds worth killing (damage taken / effective HP limit). Per alien: kill time = effective HP / dps; damage taken = the alien's dps x time
    (always, since it is either aggressive or retaliates when hit); repair in between. Results are cached for (map, rounded power)."""
    key = (map_id, int(dps // 5), int(ehp // 5000), round(courage, 1))
    if key in _map_cache:
        return _map_cache[key]
    limit = 0.25 + 0.5 * courage
    total = dict(ep=0.0, credits=0.0, uridium=0.0, honor=0.0)
    duration = 0.0
    death = 0.0
    targets = []
    kills = {}
    heavy = 0.0
    for v, count in map_npcs(map_id):
        if dps <= 0:
            break
        t = v['ehp'] / dps
        claimed = v['dps'] * t
        ratio = claimed / max(ehp, 1)
        if v['aggressive']:
            heavy += count * min(2.0, ratio)
        if ratio > limit:
            continue
        targets.append(v['tip'])
        kind = t + SEARCH_SEC + claimed / max(ehp * REPAIR_RATE, 1)
        kills[v['tip']] = count
        for k in total:
            total[k] += v['reward'].get(k, 0) * count
        duration += kind * count
        death += count * max(0.0, ratio - 0.15) ** 2 * 0.15        # occasionally several aliens at once and bad luck
    difficulty = heavy / 40.0
    if duration <= 0:
        r = dict(ep_per_hour=0, credits_per_hour=0, uridium_per_hour=0, honor_per_hour=0, deaths_per_hour=1.0 + difficulty, targets=[], difficulty=difficulty + 1,
                 kills={})
    else:
        k = 3600.0 / duration
        r = dict(ep_per_hour=total['ep'] * k, credits_per_hour=total['credits'] * k, uridium_per_hour=total['uridium'] * k,
                 honor_per_hour=total['honor'] * k, deaths_per_hour=death * k / max(1, len(targets)) + difficulty * 0.4, targets=targets,
                 difficulty=difficulty, kills={t: n * k for t, n in kills.items()})
    if len(_map_cache) > 20000:
        _map_cache.clear()
    _map_cache[key] = r
    return r


_ENTRY = {}


def can_enter(map_id, company, level):
    k = (map_id, company, bool(SET.get('no_level_limit')))     # a new key if the panel's level restriction setting changes
    if k not in _ENTRY:
        _ENTRY[k] = H.level_required(map_id, company)
    return level >= _ENTRY[k]


def neighbors(map_id, company):
    """Maps reachable by portal (excluding paid / keyed portals)."""
    # the World Editor's custom maps too (Boss A / B ...: user request 2026-11-15, Auto Mode never flew there); they are dead ends behind their
    # entry portal, so no route between the ordinary maps passes through them
    return [g['target'] for g in H.gates(map_id, company) if not g.get('fee') and (g['target'] in MAPS or g['target'] in H.CUSTOM)
            and g.get('only_company') in (None, company)]


def route(source, target, company, level):
    """Shortest portal route [source, ..., target] (does not pass through maps that cannot be entered) or None."""
    r = _route(int(source), int(target), company, level, bool(SET.get('no_level_limit')))     # a new key if the setting changes (can enter)
    return list(r) if r is not None else None


@functools.lru_cache(maxsize=8192)
def _route(source, target, company, level, _unrestricted=False):
    if source == target:
        return (source,)
    previous = {source: None}
    q = deque([source])
    while q:
        m = q.popleft()
        for n in neighbors(m, company):
            if n in previous or not can_enter(n, company, level):
                continue
            previous[n] = m
            if n == target:
                out = [n]
                while previous[out[-1]] is not None:
                    out.append(previous[out[-1]])
                return tuple(out[::-1])
            q.append(n)
    return None


def ev(company):
    """The company's base map (X-1)."""
    return {1: 1, 2: 5, 3: 9}[company]


# ------------------------------------------------------------------------------------------------------------ cargo
CARGO_ORE = frozenset((0, 1, 2, 4, 5, 6, 7, 8, 28))       # ores that take up cargo space (player_profile.CARGO_ORES; Xenomit does not)


def sell_maps(company):
    """The company's own stations where ore is sold: X-1 and X-8 (in the game trading happens only at a station)."""
    return {1: (1, 20), 2: (5, 24), 3: (9, 28)}[company]


def ore_prices(honor, multiplier=1.0):
    """Refinery prices: base + honor/divisor, capped (same formula as world.ore_prices)."""
    out = {}
    for t, (base, divisor, cap) in ITEMS['ores']['prices'].items():
        v = min(cap, base + (int(max(0, honor) // divisor) if divisor else 0))
        out[int(t)] = int(round(v * multiplier))
    return out


def cargo_capacity(gear):
    from . import extras as EX
    return int(int((ITEMS['ships'].get(gear['ship']) or ITEMS['ships']['ship_phoenix']).get('cargo') or 100)
               * EX.cargo_multiplier(gear))                  # G3X-CRGO-X: double


def npc_cargo(tip, level=1, game_map=None):
    """The ores in an alien's cargo box {type: count}; they decrease at high level on the X-1 maps (npc.json x1_cargo)."""
    cargo = {int(k): int(v) for k, v in ((NPC['types'].get(str(tip)) or {}).get('cargo') or {}).items() if int(v) > 0}
    if game_map is not None and H.map_class(game_map) == 'X-1':
        import settings as SET
        if SET.get('x1_cargo'):
            f = next((k for l, k in reversed(COMBAT['x1_cargo']) if level >= l), 1)
            cargo = {t: int(v * f) for t, v in cargo.items() if int(v * f) > 0}
    return cargo


def pvp_map(map_id, company):
    """Is it a map where players of another company are met (everywhere except one's own X-1/X-2; 4-X and other companies' maps)."""
    c = H.company(map_id)
    return c != company or H.map_class(map_id) not in ('X-1', 'X-2')
