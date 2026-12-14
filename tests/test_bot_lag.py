"""Bot lag (player reports 2026-11-06: 2-3 s freezes once 1500 bots reach level 12-14): the company rank of every bot profile must not
scan the whole company (people() asks it for every bot: O(n^2) under the bot lock)."""
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import ranks as RT


def naive(uid, company_list, points):
    others = [x for x in company_list if x[1] != uid]
    return RT.place_rank(sum(1 for x in others if (x[0], -x[1]) > (points, -uid)), len(others) + 1)


class CompanyRank(unittest.TestCase):
    def setUp(self):
        self._bots = RT._bots
        RT._bots = lambda: [object()]
        self.addCleanup(setattr, RT, '_bots', self._bots)
        self.addCleanup(RT._RANKING.clear)

    def test_same_as_full_scan(self):
        r = random.Random(5)
        for n in (0, 1, 5, 40, 700):
            lst = [(r.choice((0, 10, 10, 500, r.randint(0, 9000))), 1000 + i) for i in range(n)]
            RT._RANKING[1] = (time.time(), lst)
            for _ in range(300):
                uid = r.choice([u for _, u in lst] + [5, 999999]) if lst else 5
                points = r.choice((0, 10, 500, r.randint(0, 9000))) if r.random() < 0.7 else dict((u, p) for p, u in lst).get(uid, 3)
                self.assertEqual(RT.company_rank(uid, 1, points), naive(uid, lst, points), (n, uid, points))

    def test_every_profile_in_a_big_company(self):
        lst = [(random.randint(0, 50000), 1000 + i) for i in range(1500)]
        RT._RANKING[1] = (time.time(), lst)
        t = time.perf_counter()
        for p, uid in lst:
            RT.company_rank(uid, 1, p + 1)
        self.assertLess(time.perf_counter() - t, 0.15)        # a full scan per bot: ~1 s


class Save(unittest.TestCase):
    def test_lock_released_between_chunks_and_same_record(self):
        import json
        from bot import manager as MGR, personality as PS
        y = MGR.Manager(dict(mode='normal', settings=dict(catchup_hours=0, signup_sec=0), roster=PS.generate_roster(3, 250)),
                        os.path.join(tempfile.mkdtemp(), 'state.json'), log=lambda *_: None, now=1.8e9)

        class Counting:                                   # the world loop waits for this lock: a 7 MB save held it ~250 ms
            def __init__(self, lock):
                self.lock, self.n = lock, 0

            def __enter__(self):
                self.n += 1
                return self.lock.__enter__()

            def __exit__(self, *a):
                return self.lock.__exit__(*a)
        y.lock = Counting(y.lock)
        y.save(1.8e9 + 5)
        self.assertGreaterEqual(y.lock.n, 250 // MGR.SAVE_CHUNK)
        with open(y.state_path, encoding='utf8') as f:
            d = json.load(f)
        self.assertEqual((d['version'], d['t'], d['name_log']), (MGR.VERSION, 1.8e9 + 5, y.name_log_n))
        self.assertEqual(d['bots'], json.loads(json.dumps({str(b.k['no']): b.k for b in y.bots})))


if __name__ == '__main__':
    unittest.main()
