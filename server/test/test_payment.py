"""Payment buttons -> in-game shop test (user 2026-10-18; no client, payment.py):
- when the client's payment request (127.0.0.1:443) connects the listener closes the connection and reports the click once (TLS attempts count as one);
  the connecting process is found in the report (payment.connecting_pid); a connection of another program (probing the port, plain HTTP, silence,
  TLS for a host name or none) is not a click, and a silent one does not hold up a click;
- the session opens the shop on Extras (ExpeditionBuyTicketCommand result False) and writes the product of the last opened window with its price
  (Battle Pass 200,000 U, Voyagers VIP ...); a generic text for an unknown window;
- the "Buy now" requests of the O7 windows also open the shop.
The commands sent are encoded with protocol.py. The real profile is not used.
Usage: python -I test_payment.py
"""
import json, os, socket, ssl, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_payment_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import settings as SET             # noqa: E402
import shop as SHP           # noqa: E402
import payment as PAY            # noqa: E402
import stores as STO        # noqa: E402
from player_profile import Profile     # noqa: E402

SET.configure(path=False)


def rt(n, f):
    mid, name, out, left, err = P.decode_message(P.encode_message(n, f))
    assert not err and not left, (n, err, left)
    return out


def screen(msgs):
    return [f['messageModule']['message']['baseKey'] for n, f in msgs if n == 'MessageCommand']


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((name, f))


def texts():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'm.json'))
    pr.premium = False  # base prices: the Premium -5% uridium discount is in test_wiki_items_1.py
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    assert PAY.text('battle_pass', m) == 'Battle Pass: Shop > Extras, 200,000 U.'
    assert PAY.text('voyagers', m) == "Voyagers' Ascent VIP Badge: Shop > Extras, 150,000 U."
    assert PAY.text('trinityTrials', m).startswith('Trinity Trials VIP: Shop > Extras, ')
    assert PAY.text('mileageMarket', m) == 'Mileage Packs: Shop > Extras (uridium).'
    m.shop_gate = lambda row, loot: 'stellar' not in loot                 # outside the event (calendar)
    assert PAY.text('stellar_pathfinder', m) == 'Stellar Pathfinder packages: not on sale right now.'
    m.shop_gate = None
    assert PAY.text(None, m) == PAY.text('chat', m) == PAY.GENERAL
    extras = [it['lootId'] for it in m.shop_list('extras')[1]['itemList']]
    for item in PAY.PRODUCTS:                                  # every product is in the shop's Extras list, with its price
        loots = PAY.PRODUCTS[item][1]
        assert not loots or any(m.buy_price(l) and l in extras for l in loots), item
    msgs = PAY.redirect(m, 'battle_pass')
    assert [n for n, f in msgs] == ['ExpeditionBuyTicketCommand', 'MessageCommand']
    assert rt(*msgs[0])['result'] is False and screen(msgs) == ['Battle Pass: Shop > Extras, 200,000 U.']
    rt(*msgs[1])
    # when the shop opens the product is first in the requested Extras list (the client opens with the first product selected), for a short time
    lst = [it['lootId'] for it in m.shop_list('extras')[1]['itemList']]
    assert lst[0] == 'resource_battle-pass'
    assert 'resource_key_access-dse' not in extras + lst       # the client would have selected the ticket (the DSE permit is not sold)
    assert m.shop_list('ship')[1]['itemList'][0]['lootId'] != 'resource_battle-pass'
    m.featured = ('extras', 'resource_battle-pass', time.time() - 1)
    assert m.shop_list('extras')[1]['itemList'][0]['lootId'] != 'resource_battle-pass'
    PAY.redirect(m, None)
    assert m.featured is None
    # the last opened window: the newest of the known products, within WINDOW_SEC
    pw = PAY.Windows()
    assert pw.guess() is None
    pw.opened('voyagers', 100)
    pw.opened('chat', 300)
    pw.opened('battle_pass', 200)
    assert pw.guess(now=300) == 'battle_pass' and pw.guess(now=200 + PAY.WINDOW_SEC + 1) is None
    print('texts: ok')


def tls_hello(name):
    """The ClientHello of Python's own TLS client for a server name (None: without one)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    out = ssl.MemoryBIO()
    try:
        ctx.wrap_bio(ssl.MemoryBIO(), out, server_hostname=name).do_handshake()
    except ssl.SSLWantReadError:
        pass
    return out.read()


def listener():
    got = []
    # the click is reported while the connection is open: the connecting process (this process here) is found in the TCP table (which session in a multi-client setup)
    logs = []
    d = PAY.Listener(lambda addr: got.append((time.time(), PAY.connecting_pid(addr, d.sock.getsockname()[1]))), logs.append, port=0)
    assert d.start() is d
    port = d.sock.getsockname()[1]
    web = tls_hello('localhost')                                 # what a browser sends for https://localhost
    hello = web.replace(b'localhost', b'127.0.0.1')               # the client names the address (captured live, 2026-12-18)
    # other local programs that only probe the port are not a click: the shop opened by itself (Linux player, 2026-12)
    PAY.HELLO_SEC, hello_sec = 0.3, PAY.HELLO_SEC
    try:
        socket.create_connection(('127.0.0.1', port), timeout=2).close()                  # connects and closes
        c = socket.create_connection(('127.0.0.1', port), timeout=2)
        c.sendall(b'GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n')                            # plain HTTP
        c.close()
        c = socket.create_connection(('127.0.0.1', port), timeout=2)                      # stays silent
        time.sleep(0.6)
        c.close()
        c = socket.create_connection(('127.0.0.1', port), timeout=2)
        c.sendall(b'\x16\x03\x01\x00\x05\x02\x00\x00\x01\x00')                            # a TLS record, but not a ClientHello
        c.close()
        for other in (web, tls_hello(None), hello[:40]):                                  # TLS for a host name, for none, cut off
            c = socket.create_connection(('127.0.0.1', port), timeout=2)
            c.sendall(other)
            c.close()
        time.sleep(0.5)
    finally:
        PAY.HELLO_SEC = hello_sec
    assert got == [] and len(logs) == 1 and 'not a payment request' in logs[0], (got, logs)
    assert [PAY.server_name(x) for x in (hello, web, tls_hello(None), hello[:40], b'GET / HTTP/1.1', b'')] == ['127.0.0.1', 'localhost', '', None, None, None]
    silent = [socket.create_connection(('127.0.0.1', port), timeout=2) for _ in range(3)]      # held open: the click below does not wait for them
    for _ in range(3):                                       # TLS attempts of the same click
        c = socket.create_connection(('127.0.0.1', port), timeout=2)
        c.sendall(hello)                                     # start of ClientHello
        c.close()
    end = time.time() + 2
    while not got and time.time() < end:
        time.sleep(0.02)
    time.sleep(0.2)
    for c in silent:
        c.close()
    assert len(got) == 1 and (os.name != 'nt' or got[0][1] == os.getpid()), got
    d.last = 0                                               # the next click
    c = socket.create_connection(('127.0.0.1', port), timeout=2)
    c.sendall(hello)
    c.close()
    end = time.time() + 2
    while len(got) < 2 and time.time() < end:
        time.sleep(0.02)
    assert len(got) == 2
    d.stop()
    # if the port is taken no listener is set up, the game continues
    busy = socket.socket()
    busy.bind(('127.0.0.1', 0))
    busy.listen(1)
    assert PAY.Listener(lambda addr: None, lambda s: None, port=busy.getsockname()[1]).start() is None
    busy.close()
    print('listener: ok')


def session():
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, 'o.json'))
    st = game.TEMPLATE.station(5)
    pr.d['position'].update(mapId=5, x=st['posX'], y=st['posY'])
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    for name, f in (('VersionRequest', {'version': 'x'}), ('LoginRequest', {}), ('ReadyRequest', {'readyTypeStr': '', 'readyType': 1})):
        s.on_packet(name, 0, f, None)
    try:
        # the cart at the top right: the client calls the payment page, then opens the shop itself (new_shop); the server does not open it a second time,
        # otherwise the 'shop' icon stays lit (user 2026-11-04). If its own opening does not come, the redirect goes at the end of the wait.
        PAY.OWN_OPEN_SEC = 0.3
        i = len(sock.msgs)
        s.payment_click()
        s.on_packet('UIWindowUpdateRequest', 0, {'itemId': 'new_shop', 'posX': 1, 'posY': 1, 'width': 10, 'height': 10,
                                                 'maximized': True}, None)
        time.sleep(0.6)
        assert 'ExpeditionBuyTicketCommand' not in [n for n, f in sock.msgs[i:]], sock.msgs[i:]
        i = len(sock.msgs)
        s.payment_click()
        time.sleep(0.6)
        assert 'ExpeditionBuyTicketCommand' in [n for n, f in sock.msgs[i:]], sock.msgs[i:]
        PAY.OWN_OPEN_SEC = 0                                  # the rest is synchronous
        i = len(sock.msgs)
        s.payment_click()                                     # window unknown: generic text
        out = sock.msgs[i:]
        assert [n for n, f in out] == ['ExpeditionBuyTicketCommand', 'MessageCommand'] and out[0][1]['result'] is False
        assert screen(out) == [PAY.GENERAL]
        s.on_packet('UIButtonTriggerRequest', 0, {'itemId': 'voyagers'}, None)
        s.on_packet('UIWindowUpdateRequest', 0, {'itemId': 'trinityTrials', 'posX': 1, 'posY': 1, 'width': 10, 'height': 10,
                                                 'maximized': True}, None)
        i = len(sock.msgs)
        s.payment_click()                                     # the last opened: Trinity
        assert screen(sock.msgs[i:])[0].startswith('Trinity Trials VIP: Shop > Extras')
        # the "Buy now" of the O7 windows also opens the shop
        d = STO.Stores(pr, s.shop, lambda x: None)
        for req in ('MileageMarketEventBuyRequest', 'VIPMerchantExchangeBuyRequest', 'ReturneeLoginBundleBuyRequest'):
            out = d.handle(req, {'packageId': '|'})
            assert out[0][0] == 'ExpeditionBuyTicketCommand' and 'Shop > Extras' in json.dumps(out), req
            [rt(n, f) for n, f in out]
    finally:
        if s.world:
            s.world.stop()
    print('session: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    texts()
    listener()
    session()
    print('OK: payment buttons (443 listener, shop Extras, product and price, O7 Buy now)')
    sys.stdout.flush()
    os._exit(0)
