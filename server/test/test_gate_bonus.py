"""Galaxy Gate timed bonuses test (user 2026-10-18; without a client):
- the remnant in the recording (a fixed 22,002 s bonus on Delta, Epsilon, Kappa, its reward was not given) goes away; the bonus gates and their rewards are
  the server's period selection (fixed within a period), the countdown to the end of the period;
- when a gate is completed before the period ends the bonus is given once, "claimed" in the window; it can be taken again when the period changes;
- panel settings: gate_bonus_count (0 = none), gate_bonus_multiplier (amounted rewards; a single item one), gate_bonus_hours (period);
  the setting's new type 'number' (clean, summary).
The commands sent are encoded with protocol.py. No real profile or settings are used.
Usage: python -I test_gate_bonus.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_gate_bonus_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402

SETTINGS = os.path.join(TMP, 'settings.json')


def update(**v):
    SET.write(SETTINGS, v)
    SET.configure(path=SETTINGS)


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def setup(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    k.info_tpl = next((x for e in game.TEMPLATE.replies.get('GalaxyGateBuilderInfoRequest', []) for x in e['response']
                       if x['_m'] == 'GalaxyGateBuilderInfoCommand'), None)
    return pr, k


def bonuses(k, now=None):
    n, t = k.info_cmd()
    t = rt(n, t)
    return {GT.BY_ID[g['id']]: g['bonusGGRewardModules'] for g in t['gates'] if g['id'] in GT.BY_ID}


def choice():
    SET.configure(path=False)                       # defaults: 3 gates, x1, 24 hours
    pr, k = setup('choice')
    now = time.time()
    sel = GT.bonus_selection(now)
    idx, end = GT.bonus_period(now)
    assert len(sel) == 3 and set(sel) <= set(GT.GATES) and 0 < end - now <= 24 * 3600
    lt = time.localtime(end)
    assert (lt.tm_hour, lt.tm_min, lt.tm_sec) == (0, 0, 0)            # aligned to midnight
    assert GT.bonus_selection(min(now + 60, end - 1)) == sel            # fixed within the period
    assert GT.bonus_selection(end + 1) != sel or GT.bonus_period(end + 1)[0] == idx + 1
    b = bonuses(k, now)
    if k.info_tpl:                                                     # in the recording Delta, Epsilon, Kappa had the remnant
        tpl = {GT.BY_ID[g['id']]: g['bonusGGRewardModules'] for g in k.info_tpl['gates'] if g['id'] in GT.BY_ID}
        assert {g for g, x in tpl.items() if x} == {'delta', 'epsilon', 'kappa'}
    assert {g for g, x in b.items() if x} == set(sel), (b, sel)
    for g, (loot, n) in sel.items():
        m = b[g][0]
        assert (m['lootId'], m['amount'], m['claimed']) == (loot, n, False) and abs(m['countdown'] - (end - now)) <= 2
        assert any(l == loot and (n == a or isinstance(a, list) and a[0] <= n <= a[1]) for l, a in GT.K['bonus']['rewards']), (g, loot, n)
    assert len({l for l, n in sel.values()}) == len(sel)                # in the same period the rewards differ (the pool is enough)
    print('selection: OK %s' % sorted(sel))


def reward():
    SET.configure(path=False)
    pr, k = setup('reward')
    keep = GT.K['bonus']
    GT.K['bonus'] = dict(keep, gates=['alpha', 'beta', 'gamma'], rewards=[['currency_uridium', 50000]])
    try:
        sel = GT.bonus_selection()
        assert sorted(sel) == ['alpha', 'beta', 'gamma'] and set(sel.values()) == {('currency_uridium', 50000)}
        u0 = pr.d['pilot']['uridium']
        msgs, info = k.finish('alpha')
        [rt(n, f) for n, f in msgs]
        assert info['bonus'] == ('currency_uridium', 50000)
        assert pr.d['pilot']['uridium'] == u0 + GT.GATES['alpha']['reward']['uridium'] + 50000
        assert bonuses(k)['alpha'][0]['claimed'] and not bonuses(k)['beta'][0]['claimed']
        u1 = pr.d['pilot']['uridium']
        msgs, info = k.finish('alpha')                                  # no second time in the same period
        assert info['bonus'] is None and pr.d['pilot']['uridium'] == u1 + GT.GATES['alpha']['reward']['uridium']
        assert k.finish('lambda')[1]['bonus'] is None                   # a gate without a bonus
        # the period changed: can be taken again (the period order in the profile)
        pr.d['gates']['bonus']['period'] -= 1
        assert not bonuses(k)['alpha'][0]['claimed'] and k.finish('alpha')[1]['bonus'] == ('currency_uridium', 50000)
        # Dispatch's gate dispatch completes the gate too
        assert k.finish('beta')[1]['bonus'] == ('currency_uridium', 50000)
    finally:
        GT.K['bonus'] = keep
    print('reward: OK')


def settings():
    update(gate_bonus_count=0)
    pr, k = setup('setting')
    assert GT.bonus_selection() == {} and not any(bonuses(k).values())
    update(gate_bonus_count=11)
    assert len(GT.bonus_selection()) == len(GT.K['bonus']['gates']) == 11
    assert sum(1 for x in bonuses(k).values() if x) == 11
    update(gate_bonus_count=5, gate_bonus_multiplier=2.0)
    sel = GT.bonus_selection()
    base = dict(map(tuple, GT.K['bonus']['rewards']))
    rng2 = lambda a: (a[0] * 2, a[1] * 2) if isinstance(a, list) else (a * 2 if a > 1 else 1,) * 2          # EP and honor spaced out
    assert len(sel) == 5 and all(rng2(base[l])[0] <= n <= rng2(base[l])[1] for l, n in sel.values()), sel
    update(gate_bonus_hours=1)
    idx, end = GT.bonus_period()
    assert 0 < end - time.time() <= 3600
    # 'number' type: rounded to an integer, the recommended upper limit (168) can be exceeded by hand, clipped at the safety limit (8760), with its unit in the summary
    assert SET.clean({'gate_bonus_count': 4.6, 'gate_bonus_hours': 999, 'gate_bonus_multiplier': 'x'}) == {'gate_bonus_count': 5,
                                                                                                    'gate_bonus_hours': 999}
    assert SET.clean({'gate_bonus_count': 40, 'gate_bonus_hours': 10 ** 6}) == {'gate_bonus_count': 11, 'gate_bonus_hours': 8760}
    assert SET.clean({'gate_bonus_count': float('nan')}) == {}
    assert ('Galaxy Gates with a bonus', '5 gates') in SET.summary({'gate_bonus_count': 5})
    s = SET.BY_KEY['gate_bonus_count']
    assert (s['type'], s['min'], s['max'], s['cap'], s['default'], s['group']) == ('number', 0, 11, 11, 3, 'gate')
    SET.configure(path=False)
    print('settings: OK')


def main():
    choice()
    reward()
    settings()
    print('OK: gate bonuses (the server period selection instead of the remnant, reward once, Dispatch, panel settings)')


if __name__ == '__main__':
    main()
