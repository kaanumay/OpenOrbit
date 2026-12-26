"""The calendar's gate days for bots (bot/galaxy_gates.py, bot/goals/gate_run.py), with the player's rules (galaxy_gates.py):
- the weekend's cheaper energy, double Kronos parts, GG Double Rewards (uridium, UCB-100 and the aliens' rewards once);
- the events' gate rewards (LF-4 day), without ships and looks;
- a patient bot keeps a built gate for the double day, on that day it is run first; the simulated past of a new pack has no gate days.
No real save (temporary folder). Usage: python -I test_bot_gate_days.py
"""
import os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_bot_passes import pilot           # noqa: E402  (temporary save, a bot)
import event_calendar as CAL                # noqa: E402
from bot import brain as B                  # noqa: E402
from bot import events as EV                # noqa: E402
from bot import galaxy_gates as GT          # noqa: E402
from bot import weapons as WP               # noqa: E402

ON = set()
EV._refresh = lambda: {'active': ON, 'section': []}
DAY = 86400
SATURDAY = 1790424000.0                    # 2026-09-26 12:00 UTC: Sunday's double rewards are less than a day away


def reward(gate, *on, past=False):
    ON.clear()
    ON.update(on)
    b = pilot(frugality=0.1)
    b._past = past
    b.k['stock'], b.k['cargo'] = {}, {}
    before = {k: b.k[k] for k in ('ep', 'honor', 'uridium')}
    random.seed(1)
    GT.grant_reward(b, gate)
    ON.clear()
    return b, {k: b.k[k] - v for k, v in before.items()}


def main():
    old = CAL.gate_rewards, CAL.gate_choices, CAL.gate_bundles
    CAL.gate_rewards = CAL.gate_choices = CAL.gate_bundles = lambda key, now=None: []
    try:
        R = GT.GATES['alpha']['reward']
        one, a = reward('alpha')
        two, b = reward('alpha', 'gg_double_reward')
        assert b['ep'] - a['ep'] == R['ep'] and b['honor'] - a['honor'] == R['honor'] and b['uridium'] == a['uridium'], (a, b)
        assert two.k['cargo'].get('3', 0) == 2 * one.k['cargo'].get('3', 0)
        assert two.k['stock'].get(WP.UCB, 0) == one.k['stock'].get(WP.UCB, 0)
        assert reward('alpha', 'gg_double_reward', past=True)[1] == a
        print('GG Double Rewards: as for the player: ok')

        assert GT.state(one)['kronos'] == 1 and GT.state(reward('alpha', 'kronos_day')[0])['kronos'] == 2
        print('double Kronos parts: ok')

        ON.add('gate_weekend')
        b = pilot()
        b.k['uridium'], b.k['stock'] = 10000, {}
        done = GT.draw(b, 'delta', 10)
        assert done == 10 and 10000 - b.k['uridium'] == 10 * int(GT.D['energy_price'] * (1 - GT.D['weekend_discount'])), b.k['uridium']
        ON.clear()
        print("the weekend's cheaper energy: ok")

        CAL.gate_rewards = lambda key, now=None: [('resource_booty-key-lucent', 1, 1.0)]
        CAL.gate_choices = lambda key, now=None: [s for s in CAL.EVENTS['lf4_day']['gate_reward'] if key in s['gates']] + [
            dict(gates=[key], probability=1.0, choice=[['ship_g-centaur', 1]]), dict(gates=[key], probability=1.0, choice=[['drone_designs_havoc', 1]])]
        b = pilot()
        b.k['stock'], b.k['gear']['laser'], ship = {}, {'equipment_weapon_laser_lf-3': 15}, b.k['gear']['ship']
        GT.event_reward(b, 'delta', random.Random(1))
        s, g = b.k['stock'], b.k['gear']
        assert s.get('resource_booty-key-lucent') == 1 and (g['laser'].get('equipment_weapon_laser_lf-4') == 1 or s.get(WP.UCB) == 10000), (s, g)
        assert g['ship'] == ship and 'drone_designs_havoc' not in s
        print("the events' gate rewards: ok")
    finally:
        CAL.gate_rewards, CAL.gate_choices, CAL.gate_bundles = old

    goal = B.GOALS['gate']
    b = pilot(patience=0.8, ambition=0.8)
    GT.state(b)['built'] = ['alpha']
    points = lambda now: goal.points(b, B.Context(b, None, now))
    is_active = CAL.is_active
    CAL.is_active = lambda key, now=None: key == 'gg_double_reward' and SATURDAY + DAY / 2 <= now < SATURDAY + 1.5 * DAY
    try:
        plain, eve = points(SATURDAY - 2 * DAY), points(SATURDAY)
        ON.add('gg_double_reward')
        double = points(SATURDAY + DAY)
        ON.clear()
        assert eve < plain - 0.5 and double > plain, (plain, eve, double)
        b.k['personality']['traits']['patience'] = 0.2
        assert points(SATURDAY) == points(SATURDAY - 2 * DAY)
    finally:
        CAL.is_active = is_active
    print('a patient bot keeps its gate for the double day: ok')
    print('OK: bot gate days')


if __name__ == '__main__':
    main()
