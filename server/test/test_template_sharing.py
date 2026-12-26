"""Shareable login templates test (data/defaults/; tools/template_sharing.py, paths.template):
- privacy: the account name and id in the real templates, the names and ids of other players (Hall of Fame, auction, expedition, Astral
  ranking), the pilot card's registration date are not in the copy (an independent search: quoted names, ids with a numeric limit; the values are not written);
  the flight log and the account history are empty;
- structure: the message kinds and counts of the copy are the same as the real one (behavior does not change), the seed's id is a pseudonym;
- choice: the real template if there is one, otherwise the copy, None if neither; game, the profile tool and the panel read the copy.
If the real templates are absent (an installation downloaded from the repository) the privacy and structure comparison is skipped.
Usage: python -I test_template_sharing.py
"""
import json, os, re, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, SERVER)
import paths as PTH          # noqa: E402

DATA = os.path.join(SERVER, 'data')
VS = os.path.join(DATA, 'defaults')
NAMES = ('login.json', 'maps.json', 'responses.json')
REAL = all(os.path.isfile(os.path.join(DATA, n)) for n in NAMES)
PLAYER_NAME_KEYS = {'userName', 'highestBidderName', 'winnerName'}
PLAYER_ID_KEYS = {'userId', 'highestBidderId', 'winnerId', 'userProfileId'}


def load(d, n):
    return json.load(open(os.path.join(d, n), encoding='utf8'))


def real_identities():
    """From the real templates: the account's name/id, the player names (name fields in the replies, the Astral ranking) and long ids,
    the pilot card's registration date."""
    g, y = load(DATA, 'login.json'), load(DATA, 'responses.json')
    si = g['seed']['ShipInitializationCommand']
    names, ids, other = {si['userName']}, {si['userId']}, set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in PLAYER_NAME_KEYS and isinstance(v, str) and v:
                    names.add(v)
                elif k in PLAYER_ID_KEYS and isinstance(v, int) and v >= 10000:
                    ids.add(v)
                elif k == 'registrationDate' and v:
                    other.add(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(y)
    for m in g['entry'] + g['ready']:
        if m['_m'] == 'RogueLiteRankEventInfoCommand':
            info = m['rankInfoCommand']
            names |= {r['name'] for r in info.get('topRankers') or [] if r.get('name')}
            if isinstance(info.get('myRank'), dict) and info['myRank'].get('name'):
                names.add(info['myRank']['name'])
    return si, names, ids, other


def game_terms(d):
    """Texts outside the player name fields (a player's name can be the same as a ship name)."""
    out = set()

    def walk(x, skip=False):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k in PLAYER_NAME_KEYS or (k == 'name' and 'points' in x and 'rank' in x))
        elif isinstance(x, list):
            for v in x:
                walk(v, skip)
        elif isinstance(x, str) and not skip:
            out.add(x)
    for n in NAMES:
        walk(load(d, n))
    return out


def privacy():
    si, names, ids, other = real_identities()
    texts = [open(os.path.join(VS, n), encoding='utf8').read() for n in NAMES]
    terms = game_terms(DATA)
    left_names = [n for n in names if n not in terms and any(json.dumps(n, ensure_ascii=False) in t for t in texts)]
    assert not any(si['userName'] in t for t in texts), 'the account name remained'
    left_ids = [i for i in ids if any(re.search(r'(?<!\d)%d(?!\d)' % i, t) for t in texts)]
    left_other = [o for o in other if any(o in t for t in texts)]
    assert not left_names and not left_ids and not left_other, \
        'remaining: %d names, %d ids, %d dates' % (len(left_names), len(left_ids), len(left_other))
    y = load(VS, 'responses.json')
    for req, cmd in (('LogbookDataListRequest', 'LogbookDataListCommand'), ('BalanceInfoListRequest', 'BalanceInfoListCommand')):
        assert all(m['list'] == [] for e in y.get(req, []) for m in e['response'] if m['_m'] == cmd), req
    print('privacy: OK (%d names, %d ids searched and not found; %d names are game terms)'
          % (len(names), len(ids), sum(1 for n in names if n in terms)))


def layout():
    for n in NAMES:
        a, b = load(DATA, n), load(VS, n)
        if n == 'login.json':
            for kind in ('entry', 'ready'):
                assert [m['_m'] for m in a[kind]] == [m['_m'] for m in b[kind]], kind
            assert set(a['seed']) == set(b['seed'])
            si = b['seed']['ShipInitializationCommand']
            assert si['userName'] == 'Pilot' and si['userId'] == 100000001
        elif n == 'maps.json':
            assert {k: {sub: [m['_m'] for m in vv] for sub, vv in v.items()} for k, v in a.items()} == \
                   {k: {sub: [m['_m'] for m in vv] for sub, vv in v.items()} for k, v in b.items()}
        else:
            a.pop('ExpeditionInfoRequest', None)             # Deep Space Echoes was shut down: the tool leaves its answer out
            assert {k: [[m['_m'] for m in e['response']] for e in v] for k, v in a.items()} == \
                   {k: [[m['_m'] for m in e['response']] for e in v] for k, v in b.items()}
    print('structure: OK (message kinds and counts are the same)')


def choice():
    tmp = tempfile.mkdtemp(prefix='oo_template_sharing_')
    old = PTH.DATA
    try:
        PTH.DATA = tmp                                     # no real template: the copy
        assert all(PTH.template(n) == os.path.join(VS, n) for n in NAMES)
        open(os.path.join(tmp, 'login.json'), 'w').write('{}')
        assert PTH.template('login.json') == os.path.join(tmp, 'login.json')     # if there is one, your own save first
        vs_old = PTH.DEFAULT_TEMPLATE
        PTH.DEFAULT_TEMPLATE = os.path.join(tmp, 'none')
        try:
            assert PTH.template('responses.json') is None
        finally:
            PTH.DEFAULT_TEMPLATE = vs_old
    finally:
        PTH.DATA = old
        shutil.rmtree(tmp, ignore_errors=True)
    assert all(os.path.isfile(os.path.join(VS, n)) for n in NAMES), 'data/defaults is missing'
    print('choice: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    choice()
    if REAL:
        privacy()
        layout()
    else:
        print('no real template: the privacy and structure comparison was skipped')
    print('OK: shareable templates (privacy, structure, choice)')
