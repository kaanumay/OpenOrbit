"""Module installation at a Clan Battle Station: one at a time per player, so two members of a clan can have one each (official EN FAQ: "You can only
install one module at a time; otherwise you will see an error message"). Both run in parallel; the client only animated the last slot (player report),
which plugin/CbsTimers.cs fixes. Bots install one at a time too."""
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import cbs
import clan as KL
from player_profile import Profile
from bot import clan_stations as CBA

CID, AID = 987654, 5
NOW = 1_800_000_000.0


class InstallTimers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Profile(path=str(Path(tmp.name) / 'host.json'))
        self.host.d['cbs'] = {'shared': True, 'modules': {}, 'asteroids': {
            str(AID): dict(state='built', owner='player', clan=CID, slots={}, deflector={'on': False, 'sec': 0.0, 'closed_until': 0.0, 'last': NOW})}}
        self.now = NOW
        self.members = [self.member(tmp.name, n) for n in ('Alpha', 'Beta')]
        clan = {'id': CID, 'name': 'Clan', 'tag': 'CLN', 'leader': 'alpha', 'members': {KL.name(c.p): {} for c in self.members}}
        for p in (patch.object(cbs, 'shared', return_value=self.host), patch.dict(KL.CLANS, {CID: clan}),
                  patch.object(cbs.Cbs, 'hp', return_value=True), patch.object(cbs.time, 'time', lambda: self.now)):
            p.start()
            self.addCleanup(p.stop)

    def member(self, folder, name):
        p = Profile(path=str(Path(folder) / (name + '.json')))
        p.d['pilot'].update(clanId=CID, userName=name)
        p.d['cbs'] = {'order': 2, 'asteroids': {}, 'modules': {
            str(cbs.ITEM_BASE + i): dict(loot='module_ltm-lr', level=0, hp=1000, shield=800) for i in (1, 2)}}
        return cbs.Cbs(p, None, lambda _: None)

    def left(self):
        return {m['slotId']: m['installationSecondsLeft'] for m in self.members[0].equipped(AID, self.now)['modules']}

    def test_two_members_install_in_parallel(self):
        a, b = self.members
        self.assertNotEqual(a.equip(AID, cbs.ITEM_BASE + 1, 2, False)[0][0], 'BattleStationErrorCommand')
        self.now += 60
        self.assertNotEqual(b.equip(AID, cbs.ITEM_BASE + 1, 5, False)[0][0], 'BattleStationErrorCommand')
        self.assertEqual(self.left(), {2: 180, 5: 240})                    # a built station: 4 minutes each
        self.now += 100
        self.assertEqual(self.left(), {2: 80, 5: 140})                     # both clocks run
        self.now += 80
        self.assertEqual(self.left(), {2: 0, 5: 60})

    def test_one_player_installs_one_at_a_time(self):
        a = self.members[0]
        a.equip(AID, cbs.ITEM_BASE + 1, 2, False)
        self.assertEqual(a.equip(AID, cbs.ITEM_BASE + 2, 3, False), a.error('EQUIP_OF_SAME_PLAYER_RUNNING'))
        self.now += cbs.D['swap_sec']
        self.assertNotEqual(a.equip(AID, cbs.ITEM_BASE + 2, 3, False)[0][0], 'BattleStationErrorCommand')

    def test_a_bot_clan_waits_for_its_last_module(self):
        r = {'modules': [dict(loot='module_hulm-1', level=0, hp=1, shield=1)], 't': NOW}
        k = {'id': 42, 'cbs': {'target': AID, 'plan': ['module_hulm-1', 'module_defm-1'], 'stock': []}}
        asteroids = {str(AID): {'state': 'vacant', 'slots': {}, 'race': {'42': r}}}
        new = dict(loot='module_defm-1', level=0, hp=1, shield=1)
        with patch.object(CBA, 'at_station', return_value=True), patch.object(CBA, 'next_module', return_value=new):
            k['cbs']['stock'].append(new)
            CBA.race_step(None, None, k, self.host, asteroids, NOW + cbs.D['install_sec'] - 1)
            self.assertEqual(len(r['modules']), 1)
            CBA.race_step(None, None, k, self.host, asteroids, NOW + cbs.D['install_sec'])
            self.assertEqual(len(r['modules']), 2)

    def test_the_plugin_draws_every_slot(self):
        """The client's single timer (_buildTimer) runs on the last slot only: the plugin must hook the call made for every slot."""
        folder = ROOT / 'server' / 'panel' / 'plugin'
        source = (folder / 'CbsTimers.cs').read_text(encoding='utf8')
        self.assertIn('nameof(BattleStationBattleView.AddProgressBarCountdown)', source)
        self.assertIn('module.InstallationDuration', source)
        patches = (folder / 'Patches.cs').read_text(encoding='utf8')
        self.assertIn('CbsTimers.Apply(h);', patches)
        self.assertIn('AddComponent<CbsTimerWatcher>();', patches)


if __name__ == '__main__':
    unittest.main()
