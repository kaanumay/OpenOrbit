"""The panel's Quests page (server/panel_channel.py /quests, server/panel/ui/panel.js), with a real session and no client, on 2-1:
- the list is the one the client's quest window gets (QuestListCommand): same quests, same states; objectives with progress, missing requirements;
- accepting and cancelling go through the client's requests: the client gets the replies, the profile changes; refused away from a quest giver, without a
  free slot and for a locked quest, as in game;
- the page's search (with node): the Blacklight quests are found by the name of their maps, in the order they are played.
No real profile is used.

Usage: python -I test_panel_quests.py
"""
import json, os, shutil, subprocess, sys, tempfile, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix='oo_panel_quests_')
sys.argv = ['game.py', TMP]
import game                   # noqa: E402
import event_calendar as CAL  # noqa: E402
CAL.configure(['x', '--event=none'])     # independent of the date
import panel_channel          # noqa: E402
import quest as QU            # noqa: E402
import settings as SET        # noqa: E402
from player_profile import Profile       # noqa: E402
from test_quest import FakeSock, wait_for       # noqa: E402

UI = os.path.join(SERVER, 'panel', 'ui')
STATE = {0: 'locked', 1: 'available', 2: 'active', 3: 'done'}       # the client's AcceptabilityType
BLACKLIGHT = [117041, 117042]            # "Within the Limits" -> "From the Mouth of Prometheus": Impulse II on the company's own BL map

SEARCH = r"""
const vm = require('vm'), fs = require('fs');
const el = () => ({ append() {}, setAttribute() {}, addEventListener() {}, style: {}, classList: { toggle() {} } });
const ctx = vm.createContext({ document: { querySelector: () => ({ content: 't' }), addEventListener() {}, createElement: el, createElementNS: el, body: el() },
  navigator: { languages: ['en'] }, location: { hash: '' }, history: {}, console, addEventListener() {}, setTimeout() {}, Node: class {} });
ctx.window = ctx;
for (const f of fs.readFileSync(process.argv[2] + '/index.html', 'utf8').match(/[\w]+\.js(?=")/g)) vm.runInContext(fs.readFileSync(process.argv[2] + '/' + f, 'utf8'), ctx, { filename: f });
ctx.data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
console.log(vm.runInContext(`QST.data = data; const find = (search, state = 'all', kind = 'all') => { Object.assign(QST, { search, state, kind }); return questsShown().map(q => q.id); };
JSON.stringify({ blacklight: find('blacklight'), words: find('BLACKLIGHT  impulse'), name: find('mouth of prom'), number: find('117042'), none: find('no such quest'),
  all: find('').length, active: find('', 'active'), event: find('', 'all', 'event') })`, ctx));
"""


def main():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(level=17, factionId=2)
    pr.d['quests'].update(active={}, done=[])
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    s.on_packet('ReadyRequest', 0, {'readyType': 1}, None)
    panel_channel.PORT = 0
    server = panel_channel.start(type('Game', (), {'CURRENT': s}), TMP, lambda *a: None)
    with open(os.path.join(TMP, 'panel_channel.json'), encoding='utf8') as fh:
        channel = json.load(fh)

    def call(path, body=None):
        r = urllib.request.Request('http://127.0.0.1:%d%s' % (channel['port'], path), data=None if body is None else json.dumps(body).encode('utf8'),
                                   headers={'X-Anahtar': channel['key']})
        try:
            with urllib.request.urlopen(r, timeout=30) as out:
                return out.status, json.load(out)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    first, second = BLACKLIGHT

    # the list: the client's own
    code, v = call('/quests')
    assert code == 200, v
    quests = {q['id']: q for q in v['quests']}
    client = {q['questId']: STATE[q['acceptabilityStatus']['type']] for q in s.quest.list_cmd()[1]['list']}
    assert {k: q['state'] for k, q in quests.items()} == client and len(client) > 400, len(client)
    assert v['free'] == SET.get('max_quests') and v['level'] == 17
    goal = quests[second]['goals'][0]
    assert goal['names'] == ['Impulse II'] and goal['icon'] == 'npc_213_icon' and goal['maps'] == ['BL-2'] and (goal['value'], goal['target']) == (0, 25), goal
    assert [(g['names'], g['items']) for g in quests[first]['goals'][1:]] == [(['Laser'], ['resource_ore_promerium']), (['Rocket'], ['resource_ore_promerium'])]
    assert quests[second]['state'] == 'locked' and quests[second]['previous'] == [{'id': first, 'name': 'Within the Limits', 'done': False}]
    print('list: ok (%d quests)' % len(quests))

    # accepting: only at a quest giver
    w = s.world
    giver = w.givers[0]
    w.hero_pos = lambda now=None: (giver[1] + 5000, giver[2] + 5000)
    assert wait_for(lambda: w.near_giver is None)
    assert call('/quests')[1]['near_giver'] is False
    assert call('/quests/accept', {'quest': first})[1] == {'done': False, 'error': 'quest_giver'} and not pr.d['quests']['active']
    w.hero_pos = lambda now=None: (giver[1], giver[2])
    assert wait_for(lambda: w.near_giver == giver[0])
    assert call('/quests')[1]['near_giver'] is True
    assert call('/quests/accept', {'quest': second})[1] == {'done': False, 'error': 'quest_unavailable'}        # the first one is not finished
    i = len(sock.msgs)
    assert call('/quests/accept', {'quest': first})[1] == {'done': True, 'error': None}
    assert str(first) in pr.d['quests']['active']
    assert wait_for(lambda: sock.first(i, 'QuestInitializationCommand')), sock.names(i)
    assert sock.first(i, 'QuestInitializationCommand')['quest']['id'] == first and sock.first(i, 'QuestListCommand')

    # progress
    kill = next(c for c in QU.conditions(QU.QUESTS[first]['root']) if c['type'] == QU.KILL_NPC)
    s.quest.event('kill', npc=int(kill['matches'][0]), avatar='NPC', map=next(m for m, n in QU.H.NAMES.items() if n == 'BL-2'))
    v = call('/quests')[1]
    q = next(q for q in v['quests'] if q['id'] == first)
    assert q['state'] == 'active' and q['goals'][0]['value'] == 1 and v['free'] == SET.get('max_quests') - 1, q
    search(v, first, second)

    # no free slot; cancelling
    old, SET.get = SET.get, lambda k, *a: 1 if k == 'max_quests' else old(k, *a)
    try:
        other = next(q['id'] for q in v['quests'] if q['state'] == 'available' and q['kinds'] == [2])
        assert call('/quests/accept', {'quest': other})[1] == {'done': False, 'error': 'quest_slots'}
    finally:
        SET.get = old
    i = len(sock.msgs)
    assert call('/quests/cancel', {'quest': first})[1] == {'done': True, 'error': None}
    assert str(first) not in pr.d['quests']['active']
    assert wait_for(lambda: sock.first(i, 'QuestCancelledCommand')) and sock.first(i, 'QuestCancelledCommand')['id'] == first
    assert call('/quests/cancel', {'quest': first})[1] == {'done': False, 'error': 'quest_not_active'}
    for bad in (None, 'x', 1):
        assert call('/quests/accept', {'quest': bad})[0] == 400, bad
    print('accept, progress, cancel: ok')
    server.shutdown()
    w.stop()


def search(v, first, second):
    if not shutil.which('node'):
        print('search: skipped (node is not installed)')
        return
    js, data = os.path.join(TMP, 'search.js'), os.path.join(TMP, 'data.json')
    with open(js, 'w', encoding='utf8') as fh:
        fh.write(SEARCH)
    with open(data, 'w', encoding='utf8') as fh:
        json.dump(v, fh)
    r = subprocess.run(['node', js, UI, data], capture_output=True, text=True, encoding='utf8', timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out['blacklight'][0] == first and second in out['blacklight'], out['blacklight']            # the one in progress first
    assert first in out['words'] and second in out['words'] and set(out['words']) <= set(out['blacklight'])
    assert out['name'] == [second] and second in out['number'] and out['none'] == []
    assert out['all'] == len(v['quests']) and out['active'] == [first]
    assert set(out['event']) == {q['id'] for q in v['quests'] if 5 in q['kinds']}
    print('search: ok (%d Blacklight quests)' % len(out['blacklight']))


if __name__ == '__main__':
    main()
    print('OK')
