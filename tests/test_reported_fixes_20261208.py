"""Bugs reported in PR #49, written on our own (2026-12-08): fake contact ids inside int32, shop rows made from a template without the
template's limit, the hero's own cloak, the login's ship values, the Shop Discount resent while the game is open, Season Pass data with
pop-ups hidden, Energy Leech's heal number and the save editor's per-item records. (Mines and the nano hull: test_mine_mechanics.)"""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
TMP = tempfile.mkdtemp(prefix='oo_reported_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL  # noqa: E402
CAL.configure(['x', '--event=none'])
import contacts               # noqa: E402
import inventory as INV       # noqa: E402
import shop                   # noqa: E402
import technology as TECH     # noqa: E402
import upgrades as UPG        # noqa: E402
import save_editor as SE      # noqa: E402
from player_profile import Profile   # noqa: E402
from world import World       # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))

    def first(self, name):
        return next((f for n, f in self.msgs if n == name), None)


def profile(name):
    return Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))


class Login(unittest.TestCase):
    """One login of a profile whose stored speed is stale, with pop-ups hidden."""
    @classmethod
    def setUpClass(cls):
        pr = profile('login')
        pr.d['position'].update(mapId=5, x=19000, y=2000)
        pr.d['ship']['speed'] = 1                       # stored by an older session (the panel's multipliers changed since)
        game.PROFILE = cls.pr = pr
        cls.no_popups, game.NO_POPUPS = game.NO_POPUPS, True
        cls.sock = FakeSock()
        cls.s = game.Session(cls.sock, ('test', 0))
        cls.s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
        cls.s.on_packet('LoginRequest', 7, {}, None)

    @classmethod
    def tearDownClass(cls):
        game.NO_POPUPS = cls.no_popups
        if cls.s.world:
            cls.s.world.running = False

    def test_login_sends_todays_speed_not_the_stored_one(self):
        speed = self.s.shop.stats()['speed']
        self.assertNotEqual(speed, 1)
        self.assertEqual(self.pr.d['ship']['speed'], speed)
        self.assertEqual(self.sock.first('ShipInitializationCommand')['speed'], speed)

    def test_season_pass_data_goes_with_popups_hidden_without_opening_the_window(self):
        status = self.sock.first('SeasonPassStatusCommand')
        self.assertIsNotNone(status)
        self.assertFalse(status['showTips'])
        self.assertIsNotNone(self.sock.first('SeasonPassRewardInfoCommand'))
        self.assertIsNotNone(self.sock.first('SeasonPassMissionInfoCommand'))

    def test_shop_rows_made_from_a_template_have_no_limit(self):
        rows = [x for extra in shop.ITEMS['extra_shop'].values() if isinstance(extra, list) for x in extra
                if x['lootId'] in self.s.shop.catalog and x.get('template')]
        limited = [x for x in rows if self.s.shop.catalog[x['template']].get('limitMax')]
        self.assertTrue(limited, 'no row made from a limited template (Luminaflux): the test checks nothing')
        for x in rows + [{'lootId': shop.PET_FUEL}]:
            it = self.s.shop.catalog[x['lootId']]
            self.assertEqual((it['limitType'], it['limitMax'], it['limitAmount'], it['expiresSeconds']), (0, 0, 0, 0), x['lootId'])


class PopupFilter(unittest.TestCase):
    def setUp(self):
        self.old, game.NO_POPUPS = game.NO_POPUPS, True

    def tearDown(self):
        game.NO_POPUPS = self.old

    def test_map_change_still_leaves_season_pass_out(self):
        names = [n for n, f in game.login_batch('entry', first=False, profile=profile('popups'))]
        for n in game.SEASON_DATA:
            self.assertNotIn(n, names)

    def test_only_show_tips_is_cleared(self):
        out = dict(game.no_popups([('SeasonPassStatusCommand', {'showTips': True, 'seasonName': 'S'}),
                                   ('SeasonPassMissionInfoCommand', {}), ('DailyLoginRewardDayCommand', {})]))
        self.assertEqual(out['SeasonPassStatusCommand'], {'showTips': False, 'seasonName': 'S'})
        self.assertIn('SeasonPassMissionInfoCommand', out)
        self.assertNotIn('DailyLoginRewardDayCommand', out)


class Small(unittest.TestCase):
    def test_fake_contact_ids_between_bots_and_guests_inside_int32(self):
        for name in ('a', 'Zed', 'someone_not_here', 'ᵀᴹ', 'x' * 20):
            i = contacts.fake_id(name)
            self.assertTrue(1900000000 <= i < 2000000000 < 2 ** 31, (name, i))
        self.assertEqual(contacts.fake_id('Zed'), contacts.fake_id('zed'))

    def test_own_ship_starts_cloaked_with_the_cloaking_cpu(self):
        pr = profile('cloak')
        self.assertFalse(pr.ship_init()['cloaked'])
        pr.d['cpu_hidden'] = True
        self.assertTrue(pr.cloaked())
        self.assertTrue(pr.ship_init()['cloaked'])

    def test_shop_discount_change_is_resent_once(self):
        rate, sent = [0.05], []
        u = UPG.Upgrade(profile('discount'), log=lambda t: None)
        u.m = SimpleNamespace(discount=lambda: rate[0], count_msgs=lambda: [])
        u.send = sent.extend
        u.refresh = lambda: ('RecipeList', {})        # the open Upgrade tab draws the new cost only from a new recipe list
        now = time.time()
        u.tick(now)
        self.assertEqual([f for n, f in sent if n == 'UserInventoryModule'], [])      # the login sent the current one
        rate[0] = 0.30                                                                  # Shop Discount won while playing
        u.tick(now + 1)
        u.tick(now + 2)
        mods = [f for n, f in sent if n == 'UserInventoryModule']
        self.assertEqual([f['activePremiumDiscount'] for f in mods], [30])
        rate[0] = 0.05                                                                  # it ran out
        u.tick(now + 3)
        self.assertEqual([f['activePremiumDiscount'] for n, f in sent if n == 'UserInventoryModule'], [30, 5])
        self.assertEqual([n for n, f in sent].count('RecipeList'), 2)

    def test_energy_leech_shows_the_green_number(self):
        pr = profile('leech')
        g = pr.d['ship']
        g.update(hitPoints=50000, hitMax=100000)
        TECH.state(pr)['tech_energy-leech'] = {'end_time': time.time() + 100}
        sent = []
        w = SimpleNamespace(p=pr, map_id='1', hid=7, send=sent.extend, hp_msg=lambda: ('HitpointInfoCommand', {}))
        w.heal_msgs = lambda hp0=None, sh0=None: World.heal_msgs(w, hp0, sh0)
        t = TECH.Technology(w)
        t.leech('ammunition_laser_ucb-100', 10000)
        heal = [f['message'] for n, f in sent if n == 'LegacyModule']
        self.assertEqual(heal, ['0|A|HL|7|7|HPT|51000|1000'])
        sent.clear()
        g['hitPoints'] = 100000
        t.leech('ammunition_laser_ucb-100', 10000)                                      # full: no gain, no number
        self.assertEqual(sent, [])

    def test_save_editor_delete_and_copy_use_every_item_record(self):
        pr = profile('editor')
        iid = str(pr.new_item('equipment_weapon_laser_lf-3'))
        for k in INV.ITEM_RECORDS:
            pr.d.setdefault(k, {})[iid] = {'mark': k}
        new = str(SE._clone(pr, iid))
        for k in INV.ITEM_RECORDS:
            self.assertEqual(pr.d[k].get(new), {'mark': k}, k)
        SE.op_delete(pr, None, {'items': [iid]})
        for k in INV.ITEM_RECORDS:
            self.assertNotIn(iid, pr.d[k], k)

    def test_bot_names_avoid_glyphs_no_client_font_has(self):
        import random
        from bot import name_style as NS
        r = random.Random(7)
        names = [NS.decorate(n, r, lang) for n in ('FastSniper', 'DarkHunter_77', 'StarFox') for lang in NS.STYLE_RATE for _ in range(40)]
        self.assertFalse([n for n in names if set(n) & {'ꜰ', 'ꜱ'}])
        self.assertEqual(NS.plain('ꜱᴛᴀʀꜰᴏx'), NS.plain("starfox"))


if __name__ == '__main__':
    unittest.main()
