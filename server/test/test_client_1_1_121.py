"""Client 1.1.121 content (without a client):
- maps: maps-config.xml from the 1.1.121 client (xml_assets_all.bundle) adds maps 520-525, two copies each of the galaxy gate maps GG α
  (51), GG β (52) and GG γ (53), with their minimaps; the web server gives the client a game server for them and the portal hints know
  their names.
No real profile is used.

Usage: python -I test_client_1_1_121.py
"""
import os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='do_121_')
sys.argv = ['web.py', TMP]
import web                    # noqa: E402
import map_links as H         # noqa: E402

# maps-config.xml of client 1.1.121: <map id="520" name="GG α" groupSystemName="GG" minimap="51"> with <reference selector="map WHERE
# id==51" children="true"/>, and the same for 521 (α), 522-523 (β, 52) and 524-525 (γ, 53)
NEW_MAPS = {520: ('GG α', 51), 521: ('GG α', 51), 522: ('GG β', 52), 523: ('GG β', 52), 524: ('GG γ', 53), 525: ('GG γ', 53)}


def maps():
    text = open(os.path.join(SERVER, 'data', 'maps-config.xml'), encoding='utf8').read()
    for mid, (name, ref) in NEW_MAPS.items():
        m = re.search(r'<map id="%d"([^>]*)>(.*?)</map>' % mid, text, re.S)
        assert m and 'minimap="%d"' % ref in m.group(1) and 'map WHERE id==%d"' % ref in m.group(2), mid
        assert H.client_map_name(mid) == name, (mid, H.client_map_name(mid))
        assert H.map_size(mid) == H.map_size(ref), mid           # no scaleFactor: the size of the gate map they copy
    ids = {int(x) for x in re.findall(r'<map id="(\d+)">', web.maps_xml())}
    assert set(NEW_MAPS) <= ids and {51, 52, 53} <= ids, sorted(ids)[-10:]
    print('maps: OK')


if __name__ == '__main__':
    maps()
