"""Official Turkish forum (board-tr FAQ) findings: Battle Pass boxes, swap rows, the key limit, Apocalypse / Red-Blue /
Perseus boxes, key packages, set titles, Elite Marksman, Immortal Passion. Findings: belgeler/forum_tr/karsilastirma/BAG2-6.md,
UZAYLI.md; result belgeler/forum_tr/_uygulama/KUTU_BILET_I.json.

Usage: python -I test_forum_box.py
"""
import datetime, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wiki_crafting as W      # noqa: E402
import shop as SHP               # noqa: E402
import rankings as RK             # noqa: E402
import battle_pass as BPS        # noqa: E402
import achievement as ACV             # noqa: E402
import event_end as ES        # noqa: E402
import event_calendar as CAL               # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), 'data')
K = json.load(open(os.path.join(DATA, 'boxes.json'), encoding='utf8'))['boxes']
BP = K['BATTLEPASS']['reward_event']
row = lambda rows, loot, n=None: next(r for r in rows if r[0] == loot and (n is None or r[1] == n))


def boxes():
    """Plutus, Astral, Labyrinth BP boxes; Apocalypse standard package; Red/Blue Seprom 100; Perseus Permit Plus."""
    assert row(BP['plutus'], 'ammunition_laser_a-bl')[2] == 15.0 and row(BP['plutus'], 'pet_designs_pet-orcus-nobilis')[2] == 0.25
    assert row(BP['plutus'], 'pet_designs_pet-pusat-nobilis')[2] == 0.30 and row(BP['plutus'], 'ship_hecate-plus_design_hecate-plus-nobilis')[2] == 0.2
    assert row(BP['astral_ascension'], 'resource_collectable_mucosum')[2] == 5.0
    assert row(BP['astral_ascension'], 'ship_pusat-plus_design_pusat-plus-astral')[2] == 1.0
    assert row(BP['labyrinth'], 'ship_citadel-plus_design_citadel-plus-frost')[2] == 0.5
    assert round(sum(r[2] for r in BP['labyrinth']), 6) == 100 and round(sum(r[2] for r in BP['astral_ascension']), 6) == 100
    ma = K['MASQUE_BOOTY_BOX']['reward']
    # board-en FAQ 118635 (last edited 2024-11-16; Additional Content 70%): SAB-50 15%, MCB-50 5%, Hellstorm-1 10%, SAR-2 1,500 10%
    # (the Turkish forum's tables are from 2019-2020)
    assert row(ma, 'ammunition_laser_mcb-50')[2] == 3.5 and row(ma, 'ammunition_laser_sab-50')[2] == 10.5
    assert row(ma, 'ammunition_rocketlauncher_hstrm-01')[2] == 7.0 and row(ma, 'ammunition_rocketlauncher_sar-02')[1] == 1500
    assert row(K['PIRATE_BOOTY_RED']['reward'], 'resource_ore_seprom')[1] == row(K['PIRATE_BOOTY_BLUE']['reward'], 'resource_ore_seprom')[1] == 100
    assert row(K['PERSEUS_BLESSING_BOOTY_BOX']['reward'], 'resource_collectable_permit-plus')
    print('Battle Pass boxes, Apocalypse, Red/Blue Seprom, Perseus Permit Plus: ok')


def exchange_and_key():
    """Plutus LF-5 Mortifier 215, no CC-C; Labyrinth N.O.V.A. 8 x3; BP key is capped by the client at 1,000; box key packages."""
    pl = {r['exchangeReward']: r for r in BPS.PASSES['plutus']['key_exchange']}
    assert pl['lf-5-mortifer']['cost'] == 215 and 'cc-c-x3000' not in pl
    nova = next(r for r in BPS.PASSES['labyrinth']['key_exchange'] if r['exchangeReward'] == 'nova')
    assert (nova['cost'], nova['limit']) == (8, 3)
    pr = W.new_profile('fk_bpk', 'Bpk')
    pr.add_resource(BPS.KEY, 990)                    # the client's stack limit is 1,000 (the forum's 250 is old: a wrong finding)
    assert pr.add_resource(BPS.KEY, 30) == 1000
    m = SHP.Shop(pr, W.game.TEMPLATE.replies, lambda s: None)
    for loot, key in (('deal_blackBooty', 'resource_booty-key-black'), ('deal_masqueBooty', 'resource_booty-key-masque')):
        assert m.contents(loot, 1) == [(key, 5)] and loot in m.catalog
    assert 'deal_booty-key-red' not in m.extra_entry                 # no icon in the client (live): by the Assembly recipe
    print('Swap rows, 1,000 key limit (client), box key packages: ok')


def titles():
    """Set title by date (the client's title_<ranking>-<month><year>set<n> keys); Elite Marksman; Immortal Passion per period."""
    ts = lambda *a: datetime.datetime(*a).timestamp()
    assert RK.set_title('title_blacklightRankings-sep2026set1', ts(2026, 7, 26, 12)) == 'title_blacklightRankings-jul2026set2'
    assert RK.set_title('title_astralRankings-oct2026set1', ts(2025, 12, 18, 12)) == 'title_astralRankings-dec2025set1'
    assert RK.set_title('title_astralRankings-oct2026set1', ts(2026, 10, 15, 12)) == 'title_astralRankings-oct2026set1'   # not in the list
    # Elite Marksman: the top 10 with a Synk hunt when the Labyrinth ends
    pr = W.new_profile('fk_lab', 'Lab')
    pr.d['labyrinth'] = {'key': 0, 'hunts': 3}
    e = ES.EventEnd(pr, SHP.Shop(pr, W.game.TEMPLATE.replies, lambda s: None), lambda s: None)
    e.st['labyrinth'] = time.time() - 86400
    real = CAL.is_active
    CAL.is_active = lambda ev, now=None: False
    try:
        e.tick(time.time())
    finally:
        CAL.is_active = real
    assert 'title_frozenLabyrinth-marksman' in ACV.state(pr)['titles']
    # Immortal Passion: progress per period
    assert ACV.ACH['achievement_event_valentine']['period_reset'] == 'immortal_union'
    print('Set titles, Elite Marksman, Immortal Passion period reset: ok')


def main():
    boxes()
    exchange_and_key()
    titles()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
