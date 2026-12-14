"""Audit 2026-11-22 G1: sourced client content the server did not use (G0 IMP-1 .. IMP-7)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_g1_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events  # noqa: E402,F401  (temporary save, profile, world; the calendar independent of the date)
sys.argv = _ARGV
import loot as LOOT
import shop as SHP


class EmpyrianLegend(unittest.TestCase):
    """IMP-1: board-en FAQ 130486 (November 2026): Legend = Empyrian Mimesis, Empyrian Diminisher, Empyrian Goliath Plus, 33.33% each."""

    LEGEND = ['ship_mimesis_design_mimesis-empyrian', 'ship_diminisher_design_diminisher-empyrian',
              'ship_goliath-plus_design_goliath-plus-empyrian']

    def test_legend_rows(self):
        rew = LOOT.BOXES['EMPYRIAN_BOOTY_BOX']['reward']
        rows = {r[0]: r for r in rew if r[0] != LOOT.PACKAGE}
        for l in self.LEGEND:
            self.assertEqual(rows[l][1:], [1, 1.2999], l)
            self.assertIsNotNone(SHP.Shop.contents(l, 1), l)
        self.assertNotIn('ship_hyperion_design_hyperion-empyrian', rows)
        self.assertNotIn('ship_citadel-plus_design_citadel-plus-empyrian', rows)
        self.assertAlmostEqual(sum(rows[l][2] for l in self.LEGEND), 3.9, places=3)

    def test_mimesis_design_model(self):
        self.assertEqual(SHP.design_base('ship_mimesis_design_mimesis-empyrian'), 'ship_mimesis')
        ci = json.load(open(ROOT / 'server' / 'data' / 'client_items.json', encoding='utf8'))['items']
        self.assertEqual(ci['ship_mimesis_design_mimesis-empyrian']['model'], 739)


class EmpyrianNovemberTable(unittest.TestCase):
    """Round 2: the whole November 2026 table of FAQ 130486 (Epic 0.1 / Legend 3.9 / Rare 12 / Common 24 / Additional 60; four Epic
    packages at 25% each) and no design with two shares of the design draw."""

    EPIC = [[['ship_goliath-plus_design_goliath-plus-argon', 1], ['pet_designs_pet-sentinel-argon', 1], ['drone_designs_drone-pusat-argon', 1],
             ['drone_designs_drone-berserker-argon', 1]],
            [['ship_venom_design_venom-inferno', 1], ['pet_designs_pet-hammerclaw-inferno', 1], ['drone_designs_drone-inferno', 2]],
            [['ship_hammerclaw_design_hammerclaw-carbonite', 1], ['drone_designs_drone-goliath-x-carbonite', 2], ['pet_designs_pet-cyborg-carbonite', 1]],
            [['ship_spectrum_design_spectrum-lava', 1], ['pet_designs_pet-centurion-lava', 1], ['drone_designs_drone-cyborg-lava', 1],
             ['drone_designs_drone-berserker-lava', 1]]]

    def setUp(self):
        self.box = LOOT.BOXES['EMPYRIAN_BOOTY_BOX']

    def test_epic_packages(self):
        packs = [r for r in self.box['reward'] if r[0] == LOOT.PACKAGE]
        self.assertEqual([p[1] for p in packs], self.EPIC)
        self.assertEqual([p[2] for p in packs], [0.025] * 4)

    def test_tiers_sum(self):
        designs = [r for r in self.box['reward'] if r[0] != LOOT.PACKAGE and '_design' in r[0]]
        rest = [r for r in self.box['reward'] if r[0] != LOOT.PACKAGE and '_design' not in r[0]]
        self.assertAlmostEqual(sum(r[2] for r in rest), 60, places=2)              # Additional Content
        self.assertAlmostEqual(sum(r[2] for r in designs), 24 + 12 + 3.9, places=2)
        self.assertAlmostEqual(sum(r[2] for r in self.box['reward']), 100, places=2)

    def test_no_double_share(self):
        table = [r[0] for r in self.box['reward'] if r[0] != LOOT.PACKAGE] + [l for r in self.box['reward'] if r[0] == LOOT.PACKAGE
                                                                              for l, n in r[1]]
        local = [r[0] for r in self.box.get('local', [])]
        self.assertEqual(sorted(set(table) & set(local)), [])
        self.assertEqual(len(local), len(set(local)))
        rows = [r[0] for r in self.box['reward'] if r[0] != LOOT.PACKAGE]
        self.assertEqual(len(rows), len(set(rows)))

    def test_lootids_resolve(self):
        ci = json.load(open(ROOT / 'server' / 'data' / 'client_items.json', encoding='utf8'))['items']
        loots = [r[0] for r in self.box['reward'] if r[0] != LOOT.PACKAGE] + [l for r in self.box['reward'] if r[0] == LOOT.PACKAGE
                                                                              for l, n in r[1]] + [r[0] for r in self.box.get('local', [])]
        self.assertEqual([l for l in loots if l not in ci and not l.startswith('currency_')], [])


class HitacEasyBoxes(unittest.TestCase):
    """IMP-2: client game.xml npcId 261 'Hitac Mothership Easy' = Hitac 2.5, 263 'Hitac Minions Easy' = Hitac-Minion 2.5;
    lib_collectables box_HITAC_EASY / box_HITAC_MINION_EASY. Hitac 2.0 (105/106) keeps HITAC / HITAC_MINION."""

    def kinds(self):
        import world as W
        import hitac_lottery as HP
        from player_profile import Profile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pr = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        w = W.World(pr, lambda m: None, lambda *_: None, 16)
        h = HP.HitacLottery(pr, None, log=lambda *a: None)
        out = {}
        orig = HP.active
        HP.active = lambda now=None: True
        self.addCleanup(setattr, HP, 'active', orig)
        with w.lock:
            for tip in ('event_hitac_minion', 'event_hitac_mothership', 'event_hitac2_minion', 'event_hitac2_mothership'):
                n = w.spawn_npc_at(tip, 2000, 2000)
                before = set(w.boxes)
                h.on_kill(w, n, 2000, 2000)
                out[tip] = [w.boxes[x]['tip'] for x in set(w.boxes) - before]
        return out

    def test_box_types(self):
        self.assertEqual(self.kinds(), {'event_hitac_minion': ['HITAC_MINION_EASY'], 'event_hitac_mothership': ['HITAC_EASY'],
                                        'event_hitac2_minion': ['HITAC_MINION'], 'event_hitac2_mothership': ['HITAC']})


class EchoesExpeditionHome(unittest.TestCase):
    """IMP-3: the Command Hall's ship selection is AssetType 74 EXPEDITION_HOME (AssetCreateHelper: expedition_home_<faction>;
    AssetClickOpenWindow: click -> ExpeditionShipListRequest), not 48 HANGAR_HOME (click opens the Hangar feature)."""

    def test_asset_type(self):
        import echoes as EC
        n, f = EC.Echoes.hangar_cmd(None)
        self.assertEqual((n, f['type']['typeValue'], f['factionId'], (f['posX'], f['posY'])), ('AssetCreateCommand', 74, 2, EC.HALL_SHIPS))


class CtbBeacons(unittest.TestCase):
    """IMP-4: the beacon at rest is the client's beacon_<id> collectable (AddBeaconCommandHandler -> UnitFactory.CreateCollectables;
    Unit.IsBeacon; a click sends CollectBoxRequest, MoveHelper.MoveHeroToCoordinates). Taken by the click, not by flying into the zone."""

    def setUp(self):
        import test_pve_events as T
        import capture_beacon as C
        import event_calendar as CAL
        import world as WD
        self.T, self.C, self.CAL, self.WD = T, C, CAL, WD
        CAL.configure(['x', '--event=none,capture_the_beacon'])
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        self.pr = T.new_profile('g1ctb%d' % id(self), level=20, map_id=6)
        self.pr.d['pilot'].update(factionId=1)                       # MMO
        self.ctb = C.CaptureBeacon(self.pr, T.shop(self.pr), log=lambda *a: None)
        self.ctb.next_raid = time.time() + 999

    def world(self, map_id):
        w, sent = self.T.world(self.pr, map_id)
        self.addCleanup(w.stop)
        out = self.ctb.attach(w)
        w.event_resend = self.ctb.resend_msgs          # as extra_events.ExtraEvents.attach binds it (world.resend's map reload)
        self.ctb.next_raid = time.time() + 999
        return w, sent, out

    def adds(self, msgs):
        return {f['beaconId']: (f['hash'], f['x'], f['y']) for n, f in msgs if n == 'AddBeaconCommand'}

    def removed(self, msgs):
        return [f['hash'] for n, f in msgs if n == 'RemoveCollectableCommand']

    def test_take_by_click_and_return(self):
        C, WD = self.C, self.WD
        w, sent, out = self.world(6)                                   # EIC's X-2
        b = C.beacon(2, 1)
        self.assertEqual(self.adds(out), {121: ('CTB-121',) + C.zone(121), 123: ('CTB-123',) + C.zone(123)})
        w.hero = WD.Mover(*C.zone(b))
        self.assertIsNone(self.ctb.carrying)
        self.assertFalse(any(n == 'CTBBeaconCapturedCommand' for n, f in self.ctb.tick(time.time())))   # no pickup by entering the zone
        w.collect({'itemHash': 'CTB-123'})                             # VRU's colour: not ours
        self.assertIsNone(self.ctb.carrying)
        w.collect({'itemHash': 'CTB-121'})
        self.assertEqual(self.ctb.carrying, b)
        self.assertIn('CTBBeaconCapturedCommand', [n for n, f in sent])
        self.assertIn('CTB-121', self.removed(sent))                   # passes the world's item filter
        w.hero_death([], killer=None)                                  # the carrier dies: home again, drawn again
        self.assertIsNone(self.ctb.carrying)
        w.hero_dead = False                                            # (repaired on the spot without a map reload)
        self.assertEqual(set(self.adds(self.ctb.tick(time.time()))), {121})
        self.assertEqual(self.adds(self.ctb.tick(time.time())), {})    # no duplicate add

    def test_far_click_waits_for_arrival(self):
        C, WD = self.C, self.WD
        w, sent, out = self.world(6)
        zx, zy = C.zone(121)
        w.hero = WD.Mover(zx + 3000, zy)
        w.collect({'itemHash': 'CTB-121'})
        self.assertIsNone(self.ctb.carrying)
        w.hero = WD.Mover(zx + 100, zy)
        self.ctb.tick(time.time())
        self.assertEqual(self.ctb.carrying, 121)

    def test_low_level_cannot_take(self):
        C, WD = self.C, self.WD
        w, sent, out = self.world(6)
        self.pr.d['pilot']['level'] = 10
        w.hero = WD.Mover(*C.zone(121))
        w.collect({'itemHash': 'CTB-121'})
        self.assertIsNone(self.ctb.carrying)

    def test_deliver_and_reload(self):
        C, WD = self.C, self.WD
        w, sent, out = self.world(6)
        w.hero = WD.Mover(*C.zone(121))
        w.collect({'itemHash': 'CTB-121'})
        w2, sent2, out2 = self.world(2)                                # own X-2: our beacons 112 and 113 at rest
        self.assertEqual(set(self.adds(out2)), {112, 113})
        w2.hero = WD.Mover(*C.zone(C.beacon(1, 2)))
        self.ctb.tick(time.time())
        self.assertIsNone(self.ctb.carrying)
        w3, sent3, out3 = self.world(6)                                # back on EIC's X-2: the delivered beacon is home again
        self.assertEqual(set(self.adds(out3)), {121, 123})
        del sent3[:]
        w3.resend()                                                    # the client cleared the map (respawn, reload)
        self.assertEqual(set(self.adds(sent3)), {121, 123})

    def test_event_end_removes(self):
        w, sent, out = self.world(6)
        self.CAL.configure(['x', '--event=none'])
        self.assertEqual(sorted(self.removed(self.ctb.tick(time.time()))), ['CTB-121', 'CTB-123'])
        w.collect({'itemHash': 'CTB-121'})
        self.assertIsNone(self.ctb.carrying)

    def test_cloak_error_reported_pickup_completes(self):
        """A1-Q02: a failure switching the cloak off is written to the log through world.step_error; the beacon is still taken."""
        C, WD = self.C, self.WD
        w, sent, out = self.world(6)
        logged = []
        w.log = logged.append
        w.items.reveal = lambda *a, **k: 1 / 0
        w.hero = WD.Mover(*C.zone(121))
        w.collect({'itemHash': 'CTB-121'})
        self.assertEqual(self.ctb.carrying, 121)
        self.assertIn('CTBBeaconCapturedCommand', [n for n, f in sent])
        self.assertTrue(any('ctb cloak' in s and 'ZeroDivisionError' in s for s in logged), logged)

    def test_bot_raid_removes_and_returns(self):
        C = self.C
        from bot import manager as MGR
        from bot import personality as PS
        from bot import ship as BG
        package = dict(name='g1ctb', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(4, 12, (1, 1, 1), 'tr'))
        y = MGR.Manager(package, None, log=lambda *x: None)
        MGR.ACTIVE = y
        for x in y.bots:
            x.k['level'] = 15
        w, sent, out = self.world(2)
        w.hero = self.WD.Mover(19000, 12000)
        self.ctb.next_raid = 0
        self.ctb.raid_tick(w, time.time())
        r = self.ctb.raider
        n = BG.BotShip(r['bot'], *C.zone(r['beacon']), time.time())
        w.npcs[n.id] = n
        r['bot'].body = n
        self.ctb.bot_think(w, n, time.time())
        self.assertTrue(r['carrying'])
        self.assertEqual(self.removed(self.ctb.tick(time.time())), ['CTB-%d' % r['beacon']])
        BG.was_killed(w, n)
        self.assertEqual(set(self.adds(self.ctb.tick(time.time()))), {r['beacon']})


class SpaceFootball(unittest.TestCase):
    """IMP-5: darkorbitwiki events/spacecup: Space Football = Spaceball during Space Cup with the football look, 10 Mayhem boxes per goal
    for the scorer's company (instant pickup), PvP kills on 4-4 doubled. Roaming Pirates were already in events.json spacecup."""

    def setUp(self):
        import test_pve_events as T
        import spaceball as SB
        import event_calendar as CAL
        self.T, self.SB, self.CAL = T, SB, CAL
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        self.pr = T.new_profile('g1sb%d' % id(self), level=20, map_id=16)
        self.pr.d['pilot'].update(factionId=1)

    def goal(self, hit_ago=None, company=1):
        T, SB = self.T, self.SB
        w, sent = T.world(self.pr, SB.D['map'])
        self.addCleanup(w.stop)
        sb = SB.Spaceball(self.pr, T.shop(self.pr), log=lambda *a: None)
        sb.attach(w)
        sb.spawn(w, 10000, 6000)
        if hit_ago is not None:
            sb.ball.damage_hook(1000)
            sb.player_hit -= hit_ago
        gx, gy, gid = sb.goal_at[company]
        before = set(w.boxes)
        sb.goal(company, gx, gy, gid)
        return w, [w.boxes[h] for h in set(w.boxes) - before]

    def test_space_cup_counts_as_spaceball(self):
        self.CAL.configure(['x', '--event=none,spacecup'])
        self.assertTrue(self.SB.active())
        self.assertEqual(self.SB.model(), '444')
        self.CAL.configure(['x', '--event=none'])
        self.assertFalse(self.SB.active())

    def test_mayhem_boxes(self):
        self.CAL.configure(['x', '--event=none,spacecup'])
        w, new = self.goal(hit_ago=0)
        mh = [b for b in new if b['tip'] == 'MAYHEM_BOX']
        self.assertEqual(len(mh), 10)
        self.assertTrue(all(b['owner'] == w.hid and b['event']['mod'] == 'one_of' for b in mh))
        self.assertEqual(len([b for b in new if b['tip'] == 'FROM_SPACEBALL']), len(self.SB.D['prizes']))
        rows = self.SB.D['mayhem']['contents']
        self.assertEqual(sum(r[2] for r in rows), 100)
        self.assertEqual(len(self.goal(hit_ago=30)[1]), len(self.SB.D['prizes']))             # no recent hit: no Mayhem box
        self.assertEqual(len(self.goal(hit_ago=0, company=2)[1]), len(self.SB.D['prizes']))   # another company scored

    def test_no_mayhem_without_space_cup(self):
        self.CAL.configure(['x', '--event=none,spaceball'])
        self.assertFalse([b for b in self.goal(hit_ago=0)[1] if b['tip'] == 'MAYHEM_BOX'])

    def test_pvp_double_on_4_4(self):
        SB = self.SB
        self.CAL.configure(['x', '--event=none,spacecup'])
        self.assertEqual((SB.pvp_factor(SB.D['map']), SB.pvp_factor(15)), (2, 1))
        self.CAL.configure(['x', '--event=none,spaceball'])
        self.assertEqual(SB.pvp_factor(SB.D['map']), 1)
        import player_combat as PC
        w, _ = self.T.world(self.pr, SB.D['map'])
        self.addCleanup(w.stop)
        gained = []

        def kill(cfg, uid):
            self.CAL.configure(cfg)
            v = type('V', (), {})()
            v.p = self.T.new_profile('g1v%d' % uid, level=20, map_id=SB.D['map'])
            v.p.d['pilot'].update(factionId=2)
            ep0 = self.pr.d['pilot'].get('ep', 0)
            PC.on_kill(w, v)
            gained.append(self.pr.d['pilot'].get('ep', 0) - ep0)
        kill(['x', '--event=none,spaceball'], 1)
        kill(['x', '--event=none,spacecup'], 2)
        self.assertGreater(gained[0], 0)
        self.assertEqual(gained[1], 2 * gained[0])


class BurningTrailAsset(unittest.TestCase):
    """IMP-6: AssetCreateHelper: BURNING_TRAIL (61) -> burning_trail_entity_<designId>; lib_assets: 1 for the user (red), 2 for the others."""

    def setUp(self):
        import test_pve_events as T
        import technology as TECH
        self.TECH = TECH
        self.pr = T.new_profile('g1bt%d' % id(self), level=20, map_id=1)
        self.w, self.sent = T.world(self.pr, 1)
        self.addCleanup(self.w.stop)
        self.w.npcs.clear()

    def assets(self, name):
        return [f for n, f in self.sent if n == name and (f.get('type') or f.get('assetType'))['typeValue'] == 61]

    def test_charge_drawn_and_removed(self):
        w, TECH = self.w, self.TECH
        c = TECH.ITEMS['tech_burning-trail']
        now = time.time()
        TECH.add(self.pr, 'tech_burning-trail', 1)
        self.assertTrue(w.tech.activate('tech_burning-trail', now))
        import world as WD
        hx, hy = w.hero_pos(now)
        for i in range(10):
            w.hero = WD.Mover(hx + i * 500, hy)                                                   # the ship flies on
            w.tech.second('tech_burning-trail', c, now)
        made = self.assets('AssetCreateCommand')
        self.assertEqual(len(made), 5)
        self.assertEqual({f['designId'] for f in made}, {1})
        self.assertEqual(len({f['assetId'] for f in made}), 5)
        self.assertEqual([ch['aid'] for ch in w.tech.charges], [f['assetId'] for f in made])
        n = w.spawn_npc_at(next(k for k in WD.CFG['types'] if k.startswith('npc')), hx, hy)    # an alien at the charges: one explodes
        w.tech.trail_tick(now)
        gone = [f['uid'] for f in self.assets('AssetRemoveCommand')]
        self.assertEqual(len(gone), 1)
        w.npcs.pop(n.id, None)
        w.tech.trail_tick(now + c['lifetime_sec'] + 1)                                        # the rest expire
        self.assertEqual(sorted(f['uid'] for f in self.assets('AssetRemoveCommand')), sorted(f['assetId'] for f in made))
        self.assertFalse(w.tech.charges)

    def test_death_removes(self):
        w, TECH = self.w, self.TECH
        now = time.time()
        TECH.add(self.pr, 'tech_burning-trail', 1)
        w.tech.activate('tech_burning-trail', now)
        w.tech.second('tech_burning-trail', TECH.ITEMS['tech_burning-trail'], now)
        w.tech.on_death()
        self.assertEqual(len(self.assets('AssetRemoveCommand')), 1)

    def test_others_see_design_2(self):
        from types import SimpleNamespace
        w, TECH = self.w, self.TECH
        got = []
        other = SimpleNamespace(running=True, deliver=got.extend)
        w.shared = SimpleNamespace(members=[w, other], mirror=lambda *a: None)
        self.addCleanup(setattr, w, 'shared', None)
        now = time.time()
        TECH.add(self.pr, 'tech_burning-trail', 1)
        w.tech.activate('tech_burning-trail', now)
        w.tech.second('tech_burning-trail', TECH.ITEMS['tech_burning-trail'], now)
        self.assertEqual([(n, f['designId']) for n, f in got], [('AssetCreateCommand', 2)])
        self.assertEqual([f['designId'] for f in self.assets('AssetCreateCommand')], [1])


class IceterionIceMine(unittest.TestCase):
    """IMP-7: client ammunition_mine_ice-01 (MINE_ICE), lib_assets mine_21 ICE MINE; wiki iceterion: 95% of the hitpoints; forum 158403:
    not near portals, Anti-Mine Transmitter blocks it, no P.E.T. damage."""

    def setUp(self):
        import test_pve_events as T
        import labyrinth as LB
        import combat_items as CIT
        import world as WD
        import event_calendar as CAL
        self.LB, self.CIT, self.WD = LB, CIT, WD
        CAL.configure(['x', '--event=none,labyrinth'])
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        self.pr = T.new_profile('g1ice%d' % id(self), level=20, map_id=430)
        self.w, self.sent = T.world(self.pr, 430)
        self.addCleanup(self.w.stop)
        self.lab = self.w.labyrinth if getattr(self.w, 'labyrinth', None) else LB.Labyrinth(self.w)
        self.cfg = LB.L['alien_spawns'][LB.ICETERION]['mine']

    def drop(self, hero):
        w, LB = self.w, self.LB
        now = time.time()
        with w.lock:
            self.lab.iceterion_tick(now)
            ice = next(n for n in w.npcs.values() if n.tip == LB.ICETERION)
            ice.mover = self.WD.Mover(*hero)
            w.hero = self.WD.Mover(*hero)
            ice.next_mine = 0
            self.lab.iceterion_tick(now)
        return ice, [m for m in w.items.mines.values() if m['owner'] == ice.id]

    def far_spot(self):
        gates = [(g['x'], g['y']) for g in self.w.gates]
        import math
        for x in range(2000, 40000, 500):
            for y in range(2000, 25000, 500):
                if all(math.hypot(x - gx, y - gy) > self.LB.H.GATE_PEACE_RADIUS + self.cfg['radius'][1] + 100 for gx, gy in gates):
                    return x, y
        self.fail('no spot')

    def test_mine_type_and_damage(self):
        ice, mines = self.drop(self.far_spot())
        self.assertEqual(self.cfg['type'], 'ammunition_mine_ice-01')
        self.assertEqual(len(mines), 1)
        self.assertIn(('AddMineCommand', 21), [(n, f['typeId']) for n, f in self.sent if n == 'AddMineCommand'])
        g = self.pr.d['ship']
        g.update(hitPoints=g['hitMax'], shield=0)
        base = self.pr.ship_row().get('hp', g['hitMax'])
        import skill_tree as SKL
        base += SKL.mods(self.pr).get('hp_flat', 0)
        import settings as SET
        before = g['hitPoints']
        self.w.items.mine_hero(self.CIT.MINES['ammunition_mine_ice-01'], 1.0, ice.id, time.time(), 'ammunition_mine_ice-01')
        self.assertEqual(before - g['hitPoints'], min(before, int(base * 0.95 * SET.multiplier('npc_damage', 'map'))))
        self.assertNotIn('ammunition_mine_ice-01', self.CIT.PLAYER_MINES)

    def test_not_near_portal(self):
        x, y = self.far_spot()
        self.w.gates.append(dict(gateId=self.LB.PORTAL_BASE + 99, x=x, y=y, target=0))      # a labyrinth portal next to the player
        ice, mines = self.drop((x, y))
        self.assertEqual(mines, [])

    def test_anti_mine_transmitter(self):
        ice, mines = self.drop(self.far_spot())
        h = next(h for h, m in self.w.items.mines.items() if m['owner'] == ice.id)
        self.w.items.mines[h]['armed_at'] = 0
        self.w.tech.mine_protected = lambda now=None: True
        hp = self.pr.d['ship']['hitPoints']
        self.w.items.mine_tick(time.time())
        self.assertIn(h, self.w.items.mines)
        self.assertEqual(self.pr.d['ship']['hitPoints'], hp)


class CountsAs(unittest.TestCase):
    """Round 2: 'counts_as' follows whether the counting event is really on: forced on from the settings counts (also without its dates),
    forced off or beaten in a calendar conflict does not (event_calendar.period / _on)."""

    def setUp(self):
        import datetime
        from unittest import mock
        import event_calendar as CAL
        self.CAL = CAL
        CAL.configure(['x'])
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        self.states = {}
        p = mock.patch.object(CAL.SET, 'event_state', lambda k: self.states.get(k))
        p.start()
        self.addCleanup(p.stop)
        self.ts = lambda *a: datetime.datetime(*a).timestamp()

    def test_forced_on_counts(self):
        now = self.ts(2027, 3, 10, 12)                                   # a Wednesday, not Thanksgiving
        self.assertFalse(self.CAL.is_active('gg_double_reward', now))
        self.states['thanksgiving_gg_double'] = 'on'
        self.assertTrue(self.CAL.is_active('gg_double_reward', now))

    def test_forced_off_does_not_count(self):
        now = self.ts(2027, 11, 25, 12)                                  # Thanksgiving (Thursday)
        self.assertTrue(self.CAL.is_active('gg_double_reward', now))
        self.states['thanksgiving_gg_double'] = 'off'
        self.assertFalse(self.CAL.is_active('gg_double_reward', now))

    def test_conflict_loser_does_not_count(self):
        now = self.ts(2027, 12, 8, 12)                                   # Space Cup, not Thanksgiving's Spaceball
        self.assertTrue(self.CAL.is_active('spacecup', now) and self.CAL.is_active('spaceball', now))
        self.states['labyrinth'] = 'on'                                  # opened by hand: its Battle Pass beats Space Cup's
        self.assertFalse(self.CAL.is_active('spacecup', now))
        self.assertFalse(self.CAL.is_active('spaceball', now))

    def test_forced_with_event_option(self):
        self.CAL.configure(['x', '--event=none,spacecup'])
        now = self.ts(2027, 3, 10, 12)
        self.assertTrue(self.CAL.is_active('spaceball', now))
        self.CAL.configure(['x', '--event=none'])
        self.assertFalse(self.CAL.is_active('spaceball', now))


if __name__ == '__main__':
    unittest.main()
