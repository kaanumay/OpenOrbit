"""The clan window's data (user request 2026-11-23): the panel's Bots > Clans tab and the game's own clan window (the plugin's ClanWindow.cs
draws it in the same style: Information, Players, Management, Messages, Diplomacy, Company, Battle station) read the same summary.

summarize(every, bot_names, profile, member_max) -> [clan]: every = the clans' main records (clan.CLANS in the game server, clans.json of a bot
pack in the panel), bot_names = the lower-case names of the bots (to mark them), profile = the server player's profile dictionary (the player's
own clan is marked 'mine'; the battle stations come from its cbs.asteroids, shared), member_max = the most players in a clan (the panel's "Clan
members", clan.max_members; 50 when not given: 'member_max'). Only clans with a bot or the player in them; the player's first,
then the crowded ones. The fields: logo, members (rank, level, points, honor, EP, map, joined), ranks and rights, applications, treasury and its log,
budget, news and mail, diplomacy and requests, members by company, stations (deflector, modules, boosters), station statistics and log, the
bots' station plan.
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
_CBS = {}


def cbs_data():
    if not _CBS:
        try:
            with open(os.path.join(HERE, 'data', 'cbs.json'), encoding='utf8') as fh:
                _CBS.update(json.load(fh))
        except (OSError, ValueError):
            pass
    return _CBS


def station_name(aid):
    return next((a['name'] for a in cbs_data().get('asteroids', []) if str(a['uid']) == str(aid)), str(aid))


def _booster(a, kind, modules, now):
    """A station's booster module effect (%), as cbs.Station.booster_pct: from the start value to the module level's maximum over growth_hours."""
    D = cbs_data()
    if a.get('state') != 'built':
        return 0.0
    for y in (a.get('slots') or {}).values():
        m = modules.get(str(y.get('iid'))) or y.get('module')
        row = (D.get('modules') or {}).get((m or {}).get('loot'))
        if not m or not row or row.get('booster') != kind or y.get('install_end', 0) > now or m.get('hp', 1) <= 0:
            continue
        top = row['booster_percent'][max(0, min(len(row['booster_percent']) - 1, int(m.get('level', 0))))]
        b = D.get('booster') or {}
        t = (now - max(y.get('install_end', 0), a.get('founded', 0))) / (b.get('growth_hours', 20) * 3600.0)
        return round(min(top, b.get('start', 1.0) + (top - b.get('start', 1.0)) * max(0.0, min(1.0, t))), 2)
    return 0.0


def stations(k, profile, now):
    """The clan's battle stations (the server player's profile: cbs.asteroids, shared): name, map, built / building, deflector, modules, the
    honor / EP / damage boosters (cbs.Station.clan_info)."""
    import map_links as H
    cbs = (profile or {}).get('cbs') or {}
    names = {str(a['uid']): a for a in cbs_data().get('asteroids', [])}
    out = []
    for aid, a in sorted((cbs.get('asteroids') or {}).items(), key=lambda kv: int(kv[0])):
        if a.get('state') not in ('built', 'building') or a.get('owner') == 'rival' or a.get('clan') != k.get('id'):
            continue
        df, info = a.get('deflector') or {}, names.get(str(aid)) or {}
        out.append({'name': info.get('name', aid), 'map': H.name(info['map']) if info.get('map') else '', 'built': a['state'] == 'built',
                    'build_left': max(0, int(a.get('build_end', 0) - now)) if a['state'] == 'building' else 0,
                    'deflector': bool(df.get('on')), 'deflector_sec': int(df.get('sec', 0)), 'deflector_down': max(0, int(df.get('closed_until', 0) - now)),
                    'modules': len(a.get('slots') or {}), 'held': int(now - a['founded']) if a['state'] == 'built' and a.get('founded') else 0,
                    **{x: _booster(a, x, cbs.get('modules') or {}, now) for x in ('honor', 'ep', 'damage')}})
    return out


RIGHTS = ['hiremember', 'firemember', 'editranks', 'news', 'roundmail', 'tax', 'payout', 'diplo_start', 'diplo_end', 'diplo_war',
          'battle_station_replace_module', 'battle_station_deflector', 'battle_station_build']      # clan.RIGHTS


def _rights(k, me):
    """The player's rights in the clan (the leader has them all) -> list."""
    if not me or me not in (k.get('members') or {}):
        return []
    if k.get('leader') == me:
        return list(RIGHTS)
    rid = (k['members'][me] or {}).get('rank', 0)
    return next((list(r.get('rights') or []) for r in k.get('ranks') or [] if r.get('id') == rid), [])


def _others(k, every):
    """The other clans for the window's diplomacy list: id, tag, name, members, company, the present relation (type, id) and an open request
    (direction, type, id)."""
    rel = {d.get('clan'): d for d in k.get('diplomacy') or []}
    out, kid = [], k.get('id')
    for c in every.values():
        if c.get('id') == kid:
            continue
        d = rel.get(c.get('id'))
        r = next((x for x in k.get('diplomacy_requests') or [] if c.get('id') in (x.get('from_clan'), x.get('to'))), None)
        out.append({'id': c.get('id'), 'tag': c.get('tag', ''), 'name': c.get('name', ''), 'member': len(c.get('members') or {}),
                    'company': c.get('company', 0), 'relation': d.get('type') if d else None, 'relation_id': d.get('id') if d else None,
                    'pending': ('out' if r.get('from_clan') == kid else 'in') if r else None, 'pending_type': r.get('type') if r else None,
                    'request_id': r.get('id') if r else None})
    out.sort(key=lambda x: (x['relation'] is None, -x['member'], x['name'].lower()))
    return out


def summarize(every, bot_names, profile=None, member_max=None):
    import map_links as H
    every = {str(cid): k for cid, k in (every or {}).items()}
    names = set(bot_names or ())
    pilot = (profile or {}).get('pilot') or {}
    me = str(pilot.get('userName') or '').strip().lower()
    clan_name = lambda cid: (every.get(str(cid)) or {}).get('name', '') if cid else ''
    points = sorted(((sum(m.get('points', 0) for m in (k.get('members') or {}).values()), cid) for cid, k in every.items()), reverse=True)
    position = {cid: i + 1 for i, (_, cid) in enumerate(points)}
    now = time.time()
    out = []
    for cid, k in every.items():
        members = k.get('members') or {}
        bot = sum(1 for a in members if a in names)
        mine = bool(me) and me in members
        if not bot and not mine:
            continue
        s = k.get('cbs') or {}
        ranks = k.get('ranks') or []
        rank_by = {r.get('id'): r for r in ranks}
        order = {r.get('id'): i for i, r in enumerate(ranks)}
        people = []
        for key, m in members.items():
            r = rank_by.get(m.get('rank'))
            people.append({'name': m.get('name') or key, 'uid': int(m.get('uid') or 0), 'leader': key == k.get('leader'), 'rank': r.get('name') if r else None,
                           'rank_id': int(m.get('rank') or 0) if r else 0,
                           'level': m.get('level'), 'ep': m.get('ep', 0), 'honor': m.get('honor', 0), 'points': m.get('points', 0),
                           'joined': m.get('joined'), 'company': m.get('company'), 'bot': key in names, 'me': key == me,
                           'map': H.name(m['map']) if m.get('map') else '', 'order': -1 if key == k.get('leader') else order.get(m.get('rank'), 99)})
        people.sort(key=lambda x: (x['order'], -(x['points'] or 0), x['name'].lower()))
        stats = k.get('cbs_stats') or {}
        out.append({'id': k.get('id'), 'name': k.get('name', ''), 'tag': k.get('tag', ''), 'logo': k.get('logo'), 'company': k.get('company', 0),
                    'leader': (members.get(k.get('leader')) or {}).get('name', k.get('leader')), 'bot_leader': k.get('leader') in names,
                    'mine': mine, 'member': len(members), 'member_max': int(member_max or 50), 'bot': bot, 'position': position.get(cid),
                    'clan_count': len(every),
                    'points': sum(x['points'] or 0 for x in people), 'treasury': k.get('treasury', 0), 'tax': k.get('tax', 0),
                    'income': k.get('income', 0) if k.get('income_day') == time.strftime('%Y-%m-%d') else 0, 'budget': k.get('budget'),
                    'treasury_uri': int(k.get('treasury_uri') or 0), 'tax_uri': int(k.get('tax_uri') or 0),
                    'income_uri': int(k.get('income_uri') or 0) if k.get('income_uri_day') == time.strftime('%Y-%m-%d') else 0,
                    'founded': k.get('founded'), 'description': k.get('description', ''), 'recruit': not k.get('recruit_info'),
                    'members': people, 'rights': _rights(k, me) if mine else [], 'clans': _others(k, every) if mine else [],
                    'ts': k.get('ts', ''), 'recruit_status': int(k.get('purchase') or 0), 'recruit_info': int(k.get('recruit_info') or 0),
                    'my_company': int(pilot.get('factionId') or 0) if mine else 0,
                    'my_map': int(((profile or {}).get('position') or {}).get('mapId') or 0) if mine else 0,
                    'ranks': [{'id': r.get('id'), 'name': r.get('name'), 'rights': r.get('rights') or []} for r in ranks],
                    'applications': [{'id': x.get('id'), 'name': x.get('first_name') or x.get('name'), 'text': x.get('text', ''), 'date': x.get('date')}
                                     for x in k.get('applications') or []],
                    'news': [{'name': x.get('name', ''), 'text': x.get('text', ''), 'date': x.get('date')} for x in (k.get('clan_news') or [])[:40] if x.get('text')],
                    # the player's own clan: the mail the client shows them (to everyone or to them, not deleted by them; clan.mails)
                    'mail': [{'id': x.get('id'), 'who': int(x.get('who') or 0), 'name': x.get('name', ''), 'subject': x.get('subject', ''),
                              'text': x.get('text', ''), 'date': x.get('date'), 'private': bool(x.get('recipient'))}
                             for x in (k.get('messages') or []) if not mine or (x.get('recipient') in (None, me)
                                                                                  and me not in (x.get('deleted_by') or ()))][:40],
                    # credits and uridium (clan.payout_uri keeps its own log) together, the newest first
                    'treasury_log': sorted([{'date': x.get('insertDate'), 'from': x.get('fromName', ''), 'to': x.get('toName', ''),
                                             'credits': x.get('credits', 0), 'currency': cur, 'type': x.get('moneyType', ''),
                                             'reason': '' if cur == 'uridium' else x.get('reason', '')}
                                            for cur, log in (('credits', k.get('treasury_log')), ('uridium', k.get('treasury_log_uri')))
                                            for x in (log or [])[:40]], key=lambda x: x['date'] or '', reverse=True)[:40],
                    'diplomacy': [{'id': x.get('id'), 'type': x.get('type'), 'name': x.get('name') or clan_name(x.get('clan')), 'date': x.get('date'),
                                   'end': x.get('end_time'), 'text': x.get('text', ''), 'ours': x.get('from_clan') == k.get('id')}
                                  for x in k.get('diplomacy') or []],
                    'requests': [{'id': x.get('id'), 'type': x.get('type'), 'incoming': x.get('to') == k.get('id'), 'date': x.get('date'),
                                  'text': x.get('text', ''), 'name': clan_name(x.get('from_clan') if x.get('to') == k.get('id') else x.get('to'))}
                                 for x in k.get('diplomacy_requests') or []],
                    'companies': {str(c): sum(1 for x in people if x['company'] == c) for c in (1, 2, 3)},
                    'stations': stations(k, profile, now),
                    'station_stats': {'all': stats.get('all', 0), 'max_count': stats.get('max_count', 0), 'demolished': stats.get('demolished', 0),
                                      'longest_sec': stats.get('longest_sec', 0)},
                    'station_log': [{'date': x.get('date'), 'type': x.get('type', ''), 'station': x.get('stationName', ''), 'map': x.get('mapName', ''),
                                     'user': x.get('userName', ''), 'opponent': x.get('opponentClanName', '')} for x in (k.get('cbs_log') or [])[:40]],
                    'seen_stations': [station_name(a) for a, x in (s.get('seen') or {}).items() if x == 'built'],
                    'race': station_name(s['target']) if s.get('target') else None, 'plan': s.get('plan') or []})
    out.sort(key=lambda x: (not x['mine'], -x['member'], x['name']))
    return out
