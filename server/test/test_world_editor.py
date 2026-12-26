"""World Editor test (no client; belgeler/DUNYA_EDITORU.md): game_data.py patches, the world store and draft, the patch filter, sections,
a new quest, shop and auction, the spawn zone, the server taking the world (OO_WORLD), the save's default world, panel endpoints.
Run: cd server/test && python -I test_world_editor.py"""
import json, math, os, shutil, subprocess, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='do_world_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
os.environ.pop('OO_WORLD', None)
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.dirname(HERE)
sys.path.insert(0, SERVER)
sys.path.insert(0, os.path.join(SERVER, 'panel'))
import game_data as DATA          # noqa: E402
import worlds as WLD        # noqa: E402


def patches():
    d = {'a': {'b': 1, 'c': [1, 2]}, 'x': 5}
    n = DATA.apply(d, {'/a/b': 2, '/a/c/1': 9, '/a/c/2': 3, '/yeni': {'k': 1}, '/x': {'$delete': True}, '/yok/z': 1, '/a~1b': 7})
    assert d == {'a': {'b': 2, 'c': [1, 9, 3]}, 'yeni': {'k': 1}, 'a/b': 7}, d
    assert n == 6 and DATA._SKIPPED[-1] == ('', '/yok/z')
    assert DATA.build_path('types', 'a/b~') == '/types/a~1b~0' and DATA.path_parts('/types/a~1b~0') == ['types', 'a/b~']
    assert DATA.load('shop') == {'products': {}} and DATA.world() == {}
    print('patches: ok')


def storage():
    assert [w['id'] for w in WLD.entries()] == ['standard']
    did = WLD.create('Zor Uzay!', 'açıklama', 'crimson')
    assert did == 'zor_uzay' and WLD.create('Zor Uzay') == 'zor_uzay_2'
    WLD.update(did, name='Zor Uzay 2', cover='ice')
    assert WLD.summary(did)['name'] == 'Zor Uzay 2' and WLD.summary(did)['cover'] == 'ice'
    for bad in (lambda: WLD.update('standard', name='x'), lambda: WLD.remove('standard'), lambda: WLD.create('   '),
                 lambda: WLD.read('../x'), lambda: WLD.patch(did, 'npc.json', '/combat/laser_interval_sec', 1),
                 lambda: WLD.patch(did, 'items.json', '/x', 1)):
        try:
            bad()
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    # the standard world: a change goes to the draft, "save as a new world" carries the draft
    WLD.patch('standard', 'npc.json', '/maps/1/bonus_boxes', 77)
    assert WLD.summary('standard')['changes'] == 1 and WLD.file_path('standard') is None
    t = WLD.create('Taslaktan', from_draft=True)
    assert WLD.summary(t)['sections']['maps'] == 1 and WLD.summary('standard')['changes'] == 0
    # a patch equal to the standard value is removed
    WLD.patch(t, 'npc.json', '/maps/1/bonus_boxes', WLD.default_value('npc.json', '/maps/1/bonus_boxes'))
    assert WLD.summary(t)['changes'] == 0
    k = WLD.duplicate(did, 'Kopya')
    assert WLD.summary(k)['name'] == 'Kopya'
    exported = WLD.export(did)
    exported['patches']['items.json'] = {'/x': 1}                  # a disallowed path is not imported
    exported['patches']['npc.json'] = {'/haritalar/2/bonus_kutu': 5}
    i, report = WLD.import_(exported)
    assert report['skipped'] == 1 and report['changes'] == 1 and not report['data_differs']
    assert WLD.read(i)['patches'] == {'npc.json': {'/maps/2/bonus_boxes': 5}}       # the v1 path migrates
    WLD.remove(k)
    assert not WLD.var(k) and os.listdir(os.path.join(WLD.folder(), '_trash'))
    print('store: ok')
    return did


def sections(did):
    u = {x['tip']: x for x in WLD.aliens(did)}
    s = u['84']
    assert s['icon'] == 'npc_84_icon' and '1-1' in s['used_in'] and not s['changed']
    t = dict(s['full'], name='-=[ Dev ]=-', hp='5000', cargo={'0': 3, '1': 0})
    WLD.patch(did, 'npc.json', '/types/84', t)
    s = {x['tip']: x for x in WLD.aliens(did)}['84']
    assert s['changed'] and s['hp'] == 5000 and s['cargo'] == {'0': 3} and s['standard']['hp'] == 800
    try:
        WLD.patch(did, 'npc.json', '/types/84', {'$delete': True})
        raise AssertionError('the game\'s alien must not be deleted')
    except WLD.WorldError:
        pass
    new_ = dict(t, model='84', name='-=[ Özel ]=-')
    WLD.patch(did, 'npc.json', '/types/custom_1', new_)
    assert {x['tip']: x for x in WLD.aliens(did)}['custom_1']['new']
    # map: the spawn list (an unknown type is skipped, the count and zone are limited), the layout (safe zone, in, portal)
    WLD.patch(did, 'npc.json', '/maps/1/npc', [{'tip': '84', 'count': 999, 'region': [5000, 4000, 50]}, {'tip': 'none', 'count': 3},
                                                  {'tip': 'custom_1', 'count': 4}])
    hm = WLD.game_map(did, '1')
    assert [(g['tip'], g['count']) for g in hm['npc']] == [('84', WLD.COUNT_MAX), ('custom_1', 4)]
    assert hm['npc'][0]['region'] == [5000, 4000, 200] and hm['changed']['npc'] and hm['size'] == [21000, 13100]
    key = hm['portals'][0]['key']
    WLD.patch(did, 'map_layout.json', '/maps/1', {'safe': [[3000, 3000, 900]], 'lairs': {'84': [[100, 200]]},
                                                       'portals': {str(key): [4000, 5000]}})
    hm = WLD.game_map(did, '1')
    assert hm['safe'] == [[3000, 3000, 900]] and hm['portals'][0]['x'] == 4000 and hm['portals'][0]['moved']
    assert any(x['id'] == '1' and x['changed'] for x in WLD.maps(did))
    # shop and auction
    multiplier = WLD.shop(did)
    assert multiplier and all(isinstance(v, list) for v in multiplier.values())
    WLD.patch(did, 'shop', '/products/ammunition_laser_mcb-25', {'price': '3', 'currency': 'C', 'unneeded': 1})
    WLD.patch(did, 'shop', '/products/ammunition_laser_lcb-10', {'on_sale': False})
    assert WLD.read(did)['patches']['shop'] == {'/products/ammunition_laser_mcb-25': {'price': 3, 'currency': 'C'},
                                                 '/products/ammunition_laser_lcb-10': {'on_sale': False}}
    auction = WLD.auction(did)
    lot = [[l['loot'], l['group'], l['type'], l['count'], l['instant'], l['price']] for l in auction['lots'][:3]]
    lot.append(['ammunition_laser_ucb-100', 'battery', 'wrong', '5', 1, 900])
    lot.append(['ammunition_laser_ucb-100', 'battery', 'hour', 9, True, 9])       # the same (type, item) once
    WLD.patch(did, 'social.json', '/auction/lots', lot)
    auction = WLD.auction(did)
    assert len(auction['lots']) == 4 and auction['lots'][3] == {'loot': 'ammunition_laser_ucb-100', 'group': 'battery', 'type': 'hour', 'count': 5,
                                                          'instant': True, 'price': 900} and auction['changed']
    assert WLD.summary(did)['sections'] == {'maps': 2, 'alien_spawns': 2, 'quests': 0, 'shop': 2, 'auction': 1, 'boxes': 0, 'assembly': 0, 'gates': 0, 'events': 0, 'economy': 0, 'ships': 0}
    WLD.revert(did, section='auction')
    assert WLD.summary(did)['sections']['auction'] == 0
    print('sections: ok')


def a3(did):
    """Boxes and Booty, Galaxy Gates, the map's ores."""
    k = WLD.boxes(did)
    assert len(k['bonus']) > 5 and all(x['reward'] for x in k['boxes']) and 'X-2..X-8' in k['classes']
    WLD.patch(did, 'npc.json', '/bonus_boxes', [['ammunition_laser_ucb-100', '500'], ['', 3]])
    for bad in (lambda: WLD.patch(did, 'npc.json', '/bonus_boxes', []), lambda: WLD.patch(did, 'boxes.json', '/boxes/YOK', {'count': 1}),
                 lambda: WLD.patch(did, 'boxes.json', '/boxes/PIRATE_BOOTY', {'reward': [['x', 1, 0]]})):
        try:
            bad()
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    package = next(x for x in k['boxes'] if any(r[0] == 'package' for r in x['reward']))
    prow = next(r for r in package['reward'] if r[0] == 'package')
    WLD.patch(did, 'boxes.json', '/boxes/%s' % package['type'], {'reward': [prow, ['package', [['fake', 9]], 5], ['currency_uridium', [300, 100], '2.5']]})
    WLD.patch(did, 'boxes.json', '/boxes/PIRATE_BOOTY', {'count': 9, 'renew_sec': [100, 50], 'maps': ['X-1..X-8', 'none']})
    k = WLD.boxes(did)
    pb = next(x for x in k['boxes'] if x['type'] == 'PIRATE_BOOTY')
    pk = next(x for x in k['boxes'] if x['type'] == package['type'])
    assert pb['count'] == 9 and pb['renew_sec'] == [50, 100] and pb['maps'] == ['X-1..X-8'] and pb['changed'] and len(pb['reward']) > 10
    assert pk['reward'] == [prow, ['currency_uridium', [100, 300], 2.5]] and not k['bonus_4x_changed'] and k['bonus_changed']
    # gate: the structure from the standard, when the count changes the subgroups are proportional (each row at least 1, the total the new count)
    z = next(x for x in WLD.gates(did) if x['key'] == 'zeta')
    w0 = z['waves'][0]['alien_spawns'][0]
    WLD.patch(did, 'gates.json', '/gates/zeta', {'part': 10, 'hp': 0, 'reward': {'uridium': 99, 'none': 5, 'chance': [{'probability': 2}]},
                                                  'waves': [{'alien_spawns': [{'count': 80, 'hp': 1, 'type': 'x'}]}, 'corrupt'], 'new': 1})
    g = WLD.world_data(did, 'gates.json')['gates']['zeta']
    gb = WLD.raw('gates.json')['gates']['zeta']
    w = g['waves'][0]
    assert g['part'] == 10 and g['hp'] == 1 and g['reward']['uridium'] == 99 and 'none' not in g['reward'] and 'new' not in g
    assert g['reward']['chance'][0]['probability'] == 1.0 and w['alien_spawns'][0]['count'] == 80 and w['alien_spawns'][0]['hp'] == 1
    assert w['alien_spawns'][0]['type'] == w0['type'] and len(w['groups']) == len(gb['waves'][0]['groups'])
    assert sum(c for grp in w['groups'] for j, c in grp if j == 0) == 80 and all(c >= 1 for grp in w['groups'] for _, c in grp)
    WLD.patch(did, 'gates.json', '/gates/zeta', {'waves': [{'alien_spawns': [{'count': 1}]}]})     # at least as many as the group count
    w = WLD.world_data(did, 'gates.json')['gates']['zeta']['waves'][0]
    n = sum(1 for grp in w['groups'] for j, _ in grp if j == 0)
    assert w['alien_spawns'][0]['count'] == n and all(c == 1 for grp in w['groups'] for j, c in grp if j == 0)
    WLD.patch(did, 'gates.json', '/gates/zeta', {'part': 10})
    # ores: a map-specific value instead of the class's; all 0 -> no ore on the map
    c = WLD.ores(did, '8')
    assert not c['special'] and c['class_name'] == 'X-4' and c['count'] == WLD.raw('items.json')['ores']['maps']['X-4']
    WLD.patch(did, 'items.json', c['route'], {'0': 100, '5': 20, '99': 3})
    assert WLD.ores(did, '8')['count'] == {'0': 100, '5': 20} and WLD.ores(did, '8')['special']
    WLD.patch(did, 'items.json', '/ores/maps/2-3', {'1': 0})
    assert WLD.ores(did, '7')['count'] == {'1': 0}
    WLD.patch(did, 'items.json', '/ores/maps/2-3', {})
    assert WLD.ores(did, '7')['count'] == {'0': 0}
    WLD.revert(did, 'items.json', '/ores/maps/2-3')
    WLD.patch(did, 'items.json', '/ores/respawn_sec', [90, 30])
    assert WLD.ores(did, '8')['renew_sec'] == [30, 90] and any(x['id'] == '8' and x['changed'] for x in WLD.maps(did))
    try:
        WLD.patch(did, 'items.json', '/lasers/x', 1)
        raise AssertionError('path not allowed')
    except WLD.WorldError:
        pass
    assert WLD.game_map(did, '8')['ore']['special']
    o = WLD.summary(did)['sections']
    assert o['boxes'] == 3 and o['gates'] == 1, o
    print('boxes, gates, ores: ok')


def a4(did):
    """Events, rewards and economy, changing the gate alien, the quest texts in the game."""
    e = {x['key']: x for x in WLD.events(did)}
    h = e['halloween']
    assert h['type'] == 'map' and 'X-1' not in h['map']['selectable'] and h['world_status'] == 'calendar'
    WLD.patch(did, 'events.json', '/events/halloween', {'world_status': 'off', 'periods': h['periods'] + [['12-01', '12-07']],
                                                                'map': {'maps': ['X-1', 'X-2'], 'alien_spawns': [{'count': 30}], 'quota': {}, 'boss': {'count': 9}}})
    WLD.patch(did, 'events.json', '/events/agatus', {'world_status': 'on'})
    s = {x['key']: x for x in WLD.events(did)}
    h = s['halloween']
    assert h['world_status'] == 'off' and h['periods'][-1] == ['12-01', '12-07'] and h['map']['maps'] == ['X-2']
    assert h['map']['alien_spawns'][0]['count'] == 30 and h['map']['boss']['count'] == 9 and h['changed']
    sb = WLD.raw('events.json')['events']['sunburst']
    WLD.patch(did, 'events.json', '/events/sunburst', {'map': {'maps': ['X-3'], 'quota': {}}})
    dmg = WLD.world_data(did, 'events.json')['events']['sunburst']['map']
    assert dmg['maps'][0] == 'X-3' and all(m in dmg['maps'] for m in sb['map']['maps'] if not m.startswith('X-'))
    for bad in ({'periods': [['2026-01-01', '12-01']]}, {'periods': [['2026-02-30', '2026-03-01']]}):
        try:
            WLD.patch(did, 'events.json', '/events/halloween', bad)
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    WLD.revert(did, 'events.json', '/events/sunburst')
    # economy: the level and rank thresholds must rise; very large values (rounded in the browser) stay standard
    k = WLD.economy(did)
    lv = [x[1] for x in k['levels']]
    WLD.patch(did, 'levels.json', '/levels', [0] + [x // 2 for x in lv[1:]])
    assert WLD.economy(did)['levels'][1] == [2, 5000]
    WLD.patch(did, 'levels.json', '/levels', [float(x) for x in lv])
    assert '/levels' not in (WLD.read(did)['patches'].get('levels.json') or {})
    WLD.patch(did, 'levels.json', '/levels', [0] + [x // 2 for x in lv[1:]])
    for d, y, v in (('levels.json', '/levels', [0, 5, 5] + lv[3:]), ('ranks.json', '/thresholds', [1] + k['thresholds'][1:]), ('ranks.json', '/thresholds', [0, 1])):
        try:
            WLD.patch(did, d, y, v)
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    WLD.patch(did, 'ranks.json', '/formula', dict(k['formula'], npc='2', none=5))
    assert WLD.economy(did)['formula']['npc'] == 2.0 and 'none' not in WLD.economy(did)['formula']
    # gate: not replaced with a boss and a non-numeric type; only with the client's ship types
    WLD.patch(did, 'gates.json', '/gates/alpha', {'waves': [{'alien_spawns': [{'type': 'custom_1', 'count': 40}]}]})
    assert WLD.world_data(did, 'gates.json')['gates']['alpha']['waves'][0]['alien_spawns'][0]['type'] == '84'
    WLD.patch(did, 'gates.json', '/gates/alpha', {'waves': [{'alien_spawns': [{'type': '71', 'count': 40}]}]})
    a = WLD.world_data(did, 'gates.json')['gates']['alpha']['waves'][0]['alien_spawns'][0]
    assert a['type'] == '71' and a['display_name'] == '-=[ Lordakia ]=-' and a['hp'] == 2000 and a['count'] == 40
    assert next(x for x in WLD.gates(did) if x['key'] == 'alpha')['waves'][0]['alien_spawns'][0]['changed_kind']
    last = len(WLD.raw('gates.json')['gates']['zeta']['waves']) - 1
    z0 = WLD.raw('gates.json')['gates']['zeta']['waves'][last]['alien_spawns'][0]
    assert z0.get('permanent')
    WLD.patch(did, 'gates.json', '/gates/zeta', {'part': 10, 'waves': [{}] * last + [{'alien_spawns': [{'type': '71', 'count': 1}]}]})
    assert WLD.world_data(did, 'gates.json')['gates']['zeta']['waves'][last]['alien_spawns'][0]['type'] == z0['type']      # permanent boss
    # quest texts: the title and description to be shown in the game; on PLAY into the client's BepInEx folder
    qid = WLD.new_quest(did, 'Avcı Gecesi', 1, [{'type': 'box', 'target': 3}], [])
    WLD.save_quest(did, qid, {'description': '  Üç bonus kutusu topla.  '})
    WLD.save_quest(did, 20000, {'title': '  Yeni   başlık ', 'description': ''})
    m = WLD.quest_texts(did)
    assert m[str(qid)] == {'title': 'Avcı Gecesi', 'description': 'Üç bonus kutusu topla.'} and m['20000'] == {'title': 'Yeni başlık'}
    client = os.path.join(TMP, 'client')
    assert WLD.write_texts(client, did) == 0                     # not written if there is no BepInEx
    os.makedirs(os.path.join(client, 'BepInEx'))
    assert WLD.write_texts(client, did) == len(m)
    assert json.load(open(os.path.join(client, WLD.TEXT_FILE), encoding='utf8')) == m
    assert WLD.write_texts(client, 'standard') == 0 and json.load(open(os.path.join(client, WLD.TEXT_FILE), encoding='utf8')) == {}
    WLD.save_quest(did, 20000, {'title': ''})
    assert '20000' not in WLD.quest_texts(did)
    o = WLD.summary(did)['sections']
    assert o['events'] == 2 and o['economy'] == 2, o
    print('events, economy, gate alien, quest texts: ok')


def quests(did):
    g = WLD.quests(did)
    assert len(g) > 700
    q = next(x for x in g if x['conditions'] and x['conditions'][0]['type'] == 6)
    d = WLD.quest(did, q['id'])
    c = d['conditions'][0]
    WLD.save_quest(did, q['id'], {'level': 3, 'rewards': [['currency_uridium', 50]], 'conditions': [{'id': c['id'], 'target': 99, 'map': ['1-1']}],
                                   'previous': [2, q['id'], 'none'], 'off': True})
    d = WLD.quest(did, q['id'])
    assert d['level'] == 3 and d['rewards'] == [['currency_uridium', 50]] and d['conditions'][0]['target'] == 99 and d['off']
    assert d['conditions'][0]['sub'][-1] == {'type': 77, 'matches': ['@1-1']} and d['previous'] == [2] and d['changed']
    qid = WLD.new_quest(did, 'Avcı', 2, [{'type': 'hunt', 'matches': ['1'], 'target': 20}, {'type': 'exploring', 'matches': ['2-3']}],
                        [['currency_credits', 1000]])
    y = WLD.quest(did, qid)
    assert qid > WLD.NEW_QUEST and y['new'] and [c['type'] for c in y['conditions']] == [6, 34] and y['conditions'][1]['matches'] == ['@2-3']
    assert WLD.new_quest(did, 'İkinci', 1, [{'type': 'box', 'target': 5}], []) == qid + 1
    for bad in ([], [{'type': 'hunt', 'matches': []}], [{'type': 'uc'}]):
        try:
            WLD.new_quest(did, 'x', 1, bad, [])
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    try:
        WLD.patch(did, 'quests.json', '/quests/%d' % q['id'], {'$delete': True})
        raise AssertionError('the game\'s quest must not be deleted')
    except WLD.WorldError:
        pass
    WLD.patch(did, 'quest_extras.json', '/quests/%d' % (qid + 1), {'$delete': True})
    assert str(qid + 1) not in {str(x['id']) for x in WLD.quests(did)}
    # a whole category off and on in one request: the other edits of a quest stay, the untouched ones leave no patch
    before, was, edited = WLD.read(did)['patches'], WLD.quest(did, q['id']), WLD.summary(did)['sections']['quests']
    main = [x['id'] for x in g if not x['pool'] and not x['event'] and 2 in x['kinds'] and x['id'] != q['id']]
    assert len(main) > 500
    fresh = sum(x['id'] in main and not x['changed'] for x in g)        # those with no patch yet
    main.append(q['id'])                       # and the quest edited above
    import panel as PN
    r = PN.h_post('/api/world/quests_off', {'world': did, 'ids': main + [qid], 'off': True})
    assert {x['id'] for x in r['quests'] if x['off']} == set(main) | {qid}
    assert r['summary']['sections']['quests'] == edited + fresh
    assert WLD.quest(did, q['id']) == was
    for ids in (main + [123456789], 'x', None):
        try:
            WLD.switch_quests(did, ids, False)
            raise AssertionError('an unknown quest or a malformed list must be rejected')
        except WLD.WorldError:
            pass
    r = PN.h_post('/api/world/quests_off', {'world': did, 'ids': main + [qid], 'off': False})
    assert not any(x['off'] for x in r['quests']) and r['summary']['sections']['quests'] == edited
    assert WLD.quest(did, q['id']) == dict(was, off=False)
    WLD.switch_quests(did, [q['id']], True)
    assert WLD.read(did)['patches'] == before
    print('quests: ok')
    return q['id'], qid


SRV = r'''
import json, math, os, sys
sys.path.insert(0, %r)
import game_data, world, quest, shop, auction, paths
open(sys.argv[1], 'w', encoding='utf8').write(json.dumps({
  'summary': game_data.summary(),
  'name': world.CFG['types']['84']['name'], 'hp': world.CFG['types']['84']['hp'], 'special': 'custom_1' in world.CFG['types'],
  'npc': world.CFG['maps']['1']['npc'],
  'off': quest.QUESTS[%d].get('off'), 'new': %d in quest.QUESTS, 'shop': shop.WORLD_SHOP,
  'lot': len(auction.LOTS), 'safe': __import__('map_layout').safe_zones(1),
  'bonus': world.CFG['bonus_boxes'], 'box': __import__('loot').BOXES['PIRATE_BOOTY']['count'], 'ore': world.ORE['maps'].get('2-4'),
  'halloween': __import__('event_calendar').is_active('halloween'), 'agatus': __import__('event_calendar').forced('agatus'),
  'level': __import__('player_profile').level_for(10000), 'rank_npc': __import__('ranks').F['npc'],
  'gate_kind': __import__('galaxy_gates').K['gates']['alpha']['waves'][0]['alien_spawns'][0]['type'],
  'gate': __import__('galaxy_gates').K['gates']['zeta']['part'], 'gate_npc': world.CFG['types'].get(__import__('galaxy_gates').npc_type('zeta', 0, 0), {}).get('hp'),
}, ensure_ascii=False))
'''
OUTPUT = os.path.join(TMP, 'server.json')


def run(env, closed, new_):
    if os.path.exists(OUTPUT):
        os.remove(OUTPUT)
    p = subprocess.run([sys.executable, '-I', '-c', SRV % (SERVER, closed, new_), OUTPUT], env=env, cwd=SERVER)
    return p.returncode, (json.load(open(OUTPUT, encoding='utf8')) if os.path.exists(OUTPUT) else None)


def server(did, closed, new_):
    """The game server's modules take the world from OO_WORLD (a separate process: the modules read the data while importing)."""
    env = dict(os.environ, OO_WORLD=WLD.file_path(did), PYTHONIOENCODING='utf8')
    code, r = run(env, closed, new_)
    assert code == 0 and r, code
    assert r['name'] == '-=[ Dev ]=-' and r['hp'] == 5000 and r['special'] and r['off'] and r['new'], r
    assert r['npc'][0] == {'tip': '84', 'count': WLD.COUNT_MAX, 'region': [5000, 4000, 200]} and r['safe'] == [[3000, 3000, 900]]
    assert r['shop']['ammunition_laser_mcb-25'] == {'price': 3, 'currency': 'C'} and r['summary'].startswith('world: Zor Uzay 2')
    assert r['bonus'] == [['ammunition_laser_ucb-100', 500]] and r['box'] == 9 and r['ore'] == {'0': 100, '5': 20} and r['gate'] == 10, r
    assert not r['halloween'] and r['agatus'] and r['level'] == 3 and r['rank_npc'] == 2.0 and r['gate_kind'] == '71', r
    # standard world: no change
    env.pop('OO_WORLD')
    code, r = run(env, closed, new_)
    assert code == 0 and r['hp'] == 800 and not r['new'] and not r['off'] and not r['shop'] and r['summary'] == 'world: standard', r
    print('server (OO_WORLD): ok')


def shop_session(did):
    """The world's shop: the price and currency at purchase (every time: it can change while the game is open), absent from the list removed from sale and
    cannot be bought; refresh() updates the dict in place."""
    import shop as SHP
    import paths as PTH
    old = dict(SHP.WORLD_SHOP)
    SHP.WORLD_SHOP.clear()
    SHP.WORLD_SHOP.update(DATA.load('shop', WLD.read(did)['patches']['shop'])['products'])
    try:
        y = json.load(open(PTH.template('responses.json'), encoding='utf8'))
        k = SHP.catalog(y)
        m = SHP.Shop.__new__(SHP.Shop)
        m.lists, m.catalog, m.payment, m.extra_entry, m.credit = {}, {}, {}, {}, {}
        m.build_catalog(json.loads(json.dumps(y)))
        assert m.price('ammunition_laser_mcb-25') == ('credits', 3) and m.world_price('ammunition_laser_lcb-10') is None
        assert m.catalog['ammunition_laser_mcb-25']['currency'] == 'real'           # the catalog has no world; the price is in price()/shop_list
        SHP.WORLD_SHOP['ammunition_laser_mcb-25'] = {'price': 9, 'currency': 'U'}
        assert m.price('ammunition_laser_mcb-25') == ('uridium', 9)
        assert m.world_price('drone_iris') is None
        m.shop_gate = None
        assert not m.gate_ok('ammunition_laser_lcb-10') and m.gate_ok('ammunition_laser_mcb-25')
        assert any(x['lootId'] == 'ammunition_laser_mcb-25' and x['currency'] == 'U' for x in k['ammunition'])     # the catalog is standard
    finally:
        SHP.WORLD_SHOP.clear()
        SHP.WORLD_SHOP.update(old)
    print('shop: ok')


def share(did):
    """Share code, import report (disallowed path, broken value, different data), applying while the game is open (data.refresh) and
    the restart signature (live files are not counted)."""
    k = WLD.code(did)
    v = WLD.from_code('  ' + k[:40] + '\n' + k[40:] + ' ')       # spaces and line breaks are ignored
    assert k.startswith(WLD.CODE_PREFIX) and v['patches'] == WLD.read(did)['patches'] and v['sections'] == WLD.summary(did)['sections']
    assert set(v['data']) == {f for f in v['patches'] if f != 'shop'}
    for bad in ('merhaba', WLD.CODE_PREFIX + 'bozuk!!'):
        try:
            WLD.from_code(bad)
            raise AssertionError('an error was expected')
        except WLD.WorldError:
            pass
    v['data']['npc.json'] = 'old'
    v['patches'].setdefault('items.json', {})['/lazerler/x'] = 1
    v['patches']['npc.json']['/maps/2/npc'] = 'corrupt'
    new_, report = WLD.import_(v)
    assert report['data_differs'] == ['npc.json'] and report['skipped'] == 2 and any('/maps/2/npc' in x for x in report['issues'])
    assert WLD.read(new_)['patches']['npc.json']['/types/custom_1']['model'] == '84'          # the world's own type came too
    assert report['changes'] == sum(len(x) for x in WLD.read(new_)['patches'].values())
    try:
        WLD.import_(dict(v, openorbit_world=WLD.VERSION + 1))
        raise AssertionError('the new version must be rejected')
    except WLD.WorldError:
        pass
    # while the game is open: only the change of live files is reported
    os.environ['OO_WORLD'] = WLD.file_path(new_)
    DATA._WORLD = None
    try:
        DATA.world()
        assert DATA.refresh() == []
        import processes as PR
        signature = PR.world_signature(WLD.file_path(new_))
        time.sleep(0.05)
        WLD.patch(new_, 'shop', '/products/ammunition_laser_mcb-25', {'price': 11, 'currency': 'U'})
        os.utime(WLD.file_path(new_), (time.time() + 2, time.time() + 2))
        assert DATA.refresh() == ['shop'] and DATA.refresh() == [] and PR.world_signature(WLD.file_path(new_)) == signature
        WLD.patch(new_, 'npc.json', '/maps/3/bonus_boxes', 33)
        os.utime(WLD.file_path(new_), (time.time() + 4, time.time() + 4))
        assert DATA.refresh() == [] and PR.world_signature(WLD.file_path(new_)) != signature
    finally:
        os.environ.pop('OO_WORLD', None)
        DATA._WORLD = None
    print('sharing and live application: ok')


def region():
    """Spawn zone: the aliens of a type spawn inside the circle (world.zone_spot)."""
    import world as WD
    w = WD.World.__new__(WD.World)
    w.map_id, w.map_w, w.map_h = '1', 21000, 13100        # world.World: the map id is text (the npc.json key)
    old = WD.CFG['maps']['1']['npc']
    WD.CFG['maps']['1']['npc'] = [{'tip': '84', 'count': 5, 'region': [6000, 5000, 1500]}, {'tip': '71', 'count': 2}]
    try:
        for _ in range(200):
            x, y = w.zone_spot('84')
            assert math.hypot(x - 6000, y - 5000) <= 1501
        assert w.zone_spot('71') is None
    finally:
        WD.CFG['maps']['1']['npc'] = old
    print('spawn zone: ok')


def process_and_save(did):
    import processes as PR
    p = WLD.file_path(did)
    signature = PR.world_signature(p)
    assert signature[0] == os.path.normcase(p) and PR.world_signature(None) is None
    y = PR.Manager(os.path.join(TMP, 'logs'), log=lambda *a: None)
    y.running = lambda: True
    y.profile, y.world = 'p.json', signature
    assert not y.needs_restart('p.json', world=p) and y.needs_restart('p.json', world=None)
    WLD.patch(did, 'npc.json', '/maps/4/bonus_boxes', 7)          # edited after the world was opened: restart
    assert y.needs_restart('p.json', world=p)
    import panel as PN
    k = PN.SAV.create('Pilot', 'Deneme', 2) if hasattr(PN.SAV, 'create') else None
    sid = k if isinstance(k, str) else (k or {}).get('id') or PN.SAV.slots()[0]
    assert PN.world_file(sid) is None and PN.world_info(None)['standard']
    r = PN.h_post('/api/saves/world', {'id': sid, 'world': did})
    assert next(x for x in r['saves'] if x['id'] == sid)['world'] == did and PN.world_file(sid) == p
    assert next(w for w in r['entries'] if w['id'] == did)['users'][0]['id'] == sid
    copy = PN.SAV.duplicate(sid, 'Kopya')
    assert PN.SAV.meta(copy).get('world') == did                     # the default world passes to the copy
    # panel endpoints
    assert PN.h_get('/api/world/section', {'world': did, 'section': 'auction'})['lots']
    assert PN.h_get('/api/world', {'world': did})['id'] == did
    o = PN.h_post('/api/world/patch', {'world': did, 'file': 'npc.json', 'route': '/maps/2/bonus_boxes', 'value': 3})
    assert o['sections']['maps'] == 6         # 1-1 spawn + bonus, 2-4 ore, ore respawn, the bonus of 4 and 2
    # Play with Friends > Host: the server's world (empty: the save's world); a deleted world falls back to the save's
    friends = PN.h_get('/api/friend', {})
    assert friends['world']['choice'] == '' and friends['world']['valid']['id'] == did and PN.world_file(sid, True) == p
    friends = PN.h_post('/api/friend/settings', {'world': 'standard'})
    assert friends['world']['choice'] == 'standard' and friends['world']['valid']['standard'] and PN.world_file(sid, True) is None
    assert PN.world_file(sid) == p and PN.CFG.get('friend_password') == ''         # the same as the single-player save's; the password did not change
    elsewhere = WLD.create('Host dünyası')
    PN.h_post('/api/friend/settings', {'world': elsewhere, 'password': 'x'})
    assert PN.world_file(sid, True) == WLD.file_path(elsewhere) and PN.CFG.get('friend_password') == 'x'
    try:
        PN.h_post('/api/friend/settings', {'world': 'no_such'})
        raise AssertionError('a nonexistent world must be rejected')
    except PN.Error:
        pass
    WLD.remove(elsewhere)
    assert PN.world_file(sid, True) == p and PN.h_get('/api/friend', {})['world']['choice'] == ''
    PN.h_post('/api/friend/settings', {'world': '', 'password': ''})
    r = PN.h_post('/api/world/delete', {'id': did})
    assert PN.SAV.meta(sid).get('world') is None and PN.world_file(sid) is None
    print('process, save and panel: ok')


if __name__ == '__main__':
    try:
        patches()
        did = storage()
        sections(did)
        a3(did)
        a4(did)
        closed, new_ = quests(did)
        server(did, closed, new_)
        shop_session(did)
        share(did)
        region()
        process_and_save(did)
        print('OK: game_data.py patches, world store and draft, patch filter, aliens, maps, quests, shop, auction, '
              'boxes, gates, ores, events, economy, quest texts, sharing, live application, the server\'s world, spawn zone, the save\'s default world, panel endpoints')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
