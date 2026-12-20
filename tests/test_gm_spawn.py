"""The GM console's Spawn page: the client sends the game.xml npcId (player report 2026-10-30: Emperor Kristallon -> Battleray,
Ufo -> Boss Saimon, some of the NPCs never spawned)."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import event_calendar as CAL
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import world as world_module
import game  # noqa: F401  (sets up the types)
import gm_console as GM
from player_profile import Profile


class SpawnTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (ROOT / 'server/data/defaults/login.json').open(encoding='utf8') as stream:
            entry = json.load(stream)
        self.p = Profile(entry.get('seed'), path=str(Path(tmp.name) / 'profile.json'))
        self.p.d['position'].update(mapId=6, x=10000, y=6000)
        self.w = world_module.World(self.p, lambda m: None, lambda s: None, 6, None)
        self.k = GM.Console(SimpleNamespace(world=self.w, profile=self.p), lambda *_: None)

    def spawn(self, npc_id):
        before = set(self.w.npcs)
        self.k.cmd_spawn([], {'npcType': npc_id, 'amount': 1})
        new = [self.w.npcs[i] for i in set(self.w.npcs) - before]
        self.assertEqual(len(new), 1, npc_id)
        return new[0]

    def test_npc_id_wins_over_a_colliding_type_key(self):
        self.assertEqual(self.spawn('115').d['name'], '-=[ Emperor Kristallon ]=-')
        self.assertEqual(self.spawn('62').d['name'], '-=[ Battleray ]=-')
        self.assertEqual(self.spawn('1').d['name'], '-=[ Streuner ]=-')

    def test_client_npc_without_server_type_spawns_with_its_model_and_name(self):
        ufo = self.spawn('25')
        self.assertEqual((ufo.model, ufo.d['name']), ('ship_admin', '-=[ UFO ]=-'))
        self.assertNotEqual(world_module.CFG['types'][ufo.tip]['name'], ufo.d['name'])      # the type's shared dict does not change

    def test_spawned_alien_does_not_respawn(self):
        # player report: the GM's aliens came back after each kill in a Galaxy Gate (World.kill scheduled a map respawn for them)
        n = self.spawn('1')
        before = [p for p in self.w.pending if p[1] == 'npc']
        with self.w.lock:
            self.w.kill(n)
        self.assertEqual([p for p in self.w.pending if p[1] == 'npc'], before)

    def test_amount_over_the_limit_is_capped_and_said(self):
        before = set(self.w.npcs)
        msgs = self.k.cmd_spawn([], {'npcType': '1', 'amount': 500})
        self.assertEqual(len(set(self.w.npcs) - before), GM.SPAWN_MAX)
        self.assertIn('x%d of 500 (limit %d)' % (GM.SPAWN_MAX, GM.SPAWN_MAX), repr(msgs))

    def test_every_npc_of_the_client_list_spawns(self):
        missing = [i for i in GM.GM_NPC if not GM.spawn_type(i)[0]]
        self.assertEqual(missing, [])


if __name__ == '__main__':
    unittest.main()
