"""Auto Mode in Galaxy gate mode on the event gates and Deep Space Echoes, and the panel's map list: a real session without a client.
The bot's step runs in the world loop as in the game; the test only answers the map changes and destroys the waves."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix='oo_pilot_gates_')
os.environ.setdefault('OO_SAVE_DIR', TMP)          # the name record / clan records must not be written to the real folder
os.environ.setdefault('OO_LOG_DIR', TMP)
SERVER = Path(__file__).resolve().parents[1] / 'server'
sys.path.insert(0, str(SERVER))
_argv, sys.argv = sys.argv, ['game.py', TMP]
import game                               # noqa: E402
sys.argv = _argv
import echoes as EC                       # noqa: E402
import event_calendar as CAL              # noqa: E402
import event_gate as EKP                  # noqa: E402
import galaxy_gates as GG                 # noqa: E402
import map_links as H                     # noqa: E402
import settings as SET                    # noqa: E402
import world as W                         # noqa: E402
from pilot import config as C             # noqa: E402
from player_profile import Profile        # noqa: E402


class Sock:
    def sendall(self, data):
        pass


class Case(unittest.TestCase):
    level = 25

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old = game.PROFILE, H.JUMP_DELAY_SEC, SET.multiplier, EKP.reset_in
        self.addCleanup(self.restore)
        H.JUMP_DELAY_SEC = 0.2
        SET.multiplier = lambda name, *a, _o=SET.multiplier: 0.02 if name == 'wave_wait' else _o(name, *a)
        EKP.reset_in = lambda now=None: 3600.0         # not in the five minutes before the daily reset
        CAL.configure(['x', '--event=none'])
        (Path(tmp.name) / 'slot').mkdir()
        p = self.p = Profile(game.TEMPLATE.entry.get('seed'), str(Path(tmp.name) / 'slot' / 'profile.json'))
        p.d['pilot'].update(level=self.level, factionId=2, uridium=10 ** 6)
        st = game.TEMPLATE.station(5)
        p.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
        game.PROFILE = p
        self.s = game.Session(Sock(), ('test', 0))
        self.addCleanup(lambda: self.s.world and self.s.world.stop())
        self.s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
        self.s.on_packet('LoginRequest', 7, {}, None)
        self.ready()
        self.pilot = next(o for o in self.s.extra.systems if type(o).__name__ == 'Pilot')

    def restore(self):
        game.PROFILE, H.JUMP_DELAY_SEC, SET.multiplier, EKP.reset_in = self.old
        CAL.configure(['x', '--event=none'])

    def ready(self):
        self.s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)

    def start(self, keys, **gates):
        C.save(self.pilot.cfg_path, dict(C.load(self.pilot.cfg_path), enabled=True, mode='gate', move_mode='server',
                                         boxes=dict(bonus=False, cargo=False, event=False),
                                         gates=dict(keys=keys, then='stop', **gates)))
        self.pilot.tick(time.time())

    def play(self, until, timeout=40, kill=True):
        """Lets the bot fly (the ship arrives at once) and destroys the waves until until() -> the maps seen."""
        maps, end = [], time.time() + timeout
        while time.time() < end:
            if self.s.map_pending:
                self.ready()
            w = self.s.world
            if w is not None:
                with w.lock:
                    if w.map_id not in maps[-1:]:
                        maps.append(w.map_id)
                    if w.hero.t1 > time.time():
                        w.hero = W.Mover(w.hero.x1, w.hero.y1)
                    if kill and w.gate and not w.hero_dead:
                        self.p.set_hull(hp=self.p.d['ship']['hitMax'])
                        for n in list(w.npcs.values()):
                            if n.alive and not n.d.get('friendly'):
                                w.hit_npc(n.id, 10 ** 11, 1)
            if until():
                return maps
            time.sleep(0.03)
        self.fail('timeout: maps %s, activity %s, notes %s' % (maps, self.pilot.mode, self.pilot.stats.view(time.time())))

    def stopped(self):
        return not self.pilot.cfg['enabled']

    def reason(self):
        return self.pilot.stats['stop_reason']


class EventGates(Case):
    def test_compromising_invasion_from_the_station_to_the_end_and_home(self):
        self.start(['invasion'])
        maps = self.play(lambda: self.pilot.gate_in == 'invasion', kill=False)
        self.s.event_gates.gate('invasion')['wave'] = 6            # the last two of its eight waves (hundreds of aliens in all)
        maps += self.play(self.stopped)
        self.assertEqual(maps, ['5', '305', '305', '5'])
        self.assertEqual((self.reason(), self.s.event_gates.gate('invasion')['done']), ('gate_done', 1))

    def test_the_breach_and_a_closed_gate_is_passed_over(self):
        CAL.configure(['x', '--event=winter'])
        self.start(['birthday', 'breach_easy', 'breach'])
        maps = self.play(self.stopped)
        self.assertEqual([m for m in maps if m != '5'], ['77', '78'])
        self.assertEqual(self.reason(), 'gate_done')

    def test_a_gate_of_several_maps_takes_the_portals_between_them(self):
        CAL.configure(['x', '--event=plutus'])
        self.start(['plutus_easy'])
        maps = self.play(lambda: self.s.world and int(self.s.world.map_id) == 452)
        self.assertEqual(maps, ['5', '450', '451', '452'])

    def test_a_gate_whose_lives_ran_out_is_not_entered_again(self):
        self.start(['invasion'])
        self.play(lambda: self.pilot.gate_in == 'invasion', kill=False)
        w = self.s.world
        with w.lock:
            self.s.event_gates.end('invasion')                     # the last life lost
            w.gate.phase = 'void'
            w.npcs.clear()
            w.add_gate(self.s.event_gates.exit_portal('invasion', w.map_id))
        self.play(self.stopped, kill=False)
        self.assertEqual((self.s.world.map_id, self.reason()), ('5', 'gate_lives'))

    def test_the_gates_offered(self):
        act = self.pilot.act
        keys = act.event_keys()
        self.assertLessEqual({'plutus', 'plutus_easy', 'vortex', 'birthday', 'breach', 'breach_easy', 'invasion', 'quarantine', 'permafrost',
                              'invasion_old_1_2'}, set(keys))
        self.assertFalse({'start', 'fiesta_1', 'invasion_old_1_1'} & set(keys))       # Quests mode, vouchers, another company
        self.assertTrue(all(act.event_map(k) for k in keys))
        self.assertFalse(act.gate_info('quarantine')['open'])                      # its CPU was not used
        self.assertEqual(act.gate_info('alpha')['name'], GG.GATES['alpha']['name'])


class Echoes(Case):
    def setUp(self):
        super().setUp()
        self.e = self.s.pve.echoes
        self.hid = int(self.p.ship()['hangarId'])

    def test_levels_are_played_until_none_can_be_started(self):
        self.p.add_resource(EC.D['ticket'], 1)
        self.e.select_ships({'hangarId': [self.hid]})
        self.e.st['order']['0'] = [1, 2, 3, 4]                     # destroy, guard ...
        self.start([EC.Echoes.key])
        maps = self.play(lambda: self.e.st['level'] == 3 and self.s.world and int(self.s.world.map_id) == EC.D['hall'])
        self.assertEqual(maps, ['5', '473', '474', '473', '475', '473'])
        self.assertEqual(self.p.resource(EC.D['ticket']), 0)
        self.e.st['none'].append(self.hid)                         # the roster's only ship is lost: home, then the end
        self.play(self.stopped)
        self.assertEqual((self.s.world.map_id, self.reason()), ('5', 'echoes_ships'))

    def test_roster_and_permit_are_left_to_the_player(self):
        self.assertEqual(self.pilot.act.echoes_info()['why'], 'echoes_ships')
        self.e.select_ships({'hangarId': [self.hid]})
        self.start([EC.Echoes.key])
        self.assertEqual(self.play(self.stopped), ['5'])
        self.assertEqual((self.reason(), self.p.d['pilot']['uridium']), ('echoes_permit', 10 ** 6))

    def test_the_same_level_is_not_tried_for_ever(self):
        self.p.add_resource(EC.D['ticket'], 1)
        self.e.select_ships({'hangarId': [self.hid]})
        self.start([EC.Echoes.key])
        tries = []

        def lose():
            lv, w = self.e.level, self.s.world
            if lv and lv.get('end_time') and w is not None and w.gate:
                with w.lock:
                    if self.e.level is lv:
                        self.e.fail('Time is up.')
                        tries.append(lv['no'])
            return self.stopped()
        self.play(lose)
        self.assertEqual((tries, self.reason()), ([1, 1, 1], 'echoes_failed'))


class MapList(Case):
    level = 16

    def test_maps_above_the_level_are_listed_as_locked(self):
        """Player report: the 5-X and BL maps are missing from Auto Mode's map list (they were hidden below their level)."""
        maps = {m['name']: m for m in self.pilot.act.map_list()}
        self.assertLessEqual({'5-1', '5-2', '5-3', '5-4', 'BL-1', 'BL-2', 'BL-3'}, set(maps))
        self.assertTrue(maps['5-1']['open'] and maps['5-4']['open'])
        self.assertEqual([(maps[n]['level'], maps[n]['open']) for n in ('BL-2', 'BL-1')], [(17, False), (24, False)])


if __name__ == '__main__':
    unittest.main()
