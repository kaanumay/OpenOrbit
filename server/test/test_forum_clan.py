"""Findings from the official Turkish forum (board-tr FAQ): clan rules (members, tax, application fee, treasury payment, war, points, company
hierarchy), CBS (a departing member's modules, dissolution, emergency repair, deflector), auction refund, mail and notes, the Skylab Xeno limit.
Findings: belgeler/forum_tr/karsilastirma/ILERLEME.md, ARAYUZ.md; result belgeler/forum_tr/_uygulama/KLAN_I.json.

Usage: python -I test_forum_clan.py
"""
import os, sys, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wiki_crafting as W      # noqa: E402  (new_profile: plenty of credits)
import clan as KL                 # noqa: E402
import ranks as RT                # noqa: E402
import shop as SHP               # noqa: E402
import cbs as CBS                 # noqa: E402
import auction as MZ             # noqa: E402
import mail as PS                # noqa: E402
import skylab as SKY              # noqa: E402

ok = lambda r, cmd: next(f for n, f in r if n == cmd)
key = lambda e: e['enumBaseKey']


def rate():
    KL.CLANS.clear()
    lead, mem = W.new_profile('fk_leader', 'Lider'), W.new_profile('fk_member', 'Uye')
    mem.d['pilot']['userId'] = lead.user_id + 1
    L = KL.Clan(lead, lambda s: None)
    cid = ok(L.handle('FoundClanRequest', dict(clanTag='FKL', clanDescription='', clanName='Forum Klani')), 'FoundClanCommand')['clanId']
    return lead, mem, L, cid


def application():
    """Application 1,500 credits: not returned on acceptance, refunded on rejection and withdrawal; a clan is full at 50 members; tax at most 5%."""
    lead, mem, L, cid = rate()
    M = KL.Clan(mem, lambda s: None)
    c0 = mem.d['pilot']['credits']
    r = ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    assert r['success'] and r['credits'] == KL.APPLICATION_FEE == 1500 and mem.d['pilot']['credits'] == c0 - 1500
    aid = KL.CLANS[cid]['applications'][0]['id']
    assert ok(L.handle('ApplyDeclineRequest', dict(applyId=aid)), 'ApplyDeclineCommand')['success']
    KL.bind(mem, lambda s: None)                                   # rejected while offline: refund at login
    assert mem.d['pilot']['credits'] == c0 and not mem.d['clan_application_fees']
    ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    aid = KL.CLANS[cid]['applications'][0]['id']
    ok(M.handle('DeleteClanApplyRequest', dict(applyId=aid)), 'DeleteClanApplyCommand')          # withdrawal: refunded at once
    assert mem.d['pilot']['credits'] == c0
    ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    aid = KL.CLANS[cid]['applications'][0]['id']
    assert ok(L.handle('ApplyAcceptRequest', dict(applyId=aid)), 'ApplyAcceptCommand')['success']
    KL.bind(mem, lambda s: None)
    assert mem.d['pilot']['credits'] == c0 - 1500                  # accepted: not returned
    # 50-member limit
    k = KL.CLANS[cid]
    for i in range(KL.MAX_MEMBERS - len(k['members'])):
        k['members']['dolgu%d' % i] = {'name': 'Dolgu%d' % i, 'uid': 9000 + i}
    third = W.new_profile('fk_third', 'Ucuncu')
    third.d['pilot']['userId'] = lead.user_id + 2
    r = ok(KL.Clan(third, lambda s: None).handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    assert not r['success'] and key(r['errorMsg']) == SHP.BASEKEY['err_clan_full']
    # tax 0-5%
    tax = lambda t: ok(L.handle('ChangeClanTaxRequest', dict(tax=t)), 'ChangeClanTaxCommand')
    assert not tax(6)['success'] and tax(5)['success'] and k['tax'] == 5
    # tax on all earnings (player report 2026-11-02: it was deducted only from alien rewards); refunds/payments are tax-free; "income/day" today's
    t0, c0 = k['treasury'], lead.d['pilot']['credits']
    for reason in ('collect_bonusbox', 'sellOre_prometium', 'quest_won', 'clan_hl_auszahlungen', 'auction_bookMoneyBack'):
        lead.gain(credits=1000, reason=reason)
    assert k['treasury'] - t0 == 150 and lead.d['pilot']['credits'] - c0 == 5000 - 150, (k['treasury'] - t0, lead.d['pilot']['credits'] - c0)
    assert L.tax_cmd()['income'] == 150
    k['income_day'] = '2000-01-01'
    assert L.tax_cmd()['income'] == 0
    KL.CLANS.clear()
    print('Application fee 1,500 (refunded on rejection/withdrawal, not on acceptance), 50-member limit, tax 5%: OK')


def vault_and_war():
    """Treasury-to-member weekly limit 5 M + 10 M/week (at most 250 M); a war declaration 500,000, at most 20, ends after 10 days."""
    lead, mem, L, cid = rate()
    M = KL.Clan(mem, lambda s: None)
    ok(M.handle('ApplyClanRequest', dict(clanId=cid, message='')), 'ApplyClanCommand')
    ok(L.handle('ApplyAcceptRequest', dict(applyId=KL.CLANS[cid]['applications'][0]['id'])), 'ApplyAcceptCommand')
    KL.Clan(mem, lambda s: None)                                   # the member record at login with live counts (uid)
    k = KL.CLANS[cid]
    u = k['members']['uye']
    k['treasury'] = 10 ** 9
    pay = lambda n: ok(L.handle('PayoutClanRequest', dict(reason='', amount=n, payoutUserId=u['uid'])), 'PayoutClanCommand')
    r = pay(6000000)
    assert not r['success'] and key(r['errorMsg']) == SHP.BASEKEY['clan_message_error_payout_userMax_reached']
    assert pay(5000000)['success'] and not pay(1)['success'] and KL.payout_limit(u) == 0
    u['joined'] = KL.stamp(time.time() - 15 * 86400)                 # week 3: 25 M, 5 M paid this week
    assert KL.payout_limit(u) == 20000000 and L.member_cmd(u)['maxPayout'] == 20000000
    u['joined'] = KL.stamp(time.time() - 400 * 86400)
    assert KL.payout_limit(u) == 250000000 - 5000000
    # war
    other = W.new_profile('fk_enemy', 'Dusman')
    other.d['pilot']['userId'] = lead.user_id + 5
    D = KL.Clan(other, lambda s: None)
    cid2 = ok(D.handle('FoundClanRequest', dict(clanTag='DSM', clanDescription='', clanName='Dusman Klan')), 'FoundClanCommand')['clanId']
    war = lambda: ok(L.handle('ClanNewDiplomacyRequest', dict(diploClanID=cid2, diploForm=3, diploId=0, status='', desc='',
                                                             clanId=cid)), 'ClanNewDiplomacyCommand')
    k['treasury'] = 100
    r = war()
    # the cost comes from the clan treasury: the message "your clan does not have enough credits" + in the treasury / required (player report 2026-10-30)
    args = {a['key']: a['value'] for a in r['errorMsg']['argsList']}
    assert not r['success'] and r['errorMsg']['type'] == 1 and r['errorMsg']['stringBasekey'] == 'XXX (100 / 500,000 Credits)'
    assert args == {SHP.ARG_KEYS['XXX']: SHP.res('err_clan_no_money')}, args
    k['treasury'] = 600000
    assert war()['success'] and k['treasury'] == 100000 and KL.clan_relation(cid, cid2) == 3
    d = k['diplomacy'][0]
    assert L.diplo_cmd(d)['daysLeft'] == 10
    d['end_time'] = KL.CLANS[cid2]['diplomacy'][0]['end_time'] = time.time() - 1
    assert KL.clan_relation(cid, cid2) == 0 and KL.clan_relation(cid2, cid) == 0
    assert [c['id'] for c in KL.clear_wars()] == [cid, cid2] and not k['diplomacy']
    assert KL.MAX_WARS == 20 and KL.WAR_DAYS == 10
    # "End war" (ClanDeleteDiploRequest on the war row) ends it for both clans with the news; it used to answer "You're already at war
    # with this clan." (player report 2026-11-02)
    k['treasury'] = 600000
    assert war()['success'] and KL.clan_relation(cid, cid2) == 3
    did = k['diplomacy'][0]['id']
    # official forum FAQ 127471: "End war" sends an End war request (type 0) the other clan accepts (SW3)
    r = ok(L.handle('ClanDeleteDiploRequest', dict(diploId=did)), 'ClanDeleteDiploCommand')
    assert not r['success'] and KL.clan_relation(cid, cid2) == 3
    req = next(x for x in KL.CLANS[cid2]['diplomacy_requests'] if x['type'] == 0 and x['from_clan'] == cid)
    r = ok(D.handle('ClanEditDiploOfferRequest', dict(diploId=req['id'], status='allow')), 'ClanEditDiploOfferCommand')
    assert r['success'] and KL.clan_relation(cid, cid2) == 0 and KL.clan_relation(cid2, cid) == 0
    assert not k['diplomacy'] and not KL.CLANS[cid2]['diplomacy']
    assert k['clan_news'][0]['type'] == 'peace' and KL.CLANS[cid2]['clan_news'][0]['type'] == 'peace2'      # the acceptor ended it
    KL.CLANS.clear()
    print('Treasury payment weekly limit (5 M + 10 M/week, 250 M), war 500,000 / 10 days / 20 declarations: OK')


def points_and_hierarchy():
    """Clan points are the members' best user score (EP/1000 + HP/100); the Hall of Fame clan row; the company hierarchy CBS score (+10/h,
    -1/h without a CBS), the first 9 per company."""
    lead, mem, L, cid = rate()
    lead.d['pilot']['ep'], lead.d['pilot']['honourPoints'] = 2000000, 30000
    assert KL.live(lead)['points'] == RT.user_score(lead) == 2300
    k = KL.CLANS[cid]
    now = time.time()
    k['company_time'], k['company_points'] = now - 5 * 3600 - 10, 10
    assert KL.company_points(k, lead, now) == 5                       # no CBS: 5 hours x -1
    real = KL.stations
    KL.stations = lambda c, p: ['Aries (1-3)'] if c is k else []
    try:
        k['company_time'] = now - 2 * 3600
        assert KL.company_points(k, lead, now) == 25
        for i in range(12):                                        # 12 clans from the same company: the first 9 in the list
            KL.CLANS[90000 + i] = dict(k, id=90000 + i, name='K%d' % i, members={}, leader='', company_points=i, company_time=now)
        h = L.hierarchy()[1]
        rows = h[{1: 'mmoRanking', 2: 'eicRanking', 3: 'vruRanking'}[int(k['company'] or lead.d['pilot']['factionId'])]]
        assert len(rows) == 9 and rows[0]['clanId'] == cid and rows[0]['cbsNamesAndLocations'] == 'Aries (1-3)'
        assert h['ownRanking']['rankingPoints'] == 25
    finally:
        KL.stations = real
    KL.CLANS.clear()
    print('Clan points EP/1000 + HP/100, company hierarchy CBS score and the first 9: OK')


def cbs():
    """A departing member's modules return from the station (if the Hull goes the station stays up with 1 HP: official CBS FAQ); when the clan dissolves the
    station is destroyed; emergency repair 20 s (official EN/DE FAQ), deflector 1440 min once built."""
    assert CBS.D['emergency_repair'] == {'charge': 500, 'hp_sec': 7500, 'duration_sec': 20} and CBS.D['on_build_deflector_min'] == 1440
    pr = W.new_profile('fk_ksi', 'Ksi')
    c = CBS.Cbs(pr, SHP.Shop(pr, W.game.TEMPLATE.replies, lambda s: None), lambda s: None)
    k = {'id': 1}
    aid = next(iter(CBS.ASTEROIDS))
    a = c.ast(aid)
    a.update(state='built', slots={'0': {'iid': 11}, '3': {'iid': 12, 'owner': 'another'}})
    c.member_left(k, 'another')                                       # only that member's satellite comes out
    assert set(a['slots']) == {'0'} and a['state'] == 'built'
    c.member_left(k, KL.name(pr))                                     # the Hull is gone: the station stays up with 1 HP
    hull = c.ast(aid)['slots']['0']
    assert c.ast(aid)['state'] == 'built' and hull.get('placeholder') and hull['module']['hp'] == 1
    a = c.ast(aid)
    a.update(state='built', slots={'0': {'iid': 11}, '1': {'iid': 13}})
    c.clan_disbanded(k)
    assert c.ast(aid)['state'] == 'vacant'
    print("CBS: a departing member's modules, 1 HP when the Hull leaves, destruction when the clan dissolves, emergency repair 20 s, deflector 1440 min: OK")


def auction():
    """When a bid is outbid the credits come back at once, the record drops (forum 127234)."""
    pr = W.new_profile('fk_mz', 'Mz')
    m = MZ.Auction(pr, log=lambda s: None)
    lot = next(iter(MZ.LOTS.values()))
    now = time.time()
    c0 = pr.d['pilot']['credits']
    r = m.handle('AuctionBidRequest', dict(type=lot['type'], lootId=lot['loot'], price=50000), now)
    assert ok(r, 'AuctionBidCommand')['success'] and pr.d['pilot']['credits'] == c0 - 50000
    real = MZ.bids
    MZ.bids = lambda lot_, end, skip=None: [(60000, int(now), 'Rakip', 4242)]
    try:
        m.settle(now + 1)
    finally:
        MZ.bids = real
    assert pr.d['pilot']['credits'] == c0 and not m.d['bids']
    print('Auction: the credits of an outbid bid are refunded at once: OK')


def mailer():
    """At most 5 recipients; a subject of 50 and a body of 5,000 limit gives an error; the recipient's blacklist and block; Premium 50 notes."""
    pr, rp = W.new_profile('fk_ps', 'Gonderen'), W.new_profile('fk_ps2', 'Alici')
    rp.d['pilot']['userId'] = pr.user_id + 1
    p = PS.Mail(pr, lambda s: None)
    send = lambda names, subject='Konu', body='Merhaba dunya': ok(p.send(dict(recipients=names, subject=subject, body=body)),
                                                                  'UserMessageSendCommand')
    text = lambda r: r['textCommand']['enumBaseKey']
    assert text(send(['a', 'b', 'c', 'd', 'e', 'f'])) == SHP.BASEKEY['messaging_errorLayer_tooManyRecipients_text']
    assert text(send(['Alici'], body='x' * 5001)) == SHP.BASEKEY['messaging_errorLayer_bodyTooLong_text']
    assert text(send(['Alici'], subject='k' * 51)) == SHP.BASEKEY['messaging_errorLayer_subjectTooLong_text']
    real = PS.TP.find
    PS.TP.find = lambda name=None, **kw: types.SimpleNamespace(profile=rp, name='Alici', uid=rp.user_id, session=None,
                                                             send=lambda *a: None)
    try:
        PS.Mail(rp, lambda s: None).d['blacklist'].append({'id': pr.user_id, 'name': 'Gonderen'})
        assert text(send(['Alici'])) == SHP.BASEKEY['messaging_errorLayer_blacklisted_text']
        rp.d['mailer']['blacklist'].clear()
        rp.d.setdefault('contacts', {})['blocked'] = ['Gonderen']
        assert text(send(['Alici'])) == SHP.BASEKEY['messaging_errorLayer_blocked_text']
        rp.d['contacts']['blocked'] = []
        assert send(['Alici'])['success']
    finally:
        PS.TP.find = real
    assert p.note_limit() == 50
    pr.premium = False
    assert p.note_limit() == 10
    print('Mail: 5 recipients, subject/body limit, blacklist and block, Premium 50 notes: OK')


def skylab():
    """The Promerium Refinery cannot exceed the Xeno Module level (forum)."""
    pr = W.new_profile('fk_sky', 'Sky')
    lab = SKY.Skylab(pr, lambda s: None)
    lab.module('BASE_MODULE')['level'] = 10
    lab.module('XENO_MODULE')['level'] = 2
    lab.module('PROMERIUM_REFINERY')['level'] = 2
    lab.busy = lambda: False
    e = lab.check_upgrade('PROMERIUM_REFINERY')
    assert isinstance(e, dict) and e['argsList'][0]['value'] == SHP.res('skylab_message_upgrade_xenomoduleLevel')
    lab.module('XENO_MODULE')['level'] = 3
    assert not isinstance(lab.check_upgrade('PROMERIUM_REFINERY'), dict)
    print('Skylab: Promerium Refinery Xeno Module limit: OK')


def main():
    application()
    vault_and_war()
    points_and_hierarchy()
    cbs()
    auction()
    mailer()
    skylab()
    print('ALL OK')


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)
