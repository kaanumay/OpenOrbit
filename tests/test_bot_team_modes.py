"""Event wave 2026-11-23, agent BK: the bot population takes part in the team modes and events (its own Team Deathmatch / Sector Control
matches by the player's rules, one place at a time, the history after a drafted match), open-map events draw fitting pilots, and the
event chat: match results, 'tdm anyone?', the tactics' team callouts (rate-limited, only on the player's map and side, 8 languages)."""
import random
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import test_bots as TB                                            # server path, calendar patch, fake chat / session
import event_calendar as CAL
import player_profile as PF
from bot import brain as B, modes as MD, chat_engine as CE, llm as LLM, catalog as K
from bot.talk import persona as PE, lexicon as LX
from bot.goals import pvp_match as PM


class Low(random.Random):
    """A bot's random source that always says yes to a chance."""

    def random(self):
        return 0.0


def level(b, lv):
    b.k['ep'] = next(e for e in (int(1.2 ** k) for k in range(300)) if PF.level_for(e) >= lv)
    b.k['level'] = PF.level_for(b.k['ep'])


class Base(unittest.TestCase):
    setUp0 = TB.Society.setUp

    def setUp(self):
        roster = TB.PS.generate_roster(7, 24, company_distribution=(1, 1, 1))
        with patch.object(TB.PS, 'generate_roster', lambda *a, **k: roster):
            self.setUp0()
        MD.LOBBY.clear()
        MD._pvp_t[0] = 0.0
        self.addCleanup(MD.LOBBY.clear)
        for b in self.y.bots:
            level(b, 10)
            b.k['personality']['traits'].update(aggression=0.9, rivalry=0.9, talkativeness=1.0, sociability=1.0)

    def force(self, *events):
        p = patch.object(CAL, 'FORCED', set(events))
        p.start()
        self.addCleanup(p.stop)
        B._event_maps['t'] = -1e9

    def side(self, company, n):
        return [b for b in self.y.bots if b.company == company][:n]

    def queue(self, bots, mode):
        ctx = B.Context(bots[0], self.y, self.now)
        prefer = None
        if mode == 'tdm':       # three TDM pairings run at once: by taste a pilot may queue for its company's other pairing
            sides = {b.company for b in bots}
            mid = next(m for m in MD._mids(mode) if sides <= set(MD._sides(mode, m)))
            prefer = (mode, MD.pvp_band(mode, bots[0].level)['map'], mid)
        for b in bots:
            b.target, b.goal_start, b.plan = B.GOALS['pvp_event'], self.now, {}
            key = MD.pvp_join(b, [mode], self.now, prefer=prefer)
            b.plan.update(lobby=key, until=self.now + 900)
        return key


class OwnMatches(Base):
    def test_a_tdm_queue_becomes_a_match_by_the_players_rules(self):
        self.force('team_deathmatch')
        a, b = self.side(1, 4), self.side(2, 4)
        key = self.queue(a + b, 'tdm')
        self.assertEqual(key[:2], ('tdm', 81))                   # level 10: TDM I (8-13)
        self.assertEqual(MD.LOBBY[key]['state'], 'wait')
        MD.pvp_tick(self.y, self.now)                            # ready: the fill wait starts
        MD.pvp_tick(self.y, self.now + 60)
        L = MD.LOBBY[key]
        self.assertEqual(L['state'], 'run')
        for x in a + b:                                          # on the mode map, busy: not hunting on a map, not drafted
            self.assertEqual(x.target.name, 'pvp_match')
            self.assertEqual(x.game_map, 81)
        import team_deathmatch as TDM
        with patch.object(TB.MGR, 'ACTIVE', self.y):
            taken = TDM.pick_bots(1, TDM.bracket(10), 10, self.now + 61, set())
        self.assertFalse({x.uid for x in a} & {x.uid for x in taken})
        stock0 = {x.uid: dict(x.k.get('stock') or {}) for x in a + b}
        self.y.now = L['end'] + 1
        for x in a + b:
            x.target.abstract(x, 5, self.y)
        ev = {x.uid: next(o for o in x.events if o['type'] == 'tdm_done') for x in a + b}
        kills = sum(o['kills'] for o in ev.values())
        self.assertEqual(kills, sum(o['deaths'] for o in ev.values()))
        self.assertTrue(all(o['deaths'] <= 3 for o in ev.values()))                       # 3 lives
        won = {x.company: ev[x.uid]['won'] for x in a + b}
        self.assertFalse(won[1] and won[2])                      # one side wins (a draw loses for both)
        for x in a + b:
            self.assertEqual(x.game_map, K.ev(x.company))         # home to X-1
            self.assertTrue(x.plan['finished'])
            got = {k: v - stock0[x.uid].get(k, 0) for k, v in (x.k.get('stock') or {}).items() if v != stock0[x.uid].get(k, 0)}
            self.assertTrue(got, 'TDM reward_for (ammo) by kills and deaths')
            MD.after_match(x, L['end'] + 2)
            self.assertEqual(x.k['matches'][-1]['mode'], 'tdm')
            self.assertEqual(x.k['matches'][-1]['k'], ev[x.uid]['kills'])
            mate = next(m for m in (a if x.company == 1 else b) if m is not x)
            self.assertGreater(x.memory.relation(mate.name, L['end'] + 2), 0)          # played together

    def test_sector_control_pays_the_pvp_kill_rule_and_the_winners_bonus(self):
        self.force('sector_control')
        teams = self.side(1, 5) + self.side(2, 5) + self.side(3, 2)
        for x in teams:
            x.k['gear']['ship'] = 'ship_goliath'                 # a Phoenix kill pays no honor (destroy_reward 100/0)
            x.loadout_changed()
        key = self.queue(teams, 'sc')
        MD.pvp_tick(self.y, self.now)
        MD.pvp_tick(self.y, self.now + 31)
        L = MD.LOBBY[key]
        self.assertEqual(L['state'], 'run')
        self.assertEqual(set(L['size']), {1, 2, 3})               # the third company's few pilots play too
        h0 = {x.uid: x.k['honor'] for x in teams}
        res = L['res']
        self.y.now = L['end'] + 1
        for x in teams:
            x.target.abstract(x, 5, self.y)
        for x in teams:
            o = next(o for o in x.events if o['type'] == 'sc_done')
            self.assertEqual(o['won'], res['winner'] == x.company)
            if o['kills']:
                self.assertGreater(x.k['honor'], h0[x.uid], 'each kill pays honor (player_combat.destroy_reward)')
            else:
                self.assertEqual(x.k['honor'], h0[x.uid])
        self.assertEqual(sum(res['kd'][x.uid][0] for x in teams), sum(res['kd'][x.uid][1] for x in teams))

    def test_the_queue_drops_pilots_drafted_or_gone_and_the_player_can_take_it(self):
        self.force('team_deathmatch')
        a, b = self.side(1, 2), self.side(2, 2)
        key = self.queue(a + b, 'tdm')
        a[0].target = B.GOALS['pvp_match']                       # drafted into the player's match meanwhile
        b[0].online = False
        MD.pvp_tick(self.y, self.now)
        self.assertEqual({c: len(v) for c, v in MD.LOBBY[key]['teams'].items()}, {1: 1, 2: 1})
        rows = MD.pvp_rows('tdm', 81, self.now)
        self.assertEqual(rows[key[2]], dict(state=0, queue={1: 1, 2: 1}))
        took = MD.pvp_take('tdm', 81, key[2])
        self.assertEqual({c: [x.uid for x in v] for c, v in took.items()}, {1: [a[1].uid], 2: [b[1].uid]})
        self.assertNotIn(key, MD.LOBBY)
        self.assertTrue(a[1].plan['finished'])

    def test_no_event_no_queue_and_maps_unchanged(self):
        b = self.y.bots[0]
        ctx = B.Context(b, self.y, self.now)
        self.assertFalse(B.GOALS['pvp_event'].eligible(b, ctx))
        self.assertTrue(all(B.event_pull(b, m, self.now) == 1.0 for m in K.MAPS))

    def test_recent_matches_lower_the_wish_to_queue_again(self):
        self.force('team_deathmatch')
        b = self.y.bots[0]
        ctx = B.Context(b, self.y, self.now)
        g = B.GOALS['pvp_event']
        p0 = g.points(b, ctx)
        b.k['matches'] = [dict(t=self.now - 600, mode='tdm', won=True, k=2, d=1)] * 2
        self.assertLess(g.points(b, ctx), p0 / 2.5)


class AfterDraft(Base):
    def test_a_drafted_match_goes_to_history_mood_and_relations(self):
        b = self.side(1, 1)[0]
        b._match_ctx = dict(drafted=True, mode='tdm', company=1, score={1: 31, 2: 20}, tickets=None, out=[], mates=['Mate1', 'Mate2'],
                            player='Nova', player_company=1)
        m0 = b.mood['morale']
        b.event('tdm_done', self.now, kills=4, deaths=1)          # the release event of team_deathmatch.release_bots (no result in it)
        MD.after_match(b, self.now)
        h = b.k['matches'][-1]
        self.assertEqual((h['mode'], h['won'], h['k'], h['d'], h['drafted']), ('tdm', True, 4, 1, True))
        self.assertGreater(b.mood['morale'], m0)
        self.assertGreater(b.memory.relation('Nova', self.now), 0)
        self.assertGreater(b.memory.relation('Mate1', self.now), 0)
        n = len(b.k['matches'])
        MD.after_match(b, self.now + 5)                           # once
        self.assertEqual(len(b.k['matches']), n)

    def test_sector_control_result_is_inferred_from_the_tickets(self):
        b = self.side(2, 1)[0]
        b._match_ctx = dict(drafted=True, mode='sc', company=2, score=None, tickets={1: 0.0, 2: 120.0, 3: 0.0}, out=[1], mates=[])
        b.event('sc_done', self.now, kills=0, deaths=2)
        MD.after_match(b, self.now)
        self.assertIs(b.k['matches'][-1]['won'], True)
        c = self.side(3, 1)[0]
        c._match_ctx = dict(drafted=True, mode='sc', company=3, score=None, tickets={1: 50.0, 2: 120.0, 3: 0.0}, out=[3], mates=[])
        c.event('sc_done', self.now, kills=1, deaths=3)
        MD.after_match(c, self.now)
        self.assertIs(c.k['matches'][-1]['won'], False)


class EventChat(Base):
    def spy(self):
        out = []
        real = TB.MGR.Manager.speak

        def speak(y, b, channel, text, recipient=None, now=None, immediate=False, priority=False):
            out.append((b, channel, text))
            return real(y, b, channel, text, recipient, now, immediate, priority)
        p = patch.object(TB.MGR.Manager, 'speak', speak)
        p.start()
        self.addCleanup(p.stop)
        return out

    def human(self, company, map_id):
        k = NS(name='Nova', profile=NS(d={'position': {'mapId': map_id}, 'pilot': {'factionId': company}}))
        p = patch.object(TB.MGR.Manager, 'online_humans', lambda y: [k])
        p.start()
        self.addCleanup(p.stop)

    def test_callouts_only_from_the_players_map_and_side_and_rate_limited(self):
        log = self.spy()
        self.human(1, 201)
        mine = self.side(1, 6)
        other = self.side(2, 3)
        for b in mine + other:
            b.k['map'] = 201
            b.body = object()
        off = self.side(1, 8)[6]                                  # its company, another map
        off.k['map'] = 3
        off.body = object()
        calls, real = [], CE.TALK.callout

        def callout(y, b, act, now, **slots):
            ok = real(y, b, act, now, **slots)
            if ok:
                calls.append((b, act, now))
            return ok
        p = patch.object(CE.TALK, 'callout', callout)
        p.start()
        self.addCleanup(p.stop)
        subs = list(CE.TEAM_ACTS)
        t = self.now
        for i in range(120):                                      # two minutes of a busy match: a team event every second
            b = (mine + other + [off])[i % 10]
            o = dict(type='team', t=t, sub=subs[i % len(subs)], point=1 + i % 4, who=mine[0].name)
            self.y.event_chat(b, o, t)
            t += 1
        self.assertTrue(calls)
        self.assertTrue(all(x[0] in mine for x in calls), [x[0].name for x in calls])
        self.assertTrue(all(x[1] == 'company' for x in log), log)
        self.assertLessEqual(len(calls), 2 * CE.TEAM_PER_MIN)
        self.assertTrue(all(b - a >= CE.TEAM_GAP_SEC for a, b in zip([x[2] for x in calls], [x[2] for x in calls][1:])))
        for m in mine:                                            # one pilot: at most one call a minute
            ts = [x[2] for x in calls if x[0] is m]
            self.assertTrue(all(b - a >= CE.TEAM_BOT_SEC for a, b in zip(ts, ts[1:])), ts)

    def test_every_callout_and_event_line_exists_in_all_8_languages(self):
        for lang in ('en', 'tr', 'de', 'es', 'fr', 'pl', 'pt', 'ru'):
            for act in list(CE.TEAM_ACTS.values()) + ['tell_match_win', 'tell_match_loss', 'pvp_lfg']:
                self.assertTrue(LX.act(lang, act), (lang, act))
        b = self.side(1, 1)[0]
        b.k['personality']['lang'] = 'tr'
        PE._cache.clear()
        from bot.talk import dialog as D
        out = D.compose(self.y, b, 'team_push', 'tr', dict(D.base_slots(self.y, b, 'tr'), point=2), brief=True)
        self.assertTrue(out and '2' in ' '.join(out), out)

    def test_the_same_callout_repeats_in_a_match(self):
        from bot.talk import dialog as D
        b = self.side(1, 1)[0]
        b.k['personality']['lang'] = 'en'
        PE._cache.clear()
        said = 0
        for i in range(12):
            self.y.now = self.now + i * 40
            said += bool(D.compose(self.y, b, 'team_retreat', 'en', D.base_slots(self.y, b, 'en'), brief=True))
        self.assertEqual(said, 12)                               # small talk would not repeat for 45 min; a call does

    def test_match_results_and_looking_for_a_team(self):
        log = self.spy()
        b, c = self.side(1, 2)
        for x in (b, c):
            x.k['personality']['lang'] = 'en'
            x.r = Low(1)
        PE._cache.clear()
        with patch('bot.playstyle.quiet', return_value=False):
            b.event('tdm_done', self.now, kills=5, deaths=1, won=True)
            self.y.event_chat(b, b.events[-1], self.now)
            self.assertTrue(any('tdm' in x[2].lower() for x in log if x[0] is b), log)
            log.clear()
            for x in (b, c):
                self.y.event_chat(x, dict(type='pvp_queue', t=self.now, mode='sc'), self.now)
        self.assertEqual(len([x for x in log if 'sc' in x[2].lower()]), 1, [x[2] for x in log])     # one 'sc anyone?' per company

    def test_the_language_model_reads_the_events_in_english(self):
        for sub in CE.TEAM_ACTS:
            s = LLM.event_text(dict(type='team', sub=sub, point=2, who='Kara'))
            self.assertTrue(s and s.isascii(), sub)
        self.assertEqual(LLM.event_text(dict(type='tdm_done', won=True, kills=3, deaths=1)), 'won a Team Deathmatch match (3 kills, 1 deaths)')


class Strife(Base):
    def test_bot_kills_on_galactic_strife_maps_move_their_reputation(self):
        import galactic_strife as GS
        from bot import abstract_sim as S, society as SO
        a, b = self.side(1, 1)[0], self.side(2, 1)[0]
        for x in (a, b):
            x.k['map'] = 13                                       # 4-1
        S.strife(a, b, self.now)                                  # no event: nothing
        self.assertEqual(GS.rep(SO.profile(a)), 500)
        self.force('galactic_strife')
        S.strife(a, b, self.now)
        self.assertGreater(GS.rep(SO.profile(a)), 500)
        self.assertLess(GS.rep(SO.profile(b)), 500)


class Crowd(Base):
    def test_open_map_events_draw_fitting_pilots_and_stop_with_the_event(self):
        b = self.y.bots[0]
        level(b, 14)
        b.k['personality']['traits'].update(aggression=0.9, rivalry=0.8)
        calm = self.y.bots[1]
        level(calm, 14)
        calm.k['personality']['traits'].update(aggression=0.1, rivalry=0.1)
        self.assertEqual(B.event_pull(b, 16, self.now), 1.0)
        self.force('spaceball')
        self.assertGreater(B.event_pull(b, 16, self.now), 1.6)    # 4-4: the ball
        self.assertLess(B.event_pull(calm, 16, self.now), 1.1)
        self.assertEqual(B.event_pull(b, 15, self.now), 1.0)
        self.force()
        self.assertEqual(B.event_pull(b, 16, self.now), 1.0)


if __name__ == '__main__':
    unittest.main()
