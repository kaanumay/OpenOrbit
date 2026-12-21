"""Management panel and game settings test (no client, without starting the server):
- settings.py: cleaning (unknown key, limit, type, NaN), binding a file, re-reading on change, count/amount/probability
  scaling, event selection, summary; defaults while not bound;
- calendar: the panel's on/off choice takes precedence over the calendar and the --event option;
- auction: no bids while rivals are off; Timid/Moderate never outbid the player (the lot is the player's); Competitive/Aggressive
  answer, a bid over the budget wins; the credits of a lost lot come back, the rival's name in the history;
- world multipliers: alien health, damage dealt and taken, invulnerability, kill rewards, alien and bonus box counts,
  respawn, repair cost; shop price;
- save slots: migrating from the old save/profile.json, a new save (company and home station), the active slot, name/note, copy, backups
  (rotation, restore, safety backup, a new save from a backup), delete/undo/permanent delete, export/import, editing,
  a block while in use;
- panel: settings (config.py), client check and arguments, port table, API functions (settings, preset, template,
  events, saves); desktop shortcut (OpenOrbit.lnk, of an old-named shortcut only this panel's is removed);
- Wine / Proton that opens the client on Linux and macOS (client_runner.py; platform and programs mocked): finding Proton in Steam libraries
  and its order, automatic choice, umu-run, WoW64 without 32-bit Vulkan, Wine, custom command, errors, Z: paths, the command
  line of the Wine process.
The real save and settings are not used (temporary folder).

Usage: python -I test_panel.py
"""
import json, os, random, shutil, sys, tempfile, time, zipfile

TMP = tempfile.mkdtemp(prefix='do_panel_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # paths.py: instead of the real save/
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, os.path.join(SERVER, 'panel'))
import settings as SET             # noqa: E402
import paths as PTH          # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
import auction as MZ         # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402

assert PTH.SAVE == os.path.join(TMP, 'save')
SETTINGS = os.path.join(TMP, 'settings.json')
SET.REFRESH_SEC = 0


def set_settings(**kw):
    SET.write(SETTINGS, kw)
    SET._state['mtime'] = None


def seed_value():
    gp = (__import__('paths').template('login.json') or '')
    return json.load(open(gp, encoding='utf8')).get('seed') if os.path.exists(gp) else None


# ------------------------------------------------------------------ settings.py
def settings():
    SET.configure(path=False)
    assert SET.get('credits') == 1.0 and SET.get('auction_rivals') == 0 and SET.event_state('halloween') is None
    c = SET.clean({'credits': '3', 'npc_damage': 5000, 'uridium': float('nan'), 'immune_until': 1, 'auction_rivals': 9, 'none': 5,
                  'ep': 'abc', 'honor': 75, 'events': {'halloween': 'on', 'agatus': 'belki', 'winter': 'off'}})
    # past the slider's end (honor 50) can be written by hand; clipped at the safety limit (npc_damage 1000)
    assert c == {'credits': 3.0, 'npc_damage': 1000.0, 'honor': 75.0, 'immune_until': True, 'auction_rivals': 4,
                 'events': {'halloween': 'on', 'winter': 'off'}}, c
    assert SET.clean([1, 2]) == {} and SET.read(os.path.join(TMP, 'none.json')) == {}
    open(SETTINGS, 'w').write('{broken')
    SET.configure(path=SETTINGS)
    assert SET.get('credits') == 1.0                                   # corrupt file: default
    set_settings(credits=2.5, collecting=0, npc_count=0.5, drop=3, events={'agatus': 'on'})
    assert SET.multiplier('credits') == 2.5 and SET.event_state('agatus') == 'on'
    assert SET.count('npc_count', 36) == 18 and SET.count('npc_count', 1) == 1        # the boss does not disappear
    assert SET.count('collecting', 5) == 0 and SET.amount('collecting', 5) == 0
    random.seed(1)
    got = [SET.amount('credits', 1) for _ in range(4000)]
    assert set(got) == {2, 3} and abs(sum(got) / len(got) - 2.5) < 0.05        # the expected value equals the multiplier
    assert SET.amount('credits', 400) == 1000 and SET.amount('credits', 0) == 0
    assert SET.chance('drop', 0.03) == 0.09 and SET.chance('drop', 0.5) == 1.0
    names = dict(SET.summary())
    assert names['Credit gain'] == 'x2.5' and 'Uridium gain' not in names
    # re-read when the file changes (a setting changed from the panel while the game is open)
    SET.write(SETTINGS, {'credits': 4})
    SET._state['mtime'] = None
    assert SET.multiplier('credits') == 4.0
    # presets are valid keys
    for p in SET.PRESETS.values():
        assert SET.clean(p['values']) == p['values'], p
    print('settings: ok')


# ------------------------------------------------------------------ calendar
def calendar():
    CAL.configure(['x', '--event=all'])
    set_settings(events={'halloween': 'off', 'upgrade_hour': 'on'})
    assert not CAL.is_active('halloween') and CAL.is_active('agatus') and CAL.is_active('upgrade_hour')
    CAL.configure(['x', '--event=none'])
    set_settings(events={'agatus': 'on'})
    assert CAL.is_active('agatus') and not CAL.is_active('halloween')
    assert CAL.time_left('agatus') > 0
    types = {m['type'] for m in CAL.event_cmd()[1]['activeCommands']}
    assert 'NpcEvent' in types                                     # Agatus's client type
    set_settings()
    assert not CAL.is_active('agatus')
    print('calendar: ok')


# ------------------------------------------------------------------ auction
def auction():
    now = time.time()
    lots = list(MZ.LOTS.values())
    assert all(MZ.rival(l, MZ.period_end(l['type'], now), now, None, 0) == (0, '', 0) for l in lots)
    for lv in (1, 2):                                              # they never outbid the player
        seen = 0
        for l in lots:
            end = MZ.period_end(l['type'], now)
            span = MZ.SPAN[l['type']]
            for frac in (0.05, 0.4, 0.9):
                t0 = end - span + span * frac
                cur = MZ.rival(l, end, t0, None, lv)[0]
                price = max(MZ.D['min_bid'], cur + MZ.D['increase'])
                bid = {'bid': price, 'time': t0}
                assert MZ.rival(l, end, end, bid, lv)[0] < price, (lv, l, frac)
                seen += cur > 0
        assert seen, lv                                             # the rivals really do bid
    for lv in (3, 4):                                              # they answer; a bid over the budget wins
        fought = 0
        for l in lots:
            end = MZ.period_end(l['type'], now)
            pl = MZ.plan(l, end, lv)
            if not pl:
                continue
            span = MZ.SPAN[l['type']]
            t0 = end - span + span * 0.1
            cur = MZ.rival(l, end, t0, None, lv)[0]
            low = max(MZ.D['min_bid'], cur + MZ.D['increase'])
            if low < pl['budget']:
                v, name, rid = MZ.rival(l, end, end, {'bid': low, 'time': t0}, lv)
                assert v > low and name and rid >= 900000
                fought += 1
            assert MZ.rival(l, end, end, {'bid': pl['budget'], 'time': t0}, lv)[0] < pl['budget']
            assert MZ.rival(l, end, end, {'bid': pl['budget'], 'time': end - 1}, lv)[0] < pl['budget']
        assert fought, lv
    # end of period: a lot lost at a level with rivals (credits back, rival in the history), a lot won at the timid level
    pr = Profile(seed_value(), os.path.join(TMP, 'auction_profile.json'))
    m = MZ.Auction(pr, log=lambda s: None)
    set_settings(auction_rivals=4)
    lot = next(l for l in lots if MZ.plan(l, MZ.period_end(l['type'], now), 4))
    end = MZ.period_end(lot['type'], now)
    c0 = pr.d['pilot']['credits']
    m.d['bids']['%s|%s' % (lot['type'], lot['loot'])] = {'bid': 10000, 'end_time': end, 'time': end - MZ.SPAN[lot['type']]}
    m.settle(end + 1)
    h = m.d['history'][0]
    assert pr.d['pilot']['credits'] == c0 + 10000 and h['who'] >= 900000 and h['name'] and h['loot'] == lot['loot'] and h['bid'] > 10000
    assert any(x['name'] for x in m.history(now)) and m.list_cmd(now)[1]['auctionList']
    set_settings(auction_rivals=1)
    m.d['bids']['%s|%s' % (lot['type'], lot['loot'])] = {'bid': 10 ** 7, 'end_time': end, 'time': end - 100}
    m.settle(end + 1)
    assert m.d['history'][0]['who'] == pr.user_id and pr.d['pilot']['credits'] == c0 + 10000
    set_settings()
    hist = m.history(now)
    assert all(x['who'] == pr.user_id or x in m.d['history'] for x in hist)   # when off no virtual winner is added
    print('auction: ok')


# ------------------------------------------------------------------ world multipliers
def world_multipliers():
    world.COMBAT.update(box_delay_sec=0.1)
    pr = Profile(seed_value(), os.path.join(TMP, 'world_profile.json'))
    pr.d['position'].update(mapId=5, x=10000, y=6000)
    w = world.World(pr, lambda m: None, lambda s: None, 5, None)
    t = world.CFG['types']['84']
    set_settings(npc_hp=2)
    n = w.spawn_npc('84', announce=False)
    assert n.hp == 2 * t['hp'] and n.shield == 2 * t['shield'] and n.d['hp'] == 2 * t['hp'] and t['hp'] == world.CFG['types']['84']['hp']
    set_settings(player_damage=3)
    before = n.hp + n.shield
    w.hit_npc(n.id, 100, 1)
    assert before - (n.hp + n.shield) == 300
    set_settings(player_damage=2, player_damage_pve=1.5, player_damage_bot=4)         # sub-settings: top x PvE on an alien, top x bot on a bot
    before = n.hp + n.shield
    w.hit_npc(n.id, 100, 1)
    assert before - (n.hp + n.shield) == 300
    was_hit, n.bot = world.BG.was_hit, object()
    world.BG.was_hit = lambda *a: True
    try:
        before = n.hp + n.shield
        w.hit_npc(n.id, 100, 1)
        assert before - (n.hp + n.shield) == 800
    finally:
        world.BG.was_hit, n.bot = was_hit, None
    import player_combat as OS                                               # PvP: top x pvp
    set_settings(player_damage=2, player_damage_pvp=0.5)
    victim = []
    o = type('O', (), dict(lock=w.lock, hero_dead=False, p=pr, send=lambda s, m: None,
                           hurt_hero=lambda s, d, **k: victim.append(d) or []))()
    attack_error, OS.attack_error = OS.attack_error, lambda *a: []
    try:
        OS._hit(w, o, time.time(), 1000, atype=0)
    finally:
        OS.attack_error = attack_error
    assert victim == [1000], victim
    set_settings()
    before = n.hp + n.shield
    w.hit_npc(n.id, 100, 1)
    assert before - (n.hp + n.shield) == 100
    # damage taken
    g = pr.d['ship']
    pr.set_hull(hp=g['hitMax'], shield=g.get('shieldMax', 0))
    tot = lambda: g['hitPoints'] + g.get('shield', 0) + g.get('nanoHull', 0)
    set_settings(npc_damage=0)
    a = tot(); w.hurt_hero(5000); assert tot() == a
    set_settings(npc_damage=2)
    a = tot(); w.hurt_hero(1000); lost2 = a - tot()
    set_settings()
    pr.set_hull(hp=g['hitMax'], shield=g.get('shieldMax', 0))
    a = tot(); w.hurt_hero(1000); lost1 = a - tot()
    assert lost2 == 2 * lost1 > 0, (lost1, lost2)
    set_settings(immune_until=True)
    assert w.invulnerable
    a = tot(); w.hurt_hero(5000); assert tot() == a
    set_settings()
    assert not w.invulnerable
    w.invulnerable = True                                          # the --invulnerable option
    assert w.invulnerable
    w.invulnerable = False
    # repair cost, respawn
    w.gates = w.gates or [{'gateId': 1, 'x': 1000, 'y': 1000}]
    o1 = w.repair_offers()
    set_settings(repair_cost=2, npc_respawn=0.5)
    o2 = w.repair_offers()
    assert all(o2[k] == 2 * o1[k] for k in o1), (o1, o2)
    assert w.respawn_range(n) == [x * 0.5 for x in world.COMBAT['respawn_sec']]
    # kill reward
    set_settings(credits=3, ep=2, honor=0)
    c0, e0, h0 = pr.d['pilot']['credits'], pr.d['pilot']['ep'], pr.d['pilot']['honourPoints']
    w.start()
    try:
        w.hit_npc(n.id, 10 ** 9, 1)
        end = time.time() + 5
        while time.time() < end and pr.d['pilot']['credits'] == c0:
            time.sleep(0.05)
        assert pr.d['pilot']['credits'] - c0 == 3 * t['reward']['credits'] and pr.d['pilot']['ep'] - e0 == 2 * t['reward']['ep']
        assert pr.d['pilot']['honourPoints'] == h0
    finally:
        w.stop()
    # alien and bonus box counts (while the map is built)
    m5 = world.CFG['maps']['5']
    set_settings(npc_count=2, box_abundance=0.5)
    w2 = world.World(pr, lambda m: None, lambda s: None, 5, None)
    w2.start()
    try:
        assert sum(1 for x in w2.boxes.values() if x['tip'] == 'BONUS_BOX') == m5['bonus_boxes'] // 2
        assert len(w2.npcs) >= 2 * sum(g['count'] for g in m5['npc'])
    finally:
        w2.stop()
    set_settings()
    print('world multipliers: ok')


def shop_price():
    import shop as SHP
    cls = SHP.Shop
    pr = Profile(seed_value(), os.path.join(TMP, 'shop_profile.json'))
    m = cls.__new__(cls)                                           # only the price functions: an instance without a session
    base = ('credits', 1000)
    m.price = lambda loot, level=1: base if loot == 'x' else None
    set_settings(shop_price=0.5)
    assert cls.buy_price(m, 'x') == ('credits', 500) and cls.buy_price(m, 'y') is None
    set_settings()
    assert cls.buy_price(m, 'x') == base
    print('shop price: ok')


# ------------------------------------------------------------------ save slots
def saves():
    from config import PanelConfig
    import saves as SM
    save = os.path.join(TMP, 'save_dir')
    os.makedirs(os.path.join(save, 'backups'))
    pr = Profile(seed_value(), os.path.join(save, 'profile.json'))
    pr.d['pilot']['userName'] = 'EskiPilot'
    pr.save(force=True)
    json.dump({'lang': 'tr'}, open(os.path.join(save, 'web_settings.json'), 'w'))
    shutil.copy(os.path.join(save, 'profile.json'), os.path.join(save, 'backups', 'profile_20260101_101010.json'))
    cfg = PanelConfig(os.path.join(save, 'panel.json'))
    k = SM.Saves(cfg, root=os.path.join(save, 'slots'), trash=os.path.join(save, 'trash'),
                    legacy=os.path.join(save, 'profile.json'))
    sid = k.migrate()
    assert sid == 'main' and not os.path.exists(os.path.join(save, 'profile.json')) and cfg.get('active_save') == 'main'
    assert os.path.isfile(os.path.join(save, 'slots', 'main', 'web_settings.json')) and not os.path.isdir(os.path.join(save, 'backups'))
    bot_clan = k.backups('main')
    assert {b['type'] for b in bot_clan} == {'auto', 'before'} and k.summary('main')['pilot'] == 'EskiPilot' and k.migrate() is None
    # new save: company and home station
    s2 = k.create('Deneme Kayıt', 'Yeni Pilot', 3, credits=12345)
    d2 = json.load(open(k.profile(s2), encoding='utf8'))
    assert s2 == 'deneme_kayit' and d2['pilot']['userName'] == 'Yeni Pilot' and d2['pilot']['factionId'] == 3
    assert d2['position']['mapId'] == 9 and d2['pilot']['credits'] == 12345
    # starting level (its EP is the level's threshold), honor, ammunition; empty fields come from the seed, limits are clipped
    lv = json.load(open(os.path.join(SERVER, 'data', 'levels.json'), encoding='utf8'))['levels']
    seed = Profile(seed_value(), os.path.join(TMP, 'seed_profile.json')).d
    y1 = k.create('Basla', 'Hizli Pilot', 2, credits='', uridium='5000', level='12', honor=777, laser=250000, rocket='3000')
    p1 = json.load(open(k.profile(y1), encoding='utf8'))
    assert p1['pilot']['level'] == 12 and p1['pilot']['ep'] == dict(lv)[12] and p1['pilot']['honourPoints'] == 777
    assert p1['pilot']['uridium'] == 5000 and p1['pilot']['credits'] == seed['pilot']['credits']
    assert p1['ammunition']['ammunition_laser_lcb-10'] == 250000 and p1['ammunition']['ammunition_rocket_r-310'] == 3000
    assert k.summary(y1)['level'] == 12
    y2 = k.create('Sinir', 'Sinir Pilot', 1, level=99, honor=-5, laser=10 ** 15)
    p2 = json.load(open(k.profile(y2), encoding='utf8'))
    assert p2['pilot']['level'] == lv[-1][0] and p2['pilot']['ep'] == lv[-1][1] and p2['pilot']['honourPoints'] == 0
    assert p2['ammunition']['ammunition_laser_lcb-10'] == 10 ** 9
    assert p2['ammunition']['ammunition_rocket_r-310'] == seed['ammunition']['ammunition_rocket_r-310']
    try:
        k.create('Bozuk', 'Bozuk Pilot', 1, level='on iki')
        raise AssertionError('non-numeric level')
    except SM.SaveError as e:
        assert 'sayı' in str(e) and not k.exists('corrupt')
    for bad in (('', 'Pilot', 1), ('Ad', 'x', 1), ('Ad', 'İyiPilot', 7)):
        try:
            k.create(*bad)
            raise AssertionError(bad)
        except SM.SaveError:
            pass
    assert k.new_id('Deneme Kayıt') == 'deneme_kayit_2'
    k.set_active(s2)
    assert k.active() == s2 and [x['id'] for x in k.list()][0] == s2
    k.rename(s2, 'Yeniden')
    k.set_note(s2, 'not')
    assert k.summary(s2)['name'] == 'Yeniden' and k.summary(s2)['not_'] == 'not'
    # backups: rotation, restore, safety backup
    cfg.update({'backup_count': 2})
    for _ in range(4):
        k.backup(s2, 'auto')
    k.backup(s2, 'manual', 'elle yedek')
    files = k.backup_files(s2)
    assert sum(f.startswith('auto_') for f in files) == 2 and sum(f.startswith('manual_') for f in files) == 1
    manual = next(b for b in k.backups(s2) if b['type'] == 'manual')
    assert manual['not_'] == 'elle yedek' and manual['credits'] == 12345
    d2['pilot']['credits'] = 1
    json.dump(d2, open(k.profile(s2), 'w', encoding='utf8'))
    safety = k.restore(s2, manual['file'])
    assert json.load(open(k.profile(s2), encoding='utf8'))['pilot']['credits'] == 12345 and safety.startswith('before_')
    assert next(b for b in k.backups(s2) if b['file'] == safety)['credits'] == 1
    s3 = k.backup_as_new(s2, safety, 'Yedekten')
    assert json.load(open(k.profile(s3), encoding='utf8'))['pilot']['credits'] == 1
    k.set_backup_note(s2, safety, 'güvenlik')
    k.delete_backup(s2, safety)
    assert safety not in k.backup_files(s2)
    for bad in ('../../x.json', 'oto_1.json'):
        try:
            k.restore(s2, bad)
            raise AssertionError(bad)
        except SM.SaveError:
            pass
    # a block while in use
    k.in_use = lambda s: s == s2
    for fn in (lambda: k.restore(s2, manual['file']), lambda: k.delete(s2), lambda: k.editor_apply(s2, [{'operation': 'pilot', 'credits': 5}])):
        try:
            fn()
            raise AssertionError('not_blocked')
        except SM.SaveError:
            pass
    k.in_use = lambda s: False
    # editing (character editor: draft, then save)
    k.editor_apply(s2, [{'operation': 'pilot', 'name': 'Duzenlenen', 'credits': 777, 'ep': 10 ** 9}, {'operation': 'repair'}])
    k.editor_commit(s2)
    d = json.load(open(k.profile(s2), encoding='utf8'))
    assert d['pilot']['userName'] == 'Duzenlenen' and d['pilot']['credits'] == 777 and d['pilot']['level'] == SM.level_for(10 ** 9) > 10
    assert d['ship']['hitPoints'] == d['ship']['hitMax']
    k.editor_apply(s2, [{'operation': 'home_base'}])
    k.editor_commit(s2)
    assert json.load(open(k.profile(s2), encoding='utf8'))['position']['mapId'] == 9
    # copy, delete, undo, permanent delete
    s4 = k.duplicate(s2)
    assert k.meta(s4)['name'] == 'Yeniden (kopya)' and k.exists(s4)
    tname = k.delete(s4)
    assert not k.exists(s4) and [x['file'] for x in k.deleted()] == [tname]
    s5 = k.undelete(tname)
    assert k.exists(s5) and not k.deleted()
    k.delete(s5)
    assert k.purge() == 1 and not k.deleted()
    k.delete(s2)
    assert k.active() != s2                                        # when the active slot is deleted another one
    # export / import
    z = os.path.join(TMP, 'out.zip')
    k.export('main', z)
    names = zipfile.ZipFile(z).namelist()
    assert 'main/profile.json' in names and any(n.startswith('main/backups/') for n in names)
    s6 = k.import_file(z)
    assert json.load(open(k.profile(s6), encoding='utf8'))['pilot']['userName'] == 'EskiPilot' and k.backup_files(s6)
    s7 = k.import_file(k.profile('main'), 'JSON')
    assert k.exists(s7) and k.meta(s7)['name'] == 'JSON'
    bad = os.path.join(TMP, 'bad.json')
    json.dump({'a': 1}, open(bad, 'w'))
    try:
        k.import_file(bad)
        raise AssertionError('corrupt profile imported')
    except SM.SaveError:
        pass
    with zipfile.ZipFile(os.path.join(TMP, 'evil.zip'), 'w') as zz:                 # path traversal attempt
        zz.writestr('x/profile.json', open(k.profile('main'), encoding='utf8').read())
        zz.writestr('x/../../escape.json', '{}')
    s8 = k.import_file(os.path.join(TMP, 'evil.zip'))
    assert k.exists(s8) and not os.path.exists(os.path.join(save, 'escape.json')) and not os.path.exists(os.path.join(TMP, 'escape.json'))
    # per-save settings.json travels with duplicate / export+import; a bad zip is a SaveError; a leading '-' pilot name is rejected
    SET.write(k.settings('main'), {'credits': 2.5})
    cp = k.duplicate('main')
    assert SET.read(k.settings(cp)).get('credits') == 2.5
    z2 = os.path.join(TMP, 'out2.zip')
    k.export('main', z2)
    assert SET.read(k.settings(k.import_file(z2))).get('credits') == 2.5
    open(os.path.join(TMP, 'corrupt.zip'), 'wb').write(b'not a zip')
    try:
        k.import_file(os.path.join(TMP, 'corrupt.zip'))
        raise AssertionError('bad zip imported')
    except SM.SaveError:
        pass
    # one pilot name rule (names.py, PR #59): a name starting with "--" is allowed and kept as given (the tool takes it as --pilot=)
    sid = k.create('x', '--abc', 1)
    sid = sid['id'] if isinstance(sid, dict) else sid
    with open(k.profile(sid), encoding='utf8') as f:
        assert json.load(f)['pilot']['userName'] == '--abc'
    try:
        k.create('x', 'a|b', 1)
        raise AssertionError('pilot name with | accepted')
    except SM.SaveError:
        pass
    print('saves: ok')


# ------------------------------------------------------------------ panel
def panel():
    from config import PanelConfig
    import client as IST
    import processes as PR
    cfg = PanelConfig(os.path.join(TMP, 'pcfg.json'))
    assert cfg.get('width') == 1440 and cfg.get('window_mode') == 'windowed'
    cfg.update({'width': 99999, 'backup_interval_min': -5})
    assert cfg.get('width') == 7680 and cfg.get('backup_interval_min') == 0
    for bad in ({'window_mode': 'x'}, {'none': 1}):
        try:
            cfg.update(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    cfg.d['width'] = 'corrupt'
    assert cfg.get('width') == 1440
    cfg.update({'width': 1920, 'height': 1080, 'window_mode': 'borderless', 'monitor': 2, 'extra_args': '-force-d3d11'})
    a = IST.args(cfg, 'c.log')
    assert a[0] == IST.LOGIN_URL and a[-2:] == ['-logFile', 'c.log'] and '-force-d3d11' in a and ['-monitor', '2'] == a[a.index('-monitor'):a.index('-monitor') + 2]
    assert a[a.index('-window-mode') + 1] == 'borderless' and a[a.index('-screen-width') + 1] == '1920'
    c = IST.check(os.path.join(TMP, 'none'))
    assert not c['valid'] and c['issues']
    real = os.path.join(SERVER, '..', 'DarkOrbit_Version1.1.121')
    if os.path.isdir(real):
        c = IST.check(real)
        assert c['valid'] and c['version'] == '1.1.121' and c['compatible'] and not c['old']
        assert any(os.path.normcase(x['route']) == os.path.normcase(os.path.normpath(real)) for x in IST.candidates())
    real = os.path.join(SERVER, '..', 'DarkOrbit_Version1.1.117')          # 1.1.119 confused it: old protocol, an update is required
    if os.path.isdir(real):
        c = IST.check(real)
        assert c['valid'] and c['version'] == '1.1.117' and not c['compatible'] and c['old'] and c['issues']
    t = PR.listeners()
    assert t is None or isinstance(t, dict)
    port = next(p for p in range(47100, 47200) if not PR.listening(p, t))
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', port)); s.listen(1)
    try:
        assert PR.listening(port) and PR.port_owners({port}) == {port: os.getpid()}
    finally:
        s.close()
    assert PR.is_our_server({'name': 'python.exe', 'command': r'python.exe -I C:\x\server\game.py logs'})
    assert not PR.is_our_server({'name': 'nginx.exe', 'command': 'nginx'})
    # API functions (without HTTP)
    import panel as PN
    assert PN.PTH.SETTINGS.startswith(TMP)
    # English transition: a desktop shortcut that shows the old icon path (arayuz/simge.*) is refreshed, the current one is left alone
    desk = os.path.join(TMP, 'desktop_shortcut')
    os.makedirs(desk, exist_ok=True)
    lnk = os.path.join(desk, PN.SHORTCUT if os.name == 'nt' else 'openorbit.desktop')
    old_icon = os.path.join('arayuz', 'simge.ico').encode('utf-16-le') if os.name == 'nt' else b'Icon=/x/arayuz/simge.png'
    made = []
    real_desktop, PN.desktop_dir = PN.desktop_dir, lambda: desk
    try:
        assert not PN.refresh_shortcut(lambda: made.append(1))                     # no shortcut
        open(lnk, 'wb').write(b'xx' + old_icon + b'yy')
        assert PN.refresh_shortcut(lambda: made.append(1)) and made == [1]
        open(lnk, 'wb').write(os.path.join('ui', 'icon.ico').encode('utf-16-le'))
        assert not PN.refresh_shortcut(lambda: made.append(1)) and made == [1]
    finally:
        PN.desktop_dir = real_desktop
    # if the browser process exits at once it has handed the window to a running process: the panel does not count it closed, it watches by heartbeat (E1)
    PN.watch_window(type('Process', (), {'wait': lambda self: None, 'poll': lambda self: 0})())
    assert not PN.STATE['window_closed'] and not PN.STATE['window_watched'] and time.monotonic() - PN.STATE['heartbeat'] < 5   # heartbeat is monotonic (8029ccc4)
    PN.STATE['windowed'] = None
    r = PN.h_post('/api/settings', {'values': {'credits': 2, 'unknown': 1}})
    assert r['values'] == {'credits': 2.0}
    PN.h_post('/api/events', {'changes': {'agatus': 'on', 'halloween': 'off', 'none': 'on'}})
    assert PN.game_settings()['events'] == {'agatus': 'on', 'halloween': 'off'} and PN.game_settings()['credits'] == 2.0
    ev = {e['key']: e for e in PN.event_list()}
    assert ev['agatus']['enabled'] and not ev['halloween']['enabled'] and ev['upgrade_hour']['type'] == 'weekly'
    PN.h_post('/api/settings/presets', {'name': 'fast'})
    vals = PN.game_settings()
    assert vals['credits'] == 5.0 and vals['events'] == {'agatus': 'on', 'halloween': 'off'}   # the events stay
    PN.h_post('/api/settings/save_template', {'name': 'Benim'})
    PN.h_post('/api/settings/reset', {})
    assert 'credits' not in PN.game_settings()
    PN.h_post('/api/settings/presets', {'name': 'Benim'})
    assert PN.game_settings()['credits'] == 5.0
    PN.h_post('/api/settings/delete_template', {'name': 'Benim'})
    PN.h_post('/api/events', {'all': 'off', 'type': 'weekly'})         # the weeklies' "Turn all off"
    ev = {e['key']: e for e in PN.event_list()}
    assert all(e['state'] == 'off' for e in ev.values() if e['type'] == 'weekly') and ev['agatus']['state'] == 'on'
    PN.h_post('/api/events', {'all': 'off'})                           # "Turn off all events": yearly and weekly
    assert all(not e['enabled'] and e['state'] == 'off' for e in PN.event_list())
    PN.h_post('/api/events', {'all': 'calendar'})
    assert PN.game_settings()['events'] == {}
    r = PN.h_post('/api/saves/new', {'name': 'API', 'pilot': 'ApiPilot', 'company': 1})
    assert PN.SAV.active() == r['id'] and PN.h_get('/api/saves', {})['entries'][0]['pilot'] == 'ApiPilot'
    v = PN.h_get('/api/saves', {})['entries'][0]                  # the card's values (the old /api/save_profile is gone)
    assert v['pilot'] == 'ApiPilot' and v['company'] == 'MMO'
    # Battle Pass keeps the event on (user 2026-11-03): while a pass started by the calendar runs the card is on and shows the time left; the pass of an event
    # turned on by hand that went back to the calendar stops (battle_pass.BattlePass.kept)
    import event_calendar as CAL
    prof = PN.SAV.profile(r['id'])
    pd = json.load(open(prof, encoding='utf8'))
    t0 = time.time() - 86400
    pd['battle_pass'] = {'period': 'mimesis_mutiny-2026', 'start': t0, 'purchased': True}
    json.dump(pd, open(prof, 'w', encoding='utf8'))
    real_period = CAL.period
    CAL.period = lambda k, now=None: (t0 - 3600, t0 + 3600) if k == 'mimesis_mutiny' and now == t0 else None
    try:
        ev = {e['key']: e for e in PN.event_list()}
        assert ev['mimesis_mutiny']['enabled'] and not ev['mimesis_mutiny']['in_calendar'], ev['mimesis_mutiny']
        assert 12 * 86400 < ev['mimesis_mutiny']['pass_left_sec'] <= 13 * 86400
        assert PN.pass_status(list(ev.values()))['pass']['bought']
        PN.h_post('/api/events', {'changes': {'mimesis_mutiny': 'off'}})
        ev = {e['key']: e for e in PN.event_list()}
        assert not ev['mimesis_mutiny']['enabled'] and PN.pass_status(list(ev.values()))['pass'] is None
        CAL.period = lambda k, now=None: None                                  # the pass started when turned on by hand
        PN.h_post('/api/events', {'changes': {'mimesis_mutiny': 'on'}})
        ev = {e['key']: e for e in PN.event_list()}
        assert ev['mimesis_mutiny']['enabled'] and ev['mimesis_mutiny']['pass_left_sec'] is None and PN.pass_status(list(ev.values()))['pass']
        PN.h_post('/api/events', {'changes': {'mimesis_mutiny': None}})
        ev = {e['key']: e for e in PN.event_list()}
        assert not ev['mimesis_mutiny']['enabled'] and PN.pass_status(list(ev.values()))['pass'] is None
    finally:
        CAL.period = real_period
    st = PN.status()
    assert st['active']['id'] == r['id'] and isinstance(st['warnings'], list) and st['processes']['servers']['game']['state'] == 'off'
    PN.h_post('/api/backups/buy', {'id': r['id'], 'note': 'x'})
    assert PN.h_get('/api/backups', {'id': r['id']})['entries'][0]['not_'] == 'x'
    try:
        PN.h_get('/api/log', {'name': '../../save/panel.json'})
        raise AssertionError('log name not checked')
    except PN.Error:
        pass
    assert PN.h_get('/api/log', {'name': 'gs.log'})['exists'] is False
    print('panel: ok')


def protocol():
    """Protocol adaptation to a new client: the diff, the fix for an ambiguous field, the panel's progress parsing, the active version."""
    sys.path.insert(0, os.path.join(SERVER, '..', 'tools', 'il2cpp'))
    import protocol_update as PU
    import client as IST
    from protocol_builds import Adapter
    old, new = os.path.join(TMP, 'p_old'), os.path.join(TMP, 'p_new')
    for d in (old, new):
        os.makedirs(d)
    A = {'m.Bir': {'id': 1, 'fields': [['a', 'int', 8]], 'write': []}, 'm.Iki': {'id': 2, 'fields': [['link', 'string', 8]], 'write': []},
         'm.Uc': {'id': 3, 'fields': [], 'write': []}}
    B = {'m.Bir': {'id': 1, 'fields': [['a', 'int', 8], ['b', 'bool', 12]], 'write': []},
         'm.Iki': {'id': 22, 'fields': [['link', 'string', 8]], 'write': []}, 'm.Dort': {'id': 4, 'fields': [], 'write': []}}
    RA = {'1': {'name': 'm.Bir', 'steps': [{'f': 'a', 't': 'int', 'x': 'v'}]}, '2': {'name': 'm.Iki', 'steps': [{'f': 'link', 't': 'string'}]},
          '3': {'name': 'm.Uc', 'steps': []}}
    RB = {'1': {'name': 'm.Bir', 'steps': [{'f': 'a', 't': 'int', 'x': ['or', ['shr', 'v', 3], ['shl', 'v', 29]]}]},
          '22': {'name': 'm.Iki', 'steps': [{'f': 'link?', 't': 'string'}, {'f': 'gizli?', 't': 'int'}]}, '4': {'name': 'm.Dort', 'steps': []}}
    for d, a, r in ((old, A, RA), (new, B, RB)):
        json.dump(a, open(os.path.join(d, 'protocol.json'), 'w', encoding='utf8'))
        json.dump(r, open(os.path.join(d, 'protocol_read.json'), 'w', encoding='utf8'))
    fixed, left = PU.normalize(new)
    assert fixed == ['Iki.link'] and left == ['Iki.gizli? (int)']          # a text field is fixed by its name, an int stays without conversion
    d = PU.compare(old, new)
    assert d['added'] == ['m.Dort'] and d['deleted'] == ['m.Uc'] and d['uid'] == [('m.Iki', 2, 22)]
    assert d['fields'] == [('m.Bir', [('b', 'bool')], [], False)] and 'm.Bir' in d['read']
    rep = os.path.join(TMP, 'diff.md')
    PU.write_report('9.9.9', d, fixed, left, {'Iki'}, rep)
    txt = open(rep, encoding='utf8').read()
    assert '`Iki`: 2 -> 22 **(used by the server)**' in txt and '| Deleted messages | 1 |' in txt
    # panel: summary from the tool's output (a fake tool)
    fake = os.path.join(TMP, 'fake_tool.py')
    open(fake, 'w', encoding='utf8').write("print('client 9.9.9 -> x')\nprint('   diff: {\"added\": 2, \"deleted\": 0}')\n"
                                         "print('   report: C:/r.md')\n")
    u = Adapter(TMP, sys.executable)
    u.tool = fake
    u.generate(TMP)
    t0 = time.time()
    while u.state()['running'] and time.time() - t0 < 20:
        time.sleep(0.05)
    s = u.state()
    assert not s['error'] and s['summary'] == {'version': '9.9.9', 'added': 2, 'deleted': 0, 'report': 'C:/r.md'}, s
    try:
        u.activate('../kötü')
        assert False
    except RuntimeError:
        pass
    # active version from the file; if missing 1.1.121
    IST.VERSION_FILE = os.path.join(TMP, 'version.txt')
    assert IST.supported() == '1.1.121'
    open(IST.VERSION_FILE, 'w').write('1.2.0\n')
    assert IST.supported() == '1.2.0'
    open(IST.VERSION_FILE, 'w').write('1.1.115')            # the panel update protects: a leftover old file does not shadow the new version
    assert IST.supported() == '1.1.121'


def client_update():
    """Old client: the warning with an Update button; when the download ends -> the new folder is chosen, the old one deleted, BepInEx installed into the new folder.
    An official install (a name that is not DarkOrbit_Version...) is not deleted; if a new version is already on the computer it switches to it without downloading."""
    import panel as PN
    IST = PN.IST
    def client(name, version):
        d = os.path.join(TMP, 'ist', name)
        os.makedirs(os.path.join(d, IST.DATA_DIR), exist_ok=True)
        open(os.path.join(d, IST.EXE), 'w').close()
        return d
    IST.VERSION_FILE = os.path.join(TMP, 'version_g.txt')
    open(IST.VERSION_FILE, 'w').write('1.1.116')
    old_cfg, old_cand = PN.CFG.get('client_folder'), IST.candidates
    old_running = IST.running_clients
    old_dl, old_patch = PN.DL.start, PN.PATCHER.start
    call = []
    PN.DL.start = lambda fast=True: call.append('download') or PN.DL.state()
    PN.PATCHER.start = lambda f: call.append(('patch', f))
    try:
        IST.running_clients = lambda exclude=(): []  # a real client on this machine is unrelated to these temporary installs
        IST.candidates = lambda: []
        old = client('DarkOrbit_Version1.1.115', '1.1.115')
        PN.CFG.update({'client_folder': old})
        c = IST.check(old)
        assert c['old'] and not c['compatible'] and not IST.check(client('DarkOrbit_Version1.1.121', ''))['old']
        w = [u for u in PN.warnings() if u.get('action', {}).get('api') == '/api/client/update']
        assert len(w) == 1 and w[0]['type'] == 'error' and '1.1.121' in w[0]['text'] and not w[0]['action']['running'], w
        PN.h_post('/api/client/update', {})
        assert call == ['download'] and PN.STATE['old_client'] == old
        new_ = client('DarkOrbit_Version1.1.121', '1.1.121')
        PN._downloaded(new_)
        assert PN.client_folder() == new_ and not os.path.exists(old) and call[-1] == ('patch', new_)
        assert 'old_client' not in PN.STATE
        try:
            PN.h_post('/api/client/update', {})
            assert False
        except PN.Error:
            pass
        official = client('DarkOrbit Unity', '1.1.115')                 # the name has no version: no bundle_version -> from the exe; count it as old by hand
        PN.delete_old_client(official, new_)
        assert os.path.isdir(official)
        old = client('DarkOrbit_Version1.1.114', '1.1.114')         # the new version is already on the computer: switch to it without downloading
        PN.CFG.update({'client_folder': old})
        IST.candidates = lambda: [IST.check(new_)]
        del call[:]
        PN.h_post('/api/client/update', {})
        assert call == [('patch', new_)] and PN.client_folder() == new_ and not os.path.exists(old)
        # an old version with the same protocol (COMPATIBLE: 1.1.120 for 1.1.121) -> it plays; an update that does not block
        # is a suggestion, it does not choose itself as the new client
        assert IST.COMPATIBLE == ('1.1.120',)
        old = client('DarkOrbit_Version1.1.120', '1.1.120')
        PN.CFG.update({'client_folder': old})
        c = IST.check(old)
        assert c['old'] and c['compatible'] and not c['issues']
        w = [u for u in PN.warnings() if u.get('action', {}).get('api') == '/api/client/update']
        assert len(w) == 1 and w[0]['type'] == 'warning' and '1.1.121' in w[0]['text'], w
        IST.candidates = lambda: [IST.check(old)]
        del call[:]
        PN.h_post('/api/client/update', {})
        assert call == ['download'] and PN.STATE['old_client'] == old and os.path.isdir(old)
    finally:
        IST.running_clients = old_running
        IST.candidates, PN.DL.start, PN.PATCHER.start = old_cand, old_dl, old_patch
        PN.CFG.update({'client_folder': old_cfg})
        PN.STATE.pop('old_client', None)


def shortcut():
    """Desktop shortcut (to a temporary desktop, with the real PowerShell): OpenOrbit.lnk opens "OpenOrbit Panel.pyw"; an old-named shortcut
    is removed only if it is this panel's (its target is "DarkOrbit Panel.pyw"), the game's own DarkOrbit shortcut is left alone."""
    import subprocess
    import panel as PN
    d = os.path.join(TMP, 'desktop')
    os.makedirs(d)
    PN.desktop_dir = lambda: d
    old = os.path.join(d, 'DarkOrbit.lnk')

    def lnk(args):
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:K); $s.TargetPath=$env:T; $s.Arguments=$env:A; $s.Save()")
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], check=True, timeout=60, capture_output=True,
                       env=dict(os.environ, K=old, T=sys.executable, A=args))

    lnk('')                                                                 # the game's own shortcut (same name)
    assert PN.old_shortcut() is None and not PN.h_get('/api/about', {})['old_shortcut']
    new_ = PN.create_shortcut()
    assert new_ == os.path.join(d, 'OpenOrbit.lnk') and os.path.isfile(old)
    assert os.path.join(PN.ROOT, 'OpenOrbit Panel.pyw').encode('utf-16-le') in open(new_, 'rb').read()
    lnk('"%s"' % os.path.join(PN.ROOT, 'DarkOrbit Panel.pyw'))              # the one the old panel put
    assert PN.old_shortcut() == old and PN.h_get('/api/about', {})['old_shortcut']
    PN.create_shortcut()
    assert not os.path.exists(old) and os.path.isfile(new_) and not PN.h_get('/api/about', {})['old_shortcut']


def runner():
    """Mimics Linux (CAL.WINDOWS/LINUX/MAC, home folder, programs on PATH): Protons in a fake Steam."""
    import client_runner as RUN
    import client as IST
    from config import PanelConfig
    home = os.path.join(TMP, 'ev')
    steam = os.path.join(home, '.local', 'share', 'Steam')
    lib = os.path.join(TMP, 'library')

    def proton(d):
        os.makedirs(d)
        open(os.path.join(d, 'proton'), 'w').close()
    for d in (os.path.join(steam, 'steamapps', 'common', 'Proton 9.0'), os.path.join(steam, 'steamapps', 'common', 'Proton - Experimental'),
              os.path.join(steam, 'compatibilitytools.d', 'GE-Proton10-3'), os.path.join(lib, 'steamapps', 'common', 'Proton 8.0')):
        proton(d)
    os.makedirs(os.path.join(steam, 'steamapps', 'common', 'Proton EasyAntiCheat Runtime'))      # no proton script: not counted
    with open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), 'w') as fh:
        fh.write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n'
                 % (steam.replace('\\', '\\\\'), lib.replace('\\', '\\\\')))
    progs = {}
    old = (RUN.WINDOWS, RUN.LINUX, RUN.MAC, RUN.shutil, RUN.LIB32, RUN.ICD_FOLDERS, os.environ.get('USERPROFILE'),
            os.environ.get('HOME'))
    RUN.WINDOWS, RUN.LINUX, RUN.MAC = False, True, False
    RUN.shutil = type('Sh', (), {'which': staticmethod(lambda n: progs.get(n))})
    os.environ['USERPROFILE'] = os.environ['HOME'] = home
    try:
        cfg = PanelConfig(os.path.join(TMP, 'cal.json'))
        ps = RUN.protons()
        assert [p['name'] for p in ps] == ['Proton - Experimental', 'GE-Proton10-3', 'Proton 9.0', 'Proton 8.0'], ps
        assert all(os.path.normcase(p['steam']) == os.path.normcase(os.path.realpath(steam)) for p in ps)
        # automatic: on Linux Proton (even if Wine is installed), "proton run", data folder save/proton, Steam's folder
        progs['wine'] = os.path.join(TMP, 'wine')
        open(progs['wine'], 'w').close()
        r = RUN.find(cfg)
        assert r['type'] == 'proton' and r['name'] == 'Proton - Experimental' and not r['error'] and not r['umu'], r
        cl = os.path.join(TMP, 'DarkOrbit_Version1.1.115')
        cmd, env = IST.command(cfg, cl, os.path.join(TMP, 'logs', 'client.log'))
        assert cmd[:3] == [os.path.join(ps[0]['route'], 'proton'), 'run', os.path.join(cl, 'DarkOrbit.exe')] and cmd[3] == IST.LOGIN_URL, cmd
        assert cmd[cmd.index('-logFile') + 1].startswith('Z:') and '/' not in cmd[cmd.index('-logFile') + 1]
        assert env['STEAM_COMPAT_DATA_PATH'] == os.path.join(PTH.SAVE, 'proton') and env['STEAM_COMPAT_CLIENT_INSTALL_PATH'] == ps[0]['steam']
        # without 32-bit Vulkan (loader and driver) Proton is in the new WoW64 mode; with it the environment is left alone
        lib32, icd = os.path.join(TMP, 'lib32'), os.path.join(TMP, 'icd.d')
        os.makedirs(lib32)
        os.makedirs(icd)
        RUN.LIB32, RUN.ICD_FOLDERS = (lib32,), (icd,)

        def elf(p, klass):
            with open(p, 'wb') as fh:
                fh.write(b'\x7fELF' + bytes([klass]))

        def write_json(name, lib_path):
            with open(os.path.join(icd, name), 'w') as fh:
                json.dump({'ICD': {'library_path': lib_path}}, fh)
        assert not RUN.vulkan32() and IST.command(cfg, cl, 'c.log')[1]['PROTON_USE_WOW64'] == '1'
        elf(os.path.join(lib32, 'libvulkan.so.1'), 1)
        elf(os.path.join(lib32, 'libvulkan_radeon.so'), 2)                                          # a 64-bit driver does not count
        write_json('radeon_icd.json', 'libvulkan_radeon.so')
        write_json('corrupt.json', None)
        assert not RUN.vulkan32()
        elf(os.path.join(TMP, 'libGLX_nvidia.so.0'), 1)                                             # a 32-bit driver with a full path
        write_json('nvidia_icd.i686.json', os.path.join(TMP, 'libGLX_nvidia.so.0'))
        assert RUN.vulkan32()
        env = IST.command(cfg, cl, 'c.log')[1]
        assert 'PROTON_USE_WOW64' not in env or 'PROTON_USE_WOW64' in os.environ, env
        # if umu-run is installed use it (PROTONPATH the found Proton, verb run: extra clients in the same prefix)
        progs['umu-run'] = '/usr/bin/umu-run'
        cmd, env = IST.command(cfg, cl, 'c.log')
        assert cmd[:2] == ['/usr/bin/umu-run', os.path.join(cl, 'DarkOrbit.exe')] and env['PROTONPATH'] == ps[0]['route'], cmd
        assert env['PROTON_VERB'] == 'run' and env['WINEPREFIX'] == os.path.join(PTH.SAVE, 'proton')
        assert 'winhttp=n,b' in env['WINEDLLOVERRIDES'] or 'WINEDLLOVERRIDES' in os.environ    # BepInEx Doorstop
        del progs['umu-run']
        # a manually chosen Proton (folder or script), a missing Proton
        cfg.update({'runner': 'proton', 'runner_path': os.path.join(lib, 'steamapps', 'common', 'Proton 8.0', 'proton')})
        assert RUN.find(cfg)['name'] == 'Proton 8.0'
        cfg.update({'runner_path': os.path.join(TMP, 'none')})
        assert 'proton' in RUN.find(cfg)['error']
        try:
            IST.command(cfg, cl, 'c.log')
            raise AssertionError('command built without Proton')
        except RuntimeError:
            pass
        # Wine: prefix save/wine, Mono/Gecko windows off
        cfg.update({'runner': 'wine', 'runner_path': ''})
        cmd, env = IST.command(cfg, cl, 'c.log')
        # the client opens in Wine from the S: drive (8029ccc4: dosdevices/s: -> the client's parent folder); on a host where a symlink cannot be made
        # (Windows: no file is named 'c:') the Z: path
        s_link = os.path.islink(os.path.join(env['WINEPREFIX'], 'dosdevices', 's:'))
        exe_path = r'S:\DarkOrbit_Version1.1.115\DarkOrbit.exe' if s_link else RUN.win_path(os.path.join(cl, 'DarkOrbit.exe'))
        assert cmd[:2] == [progs['wine'], exe_path] and env['WINEPREFIX'] == os.path.join(PTH.SAVE, 'wine')
        assert env['WINEDLLOVERRIDES'] == 'mscoree,mshtml=;winhttp=n,b' or 'WINEDLLOVERRIDES' in os.environ
        # BepInEx: the user's own override is kept, if winhttp is there it is not overwritten
        e = {'WINEDLLOVERRIDES': 'd3d11=n;'}
        RUN.dll_override(e, 'mscoree,mshtml=', 'winhttp=n,b')
        assert e['WINEDLLOVERRIDES'] == 'd3d11=n;mscoree,mshtml=;winhttp=n,b', e
        e = {'WINEDLLOVERRIDES': 'winhttp,dxgi=b'}
        RUN.dll_override(e, 'winhttp=n,b')
        assert e['WINEDLLOVERRIDES'] == 'winhttp,dxgi=b', e
        cfg.update({'wine_prefix': os.path.join(TMP, 'prefix')})
        assert IST.command(cfg, cl, 'c.log')[1]['WINEPREFIX'] == os.path.join(TMP, 'prefix')
        del progs['wine']
        assert RUN.find(cfg)['error'] and RUN.summary(cfg)['protons']
        # automatic, no Proton and no Wine: the error mentions both (Steam is ignored)
        os.environ['USERPROFILE'] = os.environ['HOME'] = os.path.join(TMP, 'empty_home')
        cfg.update({'runner': 'auto', 'wine_prefix': ''})
        r = RUN.find(cfg)
        assert r['type'] == 'wine' and 'Proton' in r['error'], r
        # custom command (like CrossOver): WINEPREFIX is left alone unless a prefix is given
        cfg.update({'runner': 'special'})
        assert RUN.find(cfg)['error']
        cfg.update({'runner_path': '"/Applications/CrossOver.app/wine" --bottle DO'})
        cmd, env = IST.command(cfg, cl, 'c.log')
        assert cmd[:4] == ['/Applications/CrossOver.app/wine', '--bottle', 'DO', os.path.join(cl, 'DarkOrbit.exe')], cmd
        assert 'winhttp=n,b' in env['WINEDLLOVERRIDES'] or 'WINEDLLOVERRIDES' in os.environ
        # macOS: no Proton
        RUN.LINUX, RUN.MAC = False, True
        cfg.update({'runner': 'proton', 'runner_path': ''})
        assert RUN.find(cfg)['error'] and RUN.summary(cfg)['platform'] == 'darwin' and RUN.protons() == []
        cfg.update({'runner': 'auto'})
        assert RUN.find(cfg)['type'] == 'engine'            # automatic on macOS: the Wine the panel installed itself (8029ccc4)
    finally:
        RUN.WINDOWS, RUN.LINUX, RUN.MAC, RUN.shutil, RUN.LIB32, RUN.ICD_FOLDERS = old[:6]
        for k, v in zip(('USERPROFILE', 'HOME'), old[6:]):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # Windows: the command is the exe and its arguments, the environment is the panel's
    cmd, env = IST.command(cfg, 'C:\\game', 'c.log')
    assert cmd[0] == os.path.join('C:\\game', 'DarkOrbit.exe') and cmd[-2:] == ['-logFile', 'c.log'] and env is None
    # the Wine process's command line is a Windows path; the wine that opens it, the Proton script and steam.exe do not count
    for line, ok in ((r'Z:\home\pilot\Open Orbit\DarkOrbit_Version1.1.115\DarkOrbit.exe http://127.0.0.1:8090/#darkorbit://', True),
                     (r'C:\windows\system32\steam.exe Z:\home\p\DarkOrbit.exe -logFile x', False),
                     ('/usr/bin/wine /home/p/DarkOrbit.exe http://127.0.0.1:8090/', False),
                     ('python3 /home/p/Proton 9.0/proton run /home/p/DarkOrbit.exe', False)):
        assert bool(IST.WINE_CLIENT.match(line.lower())) == ok, line
    print('runner: ok')


if __name__ == '__main__':
    try:
        settings()
        calendar()
        auction()
        world_multipliers()
        shop_price()
        saves()
        panel()
        client_update()
        shortcut()
        protocol()
        runner()
    finally:
        SET.configure(path=False)
        shutil.rmtree(TMP, ignore_errors=True)
    print('OK: settings, calendar selection, auction rivals, world multipliers, shop price, save slots, panel, '
          'desktop shortcut, protocol adaptation, Wine / Proton')
