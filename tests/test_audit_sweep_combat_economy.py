"""Audit 2026-11-22 SW2 (second wave: combat, economy, P.E.T., social, map layout): the first wave's leftovers in these files.

- alien.expire took the alien off without pet.npc_gone (world.remove_npc); the DMG capsule's weakness outlived an Emperor removed unkilled.
- Ultimate Cloaking sent nothing (client: AbilityStart 103 sound, 0|n|INV|uid|1 cloaks, AbilityStop 103 uncloaks); Citadel Travel now
  uses its own id 107; Super Charge Shot CHSP_UP 147 (Wyvern 149) and its PlayVisualEffect discharge.
- Skylab transport arrival lost what did not fit; Assembly started a production when INV.spend returned None; Astral's rented ship and
  items could be spent (Assembly) or sold; a sold item's per-item records stayed; a won auction lot was dropped with no shop bound; buying
  equipment away from a station still offered auto-equip.
- GM console for the extra local players (admin mode refuses them); GM jump onto gate/mode maps; the mail blacklist by a guest's old id;
  a closed/left private chat room stayed open in every tab (Infinicast ListenTerminate 43); rich-text tags in /create names.
- PvP special-rocket text in the client's language (shop.REASONS).
"""
import copy, json, os, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_sw2_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))

import settings as SET          # noqa: E402
import world as W               # noqa: E402
import shop as SHP              # noqa: E402
import inventory as INV         # noqa: E402
import skylab as SKY            # noqa: E402
import assembly as ASM          # noqa: E402
import auction as AUC           # noqa: E402
import chat                     # noqa: E402
import gm_console as GMC        # noqa: E402
import community as TP          # noqa: E402
import player_combat as PVP     # noqa: E402
import combat_items as CIT      # noqa: E402
import galaxy_gates as GT       # noqa: E402
from player_profile import Profile   # noqa: E402

LASER = 'equipment_weapon_laser_lf-3'


class FakeWorld:
    def __init__(self, docked):
        self.docked = docked

    def in_station(self, now=None):
        return self.docked


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        SET.configure(path=False)
        self.addCleanup(SET.configure, path=False)
        self.p = Profile(path=os.path.join(self.dir, 'pilot.json'))

    def shop(self):
        with open(ROOT / 'server' / 'data' / 'defaults' / 'responses.json', encoding='utf8') as f:
            return SHP.Shop(self.p, copy.deepcopy(json.load(f)), lambda *a: None)


class WorldBase(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.w = W.World(self.p, self.sent.extend, lambda *_: None, 4)
        self.w.hero = W.Mover(5000, 5000)

    def npc(self, kind, x, y):
        n = self.w.spawn_npc_at(kind, x, y)
        n.next_think = 1e18
        return n

    def since(self, name):
        return [f for m, f in self.sent if m == name]

    def legacy(self):
        return [f['message'] for m, f in self.sent if m == 'LegacyModule']

    def ship(self, loot, design=None):
        sid = self.p.add_ship(loot)
        self.p.d['active_ship'] = sid
        if design:
            self.p.ship(sid)['design'] = design


# ------------------------------------------------------------------ combat
class AlienRemoval(WorldBase):
    def test_expire_lets_the_pet_go(self):
        """S2: alien.expire popped the alien without pet.npc_gone (the P.E.T. kept firing at it)."""
        n = self.npc('84', 5300, 5000)
        self.w.visible.add(n.id)
        gone = []
        self.w.pet = SimpleNamespace(npc_gone=lambda i: gone.append(i) or [])
        self.w.alien.expire(n)
        self.assertEqual(gone, [n.id])
        self.assertNotIn(n.id, self.w.npcs)
        self.assertIn({'userId': n.id}, self.since('ShipRemoveCommand'))

    def test_capsule_weakness_lifted_when_the_emperor_leaves_unkilled(self):
        """S3-11: the DMG capsule's weakness (3600 s) was lifted only by on_kill."""
        GT.register_npcs(W.CFG['types'])
        key = next(GT.npc_type('hades', n, i) for n, w in enumerate(GT.GATES['hades']['waves'])
                   for i, a in enumerate(w['alien_spawns']) if a['npc_id'] == 113)
        s = self.npc(key, 5300, 5000)
        self.w.hero_effect('weakness', 3600, 0.1, source='capsule_%d' % s.id)
        self.w.hero_effect('weakness', 3600, 0.1, source='capsule_999999')          # an Emperor already gone
        self.w.alien.capsule_tick(time.time())
        self.assertEqual([e['source'] for e in self.w.hero_effects.get('weakness')], ['capsule_%d' % s.id])
        self.w.npcs.pop(s.id)                                                     # gate teardown: no kill
        self.w.alien.capsule_tick(time.time())
        self.assertFalse(self.w.hero_effects.get('weakness'))


class AbilityVisuals(WorldBase):
    def test_ultimate_cloak_cloaks_and_uncloaks(self):
        self.ship('ship_spearhead')
        self.assertTrue(self.w.abilities.activate('ability_spearhead_ultimate-cloak'))
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityStartCommand')], [103])
        self.assertIn('0|n|INV|%d|1' % self.w.hid, self.legacy())
        self.sent.clear()
        self.w.abilities.end_now('ability_spearhead_ultimate-cloak', time.time())
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityStopCommand')], [103])
        self.assertNotIn('0|n|INV|%d|1' % self.w.hid, self.legacy())

    def test_ultimate_cloak_end_keeps_the_cpu_cloak(self):
        self.ship('ship_spearhead')
        self.w.abilities.activate('ability_spearhead_ultimate-cloak')
        self.p.d['cpu_hidden'] = True
        self.sent.clear()
        self.w.abilities.end_now('ability_spearhead_ultimate-cloak', time.time())
        self.assertIn('0|n|INV|%d|1' % self.w.hid, self.legacy())

    def test_citadel_travel_uses_its_own_id(self):
        self.ship('ship_citadel')
        self.assertTrue(self.w.abilities.activate('ability_citadel_travel'))
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityEffectActivationCommand')], [107])
        self.assertFalse([m for m in self.legacy() if m.startswith('0|n|SD|')])
        self.w.abilities.end_now('ability_citadel_travel', time.time())
        self.assertEqual([f['selectedAbilityId'] for f in self.since('AbilityStopCommand')], [107])

    def charge_shot_plus(self, design=None):
        self.ship('ship_retiarus-plus', design)
        n = self.npc('84', 5200, 5000)
        n.hp = n.d['hp'] = 10 ** 9
        self.w.target = n.id
        self.assertTrue(self.w.abilities.activate('ability_retiarus-plus_chsp'))
        on = [f['modifier'] for f in self.since('VisualModifierCommand') if f['activated']]
        self.w.abilities.charging['ability_retiarus-plus_chsp'] = [n.id, time.time() - 5]
        self.sent.clear()
        self.w.abilities.end_now('ability_retiarus-plus_chsp', time.time())
        return n, on, [(f['visualEffect'], f['activatorId'], f['targetIds']) for f in self.since('PlayVisualEffectCommand')]

    def test_super_charge_shot_visuals(self):
        n, on, fx = self.charge_shot_plus()
        self.assertEqual(on, [147])
        self.assertEqual(fx, [(12, self.w.hid, []), (11, self.w.hid, [n.id]), (13, n.id, [])])
        self.assertEqual([f['modifier'] for f in self.since('VisualModifierCommand')], [147])

    def test_super_charge_shot_wyvern(self):
        n, on, fx = self.charge_shot_plus('ship_retiarus-plus_design_retiarus-plus-wyvern')
        self.assertEqual(on, [149])
        self.assertEqual([v for v, a, t in fx], [15, 14, 16])


class PvpSpecialRocketText(WorldBase):
    def test_text_in_the_clients_language(self):
        other = SimpleNamespace(hid=777, hero_pos=lambda now: (5100, 5000))
        self.p.d['selected']['rocket'] = 'ammunition_specialammo_dcr-250'
        shop = SimpleNamespace(lang=None)
        with patch.object(PVP, 'attack_error', return_value=[]):
            PVP.rocket(self.w, other, time.time())                   # no session (world.lang unbound): English
            self.w.lang = lambda: shop.lang                          # game.start_world's binding; the chat login sets shop.lang later
            PVP.rocket(self.w, other, time.time())
            shop.lang = 'tr'
            PVP.rocket(self.w, other, time.time())
        keys = [f['messageModule']['message']['baseKey'] for f in self.since('MessageCommand')]
        en, tr = SHP.REASONS['special_rocket_pvp']
        self.assertEqual(keys, [en, en, tr])


class JumpCpuFailure(WorldBase):
    def test_failed_map_change_does_not_leave_the_ship_jumping(self):
        """A jump CPU's map change that raised left w.jumping set: no attack, portal or jump ever again (world.jump_done's pattern)."""
        now = time.time()
        it = self.w.items
        it.jump = dict(target=2, time=now - 1, cpu='equipment_extra_cpu_jp-01', start=now, voucher=None, place=self.w.hero_pos(now))
        self.w.last_combat = 0.0

        def boom(*a):
            raise RuntimeError('map change failed')
        self.w.on_jump = boom
        real = SET.get
        with patch.object(CIT.EX, 'use', lambda *a: 0), patch.object(CIT.SET, 'get', lambda k: False if k == 'jump_deviation' else real(k)):
            with self.assertRaises(RuntimeError):
                it.jump_tick(now)
        self.assertFalse(self.w.jumping)


class MigrationWritesSynced(unittest.TestCase):
    def test_rewritten_files_and_backup_are_fsynced(self):
        """save_migration._write replaced the profile without flush+fsync (a power cut could leave an empty profile); the backup ZIP too,
        and an existing ZIP stops every later backup."""
        import save_migration as MIG
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        synced = []
        real = os.fsync
        with patch.object(MIG.os, 'fsync', lambda fd: synced.append(fd) or real(fd)):
            MIG._write(os.path.join(tmp.name, 'pilot.json'), {'a': 1})
            self.assertEqual(len(synced), 1)
            MIG._backup(tmp.name, lambda *a: None, files=['pilot.json'])
            self.assertEqual(len(synced), 2)
        self.assertEqual(MIG._read(os.path.join(tmp.name, 'pilot.json')), {'a': 1})


# ------------------------------------------------------------------ economy
class SkylabArrival(Base):
    def test_nothing_is_lost_when_the_cargo_filled_meanwhile(self):
        s = SKY.Skylab(self.p, log=lambda *a: None)
        ore = next(iter(SKY.CARGO))
        s.st['storage'][ore] = s.capacity(ore)                       # the storage refilled during the flight
        with patch.object(type(self.p), 'cargo_free', lambda self_: 0):
            out = s.deliver({ore: 500})
        self.assertEqual(next(x[1] for x in out if x[0] == '_ores'), {SKY.CARGO[ore]: 500})
        self.assertEqual(s.st['storage'][ore], s.capacity(ore))


class AssemblyAtomic(Base):
    def test_no_production_without_the_ingredients(self):
        a = ASM.Assembly(self.p, log=lambda *a: None)
        key = next(k for k in a.visible() if not a.owns_results(k) and ASM.T[k]['duration_sec'] > 0)
        with patch.object(ASM.INV, 'missing', lambda p, need: {}), patch.object(ASM.INV, 'spend', lambda *a, **k: None):
            a.build({'recipeLootId': key, 'amount': 1})
        self.assertNotIn(key, a.st['production'])


class AstralRented(Base):
    def loan(self, inside=False):
        own = self.p.d['active_ship']
        sid = str(self.p.add_ship('ship_goliath'))
        iid = self.p.new_item(LASER)
        self.p.d.setdefault('pve', {})['astral'] = {'run': dict(sid=sid, items=[], inventory=[iid], inside=inside,
                                                                backup={'active': own})}
        return sid, iid, own

    def test_rented_ship_and_items_are_not_spent(self):
        sid, iid, own = self.loan()
        self.assertNotIn(sid, INV.spare_ships(self.p, 'ship_goliath'))
        self.assertEqual(INV.free_items(self.p, LASER), [])
        self.assertIsNone(INV.spend(self.p, {'ship_goliath': 1}))

    def test_parked_own_ship_is_not_spent_while_inside(self):
        own_loot = self.p.ship()['lootId']
        sid, iid, own = self.loan(inside=True)
        self.p.d['active_ship'] = type(self.p.d['active_ship'])(sid)           # swap_in activated the rented ship
        self.assertNotIn(str(own), INV.spare_ships(self.p, own_loot))

    def test_rented_item_is_not_sold(self):
        sid, iid, own = self.loan()
        out = self.shop().sell({'itemList': [{'itemId': iid, 'quantity': 1}]})
        self.assertEqual(dict(out)['HangarShipSellItemCommand']['resultId'], 0)
        self.assertIn(str(iid), self.p.d['items'])


class SoldItemRecords(Base):
    def test_records_go_with_the_item(self):
        iid = self.p.new_item(LASER)
        for k in INV.ITEM_RECORDS:
            self.p.d.setdefault(k, {})[str(iid)] = 1
        out = self.shop().sell({'itemList': [{'itemId': iid, 'quantity': 1}]})
        self.assertEqual(dict(out)['HangarShipSellItemCommand']['resultId'], 1)
        self.assertEqual([k for k in INV.ITEM_RECORDS if str(iid) in self.p.d.get(k, {})], [])


class BuyAwayFromStation(Base):
    def buy(self, docked):
        shop = self.shop()
        shop.world = lambda: FakeWorld(docked)
        self.p.d['pilot']['credits'] = self.p.d['pilot']['uridium'] = 10 ** 9
        return next(f for n, f in shop.buy(LASER, 1, 'laser', 'laser') if n == 'ShopItemBuyCommand')

    def test_no_auto_equip_question_in_space(self):
        free = self.buy(True)
        if not free['allowAutoEquip']:
            self.skipTest('no free laser slot on the default ship')
        cmd = self.buy(False)
        self.assertEqual((cmd['resultId'], cmd['allowAutoEquip'], cmd['canEquipItemId'], cmd['hintEquipTo']), (1, 0, [], ''))


# ------------------------------------------------------------------ social / GM
class GmConsoleHostOnly(Base):
    def test_extra_local_player_has_no_console(self):
        real = SET.get
        with patch.object(SET, 'get', lambda k: True if k == 'gm_console' else real(k)):
            other = Profile(path=os.path.join(self.dir, 'other.json'))
            with patch.object(TP, 'GAME', SimpleNamespace(PROFILE=self.p)):
                self.assertTrue(GMC.enabled(self.p))
                self.assertFalse(GMC.enabled(other))
            with patch.object(TP, 'GAME', None):
                self.assertTrue(GMC.enabled(other))                  # no server (tests, tools): the profile itself

    def test_jump_to_a_gate_map_is_refused(self):
        moved = []
        sess = SimpleNamespace(shop=SimpleNamespace(lang='en'), profile=None, world=None, change_map=lambda *a, **k: moved.append(a))
        con = GMC.Console(sess, log=lambda text: None)
        out = con.cmd_jump([], {'map': 51})                         # GG Alpha: the client knows it, the server serves it only in its gate
        self.assertEqual(moved, [])
        self.assertTrue(out)
        con.cmd_jump([], {'map': 1})
        self.assertEqual(len(moved), 1)


class MailBlacklistByName(Base):
    def test_guest_with_a_new_id_is_still_blocked(self):
        import mail as PS
        host = Profile(path=os.path.join(self.dir, 'host.json'))
        host.d['pilot'].update(userId=1001, userName='Host')
        guest = Profile(path=os.path.join(self.dir, 'guest.json'))
        guest.d['pilot'].update(userId=5555, userName='Guest')             # joined again: a new id
        PS.Mail(host, lambda t: None)
        host.d['mailer']['blacklist'] = [{'id': 4444, 'name': 'Guest'}]
        k = TP.Person(host, None)
        with patch.object(PS.TP, 'find', lambda name=None, uid=None: k if (name or '').lower() == 'host' else None):
            out = PS.Mail(guest, lambda t: None).send({'recipients': ['Host'], 'subject': 'Hello', 'body': 'Hello there'})
        cmd = dict(out)['UserMessageSendCommand']
        self.assertEqual((cmd['success'], cmd['textCommand']['enumBaseKey']), (False, SHP.BASEKEY['messaging_errorLayer_blacklisted_text']))


class ChatRooms(unittest.TestCase):
    def setUp(self):
        self.c = chat.Chat(log=lambda text: None)
        self.out = {}
        for ep, uid in (('ep1', '1'), ('ep2', '2')):
            conn = chat.Connection(self.c, None, ep)
            self.out[ep] = []
            conn.send = self.out[ep].append
            conn.user = {'id': uid, 'userId': 'P' + uid}
            self.c.conns[ep] = conn

    def room(self):
        a, b = self.c.conns['ep1'], self.c.conns['ep2']
        self.assertIsNone(self.c.room_create(a, 'private_fun', {}))
        self.c.rooms['private_fun']['invited'].add('2')
        self.assertIsNone(self.c.room_join(b, 'private_fun', {}))
        path = self.c.room_path('private_fun')
        a.handlers.add(path)
        b.handlers.add(path)
        for v in self.out.values():
            v.clear()
        return a, b, path

    def terminations(self, ep):
        return [m['data'] for m in self.out[ep] if m.get('t') == chat.T_LISTEN_TERMINATE]

    def test_close_ends_every_members_tab(self):
        a, b, path = self.room()
        self.assertIsNone(self.c.room_close(a, 'private_fun', {}))
        want = [{'paths': [path], 'handlerType': 'Message', 'reason': 'PathDeleted'}]
        self.assertEqual((self.terminations('ep1'), self.terminations('ep2')), (want, want))

    def test_leave_ends_the_leavers_tab(self):
        a, b, path = self.room()
        self.assertIsNone(self.c.room_leave(b, 'private_fun', {}))
        self.assertEqual(self.terminations('ep2'), [{'paths': [path], 'handlerType': 'Message', 'reason': 'UserRemoved'}])
        self.assertEqual(self.terminations('ep1'), [])

    def test_rich_text_room_name_refused(self):
        a = self.c.conns['ep1']
        self.assertEqual(self.c.room_create(a, 'private_<size=300>big', {}), 'invalid room name')
        self.assertNotIn('private_<size=300>big', self.c.rooms)

    def test_reconnect_on_a_new_endpoint(self):
        """Regression check of S8-05: the same user on a new connection while the old one is still open."""
        conn = chat.Connection(self.c, None, 'ep3')
        conn.send = lambda obj: None
        self.c.conns['ep3'] = conn
        self.assertTrue(self.c.authenticate('ep3', {'id': '1', 'userId': 'P1'}, []))


if __name__ == '__main__':
    unittest.main()
