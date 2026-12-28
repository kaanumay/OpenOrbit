"""Questions about the client's code, answered in few lines (docs/reverse-engineering/static-analysis.md).

Usage (from anywhere; the client folder in OO_CLIENT, as for symbols.py; not with -I, capstone is a user package):
  python tools/il2cpp/query.py find <text>             classes and methods whose name contains the text (--max=N, default 60)
  python tools/il2cpp/query.py type <Class>            base class, fields with offsets, constants and enum values, method signatures
  python tools/il2cpp/query.py outline <Class.Method>  only the named calls, strings and types of a method, in order: read this first
  python tools/il2cpp/query.py asm <Class.Method>      the whole disassembly (--from=<address> --max=N)
  python tools/il2cpp/query.py callers <Class.Method>  direct calls, and methods that take its address for a delegate
  python tools/il2cpp/query.py uses <Class>            methods that use a class (create it, cast to it, read its static fields)
  python tools/il2cpp/query.py string <text>           methods that use a string literal containing the text
  python tools/il2cpp/query.py at <address>            the method at an address (VA, or RVA as in "GA+<rva>") and those merged with it

Several questions in one run: separate them with "+", e.g. query.py find Auction + type UIAuction. A class may be written without its
namespace. Nested classes: Outer.<>c__DisplayClass1_0 (symbols.py leaves out the outer class, so its names of closures are not unique).
"merged: N" means that the linker gave N methods the same code: a patch on one hits all of them.
"""
import bisect, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from il2types import S, describe, type_name                          # noqa: E402
from meta import read_compressed_int, read_compressed_uint           # noqa: E402

pe, m = S.pe, S.m
STARTS = sorted(S.addr2name)
BY_TYPE = {t['byval']: i for i, t in enumerate(m.types)}             # 'declaring' is an index of the type table, not of the classes
CODE = [(pe.base + s['va'], pe.b[s['roff']:s['roff'] + s['rsize']]) for s in pe.sections if s['name'] in ('.text', 'il2cpp')]
DATA = [(pe.base + s['va'], pe.b[s['roff']:s['roff'] + s['rsize']]) for s in pe.sections if s['name'] == '.data']
_cls = {}


def cls(ti):
    """Full name of a class, with its outer classes."""
    if ti not in _cls:
        t = m.types[ti]
        outer = BY_TYPE.get(t['declaring'])
        _cls[ti] = (cls(outer) + '.' if outer is not None else t['ns'] + '.' if t['ns'] else '') + t['name']
    return _cls[ti]


def method(mi):
    return cls(m.methods[mi]['type']) + '.' + m.methods[mi]['name']


AT = {}                                                              # address -> methods
for _mi, _a in S.method_addr.items():
    if _a:
        AT.setdefault(_a, []).append(_mi)


def label(va):
    """Name of the method at an address, with the number of merged ones."""
    ms = AT.get(va)
    if ms and len(ms) > 1 and pe.b[pe.va2off(va)] in (0xC2, 0xC3):   # only a ret
        return 'an empty method (merged: %d)' % len(ms)
    return '' if not ms else method(ms[0]) + (' (merged: %d)' % len(ms) if len(ms) > 1 else '')


def owner(va):
    i = bisect.bisect_right(STARTS, va) - 1
    return STARTS[i] if i >= 0 else None


def types(q):
    """Classes by full name, or by name without the namespace."""
    full = [i for i in range(len(m.types)) if cls(i) == q]
    return full or [i for i in range(len(m.types)) if cls(i).endswith('.' + q)]


def methods(q):
    """Methods (every overload) of Class.Method; the constructor is Class..ctor."""
    c, _, name = q.replace('$$', '.').rpartition('.')
    if c.endswith('.'):                                              # Class..ctor
        c, name = c[:-1], '.' + name
    return [mi for ti in types(c) for mi in m.type_methods(ti) if m.methods[mi]['name'] == name]


def signature(mi):
    x = m.methods[mi]
    ps = m.params[x['pstart']:x['pstart'] + x['pcount']]
    a = S.method_addr.get(mi, 0)
    n = len(AT.get(a, ()))
    return '%08x %s%s %s(%s)%s' % (a, 'static ' if x['flags'] & 0x10 else '', type_name(x['ret']).split('.')[-1], x['name'],
                                   ', '.join('%s %s' % (type_name(p['typeIndex']).split('.')[-1], p['name']) for p in ps),
                                   '  merged: %d' % n if n > 1 else '')


def constant(fi):
    """Value of a constant or an enum member (None: the field has none)."""
    if fi not in m.field_defaults:
        return None
    ti, di = m.field_defaults[fi]
    if di < 0:
        return None
    o, t = m.h['fieldAndParameterDefaultValueData'][0] + di, type_name(ti)
    if t == 'int':
        return read_compressed_int(m.b, o)[0]
    if t == 'uint':
        return read_compressed_uint(m.b, o)[0]
    if t == 'string':
        n, k = read_compressed_int(m.b, o)
        return m.b[o + k:o + k + n].decode('utf8', 'replace') if n >= 0 else None
    fmt = {'bool': '?', 'byte': 'B', 'sbyte': 'b', 'short': 'h', 'ushort': 'H', 'char': 'H', 'long': 'q', 'ulong': 'Q', 'float': 'f',
           'double': 'd'}.get(t)
    return struct.unpack_from('<' + fmt, m.b, o)[0] if fmt else None


def insns(va, limit=20000):
    """The whole method: up to the next known one."""
    import capstone
    i = bisect.bisect_right(STARTS, va)
    end = STARTS[i] if i < len(STARTS) else va + 0x4000
    o = pe.va2off(va)
    for n, x in enumerate(capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(pe.b[o:o + end - va], va)):
        if n >= limit or x.mnemonic == 'int3':                       # int3: the filling after the last instruction
            break
        yield x


def usage(p):
    """What a global of the code stands for: 'string', 'type', 'method' or 'field' and its name (None: something else)."""
    o = pe.va2off(p)
    if o is None or p % 4 or not any(b <= p < b + len(d) for b, d in DATA):
        return None                                                  # (constants are in .rdata: an odd number there is no token)
    v = struct.unpack_from('<I', pe.b, o)[0]
    kind, idx = v >> 29, (v & 0x1FFFFFFE) >> 1
    if not v & 1:
        return None
    if kind == 5:
        if not hasattr(S, '_lits'):
            S._lits = m.string_literals()
        return ('string', repr(S._lits[idx][:160])) if idx < len(S._lits) else None
    if kind in (1, 2):
        try:
            return 'type', type_name(idx)
        except (IndexError, TypeError, struct.error):
            return None
    if kind == 3:
        return ('method', method(idx)) if idx < len(m.methods) else None
    if kind == 6:
        return 'method', method_ref(idx)
    return None


def method_ref(idx):
    """A generic method or a method of a generic class: Il2CppMethodSpec {method, class arguments, method arguments}."""
    from il2types import MR
    if idx >= MR['methodSpecsCount']:
        return '?'
    mi, ci, gi = struct.unpack_from('<iii', pe.b, pe.va2off(MR['methodSpecs']) + 12 * idx)
    return method(mi) + ''.join('<%s>' % inst(i) for i in (ci, gi) if i >= 0)


def inst(i):
    from il2types import MR, _ptr_type_name
    p = struct.unpack_from('<I', pe.b, pe.va2off(MR['genericInsts']) + 4 * i)[0]
    n, argv = struct.unpack_from('<II', pe.b, pe.va2off(p))
    return ', '.join(_ptr_type_name(a, 1) for a in struct.unpack_from('<%dI' % n, pe.b, pe.va2off(argv)))


def note(x):
    """Name of what an instruction calls or loads: (kind, text) or None."""
    if x.mnemonic in ('call', 'jmp') and x.op_str.startswith('0x'):
        n = label(int(x.op_str, 16))
        return (x.mnemonic, n) if n else None
    g = re.search(r'(?:dword ptr )?\[(0x[0-9a-f]+)\]', x.op_str)
    if g:
        va = int(g.group(1), 16)
        if x.mnemonic.endswith(('ss', 'sd')) and pe.va2off(va) is not None:
            f, n = ('<d', 8) if x.mnemonic.endswith('sd') else ('<f', 4)
            return 'number', '%g' % struct.unpack_from(f, pe.b, pe.va2off(va))[0]
        return usage(va) if x.op_str.count('dword ptr') else None
    return None


ENUMS = {t['byval']: i for i, t in enumerate(m.types) if t['parent'] >= 0 and type_name(t['parent']) == 'System.Enum'}


def enum_of(x):
    """The enum whose class an instruction pushes (the first step of boxing one of its values), or None."""
    g = re.fullmatch(r'dword ptr \[(0x[0-9a-f]+)\]', x.op_str) if x.mnemonic == 'push' else None
    o = pe.va2off(int(g.group(1), 16)) if g else None
    if o is None:
        return None
    v = struct.unpack_from('<I', pe.b, o)[0]
    return ENUMS.get((v & 0x1FFFFFFE) >> 1) if v & 1 and v >> 29 in (1, 2) else None


def enum_value(ti, v):
    size = {'byte': 1, 'sbyte': 1, 'short': 2, 'ushort': 2}.get(next(tn for n, tn, _ in describe(ti) if n == 'value__'), 4)
    names = [m.fields[f]['name'] for f in m.type_fields(ti) if constant(f) is not None and (constant(f) ^ v) & ((1 << 8 * size) - 1) == 0]
    return '%s.%s' % (m.types[ti]['name'], names[0] if names else v)


def notes(va):
    """(address, (kind, text)) of what each instruction calls or loads; a boxed enum constant (the name of an event) as 'enum'."""
    regs, slots, slot, box = {}, {}, None, None
    for x in insns(va):
        n = note(x)
        if n:
            yield x.address, n
        dst, _, src = x.op_str.partition(', ')
        place = re.fullmatch(r'(?:dword|word|byte) ptr \[((?:ebp|esp) [-+] \w+)\]', dst)
        value = int(src, 0) if re.fullmatch(r'-?(0x[0-9a-f]+|\d+)', src) else regs.get(src)
        if x.mnemonic == 'mov' and place:
            slots[place.group(1)] = value
        elif x.mnemonic == 'mov':
            regs[dst] = value
        elif x.mnemonic == 'xor' and dst == src:
            regs[dst] = 0
        elif x.mnemonic == 'lea':
            slot = src.strip('[]')
            regs.pop(dst, None)
        elif x.mnemonic not in ('push', 'cmp', 'test', 'call'):
            regs.pop(dst, None)
        if enum_of(x) is not None:
            box = enum_of(x), slot
        elif x.mnemonic == 'call':
            if box and slots.get(box[1]) is not None:
                yield x.address, ('enum', enum_value(box[0], slots[box[1]]))
            box = None
            for k in ('eax', 'ecx', 'edx'):
                regs.pop(k, None)


def outline(va):
    last = None
    for a, n in notes(va):
        if n != last:
            yield a, n
            last = n


def code_refs(va):
    """Addresses of the code that contain this absolute address."""
    pat = struct.pack('<I', va)
    for base, code in CODE:
        i = code.find(pat)
        while i >= 0:
            yield base + i
            i = code.find(pat, i + 1)


def calls_to(va):
    """Addresses of direct calls and jumps to va."""
    for base, code in CODE:
        for op in (b'\xe8', b'\xe9'):
            i = code.find(op)
            while 0 <= i <= len(code) - 5:
                if base + i + 5 + struct.unpack_from('<i', code, i + 1)[0] == va:
                    yield base + i
                i = code.find(op, i + 1)


def token_globals(match):
    """Globals whose metadata token fulfils match(kind, index)."""
    for base, d in DATA:
        for i, (v,) in enumerate(struct.iter_unpack('<I', d[:len(d) // 4 * 4])):
            if v & 1 and match(v >> 29, (v & 0x1FFFFFFE) >> 1):
                yield base + 4 * i


def users(globals_):
    return sorted({label(owner(a)) for g in globals_ for a in code_refs(g)})


def uses_of(tis):
    want = {m.types[ti]['byval'] for ti in tis}
    return users(token_globals(lambda k, i: k in (1, 2) and i in want))


def callers_of(mi):
    out = {label(owner(a)) for a in calls_to(S.method_addr[mi])}
    return sorted(out), users(token_globals(lambda k, i: k == 3 and i == mi or k == 6 and method_ref(i) == method(mi)))


def machine(mi):
    """The state machine class of an async method or an iterator: its code is in MoveNext."""
    x = m.methods[mi]
    t = m.types[x['type']]
    pre = '<%s>d__' % x['name']
    return [n for n in m.nested[t['nestedStart']:t['nestedStart'] + t['nested_count']] if m.types[n]['name'].startswith(pre)]


# ------------------------------------------------------------------ commands
def each(q):
    found = methods(q)
    if not found:
        print('   no such method; try: find %s' % q.split('.')[-1])
    return found


def each_type(q):
    found = types(q)
    if not found:
        print('   no such class; try: find %s' % q.split('.')[-1])
    return found


def c_find(q, opt):
    low, top = q.lower(), int(opt.get('max', 60))
    rows = [cls(i) for i in range(len(m.types)) if low in cls(i).lower()]
    rows += [method(mi) for mi in S.method_addr if low in m.methods[mi]['name'].lower()]
    for r in rows[:top]:
        print('  ', r)
    if len(rows) > top:
        print('   ... %d more (--max=N)' % (len(rows) - top))


def c_type(q, opt):
    for ti in each_type(q):
        t = m.types[ti]
        print('   %s : %s   (%s)' % (cls(ti), type_name(t['parent']) if t['parent'] >= 0 else '-', t['image']))
        for fi, (name, tn, off) in zip(m.type_fields(ti), describe(ti)):
            v = constant(fi)
            print('     %s %s' % (name, '= %r' % (v,) if v is not None else ': %s%s' % (tn, ' @%#x' % off if off and off > 0 else '')))
        for mi in m.type_methods(ti):
            print('     ' + signature(mi))


def c_outline(q, opt):
    for mi in each(q):
        for i in [mi] + [k for n in machine(mi) for k in m.type_methods(n) if m.methods[k]['name'] == 'MoveNext']:
            print('  ', method(i), signature(i))
            for a, (kind, text) in outline(S.method_addr[i]) if S.method_addr.get(i) else ():
                print('     %08x %-6s %s' % (a, kind, text))


def c_asm(q, opt):
    start, top = int(opt.get('from', '0'), 16), int(opt.get('max', 400))
    for mi in each(q):
        print('  ', method(mi), signature(mi))
        n = 0
        for x in insns(S.method_addr[mi]) if S.method_addr.get(mi) else ():
            if x.address < start:
                continue
            if n >= top:
                print('     ... more: --from=%x' % x.address)
                break
            n += 1
            t = note(x)
            print('     %08x %-7s %-36s %s' % (x.address, x.mnemonic, x.op_str, ' '.join(t) if t else ''))


def c_callers(q, opt):
    for mi in each(q):
        print('  ', signature(mi))
        if not S.method_addr.get(mi):
            continue
        direct, refs = callers_of(mi)
        print('     called by: ' + (', '.join(direct) or 'nobody directly (inlined, virtual, a delegate, or dead)'))
        if refs:
            print('     address taken by: ' + ', '.join(refs))


def c_uses(q, opt):
    for ti in each_type(q):
        print('  ', cls(ti))
        for u in uses_of([ti]):
            print('     ' + u)


def c_string(q, opt):
    lits = m.string_literals()
    hits = [i for i, s in enumerate(lits) if q.lower() in s.lower()]
    for i in hits[:int(opt.get('max', 60))]:
        print('   %r: %s' % (lits[i][:120], ', '.join(users(token_globals(lambda k, j: k == 5 and j == i))) or '-'))
    if not hits:
        print('   no literal (the text may come from the localization: search its key)')


def c_at(q, opt):
    a = int(q.split('+')[-1], 16)
    a += pe.base if a < pe.base else 0
    o = owner(a)
    if o is None:
        print('   %08x: before the first method (a helper of the IL2CPP runtime)' % a)
        return
    print('   %08x (rva %x) is %s + %#x' % (a, a - pe.base, label(o), a - o))
    for mi in AT[o][1:int(opt.get('max', 10))]:
        print('     also ' + method(mi))


COMMANDS = {k[2:]: v for k, v in list(globals().items()) if k.startswith('c_')}


def main(args):
    opt = dict(a[2:].partition('=')[::2] for a in args if a.startswith('--'))
    words = [a for a in args if not a.startswith('--')] + ['+']
    ask = []
    for w in words:
        if w != '+':
            ask.append(w)
            continue
        if len(ask) != 2 or ask[0] not in COMMANDS:
            sys.exit(__doc__)
        print('== ' + ' '.join(ask))
        COMMANDS[ask[0]](ask[1], opt)
        ask = []


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        main(sys.argv[1:])
    except BrokenPipeError:                                          # ... | head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
