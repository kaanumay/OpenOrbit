"""Legacy upgrade system (panel: legacy_upgrade, legacy_upgrade_price; without a client):
- off by default, the price multiplier is visible only while the legacy system is on (condition);
- while off the cost is the client's materials; while on only uridium: the legacy system's 100% cost (104,250 U. for 16; CBS outer 268,500,
  inner 402,750; class0 a quarter), scaled by the multiplier, free at 0; the Upgrade Hour discount applies to uridium;
- when build is on it spends only uridium (no ABR); the spent() refund is from the same cost;
- the panel writes the table to the client (write_legacy_upgrade), {} while off.
Usage: python -I test_legacy_upgrade.py
"""
import datetime, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.argv = ['game.py', tempfile.mkdtemp(prefix='oo_legacy_upgrade_')]
import settings as SET             # noqa: E402
import upgrades as UPG        # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
U = 'currency_uridium'
NOW = datetime.datetime(2026, 11, 4, 3, 0).timestamp()        # outside Upgrade Hour (Wednesday night)


def main():
    assert SET.DEFAULTS['legacy_upgrade'] is False and SET.DEFAULTS['legacy_upgrade_price'] == 1.0
    assert SET.BY_KEY['legacy_upgrade_price']['condition'] == 'legacy_upgrade'
    key = 'upgrade_upgrade-class1'
    mgmt = UPG.Upgrade(Profile(0, os.path.join(tempfile.mkdtemp(prefix='oo_legacy_upgrade_p_'), 'p.json')), print)
    assert not UPG.bonus_hour(NOW)
    need, _ = mgmt.cost(key, 0, 1, NOW)
    assert 'resource_collectable_axion-beam-regulator' in need, need
    SET._state['d'] = {'legacy_upgrade': True}
    need, secs = mgmt.cost(key, 0, 15, NOW)
    assert need == {U: 104250} and secs > 0, need
    assert mgmt.cost('upgrade_upgrade-class3-cbs', 0, 15, NOW)[0] == {U: 268500}
    assert mgmt.cost('upgrade_upgrade-class4-cbs', 0, 15, NOW)[0] == {U: 402750}
    assert mgmt.cost('upgrade_upgrade-class0', 0, 1, NOW)[0] == {U: 976}
    assert mgmt.cost('upgrade_upgrade-class10', 15, 4, NOW)[0] == {U: 10430 + 10865 + 11300 + 11735}
    hour = next(t for t in (NOW + h * 3600 for h in range(24 * 14)) if UPG.bonus_hour(t))
    assert mgmt.cost(key, 0, 1, hour)[0] == {U: 2928}, mgmt.cost(key, 0, 1, hour)        # 3,905 x 0.75 rounded down (like the client)
    SET._state['d'] = {'legacy_upgrade': True, 'legacy_upgrade_price': 0.5}
    assert mgmt.cost(key, 0, 1, NOW)[0] == {U: 1952}
    SET._state['d'] = {'legacy_upgrade': True, 'legacy_upgrade_price': 0.0}
    assert mgmt.cost(key, 0, 3, NOW)[0] == {}
    # build: only uridium; spent from the same cost
    SET._state['d'] = {'legacy_upgrade': True}
    pr = Profile(0, os.path.join(tempfile.mkdtemp(prefix='oo_legacy_upgrade_p_'), 'p.json'))
    pr.d['pilot'].update(uridium=10000)
    iid = 999001
    pr.d['items'][str(iid)] = 'equipment_weapon_laser_lf-3'
    y = UPG.Upgrade(pr, print)
    y.build({'recipeLootId': key, 'targetItemId': iid, 'amount': 1}, now=NOW)
    assert pr.d['pilot']['uridium'] == 10000 - 3905, pr.d['pilot']['uridium']
    y.collect({'recipeLootId': key, 'targetItemId': iid}, now=NOW + 10 ** 6)
    assert UPG.item_level(pr, iid) == 1 and UPG.spent(pr, iid) == {U: 3905}
    SET._state['d'] = {}
    assert UPG.legacy_table() == {}
    t = UPG.legacy_table(True, 2.0)
    assert t[key][0] == 7810 and len(t['upgrade_upgrade-class10']) == len(UPG.UP['upgrade_upgrade-class10']['levels'])
    # panel: into the client's BepInEx folder
    sys.path.insert(0, os.path.join(HERE, '..', 'panel'))
    import panel as P
    folder = tempfile.mkdtemp(prefix='oo_legacy_upgrade_i_')
    os.makedirs(os.path.join(folder, 'BepInEx'))
    settings_file = os.path.join(folder, 'settings.json')
    P.settings_file = lambda slot=None: settings_file
    SET.write(settings_file, {'legacy_upgrade': True, 'legacy_upgrade_price': 1.5})
    P.write_legacy_upgrade(folder)
    out = os.path.join(folder, 'BepInEx', 'openorbit', 'legacy_upgrade.json')
    d = json.load(open(out, encoding='utf8'))
    assert d[key][0] == round(3905 * 1.5) and set(d) == set(UPG.UP), d.get(key)
    SET.write(settings_file, {})
    P.write_legacy_upgrade(folder)
    assert json.load(open(out, encoding='utf8')) == {}
    print('legacy upgrade system: OK')


if __name__ == '__main__':
    main()
