"""Each CBS turret may shoot a hostile live PET without duplicating fire."""
import unittest
from unittest.mock import patch
import test_cbs_module_stats as base
import pet
cbs,world=base.cbs,base.world

class CbsPetDefense(unittest.TestCase):
    setUp=base.StationWeaponFire.setUp
    equip=base.StationWeaponFire.equip

    def add_pet(self,x,y):
        self.p.d['pet']=pet.new_pet(self.p)
        self.pet=pet.Pet(self.p,lambda *_:None)
        self.pet.attach(self.w);self.w.pet=self.pet
        self.pet.active=True;self.pet.mover=world.Mover(x,y)
        self.pet.d.update(hp=1000000,shield=100000,fuel=1000,destroyed=False)

    def test_station_hits_pet_when_owner_is_out_of_range(self):
        x,y=self.equip('module_ltm-lr');self.w.hero=world.Mover(x+1500,y)
        self.add_pet(x+100,y)
        hp=self.p.d['ship']['hitPoints'];total=self.pet.d['hp']+self.pet.d['shield']
        with patch.object(cbs.random,'random',return_value=0):self.c.rival_fire(self.now)
        self.assertEqual(self.pet.d['hp']+self.pet.d['shield'],total-59850)
        self.assertEqual(self.p.d['ship']['hitPoints'],hp)
        hit=next(f for n,f in self.sent if n=='AttackHitCommand')
        self.assertEqual((hit['attackerId'],hit['victimId']),(cbs.asset_id(2,2),self.pet.pid))
        self.assertEqual(self.w.last_asset_attacker,(cbs.asset_id(2,2),self.now))

    def test_nearest_target_only_and_cooldown_shared_between_ship_and_pet(self):
        x,y=self.equip('module_ram-ma');self.w.hero=world.Mover(x+400,y)
        self.add_pet(x+50,y)
        with patch.object(cbs.random,'random',return_value=0):
            self.c.rival_fire(self.now);self.c.rival_fire(self.now+.01)
        hits=[f for n,f in self.sent if n=='AttackHitCommand']
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]['victimId'],self.pet.pid)
        self.assertEqual(hits[0]['attackType']['attackTypeValue'],0)

    def test_inactive_dead_out_of_range_and_friendly_pet_targets_are_ignored(self):
        x,y=self.equip('module_ltm-lr');self.w.hero=world.Mover(x+1500,y)
        self.add_pet(x+100,y)
        for mode in ('inactive','dead','range','friendly'):
            with self.subTest(mode=mode):
                self.pet.active=mode!='inactive';self.pet.d.update(destroyed=mode=='dead',hp=1000000)
                self.pet.mover=world.Mover(x+1500 if mode=='range' else x+100,y)
                self.a['owner']='player' if mode=='friendly' else 'rival'
                self.c.next_shot.clear();self.sent.clear()
                with patch.object(cbs.random,'random',return_value=0):self.c.rival_fire(self.now)
                self.assertEqual(self.sent,[])

    def test_cloaked_owners_pet_is_not_shot_unless_it_fired(self):
        # player report (2026-11-02): the station shot the P.E.T. of a cloaked pilot
        x,y=self.equip('module_ltm-lr');self.w.hero=world.Mover(x+1500,y)
        self.add_pet(x+100,y)
        self.p.d['cpu_hidden']=True;self.pet.last_fight=0
        with patch.object(cbs.random,'random',return_value=0):self.c.rival_fire(self.now)
        self.assertFalse([f for n,f in self.sent if n=='AttackHitCommand'])
        self.pet.last_fight=self.now;self.c.next_shot.clear()                          # firing: seen again (forum 127074)
        with patch.object(cbs.random,'random',return_value=0):self.c.rival_fire(self.now)
        self.assertTrue([f for n,f in self.sent if n=='AttackHitCommand' and f['victimId']==self.pet.pid])

    def test_pet_evasion_is_used_without_inheriting_hero_spectrum(self):
        x,y=self.equip('module_ltm-lr');self.w.hero=world.Mover(x+1500,y)
        self.add_pet(x+100,y)
        with patch.object(self.pet,'proto',return_value=.5),patch.object(self.p,'mods',return_value={'laser_taken':-.8}),patch.object(cbs.random,'random',return_value=.6):
            self.c.rival_fire(self.now)
        miss=next(f for n,f in self.sent if n=='AttackMissedCommand')
        self.assertEqual(miss['targetUserId'],self.pet.pid)
        self.assertFalse(any(n=='AttackHitCommand' for n,f in self.sent))

if __name__=='__main__':unittest.main()
