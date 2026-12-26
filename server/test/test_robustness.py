"""Robustness test (E1, 2026-10-22 gap scan; no client): the error of a request or world step does not stop the session or the world
(stack trace to the log), a message that cannot be encoded is skipped, a list over 255 and an int that does not fit 32 bits, the shop tab's
255 limit, the profile save retry, the calendar's two-week conversion and "yesterday", the Season Pass events' threads, the mailbox limit,
a non-payment request on 443, the Battle Pass key not going before the login bundle, the web server's 404. No real profile is used.

Usage: python -I test_robustness.py
"""
import datetime, json, os, sys, tempfile, threading, time, types, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_robustness_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests independent of the date: --event=none does not switch off the day-bound weeklies (gg_weekend_* ...); for the current moment only forced, yearly and every-day events are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are independent of the date)
import world                  # noqa: E402
import legacy_protocol as EP    # noqa: E402
import payment as PAY            # noqa: E402
import mail as ML            # noqa: E402
import player_profile as PRF          # noqa: E402
import battle_pass as BPS    # noqa: E402
import season as SE            # noqa: E402
from player_profile import Profile     # noqa: E402


def gs_log():
    p = os.path.join(TMP, 'gs.log')
    return open(p, encoding='utf8').read() if os.path.exists(p) else ''


def ts(s):
    return datetime.datetime.fromisoformat(s).timestamp()


class FakeSock:
    """The incoming bytes in order from recv (it may also be an exception), the outgoing ones are decoded with protocol.py."""

    def __init__(self, incoming=()):
        self.fr = P.Framer(client_side=False)
        self.msgs = []
        self.incoming = list(incoming)

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))

    def recv(self, n):
        if not self.incoming:
            return b''
        x = self.incoming.pop(0)
        if isinstance(x, BaseException):
            raise x
        return x

    def shutdown(self, how):
        pass

    def close(self):
        pass

    def names(self, i=0):
        return [n for n, f in self.msgs[i:]]


def session(pr):
    # a request's error does not drop the session: the next request is processed, the stack trace goes to gs.log; a connection dropped by the client is not an "error"
    frame = lambda name: P.frame(P.encode_message(name, {}))
    sock = FakeSock([frame('ReadyRequest') + frame('ReadyRequest'), ConnectionResetError(10054, 'connection lost')])
    s = game.Session(sock, ('test', 0))
    seen = []

    def on_packet(name, mid, f, err):
        seen.append(name)
        if len(seen) == 1:
            raise KeyError('trial')
    s.on_packet = on_packet
    s.run()
    log = gs_log()
    assert seen == ['ReadyRequest', 'ReadyRequest'], seen
    assert 'request error (ReadyRequest)' in log and 'Traceback' in log and "KeyError: 'trial'" in log, log[-800:]
    assert 'connection closed: ConnectionResetError' in log and 'disconnect' in log and '\nerror' not in log

    # a message that cannot be encoded is logged by name and skipped, the others go; the list counter's limit with the field name
    n, t = s.shop.shop_list('extras')
    over = dict(t, itemList=t['itemList'][:1] * 256)
    try:
        P.encode_message(n, over)
        assert False, '256 items with a byte counter must not be encodable'
    except P.EncodeError as e:
        assert 'itemList' in str(e) and '256' in str(e), e
    out = game.encode([EP.legacy('0|l'), (n, over), EP.legacy('0|l')])
    assert len(P.Framer(client_side=False).feed(out)) == 2
    assert 'could not encode, not sent: ShopItemListCommand' in gs_log()

    # a shop tab does not show more than 255 products (more cannot be encoded, the tab would never open); all tabs are encoded
    lst = s.shop.lists['extras']
    s.shop.lists['extras'] = dict(lst, itemList=list(lst['itemList']) + t['itemList'][:1] * 300)
    n2, t2 = s.shop.shop_list('extras')
    assert len(t2['itemList']) == 255
    P.encode_message(n2, t2)
    s.shop.lists['extras'] = lst
    for cat in s.shop.lists:
        r = s.shop.shop_list(cat)
        if r:
            P.encode_message(*r)

    # 443: if the last opened window is vouchers the shop does not open, the voucher text is written
    pw = PAY.Windows()
    pw.opened('battle_pass', 100)
    pw.opened('vouchers', 200)
    assert pw.offline(300) == PAY.OFFLINE['vouchers'] and pw.guess(300) == 'battle_pass'
    pw.opened('battle_pass', 250)
    assert pw.offline(300) is None
    s.windows.opened('vouchers')
    PAY.OWN_OPEN_SEC = 0                                  # the payment click is synchronous (no cart wait)
    i = len(sock.msgs)
    s.payment_click()
    got = sock.msgs[i:]
    assert [n for n, f in got] == ['MessageCommand'], got
    assert got[0][1]['messageModule']['message']['baseKey'] == PAY.OFFLINE['vouchers']
    s.windows.opened('battle_pass')
    i = len(sock.msgs)
    s.payment_click()
    assert 'ExpeditionBuyTicketCommand' in sock.names(i)                         # payment button: the shop

    # Battle Pass: the number of keys the client knows is the profile's from the start (the first event does not send an update before the login bundle)
    assert BPS.BattlePass(pr).keys_sent == pr.resource(BPS.KEY)


def encoding():
    # an int that does not fit 32 bits is clipped to the limit and reported (it used to silently turn negative)
    warn = []
    P.warning = warn.append
    dec = lambda pts: P.decode_message(P.encode_message('SeasonPointsInfoCommand', {'points': pts}))[2]['points']
    try:
        assert dec(3000000000) == 2 ** 31 - 1 and warn and 'points' in warn[0], warn
    finally:
        P.warning = None
    assert dec(-5) == -5 and dec(2 ** 31 - 1) == 2 ** 31 - 1
    # the old protocol's gain row (the client reads SafeInt)
    assert EP.legacy('0|LM|ST|CRE|3000000000|5000000000')[1]['message'] == '0|LM|ST|CRE|2147483647|5000000000'
    assert EP.legacy('0|LM|ST|URI|10|20')[1]['message'] == '0|LM|ST|URI|10|20'


def world_loop(pr):
    # a step's error does not stop the world (the same error is written once per 60 s); a timer's error does not drop the others
    logs = []
    w = world.World(pr, lambda m: None, logs.append, 6, None)
    w.start()
    try:
        ran = []

        def bad(now):
            raise ValueError('step trial')
        with w.lock:
            w.view_tick = bad
            w.later(0, lambda: 1 / 0)
            w.later(0, lambda: ran.append(1))
        n0 = w.perf.step
        time.sleep(1.0)
        assert ran == [1] and w.running and w.perf.step > n0 + 3                    # the loop continues
        errs = [x for x in logs if 'world step error' in x]
        assert len(errs) == 1 and 'ValueError: step trial' in errs[0], errs
        assert any('world timer error' in x and 'ZeroDivisionError' in x for x in logs), logs
    finally:
        w.stop()
    # "same time yesterday": the calendar day (also at the start of a month)
    assert world.World.slot_time('23:30', ts('2026-10-22 01:00')) == ts('2026-10-21 23:30')
    assert world.World.slot_time('00:30', ts('2026-10-22 01:00')) == ts('2026-10-22 00:30')
    assert world.World.slot_time('23:30', ts('2026-11-01 01:00')) == ts('2026-10-31 23:30')


def profile_save(pr):
    # if the dictionary changes during encoding ("dictionary changed size during iteration") the save retries
    real, calls = PRF.json.dumps, []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError('dictionary changed size during iteration')
        return real(*a, **k)
    PRF.json.dumps = flaky
    try:
        pr.dirty = True
        pr.save()
    finally:
        PRF.json.dumps = real
    assert len(calls) == 2 and not pr.dirty
    assert json.load(open(pr.path, encoding='utf8'))['pilot']['userId'] == pr.user_id
    # a save error does not drop the session (map change, exit, the 10 s save): it is written to the log
    pr.save = lambda force=False: (_ for _ in ()).throw(PermissionError(13, 'locked'))
    try:
        game.save_profile()
    finally:
        del pr.save
    assert 'profile could not be saved: PermissionError' in gs_log()


def calendar():
    # "every two weeks" from a fixed Monday: the conversion is not broken at the end of a 53-week year either (the ISO parity was closing two Fridays)
    CAL.EVENTS['_test'] = {'days': [4], 'week_cycle': [2, 0]}
    try:
        on = [CAL.period('_test', ts(d + ' 12:00')) is not None for d in ('2026-12-25', '2027-01-01', '2027-01-08', '2027-01-15')]
    finally:
        del CAL.EVENTS['_test']
    assert on == [True, False, True, False], on


def season_events():
    # a nested event is blocked only in the same thread; another thread's (world / session) event is not dropped
    season = SE.Season(types.SimpleNamespace(d={'season': True}))
    season._event = lambda kind, kw: ['ok']
    season.local.busy = True
    assert season.event('kill') == []
    res = []
    t = threading.Thread(target=lambda: res.append(season.event('kill')))
    t.start()
    t.join()
    assert res == [['ok']], res
    season.local.busy = False
    assert season.event('kill') == ['ok']


def mailer(pr):
    # the box does not grow without limit: the oldest are deleted, those whose attachment is not taken stay
    po = ML.Mail(pr)
    po.add(ML.INFO, 'attached', 'x', attachments=[('currency_credits', 5)])
    for k in range(ML.BOX_LIMIT + 20):
        po.add(ML.USER, 'subject %d' % k, 'x')
    incoming = pr.d['mailer']['incoming']
    assert len(incoming) == ML.BOX_LIMIT + 1 and incoming[-1]['subject'] == 'attached' and incoming[0]['subject'] == 'subject %d' % (ML.BOX_LIMIT + 19)


def web():
    # an unknown request is 404, not an empty 200; the client's endpoints 200; a dropped connection is a single line in errors.log
    web_tmp = os.path.join(TMP, 'web')
    argv, sys.argv = sys.argv, ['web.py', web_tmp]
    import web as WEB
    sys.argv = argv
    srv = WEB.Server(('127.0.0.1', 0), WEB.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % srv.server_address[1]
    WEB.CDN_DIR = os.path.join(web_tmp, 'cdn')
    calls = []

    class Body:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def read(self):
            return b'png'

    def fake_open(req, timeout=None):                   # official CDN: only do_img/new/exists.png exists
        calls.append(req.full_url)
        if not req.full_url.endswith('/do_img/new/exists.png'):
            raise urllib.error.HTTPError(req.full_url, 404, 'none', {}, None)
        return Body()
    WEB.urlopen = fake_open
    try:
        try:
            urllib.request.urlopen(base + '/unityApi/missing.php', timeout=5)
            assert False, 'an unknown request must be 404'
        except urllib.error.HTTPError as e:
            assert e.code == 404
        assert urllib.request.urlopen(base + '/unityApi/agent.php', data=b'x', timeout=5).status == 200
        # the game's image is not in the repository: on first request it is downloaded from the official CDN and stored, then served locally
        for _ in range(2):
            r = urllib.request.urlopen(base + '/do_img/new/exists.png', timeout=5)
            assert r.status == 200 and r.read() == b'png' and r.headers['Content-Type'] == 'image/png'
        assert calls == [WEB.CDN_OFFICIAL + 'do_img/new/exists.png']
        assert open(os.path.join(WEB.CDN_DIR, 'do_img', 'new', 'exists.png'), 'rb').read() == b'png'
        for path in ('/do_img/new/missing.png', '/do_img/new/missing.png', '/xml/missing.xml'):    # one that cannot be downloaded is not retried; non-do_img is not requested
            try:
                urllib.request.urlopen(base + path, timeout=5)
                assert False, path
            except urllib.error.HTTPError as e:
                assert e.code == 404
        assert calls[1:] == [WEB.CDN_OFFICIAL + 'do_img/new/missing.png'], calls
    finally:
        srv.shutdown()
        srv.server_close()
    assert '/unityApi/missing.php' in open(os.path.join(web_tmp, 'unknown.log'), encoding='utf8').read()
    try:
        raise ConnectionResetError(10054, 'connection lost')
    except ConnectionResetError:
        srv.handle_error(None, ('127.0.0.1', 5))
    assert 'ConnectionResetError' in open(os.path.join(web_tmp, 'errors.log'), encoding='utf8').read()


def main():
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=18500, y=2000)
    game.PROFILE = pr
    encoding()
    session(pr)
    world_loop(pr)
    profile_save(pr)
    calendar()
    season_events()
    mailer(pr)
    web()
    print('OK: error isolation in request and world step, unencodable message, list and int limits, shop tab limit, '
          'non-payment request on 443, Battle Pass key, profile save, calendar, Season Pass events, mailbox, web 404')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
