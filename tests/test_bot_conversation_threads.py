"""Development wave 2026-11-23, agent CA: threaded bot conversations (follow-ups, second opinions, no double answers, no topic
repeats in a channel) and chat tied to real world events (PvP kills and losses, deaths, quests, gates/modes, calendar events)."""
import random
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import test_bots as TB                                            # server path, calendar patch, fake chat / session
from bot.talk import dialog as D, params as PR, persona as PE
from bot import playstyle as PL


class Low(random.Random):
    """A bot's random source that always says yes to a chance."""

    def random(self):
        return 0.0


class Threads(unittest.TestCase):
    setUp = TB.Society.setUp
    advance = TB.Society.advance

    def lang(self, code):
        for b in self.y.bots:
            b.k['personality']['lang'] = code
            b.k['personality']['traits'].update(talkativeness=1.0, helpfulness=1.0)
        PE._cache.clear()

    def spy(self):
        """[(bot name, act, channel, slots, meta)] of every line the talk engine queues."""
        out, real = [], D.say

        def say(y, b, act, channel, now, slots=None, **k):
            t = real(y, b, act, channel, now, slots=slots, **k)
            if t is not None:
                out.append((b.name, act, channel, dict(slots or {}), dict(k.get('meta') or {})))
            return t
        p = patch.object(D, 'say', say)
        p.start()
        self.addCleanup(p.stop)
        return out

    def talkers(self):
        return [b for b in self.y.bots if not PL.quiet(b)]

    def test_an_answer_with_and_you_is_answered_once(self):
        """The asker answered both the answer (shared his own) and its "and you?": "2008'den beri" + "ilk başladığımda 2008"."""
        self.lang('tr')
        log = self.spy()
        a = self.talkers()[0]
        with patch.dict(PR.P, p_bot_reply=1.0, p_askback=1.0, p_share=1.0, p_opinion=0.0, spontaneous_per_min=0.0):
            D.say(self.y, a, 'ask_howlong', 'company', self.now, delay=0, question=True,
                  meta=dict(kind='opener', depth=1, topic='playtime', question=True, all=True))
            self.advance(150, step=1)
        mine = [x[1] for x in log if x[0] == a.name][1:]
        self.assertTrue(any(x[0] != a.name and x[1].startswith('askback') for x in log), log)
        self.assertEqual(len([x for x in mine if x.startswith('self_playtime')]), 1, log)

    def test_the_asker_questions_a_game_answer_and_thanks_after_the_reason(self):
        self.lang('en')
        log = self.spy()
        a = self.talkers()[0]
        for b in self.y.bots:
            b.k['level'] = 15
        a.k['level'] = 3
        with patch.dict(PR.P, p_bot_reply=1.0, p_followup=1.0, p_ack=1.0, p_opinion=0.0, p_askback=0.0, spontaneous_per_min=0.0):
            D.say(self.y, a, 'ask_laser', 'company', self.now, delay=0, question=True,
                  meta=dict(kind='opener', depth=1, topic='laser', question=True, qtype='q_which'))
            self.advance(200, step=1)
        mine = [x[1] for x in log if x[0] == a.name]
        self.assertEqual(mine[0], 'ask_laser')
        self.assertIn(mine[1], ('ask_why', 'ask_sure'), log)
        self.assertEqual(mine[2:], ['ack'], log)                      # one follow-up, then thanks: no "why?" loop
        fu = next(x for x in log if x[1] in ('ask_why', 'ask_sure'))
        reason = [x for x in log if x[4].get('fu') and x[0] == fu[4]['reply_to']]
        self.assertEqual(len(reason), 1, log)
        self.assertEqual(reason[0][1], 'sure_yes' if fu[1] == 'ask_sure' else 'why_generic')

    def test_a_third_bot_adds_its_own_view_and_the_answerer_may_hold_his_ground(self):
        self.lang('en')
        log = self.spy()
        a = self.talkers()[0]
        for b in self.y.bots:
            b.k['level'] = 15
        a.k['level'] = 3
        with patch.dict(PR.P, p_bot_reply=1.0, p_followup=0.0, p_ack=0.0, p_opinion=1.0, p_defend=1.0, p_askback=0.0, spontaneous_per_min=0.0):
            D.say(self.y, a, 'ask_ship_worth', 'company', self.now, slots={'item': 'goli'}, delay=0, question=True,
                  meta=dict(kind='opener', depth=1, topic='ship', question=True, qtype='q_worth', ships=['goliath']))
            self.advance(200, step=1)
        answers = [x for x in log if x[4].get('kind') == 'answer' and x[4].get('reply_to') == a.name]
        views = [x for x in log if x[4].get('kind') == 'opinion']
        self.assertTrue(answers and views, log)
        b, c = answers[0][0], views[0][0]
        self.assertNotIn(c, (a.name, b))
        self.assertFalse(PL.quiet(self.y.name_index[c.lower()]))
        self.assertIn(views[0][1], ('agree', 'disagree_yes', 'disagree_no'))
        self.assertEqual(len(views), 1, log)                                    # one view per question, not one per answer
        mine = D.move(self.y, self.y.name_index[c.lower()], D.meta_msg('', dict(topic='ship', question=True, qtype='q_worth',
                                                                                ships=['goliath'])), a.name, False, 'en')
        self.assertEqual(views[0][1] == 'agree', mine[0] == answers[0][1])     # agrees exactly when its own view is the same
        defend = [x for x in log if x[1] == 'defend']
        self.assertEqual(bool(defend), views[0][1].startswith('disagree'))
        if defend:
            self.assertEqual((defend[0][0], defend[0][4]['reply_to']), (b, c))

    def test_a_nickname_is_the_same_item(self):
        """"Nosto mantıklı" ... "hmm, bence nostromo" was a disagreement with the same ship."""
        self.assertEqual(D._canon('nosto'), D._canon('nostromo'))
        self.assertEqual(D._canon('lf2'), D._canon('LF-2'))
        self.assertNotEqual(D._canon('goli'), D._canon('venge'))

    def test_reactions_to_news_follow_persona_and_relations(self):
        meta = dict(D.EVENT_ACTS['pvp_loss'][1], foe='Killer')
        teller = self.y.bots[0]
        c = self.y.bots[1]
        calm, angry = NS(aggr=0.2), NS(aggr=0.9)
        with patch.object(PE, 'of', lambda b: calm):
            self.assertEqual(D._react_act(c, teller, meta, self.now), 'sympathy_short')
            c.memory.event('Killer', 'killed_me', self.now)
            self.assertEqual(D._react_act(c, teller, meta, self.now), 'revenge')         # he has a grudge against the same killer
            c.memory.event(teller.name, 'insult', self.now)
            c.memory.event(teller.name, 'insult', self.now)
            self.assertEqual(D._react_act(c, teller, meta, self.now), 'laugh')           # he dislikes the one who died
        with patch.object(PE, 'of', lambda b: angry):
            self.assertEqual(D._react_act(self.y.bots[2], teller, meta, self.now), 'revenge')

    def test_world_events_are_told_with_what_really_happened(self):
        self.lang('en')
        log = self.spy()
        b, foe = self.talkers()[0], self.talkers()[1]
        b.r = Low(1)                                                  # every chance of the event hook passes ...
        import bot.talk as TALK
        for name in ('event_line', 'witness'):

            def told(y, b, kind, now, real=getattr(TALK, name), **k):
                b.r = random.Random(7)                                # ... the line itself is typed normally
                try:
                    return real(y, b, kind, now, **k)
                finally:
                    b.r = Low(1)
            p = patch.object(TALK, name, told)
            p.start()
            self.addCleanup(p.stop)
        for o, act, check in ((dict(type='death', killer=foe.name, map='1-3'), 'tell_pvp_loss', dict(map='1-3')),
                              (dict(type='death', killer=foe.name, map=H_name(499)), 'tell_pvp_loss', dict(map='')),
                              (dict(type='i_killed', victim=foe.name), 'tell_pvp_win', {}),
                              (dict(type='death', killer=None, map='1-2'), 'tell_death', dict(map='1-2')),
                              (dict(type='quest_done', name='x'), 'tell_quest', {}),
                              (dict(type='mode_done', mod='Gauntlet of Plutus (Easy)', progress='5/5'), 'tell_mode',
                               dict(gate='Gauntlet of Plutus')),
                              (dict(type='witness', sub='spawn', name='-=[ Boss Kristallin ]=-'), 'witness_spawn',
                               dict(alien='boss kristallin'))):
            n = len(log)
            self.now += 1500
            self.y.now = self.now                                     # (no tick: the repeat rules read the manager's clock)
            self.y.event_chat(b, dict(o, t=self.now), self.now)
            got = [x for x in log[n:] if x[0] == b.name]
            self.assertTrue(got and got[0][1] == act, (o, log[n:]))
            for k, v in check.items():
                self.assertEqual(got[0][3].get(k), v, (o, got))
            if act in ('tell_pvp_loss', 'tell_pvp_win'):
                self.assertEqual(got[0][3]['name'], D.short_name(foe.name, PE.of(b)))
                self.assertEqual(got[0][2], 'company')

    def test_calendar_events_are_announced_when_they_start_and_end(self):
        import event_calendar as CAL
        self.lang('en')
        log = self.spy()
        key = sorted(CAL.EVENTS)[0]
        on, span = set(), [0.0, 0.0]
        t0 = self.now
        with patch.object(CAL, 'active', lambda now=None: set(on)), patch.object(CAL, 'forced', lambda k: False), \
                patch.object(CAL, 'period', lambda k, now=None: tuple(span) if span[0] <= now < span[1] + 3600 * 24 * 30 else None):
            self.y.calendar_chat(t0)                                  # the first look: the server just started, nothing to say
            on.add(key)
            span[:] = t0 - 3 * 86400, t0 + 86400                      # it has been on for days (a server restart): not news
            self.y.calendar_chat(t0 + 60)
            on.clear()
            self.y.calendar_chat(t0 + 120)
            self.assertFalse([x for x in log if x[1].startswith('tell_event')], log)
            on.add(key)
            span[:] = t0 + 150, t0 + 1800                             # a window that really opened a minute ago
            self.y.calendar_chat(t0 + 180)
            self.y.calendar_chat(t0 + 240)
            starts = [x for x in log if x[1] == 'tell_event_start']
            self.assertEqual(len(starts), 1, log)                      # one company in this roster: one line
            self.assertTrue(starts[0][3].get('event'))
            on.clear()
            self.y.calendar_chat(t0 + 1830)
            self.assertFalse([x for x in log if x[1] == 'tell_event_end'])     # a sessioned window: once in three hours
            on.add(key)
            span[:] = t0 + 4 * 3600, t0 + 5 * 3600
            self.y.calendar_chat(t0 + 4 * 3600 + 30)
            on.clear()
            self.y.calendar_chat(t0 + 5 * 3600 + 30)
            self.assertEqual(len([x for x in log if x[1] == 'tell_event_end']), 0, log)    # 4 h: the start was said at +4 h
            on.add(key)
            span[:] = t0 + 9 * 3600, t0 + 12 * 3600 + 60
            self.y.calendar_chat(t0 + 9 * 3600 + 30)
            on.clear()
            self.y.calendar_chat(t0 + 12 * 3600 + 90)
            self.assertEqual(len([x for x in log if x[1] == 'tell_event_end']), 1, log)

    def test_the_same_question_is_not_reopened_in_a_channel_soon(self):
        from bot.chat_engine import channel_path
        self.lang('en')
        log = self.spy()
        for b in self.y.bots:
            b.mood.d.update(fatigue=0.05, anger=0.0, boredom=0.1, morale=0.6)
            b.mood.t = self.now
        seen = {}
        with patch.dict(PR.P, spontaneous_per_min=60.0, quiet_after_human=0.0):
            for i in range(400):
                self.now += 10
                n = len(log)
                D.spontaneous(self.y, self.now)
                for x in log[n:]:
                    if x[4].get('kind') != 'opener':
                        continue
                    b = self.y.name_index[x[0].lower()]
                    for k in [x[1]] + ([x[4]['topic']] if x[4].get('question') and x[4].get('topic') else []):
                        key = (channel_path(b, x[2]), k)
                        if key in seen:
                            self.assertGreaterEqual(self.now - seen[key], PR.P['channel_topic_sec'], (key, log[-5:]))
                        seen[key] = self.now
        self.assertGreater(len([x for x in log if x[4].get('kind') == 'opener']), 20)


def H_name(m):
    import map_links as H
    return H.name(m)


if __name__ == '__main__':
    unittest.main()
