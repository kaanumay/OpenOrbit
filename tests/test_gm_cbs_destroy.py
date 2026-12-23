"""The GM console destroys a Clan Battle Station (player request: no way to do it in the game): "kill target" with the station
selected, or "battleStation destroy" next to it."""
import sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cbs_targeting import Base, VIEWER
import cbs
import gm_console as GM


class GmDestroy(Base):
    def setUp(self):
        super().setUp()
        on = patch.object(GM, 'enabled', return_value=True)
        on.start()
        self.addCleanup(on.stop)
        self.k = GM.Console(SimpleNamespace(world=self.w, profile=self.p, cbs=self.c), lambda *_: None)
        self.uridium = self.p.d['pilot']['uridium']

    def cmd(self, name, option):
        return self.k.handle('CCommandRequest', {'name': name, 'attributes': [{'name': option, 'value': {}, 'subAttributes': []}]})

    def assert_destroyed(self, msgs):
        a = self.c.ast(2)
        self.assertEqual((a['state'], a['slots']), ('vacant', {}))
        self.assertTrue(any(n == 'AssetCreateCommand' and f['assetId'] == cbs.asset_id(2) and f['type']['typeValue'] == cbs.ASTEROID
                            for n, f in msgs))
        self.assertEqual(self.p.d['pilot']['uridium'], self.uridium)                  # no reward

    def test_kill_target_destroys_the_selected_station_behind_its_deflector(self):
        for slot in (cbs.HULL, 2):
            with self.subTest(slot=slot):
                self.setUp()
                self.a['deflector'] = {'on': True, 'sec': 3600}
                self.w.select({'targetId': cbs.asset_id(2, slot)})
                self.w.attacking = True
                self.assert_destroyed(self.cmd('kill', 'target'))
                self.assertFalse(self.w.attacking)
                back = self.host.d['cbs']['pending']['boss']                          # the owner's modules are not lost
                self.assertEqual([m['hp'] for m in back.values()], [0, 0])

    def test_own_and_rival_stations(self):
        self.join()
        self.a.update(owner='player', clan=VIEWER)
        self.w.target = cbs.asset_id(2)
        self.assert_destroyed(self.cmd('kill', 'target'))
        a = self.c.ast(2)
        a.update(rival='Rivals', rival_company=2)
        self.c.rival_build(2, a, 0)
        self.assert_destroyed(self.cmd('kill', 'target'))

    def test_kill_without_a_selected_station_leaves_it(self):
        self.w.target = None
        self.cmd('kill', 'target')
        self.w.target = cbs.asset_id(2)
        self.cmd('kill', 'viewport')
        self.assertEqual(self.c.ast(2)['state'], 'built')

    def test_console_off(self):
        self.w.target = cbs.asset_id(2)
        with patch.object(GM, 'enabled', return_value=False):
            self.cmd('kill', 'target')
        self.assertEqual(self.c.ast(2)['state'], 'built')

    def test_battle_station_destroy_next_to_it(self):
        self.c.near = None
        self.cmd('battleStation', 'destroy')
        self.assertEqual(self.c.ast(2)['state'], 'built')
        self.c.near = 2
        self.a['state'] = 'building'
        self.assert_destroyed(self.cmd('battleStation', 'destroy'))


del Base

if __name__ == '__main__':
    unittest.main()
