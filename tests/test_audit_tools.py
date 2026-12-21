"""Audit 2026-11-22 (T1, tools sweep): the cheap, permanent guard over tools/.

- every tool in T1's ownership compiles;
- every sibling import resolves: the module file exists and the imported names are defined in it (pve_modes.py imported a
  FrameDecoder that item_names.py never had; quests.py imported a quest_corrections module that does not exist);
- the shared libraries import (item_names.en_keys reads tools/rename/glossary.json, p5b_manual.json and server/migration_map.json);
- every input path a tool builds from the project root (os.path.join chains of ROOT / sys.argv[1] / __file__) exists: the 2026-11 rename
  pointed eight generators at English folder names (wiki/events, pve_modes, new_systems, particle, items_o6.json) that belgeler/wiki never
  had. Paths under a local-only input folder that is absent (belgeler/wiki, kaynak_cikti, the client folder, recordings) are skipped.
Finished one-shot tools (ARCHIVE: the rename migration, the forum quest comparison) only have to compile.
"""
import ast
import glob
import json
import os
import sys
import unittest

import local_only

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
NOT_OURS_DIRS = {'behavior_lab', 'chat_lab', 'perf', 'kaynak', 'unity', '__pycache__', 'corpus', 'batches', 'runs'}
NOT_OURS_FILES = {'bot_simulation.py', 'bot_movement_diag.py', 'bot_chat_trial.py', 'performance.py'}
ARCHIVE_DIRS = {'rename'}
ARCHIVE_FILES = {'dagit.py', 'gorev_bizde.py', 'gorev_bulgu.py', 'gorev_forum.py', 'gorev_gunluk.py', 'gorev_istek.py',
                 'gorev_karsilastir.py', 'gorev_rapor.py', 'gorev_wiki.py'}
OPTIONAL = ('belgeler', 'kaynak_cikti', 'DarkOrbit_Version1.1.121', os.path.join('server', 'recording'),
            os.path.join('server', 'data', 'protocols'))      # the client and the generated protocol versions are git-ignored
SEARCH = [TOOLS, os.path.join(TOOLS, 'il2cpp'), os.path.join(TOOLS, 'forum_tr'), os.path.join(TOOLS, 'wiki_tam'), os.path.join(ROOT, 'server'),
          os.path.join(ROOT, 'server', 'panel')]
THIRD_PARTY = {'capstone', 'numpy', 'UnityPy'}       # pip packages (README: tools/il2cpp); may be absent where the test runs
ROOT_ARG = ('<proje kökü>', '<proje_kökü>', '<project root>')


def tools():
    out = []
    for d, ds, fs in os.walk(TOOLS):
        ds[:] = sorted(x for x in ds if x not in NOT_OURS_DIRS)
        out += [os.path.join(d, f) for f in sorted(fs) if f.endswith('.py') and f not in NOT_OURS_FILES]
    return out


def archived(path):
    rel = os.path.relpath(path, TOOLS).split(os.sep)
    return rel[0] in ARCHIVE_DIRS or rel[-1] in ARCHIVE_FILES


def source(path):
    with open(path, encoding='utf8') as f:
        return f.read()


def parse(path):
    return ast.parse(source(path), path)


def top_names(path):
    t = parse(path)
    names = set()
    for n in t.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            names.add(n.name)
        elif isinstance(n, ast.Assign):
            names |= {x.id for tg in n.targets for x in ast.walk(tg) if isinstance(x, ast.Name)}
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            names |= {(a.asname or a.name).split('.')[0] for a in n.names}
    return names


def sibling(name, here):
    for d in [os.path.dirname(here)] + SEARCH:
        for p in (os.path.join(d, name + '.py'), os.path.join(d, name, '__init__.py')):
            if os.path.exists(p):
                return p
    return None


def walk_own(node):
    """ast.walk without entering nested functions and lambdas (they are resolved with their own locals)."""
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        todo += [c for c in ast.iter_child_nodes(n) if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]


class Paths:
    """Module-level path resolution: names bound to the project root (sys.argv[1] when the usage says so, __file__ dirname chains) and
    os.path.join chains / one-argument path lambdas over them."""

    def __init__(self, path):
        self.path, self.tree = path, parse(path)
        doc = ast.get_docstring(self.tree) or ''
        self.argv_root = any(k in doc for k in ROOT_ARG)
        self.env, self.lambdas = {}, {}
        for n in self.tree.body + [x for n in self.tree.body if isinstance(n, ast.If) for x in n.body]:
            if isinstance(n, ast.Assign) and len(n.targets) == 1:
                self.bind(n.targets[0], n.value)

    def bind(self, target, value):
        pairs = [(target, value)]
        if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
            pairs = list(zip(target.elts, value.elts))
        for t, v in pairs:
            if not isinstance(t, ast.Name):
                continue
            if isinstance(v, ast.Lambda) and v.args.args:
                self.lambdas[t.id] = v
                continue
            p = self.ev(v, self.env)
            if p is not None:
                self.env[t.id] = p

    def ev(self, node, env):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return env.get(node.id)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = self.ev(node.left, env), self.ev(node.right, env)
            return a + b if a is not None and b is not None else None
        if isinstance(node, ast.Subscript) and ast.unparse(node) == 'sys.argv[1]':
            return ROOT if self.argv_root else None
        if isinstance(node, ast.Call):
            fn = ast.unparse(node.func)
            if fn == 'os.path.join' and node.args:
                parts = [self.ev(a, env) for a in node.args]
                return os.path.join(*parts) if all(p is not None for p in parts) else None
            if fn in ('os.path.dirname', 'os.path.abspath', 'os.path.normpath') and node.args:
                if ast.unparse(node.args[0]) == '__file__':
                    return self.path if fn != 'os.path.dirname' else os.path.dirname(self.path)
                p = self.ev(node.args[0], env)
                return None if p is None else (os.path.dirname(p) if fn == 'os.path.dirname' else os.path.normpath(p))
        return None

    def inputs(self):
        """[(line, path)] for every resolvable join chain or path-lambda call that lands inside the project."""
        out = []
        for fn in [self.tree] + [n for n in ast.walk(self.tree) if isinstance(n, (ast.FunctionDef, ast.Lambda))]:
            local = set()
            if isinstance(fn, (ast.FunctionDef, ast.Lambda)):
                local = {a.arg for a in fn.args.args} | {x.id for x in ast.walk(fn) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
            body = fn.body if isinstance(fn.body, list) else [fn.body]
            for stmt in body:
                if fn is self.tree and isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue                                # resolved below, with its own locals
                for n in walk_own(stmt):
                    if not isinstance(n, ast.Call) or any(isinstance(x, ast.Name) and x.id in local for x in ast.walk(n)):
                        continue
                    name = ast.unparse(n.func)
                    p = None
                    if name == 'os.path.join':
                        p = self.ev(n, self.env)
                    elif name in self.lambdas and n.args and isinstance(n.args[0], ast.Constant):
                        lam = self.lambdas[name]
                        env = dict(self.env, **{lam.args.args[0].arg: n.args[0].value})
                        j = next((x for x in ast.walk(lam.body) if isinstance(x, ast.Call) and ast.unparse(x.func) == 'os.path.join'), None)
                        p = self.ev(j, env) if j is not None else None
                    if p and os.path.normpath(p).startswith(ROOT + os.sep):
                        out.append((n.lineno, os.path.normpath(p)))
        return sorted(set(out))


class ToolsCompile(unittest.TestCase):
    def test_every_tool_compiles(self):
        bad = []
        for p in tools():
            try:
                compile(source(p), p, 'exec')
            except SyntaxError as e:
                bad.append('%s: %s' % (os.path.relpath(p, ROOT), e))
        self.assertEqual(bad, [])


class ToolsImports(unittest.TestCase):
    def test_sibling_imports_resolve(self):
        bad = []
        for p in tools():
            if archived(p):
                continue
            for n in ast.walk(parse(p)):
                if isinstance(n, ast.ImportFrom) and n.module and not n.level:
                    mod = sibling(n.module.split('.')[0], p) if '.' not in n.module else None
                    if mod:
                        have = top_names(mod)
                        bad += ['%s:%d: %s has no %s' % (os.path.relpath(p, ROOT), n.lineno, n.module, a.name)
                                for a in n.names if a.name != '*' and a.name not in have]
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        top = a.name.split('.')[0]
                        if sibling(top, p) is None and top not in sys.stdlib_module_names and top not in THIRD_PARTY:
                            bad.append('%s:%d: no module %s' % (os.path.relpath(p, ROOT), n.lineno, a.name))
        self.assertEqual(bad, [])

    @local_only.needs('tools/item_names.py', 'tools/wiki_fixes.py', 'tools/forum_tr/gorev_duzeltme.py',
                      why='needs the local tools (item_names, wiki_fixes, forum_tr)')
    def test_libraries_import(self):
        sys.path[:0] = [TOOLS, os.path.join(TOOLS, 'il2cpp'), os.path.join(TOOLS, 'forum_tr')]
        try:
            import item_names, wiki_fixes, gorev_duzeltme, meta, pe, il2types  # noqa: F401
            self.assertEqual(item_names.en_keys({'seviye_tablosu': [{'isim': 'x', 'yapi': 1}]}),
                             {'level_table': [{'first_name': 'x', 'structure': 1}]})
            self.assertTrue(callable(gorev_duzeltme.uygula))
        finally:
            del sys.path[:3]


class ToolsInputPaths(unittest.TestCase):
    def test_unactivated_protocol_uses_the_bundled_version(self):
        # Generating a report creates protocols/ but only activation writes version.txt.
        import runpy, tempfile
        tool = runpy.run_path(os.path.join(TOOLS, 'il2cpp', 'protocol_update.py'))
        with tempfile.TemporaryDirectory() as folder:
            active = tool['active_version']
            active.__globals__['VERSION'] = os.path.join(folder, 'version.txt')
            self.assertEqual(active(), tool['DEFAULT_VERSION'])

    def test_every_named_input_exists(self):
        missing, skipped = [], set()
        for p in tools():
            if archived(p):
                continue
            for line, q in Paths(p).inputs():
                if glob.glob(q) if '*' in q else os.path.exists(q):
                    continue
                rel = os.path.relpath(q, ROOT)
                if rel == os.path.join('server', 'data', 'protocols', 'version.txt') and os.path.basename(p) == 'protocol_update.py':
                    continue  # optional activation marker, covered by the fallback test above
                parts = rel.split(os.sep)
                opt = next((o for o in OPTIONAL if rel == o or rel.startswith(o + os.sep)), None)
                base = os.path.join(*parts[:2]) if opt in ('belgeler', os.path.join('server', 'recording')) else opt
                if opt and not os.path.isdir(os.path.join(ROOT, base)):
                    skipped.add(base)                      # a local-only input folder is absent here
                    continue
                missing.append('%s:%d: %s' % (os.path.relpath(p, ROOT), line, rel))
        if skipped:
            print('T1: absent local-only input folders, their paths not checked: %s' % ', '.join(sorted(skipped)), file=sys.stderr)
        self.assertEqual(missing, [])


class GateQuestConditions(unittest.TestCase):
    """FINISH_GALAXY_GATES (type 80) names must be ones the server emits: galaxy_gates.py / event_gate.py send '<KEY>_GATE' (event gates:
    their gate_kind), arena/echoes VOYAGERS/TRINITY/EXPEDITION; quest_tracker strips '_GATE'. Quest 122106 matched 'ISTILA' (the old
    Turkish key), so "Complete Compromising Invasion Galaxy Gate" could never complete."""

    @classmethod
    def setUpClass(cls):
        data = os.path.join(ROOT, 'server', 'data')
        J = lambda f: json.load(open(os.path.join(data, f), encoding='utf8'))
        cls.emitted = {k.upper() for k in J('gates.json')['gates']} | {'VOYAGERS', 'TRINITY', 'EXPEDITION'}
        cls.emitted |= {(g.get('gate_kind') or k.upper() + '_GATE').replace('_GATE', '') for k, g in J('event_gates.json')['gates'].items()}
        cls.conds = []

        def walk(o, q):
            if isinstance(o, dict):
                if o.get('_') == 'QuestConditionModule' and o.get('type') == 80:
                    cls.conds.append((q, o))
                for v in o.values():
                    walk(v, q)
            elif isinstance(o, list):
                for v in o:
                    walk(v, q)
        for f in ('quests.json', 'quest_extras.json'):
            for q, d in J(f)['quests'].items():
                walk(d, q)

    def test_every_gate_name_is_emitted(self):
        import sys as _s
        _s.path.insert(0, os.path.join(ROOT, 'server'))
        import quest_tracker as QT
        bad = [(q, n) for q, c in self.conds for n in QT.counted(c['matches']) if n not in self.emitted]
        self.assertEqual(bad, [])

    def test_quest_122106_completes_on_the_invasion_gate(self):
        import sys as _s
        _s.path.insert(0, os.path.join(ROOT, 'server'))
        import quest_tracker as QT
        c = next(c for q, c in self.conds if q == '122106')
        self.assertEqual(QT.measure(c, 'gate', {'type': 'INVASION_GATE'}), 1)       # event_gate.py:354 for gates.invasion
        self.assertEqual(QT.measure(c, 'gate', {'type': 'ALPHA_GATE'}), 0)


class BlightedOwnership(unittest.TestCase):
    """The Quarantine Zone's Blighted Kristallon / Gygerthrall live in npc.json (types + X-7 spawns, 1975b733); pve_modes.py no longer
    writes them (pve_modes.json 'map_extra' had no reader)."""

    def test_npc_json_owns_the_blighted_aliens(self):
        J = lambda f: json.load(open(os.path.join(ROOT, 'server', 'data', f), encoding='utf8'))
        npc, pve = J('npc.json'), J('pve_modes.json')
        self.assertIn('pm_blighted_kristallon', npc['types'])
        self.assertIn('pm_blighted_gygerthrall', npc['types'])
        self.assertTrue(any(s['tip'] == 'pm_blighted_kristallon' for m in npc['maps'].values() for s in m.get('npc', [])))
        self.assertNotIn('map_extra', pve)
        if not local_only.missing('tools/pve_modes.py'):
            self.assertNotIn("out['map_extra']", source(os.path.join(TOOLS, 'pve_modes.py')))


class ZeroDrift(unittest.TestCase):
    """Every generator, run in tools/regen_all.py's canonical order inside a temporary copy, reproduces the committed server/data and
    Battle Pass XMLs (market_balance excluded there, with its reason). ~70 s and needs the client, UnityPy, capstone and the recordings:
    only with OO_T1_REGEN=1  (OO_T1_REGEN=1 python tests/run_tests.py -j 2 audit_T1.ZeroDrift)."""

    @local_only.needs('tools/regen_all.py', why='needs the local generators')
    def test_regenerating_everything_reproduces_the_data(self):
        if os.environ.get('OO_T1_REGEN') != '1':
            self.skipTest('full regeneration (~70 s): set OO_T1_REGEN=1 to run it')
        import subprocess
        need = [os.path.join(ROOT, 'DarkOrbit_Version1.1.119'), os.path.join(ROOT, 'belgeler', 'wiki'),
                os.path.join(ROOT, 'server', 'recording', 'kayitlar'), os.path.join(ROOT, 'server', 'recording', 'referans')]
        missing = [p for p in need if not os.path.isdir(p)]
        if subprocess.run([sys.executable, '-c', 'import UnityPy, capstone'], capture_output=True).returncode:      # user site (not -I)
            missing.append('UnityPy/capstone')
        if missing:
            self.skipTest('local-only inputs absent: %s' % ', '.join(missing))
        r = subprocess.run([sys.executable, os.path.join(TOOLS, 'regen_all.py')], cwd=ROOT, capture_output=True, text=True,
                           encoding='utf8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf8'))
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        self.assertIn('drift: none', r.stdout)


if __name__ == '__main__':
    unittest.main()
