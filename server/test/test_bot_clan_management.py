"""Management of bot clans and Clan Battle Stations (user request 2026-10-31; bot/clan_management.py, bot/clan_stations.py):
- management: ranks (tiered rights), description, tax 0-5% (it used to climb to 8%), budget, role assignment, weekly payout, announcements;
- logo: random from the pool, two clans never get the same logo; no logo while the pool is empty;
- agent tools: rank, member rank, tax, budget, description, announcement;
- CBS: while bots exist the fake rival is cleared, bot clans take modules from the treasury and race, the first one builds 10/10 (the slots
  belong to the clan), the loser's modules return to stock; a built station is upgraded; it shoots the player, the player gets a reward for
  destroying it; members defend when it is attacked.
- CBS rules like a player's (player report: bots built at once and from afar): a bot fits modules and starts the build only at the asteroid
  (its map; a ship on the player's map within range), otherwise it flies there first; the build waits for the last module's installation.
The real save is not used (temporary folder). Usage: python -I test_bot_clan_management.py
"""
import os, random, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_cbs as TC                    # noqa: E402  (temporary save, game, world, protocol)
import game                              # noqa: E402
import cbs as CBS                        # noqa: E402
import map_links as H                       # noqa: E402
import clan as KL                        # noqa: E402
from bot import agent_tools as TL            # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import clan_stations as CBA            # noqa: E402
from bot import clan_management as CMG       # noqa: E402
from bot import society as TB             # noqa: E402
from bot import catalog as BK             # noqa: E402
from bot import manager as MGR           # noqa: E402

DAY = 86400


def rate():
    random.seed(3)
    pr = TC.new_profile('clan_host', map_id=5)
    pr.d['pilot'].update(clanId=0, clanTag='')
    pr.d['clan'] = None
    game.PROFILE = pr                                     # shared save (cbs.shared): the server's player
    package = dict(name='clan', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(5, 40, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    TB.register(y, None)
    y.society = True
    for b in y.bots:
        b.k["registered"] = True
        b.online = True
    return pr, y


def found_clan(y, leader, members, name, tag):
    leader.k.update(level=20, credits=10 ** 9)
    TB.update(leader) if leader.profile else TB.profile(leader)
    kl = KL.Clan(TB.profile(leader), log=lambda *x: None)
    out = kl.handle('FoundClanRequest', {'clanTag': tag, 'clanName': name, 'clanDescription': 'PvE & quests'})
    assert out[0][1].get('success'), out
    TB._refund(leader)
    k = KL.clan_of(leader.profile)
    leader.k['clan'] = k['id']
    for o in members:
        o.k.update(level=12, credits=10 ** 6, company=leader.company)
        out = KL.Clan(TB.profile(o), log=lambda *x: None).handle('ApplyClanRequest', {'clanId': k['id'], 'message': 'hi'})
        bs = next((x for x in k['applications'] if str(x.get('name', '')).lower() == o.name.lower()), None)
        assert bs is not None, out
        assert kl.handle('ApplyAcceptRequest', {'applyId': bs['id']})[0][1].get('success')
        o.k['clan'] = k['id']
    return k, kl


def management(y):
    b = y.bots[0]
    k, kl = found_clan(y, b, y.bots[1:9], 'Kara Kurtlar', 'KKT')
    now = time.time()
    CMG.manage(y, b, k, kl, now)
    assert 3 <= len(k['ranks']) <= 4, k['ranks']
    multiplier = {int(i): v for i, v in k['management']['rank_tier'].items()}
    officer = next(r for r in k['ranks'] if multiplier.get(r['id']) == 0)
    assert 'hiremember' in officer['rights'] and 'battle_station_build' in officer['rights']
    assert k['description'] not in ('', 'PvE & quests') and len(k['description'].splitlines()) >= 2, k['description']
    assert 0 <= int(k['tax']) <= KL.MAX_TAX and k['budget'] and sum(k['budget'].values()) <= 0.9 + 1e-9
    # roles: a senior, trusted member becomes an officer, a new member a rookie (or the lowest tier)
    old = KL.stamp(now - 20 * DAY)
    a1, u1 = next((a, u) for a, u in k['members'].items() if a != k['leader'])
    u1['joined'] = old
    b.memory.event(u1['name'], 'i_helped', now)
    b.memory.event(u1['name'], 'friend', now)
    assert CMG.assign_roles(y, b, k, kl, now) >= 1
    assert multiplier.get(int(k['members'][a1].get('rank', 0))) == 0, 'the senior, trusted member did not become an officer'
    # with a tax request: it cannot exceed 5%
    assert not CMG.set_tax(b, k, kl, now, ratio=8) or int(k['tax']) <= KL.MAX_TAX
    # weekly payout: to the top tax payers of the period, with an announcement; the no-contribution counter grows
    with KL.LOCK:
        k['treasury'] = 20000000
        k['budget']['payment'] = 0.2
        k['members'][a1]['contrib_period'] = 500000
    o1 = next(o for o in y.bots if o.name.lower() == a1)
    cr0 = o1.k['credits']
    paid = CMG.make_payout(b, k, kl, now)
    TB.update(o1)
    assert paid == [u1['name']] and k['treasury'] < 20000000 and o1.k['credits'] > cr0, (paid, o1.k['credits'], cr0)
    assert any('no_contribution' in u and u['no_contribution'] >= 1 for a, u in k['members'].items() if a != a1)
    assert any(n['type'] == 'news' and n['text'] for n in k['clan_news'])
    # diplomacy news: when a war starts, an announcement and a mass mail
    k2, kl2 = found_clan(y, y.bots[10], y.bots[11:14], 'Iron Wing', 'IRW')
    CMG.announce_events(y, b, k, kl, now)                    # first look: does not announce what already exists
    with KL.LOCK:
        k['treasury'] += KL.WAR_COST
    assert kl.handle('ClanNewDiplomacyRequest', {'diploClanID': k2['id'], 'diploForm': 3, 'desc': 'x'})[0][1].get('success')
    news0, mail0 = len(k['clan_news']), len(k['messages'])
    CMG.announce_events(y, b, k, kl, now)
    assert len(k['clan_news']) > news0 and len(k['messages']) > mail0
    print('management: ranks, description, tax, budget, roles, payout, announcement and mass mail: ok')
    return k, kl, k2, kl2


def logos(y, k, k2):
    tmp = tempfile.mkdtemp(prefix='clan_logo_')
    old = CMG.LOGO_FOLDER
    CMG.LOGO_FOLDER = tmp
    try:
        k.pop('logo', None)
        k2.pop('logo', None)
        assert CMG.pick_logo(k) is None                     # pool empty: no logo
        for i in (1, 2):
            open(os.path.join(tmp, 'clan_logo_%03d.webp' % i), 'wb').close()
        a, b = CMG.pick_logo(k), CMG.pick_logo(k2)
        assert a and b and a != b, (a, b)
        k3 = {'id': -1}
        assert CMG.pick_logo(k3) is None                    # both are in use
    finally:
        CMG.LOGO_FOLDER = old
    print('logo: random from the pool and unique, none while the pool is empty: ok')


def tools(y, k):
    b = next(o for o in y.bots if o.name.lower() == k['leader'])
    assert TL.call(y, b, 'clan_rank', {'operation': 'add', 'rank': 'Toplayici', 'rights': 'news, roundmail, bogus'})['ok']
    r = CMG.find_rank(k, 'Toplayici')
    assert r and r['rights'] == ['news', 'roundmail']
    member = next(u for a, u in k['members'].items() if a != k['leader'])
    assert TL.call(y, b, 'member_rank', {'name': member['name'], 'rank': 'Toplayici'})['ok'] and member['rank'] == r['id']
    assert TL.call(y, b, 'clan_tax', {'ratio': 4})['ok'] and k['tax'] == 4
    TL.call(y, b, 'clan_tax', {'ratio': 9})
    assert k['tax'] == KL.MAX_TAX                    # lowered to the limit
    assert TL.call(y, b, 'clan_budget', {'cbs': 60, 'payment': 10, 'combat': 10})['ok'] and abs(k['budget']['cbs'] - 0.6) < 1e-9
    assert TL.call(y, b, 'clan_description', {'text': 'PvE clan, be nice'})['ok'] and k['description'] == 'PvE clan, be nice'
    assert TL.call(y, b, 'clan_announce', {'text': 'gate night'})['ok'] and k['clan_news'][0]['text'] == 'gate night'
    o = next(x for x in y.bots if x.name.lower() == next(a for a in k['members'] if a != k['leader']))
    assert not TL.call(y, o, 'clan_description', {'text': 'hacked'})['ok']             # not the leader
    print('agent tools: rank, member rank, tax limit, budget, description, announcement, permission: ok')


def cbs(y, pr, k, k2):
    c = CBS.Cbs(pr, TC.shop(pr), lambda s: None)
    asteroids = c.asteroids                                          # shared save (bots exist: cbs.with_bots)
    assert CBS.with_bots() and CBS.shared() is pr and pr.d['cbs']['shared']
    # fake rival: removed while bots exist
    aid0 = next(iter(CBS.ASTEROIDS))
    a0 = c.ast(aid0)
    a0.update(rival='Iron Veil', rival_progress=0.5, rival_speed=0.01, rival_company=1, rival_last=time.time())
    c.rival_tick(aid0, a0, time.time())
    assert 'rival' not in a0 and a0['state'] == 'vacant'
    # two bot clans race for the same (most valuable) asteroid
    leader = {kamikaze_cfg['id']: next(o for o in y.bots if o.name.lower() == kamikaze_cfg['leader']) for kamikaze_cfg in (k, k2)}
    aid = max(CBS.ASTEROIDS, key=lambda i: CBA.value(i, k))
    for kamikaze_cfg in (k, k2):
        with KL.LOCK:
            kamikaze_cfg['treasury'] = 10 ** 9 if kamikaze_cfg is k else 6000000
            kamikaze_cfg['budget'] = {'cbs': 0.8, 'payment': 0.05, 'combat': 0.05}
        assert CBA.set_target(kamikaze_cfg, CBS.ASTEROIDS[aid]['name'], leader[kamikaze_cfg['id']])
    now = time.time()
    presence(y, pr, k, leader[k['id']], aid, asteroids, now)
    for kamikaze_cfg in (k, k2):                                     # both leaders at the asteroid (presence: away they only fly there)
        leader[kamikaze_cfg['id']].k['map'] = int(CBS.ASTEROIDS[aid]['map'])
    last_module_checked = False
    for i in range(14):
        for kamikaze_cfg in (k2, k):
            kl = CMG.kl_of(leader[kamikaze_cfg['id']])
            CBA.race_step(y, leader[kamikaze_cfg['id']], kamikaze_cfg, pr, asteroids, now)
        r = (c.ast(aid).get('race') or {}).get(str(k['id'])) or {}
        if len(r.get('modules') or ()) == CBS.SLOTS and not last_module_checked:
            # like a player's build button: only once the last module's installation (install_sec) is over
            CBA.race_step(y, leader[k['id']], k, pr, asteroids, r['t'] + 1)
            assert c.ast(aid)['state'] == 'vacant', 'the bot built before its last module was installed'
            last_module_checked = True
        now += CBS.D['install_sec'] + 1
        if c.ast(aid)['state'] != 'vacant':
            break
    assert last_module_checked
    a = c.ast(aid)
    assert a['state'] == 'building' and a['owner'] == 'bot' and a['clan'] == k['id'] and len(a['slots']) == 10, a
    assert all(slot_info['owner'] == '@klan:%d' % k['id'] and slot_info['module'] for slot_info in a['slots'].values())
    assert {CBS.MODS[slot_info['module']['loot']]['center'] for s, slot_info in a['slots'].items() if int(s) <= CBS.DEFLECTOR} == {True}
    stock2 = [m['loot'] for m in k2['cbs']['stock']]
    assert stock2, "the loser clan's modules did not return to stock"
    assert 'race' not in a
    # it gets built; the star map and the window show the bot clan
    c.finish_build(aid, now)
    assert a['state'] == 'built' and CBA.stations(k) == [CBS.ASTEROIDS[aid]['name']]
    assert any(e['type'] == 'BUILD_FINISHED' for e in k.get('cbs_log', []))
    # upgrade: one module by one level
    s0 = sum(slot_info['module']['level'] for slot_info in a['slots'].values())
    CBA.develop(y, leader[k['id']], k, pr, asteroids, now + 7200)
    assert sum(slot_info['module']['level'] for slot_info in a['slots'].values()) == s0 + 1
    print('CBS: fake rival removed, race, build, loser stock, upgrade: ok')
    return c, aid


def presence(y, pr, k, b, aid, asteroids, now):
    """A bot fits a module only at the asteroid, as a player must (cbs.Cbs.in_range; official CBS FAQ: the station is built at the
    asteroid): away from its map nothing is fitted and the bot is sent there (goal 'assist' with the asteroid's point)."""
    m = int(CBS.ASTEROIDS[aid]['map'])
    if b.game_map == m:
        b.k['map'] = BK.ev(b.company)
    assert b.game_map != m and CBA.reachable(b, aid)
    b.k['intent'] = None
    treasury, stock = k['treasury'], CBA.cbs(k)['stock']
    k['treasury'], CBA.cbs(k)['stock'] = 0, []
    CBA.race_step(y, b, k, pr, asteroids, now)
    assert not b.k['intent'], 'it flew to the asteroid although the clan cannot pay for a module'
    k['treasury'], CBA.cbs(k)['stock'] = treasury, stock
    CBA.race_step(y, b, k, pr, asteroids, now)
    assert not ((asteroids[str(aid)].get('race') or {}).get(str(k['id'])) or {}).get('modules'), 'a module was fitted from another map'
    n = b.k.get('intent') or {}
    assert n.get('target') == 'assist' and n['plan']['map'] == m and n['plan']['station'] == aid, n
    # on the map: an abstract bot is there; a ship on the player's map must also be within the station's range
    b.k['map'] = m
    assert CBA.at_station(b, aid, now)
    x, yy = CBS.position(aid)
    b.body = object()
    b.k['x'], b.k['y'] = x + CBS.D['range'] * 3, yy
    assert not CBA.at_station(b, aid, now)
    b.k['x'], b.k['y'] = x + 100, yy
    assert CBA.at_station(b, aid, now)
    b.body = None
    b.k['intent'] = None
    print('CBS: a bot fits modules only at the asteroid, otherwise it flies there: ok')


def combat(y, pr, k, c, aid):
    """The player is on the station's map: the station does not shoot a clanless player of the same company but shoots one of another company
    (official CBS FAQ; player report 2026-11-04); with the deflector off, shooting it down gives a reward; the leader sends members to defend."""
    a = c.ast(aid)
    m = int(CBS.ASTEROIDS[aid]['map'])
    pr.d['position'].update(mapId=m)
    w, sent = TC.world(pr, m)
    c.attach(w)
    TC.at(w, aid)
    pr.d['ship'].update(hitMax=10 ** 9, hitPoints=10 ** 9)
    g = pr.d['ship']
    hp0 = g['hitPoints'] + g.get('shield', 0)
    pr.d['pilot']['factionId'] = int(k['company'])
    for _ in range(10):
        c.next_shot.clear()
        with w.lock:
            c.rival_fire(time.time())
    assert g['hitPoints'] + g.get('shield', 0) == hp0, 'the bot station shot a clanless player of the same company'
    pr.d['pilot']['factionId'] = next(f for f in (1, 2, 3) if f != int(k['company']))
    for _ in range(10):
        c.next_shot.clear()
        with w.lock:
            c.rival_fire(time.time())
    assert g['hitPoints'] + g.get('shield', 0) < hp0, 'the bot station did not shoot'
    a['deflector'].update(on=False, closed_until=time.time() + 3600)
    u0 = pr.d['pilot']['uridium']
    out = c.hit_asset(CBS.asset_id(aid, 3), 10 ** 9)
    assert pr.d['pilot']['uridium'] > u0 and 'satellite_destruction_reward' in TC.texts(out), TC.texts(out)[:300]
    assert a['last_attacker'] == pr.d['pilot']['userName']
    # defense: the leader sends the online members to the station, with an announcement
    b = next(o for o in y.bots if o.name.lower() == k['leader'])
    for o in y.bots:
        if o.k.get('clan') == k['id']:
            o.k['map'] = m
    news0 = len(k['clan_news'])
    CBA.defend(y, b, k, pr.d['cbs']['asteroids'], time.time())
    assert len(k['clan_news']) > news0 and b.memory.relation(pr.d['pilot']['userName'], time.time()) < 0
    # tiered defense: the first wave is DEFENSE_FIRST, then one DEFENSE_WAVE every DEFENSE_GAP_SEC; the queue is dropped when the attack ends
    st = k['cbs']['defense'][str(aid)]
    import json as _js
    assert _js.loads(_js.dumps(st)) == st, 'the queue must be writable to clans.json (it survives a restart)'
    assert st['sent'] <= CBA.DEFENSE_FIRST and st['quota'] == CBA.defense_quota(1) and CBA.defense_quota(3) > CBA.defense_quota(1)
    first, remaining = st['sent'], len(st['queued'])
    asteroids = pr.d['cbs']['asteroids']
    t1 = time.time() + CBA.DEFENSE_GAP_SEC + 1
    a['last_player'] = t1
    CBA.defend(y, b, k, asteroids, t1)
    assert st['sent'] - first <= CBA.DEFENSE_WAVE and (remaining == 0 or len(st['queued']) < remaining or st['sent'] == first)
    t2 = t1 + CBA.DEFENSE_LAST_SEC + 10
    CBA.defend(y, b, k, asteroids, t2)
    assert str(aid) not in k['cbs']['defense'], 'attack over: the pending queue must be deleted'
    for s in range(2, 10):
        c.hit_asset(CBS.asset_id(aid, s), 10 ** 9)
    u1 = pr.d['pilot']['uridium']
    out = c.hit_asset(CBS.asset_id(aid), 10 ** 10)
    assert c.ast(aid)['state'] == 'vacant' and pr.d['pilot']['uridium'] >= u1 + 5000 and 'hub_destruction_reward' in TC.texts(out)
    CBA.to_stock(k, pr.d['cbs'])                            # destroyed modules (0 hp) go to the clan's stock
    assert len([m for m in k['cbs']['stock'] if m['hp'] <= 0]) >= 9
    w.stop()
    print('CBS: the bot station shoots the player, reward on destruction, defense call, destroyed modules to stock: ok')


def main():
    pr, y = rate()
    k, kl, k2, kl2 = management(y)
    logos(y, k, k2)
    tools(y, k)
    c, aid = cbs(y, pr, k, k2)
    combat(y, pr, k, c, aid)
    MGR.ACTIVE = None
    print('OK: bot clan management and Clan Battle Stations')


if __name__ == '__main__':
    main()
