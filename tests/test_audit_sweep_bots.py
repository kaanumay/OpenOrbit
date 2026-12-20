"""Audit 2026-11-22 (SW5, bots sweep: labs, lock hold, S9/S10 leftovers): regressions for the fixed findings."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

import local_only

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
import event_calendar as CAL_
CAL_.configure(['x', '--event=none'])
import world as world_module
from player_profile import Profile
from bot import personality as PS
from bot import manager as MGR
from bot import ship as BG
from bot.brain import GOALS

T0 = 1_800_000_000.0


def package(count=4, seed=3, **setting):
    return dict(name='t', mode='normal', progression='progressive', settings=dict(dict(catchup_hours=0, signup_sec=0), **setting),
                roster=PS.generate_roster(seed, count))


def quiet(*_):
    pass


def lab_run(*args, server=None):
    """The behavior lab in its own process (it patches modules globally) -> (exit code, output)."""
    env = dict(os.environ, PYTHONHASHSEED='0')
    env.pop('OO_LAB_SERVER', None)
    if server:
        env['OO_LAB_SERVER'] = server
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'behavior_lab' / 'lab.py')] + list(args), capture_output=True, text=True,
                       encoding='utf8', errors='replace', env=env, timeout=900)
    return r.returncode, r.stdout + r.stderr


@local_only.needs('tools/behavior_lab/lab.py', why='the behavior lab is not in the repository')
class LabHarness(unittest.TestCase):
    """The lab's stand-ins must match the code they replace, swallowed errors invalidate a run, and the same seed gives the same run."""

    def test_wrapper_with_a_missing_argument_fails_loudly(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'behavior_lab'))
        import harness as H

        def real(bot, target, y, now=None):
            pass

        def old_wrapper(bot, target, y):                 # the jump_to wrapper before the fix (bot code passes now)
            pass
        with self.assertRaises(RuntimeError):
            H.same_signature(real, old_wrapper, what='jump_to')
        H.same_signature(real, lambda bot, target, y, now=None: None)
        H.check_stubs()                                  # the fake chat server and session match the game's

    def test_same_seed_same_run_and_no_swallowed_errors(self):
        names = ['sw5t_%d_%d' % (os.getpid(), i) for i in range(2)]
        runs = ROOT / 'tools' / 'behavior_lab' / 'runs'
        try:
            for n in names:
                code, out = lab_run('run', '--name', n, '--bots', '12', '--hours', '2', '--progression', 'progressive,jumpstart',
                                    '--show', '0')
                self.assertEqual(code, 0, out[-3000:])
                self.assertNotIn('INVALID', out)
            a, b = ([json.load(open(runs / n / f, encoding='utf8'))['events'] for f in ('trace_progressive.json', 'trace_jumpstart.json')]
                    for n in names)
            self.assertTrue(a[0] and a[1])
            self.assertEqual(a, b)                           # deterministic: before, global random/set order/wall clock varied it
            s = json.load(open(runs / names[0] / 'score.json', encoding='utf8'))
            self.assertEqual(s['errors'], {})
            self.assertTrue(s['valid'])
        finally:
            import shutil
            for n in names:
                shutil.rmtree(runs / n, ignore_errors=True)

    def test_a_run_with_swallowed_bot_errors_is_invalid(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'behavior_lab'))
        import harness as H
        from bot import events as EV
        real = EV.battle_pass

        def broken(bot, dt):
            raise ValueError('lab test: broken step')
        EV.battle_pass = broken                          # bot_tick only (the jumpstart's fast-forward does not reach it)
        try:
            t = H.run(seed=2, bots=10, hours=1.0, progression='jumpstart', step=6.0, log=None, warmup=0.5)
        finally:
            EV.battle_pass = real
        self.assertGreater(t['meta']['errors'].get('bot_error', 0), 0)    # before: Manager.bot_error swallowed it, the score looked clean
        import lab as L
        tmp = tempfile.mkdtemp()
        L.RUNS = tmp
        os.makedirs(os.path.join(tmp, 'bad'))
        H.save(t, os.path.join(tmp, 'bad', 'trace_jumpstart.json'))
        res = L.cmd_judge(types.SimpleNamespace(name='bad', llm=False, show=0))
        self.assertFalse(res['valid'])


class TrSuffix(unittest.TestCase):
    """S10-14: Turkish case endings follow the last spoken word of the number (all numbers, table driven)."""

    def test_table(self):
        from bot.talk.knowledge import tr_suffix as t
        table = {   # word: (locative, dative, ablative)
            '1': ("1'de", "1'e", "1'den"), '2': ("2'de", "2'ye", "2'den"), '3': ("3'te", "3'e", "3'ten"), '4': ("4'te", "4'e", "4'ten"),
            '5': ("5'te", "5'e", "5'ten"), '6': ("6'da", "6'ya", "6'dan"), '7': ("7'de", "7'ye", "7'den"), '8': ("8'de", "8'e", "8'den"),
            '9': ("9'da", "9'a", "9'dan"), '10': ("10'da", "10'a", "10'dan"), '20': ("20'de", "20'ye", "20'den"),
            '30': ("30'da", "30'a", "30'dan"), '40': ("40'ta", "40'a", "40'tan"), '50': ("50'de", "50'ye", "50'den"),
            '60': ("60'ta", "60'a", "60'tan"), '70': ("70'te", "70'e", "70'ten"), '80': ("80'de", "80'e", "80'den"),
            '90': ("90'da", "90'a", "90'dan"), '100': ("100'de", "100'e", "100'den"), '1000': ("1000'de", "1000'e", "1000'den"),
            '2000000': ("2000000'da", "2000000'a", "2000000'dan"), '0': ("0'da", "0'a", "0'dan"),
            '2-3': ("2-3'te", "2-3'e", "2-3'ten"), '2-6': ("2-6'da", "2-6'ya", "2-6'dan"), '4-5': ("4-5'te", "4-5'e", "4-5'ten"),
            '2016': ("2016'da", "2016'ya", "2016'dan"), '2020': ("2020'de", "2020'ye", "2020'den"), '2040': ("2040'ta", "2040'a", "2040'tan"),
            '2008': ("2008'de", "2008'e", "2008'den"), '2010': ("2010'da", "2010'a", "2010'dan"), '2100': ("2100'de", "2100'e", "2100'den"),
        }
        for w, (loc, dat, abl) in table.items():
            self.assertEqual((t(w, 'loc', "'"), t(w, 'dat', "'"), t(w, 'abl', "'")), (loc, dat, abl), w)
        self.assertEqual(t('2-4', 'loc', ''), '2-4te')
        self.assertEqual(t('2-6', 'dat', ' '), "2-6'ya")               # a space separator becomes an apostrophe before the dative


class TalkHumanAsker(unittest.TestCase):
    def test_what_after_this_ship_from_a_human(self):
        """Found by the chat lab's error counter: "what next after this ship" from the player raised KeyError (y.name_index[asker]) and
        the whole chat tick's work was lost (the lab swallowed it before)."""
        from bot.talk import nlu, dialog as D
        y = MGR.Manager(package(4, seed=3), None, log=quiet, now=T0)
        m = nlu.read('what next after this ship')
        self.assertTrue(m.after and not m.ships)
        self.assertEqual(D.game_answer(y, y.bots[0], m, 'Nova', 'en')[0], 'ans_ship')


class AgentChatTools(unittest.TestCase):
    def setUp(self):
        self.y = MGR.Manager(package(2, seed=5), None, log=quiet, now=T0)
        self.b = self.y.bots[0]
        self.said = []
        self.y.speak = lambda b, ch, text, **kw: self.said.append((ch, text))

    def test_write_chat_to_a_missing_clan_or_group_is_an_error(self):
        """S10-16: 'ok' made the model think the clan/group had read it (the line only went into the history)."""
        from bot import agent_tools as TL
        self.b.k['clan'] = None
        for ch in ('clan', 'group'):
            r = TL.write_chat(self.y, self.b, ch, 'hello')
            self.assertFalse(r['ok'], ch)
        self.assertEqual(self.said, [])
        self.assertTrue(TL.write_chat(self.y, self.b, 'company', 'hello')['ok'])
        self.b.k['clan'] = 77
        self.assertTrue(TL.write_chat(self.y, self.b, 'clan', 'hi clan')['ok'])

    def test_mail_to_the_same_person_is_rate_limited(self):
        """S10-15: up to 4 mails per thinking step to the same person; now once per 10 min, only mails that went out count."""
        from bot import agent as AG
        sent = []
        real = AG.TL.call

        def call(y, b, tool, arg=None):
            sent.append(arg['name'])
            return {'ok': True, 'message': ''}
        AG.TL.call = call
        try:
            arg = {'name': 'Kaan', 'subject': 'hello there', 'text': 'want to group up later?'}
            self.y.now = T0
            self.assertTrue(AG.run(None, self.y, self.b, 'send_mail', arg).startswith('ok'))
            self.assertTrue(AG.run(None, self.y, self.b, 'send_mail', arg).startswith('failed'))
            self.assertTrue(AG.run(None, self.y, self.b, 'send_mail', dict(arg, name='Other')).startswith('ok'))
            self.y.now = T0 + 601
            self.assertTrue(AG.run(None, self.y, self.b, 'send_mail', arg).startswith('ok'))
        finally:
            AG.TL.call = real
        self.assertEqual(sent, ['Kaan', 'Other', 'Kaan'])


class TokenCounters(unittest.TestCase):
    def test_counts_from_many_threads_are_exact(self):
        """S10-17: += from the llm-N workers lost counts."""
        from bot import llm_provider as LP
        r = LP.Remote.__new__(LP.Remote)
        r.usage = {'request': 0, 'input': 0, 'cache': 0, 'output': 0}
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            ts = [threading.Thread(target=lambda: [r._count(1, 1, 1) for _ in range(20000)]) for _ in range(8)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        finally:
            sys.setswitchinterval(old)
        self.assertEqual(r.usage, {'request': 160000, 'input': 160000, 'cache': 160000, 'output': 160000})


@unittest.skipIf(os.name == 'nt', 'POSIX watcher (Windows uses the job object)')
class LlamaWatcher(unittest.TestCase):
    def test_child_dies_when_the_parent_is_killed(self):
        """S10-18: on Linux llama-server outlived a crashed game server."""
        from bot import llm_server as LS
        code = ('import subprocess, sys, time\n'
                'p = subprocess.Popen([sys.executable, "-I", "-c", sys.argv[1], str(__import__("os").getpid()), sys.executable, "-c",'
                ' "import time; time.sleep(60)"])\n'
                'print(p.pid, flush=True)\n'
                'time.sleep(60)\n')
        parent = subprocess.Popen([sys.executable, '-c', code, LS.WATCHER], stdout=subprocess.PIPE, text=True)
        watcher = int(parent.stdout.readline())
        time.sleep(1.0)
        import signal
        kids = subprocess.run(['ps', '-o', 'pid=', '--ppid', str(watcher)], capture_output=True, text=True).stdout.split()
        self.assertTrue(kids)
        parent.send_signal(signal.SIGKILL)
        parent.wait()
        deadline = time.time() + 8
        while time.time() < deadline:
            alive = [k for k in kids if subprocess.run(['kill', '-0', k], capture_output=True).returncode == 0]
            if not alive:
                break
            time.sleep(0.3)
        self.assertEqual(alive, [])


class ModerationRealInsults(unittest.TestCase):
    """S10-09/10 review: the exclusions must not let real insults or death wishes through (every language)."""

    def y(self):
        return types.SimpleNamespace(setting=lambda k, d=None: d)

    def test_real_insults_per_language(self):
        from bot import moderation as MOD
        for msg in ('you noob', 'what a loser', 'sen salak misin', 'aptal herif', 'du opfer', 'so ein lappen', 'eres un manco',
                    'menudo paquete', "t'es un boulet", 'quel naze', 'ty cienias', 'leszcz jeden', 'seu lixo', 'que bagre',
                    'ты нуб', 'лох', 'kys', 'go die', 'kendini öldür', 'ölsene', 'ölsen iyi olur', 'bring dich um', 'mátate', 'tue-toi',
                    'zabij się', 'se mata', 'сдохни'):
            self.assertEqual(MOD.violation(self.y(), 'Kaan', msg, 1000.0), 'insult', msg)

    def test_ordinary_chat_is_not_an_insult(self):
        from bot import moderation as MOD
        for msg in ('any bots here?', 'ez farm on 2-3', 'el server esta malo hoy', "c'est nul ce lag", 'lag ruim hoje', 'arkadaşım olsene',
                    'lider sen olsen iyi olur', 'olsene', 'gg wp', 'who wants to group on 4-4'):
            self.assertIsNone(MOD.violation(self.y(), 'Kaan', msg, 1000.0), msg)


class ProfileSync(unittest.TestCase):
    def setUp(self):
        import clan as KL
        import community as TP
        from bot import society
        self.S = society
        self.y = MGR.Manager(package(6, seed=8), None, log=quiet, now=T0)
        self.old = (KL.FILE, TP.BOTS)
        KL.FILE = None
        society.register(self.y)
        society._PEOPLE['t'] = 0
        self.addCleanup(lambda: (setattr(KL, 'FILE', self.old[0]), setattr(TP, 'BOTS', self.old[1])))

    def test_update_does_not_drop_an_earn_that_lands_in_between(self):
        """update() also runs outside the bot lock (community.all_ from the group/contacts threads): it rewrote credits from a value read
        before a concurrent earn, which was lost."""
        b = self.y.bots[0]
        p = self.S.profile(b)
        b.k['credits'] = 1000
        self.S.update(b)
        pl = p.d['pilot']

        class Racing(dict):
            def get(s, key, default=None):
                if key == 'credits' and not s.__dict__.get('done'):
                    s.__dict__['done'] = True
                    b.k['credits'] += 500                    # the bots thread's earn, between the read and the write
                return dict.get(s, key, default)
        p.d['pilot'] = Racing(pl)
        self.S.update(b)
        self.assertEqual(b.k['credits'], 1500)
        self.assertEqual(p.d['pilot']['credits'], 1500)

    def test_profile_money_still_reaches_the_bot(self):
        b = self.y.bots[1]
        p = self.S.profile(b)
        b.k['credits'] = 5000
        self.S.update(b)
        p.d['pilot']['credits'] -= 1200                       # the game took an application fee from the profile
        self.S.update(b)
        self.assertEqual(b.k['credits'], 3800)

    def test_offline_profiles_are_not_rebuilt_every_two_seconds(self):
        from bot import society
        off = next(b for b in self.y.bots if not b.online)
        on = next(b for b in self.y.bots if b is not off)
        if not on.online:
            self.y.entry(on, T0, silent=True)
        society.people(self.y)
        calls = []
        real = society.update
        society.update = lambda bot: (calls.append(bot.name), real(bot))
        try:
            society._PEOPLE['t'] = 0
            d = society.people(self.y)
        finally:
            society.update = real
        self.assertIn(on.name, calls)
        self.assertNotIn(off.name, calls)
        self.assertIs(d[off.uid].profile, off.profile)
        self.assertIsNone(d[off.uid].session)


class WorldNeverWaitsForTheBotLock(unittest.TestCase):
    """Kill bookkeeping from the world thread (bot_die, was_killed, npc_reward, portal jump) queued when the bot lock is busy."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.p.d['pilot'].update(factionId=1, userName='Nova')
        self.sent = []
        self.y = MGR.Manager(package(3, seed=21), None, log=quiet)
        MGR.ACTIVE = self.y
        self.addCleanup(setattr, MGR, 'ACTIVE', None)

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

    def hold(self):
        held, release = threading.Event(), threading.Event()

        def long_tick():
            with self.y.lock:
                held.set()
                release.wait(10)
        threading.Thread(target=long_tick, daemon=True).start()
        held.wait(5)
        return release

    def test_bot_death_during_a_long_tick_is_queued_and_the_bot_does_not_respawn(self):
        w = self.world(3)
        b = self.y.bots[0]
        n = self.embody(w, b, 10300, 6000)
        self.assertIsNotNone(n)
        release = self.hold()
        a = time.time()
        with w.lock:
            BG.bot_die(w, n)
        self.assertLess(time.time() - a, 0.5)                    # before: waited for the whole bot tick (up to a second)
        self.assertTrue(self.y.deferred)
        self.assertEqual(b.k['stats'].get('death', 0), 0)
        release.set()
        time.sleep(0.05)
        w._bot_t = 0
        BG.tick(w, time.time())                                  # the queued death comes first: no ship for a dead bot
        self.assertEqual(b.k['stats'].get('death', 0), 1)
        self.assertGreater(b.dead_until, time.time())
        self.assertIsNone(b.body)
        self.assertFalse(self.y.deferred)

    def test_manager_tick_runs_the_queue_first_and_skips_the_queued_bot(self):
        b = self.y.bots[1]
        self.y.entry(b, T0, silent=True)
        done = []
        b._deferred = True
        self.y.deferred.append((b, lambda: done.append(1)))
        self.y.tick(T0 + 1)
        self.assertEqual(done, [1])
        self.assertNotIn('_deferred', b.__dict__)

    def test_portal_jump_after_a_route_change_does_not_jump(self):
        """S9-15: the world thread popped b.en_route outside the lock; a new route of the bot's own meanwhile was cut short."""
        w = self.world(1)
        b = self.y.bots[0]
        b.k['company'] = 1
        n = self.embody(w, b, 10300, 6000)
        g = BG.H.gates(1, 1)[0]
        b.en_route = [g['target']]
        n.mover = world_module.Mover(g['x'], g['y'])
        n.spawn, n.takeoff, n.portal_time = 0, 0, time.time() - 1
        release = self.hold()
        with w.lock:
            BG.portala(w, n, time.time())
        self.assertTrue(self.y.deferred)
        b.en_route = [999]                                       # the bot's own new decision while the jump waited
        release.set()
        time.sleep(0.05)
        self.y.run_deferred()
        self.assertEqual(b.game_map, 1)
        self.assertEqual(b.en_route, [999])

    def test_goal_cleared_by_the_bots_thread_mid_think_is_no_error(self):
        """S9-15: think read b.target twice; set to None in between it raised AttributeError (a lost thought, logged)."""
        w = self.world(3)
        b = self.y.bots[0]
        n = self.embody(w, b, 10300, 6000)

        class Goal:
            name = 'grinding'

            def concrete(self, bot, g, w, now):
                return True
        goal, reads, cls = Goal(), [], type(b)

        class Racy(cls):                                     # the manager thread sets target = None right after the first read
            @property
            def target(self):
                reads.append(1)
                return goal if len(reads) == 1 else None

            @target.setter
            def target(self, v):
                pass
        b.__class__ = Racy
        try:
            b.en_route = None
            n.next_think = 0
            with w.lock:
                BG.think(w, n, time.time())                  # before: AttributeError ('NoneType' object has no attribute 'name')
        finally:
            b.__class__ = cls
        self.assertEqual(len(reads), 1)


class ModeRunSurvivesRestart(unittest.TestCase):
    def test_interrupted_run_is_settled_on_load(self):
        """S9-16: the ticket/CPU was spent at the start, the reward lost when the server closed mid-run."""
        from bot import modes as MD
        from bot.goals import mode_run as MR
        tmp = tempfile.mkdtemp()
        state = os.path.join(tmp, 'state.json')
        pk = package(2, seed=4)
        y = MGR.Manager(pk, state, log=quiet, now=T0)
        b = y.bots[0]
        m = MD.modes()[0]
        b.k['level'] = 12
        b._mode_candidate = m
        y.now = T0
        b.target, b.goal_start = GOALS['mod'], T0
        m.cost = lambda bot: True
        from bot import brain as BR
        GOALS['mod'].start(b, BR.Context(b, y, T0))
        GOALS['mod'].abstract(b, 5, y)                  # at its X-1 (the entry, issue 79): the run starts and is paid
        self.assertIn('mode_run', b.k)
        ep0 = b.k['ep']
        runs0 = b.k['stats'].get('mode_run', 0)
        y.save(T0 + 60)
        y2 = MGR.Manager(pk, state, log=quiet, now=T0 + 3600)
        b2 = y2.bots[0]
        self.assertNotIn('mode_run', b2.k)
        self.assertEqual(b2.k['stats'].get('mode_run', 0), runs0 + 1)
        self.assertGreaterEqual(b2.k['ep'], ep0)
        y2.save(T0 + 3700)
        y3 = MGR.Manager(pk, state, log=quiet, now=T0 + 7200)       # settled once
        self.assertEqual(y3.bots[0].k['stats'].get('mode_run', 0), runs0 + 1)


class PvpRewardOneRule(unittest.TestCase):
    def test_abstract_concrete_and_player_kill_pay_by_the_players_rule(self):
        """S9-17: abstract bot-bot kills paid victim level // 2, a bot killing the player a flat 1x; the player's rule is ship points with
        the pushing reduction (player_combat.on_kill)."""
        from bot import abstract_sim as S
        from bot import catalog as K
        import ranks as RT
        y = MGR.Manager(package(2, seed=6), None, log=quiet, now=T0)
        a, v = y.bots
        v.k['gear']['ship'] = 'ship_goliath'
        v.k['level'] = 16
        import player_combat as PC
        self.assertEqual(PC.destroy_reward('ship_goliath'), [51200, 512])          # the wikis' destroy rewards
        self.assertEqual(PC.destroy_reward('ship_v-adept'), [12800, 128])
        self.assertEqual(PC.destroy_reward('ship_defcom'), [800, 8])
        self.assertEqual(PC.destroy_reward('ship_no_such'), [100, 0])              # unknown: class 1 (Phoenix)
        got = [S.kill_reward(a, v.uid, 'ship_goliath', T0 + i) for i in range(8)]
        self.assertEqual(got[0], (51200, 512))
        self.assertEqual(got[4], got[0])                                # 5 a day at full value
        self.assertEqual(got[5], (int(51200 * 0.85), int(512 * 0.85)))
        self.assertEqual(S.kill_reward(a, v.uid, 'ship_goliath', T0 + 86400 * 2)[0], 51200)   # a new day
        hon = a.k['honor']
        S.pvp_reward(a, v, y, T0 + 86400 * 3)
        self.assertEqual(a.k['honor'] - hon, int(512 * y.speed(a)))


# ------------------------------------------------------------------------------------------------ round 2 (cross-domain patches)
class Round2Clan(unittest.TestCase):
    def setUp(self):
        import clan as KL
        self.KL = KL
        self.old = (KL.FILE, dict(KL.CLANS))
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(self.restore)

    def restore(self):
        KL = self.KL
        KL._PENDING[0] = False
        KL.FILE = self.old[0]
        KL.CLANS.clear()
        KL.CLANS.update(self.old[1])

    def test_bot_profile_shares_the_main_record_a_player_gets_a_copy(self):
        from bot import society
        KL = self.KL
        y = MGR.Manager(package(2, seed=9), None, log=quiet, now=T0)
        bp = society.BotProfile(y.bots[0])
        hp = Profile(path=os.path.join(self.tmp, 'h.json'))
        k = {'id': 4242, 'tag': 'SHR', 'name': 'Shared', 'members': {}, 'leader': ''}
        KL._copy(k, bp)
        KL._copy(k, hp)
        self.assertIs(bp.d['clan'], k)                                    # before: a deep copy per bot member per change
        self.assertIsNot(hp.d['clan'], k)
        self.assertEqual(hp.d['clan'], k)
        self.assertEqual((bp.d['pilot']['clanId'], bp.d['pilot']['clanTag']), (4242, 'SHR'))

    def test_name_log_leaves_a_shared_record_to_apply_clans(self):
        import name_log as NL
        from bot import society
        y = MGR.Manager(package(2, seed=9), None, log=quiet, now=T0)
        bp = society.BotProfile(y.bots[0])
        k = {'id': 4243, 'tag': 'SH2', 'name': 'S2', 'members': {'a': {'uid': 1}, 'b': {'uid': 2}}, 'leader': 'a'}
        bp.d['clan'] = k
        ev = [{'n': 1, 't': 0, 'type': 'name', 'old': 'c', 'new': 'a'}, {'n': 2, 't': 0, 'type': 'name', 'old': 'a', 'new': 'b'}]
        real = NL.read
        NL.read = lambda: ev
        try:
            NL.apply_profile(bp)                                         # replaying a suffix on the main record could overwrite b
        finally:
            NL.read = real
        self.assertEqual(set(k['members']), {'a', 'b'})

    def test_players_names_and_members(self):
        KL = self.KL
        KL.CLANS[4244] = {'id': 4244, 'members': {'x': {'name': 'X', 'level': 3}, 'z': {'name': 'Z', 'level': 4}}}
        self.assertEqual(set(KL.players(names=('x',))), {'x'})
        self.assertIn('z', KL.players())

    def test_writes_are_deferred_flushed_and_atomic(self):
        KL = self.KL
        KL.FILE = os.path.join(self.tmp, 'clans.json')
        KL.CLANS[4245] = {'id': 4245, 'tag': 'DEF', 'name': 'Deferred', 'members': {}}
        t = time.perf_counter()
        for _ in range(50):
            KL.save()
        self.assertLess(time.perf_counter() - t, 0.05)                    # no file I/O under the caller's (bot) lock
        self.assertFalse(os.path.exists(KL.FILE))
        KL.flush()
        with open(KL.FILE, encoding='utf8') as f:
            self.assertIn('4245', json.load(f)['clans'])
        KL.CLANS[4246] = {'id': 4246, 'tag': 'LAT', 'name': 'Later', 'members': {}}
        KL.save()
        deadline = time.time() + KL.SAVE_SEC + 2
        while time.time() < deadline:
            with open(KL.FILE, encoding='utf8') as f:
                if '4246' in json.load(f)['clans']:
                    break
            time.sleep(0.2)
        else:
            self.fail('the writer thread did not write within SAVE_SEC')
        self.assertFalse(os.path.exists(KL.FILE + '.tmp'))

    def test_bot_close_flushes_waiting_clan_changes(self):
        KL = self.KL
        KL.FILE = os.path.join(self.tmp, 'clans2.json')
        KL.CLANS[4247] = {'id': 4247, 'tag': 'CLO', 'name': 'Close', 'members': {}}
        KL.save()
        old, MGR.ACTIVE = MGR.ACTIVE, None
        try:
            MGR.close()
        finally:
            MGR.ACTIVE = old
        with open(KL.FILE, encoding='utf8') as f:
            self.assertIn('4247', json.load(f)['clans'])


class Round2NameLog(unittest.TestCase):
    def test_bisect_equals_the_scan(self):
        import name_log as NL
        import random as R
        r = R.Random(4)
        real = NL.read
        try:
            for trial in range(30):
                ns = sorted(r.sample(range(1, 400), r.randint(0, 60)))     # pruned logs keep rising n with gaps
                ev = [{'n': n, 't': 0, 'type': 'delete', 'name': 'b%d' % n} for n in ns]
                NL.read = lambda ev=ev: ev
                for q in [0, None, -5, 1, 399, 400] + [r.randint(0, 420) for _ in range(10)]:
                    self.assertEqual(NL.events_since(q), [x for x in ev if x['n'] > int(q or 0)], (ns, q))
        finally:
            NL.read = real


class Round2CommunityFind(unittest.TestCase):
    def test_find_matches_the_directory_and_follows_a_rebuild(self):
        import community as TP
        import game
        from bot import society
        y = MGR.Manager(package(6, seed=12), None, log=quiet, now=T0)
        old = (TP.BOTS, game.PROFILE, game.CURRENT, TP.GAME)
        p = Profile(path=os.path.join(tempfile.mkdtemp(), 'host.json'))
        p.d['pilot'].update(userName='HostPlayer')
        TP.GAME, game.PROFILE, game.CURRENT = game, p, None
        society.register(y)
        society._PEOPLE['t'] = 0
        try:
            allp = TP.all_()
            for k in allp.values():
                self.assertIs(TP.find(uid=k.uid).profile, k.profile)
                self.assertIs(TP.find(name=k.name.upper()).profile, k.profile)
            self.assertIsNone(TP.find(name='nobody here'))
            b = y.bots[0]
            old_name = b.name
            b.k['name'] = 'RenamedBot'
            y.name_index['renamedbot'] = b
            society.update(b)
            society._PEOPLE['t'] = 0                                   # what apply_name_log does
            self.assertEqual(TP.find(name='renamedbot').uid, b.uid)
            self.assertIsNone(TP.find(name=old_name))
        finally:
            TP.BOTS, game.PROFILE, game.CURRENT, TP.GAME = old


class Round2NluLazy(unittest.TestCase):
    def test_cues_compile_on_first_use_once_from_many_threads(self):
        """A1-P03: 704 regexes compiled at import (every game start, with or without a bot pack)."""
        code = ('import sys; sys.path.insert(0, %r)\n'
                'import threading\n'
                'from bot.talk import nlu\n'
                'assert nlu.CUES is None\n'
                'got = []\n'
                'ts = [threading.Thread(target=lambda: got.append(nlu.cues())) for _ in range(8)]\n'
                '[t.start() for t in ts]; [t.join() for t in ts]\n'
                'assert all(g is got[0] for g in got) and got[0]\n'
                'assert "greet" in nlu.read("selam naber").acts\n'
                'print("ok")\n') % str(ROOT / 'server')
        env = dict(os.environ, OO_SAVE_DIR=tempfile.mkdtemp(), OO_LOG_DIR=tempfile.mkdtemp())
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=120)
        self.assertIn('ok', r.stdout, r.stderr[-2000:])


class Round2SilentExcept(WorldNeverWaitsForTheBotLock):
    def test_alien_death_mechanics_failing_on_a_bot_kill_is_logged(self):
        """A1-Q02: `except Exception: pass` hid on_kill failing on a bot's kill."""
        logs = []
        self.p.d['position'].update(mapId=3, x=10000, y=6000)
        w = world_module.World(self.p, self.sent.extend, logs.append, 3)
        w.hero = world_module.Mover(10000, 6000)
        b = self.y.bots[0]
        n = self.embody(w, b, 10300, 6000)
        m = world_module.NPC(91002, '84', 10350, 6000)
        w.npcs[m.id] = m

        def boom(*a):
            raise RuntimeError('on_kill broke')
        w.alien.on_kill = boom
        with w.lock:
            BG.kill_npc(w, m, n, time.time())
        self.assertTrue(any('on_kill broke' in str(x) and 'bot kill on_kill' in str(x) for x in logs), logs)
        self.assertNotIn(m.id, w.npcs)                                   # the kill itself went through


class Round2EndWarWithABotClan(unittest.TestCase):
    def test_bot_leader_answers_a_players_end_war_request(self):
        """SW3 made "End war" a request the other clan must accept (forum FAQ 127471): a bot clan's leader answers it in its social
        rounds (society.diplomacy, type 0) and the war ends when it accepts."""
        import clan as KL
        import community as TP
        import game
        from bot import society
        old = (dict(KL.CLANS), KL.FILE, TP.BOTS, game.PROFILE, game.CURRENT, TP.GAME)
        KL.CLANS.clear()
        KL.FILE = None
        try:
            y = MGR.Manager(package(3, seed=14), None, log=quiet, now=T0)
            b = y.bots[0]
            b.k.update(level=20, credits=10 ** 8)
            b.k['personality']['traits']['aggression'] = 0.1               # a calm leader: peace is likely, not certain
            p = Profile(path=os.path.join(tempfile.mkdtemp(), 'pl.json'))
            p.d['pilot'].update(userName='EndWarPlayer', level=25, credits=10 ** 9, factionId=(b.company % 3) + 1)
            TP.GAME, game.PROFILE, game.CURRENT = game, p, None
            society.register(y)
            society._PEOPLE['t'] = 0
            bp = society.profile(b)
            bk = KL.Clan(bp, quiet)
            rb = dict(bk.handle('FoundClanRequest', dict(clanTag='BOT', clanDescription='', clanName='Bot Clan')))['FoundClanCommand']
            pk = KL.Clan(p, quiet)
            rp = dict(pk.handle('FoundClanRequest', dict(clanTag='PLY', clanDescription='', clanName='Player Clan')))['FoundClanCommand']
            self.assertTrue(rb['success'] and rp['success'], (rb, rp))
            cb, cp = rb['clanId'], rp['clanId']
            KL.CLANS[cp]['treasury'] = 10 ** 7
            pk.handle('ClanNewDiplomacyRequest', dict(diploClanID=cb, diploForm=3, desc=''))
            self.assertEqual(KL.clan_relation(cp, cb), 3)
            did = KL.CLANS[cp]['diplomacy'][0]['id']
            pk.handle('ClanDeleteDiploRequest', dict(diploId=did))           # the player asks to end the war
            k = KL.CLANS[cb]
            self.assertTrue(any(r['type'] == 0 and r['to'] == cb for r in k['diplomacy_requests']))
            now, rounds = T0, 0
            while any(r['type'] == 0 and r['to'] == cb for r in k['diplomacy_requests']) and rounds < 40:
                rounds += 1
                now += 45                                                 # one social round of the leader (20-70 s x 1.5 - sociability)
                society.diplomacy(y, b, k, bk, now)
            self.assertLess(rounds, 40)                                   # answered within ~half an hour of rounds
            ended = KL.clan_relation(cp, cb) == 0
            self.assertTrue(ended or not any(r['type'] == 0 for r in KL.CLANS[cp]['diplomacy_requests']))
        finally:
            KL.CLANS.clear()
            KL.CLANS.update(old[0])
            KL.FILE, TP.BOTS, game.PROFILE, game.CURRENT, TP.GAME = old[1:]


class Round2ModeBotsDoNotBlock(WorldNeverWaitsForTheBotLock):
    def test_draft_and_release_queue_behind_a_long_tick(self):
        import team_deathmatch as TDM
        b = self.y.bots[0]
        release = self.hold()
        a = time.time()
        got = TDM.pick_bots(b.company, {'min_level': 0, 'max_level': 99}, b.level, time.time(), set())
        TDM.draft_bots([b], 81, time.time(), 600)
        TDM.release_bots(None, [(b, {})], 81, 'tdm_done')
        self.assertLess(time.time() - a, 0.5)                            # before: each waited for the whole bot tick
        self.assertIn(b, got)
        self.assertEqual(len(self.y.deferred), 2)
        release.set()
        time.sleep(0.05)
        self.y.run_deferred()                                            # in order: drafted, then released home
        self.assertEqual(b.game_map, BG.K.ev(b.company))
        self.assertIsNone(b.target)


if __name__ == '__main__':
    unittest.main()
