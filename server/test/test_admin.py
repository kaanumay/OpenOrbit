"""Player suggestions (October 30, second round):
- the Liberator costs 40,000 credits in the shop (items.json extra shop credit entry); also in the bots' catalog;
- the user's own bots in a bot package (BT.parse_custom, PS.generate_roster special): name, company, behavior, language; a faulty
  line is rejected; they are added to the existing roster; generation without special is the same as before;
- admin mode (admin_mode.py): badge 6000 and the admin ship, outside the rank system and the Hall of Fame, chat role "admin",
  spectator: aliens do not target and no damage; bots do not attack the admin;
- admin mode: no level or enemy X-1 lock on the star map and at portals, the jump needs no AJP-01, is
  free and has no cooldown, the key portals take no key;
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
import combat_items as CIT               # noqa: E402
import labyrinth as LB                    # noqa: E402
import world                             # noqa: E402
import map_links as H                    # noqa: E402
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
    assert {k: r.get('condition') for k, r in rows.items()} == {'admin_mode': None, 'admin_ship': 'admin_mode', 'admin_spectator': 'admin_mode',
                                                               'admin_chat': 'admin_mode', 'gm_console': None}, rows
    assert 'even with admin mode off' in SET.BY_KEY['gm_console']['description']
    js = open(os.path.join(T.SERVER, 'panel', 'ui', 'saves.js'), encoding='utf8').read()
    assert "(s.condition && !r.values[s.condition] ? ' off' : '')" in js and "s.key !== 'admin_mode' && !on" not in js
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


def maps(w):
    """No map lock for an admin: the star map's locked group (-1), the choice reply and the portal's level check."""
    p, sent, jumps = w.p, [], []
    TP.GAME = type('G', (), {'PROFILE': p, 'CURRENT': None})()
    guest = T.new_profile('map_guest', level=1, map_id=5)
    guest.guest = object()
    old = (p.d['pilot']['level'], p.d['pilot'].get('uridium', 0), w.send, w.gates, w.near_gate, CIT.has_ajp)
    p.d['pilot'].update(level=1, uridium=5000)
    enemy_x1 = next(m for c, m in CIT.S['jump_cpu']['main_map'].items() if c != str(p.d['pilot']['factionId']))
    high = next(m for m in H.NAMES if H.name(m) == '4-4')
    gate = dict(gateId=990001, target=high, x=0, y=0)

    def locked(pr):
        part = CIT.jcpu_list(pr)[1]['message'].split('|')[4:]
        return {int(m) for k, v in zip(part[0::2], part[1::2]) if k == '-1' for m in v.split(';') if m}

    def texts(action):
        del sent[:]
        action()
        return [f['message'] for n, f in sent if n == 'LegacyModule']

    try:
        w.send, w.gates, w.near_gate = sent.extend, [gate], gate['gateId']
        CIT.has_ajp = lambda pr: True
        SETTINGS['admin_mode'] = False
        assert {enemy_x1, high} <= locked(p)
        for m in (enemy_x1, high):
            assert texts(lambda: w.items.jcpu(['JCPU', 'S', str(m)]))[-1].endswith('|0')
        assert any('jumplevelfalse' in t for t in texts(w.jump)) and not w.jumping
        SETTINGS['admin_mode'] = True
        assert not locked(p) and {enemy_x1, high} <= locked(guest)          # a friend-server guest is never an admin
        for m in (enemy_x1, high):
            assert texts(lambda: w.items.jcpu(['JCPU', 'S', str(m)]))[-1].endswith('|1')
        # no AJP-01 fitted, no uridium: the jump panel is on, every map is free, and a voucher is not spent
        CIT.has_ajp = old[-1]
        p.d['pilot']['uridium'] = 0
        voucher = CIT.S['advanced_jump']['voucher']
        cpu = {'advancedJumpCPUEquipped': False, 'radarCPUEquipped': False}
        SETTINGS['admin_mode'] = False
        assert not CIT.has_ajp(p) and not p.patch_template('CPUInitializationCommand', cpu)['advancedJumpCPUEquipped']
        assert '|-2|' in CIT.jcpu_list(p)[1]['message']
        SETTINGS['admin_mode'] = True
        assert not CIT.has_ajp(guest) and p.patch_template('CPUInitializationCommand', cpu)['advancedJumpCPUEquipped']
        assert CIT.jcpu_list(p)[1]['message'].split('|')[4::2] == ['0']
        p.add_resource(voucher, 1)
        n = p.resource(voucher)
        assert texts(lambda: w.items.jcpu(['JCPU', 'S', str(high)])) == ['0|A|JCPU|C|%d|0|1' % high]
        w.last_combat = 0                                                   # the map was just loaded and the CPU is cooling down
        w.items.born, ready = time.time(), time.time() + 100
        p.d['ajp_ready'] = ready
        assert any(x.startswith('0|A|JCPU|S|') for x in texts(lambda: w.items.jcpu(['JCPU', 'J'])))
        w.items.jump['time'] = 0                                            # the countdown is over
        w.on_jump = lambda *a: jumps.append(a)
        w.items.jump_tick(time.time())
        assert jumps == [(high, None, 'random')] and p.resource(voucher) == n and p.d['pilot']['uridium'] == 0, jumps
        assert p.d['ajp_ready'] == ready                                    # no new cooldown either
        w.jumping = SETTINGS['admin_mode'] = False
        CIT.has_ajp = lambda pr: True                                       # the same moment for a normal player: both cooldowns
        w.items.ajp_target = high
        assert any('jump_cpu_failed_time' in x for x in texts(lambda: w.items.jcpu(['JCPU', 'J']))) and not w.items.jump
        assert any('ttip_block_cooldown' in x for x in texts(lambda: w.items.start_jump(high, 'ajp', time.time()))) and not w.items.jump
        SETTINGS['admin_mode'] = True
        w.on_jump, w.jumping = None, False
        assert not any('jumplevelfalse' in t for t in texts(w.jump)) and any(n == 'JumpInitiatedCommand' for n, f in sent)
    finally:
        w.jumping, w.on_jump = False, None
        w.items.ajp_target = None
        p.d.pop('ajp_ready', None)
        p.d['pilot']['level'], p.d['pilot']['uridium'], w.send, w.gates, w.near_gate, CIT.has_ajp = old
    print('admin: no level or enemy X-1 lock on the star map and at portals, jump without AJP-01 and for free: OK')


def portal_keys(w):
    """The key portals (5-4: Silver Booty Key, Frozen Labyrinth corners: Labyrinth Key) take nothing from an admin."""
    p = w.p
    TP.GAME = type('G', (), {'PROFILE': p, 'CURRENT': None})()
    silver, cost = world.KEY_COST[0]
    lab = LB.Labyrinth.__new__(LB.Labyrinth)
    lab.p, lab.w, lab.log, lab.open_hours = p, w, lambda s: None, lambda now: True
    gate = {'paid': True, 'target': next(iter(LB.MAPS))}
    active = LB.CAL.is_active
    try:
        LB.CAL.is_active = lambda *a: True
        SETTINGS['admin_mode'] = False
        p.add_resource(silver, -p.resource(silver))
        LB.state(p)['key'] = 0
        assert not w.pay_key() and not lab.pay(gate)[0]
        SETTINGS['admin_mode'] = True
        assert w.pay_key() and lab.pay(gate) == (True, [])                  # without a key
        p.add_resource(silver, cost)
        LB.state(p)['key'] = 1
        assert w.pay_key() and lab.pay(gate)[0] and p.resource(silver) == cost and LB.keys(p) == 1      # keys are kept
        lab.open_hours = lambda now: False
        assert not lab.pay(gate)[0]                                         # a closed labyrinth stays closed
    finally:
        LB.CAL.is_active = active
        SETTINGS['admin_mode'] = True
    print('admin: 5-4 and Frozen Labyrinth portals without a key: OK')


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
    maps(w)
    portal_keys(w)
    warnings(w, y)
    stats(w, y)
    print('OK: admin mode, own bots, Liberator, statistics')


if __name__ == '__main__':
    main()
