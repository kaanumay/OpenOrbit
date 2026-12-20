"""O2 - developer mode and single-player conveniences test (roadmap item O2, 2026-10-18; no client):
- GM console: with the setting off dailyRank is the usual one and the requests get no reply; when on dailyRank is 6000, CCInitCommand (box and quest
  lists), commands spawn, kill, box, book (item and package), quest (accept/finish/cancel/finishAll), god, cooldown, pet,
  galaxyGates (setup, bookGGReward), addEternalBlacklightPoints, battleStation (and its build time entry), unknown command, jump;
- panel settings: infinite ammunition, level limits, cooldown multiplier, gate energy and parts, booster duration, cargo, P.E.T. fuel,
  ability cooldown;
- cinematic camera: lock on the boss point, return, release on map change, none when the setting is off;
- hints: once, a closed one does not reopen, a type missing in the client (15) is not sent, the setting, level invitations (a feature already used is skipped),
  event notification once per period; in the world out of ammunition and target selection; in the session level up, second ship, first equipment,
  another company's map;
- kill streak: thresholds 3, 6, 10, 15, 20, reset when the interval is exceeded, the setting;
- live status: the session's current state and its file;
- panel tools: giving items/ships and resetting state in the save editor, item list.
Every message sent is encoded and decoded with protocol.py. The real profile is not used.

Usage: python -I test_gm_conveniences.py
"""
import json, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_o2_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import tips as IP            # noqa: E402
import gm_console as GMC       # noqa: E402
import map_links as H            # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import booster as BOOSTER     # noqa: E402
import ship_ability as SA     # noqa: E402
import combat_items as CIT       # noqa: E402
import live_status as CD      # noqa: E402
import shop as SHP           # noqa: E402
import quest as QU            # noqa: E402
import pet as PETM            # noqa: E402
import cbs as CBSM             # noqa: E402
from player_profile import Profile     # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')
LCB = 'ammunition_laser_lcb-10'


def update(**v):
    """Game settings (the panel's file) with these values; the ones not given are the default."""
    SET.write(SETTINGS, v)
    SET.configure(path=SETTINGS)


def rt(n, f):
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
    pr.d['ores'] = []
    pr.sync_cargo()
    if pet:
        pr.d['pet'] = PETM.new_pet(pr)
    return pr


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

    def all(self, i, name):
        return [f for n, f in self.msgs[i:] if n == name]

    def text(self, i):
        return json.dumps(self.msgs[i:], ensure_ascii=False)


class Session:
    def __init__(self, pr):
        game.PROFILE = pr
        self.pr = pr
        self.sock = FakeSock()
        self.s = game.Session(self.sock, ('test', 0))
        self.req('VersionRequest', version='x')
        self.req('LoginRequest')
        self.req('ReadyRequest', readyTypeStr='', readyType=1)

    def req(self, _name, **f):
        self.s.on_packet(_name, 0, f, None)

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


def hints(msgs):
    return [f['window']['content'] for n, f in msgs if n == 'HintWindowAddComand']


# ------------------------------------------------------------------ GM console
def val(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return {'_': 'CCBooleanValueModule', 'name': '', 'value': v}
    if isinstance(v, int):
        return {'_': 'CCIntValueModule', 'name': '', 'value': v}
    if isinstance(v, str) and v.startswith(('ammunition_', 'equipment_', 'ship_', 'drone_', 'package_', 'resource_')):
        return {'_': 'CCItemValueModule', 'name': '', 'lootId': v}
    return {'_': 'CCStringValueModule', 'name': '', 'value': str(v)}


def at(name, value=None, *sub):
    return {'_': 'CCRequestAttributeModule', 'name': name, 'value': val(value), 'subAttributes': list(sub)}


def cc(o, name, *attrs):
    i = o.mark()
    o.req('CCommandRequest', name=name, attributes=list(attrs))
    return i


def gm_console():
    update()                                     # off (default)
    o = Session(new_profile('gm0'))
    try:
        assert o.sock.last(0, 'ShipInitializationCommand')['dailyRank'] != GMC.ADMIN_RANK
        i = o.mark()
        o.req('CCInitRequest')
        cc(o, 'god')
        assert not o.sock.last(i, 'CCInitCommand') and o.sock.text(i).count('GM: the console is disabled for this account') == 2
        assert not o.w._invulnerable
    finally:
        o.stop()
    update(gm_console=True)
    pr = new_profile('gm', pet=True)
    o = Session(pr)
    try:
        assert o.sock.last(0, 'ShipInitializationCommand')['dailyRank'] == GMC.ADMIN_RANK
        i = o.mark()
        o.req('CCInitRequest')
        ci = o.sock.last(i, 'CCInitCommand')
        assert [c['name'] for c in ci['commands']] == ['box', 'quest'], ci
        boxes = [v['value'] for v in ci['commands'][0]['args'][0]['subAttributes'][0]['range']['valueList']]
        assert 'BONUS_BOX' in boxes and len(boxes) == len(set(boxes))
        quests = [v['value'] for v in ci['commands'][1]['args'][0]['range']['valueList']]
        assert len(quests) == len(QU.QUESTS) and 20000 in quests
        w = o.w
        # spawn: by the type id (the npcId the client sends) or by type name
        with w.lock:
            before = set(w.npcs)
        i = cc(o, 'spawn', at('npcType', '1'), at('amount', 3))
        with w.lock:
            new = [w.npcs[k] for k in set(w.npcs) - before]
        assert len(new) >= 3 and all(n.d.get('npc_id') == 1 for n in new[:3]), [n.tip for n in new]
        assert 'GM: ' in o.sock.text(i)
        i = cc(o, 'spawn', at('npcType', 'no_such'))
        assert 'no alien type' in o.sock.text(i)
        # kill: the aliens in range die with their rewards
        ids = [n.id for n in new]
        ep0, lv0 = pr.d['pilot']['ep'], pr.d['pilot']['level']
        pr.d['pilot']['level'] = 6                  # in their own X-1 the reward drops at level 7, none from 15 (E7)
        cc(o, 'kill', at('range', 3000))
        with w.lock:
            assert not any(k in w.npcs and w.npcs[k].alive for k in ids)
        end = time.time() + 5                       # the reward comes after the explosion (world loop)
        while pr.d['pilot']['ep'] <= ep0 and time.time() < end:
            time.sleep(0.1)
        assert pr.d['pilot']['ep'] > ep0
        pr.d['pilot']['level'] = max(lv0, pr.d['pilot']['level'])
        # kill: the client's other options (live round: "viewport", "target", "almost" ...; name = option, value = range)
        def spawn_one():
            with w.lock:
                before = set(w.npcs)
                hx, hy = w.hero_pos()
                w.spawn_npc_at('84', hx + 300, hy)
                return w.npcs[next(iter(set(w.npcs) - before))]
        n1 = spawn_one()
        w.target = n1.id
        i = cc(o, 'kill', at('almost'))
        assert n1.alive and n1.hp == 1 and n1.shield == 0 and o.sock.last(i, 'ShipSelectionCommand')['hitpoints'] == 1
        cc(o, 'kill', at('target'))
        assert not n1.alive
        n2 = spawn_one()
        with w.lock:
            w.visible.add(n2.id)
        i = cc(o, 'kill', at('viewport'))
        assert not n2.alive and '(viewport)' in o.sock.text(i)
        # box
        with w.lock:
            b0 = len(w.boxes)
        cc(o, 'box', at('spawn', None, at('boxType', 'BONUS_BOX'), at('amount', 4)))
        with w.lock:
            assert len(w.boxes) >= b0 + 4
        # book: item and package
        a0 = pr.ammo('ammunition_laser_ucb-100')
        cc(o, 'book', at('item', 'ammunition_laser_ucb-100', at('amount', 500)))
        assert pr.ammo('ammunition_laser_ucb-100') == a0 + 500
        m = o.s.shop
        pkg = next(k for k in SHP.ITEMS['payment_packages'] if k.startswith('package_') and m.contents(k, 1))
        i = cc(o, 'book', at('package', pkg, at('amount', 1)))
        assert 'package %s' % pkg in o.sock.text(i), o.sock.text(i)[-400:]
        # quest
        st = pr.d['quests']
        q = next(q for q in sorted(QU.QUESTS) if o.s.quest.status(q)[0] == QU.NOT_STARTED and q != 20000)
        cc(o, 'quest', at('accept', q))
        assert str(q) in st['active']
        cc(o, 'quest', at('cancel', q))
        assert str(q) not in st['active']
        cc(o, 'quest', at('finish', q))
        assert str(q) not in st['active'] and q in st['done']
        hull = o.s.quest
        q2 = next(x for x in sorted(QU.QUESTS) if hull.status(x)[0] == QU.NOT_STARTED and x != 20000
                  and not QU.QUESTS[x].get('challenge'))         # when a challenge finishes it goes to score, not to done (E6)
        cc(o, 'quest', at('accept', q2))
        assert str(q2) in st['active']
        q3 = next(x for x in sorted(QU.QUESTS) if hull.status(x)[0] == QU.NOT_STARTED and x not in (20000, q2))
        cc(o, 'quest', at('Accept', q3))                     # the client's page may also send it capitalized
        i = cc(o, 'quest', at('fail', q3))
        assert str(q3) not in st['active'] and o.sock.last(i, 'QuestFailedCommand')['id'] == q3
        i = cc(o, 'quest', at('accept', 999999999))
        assert 'no quest' in o.sock.text(i)
        was = [int(x) for x in st['active']]
        cc(o, 'quest', at('finishAll'))
        assert q2 in st['done'] and all(x in st['done'] for x in was)       # the successor of a finished one can be accepted automatically
        # god: on / off
        g0 = w._invulnerable
        cc(o, 'god')
        assert w._invulnerable != g0
        cc(o, 'god')
        assert w._invulnerable == g0
        # cooldown
        with pr.lock:
            pr.d[CIT.TIMERS] = {'mine': [time.time() + 100, 20000]}
        w.rocket_ready = time.time() + 50
        cc(o, 'cooldown', at('resetAll'))
        assert pr.d[CIT.TIMERS] == {} and w.rocket_ready == 0.0
        # pet
        i = cc(o, 'pet', at('lv', 5))
        assert pr.d['pet']['level'] == 5 and o.sock.last(i, 'PetLevelUpdateCommand')['petLevel'] == 5
        # galaxyGates: setup (all parts, lives, wave) and reward
        cc(o, 'galaxyGates', at('setup', 'alpha', at('lifes', 4), at('wave', 3)))
        G = o.s.gates.gate('alpha')
        assert G['ready'] and G['hp'] == 4 and G['wave'] == 2 and len(G['parts']) == GALAXY.GATES['alpha']['part']
        u0 = pr.d['pilot']['uridium']
        i = cc(o, 'galaxyGates', at('bookGGReward', 'alpha'))
        assert 'reward given' in o.sock.text(i), o.sock.text(i)[-300:]
        i = cc(o, 'galaxyGates', at('bookGGReward', 'none'))
        assert 'no gate' in o.sock.text(i)
        # EBL, CBS, unknown
        i = cc(o, 'addEternalBlacklightPoints', at('points', 100))
        assert 'no EBL run' in o.sock.text(i)
        i = cc(o, 'battleStation')                                  # O5: cbs.gm (no options: usage)
        assert 'battleStation: modules' in o.sock.text(i)
        # the console's build time entry sends its name in words (player report 2026-12-20: "unknown command battle station build time")
        c = o.s.cbs
        aid = sorted(CBSM.ASTEROIDS)[0]
        a = c.ast(aid)
        i = cc(o, 'battle station build time', at('minutes', 10))
        assert 'unknown command' not in o.sock.text(i) and 'no station is being built' in o.sock.text(i), o.sock.text(i)[-300:]
        now = time.time()
        a.update(state='building', build_sec=900, build_end=now + 120, owner='player')     # 13 of 15 minutes built
        c.near = aid
        i = cc(o, 'battle station build time', at('minutes', 10))
        assert 595 <= a['build_end'] - time.time() <= 600 and 1375 <= a['build_sec'] <= 1381, a      # 13 built + 10 left
        assert o.sock.last(i, 'BattleStationBuildingStateCommand')['secondsLeft'] >= 595 and 'finished in 10 minutes' in o.sock.text(i)
        i = cc(o, 'battle station build time', at('minutes', 'abc'))
        assert 'build time abc is not valid' in o.sock.text(i) and '0-%d' % CBSM.D['build_min'][1] in o.sock.text(i)
        i = cc(o, 'battle station build time', at('minutes', 999))
        assert 'is not valid' in o.sock.text(i) and a['build_end'] > time.time() + 500
        cc(o, 'battle station build time', at('minutes', 0))
        assert a['build_end'] == 0
        with c.lock:
            a.update(state='vacant', build_sec=0, build_end=0, owner=None)
        c.near = None
        i = cc(o, 'no_such')
        assert 'unknown command' in o.sock.text(0)
        assert ' error: ' not in o.sock.text(0), [t for t in o.sock.text(0).split('GM: ')[1:] if ' error: ' in t][:2]
        # kill me: the player's ship (death screen)
        i = cc(o, 'kill', at('me'))
        assert w.hero_dead and o.sock.last(i, 'KillScreenPostCommand') is not None
        # jump (last: the map changes)
        i = cc(o, 'jump', at('map', 1, at('x', 3000), at('y', 2000)))
        assert pr.d['position']['mapId'] == 1 and (pr.d['position']['x'], pr.d['position']['y']) == (3000, 2000)
        assert o.sock.last(i, 'JumpToServerCommand') is not None
        # coordinates as the minimap shows them (world units / 100; player report 2026-12-19: 200, 0 landed at "2/0")
        cc(o, 'jump', at('map', 1, at('x', 200), at('y', 0)))
        assert (pr.d['position']['x'], pr.d['position']['y']) == (20000, 0)
        # god mode stays on through map changes until it is switched off (player report 2026-12-19)
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        assert not o.w._invulnerable
        cc(o, 'god')
        cc(o, 'jump', at('map', 2))
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        assert pr.d['position']['mapId'] == 2 and o.w is not w and o.w._invulnerable
        cc(o, 'god')
        cc(o, 'jump', at('map', 1))
        o.req('ReadyRequest', readyTypeStr='', readyType=1)
        assert not o.w._invulnerable
        i = cc(o, 'jump', at('map', 987654))
        assert 'no map 987654' in o.sock.text(i)
        del u0
    finally:
        o.stop()
        update()
    print('GM console: ok')


# ------------------------------------------------------------------ panel settings
def settings():
    pr = new_profile('cfg', pet=True)
    pr.d['ammunition'][LCB] = 1000
    update(infinite_ammo=True)
    pr.use_ammo(LCB, 5)
    assert pr.ammo(LCB) == 1000
    update()
    pr.use_ammo(LCB, 5)
    assert pr.ammo(LCB) == 995
    m_id, (hab, foreign) = next((k, v) for k, v in H.LEVELS.items() if max(v) > 1)
    update(no_level_limit=True)
    assert H.level_required(m_id, 1) == 0 and H.level_required(m_id, 2) == 0
    update()
    assert max(H.level_required(m_id, f) for f in (1, 2, 3)) > 1
    update(cooldown=0.5)
    assert SET.duration(100) == 50 and SET.duration(1) == 1
    update(gate_energy=3.0)
    assert SET.amount('gate_energy', 10) == 30
    update()
    base = dict(GALAXY.weights())
    update(gate_part=2.0)
    two = dict(GALAXY.weights())
    assert two[GALAXY.CAT_PART] == 2 * base[GALAXY.CAT_PART] and all(two[c] == base[c] for c in base if c != GALAXY.CAT_PART)
    update(booster_duration=0.5)
    now = time.time()
    BOOSTER.add(pr, 'booster_dmg-b01', 1)
    assert abs(BOOSTER.left(pr, 'booster_dmg-b01', now) - BOOSTER.B['duration_sec'] * 0.5) < 5, BOOSTER.left(pr, 'booster_dmg-b01', now)
    update()
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.apply_stats()
    c1 = pr.d['ship']['cargoSpaceMax']
    update(cargo=2.0)
    m.apply_stats()
    c2 = pr.d['ship']['cargoSpaceMax']
    assert abs(c2 - 2 * c1) <= 1 and c1 > 0, (c1, c2)
    update()
    m.apply_stats()
    f1 = m.pet.fuel_per_min()
    update(pet_fuel=0.0)
    assert f1 > 0 and m.pet.fuel_per_min() == 0
    items = SA.ship_items(pr)
    if items:
        update()
        c1 = SA.cooldown(pr, items[0])
        update(skill_cooldown=0.5)
        assert abs(SA.cooldown(pr, items[0]) - c1 * 0.5) < 1e-6
    update()
    # the panel's schema: all the new settings are in a group, their defaults are valid
    keys = {s['key'] for s in SET.SCHEMA}
    assert {'infinite_ammo', 'radiation', 'gate_part', 'gate_energy', 'cargo', 'pet_fuel', 'cooldown', 'skill_cooldown', 'booster_duration',
            'no_level_limit', 'cinematic', 'gm_console', 'hints', 'kill_streak'} <= keys
    groups = {k for k, a in SET.GROUPS}
    assert all(s['group'] in groups for s in SET.SCHEMA)
    print('panel settings: ok')


# ------------------------------------------------------------------ cinematic camera
def cinematic():
    update()
    pr = new_profile('cin')
    w, sent = world(pr)
    later = []
    w.later = lambda sec, fn: later.append((sec, fn))
    w.cinematic(1234.6, 5678.2)
    assert [(n, f) for n, f in sent if n.startswith('CameraLock')] == [('CameraLockToCoordinatesCommand', {'x': 1234, 'y': 5678, 'duration': 1.0})]
    assert w.cinema and later and later[0][0] == 3.0
    later[0][1]()
    assert not w.cinema and sent[-1][0] == 'CameraLockToHeroCommand'
    del sent[:]
    later[0][1]()                                 # a second call sends nothing
    assert not sent
    # a map change releases the lock
    w.cinematic(10, 10)
    assert w.cleanup_msgs()[0][0] == 'CameraLockToHeroCommand' and not w.cinema
    # when the setting is off, dead or jumping: none
    del sent[:]
    update(cinematic=False)
    w.cinematic(10, 10)
    update()
    w.hero_dead = True
    w.cinematic(10, 10)
    w.hero_dead, w.jumping = False, True
    w.cinematic(10, 10)
    assert not sent and not w.cinema
    print('cinematic camera: ok')


# ------------------------------------------------------------------ hints
def hint_entries():
    update()
    assert IP.CLIENT_TYPES == set(range(40)) - {15}
    assert all(k in IP.CLIENT_TYPES for v in IP.LEVELS.values() for k in v)
    pr = new_profile('ip', level=1)
    ip = IP.Hints(pr, lambda s: None)
    msgs = ip.show(IP.FULL_CARGO)
    assert hints(msgs) == [IP.FULL_CARGO] and msgs[0][1]['addToList'] and rt(*msgs[0])
    assert ip.show(IP.FULL_CARGO) == [] and ip.show(15) == [] and ip.show(None) == []
    pr.d['hints_closed'] = [IP.ATTACK]
    assert ip.show(IP.ATTACK) == []
    update(hints=False)
    assert ip.show(IP.SELL_RESOURCE) == []
    update()
    assert hints(ip.show(IP.SELL_RESOURCE)) == [IP.SELL_RESOURCE]
    # level invitations: one at a time; a feature already used (CPU) is skipped
    assert hints(ip.level(2)) == [IP.THE_SHOP] and hints(ip.level(2)) == [IP.PREPARE_BATTLE] and ip.level(2) == []
    pr.d['items']['99999999'] = 'equipment_extra_cpu_ajp-01'
    got = []
    for _ in range(10):
        got += hints(ip.level(5))
    assert IP.EXTRA_CPU not in got and {IP.BOOST_YOUR_EQUIP, IP.GALAXY_GATE, IP.SECOND_CONFIGURATION, IP.AUCTION_HOUSE} <= set(got)
    assert IP.SKILL_TREE not in got                  # that of level 6
    # event notification: once per period
    specs = [('halloween', {'info': {'text': 'curcubitor'}}), ('x', {})]
    t = ip.event_tips(specs, lambda k: 111)
    assert t == [('NormalTipsCommand', {'messageKey': 'curcubitor_event_description'})] and rt(*t[0])
    assert ip.event_tips(specs, lambda k: 111) == [] and len(ip.event_tips(specs, lambda k: 222)) == 1
    # in the world: no ammunition left at all, first target selection
    pr2 = new_profile('ip2')
    shown = []
    pr2.hint = lambda k: shown.append(k) or []
    w, sent = world(pr2)
    pr2.d['ammunition'] = {}
    sub, msgs = w.ammo_out('laser', LCB, 1)
    assert sub is None and IP.GET_MORE_AMMO in shown
    with w.lock:
        w.spawn_npc_at('84', 1000, 1000)
        nid = max(w.npcs)
    w.select({'targetId': nid})
    assert IP.ATTACK in shown
    # in the session: connected at login, level up, first equipment, second ship, another company's map
    o = Session(new_profile('ip3', level=1))
    try:
        assert game.PROFILE.hint == o.s.hint.show
        i = o.mark()
        o.s.ach_event('level', value=2)
        assert hints(o.sock.msgs[i:]) == [IP.THE_SHOP]
        m = o.s.shop
        laser = next(k for k, it in m.catalog.items() if k.startswith('equipment_weapon_laser_') and m.buy_price(k, 1))
        assert IP.INSTALLING_NEW_EQUIPMENT in hints(m.buy(laser, 1))
        owned = {s['lootId'] for s in o.pr.d['ships'].values()}
        ship = next(k for k, it in m.catalog.items() if k.startswith('ship_') and '_design_' not in k and k not in owned and m.buy_price(k, 1)
                    and m.contents(k, 1))
        got = hints(m.buy(ship, 1))
        assert IP.CHANGING_SHIPS in got if len(o.pr.d['ships']) >= 2 else True, got
    finally:
        o.stop()
    pr4 = new_profile('ip4', map_id=1)
    pr4.d['pilot']['factionId'] = 2
    o = Session(pr4)
    try:
        assert IP.PVP_WARNING in hints(o.sock.msgs)
    finally:
        o.stop()
    print('hints: ok')


# ------------------------------------------------------------------ kill streak
def kill_streak():
    assert SET.DEFAULTS['kill_streak'] is False                    # off on a new install; turned on from the panel
    update()
    pr = new_profile('ks')
    w, sent = world(pr)
    t0 = 1000.0
    assert all(w.kill_streak(t0 - 500 + 2 * k) == [] for k in range(1, 8))
    update(kill_streak=True)
    out = {k: w.kill_streak(t0 + 2 * k) for k in range(1, 21)}
    hit = {k: v for k, v in out.items() if v}
    assert sorted(hit) == [3, 6, 10, 15, 20], sorted(hit)
    assert [rt(*m)['message'] for m in hit[3]] == ['0|n|KSMSG|epic_msg_killstreak_triplekill', '0|A|STM|epic_msg_killstreak_triplekill']
    assert 'unstoppable' in hit[6][0][1]['message'] and 'godlike' in hit[10][0][1]['message']
    assert 'likeaboss' in hit[15][0][1]['message'] and 'likeaboss' in hit[20][0][1]['message']
    # interval exceeded: start over
    assert w.kill_streak(t0 + 1000) == [] and w.streak[0] == 1
    assert w.kill_streak(t0 + 1005) == [] and w.kill_streak(t0 + 1010)
    update(kill_streak=False)
    assert all(w.kill_streak(t0 + 2000 + k) == [] for k in range(5))
    update()
    print('kill streak: ok')


# ------------------------------------------------------------------ live status
def live_status():
    update()
    o = Session(new_profile('cd'))
    try:
        d = CD.snapshot(game)
        assert d['connected'] and d['pilot']['name'] and d['position']['map'] == H.name(5) and d['ship']['max_hp'] > 0
        assert d['world']['alien'] >= 0 and 'safe' in d['world'] and isinstance(d['events'], list)
        path = os.path.join(TMP, 'live_status.json')
        CD.write(path, d)
        assert json.load(open(path, encoding='utf8'))['pilot'] == d['pilot'] and not os.path.exists(path + '.tmp')
    finally:
        o.stop()
    print('live status: ok')


# ------------------------------------------------------------------ panel tools
def panel_tools():
    sys.path.insert(0, os.path.join(SERVER, 'panel'))
    import saves as SAV
    root = tempfile.mkdtemp(prefix='do_o2_save_')
    k = SAV.Saves({}, root=os.path.join(root, 'slots'), trash=os.path.join(root, 'deleted'), legacy=os.path.join(root, 'none.json'))
    os.makedirs(k.dir('a'), exist_ok=True)
    pr = Profile(seed(), k.profile('a'))
    pr.d['tips_shown'] = [3]
    pr.d['hints_closed'] = [12]
    pr.d['logbook'] = [{'x': 1}]
    a0 = pr.ammo('ammunition_laser_ucb-100')
    pr.save(force=True)
    k.in_use = lambda slot: False
    # character editor (draft + save; the old Saves.edit / /api/saves/edit were not in the UI, removed)
    k.editor_apply('a', [{'operation': 'give', 'items': [['ammunition_laser_ucb-100', 250], ['ship_goliath', 1]]},
                         {'operation': 'reset', 'sections': ['hints', 'history']}])
    k.editor_commit('a')
    d = json.load(open(k.profile('a'), encoding='utf8'))
    assert d['ammunition']['ammunition_laser_ucb-100'] == a0 + 250
    assert any(s['lootId'] == 'ship_goliath' for s in d['ships'].values())
    assert 'tips_shown' not in d and 'hints_closed' not in d and d['logbook'] == []
    assert any(f.startswith('before_') for f in k.backup_files('a'))
    for bad in ({'operation': 'give', 'items': [['no_such', 1]]}, {'operation': 'reset', 'sections': ['no_such']}):
        try:
            k.editor_apply('a', [bad])
            raise AssertionError('should not have been accepted: %s' % bad)
        except SAV.SaveError:
            pass
    k.editor_discard('a')
    loots = {x[0]: x for x in k.editor_catalog()['items']}
    assert 'ship_goliath' in loots and 'equipment_weapon_laser_lf-4' in loots and not any(x.startswith(('_', 'shipId_')) for x in loots)
    print('panel tools: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    gm_console()
    settings()
    cinematic()
    hint_entries()
    kill_streak()
    live_status()
    panel_tools()
    print('OK: GM console, panel settings, cinematic camera, hints, kill streak, live status, panel tools')
    sys.stdout.flush()
    os._exit(0)
