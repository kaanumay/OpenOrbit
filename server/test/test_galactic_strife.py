"""Galactic Strife reputation (galactic_strife.py; darkorbitwiki events/galactic-strife):
- the per-kill amount (adaptation, Elo-like): 20 between equals, more against a stronger one, none when the winner leads by more than 400;
- only the top 2 damage dealers with at least 15% gain, by their share; first 10 unique victims of the day x1.5; a repeated victim gives less;
  the same clan gives and loses nothing; below level 6 nothing; Reputation Fever doubles the gain (not the loss) and makes repairs free;
- milestones 750 / 1,000 ... pay once; the window's commands encode; the reward tab (rankType 3) and the milestone reward (RewardContentRequest);
- with a real bot ship on 4-1: the pilot destroys it -> gains, the bot destroys the pilot -> loses; labels under the ships.
No real save is used (temporary folder). Usage: python -I test_galactic_strife.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import protocol as P                      # noqa: E402
import event_calendar as CAL              # noqa: E402
import galactic_strife as GS              # noqa: E402
from bot import society as T              # noqa: E402


def enc(msgs):
    for n, f in msgs:
        P.decode_message(P.encode_message(n, f))


def rules(pr, other):
    now = time.time()
    st, ot = GS.state(pr, now), GS.state(other, now)
    assert st['rep'] == 500 and ot['rep'] == 500
    pr.d['pilot'].update(level=20, clanId=0)
    other.d['pilot'].update(level=20, clanId=0)
    noon = time.mktime(time.strptime(time.strftime('%Y-%m-%d', time.localtime(now)) + ' 10:00', '%Y-%m-%d %H:%M'))     # no fever at 10:00
    ch = GS.settle([(pr, 1.0)], other, noon)
    assert ch == {pr: 30, other: -20}, ch                                   # 20 x 1.5 (first unique victim of the day)
    ch = GS.settle([(pr, 1.0)], other, noon)
    assert ch[pr] < 20 and ch[other] < 0, ch                                # repeated victim: less (and the gap grew)
    st['rep'], ot['rep'] = 1000, 500
    assert GS.settle([(pr, 1.0)], other, noon) == {}                         # leads by more than 400: nothing
    st['rep'], ot['rep'] = 500, 500
    assert GS.settle([(pr, 0.10)], other, noon) == {}                        # below 15%
    other.d['pilot']['clanId'] = pr.d['pilot']['clanId'] = 7
    assert GS.settle([(pr, 1.0)], other, noon) == {}                         # same clan
    other.d['pilot']['clanId'] = 0
    pr.d['pilot']['clanId'] = 0
    other.d['pilot']['level'] = 5
    assert pr not in GS.settle([(pr, 1.0)], other, noon) or GS.state(other, noon)['rep'] == 500   # the loser below 6 does not lose
    other.d['pilot']['level'] = 20
    fever_at = time.mktime(time.strptime(time.strftime('%Y-%m-%d', time.localtime(now)) + ' 19:30', '%Y-%m-%d %H:%M'))
    st['rep'], ot['rep'], st['victims'], st['unique'] = 500, 500, {}, ['x'] * 10
    ch = GS.settle([(pr, 1.0)], other, fever_at)
    assert ch == {pr: 40, other: -20}, ch                                   # fever: gain x2, loss not
    print('rules: amount, share, unique, repeat, gap, clan, level, fever')


def main():
    CAL.configure(['x', '--event=none,galactic_strife'])
    w, sent, n = TM.rate()
    pr = w.p
    other = type(pr)(pr.d and None or None, os.path.join(TM.T.TMP if hasattr(TM.T, 'TMP') else '.', 'gs_other.json')) \
        if False else T.profile(n.bot)
    rules(pr, other)
    GS.state(pr)['rep'] = GS.state(other)['rep'] = 500
    GS.state(pr)['victims'], GS.state(pr)['unique'] = {}, []

    # the module in the world (4-1)
    gs = GS.GalacticStrife(pr, None, log=lambda *a: None)
    w.map_id = '13'
    assert GS.on_map(w.map_id) and GS.active()
    gs.attach(w)
    w.kill_hooks.append(lambda ww, nn, x, y: gs.on_kill(ww, nn, x, y))
    enc([gs.info_cmd()] + gs.handle('RewardContentRequest', {}))
    rc = gs.handle('RewardContentRequest', {})[0][1]
    assert rc['rewardType'] == 0 and rc['rewardContentModuleList'][0]['lootId'] == 'ammunition_laser_ucb-100'
    import rankings as RK
    rr = RK.reward({'rankType': 3, 'ranking': 1000})
    assert rr and rr[0][1]['rewardRange']['from'] == 1000 and rr[0][1]['rewardContentModuleList'], rr
    # the pilot destroys the bot
    pr.d['pilot'].update(level=20, clanId=0, factionId=1)
    n.bot.k['company'] = 2
    n.bot.k['level'] = 20                           # the bot's profile is refreshed from its own data (level 6+ is rated)
    msgs = gs.on_kill(w, n, 0, 0)
    enc(msgs)
    assert GS.rep(pr) > 500 and GS.rep(other) < 500
    assert any(m[0] == 'PVPSummerEventReputationUpdateCommand' and m[1]['uid'] == w.hid for m in msgs)
    # the bot destroys the pilot
    before = GS.rep(pr)
    gs.on_damage(w, 5000, n, None)
    msgs = gs.on_death(w, n, None)
    assert GS.rep(pr) < before, (before, GS.rep(pr))
    # a milestone pays once
    paid = []
    gs.m = type('M', (), {'reward': lambda self, l, a: paid.append((l, a)) or []})()
    GS.state(pr)['rep'] = 760
    gs.update_msgs()
    gs.update_msgs()
    assert paid == [('ammunition_laser_ucb-100', 2000), ('ammunition_specialammo_sr-5', 100)], paid
    # labels: the bot shown on the map gets its reputation
    w.visible.add(n.id)
    gs.next_label = 0
    lab = gs.tick(time.time())
    assert any(m[1]['uid'] == n.id for m in lab), lab
    # free repair only during fever on these maps
    assert w.free_repair() == GS.fever()
    w.map_id = '5'
    gs.next_label = 0
    gone = [m for m in gs.tick(time.time()) if m[0] == 'PVPSummerEventReputationUpdateCommand']    # (and the crates go)
    assert gone and all(m[1]['reputation'] == -1 for m in gone)         # off the maps: the labels are hidden
    # on the maps: crates, spawn protection, shuffle, loss-streak protection
    w.map_id = '13'
    sent_now = []
    w.send = lambda m: sent_now.extend(m)
    gs.attach(w)
    for _, fn in sorted(w.timers, key=lambda x: x[0]):
        fn()
    w.timers = []
    kinds = sorted(b['tip'] for h, b in w.boxes.items() if h in gs.crates)
    assert kinds == ['FLUX_CRATE', 'FLUX_CRATE', 'MIRE_CRATE', 'MIRE_CRATE'], kinds
    assert all(w.boxes[h].get('no_pet') for h in gs.crates)
    assert w.invuln_until > time.time() and gs.protect_end
    assert any(m[0] == 'VisualModifierCommand' and m[1]['modifier'] == 79 and m[1]['activated'] for m in sent_now)
    flux = next(h for h, k in gs.crates.items() if k == 'FLUX_CRATE')
    assert w.take_box(flux) is True and any(e['source'] == 'gs_flux' for e in w.hero_effects.get('skill'))
    assert any(m[0] == 'VisualModifierCommand' and m[1]['modifier'] == 118 and m[1]['attribute'] == 30 for m in sent_now)
    flux2 = next(h for h, k in gs.crates.items() if k == 'FLUX_CRATE')
    assert w.take_box(flux2) is False                                  # already boosted
    n.alive = True
    hx, hy = w.hero_pos()
    n.mover = type(n.mover)(hx + 300, hy)
    mire = next(h for h, k in gs.crates.items() if k == 'MIRE_CRATE')
    assert w.take_box(mire) is True and n.effect.get('slow')
    assert any(m[0] == 'VisualModifierCommand' and m[1]['modifier'] == 120 and m[1]['userId'] == n.id for m in sent_now)
    assert gs.crate_due and w.take_box(mire) is False                  # gone; a new one later
    w.last_pvp = time.time() + 1                                       # the pilot fires at a bot: protection off
    off = gs.protect_step(time.time() + 1)
    assert off and off[0][1]['modifier'] == 79 and not off[0][1]['activated'] and not gs.protect_end
    went = []
    gs.change_map = lambda dest, gate, pos: went.append((dest, pos))
    gs.shuffle(time.time())
    assert went and GS.on_map(went[0][0]) and str(went[0][0]) != '13', went
    # three losses within an hour (level <= 17): 60 min protection on the next spawn
    pr.d['pilot']['level'] = 15
    st = GS.state(pr)
    st['losses'] = [time.time() - 10, time.time() - 5]
    st['rep'], GS.state(other)['rep'] = 600, 600
    gs.on_damage(w, 1000, n, None)
    gs.on_death(w, n, None)
    assert GS.state(pr).get('protect_until', 0) > time.time() + 3000
    print('OK: Galactic Strife (rules, window, bot kill/death, milestone, labels, free repair, crates, protection, shuffle)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
