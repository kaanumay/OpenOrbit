"""Panel event calendar test (event_calendar.intervals, event_calendar.section_intervals, event_schedule.py, the panel's /api/calendar; no client):
- the events' intervals match period: both ends of every interval and outside it, plus random moments; anniversary, Easter,
  Thanksgiving, before and after the last known day ('known_calendar') (52-week repeat), 'together' (Fever), the month's week and
  the week cycle;
- the map sections' spawn hours match window (weekend hours, their own periods; session_always_open removes them);
- the sessions of big content match the in-game modules: vortex.session (including the double-reward session), world_boss.window,
  apotheosis.window, mimesis.run_state (entry), title_hunt.in_window;
- schedule: an event opened by hand covers the whole interval, one closed by hand has no session; sessions only while the event is on;
- panel: /api/calendar (interval limit, names, next period, manual choice).
No real save or settings are used.

Usage: python -I test_event_calendar.py
"""
import datetime, json, os, random, sys, tempfile

TMP = tempfile.mkdtemp(prefix='oo_calendar_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # paths.py: instead of the real save/
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
os.makedirs(os.path.join(TMP, 'logs'))
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.argv = ['game.py', os.path.join(TMP, 'logs')]
import game                   # noqa: E402,F401
import event_calendar as CAL           # noqa: E402
CAL.configure(['x'])
import settings as SET             # noqa: E402
import event_schedule as TC   # noqa: E402
import vortex as VG           # noqa: E402
import world_boss as WB    # noqa: E402
import apotheosis as AP       # noqa: E402
import mimesis as MM          # noqa: E402
import title_hunt as UA        # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')
R = random.Random(7)
D = datetime.datetime
DAY = datetime.timedelta(days=1)
# anniversary, Easter 2027 (28 March), Thanksgiving 2026 (26 November), both sides of the last known day, repeating runs (summer 2027, October)
RANGES = [(D(2026, 12, 20), D(2027, 1, 6)), (D(2027, 3, 20), D(2027, 4, 4)), (D(2026, 11, 18), D(2026, 12, 5)),
             (D(2026, 10, 15), D(2026, 10, 31)), (D(2027, 7, 20), D(2027, 8, 20)), (D(2027, 9, 28), D(2027, 10, 20)),
             (D(2026, 5, 1), D(2026, 6, 10))]


def set_settings(**kw):
    SET.write(SETTINGS, kw)
    SET._state['mtime'] = None
    SET.configure(path=SETTINGS)


def control(iv, a, b, active, name):
    """iv: [[s, e]] (datetime) -> is it the same as active(t) at the ends and at random moments."""
    ts = lambda t: t.timestamp()
    for s, e in iv:
        assert a <= s < e <= b, (name, s, e)
        assert active(ts(s)) and active(ts(e) - 1), (name, 'inside', s, e)
        if s > a:
            assert not active(ts(s) - 1), (name, 'before', s)
        if e < b:
            assert not active(ts(e)), (name, 'after', e)
    for _ in range(120):
        t = a + (b - a) * R.random()
        assert active(ts(t)) == any(s <= t < e for s, e in iv), (name, t)


# ------------------------------------------------------------------ events
def events():
    set_settings()
    n = 0
    for a, b in RANGES:
        for k in CAL.EVENTS:
            iv = CAL.intervals(k, a, b)
            control(iv, a, b, lambda t: CAL.period(k, t) is not None, k)
            n += len(iv)
    # known examples
    w = lambda k, a, b: [[s.strftime('%Y-%m-%d %H'), e.strftime('%Y-%m-%d %H')] for s, e in CAL.intervals(k, a, b)]
    assert w('halloween', D(2026, 10, 1), D(2026, 11, 10)) == [['2026-10-14 00', '2026-11-02 00']]
    assert w('winter', D(2026, 11, 25), D(2027, 1, 5)) == [['2026-12-01 00', '2027-01-01 00']]
    assert w('thanksgiving', D(2026, 11, 1), D(2026, 12, 31)) == [['2026-11-26 00', '2026-12-05 00']]
    assert w('upgrade_hour', D(2026, 11, 1), D(2026, 12, 1)) == [['2026-11-13 19', '2026-11-13 20'], ['2026-11-27 19', '2026-11-27 20']]  # bp-calendar: 11-06 Gold Booty
    assert w('gate_weekend', D(2026, 10, 19), D(2026, 10, 26)) == [['2026-10-24 00', '2026-10-26 00']]   # Saturday + Sunday merged
    assert CAL.intervals('fever', D(2026, 10, 2), D(2026, 10, 30)) == []                                  # together: none of them is running
    assert w('fever', D(2026, 10, 1), D(2026, 10, 2)) == [['2026-10-01 00', '2026-10-02 00']]            # the last day of Black Light Fever (ETK2; the hours are in fever.py)
    print('events: ok (%d intervals)' % n)


# ------------------------------------------------------------------ map sections
def sections():
    n = 0
    for hep in (False, True):
        set_settings(session_always_open=hep)
        for a, b in RANGES:
            for k, e in CAL.EVENTS.items():
                for s in TC._sections(e):
                    iv = CAL.section_intervals(s, a, b, hep)
                    control(iv, a, b, lambda t: CAL.window(s, t), '%s %s' % (k, s.get('maps')))
                    n += len(iv)
    set_settings()
    # Halloween: on weekdays 01-04:30 and 19-23, at the weekend noon too
    hw = CAL.EVENTS['halloween']['map']
    iv = CAL.section_intervals(hw, D(2026, 10, 23), D(2026, 10, 25))                 # Friday and Saturday
    assert [(s.strftime('%a %H:%M'), e.strftime('%H:%M')) for s, e in iv] == [
        ('Fri 01:00', '04:30'), ('Fri 19:00', '23:00'), ('Sat 01:00', '04:30'), ('Sat 11:00', '15:00'), ('Sat 19:00', '23:00')], iv
    assert CAL.section_intervals(hw, D(2026, 10, 23), D(2026, 10, 25), always_open=True) == [[D(2026, 10, 23), D(2026, 10, 25)]]
    print('map sections: ok (%d intervals)' % n)


# ------------------------------------------------------------------ sessions of big content
def sessions():
    set_settings()
    a, b = D(2026, 10, 17), D(2026, 11, 3)                       # two weeks (double-reward days, the Sunday gap)
    by = {x['uid']: x['ranges'] for x in TC.sessions(a, b)}
    assert set(by) == {'vortex', 'world_boss', 'kristallon', 'mimesis', 'title_hunt', 'spaceball'}, set(by)
    ins = lambda iv, t: next((r for r in iv if r[0].timestamp() <= t < r[1].timestamp()), None)
    double = 0
    for _ in range(3000):
        t = (a + (b - a) * R.random()).timestamp()
        v = VG.session(t)
        r = ins(by['vortex'], t)
        assert v[0] == bool(r) and (not r or (v[1] == r[0].timestamp() and v[3] == bool(r[2]))), (t, v, r)
        double += bool(r and r[2])
        assert WB.window(t)[0] == bool(ins(by['world_boss'], t)), t
        assert AP.window(t)[0] == bool(ins(by['kristallon'], t)), t
        r = ins(by['mimesis'], t)
        assert MM.run_state(t)[1] == bool(r and t < r[2].timestamp()), (t, r)
        assert UA.in_window(t)[0] == bool(ins(by['title_hunt'], t)), t
    for s, e, f in by['vortex']:                                 # session ends
        assert VG.session(s.timestamp())[0] and not VG.session(e.timestamp())[0]
    assert double, 'no double-reward session was sampled'
    assert not [r for r in by['kristallon'] if r[0].weekday() == 6]                # none on Sunday
    print('sessions: ok')


# ------------------------------------------------------------------ schedule and panel
def schedule_and_panel():
    set_settings()
    a, b = D(2026, 10, 19), D(2026, 10, 26)
    A, B = a.timestamp(), b.timestamp()
    c = TC.schedule(A, B)
    status = c['halloween']
    assert status['ranges'] == [[A, B]] and status['enabled'] == [[A, B]] and status['sessions'][0]['ranges']
    wb = c['world_boss']
    assert not wb['ranges'] and not any(s['ranges'] for s in wb['sessions'])  # no session when there is no event
    c = TC.schedule(A, B, statuses={'world_boss': 'on', 'halloween': 'off'})
    assert c['world_boss']['enabled'] == [[A, B]] and len(c['world_boss']['sessions'][0]['ranges']) == 7 * 6
    assert c['halloween']['ranges'] == [[A, B]] and c['halloween']['enabled'] == [] and not c['halloween']['sessions'][0]['ranges']
    c = TC.schedule(A, B, always_open=True, statuses={'world_boss': 'on'})
    assert c['world_boss']['sessions'][0]['ranges'] == [[A, B, 0]]
    assert c['halloween']['sessions'][0]['ranges'] == [[A, B, 0]]
    assert TC.next_('winter', D(2026, 10, 24).timestamp()) == [D(2026, 12, 1).timestamp(), D(2027, 1, 1).timestamp()]
    s, e = TC.next_('halloween', D(2026, 10, 24, 12).timestamp())
    assert s == D(2026, 10, 24, 12).timestamp() and e == D(2026, 11, 2).timestamp()                   # running: from now to the end
    # panel
    sys.path.insert(0, os.path.join(SERVER, 'panel'))
    import panel as PN
    PN.game_settings = lambda: {'events': {'world_boss': 'on'}}
    r = PN.h_get('/api/calendar', {'start': str(A), 'bit': str(B)})
    ev = {e['key']: e for e in r['events']}
    assert set(ev) == set(CAL.EVENTS) and r['start'] == A and r['bit'] == B and not r['always_open']
    wb = ev['world_boss']
    assert wb['state'] == 'on' and wb['enabled'] and wb['active_ranges'] == [[A, B]] and wb['sessions'][0]['name'] == 'Patron savaşı'
    assert ev['halloween']['sessions'][0]['name'] == 'Etkinlik uzaylıları' and ev['halloween']['type'] == 'yearly'
    assert ev['winter']['next'] and ev['dispatch_day']['type'] == 'weekly'
    for bad in ({'start': str(A), 'bit': str(A)}, {'start': str(A), 'bit': str(A + 63 * 86400)}, {'start': 'x', 'bit': '1'}, {}):
        try:
            PN.h_get('/api/calendar', bad)
            raise AssertionError(bad)
        except PN.Error:
            pass
    print('schedule and panel: ok')


def main():
    events()
    sections()
    sessions()
    schedule_and_panel()
    print('ALL OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
