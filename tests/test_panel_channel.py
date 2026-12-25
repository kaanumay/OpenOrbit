"""The panel's in-game shop channel (server/panel_channel.py).

The panel reads the shop and buys through the game server while the game runs: requests need the per-run key, the list is the
one the client sees and a purchase goes through the same request path as the client's, so its replies also reach the client.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from player_profile import Profile
from shop import Shop
from skylab import Skylab
from auction import Auction
from assembly import Assembly
from achievement import Achievements, ACH
import inventory
import upgrades
import auction
from unittest import mock
import panel_channel


class FakeSession:
    """Mirrors game.Session's shop and Skylab routing: on_packet -> Magaza.handle / Skylab.handle -> send."""

    def __init__(self, profile, shop):
        self.profile, self.shop = profile, shop
        self.skylab = Skylab(profile, lambda *args: None)
        self.skylab.m = shop
        self.social = types.SimpleNamespace(auction=Auction(profile, lambda *args: None))
        self.social.auction.m = shop
        self.assembly = Assembly(profile, lambda *args: None)
        self.assembly.m = shop
        self.achievement = Achievements(profile, lambda *args: None)
        self.achievement.send = self.send
        self.packet_lock = threading.Lock()
        self.sent = []

    def send(self, msgs, note=None, quiet=False):
        self.sent.extend(msgs)

    def on_packet(self, name, mid, fields, err):
        if self.shop.handles(name, fields):
            self.send(self.shop.handle(name, fields) or [])
        elif name == 'HangarShipChangeShipModelRequest':                   # game.Session routes these outside Magaza.handle
            self.send(self.shop.change_model(fields)[0])
        elif name == 'HangarShipAutoBuyCpuAmmoRequest':
            self.send(self.shop.auto_buy_ammo(fields))
        elif name == 'LegacyModule' and fields['message'].startswith('S|CFG|'):
            self.send(self.shop.switch_config(fields['message'].split('|')[2]))
        elif name in auction.REQUESTS:
            self.send(self.social.auction.handle(name, fields))
        elif name.startswith('Skylab'):
            self.send(self.skylab.handle(name, fields) or [])
        elif name.startswith('Assembly'):
            self.send(self.assembly.handle(name, fields) or [])


class PanelChannel(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = Profile(path=str(Path(temporary.name) / 'profile.json'))
        with (ROOT / 'server/data/defaults/responses.json').open(encoding='utf8') as stream:
            replies = json.load(stream)
        self.session = FakeSession(self.profile, Shop(self.profile, copy.deepcopy(replies), lambda *args: None))
        self.game = types.SimpleNamespace(CURRENT=self.session)
        port, panel_channel.PORT = panel_channel.PORT, 0              # any free port: a running game server may hold the real one
        self.addCleanup(setattr, panel_channel, 'PORT', port)
        server = panel_channel.start(self.game, temporary.name, lambda *args: None)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with open(Path(temporary.name) / 'panel_channel.json', encoding='utf8') as stream:
            self.channel = json.load(stream)

    def call(self, path, body=None, key=True):
        request = urllib.request.Request('http://127.0.0.1:%d%s' % (self.channel['port'], path),
                                         data=None if body is None else json.dumps(body).encode('utf8'),
                                         headers={'X-Anahtar': self.channel['key'] if key else 'x'})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def test_requires_key(self):
        self.assertEqual(self.call('/shop', key=False)[0], 403)

    def test_not_logged_in(self):
        self.game.CURRENT = None
        self.assertEqual(self.call('/shop')[0], 409)

    def test_shop_list_is_the_clients(self):
        code, shop = self.call('/shop')
        self.assertEqual(code, 200)
        self.assertEqual(shop['categories'][0], 'ship')                     # the client's tab order (promptList)
        self.assertEqual(shop['credits'], self.profile.d['pilot']['credits'])
        listed = self.session.shop.shop_list('laser')[1]['itemList']
        self.assertEqual([it['lootId'] for it in shop['items']['laser']], [it['lootId'] for it in listed])

    def test_buy_goes_through_the_client_path(self):
        loot = 'ammunition_laser_lcb-10'
        currency, unit = self.session.shop.buy_price(loot)
        self.profile.d['pilot'][currency] = 10 ** 9
        code, out = self.call('/shop/buy', {'lootId': loot, 'category': 'ammunition', 'amount': 1000})
        self.assertEqual(code, 200)
        self.assertTrue(out['done'], out)
        self.assertLess(self.profile.d['pilot'][currency], 10 ** 9)
        self.assertIn('ShopItemBuyCommand', [m[0] for m in self.session.sent if isinstance(m, tuple)])   # the client got the reply
        self.assertNotIn('send', vars(self.session))                         # capture removed

    def test_buy_without_money(self):
        loot = next(it['lootId'] for it in self.session.shop.shop_list('laser')[1]['itemList'] if self.session.shop.buy_price(it['lootId']))
        currency, unit = self.session.shop.buy_price(loot)
        self.profile.d['pilot'][currency] = 0
        code, out = self.call('/shop/buy', {'lootId': loot, 'category': 'laser', 'amount': 1})
        self.assertEqual(code, 200)
        self.assertFalse(out['done'])
        self.assertEqual(out['error'], 'not_enough_' + currency)

    def test_hangar_equip_and_unequip(self):
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        ship = self.profile.d['active_ship']
        code, hangar = self.call('/hangar')
        self.assertEqual(code, 200)
        self.assertEqual(hangar['ship'], ship)
        self.assertIn('laser', hangar['slots'])
        self.assertIn(laser, [e['id'] for e in hangar['inventory']])
        code, out = self.call('/hangar/move', {'ship': ship, 'config': 2, 'item': laser, 'direction': 'equip'})
        self.assertTrue(out['done'], out)
        self.assertIn(laser, self.profile.config(2).get('laser', []))
        self.assertIn('HangarShipMoveItemsCommand', [m[0] for m in self.session.sent if isinstance(m, tuple)])
        hangar = self.call('/hangar?ship=' + ship)[1]
        self.assertIn(laser, [e['id'] for e in hangar['configs']['2']['laser']['items']])
        self.assertNotIn(laser, [e['id'] for e in hangar['inventory'] if not e.get('configs')])   # listed as equipped, not free
        code, out = self.call('/hangar/move', {'ship': ship, 'config': 2, 'item': laser, 'direction': 'kick'})
        self.assertTrue(out['done'], out)
        self.assertNotIn(laser, self.profile.config(2).get('laser', []))

    def test_skylab_view_and_upgrade(self):
        code, lab = self.call('/skylab')
        self.assertEqual(code, 200)
        self.assertEqual(len(lab['modules']), 12)
        self.assertEqual(len(lab['storage']), 8)
        self.profile.d['pilot']['credits'] = 0
        out = self.call('/skylab/action', {'module': 'BASE_MODULE', 'operation': 'upgrade'})[1]
        self.assertFalse(out['done'])
        self.assertEqual(out['errors'], ['skylab_message_upgrade_credits'])
        self.profile.d['pilot']['credits'] = 10 ** 9
        for ore in ('1', '2', '3'):
            self.session.skylab.st['storage'][ore] = 10 ** 6
        out = self.call('/skylab/action', {'module': 'BASE_MODULE', 'operation': 'upgrade'})[1]
        self.assertTrue(out['done'], out)
        self.assertEqual(out['achievements'], ['skylab_message_upgrade_success'])
        base = next(m for m in self.call('/skylab')[1]['modules'] if m['id'] == 'BASE_MODULE')
        self.assertIsNotNone(base['remaining'])                                   # upgrade running
        self.assertIn('SkylabUnifiedReceiptCommand', [m[0] for m in self.session.sent if isinstance(m, tuple)])

    def test_achievements(self):
        self.session.achievement.event('box', tip='BONUS_BOX')
        row = lambda aid: next(r for r in self.call('/achievements')[1]['rows'] if r['id'] == aid)
        aid = 'achievement_collect_bonusboxes'
        first = ACH[aid]['levels'][0]
        r = row(aid)
        self.assertEqual((r['level'], r['score'], r['state']), (0, 1, 'open'))
        self.assertEqual((r['levels'][0]['target'], r['levels'][0]['points']), (first['value'], first['points']))
        for _ in range(first['value'] - 1):
            self.session.achievement.event('box', tip='BONUS_BOX')
        self.assertEqual(row(aid)['level'], 1)
        self.assertEqual(row('achievement_misc_legacy_cosmicadmiral')['state'], 'none')           # no condition in the client's data
        self.assertEqual(row('achievement_event_winterevent2011-quests')['state'], 'event')       # its event is not running
        ids = {r['id'] for r in self.call('/achievements')[1]['rows']}
        self.assertEqual(ids, {k for k, a in ACH.items() if a['enabled']})

    def test_achievement_asking_for_a_part_of_a_set(self):
        aid = 'achievement_event_winterevent2013-quests-31'              # the client's XML: CheckSet match ATLEAST value 31, 62 quests
        c = ACH[aid]['levels'][0]
        ach = self.session.achievement
        self.assertEqual(next(r for r in self.call('/achievements')[1]['rows'] if r['id'] == aid)['levels'][0]['target'], 31)
        sets = self.profile.d['achievements']['set']
        sets[aid] = c['set'][:30]
        self.assertFalse(ach.met(aid, c))
        sets[aid] = c['set'][:31]
        self.assertTrue(ach.met(aid, c))
        whole = ACH['achievement_discover_homemaps']['levels'][0]        # match ALL
        self.assertFalse(ach.met('achievement_discover_homemaps', whole))

    def test_achievement_without_levels_left(self):
        aid = 'achievement_collect_bonusboxes'
        self.session.achievement.level(aid)
        self.profile.d['achievements']['level'][aid] = len(ACH[aid]['levels'])
        r = next(r for r in self.call('/achievements')[1]['rows'] if r['id'] == aid)
        self.assertEqual((r['level'], r['score']), (len(ACH[aid]['levels']), None))

    def test_achievement_title(self):
        title = 'title_achievement_collect_bonusboxes-1'
        self.assertEqual(self.call('/achievements/title', {'title': title})[1], {'done': False})               # not earned
        self.profile.d['achievements']['titles'].append(title)
        self.session.sent.clear()
        self.assertEqual(self.call('/achievements/title', {'title': title})[1], {'done': True})
        out = self.call('/achievements')[1]
        self.assertEqual((out['titles'], out['title']), ([title], title))
        self.assertIn('|%s' % title, str(self.session.sent))                                      # 0|n|t|<user>|<id>|<key>: the ship's title
        self.assertEqual(self.call('/achievements/title', {'title': None})[1], {'done': True})
        self.assertIsNone(self.call('/achievements')[1]['title'])
        self.assertIn('0|n|trm|', str(self.session.sent))
        # an AchievementListCommand the client did not ask for crashes it while its pilot page has never been opened (achievement.advance)
        self.assertNotIn('AchievementListCommand', str(self.session.sent))

    def test_drone_equip_and_ship_look(self):
        self.profile.d['pilot']['credits'] = 10 ** 9
        self.assertTrue(self.call('/shop/buy', {'lootId': 'drone_flax', 'category': 'drone', 'amount': 1})[1]['done'])
        drone = self.profile.d['drones'][-1]['uid']
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        ship = self.profile.d['active_ship']
        hangar = self.call('/hangar')[1]
        self.assertIn(drone, [d['id'] for d in hangar['drones']['1']])
        self.assertIn('drone', next(e for e in hangar['inventory'] if e['id'] == laser)['targets'])
        out = self.call('/hangar/move', {'ship': ship, 'config': 1, 'item': laser, 'direction': 'equip', 'target': 'drone', 'drone': drone})[1]
        self.assertTrue(out['done'], out)
        self.assertIn(laser, self.profile.drone_config(1).get(str(drone), []))
        out = self.call('/hangar/move', {'ship': ship, 'config': 1, 'item': laser, 'direction': 'kick', 'target': 'drone', 'drone': drone})[1]
        self.assertTrue(out['done'], out)
        self.assertNotIn(laser, self.profile.drone_config(1).get(str(drone), []))
        look = self.profile.ship()['lootId'] + '_design_test'
        self.profile.ship().setdefault('designs', []).append(look)
        self.assertIn(look, self.call('/hangar')[1]['designs'])
        self.assertTrue(self.call('/hangar/design', {'ship': ship, 'lootId': look})[1]['done'])
        self.assertEqual(self.profile.ship_look(), look)
        self.assertFalse(self.call('/hangar/design', {'ship': ship, 'lootId': 'ship_x_design_y'})[1]['done'])

    def test_skylab_robot(self):
        collector = next(m for m in self.call('/skylab')[1]['modules'] if m['robot'] and m['level'] > 0)
        self.profile.d['pilot']['credits'] = 0
        out = self.call('/skylab/robot', {'module': collector['id'], 'tip': 1})[1]
        self.assertEqual(out, {'done': False, 'errors': ['skylab_message_upgrade_credits']})
        self.profile.d['pilot']['credits'] = 10 ** 6
        self.assertTrue(self.call('/skylab/robot', {'module': collector['id'], 'tip': 1})[1]['done'])
        after = next(m for m in self.call('/skylab')[1]['modules'] if m['id'] == collector['id'])
        self.assertEqual(after['robot']['enabled'], collector['robot']['enabled'] + 1)

    def test_equipment_changes_only_in_safe_zone(self):
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        ship = self.profile.d['active_ship']
        self.session.world = types.SimpleNamespace(in_station=lambda: False)        # in space
        self.assertFalse(self.call('/hangar')[1]['in_station'])
        out = self.call('/hangar/move', {'ship': ship, 'config': 1, 'item': laser, 'direction': 'equip'})[1]
        self.assertEqual(out, {'done': False, 'error': 'station'})
        self.assertNotIn(laser, self.profile.config(1).get('laser', []))
        for operation in ('clean_up', 'load', 'import_action', 'drone_sell'):
            self.assertEqual(self.call('/hangar/action', {'operation': operation, 'ship': ship})[1]['error'], 'station')
        self.assertEqual(self.call('/hangar/design', {'ship': ship, 'lootId': self.profile.ship()['lootId']})[1]['error'], 'station')
        self.assertTrue(self.call('/hangar/action', {'operation': 'save', 'ship': ship})[1]['done'])      # no equipment change
        self.session.world = types.SimpleNamespace(in_station=lambda: True)
        self.assertTrue(self.call('/hangar/move', {'ship': ship, 'config': 1, 'item': laser, 'direction': 'equip'})[1]['done'])

    def test_config_save_clear_load_and_switch(self):
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        ship = self.profile.d['active_ship']
        self.call('/hangar/move', {'ship': ship, 'config': 2, 'item': laser, 'direction': 'equip'})
        self.assertTrue(self.call('/hangar/action', {'operation': 'save', 'ship': ship})[1]['done'])
        self.assertTrue(self.call('/hangar/action', {'operation': 'clean_up', 'ship': ship, 'config': 2})[1]['done'])
        self.assertNotIn(laser, self.profile.config(2).get('laser', []))
        self.assertTrue(next(g for g in self.call('/hangar')[1]['ships'] if g['id'] == ship)['registered'])
        self.assertTrue(self.call('/hangar/action', {'operation': 'load', 'ship': ship})[1]['done'])
        self.assertIn(laser, self.profile.config(2).get('laser', []))
        self.assertTrue(self.call('/hangar/action', {'operation': 'config', 'config': 2})[1]['done'])
        self.assertEqual(str(self.profile.ship()['active_config']), '2')

    def test_sell_and_favourite(self):
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        item = next(e for e in self.call('/hangar')[1]['inventory'] if e['id'] == laser)
        currency, value = item['selling']
        before = self.profile.d['pilot'][currency]
        self.assertTrue(self.call('/hangar/action', {'operation': 'sell', 'items': [laser]})[1]['done'])
        self.assertNotIn(str(laser), self.profile.d['items'])
        self.assertEqual(self.profile.d['pilot'][currency], before + value)
        ship = self.profile.d['active_ship']
        self.assertTrue(self.call('/hangar/action', {'operation': 'favorite', 'ship': ship, 'favorite': True})[1]['done'])
        self.assertTrue(self.profile.ship()['favorite'])

    def upgradable(self, *ids):
        entries = {e['id']: e for e in self.call('/assembly')[1]['items'] if e['kind'] == 'item'}
        return [entries[i] for i in ids]

    def test_assembly_upgrades_several_items_in_space(self):
        lasers = [self.profile.new_item('equipment_weapon_laser_lf-4') for _ in range(3)]
        self.profile.d.setdefault('upgrade_level', {})[str(lasers[1])] = 2
        self.profile.d['upgrade_level'][str(lasers[2])] = 5                          # already above the target: left out
        self.session.world = types.SimpleNamespace(in_station=lambda: False)
        key = self.upgradable(lasers[0])[0]['key']
        request = {'items': [[key, i] for i in lasers + lasers[:1]], 'level': 3}      # one sent twice counts once
        up = self.session.assembly.up
        need = {}
        for start, n in ((0, 3), (2, 1)):
            for loot, amount in up.cost(key, start, n)[0].items():
                need[loot] = need.get(loot, 0) + amount
        self.profile.d['pilot']['uridium'] = 0
        quote = self.call('/assembly/quote', request)[1]
        self.assertEqual((quote['count'], quote['need']), (2, need))
        self.assertIn('currency_uridium', quote['missing'])
        running = dict(up.st)
        self.assertEqual(self.call('/assembly/upgrade', request)[1], {'done': False, 'count': 0, 'error': 'assembly_materials'})
        self.assertEqual(up.st, running)                                             # all or none

        self.profile.d['pilot'].update(uridium=10 ** 7, credits=10 ** 9)
        for loot in need:
            if not loot.startswith('currency_'):
                self.profile.add_resource(loot, 10 ** 6)
        before = {loot: inventory.count(self.profile, loot) for loot in need}
        self.session.sent.clear()
        with patch.object(inventory, 'spend', wraps=inventory.spend) as spend:
            self.assertEqual(self.call('/assembly/upgrade', request)[1], {'done': True, 'count': 2, 'error': None})
            spend.assert_called_once()
            self.assertEqual(spend.call_args.args[1], need)
        self.assertEqual({loot: before[loot] - inventory.count(self.profile, loot) for loot in need}, need)
        self.assertEqual([m[0] for m in self.session.sent].count('AssemblyRecipeContentModule'), 1)      # the client redraws once
        self.assertEqual([e['target'] for e in self.upgradable(*lasers)], [3, 3, None])
        self.assertEqual(self.call('/assembly/upgrade', request)[1]['error'], 'assembly_nothing')         # running ones are not started again

        self.assertEqual(self.call('/assembly/collect', request)[1], {'done': False, 'count': 0})         # not finished yet
        for build in up.st.values():
            build['end_time'] = 0
        self.assertEqual(self.call('/assembly/collect', request)[1], {'done': True, 'count': 2})
        self.assertEqual([e['level'] for e in self.upgradable(*lasers)], [3, 3, 5])

    def test_assembly_caps_the_level_and_lists_drones(self):
        laser = self.profile.new_item('equipment_weapon_laser_lf-4')
        entry = self.upgradable(laser)[0]
        plan = self.session.assembly.up.plan([(entry['key'], laser)], 99)
        self.assertEqual(plan['rows'], [(entry['key'], laser, 0, entry['max_level'], plan['seconds'])])
        drone = self.profile.add_drone('drone_iris')
        self.assertEqual([(e['id'], e['key']) for e in self.call('/assembly')[1]['items'] if e['kind'] == 'drone'], [(drone, upgrades.UP_OF['drone_iris'])])
        self.assertEqual(self.call('/assembly/quote', {'items': [1], 'level': 1})[0], 400)

    def test_auto_buy_cpu_ammo(self):
        cpu = self.profile.new_item('equipment_extra_cpu_alb-x')
        self.call('/hangar/move', {'ship': self.profile.d['active_ship'], 'config': self.profile.active_config, 'item': cpu, 'direction': 'equip'})
        self.profile.sync_equipment()
        entry = next(c for c in self.call('/hangar')[1]['cpus'] if c['lootId'] == 'equipment_extra_cpu_alb-x')
        ammo = entry['options'][-1]
        self.assertTrue(self.call('/hangar/action', {'operation': 'cpu_ammo', 'item': cpu, 'ammunition': ammo})[1]['done'])
        self.assertEqual(self.profile.d['auto_buy_ammo']['equipment_extra_cpu_alb-x'], ammo)

    def test_auction_bid_and_bid_on_all(self):
        self.profile.d['pilot']['credits'] = 10 ** 9
        lots = self.call('/auction')[1]['lots']
        lot = lots[0]
        self.assertEqual(lot['next'], auction.D['min_bid'])
        self.assertFalse(self.call('/auction/bid', {'type': lot['type'], 'loot': lot['loot'], 'price': 1})[1]['done'])
        self.assertTrue(self.call('/auction/bid', {'type': lot['type'], 'loot': lot['loot'], 'price': lot['next']})[1]['done'])
        self.assertTrue(next(l for l in self.call('/auction')[1]['lots'] if l['loot'] == lot['loot'] and l['type'] == lot['type'])['leading'])
        out = self.call('/auction/all', {'lots': [[l['type'], l['loot']] for l in lots[:4]]})[1]
        self.assertEqual(out['given'], 3)                                   # the first lot is already leading
        self.assertEqual(out['amount'], 3 * auction.D['min_bid'])

    def test_auction_auto_bid_and_alarms(self):
        self.profile.d['pilot']['credits'] = 10 ** 9
        auc = self.session.social.auction
        lot = self.call('/auction')[1]['lots'][0]
        key = lot['type'] + '|' + lot['loot']
        self.assertTrue(self.call('/auction/auto', {'type': lot['type'], 'loot': lot['loot'], 'maximum': 50000})[1]['done'])
        self.assertTrue(self.call('/auction/alarm', {'type': lot['type'], 'loot': lot['loot'], 'when_outbid': True, 'min': 10080})[1]['done'])
        msgs = auc.auto()
        self.assertEqual(auc.d['bids'][key]['bid'], auction.D['min_bid'])     # auto-bid placed
        self.assertIn('MessageCommand', [m[0] for m in msgs])                               # the end-of-period alarm
        self.assertEqual({o['tip'] for o in auc.d['events']}, {'auto_bid', 'ending'})
        self.assertFalse([m for m in auc.auto() if m[0] == 'MessageCommand'])                  # the alarm fires once per period
        with mock.patch.object(auction, 'rival', lambda *a, **k: (70000, 'Rival', 1)):
            auc.settle()                                                                      # outbid: refund and alarm
            self.assertNotIn(key, auc.d['bids'])
            self.assertEqual(auc.d['events'][0]['tip'], 'outbid')
            auc.auto()                                                                         # 80,000 needed, limit 50,000
            self.assertEqual(auc.d['events'][0]['tip'], 'auto_limit')
        events = self.call('/auction/events?last=%d' % auc.d['events'][1]['no'])[1]['events']
        self.assertEqual([o['tip'] for o in events], ['auto_limit'])
        self.call('/auction/auto', {'type': lot['type'], 'loot': lot['loot'], 'maximum': 0})
        self.assertNotIn(key, auc.d['auto'])

    def test_skylab_rejects_unknown_action(self):
        self.assertEqual(self.call('/skylab/action', {'module': 'BASE_MODULE', 'operation': 'x'})[0], 400)


if __name__ == '__main__':
    unittest.main()
