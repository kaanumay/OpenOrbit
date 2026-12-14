"""Bot detail and editing (bot/edit.py, panel/bots.bot_detail/edit_bot, panel_channel /bot/detail, /bot/edit):
- game closed: the view (profile, hangar, power, cargo, memory, memories, impression, ledger); edits go to the state file (EP -> level,
  credits, honor, map, ship, items, ammunition, cargo, quest, mood, relation, memory, impression, ledger, reminder, savings) and the
  personality to the pack file; after the game reopens everything is on the bot; an invalid value (unknown item, out of range)
  changes nothing; a bot that never appeared in the game is edited by personality only;
- game open: applied to the live bot at once (mood object, equipment cache); an online bot's map does not change.
No real save is used (temporary folder). Usage: python -I test_bot_edit.py
"""
import json, os, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='oo_bot_edit_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
SERVER = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, SERVER)
sys.path.insert(0, os.path.join(SERVER, 'panel'))
from bot import memories as MEM               # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import manager as MGR           # noqa: E402
import bots as BT                      # noqa: E402
import panel_channel as PCH                # noqa: E402

PID = 'layout'


def manager():
    package = json.load(open(BT._route(PID), encoding='utf8'))
    y = MGR.Manager(package, BT.state_path(PID), log=lambda *x: None)
    return y


def main():
    package = dict(name='Düzen', mode='normal', progression='jumpstart', lang='tr', company_distribution=[1, 1, 1],
                 settings=BT.clean_settings({'signup_sec': 0, 'catchup_hours': 0, 'jumpstart_hours': 40}), roster=PS.generate_roster(4, 12, (1, 1, 1), 'tr'))
    os.makedirs(os.path.dirname(BT._route(PID)), exist_ok=True)
    json.dump(package, open(BT._route(PID), 'w', encoding='utf8'), ensure_ascii=False)
    y = manager()
    b = y.bots[0]
    now = time.time()
    MEM.add(b, 'Kaan', 'Kaan helped me on 2-3', 'assist', 0.6, 2, now)
    MEM.add(b, 'Kaan', 'Kaan insulted me', 'insult', -0.4, 1, now - 60)
    MEM.write_impression(b, 'Kaan', 'nice guy', now)
    b.memory.event('Kaan', 'helped_me', now)
    b.k['ledger'] = [{'text': 'save for goliath', 't': now}]
    b.k['reminder'] = [{'due': now + 600, 'text': 'check cargo'}]
    b.k['savings'] = 'ship_goliath'
    b.k['cargo'] = {'0': 40, '1': 10}
    y.save(now)
    no = b.k['no']

    # view
    v = BT.bot_detail(PID, no)
    assert v['exists'] and v['name'] == b.name and v['profile']['level'] == b.level and v['gear']['ship'] == b.k['gear']['ship']
    assert v['power']['power'] > 0 and v['slot']['laser'] >= 1 and v['cargo'] == {'PROMETIUM': 40, 'ENDURIUM': 10}
    assert [a['summary'] for a in v['memories']] == ['Kaan helped me on 2-3', 'Kaan insulted me']
    assert v['impression'][0]['text'] == 'nice guy' and v['ledger'] == ['save for goliath'] and v['savings'] == 'ship_goliath'
    assert v['relations'][0]['name'] == 'Kaan' and len(v['traits']) == 10
    multiplier = BT.edit_catalog()
    assert any(g['loot'] == 'ship_goliath' for g in multiplier['ships']) and not any(g['loot'] == 'ship_a-elite' for g in multiplier['ships'])
    # the extra's count is the remaining right: when the panel adds it, it fits with the full right (JP-01 10, HM-7 100; 1 for one without a right)
    right = {x['loot']: x['right'] for x in multiplier['extras']}
    assert right['equipment_extra_cpu_jp-01'] == 10 and right['equipment_extra_hmd-07'] == 100 and right['equipment_extra_cpu_rok-t01'] == 1
    print('view and catalog: ok')

    # invalid: nothing changes
    for value, message in (({'credits': 5, 'gear': {'laser': {'equipment_weapon_laser_missing': 1}}}, 'Bilinmeyen eşya'),
                       ({'credits': -5}, 'sınırların dışında'), ({'traits': {'aggression': 2}}, 'sınırların dışında'),
                       ({'memory_log': {'yok|x': 'a'}}, 'Bulunamadı')):
        try:
            BT.edit_bot(PID, no, value)
            raise SystemExit('invalid value accepted: %r' % value)
        except BT.BotError as e:
            assert message in str(e), (value, e)
    assert BT.bot_detail(PID, no)['profile']['credits'] == v['profile']['credits']
    print('validation: ok')

    # edit (game closed)
    memory1, memory2 = v['memories'][0]['id'], v['memories'][1]['id']
    value = {'ep': 2560000, 'credits': 1234567, 'uridium': 4321, 'honor': 999, 'map': 6, 'ship': 'ship_goliath', 'ammunition': 'ammunition_laser_mcb-25',
           'gear': {'laser': {'equipment_weapon_laser_lf-3': 15}, 'drone': {'drone_iris': 4}},
           'stock': {'ammunition_laser_mcb-25': 50000, 'ammunition_rocket_plt-2026': 300}, 'empty_cargo': True,
           'traits': {'aggression': 0.9, 'ambition': 0.1}, 'mood': {'anger': 0.8, 'morale': 0.2},
           'relation': {'kaan': -0.5}, 'memory_log': {memory1: 'Kaan saved me on 2-3'}, 'delete_memory': [memory2], 'impression': {'kaan': 'great teammate'},
           'ledger': ['buy goliath', 'reach level 15'], 'clear_reminder': True, 'clear_savings': True}
    v = BT.edit_bot(PID, no, value)
    p = v['profile']
    assert p['ep'] == 2560000 and p['level'] == 10 and p['credits'] == 1234567 and p['uridium'] == 4321 and p['honor'] == 999 and p['map'] == 6
    assert v['gear']['ship'] == 'ship_goliath' and v['gear']['laser'] == {'equipment_weapon_laser_lf-3': 15} and v['gear']['drone'] == {'drone_iris': 4}
    assert v['gear']['ammunition'] == 'ammunition_laser_mcb-25' and v['stock']['ammunition_rocket_plt-2026'] == 300 and v['cargo'] == {}
    assert v['power']['power'] > 10 * BT.bot_detail(PID, y.bots[1].k['no'])['power']['power'] / 10      # Goliath + 15 LF-3 is strong
    assert v['traits']['aggression'] == 0.9 and v['mood']['anger'] == 0.8 and v['relations'][0]['d'] == -0.5
    assert [a['summary'] for a in v['memories']] == ['Kaan saved me on 2-3'] and v['impression'][0]['text'] == 'great teammate'
    assert v['ledger'] == ['buy goliath', 'reach level 15'] and v['reminder'] == [] and v['savings'] is None
    pk = json.load(open(BT._route(PID), encoding='utf8'))
    assert next(x for x in pk['roster'] if x['no'] == no)['personality']['traits']['aggression'] == 0.9    # personality is in the pack
    print('editing (game closed): ok')

    # after the game reopens everything is on the bot
    y2 = manager()
    b2 = next(x for x in y2.bots if x.k['no'] == no)
    # (>=: a mode run that was under way when the pack was saved pays out at this start, on top of the edited credits)
    assert b2.level == 10 and 1234567 <= b2.k['credits'] < 1334567 and b2.k['gear']['ship'] == 'ship_goliath' and b2.o('aggression') == 0.9
    assert abs(b2.mood['anger'] - 0.8) < 0.01 and b2.memory.relation('Kaan', time.time()) < -0.4 and b2.value()['power'] > 50
    print('reopen: ok')

    # a bot that never appeared in the game: personality only
    d = json.load(open(BT.state_path(PID), encoding='utf8'))
    last = y2.bots[-1].k['no']
    d['bots'].pop(str(last))
    json.dump(d, open(BT.state_path(PID), 'w', encoding='utf8'))
    v = BT.bot_detail(PID, last)
    assert not v['exists'] and 'profile' not in v
    assert BT.edit_bot(PID, last, {'traits': {'patience': 0.05}})['traits']['patience'] == 0.05
    try:
        BT.edit_bot(PID, last, {'credits': 10})
        raise SystemExit('credits of a bot that never appeared were edited')
    except BT.BotError as e:
        assert 'henüz oyunda görünmedi' in str(e)
    print('bot that never appeared: ok')

    # game open: to the live bot (panel channel)
    MGR.ACTIVE = y2
    b2.online = True
    v = PCH.bot_detail(None, {'no': no})
    assert v['online'] and v['profile']['credits'] == b2.k['credits']
    b2.value()
    v = PCH.edit_bot(None, {'no': no, 'changes': {'mood': {'morale': 0.95}, 'gear': {'laser': {'equipment_weapon_laser_lf-1': 1}}, 'credits': 7}})
    assert abs(b2.mood['morale'] - 0.95) < 0.01 and b2.k['credits'] == 7 and b2._value is None and v['power']['power'] < 50
    assert abs(b2.save()['mood']['morale'] - 0.95) < 0.01                  # still there when the object is written back to the dict
    r = PCH.edit_bot(None, {'no': no, 'changes': {'map': 3}})
    assert r == {'error': 'online', 'area': 'map'} and b2.k['map'] == 6
    print('live editing: ok')
    print('OK: bot detail and editing')


if __name__ == '__main__':
    main()
