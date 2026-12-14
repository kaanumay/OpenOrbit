"""Bug hunt 2026-11-03 (social/network/combat): guest id conversion, chat whispers and room membership, packet decoding of NaN,
expired effects reported after a mods() call, unstable module secondaries."""
import os
import random
import struct
import sys
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import chat as CHT
import multiplayer as MP
import protocol as P
import ship_module as SM
import status_effects as SE


class Conn:
    def __init__(self, srv, name, uid):
        self.c = CHT.Connection(srv, None, 'ep_' + name)
        self.out = []
        self.c.send = self.out.append
        self.c.user = {'userId': name, 'id': str(uid), 'globalId': 'g' + str(uid), 'role': 'chatter'}
        srv.conns[self.c.ep] = self.c


class BugHunt(unittest.TestCase):
    def test_guest_id_conversion_touches_only_player_ids(self):
        d = {'pilot': {'userId': 1, 'factionId': 1, 'clanId': 1, 'mapId': 1}, 'position': {'mapId': 1}, 'hangarId': 1,
             'auction': {'bids': {'a|b': {'bid': 1}}, 'history': [{'who': 1, 'bid': 1}]},
             'mail': [{'sender_id': 1, 'recipient_ids': [1, 5]}], 'clan': {'log': [{'balanceUserId': 1}]}, 'asteroids': [1]}
        MP.convert_ids(d, 1, 2000000007)
        self.assertEqual(d['pilot'], {'userId': 2000000007, 'factionId': 1, 'clanId': 1, 'mapId': 1})
        self.assertEqual((d['position']['mapId'], d['hangarId'], d['asteroids']), (1, 1, [1]))
        self.assertEqual(d['auction'], {'bids': {'a|b': {'bid': 1}}, 'history': [{'who': 2000000007, 'bid': 1}]})
        self.assertEqual(d['mail'][0], {'sender_id': 2000000007, 'recipient_ids': [2000000007, 5]})
        self.assertEqual(d['clan']['log'][0]['balanceUserId'], 2000000007)

    def test_whisper_goes_only_to_the_exact_name(self):
        srv = CHT.Chat(log=lambda *a: None, port=0)
        a, b = Conn(srv, 'ali', 1), Conn(srv, 'alice_bob', 2)
        b.c.handlers.add('/whisper/9_alice_bob/')
        srv.whisper(a.c, '/whisper/7_bob/', {'msg': 'hi'}, 1)
        self.assertEqual(b.out, [])
        self.assertEqual(a.out[-1].get('errorReason'), 'notFound')
        srv.whisper(a.c, '/whisper/7_alice_bob/', {'msg': 'hi'}, 2)
        self.assertEqual(b.out[-1]['data']['msg'], 'hi')
        self.assertFalse(srv.bot_whisper('bob', 'x', 'bot', {}))

    def test_room_registration_needs_a_room_the_server_joined(self):
        srv = CHT.Chat(log=lambda *a: None, port=0)
        a, spy = Conn(srv, 'ali', 1), Conn(srv, 'spy', 2)
        srv.join(a.c, 'clan', 'clan', '77')
        for x in (a, spy):
            srv.on_message(x.c, {'t': CHT.T_REGISTER, 'path': '/room/clan/77/', 'requestId': 1})
        self.assertIn('/room/clan/77/', a.c.handlers)
        self.assertNotIn('/room/clan/77/', spy.c.handlers)
        n = len(a.out)
        srv.relay(spy.c, '/room/clan/77/', {'msg': 'leak'})
        self.assertEqual(len(a.out), n)
        srv.room_drop('1', 'clan', '77')
        self.assertNotIn('/room/clan/77/', a.c.joined)

    def test_nan_in_an_int_field_is_a_decode_error_not_a_crash(self):
        mid = next(iter(P.spec().by_id))
        with patch.object(P, '_steps', side_effect=ValueError('cannot convert float NaN to integer')):
            self.assertIn('NaN', P.decode_message(struct.pack('>H', mid) + bytes(8))[4])
        with patch.object(P, '_steps', side_effect=RecursionError()):
            self.assertEqual(P.decode_message(struct.pack('>H', mid))[4], 'RecursionError')

    def test_mods_call_does_not_hide_an_expired_effect(self):
        e = SE.Effects()
        now = time.time()
        e.add('slow', 1, 0.3, now=now)
        e.slow(now + 1.05)
        self.assertEqual(e.expired(now + 1.06), {'slow'})
        self.assertNotIn('slow', e.d)

    def test_unstable_secondary_attributes_stay_small(self):
        loot = next(k for k, v in SM.M.items() if v.get('unstable') and v['unstable']['interval']['caps'][1] > 3)
        rng = random.Random(3)
        for _ in range(300):
            big = [v for _, v in SM.roll(loot, rng)['attribute'] if v > 0.03]
            self.assertLessEqual(len(big), 1)


if __name__ == '__main__':
    unittest.main()
