"""Development wave 2026-11-23 (PF, item 20): performance regression tests for the hot paths the 2026-11-22 audit measured.

A future change that makes one of these paths clearly slower fails here. Measurements (tools/perf/hotpaths.py, in this process, no client,
no sockets, temp saves) prefer, in this order: counters that do not depend on the machine (lock acquisitions, calls, sends, bots per lock
hold); wall time relative to a fixed pure-Python workload measured interleaved in the same process (hotpaths.relative: the best of 15 runs
of each, so a loaded machine slows both sides); absolute wall time only as best-of-N against a documented budget.
Thresholds: counters near today's value (they are exact from run to run); relative values 3x today's median (20 runs on 2026-11-23,
6 of them under load: the slowest run at most +30% over the median, so 3x is >= 2.3x the slowest); absolute values >= 14x and never
below the documented budget. Ranges in the comments are min-max of those 20 runs.
Re-measure: python -I tools/perf/hotpaths.py [world bots packets saves panel pack]; OO_PERF_RECORD=<file> appends every measured value.

  world step (270 aliens, map 5, npc_count x6) / with a bot pack / packet path / profile and pack save / panel polls
  the bot manager's tick with 500 and 1500 bots: test_performance_bot_tick.py
"""
import os
import sys
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'perf'))
import local_only              # noqa: E402
if not local_only.missing('tools/perf/hotpaths.py'):
    import hotpaths as HP      # noqa: E402  (temp save/log folders and game.py's log folder before any server module)


def tearDownModule():
    if 'HP' not in globals():
        return
    import settings as SET
    SET.configure(path=False)


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class WorldStep(unittest.TestCase):
    """One busy map: 270 aliens (map 5 with the panel's alien count x6, the audit's case), all attacking the hero; 45 aliens (x1) for
    the growth check. Steps run as World.loop runs them (world lock, one batch per step) on a virtual 0.1 s clock."""

    @classmethod
    def setUpClass(cls):
        cls.w, cls.w1 = HP.busy_world(6), HP.busy_world(1)
        HP.steps(cls.w, 30)
        HP.steps(cls.w1, 30)

    @classmethod
    def tearDownClass(cls):
        cls.w.stop()
        cls.w1.stop()

    def test_fixture_is_the_audit_case(self):
        self.assertEqual((HP.aliens(self.w), HP.aliens(self.w1)), (270, 45))

    def test_counters_per_step(self):
        import settings as SET
        c = HP.record('world_counters', **HP.world_counters(self.w, 100))
        # settings: a fresh read takes no lock (X2/A1-P06). Today 0 in 100 steps (0.3 s); at most one refresh per REFRESH_SEC of wall
        # time, +3. Every read under the lock again (the code before X2): 123,219 in 100 steps
        self.assertLessEqual(c['settings_locks'], c['wall_s'] / SET.REFRESH_SEC + 3, c)
        # p.mods(): the aliens' shots of one step share one (SW1 shot_memo). Today 15.31 per step in every run; without the memo 36.5;
        # 23 = 1.5x today
        self.assertLessEqual(c['mods_per_step'], 23, c)
        # everything a step sends goes in one batch at its end (World.loop): at most one send_raw per step (today 94 in 100 steps);
        # unbatched, every w.send went out on its own: 2378 in 100 steps
        self.assertLessEqual(c['sends'], c['steps'], c)

    def test_step_cost_relative(self):
        r, ms, cal = HP.relative(lambda: HP.steps(self.w, 10))
        HP.record('world_step_rel', rel=r, ms10=ms, cal=cal)
        # 10 steps at 270 aliens: median 9.3 calibration units (8.2-12.0; 26 ms, cal 2.8 ms). 28 = 3x: the same step 5x slower gave
        # 45.7, an alien loop that scans every other alien 90; 28 units = ~8 ms per step, far inside the 100 ms step budget
        self.assertLess(r, 28, (r, ms, cal))

    def test_step_grows_linearly_with_aliens(self):
        r, a, b = HP.ratio(lambda: HP.steps(self.w, 10), lambda: HP.steps(self.w1, 10))
        HP.record('world_step_ratio', ratio=r, ms270=a, ms45=b)
        # 6x the aliens: median 4.35x the step time (4.28-4.73; linear, S2/A1: no O(n^2)). Every alien looking for its nearest other
        # alien (O(n^2)) gave 20.6; 12 = 2.5x the slowest run
        self.assertLess(r, 12, (r, a, b))

    def test_step_within_the_slow_threshold(self):
        import world
        best = min(sum(HP.steps(self.w, 10)) / 10 for _ in range(5))
        HP.record('world_step_abs', best_mean_ms=best)
        # absolute, best of 5 blocks of 10 steps: median 2.6 ms per step (2.56-3.73). The loop counts a step over Metrics.SLOW_MS
        # (50 ms) as lag, the budget is 100 ms (one step interval): 50 ms = 19x today, the documented limit (20x slower: 53.7)
        self.assertLess(best, world.Metrics.SLOW_MS, best)


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class WorldWithBots(unittest.TestCase):
    """The world loop with a bot pack: 300 Normal-mode bots online, 40 of them ships on the map (max_concrete), the rest abstract.
    The world thread must never wait on the bot lock (a 1500-bot tick holds it up to ~1 s: the 2026-11-06 freezes, SW5-07)."""

    @classmethod
    def setUpClass(cls):
        cls.w = HP.busy_world(1)
        cls.y = HP.bot_pack(300)
        cls.ships = HP.bots_on_map(cls.w, cls.y)
        HP.steps(cls.w, 20)

    @classmethod
    def tearDownClass(cls):
        from bot import manager as MGR
        cls.w.stop()
        MGR.ACTIVE = None

    def test_fixture_has_ships_and_abstract_bots(self):
        self.assertGreaterEqual(self.ships, 30)
        self.assertGreaterEqual(sum(b.online for b in self.y.bots) - self.ships, 200)

    def test_world_thread_never_waits_without_a_limit(self):
        import threading
        cl = self.y.lock = HP.CountingLock(self.y.lock)
        try:
            HP.steps(self.w, 50)
        finally:
            self.y.lock = cl.lock
        me = threading.get_ident()
        mine = [t for i, t in cl.bounded if i == me]
        HP.record('bots_lock_counter', unbounded=cl.unbounded.count(me), bounded=len(mine), timeouts=sorted(set(mine)))
        # counter: today 0 unbounded and 6-8 tries of 0.02 s in 50 steps (ship.tick once a second). Any `with y.lock` or acquire()
        # without a timeout on the world thread is the freeze of 2026-11-06 (ship.tick waiting for the lock: 50 in 50 steps)
        self.assertEqual(cl.unbounded.count(me), 0)
        self.assertTrue(mine and max(mine) <= 0.05, mine)

    def test_steps_go_on_while_a_bot_tick_holds_the_lock(self):
        in_time, sec = HP.lock_watch(self.y, self.w, 30, hold_max=8.0)
        HP.record('bots_lock_hold', in_time=in_time, sec=sec)
        # 30 steps while another thread holds the bot lock: today done in 0.77-0.82 s while it is still held. A step that waits
        # finishes only when the holder gives up after 8 s (10x today's time; ship.tick waiting: not in time, 8.04 s)
        self.assertTrue(in_time, sec)

    def test_step_cost_with_bots_relative(self):
        r, ms, cal = HP.relative(lambda: HP.steps(self.w, 10))
        HP.record('bots_step_rel', rel=r, ms10=ms, cal=cal)
        # 10 steps (45 aliens + 40 bot ships): median 3.6 units (3.35-4.33); 11 = 3x (the step 5x slower: 17.9)
        self.assertLess(r, 11, (r, ms, cal))


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class PacketPath(unittest.TestCase):
    """Packets: encode + frame and decode of the world's real batched messages (laser runs, misses, moves, hits of a 270-alien fight),
    and the client's most frequent request (MoveRequest) through Session.run: framing, decode, packet lock, on_packet with its log line."""

    @classmethod
    def setUpClass(cls):
        import protocol as P
        w = HP.busy_world(6)
        HP.steps(w, 30)
        col = []
        HP.steps(w, 30, col)
        w.stop()
        cls.msgs = [m for b in col for m in b]
        cls.payloads = [P.encode_message(n, f) for n, f in cls.msgs]
        cls.s = HP.session()
        cls.frames = HP.move_requests(2000)

    def test_batch_encode_per_message(self):
        import game
        r, ms, cal = HP.relative(lambda: game.encode(self.msgs))
        per = r * 1000 / len(self.msgs)
        HP.record('packets_encode', rel_per_1000=per, us_per_msg=ms * 1000 / len(self.msgs), msgs=len(self.msgs))
        # 1000 messages: median 2.42 units (1.98-2.51; 6.8 us per message, A1 measured 8.8 us for MoveCommand); 7.5 = 3.1x (encode
        # 5x slower: 12.5; every world message also logged like a session message: 4.7, 2x, not caught)
        self.assertGreater(len(self.msgs), 300)
        self.assertLess(per, 7.5, (per, ms, cal))

    def test_decode_per_message(self):
        import protocol as P
        r, ms, cal = HP.relative(lambda: [P.decode_message(p) for p in self.payloads])
        per = r * 1000 / len(self.payloads)
        HP.record('packets_decode', rel_per_1000=per, us_per_msg=ms * 1000 / len(self.payloads))
        # 1000 messages: median 3.31 units (2.66-3.39; 9.3 us, A1: 15.9 us); 10 = 3x (decode 5x slower: 17.4)
        self.assertLess(per, 10, (per, ms, cal))

    def test_move_request_dispatch(self):
        r, ms, cal = HP.relative(lambda: HP.dispatch(self.s, self.frames), 3, 2)
        per = r * 1000 / 2000
        HP.record('packets_dispatch', rel_per_1000=per, us_per_packet=ms * 1000 / 2000)
        # 1000 MoveRequests: median 6.0 units (4.3-6.6; 17 us each). gs.log opened per line again (A1-P04): 72; 18 = 3x
        # (on_packet alone 5x slower: 17.8, just under)
        self.assertLess(per, 18, (per, ms, cal))

    def test_log_keeps_one_handle(self):
        import builtins
        import game
        opens = [0]

        def counting(*a, **kw):
            opens[0] += 1
            return builtins.open(*a, **kw)
        game.log('perf test')
        game.open = counting
        try:
            HP.dispatch(self.s, self.frames)
        finally:
            del game.open
        HP.record('packets_log_opens', opens=opens[0])
        # counter: 2000 MoveRequests write 2000 log lines through the one open handle: 0 opens in every run (1 allowed); opening
        # per line (before X1): 2002
        self.assertLessEqual(opens[0], 1)


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class Saves(unittest.TestCase):
    """The profile save (every 10 s, a ~350 KB profile like the user's) and the bot pack save (every minute, 1500 bots, 3 MB): the
    pack save holds the bot lock only in Manager.SAVE_CHUNK slices, so the world loop is not blocked while it runs."""

    @classmethod
    def setUpClass(cls):
        cls.p = HP.big_profile()
        cls.p.save(force=True)
        cls.y = HP.bot_pack(1500)
        cls.y.state_path = os.path.join(HP.TMP, 'pf_saves_state.json')
        cls.y.save(time.time())

    @classmethod
    def tearDownClass(cls):
        from bot import manager as MGR
        MGR.ACTIVE = None

    def test_profile_serialization_relative(self):
        r, ms, cal = HP.relative(self.p._text)
        HP.record('saves_profile_text', rel=r, ms=ms, kb=os.path.getsize(self.p.path) // 1024)
        # the save's CPU part (json of the whole profile, 400 KB here, under the profile lock): median 0.455 units (0.447-0.477;
        # 1.3 ms); 1.4 = 3.1x (5x slower: 2.33; a deep copy + sort_keys before the dump: 0.94, not caught)
        self.assertLess(r, 1.4, (r, ms, cal))

    def test_profile_save_absolute(self):
        best = HP.best(lambda: self.p.save(force=True), 5)
        HP.record('saves_profile_abs', best_ms=best)
        # absolute (write, fsync and replace: the disk), best of 5: median 3.06 ms (2.99-4.80; audit S1: 4-7 ms); 50 ms = 16x, room
        # for a slow disk; the profile lock is held this long against the world and packet threads (20x slower: 63-66)
        self.assertLess(best, 50, best)

    def test_pack_save_holds_the_lock_in_slices(self):
        from bot import manager as MGR
        c = HP.record('saves_pack', **HP.pack_save(self.y))
        # counter: at most SAVE_CHUNK (50) bots serialized per hold of the bot lock, never more than 100, so 1500 bots take >= 15
        # holds (today exactly 50 and 31 in every run); the whole record in one hold (froze the world loop every minute, 2026-11-06): 1500
        self.assertLessEqual(c['max_bots_per_hold'], min(MGR.SAVE_CHUNK, 100), c)
        self.assertGreaterEqual(c['holds'], c['bots'] // 100, c)
        # the world thread keeps getting the lock during the save: its longest wait 0.0008-0.0063 ms of a 62-102 ms save; in one
        # hold it waited 36-48 ms (0.5-0.74 of the save). 0.35 of the save time, measured in the same run
        self.assertLess(c['max_wait_ms'], 0.35 * c['save_ms'], c)

    def test_pack_save_cost_relative(self):
        r, ms, cal = HP.relative(lambda: self.y.save(time.time()), 3, 2)
        HP.record('saves_pack_rel', rel=r, ms=ms, kb=os.path.getsize(self.y.state_path) // 1024)
        # 1500 level-1 bots, 3 MB: median 22.2 units (19.9-23.4; 62 ms); 65 = 2.9x (a deep copy of every bot record: 42.6, not caught)
        self.assertLess(r, 65, (r, ms, cal))


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class PanelPolls(unittest.TestCase):
    """The panel's request handlers called directly (no HTTP): /api/status (polled every 0.5 s while the game runs) warm and with its
    poll caches cleared (A1-P01/X1), the settings page, the live card (a live_status.json written by live_status.snapshot of a busy world
    with a bot pack), the bots page with a 1500-bot pack and its state file. The automatic client search is a fixed stand-in (the real
    one globs this machine's disks: its cost is the disk's, not the panel's)."""

    @classmethod
    def setUpClass(cls):
        import game
        import live_status as LS
        import panel as PN
        from bot import manager as MGR
        cls.PN = PN
        cls._candidates = PN.IST.candidates
        PN.IST.candidates = lambda: []
        cls.w = HP.busy_world(1)
        y = HP.bot_pack(300)
        HP.bots_on_map(cls.w, y)
        game.CURRENT = types.SimpleNamespace(world=cls.w, play_start=time.time())
        cls.snapshot = staticmethod(lambda: LS.snapshot(game))
        LS.write(os.path.join(PN.PTH.LOGS, 'live_status.json'), cls.snapshot())
        cls.pid = PN.BT.create('pf', count=1500)
        y2 = MGR.Manager(dict(PN.BT.read(cls.pid), mode='normal'), PN.BT.state_path(cls.pid), log=lambda *_: None)
        y2.save(time.time())
        MGR.ACTIVE = y

    @classmethod
    def tearDownClass(cls):
        import game
        from bot import manager as MGR
        cls.PN.IST.candidates = cls._candidates
        cls.w.stop()
        game.CURRENT = None
        MGR.ACTIVE = None

    def cold(self):
        self.PN._AUTO['at'] = -1e9
        self.PN._EVENTS.clear()

    def test_status_poll_warm_and_cold(self):
        PN = self.PN
        PN.h_get('/api/status', {})
        w = HP.relative(lambda: PN.h_get('/api/status', {}))
        c = HP.relative(lambda: (self.cold(), PN.h_get('/api/status', {})))
        HP.record('panel_status', warm_rel=w[0], warm_ms=w[1], cold_rel=c[0], cold_ms=c[1], warm_cold=w[1] / c[1])
        # warm: median 0.128 units (0.090-0.133; 0.36 ms); 0.4 = 3.1x. Cold (event list recomputed): 1.68 units (1.50-1.72;
        # 4.7 ms); 5 = 3x. Warm / cold in the same run: 0.077 (0.075-0.097); without the poll caches (POLL_CACHE_SEC -1) a warm poll
        # costs a cold one: 1.68 units, ratio ~1; 0.35
        self.assertLess(w[0], 0.4, w)
        self.assertLess(c[0], 5, c)
        self.assertLess(w[1] / c[1], 0.35, (w, c))

    def test_settings_page(self):
        PN = self.PN
        r = HP.relative(lambda: [PN.h_get('/api/settings', {}) for _ in range(10)])
        HP.record('panel_settings', rel10=r[0], ms10=r[1])
        # 10 calls: median 1.28 units (1.25-1.33; 0.36 ms each); 4 = 3.1x (5x slower: 6.6)
        self.assertLess(r[0], 4, r)

    def test_live_card(self):
        PN = self.PN
        d = PN.h_get('/api/live', {})
        self.assertTrue(d['exists'], d)
        self.assertEqual(d['state']['world']['alien'], 45)
        r = HP.relative(lambda: [PN.h_get('/api/live', {}) for _ in range(10)])
        s = HP.relative(lambda: [self.snapshot() for _ in range(10)])
        HP.record('panel_live', rel10=r[0], ms10=r[1], snapshot_rel10=s[0], snapshot_ms10=s[1])
        # the panel's read of the file (polled every 2 s on the live card), 10 calls: median 0.435 units (0.426-0.512; 0.12 ms each);
        # 1.3 = 3x (the read 5x slower: 1.91). The game side's snapshot (every 2 s from its own thread, holding the GIL against the
        # world loop; 45 aliens + 40 bot ships, 300 bots counted), 10 calls: 1.53 units (1.49-1.61; 0.43 ms each); 4.5 = 2.9x
        self.assertLess(r[0], 1.3, r)
        self.assertLess(s[0], 4.5, s)

    def test_bots_page(self):
        PN = self.PN
        self.assertEqual(PN.h_get('/api/bots', {})['entries'][0]['count'], 1500)
        r = HP.relative(lambda: PN.h_get('/api/bots', {}), 3, 2)
        e = HP.relative(lambda: PN.h_get('/api/bot', {'id': self.pid}), 3, 2)
        HP.record('panel_bots', list_rel=r[0], list_ms=r[1], editor_rel=e[0], editor_ms=e[1])
        # opening the Bots page (/api/bots: every pack's summary parses its 3 MB state file): median 13.5 units (13.1-16.1; 39 ms);
        # 40 = 3x (file parsing 5x slower: 62.8). The pack editor (/api/bot: parses the state file 3 times and the pack file 3 times):
        # 43.6 units (41.5-53.0; 122 ms); 130 = 3x. Neither is polled
        self.assertLess(r[0], 40, r)
        self.assertLess(e[0], 130, e)


if __name__ == '__main__':
    unittest.main(argv=HP.ARGV)
