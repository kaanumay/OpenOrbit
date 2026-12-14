"""Development wave 2026-11-23 (PF, item 20): performance regression test of the bot manager's tick with a large pack (500 and 1500 bots).

Own file: it drives the real Manager through the behavior lab's harness (community, clans, groups, auction, mail on a virtual clock, as the
2026-11-22 audit's bench_lock.py), and the harness patches modules for the whole process. The lab recorder's hooks are taken off again:
only the server's own code is measured. Manager.tick() runs entirely under the bot lock, so its time is the lock hold.
Progressive packs with signup at once (online_ratio 0.8: 159 / 483 online): a jumpstarted 1500 pack takes ~3 min to set up.
Thresholds as in test_performance_hot_paths.py (counters near today's exact value, relative values 3x today's median of 23 runs, 6 under load).
Re-measure: python -I tools/perf/hotpaths.py pack (or this file directly with OO_PERF_RECORD=<file>).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'perf'))
import local_only              # noqa: E402
if not local_only.missing('tools/perf/hotpaths.py'):
    import hotpaths as HP      # noqa: E402


@local_only.needs('tools/perf/hotpaths.py', why='needs the local hot-path measurements')
class BotPackTick(unittest.TestCase):
    SIZES = (500, 1500)

    @classmethod
    def setUpClass(cls):
        cls.r = {n: HP.pack_tick(n) for n in cls.SIZES}
        for n, v in cls.r.items():
            HP.record('pack_tick', **v)

    def test_online_bots(self):
        for n, v in self.r.items():
            self.assertGreater(v['online'], n * 0.25, v)

    def test_work_per_online_bot_does_not_grow_with_the_pack(self):
        a, b = self.r[500], self.r[1500]
        q = b['calls_per_bot'] / a['calls_per_bot']
        # counter (cProfile's function calls per online bot per tick, 20 ticks): 233.3 at 500 and 233.9 at 1500 in every run (ratio
        # 1.003). Work per bot that scans the pack (the O(n^2) company rank of 2026-11-06, the clan count SW5-10, community.all_ per
        # decision S9-01) grows with the pack; simulated (every bot counting the online pack in its tick): 1.82; 1.5
        self.assertLess(q, 1.5, (a, b))
        # and per bot at most 2x today's (234): a new per-bot cost of that size is a regression, not a feature
        self.assertLess(b['calls_per_bot'], 470, b)

    def test_tick_time_per_online_bot_does_not_grow(self):
        a, b = self.r[500], self.r[1500]
        q = b['rel_per_bot'] / a['rel_per_bot']
        # wall time per online bot, relative to the calibration measured just before each size: 0.76-1.03 in 23 runs (6 under load);
        # the simulated O(n^2) count above: 1.73; 1.5
        self.assertLess(q, 1.5, (a, b))

    def test_tick_cost_relative(self):
        b = self.r[1500]
        # median tick at 1500 bots (483 online): median 5.8 calibration units (3.7-7.4; 16-20 ms of bot lock per second); 18 = 3x,
        # below the audit's 1500-bot target (p99 ~100 ms = 35 units). The bot tick 5x slower: 26.9
        self.assertLess(b['rel_median'], 18, b)


if __name__ == '__main__':
    unittest.main(argv=HP.ARGV)
