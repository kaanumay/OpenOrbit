"""Bug hunt 2026-10-31: Skylab quest deadlock, Singularity/capsule ticks, once-only Return of Hero packages, daily quest
rollover at 06:30, duplicate sell entries, auction refund achievements, clan payout check and Mimesis double finish."""
import datetime
import os
import tempfile
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())        # the bot-profile / clan records must not be written to the real folder
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from test_player_reports_20261030 import Base, SKY, QU
import stores as STO
import alien as ALN


class BugHunt(Base):
    def test_skylab_upgrade_finishing_with_a_quest_does_not_deadlock(self):
        skylab = SKY.Skylab(self.p, lambda *_: None)
        skylab.send = lambda msgs: None
        skylab.quest = lambda **kw: (self.p.lock.acquire(), self.p.lock.release(), [])[2]     # quest_tracker.advance takes p.lock
        skylab.module('BASE_MODULE')['level'] = 5
        skylab.module('SOLAR_MODULE')['level'] = 5
        skylab.module('PROMETIUM_COLLECTOR')['upgrade'] = time.time() - 1
        t = threading.Thread(target=skylab.advance, daemon=True)
        t.start()
        t.join(3)
        self.assertFalse(t.is_alive(), 'advance deadlocked')
        self.assertFalse(skylab.pending_quest)

    def test_alien_tick_runs_dots_and_capsules_without_bot_fights(self):
        w = self.world()
        with patch.object(ALN.Abilities, 'dot_tick') as dot, patch.object(ALN.Abilities, 'capsule_tick') as cap:
            w.alien.tick(time.time())
        dot.assert_called_once()
        cap.assert_called_once()

    def test_return_of_hero_once_packages_are_recorded(self):
        m = self.shop()
        d = STO.Stores(self.p, m, lambda *_: None)
        loot = 'package_event-deal-return-vip-special'
        # the event's period tag must be the same for the purchase and the check: outside Return of Hero's own dates
        # the record was made under '' and the patched check looked under 'on' (date-dependent, 2026-11-22)
        with patch.object(STO.CAL, 'is_active', return_value=True):
            d.bought(loot, 1)
            self.assertIn(loot, d.bought_set('return_of_hero'))
            self.assertFalse(d.shop_gate(m.extra_entry[loot], loot))

    def test_offered_daily_quest_rolls_over_at_0630_like_its_period(self):
        noon = datetime.datetime(2026, 10, 30, 12, 0).timestamp()
        night = datetime.datetime(2026, 10, 31, 3, 0).timestamp()
        morning = datetime.datetime(2026, 10, 31, 7, 0).timestamp()
        pools = lambda now: {q for q in QU.offered(now) if 'difficulty' in QU.QUESTS[q]['pool']}
        self.assertEqual(pools(noon), pools(night))
        for q in pools(night):
            self.assertEqual(QU.period_key(q, noon), QU.period_key(q, night))
        self.assertNotEqual(pools(night), pools(morning))

    def test_duplicate_items_in_one_sell_request_are_refused(self):
        m = self.shop()
        loot = next(iter(self.p.d['ammunition']))
        iid = m.item_id(loot)
        before = dict(self.p.d['pilot'])
        out = m.sell({'itemList': [{'itemId': iid, 'quantity': 1}, {'itemId': iid, 'quantity': 1}]})
        self.assertEqual(out[0][1]['resultId'], 0)
        self.assertEqual(before.get('credits'), self.p.d['pilot'].get('credits'))

    def test_auction_refund_is_not_counted_as_earned_credits(self):
        calls = []
        with patch.object(self.p, 'ach', lambda kind, **kw: calls.append(kind)):
            self.p.gain(credits=1000, reason='auction_bookMoneyBack')
            self.assertNotIn('gain', calls)
            self.p.gain(credits=1000, reason='bonus_abschussAlien')
            self.assertIn('gain', calls)

    def test_pilot_rename_reaches_contacts_and_chat_and_keeps_offline_clan_members(self):
        import name_log as NL
        import game
        import clan as KL
        self.p.d['pilot']['userName'] = 'Eski1'
        chat = MagicMock()
        s = SimpleNamespace(profile=self.p, shop=SimpleNamespace(lang='tr'), social=SimpleNamespace(chat=chat))
        clan = {'id': 1, 'members': {'veli': {'name': 'Veli'}, 'eski1': {'name': 'Eski1'}}, 'leader': 'eski1', 'applications': [], 'rejected': []}
        with patch.dict(KL.CLANS, {1: clan}, clear=True), patch.object(KL, 'save'), patch.object(KL, 'changed'), \
                patch.object(game, 'log'):
            out = game.Session.rename(s, 'Veli')
            self.assertFalse(out[1]['success'])                       # offline member's name: his entry is not overwritten
            self.assertEqual(clan['members']['veli'], {'name': 'Veli'})
            n = NL.last()
            out = game.Session.rename(s, 'Yeni1')
        self.assertTrue(out[1]['success'])
        self.assertIn('yeni1', clan['members'])
        self.assertEqual([(e['old'], e['new']) for e in NL.events_since(n)], [('Eski1', 'Yeni1')])
        self.assertEqual(NL.apply_list(['Eski1', 'X'], NL.events_since(n)), ['Yeni1', 'X'])
        chat.update_user.assert_called_once_with(who=str(self.p.user_id), userId='Yeni1')

    def test_a_dropped_agent_job_gives_back_its_wake_up_reason(self):
        from bot import agent as AGT
        b = SimpleNamespace(events=[], k={'reminder': [{'due': 0, 'text': 'sell ore'}]}, cargo_fill=lambda: 0.0)
        refund = AGT.wake_state(b)
        self.assertIn('sell ore', AGT.wakers(None, b, 100.0))
        self.assertEqual(b.k['reminder'], [])
        refund()
        self.assertIn('sell ore', AGT.wakers(None, b, 101.0))

    def test_llm_start_retries_a_temporary_provider_error(self):
        from bot import llm as LLM
        from bot import llm_provider as PRV
        calls = []

        def launch():
            calls.append(1)
            if len(calls) == 1:
                raise PRV.HttpError(503, 'busy')
        br = LLM.Brain.__new__(LLM.Brain)
        br.server, br.running, br.slot, br.log, br.ready = SimpleNamespace(launch=launch, port=None, name='x'), True, 0, lambda *_: None, False
        br.player_server = None                  # no separate model for talking with players
        with patch.object(LLM.time, 'sleep'):
            br._open()
        self.assertEqual(len(calls), 2)
        self.assertTrue(br.ready)
        calls.clear()
        br.ready = False
        with patch.object(LLM.time, 'sleep'):
            br.server.launch = lambda: (calls.append(1), (_ for _ in ()).throw(PRV.HttpError(401, 'bad key')))
            br._open()
        self.assertEqual(len(calls), 1)                                # wrong key: no retries
        self.assertFalse(br.ready)


if __name__ == '__main__':
    unittest.main()
