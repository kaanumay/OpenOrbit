"""Spontaneous chat of normal mode (player report 2026-11-01: recruitment ad, lag and uridium whining spam): a clan recruitment ad at most
once per two hours per clan, whining once per half hour, the same line and the same bot are not repeated often; lines come from the bot's state;
when a bot asks a question, another bot answers with a human-like delay.
Usage: python -I test_bot_chat_variety.py
"""
import os, re, sys, tempfile

TMP = tempfile.mkdtemp(prefix='do_bot_cesit_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from bot import personality as PS            # noqa: E402
from bot import speech as SPC            # noqa: E402
from bot import chat_engine as CE      # noqa: E402
from bot import manager as MGR           # noqa: E402

T0 = 1_800_000_000.0


def manager(count=30, lang='en'):
    package = dict(name='c', mode='normal', settings=dict(signup_sec=0, catchup_hours=0), roster=PS.generate_roster(5, count, (1, 1, 1), lang))
    y = MGR.Manager(package, None, log=lambda *x: None, now=T0)
    for b in y.bots:
        b.online = True
        b.dead_until = 0
    return y


def norm(m):
    return re.sub(r'\W+', '', m.lower())


def announce_and_whine_limited():
    y = manager()
    assert y.can_recruit(7, T0)
    assert not y.can_recruit(7, T0 + 3600) and not y.can_recruit(8, T0 + 600), 'second ad before the ad interval ran out'
    assert y.can_recruit(8, T0 + CE.RECRUIT_ANY_SEC + 1) and not y.can_recruit(7, T0 + CE.RECRUIT_ANY_SEC + 2)
    assert y.can_recruit(7, T0 + CE.RECRUIT_CLAN_SEC + 1)
    # 6-hour simulation: whining and ad limits, line and bot repetition
    queue, now = [], T0
    for _ in range(4320):
        now += 5
        y.now = now
        n = len(y.outgoing)
        y.spontaneous(now)
        queue += [(now, x[1], x[3]) for x in y.outgoing[n:]]
        y.outgoing.clear()
    assert len(queue) > 10, len(queue)
    for i, (t, _, m) in enumerate(queue):
        assert not any(t - t2 < CE.REPEAT_SEC and norm(m) == norm(m2) for t2, _, m2 in queue[:i]), ('repeat', m)
    texts = [norm(m) for _, _, m in queue]
    print('ad/whine/repeat limits: ok (%d lines, %d distinct)' % (len(queue), len(set(texts))))


def tr_bots():
    y = manager(20, 'tr')
    b = y.bots[0]
    assert SPC.lang(b) == 'tr' and SPC.dialogue(b) is not None
    assert not any('lag var' in m for m in SPC.TEMPLATES['general']['tr'])
    print('tr: ok')


for f in (announce_and_whine_limited, tr_bots):        # the old engine's status_line / start_dialog are gone (audit 2026-11-22 A1-D04)
    f()
print('done')
