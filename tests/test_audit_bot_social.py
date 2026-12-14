"""Audit 2026-11-22 S10 (bots' social layer: chat, LLM, society, clans): regression tests for the fixes."""
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
os.environ.setdefault('OO_LOG_DIR', tempfile.mkdtemp())

import clan as KL                                   # noqa: E402
import cbs as CB                                    # noqa: E402
from bot import clan_stations as CBA                # noqa: E402
from bot import clan_management as CMG              # noqa: E402
from bot import society as SOC                      # noqa: E402


def _y():
    return types.SimpleNamespace(log=lambda *a: None, bots=[], permission=lambda *_: False)


class DeadClanStations(unittest.TestCase):
    """A station of a clan that no longer exists falls at once: at start (stale save), when a bot leader dissolves its clan, and with
    no bot clan taking its own turn (society.tick)."""

    def setUp(self):
        self.h = types.SimpleNamespace(lock=threading.Lock(), d={'cbs': {'shared': True, 'pending': {'@klan:7': {'1': {}}, '@klan:8': {}},
                                                                          'asteroids': {}}})
        self.ast = self.h.d['cbs']['asteroids']
        self.ast.update({'3': {'owner': 'bot', 'clan': 7, 'state': 'built', 'slots': {}},
                         '4': {'owner': 'bot', 'clan': 8, 'state': 'built', 'slots': {}},
                         '5': {'state': 'vacant', 'slots': {}, 'race': {'7': {'modules': []}, '8': {'modules': []}}}})
        self.demolished = []
        self.patches = [mock.patch.object(CB, 'shared', lambda: self.h),
                        mock.patch.object(CB, 'bot_demolish', lambda aid, **kw: self.demolished.append(aid)),
                        mock.patch.dict(KL.CLANS, {8: {'id': 8}}, clear=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def test_sweep_on_first_tick_removes_stale_station_race_and_pending(self):
        y = _y()
        CBA.sweep(y, 1000.0)
        self.assertEqual(self.demolished, [3])                   # clan 8 still exists
        self.assertNotIn('7', self.ast['5']['race'])
        self.assertIn('8', self.ast['5']['race'])
        self.assertNotIn('@klan:7', self.h.d['cbs']['pending'])
        CBA.sweep(y, 1010.0)                                     # throttled
        self.assertEqual(self.demolished, [3])

    def test_society_tick_sweeps_without_any_bot_clan(self):
        y = _y()
        SOC.tick(y, 1000.0)
        self.assertEqual(self.demolished, [3])

    def test_dissolving_bot_clan_sweeps_at_once(self):
        y = _y()
        y._cbs_sweep = 1e12                                      # a throttled sweep must not delay it
        k = {'id': 8, 'name': 'X', 'leader': 'lead', 'members': {'lead': {'joined': '2020-01-01 00:00:00'}}}
        b = types.SimpleNamespace(r=types.SimpleNamespace(random=lambda: 0.0), k={'clan': 8}, event=lambda *a, **kw: None)
        kl = types.SimpleNamespace(handle=lambda *a: (KL.CLANS.pop(8), [('DeleteClanCommand', {'success': True})])[1])
        with mock.patch.object(SOC, 'update', lambda b: None):
            self.assertTrue(CMG.distribute(y, b, k, kl, time.time()))
        self.assertEqual(sorted(self.demolished), [3, 4])


class _Proc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


def _brain(server, **kw):
    from bot import llm as L
    br = L.Brain.__new__(L.Brain)
    y = types.SimpleNamespace(lock=threading.RLock(), setting=lambda k, d=None: d, now=time.time(), log=lambda *a: None)
    br.__dict__.update(y=y, log=lambda *a: None, slot=1, server=server, ready=True, queue=[], counter=iter(range(10 ** 6)),
                       condition=threading.Condition(), running=True, stats={'request': 0, 'error': 0, 'duration': 0.0, 'dropped': 0},
                       request_times=[], usage_trace=[], muted=[], conversations={},
                       player_server=None, local=threading.local())       # (PR #47: Brain.__init__ sets them)
    br.__dict__.update(kw)
    return br


class LlmLifecycle(unittest.TestCase):
    def test_stop_during_startup_stops_the_started_server(self):
        stopped = []

        class S:
            port, name = 1, 'x'

            def launch(self):
                br.running = False                     # Brain.stop() came while llama-server was starting
                return self

            def stop(self):
                stopped.append(1)
        br = _brain(S(), ready=False)
        br._open()
        self.assertEqual(stopped, [1])
        self.assertFalse(br.ready)

    def test_dead_llama_server_falls_back_to_templates(self):
        from bot import llm_server as LS
        srv = LS.Server.__new__(LS.Server)
        srv.proc = _Proc(code=1)                      # llama-server exited after it was ready
        backup = []
        br = _brain(srv)

        def fail(job):
            raise OSError('connection refused')
        br.queue.append((0, 0, {'t': time.time(), 'fn': fail, 'backup': lambda: backup.append(1)}))
        t = threading.Thread(target=br._worker, daemon=True)
        t.start()
        for _ in range(100):
            if backup:
                break
            time.sleep(0.02)
        br.running = False
        t.join(3)
        self.assertEqual(backup, [1])
        self.assertFalse(br.ready)                     # chat_engine / society use the templates again

    def test_no_job_is_queued_during_a_rate_limit_wait(self):
        br = _brain(types.SimpleNamespace(wait=time.time() + 20))
        self.assertFalse(br.add(0, {'t': time.time(), 'fn': lambda j: None}))
        self.assertEqual(br.queue, [])

    def test_mail_job_has_a_template_backup(self):
        from bot import society
        br = _brain(types.SimpleNamespace(wait=0))
        y = types.SimpleNamespace(setting=lambda k, d=None: d, now=time.time())
        self.assertTrue(br.mailer(y, 'bot', {'sender': 'Kaan'}, None))
        job = br.queue[0][2]
        with mock.patch.object(society, 'template_reply', lambda *a: calls.append(a)):
            calls = []
            job['backup']()
        self.assertEqual(len(calls), 1)

    def test_local_reply_that_is_not_an_object_is_a_value_error(self):
        from bot import llm_server as LS
        srv = LS.Server.__new__(LS.Server)
        srv.port, srv.usage = 1, {'request': 0, 'input': 0, 'cache': 0, 'output': 0}

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"choices": [{"message": {"content": "[1, 2]"}}]}'
        with mock.patch.object(LS, 'urlopen', lambda *a, **kw: R()):
            with self.assertRaises(ValueError):
                srv.ask('s', 'u', schema={'type': 'object'})

    @unittest.skipUnless(sys.platform == 'win32', 'Windows job object')
    def test_llama_server_dies_with_the_game_server(self):
        import subprocess
        code = ('import subprocess, sys, time; sys.path.insert(0, %r); from bot import llm_server as LS; '
                'c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]); LS._bind_to_parent(c); '
                'print(c.pid, flush=True); time.sleep(60)') % str(ROOT / 'server')
        env = dict(os.environ)
        parent = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True, env=env)
        try:
            pid = int(parent.stdout.readline())
        finally:
            parent.kill()                                # a forced stop: no Brain.stop, no finally
            parent.wait(10)
        gone = False
        for _ in range(50):
            r = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/NH'], capture_output=True, text=True)
            if str(pid) not in r.stdout:
                gone = True
                break
            time.sleep(0.1)
        if not gone:
            subprocess.run(['taskkill', '/PID', str(pid), '/F'], capture_output=True)
        self.assertTrue(gone)


class ModerationFalsePositives(unittest.TestCase):
    def test_ordinary_words_are_not_insults(self):
        from bot import moderation as MOD
        for msg in ('any bots here?', 'ez farm on 2-3', 'el server esta malo hoy', 'c\'est nul ce lag', 'lag ruim hoje',
                    'arkadaşım olsene', 'lider sen olsen iyi olur'):
            y = types.SimpleNamespace(setting=lambda k, d=None: d)
            self.assertIsNone(MOD.violation(y, 'Kaan', msg, 1000.0), msg)

    def test_real_insults_still_count(self):
        from bot import moderation as MOD
        from bot import llm as L
        for msg in ('you noob', 'salak misin', 'kys'):
            y = types.SimpleNamespace(setting=lambda k, d=None: d)
            self.assertEqual(MOD.violation(y, 'Kaan', msg, 1000.0), 'insult', msg)
        self.assertTrue(L.harmful('kendini öldür'))
        self.assertFalse(L.harmful('benim arkadaşım olsene'))


class LanguageParity(unittest.TestCase):
    def test_template_fields_are_the_same_in_every_language(self):
        """A field a language uses must be one the English line (and so every call site) gives: otherwise the line is silently
        dropped (speech.template catches the KeyError)."""
        import string
        from bot import speech as SPC
        F = string.Formatter()
        fields = lambda lines: {f for x in lines for _, f, _, _ in F.parse(x) if f}
        for state, by_lang in SPC.TEMPLATES.items():
            en = fields(by_lang['en'])
            for code, lines in by_lang.items():
                self.assertTrue(lines, (state, code))
                self.assertLessEqual(fields(lines), en, (state, code))


class TalkMetaBounded(unittest.TestCase):
    def test_meta_of_unsent_lines_does_not_grow_forever(self):
        from bot.talk import dialog as D
        y = types.SimpleNamespace(speak=lambda *a, **kw: None)     # every line dropped (muted, channel limit ...)
        b = types.SimpleNamespace(uid=1, name='Bot', k={'personality': {'lang': 'en', 'style': {}, 'traits': {}}}, r=__import__('random').Random(1))
        for i in range(800):
            D.deliver(y, b, 'company', ['line %d' % i], 0.0, 1.0, meta={'kind': 'opener'})
        self.assertLessEqual(len(D.state(y).meta), 500)


if __name__ == '__main__':
    unittest.main()
