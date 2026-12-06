"""Adds every NPC that exists in the game's data files but is missing from server/data/npc.json 'types', so the World Editor lists it
and it can be placed on maps (gates, event gates, fiesta/extra events, PvE modes, Mimesis, world boss ...).

Key: ex_<npc_id>  (type keys such as '99' mean different NPCs in different files, the npc_id is the unique identity).
When one npc_id has several definitions (gate waves scale hp), the one with the HIGHEST hp is used (the strongest version, with its own shield, damage and reward); edit it in the editor.
Run:  python tools/npc_catalog.py          (rewrites the ex_ entries in server/data/npc.json; running it again changes nothing)
      python tools/npc_catalog.py --check  (only prints what would be added)
"""
import glob, json, os, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'data')
NPC = os.path.join(ROOT, 'npc.json')
SKIP = ('npc.json',)
KEEP = ('name', 'model', 'npc_id', 'hp', 'shield', 'damage', 'speed', 'aggressive', 'reward', 'cargo', 'behavior', 'orbit_radius')
NUM = ('hp', 'shield', 'damage', 'speed')


def walk(o, f, path, out):
    if isinstance(o, dict):
        if all(isinstance(o.get(k), (int, float)) for k in NUM) and isinstance(o.get('npc_id'), int):
            out.append((f, path, o))
        for k, v in o.items():
            walk(v, f, path + '/' + str(k), out)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            walk(v, f, path + '/' + str(i), out)


def build():
    npc = json.load(open(NPC, encoding='utf8'))
    have = {t.get('npc_id') for k, t in npc['types'].items() if not k.startswith('ex_')}
    by_name = {t['name']: t.get('model', k) for k, t in npc['types'].items() if not k.startswith('ex_')}
    found = []
    for p in sorted(glob.glob(os.path.join(ROOT, '**', '*.json'), recursive=True)):
        if 'defaults' in p or os.path.basename(p) in SKIP or os.path.getsize(p) > 3e6:
            continue
        walk(json.load(open(p, encoding='utf8')), os.path.basename(p), '', found)
    best = {}
    for f, path, o in found:
        if o['npc_id'] in have:
            continue
        if o['npc_id'] not in best or o['hp'] > best[o['npc_id']][2]['hp']:
            best[o['npc_id']] = (f, path, o)
    added, nomodel = {}, []
    for nid, (f, path, o) in sorted(best.items()):
        name = o.get('display_name') or o.get('name') or path.split('/')[-1]
        model = o.get('model') or (o['type'] if isinstance(o.get('type'), str) else None) or by_name.get(name)
        if not model:
            nomodel.append((nid, f, path, name))
            continue
        t = {k: o[k] for k in KEEP if k in o}
        t.update(name=name, model=str(model), aggressive=o.get('aggressive', True), reward=o.get('reward') or {}, cargo=o.get('cargo') or {},
                 _source='ex: %s%s (collected from the data files by tools/npc_catalog.py)' % (f, path))
        added['ex_%d' % nid] = t
    return npc, added, nomodel


if __name__ == '__main__':
    npc, added, nomodel = build()
    print('NPC to list: %d, no model (skipped): %d' % (len(added), len(nomodel)))
    for x in nomodel:
        print('  no model:', x)
    if '--check' not in sys.argv:
        raw = open(NPC, 'rb').read().decode('utf8')
        nl = '\r\n' if '\r\n' in raw else '\n'
        mark = nl + ' },' + nl + ' "maps": {'          # end of "types", start of "maps": the file is hand-formatted, so the ex_ entries are spliced in
        i = raw.index(mark)                                # as text and nothing else in the file changes
        first = raw.find(',' + nl + '  "ex_')               # earlier ex_ entries sit right before the mark: they are replaced
        head = raw[:first] if 0 <= first < i else raw[:i]
        rows = []
        for k, v in added.items():
            body = json.dumps(v, ensure_ascii=False, indent=1).replace('\n', nl + '  ')
            rows.append('  ' + json.dumps(k) + ': ' + body)
        out = head + (',' + nl + (',' + nl).join(rows) if rows else '') + raw[i:]
        json.loads(out)                                    # never write a broken file
        if out != raw:
            with open(NPC, 'wb') as fh:
                fh.write(out.encode('utf8'))
            print('written', NPC)
        else:
            print('no change')
