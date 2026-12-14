"""Event wave 2026-11-23, agent EV: every calendar event (data/events.json) starts and ends cleanly on the maps it touches: no exception
in attach / login_msgs / tick / resend_msgs / on_ready / the portals, alone and all together, and nothing of it stays on the map or in the
portal lists when the calendar switches it off."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_ev2_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T  # noqa: E402
sys.argv = _ARGV
import traceback                 # noqa: E402
import event_calendar as CAL     # noqa: E402
import settings as SET           # noqa: E402
import map_links as H            # noqa: E402
import event_gate as EKP         # noqa: E402
import extra_events as EE        # noqa: E402
import pve_modes as PM           # noqa: E402
import game                      # noqa: E402


def maps_of(pr):
    """The player's X-1, X-2, X-5, X-8 and 4-4 (where the calendar's portals, towers, event aliens and modes appear)."""
    f = pr.d['pilot']['factionId']
    own = {H.map_class(m): m for m in H.NAMES if H.company(m) == f}
    return [own[c] for c in ('X-1', 'X-2', 'X-5', 'X-8') if c in own] + [m for m in H.NAMES if H.name(m) == '4-4']


class Walk:
    """One event (or several) on, the systems on each map, then off."""

    def __init__(self, keys):
        self.keys, self.errors = keys, []
        T.events(*keys)
        SET._state['d'] = {'session_always_open': True}
        self.pr = pr = T.new_profile('ev2_%d' % (int(time.time() * 1e6) % 10 ** 9), level=30)
        m = T.shop(pr)
        self.k = EKP.EventGates(pr, self.log)
        self.k.m = m
        self.x = EE.ExtraEvents(pr, m, self.k, log=self.log)
        self.pm = PM.PveModes(pr, m, self.k, self.log)

    def log(self, s):
        if 'error' in str(s).lower() and 'Traceback' in str(s):
            self.errors.append(str(s))

    def guard(self, what, fn, *a):
        try:
            return fn(*a)
        except Exception:
            self.errors.append('%s: %s' % (what, traceback.format_exc()))
            return []

    def on(self, map_id):
        w, sent = T.world(self.pr, map_id)
        st = game.TEMPLATE.station(map_id)
        now = time.time()
        with w.lock:
            self.guard('pve attach', self.pm.attach, w)
            T.rts(self.guard('attach', self.x.attach, w))
        T.rts(self.guard('login_msgs', self.x.login_msgs))
        for i in range(3):
            T.rts(self.guard('tick', self.x.tick, now + i))
            with w.lock:
                self.guard('map events', w.event.tick, now + 2 * i)
        with w.lock:
            T.rts(self.guard('resend', self.x.resend_msgs, w))
        T.rts(self.guard('on_ready', self.x.on_ready))
        self.guard('portals', self.x.portals, map_id, st)
        self.guard('entry portals', self.k.entry_portals, map_id, st)
        self.guard('mode portals', self.pm.portals, map_id, st)
        return w

    def off(self, w):
        """The calendar switches everything off while the player is on the map."""
        T.events()
        now = time.time() + 10
        T.rts(self.guard('tick (off)', self.x.tick, now))
        with w.lock:
            self.guard('map events (off)', w.event.tick, now)
        st = game.TEMPLATE.station(w.map_id)
        left = dict(portals=self.guard('portals (off)', self.x.portals, w.map_id, st),
                    entry=[g for g in self.guard('entry (off)', self.k.entry_portals, w.map_id, st) if GATE_EVENT.get(g.get('gate'))],
                    npcs=[n.tip for n in w.npcs.values() if n.alive and n.tip.startswith('event_') and not n.summoned],
                    boxes=[b['tip'] for b in w.boxes.values() if (b.get('event') or {}).get('renew_sec')])
        w.stop()
        return {k: v for k, v in left.items() if v}


GATE_EVENT = {k: g.get('event') for k, g in EKP.GATES.items()}


class Calendar(unittest.TestCase):
    def tearDown(self):
        T.events()
        SET._state['d'] = {}

    def walk(self, keys):
        out = {}
        for map_id in maps_of(T.new_profile('ev2_maps')):
            k = Walk(keys)
            w = k.on(map_id)
            left = k.off(w)
            if k.errors or left:
                out[H.name(map_id)] = dict(errors=k.errors, left=left)
        return out

    def test_each_event_alone(self):
        bad = {}
        for key in sorted(CAL.EVENTS):
            got = self.walk([key])
            if got:
                bad[key] = got
        self.assertEqual(bad, {})

    def test_all_events_together(self):
        self.assertEqual(self.walk(sorted(CAL.EVENTS)), {})


if __name__ == '__main__':
    unittest.main()
