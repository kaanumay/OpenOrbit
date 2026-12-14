"""Wiki scan CRAFTING flow test (belgeler/wiki/tam/_uygulama/URETIM.json; no client):
- Skylab (URETIM-1): wiki typos fixed (16 cells + 3 storage cells), the cost sequences increase, the storage ratios hold;
- Restabilize (URETIM-4): replacement limit 5 for cannon and breaker, cost 2-12, 10-250 OptiGrad Chip on recycling (UL included),
  extra rights in old saves are dropped; Synthesis (URETIM-6): drive and lens recipes 5 parts + 1,000 U;
- Dispatch return (URETIM-2): the form in the record (fixed Solidus x2 + EXP 10,000, 4 different random items, no Solidus in Ammunition),
  tier and Dispatch Day multiplier; Chaos Fragment in Chaos Omen / Protegit (URETIM-12, ETKINLIKLER-27: R-01..R-06 ranges, gate
  dispatch); activeEvent 2 = Sunday GG Double Rewards (URETIM-14);
- Clan (ILERLEME-15, ILERLEME-16): after leaving no founding/joining a new clan for 48 hours, 48 hours between two clan name/tag changes, 10% deduction
  on a treasury payout (the pending amount for an offline member is deducted too).
The real profile is not used.

Usage: python -I test_wiki_crafting.py
"""
import datetime, json, os, random, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_wiki_crafting_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL.configure(['x'])          # events by date (Chaos Omen, Dispatch Day, Sunday GG)
import dispatch as DSP        # noqa: E402
import particle as PC         # noqa: E402
import synthesis as SY        # noqa: E402
import clan as KL             # noqa: E402
import galaxy_gates as GT             # noqa: E402
import shop as SHP           # noqa: E402
from player_profile import Profile     # noqa: E402

CHIP = 'resource_collectable_optigrad-chip'
FRAG = 'resource_collectable_chaos-fragment'
SOL = 'resource_collectable_solidus'
EXP = 'currency_experience'


def ts(*a):
    return datetime.datetime(*a).timestamp()


def new_profile(name, user=None):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
    if user:
        pr.d['pilot']['userName'] = user
    pr.d['ores'] = []
    pr.sync_cargo()
    return pr


def data(name):
    return json.load(open(os.path.join(SERVER, 'data', name), encoding='utf8'))


# ------------------------------------------------------------------ Skylab (URETIM-1)
def skylab():
    S = data('skylab.json')
    M, L = S['costs'], S['levels']
    cell = lambda g, lv: M[g][lv - 1]
    assert cell('prometidDuraniumRefinery', 8) == {'duration_sec': 72480, 'uridium': 10091, 'credits': 110998, 'source': 108612}
    assert cell('promeriumRefinery', 8) == {'duration_sec': 130980, 'uridium': 16818, 'credits': 184997, 'source': 181019}
    assert cell('promeriumRefinery', 9)['uridium'] == 19486
    assert cell('xenoModule', 20)['credits'] == 348933
    assert [cell(g, 10)['duration_sec'] for g in ('basicSolarStorage', 'collectors', 'xenoModule')] == [57060] * 3
    assert cell('basicSolarStorage', 12)['uridium'] == 13959 and cell('collectors', 9)['uridium'] == 7794
    assert cell('collectors', 5)['source'] == 13975 and cell('collectors', 4)['uridium'] == 2828
    assert (cell('collectors', 18)['credits'], cell('collectors', 18)['source']) == (203917, 1237154)
    assert cell('sepromRefinery', 7)['uridium'] == 28465 and cell('sepromRefinery', 14)['uridium'] == 67702
    assert cell('prometidDuraniumRefinery', 19)['source'] == 2242327 and cell('prometidDuraniumRefinery', 20)['source'] == 2683282
    # in the corrected tables no column decreases as the level advances
    for g, rows in M.items():
        for col in ('duration_sec', 'uridium', 'credits', 'source'):
            v = [r[col] for r in rows]
            assert all(a < b for a, b in zip(v, v[1:])), (g, col, v)
    # storage: Prometid/Duranium storage = raw storage / 20, Promerium storage = raw storage / 200 (within half a unit); close to 48 hours of production
    for i, lv in enumerate(L):
        d, u = lv['storage'], lv['production']
        assert abs(d['prometid_duranium'] - d['raw'] / 20) <= 0.5 and abs(d['promerium'] - d['raw'] / 200) <= 0.5, i + 1
        assert abs(d['raw'] - 48 * u['raw']) <= 48, i + 1
    assert (L[3]['storage']['prometid_duranium'], L[7]['storage']['prometid_duranium'], L[17]['storage']['promerium']) == (59736, 200928, 83054)
    print('Skylab: typos fixed, sequences increase, storage ratios hold: ok')


# ------------------------------------------------------------------ Restabilize and Synthesis (URETIM-4, URETIM-6)
def restabilize():
    Y = PC.D['renewal']
    assert Y['right'] == [5] * 7 and Y['charge'] == [2, 4, 6, 8, 9, 10, 12] and Y['chip'] == [10, 40, 80, 120, 150, 200, 250]
    assert Y['refund'] == 0.8 and Y['chip_item'] == CHIP
    pr = new_profile('restab')
    tiers = ['c', 'uc', 'r', 'ep', 'ma', 'leg', 'ul']
    for t, loot in enumerate('equipment_weapon_cannon_%s-helios' % x for x in tiers[:6]):
        assert PC.tier(loot) == t and PC.rerolls(loot) == 5
        m = PC.module_msg(pr, PC.create(pr, loot))
        assert (m['rerollsMax'], m['rerollsLeft'], m['rerollCost'], m['recycleReturns']) == (5, 5, Y['charge'][t], Y['chip'][t])
    ul = PC.create(pr, 'equipment_weapon_cannon_ul-nidhogg-venom')
    m = PC.module_msg(pr, ul)
    assert (m['rerollsMax'], m['rerollCost'], m['recycleReturns']) == (5, 12, 250)
    # breaker: 6 qualities, the first 6 values
    mr = sorted((v['order'], k) for k, v in PC.SHIELDS.items())
    seen = {}
    for order, loot in mr:
        seen.setdefault(order, loot)
    assert sorted(seen) == list(range(6))
    for order, loot in seen.items():
        m = PC.module_msg(pr, PC.create(pr, loot))
        assert (m['rerollsMax'], m['rerollCost'], m['recycleReturns']) == (5, Y['charge'][order], Y['chip'][order]), loot
    # the UL cannon is recycled: 250 chips
    assert PC.recycle(pr, ul) == {CHIP: 250} and str(ul) not in pr.d['items']
    # the 8 rights left in the old save (UL's old limit) drop to the new limit
    old = PC.create(pr, 'equipment_weapon_cannon_ul-helios-cyborg')
    PC.state(pr, old)['right'] = 8
    assert PC.module_msg(pr, old)['rerollsLeft'] == 5 and PC.state(pr, old)['right'] == 5
    # Synthesis: drive and lens 5 parts + 1,000 U; the cannon recipes did not change
    for input_, target in (('equipment_weapon_drive_igd-l01', 'equipment_weapon_drive_igd-l02'),
                         ('equipment_weapon_drive_igd-l02', 'equipment_weapon_drive_igd-p'),
                         ('equipment_lens_gl-chron', 'equipment_lens_gl-omega')):
        r = SY.RECIPES[(target, 0)]
        assert r['input'] == input_ and r['count'] == 5 and r['charge'] == {'currency_uridium': 1000}, target
    assert SY.RECIPES[('equipment_weapon_cannon_ep-helios', 0)]['charge'] == {'currency_uridium': 1000}
    assert SY.RECIPES[('equipment_weapon_cannon_leg-helios', 0)]['charge'] == {'currency_uridium': 5000}
    print('Restabilize: limit 5, cost 2-12, recycling 10-250 (UL included); Synthesis: drive/lens 1,000 U: ok')


# ------------------------------------------------------------------ Dispatch (URETIM-2, -12, -14, ETKINLIKLER-27)
def dispatch_rewards():
    rid = lambda code: next(i for i, r in DSP.R.items() if r['code'] == code)
    tue = ts(2026, 10, 27, 12)                    # Tuesday: no Dispatch Day, Sunday GG or Chaos Omen
    mon = ts(2026, 10, 26, 12)                    # Monday: Dispatch Day (x1.5)
    random.seed(7)
    seen = set()
    for _ in range(300):
        out = DSP.Dispatch.rewards(None, rid('R-01'), tue)
        assert len(out) == 6 and out[SOL] == 2 and out[EXP] == 10000 and FRAG not in out    # record: Solidus x2, EXP 10,000, 4 items
        assert list(out)[:2] == [SOL, EXP]
        for l, n in out.items():
            if l not in (SOL, EXP):
                assert l in DSP.D['rewards']['R-01'] and n == (1 if l in DSP.D['single'] else DSP.D['base_count'][l]), (l, n)
                seen.add(l)
    t = DSP.D['base_count']
    assert (t['resource_collectable_scrapium'], t['resource_collectable_mucosum'], t['resource_collectable_tetrathrin'],
            t['resource_collectable_bifenon'], t['resource_collectable_polychromium']) == (2, 8, 1, 4, 6)
    assert all(t['resource_collectable_%s-alloy' % a] == 1 for a in ('hydra', 'neptune', 'triskelion', 'ouroboros'))
    assert {'resource_collectable_mucosum', 'resource_collectable_triskelion-alloy'} <= seen
    # there is no Solidus in the Ammunition series' pool: only EXP + 4 items
    for _ in range(50):
        out = DSP.Dispatch.rewards(None, rid('A-01'), tue)
        assert len(out) == 5 and SOL not in out and out[EXP] == 10000 and out['ammunition_laser_lcb-10'] == 700      # A-01: LCB-10 + PLT-2026 on every return
    # tier table (forum 160334: R-05 100 Solidus, TP 100,000; R-06 adaptation 150) and Dispatch Day x1.5
    out = DSP.Dispatch.rewards(None, rid('R-06'), tue)
    assert (out[SOL], out[EXP]) == (150, 100000)
    out = DSP.Dispatch.rewards(None, rid('R-05'), tue)
    assert (out[SOL], out[EXP]) == (100, 100000)
    out = DSP.Dispatch.rewards(None, rid('R-01'), mon)
    assert (out[SOL], out[EXP]) == (3, 15000)
    # the possible reward list: fixed items 100 percent
    pr = new_profile('dsp_package')
    pkg = DSP.Dispatch(pr, None, lambda s: None).reward_package({'dispatchId': int(rid('R-01'))})[0][1]['rewards']
    assert [(x['lootId'], x['amount'], x['chance']) for x in pkg[:2]] == [(SOL, 2, 100), (EXP, 10000, 100)]
    assert sum(1 for x in pkg if x['lootId'] == SOL) == 1 and all(0 < x['chance'] <= 100 for x in pkg)
    print('Dispatch return: fixed Solidus/EXP, 4 random items, tier and Dispatch Day multiplier: ok')


def dispatch_event():
    rid = lambda code: next(i for i, r in DSP.R.items() if r['code'] == code)
    ranges = {'R-01': (5, 10), 'R-02': (10, 20), 'R-03': (15, 25), 'R-04': (20, 30), 'R-05': (35, 50), 'R-06': (65, 80)}
    omen, prote, plain = ts(2026, 5, 12, 12), ts(2026, 5, 27, 12), ts(2026, 10, 27, 12)
    assert CAL.is_active('chaos_omen', omen) and CAL.is_active('protegit', prote) and not CAL.is_active('chaos_omen', plain)
    random.seed(11)
    for code, (lo, hi) in ranges.items():
        for now in (omen, prote):
            vals = {DSP.Dispatch.rewards(None, rid(code), now)[FRAG] for _ in range(400)}
            assert min(vals) == lo and max(vals) == hi, (code, now, min(vals), max(vals))
        assert FRAG not in DSP.Dispatch.rewards(None, rid(code), plain)
    assert FRAG not in DSP.Dispatch.rewards(None, rid('A-01'), omen) and FRAG not in DSP.Dispatch.rewards(None, rid('B-03'), omen)
    # the event reward is not affected by the Dispatch Day multiplier (a Monday of Chaos Omen)
    mon_omen = ts(2026, 5, 11, 12)
    assert DSP.dispatch_day(mon_omen) and 5 <= DSP.Dispatch.rewards(None, rid('R-01'), mon_omen)[FRAG] <= 10
    # gate dispatch: Chaos Fragment in the loot message and the inventory
    pr = new_profile('dsp_gate')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    m.gates = GT.Gates(pr, lambda s: None)
    m.gates.m = m
    d = DSP.Dispatch(pr, m.gates, lambda s: None)
    d.m = m
    m.gates.gate('alpha')['parts'] = list(range(GT.GATES['alpha']['part']))
    for now, want in ((omen, True), (plain, False)):
        d.st['gates'] = {'alpha': now - 10}
        before = pr.resource(FRAG)
        msgs = d.collect_gate({'gateId': 1}, now=now)
        loots = next(f for n, f in msgs if n == 'DispatchLootMessageCommand')['loots']
        frag = [x['amount'] for x in loots if x['lootId'] == FRAG]
        assert bool(frag) == want and msgs[-1][0] == 'DispatchGetGateListCommand'
        if want:
            assert 5 <= frag[0] <= 10 and pr.resource(FRAG) == before + frag[0]
            assert [x['lootId'] for x in loots[:3]] == ['currency_experience', 'currency_honour', 'currency_uridium']
        else:
            assert pr.resource(FRAG) == before
    print('Dispatch event reward: R-01..R-06 ranges in Chaos Omen and Protegit, gate dispatch: ok')


def dispatch_active_event():
    pr = new_profile('dsp_event')
    d = DSP.Dispatch(pr, None, lambda s: None)
    sun, mon, tue = ts(2026, 10, 25, 12), ts(2026, 10, 26, 12), ts(2026, 10, 27, 12)
    assert DSP.gate_day(sun) and not DSP.gate_day(tue)
    assert [d.event(t)[1]['activeEvent'] for t in (tue, mon, sun)] == [DSP.EVENT_NONE, DSP.DISPATCH_DAY, DSP.GALAXY_GATE_DAY] == [0, 1, 2]
    assert d.retriever_list(DSP.AVAILABLE, now=sun)[1] == ('DispatchActiveEventCommand', {'activeEvent': 2})
    print('DispatchActiveEventCommand: 0 none, 1 Dispatch Day, 2 Sunday GG Double Rewards: ok')


# ------------------------------------------------------------------ Clan (ILERLEME-15, ILERLEME-16)
def clan():
    KL.CLANS.clear()
    lead, mem = new_profile('clan_leader', 'Lider'), new_profile('clan_member', 'Uye')
    mem.d['pilot']['userId'] = lead.user_id + 1
    L = KL.Clan(lead, lambda s: None)
    key = lambda e: e['enumBaseKey']
    ok = lambda r, cmd: next(f for n, f in r if n == cmd)
    r = L.handle('FoundClanRequest', dict(clanTag='ABC', clanDescription='', clanName='Deneme'))
    cid = ok(r, 'FoundClanCommand')['clanId']
    assert ok(r, 'FoundClanCommand')['success'] and KL.CLANS[cid]['leader'] == 'lider'
    # joining: application -> accept
    M = KL.Clan(mem, lambda s: None)
    assert ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')['success']
    aid = KL.CLANS[cid]['applications'][0]['id']
    assert ok(L.handle('ApplyAcceptRequest', dict(applyId=aid)), 'ApplyAcceptCommand')['success']
    M = KL.Clan(mem, lambda s: None)               # at the next login the membership copy comes
    assert M.k is not None and 'uye' in KL.CLANS[cid]['members']

    # ILERLEME-16: 10% is deleted on a treasury payout (the pending amount for an offline member is deducted too)
    assert KL.PAYOUT_FEE == 10
    KL.CLANS[cid]['treasury'] = 5000
    c0 = lead.d['pilot']['credits']
    assert ok(L.handle('PayoutClanRequest', dict(reason='', amount=2000, payoutUserId=0)), 'PayoutClanCommand')['success']
    assert lead.d['pilot']['credits'] == c0 + 1800 and KL.CLANS[cid]['treasury'] == 3000
    uid = KL.CLANS[cid]['members']['uye']['uid']
    assert ok(L.handle('PayoutClanRequest', dict(reason='', amount=1000, payoutUserId=uid)), 'PayoutClanCommand')['success']
    assert KL.CLANS[cid]['members']['uye']['pending'] == 900 and KL.CLANS[cid]['treasury'] == 2000
    m0 = mem.d['pilot']['credits']
    KL.bind(mem, lambda s: None)
    assert mem.d['pilot']['credits'] == m0 + 900

    # ILERLEME-15: 48 hours between two clan name/tag changes (founding does not count)
    edit = lambda tag: ok(L.handle('EditClanInfoRequest', dict(clanTag=tag, clanName='Deneme', clanTS='', recruitingStatus=1,
                                                               recuritingInfo=0, newFraction=0, clanHp=0)), 'EditClanInfoCommand')
    assert edit('XYZ')['success'] and KL.CLANS[cid]['tag'] == 'XYZ'
    r = edit('QQQ')
    assert not r['success'] and key(r['errorMsg']) == SHP.BASEKEY['err_clannameChange2Days'] and KL.CLANS[cid]['tag'] == 'XYZ'
    assert edit('XYZ')['success']                                       # no block if the name and tag stay the same (other fields)
    KL.CLANS[cid]['name_changed_at'] -= KL.COOLDOWN_SEC + 1
    assert edit('QQQ')['success'] and KL.CLANS[cid]['tag'] == 'QQQ'

    # ILERLEME-15: after leaving no new clan can be founded and no clan joined for 48 hours
    assert KL.COOLDOWN_SEC == 48 * 3600
    assert ok(M.handle('LeaveClanRequest', {}), 'LeaveClanCommand')['success'] and M.k is None
    found = lambda: ok(M.handle('FoundClanRequest', dict(clanTag='UYE', clanDescription='', clanName='Uye Klani')), 'FoundClanCommand')
    r = found()
    assert not r['success'] and key(r['errorMsg']) == SHP.BASEKEY['clan_user_2dayblock']
    r = ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    assert not r['success'] and key(r['errorMsg']) == SHP.BASEKEY['clan_user_2dayblock'] and not KL.CLANS[cid]['applications']
    mem.d['clan_left_at'] -= KL.COOLDOWN_SEC - 60                        # 1 minute before 48 hours
    assert not found()['success']
    mem.d['clan_left_at'] -= 120                                       # 48 hours are up
    assert found()['success']
    assert ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')['errorMsg'] is not None
    KL.CLANS.clear()
    print('Clan: 48-hour rules (leaving, name/tag) and the 10% deduction on a treasury payout: ok')


def main():
    skylab()
    restabilize()
    dispatch_rewards()
    dispatch_event()
    dispatch_active_event()
    clan()
    print('ALL OK')


if __name__ == '__main__':
    main()
