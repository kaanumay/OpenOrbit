"""Passes and packages given as items (save editor): opened and activated at login, not left unseen in the store.

Report: the Monthly Deluxe package and the Gold Pass given in the character editor could not be activated.

Usage: python -I test_stored_passes.py
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_reward_paths as T       # noqa: E402
import event_calendar as CAL        # noqa: E402
import shop as MZ                   # noqa: E402
import game                         # noqa: E402

DELUXE, GOLD = 'package_event-deal-month-deluxe', 'package_event-deal-goldpass'


def main():
    CAL.configure(['x', '--event=none,labyrinth'])
    # what the editor of an earlier version left in the save
    pr = T.new_profile('stored_passes')
    for loot, n in ((DELUXE, 1), (GOLD, 1), ('resource_gold-pass', 2), ('resource_battle-pass', 1)):
        pr.add_resource(loot, n)
    u0 = pr.d['pilot']['uridium']
    s = T.session(pr)
    try:
        s.reward.login_msgs()
        s.season.ensure()
        assert not [k for k, n in pr.d['other_items'].items() if n and MZ.hidden(k)], pr.d['other_items']
        assert pr.d['pilot']['uridium'] == u0 + 10000                      # the package's uridium
        info = dict([s.reward.deluxe_info()])['MonthlyDeluxeInfoCommand']
        assert info['dayInfoCommand']['isClaimable'] and info['timeInfoCommand']['timeToPassEnd'] > 0
        assert pr.d['season']['gold'] and pr.resource('resource_gold-pass') == 2      # 3 passes: one active, two for the next seasons
        assert pr.d['battle_pass']['purchased'] and pr.resource('resource_battle-pass') == 0
        # a second login gives nothing again
        assert s.shop.rescue_depot() == [] and pr.d['pilot']['uridium'] == u0 + 10000
        assert pr.resource('resource_gold-pass') == 2
    finally:
        s.world.stop()
    # the editor's own path (no passes attached to the shop): opened at once, the rest at the next login
    pr = T.new_profile('editor_passes')
    s = T.session(pr)
    try:
        s.shop.tickets = None
        s.shop.reward(DELUXE, 1)
        assert pr.resource(DELUXE) == 0 and pr.resource('resource_monthly-deluxe') == 1 and not pr.d.get('monthly_deluxe')
        s.reward.login_msgs()
        assert pr.d['monthly_deluxe'] and pr.resource('resource_monthly-deluxe') == 0
        # every package the shop can give leaves nothing unseen in the store
        for loot in MZ.ITEMS['payment_packages']:
            if not loot.startswith('_') and s.shop.contents(loot, 1):
                s.shop.reward(loot, 1)
                assert pr.resource(loot) == 0, loot
                if any(s.shop.unique_loot(g) for g, n in s.shop.contents(loot, 1)):
                    assert s.shop.package_done(loot), loot             # not sold again
        lost = [k for k, n in pr.d['other_items'].items() if n and MZ.hidden(k)]
        assert not lost, lost
    finally:
        s.world.stop()
    # a waiting Gold Pass in a save whose finished quest is gone from the pool
    pr = T.new_profile('stale_quest')
    s = T.session(pr)
    try:
        s.season.ensure()
        pr.d['season'].update(daily=[999999], done=[999999])
        pr.add_resource('resource_gold-pass', 1)
        s.season.ensure()
        assert pr.d['season']['gold'] and 999999 not in pr.d['season']['daily']
    finally:
        s.world.stop()
    # login pop-ups hidden: the Monthly Deluxe data still goes (its window showed BUY NOW), the window stays closed
    old, game.NO_POPUPS = game.NO_POPUPS, True
    try:
        item = {'itemId': 'monthly_deluxe', 'maximized': True}
        out = dict(game.no_popups([('MonthlyDeluxeInfoCommand', {}), ('UILayoutCommand', {'featureBars': [{'featureBarItems': [item]}]})]))
        assert 'MonthlyDeluxeInfoCommand' in out and not item['maximized'], out
    finally:
        game.NO_POPUPS = old
    print('OK: stored passes and packages are opened and activated')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
    sys.stdout.flush()
    os._exit(0)
