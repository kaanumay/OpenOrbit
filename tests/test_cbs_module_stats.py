"""Published CBS weapon properties and actual station firing boundaries."""
import sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs, world
from player_profile import Profile

# Official FR CBS FAQ (module table, edited 2023-01-05), corroborated DE/RU.
WEAPONS = {'module_ltm-lr': (59850, 590, .9), 'module_ltm-mr': (48450, 650, .7),
           'module_ltm-hr': (28500, 720, .6), 'module_ram-ma': (71250, 780, .7),
           'module_ram-la': (85500, 900, .5)}

class PublishedModuleStats(unittest.TestCase):
    def test_weapons_follow_published_damage_hp_range_accuracy_and_level_growth(self):
        for loot, (damage, reach, chance) in WEAPONS.items():
            with self.subTest(loot=loot):
                row = cbs.MODS[loot]
                self.assertEqual((row['range'], row['hit']), (reach, chance))
                self.assertEqual(row['damage'], [damage * (100 + 2*i) // 100 for i in range(16)])
                self.assertEqual(row['hp'], [1560000 * (100 + 2*i) // 100 for i in range(16)])

    def test_hull_has_published_5850000_base_hp_and_7605000_at_level16(self):
        self.assertEqual(cbs.MODS['module_hulm-1']['hp'], [5850000 * (100 + 2*i) // 100 for i in range(16)])

    def test_rival_defaults_do_not_secretly_reduce_weapon_damage_or_module_hp(self):
        self.assertEqual(cbs.D['rival']['damage_multiplier'], 1)
        self.assertEqual(cbs.D['rival']['hp_multiplier'], 1)

class StationWeaponFire(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name)/'pilot.json'))
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda _: None, 4)
        self.c = cbs.Cbs(self.p, None, lambda _: None)
        self.a = self.c.ast(2)
        self.a.update(state='built', owner='rival', rival='Test', deflector={'on':False}, slots={})
        self.c.attach(self.w)
        self.now = time.time()
        self.p.d['ship'].update(hitPoints=10000000, hitMax=10000000, shield=0, nanoHull=0)

    def equip(self, loot, level=0):
        row = dict(loot=loot, level=level, hp=1560000, shield=0)
        self.a['slots'] = {'2':row}
        self.sent.clear(); self.c.next_shot.clear()
        return cbs.satellite_pos(2, 2)

    def test_each_weapon_fires_at_its_published_boundary_but_not_beyond(self):
        for loot, (_, reach, _) in WEAPONS.items():
            with self.subTest(loot=loot):
                x,y = self.equip(loot)
                self.w.hero = world.Mover(x+reach+.01,y)
                with patch.object(cbs.random, 'random', return_value=1): self.c.rival_fire(self.now)
                self.assertEqual(self.sent, [])
                self.w.hero = world.Mover(x+reach,y)
                with patch.object(cbs.random, 'random', return_value=1): self.c.rival_fire(self.now)
                self.assertTrue(self.sent)
                before = len(self.sent)
                self.c.rival_fire(self.now+.01)
                self.assertEqual(len(self.sent), before)

    def test_each_rival_weapon_delivers_full_level16_damage_on_a_hit(self):
        for loot, (damage, _, _) in WEAPONS.items():
            with self.subTest(loot=loot):
                x,y = self.equip(loot, 15)
                self.w.hero = world.Mover(x,y); self.w.hit_until.clear()   # its own merge window (merge_hits)
                with patch.object(cbs.random, 'random', return_value=0), patch.object(world.SET, 'multiplier', return_value=1):
                    self.c.rival_fire(self.now)
                hit = next(f for n,f in self.sent if n == 'AttackHitCommand')
                self.assertEqual(hit['damage'], damage*130//100)

    def test_each_weapon_misses_at_accuracy_threshold_without_hurting_player(self):
        for loot, (_,_,chance) in WEAPONS.items():
            with self.subTest(loot=loot):
                x,y = self.equip(loot)
                self.w.hero = world.Mover(x,y)
                before = self.p.d['ship']['hitPoints']
                with patch.object(cbs.random, 'random', return_value=chance): self.c.rival_fire(self.now)
                self.assertEqual(self.p.d['ship']['hitPoints'], before)
                self.assertTrue(any(n == 'AttackMissedCommand' for n,f in self.sent))

    def test_rocket_module_emits_native_rocket_instead_of_laser_and_rocket_damage_type(self):
        x,y = self.equip('module_ram-ma')
        self.w.hero = world.Mover(x,y)
        with patch.object(cbs.random, 'random', return_value=0): self.c.rival_fire(self.now)
        rockets = [f for n,f in self.sent if n == 'HellstormAttackCommand']
        self.assertEqual(len(rockets), 1)
        self.assertEqual((rockets[0]['attackerId'], rockets[0]['currentLoad'], rockets[0]['hit']), (cbs.asset_id(2,2),1,True))
        self.assertFalse(any(n == 'AttackLaserRunCommand' for n,f in self.sent))
        self.assertEqual(next(f['attackType']['attackTypeValue'] for n,f in self.sent if n == 'AttackHitCommand'), 0)

    def test_own_rocket_module_fires_at_npc_with_rocket_effect_and_damage_type(self):
        x,y = self.equip('module_ram-la')
        row = self.a['slots']['2']
        self.a.pop('owner'); self.a['slots'] = {'2':{'iid':157500002,'install_end':0}}
        self.c.st['modules']['157500002'] = row
        tip = next(t for t,d in world.CFG['types'].items() if d.get('speed',0)>0 and not d.get('friendly'))
        npc = world.NPC(91001,tip,x+100,y)
        npc.hp=10000000; npc.shield=0; npc.engaged=True
        self.w.npcs[npc.id]=npc; self.c.raiders[npc.id]=2; self.w.target=npc.id   # numbers only on the selected target
        with patch.object(cbs.random,'random',return_value=0), patch.object(world.SET,'multiplier',return_value=1):
            self.c.raid_fight(2,self.a,self.now)
        self.assertTrue(any(n == 'HellstormAttackCommand' and f['targetId']==npc.id for n,f in self.sent))
        self.assertEqual(next(f['attackType']['attackTypeValue'] for n,f in self.sent if n == 'AttackHitCommand'),0)
        self.assertEqual(next(f['damage'] for n,f in self.sent if n == 'AttackHitCommand'),85500)

    def test_npc_damage_cheat_and_anti_ai_floor_do_not_suppress_hostile_cbs_damage(self):
        x,y = self.equip('module_ltm-lr')
        self.w.hero = world.Mover(x,y)
        before = self.p.d['ship']['hitPoints']
        with patch.object(cbs.random,'random',return_value=0), patch.object(world.SET,'multiplier',return_value=0), patch.object(self.w.tech,'hp_floor',return_value=before+100000):
            self.c.rival_fire(self.now)
        self.assertEqual(self.p.d['ship']['hitPoints'],before-59850)
        self.assertEqual(next(f['damage'] for n,f in self.sent if n=='AttackHitCommand'),59850)

    def test_owner_damage_cheat_does_not_amplify_station_turrets(self):
        x,y = self.equip('module_ltm-lr')
        row = self.a['slots']['2']
        self.a.pop('owner'); self.a['slots']={'2':{'iid':157500002,'install_end':0}}
        self.c.st['modules']['157500002']=row
        tip=next(t for t,d in world.CFG['types'].items() if d.get('speed',0)>0 and not d.get('friendly'))
        npc=world.NPC(91001,tip,x+100,y);npc.hp=10000000;npc.shield=0;npc.engaged=True
        self.w.npcs[npc.id]=npc;self.c.raiders[npc.id]=2;self.w.target=npc.id   # numbers only on the selected target
        with patch.object(cbs.random,'random',return_value=0), patch.object(world.SET,'multiplier',return_value=10):
            self.c.raid_fight(2,self.a,self.now)
        self.assertEqual(next(f['damage'] for n,f in self.sent if n=='AttackHitCommand'),59850)

    def test_spectrum_reduces_station_lasers_and_marks_beam_but_not_rockets(self):
        for loot,damage in [('module_ltm-lr',59850),('module_ram-ma',71250)]:
            with self.subTest(loot=loot):
                x,y=self.equip(loot);self.w.hero=world.Mover(x,y);self.w.hit_until.clear()   # its own merge window (merge_hits)
                with patch.object(self.p,'mods',return_value={'laser_taken':-.8}),patch.object(cbs.random,'random',return_value=0):
                    self.c.rival_fire(self.now)
                expected=int(damage*.2) if loot=='module_ltm-lr' else damage
                self.assertEqual(next(f['damage'] for n,f in self.sent if n=='AttackHitCommand'),expected)
                if loot=='module_ltm-lr':self.assertTrue(next(f['isDiminishedBySkillShield'] for n,f in self.sent if n=='AttackLaserRunCommand'))

    def test_ship_evasion_reduces_station_laser_and_rocket_hit_chance(self):
        for loot,(_,_,chance) in WEAPONS.items():
            with self.subTest(loot=loot):
                x,y=self.equip(loot);self.w.hero=world.Mover(x,y);self.w.hit_until.clear()   # its own merge window (merge_hits)
                with patch.object(self.p,'mods',return_value={'evasion':.5}),patch.object(cbs.random,'random',return_value=chance*.75):
                    self.c.rival_fire(self.now)
                self.assertTrue(any(n=='AttackMissedCommand' for n,f in self.sent))
                self.assertFalse(any(n=='AttackHitCommand' for n,f in self.sent))

    def test_post_repair_protection_blocks_station_damage_until_it_expires(self):
        x,y=self.equip('module_ltm-lr');self.w.hero=world.Mover(x,y)
        before=self.p.d['ship']['hitPoints']
        self.w.invuln_until=self.now+60
        with patch.object(cbs.random,'random',return_value=0):
            self.c.rival_fire(self.now)
        self.assertEqual(self.p.d['ship']['hitPoints'],before)
        self.assertFalse(any(n=='AttackHitCommand' and f['damage']>0 for n,f in self.sent))
        self.sent.clear()
        with patch.object(cbs.random,'random',return_value=0):
            self.c.rival_fire(self.now+61)
        self.assertEqual(self.p.d['ship']['hitPoints'],before-59850)


class PublishedNonweaponModuleStats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.c = cbs.Cbs(self.p, None, lambda _: None)
        self.a = self.c.ast(2)
        self.a.update(state='built', slots={}, deflector={'on': False})
        self.now = time.mktime((2026, 10, 25, 12, 0, 0, 0, 0, -1))

    def test_repair_and_booster_hp_follow_published_base_and_all_sixteen_levels(self):
        for loot in ('module_repm-1', 'module_honm-1', 'module_dmgm-1', 'module_xpm-1'):
            with self.subTest(loot=loot):
                self.assertEqual(cbs.MODS[loot]['hp'], [1040000 * (100 + 2*i) // 100 for i in range(16)])
        for loot in ('module_honm-1', 'module_dmgm-1', 'module_xpm-1'):
            with self.subTest(loot=loot):
                # FAQ gives endpoints and rounded +.46% text; use equal steps between endpoints.
                self.assertEqual(cbs.MODS[loot]['booster_percent'], [round(3 + 7*i/15, 2) for i in range(16)])

    def test_deflector_level_changes_reported_and_actual_recharge_at_every_level(self):
        iid = cbs.ITEM_BASE + 1
        row = dict(loot='module_defm-1', level=0, hp=1000, shield=0)
        self.c.st['modules'][str(iid)] = row
        self.a['slots']['1'] = dict(iid=iid)
        for level in range(16):
            for prime in (False, True):
                with self.subTest(level=level, prime=prime):
                    row['level'] = level
                    self.a['deflector'].update(on=False, sec=0, last=self.now, closed_until=self.now+3600)
                    expected = (600 if prime else 120) * (100 + level) / 100
                    with patch.object(cbs, 'prime_time', return_value=prime):
                        self.assertEqual(self.c.status_cmd(2, self.now)['deflectorShieldRate'], int(expected))
                        self.c.deflector_tick(2, self.a, self.now+60)
                    self.assertAlmostEqual(self.a['deflector']['sec'], expected)

    def test_shared_and_rival_deflector_levels_are_resolved_from_installed_module(self):
        for owner in ('shared', 'rival'):
            with self.subTest(owner=owner):
                row = dict(loot='module_defm-1', level=15, hp=1000, shield=0)
                self.a.pop('owner', None)
                if owner == 'rival':
                    self.a['owner'] = 'rival'; self.a['slots']['1'] = row
                else:
                    self.a['slots']['1'] = dict(iid=cbs.SHARED_ITEM+1, module=row)
                with patch.object(cbs, 'prime_time', return_value=False):
                    self.assertEqual(self.c.deflector_rate(self.now, aid=2), 138)

    def test_level16_deflector_charge_integrates_its_bonus_across_prime_boundary(self):
        iid = cbs.ITEM_BASE+1
        self.c.st['modules'][str(iid)] = dict(loot='module_defm-1', level=15, hp=1000, shield=0)
        self.a['slots']['1'] = dict(iid=iid)
        start = time.mktime((2026, 10, 25, 17, 59, 50, 0, 0, -1))
        self.a['deflector'].update(on=False, sec=0, last=start, closed_until=start+1800)
        self.c.deflector_tick(2, self.a, start+20)
        self.assertAlmostEqual(self.a['deflector']['sec'], 138)


class StationStrengthSettings(unittest.TestCase):
    """Panel multipliers ksi_can / ksi_hasar apply to every station and rescale saved current HP instead of leaving it stuck."""
    setUp, equip = StationWeaponFire.setUp, StationWeaponFire.equip

    def scale(self, hp=1.0, damage=1.0):
        old = world.SET.get
        return patch.object(world.SET, 'get', lambda k: {'cbs_hp': hp, 'cbs_damage': damage}[k] if k in ('cbs_hp', 'cbs_damage') else old(k))

    def test_ksi_hp_scales_max_and_current_hp_and_shield_of_a_rival_module(self):
        x, y = self.equip('module_ltm-lr')
        row = self.a['slots']['2']
        row.update(maximum=1560000, hp=780000, shield=156000)
        with self.scale(hp=2.0):
            self.c.ast(2)
            self.assertEqual((row['maximum'], row['hp'], row['shield']), (3120000, 1560000, 312000))
            self.assertEqual(self.c.info_cmd(2, 2)[1]['maxHitpoints'], 3120000)
        with self.scale(hp=0.5):
            self.c.ast(2)
            self.assertEqual((row['maximum'], row['hp'], row['shield']), (780000, 390000, 78000))

    def test_ksi_hp_scales_a_player_module_and_respects_the_32_bit_cap(self):
        iid = 7
        self.c.st['modules'][str(iid)] = m = dict(loot='module_hulm-1', level=15, hp=7605000, shield=760500)
        with self.scale(hp=1000.0):
            self.assertEqual(self.c.mx(self.c.module(iid))[0], world.SET.I32)
            self.assertLessEqual(m['hp'], world.SET.I32)
            self.assertLessEqual(m['shield'], world.SET.I32)

    def test_ksi_damage_scales_weapon_damage(self):
        x, y = self.equip('module_ltm-lr')
        self.w.hero = world.Mover(x, y)
        with self.scale(damage=2.0), patch.object(cbs.random, 'random', return_value=0):
            self.c.rival_fire(self.now)
        hit = next(f for n, f in self.sent if n == 'AttackHitCommand')
        self.assertEqual(hit['damage'], WEAPONS['module_ltm-lr'][0] * 2)
