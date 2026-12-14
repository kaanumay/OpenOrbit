"""Particle weapons, Synthesis and Singularity Drive test (roadmap Phase 9b; no client, session level):
- data: cannons, breakers, slugs, drives, lenses, GSP, attribute ranges, Synthesis recipes; shop and CPU additions;
- items: extra attributes (count and range by quality), hangar hint fields, moving from the storage to the inventory, an item received as a reward;
- hangar: cannon slots (one of each kind), breaker, drive and lens slots (the client's ship data);
- flight: firing with a slug (CannonAttackCommand, AttackHitCommand CANNON), cooldown, range and safe zone, Helios splash, Nidhogg
  corrosion and weakness, Indra chain, Midas hold (moves no more, still fires; immunity), automatic firing with RG-SL; drives (GSP use, set multiplier, area, visuals, AGS-X);
- Restabilize: cannons/breakers in the list, renewal with OptiGrad Chip, going back to the old one, recycling (UL included); the sub-attributes of a drive/lens
  (unlocking with level, locked renewal, costs), effects on the ship;
- Synthesis: list, inventory, Intensify (refund of an upgraded input), UL ship cannon, Star Up, drive;
- login batch: the Synthesis and LockAttributeItem lists.
Every frame sent is decoded with protocol.py. The real profile is not used.

Usage: python -I test_particle.py
"""
import math, os, random, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_particle_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import particle as PC         # noqa: E402
import synthesis as SY        # noqa: E402
import ship_module as GM       # noqa: E402
import shop as SHP           # noqa: E402
import combat_items as CIT       # noqa: E402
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
            world.sync()                 # let the messages of the running loop step go out (send collection)
            return True
        time.sleep(0.05)
    return False


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, premium=True)
    st = game.TEMPLATE.station(1)
    pr.d['position'].update(mapId=1, x=st['posX'], y=st['posY'])
    pr.d['ores'] = []
    pr.sync_cargo()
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
        if self.s.world:
            self.s.world.in_station = lambda now=None: True   # S4: equipment changes only at a station (shop.STATION_ONLY); the ship stays in space

    def req(self, name, **f):
        self.s.on_packet(name, 0, f, None)

    @property
    def w(self):
        return self.s.world

    def mark(self):
        return len(self.sock.msgs)

    def equip(self, ids):
        self.req('HangarShipMoveItemsRequest', items=[float(x) for x in ids], source='inventory', hangarId=self.pr.ship()['hangarId'],
                 destination='ship', droneId=0, index=0, configId=1, slotSet='')

    def stop(self):
        if self.s.world:
            self.s.world.stop()


# ------------------------------------------------------------------ data
def data():
    D = PC.D
    assert len(PC.CANNONS) == 88 and len(PC.SHIELDS) == 24 and len(PC.SLUGS) == 16 and len(PC.GSP) == 4
    assert PC.CANNONS['equipment_weapon_cannon_ul-nidhogg-venom'] == {'type': 'nidhogg', 'element': 'corrosive', 'cannonType': 1, 'quality': 'ul',
                                                                       'order': 6, 'base': 32406, 'extra': 4, 'ship': 'ship_venom'}
    assert PC.SHIELDS['equipment_cannon_shield_mr-e06']['defense'] == 160 and PC.SLUGS['ammunition_slug_els-a04']['multiplier'] == 4
    assert PC.DRIVES['equipment_weapon_drive_igd-p']['damage'] == 150 and PC.GSP['ammunition_spool_gsp-300'] == 4
    assert PC.CANNONS['equipment_weapon_cannon_ul-midas']['immobilize'] == {'chance': 0.4, 'pve_sec': 5, 'pvp_sec': 3, 'immunity_sec': 25}
    assert PC.CANNONS['equipment_weapon_cannon_ep-midas']['cannonType'] == 3 and PC.CANNONS['equipment_weapon_cannon_ep-midas']['base'] == 13944
    assert PC.CANNONS['equipment_weapon_cannon_r-midas']['immobilize']['chance'] == 0
    assert PC.SHIELDS['equipment_cannon_shield_mr-a06'] == {'element': 'aurum', 'order': 5, 'defense': 1280, 'extra': 4, 'immobilize_resist': 0.025}
    assert PC.SLUGS['ammunition_slug_aus-a04'] == {'element': 'aurum', 'multiplier': 4}
    assert PC.slots('ship_liberator', 'cannon') == 4 and PC.slots('ship_liberator', 'cannonShield') == 6      # client 1.1.120: a 4th cannon
    assert PC.slots('ship_liberator', 'drive') == 3 and PC.slots('ship_liberator', 'lens') == 5
    for e, pool in D['attributes']['top'].items():
        assert len(pool) == 8 and all(len(r) == 7 and r[0][0] <= r[-1][0] for r in pool.values())
    rs = D['synthesis']['recipes']
    assert SY.RECIPES[('equipment_weapon_cannon_ep-helios', 0)]['input'] == 'equipment_weapon_cannon_r-helios'
    assert SY.RECIPES[('equipment_weapon_cannon_ul-helios-cyborg', 0)]['charge'] == {'currency_uridium': 10000,
                                                                                   'resource_collectable_energy-helios-cyborg': 1}
    assert SY.RECIPES[('equipment_weapon_cannon_ul-indra-venom', 3)]['input_star'] == 2
    r = SY.RECIPES[('equipment_weapon_cannon_ul-indra-venom', 0)]                  # O6: 4 LEG-Indra + Energy-Indra (the client's text)
    assert r['input'] == 'equipment_weapon_cannon_leg-indra' and r['count'] == 4 and r['charge']['resource_collectable_energy-indra-venom'] == 1
    r = SY.RECIPES[('equipment_weapon_cannon_ul-midas-venom', 0)]                  # Midas: 4 LEG-Midas + Energy Midas (Intensify, Dec 2026)
    assert r['table'] == 'table_4' and r['input'] == 'equipment_weapon_cannon_leg-midas' and r['charge']['resource_collectable_energy-midas-venom'] == 1
    assert SY.RECIPES[('equipment_weapon_cannon_ep-midas', 0)]['input'] == 'equipment_weapon_cannon_r-midas'
    assert SY.RECIPES[('equipment_lens_gl-omega', 0)]['table'] == 'drive_2' and len(rs) == 375
    ES = SHP.ITEMS
    assert ES['combat_items']['on_off']['equipment_extra_cpu_rg-sl'] == 'auto_cannon' and ES['extras']['equipment_extra_cpu_ags-x']['auto_drive']
    m = SHP.Shop(new_profile('data'), game.TEMPLATE.replies, lambda *a: None)
    for loot in ('resource_collectable_energy-helios-cyborg', 'resource_collectable_optigrad-chip', 'ammunition_spool_gsp-300',
                 'ammunition_slug_ths-a04', 'resource_beacon-crystal'):
        assert loot in m.catalog and SHP.Shop.contents(loot, 1), loot
    print('data: ok')


# ------------------------------------------------------------------ items and hangar
def items():
    pr = new_profile('item')
    pr.add_resource('equipment_weapon_cannon_r-helios', 2)                        # in the storage before Phase 9b
    pr.add_resource('equipment_weapon_drive_igd-l01', 1)
    o = Session(pr)
    try:
        assert pr.resource('equipment_weapon_cannon_r-helios') == 0
        moved = [int(i) for i, l in pr.d['items'].items() if l == 'equipment_weapon_cannon_r-helios']
        assert len(moved) == 2 and all(len(PC.state(pr, i)['attribute']) == 2 for i in moved)
        random.seed(2)
        ul = PC.create(pr, 'equipment_weapon_cannon_ul-helios-cyborg')
        st = PC.state(pr, ul)
        pool = PC.D['attributes']['top']['thermal']
        assert len(st['attribute']) == 4 and len({a for a, v in st['attribute']}) == 4 and st['right'] == 5
        assert all(pool[a][6][0] <= v <= pool[a][6][1] for a, v in st['attribute'])
        it = o.s.shop.hangar_item(ul, 'equipment_weapon_cannon_ul-helios-cyborg', 1)
        assert it['extAttributes'][0] == {'_': 'TupleTwoModule', 'param0': 'baseDamage', 'param1': '0'}
        # the hangar inventory separates by class: the client's class (H68; before, the generic ItemType did not show in the inventory)
        assert it['lootType'] == 'net.bigpoint.darkorbit.asset.weapon.CannonType'
        assert [SHP.loot_type(l).split('.')[-1] for l in ('equipment_weapon_drive_igd-l01', 'equipment_lens_gl-chron',
                'equipment_cannon_shield_mr-t04', 'equipment_core_ax-20', 'equipment_shipupgrade_dmg-x1')] == [
            'DriveType', 'LensType', 'CannonShieldType', 'QuantumFluidCoreType', 'ShipUpgradeType']
        assert it['ships'] == str(GM.ITEMS['ship_cyborg']['uid']) and it['modifiers']   # the hint finds the ship by its id (ReturnShips).count(';') == 3 and it['modifiers'].split(';')[0].split(',')[0].lower() in pool and it['modifiers'].split(';')[0].split(',')[0].isupper()
        # an item received as a reward: into the inventory, with its attributes (the rewards of Armory, Trinity)
        got = o.s.shop.reward('equipment_cannon_shield_mr-t04', 1)
        sh = max(int(k) for k, l in pr.d['items'].items() if l == 'equipment_cannon_shield_mr-t04')
        assert len(PC.state(pr, sh)['attribute']) == 3 and sh not in pr.equipped_ids()
        assert 'UnstableModulesListCommand' in [n for n, f in got] and 'InventoryItemUpdatedCommand' in [n for n, f in got]
        # hangar: one cannon of each kind; breakers; drives as many as the ship has
        nid = PC.create(pr, 'equipment_weapon_cannon_c-nidhogg')
        o.equip([moved[0]])
        o.equip([moved[1]])
        o.equip([nid, sh])
        cfg = pr.config(1)
        assert cfg['cannon'] == [moved[0], nid] and cfg['cannonShield'] == [sh]
        drives = [PC.create(pr, 'equipment_weapon_drive_igd-l02') for _ in range(4)]
        i = o.mark()
        o.equip(drives)
        assert len(pr.config(1)['drive']) == 3
        eq = o.sock.last(i, 'HangarShipEquipmentCommand')['shipConfigs'][0]
        assert eq['cannon'] == [moved[0], nid] and len(eq['drive']) == 3 and eq['cannonShield'] == [sh]
    finally:
        o.stop()
    print('items and hangar: ok')


# ------------------------------------------------------------------ flight: cannons
def place(o, n, dx=150):
    """The hero next to the alien (outside the safe zone), select the target."""
    x, y = n.mover.pos(time.time())
    o.w.hero = world.Mover(x + dx, y)
    o.w.target = n.id
    n.hp = n.d['hp'] = 10 ** 8


def cannons():
    pr = new_profile('top')
    o = Session(pr)
    try:
        ids = {t: PC.create(pr, 'equipment_weapon_cannon_c-%s' % t) for t in ('helios', 'nidhogg', 'indra')}
        for i in ids.values():
            PC.state(pr, i)['attribute'] = []
        o.equip(list(ids.values()))
        pr.add_ammo('ammunition_slug_ths-d01', 10)
        pr.add_ammo('ammunition_slug_cos-c02', 10)
        pr.add_ammo('ammunition_slug_els-d01', 10)
        w = o.w
        with w.lock:
            npcs = [n for n in w.npcs.values() if n.alive][:4]
            n = npcs[0]
            place(o, n)
            nx, ny = n.mover.pos(time.time())
            for k, m in enumerate(npcs[1:]):                          # the nearby ones: splash and chain
                m.mover = world.Mover(nx + 100 + 60 * k, ny + 50)
                m.hp = m.d['hp'] = 10 ** 8
        # no firing in the safe zone
        st = game.TEMPLATE.station(1)
        with w.lock:
            w.hero = world.Mover(st['posX'], st['posY'])
        i = o.mark()
        o.req('MenuActionRequest', menuItemId='ammunition_slug_ths-d01', actionType=1)
        assert not o.sock.last(i, 'CannonAttackCommand') and pr.ammo('ammunition_slug_ths-d01') == 10
        with w.lock:
            place(o, n)
        random.seed(1)
        i = o.mark()
        hp0 = {m.id: m.hp for m in npcs}
        o.req('MenuActionRequest', menuItemId='ammunition_slug_ths-d01', actionType=1)
        ca = o.sock.last(i, 'CannonAttackCommand')
        assert ca == {'cannonType': 0, 'hit': ca['hit'], 'attackerId': w.hid, 'attackedId': n.id} and pr.ammo('ammunition_slug_ths-d01') == 9
        tries = 0
        while not ca['hit'] and tries < 20:                           # if it missed, again when the cooldown ends
            SE_t = pr.d[CIT.TIMERS]
            SE_t[str(PC.COOLDOWN_CANNON)] = [0, 0]
            i = o.mark()
            o.req('MenuActionRequest', menuItemId='ammunition_slug_ths-d01', actionType=1)
            ca = o.sock.last(i, 'CannonAttackCommand')
            tries += 1
        hit = next(f for f in o.sock.all(i, 'AttackHitCommand') if f['victimId'] == n.id)
        assert hit['attackType']['attackTypeValue'] == PC.CANNON_ATTACK and hit['cannonType'] == 0
        assert 1660 * 0.75 <= hit['damage'] <= 1660 * 1.15 + 1
        vfx = o.sock.last(i, 'PlayVisualEffectCommand')
        assert vfx and vfx['visualEffect'] == PC.VE_THERMAL and len(vfx['targetIds']) <= 5          # splash: at most 5 aliens
        assert {m.id for m in npcs[1:]} <= set(vfx['targetIds'])
        assert all(npcs[k].hp < hp0[npcs[k].id] for k in range(1, 4))
        timer = o.sock.last(i, 'MenuItemCooldownGroupTimerCommand')
        assert timer['cooldownType']['typeValue'] == PC.COOLDOWN_CANNON and timer['maxTime'] == 4000
        # cooldown: no immediate second shot (all cannons)
        i = o.mark()
        o.req('MenuActionRequest', menuItemId='ammunition_slug_cos-c02', actionType=1)
        assert not o.sock.last(i, 'CannonAttackCommand') and pr.d['selected']['slug'] == 'ammunition_slug_cos-c02'
        # Nidhogg: corrosion stacks and weakness
        for k in range(6):
            pr.d[CIT.TIMERS][str(PC.COOLDOWN_CANNON)] = [0, 0]
            with w.lock:
                w.particle.fire_cannon(n, time.time(), 'ammunition_slug_cos-c02')
        k = w.particle.corrosive.get(n.id)
        assert k and k[0] >= 3 and k[0] <= 5
        vm = o.sock.last(i, 'VisualModifierCommand')
        assert vm['modifier'] == PC.VM_CORROSIVE and vm['activated'] is True
        with w.lock:
            w.particle.corrosive[n.id] = [5, time.time() + 20]
            before = n.hp
            w.hit_npc(n.id, 1000, 1, hull_only=False)
        lost = before - n.hp
        assert lost > 1000 * 1.2, lost                                    # +25% weakness (the total even if the shield absorbs)
        with w.lock:
            w.particle.corrosive[n.id][1] = time.time() - 1
            i = o.mark()
            w.particle.tick(time.time())
        assert o.sock.last(i, 'VisualModifierCommand')['activated'] is False and n.id not in w.particle.corrosive
        # Indra: chain (bounce damages: the number shows only on the selected target, here all are read)
        w.hit_shown = lambda m: True
        random.seed(4)
        for _ in range(10):
            pr.d[CIT.TIMERS][str(PC.COOLDOWN_CANNON)] = [0, 0]
            i = o.mark()
            with w.lock:
                w.particle.fire_cannon(n, time.time(), 'ammunition_slug_els-d01')
            if o.sock.last(i, 'CannonAttackCommand')['hit']:
                break
        vfx = o.sock.last(i, 'PlayVisualEffectCommand')
        assert vfx['visualEffect'] == PC.VE_ELECTRO and 3 <= len(vfx['targetIds']) <= 6
        dm = [f['damage'] for f in o.sock.all(i, 'AttackHitCommand')]
        assert dm[1] < dm[0] and dm[2] < dm[1]                          # -15% per jump
        del w.hit_shown
        # out of range and without a cannon
        with w.lock:
            w.hero = world.Mover(nx + 2000, ny)
        pr.d[CIT.TIMERS][str(PC.COOLDOWN_CANNON)] = [0, 0]
        with w.lock:
            assert w.particle.fire_cannon(n, time.time(), 'ammunition_slug_ths-d01') is False
            place(o, n)
        o.req('HangarShipMoveItemsRequest', items=[float(ids['helios'])], source='ship', hangarId=pr.ship()['hangarId'],
              destination='inventory', droneId=0, index=0, configId=1, slotSet='')
        assert ids['helios'] not in pr.config(1)['cannon']
        with w.lock:
            assert w.particle.fire_cannon(n, time.time(), 'ammunition_slug_ths-d01') is False
        # RG-SL: on a laser attack the selected slug automatically
        cpu = pr.new_item(PC.CPU_CANNON)
        pr.config(1)['extra'] = []                                       # the ship in the record has its extra slots full
        o.equip([cpu])
        assert cpu in pr.config(1)['extra'] and CIT.toggled(pr, PC.CPU_CANNON)
        pr.d['selected']['slug'] = 'ammunition_slug_cos-c02'
        pr.d[CIT.TIMERS][str(PC.COOLDOWN_CANNON)] = [0, 0]
        pr.add_ammo('ammunition_laser_lcb-10', 1000)
        i = o.mark()
        with w.lock:
            w.next_laser = 0
            w.hero_laser(time.time())
        assert o.sock.last(i, 'CannonAttackCommand')['cannonType'] == 1
    finally:
        o.stop()
    print('cannons: ok')


def aurum():
    """Midas (Aurum): a hit may hold the target in place for the PvE time; it does not move but still fires; immune afterwards."""
    pr = new_profile('aurum')
    o = Session(pr)
    try:
        iid = PC.create(pr, 'equipment_weapon_cannon_ul-midas')
        PC.state(pr, iid)['attribute'] = []
        o.equip([iid])
        assert iid in pr.config(1)['cannon']
        pr.add_ammo('ammunition_slug_aus-d01', 10)
        w = o.w
        with w.lock:
            n = next(m for m in w.npcs.values() if m.alive and m.speed() > 0 and not m.bot)
            place(o, n)
            n.mover.go(n.mover.x1 + 2000, n.mover.y1, n.speed(), time.time())        # on its way
        assert wait_for(lambda: n.id in w.visible)                     # the client knows it: its stop is sent
        held, tries = False, 0
        while not held and tries < 40:                                   # 40% per hit, after hit chance
            pr.d.setdefault(CIT.TIMERS, {})[str(PC.COOLDOWN_CANNON)] = [0, 0]
            i = o.mark()
            with w.lock:
                assert w.particle.fire_cannon(n, time.time(), 'ammunition_slug_aus-d01')
            held = n.id in w.particle.held
            tries += 1
        assert held, 'never held in %d shots' % tries
        assert o.sock.last(i, 'CannonAttackCommand')['cannonType'] == 3
        vm = o.sock.last(i, 'VisualModifierCommand')
        assert vm['modifier'] == PC.VM_AURUM == 163 and vm['activated'] is True and vm['userId'] == n.id
        now = time.time()
        end, immune = w.particle.held[n.id]
        assert 4.9 <= end - now <= 5.1 and 24.9 <= immune - now <= 25.1        # UL: 5 s PvE, 25 s immunity
        assert n.effect.immobile(now) and not n.effect.frozen(now) and n.effect.speed_factor(now) == 0
        assert n.mover.t1 <= now                                        # its movement was cut where it stood
        stop = o.sock.last(i, 'MoveCommand')
        assert stop and stop['userId'] == n.id and stop['timeToTarget'] == 0
        # immune: another hit does not hold it again, nor restart the hold
        with w.lock:
            assert w.particle.immobilize(n, PC.CANNONS['equipment_weapon_cannon_ul-midas'], time.time(), rng=type('R', (), {'random': lambda s: 0.0})()) is False
        assert w.particle.held[n.id] == (end, immune)
        # C/UC/R Midas never hold
        with w.lock:
            m = next(x for x in w.npcs.values() if x.alive and x.speed() > 0 and x.id != n.id and not x.bot)
            assert w.particle.immobilize(m, PC.CANNONS['equipment_weapon_cannon_r-midas'], time.time(), rng=type('R', (), {'random': lambda s: 0.0})()) is False
        # the hold ends: the client drops the visual; the immunity stays until its own end
        with w.lock:
            w.particle.held[n.id] = (time.time() - 0.1, immune)
            i = o.mark()
            w.particle.tick(time.time())
        vm = o.sock.last(i, 'VisualModifierCommand')
        assert vm['modifier'] == PC.VM_AURUM and vm['activated'] is False and w.particle.held[n.id][0] == 0
        with w.lock:
            w.particle.held[n.id] = (0, time.time() - 0.1)
            w.particle.tick(time.time())
        assert n.id not in w.particle.held
    finally:
        o.stop()
    print('aurum: ok')


# ------------------------------------------------------------------ flight: drives
def drives():
    pr = new_profile('drive')
    o = Session(pr)
    try:
        ds = [PC.create(pr, 'equipment_weapon_drive_igd-l02') for _ in range(3)]
        o.equip(ds)
        total, area, best = PC.drive_power(pr, ds)
        assert abs(total - 3 * 90 * 1.1) < 1e-6 and area == 600 and best == 2         # 3 Apex: set x1.1; area 600
        pr.add_ammo('ammunition_spool_gsp-75', 5)
        w = o.w
        with w.lock:
            npcs = [n for n in w.npcs.values() if n.alive][:3]
            n = npcs[0]
            place(o, n)
            nx, ny = n.mover.pos(time.time())
            npcs[1].mover = world.Mover(nx + 80, ny)
            npcs[1].hp = npcs[1].d['hp'] = 10 ** 8
            npcs[2].mover = world.Mover(nx + 700, ny)
            npcs[2].hp = npcs[2].d['hp'] = 10 ** 8
            for m in w.npcs.values():
                if m not in npcs:                                           # area 600: the map's other aliens are far away
                    m.mover = world.Mover(nx + 3000, ny + 3000)
        random.seed(0)
        i = o.mark()
        o.req('MenuActionRequest', menuItemId='ammunition_spool_gsp-75', actionType=1)
        assert pr.ammo('ammunition_spool_gsp-75') == 2 and len(w.particle.zones) == 1
        vfx = o.sock.last(i, 'PlayVisualEffectCommand')
        assert vfx == {'activatorId': w.hid, 'targetIds': [n.id], 'visualEffect': 18}
        vm = o.sock.last(i, 'VisualModifierCommand')
        assert vm['modifier'] == 154 and vm['activated'] is True and vm['userId'] == n.id
        hits = [f for f in o.sock.all(i, 'AttackHitCommand') if f['attackType']['attackTypeValue'] == PC.DRIVE_ATTACK]
        assert {f['victimId'] for f in hits} <= {n.id, npcs[1].id} and hits
        assert all(f['damage'] == int(3 * 90 * 1.1 * 2) for f in hits)
        # cooldown and insufficient GSP
        i = o.mark()
        o.req('MenuActionRequest', menuItemId='ammunition_spool_gsp-75', actionType=1)
        assert len(w.particle.zones) == 1 and pr.ammo('ammunition_spool_gsp-75') == 2
        # the area hits once a second, goes away when its time ends
        z = w.particle.zones[0]
        with w.lock:
            z['next'] = 0
            i = o.mark()
            w.particle.tick(time.time())
        assert o.sock.all(i, 'AttackHitCommand')
        with w.lock:
            z['end_time'] = 0
            i = o.mark()
            w.particle.tick(time.time())
        assert not w.particle.zones and o.sock.last(i, 'VisualModifierCommand')['activated'] is False
        # 6 Prime: area 900; set x1.3. 6 Apex also area 900 (client: "900-radius zone when 6 units are equipped")
        primes = [PC.create(pr, 'equipment_weapon_drive_igd-p') for _ in range(6)]
        total, area, best = PC.drive_power(pr, primes)
        assert area == 900 and best == 3 and abs(total - 6 * 150 * 1.3) < 1e-6
        apex = ds + [PC.create(pr, 'equipment_weapon_drive_igd-l02') for _ in range(3)]
        assert PC.drive_power(pr, apex)[1] == 900 and PC.drive_power(pr, apex[:5])[1] == 600
        # AGS-X
        cpu = pr.new_item(PC.CPU_DRIVE)
        pr.config(1)['extra'] = []
        o.equip([cpu])
        pr.d[CIT.TIMERS][str(PC.COOLDOWN_DRIVE)] = [0, 0]
        pr.d['selected']['gsp'] = 'ammunition_spool_gsp-75'
        pr.add_ammo('ammunition_spool_gsp-75', 1)                           # 3 drives: 3 GSP
        pr.add_ammo('ammunition_laser_lcb-10', 1000)
        with w.lock:
            w.next_laser = 0
            w.hero_laser(time.time())
        assert len(w.particle.zones) == 1 and pr.ammo('ammunition_spool_gsp-75') == 0
    finally:
        o.stop()
    print('drives: ok')


# ------------------------------------------------------------------ Restabilize and sub-attributes
def refine():
    pr = new_profile('renewal')
    o = Session(pr)
    m = o.s.shop
    try:
        c = PC.create(pr, 'equipment_weapon_cannon_ep-nidhogg')
        lst = GM.list_cmd(pr)[1]['allModules']
        row = next(x for x in lst if x['itemId'] == c)
        assert row['_'] == 'CannonUnstableModuleModule' and row['rerollsLeft'] == 5 and row['rerollCost'] == 8 and row['recycleReturns'] == 120 and len(row['attributes']) == 3
        assert all(x['attribute'].isupper() for x in row['attributes'])      # the client compares in upper case (H71)
        i = o.mark()
        o.req('UnstableModuleRerollRequest', itemId=c, rerollCount=1, rerollCost=8)
        assert '0|A|STM|msg_reroll_error_shards' in o.sock.legacy(i)
        pr.add_resource('resource_collectable_optigrad-chip', 100)
        old = [list(x) for x in PC.state(pr, c)['attribute']]
        o.req('UnstableModuleRerollRequest', itemId=c, rerollCount=1, rerollCost=8)
        res = o.sock.last(i, 'UnstableModuleRestabilizeResultCommand')
        assert res['success'] and PC.state(pr, c)['right'] == 4 and pr.resource('resource_collectable_optigrad-chip') == 92
        o.req('UnstableModuleRestabiliseRequest', itemId=c, isSalvage=True)
        assert PC.state(pr, c)['attribute'] == old
        # recycling: the chip and 80% of the upgrade material; UL also recycles (250 chips, darkorbitwiki)
        pr.d.setdefault('upgrade_level', {})[str(c)] = 2
        spent = __import__('upgrades').spent(pr, c)
        abr = pr.resource('resource_collectable_axion-beam-regulator')
        o.req('UnstableModuleRecycleRequest', itemId=c, recycleReturns=0)
        assert str(c) not in pr.d['items'] and pr.resource('resource_collectable_optigrad-chip') == 92 + 120
        assert pr.resource('resource_collectable_axion-beam-regulator') == abr + int(spent['resource_collectable_axion-beam-regulator'] * 0.8)
        ul = PC.create(pr, 'equipment_weapon_cannon_ul-nidhogg-venom')
        o.req('UnstableModuleRecycleRequest', itemId=ul, recycleReturns=0)
        assert str(ul) not in pr.d['items'] and pr.resource('resource_collectable_optigrad-chip') == 92 + 120 + 250
        # the drive's sub-attributes: two at level 10; locked renewal
        d = PC.create(pr, 'equipment_weapon_drive_igd-l01')
        assert PC.state(pr, d)['attribute'] == []
        pr.d['upgrade_level'][str(d)] = 9
        st = PC.ensure(pr, d)
        assert len(st['attribute']) == 2
        i = o.mark()
        o.req('LockAttributeItemRerollRequest', targetItemId=d, lockIndexList=[0])
        assert o.sock.last(i, 'LockAttributeItemRerollCommand') == {'result': False}           # no Horizon Shard
        pr.add_resource('resource_collectable_horizon-shard', 100)
        pr.add_resource('resource_collectable_containment-node', 5)
        first = list(st['attribute'][0])
        o.req('LockAttributeItemRerollRequest', targetItemId=d, lockIndexList=[0])
        assert o.sock.last(i, 'LockAttributeItemRerollCommand') == {'result': True} and st['attribute'][0] == first
        assert pr.resource('resource_collectable_horizon-shard') == 85 and pr.resource('resource_collectable_containment-node') == 4
        lk = o.sock.last(i, 'LockAttributeItemListCommand')['moduleList']
        row = next(x for x in lk if x['itemId'] == d)
        assert row['lockAttributeLevels'] == [5, 10, 15, 20] and row['upgradeLevel'] == 10 and len(row['attributes']) == 2
        # a drive upgraded to level 5 gets its attribute with the list at once (H62)
        d2 = PC.create(pr, 'equipment_weapon_drive_igd-l01')
        pr.d['upgrade_level'][str(d2)] = 3
        for loot, n in o.s.assembly.up.cost('upgrade_upgrade-class10', 3, 1)[0].items():
            if loot == 'currency_uridium':
                pr.d['pilot']['uridium'] += n
            else:
                pr.add_resource(loot, n)
        i = o.mark()
        o.req('AssemblyBuildRequest', recipeLootId='upgrade_upgrade-class10', targetItemId=d2, amount=4)
        key2 = 'upgrade_upgrade-class10|%d' % d2
        assert key2 in o.s.assembly.up.st
        o.s.assembly.up.st[key2]['end_time'] = 0
        o.req('AssemblyCollectRequest', recipeLootId='upgrade_upgrade-class10', targetItemId=d2)
        row2 = next(x for x in o.sock.last(i, 'LockAttributeItemListCommand')['moduleList'] if x['itemId'] == d2)
        assert row2['upgradeLevel'] == 5 and len(row2['attributes']) == 1
        # effect on the ship: the equipped drive's EP sub-attribute
        st['attribute'] = [['drive_experience', 4.0], ['drive_honour', 2.0]]
        o.equip([d])
        mods = pr.mods()
        base = PC.mods(pr, pr.ship()['lootId'], pr.config())
        assert abs(base['ep'] - 0.04) < 1e-9 and abs(base['honor'] - 0.02) < 1e-9 and mods.get('ep', 0) >= 0.04 - 1e-9
    finally:
        o.stop()
    print('Restabilize and sub-attributes: ok')


# ------------------------------------------------------------------ Synthesis
def synthesis():
    pr = new_profile('synthesis')
    o = Session(pr)
    try:
        i = o.mark()
        o.req('SynthesisInventoryRequest')
        lst = o.sock.last(i, 'SynthesisListCommand')['groups']
        # the tab name from group, the left buttons from moduleListGroupType, the action button from button (all localization keys; H52)
        assert {g['group'] for g in lst} == {'Synthesis_cannon_button', 'Synthesis_drive_button', 'synthesis_cannon_star_promote',
                                         'xeno_resonator', 'title_assembly'}      # + O6 (Xeno Resonator, 1.1.119)
        cg = next(g for g in lst if g['group'] == 'Synthesis_cannon_button')
        assert cg['button'] == 'Synthesis_button' and [x['moduleListGroupType'] for x in cg['moduleList']] == [
            'Synthesis_table_1', 'Synthesis_table_2', 'Synthesis_table_3', 'synthesis_table_4']     # 1.1.120: Midas tab, lowercase key
        sg = next(g for g in lst if g['group'] == 'synthesis_cannon_star_promote')
        assert sg['button'] == 'synthesis_cannon_star_promote'
        ul = next(x for g in lst for t in g['moduleList'] for x in t['modules'] if x['lootId'] == 'equipment_weapon_cannon_ul-helios-cyborg'
                  and x['star'] == 0)
        # every input to choose is a separate certain record (the client's NeedNum is the record count), the cost is a certain=false material row (H53)
        slots = [c for c in ul['costs'] if c['certain']]
        assert ul['affectedShip'] == 245 and len(slots) == 4 and {(c['lootId'], c['amount']) for c in slots} == {
            ('equipment_weapon_cannon_leg-helios', 1)}
        assert {c['lootId'] for c in ul['costs'] if not c['certain']} == {'currency_uridium', 'resource_collectable_energy-helios-cyborg'}
        assert o.sock.last(i, 'SynthesisInventoryCommand')['equipmentInventoryItems'] == []
        rs = [PC.create(pr, 'equipment_weapon_cannon_r-helios') for _ in range(5)]
        pr.d.setdefault('upgrade_level', {})[str(rs[0])] = 3
        spent = __import__('upgrades').spent(pr, rs[0])
        abr = pr.resource('resource_collectable_axion-beam-regulator')
        i = o.mark()
        o.req('SynthesisInventoryRequest')
        assert len(o.sock.last(i, 'SynthesisInventoryCommand')['equipmentInventoryItems']) == 5
        u0 = pr.d['pilot']['uridium']
        o.req('SynthesisItemRequest', synthesisId='equipment_weapon_cannon_ep-helios|0|0', itemIds=[float(x) for x in rs[:3]])
        eps = [int(k) for k, l in pr.d['items'].items() if l == 'equipment_weapon_cannon_ep-helios']
        assert len(eps) == 1 and not any(str(x) in pr.d['items'] for x in rs)
        assert u0 - pr.d['pilot']['uridium'] == 1000 - int(spent.get('currency_uridium', 0) * 0.5)        # half of the upgrade is refunded
        assert len(PC.state(pr, eps[0])['attribute']) == 3
        assert pr.resource('resource_collectable_axion-beam-regulator') == abr + int(spent['resource_collectable_axion-beam-regulator'] * 0.5)
        assert [f['itemId'] for f in o.sock.all(i, 'InventoryItemRemovedCommand')] == rs
        # only the new EP is left idle: the client adds a one-item list without clearing, so an empty list goes first (H54)
        assert [[x['itemid'] for x in f['equipmentInventoryItems']] for f in o.sock.all(i, 'SynthesisInventoryCommand')][-2:] == [[], eps]
        # insufficient input
        i = o.mark()
        o.req('SynthesisItemRequest', synthesisId='equipment_weapon_cannon_ep-helios|0|0', itemIds=[])
        assert '0|A|STM|Synthesis_error' in o.sock.legacy(i)
        # UL ship cannon: 4 LEG + 10,000 U + Energy; Star Up: two identical UL -> 1 star
        legs = [PC.create(pr, 'equipment_weapon_cannon_leg-helios') for _ in range(4)]
        pr.add_resource('resource_collectable_energy-helios-cyborg', 1)
        o.req('SynthesisItemRequest', synthesisId='equipment_weapon_cannon_ul-helios-cyborg|245|0', itemIds=[float(x) for x in legs])
        uls = [int(k) for k, l in pr.d['items'].items() if l == 'equipment_weapon_cannon_ul-helios-cyborg']
        assert len(uls) == 1 and pr.resource('resource_collectable_energy-helios-cyborg') == 0
        uls.append(PC.create(pr, 'equipment_weapon_cannon_ul-helios-cyborg'))
        o.req('SynthesisItemRequest', synthesisId='equipment_weapon_cannon_ul-helios-cyborg|245|1', itemIds=[float(x) for x in uls])
        star = [int(k) for k, l in pr.d['items'].items() if l == 'equipment_weapon_cannon_ul-helios-cyborg']
        assert len(star) == 1 and PC.state(pr, star[0])['star'] == 1
        assert PC.base_damage(pr, star[0]) == 16571 * 1.2 and PC.base_damage(pr, star[0], 'ship_cyborg') == 16571 * 1.2 * 1.25
        it = o.s.shop.inv_item(star[0], 'equipment_weapon_cannon_ul-helios-cyborg', 1)[1]['item']
        assert it['star'] == 1
        tooltip = o.s.shop.hangar_item(star[0], 'equipment_weapon_cannon_ul-helios-cyborg', 1)
        assert tooltip['extAttributes'][0]['param1'] == '20'
        # drive: 5 Lite -> Apex
        lites = [PC.create(pr, 'equipment_weapon_drive_igd-l01') for _ in range(5)]
        o.req('SynthesisItemRequest', synthesisId='equipment_weapon_drive_igd-l02|0|0', itemIds=[float(x) for x in lites])
        assert any(l == 'equipment_weapon_drive_igd-l02' for l in pr.d['items'].values())
    finally:
        o.stop()
    print('Synthesis: ok')


# ------------------------------------------------------------------ login
def login():
    pr = new_profile('entry')
    o = Session(pr)
    try:
        assert o.sock.last(0, 'SynthesisListCommand') and o.sock.last(0, 'LockAttributeItemListCommand') is not None
        assert o.sock.last(0, 'UnstableModulesListCommand') is not None      # the Restabilize list at login (H69)
        # when OptiGrad Chip arrives the list again (the counter and button on the tab; H70)
        assert any(m[0] == 'UnstableModulesListCommand' for m in o.s.shop.reward('resource_collectable_optigrad-chip', 5))
        assert pr.d['selected']['slug'] == 'ammunition_slug_ths-d01' and pr.d['selected']['gsp'] == 'ammunition_spool_gsp-30'
        st = pr.menu_status('ammunition_slug_ths-d01')
        assert st['selected'] is True
    finally:
        o.stop()
    print('login: ok')


def main():
    world.HIT_WINDOW = 0                     # each hit goes alone here (merging frequent damage: test_reports_20261104)
    data()
    items()
    cannons()
    aurum()
    drives()
    refine()
    synthesis()
    login()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
