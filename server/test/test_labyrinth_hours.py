"""Frozen Labyrinth: the window's open/closed status and countdown follow the hours the corner gates use (labyrinth.gate_times).

Report: on Saturday 04:56 the gate said "currently closed" while the window said "open, closes in 333 h". The client (1.1.120,
FrozenLabyrinthComponentSystem.UpdateTimer) shows "open" while timeToEndLabyrinth > 0, "closed" with timeToNextLabyrinth.

Usage: python -I test_labyrinth_hours.py
"""
import datetime, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402
import event_calendar as CAL  # noqa: E402
import labyrinth as LB        # noqa: E402
import settings as SET        # noqa: E402

H = 3600
at = lambda *a: datetime.datetime(*a).timestamp()
SAT, WED = (2026, 12, 19), (2026, 12, 23)
EVENT_END = at(2027, 1, 2, 2, 30)


def lab(pr):
    """A labyrinth without its map: only the profile and the messages."""
    x = LB.Labyrinth.__new__(LB.Labyrinth)
    sent = []
    x.p, x.sent_times, x.log = pr, None, lambda s: None
    x.w = type('W', (), {'send': lambda self, m: sent.extend(m)})()
    return x, sent


def main():
    real = CAL.is_active, CAL.time_left, CAL.forced, LB.time.time, SET._state.get('d')
    CAL.is_active = lambda k, now=None: now is None or now < EVENT_END
    CAL.time_left = lambda k, now=None: max(0, int(EVENT_END - now))
    CAL.forced = lambda k: False
    SET._state['d'] = {}
    try:
        pr = T.new_profile('lab_hours')
        x, sent = lab(pr)
        # the report: Saturday 04:56, weekend hours start at 8 -> closed, opens in 3 h 04 min
        now = at(*SAT, 4, 56)
        assert x.gate_times(now) == (0, 3 * H + 4 * 60)
        info = dict(x.info_msgs(now))['FrozenLabyrinthInfoCommand']['timeInfo']
        assert (info['timeToEndLabyrinth'], info['timeToNextLabyrinth']) == (0, 3 * H + 4 * 60), info
        # open: until the slot closes, not until the event ends; weekday slots differ
        assert x.gate_times(at(*SAT, 8, 30)) == (90 * 60, 0)
        assert x.gate_times(at(*WED, 8, 30)) == (30 * 60, 0)
        # between slots, and after the last one: the next day's first slot (Friday -> Saturday 8, Sunday -> Monday 7)
        assert x.gate_times(at(*SAT, 10)) == (0, H)
        assert x.gate_times(at(2026, 12, 18, 23)) == (0, 9 * H)
        assert x.gate_times(at(2026, 12, 20, 23)) == (0, 8 * H)
        # no opening left before the event ends, and the event over: "ended"
        assert x.gate_times(at(2027, 1, 1, 23, 30)) == (0, 0)
        assert x.gate_times(EVENT_END + 1) == (0, 0)
        # the window and the gate agree at every quarter hour of a week
        LB.state(pr)['key'] = 10 ** 6
        pr.ach = lambda *a, **k: None
        for q in range(7 * 96):
            t = at(*SAT) + q * 900
            LB.time.time = lambda: t
            ok, _ = x.pay({'paid': True, 'target': 430})
            end, reopen = x.gate_times(t)
            assert ok == (end > 0) and (end > 0) != (reopen > 0), (datetime.datetime.fromtimestamp(t), ok, end, reopen)
        LB.time.time = real[3]
        # the change reaches an open window: one message when the slot opens, one when it closes, none in between
        x, sent = lab(pr)
        x.info_msgs(at(*SAT, 7, 59))
        for s in range(0, 3 * H, 10):
            x.times_tick(at(*SAT, 7, 59) + s)
        assert [(n, f['timeToEndLabyrinth'] > 0) for n, f in sent] == [('FrozenLabyrinthTimeInfoCommand', True),
                                                                       ('FrozenLabyrinthTimeInfoCommand', False)], sent
        # the panel's always-open setting: open until the event ends, also while the window shows "closed"
        x, sent = lab(pr)
        x.info_msgs(now)
        SET._state['d'] = {'session_always_open': True}
        x.times_tick(now)
        assert x.open_hours(now) and sent == [('FrozenLabyrinthTimeInfoCommand',
                                               {'timeToEndLabyrinth': int(EVENT_END - now), 'timeToNextLabyrinth': 0})], sent
        # the event is switched off while the window shows "closed": "ended", told once
        SET._state['d'] = {}
        x, sent = lab(pr)
        x.info_msgs(now)
        CAL.is_active = lambda k, now=None: False
        x.times_tick(now + 1)
        x.times_tick(now + 60)
        assert sent == [('FrozenLabyrinthTimeInfoCommand', {'timeToEndLabyrinth': 0, 'timeToNextLabyrinth': 0})], sent
    finally:
        CAL.is_active, CAL.time_left, CAL.forced, LB.time.time = real[:4]
        SET._state['d'] = real[4]
    print('OK: Frozen Labyrinth hours in the window')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
    sys.stdout.flush()
    os._exit(0)
