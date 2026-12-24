"""Spaceball matches: one hour every second hour; the end closes the ball and the window, names the winner and pays the bonus; bots sign up."""
import datetime, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_sbm_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'server'), str(ROOT / 'server' / 'test')]
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402
sys.argv = _ARGV
import event_calendar as CAL  # noqa: E402
import spaceball as SB  # noqa: E402
from bot import brain as B, manager as MGR, personality as PS  # noqa: E402

LOG = lambda *a: None
AT = lambda h, m=0: datetime.datetime(2027, 3, 10, h, m).timestamp()


class Match(unittest.TestCase):
    def setUp(self):
        CAL.configure(['x', '--event=none'])
        self.on = 'on'                                 # switched on by hand on the panel's Events page
        self.clock = AT(19, 30)
        for p in (mock.patch.object(CAL.SET, 'event_state', lambda k: self.on if k == 'spaceball' else None),
                  mock.patch('time.time', lambda: self.clock)):
            p.start()
            self.addCleanup(p.stop)
        self.pr = T.new_profile('sbm_' + self._testMethodName, level=20, map_id=16)
        self.pr.d['pilot'].update(factionId=2)
        self.pr.window_hooks['spaceball'] = SB.active
        self.sb = SB.Spaceball(self.pr, None, log=LOG)

    def windows(self, msgs):
        return [f['visible'] for n, f in msgs if n == 'WindowItemCommand' and f['itemId'] == 'spaceball']

    def test_timetable(self):
        self.assertEqual(SB.match(AT(19, 30)), (AT(19), AT(20)))
        self.assertIsNone(SB.match(AT(20)))
        self.assertIsNotNone(SB.match(AT(21)))
        self.on = 'off'
        self.assertIsNone(SB.match(AT(19, 30)))

    def test_end_result_bonus_window_and_next_match(self):
        self.sb.login_msgs()
        w, _ = T.world(self.pr, 16)
        self.sb.attach(w)
        for _, fn in list(w.timers):
            fn()
        ball = self.sb.ball
        self.assertIsNotNone(ball)
        SB.state(self.pr)['scores']['2'] = 3
        self.clock = AT(20) + 1
        out = self.sb.tick(self.clock)
        self.assertEqual(self.windows(out), [False])
        self.assertTrue(any(n == 'MessageCommand' and 'EIC wins' in str(f) for n, f in out), out)
        self.assertFalse([n for n, f in out if n.startswith('SpaceBall')])
        self.assertNotIn(ball.id, w.npcs)
        self.assertEqual(SB.company_mods(self.pr)['ep'], 0.1)
        self.assertEqual(self.windows(self.sb.tick(self.clock + 5)), [])          # once
        self.clock = AT(21) + 1
        out = self.sb.tick(self.clock)
        self.assertEqual(self.windows(out), [True])
        self.assertEqual(SB.state(self.pr)['scores'], {'1': 0, '2': 0, '3': 0})
        SB.state(self.pr)['scores']['1'] = 1                                        # another company wins: it takes the bonus over
        self.clock = AT(22) + 1
        self.sb.tick(self.clock)
        self.assertEqual(SB.company_mods(self.pr), {})

    def test_bots_sign_up_and_leave_with_the_match(self):
        y = MGR.Manager(dict(name='sbm', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                             roster=PS.generate_roster(5, 90, (1, 1, 1), 'en')), None, log=LOG)
        old, MGR.ACTIVE = MGR.ACTIVE, y
        self.addCleanup(setattr, MGR, 'ACTIVE', old)
        for b in y.bots:
            b.k['level'] = 20
            y.entry(b, self.clock, silent=True)
            B.decision(b, y, self.clock)
        for c in (1, 2, 3):
            n = sum(b.company == c and b.target.name == 'spaceball' for b in y.bots)
            self.assertTrue(2 <= n <= SB.MATCH['squad'], n)
        self.clock = AT(20) + 1
        for b in y.bots:
            B.decision(b, y, self.clock)
        self.assertFalse([b.name for b in y.bots if b.target.name == 'spaceball'])


if __name__ == '__main__':
    unittest.main()
