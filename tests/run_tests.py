"""OpenOrbit's test runner: runs both suites in parallel, the longest job first.

Suites:
  server/test/test_*.py  script tests (each file in its own process: python -I <file>, from its folder)
  tests/test_*.py        unittest tests (each TestCase class is one job: python -m unittest <module>.<class>; a class that took
                         longer than SPLIT_SEC last time is split into one job per test method, so no long class is left at the end)

Usage (from the repository root):
  python tests/run_tests.py                    everything (parallel jobs = half the cores, at least 2)
  python tests/run_tests.py gate bot_          jobs whose name contains 'gate' or 'bot_'
  python tests/run_tests.py --failed           only the jobs that failed last time
  python tests/run_tests.py --max-count=10     skip the jobs that took longer than 10 s last time (a quick round)
  python tests/run_tests.py -j 4 -v --entries  4 jobs at once, print every job / only list the jobs
  --timeout=600                                seconds per job

Every job gets its own temporary save and log folder (OO_SAVE_DIR, OO_LOG_DIR): the real server/save is never written.
Some tests need files that only the maintainer's machine has (research notes, recordings of the official server, local tools); they
are skipped where those files are missing (a script test prints "SKIP: <reason>" and exits 0, see server/test/local_only.py; a unittest
test uses tests/local_only.py). Durations and failures are kept in tests/.durations.json (for the order and --failed). The tail of a
failed job's output is printed at once; the exit code is 1 if any job failed.
"""
import argparse, ast, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'server', 'test')
UNIT = os.path.join(ROOT, 'tests')
DURATIONS = os.path.join(UNIT, '.durations.json')
SPLIT_SEC = 30
UNIT_RAN = re.compile(r'^Ran (\d+) tests?', re.M)
UNIT_SKIPPED = re.compile(r'^OK \(skipped=(\d+)\)', re.M)


def jobs(durations={}):
    """[(name, command, folder)]: one job per script file, one per unittest class (per test method if the class took long)."""
    out = []
    for f in sorted(os.listdir(SCRIPTS)):
        if f.startswith('test_') and f.endswith('.py'):
            out.append(('server/test/' + f[:-3], [sys.executable, '-I', f], SCRIPTS))
    for f in sorted(os.listdir(UNIT)):
        if f.startswith('test_') and f.endswith('.py'):
            tree = ast.parse(open(os.path.join(UNIT, f), encoding='utf8').read())
            for n in tree.body:     # only classes with test methods of their own (imported base classes must not run twice)
                methods = [m.name for m in n.body if isinstance(m, ast.FunctionDef) and m.name.startswith('test')] \
                    if isinstance(n, ast.ClassDef) else []
                if methods:
                    klass = '%s.%s' % (f[:-3], n.name)
                    split = durations.get('tests/' + klass, 0) > SPLIT_SEC
                    for target in ['%s.%s' % (klass, m) for m in methods] if split else [klass]:
                        out.append(('tests/' + target, [sys.executable, '-m', 'unittest', '-v', target], UNIT))
    return out


def skip_reason(code, output):
    """The reason if the job passed without testing anything (local-only files or an optional setup missing), else None."""
    if code != 0:
        return None
    m = re.search(r'^SKIP: (.+)$', output, re.M)
    if m:
        return m.group(1).strip()
    ran, skipped = UNIT_RAN.search(output), UNIT_SKIPPED.search(output)
    if ran and skipped and int(ran.group(1)) == int(skipped.group(1)):
        reasons = re.findall(r"skipped '([^']+)'", output)
        return reasons[0] if reasons else 'every test skipped'
    return None


def run(job, timeout):
    name, command, folder = job
    t = time.time()
    with tempfile.TemporaryDirectory(prefix='oo_test_', ignore_cleanup_errors=True) as temporary:
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONWARNINGS='ignore',
                   OO_SAVE_DIR=os.path.join(temporary, 'save'), OO_LOG_DIR=os.path.join(temporary, 'logs'))
        try:
            r = subprocess.run(command, cwd=folder, capture_output=True, timeout=timeout, env=env,
                               creationflags=getattr(subprocess, 'IDLE_PRIORITY_CLASS', 0))   # the PC stays usable
            code, output = r.returncode, (r.stdout + r.stderr).decode('utf8', 'replace')
        except subprocess.TimeoutExpired as e:
            code, output = 'timeout', ((e.stdout or b'') + (e.stderr or b'')).decode('utf8', 'replace')
    return name, code, time.time() - t, output


def main():
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('filters', nargs='*', help='a part of the job name (any one matches)')
    ap.add_argument('-j', type=int, default=max(2, (os.cpu_count() or 4) // 2), help='parallel jobs (default: half the cores)')
    ap.add_argument('--failed', action='store_true', help='only the jobs that failed last time')
    ap.add_argument('--max-count', type=float, help='skip the jobs that took longer than this many seconds last time')
    ap.add_argument('--timeout', type=float, default=600, help='seconds per job (default 600)')
    ap.add_argument('--entries', action='store_true', help='list the jobs without running them')
    ap.add_argument('-v', action='store_true', help='print every finished job')
    a = ap.parse_args()

    try:
        saved = json.load(open(DURATIONS, encoding='utf8'))
    except (OSError, ValueError):
        saved = {}
    durations, failed = saved.get('durations', {}), set(saved.get('failed', []))
    selected = [j for j in jobs(durations) if not a.filters or any(s in j[0] for s in a.filters)]
    if a.failed:
        selected = [j for j in selected if j[0] in failed]
    left_out = [j for j in selected if a.max_count is not None and durations.get(j[0], 0) > a.max_count]
    selected = [j for j in selected if j not in left_out]
    selected.sort(key=lambda j: -durations.get(j[0], 1e9))          # unknown first, then the longest: no long job left at the end
    if a.entries:
        for j in selected:
            print('%7.1f s  %s' % (durations.get(j[0], float('nan')), j[0]))
        print('%d jobs' % len(selected) + (', %d left out' % len(left_out) if left_out else ''))
        return 0
    if not selected:
        print('no job selected')
        return 0

    print('%d jobs, %d in parallel%s' % (len(selected), a.j, ', %d long jobs left out (--max-count)' % len(left_out) if left_out else ''))
    t0, results = time.time(), []
    with ThreadPoolExecutor(a.j) as ex:
        for f in as_completed([ex.submit(run, j, a.timeout) for j in selected]):
            name, code, secs, output = f.result()
            skip = skip_reason(code, output)
            results.append((name, code, secs, skip))
            if code != 0:
                print('\n✗ %s (%s, %.1f s)\n%s' % (name, code, secs, '\n'.join('    ' + s for s in output.strip().splitlines()[-30:])))
            elif a.v:
                print('%s %5.1f s  %s%s' % ('-' if skip else '✓', secs, name, '  (skipped: %s)' % skip if skip else ''))

    for name, code, secs, skip in results:
        durations[name] = round(secs, 2)
        (failed.add if code != 0 else failed.discard)(name)
    for name in {x.rsplit('.', 1)[0] for x in durations if x.startswith('tests/') and x.count('.') == 2}:   # a split class: the sum
        durations[name] = round(sum(v for k, v in durations.items() if k.startswith(name + '.')), 2)        # of its methods (stays split)
    names = {j[0] for j in jobs()} | {j[0] for j in jobs({k: 1e9 for k in durations})}     # deleted tests leave no record
    with open(DURATIONS, 'w', encoding='utf8') as fh:
        json.dump({'durations': {k: v for k, v in sorted(durations.items()) if k in names}, 'failed': sorted(failed & names)},
                  fh, ensure_ascii=False, indent=1)

    broken = sorted(name for name, code, secs, skip in results if code != 0)
    skipped = sorted((name, skip) for name, code, secs, skip in results if skip)
    print('\nlongest: ' + ', '.join('%s %.0f s' % (name.split('/')[-1], secs) for name, code, secs, skip in sorted(results, key=lambda x: -x[2])[:5]))
    print('%s: %d/%d jobs passed%s, %.0f s (total job time %.0f s)' % (
        'FAILED' if broken else 'OK', len(results) - len(broken) - len(skipped), len(results),
        ', %d skipped' % len(skipped) if skipped else '', time.time() - t0, sum(x[2] for x in results)))
    for name in broken:
        print('  ✗ ' + name)
    if skipped and a.v:
        for name, why in skipped:
            print('  - %s: %s' % (name, why))
    return 1 if broken else 0


if __name__ == '__main__':
    sys.exit(main())
