"""Client 1.1.120 content (tools/particle.py, tools/regen_all.py with the 1.1.120 client; without a client):
- maps: 430-445 are Frozen Labyrinth maps again (scaleFactor 2), the Mimesis Mutiny escort route scales with them;
- ships: a 4th particle cannon slot; the Midas (Aurum) cannons, MR-Aurum breakers and AUS slugs in the shop data;
- the new ship designs have a way to be earned (event_appearances), the Neon designs an Assembly recipe during the Fiesta Gate and
  their event bonus until 31 December 2026; the Birthday Gate daily quest;
- the shop deals of the client's package texts (Frost bundles with the 2026 Winter Battle Pass, Energy Midas, resonator and Neon Prism
  coupons with the Fiesta Gate);
- the client's new texts (Ambient Occlusion setting, Omni resonator, the Midas Synthesis tab).
No real profile is used.

Usage: python -I test_client_1_1_120.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_120_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL  # noqa: E402
import assembly as ASM        # noqa: E402
import player_profile as PP   # noqa: E402
import map_links as H         # noqa: E402
import mimesis as MM          # noqa: E402
import particle as PC         # noqa: E402
import synthesis as SY        # noqa: E402
import shop as SHP            # noqa: E402
import galaxy_gates as GALAXY  # noqa: E402

DATA = os.path.join(SERVER, 'data')
NEW_DESIGNS = ['ship_basilisk_design_basilisk-frost', 'ship_bigboy_design_bigboy-neon', 'ship_citadel-plus_design_citadel-plus-blaze',
               'ship_hyperion_design_hyperion-frost', 'ship_orcus_design_orcus-bdayriot', 'ship_retiarus-plus_design_retiarus-plus-frost']


def load(name):
    return json.load(open(os.path.join(DATA, name), encoding='utf8'))


def maps():
    assert H.SCALE.get(430) == 2 and H.SCALE.get(445) == 2 and H.map_size(430) == (H.MAP_W * 2, H.MAP_H * 2)
    for m in MM.MAPS:
        k = H.SCALE.get(m, 1.0)
        assert MM.route(m) == [(x * k, y * k) for x, y in MM.D['route']]
        w, h = H.map_size(m)
        assert all(0 < x < w and 0 < y < h for x, y in MM.route(m)), m
    print('maps: OK')


def ships():
    items = load('client_items.json')['items']
    assert int(items['ship_goliath']['slots']['cannons']) == 4 and int(items['ship_solace-plus']['slots']['cannons']) == 4
    loots = ['equipment_weapon_cannon_%s-midas' % t for t in ('c', 'uc', 'r', 'ep', 'ma', 'leg', 'ul')]
    assert all(PC.CANNONS[x]['element'] == 'aurum' for x in loots)
    assert [PC.CANNONS[x]['immobilize']['chance'] for x in loots] == [0, 0, 0, 0.12, 0.18, 0.27, 0.4]
    assert [PC.SHIELDS['equipment_cannon_shield_mr-a0%d' % i]['defense'] for i in range(1, 7)] == [80, 240, 480, 960, 1120, 1280]
    assert sum(1 for r in SY.RECIPES.values() if r['table'] == 'table_4' and r['star'] == 0 and r['ship']) == 15     # one UL Midas per ship
    print('ships: OK')


def designs():
    looks = load('event_appearances.json')['looks']
    for loot in NEW_DESIGNS:
        assert looks[loot]['paths'], loot
    assert looks['ship_citadel-plus_design_citadel-plus-blaze']['event'] == 'obsidian_booty'       # news obsidianDec2026
    recipes = load('recipes.json')
    neon = [r for r in recipes['recipes'].values() if isinstance(r, dict) and 'resource_collectable_neon-prism' in (r.get('parts') or {})]
    assert len(neon) == 7 and all(r['parts']['resource_collectable_neon-prism'] == 1000 for r in neon)    # Fiesta Gate 2026: 1,000 each
    # Neon recipes only while the Fiesta Gate runs (or when the pilot holds Neon Prism)
    pr = PP.Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'neon.json'))
    open_ = time.mktime((2026, 12, 14, 12, 0, 0, 0, 0, -1))
    closed = time.mktime((2026, 10, 14, 12, 0, 0, 0, 0, -1))
    CAL.configure(['x'])
    assert 'recipe_blueprint-season-orcus-neon' in ASM.event_recipes(pr, open_)
    assert 'recipe_blueprint-season-orcus-neon' not in ASM.event_recipes(pr, closed)
    # the Neon bonus (+100% HP, +20% shield, +10% damage) until 31 December 2026
    sid = pr.d['active_ship'] if 'active_ship' in pr.d else next(iter(pr.d['ships']))
    pr.d['ships'][sid].update(lootId='ship_orcus', design='ship_orcus_design_orcus-neon')
    real = time.strftime
    try:
        time.strftime = lambda f, t=None: '2026-12-14' if f == '%Y-%m-%d' else real(f, *(() if t is None else (t,)))
        b = pr.ship_row(sid)['bonus']
        assert b['hp'] >= 1.0 and b['shield'] >= 0.2 and b['laser'] >= 0.1
        time.strftime = lambda f, t=None: '2027-01-01' if f == '%Y-%m-%d' else real(f, *(() if t is None else (t,)))
        assert pr.ship_row(sid).get('bonus', {}).get('hp', 0) < 1.0
    finally:
        time.strftime = real
    q = load('quest_extras.json')['quests']['506950']
    assert q['event'] == ['fiesta'] and q['repeat'] == 'daily' and q['rewards'] == [['resource_collectable_neon-prism', 60],
                                                                                   ['resource_collectable_galaxy-coupon', 2]]
    print('designs: OK')


def shop():
    ts = lambda m, d: time.mktime((2026, m, d, 12, 0, 0, 0, 0, -1))
    CAL.configure(['x'])
    assert CAL.is_active('labyrinth', ts(12, 20)) and not CAL.is_active('labyrinth', ts(12, 14))     # Winter Battle Pass 16-30 Dec 2026
    assert CAL.is_active('fiesta', ts(12, 14)) and not CAL.is_active('fiesta', ts(12, 28))
    pp, ex = SHP.ITEMS['payment_packages'], {r['lootId']: r for r in SHP.ITEMS['extra_shop']['extras']}
    frost = ['package_event-deal-frostdec2026-fullpack', 'package_event-deal-retiarus-p-frost', 'package_event-deal-hyperion-frost']
    fiesta = ['package_event-deal-%s' % s for s in ('sa-resonator-leg', 'a-resonator-ma', 's-resonator-ma', 'np-coupon-s', 'np-coupon-m',
                                                   'np-coupon-l')]
    assert 'package_event-deal-s-m-orcus' not in pp           # one Energy Midas each: the extra shop sells every Energy Midas already
    assert all(ex[x]['calendar'] == 'labyrinth' for x in frost) and all(ex[x]['calendar'] == 'fiesta' for x in fiesta)
    # contents as in the client's texts
    assert pp['package_event-deal-frostdec2026-fullpack'] == [['ship_hyperion_design_hyperion-frost', 1],
                                                              ['ship_retiarus-plus_design_retiarus-plus-frost', 1],
                                                              ['ammunition_laser_rsb-75', 6000], ['ammunition_laser_ucb-100', 3000],
                                                              ['ammunition_spool_gsp-300', 1000]]
    assert pp['package_event-deal-sa-resonator-leg'][:2] == [['equipment_xenoresonator_leg-strike-resonator', 1],
                                                              ['equipment_xenoresonator_leg-aegis-resonator', 1]]
    assert [pp['package_event-deal-np-coupon-%s' % s][0][1] for s in 'sml'] == [30, 300, 1000]
    # sold during the event and the contents arrive
    pr = PP.Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'shop.json'))
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    assert all(x in m.catalog for x in frost + fiesta)
    m.shop_gate = None
    pr.d['pilot']['uridium'] = 10 ** 7
    m.buy('package_event-deal-np-coupon-m', 1, 'extras')
    m.buy('resource_collectable_energy-midas-orcus', 1, 'extras')
    assert pr.resource('resource_collectable_neon-prism') == 300 and pr.resource('resource_collectable_energy-midas-orcus') == 1
    assert 10 ** 7 - pr.d['pilot']['uridium'] == round(63500 * (1 - m.discount()))       # 13,500 + 50,000; the Premium discount applies
    # the ship-bound energies are listed for the ships in the hangar only, and kept when the full extras tab is cut (SHOP_MAX)
    sid = next(iter(pr.d['ships']))
    pr.d['ships'][sid]['lootId'] = 'ship_orcus'
    import stores as STO
    STO.Stores(pr, m, lambda s: None)            # as in the game: event rows only while their event runs (shop_gate)
    rows = [it['lootId'] for it in m.shop_list('extras')[1]['itemList']]
    assert 'resource_collectable_energy-midas-orcus' in rows and 'resource_collectable_energy-midas-venom' not in rows
    assert 'resource_collectable_voyagers-oath-token' in rows and len(rows) <= SHP.SHOP_MAX
    print('shop: OK')


def texts():
    keys = set(load('flashres_keys.json')['keys'])
    assert {'setting_ambient_occlusion', 'synthesis_resonator_omni', 'synthesis_table_4_select_title',
            'window_objectives_bp_highlight_title-winterevent2026'} <= keys
    assert SY.TABLE_KEYS['table_4'] == 'synthesis_table_4'
    print('texts: OK')


if __name__ == '__main__':
    maps()
    ships()
    designs()
    shop()
    texts()
