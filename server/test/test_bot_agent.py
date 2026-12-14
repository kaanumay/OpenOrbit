"""Bot agent test (bot/agent.py; Advanced mode, strong provider; without a client, with a fake provider that gives the steps in order):
- loop: several tools in one step; observation tools return real data (state, shop, maps, quests ...) and the results
  go to the next step as a multi-turn message; only a step with an action ends the thinking (no extra request); step limit (llm_agent_steps);
- cost: the system prompt (rules + tool list) is the same for all bots, the second step's messages carry the first one's prefix
  unchanged (provider cache); a bot far from the player is not woken by an event and thinks four times as rarely;
- actions: save_up (the shopping engine takes only the target), buy_item (error if money is short, buys when enough), hunt_npcs (intent and
  map), pick_quest, session, sell_cargo (error when empty), whisper (passes the language filter);
- self-management: ledger (add, finish), remind (wakes the bot when due), take_note (memory notebook);
- waking: an event (level) and the completion of the money being saved; a tool the package forbids does not run and does not appear in the list;
- when the hourly request limit is exceeded there is no thinking; with llm_agent off, the old single-step decision; the trace (k['agent']) in the save.
No real save is used (temporary folder). Usage: python -I test_bot_agent.py
"""
import importlib.util, json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix='oo_bot_agent_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, SERVER)
from bot import agent as AGT                 # noqa: E402
from bot import agent_tools as TL           # noqa: E402
from bot import memories as MEM                 # noqa: E402
from bot import personality as PS              # noqa: E402
from bot import llm                        # noqa: E402
from bot import llm_provider as PRV        # noqa: E402
from bot import manager as MGR             # noqa: E402
from bot.goals import shopping as SHOP, quest as QU   # noqa: E402

sys.path.insert(0, HERE)
import local_only                          # noqa: E402
local_only.require('tools/bot_chat_trial.py', why='loads the local chat trial tool')
_s = importlib.util.spec_from_file_location('trial', os.path.join(SERVER, '..', 'tools', 'bot_chat_trial.py'))
WD = importlib.util.module_from_spec(_s)
_s.loader.exec_module(WD)

PLAN = []                                  # the agent's next steps (the fake provider gives them in order)
PROMPTS = []                                 # [(system, user)]


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        g = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        system, k = g['messages'][0]['content'], g['messages'][1]['content']
        PROMPTS.append((system, k, g['messages'][1:]))
        p = (((g.get('response_format') or {}).get('json_schema') or {}).get('schema') or {}).get('properties') or {}
        if 'WHY YOU ARE THINKING NOW' in k:
            d = PLAN.pop(0) if PLAN else step(('finish', {}))
        elif 'decisions' in p:
            d = {'decisions': []}
        elif 'save' in p:
            d = {'save': False, 'summary': '', 'emotion': 0, 'importance': 1, 'impression': '', 'followup': {'purpose': 'none', 'minutes': 1, 'tool': 'none',
                                                                                                   'map': ''}}
        elif 'replies' in p or 'lines' in p:
            d = {'replies': [], 'lines': []}
        elif 'text' in p:
            d = {'text': 'done'}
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


def step(*calls):
    """One step: [(tool, arg)] -> the model's reply."""
    return {'thought': 'thinking about %s' % ', '.join(a for a, _ in calls), 'tools': [{'tool': a, 'arg': g} for a, g in calls]}


def rate(**setting):
    PRV.save('special', 'http://127.0.0.1:%d/v1' % SRV.server_port, 'test-model', None)
    a = dict(catchup_hours=0, signup_sec=0, online_ratio=2.0, llm_decision_min=0, chat_min=30, permissions={'pvp': False}, llm_agent_steps=3)
    a.update(setting)
    package = dict(name='agent', mode='advanced', settings=a, roster=PS.generate_roster(5, 16, company_distribution=(1, 3, 1), lang='tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    y.chat = WD.Chat(time.time())
    y.chat.company = {b.name: b.company for b in y.bots}
    y.society = False
    for b in y.bots:
        if not b.online:
            y.entry(b, time.time(), silent=True)
    y.last_bot_chat = 1e12
    WD.build_community(y, WD.PLAYER)
    y.llm = llm.Brain(y, log=lambda *x: None)
    y.llm.last_bot_chat = 1e12
    y.llm.launch()
    last = time.time() + 20
    while not y.llm.ready and time.time() < last:
        time.sleep(0.05)
    assert y.llm.ready
    return y


def run(y, condition, sec=20):
    last = time.time() + sec
    if y.llm:
        y.llm.last_decision = y.llm._nearby_time = 0      # decision round on the first tick and current nearby bots (do not wait for the 5 s interval or the 30 s cache)
    while time.time() < last:
        y.tick(time.time())
        if condition():
            return True
        time.sleep(0.05)
    return False


def think(y, b, plan, reason='reminder'):
    """Wake the bot with a reminder and run the plan -> the prompts of this thinking."""
    PLAN[:] = plan
    n, trace = len(PROMPTS), len(b.k.get('agent') or [])
    b.k.setdefault('reminder', []).append({'due': time.time() - 1, 'text': reason})
    b._agent_event_t = time.time()
    assert run(y, lambda: len(b.k.get('agent') or []) > trace and not b.__dict__.get('_agent_busy')), \
        ('the agent did not think', PLAN, b.k.get('agent'))
    return [m for s, k, m in PROMPTS[n:] if 'WHY YOU ARE THINKING NOW' in k]


def catalog_matches_schema():
    """Every argument name and tool name in the tool list sent to the model exists in the schema (after P5 the list gave the old Turkish names: harita, metin, bitir)."""
    import re
    props = set(AGT.schema()['properties']['tools']['items']['properties']['arg']['properties'])
    names = set(AGT.TOOL_NAMES)
    tables = [(k, a, d) for k, (f, d, a) in list(AGT.OBSERVATIONS.items()) + list(AGT.SELF.items())] + [(k, a, d) for k, (d, a) in AGT.ACTIONS.items()]
    for k, args, desc in tables:
        assert k in names, k
        for a in filter(None, (x.strip().rstrip('?') for x in args.split(','))):
            assert a in props, (k, a)
            assert a in props and a in TL.TOOLS.get(k, {}).get('parameters', {a: 1}) or k not in TL.TOOLS, (k, a)
    assert 'finish' in names and re.search(r'\bfinish\(\)', AGT.SYSTEM_PROMPT + '- finish():') and 'bitir' not in ''.join(d for k, a, d in tables)
    print('tool list matches the schema: OK')


def main():
    catalog_matches_schema()
    y = rate()
    assert llm.STRONG
    b = next(x for x in y.bots if x.company == 2 and x.online)
    for x in y.bots:                     # only b thinks (the others must not wake)
        x._llm_decision = time.time()
    b.k['credits'], b.k['uridium'] = 5000, 0
    b._candidates = None
    with y.lock:
        entries = AGT.observe_shop(y, b, {})
    target = max((c for c in SHOP.candidates(b) if c[1] == 'C' and c[2] > 5000 and '\n%s:' % c[3].rsplit('_', 1)[-1] in entries),
                key=lambda c: c[0])                         # the biggest credit purchase that appears in the list and that the money does not cover
    name = target[3].rsplit('_', 1)[-1]

    # 1) look (two tools) -> actions (four tools, thinking ends): two requests
    prompts = think(y, b, [step(('state', {}), ('shop', {})),
                       step(('save_up', {'item': name}), ('ledger', {'operation': 'add', 'text': 'save up for ' + name}),
                            ('remind', {'minutes': 1, 'text': 'check if I can buy it'}), ('hunt_npcs', {})),
                       step(('state', {}))], 'plan your day')
    assert len(prompts) == 2 and len(PLAN) == 1, (len(prompts), PLAN)                # no request after a step with an action only
    PLAN.clear()
    assert 'your reminder: plan your day' in prompts[0][0]['content'] and len(prompts[0]) == 1
    assert prompts[1][0] == prompts[0][0] and prompts[1][1]['role'] == 'assistant' and len(prompts[1]) == 3      # prefix unchanged (cache)
    result = prompts[1][2]['content']
    assert 'state -> Level %d' % b.level in result and 'Shop upgrades' in result and name in result, result[:600]
    assert 'hunt_pvp' not in PROMPTS[-1][0], 'a tool with its permission off is in the list'
    assert b.k['savings'] == target[3]
    assert SHOP.candidate(b) == (None, target) or SHOP.candidate(b)[1][3] == target[3]          # shopping saves up only for the target
    assert [x['text'] for x in b.k['ledger']] == ['save up for ' + name]
    assert b.k['reminder'] and b.k['reminder'][0]['text'] == 'check if I can buy it'
    assert [x['tool'] for x in b.k['agent'][-6:]] == ['state', 'shop', 'save_up', 'ledger', 'remind', 'hunt_npcs']
    # step limit: a model that always looks stops at the third request
    b.k['reminder'] = []
    prompts = think(y, b, [step(('maps', {}))] * 5)
    assert len(prompts) == 3 and 'LAST step' in prompts[2][-1]['content'], len(prompts)
    PLAN.clear()
    print('batched step, prefix, observation, save_up, ledger, reminder, step limit: OK')

    # 2) while the money is short buy_item errors; when the money arrives "saving done" wakes it, it buys, finishes the ledger
    think(y, b, [step(('buy_item', {'item': name}))])
    assert 'failed: not enough money' in b.k['agent'][-1]['result'], b.k['agent'][-1:]
    b.k['reminder'] = []
    b.k['credits'] = int(target[2] * 2)
    n0 = len(PROMPTS)
    PLAN[:] = [step(('buy_item', {'item': name}), ('ledger', {'operation': 'finish', 'no': 1}))]
    assert run(y, lambda: not PLAN and not b.__dict__.get('_agent_busy')), 'saving did not wake it'
    reasons = [k[k.find('WHY'):].split(chr(10))[0] for s, k, m in PROMPTS[n0:] if 'WHY YOU ARE THINKING NOW' in k]
    # when the money is enough either the rule-based shopping buys what it saved (the new item wakes it) or the agent wakes with "money done" and buys
    assert any('enough money for %s' % name in s or 'new ship' in s for s in reasons), reasons
    assert b.k.get('savings') is None and any(o['type'] == 'purchase' and o.get('item') == target[3] for o in b.events)
    assert b.k['ledger'][0].get('finished') and any(a['type'] == 'target' for a in MEM.memories(b))
    print('buy_item, waking on savings, ledger finish: OK')

    # 3) maps -> hunt_npcs + session + sell_cargo (empty) + forbidden permission; quests -> pick_quest + unknown + whisper + note
    game_map = AGT.B.Context(b, y, y.now).game_map[0][1]
    import map_links as H
    u = AGT.available_quests(b) if not b.k.get('quest') else (b.k.__setitem__('quest', None) or AGT.available_quests(b))
    think(y, b, [step(('maps', {})), step(('hunt_npcs', {'map': H.name(game_map)}), ('session', {'minutes': 45}), ('sell_cargo', {}),
                                              ('hunt_pvp', {}))])
    trace = b.k['agent'][-5:]
    assert 'Best maps you can reach' in trace[0]['result'] and trace[1]['result'].startswith('ok'), trace
    assert (b.k.get('intent') or {}).get('target') == 'grinding' and b.k['intent']['plan'].get('map') == game_map
    assert 40 * 60 < b.session_end - y.now <= 45 * 60 + 5
    assert trace[3]['result'].startswith('failed: cargo is empty') and trace[4]['result'] == 'failed: permission off', trace
    b.k['quest'] = None
    think(y, b, [step(('quests', {})), step(('pick_quest', {'quest': '#%s' % u[0][0]}), ('fake_tool', {}),
                                             ('whisper', {'name': 'Kaan', 'text': 'selam kanka, 2-3e gidiyorum'}),
                                             ('take_note', {'text': 'Kaan is my quest buddy', 'name': 'Kaan'}))])
    trace = b.k['agent'][-5:]
    assert 'Quests you can take' in trace[0]['result'] and trace[1]['result'].startswith('ok: quest taken'), trace
    assert b.k['quest']['id'] == u[0][0] and (b.k.get('intent') or {}).get('target') == 'quest'
    assert trace[2]['result'].startswith('failed: unknown tool') and trace[3]['result'] == 'ok' and trace[4]['result'] == 'ok: noted', trace
    with y.lock:
        assert '(your company)' in AGT.observe_maps(y, b, {}) and "2-x maps are your company's" in AGT.observe_status(y, b, {})
        b.k['reminder'] = []
        AGT.self_remind(y, b, {'minutes': 5, 'text': 'sell'})
        assert AGT.self_remind(y, b, {'minutes': 9, 'text': 'sell'}).startswith('ok: reminder moved') and len(b.k['reminder']) == 1
        b.k['reminder'] = []
    print('maps, hunt_npcs, pick_quest, session, sell_cargo, permission, unknown tool, ownership, reminder repeat: OK')

    # 4) waking by an event (near bot) and the fixed system prompt; a far bot is not woken by an event
    PLAN[:] = [step(('finish', {}))]
    b.event('level', time.time() + 1, level=b.level + 1)
    assert run(y, lambda: not PLAN and not b.__dict__.get('_agent_busy')), 'the event did not wake it'
    assert 'you just reached a new level' in next(k for s, k, m in reversed(PROMPTS) if 'WHY YOU ARE THINKING NOW' in k)
    systems = {s for s, k, m in PROMPTS if 'WHY YOU ARE THINKING NOW' in k}
    assert len(systems) == 1 and next(iter(systems)).startswith(AGT.SYSTEM_PROMPT)
    with y.lock:
        assert id(b) in y.llm._nearby(y, time.time())                 # has a memory with the player
        far = next(x for x in y.bots if x.online and id(x) not in y.llm._nearby(y, time.time()))
    n = len(PROMPTS)
    far._agent_event_t = time.time()
    far.event('level', time.time() + 1, level=far.level + 1)
    run(y, lambda: False, sec=2)
    assert not any('WHY YOU ARE THINKING NOW' in k and far.name in k.split(':')[0] for s, k, m in PROMPTS[n:]), 'the far bot thought on an event'
    print('waking by event, fixed system prompt, far bot: OK')

    # 5) hourly limit: it does not think when full
    y.settings['llm_hourly'] = 1
    y.llm.request_times = [time.time()] * 3
    b.k['reminder'] = [{'due': time.time() - 1, 'text': 'x'}]
    n = len(PROMPTS)
    run(y, lambda: False, sec=2)
    assert len(PROMPTS) == n and b.k['reminder'], 'it thought at the limit'
    y.settings['llm_hourly'] = 200
    y.llm.request_times = []
    y.llm.stop()
    print('hourly limit: OK')

    # 6) llm_agent off: the old single-step decision (decisions schema)
    y2 = rate(llm_agent=False, llm_decision_min=1)
    n = len(PROMPTS)
    assert run(y2, lambda: any('grinding = farm aliens' in k for s, k, m in PROMPTS[n:]), sec=15), 'the old decision did not come'
    assert not any('WHY YOU ARE THINKING NOW' in k for s, k, m in PROMPTS[n:])
    y2.llm.stop()
    print('llm_agent off -> old decision: OK')
    print('OK: agent loop, observation and action tools, ledger, reminder, waking, permissions, limit')


if __name__ == '__main__':
    main()
