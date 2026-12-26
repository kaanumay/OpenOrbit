"""Profile test: are the client's requests written to the profile, reflected in the commands generated at login, and kept in the file?

Usage: python -I test_player_profile.py   (with the seed of data/login.json if it exists, otherwise with the default pilot)
"""
import os, sys, json, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
import protocol as P          # noqa: E402
from player_profile import Profile     # noqa: E402


def roundtrip(width):
    name, fields = width
    mid, n, out, left, err = P.decode_message(P.encode_message(name, fields))
    assert n == name and not left and not err, (name, left, err)
    return out


def web_funcs(path):
    """web.py's login functions (functions only; loading the module starts the servers)."""
    import ast, time, threading
    src = open(os.path.join(SERVER, 'web.py'), encoding='utf8').read()
    tree = ast.parse(src)
    names = ('profile', 'auto_start', 'login_node', 'web_settings_path', 'web_settings', 'stored_lang', 'set_lang', 'redirect_page', 'ship_model',
             'ship_name', 'FACTIONS', '_MODELS')
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names
                 or isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names]
    ns = {'os': os, 'json': json, 'time': time, 'BASE': 'http://127.0.0.1/', 'SESSION': 'x', 'PROFILE_PATH': path, 'HERE': SERVER,
          'lock': threading.Lock(), 'UID': None, 'CHAT_HOST': '127.0.0.1:7771'}
    exec(compile(tree, 'web.py', 'exec'), ns)
    return ns


def web_lang(path):
    """The language chosen on the login screen (setLang.php) is in web_settings.json next to the profile; the web login gives it as lang (H88)."""
    ns = web_funcs(path)
    sp = ns['web_settings_path']()
    if os.path.exists(sp):
        os.remove(sp)
    assert ns['login_node']()['lang'] == 'en'
    ns['set_lang'](b'lang=tr')
    assert os.path.dirname(sp) == os.path.dirname(os.path.abspath(path)) and ns['login_node']()['lang'] == 'tr'
    # the client takes the language from the embedded browser's lang cookie (GameLoadingManager.OpenWebLogin): the login page writes it
    assert 'document.cookie="lang=tr; path=/"' in ns['redirect_page']() and 'dosid=x' in ns['redirect_page']()
    for bad in (b'lang=../x', b'lang=', b'foo=de'):              # an invalid request does not change the language
        ns['set_lang'](bad)
    assert web_funcs(path)['login_node']()['lang'] == 'tr'
    ns['set_lang'](b'lang=de')
    assert ns['login_node']()['lang'] == 'de'
    json.dump({'lang': '"><script>'}, open(sp, 'w', encoding='utf8'))       # a hand-corrupted file cannot get into the page
    assert ns['login_node']()['lang'] == 'en' and 'lang=' not in ns['redirect_page']()
    os.remove(sp)


def web_display2d(path):
    """web.py'nin login_node'u -> display2d."""
    node = web_funcs(path)['login_node']()
    # the formats the client parses: time HH:mm, date dd.MM.yyyy (H78; with a seconds/ISO format the HUD time stayed fixed)
    import re
    assert re.fullmatch(r'\d\d:\d\d', node['serverInfo']['serverTime']), node['serverInfo']
    assert re.fullmatch(r'\d\d\.\d\d\.\d{4}', node['serverInfo']['serverDate']), node['serverInfo']
    return node['display2d']


def bar_layout(path, seed):
    """UI configuration: the positions of the dragged bars (WindowSettingsRequest) come back at the next login with UILayoutCommand and
    MenuInitializationCommand (user 2026-10-18: the positions were reset on logout)."""
    gp = (__import__('paths').template('login.json') or '')
    tpl = next((m for m in json.load(open(gp, encoding='utf8')).get('ready', []) if m['_m'] == 'MenuInitializationCommand'), None) \
        if os.path.exists(gp) else None
    pr = Profile(seed, path)
    before = roundtrip(pr.generate('@arayuz'))
    pr.apply('WindowSettingsRequest', {'minimapScale': 7, 'mainmenuPosition': '41.5,80.25', 'barStatus': '',
                                       'genericFeatureMenuPosition': '60.5,12', 'genericFeatureMenuOrder': '2',
                                       'gameFeatureMenuPosition': '3.25,40', 'gameFeatureMenuOrder': '1',
                                       'slotmenuPosition': '30.5,60.75', 'slotMenuOrder': '2',
                                       'slotmenuPremiumPosition': '26.10442,93.5498', 'slotMenuPremiumOrder': '1',
                                       'slotmenuProActionPosition': '72.71974,93.99745', 'slotMenuProActionOrder': '9',   # invalid
                                       'stageSize': '', 'hideAllWindows': False})
    pr.save()
    pr = Profile(None, path)
    lay = roundtrip(pr.generate('@arayuz'))
    bars = {b['featureBarType']: b for b in lay['featureBars']}
    assert (bars[1]['featureBarPosition'], bars[1]['featureBarOrder']) == ('3.25,40', '1'), bars[1]
    assert (bars[2]['featureBarPosition'], bars[2]['featureBarOrder']) == ('60.5,12', '2'), bars[2]
    if 3 in bars:                                                    # the new feature bar with the game bar (layout from the template)
        assert bars[3]['featureBarPosition'] == '3.25,40'
        assert bars[3]['featureBarOrder'] == next(b for b in before['featureBars'] if b['featureBarType'] == 3)['featureBarOrder']
    assert [len(b['featureBarItems']) for b in lay['featureBars']] == [len(b['featureBarItems']) for b in before['featureBars']]
    assert roundtrip(pr.generate('@ayarlar'))['windowSettingsModule']['minmapScale'] == 7
    if tpl:
        m = roundtrip(('MenuInitializationCommand', pr.patch_template('MenuInitializationCommand', tpl)))
        sb = {b['slotBarId']: b for b in m['slotBars']}
        assert m['itemBarPosition'] == '41.5,80.25', m['itemBarPosition']
        assert (sb['standardSlotBar']['slotBarPosition'], sb['standardSlotBar']['slotBarOrder']) == ('30.5,60.75|0,0', '2')
        assert (sb['premiumSlotBar']['slotBarPosition'], sb['premiumSlotBar']['slotBarOrder']) == ('26.10442,93.5498|0,0', '1')
        assert sb['proActionBar']['slotBarPosition'] == '72.71974,93.99745|0,0' and sb['proActionBar']['slotBarOrder'] == '0'
        assert tpl['itemBarPosition'] == '50,90.273'                    # the template does not change
    # a profile never dragged: the template's places
    os.remove(path)
    pr = Profile(seed, path)
    if tpl:
        m = pr.patch_template('MenuInitializationCommand', tpl)
        assert m['itemBarPosition'] == tpl['itemBarPosition']
        assert next(b for b in m['slotBars'] if b['slotBarId'] == 'standardSlotBar')['slotBarPosition'] == \
            next(b for b in tpl['slotBars'] if b['slotBarId'] == 'standardSlotBar')['slotBarPosition']
    os.remove(path)


def button_order(path, seed):
    """The second row's fixed order (player_profile.second_row): event and match windows behind the buttons that are always there, so none of
    these moves when an event starts or a match ends; the same whatever order an older save has them in."""
    pr = Profile(seed, path)
    import player_profile as PP
    row = lambda: next(b for b in pr.generate('@arayuz')[1]['featureBars'] if b['featureBarType'] == 3)['featureBarItems']
    off = {k: (lambda: False) for k in PP.EVENT_WINDOWS}
    pr.window_hooks.update(off)
    ids = [it['itemId'] for it in row()]
    always = [it['itemId'] for it in row() if it['visible']]
    assert always[-len(PP.MODE_WINDOWS):] == list(PP.MODE_WINDOWS) and {'synthesis', 'logbook', 'new_shop'} < set(always), always
    assert ids[-len(PP.MATCH_WINDOWS):] == list(PP.MATCH_WINDOWS), ids
    for k in set(ids) & set(PP.EVENT_WINDOWS):                # one window comes: the others keep their places in front of it
        pr.window_hooks.update(dict(off, **{k: lambda: True}))
        assert [it['itemId'] for it in row() if it['visible']] == always + [k], k
    for bar in pr.d['ui']['featureBars']:                      # an older save's order of the mode and event windows
        moved = [it for it in bar['featureBarItems'] if it['itemId'] in PP.EVENT_WINDOWS or it['itemId'] in PP.MODE_WINDOWS]
        bar['featureBarItems'] = [it for it in bar['featureBarItems'] if it not in moved] + moved[::-1]
    assert [it['itemId'] for it in row()] == ids
    if os.path.exists(path):
        os.remove(path)


def hidden_buttons(path, seed):
    """Menu buttons hidden on the panel (settings.hidden_buttons): invisible and closed in the login's UILayoutCommand and in every
    WindowItemCommand the server sends (player_profile.hide_buttons); shown again, a button gets its own visibility back."""
    import settings as SET
    import player_profile as PP
    s = SET.BY_KEY['hidden_buttons']
    assert s['type'] == 'list' and len(s['ids']) == len(s['options']) == len(set(s['ids']))
    assert not {'hangar', 'stellar_pathfinder', 'vouchers', 'settings', 'logout'} & set(s['ids'])    # the login needs them / no other way back
    assert SET.clean({'hidden_buttons': ['quests', 'nope', 'chat', 3]}) == {'hidden_buttons': ['chat', 'quests']}    # schema order, known ids
    assert SET.clean({'hidden_buttons': 'chat'}) == {}
    assert dict(SET.summary({'hidden_buttons': ['chat', 'quests']}))['Hidden menu buttons'] == 'Chat, Quests'
    cfg = path + '.settings.json'
    pr = Profile(seed, path)
    items = lambda: {it['itemId']: it for bar in pr.generate('@arayuz')[1]['featureBars'] for it in bar['featureBarItems']}
    shown = items()
    try:
        SET.write(cfg, {'hidden_buttons': ['quests', 'rankings']})
        SET.configure(path=cfg)
        now = items()
        assert not now['quests']['visible'] and not now['quests']['maximized'] and not now['rankings']['visible']
        assert {k: v['visible'] for k, v in now.items() if k not in ('quests', 'rankings')} == \
            {k: v['visible'] for k, v in shown.items() if k not in ('quests', 'rankings')}
        roundtrip(pr.generate('@arayuz'))
        out = PP.hide_buttons([('WindowItemCommand', dict(shown['quests'], visible=True, maximized=True)),        # opened on purpose: stays open
                               ('WindowItemCommand', dict(shown['chat'], visible=True)), ('LegacyModule', {'message': '0|x'})], pr.hidden_buttons())
        assert [(f.get('visible'), f.get('maximized')) for n, f in out] == [(False, True), (True, shown['chat'].get('maximized')), (None, None)]
        assert pr.window_item('quests')['visible'] is False
        top = next(b for b in pr.generate('@arayuz')[1]['featureBars'] if b['featureBarType'] == 1)['featureBarItems']
        assert {it['itemId'] for it in top if it['itemId'] in s['ids'] or it['visible']} == set(SET.TOP_ROW)
        pet = pr.d.pop('pet', None)
        for hide, left in ((s['ids'], {'user'}), ([i for i in s['ids'] if i != 'pet'], {'user'}), ([i for i in s['ids'] if i != 'log'], {'log'})):
            SET.write(cfg, {'hidden_buttons': hide})                  # the client's menu needs one button in the top row
            SET.configure(path=cfg)
            assert {i for i in SET.TOP_ROW if items()[i]['visible']} == left, (left, hide)
        if pet:
            pr.d['pet'] = pet
    finally:
        SET.configure(path=False)
        os.remove(cfg)
    assert pr.window_item('quests')['visible'] == shown['quests']['visible']
    assert PP.hide_buttons([('WindowItemCommand', {'itemId': 'quests', 'visible': True})], pr.hidden_buttons())[0][1]['visible'] is True


def settings_tab(seed):
    """Settings window check (2026-12-08): in a new profile the Gameplay boxes go with the values the server applies, "Log into client
    automatically" is reflected in the login data (autoStartEnabled), "Show items not owned" shows ammunition that is not owned in grey."""
    path = os.path.join(tempfile.gettempdir(), 'oo_test_profile_settings.json')
    if os.path.exists(path):
        os.remove(path)
    pr = Profile(seed, path)
    gp = roundtrip(pr.generate('@ayarlar'))['gameplaySettingsModule']
    assert not gp['notSet'] and not gp['autoStart'], gp
    for k in ('autoBoost', 'autoRefinement', 'quickslotStopAttack', 'autoChangeAmmo', 'autoBuyGreenBootyKeys'):
        assert gp[k] == pr.gameplay(k), (k, gp[k])         # the box shows what the server applies
    pr.save(force=True)
    assert web_funcs(path)['login_node']()['autoStartEnabled'] == 0
    pr.apply('GameplaySettingsRequest', dict(gp, autoStart=True))
    pr.save(force=True)
    assert web_funcs(path)['login_node']()['autoStartEnabled'] == 1
    mid = 'ammunition_laser_cbo-100'
    pr.d['ammunition'].pop(mid, None)
    pr.menu_status_cache[mid] = {'_': 'MenuItemStatusCommand', 'menuItemId': mid, 'visible': False, 'available': False,
                                 'activatable': False, 'selected': False, 'counterValue': 0}
    assert not pr.menu_status(mid)['visible']
    pr.apply('DisplaySettingsRequest', {'showNotOwnedItems': True})
    st = pr.menu_status(mid)
    assert st['visible'] and not st['available'] and not st['activatable'], st
    pr.apply('DisplaySettingsRequest', {'showNotOwnedItems': False})
    assert not pr.menu_status(mid)['visible']
    # Settings > Reset: the window's modules and the keys go back to the seed's; window layout stays
    pr.apply('AudioSettingsRequest', {'sound': 51, 'music': 6, 'voice': 7, 'playCombatMusic': False})
    pr.apply('UserKeyBindingsUpdate', {'changedKeyBindings': [{'_': 'UserKeyBindingsModule', 'actionType': 7, 'keyCodes': [85],
                                                               'parameter': 0, 'charCode': 0}]})
    pr.apply('WindowSettingsRequest', {'minimapScale': 7})
    fresh = pr._from_seed(pr.seed)
    pr.apply('ResetSettingsRequest', {})
    for k in ('displaySettingsModule', 'gameplaySettingsModule', 'audioSettingsModule', 'qualitySettingsModule'):
        assert pr.d['settings'].get(k) == fresh['settings'].get(k), k
    assert pr.d['key_bindings'] == fresh['key_bindings']
    assert pr.d['settings']['windowSettingsModule']['minmapScale'] == 7
    assert not roundtrip(pr.generate('@ayarlar'))['gameplaySettingsModule']['autoStart']
    os.remove(path)


def main():
    gp = (__import__('paths').template('login.json') or '')
    seed = json.load(open(gp, encoding='utf8')).get('seed') if os.path.exists(gp) else None
    path = os.path.join(tempfile.gettempdir(), 'oo_test_profile.json')
    if os.path.exists(path):
        os.remove(path)
    pr = Profile(seed, path)

    # every marker must be encodable and decodable
    for mk in ('@gemi', '@ayarlar', '@tuslar', '@arayuz', '@madenler', '@formasyon', '@giris_yaniti', '@isaret'):
        roundtrip(pr.generate(mk, {'posX': 0, 'posY': 0, 'peaceRadius': 10 ** 9}))

    pr.apply('GameplaySettingsRequest', {'autoBoost': False, 'autoStart': True, 'showLowHealthWarning': False})
    pr.apply('AudioSettingsRequest', {'sound': 37, 'music': 12, 'voice': 5, 'playCombatMusic': False})
    pr.apply('UserKeyBindingsUpdate', {'changedKeyBindings': [{'_': 'UserKeyBindingsModule', 'actionType': 7, 'keyCodes': [97],
                                                               'parameter': 0, 'charCode': 0}]})
    bars = pr.d['ui'].get('featureBars') or []
    win = next((it['itemId'] for b in bars for it in b.get('featureBarItems', [])), None)
    if win:
        pr.apply('UIWindowUpdateRequest', {'itemId': win, 'posX': 123, 'posY': -45, 'width': 210, 'height': 99, 'maximized': False})
    pr.apply('MoveRequest', {'positionX': 1, 'positionY': 2, 'targetX': 4321, 'targetY': 1234})
    pr.save()

    pr2 = Profile(None, path)   # reload from the file (no seed)
    s = roundtrip(pr2.generate('@ayarlar'))
    g, a = s['gameplaySettingsModule'], s['audioSettingsModule']
    assert g['autoStart'] is True and g['autoBoost'] is False and g['showLowHealthWarning'] is False, g
    assert (a['sound'], a['music'], a['voice'], a['playCombatMusic']) == (37, 12, 5, False), a
    if 'notSet' in g:
        assert g['notSet'] is False
    k = roundtrip(pr2.generate('@tuslar'))['changedKeyBindings']
    assert any(b['actionType'] == 7 and b['parameter'] == 0 and b['keyCodes'] == [97] for b in k), k
    if win:
        lay = roundtrip(pr2.generate('@arayuz'))
        it = next(i for b in lay['featureBars'] for i in b['featureBarItems'] if i.get('itemId') == win)
        assert (it['posX'], it['posY'], it['width'], it['height'], it['maximized']) == (123, -45, 210, 99, False), it
    ship = roundtrip(pr2.generate('@gemi'))
    assert (ship['x'], ship['y']) == (4321, 1234) and ship['refreshMap'] is True, ship
    # saving: if the target file is temporarily locked (Windows "Access denied") it is retried
    import player_profile as PR
    real = PR.os.replace
    fails = [2]

    def flaky(a, b):
        if fails[0]:
            fails[0] -= 1
            raise PermissionError(13, 'Access denied')
        return real(a, b)
    PR.os.replace = flaky
    try:
        pr2.d['pilot']['userName'] = 'lock-attempt'
        pr2.save(force=True)
        assert fails[0] == 0 and Profile(None, path).d['pilot']['userName'] == 'lock-attempt'
        fails[0] = 99
        try:
            pr2.save(force=True)
            assert False, 'if always locked, the error must be raised'
        except PermissionError:
            pass
    finally:
        PR.os.replace = real
    # old profiles had qualityExplosion saved byte-swapped (the client's 3 -> 768; protocol.py FIXES): fixed on load
    pr2.d['settings'].setdefault('qualitySettingsModule', {})['qualityExplosion'] = 768
    pr2.save(force=True)
    assert Profile(None, path).d['settings']['qualitySettingsModule']['qualityExplosion'] == 3
    # when quality was never saved (notSet) a high preset goes (the client's default 0: engine trail off); the player's choice is kept
    pr2.d['settings']['qualitySettingsModule'].update(notSet=True, qualityEngine=0, qualityShip=0)
    q = roundtrip(pr2.generate('@ayarlar'))['qualitySettingsModule']
    assert not q['notSet'] and q['qualityEngine'] == q['qualityShip'] == q['qualityPresetting'] == 3
    assert pr2.d['settings']['qualitySettingsModule']['notSet']
    pr2.apply('QualitySettingsRequest', {'qualityEngine': 1, 'qualityShip': 0})
    q = roundtrip(pr2.generate('@ayarlar'))['qualitySettingsModule']
    assert (q['qualityEngine'], q['qualityShip']) == (1, 0)
    # a broken signature saved before H229 (the client's default: notSet false, preset 3, ship/engine/explosion/collectable 0) is repaired on load
    # (engine trail); a Low preset and other mixes stay as they are (user report 2026-10-26)
    four = dict(qualityShip=0, qualityEngine=0, qualityExplosion=0, qualityCollectables=0)

    def quality(**kw):
        m = dict(notSet=False, qualityPresetting=3, qualityCustomized=True, **four)
        m.update(kw)
        pr2.d['settings']['qualitySettingsModule'].update(m)
        pr2.save(force=True)
        return Profile(None, path)
    pr3 = quality()
    assert [pr3.d['settings']['qualitySettingsModule'][k] for k in four] == [3, 3, 3, 3]
    q = roundtrip(pr3.generate('@ayarlar'))['qualitySettingsModule']
    assert not q['notSet'] and q['qualityEngine'] == q['qualityShip'] == q['qualityExplosion'] == q['qualityCollectables'] == 3
    for mix in (dict(qualityPresetting=0), dict(qualityPresetting=2), dict(qualityEngine=1), dict(qualityShip=3),
                dict(qualityExplosion=1), dict(qualityCollectables=3), dict(qualityPresetting=-1)):
        pr3 = quality(**mix)
        got = {k: pr3.d['settings']['qualitySettingsModule'][k] for k in four}
        assert got == dict(four, **{k: v for k, v in mix.items() if k in four}), (mix, got)
        assert pr3.d['settings']['qualitySettingsModule']['qualityPresetting'] == mix.get('qualityPresetting', 3), mix
    # 2D choice: DisplaySettingsRequest to the profile, the web login gives it as display2d (the client sets the mode from here at every login; H73)
    pr2.apply('DisplaySettingsRequest', {'displayUse2d': True})
    pr2.save(force=True)
    assert web_display2d(path) == 2
    pr2.apply('DisplaySettingsRequest', {'displayUse2d': False})
    pr2.save(force=True)
    assert web_display2d(path) == 1
    web_lang(path)
    os.remove(path)
    bar_layout(path, seed)
    settings_tab(seed)
    button_order(path, seed)
    hidden_buttons(path, seed)
    if os.path.exists(path + '.tmp'):
        os.remove(path + '.tmp')
    print('OK: settings, key bindings, window (%s), the places of the UI bars, hidden menu buttons, position and login language are kept' % win)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
