"""World Editor > Assembly (PR #42): recipe patches in the panel (validation, limits, rows) -> the server with that world
(client plugin lines, visible recipes, changed cost and time, own recipe built and collected, switched-off refused, bots skip it).
Temp save, no real profile. Usage: python -I test_world_assembly.py"""
import json, os, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVER = os.path.join(ROOT, 'server')
PHASE = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] == 'server' else 'panel'

if PHASE == 'panel':
    TMP = tempfile.mkdtemp(prefix='pr42_')
    os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
    os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
    os.environ.pop('OO_WORLD', None)
    sys.path[:0] = [SERVER, os.path.join(SERVER, 'panel')]
    import worlds as WLD
    did = WLD.create('Recipes')
    base = WLD.raw('recipes.json')['recipes']
    k1 = 'recipe_blueprint-tech-backupshield-uridium'
    k2 = 'recipe_blueprint-upgrade-resource-isochronate'
    # changed game recipe: time + ingredients
    WLD.patch(did, 'recipes.json', '/recipes/' + k1, {'parts': {'currency_uridium': 100}, 'result': base[k1]['result'], 'duration_sec': 30})
    # switched off
    WLD.patch(did, 'recipes.json', '/recipes/' + k2, dict(base[k2], disabled=True))
    # own recipe
    WLD.patch(did, 'recipes.json', '/recipes/recipe_custom_1', {'parts': {'currency_credits': 1000}, 'result': {'ammunition_laser_ucb-100': 50}, 'duration_sec': 10})
    # refused values
    bad = [('/recipes/recipe_nope', {'parts': {'currency_credits': 1}, 'result': {'ammunition_laser_ucb-100': 1}}),
           ('/recipes/recipe_custom_2', {'parts': {'equipment_fake_x': 1}, 'result': {'ammunition_laser_ucb-100': 1}}),   # not an ingredient
           ('/recipes/recipe_custom_2', {'parts': {'currency_credits': 1}, 'result': {}}),
           ('/recipes/recipe_custom_2', {'parts': {'currency_credits': 1}, 'result': {'ammunition_laser_ucb-100': 1, 'ammunition_laser_mcb-25': 1, 'ammunition_laser_mcb-50': 1}}),
           ('/recipes/recipe_custom_2', {'parts': {'currency_credits': 1}, 'result': {'ammunition_mine_smb-01': 1}}),   # the Smart Bomb's button
           ('/recipes/recipe_custom_x', {'parts': {'currency_credits': 1}, 'result': {'ammunition_laser_ucb-100': 1}})]
    for route, v in bad:
        try:
            WLD.patch(did, 'recipes.json', route, v)
            raise AssertionError('accepted: %s %s' % (route, v))
        except WLD.WorldError as e:
            pass
    for items in (WLD.item_list(), WLD.recipe_items()[1], WLD.loot_ids()):       # the pickers: ACM-01 yes, an SMB-01 mine does not exist
        assert 'ammunition_mine_acm-01' in items and 'ammunition_mine_smb-01' not in items
    s = WLD.summary(did)['sections']
    assert s['assembly'] == 3, s
    rows = {r['key']: r for r in WLD.assembly(did)}
    assert rows['recipe_custom_1']['custom'] and rows[k1]['changed'] and rows[k2]['disabled']
    assert WLD.assembly(did)[0]['key'] == 'recipe_custom_1'
    # duration clamp
    WLD.patch(did, 'recipes.json', '/recipes/recipe_custom_3', {'parts': {'currency_credits': 1}, 'result': {'ship_goliath': 1} if 'ship_goliath' in WLD.recipe_items()[1] else {'ammunition_laser_ucb-100': 1}, 'duration_sec': 10 ** 9})
    c3 = WLD.world_data(did, 'recipes.json')['recipes']['recipe_custom_3']
    assert c3['duration_sec'] == 30 * 86400, c3
    print('panel: ok (3 changes, 6 refused, clamp, rows); custom_3 stackable =', c3['stackable'], c3['result'])
    WLD.revert(did, 'recipes.json', '/recipes/recipe_custom_3')
    env = dict(os.environ, OO_WORLD=WLD.file_path(did))
    r = subprocess.run([sys.executable, '-I', __file__, 'server'], env=env, capture_output=True, text=True, encoding='utf8')
    print(r.stdout[-3000:], r.stderr[-3000:])
    sys.exit(r.returncode)

# ---------------------------------------------------------------- server with the world
TMP = tempfile.mkdtemp(prefix='pr42s_')
sys.path.insert(0, SERVER)
sys.argv = ['game.py', TMP]
import game
import event_calendar as CAL
CAL.configure(['x', '--event=none'])
import assembly as ASM
import shop as SHP
import inventory as INV
from player_profile import Profile
import bot.loot as BL

k1 = 'recipe_blueprint-tech-backupshield-uridium'
k2 = 'recipe_blueprint-upgrade-resource-isochronate'
lines = [m[1].get('message') if isinstance(m, tuple) else m for m in ASM.client_overrides()]
print('overrides:', lines)
assert len(lines) == 3 and 'reset' in str(lines[0])
assert any(('set|%s|30|currency_uridium:100|' % k1) in str(l) for l in lines)
assert any('set|recipe_custom_1|10|currency_credits:1000|ammunition_laser_ucb-100:50' in str(l) for l in lines)

pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'p.json'))
pr.d['pilot'].update(uridium=10 ** 6, credits=10 ** 8)
pr.sync_cargo()
m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
a = ASM.Assembly(pr, lambda s: None)
a.m = m
vis = a.visible()
assert 'recipe_custom_1' in vis and k2 not in vis and k1 in vis
login = a.login_msgs()
assert login[0] == ASM.client_overrides()[0] or str(login[0]) == str(ASM.client_overrides()[0])
# build the changed recipe: 100 U, 30 s
u0 = pr.d['pilot']['uridium']
a.build({'recipeLootId': k1, 'amount': 2})
assert pr.d['pilot']['uridium'] == u0 - 200 * (100 - round(m.discount() * 100)) // 100, (u0, pr.d['pilot']['uridium'])     # less Premium 5% (the client's display)
b = pr.d['assembly']['production'][k1]
assert 25 < b['end_time'] - time.time() <= 31 * 1, b
# own recipe: stackable ammo x3
c0 = pr.d['pilot']['credits']
a.build({'recipeLootId': 'recipe_custom_1', 'amount': 3})
assert pr.d['pilot']['credits'] == c0 - 3000 and pr.d['assembly']['production']['recipe_custom_1']['count'] == 3
assert ASM.recipe_event('recipe_custom_1') is None
a.collect({'recipeLootId': 'recipe_custom_1'}, now=time.time() + 20)
assert INV.client_count(pr, 'ammunition_laser_ucb-100') >= 150, INV.client_count(pr, 'ammunition_laser_ucb-100')
# switched off: cannot build
assert a.build({'recipeLootId': k2, 'amount': 1}) and k2 not in pr.d['assembly']['production']
# bots skip the switched-off recipe
assert all(k != k2 for k, _ in BL.MATERIALS)
print('server: ok (overrides, visible, changed cost/time, own recipe built+collected, off refused, bots skip)')
