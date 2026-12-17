"""Event durations (the panel's Events page: how many days each run of a yearly event lasts).

- settings.py keeps only whole days within EVENT_DAYS ('event_durations'), and event_duration reads them;
- event_calendar: a run keeps its calendar start day and lasts the chosen days, shorter or longer than the stock run (period,
  intervals, upcoming and is_active agree); weekly events and the other yearly events are unchanged; stock=True gives the calendar's own
  length;
- panel.py: /api/events saves, clamps and clears durations (unknown and weekly events are refused), the event list reports the chosen
  and the stock length, other choices on the page stay; panel.js and every language file have the field's texts.
No real save or settings are used.
"""
import datetime
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):                     # a direct run: never the real save
    _tmp = tempfile.mkdtemp(prefix='oo_evdur_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_tmp, 'save'), os.path.join(_tmp, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import settings as SET          # noqa: E402
import event_calendar as CAL    # noqa: E402

D = datetime.datetime
DAY = datetime.timedelta(days=1)
TMP = tempfile.mkdtemp(prefix='oo_evdur_settings_')
SETTINGS = os.path.join(TMP, 'settings.json')


def use_settings(**values):
    """Bind settings.py to a fresh file with these values (read at once, not after REFRESH_SEC)."""
    SET.write(SETTINGS, values)
    SET.configure(path=SETTINGS)
    CAL._ACTIVE[:] = None, None


def days(iv):
    return [[s.strftime('%Y-%m-%d %H'), e.strftime('%Y-%m-%d %H')] for s, e in iv]


def on(key, t):
    return CAL.period(key, t.timestamp()) is not None


class CalendarCase(unittest.TestCase):
    def setUp(self):
        CAL.configure(['x'])                               # no --event option: yearly events by the calendar
        CAL.use_durations(None)
        self.addCleanup(SET.configure, path=False)
        self.addCleanup(CAL.use_durations, None)


class Settings(CalendarCase):
    def test_clean_keeps_whole_days_within_limits(self):
        d = SET.clean({'event_durations': {'halloween': 5, 'winter': 2.6, 'easter': '7', 'a': 0, 'b': 9999, 'c': -3,
                                           'bad': 'x', 'nan': float('nan'), 'flag': True, 'none': None, 'list': [3]}})
        self.assertEqual(d['event_durations'], {'halloween': 5, 'winter': 3, 'easter': 7, 'a': 1, 'b': 365, 'c': 1})
        self.assertNotIn('event_durations', SET.clean({'event_durations': 'halloween'}))

    def test_event_duration_reads_the_file(self):
        use_settings(event_durations={'halloween': 4}, events={'winter': 'off'})
        self.assertEqual(SET.event_duration('halloween'), 4)
        self.assertIsNone(SET.event_duration('winter'))
        self.assertEqual(SET.event_state('winter'), 'off')                  # the on / off choices stay next to it
        with open(SETTINGS, encoding='utf8') as fh:
            self.assertEqual(json.load(fh)['event_durations'], {'halloween': 4})


class Calendar(CalendarCase):
    STOCK = [['2026-10-14 00', '2026-11-02 00']]                           # Halloween 2026 by the calendar (test_event_calendar)
    A, B = D(2026, 10, 1), D(2026, 11, 30)

    def test_stock_run_without_duration(self):
        use_settings()
        self.assertEqual(days(CAL.intervals('halloween', self.A, self.B)), self.STOCK)

    def test_shorter_run(self):
        use_settings(event_durations={'halloween': 5})
        self.assertEqual(days(CAL.intervals('halloween', self.A, self.B)), [['2026-10-14 00', '2026-10-19 00']])
        self.assertTrue(on('halloween', D(2026, 10, 14, 0, 0)))
        self.assertTrue(on('halloween', D(2026, 10, 18, 23, 59)))
        self.assertFalse(on('halloween', D(2026, 10, 19, 0, 0)))
        self.assertFalse(on('halloween', D(2026, 10, 13, 23, 59)))         # it still starts on its calendar day
        p = CAL.period('halloween', D(2026, 10, 16).timestamp())
        self.assertEqual(p, (D(2026, 10, 14).timestamp(), D(2026, 10, 19).timestamp()))
        self.assertEqual(CAL.time_left('halloween', D(2026, 10, 18).timestamp()), 86400)    # the client's event timer follows

    def test_longer_run(self):
        use_settings(event_durations={'halloween': 30})
        self.assertEqual(days(CAL.intervals('halloween', self.A, self.B)), [['2026-10-14 00', '2026-11-13 00']])
        self.assertTrue(on('halloween', D(2026, 11, 10)))
        self.assertTrue(CAL.is_active('halloween', D(2026, 11, 10).timestamp()))
        self.assertIn('halloween', CAL.active(D(2026, 11, 10).timestamp()))
        self.assertFalse(on('halloween', D(2026, 11, 13)))

    def test_run_ends_when_the_next_one_starts(self):
        for key, n in (('title_hunt', 15), ('chromin', 45)):               # runs 10 and 27 to 35 days apart
            use_settings()
            starts = [s for s, e in CAL.upcoming(key, D(2027, 2, 1).timestamp())]
            use_settings(event_durations={key: n})
            for s in starts:                                              # each run opens on its own day, not when the last one is over
                t = s + datetime.timedelta(hours=1)
                if t > D(2027, 2, 1):
                    self.assertEqual(CAL.period(key, t.timestamp())[0], s.timestamp(), (key, s))

    def test_upcoming_and_stock(self):
        use_settings(event_durations={'halloween': 5})
        now = D(2026, 10, 1).timestamp()
        self.assertEqual(CAL.upcoming('halloween', now)[0], (D(2026, 10, 14), D(2026, 10, 19)))
        self.assertEqual(CAL.upcoming('halloween', now, stock=True)[0], (D(2026, 10, 14), D(2026, 11, 2)))

    def test_other_events_unchanged(self):
        use_settings()
        before = {k: days(CAL.intervals(k, self.A, self.B)) for k in ('winter', 'thanksgiving', 'upgrade_hour')}
        use_settings(event_durations={'halloween': 3, 'upgrade_hour': 10})        # upgrade_hour is weekly: no runs to resize
        self.assertEqual({k: days(CAL.intervals(k, self.A, self.B)) for k in before}, before)

    def test_change_takes_effect_at_once(self):
        t = D(2026, 10, 25).timestamp()
        use_settings()
        self.assertIn('halloween', CAL.active(t))
        use_settings(event_durations={'halloween': 2})
        self.assertNotIn('halloween', CAL.active(t))                        # the active() cache sees the new duration

    def test_panel_override(self):
        use_settings(event_durations={'halloween': 30})                     # the game server's own file
        CAL.use_durations({'halloween': 2})                                 # the panel's active save wins in the panel process
        self.assertFalse(on('halloween', D(2026, 10, 17)))
        CAL.use_durations(None)
        self.assertTrue(on('halloween', D(2026, 11, 10)))


class Panel(unittest.TestCase):
    def setUp(self):
        import panel as PN
        self.PN = PN
        self.file = PN.settings_file()
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        SET.write(self.file, {'events': {'winter': 'off'}})
        PN._EVENTS.clear()
        self.addCleanup(CAL.use_durations, None)
        self.addCleanup(PN._EVENTS.clear)

    def rows(self, evs):
        return {e['key']: e for e in evs}

    def test_set_and_clear_duration(self):
        PN = self.PN
        rows = self.rows(PN.set_events({'durations': {'halloween': 9, 'spring': 900, 'upgrade_hour': 3, 'nope': 4}}))
        vals = SET.read(self.file)
        self.assertEqual(vals['event_durations'], {'halloween': 9, 'spring': 365})   # clamped; weekly and unknown events refused
        self.assertEqual(vals['events'], {'winter': 'off'})                          # the on / off choices stay
        self.assertEqual(rows['halloween']['duration_days'], 9)
        self.assertIsNone(rows['upgrade_hour']['duration_days'])
        self.assertIsNone(rows['winter']['duration_days'])
        self.assertIsInstance(rows['halloween']['stock_days'], int)
        self.assertGreater(rows['halloween']['stock_days'], 0)
        rows = self.rows(PN.set_events({'durations': {'halloween': None}}))
        self.assertEqual(SET.read(self.file)['event_durations'], {'spring': 365})
        self.assertIsNone(rows['halloween']['duration_days'])
        PN.set_events({'reset_durations': True})
        self.assertEqual(SET.read(self.file)['event_durations'], {})

    def test_on_off_choice_keeps_durations(self):
        PN = self.PN
        PN.set_events({'durations': {'halloween': 6}})
        PN.set_events({'changes': {'halloween': 'on'}})
        vals = SET.read(self.file)
        self.assertEqual(vals['event_durations'], {'halloween': 6})
        self.assertEqual(vals['events']['halloween'], 'on')

    def test_own_dates(self):
        rows = self.rows(self.PN.event_list())
        self.assertTrue(rows['winter']['own_dates'])                       # Santa and the Ice Meteoroids
        self.assertFalse(rows['fiesta']['own_dates'])

    def test_http_route(self):
        r = self.PN.h_post('/api/events', {'durations': {'halloween': 4}})
        self.assertEqual(self.rows(r['events'])['halloween']['duration_days'], 4)

    def test_list_shows_the_stretched_run(self):
        PN = self.PN
        now = D(2026, 12, 14, 12)                                          # fixed: two months after Halloween 2026 ended by the calendar
        with mock.patch.object(PN.time, 'time', return_value=now.timestamp()):
            PN.set_events({'durations': {'halloween': 365}})              # a year long: the October run still runs
            row = self.rows(PN.event_list())['halloween']
        run = CAL.upcoming('halloween', now.timestamp())[0]
        self.assertLessEqual(run[0], now)
        self.assertGreater(run[1] - run[0], 360 * DAY)                    # until the next run: its day moves with the weekday
        self.assertTrue(row['in_calendar'])
        self.assertEqual(row['duration_days'], 365)
        self.assertGreater(row['time_left_sec'], 0)
        self.assertLess(row['stock_days'], 365)


class Ui(unittest.TestCase):
    TEXTS = ('Each run lasts', 'Empty: as long as the calendar says', 'Back to the calendar ({0} days)', 'Back to the calendar', 'days',
             'Some of its aliens and boxes have their own dates: they may not appear on the added days.')

    def test_field_on_yearly_cards(self):
        src = (ROOT / 'server' / 'panel' / 'ui' / 'panel.js').read_text(encoding='utf8')
        self.assertIn("e.type === 'yearly' ? eventDuration(e) : null", src)
        self.assertRegex(src, re.escape('setEvents({ durations: { [e.key]: v } })'))
        for t in self.TEXTS:
            self.assertIn("T('%s'" % t.replace("'", "\\'"), src)

    def test_all_by_calendar_clears_durations(self):
        src = (ROOT / 'server' / 'panel' / 'ui' / 'panel.js').read_text(encoding='utf8')
        self.assertIn("setEvents({ all: 'calendar', reset_durations: true }, true)", src)
        self.assertIn('durations: v ? {} : to', src)

    def test_texts_in_every_language(self):
        for f in sorted((ROOT / 'server' / 'panel' / 'ui').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t))
            self.assertIn('{0}', d['Back to the calendar ({0} days)'], f.name)


if __name__ == '__main__':
    unittest.main()
