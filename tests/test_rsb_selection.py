"""RSB-75/RCB-140 stay selected after their shot (original game); the previous laser ammo is not reselected."""
import sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
import cbs,world
from player_profile import Profile

class ReloadingLaserSelection(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.p=Profile(path=str(Path(tmp.name)/'pilot.json'))
        self.p.d['equipment']['laser']=['equipment_weapon_laser_lf-3']
        self.p.d['drone_equipment']=[]
        self.sent=[];self.w=world.World(self.p,self.sent.extend,lambda *_:None,4)
        self.c=cbs.Cbs(self.p,None,lambda *_:None)
        self.a=self.c.ast(2)
        self.a.update(state='built',owner='rival',slots={'0':dict(loot='module_hulm-1',level=0,hp=5850000,shield=4680000)},deflector={'on':False})
        self.c.attach(self.w)
        self.x,self.y=cbs.position(2);self.w.hero=world.Mover(self.x+100,self.y)
        n=world.NPC(91001,'46',self.x,self.y);self.w.npcs[n.id]=n
        self.npc=n
        self.old='ammunition_laser_lcb-10';self.p.d['ammunition'][self.old]=100

    def select(self,ammo):
        self.p.d['selected']['laser']=self.old
        self.p.d['ammunition'][ammo]=100
        self.w.attacking=False   # selected during an attack, RSB/RCB fire at once (test_rsb_instant_shot)
        self.w.menu_action(dict(menuItemId=ammo,actionType=0,sourceType=0))

    def test_npc_and_station_shots_keep_the_ammo_selected(self):
        for i,(target,ammo) in enumerate((target,ammo) for target in (self.npc.id,cbs.asset_id(2))
                                        for ammo in ('ammunition_laser_rsb-75','ammunition_laser_rcb-140')):
            with self.subTest(target=target,ammo=ammo):
                self.select(ammo);self.w.target=target;self.w.attacking=True
                self.w.ammo_ready.clear();self.sent.clear();now=time.time()+i*10
                with patch.object(world.random,'random',return_value=1):
                    self.w.hero_laser(now)
                self.assertEqual(self.p.ammo(ammo),99)
                self.assertEqual(self.p.d['selected']['laser'],ammo)
                self.assertEqual(self.p.ammo(self.old),100)

    def test_manual_laser_choice_after_rsb_shot_remains_possible(self):
        rsb='ammunition_laser_rsb-75';self.select(rsb)
        self.w.target=self.npc.id;self.w.attacking=True
        with patch.object(world.random,'random',return_value=1):self.w.hero_laser(time.time())
        self.w.menu_action(dict(menuItemId=self.old,actionType=0,sourceType=0))
        self.assertEqual(self.p.d['selected']['laser'],self.old)
        self.assertTrue(self.w.attacking)

if __name__=='__main__':unittest.main()
