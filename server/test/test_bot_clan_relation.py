"""A shown bot ship whose clan or relation changes is recoloured with ClanRelationChangedCommand (the client's handler sets
ClanDiplomacy and ClanID in place); nothing goes while nothing changes or the ship is not shown.
No real save is used (temporary folder). Usage: python -I test_bot_clan_relation.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
from bot import ship as BG              # noqa: E402
from bot import society as T            # noqa: E402


def main():
    w, sent, n = TM.rate()
    BG.appearance(w, n)
    assert BG.relation_msgs(w, n) == [], 'not shown yet'
    w.visible.add(n.id)
    assert BG.relation_msgs(w, n) == [], 'nothing changed'
    pl = T.profile(n.bot).d['pilot']
    old = pl.get('clanId')
    pl['clanId'] = 4242
    m = BG.relation_msgs(w, n)
    assert len(m) == 1 and m[0][0] == 'ClanRelationChangedCommand' and m[0][1]['userId'] == n.id and m[0][1]['clanId'] == 4242, m
    assert BG.relation_msgs(w, n) == [], 'sent twice'
    pl['clanId'] = old
    print('OK: bot ship clan/relation change -> ClanRelationChangedCommand once')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
