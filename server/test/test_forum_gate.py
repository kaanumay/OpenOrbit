"""Findings of the official Turkish forum (board-tr FAQ): galaxy gates, Double Reward Day, Dispatch, LoW.
Findings and sources: belgeler/forum_tr/karsilastirma/KAPI.md, UZAYLI.md, BAG2.md; result belgeler/forum_tr/_uygulama/KAPI_I.json.

Usage: python -I test_forum_gate.py
"""
import json, os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wiki_gate1 as W    # noqa: E402  (setup: profile, shop, gates)
import galaxy_gates as GT              # noqa: E402
import event_calendar as CAL            # noqa: E402
import dispatch as DSP         # noqa: E402
import low as LOW              # noqa: E402

K = GT.GATES


class Fixed:
    """Replaces random.random with the values given in order (the last value once they run out)."""
    def __init__(self, *v):
        self.v, self.real = list(v), random.random

    def __enter__(self):
        random.random = lambda: self.v.pop(0) if len(self.v) > 1 else self.v[0]

    def __exit__(self, *a):
        random.random = self.real


def finish(key, double=False, dispatch=False, rnd=(0.99,), multiplier=1, done=None):
    pr, m, k = W.setup('forum_' + key)
    if done is not None:
        k.gate(key)['done'] = done
    got = []
    m.prize = lambda loot, n, source=None: got.append((loot, n)) or []
    real = CAL.is_active
    CAL.is_active = lambda e, *a, **kw: (e == 'gg_double_reward' and double) or (e != 'gg_double_reward' and real(e, *a, **kw))
    try:
        with Fixed(*rnd):
            k.finish(key, dispatch=dispatch, multiplier=multiplier)
    finally:
        CAL.is_active = real
    return pr, k, got


def alpha_honor():
    import booster
    from unittest.mock import patch
    for dispatch, double, expected in ((False, False, 170000), (False, True, 340000), (True, True, 200000)):
        pr, _, gates = W.setup('alpha_honor')
        for name in ('booster_hon-b01', 'booster_hon-b02', 'booster_hon-50'):
            booster.add(pr, name, hours=1)
        before = pr.d['pilot']['honourPoints']
        with patch.object(CAL, 'is_active', side_effect=lambda e, *a, **kw: e == 'gg_double_reward' and double):
            gates.finish('alpha', dispatch=dispatch)
        assert pr.d['pilot']['honourPoints'] - before == expected


def loot(pr):
    d = pr.d['other_items']
    return {k: d.get(k, 0) for k in ('resource_collectable_axion-beam-regulator', 'resource_collectable_schism',
                                      'resource_collectable_greenkey' if 'resource_collectable_greenkey' in d else 'x')}


def double_day():
    """Double day: ABR, Schism and UCB-100 x1; Kronos RSB-75/UBR-100/energy x2; for the lucky one the probability is the same, the quantity x2; no Hermes."""
    pr1, k1, _ = finish('kronos', done=3)
    pr2, k2, _ = finish('kronos', double=True, done=3)
    for l in ('ammunition_laser_ucb-100',):
        assert pr2.ammo(l) == pr1.ammo(l), l
    for l in ('ammunition_laser_rsb-75', 'ammunition_rocketlauncher_ubr-100'):
        assert pr2.ammo(l) == 2 * pr1.ammo(l), l
    assert k2.d['energy'] == 2 * k1.d['energy'] == 500
    d1, d2 = pr1.d['other_items'], pr2.d['other_items']
    assert d2['resource_collectable_axion-beam-regulator'] == d1['resource_collectable_axion-beam-regulator'] == 100
    # lucky Zeta Havoc: probability 0.45 (0.5 > 0.45: no drop; had the probability been doubled, 0.9 > 0.5 would have dropped), quantity x2
    _, _, g = finish('zeta', double=True, rnd=(0.5,), done=3)
    assert not [l for l, n in g if l == 'drone_designs_havoc'], g
    _, _, g = finish('zeta', double=True, rnd=(0.0,), done=3)
    assert ('drone_designs_havoc', 2) in g, g
    _, _, g = finish('delta', double=True, rnd=(0.0,), done=3)
    assert not [l for l, n in g if l == 'drone_designs_hermes'] and ('resource_ore_promerium', 900) in g, g
    _, _, g = finish('delta', rnd=(0.0,), done=3)
    assert ('drone_designs_hermes', 1) in g and ('resource_ore_promerium', 450) in g, g
    print('Double Reward Day (ABR/Schism/UCB x1, Kronos ammunition x2, quantity x2 same probability, no Hermes), Delta Promerium: ok')


def first_and_kappa():
    """First clears grant the Epsilon LF-4, Zeta Havoc and the Kronos Spartan recipe. Check the Kappa roll and ABR payouts."""
    for key, loot in (('epsilon', 'equipment_weapon_laser_lf-4'), ('zeta', 'drone_designs_havoc')):
        _, _, g = finish(key, done=0)
        assert (loot, 1) in g, (key, g)
        _, _, g = finish(key, done=1)
        assert loot not in [l for l, n in g], (key, g)
    pr, _, rewards = finish('kronos', double=True, rnd=(0.0,), done=0)
    import assembly
    assert assembly.UNLOCK['recipe_blueprint-spartan'](pr)
    assert all(loot != 'drone_designs_spartan' for loot, _ in rewards)
    for key, n in (('epsilon', 4), ('kappa', 4), ('hades', 1)):
        assert K[key]['reward']['booty']['abr'] == n
    for r, want in ((0.1, 'drone_designs_hercules'), (0.5, 'equipment_weapon_laser_lf-4'), (0.7, 'booster_kappa-b01'), (0.9, None)):
        _, _, g = finish('kappa', rnd=(r,), done=3)
        hit = {l for l, n in g} & {'drone_designs_hercules', 'equipment_weapon_laser_lf-4', 'booster_kappa-b01'}
        assert hit == ({want} if want else set()), (r, g)
    print('First-clear certain rewards, ABR, Kappa single roll: ok')


def schism_and_dispatch():
    """On Booty day Schism goes above the fixed amount; Dispatch has a double day, the Kronos part is 1, the bonus does not count as 'taken', Dispatch Day x1.5."""
    if 'AllGatesSchism' in CAL.ALWAYS:
        pr, _, _ = finish('delta', done=3)
        assert 16 <= pr.d['other_items']['resource_collectable_schism'] <= 21
    pr1, _, _ = finish('alpha', dispatch=True, done=3)
    pr2, _, _ = finish('alpha', dispatch=True, double=True, done=3)
    assert pr2.d['pilot']['ep'] - pr1.d['pilot']['ep'] > 0
    pr3, _, _ = finish('alpha', dispatch=True, multiplier=1.5, done=3)
    assert pr3.d['other_items']['resource_collectable_axion-beam-regulator'] == 3       # 2 x 1.5
    pr, m, k = W.setup('forum_kronos_part')
    real = CAL.is_active
    CAL.is_active = lambda e, *a, **kw: e == 'kronos_day' or real(e, *a, **kw)
    try:
        assert k.kronos_part('alpha', dispatch=True)[0] == 1 and k.kronos_part('beta')[0] == 2
    finally:
        CAL.is_active = real
    sel = GT.bonus_selection()
    key = next(iter(sel))
    pr, m, k = W.setup('forum_bonus')
    m.reward = lambda loot, n: []
    assert k.claim_bonus(key, mark=False)[1] and key not in k.bonus_taken()
    assert k.claim_bonus(key)[1] and key in k.bonus_taken()
    print('Above Schism, double day and Dispatch Day in Dispatch, Kronos part 1, bonus again: ok')


def collectors():
    """The collector's fixed Solidus and TP by tier; gate dispatch only with a completed gate."""
    R = DSP.R
    fx = DSP.Dispatch.fixed
    assert fx(R['17'])['resource_collectable_solidus'] == 100 and fx(R['17'])['currency_experience'] == 100000      # R-05
    assert fx(R['13'])['resource_collectable_solidus'] == 2 and fx(R['13'])['currency_experience'] == 10000          # R-01
    assert fx(R['11'])['resource_collectable_solidus'] == 100 and fx(R['9'])['resource_collectable_solidus'] == 15   # B-05, B-03
    a1 = fx(R['1'])
    assert 'resource_collectable_solidus' not in a1 and a1['ammunition_laser_lcb-10'] and a1['ammunition_rocket_plt-2026']
    assert fx(R['5'])['ammunition_laser_mcb-25'] and DSP.Dispatch.amount('resource_collectable_hydra-alloy', R['17']) == 30
    pr, m, k = W.setup('forum_dispatch')
    d = DSP.Dispatch(pr, k, lambda s: None)
    d.m = m
    if True:
        k.gate('alpha').update(parts=list(range(1, K['alpha']['part'] + 1)), ready=True, done=0)
        ids = [x['gateId'] for x in d.gate_list()[0][1]['gateList']]
        assert K['alpha']['uid'] in ids                                   # in the list (report 2026-10-28), the dispatch is rejected
        assert d.send_gate({'gateId': K['alpha']['uid']})[0][1]['messageType'] == DSP.ERROR_INCOMPLETE_GATE
        k.gate('alpha')['done'] = 1
        ids = [x['gateId'] for x in d.gate_list()[0][1]['gateList']]
        assert K['alpha']['uid'] in ids
    print('Collector tier tables (Solidus 2/6/12/30/100, TP 10,000/50,000/100,000), gate dispatch condition: ok')


def waves_and_data():
    """Sub-wave counts and layouts, protected aliens, Protegit speed, X-1 placement, ore package, LoW exit."""
    assert GT.sub_waves(K['delta'], 10) == 29 and GT.sub_waves(K['streuner'], 5) == 54
    lam3 = next(w for w in K['lambda']['waves'] if w['name'] == 'III')
    assert [(lam3['alien_spawns'][i]['name'], n) for g in lam3['groups'] for i, n in g] == \
        [('Boss Devolarium', 2), ('Boss Sibelonit', 6), ('Boss Devolarium', 2)]
    d2 = next(w for w in K['delta']['waves'] if w['name'] == 'II')
    assert d2['group_counter'] == [2] and [a['name'] for a in d2['alien_spawns'] if a.get('protected')] == ['StreuneR']
    prot = [a for w in K['delta']['waves'] for a in w['alien_spawns'] if a['name'] == 'Protegit']
    assert prot and all(a['speed'] == 472 for a in prot)    # forum 127543: 420 (old scale); official recording 472
    assert K['delta']['reward']['items'] == [['resource_ore_promerium', 450]]
    package = [s for s in K['kappa']['reward']['chance'] if s['item'] == 'ore_pack']
    assert package and package[0]['probability'] == 0.15
    assert GT.K['x1_position']['1']['alpha'] == [3800, 700]
    assert LOW.L['exit'] == {'1': 1, '2': 5, '3': 9} and LOW.L['role']['pirates'] == ['95', 5]
    U = json.load(open(os.path.join(HERE, '..', 'data', 'alien_abilities.json'), encoding='utf-8'))['skills']
    assert U['147']['periodic_summon']['summons'][0]['type'] == 'gg_streuner_3_0' and U['150']['rocket']
    assert U['149']['improvement']['target'] == ['streuner soldier']
    turret = next(w for w in K['streuner']['waves'] if w['name'] == 'IV')['alien_spawns'][0]
    assert turret['name'] == 'Streuner Turret'
    print('Wave layouts (Delta 29, Kuiper 54, Lambda III), protected ones, Protegit 420, Promerium, ore package, X-1 positions, LoW: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    alpha_honor()
    double_day()
    first_and_kappa()
    schism_and_dispatch()
    collectors()
    waves_and_data()
    print('OK: forum gate findings (double day, first clear, Kappa, Schism, Dispatch, collectors, waves, LoW)')
    sys.stdout.flush()
    os._exit(0)
