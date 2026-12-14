"""Event wave 2026-11-23, agent TT: the bots' team tactics (server/bot/tactics.py).

  - the waiting pilot is alive: in the Sector Control countdown and the Team Deathmatch start phase the bots move about inside the start
    area (not all frozen, never outside it, nobody shoots);
  - Sector Control: the plan sends the pilots to the control points and they fight there (inside the radius, not chasing across the map);
    the player's point gets pilots; a badly hurt pilot goes to the start area repair; a contested point nobody can win is given up;
  - Team Deathmatch: the team shares a focus target; a respawned pilot waits at the spawn for others;
  - Capture the Beacon: a raid is a party (carrier and escorts) released together; the beacon rides on the raider's ship image; the
    beacon company's bots hunt the player carrying its beacon;
  - Spaceball: when another company leads the push, part of the bots attack the leaders' shooters;
  - team callouts at most once per 20 s per bot.
The matches run on a virtual clock (time.time of every module), stepped like the world loop.
"""
import math, os, random, sys, tempfile, time, unittest
from pathlib import Path

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_tt_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402  (temporary save, profile, shop, world)
sys.argv = _ARGV
import event_calendar as CAL  # noqa: E402
import team_deathmatch as TDM  # noqa: E402
import sector_control as SC  # noqa: E402
import capture_beacon as CB  # noqa: E402
import spaceball as SB  # noqa: E402
import world as WD  # noqa: E402
from bot import manager as MGR  # noqa: E402
from bot import personality as PS  # noqa: E402
from bot import ship as BG  # noqa: E402
from bot import tactics as TT  # noqa: E402

LOG = lambda *a: None
CLOCK = [time.time()]
_real = time.time


class Shop:
    def reward(self, loot, n):
        return []


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        time.time = lambda: CLOCK[0]
        package = dict(name='tt', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                       roster=PS.generate_roster(5, 60, (1, 1, 1), 'en'))
        cls.y = MGR.Manager(package, None, log=LOG)
        for b in cls.y.bots:
            b.k['level'] = 20

    @classmethod
    def tearDownClass(cls):
        time.time = _real

    def setUp(self):
        random.seed(7)
        CLOCK[0] = _real()
        CAL.configure(['x', '--event=none,sector_control,team_deathmatch,capture_the_beacon,spaceball'])
        MGR.ACTIVE = self.y
        self.pr = T.new_profile('tt_%s' % self._testMethodName, level=20, map_id=1)
        self.pr.d['pilot'].update(factionId=1, clanId=0)
        self.g = None

    def tearDown(self):
        if self.g is not None:
            self.g.close('test')

    def run_for(self, w, sec, each=None):
        end = CLOCK[0] + sec
        while CLOCK[0] < end:
            CLOCK[0] += 0.1
            w.step(CLOCK[0])
            if each:
                each(CLOCK[0])
            del w.sent[:]

    def world(self, map_id):
        sent = []
        w = WD.World(self.pr, sent.extend, LOG, map_id, None)
        w.sent = sent
        return w

    def sc(self, size=6):
        now = time.time()
        b = SC.bracket(20)
        mode = SC.SectorControl(self.pr, None, log=LOG)
        taken, teams = set(), {}
        for c in SC.COMPANIES:
            teams[c] = TDM.pick_bots(c, b, 20, now, taken)[:size]
            taken |= {x.uid for x in teams[c]}
        self.g = g = SC.Match(mode, 1, b['map'], 1, teams, now)
        mode.match = g
        self.y.run_deferred()
        w = self.world(b['map'])
        w.hero = WD.Mover(*g.spawn(1))
        w._invulnerable = True
        g.attach(w)
        return g, w

    def tdm(self, size=6):
        now = time.time()
        b = TDM.bracket(20)
        mode = TDM.TeamDeathmatch(self.pr, Shop(), log=LOG)
        own = TDM.pick_bots(1, b, 20, now, set())[:size]
        opp = TDM.pick_bots(2, b, 20, now, {x.uid for x in own})[:size]
        self.g = g = TDM.Match(mode, 1, b['map'], 1, 2, own, opp, now)
        mode.match = g
        self.y.run_deferred()
        w = self.world(b['map'])
        w.hero = WD.Mover(*g.spawn(1))
        w._invulnerable = True
        g.attach(w)
        return g, w


def ships(w):
    return [n for n in w.npcs.values() if n.bot is not None and n.alive]


class Waiting(Base):
    def test_sc_countdown_alive_inside_the_start_area(self):
        """Before: every bot was stopped (_stop) for the whole 30 s countdown."""
        g, w = self.sc()
        start = {}
        out, fired = [], []

        def each(now):
            for n in ships(w):
                x, y = n.mover.pos(now)
                start.setdefault(n.id, (x, y))
                sx, sy = g.spawn(n.bot.company)
                if math.hypot(x - sx, y - sy) > SC.D['home_radius']:
                    out.append(n.id)
                if n.fire or n.target is not None:
                    fired.append(n.id)
        self.run_for(w, SC.D['start_sec'] - 0.5, each)
        moved = [n for n in ships(w) if math.hypot(n.mover.pos(CLOCK[0])[0] - start[n.id][0], n.mover.pos(CLOCK[0])[1] - start[n.id][1]) > 100
                 or n.movement is not None]
        self.assertGreaterEqual(len(ships(w)), 15)
        self.assertGreater(len(moved), len(ships(w)) // 2)
        self.assertLess(len(moved), len(ships(w)) + 1)
        self.assertEqual(out, [])
        self.assertEqual(fired, [])

    def test_tdm_start_phase_alive(self):
        g, w = self.tdm()
        start = {}
        out = []

        def each(now):
            for n in ships(w):
                x, y = n.mover.pos(now)
                start.setdefault(n.id, (x, y))
                if math.hypot(x - g.spawn(n.bot.company)[0], y - g.spawn(n.bot.company)[1]) > TDM.D['start_zone_radius']:
                    out.append(n.id)
        self.run_for(w, TDM.D['start_phase_sec'] - 0.5, each)
        moved = [n for n in ships(w) if math.hypot(n.mover.pos(CLOCK[0])[0] - start[n.id][0], n.mover.pos(CLOCK[0])[1] - start[n.id][1]) > 100]
        self.assertGreater(len(moved), len(ships(w)) // 2)
        self.assertEqual(out, [])


class SectorPlay(Base):
    def test_fights_happen_at_the_points(self):
        """Before: about 20% of the bot-seconds were inside a control radius and 60% were spent firing outside any (match_lab)."""
        g, w = self.sc()
        R = SC.D['sector_radius']
        seen = [0, 0]
        tick = [0]

        def each(now):
            tick[0] += 1
            if now < g.attack_at + 40 or tick[0] % 10:
                return
            for n in ships(w):
                x, y = n.mover.pos(now)
                seen[0] += 1
                seen[1] += any(math.hypot(x - s['x'], y - s['y']) <= R for s in g.sectors)
        self.run_for(w, SC.D['start_sec'] + 160, each)
        self.assertGreater(seen[1] / max(1, seen[0]), 0.5, seen)
        self.assertTrue(any(s['owner'] for s in g.sectors))

    def test_player_point_gets_pilots_and_hurt_pilot_repairs(self):
        g, w = self.sc()
        self.run_for(w, SC.D['start_sec'] + 1)
        s = g.sectors[3]
        w.hero = WD.Mover(s['x'], s['y'])
        g._tt = None
        P = TT.sc_plan(g, w, CLOCK[0])
        mine = [u for u, (i, k) in P['a'].items() if i == 3 and u in g.stats and g.stats[u]['company'] == 1]
        self.assertGreaterEqual(len(mine), 2)
        n = next(n for n in ships(w) if n.bot.company == 1)
        n.hp, n.shield = 1, 0
        sx, sy = g.spawn(1)
        d0 = math.hypot(n.mover.pos(CLOCK[0])[0] - sx, n.mover.pos(CLOCK[0])[1] - sy)
        self.run_for(w, 12)
        self.assertTrue(n.__dict__.get('tt_repair') or n.hp > 1)
        if n.alive and n.__dict__.get('tt_repair'):
            self.assertLess(math.hypot(n.mover.pos(CLOCK[0])[0] - sx, n.mover.pos(CLOCK[0])[1] - sy), d0 + 1)

    def test_unwinnable_contested_point_is_given_up(self):
        g, w = self.sc(size=6)
        self.run_for(w, SC.D['start_sec'] + 1)
        s = g.sectors[0]
        foes = [n for n in ships(w) if n.bot.company == 2]
        for n in foes:
            n.mover = type(n.mover)(s['x'] + random.uniform(-100, 100), s['y'] + random.uniform(-100, 100))
        mine = [n for n in ships(w) if n.bot.company == 1]
        for n in mine[2:]:
            n.__dict__['tt_repair'] = True                   # only two free pilots against six
        g._tt = None
        P = TT.sc_plan(g, w, CLOCK[0])
        self.assertFalse(any(P['a'].get(n.id, (None,))[0] == 0 for n in mine[:2]), P['a'])
        for n in mine[2:]:
            n.__dict__['tt_repair'] = False
        g._tt = None
        P = TT.sc_plan(g, w, CLOCK[0] + 1)                  # six free against six: one more is needed, also not enough
        self.assertEqual(sum(1 for n in mine if P['a'].get(n.id, (None,))[0] == 0), 0)


class DeathmatchPlay(Base):
    def test_shared_focus_and_regroup(self):
        g, w = self.tdm()
        self.run_for(w, TDM.D['start_phase_sec'] + 1)
        own = [n for n in ships(w) if n.bot.company == 1]
        opp = [n for n in ships(w) if n.bot.company == 2]
        cx, cy = 5000, 3275
        for i, n in enumerate(own):
            n.mover = type(n.mover)(cx - 300 + 60 * i, cy - 200)
        for i, n in enumerate(opp[:3]):
            n.mover = type(n.mover)(cx + 200 * i, cy + 300)
        opp[1].hp = 1000                                     # the weakest
        g._tt = None
        for n in own:
            n.next_think = 0
        self.run_for(w, 3)
        targets = [n.target for n in own if n.alive and n.target is not None]
        self.assertTrue(targets)
        top = max(set(targets), key=targets.count)
        self.assertGreaterEqual(targets.count(top) / len(targets), 0.6, targets)
        # a respawned pilot waits at the spawn while the team fights far away
        n = own[0]
        g.stats[n.id]['deaths'] = 1
        n.__dict__.pop('tt_spawned', None)
        sx, sy = g.spawn(1)
        n.mover = type(n.mover)(sx, sy)
        for m in own[1:]:
            m.__dict__['tt_spawned'] = 0
        g._tt = None
        self.assertTrue(TT.tdm_think(g, w, n, CLOCK[0] + 1.5))
        self.assertGreater(n.tt_regroup, CLOCK[0])
        self.assertLessEqual(math.hypot(n.mover.pos(CLOCK[0] + 1.5)[0] - sx, n.mover.pos(CLOCK[0] + 1.5)[1] - sy), TDM.D['start_zone_radius'])


class BeaconPlay(Base):
    def test_raid_party_and_image(self):
        ctb = CB.CaptureBeacon(self.pr, None, log=LOG)
        w = self.world(2)
        ctb.attach(w)
        for b in self.y.bots:
            b.o = (lambda b: lambda k: 0.9 if k == 'sociability' else b.k['personality']['traits'][k])(b)
        party = 0
        for _ in range(8):
            ctb.next_raid = 0
            ctb.raid_tick(w, CLOCK[0])
            r = ctb.raider
            self.assertIsNotNone(r)
            party = max(party, len(r['party']))
            if r['party']:
                break
            ctb.end_raid(w)
        self.assertGreater(party, 0)
        r = ctb.raider
        self.y.run_deferred()
        w._bot_t = 0
        BG.tick(w, CLOCK[0])
        car = r['bot'].body
        self.assertIsNotNone(car)
        zx, zy = CB.zone(r['beacon'])
        car.mover = type(car.mover)(zx, zy)
        TT.ctb_think(ctb, w, car, CLOCK[0])
        self.assertTrue(r['carrying'])
        self.assertEqual(car.images['ctb'][0], 'CTBBeaconCapturedCommand')
        bots = [r['bot']] + list(r['party'])
        ctb.end_raid(w)
        self.assertNotIn('ctb', car.images)
        self.assertTrue(all(b.target is None for b in bots))

    def test_hunters_go_for_the_player_carrier(self):
        ctb = CB.CaptureBeacon(self.pr, None, log=LOG)
        w = self.world(6)                                    # EIC's X-2: the player steals the MMO beacon there
        w.hero = WD.Mover(4500, 4000)
        w.running = True                                     # a running session (can_attack_player)
        ctb.attach(w)
        ctb.carrying = CB.beacon(2, 1)
        eic = [b for b in self.y.bots if b.company == 2][:6]
        for i, b in enumerate(eic):
            n = BG.BotShip(b, 4800 + 100 * i, 4200, CLOCK[0])
            w.npcs[n.id] = n
        TT.carrier_watch(ctb, w, CLOCK[0])
        on = [n for n in w.npcs.values() if n.bot is not None and n.target == w.hid]
        self.assertGreater(len(on), 0)
        self.assertLessEqual(len(on), TT.CARRIER_HUNT)


class BallPlay(Base):
    def test_losing_company_attacks_the_shooters(self):
        sb = SB.Spaceball(self.pr, None, log=LOG)
        w = self.world(16)
        ball = w.spawn_npc_at(SB.D['npc'], 10000, 6500)
        sb.world, sb.ball, sb.owner = w, ball, 2
        eic = [b for b in self.y.bots if b.company == 2][:3]
        mmo = [b for b in self.y.bots if b.company == 1][:4]
        for i, b in enumerate(eic + mmo):
            n = BG.BotShip(b, 9800 + 60 * i, 6600, CLOCK[0])
            n.attack_until = CLOCK[0] + 60                     # fighting: out of any peace zone rule
            w.npcs[n.id] = n
            if b.company == 2:
                n.target = ball.id
            n.tt_ball = (True, CLOCK[0] + 999)
        hit = set()
        for _ in range(10):
            TT.spaceball_bots(sb, w, ball, CLOCK[0])
            hit |= {n.target for n in w.npcs.values() if n.bot is not None and n.bot.company == 1 and n.target not in (None, ball.id)}
            for n in w.npcs.values():
                if n.bot is not None and n.bot.company == 1:
                    n.target = None
        self.assertTrue(hit & {b.uid for b in eic}, hit)


class Callouts(unittest.TestCase):
    def test_rate_limit(self):
        got = []

        class B:
            name = 'x'

            def event(self, kind, **f):
                got.append((kind, f))

        class N:
            bot = B()
        TT.say(N, 'push', 100.0, point=2)
        TT.say(N, 'push', 110.0, point=2)
        TT.say(N, 'defend', 121.0, point=1)
        self.assertEqual(got, [('team', {'sub': 'push', 'point': 2}), ('team', {'sub': 'defend', 'point': 1})])


if __name__ == '__main__':
    unittest.main()
