"""World Editor > Ships: a world changes a ship's or design's HP, slots, cargo, speed and passive bonus (items.json ships/designs).
The editor's checks (worlds.py), then the game server with the world (OO_WORLD, a separate process: the modules read the data while
importing): the profile's ship values and bonus, the hangar's slots past the client's own and the client plugin's lines (shop.ship_msgs).
Run: cd server/test && python -I test_world_ships.py"""
import json, os, shutil, subprocess, sys, tempfile

TMP = tempfile.mkdtemp(prefix='oo_world_ships_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
os.environ.pop('OO_WORLD', None)
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.dirname(HERE)
sys.path.insert(0, SERVER)
sys.path.insert(0, os.path.join(SERVER, 'panel'))
import worlds as WLD        # noqa: E402

GOLIATH, AMBER, TYRANNOS = 'ship_goliath', 'ship_goliath_design_amber', 'ship_centurion_design_centurion-tyrannos'


def refused(fn):
    try:
        fn()
    except WLD.WorldError:
        return True
    return False


def editor():
    did = WLD.create('Big ships')
    std = WLD.default_value('items.json', '/ships/' + GOLIATH)
    assert std['laser'] == 15 and std['hp'] == 356000            # items.json (wiki ships.md)
    # the edited numbers are limited, an unknown bonus is dropped, a zero bonus is not stored
    WLD.patch(did, 'items.json', '/ships/' + GOLIATH, dict(std, laser=20, generators=99, hp='400000', bonus={'shield': 0.1, 'laser': 0, 'nope': 1}))
    v = WLD.world_data(did, 'items.json')['ships'][GOLIATH]
    assert v['laser'] == 20 and v['generators'] == WLD.SHIP_NUMBERS['generators'][1] and v['hp'] == 400000 and v['bonus'] == {'shield': 0.1}, v
    # a design the client knows without values of its own: its own laser slots and a bonus added to the ship's
    WLD.patch(did, 'items.json', '/designs/' + AMBER, {'laser': 18, 'rocket': 2, 'extra': 1, 'cargo': 0, 'bonus': {'honor': 0.05}})
    assert WLD.world_data(did, 'items.json')['designs'][AMBER] == {'laser': 18, 'rocket': 2, 'extra': 1, 'cargo': 0, 'bonus': {'honor': 0.05}}
    # Tyrannos keeps what is not edited (its standard bonus is replaced by the edited one)
    WLD.patch(did, 'items.json', '/designs/' + TYRANNOS, {'laser': 16, 'base_speed': 320})
    t = WLD.world_data(did, 'items.json')['designs'][TYRANNOS]
    assert t['laser'] == 16 and t['base_speed'] == 320 and 'bonus' not in t, t
    for bad in (lambda: WLD.patch(did, 'items.json', '/ships/ship_nope', {'laser': 3}),
                lambda: WLD.patch(did, 'items.json', '/designs/ship_goliath_design_nope', {'laser': 3}),
                lambda: WLD.patch(did, 'items.json', '/ships/' + GOLIATH, [1]),
                lambda: WLD.patch(did, 'items.json', '/ships/' + GOLIATH, {'bonus': {'shield': 'x'}}),
                lambda: WLD.patch(did, 'items.json', '/designs/' + AMBER, {'$delete': True}),
                lambda: WLD.patch(did, 'items.json', '/lasers/equipment_weapon_laser_lf-1', {})):
        assert refused(bad)
    assert WLD.summary(did)['sections']['ships'] == 3
    # the section's view: world and standard values, changed marks, the ship's designs
    s = {x['loot']: x for x in WLD.ships(did)['ships']}
    g = s[GOLIATH]
    assert g['changed'] and g['values']['laser'] == 20 and g['standard']['laser'] == 15 and g['values']['bonus'] == {'shield': 0.1}
    d = {x['loot']: x for x in g['designs']}
    assert d[AMBER]['changed'] and d[AMBER]['values'] == {'laser': 18, 'rocket': 2, 'extra': 1, 'cargo': 0, 'bonus': {'honor': 0.05}} and d[AMBER]['standard'] == {'bonus': {}}
    assert not d['ship_goliath_design_bronze']['changed'] and not s['ship_phoenix']['changed']
    assert {'laser', 'shield', 'hp', 'evasion'} <= set(WLD.ships(did)['bonus_keys'])
    # an empty design is no change; a value equal to the standard removes the patch
    WLD.patch(did, 'items.json', '/designs/ship_goliath_design_bronze', {'bonus': {}})
    assert WLD.summary(did)['sections']['ships'] == 3
    WLD.patch(did, 'items.json', '/ships/ship_phoenix', {'laser': 2})
    WLD.patch(did, 'items.json', '/ships/ship_phoenix', WLD.default_value('items.json', '/ships/ship_phoenix'))
    assert WLD.summary(did)['sections']['ships'] == 3
    print('editor: ok')
    return did


SRV = r'''
import json, os, sys
sys.path.insert(0, %r)
OUT, sys.argv = sys.argv[1], ['game.py', %r]
import game, shop as SHP
import player_profile as PP
pr = PP.Profile(game.TEMPLATE.entry.get('seed'), os.path.join(%r, 'p.json'))
m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
sid = str(pr.add_ship('ship_goliath'))
pr.d['active_ship'] = sid
out = {'row': pr.ship_row(), 'mods': pr.ship_mods(), 'laser': m.capacity('laser'), 'gens': m.capacity('generators')}
pr.ship()['design'] = 'ship_goliath_design_amber'
out.update(amber=m.capacity('laser'), amber_mods=pr.ship_mods())
if os.environ.get('OO_WORLD'):
    pr.d['ship']['cargoSpaceMax'] = 12345
    pr.d['ship'].update(maxNanoHull=500000, nanoHull=450000)
    m.apply_stats()
    assert pr.d['ship']['maxNanoHull'] == pr.d['ship']['nanoHull'] == 400000
    assert pr.d['ship']['cargoSpaceMax'] == (SHP.PREMIUM_CARGO if pr.premium else 0)
    cpu = pr.new_item('equipment_extra_cpu_sle-01')
    extras = [pr.new_item('equipment_extra_cpu_cl04k') for _ in range(3)]
    pr.config(1)['extra'] = extras + [cpu]
    pr.config(2)['extra'] = extras[:]
    m.trim_equipment()
    assert pr.config(1)['extra'] == extras[:2] + [cpu] and pr.config(2)['extra'] == extras[:1]
    assert all(str(i) in pr.d['items'] for i in extras)
    assert m.capacity('rocket') == 2
pr.ship()['design'] = 'ship_goliath_design_bronze'
out.update(bronze=m.capacity('laser'), lines=[f['message'] for n, f in m.ship_msgs() if n == 'LegacyModule'], again=m.ship_msgs())
open(OUT, 'w', encoding='utf8').write(json.dumps(out))
'''


def server(did):
    """The game server with the world: profile values and bonus, hangar slots, the plugin's lines; with the standard world nothing changes."""
    out = os.path.join(TMP, 'out.json')
    def run(world):
        env = dict(os.environ, PYTHONIOENCODING='utf8')
        env.pop('OO_WORLD', None)
        if world:
            env['OO_WORLD'] = world
        p = subprocess.run([sys.executable, '-I', '-c', SRV % (SERVER, TMP, TMP), out], env=env, cwd=SERVER)
        assert p.returncode == 0
        return json.load(open(out, encoding='utf8'))
    r = run(WLD.file_path(did))
    assert r['row']['laser'] == 20 and r['row']['hp'] == 400000 and abs(r['mods'].get('shield', 0) - 0.1) < 1e-9, r['row']
    # past the client's own 15 lasers: the client is told (the plugin's ShipStats.cs), so the hangar is not held to them
    assert r['laser'] == 20 and r['gens'] == WLD.SHIP_NUMBERS['generators'][1], r
    assert r['amber'] == 18 and abs(r['amber_mods'].get('honor', 0) - 0.05) < 1e-9 and r['bronze'] == 20, r
    lines = r['lines']
    assert lines[0] == '0|OOS|reset' and '0|OOS|set|ship_goliath|400000|300|1500|20|30|1|3' in lines, lines
    assert '0|OOS|set|ship_goliath_design_amber|400000|300|0|18|30|2|1' in lines and '0|OOS|set|ship_goliath_design_bronze|400000|300|1500|20|30|1|3' in lines
    assert not any('ship_phoenix' in x for x in lines) and r['again'] == []          # once per session
    # standard world: the game's values, the client's slots, only the reset line
    r = run(None)
    assert r['row']['laser'] == 15 and r['laser'] == 15 and r['amber'] == 15 and 'shield' not in r['mods'] and r['lines'] == ['0|OOS|reset'], r
    print('server (OO_WORLD): ok')


if __name__ == '__main__':
    try:
        server(editor())
        print('OK: World Editor ships and designs: limits, view, server values, hangar slots, client plugin lines')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
