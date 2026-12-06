"""Custom maps: writes the spawn lists of server/data/custom_maps.json into server/data/npc.json 'maps' (so the World Editor lists and edits them) and
removes the custom entries that are no longer in custom_maps.json. Only custom map ids are touched: the game's own maps stay as they are.

  python tools/custom_maps.py                          sync (running it again changes nothing; the World Editor's edits live in the world file)
  python tools/custom_maps.py --reslot "Big Boss" 422  give the map another client map id = another look in the game (background, planets);
                                                       the free ids are the 'slots' of custom_maps.json; the old id returns to the slots
"""
import json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'data')
NPC, CUSTOM = os.path.join(ROOT, 'npc.json'), os.path.join(ROOT, 'custom_maps.json')
MARK = 'custom map'


def save_custom(D):
    with open(CUSTOM, 'w', encoding='utf8', newline='\r\n') as fh:
        fh.write(json.dumps(D, ensure_ascii=False, indent=1))


def reslot(D, name, new):
    by_name = {m['name'].lower(): k for k, m in D['maps'].items()}
    old = by_name.get(name.lower())
    if old is None:
        raise SystemExit('no custom map named %r (%s)' % (name, ', '.join(m['name'] for m in D['maps'].values())))
    if new not in D['slots']:
        raise SystemExit('map id %d is not a free slot: %s' % (new, D['slots']))
    maps = {}
    for k, m in D['maps'].items():
        for e in m.get('entries', []):
            if str(e['from']) == old:
                e['from'] = new
        for b in m.get('back', []):
            if str(b['to']) == old:
                b['to'] = new
        maps[str(new) if k == old else k] = m
    D['maps'] = maps
    D['slots'] = [s for s in D['slots'] if s != new] + [int(old)]
    save_custom(D)
    print('%s: map id %s -> %d (old id back in the slots)' % (name, old, new))


def sync(D):
    raw = open(NPC, 'rb').read().decode('utf8')
    nl = '\r\n' if '\r\n' in raw else '\n'
    start = raw.index(nl + ' "maps": {')
    end = raw.index(nl + ' },' + nl + ' "map_size"')                       # end of "maps"
    existing = json.loads(raw)['maps']
    order = list(existing)
    old = [k for k, v in existing.items() if str(v.get('_source', '')).startswith(MARK)]
    if old:
        first = order.index(old[0])
        if any(k not in old for k in order[first:]):
            raise SystemExit('the custom maps are not at the end of "maps" in npc.json: not changing anything')
        m = re.search(',' + re.escape(nl) + '  "%s": \\{' % re.escape(old[0]), raw[start:end])
        head = raw[:start + m.start()]
    else:
        head = raw[:end]
    for k in D['maps']:
        if k in existing and k not in old:
            raise SystemExit('map id %s already exists in npc.json: not a free id' % k)
    rows = []
    for k, spec in D['maps'].items():
        entry = {'_name': spec['name'], 'npc': spec.get('spawn', []), 'bonus_boxes': spec.get('bonus_boxes', 20),
                 '_source': MARK + ' (data/custom_maps.json, tools/custom_maps.py)'}
        rows.append('  ' + json.dumps(k) + ': ' + json.dumps(entry, ensure_ascii=False, indent=1).replace('\n', nl + '  '))
    out = head + (',' + nl + (',' + nl).join(rows) if rows else '') + raw[end:]
    json.loads(out)                                                          # never write a broken file
    if out != raw:
        open(NPC, 'wb').write(out.encode('utf8'))
        print('written: %d custom maps (%d removed)' % (len(rows), len([k for k in old if k not in D['maps']])))
    else:
        print('no change')


if __name__ == '__main__':
    D = json.load(open(CUSTOM, encoding='utf8'))
    if len(sys.argv) == 4 and sys.argv[1] == '--reslot':
        reslot(D, sys.argv[2], int(sys.argv[3]))
        D = json.load(open(CUSTOM, encoding='utf8'))
    sync(D)
