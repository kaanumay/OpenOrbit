"""Auto Mode (server/pilot): settings cleaning (areas drawn on the map, priority aliens, one status file per slot), the pure decisions with
the drawn areas, priority and ignored targets, the journal's templates and the session curves, and on a real World: the live map in the
status (radar), a target that takes no damage left alone, low HP without a safe zone."""
import json
import os
import sys
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())        # the name record / clan records must not be written to the real folder
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import paths as PTH                       # noqa: E402
import world as world_module              # noqa: E402
from player_profile import Profile        # noqa: E402
from pilot import brain as B, config as C  # noqa: E402
from pilot.stats import Stats, text       # noqa: E402
from pilot.system import Pilot            # noqa: E402
from pilot.tasks import modes as MODES    # noqa: E402
import settings as SET_MODULE               # noqa: E402
import unittest.mock                       # noqa: E402
SET_GET = SET_MODULE.get

PANEL_JS = (ROOT / 'server' / 'panel' / 'ui' / 'pilot.js').read_text(encoding='utf8')


def npc(i, x, y, **kw):
    d = dict(id=i, tip='84', name='Streuner', x=x, y=y, px=x, py=y, engaged=False, aggressive=False, notice=500, fire_range=600,
             hp=800, hp_max=800, ok=True, allowed=True, priority=False)
    d.update(kw)
    return d


def snap(npcs=(), boxes=(), hero=(5000, 5000), safe=()):
    return dict(hero=hero, R=600, hp=1000, hp_max=1000, shield=0, shield_max=0, bounds=(21000, 13100), map=1, in_peace=False,
                npcs=list(npcs), boxes=list(boxes), safe=list(safe), ores=[])


def cfg(**kw):
    c = C.clean({})
    c.update(aliens=[], priority=[], work=None, avoid=[], ignore=set(), ignore_boxes=set())
    c.update(kw)
    return c


class Settings(unittest.TestCase):
    def test_zones_are_cleaned_per_map(self):
        c = C.clean({'zones': {'1': {'work': [9000, 8000, 1000, 2000], 'avoid': [[0, 0, 100, 100], [100, 100, 900, 900], 'x']},
                               '2': {'work': [0, 0, 50, 50]}, 'x': {'work': [0, 0, 1000, 1000]}}})
        self.assertEqual(c['zones'], {'1': {'work': [1000, 2000, 9000, 8000], 'avoid': [[100, 100, 900, 900]]}})

    def test_avoid_areas_are_capped_and_kept_in_the_map(self):
        c = C.clean({'zones': {'1': {'avoid': [[0, 0, 999999, 500]] * 20}}})
        self.assertEqual(len(c['zones']['1']['avoid']), C.MAX_AVOID)
        self.assertEqual(c['zones']['1']['avoid'][0], [0, 0, C.MAP_MAX, 500])

    def test_priority_and_stuck_defaults(self):
        c = C.clean({'priority': {'1': ['71', 84, True]}, 'stuck_sec': 'x'})
        self.assertEqual(c['priority'], {'1': ['71', '84']})
        self.assertEqual(c['stuck_sec'], 20)

    def test_material_boxes_follow_the_cargo_switch_of_older_settings(self):
        self.assertTrue(C.clean({})['boxes']['material'])
        self.assertFalse(C.clean({'boxes': {'cargo': False}})['boxes']['material'])
        self.assertTrue(C.clean({'boxes': {'cargo': False, 'material': True}})['boxes']['material'])

    def test_profiles_keep_the_areas(self):
        c = C.clean({'zones': {'3': {'work': [0, 0, 5000, 5000]}}})
        c = C.profile_action(c, 'save', 'Farm')
        c = C.profile_action(dict(c, zones={}), 'load', 'Farm')
        self.assertEqual(c['zones'], {'3': {'work': [0, 0, 5000, 5000]}})

    def test_one_status_file_per_slot(self):
        a = C.status_path('L', os.path.join('save', 'slots', 'alpha', 'profile.json'))
        b = C.status_path('L', os.path.join('save', 'slots', 'beta', 'profile.json'))
        self.assertNotEqual(a, b)
        self.assertTrue(a.endswith('pilot_status_alpha.json'))


class Decisions(unittest.TestCase):
    def test_target_outside_the_work_area_is_not_taken(self):
        s = snap([npc(1, 5200, 5000), npc(2, 9000, 9000)])
        t = B.pick_target(s, cfg(work=[8000, 8000, 10000, 10000]))
        self.assertEqual(t['id'], 2)

    def test_target_in_an_area_to_avoid_is_not_taken(self):
        s = snap([npc(1, 5200, 5000), npc(2, 7000, 5000)])
        self.assertEqual(B.pick_target(s, cfg(avoid=[[5100, 4900, 5300, 5100]]))['id'], 2)

    def test_priority_alien_first_unless_far_away(self):
        s = snap([npc(1, 5300, 5000), npc(2, 8000, 5000, tip='71', priority=True)])
        self.assertEqual(B.pick_target(s, cfg())['id'], 2)
        s = snap([npc(1, 5300, 5000), npc(2, 15000, 5000, tip='71', priority=True)])
        self.assertEqual(B.pick_target(s, cfg())['id'], 1)

    def test_ignored_alien_is_neither_target_nor_attacker_to_chase(self):
        s = snap([npc(1, 5300, 5000, engaged=True), npc(2, 7000, 5000)])
        kind, it = B.decide(s, cfg(ignore={1}), current_id=1)
        self.assertEqual((kind, it['id']), ('fight', 2))

    def test_hunt_target_before_other_attackers_while_hp_is_high(self):
        """Live test on 2-3 (Quests mode): every alien there is aggressive; the bot fought back one after another and never reached the
        quest's aliens with its HP full."""
        att = npc(1, 5300, 5000, engaged=True, aggressive=True, allowed=False)
        tgt = npc(2, 6500, 5000, tip='25')
        s = snap([att, tgt])
        self.assertEqual(B.decide(s, cfg(), None)[1]['id'], 2)
        self.assertEqual(B.decide(s, cfg(), 2)[1]['id'], 2)
        s['hp'] = 300                                                   # 30 %: still the main target, the attacker fired at on the way
        self.assertEqual(B.decide(s, cfg(), 2)[1]['id'], 2)
        self.assertEqual(B.defend_shot(s, cfg(), tgt, None)['id'], 1)
        self.assertEqual(B.defend_shot(s, cfg(), tgt, None, defend=False)['id'], 2)
        tgt['engaged'] = True                                           # the hunt's own alien attacking: always first
        self.assertEqual(B.decide(s, cfg(), 1)[1]['id'], 2)

    def test_lure_only_when_the_ship_takes_the_immobile_aliens_shots(self):
        """Live check of PR #35: a Mindfire Behemoth (145k a shot) killed a 116k HP ship drawing a Streuner out of its zone; an immobile
        alien attacking the ship is never itself 'drawn out'."""
        boss = npc(9, 10000, 6000, tip='225', static=True, allowed=False, fire_range=1000, damage=145000)
        tgt = npc(1, 10150, 6000)
        s = snap([boss, tgt], hero=(4000, 6000))
        s['statics'] = B.static_zones(s['npcs'], cfg()['threat_margin'])
        self.assertTrue(B.needs_lure(s, cfg(), tgt))
        self.assertFalse(B.can_lure(s, cfg(), tgt))
        self.assertIsNone(B.pick_target(s, cfg()))
        s['hp'], s['hp_max'] = 600000, 600000
        self.assertTrue(B.can_lure(s, cfg(), tgt))
        self.assertEqual(B.pick_target(s, cfg())['id'], 1)
        self.assertFalse(B.needs_lure(s, cfg(), boss))

    def test_pvp_targets_are_hunted_like_aliens(self):
        """A PvP quest: the enemy pilots in the snapshot (act/players.pvp_targets) are the hunt's targets, not the aliens."""
        pilot = npc(7, 5600, 5000, tip='pvp', allowed=True)
        alien = npc(8, 5200, 5000, allowed=False)
        self.assertEqual(B.decide(snap([alien, pilot]), cfg(), None)[1]['id'], 7)

    def test_alien_that_cannot_be_attacked_is_still_a_threat(self):
        s = snap([npc(1, 5300, 5000, engaged=True, ok=False)])
        self.assertEqual(len(B.threats(s, cfg(), None)), 1)

    def test_box_skipped_and_box_in_avoided_area(self):
        boxes = [dict(hash='a', x=5100, y=5000, kind='bonus'), dict(hash='b', x=5400, y=5000, kind='bonus')]
        self.assertEqual(B.pick_box(snap(boxes=boxes), cfg(ignore_boxes={'a'}), [])['hash'], 'b')
        self.assertIsNone(B.pick_box(snap(boxes=boxes), cfg(avoid=[[5000, 4900, 5500, 5100]]), []))

    def test_kite_point_keeps_out_of_an_area_to_avoid(self):
        s = snap([npc(1, 5000, 5000)], hero=(5000, 5100))
        c = cfg(avoid=[[4000, 5000, 6000, 6500]])
        p = B.kite_point(s, c, s['npcs'][0], [])
        self.assertIsNotNone(p)
        self.assertFalse(B.in_rect(p[0], p[1], c['avoid'][0]))

    def test_patrol_stays_in_the_work_area(self):
        s = snap(hero=(2000, 2000))
        w = [10000, 6000, 14000, 9000]
        for _ in range(20):
            x, y = B.roam_point(s, cfg(work=w))
            self.assertTrue(B.in_rect(x, y, w), (x, y))

    def test_away_point_runs_from_the_attackers(self):
        s = snap([npc(1, 5500, 5000, engaged=True)])
        x, y = B.away_point(s, cfg())
        self.assertGreater(B.dist(x, y, 5500, 5000), 4000)
        self.assertIsNone(B.away_point(snap([npc(1, 5500, 5000)]), cfg()))


class Journal(unittest.TestCase):
    def test_templates_format_and_survive_bad_args(self):
        self.assertEqual(text('Flying to {0}.', ['1-3']), 'Flying to 1-3.')
        self.assertEqual(text('Bought {0} {1}', [1]), 'Bought {0} {1}')

    def test_curve_samples_and_thins_out(self):
        st = Stats()
        st.reset(1000.0)
        for i in range(1, 600):
            st.add('kills')
            st.sample(1000.0 + i * 60)
        self.assertLessEqual(len(st.curve), 245)
        self.assertEqual(st.curve[0][0], 0)
        v = st.view(1000.0 + 600 * 60)
        self.assertEqual(v['curve'][-1][1], 599)
        self.assertEqual(v['curve_keys'][0], 'kills')

    def test_every_server_note_is_translated_by_the_panel(self):
        """Each note() template of server/pilot must be listed in pilot.js (PIL_NOTES), else the journal shows English."""
        import re
        notes = set()
        for f in (ROOT / 'server' / 'pilot').rglob('*.py'):
            for m in re.finditer(r"""\.note\(\s*'((?:[^'\\]|\\.)*)'(?:\s+if\s+[^:]+?\s+else\s+'((?:[^'\\]|\\.)*)')?""", f.read_text(encoding='utf8')):
                notes.update(x for x in m.groups() if x)
        self.assertTrue(notes)
        missing = [n for n in notes if "N('%s')" % n.replace("'", "\\'") not in PANEL_JS and 'N("%s")' % n not in PANEL_JS]
        self.assertFalse(missing)


class Live(unittest.TestCase):
    """A real World (no client): the bot's step and its status."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / 'slot').mkdir()
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            entry = json.load(stream)
        self.p = Profile(entry.get('seed'), path=str(self.dir / 'slot' / 'profile.json'))
        self.p.d['position'].update(mapId=1, x=10000, y=6000)
        self.sent = []
        self.w = world_module.World(self.p, self.sent.extend, lambda s: None, 1, None)
        self.w.npcs.clear()
        self.w.boxes.clear()
        self.logs = []
        self._logs, PTH.LOGS = PTH.LOGS, str(self.dir / 'logs')
        self.addCleanup(lambda: setattr(PTH, 'LOGS', self._logs))
        self.pilot = Pilot(SimpleNamespace(profile=self.p, send=lambda *a: None), log=self.logs.append)
        self.pilot.attach(self.w)

    def enable(self, **kw):
        c = C.load(self.pilot.cfg_path)
        c.update(enabled=True, **kw)
        C.save(self.pilot.cfg_path, c)
        self.pilot.tick(time.time())

    def test_status_carries_the_live_map(self):
        n = self.w.spawn_npc_at('84', 11000, 6000)
        self.pilot.tick(time.time())
        st = json.loads(Path(self.pilot.status_file).read_text(encoding='utf8'))
        r = st['radar']
        self.assertEqual(r['map'], 1)
        self.assertEqual((r['hero']['x'], r['hero']['y']), (10000, 6000))
        row = next(a for a in r['npcs'] if a[0] == n.id)
        self.assertEqual(row[1:4], ['84', 11000, 6000])
        self.assertTrue(row[7] & 4 and row[7] & 8)              # attackable and hunted
        self.assertEqual(r['types']['84']['icon'], 'npc_84_icon')
        self.assertTrue(r['portals'] and r['trail'])
        self.assertTrue(Path(self.pilot.status_file).name.startswith('pilot_status_slot'))

    def test_target_without_damage_is_left_alone(self):
        self.enable(stuck_sec=1, kite_min=0.3, kite_max=0.99)
        n = self.w.spawn_npc_at('84', 10300, 6000)
        now = time.time()
        n.invulnerable = None
        self.pilot.step(now)
        self.assertEqual(self.pilot.target, n.id)
        self.pilot.step(now + 0.5)
        self.pilot.step(now + 1.6)                              # no shot hit (the test fires nothing): stuck
        self.assertIn(n.id, self.pilot.ignored)
        self.assertNotEqual(self.pilot.target, n.id)
        self.assertTrue(any('took no damage' in line for line in self.logs))
        self.pilot.step(now + 2.0)
        self.assertNotEqual(self.pilot.target, n.id)

    def test_low_hp_without_safe_zone_flies_away(self):
        self.enable()
        n = self.w.spawn_npc_at('84', 10400, 6000)
        n.engaged = True
        s = self.pilot.act.snapshot(time.time(), self.pilot.hunt_cfg(time.time()))
        s.update(safe=[], in_peace=False, hp=10)
        self.pilot.start(time.time())
        self.pilot.act.last_move = 0
        self.pilot.safety(s, self.pilot.hunt_cfg(time.time()), time.time())
        self.assertEqual(self.pilot.mode, 'flee')
        x, y, _ = self.pilot.act.sent[-1]
        self.assertGreater(B.dist(x, y, 10400, 6000), 3000)

    def test_hunt_mode_fights_the_waves_of_a_gate_entered_by_hand(self):
        """Player report: after entering Devolarium Attack by hand, Hunt mode did not seem to work. Inside any gate the mode's map
        list and alien lists give way to the waves: the bot stays and fights them (it does not take the next wave's portal)."""
        import event_gate as EKP
        EKP.register_npcs(world_module.CFG['types'])
        self.p.d['position'].update(mapId=223, x=10000, y=6000)
        self.w = world_module.World(self.p, self.sent.extend, lambda s: None, 223, None)     # Devolarium Attack's map
        self.w.npcs.clear()
        self.w.hero = world_module.Mover(10000, 6000)
        book = EKP.EventGates(self.p, lambda s: None)
        book.enter('start')
        self.w.gate = EKP.Run(book, self.w, 'start')
        self.pilot.attach(self.w)
        self.enable(mode='hunt', travel=dict(C.load(self.pilot.cfg_path)['travel'], maps=[1]), aliens={'1': ['84']})
        now = time.time()
        for _ in range(60):
            now += 5
            self.w.gate.tick(now)
            if self.w.gate.phase == 'fight' and self.w.npcs:
                break
        else:
            self.fail('Devolarium Attack did not start its first wave within five simulated minutes')
        self.pilot.start(now)
        for _ in range(3):
            now += 1.1
            self.pilot.step(now)
        self.assertIn(self.pilot.target, self.w.npcs)
        self.assertTrue(self.w.npcs[self.pilot.target].tip.startswith('eg_start_'))
        self.assertEqual((self.pilot.mode, self.pilot.errand), ('fight', ''))              # no trip to 1-1, the hunt map of the list

    def test_mines_are_flown_around_and_their_boxes_skipped(self):
        """User report 2026-11-05: Auto Mode flew straight into the map's mines and blew up."""
        import combat_items as CIT
        from pilot import walls as WALLS
        self.enable()
        now = time.time()
        msg = self.w.items.field_mine(11000, 6000, now)               # the map's minefield mine on the way east
        self.w.items.alien_mine('ammunition_mine_acm-01', 12500, 6000, 999, now)
        self.w.items.mines['own'] = dict(loot='ammunition_mine_acm-01', x=13500, y=6000, owner=self.w.hid,
                                         armed_at=now, end_time=now + 60)
        self.w.boxes['b1'] = dict(x=11020, y=6010, tip='BONUS_BOX')
        with unittest.mock.patch('pilot.act.base.SET.get', side_effect=lambda k, *d: False if k == 'own_mine' else SET_GET(k, *d)):
            s = self.pilot.act.snapshot(now, self.pilot.hunt_cfg(now))
        zones = self.pilot.act.zones
        r = CIT.S['mine']['trigger']
        self.assertEqual(sorted((x, y) for x, y, _ in zones), [(11000, 6000), (12500, 6000)])     # own mine harmless (own_mine off)
        self.assertTrue(all(z[2] > r for z in zones))
        self.assertNotIn('b1', [b['hash'] for b in s['boxes']])
        self.assertEqual(s['statics'], ())                            # mines are no alien danger for brain.py
        self.assertFalse(s['clear'](10000, 6000, 14000, 6000))
        self.pilot.act.last_move = 0
        self.pilot.act.move_to(14000, 6000, now)
        pts = [(10000, 6000)] + self.pilot.act.path['all']
        self.assertEqual(pts[-1], (14000, 6000))
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            for mx, my in ((11000, 6000), (12500, 6000)):
                self.assertGreater(WALLS._seg_dist(mx, my, ax, ay, bx, by), r)
        self.assertEqual(msg[0], 'AddMineCommand')

    def station(self, weapon='module_ltm-hr', **kw):
        """A rival clan's built station on 1-3 (Aries), all its satellites armed; the ship west of it -> (Cbs, its centre)."""
        import cbs as CBS
        self.p.d['position'].update(mapId=3, x=5000, y=2442)
        self.w = world_module.World(self.p, self.sent.extend, lambda s: None, 3, None)
        self.w.npcs.clear()
        self.w.boxes.clear()
        c = self.pilot.session.cbs = CBS.Cbs(self.p, None, lambda *a: None)
        self.p.d.setdefault('cbs', {}).setdefault('asteroids', {})['1'] = dict(dict(
            state='built', owner='rival', rival='Nova Raiders', deflector=dict(on=True, sec=3600, closed_until=0, last=time.time()),
            slots={str(k): dict(loot=weapon, level=1, hp=1000000, shield=0) for k in range(2, 10)}), **kw)
        c.world = self.w
        self.pilot.attach(self.w)
        return c, CBS.position(1)

    def test_enemy_station_is_flown_around(self):
        """User report: Auto Mode (Quests mode) flew through the range of an enemy Clan Battle Station."""
        c, (x, y) = self.station()
        self.enable(move_mode='server')
        now = time.time()
        self.w.hero.go(5000, y, 300, now - 60)
        with unittest.mock.patch('cbs.random.random', return_value=0.0):          # every shot in range hits
            self.pilot.act.snapshot(now, self.pilot.hunt_cfg(now))
            self.pilot.act.mode = 'server'
            shots = []
            self.w.hurt_hero = lambda *a, **kw: shots.append(a) or []
            for _ in range(600):
                self.pilot.act.follow(now)
                self.pilot.act.move_to(16000, y, now)
                c.rival_fire(now)
                now += 0.25
        hx, hy = self.w.hero_pos(now)
        self.assertLess(B.dist(hx, hy, 16000, y), 60)                              # got there
        self.assertEqual(shots, [])

    def test_only_stations_that_fire_at_the_ship_are_avoided(self):
        c, (x, y) = self.station()
        now = time.time()
        (zx, zy, r), = c.fire_zones(3, now)
        self.assertEqual((zx, zy), (x, y))
        self.assertGreater(r, 720 + 330)                                           # LTM-HR's range from the satellites, not the centre
        self.assertEqual(c.fire_zones(4, now), [])
        a = c.ast(1)
        for m in a['slots'].values():
            m['hp'] = 0
        self.assertEqual(c.fire_zones(3, now), [])                                 # no weapon left
        self.station(weapon='module_repm-1')
        self.assertEqual(self.pilot.session.cbs.fire_zones(3, now), [])
        self.station(state='building')
        self.assertEqual(self.pilot.session.cbs.fire_zones(3, now), [])
        c, _ = self.station()
        c.shoots_at = lambda a, now=None: False                                    # own clan, same company ...
        self.assertEqual(c.fire_zones(3, now), [])

    def test_nothing_is_taken_inside_an_enemy_stations_range(self):
        c, (x, y) = self.station()
        self.enable(box_radius=20000)
        now = time.time()
        self.w.boxes['b1'] = dict(x=x, y=y + 200, tip='BONUS_BOX')
        n = self.w.spawn_npc_at('84', x, y + 100)
        g = self.p.d['ship']
        g.update(hitMax=9000000, hitPoints=9000000)                                # HP enough for an immobile alien's lure
        cfg_ = self.pilot.hunt_cfg(now)
        s = self.pilot.act.snapshot(now, cfg_)
        self.assertTrue(next(a for a in s['npcs'] if a['id'] == n.id)['allowed'])
        self.assertEqual([b['hash'] for b in s['boxes']], ['b1'])
        self.assertEqual(B.decide(s, cfg_, None), ('roam', None))
        self.pilot.start(now)
        self.pilot.target = n.id                                                   # a target that flew into the range
        self.pilot.step(now)
        self.assertIn(n.id, self.pilot.ignored)
        self.assertIsNone(self.pilot.target)

    def test_without_a_safe_zone_it_goes_back_to_work_sooner(self):
        """Live test, Alpha Gate's last wave: with no safe zone the attackers follow, the robot repairs only between their shots; the bot
        ran for 9 minutes at 54 % and the wave never moved. There it resumes at the flee threshold + AWAY_RESUME."""
        self.enable(flee_hp=25, resume_hp=90)
        self.pilot.start(time.time())
        self.pilot.mode, self.pilot.no_shelter = 'flee', 1
        g = self.p.d['ship']
        g['hitPoints'] = int(g['hitMax'] * 0.55)
        self.pilot.step(time.time())
        self.assertNotIn(self.pilot.mode, ('flee', 'repair'))
        self.pilot.mode, self.pilot.no_shelter = 'flee', None                 # a map with a safe zone: up to resume_hp
        self.pilot.step(time.time() + 1)
        self.assertIn(self.pilot.mode, ('flee', 'repair'))

    def test_fires_the_selected_rocket_in_range_on_its_cooldown(self):
        self.enable(kite_min=0.3, kite_max=0.99, rocket_ammo='ammunition_rocket_r-310')
        self.p.d['ammunition']['ammunition_rocket_r-310'] = 50
        n = self.w.spawn_npc_at('84', 10400, 6000)                          # R-310 reaches 450 (npc.json combat.rocket_ranges)
        now = time.time()
        self.pilot.step(now)
        self.assertEqual(self.p.d['selected']['rocket'], 'ammunition_rocket_r-310')
        self.assertEqual(self.pilot.target, n.id)
        self.assertEqual(self.p.ammo('ammunition_rocket_r-310'), 49)        # one rocket at once
        self.assertGreater(self.w.rocket_ready, now)
        self.pilot.step(now + 0.3)                                          # cooldown: no second rocket
        self.assertEqual(self.p.ammo('ammunition_rocket_r-310'), 49)

    def test_empty_rocket_switches_to_the_other_stock(self):
        self.enable(kite_min=0.3, kite_max=0.99)
        self.p.d['ammunition'].update({'ammunition_rocket_r-310': 0, 'ammunition_rocket_plt-2021': 5})
        self.p.d['selected']['rocket'] = 'ammunition_rocket_r-310'
        self.p.d.setdefault('gameplay', {})['autoChangeAmmo'] = True
        n = self.w.spawn_npc_at('84', 10400, 6000)
        self.pilot.act.fire_rocket(n.id, 400, time.time())
        self.assertEqual(self.p.d['selected']['rocket'], 'ammunition_rocket_plt-2021')
        self.assertEqual(self.p.ammo('ammunition_rocket_plt-2021'), 4)

    def test_new_world_forgets_the_ignored_ids(self):
        self.pilot.ignored[5] = self.pilot.box_ignored['h'] = time.time() + 99
        self.pilot.attach(self.w)
        self.assertEqual((self.pilot.ignored, self.pilot.box_ignored), ({}, {}))

    def test_grind_quest_goal_rotates_the_hunt_maps(self):
        self.pilot.run_mode, self.pilot.quest_maps = 'quest', [1, 2]
        self.pilot.quest_goal = dict(kind='grind')
        self.assertEqual(MODES.leave_empty_sec(self.pilot), self.pilot.cfg['travel']['leave_empty_sec'])
        self.pilot.quest_goal = dict(kind='kill')
        self.assertEqual(MODES.leave_empty_sec(self.pilot), 0)

    def test_box_timer_restarts_while_the_ship_gets_closer(self):
        p, t = self.pilot, 1000.0
        self.assertFalse(p.track_box('b', 3000, t))
        self.assertFalse(p.track_box('b', 1500, t + 19))                   # closer: the timer restarts
        self.assertFalse(p.track_box('b', 1450, t + 38))
        self.assertTrue(p.track_box('b', 1450, t + 60))                    # no progress for BOX_SEC: skipped
        self.assertIn('b', p.box_ignored)

    def test_panel_save_does_not_revive_a_bot_that_just_stopped(self):
        import unittest.mock as mock
        sys.path.insert(0, str(ROOT / 'server' / 'panel'))
        import pilot_panel as PP
        path = self.pilot.cfg_path
        C.save(path, dict(C.load(path), enabled=True))
        real = PP.merge

        def merge_after_stop(cur, patch):                                   # the bot stops itself between the panel's read and write
            C.save(path, dict(C.load(path), enabled=False))
            return real(cur, patch)
        with mock.patch.object(PP, '_cfg_path', lambda slot=None: path), mock.patch.object(PP, '_slot', lambda slot=None: 'test'), mock.patch.object(PP, 'merge', merge_after_stop):
            PP.post('/api/pilot', dict(config=dict(flee_hp=30)))
        c = C.load(path)
        self.assertEqual((c['enabled'], c['flee_hp']), (False, 30))

    def test_assembly_materials_without_the_other_cargo_boxes(self):
        """User request: always collect the Assembly's materials, leave the ore boxes alone (or the other way round)."""
        self.w.boxes.update(ore=dict(x=10100, y=6000, tip='FROM_SHIP', contents={'0': 5}),
                            mixed=dict(x=10200, y=6000, tip='FROM_SHIP', contents={'0': 5}, extra={'resource_collectable_bifenon': 1}),
                            ammo=dict(x=10150, y=6000, tip='FROM_SHIP', contents={'0': 5}, extra={'ammunition_laser_ucb-100': 1}),
                            own=dict(x=10300, y=6000, tip='MUCOSUM', contents={}, extra={'resource_collectable_mucosum': 1}))

        def taken(**boxes):
            self.enable(boxes=dict(bonus=False, event=False, **boxes))
            c = self.pilot.hunt_cfg(time.time())
            s = self.pilot.act.snapshot(time.time(), c)
            return {b['hash'] for b in s['boxes'] if B.pick_box(dict(s, boxes=[b]), c, [])}
        self.assertEqual(taken(cargo=False, material=True), {'mixed', 'own'})
        self.assertEqual(taken(cargo=True, material=False), {'ore', 'mixed', 'ammo'})
        self.assertEqual(taken(cargo=False, material=False), set())

    def test_cargo_sold_on_the_spot_with_the_trade_drone(self):
        import combat_items as CIT
        import extras as EX
        from pilot.tasks import economy as ECON
        self.p.add_ores({0: 40, 1: 20})
        self.assertFalse(self.w.at_trade())
        trips = []
        self.pilot.act.go_to_station = lambda now, maps=None: trips.append(1) or 'moving'
        ore = dict(self.pilot.cfg['ore'], sell=True, sell_free=self.p.cargo_free())
        left = [2]                                                               # uses of the HM-7: one per ore
        with unittest.mock.patch.object(EX, 'owned', lambda p, loot: loot == CIT.HM7), \
                unittest.mock.patch.object(EX, 'uses', lambda p, loot: left[0]), \
                unittest.mock.patch.object(EX, 'use', lambda p, loot: left.__setitem__(0, left[0] - 1) or left[0]):
            self.enable(ore=dict(ore, drone=False))
            self.assertEqual(ECON.sell_goal(self.pilot, None, time.time()), 'sell')      # off: the trip to the base
            self.enable(ore=dict(ore, drone=True))
            before = self.p.d['pilot']['credits']
            self.assertIsNone(ECON.sell_goal(self.pilot, None, time.time()))
            self.assertEqual((self.p.ore_count(0), self.p.ore_count(1), left[0], len(trips)), (0, 0, 0, 1))
            self.assertGreater(self.p.d['pilot']['credits'], before)
            self.p.add_ores({0: 100})
            self.pilot.sell_block = 0.0
            self.assertEqual(ECON.sell_goal(self.pilot, None, time.time()), 'sell')      # used up: the trip again
            self.assertEqual(self.p.ore_count(0), 100)

    def test_steal_quest_collects_cargo_boxes(self):
        p = self.pilot
        p.run_mode = 'quest'
        p.quest_goal = dict(kind='pvp', box='steal', pvp=None, action='', name='x', maps=None)
        p.quest_rules = dict(forbid=(), no_laser=False, no_rocket=False, no_death=False)
        cfg = p.hunt_cfg(time.time())
        self.assertTrue(cfg['boxes']['cargo'])
        self.assertNotIn('steal', cfg['boxes'])

    def test_no_rocket_out_of_range_or_when_switched_off(self):
        self.enable(rockets=False)
        self.p.d['ammunition']['ammunition_rocket_r-310'] = 50
        self.p.d['selected']['rocket'] = 'ammunition_rocket_r-310'
        self.w.spawn_npc_at('84', 10500, 6000)
        self.pilot.step(time.time())
        self.assertEqual(self.p.ammo('ammunition_rocket_r-310'), 50)
        self.assertFalse(self.pilot.act.fire_rocket(1, 5000, time.time()))

    def test_box_is_taken_only_once_the_ship_is_on_it(self):
        """User report: the box vanished while the ship was still flying to it (the server hands a box over within 250)."""
        self.enable(move_mode='server', roam=False)
        self.w.drop_box('BONUS_BOX', 10600, 6000, world_module.CFG['bonus_boxes'][0], None)
        h = next(iter(self.w.boxes))
        now = time.time()
        self.pilot.step(now)
        self.assertEqual(self.pilot.mode, 'box')
        self.assertIsNone(self.w.collect_wish)
        x, y, _ = self.pilot.act.sent[-1]
        self.assertEqual((x, y), (10600, 6000))                      # flies onto the box
        mid = (self.w.hero.t0 + self.w.hero.t1) / 2 + 0.25 * (self.w.hero.t1 - self.w.hero.t0)
        self.assertLess(B.dist(*self.w.hero_pos(mid), 10600, 6000), 250)
        self.pilot.step(mid)                                         # within 250 but still flying: not asked for yet
        self.assertIn(h, self.w.boxes)
        self.assertIsNone(self.w.collect_wish)
        end = self.w.hero.t1 + 0.01
        self.pilot.step(end)                                         # on the box: asked for (World.collect reads the real clock,
        if h in self.w.boxes:                                        # so here it waits as the wish the world loop hands over)
            self.assertEqual(self.w.collect_wish[0], h)
            self.w.collect_tick(end)
        self.assertNotIn(h, self.w.boxes)

    def test_stays_on_an_opening_booty_box(self):
        """User report 2026-11-07: Auto Mode took booty boxes while moving; moving off cancels the opening, so it waits on the box."""
        self.enable(move_mode='server', roam=False)
        self.w.boxes['bx'] = dict(x=10000, y=6000, tip='PIRATE_BOOTY')
        self.w.opening = {'h': 'bx', 'end_time': time.time() + 3}
        n = self.w.spawn_npc_at('84', 10600, 6000)                 # a target in sight: it would fly to it
        self.pilot.act.sent.clear()
        self.pilot.step(time.time())
        self.assertEqual(self.pilot.mode, 'box')
        self.assertNotEqual(self.pilot.target, n.id)
        self.assertFalse(self.pilot.act.sent)                        # no move order

    def test_journal_keeps_template_and_args(self):
        self.enable()
        self.pilot.step(time.time())
        t, key, args = self.pilot.stats.journal[0]
        self.assertEqual((key, args), ('Started in {0} mode.', ['hunt']))



def cond(cid, kind, target=1, matches=(), subs=()):
    """A quest condition element of quests.json's tree (subs: [(type, matches)])."""
    sub = [dict(id=0, type=t, targetValue=0, mandatory=True, matches=list(m), subConditions=[], state={}) for t, m in subs]
    return {'condition': dict(id=cid, type=kind, targetValue=target, mandatory=True, matches=list(matches), subConditions=sub, state={}),
            'questCase': {'id': 0, 'modifier': []}}


class QuestMode(Live):
    """Quests mode on a real World and the real quest book: only the quest's aliens are hunted, ordered steps, coordinates, distance,
    timed quests first, the quests' restrictions, taking a quest within the slot limit."""

    def setUp(self):
        super().setUp()
        import quest as QU
        self.QU = QU
        self.book = QU.Quests(self.p, log=lambda *a: None)
        self.book.map_id = 1
        self.pilot.session.quest = self.book
        self.p.d['quests'] = {'active': {}, 'done': []}
        self.p.d['pilot']['factionId'] = 1                                       # MMO: 1-1 is its own map
        self.added = []
        self.addCleanup(lambda: [QU.QUESTS.pop(q, None) for q in self.added])
        self.t = time.time()

    def quest(self, qid, *conds, ordered=False, **kw):
        self.QU.QUESTS[qid] = dict(name='Q%d' % qid, kinds=[2], level=1, previous=[], rewards=[], priority=0, icon=0,
                                  root=dict(id=qid, ordered=ordered, mandatoryCount=0, modifier=list(conds)), **kw)
        self.added.append(qid)
        self.p.d['quests']['active'][str(qid)] = {}

    def step(self, dt=1.1):
        self.t += dt
        self.pilot.step(self.t)

    def test_only_the_quests_aliens_are_hunted(self):
        """User report: in Quests mode the bot also destroyed aliens the quest does not ask for."""
        self.quest(990001, cond(1, 6, 5, ['2'], [(77, ['@1-1'])]))               # 5 Lordakia on 1-1
        self.enable(mode='quest', kite_min=0.3, kite_max=0.99)
        near = self.w.spawn_npc_at('84', 10300, 6000)                            # a Streuner right next to the ship
        lord = self.w.spawn_npc_at('71', 11500, 6000)
        self.step()
        self.assertEqual(self.pilot.quest_goal['kind'], 'kill')
        self.assertEqual(self.pilot.target, lord.id)
        lord.alive = False
        self.step()
        self.assertNotEqual(self.pilot.target, near.id)

    def test_a_cargo_box_quest_takes_the_quickest_aliens_and_no_bonus_box(self):
        """User report ("The Duke's Lair", 25 cargo boxes on X-6): the bot attacked everything, Cubikons included, and kept leaving for
        bonus boxes."""
        self.quest(990009, cond(1, 51, 25, (), [(77, ['@1-1'])]))
        self.enable(mode='quest', kite_min=0.3, kite_max=0.99)
        cubikon = self.w.spawn_npc_at('80', 10300, 6000)
        plagued = self.w.spawn_npc_at('252', 10300, 6100)                        # leaves no cargo box
        kristallin = self.w.spawn_npc_at('78', 14000, 6000)
        self.w.drop_box('BONUS_BOX', 10200, 6000, {}, None)
        self.step()
        self.assertEqual((self.pilot.mode, self.pilot.target), ('fight', kristallin.id))
        self.assertTrue(self.pilot.cfg['boxes']['bonus'])                        # the player's setting is untouched
        s = self.pilot.act.snapshot(self.t, self.pilot.hunt_cfg(self.t))
        self.assertEqual({n['id'] for n in s['npcs'] if n['allowed']}, {cubikon.id, kristallin.id})
        blacklight = self.w.spawn_npc_at('221', 14000, 7000)                      # only Assembly materials: a cargo box all the same
        self.assertTrue(self.pilot.act.leaves_cargo(blacklight))
        self.assertFalse(self.pilot.act.leaves_cargo(plagued))

    def test_a_goal_without_aliens_hunts_nothing_but_fights_back(self):
        self.quest(990002, cond(1, 3, 600000))                                   # spend 10 minutes
        self.enable(mode='quest', roam=False)
        n = self.w.spawn_npc_at('84', 10300, 6000)
        self.step()
        self.assertEqual(self.pilot.quest_goal['kind'], 'stay')
        self.assertIsNone(self.pilot.target)
        n.engaged = True
        self.step()
        self.assertEqual(self.pilot.target, n.id)

    def test_ordered_steps_and_a_coordinate(self):
        """An ordered quest: fly to a coordinate of 1-1 first (only that step is open), then the aliens."""
        self.quest(990003, cond(1, 34, 1, ['@1-1'], [(11, ['12000', '6500', '500'])]), cond(2, 6, 3, ['2'], [(77, ['@1-1'])]), ordered=True)
        self.enable(mode='quest', roam=False)
        lord = self.w.spawn_npc_at('71', 10300, 6000)
        self.step()
        g = self.pilot.quest_goal
        self.assertEqual((g['kind'], g['point']), ('point', (12000, 6500, 500)))
        self.assertEqual(self.pilot.mode, 'quest_point')
        self.assertNotEqual(self.pilot.target, lord.id)                          # the kill step is not open yet
        self.assertEqual(self.pilot.act.sent[-1][:2], (12000, 6500))
        self.book.event('pos', x=12010, y=6490, map=1)                           # World.ach_tick's position event on the point
        self.step()
        self.assertEqual(self.pilot.quest_goal['kind'], 'kill')
        self.assertEqual(self.pilot.target, lord.id)

    def test_distance_goal_patrols(self):
        self.quest(990004, cond(1, 13, 15000))
        self.enable(mode='quest', roam=False)
        self.step()
        self.assertEqual(self.pilot.quest_goal['kind'], 'travel')
        self.assertEqual(self.pilot.mode, 'roam')
        self.assertTrue(self.pilot.act.sent)
        self.book.event('distance', count=15000)
        self.assertNotIn('990004', self.p.d['quests']['active'])                 # done (no return to the giver in it)

    def test_quest_maps_of_the_own_company_first(self):
        """User report: an EIC / VRU pilot's quest was played on the MMO maps (the lowest map ids)."""
        import map_links as H
        from pilot.tasks import travel as TRAVEL
        self.p.d['pilot'].update(level=20)
        self.pilot.act.travel_to = lambda dest, now: 'moving'                    # this World has only 1-1's portals
        self.quest(990130, cond(1, 6, 5, ['2'], [(77, ['@any X-3'])]))
        self.enable(mode='quest')
        for company, own in ((1, '1-3'), (2, '2-3'), (3, '3-3')):
            self.p.d['pilot']['factionId'] = company
            for here in (1, 3, 5, 9, 16):                                        # on another company's X-3 too
                self.pilot.hunt_map = None
                self.w.map_id = here
                goal = self.pilot.act.quest_goal(990130)
                self.pilot.quest_goal, self.pilot.quest_maps = goal, goal['maps']
                self.assertEqual(H.name(goal['maps'][0]), own)
                TRAVEL.goal(self.pilot, {'map': here}, self.t)
                self.assertEqual(H.name(self.pilot.hunt_map), own, (company, here))
            goal = self.pilot.act.cond_goal(cond(1, 34, 1, ['@any X-3'])['condition'])
            self.assertEqual([H.name(m) for m in goal['maps']], [own])           # a map to visit

    def test_another_companys_map_when_the_quest_needs_it(self):
        from pilot.tasks import travel as TRAVEL
        self.p.d['pilot'].update(level=20, factionId=2)
        self.pilot.act.travel_to = lambda dest, now: 'moving'
        self.quest(990131, cond(1, 6, 5, ['2'], [(77, ['@1-3'])]))
        self.enable(mode='quest')
        self.w.map_id = 5
        goal = self.pilot.act.quest_goal(990131)
        self.pilot.quest_goal, self.pilot.quest_maps = goal, goal['maps']
        TRAVEL.goal(self.pilot, {'map': 5}, self.t)
        self.assertEqual(self.pilot.hunt_map, 3)

    def test_a_new_quest_goal_chooses_its_map_again(self):
        self.quest(990132, cond(1, 6, 5, ['2'], [(77, ['@1-1'])]))
        self.enable(mode='quest')
        self.pilot.hunt_map = 3                                                  # the last goal's map
        from pilot.tasks import quests as QUESTS
        self.pilot.quest_at = 0.0
        QUESTS.update(self.pilot, self.t)
        self.assertIsNone(self.pilot.hunt_map)
        self.pilot.hunt_map = 1
        QUESTS.update(self.pilot, self.t + 2)                                    # the same goal: kept
        self.assertEqual(self.pilot.hunt_map, 1)

    def test_the_quest_against_the_clock_first(self):
        self.quest(990005, cond(1, 6, 5, ['2'], [(77, ['@1-1'])]))
        self.quest(990006, cond(1, 13, 5000), duration_sec=600)
        self.p.d['quests']['active']['990006'] = {self.QU.START: time.time()}
        self.enable(mode='quest')
        self.step()
        self.assertEqual(self.pilot.quest_goal['qid'], 990006)

    def test_the_players_order_goes_first(self):
        """User request: numbered quests; the first of the list that can be played, a finished one keeps its place."""
        for qid in (990140, 990141, 990142):
            self.quest(qid, cond(1, 13, 5000))
        self.quest(990143, cond(1, 13, 5000), duration_sec=600)
        self.p.d['quests']['active']['990143'] = {self.QU.START: self.t}
        self.enable(mode='quest', quests=dict(order=[990142, 990141]))
        self.step()
        self.assertEqual(self.pilot.quest_goal['qid'], 990142)                   # before the quest against the clock too
        del self.p.d['quests']['active']['990142']
        self.step()
        self.assertEqual(self.pilot.quest_goal['qid'], 990141)
        self.assertEqual(self.pilot.cfg['quests']['order'], [990142, 990141])
        self.p.d['quests']['active']['990142'] = {}                              # taken again: first again
        self.step()
        self.assertEqual(self.pilot.quest_goal['qid'], 990142)
        for qid in ('990141', '990142'):
            del self.p.d['quests']['active'][qid]
        self.step()
        self.assertEqual(self.pilot.quest_goal['qid'], 990143)                   # none of the list left: the usual order

    def test_the_players_quest_maps(self):
        """User request: where to play a quest that names no map, or several; never a map where it does not count."""
        self.p.d['pilot'].update(level=20)
        trips = []
        self.pilot.act.travel_to = lambda dest, now: trips.append(dest) or 'moving'
        self.quest(990150, cond(1, 6, 5, ['2'], [(77, ['@1-1', '@1-3'])]))
        self.enable(mode='quest', quests=dict(maps=[5, 3]))                      # 2-1: not one of the quest's maps
        self.step()
        self.assertEqual(trips[-1:], [3])
        self.enable(mode='quest', quests=dict(maps=[1]))                         # changed while running
        self.pilot.cfg_mtime = None
        self.pilot.tick(self.t)
        self.step()
        self.assertEqual(self.pilot.hunt_map, 1)
        del self.p.d['quests']['active']['990150']
        self.quest(990151, cond(1, 55, 5))                                       # bonus boxes, no map named
        self.enable(mode='quest', quests=dict(maps=[3]))
        self.pilot.cfg_mtime = None
        self.pilot.tick(self.t)
        self.step()
        self.assertEqual((self.pilot.quest_goal['kind'], trips[-1]), ('boxes', 3))

    def test_restrictions(self):
        """A forbidden alien is never fired at, even when it attacks; forbidden rockets are not fired; a quest that fails on death
        flees at half the HP."""
        self.quest(990007, cond(1, 6, 5, ['2'], [(77, ['@1-1'])]),
                   failed=[{'type': 'kills', 'npc': [1]}, {'type': 'ammunition', 'ammo_class': '2'}, {'type': 'death'}])
        self.enable(mode='quest', kite_min=0.3, kite_max=0.99, flee_hp=20)
        bad = self.w.spawn_npc_at('84', 10300, 6000)
        bad.engaged = True
        self.step()
        self.assertNotEqual(self.pilot.target, bad.id)
        lord = self.w.spawn_npc_at('71', 10500, 6000)
        self.step()
        self.assertEqual(self.pilot.target, lord.id)
        cfg = self.pilot.hunt_cfg(self.t)
        self.assertFalse(cfg['rockets'] or cfg['launcher'])
        self.assertGreaterEqual(cfg['flee_hp'], 50)

    def test_takes_a_playable_quest_within_the_slot_limit(self):
        self.enable(mode='quest', quests=dict(accept=True, qid=0, then='stop'))
        self.w.near_giver = True
        qid = self.pilot.act.accept_quest()
        self.assertIsNotNone(qid)
        d = self.QU.QUESTS[qid]
        self.assertIn(d['kinds'], ([1], [2]))
        self.assertFalse(d.get('duration_sec'))
        self.assertTrue(self.pilot.act.playable(qid))
        self.assertNotIn(28, [c['type'] for c in self.QU.conditions(d['root'])])       # no PvP quest
        for i in range(10):                                                         # every slot taken
            self.quest(990100 + i, cond(1, 13, 5000))
        self.assertEqual(self.book.free_slots(), 0)
        self.assertIsNone(self.pilot.act.accept_quest())

    def only(self, *qids):
        """Leaves only these quests in the book, offered now, none of them accepted."""
        QU = self.QU
        for p in (unittest.mock.patch.dict(QU.QUESTS, {q: QU.QUESTS[q] for q in qids}, clear=True),
                  unittest.mock.patch.object(QU, 'offered', lambda now=None: set(qids))):
            p.start()
            self.addCleanup(p.stop)
        self.p.d['quests']['active'].clear()
        self.w.near_giver = True

    def periodic(self):
        """A main quest, a level-pool daily (24 h), a weekly, a special quest with an open event, one with a 3-minute limit, one that
        fails on damaging a pilot and a challenge, all flying a distance (the types and pools of quest_extras.json)."""
        fly = cond(1, 13, 5000)
        for qid, kw in ((990200, {}), (990201, dict(pool={'type': 'daily', 'level': 3}, duration_sec=86400)),
                        (990202, dict(pool={'type': 'weekly', 'difficulty': 0})), (990203, dict(event=['x'], repeat='daily')),
                        (990204, dict(event=['x'], repeat='event', duration_sec=180)),
                        (990205, dict(event=['x'], repeat='daily', failed=[{'type': 'player_damage'}])), (990206, dict(challenge=True))):
            self.quest(qid, fly, **kw)
        for qid, kind in ((990201, 3), (990202, 6), (990203, 5), (990204, 5), (990205, 5), (990206, 4)):
            self.QU.QUESTS[qid]['kinds'] = [kind]
        p = unittest.mock.patch.object(self.QU, 'event_open', lambda q, now=None: True)
        p.start()
        self.addCleanup(p.stop)
        self.only(*range(990200, 990207))

    def active(self):
        return sorted(int(q) for q in self.p.d['quests']['active'])

    def test_daily_weekly_and_special_quests_are_taken_when_ticked(self):
        """User report: the bot never took a daily, weekly or special quest."""
        self.periodic()
        for ticked, qids in (((), [990200]), (('daily',), [990200, 990201]), (('weekly',), [990200, 990202]), (('event',), [990200, 990203]),
                             (('daily', 'weekly', 'event'), [990200, 990201, 990202, 990203])):
            with self.subTest(ticked=ticked):
                self.p.d['quests']['active'].clear()
                self.enable(mode='quest', quests=dict(dict.fromkeys(ticked, True), accept=True, accept_count=20, then='stop'))
                self.pilot.quest_at = self.pilot.quest_block = 0.0
                self.step()
                self.assertEqual(self.active(), qids)

    def test_daily_quests_go_first_and_only_once_a_day(self):
        self.periodic()
        self.enable(mode='quest')
        every = ('event', 'weekly', 'daily')
        self.assertEqual([self.pilot.act.accept_quest(every) for _ in range(5)], [990201, 990202, 990203, 990200, None])
        del self.p.d['quests']['active']['990201']
        self.p.d['quests'].setdefault('period', {})['990201'] = self.QU.period_key(990201)      # done today
        self.assertIsNone(self.pilot.act.accept_quest(every))

    def test_special_quests_use_their_own_slots(self):
        """quest.Quests.free_slots: the normal slots full, a special quest is still taken (and the mode does not end)."""
        self.periodic()
        with unittest.mock.patch.object(self.QU.SET, 'get', lambda k: 0 if k == 'max_quests' else SET_GET(k)):
            self.enable(mode='quest', quests=dict(accept=True, daily=True, event=True, accept_count=20, then='stop'))
            self.step()
            self.assertEqual(self.active(), [990203])

    def test_real_daily_quests_are_playable(self):
        """The quests of quest_extras.json themselves: 'Hunt UberKristallin' and a level-3 daily with the 24-hour condition."""
        self.p.d['pilot']['level'] = 20
        self.enable(mode='quest')
        self.only(300010, 311004)
        self.assertEqual({self.pilot.act.accept_quest(['daily']) for _ in range(2)}, {300010, 311004})
        self.assertIsNone(self.pilot.act.accept_quest())

    def test_a_weekly_gate_quest_needs_a_gate_the_bot_can_build(self):
        """'Combat in the Alpha Gate' of quest_extras.json: taken only when the Galaxy gate settings let the bot build the gate."""
        self.p.d['pilot']['level'] = 20
        self.enable(mode='quest')
        self.only(606000)
        self.pilot.act.gate_ok = lambda key: False
        self.assertIsNone(self.pilot.act.accept_quest(['weekly']))
        self.pilot.act.gate_ok = lambda key: key == 'alpha'
        self.assertEqual(self.pilot.act.accept_quest(['weekly']), 606000)
        self.assertEqual(self.pilot.act.quest_goal()['gate'], 'alpha')

    def test_chosen_challenge_done_ends_the_mode_as_done(self):
        """Live test: a challenge done goes to its score, not the done list; the bot said "no longer accepted"."""
        self.quest(990010, cond(1, 13, 100))
        self.QU.QUESTS[990010].update(kinds=[4], challenge=True)
        self.enable(mode='quest', quests=dict(qid=990010, accept=False, then='stop'))
        self.step()
        self.book.event('distance', count=100)
        self.pilot.event('quest', {'id': 990010})                    # game.ach_event's 'quest' event (Quests.complete)
        self.assertNotIn('990010', self.p.d['quests']['active'])
        self.step()
        self.assertTrue(any('quest_done' in line for line in self.logs))

    def test_conditions_the_bot_plays_and_the_ones_it_cannot(self):
        act = self.pilot.act
        g = act.cond_goal(cond(1, 67, 10, ['resource_ore_prometium'])['condition'])
        self.assertEqual(g['kind'], 'ore')
        self.assertIn(1, g['maps'])
        self.assertIsNone(act.cond_goal(cond(1, 67, 10 ** 6, ['resource_ore_palladium'])['condition']))     # more than the cargo holds
        self.assertIsNone(act.cond_goal(cond(1, 28, 3, ['0', '0'])['condition']))                          # PvP
        self.assertTrue(act.cond_goal(cond(1, 13, 100, (), [(19, ['5'])])['condition'])['radiation'])      # in the radiation zone
        self.assertIsNone(act.cond_goal(cond(1, 13, 100, (), [(19, ['4'])])['condition']))                 # cloaked, no cloak CPU
        self.assertIsNone(act.cond_goal(cond(1, 3, 100, (), [(19, ['7'])])['condition']))                  # HP below a tenth
        self.assertEqual(act.cond_goal(cond(1, 29, 100, ['0', '0'])['condition'])['kind'], 'grind')        # damage any alien
        self.assertEqual(act.cond_goal(cond(1, 55, 3)['condition'])['box'], 'bonus')


class QuestReach(QuestMode):
    """The quest kinds added for every main quest: routes through the pirate / Blacklight maps and LoW, loot by harvest / refining /
    drops, galaxy gates (built with spins), PvP against the player bots, one-off actions, radiation and death."""

    def test_routes_through_the_pirate_and_blacklight_maps(self):
        from pilot.act import travel as T
        self.p.d['pilot']['level'] = 20
        self.assertEqual(T._route(1, 92, 1, 20, False, False)[-3:], (29, 91, 92))           # 4-5 -> 5-1 -> 5-2
        self.assertIsNone(T._route(1, 94, 1, 20, False, False))                             # 5-4: a Silver Booty Key
        self.assertEqual(T._route(1, 94, 1, 20, True, False)[-2:], (92, 94))
        self.assertEqual(T._route(93, 92, 1, 20, False, False)[:3], (93, 16, 17))            # one way: round through 4-4
        self.assertEqual(T._route(1, 306, 1, 20, False, False)[-2:], (20, 306))              # 1-8 -> BL-1
        self.assertIsNone(T._route(1, 307, 1, 20, False, False))                            # BL-2: level 24 for MMO
        self.assertEqual(T._route(1, 200, 1, 20, False, False)[-2:], (3, 200))               # LoW from 1-3
        self.assertIsNone(T._route(200, 1, 1, 20, False, False))                            # left only by finishing it
        self.p.d.setdefault('resources', {})
        self.assertEqual(self.pilot.act.keys(), self.p.resource('resource_booty-key-silver')
                         + self.p.resource('resource_collectable_darksilver-coin') // 25)

    def test_routes_avoid_other_companies_maps_at_the_same_length(self):
        import map_links as H
        from pilot.act import travel as T
        self.assertEqual(T._route(29, 5, 2, 20, False, False), (29, 21, 16, 14, 8, 6, 5))    # EIC: 4-5 -> 2-5, not 1-5
        self.assertEqual(T._route(13, 9, 3, 20, False, False), (13, 15, 12, 10, 9))          # VRU: 4-1 -> 4-3, not 1-4
        for c, home in ((1, 1), (2, 5), (3, 9)):                                             # to the own quest giver and back
            for m in T.ROUTE_MAPS:
                if m != T.LOW and not T.foreign(m, c):
                    for a, b in ((m, home), (home, m)):
                        r = T._route(a, b, c, 30, False, False) or ()
                        self.assertFalse([H.name(x) for x in r if T.foreign(x, c)], (c, H.name(a), H.name(b)))

    def test_loot_by_harvest_refining_or_drops(self):
        self.p.d['pilot']['level'] = 20
        act = self.pilot.act
        g = act.cond_goal(cond(1, 67, 50, ['resource_ore_prometid'])['condition'])
        self.assertEqual((g['kind'], g['harvest'], g['refine']), ('ore', [0, 1], 4))        # Prometium + Endurium, refined
        self.assertIn(1, g['maps'])
        g = act.cond_goal(cond(1, 67, 50, ['resource_collectable_prismatium'])['condition'])
        self.assertEqual((g['kind'], g['box']), ('kill', 'material'))                       # Kristallin / Kristallon Prismatium boxes
        self.assertIn('78', g['aliens'])
        g = act.cond_goal(cond(1, 67, 5, ['resource_ore_promerium'])['condition'])
        self.assertEqual(g['kind'], 'kill')                                                  # no Xenomit to refine with: bosses' cargo
        self.assertEqual(act.refine(4), 0)                                                   # no shop in this session: nothing

    def test_refining_counts_for_the_quest(self):
        import shop as SH
        self.pilot.session.shop = SH.Shop(self.p, {}, log=lambda *a: None)
        self.pilot.session.shop.ore_pack = lambda ores: ('OrePack', {})
        self.pilot.session.shop.quest = lambda kind, **kw: self.book.event(kind, **kw)
        self.quest(990020, cond(1, 67, 2, ['resource_ore_prometid']))
        self.p.add_ores({0: 40, 1: 20})
        self.assertEqual(self.pilot.act.refine(4), 2)
        self.assertNotIn('990020', self.p.d['quests']['active'])                            # 2 Prometid: done

    def test_gate_goals(self):
        self.p.d['pilot']['level'] = 20
        act = self.pilot.act
        self.assertIsNone(act.cond_goal(cond(1, 80, 1, ['1', 'ALPHA', '51'])['condition']))  # no gate book: cannot be played
        act.gate_ok = lambda key: key == 'alpha'
        g = act.cond_goal(cond(1, 80, 1, ['1', 'ALPHA', '51'])['condition'])
        self.assertEqual((g['kind'], g['gate']), ('gate', 'alpha'))
        g = act.cond_goal(cond(1, 6, 3, ['12'])['condition'])                               # Protegit: only in the gates' waves
        self.assertEqual((g['kind'], g['gate']), ('gate', 'alpha'))
        g = act.cond_goal(cond(1, 6, 3, ['44'], [(77, ['@LoW'])])['condition'])              # a LoW alien on LoW
        self.assertEqual((g['kind'], g['maps']), ('kill', [200]))

    def test_starter_gate_is_a_quest_goal(self):
        """Devolarium Attack is no Galaxy gate mode gate (no generator parts; its portal is on X-1 only while quest 20012 runs): the
        Auto Mode page sends the player to Quests mode, whose FINISH_STARTER_GATE goal flies there and enters it."""
        g = self.pilot.act.cond_goal(cond(1, 68, 1)['condition'])
        self.assertEqual((g['kind'], g['gate'], g['maps']), ('egate', 'start', [self.pilot.act.home_map()]))
        self.assertIn('Devolarium Attack, the starter gate, is played by Quests mode', PANEL_JS)

    def test_gate_is_built_with_spins_within_the_budget(self):
        import galaxy_gates as GG
        from pilot.tasks import gates as GATES
        self.pilot.session.gates = GG.Gates(self.p, log=lambda *a: None)
        self.p.d['pilot']['uridium'] = 10 ** 7
        self.enable(gates=dict(key='alpha', min_lives=1, life_budget=0, build_budget=0, repeat=False, then='stop'))
        self.assertFalse(GATES.build(self.pilot, 'alpha'))                                  # no budget, no free energy: no spin
        self.assertEqual(self.p.d['pilot']['uridium'], 10 ** 7)
        self.enable(gates=dict(key='alpha', min_lives=1, life_budget=0, build_budget=10 ** 7, repeat=False, then='stop'))
        self.assertTrue(GATES.build(self.pilot, 'alpha'))
        spent = 10 ** 7 - self.p.d['pilot']['uridium']
        self.assertGreater(spent, 0)
        self.assertEqual(self.pilot.stats['spent_uridium_build'], spent)

    def test_gate_left_once_its_lives_fall_to_the_limit(self):
        """User request: a ship not strong enough for a gate does not burn every life; at leave_lives the mode goes on with 'then'."""
        import galaxy_gates as GG
        from pilot.tasks import gates as GATES
        self.pilot.session.gates = GG.Gates(self.p, log=lambda *a: None)
        G = self.pilot.session.gates.gate('alpha')
        G.update(parts=list(range(GG.GATES['alpha']['part'])), ready=True, hp=2, wave=3)
        self.enable(mode='gate', gates=dict(key='alpha', min_lives=0, life_budget=0, build_budget=0, leave_lives=2, repeat=False, then='hunt'))
        self.pilot.start(time.time())
        s = self.pilot.act.snapshot(time.time(), self.pilot.hunt_cfg(time.time()))
        GATES.goal(self.pilot, s, time.time())
        self.assertEqual(self.pilot.run_mode, 'hunt')
        self.assertTrue(any('gate_lives_low' in line for line in self.logs))
        self.assertEqual((G['ready'], G['hp'], G['wave']), (True, 2, 3))                     # the gate is kept as it was

    def test_pvp_needs_the_player_bots_and_filters_companies(self):
        import bot.manager as MGR
        act = self.pilot.act
        self.assertIsNone(act.cond_goal(cond(1, 28, 3, ['0', '0'])['condition']))           # no player bots: nobody to fight
        old, MGR.ACTIVE = MGR.ACTIVE, SimpleNamespace(on_map={}, now=time.time())
        self.addCleanup(lambda: setattr(MGR, 'ACTIVE', old))
        g = act.cond_goal(cond(1, 28, 3, ['0', '1', '2'])['condition'])
        self.assertEqual((g['kind'], g['pvp']), ('pvp', ['2']))
        self.assertIsNone(act.cond_goal(cond(1, 28, 3, ['0', '1', '1'])['condition']))      # only its own company: no
        self.assertIsNone(act.cond_goal(cond(1, 28, 3, ['1', '49', '0'])['condition']))     # a ship id the bots do not have
        self.assertEqual(act.cond_goal(cond(1, 30, 1000, ['0', '0', '0', '1', '0'])['condition'])['kind'], 'pvp')

    def test_stolen_cargo_box_counts(self):
        import quest_tracker as GT
        self.assertEqual(GT.measure(dict(type=24, matches=['0', '0'], subConditions=[]), 'steal', {}), 1)

    def test_radiation_death_and_one_off_actions(self):
        self.quest(990030, cond(1, 35, 1))
        self.enable(mode='quest', move_mode='server')
        self.step()
        self.assertEqual(self.pilot.quest_goal['kind'], 'die')
        self.assertEqual(self.pilot.mode, 'quest_point')
        x, y, _ = self.pilot.act.sent[-1]
        self.assertLess(x, 0)                                                               # out of the map: the radiation zone
        self.assertLess(y, 0)
        cfg = self.pilot.hunt_cfg(self.t)
        self.assertEqual((cfg['flee_hp'], cfg['defend']), (0, False))
        self.p.d['shortcuts'] = {'standardSlotBar': {'1': 'ammunition_laser_lcb-10'}}
        self.assertTrue(self.pilot.act.slot_put('standardSlotBar', 'ammunition_laser_mcb-50'))
        self.assertIn('ammunition_laser_mcb-50', self.p.d['shortcuts']['standardSlotBar'].values())


if __name__ == '__main__':
    unittest.main()
