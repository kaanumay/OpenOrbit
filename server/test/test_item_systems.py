"""O6 - missing item systems test (roadmap O6, 2026-10-18; without a client):
- emotes: one is removed from the shortcut bar (actionType 1), EmoteActivationCommand and the shared cooldown (group 58), cannot be used on cooldown or
  with no quantity, the cooldown area at login;
- boosters: aliases (MAX-BP01 five B01, NBX -> bb-01, NQR -> qr-01, PCOMB -> prc-b01 + prm-b01), effects (bonus box,
  quest reward x2 without uridium, Hybrid Alloy amount x2);
- Xeno Resonator: the Resonator tab in Synthesis (C's cost is the resource the player holds most of), C and higher quality merging
  (the main resonator's attributes are kept, the number grows with quality, Collapse/Evernight do not come together), the hangar attribute row, the best
  Strike Resonator's effect on the Singularity field (radius, duration, total damage, aftershock, slowing, tracking);
- shop: emotes, boosters and resonator resources with uridium; the UL-Indra ship cannons in Synthesis.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_item_systems.py
"""
import json, os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_o6_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module                  # noqa: E402
import settings as SET             # noqa: E402
import galaxy_gates as GALAXY           # noqa: E402
import shop as SHP           # noqa: E402
import booster as BOOSTER     # noqa: E402
import quest as QUEST         # noqa: E402
import synthesis as SY        # noqa: E402
import resonator as RS        # noqa: E402
import particle as PC         # noqa: E402
import combat_items as CIT       # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)
EMOTE = 'ammunition_specialammo_emote_alien-angry'


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def rts(msgs):
    for n, f in msgs:
        rt(n, f)
    return msgs


def names(msgs):
    return [n for n, f in msgs]


def new_profile(name):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9, level=25, premium=True, factionId=2)
    pr.hint = lambda kind: []
    menu = next(m for m in game.TEMPLATE.entry['ready'] if m['_m'] == 'MenuInitializationCommand')
    pr.patch_template('MenuInitializationCommand', json.loads(json.dumps(menu)))       # the shortcut bar's state template
    return pr


def shop(pr):
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    return m


def world(pr, map_id=5):
    sent = []
    w = world_module.World(pr, lambda m: sent.extend((n, rt(n, f)) for n, f in m), lambda s: None, map_id, None)
    return w, sent


def phrases():
    pr = new_profile('e1')
    pr.add_ammo(EMOTE, 2)
    w, sent = world(pr)
    st = pr.menu_status(EMOTE)
    assert st and st['visible'] and st['counterValue'] == 2                      # hidden in the template; visible if held
    w.menu_action({'menuItemId': EMOTE, 'actionType': 1})
    em = [f for n, f in sent if n == 'EmoteActivationCommand']
    assert em == [{'userId': w.hid, 'lootId': EMOTE}] and pr.ammo(EMOTE) == 1
    timer = next(f for n, f in sent if n == 'MenuItemCooldownGroupTimerCommand')
    assert timer['cooldownType']['typeValue'] == 58 and timer['maxTime'] == 20000
    sent.clear()
    w.menu_action({'menuItemId': EMOTE, 'actionType': 1})                       # on cooldown
    assert 'EmoteActivationCommand' not in names(sent) and pr.ammo(EMOTE) == 1
    assert CIT.item_cooldown('ammunition_specialammo_emote_bunny-sad') == (58, 20)      # shared group (another emote waits too)
    assert not w.emote('ammunition_specialammo_emote_bunny-sad')                         # no quantity
    pr.d.setdefault(CIT.TIMERS, {})['58'] = [0, 0]
    w.items.waiting.clear()
    assert w.emote(EMOTE, time.time()) and pr.ammo(EMOTE) == 0
    w.menu_action({'menuItemId': EMOTE, 'actionType': 0})                       # a single click: selection, not use
    assert CIT.timer_fields(pr, EMOTE) is not None                                 # the cooldown running at login
    w.stop()
    print('emotes: OK')


def boosters():
    pr = new_profile('b1')
    BOOSTER.add(pr, 'booster_max-bp01')
    act = BOOSTER.active(pr)
    assert sorted(act) == sorted(BOOSTER.ALIAS['booster_max-bp01'][i][0] for i in range(5)) and 'booster_max-bp01' not in act
    assert all(abs(s - 10 * 3600) < 5 for s in act.values())
    BOOSTER.add(pr, 'booster_pcomb-b01')
    left = BOOSTER.active(pr)
    assert abs(left['booster_prc-b01'] - 4 * 3600) < 5 and abs(left['booster_prm-b01'] - 4 * 3600) < 5       # 4 hours (forum 154610)
    assert BOOSTER.is_booster('booster_nqr-b01') and BOOSTER.is_booster('booster_bb-01')
    rt(*BOOSTER.update_cmd(pr))
    # Hybrid Alloy amount x2 (PRM-B01), probability x1.5 (PRC-B01)
    w, sent = world(pr)
    n = w.spawn_npc_at(next(iter(world_module.CFG['types'])), 3000, 3000)
    got = []
    w.grant = None
    real_add = pr.add_resource
    pr.add_resource = lambda loot, k: got.append((loot, k)) or real_add(loot, k)
    w.extra_loot(n, {'resource_collectable_hybrid-alloy': {'count': 3, 'probability': 1.0}})
    assert ('resource_collectable_hybrid-alloy', 6) in got, got
    pr.add_resource = real_add
    w.stop()
    # bonus box x2 (bb-01: the same key as Tractor Beam)
    pr2 = new_profile('b2')
    BOOSTER.add(pr2, 'booster_nbx-b01')
    assert BOOSTER.mods(pr2).get('bonus_box') == 1.0 and 'booster_bb-01' in BOOSTER.active(pr2)
    # quest reward x2, except uridium (QR-01)
    BOOSTER.add(pr2, 'booster_nqr-b01')
    g = QUEST.Quests(pr2, lambda s: None)
    given = []
    g.grant = lambda loot, k: given.append((loot, k)) or []
    qid, q = next((i, q) for i, q in QUEST.QUESTS.items() if any(l == 'currency_uridium' for l, _ in q['rewards'])
                  and any(l != 'currency_uridium' for l, _ in q['rewards']))
    g.st['active'][str(qid)] = {}
    g.complete(qid)
    for loot, k in q['rewards']:
        assert (loot, k if loot == 'currency_uridium' else k * 2) in given, (loot, k, given)
    print('boosters: OK')


def resonators():
    """Xeno Resonator (client 1.1.119): config per the client's checks, inventory, slots, Intensify, effects, recycle, Singularity field."""
    import upgrades as UPG
    pr = new_profile('r1')
    m = shop(pr)
    x = RS.Xeno(pr, lambda s: None, rng=random.Random(3))
    x.m = m
    # config: XenoResonatorConfigState.Receive rules (one violation rejects all)
    n, f = RS.config_result()
    rt(n, f)
    assert f['status'] == 1 and sorted(g['type'] for g in f['gems']) == [1, 2]
    need = {1: 3, 5: 3, 7: 3, 10: 3, 11: 3, 6: 3, 2: 4, 3: 4, 8: 4, 9: 5, 4: 6}        # Calculate's value counts
    for g in f['gems']:
        assert sorted(l['level'] for l in g['levels']) == list(range(1, 8))
        assert all(l['damageBasisPoints'] >= 0 and 0 <= l['effectChanceBasisPoints'] <= 10000 and 0 <= l['upgradeSuccessBasisPoints'] <= 10000
                   for l in g['levels'])
        assert len({e['effect'] for e in g['effects']}) == len(g['effects']) and all(e['maxLv'] >= 1 and e['weight'] >= 0 for e in g['effects'])
        assert all(len(e['values']) == need[e['effect']] for e in g['effects'])
    lv = {l['level']: l for l in f['gems'][0]['levels']}
    assert [lv[k]['upgradeSuccessBasisPoints'] for k in range(2, 8)] == [10000, 10000, 9500, 8500, 7500, 6500]
    assert lv[7]['damageBasisPoints'] == 1400 and lv[7]['lootId'] == 'equipment_xenoresonator_ul-strike-resonator'
    E = RS.EFFECTS
    assert RS.effect_value(E['strike'][1], 1) == 14.0 and RS.effect_value(E['strike'][1], 10) == 50.0      # Expansion 14..50%
    assert RS.effect_value(E['strike'][6], 1) == 75.0 and RS.effect_value(E['strike'][6], 10) == 30.0      # Adhesion 75..30%
    assert RS.effect_value(E['aegis'][11], 11) == 50.0 and E['aegis'][11]['max_level'] == 11               # Detachment 30..50%
    # five C-Strike: the ship bonus of a Strike, none on Aegis; inventory snapshot
    cs = [pr.new_item('equipment_xenoresonator_c-strike-resonator') for _ in range(5)]
    ag = pr.new_item('equipment_xenoresonator_c-aegis-resonator')
    st = RS.ensure(pr, cs[0])
    assert st['effect'] == 0 and st['ship'] and 100 <= st['ship_bp'] <= 500 and RS.ensure(pr, ag)['ship'] == 0
    inv = rts(x.handle('XenoResonatorInventoryRequest', {}))
    assert len(inv) == 1 and inv[0][1]['batchCount'] == 1 and len(inv[0][1]['items']) == 6
    it = next(i for i in inv[0][1]['items'] if i['itemid'] == cs[0])
    ext = {e['param0']: e['param1'] for e in it['extAttributes']}
    assert it['level'] == 1 and ext['xenoEffectId'] == '0' and ext['xenoEffectLevel'] == '0' and ext['xenoLocked'] == 'False'
    assert int(ext['xenoShipId']) > 0 and int(ext['xenoShipDamageBasisPoints']) == st['ship_bp']
    # hangar slots: one ATK and one DEF per config; equip and unequip through HangarShipMoveItemsRequest
    cid = pr.ship()['active_config']
    hid = pr.ship()['hangarId']
    move = lambda iid, src, dst: rts(m.move({'items': [iid], 'source': src, 'destination': dst, 'slotSet': 'xeno_resonators', 'index': 0,
                                             'hangarId': hid, 'configId': cid, 'droneId': 0}))
    out = move(cs[4], 'inventory', 'ship')
    eq = next(f for n, f in out if n == 'HangarShipEquipmentCommand')
    slots = next(c for c in eq['shipConfigs'] if str(c['setId']) == str(cid))['xenoResonators']
    assert [(s['slotId'], s['type'], s['itemId'], s['enabled']) for s in slots] == [(1, 1, cs[4], True), (2, 2, 0, True)]
    assert cs[4] in pr.equipped_ids() and RS.active(pr, 'strike')[0] == cs[4]
    # Intensify: an equipped one cannot be a material; with four free ones the main becomes UC, the four are gone
    bad = rts(x.handle('XenoResonatorUpgradeRequest', {'mainItemId': cs[0], 'materialItemIds': cs[1:4] + [cs[4]]}))
    assert bad[0][1]['status'] == RS.INVALID and len([i for i in pr.d['items'].values() if 'c-strike' in i]) == 5
    move(cs[4], 'ship', 'inventory')
    assert cs[4] not in pr.equipped_ids()
    out = rts(x.handle('XenoResonatorUpgradeRequest', {'mainItemId': cs[0], 'materialItemIds': cs[1:]}))
    r = out[0][1]
    assert r['status'] == RS.SUCCESS and r['oldLevel'] == 1 and r['newLevel'] == 2 and sorted(int(i) for i in r['consumedItemIds']) == cs[1:]
    assert pr.d['items'][str(cs[0])] == 'equipment_xenoresonator_uc-strike-resonator' and RS.ensure(pr, cs[0])['ship'] == st['ship']
    assert all(str(i) not in pr.d['items'] for i in cs[1:]) and 'InventoryItemRemovedCommand' in names(out)
    # a failed Intensify (level 7 succeeds 65%): the main stays, the four are consumed
    x.rng = random.Random(5)
    x.rng.random = lambda: 0.99
    leg = [pr.new_item('equipment_xenoresonator_leg-aegis-resonator') for _ in range(5)]
    out = rts(x.handle('XenoResonatorUpgradeRequest', {'mainItemId': leg[0], 'materialItemIds': leg[1:]}))
    assert out[0][1]['status'] == RS.FAILED and pr.d['items'][str(leg[0])] == 'equipment_xenoresonator_leg-aegis-resonator'
    assert all(str(i) not in pr.d['items'] for i in leg[1:])
    # effects only on the max level: Activation Chip -> random attribute, random tier; Calibration +1; the attribute item replaces (a new
    # random tier). FAQ 130532: "values are randomized"
    ul = pr.new_item('equipment_xenoresonator_ul-strike-resonator')
    effect = lambda iid, op, mat='': rts(x.handle('XenoResonatorEffectRequest', {'itemId': iid, 'operation': op, 'materialLootId': mat}))
    assert effect(cs[0], RS.ACTIVATE)[0][1]['status'] == RS.E_NOT_MAX
    assert effect(ul, RS.ACTIVATE)[0][1]['status'] == RS.E_MATERIALS                    # no chip
    pr.add_resource('resource_resonance-activation-chip', 1)
    pr.add_resource('resource_resonance-calibration-chip', 2)
    pr.add_resource('resource_attack-aftershock', 1)
    x.rng.randrange = lambda a, b: 1
    out = effect(ul, RS.ACTIVATE)
    e1 = dict(RS.state(pr, ul))
    assert out[0][1]['status'] == RS.E_OK and e1['effect'] in E['strike'] and e1['tier'] == 1
    assert not pr.resource('resource_resonance-activation-chip') and effect(ul, RS.ACTIVATE)[0][1]['status'] == RS.E_EXISTS
    effect(ul, RS.CALIBRATE)
    assert RS.state(pr, ul)['tier'] == 2 and pr.resource('resource_resonance-calibration-chip') == 1
    assert effect(ul, RS.SELECT, 'resource_defensive-detachment')[0][1]['status'] == RS.E_INVALID_EFFECT     # an Aegis attribute on a Strike
    x.rng.randrange = lambda a, b: 2
    out = effect(ul, RS.SELECT, 'resource_attack-aftershock')
    assert out[0][1]['status'] == RS.E_OK and RS.state(pr, ul) == dict(e1, effect=4, tier=2)
    ext = {e['param0']: e['param1'] for e in m.hangar_item(ul, pr.d['items'][str(ul)], 1)['extAttributes']}
    assert ext['xenoEffectId'] == '4' and ext['xenoEffectLevel'] == '2'
    x.rng = random.Random(1)
    for op, chip in ((RS.ACTIVATE, 'resource_resonance-activation-chip'), (RS.SELECT, 'resource_defensive-detachment')):
        tiers = set()
        for _ in range(200):
            i = pr.new_item('equipment_xenoresonator_ul-aegis-resonator')
            pr.add_resource(chip, 1)
            effect(i, op, chip)
            st = RS.state(pr, i)
            assert 1 <= st['tier'] <= E['aegis'][st['effect']]['max_level']
            tiers.add(st['tier'])
            pr.d['items'].pop(str(i))
        assert tiers >= set(range(1, 11)) and (op != RS.SELECT or tiers == set(range(1, 12))), tiers       # Detachment has 11 tiers
    # the Singularity field with the fitted UL-Strike (Aftershock tier 2 = 12%; level +14%)
    move(ul, 'inventory', 'ship')
    a = RS.strike_mods(pr)
    assert a['damage'] == 14.0 and a['aftershock'] == 12.0
    w, sent = world(pr)
    now = time.time()
    z = w.particle.resonate({'x': 0, 'y': 0, 'end_time': now + PC.DR['duration_sec'], 'next': now, 'damage': 1000.0, 'target': 0, 'vm': 0,
                              'area': PC.DR['area']}, now)
    dur = PC.DR['duration_sec']
    mult = (1 + (14.0 + a.get('ship', 0)) / 100.0) * 1.12
    total = z['damage'] * dur + z['aftershock_dmg']
    assert abs(total - 1000.0 * dur * mult) < 1e-3, total
    assert abs(z['aftershock_dmg'] / total - 0.25) < 1e-6 and abs(z['aftershock_area'] - PC.DR['area'] * 1.5) < 1e-6
    w.stop()
    # recycle: DisassemblyRequest with the client's table (UC -> 10 fragments); the next snapshot has no item
    u = UPG.Upgrade(pr, lambda s: None)
    u.m = m
    out = rts(u.handle('DisassemblyRequest', {'recipeLootId': 'disassemble_disassemble-xenoresonator', 'itemId': cs[0]}))
    assert str(cs[0]) not in pr.d['items'] and pr.resource('resource_xeno-tech-fragments') == 10 and RS.state(pr, cs[0]) is None
    snap = [f for n, f in out if n == 'XenoResonatorInventoryResult']
    assert snap and all(i['itemid'] != cs[0] for i in snap[0]['items'])
    # Synthesis: the Resonator tab of the client (group xeno_resonator, ATK/DEF lists of resonators)
    sy = SY.Synthesis(pr, lambda s: None)
    sy.m = m
    n, f = sy.list_cmd()
    rt(n, f)
    grp = next(g for g in f['groups'] if g['group'] == 'xeno_resonator')
    assert [t['moduleListGroupType'] for t in grp['moduleList']] == ['Synthesis_xeno_resonator_atk', 'Synthesis_xeno_resonator_def']
    assert RS.kind_of(grp['moduleList'][0]['modules'][0]['lootId']) == 'strike'
    assert RS.kind_of(grp['moduleList'][1]['modules'][0]['lootId']) == 'aegis'
    # the old pre-release record (attribute list) becomes the new one
    old = pr.new_item('equipment_xenoresonator_ep-strike-resonator')
    pr.d.setdefault(RS.STATE, {})[str(old)] = {'attribute': [['expansion', 7.0]]}
    assert RS.ensure(pr, old)['effect'] == 0 and 'attribute' not in RS.state(pr, old)
    print('resonators: OK')


def extra_recipes():
    pr = new_profile('t1')
    m = shop(pr)
    sy = SY.Synthesis(pr, lambda s: None)
    sy.m = m
    n, f = sy.list_cmd()
    rt(n, f)
    grp = next(g for g in f['groups'] if g['group'] == 'title_assembly')
    mods = grp['moduleList'][0]['modules']
    assert len(mods) == 22 and {(x['lootId'], x['star']) for x in mods} == set(SY.EXTRA)
    ep = [x for x in mods if x['lootId'] == 'currency_experience']
    assert sorted(x['star'] for x in ep) == [0, 1]                                   # the same output: separated by a star
    # sourced recipe: Hybrid Alloy x10
    for loot, k in SY.EXTRA[('resource_collectable_hybrid-alloy', 0)]['inputs'].items():
        pr.add_resource(loot, k)
    out = rts(sy.synth({'synthesisId': 'resource_collectable_hybrid-alloy|0|0', 'itemIds': []}))
    assert pr.d['other_items'].get('resource_collectable_hybrid-alloy') == 10 and pr.d['other_items'].get('resource_collectable_mucosum', 0) == 0
    # item recipe: AA-1 -> 5,000,000 EP (the selected slot)
    iid = pr.new_item('equipment_weapon_laser_aa-1')
    ep0 = pr.d['pilot'].get('experiencePoints', pr.d['pilot'].get('ep', 0))
    inv = sy.inventory_cmds()[-1][1]['equipmentInventoryItems']
    assert any(x['itemid'] == iid for x in inv)
    out = rts(sy.synth({'synthesisId': 'currency_experience|0|0', 'itemIds': [iid]}))
    assert str(iid) not in pr.d['items'] and 'InventoryItemRemovedCommand' in names(out)
    assert any('EP|5000000' in json.dumps(f) for n, f in out), out
    assert 'Synthesis_error' in json.dumps(sy.synth({'synthesisId': 'currency_experience|0|0', 'itemIds': []}))   # AA-1 is gone
    # once: design
    r = SY.EXTRA[('ship_orcus_design_orcus-amor', 0)]
    for loot, k in r['inputs'].items():
        pr.add_resource(loot, 2 * k)
    rts(sy.synth({'synthesisId': 'ship_orcus_design_orcus-amor|0|0', 'itemIds': []}))
    assert pr.d[SY.EXTRA_COUNT][r['recipe']] == 1
    assert 'Synthesis_error' in json.dumps(sy.synth({'synthesisId': 'ship_orcus_design_orcus-amor|0|0', 'itemIds': []}))
    assert pr.d['other_items']['resource_collectable_charopos-shard'] == r['inputs']['resource_collectable_charopos-shard']
    print('extra recipes (Assembly tab): OK')


def inventory_filter():
    import inventory as INV
    item = lambda l: ('InventoryItemUpdatedCommand', {'item': {'lootId': l, 'amount': 1, 'itemId': 5}})
    msgs = [item('currency_uridium'), item('resource_ore_seprom'), item('resource_gold-pass'), item('resource_collectable_mucosum'),
            item('equipment_weapon_laser_lf-4'), item('equipment_extra_cpu_pa-x'), ('LegacyModule', {'message': 'x'})]
    kept = [f['item']['lootId'] if n == 'InventoryItemUpdatedCommand' else n for n, f in INV.client_filter(msgs)]
    assert kept == ['currency_uridium', 'resource_collectable_mucosum', 'equipment_weapon_laser_lf-4', 'equipment_extra_cpu_pa-x',
                    'LegacyModule'], kept
    print('inventory filter: OK')


def shop_test():
    pr = new_profile('m1')
    m = shop(pr)
    for loot in ('booster_bb-01', 'booster_qr-01', 'booster_prm-b01', 'resource_attack-expansion'):
        it = m.catalog.get(loot)
        assert it and it['currency'] == 'real' and it['cost'].endswith('U.'), loot
    it = m.catalog.get(EMOTE)                                         # market balance: emotes are cosmetic consumables, for credits
    assert it and it['currency'] == 'virtual' and it['cost'].endswith('C.') and m.price(EMOTE)[0] == 'credits'
    u0 = pr.d['pilot']['uridium']
    c0 = pr.d['pilot']['credits']
    out = rts(m.buy(EMOTE, 20, 'ammunition'))
    assert pr.ammo(EMOTE) == 20 and pr.d['pilot']['credits'] == c0 - 20 * m.price(EMOTE)[1] and pr.d['pilot']['uridium'] == u0
    out = rts(m.buy('booster_qr-01', 1, 'booster'))
    assert 'booster_qr-01' in BOOSTER.active(pr)
    out = rts(m.buy('resource_attack-expansion', 3, 'extras'))
    assert pr.d['other_items'].get('resource_attack-expansion') == 3
    u0 = pr.d['pilot']['uridium'] = 50000                  # Calibration Chip (FAQ 130532: payment): 5,000 uridium, editable in the World Editor
    m.buy('resource_resonance-calibration-chip', 2, 'extras')
    assert m.price('resource_resonance-calibration-chip') == ('uridium', 5000.0)
    assert pr.resource('resource_resonance-calibration-chip') == 2 and u0 - pr.d['pilot']['uridium'] == 9500       # Premium pays 5% less
    # UL-Indra ship cannon: 4 LEG-Indra + Energy-Indra-<ship> + 10,000 U
    r = SY.RECIPES[('equipment_weapon_cannon_ul-indra-hyperion', 0)]
    assert r['count'] == 4 and r['charge'] == {'currency_uridium': 10000, 'resource_collectable_energy-indra-hyperion': 1}
    print('shop: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    phrases()
    boosters()
    resonators()
    extra_recipes()
    inventory_filter()
    shop_test()
    print("OK: emotes, boosters, Xeno Resonator, extra recipes, shop")
    sys.stdout.flush()
    os._exit(0)
