"""Player reports 2026-10-31: group "Go to!" and leadership with bots, auction history of other winners, bot EMP lock, cloaked
targets, Solace on bot mates, repair bot second click, aliens at DMZ-less portals and the shopping goal that never restarted."""
import os
import random
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import test_bots as TB
import test_player_reports_20261030 as R30
import world as world_module
import group as GR
import map_links as H
import auction as MZ
import community as TP
from bot import brain as B, personality as PS, society as T
from bot.state import Bot


def person(uid, name, world=None, session=None, position=(1, 0, 0)):
    p = NS(user_id=uid, d={'pilot': {'userName': name, 'level': 1}, 'position': dict(mapId=position[0], x=position[1], y=position[2]),
                           'ship': {}}, ship=lambda: {'lootId': 'ship_phoenix'})
    k = NS(uid=uid, name=name, profile=p, session=session, world=world, send=lambda *a, **kw: True)
    return k


class Group(unittest.TestCase):
    def setUp(self):
        GR.GROUPS.clear(), GR.MEMBER.clear(), GR.INVITES.clear()
        self.addCleanup(lambda: (GR.GROUPS.clear(), GR.MEMBER.clear(), GR.INVITES.clear()))

    def test_go_to_a_bot_member_moves_the_hero_to_its_ship(self):
        body = NS(alive=True, mover=world_module.Mover(4200, 3100))
        bot = person(1800000005, 'bot', session=T.BotSession(NS(body=body, profile=None)), position=(1, 9000, 9000))
        hw = NS(hero_pos=lambda now: (100, 100), running=True)
        human = person(7, 'player', world=hw, session=object())
        g = GR.Group(human.uid)
        g.members.append(bot.uid)
        GR.GROUPS[g.id] = g
        GR.MEMBER[human.uid] = GR.MEMBER[bot.uid] = g.id
        with patch.object(TP, 'find', lambda uid=None, name=None: {7: human, bot.uid: bot}.get(uid)):
            out = GR.handle(human, 'FollowRequest', {'memberId': bot.uid})
        self.assertEqual(out, [('HeroMoveCommand', {'x': 4200, 'y': 3100})])

    def test_pinging_a_bot_member_marks_its_ship(self):
        body = NS(alive=True, mover=world_module.Mover(4200, 3100))
        bot = person(1800000005, 'bot', session=T.BotSession(NS(body=body, profile=None)), position=(1, 9000, 9000))
        human = person(7, 'player', world=NS(hero_pos=lambda now: (100, 100), running=True), session=object())
        g = GR.Group(human.uid)
        g.members.append(bot.uid)
        GR.GROUPS[g.id] = g
        GR.MEMBER[human.uid] = GR.MEMBER[bot.uid] = g.id
        with patch.object(TP, 'all_', lambda: {7: human, bot.uid: bot}):
            out = GR.handle(human, 'PingMemberRequest', {'memberId': bot.uid})
        self.assertEqual(out, [('PingCommand', {'x': 4200, 'y': 3100})])

    def test_human_becomes_leader_when_joining_a_bot_group(self):
        bot = person(1800000005, 'bot', session=object())
        human = person(7, 'player', session=object())
        GR.INVITES[(bot.uid, human.uid)] = time.time() + 60
        people = {7: human, bot.uid: bot}
        with patch.object(TP, 'find', lambda uid=None, name=None: people.get(uid)), patch.object(TP, 'all_', lambda: people), \
                patch.object(TP, 'BOTS', lambda: {bot.uid: bot}), patch.object(GR, 'state', lambda k, now: GR_STATE), \
                patch.object(GR, 'member_cmd', lambda k, d: {'_': 'm', 'id': k.uid}):
            out = GR.handle(human, 'InvitationAcceptRequest', {'inviterId': bot.uid})
            self.assertEqual(GR.group_of(7).leader, 7)
            init = next(f for n, f in out if n == 'GroupInitializationCommand')
            self.assertEqual(init['leaderId'], 7)
            out = GR.handle(human, 'InvitationModeRequest', {'mode': {'_': 'InvitationModeModule', 'mode': GR.MODE_LEADER}})
        self.assertEqual(out, [('InvitationModeModule', {'mode': GR.MODE_EVERYONE})])


GR_STATE = {}


class Auction(R30.Base):
    def test_history_lists_what_other_pilots_and_bots_won(self):
        auction = MZ.Auction(self.p, lambda *_: None)
        earnings = {'group': 1, 'who': 1800000009, 'bid': 150000, 'date': '2026-10-31 10:00:00', 'loot': 'ship_goliath', 'type': 'day',
                  'name': 'Bot'}
        bot = NS(uid=1800000009, profile=NS(d={'auction': {'history': [earnings, dict(earnings, who=7, name='loser')]}}))
        with patch.object(TP, 'all_', lambda: {self.p.user_id: NS(uid=self.p.user_id, profile=self.p), bot.uid: bot}):
            hist = auction.history(time.time())
        self.assertEqual([h['name'] for h in hist], ['Bot'])          # only what that pilot won himself


class BotCombat(unittest.TestCase):
    world, embody, setUp = TB.BotShips.world, TB.BotShips.embody, TB.ActiveItems.setUp
    def test_bot_emp_blocks_reselecting_it_for_a_moment(self):
        from bot import active_items as AC
        b, n, w = self.b, self.n, self.w
        b.k['stock'][AC.EMP] = 1
        w.target = n.id
        with w.lock:
            self.assertTrue(AC.emp(w, n, time.time()))
        w.select({'targetId': n.id})
        self.assertIsNone(w.target)
        n.emp_lock = 0
        w.select({'targetId': n.id})
        self.assertEqual(w.target, n.id)

    def test_solace_heals_bot_group_members(self):
        n, w = self.n, self.w
        w.is_group_member = lambda uid: uid == self.b.uid
        n.hp = 1000
        self.assertEqual(w.abilities.mate_bots(time.time()), [n])
        sent = []
        with patch.object(w, 'send', sent.extend):
            w.abilities.heal_bot(n, hp=n.d['hp'] * 0.35)
        self.assertGreater(n.hp, 1000)
        self.assertLessEqual(n.hp, n.d['hp'])
        # 2026-11-01: the healer sees the "+amount" over the bot (HL line, healer -> bot)
        self.assertIn('0|A|HL|%d|%d|HPT|%d|%d' % (w.hid, n.id, int(n.hp), int(n.hp) - 1000), str(sent))


class Repair(R30.Base):
    def test_second_click_keeps_the_repair_bot_running(self):
        w = self.world()
        g = self.p.d['ship']
        g['hitPoints'] = g.get('hitMax', 1000) // 2
        with patch.object(world_module.World, 'repair_rate', lambda self: 100):
            w.start_repair()
            self.assertTrue(w.repairing)
            w.start_repair()                                  # what the second click calls now
        self.assertTrue(w.repairing)


class PortalApproach(R30.Base):
    def test_aliens_fly_up_to_the_4_5_pirate_portal_after_the_dmz_window(self):
        mid = next(k for k, v in H.NAMES.items() if v == '4-5')
        w = self.world(mid)
        gate = next(g for g in w.gates if H.name(g.get('target', 0)) == '5-1')
        w.entered = time.time() - 60
        self.assertFalse(w.near_zone(gate['x'] + 300, gate['y'], 0))
        w.entered = time.time()
        self.assertTrue(w.near_zone(gate['x'] + 300, gate['y'], 0))


class Shopping(unittest.TestCase):
    def test_finished_shopping_goal_restarts_and_keeps_buying(self):
        b = Bot(dict(no=1, name='s', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
        b.k['uridium'] = 5_000_000
        shopping = B.GOALS['shopping']
        b.target, b.plan = shopping, {'finished': True}
        with patch.object(B, 'GOALS', {'shopping': shopping}):
            B.decision(b, None, time.time())
            first = b.k['uridium']
            B.decision(b, None, time.time() + 30)
        self.assertLess(first, 5_000_000)
        self.assertLess(b.k['uridium'], first)                      # bought again (it stayed "shopping" before)

    def test_saving_for_an_unaffordable_uridium_target_still_spends_idle_credits(self):
        b = Bot(dict(no=3, name='g', company=1, personality=PS.generate_personality(random.Random(6), 'grinder')))
        b.k['gear'].update(ship='ship_goliath', laser={'equipment_weapon_laser_lf-3': 7}, shield={}, speed={}, drone={})
        b.k.update(credits=66_000_000, uridium=22_000, savings='ship_citadel')       # 80,000 U ship: not enough
        b._candidates = None
        c, target = TB.SHOP.candidate(b)
        self.assertEqual(target[3], 'ship_citadel')
        self.assertIsNotNone(c)
        self.assertEqual(c[1], 'C')                                # credits, does not touch the target's uridium

    def test_one_shopping_trip_buys_several_upgrades_with_credits(self):
        b = Bot(dict(no=2, name='k', company=1, personality=PS.generate_personality(random.Random(5), 'grinder')))
        b.k['credits'] = 10_000_000
        from bot import playstyle as PL
        pl = PL.profile(b)                                          # this seed draws a hoarding saver (1-2 items a trip on purpose, c967bc73)
        pl['spend'], pl['quirks'] = 'impulsive', [q for q in pl['quirks'] if q != 'hoarder']     # buys all it can (the trip loop)
        shopping = B.GOALS['shopping']
        shopping.start(b, B.Context(b, None, time.time()))
        self.assertGreater(len(b.k['gear']['laser']) + sum(b.k['gear']['laser'].values()), 4)
        self.assertGreaterEqual(b.k['stats'].get('purchase', 0), 5)        # several items in the one trip (it used to buy one)
        self.assertLess(b.k['credits'], 10_000_000)


if __name__ == '__main__':
    unittest.main()
