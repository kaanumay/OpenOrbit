"""The Achievements page (ui/achievements.js): the client's own texts and icons for the rows of the game server (panel_channel.py /achievements).

Texts: data/achievement_texts.json (the client's, in the panel's languages; tools/achievement_texts.py). Icons: the client's 63x63 images. The
repository does not ship them: like the season banners (panel.py) the missing ones are downloaded from the official CDN in the background when
the page is opened, one at a time on one connection, those on the screen first, and kept in the CDN copy the game uses too (server/cdn/do_img).
"""
import json, os, re, threading, time
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass

import paths as PTH

CDN_OFFICIAL = 'https://darkorbit-22.bpsecure.com/'
ICONS = 'do_img/global/achievements/'
CDN_DIR = os.path.join(os.path.dirname(PTH.DATA), 'cdn')
OFFLINE_SEC = 60                    # after a failed connection: no further attempt for this long
LABEL = 'label_achievement_'
# group (achievements.json, the client's XML) -> category, in the order of the page, and its label in the client; Skylab has none there
CATEGORIES = (('GENERAL', 'general_achievements'), ('DESTROY', 'activity_destruction'), ('COLLECT', 'activity_collection'),
              ('QUEST', 'activity_quest'), ('DISCOVER', 'activity_discovery'), ('ABILITY', 'ability_achievements'), ('PVP', 'pvp_achievements'),
              ('TRAINING_ARENA', 'training_arena_achievements'), ('PET', 'pet_achievements'), ('DRONE', 'drone'),
              ('FACTORY', 'factory_achievements'), ('SKYLAB', None), ('DISPATCH', 'dispatch'), ('SOCIAL', 'social_achievements'),
              ('EVENT', 'event'), ('SEASONPASS', 'seasonpass_achievements'), ('MISC', 'activity_miscellaneous'))
# the event groups whose label is not event_<group without EVENT_, _ dropped>
EVENT_LABELS = {'EVENT_SEASON_WINTER': 'Season_Winter', 'EVENT_SPRING_2012': 'springfight2012', 'EVENT_FROZENLABYRINTH': 'frozen_labyrinth',
                'EVENT_EMPYRIAN': 'empyrian_march', 'EVENT_MERCENARY_WAR_GAME': 'mercenary_war_game',
                'EVENT_SUMMER_MUTATION': 'summer_mutation', 'EVENT_ETERNALGATE': 'eternalblacklight', 'EVENT_PUBLIC_WORLD_BOSS': 'public_world_boss'}
_CACHE, _LOCK = {}, threading.Lock()
# order: the page's icons, those it shows first in front; now: the one being downloaded; missing: not on the CDN
_FETCH = {'thread': None, 'order': [], 'queue': [], 'now': None, 'missing': set(), 'wait': 0.0}


def _data(name, key):
    if name not in _CACHE:
        with open(os.path.join(PTH.DATA, name), encoding='utf8') as fh:
            _CACHE[name] = json.load(fh)[key]
    return _CACHE[name]


def texts(lang):
    d = _data('achievement_texts.json', 'texts')
    return d.get(lang) or d['en']


def category(group):
    return next((k for k in ('EVENT', 'SEASONPASS') if group.startswith(k + '_')), group)


def event_name(group, t):
    """The event's name in the client ('EVENT_WINTER_2012' -> "Winter 2012"); None if it has none."""
    if not group.startswith('EVENT_'):
        return None
    k = EVENT_LABELS.get(group) or next((x[len(LABEL + 'event_'):] for x in t if x.startswith(LABEL + 'event_')
                                         and x[len(LABEL + 'event_'):].lower() == group[len('EVENT_'):].replace('_', '').lower()), None)
    return t.get(LABEL + 'event_' + k) if k else None


def page(d, lang):
    """The game server's reply with the names, descriptions, categories and icon names in the panel's language."""
    t, rows = texts(lang), []
    for r in d['rows']:
        aid = r['id']
        text = lambda part, g: t.get('%s_%d_%s' % (aid, g, part)) or t.get('%s_%s' % (aid, part)) or ''
        levels = [dict(x, name=text('name', x['grade']) or aid, description=text('description', x['grade']),
                       title=t.get(x['title'], x['title']) if x['title'] else None, icon='%s_%d.png' % (aid, x['grade'])) for x in r['levels']]
        rows.append(dict(r, levels=levels, category=category(r['group']), event=event_name(r['group'], t)))
    order = {k: n for n, (k, _label) in enumerate(CATEGORIES)}
    rows.sort(key=lambda r: order[r['category']])           # stable: the client's own order within a category
    shown = [r['levels'][min(r['level'], len(r['levels']) - 1)]['icon'] for r in sorted(rows, key=lambda r: r['state'] != 'open')]
    _FETCH['order'] = list(dict.fromkeys(shown + [x['icon'] for r in rows for x in r['levels']]))
    used = {r['category'] for r in rows}
    return dict(d, rows=rows, titles=[{'key': k, 'name': t.get(k, k)} for k in d['titles']],
                categories=[{'id': k, 'name': t[LABEL + label] if label else 'Skylab'} for k, label in CATEGORIES if k in used],
                icons=icons())


def _file(name):
    return name[:-len('.png')] + '_63x63.png'


def icon(name):
    """<achievement>_<grade>.png -> the image's path in the CDN copy (None if absent)."""
    if not re.fullmatch(r'achievement_[\w-]+_\d+\.png', name):
        return None
    p = os.path.join(CDN_DIR, *ICONS.split('/'), _file(name))
    return p if os.path.isfile(p) else None


def _connection():
    """One kept-alive connection to the CDN (through the system's proxy if it has one): a new one per icon took most of the time."""
    host = urlsplit(CDN_OFFICIAL).hostname
    proxy = None if proxy_bypass(host) else getproxies().get('https')
    if not proxy:
        return HTTPSConnection(host, timeout=8)
    u = urlsplit(proxy if '://' in proxy else 'http://' + proxy)
    c = HTTPSConnection(u.hostname, u.port or 80, timeout=8)
    c.set_tunnel(host, 443)
    return c


def _download():
    """The queue, one icon after the other. No connection: stop, the page starts it again after OFFLINE_SEC."""
    folder, conn = os.path.join(CDN_DIR, *ICONS.split('/')), None
    while True:
        with _LOCK:
            if not _FETCH['queue']:
                _FETCH['thread'] = None
                return
            name = _FETCH['now'] = _FETCH['queue'].pop(0)
        rel, data = _file(name), b''
        for attempt in (1, 2):                              # the CDN may have closed the idle connection: once more on a new one
            try:
                conn = conn or _connection()
                conn.request('GET', '/' + ICONS + rel, headers={'User-Agent': 'Mozilla/5.0'})
                r = conn.getresponse()
                body = r.read()
                data = body if r.status == 200 else b''
                break
            except (OSError, HTTPException):
                if conn:
                    conn.close()
                conn = None
                if attempt == 2:
                    with _LOCK:
                        _FETCH.update(wait=time.monotonic() + OFFLINE_SEC, thread=None, now=None)
                    return
        if data.startswith(b'\x89PNG'):
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, rel + '.part'), 'wb') as fh:
                fh.write(data)
            os.replace(os.path.join(folder, rel + '.part'), os.path.join(folder, rel))
        else:                                               # the CDN answers some missing files with an HTML page and 200
            _FETCH['missing'].add(name)


def icons(first=()):
    """The page's icons that are not in the CDN copy yet, and whether they are downloading (started here; those in first come first)."""
    try:
        have = set(os.listdir(os.path.join(CDN_DIR, *ICONS.split('/'))))
    except OSError:
        have = set()
    pending = [n for n in _FETCH['order'] if _file(n) not in have]
    with _LOCK:
        todo = [n for n in pending if n not in _FETCH['missing'] and (n != _FETCH['now'] or not _FETCH['thread'])]
        _FETCH['queue'] = sorted(todo, key=lambda n: n not in first)
        if todo and not _FETCH['thread'] and time.monotonic() >= _FETCH['wait']:
            _FETCH['thread'] = threading.Thread(target=_download, daemon=True)
            _FETCH['thread'].start()
        return {'pending': pending, 'loading': bool(_FETCH['thread'])}
