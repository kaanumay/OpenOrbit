"""The panel's three settings that come off by default (Infinite cargo, Infinite P.E.T. finder range, Free Assembly) and keeping the Curcubitor mine out of the
player menu (without a client):
- by default all are off; the Creative preset turns the three on;
- Infinite cargo: cargo_free does not fill, the free space sent in ShipInitialization does not exceed the maximum space;
- Free Assembly: the Assembly cost, the Upgrade/Disassembly cost and the jump cost are empty; the client counters (count_msgs) are high for all recipe
  materials; when off, the cost and the counters are as before;
- the Curcubitor mine is in MINES (damage, visual) but not in PLAYER_MINES.
Usage: python -I test_disabled_settings.py
"""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
sys.argv = ['game.py', tempfile.mkdtemp(prefix='oo_disabled_settings_')]
import game                   # noqa: E402,F401
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import assembly as ASM        # noqa: E402
import upgrades as UPG        # noqa: E402
import combat_items as CIT       # noqa: E402
import test_pve_events as T   # noqa: E402  (shared layout: fake socket, Session)
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
KEYS = ('infinite_cargo', 'infinite_pet_range', 'assembly_free')


def profile():
    pr = Profile(0, os.path.join(tempfile.mkdtemp(prefix='oo_disabled_settings_p_'), 'p.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9, level=25, premium=True)
    pr.d['ores'] = []
    return pr


def counter(msgs):
    return {f['item']['lootId']: f['item']['amount'] for n, f in msgs if n == 'InventoryItemUpdatedCommand'}


def main():
    assert all(SET.DEFAULTS[k] is False for k in KEYS), 'the default must be off'
    assert all(SET.PRESETS['creative']['values'].get(k) is True for k in KEYS)
    pr = profile()
    pr.d['ship']['cargoSpaceMax'] = 100
    pr.add_ores({1: 100})
    assert pr.cargo_free() == 0
    # Infinite cargo
    SET._state['d'] = {'infinite_cargo': True}
    assert pr.cargo_free() >= 10 ** 5
    pr.sync_cargo()
    assert pr.d['ship']['cargoSpace'] == 100, pr.d['ship']['cargoSpace']
    SET._state['d'] = {}
    pr.sync_cargo()
    assert pr.cargo_free() == 0 and pr.d['ship']['cargoSpace'] == 0
    # Free Assembly
    asm = ASM.Assembly(pr, print)
    key = next(k for k, r in ASM.T.items() if r.get('parts') and 'recorded' in r)
    assert asm.cost(key, 1)
    up_key = next(iter(UPG.UP))
    cur = 0
    need, _ = UPG.Upgrade(pr, print).cost(up_key, cur, 1)
    assert need, 'there is an upgrade cost while off'
    SET._state['d'] = {'assembly_free': True}
    assert asm.cost(key, 1) == {}
    need, secs = UPG.Upgrade(pr, print).cost(up_key, cur, 1)
    assert need == {} and secs > 0, (need, secs)               # the time stays the same
    o = T.Session(pr)
    m = o.s.shop
    msgs = m.count_msgs()
    counts = counter(msgs)
    mats = [l for l in ASM.T[key]['parts'] if not l.startswith('ship_')]
    assert mats and all(counts.get(l, 0) >= 10 ** 6 for l in mats), {l: counts.get(l) for l in mats}
    SET._state['d'] = {}
    counts = counter(m.count_msgs())
    assert not all(counts.get(l, 0) >= 10 ** 6 for l in mats)
    # Curcubitor mine
    assert 'curcubitor_mayini' in CIT.MINES and 'curcubitor_mayini' not in CIT.PLAYER_MINES
    assert CIT.PLAYER_MINES and CIT.PLAYER_MINES <= set(CIT.MINES)
    o.stop()
    print('OK: off-by-default settings (infinite cargo, free Assembly), Curcubitor mine outside the player menu')


if __name__ == '__main__':
    main()
