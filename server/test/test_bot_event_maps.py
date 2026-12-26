"""The open-map events draw bots to their maps (bot/brain.event_maps, event_pull, map_candidates): also an event that has no aliens of its own,
only boxes or drops (Spring eggs, Goal Rush, Empyrian ...). Gone with the event or when the pack's events are switched off.
No real save (temporary folder). Usage: python -I test_bot_event_maps.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_bot_passes import pilot, NOW      # noqa: E402  (temporary save, a bot)
import event_calendar as CAL                # noqa: E402
import map_links as H                       # noqa: E402
from bot import brain as B                  # noqa: E402
from bot import events as EV                # noqa: E402


def with_events(*keys):
    """Only these calendar events are on, on every map section they have."""
    out = [(k, s) for k in keys for s in ([CAL.EVENTS[k]['map']] if 'map' in CAL.EVENTS[k] else []) + CAL.EVENTS[k].get('map_extra', [])]
    EV._refresh = lambda: {'active': set(keys), 'section': out}
    CAL.is_active = lambda key, now=None: key in keys
    B._event_maps['t'] = -1e9
    return B.event_maps(NOW)


def utility(b, m):
    return next(u for u, x, _ in B.map_candidates(b, b.value(), None) if x == m)


def main():
    b = pilot(level=14)
    assert not with_events()
    m = next(m for _, m, _ in B.map_candidates(b, b.value(), None) if H.map_class(m) == 'X-5' and H.company(m) == b.company)
    plain = utility(b, m)
    for key in ('spring', 'goal_rush', 'empyrian', 'perseus', 'saimon_rebellion'):
        maps = with_events(key)
        assert maps.get(m) == 'boxes', (key, maps)
        assert utility(b, m) > plain, key
        b.permission = {'event': False}
        assert B.event_pull(b, m, NOW) == 1.0
        b.permission = {}
    assert 1 not in with_events('spring') and with_events('perseus').get(1) == 'boxes'     # Spring: not on the X-1 maps
    print('events with boxes or drops only draw bots to their maps: ok')

    maps = with_events('halloween')                      # aliens and boxes: the aliens' own rule
    assert maps[m] == 'aliens' and set(with_events('pirate_raid')) == {91, 92, 93}
    with_events()
    assert utility(b, m) == plain
    print('the draw goes with the event: ok')
    print('OK: bot event maps')


if __name__ == '__main__':
    main()
