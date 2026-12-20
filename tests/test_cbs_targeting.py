"""Whom a Clan Battle Station fires at and who may attack it (official CBS FAQ, rebalancing 2013-11-17): every player outside the owning
clan who does not share the station's company allegiance, and the members of a clan at war with the owner; a station of a clan of "All"
companies only those who shot it. Player report 2026-11-04: a same-company station fired at a clanless player, then at their new clan,
until they made a NAP with the owner."""
import sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs, world
import clan as KL
from player_profile import Profile

OWNER, VIEWER = 4101, 4102
LASER = 'module_ltm-mr'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Profile(path=str(Path(tmp.name) / 'host.json'))
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(userName='Viewer', factionId=1, clanId=0)
        self.owner = dict(id=OWNER, name='Owners', tag='OWN', company=1, diplomacy=[], members={'boss': {}}, leader='boss')
        self.mine = dict(id=VIEWER, name='Mine', tag='MIN', company=1, diplomacy=[], members={KL.name(self.p): {}}, leader=KL.name(self.p))
        hull = dict(loot='module_hulm-1', level=0, hp=5000000, shield=0)
        gun = dict(loot=LASER, level=0, hp=1500000, shield=0)
        self.host.d['cbs'] = {'shared': True, 'modules': {}, 'asteroids': {'2': dict(
            state='built', owner='bot', clan=OWNER, deflector={'on': False, 'sec': 0}, version=1,
            slots={'0': dict(iid=cbs.SHARED_ITEM + 1, module=hull, owner='boss'), '2': dict(iid=cbs.SHARED_ITEM + 2, module=gun, owner='boss')})}}
        for p in (patch.object(cbs, 'shared', return_value=self.host), patch.dict(KL.CLANS, {OWNER: self.owner, VIEWER: self.mine})):
            p.start()
            self.addCleanup(p.stop)
        self.sent = []
        self.w = world.World(self.p, self.sent.extend, lambda _: None, cbs.ASTEROIDS[2]['map'])
        self.addCleanup(self.w.stop)
        self.c = cbs.Cbs(self.p, None, lambda _: None)
        self.c.attach(self.w)
        x, y = cbs.satellite_pos(2, 2)
        self.w.hero = world.Mover(x + 10, y)
        self.p.d['ship'].update(hitPoints=10000000, hitMax=10000000, shield=0, nanoHull=0)
        self.a = self.c.ast(2)

    def join(self):
        self.p.d['pilot']['clanId'] = VIEWER

    def diplomacy(self, kind):
        self.mine['diplomacy'] = [dict(clan=OWNER, type=kind)]

    def fires(self):
        self.sent.clear()
        self.c.next_shot.clear()
        with patch.object(cbs.random, 'random', return_value=0):
            self.c.rival_fire(time.time())
        return any(n in ('AttackLaserRunCommand', 'HellstormAttackCommand') and f.get('targetId') == self.w.hid for n, f in self.sent)

    def attack(self):
        return self.c.asset_attackable(cbs.asset_id(2, 2))


class SameCompany(Base):
    def test_clanless_player_of_the_same_company_is_not_shot_and_gets_the_company_warning(self):
        self.assertFalse(self.fires())
        self.assertEqual(self.attack(), [cbs.legacy('0|A|STM|msg_station_not_attackable_company_affiliation')])

    def test_a_new_clan_without_diplomacy_is_still_not_shot(self):
        self.join()
        self.assertFalse(self.fires())
        self.assertTrue(self.attack())

    def test_a_clan_at_war_with_the_owner_is_shot_and_may_attack(self):
        self.join()
        self.diplomacy(3)
        self.assertTrue(self.fires())
        self.assertEqual(self.attack(), [])

    def test_war_takes_effect_and_ends_at_once(self):
        self.join()
        self.diplomacy(3)
        self.assertTrue(self.fires())
        self.diplomacy(2)
        self.assertFalse(self.fires())


class OtherCompany(Base):
    def setUp(self):
        super().setUp()
        self.p.d['pilot']['factionId'] = 2

    def test_clanless_player_of_another_company_is_shot_and_may_attack(self):
        self.assertTrue(self.fires())
        self.assertEqual(self.attack(), [])

    def test_alliance_or_nap_does_not_change_company_allegiance(self):
        self.join()
        for kind in (1, 2):
            with self.subTest(kind=kind):
                self.diplomacy(kind)
                self.assertTrue(self.fires())
                self.assertEqual(self.attack(), [])

    def test_cloaked_ship_is_not_shot(self):
        with patch.object(self.w, 'hidden', return_value=True):
            self.assertFalse(self.fires())


class OwnClan(Base):
    def test_own_station_never_fires_and_cannot_be_attacked(self):
        self.p.d['pilot']['clanId'] = OWNER
        self.owner['members'][KL.name(self.p)] = {}
        self.p.d['pilot']['factionId'] = 3
        self.assertFalse(self.fires())
        self.assertEqual(self.attack(), [cbs.legacy('0|A|STM|msg_station_not_atackable')])


class ShieldedEnemyStation(Base):
    """Player report: a newly built enemy station behind its deflector fired at the player, and attacking it said they "cannot attack
    their own station"."""
    def setUp(self):
        super().setUp()
        self.p.d['pilot']['factionId'] = 2
        self.a['deflector'] = {'on': True, 'sec': 3600.0, 'closed_until': 0.0, 'last': time.time()}

    def test_it_fires_and_its_deflector_not_ownership_refuses_the_attack(self):
        self.assertTrue(self.fires())
        self.assertEqual(self.attack(), [cbs.GALAXY.screen(cbs.DEFLECTOR_PROTECTS)])
        self.assertNotIn('msg_station_not_atackable', str(self.attack()))


class StationWithoutClan(Base):
    """A station of the server player that has no clan in the shared record (built in single player after the record became shared, or
    while they were clanless) was "own" for the members of every clan, had no clan name and was missing from its clan's stations."""
    def setUp(self):
        super().setUp()
        self.a.pop('clan')
        self.a['owner'] = 'player'
        self.owner['members'][KL.name(self.host)] = {}
        self.p.d['pilot']['factionId'] = 2
        self.join()

    def test_it_goes_to_the_server_players_clan_and_another_clan_sees_an_enemy(self):
        self.host.d['pilot']['clanId'] = OWNER
        version = self.a['version']
        a = self.c.ast(2)
        self.assertEqual((a['clan'], a['version']), (OWNER, version + 1))
        self.assertFalse(self.c.mine(a))
        self.assertEqual(self.attack(), [])
        self.assertTrue(self.fires())
        hub = self.c.map_assets(2)[0][2][1]
        self.assertEqual((hub['clanId'], hub['clanTag'], hub['userName']), (OWNER, 'OWN', 'Owners'))
        self.assertEqual(KL.stations(self.owner, self.p), ['%s (%s)' % (cbs.ASTEROIDS[2]['name'], cbs.H.name(cbs.ASTEROIDS[2]['map']))])

    def test_while_the_server_player_is_clanless_it_is_nobodys_own(self):
        a = self.c.ast(2)
        self.assertNotIn('clan', a)
        self.assertFalse(self.c.mine(a))
        self.assertEqual(self.attack(), [])
        self.assertEqual(self.c.diplomacy(a), 0)


class AllCompanies(Base):
    def setUp(self):
        super().setUp()
        self.owner['company'] = 0
        self.p.d['pilot']['factionId'] = 2

    def test_station_of_all_companies_only_fires_back_at_who_shot_it(self):
        self.assertFalse(self.fires())
        self.assertEqual(self.attack(), [])
        self.c.asset_damage(cbs.asset_id(2, 2), 1000)
        self.assertTrue(self.fires())
        self.a['aggro'][str(self.p.user_id)] -= cbs.AGGRO_SEC + 1
        self.assertFalse(self.fires())

    def test_war_makes_it_fire_without_being_shot(self):
        self.join()
        self.diplomacy(3)
        self.assertTrue(self.fires())


class StationLifecycle(Base):
    def setUp(self):
        super().setUp()
        self.p.d['pilot'].update(clanId=OWNER, factionId=1)
        self.owner['members'][KL.name(self.p)] = {}

    def test_hull_taken_by_a_leaving_member_leaves_the_station_standing_with_1_hp(self):
        self.c.member_left(self.owner, 'boss')
        self.assertEqual(self.a['state'], 'built')
        stand_in = self.a['slots']['0']
        self.assertEqual((stand_in['module']['hp'], cbs.hp_max(stand_in['module'])), (1, 1))
        self.assertNotIn('1', [str(k) for k in self.host.d['cbs'].get('pending', {}).get(None, {})])
        self.assertEqual(self.c.module_cmd(stand_in['iid'], 2, 0)['currentHitpoints'], 1)

    def test_emergency_repair_lasts_20_seconds(self):
        self.assertEqual((cbs.D['emergency_repair']['hp_sec'], cbs.D['emergency_repair']['duration_sec']), (7500, 20))


class DamageShares(Base):
    def setUp(self):
        super().setUp()
        self.p.d['pilot']['factionId'] = 2
        self.p.d['pilot']['uridium'] = 0
        self.c.m = None
        self.other = Profile(path=str(Path(self.host.path).parent / 'other.json'))
        self.other.d['pilot'].update(userName='Other', uridium=0)
        sent = []
        person = type('P', (), {'profile': self.other, 'session': None, 'send': lambda s, msgs, note=None: sent.append(msgs)})()
        p = patch.object(KL, 'people', return_value={'other': person})
        p.start()
        self.addCleanup(p.stop)

    def reward(self):
        md = cbs.MODS[LASER]
        return cbs.SET.amount('uridium', cbs.D['demolish_reward']['base'][md['weapon']], 'mod')

    def test_module_reward_is_split_by_damage_share(self):
        self.a['shares'] = {'2': {'other': 3 * 375000}}
        gun = self.a['slots']['2']['module']
        self.c.asset_damage(cbs.asset_id(2, 2), gun['hp'] + gun['shield'] + 10 ** 6)
        total = self.reward()
        mine, theirs = self.p.d['pilot']['uridium'], self.other.d['pilot']['uridium']
        self.assertAlmostEqual(mine + theirs, total, delta=1)
        self.assertGreater(mine, 0)
        self.assertGreater(theirs, 0)
        self.assertNotIn('2', self.a.get('shares', {}))

    def test_emergency_repair_resets_the_damage_distribution(self):
        self.a['shares'] = {'2': {'other': 1000}}
        self.p.d['pilot'].update(clanId=OWNER, uridium=10 ** 6)
        self.owner['members'][KL.name(self.p)] = {}
        self.c.m = type('M', (), {'money_msgs': lambda s: []})()
        self.c.emergency(2, 2)
        self.assertNotIn('2', self.a['shares'])


if __name__ == '__main__':
    unittest.main()
