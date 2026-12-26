"""Every gate says that it is completed and takes the player out by itself (player report 2026-12-24: only the Fiesta Gate told it, and
some gates left the player on the empty map)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_gc_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402
sys.argv = _ARGV
import event_gate as EKP         # noqa: E402
import extra_events              # noqa: E402,F401  (adds the Fiesta and Invasion gates)
import galaxy_gates as GALAXY    # noqa: E402
import map_links as H            # noqa: E402

LOG = lambda s: None
KEYS = set(json.loads((ROOT / 'server' / 'data' / 'flashres_keys.json').read_text(encoding='utf8'))['keys'])


def texts(sent, big=None):
    return [f['messageModule']['message']['baseKey'] for n, f in sent if n == 'MessageCommand'
            and (big is None or (f['displayStyle'] == GALAXY.STYLE_BIG) == big)]


class Completion(unittest.TestCase):
    def finish(self, manager, run_class, key, g):
        """Complete gate key on its last map -> (messages sent, map jumped to or None) after the exit's timers."""
        pr = T.new_profile('completion_' + key)
        k = manager(pr, LOG)
        w, sent = T.world(pr, g['waves'][-1].get('map') or g['maps'][-1])
        self.addCleanup(w.stop)
        k.gate(key).update(ready=True, hp=3, start=time.time())
        run = run_class(k, w, key)
        jumps = []
        w.running, w.hero_dead, w.jumping = True, False, False
        w.on_jump = lambda dest, portal: jumps.append(dest)
        sent.clear()
        w.timers = []
        run.complete()
        self.assertEqual(run.phase, 'done')
        self.assertEqual(jumps, [])
        with patch.object(H, 'JUMP_DELAY_SEC', 0):
            while w.timers:
                w.timers.pop(0)[1]()
        self.assertEqual(jumps, [k.home()], key)
        return sent

    def check(self, sent, key, name):
        self.assertTrue(any(x.startswith('%s completed! You will be sent home in ' % name) for x in texts(sent, False)), key)
        self.assertTrue(set(texts(sent, True)) & KEYS, key)          # the client's own big text exists

    def test_event_gates(self):
        for key, g in EKP.GATES.items():
            if g.get('rule', {}).get('infinite'):
                continue                                             # the old Invasion never ends
            with self.subTest(key):
                self.check(self.finish(EKP.EventGates, EKP.Run, key, g), key, g['name'])

    def test_astral_ascension_last_rift(self):
        import astral as AS
        import pve_modes
        pr = T.new_profile('completion_astral', map_id=1)
        pve = pve_modes.PveModes(pr, T.shop(pr), EKP.EventGates(pr, LOG), LOG)
        a = pve.astral
        w, sent = T.world(pr, AS.D['maps'][0])
        self.addCleanup(w.stop)
        a.world = w
        run = dict(rift=len(AS.D['rifts']), frenzied=False, points=0, cleared=False, wave_start=time.time())
        w.timers = []
        with patch.object(AS.Astral, 'run', run), patch.object(a, 'end_run', lambda reached, final=False: []):
            a.rift_done(time.time())
        self.assertIn('log_msg_gg_completed_astral_ascension', texts(sent, True))
        self.assertIn('Astral Ascension completed! You will be sent home in 30 seconds.', texts(sent, False))
        self.assertTrue(any(g.get('astral_exit') for g in w.gates))
        self.assertEqual(len(w.timers), 1)


if __name__ == '__main__':
    unittest.main()
