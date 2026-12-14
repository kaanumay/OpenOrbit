"""Tests of the 2026-10-23 gap check (K packages, EKSIK_KONTROLU.md: archived, belgeler/arsiv/OZET.md) (no client):
- rockets and mines in the gate builder: PLT-2021 and ACM-01 in the ammunition pool, the result is GalaxyGateBuilderLootItemModule type 2/3
  (the client's ParseOutputList: item_id 3 -> PLT-2021, 11 -> ACM-01), the item goes to ammunition, a logbook row.
The commands sent are encoded with protocol.py. No real profile or settings are used.
Usage: python -I test_gap_check_fixes.py
"""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_gap_check_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
SET.configure(path=False)
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def gates(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    pr.hint = lambda kind: []
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    k = GT.Gates(pr, lambda s: None)
    k.m, m.gates = m, k
    return pr, k


def generator_rocket_mine():
    loots = [l for l, i, a in GT.K['ammunition']]
    assert 'ammunition_rocket_plt-2021' in loots and 'ammunition_mine_acm-01' in loots, loots
    pool, wts = GT.K['ammunition'], GT.K['probability']
    try:
        GT.K['probability'] = [[GT.CAT_AMMO, 1]]
        for loot, kind, iid in (('ammunition_rocket_plt-2021', GT.ROCKET, 3), ('ammunition_mine_acm-01', GT.MINE, 11)):
            pr, k = gates(loot)
            GT.K['ammunition'] = [e for e in pool if e[0] == loot]
            before = pr.ammo(loot)
            msgs = k.spin({'gateId': 1, 'spinAmount': 5, 'useMultiplier': False})
            name, me = msgs[0]
            me = rt(name, me)
            assert me['errorCode'] == GT.ERR_NONE, me
            (it,) = me['items']                                  # the same reward is collected in a single row
            assert it['_'] == 'GalaxyGateBuilderLootItemModule' and it['type'] == kind and it['item_id'] == iid, it
            amount = GT.K['ammunition'][0][2] * 5
            assert it['spins'] == 5 and it['amount'] == amount, it
            assert pr.ammo(loot) == before + amount
            lines = [f['message'] for n, f in msgs if n == 'LegacyModule']
            # ACM-1 has no client category text: the mine text with its code (legacy_protocol.UNTEXTED_MINES, 2026-11-07)
            want = ('0|A|STM|log_msg_gather_mine_p|%COUNT%|5|%TYPE%|ACM-1',) if loot == 'ammunition_mine_acm-01' else ()
            assert any(l in want or (l.startswith('0|LM|ST|') and loot in l) for l in lines), lines
    finally:
        GT.K['ammunition'], GT.K['probability'] = pool, wts
    assert GT.ammo_type('ammunition_laser_mcb-25') == GT.BATTERY
    print('  gate builder: rocket and mine')


def main():
    generator_rocket_mine()
    print('OK: rockets and mines in the gate builder')


if __name__ == '__main__':
    main()
