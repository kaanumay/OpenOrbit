"""Data and link errors test (E2, the 2026-10-22 gap scan; without a client): the key of EMAA-20, the Osmium ore type (migration, sale
price), the level 29 threshold; the client NPC id of the event gate aliens, the achievement type of the Birthday Gate; the fixed
id and readable row of the event titles; the Season Pass's "15 Battle Pass quests in the event" quests (condition 87 + subcondition 97); the RL row of
the rocket launcher ammunition; the "equip ready" message changing when entering and leaving the station, the invite block coming from the profile at login; the
quest giver's design by company and base type; the 20 quests that dropped in the wiki mapping; the pilot card and hangar detail coming from the profile.
Every message sent is encoded and decoded with protocol.py. No real profile is used.

Usage: python -I test_data_links.py
"""
import json, os, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_data_links_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL           # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])
import achievement as ACV         # noqa: E402
import world                  # noqa: E402
import legacy_protocol as EP    # noqa: E402
import event_gate as EKP   # noqa: E402
import quest_tracker as GT      # noqa: E402
import map_links as H            # noqa: E402
H.JUMP_DELAY_SEC = 0.3          # does not test the jump delay: instead of the recorded 3.05 s (like test_portal)
import shop as SHP           # noqa: E402
import battle_pass as BPS    # noqa: E402
import season as SE            # noqa: E402
import title_hunt as UA        # noqa: E402
from player_profile import Profile     # noqa: E402

DATA = os.path.join(SERVER, 'data')
load = lambda n: json.load(open(os.path.join(DATA, n), encoding='utf8'))


def roundtrip(msgs):
    """Can the messages go to the client: encode, decode."""
    for name, f in msgs:
        (pkt,) = P.Framer(client_side=False).feed(P.frame(P.encode_message(name, f)))
        mid, n, g, left, err = P.decode_message(pkt)
        assert not err and not left, (name, err)


def new_profile(name, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    st = game.TEMPLATE.station(map_id)
    pr.d['position'].update(mapId=map_id, x=st['posX'] if st else 10000, y=st['posY'] if st else 6000)
    if st:
        pr.d['pilot']['factionId'] = st['type']   # the pilot is of this base's company (E7: no service at an enemy base)
    return pr


def legs(msgs):
    return [f['message'] for n, f in msgs if n == 'LegacyModule']


# ------------------------------------------------------------------ data
def data():
    E = load('items.json')
    assert 'ammunition_laser_emaa-20' in E['laser_ammo'] and 'ammunition_laser_emma-20' not in E['laser_ammo']
    assert E['ores']['kinds']['28'] == 'resource_ore_osmium' and E['ores']['prices']['28'][0] == E['ores']['osmium_price']
    ep = dict(load('levels.json')['levels'])
    assert ep[29] == 2 * ep[28] == 1342177280000, (ep[28], ep[29])
    # event gate aliens: the client's NPC id (game.xml npcId; the Halloween 2015 achievement counts 151)
    ids, zero = {}, []

    def walk(o):
        if isinstance(o, dict):
            if 'npc_id' in o:
                ids[o['name']] = o['npc_id']
                if not o['npc_id']:
                    zero.append(o['name'])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(load('event_gates.json'))
    assert not zero, zero
    assert (ids['Demon Drone'], ids['Frightful Curcubitor'], ids['Revenant Slender'], ids['UFO']) == (151, 317, 262, 25)
    assert EKP.GATES['birthday']['gate_kind'] == 'BIRTHDAY'
    # quest giver: company and base type (lib_assets questgiver_n), the name is the company's character
    tpl = game.TEMPLATE.maps.get('5')
    if tpl:
        got = {}
        for m in (1, 9, 20, 24, 28, 17, 21, 25, 306, 307, 308):
            w = H.map_world(m, tpl)
            q = [x for x in w['entry'] if x['_m'] == 'AssetCreateCommand' and x['type']['typeValue'] == H.QUEST_GIVER]
            assert len(q) == 1, (m, q)
            got[H.name(m)] = (q[0]['designId'], q[0]['userName'])
        assert got == {'1-1': (3, 'Morgus Petterson'), '3-1': (9, 'Vanessa Arkadium'), '1-8': (4, 'Morgus Petterson'),
                       '2-8': (7, 'Reginald Crowley'), '3-8': (10, 'Vanessa Arkadium'), '1-5': (5, 'Morgus Petterson'),
                       '2-5': (8, 'Reginald Crowley'), '3-5': (11, 'Vanessa Arkadium'), 'BL-1': (12, 'Mysterious Outpost'),
                       'BL-2': (12, 'Mysterious Outpost'), 'BL-3': (12, 'Mysterious Outpost')}, got     # BL: official server recording 2026-10-27
    # the quests that dropped with the wiki's spelling (Metammorphosis, Witch Hunt, curly cut ...) and the one without a title being among the skipped
    G = load('quests.json')
    for q in (105011, 109012, 110004, 110007, 111011, 114007, 115004, 116008, 116015, 116019, 116020, 116021, 118003, 119001, 119007,
              119012, 120006, 120016, 120022, 121016):
        assert str(q) in G['quests'], q
    assert G['_skipped'].get('Good Advice') == 'no title in the client'
    print('data: EMAA-20, Osmium, level 29, NPC ids, BIRTHDAY, quest givers, 20 quests OK')


def osmium():
    pr = new_profile('osmium')
    pr.d.setdefault('other_items', {})['resource_ore_osmium'] = 12
    used = pr.cargo_used()
    pr._migrate()
    assert 'resource_ore_osmium' not in pr.d['other_items'] and pr.ore_count(28) == 12
    assert pr.cargo_used() == used + 12                     # the client's cargo total includes Osmium (profile.CARGO_ORES)
    assert world.ore_prices(0)[28] == 3000                  # sold at the refinery
    print('Osmium: migration from storage to ore, counts toward cargo')


def birthday():
    pr = new_profile('birthday')
    got = []
    pr.ach = lambda kind, **kw: got.append((kind, kw)) or []
    extra = EKP.EventGates(pr, lambda s: None)
    extra.gate('birthday')['start'] = 0
    extra.finish('birthday')
    assert ('gate', {'type': 'BIRTHDAY'}) in got, got
    print('Birthday Gate: achievement type BIRTHDAY')


def titles():
    pr = new_profile('title')
    key = 'title_worldboss_kill_june2026'
    ACV.TITLES.pop(key, None)
    ua = UA.TitleHunt(pr, None, lambda s: None)
    msgs = ua.grant_title(key)
    assert msgs == [], msgs        # the client has no title text (the LOT row came out nameless)
    tid = ACV.TITLES[key]
    assert 2000 <= tid < 32000 and ACV.TITLE_KEYS[tid] == key
    b = ACV.Achievements(pr, lambda s: None)
    n, f = b.list_cmd()
    titles = {t['key']: t['id'] for t in f['titleCommandList']}
    assert titles.get(key) == tid, titles
    roundtrip([(n, f)])                                            # the id fits in a short
    # reopening: the table starts empty, the selected title in the save is resolved when Achievements is set up
    with pr.lock:
        ACV.state(pr)['title'] = tid
    del ACV.TITLES[key], ACV.TITLE_KEYS[tid]
    b = ACV.Achievements(pr, lambda s: None)
    assert legs(b.title_msgs()) == ['0|n|t|%d|%d|%s' % (pr.user_id, tid, key)]
    # the 11 known event titles do not clash with each other or with those in the table
    keys = ['title_worldboss_kill_june2026', 'title_worldboss_rank_10_june2026', 'title_worldboss_rank_1_june2026',
            'title_worldboss_tier_june2026', 'title_mimesisMutiny202603-points-1', 'title_mimesisMutiny202603-points-2',
            'title_strikeandexit-aug2025', 'title_SpaceSearch-2025set1', 'title_SpaceSearch-2025set2',
            'title_blacklightRankings-sep2026set1', 'title_astralRankings-oct2026set1']
    ids = [ACV.title_id(k) for k in keys]
    assert len(set(ids)) == len(ids) and len(set(ACV.TITLES.values())) == len(ACV.TITLES)
    print('titles: fixed id, in the achievement window, selected on reopening, LOT row')


def season_quests():
    q87 = next(c for c in GT.conditions(SE.MISSIONS[700025]['definition']['rootCase']) if c['type'] == 87)
    real_active = CAL.active
    try:
        CAL.active = lambda now=None: set()
        assert not GT.during_event(q87)
        CAL.active = lambda now=None: {'halloween'}                  # NpcEvent type
        assert GT.during_event(q87)
        q23 = next(c for c in GT.conditions(SE.MISSIONS[700023]['definition']['rootCase']) if c['type'] == 87)
        assert not GT.during_event(q23)
        CAL.active = lambda now=None: {'hitac'}
        assert GT.during_event(q23)
    finally:
        CAL.active = real_active
    # when a Battle Pass quest finishes, "objective" goes to the Season Pass (like the link in the session); only the open event's quest advances
    CAL.configure(['x', '--event=halloween'])
    try:
        pr = new_profile('season')
        season, bl = SE.Season(pr, lambda s: None), BPS.BattlePass(pr, lambda s: None)
        season.ensure()
        season.st['seasonal'] = [700023, 700024, 700025]
        bl.ensure()
        bl.objective = lambda: season.event('objective')
        bl.event('kill', avatar='NPC', npc=317)                    # 500369: one Frightful Curcubitor
        assert 500369 in bl.st['done'], bl.st['done']
        val = lambda q: season.st['value'].get(str(q), {}).get(str(q * 100 + 1), 0)
        assert (val(700023), val(700024), val(700025)) == (0, 0, 1), season.st['value']
    finally:
        CAL.configure(['x', '--event=none'])
    # session link
    src = open(os.path.join(SERVER, 'game.py'), encoding='utf8').read()
    assert "self.ticket.objective = lambda: self.season.event('objective')" in src
    print('Season Pass 700023-700025: the Battle Pass quest counts in the open event')


def rocket_launcher():
    assert [EP.loot_kind(x) for x in ('ammunition_laser_lcb-10', 'ammunition_rocketlauncher_eco-10', 'ammunition_rocket_r-310',
                                      'ammunition_mine_acm-01')] == ['BAT', 'RL', 'ROK', 'LOT']
    pr = new_profile('rocket_launcher')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    out = m.reward('ammunition_rocketlauncher_eco-10', 7)
    assert '0|LM|ST|RL|ammunition_rocketlauncher_eco-10|7' in legs(out), legs(out)
    print('rocket launcher ammunition: RL row')


def equip_ready():
    pr = new_profile('equip', 1)
    sent = []
    st = game.TEMPLATE.station(1)
    w = world.World(pr, sent.extend, lambda s: None, 1, st)
    w.hero = world.Mover(st['posX'], st['posY'])
    eq = lambda: [(f.get('ready'), f.get('message')) for n, f in sent if n == 'EquipReadyCommand' or 'msg_equip' in f.get('message', '')]
    w.check_gates(time.time())
    assert eq() == [(True, None), (None, '0|n|MSG|3|2|msg_equip_ready|')], eq()
    del sent[:]
    w.check_gates(time.time())
    assert eq() == []                                              # does not go again unless it changes
    far = max(H.CORNERS, key=lambda c: (c[0] - st['posX']) ** 2 + (c[1] - st['posY']) ** 2)
    w.hero = world.Mover(10500, 6550) if not w.in_peace(10500, 6550) else world.Mover(*far)
    w.check_gates(time.time())
    assert eq() == [(False, None), (None, '0|n|MSG|3|2|msg_equip_not_ready|')], eq()
    roundtrip([m for m in sent if m[0] == 'EquipReadyCommand'])
    # the map was reloaded (resend calls check_gates): it goes again
    del sent[:]
    w.resend()
    assert [r for r, _ in eq() if r is not None] == [False], eq()
    # the ready bundle: no fixed "true" from the recording; the invite block from the profile
    pr.d['invite_block'] = True
    b = game.TEMPLATE.batch('ready', pr)
    assert not [n for n, f in b if n == 'EquipReadyCommand' or 'msg_equip' in str(f.get('message', ''))]
    assert [f['active'] for n, f in b if n == 'InvitationBlockModule'] == [True]
    print('equip ready: on entering and leaving the station; no fixed value in the ready bundle; invite block from the profile')


def pilot_card():
    import clan as KL
    real = game.PROFILE
    pr = game.PROFILE = new_profile('pilot')
    try:
        tpl = {'statusMessage': '', 'result': True, 'registrationDate': '2026-10-15 17:32:14.0', 'userId': 173635646, 'ranking': 0,
               'clanName': '', 'clanRank': 0, 'clanMemberCount': 0, 'rank': 1, 'playTime': 0, 'userName': 'x'}
        fake = types.SimpleNamespace(play_time=lambda: None, profile=pr)
        f = game.Session.pilot_bio(fake, [('InternalPilotBioUserProfileCommand', dict(tpl))])[0][1]
        assert f['registrationDate'] == pr.d['created'] + '.0' and f['userId'] == pr.user_id and f['ranking'] == 1
        assert (f['clanName'], f['clanMemberCount']) == ('', 0)
        # clan from the shared save (clan.py; 758ca190: the single-person 'klan' record in the profile is no longer read): the founded clan, a single member, rank 1
        pr.d['pilot']['credits'] = 10 ** 9
        r = KL.Clan(pr).found({'clanTag': 'YLN', 'clanName': 'Yalnızlar', 'clanDescription': ''})
        assert r[0][1]['success'], r
        f = game.Session.pilot_bio(fake, [('InternalPilotBioUserProfileCommand', dict(tpl))])[0][1]
        assert (f['clanName'], f['clanRank'], f['clanMemberCount']) == ('Yalnızlar', 1, 1), f
    finally:
        game.PROFILE = real
        KL.CLANS.clear()
    # hangar detail: hull %, the number of upgrade modules, speed from the ship data
    pr = new_profile('hangar')
    m = SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)
    if m.detail_tpl:
        g = pr.d['ship']
        g.update(hitPoints=g.get('hitMax', 1) // 2)
        n, t = m.detail_cmd()
        assert t['hull'] == round(100 * t['hp'] / t['maxHp']) and t['upgradeModuleCount'] == len(pr.loadout()['upgrades'])
        assert t['maxSpeed'] == m.stats()['display'], (t['maxSpeed'], m.stats())
        roundtrip([(n, t)])
    print('pilot card and hangar detail: from the profile')


def main():
    data()
    osmium()
    birthday()
    titles()
    season_quests()
    rocket_launcher()
    equip_ready()
    pilot_card()
    print('OK')


if __name__ == '__main__':
    main()
