"""Player reports 2026-10-30: AJP-01 opens the space map, P.E.T. 3X gears, Season Pass ore upgrades and artwork, slow-shot visual,
parallel Skylab upgrades, World Editor bonus box items, save editor crash, Hitac route and minions, GM box collect, gate lives,
P.E.T. kamikaze and Battle Station fire, Emperor Lordakium, Evil You in event gates, Devolarium and PvP quests."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import event_calendar as CAL
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import cbs
import world as world_module
import event_maps as EM
import event_gate as EKP
import game
import gm_console as GM
import quest as QU
import galaxy_gates as GALAXY
import pet as PETM
import combat_items as CIT
import season as SZN
import skylab as SKY
from shop import Shop
from player_profile import Profile

ABR = 'resource_collectable_axion-beam-regulator'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            self.entry = json.load(stream)
        self.p = Profile(self.entry.get('seed'), path=str(self.dir / 'profile.json'))      # seed: the UI's menu items (spacemap)
        for name in ('MenuInitializationCommand', 'UserInterfaceInitializationCommand'):
            tpl = next((row for row in self.entry['ready'] if row['_m'] == name), None)
            if tpl:
                self.p.patch_template(name, tpl)
        self.sent = []

    def world(self, map_id=6):
        self.p.d['position'].update(mapId=map_id, x=10000, y=6000)
        return world_module.World(self.p, self.sent.extend, lambda s: None, map_id, None)

    def shop(self):
        with (ROOT / 'server/data/defaults/responses.json').open(encoding='utf8') as stream:
            replies = json.load(stream)
        return Shop(self.p, copy.deepcopy(replies), lambda *args: None)


class Reports(Base):
    def test_advanced_jump_cpu_click_opens_space_map(self):
        w = self.world()
        w.items.menu(CIT.S['advanced_jump']['menu'])
        world_module.sync()
        opened = [f for n, f in self.sent if n == 'WindowItemCommand']
        self.assertTrue(opened and opened[-1]['itemId'] == 'spacemap' and opened[-1]['maximized'])

    def test_pet_3x_gear_grade_is_offered_like_the_official_shop(self):
        self.p.d['pet'] = PETM.new_pet(self.p)
        self.p.d['pet']['level'] = 20
        m = self.shop()
        items = {it['lootId']: it for it in m.shop_list('petgear')[1]['itemList']}
        self.assertEqual(items['equipment_petgear_g-el1']['levelGrades'], '[1,2,3,3X]')
        self.assertEqual(items['equipment_petgear_g-el1']['maxAmount'], 4)
        self.assertEqual(items['equipment_petgear_g-rep1']['levelGrades'], '[1,2,3]')

    def test_lab_ore_upgrade_reaches_season_pass_quests(self):
        calls = []
        stub = SimpleNamespace(pass_event=lambda kind, **kw: calls.append(kind),
                               extra=SimpleNamespace(event=lambda kind, kw: [], urgent=None), send=lambda *a: None,
                               quest=SimpleNamespace(event=lambda kind, **kw: []))
        game.Session.quest_event(stub, 'ore_update', type='LASER', ore='resource_ore_prometium')
        self.assertEqual(calls, ['ore_update'])

    def test_season_window_uses_the_played_seasons_artwork(self):
        s = SZN.Season(self.p, lambda *_: None)
        s.ensure()
        self.p.d['season']['period'] = '2025-08'
        self.assertEqual(s.status_cmd()[1]['marketingImage'], 'ingame-news_Season-Pass-August-2025')
        self.p.d['season']['period'] = '2023-05'                 # not on the official CDN: the one in the recording
        self.assertEqual(s.status_cmd()[1]['marketingImage'], SZN.S['visual'])

    def test_alien_slowing_shot_shows_the_slow_effect_on_the_ship(self):
        w = self.world()
        w.hero_effect('speed_limit', 5, 120, source='slow_uber_protegit')
        world_module.sync()
        fx = [f['message'] for n, f in self.sent if n == 'LegacyModule' and 'SABOTEUR_DEBUFF' in f['message']]
        self.assertTrue(fx and '|start|' in fx[-1])

    def test_several_skylab_modules_upgrade_at_once(self):
        skylab = SKY.Skylab(self.p, lambda *_: None)
        skylab.module('BASE_MODULE')['level'] = 5
        skylab.module('SOLAR_MODULE')['level'] = 5
        skylab.module('BASE_MODULE')['upgrade'] = time.time() + 600
        self.assertNotEqual(skylab.check_upgrade('PROMETIUM_COLLECTOR'), 42)
        skylab.module('PROMETIUM_COLLECTOR')['upgrade'] = time.time() + 600
        self.assertEqual(skylab.check_upgrade('PROMETIUM_COLLECTOR'), 42)

    def test_bonus_box_resource_goes_to_resources_not_ammo(self):
        w = self.world()
        hx, hy = w.hero_pos()
        h = w.drop_box('BONUS_BOX', int(hx), int(hy), (ABR, 20), None)
        w.take_box(h)
        self.assertNotIn(ABR, self.p.d['ammunition'])
        self.assertGreaterEqual(self.p.resource(ABR), 20)

    def test_event_box_with_a_cargo_look_opens_as_an_event_box(self):
        # Trial of Terrors: Curcubitor's reward box is CANDY_CARGO with no ores; taking it crashed (contents None) and the P.E.T. stuck on it
        w = self.world()
        hx, hy = w.hero_pos()
        spec = {'type': 'CANDY_CARGO', 'mod': 'one_of', 'contents': [['resource_collectable_indoctrineoil', 30, 1]]}
        for by_pet in (False, True):
            h = w.drop_box('CANDY_CARGO', int(hx), int(hy), None, 600)
            w.boxes[h]['event'] = spec
            self.assertTrue(w.pet_can_take(w.boxes[h]))
            w.take_box(h, by_pet=by_pet)
            self.assertNotIn(h, w.boxes)
        self.assertGreaterEqual(self.p.resource('resource_collectable_indoctrineoil'), 60)

    def test_old_saves_with_resources_in_ammo_open_in_the_editor(self):
        path = self.dir / 'old.json'
        self.p.d['ammunition'][ABR] = 20
        self.p.save() if hasattr(self.p, 'save') else None
        data = json.loads(json.dumps(self.p.d))
        data['ammunition'][ABR] = 20
        path.write_text(json.dumps(data), encoding='utf8')
        moved = Profile(path=str(path))
        self.assertNotIn(ABR, moved.d['ammunition'])
        self.assertEqual(moved.resource(ABR), 20)
        out = subprocess.run([sys.executable, '-I', 'save_editor.py', 'read', str(path)], cwd=str(ROOT / 'server/panel'),
                             capture_output=True, text=True, encoding='utf8', timeout=300)
        self.assertTrue(json.loads(out.stdout.strip().splitlines()[-1])['ok'], out.stdout[-300:])

    def test_gm_collect_button_collects_instead_of_spawning(self):
        w = self.world()
        hx, hy = w.hero_pos()
        h = w.drop_box('BONUS_BOX', int(hx) + 100, int(hy), ('credits', 100), None)
        k = GM.Console(SimpleNamespace(world=w, profile=self.p), lambda *_: None)
        rows = [('collect', None, [('boxType', 'BONUS_BOX', []), ('amount', 1, [])])]
        before = len(w.boxes)
        k.cmd_box(rows, {'boxType': 'BONUS_BOX', 'amount': 1})
        self.assertNotIn(h, w.boxes)
        self.assertEqual(len(w.boxes), before - 1)

    def test_gate_life_price_never_turns_into_the_completed_marker(self):
        k = GALAXY.Gates(self.p, lambda *_: None)
        G = k.gate('alpha')
        G.update(ready=True, hp=5, lives_bought=len(GALAXY.K['life_prices']))
        self.p.d['pilot']['uridium'] = 10 ** 7
        self.assertGreater(k.life_price('alpha'), 0)
        out = k.buy_life({'gateId': GALAXY.GATES['alpha']['uid']})
        cmd = next(f for n, f in out if n == 'GalaxyGateBuilderBuyLifeCommand')
        self.assertGreater(cmd['lifePrice'], 0)
        self.assertEqual(G['hp'], 5)
        self.assertEqual(self.p.d['pilot']['uridium'], 10 ** 7)

    def test_lordakium_vanishes_on_hull_loss_and_reappears_in_view(self):
        w = self.world()
        tip = next(k for k, t in world_module.CFG['types'].items() if t.get('npc_id') == 114)
        n = w.spawn_npc(tip, announce=False)
        hx, hy = w.hero_pos()
        n.mover = world_module.Mover(hx + 500, hy)
        w.hit_npc(n.id, 1500000, 1)                        # most of the damage goes to the shield: it does not vanish
        self.assertNotIn('hidden', n.ab)
        n.shield = 0
        w.hit_npc(n.id, 1300000, 1)
        self.assertIn('hidden', n.ab)
        fakes = [x for x in w.npcs.values() if x.tip.startswith('sahte_')]
        hx, hy = w.hero_pos()
        for x in fakes + [n]:
            px, py = x.mover.pos(time.time())
            self.assertLessEqual(((px - hx) ** 2 + (py - hy) ** 2) ** 0.5, world_module.COMBAT['sight_range'])

    def test_evil_you_in_event_gate_wears_the_players_ship(self):
        calls = []
        k = SimpleNamespace(p=self.p, gate=lambda key: {'wave': 6}, order=lambda key: list(range(10)))
        run = SimpleNamespace(w=SimpleNamespace(spawn_npc_at=lambda *a, **kw: calls.append(kw) or SimpleNamespace(id=1)),
                              k=k, key='invasion', npcs=set(), keep=set(), guards=set(),
                              wave=lambda: EKP.GATES['invasion']['waves'][6])
        i = next(j for j, a in enumerate(run.wave()['alien_spawns']) if a['type'] == 'player')
        EKP.Run.spawn_one(run, i, set(), 100, 100)
        self.assertEqual(calls[-1]['model'], self.p.ship_look())

    def test_devolarium_quests_on_x3_and_no_pvp_quest_against_own_company(self):
        for q, cid in ((110007, 11000702), (110008, 11000803)):
            c = next(c for c in QU.conditions(QU.QUESTS[q]['root']) if c['id'] == cid)
            self.assertEqual(c['matches'], ['3'])
            self.assertEqual([s['matches'] for s in c['subConditions'] if s['type'] == 77], [['@own X-3']])
        g = QU.Quests(self.p, lambda *_: None) if hasattr(QU, 'Quests') else None
        if g is None:
            self.skipTest('no Quests class')
        self.p.d['pilot']['factionId'] = 1
        self.assertFalse(g.visible(116019, []))           # Down with MMO, for an MMO pilot
        self.assertTrue(g.visible(116020, []))


class BootyKeys(Base):
    def test_red_and_blue_keys_are_sold_only_during_the_rb_event(self):
        import stores as STO
        m = self.shop()
        STO.Stores(self.p, m, lambda *_: None)
        keys = {'deal_booty-key-overhaul-march-red', 'deal_booty-key-overhaul-march-blue'}      # those that have an icon in the client
        listed = lambda: {it['lootId'] for it in m.shop_list('extras')[1]['itemList']}
        with patch.object(CAL, 'is_active', lambda k, now=None: False):
            self.assertFalse(keys & listed())
        with patch.object(CAL, 'is_active', lambda k, now=None: k == 'rb_booty'):
            self.assertEqual(keys & listed(), keys)
            self.p.d['pilot']['uridium'] = 10 ** 6
            m.buy('deal_booty-key-overhaul-march-red', 3, 'extras', 'extras')
            self.assertEqual(self.p.resource('resource_booty-key-red'), 3)


class Hitac(Base):
    def test_hitac_flies_from_portal_to_portal_with_six_minions(self):
        w = self.world(3)                                   # 1-3
        k = 'hitac'
        g = CAL.EVENTS[k]['rover'][0]
        EM.ROVER[k] = time.time() - 1
        with patch.object(EM.CAL, 'is_active', lambda key, now=None: key == k):
            w.event.rover(time.time())
        n = next(x for x in w.npcs.values() if x.tip == g['type'])
        prev, nxt, until = EM.route_leg(k, g, time.time())
        self.assertEqual((prev, nxt), ('2-3', '1-4'))
        self.assertEqual(n.route[:2], EM.gate_to(w, '1-4'))
        sx, sy = n.mover.pos(time.time())
        self.assertEqual((sx, sy), EM.gate_to(w, '2-3') or (sx, sy))
        self.assertEqual(len(n.children), 6)
        self.assertTrue(all(not w.npcs[c].engaged for c in n.children))

    def test_hitac_minions_return_only_after_all_died_and_the_wait(self):
        w = self.world(3)
        tip = CAL.EVENTS['hitac']['rover'][0]['type']
        n = w.spawn_npc(tip, announce=False)
        now = time.time()
        w.npc_summon(n, now, hit=False)
        first = set(n.children)
        self.assertEqual(len(first), 6)
        w.kill(w.npcs[next(iter(first))])
        w.npc_summon(n, now + 400)                          # one died: no replacement
        self.assertEqual(len([c for c in n.children if c in w.npcs and w.npcs[c].alive]), 5)
        for c in list(n.children):
            if c in w.npcs:
                w.kill(w.npcs[c])
        w.npc_summon(n, now + 401)                          # all died: the wait starts
        self.assertFalse([c for c in n.children if c in w.npcs])
        w.npc_summon(n, now + 401 + 299)
        self.assertFalse([c for c in n.children if c in w.npcs])
        w.npc_summon(n, now + 401 + 301)
        self.assertEqual(len([c for c in n.children if c in w.npcs]), 6)


class StationFire(unittest.TestCase):
    def setUp(self):
        import test_cbs_module_stats as base
        base.StationWeaponFire.setUp(self)
        self.equip = lambda loot: base.StationWeaponFire.equip(self, loot)

    def test_station_fires_with_deflector_up_but_not_at_cloaked_ship(self):
        x, y = self.equip('module_ltm-lr')
        self.w.hero = world_module.Mover(x + 100, y)
        self.a['deflector']['on'] = True
        with patch.object(cbs.random, 'random', return_value=0):
            self.c.rival_fire(self.now)
        self.assertTrue(any(n == 'AttackHitCommand' for n, f in self.sent))
        self.sent.clear(); self.c.next_shot.clear()
        with patch.object(self.w, 'hidden', return_value=True), patch.object(cbs.random, 'random', return_value=0):
            self.c.rival_fire(self.now)
        self.assertEqual(self.sent, [])

    def test_pet_kamikaze_damages_hostile_station_modules(self):
        x, y = self.equip('module_ltm-lr')
        self.a['deflector']['on'] = False
        self.p.d['pet'] = PETM.new_pet(self.p)
        pt = PETM.Pet(self.p, lambda *_: None)
        pt.attach(self.w); self.w.pet = pt
        pt.active = True; pt.mover = world_module.Mover(x + 50, y)
        pt.d.update(hp=1000, shield=0, fuel=1000, destroyed=False)
        uid = cbs.asset_id(2, 2)
        self.assertIn(uid, pt.assets_in_blast(x + 50, y, 450))
        before = self.a['slots']['2']['hp']
        with patch.object(pt, 'gear', return_value={'damage': 75000, 'range': 450, 'cooldown_sec': 30}):
            pt.kamikaze(time.time())
        self.assertLess(self.a['slots']['2']['hp'], before)


if __name__ == '__main__':
    unittest.main()
