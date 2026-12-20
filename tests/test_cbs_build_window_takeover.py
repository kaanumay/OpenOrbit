"""A bot clan takes the asteroid whose build window the player has open (player report: the player was thrown out of the build window and
could no longer fly or click; hotkeys still worked). The window is closed the way leaving the range closes it before the asteroid's entity
is replaced, then offered again as on approach."""
import sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs
import clan as KL
from player_profile import Profile

CID, BOT = 987654, 987655
AID = 2


class BuildWindowTakeover(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Profile(path=str(Path(tmp.name) / 'host.json'))
        self.host.d['cbs'] = {'shared': True, 'asteroids': {}, 'modules': {}}
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(clanId=CID, userName='Pilot')
        clans = {CID: {'id': CID, 'name': 'Mine', 'tag': 'MIN', 'members': {KL.name(self.p): {}}},
                 BOT: {'id': BOT, 'name': 'Bots', 'tag': 'BOT', 'members': {}}}
        for p in (patch.object(cbs, 'shared', return_value=self.host), patch.dict(KL.CLANS, clans), patch.object(KL, 'save')):
            p.start()
            self.addCleanup(p.stop)
        self.c = cbs.Cbs(self.p, None, lambda *_: None)
        self.c.world = SimpleNamespace(map_id=cbs.ASTEROIDS[AID]['map'])
        self.c.ast(AID)
        self.c.show_assets(self.c.world.map_id)          # the entities and what the session has seen
        self.c.near = AID                                # in range: the build window's data was sent
        self.c.seen[AID] = self.c.seen_key(self.c.ast(AID))

    def names(self, msgs):
        return [n for n, _ in msgs]

    def test_bot_clan_takeover_closes_the_build_window_before_the_asteroid_is_replaced(self):
        modules = [{'loot': 'module_hulm-1', 'level': 0, 'hp': 100, 'shield': 50}]
        self.assertTrue(cbs.bot_build(AID, KL.CLANS[BOT], modules, 10, log=lambda *_: None))
        out = self.c.refresh_changed()
        n = self.names(out)
        close = n.index('OutOfBattleStationRangeCommand')
        remove = next(i for i, (k, f) in enumerate(out) if k == 'AssetRemoveCommand' and f['uid'] == cbs.asset_id(AID))
        state = n.index('BattleStationBuildingStateCommand')
        self.assertLess(close, remove)                   # the window is closed before its asteroid disappears
        self.assertLess(remove, state)                   # then the new state, as on approach
        self.assertEqual(out[close][1], {'battleStationId': cbs.asset_id(AID)})
        offers = [f['state'] for k, f in out if k == 'MapAssetActionAvailableCommand' and f['mapAssetId'] == cbs.asset_id(AID)]
        self.assertEqual(offers, [1, 0])                 # out of range, then in range again (MapAssetActionAvailable state 1 / 0)
        self.assertEqual(self.c.near, AID)

    def test_own_clan_change_keeps_the_window_open(self):
        a = self.c.ast(AID)
        a['clan'] = CID
        self.c.bump(a)                                   # e.g. a clan member fitted a module: the window is refreshed in place
        out = self.c.refresh_changed()
        self.assertNotIn('OutOfBattleStationRangeCommand', self.names(out))
        self.assertIn('BattleStationBuildingUiInitializationCommand', self.names(out))


if __name__ == '__main__':
    unittest.main()
