"""Bots entering a Galaxy Gate or an event gate (bot/goals/gate_run.py, mode_run.py; player report, issue 79: bots on other maps vanished in
front of the player, in the middle of a fight, because they jumped straight into the Cold Wave gate):
- a gate run starts on the bot's own map: it flies its portal route to its X-1 first and enters the gate only there;
- on the player's map (concrete) it does not jump while something is hitting it; out of the fight it flies to its base and jumps in there;
- an event gate (Cold Wave, Gauntlet of Plutus Normal) is entered from its own X-n (data/event_gates.json "entry"), the CPU is paid there.
Usage: python -I test_bot_gate_entry.py
"""
import os, random, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='oo_bot_gate_entry_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from bot import abstract_sim as S        # noqa: E402
from bot import brain as B               # noqa: E402
from bot import catalog as K             # noqa: E402
from bot import galaxy_gates as GT       # noqa: E402
from bot import manager as MGR           # noqa: E402
from bot import modes as MD              # noqa: E402
from bot import personality as PS        # noqa: E402
from bot import ship as BG               # noqa: E402
from bot.goals import gate_run as GR     # noqa: E402
from bot.goals import mode_run as MR     # noqa: E402

IDS = {v: k for k, v in K.H.NAMES.items()}


class Mover:
    def __init__(self, x, y):
        self.p = (x, y)

    def pos(self, now):
        return self.p


class Body:
    """What gate_run.concrete_entry reads of a bot's ship."""
    def __init__(self, x, y):
        self.mover, self.attacker = Mover(x, y), {}


class World:
    def __init__(self, map_id):
        self.map_id, self.station, self.sent = map_id, {'posX': 1000, 'posY': 1000}, []

    def send(self, x):
        self.sent.append(x)


def fly(bot, y, goal, limit=40):
    """Abstract ticks until the bot leaves the travel phase; every portal jump is due at once."""
    for _ in range(limit):
        if bot.plan.get('phase') != 'travel' or bot.plan.get('finished'):
            return
        bot.en_route_time = 0
        goal.abstract(bot, 60, y)


def main():
    random.seed(5)
    package = dict(name='gate_entry', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                   roster=PS.generate_roster(6, 30, (1, 1, 1), lang='en'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    y.now = time.time()
    bot = next(b for b in y.bots if b.company == 2)
    bot.k['level'] = max(bot.level, 12)
    x1, x3 = K.ev(2), IDS['2-3']
    gate = GR.GateRun()
    GT.can_run, GT.run_result = (lambda b: 'alpha'), (lambda b, k, rng: (True, 600))
    gate_map = GT.GATES['alpha']['map']

    # abstract: starts on 2-3, does not jump into the gate from there
    S.jump_to(bot, x3, y, y.now)
    bot.target, bot.plan = gate, {}
    gate.start(bot, B.Context(bot, y, y.now))
    assert bot.game_map == x3 and bot.plan['phase'] == 'travel' and bot.en_route and bot.en_route[-1] == x1, (bot.game_map, bot.en_route)
    seen, entered_from, enter = [], [], gate.enter
    gate.enter = lambda b, yy, now: (entered_from.append(b.game_map), enter(b, yy, now))
    for _ in range(40):
        if bot.plan.get('phase') != 'travel':
            break
        seen.append(bot.game_map)
        bot.en_route_time = 0
        gate.abstract(bot, 60, y)
    del gate.enter
    assert entered_from == [x1] and gate_map not in seen, (seen, entered_from)     # it reached its X-1 before the gate map
    assert bot.game_map == gate_map and bot.plan['phase'] == 'run' and bot.plan['end_time'] > y.now
    print('abstract: 2-3 -> X-1 -> gate map %d (route %s): OK' % (gate_map, seen))

    # concrete on the player's map: under fire it stays and fights
    S.jump_to(bot, x1, y, y.now)
    bot.plan = {}
    gate.start(bot, B.Context(bot, y, y.now))
    assert bot.plan['phase'] == 'travel' and not bot.en_route
    removed = []
    BG.remove = lambda w, n: removed.append(n)
    w, g = World(x1), Body(5000, 5000)
    now = time.time()
    g.attacker[123] = now - 1
    assert gate.concrete(bot, g, w, now) is False and bot.game_map == x1 and not removed
    print('concrete: no jump while being hit: OK')
    # out of the fight, far from the base: flies to it first
    g.attacker.clear()
    routed = []
    BG._route = lambda w, n, x, yy, now, threshold=0: routed.append((x, yy))
    assert gate.concrete(bot, g, w, now) is True and routed == [(1000, 1000)] and bot.game_map == x1 and not removed
    # at the base: the ship leaves the map and the bot is in the gate
    g.mover = Mover(1200, 1100)
    assert gate.concrete(bot, g, w, now) is True and removed == [g]
    assert bot.game_map == gate_map and bot.plan['phase'] == 'run', (bot.game_map, bot.plan)
    print('concrete: flies to its base, then into the gate: OK')
    # a concrete bot on another map flies its route as usual (the body steers)
    S.jump_to(bot, x3, y, y.now)
    bot.plan = {}
    gate.start(bot, B.Context(bot, y, y.now))
    assert gate.concrete(bot, Body(1000, 1000), World(x3), now) is False and bot.game_map == x3
    print('concrete: on another map it travels first: OK')

    # event gates: Cold Wave from X-1, Gauntlet of Plutus (Normal) from X-8; the CPU is paid at the entry
    modes = {m.uid: m for m in MD.modes()}
    cold = next(m for m in modes.values() if isinstance(m, MD.EventGate) and m.game_map == 77)
    assert MR.entry_map(bot, cold) == x1
    plutus = modes['egate_plutus']
    assert MR.entry_map(bot, plutus) == IDS['2-8']
    paid = []
    cold.cost = lambda b: paid.append(b.game_map) or True
    cold.affordable = lambda b: True
    run = MR.ModeRun()
    S.jump_to(bot, x3, y, y.now)
    bot.target, bot.plan, bot._mode_candidate = run, {}, cold
    run.start(bot, B.Context(bot, y, y.now))
    assert bot.game_map == x3 and bot.plan['phase'] == 'travel' and not paid and 'mode_run' not in bot.k
    fly(bot, y, run)
    assert paid == [x1] and bot.game_map == 77 and bot.plan['phase'] == 'run' and bot.k['mode_run']['mod'] == cold.uid, (paid, bot.game_map)
    print('event gate: Cold Wave entered from X-1, paid there: OK')
    print('ALL OK')


if __name__ == '__main__':
    main()
