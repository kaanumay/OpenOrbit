"""The Achievements page (ui/achievements.js): the client's own texts and icons for the rows of the game server (panel_channel.py /achievements).

Texts: data/achievement_texts.json (the client's, in the panel's languages; tools/achievement_texts.py). Icons: the client's 63x63 images. The
repository does not ship them: like the season banners (panel.py) the missing ones are downloaded from the official CDN in the background when
the page is opened, one at a time, and kept in the CDN copy the game uses too (server/cdn/do_img). The page shows them as they arrive.
"""
import json, os, re, threading, time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
_FETCH = {'thread': None, 'missing': set(), 'wait': 0.0}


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
    _icons(rows)
    used = {r['category'] for r in rows}
    return dict(d, rows=rows, titles=[{'key': k, 'name': t.get(k, k)} for k in d['titles']],
                categories=[{'id': k, 'name': t[LABEL + label] if label else 'Skylab'} for k, label in CATEGORIES if k in used])


def icon(name):
    """<achievement>_<grade>.png -> the image's path in the CDN copy (None if absent)."""
    if not re.fullmatch(r'achievement_[\w-]+_\d+\.png', name):
        return None
    p = os.path.join(CDN_DIR, *ICONS.split('/'), name[:-len('.png')] + '_63x63.png')
    return p if os.path.isfile(p) else None


def _download(names):
    """The missing icons, one after the other. No connection: stop, the page starts it again after OFFLINE_SEC."""
    folder = os.path.join(CDN_DIR, *ICONS.split('/'))
    for name in names:
        rel = name[:-len('.png')] + '_63x63.png'
        try:
            with urlopen(Request(CDN_OFFICIAL + ICONS + rel, headers={'User-Agent': 'Mozilla/5.0'}), timeout=8) as r:
                data = r.read()
        except HTTPError:
            data = b''
        except OSError:
            _FETCH['wait'] = time.monotonic() + OFFLINE_SEC
            return
        if not data.startswith(b'\x89PNG'):                 # the CDN answers some missing files with an HTML page and 200
            _FETCH['missing'].add(name)
            continue
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, rel + '.part'), 'wb') as fh:
            fh.write(data)
        os.replace(os.path.join(folder, rel + '.part'), os.path.join(folder, rel))


def _icons(rows):
    """The icons not in the CDN copy yet become None and download in the background: first those the list shows, then the other levels'."""
    first, rest = [], []
    for r in rows:
        for n, x in enumerate(r['levels']):
            if not icon(x['icon']):
                if x['icon'] not in _FETCH['missing']:
                    (first if n == min(r['level'], len(r['levels']) - 1) else rest).append(x['icon'])
                x['icon'] = None
    with _LOCK:                                             # two requests at once: one thread
        t = _FETCH['thread']
        if (first or rest) and time.monotonic() >= _FETCH['wait'] and not (t and t.is_alive()):
            _FETCH['thread'] = threading.Thread(target=_download, args=(first + rest,), daemon=True)
            _FETCH['thread'].start()
