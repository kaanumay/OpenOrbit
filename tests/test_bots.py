"""Bots: roster generation, progression maths, the decision engine (simulated clock) and bot ships inside a real World."""
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())        # paths.SAVE: the bot name log (name_log) is not the real one
import event_calendar as CAL_                                                  # events independent of the wall clock (like the server tests):
CAL_._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL_.forced(k) or 'periods' in CAL_.EVENTS[k] or CAL_.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL_.EVENTS[k])))(CAL_._on)
CAL_.configure(['x', '--event=none'])
import world as world_module
from player_profile import Profile
from bot import catalog as K
from bot import personality as PS
from bot import abstract_sim as S
from bot import manager as MGR
from bot import ship as BG
from bot.state import Bot
from bot.goals import shopping as SHOP
from bot.goals import quest as QU

T0 = 1_800_000_000.0


def package(count=30, seed=3, **setting):
    return dict(name='t', mode='normal', progression=setting.pop('progression', 'progressive'), settings=dict(dict(catchup_hours=0, signup_sec=0), **setting),
                roster=PS.generate_roster(seed, count))


class Roster(unittest.TestCase):
    def test_same_seed_same_roster_and_unique_valid_names(self):
        a, b = PS.generate_roster(11, 120), PS.generate_roster(11, 120)
        self.assertEqual(a, b)
        names = [x['name'].lower() for x in a]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(PS.NAME_PATTERN.match(x['name']) for x in a))

    def test_faction_split_follows_weights(self):
        r = PS.generate_roster(5, 100, company_distribution=(2, 1, 1))
        counts = [sum(1 for x in r if x['company'] == f) for f in (1, 2, 3)]
        self.assertEqual(counts, [50, 25, 25])

    def test_used_names_are_avoided(self):
        first = PS.generate_roster(8, 1)[0]['name']
        self.assertNotEqual(PS.generate_roster(8, 1, existing=[first.upper()])[0]['name'].lower(), first.lower())

    def test_traits_in_range_and_archetype_shapes_them(self):
        r = random.Random(1)
        hunters = [PS.generate_personality(r, 'hunter')['traits']['aggression'] for _ in range(60)]
        casual = [PS.generate_personality(r, 'casual')['traits']['aggression'] for _ in range(60)]
        self.assertGreater(sum(hunters) / 60, sum(casual) / 60 + 0.3)
        self.assertTrue(all(0 < v < 1 for v in hunters + casual))

    def test_mood_decays_back_to_balance(self):
        m = PS.Mood(t=T0)
        m.it(anger=0.8)
        m.update(T0 + PS.EMOTION_DECAY_SEC['anger'])
        self.assertAlmostEqual(m['anger'], 0.4, places=2)

    def test_memory_holds_grudges_and_forgets(self):
        h = PS.Memory()
        h.event('Nova', 'killed_me', T0)
        self.assertIn('Nova', h.grudges(now=T0))
        self.assertGreater(h.relation('nova', T0 + 3 * PS.Memory.FORGET_SEC), -0.1)


class Catalog(unittest.TestCase):
    def test_power_grows_with_gear(self):
        phoenix = K.values(K.new_gear())
        goliath = K.values({'ship': 'ship_goliath', 'laser': {'equipment_weapon_laser_lf-3': 23},
                              'shield': {'equipment_generator_shield_sg3n-b02': 15}, 'speed': {}, 'drone': {'drone_iris': 8},
                              'ammunition': 'ammunition_laser_lcb-10'})
        self.assertLess(phoenix['power'], 10)
        self.assertGreater(goliath['power'], 15 * phoenix['power'])
        self.assertEqual(goliath['laser_slots'], 15 + 16)

    def test_weak_ship_avoids_deadly_maps_and_x1_pays(self):
        d = K.values(K.new_gear())
        self.assertGreater(K.evaluate_map(1, d['dps'], d['ehp'])['ep_per_hour'], 5000)
        hard = K.evaluate_map(29, d['dps'], d['ehp'])
        self.assertFalse({'98', '99'} & set(hard['targets']))

    def test_portal_path_respects_levels(self):
        self.assertEqual(K.route(1, 3, 1, 5)[0], 1)
        self.assertEqual(K.route(1, 3, 1, 5)[-1], 3)
        self.assertIsNone(K.route(1, 29, 1, 1))

    def test_roster_names_the_gate_maps_bots_play(self):
        """Player report: the roster showed maps 51, 52, 77 and 78 (bots playing Alpha / Beta Gate and The Breach) as bare numbers."""
        import json
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server' / 'panel'))
        import bots as BTP
        pid = BTP.create('Gate maps', count=5)
        self.addCleanup(BTP.remove, pid)
        nos = [x['no'] for x in BTP.read(pid)['roster']]
        os.makedirs(os.path.dirname(BTP.state_path(pid)), exist_ok=True)
        with open(BTP.state_path(pid), 'w', encoding='utf8') as fh:
            json.dump({'t': T0, 'bots': {str(no): {'map': m} for no, m in zip(nos, (51, 52, 77, 78, 1))}}, fh)
        names = {r['map']: r['map_name'] for r in BTP.detail(pid)['roster']}
        # data/gates.json (51 Alpha, 52 Beta) and data/event_gates.json (77 / 78 The Breach); the galaxy maps keep their 1-1 names
        self.assertEqual(names, {51: 'Alpha Gate', 52: 'Beta Gate', 77: 'The Breach (Easy)', 78: 'The Breach (Hard)', 1: '1-1'})


class Decisions(unittest.TestCase):
    def run_hours(self, y, hours, step=5.0):
        now = T0
        for _ in range(int(hours * 3600 / step)):
            now += step
            y.tick(now)
        return now

    def test_empty_own_x7_and_x8_draw_capable_pilots(self):
        """Player report 2026-12-26: X-7 empty after 150 h. X-6 pays more at every strength, so X-7 never came among the first three
        candidates (the ones goals/grinding.py draws from) and the PvP quests on the enemy X-7 had no targets."""
        from bot import brain as B
        gear = dict(ship='ship_goliath', laser={'equipment_weapon_laser_lf-4': 31}, shield={'equipment_generator_shield_sg3n-b02': 15},
                    speed={}, drone={'drone_iris': 8}, ammunition=K.AMMO[2])

        def first(b, on_map):
            y = NS(on_map=on_map, now=T0, setting=lambda name, default=None: default)
            return [K.H.name(m) for _, m, _ in B.map_candidates(b, b.value(), y)[:3]]

        def pilot(company, i, gear=gear, level=16):
            b = Bot(dict(no=i, name='Pilot%d' % i, company=company, personality=PS.generate_personality(random.Random(i), 'grinder')))
            b.hour = lambda: T0
            b.k.update(level=level, map={1: 18, 2: 22, 3: 26}[company], gear=dict(gear))
            b.loadout_changed()
            return b
        for company, own in ((1, (19, 20)), (2, (23, 24)), (3, (27, 28))):
            pilots = [pilot(company, i) for i in range(12)]
            mates = {pilot(company, 100 + i) for i in range(B.HOME_FEW)}
            pirates = {m: [NS(company=0)] * 3 for m in (91, 92, 93)}         # the pirate maps have their own pull
            for m in own:
                name = K.H.name(m)
                others = {o: mates for o in own if o != m}
                empty = sum(name in first(b, {**pirates, **others}) for b in pilots)
                manned = sum(name in first(b, {**pirates, **others, m: mates}) for b in pilots)
                self.assertEqual(empty, len(pilots), name)
                self.assertLess(manned, len(pilots), name)          # enough of them there: only its pay counts again
            # one's own maps only, and not for a ship too weak to hunt there
            b = pilots[0]
            on = lambda who: {**pirates, **{m: {who} for m in own}}
            util = lambda b, on_map: {m: u for u, m, _ in B.map_candidates(
                b, b.value(), NS(on_map=on_map, now=T0, setting=lambda name, default=None: default))}
            foreign = pilot(company % 3 + 1, 200)
            self.assertGreater(util(b, on(foreign))[own[0]], util(b, on(pilots[1]))[own[0]])     # an enemy there does not man it
            weak = pilot(company, 300, gear=K.new_gear())
            self.assertFalse(set(own) & set(util(weak, pirates)))

    def test_cargo_fills_and_is_sold_at_own_station(self):
        y = MGR.Manager(package(20), None, log=lambda *_: None, now=T0)
        self.run_hours(y, 4)
        sold = [b for b in y.bots if b.k['stats'].get('ore_credits')]
        self.assertGreater(len(sold), 5)
        self.assertTrue(all(b.cargo_fill() <= 1.0 + 1e-9 for b in y.bots))
        from bot.goals import selling as SA
        b = Bot(dict(no=99, name='satici', company=3, personality=PS.generate_personality(random.Random(12), 'grinder')))
        b.permission, b.hour = y.bots[0].permission, (lambda: y.now)
        b.k['map'] = 11                                       # 3-3, far from home (a fresh bot: the 4 h above is random)
        b.add_cargo({2: 10 ** 4})
        self.assertTrue(SA.Selling().eligible(b, None))
        b.en_route = None
        g = SA.Selling()
        ctx = NS(y=y, now=T0)
        g.start(b, ctx)
        self.assertIn(b.plan['map'], K.sell_maps(3))
        credits = b.k['credits']
        now = T0
        for _ in range(200):
            now += 30
            y.now = now
            g.abstract(b, 30, y)
            if g.finished(b, None):
                break
        self.assertIn(b.game_map, K.sell_maps(3))
        self.assertEqual(b.cargo_fill(), 0)
        self.assertGreater(b.k['credits'], credits)

    def test_cargo_permission_off_collects_nothing(self):
        y = MGR.Manager(package(10, permissions={'cargo': False}), None, log=lambda *_: None, now=T0)
        self.run_hours(y, 2)
        self.assertFalse(any(b.k['stats'].get('cargo_box') or b.k['stats'].get('ore_credits') for b in y.bots))

    def test_bots_progress_realistically_in_a_day(self):
        y = MGR.Manager(package(30), None, log=lambda *_: None, now=T0)
        self.run_hours(y, 24)
        levels = [b.level for b in y.bots]
        self.assertGreater(sum(levels) / len(levels), 3)
        self.assertLess(max(levels), 14)                      # nobody rockets to the top in a day
        self.assertTrue(any(b.k['gear']['ship'] != 'ship_phoenix' for b in y.bots))
        self.assertTrue(any(b.k['stats'].get('quest') for b in y.bots))

    def test_disabled_access_is_never_chosen(self):
        y = MGR.Manager(package(15, permissions={'shop': False, 'quest': False, 'pvp': False}), None, log=lambda *_: None, now=T0)
        self.run_hours(y, 4)
        self.assertTrue(all(b.k['gear']['ship'] == 'ship_phoenix' for b in y.bots))
        self.assertFalse(any(b.k['stats'].get('quest') or b.k['stats'].get('player') for b in y.bots))

    def test_jumpstart_spreads_levels_and_spends_money(self):
        y = MGR.Manager(package(40, progression='jumpstart', jumpstart_hours=40), None, log=lambda *_: None, now=T0)
        levels = sorted(b.level for b in y.bots)
        self.assertGreater(levels[-1] - levels[0], 4)
        rich_phoenix = [b for b in y.bots if b.k['gear']['ship'] == 'ship_phoenix' and b.k['credits'] - b.clan_savings() > 300000]   # (leaders save for a clan)
        self.assertFalse(rich_phoenix)

    def test_progressive_pilots_register_one_by_one(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'p', 'state.json')
        pk = package(90, signup_sec=15)
        y = MGR.Manager(pk, path, log=lambda *_: None, now=T0)
        self.assertFalse(any(b.saved or b.online for b in y.bots))       # nobody exists yet
        companies = len({b.company for b in y.bots})
        now = T0
        for _ in range(60):                                     # 60 s
            now += 1
            y.tick(now)
        n = sum(b.saved for b in y.bots)
        self.assertGreaterEqual(n, 3 * companies - companies)     # one per company every 10-20 s
        self.assertLessEqual(n, 6 * companies)
        for b in y.bots:
            if b.saved:
                self.assertTrue(b.online)                    # a new pilot plays right away, from scratch, at home
                self.assertEqual((b.level, b.game_map), (1, K.ev(b.company)))
        y.save(now)
        y2 = MGR.Manager(pk, path, log=lambda *_: None, now=now)
        self.assertEqual(sum(b.saved for b in y2.bots), n)  # the queue continues where it stopped
        self.assertTrue(all(b.saved for b in MGR.Manager(package(20, progression='jumpstart', signup_sec=15), None,
                                                           log=lambda *_: None, now=T0).bots))

    def test_state_survives_save_and_reload(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'p', 'state.json')
        pk = package(10)
        y = MGR.Manager(pk, path, log=lambda *_: None, now=T0)
        self.run_hours(y, 2)
        y.save(T0 + 7200)
        before = {b.name: (b.level, b.k['ep'], b.k['gear']['ship']) for b in y.bots}
        y2 = MGR.Manager(pk, path, log=lambda *_: None, now=T0 + 7200)
        self.assertEqual({b.name: (b.level, b.k['ep'], b.k['gear']['ship']) for b in y2.bots}, before)

    def test_quest_kill_progress_completes_and_pays(self):
        b = Bot(dict(no=1, name='q', company=1, personality=PS.generate_personality(random.Random(2), 'quester')))
        qid, q = next((i, q) for i, q in QU.quests().items() if q['level'] == 0 and not q['previous']
                      and all(c['type'] == QU.KILL_NPC for c in q['conditions']))
        b.k['quest'] = dict(id=qid, conditions={})
        ep = b.k['ep']
        for c in q['conditions']:
            maps = [m for h in c['maps'] for m in QU.map_list(h, 1)] or [1]
            b.k['map'] = maps[0]
            QU.advance(b, QU.KILL_NPC, n=c['target'], npc_id=c['matches'][0], game_map=maps[0])
        self.assertIn(qid, b.k['done'])
        self.assertGreater(b.k['ep'], ep)

    def test_quest_turned_off_in_the_world_is_not_taken(self):
        import quest
        b = Bot(dict(no=1, name='q', company=1, personality=PS.generate_personality(random.Random(2), 'quester')))
        open_ = [i for i, _q in QU.eligible(b)]
        self.assertGreater(len(open_), 1)
        self.addCleanup(setattr, QU, '_quests', None)
        QU._quests = None                       # the bots read the world's quests once, when the server starts
        with patch.dict(quest.QUESTS, {open_[0]: dict(quest.QUESTS[open_[0]], off=True)}):
            self.assertEqual([i for i, _q in QU.eligible(b)], open_[1:])
            b.k['quest'] = dict(id=open_[0], conditions={})
            self.assertIsNotNone(QU.next_up(b))                 # one already in progress can be finished, like a player's
        QU._quests = None
        with patch.dict(quest.QUESTS, {i: dict(q, off=True) for i, q in quest.QUESTS.items()}):
            self.assertEqual(QU.eligible(b), [])

    def test_gifted_bot_buys_every_drone_design_at_once(self):
        # player report (2026-11-02): millions of U gifted, the bot still had no designs after 2 days (one design per half hour, dice)
        from bot import appearance as AP
        b = Bot(dict(no=1, name='g', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
        b.permission, b.hour = {}, (lambda: T0)
        b.o = lambda key: 1.0 if key == 'frugality' else 0.0        # the least showy bot: the dice alone would almost never buy
        b.k['gear']['drone'] = {'drone_iris': 8}
        b.k['uridium'] = 5_000_000
        AP.shopping(b, T0)
        dt = b.k['gear']['drone_design']
        self.assertEqual(len(dt['design']), 8)
        self.assertTrue(all(dt['design']), dt)
        self.assertTrue(all(dt['appearance']), dt)
        self.assertEqual(len(AP.drone_sequence(b)), 8)
        self.assertFalse(b.add('drone_iris'))                      # slots full: a dropped drone doesn't make a ninth

    def test_drones_follow_the_game_rule_and_few_drones_fly_no_formation(self):
        """Player report 2026-11-02: bots with 2 Apis + 2 Zeus (12-16 drones) and formations with 1-2 drones."""
        from bot import appearance as AP
        b = Bot(dict(no=1, name='d', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
        b.k['gear']['drone'] = {'drone_iris': 8}
        self.assertTrue(b.add('drone_apis') and b.add('drone_zeus'))   # outside the 8 Flax/Iris: 10 in all
        self.assertFalse(b.add('drone_apis') or b.add('drone_zeus'))   # one each
        self.assertEqual(b.k['gear']['drone'], {'drone_iris': 8, 'drone_apis': 1, 'drone_zeus': 1})
        old = Bot(dict(no=2, name='o', company=1, personality=PS.generate_personality(random.Random(5), 'grinder'),
                       gear=dict(K.new_gear(), drone={'drone_iris': 10, 'drone_flax': 4, 'drone_apis': 2, 'drone_zeus': 2})))
        self.assertEqual(old.k['gear']['drone'], {'drone_iris': 8, 'drone_apis': 1, 'drone_zeus': 1})   # an old save is repaired
        b.k['gear']['drone'] = {'drone_flax': 2}
        for key in ('aggression', 'risk', 'ambition'):
            for v in (0.0, 1.0):
                b.o = lambda k, key=key, v=v: v if k == key else 0.5
                self.assertEqual(AP.formation_preference(b), 'drone_formation_default')

    def test_shopping_prefers_filling_slots_and_saves_for_big_goals(self):
        from bot import playstyle as PL
        b = Bot(dict(no=1, name='s', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
        PL.profile(b).update(spend='balanced', quirks=[])          # a balanced pilot with a perfect money sense (playstyle.py)
        PL.state(b)['skill']['economy'] = 1.0
        b.k['credits'] = 15000
        self.assertEqual(SHOP.candidate(b)[0][3], 'equipment_extra_repbot_rep-1')     # a repair bot is worth it early
        b.permission = {'extras': False}
        b._candidates = None
        now, goal = SHOP.candidate(b)
        self.assertIsNone(now)                                  # saves for the upgrade in reach instead of buying cheap filler
        self.assertEqual(goal[3], 'equipment_weapon_laser_sll-01')
        b.k['credits'] = 80000
        self.assertEqual(SHOP.candidate(b)[0][3], 'equipment_weapon_laser_sll-01')
        b.k['credits'] = 15000                                   # an impulsive pilot does not save: it buys the filler now
        PL.profile(b)['spend'] = 'impulsive'
        b._candidates = None
        self.assertIsNotNone(SHOP.candidate(b)[0])
        b.k['credits'] = 0
        self.assertIsNone(SHOP.candidate(b)[0])
        self.assertIsNotNone(SHOP.candidate(b)[1])

    def test_death_sends_bot_home_and_remembers_killer(self):
        y = MGR.Manager(package(2), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        b.k['map'] = 3
        S.death(b, y, reason='player', killer='Nova', now=T0)
        self.assertEqual(b.game_map, K.ev(b.company))
        self.assertGreater(b.dead_until, T0)
        self.assertIn('Nova', b.memory.grudges(now=T0))


class SimpleMode(unittest.TestCase):
    def test_bots_stay_on_their_map_and_respawn_there(self):
        from bot import simple
        y = MGR.Manager(dict(mode='simple', settings=dict(simple_maps={'X-1': 1, 'X-3': 1, '4-5': 1}),
                             roster=PS.generate_roster(6, 7)), None, log=lambda *_: None, now=T0)
        self.assertTrue(all(b.online for b in y.bots))
        maps = {b.uid: b.game_map for b in y.bots}
        self.assertEqual(sorted(K.H.name(m) for m in maps.values()), ['1-1', '1-3', '2-1', '2-3', '3-1', '3-3', '4-5'])
        x1 = next(b for b in y.bots if K.H.name(b.game_map) == '1-1')
        top = next(b for b in y.bots if K.H.name(b.game_map) == '4-5')
        self.assertGreater(top.value()['power'], 5 * x1.value()['power'])
        S.death(top, y, reason='npc', now=T0)
        now = T0
        for _ in range(720):
            now += 5
            y.tick(now)
        self.assertEqual({b.uid: b.game_map for b in y.bots}, maps)
        self.assertTrue(all(b.target is None or b.target.name == 'simple' for b in y.bots))


class FakeChat:
    def __init__(self):
        self.rooms, self.whispers = [], []

    def broadcast(self, path, msg, ep, user):
        self.rooms.append((path, msg, user['userId']))
        return 1

    def bot_whisper(self, to, msg, ep, user):
        self.whispers.append((to, msg, user['userId']))
        return True


class FakeSession:
    def __init__(self, p):
        self.profile, self.world, self.social, self.got = p, None, None, []

    def send(self, msgs, note=None):
        self.got.extend(msgs)


def society_profile(b):
    from bot import society
    return society.profile(b)


class Society(unittest.TestCase):
    """Bots inside the game's social systems: community registry, groups, whispers, help calls, clans."""

    def setUp(self):
        import game
        import clan as KL
        import community as TP
        from unittest.mock import patch
        from bot import society
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(factionId=1, userName='Nova', level=10)
        self.s = FakeSession(self.p)
        patches = [patch.object(game, 'PROFILE', self.p), patch.object(game, 'CURRENT', self.s), patch.object(KL, 'FILE', None),
                   patch.dict(KL.CLANS, {}, clear=True), patch.object(TP, 'BOTS', None)]
        for x in patches:
            x.start()
            self.addCleanup(x.stop)
        roster = PS.generate_roster(31, 12, company_distribution=(1, 0, 0))
        self.y = MGR.Manager(dict(mode='normal', settings=dict(catchup_hours=0, signup_sec=0), roster=roster), None, log=lambda *_: None)
        self.chat = FakeChat()
        society.register(self.y, self.chat)
        self.y.society = True
        self.now = time.time()
        for b in self.y.bots:
            self.y.entry(b, self.now)
            b.session_end = self.now + 1e6
        self.y.outgoing = []
        society._PEOPLE['t'] = 0

    def advance(self, seconds, step=5):
        for _ in range(int(seconds / step)):
            self.now += step
            self.y.tick(self.now)

    def test_bots_are_in_the_community(self):
        import community as TP
        everyone = TP.all_()
        b = self.y.bots[0]
        self.assertIn(b.uid, everyone)
        self.assertEqual(TP.find(name=b.name.upper()).uid, b.uid)
        self.assertIsNotNone(everyone[b.uid].session)

    def test_group_invite_is_answered_after_a_human_delay(self):
        import group as GR
        import community as TP
        b = max(self.y.bots, key=lambda x: x.o('sociability'))
        b.memory.event('Nova', 'helped_me', self.now)
        b.memory.event('Nova', 'helped_me', self.now)
        GR.handle(TP.find(uid=self.p.user_id), 'InvitationCreationRequest', {'name': b.name})
        self.assertTrue(b.pending)
        self.advance(60)
        self.assertFalse(b.pending)
        g = GR.group_of(b.uid)
        if g is not None:
            self.addCleanup(GR.handle, TP.find(uid=self.p.user_id), 'LeaveGroupRequest', {})
            self.assertIn(self.p.user_id, g.members)
            self.assertIn('group', ((b.k.get('intent') or {}).get('target'), b.k.get('target')))   # the intent, or the group order's goal (PR #47 clears the intent)

    def test_whisper_to_bot_gets_a_reply(self):
        b = self.y.bots[0]
        self.assertTrue(self.y.incoming_whisper(b.name.lower(), 'greeting', {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}))
        self.assertFalse(self.y.incoming_whisper('nobody', 'greeting', {'userId': 'Nova'}))
        self.advance(60)
        self.assertTrue(any(w[0] == 'Nova' and w[2] == b.name for w in self.chat.whispers))

    def test_help_call_sends_some_bots_to_the_map(self):
        for b in self.y.bots:
            b.k['level'] = 6
            b.k['personality']['traits']['helpfulness'] = 0.95
        self.y.incoming_chat('/room/faction/1/', '1-3 yardim edin vru var', {'userId': 'Nova', 'id': '1', 'factionId': '1'})
        self.advance(10)
        helpers = [b for b in self.y.bots if (b.k.get('intent') or {}).get('target') == 'assist']
        self.assertTrue(1 <= len(helpers) <= 3)
        self.assertEqual(helpers[0].k['intent']['plan']['map'], 3)
        self.advance(60)
        self.assertTrue(any(r[0] == '/room/faction/1/' for r in self.chat.rooms))

    def test_leader_bot_founds_clan_and_judges_applications(self):
        import clan as KL
        from bot import society
        b = self.y.bots[0]
        b.k['personality']['archetype'] = 'leader'
        b.k['level'], b.k['credits'] = 12, 2_000_000
        for _ in range(40):
            if b.k.get('clan'):
                break
            b.next_social = 0
            society.clan_actions(self.y, b, self.now)
        self.assertTrue(b.k.get('clan'))
        k = KL.CLANS[b.k['clan']]
        self.assertEqual(k['leader'], b.name.lower())
        self.assertLess(b.k['credits'], 2_000_000)
        self.p.d['pilot']['credits'] = 100000
        KL.Clan(self.p).handle('ApplyClanRequest', {'clanId': k['id'], 'message': 'hi'})
        self.assertTrue(k['applications'])
        society.clan_actions(self.y, b, self.now)
        self.now += 400
        society.clan_actions(self.y, b, self.now)
        self.assertFalse(k['applications'])

    def test_clan_member_limit_setting_holds_for_players_and_bots(self):
        """clan_max_members: a full clan takes no application, a bot leader declines the ones that waited, bots skip full clans and found more."""
        import clan as KL
        from bot import interaction, society
        real = KL.SET.get
        limit = {'clan_max_members': 2, 'clan_unlimited': False}
        patcher = patch.object(KL.SET, 'get', lambda key, *a: limit[key] if key in limit else real(key, *a))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.y.settings['bots_per_clan'] = 100                              # one clan for the pack, but the limit asks for one per two pilots
        leaders = self.y.bots[:2]
        for b in leaders:
            b.k['level'], b.k['credits'] = 12, 5_000_000
            b.k['personality']['archetype'] = 'leader'
            for _ in range(60):
                if b.k.get('clan'):
                    break
                society.clan_actions(self.y, b, self.now)
        self.assertTrue(all(b.k.get('clan') for b in leaders))
        b, k = leaders[0], KL.CLANS[leaders[0].k['clan']]
        k['company'] = 0
        self.assertFalse(KL.is_full(k))
        self.p.d['pilot']['credits'] = 100000
        KL.Clan(self.p).handle('ApplyClanRequest', {'clanId': k['id'], 'message': 'hi'})
        self.assertEqual(len(k['applications']), 1)
        k['members']['other'] = {'name': 'Other', 'uid': 1, 'level': 9}     # the last place goes to someone else meanwhile
        self.assertTrue(KL.is_full(k))
        interaction.make_promise(b, 'clan', 'Nova', self.now)               # not even a promise makes room
        society.clan_actions(self.y, b, self.now)
        self.now += 400
        society.clan_actions(self.y, b, self.now)
        self.assertFalse(k['applications'])
        self.assertEqual(set(k['members']), {b.name.lower(), 'other'})
        k['rejected'] = []
        out = KL.Clan(self.p).handle('ApplyClanRequest', {'clanId': k['id'], 'message': 'hi'})
        self.assertFalse(out[0][1]['success'])
        self.assertIsNone(society.pick_clan(self.y, self.y.bots[5], [k]))
        limit['clan_max_members'] = 1                                       # lowered: the members stay
        self.assertTrue(KL.is_full(k))
        self.assertEqual(len(k['members']), 2)
        limit['clan_unlimited'] = True
        self.assertFalse(KL.is_full(k))
        k['members'].update({'m%d' % i: {'name': 'M%d' % i, 'uid': 10 + i, 'level': 9} for i in range(60)})
        self.assertIs(society.pick_clan(self.y, self.y.bots[5], [k]), k)    # bots used to skip clans of 50 even without a limit

    def test_aggressive_clan_leader_declares_war_on_another_company_and_the_other_accepts_peace(self):
        import clan as KL
        from bot import society
        leaders = self.y.bots[0], self.y.bots[1]
        self.y.settings['bots_per_clan'] = 1                                # room for two bot clans in a small pack
        for b, company in zip(leaders, (1, 2)):
            b.k['company'], b.k['level'], b.k['credits'] = company, 12, 5_000_000
            b.k['personality']['archetype'] = 'leader'
            for _ in range(40):
                if b.k.get('clan'):
                    break
                society.clan_actions(self.y, b, self.now)
            self.assertTrue(b.k.get('clan'))
        a, c = leaders
        a.k['personality']['traits']['aggression'] = 1.0
        credits = a.k['credits']
        with patch.object(a.r, 'random', return_value=0.0):
            society.diplomacy(self.y, a, KL.CLANS[a.k['clan']], KL.Clan(society.profile(a)), self.now)
        self.assertEqual(society.clan_relation(a, c), 3)
        self.assertEqual(a.k['credits'], credits - KL.WAR_COST)          # the leader paid the war into the clan bank
        self.assertEqual(a.events[-1]['type'], 'diplomacy')
        c.k['personality']['traits']['aggression'] = 0.0                   # the peaceful side asks for peace ...
        with patch.object(c.r, 'random', return_value=0.0):
            society.diplomacy(self.y, c, KL.CLANS[c.k['clan']], KL.Clan(society.profile(c)), self.now)
        self.assertTrue(KL.CLANS[a.k['clan']]['diplomacy_requests'])
        a.k['personality']['traits']['aggression'] = 0.0                   # ... and the other leader accepts it
        with patch.object(a.r, 'random', return_value=0.0):
            society.diplomacy(self.y, a, KL.CLANS[a.k['clan']], KL.Clan(society.profile(a)), self.now)
        self.assertEqual(society.clan_relation(a, c), 0)


    # ------------------------------------------------------------ requests through chat and mail (etkilesim)
    def nova(self):
        import community as TP
        return TP.find(uid=self.p.user_id)

    def leave_groups(self):
        import group as GR
        for b in self.y.bots:
            if GR.group_of(b.uid) is not None:
                from bot import society
                GR.handle(society.person(b), 'LeaveGroupRequest', {})
        if GR.group_of(self.p.user_id) is not None:
            GR.handle(self.nova(), 'LeaveGroupRequest', {})
        GR.INVITES.clear()

    def test_open_group_call_gets_one_bot_to_invite_and_it_then_joins_the_player(self):
        import group as GR
        self.addCleanup(self.leave_groups)
        for b in self.y.bots:
            b.k['personality']['traits']['sociability'] = 1.0
            b.memory.event('Nova', 'helped_me', self.now)
        self.y.incoming_chat('/room/faction/1/', 'who wants to group up with me? lets do quests', {'userId': 'Nova', 'id': str(self.p.user_id),
                                                                                                 'factionId': '1'})
        self.advance(5)
        self.assertFalse([d for d in GR.INVITES if d[1] == self.p.user_id])     # first he types his answer ...
        self.advance(40)
        invites = [d for d in GR.INVITES if d[1] == self.p.user_id]
        self.assertEqual(len(invites), 1)                              # ... then one pilot invites, like in a real chat
        b = next(x for x in self.y.bots if x.uid == invites[0][0])
        self.assertTrue(any(r[2] == b.name for r in self.chat.rooms))     # ("sent inv")
        GR.handle(self.nova(), 'InvitationAcceptRequest', {'inviterId': b.uid})
        self.advance(10)
        self.assertIn(self.p.user_id, GR.group_of(b.uid).members)
        self.assertIn('group', ((b.k.get('intent') or {}).get('target'), b.k.get('target')))   # the intent, or the group order's goal (PR #47 clears the intent)  # the bot now flies with the player

    def test_bot_says_inv_me_when_the_player_already_leads_a_group_and_accepts_his_invite(self):
        import group as GR
        from bot import interaction as IX
        self.addCleanup(self.leave_groups)
        a, b = self.y.bots[0], self.y.bots[1]
        a.r.random = lambda: 0.0
        if GR.group_of(a.uid) is not None:                                    # a joined another bot's group earlier (load-dependent)
            from bot import society
            GR.handle(society.person(a), 'LeaveGroupRequest', {})
        GR.handle(self.nova(), 'InvitationCreationRequest', {'name': a.name})
        self.advance(60)
        self.assertIsNotNone(GR.group_of(self.p.user_id))                  # Nova leads a group with a
        if GR.group_of(b.uid) is not None and b.uid not in GR.group_of(self.p.user_id).members:
            from bot import society                                          # b joined another bot's group while time ran (load-dependent)
            GR.handle(society.person(b), 'LeaveGroupRequest', {})
        b.r.random = lambda: 0.0
        k = IX.decision(self.y, b, 'group', 'Nova', {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}, None, 'group?', self.now)
        self.assertEqual((k['accept'], k['action'], k['template'][0]), (True, None, 'inv_me'))
        b.r.random = lambda: 0.99                                        # in a bad mood later: the promise still holds
        GR.handle(self.nova(), 'InvitationCreationRequest', {'name': b.name})
        self.advance(60)
        self.assertIn(b.uid, GR.group_of(self.p.user_id).members)

    def test_friend_bot_greets_the_player_and_a_group_offer_answered_yes_becomes_an_invite(self):
        import group as GR
        from bot import interaction as IX
        self.addCleanup(self.leave_groups)
        b = self.y.bots[0]
        for _ in range(3):
            b.memory.event('Nova', 'helped_me', self.now)
        self.advance(60)
        self.assertTrue(any(w[0] == 'Nova' and w[2] == b.name for w in self.chat.whispers))    # "yo Nova, wb"
        IX.make_offer(b, 'group', 'Nova', self.now)                                       # later: "wanna group up?"
        b.r.random = lambda: 0.99                                                        # (would refuse on a whim)
        self.y.incoming_whisper(b.name, 'sure', {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'})
        self.advance(30)
        self.assertIn((b.uid, self.p.user_id), GR.INVITES)

    def test_pm_me_in_a_channel_gets_a_real_whisper(self):
        for b in self.y.bots:
            b.k['personality']['traits'].update(sociability=1.0, helpfulness=1.0)
        self.y.incoming_chat('/room/faction/1/', 'can someone send private message to me', {'userId': 'Nova', 'id': str(self.p.user_id),
                                                                                         'factionId': '1'})
        self.advance(40)
        self.assertEqual(len([w for w in self.chat.whispers if w[0] == 'Nova']), 1)

    def test_grouped_bot_talks_in_group_chat_now_and_then(self):
        import group as GR
        self.addCleanup(self.leave_groups)
        a = self.y.bots[0]
        a.r.random = lambda: 0.0
        GR.handle(self.nova(), 'InvitationCreationRequest', {'name': a.name})
        self.advance(60)
        self.assertIn(a.uid, GR.group_of(self.p.user_id).members)
        self.advance(1100)
        self.assertTrue(any('/room/group/' in r[0] and r[2] == a.name for r in self.chat.rooms))

    def test_group_members_follow_the_player_when_asked_in_group_chat(self):
        import group as GR
        self.addCleanup(self.leave_groups)
        a = self.y.bots[0]
        a.k['level'] = 10
        a.k['ep'] = max(a.k['ep'], next(e for e in range(0, 10 ** 9, 1000) if __import__('player_profile').level_for(e) >= 10))   # (the level follows the EP)
        a.r.random = lambda: 0.0
        GR.handle(self.nova(), 'InvitationCreationRequest', {'name': a.name})
        self.advance(60)
        self.assertIn(a.uid, GR.group_of(self.p.user_id).members)
        del a.r.random                                              # (only to accept: with it every fight is lost and the bot takes a break)
        a.events[:] = [e for e in a.events if e['type'] != 'death']
        self.y.incoming_chat('/room/group/%d/' % GR.group_of(self.p.user_id).id, 'come to 1-3 guys',
                            {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'})
        self.advance(30)
        from bot import group_orders as GO                          # PR #47: a group order now ("come to 1-3": farm on 1-3)
        self.assertEqual(GO.destination(a), 3)
        self.assertEqual(a.k.get('target'), 'group')
        self.assertEqual(a.plan.get('map'), 3)

    def test_group_order_break_after_repeated_deaths(self):
        """PR #47: a bot that keeps dying under the group order takes a break, says so in group chat and comes back after it."""
        import group as GR
        from bot import group_orders as GO
        self.addCleanup(self.leave_groups)
        a = self.y.bots[0]
        a.r.random = lambda: 0.0
        GR.handle(self.nova(), 'InvitationCreationRequest', {'name': a.name})
        self.advance(60)
        self.assertIn(a.uid, GR.group_of(self.p.user_id).members)
        del a.r.random
        a.events[:] = [e for e in a.events if e['type'] != 'death']
        a.__dict__.pop('order_break', None)
        self.assertIsNotNone(GO.active(a, self.y))
        now = a.hour()
        for i in range(GO.BREAK_DEATHS):
            a.event('death', now - 30 + i)
        self.assertIsNone(GO.active(a, self.y))
        said = len(self.chat.rooms)
        a.next_decision = now
        self.advance(60)                                            # (it decides once it is alive again)
        self.assertTrue(any('/room/group/' in r[0] and r[2] == a.name for r in self.chat.rooms[said:]))
        self.assertNotEqual(a.k.get('target'), 'group')
        from bot import brain as BR
        self.assertFalse(BR.GOALS['group'].eligible(a, None))          # not picked again during the break
        self.advance(GO.BREAK_SEC + 10)
        self.assertIsNotNone(GO.active(a, self.y))

    def test_quest_help_is_a_group_request_not_a_pvp_help_call(self):
        import group as GR
        from bot import speech as SPC
        self.assertEqual(SPC.intent('can someone help me with a quest?')[0], 'quest')
        self.assertEqual(SPC.intent('help, vru attacking me on 1-3')[0], 'assist')
        self.addCleanup(self.leave_groups)
        for b in self.y.bots:
            b.k['personality']['traits']['sociability'] = 1.0
            b.memory.event('Nova', 'helped_me', self.now)
        self.y.incoming_chat('/room/faction/1/', 'can someone help me with a quest?', {'userId': 'Nova', 'id': str(self.p.user_id),
                                                                                    'factionId': '1'})
        self.advance(45)
        self.assertEqual(len([d for d in GR.INVITES if d[1] == self.p.user_id]), 1)       # a group invite ...
        self.assertFalse([b for b in self.y.bots if (b.k.get('intent') or {}).get('target') == 'assist'])   # ... not a PvP rescue

    def test_duel_challenge_is_taken_by_an_enemy_bot_and_declined_by_teammates(self):
        from bot import interaction as IX
        who = {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}
        mate = self.y.bots[0]
        k = IX.decision(self.y, mate, 'duel', 'Nova', who, None, 'who wants to duel me', self.now)
        self.assertEqual((k['accept'], k['template'][0]), (False, 'duel_same'))           # same company: no fight
        foe = self.y.bots[1]
        foe.k['company'], foe.k['level'] = 2, 20
        foe.k['personality']['traits'].update(aggression=1.0, rivalry=1.0)
        foe.r.random = lambda: 0.0
        k = IX.decision(self.y, foe, 'duel', 'Nova', who, '4-4', '1v1 me on 4-4', self.now)
        self.assertTrue(k['accept'])
        IX.apply(self.y, foe, k)
        self.assertEqual(foe.k['intent']['target'], 'duel')
        self.assertEqual(foe.k['intent']['plan'], {'map': 16, 'name': 'Nova'})

    def test_where_are_you_and_come_here_are_answered_truthfully(self):
        from bot import interaction as IX
        b = self.y.bots[0]
        b.k['level'] = 10
        who = {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}
        k = IX.decision(self.y, b, 'followup', 'Nova', who, None, 'where are you?', self.now)
        import map_links as H
        self.assertEqual(k['template'], ('used_in', {'map': H.name(b.game_map)}))
        b.r.random = lambda: 0.0
        k = IX.decision(self.y, b, 'followup', 'Nova', who, '1-3', 'come to 1-3', self.now)
        IX.apply(self.y, b, k)
        self.assertEqual(b.k['intent']['plan']['map'], 3)
        b.k['level'] = 1
        k = IX.decision(self.y, b, 'followup', 'Nova', who, '1-5', 'come to 1-5', self.now)
        self.assertEqual((k['accept'], k['template'][0]), (False, 'cant_come'))   # level too low: says so instead of promising

    # ------------------------------------------------------------ renamed and deleted bots everywhere (name_log)
    def nova_clan_with(self, *bots):
        import clan as KL
        self.p.d['pilot']['credits'] = 1_000_000
        out = KL.Clan(self.p).handle('FoundClanRequest', {'clanTag': 'NOVA', 'clanName': 'Novas', 'clanDescription': 'x'})
        self.assertTrue(out[0][1]['success'])
        k = KL.clan_of(self.p)
        for b in bots:
            k['members'][b.name.lower()] = {'name': b.name, 'uid': b.uid, 'company': b.company, 'level': 1, 'rank': 0}
        KL.changed(k)
        return k

    def befriend(self, b):
        import contacts as CT
        CT.save(self.p)['friend'].append(b.name)
        CT.save(society_profile(b))['friend'].append('Nova')

    def test_a_renamed_bot_is_renamed_in_clans_contacts_and_other_bots_memory_while_playing(self):
        import name_log as AC
        import clan as KL
        import contacts as CT
        b, o = self.y.bots[0], self.y.bots[1]
        k = self.nova_clan_with(b)
        self.befriend(b)
        o.memory.event(b.name, 'group', self.now)
        old = b.name
        AC.add([{'type': 'name', 'old': old, 'new': 'NewName77'}])
        self.assertEqual(self.y.apply_name_log(), 1)                  # the panel's channel call while the game runs
        self.assertEqual(b.name, 'NewName77')
        self.assertIs(self.y.name_index['newname77'], b)
        self.assertIn('newname77', k['members'])
        self.assertNotIn(old.lower(), k['members'])
        self.assertIn('newname77', self.p.d['clan']['members'])          # the player's copy of his clan too
        self.assertIn('NewName77', CT.save(self.p)['friend'])
        self.assertNotIn(old, CT.save(self.p)['friend'])
        self.assertGreater(o.memory.relation('NewName77'), 0)
        self.assertEqual(society_profile(b).d['pilot']['userName'], 'NewName77')

    def test_a_deleted_bot_leaves_every_clan_and_contact_list_and_a_bot_led_clan_passes_to_the_player(self):
        import name_log as AC
        import clan as KL
        import contacts as CT
        from bot import society
        leader, member = self.y.bots[0], self.y.bots[1]
        leader.k['personality']['archetype'] = 'leader'
        leader.k['level'], leader.k['credits'] = 12, 3_000_000
        for _ in range(40):
            if leader.k.get('clan'):
                break
            society.clan_actions(self.y, leader, self.now)
        k = KL.CLANS[leader.k['clan']]
        k['members']['nova'] = {'name': 'Nova', 'uid': self.p.user_id, 'company': 1, 'level': 10, 'rank': 0}
        k['members'][member.name.lower()] = {'name': member.name, 'uid': member.uid, 'company': 1, 'level': 1, 'rank': 0}
        self.befriend(member)
        AC.add([{'type': 'delete', 'name': leader.name}, {'type': 'delete', 'name': member.name}])
        AC.apply_clans(KL)
        self.assertEqual(set(k['members']), {'nova'})
        self.assertEqual(k['leader'], 'nova')                            # the clan is the player's now, not gone
        self.assertNotIn(member.name, CT.save(self.p)['friend'])

    def test_offline_changes_reach_the_players_clan_copy_at_login(self):
        import name_log as AC
        import clan as KL
        b, c = self.y.bots[0], self.y.bots[1]
        k = self.nova_clan_with(b, c)
        cid = k['id']
        KL.CLANS.clear()                                              # another session: only the player's copy remains
        AC.add([{'type': 'name', 'old': b.name, 'new': 'Renamed01'}, {'type': 'delete', 'name': c.name}])
        m = KL.bind(self.p, log=lambda *_: None)
        self.assertEqual(m['id'], cid)
        self.assertEqual(set(m['members']), {'nova', 'renamed01'})

    def test_the_panel_logs_renames_shrinking_and_deletion(self):
        import name_log as AC
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "panel"))
        import bots as BTP
        pid = BTP.create('Ad Kaydi Deneme', count=12)
        d = BTP.read(pid)
        n = AC.last()
        BTP.bot_name(pid, d['roster'][0]['no'], 'Renamed02')
        BTP.roster(pid, count=10)
        BTP.remove(pid)
        ev = AC.events_since(n)
        self.assertEqual(ev[0], dict(ev[0], type='name', old=d['roster'][0]['name'], new='Renamed02'))
        self.assertEqual([e['name'] for e in ev[1:3]], [x['name'] for x in d['roster'][10:12]])
        self.assertEqual(len([e for e in ev if e['type'] == 'delete']), 2 + 10)

    def test_clan_leader_tells_the_player_to_apply_and_accepts_him(self):
        import clan as KL
        from bot import society
        b = self.y.bots[0]
        b.k['personality']['archetype'] = 'leader'
        b.k['level'], b.k['credits'] = 12, 3_000_000
        for _ in range(40):
            if b.k.get('clan'):
                break
            society.clan_actions(self.y, b, self.now)
        k = KL.CLANS[b.k['clan']]
        self.y.incoming_whisper(b.name, 'is your clan recruiting?', {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'})
        self.advance(30)
        self.assertTrue(any(w[0] == 'Nova' and k['tag'].lower() in w[1].lower() for w in self.chat.whispers))   # bots write lower case
        self.p.d['pilot']['credits'] = 100000
        KL.Clan(self.p).handle('ApplyClanRequest', {'clanId': k['id'], 'message': 'hi'})
        b.r.random = lambda: 0.99                                         # would normally refuse; the promise holds
        for _ in range(3):
            society.clan_actions(self.y, b, self.now)
            self.now += 400
        self.assertIn('nova', k['members'])

    def test_bot_reads_a_mail_and_answers_it_by_mail(self):
        import mail as PS
        b = self.y.bots[0]
        out = PS.Mail(self.p, log=lambda *_: None).handle('UserMessageSendRequest', {
            'recipients': [b.name], 'subject': 'hey', 'body': 'wanna group up later?', 'recipientType': 'user'})
        self.assertTrue(out[0][1]['success'])
        self.assertTrue(b.k['mailer']['incoming'])                           # the bot's mailbox is part of its save
        self.advance(900)
        self.assertEqual(b.k['mailer']['incoming'][0]['state'], PS.READ)
        got = [r for r in self.p.d['mailer']['incoming'] if r.get('sender') == b.name]
        self.assertTrue(got and got[0]['subject'].startswith('Re: '))

    def test_new_bots_bid_on_cheap_useful_auction_lots(self):
        import auction as MZ
        from bot import society
        from bot import playstyle as PL
        b = self.y.bots[0]
        society.profile(b)
        b.k['credits'] = 60000
        PL.state(b)['auction'] = True                     # a session in which it looks at the auction (playstyle.on_login)
        PL.profile(b)['spend'] = 'balanced'
        b.r.random = lambda: 0.0
        b.r.choice = lambda seq: next(l for l in seq if l['loot'] == 'ammunition_laser_mcb-25') if seq and isinstance(seq[0], dict) \
            else seq[0]
        society.auction(self.y, b, self.now)
        self.assertTrue(any(k.endswith('ammunition_laser_mcb-25') for k in b.k['auction']['bids']))
        self.assertLess(b.k['credits'], 60000)


class BotShips(unittest.TestCase):
    def test_tough_aliens_get_double_ammo_from_stock(self):
        from types import SimpleNamespace as NS
        from bot import weapons as WP
        b = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(5), 'grinder')))
        b.k['personality']['traits']['frugality'] = 0.0
        b.k['stock'] = {WP.LCB: 100, WP.MCB25: 10}
        n = NS(bot=b)
        saimon, lordakia = NS(bot=None, d=K.NPC['types']['75']), NS(bot=None, d=K.NPC['types']['71'])
        self.assertEqual(BG._ammo(n, 1, saimon, None), WP.MCB25)
        for _ in range(9):
            BG._ammo(n, 1, saimon, None)
        self.assertNotIn(WP.MCB25, b.k['stock'])                       # one round per laser per shot
        self.assertEqual(BG._ammo(n, 1, saimon, None), WP.LCB)     # x2 ran out: back to x1
        self.assertEqual(BG._ammo(n, 2, lordakia, None), WP.LCB)
        b.k['stock'] = {}
        self.assertIsNone(BG._ammo(n, 3, lordakia, None))          # no ammo, no shot
        self.assertGreater(BG._fire(b, ammo=WP.MCB25), BG._fire(b) * 1.2)

    def test_abstract_hunting_spends_ammo_and_restocks(self):
        from bot import weapons as WP
        b = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(5), 'grinder')))
        for _ in range(60):
            S.farm(b, 30, None)
        self.assertLess(b.k['stock'].get(WP.LCB, 0), 1000)
        self.assertLess(b.k['stock'].get(WP.ROCKETS[0], 0), 20)       # rockets were fired too
        b.k['stock'] = {}
        b.k['credits'] = 50000
        kills = b.k['stats'].get('npc', 0)
        S.farm(b, 600, None)
        self.assertEqual(b.k['stats'].get('npc', 0), kills)           # nothing to shoot with
        self.assertGreater(WP.resupply(b).get(WP.LCB, 0), 0)
        self.assertLess(b.k['credits'], 50000)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(factionId=1, userName='Nova')
        self.sent = []
        self.y = MGR.Manager(package(3, seed=21), None, log=lambda *_: None)
        MGR.ACTIVE = self.y
        self.addCleanup(setattr, MGR, 'AKTIF', None)

    def world(self, map_id, x=10000, y=6000):
        self.p.d['position'].update(mapId=map_id, x=x, y=y)
        w = world_module.World(self.p, self.sent.extend, lambda t: None, map_id)
        w.hero = world_module.Mover(x, y)
        return w

    def embody(self, w, b, x, y):
        now = time.time()
        b.k['map'] = int(w.map_id)
        b.k['x'], b.k['y'] = x, y
        self.y.entry(b, now)
        b.session_end = now + 1e6
        w._bot_t = 0
        BG.tick(w, now)
        return b.body

    def test_bot_appears_as_a_player_ship(self):
        w = self.world(3)
        b = self.y.bots[0]
        n = self.embody(w, b, 10300, 6000)
        self.assertIs(w.npcs[b.uid], n)
        create = w.ship_create(n)[1]
        self.assertFalse(create['npc'])
        self.assertEqual((create['userName'], create['factionId'], create['typeId']), (b.name, b.company, 'ship_phoenix'))

    def test_player_kill_pays_pvp_reward_and_bot_goes_home(self):
        w = self.world(13)
        b = next(x for x in self.y.bots if x.company != 1) if any(x.company != 1 for x in self.y.bots) else self.y.bots[0]
        b.k['company'] = 2
        n = self.embody(w, b, 10300, 6000)
        w.view_tick(time.time())
        self.assertIn(n.id, w.visible)
        ep = self.p.d['pilot'].get('ep', 0)
        with w.lock:
            w.hit_npc(n.id, 10 ** 8, 1)
        self.assertNotIn(n.id, w.npcs)
        # the wikis' destroy reward of a Phoenix: 100 EP, 0 honor (items.json player_kill, audit 2026-11-22)
        self.assertGreater(self.p.d['pilot'].get('ep', 0), ep)
        self.assertEqual(b.k['stats'].get('death'), 1)
        self.assertIn('Nova', b.memory.grudges())
        self.assertIn('ShipDestroyedCommand', [m[0] for m in self.sent])

    def test_own_faction_bot_is_protected_on_start_maps(self):
        w = self.world(1)
        b = self.y.bots[0]
        b.k['company'] = 1
        n = self.embody(w, b, 10300, 6000)
        self.assertTrue(BG.attack_error(w, n))
        hp = n.hp
        with w.lock:
            w.hit_npc(n.id, 5000, 1)
        self.assertEqual(n.hp, hp)

    def test_bot_kill_rewards_bot_not_player(self):
        w = self.world(1, 5000, 5000)
        b = self.y.bots[0]
        b.k['company'] = 1
        n = self.embody(w, b, 12000, 6000)
        m = world_module.NPC(91001, '84', 12300, 6000)
        w.npcs[m.id] = m
        m.hp, m.shield = 1, 0
        n.target = m.id
        ep = self.p.d['pilot'].get('ep', 0)
        with w.lock:
            for k in range(20):
                if m.id not in w.npcs:
                    break
                n.next_shot = 0
                BG.fire(w, n, time.time())
        self.assertNotIn(m.id, w.npcs)
        self.assertEqual(self.p.d['pilot'].get('ep', 0), ep)
        self.assertGreater(b.k['ep'], 0)
        self.assertTrue(any(t[1] == 'npc' for t in w.pending))       # the alien respawns

    def test_guard_aliens_do_not_chase_a_bot_beyond_the_leash(self):
        w = self.world(1, 5000, 5000)
        b = self.y.bots[0]
        b.k['company'] = 1
        n = self.embody(w, b, 12000, 6000)
        boss = world_module.NPC(91002, '84', 12000, 6500)
        w.npcs[boss.id] = boss
        m = world_module.NPC(91003, '84', 12000, 6200)
        w.npcs[m.id] = m
        m.guard, m.bot_target = (boss.id, dict(radius=(100, 300), leash=1000)), n.id
        m.attackers[n.id] = time.time()
        with w.lock:
            self.assertTrue(BG.npc_to_bot(w, m, time.time()))       # bot within the leash: still fought
            self.assertEqual(m.bot_target, n.id)
            m.bot_target, m.next_think, m.next_shot = n.id, 0, 0
            boss.mover = world_module.Mover(12000, 3000)                  # bot now 3000 from its caller
            m.mover = world_module.Mover(12000, 5000)
            self.assertFalse(BG.npc_to_bot(w, m, time.time()))
        self.assertIsNone(m.bot_target)

    def test_world_stop_removes_bot_ships_before_caching(self):
        w = self.world(3)
        b = self.y.bots[0]
        self.embody(w, b, 10300, 6000)
        w.stop()
        self.assertFalse(any(n.bot is not None for n in w.npcs.values()))
        self.assertIsNone(b.body)


class BotFixes(unittest.TestCase):
    def test_stale_exit_request_cleared_on_entry_and_while_session_runs(self):
        y = MGR.Manager(package(2), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        b.exit_request, b.logout_ready = T0, True
        y.entry(b, T0)
        self.assertFalse(b.exit_request or b.logout_ready)
        b.exit_request, b.logout_ready = T0, True
        b.session_end = T0 + 1000
        y.bot_tick(b, T0 + 1)
        self.assertFalse(b.exit_request or b.logout_ready)

    def test_bot_error_logs_the_bot_out(self):
        y = MGR.Manager(package(2), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        y.entry(b, T0)
        b._error = 9
        try:
            raise ValueError('x')
        except ValueError:
            y.bot_error(b)
        self.assertFalse(b.online)
        self.assertNotIn(b, y.on_map.get(b.game_map, set()))

    def test_rules_reminder_posts_from_the_second_round(self):
        from bot import moderation as MOD
        spoken = []
        mod = NS(moderator=True, online=True)
        y = NS(bots=[mod], speak=lambda *a, **k: spoken.append(a))
        with patch.object(MOD, 'is_open', lambda _y: True), patch.object(MOD.SPC, 'template', lambda *_: 'rules'):
            MOD.remind_rules(y, T0)
            self.assertIn('_mod_reminder', y.__dict__)
            self.assertFalse(spoken)
            MOD.remind_rules(y, y._mod_reminder + 1)
        self.assertEqual(len(spoken), 1)

    def test_simple_companies_survive_restart(self):
        from bot import simple
        pk = dict(mode='simple', settings=dict(simple_maps={'X-1': 3, 'X-3': 3}), roster=PS.generate_roster(6, 7))
        y = MGR.Manager(pk, None, log=lambda *_: None, now=T0)
        first = {b.k['no']: b.company for b in y.bots}
        for b in y.bots:
            b.k['company'] = pk['roster'][0]['company']          # what load() does from the roster
        simple.prepare(y, T0)
        self.assertEqual({b.k['no']: b.company for b in y.bots}, first)

    def test_setup_ranks_pads_to_four_names(self):
        from bot import clan_management as CMG
        for raw_names, want in (('Boss', ['Boss', 'Veteran', 'Member', 'Recruit']), ('A|B', ['A', 'B', 'Member', 'Recruit'])):
            asked = []
            kl = NS(handle=lambda kind, d, asked=asked: asked.append(d.get('newRank')) or {})
            k = {'ranks': []}
            with patch.object(CMG, 'raw', lambda b, key, v=raw_names: v), patch.object(CMG, 'save', lambda k: {}),                     patch.object(CMG, 'find_rank', lambda k, name: {'id': 1, 'name': name}), patch.object(CMG, 'is_successful', lambda o: True):
                CMG.setup_ranks(NS(r=NS(random=lambda: 0.9), event=lambda *a, **kw: None), k, kl)
            names = [a for a in asked if a]
            self.assertEqual(names, want, raw_names)


if __name__ == '__main__':
    unittest.main()


class Extras(unittest.TestCase):
    """CPUs and extras bought like a player and used where they matter."""

    def bot(self, level=10):
        b = Bot(dict(no=1, name='e', company=1, personality=PS.generate_personality(random.Random(6), 'grinder')))
        b.k['level'] = level
        b.k['gear']['ship'] = 'ship_goliath'
        return b

    def test_cargo_cpu_hm7_and_repair_bot_slot(self):
        from bot import extras as EX
        from bot.goals import selling as SA
        b = self.bot()
        cap = K.cargo_capacity(b.k['gear'])
        b.add(EX.CARGO_CPU)
        self.assertEqual(K.cargo_capacity(b.k['gear']), 2 * cap)
        b.add(EX.HM7)
        b.add_cargo({2: 100})
        g = SA.Selling()
        g.start(b, NS(y=None, now=T0))
        self.assertTrue(g.finished(b, None))
        self.assertEqual(b.cargo_fill(), 0)                           # sold where it stood
        self.assertEqual(EX.equipped(b)[EX.HM7], 99)
        b.add('equipment_extra_repbot_rep-1')
        b.add('equipment_extra_repbot_rep-3')
        self.assertEqual(EX.repair_level(b), 4)
        self.assertNotIn('equipment_extra_repbot_rep-1', EX.equipped(b))   # one repair bot at a time

    def test_jump_cpu_takes_the_bot_home_in_one_jump(self):
        from bot import extras as EX
        b = self.bot()
        b.add(EX.JP2)
        b.k['map'] = 19                                              # 1-7: far from 1-1
        self.assertTrue(S.go(b, 1))
        self.assertEqual(b.game_map, 1)
        self.assertIsNone(b.en_route)
        self.assertEqual(EX.equipped(b)[EX.JP2], 19)

    def test_cloak_lets_a_weak_bot_slip_away(self):
        from bot import extras as EX
        strong, weak = self.bot(), self.bot()
        weak.k['gear']['ship'] = 'ship_phoenix'
        weak.k['personality']['traits']['risk'] = 0.0
        weak.add(EX.CLOAK[1])
        result = S.encounter(strong, weak, None, T0)
        self.assertEqual(result[0], 'fled')
        self.assertEqual(EX.equipped(weak)[EX.CLOAK[1]], 9)


class LabSkylabTech(unittest.TestCase):
    """Refining and lab upgrades, the bot's own Skylab, Assembly tech items and the rocket launcher."""

    def bot(self, level=10, **summary):
        b = Bot(dict(no=1, name='l', company=1, personality=PS.generate_personality(random.Random(7), 'grinder')))
        b.k['level'] = level
        b.k['personality']['traits'].update(summary)
        return b

    def test_lab_refines_cargo_and_boosts_lasers_until_used_up(self):
        from bot import lab as LB, weapons as WP
        b = self.bot(ambition=0.9, rivalry=0.8, frugality=0.1)
        b.k['cargo'] = {'0': 400, '1': 300, '2': 300}
        dps0 = WP.grind_plan(b, 5000)[3]
        b.sell_cargo()
        self.assertEqual(LB.bonus(b, LB.LASER), 0.15)                   # Prometid on the lasers
        self.assertGreater(WP.grind_plan(b, 5000)[3], dps0 * 1.1)
        remaining = b.k['lab']['0'][1]
        LB.spend(b, LB.LASER, remaining)
        self.assertEqual(LB.bonus(b, LB.LASER), 0.0)
        frugal = self.bot(ambition=0.1, rivalry=0.1, frugality=0.95)
        frugal.k['cargo'] = {'0': 400, '1': 300}
        frugal.sell_cargo()
        self.assertFalse(frugal.k.get('lab'))                          # sells instead

    def test_skylab_produces_upgrades_and_ships_ore(self):
        from bot import skylab as SK
        b = self.bot()
        b.k['credits'] = 10 ** 7
        st = SK.state(b, T0)
        now = T0
        for _ in range(24):
            now += 3600
            SK.invest(b, now)
        self.assertGreater(sum(SK.level(st, m) for m in st['mod']), 10)
        self.assertLess(b.k['credits'], 10 ** 7)
        b.hour = lambda: now
        SK.carry(b, now, 10 ** 6)                                       # earlier quota used up
        got = SK.carry(b, now + 3600, 10 ** 6)
        self.assertAlmostEqual(sum(got.values()), 3600 / SK.TRANSPORT_SEC, delta=2)       # 500 per hour
        b.permission = {'skylab': False}
        self.assertIsNone(SK.invest(b, now + 7200))

    def test_assembly_tech_items_and_launcher(self):
        from bot import technology as TECH, weapons as WP
        b = self.bot(level=12, aggression=0.9, risk=0.5, frugality=0.1)
        b.k['uridium'] = 100000
        made = TECH.produce(b)
        self.assertIn('tech_backup-shields', made)
        self.assertLess(b.k['uridium'], 100000)
        self.assertGreater(TECH.pvp_factor(b), 1.1)
        b.add(TECH.HST[1])
        b.k['stock'][TECH.LAUNCHER_ROCKETS[1]] = 50
        b.k['gear']['ship'] = 'ship_phoenix'
        with_l = WP.grind_plan(b, 10 ** 6)[2]
        self.assertGreater(with_l, TECH.launcher_dps(b, TECH.LAUNCHER_ROCKETS[1]) * 0.99)
        WP.consume(b, 10 ** 6, *WP.grind_plan(b, 10 ** 6))
        self.assertLess(b.k['stock'].get(TECH.LAUNCHER_ROCKETS[1], 0), 50)


class LootGatesPasses(unittest.TestCase):
    """Booty boxes and keys, the Assembly, Galaxy Gates, Battle Pass, Season Pass and event boxes."""

    def bot(self, **summary):
        b = Bot(dict(no=1, name='g', company=1, personality=PS.generate_personality(random.Random(8), 'grinder')))
        b.k['personality']['traits'].update(summary)
        return b

    def test_green_key_bought_only_when_worth_it_and_box_pays_out(self):
        from bot import loot as LT
        b = self.bot(frugality=0.1)
        b.k['uridium'] = 20000
        self.assertTrue(LT.can_open(b, 'PIRATE_BOOTY'))
        self.assertEqual(b.k['uridium'], 18500)                     # one green key, 1.500 U
        self.assertTrue(LT.open_box(b, 'PIRATE_BOOTY', random.Random(3)))
        self.assertNotIn('resource_booty-key', b.k['stock'])
        poor = self.bot(frugality=0.9)
        poor.k['uridium'] = 3000
        self.assertFalse(LT.can_open(poor, 'PIRATE_BOOTY'))          # a frugal pilot keeps his uridium
        self.assertFalse(LT.can_open(poor, 'PIRATE_BOOTY_RED'))      # red keys are never sold
        poor.k['stock']['resource_booty-key-red'] = 1
        self.assertTrue(LT.can_open(poor, 'PIRATE_BOOTY_RED'))

    def test_assembly_turns_alien_resources_into_a_key(self):
        from bot import loot as LT
        b = self.bot()
        b.hour = lambda: T0
        b.k['stock'].update({'resource_collectable_scrapium': 40, 'resource_collectable_aurus': 20,
                            'resource_collectable_schism': 10})
        self.assertTrue(LT.assembly(b))
        self.assertTrue(any(k.startswith('resource_booty-key') for k in b.k['stock']))
        self.assertIsNone(LT.assembly(b))                           # looks again 10 minutes later

    def test_gate_generator_build_and_run(self):
        from bot import galaxy_gates as GT
        b = self.bot(ambition=0.9, rivalry=0.9, frugality=0.0)
        b.k['level'] = 15
        b.k['gear'].update(ship='ship_goliath', laser={'equipment_weapon_laser_lf-3': 15},
                           shield={'equipment_generator_shield_sg3n-b02': 15})
        b.k['stock']['ammunition_laser_mcb-50'] = 100000
        b.loadout_changed()
        b.k['stock'][GT.ENERGY] = 3000
        while GT.state(b)['built'] == [] and b.k['stock'].get(GT.ENERGY):
            GT.draw(b, 'alpha', 50)
        self.assertTrue(GT.state(b)['built'])
        k = GT.state(b)['built'][0]
        ep = b.k['ep']
        GT.grant_reward(b, k)
        self.assertGreater(b.k['ep'], ep + 1000000)
        self.assertEqual(GT.state(b)['kronos'], 1)

    def test_battle_pass_season_pass_and_event_boxes(self):
        from bot import events as IX, passes as PASS
        b = self.bot(ambition=0.9)
        b.hour = lambda: 1790000000.0                              # a fixed day: the season's quests of the day change with the date
        with patch.object(PASS, 'active_pass', return_value='halloween'):
            PASS.tick(b, 5)
            PASS.killed(b, '84', 2000)                             # what it does, not play time (details: server/test/test_bot_passes.py)
            PASS.note(b, 'damage_taken', 10 ** 6)
            b._pass_time = 0
            PASS.tick(b, 5)
        self.assertGreater(len(b.k['pass']['done']), 0)
        self.assertGreater(len(b.k['season']['done']), 0)
        b.k['stock']['resource_battle-pass-key'] = 30
        PASS.exchange(b, b.k['pass'])
        self.assertLess(b.k['stock'].get('resource_battle-pass-key', 0), 30)
        spec = {'mod': 'one_of', 'contents': [['resource_collectable_candy-corn', [20, 60], 100]]}
        IX.open_box(b, spec)
        self.assertGreaterEqual(b.k['stock']['resource_collectable_candy-corn'], 20)


class EventModes(unittest.TestCase):
    """Event-specific and PvE modes: entry rules, a run on the mode's own map, rewards by progress; Dispatch."""

    def bot(self, ship='ship_goliath', laser=15, level=20):
        b = Bot(dict(no=1, name='m', company=1, personality=PS.generate_personality(random.Random(9), 'grinder')))
        b.k['level'] = level
        b.k['gear'].update(ship=ship, laser={'equipment_weapon_laser_lf-3': laser},
                           shield={'equipment_generator_shield_sg3n-b02': laser})
        b.k['stock']['ammunition_laser_mcb-50'] = 100000
        b.loadout_changed()
        return b

    def test_every_mode_builds_its_waves(self):
        from bot import modes as MD
        b = self.bot()
        for m in MD.modes():
            ul, top, duration, reward = MD.estimate(b, m)
            self.assertGreater(top, 0, m.name)
            self.assertLessEqual(ul, top, m.name)
        weak = self.bot('ship_phoenix', 1, 8)
        self.assertLess(MD.estimate(weak, MD.Voyagers())[0], MD.estimate(b, MD.Voyagers())[0])

    def test_voyagers_run_hides_the_bot_and_pays_by_stars(self):
        from bot import modes as MD
        from bot.goals import mode_run as MR
        y = MGR.Manager(package(2), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        b.k.update(level=20)
        b.k['gear'].update(self.bot().k['gear'])
        b.k['stock']['ammunition_laser_mcb-50'] = 100000
        b.loadout_changed()
        b.online = True
        g = MR.ModeRun()
        b._mode_candidate, b._mode_next_check = MD.Voyagers(), T0 + 999
        ctx = NS(y=y, now=T0)
        g.start(b, ctx)
        self.assertEqual(b.plan['phase'], 'travel')                         # to its X-1 first (issue 79): it is already there
        y.now = T0
        g.abstract(b, 5, y)
        self.assertEqual(b.game_map, MD.Voyagers.game_map)                   # off your map during the run
        self.assertEqual(MD.state(b, 'voyagers')['free'], MD.day())   # the free daily entry was used
        y.now = b.plan['end_time'] + 1
        stock0 = dict(b.k['stock'])
        g.abstract(b, 5, y)
        self.assertTrue(g.finished(b, None))
        self.assertIn(b.game_map, K.MAPS)
        self.assertEqual(b.k['stats'].get('mode_run'), 1)
        if b.plan['ul'] == b.plan['top']:
            self.assertNotEqual(b.k['stock'], stock0)

    def test_event_gate_rules_daily_and_cpu(self):
        from bot import modes as MD
        b = self.bot()
        plutus = next(m for m in MD.modes() if m.uid == 'egate_plutus_easy')
        self.assertTrue(plutus.can_enter(b, T0))
        plutus.save(b, 44, 44)
        self.assertFalse(plutus.can_enter(b, T0))                       # once a day (Easy and Normal share it)
        normal = next(m for m in MD.modes() if m.uid == 'egate_plutus')
        self.assertFalse(normal.can_enter(b, T0))
        quarantine = next(m for m in MD.modes() if m.uid == 'egate_quarantine')
        b.k['uridium'] = 0
        self.assertFalse(quarantine.cost(b))                           # needs its CPU
        b.k['stock'][quarantine.rule['cpu']] = 1
        self.assertTrue(quarantine.cost(b))

    def test_dispatch_sends_a_retriever_and_brings_rewards(self):
        from bot import modes as MD
        b = self.bot()
        b.k['credits'] = 10 ** 8
        MD.dispatch(b, T0)
        st = MD.state(b, 'dispatch')
        self.assertIn('end_time', st)
        MD.dispatch(b, st['end_time'] + 1)
        self.assertEqual(b.k['stats'].get('dispatch'), 1)


class DecisionTrialFindings(unittest.TestCase):
    """Rule-engine gaps found in the 2026-10-31 decision trial (rule engine vs LLM vs Laya)."""

    def grown(self):
        y = MGR.Manager(package(40, progression='jumpstart', jumpstart_hours=40), None, log=lambda *_: None, now=T0)
        now = T0
        for _ in range(400):
            now += 5
            y.tick(now)
        return y, max(y.bots, key=lambda b: b.level)

    def test_rich_bot_buys_the_big_upgrade_not_the_cheapest_efficient_one(self):
        y, b = self.grown()
        b.k['credits'], b.k['uridium'] = 80_000_000, 2_000_000
        b._candidates = None
        best = max(SHOP.candidates(b), key=lambda c: c[0])
        with patch('bot.playstyle.impulse_chance', return_value=0.0):     # the deliberate choice, not a random impulse buy
            got = SHOP.candidate(b)[0]
        self.assertIsNotNone(got)
        self.assertGreater(got[0], 0.5 * best[0])

    def test_rich_bots_do_not_all_end_on_the_same_ship(self):
        """Player report 2026-11-02: every bot was a Citadel (the highest power score for 80,000 U, and nothing counted as better after it)."""
        import collections
        y = MGR.Manager(package(30, progression='jumpstart', jumpstart_hours=40), None, log=lambda *_: None, now=T0)
        ships = collections.Counter()
        for b in y.bots:
            b.k['credits'], b.k['uridium'] = 80_000_000, 3_000_000
            for _ in range(400):
                b._candidates = None
                c = SHOP.candidate(b)[0]
                if not c:
                    break
                b.pay(c[1], c[2])
                b.add(c[3])
            ships[b.k['gear']['ship']] += 1
        self.assertGreaterEqual(len(ships), 5, ships)
        self.assertLess(ships['ship_citadel'], 0.4 * len(y.bots), ships)
        b = y.bots[0]                                 # its own ship family weighs more: a Goliath lover keeps the Goliath
        b.k['personality']['taste'] = 'goliath'
        b.k['gear']['ship'] = 'ship_goliath'
        b._candidates = None
        self.assertNotIn('ship_citadel', [c[3] for c in SHOP.candidates(b)])

    def test_gate_gives_its_lf4_to_the_bot(self):
        """LF-4 is not in the shop: Epsilon's first run gives it for sure (gates.json first_guaranteed), as for the player."""
        from bot import galaxy_gates as GG
        y, b = self.grown()
        n = b.k['gear']['laser'].get('equipment_weapon_laser_lf-4', 0)
        GG.state(b).pop('done', None)
        GG.grant_reward(b, 'epsilon')
        self.assertEqual(b.k['gear']['laser'].get('equipment_weapon_laser_lf-4', 0), n + 1)

    def test_bot_without_laser_ammo_does_not_hunt_and_recovers_from_boxes(self):
        from bot import weapons as WP, abstract_sim as SO
        from bot import brain as BR
        y, b = self.grown()
        bg = BR.Context(b, y, y.now)
        normal = BR.GOALS['grinding'].points(b, bg)
        for k in WP.stock(b):
            WP.stock(b)[k] = 0
        b.k['credits'] = b.k['uridium'] = 0
        self.assertFalse(WP.has_laser(b))
        self.assertFalse(BR.GOALS['pvp'].eligible(b, bg))
        self.assertLess(BR.GOALS['grinding'].points(b, bg), 0.5 * normal)
        SO.farm(b, 1800, y)
        self.assertTrue(WP.has_laser(b))
        self.assertGreater(b.k['uridium'], 0)


class ReviewRegressions(unittest.TestCase):
    """Bugs found in the 2026-10-30 review."""

    def test_death_repair_is_chosen_like_a_player_and_costs_no_credits(self):
        y = MGR.Manager(package(5), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        b.k['company'], b.k['map'], b.k['x'], b.k['y'] = 1, 3, 9000, 6000      # 1-3: two jumps from home
        b.k['personality']['traits'].update(patience=0.0, frugality=0.0)
        b.mood.d['anger'] = 1.0
        b.k['uridium'], b.k['credits'], credits = 100000, 50000, 50000
        with patch.object(b.r, 'random', return_value=0.0):
            S.death(b, y, reason='player', killer='X', now=T0)
        self.assertEqual(b.events[-1]['repair'], 'in_place')
        self.assertEqual((b.game_map, b.k['credits'], b.k['uridium']), (3, credits, 99000))
        self.assertTrue(b.in_place_repair and b.dead_until <= T0 + 15)
        b.k['uridium'] = 0                                           # can't afford: free station repair at home
        S.death(b, y, reason='npc', now=T0)
        self.assertEqual(b.events[-1]['repair'], 'station')
        self.assertEqual((b.game_map, b.k['credits']), (K.ev(1), credits))
        self.assertFalse(b.k['x'])                                   # spawns around the station, not where it died

    def test_event_drops_with_a_chance_are_read_like_the_game_reads_them(self):
        from bot import events as IX
        b = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(1))))
        table = {'drop': {'84': {'resource_logfile': {'count': 2, 'probability': 1.0}, 'resource_collectable_agate-splinter': [3, 3]}}}
        with patch.object(IX, 'sections', return_value=[('agatus', table)]):       # Agatus: {count, probability} broke the bots
            IX.drop(b, 1, '84')
        self.assertEqual(b.k['stats'].get('event_drop'), 5)

    def test_a_broken_bot_does_not_stop_the_manager_or_saving(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'p', 'state.json')
        y = MGR.Manager(package(20), path, log=lambda *_: None, now=T0)
        bad = next(b for b in y.bots if b.online) if any(b.online for b in y.bots) else y.bots[0]
        bad.online = True
        del bad.k['personality']['traits']['ambition']
        now = T0
        for _ in range(120):
            now += 1
            y.tick(now)
        self.assertTrue(os.path.exists(path))
        self.assertTrue(any(b.k['stats'].get('duration_sec') for b in y.bots if b is not bad))

    def test_unsellable_palladium_does_not_trap_the_bot_in_selling(self):
        from bot.goals import selling as SA
        b = Bot(dict(no=1, name='p', company=1, personality=PS.generate_personality(random.Random(1), 'grinder')))
        b.k['cargo'] = {'8': 100}
        self.assertTrue(SA.Selling().eligible(b, None))
        b.sell_cargo()
        self.assertFalse(SA.Selling().eligible(b, None))
        self.assertEqual(b.k['stock'].get('resource_ore_palladium'), 100)

    def test_mode_run_postpones_logout_and_dead_ship_is_cleared(self):
        y = MGR.Manager(package(2), None, log=lambda *_: None, now=T0)
        b = y.bots[0]
        y.entry(b, T0)
        b.target = NS(name='mod', abstract=lambda *a: None, concrete=lambda *a: False, finished=lambda *a: False)
        b.plan = {'mod': 'x'}
        b.session_end = T0 - 1
        y.bot_tick(b, T0 + 5)
        self.assertTrue(b.online)                                     # stays until the run is over
        b.plan['finished'] = True
        y.bot_tick(b, T0 + 10)
        self.assertFalse(b.online)
        self.assertIsNone(b.body)


class ActiveItems(unittest.TestCase):
    """An on-screen bot uses tech items and active CPUs with the same client messages a player's ship sends."""
    world, embody = BotShips.world, BotShips.embody

    def setUp(self):
        BotShips.setUp(self)
        self.w = self.world(13, 5000, 5000)                               # 4-1: PvP allowed
        self.b = self.y.bots[1]
        self.b.k['company'] = 2
        self.n = self.embody(self.w, self.b, 5300, 5000)
        self.w.knows = lambda uid: True

    def legacy(self, code):
        return any(code in str(m) for m in self.sent)

    def test_insta_shield_backup_shields_and_cloak(self):
        from bot import active_items as AC, extras as EX, weapons as WP
        b, n, w = self.b, self.n, self.w
        b.add(EX.ISH)
        b.k['stock'].update({WP.MINES[0]: 10, 'tech_backup-shields': 1})
        now = time.time()
        n.attacker[w.hid] = now
        d = b.value()
        with w.lock:
            AC.combat(w, n, now, d, 0.2, [w.hid])
        self.assertTrue(self.legacy('0|n|ISH|%d' % n.id))
        self.assertTrue(self.legacy('0|n|A|S|SBU|%d' % n.id))
        self.assertTrue(AC.is_protected(n, now + 1))
        self.assertFalse(BG.was_hit(w, n))                                 # invulnerable for 3 s
        self.assertFalse(AC.is_protected(n, now + 5))
        b.add(EX.CLOAK[1])
        w.target = n.id
        with w.lock:
            self.assertTrue(AC.cloak(w, n, now))
        self.assertTrue(self.legacy('0|n|INV|%d|1' % n.id))
        self.assertEqual(w.target, n.id)                                   # cloaked ships can still be attacked if targeted
        n.immune_until = 0                                                   # (the Insta-Shield above)
        self.assertTrue(BG.was_hit(w, n))
        w.target = None
        self.assertFalse(BG.was_hit(w, n))
        AC.decloak(w, n)
        self.assertTrue(self.legacy('0|n|INV|%d|0' % n.id))

    def test_emp_aim_and_chain_impulse(self):
        from bot import active_items as AC, extras as EX, weapons as WP
        b, n, w = self.b, self.n, self.w
        b.k['stock'][AC.EMP] = 1
        w.target = n.id
        now = time.time()
        with w.lock:
            self.assertTrue(AC.emp(w, n, now))
        self.assertIsNone(w.target)
        b.add(EX.AIM2)
        b.k['cargo']['3'] = 100
        self.assertGreater(AC.aim(n, 0.8, True), 0.85)
        self.assertEqual(b.k['cargo']['3'], 90)                           # 10 Xenomit per shot
        self.assertEqual(AC.aim(n, 0.8, False), 0.8)                   # not wasted on easy targets
        ms = []
        for i in range(3):
            m = world_module.NPC(92000 + i, '71', 5400 + i * 50, 5000)
            m.hp, m.shield = 50000, 3000
            w.npcs[m.id] = m
            ms.append(m)
        b.k['stock']['tech_chain-impulse'] = 1
        with w.lock:
            AC.chain_impulse(w, n, now)
        self.assertTrue(self.legacy('0|n|ECI|1|%d|' % n.id))
        self.assertTrue(all(m.shield == 0 and m.hp == 50000 for m in ms))   # shield damage only


class AlienTags(unittest.TestCase):
    """First hit tags an alien: reward, quest and cargo box go to the tagger; others see the box blue and pay honor for it."""
    world, embody = BotShips.world, BotShips.embody

    def setUp(self):
        BotShips.setUp(self)
        self.p.d['pilot']['level'] = 1                                   # X-1 cargo cut does not apply
        self.w = self.world(1, 5000, 5000)
        self.b = self.y.bots[0]
        self.b.k['company'] = 1
        self.n = self.embody(self.w, self.b, 12000, 6000)
        self.m = world_module.NPC(91001, '84', 12300, 6000)
        self.w.npcs[self.m.id] = self.m

    def timers(self):
        while self.w.timers:
            t = list(self.w.timers)
            self.w.timers.clear()
            for _, fn in t:
                fn()

    def box(self):
        return next((h, k) for h, k in self.w.boxes.items() if k['tip'] in world_module.CARGO_BOXES)

    def test_bot_tagged_alien_pays_the_bot_and_its_box_is_blue_for_the_player(self):
        world_module.tag_alien(self.m, ('b', self.n.id), time.time())
        ep, bep = self.p.d['pilot'].get('ep', 0), self.b.k['ep']
        with self.w.lock:
            self.w.hit_npc(self.m.id, 10 ** 8, 1)
            self.timers()
        self.assertEqual(self.p.d['pilot'].get('ep', 0), ep)
        self.assertGreater(self.b.k['ep'], bep)
        h, k = self.box()
        self.assertEqual(tuple(k['owner_tag']), ('b', self.n.id))
        self.assertEqual(self.w.box_cmd(h, k)[1]['boxType'], 'FROM_SHIP_BLOCKED')

    def test_a_transferable_title_follows_the_kills(self):
        """stealable_titles.py on real ships: alien -> bot (its kill, a tagged alien the player finished) -> player and back to an alien."""
        import community as TP
        import stealable_titles as ST
        now = time.time()
        with patch.object(TP, 'GAME', NS(PROFILE=self.p, CURRENT=None)):
            r = ST.register()
            for t in r.titles:
                r.titles[t] = ST.on_alien(29)                         # none on this map
            r.titles['6'] = ST.on_alien(1, '84', now)
            ST.put_mark(self.m, 6, now)
            world_module.tag_alien(self.m, ('b', self.n.id), now)
            with self.w.lock:
                self.w.hit_npc(self.m.id, 10 ** 8, 1)
            self.assertEqual(ST.bot_title(self.b), 'title_6')           # the player finished it, the tag was the bot's
            self.assertIn('0|n|t|%d|6|title_6' % self.n.id, str(BG.extra_look(self.n)))
            with self.w.lock:
                BG.bot_die(self.w, self.n, npc=self.m)                  # by an alien
            self.assertEqual((ST.bot_title(self.b), r.titles['6']['owner'], r.titles['6']['map']), (None, 'npc', 1))
            m2 = world_module.NPC(91005, '84', 12300, 6000)
            self.w.npcs[m2.id] = m2
            ST.put_mark(m2, 6, r.titles['6']['since'])
            self.b.dead_until = 0
            n = self.embody(self.w, self.b, 12000, 6000)
            with self.w.lock:
                BG.kill_npc(self.w, m2, n, now)
                self.assertEqual(ST.bot_title(self.b), 'title_6')
                BG.was_killed(self.w, n)
            self.assertEqual(ST.held_keys(self.p), ['title_6'])

    def test_escort_bot_shooting_the_players_target_leaves_the_tag_to_the_player(self):
        now = time.time()
        self.w.target = self.m.id
        self.n.escort = ('h', now + 300, 1.0)
        BG.hit_npc(self.w, self.n, self.m, 10, now, 1)
        self.assertEqual(world_module.tag_owner(self.m, now), ('h', self.w.hid))
        other = world_module.NPC(91003, '84', 12350, 6000)
        self.w.npcs[other.id] = other
        BG.hit_npc(self.w, self.n, other, 10, now, 1)                   # its own target: its own tag
        self.assertEqual(world_module.tag_owner(other, now), ('b', self.n.id))

    def test_others_cargo_boxes_follow_the_players_display_setting(self):
        h = self.w.drop_box('FROM_SHIP', 5000, 5000, {'1': 3}, 120, owner_tag=('b', self.n.id))
        own = self.w.drop_box('FROM_SHIP', 5000, 5000, {'1': 3}, 120, owner_tag=('h', self.w.hid))
        setting = self.p.d.setdefault('settings', {}).setdefault('displaySettingsModule', {})
        setting['displayPenaltyCargoboxes'] = False
        self.assertFalse(self.w.item_in_view(h, 5000, 5000))           # hidden on the server, not left to the client
        self.assertTrue(self.w.item_in_view(own, 5000, 5000))
        setting['displayPenaltyCargoboxes'] = True
        self.assertTrue(self.w.item_in_view(h, 5000, 5000))

    def test_player_tagged_alien_finished_by_a_bot_pays_the_player(self):
        world_module.tag_alien(self.m, ('h', self.w.hid), time.time())
        ep, bep = self.p.d['pilot'].get('ep', 0), self.b.k['ep']
        with self.w.lock:
            BG.kill_npc(self.w, self.m, self.n, time.time())
            self.timers()
        self.assertGreater(self.p.d['pilot'].get('ep', 0), ep)
        self.assertEqual(self.b.k['ep'], bep)
        h, k = self.box()
        self.assertEqual(self.w.box_cmd(h, k)[1]['boxType'], k['tip'])                # own box: normal look

    def test_stealing_a_same_company_box_costs_doubling_honor(self):
        self.p.d['pilot']['honourPoints'] = 1000
        for i in range(2):
            h = self.w.drop_box('FROM_SHIP', 5000, 5000, {'1': 3}, 120, owner_tag=('b', self.n.id))
            with self.w.lock:
                self.w.take_box(h)
        self.assertEqual(self.p.d['pilot']['honourPoints'], 1000 - 10 - 20)
        self.assertLess(self.b.memory.relation('Nova'), 0)                 # the bot remembers

    def test_tag_of_a_bot_that_left_the_map_falls_to_the_killer(self):
        world_module.tag_alien(self.m, ('b', self.n.id), time.time())
        with self.w.lock:
            BG.remove(self.w, self.n)                                    # the tagging bot flew away
        ep = self.p.d['pilot'].get('ep', 0)
        with self.w.lock:
            self.w.hit_npc(self.m.id, 10 ** 8, 1)
            self.timers()
        self.assertGreater(self.p.d['pilot'].get('ep', 0), ep)

    def test_tag_expires_and_can_be_switched_off(self):
        now = time.time()
        world_module.tag_alien(self.m, ('b', self.n.id), now)
        world_module.tag_alien(self.m, ('h', self.w.hid), now + 1)              # someone else cannot take it over
        self.assertEqual(world_module.tag_owner(self.m, now + 2), ('b', self.n.id))
        self.assertIsNone(world_module.tag_owner(self.m, now + world_module.TAG_SEC + 2))
        from unittest.mock import patch
        old = world_module.SET.get
        with patch.object(world_module.SET, 'get', lambda k: False if k == 'tag' else old(k)):
            self.assertIsNone(world_module.tag_owner(self.m, now + 2))

    def with_player_tag(self):
        from unittest.mock import patch
        old = world_module.SET.get
        return patch.object(world_module.SET, 'get', lambda k: True if k == 'player_tag' else old(k))

    def test_player_hit_takes_the_bots_tag_when_the_setting_is_on(self):
        now = time.time()
        world_module.tag_alien(self.m, ('b', self.n.id), now)
        with self.with_player_tag():
            world_module.tag_alien(self.m, ('h', self.w.hid), now + 1)
            self.assertEqual(world_module.tag_owner(self.m, now + 2), ('h', self.w.hid))
            world_module.tag_alien(self.m, ('b', self.n.id), now + 3)           # the bot cannot take it back
            self.assertEqual(world_module.tag_owner(self.m, now + 4), ('h', self.w.hid))

    def test_group_alien_keeps_its_tag_and_splits_the_reward_by_damage(self):
        # player report 2026-11-02: the split needed player_tag (off by default) and missed the Ice Meteoroids and Hitac (npc.json shared)
        import json
        types = json.load(open(os.path.join(world_module.HERE, 'data', 'npc.json'), encoding='utf8'))['types']
        self.assertTrue(all(types[t].get('shared') for t in ('80', 'event_ice_meteoroid', 'event_super_ice_meteoroid',
                                                                'event_hitac_mothership', 'event_i_hitac')))
        self.m.d = dict(self.m.d, name='-=[ Ice Meteoroid ]=-', shared=True)
        self.m.hp, self.m.shield = 10 ** 6, 0
        now = time.time()
        with self.w.lock:
            BG.hit_npc(self.w, self.n, self.m, 300000, now, 1)      # the bot deals 30%, the tag stays with it
            self.assertEqual(world_module.tag_owner(self.m, now), ('b', self.n.id))
            ep, bep = self.p.d['pilot'].get('ep', 0), self.b.k['ep']
            self.w.hit_npc(self.m.id, 700000, 1)                    # the player deals 70% and finishes it
            self.timers()
        self.assertGreater(self.b.k['ep'], bep)
        self.assertGreater(self.p.d['pilot'].get('ep', 0), ep)
        self.assertGreater(self.p.d['pilot'].get('ep', 0) - ep, self.b.k['ep'] - bep)
        h, k = self.box()
        self.assertEqual(tuple(k['owner_tag']), ('h', self.w.hid))            # the box goes to the biggest damage dealer

    def test_group_split_off_makes_a_group_alien_an_ordinary_one(self):
        from unittest.mock import patch
        old = world_module.SET.get
        self.m.d = dict(self.m.d, name='-=[ Cubikon ]=-', shared=True)
        self.m.hp, self.m.shield = 10 ** 6, 0
        with patch.object(world_module.SET, 'get', lambda k: False if k == 'group_split' else old(k)):
            self.assertFalse(world_module.group_npc(self.m))
            with self.w.lock:
                BG.hit_npc(self.w, self.n, self.m, 300000, time.time(), 1)
                ep, bep = self.p.d['pilot'].get('ep', 0), self.b.k['ep']
                self.w.hit_npc(self.m.id, 700000, 1)
                self.timers()
        self.assertFalse(getattr(self.m, 'damage_split', None))
        self.assertEqual(self.p.d['pilot'].get('ep', 0), ep)               # the tagging bot gets everything (as with any alien)
        self.assertGreater(self.b.k['ep'], bep)

    def test_duel_bot_attacks_the_challenger_at_once_and_the_duel_ends_with_a_kill(self):
        from bot import brain as B
        b, n = self.b, self.n
        b.k['company'] = 2
        self.p.d['pilot']['userName'] = 'Nova'
        b.target = B.GOALS['duel']
        b.plan = {'name': 'Nova', 'map': 1}
        b.k['intent'] = dict(target='duel', pay=1.5, end_time=time.time() + 900, plan=dict(b.plan))
        b.k['personality']['traits'].update(aggression=0.0, rivalry=0.0)       # would never pick a fight on its own
        self.w.running = True
        self.w.hero = world_module.Mover(12400, 6000)
        n.intent_time = 0
        self.assertEqual(BG.pvp_target(self.w, n, time.time()), self.w.hid)
        BG.player_died(self.w, n)
        self.assertTrue(b.plan['finished'])
        self.assertTrue(b.target.finished(b, None))

    def test_same_company_bot_escorts_the_player_and_shoots_the_players_target(self):
        now = time.time()
        self.w.hero = world_module.Mover(12200, 6000)
        self.b.k['personality']['traits'].update(sociability=1.0, helpfulness=1.0)
        with patch.object(random, 'random', return_value=0.0):
            BG.start_escort(self.w, self.n, now)
        self.assertEqual(self.n.escort[0], 'h')
        self.w.target = self.m.id
        self.n.target = None
        self.assertFalse(BG.escort(self.w, self.n, now))
        self.assertEqual(self.n.target, self.m.id)                         # joins the player's fight
        self.w.target, self.n.target = None, None
        self.w.hero = world_module.Mover(15000, 6000)
        self.assertTrue(BG.escort(self.w, self.n, now))                    # no target: flies along
        self.assertGreater(self.n.mover.x1, 14000)
        self.w.hero_dead = True
        self.assertFalse(BG.escort(self.w, self.n, now))                   # player gone: escort ends
        self.assertNotIn('escort', self.n.__dict__)

    def test_nearby_bot_reacts_in_chat_to_a_boss_kill(self):
        boss = world_module.NPC(91002, '84', 12300, 6000)
        boss.d = dict(boss.d, name='-=[ Boss Streuner ]=-')     # copy: n.d is the type's shared dict
        self.assertTrue(BG.is_boss(boss))
        self.b.k['personality']['traits']['talkativeness'] = 1.0
        with patch.object(random, 'random', return_value=0.0):
            BG.witness(self.w, 'boss', 12300, 6000, name=boss.d['name'], who='Kahraman')
        o = self.b.events[-1]
        self.assertEqual((o['type'], o['sub'], o['who']), ('witness', 'boss', 'Kahraman'))
        self.b.online = True
        self.y.event_chat(self.b, o, time.time())
        self.assertTrue(self.y.outgoing and self.y.outgoing[-1][2] == 'company')

    def test_bot_ship_shows_design_title_drones_formation_and_gate_rings(self):
        from bot import appearance as GR
        b = self.b
        b.k['gear']['ship'] = 'ship_goliath'
        b.k['gear']['drone'] = {'drone_iris': 5, 'drone_flax': 1}
        b.k['personality']['traits'].update(frugality=0.0, rivalry=1.0, sociability=1.0, aggression=0.9)
        b.k['uridium'], b.k['credits'], b.k['honor'] = 10_000_000, 50_000_000, 500_000
        b.k['stats']['npc'] = 900
        b.k.setdefault('gate', {})['done'] = ['alpha', 'gamma']
        with patch.object(b.r, 'random', return_value=0.0):
            GR.shopping(b, time.time())
        self.assertTrue(b.k['gear']['design'].startswith('ship_goliath_design_'))
        self.assertEqual(b.k['formation'], 'drone_formation_f-05-pi')          # aggressive, 6 drones: Pincer
        create = BG.appearance(self.w, self.n)[1]
        self.assertEqual((create['typeId'], create['galaxyGatesDone']), (b.k['gear']['design'], 5))
        msgs = [m[1] for m in BG.extra_look(self.n)]
        txt = ' '.join(str(m) for m in msgs)
        self.assertIn('0|n|t|%d|' % self.n.id, txt)
        self.assertIn('title_achievement_honor-1', txt)
        look = '1|153'                                                           # Havoc design (aggressive) and the bot's look on every drone, in one call
        self.assertIn('0|n|d|%d|5|1|3|%s|' % (self.n.id, look) + '|'.join(['2|3|' + look] * 5), txt)   # Pincer; Flax then 5 Iris, level 3
        self.n.refresh()
        shown = ' '.join(str(m) for m in self.w.show(self.n, time.time()))
        self.assertEqual(shown.count('0|n|d|'), 1, shown)                    # no second formation-0 drone string after it (player report)
        self.assertIn('0|n|d|%d|5|' % self.n.id, shown)

    def test_embodied_bot_fires_rockets_from_stock(self):
        from bot import weapons as WP
        self.b.k['stock'] = {WP.LCB: 1000, 'ammunition_rocket_plt-2021': 5}
        self.m.hp, self.m.shield = 10 ** 6, 0
        now = time.time()
        self.w.knows = lambda uid: True                                # both ends in view
        with patch.object(random, 'random', return_value=0.0):       # always hits
            with self.w.lock:
                BG.rocket(self.w, self.n, self.m.id, self.m, None, now)
                BG.rocket(self.w, self.n, self.m.id, self.m, None, now + 1)   # still reloading
                self.timers()
        self.assertEqual(self.b.k['stock']['ammunition_rocket_plt-2021'], 4)
        self.assertLess(self.m.hp, 10 ** 6)
        self.assertTrue(any('|v|%d|%d|H|3|' % (self.n.id, self.m.id) in str(m) for m in self.sent))      # rocket visual

    def test_fleeing_bot_drops_a_mine_behind_it(self):
        from bot import weapons as WP
        w = self.world(13, 5000, 5000)                                  # 4-1: PvP map, not a start map
        b = self.y.bots[1]
        b.k['company'] = 2
        n = self.embody(w, b, 9000, 6000)
        b.k['stock'] = {WP.LCB: 1000, WP.MINES[0]: 3}
        now = time.time()
        n.attacker[w.hid] = now
        w.player = lambda uid: object() if uid == w.hid else None
        with w.lock:
            BG.flee(w, n, now)
            BG.flee(w, n, now + 1)                                         # cooldown
        self.assertEqual(b.k['stock'][WP.MINES[0]], 2)
        self.assertEqual(len([m for m in w.items.mines.values() if m['owner'] == n.id]), 1)

    def test_fleeing_bot_keeps_fleeing_after_a_heal_while_still_hit(self):
        # user report 2026-11-03: a bot fled to the portal at low HP, the aliens kept hitting it there, Backup Shields / Battle
        # Repair lifted it just over the flee threshold and it turned back to fight instead of jumping
        w = self.world(13, 5000, 5000)
        b = self.y.bots[1]
        b.k['company'], b.k['level'] = 2, 12                            # may enter the 4-X portals
        n = self.embody(w, b, 9000, 6000)
        b.target = None
        alien = w.npcs[91002] = world_module.NPC(91002, '84', 9300, 6000)
        d = b.value()
        now = time.time()
        n.attacker[alien.id] = now
        n.hp, n.shield = d['hp'] * 0.05, 0
        with patch('bot.active_items.combat', return_value=False), patch.object(BG, 'collect_box', return_value=False):
            n.next_think = 0
            BG.think(w, n, now)
            self.assertTrue(b.en_route)                                  # fled toward a portal
            n.hp = d['hp'] * 0.6                                         # a heal lifts it over the threshold, the alien still hits
            n.attacker[alien.id] = now + 1
            n.next_think = 0
            BG.think(w, n, now + 1)
            self.assertIsNone(n.target)
            n.next_think = 0
            BG.think(w, n, now + 8)                                      # a pause in the hits (live: the 6 s window ran out at the portal)
            n.attacker[alien.id] = now + 9
            n.next_think = 0
            BG.think(w, n, now + 9)
        self.assertIsNone(n.target)
        self.assertTrue(b.en_route)

    def shelter_scene(self, company=1, x=4000, y=2500):
        # 1-2 (MMO): portals at the corners with 1000 unit safe zones; the bot at 4000,2500 is nearest to the 1-1 portal (2000, 2000)
        w = self.world(2, 10000, 6000)
        b = self.y.bots[1]
        b.k['company'], b.k['level'] = company, 12
        n = self.embody(w, b, x, y)
        b.target, b.en_route = None, None
        alien = w.npcs[91002] = world_module.NPC(91002, '84', x + 300, y)
        return w, b, n, alien

    def think(self, w, n, now):
        with patch('bot.active_items.combat', return_value=False), patch.object(BG, 'collect_box', return_value=False):
            n.next_think = 0
            BG.think(w, n, now)

    def test_fleeing_bot_shelters_in_its_own_portal_zone_instead_of_jumping(self):
        # user report 2026-11-03: on its own map the portal's zone already protects it; it waits there, recovers and goes on
        w, b, n, alien = self.shelter_scene()
        d, now = b.value(), time.time()
        n.attacker[alien.id] = n.last_damage = now
        n.hp, n.shield = d['hp'] * 0.05, 0
        self.think(w, n, now)
        self.assertEqual(n.shelter, (2000, 2000, 1000))
        self.assertFalse(b.en_route)                                     # no jump planned
        self.assertIsNone(n.target)
        n.mover = world_module.Mover(2300, 2200)                         # arrived in the zone; the aliens let go
        n.hp = d['hp'] * 0.6                                             # a heal over the flee threshold: still sheltering
        self.think(w, n, now + 10)
        self.assertIsNotNone(n.shelter)
        self.assertIsNone(n.target)
        self.assertFalse(b.en_route)
        n.hp, n.shield = d['hp'], d['shield']                            # recovered: back to its job
        self.think(w, n, now + 60)
        self.assertIsNone(n.shelter)

    def test_bot_still_hit_inside_its_portal_zone_jumps(self):
        w, b, n, alien = self.shelter_scene(x=2300, y=2200)
        d, now = b.value(), time.time()
        n.attacker[alien.id] = n.last_damage = now
        n.hp, n.shield = d['hp'] * 0.05, 0
        self.think(w, n, now)
        self.assertEqual(n.shelter, 'portal')
        self.assertEqual(b.en_route, [1])                                # through the portal of this zone (1-1)

    def test_bot_with_no_shelter_and_no_exit_fights_back(self):
        w = self.world(13, 5000, 5000)                                   # 4-1: no safe zone; a level 1 pilot may enter no neighbour
        b = self.y.bots[1]
        b.k['company'], b.k['level'] = 2, 1
        n = self.embody(w, b, 9000, 6000)
        b.target, b.en_route = None, None
        alien = w.npcs[91002] = world_module.NPC(91002, '84', 9300, 6000)
        d, now = b.value(), time.time()
        n.attacker[alien.id] = n.last_damage = now
        n.hp, n.shield = d['hp'] * 0.05, 0
        self.think(w, n, now)
        self.assertIsNone(getattr(n, 'shelter', None))
        self.assertEqual(n.target, alien.id)                             # cornered: it fights back (it used to stand still)

    def test_aliens_respect_only_the_zones_that_protect_the_bot(self):
        # the zone protects a ship only on its own company's maps: an EIC bot at a 1-2 portal is not protected from the aliens
        for company, protected in ((1, True), (2, False)):
            w, b, n, alien = self.shelter_scene(company=company, x=2300, y=2200)
            alien.bot_target = n.id
            alien.mover = world_module.Mover(2600, 2200)
            self.assertEqual(not BG.npc_to_bot(w, alien, time.time() + 1), protected, company)

    def test_embodied_bot_flies_to_its_station_to_sell(self):
        from bot.goals import selling as SA
        self.w.station = {'posX': 2000, 'posY': 2000, 'type': 1}
        self.b.add_cargo({1: 100})
        g = SA.Selling()
        self.b.plan = {'map': 1}
        self.b.en_route = None
        now = time.time()
        self.assertTrue(g.concrete(self.b, self.n, self.w, now))
        self.assertGreater(self.b.cargo_fill(), 0)                     # still flying
        self.n.mover = world_module.Mover(2100, 2100)
        credits = self.b.k['credits']
        self.assertTrue(g.concrete(self.b, self.n, self.w, now))
        self.assertEqual(self.b.cargo_fill(), 0)
        self.assertEqual(self.b.k['credits'] - credits, 100 * K.ore_prices(self.b.k['honor'])[1])

    def test_bot_skips_tagged_aliens_and_collects_its_own_cargo(self):
        now = time.time()
        world_module.tag_alien(self.m, ('h', self.w.hid), now)
        self.n.target = None
        BG.go_hunt(self.w, self.n, now)
        self.assertNotEqual(self.n.target, self.m.id)
        h = self.w.drop_box('FROM_SHIP', 12000, 6000, {'1': 5}, 120, owner_tag=('b', self.n.id))
        self.n.target = None
        self.assertTrue(BG.collect_box(self.w, self.n, now))
        self.assertNotIn(h, self.w.boxes)
        self.assertEqual(self.b.k['cargo'].get('1'), 5)

    def test_bot_takes_a_box_too_big_for_the_cargo_in_proportion_and_refines_it(self):
        # report 2026-11-03: taken in order, the Prometium filled the cargo and the Endurium/Terbium that refines it stayed on the ground
        cap = K.cargo_capacity(self.b.k['gear'])
        self.b.k['cargo'] = {}
        h = self.w.drop_box('FROM_SHIP', 12000, 6000, {'0': cap, '1': cap, '2': cap}, 120, owner_tag=('b', self.n.id))
        self.n.target = None
        self.assertTrue(BG.collect_box(self.w, self.n, time.time()))
        self.assertNotIn(h, self.w.boxes)                                 # everything taken: refined into Prometid and Duranium
        cargo = self.b.k['cargo']
        self.assertTrue(cargo.get('4') and cargo.get('5') and not cargo.get('0') and not cargo.get('1'), cargo)
        self.assertLessEqual(self.b.cargo_fill(), 1.0)
        self.assertGreater(self.b.k['stats'].get('refining', 0), 0)


class Advanced(unittest.TestCase):
    """Advanced mode: the LLM client against a fake llama-server, and LLM jobs applied to bots (tools, chat)."""

    def test_client_sends_no_think_and_parses_schema_reply(self):
        import json as J
        import threading as TH
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from bot import llm_server as LS
        seen = {}

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                seen['body'] = J.loads(self.rfile.read(int(self.headers['Content-Length'])))
                out = {'choices': [{'message': {'content': '<think>\n\n</think>\n{"text": "selam", "tool": "none"}'}}]}
                data = J.dumps(out).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

            def log_message(self, *a):
                pass
        srv = HTTPServer(('127.0.0.1', 0), Fake)
        TH.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        s = LS.Server()
        s.port = srv.server_address[1]
        r, _ = s.ask('sys', 'hi', schema={'type': 'object'})
        self.assertEqual(r, {'text': 'selam', 'tool': 'none'})
        self.assertFalse(seen['body']['chat_template_kwargs']['enable_thinking'])
        self.assertTrue(seen['body']['messages'][1]['content'].startswith('/no_think'))
        self.assertEqual(seen['body']['response_format']['type'], 'json_schema')

    def make(self, answers):
        from bot import llm
        y = MGR.Manager(dict(mode='advanced', settings=dict(catchup_hours=0, signup_sec=0), roster=PS.generate_roster(41, 6, company_distribution=(1, 0, 0))), None,
                        log=lambda *_: None)
        for b in y.bots:
            b.k['level'] = 8
            y.entry(b, time.time())
        y.outgoing = []
        br = llm.Brain(y, log=lambda *_: None)
        br.ready = True
        asked = []
        br.ask = lambda k, schema, **kw: (asked.append(k), answers.pop(0))[1]
        y.llm = br
        return y, br, asked

    def test_whisper_reply_and_tool_call(self):
        y, br, asked = self.make([{'text': 'ok coming', 'tool': 'none', 'map': ''}])
        b = y.bots[0]
        b.k['personality']['traits']['helpfulness'] = 1.0
        b.r.random = lambda: 0.0                       # the decision engine says yes; the model only voices it
        self.assertTrue(br.chat(y, ('whisper', b, 'yardim et 1-3 de', {'userId': 'Nova', 'id': '1', 'factionId': '1'}), y.now))
        _, _, job = br.queue[0]
        job['fn'](job)
        self.assertIn('Nova', asked[0])
        self.assertIn(b.name, asked[0])
        self.assertIn('HELP', asked[0])
        self.assertEqual(y.outgoing[-1][4], 'Nova')
        self.assertEqual(b.k['intent']['target'], 'assist')
        self.assertEqual(b.k['intent']['plan']['map'], 3)

    def test_channel_message_batches_listeners_in_one_request(self):
        y, br, asked = self.make([])
        names = [b.name for b in y.bots]
        br.ask = lambda k, schema, **kw: (asked.append(schema), {'replies': [{'bot': names[0], 'text': 'as', 'tool': 'none', 'map': ''},
                                                                         {'bot': names[1], 'text': 'greeting', 'tool': 'none', 'map': ''}]})[1]
        br.chat(y, ('room', '/room/faction/1/', 'selam millet', {'userId': 'Nova', 'factionId': '1'}), y.now)
        _, _, job = br.queue[0]
        job['fn'](job)
        self.assertEqual(len(asked), 1)
        self.assertLessEqual(len(asked[0]['properties']['replies']['items']['properties']['bot']['enum']), 5)
        self.assertEqual({x[1].name for x in y.outgoing}, set(names[:2]))

    def test_strategy_review_turns_into_intents(self):
        y, br, asked = self.make([])
        bots = y.bots[:3]
        br.ask = lambda k, schema, **kw: {'decisions': [{'bot': b.name, 'target': 'resting', 'map': '', 'promise': ''} for b in bots]}
        br._decision({'bots': bots})
        self.assertTrue(all(b.k['intent']['target'] == 'resting' for b in bots))

    def test_whisper_prompt_knows_the_shared_history(self):
        from bot import llm
        y, br, asked = self.make([{'text': 'yo, again?'}])
        b = y.bots[0]
        b.memory.event('Nova', 'group', y.now)
        b.memory.event('Nova', 'killed_me', y.now)
        self.assertIn('grouped up 1 times', llm.shared_history(b, 'Nova'))
        br.chat(y, ('whisper', b, 'hey', {'userId': 'Nova', 'id': '1', 'factionId': '1'}), y.now)
        _, _, job = br.queue[0]
        job['fn'](job)
        self.assertIn('he killed you 1 times', asked[0])

    def test_group_request_in_a_channel_is_a_decision_not_a_map_tip(self):
        import group as GR
        from bot import llm
        self.assertEqual(llm.message_kind('who wants to group up with me?'), 'request')
        self.assertEqual(llm.message_kind('where can i find bosses?'), 'question_game')
        y, br, asked = self.make([])
        for b in y.bots:
            b.k['personality']['traits']['sociability'] = 1.0
            b.r.random = lambda: 0.0
        names = [b.name for b in y.bots]
        br.ask = lambda k, schema, **kw: (asked.append((k, schema)), {'replies': [{'bot': schema['properties']['replies']['items'][
            'properties']['bot']['enum'][0], 'text': 'sure, sent inv'}]})[1]
        with patch.object(GR, 'handle', return_value=[]) as h:
            br.chat(y, ('room', '/room/faction/1/', 'who wants to group up with me?', {'userId': 'Nova', 'id': '7', 'factionId': '1'}),
                      y.now)
            _, _, job = br.queue[0]
            job['fn'](job)
        k, schema = asked[0]
        self.assertNotIn('GAME FACTS', k)                               # no map/alien list for a group call
        self.assertIn('ACCEPT', k)
        self.assertEqual(len(schema['properties']['replies']['items']['properties']['bot']['enum']), 1)
        from bot import interaction as IX
        b = y.outgoing[-1][1]
        self.assertIn(b.name, names)
        self.assertTrue(IX.has_promise(b, 'group', 'Nova', y.now))              # Nova is offline here: "inv me", accepts his invite

    def test_queue_overflow_falls_back(self):
        y, br, asked = self.make([])
        b = y.bots[0]
        for _ in range(br.slot * 3):
            br.add(0, {'t': time.time(), 'fn': lambda j: None})
        self.assertFalse(br.add(3, {'t': time.time(), 'fn': lambda j: None}))


class GameSettingsProfile(unittest.TestCase):
    """Bots use their pack's own game-settings profile, not the player's."""

    def run_profile(self, profile):
        random.seed(9)                  # bot code also uses the module-level random: same draws for every profile, so they compare
        y = MGR.Manager(package(12, seed=9, game_settings={'profile': profile}), None, log=lambda *_: None, now=T0)
        now = T0
        for _ in range(int(6 * 3600 / 5)):
            now += 5
            y.tick(now)
        credits = sum(b.k['credits'] + b.k['stats'].get('spend_credits', 0) for b in y.bots)      # total credits earned
        return sum(b.k['ep'] for b in y.bots), credits, sum(b.k['stats'].get('death', 0) for b in y.bots)

    def test_hard_profile_slows_bots_and_fast_profile_speeds_them(self):
        hard, std, fast = self.run_profile('hard'), self.run_profile('standard'), self.run_profile('fast')
        self.assertLess(hard[1], std[1])                 # hard: credits x0.75, aliens tough
        self.assertGreater(fast[0], 2 * std[0])          # fast: rewards x5

    def test_custom_profile_multiplies_rewards(self):
        from bot import game_settings as GS
        b = Bot(dict(no=1, name='p', company=1, personality=PS.generate_personality(random.Random(1))))
        b.game_settings = GS.Profile({'profile': 'special', 'values': {'ep': 3.0}})
        b.reward('npc', ep=1000)
        self.assertEqual(b.k['ep'], 3000)


class Languages(unittest.TestCase):
    """Name and chat languages are separate; every panel language has names, chat lines and intent words."""

    def test_every_language_has_valid_names_and_all_chat_situations(self):
        from bot import language_data as LD, speech as SPC
        self.assertEqual(LD.CODES, ('tr', 'en', 'de', 'es', 'fr', 'pl', 'pt', 'ru'))
        for code in LD.CODES:
            r = random.Random(code)
            for _ in range(200):
                self.assertTrue(PS.NAME_PATTERN.match(PS.generate_name(r, code)), code)
            self.assertEqual(set(LD.LANGUAGES[code]['templates']), set(SPC.TEMPLATES), code)          # every situation in every language
            self.assertEqual(len(SPC.DIALOGUE[code]), len(SPC.DIALOGUE['en']), code)                  # and every short conversation
            self.assertFalse(any('lag' in s or 'лага' in s for s in LD.LANGUAGES[code]['templates']['general']), code)   # complaints
            b = Bot(dict(no=1, name='x', company=1, personality=PS.generate_personality(random.Random(1), lang=code)))
            self.assertTrue(SPC.template(b, 'new_ship', ship='goliath'))

    def test_mixed_names_chat_in_their_own_language_and_a_fixed_chat_language_wins(self):
        k = PS.generate_roster(3, 120)
        self.assertTrue(all(x['personality']['lang'] == x['personality']['name_lang'] for x in k))
        self.assertGreater(len({x['personality']['name_lang'] for x in k}), 5)
        k = PS.generate_roster(3, 40, lang='pl', name_lang='mixed')
        self.assertEqual({x['personality']['lang'] for x in k}, {'pl'})

    def test_changing_the_chat_language_applies_to_existing_bots_without_renaming_them(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "panel"))
        import bots as BTP
        d = {'lang': 'mixed', 'roster': PS.generate_roster(4, 20, name_lang='mixed')}
        names = [x['name'] for x in d['roster']]
        d['lang'] = 'fr'
        BTP.apply_chat_lang(d)
        self.assertEqual({x['personality']['lang'] for x in d['roster']}, {'fr'})
        d['lang'] = 'mixed'
        BTP.apply_chat_lang(d)
        self.assertTrue(all(x['personality']['lang'] == x['personality']['name_lang'] for x in d['roster']))
        self.assertEqual([x['name'] for x in d['roster']], names)

    def test_intents_are_understood_in_other_languages(self):
        from bot import speech as SPC
        for m, n in (('wer will gruppe?', 'group'), ('dodaj mnie', 'friend'), ('me chama no pv', 'special'), ('ты где', 'followup'),
                     ('hilfe bei der quest', 'quest'), ('salut tout le monde', 'greeting')):
            self.assertEqual(SPC.intent(m)[0], n, m)


class ChatFilters(unittest.TestCase):
    def setUp(self):
        from bot import llm
        self.y = MGR.Manager(dict(mode='advanced', settings=dict(catchup_hours=0, signup_sec=0), roster=PS.generate_roster(41, 4)), None, log=lambda *_: None)
        self.br = llm.Brain(self.y, log=lambda *_: None)
        self.b = self.y.bots[0]

    def test_lines_are_cleaned_or_silenced(self):
        def m(t, **kw):
            self.b.r = random.Random(7)                   # the style (capitals, punctuation) is random: two lines with the same die
            return self.br._text(self.b, t, **kw)
        self.assertEqual(m('check 2-1 for streuners 😎').strip(), m('check 2-1 for streuners').strip())
        self.assertEqual(m("gg wp'}"), m('gg wp'))
        for bad in ('Mood: relaxed, not very chatty', 'group_invite', 'how can i assist you today?', 'i have 43800 credits',
                    'selam nasılsın', 'u better shoot yourself', 'go die noob', 'kys'):
            self.assertEqual(m(bad), '', bad)
        self.assertEqual(m('this server is dead lol', echo='this server is dead lol'), '')
        self.assertTrue(m("i'm 22, playing since 2015"))                    # age and year are free
        self.assertTrue(m('2-2, 2-3, 2-4', echo='where can i find bosses?'))  # an answer without words is not an echo

    def test_player_talking_to_the_last_speaker_is_addressed(self):
        from bot import llm
        b = self.b
        b.online = True                                      # (the first population depends on the hour of the day)
        self.y.history.append((self.y.now, b.name, 'company', 'level 5 finally'))
        self.assertEqual(llm.addressed_bots(self.y, 'company', 'how did you level so fast?', [b]), [b])
        self.assertEqual(llm.addressed_bots(self.y, 'company', 'where do i find streuners?', [b]), [])
        self.assertEqual(llm.addressed_bots(self.y, 'company', 'whats ur favorite ship guys', [b]), [])
        self.assertEqual(llm.addressed_bots(self.y, 'company', 'gz!', [b]), [b])

    def test_message_types_and_company_facts(self):
        from bot import llm
        self.assertEqual(llm.message_kind('good to hear that dude, gz!'), 'congrats')
        self.assertEqual(llm.message_kind('how old are you guys lol'), 'question_personal')
        self.assertEqual(llm.message_kind('where can i find bosses?'), 'question_game')
        self.assertEqual(llm.message_kind('brb food'), 'search')
        self.assertIn('EIC players start on 2-1', llm.game_info(2))
        self.assertIn('MMO', llm.map_note('dude im on EIC how can i start 1-1?', 2))


class PlayerSuggestions(unittest.TestCase):
    """Community suggestions (2026-10-31): real-server names, trash talk, chat moderators, prime time PvP, clan orders, gate fillers."""
    setUp = Society.setUp
    advance = Society.advance

    def test_generated_names_look_like_real_servers_and_stay_addressable(self):
        from bot import name_style as NS
        k = PS.generate_roster(5, 300)
        names = [x['name'] for x in k]
        self.assertTrue(all(PS.NAME_PATTERN.match(a) and NS.is_case_safe(a) for a in names))
        decorate = [a for a in names if not a.isascii()]
        self.assertGreater(len(decorate), 60)                      # about half of the real names use decorations
        self.assertLess(len(decorate), 240)
        self.assertEqual(NS.plain('-»Ħυgσ«-'), 'hugo')
        self.assertTrue(NS.is_mentioned('-»Ħυgσ«-', 'hugo come here'))
        self.assertFalse(NS.is_mentioned('-»Ħυgσ«-', 'anyone here?'))
        self.assertEqual(PS.generate_roster(5, 300), k)             # still deterministic

    def test_dostats_names_parse_and_fill_the_roster(self):
        from bot import dostats as DS
        page = ('<tr><td>1</td><td><a href="/player/abc">-»ZYЯΛ«-</a></td></tr><tr><td><a href="/player/x1">SILNY[DZL]</a></td></tr>'
                 '<a href="/player/x2">bad name with spaces</a>')
        self.assertEqual(DS.extract(page), ['-»ZYЯΛ«-', 'SILNY[DZL]', 'bad name with spaces'])
        pool = DS.names(['tr'], download=lambda route: page)
        self.assertEqual(pool['tr'], ['-»ZYЯΛ«-', 'SILNY[DZL]'])
        self.assertEqual(DS.tags(pool), ['DZL'])
        k = PS.generate_roster(1, 3, name_lang='tr', pool=pool)
        self.assertEqual(sorted(x['name'] for x in k[:2]), sorted(pool['tr']))

    def test_trash_talk_levels(self):
        b = self.y.bots[0]
        b.k['personality']['traits'].update(aggression=0.95, talkativeness=1.0)
        self.y.settings['rude_chat'] = 0
        b.events.append({'t': self.now + 1, 'type': 'i_killed_player', 'name': 'Nova'})
        self.advance(5)
        # no taunt at the victim (the talkative bot may still chat on global about something else)
        self.assertFalse(any(x[1] is b and x[2] == 'global' and 'nova' in x[3].lower() for x in self.y.outgoing))
        self.y.settings['rude_chat'] = 3
        b.r.random = lambda: 0.0
        self.y.__dict__.pop('_last_whisper', None)
        b.events.append({'t': self.now + 1, 'type': 'i_killed_player', 'name': 'Nova'})
        self.advance(5)
        self.assertTrue(any(x[1] is b and x[2] == 'global' and 'nova' in x[3].lower() for x in self.y.outgoing))

    def test_moderators_warn_then_mute_humans_and_bots(self):
        from bot import moderation as MOD
        from bot.chat_engine import user
        self.y.settings['moderator'] = True
        modes = MOD.sec(self.y)
        self.assertEqual(len(modes), 2)
        u = user(modes[0])
        self.assertEqual((u['role'], u['clanTag']), ('mod', 'CM'))         # coloured by the client patch (ModeratorColor)
        import clan as KL
        self.assertFalse(any(KL.Clan.valid_tag(t) for t in ('CM', 'cm', 'СМ', 'ᴄᴍ')))
        self.assertTrue(KL.Clan.valid_tag('GM'))
        who = {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}
        self.assertEqual(MOD.moderate(self.y, 'Nova', 'WHY IS EVERYONE SO BAD', 'global', self.now), 'warning')
        self.assertEqual(MOD.moderate(self.y, 'Nova', 'STOP KILLING ME PLEASE', 'global', self.now), 'mute')
        self.assertIn('10', MOD.block(self.y, who, '/room/global/local/', 'en'))
        self.assertIsNone(MOD.block(self.y, who, '/room/clan/1/', 'en'))       # clan chat stays open
        self.assertTrue(any(x[1] in modes and 'nova' in x[3].lower() for x in self.y.outgoing))
        self.y.settings['ban_threshold'] = 1
        b = next(x for x in self.y.bots if not x.moderator)
        MOD.moderate(self.y, b.name, 'visit www.cheap-uri.com', 'company', self.now)
        self.assertEqual(MOD.moderate(self.y, b.name, 'www.cheap-uri.com now', 'company', self.now + 1), 'ban')
        self.assertGreater(MOD.is_muted(self.y, b.name, self.now + 3600), 0)

    def test_prime_time_gathers_pvp_bots_on_the_front(self):
        from bot.goals.pvp import PvpHunt
        from bot.brain import Context
        hour = time.localtime(self.now).tm_hour
        self.y.settings.update(prime_start=hour, prime_end=(hour + 1) % 24, prime_pvp=3.0)
        self.assertTrue(self.y.prime(self.now))
        b = self.y.bots[0]
        b.k['level'] = 20
        b.r.random = lambda: 0.1
        h = PvpHunt()
        ctx = Context(b, self.y, self.now)
        p = h.points(b, ctx)
        self.y.settings.update(prime_end=hour)                  # same hour: no prime time
        self.assertAlmostEqual(h.points(b, Context(b, self.y, self.now)) * 3.0, p, places=5)
        self.y.settings.update(prime_end=(hour + 1) % 24)
        h.start(b, ctx)
        self.assertEqual(b.plan['map'], self.y.front(self.now))

    def test_clan_orders(self):
        import clan as KL
        from bot import clan_orders as CO
        p = self.p
        p.d['pilot']['credits'] = 10 ** 7
        KL.Clan(p).handle('FoundClanRequest', {'clanTag': 'NOV', 'clanName': 'Novas', 'clanDescription': ''})
        kl = KL.clan_of(p)
        bots = self.y.bots[:4]
        for b in bots:
            b.k['clan'] = kl['id']
            b.k['personality']['traits']['loyalty'] = 1.0
            b.memory.event('Nova', 'helped_me', self.now)
        who = {'userId': 'Nova', 'id': str(p.user_id), 'factionId': '1', 'clanTag': 'NOV'}
        self.assertTrue(CO.handle(self.y, 'clan', 'everyone do quests', who, bots, self.now))
        self.assertTrue(all((b.k['intent'] or {}).get('target') == 'quest' for b in bots))
        self.assertTrue(CO.handle(self.y, 'clan', '2 of you get lf-3', who, bots, self.now))
        self.assertEqual(sum(b.k.get('savings') == 'equipment_weapon_laser_lf-3' for b in bots), 2)
        self.assertTrue(CO.handle(self.y, 'clan', 'full speed', who, bots, self.now))
        self.assertEqual(bots[0].shield_share(), CO.LAYOUT_SHARE['speed'])
        self.assertTrue(CO.handle(self.y, 'clan', 'stop', who, bots, self.now))
        self.assertIsNone(bots[0].k['intent'])
        self.assertFalse(CO.handle(self.y, 'clan', 'nice goliath lol', who, bots, self.now))
        self.assertTrue(any(x[2] == 'clan' for x in self.y.outgoing))

    def _nova_clan_with_bots(self, n=3):
        import clan as KL
        self.p.d['pilot']['credits'] = 10 ** 7
        KL.Clan(self.p).handle('FoundClanRequest', {'clanTag': 'NOV', 'clanName': 'Novas', 'clanDescription': ''})
        kl = KL.clan_of(self.p)
        bots = self.y.bots[:n]
        for b in bots:
            b.k['clan'] = kl['id']
            b.k['personality']['traits']['loyalty'] = 1.0
            b.memory.event('Nova', 'helped_me', self.now)
        return kl, bots, {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1', 'clanTag': 'NOV'}

    def test_bot_in_players_clan_keeps_membership_after_restart(self):
        """Live 2026-11-01: a fresh bot profile had clanId 0, so a bot in the player's clan became clanless on every restart."""
        import clan as KL
        from bot import society as T
        kl, bots, who = self._nova_clan_with_bots(1)
        b = bots[0]
        kl['members'][KL.name(T.profile(b))] = dict(next(iter(kl['members'].values())), rank=0)
        b.profile = None                                                     # restart: the profile is rebuilt from the skeleton
        self.assertIs(KL.clan_of(T.profile(b)), kl)

    def test_clan_hunt_and_focus_orders(self):
        from bot import clan_orders as CO
        from bot.goals import pvp as PV
        kl, bots, who = self._nova_clan_with_bots(4)
        enemy = self.y.bots[4]
        for b in bots:
            b.k['level'] = 20
            b.k['company'] = 1
        enemy.k['company'] = 2
        enemy.online = True
        self.assertEqual(CO.parse('Xavi destroyed me, find them', known=lambda a: True)['target'], 'Xavi')
        self.assertEqual(CO.parse("hunt Kaan")['target'], 'Kaan')
        self.assertEqual(CO.parse("Kaan'ı avlayın")['target'], 'Kaan')
        names = ['#Platonik', '亗**(40)TÜRK(40)**亗']                       # live 2026-11-01: names with symbols were never parsed
        known = lambda a: a in names
        self.assertEqual(CO.parse('find 亗**(40)TÜRK(40)**亗 and destroy them', known=known, names=names)['target'], names[1])
        self.assertEqual(CO.parse('#Platonik destroyed me, get him', known=known, names=names)['target'], names[0])
        self.assertIsNone(CO.parse('#Platonik nice ship', known=known, names=names))     # a name alone is not an order
        self.assertEqual(CO.parse('get lf-3')['type'], 'al')                      # the buy command keeps its meaning
        self.assertEqual(CO.parse('everyone hunt enemies')['target'], 'pvp')
        self.assertEqual(CO.parse('go to 4-4')['type'], 'git')
        self.assertTrue(CO.handle(self.y, 'clan', '2 of you hunt %s' % enemy.name, who, bots, self.now))
        hunt = [b for b in bots if (b.k.get('hunt_order') or {}).get('name') == enemy.name.lower()]
        self.assertEqual(len(hunt), 2)
        self.assertEqual(hunt[0].k['intent']['target'], 'pvp')
        self.assertGreater(PV.order_grudge(hunt[0], enemy.name, self.now), 0.5)
        self.assertEqual(PV.order_grudge(hunt[0], enemy.name, self.now + CO.HUNT_SEC + 1), 0.0)     # the order times out
        for b in bots:                                                                    # own company cannot be hunted
            b.k.pop('hunt_order', None)
        mate = next(b for b in self.y.bots[4:] if b is not enemy)
        mate.k['company'] = 1
        CO.handle(self.y, 'clan', 'hunt %s' % mate.name, who, bots, self.now)
        self.assertFalse(any(b.k.get('hunt_order') for b in bots))
        # clan focus: members of the named clan count as a grudge
        import clan as KL
        kl2 = dict(id=kl['id'] + 7, name='Reapers', tag='REAP', members={enemy.name.lower(): {'company': 2}}, applications=[], rejected=[])
        KL.CLANS[kl2['id']] = kl2
        self.addCleanup(KL.CLANS.pop, kl2['id'], None)
        self.assertEqual(CO.parse('focus [REAP] over Novas', kl['id'])['type'], 'clan_focus')
        self.assertEqual(CO.parse('prioritize Reapers', kl['id'])['clan'], kl2['id'])
        self.assertEqual(CO.parse('focus farming', kl['id'])['type'], 'focus')                # no clan named: the old focus order
        self.assertTrue(CO.handle(self.y, 'clan', 'focus [REAP]', who, bots, self.now))
        self.assertGreater(PV.order_grudge(bots[0], enemy.name, self.now), 0.5)
        self.assertEqual(PV.order_grudge(bots[0], 'someoneelse', self.now), 0.0)

    def test_player_clan_gets_diplomacy_proposals_and_answers(self):
        import clan as KL
        from bot import society
        kl, bots, who = self._nova_clan_with_bots(1)
        leader = self.y.bots[5]
        leader.k['level'], leader.k['credits'] = 12, 5_000_000
        leader.k['personality']['archetype'] = 'leader'
        leader.k['personality']['traits'].update(sociability=0.9, aggression=0.1)
        leader.k['company'] = 1                                      # same company as the player's clan (company 1)
        self.y.settings['bots_per_clan'] = 1
        for _ in range(60):
            if leader.k.get('clan'):
                break
            society.clan_actions(self.y, leader, self.now)
        k = KL.CLANS[leader.k['clan']]
        k['company'] = 0                                            # an open-faction bot clan (resolves to its leader's company)
        self.assertEqual(society.clan_company(k), leader.company)
        leader.memory.event('Nova', 'helped_me', self.now)       # the player helped this leader: a reason to propose
        for _ in range(400):                                      # a few minutes of leader turns, not a lucky roll
            society.diplomacy(self.y, leader, k, KL.Clan(society.profile(leader)), self.now)
            if k['diplomacy_requests']:
                break
        self.assertTrue(any(r['to'] == kl['id'] for r in k['diplomacy_requests']))
        self.assertIn(str(kl['id']), leader.k['last_diplo'])
        r = k['diplomacy_requests'][0]
        # no re-send after the player declines
        KL.Clan(self.p).handle('ClanEditDiploOfferRequest', {'diploId': r['id'], 'status': 'deny'})
        for _ in range(400):
            society.diplomacy(self.y, leader, k, KL.Clan(society.profile(leader)), self.now + 60)
        self.assertFalse(k['diplomacy_requests'])
        # the player's request to a leader of another company is answered when the player has been friendly
        leader.k['company'] = 3
        k['company'] = 3
        leader.memory.event('Nova', 'helped_me', self.now)
        out = KL.Clan(self.p).handle('ClanNewDiplomacyRequest', {'diploClanID': k['id'], 'diploForm': 2, 'desc': 'nap?'})
        self.assertTrue(out[0][1]['success'])
        leader.k['personality']['traits'].update(sociability=1.0)
        for _ in range(100):
            society.diplomacy(self.y, leader, k, KL.Clan(society.profile(leader)), self.now + 120)
            if not k['diplomacy_requests']:
                break
        self.assertEqual(KL.clan_relation(k['id'], kl['id']), 2)

    def test_clan_applications_prefer_friends_and_mention_the_reason(self):
        import clan as KL
        from bot import society
        kl, bots, who = self._nova_clan_with_bots(1)
        b = self.y.bots[6]
        b.k['level'] = 9
        b.memory.event('Nova', 'helped_me', self.now)
        other = dict(kl, id=kl['id'] + 99, name='Other', tag='OTH', members={'x': {'level': 9}}, applications=[], rejected=[], description='')
        self.assertIs(society.pick_clan(self.y, b, [other, kl]), kl)
        messages = set()
        for i in range(30):
            b.r.seed(i)
            messages.add(society.application_text(b, kl, self.now))
        self.assertTrue(any('nova' in m.lower() for m in messages))
        self.assertGreater(len(messages), 3)
        c = society.application_text(self.y.bots[7], other, self.now)                  # no history: level and style
        self.assertRegex(c.lower(), r'\d')

    def test_gate_fillers_answer_the_call(self):
        from bot import speech as SPC
        from bot import interaction as IX
        self.assertEqual(SPC.intent('need 2 fillers for hades')[0], 'gate')
        for b in self.y.bots:
            b.k['level'] = 15
            b.r.random = lambda: 0.0
        who = {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'}
        incoming = self.y.open_call('gate', 'Nova', who, None, 'need 2 fillers for hades', self.y.bots, self.now)
        self.assertEqual(len(incoming), 2)
        self.assertTrue(all(IX.has_promise(b, 'group', 'Nova', self.now) for b in incoming))

    def test_group_bots_enter_the_players_gate(self):
        import group as GR
        t = BotShips('test_bot_appears_as_a_player_ship')
        t.setUp()
        self.addCleanup(t.doCleanups)
        w = t.world(1)
        b = t.y.bots[0]
        b.k['map'] = 5
        t.y.entry(b, time.time())
        b.session_end = time.time() + 1e6
        w.gate = NS(key='hades')
        with patch.object(GR, 'group_of', lambda uid: NS(members={w.hid, b.uid}, leader=w.hid)):
            w._bot_t = 0
            BG.tick(w, time.time())
            self.assertIn(b.uid, w.npcs)
            self.assertEqual(b.k['intent']['target'], 'group')
        w._bot_t = 0
        BG.tick(w, time.time())                                   # left the group: the ship leaves the gate
        self.assertNotIn(b.uid, w.npcs)


class BotRankPoints(unittest.TestCase):
    """Bot rank points follow the same wiki formula as the player's (ranks.breakdown)."""

    def test_formula_matches_wiki(self):
        import ranks as RT
        from bot import society as TB
        b = Bot(dict(no=1, name='r', company=1, personality=PS.generate_personality(random.Random(3), 'grinder')))
        b.hour = lambda: T0
        b.k.update(ep=5_000_000, honor=20_000, level=12, registered_at=T0 - 30 * 86400)
        b.k['gear']['ship'] = 'ship_goliath'
        b.k['stats'].update(npc_points=1000, player_points=40, quest=7, death=5)
        expect = 50 + 200 + 40 * 3 + 12 * 100 + 30 * 6 + 10 * 1000 + 1000 / 2 + 7 * 100 - 5 * 4
        self.assertAlmostEqual(TB.points(b), expect)
        self.assertEqual(RT.R['ship_type']['ship_goliath'], 10)

    def test_kills_add_type_points(self):
        from bot import society as TB
        a = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(3), 'grinder')))
        v = Bot(dict(no=2, name='v', company=2, personality=PS.generate_personality(random.Random(4), 'grinder')))
        v.k['gear']['ship'] = 'ship_goliath'
        S.pvp_reward(a, v, None, T0)
        self.assertEqual(a.k['stats']['player_points'], 20)               # Goliath: 20 points
        tip = next(t for t, d in K.NPC['types'].items() if TB.npc_rank_points(t) > 0)
        a.k['stats']['npc_points'] = 0
        BG.npc_reward(a, NS(tip=tip, d=K.NPC['types'][tip]))
        self.assertEqual(a.k['stats']['npc_points'], TB.npc_rank_points(tip))

    def test_old_save_kills_are_estimated(self):
        b = Bot(dict(no=1, name='o', company=1, personality=PS.generate_personality(random.Random(3), 'grinder'), stats=dict(npc=1000, player=2)))
        self.assertEqual(b.k['stats']['npc_points'], 3700)
        self.assertEqual(b.k['stats']['player_points'], 2)                # Phoenix: 1 point each


class DefenseDronesAmmo(unittest.TestCase):
    """User suggestions 2026-11-01: home-map defense, staggered station defense, bot drone designs, UCB-100 and slow/freeze ammo."""
    world, embody = BotShips.world, BotShips.embody
    setUp = BotShips.setUp

    def home(self, hid_firm=1):
        w = self.world(22, 5000, 5000)                                    # 2-6: an MMO company map
        w.running = True
        w.knows = lambda uid: True
        w.hero = world_module.Mover(5400, 5000)
        ns = []
        for b in self.y.bots[:3]:
            b.k['company'] = 2
            b.k['personality']['traits'].update(aggression=0.8, rivalry=0.5, risk=0.5)
            ns.append(self.embody(w, b, 5000 + 100 * len(ns), 5300))
        return w, ns

    def test_home_map_defenders_engage_invaders_more_and_call_at_most_the_limit(self):
        w, ns = self.home()
        n = ns[0]
        now = time.time()

        def hits():
            random.seed(7)
            c = 0
            for _ in range(200):
                n.intent_time = 0
                w.defense_time = 0
                for m in ns:
                    m.target = None
                c += BG.pvp_target(w, n, now) == w.hid
            return c
        with patch.object(BG, 'hero_power', return_value=n.bot.value()['power']):     # an even match
            home = hits()
            with patch.object(BG.H, 'company', return_value=None):
                away = hits()
        self.assertGreater(home, away * 1.5)
        with patch.object(BG, 'hero_power', return_value=1.8 * n.bot.value()['power']):     # live: a 1.66x stronger invader was never engaged
            home = hits()
            with patch.object(BG.H, 'company', return_value=None):
                away = hits()
        self.assertGreater(home, 0)
        self.assertEqual(away, 0)
        for m in ns:
            m.target = None
            m.bot.target = None
            m.last_damage = 0
        w.defense_time = 0
        with patch.object(BG, 'DEFENSE_MAX', 1):
            BG.call_defense(w, n, w.hid, now)
        self.assertEqual(sum(m.target == w.hid for m in ns[1:]), 1)         # a helper, not a swarm
        BG.call_defense(w, n, w.hid, now + 5)                              # cooldown
        self.assertEqual(sum(m.target == w.hid for m in ns[1:]), 1)

    def test_hunter_flies_to_its_prey_on_the_map_and_attacks_when_in_sight(self):
        """Live 2026-11-01: a bot ordered to hunt reached the prey's map, then only killed aliens there."""
        from bot.goals import pvp as PV
        w = self.world(22, 9000, 9000)
        w.running = True
        w.knows = lambda uid: True
        w.hero = world_module.Mover(8500, 8500)
        a, p = self.y.bots[:2]
        a.k['company'], p.k['company'] = 2, 1
        a.k['personality']['traits'].update(aggression=0.9, risk=0.9)
        na, np_ = self.embody(w, a, 1000, 1000), self.embody(w, p, 6000, 6000)
        a.target = PV.PvpHunt()
        a.plan = {'hunt': 'an old grudge', 'map': 22}                     # already on PvP: the order must override the old plan
        p.k['map'] = 22
        a.k['hunt_order'] = {'name': p.name.lower(), 'end_time': time.time() + 600, 'who': 'x'}
        now = time.time()
        self.assertTrue(a.target.concrete(a, na, w, now))
        self.assertEqual(na.movement, (6000, 6000))                         # flies towards the prey it can't see yet
        na.mover = world_module.Mover(5700, 5800)
        with patch.object(BG, 'hero_power', return_value=1.0), patch('random.random', return_value=0.0):
            for _ in range(20):
                na.intent_time = 0
                if not a.target.concrete(a, na, w, now) and na.target == np_.id:
                    break
        self.assertEqual(na.target, np_.id)                                   # in sight: attacks it

    def test_drone_designs_are_bought_sent_and_counted_in_power(self):
        from bot import appearance as GR
        b = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(5), 'grinder')))
        b.k['personality']['traits'].update(aggression=0.9, frugality=0.0)
        b.k['gear']['drone'] = {'drone_iris': 2}
        b.k['uridium'] = 100_000_000
        before = b.value()['dps']
        GR.drone_shopping(b)
        self.assertEqual(sum(1 for x in b.k['gear']['drone_design']['design'] if x), 1)       # one drone per call
        GR.drone_shopping(b)
        self.assertEqual(b.k['gear']['drone_design']['design'], ['drone_designs_havoc'] * 2)
        self.assertGreater(b.value()['dps'], before)                        # Havoc full set: +10% drone lasers
        self.assertEqual([t for t, _ in GR.drone_ids(b)], [K.ITEMS['drone_designs']['drone_designs_havoc']['id']] * 2)
        c = Bot(dict(no=2, name='c', company=1, personality=PS.generate_personality(random.Random(6), 'grinder')))
        c.k['personality']['traits'].update(aggression=0.1, frugality=0.0)
        c.k['gear']['drone'] = {'drone_iris': 1}
        c.k['uridium'] = 100_000_000
        hp = c.value()['hp']
        GR.drone_shopping(c)
        self.assertEqual(c.k['gear']['drone_design']['design'], ['drone_designs_hercules'])
        self.assertAlmostEqual(c.value()['hp'], hp * 1.2)                  # Hercules full set: +20% hitpoints
        c.k['uridium'] = 10
        d = Bot(dict(no=3, name='d', company=1, personality=PS.generate_personality(random.Random(7), 'grinder')))
        d.k['gear']['drone'] = {'drone_iris': 1}
        d.k['uridium'] = 10
        GR.drone_shopping(d)
        self.assertEqual(d.k['gear']['drone_design']['design'], [''])      # cannot afford: nothing bought

    def test_ucb_100_is_used_in_pvp_and_on_tough_aliens(self):
        from bot import weapons as WP
        b = Bot(dict(no=1, name='a', company=1, personality=PS.generate_personality(random.Random(5), 'grinder')))
        b.k['personality']['traits']['frugality'] = 0.0
        b.k['stock'] = {WP.LCB: 100, WP.UCB: 100, WP.MCB50: 100}
        self.assertEqual(WP.pick_laser(b, 0, True), WP.UCB)
        self.assertEqual(WP.pick_laser(b, 10 ** 9), WP.UCB)
        b.permission['custom_ammunition'] = False
        self.assertEqual(WP.pick_laser(b, 10 ** 9, True), WP.LCB)

    def test_bot_slows_then_freezes_the_player_it_attacks(self):
        from bot import active_items as AC, weapons as WP
        w, ns = self.home()
        n = ns[0]
        b, now = n.bot, time.time()
        b.k['stock'].update({AC.DCR: 2, AC.RIC: 2})
        n.target = w.hid
        w.hero = world_module.Mover(5000, 5300 + 300)
        self.assertTrue(AC.slow_down(w, n, w, 0.9, now))
        self.assertIn('slow', w.hero_effects.d)
        self.assertFalse(AC.slow_down(w, n, w, 0.9, now + 1))              # already slowed / on cooldown
        w.hero_effects.d.clear()
        self.assertTrue(AC.slow_down(w, n, w, 0.2, now + 2))                # badly hurt: freezes
        self.assertIn('frozen', w.hero_effects.d)
        self.assertEqual(b.k['stock'][AC.RIC], 1)
        # through the combat step, attacking a player who doesn't shoot back (live: combat never reached the slowing step then)
        w.hero_effects.d.clear()
        n.__dict__.pop('cooldown', None)
        dcr = b.k['stock'][AC.DCR]
        later = now + 60
        AC.combat(w, n, later, b.value(), 0.9, [])
        self.assertEqual(b.k['stock'].get(AC.DCR, 0), dcr - 1)
        self.assertIn('slow', w.hero_effects.d)


class TalkEngine(unittest.TestCase):
    """Normal mode chat engine (bot/talk): stable personas, reading messages, true answers, bot to bot conversations, context."""
    setUp = Society.setUp
    advance = Society.advance

    def speak_lang(self, lang):
        from bot.talk import persona as PE
        for b in self.y.bots:
            b.k['personality']['lang'] = lang
        PE._cache.clear()

    def said(self, since=0, who=None):
        return [r for r in self.chat.rooms[since:] if who is None or r[2] == who] + \
               [w for w in self.chat.whispers if who is None or w[2] == who]

    def nova_says(self, text, channel='/room/faction/1/'):
        self.y.incoming_chat(channel, text, {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'})

    def test_persona_is_stable_and_personal(self):
        from bot.talk import persona as PE
        a, b = self.y.bots[0], self.y.bots[1]
        p1 = PE.Persona(a)
        p2 = PE.Persona(a)
        self.assertEqual((p1.case, p1.bio, p1.abbreviations, p1.pick('laugh', 'tr', random.Random(1))),
                         (p2.case, p2.bio, p2.abbreviations, p2.pick('laugh', 'tr', random.Random(1))))
        bios = {str(PE.Persona(b).bio) for b in self.y.bots}
        self.assertGreater(len(bios), len(self.y.bots) // 2)

    def test_messages_are_read_by_act_topic_and_addressee(self):
        from bot.talk import nlu
        for text, main, topic in (('hangi gemiyi alayım?', 'question', 'ship'), ('lordakia nerde', 'question', 'alien'),
                                  ('kaç yaşındasınız', 'question', 'age'), ('bunlar bot mu lan', 'botq', None), ('selam', 'greet', None),
                                  ('kimse var mı', 'rollcall', None), ('sjsjsj', 'laugh', None), ('where can i find saimon', 'question', 'alien'),
                                  ('is goliath worth it', 'question', 'ship'), ('gn all', 'bye', None), ('afk food', 'brb', 'food')):
            m = nlu.read(text)
            self.assertEqual((m.main, m.topic), (main, topic), text)
        m = nlu.read('Kara34 kaç levelsin', ['Kara34'])
        self.assertEqual((m.names, m.you, m.topic), (['Kara34'], True, 'level'))
        self.assertTrue(nlu.read('hangi gemiyi alayım').me)
        self.assertEqual(nlu.read('lf2 or mp1?').lasers, ['LF-2', 'MP-1'])

    def test_a_named_bot_tells_its_real_level_and_ship(self):
        self.speak_lang('en')
        a = self.y.bots[0]
        a.k['level'], a.k['gear']['ship'] = 13, 'ship_vengeance'
        n = len(self.chat.rooms)
        self.nova_says('%s what lvl r u' % a.name)
        self.advance(40, step=1)
        self.nova_says('%s what ship do you fly' % a.name)
        self.advance(40, step=1)
        lines = ' '.join(r[1] for r in self.said(n, a.name)).lower()
        self.assertIn('13', lines)
        self.assertTrue('venge' in lines, lines)

    def test_where_is_an_alien_names_only_the_askers_company_maps(self):
        import re
        from bot.talk import dialog, nlu
        self.speak_lang('tr')
        b = self.y.bots[0]
        b.k['level'] = 12
        for _ in range(20):
            act, slots, _ = dialog.move(self.y, b, nlu.read('lordakia nerde'), 'Nova', False, 'tr')
            self.assertEqual(act, 'ans_where_alien')
            maps = re.findall(r'[1-5]-[1-8]', slots['maps'])
            self.assertTrue(maps and all(m[0] == '1' for m in maps), slots)     # Nova is MMO: 1-x maps
            self.assertTrue(all(any('Lordakia' in v['name'] for v, _ in K.map_npcs(self.map_id(m))) for m in maps))

    @staticmethod
    def map_id(name):
        import map_links as H
        return {v: k for k, v in H.NAMES.items()}[name]

    def test_bots_answer_each_other_and_the_asker_thanks_once(self):
        from bot.talk import dialog, params
        self.speak_lang('en')
        self.y.outgoing = []
        a = self.y.bots[0]
        a.k['level'] = 3
        for b in self.y.bots[1:]:
            b.k['level'] = 15
            b.k['personality']['traits'].update(helpfulness=1.0, talkativeness=1.0)
        with patch.dict(params.P, p_bot_reply=1.0, p_ack=1.0, p_askback=0.0):
            n = len(self.chat.rooms)
            self.assertIsNotNone(dialog.say(self.y, a, 'ask_where_alien', 'company', self.now, slots={'alien': 'saimon'}, delay=0,
                                            question=True, meta=dict(kind='opener', depth=1, topic='alien', question=True, qtype='q_where',
                                                                     aliens=['saimon'])))
            self.advance(90, step=1)
        rows = self.chat.rooms[n:]
        self.assertEqual(rows[0][2], a.name)
        answers = [r for r in rows[1:] if r[2] != a.name]
        self.assertTrue(answers and any('1-3' in r[1] or '1-4' in r[1] for r in answers), rows)
        thanks = [r for r in rows[1:] if r[2] == a.name]
        self.assertTrue(1 <= len(thanks) <= 2, rows)              # one thank-you (it may be typed as two messages)

    def test_a_whispered_question_is_followed_by_the_answer_to_how_are_you(self):
        from bot.talk import dialog
        self.speak_lang('tr')
        b = self.y.bots[0]
        self.assertTrue(dialog.private(self.y, b, 'Nova', 'private_chat', self.now))
        self.advance(15, step=1)
        self.assertTrue([w for w in self.chat.whispers if w[0] == 'Nova' and w[2] == b.name])
        dialog.state(self.y).expect['nova'] = (self.now, b.name, 'howareyou', 'whisper')
        n = len(self.chat.whispers)
        self.y.incoming_whisper(b.name, 'iyiyim sen?', {'userId': 'Nova', 'id': str(self.p.user_id), 'factionId': '1'})
        self.advance(30, step=1)
        got = [w for w in self.chat.whispers[n:] if w[2] == b.name]
        self.assertTrue(got)
        self.assertNotIn('nova', dialog.state(self.y).expect)

    def test_a_bot_in_a_gate_does_not_name_the_instance_map(self):
        from bot.talk import dialog
        from bot import interaction as IX
        b = self.y.bots[0]
        b.k['map'] = 499
        self.assertIsNone(dialog.map_label(b.game_map))
        self.assertNotIn('map', dialog.base_slots(self.y, b, 'en'))
        k = IX.decision(self.y, b, 'followup', 'Nova', {'userId': 'Nova', 'factionId': '1'}, None, 'where are you', self.now)
        self.assertEqual(k['template'][0], 'used_in_gate')

    def test_are_you_a_bot_is_denied_in_many_ways(self):
        from bot.talk import dialog
        self.speak_lang('tr')
        out = set()
        for i, b in enumerate(self.y.bots * 2):
            dialog.state(self.y).recent.clear()
            m = dialog.compose(self.y, b, 'deny_bot', 'tr', dialog.base_slots(self.y, b, 'tr'))
            out.add(' '.join(m))
        self.assertGreater(len(out), 15)

    def test_lines_from_a_played_session_are_read_right(self):
        from bot.talk import nlu
        for text, main, topic in (('Neler yapıyorsunuz?', 'question', 'doing'), ('Bu gün neler yapıyorsunuz', 'question', 'doing'),
                                  ('chat biraz ölü mü sanki', 'question', 'quiet'), ('levelleriniz ne', 'question', 'level'),
                                  ('var mı gelen', 'helpq', None), ('gelmediniz sıçtılar ağzıma ne olacak', 'blame', None),
                                  ('anyone coming?', 'helpq', None), ('nobody came', 'blame', None), ('chat is dead lol', 'statement', 'quiet')):
            m = nlu.read(text)
            self.assertEqual((m.main, m.topic), (main, topic), text)
        self.assertTrue(nlu.read('levelleriniz ne').all)
        self.assertEqual(nlu.read('iyi mi').qtype, 'q_yn')
        self.assertTrue(nlu.read('En sevdiğiniz yemek ne').fav)
        self.assertTrue(nlu.read('emin misin').sure)
        self.assertEqual(nlu.read('elif ne yiceksin', ['elifkasirga', 'DeliFirtina']).names, ['elifkasirga'])
        self.assertEqual(nlu.read('goliath değer mi', ['Goliath_Pilot']).names, [])     # a ship is not a short name

    def test_is_it_good_after_naming_a_ship_gets_an_opinion_on_that_ship(self):
        from bot.talk import dialog, nlu
        b = self.y.bots[0]
        m = nlu.read('iyi mi')
        dialog._inherit(m, nlu.read('hangi gemiyi kullanıyorsun'), nlu.read('goliath var bende'))
        act, slots, _ = dialog.move(self.y, b, m, 'Nova', True, 'tr')
        self.assertIn(act, ('ans_good_yes', 'ans_good_no'))
        self.assertIn('gol', slots['item'].lower())
        act, _, _ = dialog.move(self.y, b, nlu.read('En sevdiğiniz yemek ne'), 'Nova', False, 'tr')
        self.assertEqual(act, 'self_fav_food')
        act, _, _ = dialog.move(self.y, b, nlu.read('hangi gemiyi kullanıyorsunuz'), 'Nova', False, 'tr')
        self.assertEqual(act, 'self_ship')                       # their own ships, not "buy a venge"

    def test_a_call_for_help_is_followed_by_on_my_way_or_excuses(self):
        from bot.talk import dialog, nlu, knowledge as KN
        a, b = self.y.bots[0], self.y.bots[1]
        a.k['intent'] = dict(target='assist', pay=1.2, end_time=self.now + 900, plan={'map': 4, 'name': 'Nova'})
        self.assertTrue(KN.helping(a, 'Nova'))
        self.assertFalse(KN.helping(b, 'Nova'))
        self.assertEqual(dialog.move(self.y, a, nlu.read('var mı gelen'), 'Nova', True, 'tr')[0], 'on_way')
        self.assertEqual(dialog.move(self.y, b, nlu.read('var mı gelen'), 'Nova', False, 'tr')[0], 'cant_help')
        self.assertEqual(dialog.move(self.y, a, nlu.read('gelmediniz'), 'Nova', True, 'tr')[0], 'excuse_helper')
        self.assertEqual(dialog.move(self.y, b, nlu.read('gelmediniz'), 'Nova', False, 'tr')[0], 'excuse')
        with patch.object(a.r, 'random', return_value=0.1):     # "how many are they?": his answer is expected
            self.assertTrue(dialog.help_reply(self.y, a, 'Nova', '1-4', 'company', self.now))
        self.assertEqual(dialog.state(self.y).expect['nova'][1:3], (a.name, 'help'))


class TalkEval(unittest.TestCase):
    """Findings of tools/chat_lab/eval.py: names are not game words, presence and event answers are true, mood shapes the topics."""
    setUp = Society.setUp
    advance = Society.advance

    def test_bot_names_are_not_read_as_game_words(self):
        from bot.talk import nlu
        m = nlu.read('AlphaFalcon how old are you', ['AlphaFalcon'])
        self.assertEqual((m.names, m.entities, m.topic), (['AlphaFalcon'], [], 'age'))
        self.assertEqual(nlu.read('Kara34 kaç levelsin', ['Kara34']).numbers, [])
        self.assertEqual(nlu.read('how many parts for alpha gate', ['AlphaHammer16']).names, [])     # the gate, not a short name
        self.assertEqual(nlu.read('((Yalniz_Akinci)) burda mı', ['AkinciYildiz', '((Yalniz_Akinci))']).names, ['((Yalniz_Akinci))'])

    def test_is_x_here_is_answered_by_x_or_with_the_truth(self):
        from bot.talk import dialog
        b = self.y.bots[1]
        listeners = self.y.listeners('company', {'userId': 'Nova', 'factionId': str(b.company)}, alive=False)
        self.assertIn(b, listeners)
        n = len(self.chat.rooms)
        dialog.on_human(self.y, 'company', '%s burda mı' % b.name, {'userId': 'Nova', 'factionId': str(b.company)}, listeners, self.now)
        self.advance(60, step=1)
        self.assertTrue([r for r in self.chat.rooms[n:] if r[2] == b.name])

    def test_event_answers_follow_the_calendar(self):
        import event_calendar as CAL
        from bot.talk import dialog, nlu
        b = self.y.bots[0]
        with patch.object(CAL, 'active', return_value={'lf4_day'}):
            act, slots, _ = dialog.move(self.y, b, nlu.read('event var mı'), 'Nova', False, 'tr')
        self.assertEqual((act, slots['event']), ('ans_event', 'lf4 günü'))
        with patch.object(CAL, 'active', return_value=set()):
            self.assertEqual(dialog.move(self.y, b, nlu.read('any event today'), 'Nova', False, 'en')[0], 'ans_event_none')

    def test_mood_shapes_what_a_bot_brings_up(self):
        from bot.talk import dialog
        b = self.y.bots[0]
        b.mood.d.update(fatigue=0.05, anger=0.0)
        calm = (dialog._mood_weight(b, 'tell_sleep'), dialog._mood_weight(b, 'complain_uri'))
        b.mood.d.update(fatigue=0.9, anger=0.9)
        self.assertGreater(dialog._mood_weight(b, 'tell_sleep'), 3 * calm[0])
        self.assertGreater(dialog._mood_weight(b, 'complain_uri'), 3 * calm[1])
        self.assertEqual(dialog._mood_weight(b, 'ask_boss'), 1.0)


class TalkFacts(unittest.TestCase):
    """Game questions are answered from this server's data: what the bot says is what the game does."""
    setUp = Society.setUp

    def ask(self, text, lang='tr', company=1):
        from bot.talk import facts as FA, nlu
        b = self.y.bots[0]
        b.k['level'] = 15
        m = nlu.read(text)
        with patch.object(b.r, 'random', return_value=0.5):
            return FA.answer(self.y, b, m, 'Nova', lang)

    def test_entities_are_found_in_player_slang(self):
        from bot.talk import facts as FA, nlu
        for text, key in (('lf4 nerden düşüyor', 'lf-4'), ('LF-4 HP kaç vuruyor', 'lf-4-hp'), ('x4 mermi', 'x4'), ('havok nasıl alınır', 'havoc'),
                          ('herk ne veriyor', 'hercules'), ('b02 kaç uri', 'sg3n-b02'), ('alfa kapısı kaç parça', 'alpha'),
                          ('promerium nasıl yapılır', 'promerium'), ('semprom nedir', 'seprom'), ('maden nerde satılır', 'ore')):
            self.assertEqual(nlu.read(text).entities[:1], [key], text)
        self.assertEqual(FA.find(nlu.fold('sabah oldu ya')), [])
        self.assertEqual(nlu.read('delta force izledim').entities, [])        # a gate name only counts when asked about

    def test_prices_and_sources_are_the_games(self):
        from bot import catalog as K
        act, s = self.ask('lf3 kaç uri')
        cur, n = K.price('equipment_weapon_laser_lf-3')
        self.assertEqual(act, 'fact_price')
        self.assertTrue(s['price'].startswith(('%dk' % (n // 1000)) if n >= 1000 else str(n)), s)
        act, s = self.ask('lf4 kaç uri')                                 # not sold: says so and where it comes from
        self.assertIsNone(K.price('equipment_weapon_laser_lf-4'))
        self.assertEqual(act, 'fact_not_sold')
        self.assertIn('epsilon', s['src'])
        act, s = self.ask('lf4 nerden düşüyor')
        self.assertIn(act, ('fact_get', 'fact_not_sold'))
        self.assertIn('epsilon', s['src'])

    def test_gates_maps_ores_and_levels_are_the_games(self):
        import json, map_links as H
        gates = json.load(open(os.path.join(K.HERE, 'data', 'gates.json'), encoding='utf8'))['gates']
        act, s = self.ask('alfa kapısı kaç parça')
        self.assertEqual((act, s['n']), ('fact_gate_parts', gates['alpha']['part']))
        act, s = self.ask('4-4 e kaç levelde girilir')
        ids = {v: k for k, v in H.NAMES.items()}
        self.assertEqual((act, s['n']), ('fact_map_level', H.level_required(ids['4-4'], 1)))
        act, s = self.ask('promerium nasıl yapılır')
        self.assertEqual(act, 'fact_ore_recipe')
        self.assertEqual(s['recipe'], '10 prometid + 10 duranium + 1 xenomit')
        act, s = self.ask('13 level için kaç tp lazım')
        levels = dict(json.load(open(os.path.join(K.HERE, 'data', 'levels.json'), encoding='utf8'))['levels'])
        self.assertEqual(act, 'fact_xp')
        self.assertEqual(s['xp'], '%sm' % ('%.2f' % (levels[13] / 1e6)).rstrip('0').rstrip('.'))
        act, s = self.ask('streuner kaç uri verir')
        self.assertEqual((act, s['uri']), ('fact_alien_reward', '1'))

    def test_every_fact_act_renders_in_every_language(self):
        from bot.talk import facts as FA, persona as PE
        from bot import language_data as LD
        b = self.y.bots[0]
        pe = PE.of(b)
        for code in LD.CODES:
            for src in FA.sources('equipment_weapon_laser_lf-4') + FA.sources('equipment_weapon_laser_lf-3'):
                self.assertTrue(FA.source_text(src, code, pe, random.Random(1)), (code, src))


class TalkLanguages(unittest.TestCase):
    def test_every_language_has_the_whole_engine(self):
        from bot.talk import lexicon as LX
        from bot import language_data as LD
        en = LX.DATA['en']
        for code in LD.CODES:
            d = LX.DATA[code]
            for part in ('lex', 'nlu', 'acts'):
                self.assertEqual(set(d[part]), set(en[part]), (code, part))
            self.assertTrue(d['bio']['cities'] and d['bio']['jobs'], code)
