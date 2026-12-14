"""Mission test (no client, at session level), on 2-1:
- the profile's missions and the list at login (states, level and previous-mission conditions);
- approaching and clicking the quest giver; completing 20000 and its reward;
- 20001: info, accept, killing Streuners and a cargo box, the "return" marker, completion and rewards (credits, rocket, a generator is fitted);
- 20003: collect ore -> sell (refinery marker) -> return; cancel;
- map condition (ON_MAP), map visit, PvP condition (bots later), at most 5 missions: the list's maxQuests is the number of free slots
  (recording: 5 with no mission, 4 while one runs), the limit comes from the panel's 'max_quests' setting.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_quest.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_quest_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import world                  # noqa: E402
import quest as G             # noqa: E402
import settings as SET             # noqa: E402
from player_profile import Profile     # noqa: E402


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def names(self, i=0):
        return [n for t, n, f in self.msgs[i:]]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)

    def last(self, i, name):
        return next((f for t, n, f in reversed(self.msgs[i:]) if n == name), None)

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]


def wait_for(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            world.sync()                 # let the messages of the running loop step go (collect the sends)
            return True
        time.sleep(0.05)
    return False


def status(lst, qid):
    q = next(x for x in lst['list'] if x['questId'] == qid)
    return q['acceptabilityStatus?']['type'], [(r['requirementType'], r['minValue'], [m['questId'] for m in r['missingMatches']])
                                               for r in q['missingAcceptRequirements']]


def updates(sock, i):
    return [(f['questConditionId'], f['state']['currentValue'], f['state']['active'], f['state']['completed'])
            for f in sock.all(i, 'QuestConditionUpdateCommand')]


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    pr.d['pilot'].update(level=1, credits=800, factionId=2)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    s.on_packet('VersionRequest', 666, {'version': 'x'}, None)
    s.on_packet('LoginRequest', 7, {}, None)
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    # login: the profile's missions instead of the recorded mission messages (start: 20000 is running)
    inits = sock.all(0, 'QuestInitializationCommand')
    assert [q['quest']['id'] for q in inits] == [20000] and len(sock.all(0, 'QuestListCommand')) == 1
    lst = sock.first(0, 'QuestListCommand')
    # not in the list: daily/weekly missions outside their period (27 + 11 - 6), EIC's "Steal EIC resources" (5), the other
    # companies' company-specific challenges (6: 17, 170, 190 MMO; 187, 182, 192 VRU), level-pool dailies for which the day is not chosen
    # (25 - 4), 100 elite missions not unlocked, three PvP missions against its own company (EIC) (The EIC Dispute, Down with EIC, Earthling
    # Inner Conflicts: "Destroy EIC ships", player report 2026-11-02) and
    # special missions whose event is off (by date), the "Level N" missions in a record where the starter campaign is not chosen (6)
    closed = sum(1 for v in G.QUESTS.values() if v.get('event') and not G.event_open(v))
    assert len(G.QUESTS) - len(lst['list']) == 27 + 11 - 6 + 5 + 6 + (25 - 4) + 100 + 3 + 6 + closed and len(lst['list']) >= 240
    assert G.MAX_QUESTS == SET.DEFAULTS['max_quests'] == 5
    assert lst['maxQuests'] == 4 and lst['maxEventQuests'] == 1           # free slots: 20000 is running (recording: 4)
    assert status(lst, 20000) == (G.RUNNING, []) and status(lst, 20001) == (G.NOT_ACCEPTABLE, [(3, 0, [20000])])
    lvl = next(q for q, v in sorted(G.QUESTS.items()) if v['level'] > 1 and not v['previous'])
    assert status(lst, lvl)[0] == G.NOT_ACCEPTABLE and status(lst, lvl)[1][0][:2] == (0, G.QUESTS[lvl]['level'])
    s.on_packet('ReadyRequest', 14, {'readyTypeStr': '', 'readyType': 1}, None)
    w = s.world
    try:
        giver = w.givers[0]
        assert giver[0] == 150000024 and s.quest.giver == giver
        # when approaching the quest giver: quest giver + list; when moving away: empty
        i = len(sock.msgs)
        with w.lock:
            w.hero = world.Mover(giver[1] + 200, giver[2])
        assert wait_for(lambda: sock.first(i, 'QuestGiversAvailableCommand'))
        qg = sock.first(i, 'QuestGiversAvailableCommand')['questGivers'][0]
        assert (qg["questGiverId"], qg["mapObjectId"]) == (1, giver[0]) and wait_for(lambda: "QuestListCommand" in sock.names(i)), (qg, sock.names(i))
        # click: 20000 (return) is completed, reward 500 LCB-10
        lcb = pr.ammo('ammunition_laser_lcb-10')
        i = len(sock.msgs)
        req('QuestGiverApproachedRequest', questGiverId=giver[0])
        assert updates(sock, i)[:1] == [(2000001, 1, True, False)], updates(sock, i)
        assert sock.first(i, 'QuestCompletedCommand') == {'id': 20000, 'rating': 0}
        assert pr.ammo('ammunition_laser_lcb-10') == lcb + 500 and 20000 in pr.d['quests']['done']
        lst = sock.last(i, 'QuestListCommand')
        assert status(lst, 20000)[0] == G.COMPLETED and status(lst, 20001) == (G.NOT_STARTED, []) and lst['maxQuests'] == 5

        # 20001: info and accept
        i = len(sock.msgs)
        req('QuestInfoRequest', questId=20001)
        d = sock.first(i, 'QuestInfoCommand')['definition']
        assert d['id'] == 20001 and [(r['lootId'], r['amount']) for r in d['rewards']][1] == ('currency_credits', 12000)
        i = len(sock.msgs)
        req('QuestAcceptRequest', questId=20001)
        q = sock.first(i, 'QuestInitializationCommand')['quest']
        conds = {c['id']: c['state'] for c in G.conditions(q['rootCase'])}
        assert conds[2000102]['active'] and conds[2000103]['active'] and not conds[2000104]['active'], conds
        assert status(sock.last(i, 'QuestListCommand'), 20001)[0] == G.RUNNING and sock.last(i, 'QuestListCommand')['maxQuests'] == 4
        # two Streuners (the client's NPC id 1)
        streuners = [n for n in w.npcs.values() if n.d.get('npc_id') == 1][:2]
        i = len(sock.msgs)
        for n in streuners:
            with w.lock:
                w.send(w.kill(n))
        assert wait_for(lambda: (2000102, 2, False, True) in updates(sock, i)), updates(sock, i)
        assert (2000102, 1, True, False) in updates(sock, i)
        # two cargo boxes -> "return" is active, a marker at the quest giver
        i = len(sock.msgs)
        for k in range(2):
            with w.lock:
                h = w.drop_box('FROM_SHIP', giver[1] + 200, giver[2], {'0': 1}, None)
            req('CollectBoxRequest', itemHash=h, boxX=giver[1] + 200, boxY=-giver[2], posX=giver[1] + 200, posY=-giver[2])
        u = updates(sock, i)
        assert (2000103, 2, False, True) in u and (2000104, 0, True, False) in u, u
        mark = sock.first(i, 'CreateMinimapMark')
        assert (mark['uid'], mark['positionX'], mark['positionY']) == ('quest_20001_1', giver[1], giver[2]), mark
        # return: completed; rewards credits + R-310 + G3N-3310 (fitted into the empty generator slot)
        credits, r310, gens = pr.d['pilot']['credits'], pr.ammo('ammunition_rocket_r-310'), len(pr.config()['generators'])
        i = len(sock.msgs)
        req('QuestGiverApproachedRequest', questGiverId=giver[0])
        assert sock.first(i, 'QuestCompletedCommand')['id'] == 20001
        assert sock.first(i, 'RemoveMinimapMark')['uid'] == 'quest_20001_1'
        assert pr.d['pilot']['credits'] == credits + 12000 and pr.ammo('ammunition_rocket_r-310') == r310 + 100
        assert len(pr.config()['generators']) == gens + 1 and 'equipment_generator_speed_g3n-3310' in pr.d['equipment']['generators']
        legs = [f['message'] for f in sock.all(i, 'LegacyModule')]
        assert '0|LM|ST|CRE|12000|%d' % pr.d['pilot']['credits'] in legs and '0|LM|ST|ROK|ammunition_rocket_r-310|100' in legs, legs
        assert 'HangarShipEquipmentCommand' in sock.names(i) and 'AttributeShipSpeedUpdateCommand' in sock.names(i)

        # 20003: sequential (collect ore -> sell -> return); refinery marker; cancel
        pr.d['quests']['done'].append(20002)
        i = len(sock.msgs)
        req('QuestAcceptRequest', questId=20003)
        assert sock.first(i, 'QuestInitializationCommand')['quest']['id'] == 20003
        i = len(sock.msgs)
        s.send(s.quest.event('loot', loot='resource_ore_prometium', amount=10, map=5))
        u = updates(sock, i)
        assert (2000301, 10, False, True) in u and (2000302, 0, True, False) in u, u
        assert sock.first(i, 'CreateMinimapMark')['uid'] == 'quest_20003_2'                  # rafineri
        i = len(sock.msgs)
        s.send(s.quest.event('sell', ore=1, amount=10, map=5))                                 # Endurium: not counted
        assert not updates(sock, i)
        s.send(s.quest.event('sell', ore=0, amount=10, map=5))
        u = updates(sock, i)
        assert (2000302, 10, False, True) in u and (2000303, 0, True, False) in u, u
        i = len(sock.msgs)
        req('QuestCancelRequest', questId=20003)
        assert [f['uid'] for f in sock.all(i, 'RemoveMinimapMark')] == ['quest_20003_1'] and sock.first(i, 'QuestCancelledCommand') == {'id': 20003}
        assert status(sock.last(i, 'QuestListCommand'), 20003)[0] == G.NOT_STARTED

        # map condition (ON_MAP: "own X-3" -> 2-3 for EIC) and map visit, PvP
        g = s.quest

        def pick(pred):
            return next(q for q, v in sorted(G.QUESTS.items()) if v.get('company', 2) == 2 and pred(list(G.conditions(v['root']))))
        onmap = pick(lambda cs: any(c['type'] == G.KILL_NPC and c['subConditions'] and c['subConditions'][0]['matches'] == ['@own X-3']
                                     for c in cs))
        visit = pick(lambda cs: cs[0]['type'] == G.VISIT_MAP and not cs[0]['subConditions'])     # a destination with coordinates counts with the position tick
        pvp = pick(lambda cs: cs[0]['type'] == G.KILL_PLAYERS and cs[0]['matches'] == ['0', '0'])
        pr.d['pilot']['level'] = 30
        for q in (onmap, visit, pvp):
            pr.d['quests']['done'] += G.QUESTS[q]['previous']
        assert len(pr.d['quests']['active']) == 0
        for q in (onmap, visit, pvp):
            i = len(sock.msgs)
            req('QuestAcceptRequest', questId=q)
            assert sock.first(i, 'QuestInitializationCommand'), q
        c = next(c for c in G.conditions(G.QUESTS[onmap]['root']) if c['type'] == G.KILL_NPC)
        npc = int(c['matches'][0])
        d = g.definition(onmap)
        sub = next(x for x in G.conditions(d['rootCase']) if x['id'] == c['id'])['subConditions'][0]
        assert sub['type'] == 77 and sub['matches'] == ['7'], sub                                # 2-3
        assert not any(u[0] == c['id'] for u in [(x[1]['questConditionId'],) for x in g.event('kill', npc=npc, map=5) if x[0] == 'QuestConditionUpdateCommand'])
        assert any(m[0] == 'QuestConditionUpdateCommand' and m[1]['questConditionId'] == c['id'] for m in g.event('kill', npc=npc, map=7))
        vc = next(G.conditions(G.QUESTS[visit]['root']))
        target = int(g.resolve(vc['matches'])[0])
        assert any(m[0] == 'QuestConditionUpdateCommand' and m[1]['questConditionId'] == vc['id'] for m in g.event('map', map=target))
        pc = next(G.conditions(G.QUESTS[pvp]['root']))
        assert not g.event('kill_player', faction=2, ship=10, map=5)                             # its own company does not count
        assert any(m[0] == 'QuestConditionUpdateCommand' and m[1]['questConditionId'] == pc['id'] for m in g.event('kill_player', faction=1, ship=10, map=5))
        # at most 5 missions: each acceptance reduces the free slots, at 0 when full (the client closes accepting) and the request is turned back
        extra = [q for q in sorted(G.QUESTS) if g.status(q)[0] == G.NOT_STARTED]
        while len(pr.d['quests']['active']) < 5:
            i = len(sock.msgs)
            req('QuestAcceptRequest', questId=extra.pop(0))
            assert sock.last(i, 'QuestListCommand')['maxQuests'] == 5 - len(pr.d['quests']['active'])
        i = len(sock.msgs)
        req('QuestAcceptRequest', questId=extra.pop(0))
        # (the world's per-second position tick may interleave the update of "stay" conditions: only the accept reply is looked at)
        assert len(pr.d['quests']['active']) == 5 and sock.names(i).count('QuestListCommand') == 1 and             'QuestInitializationCommand' not in sock.names(i)
        assert sock.last(i, 'QuestListCommand')['maxQuests'] == 0
        # cancelling frees a slot
        i = len(sock.msgs)
        req('QuestCancelRequest', questId=onmap)
        assert sock.last(i, 'QuestListCommand')['maxQuests'] == 1
        req('QuestAcceptRequest', questId=onmap)
        assert len(pr.d['quests']['active']) == 5 and g.free_slots() == 0
        # panel setting: limit 7 -> 2 free; when lowered to 3 the running missions stay, free slots 0
        tmp_settings = os.path.join(TMP, 'settings.json')
        try:
            SET.write(tmp_settings, {'max_quests': 7})
            SET.configure(path=tmp_settings)
            assert g.list_cmd()[1]['maxQuests'] == 2
            SET.write(tmp_settings, {'max_quests': 3})
            SET.configure(path=tmp_settings)
            i = len(sock.msgs)
            req('QuestAcceptRequest', questId=extra.pop(0))
            assert len(pr.d['quests']['active']) == 5 and sock.last(i, 'QuestListCommand')['maxQuests'] == 0
            SET.write(tmp_settings, {'max_quests': 12})
            SET.configure(path=tmp_settings)
            assert SET.get('max_quests') == 12 and g.free_slots() == 7              # the recommended maximum (10) is exceeded by hand
            SET.write(tmp_settings, {'max_quests': 999})
            SET.configure(path=tmp_settings)
            assert SET.get('max_quests') == 100                                     # clipped at the safety limit
        finally:
            SET.configure(path=False)
    finally:
        if s.world:
            s.world.stop()
    print('OK: missions and list at login, quest giver, 20000/20001 completion and rewards, 20003 sequential + cancel, map condition, '
          'map visit, PvP condition, at most 5 missions (free slots, setting); %d missions (%d messages)' % (len(G.QUESTS), len(sock.msgs)))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
