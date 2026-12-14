"""Wiki audit HANDOVER test (belgeler/wiki/tam/_uygulama/DEVIR.json: the changes the flows left to other files; without a client):
- aliens: Rocketeer's rocket ability was removed from the gates (the ability of npc_id 158 is in alien_abilities.json), Agatus and Strokelight
  Barrage's ACM-1 mines (health threshold, cooldown, maximum count, position), Boss Curcubitor's reversed controls and sticky bomb, Gygerim
  Overlord's death beam (only to a far player), the unstable module drop of the Chaos aliens and the Chaos Cubikon CPU;
- items: WIZ-X's Snowman window (kardan_adam), SG3N-P01/PX01 in the Galaxy Gate first-completion pool, the three resources beside Diametrion
  in the ggRewards guide;
- shop and quests: Glacial Fragment, the Proxium boosters and Ultimate Proxium Booster rows, the Permafrost quests (kill the UFO,
  collect 200 Proxium - counted from the UFO / Ufonit box, collect the recipe), Compromising Invasion having no gate reward;
- clan: the panel setting of the 48-hour rule; the panel event descriptions.
No real profile or settings are used.

Usage: python -I test_wiki_handover.py
"""
import ast, json, os, random, re, sys, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.insert(0, HERE)
import test_wiki_alien as TA      # (game, calendar and session setup; direct world)
import test_wiki_gate2 as TG2     # (the Permafrost box at session level)
import test_pve_modes as TP     # noqa: E402
import settings as SET                 # noqa: E402
import booster as BST             # noqa: E402
import world                      # noqa: E402
import ship_module as GM           # noqa: E402
import quest as GR                # noqa: E402
import galaxy_gates as GT                 # noqa: E402
import clan as KL                 # noqa: E402
import shop as SHP               # noqa: E402
import event_calendar as CAL               # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
import alien as ALN               # noqa: E402
import web                        # noqa: E402
from player_profile import Profile         # noqa: E402

SET.configure(path=False)
T = world.CFG['types']
E = world.ITEMS
DATA = os.path.join(SERVER, 'data')
ACM = 'ammunition_mine_acm-01'
PROXIUM = 'resource_collectable_proxium'


def load(name):
    return json.load(open(os.path.join(DATA, name), encoding='utf8'))


def hull(pr):
    return pr.d['ship']['hitPoints']


def mines_of(w, n):
    return [m for m in w.items.mines.values() if m['owner'] == n.id]


# ------------------------------------------------------------------ gates and event gates
def gate_data():
    # ALIENS-8: Streuner Rocketeer's Seeker Rocket is in the ability table (npc_id 158); the gate kinds do not give the rocket separately, damage 0 (not counted twice)
    rocketeers = [a for w in GT.GATES['streuner']['waves'] for a in w['alien_spawns'] if a['npc_id'] == 158]
    assert rocketeers and all('behavior' not in a and a['damage'] == 0 for a in rocketeers)
    assert 158 in ALN.ABILITIES and 'periodic_summon' in ALN.ABILITIES[158]
    perma = load('event_gates.json')['gates']['permafrost']
    rocket = [a for w in perma['waves'] for a in w['alien_spawns'] if a['npc_id'] == 158]
    assert rocket and all('behavior' not in a and a['damage'] == 0 for a in rocket)
    # QUESTS-74: Compromising Invasion's reward is from quest 122106; no reward in the gate and no once rule
    invasion = load('event_gates.json')['gates']['invasion']
    assert 'reward' not in invasion and 'once' not in invasion['rule'] and invasion['rule']['level'] == 22
    # EQUIPMENT-19: SG3N-P01 / PX01 in the first-completion bonus pool
    txt = open(os.path.join(DATA, 'gates.json'), encoding='utf8').read()
    assert 'equipment_generator_shield_sg3n-p01' in txt and 'equipment_generator_shield_sg3n-px01' in txt
    print('gate data: Rocketeer, Compromising Invasion, SG3N pool: OK')


def gg_rewards():
    xml = web.gate_rewards_xml()
    alpha = re.search(r'<gate name="alpha">(.*?)</gate>', xml).group(1)
    item = lambda loot: re.search(r'<item id="%s" chance="(\d+)" min="(\d+)"/>' % loot, alpha)
    di = item('resource_collectable_diametrion')
    assert di and di.group(2) == '70'
    for loot, mn in (('resource_collectable_kyhalon', 8), ('resource_collectable_tetrathrin', 8), ('resource_collectable_bifenon', 6)):
        it = item(loot)
        assert it and int(it.group(2)) == mn and int(it.group(1)) >= 1, loot       # the three resources that come with Diametrion
    print('ggRewards: Diametrion and the three resources beside it: OK')


# ------------------------------------------------------------------ alien abilities
def drop_mine(pr):
    w = TA.new_world(pr, 22)
    hx, hy = 10000, 6000
    now = time.time()
    # Agatus (npc_id 260): when its health drops below 50% it drops ACM-1, every 15 s, at most 4
    assert ALN.ABILITIES[260]['drop_mine']['mine'] == ACM
    net = w.spawn_npc_at('event_agatus_x3', hx + 700, hy)
    assert 'drop_mine' in net.behavior
    net.engaged = True
    w.alien.tick(now)
    assert not mines_of(w, net), 'health full: no mine'
    net.hp = int(net.d['hp'] * 0.4)
    w.alien.tick(now)
    own = mines_of(w, net)
    assert len(own) == 1 and own[0]['loot'] == ACM and own[0]['owner'] == net.id
    ax, ay = net.mover.pos(now)
    assert (own[0]['x'], own[0]['y']) == (ax, ay), "at the alien's position"
    w.alien.tick(now + 5)
    assert len(mines_of(w, net)) == 1, '15 s cooldown'
    for k in range(1, 8):
        w.alien.tick(now + 16 * k)
    assert len(mines_of(w, net)) == 4, 'at most 4 at a time'
    net.engaged = False
    net.ab['mine'] = 0
    w.items.mines.clear()
    w.alien.tick(now + 200)
    assert not w.items.mines, 'it does not drop when not fighting'
    for x in list(w.npcs.values()):
        w.remove_npc(x)
    # Strokelight Barrage (npc_id 266): at low health (20%) within 250-500 units around the player, at most 3
    sb = w.spawn_npc_at('320', hx + 700, hy)
    sb.engaged = True
    sb.hp = int(sb.d['hp'] * 0.5)
    w.alien.tick(now)
    assert not mines_of(w, sb), 'no mine at 50% health (threshold 20%)'
    sb.hp = int(sb.d['hp'] * 0.15)
    w.alien.tick(now)
    own = mines_of(w, sb)
    assert len(own) == 1
    hxy = w.hero_pos(now)
    d = ((own[0]['x'] - hxy[0]) ** 2 + (own[0]['y'] - hxy[1]) ** 2) ** 0.5
    assert 249 <= d <= 501, d
    for k in range(1, 6):
        w.alien.tick(now + 21 * k)
    assert len(mines_of(w, sb)) == 3
    w.stop()
    print('mine dropping (Agatus, Strokelight Barrage): OK')


def death_beam(pr):
    w = TA.new_world(pr, 22)
    hx, hy = 10000, 6000
    now = time.time()
    assert ALN.ABILITIES[128]['death_beam'] == dict(damage=60000, interval_sec=2, distance=1500)
    for tip in ('eg_invasion_7_0', 'eg_quarantine_1_1'):          # the Gygerim Overlord of Compromising Invasion and Quarantine Zone
        assert T[tip]['npc_id'] == 128 and 'death_beam' in world.NPC(1, tip, 0, 0).behavior
    ov = w.spawn_npc_at('eg_invasion_7_0', hx + 2500, hy)
    ov.engaged = True
    h0 = hull(pr)
    w.alien.tick(now)
    dmg = h0 - hull(pr)
    assert 48000 <= dmg <= 72000, dmg                          # 60,000 x 80-120%
    w.alien.tick(now + 1)
    assert h0 - hull(pr) == dmg, '2 s cooldown'
    ov.mover = world.Mover(hx + 1000, hy)                      # no beam falls on a nearby player
    ov.ab['beam'] = 0
    h1 = hull(pr)
    w.alien.tick(now + 3)
    assert hull(pr) == h1
    ov.mover = world.Mover(hx + 2500, hy)
    w.alien.tick(now + 6)
    assert hull(pr) < h1, 'again when moving away'
    w.stop()
    print('Gygerim Overlord death beam: OK')


def curcubitor(pr):
    w = TA.new_world(pr, 22)
    hx, hy = 10000, 6000
    now = time.time()
    y = ALN.ABILITIES[108]
    assert y['reverse_controls'] == dict(hp_ratio=0.5, sec=5) and y['sticky_bomb']['damage'] == 120000 and y['sticky_bomb']['group'] == 1
    c = w.spawn_npc_at('event_boss_curcubitor_x2', hx + 400, hy)
    assert c.behavior['reverse_controls'] and c.behavior['sticky_bomb']
    c.shield = 0
    i = len(TA.SENT)
    w.hit_npc(c.id, 1000, 1)
    assert not [f for f in TA.since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS and f['activated']]
    c.hp = int(c.d['hp'] * 0.45)
    w.hit_npc(c.id, 1000, 1)
    on = [f for f in TA.since(i, 'VisualModifierCommand') if f['modifier'] == ALN.MIRRORED_CONTROLS and f['activated']]
    assert len(on) == 1, 'controls reversed at half health'
    c.engaged = True
    t0, n0 = time.time(), len(w.timers)
    w.alien.tick(t0)
    assert c.ab['bomb'] > t0 + 29
    c.ab['bomb'] = 0
    w.alien.tick(t0)
    assert len(w.timers) == n0 + 1, 'the sticky bomb was set'
    w.stop()
    print('Boss Curcubitor abilities: OK')


def chaos_modules(pr):
    T_ = T
    chaos = [k for k in T_ if any(l.startswith('equipment_shipupgrade_') for l in T_[k].get('extra_reward', {}))]
    assert len(chaos) == 17 and {'event_awakened_overlord', 'event_sheer_chaos_protegit', 'event_cubikon_chaos'} <= set(chaos)
    for k in chaos:
        rows = {l: s for l, s in T_[k]['extra_reward'].items() if l.startswith('equipment_shipupgrade_')}
        assert all(isinstance(s, dict) and s['count'] == 1 and s['probability'] == (0.08 if 'sheer' in k else 0.02) for s in rows.values()), k
    assert 'equipment_shipupgrade_hp-x2' in T_['event_sheer_chaos_protegit']['extra_reward']          # Sheer Chaos Protegit'in havuzuna HP-X2 / SHD-X2
    # the real drop: the extra reward enters the inventory as an unstable module (shop._reward -> ship_module)
    w = TA.new_world(pr, 22)
    m = SHP.Shop(pr, TA.game.TEMPLATE.replies, lambda s: None)
    w.grant = m.reward
    for loot in ('equipment_shipupgrade_dmg-xu02', 'equipment_shipupgrade_hp-zpve', 'equipment_shipupgrade_spc-x1'):
        before = [k for k, v in pr.d['items'].items() if v == loot]
        random.seed(5)
        w.extra_loot(types.SimpleNamespace(d={}), {loot: {'count': 1, 'probability': 1.0}})
        got = [k for k, v in pr.d['items'].items() if v == loot and k not in before]
        assert len(got) == 1, loot
        rec = GM.state(pr, got[0])
        assert rec['right'] >= 1 and rec['ships'] and rec['attribute'], loot
    # low chance: does not drop
    n0 = len(pr.d['items'])
    with TG2.Fixed(0.99):
        w.extra_loot(types.SimpleNamespace(d={}), {'equipment_shipupgrade_dmg-xu02': {'count': 1, 'probability': 0.02}})
    assert len(pr.d['items']) == n0
    w.stop()
    # EQUIPMENT-6: the Chaos Cubikon CPU summons the Chaos Cubikon (kind etk_cubikon_kaos)
    assert E['combat_items']['alien_cpu']['ammunition_specialammo_alien-cpu-cubikon']['kinds'] == ['event_cubikon_chaos']
    print('Chaos unstable modules and Cubikon CPU: OK')


# ------------------------------------------------------------------ items, shop, events
def wizx_snowman():
    wiz = E['rockets']['ammunition_specialammo_wiz-x']['look_chances']
    assert 'snowman' in wiz and 'winter' not in wiz
    ev = load('events.json')['events']
    assert 'snowman' in ev and ev['snowman']['name'].startswith('Snowman')
    print('WIZ-X kardan_adam: OK')


def store():
    pr = Profile(TA.game.TEMPLATE.entry.get('seed'), os.path.join(TA.TMP, 'devir_dukkan.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.premium = False
    m = SHP.Shop(pr, TA.game.TEMPLATE.replies, lambda s: None)
    listed = lambda loot, cat: next((it for it in m.shop_list(cat)[1]['itemList'] if it['lootId'] == loot), None)
    spend = lambda f: (lambda u0: (f(), u0 - pr.d['pilot']['uridium'])[1])(pr.d['pilot']['uridium'])
    gf = 'resource_collectable_glacial-fragment'
    assert listed(gf, 'extras')['price'] == [5000.0]                       # GATES_PVE-18: wiki 5,000 U
    for loot in ('booster_dropch-b01', 'booster_rwrddbl-b01', 'deal_proxiumBooster'):
        assert listed(loot, 'booster'), loot
    assert E['payment_packages']['deal_proxiumBooster'] == [['booster_dropch-b01', 4], ['booster_rwrddbl-b01', 4]]
    assert spend(lambda: m.buy(gf, 2, 'extras', 'extras')) == 10000 and pr.resource(gf) == 2
    assert spend(lambda: m.buy('booster_dropch-b01', 1, 'booster', 'booster')) == 10000
    assert 3 * 3600 - 100 < BST.left(pr, 'booster_dropch-b01') <= 3 * 3600
    assert spend(lambda: m.buy('deal_proxiumBooster', 1, 'booster', 'booster')) == 24000
    # Ultimate Proxium Booster adds both for 4 hours each (added to the existing 3 hours)
    assert 7 * 3600 - 100 < BST.left(pr, 'booster_dropch-b01') <= 7 * 3600
    assert 4 * 3600 - 100 < BST.left(pr, 'booster_rwrddbl-b01') <= 4 * 3600
    mods = pr.mods()
    assert abs(mods['proxium_chance'] - 0.25) < 1e-9 and abs(mods['proxium'] - 1.0) < 1e-9
    print('Glacial Fragment and Proxium booster rows: OK')


def permafrost_quests():
    data = load('quest_extras.json')
    q = {int(k): v for k, v in data.items() if k.isdigit()}
    for qid in (506233, 506234, 506235):
        assert qid in GR.QUESTS and not GR.QUESTS[qid].get('event'), qid           # always open with the gate CPU: the quest is always open
    assert GR.QUESTS[506234]['previous'] == [506233] and GR.QUESTS[506235]['previous'] == [506234]
    conds = lambda qid: [(c['type'], c['matches'], c['targetValue']) for c in GR.conditions(GR.QUESTS[qid]['root'])]
    assert conds(506233) == [(GR.KILL_NPC, ['25'], 1)] or conds(506233)[0][2] == 1
    assert conds(506234) == [(67, [PROXIUM], 200)]
    assert conds(506235)[0][2] == 2
    rew = lambda qid: {l: n for l, n in GR.QUESTS[qid]['rewards']}
    assert rew(506233)['booster_dropch-b01'] == 1 and rew(506233)['currency_uridium'] == 500
    assert rew(506234)['resource_collectable_glacial-fragment'] == 2
    assert rew(506235)['equipment_weapon_laser_lf-4-unstable'] == 1
    # 506234: the Proxium from a UFO / Ufonit box counts toward the quest (the world's event box 'loot' event)
    CAL.configure(['x', '--event=none'])
    pr = TP.new_profile('carryover_px', map_id=1)
    pr.d['quests']['done'].append(506233)
    o = TP.Session(pr)
    try:
        o.s.send(o.s.quest.accept(506234))                           # (taken next to the quest giver: directly instead of a request)
        assert '506234' in o.s.quest.st['active']
        w = o.w
        x, y = w.hero_pos(time.time())
        h = w.drop_box('PERMAFROST_AA', x, y, None, 600)
        w.boxes[h]['event'] = TG2.alien('permafrost', '5', 'Ufonit')['box']
        with TG2.Fixed(0.0):
            assert w.take_box(h) is not False
        got = pr.resource(PROXIUM)
        assert 7 <= got <= 15
        prog = o.s.quest.st['active']['506234']
        assert got in (prog.values() if isinstance(prog, dict) else prog), (got, prog)
    finally:
        o.stop()
    print('Permafrost quests (506233-506235) and the Proxium count: OK')


def clan_setting():
    assert SET.DEFAULTS['clan_cooldown'] is True
    k = types.SimpleNamespace(p=types.SimpleNamespace(d={'clan_left_at': time.time()}))
    assert KL.Clan.blocked(k), '48-hour block after leaving while on'
    SET._state['d'] = {'clan_cooldown': False}
    try:
        assert not KL.Clan.blocked(k), 'no wait while off'
    finally:
        SET._state['d'] = {}
    print('clan 48-hour setting: OK')


def panel_descriptions():
    src = open(os.path.join(SERVER, 'panel', 'panel.py'), encoding='utf8').read()
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'EVENT_DESCRIPTIONS' for t in n.targets))
    desc = ast.literal_eval(node.value)
    for key in ('thanksgiving', 'thanksgiving_ice', 'thanksgiving_gg_double', 'snowman', 'fever_black_light', 'astral_ascension', 'spacecup'):
        assert desc.get(key), key
    assert 'Black Light Fever' in desc['fever'] and 'Roast Turkey' in desc['thanksgiving']
    print('panel event descriptions: OK')


def main():
    gate_data()
    gg_rewards()
    wizx_snowman()
    pr = Profile(TA.game.TEMPLATE.entry.get('seed'), os.path.join(TA.TMP, 'devir.json'))
    pr.d['position'].update(mapId=22, x=10000, y=6000)
    drop_mine(pr)
    death_beam(pr)
    curcubitor(pr)
    chaos_modules(pr)
    store()
    permafrost_quests()
    clan_setting()
    panel_descriptions()
    print('OK: wiki audit HANDOVER')


if __name__ == '__main__':
    main()
