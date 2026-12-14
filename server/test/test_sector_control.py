"""Sector Control (sector_control.py; darkorbitwiki events/sector-control, board-tr 127679):
- the X-1 beacon (asset 42), the lobby (group 14+, maxLevel 999 = infinity, two matches), Detail, the level error, standby with bots of all
  three companies, the confirmation, the match map (SC-2, 202); joining a running match goes straight to the confirmation;
- on the map: the start areas (HZ) and 4 control points (SZ, MapAddControlPOIZoneCommand), the doors (asset 40), the HUD after the map loads;
  the drafted bots at their start areas, protected in the countdown; the start area cage;
- capture: more pilots than the holder capture (CAPTURING), a tie keeps the holder, a bigger enemy group first neutralizes (NEUTRALIZING);
  the ticket bleed table; the underdog bonus (all 4 held: +15% for the player's lasers and rockets);
- kills take a ticket of the victim's company (the player's kill keeps its reward); the death screen's free respawn at the start area;
- a company out of tickets is out (its bots go home); the last company wins: kill statistics and the EP & Honor bonus.
No real save is used (temporary folder). Usage: python -I test_sector_control.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import event_calendar as CAL              # noqa: E402
import sector_control as SC               # noqa: E402
import world as WD                        # noqa: E402
from bot import manager as MGR            # noqa: E402
from bot import personality as PS         # noqa: E402
from bot import ship as BG                # noqa: E402


def enc(msgs):
    for n, f in msgs:
        if n != 'LegacyModule':
            P.decode_message(P.encode_message(n, f))


def names(msgs):
    return [m[0] for m in msgs]


def put(n, x, y):
    n.mover = type(n.mover)(x, y)


def main():
    CAL.configure(['x', '--event=none,sector_control'])
    assert SC.active()
    pr = T.new_profile('sc', level=20, map_id=1)
    pr.d['pilot'].update(factionId=1, clanId=0)
    sh = T.shop(pr)
    package = dict(name='sc', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(9, 45, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    MGR.ACTIVE = y
    for b in y.bots:
        b.k['level'] = 20
    sc = SC.SectorControl(pr, sh, log=lambda *a: None)
    went = []
    sc.change_map = lambda dest, gate, pos: went.append((dest, pos))

    # X-1: the beacon and the lobby
    w, sent = T.world(pr, 1)
    msgs = sc.attach(w)
    bm = [m for m in msgs if m[0] == 'AssetCreateCommand' and m[1]['type']['typeValue'] == SC.BATTLEMASTER]
    assert bm, msgs
    enc(msgs)
    ov = sc.handle('SectorControlMatchOverviewRequest', {})
    enc(ov)
    f = ov[0][1]
    assert (f['minLevel'], f['maxLevel'], f['minPlayersPerTeam']) == (14, 999, 5) and len(f['overviewModules']) == 2, f
    enc(sc.handle('SectorControlMatchDetailRequest', {'matchId': 1}))
    pr.d['pilot']['level'] = 5
    assert sc.handle('SectorControlMatchJoinRequest', {'matchId': 1})[0][1]['errorType'] == SC.ERR_LEVEL
    pr.d['pilot']['level'] = 20
    out = sc.handle('SectorControlMatchJoinRequest', {'matchId': 1})       # no bot queue: an empty standby, filled one by one
    enc(out)
    assert sc.queued == 1
    draft = []
    for _ in range(40):
        sc.queue['next'] = 0
        sc.queue['at'] -= 5
        r = sc.fill(time.time())
        enc(r)
        if 'SectorControlDraftConfirmationCommand' in names(r):
            draft = r
            break
    assert draft, 'no confirmation'
    teams = {c: list(v) for c, v in sc.queue['teams'].items()}
    assert len(teams[1]) >= 4 and all(b.company == c for c in teams for b in teams[c])
    sc.handle('SectorControlDraftConfirmationRequest', {'accepted': True})
    g = sc.match
    assert g is not None and went and went[-1][0] == 202
    print('lobby: beacon, group 14-999, two matches, level error, standby %s, confirmation, to SC-2' % {c: len(v) for c, v in teams.items()})

    # the match map
    w2, sent2 = T.world(pr, 202)
    enter = sc.attach(w2)
    enc(enter)
    assert w2.gate is g
    assert len([m for m in enter if m[0] == 'MapAddPOICommand' and m[1]['poiType']['typeValue'] == SC.HOME_ZONE]) == 3
    assert len([m for m in enter if m[0] == 'MapAddControlPOIZoneCommand']) == 4
    assert len([m for m in enter if m[0] == 'AssetCreateCommand' and m[1]['type']['typeValue'] == SC.EXIT_POINT]) == 3
    sent2.clear()
    sc.on_ready()
    enc(sent2)
    assert names(sent2).count('SectorControlSectorStateCommand') == 4 and 'SectorControlMatchStateInfoCommand' in names(sent2)
    now = time.time()
    w2._bot_t = 0
    BG.gate_tick(w2, now, y)
    ships = {n.id: n for n in w2.npcs.values() if n.bot is not None}
    assert len(ships) == sum(len(v) for v in teams.values())
    assert all(n.immune_until >= g.attack_at for n in ships.values())
    assert not g.safe_at(g.spawn(1)[0] + 3000, g.spawn(1)[1], now) and g.safe_at(*g.spawn(1), now)
    some = next(iter(ships.values()))
    assert g.bot_think(w2, some, now) is True
    print('map: 3 start areas, 4 control points, 3 doors, HUD after loading, %d ships protected in the countdown' % len(ships))

    # capture
    g.attack_at = now - 1
    for n in ships.values():
        n.immune_until = 0
        put(n, *g.spawn(n.bot.company, 200))
    w2.hero = WD.Mover(*g.spawn(1))
    s0 = g.sectors[0]
    mine = [n for n in ships.values() if n.bot.company == 1][:2]
    theirs = [n for n in ships.values() if n.bot.company == 2][:3]
    for n in mine:
        put(n, s0['x'] + 50, s0['y'])
    g.step(time.time(), 1.0)
    assert s0['action'] == SC.CAPTURING and s0['prog_owner'] == 1 and s0['progress'] > 0
    for _ in range(30):
        g.step(time.time(), 1.0)
    assert s0['owner'] == 1 and s0['progress'] == 1000
    for n in theirs[:2]:
        put(n, s0['x'] - 50, s0['y'])
    g.step(time.time(), 1.0)
    assert s0['owner'] == 1 and s0['action'] == SC.NONE                  # a tie keeps the holder
    put(theirs[2], s0['x'], s0['y'] + 50)
    g.step(time.time(), 1.0)
    assert s0['action'] == SC.NEUTRALIZING and s0['progress'] < 1000 and 2 in s0['invaders']
    for _ in range(40):
        g.step(time.time(), 1.0)
    assert s0['owner'] == 2, s0
    t2 = g.tickets[2]
    t1 = g.tickets[1]
    for s in g.sectors:
        s.update(owner=2, prog_owner=2, progress=1000)
    for n in ships.values():
        put(n, *g.spawn(n.bot.company, 100))
    g.step(time.time(), 1.0)
    assert t1 - g.tickets[1] > t2 - g.tickets[2]                        # the company holding nothing bleeds faster
    assert pr.mods().get('laser') == 0.15 and all(n.damage_bonus == 0.15 for n in ships.values() if n.bot.company in (1, 3))
    print('capture: CAPTURING, a tie holds, NEUTRALIZING then taken; bleed table; underdog +15%')

    # kills and death
    foe = next(n for n in ships.values() if n.bot.company == 3 and n.alive)
    t3 = g.tickets[3]
    m = BG.was_killed(w2, foe)
    enc(m)
    assert g.tickets[3] == t3 - 1 and g.player['kills'] == 1 and g.stats[foe.id]['deaths'] == 1
    killer = next(n for n in ships.values() if n.bot.company == 2 and n.alive)
    w2.hero_death([], killer=killer)
    kinds = {o['repairType']['repairTypeValue'] for o in w2.repair_options()}
    assert kinds == {SC.SC_REPAIR, WD.REPAIR_BASE}, kinds
    w2.kill_screen_repair({'selection': {'repairTypeValue': SC.SC_REPAIR}})
    assert not w2.hero_dead and w2.invuln_until > time.time()
    print('kills: tickets, the player keeps the kill reward; free respawn at the start area')

    # elimination and the win
    sent2.clear()
    g.tickets[3] = 0
    g.check_tickets(time.time())
    assert 3 in g.out and all(b.target is None for b in teams[3])
    gained0 = pr.d['pilot'].get('honourPoints', 0)
    pr.d['pilot']['honourPoints'] = gained0 + 1000                          # honor earned in the match
    g.tickets[2] = 0
    g.check_tickets(time.time())
    assert g.over and any('msg_sectorcontrol_kill_statistics' in (f.get('message') or '') for n, f in sent2 if n == 'LegacyModule')
    assert pr.d['pilot']['honourPoints'] >= gained0 + 1000 + 100           # +10% (1 kill)
    assert all(b.target is None for c in teams for b in teams[c])
    print('end: VRU out, EIC out, MMO won: kill statistics and the bonus, bots home')

    # joining a running match: straight to the confirmation
    sc.match = None
    import bot.modes as MD                     # the bots' own running match (bot/modes.py), 6 pilots a company, 400 tickets left at the end
    now = time.time()
    run = {c: [b for b in y.bots if b.company == c][:6] for c in (1, 2, 3)}
    MD.LOBBY[('sc', 202, 2)] = dict(state='run', teams=run, start=now - 120, end=now + 120, size={c: 6 for c in run},
                                    res=dict(score={c: 400 for c in run}))
    w.gate = None
    sc.world = w
    out = sc.handle('SectorControlMatchJoinRequest', {'matchId': 2})
    assert 'SectorControlDraftConfirmationCommand' in names(out) and sc.queue.get('join_running')
    sc.handle('SectorControlDraftConfirmationRequest', {'accepted': True})
    assert sc.match is not None and sc.match.tickets[1] < 500
    print('OK: Sector Control (lobby, standby, map, capture, bleed, underdog, kills, respawn, elimination, win, running match)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
