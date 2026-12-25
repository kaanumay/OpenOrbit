"""Test of the panel's languages and the setup wizard (no client, without starting the server; lang.py, the translation catalog, panel.py):
- coverage: the UI's T()/N() texts, Python's _() texts and ValueError patterns, the settings schema, groups, presets, event
  descriptions and the Turkish event names, backup kinds, port names are in tr.json; placeholders ({0}, %s) are the same in both languages; no unused
  translation; each of the other languages (lang.LANGUAGES) is complete too, with the same placeholders and no unused text;
- lang.py: in Turkish the text as is, in English from the dictionary, formatting, a text missing from the dictionary falls back to English, and if
  that is missing to Turkish; the days and months of every language; /api/languages;
- API: the wizard opens when no language is chosen (panel.lang None, setup_done False); in English the warnings, errors, settings schema, summary and
  events are in English; the wizard's path: language, game folder (the parent folder if DarkOrbit_Data is chosen), first pilot, preset and display,
  setup_done.
The real save and settings are not used (temporary folder).

Usage: python -I test_panel_lang.py
"""
import ast, json, os, re, shutil, sys, tempfile

TMP = tempfile.mkdtemp(prefix='do_panel_dil_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # paths.py: instead of the real save/
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
PANEL = os.path.join(SERVER, 'panel')
sys.path.insert(0, SERVER)
sys.path.insert(0, PANEL)
import settings as SET             # noqa: E402
import lang as D               # noqa: E402
import names as NAMES          # noqa: E402

TR = json.load(open(D.DICTIONARY, encoding='utf8'))                # catalog: English id -> Turkish
EN = {v: k for k, v in TR.items()}                                     # Turkish text -> English id (for readable tests)
TR_LETTERS = re.compile('[çğıöşüÇĞİÖŞÜ]')


def js_strings():
    """The T('...') and N('...') texts in panel.js, ship3d.js (3D ships), world_editor.js (World Editor), saves.js (Saves, character editor), bots.js (Bots), pilot.js (Auto Mode)
    and achievements.js (Achievements)."""
    src = ''.join(open(os.path.join(PANEL, 'ui', f), encoding='utf8').read() for f in ('panel.js', 'ship3d.js', 'world_editor.js', 'saves.js', 'bots.js', 'pilot.js', 'achievements.js'))
    out = set()
    for m in re.finditer(r"""\b[TN]\(\s*(['"])((?:\\.|(?!\1).)*)\1""", src):
        out.add(re.sub(r'\\(.)', r'\1', m.group(2)))
    return out


def py_strings():
    """The _('...') texts in the panel modules and the ValueError patterns of profile_tool and save_editor (the panel builds them in its own language)."""
    out = set()
    for f in sorted(os.listdir(PANEL)):
        if not f.endswith('.py'):
            continue
        tree = ast.parse(open(os.path.join(PANEL, f), encoding='utf8').read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                fn = n.func
                if isinstance(fn, ast.Name) and fn.id == '_':
                    out.add(n.args[0].value)
                elif f in ('profile_tool.py', 'save_editor.py') and isinstance(fn, ast.Name) and fn.id == 'ValueError' and not n.args[0].value.startswith(('kullanım', 'usage')):
                    out.add(n.args[0].value)
    return out


def remote_strings():
    """The refusal patterns of another server (multiplayer.refused, valid_profile reasons; the panel shows them in its own language with lang.remote) and the
    LLM provider / built-in model errors the panel translates with _(str(e))."""
    out = set()
    srv = os.path.dirname(PANEL)
    for f, kinds in (('multiplayer.py', None), (os.path.join('bot', 'llm_provider.py'), ('ProviderError',)),
                     (os.path.join('bot', 'llm_server.py'), ('RuntimeError',))):
        tree = ast.parse(open(os.path.join(srv, f), encoding='utf8').read())
        for n in ast.walk(tree):
            if kinds is None and isinstance(n, ast.Call) and getattr(n.func, 'id', None) == 'refused' and len(n.args) > 2:
                out.add(n.args[2].value)
            elif kinds is None and isinstance(n, ast.FunctionDef) and n.name == 'valid_profile':
                out |= {r.value.value for r in ast.walk(n) if isinstance(r, ast.Return) and isinstance(r.value, ast.Constant) and r.value.value}
            elif kinds and isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and getattr(n.exc.func, 'id', None) in kinds \
                    and n.exc.args and isinstance(n.exc.args[0], ast.Constant):
                out.add(n.exc.args[0].value)
    return out


def dynamic_strings():
    """Texts that go to _() or T() through a variable: settings schema, events, backup kinds, port names ..."""
    import panel as PN
    import event_calendar as CAL
    import saves as SM
    import processes as PR
    out = set()
    for s in SET.SCHEMA:
        out |= {s['name'], s['description']} | set(s.get('options') or []) | ({s['unit']} if s.get('unit') else set())
        out |= set(s.get('option_description') or [])
    out |= {a for k, a in SET.GROUPS}
    for p in SET.PRESETS.values():
        out |= {p['name'], p['description']}
    out |= set(PN.EVENT_DESCRIPTIONS.values()) | set(PN.SESSION_NAMES.values())
    out |= {e['name'] for e in CAL.EVENTS.values() if e.get('name') in TR}           # names of events that had Turkish names (now English)
    out |= set(SM.KIND_NAMES.values()) | set(PR.PORT_NAMES.values()) | {'Web', EN['Oyun']}
    out |= {EN[x] for x in ('Silmek', 'Düzenlemek', 'Geri yüklemek', 'Bu işlem')}   # saves.guard
    return out


def holders(s):
    return sorted(re.findall(r'\{\d+\}', s)), re.findall(r'%[sdr]', s)


def coverage():
    need = js_strings() | py_strings() | dynamic_strings() | remote_strings()
    need.discard('')
    missing = sorted(k for k in need if k not in TR)
    assert not missing, 'tr.json is missing (%d):\n%s' % (len(missing), '\n'.join(missing))
    stale = sorted(k for k in TR if k not in need)
    assert not stale, 'tr.json has unused (%d):\n%s' % (len(stale), '\n'.join(stale))
    bad = [k for k, v in TR.items() if not isinstance(v, str) or not v.strip() or holders(k) != holders(v)]
    assert not bad, 'empty translation or one that does not keep the placeholders:\n%s' % '\n'.join(bad)
    left = [k for k in TR if TR_LETTERS.search(k)]
    assert not left, 'Turkish letters left in the source (English) text:\n%s' % '\n'.join(left)
    assert not os.path.exists(os.path.join(D.UI_DIR, 'en.json')), 'en.json: English is the source language, it has no dictionary'
    for code in D.LANGUAGES:
        if code in ('tr', 'en'):
            continue
        season = json.load(open(os.path.join(D.UI_DIR, code + '.json'), encoding='utf8'))
        missing = sorted(k for k in TR if k not in season)
        assert not missing, '%s.json is missing (%d):\n%s' % (code, len(missing), '\n'.join(missing[:40]))
        stale = sorted(k for k in season if k not in TR)
        assert not stale, '%s.json has unused (%d):\n%s' % (code, len(stale), '\n'.join(stale))
        bad = [k for k, v in season.items() if not isinstance(v, str) or not v.strip() or holders(k) != holders(v)]
        assert not bad, '%s.json: empty translation or one that does not keep the placeholders:\n%s' % (code, '\n'.join(bad))
    print('coverage: ok (%d texts, %d languages)' % (len(TR), len(D.LANGUAGES)))


def languages():
    nf, nd = EN['Kayıt bulunamadı.'], EN['Klasör yok: %s']           # English ids
    D.bind(lambda: None)
    assert D.current() == 'tr' and D.t(nf) == 'Kayıt bulunamadı.'
    assert D.t(nd, 'C:/x') == 'Klasör yok: C:/x'
    D.bind(lambda: 'en')
    assert D.t(nf) == nf and D.t(nd, 'C:/x') == nd % 'C:/x'
    assert D.t('text not in any dictionary') == 'text not in any dictionary'
    D.bind(lambda: 'xx')
    assert D.current() == 'tr'
    import panel as PN
    for code in D.LANGUAGES:
        D.bind(lambda: code)
        season = D.mapping(code) if code != 'en' else {}
        assert D.t(nf) == season.get(nf, nf)
        assert len(PN.DAYS[code]) == 7 and len(PN.MONTHS[code]) == 12, code
    D.bind(lambda: 'de')
    de = D.mapping('de')
    old = de.pop(nf)                                                       # half translation: English (the source) remains
    try:
        assert D.t(nf) == nf and D.t('text not in any dictionary') == 'text not in any dictionary'
    finally:
        de[nf] = old
    import datetime
    a, b = datetime.date(2026, 3, 5), datetime.date(2026, 3, 9)
    assert PN._period_text(a, b, 'de') == '5. März – 9. März' and PN._period_text(a, b, 'en') == 'Mar 5 – Mar 9'
    l = {x['code']: x for x in PN.h_get('/api/languages', {})['languages']}
    assert list(l) == list(D.LANGUAGES) and l['ru']['name'] == 'Русский' and l['pt']['local'] == 'pt-BR'
    assert all(x['coverage'] == 100 for x in l.values()), l
    print('languages: ok')


def fake_client(root):
    d = os.path.join(root, 'DarkOrbit_Version1.1.114')
    os.makedirs(os.path.join(d, 'DarkOrbit_Data'))
    open(os.path.join(d, 'DarkOrbit.exe'), 'wb').close()
    return d


def wizard():
    import panel as PN
    D.bind(lambda: PN.CFG.get('lang'))
    st = PN.status()
    assert st['panel']['lang'] is None and st['panel']['setup_done'] is False      # first start: the wizard opens with the language choice
    tr_warn = [u['text'] for u in st['warnings']]
    assert any(m.startswith('Henüz kayıt yok') for m in tr_warn), tr_warn
    # 1. language
    r = PN.h_post('/api/panel_settings', {'values': {'lang': 'en'}})
    assert r['settings']['lang'] == 'en' and D.current() == 'en'
    st = PN.status()
    assert EN['Henüz kayıt yok: Kayıtlar sayfasından yeni bir kayıt oluşturun.'] in [u['text'] for u in st['warnings']]
    s = PN.api_settings()
    k = {x['key']: x for x in s['schema']}
    assert k['npc_damage']['name'] == EN['Uzaylıların verdiği hasar'] and k['auction_rivals']['options'][0] == 'Off'
    assert k['gate_bonus_hours']['unit'] == EN['saat'] and s['ready']['fast']['name'] == EN['Hızlı ilerleme']
    assert {g['name'] for g in s['groups']} >= {EN['Savaş ve uzaylılar'], EN['Ödüller'], EN['Gemin']}
    ev = {e['key']: e for e in PN.event_list()}
    assert ev['gold_booty_box']['name'] == EN['Altın Booty Box'] and ev['agatus']['name'] == 'Agatus Breach'
    assert ev['upgrade_hour']['description'] == PN.EVENT_DESCRIPTIONS['upgrade_hour']
    assert not re.search('Pzt|Sal|Çar|Per|Cum|Cmt|Paz|Her gün', ev['upgrade_hour']['time']), ev['upgrade_hour']['time']
    try:
        PN.h_get('/api/editor', {'id': 'none'})
        raise AssertionError('an error was expected')
    except PN.Error as e:
        assert str(e) == EN['Kayıt bulunamadı.']
    # 2. game folder: candidate list, manual choice (the parent folder if DarkOrbit_Data is chosen)
    cl = fake_client(TMP)
    PN.dialog = lambda kind, **kw: os.path.join(cl, 'DarkOrbit_Data')
    r = PN.h_post('/api/client/select', {})
    assert os.path.normcase(r['selected']) == os.path.normcase(cl) and r['control']['valid'], r['control']
    PN.h_post('/api/client/auto', {})
    r = PN.h_post('/api/client/use', {'route': cl})
    assert r['control']['valid'] and os.path.normcase(r['selected']) == os.path.normcase(cl)
    bad = os.path.join(TMP, 'vacant')
    os.makedirs(bad)
    PN.dialog = lambda kind, **kw: bad
    try:
        PN.h_post('/api/client/select', {})
        raise AssertionError('an invalid folder was accepted')
    except PN.Error as e:
        assert str(e).startswith(EN['Seçilen klasör bir DarkOrbit istemcisi değil: %s'].split('%s')[0]), str(e)
    # 3. first pilot (the error message is in English too)
    try:
        PN.h_post('/api/saves/new', {'name': 'x', 'pilot': 'a', 'company': 2})
        raise AssertionError('a short pilot name was accepted')
    except PN.SaveError as e:
        assert str(e) == 'The pilot name must be 3-20 characters, without %s.' % NAMES.SHOWN       # names.py (PR #59)
    sid = PN.h_post('/api/saves/new', {'name': 'Wizard', 'pilot': 'WizPilot', 'company': 3, 'credits': '', 'uridium': '', 'set_active': True})['id']
    assert PN.SAV.active() == sid and PN.status()['active']['pilot'] == 'WizPilot' and PN.status()['active']['company'] == 'VRU'
    # 4. game settings: preset and display
    PN.h_post('/api/settings/presets', {'name': 'casual'})
    PN.h_post('/api/panel_settings', {'values': {'window_mode': 'borderless', 'width': 1920, 'height': 1080}})
    summary = {x['name']: x['value'] for x in PN.status()['settings_summary']}
    assert summary[EN['Kredi kazancı']] == 'x2' and summary[EN['Uzaylıların verdiği hasar']] == 'x0.5', summary
    PN.h_post('/api/settings', {'values': {'immune_until': True, 'gate_bonus_count': 5}})
    summary = {x['name']: x['value'] for x in PN.status()['settings_summary']}
    assert summary[EN['Dokunulmaz gemi']] == EN['açık'] and summary[EN['Bonuslu Galaksi Kapısı sayısı']] == '5 ' + EN['kapı'], summary
    assert PN.CFG.get('window_mode') == 'borderless' and PN.IST.args(PN.CFG, 'x.log')[1:5] == ['-screen-fullscreen', '1', '-window-mode', 'borderless']
    # backup kind and changed field names in the panel's language
    PN.h_post('/api/backups/buy', {'id': sid, 'note': ''})
    assert PN.h_get('/api/backups', {'id': sid})['entries'][0]['kind_name'] == EN['Elle']
    try:                                                                    # the character editor's error pattern is also in the panel's language
        PN.h_post('/api/editor/apply', {'id': sid, 'ops': [{'operation': 'pilot', 'name': 'a'}]})
        raise AssertionError('a short pilot name was accepted')
    except PN.SaveError as e:
        assert str(e) == 'The pilot name must be 3-20 characters, without %s.' % NAMES.SHOWN, str(e)
    PN.SAV.editor_discard(sid)
    # 5. done
    PN.h_post('/api/panel_settings', {'values': {'setup_done': True}})
    st = PN.status()
    assert st['panel']['setup_done'] is True and st['panel']['lang'] == 'en'
    assert json.load(open(PN.PTH.PANEL, encoding='utf8'))['lang'] == 'en'
    # an invalid language counts as not chosen; when back to Turkish the texts are Turkish
    assert PN.CFG.update({'lang': 'xx'})['lang'] is None
    assert PN.CFG.update({'lang': 'de'})['lang'] == 'de' and PN.h_get('/api/backups', {'id': sid})['entries'][0]['kind_name'] == D.mapping('de')[EN['Elle']]
    PN.h_post('/api/panel_settings', {'values': {'lang': 'tr'}})
    assert PN.h_get('/api/backups', {'id': sid})['entries'][0]['kind_name'] == 'Elle'
    print('wizard: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        coverage()
        languages()
        wizard()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print('OK: the panel languages (coverage, lang.py, English API) and the setup wizard path')
