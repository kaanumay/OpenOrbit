"""Team Deathmatch (team_deathmatch.py; darkorbitwiki events/team-death-match):
- the X-1 battlemaster asset and its action range; the lobby (level band 14+, the company's two matches), Detail, the errors;
- the queue fills with bots of the band (both companies), the confirmation window, the match map (TDM II, 82);
- on the match map: the drafted bots appear at their spawns, protected in the start phase; no friendly fire; the nearest enemy;
- kills: +1 point, a lost life, the bot takes the free repair (3-10 s); the player's death: TDM_REPAIR with the lives text, only within
  15 s, 20 s protection; letting the 15 s run out: out of the match (result, only the X-1 repair); 100 points end the match: the result window, the reward by kills, the bots go home, the event score;
- no life left: NO_LIFES_LEFT and only the X-1 repair; the event over: the winning company's 24-hour reward (ore price, mods).
No real save is used (temporary folder). Usage: python -I test_team_deathmatch.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402  (temporary save, profile, world)
import protocol as P                      # noqa: E402
import event_calendar as CAL              # noqa: E402
import team_deathmatch as TDM             # noqa: E402
import world as WD                        # noqa: E402
from bot import manager as MGR            # noqa: E402
from bot import personality as PS         # noqa: E402
from bot import ship as BG                # noqa: E402


def enc(msgs):
    for n, f in msgs:
        if n == 'LegacyModule':
            continue
        P.decode_message(P.encode_message(n, f))


def names(msgs):
    return [m[0] for m in msgs]


def main():
    CAL.configure(['x', '--event=none,team_deathmatch'])
    assert TDM.active()
    pr = T.new_profile('tdm', level=20, map_id=1)
    pr.d['pilot'].update(factionId=1, clanId=0)
    sh = T.shop(pr)
    package = dict(name='tdm', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                   roster=PS.generate_roster(7, 30, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    for b in y.bots:
        b.k['level'] = 20
    td = TDM.TeamDeathmatch(pr, sh, log=lambda *a: None)
    went = []
    td.change_map = lambda dest, gate, pos: went.append((dest, pos))

    # X-1: the battlemaster
    w, sent = T.world(pr, 1)
    w.station = T.game.TEMPLATE.station(1)              # the session gives the world its station
    msgs = td.attach(w)
    bm = [m for m in msgs if m[0] == 'AssetCreateCommand' and m[1]['type']['typeValue'] == TDM.BATTLEMASTER]
    assert bm, msgs
    enc(msgs)
    x, yy = bm[0][1]['posX'], bm[0][1]['posY']
    w.hero = WD.Mover(x + 100, yy)
    near = td.near_step(w, time.time())
    assert near and near[0][0] == 'MapAssetActionAvailableCommand' and near[0][1]['activatable'], near

    # the lobby
    init = td.handle('TeamDeathMatchOverviewInitRequest', {})
    enc(init)
    f = init[0][1]
    assert init[0][0] == 'TeamDeathMatchOverviewInitCommand' and (f['minLevel'], f['maxLevel']) == (14, 50), f
    assert sorted(r['matchId'] for r in f['overviewModules']) == [1, 3] and f['queuedForMatch'] == -1
    enc(td.handle('TeamDeathMatchDetailRequest', {'matchId': 1}))
    assert td.handle('TeamDeathMatchDetailRequest', {'matchId': 2})[0][1]['errorType'] == TDM.ERR_NO_MATCH
    pr.d['pilot']['level'] = 5
    assert td.handle('TeamDeathMatchJoinRequest', {'matchId': 1})[0][1]['errorType'] == TDM.ERR_LEVEL
    pr.d['pilot']['level'] = 20
    out = td.handle('TeamDeathMatchJoinRequest', {'matchId': 1})
    enc(out)
    assert td.queued == 1 and out[0][1]['queuedForMatch'] == 1
    print('lobby: battlemaster, band 14-50, two matches, detail, errors, queue')

    # the queue fills with bots until the confirmation window
    draft = []
    for _ in range(40):
        td.queue['next'] = 0
        r = td.fill(time.time())
        enc(r)
        if 'TeamDeathMatchDraftConfirmationCommand' in names(r):
            draft = r
            break
    assert draft and draft[0][1]['seconds'] == 20, draft
    own, opp = td.queue['own'], td.queue['opp']
    assert len(own) >= 2 and len(opp) >= 3 and all(b.company == 1 for b in own) and all(b.company == 2 for b in opp)
    td.handle('TeamDeathMatchDraftConfirmationRequest', {'accepted': True})
    g = td.match
    assert g is not None and went and went[-1][0] == 82, went
    assert all(b.target is not None and b.target.name == 'pvp_match' and b.k['map'] == 82 for b in own + opp)
    print('queue: %d + %d bots, confirmation, to TDM II' % (len(own), len(opp)))

    # the match map
    pr.d['position'].update(mapId=82, x=went[-1][1][0], y=went[-1][1][1])
    w2, sent2 = T.world(pr, 82)
    enter = td.attach(w2)
    enc(enter)
    assert w2.gate is g and not any(m[0] == 'TeamDeathMatchStatusUpdateCommand' for m in enter)    # not while the map loads
    sent2.clear()
    td.on_ready()
    assert g.ready and any(n == 'TeamDeathMatchStatusUpdateCommand' for n, f in sent2)
    assert len([m for m in enter if m[0] == 'AssetCreateCommand' and m[1]['type']['typeValue'] == TDM.EXIT_POINT]) == 2
    now = time.time()
    w2._bot_t = 0
    BG.gate_tick(w2, now, y)
    ships = {n.id: n for n in w2.npcs.values() if n.bot is not None}
    assert len(ships) == len(own) + len(opp), (len(ships), len(own), len(opp))
    assert all(n.immune_until >= g.attack_at for n in ships.values())
    assert not g.safe_at(g.spawn(1)[0] + 3000, g.spawn(1)[1], now) and g.safe_at(*g.spawn(1), now)      # start zone
    mate = next(n for n in ships.values() if n.bot.company == 1)
    foe = next(n for n in ships.values() if n.bot.company == 2)
    assert g.bot_think(w2, foe, now) is True                          # start phase: stays
    assert BG.attack_error(w2, mate) and 'friendlyfire' in BG.attack_error(w2, mate)[0][1]['message']
    g.attack_at = now - 1
    for n in ships.values():
        n.immune_until = 0
    foe.target = None
    fx, fy = foe.mover.pos(now)
    mate.mover = type(mate.mover)(fx + 400, fy)      # an enemy in reach: engaged (bot/tactics.py moves the ship itself: True)
    assert g.bot_think(w2, foe, now + 1.1) is True and foe.target in ships and ships[foe.target].bot.company == 1
    print('match: %d ships at their spawns, start phase, start zone, no friendly fire, nearest enemy' % len(ships))

    # kills
    m = BG.was_killed(w2, foe)
    enc(m)
    s = g.stats[foe.id]
    assert g.score[1] == 1 and s['lives'] == 2 and s['deaths'] == 1 and g.player['kills'] == 1
    assert foe.id not in g.roster(time.time())
    s['respawn'] = time.time() - 1
    w2._bot_t = 0
    BG.gate_tick(w2, time.time(), y)
    assert foe.id in w2.npcs and w2.npcs[foe.id].alive, 'did not respawn'
    killer = w2.npcs[foe.id]
    BG.bot_die(w2, mate, killer_bot=killer.bot)
    assert g.score[2] == 1 and g.stats[mate.id]['lives'] == 2 and g.stats[foe.id]['kills'] == 1
    assert pr.d['tdm']['kills'] == 1
    print('kills: points, lives, the bot respawns')

    # the player's death and the TDM repair
    msgs = []
    w2.hero_death(msgs, killer=killer)
    assert g.player['lives'] == 2 and g.score[2] == 2
    kinds = {o['repairType']['repairTypeValue']: o for o in w2.repair_options()}
    assert TDM.TDM_REPAIR in kinds and WD.REPAIR_BASE in kinds, kinds
    assert kinds[TDM.TDM_REPAIR]['descriptionKey']['wildCardReplacements'][0]['replacement'] == '2'
    enc([('KillScreenUpdateCommand', {'options': w2.repair_options()})])
    w2.kill_screen_repair({'selection': {'repairTypeValue': TDM.TDM_REPAIR}})
    assert not w2.hero_dead and w2.invuln_until > time.time() + 10
    hx, hy = w2.hero_pos()
    assert abs(hx - g.spawn(1)[0]) < 400, (hx, hy)
    # dies again and lets the 15 s run out: removed from the match
    w2.hero_death([], killer=killer)
    assert g.player['lives'] == 1 and TDM.TDM_REPAIR in w2.repair_offers()
    w2.death_time -= 16
    assert set(w2.repair_offers()) == {WD.REPAIR_BASE}
    sent2.clear()
    for _, fn in list(w2.timers):
        fn()
    w2.timers = []
    assert g.player.get('removed') and any(n == 'TeamDeathMatchResultScreenCommand' and f['resultState'] == TDM.LOSE for n, f in sent2)
    w2.kill_screen_repair({'selection': {'repairTypeValue': TDM.TDM_REPAIR}})
    assert w2.hero_dead, 'repaired after the 15 s'
    g.player.pop('removed')
    g.result_sent = False
    w2.death_time = time.time()
    w2.kill_screen_repair({'selection': {'repairTypeValue': TDM.TDM_REPAIR}})
    assert not w2.hero_dead
    print('death: TDM_REPAIR (2 lives) within 15 s at the spawn, 20 s protection; 15 s over: removed')

    # 100 points: the end
    paid = []
    real = sh.reward
    sh.reward = lambda l, n, level=1: paid.append((l, n)) or []
    before = dict(TDM.state(pr)['overall'])
    g.score[1] = 100
    sent2.clear()
    g.tick(time.time())
    res = [f for n, f in sent2 if n == 'TeamDeathMatchResultScreenCommand']
    assert g.over and res and res[0]['resultState'] == TDM.WIN, res
    enc([('TeamDeathMatchResultScreenCommand', res[0])])
    assert paid == [tuple(x) for x in TDM.reward_for(1, 1)] or paid, paid
    assert res[0]['ownPlayers'] and res[0]['opponentPlayers']
    after = TDM.state(pr)['overall']
    assert after['1'] == before['1'] + 100 and after['2'] == before['2'] + 3
    assert all(b.target is None and b.k['map'] != 82 for b in own + opp)
    assert not [n for n in w2.npcs.values() if n.bot is not None]
    print('end: WIN, result window, reward %s, bots home, event score' % paid)
    sh.reward = real

    # no life left
    g2 = TDM.Match(td, 1, 82, 1, 2, [], [], time.time())
    td.match = g2
    w3, sent3 = T.world(pr, 82)
    g2.attach(w3)
    g2.player['lives'] = 1
    w3.hero_death([], killer=None)
    res = [f for n, f in sent3 if n == 'TeamDeathMatchResultScreenCommand']
    assert res and res[0]['resultState'] == TDM.NO_LIFES_LEFT
    assert set(w3.repair_offers()) == {WD.REPAIR_BASE}
    print('no life left: NO_LIFES_LEFT, only the X-1 repair')

    # the event is over: the company reward
    st = TDM.state(pr)
    st['overall'] = {'1': 500, '2': 100, '3': 200}
    CAL.configure(['x', '--event=none'])
    td.queue = None
    td.tick(time.time())
    assert not TDM.bonus_active(pr)          # the player's match still runs: its points count first (SW3)
    g2.close('left')
    td.tick(time.time())
    assert TDM.bonus_active(pr) and pr.mods().get('ore_price') == 0.1 and pr.mods().get('bonus_box_extra') == 0.1
    assert TDM.reward_for(0, 2) == [('ammunition_laser_mcb-25', 1000)]
    print('OK: Team Deathmatch (lobby, queue, match, kills, repair, end, no lives, company reward)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
