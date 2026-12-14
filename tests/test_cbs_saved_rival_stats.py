"""Only synthetic rival capacities migrate; preserve combat progress and ownership."""
import copy, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
import cbs
from player_profile import Profile

class SavedRivalStats(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Profile(path=str(Path(self.tmp.name)/'pilot.json'))
        legacy=dict(loot='module_ltm-lr',level=0,maximum=208000,hp=52000,shield=83200)
        self.state={'modules':{'owned':dict(legacy)},'asteroids':{
            '2':dict(state='built',owner='rival',slots={'2':dict(legacy),'3':dict(legacy,hp=0,shield=0)}),
            '3':dict(state='built',owner='player',slots={'2':dict(legacy)})}}
        self.p.d['cbs']=copy.deepcopy(self.state)
        self.c=cbs.Cbs(self.p,None,lambda _:None)

    def test_existing_rival_capacity_rescales_hp_and_shield_fractions(self):
        slots=self.c.st['asteroids']['2']['slots']
        self.assertEqual((slots['2']['maximum'],slots['2']['hp'],slots['2']['shield']),(1560000,390000,624000))
        self.assertEqual((slots['3']['maximum'],slots['3']['hp'],slots['3']['shield']),(1560000,0,0))
        self.assertTrue(self.p.dirty)

    def test_migration_is_once_and_preserves_owned_data_and_other_profile_state(self):
        before=copy.deepcopy({k:v for k,v in self.p.d.items() if k!='cbs'})
        state=self.c.st
        state['asteroids']['2']['slots']['2']['hp']=123
        self.assertEqual(self.c.st['asteroids']['2']['slots']['2']['hp'],123)
        self.assertEqual(state['modules'],self.state['modules'])
        self.assertEqual(state['asteroids']['3'],self.state['asteroids']['3'])
        self.assertEqual({k:v for k,v in self.p.d.items() if k!='cbs'},before)
        self.assertEqual(state.get('rival_stats_version'),1)

    def test_malformed_unknown_or_uninstalled_rival_rows_are_skipped_and_overflow_clamped(self):
        slots=self.p.d['cbs']['asteroids']['2']['slots']
        slots.update({'4':dict(slots['2'],loot='unknown'),'5':dict(slots['2'],maximum=0),
                      '6':dict(slots['2'],iid=157500000),'7':dict(slots['2'],hp=float('nan')),
                      '8':dict(slots['2'],hp=999999,shield=999999),'9':dict(slots['2'],loot=['invalid'])})
        skipped=copy.deepcopy({k:slots[k] for k in ['4','5','6']})
        out=self.c.st['asteroids']['2']['slots']
        self.assertEqual({k:out[k] for k in skipped},skipped)
        self.assertEqual(out['7']['maximum'],208000)
        self.assertEqual(out['9']['loot'],['invalid'])
        self.assertEqual((out['8']['hp'],out['8']['shield']),(1560000,1248000))

    def test_shared_host_station_storage_is_migrated(self):
        host=Profile(path=str(Path(self.tmp.name)/'host.json'))
        host.d['cbs']=copy.deepcopy(self.state);host.d['cbs']['shared']=True
        with patch.object(cbs,'shared',return_value=host):
            self.assertEqual(self.c.asteroids['2']['slots']['2']['maximum'],1560000)
        self.assertEqual(self.p.d['cbs']['asteroids']['2']['slots']['2']['maximum'],208000)
        self.assertEqual(host.d['cbs'].get('rival_stats_version'),1)
