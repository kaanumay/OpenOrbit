"""Buff timers in the game (player request 2026-11-28: "a timer for the different buffs in the game, like Asmodeus and stuff? Always thought it
was dumb you didn't have any indicator at all. Which level you are at, how long you have left, etc.").

The game's own bars show the ship abilities, technologies, CPUs and the P.E.T.'s gears with their timers; these have no indicator at all:
  Asmodeus Fervor   tier 1-5 (of the laser's tiers) and its bonus, until the next kill must come (lasers.Fervor: first_sec / next_sec)
  IDB-125           the damage ramp x1 .. x6 of the next hit, until it resets (reset_sec after the last hit)
  company bonuses   Spaceball day winner, Team Deathmatch winner, Capture the Beacon hour winner: until they end
  status effects    on the hero: slowed, frozen, accuracy loss, weakness, poison, infection, invulnerable, speed limit / boost ...: until they end
Once a second (World.buffs_tick) the hero's list goes to the plugin (BuffPanel.cs) when it changes (an entry, a level, an end moved by more
than a second), in a LegacyModule line '0|OO|BUFFS|<json>': [{"k": key, "loot": lootId or "", "n": name, "l": level text, "t": seconds left,
"c": colour}]; '[]' empties the panel. The panel's on/off is the panel setting "buff_timers"."""
import json
import time

import lasers as LASERS

TAG = '0|OO|BUFFS|'
TEXT = {           # name, in the client's language (en when missing)
    'fervor': {'en': 'Asmodeus Fervor', 'ru': 'Пыл Asmodeus', 'tr': 'Asmodeus Coşkusu', 'de': 'Asmodeus-Eifer', 'es': 'Fervor de Asmodeus',
               'fr': "Ferveur d'Asmodeus", 'pl': 'Zapał Asmodeusa', 'pt': 'Fervor de Asmodeus'},
    'ramp': {'en': 'IDB-125 ramp', 'ru': 'Разгон IDB-125', 'tr': 'IDB-125 artışı', 'de': 'IDB-125-Steigerung', 'es': 'Aumento IDB-125',
             'fr': 'Montée IDB-125', 'pl': 'Narastanie IDB-125', 'pt': 'Aumento IDB-125'},
    'spaceball': {'en': 'Spaceball winner bonus', 'ru': 'Бонус победы в Spaceball', 'tr': 'Spaceball zafer bonusu', 'de': 'Spaceball-Siegerbonus',
                  'es': 'Bonus de ganador de Spaceball', 'fr': 'Bonus de victoire Spaceball', 'pl': 'Bonus zwycięzcy Spaceball',
                  'pt': 'Bônus de vencedor do Spaceball'},
    'tdm': {'en': 'Team Deathmatch winner bonus', 'ru': 'Бонус победы в командном бою', 'tr': 'Takım ölüm maçı zafer bonusu',
            'de': 'Team-Deathmatch-Siegerbonus', 'es': 'Bonus de ganador del combate por equipos', 'fr': 'Bonus de victoire Team Deathmatch',
            'pl': 'Bonus zwycięzcy Team Deathmatch', 'pt': 'Bônus de vencedor do Team Deathmatch'},
    'ctb': {'en': 'Capture the Beacon prize', 'ru': 'Приз «Захвата маяка»', 'tr': 'İşareti Ele Geçir ödülü', 'de': 'Capture-the-Beacon-Preis',
            'es': 'Premio de Captura la baliza', 'fr': 'Prix Capture de balise', 'pl': 'Nagroda Zdobądź latarnię', 'pt': 'Prêmio Capture o farol'},
    'slow': {'en': 'Slowed', 'ru': 'Замедление', 'tr': 'Yavaşlatıldı', 'de': 'Verlangsamt', 'es': 'Ralentizado', 'fr': 'Ralenti', 'pl': 'Spowolnienie',
             'pt': 'Lentidão'},
    'frozen': {'en': 'Frozen', 'ru': 'Заморозка', 'tr': 'Donduruldu', 'de': 'Eingefroren', 'es': 'Congelado', 'fr': 'Gelé', 'pl': 'Zamrożenie',
               'pt': 'Congelado'},
    'hit': {'en': 'Accuracy loss', 'ru': 'Потеря точности', 'tr': 'İsabet kaybı', 'de': 'Zielgenauigkeit verringert', 'es': 'Pérdida de precisión',
            'fr': 'Précision réduite', 'pl': 'Utrata celności', 'pt': 'Perda de precisão'},
    'weakness': {'en': 'Weakness', 'ru': 'Слабость', 'tr': 'Zayıflık', 'de': 'Schwäche', 'es': 'Debilidad', 'fr': 'Faiblesse', 'pl': 'Osłabienie',
                 'pt': 'Fraqueza'},
    'poison': {'en': 'Poison', 'ru': 'Яд', 'tr': 'Zehir', 'de': 'Gift', 'es': 'Veneno', 'fr': 'Poison', 'pl': 'Trucizna', 'pt': 'Veneno'},
    'infection': {'en': 'Infection', 'ru': 'Заражение', 'tr': 'Enfeksiyon', 'de': 'Infektion', 'es': 'Infección', 'fr': 'Infection', 'pl': 'Infekcja',
                  'pt': 'Infecção'},
    'immune_until': {'en': 'Invulnerable', 'ru': 'Неуязвимость', 'tr': 'Hasar almaz', 'de': 'Unverwundbar', 'es': 'Invulnerable', 'fr': 'Invulnérable',
                     'pl': 'Nietykalność', 'pt': 'Invulnerável'},
    'speed_limit': {'en': 'Speed limit', 'ru': 'Предел скорости', 'tr': 'Hız sınırı', 'de': 'Tempolimit', 'es': 'Límite de velocidad',
                    'fr': 'Vitesse limitée', 'pl': 'Limit prędkości', 'pt': 'Limite de velocidade'},
    'speed_up': {'en': 'Speed boost', 'ru': 'Ускорение', 'tr': 'Hız artışı', 'de': 'Tempo-Schub', 'es': 'Aceleración', 'fr': 'Accélération',
                 'pl': 'Przyspieszenie', 'pt': 'Aceleração'},
    'shield_damage_taken': {'en': 'Weakened shields', 'ru': 'Ослабленный щит', 'tr': 'Zayıflamış kalkan', 'de': 'Geschwächte Schilde',
                            'es': 'Escudos debilitados', 'fr': 'Boucliers affaiblis', 'pl': 'Osłabione osłony', 'pt': 'Escudos enfraquecidos'},
    'damage_bonus': {'en': 'Marked target', 'ru': 'Помечен', 'tr': 'İşaretlendi', 'de': 'Markiert', 'es': 'Marcado', 'fr': 'Marqué', 'pl': 'Oznaczony',
                     'pt': 'Marcado'},
}
GOOD, BAD = 'good', 'bad'
EFFECT_COLOUR = {'slow': BAD, 'frozen': BAD, 'hit': BAD, 'weakness': BAD, 'poison': BAD, 'infection': BAD, 'speed_limit': BAD,
                 'shield_damage_taken': BAD, 'damage_bonus': BAD, 'immune_until': GOOD, 'speed_up': GOOD}


def name(key, lang):
    t = TEXT.get(key) or {}
    return t.get((lang or '')[:2]) or t.get('en') or key


def collect(w, now=None):
    """The hero's buffs now -> [{'k', 'loot', 'n', 'l', 't', 'c'}] (t: seconds left)."""
    now = now or time.time()
    lang = (w.client_lang() or '')[:2]
    out = []
    try:
        ship = w.lasers()
    except Exception:
        ship = []
    cfg = LASERS._fervor_cfg(ship)
    if cfg and w.anger.level and now < w.anger.until:          # Asmodeus Fervor
        lv = w.anger.level
        loot = next((l for l in ship if 'anger' in LASERS.LS.get(l, {})), '')
        out.append(dict(k='fervor', loot=loot, n=name('fervor', lang), l='%d/%d · +%d%%' % (lv, len(cfg['tier']), round(sum(cfg['tier'][:lv]) * 100)),
                        t=w.anger.until - now, c=GOOD))
    import world as WD
    for a, row in WD.ITEMS['laser_ammo'].items():                # IDB-125 ramp (whatever ammo is selected: it keeps its ramp for reset_sec)
        r = row.get('ramp')
        if not r or w.ramp[0] <= 1.0:
            continue
        left = r['reset_sec'] - (now - w.ramp[1])
        if left > 0:
            out.append(dict(k='ramp', loot=a, n=name('ramp', lang), l='x%.2f / x%g' % (w.ramp[0], r['maximum']), t=left, c=GOOD))
        break
    d = w.p.d
    for key, until in (('spaceball', (d.get('spaceball') or {}).get('bonus_until', 0)), ('tdm', (d.get('tdm') or {}).get('bonus_until', 0))):
        if until > now:
            out.append(dict(k=key, loot='', n=name(key, lang), l='', t=until - now, c=GOOD))
    st = d.get('ctb') or {}
    if st.get('prize_until', 0) > now and st.get('winner') == int(d['pilot'].get('factionId') or 0):
        out.append(dict(k='ctb', loot='', n=name('ctb', lang), l='', t=st['prize_until'] - now, c=GOOD))
    for kind, lst in list(w.hero_effects.d.items()):           # status effects on the hero
        if kind not in TEXT:
            continue
        live = [e for e in lst if now < e['end_time']]
        if not live:
            continue
        e = max(live, key=lambda x: x['end_time'])
        level = ''
        if kind in ('slow', 'hit', 'weakness'):
            level = '-%d%%' % round(sum(x.get('value', 0) for x in live) * 100) if kind != 'slow' else '-%d%%' % round(max(x.get('value', 0) for x in live) * 100)
        elif kind in ('speed_limit', 'speed_up'):
            level = '%d' % int(e.get('value', 0))
        out.append(dict(k='fx_' + kind, loot='', n=name(kind, lang), l=level, t=e['end_time'] - now, c=EFFECT_COLOUR.get(kind, BAD)))
    return out


def signature(lst, now=None):
    """What counts as a change: the entries, their levels and their ends (to the second; now: the moment the list was collected at)."""
    now = time.time() if now is None else now
    return [(e['k'], e['loot'], e['n'], e['l'], round(now + e['t']), e['c']) for e in lst]


def line(lst):
    return ('LegacyModule', {'message': TAG + json.dumps([dict(e, t=round(e['t'], 1)) for e in lst], ensure_ascii=False, separators=(',', ':'))})
