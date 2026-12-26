"""Encoder test: decode every message in the recording -> re-encode -> are the bytes exactly the same?

Usage: python -I test_protocol_roundtrip.py [recording_game.pcapng]
    If no recording is given the newest *_oyun.pcapng under recording/kayitlar is used (needs the local-only server/recording folder).
"""
import os, sys, glob, collections

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import local_only  # noqa: E402
local_only.require('server/recording', why='needs the pcap_decode tool and a recorded game capture')
sys.path.insert(0, os.path.join(SERVER, 'recording'))
import protocol as P   # noqa: E402
import pcap_decode             # noqa: E402


def payloads(path):
    flows = {}
    for ts, link, frame in pcap_decode.read_packets(path):
        t = pcap_decode.parse_tcp(link, frame)
        if t:
            src, sport, dst, dport, seq, flags, payload = t
            flows.setdefault((src, sport, dst, dport), pcap_decode.Flow()).add(ts, seq, flags, payload)
    for f in flows.values():
        f.finish()
    for key, f in flows.items():
        if pcap_decode.is_client_start(next((c for t, c in f.chunks if c), b'')):
            for ts, p in pcap_decode.decode_direction(f, True):
                yield 'C>S', p
            for ts, fr in pcap_decode.decode_direction(flows[(key[2], key[3], key[0], key[1])], False):
                for p, comp in P.downstream(fr):
                    yield 'S>C', p


def pick_spec(path):
    """The table for the recording's client version: among the current table and the data/protocols/<version>/ archives the one that decodes the recording's first messages
    without errors (a 1.1.114 recording does not decode with the 1.1.115 table: the message ids changed)."""
    sample = [p for _, p in zip(range(400), payloads(path))]
    best = None
    for sp in [P.SPEC_PATH] + sorted(glob.glob(os.path.join(SERVER, 'data', 'protocols', '*', 'protocol_read.json'))):
        P._SPEC = P.Spec(sp)
        good = 0
        for d, p in sample:
            mid, name, fields, left, err = P.decode_message(p)
            good += not (left or err)
        if best is None or good > best[0]:
            best = (good, sp)
    P._SPEC = P.Spec(best[1])
    print('table:', os.path.relpath(best[1], SERVER), '(%d/%d samples decoded)' % (best[0], len(sample)))


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else max(glob.glob(os.path.join(SERVER, 'recording', 'kayitlar', '*_oyun.pcapng')), key=os.path.getmtime)
    pick_spec(path)
    ok = bad = 0
    fails = collections.Counter()
    parent = collections.Counter()
    sample = {}
    for d, p in payloads(path):
        mid, name, fields, left, err = P.decode_message(p)
        if err or left:
            fails[(d, name, 'decode')] += 1
            continue
        if '_super' in str(fields):
            parent[name] += 1
        try:
            q = P.encode_message(name, fields)
        except P.EncodeError as e:
            fails[(d, name, 'encoding: %s' % e)] += 1
            continue
        if q == p:
            ok += 1
        else:
            bad += 1
            fails[(d, name, 'diff')] += 1
            sample.setdefault(name, (p.hex()[:120], q.hex()[:120]))
    print('identical: %d, different/failed: %d' % (ok, sum(fails.values())))
    for k, n in fails.most_common(20):
        print('  ', n, k)
    for n, (a, b) in list(sample.items())[:5]:
        print('  ', n, '\n     recording  ', a, '\n     produced   ', b)
    if parent:
        print('messages that carry an unexpected parent class id:', dict(parent))
    # integers that come after a module are also alternating (live test H50: the Echoes time limit "10:40:00"); no int/short is without a transform.
    # "x": "v" is also without a transform: it must not be outside the two fields the client really reads raw (K3 audit, Ghidra pseudocode)
    raw_bytes = {('GalaxyGateBuilderGateCompleteCommand', 'currPart'), ('PetLevelUpdateCommand', 'designId')}
    raw = [(m['name'].split('.')[-1], s_.get('f')) for m in P.spec().by_class.values() for s_ in m['steps']
           if s_.get('t') in ('int', 'short', 'ushort') and s_.get('x') in (None, 'v')]
    assert not set(raw) - raw_bytes, raw
    # byte-swapped fields (protocol.py FIXES): the client's write() is (ushort)field >> 8 | field << 8 -> 05 00 on the wire for 5.
    # Since the round trip is symmetric the comparison above does not catch this bug
    for cls, f in (('PetActivationCommand', 'petLevel'), ('QualitySettingsRequest', 'qualityExplosion')):
        x = next(s_ for s_ in P.spec().by_class[cls]['steps'] if s_.get('f') == f)['x']
        assert P._inverse_table('short', x)[5] == b'\x05\x00', (cls, f, x)
    if fails:
        sys.exit(1)
    print('OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
