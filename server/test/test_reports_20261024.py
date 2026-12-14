"""User reports 2026-10-24 (without a client):
- Xenomit takes no space in the cargo; the Assembly's 5,000 Seprom arrives even with a full cargo (the reward overflows the cargo, official Skylab FAQ);
- the Assembly's P.E.T. protocol level 4: "Level: 4" in the hangar, P.E.T. level 20 to attach it;
- when the rank score passes the threshold the rank changes at once: the client's "rank_up" and the rank name text, the icon on the ship is refreshed in place
  (refreshMap=False ShipInitializationCommand: first with another ship type, then with the real one).
The gate (two portals, ring, ABG) is in test_gate.py, the laboratory (1 ore = 10 units) in test_refining.py.

Usage: python -I test_reports_20261024.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
TMP = tempfile.mkdtemp(prefix='oo_reports_20261024_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import pet as PETM            # noqa: E402
import ranks as RT            # noqa: E402
from player_profile import Profile     # noqa: E402

PROTO = 'equipment_aiprotocol_ai-aim1'


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))

    def shutdown(self, how):
        pass


def enc(msgs):
    for n, f in msgs:
        mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
        assert name == n and not left and not err, (n, left, err)
    return msgs


def main():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=18500, y=2000)
    game.PROFILE = pr
    s = game.Session(FakeSock(), ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    w = s.world
    try:
        # ---------------------------------------------- cargo: Xenomit takes no space, the Assembly's Seprom overflows
        used = pr.cargo_used()
        pr.add_ores({3: 1500})
        assert pr.cargo_used() == used and 3 not in pr.CARGO_ORES and 7 in pr.CARGO_ORES
        pr.add_ores({1: pr.cargo_free()})                   # cargo full (Endurium)
        assert pr.cargo_free() == 0
        sep0 = pr.ore_count(7)
        enc(s.assembly.grant('resource_ore_seprom', 5000))
        assert pr.ore_count(7) == sep0 + 5000 and pr.cargo_used() > pr.d['ship']['cargoSpaceMax']
        print('cargo: OK')

        # ---------------------------------------------- the Assembly's P.E.T. protocol level 4
        enc(s.assembly.grant(PROTO, 1))
        iid = max(int(k) for k, v in pr.d['items'].items() if v == PROTO)
        assert pr.item_level(iid) == 4 and PETM.level_need(4) == 20 and PETM.level_need(1) == 0
        assert s.shop.hangar_item(iid, PROTO, 1)['level'] == 4                     # client: "Level: 4"
        enc(s.assembly.grant('resource_collectable_schism', 2))                     # items without a level are normal
        print('P.E.T. protocol: OK')

        # ---------------------------------------------- rank: at once when the threshold is passed
        pl = pr.d['pilot']
        RT.daily_rank(pr, force=True)
        rank = pl['dailyRank']
        pts = RT.breakdown(pr)['rankPoints']
        need = RT.R['thresholds'][rank] - pts                  # the threshold of the next rank up
        assert need > 0
        add = int(need * 100000) + 100000                   # EP / 100,000 points
        with pr.lock:
            pl['ep'] += add
        msgs = enc(w.reward_msgs({'ep': pl['ep'], 'level': pl['level']}, ep=add))
        legacy = [f['message'] for n, f in msgs if n == 'LegacyModule']
        assert any(m.endswith('rank_up|-1') or m.endswith('|rank_up') for m in legacy), legacy
        assert any('rang_%d' % (rank + 1) in m for m in legacy), legacy
        si = [f for n, f in msgs if n == 'ShipInitializationCommand']
        assert len(si) == 2 and not any(f['refreshMap'] for f in si), si
        assert si[0]['typeId'] != si[1]['typeId'] == pr.ship_init()['typeId']
        assert si[1]['dailyRank'] == pl['dailyRank'] == rank + 1 and pr.d['rank']['rank'] == rank + 1
        hx, hy = w.hero_pos()
        assert (si[1]['x'], si[1]['y']) == (int(hx), int(hy))
        # none until the threshold is passed; the daily calculation gives the same rank too
        msgs = w.reward_msgs({'ep': pl['ep'], 'level': pl['level']}, ep=1)
        assert not [f for n, f in msgs if n == 'ShipInitializationCommand']
        assert RT.daily_rank(pr, force=True) == rank + 1
        print('rank: OK')
    finally:
        if s.world:
            s.world.stop()
    print('OK: Xenomit cargo, Assembly Seprom overflow, Assembly P.E.T. protocol level 4, the rank rising at once')


if __name__ == '__main__':
    main()
