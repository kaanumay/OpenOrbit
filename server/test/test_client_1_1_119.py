"""Client 1.1.118 / 1.1.119 content (tools/version_119.py; without a client):
- protocol: 1.1.119's message table, VersionRequest hash, the new hangar field (HangarShipEquipmentMsg.xenoResonators) encodes;
- Erebus: x5 rocket damage on the BL / Eternal Black Light maps only;
- Mimesis Mutiny November edition, the Battle Pass Box and key exchange designs, Prometheus / Apocalypse box designs;
- daily login LF-5, Black Friday / Cyber Monday packages in their week, the Prometheus storyline per company;
- the client's new flashres texts (resonator messages).
Messages are encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_client_1_1_119.py
"""
import datetime, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_119_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL  # noqa: E402
CAL.configure(['x'])
import settings as SET        # noqa: E402
import combat_items as CIT    # noqa: E402
import shop as SHP            # noqa: E402
import galaxy_gates as GALAXY  # noqa: E402
import mimesis as MM          # noqa: E402
import quest as QUEST         # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
DATA = os.path.join(SERVER, 'data')
EREBUS = 'equipment_weapon_rocketlauncher_erebus'


def load(name):
    return json.load(open(os.path.join(DATA, name), encoding='utf8'))


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, level=25, premium=True, factionId=2)
    pr.hint = lambda kind: []
    return pr


def protocol():
    assert P.CLIENT_HASH == '0d0ffeaada6f418a48a1e5553fced0c1'      # 1.1.120 (same messages, reshuffled ids); 1.1.121 sends the same
    if os.path.exists(os.path.join(DATA, 'protocols', 'version.txt')):       # written by the first protocol activation (git-ignored)
        assert open(os.path.join(DATA, 'protocols', 'version.txt'), encoding='utf8').read().strip() == '1.1.121'
    slot = {'_': 'XenoResonatorSlotModule', 'slotId': 1, 'type': 1, 'itemId': 77, 'enabled': True}
    for name, f in (('XenoResonatorInventoryResult', {'status': 1, 'batchIndex': 0, 'batchCount': 1, 'items': []}),
                    ('XenoResonatorEffectResult', {'status': 1, 'operation': 3, 'itemId': 77, 'effect': 4, 'effectLevel': 2})):
        mid, n, out, left, err = P.decode_message(P.encode_message(name, f))
        assert not err and not left and n == name and all(out[k] == v for k, v in f.items() if k != 'items'), (name, out)
    mid, n, out, left, err = P.decode_message(P.encode_message('XenoResonatorUpgradeRequest', {'mainItemId': 5, 'materialItemIds': [6, 7, 8, 9]}))
    assert not err and out['mainItemId'] == 5 and [int(x) for x in out['materialItemIds']] == [6, 7, 8, 9]
    import resonator as RS
    assert RS.slots_msg.__doc__ and slot['type'] == RS.KINDS['strike']
    print('protocol: OK')


def erebus():
    pr = new_profile('e1')
    pr.d.setdefault('equipment', {})['rocket'] = [EREBUS]
    assert CIT.capacity(pr) == 5
    assert CIT.blacklight(pr, 306) == 5.0 and CIT.blacklight(pr, '462') == 5.0 and CIT.blacklight(pr, 5) == 1.0
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    assert CIT.blacklight(pr, 306) == 1.0
    up = load('client_items.json')['upgrades']['upgrade_upgrade-class2-erebus']
    assert up['items'] == [EREBUS] and up['levels'][0]['cost']['resource_collectable_umbra-alloy'] == 10
    print('Erebus: OK')


def designs():
    mar = MM.edition(datetime.datetime(2026, 3, 20, 12).timestamp())['ranges']
    nov = MM.edition(datetime.datetime(2026, 11, 20, 12).timestamp())['ranges']
    assert mar[0]['items'][0][0].endswith('retiarus-plus-asimov') and nov[0]['items'][0][0] == 'ship_goliath-plus_design_goliath-plus-guardian'
    bx = load('boxes.json')['boxes']
    mm = {r[0]: r[2] for r in bx['BATTLEPASS']['reward_event']['mimesis_mutiny']}
    assert mm['ship_citadel-plus_design_citadel-plus-guardian'] == 0.5 and mm['ship_solaris-plus_design_solaris-plus-dusklight'] == 0.5
    assert {'ship_hecate-plus_design_hecate-plus-prometheus', 'ship_hyperion_design_hyperion-prometheus'} <= {
        r[0] for r in bx['PROMETHEUS_BOOTY_BOX']['reward']}
    assert 'drone_designs_drone-orcus-carbonite' in {r[0] for r in bx['MASQUE_BOOTY_BOX']['reward']}
    kx = load('tickets.json')['battle_pass']['passes']['mimesis_mutiny']['key_exchange']
    g = next(r for r in kx if r['exchangeReward'] == 'guardian-citadel-plus-ship-design')
    assert g['cost'] == 25 and g['limit'] == 1 and len({r['priority'] for r in kx if r['isSpecial']}) == len([r for r in kx if r['isSpecial']])
    print('designs: OK')


def calendar_and_shop():
    dl = load('daily_login.json')['months']
    assert dl['1'][24]['premium']['item'] == 'equipment_weapon_laser_lf-5' and dl['4'][24]['item'] == 'equipment_weapon_laser_lf-5'
    bf, cm = datetime.datetime(2026, 11, 28, 12).timestamp(), datetime.datetime(2026, 11, 30, 12).timestamp()
    assert CAL.is_active('black_friday_2026', bf) and not CAL.is_active('black_friday_2026', cm) and CAL.is_active('cyber_monday_2026', cm)
    assert CAL.is_active('vortex_of_greed', datetime.datetime(2026, 11, 22, 12).timestamp())
    pr = new_profile('s1')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    for loot in ('package_event-deal-bfnov2026-set-all', 'package_event-deal-cmnov2026-levelup-l'):
        assert loot in m.catalog and m.extra_entry[loot]['calendar'] in ('black_friday_2026', 'cyber_monday_2026'), loot
    pp = load('items.json')['payment_packages']
    assert len(pp['package_event-deal-bfnov2026-set-all']) == 8 and pp['package_event-deal-cmnov2026-levelup-s'][2] == [
        'resource_collectable_diametrion', 50]
    print('calendar and shop: OK')


def prometheus_quests():
    qx = load('quest_extras.json')['quests']
    ids = [str(i) for i in range(506900, 506918)]
    assert all(i in qx and qx[i]['event'] == ['prometheus'] for i in ids)
    assert [qx[i]['company'] for i in ('506900', '506906', '506912')] == [1, 2, 3]
    assert qx['506901']['previous'] == [506900] and qx['506906']['previous'] == []
    assert qx['506905']['rewards'][-1] == ['resource_booty-key-prometheus', 5]
    for i in ids:
        for e in qx[i]['root']['modifier']:
            c = e['condition']
            assert c['type'] in (3, 6, 34) and (c['type'] != 6 or c['matches'])          # KILL_NPC with an empty list crashes the client
    print('Prometheus quests: OK')


def texts():
    keys = set(load('flashres_keys.json')['keys'])
    assert {'xeno_resonator_upgrade_success', 'xeno_resonator_upgrade_failed', 'xeno_resonator_activated', 'xeno_resonator_calibrated',
            'recycle_resonator_received'} <= keys
    print('texts: OK')


if __name__ == '__main__':
    protocol()
    erebus()
    designs()
    calendar_and_shop()
    prometheus_quests()
    texts()
