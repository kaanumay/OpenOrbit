"""CBS construction uses the native constructing effect, not only a UI timer."""
import sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
import cbs
from player_profile import Profile

class Construction(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Profile(path=str(Path(self.tmp.name)/'pilot.json'))
        self.c=cbs.Cbs(self.p,None,lambda *_:None)
        self.a=self.c.ast(2)
        self.a.update(state='vacant',slots={})
        self.c.world=SimpleNamespace(map_id=cbs.ASTEROIDS[2]['map'])
        self.c.shown_assets=[(cbs.asset_id(2),cbs.ASTEROID)]

    def test_map_entry_recreates_construction_effect_only_while_building(self):
        for state in ('vacant','building','built'):
            with self.subTest(state=state):
                self.a['state']=state
                uid,kind,cmd=self.c.map_assets(2)[0]
                effects=cmd[1]['modifier']
                building=[m for m in effects if m['modifier']==37 and m['activated']]
                self.assertEqual(len(building),int(state=='building'))
                if state=='building':
                    self.assertEqual((uid,kind,cmd[1]['designId']),(cbs.asset_id(2),cbs.ASTEROID,1))
                    self.assertEqual((building[0]['userId'],building[0]['attribute']),(uid,0))

    def test_successful_build_starts_animation_on_existing_asteroid_immediately(self):
        with patch.object(self.c,'own_progress',return_value=1),patch.object(self.c,'hp',return_value=True):
            msgs=self.c.build(2,5)
        self.assertEqual(self.a['state'],'building')
        effects=[f for n,f in msgs if n=='VisualModifierCommand' and f['modifier']==37]
        self.assertEqual(len(effects),1)
        self.assertTrue(effects[0]['activated'])
        self.assertEqual(effects[0]['userId'],cbs.asset_id(2))
        self.assertTrue(any(n=='BattleStationBuildingStateCommand' for n,_ in msgs))

    def test_rejected_build_does_not_start_effect(self):
        with patch.object(self.c,'own_progress',return_value=0):
            msgs=self.c.build(2,5)
        self.assertEqual(self.a['state'],'vacant')
        self.assertFalse(any(n=='VisualModifierCommand' for n,_ in msgs))

    def test_finish_replaces_constructing_asteroid_with_station_and_no_build_effect(self):
        self.a.update(state='building',build_end=time.time()-1,build_sec=300)
        msgs=self.c.finish_build(2,time.time())
        remove=[f for n,f in msgs if n=='AssetRemoveCommand']
        create=[f for n,f in msgs if n=='AssetCreateCommand']
        self.assertTrue(any(f['uid']==cbs.asset_id(2) for f in remove))
        self.assertTrue(any(f['type']['typeValue']==cbs.BATTLESTATION for f in create))
        self.assertFalse(any(m['modifier']==37 for f in create for m in f['modifier']))
