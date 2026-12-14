"""Bots taking someone else's cargo box and honor (bot/ship.is_theft, theft_penalty; without a client):
- a box of its own company: rarely and at most once a day (only -10 honor); even with hundreds of boxes honor does not drop below -10 in a day;
- a box of the enemy company: no penalty, a rude bot takes it now and then; it never takes it while the permission (box_stealing) is off;
- the next day the counter resets; a player's box (from the same company) follows the same rule;
- old save: honor that went negative from the cargo penalty is reset once, then left alone;
- an attacking bot ship is remembered by its name (before, nameless "insult" accumulated); a nameless event does not enter memory, the old nameless record is deleted.
Usage: python -I test_bot_cargo.py
"""
import os, random, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='oo_bot_cargo_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from bot import state as D               # noqa: E402
from bot import ship as G               # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import manager as MGR           # noqa: E402


class W:
    """What the world's cargo rule sees: the player's company and identity."""
    hid = 7
    shared = None

    class p:
        d = {'pilot': {'factionId': 2}}


def main():
    random.seed(3)
    package = dict(name='cargo', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(9, 30, (1, 1, 1), lang='tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    w = W()
    eic = [b for b in y.bots if b.company == 2]
    vru = next(b for b in y.bots if b.company == 3)
    rude = eic[0]
    rude.traits.update(aggression=1.0, helpfulness=0.0)
    rude.hour = lambda: 1793380000.0
    once = rude.k['honor']
    claimed = 0
    for i in range(500):                              # a crowded day: the boxes of 500 other EIC members (bots and players)
        owner_tag = ('b', eic[1 + i % (len(eic) - 1)].uid) if i % 2 else ('h', W.hid)
        if G.is_theft(w, rude, owner_tag):
            claimed += 1
            G.theft_penalty(w, rude, owner_tag)
    assert claimed <= 1 and rude.k['honor'] >= once - 10, (claimed, rude.k['honor'] - once)
    print('own company: %d boxes, honor %+d: OK' % (claimed, rude.k['honor'] - once))
    # enemy company's box: no penalty, now and then
    once = rude.k['honor']
    short_thought = sum(G.is_theft(w, rude, ('b', vru.uid)) for _ in range(500))
    for _ in range(short_thought):
        G.theft_penalty(w, rude, ('b', vru.uid))
    assert 100 < short_thought < 250 and rude.k['honor'] == once, (short_thought, rude.k['honor'] - once)
    rude.permission = dict(rude.permission, box_stealing=False)
    assert not any(G.is_theft(w, rude, ('b', vru.uid)) for _ in range(200))
    rude.permission = dict(rude.permission, box_stealing=True)
    print('enemy company: %d/500 without penalty, none while the permission is off: OK' % short_thought)
    # the next day the counter resets
    rude.hour = lambda: 1793380000.0 + 86400
    assert G._stolen_today(rude)['n'] == 0
    print('next-day counter: OK')
    # old save fix
    k = dict(eic[2].k, honor=-655350)
    k.pop('_honor_fix', None)
    b = D.Bot(k)
    assert b.k['honor'] == 0 and b.k['_honor_fix'] == 1
    b.k['honor'] = -10
    assert D.Bot(b.k).k['honor'] == -10                 # once: the next (real) penalty stays
    print('old save fix: OK')
    # attacking bot ship: by its name (on the map or not)
    class M:
        def __init__(self, bot):
            self.bot, self.d = bot, {}
    w.npcs = {101: M(vru)}
    assert G._name(w, 101) == vru.name
    w.npcs = {}
    w.pet = None
    assert G._name(w, vru.uid) == vru.name                  # a bot that left the map: its name from the bots' list
    class Pet:                                          # a player without a P.E.T.: pid cannot be read (live test 2026-10-30)
        owned = False
        pid = property(lambda self: None['uid'])
    w.pet = Pet()
    assert G._name(w, vru.uid) == vru.name
    rude.memory.event('', 'insult')
    assert '' not in rude.memory.d
    k = dict(eic[3].k)
    k['memory'] = dict(k['memory'], **{'': {'d': -1, 'n': {'insult': 99}, 's': 1, 'name': ''}})
    assert '' not in D.Bot(k).memory.d
    print("the attacking bot's name, nameless event: OK")
    print('OK: cargo box and honor')


if __name__ == '__main__':
    main()
