"""Xeno Resonator (roadmap Ö6; data data/items_o6.json 'resonator' <- tools/items_o6.py, source belgeler/wiki/items_o6.json; the 1.1.119
client's own system in 'resonator.xeno').

Client 1.1.114-1.1.117: only the texts exist (no item data, icon or hangar slot). The Synthesis window's Resonator tab works with server
data (live test 2026-10-18): SynthesisGroupCommand group synthesis_resonator_title, left buttons synthesis_resonator_strike / _aegis; the
items have a "?" icon, their names in the tooltip from the client's texts.
  C: 3 of the type's resources (resource_attack-* / resource_defensive-*) + 1,000 U. The cost row is the resource the player holds most of.
  UC..UL: 4 of the quality below (the first selected is the main resonator) + uridium. The player's best Strike Resonator is active.

Client 1.1.119 (2026-11-23, read from its code): the resonators are its own items (Equipment data: class XenoResonatorType, type
DRIVE_ATK = Strike, DRIVE_DEF = Aegis). A resonator's level is its quality (C 1 ... UL 7, the hangar item's `level`;
XenoResonatorLevelConfigModule.lootId names each level's item) and it has at most one effect (hangar item extAttributes xenoEffectId /
xenoEffectLevel; xenoLocked keeps it out of synthesis). The server answers:
  XenoResonatorConfigRequest -> XenoResonatorConfigResult {status 1, gems per type: levels (lootId, damageBasisPoints = the drive's base
      damage / defence, effectChanceBasisPoints = chance of an effect when synthesised to that level, upgradeSuccessBasisPoints) and
      effects (effect, maxLv, weight, materialLootId, values)}. values in the client's own layout (XenoResonatorEffectDescription.Calculate,
      1/100 % and ms): ramps [start, cap, step] (value = min(start + (level - 1) * step, cap)); Collapse / Eternal Night [fixed duration,
      start, end, step]; Aftershock [75 % active, 25 % blast, +50 % radius, ramp]; Adhesion [start, floor, step] downwards; Entry Buffer
      [2000 ms, ramp]; Field Adaptation [500 ms, 5 % per tick, ramp]. The ranges are the client's synthesis_resonator_strike_info / _aegis_info.
  XenoResonatorInventoryRequest -> XenoResonatorInventoryResult {status 1, batchIndex from 0, batchCount, items: at most 100 a batch}
  XenoResonatorEffectRequest {itemId, operation, materialLootId}: only an unequipped resonator of the maximum level (UL); ACTIVATE
      (activation chip, no effect yet: a random one by weight, level 1), SELECT (an effect material of the type: that effect, the level
      stays), CALIBRATE (calibration chip: +1 level up to maxLv) -> XenoResonatorEffectResult {itemId, operation, effect, effectLevel, status}
  XenoResonatorUpgradeRequest {mainItemId, materialItemIds: exactly 4} (Synthesis window, xeno_resonator tab): all of the same type and
      level, unequipped, not locked; by the target level's success rate the main resonator becomes the next level's item; the materials are
      spent on failure too -> XenoResonatorUpgradeResult {mainItemId, oldLevel, newLevel, consumedItemIds, status}
  DisassemblyRequest {recipeLootId disassemble_disassemble-xenoresonator, itemId} (upgrades.py): recycled into Xeno-Tech Fragments by level
      (the client's own recipe: 2, 10, 50, 250, 1250, 6520, 31250)
  HangarShipEquipmentMsg.xenoResonators: per config one Strike (slot 1) and one Aegis (slot 2) slot, enabled when the ship has a drive slot
      (the client draws them on the drives tab); the client fits one with HangarShipMoveItemsRequest (slotSet xeno_resonators, index slot - 1).
  The feature menu item xeno_resonator opens the window (player_profile.NEW_WINDOWS; the client's game.xml: synthesis_resonator_title,
  529 x 505). The Synthesis window's own xeno_resonator tab does the upgrades; C resonators are made in its Assembly tab (synthesis.py).
Effect (Strike): the Strike Resonator in the active config's slot (1.1.117: the best one) changes the Singularity field (particle.resonate).
Aegis protects against an enemy Singularity field; in single player aliens do not use drives (it gains meaning with bots, Stage 11). """
import json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, 'data', 'items_o6.json'), encoding='utf8'))['resonator']
ITEMS, SOURCES, ATTR = D['items'], D['sources'], D['attributes']
RECIPES = {r['target']: r for r in D['recipes']}
INPUTS = {r['input'] for r in D['recipes'] if r.get('input')}
STATE = 'resonators'                  # profile: itemId -> {'effect': client effect name | None, 'effect_level': n, 'locked': bool}
X = D['xeno']
LEVEL = X['levels']                                          # quality -> level (C 1 ... UL 7)
MAX_LEVEL = max(LEVEL.values())
KINDS = {'strike': 1, 'aegis': 2}                            # XenoResonatorSlotModule.Type / gem type: DRIVE_ATK, DRIVE_DEF
LOOT = {(e['type'], LEVEL[e['quality']]): loot for loot, e in ITEMS.items()}
EFFECTS = X['effects']                                       # client effect name -> {id, type, attribute, max_level, weight, values}
# effect -> its material (the resource whose attribute it is: resource_attack-expansion ...) and back
MATERIAL = {n: next((l for l, s in SOURCES.items() if s['attribute'] == e['attribute']), '') for n, e in EFFECTS.items()}
BY_MATERIAL = {l: n for n, l in MATERIAL.items() if l}
ACTIVATION, CALIBRATION, FRAGMENTS = X['activation_chip'], X['calibration_chip'], X['fragments']
XENO_RESOURCES = (ACTIVATION, CALIBRATION, FRAGMENTS)
RECYCLE_RECIPE = X['recycle_recipe']
SLOT_KEY = {'strike': 'xeno_strike', 'aegis': 'xeno_aegis'}  # ship config key -> [itemId] (one slot of each type)
SLOT_KEYS = tuple(SLOT_KEY.values())
SLOT_SET = 'xeno_resonators'                                 # HangarShipMoveItemsRequest.slotSet of a resonator move
XENO_CLASS = 'net.bigpoint.darkorbit.asset.xenoresonator.XenoResonatorType'   # the client's class (hangar inventory lootType)
BATCH = 100                                                  # XenoResonatorInventoryResult: the client takes at most 100 items a batch
ACTIVATE, SELECT, CALIBRATE = 1, 2, 3                        # XenoResonatorEffectRequest.Operation
# XenoResonatorEffectResult.Status
OK, INVALID_ITEM, NOT_MAX_LEVEL, EQUIPPED, EXISTS, NOT_FOUND, INVALID_EFFECT, EFFECT_MAX, NO_MATERIAL, INVALID_OPERATION = range(1, 11)
UP_OK, UP_FAILED, UP_INVALID = 1, 2, 3                       # XenoResonatorUpgradeResult.Status
EFFECT_TEXT = {ACTIVATE: 'xeno_resonator_activated', SELECT: 'xeno_resonator_selected', CALIBRATE: 'xeno_resonator_calibrated'}


def mod(_cls, **f):
    f['_'] = _cls
    return f


def is_item(loot):
    return loot in ITEMS


def xeno_client():
    """Does the active protocol (client) have the 1.1.119 system: its window, the hangar slots and their messages?"""
    import protocol as PR
    return 'XenoResonatorConfigResult' in PR.spec().by_class


def kind_of(loot):
    return ITEMS[loot]['type']


def level_of(loot):
    return LEVEL[ITEMS[loot]['quality']]


def legacy(text):
    from legacy_protocol import legacy as lg
    return lg(text)


# ---------------------------------------------------------------- effect values (as the client computes them)
def _ramp(start, cap, step, level):
    return min(start + (level - 1) * step, cap)


def effect_values(name, level):
    """(fixed part, value in %) of an effect at a level, as the client shows them (XenoResonatorEffectDescription.Calculate). The fixed
    part: Collapse / Eternal Night the duration change in %, Aftershock (active %, blast %, radius %), Entry Buffer seconds, Field
    Adaptation (seconds per tick, % per tick); None for the others."""
    v, lv = EFFECTS[name]['values'], max(1, int(level))
    if name == 'ADHESION':
        return None, max(v[0] - (lv - 1) * v[2], v[1]) / 100.0
    if name in ('COLLAPSE', 'ETERNAL_NIGHT'):
        diff = v[2] - v[1]
        sign = (diff > 0) - (diff < 0)
        return v[0] / 100.0, (v[1] + sign * min((lv - 1) * v[3], abs(diff))) / 100.0
    if name == 'AFTERSHOCK':
        return (v[0] / 100.0, v[1] / 100.0, v[2] / 100.0), _ramp(v[3], v[4], v[5], lv) / 100.0
    if name == 'ENTRY_BUFFER':
        return v[0] / 1000.0, _ramp(v[1], v[2], v[3], lv) / 100.0
    if name == 'FIELD_ADAPTATION':
        return (v[0] / 1000.0, v[1] / 100.0), _ramp(v[2], v[3], v[4], lv) / 100.0
    return None, _ramp(v[0], v[1], v[2], lv) / 100.0


def random_effect(kind, rng=random):
    names = [n for n, e in EFFECTS.items() if e['type'] == kind and e['weight'] > 0]
    return rng.choices(names, weights=[EFFECTS[n]['weight'] for n in names])[0] if names else None


# ---------------------------------------------------------------- records
def state(p, iid):
    return p.d.get(STATE, {}).get(str(iid))


def ensure(p, iid, rng=random):
    """The resonator's record. One that arrives without a record (reward, GM, shop) has no effect. A record of the old model (before
    2026-11-23: 'attribute' rows of 1-4 attributes) becomes the new one: an UL resonator keeps its first attribute as its effect (level 1),
    the others had no effect in the client's model."""
    loot = p.d['items'].get(str(iid))
    if loot not in ITEMS:
        return None
    st = state(p, iid)
    if st is not None and 'attribute' not in st:
        return st
    eff = None
    if st and level_of(loot) == MAX_LEVEL:
        first = next((a for a, _ in st.get('attribute', [])), None)
        eff = next((n for n, e in EFFECTS.items() if e['attribute'] == first and e['type'] == kind_of(loot)), None)
    with p.lock:
        st = p.d.setdefault(STATE, {})[str(iid)] = {'effect': eff, 'effect_level': 1 if eff else 0, 'locked': False}
        p.dirty = True
    return st


def create(p, loot, effect=None):
    iid = p.new_item(loot)
    with p.lock:
        p.d.setdefault(STATE, {})[str(iid)] = {'effect': effect, 'effect_level': 1 if effect else 0, 'locked': False}
        p.dirty = True
    return iid


def forget(p, iid):
    """The resonator is gone (synthesis, recycling): its item and record (under the profile lock)."""
    p.d['items'].pop(str(iid), None)
    p.d.get(STATE, {}).pop(str(iid), None)


def modifiers_str(p, iid):
    """The effect row of the 1.1.117 hangar tooltip (particle.modifiers_str format "NAME,value"; the client's text
    items_equipment_shipupgrade_modifiertype_<name>)."""
    st = ensure(p, iid) or {}
    if not st.get('effect'):
        return ''
    return '%s,%g' % (EFFECTS[st['effect']]['attribute'].upper(), effect_values(st['effect'], st['effect_level'])[1])


def hangar_fields(p, iid, loot):
    """HangarShipEquipmentInventoryItem fields: level (= quality), the effect in extAttributes (client XenoResonatorEquipment.TryGetEffect,
    XenoResonatorUpgradeState.TryReadAttributes: each key once, numbers >= 0, an effect and its level both 0 or both set) and the
    1.1.117 tooltip's row."""
    st = ensure(p, iid) or {}
    eff = st.get('effect')
    t = lambda k, v: mod('TupleTwoModule', param0=k, param1=v)
    return {'level': level_of(loot), 'modifiers': modifiers_str(p, iid),
            'extAttributes': [t('xenoEffectId', str(EFFECTS[eff]['id'] if eff else 0)),
                              t('xenoEffectLevel', str(st.get('effect_level', 0) if eff else 0)),
                              t('xenoLocked', 'true' if st.get('locked') else 'false')]}


def best(p, kind='strike'):
    """The player's best resonator (level, then its effect's level) -> (itemId, record) or (None, {})."""
    rows = []
    for i, loot in p.d['items'].items():
        e = ITEMS.get(loot)
        if e and e['type'] == kind:
            st = ensure(p, int(i)) or {}
            rows.append(((level_of(loot), st.get('effect_level', 0) if st.get('effect') else 0), int(i), st))
    if not rows:
        return None, {}
    _, iid, st = max(rows)
    return iid, st


# ---------------------------------------------------------------- hangar slots
def slot_capacity(p, sid=None):
    """One resonator slot of each type when the ship has a drive slot (the client's hangar draws them on the drives tab)."""
    import particle as PC
    return 1 if PC.slots(p.ship(sid)['lootId'], 'drive') > 0 else 0


def equipped(p, kind, sid=None, cid=None):
    """The resonator of that type in a ship's config (default: the active ship's active config) or None."""
    s = p.ship(sid)
    cfg = s['configs'].get(str(cid or s['active_config']), {})
    ids = [i for i in cfg.get(SLOT_KEY[kind], []) if p.d['items'].get(str(i)) in ITEMS]
    return ids[0] if ids else None


def slot_modules(p, sid, cid):
    """HangarShipEquipmentMsg.xenoResonators of a config (client XenoResonatorEquipment.FindMoveSlot: an enabled slot of the item's type)."""
    on = slot_capacity(p, sid) > 0
    return [mod('XenoResonatorSlotModule', slotId=s['slotId'], type=KINDS[s['type']], itemId=equipped(p, s['type'], sid, cid) or 0, enabled=on)
            for s in X['slots']]


def strike_mods(p):
    """The Strike Resonator that changes the Singularity field: the one in the active config's slot (1.1.119), the best one on 1.1.117
    (no slot there) -> {'damage': base damage bonus %, 'effect': name, 'value': %, 'fixed': ...} or {}."""
    iid = equipped(p, 'strike') if xeno_client() else best(p, 'strike')[0]
    loot = p.d['items'].get(str(iid)) if iid else None
    if loot not in ITEMS:
        return {}
    st = ensure(p, iid) or {}
    out = {'damage': X['damage_bp'][level_of(loot) - 1] / 100.0}
    if st.get('effect'):
        fixed, value = effect_values(st['effect'], st['effect_level'])
        out.update(effect=st['effect'], value=value, fixed=fixed)
    return out


# ---------------------------------------------------------------- the 1.1.119 window's requests
def config_cmd():
    gems = []
    for kind, t in KINDS.items():
        levels = [mod('XenoResonatorLevelConfigModule', level=lv, lootId=LOOT[(kind, lv)], damageBasisPoints=X['damage_bp'][lv - 1],
                      effectChanceBasisPoints=X['effect_chance_bp'][lv - 1], upgradeSuccessBasisPoints=X['upgrade_success_bp'][lv - 1])
                  for lv in sorted(lv for k, lv in LOOT if k == kind)]
        effects = [mod('XenoResonatorEffectConfigModule', effect=e['id'], maxLv=e['max_level'], weight=e['weight'],
                       materialLootId=MATERIAL[n], values=list(e['values']))
                   for n, e in EFFECTS.items() if e['type'] == kind]
        gems.append(mod('XenoResonatorGemConfigModule', type=t, levels=levels, effects=effects))
    return 'XenoResonatorConfigResult', {'status': 1, 'gems': gems}


def resonator_ids(p):
    return sorted(int(i) for i, l in p.d['items'].items() if l in ITEMS)


def inventory_cmds(m):
    """All the player's resonators (fitted ones carry their hangarId: the window shows them, they cannot be changed)."""
    p = m.p
    hm = p.hangar_map()
    items = [m.hangar_item(i, p.d['items'][str(i)], 1, hm.get(i, 0)) for i in resonator_ids(p)]
    batches = [items[k:k + BATCH] for k in range(0, len(items), BATCH)] or [[]]
    return [('XenoResonatorInventoryResult', {'status': 1, 'batchIndex': n, 'batchCount': len(batches), 'items': b})
            for n, b in enumerate(batches)]


def effect_request(m, f, rng=random):
    import inventory as INV
    p = m.p
    iid, op = int(f.get('itemId') or 0), int(f.get('operation') or 0)
    material = str(f.get('materialLootId') or '')
    loot = p.d['items'].get(str(iid))

    def result(status, st=None, msgs=()):
        eff = (st or {}).get('effect')
        m.log('   Xeno Resonator: %s item %s -> %s (%s %s)' % ({1: 'activate', 2: 'select', 3: 'calibrate'}.get(op, op), iid,
                                                              'ok' if status == OK else 'status %d' % status, eff, (st or {}).get('effect_level')))
        return list(msgs) + [('XenoResonatorEffectResult', {'itemId': iid, 'operation': op, 'status': status,
                                                            'effect': EFFECTS[eff]['id'] if eff else 0,
                                                            'effectLevel': st.get('effect_level', 0) if eff else 0})]

    if loot not in ITEMS:
        return result(INVALID_ITEM)
    st = ensure(p, iid)
    if iid in p.equipped_ids():
        return result(EQUIPPED, st)
    if level_of(loot) != MAX_LEVEL:
        return result(NOT_MAX_LEVEL, st)
    kind, pick = kind_of(loot), None
    if op == ACTIVATE:
        if st.get('effect'):
            return result(EXISTS, st)
        cost = ACTIVATION
    elif op == SELECT:
        pick = BY_MATERIAL.get(material)
        if not pick or EFFECTS[pick]['type'] != kind:
            return result(INVALID_EFFECT, st)
        cost = material
    elif op == CALIBRATE:
        if not st.get('effect'):
            return result(NOT_FOUND, st)
        if st['effect_level'] >= EFFECTS[st['effect']]['max_level']:
            return result(EFFECT_MAX, st)
        cost = CALIBRATION
    else:
        return result(INVALID_OPERATION, st)
    if INV.spend(p, {cost: 1}, 'buy_SPECIAL', 'resonator') is None:
        return result(NO_MATERIAL, st)
    with p.lock:
        if op == ACTIVATE:
            st['effect'], st['effect_level'] = random_effect(kind, rng), 1
        elif op == SELECT:
            st['effect_level'] = min(st['effect_level'] if st.get('effect') else 1, EFFECTS[pick]['max_level']) or 1
            st['effect'] = pick
        else:
            st['effect_level'] += 1
        p.dirty = True
    msgs = INV.update_msgs(m, p, [cost]) + [m.pack([m.hangar_item(iid, loot, 1)]), legacy('0|A|STM|' + EFFECT_TEXT[op])]
    return result(OK, st, msgs)


def upgrade_request(m, f, rng=random):
    p = m.p
    main = int(f.get('mainItemId') or 0)
    mats = [int(x) for x in (f.get('materialItemIds') or [])]
    loot = p.d['items'].get(str(main))

    def result(status, old=0, new=0, used=()):
        return ('XenoResonatorUpgradeResult', {'mainItemId': main, 'oldLevel': old, 'newLevel': new, 'consumedItemIds': list(used),
                                               'status': status})

    if loot not in ITEMS:
        m.log('   Xeno Resonator synthesis: unknown main item %s' % main)
        return [result(UP_INVALID)]
    kind, lv = kind_of(loot), level_of(loot)
    eq = p.equipped_ids()

    def material_ok(i):
        l = p.d['items'].get(str(i))
        return (i != main and i not in eq and l in ITEMS and kind_of(l) == kind and level_of(l) == lv
                and not (ensure(p, i) or {}).get('locked'))

    if (lv >= MAX_LEVEL or main in eq or len(mats) != X['materials_per_upgrade'] or len(set(mats)) != len(mats)
            or not all(material_ok(i) for i in mats)):
        m.log('   Xeno Resonator synthesis refused: %s level %d, materials %s' % (loot, lv, mats))
        return [result(UP_INVALID, lv, lv)]
    success = rng.randrange(10000) < X['upgrade_success_bp'][lv]           # the target level's rate (index lv = level lv + 1)
    with p.lock:
        for i in mats:
            forget(p, i)
        if success:
            p.d['items'][str(main)] = LOOT[(kind, lv + 1)]
            st = p.d.setdefault(STATE, {}).setdefault(str(main), {'effect': None, 'effect_level': 0, 'locked': False})
            st.pop('attribute', None)
            st.setdefault('effect', None)
            st.setdefault('effect_level', 0)
            if lv + 1 == MAX_LEVEL and not st.get('effect') and rng.randrange(10000) < X['effect_chance_bp'][lv]:
                st['effect'], st['effect_level'] = random_effect(kind, rng), 1
        p.dirty = True
    new = p.d['items'][str(main)]
    m.log('   Xeno Resonator synthesis: %s + %d -> %s%s' % (loot, len(mats), new if success else 'failed',
                                                          ' (effect %s)' % state(p, main).get('effect') if success and state(p, main).get('effect') else ''))
    msgs = [('InventoryItemRemovedCommand', {'itemId': i}) for i in mats]
    if success:
        msgs += [m.inv_item(main, new, 1), m.pack([m.hangar_item(main, new, 1)])]
    msgs.append(legacy('0|A|STM|%s' % ('xeno_resonator_upgrade_success' if success else 'xeno_resonator_upgrade_failed')))
    return msgs + [result(UP_OK if success else UP_FAILED, lv, lv + 1 if success else lv, mats)]


def recycle(m, iid):
    """DisassemblyRequest with the resonator recipe: the resonator becomes Xeno-Tech Fragments (the client's recipe by level). The client
    does not ask for the resonator inventory after it: its window waits for a XenoResonatorInventoryResult without the item
    (XenoResonatorDisassemblyState.Receive, called only from OnXenoInventory) and after 15 s shows an error and asks itself (live
    2026-11-23: the window was still busy), so the reply carries the new inventory."""
    p = m.p
    loot = p.d['items'].get(str(iid))
    if loot not in ITEMS:
        m.log('   Xeno Resonator recycling: unknown item %s' % iid)
        return []
    if iid in p.equipped_ids():
        return [legacy('0|A|STM|msg_cannot_disassemble_equipped_item')]
    n = X['recycle'][level_of(loot) - 1]
    with p.lock:
        forget(p, iid)
        p.dirty = True
    m.log('   Xeno Resonator recycled: %s -> %s x%d' % (loot, FRAGMENTS, n))
    return ([('InventoryItemRemovedCommand', {'itemId': iid})] + list(m.reward(FRAGMENTS, n) or [])
            + [legacy('0|A|STM|recycle_resonator_received|%%AMOUNT%%|%d' % n)] + inventory_cmds(m))


# ---------------------------------------------------------------- Synthesis window
def source_for(p, kind):
    """The cost of quality C: the resource the player holds most of (the first in order on a tie)."""
    rows = sorted(SOURCES.items())
    have = [(p.d.get('other_items', {}).get(l, 0), -k, l) for k, (l, s) in enumerate(rows) if s['type'] == kind]
    return max(have)[2] if have else None


def modules(p, table_key, only_c=False):
    out = {}
    for r in D['recipes']:
        if only_c and r.get('input'):
            continue
        if r.get('input'):
            costs = [mod('SynthesisCostLootCommand', lootId=r['input'], amount=1, star=0, certain=True)] * r['count']
        else:
            costs = [mod('SynthesisCostLootCommand', lootId=source_for(p, r['type']), amount=r['source_amount'], star=0, certain=False)]
        costs.append(mod('SynthesisCostLootCommand', lootId='currency_uridium', amount=r['uridium'], star=0, certain=False))
        out.setdefault(r['type'], []).append(mod('SynthesisModuleCommand', lootId=r['target'], star=0, moduleGroupType=table_key[r['type']],
                                                costs=costs, affectedShip=0))
    return out


def group_cmd(p):
    """1.1.117: the server's Resonator tab (all qualities)."""
    s = D['synthesis']
    mods = modules(p, s['tables'])
    return mod('SynthesisGroupCommand', button=s['button'], group=s['group'], moduleList=[
        mod('SynthesisModuleListCommand', moduleListGroupType=s['tables'][t], modules=mods.get(t, [])) for t in ('strike', 'aegis')])


def craft_lists(p):
    """1.1.119: making C resonators (the xeno_resonator tab only synthesises upwards): two left buttons of the Assembly tab."""
    s = D['synthesis']
    mods = modules(p, s['tables'], only_c=True)
    return [mod('SynthesisModuleListCommand', moduleListGroupType=s['tables'][t], modules=mods.get(t, [])) for t in ('strike', 'aegis')]


def xeno_group_cmd():
    """1.1.119: the Synthesis window's own xeno_resonator tab (UISynthesisSystem: the group 'xeno_resonator' switches to its layout; a left
    button's type comes from its first module's item, the target levels from XenoResonatorConfigResult, the upgrade is
    XenoResonatorUpgradeRequest)."""
    lists = []
    for kind, key in (('strike', 'Synthesis_xeno_resonator_atk'), ('aegis', 'Synthesis_xeno_resonator_def')):
        lists.append(mod('SynthesisModuleListCommand', moduleListGroupType=key, modules=[
            mod('SynthesisModuleCommand', lootId=LOOT[(kind, 1)], star=0, moduleGroupType=key, costs=[], affectedShip=0)]))
    return mod('SynthesisGroupCommand', button=D['synthesis']['button'], group='xeno_resonator', moduleList=lists)


def synth(sy, loot, ids, rng=random):
    """The server's synthesis recipe (1.1.117 tab; on 1.1.119 only C): sy: synthesis.Synthesis (profile, shop, daily). -> messages."""
    import inventory as INV
    p, r = sy.p, RECIPES[loot]
    e = ITEMS[loot]
    removed = []
    effect = None
    if r.get('input'):
        free = set(sy.free_items())
        ok = lambda i: i in free and p.d['items'].get(str(i)) == r['input']
        ids = [i for i in dict.fromkeys(int(x) for x in ids) if ok(i)]
        if len(ids) < r['count']:
            ids += [i for i in sorted(free) if ok(i) and i not in ids][:r['count'] - len(ids)]
        if len(ids) < r['count']:
            return sy.fail('not enough %s (%d/%d)' % (r['input'], len(ids), r['count']))
        ids = ids[:r['count']]
        cost = {'currency_uridium': r['uridium']}
        if INV.spend(p, cost, 'buy_SPECIAL', 'resonator') is None:
            return sy.fail('cost not covered (%s)' % cost)
        with p.lock:
            for i in ids:
                forget(p, i)
            p.dirty = True
        removed = ids
        if LEVEL[e['quality']] == MAX_LEVEL and rng.randrange(10000) < X['effect_chance_bp'][MAX_LEVEL - 1]:
            effect = random_effect(e['type'], rng)
    else:
        src = source_for(p, e['type'])
        cost = {src: r['source_amount'], 'currency_uridium': r['uridium']}
        if not src or INV.spend(p, cost, 'buy_SPECIAL', 'resonator') is None:
            return sy.fail('cost not covered (%s)' % cost)
    new = create(p, loot, effect)
    msgs = [('InventoryItemRemovedCommand', {'itemId': i}) for i in removed] + INV.update_msgs(sy.m, p, list(cost))
    if sy.m:
        msgs += [sy.m.inv_item(new, loot, 1), sy.m.pack([sy.m.hangar_item(new, loot, 1)])]
    sy.log('   Resonator: %s%s -> %s%s' % ('%d x %s' % (len(removed), r['input']) if removed else '', ' cost %s' % cost, loot,
                                         ' (effect %s)' % effect if effect else ''))
    return msgs + [legacy('0|LM|ST|LOT|%s|1' % loot), sy.list_cmd()] + sy.inventory_cmds()
