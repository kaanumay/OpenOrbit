"""Event wave 2026-11-23, agent EP: the PvP / team modes through their lifecycle.

  - the map reload after a respawn or a ship change (world.resend -> ExtraEvents.resend_msgs, then on_ready): Sector Control (zones,
    doors, HUD states, the HUD window the reload's CleanUp closed), Team Deathmatch (exit points, status), the X-1 battlemaster and
    beacon, Capture the Beacon (home zones, beacons at rest, a carried beacon on the new ship: the player's and a raider's), Galactic
    Strife (reputation labels, protection after a respawn), R-Zone standby, Spaceball (already correct: window and ball);
  - the calendar switching an event while the pilot is on its map: the X-1 battlemaster / beacon, Capture the Beacon on an X-2,
    Spaceball's ball on 4-4, Galactic Strife's crates;
  - Sector Control: a death in the countdown keeps the countdown's protection after the free respawn.
"""
import os, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_ep_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402  (temporary save, profile, shop, world)
sys.argv = _ARGV
import event_calendar as CAL  # noqa: E402
import extra_events as EE  # noqa: E402
import team_deathmatch as TDM  # noqa: E402
import sector_control as SC  # noqa: E402
import capture_beacon as CB  # noqa: E402
import spaceball as SB  # noqa: E402
import galactic_strife as GS  # noqa: E402
import world as WD  # noqa: E402
from bot import manager as MGR  # noqa: E402
from bot import personality as PS  # noqa: E402
from bot import ship as BG  # noqa: E402

LOG = lambda *a: None


def names(msgs):
    return [n for n, f in msgs]


def assets(msgs, kind):
    return [f for n, f in msgs if n == 'AssetCreateCommand' and f['type']['typeValue'] == kind]


def run_timers(w):
    for _, fn in list(w.timers):
        fn()
    w.timers = []


class Base(unittest.TestCase):
    events = ''
    level, map_id, company = 20, 1, 1

    @classmethod
    def setUpClass(cls):
        package = dict(name='ep', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                       roster=PS.generate_roster(11, 45, (1, 1, 1), 'tr'))
        cls.y = MGR.Manager(package, None, log=LOG)
        for b in cls.y.bots:
            b.k['level'] = 20

    def setUp(self):
        CAL.configure(['x', '--event=none,' + self.events])
        MGR.ACTIVE = self.y
        self.pr = T.new_profile('ep_%s' % self._testMethodName, level=self.level, map_id=self.map_id)
        self.pr.d['pilot'].update(factionId=self.company, clanId=0)
        self.sh = T.shop(self.pr)
        self.x = EE.ExtraEvents(self.pr, self.sh, None, log=LOG)
        self.went = []
        for s in (self.x.tdm, self.x.sc, self.x.strife):
            s.change_map = lambda dest, gate, pos: self.went.append((dest, pos))

    def tearDown(self):
        for g in (self.x.tdm.match, self.x.sc.match):
            if g is not None:
                g.close('test')
        self.x.ctb.end_raid(None)
        MGR.ACTIVE = None

    def enter(self, map_id, station=False):
        """The session's map: a world, the systems attached (their attach messages), then the map loaded (on_ready)."""
        self.pr.d['position']['mapId'] = map_id
        w, sent = T.world(self.pr, map_id)
        if station:
            w.station = T.game.TEMPLATE.station(map_id)
        msgs = self.x.attach(w)
        w.send(msgs)
        self.x.on_ready()
        return w, sent

    def respawn(self, w, sent, kind, killer=None):
        """Destroyed, then the death screen's option: the client reloads the map (ShipInitializationCommand), answers ReadyRequest and
        the session calls world.resend and the systems' on_ready (game.py ReadyRequest). -> what the client got after the reload."""
        w.hero_death([], killer=killer)
        w.death_time = time.time()
        sent.clear()
        w.kill_screen_repair({'selection': {'repairTypeValue': kind}})
        self.assertFalse(w.hero_dead, kind)
        self.assertIn('ShipInitializationCommand', names(sent))
        sent.clear()
        w.resend()
        self.x.on_ready()
        return list(sent)

    def sc_match(self):
        now = time.time()
        b = SC.bracket(self.level)
        teams, taken = {}, set()
        for c in SC.COMPANIES:
            got = TDM.pick_bots(c, b, self.level, now, taken)[:5 - (c == self.company)]
            teams[c] = got
            taken |= {x.uid for x in got}
        g = self.x.sc.match = SC.Match(self.x.sc, 1, b['map'], self.company, teams, now)
        return g


class Reload(Base):
    events = 'sector_control,team_deathmatch'

    def test_sector_control_after_the_free_respawn(self):
        """The user's report: after the respawn the control points, start areas and doors were gone; the HUD window too (the client's
        CleanUp closes it and SectorControlComponent.IsOpen keeps it closed)."""
        g = self.sc_match()
        w, sent = self.enter(202)
        self.assertIs(w.gate, g)
        g.attack_at = time.time() - 1
        hx, hy = g.sectors[0]['x'], g.sectors[0]['y']
        w.hero = WD.Mover(hx, hy)
        g.participation(time.time())
        self.x.sc.near_step(w, time.time())
        got = self.respawn(w, sent, SC.SC_REPAIR)
        self.assertEqual(len([f for n, f in got if n == 'MapAddPOICommand' and f['poiType']['typeValue'] == SC.HOME_ZONE]), 3)
        self.assertEqual(len([n for n in names(got) if n == 'MapAddControlPOIZoneCommand']), 4)
        self.assertEqual(len(assets(got, SC.EXIT_POINT)), 3)
        self.assertEqual(names(got).count('SectorControlSectorStateCommand'), 4)
        self.assertIn('SectorControlMatchStateInfoCommand', names(got))
        self.assertNotIn('WindowItemCommand', names(got))       # live 2026-11-23: with the ready bundle the window did not stay
        sent.clear()
        run_timers(w)                                           # ... it is opened again SC.HUD_REOPEN_SEC later
        win = [f for n, f in sent if n == 'WindowItemCommand' and f['itemId'] == 'sectorcontrol']
        self.assertTrue(win and win[0]['visible'] and win[0]['maximized'], sent)
        self.assertIsNone(g.participating)                                     # the capture bar comes again at the next step
        self.assertIsNone(self.x.sc.near)                                      # the door marker at the next near_step
        w.hero = WD.Mover(hx, hy)
        g.participation(time.time())
        self.assertTrue(any(n == 'SectorControlCaptureParticipationCommand' and f['capturing'] for n, f in sent))

    def test_sector_control_countdown_death_keeps_the_countdown_protection(self):
        g = self.sc_match()
        w, sent = self.enter(202)
        g.attack_at = time.time() + 25                                          # 25 s of the countdown left: its radiation killed
        self.respawn(w, sent, SC.SC_REPAIR)
        self.assertGreaterEqual(w.invuln_until, g.attack_at)

    def test_team_deathmatch_after_the_free_repair(self):
        now = time.time()
        b = TDM.bracket(self.level)
        own = TDM.pick_bots(1, b, self.level, now, set())[:3]
        opp = TDM.pick_bots(2, b, self.level, now, {x.uid for x in own})[:4]
        g = self.x.tdm.match = TDM.Match(self.x.tdm, 1, b['map'], 1, 2, own, opp, now)
        w, sent = self.enter(b['map'])
        self.assertIs(w.gate, g)
        got = self.respawn(w, sent, TDM.TDM_REPAIR)
        self.assertEqual(sorted(f['factionId'] for f in assets(got, TDM.EXIT_POINT)), [1, 2])
        self.assertIn('TeamDeathMatchStatusUpdateCommand', names(got))
        self.assertIsNone(self.x.tdm.near)

    def test_x1_battlemaster_and_beacon_after_a_ship_change(self):
        w, sent = self.enter(1, station=True)
        sent.clear()
        w.reload_ship()
        w.resend()
        self.assertEqual(len(assets(sent, TDM.BATTLEMASTER)), 1)
        self.assertEqual(len(assets(sent, SC.BATTLEMASTER)), 1)

    def test_x1_assets_follow_the_calendar(self):
        CAL.configure(['x', '--event=none'])
        w, sent = self.enter(1, station=True)
        self.assertFalse(assets(sent, TDM.BATTLEMASTER) or assets(sent, SC.BATTLEMASTER))
        CAL.configure(['x', '--event=none,sector_control,team_deathmatch'])
        out = self.x.tdm.tick(time.time()) + self.x.sc.tick(time.time())
        self.assertEqual(len(assets(out, TDM.BATTLEMASTER)) + len(assets(out, SC.BATTLEMASTER)), 2, out)
        self.assertFalse(assets(self.x.tdm.tick(time.time()) + self.x.sc.tick(time.time()), TDM.BATTLEMASTER))     # once
        CAL.configure(['x', '--event=none'])
        out = self.x.tdm.tick(time.time()) + self.x.sc.tick(time.time())
        gone = {f['uid'] for n, f in out if n == 'AssetRemoveCommand'}
        self.assertEqual(gone, {TDM.ASSET_BASE + 1, SC.ASSET_BASE + 1}, out)


class SectorControlLifecycle(Base):
    events = 'sector_control'

    def test_a_company_out_is_released_once(self):
        """Its bots went home when it ran out of tickets and took up something else: the match's end must not end that again."""
        g = self.sc_match()
        w, sent = self.enter(202)
        g.tickets[3] = 0
        g.check_tickets(time.time())
        gone = [s['bot'] for s in g.stats.values() if s['company'] == 3]
        self.assertTrue(gone and all(b.target is None for b in gone))
        busy = SimpleNamespace(name='hunt')                     # what they took up since (the bots are shared by the class's tests)
        for b in gone:
            b.target, b.plan = busy, {}
            self.addCleanup(setattr, b, 'target', None)
        g.tickets[2] = 0
        g.check_tickets(time.time())
        self.assertTrue(g.over)
        self.assertTrue(all(b.target is busy and not b.plan.get('finished') for b in gone))
        self.assertTrue(all(s['bot'].target is None for s in g.stats.values() if s['company'] != 3))

    def test_no_bonus_after_the_free_respawn_ran_out(self):
        """wiki: after the 15 s only the X-1 repair is left, out of the match without the bonus; the company winning later pays nobody."""
        g = self.sc_match()
        w, sent = self.enter(202)
        g.player['kills'] = 3
        self.pr.d['pilot']['honourPoints'] = g.honor0 + 1000
        w.hero_death([], killer=None)
        w.death_time -= 16
        run_timers(w)
        self.assertTrue(g.player.get('removed'))
        h = self.pr.d['pilot']['honourPoints']
        g.tickets[2] = g.tickets[3] = 0
        g.check_tickets(time.time())
        self.assertTrue(g.over)
        self.assertEqual(self.pr.d['pilot']['honourPoints'], h)

    def test_running_match_without_enemy_pilots_is_standby(self):
        """The bots' running match whose enemy pilots are all gone (offline): joining it is not a match won at its first step."""
        import bot.modes as MD
        w, sent = self.enter(1)
        now = time.time()
        run = {c: [b for b in self.y.bots if b.company == c][:6] for c in (1, 2)}
        for b in run[2]:
            b.online = False
            self.addCleanup(setattr, b, 'online', True)
        MD.LOBBY[('sc', 202, 1)] = dict(state='run', teams=run, start=now - 60, end=now + 600, size={1: 6, 2: 6},
                                        res=dict(score={1: 400, 2: 300}))
        self.addCleanup(MD.LOBBY.clear)
        out = self.x.sc.handle('SectorControlMatchJoinRequest', {'matchId': 1})
        self.assertNotIn('SectorControlDraftConfirmationCommand', names(out))
        self.assertIsNone(self.x.sc.queue['draft'])
        self.assertNotIn('join_running', self.x.sc.queue)


class CaptureBeaconReload(Base):
    events = 'capture_the_beacon'

    def test_own_x2_after_a_respawn(self):
        w, sent = self.enter(CB.X2[1])
        got = self.respawn(w, sent, WD.REPAIR_LOCATION)
        self.assertEqual({f['beaconId'] for n, f in got if n == 'CTBSetHomeZonesCommand'}, {112, 113})
        self.assertEqual({f['beaconId'] for n, f in got if n == 'AddBeaconCommand'}, {112, 113})

    def test_carried_beacon_on_the_new_ship(self):
        w, sent = self.enter(CB.X2[2])                         # EIC's X-2: the MMO-coloured beacon
        b = CB.beacon(2, 1)
        w.hero = WD.Mover(*CB.zone(b))
        w.collect({'itemHash': CB.HASH % b})
        self.assertEqual(self.x.ctb.carrying, b)
        w.timers = []
        sent.clear()
        w.reload_ship()                                        # a ship change in the hangar (the beacon stays with the pilot)
        w.resend()
        run_timers(w)
        self.assertIn(dict(userId=w.hid, beaconId=b), [f for n, f in sent if n == 'CTBBeaconCapturedCommand'])

    def test_raider_beacon_on_its_announced_ship(self):
        w, sent = self.enter(CB.X2[1])
        c = self.x.ctb
        c.start_raid(w, time.time())
        r = c.raider
        self.assertIsNotNone(r)
        n = BG.BotShip(r['bot'], *w.hero_pos(), time.time())  # its ship (the map's ship sync places it in the game)
        w.npcs[n.id] = r['bot'].body = n
        r['carrying'] = True
        n.images['ctb'] = ('CTBBeaconCapturedCommand', dict(userId=n.id, beaconId=r['beacon']))     # as bot/tactics.ctb_think takes it
        c.where[r['beacon']] = int(w.map_id)
        sent.clear()
        w.reload_ship()
        w.resend()
        self.assertIn(n.id, w.visible)
        # exactly once, with its ship (world.show): the client's AddEntityTrait does not de-duplicate
        self.assertEqual([f for m, f in sent if m == 'CTBBeaconCapturedCommand'], [dict(userId=n.id, beaconId=r['beacon'])])
        self.assertNotIn(r['beacon'], [f['beaconId'] for m, f in sent if m == 'AddBeaconCommand'])     # not at rest

    def test_event_begins_on_the_x2(self):
        CAL.configure(['x', '--event=none'])
        w, sent = self.enter(CB.X2[1])
        self.assertIsNot(w.mode_brain, self.x.ctb)
        CAL.configure(['x', '--event=none,capture_the_beacon'])
        out = self.x.ctb.tick(time.time())
        self.assertIs(w.mode_brain, self.x.ctb)
        self.assertEqual({f['beaconId'] for n, f in out if n == 'CTBSetHomeZonesCommand'}, {112, 113})
        self.assertEqual({f['beaconId'] for n, f in out if n == 'AddBeaconCommand'}, {112, 113})
        self.assertIn('CTBScoreUpdateCommand', names(out))
        self.assertFalse([n for n, f in self.x.ctb.tick(time.time()) if n == 'CTBSetHomeZonesCommand'])      # once


class OpenMap(Base):
    events = 'spaceball,galactic_strife'
    map_id = 16                                                 # 4-4: Spaceball and a Galactic Strife map

    def test_spaceball_reload_keeps_window_and_ball(self):
        """Already correct: the ready bundle's login_msgs carry the window (scores, owner, speed); the ball is an NPC (visible_msgs)."""
        w, sent = self.enter(16)
        run_timers(w)
        ball = self.x.spaceball.ball
        self.assertIsNotNone(ball)
        w.hero = WD.Mover(*ball.mover.pos(time.time()))
        self.assertIn('SpaceBallInitializeScoreCommand', names(self.x.login_msgs()))
        sent.clear()
        w.reload_ship()
        w.resend()
        self.assertIn(ball.id, [f.get('userId') for n, f in sent if n == 'ShipCreateCommand'])

    def test_spaceball_begins_while_on_4_4(self):
        CAL.configure(['x', '--event=none,galactic_strife'])
        w, sent = self.enter(16)
        run_timers(w)
        self.assertIsNone(self.x.spaceball.ball)
        CAL.configure(['x', '--event=none,spaceball,galactic_strife'])
        self.x.spaceball.next_step = 0
        out = self.x.spaceball.tick(time.time())
        self.assertIsNotNone(self.x.spaceball.ball)
        self.assertIn('SpaceBallInitializeScoreCommand', names(out))
        self.assertEqual(len([n for n in w.npcs.values() if n.tip == SB.D['npc']]), 1)

    def test_galactic_strife_labels_after_a_reload(self):
        w, sent = self.enter(16)
        gs = self.x.strife
        out = gs.tick(time.time())
        self.assertIn(w.hid, [f['uid'] for n, f in out if n == 'PVPSummerEventReputationUpdateCommand'])
        self.assertFalse([n for n, f in gs.tick(time.time()) if n == 'PVPSummerEventReputationUpdateCommand'])
        w.reload_ship()
        w.resend()
        out = gs.tick(time.time())
        self.assertIn(w.hid, [f['uid'] for n, f in out if n == 'PVPSummerEventReputationUpdateCommand'])

    def test_galactic_strife_respawn_is_a_spawn(self):
        """wiki: 5 s PvP protection after spawning; and the 60-min loss-streak protection follows the pilot's respawn on the map."""
        w, sent = self.enter(16)
        gs = self.x.strife
        run_timers(w)
        gs.protect_step(time.time() + 10)
        GS.state(self.pr)['protect_until'] = time.time() + 3600
        got = self.respawn(w, sent, WD.REPAIR_GATE)
        sent.clear()
        run_timers(w)
        self.assertGreater(gs.protect_end, time.time() + 3000)
        self.assertIn(GS.VM_PVP_PROTECTION, [f['modifier'] for n, f in sent if n == 'VisualModifierCommand' and f['activated']])

    def test_galactic_strife_crates_follow_the_calendar(self):
        CAL.configure(['x', '--event=none'])
        w, sent = self.enter(16)
        run_timers(w)
        gs = self.x.strife
        self.assertFalse(gs.crates)
        CAL.configure(['x', '--event=none,galactic_strife'])
        gs.tick(time.time())
        self.assertEqual(len(gs.crates), sum(GS.D['crates'].values()))
        hashes = set(gs.crates)
        CAL.configure(['x', '--event=none'])
        out = gs.tick(time.time())
        self.assertEqual({f['hash'] for n, f in out if n == 'RemoveCollectableCommand'}, hashes)
        self.assertFalse(hashes & set(w.boxes))


class RZone(Base):
    def test_standby_survives_the_ready_bundle(self):
        rz = self.x.rzone
        rz.handle('RzoneSignUpRequest', {})
        w, sent = self.enter(1)
        st = [f['statusType']['_'] for n, f in sent if n == 'RzoneStatusCommand']
        self.assertEqual(st, ['RzoneQueueingStatusModule'])
        sent.clear()
        w.reload_ship()
        w.resend()
        self.assertEqual([f['statusType']['_'] for n, f in sent if n == 'RzoneStatusCommand'], ['RzoneQueueingStatusModule'])
        rz.handle('RzoneCancelSignUpRequest', {})
        sent.clear()
        w.resend()
        self.assertFalse([n for n, f in sent if n == 'RzoneStatusCommand'])


if __name__ == '__main__':
    unittest.main()
