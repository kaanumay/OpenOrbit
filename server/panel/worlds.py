"""The World Editor's store and sections (panel.py's /api/dunya... endpoints; user request 2026-10-28, belgeler/DUNYA_EDITORU.md).

World: a layer of changes placed on top of the standard game data (server/data), save/worlds/<id>.json:
  {version, name, description, cover, created, update, patches: {file: {JSON Pointer: full value | {"$delete": true}}}}
The server applies it with game_data.py (OO_WORLD). The standard world ("standard") is read-only: changes made on it are written to the draft
(save/worlds/_draft.json), "Save as new world" turns the draft into a world.
Only allowed paths are written (PATHS); values are cleaned by type (so the game server does not open with corrupt data).
Sections (the editor's views): standard value + the world's + a changed marker; map, quest and shop details are separate.
"""
import base64, copy, datetime, hashlib, json, os, re, threading, time, zlib

import paths as PTH
import save_migration as SM
import game_data as DATA
from lang import t as _

STANDARD = 'standard'
COVERS = ('standard', 'nebula', 'crimson', 'ice', 'mining', 'crystal', 'toxic', 'void')
VERSION = 1
NAME_LENGTH, DESCRIPTION_LENGTH = 40, 240
NEW_QUEST = 900000              # new quests' ids start here (the game's quests < 900000; root state and condition ids are in a separate range)
NEW_ALIEN = 'custom_'            # key of new alien types (custom_1, custom_2 ...)
COUNT_MAX = 300                # most of one type on a map
# section -> list of (file, path prefix): change count and "revert section to standard"
SECTIONS = {
    'maps': [('npc.json', '/maps/'), ('map_layout.json', '/maps/'), ('custom_maps.json', '/maps/'), ('items.json', '/ores/')],
    'alien_spawns': [('npc.json', '/types/')],
    'quests': [('quests.json', '/quests/'), ('quest_extras.json', '/quests/')],
    'shop': [('shop', '/products/')],
    'auction': [('social.json', '/auction/')],
    'boxes': [('npc.json', '/bonus_box'), ('boxes.json', '/boxes/'), ('boxes.json', '/open_sec')],
    'gates': [('gates.json', '/gates/'), ('event_gates.json', '/gates/')],
    'events': [('events.json', '/events/'), ('dd_events.json', '/tickets/'), ('dd_events.json', '/shop/'), ('dd_events.json', '/hitac_boxes'),
               ('dd_events.json', '/spaceball_coins'), ('dd_events.json', '/spaceball_box'), ('dd_events.json', '/owned_ship_uridium'),
               ('extra_events.json', '/spaceball/')],
    'reactors': [('reactors.json', '/')],
    'upgrades': [('upgrade_levels.json', '/')],
    'economy': [('levels.json', '/levels'), ('ranks.json', '/'), ('skills.json', '/log_disk')],
    'weapons': [('items.json', '/laser_ammo/'), ('items.json', '/rockets/'), ('npc.json', '/combat/rocket_cooldown_ms'),
                ('npc.json', '/combat/laser_interval_sec'), ('items.json', '/combat_items/launcher_ammo/'), ('items.json', '/combat_items/launcher/refill_sec'),
                ('items.json', '/lab/bonuses/'), ('items.json', '/shield_generators/'), ('items.json', '/speed_generators/')],
    'ships': [('items.json', '/ships/'), ('items.json', '/pet/start_slots'), ('items.json', '/pet/max_slots'), ('items.json', '/drones/'),
              ('items.json', '/max_drones'), ('items.json', '/formations/'), ('items.json', '/pet/protocols/'), ('items.json', '/cannon_same_type')],
    'cooldowns': [('items.json', '/pet/gears/'), ('items.json', '/technology/items/'), ('items.json', '/combat_items/'),
                  ('ship_abilities.json', '/skills/')],
    'assembly': [('recipes.json', '/recipes/')],
    'designs': [('items.json', '/designs/'), ('items.json', '/drone_designs/'), ('items.json', '/pet/design_bonus/')],
}
PATHS = [(d, re.compile(r)) for d, r in (
    # map keys are map ids: map_layout.py and world.py read them with int() (a world code with "/maps/x" broke the server's import)
    ('npc.json', r'^/types/[^/]+$'), ('npc.json', r'^/maps/\d+/(npc|bonus_boxes)$'), ('npc.json', r'^/maps/\d+$'), ('custom_maps.json', r'^/maps/\d+$'), ('map_layout.json', r'^/maps/\d+$'),
    ('quests.json', r'^/quests/\d+$'), ('quest_extras.json', r'^/quests/\d+$'), ('shop', r'^/products/[^/]+$'),
    ('social.json', r'^/auction/lots$'), ('npc.json', r'^/bonus_(boxes|box_4x)$'), ('boxes.json', r'^/boxes/[^/]+$'), ('boxes.json', r'^/open_sec$'),
    ('gates.json', r'^/gates/[^/]+$'), ('event_gates.json', r'^/gates/[^/]+$'), ('events.json', r'^/events/[^/]+$'),
    ('dd_events.json', r'^/tickets/(BlueTicket|GreenTicket|RedTicket|YellowTicket)$'), ('dd_events.json', r'^/shop/products$'),
    ('dd_events.json', r'^/(hitac_boxes|spaceball_coins|spaceball_box|owned_ship_uridium)$'),
    ('extra_events.json', r'^/spaceball/(company_bonus|bonus_hours|prizes|box_life_sec)$'),
    ('reactors.json', r'^/types/(xeno|sep|osm)$'), ('reactors.json', r'^/levels$'), ('reactors.json', r'^/gems/(gem_xi|gem_ac|gem_acc|gem_ac_plus)$'),
    ('reactors.json', r'^/research/[a-z_]+$'), ('reactors.json', r'^/(slots|allowed_maps|place|collect_cooldown_sec|npc|bots|log_max)$'),
    ('upgrade_levels.json', r'^/max_level$'), ('upgrade_levels.json', r'^/classes/upgrade_[a-z0-9-]+$'),
    ('levels.json', r'^/levels$'), ('ranks.json', r'^/(formula|thresholds)$'), ('items.json', r'^/ores/maps/[^/]+$'), ('items.json', r'^/ores/respawn_sec$'),
    ('items.json', r'^/laser_ammo/[^/]+/(multiplier|pvp_multiplier|shield_multiplier|interval_sec|npc_hp_leech)$'),
    ('items.json', r'^/rockets/[^/]+/(damage|pvp_damage|cooldown_sec)$'), ('npc.json', r'^/combat/(rocket_cooldown_ms|laser_interval_sec)$'),
    ('items.json', r'^/ships/[^/]+/(laser|generators|extra|upgrades|cannon|cannonShield|drive|lens)$'), ('items.json', r'^/cannon_same_type$'), ('items.json', r'^/pet/(start_slots|max_slots)/(lasers|generators|gears|protocols|heat)$'),
    ('items.json', r'^/drones/[^/]+/(slot|design_slots|visual_slots)$'), ('items.json', r'^/max_drones$'), ('skills.json', r'^/log_disk$'),
    ('items.json', r'^/combat_items/launcher_ammo/[^/]+/(damage|pvp_damage|shield_drain)$'), ('items.json', r'^/combat_items/launcher/refill_sec$'),
    ('items.json', r'^/pet/gears/[^/]+/(cooldown_sec|duration_sec)$'), ('items.json', r'^/technology/items/[^/]+/(cooldown_sec|duration_sec)$'),
    ('items.json', r'^/combat_items/[^/]+/(cooldown_sec|duration_sec)$'), ('items.json', r'^/combat_items/(mines|alien_cpu)/[^/]+/(cooldown_sec|duration_sec)$'),
    ('ship_abilities.json', r'^/skills/[^/]+/(cooldown_sec|duration_sec)$'), ('items.json', r'^/lab/bonuses/[0-3]/\d+$'),
    ('items.json', r'^/formations/drone_formation_[^/]+$'), ('items.json', r'^/shield_generators/[^/]+/(shield|absorb|regeneration|hp_bonus|hp_bonus_level)$'),
    ('items.json', r'^/speed_generators/[^/]+/speed$'),
    ('items.json', r'^/pet/protocols/[^/]+/[a-z_]+$'), ('items.json', r'^/pet/gears/[^/]+/(range|damage|damage_per_sec)$'),
    ('recipes.json', r'^/recipes/recipe_[^/]+$'),
    ('items.json', r'^/designs/ship_[^/]+$'), ('items.json', r'^/drone_designs/drone_designs_[^/]+$'),
    ('items.json', r'^/pet/design_bonus/pet_designs_[^/]+$'))]
# Designs section (user request 2026-11-22): the bonuses of ship, drone and P.E.T. designs, as fractions (0.05 = +5%). The keys the server's
# bonus sum (player_profile.mods) understands; drone_laser only on drone designs (the drones' own lasers)
DESIGN_STATS = ('laser', 'rocket', 'npc', 'npc_laser', 'pvp_laser', 'shield', 'hp', 'speed', 'absorb', 'evasion', 'hit', 'shield_penetration',
                'rocket_cooldown', 'launcher_cooldown', 'mine_cooldown', 'cooldown', 'ep', 'honor')
DRONE_DESIGN_STATS = DESIGN_STATS + ('drone_laser',)
DESIGN_BONUS_LIMIT = (-1.0, 10.0)
DESIGN_BONUS_ROWS = 12
# Assembly section (user request 2026-11-22): a recipe's materials / result / time / limits; the client knows only its own recipe ids, so a
# recipe is "added" by putting one of the game's other recipes into the window (shown) and "removed" by deleting it from the world
RECIPE_USAGE = ('ALWAYS_USABLE', 'USABLE_ONCE', 'USABLE_ONCE_PER_SCHEDULE', 'USABLE_LIMIT_PER_SCHEDULE')
RECIPE_MAX_ROWS = 10                     # the most materials of one recipe (the game's largest has 10; the window has no room for more)
RECIPE_MAX_RESULTS = 4
RECIPE_MAX_SEC = 30 * 86400
RECIPE_HIDDEN = {'resource_collectable_flower-token'}         # assembly.NO_SOURCE: a recipe asking for it is not shown
RECIPE_UNLOCK = {'recipe_blueprint-spartan': 'Kronos gate completed'}   # assembly.UNLOCK (the Immunizer CPU one is always open)
RECIPE_FILE = os.path.join('BepInEx', 'openorbit', 'assembly_recipes.json')
JACKPOT_LOOT = 'currency_jackpot'        # the euro jackpot as a reward, in euro cents (shop.JACKPOT_LOOT)
GEAR_STATS = ('range', 'damage', 'damage_per_sec')       # cooldowns section, P.E.T. gears: range (distance units) and damage, besides the cooldowns
SHIELD_STATS = {'shield': (0, 10_000_000), 'absorb': (0, 1), 'regeneration': (0, 1),     # shield generator: shield points, absorption and regeneration ratios,
                'hp_bonus': (0, 1),                                                     # UGS-HP01's share of the ship's maximum HP per fitted one
                'hp_bonus_level': (0, 1)}                                               # and that share's growth per upgrade level (+0.1%)
SPEED_LIMIT = (0, 1000)      # speed generator (user request 2026-12-06): speed points one fitted generator adds to the ship (G3N-7900: 10)
# drone formation stats the game understands (player_profile.mods, world.py; items.json _formation_keys): ratios (0.2 = +20%), shield_refill_max is shield points
FORMATION_STATS = ('laser', 'rocket', 'npc', 'npc_laser', 'pvp_laser', 'shield', 'hp', 'speed', 'absorb', 'evasion', 'shield_penetration',
                   'shield_refill_sec', 'shield_refill_max', 'shield_decay_sec', 'rocket_cooldown', 'launcher_cooldown', 'mine_lance', 'ep', 'honor')
LAB_PARTS = ('laser', 'rocket', 'speed', 'shield')      # items.json lab.bonuses part ids 0..3
LAB_BONUS_MAX = 10.0                                   # the most refinery bonus: 1000%
# ships section: the limits of the slot counts (the client's hangar draws the grid from them; above these it does not fit)
SLOT_LIMITS = {'laser': (0, 30), 'generators': (0, 30), 'extra': (0, 10), 'pet': (0, 30), 'drone': (1, 4), 'max_drones': (1, 8),
               'upgrades': (0, 10), 'cannon': (0, 10), 'cannonShield': (0, 20), 'drive': (0, 20), 'lens': (0, 20), 'cannon_same_type': (0, 10)}
# weapons section: the limits of the edited values (laser ammo multiplier and own cooldown, rocket damage, rocket cooldown)
WEAPON_LIMITS = {'multiplier': (0, 100), 'pvp_multiplier': (0, 100), 'shield_multiplier': (0, 100), 'interval_sec': (0.1, 600), 'npc_hp_leech': (0, 1),
                 'damage': (0, 10_000_000), 'pvp_damage': (0, 10_000_000), 'cooldown_sec': (0, 3600)}
GATE_REWARD = ('ep', 'honor', 'uridium', 'xenomit', 'log_disk', 'voucher')           # the edited numbers of a gate reward
GATE_ALIEN = ('count', 'hp', 'shield', 'damage', 'speed')                       # the edited values of a wave alien
PACKAGE = 'package'                                                             # loot.PACKAGE: a row with several items in a box reward
NPC_NUMBERS = ('hp', 'shield', 'damage', 'speed')
# the most an alien can have, from the client's fields: hit points are a 64-bit long (AttackHitCommand.victimHitpoints,
# ShipSelectionCommand.hitpointsMax); the shield's fields are 32-bit ints, but a bigger shield goes scaled to them (the bars keep their
# ratio; server/fit32.py, 2026-11-28: it stopped at 2,147,483,647 before); the panel's number boxes are JavaScript numbers, exact up to
# 2^53 - 1. It used to stop at 50,000,000, below the game's own aliens (Plutus Beacon 2,000,000,000 HP; 330, 225, ex_128,
# spaceball, Hitac 60-135 million; Demaner freighter 180,000,000 shield): saving one in the editor cut it down (user report 2026-11-23)
HP_MAX = SHIELD_MAX = 2 ** 53 - 1
NPC_MAX = {'hp': HP_MAX, 'shield': SHIELD_MAX, 'damage': 1_000_000, 'speed': 2000}
# the most of an amount the server keeps for the player (rewards, prices, item counts, quest targets ...; user request 2026-11-28 "везде убери
# макс лимит в 2.14 лярда"): Python integers have no limit, the profile and the 64-bit client fields (credits, uridium, EP, honor, item
# amounts, OreCountModule.count, QuestConditionModule.targetValue, AuctionDataCommand.price) carry it exactly up to 2^53. Was 10^9 / 10^10 here.
BIG = 10 ** 15
REWARD = ('ep', 'honor', 'credits', 'uridium')
# quest condition types (quest.py, quest_tracker.py): what the editor understands -> the meaning of the match
CONDITION = {6: 'npc', 27: 'npc', 34: 'map', 67: 'item', 51: 'none', 55: 'none', 52: 'ore', 28: 'none', 53: 'none', 62: 'none',
         35: 'none', 42: 'none', 2: 'duration', 3: 'duration', 63: 'duration', 13: 'none', 12: 'none', 7: 'none', 9: 'none', 80: 'gate'}
SUB_MAP = 77
QUEST_TEMPLATES = {          # a new quest's goal type -> (condition type, display, match)
    'hunt': (6, 6), 'collect': (67, 67), 'exploring': (34, 34), 'sell': (52, 52), 'box': (55, 55), 'cargo': (51, 51),
}
_LOCK = threading.Lock()


class WorldError(ValueError):
    """Error shown to the user (panel.py returns 400)."""


def folder():
    return os.path.join(PTH.SAVE, 'worlds')


def _route(did):
    if did == STANDARD:
        return os.path.join(folder(), '_draft.json')
    if not isinstance(did, str) or not re.fullmatch(r'[a-z0-9_]{1,40}', did):
        raise WorldError(_('World not found.'))
    return os.path.join(folder(), did + '.json')


def _read_file(p):
    try:
        with open(p, encoding='utf8') as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _write_file(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())                      # a power cut right after the rename must not leave an empty world
    for k in range(6):                             # Windows: the game server reading the world (watch_world) blocks the rename for a moment
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if k == 5:
                raise
            time.sleep(0.1 * (k + 1))


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def var(did):
    return did == STANDARD or (isinstance(did, str) and re.fullmatch(r'[a-z0-9_]{1,40}', did) and os.path.isfile(_route(did)))


def read(did):
    """The world (standard: with the draft's patches). DunyaHatasi if missing."""
    if did == STANDARD:
        d = _read_file(_route(did)) or {}
        return {'id': STANDARD, 'name': _('Standard world'), 'description': _("The game's own content. It can't be edited: save your changes as a new world."),
                'cover': 'standard', 'standard': True, 'patches': d.get('patches') or {}}
    d = _read_file(_route(did))
    if d is None:
        raise WorldError(_('World not found.'))
    d.setdefault('patches', {})
    d['id'] = did
    return d


def _save(did, d):
    d = {k: v for k, v in d.items() if k not in ('id', 'standard')}
    if did != STANDARD:
        d['update'] = _now()
    d['version'] = VERSION
    _write_file(_route(did), d)


def file_path(did):
    """The world file to give the server (OO_WORLD); None for the standard or a non-existent world."""
    return _route(did) if did and did != STANDARD and var(did) else None


def counts(patches):
    """Number of changes per section."""
    out = {b: 0 for b in SECTIONS}
    for file, patch_count in (patches or {}).items():
        for y in patch_count or {}:
            b = section_of(file, y)
            if b:
                out[b] += 1
    return out


def section_of(file, route):
    return next((b for b, ps in SECTIONS.items() for d, p in ps if d == file and route.startswith(p)), None)


def summary(did, users=None):
    d = read(did)
    n = counts(d['patches'])
    return {'id': did, 'name': d.get('name') or did, 'description': d.get('description', ''), 'cover': d.get('cover') if d.get('cover') in COVERS else 'nebula',
            'standard': did == STANDARD, 'created': d.get('created'), 'update': d.get('update'),
            'changes': sum(n.values()), 'sections': n, 'users': (users or {}).get(did, [])}


def entries(users=None):
    """The standard world first, then custom worlds (most recently updated first)."""
    out = []
    if os.path.isdir(folder()):
        for f in os.listdir(folder()):
            did = f[:-5] if f.endswith('.json') else None
            if did and not did.startswith('_') and re.fullmatch(r'[a-z0-9_]{1,40}', did):
                try:
                    out.append(summary(did, users))
                except WorldError:
                    pass
    out.sort(key=lambda w: w['update'] or '', reverse=True)
    return [summary(STANDARD, users)] + out


def _clean_name(name):
    name = ' '.join(str(name or '').split())[:NAME_LENGTH]
    if not name:
        raise WorldError(_('Give the world a name.'))
    return name


def _new_id(name):
    tr = str.maketrans('çğıöşüâîûÇĞİÖŞÜ', 'cgiosuaiuCGIOSU')
    k = re.sub(r'[^a-z0-9]+', '_', name.translate(tr).lower()).strip('_')[:30] or 'world'
    if k == STANDARD:
        k = 'world'
    did, n = k, 2
    while os.path.exists(_route(did)):
        did, n = '%s_%d' % (k, n), n + 1
    return did


def create(name, description='', cover='nebula', source=None, from_draft=False):
    """New world: empty (standard), a copy of the source world, or from the standard world's draft (the draft is deleted afterwards)."""
    with _LOCK:
        name = _clean_name(name)
        patches = {}
        if from_draft:
            patches = read(STANDARD)['patches']
        elif source and source != STANDARD:
            patches = copy.deepcopy(read(source)['patches'])
        did = _new_id(name)
        _save(did, {'name': name, 'description': str(description or '')[:DESCRIPTION_LENGTH], 'cover': cover if cover in COVERS[1:] else 'nebula',
                      'created': _now(), 'patches': patches})
        if from_draft:
            discard_draft()
        return did


def update(did, name=None, description=None, cover=None):
    if did == STANDARD:
        raise WorldError(_("The standard world can't be changed."))
    with _LOCK:
        d = read(did)
        if name is not None:
            d['name'] = _clean_name(name)
        if description is not None:
            d['description'] = str(description)[:DESCRIPTION_LENGTH]
        if cover is not None and cover in COVERS[1:]:
            d['cover'] = cover
        _save(did, d)


def remove(did):
    if did == STANDARD:
        raise WorldError(_("The standard world can't be deleted."))
    p = _route(did)
    if not os.path.isfile(p):
        raise WorldError(_('World not found.'))
    os.makedirs(os.path.join(folder(), '_trash'), exist_ok=True)
    os.replace(p, os.path.join(folder(), '_trash', '%s_%s.json' % (did, datetime.datetime.now().strftime('%Y%m%d%H%M%S'))))


def duplicate(did, name=None):
    d = read(did)
    return create(name or _('{0} (copy)').format(d.get('name') or did)[:NAME_LENGTH], d.get('description', ''), d.get('cover', 'nebula'),
                   source=did if did != STANDARD else None, from_draft=False) if did != STANDARD else \
        create(name or _('New world'), '', 'nebula')


CODE_PREFIX = 'OODUNYA1:'


def data_signature(files):
    """Summary of the standard data files (which game data a shared world was prepared with): {file: first 12 of the sha1}."""
    out = {}
    for f in files:
        p = os.path.join(DATA.DATA, f)
        if f not in DATA.VIRTUAL and os.path.isfile(p):
            with open(p, 'rb') as fh:
                out[f] = hashlib.sha1(fh.read()).hexdigest()[:12]
    return out


def export(did):
    """The world to share: name, description, cover, patches; the data it was prepared with (data_signature) and section counts (warning on import)."""
    d = read(did)
    return {'openorbit_world': VERSION, 'name': d.get('name'), 'description': d.get('description', ''), 'cover': d.get('cover', 'nebula'),
            'date': _now(), 'data': data_signature(d['patches']), 'sections': counts(d['patches']), 'patches': d['patches']}


def code(did):
    """Share code: OODUNYA1: + base64(zlib(world)); pasted to Discord or chat."""
    raw_ = json.dumps(export(did), ensure_ascii=False, separators=(',', ':')).encode('utf8')
    return CODE_PREFIX + base64.urlsafe_b64encode(zlib.compress(raw_, 9)).decode('ascii')


def from_code(text):
    text = ''.join(str(text or '').split())
    if not text.startswith(CODE_PREFIX):
        raise WorldError(_('This is not an OpenOrbit world code.'))
    try:
        return json.loads(zlib.decompress(base64.urlsafe_b64decode(text[len(CODE_PREFIX):] + '=' * (-len(text) % 4))).decode('utf8'))
    except (ValueError, zlib.error):
        raise WorldError(_('The world code is corrupt or was copied incompletely.'))


def import_(data):
    """Adds the shared world as a new world -> (id, report). Disallowed paths are skipped, every value passes through the editor's filter
    (corrupt ones are skipped); the report says if the world was prepared with other game data."""
    if isinstance(data, dict):
        data = SM.migrate_world(data)                 # a world shared in an old version: data file names and paths to the new names
    if not isinstance(data, dict) or 'patches' not in data or not isinstance(data['patches'], dict):
        raise WorldError(_('This file is not an OpenOrbit world.'))
    if int(data.get('openorbit_world') or 1) > VERSION:
        raise WorldError(_('This world was prepared with a newer version of the panel: update the panel first.'))
    cleared, skipped = {}, 0
    for file, patch_count in data['patches'].items():
        for y, v in (patch_count or {}).items() if isinstance(patch_count, dict) else ():
            if allowed(file, y):
                cleared.setdefault(file, {})[y] = v
            else:
                skipped += 1
    did = create(data.get('name') or _('Imported world'), data.get('description', ''), data.get('cover', 'nebula'))
    issues = []
    with _LOCK:
        d = read(did)
        d['patches'] = cleared
        _save(did, d)                          # as they are first, so the filter sees the world's own types (ozel_*)
        order = sorted(((f, y) for f, patch_count in cleared.items() for y in patch_count), key=lambda x: (x[0] != 'npc.json' or not x[1].startswith('/types/'), x))
        for f, y in order:
            try:
                cleared[f][y] = clean_up(did, f, y, cleared[f][y])
            except (WorldError, KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError) as e:
                del cleared[f][y]
                issues.append('%s %s: %s' % (f, y, e))
        d['patches'] = {f: patch_count for f, patch_count in cleared.items() if patch_count}
        _prune_spawns(d)                       # rows of a new alien that was skipped above
        _save(did, d)
    now = data_signature(data.get('data') or {})
    differs = sorted(f for f, h in (data.get('data') or {}).items() if now.get(f) != h)
    return did, {'changes': sum(len(v) for v in d['patches'].values()), 'skipped': skipped + len(issues), 'issues': issues[:12],
                 'data_differs': differs, 'date': data.get('date')}


def discard_draft():
    p = _route(STANDARD)
    if os.path.isfile(p):
        os.remove(p)


# ------------------------------------------------------------------ yamalar
def allowed(file, route):
    return any(d == file and r.match(route) for d, r in PATHS)


def patch(did, file, route, value):
    """A change to the world (to the draft on standard): a full value. If equal to the standard value the patch is removed."""
    if not allowed(file, route):
        raise WorldError(_("This content can't be edited."))
    value = clean_up(did, file, route, value)
    with _LOCK:
        d = read(did)
        patch_count = d['patches'].setdefault(file, {})
        std = default_value(file, route)
        if value == std or (value == {} and std is None):          # an empty bonus on a design the game gives none: no change
            patch_count.pop(route, None)
        else:
            patch_count[route] = value
        if not patch_count:
            d['patches'].pop(file, None)
        _prune_spawns(d)
        _save(did, d)


def _prune_spawns(d):
    """Drops the spawn rows of alien types the world no longer has (a new alien deleted or reverted): world.NPC would fail on them."""
    p = d['patches'].get('npc.json') or {}
    types = set(raw('npc.json')['types'])
    for y, v in p.items():
        part = DATA.path_parts(y)
        if len(part) == 2 and part[0] == 'types':
            (types.discard if isinstance(v, dict) and v.get(DATA.DELETE) else types.add)(part[1])
    for y, v in p.items():
        part = DATA.path_parts(y)
        if len(part) == 3 and part[0] == 'maps' and part[2] == 'npc' and isinstance(v, list):
            p[y] = [g for g in v if g.get('tip') in types]


def revert(did, file=None, route=None, section=None):
    """Reverts one change (file + path) or all of a section's changes to standard."""
    with _LOCK:
        d = read(did)
        for f in list(d['patches']):
            for y in list(d['patches'][f] or {}):
                if (section and section_of(f, y) == section) or (f == file and y == route):
                    del d['patches'][f][y]
            if not d['patches'][f]:
                del d['patches'][f]
        _prune_spawns(d)
        _save(did, d)


_RAW = {}


def raw(file):
    """Standard data (cached)."""
    if file not in _RAW:
        _RAW[file] = DATA.raw(file)
    return _RAW[file]


def _get(data, route):
    for p in DATA.path_parts(route):
        if isinstance(data, list):
            data = data[int(p)]
        elif isinstance(data, dict) and p in data:
            data = data[p]
        else:
            return None
    return data


def default_value(file, route):
    v = _get(raw(file), route)
    if v is None and file == 'items.json' and re.match(r'^/drones/[^/]+/(design_slots|visual_slots)$', route):
        return 1                                     # a drone's design / look slots: 1 when the data does not say (player_profile.design_slot_count)
    return v


def world_data(did, file):
    """The file's state in the world (standard + patches; a copy)."""
    v = copy.deepcopy(raw(file))
    DATA.apply(v, read(did)['patches'].get(file) or {}, file)
    return v


def _int(v, sub=0, parent=10 ** 9):
    try:
        return max(sub, min(parent, int(round(float(v)))))
    except (TypeError, ValueError, OverflowError):      # 1e999 / Infinity (imported world code)
        raise WorldError(_('A number was expected.'))


def clean_up(did, file, route, v):
    """Brings the value to the form the game will read; a value that does not fit raises DunyaHatasi."""
    part = DATA.path_parts(route)
    if file == 'recipes.json':
        return clean_recipe(part[1], v)
    if file == 'items.json' and (part[0] in ('designs', 'drone_designs') or part[:2] == ['pet', 'design_bonus']):
        return clean_design(part, v)
    if file == 'items.json' and part[:2] == ['pet', 'gears'] and part[-1] in GEAR_STATS:
        # cooldowns section, P.E.T. gears: range / damage, a number or a list per level of the same length (only values the gear has)
        base = default_value(file, route)
        if base is None:
            raise WorldError(_("This content can't be edited."))
        if isinstance(base, list):
            if not isinstance(v, list) or len(v) != len(base):
                raise WorldError(_('A number was expected.'))
            return [_int(x, 0, 10_000_000) for x in v]
        return _int(v, 0, 10_000_000)
    if file == 'items.json' and part[0] == 'shield_generators':
        # weapons section, shields: shield points (whole), absorption / regeneration (ratio); only values the standard generator has
        if default_value(file, route) is None:
            raise WorldError(_("This content can't be edited."))
        lo, hi = SHIELD_STATS[part[2]]
        if part[2] == 'shield':
            return _int(v, lo, hi)
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
        if x != x:
            raise WorldError(_('A number was expected.'))
        return round(max(lo, min(hi, x)), 4)
    if file == 'items.json' and part[0] == 'speed_generators':
        # weapons section, speed generators (user request 2026-12-06 "в панель добавь редактирование генераторов скорости"): the speed one
        # fitted generator adds to the ship's base speed (shop.stats), whole points; only generators the standard data has
        if default_value(file, route) is None:
            raise WorldError(_("This content can't be edited."))
        return _int(v, *SPEED_LIMIT)
    if file == 'items.json' and part[:2] == ['pet', 'protocols']:
        # ships section, P.E.T. protocols: the bonus per level (a list, levels 1-4) as ratios; not the price
        base = default_value(file, route)
        if len(part) != 4 or part[3] == 'price' or not isinstance(base, list):
            raise WorldError(_("This content can't be edited."))
        if not isinstance(v, list) or len(v) != len(base):
            raise WorldError(_('A number was expected.'))
        out = []
        for x in v:
            try:
                x = float(x)
            except (TypeError, ValueError):
                raise WorldError(_('A number was expected.'))
            if x != x:
                raise WorldError(_('A number was expected.'))
            x = round(max(-1.0, min(10.0, x)), 4)
            out.append(int(x) if x == int(x) else x)
        return out
    if file == 'items.json' and part[0] == 'formations':
        # ships section, drone formations: the whole stat object of one formation of the standard data; its id stays the standard one
        base = raw('items.json')['formations'].get(part[1])
        if len(part) != 2 or base is None or not isinstance(v, dict):
            raise WorldError(_("This content can't be edited."))
        out = {'id': base['id']}
        for k, x in v.items():
            if k not in FORMATION_STATS:
                continue
            try:
                x = float(x)
            except (TypeError, ValueError):
                raise WorldError(_('A number was expected.'))
            if x != x or x in (float('inf'), float('-inf')):
                raise WorldError(_('A number was expected.'))
            x = round(max(0.0, min(10_000_000.0, x)), 0) if k == 'shield_refill_max' else round(max(-1.0, min(10.0, x)), 4)
            out[k] = int(x) if x == int(x) else x
        return out
    if file == 'items.json' and part[:2] == ['lab', 'bonuses']:
        # weapons section, refinery: the bonus of one ore on one part as a ratio (0.3 = +30%); only ore/part pairs of the standard data
        if len(part) != 4 or default_value(file, route) is None:
            raise WorldError(_("This content can't be edited."))
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
        if x != x or x in (float('inf'), float('-inf')):
            raise WorldError(_('A number was expected.'))
        x = round(max(0.0, min(LAB_BONUS_MAX, x)), 4)
        return int(x) if x == int(x) else x
    if file == 'items.json' and part[:2] in (['combat_items', 'launcher_ammo'], ['combat_items', 'launcher']):
        # weapons section: launcher rocket damage / damage to players / shield drain (only a value the rocket has), the reload of one rocket
        if default_value(file, route) is None:
            raise WorldError(_("This content can't be edited."))
        if part[-1] == 'refill_sec':
            try:
                x = float(v)
            except (TypeError, ValueError):
                raise WorldError(_('A number was expected.'))
            return round(max(0.1, min(60.0, x if x == x else 1.0)), 1)
        return _int(v, 0, 10_000_000)
    if part[-1] in ('cooldown_sec', 'duration_sec') and (file == 'ship_abilities.json' or part[0] in ('technology', 'combat_items') or part[:2] == ['pet', 'gears']):
        # cooldowns section: seconds; a value per level (P.E.T. gears: [L1, L2, L3, 3X]) stays a list of the same length
        base = default_value(file, route)
        if base is None:
            raise WorldError(_("This content can't be edited."))

        def sec(x):
            try:
                f = float(x)
            except (TypeError, ValueError):
                raise WorldError(_('A number was expected.'))
            f = 0.0 if f != f else round(max(0.0, min(86400.0, f)), 1)
            return int(f) if f == int(f) else f
        if isinstance(base, list):
            if not isinstance(v, list) or len(v) != len(base):
                raise WorldError(_('A number was expected.'))
            return [sec(x) for x in v]
        return sec(v)
    if file == 'items.json' and part[0] == 'cannon_same_type':
        return _int(v, *SLOT_LIMITS['cannon_same_type'])                  # ships section: particle cannons of one type per ship (0 = no limit)
    if file == 'items.json' and part[0] in ('ships', 'pet', 'drones', 'max_drones'):
        # ships section: one slot count. Only ships / drones of the standard data (a ship with its own slot values, not a design derivative)
        base = raw('items.json')
        if part[0] == 'ships' and 'laser' not in base['ships'].get(part[1], {}):
            raise WorldError(_("This content can't be edited."))
        if part[0] == 'drones' and part[1] not in base['drones']:
            raise WorldError(_("This content can't be edited."))
        lo, hi = SLOT_LIMITS[part[2] if part[0] == 'ships' else 'pet' if part[0] == 'pet' else 'drone' if part[0] == 'drones' else 'max_drones']
        return _int(v, lo, hi)
    if (file == 'items.json' and part[0] in ('laser_ammo', 'rockets')) or (file == 'npc.json' and part[0] == 'combat'):
        # weapons section: a single number. Only values the standard item has (no new fields on an item that has none)
        if file == 'npc.json' and part[1] == 'rocket_cooldown_ms':
            return _int(v, 100, 600_000)                                    # rocket cooldown (ms)
        if file == 'npc.json':                                              # laser_interval_sec: time between two laser salvos
            try:
                x = float(v)
            except (TypeError, ValueError):
                raise WorldError(_('A number was expected.'))
            if x != x or x in (float('inf'), float('-inf')):
                raise WorldError(_('A number was expected.'))
            return round(max(0.1, min(60.0, x)), 2)
        if part[1] not in raw('items.json')[part[0]] or (part[2] != 'multiplier' and part[2] != 'damage' and default_value(file, route) is None):
            raise WorldError(_("This content can't be edited."))
        lo, hi = WEAPON_LIMITS[part[2]]
        if part[2] in ('damage', 'pvp_damage'):
            return _int(v, lo, hi)
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
        if x != x or x in (float('inf'), float('-inf')):
            raise WorldError(_('A number was expected.'))
        x = round(max(lo, min(hi, x)), 2)
        return int(x) if x == int(x) else x
    if isinstance(v, dict) and v.get(DATA.DELETE):
        if file == 'npc.json' and part[0] == 'types' and not part[1].startswith(NEW_ALIEN):
            raise WorldError(_("The game's own aliens can't be deleted; you can remove them from spawn lists."))
        if file in ('quests.json', 'quest_extras.json') and int(part[1]) < NEW_QUEST:
            raise WorldError(_("The game's own quests can't be deleted; you can switch them off."))
        if not (file == 'npc.json' and part[0] == 'types') and file not in ('quests.json', 'quest_extras.json'):
            raise WorldError(_("This content can't be edited."))     # only new aliens and quests are deleted (a map, box ... the server needs)
        return {DATA.DELETE: True}
    if file == 'npc.json' and part[0] == 'types':
        if not isinstance(v, dict):
            raise WorldError(_('Alien data is corrupt.'))
        v = dict(v)
        v['name'] = ' '.join(str(v.get('name') or '').split())[:60] or '?'
        for k in NPC_NUMBERS:
            v[k] = _int(v.get(k, 0), 0, NPC_MAX[k])
        v['aggressive'] = bool(v.get('aggressive'))
        v['reward'] = {k: _int((v.get('reward') or {}).get(k, 0), 0, BIG) for k in REWARD}
        v['cargo'] = {str(_int(k, 0, 99)): _int(n, 0, 100_000) for k, n in (v.get('cargo') or {}).items() if _int(n, 0, 100_000) > 0}
        if part[1].startswith(NEW_ALIEN) and not v.get('model'):
            raise WorldError(_('The new alien needs a model.'))
        return v
    if file == 'custom_maps.json' or (file == 'npc.json' and part[0] == 'maps' and len(part) == 2):
        mid = int(part[1])
        if not _slot_ok(did, mid):
            raise WorldError(_('This map id is not available for a custom map.'))
        if not isinstance(v, dict):
            raise WorldError(_('Map data is corrupt.'))
        base = default_value(file, route) or {}
        if file == 'custom_maps.json':
            H = _server()
            known = set(H.NAMES) | set(H.custom_layout(custom_data(did))[0]) | {mid}

            def pos(x, on):
                """A portal's place on the map `on` (within that map's size: 4-4 and the other big maps are 42000 x 27000)."""
                if not (isinstance(x, list) and len(x) == 2):
                    raise WorldError(_('A portal needs a position.'))
                try:
                    w, h = H.map_size(on)
                except Exception:
                    w, h = 21000, 13100
                return [_int(x[0], 0, w), _int(x[1], 0, h)]

            def place(rows, ends):
                out_rows = []
                for r in (rows or [])[:8]:
                    if not isinstance(r, dict) or _int(r.get(ends), 0, 10 ** 6) not in known:
                        raise WorldError(_('Map not found.'))
                    other = _int(r[ends], 0, 10 ** 6)
                    e = {ends: other, 'pos': pos(r.get('pos'), other if ends == 'from' else mid)}
                    if r.get('company') in (1, 2, 3):
                        e['company'] = int(r['company'])
                    out_rows.append(e)
                return out_rows
            out = {k: copy.deepcopy(base[k]) for k in base if k not in ('name', 'level', 'entries', 'back')}
            out['name'] = _map_title(did, v.get('name'), mid)
            out['level'] = _int(v.get('level', 23), 1, 100)
            out['entries'] = place(v.get('entries'), 'from')
            out['back'] = place(v.get('back'), 'to')
            if not out['entries'] or not out['back']:
                raise WorldError(_('A map needs an entry portal and a back portal.'))
            # the look: a picture of data/backgrounds and the hexagon's place on the galaxy map (plugin MapLooks.cs / SpaceMap.cs)
            pic = v.get('background')
            if isinstance(pic, str) and re.fullmatch(r'[\w.-]+\.(jpg|png)', pic) and os.path.isfile(os.path.join(DATA.DATA, 'backgrounds', pic)):
                out['background'] = pic
            g = v.get('galaxy')
            if isinstance(g, list) and len(g) == 2:
                out['galaxy'] = [_int(g[0], -338, 338), _int(g[1], -201, 201)]
            return out
        out = {k: copy.deepcopy(base[k]) for k in base if k not in ('npc', 'bonus_boxes', '_name')}
        out['_name'] = str(v.get('_name') or '')[:24]
        out['npc'] = clean_up(did, file, DATA.build_path('maps', part[1], 'npc'), v.get('npc') or [])
        out['bonus_boxes'] = _int(v.get('bonus_boxes', 20), 0, 300)
        return out
    if file == 'npc.json' and part[0] == 'maps':
        types = world_data(did, 'npc.json')['types']
        if len(part) == 3 and part[2] == 'bonus_boxes':
            return _int(v, 0, 300)
        if len(part) == 3 and part[2] == 'npc':
            if not isinstance(v, list):
                raise WorldError(_('The spawn list is corrupt.'))
            out = []
            for g in v:
                tip = str(g.get('tip'))
                if tip not in types:
                    continue
                e = {'tip': tip, 'count': _int(g.get('count', 1), 0, COUNT_MAX)}
                b = g.get('region')
                if isinstance(b, list) and len(b) == 3:
                    e['region'] = [_int(b[0], 0, 42000), _int(b[1], 0, 26200), _int(b[2], 200, 15000)]
                out.append(e)
            return out
        raise WorldError(_("This content can't be edited."))
    if file == 'map_layout.json':
        if not isinstance(v, dict):
            raise WorldError(_('The map layout is corrupt.'))
        v = copy.deepcopy(v)
        if 'safe' in v:
            v['safe'] = [[_int(a, 0, 42000), _int(b, 0, 26200), _int(r, 100, 6000)] for a, b, r in v['safe']]
        if 'lairs' in v:
            v['lairs'] = {str(t): [[_int(a, 0, 42000), _int(b, 0, 26200)] for a, b in pts] for t, pts in v['lairs'].items() if pts}
        if 'portals' in v:
            v['portals'] = {str(k): [_int(p[0], 0, 42000), _int(p[1], 0, 26200)] for k, p in v['portals'].items()}
        return v
    if file in ('quests.json', 'quest_extras.json'):
        if not isinstance(v, dict) or not isinstance(v.get('root'), dict):
            raise WorldError(_('Quest data is corrupt.'))
        v = copy.deepcopy(v)
        v['level'] = _int(v.get('level', 1), 0, 40)
        v['rewards'] = [[str(l), _int(n, 1, BIG)] for l, n in v.get('rewards', []) if str(l)]
        v['previous'] = [_int(x, 0) for x in v.get('previous', [])]
        for k, n in (('title', 80), ('description', 600)):          # text shown in the game (the plugin's QuestTexts patch)
            t = ' '.join(str(v.get(k) or '').split()) if k == 'title' else str(v.get(k) or '').strip()
            if t:
                v[k] = t[:n]
            else:
                v.pop(k, None)
        return v
    if file == 'shop':
        if not isinstance(v, dict):
            raise WorldError(_('Product data is corrupt.'))
        out = {}
        if v.get('price') is not None:
            out['price'] = _int(v['price'], 0, BIG)
            out['currency'] = v.get('currency') if v.get('currency') in ('C', 'E') else 'U'     # E: the bonus-box euro jackpot
        if v.get('on_sale') is False:
            out['on_sale'] = False
        if v.get('category'):
            # a product the client's shop does not have, added to a tab (shop.Shop.add_world_products copies a similar row of that tab)
            loot, cats = part[1], catalog()
            if v['category'] not in cats:
                raise WorldError(_('Unknown shop tab.'))
            if any(it['lootId'] == loot for its in cats.values() for it in its):
                raise WorldError(_('This item is already in the shop.'))
            if loot not in raw('client_items.json')['items'] or _shop_module().Shop.contents(loot, 1) is None:
                raise WorldError(_("The server can't give this item yet, so it can't be sold."))
            if 'price' not in out:
                raise WorldError(_('A price is needed.'))
            out['category'] = v['category']
            # the row the game copies (its look in the shop): a product of that tab, also one this world added there (UGS-HP01 after
            # SG3N-B03, user request 2026-12-05 "сделай что бы редактор принял образец"); not itself, and no chain of added products
            # leading back to it. Anything else is dropped: the game then takes the tab's product with the longest common id start
            tpl = str(v.get('template') or '')
            if tpl and tpl != loot:
                added = {l: w for l, w in (world_data(did, 'shop').get('products') or {}).items()
                         if isinstance(w, dict) and w.get('category') == v['category'] and l != loot}
                t, seen = tpl, {loot}
                while t in added and t not in seen:
                    seen.add(t)
                    t = str(added[t].get('template') or '')
                if any(it['lootId'] == tpl for it in cats[v['category']]) or (tpl in added and t != loot):
                    out['template'] = tpl
        return out
    if file == 'npc.json' and part[0] in ('bonus_boxes', 'bonus_box_4x'):
        out = [[str(l), _int(n, 1, 10 ** 7)] for l, n in (v if isinstance(v, list) else []) if str(l)]
        if not out:
            raise WorldError(_('A bonus box needs at least one reward.'))
        return out
    if file == 'skills.json' and part[0] == 'log_disk':
        # pilot points: the log disks each next point costs (skill_tree.Abilities.required); the list's length is the most points there are
        n = [_int(x, 1, 10 ** 7) for x in (v if isinstance(v, list) else [])]
        if not 1 <= len(n) <= 500:
            raise WorldError(_('A number was expected.'))
        return n
    if file == 'boxes.json' and part[0] == 'open_sec':
        try:                                      # opening time of the keyed boxes (loot.OPEN_SEC; 0.1 s steps), 0 = instantly
            n = round(float(v), 1)
        except (TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
        n = max(0.0, min(60.0, n))
        return int(n) if n == int(n) else n
    if file == 'boxes.json':
        return _clean_box(part[1], v)
    if file == 'gates.json':
        return _clean_gate(part[1], v, world_data(did, 'npc.json')['types'])
    if file == 'event_gates.json':
        return _clean_event_gate(part[1], v, world_data(did, 'npc.json')['types'])
    if file in ('dd_events.json', 'extra_events.json', 'reactors.json', 'upgrade_levels.json'):     # DD's events, Spaceball, Reactors, Upgrades
        clean = {'dd_events.json': _clean_dd_events, 'extra_events.json': _clean_spaceball, 'reactors.json': _clean_reactors,
                 'upgrade_levels.json': _clean_upgrades}[file]
        try:
            return clean(route, v)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
            raise WorldError(_('Invalid value: %s', e))
    if file == 'levels.json':
        base = raw('levels.json')['levels']
        ep = [_int(x[1] if isinstance(x, list) else x, 0, 2 ** 62) for x in (v if isinstance(v, list) else [])]   # EP is a signed 64-bit number
        # the browser rounds numbers above 2^53 (last levels ~10^18): a value within the rounding margin is the standard
        ep = [b[1] if abs(n - b[1]) <= b[1] * 1e-12 else n for n, b in zip(ep, base)]
        if len(ep) != len(base) or ep[0] != 0 or any(b <= a for a, b in zip(ep, ep[1:])):
            raise WorldError(_('Level thresholds must start at zero and increase.'))
        return [[lv, n] for (lv, _), n in zip(base, ep)]
    if file == 'ranks.json' and part[0] == 'thresholds':
        base = raw('ranks.json')['thresholds']
        n = [_int(x, 0, 10 ** 12) for x in (v if isinstance(v, list) else [])]
        if len(n) != len(base) or n[0] != 0 or any(b <= a for a, b in zip(n, n[1:])):
            raise WorldError(_('Rank thresholds must start at zero and increase.'))
        return n
    if file == 'ranks.json' and part[0] == 'formula':
        base = raw('ranks.json')['formula']
        try:
            return {k: max(-10 ** 6, min(10 ** 6, float(v.get(k, d)))) for k, d in base.items()}
        except (AttributeError, TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
    if file == 'events.json':
        return _clean_event(part[1], v, world_data(did, 'npc.json')['types'])
    if file == 'items.json':
        if part[-1] == 'respawn_sec':
            lo, hi = sorted(_int(x, 1, 86400) for x in (v if isinstance(v, list) and len(v) == 2 else [15, 30]))
            return [lo, hi]
        kinds = raw('items.json')['ores']['kinds']
        out = {str(t): _int(n, 0, 1000) for t, n in (v or {}).items() if str(t) in kinds}
        return out or {'0': 0}                   # all 0: no ore on the map (an empty dictionary would fall back to the class's value)
    if file == 'social.json':
        if not isinstance(v, list):
            raise WorldError(_('The lot list is corrupt.'))
        out = []
        for l in v:
            loot, kind = str(l[0]), l[2] if l[2] in ('hour', 'day', 'week') else 'hour'
            if loot == JACKPOT_LOOT:              # not a client item: the auction window could not show it
                raise WorldError(_('The euro jackpot cannot be an auction lot.'))
            out.append([loot, str(l[1] or 'other'), kind, _int(l[3], 1, 10 ** 7), bool(l[4]), _int(l[5], 0, BIG)])
        seen = set()
        return [l for l in out if (l[2], l[0]) not in seen and not seen.add((l[2], l[0]))]      # the lot key (type, item) is unique
    return v


def _clean_box(kind, v):
    """Keyed box: count on the maps, respawn, map classes and reward table (row: [item, amount | [min, max],
    weight]; a package row as it is). The other fields (key, calendar, messages) from the standard."""
    base = raw('boxes.json')['boxes'].get(kind)
    if base is None or not isinstance(v, dict):
        raise WorldError(_('Box not found.'))
    out = copy.deepcopy(base)
    classes = raw('boxes.json')['maps']
    if base.get('calendar') is not None and v.get('always') is True:
        out.pop('calendar', None)                  # World Editor: an event box on the maps all the time (loot.active: no calendar = always)
    if 'count' in v:
        out['count'] = _int(v['count'], 0, 100)
    if 'renew_sec' in v and isinstance(v['renew_sec'], list) and len(v['renew_sec']) == 2:
        out['renew_sec'] = sorted(_int(x, 10, 86400) for x in v['renew_sec'])
    if 'maps' in v:
        out['maps'] = [m for m in v['maps'] if m in classes]
    if 'reward' in v and base.get('reward'):
        rows = []
        for r in v['reward'] if isinstance(v['reward'], list) else []:
            if not isinstance(r, list) or len(r) != 3:
                continue
            w = max(0.0, min(1e6, float(r[2] or 0)))
            if w <= 0:
                continue
            if r[0] == PACKAGE:
                if any(b[0] == PACKAGE and b[1] == r[1] for b in base['reward']):
                    rows.append([PACKAGE, r[1], w])
                continue
            n = sorted(_int(x, 1, 10 ** 7) for x in r[1]) if isinstance(r[1], list) and len(r[1]) == 2 else _int(r[1], 1, 10 ** 7)
            rows.append([str(r[0]), n, w])
        if not rows:
            raise WorldError(_('A box needs at least one reward.'))
        out['reward'] = rows
    return out


def wave_total(w, i):
    """How many of the wave's alien i spawn: the sum over the wave's subgroups (galaxy_gates.wave_counts before the panel's multiplier)."""
    return sum(c for grp in w['groups'] for j, c in grp if j == i)


def _groups(groups, i, old, new_):
    """Scales alien i's counts in the wave's subgroups proportionally from old to new (each row at least 1; total new)."""
    place = [(g, k) for g, grp in enumerate(groups) for k, (j, n) in enumerate(grp) if j == i]
    if not place or old <= 0:
        return
    new_ = max(new_, len(place))
    pay = [max(1, round(groups[g][k][1] * new_ / old)) for g, k in place]
    diff = new_ - sum(pay)
    order = sorted(range(len(pay)), key=lambda x: -pay[x])
    while diff:
        for x in order:
            if diff > 0:
                pay[x] += 1
                diff -= 1
            elif diff < 0 and pay[x] > 1:
                pay[x] -= 1
                diff += 1
            if not diff:
                break
    for (g, k), n in zip(place, pay):
        groups[g][k] = [i, n]


def _chance(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise WorldError(_('A number was expected.'))
    return 0.0 if x != x else max(0.0, min(1.0, x))


def _clean_gate(key, v, types=None):
    """Galaxy Gate: part, HP, reward counts, ammo reward, probability and amount of lucky rewards, the waves' alien values
    (when a count changes the subgroups scale proportionally). The wave and alien list structure from the standard (galaxy_gates.py's counters depend on it)."""
    base = raw('gates.json')['gates'].get(key)
    if base is None or not isinstance(v, dict):
        raise WorldError(_('Gate not found.'))
    out = copy.deepcopy(base)
    for k in ('part', 'hp'):
        if k in v:
            out[k] = _int(v[k], 1, 10000)
    o, value_reward = out['reward'], v.get('reward') or {}
    for k in GATE_REWARD:
        if k in value_reward and k in o:
            o[k] = _int(value_reward[k], 0, BIG)
    if isinstance(value_reward.get('ammunition'), dict):
        o['ammunition'] = {str(l): _int(n, 1, BIG) for l, n in value_reward['ammunition'].items() if str(l)}
    chance_in = value_reward.get('chance') or []
    if any(isinstance(x, dict) and ('std' in x or 'item' in x) for x in chance_in):
        # the full list of lucky rewards (World Editor: add / remove): {std: i} a standard row (its special fields stay: ore bundle, design
        # choice, Diametrion's "together"), {item, count, probability} a new item row (galaxy_gates.finish gives it with prize()); a row left out is removed
        base_chance, rows = base['reward'].get('chance', []), []
        for x in chance_in:
            if not isinstance(x, dict):
                continue
            if isinstance(x.get('std'), int) and 0 <= x['std'] < len(base_chance):
                e = copy.deepcopy(base_chance[x['std']])
            elif x.get('item'):
                loot = str(x['item'])
                if loot not in raw('client_items.json')['items'] or _shop_module().Shop.contents(loot, 1) is None:
                    raise WorldError(_("The server can't give this item yet, so it can't be a reward."))
                e = {'item': loot, 'count': 1, 'probability': 0.1}
            else:
                continue
            if 'probability' in x:
                e['probability'] = _chance(x['probability'])
            if 'count' in x and isinstance(e.get('count'), int):
                e['count'] = _int(x['count'], 1, 10 ** 7)
            rows.append(e)
        o['chance'] = rows
    else:                                                     # an older client: the standard rows by their index
        for i, x in enumerate(chance_in):
            if i < len(o.get('chance', [])) and isinstance(x, dict):
                if 'probability' in x:
                    o['chance'][i]['probability'] = _chance(x['probability'])
                if 'count' in x and isinstance(o['chance'][i].get('count'), int):
                    o['chance'][i]['count'] = _int(x['count'], 1, 10 ** 7)
    _clean_waves(out, v, types)
    return out


EVENT_GATE_REWARD = ('ep', 'honor', 'uridium')


def _clean_event_gate(key, v, types=None):
    """An event gate (event_gates.json: Gauntlet of Plutus, Trial of Terrors, Birthday, Quarantine Zone, Invasion, Permafrost, The Breach,
    Devolarium): lives, the completion reward (EP, honor, uridium, items [[lootId, count]], lucky [[lootId, count, probability]]) and the
    waves' aliens as on a Galaxy Gate (user request 2026-11-23: every gate editable, the event ones too); maps, rules, entry and texts
    stay the standard's. A reward item is one the server can give, or one the standard gate already gives."""
    base = raw('event_gates.json')['gates'].get(key)
    if base is None or not isinstance(v, dict):
        raise WorldError(_('Gate not found.'))
    out = copy.deepcopy(base)
    if 'hp' in v:
        out['hp'] = _int(v['hp'], 1, 1_000_000)
    vr = v.get('reward')
    if isinstance(vr, dict):
        o = out['reward'] if isinstance(out.get('reward'), dict) else {}
        br = base.get('reward') if isinstance(base.get('reward'), dict) else {}
        known = {str(x[0]) for x in list(br.get('items') or []) + list(br.get('chance') or []) if isinstance(x, list) and x}
        ok = lambda l: l in known or (l in raw('client_items.json')['items'] and _shop_module().Shop.contents(l, 1) is not None)
        for k in EVENT_GATE_REWARD:
            if k in vr:
                n = _int(vr[k], 0, BIG)
                if n or k in o:
                    o[k] = n
        if isinstance(vr.get('items'), list):
            rows = [x for x in vr['items'] if isinstance(x, (list, tuple)) and len(x) >= 2]
            if any(not ok(str(x[0])) for x in rows):
                raise WorldError(_("The server can't give this item yet, so it can't be a reward."))
            if rows or 'items' in o:                     # no empty list where the gate has none (a save without changes = the standard)
                o['items'] = [[str(x[0]), _int(x[1], 1, 10 ** 8)] for x in rows]
        if isinstance(vr.get('chance'), list):
            rows = [x for x in vr['chance'] if isinstance(x, (list, tuple)) and len(x) >= 3]
            if any(not ok(str(x[0])) for x in rows):
                raise WorldError(_("The server can't give this item yet, so it can't be a reward."))
            if rows or 'chance' in o:
                o['chance'] = [[str(x[0]), _int(x[1], 1, 10 ** 7), _chance(x[2])] for x in rows]
        if o or isinstance(out.get('reward'), dict):     # a gate with no reward (None) keeps none until one is given
            out['reward'] = o
    _clean_waves(out, v, types)
    return out


def _clean_waves(out, v, types):
    """The edited waves of a gate (Galaxy Gate or event gate, the same wave format): an alien switched to another client ship type (its
    type's values, the count and place stay), count, hit points, shield, damage, speed and its own reward per alien."""
    for n, value_wave in enumerate(v.get('waves') or []):
        if n >= len(out['waves']) or not isinstance(value_wave, dict):
            continue
        w = out['waves'][n]
        for i, va in enumerate(value_wave.get('alien_spawns') or []):
            if i >= len(w['alien_spawns']) or not isinstance(va, dict):
                continue
            a = w['alien_spawns'][i]
            kind = str(va.get('type') or a['type'])
            # only keys that are a client ship type (galaxy_gates.register_npcs sends the type as the model: no "custom_1", "event_...")
            if kind != a['type'] and not a.get('permanent') and a['type'] != 'player' and kind.isdigit() and kind in (types or {}):
                t = types[kind]                          # replace the alien with another type: the type's values, the count and place in the wave stay the same
                a.update(type=kind, name=re.sub(r'^[-=\[\]:.{}\s]+|[-=\[\]:.{}\s]+$', '', t['name']) or kind, display_name=t['name'],
                         npc_id=t.get('npc_id', a.get('npc_id')), hp=t['hp'], shield=t['shield'], damage=t['damage'], speed=t['speed'],
                         reward=dict(t.get('reward') or {}), cargo=dict(t.get('cargo') or {}))
                a.pop('behavior', None)
            for k in GATE_ALIEN:
                if k not in va:
                    continue
                new_ = _int(va[k], 1 if k == 'count' else 0, NPC_MAX[k] if k in ('hp', 'shield') else 50_000_000)
                if k == 'count':
                    # the count is what the wave's subgroups spawn (wave_total). An event gate's own 'count' field is often 1 whatever its
                    # groups hold (event_gates.json: 268 of 378 aliens), so it is left alone; a Galaxy Gate's always equals the total and
                    # follows it. A save with the same total changes nothing: taking the field for the total re-split every event wave down
                    # to 1 alien per group when anything of the gate was saved (bug check 2026-11-24)
                    old = wave_total(w, i)
                    if new_ == old:
                        continue
                    _groups(w['groups'], i, old, new_)
                    new_ = wave_total(w, i) or new_
                    if a.get('count') != old:
                        continue
                a[k] = new_
            if isinstance(va.get('reward'), dict):
                a['reward'] = {k: _int(va['reward'].get(k, a['reward'].get(k, 0)), 0, BIG) for k in REWARD}
    return out


MAP_CLASSES = tuple('X-%d' % n for n in range(1, 9))      # map classes of the map events


def _date(x):
    """Period end: 'YYYY-MM-DD' or every year 'MM-DD' (event_calendar._spans)."""
    x = str(x or '').strip()
    for style in ('%Y-%m-%d', '%m-%d'):
        try:
            datetime.datetime.strptime(x if style == '%Y-%m-%d' else '2024-' + x, '%Y-%m-%d')
            return x
        except ValueError:
            pass
    raise WorldError(_('Invalid date: %s', x))


def event_classes(h, types):
    """The selectable classes of a map event: those whose aliens and boss have a type specific to that class (etk_<name>_x<n>)."""
    kinds = [a['type'] for a in h.get('alien_spawns', [])] + list((h.get('boss') or {}).get('kinds', []))
    return [m for m in MAP_CLASSES if all(t.replace('{x}', 'x' + m[2:]) in types for t in kinds)]


def _clean_event(key, v, types):
    """Event: the state in the world (world_status: on | off | else the calendar), periods ([start, end] + the standard row's tail: hours,
    'tek'), the map section (maps, alien counts, map quotas, boss count and duration). The other fields from the standard."""
    base = raw('events.json')['events'].get(key)
    if base is None or not isinstance(v, dict):
        raise WorldError(_('Event not found.'))
    out = copy.deepcopy(base)
    if v.get('world_status') in ('on', 'off'):
        out['world_status'] = v['world_status']
    if isinstance(v.get('periods'), list) and 'periods' in base:
        queue = {(r[0], r[1]): r[2:] for r in base['periods']}
        rows = []
        for r in v['periods']:
            if isinstance(r, list) and len(r) >= 2:
                if isinstance(r[0], str) and isinstance(r[1], str) and (r[0], r[1]) in queue:
                    rows.append([r[0], r[1]] + list(queue[(r[0], r[1])]))     # the game's row as it is ('easter-3', '2023-01-06 10:00')
                    continue
                a, b = _date(r[0]), _date(r[1])
                if len(a) != len(b):
                    raise WorldError(_('Both ends of the period must use the same format (with a year or every year).'))
                if len(a) == 10 and a > b:                  # dated: it would never open ('MM-DD' may run over the new year)
                    raise WorldError(_("A period can't end before it starts."))
                rows.append([a, b])
        out['periods'] = rows
    h, value_map = out.get('map'), v.get('map')
    if h and isinstance(value_map, dict):
        if isinstance(value_map.get('maps'), list):
            permission = event_classes(h, types)          # those other than X-n (Sunburst's 4-X) as they are
            h['maps'] = [m for m in MAP_CLASSES if m in value_map['maps'] and m in permission] + [m for m in h['maps'] if m not in MAP_CLASSES]
        for i, a in enumerate(value_map.get('alien_spawns') or []):
            if i < len(h.get('alien_spawns', [])) and isinstance(a, dict) and 'count' in a:
                h['alien_spawns'][i]['count'] = _int(a['count'], 0, 200)
        if isinstance(value_map.get('quota'), dict) and 'quota' in h:
            h['quota'] = dict({m: n for m, n in h['quota'].items() if m not in MAP_CLASSES},
                             **{m: _int(value_map['quota'].get(m, h['quota'].get(m, max(h['quota'].values(), default=20))), 0, 10000)
                                for m in MAP_CLASSES if m in h['maps']})
        if isinstance(value_map.get('boss'), dict) and h.get('boss'):
            for k, parent in (('count', 50), ('duration_sec', 86400)):
                if k in value_map['boss']:
                    h['boss'][k] = _int(value_map['boss'][k], 0 if k == 'count' else 60, parent)
    return out


# ------------------------------------------------------------------ sections
def _server():
    """The server's map and shop modules (the panel does not load them at first start: only when the World Editor opens)."""
    import map_links as H
    return H


def npc_icon(tip, t):
    m = str(t.get('model') or tip)
    return 'npc_%s_icon' % m if m.isdigit() else None


def _kinds(x):
    """Alien types in behaviors ('type' fields of spawn_on_death, summon_on_hit ...)."""
    if isinstance(x, dict):
        return ([x['type']] if isinstance(x.get('type'), str) else []) + [t for v in x.values() for t in _kinds(v)]
    return [t for v in x for t in _kinds(v)] if isinstance(x, list) else []


def aliens(did):
    w = read(did)
    npc = world_data(did, 'npc.json')
    base = raw('npc.json')['types']
    import alien as U
    used_in = {}
    for mid, m in npc['maps'].items():
        for g in m.get('npc', []) + m.get('scheduled', []):          # zamanli: timed Black Light strays
            if map_name(mid, did) not in used_in.get(g['tip'], []):
                used_in.setdefault(g['tip'], []).append(map_name(mid, did))
    order = list(used_in)                 # those spawned on death and those summoned (Blighted Gygerthrall, Lordakium spore) on their ancestor's maps
    for tip in order:
        for sub in _kinds(U.of(npc['types'].get(tip, {}))):
            if sub in npc['types']:
                missing = [x for x in used_in[tip] if x not in used_in.get(sub, [])]
                if missing:
                    used_in.setdefault(sub, []).extend(missing)
                    order.append(sub)
    patch_count = w['patches'].get('npc.json') or {}
    out = []
    for tip, t in npc['types'].items():
        out.append({'tip': tip, 'name': t['name'], 'hp': t['hp'], 'shield': t['shield'], 'damage': t['damage'], 'speed': t['speed'],
                    'aggressive': t['aggressive'], 'reward': t.get('reward') or {}, 'cargo': t.get('cargo') or {}, 'icon': npc_icon(tip, t),
                    'model': t.get('model'), 'npc_id': t.get('npc_id'), 'event': bool(t.get('event')) or tip.startswith('event_'), 'used_in': used_in.get(tip, []),
                    'changed': DATA.build_path('types', tip) in patch_count, 'new': tip not in base,
                    'standard': {k: base[tip].get(k) for k in ('name', 'hp', 'shield', 'damage', 'speed', 'aggressive', 'reward', 'cargo')} if tip in base else None,
                    'full': t})
    return out


def custom_data(did=STANDARD):
    """custom_maps.json in the world (the custom maps' chain: standard + the editor's new maps)."""
    return world_data(did, 'custom_maps.json')


def map_name(mid, did=STANDARD):
    H = _server()
    return H.custom_layout(custom_data(did))[0].get(int(mid)) or H.NAMES.get(int(mid)) or str(mid)


def _client_names():
    """Client map names (the maps-config.xml of the client) by id: what the map looks like in the game."""
    out = {}
    try:
        with open(os.path.join(DATA.DATA, 'maps-config.xml'), encoding='utf8') as fh:
            for i, a in re.findall(r'<map id="(\d+)"([^>]*)>', fh.read()):
                m = re.search(r'name="([^"]*)"', a)
                out[int(i)] = m.group(1) if m else ''
    except OSError:
        pass
    return out


def custom_slots(did):
    """The client map ids the editor can turn into a new map, with the client's name for each (its look) and whether it is still free."""
    npc_maps = world_data(did, 'npc.json')['maps']
    used = {int(k) for k in npc_maps} | {int(k) for k in custom_data(did)['maps']}
    names = _client_names()
    return [{'id': i, 'client_name': names.get(i, ''), 'free': i not in used} for i in raw('custom_maps.json').get('slots', [])]


def _slot_ok(did, mid):
    """A map id the editor may write a custom map to: a slot of the file or an existing custom map."""
    return mid in raw('custom_maps.json').get('slots', []) or str(mid) in custom_data(did)['maps']


def _map_title(did, name, mid):
    H = _server()
    name = ' '.join(str(name or '').split())[:24]
    if not name:
        raise WorldError(_('The map needs a name.'))
    own = {int(k) for k in custom_data(did)['maps']}
    taken = {n.lower() for k, n in H.NAMES.items() if k not in own and k != mid}
    taken |= {str(m['name']).lower() for k, m in custom_data(did)['maps'].items() if int(k) != mid}
    if name.lower() in taken:
        raise WorldError(_('There is already a map with this name.'))
    return name


def create_map(did, name, slot, level=None, copy_from=None, host=None):
    """A new custom map: the free client map id `slot`; a portal on the map `host` (any map, also a custom one) leads to it and a back portal leads
    to `host`; its spawn list is copied from the map copy_from (or empty). The two patches are written together."""
    H = _server()
    try:
        slot = int(slot)
    except (TypeError, ValueError):
        raise WorldError(_('Pick a map id.'))
    if slot not in raw('custom_maps.json').get('slots', []) or not next((s['free'] for s in custom_slots(did) if s['id'] == slot), False):
        raise WorldError(_('This map id is not free.'))
    D = custom_data(did)
    c_names = H.custom_layout(D)[0]
    try:
        host = int(host)
    except (TypeError, ValueError):
        raise WorldError(_('Pick the map where the entry portal goes.'))
    if host not in H.NAMES and host not in c_names:
        raise WorldError(_('Map not found.'))
    level = _int(D.get('min_level', 23) if level in (None, '') else level, 1, 100)
    spawn = []
    if copy_from not in (None, ''):
        src = world_data(did, 'npc.json')['maps'].get(str(copy_from))
        if src is None:
            raise WorldError(_('Map not found.'))
        spawn = copy.deepcopy(src.get('npc', []))
    title = _map_title(did, name, slot)
    taken = [g['pos'] for m in D['maps'].values() for g in m.get('entries', []) if g['from'] == host]
    spot = H.portal_spot(host, taken)
    patch(did, 'custom_maps.json', DATA.build_path('maps', slot),
          {'name': title, 'level': level, 'entries': [{'from': host, 'pos': spot}], 'back': [{'to': host, 'pos': list(H.DEFAULT_BACK)}]})
    try:
        patch(did, 'npc.json', DATA.build_path('maps', slot), {'_name': title, 'npc': spawn, 'bonus_boxes': 20})
    except WorldError:
        revert(did, 'custom_maps.json', DATA.build_path('maps', slot))
        raise
    return str(slot)


def delete_map(did, mid):
    """Removes a map made in this world (with its edits). The game's own custom maps (C-1 ...) can't be deleted."""
    mid = str(mid)
    if mid in raw('custom_maps.json')['maps'] or int(mid) not in {int(k) for k in custom_data(did)['maps']}:
        raise WorldError(_("The game's own maps can't be deleted."))
    name = map_name(mid, did)
    D = custom_data(did)
    for k, m in D['maps'].items():
        if k != mid and (any(str(e['from']) == mid for e in m.get('entries', [])) or any(str(b['to']) == mid for b in m.get('back', []))):
            raise WorldError(_('{0} is connected to this map; delete it first.').replace('{0}', m['name']))
    for f, r in (('custom_maps.json', DATA.build_path('maps', mid)), ('npc.json', DATA.build_path('maps', mid)),
                 ('npc.json', DATA.build_path('maps', mid, 'npc')), ('npc.json', DATA.build_path('maps', mid, 'bonus_boxes')),
                 ('map_layout.json', DATA.build_path('maps', mid)), ('items.json', DATA.build_path('ores', 'maps', name))):
        revert(did, f, r)


def _company(name):
    return {'1': 'mmo', '2': 'eic', '3': 'vru'}.get(name[0]) if re.match(r'^\d-\d$', name) and name[0] in '123' else \
        'bl' if name.startswith('BL') else 'pirate' if name.startswith('5-') else 'combat' if name.startswith('4-') else 'other'


def maps(did):
    w = read(did)
    npc = world_data(did, 'npc.json')
    patch_count = set((w['patches'].get('npc.json') or {})) | set('~' + y for y in (w['patches'].get('map_layout.json') or {}))
    ores = set(w['patches'].get('items.json') or {})
    out = []
    base_maps = raw('npc.json')['maps']
    custom = custom_data(did)['maps']
    for mid, m in npc['maps'].items():
        name = map_name(mid, did)
        changed = any(y in patch_count for y in (DATA.build_path('maps', mid, 'npc'), DATA.build_path('maps', mid, 'bonus_boxes'),
                                       '~' + DATA.build_path('maps', mid))) or DATA.build_path('ores', 'maps', name) in ores
        out.append({'id': mid, 'name': name, 'company': _company(name), 'alien': sum(g['count'] for g in m.get('npc', [])),
                    'type': len(m.get('npc', [])), 'bonus_boxes': m.get('bonus_boxes', 0), 'changed': changed,
                    'custom': mid in custom, 'new': mid not in base_maps})
    order = lambda x: ({'mmo': 0, 'eic': 1, 'vru': 2, 'combat': 3, 'pirate': 4, 'bl': 5}.get(x['company'], 6), x['name'])
    return sorted(out, key=order)


def game_map(did, mid):
    """The map editor's canvas: size, spawn list, portals, station, layout (safe zones, lairs, obstacles)."""
    H = _server()
    mid = str(mid)
    npc = world_data(did, 'npc.json')
    if mid not in npc['maps']:
        raise WorldError(_('Map not found.'))
    m = npc['maps'][mid]
    layout = world_data(did, 'map_layout.json')['maps'].get(mid) or {}
    layout0 = raw('map_layout.json')['maps'].get(mid) or {}
    w, h = H.map_size(int(mid)) if hasattr(H, 'map_size') else (H.MAP_W, H.MAP_H)
    portals = []
    custom = custom_data(did)
    c_names, c_levels, c_gates = H.custom_layout(custom)
    for g in [g for g in H.GATES.get(int(mid), []) if not H.is_custom_key(g['key'])] + [g for m_, g in c_gates if m_ == int(mid)]:
        p = (layout.get('portals') or {}).get(str(g['key']))
        portals.append({'key': g['key'], 'x': p[0] if p else g['x'], 'y': p[1] if p else g['y'], 'target': map_name(g['target'], did),
                          'company': g.get('only_company'), 'moved': bool(p) and p != (layout0.get('portals') or {}).get(str(g['key']))})
    ist = None
    if int(mid) in H.STATION_MAPS:
        gs = H.GATES.get(int(mid), [])
        ist = list(H.STATION_POS.get(int(mid)) or max(H.CORNERS, key=lambda c: min((((c[0] - g['x']) ** 2 + (c[1] - g['y']) ** 2) ** .5 for g in gs), default=0)))
    types = npc['types']
    base = raw('npc.json')['maps'].get(mid) or {}
    return {'id': mid, 'name': map_name(mid, did), 'company': _company(map_name(mid, did)), 'size': [w, h],
            'custom': ({'level': c_levels.get(int(mid)), 'name': c_names.get(int(mid)), 'new': mid not in raw('custom_maps.json')['maps'],
                        'spec': custom['maps'].get(mid)} if int(mid) in c_names else None),
            'npc': [dict(g, name=types.get(g['tip'], {}).get('name', g['tip']), icon=npc_icon(g['tip'], types.get(g['tip'], {})),
                         aggressive=types.get(g['tip'], {}).get('aggressive', False)) for g in m.get('npc', [])],
            'bonus_boxes': m.get('bonus_boxes', 0), 'portals': portals, 'station': ist, 'structure': layout.get('structure'),
            'safe': layout.get('safe', []), 'lairs': layout.get('lairs', {}), 'obstacles': [e[1:5] for e in layout.get('obstacles', [])],
            'layout': layout, 'standard': {'npc': base.get('npc', []), 'bonus_boxes': base.get('bonus_boxes', 0), 'layout': layout0},
            'changed': {'npc': m.get('npc', []) != base.get('npc', []), 'bonus_boxes': m.get('bonus_boxes', 0) != base.get('bonus_boxes', 0),
                        'layout': layout != layout0},
            'ore': ores(did, mid)}


# ---- quests
def _all_quests(did):
    a = world_data(did, 'quests.json')['quests']
    b = world_data(did, 'quest_extras.json')['quests']
    return {**{k: ('quests.json', v) for k, v in a.items()}, **{k: ('quest_extras.json', v) for k, v in b.items()}}


def conditions(root):
    """The quest's conditions (the tree's leaves, in order): [{id, type, display, matches, target, sub: [{type, matches}]}]."""
    out = []

    def walk(case):
        for el in case.get('modifier', []):
            c = el.get('condition') or {}
            if c.get('id'):
                out.append({'id': c['id'], 'type': c['type'], 'display': c.get('displayType', c['type']), 'matches': list(c.get('matches', [])),
                            'target': c.get('targetValue', 0), 'sub': [{'type': s['type'], 'matches': list(s.get('matches', []))}
                                                                     for s in c.get('subConditions', [])]})
            q = el.get('questCase') or {}
            if q.get('id'):
                walk(q)
    walk(root)
    return out


def _quest_summary(qid, q, file, patch_count, root_count=None):
    k = conditions(q['root'])
    return {'id': int(qid), 'name': q.get('name', str(qid)), 'level': q.get('level', 1), 'kinds': q.get('kinds', []),
            'source': 'main' if file == 'quests.json' else 'extra', 'conditions': [{'type': c['type'], 'target': c['target'], 'matches': c['matches'][:3]} for c in k],
            'rewards': q.get('rewards', []), 'off': bool(q.get('off')), 'new': int(qid) >= NEW_QUEST,
            'changed': DATA.build_path('quests', qid) in patch_count, 'event': bool(q.get('event')), 'pool': bool(q.get('pool'))}


def quests(did):
    w = read(did)
    patch_count = set(w['patches'].get('quests.json') or {}) | set(w['patches'].get('quest_extras.json') or {})
    return sorted((_quest_summary(qid, q, file, patch_count) for qid, (file, q) in _all_quests(did).items()), key=lambda g: (g['level'], g['id']))


def quest(did, qid):
    all_ = _all_quests(did)
    if str(qid) not in all_:
        raise WorldError(_('Quest not found.'))
    file, q = all_[str(qid)]
    base = raw(file)['quests'].get(str(qid))
    w = read(did)
    patch_count = set(w['patches'].get(file) or {})
    o = _quest_summary(qid, q, file, patch_count)
    o.update(previous=q.get('previous', []), conditions=conditions(q['root']), duration_sec=q.get('duration_sec'), title=q.get('title', ''), description=q.get('description', ''),
             standard={'level': base['level'], 'rewards': base.get('rewards', []), 'previous': base.get('previous', []),
                       'conditions': conditions(base['root'])} if base else None,
             names={str(x): all_[str(x)][1].get('name', str(x)) for x in q.get('previous', []) if str(x) in all_})
    return o


def save_quest(did, qid, changes):
    """The quest's editable fields: level, prerequisites, rewards, the conditions' target and match, closed, name (new quest only)."""
    all_ = _all_quests(did)
    if str(qid) not in all_:
        raise WorldError(_('Quest not found.'))
    file, q = all_[str(qid)]
    q = copy.deepcopy(q)
    d = changes or {}
    if 'level' in d:
        q['level'] = d['level']
    if 'previous' in d:
        q['previous'] = [int(x) for x in d['previous'] if str(x) in all_ and int(x) != int(qid)]
    if 'rewards' in d:
        q['rewards'] = d['rewards']
    if 'off' in d:
        if d['off']:
            q['off'] = True
        else:
            q.pop('off', None)
    if 'name' in d and int(qid) >= NEW_QUEST:
        q['name'] = ' '.join(str(d['name']).split())[:60] or q.get('name')
    for k in ('title', 'description'):
        if k in d:
            q[k] = d[k]
    if 'conditions' in d:
        new_ = {int(c['id']): c for c in d['conditions']}

        def walk(case):
            for el in case.get('modifier', []):
                c = el.get('condition') or {}
                if c.get('id') in new_:
                    y = new_[c['id']]
                    c['targetValue'] = _int(y.get('target', c.get('targetValue', 1)), 0, BIG)
                    if 'matches' in y and CONDITION.get(c['type']) in ('npc', 'map', 'item', 'ore'):
                        es = [map_match(x) if CONDITION[c['type']] == 'map' else str(x) for x in y['matches'] if str(x)]
                        c['matches'] = es or c['matches']
                    if 'map' in y:          # ON_MAP sub-condition: empty list -> on every map
                        c['subConditions'] = [s for s in c.get('subConditions', []) if s['type'] != SUB_MAP]
                        if y['map']:
                            c['subConditions'].append(_sub_map(c['id'], y['map']))
                q2 = el.get('questCase') or {}
                if q2.get('id'):
                    walk(q2)
        walk(q['root'])
    patch(did, file, DATA.build_path('quests', qid), q)


def map_match(x):
    """Map in a quest match: name "@1-1" (quest.maps_for resolves; patterns like "@own X-3" stay as they are), id as it is."""
    x = str(x)
    return x if x.startswith('@') or x.isdigit() else '@' + x


def _sub_map(cid, maps_):
    # the id is a 32-bit int on the wire: a new quest's condition (1.9e9+) gets an id in its own block of 100 (protocol.py clamped them all)
    return {'_': 'QuestConditionModule', 'id': cid * 10 + 7 if cid * 10 + 7 < 2 ** 31 else cid + 50,'matches': [map_match(x) for x in maps_], 'type': SUB_MAP,
            'displayType': SUB_MAP, 'targetValue': 0, 'mandatory': True,
            'state': {'_': 'QuestConditionStateModule', 'currentValue': 0, 'active': True, 'completed': False}, 'subConditions': []}


def _condition(cid, kind, matches, target, map_list=None):
    return {'_': 'QuestElementModule', 'questCase': {'_': 'QuestCaseModule', 'id': 0, 'active': False, 'mandatory': False, 'ordered': False,
                                                     'mandatoryCount': 0, 'modifier': []},
            'condition': {'_': 'QuestConditionModule', 'id': cid, 'matches': [str(x) for x in matches], 'type': kind, 'displayType': kind,
                          'targetValue': target, 'mandatory': True,
                          'state': {'_': 'QuestConditionStateModule', 'currentValue': 0, 'active': True, 'completed': False},
                          'subConditions': [_sub_map(cid, map_list)] if map_list else []}}


def new_quest(did, name, level, targets, rewards):
    """New quest: goals [{type: hunt|collect|exploring|sell|box|cargo, matches: [...], target, map: [...]}] unordered, all required.
    Its in-game title is the name (title; the client has no text for it, the plugin's QuestTexts patch shows it)."""
    if not targets:
        raise WorldError(_('Add at least one objective to the quest.'))
    all_ = _all_quests(did)
    qid = max([NEW_QUEST - 1] + [int(k) for k in all_ if int(k) >= NEW_QUEST]) + 1
    root_id = 1_900_000_000 + (qid - NEW_QUEST) * 100
    mods = []
    for i, x in enumerate(targets[:8]):
        if x.get('type') not in QUEST_TEMPLATES:
            raise WorldError(_('Unknown quest objective.'))
        kind = QUEST_TEMPLATES[x['type']][0]
        es = x.get('matches') or []
        if CONDITION[kind] in ('npc', 'item', 'ore', 'map') and not es:
            raise WorldError(_('Choose what to do for each objective.'))
        if CONDITION[kind] == 'map':
            es = [map_match(m) for m in es]
        mods.append(_condition(root_id + 1 + i, kind, es, _int(x.get('target', 1), 1, 10 ** 7), x.get('map') or None))
    q = {'name': ' '.join(str(name or '').split())[:60] or _('New quest'), 'level': _int(level or 1, 1, 40), 'priority': 500, 'kinds': [2],
         'icon': 0, 'previous': [], 'source': 'world', 'pvp': False,
         'root': {'_': 'QuestCaseModule', 'id': root_id, 'active': False, 'mandatory': True, 'ordered': False, 'mandatoryCount': len(mods),
                 'modifier': mods},
         'rewards': rewards or []}
    q['title'] = q['name']
    patch(did, 'quest_extras.json', DATA.build_path('quests', qid), q)
    return qid


# ---- shop and auction
_CATALOG = {}


def _shop_module():
    _server()                  # the server folder on the path
    import shop as SHP
    return SHP


def catalog():
    if 'k' not in _CATALOG:
        p = PTH.template('responses.json')
        if not p:
            _CATALOG['k'] = {}
        else:
            SHP = _shop_module()
            with open(p, encoding='utf8') as fh:
                _CATALOG['k'] = SHP.catalog(json.load(fh))
    return _CATALOG['k']


def shop(did):
    """The tabs' products with the world's change; the products the world added to a tab at the end of it (added: no standard price)."""
    product = world_data(did, 'shop')['products']
    out = {}
    for cat, its in catalog().items():
        out[cat] = [dict(it, world=product.get(it['lootId'])) for it in its]
    for loot, w in product.items():
        if w.get('category') in out and not any(it['lootId'] == loot for it in out[w['category']]):
            out[w['category']].append({'lootId': loot, 'price': w.get('price', 0), 'currency': w.get('currency', 'U'), 'fixed': False, 'added': True,
                                       'world': w})
    return out


def sellable_items():
    """The items the World Editor can add to the shop: the client's items the server can give on purchase and the shop does not have yet."""
    SHP, ist = _shop_module(), raw('client_items.json')['items']
    have = {it['lootId'] for its in catalog().values() for it in its}
    return sorted(l for l in ist if l not in have and SHP.Shop.contents(l, 1) is not None)


def auction(did):
    lot = world_data(did, 'social.json')['auction']['lots']
    base = raw('social.json')['auction']['lots']
    return {'lots': [{'loot': l[0], 'group': l[1], 'type': l[2], 'count': l[3], 'instant': l[4], 'price': l[5]} for l in lot],
            'changed': lot != base, 'default_count': len(base)}


def item_list():
    """The item picker's list: the client's items (client_items.json) + currencies."""
    ist = raw('client_items.json')['items']
    return sorted(set(ist) | {'currency_credits', 'currency_uridium', 'currency_honour', 'currency_experience'})


# ---- boxes and loot, galaxy gates, ores
def boxes(did):
    """Contents of bonus boxes (equal-probability rows) and keyed boxes (weighted reward table, maps, count)."""
    npc = world_data(did, 'npc.json')
    base = raw('npc.json')
    k = world_data(did, 'boxes.json')
    kb = raw('boxes.json')['boxes']
    out = []
    for kind, b in k['boxes'].items():
        if not b.get('reward'):                    # Battle Pass Box (per event), those whose contents are elsewhere
            continue
        out.append({'type': kind, 'name': b['name'], 'key': b['key'], 'maps': b['maps'], 'count': b['count'], 'renew_sec': b['renew_sec'],
                    'calendar': b.get('calendar'), 'reward': b['reward'], 'changed': b != kb.get(kind), 'spawns': bool(b['maps'] and b['count']),
                    # an event box (standard calendar): can be switched to "always" (calendar removed in the world)
                    'event': kb.get(kind, {}).get('calendar'), 'always': kb.get(kind, {}).get('calendar') is not None and b.get('calendar') is None})
    return {'bonus': npc['bonus_boxes'], 'bonus_4x': npc['bonus_box_4x'], 'bonus_changed': npc['bonus_boxes'] != base['bonus_boxes'],
            'bonus_4x_changed': npc['bonus_box_4x'] != base['bonus_box_4x'], 'boxes': out, 'classes': list(raw('boxes.json')['maps']),
            'open_sec': world_data(did, 'boxes.json').get('open_sec', 3), 'open_sec_default': raw('boxes.json').get('open_sec', 3)}


def _chance_rows(rows, base_rows):
    """The lucky reward rows for the editor: each with the index of its standard row ('std', None for a row the world added). A standard row is found
    by its fields other than the edited probability and count."""
    shape = lambda e: json.dumps({k: v for k, v in e.items() if k not in ('probability', 'count')}, sort_keys=True)
    free = [(i, shape(e)) for i, e in enumerate(base_rows)]
    out = []
    for x in rows:
        s = shape(x)
        hit = next((p for p in free if p[1] == s), None)
        if hit:
            free.remove(hit)
        out.append({'item': x['item'], 'count': x.get('count'), 'probability': x.get('probability', 0), 'package': x['item'] == 'ore_pack',
                    'std': hit[0] if hit else None})
    return out


def deliverable_items():
    """The client's items the server can give (shop purchase, gate reward ...): the World Editor's item pickers."""
    SHP, ist = _shop_module(), raw('client_items.json')['items']
    return sorted(l for l in ist if SHP.Shop.contents(l, 1) is not None)


# the gates' pictures (user request 2026-11-23: "add pictures of all gates"): the portal of the gate's design (its 'portal' id), from Dark
# Dominion's portal sheets (ui/images/gates/portal_<id>.png, the 'normal' frame); a design with none here shows the client's own picture
# from its image dump: a Galaxy Gate's window art (GalaxyGate atlas gate_<uid>), an event gate's top-menu icon of its event
GATE_PICTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui', 'images', 'gates')
EVENT_GATE_ICON = {'plutus_easy': 'plutus', 'plutus': 'plutus', 'vortex': 'curcubitor', 'birthday': 'birthday_2025', 'quarantine': 'spaceplague',
                   'invasion': 'invasion', 'permafrost': 'frozen_labyrinth', 'breach_easy': 'frozen_labyrinth', 'breach': 'frozen_labyrinth',
                   'start': 'npc_event'}


def _gate_picture(portal):
    p = 'portal_%s.png' % portal
    return 'images/gates/' + p if portal is not None and os.path.isfile(os.path.join(GATE_PICTURES, p)) else None


def _waves_out(key, waves, base_waves):
    # count: what the wave spawns (its subgroups), not the alien's 'count' field: an event gate's is often 1 (see _clean_waves)
    return [{'name': w['name'], 'alien_spawns': [{'type': a['type'], 'name': a.get('display_name') or a.get('name'), 'count': wave_total(w, i) or a['count'], 'hp': a['hp'],
                                                 'changed_kind': base_waves is not None and n < len(base_waves) and i < len(base_waves[n]['alien_spawns'])
                                                 and a['type'] != base_waves[n]['alien_spawns'][i]['type'],
                                                 'fixed': bool(a.get('permanent')) or a['type'] == 'player',
                                                 'shield': a['shield'], 'damage': a['damage'], 'speed': a['speed'], 'permanent': bool(a.get('permanent')),
                                                 'min_value': sum(1 for grp in w['groups'] for j, _ in grp if j == i),
                                                 'icon': npc_icon(a['type'], {})}
                                                for i, a in enumerate(w['alien_spawns'])]} for n, w in enumerate(waves)]


def gates(did):
    """The World Editor's gates: the Galaxy Gates (gates.json) and the event gates (event_gates.json), each with its picture."""
    k = world_data(did, 'gates.json')['gates']
    kb = raw('gates.json')['gates']
    out = []
    for key, g in k.items():
        o = g['reward']
        out.append({'key': key, 'kind': 'gg', 'uid': g.get('uid'), 'name': g['name'], 'part': g['part'], 'hp': g['hp'], 'changed': g != kb.get(key),
                    'pic': _gate_picture(g.get('picture', g.get('portal'))), 'sprites': ['gate_%s' % g.get('uid'), 'ggBuilder_normal'],
                    'reward': {x: o.get(x) for x in GATE_REWARD if x in o}, 'ammunition': o.get('ammunition') or {},
                    'chance': _chance_rows(o.get('chance', []), kb.get(key, {}).get('reward', {}).get('chance', [])),
                    'standard': {'part': kb[key]['part'], 'hp': kb[key]['hp'], 'reward': {x: kb[key]['reward'].get(x) for x in GATE_REWARD}} if key in kb else None,
                    'waves': _waves_out(key, g['waves'], kb[key]['waves'] if key in kb else None)})
    ek, eb = world_data(did, 'event_gates.json')['gates'], raw('event_gates.json')['gates']
    for key, g in ek.items():
        o = g.get('reward') if isinstance(g.get('reward'), dict) else {}
        b = eb.get(key) or {}
        br = b.get('reward') if isinstance(b.get('reward'), dict) else {}
        out.append({'key': key, 'kind': 'event', 'uid': g.get('uid'), 'name': g['name'], 'event': g.get('event'), 'hp': g.get('hp', 1),
                    'changed': g != eb.get(key), 'pic': _gate_picture(g.get('portal')),
                    'sprites': ['%s_normal' % EVENT_GATE_ICON.get(key, 'ggBuilder'), 'ggBuilder_normal'],
                    'reward': {x: o.get(x, 0) for x in EVENT_GATE_REWARD},
                    'items': [[str(x[0]), x[1]] for x in o.get('items') or [] if isinstance(x, list) and len(x) >= 2],
                    'chance': [{'item': str(x[0]), 'count': x[1], 'probability': x[2]} for x in o.get('chance') or [] if isinstance(x, list) and len(x) >= 3],
                    'standard': {'hp': b.get('hp', 1), 'reward': {x: br.get(x, 0) for x in EVENT_GATE_REWARD}} if b else None,
                    'waves': _waves_out(key, g.get('waves') or [], b.get('waves'))})
    return out


def ores(did, mid):
    """The map's ores: the map class's if there is no map-specific value (world); types and respawn time."""
    H = _server()
    c = world_data(did, 'items.json')['ores']
    name, klass = map_name(mid), H.map_class(int(mid))
    special = c['maps'].get(name) if name != klass else None
    return {'count': special if special is not None else c['maps'].get(klass, {}), 'special': special is not None, 'class_name': klass, 'name': name,
            'kinds': c['kinds'], 'renew_sec': c['respawn_sec'], 'respawn_default': raw('items.json')['ores']['respawn_sec'],
            'route': DATA.build_path('ores', 'maps', name)}


# ---- in-game quest texts (plugin: GorevMetinleri.cs)
TEXT_FILE = os.path.join('BepInEx', 'openorbit', 'quest_texts.json')


def _quest_text(q):
    """A quest's texts for the game: {title, description} as written and, for one written in Russian, 'i18n' {lang: {title, description}} in
    the panel's other languages (quest_i18n.py, 2026-12-06; the plugin's QuestTexts.cs picks the client's language)."""
    m = {k: q[k] for k in ('title', 'description') if q.get(k)}
    if m:
        import quest_i18n as QI
        tr = QI.i18n(m.get('title'), m.get('description'))
        if tr:
            m['i18n'] = tr
    return m


def quest_texts(did):
    """The titles and descriptions to show in the game for the world's quests: {"<quest>": {title, description, i18n}}."""
    out = {}
    for qid, (_, q) in _all_quests(did).items():
        m = _quest_text(q)
        if m:
            out[qid] = m
    return out


def write_texts(client, did):
    """PLAY: the world's quest texts into the client's BepInEx folder. The standard world gets the game data's own texts (the Dark Dominion
    quests from level 20, which the client has no text for; 2026-11-27), never a previous world's (it plays without the draft's patches)."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    if did and did != STANDARD and var(did):
        m = quest_texts(did)
    else:
        m = {qid: t for name in ('quests.json', 'quest_extras.json') for qid, q in raw(name)['quests'].items()
             for t in [_quest_text(q)] if t}
    _write_file(os.path.join(client, TEXT_FILE), m)
    return len(m)


# ---- the custom maps' look in the game (plugin: MapLooks.cs)
LOOK_FILE = os.path.join('BepInEx', 'openorbit', 'custom_maps.json')
LOOK_PICTURES = os.path.join('BepInEx', 'openorbit', 'backgrounds')
GATE_DOORS = os.path.join('BepInEx', 'openorbit', 'gates')


def write_gate_pictures(client):
    """PLAY: the door pictures of the gates the client has none of (plugin GateTwelve.cs: the Hermes Gate as the Galaxy Gates window's 12th
    gate) -> BepInEx/openorbit/gates/<gate>.png; copied only when changed -> the number copied. A gate's own window picture
    (ui/images/gates/door_<gate>.png: the Hermes Gate's is Dark Dominion's GG window art, 400 x 400) comes first; the portal picture
    (96 x 96, live 2026-11-28 hardly visible on the window's dark door background) only without one."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    n = 0
    for key, g in DATA_GATES().items():
        if not g.get('panel_only'):
            continue
        a = os.path.join(GATE_PICTURES, 'door_%s.png' % key)
        if not os.path.isfile(a):
            a = os.path.join(GATE_PICTURES, 'portal_%s.png' % g.get('picture', g.get('portal')))
        if not os.path.isfile(a):
            continue
        b = os.path.join(client, GATE_DOORS, key + '.png')
        os.makedirs(os.path.dirname(b), exist_ok=True)
        if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b):
            with open(a, 'rb') as fa, open(b + '.tmp', 'wb') as fb:
                fb.write(fa.read())
            os.replace(b + '.tmp', b)
            n += 1
    return n


def DATA_GATES():
    return raw('gates.json').get('gates') or {}


def write_map_looks(client, did):
    """PLAY: the world's custom maps' names and backgrounds into the client's BepInEx folder: custom_maps.json
    {"<map id>": {"name", "level", "background", "hex", "galaxy", "links"}} and the pictures (data/backgrounds) next to it. The plugin shows the name
    (jump, minimap, map window), draws the picture instead of the client map id's own, and puts the map's hexagon (hex_<picture>.png) on the galaxy
    map window at 'galaxy', with lines to 'links' (the maps of its entries). A picture is copied only when it changed."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    # the standard world plays without the draft's patches (the draft's custom maps are not in the game)
    D = custom_data(did) if did and did != STANDARD and var(did) else raw('custom_maps.json')
    src, dst = os.path.join(DATA.DATA, 'backgrounds'), os.path.join(client, LOOK_PICTURES)

    def copy(pic):
        if not (pic and re.fullmatch(r'[\w.-]+\.(jpg|png)', pic) and os.path.isfile(os.path.join(src, pic))):
            return None
        os.makedirs(dst, exist_ok=True)
        a, b = os.path.join(src, pic), os.path.join(dst, pic)
        if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b) or os.path.getmtime(a) > os.path.getmtime(b):
            with open(a, 'rb') as fa, open(b + '.tmp', 'wb') as fb:
                fb.write(fa.read())
            os.replace(b + '.tmp', b)
        return pic

    out = {}
    for mid, spec in (D.get('maps') or {}).items():
        m = {'name': str(spec.get('name', mid)), 'level': int(spec.get('level', D.get('min_level', 23)))}
        pic = copy(spec.get('background'))
        if pic:
            m['background'] = pic
            hexa = copy('hex_' + os.path.splitext(pic)[0] + '.png')
            if hexa:
                m['hex'] = hexa
        g = spec.get('galaxy')
        if isinstance(g, list) and len(g) == 2:
            m['galaxy'] = [float(g[0]), float(g[1])]
            m['links'] = [int(e['from']) for e in spec.get('entries') or [] if 'from' in e]
        out[mid] = m
    # the maps of the gates the client does not have (Hermes Gate on the client's unused gate map 56, 2026-11-27): its name and picture
    for g in (world_data(did, 'gates.json')['gates'] if did and var(did) else raw('gates.json')['gates']).values():
        if g.get('panel_only') and g.get('look'):
            for mid in g.get('maps') or []:
                if str(mid) not in out:
                    m = {'name': str(g['name']), 'level': 0}
                    pic = copy(g['look'])
                    if pic:
                        m['background'] = pic
                    out[str(mid)] = m
    _write_file(os.path.join(client, LOOK_FILE), out)
    return len(out)


# ---- item upgrades to 30 levels (user request 2026-11-27; plugin: LegacyUpgrade.cs, server upgrades.table_rows)
UPGRADE_FILE = os.path.join('BepInEx', 'openorbit', 'upgrade_levels.json')
UPGRADE_CURRENCIES = ('credits', 'uridium')


def upgrades(did):
    """The World Editor's Upgrades section: the highest level, and per upgrade class of the client its items, currency, price and time of
    level 1 (level n: n x), materials per level, the total to the top level and the standard values."""
    import upgrades as UPG
    d, std = world_data(did, 'upgrade_levels.json'), raw('upgrade_levels.json')
    rows = UPG.table_rows(d)
    out = []
    for k, c in d['classes'].items():
        s = std['classes'].get(k) or {}
        total = {}
        for r in rows.get(k, []):
            for l, n in r['cost'].items():
                total[l] = total.get(l, 0) + n
        out.append({'key': k, 'items': list(UPG.UP.get(k, {}).get('items', [])), 'currency': c['currency'], 'price': c['price'],
                    'time_sec': c['time_sec'], 'materials': [list(x) for x in c.get('materials') or []],
                    'standard': {x: s.get(x) for x in ('currency', 'price', 'time_sec', 'materials')}, 'changed': c != s,
                    'total': total, 'total_sec': sum(r['duration_sec'] for r in rows.get(k, [])), 'steps': len(rows.get(k, []))})
    return {'max_level': d['max_level'], 'max_standard': std['max_level'], 'classes': out}


def _clean_upgrades(route, v):
    """An upgrade_levels.json patch from the World Editor -> the clean value (ValueError & co. for a broken one)."""
    std = raw('upgrade_levels.json')
    part = route.strip('/').split('/')
    if part == ['max_level']:
        return _int(v, 2, 60)
    s = std['classes'][part[1]]
    cur = str(v.get('currency') or s['currency'])
    if cur not in UPGRADE_CURRENCIES:
        raise ValueError('currency')
    mats = []
    for x in v.get('materials') or []:
        loot, n = str(x[0]), _int(x[1], 0, UPGRADE_MAX)
        if n > 0 and re.fullmatch(r'resource_[a-z0-9_.-]+', loot) and loot not in [m[0] for m in mats]:          # materials: resources (ores too)
            mats.append([loot, n])
    return dict(s, currency=cur, price=_int(v.get('price', s['price']), 0, UPGRADE_MAX), time_sec=_int(v.get('time_sec', s['time_sec']), 0, 10 ** 7),
                materials=mats[:10])


# an upgrade price / material per level: no 32-bit cap since 2026-11-27 (user request: "что бы макс число небыло 2.14 лярда"); the client's
# recipe keeps at most 2,147,483,647 per step, the plugin's cells (CostCells.cs) show the real amount and the server charges it
UPGRADE_MAX = 10 ** 15


def waited(sec, wait):
    """A time with the save's waiting multiplier, as the game server's settings.duration computes it (at least 1 s unless the multiplier is 1)."""
    sec = int(sec or 0)
    return sec if wait == 1.0 else max(1, int(round(sec * wait)))


def write_upgrade_levels(client, did, wait=1.0):
    """PLAY: the world's upgrade steps into the client's BepInEx folder: {"max_level": n, "classes": {class: [{"cost": [[loot, n]], "sec": n,
    "skip": [[loot, n]]}]}, "targets": {class: [loot]}, "hp_buffs": {loot: {"hp": % per level, "shield": % per level}}}; the plugin gives
    the client's Assembly recipes these steps and the items' upgrade traits this maximum.
    sec is the step's time with the save's waiting multiplier (wait: the 'Crafting and waiting times › Item upgrades' value), so the window
    shows what the server waits."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    import upgrades as UPG
    t = world_data(did, 'upgrade_levels.json') if did and var(did) else raw('upgrade_levels.json')
    rows = UPG.table_rows(t)
    out = {'max_level': int(t.get('max_level', 30)),
           'classes': {k: [{'cost': [[l, int(n)] for l, n in r['cost'].items()], 'sec': waited(r['duration_sec'], wait),
                            'skip': [[l, int(n)] for l, n in (r.get('jump_to') or {}).items()]} for r in v]
                       for k, v in rows.items() if k in (t.get('classes') or {})},
           # items the client's own recipes leave out (extra_items, UGS-HP01 2026-12-05): the plugin adds them to the recipe's Targets
           'targets': {k: [str(l) for l in v] for k, v in (t.get('extra_items') or {}).items() if v}}
    # the Upgrade tab's hit points line (plugin UpgradeHpBuff.cs; user request 2026-12-05, UGS-HP01 +0.1% per level next to the shield's
    # +1.0%): per generator the world's HP share per level in percent and its shield percent per level, the line follows the shield line
    gens = (world_data(did, 'items.json') if did and var(did) else raw('items.json'))['shield_generators']
    client_items = raw('client_items.json')['items']
    out['hp_buffs'] = {}
    for loot, g in gens.items():
        step = float(g.get('hp_bonus_level') or 0)
        shield = next((u['percent'] for u in (client_items.get(loot) or {}).get('upgrade', []) if u.get('type') == 'GENERATOR_SHIELD_UPGRADE'), 0)
        if step > 0 and shield > 0 and loot in UPG.UP_OF:
            out['hp_buffs'][loot] = {'hp': round(step * 100, 4), 'shield': shield}
    _write_file(os.path.join(client, UPGRADE_FILE), out)
    return len(out['classes'])


# ---- Dark Dominion's reactors (plugin: ReactorVisual.cs, ReactorWindow.cs; server reactors.py)
REACTOR_PICTURES = os.path.join('BepInEx', 'openorbit', 'reactors')


def write_reactor_pictures(client):
    """PLAY: server/data/reactors (the map atlases <type>Reactor.png + .json, the research and cargo generator icons) into the client's
    BepInEx folder; a file is copied only when it changed -> the number copied."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    src, dst = os.path.join(DATA.DATA, 'reactors'), os.path.join(client, REACTOR_PICTURES)
    if not os.path.isdir(src):
        return 0
    os.makedirs(dst, exist_ok=True)
    n = 0
    for name in os.listdir(src):
        a, b = os.path.join(src, name), os.path.join(dst, name)
        if not (os.path.isfile(a) and re.fullmatch(r'[\w.+-]+\.(png|json)', name)):
            continue
        if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b) or os.path.getmtime(a) > os.path.getmtime(b):
            with open(a, 'rb') as fa, open(b + '.tmp', 'wb') as fb:
                fb.write(fa.read())
            os.replace(b + '.tmp', b)
            n += 1
    return n


# ---- item pictures the client has none of (user request 2026-12-05: UGS-HP01 had no icon in the editor or the game): the panel shows
# ui/images/items/<sprite>.png itself (panel.js OWN_ICONS), the plugin (MissingIcons.cs) gives the game the copy in BepInEx/openorbit/item_icons
ITEM_ICONS = os.path.join('BepInEx', 'openorbit', 'item_icons')
ITEM_ICON_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui', 'images', 'items')


def write_item_icons(client):
    """PLAY: the panel's item pictures (<sprite name>.png, e.g. ugs-hp01_100x100.png) into the client's BepInEx folder; a file is copied only
    when it changed -> the number copied."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')) or not os.path.isdir(ITEM_ICON_SOURCE):
        return 0
    dst = os.path.join(client, ITEM_ICONS)
    os.makedirs(dst, exist_ok=True)
    n = 0
    for name in os.listdir(ITEM_ICON_SOURCE):
        a, b = os.path.join(ITEM_ICON_SOURCE, name), os.path.join(dst, name)
        if not (os.path.isfile(a) and re.fullmatch(r'[\w.+-]+\.png', name)):
            continue
        if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b) or os.path.getmtime(a) > os.path.getmtime(b):
            with open(a, 'rb') as fa, open(b + '.tmp', 'wb') as fb:
                fb.write(fa.read())
            os.replace(b + '.tmp', b)
            n += 1
    return n


# ---- Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop (server dd_events.py; the panel's Event Center page, plugin EventWindow.cs)
DD_EVENT_PICTURES = os.path.join('BepInEx', 'openorbit', 'ddevents')
DD_EVENT_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui', 'images', 'ddevents')     # the page uses the same files
DD_TICKETS = ('BlueTicket', 'GreenTicket', 'RedTicket', 'YellowTicket')
DD_PRODUCT_MODES = ('each', 'batch', 'once')
# given though no shop sells them: DD's Extra Energy (shop.reward: gate energy) and the currencies (a Spaceball goal box's uridium and
# credits; world.grant_loot / shop.prize take them)
DD_EXTRA_ITEMS = ('resource_extra-energy', 'currency_credits', 'currency_uridium', 'currency_experience', 'currency_honour')


def dd_items():
    """The items a H.I.T.A.C. reward / a Fanshop product may be: what the server can give + DD's extra energy."""
    return sorted(set(deliverable_items()) | set(DD_EXTRA_ITEMS))


def write_ddevent_pictures(client):
    """PLAY: the tickets, the Spaceball coin and the generator picture (panel/ui/images/ddevents) into the client's BepInEx folder for the
    plugin's window; a file is copied only when it changed -> the number copied."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')) or not os.path.isdir(DD_EVENT_SOURCE):
        return 0
    dst = os.path.join(client, DD_EVENT_PICTURES)
    os.makedirs(dst, exist_ok=True)
    n = 0
    for name in os.listdir(DD_EVENT_SOURCE):
        a, b = os.path.join(DD_EVENT_SOURCE, name), os.path.join(dst, name)
        if not (os.path.isfile(a) and re.fullmatch(r'[\w.+-]+\.png', name)):
            continue
        if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b) or os.path.getmtime(a) > os.path.getmtime(b):
            with open(a, 'rb') as fa, open(b + '.tmp', 'wb') as fb:
                fb.write(fa.read())
            os.replace(b + '.tmp', b)
            n += 1
    return n


def dd_events(did):
    """The Events section's H.I.T.A.C. and Spaceball Fanshop tabs: the world's tables and rules, the standard ones beside them."""
    d, std = world_data(did, 'dd_events.json'), raw('dd_events.json')
    tickets = [{'key': t, 'name': (d['tickets'][t].get('name') or {}), 'img': d['tickets'][t].get('img', t + '.png'),
                'rewards': d['tickets'][t].get('rewards') or [], 'standard': (std['tickets'].get(t) or {}).get('rewards') or [],
                'changed': d['tickets'][t] != std['tickets'].get(t)} for t in DD_TICKETS if t in d.get('tickets', {})]
    rules = {k: d.get(k) for k in ('hitac_boxes', 'spaceball_coins', 'spaceball_box', 'owned_ship_uridium')}
    rules_std = {k: std.get(k) for k in rules}
    return {'tickets': tickets, 'products': d['shop']['products'], 'products_standard': std['shop']['products'],
            'products_changed': d['shop']['products'] != std['shop']['products'], 'rules': rules, 'rules_standard': rules_std,
            'rules_changed': rules != rules_std, 'coin_img': d['shop'].get('coin_img', 'Spaceball_coin.png')}


def _clean_dd_events(route, v):
    """A dd_events.json patch from the World Editor: a ticket's reward table, the Fanshop's product list or a drop rule -> the clean value."""
    items = set(dd_items())
    num = lambda x, lo, hi, cast=int: max(lo, min(hi, cast(x)))
    part = route.strip('/').split('/')
    if part[0] == 'tickets':
        if not isinstance(v, dict) or not isinstance(v.get('rewards'), list) or not 1 <= len(v['rewards']) <= 60:
            raise ValueError('rewards')
        rows = []
        for r in v['rewards']:
            if not isinstance(r, dict) or str(r.get('loot')) not in items:
                raise ValueError('reward item')
            lo = num(r.get('min', 1), 1, BIG)
            rows.append({'loot': str(r['loot']), 'chance': round(num(r.get('chance', 0), 0.0, 100.0, float), 4), 'min': lo,
                         'max': num(r.get('max', lo), lo, BIG)})
        if not any(r['chance'] > 0 for r in rows):
            raise ValueError('every chance is 0: the generator could not give anything')
        out = dict(raw('dd_events.json')['tickets'][part[1]], rewards=rows)
        return out
    if part == ['shop', 'products']:
        if not isinstance(v, list) or len(v) > 100:
            raise ValueError('products')
        out, keys = [], set()
        for x in v:
            if not isinstance(x, dict) or str(x.get('loot')) not in items or x.get('mode') not in DD_PRODUCT_MODES:
                raise ValueError('product')
            key = re.sub(r'[^\w-]', '', str(x.get('key') or x['loot']))[:40] or 'item'
            while key in keys:
                key += '_'
            keys.add(key)
            row = {'key': key, 'loot': str(x['loot']), 'mode': x['mode'], 'coins': num(x.get('coins', 1), 0, BIG)}
            if x['mode'] == 'batch':
                row['per'] = num(x.get('per', 100), 1, 10 ** 6)
            out.append(row)
        return out
    if part == ['hitac_boxes']:
        return {'per_kill': num(v.get('per_kill', 3), 0, 50), 'multiplier_max': num(v.get('multiplier_max', 256), 1, 100000),
                'life_sec': num(v.get('life_sec', 300), 10, 86400), 'spread': num(v.get('spread', 250), 0, 3000)}
    if part == ['spaceball_coins']:
        pb = v.get('per_box') or [3, 9]
        lo = num(pb[0], 0, 10 ** 6)
        return {'boxes': num(v.get('boxes', 30), 0, 1000), 'per_box': [lo, num(pb[1] if len(pb) > 1 else lo, lo, 10 ** 6)]}
    if part == ['spaceball_box']:                    # what each goal box holds besides the coins, how long it lasts, how far from the goal
        rad = v.get('radius') or [100, 900]
        r0 = num(rad[0], 0, 3000)
        rows = []
        for x in v.get('contents') or []:
            if not isinstance(x, dict) or str(x.get('loot')) not in items:
                raise ValueError('box item')
            lo = num(x.get('min', 1), 1, BIG)
            rows.append({'loot': str(x['loot']), 'min': lo, 'max': num(x.get('max', lo), lo, BIG),
                         'chance': round(num(x.get('chance', 100), 0.0, 100.0, float), 4)})
        if len(rows) > 20:
            raise ValueError('box contents')
        return dict(raw('dd_events.json')['spaceball_box'], life_sec=num(v.get('life_sec', 45), 10, 3600),
                    radius=[r0, num(rad[1] if len(rad) > 1 else r0, r0, 5000)], contents=rows)
    if part == ['owned_ship_uridium']:
        return num(v, 0, BIG)
    raise ValueError(route)


# ---- Dark Dominion's reactors (server reactors.py / reactor_world.py, the plugin's ReactorWindow; user request 2026-11-24: "добавь в
# панели редактирование вкладки Реакторы ... цен и добычу и вместимость и уровень доступа, короче чтоб смог редактировать все"): every
# number of data/reactors.json the game reads - the reactors' prices, delivery hours and pilot levels, the level table (hit points, shield,
# damage, production per minute, cargo, repair and upgrade uridium, the Reactor Overall research a level needs), the cargo generators, the
# six research lines, the slots, maps, cooldowns, the reactors' fire and the bots' reactors. Names, pictures and texts stay the game's.
RX_TYPES = ('xeno', 'sep', 'osm')
RX_GEMS = ('gem_xi', 'gem_ac', 'gem_acc', 'gem_ac_plus')
RX_COSTS = ('resource_ore_prometium', 'resource_ore_endurium', 'resource_ore_terbium', 'resource_ore_prometid', 'resource_ore_duranium',
            'resource_ore_promerium', 'resource_ore_xenomit', 'resource_ore_seprom', 'resource_ore_osmium', 'currency_credits', 'currency_uridium')
# a level's numbers and their highest values (a reactor is an alien on the map: its hit points go in 64-bit fields, its shield in 32-bit
# ones scaled when bigger: server/fit32.py; the shield stopped at 2,147,483,647 before 2026-11-28)
RX_LEVEL = {'hitpoints': (1, BIG), 'shield': (0, BIG), 'damage': (0, 100_000_000), 'rate': (0, 100_000_000),
            'cargo': (0, BIG), 'repair': (0, BIG), 'upgrade': (0, BIG), 'overall_xeno': (0, 1000), 'overall_other': (0, 1000)}
RX_RULES = ('slots', 'allowed_maps', 'place', 'collect_cooldown_sec', 'npc', 'bots', 'log_max')


def reactors(did):
    """The Reactors section: the world's values with the standard ones beside them, the maps a reactor may stand on, the price resources."""
    d, std = world_data(did, 'reactors.json'), raw('reactors.json')
    tpick = lambda x: {k: x[k] for k in ('pilot_level', 'order', 'buy')}
    gpick = lambda x: {k: x[k] for k in ('capacity', 'pilot_level', 'sell', 'order', 'buy')}
    types = [dict(tpick(d['types'][k]), key=k, name=d['types'][k]['name'], loot=d['types'][k]['loot'], resource=d['types'][k]['resource'],
                  standard=tpick(std['types'][k]), changed=d['types'][k] != std['types'][k]) for k in RX_TYPES]
    gems = [dict(gpick(d['gems'][k]), key=k, name=d['gems'][k]['name'], icon=d['gems'][k].get('icon'), standard=gpick(std['gems'][k]),
                 changed=d['gems'][k] != std['gems'][k]) for k in RX_GEMS]
    research = [{'key': k, 'name': x['name'], 'description': x['description'], 'icon': x.get('icon'), 'max': x['max'], 'levels': x['levels'],
                 'standard': std['research'][k]['levels'], 'changed': x != std['research'][k]} for k, x in d['research'].items()]
    rules, rules_std = {k: d[k] for k in RX_RULES}, {k: std[k] for k in RX_RULES}
    H = _server()
    custom = H.custom_layout(custom_data(did))[0]
    ids = sorted({int(m) for m in d['allowed_maps']} | set(H.NAMES) | {int(m) for m in custom})
    return {'types': types, 'levels': d['levels'], 'levels_standard': std['levels'], 'levels_changed': d['levels'] != std['levels'],
            'gems': gems, 'research': research, 'rules': rules, 'rules_standard': rules_std, 'rules_changed': rules != rules_std,
            'maps': [[str(m), map_name(m, did)] for m in ids], 'costs': list(RX_COSTS)}


def _rx_price(v):
    """{lootId: count}: the price resources (RX_COSTS), whole numbers, the zero rows dropped; at most 8 rows."""
    if not isinstance(v, dict) or len(v) > 8:
        raise ValueError('price')
    out = {}
    for k, n in v.items():
        if str(k) not in RX_COSTS:
            raise ValueError('price resource %s' % k)
        n = _int(n, 0, 10 ** 12)
        if n:
            out[str(k)] = n
    return out


def _rx_num(x, lo, hi, places=None):
    """A float within lo..hi (rounded to places); a whole value stays an int (the standard's form, so an unchanged save equals it)."""
    f = max(lo, min(hi, float(x)))
    f = round(f, places) if places is not None else f
    return int(f) if f == int(f) and isinstance(lo, int) else f


def _clean_reactors(route, v):
    """A reactors.json patch from the World Editor -> the clean value (ValueError & co. for a broken one)."""
    std = raw('reactors.json')
    part = route.strip('/').split('/')
    order = lambda o: {'cost': _rx_price(o['cost']), 'hours': _rx_num(o['hours'], 0, 10000, 3)}
    if part[0] == 'types':
        out = copy.deepcopy(std['types'][part[1]])
        out.update(pilot_level=_int(v['pilot_level'], 1, 100), order=order(v['order']), buy=_rx_price(v['buy']))
        return out
    if part == ['levels']:
        if not isinstance(v, list) or len(v) != len(std['levels']):
            raise ValueError('levels')
        return [dict({'level': i + 1}, **{k: _int(x.get(k, s[k]), lo, hi) for k, (lo, hi) in RX_LEVEL.items()})
                for i, (x, s) in enumerate(zip(v, std['levels']))]
    if part[0] == 'gems':
        out = copy.deepcopy(std['gems'][part[1]])
        out.update(capacity=_int(v['capacity'], 0, BIG), pilot_level=_int(v['pilot_level'], 1, 100), sell=_int(v['sell'], 0, BIG),
                   order=order(v['order']), buy=_rx_price(v['buy']))
        return out
    if part[0] == 'research':
        out = copy.deepcopy(std['research'][part[1]])
        rows = v.get('levels') if isinstance(v, dict) else None
        if not isinstance(rows, list) or len(rows) != len(out['levels']):
            raise ValueError('research levels')
        for b, x in zip(out['levels'], rows):
            b.update(pilot_level=_int(x['pilot_level'], 1, 100), seconds=_int(x['seconds'], 0, 10 ** 8), cost=_rx_price(x['cost']),
                     bonus=_rx_num(x['bonus'], 0.0, 1000.0, 4))
        return out
    if part == ['slots']:
        return _int(v, 1, 10)
    if part == ['allowed_maps']:
        if not isinstance(v, list):
            raise ValueError('maps')
        return [str(m) for m in sorted({_int(m, 1, 10 ** 6) for m in v})]
    if part == ['place']:
        return {'cooldown_sec': _int(v['cooldown_sec'], 0, 86400), 'offset': _int(v['offset'], 0, 5000)}
    if part == ['collect_cooldown_sec']:
        return _int(v, 0, 3600)
    if part == ['npc']:
        return dict(std['npc'], range=_int(v['range'], 0, 10000), shot_interval_sec=_rx_num(v['shot_interval_sec'], 0.1, 60.0, 3),
                    hit=_rx_num(v['hit'], 0.0, 1.0, 4))
    if part == ['bots']:
        per = v['per_map']
        if not isinstance(per, list) or not 1 <= len(per) <= 20:
            raise ValueError('bots per map')
        lo = _int(v['levels'][0], 1, len(std['levels']))
        flo = _rx_num(v['filled'][0], 0.0, 1.0, 3)
        rw = v.get('reward_per_level') or {}
        return {'per_map': [_int(x, 0, 10) for x in per], 'levels': [lo, _int(v['levels'][1], lo, len(std['levels']))],
                'filled': [flo, _rx_num(v['filled'][1], flo, 1.0, 3)], 'respawn_sec': _int(v['respawn_sec'], 0, 7 * 86400),
                'attack_chance_per_sec': _rx_num(v['attack_chance_per_sec'], 0.0, 1.0, 4),
                'reward_per_level': {k: _int(rw.get(k, 0), 0, BIG) for k in ('ep', 'honor', 'credits', 'uridium')}}
    if part == ['log_max']:
        return _int(v, 1, 500)
    raise ValueError(route)


# ---- Spaceball (server spaceball.py, data/extra_events.json "spaceball"; user request 2026-11-24: "редактирование спейсбола по типу бонуса
# для корп после победы и количество ящиков после забивания голов"): the day winner's company bonus (any bonus the game applies, for
# bonus_hours), OpenOrbit's prize boxes of a goal (one box per row) and how long they stay. Dark Dominion's goal boxes: dd_events.json.
SB_BONUS = ('ep', 'honor', 'credits', 'ore_price', 'bonus_box', 'speed', 'laser', 'rocket', 'hp', 'shield', 'repair', 'cargo')
SB_KEYS = ('company_bonus', 'bonus_hours', 'prizes', 'box_life_sec')


def spaceball(did):
    d, std = world_data(did, 'extra_events.json')['spaceball'], raw('extra_events.json')['spaceball']
    return dict({k: d.get(k) for k in SB_KEYS}, standard={k: std.get(k) for k in SB_KEYS}, bonus_types=list(SB_BONUS),
                changed={k: d.get(k) != std.get(k) for k in SB_KEYS})


def _clean_spaceball(route, v):
    """An extra_events.json /spaceball/... patch -> the clean value."""
    part = route.strip('/').split('/')
    if part == ['spaceball', 'company_bonus']:
        if not isinstance(v, dict) or len(v) > len(SB_BONUS):
            raise ValueError('bonus')
        out = {}
        for k, x in v.items():
            if k not in SB_BONUS:
                raise ValueError('bonus type %s' % k)
            out[k] = round(max(-0.9, min(10.0, float(x))), 4)
        return out
    if part == ['spaceball', 'bonus_hours']:
        return _int(v, 1, 720)
    if part == ['spaceball', 'box_life_sec']:
        return _int(v, 10, 3600)
    if part == ['spaceball', 'prizes']:
        # what the server can give, and the standard prizes (repair / jump vouchers come out of the boxes through world.grant_loot)
        items = set(dd_items()) | {str(x[0]) for x in raw('extra_events.json')['spaceball'].get('prizes', [])}
        if not isinstance(v, list) or len(v) > 60:
            raise ValueError('prizes')
        out = []
        for x in v:
            if not isinstance(x, (list, tuple)) or len(x) < 2 or str(x[0]) not in items:
                raise ValueError('prize item')
            out.append([str(x[0]), _int(x[1], 1, BIG)])
        return out
    raise ValueError(route)


# ---- events
def events(did):
    e = world_data(did, 'events.json')['events']
    events_raw = raw('events.json')['events']
    types = world_data(did, 'npc.json')['types']
    out = []
    for key, x in e.items():
        h = x.get('map')
        game_map = None
        if h:
            game_map = {'maps': h.get('maps', []), 'quota': h.get('quota', {}),
                      'alien_spawns': [{'type': a['type'], 'count': a['count'], 'name': (types.get(a['type'].replace('{x}', 'x2')) or types.get(a['type'].replace('{x}', 'x3')) or {}).get('name', a['type']),
                                     'icon': npc_icon(a['type'], types.get(a['type'].replace('{x}', 'x2')) or {})} for a in h.get('alien_spawns', [])],
                      'boss': {k: h['boss'][k] for k in ('count', 'duration_sec') if k in h['boss']} if h.get('boss') else None,
                      'selectable': event_classes(h, types)}
        kind = 'map' if h else 'yearly' if 'periods' in x else 'weekly'
        out.append({'key': key, 'name': x.get('name', key), 'type': kind, 'periods': [r[:2] for r in x.get('periods', [])] if 'periods' in x else None,
                    'days': x.get('days'), 'hours': x.get('hours'), 'world_status': x.get('world_status', 'calendar'), 'map': game_map,
                    'changed': x != events_raw.get(key)})
    return sorted(out, key=lambda x: ({'map': 0, 'yearly': 1, 'weekly': 2}[x['type']], x['name'].lower()))


# ---- rewards and economy
RANK_FORMULA = ('ep', 'honor', 'level', 'npc', 'quest', 'player', 'ship', 'day', 'friendly', 'death_by_enemy', 'death_by_radiation', 'phoenix')


def economy(did):
    lv, raw_levels = world_data(did, 'levels.json')['levels'], raw('levels.json')['levels']
    r, rb = world_data(did, 'ranks.json'), raw('ranks.json')
    return {'levels': lv, 'levels_default': raw_levels, 'formula': r['formula'], 'formula_default': rb['formula'], 'thresholds': r['thresholds'],
            'thresholds_default': rb['thresholds'], 'ranks': [x['name'] for x in r['ranks']],
            'log_disk': world_data(did, 'skills.json')['log_disk'], 'log_disk_default': raw('skills.json')['log_disk']}


# ---- weapons: laser ammo damage, rocket damage and cooldown
def weapons(did):
    """The laser fire interval (npc.json combat.laser_interval_sec, all lasers); laser ammo: damage multiplier (also against players / shield damage
    where the ammo has one) and the own cooldown of RSB-75 / RCB-140 (interval_sec); rockets: damage (also against players) and,
    for the special rockets, their own cooldown; the cooldown of the ordinary rockets (npc.json combat.rocket_cooldown_ms, the same for all of them).
    Each value with its standard. The game reads them when the server starts (world.py, player_combat.py, combat_items.py, pet.py, the bots)."""
    it, ib = world_data(did, 'items.json'), raw('items.json')
    n, nb = world_data(did, 'npc.json')['combat'], raw('npc.json')['combat']

    def rows(group, keys):
        out = []
        for loot, base in ib[group].items():
            cur = it[group].get(loot, base)
            r = {'loot': loot}
            for k in keys:
                if k in base or k in ('multiplier', 'damage'):
                    r[k], r[k + '_default'] = cur.get(k, base.get(k, 0)), base.get(k, 0)
            if group == 'rockets':
                r['special'] = bool(base.get('special'))
            out.append(r)
        return out

    return {'laser': rows('laser_ammo', ('multiplier', 'pvp_multiplier', 'shield_multiplier', 'interval_sec', 'npc_hp_leech')),
            'rockets': rows('rockets', ('damage', 'pvp_damage', 'cooldown_sec')),
            'rocket_cooldown_ms': n['rocket_cooldown_ms'], 'rocket_cooldown_ms_default': nb['rocket_cooldown_ms'],
            'laser_interval_sec': n['laser_interval_sec'], 'laser_interval_sec_default': nb['laser_interval_sec'],
            # rocket launcher (Hellstorm): its rockets and the reload of one rocket (combat_items.launcher_ammo / launcher.refill_sec)
            'launcher': [dict({'loot': loot}, **{k: it['combat_items']['launcher_ammo'][loot].get(k, b[k]) for k in ('damage', 'pvp_damage', 'shield_drain') if k in b},
                              **{k + '_default': b[k] for k in ('damage', 'pvp_damage', 'shield_drain') if k in b})
                         for loot, b in ib['combat_items']['launcher_ammo'].items()],
            'launcher_refill_sec': it['combat_items']['launcher']['refill_sec'], 'launcher_refill_sec_default': ib['combat_items']['launcher']['refill_sec'],
            # shield generators: shield points, absorption and (Fusion Shield) regeneration, each with its standard
            'shields': [dict({'loot': loot, 'pet_only': bool(b.get('pet_only'))},
                             **{k: it['shield_generators'].get(loot, b).get(k, b[k]) for k in SHIELD_STATS if k in b},
                             **{k + '_default': b[k] for k in SHIELD_STATS if k in b})
                        for loot, b in ib['shield_generators'].items()],
            # speed generators (2026-12-06): the speed each one adds to the ship, with its standard (G3N-1010 +2 ... G3N-7900 +10)
            'speeds': [{'loot': loot, 'speed': it['speed_generators'].get(loot, b).get('speed', b.get('speed', 0)),
                        'speed_default': b.get('speed', 0), 'pet_only': bool(b.get('pet_only')), 'max': SPEED_LIMIT[1]}
                       for loot, b in ib['speed_generators'].items() if 'speed' in b],
            # refinery: each ore's bonus per part (items.json lab.bonuses; ratio, 0.3 = +30%)
            'lab': [{'part': int(p), 'name': LAB_PARTS[int(p)], 'ores': [{'ore': int(o), 'loot': ib['ores']['kinds'].get(o, ''), 'value': it['lab']['bonuses'].get(p, {}).get(o, b), 'default': b}
                                                                           for o, b in g.items()]}
                    for p, g in ib['lab']['bonuses'].items()]}


# ---- ships: slots of the ships, the P.E.T. and the drones
SHIP_SLOTS = ('laser', 'generators', 'extra')
# the ship's special slots (user request 2026-11-12): modules, particle cannons, breakers, Singularity drives, lenses; standard = the client's
# ship data (they are not in items.json until the World Editor sets them: ship_module.slots / particle.slots read the world's value first)
SPECIAL_SLOTS = ('upgrades', 'cannon', 'cannonShield', 'drive', 'lens')
PET_SLOTS = ('lasers', 'generators', 'gears', 'protocols', 'heat')
# items.json ship slot -> the client's Slot.Name. 'extra' (CPU slots) too (2026-11-14): the client places the fitted CPUs within its own
# count (+ the Slot CPU's bonus); a world with more CPU slots (Leonov 2 instead of 1) showed an empty CPU row in the in-game hangar.
CLIENT_SLOT_NAME = {'laser': 'lasers', 'generators': 'generators', 'extra': 'extras', 'upgrades': 'ship_upgrades', 'cannon': 'cannons',
                    'cannonShield': 'cannon_shields', 'drive': 'drives', 'lens': 'lenses'}


def client_slot(loot, k):
    """The client's own count of a slot of the ship (client_items.json slots)."""
    return int(((raw('client_items.json')['items'].get(loot) or {}).get('slots') or {}).get(CLIENT_SLOT_NAME[k], 0))


def ships(did):
    """Ships with their own slot values (design derivatives use their base ship's): lasers, generators, CPU (extra); the P.E.T.'s starting and
    maximum slots; each drone's item slots and the drone limit. Each value with its standard."""
    it, ib = world_data(did, 'items.json'), raw('items.json')
    ships_ = [dict({'loot': loot}, **{k: it['ships'][loot].get(k, row[k]) for k in SHIP_SLOTS if k in row},
                   **{k + '_default': row[k] for k in SHIP_SLOTS if k in row}, hp=row.get('hp', 0),
                   **{k: it['ships'][loot].get(k, client_slot(loot, k)) for k in SPECIAL_SLOTS},
                   **{k + '_default': client_slot(loot, k) for k in SPECIAL_SLOTS})
              for loot, row in ib['ships'].items() if 'laser' in row]
    ships_.sort(key=lambda x: (-x['hp'], x['loot']))
    pet = {kind: {s: it['pet'][kind].get(s, 0) for s in PET_SLOTS} for kind in ('start_slots', 'max_slots')}
    pet_default = {kind: {s: ib['pet'][kind].get(s, 0) for s in PET_SLOTS} for kind in ('start_slots', 'max_slots')}
    drones = [{'loot': loot, 'slot': it['drones'][loot]['slot'], 'slot_default': row['slot'], 'single': bool(row.get('single')),
               'design_slots': it['drones'][loot].get('design_slots', 1), 'design_slots_default': row.get('design_slots', 1),
               'visual_slots': it['drones'][loot].get('visual_slots', 1), 'visual_slots_default': row.get('visual_slots', 1)}
              for loot, row in ib['drones'].items()]
    # drone formations: their stats (without the id) and the standard ones; the default formation has none
    formations = [{'loot': loot, 'stats': {k: x for k, x in it['formations'].get(loot, row).items() if k != 'id'},
                   'default': {k: x for k, x in row.items() if k != 'id'}}
                  for loot, row in ib['formations'].items() if loot != 'drone_formation_default']
    return {'ships': ships_, 'pet': pet, 'pet_default': pet_default, 'drones': drones,
            'max_drones': it['max_drones'], 'max_drones_default': ib['max_drones'],
            'formations': formations, 'formation_stats': list(FORMATION_STATS),
            'cannon_same_type': it.get('cannon_same_type', 1), 'cannon_same_type_default': ib.get('cannon_same_type', 1),
            # P.E.T. protocols: each bonus list per level (not the price)
            'protocols': [{'loot': loot, 'stats': [{'key': k, 'value': it['pet']['protocols'].get(loot, row).get(k, x), 'default': x}
                                                   for k, x in row.items() if k != 'price' and isinstance(x, list)]}
                          for loot, row in ib['pet']['protocols'].items()]}


# ---- cooldowns: P.E.T. gears, ship abilities, tech items, combat items
# combat_items keys -> (name, icon lootId): the shortcut items whose cooldown the server keeps (combat_items.py)
COMBAT_COOLDOWN_NAMES = {'mine': ('Mines (shared)', 'ammunition_mine_acm-01'), 'smart_bomb': ('Smart Bomb', None), 'insta_shield': ('Insta-Shield', None),
                         'emp': ('EMP-01', 'ammunition_specialammo_emp-01'), 'advanced_jump': ('Advanced Jump CPU', 'equipment_extra_cpu_ajp-01'),
                         'ghost': ('Ghostifier', 'ammunition_specialammo_ghostifier'), 'formation': ('Drone formation change', 'drone_formation_f-01-tu')}


def cooldowns(did):
    """Every cooldown / duration the World Editor changes: rows {route (the object's JSON Pointer), loot (icon), name, cooldown_sec, duration_sec
    and their standard (a number or a list per level)}."""
    it, ib = world_data(did, 'items.json'), raw('items.json')
    sa, sb = world_data(did, 'ship_abilities.json')['skills'], raw('ship_abilities.json')['skills']

    def row(route, cur, base, loot=None, name=None, extra=()):
        r = {'route': route, 'loot': loot, 'name': name}
        keys = ('cooldown_sec', 'duration_sec') + tuple(extra)
        for k in keys:
            if k in base:
                r[k], r[k + '_default'] = cur.get(k, base[k]), base[k]
        return r if any(k in r for k in keys) else None

    # P.E.T. gears: also their range and damage (Kamikaze, Mega Mine, HEAT release ...)
    pet = [row(build('pet', 'gears', l), it['pet']['gears'][l], b, l, extra=GEAR_STATS) for l, b in ib['pet']['gears'].items()]
    tech = [row(build('technology', 'items', l), it['technology']['items'][l], b, l) for l, b in ib['technology']['items'].items()]
    skills = [row(build('skills', k), sa[k], b, k, b.get('name')) for k, b in sb.items()]
    combat = []
    for k, b in ib['combat_items'].items():
        if k.startswith('_') or not isinstance(b, dict):
            continue
        name, loot = COMBAT_COOLDOWN_NAMES.get(k, (k, None))
        combat.append(row(build('combat_items', k), it['combat_items'][k], b, loot, name))
        if k in ('mines', 'alien_cpu'):                  # each mine / alien CPU its own cooldown
            combat += [row(build('combat_items', k, l), it['combat_items'][k][l], x, l) for l, x in b.items() if isinstance(x, dict)]
    clean = lambda rows: [r for r in rows if r]
    return {'pet': clean(pet), 'skills': clean(skills), 'tech': clean(tech), 'combat': clean(combat)}


def build(*parts):
    return DATA.build_path(*parts)


# ---- Designs (items.json designs / drone_designs / pet.design_bonus)
def _bonus(v, keys):
    """A design bonus {stat: fraction}: only known stats, within the limits, zeros dropped."""
    if not isinstance(v, dict):
        raise WorldError(_('A list of bonuses was expected.'))
    out = {}
    for k, x in v.items():
        if k not in keys:
            raise WorldError(_('Unknown bonus: {0}').format(str(k)[:40]))
        try:
            x = float(x)
        except (TypeError, ValueError):
            raise WorldError(_('A number was expected.'))
        if x != x or x in (float('inf'), float('-inf')):
            raise WorldError(_('A number was expected.'))
        x = round(max(DESIGN_BONUS_LIMIT[0], min(DESIGN_BONUS_LIMIT[1], x)), 4)
        if x:
            out[k] = int(x) if x == int(x) else x
    if len(out) > DESIGN_BONUS_ROWS:
        raise WorldError(_('At most {0} bonuses.').format(DESIGN_BONUS_ROWS))
    return out


def ship_design_list():
    """Every ship design the client knows (ship_<ship>_design_<name>), and those of the server's design table."""
    client = raw('client_items.json')['items']
    return sorted({l for l in client if l.startswith('ship_') and '_design_' in l} | set(raw('items.json').get('designs', {})))


def pet_design_list():
    client = raw('client_items.json')['items']
    return sorted({l for l in client if l.startswith('pet_designs_')} | set(raw('items.json')['pet']['designs']))


def clean_design(part, v):
    """ships: designs.<loot> {bonus} (the design's other values stay the game's: HP, speed, slots); drones: drone_designs.<loot>
    {per_drone, set_bonus} (its id, slot, group and event bonus stay); P.E.T.: pet.design_bonus.<loot> {stat: fraction}."""
    ib = raw('items.json')
    if part[0] == 'designs':
        loot = part[1]
        if len(part) != 2 or loot not in ship_design_list():
            raise WorldError(_("This content can't be edited."))
        out = copy.deepcopy(ib['designs'].get(loot) or {})
        b = _bonus((v or {}).get('bonus', {}) if isinstance(v, dict) else v, DESIGN_STATS)
        out.pop('bonus', None)
        if b:
            out['bonus'] = b
        return out
    if part[0] == 'drone_designs':
        base = ib['drone_designs'].get(part[1])
        if len(part) != 2 or base is None or not isinstance(v, dict):
            raise WorldError(_("This content can't be edited."))
        out = copy.deepcopy(base)
        for k in ('per_drone', 'set_bonus'):
            b = _bonus(v.get(k, base.get(k, {})), DRONE_DESIGN_STATS)
            out.pop(k, None)
            if b:
                out[k] = b
        return out
    if len(part) != 3 or part[2] not in pet_design_list():
        raise WorldError(_("This content can't be edited."))
    return _bonus(v, DESIGN_STATS)


def designs(did):
    """The Designs section: {ships: [{loot, ship, bonus, default, ship_bonus}], drones: [{loot, slot, per_drone, set_bonus, defaults}],
    pets: [{loot, bonus}], stats, drone_stats}."""
    it, ib = world_data(did, 'items.json'), raw('items.json')
    patches = read(did)['patches'].get('items.json') or {}
    ships = []
    for l in ship_design_list():
        base = l.split('_design_')[0]
        ships.append({'loot': l, 'ship': base, 'bonus': (it['designs'].get(l) or {}).get('bonus') or {},
                      'default': (ib['designs'].get(l) or {}).get('bonus') or {}, 'ship_bonus': (it['ships'].get(base) or {}).get('bonus') or {},
                      'changed': build('designs', l) in patches})
    drones = []
    for l, b in ib['drone_designs'].items():
        if not isinstance(b, dict):
            continue
        c = it['drone_designs'].get(l) or b
        drones.append({'loot': l, 'slot': b.get('slot'), 'per_drone': c.get('per_drone') or {}, 'set_bonus': c.get('set_bonus') or {},
                       'per_drone_default': b.get('per_drone') or {}, 'set_bonus_default': b.get('set_bonus') or {},
                       'event': (b.get('per_event') or {}).get('event'), 'changed': build('drone_designs', l) in patches})
    cur = it['pet'].get('design_bonus') or {}
    pets = [{'loot': l, 'bonus': cur.get(l) or {}, 'default': {}, 'changed': build('pet', 'design_bonus', l) in patches} for l in pet_design_list()]
    return {'ships': ships, 'drones': drones, 'pets': pets, 'stats': list(DESIGN_STATS), 'drone_stats': list(DRONE_DESIGN_STATS),
            'limit': list(DESIGN_BONUS_LIMIT), 'max_rows': DESIGN_BONUS_ROWS}


def design_changes(did):
    """The designs whose bonus the world changed -> {loot: {'kind': ship|drone|pet, 'bonus' / 'per_drone' / 'set_bonus'}} (texts for the client
    and the panel's tooltip)."""
    if not did or did == STANDARD or not var(did):
        return {}
    patches = read(did)['patches'].get('items.json') or {}
    it = world_data(did, 'items.json')
    out = {}
    for route in patches:
        p = DATA.path_parts(route)
        if p[0] == 'designs' and len(p) == 2:
            out[p[1]] = {'kind': 'ship', 'bonus': (it['designs'].get(p[1]) or {}).get('bonus') or {}}
        elif p[0] == 'drone_designs' and len(p) == 2:
            c = it['drone_designs'].get(p[1]) or {}
            out[p[1]] = {'kind': 'drone', 'per_drone': c.get('per_drone') or {}, 'set_bonus': c.get('set_bonus') or {}}
        elif p[:2] == ['pet', 'design_bonus'] and len(p) == 3:
            out[p[2]] = {'kind': 'pet', 'bonus': (it['pet'].get('design_bonus') or {}).get(p[2]) or {}}
    return out


# ---- Assembly (recipes.json)
def _recipe_items():
    std = raw('recipes.json')['recipes']
    return set(item_list()) | {l for r in std.values() for l in list(r['parts']) + list(r['result'])}


RECIPE_MAX_AMOUNT = BIG                  # a material's / result's amount (user requests 2026-11-25 "no 1 billion cap", 2026-11-28 "no 2.14 billion
                                         # cap"): the client keeps one in a 32-bit int (BuildPart.Ammount), so the plugin's recipe holds at most
                                         # 2,147,483,647 while its need cell shows the real amount (AssemblyRecipes / CostCells); the server
                                         # charges the real amount (assembly.cost)


def _loot_rows(v, most, known, least):
    if not isinstance(v, dict):
        raise WorldError(_('A list of items was expected.'))
    out = {}
    for loot, n in v.items():
        if not isinstance(loot, str) or loot not in known or loot.startswith('recipe_'):
            raise WorldError(_('Unknown item: {0}').format(str(loot)[:60]))
        out[loot] = _int(n, 1, RECIPE_MAX_AMOUNT)
    if len(out) > most:
        raise WorldError(_('At most {0} items.').format(most))
    if len(out) < least:
        raise WorldError(_('The recipe needs a result.'))
    return out


def clean_recipe(key, v):
    """One recipe of the game (recipes.json): materials, result, build time, usage limit, cost growth, stackable, shown in the window;
    {"$delete": true} takes it out of the game. Its id, level, visibility, order and timing stay the game's."""
    base = raw('recipes.json')['recipes'].get(key)
    if base is None:
        raise WorldError(_("The client doesn't know this recipe."))
    if isinstance(v, dict) and v.get(DATA.DELETE):
        return {DATA.DELETE: True}
    if not isinstance(v, dict):
        raise WorldError(_('Recipe data is corrupt.'))
    known = _recipe_items()
    out = copy.deepcopy(base)
    out['parts'] = _loot_rows(v.get('parts', base['parts']), RECIPE_MAX_ROWS, known, 0)
    out['result'] = _loot_rows(v.get('result', base['result']), RECIPE_MAX_RESULTS, known, 1)
    out['duration_sec'] = _int(v.get('duration_sec', base['duration_sec']), 0, RECIPE_MAX_SEC)
    usage = v.get('usage', base['usage'])
    out['usage'] = usage if usage in RECIPE_USAGE else base['usage']
    mc = v.get('max_count', base['max_count'])
    out['max_count'] = None if mc in (None, '', 0) else _int(mc, 1, 100_000)
    try:
        sc = float(v.get('scale', base['scale']))
    except (TypeError, ValueError):
        raise WorldError(_('A number was expected.'))
    out['scale'] = round(max(1.0, min(10.0, sc if sc == sc else 1.0)), 2)
    out['stackable'] = bool(v.get('stackable', base['stackable']))
    if v.get('shown') and 'recorded' not in base:
        out['shown'] = True
    else:
        out.pop('shown', None)
    return out


def _recipe_where(key, r, currency):
    """Where the game shows a recipe: 'list' (the window's list), 'event' (while its event runs or its currency is held), 'owned' (while the draft is
    in storage), 'unlock' (after a condition), 'hidden' (asks for a material with no source; test recipes)."""
    if 'recorded' in r or r.get('shown'):
        return 'list'
    if key.startswith('recipe_recipe-test') or set(r['parts']) & RECIPE_HIDDEN:
        return 'hidden'
    if key in RECIPE_UNLOCK:
        return 'unlock'
    if r['visibility'] == 'ONLY_WHEN_OWNED':
        return 'owned'
    if set(r['parts']) & currency:
        return 'event'
    return 'list'


def assembly(did):
    """Every recipe of the game with the world's values and the standard ones: {recipes: [{key, parts, result, duration_sec, usage, max_count, scale,
    stackable, where, deleted, changed, default: {...}}], usage}."""
    std = raw('recipes.json')['recipes']
    patches = read(did)['patches'].get('recipes.json') or {}
    cur = world_data(did, 'recipes.json')['recipes']
    ev = world_data(did, 'events.json').get('events') or {}
    currency = {l for e in ev.values() if isinstance(e, dict) for l in e.get('currency', [])} | {'resource_collectable_champion-token'}
    keys = ('parts', 'result', 'duration_sec', 'usage', 'max_count', 'scale', 'stackable')
    out = []
    for k, b in std.items():
        r = cur.get(k)
        row = {'key': k, 'deleted': r is None, 'changed': build('recipes', k) in patches, 'recorded': b.get('recorded'),
               'where': _recipe_where(k, r or b, currency), 'where_default': _recipe_where(k, b, currency),
               'shown': bool((r or {}).get('shown')), 'default': {x: b[x] for x in keys}}
        row.update({x: (r or b)[x] for x in keys})
        out.append(row)
    out.sort(key=lambda x: (x['recorded'] is None, x['recorded'] or 0, x['key']))
    return {'recipes': out, 'usage': list(RECIPE_USAGE), 'max_parts': RECIPE_MAX_ROWS, 'max_results': RECIPE_MAX_RESULTS}


def recipe_overrides(did, wait=1.0):
    """The recipes the client must show differently from its own data (plugin AssemblyRecipes.cs): {recipe: {parts, result, time, usage,
    max, scale, stackable}} for the recipes the world changed; time with the save's waiting multiplier."""
    patches = read(did)['patches'].get('recipes.json') or {} if did and did != STANDARD and var(did) else {}
    cur = world_data(did, 'recipes.json')['recipes'] if patches else {}
    out = {}
    for route in patches:
        k = DATA.path_parts(route)[1]
        r = cur.get(k)
        if r:
            out[k] = {'parts': r['parts'], 'result': r['result'], 'time': waited(r['duration_sec'], wait), 'usage': r['usage'],
                      'max': r['max_count'] or 0, 'scale': r['scale'], 'stackable': r['stackable']}
    return out


RECIPE_TIME_FILE = os.path.join('BepInEx', 'openorbit', 'assembly_times.json')


def recipe_times(did, wait=1.0):
    """Every Assembly recipe's build time with the save's waiting multiplier {recipe: s} (user request 2026-11-27: "уреж время для сборки в
    1с"; the server already waited multiplier x time, at least 1 s, while the window showed the recipe's own time). {} at multiplier 1: the
    client's own times stay."""
    if wait == 1.0:
        return {}
    return {k: waited(r['duration_sec'], wait) for k, r in world_data(did, 'recipes.json')['recipes'].items()}


def _write_if_changed(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        with open(p, encoding='utf8') as fh:
            if fh.read() == data:
                return p
    except OSError:
        pass
    with open(p, 'w', encoding='utf8') as fh:
        fh.write(data)
    return p


def write_recipe_overrides(client, did, wait=1.0):
    """On PLAY: <client>/BepInEx/openorbit/assembly_recipes.json (an empty object when the world changes none) and assembly_times.json
    (every recipe's time with the save's waiting multiplier; an empty object at multiplier 1)."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return None
    _write_if_changed(os.path.join(client, RECIPE_TIME_FILE), json.dumps(recipe_times(did, wait), separators=(',', ':')))
    return _write_if_changed(os.path.join(client, RECIPE_FILE),
                             json.dumps(recipe_overrides(did, wait), ensure_ascii=False, separators=(',', ':')))


ITEM_SLOT_FILE = os.path.join('BepInEx', 'openorbit', 'item_slots.json')


def item_slots(did):
    """The slot counts the client must draw differently from its own item data (plugin ItemSlots.cs): {lootId: {client slot name: count}}.
    A ship whose laser / generator slots the world changed: the ship and its designs (except a design with its own value in items.json designs:
    the server uses the design's value then); a drone whose item slots changed: its 'default' slot."""
    it, ib = world_data(did, 'items.json'), raw('items.json')
    client = raw('client_items.json')['items']
    designs = ib.get('designs', {})
    out = {}
    for loot, row in ib['ships'].items():
        for k, name in CLIENT_SLOT_NAME.items():
            std = row.get(k) if k not in SPECIAL_SLOTS else client_slot(loot, k)
            if k == 'extra':                        # CPU slots: whatever the server enforces must be the client's count too
                std, want = client_slot(loot, k), it['ships'][loot].get(k, row.get(k))
                if want is None or want == std:
                    continue
            elif std is None or it['ships'][loot].get(k, std) == std:
                continue
            else:
                want = it['ships'][loot][k]
            for l, c in client.items():
                if (l == loot or l.split('_design_')[0] == loot) and name in (c.get('slots') or {}) and k not in designs.get(l, {}):
                    out.setdefault(l, {})[name] = want
    for loot, row in ib['drones'].items():
        # item slots ('default'), design slots with bonus ('design'), look slots ('visual')
        for k, name, std in (('slot', 'default', row['slot']), ('design_slots', 'design', row.get('design_slots', 1)),
                             ('visual_slots', 'visual', row.get('visual_slots', 1))):
            v = it['drones'][loot].get(k, std)
            if v != std and name in (client.get(loot, {}).get('slots') or {}):
                out.setdefault(loot, {})[name] = v
    # the P.E.T.'s maximum slots (2026-11-14): the in-game hangar draws its cells (open + locked) up to the client's own limits
    # (HangarAuxiliary.ReturnPetMaxSlotCount: 12 lasers, 22 generators, 8 gears ...); the plugin returns these instead
    pet_max, pet_std = (it.get('pet') or {}).get('max_slots') or {}, (ib.get('pet') or {}).get('max_slots') or {}
    for slot, v in pet_max.items():
        if v != pet_std.get(slot):
            out.setdefault('pet_pet10', {})[slot] = v
    return out


def write_item_slots(client, did):
    """PLAY: the world's slot counts for the client plugin (empty in the standard world: so the previous world's do not remain)."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    m = item_slots(did) if did and did != STANDARD and var(did) else {}       # the standard world plays without the draft's patches
    _write_file(os.path.join(client, ITEM_SLOT_FILE), m)
    return len(m)


# ---- the item descriptions with the world's slots (user request 2026-11-28: "если я поменяю и добавлю лазеры караблю то в описаннии будет
# мое количество а не стандарт ... также с петов и дронами"; the shop's ship panel showed the client's own numbers, e.g. Hammerclaw Plus
# lasers 12 / generators 14 while the server gives 14 / 16 and this world 18 / 18)
SHIP_DESC_SLOTS = ('laser', 'generators', 'extra') + SPECIAL_SLOTS
DRONE_DESC_SLOTS = (('slot', 'default'), ('design_slots', 'design'), ('visual_slots', 'visual'))


def item_descriptions(did):
    """What the item descriptions should say in this world, the server's own counts:
      ships: {client lootId of a ship or design: {client slot name: count, 'hp', 'speed', 'cargo'}} for every ship the client knows; lasers,
             generators and CPU slots as shop.capacity counts them (the design's own value first; without a world change at most the client's
             own count, which is what the client then draws), modules / cannons / refractors / drives / lenses the world's or the client's;
      drones: {lootId: {'default', 'design', 'visual'}}; pet: the P.E.T.'s most slots {lasers, generators, gears, protocols, heat};
      changed: {lootId: [the client slot names / stats this world changed]} (ships with their designs, drones, 'pet_pet10')."""
    world = did and did != STANDARD and var(did)
    it, ib = world_data(did, 'items.json') if world else raw('items.json'), raw('items.json')
    client = raw('client_items.json')['items']
    designs_w, designs_b = it.get('designs', {}), ib.get('designs', {})
    ships_, changed = {}, {}
    for loot, c in client.items():
        if c.get('class_name') not in ('ShipType', 'ShipDesignType'):
            continue
        base = loot.split('_design_')[0]
        row_b = ib['ships'].get(base)
        if row_b is None:
            continue
        row_w = it['ships'].get(base, row_b)
        dw, db = designs_w.get(loot, {}), designs_b.get(loot, {})
        own = c.get('slots') or {}
        out, diff = {}, []
        for k in SHIP_DESC_SLOTS:
            name = CLIENT_SLOT_NAME[k]
            if k in SPECIAL_SLOTS:
                std = int(own.get(name, 0))
                v = row_w.get(k, std)
            else:
                std = db.get(k, row_b.get(k, own.get(name)))          # the design's own value first (Tyrannos ...), else the ship's
                v = dw.get(k, row_w.get(k, std))
                if v is None:
                    continue
                if k != 'extra' and row_w.get(k) == row_b.get(k) and dw.get(k) == db.get(k) and name in own:
                    v = min(int(v), int(own[name]))          # shop.capacity (CLIENT_SLOTS): the client draws its own count, the server keeps to it
                    std = v
            if v is None:
                continue
            out[name] = int(v)
            if int(v) != int(std or 0):
                diff.append(name)
        for k, key in (('hp', 'hp'), ('speed', 'base_speed'), ('cargo', 'cargo')):
            std = row_b.get(key, c.get(k))
            v = row_w.get(key, std)
            if v is not None:
                out[k] = int(v)
                if std is not None and int(v) != int(std):
                    diff.append(k)
        ships_[loot] = out
        if diff:
            changed[loot] = diff
    drones = {}
    for loot, row in ib['drones'].items():
        w = it['drones'].get(loot, row)
        drones[loot] = {name: int(w.get(k, row.get(k, 1))) for k, name in DRONE_DESC_SLOTS}
        diff = [name for k, name in DRONE_DESC_SLOTS if int(w.get(k, row.get(k, 1))) != int(row.get(k, 1))]
        if diff:
            changed[loot] = diff
    pet = {s: int((it.get('pet') or {}).get('max_slots', {}).get(s, 0)) for s in PET_SLOTS}
    pet_std = {s: int((ib.get('pet') or {}).get('max_slots', {}).get(s, 0)) for s in PET_SLOTS}
    if pet != pet_std:
        changed['pet_pet10'] = [s for s in PET_SLOTS if pet[s] != pet_std[s]]
    return {'ships': ships_, 'drones': drones, 'pet': pet, 'changed': changed}


# the drone description's slot count as each client language writes it (metinler_<lang>.json: Flax 1, Iris / Apis / Zeus 2): the phrase,
# its singular and plural form with the count
DRONE_SLOT_PHRASES = (
    ({1: ['одним отсеком', '1 отсеком'], 2: ['двумя отсеками', '2 отсеками']}, '{0} отсеком', '{0} отсеками'),
    ({1: ['one slot'], 2: ['two slots']}, '{0} slot', '{0} slots'),
    ({1: ['einem Slot'], 2: ['2 Slots']}, '{0} Slot', '{0} Slots'),
    ({1: ['1 slotlu'], 2: ['2 slotlu']}, '{0} slotlu', '{0} slotlu'),
    ({1: ['una ranura'], 2: ['2 ranuras']}, '{0} ranura', '{0} ranuras'),
    ({1: ['une place'], 2: ['deux places']}, '{0} place', '{0} places'),
    ({1: ['1 slotem'], 2: ['2 slotami']}, '{0} slotem', '{0} slotami'),
    ({1: ['um slot'], 2: ['2 slots']}, '{0} slot', '{0} slots'))


def drone_slot_subs(did):
    """{drone lootId: [[phrase in the client's text, phrase with the world's count], ...]} for the drones whose item slots the world changed:
    "Эпический дроид с 2 отсеками" -> "... с 4 отсеками" (plugin AmmoNames via item_values.json, the panel's tooltip via item_info 'subs')."""
    if not did or did == STANDARD or not var(did):
        return {}
    it, ib = world_data(did, 'items.json'), raw('items.json')
    out = {}
    for loot, row in ib['drones'].items():
        std, v = int(row.get('slot', 1)), int(it['drones'].get(loot, row).get('slot', row.get('slot', 1)))
        if v == std:
            continue
        pairs = []
        for forms, one, many in DRONE_SLOT_PHRASES:
            for phrase in forms.get(std, []):
                pairs.append([phrase, (one if v == 1 else many).format(v)])
        out[loot] = pairs
    return out


# ---- ammo names with the world's damage (plugin: AmmoNames.cs; user request 2026-11-14)
AMMO_NAME_FILE = os.path.join('BepInEx', 'openorbit', 'ammo_names.json')


def _num(x):
    return ('%d' % x) if float(x) == int(x) else ('%g' % x)


def ammo_names(did):
    """{lootId: {"tag": "x7.5" | "6000", "value": "7.5" | "6000"}} for laser ammo (damage multiplier), rockets and rocket launcher rockets
    (damage) as the world sets them; ammo without damage (SAB-50, the special rockets with 0) is left out. The plugin writes the name as
    "RSB-75 (x7.5)" and puts the value into the client's tooltip line ("Base Laser Damage Multiplied x6" -> x7.5)."""
    it = world_data(did, 'items.json') if did and did != STANDARD and var(did) else raw('items.json')
    base = raw('items.json')
    out = {}
    # std: the game's standard value, the number in the client's texts that the world's value replaces ("Average damage: 3000, shield
    # transfer: 9000": only the 3000; the last number was replaced before, user report 2026-11-14)
    for group, path, key, x in (('laser_ammo', ('laser_ammo',), 'multiplier', 'x'), ('rockets', ('rockets',), 'damage', ''),
                                ('launcher', ('combat_items', 'launcher_ammo'), 'damage', '')):
        cur, std = it, base
        for k in path:
            cur, std = cur[k], std[k]
        for loot, a in cur.items():
            v = a.get(key) or 0
            if v > 0:
                out[loot] = {'tag': x + _num(v), 'value': _num(v), 'std': _num(std.get(loot, {}).get(key) or 0)}
    return out


ITEM_VALUE_FILE = os.path.join('BepInEx', 'openorbit', 'item_values.json')
# item tables whose values the World Editor edits and the client's texts quote (lasers, generators, ammo, rockets, mines, CPUs, P.E.T. gear and
# protocols, tech); formations and the refinery have their own texts (panel.formation_texts, lab_effects)
VALUE_TABLES = (('lasers',), ('shield_generators',), ('speed_generators',), ('laser_ammo',), ('rockets',), ('repair_robots',), ('extras',),
                ('combat_items', 'launcher_ammo'), ('combat_items', 'mines'), ('combat_items', 'alien_cpu'), ('pet', 'protocols'),
                ('pet', 'gears'), ('technology', 'items'))


def _text_num(v):
    """A value as the client's texts write it: a fraction below 1 as a percent number (0.8 -> 80), the rest as it is."""
    if isinstance(v, float) and 0 < abs(v) < 1:
        v = round(v * 100, 2)
    return _num(v)


def item_changes(did):
    """Every value the world changed in VALUE_TABLES -> {lootId: {'subs': [[standard, world], ...], 'stats': {key: world value}}}. subs are
    the numbers to replace in the item's texts (user request 2026-11-14: "fix it in everything that was changed"; per level for lists).
    The plugin (AmmoNames: item_values.json) and the panel's tooltip replace them in one pass."""
    if not did or did == STANDARD or not var(did):
        return {}
    cur, std = world_data(did, 'items.json'), raw('items.json')
    out = {}
    for path in VALUE_TABLES:
        c, s = cur, std
        for k in path:
            c, s = (c or {}).get(k) or {}, (s or {}).get(k) or {}
        for loot, row in c.items():
            base = s.get(loot)
            if not isinstance(row, dict) or not isinstance(base, dict) or row == base:
                continue
            subs, stats = [], {}
            for key, v in row.items():
                b = base.get(key)
                if v == b or isinstance(v, (str, bool)) or v is None or b is None:
                    continue
                pairs = list(zip(b, v)) if isinstance(v, list) and isinstance(b, list) else [(b, v)] if not isinstance(v, (list, dict)) else []
                for x, y in pairs:
                    if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x != y and x:
                        p = [_text_num(x), _text_num(y)]
                        if p[0] not in (q[0] for q in subs):
                            subs.append(p)
                stats[key] = v
            if subs or stats:
                out[loot] = {'subs': subs, 'stats': stats}
    return out


LAB_EFFECT_FILE = os.path.join('BepInEx', 'openorbit', 'lab_effects.json')
LAB_PART_KEYS = {'0': 'lab_laser', '1': 'lab_raketen', '2': 'lab_antrieb', '3': 'lab_schild'}     # the refinery window's own labels


def lab_effects(did):
    """Refinery (lab) bonuses the world changed (user request 2026-11-14: the ore tooltip showed the game's values): {ore name: [[label key,
    percent]]} for the ores whose bonus on any part differs from the game's; the plugin writes the tooltip (client key lab_effect_<ore>)
    from the client's own part labels."""
    if not did or did == STANDARD or not var(did):
        return {}
    cur, std = world_data(did, 'items.json'), raw('items.json')
    kinds = std['ores']['kinds']
    cb, sb = cur['lab']['bonuses'], std['lab']['bonuses']
    out = {}
    for ore, loot in kinds.items():
        rows = [[LAB_PART_KEYS[p], round(cb[p][ore] * 100, 2)] for p in sorted(cb) if p in LAB_PART_KEYS and cb[p].get(ore)]
        if any(cb.get(p, {}).get(ore) != sb.get(p, {}).get(ore) for p in set(cb) | set(sb)) and rows:
            out[loot.rsplit('_', 1)[-1]] = rows
    return out


def write_ammo_names(client, did):
    """PLAY: the ammo names with the world's damage for the client plugin."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
        return 0
    m = ammo_names(did)
    _write_file(os.path.join(client, AMMO_NAME_FILE), m)
    _write_file(os.path.join(client, LAB_EFFECT_FILE), lab_effects(did))     # the refinery's ore tooltips (plugin: AmmoNames)
    values = {l: c['subs'] for l, c in item_changes(did).items() if c['subs']}
    for loot, pairs in drone_slot_subs(did).items():               # the drones' slot count in their description (2026-11-28)
        values[loot] = values.get(loot, []) + pairs
    _write_file(os.path.join(client, ITEM_VALUE_FILE), values)     # changed values in texts
    return len(m)
