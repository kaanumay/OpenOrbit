"""Audit 2026-11-22 (S7): progression, quests, passes, the event calendar and rankings. No client, ports or real saves."""
import datetime, json, os, subprocess, sys, tempfile, time, types, unittest
from unittest import mock

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_s7_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'test'))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import test_pve_events as T        # noqa: E402  (profile and shop helpers; sets argv and a temporary folder)
import achievement as ACV            # noqa: E402
import season as SE                  # noqa: E402
import ranks as RT                   # noqa: E402
import monthly_rankings as MR        # noqa: E402
import title_hunt as TH              # noqa: E402
import event_end as ES               # noqa: E402
import event_maps as EVM             # noqa: E402
import event_calendar as CAL         # noqa: E402
import extra_events as EXE           # noqa: E402
from legacy_protocol import legacy   # noqa: E402

LOG = lambda *a: None


def ts(*a):
    return time.mktime(datetime.datetime(*a).timetuple())


def calendar(case):
    """Yearly events by the calendar (test_pve_events runs with --event none)."""
    p = mock.patch.object(CAL, 'MODE', 'calendar')
    p.start()
    case.addCleanup(p.stop)


class AchievementData(unittest.TestCase):
    """K3-02: the 2026-11 season had no achievement (data from an older client bundle): its progress went to 202608's."""

    def test_season_202611_has_its_own_group(self):
        a = ACV.ACH.get('achievement_seasonpass_202611')
        self.assertIsNotNone(a)
        self.assertEqual(a['group'], 'SEASONPASS_Q15')
        self.assertEqual([lv['title'] for lv in a['levels']], ['title_seasonpass_202611_1', 'title_seasonpass_202611_2'])
        self.assertNotIn('null', ACV.ACH)                 # game.xml's <achievements> element is not an achievement

    def test_every_season_maps_to_its_own_achievement(self):
        """Fails loudly when a new season has no achievement in the client data (it would silently take the previous season's)."""
        seen = {}
        for sid in SE.seasons()[1:]:                     # the first season (2023-05) has none in the client either
            with mock.patch.dict(SE.ACTIVE, {'sid': sid}):
                g = SE.achievement_group()
            self.assertIsNotNone(g, sid)
            self.assertNotIn(g, seen, '%s maps to %s, already used by %s' % (sid, g, seen.get(g)))
            seen[g] = sid

    def test_existing_title_ids_did_not_move(self):
        """The client selects a title by id (AchievementListRequest.displayTitleId): an id that moved selects another title in old saves."""
        try:
            old = json.loads(subprocess.run(['git', 'show', 'HEAD:server/data/achievements.json'], cwd=ROOT, capture_output=True,
                                            check=True).stdout.decode('utf8'))['titles']
        except (OSError, subprocess.CalledProcessError, ValueError):
            self.skipTest('no git')
        for k, v in old.items():
            self.assertEqual(ACV.TITLES.get(k), v, k)
        self.assertEqual(len(set(ACV.TITLES.values())), len(ACV.TITLES))


class BoxIds(unittest.TestCase):
    def test_pirate_raid_boxes_are_drawable(self):
        """K3-03: the client's id is ' box_UBERSABOTEUR_BOX' (a leading space; CollectPattern does not trim): that box was never drawn."""
        for s in CAL.EVENTS['pirate_raid'].get('map_extra', []):
            for row in s.get('box_drop', {}).values():
                self.assertNotEqual(row['type'], 'UBERSABOTEUR_BOX')


class AchievementNotice(unittest.TestCase):
    def test_notice_waits_until_the_map_is_loaded(self):
        """The client drops 0|A|ACG while MapInfo.IsMapLoaded / IsHeroLoaded are false (before ShipInitializationCommand): an achievement
        finished at LoginRequest (monthly rank, Season Pass level in the login bundle) never showed."""
        pr = T.new_profile('s7_ach')
        a = ACV.Achievements(pr, LOG)
        sent, ready = [], [False]
        a.send, a.ready = sent.extend, lambda: ready[0]
        done = a.event('monthly_general')
        self.assertTrue(done)
        self.assertEqual(sent, [])
        ready[0] = True
        out = a.flush()
        self.assertTrue(any('|ACG|achievement_monthlyranking-general' in m[1]['message'] for m in out), out)
        self.assertEqual(a.flush(), [])


class MonthlyRank(unittest.TestCase):
    def test_month_payout_once_when_the_clock_goes_back(self):
        pr = T.new_profile('s7_rank')
        pr.d['pilot']['ep'] = 10 ** 7
        pr.d['rank'] = {'day': '2026-11-30', 'ay': '2026-11', 'rank': 21, 'points': 0,
                        'history': {'2026-10-31': {'points': -1, 'ep': 0, 'honor': 0}, '2026-11-15': {'points': 0, 'ep': 0, 'honor': 0}}}
        tokens = lambda: pr.resource(RT.CHAMPION)
        p = mock.patch.object(RT, 'rank_of', lambda p, pts, now=None: 21)         # the top rank every day (General of the Month tier)
        p.start()
        self.addCleanup(p.stop)
        RT.daily_rank(pr, ts(2026, 12, 1, 12))
        self.assertEqual(tokens(), 100)
        RT.daily_rank(pr, ts(2026, 11, 20, 12))         # clock set back a month
        RT.daily_rank(pr, ts(2026, 12, 2, 12))          # and forward again
        self.assertEqual(tokens(), 100)

    def test_running_month_is_not_paid_when_the_clock_goes_back(self):
        pr = T.new_profile('s7_mr')
        sh = T.shop(pr)
        MR.record(pr, 'ebl', 40, ts(2026, 11, 15, 12))
        m = MR.MonthlyRankings(pr, sh, LOG)
        m.settle(ts(2026, 10, 20, 12))
        self.assertFalse(pr.d['monthly']['ebl']['month'].get('paid'))
        m.settle(ts(2026, 12, 2, 12))
        self.assertTrue(pr.d['monthly']['ebl']['month'].get('paid'))

    def test_bot_rows_carry_their_update_time(self):
        bot = types.SimpleNamespace(k={}, name='Bot')
        MR.record_bot(bot, 'astral', 4, ts(2026, 11, 3, 10))
        e = bot.k['modes']['astral']['month']
        self.assertEqual(e['at'], int(ts(2026, 11, 3, 10) * 1000))
        y = types.SimpleNamespace(lock=mock.MagicMock(), bots=[types.SimpleNamespace(name='Bot', k=bot.k)])
        pr = T.new_profile('s7_mr2')
        with mock.patch('bot.manager.ACTIVE', y):
            r = MR.rows(pr, 'astral', '2026-11')
        self.assertEqual(r[0][:4], (1, 'Bot', 2000, False))
        self.assertEqual(r[0][4], e['at'])


AUG = (2026, 8, 15, 12, 30)               # Pursuit of Prestige's first 2026 run, inside the 12-14 window


class PrestigeTitles(unittest.TestCase):
    def setUp(self):
        calendar(self)
        self.pr = T.new_profile('s7_th')
        self.sh = T.shop(self.pr)
        self.th = TH.TitleHunt(self.pr, self.sh, LOG)

    def hold(self, tid, start, **f):
        self.th.st['titles'][str(tid)] = dict(owner='player', map=0, class_name='X-3', name='', start=start, **f)

    def test_death_loses_the_titles(self):
        now = time.time()
        self.hold(1, now - 120)
        self.th.event('death', {})
        self.assertEqual(self.th.st['titles']['1']['owner'], 'npc')
        self.assertAlmostEqual(self.th.st['points'], 2.0, places=1)

    def test_logout_loses_the_titles_without_offline_time(self):
        now = ts(*AUG)
        self.th.st['period'] = CAL.period(TH.EVENT, now)[0]
        self.hold(1, now - 3600, seen=now - 3000)       # held 10 min in the last session, logged out 50 min ago
        th = TH.TitleHunt(self.pr, self.sh, LOG)        # the next session
        self.hold(2, now - 60)                          # (taken in this session before the first tick: kept)
        th.next_rival = now + 60                        # no virtual rival grabs the dropped title in this tick (8% each)
        th.tick(now)
        self.assertEqual(th.st['titles']['2']['owner'], 'player')
        self.assertEqual(self.th.st['titles']['1']['owner'], 'npc')
        self.assertAlmostEqual(self.th.st['points'], 10.0, places=1)

    def test_thirty_minutes_drop_only_that_title(self):
        now = ts(*AUG)
        self.th.fresh = []
        self.th.st['period'] = CAL.period(TH.EVENT, now)[0]
        self.th.was = True
        self.hold(1, now - TH.HOLD_MAX - 5)
        self.hold(2, now - 60)
        self.th.next_rival = now + 60                   # no virtual rival in this tick
        self.th.tick(now)
        self.assertEqual(self.th.st['titles']['1']['owner'], 'npc')
        self.assertEqual(self.th.st['titles']['2']['owner'], 'player')

    def test_offline_between_two_runs_pays_the_first(self):
        first, second = ts(*AUG), ts(2026, 8, 25, 12, 30)
        self.assertNotEqual(CAL.period(TH.EVENT, first)[0], CAL.period(TH.EVENT, second)[0])
        self.th.fresh = []
        self.th.st.update(period=CAL.period(TH.EVENT, first)[0], points=25.0)
        msgs = self.th.tick(second)
        self.assertTrue(any(n == 'EventRewardConfirmationCommand' for n, f in msgs), [n for n, f in msgs])
        self.assertEqual(self.th.st['period'], CAL.period(TH.EVENT, second)[0])
        self.assertEqual(self.th.st['points'], 0.0)


class EventEndConversion(unittest.TestCase):
    def test_leftovers_of_a_run_ended_offline_convert_in_the_next_run(self):
        calendar(self)
        pr = T.new_profile('s7_ee')
        sh = T.shop(pr)
        e = ES.EventEnd(pr, sh, LOG)
        last, now = ts(2025, 10, 28, 12), ts(2026, 10, 28, 12)
        self.assertTrue(CAL.is_active('halloween', last) and CAL.is_active('halloween', now))
        e.st['halloween'] = CAL.period('halloween', last)[0]
        pr.add_resource('resource_collectable_candy-corn', 500)
        honor = pr.d['pilot'].get('honourPoints', 0)
        e.tick(now)
        self.assertEqual(pr.resource('resource_collectable_candy-corn'), 0)
        self.assertEqual(pr.d['pilot'].get('honourPoints', 0) - honor, 500)
        e.tick(now)
        self.assertEqual(e.st['halloween'], CAL.period('halloween', now)[0])


class SeasonGoldPoints(unittest.TestCase):
    def test_points_waiting_for_gold_get_the_multiplier(self):
        pr = T.new_profile('s7_sp')
        s = SE.Season(pr, LOG)
        s.ensure()
        q = next(q for q in s.missions() if SE.MISSIONS[q]['gold'] and SE.points_of(q))
        s.st['done'].append(q)
        pr.add_resource(SE.GOLD_ITEM, 1)
        before = s.st['points']
        with mock.patch.object(SE.SET, 'multiplier', lambda k: 2.0):
            s.activate_items()
        self.assertEqual(s.st['points'] - before, 2 * SE.points_of(q))


class NpcEventWindow(unittest.TestCase):
    def test_section_without_boss_uses_the_no_boss_window(self):
        """Protegit has no boss: STANDARD (0) wrote "There are no %NPC% on this map" on its own map."""
        e = CAL.EVENTS['protegit']
        sec = next(s for s in ([e['map']] if isinstance(e.get('map'), dict) else []) + e.get('map_extra', []) if s.get('info'))
        hal = CAL.EVENTS['halloween']['map']
        me = EVM.MapEvents.__new__(EVM.MapEvents)
        me.w, me.mc, me.st = types.SimpleNamespace(npcs={}), 'X-2', {}
        with mock.patch.object(EVM, 'specs', lambda now=None: [('protegit', sec), ('halloween', hal)]), \
                mock.patch.object(EVM, 'spawn_times', lambda k, s, now=None: (100, 0)):
            out = {f['textKey']: f['type'] for n, f in me.info_msgs()}
        self.assertEqual(out, {'npc_chaos-protegit': 1, 'curcubitor': 0})


class ExtraSession(unittest.TestCase):
    def setUp(self):
        self.pr = T.new_profile('s7_ex')
        self.ee = EXE.ExtraEvents(self.pr, T.shop(self.pr), None, LOG)

    def test_close_frees_running_matches_and_is_idempotent(self):
        self.ee.close()                                   # nothing running
        g, h = mock.MagicMock(), mock.MagicMock()
        self.ee.tdm.match, self.ee.sc.match = g, h
        with mock.patch.object(self.ee.ctb, 'end_raid', side_effect=RuntimeError('x')) as er:
            self.ee.close()                               # one system failing does not stop the others, nothing raises
            self.ee.close()
        g.close.assert_called_with('logout')
        h.close.assert_called_with('logout')
        er.assert_called_with(None)

    def test_plutus_window_gets_its_info_outside_a_run(self):
        self.ee.event_gates = mock.MagicMock()
        self.ee.event_gates.plutus_cmds.return_value = [('PlutusInfoCommand', {})]
        with mock.patch.object(EXE.CAL, 'is_active', lambda k, now=None: k == 'plutus'):
            self.assertIn(('PlutusInfoCommand', {}), self.ee.window('plutus'))
            self.assertIn(('PlutusInfoCommand', {}), self.ee.login_msgs())          # the ready bundle
        with mock.patch.object(EXE.CAL, 'is_active', lambda k, now=None: False):
            self.assertNotIn(('PlutusInfoCommand', {}), self.ee.window('plutus'))


if __name__ == '__main__':
    unittest.main()
