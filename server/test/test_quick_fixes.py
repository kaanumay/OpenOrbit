"""O1 - quick fixes and missing links test (roadmap O1, 2026-10-18; no client):
- menu: event windows (labyrinth, Agatus, NPC events) tied to the calendar, R-Zone and Stellar Pathfinder hidden, WindowItemCommand in a
  session (maximized=False), encoded;
- the gate window's reward guide (unityApi/guide/ggRewards.php): the client's XML format, probability classes;
- achievements: Season Pass (LevelAbsolute, Gold Pass condition, season group), Dispatch, an alien by its ShipIcon name (NPCSelectionKill),
  Plutus score (EventScore), Assembly (BuildRecipe), the mine window and reset on death (TriggerMine), package (CollectPackage:
  Prosperous's 88,888 credits), Eternal Gate wave (ClearGalaxyGateWave; always-open group);
- indicators: cargo maximum (UpdateCargoSpaceCommand), healing numbers (0|A|HL: repair robot, Backup Shield), the Emperor Sibelon ring,
  battle status lines and battle music, Behemoth's EMP interference (0|n|EMAL), "not enough money" once in auto-buy, N.O.V.A. tooltip
  (ActivePerkUpdateCommand), the P.E.T. gear's cooldown;
- requests: pilot card (status, rename, the profile's name on the card), instant repair with a voucher at the repair station (voucher counts
  in the tooltip), ranking rewards (RankRewardRequest; the ranges in the Plutus/EBL/Astral info commands), voucher history;
- panel: resetting the key bindings to default;
- missions: the three added missions (The Skylab, Incoming!, Proven Pilot) and condition types 70/75/76; the current state when a mission
  is accepted.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_quick_fixes.py
"""
import datetime, json, os, sys, tempfile, threading, time
import xml.dom.minidom as MD

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_quick_')
os.environ.setdefault('OO_SAVE_DIR', os.path.join(TMP, 'save'))     # the name record, clans and bot packs must not be written to the real save
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import player_profile as PR           # noqa: E402
import achievement as BS          # noqa: E402
import season as SZN           # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import event_gate as EKP   # noqa: E402
import quest as QU            # noqa: E402
import rankings as RK         # noqa: E402
import shop as SHP           # noqa: E402
import pet as PETM            # noqa: E402
import extras as EX           # noqa: E402
from player_profile import Profile     # noqa: E402

WEB_TMP = tempfile.mkdtemp(prefix='oo_quick_web_')


def rt(n, f):
    """Encode-decode: the message must pass through the protocol."""
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def seed():
    return game.TEMPLATE.entry.get('seed')


def new_profile(name, level=25, pet=False, map_id=5):
    pr = Profile(seed(), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=level, premium=True)
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'], y=st['posY'])
    pr.d['pilot']['factionId'] = st['type']   # the pilot is of this base's company (E7: no service at an enemy base)
    pr.d['ores'] = []
    pr.sync_cargo()
    if pet:
        pr.d['pet'] = PETM.new_pet(pr)
    return pr


class Rec:
    """Instead of the profile's ach: records the events."""
    def __init__(self):
        self.ev = []

    def __call__(self, kind, **kw):
        self.ev.append((kind, kw))
        return []

    def kinds(self, kind):
        return [kw for k, kw in self.ev if k == kind]


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.lock = threading.Lock()

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            with self.lock:
                self.msgs.append((name, f))

    def last(self, i, name):
        return next((f for n, f in reversed(self.msgs[i:]) if n == name), None)

    def legacy(self, i):
        return [f['message'] for n, f in self.msgs[i:] if n == 'LegacyModule']


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.req('VersionRequest', version='x')
        self.req('LoginRequest')
        self.req('ReadyRequest', readyTypeStr='', readyType=1)

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def mark(self):
        return len(self.sock.msgs)

    def stop(self):
        if self.s.world:
            self.s.world.stop()


def world(pr, map_id=5):
    sent = []
    w = world_module.World(pr, lambda m: sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, None)
    return w, sent


def legacy_of(sent):
    return [f['message'] for n, f in sent if n == 'LegacyModule']


# ------------------------------------------------------------------ menu
def menu():
    CAL.configure(['x', '--event=none,labyrinth,agatus'])
    try:
        assert PR.window_events('npc_event') == ('halloween', 'hitac', 'immortal_union', 'protegit')      # Hitac: E9
        assert PR.event_window_visible('frozen_labyrinth') and PR.event_window_visible('agatus_event')
        assert not PR.event_window_visible('npc_event') and not PR.event_window_visible('plutus')
        pr = new_profile('menu')
        _, ui = pr.generate('@arayuz')
        vis = {it['itemId']: it['visible'] for b in ui['featureBars'] for it in b['featureBarItems']}
        assert vis['frozen_labyrinth'] and vis['agatus_event'] and not vis['npc_event'] and not vis['plutus']
        # R-Zone hidden; Stellar Pathfinder must stay visible: the client looks the item up by name at login (live test H96)
        assert not vis['rzone'] and vis['stellar_pathfinder']
        items = pr.event_window_items()
        # with O3 also Chromin, Galaxy Trek, Fiesta ...; Urgent Missions' visibility is reported by its own system (urgent_quests.py)
        assert {f['itemId'] for n, f in items} == set(PR.EVENT_WINDOWS) - PR.OWN_SYNC
        assert all(not f['maximized'] and n == 'WindowItemCommand' for n, f in items)
        for n, f in items:
            rt(n, f)
        # session: when the calendar changes only the changed items
        o = Session(new_profile('menu2'))
        try:
            o.s.cal_next = 0
            o.s.tick(time.time())                  # first round: the baseline
            CAL.configure(['x', '--event=none,labyrinth,agatus,halloween'])
            i = o.mark()
            o.s.cal_next = 0
            o.s.tick(time.time())
            got = [f for n, f in o.sock.msgs[i:] if n == 'WindowItemCommand']
            # Halloween: the NPC event and the Mini Client reward (H155)
            assert [f['itemId'] for f in got] == ['npc_event', 'miniclient_reward'] and all(f['visible'] for f in got), got
            assert o.sock.last(i, 'EventUpdateCommand')
        finally:
            o.stop()
    finally:
        CAL.configure(['x', '--event=none'])
    print('menu and windows: ok')


# ------------------------------------------------------------------ gate guide
def gate_guide():
    sys.argv = ['web.py', WEB_TMP]
    import web
    sys.argv = ['game.py', TMP]
    doc = MD.parseString(web.gate_rewards_xml())
    gates = {g.getAttribute('name'): {i.getAttribute('id'): (int(i.getAttribute('chance')), int(i.getAttribute('min')))
                                      for i in g.getElementsByTagName('item')} for g in doc.documentElement.childNodes}
    assert set(gates) == set(GALAXY.GATES), set(gates)
    a = gates['alpha']
    assert a['currency_experience'] == (5, 4000000) and a['resource_logfile'][1] == 2 and a['resource_repairvoucher'][0] == 5
    assert gates['epsilon']['equipment_weapon_laser_lf-4'][0] == 3            # 25% -> medium
    assert web.chance_class(1.0) == 5 and web.chance_class(0.05) == 2 and web.chance_class(0.01) == 1
    assert '/unityApi/guide/ggRewards.php' in web.ROUTES
    print('gate reward guide: ok')


# ------------------------------------------------------------------ achievements
def achievements():
    pr = new_profile('achievement')
    b = BS.Achievements(pr, lambda s: None)
    pr.ach = b.event
    gold = datetime.datetime(2026, 10, 18).timestamp()
    SZN.ACTIVE.clear()                       # the record has no season: the calendar's season
    # seasons start in February, May, August, November (202508 Q10, 202511 Q11, 202608 Q14); if it is not in the client, the newest one before it
    assert SZN.achievement_group(gold) == 'SEASONPASS_Q14'
    assert SZN.achievement_group(datetime.datetime(2025, 10, 1).timestamp()) == 'SEASONPASS_Q10'
    assert SZN.achievement_group(datetime.datetime(2026, 1, 15).timestamp()) == 'SEASONPASS_Q11'
    assert SZN.achievement_group(datetime.datetime(2023, 1, 1).timestamp()) is None
    BS.set_events({'SEASONPASS_Q14'})
    b.event('season_level', value=50, group='SEASONPASS_Q13')
    assert b.level('achievement_seasonpass_202608') == 0                   # another season's group
    b.event('season_level', value=60, group='SEASONPASS_Q14')
    assert b.level('achievement_seasonpass_202608') == 1
    b.event('season_level', value=80, group='SEASONPASS_Q14')
    assert b.level('achievement_seasonpass_202608') == 2
    # Season Pass: the level does not count without a Gold Pass
    rec = Rec()
    pr2 = new_profile('sp')
    pr2.ach = rec
    season = SZN.Season(pr2, lambda s: None)
    season.ensure()
    season.add_points(10 ** 7)
    assert rec.kinds('season_level')[-1]['value'] == 0
    season.st['gold'] = True
    season.level_event()
    assert rec.kinds('season_level')[-1]['value'] == season.level() > 0
    BS.set_events(set())
    # Dispatch, Eternal Gate (always-open group), mine, Assembly
    for _ in range(5):
        b.event('dispatch', incident='DISPATCH_GATE')
    assert b.level('achievement_dispatch_gate') == 1 and b.level('achievement_dispatch_retriever') == 0
    b.event('gate_wave', type='ETERNAL_GATE', wave=41)
    assert b.level('achievement_event_eternalgate-waves') == 0
    b.event('gate_wave', type='ETERNAL_GATE', wave=30)                    # does not fall back
    b.event('gate_wave', type='ETERNAL_GATE', wave=101)
    assert b.level('achievement_event_eternalgate-waves') == 2
    for _ in range(9):
        b.event('shot', weapon='MINE')
    b.event('death', reason='NPC')                                         # on death the mine counter starts again
    for _ in range(9):
        b.event('shot', weapon='MINE')
    assert b.level('achievement_misc_mines-trigger-deathless') == 0
    b.event('shot', weapon='MINE')
    assert b.level('achievement_misc_mines-trigger-deathless') == 1
    # event groups
    BS.set_events({'EVENT_HALLOWEEN', 'GhostBosses', 'EVENT_GAUNTLETOFPLUTUS', 'EVENT_PROSPEROUS', 'EVENT_VALENTINE'})
    assert BS.ship_icons('..::{ Boss StreuneR }::..')[0] == 'BOSS_StreuneR' and 'BOSS_FRIGHTFUL_CURCUBITOR' in BS.ship_icons(
        'Frightful Curcubitor')
    for _ in range(24):
        b.event('kill', avatar='NPC', npc=14, name='..::{ Boss Streuner }::..')
    b.event('kill', avatar='NPC', npc=1, name='-=[ Streuner ]=-')            # an ordinary Streuner does not count
    assert b.level('achievement_event_halloween-kill-ghost-bosses') == 0
    b.event('kill', avatar='NPC', npc=0, name='-=[ Boss Curcubitor ]=-')
    assert b.level('achievement_event_halloween-kill-ghost-bosses') == 1
    b.event('event_score', event='GauntletOfPlutus', value=999)
    assert b.level('achievement_event_gauntletofplutus-score') == 0
    b.event('event_score', event='GauntletOfPlutus', value=10000)
    assert b.level('achievement_event_gauntletofplutus-score') == 3
    b.event('assembly_collect', recipe='recipe_blueprint-fwx-com-multiple-valentine', count=141)
    assert b.level('achievement_event_valentine') == 0
    b.event('assembly_collect', recipe='recipe_blueprint-fwx-com-multiple-valentine', count=1)
    assert b.level('achievement_event_valentine') == 1
    b.event('package', package='package_event_reward-prosperous-alphabetagamma-sub')
    assert b.level('achievement_event_prosperous-gg') == 1
    BS.set_events(set())
    # ABG gate in the Prosperous event: the 88,888 credit reward and the package's achievement event
    CAL.configure(['x', '--event=none,prosperous'])
    try:
        import random
        bundle = CAL.gate_bundles('alpha')              # wiki: Prosperous Package 8% (88,888 credits is the package's certain item), not at every completion
        assert [s['package'] for s in bundle] == ['package_event_reward-prosperous-alphabetagamma-sub'] and not CAL.gate_bundles('delta')
        assert bundle[0]['probability'] == 0.08 and ['currency_credits', 88888, 1.0] in bundle[0]['items']
        assert not [r for r in CAL.gate_rewards('beta') if r[0] == 'currency_credits']
        pr3 = new_profile('prosperous')
        rec3 = Rec()
        pr3.ach = rec3
        k = GALAXY.Gates(pr3, lambda s: None)
        rnd = random.random
        try:
            random.random = lambda: 0.99               # the package does not drop
            k.finish('alpha')
            assert rec3.kinds('package') == []
            random.random = lambda: 0.0                # the package drops
            k.finish('alpha')
        finally:
            random.random = rnd
        assert rec3.kinds('package') == [{'package': 'package_event_reward-prosperous-alphabetagamma-sub'}]
    finally:
        CAL.configure(['x', '--event=none'])
    print('achievements: ok')


# ------------------------------------------------------------------ Plutus score
def plutus_points():
    pr = new_profile('plutus')
    rec = Rec()
    pr.ach = rec
    extra = EKP.EventGates(pr, lambda s: None)
    msgs = extra.add_points('plutus', 50)
    msgs += extra.add_points('plutus_easy', 25)                            # Easy and Normal are the same event score
    up = [f for n, f in msgs if n == 'PlutusPointsUpdateCommand']
    assert up[-1]['score'] == 75 and rt('PlutusPointsUpdateCommand', up[-1])
    assert rec.kinds('event_score')[-1] == {'event': 'GauntletOfPlutus', 'value': 75}
    info = extra.plutus_cmds('plutus')[0][1]
    assert info['playerPoints'] == 75 and len(info['playerRanges']) == 8 and info['playerRanges'][3]['from'] == 4
    rt('PlutusInfoCommand', info)
    # when the event is off (no period) the record stays in its own period: a running run does not lose its score
    extra.d['points']['plutus']['period'] = -1
    assert extra.score('plutus')['points'] == 75
    # new period: from zero
    period, CAL.period = CAL.period, lambda k, now=None: (123.0, 456.0)
    try:
        assert extra.score('plutus') == {'period': 123, 'points': 0}
    finally:
        CAL.period = period
    # the alien's point range (data) and the run's kills
    types = {}
    EKP.register_npcs(types)
    cote = next(t for t in types.values() if t['name'].endswith('Cote Lo ]=-') and t['gate'] == 'plutus')
    assert cote['points'] == [4, 6], cote.get('points')
    boss = next(t for t in types.values() if 'Plutus' in t['name'] and t.get('points'))
    assert boss['points'] == [2400, 2600]
    run = object.__new__(EKP.Run)
    run.k, run.key = extra, 'plutus'
    n = type('N', (), {'d': cote})()
    got = run.points(n)[0][1]['score']
    assert 4 <= got <= 6
    n2 = type('N', (), {'d': dict(cote, gate='vortex')})()
    assert run.points(n2) == []                                         # an alien of another gate
    print('Plutus score: ok')


# ------------------------------------------------------------------ indicators (world)
def indicators():
    pr = new_profile('indicator')
    g = pr.d['ship']
    w, sent = world(pr)
    try:
        # repair robot: the "+health" number
        pr.set_hull(hp=g['hitMax'] // 2)
        w.repairing, w.last_combat, w.next_repair = True, 0, 0
        w.repair_rate = lambda: 1000
        w.repair_tick(time.time())
        hl = [m for m in legacy_of(sent) if m.startswith('0|A|HL|')]
        assert hl and hl[0] == '0|A|HL|%d|%d|HPT|%d|1000' % (w.hid, w.hid, int(g['hitPoints'])), hl
        sent.clear()
        assert w.heal_msgs(hp0=g['hitPoints']) == [] and w.heal_msgs(sh0=g['shield'] - 10)[0][1]['message'].endswith('|10')
        # battle status: out of range, return to range, escape; not repeated
        hx, hy = w.hero_pos(time.time())
        n = world_module.NPC(9001, '84', hx + w.laser_range() + 800, hy)
        w.npcs[n.id] = n
        w.target, w.attacking = n.id, True
        w.hero_laser(time.time())
        w.hero_laser(time.time())
        states = [f['combatState'] for m, f in sent if m == 'CombatStateCommand']
        assert states == [world_module.COMBAT_OUT_OF_RANGE] and any(m == 'AttackRangeExceededCommand' for m, f in sent), states
        n.mover.x0 = n.mover.x1 = hx + 100
        n.mover.y0 = n.mover.y1 = hy
        sent.clear()
        w.hero_laser(time.time())
        assert [f['combatState'] for m, f in sent if m == 'CombatStateCommand'] == [world_module.COMBAT_CONTINUES]
        sent.clear()
        n.engaged = True
        w.disengage(n, time.time())
        assert [f['combatState'] for m, f in sent if m == 'CombatStateCommand'] == [world_module.COMBAT_ESCAPED]
        # battle music
        sent.clear()
        w.last_combat = time.time()
        w.music_tick(time.time())
        w.music_tick(time.time())
        w.last_combat = 0
        w.music_tick(time.time())
        assert [f['combatEvent'] for m, f in sent if m == 'CombatMusicCommand'] == [0, 1]
        # Emperor Sibelon's capsule: the ring
        sent.clear()
        boss = world_module.NPC(9002, '84', hx + 500, hy)
        w.npcs[boss.id] = boss
        w.alien.capsules[77] = dict(x=hx, y=hy, type='shield', owner=boss.id)
        w.alien.collect_capsule(boss, 77, {'hp': 0.1, 'shield': 0.1, 'damage': 0.1})
        ring = [f for m, f in sent if m == 'EmperorSibelonBuffRingCommand']
        assert ring and ring[0]['type'] == 1 and ring[0]['avatarId'] == boss.id and ring[0]['radius'] > 0
        # Behemoth's cloak-breaking EMP: mini-map interference
        sent.clear()
        boss.behavior = dict(boss.behavior, cloak_breaker={'range': 99999})
        w.abilities.cloaked = lambda now: True
        w.alien.uncloak(boss, time.time())
        assert any(m.startswith('0|n|EMAL|') for m in legacy_of(sent))
        # auto-buy: when money is not enough the client's text once
        sent.clear()
        orig = EX.props
        EX.props = lambda p, k, *a: [('equipment_extra_cpu_alb-x', {'type': 'laser', 'threshold': 10 ** 9, 'count': 1000})] if k == 'auto_pickup' \
            else orig(p, k, *a)
        try:
            w.auto_buy = lambda a, n: []
            w.auto_buy_fail = lambda a, n: [('LegacyModule', {'message': '0|5|f|F|U'})]
            for _ in range(3):
                w.next_auto = 0
                w.auto_wait = {}
                w.auto_tick(time.time())
            assert legacy_of(sent).count('0|5|f|F|U') == 1
        finally:
            EX.props = orig
    finally:
        w.stop()
    # shop: the not-enough-money text (uridium / credits)
    pr2 = new_profile('purchase')
    pr2.d['pilot'].update(uridium=0, credits=0)
    m = SHP.Shop(pr2, game.TEMPLATE.replies, lambda s: None)
    assert m.auto_buy_fail('ammunition_laser_mcb-50', 1000) == [('LegacyModule', {'message': '0|5|f|F|U'})]
    assert m.auto_buy_fail('ammunition_laser_lcb-10', 1000) == [('LegacyModule', {'message': '0|5|f|F|C'})]
    pr2.d['pilot'].update(uridium=10 ** 9, credits=10 ** 9)
    assert m.auto_buy_fail('ammunition_laser_mcb-50', 1000) == []
    print('indicators: ok')


# ------------------------------------------------------------------ tamir istasyonu
def repair_station():
    pr = new_profile('repair')
    w, sent = world(pr)
    try:
        hx, hy = w.hero_pos(time.time())
        w.assets.append((123, hx, hy, 'ttip_instant_repair'))
        w.asset_types[123] = 53
        pr.d['gates'] = {'voucher': 0}
        tip = w.asset_msg(123, 'ttip_instant_repair', True)[1]['toolTip']['commandList'][0]
        assert tip['baseKey'] == 'ttip_instant_repair_not_available'
        assert {r['wildcard']: r['replacement'] for r in tip['wildCardReplacements']} == {'%VOUCHERS_PRESENT%': '0', '%VOUCHERS_NEEDED%': '10'}   # forum: 10 vouchers
        g = pr.d['ship']
        pr.set_hull(hp=g['hitMax'] // 3)
        w.instant_repair({'repairAssetId': 123})
        assert g['hitPoints'] < g['hitMax']                              # no voucher
        pr.d['gates']['voucher'] = 23
        tip = w.asset_msg(123, 'ttip_instant_repair', True)[1]['toolTip']['commandList'][0]
        assert tip['baseKey'] == 'ttip_instant_repair' and {r['wildcard']: r['replacement'] for r in tip['wildCardReplacements']} == {'%VOUCHERS_PRESENT%': '23', '%REPAIRS_POSSIBLE%': '2'}
        rt('MapAssetActionAvailableCommand', w.asset_msg(123, 'ttip_instant_repair', True)[1])
        sent.clear()
        w.instant_repair({'repairAssetId': 123})
        assert g['hitPoints'] == g['hitMax'] and pr.d['gates']['voucher'] == 13
        # if the text is not in flashres, legacy() turns it into 0|A|CSTM|...|-1 (the client searches all resources)
        assert any('|repair_voucher_used' in m for m in legacy_of(sent)) and any(m.startswith('0|A|HL|') for m in legacy_of(sent))
        sent.clear()
        w.instant_repair({'repairAssetId': 123})                          # the hull is full: no voucher is spent
        assert pr.d['gates']['voucher'] == 13
        w.assets[-1] = (123, hx + 5000, hy, 'ttip_instant_repair')        # far
        pr.set_hull(hp=1)
        w.instant_repair({'repairAssetId': 123})
        assert pr.d['gates']['voucher'] == 13
    finally:
        w.stop()
    print('repair station: ok')


# ------------------------------------------------------------------ session: pilot card, ranking, N.O.V.A., cargo
def session():
    pr = new_profile('session', pet=True, map_id=1)
    o = Session(pr)
    try:
        i = o.mark()
        o.req('InternalPilotBioUpdateStatusRequest', statusMessage='Selam uzay')
        assert o.sock.last(i, 'InternalPilotBioUpdateResultsCommand')['success'] and pr.d['pilot_bio']['statusMessage'] == 'Selam uzay'
        o.req('InternalPilotBioUpdateRequest', age=20, interest='', month=1, city='İzmir', day=1, country='TR', userId=1, sex='',
              year=2000, contact='', privacySettingsSkilltree=0, privacySettingsUserInfo=0, privacySettingsMessages=0,
              privacySettingsClan=0, privacySettingsEquipment=0)
        assert pr.d['pilot_bio']['statusMessage'] == 'Selam uzay' and pr.d['pilot_bio']['city'] == 'İzmir'   # the status is not lost
        i = o.mark()
        o.req('InternalPilotBioUpdateUserNameRequest', userName='x')
        assert not o.sock.last(i, 'InternalPilotBioUpdateResultsCommand')['success']
        o.req('InternalPilotBioUpdateUserNameRequest', userName='Yeni_Pilot')               # a space is forbidden (the client's change_pilotname_error_signs_illegal)
        assert o.sock.last(i, 'InternalPilotBioUpdateResultsCommand')['success'] and pr.d['pilot']['userName'] == 'Yeni_Pilot'
        i = o.mark()
        o.req('InternalPilotBioRequest', userId=pr.user_id)
        card = o.sock.last(i, 'InternalPilotBioUserProfileCommand')
        assert card and card['userName'] == 'Yeni_Pilot' and card['statusMessage'] == 'Selam uzay', card
        # ranking rewards and voucher history
        i = o.mark()
        o.req('RankRewardRequest', ranking=4, rankType=RK.PLUTUS)
        r = o.sock.last(i, 'RankRewardCommand')
        assert r['rewardRange'] == {'_': 'RankRewardRangeModule', 'from': 4, 'to': 5} and r['rankType'] == 2
        o.req('RankRewardRequest', ranking=1, rankType=RK.EBL)
        r = o.sock.last(i, 'RankRewardCommand')
        assert r['rankType'] == 7 and any(x.get('titleKey') == RK.set_title('title_blacklightRankings-sep2026set1') for x in r['rewardContentModuleList'])   # the set of today's date
        o.req('RankRewardRequest', ranking=26, rankType=RK.ASTRAL)
        r = o.sock.last(i, 'RankRewardCommand')
        assert r['rewardRange']['from'] == 26 and r['rankType'] == 9
        assert all(len(RK.ranges(t)) == 8 for t in (2, 7, 9))
        i = o.mark()
        o.req('EvoucherHistoryListRequest')
        assert o.sock.last(i, 'EvoucherHistoryListCommand') == {'list': []}
        # N.O.V.A.: the tooltip when fitted, at login too
        cap = o.s.new_.nova.new_captain('captain_captain-gen2-eos')
        i = o.mark()
        o.req('CaptainActionRequest', command='updateActiveCaptain', captainId=cap['id'], perkId=0, upgradeLevel=0)
        perks = o.sock.last(i, 'ActivePerkUpdateCommand')['activePerkModuleList']
        assert len(perks) == len(cap['skills']) and all(x['perkTypeId'].startswith('perk_') and x['modifierValue'] > 0 for x in perks)
        assert any(n == 'ActivePerkUpdateCommand' for n, f in o.s.new_.login_msgs())
        # when the cargo maximum changes, to the client
        pr.d['ship']['cargoSpaceMax'] = 1
        i = o.mark()
        o.s.send(o.s.shop.apply_stats())
        cs = o.sock.last(i, 'UpdateCargoSpaceCommand')
        assert cs and cs['cargoSpaceMax'] == pr.d['ship']['cargoSpaceMax'] > 1
        # P.E.T.: the gear is grey during the G-HR1 cooldown
        msgs = o.s.pet.end_release(time.time(), notify=False)
        ch = [f for n, f in msgs if n == 'PetGearActivationChangeCommand']
        assert ch and not ch[0]['active'] and ch[0]['gearType']['typeValue'] == PETM.HEAT_RELEASE
        rt('PetGearActivationChangeCommand', ch[0])
    finally:
        o.stop()
    print('session (pilot card, ranking, N.O.V.A., cargo, P.E.T.): ok')


# ------------------------------------------------------------------ missions
def quests():
    names = {q['name']: k for k, q in QU.QUESTS.items()}
    for n in ('The Skylab', 'Incoming!', 'Proven Pilot'):
        assert n in names, n
    pr = new_profile('quest')
    hull = QU.Quests(pr, lambda s: None)
    conds = lambda qid: [c for c in QU.conditions(QU.QUESTS[qid]['root'])]
    sky = names['The Skylab']
    c = conds(sky)[0]
    assert c['type'] == QU.UPDATE_SKYLAB_TO_LEVEL and c['matches'] == ['PROMETIUM_COLLECTOR']
    hull.st['active'][str(sky)] = {}
    assert not hull.event('skylab', module='ENDURIUM_COLLECTOR', level=5) and not hull.event('skylab', module='PROMETIUM_COLLECTOR', level=0)
    msgs = hull.event('skylab', module='PROMETIUM_COLLECTOR', level=2)
    assert any(n == 'QuestCompletedCommand' for n, f in msgs), msgs
    inc = names['Incoming!']
    c = conds(inc)[0]
    assert c['type'] == QU.PUT_ITEM_IN_SLOT_BAR and c['matches'] == ['standardSlotBar', 'ammunition_laser_mcb-50']
    hull.st['active'][str(inc)] = {}
    assert not hull.event('slot_bar', items={('premiumSlotBar', 'ammunition_laser_mcb-50')})
    upd = [f for n, f in hull.event('slot_bar', items={('standardSlotBar', 'ammunition_laser_mcb-50')}) if n == 'QuestConditionUpdateCommand']
    assert upd, 'the bar condition did not progress'
    pp = names['Proven Pilot']
    goto = [c for c in conds(pp) if c['type'] == QU.VISIT_MAP_ASSET]
    assert goto and goto[0]['matches'] == ['48']
    hull.st['active'][str(pp)] = {str(c['id']): c['targetValue'] for c in conds(pp) if c['type'] != QU.VISIT_MAP_ASSET}
    assert not hull.event('asset', type=50)                                 # not a refinery
    upd = [f for n, f in hull.event('asset', type=48) if n == 'QuestConditionUpdateCommand']
    assert upd, 'the hangar condition did not progress'
    # when a mission is accepted the current state: the profile's shortcut bar and Skylab levels
    pr2 = new_profile('quest2', map_id=1)
    o = Session(pr2)
    try:
        st = pr2.slot_bar_state([])
        assert isinstance(st['items'], set)
        o.s.quest.st['active'][str(sky)] = {}
        o.s.skylab.module('PROMETIUM_COLLECTOR')['level'] = 3
        msgs = o.s.quest_state_events()
        assert any(n == 'QuestCompletedCommand' for n, f in msgs)
        # world: approaching the hangar, a mission event
        w = o.w
        h = next((a for a, x, y, tip in w.assets if w.asset_types.get(a) == 48), None)
        assert h, 'hangar nesnesi none'
        got = []
        w.quest_event = lambda kind, **kw: got.append((kind, kw)) or []
        hx, hy = next((x, y) for a, x, y, tip in w.assets if a == h)
        w.near_assets = set()
        w.hero_pos = lambda now=None: (hx, hy)
        w.check_assets(time.time())
        assert ('asset', {'map': int(w.map_id), 'type': 48}) in got, got
    finally:
        o.stop()
    print('missions: ok')


# ------------------------------------------------------------------ panel
def panel_buttons():
    sys.path.insert(0, os.path.join(SERVER, 'panel'))
    import saves as SAV
    root = tempfile.mkdtemp(prefix='oo_quick_saves_')
    k = SAV.Saves({}, root=os.path.join(root, 'slots'), trash=os.path.join(root, 'deleted'), legacy=os.path.join(root, 'missing.json'))
    os.makedirs(k.dir('a'), exist_ok=True)
    pr = Profile(seed(), k.profile('a'))
    pr.d['key_bindings'] = [{'actionType': 1, 'parameter': 0, 'keyCodes': [99]}]
    pr.save(force=True)
    k.in_use = lambda slot: False
    k.editor_apply('a', [{'operation': 'keybinds'}])           # character editor > Key bindings > Reset to default
    k.editor_commit('a')
    d = json.load(open(k.profile('a'), encoding='utf8'))
    assert d['key_bindings'] == SAV.default_key_bindings() and d['key_bindings']
    print('panel: key bindings: ok')


if __name__ == '__main__':
    menu()
    gate_guide()
    achievements()
    plutus_points()
    indicators()
    repair_station()
    session()
    quests()
    panel_buttons()
    print('ALL OK')
    sys.stdout.flush()
    os._exit(0)
