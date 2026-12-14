"""Intent and language in bot chat (player report 2026-10-30, chat read from the client):
- "niye eic katılmıyorsun gelsene" is not a call for help (bots used to run into a 2-1 battle); "2-1e gelsene" is a follow; "2-3te ... yardım"
  is help; Turkish suffixed map names ("2-1e", "1-4de") are recognized;
- on a help call without a map, bots go only if the player is really under attack;
- an English line from a Turkish-speaking bot is caught by the filter (llm.is_english), Turkish and slang lines pass.
Usage: python -I test_bot_chat_intent.py
"""
import os, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix='oo_bot_chat_intent_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
import community as TP                    # noqa: E402
from bot import personality as PS            # noqa: E402
from bot import speech as SPC            # noqa: E402
from bot import llm as L                 # noqa: E402
from bot import manager as MGR           # noqa: E402


def intents():
    for m, expected in (('selam niye eic katılmıyorsun gelsene', ('greeting', None)), ('gelsene', (None, None)),
                        ('2-1e gelsene', ('followup', '2-1')), ('gelir misin 1-3e', ('followup', '1-3')), ('gel 2-3', ('followup', '2-3')),
                        ('2-3te vru kamp yapıyor yardım edin', ('assist', '2-3')), ('imdat 1-4de kampa düştüm', ('assist', '1-4')),
                        ('help 2-2', ('assist', '2-2')), ('come to 2-3', ('followup', '2-3')), ('4-4de boss var', (None, '4-4'))):
        assert SPC.intent(m) == expected, (m, SPC.intent(m), expected)
    print('intent: gelsene, suffixed map names, help and follow: OK')


def help_without_map():
    package = dict(name='n', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(3, 20, (0, 1, 0), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    for b in y.bots:
        b.online = True
        b.traits['helpfulness'] = 0.98

    class W:
        running, last_hurt = True, 0.0

    w = W()
    k = TP.Person(type('P', (), {'d': {'position': {'mapId': 5}, 'pilot': {'userName': 'Kaan'}}, 'user_id': 1})(),
                type('O', (), {'world': w})())
    TP.find = lambda name=None, uid=None: k
    who = {'userId': 'Kaan', 'factionId': '2'}
    now = time.time()
    assert y.help_call('Kaan', who, None, y.bots, 'company', now, required=True, silent=True) == [], 'they went while there was no attack'
    w.last_hurt = now - 10
    assert y.help_call('Kaan', who, None, y.bots, 'company', now, required=True, silent=True), 'they did not go while under attack'
    assert y.help_call('Kaan', who, '2-1', y.bots[5:], 'company', now, required=True, silent=True), 'they did not go to the call with a map'
    print('help call without a map: only while under attack: OK')


def room_context():
    package = dict(name='o', mode='advanced', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(8, 12, (1, 1, 1), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    y.now = time.time()
    y.incoming_chat('/room/faction/2/', 'geldim ne kaçırdım', {'userId': 'Kaan', 'factionId': '2'})
    mmo = next(b for b in y.bots if b.company == 1)
    mmo.online = True
    y.history.append((y.now, mmo.name, 'company', 'streuner avlıyorum', '/room/faction/1/'))
    mmo_bag = L.chat_history(y, 'company', route='/room/faction/1/')
    eic_bag = L.chat_history(y, 'company', route='/room/faction/2/')
    assert 'geldim' not in mmo_bag and 'streuner' in mmo_bag and 'geldim' in eic_bag and 'streuner' not in eic_bag, (mmo_bag, eic_bag)
    print('company channel context is separate per company: OK')


def lang():
    for m, d, ing in (('on my way to 2-1, save me a target', 'tr', True), ('eic all the way, heading to 2-1 now', 'tr', True),
                      ('eic tabii ki, 2-1e gelyrm şimdi', 'tr', False), ('gg ez', 'tr', False), ('inv pls', 'tr', False),
                      ('valla bi cay koyup film acicam', 'tr', False), ('adam hakli, kargo dolduysa pazar seni bekliyo', 'tr', False),
                      ('ich bin auf dem weg, was machst du', 'de', False), ('vamos a 2-1 ahora', 'es', False),
                      ('on my way to 2-1', 'en', False)):
        assert L.is_english(m, d) == ing, (m, d)
    print('language: the English line of a Turkish bot is caught, Turkish and slang pass: OK')


def questions():
    for m, kind in (('en iyi lazer hangisi', 'question_game'), ('hangi gemiyi alayım', 'question_game'), ('goliath almaya değer mi', 'question_game'),
                   ('kaç yaşındasın', 'question_personal'), ('kaçıyorum vru geldi', 'phrase'), ('çay demledim film açtım', 'phrase')):
        assert L.message_kind(m) == kind, (m, L.message_kind(m), kind)
    print('Turkish questions and game words (with suffixes): OK')


def greeting_and_agent():
    package = dict(name='s', mode='advanced', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(4, 6, (0, 1, 0), 'tr'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    b = y.bots[0]
    b.online = True
    L.MULTILINGUAL = True
    br = L.Brain.__new__(L.Brain)
    br.y, br.muted = y, []
    y.now = time.time()
    assert br._text(b, 'selam millet! 2-2de streuner avliyorum').startswith('selam')
    y.history.append((y.now, b.name, 'company', 'selam millet! 2-2de streuner avliyorum'))
    assert br._text(b, 'selam millet! gorev bitti biraz avlanayim') == 'gorev bitti biraz avlanayim'
    # does not announce the same level twice; says it again to whoever asks its level
    b.k['level'] = 2
    assert br._text(b, 'lv2 oldum sonunda phoenix daha iyi') == ''              # the first levels are not announced
    assert br._text(b, 'level 2yim daha yeniyim', echo='kaçıncı levelsin') != ''
    b.k['level'] = 9
    assert br._text(b, 'lv9 oldum sonunda, piranha geliyor')
    assert br._text(b, 'Level 9 oldum, siz hala 2-3te misiniz') == ''
    assert L._ONE_WORD.match('gg') and L._ONE_WORD.match('lol') and not L._ONE_WORD.match('gg wp kaan')
    # agent: no second whisper to the same person without waiting for a reply
    from bot import agent as AGT
    br._spoke = lambda *a: None
    r1 = AGT.run(br, y, b, 'whisper', {'name': 'Kaan', 'text': 'kargoyu bosaltip gelyrm'})
    r2 = AGT.run(br, y, b, 'whisper', {'name': 'Kaan', 'text': 'geliyorum 2-1de bekle'})
    assert r1.startswith('ok') and r2.startswith('failed'), (r1, r2)
    y.history.append((y.now + 1, 'Kaan', 'whisper:' + b.name, 'tamam bekliyorum'))
    y.now += 5
    assert AGT.run(br, y, b, 'whisper', {'name': 'Kaan', 'text': 'geldim 2-1deyim nerdesin'}).startswith('ok')
    print('no repeated greeting, level announced once, the agent does not send a second whisper without waiting for a reply: OK')


if __name__ == '__main__':
    intents()
    questions()
    greeting_and_agent()
    help_without_map()
    room_context()
    lang()
    print('OK: intent and language in bot chat')
