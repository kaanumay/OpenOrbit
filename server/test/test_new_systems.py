"""Test of the new systems in this client (roadmap stage 9; no client, at session level):
- data: N.O.V.A. sections and abilities, Armory pools (the recorded reply) and season ships, QFC types and costs, Echo chests
  (boxes.json), token/key packages bought with uridium in the shop, Evocation Chip, U.P.S. N.O.V.A.;
- Omega AutoTactic: info (Premium, laser range), keeping the settings, the START/STOP notice; the selected aliens and boxes are kept
  independent of the map (not reset when the map changes, they go with each map's key, a removed one does not come back, an old record
  is carried over, the size limit, the maps with a selection first); the window and the autopilot do not change the view distance;
- N.O.V.A.: buying from the shop, the squad list, fitting at the station (an error outside), energy use and rest, ability effects (general,
  Galaxy Gate, P.E.T., double uridium, gate EP, Season Pass points), the upgrade and its cost, release, the squad limit, the energy in
  the gauge;
- Armory Unlock: window, a draw without tokens, Lucky Draw x10, the Mega Draw ship lock, the accumulated reward, the ship change rule,
  the reward pending at 1,200, the Nidhogg season, the token of the Season Pass daily mission;
- Quantum Fluid Core and Hyperforge: the QFC that comes as a reward (bound ship, first attribute), the list message, the fitting rules in
  the hangar (bound ship, one AX/DF each), its effect, upgrade (a new attribute at 5 and 10, the last at 12), recycling; the Echo chest and
  key of the Echoes boss;
- login bundle: the profile's N.O.V.A./QFC messages instead of the recorded ones.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_new_systems.py
"""
import json, math, os, random, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_new_systems_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import armory as AU           # noqa: E402
import nova as NV             # noqa: E402
import qfc as QF              # noqa: E402
import ship_module as GM       # noqa: E402
import autopilot as OP         # noqa: E402
import loot as LOOT          # noqa: E402
import season as SZN           # noqa: E402
import galaxy_gates as GT             # noqa: E402
import pet as PETM            # noqa: E402
import shop as SHP           # noqa: E402
import echoes as EC           # noqa: E402
import world                  # noqa: E402
from player_profile import Profile     # noqa: E402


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

    def legacy(self, i):
        return [f['message'] for n, f in self.msgs[i:] if n == 'LegacyModule']


def wait_for(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go (collect the sends)
            return True
        time.sleep(0.05)
    return False


def new_profile(name, level=25, pet=False):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=level, premium=True)
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    pr.d['pilot']['factionId'] = st['type']   # the pilot is of this base's company (E7: no service at an enemy base)
    pr.d['ores'] = []
    pr.sync_cargo()
    if pet:
        pr.d['pet'] = PETM.new_pet(pr)
    return pr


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

    def buy(self, loot, cat='extras', n=1):
        self.req('ShopItemBuyRequest', lootId=loot, category=cat, level='1', buyCategory=cat, amount=n, action='purchase', petName='')

    def captain(self, cmd, **f):
        self.req('CaptainActionRequest', command=cmd, captainId=f.get('captainId', 0), perkId=f.get('perkId', 0),
                 upgradeLevel=f.get('upgradeLevel', 0))

    def stop(self):
        if self.s.world:
            self.s.world.stop()


# ------------------------------------------------------------------ data
def data():
    D = NV.D
    assert set(D['sections']) == {'captain_captain-gen1-neo', 'captain_captain-gen2-eos', 'captain_captain-gen3-up', 'captain_captain-gen3-ups'}
    for b in D['sections'].values():
        assert all(k in NV.PERKS for k in b['skills']) and len(b['families']) == 3
    assert all(len(p['base']) == 6 and p['spending'] > 0 for p in NV.PERKS.values())
    assert all(k in NV.PERKS or k.startswith('gg_abg') for k in D['effects'])
    assert NV.value('general_honour', 1, 1) == 1.0 and NV.value('general_honour', 6, 5) == round(6.0 + 4 * 1.7, 2)
    A = AU.D
    assert abs(sum(r[3] for r in A['normal']['probability']) - 100) < 0.01 and len(A['mega']['probability']) == 34
    assert len(A['cumulative']) == 15 and A['cumulative'][-1][1] == 1200 and len(A['ships']) == 15
    ships, top = AU.rotation(AU.EPOCH + 1)
    assert len(set(ships)) == 3 and top == 'helios' and AU.rotation(AU.EPOCH + AU.PERIOD + 1)[1] == 'nidhogg'
    assert AU.fill('equipment_cannon_shield_mr-t06', 'venom', 'nidhogg') == 'equipment_cannon_shield_mr-c06'
    assert AU.fill('ammunition_slug_ths-a04', 'venom', 'nidhogg') == 'ammunition_slug_cos-a04'
    assert AU.fill('equipment_weapon_cannon_ul-{top}-{ship}', 'venom', 'nidhogg') == 'equipment_weapon_cannon_ul-nidhogg-venom'
    assert len(QF.TYPES) == 8 and all(len(v) == 11 and None not in v for v in QF.D['upgrade_cost'].values())
    assert QF.cost('equipment_core_ax-10', 4) == 9200 and QF.cost('equipment_core_ax-10', 12) is None
    for kind, code in (('GREEN_ECHO_BOX', 'BKEG'), ('BLUE_ECHO_BOX', 'BKEB'), ('PURPLE_ECHO_BOX', 'BKEP'), ('RED_ECHO_BOX', 'BKER')):
        b = LOOT.BOXES[kind]
        assert b['key'].startswith('resource_echo-key-') and all(r[0] in QF.TYPES for r in b['reward']) and not b['renew_sec']
        assert b['code'] == code                     # HUD counter (AssembleBootyKeysUpdate): the User window's key tooltip
    assert QF.echo_box(5) == 'GREEN_ECHO_BOX' and QF.echo_box(50) == 'RED_ECHO_BOX' and QF.echo_box(7) is None
    m = SHP.Shop(new_profile('data'), game.TEMPLATE.replies, lambda *a: None)
    assert m.payment['package_event-deal-armory-token'] == SHP.PRICE['package_event-deal-armory-token']['price']    # market balance
    assert m.payment['package_event-deal-dse-key-r-s'] == SHP.PRICE['package_event-deal-dse-key-r-s']['price']
    for loot in ('resource_collectable_evocation-chip', 'resource_collectable_calling-chip', 'captain_captain-gen3-ups'):
        assert loot in m.catalog, loot
    assert m.catalog['captain_captain-generic']['price'] == [100000.0]
    print('data: ok')


# ------------------------------------------------------------------ Omega AutoTactic
def autopilot():
    pr = new_profile('autopilot')
    o = Session(pr)
    try:
        i = o.mark()
        o.req('AutopilotInfoRequest')
        info = o.sock.last(i, 'AutopilotInfoCommand')
        assert info['result'] is True and info['remainingSeconds'] > 0 and info['autopilotInfos'] == ''
        assert info['laserRange'] == int(o.w.laser_range() * OP.D['range_ratio']) < o.w.laser_range()     # the bot fights within the range (PR #5)
        setting = '{"AttackAllNPCs":true,"Lasers":["ammunition_laser_lcb-10"],"Configuration":1}'
        o.req('AutopilotInfoSaveRequest', autopilotInfos=setting)
        assert o.sock.last(i, 'AutopilotInfoSaveCommand')['result'] is True and pr.d['autopilot']['setting'] == setting
        o.req('AutopilotInfoSaveRequest', autopilotInfos='{bozuk')
        assert o.sock.last(i, 'AutopilotInfoSaveCommand')['result'] is False and pr.d['autopilot']['setting'] == setting
        i = o.mark()
        o.req('AutopilotInfoRequest')
        sent = json.loads(o.sock.last(i, 'AutopilotInfoCommand')['autopilotInfos'])     # the settings are kept, the selection lists are added
        assert sent['AttackAllNPCs'] is True and sent['Lasers'] == ['ammunition_laser_lcb-10'] and sent['Configuration'] == 1
        assert sent[OP.NPC_LIST]['1'] == [] and sent[OP.BOX_LIST]['1'] == [] and '2' in sent[OP.BOX_LIST]
        o.req('AutopilotStatus', status=0)
        assert pr.d['autopilot']['state'] == OP.START
        pr.d['autopilot']['start'] -= 30
        o.req('AutopilotStatus', status=1)
        assert pr.d['autopilot']['state'] == OP.STOP and 'total_sec' not in pr.d['autopilot']     # SW1: unused bookkeeping removed
        # in single player everyone is Premium: even if the recorded account's premium is false (H72); the rule is not written to the profile, loading does not change
        # the file (the user's record was rewritten in tests when the game module loaded)
        pr.d['pilot']['premium'] = False
        i = o.mark()
        o.req('AutopilotInfoRequest')
        assert o.sock.last(i, 'AutopilotInfoCommand')['result'] is True and pr.ship_init()['premium'] is True
        pr.save(force=True)
        before = open(pr.path, 'rb').read()
        q = Profile(None, pr.path)                    # the path is the second positional argument (the first is the seed)
        assert q.d['pilot']['premium'] is False and not q.dirty and open(pr.path, 'rb').read() == before
    finally:
        o.stop()
    print('autopilot: ok')


# ------------------------------------------------------------------ N.O.V.A.
def nova():
    pr = new_profile('nova', pet=True)
    o = Session(pr)
    nv = o.s.new_.nova
    try:
        u0 = pr.d['pilot']['uridium']
        o.buy('captain_captain-generic')
        assert pr.d['pilot']['uridium'] == u0 - 95000 and len(nv.d['roster']) == 1        # 100.000 U, Premium -%5
        c = nv.d['roster'][0]
        assert c['section'] in ('captain_captain-gen1-neo', 'captain_captain-gen2-eos') and len(c['skills']) == 2
        assert len({y['type'] for y in c['skills']}) == 2 and all(1 <= y['base'] <= 6 and y['level'] == 1 for y in c['skills'])
        i = o.mark()
        o.captain('getRosterList')
        cl = o.sock.last(i, 'CaptainRosterListCommand')['captainList']
        assert len(cl) == 1 and cl[0]['captainTypeId'] == c['family'] and cl[0]['captainName'] == c['name'] and not cl[0]['isSelected']
        pk = cl[0]['perkList'][0]
        assert pk['perkTypeId'] == 'perk_' + c['skills'][0]['type'] and pk['levelMax'] == 5 and len(pk['upgradLevelList']) == 5
        # L -> L+1 cost at record L, the list from the current level (the client's collection rule; H66)
        assert pk['upgradLevelList'][0]['upgradeLevel'] == 1 and pk['upgradLevelList'][0]['costList'][0]['amount'] == 2000
        assert cl[0]['maxEnergy'] == NV.MAX_E
        o.captain('getResources')
        assert o.sock.last(i, 'CaptainGetResourcesBackCommand') == {'amount': 0, 'lootId': NV.CHIP}
        # fixed abilities: Code of Conduct (honor), Cluster Artillery (laser at the gate)
        c['skills'] = [{'id': c['id'] * 10 + 1, 'type': 'general_honour', 'base': 3, 'level': 1},
                           {'id': c['id'] * 10 + 2, 'type': 'gg_laser-damage', 'base': 6, 'level': 1}]
        # cannot be fitted outside the station
        with o.w.lock:
            o.w.hero = world.Mover(15000, 9000)
        i = o.mark()
        o.captain('updateActiveCaptain', captainId=c['id'])
        back = o.sock.last(i, 'CaptainUpdateActiveBackCommand')
        assert back['result'] is False and back['errorId']['enumBaseKey'] == SHP.BASEKEY['captain_error_not_near_spacestation']
        st = game.TEMPLATE.station(1)
        with o.w.lock:
            o.w.hero = world.Mover(st['posX'], st['posY'])
        o.captain('updateActiveCaptain', captainId=c['id'])
        assert o.sock.last(i, 'CaptainUpdateActiveBackCommand')['result'] is True and nv.d['active'] == c['id']
        en = o.sock.last(i, 'EnergyUpdateCommand')
        assert en['captainEnergyDrain'] == 15 + 20 and en['maxCaptainEnergy'] == NV.MAX_E
        mods = pr.mods()
        assert abs(mods.get('honor', 0) - 0.03) < 1e-9 and 'laser' not in NV.Nova.mods(nv, 1)
        assert abs(nv.mods(51).get('laser', 0) - 0.03) < 1e-9 and abs(nv.mods(55).get('laser', 0) - 0.03) < 1e-9
        assert pr.ship_init()['captainEnergy'] > 0 and pr.ship_init()['maxCaptainEnergy'] == NV.MAX_E
        # energy: spends while fitted, refills while resting, the abilities stop when it runs out
        c['t'] -= 100
        e0 = c['energy']
        nv.working()
        assert abs(e0 - c['energy'] - 35 * 100) < 5
        c['energy'] = 30.0
        assert nv.mods(1) == {} and pr.mods().get('honor', 0) == 0
        c['energy'] = float(NV.MAX_E)
        nv.resume()                                                       # new session: offline time is not spent
        c['t'] -= 1000
        nv.resume()
        nv.working()
        assert c['energy'] > NV.MAX_E - 100
        # P.E.T. ability
        p0 = o.s.pet.proto('range')
        c['skills'][1]['type'] = 'pet_range-up'
        assert abs(o.s.pet.proto('range') - p0 - NV.value('pet_range-up', 6, 1) / 100) < 1e-9
        c['skills'][1]['type'] = 'pet_fuel-consumption'
        assert o.s.pet.proto('fuel') < p0 + 1e-9 - 0.0                  # fuel decreases
        # double uridium (at the gate): chance 1
        c['skills'][1].update(type='gg_npc-uridium')
        pr.nova_mods = lambda: {'double_uridium': 1.0}
        lv0 = pr.d['pilot']['level']
        pr.d['pilot']['level'] = 6                  # in its own X-1 the reward decreases from level 7, none from 15 (E7)
        with o.w.lock:
            n = next(iter(o.w.npcs.values()))
            n.d = dict(n.d, reward=dict(n.d['reward'], uridium=7))
            u1 = pr.d['pilot']['uridium']
            o.w.hit_npc(n.id, 10 ** 11, 1)
        assert wait_for(lambda: pr.d['pilot']['uridium'] - u1 >= 14), pr.d['pilot']['uridium'] - u1
        pr.d['pilot']['level'] = max(lv0, pr.d['pilot']['level'])
        # gate EP and Season Pass points
        pr.nova_mods = lambda: {'gate_ep': 0.5, 'season_points': 0.2}
        ep0 = pr.d['pilot']['ep']
        o.s.gates.finish('alpha')
        x2 = 2 if CAL.is_active('gg_double_reward') else 1                       # Sunday: GG Double Rewards
        assert pr.d['pilot']['ep'] - ep0 == int(GT.GATES['alpha']['reward']['ep'] * x2 * 1.5)
        q = next(q for q, m in SZN.MISSIONS.items() if m['type'] == SZN.DAILY and not m['gold'])
        p0 = o.s.season.st.get('points', 0)
        t0 = pr.resource(AU.TOKEN)
        o.s.season.complete(q)
        assert o.s.season.st['points'] - p0 == int(round(SZN.points_of(q) * 1.2)) and pr.resource(AU.TOKEN) == t0 + 10
        pr.nova_mods = lambda: o.s.new_.mods(pr.d['position']['mapId'])
        # upgrade: not without a chip; with one uridium + chip
        y = c['skills'][0]
        i = o.mark()
        o.captain('upgradePerk', captainId=c['id'], perkId=y['id'], upgradeLevel=2)
        back = o.sock.last(i, 'CaptainUpgradPerkBackCommand')
        assert back['result'] is False and back['errorId']['enumBaseKey'] == SHP.BASEKEY['captain_hangar_error_not_enough_resources']
        pr.add_resource(NV.CHIP, 2000)
        u2 = pr.d['pilot']['uridium']
        for lv in (2, 3, 4, 5):
            o.captain('upgradePerk', captainId=c['id'], perkId=y['id'], upgradeLevel=lv)
            assert o.sock.last(i, 'CaptainUpgradPerkBackCommand')['level'] == lv
        assert y['level'] == 5 and u2 - pr.d['pilot']['uridium'] == 2000 + 2200 + 2420 + 2662
        assert pr.resource(NV.CHIP) == 2000 - 250 - 275 - 303 - 333
        assert [x['upgradeLevel'] for x in nv.perk_cmd(c, y)['upgradLevelList']] == [5]          # the list from the current level (H66)
        # when a target is chosen with "+" upgradeLevel = target + 1: the second ability 1 -> 4 in one request, the cost is the sum of three levels (H67)
        y2 = c['skills'][1]
        pr.add_resource(NV.CHIP, 250 + 275 + 303)
        u4 = pr.d['pilot']['uridium']
        o.captain('upgradePerk', captainId=c['id'], perkId=y2['id'], upgradeLevel=5)
        assert o.sock.last(i, 'CaptainUpgradPerkBackCommand')['level'] == 4 and y2['level'] == 4
        assert u4 - pr.d['pilot']['uridium'] == 2000 + 2200 + 2420 and pr.resource(NV.CHIP) == 2000 - 250 - 275 - 303 - 333
        o.captain('upgradePerk', captainId=c['id'], perkId=y['id'], upgradeLevel=6)
        assert o.sock.last(i, 'CaptainUpgradPerkBackCommand')['errorId']['enumBaseKey'] == SHP.BASEKEY['captain_hangar_error_perk_lvl_cap']
        # release: not while fitted; 50 chips when removed
        o.captain('dismissCaptain', captainId=c['id'])
        assert o.sock.last(i, 'CaptainDismissBackCommand')['result'] is False
        # UNEQUIP: the client sends the id of the fitted one (the same request as EQUIP), the same id in the reply (H65)
        o.captain('updateActiveCaptain', captainId=c['id'])
        back = o.sock.last(i, 'CaptainUpdateActiveBackCommand')
        assert back['result'] is True and back['captainId'] == c['id']
        assert nv.d['active'] == 0 and pr.ship_init()['maxCaptainEnergy'] == 0
        ch = pr.resource(NV.CHIP)
        o.captain('dismissCaptain', captainId=c['id'])
        assert o.sock.last(i, 'CaptainDismissBackCommand')['result'] is True and not nv.d['roster'] and pr.resource(NV.CHIP) == ch + 50
        # U.P.S. (the shop's extra item): Bonus Slayer + one from the Neo pool; the squad limit
        o.buy('captain_captain-gen3-ups')
        ups = nv.d['roster'][-1]
        assert ups['section'] == 'captain_captain-gen3-ups' and ups['skills'][0]['type'] == 'sp_mission-points-gp'
        assert NV.CALLING in nv.costs(ups, 2)
        # the purchase text "Recruited: N.O.V.A." is not in flashres: with CSTM (the client shows only flashres in STM; H64)
        assert ('LegacyModule', {'message': '0|A|CSTM|captain_received_s|-1'}) in nv.hire('captain_captain-gen1-neo')
        for _ in range(28):
            nv.new_captain('captain_captain-gen1-neo')
        u3 = pr.d['pilot']['uridium']
        msgs = nv.hire('captain_captain-generic')
        assert len(nv.d['roster']) == 30 and pr.d['pilot']['uridium'] == u3 + 10000
    finally:
        o.stop()
    print('N.O.V.A.: ok')


# ------------------------------------------------------------------ Armory Unlock
def armory():
    pr = new_profile('armory')
    o = Session(pr)
    a = o.s.new_.armory
    try:
        pr.add_resource(AU.TOKEN, -pr.resource(AU.TOKEN))      # the token of the daily "enter the game" mission that ends at login (the Season Pass wiki pool)
        i = o.mark()
        o.req('ArmoryUnlockInfoRequest')
        info = o.sock.last(i, 'ArmoryUnlockInfoCommand')
        assert len(info['specials']) == 3 and info['selectedGroup'] == 0 and info['canReset'] is True
        assert info['normal']['resourceLootId'] == AU.TOKEN and info['normal']['resourceAmount'] == 0
        assert len(info['normal']['probabilityModuleList']) == 52 and 0 < info['eventRemainSeconds'] <= AU.PERIOD
        # 1.1.115 note: every item in the window is in the pool (G3N-7900, LF-4 types were shown but never dropped); total 100%
        for sl in [info['normal']] + info['specials']:
            pool = {x['lootId'] for x in sl['probabilityModuleList']}
            assert all(x['lootId'] in pool for x in sl['showLootCommandList']), sl['group']
            assert abs(sum(x['probabilityPercentage'] for x in sl['probabilityModuleList']) - 100) < 0.01
        sp = info['specials'][0]
        assert sp['shipLootId'].startswith('ship_') and sp['resourceLootId'] == AU.MEGA
        assert any(x['lootId'].startswith('equipment_weapon_cannon_ul-') and x['lootId'].endswith(sp['shipLootId'][5:])
                   for x in sp['probabilityModuleList'])
        assert [g['group'] for g in info['claimInfoGroupCommands']] == [1, 2, 3]
        o.req('ArmoryUnlockDrawRequest', count=1, type=1)
        assert '0|A|STM|ttip_not_enough_resources' in o.sock.legacy(i)
        o.buy('package_event-deal-armory-token')
        assert pr.resource(AU.TOKEN) == 10
        ucb = pr.ammo('ammunition_laser_ucb-100')
        random.seed(3)
        i = o.mark()
        o.req('ArmoryUnlockDrawRequest', count=10, type=1)
        dr = o.sock.last(i, 'ArmoryUnlockDrawCommand')
        assert dr['count'] == 10 and dr['type'] == 1 and len(dr['rewardModuleList']) == 10 and pr.resource(AU.TOKEN) == 0
        assert a.d['lucky'] == 10 and o.sock.last(i, 'ArmoryUnlockInfoCommand')['normal']['resourceAmount'] == 0
        got = {}
        for r in dr['rewardModuleList']:
            got[r['lootId']] = got.get(r['lootId'], 0) + r['amount']
        if 'ammunition_laser_ucb-100' in got:
            assert pr.ammo('ammunition_laser_ucb-100') == ucb + got['ammunition_laser_ucb-100']
        # Mega Draw: cannot be drawn without the lock
        o.buy('package_event-deal-mega-armory-token-s')
        assert pr.resource(AU.MEGA) == 10
        i = o.mark()
        o.req('ArmoryUnlockDrawRequest', count=10, type=2)
        assert not o.sock.last(i, 'ArmoryUnlockDrawCommand') and pr.resource(AU.MEGA) == 10
        o.req('ArmoryUnlockSelectGroupRequest', group=2)
        info = o.sock.last(i, 'ArmoryUnlockInfoCommand')
        ship = info['specials'][1]['shipLootId'][5:]
        assert a.d['lock']['ship'] == ship and info['selectedGroup'] == 2 and info['canReset'] is False
        assert len(info['selectedClaimInfoGroupCommand']) == 15
        o.req('ArmoryUnlockDrawRequest', count=10, type=2)
        assert o.sock.last(i, 'ArmoryUnlockDrawCommand')['type'] == 2 and a.d['lock']['spin'] == 10 and pr.resource(AU.MEGA) == 0
        sel = o.sock.last(i, 'ArmoryUnlockInfoCommand')['selectedClaimInfoGroupCommand']
        assert sel[0]['currentProgress'] == 10 and not sel[0]['canClaim']
        o.req('ArmoryUnlockClaimRequest', index=1)
        assert o.sock.last(i, 'ArmoryUnlockClaimCommand')['claimed'] is False
        a.d['lock']['spin'] = 30
        i = o.mark()
        o.req('ArmoryUnlockClaimRequest', index=1)
        assert o.sock.last(i, 'ArmoryUnlockClaimCommand') == {'claimed': True, 'index': 1} and 1 in a.d['lock']['claimed']
        top = a.d['lock']['top']
        assert list(pr.d['items'].values()).count('equipment_weapon_cannon_r-%s' % top) == 1      # particle cannon to the inventory (Stage 9b)
        o.req('ArmoryUnlockClaimRequest', index=1)
        assert o.sock.last(i, 'ArmoryUnlockClaimCommand')['claimed'] is False
        # the ship does not change (rewards not claimed); no draw with the reward pending at 1,200
        o.req('ArmoryUnlockSelectGroupRequest', group=1)
        assert a.d['lock']['ship'] == ship and '0|A|STM|armoryunlock_draw_prompt' in o.sock.legacy(i)
        a.d['lock']['spin'] = 1200
        pr.add_resource(AU.MEGA, 1)
        i = o.mark()
        o.req('ArmoryUnlockDrawRequest', count=1, type=2)
        assert not o.sock.last(i, 'ArmoryUnlockDrawCommand') and pr.resource(AU.MEGA) == 1
        for row in AU.D['cumulative'][1:]:
            o.req('ArmoryUnlockClaimRequest', index=row[0])
        assert a.all_claimed() and 'equipment_weapon_cannon_ul-%s-%s' % (top, ship) in pr.d['items'].values()
        assert pr.resource(AU.MEGA) == 1 + 10 + 10 + 20 * 4 + 30 * 2
        o.req('ArmoryUnlockSelectGroupRequest', group=3)
        info = o.sock.last(i, 'ArmoryUnlockInfoCommand')
        assert a.d['lock']['spin'] == 0 and a.d['lock']['ship'] == info['specials'][2]['shipLootId'][5:]
        # when the season ends the locked ship stays in the list
        later = time.time() + 7 * AU.PERIOD
        g = a.groups(later)
        assert (a.d['lock']['ship'], a.d['lock']['top']) in g and len(g) == 3
    finally:
        o.stop()
    print('Armory Unlock: ok')


# ------------------------------------------------------------------ Quantum Fluid Core and Hyperforge
def qfc():
    pr = new_profile('qfc')
    other = pr.add_ship('ship_vengeance')
    o = Session(pr)
    q = o.s.new_.qfc
    m = o.s.shop
    try:
        here = pr.ship()['lootId']
        random.seed(5)
        i = o.mark()
        msgs = m.reward('equipment_core_ax-40', 1)
        iid = next(int(k) for k, l in pr.d['items'].items() if l == 'equipment_core_ax-40')
        rec = pr.d['qfc'][str(iid)]
        assert rec['ship'] in (here, 'ship_vengeance') and rec['level'] == 1 and len(rec['attributes']) == 1
        a0, v0 = rec['attributes'][0]
        assert a0 in QF.D['initial_attributes']['ax'] and 10 <= v0 <= 20
        assert iid not in pr.equipped_ids()                                     # the reward is not fitted
        names = [n for n, f in msgs]
        assert 'QuantumFluidCoreDataListCommand' in names and 'InventoryItemUpdatedCommand' in names
        rec['ship'] = here
        data = q.data(iid)
        assert data['quality'] == 4 and data['lv'] == 1 and data['maxLv'] == 12 and data['spendPrice'] == 2190 and data['unlock'] == 1
        assert data['equipAttributes'][0]['AttributeValue'] == int(round(v0 * 100)) and data['shipIds'] == [here]
        assert data['sellPrice'] == 4000 and data['useLootId'] == QF.LUMI
        # hangar tooltip: attribute and bound ship (user report 2026-10-25: "Type:" was blank); not sold, the recycling text
        hi = m.hangar_item(iid, 'equipment_core_ax-40', 1)
        assert hi['modifiers'] == '%s,%s' % (a0.upper(), format(v0, '.2f').rstrip('0').rstrip('.')) and hi['ships'] == GM.ship_ids([here]), hi
        i = o.mark()
        o.req('HangarShipSellItemRequest', itemList=[{'itemId': iid, 'quantity': 1}])
        sold = o.sock.last(i, 'HangarShipSellItemCommand')
        assert sold['resultId'] == 0 and 'Hyperforge' in sold['errorMessage']['stringBasekey'] and str(iid) in pr.d['items']
        # a QFC with no record (came by old routes): a record is given at login
        bare = pr.new_item('equipment_core_df-40')
        assert q.heal() == [bare] and pr.d['qfc'][str(bare)]['ship'] in (here, 'ship_vengeance') and not q.heal()
        with pr.lock:
            del pr.d['items'][str(bare)]
            del pr.d['qfc'][str(bare)]
        # hangar: fitted to the bound ship; not to another ship; a second AX is not fitted, DF is
        hid = pr.ship()['hangarId']
        mv = lambda ids, hangar: o.req('HangarShipMoveItemsRequest', items=[float(x) for x in ids], source='inventory', hangarId=hangar,
                                       destination='ship', droneId=0, index=0, configId=1, slotSet='')
        base = pr.mods()
        mv([iid], pr.ship(other)['hangarId'])
        assert iid not in pr.config(1, other).get('QuantumFluidCore', [])
        i = o.mark()
        mv([iid], hid)
        assert pr.config(1).get('QuantumFluidCore') == [iid]
        eq = o.sock.last(i, 'HangarShipEquipmentCommand')
        assert iid in eq['shipConfigs'][0]['QuantumFluidCore']
        key = QF.KEYS[a0][0]
        assert abs(pr.mods().get(key, 0) - base.get(key, 0) - v0 / 100) < 1e-6
        ax2 = q.create('equipment_core_ax-10', ship=here)
        df = q.create('equipment_core_df-20', ship=here)
        mv([ax2], hid)
        assert ax2 not in pr.config(1)['QuantumFluidCore']
        mv([df], hid)
        assert pr.config(1)['QuantumFluidCore'] == [iid, df] and QF.slots(here) == 2
        # Hyperforge: not without Luminaflux
        i = o.mark()
        o.req('QuantumFluidCoreRequest', ItemId=iid, type=1)
        assert rec['level'] == 1 and '0|A|STM|ttip_not_enough_resources' in o.sock.legacy(i)
        pr.add_resource(QF.LUMI, 10 ** 6)
        lum = pr.resource(QF.LUMI)
        for lv in range(2, 13):
            o.req('QuantumFluidCoreRequest', ItemId=iid, type=1)
            assert rec['level'] == lv
            if lv == 5:
                assert len(rec['attributes']) == 2 and rec['attributes'][1][0] != a0
            if lv == 10:
                assert len(rec['attributes']) == 3 and len({x[0] for x in rec['attributes']}) == 3
        assert lum - pr.resource(QF.LUMI) == sum(QF.D['upgrade_cost']['4'])
        assert rec['attributes'][0][1] > v0 and rec['attributes'][0][1] <= 40
        assert any(x.startswith('0|A|STM|log_message_core_forge_finished|%NAME%|QFC-AX40|%LEVEL%|12') for x in o.sock.legacy(i))
        lst = o.sock.last(i, 'QuantumFluidCoreDataListCommand')['allModules']
        row = next(x for x in lst if x['itemId'] == iid)
        assert row['lv'] == 12 and row['spendPrice'] == 0 and row['unlock'] == 0 and len(row['equipAttributes']) == 3
        i = o.mark()
        o.req('QuantumFluidCoreRequest', ItemId=iid, type=1)
        assert rec['level'] == 12 and '0|A|STM|msg_reroll_error_item' in o.sock.legacy(i)
        # recycling: not while fitted; Luminaflux when not fitted
        o.req('QuantumFluidCoreRequest', ItemId=iid, type=2)
        assert str(iid) in pr.d['items']
        lum = pr.resource(QF.LUMI)
        i = o.mark()
        o.req('QuantumFluidCoreRequest', ItemId=ax2, type=2)
        assert str(ax2) not in pr.d['items'] and str(ax2) not in pr.d['qfc'] and pr.resource(QF.LUMI) == lum + 450
        assert o.sock.last(i, 'InventoryItemRemovedCommand') == {'itemId': ax2}
        assert '0|A|STM|log_message_core_recycle_finished|%NAME%|QFC-AX10|%COUNT%|450' in o.sock.legacy(i)
        # Echoes boss: the Echo chest; not opened without a key, with the key a QFC
        e = o.s.pve.echoes
        e.world = o.w
        with o.w.lock:
            o.w.gate = types.SimpleNamespace(phase='fight', npcs=set(), keep=set())
            e.level = {'no': 25, 'type': 'boss', 'start': time.time() - 90}
            e.win(time.time())
            h, b = next((h, b) for h, b in o.w.boxes.items() if b['tip'] == 'BLUE_ECHO_BOX')
            assert b.get('keyed')
            pr.add_resource('resource_echo-key-blue', -pr.resource('resource_echo-key-blue'))     # the first pass reward of level 25
            i = o.mark()
            assert o.w.open_booty(h, b) is False
        assert '0|A|STM|msg_loot_failed_no_echo-key-blue' in o.sock.legacy(i)
        pr.add_resource('resource_echo-key-blue', 1)
        n0 = len(pr.d['qfc'])
        with o.w.lock:
            assert o.w.open_booty(h, b) is True and len(pr.d['qfc']) == n0      # opening started (booty.OPEN_SEC)
            o.w.hero = world.Mover(b['x'], b['y'])
            o.w.opening['end_time'] = 0
            o.w.booty_tick(time.time())
        assert len(pr.d['qfc']) == n0 + 1 and pr.resource('resource_echo-key-blue') == 0 and h not in o.w.boxes
        new = max(int(k) for k in pr.d['qfc'])
        assert pr.d['items'][str(new)] in ('equipment_core_ax-20', 'equipment_core_df-20', 'equipment_core_ax-30', 'equipment_core_df-30')
    finally:
        o.stop()
    print('QFC and Hyperforge: ok')


# ------------------------------------------------------------------ Omega AutoTactic: selections independent of the map
NPC = lambda name, nid=84: {'Name': name, 'NpcID': nid, 'NpcType': 'ship_%d' % nid}
STREUNER, LORDAKIA, MORDON = '-=[ Streuner ]=-', '-=[ Lordakia ]=-', '-=[ Mordon ]=-'
NAMES = {'1': {STREUNER}, '2': {STREUNER, LORDAKIA}, '3': {LORDAKIA, MORDON}}


def settings_json(mid, npcs, boxes, base=None):
    d = dict(base or {'AttackSelectedNPCs': True, 'CollectSelectedBoxes': True, 'Lasers': ['ammunition_laser_lcb-10']})
    d[OP.NPC_LIST], d[OP.BOX_LIST] = {mid: npcs}, {mid: boxes}
    return json.dumps(d)


def autopilot_selection():
    pr = types.SimpleNamespace(lock=threading.Lock(), d={}, dirty=False)
    op = OP.Autopilot(pr, log=lambda *a: None)
    where = {'cur': '1'}
    op.maps = lambda: (where['cur'], {k: set(v) for k, v in NAMES.items()})

    def info(cur):
        where['cur'] = cur
        return json.loads(op.handle('AutopilotInfoRequest', {})[0][1]['autopilotInfos'])

    def save(text):
        assert op.handle('AutopilotInfoSaveRequest', {'autopilotInfos': text}) == [('AutopilotInfoSaveCommand', {'result': True})]

    names = lambda d, mid: [e['Name'] for e in d[OP.NPC_LIST][mid]]
    assert op.handle('AutopilotInfoRequest', {})[0][1]['autopilotInfos'] == ''        # no settings at all: the client's default
    # the client's first record (only the current map in the dictionary): the selection is stored independent of the map
    save(settings_json('1', [NPC(STREUNER)], ['box_BONUS_BOX', 'box_FROM_SHIP']))
    assert [e['Name'] for e in pr.d['autopilot']['choice']['npc']] == [STREUNER]
    # window on another map: its key is there (the client does not delete the dictionary), the boxes are the same, and the aliens that come out there from the aliens
    d = info('3')
    assert list(d[OP.NPC_LIST])[0] == '3' and names(d, '3') == [] and d[OP.BOX_LIST]['3'] == ['box_BONUS_BOX', 'box_FROM_SHIP']
    assert names(d, '1') == [STREUNER] and names(d, '2') == [STREUNER] and d['AttackSelectedNPCs'] is True
    assert set(d[OP.BOX_LIST]) == set(d[OP.NPC_LIST]) == {'1', '2', '3'}
    # Mordon is selected in 3, Bonus Box is dropped (the client changes only 3's list, the others come back as sent)
    d[OP.NPC_LIST]['3'] = [NPC(MORDON, 73)]
    d[OP.BOX_LIST]['3'] = ['box_FROM_SHIP']
    save(json.dumps(d))
    s = pr.d['autopilot']['choice']
    assert [e['Name'] for e in s['npc']] == [STREUNER, MORDON] and s['box'] == ['box_FROM_SHIP']
    # second record without reopening the window: the other keys are still old (with Bonus Box); the removed one does not come back
    d[OP.BOX_LIST]['3'] = ['box_FROM_SHIP', 'box_CANDY_CARGO']
    save(json.dumps(d))
    assert s['box'] == ['box_FROM_SHIP', 'box_CANDY_CARGO']
    # return to 1: the selections stay; Mordon is not in 1's table, it is in 3's list because it was selected in 3
    d = info('1')
    assert names(d, '1') == [STREUNER] and names(d, '3') == [MORDON] and d[OP.BOX_LIST]['1'] == ['box_FROM_SHIP', 'box_CANDY_CARGO']
    # an alien selected on a map where it is not in the table (event, summoned) stays on that map
    d[OP.NPC_LIST]['1'] = [NPC(STREUNER), NPC('-=[ Curcubitor ]=-', 1000)]
    save(json.dumps(d))
    assert names(info('1'), '1') == [STREUNER, '-=[ Curcubitor ]=-'] and names(info('2'), '2') == [STREUNER]
    # one removed on a map is dropped everywhere
    d = info('2')
    d[OP.NPC_LIST]['2'] = []
    save(json.dumps(d))
    d = info('1')
    assert names(d, '1') == ['-=[ Curcubitor ]=-'] and STREUNER not in [e['Name'] for e in s['npc']]
    # invalid JSON: settings and selection do not change
    before = (pr.d['autopilot']['setting'], json.dumps(s))
    assert op.handle('AutopilotInfoSaveRequest', {'autopilotInfos': '{bozuk'})[0][1]['result'] is False
    assert (pr.d['autopilot']['setting'], json.dumps(s)) == before
    # old record (before 2026-10-18: lists per map): the union becomes the selection
    pr2 = types.SimpleNamespace(lock=threading.Lock(), d={'autopilot': {'setting': json.dumps({
        OP.NPC_LIST: {'5': [NPC(STREUNER)], '6': [NPC(LORDAKIA, 71)]}, OP.BOX_LIST: {'6': ['box_BONUS_BOX']}})}}, dirty=False)
    op2 = OP.Autopilot(pr2, log=lambda *a: None)
    op2.maps = lambda: ('1', {k: set(v) for k, v in NAMES.items()})
    d = json.loads(op2.handle('AutopilotInfoRequest', {})[0][1]['autopilotInfos'])
    assert [e['Name'] for e in d[OP.NPC_LIST]['5']] == [STREUNER] and [e['Name'] for e in d[OP.NPC_LIST]['6']] == [LORDAKIA]
    assert [e['Name'] for e in d[OP.NPC_LIST]['2']] == [STREUNER, LORDAKIA] and d[OP.BOX_LIST]['1'] == ['box_BONUS_BOX']
    # size limit (autopilot settings are re-resolved at every read): the current map always, then the ones with a selection (Curcubitor in 1,
    # Mordon in 3), the others up to the limit
    many = {str(k): {'-=[ Alien %d ]=-' % j for j in range(10)} for k in range(1, 200)}
    op.maps = lambda: ('150', many)
    d = info('150')
    save(settings_json('150', [NPC('-=[ Alien %d ]=-' % j, j) for j in range(10)], ['box_BONUS_BOX']))
    text = op.handle('AutopilotInfoRequest', {})[0][1]['autopilotInfos']
    d = json.loads(text)
    assert len(text) <= OP.LIMIT and len(d[OP.NPC_LIST]['150']) == 10 and 3 < len(d[OP.NPC_LIST]) < 199
    assert list(d[OP.NPC_LIST])[:3] == ['150', '1', '3'] and '-=[ Curcubitor ]=-' in names(d, '1')
    assert set(d[OP.NPC_LIST]) == set(d[OP.BOX_LIST])
    print('Omega AutoTactic selections: ok')


def autopilot_map():
    pr = new_profile('autopilot_map')
    o = Session(pr)
    try:
        w = o.w
        cur, maps = w.omega_maps()
        assert cur == '1' and STREUNER in maps['1'] and LORDAKIA in maps['2'] and MORDON in maps['3']
        # info with the current map's key
        o.req('AutopilotInfoSaveRequest', autopilotInfos=settings_json('1', [NPC(STREUNER)], ['box_BONUS_BOX']))
        i = o.mark()
        o.req('AutopilotInfoRequest')
        d = json.loads(o.sock.last(i, 'AutopilotInfoCommand')['autopilotInfos'])
        assert list(d[OP.NPC_LIST])[0] == '1' and [e['Name'] for e in d[OP.NPC_LIST]['2']] == [STREUNER]
        # the window and autopilot do not change the view distance (the version that reported the whole map froze the menu; removed)
        with w.lock:
            hx, hy = w.hero_pos(time.time())          # far outside the view (they cannot come in while the loop runs)
            far = {n.id for n in w.npcs.values() if n.alive and min(math.hypot(x - hx, y - hy) for x, y in
                                                                    (n.mover.pos(time.time()), (n.mover.x1, n.mover.y1))) > 5000}
            box_far = {h for h, b in w.boxes.items() if math.hypot(b['x'] - hx, b['y'] - hy) > 3000}
        assert far and box_far
        o.req('AutopilotStatus', status=0)
        with w.lock:
            w.view_tick(time.time())
        assert not far & {f['userId'] for f in o.sock.all(i, 'ShipCreateCommand')}
        assert not box_far & {f['hash'] for f in o.sock.all(i, 'AddBoxCommand')}
        o.req('AutopilotStatus', status=1)
    finally:
        o.stop()
    print('Omega AutoTactic in a session: ok')


# ------------------------------------------------------------------ login bundle
def login():
    pr = new_profile('entry')
    pr.d['nova'] = {'roster': [], 'active': 0, 'next': 1}
    o0 = Session(pr)
    o0.s.new_.nova.new_captain('captain_captain-gen2-eos')
    o0.s.new_.qfc.create('equipment_core_df-10')
    o0.stop()
    o = Session(pr)
    try:
        cl = o.sock.last(0, 'CaptainRosterListCommand')
        assert cl and len(cl['captainList']) == 1 and cl['captainList'][0]['captainTypeId'].startswith('family_eos_')
        assert o.sock.last(0, 'EnergyUpdateCommand') == {'maxCaptainEnergy': 0, 'captainEnergyDrain': 0, 'currentCaptainEnergy': 0}
        ql = o.sock.last(0, 'QuantumFluidCoreDataListCommand')
        assert ql and len(ql['allModules']) == 1 and ql['allModules'][0]['lootId'] == 'equipment_core_df-10'
        o.req('AutopilotStatus', status=1)
    finally:
        o.stop()
    print('login bundle: ok')


def main():
    data()
    autopilot()
    autopilot_selection()
    autopilot_map()
    nova()
    armory()
    qfc()
    login()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
