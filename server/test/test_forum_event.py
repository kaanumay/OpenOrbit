"""Findings of the official Turkish forum (board-tr FAQ): Chromin Rush (10:00 opening, run recipes, packages), Agatus (hours, dates, box),
Perseus 2024 and Cosmic Cache, LF-4 days, event shop rows, Fever sets, Infiltration company ranking, Astral Salvage
Core, Invasion tier rewards. Findings: belgeler/forum_tr/karsilastirma/BAG*.md, UZAYLI.md, KAPI.md, GEMI2.md; result
belgeler/forum_tr/_uygulama/ETK_I.json.

Usage: python -I test_forum_event.py
"""
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wiki_crafting as W      # noqa: E402  (new_profile, game)
import event_calendar as CAL               # noqa: E402
import assembly as ASM            # noqa: E402
import shop as SHP               # noqa: E402
import fever as FV                # noqa: E402
import infiltration as INF                # noqa: E402
import astral as ASTEROIDS              # noqa: E402
import protocol as P              # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), 'data')
EV = json.load(open(os.path.join(DATA, 'events.json'), encoding='utf8'))['events']
EX = json.load(open(os.path.join(DATA, 'extra_events.json'), encoding='utf8'))
ts = lambda *a: datetime.datetime(*a).timestamp()


def chromin():
    """First day 10:00 - last day 23:59; 6-9 recipes per run; Chromin Pack (60,000) in the shop during the event."""
    CAL.configure(['x'])
    assert 'chromin' not in CAL.active(ts(2026, 10, 1, 9, 59)) and 'chromin' in CAL.active(ts(2026, 10, 1, 10, 0))
    assert 'chromin' in CAL.active(ts(2026, 10, 7, 23, 30)) and 'chromin' not in CAL.active(ts(2026, 10, 8, 0, 30))
    run = ASM.chromin_recipes(ts(2026, 10, 2, 12))
    assert len(run) == 9 and 'recipe_blueprint-chromin-zephyr' in run, run
    assert ASM.chromin_recipes(ts(2026, 10, 20, 12)) is None
    assert ASM.chromin_recipes(ts(2027, 9, 30, 12)) == run                          # repeats every 52 weeks
    pr = W.new_profile('fe_chr', 'Chr')
    vis = [k for k in ASM.event_recipes(pr, ts(2026, 10, 2, 12)) if 'chromin' in k]
    assert set(vis) <= run and len(vis) == len(run), (vis, run)
    m = SHP.Shop(pr, W.game.TEMPLATE.replies, lambda s: None)
    loot = 'package_event-deal-chromin'
    assert m.contents(loot, 1) == [('resource_collectable_chromin', 60000)] and m.extra_entry[loot]['calendar'] == 'chromin'
    assert 'package_event-deal-chrominXL' not in m.extra_entry          # the quantity is not in the source, there is no icon in the client
    print('Chromin: 10:00 opening, the 9 recipes of the run, 60,000 Chromin package: ok')


def agatus_perseus():
    """Agatus every day 08:00-23:59, two forum dates, the reward is in AGATUS_BOX; Perseus 2024; the Jump Voucher in the Cosmic Cache."""
    net = EV['agatus']
    assert net['map']['hours'] == [[8, 24]]
    assert ['2023-07-28', '2023-08-01'] in net['periods'] and ['2024-05-24', '2024-05-31'] in net['periods']
    assert net['map']['box_drop']['event_agatus_x8']['type'] == 'AGATUS_BOX'
    CAL.configure(['x'])
    assert 'agatus' in CAL.active(ts(2024, 5, 25, 12)) and 'agatus' not in CAL.active(ts(2024, 6, 2, 12))
    pe = EV['perseus']
    assert ['2024-09-04', '2024-09-10'] in pe['periods'] and 'perseus' in CAL.active(ts(2024, 9, 5, 12))
    assert ['resource_jumpvoucher', 1] in pe['map_extra'][0]['boxes'][0]['contents']
    print('Agatus hours, dates and box; Perseus 2024 and the Jump Voucher: ok')


def lf4_and_shop():
    """The LF-4 Day extra reward is certain; Enhanced: Delta/Epsilon/Lambda/Kuiper HP/MD/PD or 10,000 UCB-100, Kappa PD, Zeta MD 100%;
    R-IC3 / WIZ-X in winter, VB-142 in Immortal Union, CC-A..H in the Space Cup shop."""
    assert EV['lf4_day']['gate_reward'][0]['probability'] == 1.0
    g = {tuple(r['gates']): r for r in EV['lf4_enhanced']['gate_reward']}
    assert len(g[('delta', 'epsilon', 'lambda', 'streuner')]['choice']) == 4 and g[('kappa',)]['probability'] == g[('zeta',)]['probability'] == 1.0
    rows = {r['lootId']: r for r in json.load(open(os.path.join(DATA, 'items.json'), encoding='utf8'))['extra_shop']['ammunition']}
    assert (rows['ammunition_specialammo_r-ic3']['uridium'], rows['ammunition_specialammo_r-ic3']['calendar']) == (300, 'winter')
    assert rows['ammunition_specialammo_wiz-x']['calendar'] == 'winter' and rows['ammunition_laser_vb-142']['uridium'] == 5
    assert all(rows['ammunition_laser_spacecup_group-%s' % c]['calendar'] == 'spacecup' for c in 'abcdefgh')
    pr = W.new_profile('fe_shop', 'Shop')
    m = SHP.Shop(pr, W.game.TEMPLATE.replies, lambda s: None)
    assert 'ammunition_specialammo_r-ic3' in m.catalog and m.catalog['ammunition_laser_vb-142']['price'] == [5.0]
    print('LF-4 days (certain, enhanced choices), event ammunition shop rows: ok')


def fever_sets():
    """November 2021 (BL), January and July 2026 (Plutus), March and November 2025 (Mimesis BL) sets; on overlap the newest set."""
    c = FV.cfg(ts(2026, 7, 16, 19, 30))
    assert c['start'] == '2026-07-15' and c['events'] == ['ship_boost_event_gop_maps'] and 450 in c['map_ids']
    s = FV.slot_for(ts(2026, 7, 16, 19, 30))
    assert 'Paladin' in s['ships'] and s['effects'] == {'EVASION': 25, 'SPEED': 10, 'ABILITY_COOLDOWN_TIME': -25}
    assert FV.cfg(ts(2026, 11, 12, 19, 30))['start'] == '2025-11-12'                # the November 2025 Mimesis set 364 days later
    assert FV.cfg(ts(2021, 11, 15, 19, 30))['start'] == '2021-11-14'
    print('Fever sets (November 2021, January/July 2026 Plutus, Mimesis 2025): ok')


def infiltration():
    """Company ranking in the side bar: UpdateEventSummaryScoreCommand (eventType 'Infiltration'); +1 to the company that destroys the team."""
    pr = W.new_profile('fe_sz', 'Sz')
    s = INF.Infiltration(pr, None, lambda *a: None)
    n, f = s.score_cmd()
    assert n == 'UpdateEventSummaryScoreCommand' and f['eventType'] == 'Infiltration' and len(f['scoreCommandList']) == 3
    P.decode_message(P.encode_message(n, f))
    me = int(pr.d['pilot']['factionId'])
    out = s.round_over(True)
    assert out[0][1]['scoreCommandList'][me - 1]['score'] == 1
    s.round_over(False)
    assert s.scores()[str(me)] == 1
    print('Infiltration company ranking (side bar): ok')


def other():
    """Astral: Salvage Core every time; Invasion: the reward is the same at every tier."""
    assert ASTEROIDS.SALVAGE_CHANCE == 1.0
    k = EX['invasion']['gates']
    a1 = k['invasion_old_1_1']['waves'][0]['alien_spawns'][0]
    a3 = k['invasion_old_3_1']['waves'][0]['alien_spawns'][0]
    assert a1['reward'] == a3['reward'] and a3['hp'] == 3 * a1['hp']
    print('Astral Salvage Core, Invasion tier rewards: ok')


def main():
    chromin()
    agatus_perseus()
    lf4_and_shop()
    fever_sets()
    infiltration()
    other()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
