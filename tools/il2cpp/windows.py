"""Which server messages reach each window of the client, and which requests it sends: the table of docs/reverse-engineering/windows.md.

Usage (the client folder in OO_CLIENT, as for query.py; not with -I; about 20 seconds):
  python tools/il2cpp/windows.py            print the table
  python tools/il2cpp/windows.py UIShop     one window, with the way from the message's handler to the window and the method that sends
  python tools/il2cpp/windows.py --write    put the table into windows.md (after a client update)

It follows direct calls, delegates, async methods and internal events (EventSystem.Publish -> AddListener), a few steps deep. It does not
see virtual calls and data that a window reads later from a component, so a message that is missing here can still matter.
"""
import collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'docs', 'reverse-engineering', 'windows.md')
BEGIN, END = '<!-- table: tools/il2cpp/windows.py --write -->\n', '<!-- end of table -->\n'
# windows whose tabs are classes of their own
TABS = {'UIClan': r'Clan(SubV[Ii]ew\w*|\w+View)', 'UIAssembly': r'(Assembly|Upgrade|ReRoll|Disassembly|Hyperforge)View\w*',
        'UIBattleStation': r'BattleStation\w*View\w*', 'UIMission': r'Quest\w*View\w*'}
# used by every window: following them would connect everything with everything
HUBS = re.compile(r'DarkOrbit\.(UIComponentSystem|UIMainCenterNew\w*|UIHelper|UIMiniMapNew\w*|FeatureMenuHelper|NetConnectionHelper|UnitHelper|'
                  r'MessageHelper|LocalizationManager|EventSystem|Entity|LogHelper|IconHelper|TextHelper|\w*Entity|Game|Hero|Settings)\.')
STEPS, MANY = 4, 5                                                  # an event that more windows listen to says nothing about one of them


class Graph:
    def __init__(self, methods):
        """methods: {name: [(kind, text), ...]} as query.outline gives them."""
        self.edges = collections.defaultdict(list)
        self.uses = methods
        listeners, published = collections.defaultdict(set), collections.defaultdict(set)
        for name, notes in methods.items():
            event = target = None
            for kind, text in notes:
                if kind == 'enum':
                    event, target = text, None
                elif kind == 'method' and text in methods:
                    target = text
                elif kind == 'call' and event and text.startswith('DarkOrbit.EventSystem.'):
                    if text.endswith('.AddListener'):
                        listeners[event].add(target or name)
                    elif text.endswith('.Publish'):
                        published[name].add(event)
                    event = None
                if kind in ('call', 'jmp', 'method') and text in methods:
                    self.edges[name].append((text, ''))
            g = re.match(r'(.+)\.<([^<>]+)>d__\d+\.MoveNext$', name)  # the code of an async method
            if g and '%s.%s' % g.groups() in methods:
                self.edges['%s.%s' % g.groups()].append((name, ''))
        for name, events in published.items():
            for e in events:
                if len({window(x) for x in listeners[e]} - {None}) <= MANY:
                    self.edges[name] += [(x, e) for x in sorted(listeners[e])]

    def ways(self, start, inside=None):
        """{method: way there} from start; ends at the first window (inside: the window that may be passed through)."""
        found, todo = {start: ''}, [start]
        for _ in range(STEPS):
            after = []
            for name in todo:
                w = window(name)
                if w and w != inside:
                    continue
                for to, event in self.edges[name]:
                    if to not in found and not HUBS.match(to):
                        found[to] = found[name] + (' -[%s]-> ' % event if event else ' -> ') + to[len('DarkOrbit.'):]
                        after.append(to)
            todo = after
        return found


def window(method):
    """The window a method belongs to, or None."""
    c = method.split('.')[1] if method.startswith('DarkOrbit.') and method.count('.') > 1 else ''
    for w, tabs in TABS.items():
        if re.fullmatch(tabs, c):
            return w
    c = re.sub(r'(System|ViewComponent|EventHandler)$', '', c)
    return c if c in WINDOWS else None


WINDOWS = set()


def table(uses, handlers, windows):
    """{window: ({message: way}, {request: way})}; handlers: {message: class of its handler}."""
    WINDOWS.clear()
    WINDOWS.update(windows)
    g = Graph(uses)
    out = {w: ({}, {}) for w in sorted(WINDOWS)}
    for message, handler in handlers.items():
        start = handler + '.Handle'
        for name, way in g.ways(start).items():
            w = window(name)
            if w and len(way) < len(out[w][0].get(message, way + ' ')):
                out[w][0][message] = way
    for start in uses:
        w = window(start)
        for name, way in g.ways(start, w).items() if w else ():
            if window(name) not in (None, w):
                continue
            for kind, text in uses.get(name, ()):
                r = text.split('.')[-1]
                if kind == 'type' and r.endswith('Request') and text.startswith('net.bigpoint.') and r not in out[w][1]:
                    out[w][1][r] = start[len('DarkOrbit.'):] + way
    return {w: v for w, v in out.items() if v[0] or v[1]}


def from_client(Q):
    uses = {}
    for i, t in enumerate(Q.m.types):
        if t['image'] == 'Assembly-CSharp.dll' and Q.cls(i).startswith('DarkOrbit.'):
            for mi in Q.m.type_methods(i):
                a = Q.S.method_addr.get(mi)
                if a and len(Q.AT[a]) == 1:                          # a merged method belongs to nobody
                    uses[Q.method(mi)] = uses.get(Q.method(mi), []) + [n for _, n in Q.notes(a)]
    names = {t['name'] for t in Q.m.types}
    windows = {n[:-12] for n in names if n.startswith('UI') and n.endswith('EventHandler') and n[:-12] + 'System' in names} | set(TABS)
    import docs_check
    return table(uses, docs_check.handlers(Q), windows - {'UIMainCenterNew', 'UIMiniMapNew'})


def markdown(t):
    short = lambda names, end: ', '.join(sorted(n[:-len(end)] if n.endswith(end) else n for n in names)) or '-'
    return '| Window | Messages that reach it | Requests it sends |\n|---|---|---|\n' + ''.join(
        '| `%s` | %s | %s |\n' % (w, short(i, 'Command'), short(o, 'Request')) for w, (i, o) in t.items())


def split(text):
    """The document before the table, the table, and the rest."""
    a, b = text.index(BEGIN) + len(BEGIN), text.index(END)
    return text[:a], text[a:b], text[b:]


def main(args):
    import query as Q
    t = from_client(Q)
    if '--write' in args:
        with open(DOC, encoding='utf8') as f:
            before, _, after = split(f.read())
        with open(DOC, 'w', encoding='utf8', newline='\n') as f:
            f.write(before + markdown(t) + after)
    elif args:
        for w in args:
            for title, rows in zip(('messages', 'requests'), t.get(w, ({}, {}))):
                print('%s, %s:' % (w, title))
                for k, way in sorted(rows.items()):
                    print('   %s: %s' % (k, way.removeprefix(' -> ') or 'the handler itself'))
    else:
        print(markdown(t), end='')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main(sys.argv[1:])
