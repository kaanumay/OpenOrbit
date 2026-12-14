"""Stations the extra client (the guest) built in single player pass to the shared record in multi-session (player report 2026-10-30:
opening the save as a server showed 2 bases, opening it on the extra client showed none)."""
import copy, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs
import clan as KL
from player_profile import Profile

CID = 987654


class GuestStations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Profile(path=str(Path(tmp.name) / 'host.json'))
        self.host.d['cbs'] = {'shared': True, 'asteroids': {}, 'modules': {}}
        self.guest = Profile(path=str(Path(tmp.name) / 'guest.json'))
        self.guest.d['pilot'].update(clanId=CID, userName='Misafir')
        hull = dict(loot='module_hull', level=0, hp=100, shield=50)
        self.guest.d['cbs'] = {'order': 2, 'modules': {'157500001': dict(hull), '157500002': dict(hull)}, 'asteroids': {
            '5': dict(state='built', owner='player', slots={'0': {'iid': 157500001}}),
            '6': dict(state='built', owner='rival', slots={'2': dict(hull)})}}
        self.c = cbs.Cbs(self.guest, None, lambda _: None)
        clan = {'id': CID, 'name': 'Klan', 'members': {KL.name(self.guest): {}}}
        for p in (patch.object(cbs, 'shared', return_value=self.host), patch.dict(KL.CLANS, {CID: clan})):
            p.start()
            self.addCleanup(p.stop)

    def test_guest_station_moves_to_the_shared_record(self):
        a = self.c.asteroids['5']
        y = a['slots']['0']
        self.assertEqual((a['state'], a['clan'], y['owner'], y['module']['loot']), ('built', CID, KL.name(self.guest), 'module_hull'))
        self.assertGreaterEqual(y['iid'], cbs.SHARED_ITEM)
        self.assertNotIn('5', self.guest.d['cbs']['asteroids'])
        self.assertNotIn('157500001', self.guest.d['cbs']['modules'])
        self.assertIn('6', self.guest.d['cbs']['asteroids'])          # the rival record is not carried over
        self.assertTrue(self.c.mine(a))

    def test_occupied_shared_asteroid_keeps_the_guest_modules_in_inventory(self):
        taken = dict(state='built', owner='player', clan=1, slots={'0': {'iid': cbs.SHARED_ITEM + 1}})
        self.host.d['cbs']['asteroids']['5'] = copy.deepcopy(taken)
        self.assertEqual(self.c.asteroids['5'], taken)
        self.assertNotIn('5', self.guest.d['cbs']['asteroids'])
        self.assertIn('157500001', self.guest.d['cbs']['modules'])
        self.assertIsNone(self.c.where(157500001))                       # can be attached again

    def test_without_clan_the_station_waits(self):
        self.guest.d['pilot']['clanId'] = 0
        self.assertNotIn('5', self.c.asteroids)
        self.assertIn('5', self.guest.d['cbs']['asteroids'])


if __name__ == '__main__':
    unittest.main()
