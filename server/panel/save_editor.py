"""Save editor (character editor; the panel runs it in a separate process so as not to load server modules into the panel's process).

The editor works on the save's draft (saves.py: <slot>/edit_base.json); equipping, unequipping, ship activation, design, config cleanup
and transfer go through the game's own hangar code (shop.Shop.handle: the same rules as the client's requests), giving items and ships goes through
the game's reward path (shop.reward). Counts (ammo, ore, resources, boosters), levels (pilot, drone, P.E.T., item upgrade)
change directly in the profile.

  python -I save_editor.py read <profile.json> [<original profile.json>]
      the editor's view; if an original profile is given, a summary of the differences from it
  python -I save_editor.py apply <profile.json> <operations JSON> [<original profile.json>]
      apply the operations in order, save -> view (operations: OPS)
  python -I save_editor.py info
      each item's hint lines (values, bonuses, ships, upgrade, sale; info())
  python -I save_editor.py catalog
      items that can be added: [lootId, category, ship slot, P.E.T. slot, can it be fitted to a drone]
Output: on the last line JSON {'ok': true, ...} or {'ok': false, 'error': '...', 'template': ..., 'arg': [...]} (like profile_tool.py).
"""
import collections, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.dirname(HERE)
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import profile_tool as PA        # noqa: E402


def _(s):
    """Marker for text to be translated: the panel builds the message in its own language (saves.run_tool, lang.py; test_panel_lang.py collects it)."""
    return s


COMPANIES = (1, 2, 3)
# the game's rejection reasons (BaseKey name or shop.REASONS key) -> the panel's message
REJECTS = {
    'error_can_not_equip_to_slot': _("This item can't go in this slot: the game's rules don't allow it (ship compatibility, slot type or config limit)."),
    'special_generic_hint': _("This config already has this extra."),
    'drone_slotCPUinUse': _("The slot CPU is in use: empty your extra slots first."),
    'pet_gear_requirement': _("The P.E.T.'s level is too low for this item."),
    'dse_ship_not_exist': _('Ship not found.'),
    'pet_already': _("This item is already equipped on the P.E.T."),
    'pet_full': _("The P.E.T. has no free slot for this item."),
    'other_ship': _('This item is equipped on another ship: unequip it there first.'),
    'same_cannon': _('The ship already has a cannon of this type.'),
    'qfc_ship': _('This Quantum Fluid Core is bound to another ship.'),
    'same_qfc': _('The ship already has a Quantum Fluid Core of this type.'),
    'single_slot_cpu': _("Only one Slot CPU can be equipped per config."),
    'same_module': _('Only one module of each type (damage, HP, shield, special) can be equipped on a ship.'),
}
HOME_MAP = PA.HOME_MAP
AMMO = (('ammunition_laser_', 'laser'), ('ammunition_rocketlauncher_', 'rocket_launcher'), ('ammunition_rocket_', 'rocket'),
           ('ammunition_mine_', 'mine'), ('ammunition_specialammo_', 'special'), ('ammunition_', 'other'))
# catalog categories: (id, the client's item classes, lootId prefixes); the order is the order in the selection window
CATEGORIES = (
    ('ship', ('ShipType',), ()), ('design', ('ShipDesignType',), ()), ('laser', ('LaserType',), ('equipment_weapon_laser_',)),
    ('rocket_launcher', ('HellstormLauncherType',), ('equipment_weapon_rocketlauncher_',)),
    ('generator', ('ShieldType', 'EngineType'), ('equipment_generator_',)),
    ('extras', ('CPUType', 'ExtraType', 'HardwareType', 'RobotType', 'TechType'), ('equipment_extra_',)),
    ('module', ('ShipUpgradeType', 'QuantumFluidCoreType'), ('equipment_shipupgrade_', 'equipment_core_')),
    ('heavy', ('CannonType', 'CannonShieldType', 'DriveType', 'LensType'), ('equipment_cannon', 'equipment_lens_', 'equipment_drive')),
    ('drone', ('DroneType', 'DroneFormationType', 'DroneDesignType', 'DroneCustomizationType'), ('drone_',)),
    ('pet', ('PetGearType', 'AIProtocolType', 'PetCustomizationType', 'PetType'), ('equipment_petgear_', 'equipment_aiprotocol_', 'pet_')),
    ('ammunition', ('AmmunitionType',), ('ammunition_',)), ('booster', (), ('booster_',)),
    ('source', ('OreType', 'ItemType', 'SynthesisResourceType'), ('resource_',)), ('package', (), ('package_', 'deal_')),
)


def _ist():
    return PA._load('client_items.json').get('items') or {}


def category(loot, ist=None):
    ist = _ist() if ist is None else ist
    klass = (ist.get(loot) or {}).get('class_name')
    if loot.startswith('booster_'):                    # ExtraType in the client
        return 'booster'
    for k, classes, prefixes in CATEGORIES:
        if klass in classes or loot.startswith(prefixes):
            return k
    return 'other'


def _design_slot(l):
    """A drone design's slot: 'design' (with bonuses) or 'visual' (look only); None if l is not a drone design."""
    import shop as SHP
    d = SHP.DESIGNS.get(l)
    return ((d.get('slot') if isinstance(d, dict) else None) or 'design') if d is not None else None


def _design_taken(pr, sid, cid, uid, slot):
    """Whether that drone's design slot ('design' or 'visual') already holds something in the ship's config. The game swaps a design into an
    occupied slot, so equipping one more would push the previous one out instead of failing."""
    x = next((d for d in pr.d['drones'] if int(d['uid']) == int(uid)), None)
    return bool(x and pr.drone_design_id(x, slot, int(cid), str(sid)))


def catalog():
    import shop as SHP
    import pet as PETM
    ist = _ist()
    return {'items': sorted([l, category(l, ist), SHP.slot_of(l), PETM.slot_for(l), bool(SHP.drone_ok(l) or l in SHP.DESIGNS),
                               _design_slot(l)] for l in PA.known_loots()),
            'categories': [k for k, _s, _o in CATEGORIES] + ['other']}


# ------------------------------------------------------------------ item info (the panel's hint)
# the server's bonus key -> the client's attribute name (metinler_<lang>.json "n": the panel writes in that language)
ATTRIBUTE_NAME = {'laser': 'dmg_laser', 'rocket': 'dmg_rockets', 'hp': 'hitpoints', 'shield': 'shield', 'speed': 'speed', 'ep': 'experience',
               'honor': 'honour', 'evasion': 'evasion', 'npc': 'dmg_npc', 'pvp': 'dmg_pvp', 'laser_hit_chance': 'hitchance_laser',
               'rocket_hit_chance': 'hitchance_rocket', 'shield_penetration': 'shield_penetration'}
BOOSTER_NAME = {'DAMAGE': 'damage', 'HITPOINTS': 'hitpoints', 'SHIELD': 'shield', 'EXPERIENCE_POINTS': 'experience', 'HONOUR_POINTS': 'honour'}


def info():
    """Each item's hint lines (from the client's and the server's item data). lootId -> {
      dg: [[label, value, format]]   format: n number, p percent (fraction), x times, sn seconds, dk minutes, sa hours; the label is the panel's text
      m: [[attribute, fraction]]     bonus with the client's attribute name (module, design, ship, formation, booster)
      gm: [ship lootId]              ships the module appears in (priority ships when undecided)
      up: [percent, max, type]       upgrade (Assembly): bonus per level
      sat: credits                   sale value
      yv: {slot: count}              slots of the ship and the drone
      ph: {placeholder: value}       %HOURS%, %BOOSTERVALUE% ... in the description
      tk: [SHIP, PET, DRONE]         places it can be fitted}"""
    import shop as SHP
    import ship_module as GM
    import particle as PC
    import qfc as QF
    import pet as PETM
    import upgrades as UPG
    import booster as BOOSTER
    E, ist, out = SHP.ITEMS, _ist(), {}

    def row(l):
        return out.setdefault(l, {})

    def stats(l, tag, v, style='n'):
        if v is not None:
            row(l).setdefault('stats', []).append([tag, v, style])

    def bonus(l, b):
        for k, v in (b or {}).items():
            if k in ATTRIBUTE_NAME and v:
                row(l).setdefault('m', []).append([ATTRIBUTE_NAME[k], v])
    for l, v in ist.items():
        if l.startswith(('shipId_', 'paymentItem_')):
            continue
        if v.get('selling'):
            row(l)['sell'] = int(v['selling'])
        if v.get('equippable'):
            row(l)['tk'] = v['equippable']
        up = [u for u in v.get('upgrade', []) if u.get('percent')]
        if up and UPG.max_level(l):
            row(l)['up'] = [[UPG.percent(l, u['type']) / 100.0, UPG.max_level(l), u['type']] for u in up]
        if v.get('class_name') in ('ShipType', 'ShipDesignType'):
            gr = E['ships'].get(l) or E['ships'].get(l.split('_design_')[0]) or {}
            stats(l, 'hp', v.get('hp') or gr.get('hp'))
            stats(l, 'speed', v.get('speed') or gr.get('base_speed'))
            stats(l, 'cargo', v.get('cargo') or gr.get('cargo'))
            row(l)['slot_info'] = {k: n for k, n in (v.get('slots') or {}).items() if n}
            bonus(l, gr.get('bonus'))
            bonus(l, (E.get('designs', {}).get(l) or {}).get('bonus'))
        if l in E['drones']:
            row(l)['slot_info'] = {'default': E['drones'][l]['slot']}
    for l, v in E['lasers'].items():
        stats(l, 'damage', v.get('damage'))
        stats(l, 'pvp_damage', v.get('pvp_damage'))
    for l, v in E['shield_generators'].items():
        stats(l, 'shield', v.get('shield'))
        stats(l, 'absorb', v.get('absorb'), 'p')
    for l, v in E['speed_generators'].items():
        stats(l, 'speed', v.get('speed'))
    for l, v in E['laser_ammo'].items():
        stats(l, 'laser_multiplier', v.get('multiplier'), 'x')
    for l, v in E['rockets'].items():
        if isinstance(v, dict):
            stats(l, 'damage', v.get('damage'))
            stats(l, 'hit', v.get('hit'), 'p')
    for l, v in E['repair_robots'].items():
        stats(l, 'full_repair', v.get('full_repair_sec'), 'sec')
        stats(l, 'hp_per_minute', v.get('hp_per_minute'))
    for l, v in E['extras'].items():
        if not isinstance(v, dict):
            continue
        stats(l, 'right', v.get('right'))
        stats(l, 'extra_slot', v.get('extra_slot'))
        stats(l, 'cooldown', v.get('cooldown_sec'), 'sec')
        stats(l, 'cargo_multiplier', v.get('cargo_multiplier'), 'x')
    for l, v in E['formations'].items():
        bonus(l, {k: x for k, x in v.items() if k != 'id'})
    for l, v in E['drone_designs'].items():
        if isinstance(v, dict):
            bonus(l, v.get('set_bonus'))
            stats(l, 'drone_shield', v.get('drone_shield'), 'p')
            stats(l, 'drone_laser', (v.get('set_bonus') or {}).get('drone_laser'), 'p')
    hour = E['boosters'].get('hour', {})
    for l in list(E['boosters']['kinds']) + list(BOOSTER.ALIAS):
        effect = BOOSTER.B['kinds'].get(l) or {}
        for k, x in effect.items():
            if k in BOOSTER_NAME:
                row(l).setdefault('m', []).append([BOOSTER_NAME[k], x / 100.0])
            else:
                stats(l, 'booster_' + k.lower(), x / 100.0, 'p')
        h = hour.get(l) or BOOSTER.B['duration_sec'] / 3600          # duration of a shop booster (booster.add)
        stats(l, 'duration', h, 'sa')
        if effect:
            row(l)['ph'] = {'HOURS': '%g' % h, 'BOOSTERVALUE': next(iter(effect.values()))}
    for l, v in GM.M.items():
        if 'unstable' in v:
            unstable = v['unstable']
            row(l)['gm'] = unstable.get('preference', [])
            stats(l, 'min_value', unstable.get('min_value'), 'p')
            a = unstable['interval']
            stats(l, 'value_range', '%d-%d%%' % tuple(a['caps']) + (' / %d-%d%%' % tuple(a['lowercase']) if a.get('lowercase') else ''), 't')
            stats(l, 'reroll', unstable['restabilize']['right'])
        else:
            row(l)['gm'] = v.get('ships', [])
            bonus(l, v.get('effects'))
    for l, v in PC.CANNONS.items():
        stats(l, 'base_damage', v.get('base'))
        stats(l, 'element', v.get('element'), 'e')
        stats(l, 'extra_attribute', v.get('extra'))
        stats(l, 'reroll', PC.rerolls(l))
    for l, v in PC.SHIELDS.items():
        stats(l, 'defense', v.get('defense'))
        stats(l, 'element', v.get('element'), 'e')
        stats(l, 'extra_attribute', v.get('extra'))
        stats(l, 'reroll', PC.rerolls(l))
    for l, v in PC.DRIVES.items():
        stats(l, 'damage', v.get('damage'))
        stats(l, 'shot', v.get('shot'))
    for l, v in PC.LENSES.items():
        stats(l, 'defense', v.get('defense'))
    for l, v in QF.TYPES.items():
        stats(l, 'quality', v.get('quality'))
        stats(l, 'value_range', '%g-%g%%' % tuple(v['interval']), 't')
        stats(l, 'max_level', QF.MAX_LV)
    for l, v in PETM.GEARS.items():
        for k, label in (('range', 'range'), ('duration_sec', 'duration_sec'), ('cooldown_sec', 'cooldown')):
            if isinstance(v.get(k), list):
                stats(l, label, ' / '.join(str(x) for x in v[k]), 't')
    for l, v in PETM.PROTOCOLS.items():
        for k, x in v.items():
            if isinstance(x, list) and k != 'price' and all(isinstance(y, (int, float)) for y in x):
                stats(l, 'level_bonus', ' / '.join('%g%%' % (y * 100) for y in x), 't')
                row(l)['ph'] = {'amount': '%g' % (x[0] * 100)}
    return {'items': out}


# ------------------------------------------------------------------ profile and shop
def open_save(path):
    """The profile and the game's shop (hangar rules, reward path; like profile_tool.give)."""
    import galaxy_gates as GALAXY
    import new_systems as NS
    from player_profile import Profile
    from shop import Shop
    notes = []
    pr = Profile(PA._load('login.json').get('seed'), path)
    m = Shop(pr, PA._load('responses.json'), notes.append)
    m.gates = GALAXY.Gates(pr, notes.append)
    m.new_ = NS.NewSystems(pr, m, notes.append)
    return pr, m


def levels():
    """The EP table of the save's world (saves.py runs the editor with its OO_WORLD; player_profile.level_for reads the same)."""
    import game_data as GD
    return GD.load('levels.json').get('levels') or [[1, 0]]


def level_of(ep):
    lv = 1
    for level, need in levels():
        if ep >= need:
            lv = level
    return lv


def _item(p, i):
    """Short record of a fitted or inventory item: id, lootId, P.E.T. level (gear with a level, and protocol), upgrade level."""
    import pet as PETM
    l = p.d['items'].get(str(i))
    if not l:
        return None
    out = {'id': int(i), 'lootId': l}
    up = p.d.get('upgrade_level', {}).get(str(i))
    if PETM.has_levels(l):
        out['level'] = p.item_level(i)
    if up:
        out['upgrade'] = int(up)
    r = rng_record(p, i, l)
    if r:
        out['rng'] = r
    return out


# ------------------------------------------------------------------ items with random attributes
def rng_kind(l):
    """An item's random attribute type: module (unstable module), pc (particle cannon, breaker, driver, lens), qfc or None."""
    import ship_module as GM
    import particle as PC
    import qfc as QF
    return 'module' if GM.unstable(l) else 'pc' if PC.is_item(l) else 'qfc' if l in QF.TYPES else None


def rng_pool(l):
    """Options of the edit window: attribute names, unit (fraction or percent), value limit, uses limit, star limit."""
    import ship_module as GM
    import particle as PC
    import qfc as QF
    t = rng_kind(l)
    if t == 'module':
        a = GM.M[l]['unstable']['interval']
        return {'attribute': list(GM.SECONDARY), 'unit': 'fraction', 'max_attributes': 3, 'right': GM.restab(l)['right'],
                'interval': [a['caps'][0], (a.get('lowercase') or a['caps'])[1]], 'preference': GM.M[l]['unstable'].get('preference', [])}
    if t == 'pc':
        if l in PC.DRIVES or l in PC.LENSES:
            pool = {k: v for k, v in PC.D['attributes']['drive'].items() if not k.startswith('_')}
            return {'attribute': sorted(pool), 'unit': 'percent', 'max_attributes': len(PC.D['lock']['levels']), 'right': 0,
                    'interval': [min(v[0] for v in pool.values()), max(v[1] for v in pool.values())]}
        pool, tier = PC.pool(l), PC.tier(l)
        return {'attribute': sorted(pool), 'unit': 'percent', 'max_attributes': len(pool), 'right': PC.rerolls(l),
                'interval': [min(v[tier][0] for v in pool.values()), max(v[tier][1] for v in pool.values())],
                'star': len(PC.C['star']) - 1 if l in PC.CANNONS else 0}
    if t == 'qfc':
        k = QF.kind(l)
        (lo, hi), _, top = QF.ranges(l)
        return {'attribute': sorted(set(QF.D['initial_attributes'][k]) | set(QF.D['extra_attribute'][k])), 'unit': 'percent', 'interval': [lo, round(top, 2)],
                'max_attributes': QF.D['max_attributes'], 'max_level': QF.MAX_LV}
    return None


def rng_record(p, i, l):
    """An instance's random attributes (if not drawn yet only the type: drawn when edited)."""
    t = rng_kind(l)
    if not t:
        return None
    key = {'module': 'unstable', 'pc': 'particle', 'qfc': 'qfc'}[t]
    rec = p.d.get(key, {}).get(str(i))
    out = {'type': t}
    if rec:
        out.update(attribute=rec.get('attribute') or rec.get('attributes') or [], right=rec.get('right'), ships=rec.get('ships'),
                   ship=rec.get('ship'), level=rec.get('level'), star=rec.get('star'))
    return {k: v for k, v in out.items() if v is not None}


def stats(pr):
    """Statistics tab (read-only; player request 2026-10-30): the parts of the rank points, alien and player kills, deaths,
    gates (completion and times: galaxy_gates.record_duration), the best of the modes."""
    import ranks as RT
    import galaxy_gates as GT
    c = RT.counters(pr)
    npc = sorted(([RT.R['npc_points'].get(k, {}).get('name', '#' + k).strip(), int(n), RT.R['npc_points'].get(k, {}).get('points', 0)]
                  for k, n in c['npc'].items() if n), key=lambda x: -x[1])
    player = sorted(([RT.R['ship_points'].get(k, {}).get('name', k.replace('ship_', '')), int(n)] for k, n in c['player'].items() if n),
                    key=lambda x: -x[1])
    roster_row = (pr.d.get('gates') or {}).get('gates') or {}
    duration = pr.d.get('gate_times') or {}
    gates = [{'key': k, 'name': GT.GATES[k]['name'], 'done': int((roster_row.get(k) or {}).get('done', 0)), **(duration.get(k) or {})}
               for k in GT.GATES if (roster_row.get(k) or {}).get('done') or k in duration]
    pve = pr.d.get('pve') or {}
    return {'points': RT.breakdown(pr), 'npc': npc, 'player': player,
            'death': {'enemy': c['death_by_enemy'], 'radiation': c['death_by_radiation'], 'other': c['death_other']},
            'quest': c['quest'], 'friendly': c['friendly'], 'gates': gates,
            'modes': {'ebl': int((pve.get('ebl') or {}).get('best', 0)), 'labyrinth': int((pr.d.get('labyrinth') or {}).get('hunts', 0)),
                       'mimesis': int(max((pr.d.get('mimesis') or {}).get('trips') or [0]))},
            'play_sec': int(pr.d.get('play_sec') or 0)}


def skill_cap(pr):
    """The most pilot points this save can have: the save's own "Pilot points (most)" game setting (settings.json next to the profile, the
    shared one if absent: saves.settings), never below the game's 50. Read here without binding settings.py: its multipliers stay out."""
    import paths as PTH
    import settings as SET
    import skill_tree as SKILL
    own = os.path.join(os.path.dirname(os.path.abspath(pr.path)), 'settings.json')
    return SKILL.points_cap(SET.read(own if os.path.isfile(own) else PTH.SETTINGS).get('skill_points_max'))


def skills(pr, m):
    """Pilot sheet tab: the skill tree (levels, values, prerequisites), the pilot points, the log disks and the resets."""
    import skill_tree as SKILL
    st, cap = SKILL.state(pr), skill_cap(pr)
    tree = []
    for sid, s in SKILL.SKILLS.items():
        tree.append({'id': sid, 'level': SKILL.level(pr, sid), 'values': s['values'], 'open': SKILL.requirements_met(pr, sid),
                     'requires': [[r['type'], r['points'], r['skills']] for r in s['prerequisite']]})
    return {'tree': tree, 'points': st['points'], 'spent': SKILL.spent(pr), 'converted': st['converted'], 'cap': cap,
            'next_price': SKILL.point_price(st['converted'], cap), 'log_disks': int((pr.d.get('gates') or {}).get('log_disk', 0)),
            'resets': st['resets'], 'max_resets': len(SKILL.Y['resets']), 'reset_price': SKILL.Abilities(pr, m, m.gates).reset_price()}


def titles(pr):
    """The pilot's titles: the one over the ship, the permanent ones, and who holds the 18 transferable ones (stealable_titles.py; the server
    is the one this save starts). A save that has not been in the game since they exist has no holders yet (None)."""
    import achievement as ACV
    import map_links as H
    import stealable_titles as ST
    st = ACV.state(pr)
    for k in st['titles']:
        ACV.title_id(k)                                # an event title gets its id (achievement.Achievements does the same)
    known = pr.d.get(ST.FIELD) or {}
    rows = []
    for i, key in ST.KEYS.items():
        r = known.get(str(i))
        rows.append({'key': key, 'holder': None if not r else 'me' if r['owner'] == 'player' and r.get('host') else r['owner'],
                     'name': (r or {}).get('name') or '', 'map': H.name(r['map']) if r and r.get('map') else ''})
    return {'worn': ACV.TITLE_KEYS.get(st['title']), 'owned': list(st['titles']), 'stealable': rows}


def _held(d):
    """The transferable titles the save's own pilot holds, the latest one last."""
    import stealable_titles as ST
    rows = [(r['since'], int(t)) for t, r in (d.get(ST.FIELD) or {}).items() if r['owner'] == 'player' and r.get('host')]
    return [t for _since, t in sorted(rows)]


def appearance(pr, m, original=None):
    import shop as SHP
    import pet as PETM
    import upgrades as UPG
    import map_links as H
    p, pl = pr, pr.d['pilot']
    lv_tab = levels()
    lv = pl.get('level', 1)
    next_ = next((need for l, need in lv_tab if l == lv + 1), None)
    base = next((need for l, need in lv_tab if l == lv), 0)
    places = p.item_places()
    max_upgrade = {}

    def maximum(l):
        if l not in max_upgrade:
            max_upgrade[l] = UPG.max_level(l)
        return max_upgrade[l]

    ships = []
    for sid, g in p.d['ships'].items():
        slots = [y for _p, y in SHP.SLOTS if m.capacity(y, sid) > 0]
        configs, drones, pet = {}, {}, {}
        for cid in sorted(g['configs']):
            cfg = p.config(cid, sid)
            configs[cid] = {y: {'capacity': m.capacity(y, sid, cid), 'items': [e for e in (_item(p, i) for i in cfg.get(y, [])) if e]}
                              for y in slots}
            dcfg = p.drone_config(cid, sid)
            drones[cid] = {str(x['uid']): {'items': [e for e in (_item(p, i) for i in dcfg.get(str(x['uid']), [])) if e],
                                               'design': _item(p, p.drone_design_id(x, 'design', cid, sid)),
                                               'appearance': _item(p, p.drone_design_id(x, 'visual', cid, sid))}
                            for x in p.d['drones']}
            if m.pet.owned:
                pc = m.pet.config(cid, sid)
                pet[cid] = {y: {'capacity': m.pet.open_slots(y), 'items': [e for e in (_item(p, i) for i in pc.get(y, [])) if e]}
                            for y in PETM.ALL_SLOTS}
        row = p.ship_row(sid)
        st = m.stats(sid)
        damage = sum(SHP.ITEMS['lasers'].get(l, {}).get('damage', 0) for l in p.loadout(sid).get('laser', []))
        ships.append({'id': sid, 'lootId': g['lootId'], 'design': g.get('design'), 'appearance': p.ship_look(sid), 'active': sid == p.d['active_ship'],
                        'favorite': bool(g.get('favorite')), 'active_config': str(g['active_config']), 'slots': slots, 'configs': configs,
                        'drones': drones, 'pet': pet or None, 'designs': m.designs(sid),
                        'position': g.get('position'), 'registered': bool(g.get('saved_config')),
                        'value': {'hp': st.get('hp_max') or row.get('hp'), 'shield': st.get('shield_max'), 'speed': st.get('display'),
                                  'cargo': row.get('cargo'), 'damage': damage, 'laser': st.get('lasers')}})
    ships.sort(key=lambda x: (not x['active'], not x['favorite'], int(x['id'])))

    kinds = {}

    def kind(l):
        """Per item kind once (tester report 2026-12-11: with tens of thousands of items every change of the editor took seconds)."""
        k = kinds.get(l)
        if k is None:
            t = (['ship'] if SHP.slot_of(l) else []) + (['drone'] if SHP.drone_ok(l) or l in SHP.DESIGNS else []) + (['pet'] if PETM.slot_for(l) else [])
            k = kinds[l] = dict(targets=t, slot=SHP.slot_of(l) or PETM.slot_for(l) or (_design_slot(l) if l in SHP.DESIGNS else 'other'),
                                pet_slot=PETM.slot_for(l), heat=bool(PETM.heat_slot_ok(l)), maximum=maximum(l))
        return k
    inventory = []
    for i, l in p.d['items'].items():
        if l.startswith('ship_') or (l.startswith('drone_') and l not in SHP.DESIGNS):     # ships and drones have their own tabs
            continue
        place = places.get(int(i))                       # equipped items stay listed with their ship and configs (other config can use them)
        k = kind(l)
        if place and not k['targets']:
            continue
        e = _item(p, i)
        e.update(k, targets=list(k['targets']), ship=place[0] if place else None, configs=sorted(place[1]) if place else [])
        inventory.append(e)
    for g in ships:                                  # upgrade limit of the fitted items (level window)
        for c in list(g['configs'].values()) + [d for per in g['drones'].values() for d in per.values()] + list((g['pet'] or {}).values()):
            for e in c['items'] if 'items' in c else []:
                e['maximum'] = maximum(e['lootId'])
        for cfg in g['configs'].values():            # the ship's own slots: config -> slot -> items (the loop above only reaches drones and P.E.T.)
            for c in cfg.values():
                for e in c['items']:
                    e['maximum'] = maximum(e['lootId'])
    drone_list = []
    for x in p.d['drones']:
        info = SHP.DRONES.get(x['lootId'], {})
        drone_list.append({'id': x['uid'], 'lootId': x['lootId'], 'level': x.get('level', 1), 'points': x.get('points', 0),
                   'damage': int(x.get('damage', 0)), 'upgrade': int(x.get('upgrade', 0)), 'max_upgrade': UPG.max_level(x['lootId']) or 16,
                   'capacity': info.get('slot', 1), 'single': bool(info.get('single'))})
    petd = m.pet.d if m.pet.owned else None
    pet = None
    if petd:
        pet = {'name': petd.get('name'), 'level': petd.get('level', 0), 'ep': petd.get('ep', 0), 'fuel': int(petd.get('fuel', 0)),
               'max_fuel': PETM.PET['max_fuel'], 'max_level': len(PETM.PET['levels']) - 1, 'destroyed': bool(petd.get('destroyed')),
               'slot': {y: m.pet.open_slots(y) for y in PETM.PET['max_slots']}, 'max_slots': dict(PETM.PET['max_slots']),
               'heat': m.pet.heat_lv(), 'heat_unlocked': m.pet.heat_lv() >= PETM.HEAT['slot_level']}
    ammo = [[l, int(n), next((t for pre, t in AMMO if l.startswith(pre)), 'other')] for l, n in sorted(p.d.get('ammunition', {}).items())
            if l not in PA.MENU_ONLY]
    minerals = {m_['oreType']['typeValue']: m_['count'] for m_ in p.d.get('ores', [])}
    ores = [[int(t), loot, int(minerals.get(int(t), 0))] for t, loot in sorted(SHP.ITEMS['ores']['kinds'].items(), key=lambda kv: int(kv[0]))]
    now = time.time()
    boosters = [[l, int(max(0, (b.get('end_time') or 0) - now) + (b.get('remaining') or 0))] for l, b in sorted(p.d.get('boosters', {}).items())]
    k = p.d.get('position', {})
    quests = p.d.get('quests', {})
    out = {
        'pilot': {'name': pl.get('userName'), 'company': pl.get('factionId'), 'level': lv, 'ep': pl.get('ep', 0), 'level_base': base,
                  'next_level': next_, 'max_level': lv_tab[-1][0], 'honor': pl.get('honourPoints', 0), 'credits': pl.get('credits', 0),
                  'uridium': pl.get('uridium', 0), 'premium': bool(pl.get('premium')), 'clan': pl.get('clanTag') or '',
                  'rank': (p.d.get('rank') or {}).get('rank'), 'bank': p.d.get('bank', 0), 'play_sec': int(p.d.get('play_sec') or 0),
                  'created': p.d.get('created'), 'skill_points': (p.d.get('skills') or {}).get('points', 0)},
        'state': {'hp': int(p.d['ship'].get('hitPoints', 0)), 'max_hp': p.d['ship'].get('hitMax', 0),
                  'shield': int(p.d['ship'].get('shield', 0)), 'shield_max': p.d['ship'].get('shieldMax', 0),
                  'map': k.get('mapId'), 'map_name': H.name(k.get('mapId', 0)), 'main_map': H.name(HOME_MAP.get(pl.get('factionId'), 5)),
                  'cargo': p.cargo_used(), 'cargo_max': p.d['ship'].get('cargoSpaceMax', 0)},
        'ships': ships, 'active_ship': p.d['active_ship'], 'drones': drone_list, 'max_drones': SHP.ITEMS['max_drones'],
        'drone_levels': [x['points'] for x in SHP.LEVELS], 'pet': pet, 'pet_slots': list(PETM.ALL_SLOTS),
        'inventory': inventory, 'ammunition': ammo, 'ores': ores,
        'sources': [[l, int(n)] for l, n in sorted(p.d.get('other_items', {}).items()) if isinstance(n, (int, float))],
        'cbs_modules': cbs_modules(p),
        'cbs_stations': cbs_stations(p),
        'boosters': boosters,
        'quests': {'active': len(quests.get('active', {})), 'done': len(quests.get('done', []))},
        # CPUs that work with uses (Jump CPU, Cloak ...): lootId -> [remaining, uses of one refill]; uses per lootId (extras.py)
        'rights': {l: [int(p.d.get('extra_uses', {}).get(l, SHP.EX.X[l]['right'] * sum(1 for x in p.d['items'].values() if x == l))),
                       SHP.EX.X[l]['right']]
                   for l in sorted(set(p.d['items'].values())) if 'right' in SHP.EX.X.get(l, {})},
        'pools': {l: rng_pool(l) for l in sorted(set(p.d['items'].values())) if rng_kind(l)},
        'all_ships': sorted(SHP.ITEMS['ships']),
        'stats': stats(p),
        'skills': skills(p, m),
        'titles': titles(p),
    }
    if original:
        out['diff'] = diff(original, p.d)
    return out


# ------------------------------------------------------------------ difference summary (draft vs. original save)
def _layout(d):
    """Where the fitted items are: a set of (ship, config, section, item)."""
    out = set()
    for sid, s in d.get('ships', {}).items():
        for key in ('configs', 'drone_config', 'pet_config'):
            for cid, cfg in s.get(key, {}).items():
                for slot, ids in cfg.items():
                    out |= {(sid, cid, key, slot, i) for i in ids}
        for cid, cfg in s.get('drone_design', {}).items():
            for did, per in cfg.items():
                out |= {(sid, cid, 'design', did, i) for i in per.values() if i}
    return out


def _other(a, b):
    """Changes without a value to show: the ships' favourite mark and chosen config, a move within the same map, the maintenance tab's resets
    (Clan Battle Stations: the listed station records, cbs_stations)."""
    sa, sb = a.get('ships', {}), b.get('ships', {})
    both = [(sa[sid], s) for sid, s in sb.items() if sid in sa]
    qa, qb = a.get('quests', {}).get('active', {}), b.get('quests', {}).get('active', {})
    stations = lambda d: {k: v for k, v in ((d.get('cbs') or {}).get('asteroids') or {}).items() if _cbs_listed(v)} or None

    def emptied(k):                                    # by its old entries: the operations of the draft write new ones (a granted item, uridium)
        old, new = a.get(k) or [], b.get(k) or []
        return bool(old) and old[0] not in new and old[-1] not in new
    changed = {
        'favorite': any(bool(x.get('favorite')) != bool(y.get('favorite')) for x, y in both),
        'config': any(x.get('active_config') != y.get('active_config') for x, y in both),
        'position': a.get('position', {}).get('mapId') == b.get('position', {}).get('mapId') and a.get('position') != b.get('position'),
        'key_bindings': a.get('key_bindings') != b.get('key_bindings'),
        'hints': any(a.get(k) and not b.get(k) for k in ('tips_shown', 'hints_closed', 'event_notification')),
        'ui': a.get('ui') != b.get('ui'),
        'game_settings': a.get('settings') != b.get('settings'),
        'active_quests': bool(set(qa) - set(qb)),
        'history': emptied('logbook') or emptied('account_history'),
        'cbs_stations': stations(a) != stations(b) or len((a.get('cbs') or {}).get('unknown_asteroids') or {}) != len((b.get('cbs') or {}).get('unknown_asteroids') or {})}
    return [k for k, x in changed.items() if x]


def diff(a, b):
    """What changed from the original save (a) to the draft (b): fields [name, old, new], added/removed items (lootId -> count), count differences
    [lootId, old, new], equipment (number of items whose place changed), ships, drones, other (_other). The panel can save only when 'number' is
    not 0: everything an operation can change has to be counted here."""
    pa, pb = a.get('pilot', {}), b.get('pilot', {})
    fields = [[k, pa.get(f), pb.get(f)] for k, f in (('name', 'userName'), ('company', 'factionId'), ('level', 'level'), ('ep', 'ep'),
                                                     ('credits', 'credits'), ('uridium', 'uridium'), ('honor', 'honourPoints'),
                                                     ('premium', 'premium')) if pa.get(f) != pb.get(f)]
    if a.get('active_ship') != b.get('active_ship'):
        fields.append(['active_ship', a['ships'].get(a.get('active_ship'), {}).get('lootId'),
                        b['ships'].get(b.get('active_ship'), {}).get('lootId')])
    if a.get('position', {}).get('mapId') != b.get('position', {}).get('mapId'):
        import map_links as H
        fields.append(['map', H.name(a.get('position', {}).get('mapId', 0)), H.name(b.get('position', {}).get('mapId', 0))])
    ka, kb = a.get('skills') or {}, b.get('skills') or {}          # pilot sheet
    fields += [[k, int(ka.get(f, 0)), int(kb.get(f, 0))] for k, f in (('skill_points', 'points'), ('skill_resets', 'resets')) if ka.get(f, 0) != kb.get(f, 0)]
    disks = [int((d.get('gates') or {}).get('log_disk', 0)) for d in (a, b)]
    if disks[0] != disks[1]:
        fields.append(['log_disks'] + disks)
    lka, lkb = ka.get('level') or {}, kb.get('level') or {}
    skill = [[s, lka.get(s, 0), lkb.get(s, 0)] for s in sorted(set(lka) | set(lkb)) if lka.get(s, 0) != lkb.get(s, 0)]
    look = lambda s: s.get('design') or s['lootId']               # the ship's chosen design (player_profile.ship_look)
    for sid, s in b.get('ships', {}).items():
        if sid in a.get('ships', {}) and look(a['ships'][sid]) != look(s):
            fields.append(['look', look(a['ships'][sid]), look(s)])
    if int(a.get('ship', {}).get('hitPoints', 0)) != int(b.get('ship', {}).get('hitPoints', 0)):
        fields.append(['hp', int(a['ship'].get('hitPoints', 0)), int(b['ship'].get('hitPoints', 0))])
    if int(a.get('ship', {}).get('shield', 0)) != int(b.get('ship', {}).get('shield', 0)):
        fields.append(['shield', int(a['ship'].get('shield', 0)), int(b['ship'].get('shield', 0))])
    say = lambda d: dict(collections.Counter(d.values()))
    items_a, items_b = say(a.get('items', {})), say(b.get('items', {}))
    ga = say({k: s['lootId'] for k, s in a.get('ships', {}).items()})
    gb = say({k: s['lootId'] for k, s in b.get('ships', {}).items()})
    da = say({str(x['uid']): x['lootId'] for x in a.get('drones', [])})
    db = say({str(x['uid']): x['lootId'] for x in b.get('drones', [])})
    designs = lambda d: dict(collections.Counter(l for s in d.get('ships', {}).values() for l in s.get('designs') or []))   # ship designs: kept on the ship, not in items
    sa, sb = designs(a), designs(b)
    added, leaving = {}, {}
    for x, y in ((items_a, items_b), (ga, gb), (da, db), (sa, sb)):
        for l in set(x) | set(y):
            n = y.get(l, 0) - x.get(l, 0)
            if n > 0:
                added[l] = added.get(l, 0) + n
            elif n < 0:
                leaving[l] = leaving.get(l, 0) - n
    counts = []
    for key in ('ammunition', 'other_items'):
        counts_a, counts_b = a.get(key, {}), b.get(key, {})
        counts += [[l, int(counts_a.get(l, 0)), int(counts_b.get(l, 0))] for l in sorted(set(counts_a) | set(counts_b))
                    if isinstance(counts_a.get(l, 0), (int, float)) and isinstance(counts_b.get(l, 0), (int, float)) and int(counts_a.get(l, 0)) != int(counts_b.get(l, 0))]
    import shop as SHP
    ma = {m['oreType']['typeValue']: m['count'] for m in a.get('ores', [])}
    mb = {m['oreType']['typeValue']: m['count'] for m in b.get('ores', [])}
    counts += [[SHP.ORES.get(t, str(t)), int(ma.get(t, 0)), int(mb.get(t, 0))] for t in sorted(set(ma) | set(mb)) if ma.get(t, 0) != mb.get(t, 0)]
    ba, bb = a.get('boosters', {}), b.get('boosters', {})
    boost = sorted(l for l in set(ba) | set(bb) if ba.get(l) != bb.get(l))
    level = []
    counts_a = {x['uid']: x for x in a.get('drones', [])}
    for x in b.get('drones', []):
        y = counts_a.get(x['uid'])
        if y and (y.get('level'), y.get('upgrade', 0), y.get('damage', 0)) != (x.get('level'), x.get('upgrade', 0), x.get('damage', 0)):
            level.append(x['lootId'])
    for key in ('upgrade_level', 'item_level'):                    # Assembly level; level of a P.E.T. gear or protocol
        upgrades_a, upgrades_b = a.get(key, {}), b.get(key, {})
        level += [b['items'][i] for i in set(upgrades_a) | set(upgrades_b) if upgrades_a.get(i, 0) != upgrades_b.get(i, 0) and i in b.get('items', {})]
    for key in ('unstable', 'particle', 'qfc'):                    # random attributes (edit window)
        ra, rb = a.get(key, {}), b.get(key, {})
        level += [b['items'][i] for i in rb if ra.get(i) != rb[i] and i in a.get('items', {}) and i in b.get('items', {})]
    charges_a, hb = a.get('extra_uses', {}), b.get('extra_uses', {})
    counts += [[l, int(charges_a.get(l, 0)), int(hb[l])] for l in sorted(hb) if charges_a.get(l) != hb[l]]
    pet_of = lambda d:{k: (d.get('pet') or {}).get(k) for k in ('name', 'level', 'ep', 'fuel', 'destroyed', 'slot')}
    if pet_of(a) != pet_of(b):
        level.append('pet')
    import achievement as ACV
    import stealable_titles as ST
    titles_of = lambda d: (d.get('achievements') or {}).get('titles') or []
    worn_a, worn_b = ((d.get('achievements') or {}).get('title', -1) for d in (a, b))
    if worn_a != worn_b:
        for k in titles_of(a) + titles_of(b):
            ACV.title_id(k)
        fields.append(['title', ACV.TITLE_KEYS.get(worn_a), ACV.TITLE_KEYS.get(worn_b)])
    ta, tb = (set(titles_of(d)) | {ST.KEYS[t] for t in _held(d)} for d in (a, b))
    title_changes = [[k, k in tb] for k in sorted(ta ^ tb)]            # [key, added]
    other = _other(a, b)
    layout_a, layout_b = _layout(a), _layout(b)
    hardware = len({t[-1] for t in layout_a ^ layout_b})
    return {'fields': fields, 'added': added, 'leaving': leaving, 'counts': counts, 'boosters': boost, 'levels': level,
            'hardware': hardware, 'other': other, 'skills': skill, 'titles': title_changes,
            'number': len(fields) + len(skill) + len(added) + len(leaving) + len(counts) + len(boost) + len(level) + (1 if hardware else 0) + len(other)
            + len(title_changes)}


# ------------------------------------------------------------------ operations
def _int(v, lo, hi):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError, OverflowError):
        raise ValueError('A number was expected: %s', str(v))


def _result(msgs, name):
    """Success or rejection reason (BaseKey name) from the game's response command."""
    import shop as SHP
    cmd = next((x[1] for x in msgs or [] if isinstance(x, tuple) and x[0] == name), None) or {}
    ok = (cmd.get('resultId') if 'resultId' in cmd else cmd.get('result')) == 1
    if not ok:
        e = cmd.get('errorMessage') or cmd.get('description') or {}
        if e.get('type') == 1:                         # raw text: shop.REASONS (the client has no language here: it's English)
            key = next((k for k, (en, _tr) in SHP.REASONS.items() if en == e.get('stringBasekey')), e.get('stringBasekey'))
        else:
            key = {v: k for k, v in SHP.BASEKEY.items()}.get(e.get('enumBaseKey'))
        if key in REJECTS:
            raise ValueError(REJECTS[key])
        raise ValueError("The game didn't allow this: %s", key or '?')


def op_pilot(pr, m, o):
    pl = pr.d['pilot']
    if 'name' in o:
        import names as NAMES
        name = str(o['name']).strip()
        if NAMES.problem(name):                    # the same rule as the in-game rename (names.py)
            raise ValueError('The pilot name must be 3-20 characters, without %s.', NAMES.SHOWN)     # template + arg: the panel translates it
        pl['userName'] = name
    for key, field, lo, hi in (('credits', 'credits', 0, 10 ** 12), ('uridium', 'uridium', 0, 10 ** 12),
                               ('honor', 'honourPoints', -10 ** 12, 10 ** 12)):
        if key in o:
            pl[field] = _int(o[key], lo, hi)
    if 'level' in o:                                  # level: EP is that level's threshold (the game also computes the level from EP)
        table = levels()
        pl['level'] = max(table[0][0], min(_int(o['level'], 1, 10 ** 3), table[-1][0]))
        pl['ep'] = next(need for lv, need in table if lv == pl['level'])
    if 'ep' in o:
        pl['ep'] = _int(o['ep'], 0, 2 ** 62)
        pl['level'] = level_of(pl['ep'])
    if 'premium' in o:
        pl['premium'] = bool(o['premium'])
    if 'company' in o and int(o['company']) != pl.get('factionId'):
        f = int(o['company'])
        if f not in COMPANIES:
            raise ValueError('Choose a company (MMO, EIC or VRU).')
        pl['factionId'] = f
        home_base(pr)                                     # should not stay on the other company's map
    pr.dirty = True


def home_base(pr):
    mid = HOME_MAP.get(pr.d['pilot'].get('factionId'), 5)
    pos = PA.station_pos(mid)
    if not pos:
        raise ValueError("The home station's position was not found.")
    pr.d['position'] = {'mapId': mid, 'x': pos[0], 'y': pos[1]}
    for s in pr.d['ships'].values():                 # also the places where the ships wait (on activation one would go there)
        s.pop('position', None)
    pr.dirty = True


def op_give(pr, m, o):
    """Give an item (the game's reward path); if equip is given ({ship, config, target, drone, set}) the new items are fitted there (the reward path may have fitted
    them to an active ship with a free slot: they come off from there first). When the target's slots are full the rest stay in the inventory."""
    known = PA.known_loots()
    equip = o.get('equip')
    for loot, n in o.get('items') or []:
        loot = str(loot)
        if loot in PA.MENU_ONLY or loot not in known and not loot.startswith(('ammunition_', 'resource_', 'ship_', 'drone_', 'booster_')):
            raise ValueError('Unknown item: %s', loot)
        if '_design_' not in loot and any(s['lootId'] == loot for s in pr.d['ships'].values()):
            raise ValueError('This ship is already in the hangar: %s', loot)        # one of each ship in the game (the reward path skips)
        before = set(pr.d['items'])
        m.reward(loot, _int(n, 1, 10 ** 9))
        if not equip:
            continue
        new_ = [int(i) for i, l in pr.d['items'].items() if i not in before and l == loot]
        busy, active = pr.equipped_ids(), pr.ship()
        for k, i in enumerate(new_):
            if i in busy:
                m.handle('HangarShipMoveItemsRequest', {'items': [i], 'source': 'ship', 'destination': 'inventory', 'droneId': 0, 'slotSet': '',
                                                        'configId': int(active['active_config']), 'hangarId': active['hangarId']})
            try:
                op_move(pr, m, dict(equip, direction='equip', item=i))
            except ValueError:
                if not k:                              # if none could be fitted, the game's reason
                    raise
                break


def op_move(pr, m, o):
    sid = str(o.get('ship'))
    if sid not in pr.d['ships']:
        raise ValueError('Ship not found.')
    equip, target = o.get('direction') == 'equip', o.get('target') if o.get('target') in ('ship', 'drone', 'pet') else 'ship'
    f = {'items': [int(i) for i in (o.get('items') or [o.get('item')])], 'source': 'inventory' if equip else target,
         'destination': target if equip else 'inventory', 'configId': int(o.get('config') or 1), 'hangarId': pr.ship(sid)['hangarId'],
         'droneId': int(o.get('drone') or 0), 'slotSet': 'default' if target == 'drone' else 'heat' if o.get('set') == 'heat' else ''}
    _result(m.handle('HangarShipMoveItemsRequest', f), 'HangarShipMoveItemsCommand')


def op_delete(pr, m, o):
    """Delete the items that are not fitted (without selling)."""
    busy = pr.equipped_ids()
    for i in o.get('items') or []:
        i = int(i)
        if i in busy:
            raise ValueError("An equipped item can't be deleted: unequip it first.")
        _forget(pr, i)
    pr.dirty = True


def op_active_ship(pr, m, o):
    msgs, _changed = m.activate({'shipId': str(o.get('ship'))}, in_station=True, travel=True)
    _result(msgs, 'HangarShipActivateShipCommand')


def op_config(pr, m, o):
    sid = str(o.get('ship') or pr.d['active_ship'])
    ship = pr.ship(sid)
    n = str(_int(o.get('config'), 1, 2))
    if n in ship['configs']:
        ship['active_config'] = int(n)
        pr.sync_equipment()
        m.apply_stats()
        pr.dirty = True


def op_design(pr, m, o):
    msgs, _reload = m.change_model({'shipId': str(o.get('ship')), 'lootId': str(o.get('lootId') or '')})
    _result(msgs, 'HangarShipChangeShipModelCommand')


def op_favorite(pr, m, o):
    _result(m.handle('HangarShipFavouriteRequest', {'shipId': str(o.get('ship')), 'favourite': bool(o.get('favorite'))}),
           'HangarShipFavouriteCommand')


def op_clear(pr, m, o):
    _result(m.handle('HangarShipClearConfigRequest', {'wipe': 0, 'configId': int(o.get('config') or 1), 'shipId': str(o.get('ship'))}),
           'HangarShipClearConfigCommand')


def op_import(pr, m, o):
    _result(m.handle('HangarShipImportConfigRequest', {'originShipId': str(o.get('ship')), 'targetShipId': str(o.get('target'))}),
           'HangarShipImportConfigCommand')


# ------------------------------------------------------------------ batch tools: copies of items, copy of a ship's setup, identical items
NOTES = []                       # what a batch operation did, for the panel's message (apply() adds it to the view as 'notes')

def _records():
    """Every per-item record (key: item id) the game keeps: a copy takes them all, a deleted item loses them all (the paid upgrade record and
    the Xeno Resonator effect were missing here; inventory.ITEM_RECORDS is the game's own list)."""
    import inventory as INV
    return INV.ITEM_RECORDS


def _clone(pr, i):
    """A new item identical to item i: same lootId, level, upgrade level and random attributes (drawn first if not drawn yet) -> the new id."""
    import ship_module as GM
    import particle as PC
    i = str(int(i))
    loot = pr.d['items'][i]
    t = rng_kind(loot)
    if t == 'module':
        GM.state(pr, i)
    elif t == 'pc':
        PC.ensure(pr, i)
    new = pr.new_item(loot)
    for k in _records():
        rec = pr.d.get(k, {}).get(i)
        if rec is not None:
            pr.d.setdefault(k, {})[str(new)] = json.loads(json.dumps(rec))
    pr.dirty = True
    return new


def _forget(pr, i):
    pr.d['items'].pop(str(i), None)
    for k in _records():
        pr.d.get(k, {}).pop(str(i), None)


def op_duplicate(pr, m, o):
    """Copies of an item (same level, upgrade and random attributes). count: how many (they go to the inventory). With equip ({ship, config,
    target, drone, set}) the copies are fitted there through the game's own rules; on a drone, when it is full the next drones are tried. With
    fill, copies are made only while one can still be fitted (count is then the upper limit): every free slot gets one."""
    i = str(int(o.get('item') or 0))
    if i not in pr.d['items']:
        raise ValueError('Item not found.')
    equip, fill = o.get('equip'), bool(o.get('fill')) and bool(o.get('equip'))
    n = _int(o.get('count') or (500 if fill else 1), 1, 500)
    drones = []
    if equip and equip.get('target') == 'drone':
        first = int(equip.get('drone') or 0)
        drones = [first] + [x['uid'] for x in pr.d['drones'] if x['uid'] != first]
    made = fitted = 0
    fitting = bool(equip)
    dslot = _design_slot(pr.d['items'][i]) if drones else None   # drone designs: only empty design slots count as free
    for _k in range(n):
        new = _clone(pr, i)
        made += 1
        if not fitting:
            continue
        ok = False
        while not ok:
            if dslot and _design_taken(pr, equip.get('ship'), equip.get('config'), drones[0], dslot):
                if len(drones) > 1:
                    drones.pop(0)
                    continue
                break
            try:
                op_move(pr, m, dict(equip, direction='equip', item=new, **({'drone': drones[0]} if drones else {})))
                ok = True
            except ValueError:
                if len(drones) > 1:
                    drones.pop(0)                     # this drone is full: the next one
                    continue
                break
        if ok:
            fitted += 1
            continue
        fitting = False                               # no free slot left: the rest stay in the inventory
        if fill:
            _forget(pr, new)
            made -= 1
            break
    NOTES.append({'kind': 'duplicate', 'made': made, 'fitted': fitted})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_match(pr, m, o):
    """Every other item with the same lootId becomes identical to this one: level, upgrade level and random attributes. Where an item can be
    fitted is left as it is (a module's ships, the ship a QFC is bound to), so nothing that is equipped comes off."""
    import ship_module as GM
    import particle as PC
    i = str(int(o.get('item') or 0))
    loot = pr.d['items'].get(i)
    if not loot:
        raise ValueError('Item not found.')
    t = rng_kind(loot)
    key = {'module': 'unstable', 'pc': 'particle', 'qfc': 'qfc'}.get(t)
    if t == 'module':
        GM.state(pr, i)
    elif t == 'pc':
        PC.ensure(pr, i)
    src = pr.d.get(key, {}).get(i) if key else None
    others = [j for j, l in pr.d['items'].items() if l == loot and j != i]
    for j in others:
        for k in ('item_level', 'upgrade_level'):
            v = pr.d.get(k, {}).get(i)
            if v is None:
                pr.d.get(k, {}).pop(j, None)
            else:
                pr.d.setdefault(k, {})[j] = v
        if src is not None:
            old = pr.d.setdefault(key, {}).get(j) or {}
            rec = json.loads(json.dumps(src))
            for k in ('ship', 'ships'):
                if k in old:
                    rec[k] = old[k]
            pr.d[key][j] = rec
    NOTES.append({'kind': 'match', 'count': len(others)})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_copy_config(pr, m, o):
    """Copy a ship's setup to another ship (the Transfer System moves it, and refuses a target with fewer slots): the target gets copies of the
    items of both configs, so the source keeps everything. What the target has no slot for is left out, in slot order; the target's old items go to
    the inventory. drones: also the items and designs on the drones and the P.E.T. equipment (they are fitted per ship). adapt: copies of unstable
    modules also work on the target ship and copies of Quantum Fluid Cores are bound to it (otherwise those that don't fit the target are left out)."""
    import shop as SHP
    import ship_module as GM
    src, dst = str(o.get('ship')), str(o.get('target'))
    if src == dst or src not in pr.d['ships'] or dst not in pr.d['ships']:
        raise ValueError('Choose a ship.')
    a, b = pr.ship(src), pr.ship(dst)
    bl = b['lootId']
    adapt, with_drones = bool(o.get('adapt', True)), bool(o.get('drones', True))
    items = pr.d['items']
    cpu = lambda i: 0 if SHP.EX.slot_bonus_of([items[str(i)]]) else 1          # the Slot CPU first: it opens extra slots

    def fits(slot, i):
        if slot == 'upgrades':
            return GM.equip_allowed(pr, i, bl) or (adapt and GM.unstable(items[str(i)]) and bl in GM.all_ships())
        if slot == 'QuantumFluidCore':
            rec = pr.d.get('qfc', {}).get(str(i))
            return bool(rec) and (adapt or rec.get('ship') == bl)
        return True

    plan = {}
    for c, cfg in a['configs'].items():
        plan[c] = {}
        extras = sorted((i for i in cfg.get('extra', []) if str(i) in items), key=cpu)
        for slot, ids in cfg.items():
            ids = extras if slot == 'extra' else [i for i in ids if str(i) in items]
            keep = [i for i in ids if fits(slot, i)]
            cap = m.capacity(slot, dst, extras=[items[str(i)] for i in extras]) if slot == 'extra' else m.capacity(slot, dst)
            plan[c][slot] = keep[:max(0, cap)]
    copies = {}

    def copy(i):
        if i not in copies:
            copies[i] = new = _clone(pr, i)
            loot = items[str(new)]
            if rng_kind(loot) == 'qfc':
                pr.d['qfc'][str(new)]['ship'] = bl
            elif GM.unstable(loot) and not GM.equip_allowed(pr, new, bl):
                rec = GM.state(pr, new)
                rec['ships'] = sorted(set(rec.get('ships') or []) | {bl})
        return copies[i]

    new_cfg = {c: {slot: [copy(i) for i in ids] for slot, ids in plan[c].items()} for c in a['configs']}         # copies first: new_item takes the lock itself
    side = {}
    if with_drones:
        side['drone_config'] = {c: {uid: [copy(i) for i in ids if str(i) in items] for uid, ids in per.items()}
                                for c, per in a.get('drone_config', {}).items()}
        side['drone_design'] = {c: {uid: {k: (copy(i) if i and str(i) in items else None) for k, i in kinds.items()} for uid, kinds in per.items()}
                                for c, per in a.get('drone_design', {}).items()}
        side['pet_config'] = {c: {slot: [copy(i) for i in ids if str(i) in items] for slot, ids in per.items()}
                              for c, per in a.get('pet_config', {}).items()}
    with pr.lock:
        b['configs'].update(new_cfg)
        b.update(side)
        for c in b['configs']:
            b.setdefault('drone_config', {}).setdefault(c, {})
    wanted = {i for cfg in a['configs'].values() for ids in cfg.values() for i in ids if str(i) in items}
    skipped = len(wanted - set(copies))
    NOTES.append({'kind': 'copy_config', 'copied': len(copies), 'skipped': skipped})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


# ------------------------------------------------------------------ inventory management: several items at once (the panel's selection)
def _ids(pr, o):
    """The operation's item ids (those that still exist), without repeats, in the given order."""
    out = []
    for i in o.get('items') or []:
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if str(i) in pr.d['items'] and i not in out:
            out.append(i)
    if not out:
        raise ValueError('No item selected.')
    return out


def _places(pr, i):
    """Where item i is fitted: [{ship, config, target, drone, set}] (one entry per config; a drone design counts as drone equipment)."""
    out = []
    for sid, s in pr.d['ships'].items():
        for cid in sorted(set(s.get('configs', {})) | set(s.get('drone_config', {})) | set(s.get('drone_design', {})) | set(s.get('pet_config', {}))):
            if any(i in ids for ids in s.get('configs', {}).get(cid, {}).values()):
                out.append({'ship': sid, 'config': int(cid), 'target': 'ship'})
            for uid, ids in s.get('drone_config', {}).get(cid, {}).items():
                if i in ids:
                    out.append({'ship': sid, 'config': int(cid), 'target': 'drone', 'drone': int(uid)})
            for uid, kinds in s.get('drone_design', {}).get(cid, {}).items():
                if i in (kinds or {}).values():
                    out.append({'ship': sid, 'config': int(cid), 'target': 'drone', 'drone': int(uid), 'slot': 'design'})
            for slot, ids in s.get('pet_config', {}).get(cid, {}).items():
                if i in ids:
                    out.append({'ship': sid, 'config': int(cid), 'target': 'pet', 'set': 'heat' if slot == 'heat' else ''})
    return out


def _slot_cpu_last(pr, ids):
    """Slot CPUs after the other items (taking it off first would leave the extras it opens without a slot)."""
    import shop as SHP
    return sorted(ids, key=lambda i: 1 if SHP.EX.slot_bonus_of([pr.d['items'][str(i)]]) else 0)


def _unequip(pr, m, i):
    """Take item i off everywhere (through the game's rules) -> the places it was in."""
    places = _places(pr, i)
    for p in places:
        op_move(pr, m, dict(p, direction='kick', item=i))
    return places


def _equip_anywhere(pr, m, i, ship, config):
    """Fit item i into the given ship's config where it belongs: ship slots, otherwise the drones (the next drone when one is full), otherwise the
    P.E.T. -> whether it was fitted."""
    import shop as SHP
    import pet as PETM
    loot = pr.d['items'][str(i)]
    tries = []
    if SHP.slot_of(loot):
        tries.append({'target': 'ship'})
    if SHP.drone_ok(loot) or loot in SHP.DESIGNS:
        ds = _design_slot(loot)
        tries += [{'target': 'drone', 'drone': x['uid']} for x in pr.d['drones'] if not (ds and _design_taken(pr, ship, config, x['uid'], ds))]
    if PETM.slot_for(loot):
        tries.append({'target': 'pet'})
        if PETM.heat_slot_ok(loot):
            tries.append({'target': 'pet', 'set': 'heat'})
    for t in tries:
        try:
            op_move(pr, m, dict(t, ship=ship, config=config, direction='equip', item=i))
            return True
        except ValueError:
            continue
    return False


def _grant(pr, m, loot):
    """A new item through the game's reward path, left in the inventory (the reward path may fit it to the active ship) -> its id."""
    before = set(pr.d['items'])
    m.reward(loot, 1)
    new = [int(i) for i, l in pr.d['items'].items() if i not in before and l == loot]
    if not new:
        raise ValueError('Unknown item: %s', loot)
    i = new[0]
    if i in pr.equipped_ids():
        _unequip(pr, m, i)
    return i


def op_equip_many(pr, m, o):
    """Fit the selected items into a ship's config (ship, config; default: the active ship's active config), each where it belongs. Items
    fitted in another config of that ship can be used too; the others that are fitted elsewhere are skipped. Those without a free slot stay."""
    sid = str(o.get('ship') or pr.d['active_ship'])
    if sid not in pr.d['ships']:
        raise ValueError('Ship not found.')
    cid = _int(o.get('config') or pr.ship(sid)['active_config'], 1, 2)
    done = skipped = 0
    for i in _slot_cpu_last(pr, _ids(pr, o))[::-1]:          # a Slot CPU first: it opens the extra slots
        places = _places(pr, i)
        if any(p['ship'] != sid or p['config'] == cid for p in places) or not _equip_anywhere(pr, m, i, sid, cid):
            skipped += 1
        else:
            done += 1
    NOTES.append({'kind': 'equip_many', 'done': done, 'skipped': skipped})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_unequip_many(pr, m, o):
    """Take the selected items off. With ship and config only there (the other config keeps them); otherwise everywhere."""
    sid, cid = o.get('ship'), o.get('config')
    done = 0
    for i in _slot_cpu_last(pr, _ids(pr, o)):
        for p in _places(pr, i):
            if sid is not None and (p['ship'] != str(sid) or (cid is not None and p['config'] != int(cid))):
                continue
            op_move(pr, m, dict(p, direction='kick', item=i))
            done += 1
    NOTES.append({'kind': 'unequip_many', 'done': done})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def _cbs_fitted(p):
    """The ids (str) of the modules fitted on this save's stations: cbs.modules holds them too (cbs.available_cmd leaves them out)."""
    st = p.d.get('cbs') or {}
    return {str(y.get('iid')) for key in ('asteroids', 'unknown_asteroids') for a in (st.get(key) or {}).values() if isinstance(a, dict)
            for y in (a.get('slots') or {}).values() if isinstance(y, dict)}


def cbs_modules(p):
    """The Clan Battle Station modules in the inventory (cbs.py: profile cbs.modules, one instance per module; the ones fitted on a
    station are in that list too and are left out here), by kind and level: [{loot, name, level, ids}] (tester report 2026-12-11: they
    were not in the editor)."""
    import cbs as CBS
    gr = {}
    fitted = _cbs_fitted(p)
    for iid, x in ((p.d.get('cbs') or {}).get('modules') or {}).items():
        if isinstance(x, dict) and x.get('loot') and str(iid) not in fitted:
            gr.setdefault((x['loot'], int(x.get('level', 0))), []).append(int(iid))
    return [dict(loot=l, name=CBS.MODS.get(l, {}).get('name', l), level=lv, ids=sorted(ids)) for (l, lv), ids in
            sorted(gr.items(), key=lambda kv: (CBS.MODS.get(kv[0][0], {}).get('name', kv[0][0]), kv[0][1]))]


def op_remove_cbs(pr, m, o):
    """Delete Clan Battle Station modules from the inventory (ids: cbs_modules)."""
    mods = (pr.d.get('cbs') or {}).get('modules') or {}
    fitted = _cbs_fitted(pr)                       # a fitted module stays: its station slot would point at nothing
    gone = sum(1 for i in o.get('ids') or [] if str(int(i)) not in fitted and mods.pop(str(int(i)), None) is not None)
    NOTES.append({'kind': 'remove', 'count': gone})
    pr.dirty = True


def _cbs_listed(a):
    """A station record the reset can act on: built, being built, modules in its slots or a bot clan race on it (an empty asteroid with only
    the virtual rival's progress is the game's normal state)."""
    return isinstance(a, dict) and (a.get('state') in ('building', 'built') or bool(a.get('slots')) or bool(a.get('race')))


def cbs_stations(p):
    """The Clan Battle Station records of the save (cbs.asteroids: the player's own in single player, the shared record in the server player's
    save on a multiplayer / bot server; cbs.unknown_asteroids: records whose asteroid is not in data/cbs.json) for the maintenance tab's reset:
    [{key, name, map, map_name, state, owner (own | rival | bot | clan | '': nobody yet), clan, modules, race, deflector}]."""
    import cbs as CBS
    import map_links as H
    st = p.d.get('cbs') or {}
    own_clan = int(p.d['pilot'].get('clanId', 0) or 0)
    out = []
    for store, unknown in ((st.get('asteroids') or {}, False), (st.get('unknown_asteroids') or {}, True)):
        for k, a in store.items():
            if not unknown and not _cbs_listed(a):
                continue
            a = a if isinstance(a, dict) else {}
            aid = int(k) if not unknown and str(k).isdigit() else None
            info = CBS.ASTEROIDS.get(aid) or {}
            owner = a.get('owner')
            slots = a.get('slots') if isinstance(a.get('slots'), dict) else {}
            kind = ('rival' if owner == 'rival' else 'bot' if owner == 'bot' else '' if not slots and a.get('state', 'vacant') == 'vacant'     # only a bot clan race: nobody's yet
                    else 'own' if a.get('clan') in (None, own_clan) else 'clan')
            out.append(dict(key=('unknown:%s' if unknown else '%s') % k, name=info.get('name') or str(k), map=info.get('map'),
                            map_name=H.name(info['map']) if info.get('map') else '', state=a.get('state') or 'vacant', owner=kind,
                            clan=a.get('rival') if kind == 'rival' else a.get('clan'),
                            modules=sum(1 for y in slots.values() if isinstance(y, dict) and not y.get('placeholder')),
                            race=sum(len(r.get('modules') or ()) for r in (a.get('race') or {}).values() if isinstance(r, dict)),
                            deflector=bool((a.get('deflector') or {}).get('on'))))
    return sorted(out, key=lambda x: (x['map'] is None, x['map'] or 0, x['name']))


def op_reset_cbs(pr, m, o):
    """Reset Clan Battle Stations (player request: stale station records were hard to recover from): the listed records (keys of cbs_stations)
    become empty asteroids, the way a destroyed station is emptied (cbs.Cbs.destroy): ownership, slots, building and installation timers,
    deflector, rival and bot clan race are cleared. The modules are not destroyed (this is no defeat): the save's player's go back to the
    inventory as they are, other players' and bot clans' wait in cbs.pending for their next login (cbs.Cbs.give_back, bot/clan_stations.py);
    the virtual rival's built-in modules disappear with its station. Undo: the draft is discarded with Cancel; Save backs the save up first."""
    import cbs as CBS
    st = pr.d.setdefault('cbs', {})
    mods = st.setdefault('modules', {})
    me = CBS.KL.name(pr)
    want = {str(k) for k in o.get('stations') or []}
    done = back = pending = 0

    def wait(owner, key, x):
        st.setdefault('pending', {}).setdefault(owner, {})[key] = x

    for store_key, unknown in (('asteroids', False), ('unknown_asteroids', True)):
        store = st.get(store_key) or {}
        for k in list(store):
            if ('unknown:%s' if unknown else '%s') % k not in want or (not unknown and not _cbs_listed(store[k])):
                continue
            a = store[k] if isinstance(store[k], dict) else {}
            rival = a.get('owner') == 'rival'
            for y in (a.get('slots') or {}).values():
                if rival or not isinstance(y, dict) or y.get('placeholder'):
                    continue
                x = y.get('module')
                if x is None:                             # single player: the slot points at the module in cbs.modules, it just becomes free
                    back += str(y.get('iid')) in mods
                elif (y.get('owner') or me) == me:
                    mods[str(y['iid'])] = x
                    back += 1
                else:
                    wait(y['owner'], str(y['iid']), x)
                    pending += 1
            for cid, r in (a.get('race') or {}).items():           # a bot clan's modules raced onto the empty asteroid: to its stock
                for n, x in enumerate((r or {}).get('modules') or ()):
                    wait('@klan:%d' % int(cid), 'reset_%s_%s_%d' % (k, cid, n), x)
                    pending += 1
            if unknown:
                store.pop(k)
            else:
                store[k] = {'state': 'vacant', 'slots': {}, 'rival_round': a.get('rival_round', 0) + (1 if rival else 0),
                            'version': a.get('version', 0) + 1}
            done += 1
    NOTES.append({'kind': 'reset_cbs', 'stations': done, 'modules': back, 'pending': pending})
    pr.dirty = True


def op_remove(pr, m, o):
    """Delete the selected items (without selling); fitted ones are taken off first, everywhere."""
    ids = _slot_cpu_last(pr, _ids(pr, o))
    for i in ids:
        _unequip(pr, m, i)
    for i in ids:
        _forget(pr, i)
    NOTES.append({'kind': 'remove', 'count': len(ids)})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_replace(pr, m, o):
    """Replace each selected item with a new item lootId (one for one): the new item goes where the old one was fitted (every config), the old one
    is deleted. keep_level: the upgrade level carries over (up to the new item's limit). Where the game refuses the new item it stays in the inventory."""
    import upgrades as UPG
    loot = str(o.get('lootId') or '')
    if loot not in PA.known_loots() or loot.startswith(('ammunition_', 'resource_', 'ship_', 'booster_')):
        raise ValueError('Unknown item: %s', loot)
    keep = bool(o.get('keep_level', True))
    ids = _slot_cpu_last(pr, _ids(pr, o))
    plan = [(i, _places(pr, i), pr.d.get('upgrade_level', {}).get(str(i))) for i in ids]
    for i, _p, _u in plan:
        _unequip(pr, m, i)
    replaced = refused = 0
    for i, places, up in plan[::-1]:                          # a Slot CPU back first
        _forget(pr, i)
        new = _grant(pr, m, loot)
        if keep and up:
            n = min(int(up), UPG.max_level(loot) or 0)
            if n:
                pr.d.setdefault('upgrade_level', {})[str(new)] = n
        ok = True
        for p in places:
            try:
                op_move(pr, m, dict(p, direction='equip', item=new))
            except ValueError:
                ok = False
        replaced += 1
        refused += not ok
    NOTES.append({'kind': 'replace', 'count': replaced, 'refused': refused})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_level_many(pr, m, o):
    """The same upgrade level (each up to its own limit) and/or P.E.T. level for every selected item."""
    import upgrades as UPG
    import pet as PETM
    n = 0
    for i in _ids(pr, o):
        loot = pr.d['items'][str(i)]
        x = {'item': i}
        if 'upgrade' in o and UPG.max_level(loot):
            x['upgrade'] = min(_int(o['upgrade'], 0, 10 ** 3), UPG.max_level(loot))
        if 'level' in o and PETM.has_levels(loot):
            x['level'] = o['level']
        if len(x) > 1:
            op_item_level(pr, m, x)
            n += 1
    NOTES.append({'kind': 'level_many', 'count': n})


def op_level_count(pr, m, o):
    """count items of the edited item's kind (itself included) end up at the same upgrade level. The others are chosen in this order: already at that
    level, at the edited item's old level, at another lower level, and higher ones last. With add, the ones the save doesn't have are made as
    copies of the edited item (to the inventory); without it, only the items there are change."""
    import upgrades as UPG
    i = str(int(o.get('item') or 0))
    loot = pr.d['items'].get(i)
    if not loot:
        raise ValueError('Item not found.')
    level = _int(o.get('upgrade') or 0, 0, UPG.max_level(loot))
    levels_ = pr.d.setdefault('upgrade_level', {})
    at = lambda j: int(levels_.get(j) or 0)
    old = at(i)
    others = sorted((j for j, l in pr.d['items'].items() if l == loot and j != i),
                    key=lambda j: (at(j) != level, at(j) != old, at(j) > level, int(j)))
    count = _int(o.get('count') or 1, 1, 1 + len(others) + 500)     # at most 500 copies at once, as in op_duplicate
    changed = 0
    for j in [i] + others[:count - 1]:
        if at(j) == level:
            continue
        if level:
            levels_[j] = level
        else:
            levels_.pop(j, None)
        changed += 1
    NOTES.append({'kind': 'level_many', 'count': changed})
    missing = count - 1 - len(others)
    if o.get('add') and missing > 0:
        for _k in range(missing):
            _clone(pr, i)
        NOTES.append({'kind': 'duplicate', 'made': missing, 'fitted': 0})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_duplicate_many(pr, m, o):
    """count copies of every selected item (to the inventory)."""
    n = _int(o.get('count') or 1, 1, 500)
    ids = _ids(pr, o)
    if len(ids) * n > 5000:
        raise ValueError('Too many copies at once (at most %s).', '5000')
    for i in ids:
        for _k in range(n):
            _clone(pr, i)
    NOTES.append({'kind': 'duplicate', 'made': len(ids) * n, 'fitted': 0})
    pr.dirty = True


def op_trim(pr, m, o):
    """Keep at most 'keep' unfitted items of each kind (lootId; random attributes, upgrade and level do not matter); the extra ones are deleted, the
    lowest upgrade first. lootIds: only these kinds (default: all)."""
    import shop as SHP
    keep = _int(o.get('keep') or 0, 0, 10 ** 6)
    only = set(o.get('lootIds') or [])
    busy = pr.equipped_ids()
    kinds = {}
    for i, l in pr.d['items'].items():
        if int(i) in busy or l.startswith('ship_') or (l.startswith('drone_') and l not in SHP.DESIGNS) or (only and l not in only):
            continue
        kinds.setdefault(l, []).append(int(i))
    up = pr.d.get('upgrade_level', {})
    gone = 0
    for l, ids in kinds.items():
        ids.sort(key=lambda i: (-int(up.get(str(i)) or 0), -pr.item_level(i), i))
        for i in ids[keep:]:
            _forget(pr, i)
            gone += 1
    NOTES.append({'kind': 'remove', 'count': gone})
    pr.dirty = True


def op_design_all(pr, m, o):
    """The same drone design (or look) on every drone of a ship's config: the copies in the ship's other config first, then free ones, new ones when
    they run out; what was in that slot goes back to the inventory."""
    loot = str(o.get('lootId') or '')
    slot = _design_slot(loot)
    if not slot:
        raise ValueError('Unknown item: %s', loot)
    sid = str(o.get('ship') or pr.d['active_ship'])
    if sid not in pr.d['ships']:
        raise ValueError('Ship not found.')
    cid = _int(o.get('config') or pr.ship(sid)['active_config'], 1, 2)
    base = {'ship': sid, 'config': cid, 'target': 'drone'}
    made = done = 0
    for x in pr.d['drones']:
        cur = pr.drone_design_id(x, slot, cid, sid)
        if cur and pr.d['items'].get(str(cur)) == loot:
            continue
        if cur:
            op_move(pr, m, dict(base, drone=x['uid'], direction='kick', item=cur))
        # usable copies: only in this ship's other config (an item can be in both configs, as in the game), or equipped nowhere. Those of the
        # other config first: otherwise the second config used up copies that another ship could have
        places = {int(i): _places(pr, int(i)) for i, l in pr.d['items'].items() if l == loot}
        free = sorted((i for i, ps in places.items() if all(p['ship'] == sid and p['config'] != cid for p in ps)), key=lambda i: not places[i])
        if not free:
            free, made = [_grant(pr, m, loot)], made + 1
        try:
            op_move(pr, m, dict(base, drone=x['uid'], direction='equip', item=free[0]))
            done += 1
        except ValueError:
            pass
    NOTES.append({'kind': 'design_all', 'done': done, 'made': made, 'drones': len(pr.d['drones'])})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_fill_drones(pr, m, o):
    """The same laser or shield generator in every empty drone slot of a ship's config: free copies of lootId first (the most upgraded ones), new
    ones when they run out. What the drones already carry stays. Extras are left out: a config takes only one of each."""
    import shop as SHP
    import upgrades as UPG
    loot = str(o.get('lootId') or '')
    if loot not in PA.known_loots():
        raise ValueError('Unknown item: %s', loot)
    if not loot.startswith(SHP.DRONE_ITEMS) or not SHP.drone_ok(loot):
        raise ValueError(REJECTS['error_can_not_equip_to_slot'])
    sid = str(o.get('ship') or pr.d['active_ship'])
    if sid not in pr.d['ships']:
        raise ValueError('Ship not found.')
    cid = _int(o.get('config') or pr.ship(sid)['active_config'], 1, 2)
    # free copies: equipped nowhere, or only in this ship's other config (an item can be in both configs, as in the game)
    free = [int(i) for i, l in pr.d['items'].items() if l == loot and all(p['ship'] == sid and p['config'] != cid for p in _places(pr, int(i)))]
    free.sort(key=lambda i: (-UPG.item_level(pr, i), not _places(pr, i), i))        # at the same level the other config's copies go first: the spare ones stay free
    made = done = 0
    for x in pr.d['drones']:
        fitted = pr.drone_config(cid, sid).get(str(x['uid']), [])
        for _n in range(SHP.DRONES[x['lootId']]['slot'] - len(fitted)):
            if not free:
                free, made = [_grant(pr, m, loot)], made + 1
            op_move(pr, m, {'ship': sid, 'config': cid, 'target': 'drone', 'drone': x['uid'], 'direction': 'equip', 'item': free.pop(0)})
            done += 1
    NOTES.append({'kind': 'fill_drones', 'done': done, 'made': made})
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_delete_ship(pr, m, o):
    """Remove the ship from the hangar; the equipment on it goes to the inventory (fitted state is computed from the ships' configs)."""
    sid = str(o.get('ship'))
    if sid not in pr.d['ships']:
        raise ValueError('Ship not found.')
    if sid == pr.d['active_ship']:
        raise ValueError("The active ship can't be removed: make another ship active first.")
    del pr.d['ships'][sid]
    pr.dirty = True


def op_drone(pr, m, o):
    import shop as SHP
    x = pr.drone(o.get('drone') or 0)
    if not x:
        raise ValueError('Drone not found.')
    if 'level' in o:                                  # level and points: the level's threshold
        x['level'] = _int(o['level'], 1, len(SHP.LEVELS))
        x['points'] = max(SHP.LEVELS[x['level'] - 1]['points'], min(int(x.get('points', 0)),
                        SHP.LEVELS[x['level']]['points'] - 1 if x['level'] < len(SHP.LEVELS) else 10 ** 9))
    if o.get('repair'):                               # an edit, not the game's repair: free, the level stays
        x['damage'] = 0
    if 'upgrade' in o:
        import upgrades as UPG
        x['upgrade'] = _int(o['upgrade'], 0, UPG.max_level(x['lootId']) or 16)
    pr.sync_equipment()
    pr.dirty = True


def op_delete_drone(pr, m, o):
    """Remove the drone (without selling): in every ship the items on it and its designs go to the inventory."""
    x = pr.drone(o.get('drone') or 0)
    if not x:
        raise ValueError('Drone not found.')
    for s in pr.d['ships'].values():
        for c in s.get('drone_config', {}).values():
            c.pop(str(x['uid']), None)
        for c in s.get('drone_design', {}).values():
            c.pop(str(x['uid']), None)
    pr.d['drones'].remove(x)
    pr.sync_equipment()
    pr.dirty = True


def op_item_level(pr, m, o):
    """An item's upgrade level (Assembly: 0 = not upgraded) or the level of a P.E.T. gear / protocol (1-4)."""
    import upgrades as UPG
    import pet as PETM
    i = str(int(o.get('item') or 0))
    loot = pr.d['items'].get(i)
    if not loot:
        raise ValueError('Item not found.')
    if 'upgrade' in o:
        n = _int(o['upgrade'], 0, UPG.max_level(loot))
        lv = pr.d.setdefault('upgrade_level', {})
        if n:
            lv[i] = n
        else:
            lv.pop(i, None)
    if 'level' in o and PETM.has_levels(loot):
        n = _int(o['level'], 1, 4)
        lv = pr.d.setdefault('item_level', {})
        if n > 1:
            lv[i] = n
        else:
            lv.pop(i, None)
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_ammo(pr, m, o):
    c = pr.d.setdefault('ammunition', {})
    for loot, n in (o.get('counts') or {}).items():
        if not str(loot).startswith('ammunition_') or loot in PA.MENU_ONLY:
            raise ValueError('Unknown item: %s', loot)
        c[loot] = _int(n, 0, 10 ** 12)
        pr.item_id(loot)                              # the client's counter id (a new ammo type)
    pr.dirty = True


def op_ore(pr, m, o):
    cur = {mm['oreType']['typeValue']: mm['count'] for mm in pr.d.get('ores', [])}
    for t, n in (o.get('counts') or {}).items():
        cur[int(t)] = _int(n, 0, 10 ** 9)
    pr.d['ores'] = [{'_': 'OreCountModule', 'oreType': {'_': 'OreTypeModule', 'typeValue': t}, 'count': n}
                        for t, n in sorted(cur.items()) if n > 0]
    pr.sync_cargo()
    pr.dirty = True


def op_resource(pr, m, o):
    d = pr.d.setdefault('other_items', {})
    for loot, n in (o.get('counts') or {}).items():
        if not str(loot).startswith('resource_'):
            raise ValueError('Unknown item: %s', loot)
        n = _int(n, 0, 10 ** 12)
        if n:
            d[loot] = n
        else:
            d.pop(loot, None)
    pr.dirty = True


def op_booster(pr, m, o):
    """Booster duration (seconds): stored like a booster dropped by an alien (stops while offline); 0 removes it."""
    import booster as BOOSTER
    b = pr.d.setdefault('boosters', {})
    for loot, sec in (o.get('durations') or {}).items():
        if not BOOSTER.is_booster(loot):
            raise ValueError('Unknown item: %s', loot)
        sec = _int(sec, 0, 10 ** 8)
        b.pop(loot, None)                               # an alias written as is by an older panel goes too
        # an alias (a booster the client does not know: MAX-BP01, PCOMB ...) is stored as its equivalents, as booster.add does: the game's
        # booster code knows only real kinds
        for kind in [x for x, _h in BOOSTER.ALIAS[loot]] if loot in BOOSTER.ALIAS else [loot]:
            if sec:
                b[kind] = {'end_time': 0, 'remaining': float(sec)}
            else:
                b.pop(kind, None)
    m.apply_stats()
    pr.dirty = True


def op_pet(pr, m, o):
    import pet as PETM
    if o.get('give') and not m.pet.owned:
        m.grant_pet(str(o.get('name') or ''))
    d = pr.d.get('pet')
    if not d:
        raise ValueError('This save has no P.E.T.')
    if 'name' in o and str(o['name']).strip():
        d['name'] = str(o['name']).strip()[:24]
    if 'level' in o:
        d['level'] = _int(o['level'], 0, len(PETM.PET['levels']) - 1)
        d['ep'] = PETM.PET['levels'][d['level']]['ep']
    if 'ep' in o:                                     # exact EP: the level follows from it, as in pet.gain_xp
        d['ep'] = _int(o['ep'], 0, 2 ** 62)
        d['level'] = max(i for i, row in enumerate(PETM.PET['levels']) if row['ep'] <= d['ep'])
    if 'fuel' in o:
        d['fuel'] = _int(o['fuel'], 0, PETM.PET['max_fuel'])
    for y, n in (o.get('slot') or {}).items():
        if y in PETM.PET['max_slots']:                # HEAT slots too
            d.setdefault('slot', {})[y] = _int(n, 0, PETM.PET['max_slots'][y])
    if o.get('repair'):
        d['destroyed'] = False
        d['hp'] = m.pet.hp_max()
    pr.dirty = True


def op_skills(pr, m, o):
    """Pilot sheet: skill levels {id: level}, unspent pilot points, log disks, resets done. The tree's rules stay the game's (prerequisites,
    the cap of pilot points), only the credits and the Seprom are not charged. A raised level spends an unspent pilot point first; the
    missing ones are given as if converted from log disks (state 'converted' follows, so the next point's price and the cap stay right).
    A lowered level gives its point back and takes the skills that no longer meet their prerequisites down to 0."""
    import skill_tree as SKILL
    st, cap = SKILL.state(pr), skill_cap(pr)
    if 'levels' in o:
        used, lv = SKILL.spent(pr), st['level']
        target = {}
        for sid, n in (o['levels'] or {}).items():
            if sid not in SKILL.SKILLS:
                raise ValueError('Unknown item: %s', str(sid))
            target[sid] = lv[sid] = _int(n, 0, len(SKILL.SKILLS[sid]['values']))
        closed = [None]
        dropped = []
        while closed:                                 # a closed skill can close the ones that need it
            closed = [sid for sid, n in lv.items() if n and sid in SKILL.SKILLS and not SKILL.requirements_met(pr, sid)]
            if any(sid in target for sid in closed):
                raise ValueError('This skill needs points in other skills first.')
            for sid in closed:
                lv[sid] = 0
            dropped += closed
        st['level'] = {sid: n for sid, n in lv.items() if n}
        free = st['points'] + used - SKILL.spent(pr)
        if free < 0:
            if st['converted'] - free > cap:
                raise ValueError('Not enough pilot points: this save can have at most %s.', str(cap))
            st['converted'] -= free
        st['points'] = max(0, free)
        if dropped:
            NOTES.append({'kind': 'skills', 'dropped': dropped})
    if 'points' in o:
        n = _int(o['points'], 0, st['points'] + max(0, cap - st['converted']))
        st['converted'] = max(0, st['converted'] + n - st['points'])
        st['points'] = n
    if 'log_disks' in o:
        m.gates.d['log_disk'] = _int(o['log_disks'], 0, 10 ** 9)
    if 'resets' in o:
        st['resets'] = _int(o['resets'], 0, len(SKILL.Y['resets']))
    m.apply_stats()                                   # Ship Hull, Shield Engineering ...
    pr.dirty = True


def op_rng(pr, m, o):
    """Record of an item with random attributes: attributes [[name, value]] (from the pool, without repeats; fraction in a module, percent in the others), the module's
    ships, the QFC's linked ship and level, the reroll uses, the cannon's star. If there is no record it is first drawn as in the game."""
    import ship_module as GM
    import particle as PC
    i = str(int(o.get('item') or 0))
    loot = pr.d['items'].get(i)
    t = loot and rng_kind(loot)
    if not t:
        raise ValueError('This item has no random attributes to edit.')
    pool = rng_pool(loot)
    if t == 'module':
        rec = GM.state(pr, i)
    elif t == 'pc':
        rec = PC.ensure(pr, i)
    else:
        rec = pr.d.setdefault('qfc', {}).setdefault(i, {'ship': pr.ship()['lootId'], 'level': 1, 'attributes': []})
    if 'attribute' in o:
        ns = [[str(a), v] for a, v in o['attribute'] or []]
        names = [a for a, _v in ns]
        if not ns or len(ns) > pool['max_attributes'] or len(set(names)) != len(names) or any(a not in pool['attribute'] for a in names):
            raise ValueError('Invalid attributes: they must come from the pool, without repeats, and at most %s.', str(pool['max_attributes']))
        try:
            vals = [max(0.0, min(1.0 if pool['unit'] == 'fraction' else 1000.0, float(v))) for _a, v in ns]
        except (TypeError, ValueError):
            raise ValueError('A number was expected: %s', str([v for _a, v in ns]))
        rec['attributes' if t == 'qfc' else 'attribute'] = [[a, round(v, 4)] for a, v in zip(names, vals)]
    if 'ships' in o and t == 'module':
        gs = sorted({str(g) for g in o['ships'] or []})
        if not gs or any(g not in GM.all_ships() for g in gs):
            raise ValueError('Choose a ship.')
        rec['ships'] = gs
    if 'ship' in o and t == 'qfc':
        if str(o['ship']) not in GM.all_ships():
            raise ValueError('Choose a ship.')
        rec['ship'] = str(o['ship'])
    if 'level' in o and t == 'qfc':
        rec['level'] = _int(o['level'], 1, pool['max_level'])
    if 'right' in o and pool.get('right') is not None and t != 'qfc':
        rec['right'] = _int(o['right'], 0, pool['right'])
    if 'star' in o and pool.get('star'):
        rec['star'] = _int(o['star'], 0, pool['star'])
    pr.sync_equipment()
    m.apply_stats()
    pr.dirty = True


def op_cpu_charges(pr, m, o):
    """Remaining uses of a CPU that works with uses (extra_uses; per lootId, refilled in the game)."""
    import shop as SHP
    loot = str(o.get('lootId') or '')
    if 'right' not in SHP.EX.X.get(loot, {}):
        raise ValueError('Unknown item: %s', loot)
    pr.d.setdefault('extra_uses', {})[loot] = _int(o.get('right'), 0, 10 ** 6)
    pr.dirty = True


def op_repair(pr, m, o):
    g = pr.d['ship']
    g['hitPoints'], g['shield'] = g.get('hitMax', g.get('hitPoints', 1)), g.get('shieldMax', g.get('shield', 0))
    g['nanoHull'] = 0
    pr.dirty = True


def op_home_base(pr, m, o):
    home_base(pr)


def op_reset(pr, m, o):
    PA.reset_d(pr.d, [x for x in o.get('sections') or [] if x])
    pr.dirty = True


def _title(key):
    import stealable_titles as ST
    if key not in ST.TITLES:
        raise ValueError('Unknown title: %s', str(key))
    return key


def op_title(pr, m, o):
    """The title over the ship ('' none): one of the pilot's own, like the pilot page's title picker (achievement.request)."""
    import achievement as ACV
    import stealable_titles as ST
    st, key = ACV.state(pr), o.get('title') or ''
    if key and key not in st['titles'] + [ST.KEYS[t] for t in _held(pr.d)]:
        raise ValueError(_("The pilot doesn't have this title."))
    st['title'] = ACV.title_id(key) if key else -1
    pr.dirty = True


def op_titles(pr, m, o):
    """Permanent titles: give, remove (keys of data/titles.json; the transferable ones are op_hold_title's)."""
    import achievement as ACV
    import stealable_titles as ST
    st = ACV.state(pr)
    for key in o.get('give') or []:
        if _title(key) in ST.IDS:
            raise ValueError('Unknown title: %s', key)
        if key not in st['titles']:
            st['titles'].append(key)
    for key in o.get('remove') or []:
        if key in st['titles']:
            st['titles'].remove(key)
            if st['title'] == ACV.title_id(key):
                st['title'] = -1
    pr.dirty = True


def op_hold_title(pr, m, o):
    """A transferable title: the pilot takes it from whoever has it (as with a kill: it is put on, its first 48 h are free), or it goes
    to a random alien."""
    import achievement as ACV
    import stealable_titles as ST
    tid = ST.IDS.get(o.get('title'))
    if tid is None:
        raise ValueError('Unknown title: %s', str(o.get('title')))
    held = _held(pr.d)
    if bool(o.get('hold')) == (tid in held):
        return
    d = pr.d.setdefault(ST.FIELD, {})
    d[str(tid)] = ST.on_player(pr, True, pr.d.get('position', {}).get('mapId')) if o.get('hold') else ST.on_alien()
    ST.wear(ACV.state(pr), _held(pr.d))
    pr.dirty = True


def op_keybinds(pr, m, o):
    import saves as SAV
    pr.d['key_bindings'] = SAV.default_key_bindings()
    pr.dirty = True


OPS = {'pilot': op_pilot, 'give': op_give, 'carry': op_move, 'delete': op_delete, 'active_ship': op_active_ship, 'config': op_config,
            'design': op_design, 'favorite': op_favorite, 'clean_up': op_clear, 'import_action': op_import, 'delete_ship': op_delete_ship, 'drone': op_drone,
            'drone_delete': op_delete_drone, 'item_level': op_item_level, 'ammunition': op_ammo, 'ore': op_ore, 'source': op_resource,
            'booster': op_booster, 'pet': op_pet, 'skills': op_skills, 'repair': op_repair, 'home_base': op_home_base, 'keybinds': op_keybinds, 'reset': op_reset,
            'rng': op_rng, 'cpu_charges': op_cpu_charges, 'duplicate': op_duplicate, 'match': op_match, 'copy_config': op_copy_config,
            'equip_many': op_equip_many, 'unequip_many': op_unequip_many, 'remove': op_remove, 'remove_cbs': op_remove_cbs, 'reset_cbs': op_reset_cbs, 'replace': op_replace, 'level_many': op_level_many,
            'level_count': op_level_count,
            'title': op_title, 'titles': op_titles, 'hold_title': op_hold_title,
            'duplicate_many': op_duplicate_many, 'trim': op_trim, 'design_all': op_design_all, 'fill_drones': op_fill_drones}


def apply(path, ops, original=None):
    del NOTES[:]                         # only this call's notes
    pr, m = open_save(path)
    for o in ops:
        fn = OPS.get(o.get('operation'))
        if not fn:
            raise ValueError('Unknown operation: %s', str(o.get('operation')))
        fn(pr, m, o)
    pr.sync_equipment()
    pr.save(force=True)
    return dict(appearance(*open_save(path), original=_read(original)), notes=list(NOTES))


def _read(path):
    if not path:
        return None
    with open(path, encoding='utf8') as fh:
        return json.load(fh)


def main(argv):
    if argv[:1] == ['read'] and len(argv) in (2, 3):
        return appearance(*open_save(argv[1]), original=_read(argv[2] if len(argv) > 2 else None))
    if argv[:1] == ['apply'] and len(argv) in (3, 4):
        return apply(argv[1], json.loads(argv[2]), argv[3] if len(argv) > 3 else None)
    if argv[:1] == ['catalog'] and len(argv) == 1:
        return catalog()
    if argv[:1] == ['info'] and len(argv) == 1:
        return info()
    raise ValueError('usage: save_editor.py read <path> [original] | apply <path> <json> [original] | catalog')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:
        out = main(sys.argv[1:])
        print(json.dumps(dict(out, ok=True), ensure_ascii=False))
    except Exception as e:
        template = e.args[0] if isinstance(e, ValueError) and e.args and isinstance(e.args[0], str) else None
        msg = (template % e.args[1:] if len(e.args) > 1 else template) if template else str(e)
        print(json.dumps({'ok': False, 'error': '%s: %s' % (type(e).__name__, msg), 'template': template, 'arg': [str(a) for a in e.args[1:]]},
                         ensure_ascii=False))
