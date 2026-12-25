"""The names and descriptions of the achievements and titles, in the panel's languages: server/data/achievement_texts.json (panel's Achievements page).

The game's data (achievements.json) has only the keys; the client reads the texts from its own resource files on the official CDN. This
keeps the texts of the enabled achievements and of the titles the server can give (every title_... key in server/).
  spacemap/templates/<lang>/resource_achievement.xml   achievements, their titles, the category labels
  spacemap/templates/<lang>/flashres.xml               the numbered titles (title_1 ...)
Written keys: the client's own (<achievement>_<grade>_name ...). A description or name that is the same on every level is kept once, without the
grade (<achievement>_description). The <i> tags are dropped; the placeholders (%COUNT%, %CURRENT%, %TARGET%, %TIME%) stay.

Usage: python -I tools/achievement_texts.py [folder with <lang>/resource_achievement.xml and <lang>/flashres.xml; otherwise downloaded]
"""
import json, os, re, sys
import xml.etree.ElementTree as ET
from urllib.request import Request, urlopen

SERVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server')
OUT = os.path.join(SERVER, 'data', 'achievement_texts.json')
CDN = 'https://darkorbit-22.bpsecure.com/spacemap/templates/'
LANGS = ('en', 'tr', 'de', 'es', 'fr', 'pl', 'pt', 'ru')


def read(lang, name, folder):
    if folder:
        with open(os.path.join(folder, lang, name), 'rb') as fh:
            data = fh.read()
    else:
        with urlopen(Request(CDN + '%s/%s' % (lang, name), headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
            data = r.read()
    return {i.get('name'): re.sub(r'<[^>]+>', '', i.text or '').strip() for i in ET.fromstring(data).iter('item')}


def title_keys():
    """Every title the server's data and code name."""
    out = set()
    for folder, dirs, files in os.walk(SERVER):
        dirs[:] = [d for d in dirs if d not in ('test', 'panel', 'save', 'logs', 'cdn', '__pycache__')]
        for f in files:
            if f.endswith(('.py', '.json')) and f != os.path.basename(OUT):
                with open(os.path.join(folder, f), encoding='utf8') as fh:
                    out |= set(re.findall(r'''["'](title_[\w-]+)["']''', fh.read()))
    return out


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    with open(os.path.join(SERVER, 'data', 'achievements.json'), encoding='utf8') as fh:
        ach = json.load(fh)['achievements']
    titles, texts = title_keys(), {}
    for lang in LANGS:
        src, flash, out = read(lang, 'resource_achievement.xml', folder), read(lang, 'flashres.xml', folder), {}
        for aid, a in ach.items():
            if not a['enabled']:
                continue
            grades = [c.get('grade', n) for n, c in enumerate(a['levels'], 1)]
            for part in ('name', 'description'):
                rows = {'%s_%d_%s' % (aid, g, part): src['%s_%d_%s' % (aid, g, part)] for g in grades}
                out.update(rows if len(set(rows.values())) > 1 else {'%s_%s' % (aid, part): next(iter(rows.values()))})
        both = dict(flash, **src)
        parts = tuple(k for k in titles if k.endswith('-'))                 # keys the code completes (title_astralRankings-<place>)
        out.update({k: v for k, v in both.items() if v and (k in titles or parts and k.startswith(parts))})
        out.update({k: v for k, v in src.items() if not k.endswith('_long')
                    and re.search(r'^label_achievement_(\w+_achievements|activity_\w+|event(_\w+)?|drone|dispatch)$', k)})
        texts[lang] = dict(sorted(out.items()))
    d = {'_source': "The client's own texts from the official CDN: spacemap/templates/<lang>/resource_achievement.xml and flashres.xml "
                    '(tools/achievement_texts.py). Keys as in the client; <achievement>_name / _description without a grade: the same on every level.',
         'texts': texts}
    with open(OUT, 'w', encoding='utf8', newline='\n') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=0)
        fh.write('\n')
    print('%d texts per language, %d bytes; titles without a text: %s'
          % (len(texts['en']), os.path.getsize(OUT), sorted(titles - set(texts['en']))))


if __name__ == '__main__':
    main()
