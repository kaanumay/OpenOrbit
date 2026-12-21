"""Player suggestions (October 30, second round):
- the Liberator costs 40,000 credits in the shop (items.json extra shop credit entry); also in the bots' catalog;
- the user's own bots in a bot package (BT.parse_custom, PS.generate_roster special): name, company, behavior, language; a faulty
  line is rejected; they are added to the existing roster; generation without special is the same as before;
- admin mode (admin_mode.py): badge 6000 and the admin ship, outside the rank system and the Hall of Fame, chat role "admin",
  spectator: aliens do not target and no damage; bots do not attack the admin;
- bots and the admin (bot/admin_warnings.py): warning detection (ordinary chat is not a warning), the warned bot's apology and its
  timed restrictions (boxes, PvP, chat), the language model's system note and persona note;
- statistics: gate times (GALAXY.record_duration; bot gate runs), the Statistics tab of the character editor.
No real save is used (temporary folder). Usage: python -I test_admin.py
"""
import json, os, random, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='oo_admin_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # bot packages must not be written to the real save
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T          # noqa: E402  (temporary save, profile, world)
sys.path.insert(0, os.path.join(T.SERVER, 'panel'))
import settings as SET                        # noqa: E402
import game                              # noqa: E402
import galaxy_gates as GALAXY                      # noqa: E402
import ranks as RT                       # noqa: E402
import community as TP                    # noqa: E402
import admin_mode as YM               # noqa: E402
import bots as BT                      # noqa: E402
import save_editor as SE               # noqa: E402
from bot import ship as BG              # noqa: E402
from bot import galaxy_gates as BK               # noqa: E402
from bot import catalog as K             # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import manager as MGR           # noqa: E402
from bot import admin_warnings as AW     # noqa: E402

SETTINGS = {}
_get = SET.get
SET.get = lambda k, *a: SETTINGS[k] if k in SETTINGS else _get(k, *a)


def liberator():
    pr = T.new_profile('lib', level=5)
    m = T.shop(pr)
    it = m.catalog['ship_liberator']
    assert it['currency'] == 'virtual' and it['price'] == [40000.0] and it['cost'] == '40,000 C.', it
    assert any(x['lootId'] == 'ship_liberator' for x in m.lists['ship']['itemList'])
    assert K.price('ship_liberator') == ('C', 40000.0) and 'ship_liberator' in K.ships()
    print('Liberator: 40,000 C in the shop and in the bot catalog: OK')


def custom_bots():
    summary = BT.parse_custom('# yorum\nKaan\nStarHunter, VRU\nOldMiner; MMO; kasici; tr\nRedBaron\tEIC\thunter', used=['Oyuncu'])
    assert summary == [{'name': 'Kaan'}, {'name': 'StarHunter', 'company': 3}, {'name': 'OldMiner', 'company': 1, 'archetype': 'grinder', 'lang': 'tr'},
                  {'name': 'RedBaron', 'company': 2, 'archetype': 'hunter'}], summary
    for text, message in (('a', 'geçerli bir ad'), ('Kaan\nkaan', 'zaten'), ('Oyuncu', 'zaten'), ('Kaan, Mars', 'anlaşılamadı')):
        try:
            BT.parse_custom(text, used=['Oyuncu'])
            raise SystemExit('accepted: %r' % text)
        except BT.BotError as e:
            assert message in str(e), (text, e)
    k = PS.generate_roster(11, 30, (1, 1, 1), 'mixed', special=summary)
    assert [x['name'] for x in k[:4]] == ['Kaan', 'StarHunter', 'OldMiner', 'RedBaron'] and all(x.get('special') for x in k[:4])
    assert k[1]['company'] == 3 and k[2]['company'] == 1 and k[2]['personality']['archetype'] == 'grinder' and k[2]['personality']['lang'] == 'tr'
    assert k[3]['personality']['archetype'] == 'hunter' and not any(x.get('special') for x in k[4:])
    assert sorted([x['company'] for x in k]).count(1) == 10 and len({x['name'].lower() for x in k}) == 30   # the distribution holds, no repeated names
    assert PS.generate_roster(11, 30, (1, 1, 1), 'mixed') == PS.generate_roster(11, 30, (1, 1, 1), 'mixed', special=())   # old packages do not change
    pid = BT.create('Ozel Paket', count=20, special='Kaan, VRU, lider\nStarHunter', players=['Oyuncu'])
    d = BT.read(pid)
    assert [x['name'] for x in d['roster'][:2]] == ['Kaan', 'StarHunter'] and d['roster'][0]['company'] == 3 and len(d['roster']) == 20
    BT.roster(pid, special='Kaan\nNewGuy, EIC')
    d = BT.read(pid)
    assert len(d['roster']) == 21 and d['roster'][-1]['name'] == 'NewGuy' and d['roster'][-1]['company'] == 2 and d['roster'][-1]['special']
    rows = BT.detail(pid)['roster']
    assert rows[0]['special'] and 'rank' in rows[0] and 'stats' in rows[0]      # gate times: the bot window (bot/edit.view)
    print('own bots: parsing, errors, at the head of the roster, adding to the roster: OK')


def admin_rows(w):
    """Report 14: the GM console sends the admin rank by itself (the client opens its window only for dailyRank 6000), so the save
    editor's Admin card must not grey it out while admin mode is off; only the settings that need admin mode are greyed."""
    p = w.p
    TP.GAME = type('G', (), {'PROFILE': p, 'CURRENT': None})()
    SETTINGS.update(admin_mode=False, gm_console=True)
    try:
        assert not YM.is_open(p) and p.ship_init()['dailyRank'] == YM.BADGE      # the badge comes from the GM console, not admin mode
    finally:
        SETTINGS.pop('gm_console')
    import panel as PN
    rows = {s['key']: PN._schema_row(s) for s in SET.SCHEMA if s['key'] in PN.ADMIN_KEYS}
    assert {k: r.get('condition') for k, r in rows.items()} == {'admin_mode': None, 'admin_ship': 'admin_mode', 'admin_powers': None,
                                                               'admin_spectator': ['admin_mode', 'admin_powers'],
                                                               'admin_chat': ['admin_mode', 'admin_powers'], 'gm_console': None}, rows
    assert 'even with admin mode off' in SET.BY_KEY['gm_console']['description']
    js = open(os.path.join(T.SERVER, 'panel', 'ui', 'saves.js'), encoding='utf8').read()
    assert "conds.length && !conds.some(c => r.values[c]) ? ' off' : ''" in js and "s.key !== 'admin_mode' && !on" not in js
    print('Admin card: the GM console is not greyed out without admin mode, its badge is explained: OK')


def manager(w, y):
    p = w.p
    TP.GAME = type('G', (), {'PROFILE': p, 'CURRENT': None})()
    SETTINGS.update(admin_mode=False)
    assert not YM.is_open(p) and p.ship_init()['dailyRank'] != YM.BADGE
    SETTINGS.update(admin_mode=True, admin_ship=1, admin_spectator=False, admin_chat=True)
    f = p.ship_init()
    assert f['dailyRank'] == 6000 and f['typeId'] == 'ship_admin'
    guest = T.new_profile('guest')
    guest.guest = object()
    assert not YM.is_open(guest) and YM.mi(profile=p) and not YM.mi(profile=guest) and YM.name() == p.d['pilot']['userName']
    rank0 = p.d['pilot'].get('dailyRank')
    p.d['pilot']['ep'] = 10 ** 12
    assert RT.live_rank(p) is None and RT.daily_rank(p, force=True) is None and p.d['pilot'].get('dailyRank') == rank0
    assert all(x is not p for x in RT.players(guest))                  # not in the Hall of Fame lists
    import social
    s = social.Social.__new__(social.Social)
    s.p = p
    assert s.chat_user()['role'] == 'admin'
    SETTINGS['admin_chat'] = False
    assert s.chat_user()['role'] == 'chatter'
    # bots do not attack; spectator: aliens do not target, no damage
    n = next(iter([m for m in w.npcs.values() if m.bot is not None]))
    assert not BG.can_attack_player(w, n, w, time.time())
    SETTINGS['admin_spectator'] = True
    assert not w.reachable(time.time())
    g = p.d['ship']
    hp = (g['hitPoints'], g.get('shield', 0))
    w.hurt_hero(5000)
    assert (g['hitPoints'], g.get('shield', 0)) == hp
    hx, hy = w.hero_pos(time.time())
    u = w.spawn_npc_at('73', hx + 200, hy)                     # an alien that has already locked on lets go too
    u.engaged, u.next_think = True, 0
    w.think(u, time.time())
    assert not u.engaged
    SETTINGS['admin_spectator'] = False
    print('admin mode: badge 6000 and UFO, outside rank and lists, chat role, bots do not attack, spectator: OK')


def admin_ships():
    """The admin ships are real hangar entries (player report: the admin's ships could not be equipped or flown): in admin mode the
    moderator ships join the hangar at login with their own configurations, activate at a station and open their equipment window;
    Goliath Admin is a design of the Goliath. With admin mode off they are hidden and the admin look is taken off."""
    pr = T.new_profile('admin_ships')
    TP.GAME = type('G', (), {'PROFILE': pr, 'CURRENT': None})()
    m = T.shop(pr)
    gol = str(pr.add_ship('ship_goliath'))
    SETTINGS.update(admin_mode=False, admin_ship=0, mod_ships_players=False)
    assert m.rescue_depot() == [] and not {s['lootId'] for s in pr.d['ships'].values()} & set(YM.MOD_SHIPS)
    assert 'ship_goliath_design_admincloak' not in m.designs(gol)
    SETTINGS['admin_mode'] = True
    assert m.rescue_depot() == []                                   # nothing from the store: the ships join the hangar
    own = {s['lootId']: sid for sid, s in pr.d['ships'].items()}
    assert set(YM.MOD_SHIPS) <= set(own), own
    m.rescue_depot()                                                # every login: no second copy
    assert sorted(s['lootId'] for s in pr.d['ships'].values()).count('ship_g-admincloak') == 1
    cloak = own['ship_g-admincloak']
    assert set(pr.ship(cloak)['configs']) == {'1', '2'}
    n, f = m.ships_cmd()
    assert {(b['lootId'], b['shipId']) for b in f['ships']} >= {(l, int(own[l])) for l in YM.MOD_SHIPS}, f['ships']
    # take control: the hangar's activation path makes G-AdminCloak the active ship with its client values (client_items.json shipId_90)
    msgs, reload = m.activate({'shipId': int(cloak)}, in_station=True)
    assert reload and msgs[0][1]['result'] == 1 and msgs[0][1]['currentShipLootId'] == 'ship_g-admincloak', msgs
    init = pr.ship_init()
    assert (init['typeId'], init['hitMax']) == ('ship_g-admincloak', 100100000), init
    n, f = m.equipment_cmd(cloak)
    assert n == 'HangarShipEquipmentCommand' and f['lootId'] == 'ship_g-admincloak' and int(f['shipId']) == int(cloak), f
    # Goliath Admin: a design of the owned Goliath, worn from the hangar's design list (its configurations are the Goliath's)
    assert 'ship_goliath_design_admincloak' in m.designs(gol)
    n, f = m.ships_cmd()
    assert 'ship_goliath_design_admincloak' in f['allDesignPack'][[b['shipId'] for b in f['ships']].index(int(gol))]['designList']
    msgs, _ = m.change_model({'shipId': int(gol), 'lootId': 'ship_goliath_design_admincloak'})
    assert msgs[0][1]['resultId'] == 1 and pr.ship_look(gol) == 'ship_goliath_design_admincloak', msgs
    # admin mode off: the admin ships are hidden, the active one is left at the next login, the design comes off
    SETTINGS['admin_mode'] = False
    m.rescue_depot()
    assert pr.ship()['lootId'] not in YM.MOD_SHIPS and pr.ship_look(gol) == 'ship_goliath'
    n, f = m.ships_cmd()
    assert not {b['lootId'] for b in f['ships']} & set(YM.MOD_SHIPS) and 'ship_goliath_design_admincloak' not in m.designs(gol)
    msgs, reload = m.activate({'shipId': int(cloak)}, in_station=True)
    assert not reload and msgs[0][1]['result'] == 0
    print('admin ships: in the hangar with configs, activation, equipment window, Goliath Admin design, hidden when off: OK')


def warnings(w, y):
    name = YM.name()
    for m, k in (('dont worry guys', set()), ('selam millet', set()), ('stop spamming', {'chat'}), ('last warning', {'general'}),
                 ('kutuları çalmayın', {'box'}), ('Predator stop killing newbies', {'pvp'}), ('прекрати спам', {'chat'})):
        assert AW.topics(m) == k, (m, AW.topics(m), k)
    b = y.bots[0]
    b.online = True
    y.llm = None
    who = {'userId': name, 'factionId': str(b.company), 'clanTag': ''}
    y.outgoing.clear()
    y.handle_chat(('room', '/room/global/local/', '%s stop stealing boxes!' % b.name, who), time.time())
    assert AW.active(b, 'box') and not AW.active(b, 'pvp')
    assert any(x[1] is b for x in y.outgoing), 'the warned bot did not apologize'
    assert not BG.is_theft(w, b, ('b', y.bots[1].uid))
    assert b.memory.d[name.lower()]['n'].get('warned') == 1
    # PvP warning: does not attack bots or players
    y.handle_chat(('whisper', b, 'stop killing newbies', who), time.time())
    assert AW.active(b, 'pvp') and b.k['warning']['number'] == 2
    n = BG.BotShip(b, 5000, 5000, time.time())
    m = BG.BotShip(next(x for x in y.bots if x.company != b.company), 5100, 5000, time.time())
    assert not BG.can_attack_bot(w, n, m, time.time())
    # chat warning: spontaneous talk is mostly silent, replies still go out
    AW.warn(b, {'chat'}, time.time())
    y.outgoing.clear()
    for _ in range(200):
        y.speak(b, 'global', 'hello', now=time.time())
    assert len(y.outgoing) < 100, len(y.outgoing)
    y.speak(b, 'global', 'response', now=time.time(), priority=True)
    assert y.outgoing[-1][3] == 'response'
    # ordinary chat punishes nobody
    b2 = y.bots[2]
    b2.online = True
    y.handle_chat(('room', '/room/global/local/', 'dont worry guys, %s' % b2.name, who), time.time())
    assert not (b2.k.get('warning') or {}).get('number')
    # language model: system and persona note
    from bot import llm as LL
    assert name in AW.system_note() and 'GAME MASTER' in AW.system_note()
    assert 'game master warned him' in LL.persona(b, y)
    SETTINGS['admin_mode'] = False
    assert AW.system_note() == ''
    SETTINGS['admin_mode'] = True
    print('warnings: detection, apology, box/PvP/chat restriction, memory, language model notes: OK')


def powers_without_badge(w, y):
    """Admin powers without the badge (admin_powers, admin mode off): the normal rank, ship and lists stay; Spectator, Admin in chat
    and the bots heeding the warnings apply, each by its own setting."""
    p = w.p
    SETTINGS.update(admin_mode=False, admin_powers=True, admin_spectator=False, admin_chat=True, admin_ship=1)
    f = p.ship_init()
    assert not YM.is_open(p) and YM.powers(p) and f['dailyRank'] != YM.BADGE and f['typeId'] == p.d['ship']['typeId']
    assert YM.name() is None and not YM.mi(profile=p) and any(x is p for x in RT.players(p))      # in the rank system and the lists
    import social
    s = social.Social.__new__(social.Social)
    s.p = p
    assert s.chat_user()['role'] == 'admin'
    SETTINGS['admin_chat'] = False
    assert s.chat_user()['role'] == 'chatter'
    g = p.d['ship']
    hp = (g['hitPoints'], g.get('shield', 0))
    SETTINGS['admin_spectator'] = True
    w.hurt_hero(5000)
    assert (g['hitPoints'], g.get('shield', 0)) == hp and not w.reachable(time.time())
    # the bots heed the warning of a player with the powers
    name = p.d['pilot']['userName']
    assert YM.moderator(name) and YM.moderator(name.upper()) and not YM.moderator('somebody')
    b = y.bots[4]
    b.online = True
    y.llm = None
    y.handle_chat(('room', '/room/global/local/', '%s stop stealing boxes!' % b.name, {'userId': name, 'factionId': str(b.company), 'clanTag': ''}),
                  time.time())
    assert AW.active(b, 'box')
    # powers off: none of them, even with their own settings on
    SETTINGS['admin_powers'] = False
    SETTINGS['admin_chat'] = True
    assert not YM.powers(p) and not YM.spectator(p) and s.chat_user()['role'] == 'chatter' and not YM.moderator(name)
    SETTINGS.update(admin_mode=True, admin_spectator=False)
    print('admin powers without the badge: own rank and ship, admin chat, spectator, warnings, each by its setting: OK')


def stats(w, y):
    d = {}
    GALAXY.record_duration(d, 'alpha', 600)
    GALAXY.record_duration(d, 'alpha', 420)
    assert d['gate_times']['alpha'] == {'best': 420, 'last': 420, 'number': 2}
    GALAXY.record_duration(d, 'alpha', 900)
    assert d['gate_times']['alpha'] == {'best': 420, 'last': 900, 'number': 3}
    b = y.bots[3]
    b.k['level'] = 12
    b.plan = {}
    from bot.goals.gate_run import GateRun
    st = BK.state(b)
    st['built'] = ['alpha']
    BK.can_run = lambda bot: 'alpha'                       # the run's difficulty is not under test, only the recording of its duration
    BK.run_result = lambda bot, k, rng=None: (True, 700.0)
    tgt = GateRun()
    tgt.start(b, type('B', (), {'now': time.time(), 'y': y})())
    for _ in range(40):                                    # it flies to its X-1 first, the run starts there
        if b.plan['phase'] == 'travel':
            b.en_route_time = 0
            tgt.abstract(b, 1, y)
    b.plan['success'] = True
    y.now = b.plan['end_time'] + 1
    tgt.abstract(b, 1, y)
    assert b.k['gate_times']['alpha'] == {'best': 700, 'last': 700, 'number': 1}, b.k['gate_times']
    p = w.p
    p.d['gate_times'] = d['gate_times']
    RT.counters(p)['npc']['13'] = 5
    s = SE.stats(p)
    assert s['gates'][0]['name'] == GALAXY.GATES['alpha']['name'] and s['gates'][0]['best'] == 420
    assert s['npc'][0][0].startswith('-=[ Cubikon') and s['npc'][0][1] == 5 and s['points']['rankPoints'] >= 0
    print('statistics: gate times (player and bot), the editor Statistics tab: OK')


def main():
    random.seed(4)
    liberator()
    custom_bots()
    admin_ships()
    pr = T.new_profile('manager', level=20, map_id=5)
    w, sent = T.world(pr, 5)
    package = dict(name='direction', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(5, 12, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    b = y.bots[5]
    n = BG.BotShip(b, 4000, 4000, time.time())
    w.npcs[n.id] = n
    b.body = n
    admin_rows(w)
    manager(w, y)
    warnings(w, y)
    powers_without_badge(w, y)
    stats(w, y)
    print('OK: admin mode, own bots, Liberator, statistics')


if __name__ == '__main__':
    main()
