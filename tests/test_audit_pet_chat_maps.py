"""Audit 2026-11-22 S8 (P.E.T., chat, contacts, GM console, map layout/links, shared maps)."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
os.environ.setdefault('OO_LOG_DIR', tempfile.mkdtemp())
import world
import pet
import chat
import contacts as CT
import community as TP
import gm_console as GMC
import shared_maps as OH
from legacy_protocol import legacy
from player_profile import Profile


def profile(tmp, uid=1001, name='Pilot'):
    p = Profile(path=str(Path(tmp) / ('pilot%d.json' % uid)))
    p.d['pilot'].update(userId=uid, userName=name)
    return p


class PetBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.p = profile(tmp.name)
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda text: None, 1)
        self.w.hero = world.Mover(1000, 1000)


class PetWithoutPet(PetBase):
    """K1-S1: PetGearActivationRequest for a profile that has no P.E.T. raised TypeError in launch()."""

    def test_gear_request_without_pet(self):
        pt = pet.Pet(self.p, lambda text: None)
        pt.attach(self.w)
        pt.gear_request({'gearTypeToActivate': {'typeValue': pet.GUARD}, 'optParam': 0})
        self.assertFalse(pt.active)


class PetComboRepairBeam(PetBase):
    """K1-A2: HealBeamCommand has an empty client handler; the beam is AbilityEffectActivationCommand ability 101."""

    def setUp(self):
        super().setUp()
        self.p.d['pet'] = pet.new_pet(self.p)
        self.pt = pet.Pet(self.p, lambda text: None)
        self.w.pet = self.pt
        self.pt.attach(self.w)
        self.pt.launch()
        self.pt.d['gear'] = pet.COMBO_REPAIR
        cfg = dict(hp_sec=10000, extra_fuel=200, duration_sec=5, cooldown_sec=15)
        g = patch.object(pet.Pet, 'gear', lambda s, t: cfg if t == pet.COMBO_REPAIR else {})
        g.start()
        self.addCleanup(g.stop)
        self.p.d['ship'].update(hitPoints=1000, hitMax=200000)
        self.w.last_hurt = 0.0

    def beams(self, now):
        self.sent.clear()
        self.pt.each_second(now)
        self.assertFalse([m for m in self.sent if m[0] == 'HealBeamCommand'])
        return [f for n, f in self.sent if n == 'AbilityEffectActivationCommand']

    def test_beam_once_per_repair_window(self):
        now = time.time()
        b = self.beams(now)
        self.assertEqual(len(b), 1)
        self.assertEqual((b[0]['selectedAbilityId'], b[0]['activatorId'], b[0]['targetIds']), (101, self.pt.pid, [self.w.hid]))
        self.assertEqual(self.beams(now + 1), [])           # same 5 s window: the client's beam lasts 4 s
        self.assertEqual(len(self.beams(now + 21)), 1)      # next window after the 15 s cooldown
        import protocol
        _, name, fields, left, err = protocol.decode_message(protocol.encode_message('AbilityEffectActivationCommand', b[0]))
        self.assertEqual((fields['selectedAbilityId'], fields['targetIds'], err), (101, [self.w.hid], None))


class PetMineOnMapChange(PetBase):
    """A Mega Mine laid on one map went off on the next map (the mine was kept across attach)."""

    def test_mine_dropped_on_map_change(self):
        self.p.d['pet'] = pet.new_pet(self.p)
        pt = pet.Pet(self.p, lambda text: None)
        pt.attach(self.w)
        pt.mine = dict(uid=1, x=5000, y=5000, next=time.time() + 1, left=3, gap=1)
        pt.attach(None)
        self.assertIsNone(pt.mine)


class FakeSock:
    def __init__(self):
        self.out = []

    def sendall(self, data):
        self.out.append(data)

    def shutdown(self, *a):
        pass

    def close(self):
        pass


class ChatEndpointOwner(unittest.TestCase):
    """ChatAuthenticateUserRequest with another player's endpoint id took over that connection (friend server)."""

    def test_endpoint_not_taken_over(self):
        c = chat.Chat(log=lambda text: None)
        conn = chat.Connection(c, FakeSock(), 'ep1')
        c.conns['ep1'] = conn
        self.assertTrue(c.authenticate('ep1', {'id': '1', 'userId': 'Host'}, []))
        self.assertTrue(c.authenticate('ep1', {'id': '1', 'userId': 'Host'}, []))     # same player again (reconnect)
        self.assertFalse(c.authenticate('ep1', {'id': '2', 'userId': 'Guest'}, []))
        self.assertEqual(conn.user['userId'], 'Host')


class Session:
    def __init__(self):
        self.sent = []

    def send(self, msgs, note=None):
        self.sent += msgs


class ContactTips(unittest.TestCase):
    """K2-04: the client's success windows come only from ContactListBlockInvitationsTipsCommand / ContactFriendAcceptTipsCommand."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = TP.Person(profile(tmp.name, 1001, 'Alpha'), Session())
        self.b = TP.Person(profile(tmp.name, 1002, 'Bravo'), Session())
        people = {1001: self.a, 1002: self.b}
        for name, fn in (('all_', lambda: people),
                         ('find', lambda name=None, uid=None: next((k for k in people.values() if k.name.lower() == str(name).lower()), None))):
            m = patch.object(CT.TP, name, fn)
            m.start()
            self.addCleanup(m.stop)
        CT.LAST.clear()

    def test_block_invitations_tips(self):
        out = CT.handle(self.a, 'ContactListBlockInvitationsModule', {'blockAllInvitations': True})
        tips = [f for n, f in out if n == 'ContactListBlockInvitationsTipsCommand']
        self.assertEqual([(t['title']['enumBaseKey'], t['text']['enumBaseKey']) for t in tips], [(169, 170)])
        out = CT.handle(self.a, 'ContactListBlockInvitationsModule', {'blockAllInvitations': False})
        self.assertEqual([f['text']['enumBaseKey'] for n, f in out if n == 'ContactListBlockInvitationsTipsCommand'], [171])
        import protocol
        for n, f in out + [('ContactFriendAcceptTipsCommand', {})]:
            self.assertEqual(protocol.decode_message(protocol.encode_message(n, f))[1], n)

    def test_accept_tips(self):
        CT.handle(self.b, 'ContactRequest', {'contactRequestType': CT.CREATE, 'userName': 'Alpha', 'userId': 0})
        out = CT.handle(self.a, 'ContactRequest', {'contactRequestType': CT.ACCEPT, 'userName': 'Bravo', 'userId': 0})
        self.assertIn('ContactFriendAcceptTipsCommand', [n for n, f in out])
        out = CT.handle(self.a, 'ContactRequest', {'contactRequestType': CT.ACCEPT, 'userName': 'Bravo', 'userId': 0})
        self.assertNotIn('ContactFriendAcceptTipsCommand', [n for n, f in out])       # nothing pending any more


class MailBlacklistName(unittest.TestCase):
    """The blacklist window shows blackNameList: the entry's name was the numeric id."""

    def test_name_of_known_player(self):
        import mail as PS
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        other = TP.Person(profile(tmp.name, 1002, 'Bravo'), None)
        with patch.object(PS.TP, 'find', lambda name=None, uid=None: other if uid == 1002 else None):
            out = PS.Mail(profile(tmp.name, 1001, 'Alpha'), lambda text: None).blacklist('BlackListAddRequest', {'blackUserId': 1002})
        self.assertEqual(out[0][1]['blackNameList'], ['Bravo'])


class GmBookCount(unittest.TestCase):
    """GM console "book": a typed amount created that many separate items (a typo of 10^6 froze the session and bloated the save)."""

    def test_item_amount_capped(self):
        got = []
        shop = type('Shop', (), {'lang': 'en', 'reward': lambda s, l, n: got.append((l, n)) or [], 'money_msgs': lambda s: []})()
        sess = type('S', (), {'shop': shop, 'profile': None, 'world': None})()
        con = GMC.Console(sess, log=lambda text: None)
        con.cmd_book([], {'item': 'equipment_weapon_laser_lf-4', 'amount': 1000000})
        con.cmd_book([], {'item': 'ammunition_laser_ucb-100', 'amount': 1000000})
        self.assertEqual(got, [('equipment_weapon_laser_lf-4', GMC.BOOK_MAX), ('ammunition_laser_ucb-100', 1000000)])


class SharedMegaMine(unittest.TestCase):
    """The P.E.T.'s Mega Mine (hash pmm<id>) and its blast ring were never mirrored to the other players on a shared map."""

    def test_mirrored(self):
        self.assertEqual(OH.uid_list(('AddMineCommand', {'hash': 'pmm158600001'})), [])
        self.assertEqual(OH.uid_list(('RemoveMineCommand', {'hash': 'pmm158600001'})), [])
        self.assertEqual(OH.uid_list(legacy('0|n|PMME|150300012')), [150300012])
        self.assertIsNone(OH.uid_list(('AddMineCommand', {'hash': 'U12_3'})))       # an alien's mine stays local


class PortalFactionPerPlayer(unittest.TestCase):
    """S1 cross-domain: map_world bakes the host's company (PLAYER_FACTION) into the cached 5-X portals; gate_for gives each player their own."""

    def test_two_companies_on_5_2(self):
        import map_links as H
        with patch.object(H, 'PLAYER_FACTION', 1):                  # the host is MMO
            gates = [f for f in H.map_world(92, None)['ready'] if f['_m'] == 'JumpgateCreateCommand']
        own = {g['gateId']: g['only_company'] for g in H.GATES[92] if g.get('only_company')}
        self.assertEqual(sorted(own.values()), [1, 1, 2, 2, 3, 3])     # one per company to 5-3 and to 5-4
        raw = {f['gateId'] for f in gates if f['gateId'] in own and f['showBubble']}
        self.assertEqual({own[i] for i in raw}, {1})               # the cached world: the host's company only
        for fac in (1, 2):                                          # host MMO, guest EIC
            shown = [f for f in (H.gate_for(f, fac) for f in gates) if f['gateId'] in own and f['showBubble']]
            self.assertEqual(sorted(own[f['gateId']] for f in shown), [fac, fac])
            self.assertTrue(all(f['isVisibleOnMinimap'] for f in shown))
        free = [f for f in gates if f['gateId'] not in own]
        self.assertTrue(free and all(H.gate_for(f, 2) is f for f in free))


class LayoutWorldShapes(unittest.TestCase):
    """map_layout.py must load with every map_layout.json patch a world file can carry (import allows /maps/<any text>)."""

    def test_odd_world_patches(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        wf = Path(tmp.name) / 'world.json'
        wf.write_text(json.dumps({'name': 't', 'patches': {'map_layout.json': {
            '/maps/abc': {'safe': [[1000, 1000, 500]]},          # non-numeric map key (imported world code)
            '/maps/1': {'safe': [[2000, 2000, 600]]},            # a map without a standard layout
            '/maps/92': {'safe': [[10500, 6550, 1500]]}}}}), encoding='utf8')    # old file: only the edited keys
        env = dict(os.environ, OO_WORLD=str(wf), OO_SAVE_DIR=tmp.name, OO_LOG_DIR=tmp.name)
        code = ('import sys; sys.path.insert(0, %r); import map_layout as ML, map_links as H; '
                'print(ML.safe_zones(1), ML.safe_zones(92), len(H.GATES[92]))' % str(ROOT / 'server'))
        r = subprocess.run([sys.executable, '-I', '-c', code], env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertIn('[[2000, 2000, 600]] [[10500, 6550, 1500]]', r.stdout)


if __name__ == '__main__':
    unittest.main()
