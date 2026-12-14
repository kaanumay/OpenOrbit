"""Player reports 2026-11-02: P.E.T. fuel from the Season Pass, demilitarized zones of bot ships, Unbranded Humans, Minor Miner Obfuscation
and Cleaning House quests, Saturn aliens' Seprom."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'server'))
from test_player_reports_20261030 import Base             # noqa: E402  (calendar-independent setup, profile and shop)
import map_links as H                                       # noqa: E402
import pet as PETM                                          # noqa: E402
import quest as QU                                          # noqa: E402


class PetFuel(Base):
    def test_fuel_reward_reopens_the_launch_button_of_an_empty_pet(self):
        shop = self.shop()
        shop.grant_pet()
        self.p.d['pet']['fuel'] = 0                          # ran dry: the window said "no fuel" (hasFuel false)
        msgs = shop.reward('resource_pet-fuel', 20000)
        self.assertEqual(self.p.d['pet']['fuel'], 20000)
        init = [f for n, f in msgs if n == 'PetInitializationCommand']
        self.assertTrue(init and init[-1]['hasFuel'], msgs)

    def test_fuel_won_before_owning_a_pet_goes_into_its_tank(self):
        shop = self.shop()
        self.assertFalse(shop.pet.owned)
        shop.reward('resource_pet-fuel', 20000)
        self.assertEqual(self.p.resource('resource_pet-fuel'), 20000)
        shop.grant_pet()
        self.assertEqual(self.p.d['pet']['fuel'], min(PETM.PET['max_fuel'], PETM.PET['start_fuel'] + 20000))
        self.assertEqual(self.p.resource('resource_pet-fuel'), 0)


class BotDmz(Base):
    def gate(self, w):
        return next(g for g in w.gates if not g.get('gate') and not g.get('hidden'))

    def test_portal_zone_protects_a_ship_only_on_its_own_companys_map(self):
        self.p.d['pilot']['factionId'] = 1
        w = self.world(3)                                    # 1-3: MMO's map
        g = self.gate(w)
        self.assertTrue(w.in_pvp_peace(g['x'], g['y']))       # the MMO pilot is safe there
        self.assertFalse(w.in_pvp_peace(g['x'], g['y'], 3))   # a VRU ship is not (it fled to the portal and stopped taking damage)
        w2 = self.world(7)                                   # 2-3: EIC's map
        g2 = self.gate(w2)
        self.assertFalse(w2.in_pvp_peace(g2['x'], g2['y']))
        self.assertTrue(w2.in_pvp_peace(g2['x'], g2['y'], 2))  # an EIC ship at its own portal could be shot
        self.assertEqual(H.company(3), 1)


class Quests(Base):
    def test_unbranded_humans_completes_with_two_of_three_kills(self):
        root = QU.QUESTS[110008]['root']
        ids = [c['id'] for c in QU.conditions(root) if c['mandatory']]
        want = {c['id']: c['targetValue'] for c in QU.conditions(root)}
        values = {str(i): want[i] for i in ids[:2]}
        self.assertTrue(QU.evaluate(root, values)[1])
        self.assertFalse(QU.evaluate(root, {str(ids[0]): want[ids[0]]})[1])

    def test_destroy_own_company_quests_are_not_offered_to_that_company(self):
        g = QU.Quests(self.p, lambda *_: None)
        for faction, qid in ((1, 112001), (2, 112002), (3, 112003)):
            self.p.d['pilot']['factionId'] = faction
            self.assertFalse(g.visible(qid, []), qid)
            self.assertTrue(g.visible(112001 if qid != 112001 else 112002, []))

    def test_cleaning_house_needs_alpha_beta_and_gamma(self):
        root = QU.QUESTS[512171]['root']
        conds = list(QU.conditions(root))
        self.assertEqual(sorted(c['matches'][1] for c in conds), ['ALPHA', 'BETA', 'GAMMA'])
        alpha = next(c for c in conds if c['matches'][1] == 'ALPHA')
        self.assertFalse(QU.evaluate(root, {str(alpha['id']): 1})[1])           # alpha alone used to finish it
        self.assertTrue(QU.evaluate(root, {str(c['id']): 1 for c in conds})[1])


class SaturnSeprom(unittest.TestCase):
    def test_roaming_saturn_aliens_carry_seprom(self):
        types = json.loads((ROOT / 'server/data/npc.json').read_text(encoding='utf8'))['types']
        saturn = [k for k in types if k.startswith('saturn_')]
        self.assertEqual(len(saturn), 7)
        self.assertTrue(all(types[k]['cargo'].get('7', 0) > 0 for k in saturn))


class RecordedMapPortals(unittest.TestCase):
    def test_moved_portal_on_2_1_and_2_2_is_drawn_at_the_new_spot_once(self):
        import game
        import map_layout as ML
        from unittest.mock import patch
        maps = dict(ML.MAPS)
        maps[5] = dict(maps.get(5, {}), portals={'16': [3000, 9000]})
        maps[6] = dict(maps.get(6, {}), portals={'15': [17000, 3500]})
        with patch.object(ML, 'MAPS', maps):
            t = game.Templates()
        gates = lambda k: {m['gateId'] - H.GATE_ID_BASE: (m['x'], m['y']) for m in t.maps[k]['ready'] if m['_m'] == 'JumpgateCreateCommand'}
        self.assertEqual(gates('5')[16], (3000, 9000))
        self.assertEqual(gates('6')[15], (17000, 3500))
        self.assertEqual(len([m for m in t.maps['6']['ready'] if m['_m'] == 'JumpgateCreateCommand']), 3)    # the record listed each twice


class KuiperTurrets(unittest.TestCase):
    def test_stationary_turrets_spawn_in_sight(self):
        import math
        from types import SimpleNamespace as NS
        import galaxy_gates as GT
        wave = GT.GATES['streuner']['waves'][3]                       # Kuiper IV: 4 Streuner Turrets, speed 0
        turret = next(i for i, a in enumerate(wave['alien_spawns']) if a.get('speed') == 0)
        mover = next(i for i, a in enumerate(wave['alien_spawns']) if a.get('speed'))
        run = GT.Run.__new__(GT.Run)
        spots = []
        run.w = NS(hero_pos=lambda: (10000, 6500), map_w=20800, map_h=12800)
        run.wave = lambda: wave
        run.spawn_one = lambda i, group, x, y: spots.append((i, math.hypot(x - 10000, y - 6500)))
        for i in (turret, mover) * 20:
            run.queue, run.due = [(i, set())], 0
            run.trickle(0)
        self.assertTrue(all(GT.STATIONARY_DISTANCE[0] - 1 <= d <= GT.STATIONARY_DISTANCE[1] + 1 for i, d in spots if i == turret))
        self.assertTrue(all(d >= GT.K['spawn_distance'][0] - 1 for i, d in spots if i == mover))


class SeasonXV(unittest.TestCase):
    def test_helios_designs_are_known_items_with_the_clients_ids(self):
        # Season Pass XV "Waning Gibbous" (2026-11): the client's game.xml 1.1.116 (drone design 206, P.E.T. type 400, Goliath Plus design 736)
        items = json.loads((ROOT / 'server/data/items.json').read_text(encoding='utf8'))
        client = json.loads((ROOT / 'server/data/client_items.json').read_text(encoding='utf8'))['items']
        recipes = json.loads((ROOT / 'server/data/recipes.json').read_text(encoding='utf8'))['recipes']
        self.assertEqual(items['drone_designs']['drone_designs_drone-goliath-helios'], {'id': 206, 'slot': 'visual'})
        self.assertEqual(items['pet']['designs']['pet_designs_pet-goliath-helios'], 400)
        self.assertEqual(client['ship_goliath-plus_design_goliath-plus-helios']['model'], 736)
        r = recipes['recipe_blueprint-season-goliath-plus-helios']
        self.assertEqual((r['parts'], r['result']), ({'resource_collectable_spvoucher': 10}, {'ship_goliath-plus_design_goliath-plus-helios': 1}))

    def test_reward_track_matches_the_official_window(self):
        # the official window, all 9 pages (player screenshots 2026-11-02): cells that differ from the recorded season XIV
        track = json.loads((ROOT / 'server/data/tickets.json').read_text(encoding='utf8'))['season']['reward']
        cell = lambda t, lv: next(r[1:] for r in track[t] if r[0] == lv - 1)
        self.assertEqual(cell('ext', 1), ['package_seasonpass-gold-giant', 1])       # Giant Gold Pass Reserve
        self.assertEqual(cell('ext', 50), ['equipment_weapon_laser_lf-5-mf', 1])     # LF-5 Mortifer
        self.assertEqual([cell('ext', lv)[1] for lv in (5, 9, 19, 22, 24, 34, 60, 70, 80)], [5000, 500, 8000, 1000, 8000, 5000, 1, 1, 1])
        self.assertEqual([cell('gold', lv)[1] for lv in (14, 19, 34, 36, 44)], [5000, 1500, 5000, 5000, 3000])
        self.assertEqual([cell('free', lv)[1] for lv in (16, 28)], [800, 800])
        self.assertEqual(cell('free', 53), ['package_seasonpass-free', 1])           # Free Pass Reserve


class CalendarRuns(unittest.TestCase):
    def test_november_2026_runs(self):
        import datetime
        import event_calendar as CAL
        at = lambda *a: datetime.datetime(*a).timestamp()
        CAL.configure(['x'])                                           # the real calendar (the shared setup turns events off)
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        self.assertEqual(CAL.period('chromin', at(2026, 11, 3, 12))[0], at(2026, 11, 2, 10))
        self.assertEqual(CAL.period('agatus', at(2026, 10, 29, 12))[0], at(2026, 10, 28))
        self.assertEqual(CAL.period('vortex_of_greed', at(2026, 11, 10, 12))[0], at(2026, 11, 1))
        self.assertIn('recipe_blueprint-chromin-goliath-plus-ullrin', CAL.EVENTS['chromin']['run_recipes']['2026-11-02'])


if __name__ == '__main__':
    unittest.main()
