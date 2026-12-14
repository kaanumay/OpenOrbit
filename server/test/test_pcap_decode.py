"""End-to-end test of the recording decoder (recording/pcap_decode.py): builds a synthetic pcapng and has it decoded.

Content: the real bytes the client sends to the local server, server commands produced with protocol.encode_message, DOB3/DOL4 blocks
compressed with LZ4, TCP segments out of order and recorded twice, an unrelated TCP connection.
Usage: python -I test_pcap_decode.py   (output: "OK" or an error)
"""
import os, sys, json, random, struct, zlib, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SERVER, 'recording'))
import local_only                  # noqa: E402
local_only.require('server/recording', why='needs the local recording tools (server/recording)')
import protocol as P   # noqa: E402
import pcap_decode             # noqa: E402

# the stream the client really sends to the local server (decoded from the 1.1.114 recording; the session key "localtest" is fake). Encoded with the active
# protocol: ids and field order change in every client version. The first packet's length is 4 bytes.
C2S = [('VersionRequest', {'version': 'bd171f1aac49f58dde9ed1e00e539553'}),
       ('LoginRequest', {'userID': 1, 'factionID': 0, 'sessionID': 'localtest', 'version': 'do-lz4-block-v3', 'instanceId': 175,
                         'isMiniClient': False}),
       ('AutopilotStatus', {'status': 1}), ('ReadyRequest', {'readyTypeStr': '', 'readyType': 1}),
       ('ReadyRequest', {'readyTypeStr': '', 'readyType': 2}), ('LegacyModule', {'message': 'LF|c'}),
       ('GalaxyGateBuilderInfoRequest', {}), ('Birthday2025PointRewardRequest', {'openWindow': False}),
       ('KeepAlive', {'MouseClick': True}), ('CommandCenterGetDontShowRequest', {}),
       ('MoveRequest', {'positionX': 2000, 'targetY': 1915, 'targetX': 1987, 'positionY': 2001}), ('KeepAlive', {'MouseClick': True})]
CLIENT = b''.join(len(p).to_bytes(4 if i == 0 else 3, 'big') + p for i, p in enumerate(P.encode_message(n, f) for n, f in C2S))


def cmd(name, **fields):
    return P.frame(P.encode_message(name, fields))


SHIP = dict(userId=1, userName='Pilot', typeId='ship_goliath', speed=300, shield=100000, shieldMax=100000, hitPoints=356000, hitMax=356000,
            cargoSpaceMax=1500, x=2000, y=2000, mapId=1, factionId=1, expansionStage=3, premium=True, ep=100000, honourPoints=1000,
            level=12, credits=1000000, uridium=50000, dailyRank=1, refreshMap=True)


def lz4_compress(data):
    """Simple greedy LZ4 block compressor (for the test only)."""
    out = bytearray()
    table = {}
    i, anchor, n = 0, 0, len(data)

    def lenbytes(v):
        b = bytearray()
        while v >= 255:
            b.append(255); v -= 255
        b.append(v)
        return b
    while i + 12 <= n:
        key = data[i:i + 4]
        cand = table.get(key)
        table[key] = i
        if cand is not None and i - cand < 65536:
            m = 4
            while i + m < n - 5 and data[cand + m] == data[i + m]:
                m += 1
            lit = data[anchor:i]
            tok_l, tok_m = min(len(lit), 15), min(m - 4, 15)
            out.append((tok_l << 4) | tok_m)
            if len(lit) >= 15: out += lenbytes(len(lit) - 15)
            out += lit
            out += struct.pack('<H', i - cand)
            if m - 4 >= 15: out += lenbytes(m - 4 - 15)
            i += m; anchor = i
        else:
            i += 1
    lit = data[anchor:]
    out.append(min(len(lit), 15) << 4)
    if len(lit) >= 15: out += lenbytes(len(lit) - 15)
    out += lit
    return bytes(out)


def compressed(magic, raw):
    return b'\xff\xff' + struct.pack('>III', magic, len(raw), zlib.crc32(raw) & 0xFFFFFFFF) + lz4_compress(raw)


def frame3(payload):
    return len(payload).to_bytes(3, 'big') + payload


def eth_tcp(src, sport, dst, dport, seq, flags, payload):
    tcp = struct.pack('>HHIIBBHHH', sport, dport, seq, 0, 5 << 4, flags, 65535, 0, 0) + payload
    ip = struct.pack('>BBHHHBBH4s4s', 0x45, 0, 20 + len(tcp), 0, 0, 64, 6, 0, bytes(map(int, src.split('.'))),
                     bytes(map(int, dst.split('.')))) + tcp
    return b'\x00' * 12 + b'\x08\x00' + ip


def segments(stream, isn, rnd):
    segs, o = [], 0
    while o < len(stream):
        n = rnd.randint(1, 40)
        segs.append(((isn + 1 + o) & 0xFFFFFFFF, stream[o:o + n])); o += n
    return segs


def build(drop_server_bytes=None):
    rnd = random.Random(7)
    # server stream: replies + compressed blocks
    mv1 = cmd('MoveCommand', userId=1, x=2241, y=2010, timeToTarget=903)[3:]
    mv2 = cmd('MoveCommand', userId=1, x=1500, y=1600, timeToTarget=1200)[3:]
    laser_colors = cmd('LoginResponse', status=0)[3:]
    block = frame3(mv1) + frame3(mv2) + frame3(laser_colors) * 6   # repeat -> LZ4 matches
    server = (cmd('VersionCommand', version='bd171f1aac49f58dde9ed1e00e539553', equal=True) + cmd('ShipInitializationCommand', **SHIP)
              + cmd('LoginResponse', status=0) + frame3(compressed(P.MAGIC_BLOCK, block)) + frame3(compressed(P.MAGIC_LEGACY, mv2))
              + cmd('MoveCommand', userId=1, x=7, y=8, timeToTarget=9))
    C, S = ('192.168.1.10', 50123), ('203.0.113.5', 8080)
    pk = []
    pk.append((0.0, eth_tcp(C[0], C[1], S[0], S[1], 1000, 0x02, b'')))
    pk.append((0.01, eth_tcp(S[0], S[1], C[0], C[1], 5000, 0x12, b'')))
    t = 0.02
    cs, ss = segments(CLIENT, 1000, rnd), segments(server, 5000, rnd)
    if drop_server_bytes is not None:
        # lost packet: drop the segment that contains the given position in the server stream
        ss = [x for x in ss if not ((x[0] - 5001) <= drop_server_bytes < (x[0] - 5001) + len(x[1]))]
    allseg = [(C, S, s) for s in cs] + [(S, C, s) for s in ss]
    allseg.sort(key=lambda x: (x[2][0] - (1000 if x[0] == C else 5000)) + rnd.random() * 30)   # shuffled order
    for a, b, (seq, data) in allseg:
        t += 0.001
        f = eth_tcp(a[0], a[1], b[0], b[1], seq, 0x18, data)
        pk.append((t, f))
        if rnd.random() < 0.25:
            pk.append((t + 0.0001, f))   # pktmon's double recording / retransmission
    # unrelated traffic
    for k in range(20):
        pk.append((t + k * 0.01, eth_tcp('192.168.1.10', 51000, '198.51.100.9', 443, 777 + k * 50, 0x18, os.urandom(50))))
    path = os.path.join(tempfile.gettempdir(), 'oo_test_recording%s.pcapng' % ('' if drop_server_bytes is None else '_gap'))
    pcap_decode.write_pcapng(path, [(ts, 1, f) for ts, f in pk])
    r = subprocess.run([sys.executable, '-I', os.path.join(SERVER, 'recording', 'pcap_decode.py'), path], capture_output=True, text=True,
                       encoding='utf8')
    print(r.stdout.strip(), r.stderr.strip())
    return [json.loads(l) for l in open(path[:-7] + '_mesajlar.jsonl', encoding='utf8')]


def main():
    recs = build()
    c2s = [r['name'] for r in recs if r['dir'] == 'C>S']
    s2c = [(r['name'], r['comp']) for r in recs if r['dir'] == 'S>C']
    exp_c = ['VersionRequest', 'LoginRequest', 'AutopilotStatus', 'ReadyRequest', 'ReadyRequest', 'LegacyModule',
             'GalaxyGateBuilderInfoRequest', 'Birthday2025PointRewardRequest', 'KeepAlive', 'CommandCenterGetDontShowRequest',
             'MoveRequest', 'KeepAlive']
    exp_s = [('VersionCommand', None), ('ShipInitializationCommand', None), ('LoginResponse', None),
             ('MoveCommand', 'DOB3'), ('MoveCommand', 'DOB3')] + [('LoginResponse', 'DOB3')] * 6 + [('MoveCommand', 'DOL4'), ('MoveCommand', None)]
    assert c2s == exp_c, c2s
    assert s2c == exp_s, s2c
    assert all(not r['err'] and not r['left'] for r in recs), [r for r in recs if r['err'] or r['left']]
    login = next(r for r in recs if r['name'] == 'LoginRequest')
    assert login['fields']['sessionID'] == '<gizlendi>', login
    mv = [r['fields'] for r in recs if r['name'] == 'MoveCommand']
    assert mv[0] == {'userId': 1, 'x': 2241, 'y': 2010, 'timeToTarget': 903}, mv[0]
    assert mv[-1] == {'userId': 1, 'x': 7, 'y': 8, 'timeToTarget': 9}, mv[-1]
    ship = next(r for r in recs if r['name'] == 'ShipInitializationCommand')['fields']
    assert ship['userName'] == 'Pilot' and ship['hitPoints'] == 356000 and ship['credits'] == 1000000, ship
    print('OK: %d messages, %d compressed' % (len(recs), sum(1 for r in recs if r['comp'])))
    # lost packet: a segment in the middle of ShipInitializationCommand is lost; the decoder must resynchronize with the next messages
    gap = build(drop_server_bytes=60)
    names = [r['name'] for r in gap if r['dir'] == 'S>C']
    assert 'ShipInitializationCommand' not in names and names[-1] == 'MoveCommand', names
    assert next(r for r in gap if r['dir'] == 'S>C' and r['name'] == 'MoveCommand' and not r['comp'])['fields']['x'] == 7
    print('OK (resynchronization after a lost packet): %d messages recovered from the server' % len(names))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
