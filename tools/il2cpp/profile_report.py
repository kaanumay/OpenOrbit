"""Reads the client plugin's sampling profiler output (BepInEx/openorbit/profile.log, plugin/FrameWatch.cs) and names the GameAssembly frames.

Each sample is a stack "GA+rva < GA+rva < ...": the first address is where the main thread was, the next ones are return addresses. GA
addresses become method names (the method whose code starts at or before the address, from the client's metadata: symbols.py); UnityPlayer
(UP+rva) and other addresses stay as they are.

Usage (from the project root; the client folder in OO_CLIENT, as for symbols.py):
  python tools/il2cpp/profile_report.py <profile.log>                  every section: the slow frames and the periodic reports
  python tools/il2cpp/profile_report.py <profile.log> --last=3         only the last 3 sections
  python tools/il2cpp/profile_report.py <profile.log> --summary        all sections added up: the methods by own and total samples
"""
import bisect, collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from symbols import Symbols                                       # noqa: E402

S = Symbols()
STARTS = sorted(S.addr2name)
FRAME = re.compile(r'GA\+([0-9a-f]+)')
RAW = re.compile(r'0x([0-9a-f]+)')
MODULES = []                      # (base, end, name) from the "# module" lines: the other addresses as module+offset


def name(token):
    m = FRAME.fullmatch(token)
    if not m:
        r = RAW.fullmatch(token)
        if r:
            a = int(r.group(1), 16)
            for base, end, mod in MODULES:
                if base <= a < end:
                    return '%s+%x' % (mod, a - base)
        return token
    va = S.pe.base + int(m.group(1), 16)
    i = bisect.bisect_right(STARTS, va) - 1
    return S.addr2name[STARTS[i]] if i >= 0 else token


def sections(path):
    head, rows = None, []
    with open(path, encoding='utf8', errors='replace') as fh:
        for line in fh:
            line = line.rstrip('\n')
            if line.startswith('# module '):
                mod, base, size = line[len('# module '):].rsplit(' ', 2)
                MODULES.append((int(base, 16), int(base, 16) + int(size, 16), mod))
            elif line.startswith('## '):
                if head:
                    yield head, rows
                head, rows = line[3:], []
            elif head and line and line[0].isdigit():
                count, _, stack = line.partition('  ')
                rows.append((int(count), stack.split(' < ')))
    if head:
        yield head, rows


def collapse(stack):
    """Neighbouring frames of the same method (recursion, the address resolution of a long method) count once."""
    out = []
    for f in map(name, stack):
        if not out or out[-1] != f:
            out.append(f)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    flags = dict(a[2:].partition('=')[::2] for a in sys.argv[1:] if a.startswith('--'))
    found = list(sections(args[0]))
    if 'last' in flags:
        found = found[-int(flags['last']):]
    if 'summary' in flags:
        own, total, n = collections.Counter(), collections.Counter(), 0
        for _, rows in found:
            for count, stack in rows:
                frames = collapse(stack)
                n += count
                own[frames[0]] += count
                for f in set(frames):
                    total[f] += count
        print('%d samples in %d sections\n\nown time:' % (n, len(found)))
        for f, c in own.most_common(40):
            print('%6.2f%%  %s' % (100.0 * c / n, f))
        print('\ntotal time (with callees):')
        for f, c in total.most_common(60):
            print('%6.2f%%  %s' % (100.0 * c / n, f))
        return
    for head, rows in found:
        print('## ' + head)
        n = sum(c for c, _ in rows) or 1
        for count, stack in rows[:int(flags.get('top', 15))]:
            print('%5d %5.1f%%  %s' % (count, 100.0 * count / n, ' < '.join(collapse(stack)[:10])))
        print()


if __name__ == '__main__':
    main()
