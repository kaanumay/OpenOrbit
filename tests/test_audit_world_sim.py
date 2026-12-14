"""Audit 2026-11-22 S2 (world simulation): range markers, attack highlight, step isolation, stop inside a step, boxes, rewards."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
from player_profile import Profile
import world as W

STREUNER = '84'
UCB, MCB, LCB = 'ammunition_laser_ucb-100', 'ammunition_laser_mcb-25', 'ammunition_laser_lcb-10'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Profile(path=str(Path(tmp.name) / 'pilot.json'))
        self.sent = []
        self.w = W.World(self.p, self.sent.extend, lambda *_: None, 4)
        self.w.hero = W.Mover(5000, 5000)
        self.p.d['equipment']['laser'] = ['equipment_weapon_laser_lf-3'] * 2
        for a in (UCB, MCB, LCB):
            self.p.d['ammunition'][a] = 10000
        self.p.d['ammunition']['ammunition_rocket_r-310'] = 100
        self.p.d['selected']['laser'] = UCB
        self.p.d['selected']['rocket'] = 'ammunition_rocket_r-310'
        template = next(m for m in json.loads((ROOT / 'server/data/defaults/login.json').read_text())['ready']
                        if m['_m'] == 'MenuInitializationCommand')
        self.p.patch_template('MenuInitializationCommand', template)

    def npc(self, x, y):
        n = self.w.spawn_npc_at(STREUNER, x, y)
        n.next_think = 1e18
        return n

    def names(self):
        return [m[0] for m in self.sent]


class RangeMarker(Base):
    """K4a-1: AttackRangeExceededCommand.type is the client's LASER=0, ROCKET=1 (AttackRangeExceededCommand.cs; recording)."""

    def test_laser_out_of_range_is_type_laser(self):
        n = self.npc(5000 + 2000, 5000)
        self.w.target, self.w.attacking = n.id, True
        self.w.hero_laser(time.time())
        r = [f for m, f in self.sent if m == 'AttackRangeExceededCommand']
        self.assertEqual([(f['type'], f['uid']) for f in r], [(W.RANGE_LASER, n.id)])
        self.assertEqual(W.RANGE_LASER, 0)

    def test_rocket_out_of_range_is_type_rocket(self):
        n = self.npc(5000 + 2000, 5000)
        self.w.rocket({'targetId': n.id})
        r = [f for m, f in self.sent if m == 'AttackRangeExceededCommand']
        self.assertEqual([f['type'] for f in r], [1])
        self.assertEqual(W.RANGE_ROCKET, 1)


class AttackHighlight(Base):
    """K4a-2: the highlight is on the selected laser ammo; an ammo change during the attack sends Remove(old) then Add(new)
    (recording 20261027_235305 t=50.658, 63.904); after a kill the client's AttackAbortLaserRequest removes it."""

    def highlights(self):
        return [(m[0][6:9], f['itemId']) for m, f in [(m, m[1]) for m in self.sent] if m[0].startswith('UIItem')]

    def test_add_change_and_stop(self):
        n = self.npc(5100, 5000)
        self.w.laser_start({'targetId': n.id})
        self.assertEqual(self.highlights(), [('Add', UCB)])
        self.sent.clear()
        self.w.menu_action({'menuItemId': MCB, 'actionType': 1})
        names = [m[0] for m in self.sent]
        self.assertEqual(self.highlights(), [('Rem', UCB), ('Add', MCB)])
        self.assertLess(max(i for i, x in enumerate(names) if x == 'MenuItemStatusCommand'), names.index('UIItemRemoveHighlightCommand'))
        self.sent.clear()
        self.w.laser_stop()
        self.assertEqual(self.highlights(), [('Rem', MCB)])

    def test_change_when_not_attacking_sends_no_highlight(self):
        self.w.menu_action({'menuItemId': MCB, 'actionType': 0})
        self.assertEqual(self.highlights(), [])

    def test_removed_after_kill(self):
        n = self.npc(5100, 5000)
        self.w.laser_start({'targetId': n.id})
        self.w.hit_npc(n.id, 10 ** 7, 1)              # the target dies: attacking drops without laser_stop
        self.assertFalse(self.w.attacking)
        self.sent.clear()
        self.w.laser_stop()                           # the client's AttackAbortLaserRequest
        self.assertEqual(self.highlights(), [('Rem', UCB)])
        self.sent.clear()
        self.w.laser_stop()
        self.assertEqual(self.highlights(), [])

    def test_no_attack_while_jumping(self):
        n = self.npc(5100, 5000)
        self.w.jumping = True
        self.w.laser_start({'targetId': n.id})
        self.assertFalse(self.w.attacking)
        self.assertEqual(self.highlights(), [])


class StepIsolation(Base):
    """One alien's or the session's error must not stop the other aliens of the map (the step used to abort at the first error)."""

    def test_one_alien_error_does_not_stop_others(self):
        a, b = self.npc(9000, 9000), self.npc(9100, 9000)
        seen, think = [], W.World.think

        def broken(w, n, now):
            if n is a:
                raise RuntimeError('broken alien')
            seen.append(n.id)
            return think(w, n, now)
        self.w.think = broken.__get__(self.w)
        self.w.step(time.time())
        self.assertIn(b.id, seen)

    def test_alien_destroyed_earlier_in_the_loop_does_not_think(self):
        a, b = self.npc(9000, 9000), self.npc(9100, 9000)
        seen, think = [], W.World.think

        def killer(w, n, now):                         # a's turn destroys b (a bot ship's shot inside BG.think does this)
            seen.append(n.id)
            if n is a:
                w.hit_npc(b.id, 10 ** 7, 1)
            return think(w, n, now)
        self.w.think = killer.__get__(self.w)
        self.w.npcs = {a.id: a, b.id: b}
        self.w.step(time.time())
        self.assertIn(a.id, seen)
        self.assertNotIn(b.id, seen)

    def test_session_error_does_not_freeze_aliens(self):
        b = self.npc(9100, 9000)
        seen, think = [], W.World.think

        def boom(now):
            raise RuntimeError('session subsystem')
        self.w.session_tick = boom
        self.w.think = (lambda w, n, now: (seen.append(n.id), think(w, n, now))).__get__(self.w)
        self.w.step(time.time())
        self.assertIn(b.id, seen)


class StopInsideStep(Base):
    """A portal jump runs the session's map change from a timer inside the world's step: the old world must send nothing after it
    (its aliens' movement went to the client after the new map's login bundle) and the messages of the step before it go first."""

    def run_step(self, now):
        w = self.w                                     # the body of World.loop
        w._loop_ident, w._batch = threading.get_ident(), []
        try:
            w.step(now)
        finally:
            batch, w._batch = w._batch, None
        if batch:
            w.send_raw(batch)

    def test_nothing_after_the_map_change(self):
        n = self.npc(5300, 5000)
        n.next_think = 0
        self.w.visible.add(n.id)
        now = time.time()

        def change_map():
            self.w.stop()
            self.sent.append(('JumpToServerCommand', {}))
        self.w.later(-1, lambda: self.w.send([('BeaconCommand', {'early': True})]))
        self.w.later(-0.5, change_map)
        self.w.later(-0.2, lambda: self.w.send([('ShipCreateCommand', {'userId': 1})]))
        self.run_step(now)
        names = self.names()
        self.assertEqual(names[-1], 'JumpToServerCommand', names)
        self.assertIn('BeaconCommand', names)


class Rewards(Base):
    def test_kill_reward_given_when_the_world_stops(self):
        n = self.npc(5100, 5000)
        ep = self.p.d['pilot'].get('ep', 0)
        self.w.hit_npc(n.id, 10 ** 7, 1)
        self.w.stop()
        self.assertGreater(self.p.d['pilot'].get('ep', 0), ep)


class PendingAlienDamage(Base):
    def test_no_damage_from_before_death_after_a_quick_repair(self):
        n = self.npc(5100, 5000)
        now = time.time()
        self.w.npc_hit_tick(n, 500, now)              # a hit summed for the next second
        self.w.hurt_hero(10 ** 9, n, now=now)         # destroyed in the same second
        self.assertTrue(self.w.hero_dead)
        self.w.kill_screen_repair({'selection': {'repairTypeValue': W.REPAIR_BASE}})
        self.assertFalse(self.w.hero_dead)
        hp = self.p.d['ship']['hitPoints']
        self.w.npc_hit_flush(n)
        self.assertEqual(self.p.d['ship']['hitPoints'], hp)


class Boxes(Base):
    def test_box_hash_differs_from_ores(self):
        self.w.ores['abcd'] = dict(tip=1, x=1, y=1)
        hashes = iter(['abcd', 'efgh'])
        orig = W.rand_hash
        W.rand_hash = lambda: next(hashes)
        self.addCleanup(setattr, W, 'rand_hash', orig)
        h = self.w.drop_box('BONUS_BOX', 10, 10, ('credits', 1), None)
        self.assertEqual(h, 'efgh')


if __name__ == '__main__':
    unittest.main()
