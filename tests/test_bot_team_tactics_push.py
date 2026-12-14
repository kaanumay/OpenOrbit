"""Event wave 2026-11-23, agent TT round 2: grouped pushes in Sector Control, a point on everybody's way does not bind the whole team,
the X-2's own bots go for a raid, the Spaceball players leave their aliens for the ball (bot/tactics.py)."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bot_team_tactics import Base, CLOCK, ships, LOG, TT, SC, CB, SB, BG, WD  # noqa: E402


class Pushes(Base):
    def setUp(self):
        super().setUp()
        self.g, self.w = self.sc(size=6)
        self.run_for(self.w, SC.D['start_sec'] + 1)
        self.mine = [n for n in ships(self.w) if n.bot.company == 1]
        self.eic = [n for n in ships(self.w) if n.bot.company == 2]
        for n in ships(self.w):                                  # everybody at home, out of the points
            n.mover = type(n.mover)(*self.g.spawn(n.bot.company))
            n.__dict__.pop('tt_repair', None)
        for s in self.g.sectors:
            s.update(owner=0, prog_owner=0, progress=0.0)

    def test_guarded_enemy_point_gets_a_staged_push(self):
        """Round 1: a guarded enemy point was only a 'take' that one trickle after another gave up (no captures after the first quarter)."""
        g = self.g
        for i, s in enumerate(g.sectors):
            s.update(owner=2 if i == 1 else 3, prog_owner=2 if i == 1 else 3, progress=1000)
        s = g.sectors[1]
        for n in self.eic[:2]:
            n.mover = type(n.mover)(s['x'] + 50, s['y'])
        vru = [n for n in ships(self.w) if n.bot.company == 3]
        for n, i in zip(vru, (0, 2, 3)):                         # every point guarded: no free point to take instead
            n.mover = type(n.mover)(g.sectors[i]['x'], g.sectors[i]['y'] + 50)
        g._tt = None
        P = TT.sc_plan(g, self.w, CLOCK[0])
        push = P['push'].get(1)
        self.assertIsNotNone(push)
        on = [n for n in self.mine if P['a'].get(n.id) == (push['i'], 'push')]
        self.assertGreaterEqual(len(on), 3)
        self.assertFalse(push['go'])                             # nobody at the rally yet: they gather first
        rx, ry = push['rally']
        for n in on:
            n.mover = type(n.mover)(rx, ry)
        g._tt['t'] = 0                                           # the plan is due again but remembers its push (None would forget it)
        P = TT.sc_plan(g, self.w, CLOCK[0] + 1)
        self.assertTrue(P['push'][1]['go'])
        self.assertEqual(P['push'][1]['i'], push['i'])

    def test_passers_by_do_not_bind_the_defence(self):
        g = self.g
        s = g.sectors[3]
        s.update(owner=1, prog_owner=1, progress=1000)
        for k, n in enumerate(self.eic[:4]):                     # near the point, none inside
            n.mover = type(n.mover)(s['x'] + SC.D['sector_radius'] + 300, s['y'] + 80 * k)
        g._tt = None
        P = TT.sc_plan(g, self.w, CLOCK[0])
        on = [n for n in self.mine if P['a'].get(n.id, (None,))[0] == 3 and P['a'][n.id][1] == 'defend']
        self.assertLessEqual(len(on), 3)
        self.assertGreaterEqual(len(on), 1)


class OpenMap(Base):
    def test_raid_draws_the_home_bots(self):
        ctb = CB.CaptureBeacon(self.pr, None, log=LOG)
        w = self.world(2)
        w.running = True
        ctb.attach(w)
        ctb.next_raid = 0
        ctb.raid_tick(w, CLOCK[0])
        r = ctb.raider
        self.assertIsNotNone(r)
        self.y.run_deferred()
        w._bot_t = 0
        BG.tick(w, CLOCK[0])
        car = r['bot'].body
        self.assertIsNotNone(car)
        cx, cy = car.mover.pos(CLOCK[0])
        mmo = [b for b in self.y.bots if b.company == 1 and b.body is None][:6]
        for k, b in enumerate(mmo):
            n = BG.BotShip(b, cx + 300 + 60 * k, cy + 200, CLOCK[0])
            n.attack_until = CLOCK[0] + 60
            w.npcs[n.id] = n
        on = set()
        for k in range(6):
            TT.raid_watch(ctb, w, r, CLOCK[0] + k * 1.1)
            on |= {n.id for n in w.npcs.values() if n.bot is not None and n.bot.company == 1 and n.target == car.id}
        self.assertGreater(len(on), 0)
        self.assertLessEqual(sum(1 for n in w.npcs.values() if n.bot is not None and n.bot.company == 1 and n.target == car.id),
                             TT.CARRIER_HUNT)
        ctb.end_raid(w)

    def test_ball_players_leave_their_aliens(self):
        """Round 1: a bot grinding an alien (its target) was 'busy with a fight' and never played; one far from the ball never joined."""
        sb = SB.Spaceball(self.pr, None, log=LOG)
        w = self.world(16)
        ball = w.spawn_npc_at(SB.D['npc'], 10000, 6500)
        alien = w.spawn_npc_at(next(t for t in WD.CFG['types'] if t != SB.D['npc']), 3000, 3000)
        sb.world, sb.ball = w, ball
        b = [x for x in self.y.bots if x.company == 3][0]
        n = BG.BotShip(b, 3100, 3000, CLOCK[0])                  # 7,000 from the ball
        n.target = alien.id
        n.tt_ball = (True, CLOCK[0] + 999)
        w.npcs[n.id] = n
        TT.spaceball_bots(sb, w, ball, CLOCK[0])
        self.assertEqual(n.target, ball.id)


if __name__ == '__main__':
    unittest.main()
