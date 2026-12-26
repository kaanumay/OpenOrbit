"""Strong-provider layer of Advanced mode (bot/memories.py, bot/llm.py STRONG; no client, fake OpenAI-compatible provider):
- strong mode: outside the built-in model STRONG and MULTILINGUAL are on; wide chat history (3x the lines);
- template memories: events with the player become memories and are counted; an aggressive enemy bot takes revenge (duel) on a
  player who hit it twice; bot-to-bot events are not memories;
- conversation summary: when a whisper ends (150 s) the model summarizes -> memory, impression, promise; the prompt carries the
  conversation transcript;
- follow-up: when due the bot whispers to the player (recalling the memory) and keeps the promise (a group invite really goes out);
  for revenge on a map it cannot reach it does not act, and the prompt says so;
- the prompt of the next conversation carries the memories and the impression;
- gossip: a bot's memory becomes a chat topic; the listener's relation changes, a "heard" memory;
- persistence: memories and impressions are written to the state file and come back on reopen;
- built-in model: STRONG off, events are not memories, history window at the old size;
- multilingual: harmful phrases are filtered in all languages (also written without accents); message kinds (congratulation,
  farewell, return, roll call, thanks, taunt, game question) are recognized in other languages too;
- budget: the hourly limit (llm_hourly) covers all jobs (chat falls back to templates too), the built-in model is exempt; a usage
  summary is written to the state file;
- panel: the pack detail (panel/bots.detail) returns what is on the bot's mind and the last hour's usage.
No real save is used (temporary folder). Usage: python -I test_bot_memories.py
"""
import importlib.util, json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix='oo_bot_memories_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, SERVER)
from bot import memories as MEM                 # noqa: E402
from bot import personality as PS              # noqa: E402
from bot import llm                        # noqa: E402
from bot import llm_provider as PRV        # noqa: E402
from bot import manager as MGR             # noqa: E402

import local_only                             # noqa: E402
local_only.require('tools/bot_chat_trial.py', why='needs the local bot_chat_trial tool')
_s = importlib.util.spec_from_file_location('bot_chat_trial', os.path.join(SERVER, '..', 'tools', 'bot_chat_trial.py'))
WD = importlib.util.module_from_spec(_s)
_s.loader.exec_module(WD)                  # Chat (fake chat server) and build_community (the player in the real systems)

PROMPTS = []                                 # [(schema keys, user prompt, system prompt)]
SUMMARY = {'save': True, 'summary': 'Kaan asked me to group up later for quests on 2-3, I said yes', 'emotion': 0.5, 'importance': 2,
        'impression': 'friendly EIC rookie who likes doing quests', 'followup': {'purpose': 'promise', 'minutes': 1, 'tool': 'group_invite', 'map': ''}}


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        g = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        schema = ((g.get('response_format') or {}).get('json_schema') or {}).get('schema') or {}
        p = schema.get('properties') or {}
        PROMPTS.append((tuple(sorted(p)), g['messages'][1]['content'], g['messages'][0]['content']))
        if 'save' in p:
            d = SUMMARY
        elif 'replies' in p:
            d = {'replies': [{'bot': p['replies']['items']['properties']['bot']['enum'][0], 'text': 'selam kanka'}]}
        elif 'lines' in p:
            names = p['lines']['items']['properties']['bot']['enum']
            d = {'lines': [{'bot': names[0], 'text': 'abi o Kaan var ya'}, {'bot': names[1], 'text': 'hmm haberim olsun'}]}
        elif 'decisions' in p:
            d = {'decisions': []}
        elif 'text' in p:
            d = {'text': 'olur kanka, yapariz' if 'This conversation' not in g['messages'][1]['content'] else 'x'}
            if 'more' not in p and 'This conversation' not in g['messages'][1]['content']:
                d = {'text': 'iyi ya'}               # an event line, not the whisper reply (PR #47: the whisper waits for a burst, the bot's repeat filter)
            if 'because of this memory' in g['messages'][1]['content']:
                d = {'text': 'hadi gel gruba, 2-3 gorevlerini yapalim'}
        else:
            d = {'answer': 'hi'}
        b = json.dumps({'choices': [{'message': {'content': json.dumps(d)}, 'finish_reason': 'stop'}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)


SRV = ThreadingHTTPServer(('127.0.0.1', 0), Provider)
threading.Thread(target=SRV.serve_forever, daemon=True).start()


class Clock:
    """The manager's clock: real time + a jump (so the conversation ends without waiting 150 s)."""
    def __init__(self):
        self.extra = 0.0

    def __call__(self):
        return time.time() + self.extra


def rate(state_path, provider='special'):
    if provider == 'local':
        PRV.save('local')
    else:
        PRV.save('special', 'http://127.0.0.1:%d/v1' % SRV.server_port, 'test-model', None)
    package = dict(name='memory_log', mode='advanced', settings=dict(catchup_hours=0, signup_sec=0, online_ratio=2.0, llm_decision_min=0, chat_min=30),
                 roster=PS.generate_roster(11, 20, company_distribution=(1, 3, 1), lang='tr'))
    if state_path:                             # the pack is also in the save folder so the panel can read it (save/bots/<id>.json)
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        pp = os.path.dirname(state_path) + '.json'
        if os.path.exists(pp):
            package = json.load(open(pp, encoding='utf8'))
        else:
            json.dump(dict(package, version=1, lang='tr', company_distribution=[1, 3, 1]), open(pp, 'w', encoding='utf8'), ensure_ascii=False)
    y = MGR.Manager(package, state_path, log=lambda *x: None)
    y.chat = WD.Chat(time.time())
    y.chat.company = {b.name: b.company for b in y.bots}
    y.society = False
    hour = Clock()
    for b in y.bots:
        if not b.online:
            y.entry(b, hour(), silent=True)
    return y, hour


def wait(y, hour, condition, sec=20, step=0.0):
    last = time.time() + sec
    while time.time() < last:
        hour.extra += step
        y.tick(hour())
        if condition():
            return True
        time.sleep(0.1)
    return False


def main():
    state = os.path.join(TMP, 'save', 'bots', 'memory_test', 'state.json')
    y, hour = rate(state)
    WD.build_community(y, WD.PLAYER)              # Kaan: EIC, registered in the community, online
    y.llm = llm.Brain(y, log=lambda *x: None)
    y.llm.launch()
    assert wait(y, hour, lambda: y.llm.ready), 'provider did not start'
    assert llm.STRONG and llm.MULTILINGUAL
    assert [k.name for k in y.online_humans()] == ['Kaan']

    # wide history: 3x the lines
    with y.lock:
        for i in range(25):
            y.history.append((hour(), 'Biri', 'company', 'satir %d' % i))
        assert len(llm.chat_history(y, 'company').split('\n')) == 18
    print('wide history: ok')

    # template memories and revenge
    eic = [b for b in y.bots if b.company == 2]
    enemy = next(b for b in y.bots if b.company != 2)
    enemy.traits['aggression'] = 0.9
    with y.lock:
        enemy.memory.event('Kaan', 'killed_me', hour())
        enemy.memory.event('Kaan', 'killed_me', hour())
        enemy.memory.event(eic[0].name, 'killed_me', hour())            # bot: no memory
    mems = MEM.memories(enemy)
    assert len(mems) == 1 and mems[0]['who'] == 'Kaan' and mems[0]['n'] == 2, mems
    assert mems[0]['followup'] and mems[0]['followup']['purpose'] == 'revenge' and mems[0]['followup']['tool'] == 'duel', mems
    assert 'Kaan shot me down' in MEM.text(enemy, 'Kaan', hour()) and 'x2' in MEM.text(enemy, 'Kaan', hour())
    mems[0]['followup']['finished'] = True                                         # do not run it in this test (a duel needs a map)
    print('template memories, revenge: ok')

    # conversation -> summary -> promise
    b = eic[1]
    b.k['memories'] = [a for a in MEM.memories(b) if a['who'] != 'Kaan']
    written = len(y.chat.lines)
    with y.lock:
        y.history.append((hour(), 'Kaan', 'whisper:' + b.name, 'sonra 2-3 gorevleri icin grup kuralim mi?'))
        y.incoming_whisper(b.name, 'sonra 2-3 gorevleri icin grup kuralim mi?', dict(WD.PLAYER))
    assert wait(y, hour, lambda: any(s[1] == b.name and 'fisilti>Kaan' in s[2] for s in y.chat.lines[written:]), step=2), \
        'bot did not answer the whisper'
    assert (b.name.lower(), 'kaan') in y.llm.conversations
    assert wait(y, hour, lambda: any(a['type'] == 'speech' for a in MEM.memories(b)), step=20), 'conversation was not summarized into a memory'
    summary_prompt = next(k for p, k, _ in PROMPTS if 'save' in p)
    assert 'grup kuralim' in summary_prompt and 'This conversation with Kaan just ended' in summary_prompt
    a = next(a for a in MEM.memories(b) if a['type'] == 'speech')
    assert a['importance'] == 2 and a['followup']['purpose'] == 'promise' and a['followup']['tool'] == 'group_invite' and not a['followup']['finished']
    assert MEM.impressions(b)['kaan']['text'].startswith('friendly EIC rookie')
    print('conversation summary, promise: ok')

    # follow-up: when due it whispers and invites
    session = WD.SCENARIO_NAME['session']
    invite = lambda: [m for m in session.got if m[0] == 'InvitationInitializationCommand' and m[1].get('inviterName') == b.name]
    assert wait(y, hour, lambda: a['followup'].get('result') and invite(), sec=30, step=8), ('follow-up did not run', a['followup'], session.got[-3:])
    followup_prompt = next(k for p, k, _ in PROMPTS if 'because of this memory' in k)
    assert 'Kaan asked me to group up later' in followup_prompt and 'inviting him to your group' in followup_prompt
    assert wait(y, hour, lambda: any(s[1] == b.name and 'gorevlerini yapalim' in s[3] for s in y.chat.lines), step=1), \
        ('follow-up whisper was not sent', a['followup'], y.pending_texts())      # typed at its own pace: it can go out after the invite
    print('follow-up (whisper + group invite): ok')

    # revenge on an unreachable map: it makes a promise but does not go (does not say "coming")
    ia = MEM.memories(enemy)[0]
    ia['followup'].update(finished=False, due=hour(), map='3-8' if enemy.company != 3 else '1-8')   # last map of another company
    assert wait(y, hour, lambda: ia['followup'].get('result') is not None, sec=20, step=1), 'revenge follow-up did not run'
    k = next(k for p, k, _ in PROMPTS if 'because of this memory: "Kaan shot me down"' in k)
    assert 'cannot get to him' in k and 'flying to' not in k, k[-500:]
    assert (enemy.k.get('intent') or {}).get('target') != 'duel'
    print('unreachable revenge: ok')

    # the next conversation carries the memories and the impression
    n = len(PROMPTS)
    with y.lock:
        y.incoming_whisper(b.name, 'naber', dict(WD.PLAYER))
    assert wait(y, hour, lambda: any('NEWEST private message' in k for _, k, _ in PROMPTS[n:])), 'no whisper prompt'
    k = next(k for _, k, _ in PROMPTS[n:] if 'NEWEST private message' in k)
    assert 'Your memories with Kaan' in k and 'Your impression of Kaan: friendly EIC rookie' in k, k[-600:]
    s = next(s for _, k, s in PROMPTS[n:] if 'NEWEST private message' in k)
    assert 'Chats in' in k and "own chat language" in s
    print('memories in the prompt: ok')

    # gossip
    narrator, listener = eic[1], eic[2]
    once = listener.memory.relation('Kaan', hour())
    with y.lock:
        narrator.r.random = lambda: 0.0
        subject = llm.pick_topic(narrator, y)
        del narrator.r.random
        assert subject.startswith('he tells the others about the player Kaan') and narrator._gossip['who'] == 'Kaan', subject
        MEM.hear_gossip(listener, narrator, narrator._gossip, hour())
    assert listener.memory.relation('Kaan', hour()) > once
    assert any(a['type'] == 'heard' and a['summary'].startswith('heard from %s' % narrator.name) for a in MEM.memories(listener))
    print('gossip: ok')

    # multilingual filter and message kinds
    for m in ('kendini öldür ezik', 'matate noob', 'сдохни уже', 'tue toi', 'hurensohn', 'kill urself'):
        assert llm.harmful(m), m
    # audit 2026-11-22 S10: "olsene" without accents is everyday Turkish ("hazır olsene artık", "arkadaşım olsene"); as "ölsene" it
    # silenced bot lines and made the moderator warn/mute the player
    for m in ('2-1de oldum yine', 'I died again', 'ölmeyi sevmem', 'gg wp', 'yeni gemi aldım', 'hazir olsene artik', 'lider sen olsen iyi olur'):
        assert not llm.harmful(m), m
    with y.lock:
        assert y.llm._filter_text(b, 'Kendini öldür ezik') == '' and y.llm._filter_text(b, 'bugün çok iyi kastım') != ''
    kinds = {'tebrikler kanka': 'congrats', 'görüşürüz': 'farewell', 'geldim': 'welcome_back', '2-3e geldim': 'phrase', 'kimse var mı': 'roll_call',
              'hangi haritada uzaylı kasılır?': 'question_game', 'nasılsın?': 'question_personal', 'sağol': 'thanks', 'ezik misin': 'taunt',
              'felicidades': 'congrats', 'wer ist online': 'roll_call', 'где фармить уровень?': 'question_game', 'gute nacht': 'farewell'}
    for m, t in kinds.items():
        assert llm.message_kind(m) == t, (m, llm.message_kind(m), t)
    print('multilingual filter and message kinds: ok')

    # budget: the hourly limit covers all jobs
    y.settings['llm_hourly'] = 3
    y.llm.request_times = [time.time()] * 3
    with y.lock:
        assert y.llm.at_limit() and not y.llm.chat(y, ('whisper', b, 'greeting', dict(WD.PLAYER)), y.now)
        assert not y.llm.add(llm.EVENT, {'t': y.now, 'fn': lambda job: None})
    summary = y.llm.summary()
    assert summary['at_limit'] and summary['cap'] == 3 and summary['hour']['request'] >= 1 and summary['provider'].startswith('Custom'), summary
    y.settings['llm_hourly'] = 200
    y.llm.request_times = []
    print('budget and usage summary: ok')

    # persistence
    y.llm.stop()
    y.save(hour())
    y2, _ = rate(state)
    b2 = y2.name_index[b.name.lower()]
    assert any(a['type'] == 'speech' for a in MEM.memories(b2)) and MEM.impressions(b2)['kaan']['text']
    assert json.load(open(state, encoding='utf8'))['llm']['hour']['request'] >= 1
    print('persistence: ok')

    # panel: the pack detail returns what is on the bot's mind and the usage
    sys.path.insert(0, os.path.join(SERVER, 'panel'))
    import bots as BT
    d = BT.detail('memory_test')
    row = next(x for x in d['roster'] if x['name'] == b.name)
    assert row['memory'] is True                                    # the roster only says there is something (PR #60); the bot window has it
    hz = BT.bot_detail('memory_test', row['no'])
    assert any(x['name'] == 'Kaan' for x in hz['impression']) and any(x['who'] == 'Kaan' for x in hz['memories']), hz
    assert d['llm_usage']['hour']['request'] >= 1 and d['settings']['llm_hourly'] == 200, d['llm_usage']
    assert BT.bot_detail('memory_test', next(x for x in d['roster'] if x['name'] == enemy.name)['no'])['memories'][0]['summary'] == 'Kaan shot me down'
    print('panel detail (on their mind, usage): ok')

    # built-in model: layer off
    y3, clock3 = rate(None, 'local')
    y3.llm = llm.Brain(y3, log=lambda *x: None)        # does not start (no built-in model); the flags are set when it is built
    assert not llm.STRONG and not llm.MULTILINGUAL
    b3 = next(b for b in y3.bots if b.company != 2)
    with y3.lock:
        b3.memory.event('Kaan', 'killed_me', clock3())
        for i in range(25):
            y3.history.append((clock3(), 'Biri', 'company', 'satir %d' % i))
        assert len(llm.chat_history(y3, 'company').split('\n')) == 6
    assert not MEM.memories(b3) and MEM.text(b3, 'Kaan', clock3()) == ''
    y3.settings['llm_hourly'] = 1
    y3.llm.request_times = [time.time()] * 5
    assert not y3.llm.at_limit(), 'built-in model hit the limit'
    print('built-in model: ok')
    print('OK: memory log, conversation summary, follow-up, gossip, persistence, wide history')


if __name__ == '__main__':
    main()
