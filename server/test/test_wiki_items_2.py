"""Wiki scan ITEMS2 test (weapons, equipment, P.E.T./drone, key packages; no client):
- lasers (SILAHLAR-1, 2, 6, 7, 13, UZAYLILAR-10, 22, HARITALAR-9): Caucasus 200 + 100 (overdrive, +15% only on the base), Prometheus x3.5
  against Black Light aliens (applies to overdrive too), Paritydrill/Magmadrill flat +5 (after multipliers), JOB-100 x2 against the player, EMAA-20 /
  AA-1 against the Cyborg;
- event ammunition multipliers (SILAHLAR-3, 4, 5, ETKINLIKLER-17): UCB-100 / CC-C / RSB-75, against the listed aliens while the event runs;
- mine, rocket, WIZ-X (SILAHLAR-8, 11, 12, 14, ETKINLIKLER-23): the shield cap is lifted, no Rocket Fusion on the Hellstorm, BDR-1211 4,000 against the player,
  WIZ-X event designs and 30%;
- infection and Serum CPU (SILAHLAR-15, EKIPMAN-5), technologies (EKIPMAN-1, 2, 3), boosters (EKIPMAN-4, 15, 16), Ghostifier (EKIPMAN-18);
- shop (ETKINLIKLER-26, EKIPMAN-19, DRON_PET-10, 14, 19, KUTULAR-36), the minimum drone count of formations (DRON_PET-9), Seprom/Osmium (URETIM-7);
- P.E.T. (DRON_PET-1 ... 8): the HEAT bar and its gain, the fuel table, generator slots, repair, renaming, fuel sale, level 4 gear.
The real profile is not used.

Usage: python -I test_wiki_items_2.py
"""
import json, math, os, random, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
sys.path.append(HERE)        # for local_only
TMP = tempfile.mkdtemp(prefix='do_wiki_items2_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL          # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are date-independent: --event=none does not turn off weekly events tied to a day (gg_hafta_sonu_* ...); for the current moment only forced, yearly and every-day-open ones are on (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events off (tests are date-independent)
import booster as BOOSTER     # noqa: E402
import world as world_module                  # noqa: E402
import extras as EX           # noqa: E402
import lasers as LASERS         # noqa: E402
import shop as SHP           # noqa: E402
import pet as PETM            # noqa: E402
import player_profile as PF           # noqa: E402
import combat_items as CIT       # noqa: E402
import technology as TECH       # noqa: E402
import skill_tree as SKL          # noqa: E402
from player_profile import Profile     # noqa: E402
import local_only             # noqa: E402

E = world_module.ITEMS
LS = E['lasers']
SENT, LOCK = [], threading.Lock()
LF3, CAUC, PRL = 'equipment_weapon_laser_lf-3', 'equipment_weapon_laser_caucasus', 'equipment_weapon_laser_pr-l'
LF4PD, LF4MD = 'equipment_weapon_laser_lf-4-pd', 'equipment_weapon_laser_lf-4-md'
LCB, MCB, UCB = 'ammunition_laser_lcb-10', 'ammunition_laser_mcb-50', 'ammunition_laser_ucb-100'
CCC, RSB = 'ammunition_laser_spacecup_group-c', 'ammunition_laser_rsb-75'


def send(msgs):
    with LOCK:
        for n, f in msgs:
            mid, name, back, left, err = P.decode_message(P.encode_message(n, f))
            assert name == n and not left and not err, (n, left, err)
            SENT.append((n, back))


def since(i, name=None):
    with LOCK:
        return [f for n, f in SENT[i:] if name is None or n == name]


def new_profile(name, map_id=1):
    pr = Profile(game.TEMPLATE.entry.get('seed'), os.path.join(TMP, name + '.json'))
    pr.d['pilot'].update(uridium=10 ** 8, credits=10 ** 9)
    pr.premium = False
    pr.d['position'].update(mapId=map_id, x=10000, y=6000)
    pr.d['ores'] = []
    pr.hint = lambda kind: []
    return pr


def shop(pr):
    return SHP.Shop(pr, game.TEMPLATE.replies, lambda s: None)


def world(pr, map_id=1):
    w = world_module.World(pr, send, lambda s: None, map_id, None)
    w.stats_msgs = lambda: []
    w.npcs.clear()
    hx, hy = next((x, y) for x in range(6000, 15000, 500) for y in range(4000, 9000, 500) if not w.in_peace(x, y))
    w.hero = world_module.Mover(hx, hy)
    return w


def named(name, tip=None):
    return types.SimpleNamespace(d={'name': name}, tip=tip)


class Det:
    """Turns off damage randomness (damage_random [1, 1])."""

    def __enter__(self):
        self.old = E['damage_random']
        E['damage_random'] = [1.0, 1.0]

    def __exit__(self, *a):
        E['damage_random'] = self.old


def lasers(pr, loots):
    pr.d['equipment'] = {'laser': list(loots)}
    pr.d['drone_equipment'] = []


# ------------------------------------------------------------------ lasers
def laser_list():
    """SILAHLAR-1, 2, 6, 7, 13, UZAYLILAR-10, 22, HARITALAR-9."""
    # Caucasus: 200 + 100 every 5 s; +15% against aliens only on the base (fandom DPS 250 = 200 x 1.15 + 100)
    assert LS[CAUC] == {'damage': 200, 'extra_damage_5sec': 100, 'alien_bonus': 0.15, '_note': LS[CAUC]['_note']}
    pr = new_profile('laser')
    lasers(pr, [CAUC])
    w = world(pr)
    star = named('-=[ Streuner ]=-')
    with Det():
        t = time.time()
        first = w.laser_damage(LCB, star, t)[0]
        second = w.laser_damage(LCB, star, t + 1)[0]
        third = w.laser_damage(LCB, star, t + 5.5)[0]
        pvp = w.laser_damage(LCB, None, t + 20, pvp=True)[0]
        assert abs(first - 330) <= 1 and abs(second - 230) <= 1 and abs(third - 330) <= 1, (first, second, third)
        assert pvp == 300, pvp                      # no +15% against the player, overdrive is there (200 + 100)

        # Prometheus: x3.5 against Black Light aliens, applies to overdrive too; 210 + 200 against the others
        lasers(pr, [PRL])
        w = world(pr)
        t = time.time()
        bl = named('\\\\ Purpose XXI //')
        assert abs(w.laser_damage(LCB, bl, t)[0] - (210 * 3.5 + 200 * 3.5)) <= 1       # 1,435
        assert abs(w.laser_damage(LCB, bl, t + 1)[0] - 210 * 3.5) <= 1
        assert abs(w.laser_damage(LCB, star, t + 6)[0] - (210 + 200)) <= 1
        assert LASERS.overdrive([PRL], bl) == 700 and LASERS.overdrive([PRL], star) == 200 and LASERS.overdrive([PRL], bl, pvp=True) == 200

        # Paritydrill: +5 after multipliers (wiki: 3 x LF-4-PD, MCB-50 -> 230 x 3 x 3 + 3 x 5 = 2085); Magmadrill against the player
        lasers(pr, [LF4PD] * 3)
        w = world(pr)
        assert w.laser_damage(MCB, star, time.time())[0] == 2085
        assert LASERS.hit(LF4PD, star) == 230 and LASERS.flat_extra([LF4PD] * 3) == 15 and LASERS.flat_extra([LF4PD], pvp=True) == 0
        lasers(pr, [LF4MD] * 3)
        w = world(pr)
        assert w.laser_damage(MCB, None, time.time(), pvp=True)[0] == 230 * 3 * 3 + 15
        assert w.laser_damage(MCB, star, time.time())[0] == 230 * 3 * 3                      # no +5 against the alien
        assert LASERS.hit(LF4MD, None, pvp=True) == 230 and LASERS.flat_extra([LF4MD] * 3, pvp=True) == 15

        # JOB-100: x2 against players, x3.5 against aliens; EMAA-20 x7 against the Cyborg (the Mimesis too), x4 against the others
        lasers(pr, [LF3])
        w = world(pr)
        one = w.laser_damage(LCB, star, time.time())[0]
        assert E['laser_ammo']['ammunition_laser_job-100']['pvp_multiplier'] == 2
        job = 'ammunition_laser_job-100'
        assert abs(w.laser_damage(job, star, time.time())[0] - 15 - 3.5 * (one - 15)) <= 4      # LF-3: flat +15 against the alien (after the multiplier)
        assert abs(w.laser_damage(job, None, time.time(), pvp=True)[0] - 2 * w.laser_damage(LCB, None, time.time(), pvp=True)[0]) <= 2
        emaa = 'ammunition_laser_emaa-20'
        cy, mim = named('-=[ Cyborg Troublemaker ]=-'), named('-=[ Raging Mimesis ]=-')
        k = lambda t, x: w.laser_damage(emaa, t, time.time())[0] - 15 - x * (one - 15)       # LF-3 flat +15 after the multiplier
        assert abs(k(cy, 7)) <= 7 and abs(k(mim, 7)) <= 7
        assert abs(k(star, 4)) <= 4

    # AA-1 / AAP-1 (UZAYLILAR-10): the same multiplier against the Cyborg as against the Mimesis
    assert abs(LASERS.hit('equipment_weapon_laser_aa-1', named('-=[ Cyborg ]=-')) - 305) < 0.1
    assert abs(LASERS.hit('equipment_weapon_laser_aa-1', named('-=[ Raging Mimesis ]=-')) - 305) < 0.1
    assert LASERS.hit('equipment_weapon_laser_aa-1', star) == 180
    assert abs(LASERS.hit('equipment_weapon_laser_aap-1', named('-=[ Cyborg ]=-')) - 525) < 0.1
    # Prometheus coverage (UZAYLILAR-22, HARITALAR-9): eight names including Purpose XXI, Abide, Steadfast, Strokelight, all in the game
    tab = LS[PRL]['target_multiplier']
    assert set(tab) == {'Impulse', 'Attend', 'Invoke', 'Behemoth', 'Purpose', 'Abide', 'Steadfast', 'Strokelight'} and set(tab.values()) == {3.5}
    npc = json.load(open(os.path.join(SERVER, 'data', 'npc.json'), encoding='utf8'))['types']
    for name in tab:
        hit = [k for k, v in npc.items() if LASERS.name_match({name: 1}, named(v['name']))]
        assert hit, name
        assert all(LASERS.name_match(tab, named(npc[k]['name'])) == 3.5 for k in hit), name
    assert LASERS.name_match(tab, named('-=[ Streuner ]=-')) is None
    print('lasers: Caucasus 200 + 100, Prometheus x3.5 (overdrive included, eight Black Light names), +5 flat, JOB-100, EMAA-20/AA-1 Cyborg')


# ------------------------------------------------------------------ event ammunition multipliers
def event_ammo():
    """SILAHLAR-3, 4, 5, ETKINLIKLER-17: while the event runs UCB-100 / CC-C / RSB-75 hit the listed aliens harder than usual."""
    T = E['event_ammo']
    assert set(k for k in T if not k.startswith('_')) == {'immortal_union', 'prosperous', 'protegit', 'empyrian', 'hitac'}
    assert T['empyrian'][UCB]['multiplier'] == 7.5 and T['prosperous'][UCB]['multiplier'] == 7.5 and T['prosperous'][CCC]['multiplier'] == 7.5
    assert T['protegit'][UCB]['multiplier'] == 6 and T['immortal_union'][UCB]['multiplier'] == 6 and T['hitac'][RSB]['multiplier'] == 7.5
    pr = new_profile('event')
    lasers(pr, [LF3])
    w = world(pr)
    hx, hy = w.hero_pos(time.time())
    mk = lambda tip: w.spawn_npc_at(tip, hx + 300, hy)
    with Det():
        t = time.time()
        one = w.laser_damage(LCB, mk('84'), t)[0]                                     # Streuner
        ucb = lambda n: w.laser_damage(UCB, n, t)[0]
        ccc = lambda n: w.laser_damage(CCC, n, t)[0]
        rsb = lambda n: w.laser_damage(RSB, n, t)[0]
        boss, kris, devo = mk('46'), mk('79'), mk('72')               # Boss Sibelon, Kristallon, Devolarium
        stre = mk('84')
        near = lambda got, k: abs(got - 15 - k * (one - 15)) <= k + 1      # LF-3: flat +15 against the alien after the multiplier
        assert near(ucb(boss), 4) and near(ucb(stre), 4) and near(rsb(stre), 6) and near(ccc(stre), 6.5)    # no event: usual
        CAL.FORCED.add('empyrian')
        try:
            assert near(ucb(boss), 7.5) and near(ucb(stre), 4) and near(ucb(kris), 4), 'Boss Sibelon x7.5, ordinary aliens usual'
            assert near(ucb(mk('39')), 7.5) and near(ucb(mk('80')), 7.5)                         # Uber Devolarium, Cubikon
            assert near(rsb(boss), 6) and near(ccc(boss), 6.5)                                    # only UCB-100
        finally:
            CAL.FORCED.discard('empyrian')
        CAL.FORCED.add('prosperous')
        try:
            emp = named('-=[ Emperor Sibelon ]=-')
            assert near(ucb(devo), 7.5) and near(ccc(devo), 7.5) and near(ucb(emp), 7.5) and near(ucb(stre), 4)
            assert near(w.laser_damage(CCC, emp, t)[0], 7.5) and near(rsb(devo), 6)
        finally:
            CAL.FORCED.discard('prosperous')
        CAL.FORCED.add('protegit')
        try:
            assert near(ucb(mk('event_kristallon_oddity')), 6) and near(ucb(mk('event_devolarium_aberration')), 6) and near(ucb(stre), 4)
            assert near(ucb(mk('event_sheer_chaos_protegit')), 6)
        finally:
            CAL.FORCED.discard('protegit')
        CAL.FORCED.add('immortal_union')
        try:
            assert near(ucb(mk('event_charopos_x3')), 6) and near(ucb(stre), 4)
        finally:
            CAL.FORCED.discard('immortal_union')
        CAL.FORCED.add('hitac')
        try:
            assert near(rsb(mk('event_hitac_underling_x2')), 7.5) and near(rsb(mk('event_hitac_mothership')), 7.5) and near(rsb(stre), 6)
            assert near(ucb(mk('event_hitac_underling_x2')), 4)
        finally:
            CAL.FORCED.discard('hitac')
        # no effect on the player
        CAL.FORCED.add('empyrian')
        try:
            assert w.laser_damage(UCB, boss, t, pvp=True)[0] == w.laser_damage(UCB, None, t, pvp=True)[0]
        finally:
            CAL.FORCED.discard('empyrian')
    assert LASERS.event_ammo(UCB, boss, CAL.is_active) is None and LASERS.event_ammo(UCB, None, lambda e: True) is None
    print('event ammunition: Empyrian / Prosperous / Protegit / Immortal Union UCB-100 + CC-C, Hitac RSB-75; usual outside the event')


def run_timers(w):
    for _ in range(5):
        with w.lock:
            due, w.timers = w.timers, []
            for _, fn in due:
                fn()


# ------------------------------------------------------------------ mine, rocket, WIZ-X
def mine_rocket_wizx():
    """SILAHLAR-8, 11, 12, 14, ETKINLIKLER-23."""
    pr = new_profile('mine')
    w = world(pr)
    hx, hy = w.hero_pos(time.time())
    # SAB-M01: 50% x (Lance + Detonation) shield; f > 1 is no longer cut (up to 100%)
    cfg = CIT.MINES['ammunition_mine_sabm-01']
    for f, share in ((1.0, 0.5), (1.5, 0.75), (2.0, 1.0)):
        n = w.spawn_npc_at('84', hx + 300, hy)
        full = n.shield
        w.items.mine_npc(n, cfg, f, time.time(), 'test')
        assert abs((full - n.shield) - full * share) <= 1 and n.hp == n.d['hp'], (f, full, n.shield)
        w.npcs.clear()

    # Hellstorm: Rocket Fusion (ability) is not added; launcher damage 5 x 2,000
    hst, eco = 'equipment_weapon_rocketlauncher_hst', 'ammunition_rocketlauncher_eco-10'
    pr = new_profile('hellstorm')
    w = world(pr)
    hx, hy = w.hero_pos(time.time())
    pr.d['equipment']['rocket'] = ['equipment_weapon_rocketlauncher_hst-2']
    pr.add_ammo(eco, 40)
    w.menu_action({'menuItemId': eco, 'actionType': 1})
    sid = next(k for k, s in SKL.SKILLS.items() if s['effect'] == 'rocket')
    old = random.uniform
    random.uniform = lambda a, b: 1.0
    try:
        got = []
        for fusion in (0, 5):
            SKL.state(pr)['level'][sid] = fusion
            assert abs(SKL.mods(pr).get('rocket', 0) - (0.15 if fusion else 0)) < 1e-9
            for _ in range(7):
                w.items.next_load = w.items.launcher_cd = 0
                w.items.launcher_tick(time.time())
            assert CIT.loaded(pr)[1] == 5
            n = w.spawn_npc_at('77', hx + 500, hy)                       # Lordakium: can take 10,000 damage
            w.target = n.id
            before = n.hp + n.shield
            w.menu_action({'menuItemId': hst, 'actionType': 1})
            run_timers(w)
            got.append(before - (n.hp + n.shield))
            w.npcs.clear()
        assert all(abs(x - 10000) <= 1 for x in got), got                        # with Fusion 15% it would be 11,500
    finally:
        random.uniform = old
        SKL.state(pr)['level'][sid] = 0

    # BDR-1211: 7,500 against the alien, at most 4,000 against the player (client: "Average Damage 4000")
    import player_combat as OS
    bdr = 'ammunition_rocket_bdr-1211'
    assert E['rockets'][bdr]['damage'] == 7500 and E['rockets'][bdr]['pvp_damage'] == 4000
    pr = new_profile('bdr')
    w = world(pr)
    pr.d['selected']['rocket'] = bdr
    pr.add_ammo(bdr, 5)
    other = types.SimpleNamespace(hid=4242, last_pvp=0, hero_pos=lambda now: w.hero_pos(now))
    dmg = []
    keep = OS.attack_error, OS._hit, w.later
    OS.attack_error = lambda ww, o, now: None
    OS._hit = lambda ww, o, now, d, shield=0, atype=0: dmg.append(d)
    w.later = lambda sec, fn: fn()
    try:
        w.rocket_ready = 0
        OS.rocket(w, other, time.time())
    finally:
        OS.attack_error, OS._hit, w.later = keep
    assert len(dmg) == 1 and 4000 * 0.85 - 1 <= dmg[0] <= 4000, dmg

    # WIZ-X: always turkey (120) on Thanksgiving; during Empyrian / Prosperous / winter 30% of hits are the event's design; none outside
    wiz = 'ammunition_specialammo_wiz-x'
    R = E['rockets'][wiz]
    pool = R['look_chances']
    assert R['look_chance'] == 0.3 and R['look_event'] == {'thanksgiving': 120} and set(pool) == {'snowman', 'empyrian', 'prosperous', 'astral_discovery'}     # + Astral Discovery (forum 162019)
    assert {554, 555, 562, 581, 588, 594, 606, 631, 637} <= set(pool['empyrian']) and {522, 523, 524} <= set(pool['prosperous'])
    assert pool['snowman'] == [121]
    pr = new_profile('wiz')
    w = world(pr)
    hx, hy = w.hero_pos(time.time())

    def models(n_trials):
        out = []
        for _ in range(n_trials):
            n = w.spawn_npc_at('84', hx + 300, hy)
            i = len(SENT)
            w.items.special_hit(wiz, n.id)
            vis = [f for f in since(i, 'VisualModifierCommand') if f['modifier'] == 25 and f['activated']]
            assert len(vis) == 1
            out.append(int(vis[0]['additionalAttribute']))
            w.npcs.clear()
        return out

    random.seed(20261026)
    base = models(300)
    allpool = {m for ms in pool.values() for m in ms}
    share = lambda xs, ids: sum(1 for x in xs if x in ids) / len(xs)
    assert share(base, allpool) < 0.1, share(base, allpool)                            # no event: random alien model
    for ev, lo, hi in (('empyrian', 0.2, 0.42), ('prosperous', 0.2, 0.42), ('snowman', 0.2, 0.42)):
        CAL.FORCED.add(ev)
        try:
            got = models(400)
        finally:
            CAL.FORCED.discard(ev)
        assert lo <= share(got, set(pool[ev])) <= hi, (ev, share(got, set(pool[ev])))
    CAL.FORCED.add('thanksgiving')
    try:
        assert set(models(40)) == {120}
    finally:
        CAL.FORCED.discard('thanksgiving')
    print('mine / rocket / WIZ-X: SAB-M01 shield cap lifted, Hellstorm takes no Fusion, BDR-1211 4,000 against the player, WIZ-X 30% event design')


# ------------------------------------------------------------------ infection and Serum CPU
def serum():
    """SILAHLAR-15, EKIPMAN-5: Serum CPU (1 / 10 doses) cures the spreading infection, 60 s cooldown; sold in the shop, RD-X is not sold."""
    z1, xl = 'equipment_extra_cpu_anti-z1', 'equipment_extra_cpu_anti-z1-xl'
    assert E['extras'][z1]['right'] == 1 and E['extras'][xl]['right'] == 10 and E['extras'][z1]['cooldown_sec'] == 60
    pr = new_profile('serum')
    w = world(pr)
    infect = lambda: w.hero_effect('infection', 20, source='ammunition_mine_im-01')
    # not fitted: infection spreads
    assert infect() and w.hero_effects.get('infection', time.time())
    w.hero_effects.remove('infection')
    pr.d['equipment']['extra'] = [z1]
    w.items.serum_next = 0
    assert infect() is None and not w.hero_effects.get('infection', time.time()) and EX.uses(pr, z1) == 0       # a single dose was spent
    assert abs(w.items.serum_next - time.time() - 60) < 2
    w.items.serum_next = 0
    assert infect() and w.hero_effects.get('infection', time.time())                                             # no dose: it spreads
    w.hero_effects.remove('infection')
    # XL: 10 doses; 60 s cooldown after curing (infected within the cooldown, no dose spent)
    pr.d['equipment']['extra'] = [xl]
    w.items.serum_next = 0
    assert infect() is None and EX.uses(pr, xl) == 9
    assert infect() and EX.uses(pr, xl) == 9
    w.hero_effects.remove('infection')
    w.items.serum_next = 0
    assert infect() is None and EX.uses(pr, xl) == 8
    # IM-01 mine: infection does not spread while there is serum
    w.items.serum_next = 0
    cfg = CIT.MINES['ammunition_mine_im-01']
    w.items.mine_hero(cfg, 1.0, 99999, time.time(), 'test')
    assert not w.hero_effects.get('infection', time.time()) and EX.uses(pr, xl) == 7
    # shop: both are sold (record: 108 / 972 U), RD-X is still not sold
    m = shop(pr)
    assert m.contents(z1, 1) is not None and m.contents(xl, 1) is not None and m.contents('equipment_extra_cpu_rd-x', 1) is None
    ids = {it['lootId']: it for it in m.shop_list('extras')[1]['itemList']}
    assert z1 in ids and xl in ids and 'equipment_extra_cpu_rd-x' not in ids
    print('Serum CPU: 1 / 10 doses, 60 s cooldown, IM-01 infection is cured, sold in the shop')


# ------------------------------------------------------------------ technologies
def technologies():
    """EKIPMAN-1, 2, 3."""
    T = E['technology']['items']
    assert T['tech_shield-backup2']['cooldown_sec'] == 600 and T['tech_battle-repair-bot2']['cooldown_sec'] == 600
    assert T['tech_speed-burst']['cooldown_sec'] == 180
    assert (T['tech_burning-trail']['cooldown_sec'], T['tech_explosive-charging-blob']['cooldown_sec'], T['tech_npc-nuke']['cooldown_sec']) \
        == (120, 120, 120)                                    # BT / ECB / NNK: only the old fandom value exists, unchanged
    pr = new_profile('tech')
    w = world(pr)
    hx, hy = w.hero_pos(time.time())
    # Chain Impulse damages only the shield (client: "chain reaction of shield damage")
    TECH.add(pr, 'tech_chain-impulse', 5)
    n = w.spawn_npc_at('84', hx + 200, hy)
    n.shield = 0
    hp0 = n.hp
    assert w.tech.activate('tech_chain-impulse', time.time())
    run_timers(w)
    assert n.hp == hp0 and n.shield == 0
    TECH.state(pr).clear()
    w.npcs.clear()
    n = w.spawn_npc_at('77', hx + 200, hy)
    full = n.shield
    assert full > 10000 and w.tech.activate('tech_chain-impulse', time.time())
    run_timers(w)
    assert n.hp == n.d['hp'] and n.shield == full - E['technology']['items']['tech_chain-impulse']['damage'], (n.hp, n.shield)
    # Versus Laser Overdrive: only Vortex of Greed (483), base +500 per laser
    vlo = 'tech_versus-laser-overdrive'
    assert E['technology']['items'][vlo]['map_only'] == [483] and E['technology']['items'][vlo]['base_laser'] == 500
    TECH.add(pr, vlo, 2)
    assert not w.tech.activate(vlo, time.time()) and w.tech.laser_bonus() == 0
    assert not TECH.menu_status(pr, vlo, {})['available']                              # the shortcut item cannot be used outside 483
    pr2 = new_profile('vlo', 483)
    TECH.add(pr2, vlo, 2)
    w2 = world(pr2, 483)
    lasers(pr2, [LF3])
    assert TECH.menu_status(pr2, vlo, {})['available']
    with Det():
        t = time.time()
        one = w2.laser_damage(LCB, None, t)[0]
        assert w2.tech.activate(vlo, t) and w2.tech.laser_bonus(t) == 500
        assert abs(w2.laser_damage(LCB, None, t + 1)[0] - (one + 500)) <= 1               # +500 per laser (base)
    # when the ship leaves Vortex of Greed the effect is cleared
    w3 = world(pr2, 1)
    assert w3.tech.laser_bonus() == 0
    print('technologies: Chain Impulse only shield, BS2/BRB2 600 s, Speed Burst 180 s, VLO only 483 (+500 base)')


# ------------------------------------------------------------------ shop
def shop_gated(name, level=20):
    """Event-gated shop (Stores binds the shop_gate): rows outside the event are not listed, as in the real session."""
    import settings as SET
    import stores as STO
    import galaxy_gates as GALAXY
    SET.configure(path=False)
    pr = new_profile(name)
    pr.d['pilot'].update(level=level)
    m = shop(pr)
    m.gates = GALAXY.Gates(pr, lambda s: None)
    STO.Stores(pr, m, lambda s: None)
    return pr, m


def listed(m, loot, cat):
    return next((it for it in m.shop_list(cat)[1]['itemList'] if it['lootId'] == loot), None)


def shop_test():
    """ETKINLIKLER-26, EKIPMAN-15, 16, 18, 19, DRON_PET-10, 14, 19."""
    pr, m = shop_gated('shop')
    spend = lambda f: (lambda u0: (f(), u0 - pr.d['pilot']['uridium'])[1])(pr.d['pilot']['uridium'])
    # AGL-M01 250 U (event shop), AGT-500 125 U only while Agatus Breach runs
    assert listed(m, 'ammunition_mine_agl-m01', 'ammunition')['price'] == [250.0]
    assert listed(m, 'ammunition_rocket_agt-500', 'ammunition') is None
    CAL.FORCED.add('agatus')
    try:
        assert listed(m, 'ammunition_rocket_agt-500', 'ammunition')['price'] == [125.0]
        assert spend(lambda: m.buy('ammunition_rocket_agt-500', 10)) == 1250 and pr.ammo('ammunition_rocket_agt-500') == 10
    finally:
        CAL.FORCED.discard('agatus')
    assert listed(m, 'ammunition_rocket_agt-500', 'ammunition') is None
    # SBP-01 Super Booster Pack: DMG-B02 + SHD-B02 + HP-B02, 10 h
    sbp = 'deal_50-cent-boosterPack'
    assert E['payment_packages'][sbp] == [['booster_dmg-b02', 10], ['booster_shd-b02', 10], ['booster_hp-b02', 10]]
    assert listed(m, sbp, 'booster')['price'] == [26000.0]
    assert spend(lambda: m.buy(sbp, 1)) == 26000
    st = BOOSTER.state(pr)
    assert all(st[b]['remaining'] == 36000 for b in ('booster_dmg-b02', 'booster_shd-b02', 'booster_hp-b02'))
    # EP-50 is already sold at 20,000 U (5,000 U is a real-money campaign), RC-B01 event-points booster: not sold
    assert listed(m, 'booster_ep-50', 'booster')['price'] == [20000.0] and listed(m, 'booster_rc-b01', 'booster') is None
    # Ghostifier 15 U, pack of 10 130 U, cooldown 120 s
    ghost = 'ammunition_specialammo_ghostifier'
    assert E['combat_items']['ghost']['cooldown_sec'] == 120 and E['combat_items']['ghost']['duration_sec'] == 60
    assert listed(m, ghost, 'ammunition')['price'] == [15.0] and listed(m, 'deal_ghostifier-xl', 'ammunition')['price'] == [130.0]
    assert spend(lambda: m.buy('deal_ghostifier-xl', 1)) == 130 and pr.ammo(ghost) == 10
    assert spend(lambda: m.buy(ghost, 4)) == 60 and pr.ammo(ghost) == 14
    # SG3N-P01 / PX01 in the generator tab, P.E.T. Equipment Bundle S
    assert listed(m, 'equipment_generator_shield_sg3n-p01', 'generator')['price'] == [10000.0]
    assert listed(m, 'equipment_generator_shield_sg3n-px01', 'generator')['price'] == [30000.0]
    assert listed(m, 'package_event-deal-pet-eq-s', 'petgear')['price'] == [17000.0]
    assert E['payment_packages']['package_event-deal-pet-eq-s'] == [['equipment_weapon_laser_lf-p01', 1],
                                                                   ['equipment_generator_shield_sg3n-p01', 1]]
    # Champion drone designs: 200,000 U while Goal Rush runs
    champs = ['drone_designs_drone-champion-' + c for c in ('america', 'argentina', 'brazil', 'mexico')]
    assert all(listed(m, c, 'customization') is None for c in champs)
    CAL.FORCED.add('goal_rush')
    try:
        assert all(listed(m, c, 'customization')['price'] == [200000.0] for c in champs)
    finally:
        CAL.FORCED.discard('goal_rush')
    # the Bat formation is sold only at Halloween (an owned one is not affected)
    bat = 'drone_formation_f-13-bt'
    assert listed(m, bat, 'drone') is None
    CAL.FORCED.add('halloween')
    try:
        assert listed(m, bat, 'drone') is not None
    finally:
        CAL.FORCED.discard('halloween')
    # HM-7: unlimited right for whoever owns the Goliath's Amber, Jade or Sapphire design
    hm7 = 'equipment_extra_hmd-07'
    assert EX.uses(pr, hm7) == 100 and EX.use(pr, hm7) == 99 and not EX.unlimited(pr, hm7)
    sid = pr.add_ship('ship_goliath')
    pr.ship(sid).setdefault('designs', []).append('ship_goliath_design_jade')
    assert EX.unlimited(pr, hm7) and EX.uses(pr, hm7) == EX.UNLIMITED and EX.use(pr, hm7) == EX.UNLIMITED
    print('shop: AGL-M01 250 / AGT-500 125 (Agatus), SBP-01, Ghostifier, SG3N-P01/PX01, Champion (Goal Rush), Bat (Halloween), HM-7 unlimited')


def formations():
    """DRON_PET-9: Arrow and Dome want 4, Heart and Pincer want 6 drones; a formation with too few is not selected, its button is off and has a hint."""
    FR = E['formation_rules']
    ar, dm, he, pi_ = 'drone_formation_f-02-ar', 'drone_formation_f-3d-dm', 'drone_formation_f-11-he', 'drone_formation_f-05-pi'
    assert [FR[k]['min_drones'] for k in (ar, dm, he, pi_)] == [4, 4, 6, 6]
    assert 'min_drones' not in FR.get('drone_formation_f-09-mo', {}) and 'min_drones' not in FR.get('drone_formation_f-01-tu', {})
    pr, m = shop_gated('form')
    pr.d['formations'] = [ar, dm, he, pi_, 'drone_formation_f-09-mo']

    def seed(x):                  # the button templates of the login in the record (the session puts them in menu_status_cache)
        if isinstance(x, dict):
            if x.get('_') == 'MenuItemStatusCommand' and str(x.get('menuItemId', '')).startswith('drone_formation_'):
                pr.menu_status_cache.setdefault(x['menuItemId'], json.loads(json.dumps(x)))
            for v in x.values():
                seed(v)
        elif isinstance(x, list):
            for v in x:
                seed(v)
    seed(game.TEMPLATE.entry)
    tip = lambda st: [l['baseKey'] for l in st['toolTipItemBar']['commandList']]
    for n, ok in ((2, set()), (4, {ar, dm}), (6, {ar, dm, he, pi_})):
        while len(pr.d['drones']) < n:
            pr.add_drone('drone_flax')
        for k in (ar, dm, he, pi_):
            st = pr.menu_status(k)
            assert st['visible'] and st['available'] == (k in ok) and st['activatable'] == (k in ok), (n, k)
            assert ('ttip_inactive_not_enough_drones' in tip(st)) == (k not in ok), (n, k, tip(st))
        assert pr.menu_status('drone_formation_f-09-mo')['available']                         # Moth: no minimum
        if n == 2:
            assert m.change_formation(ar) == [] and pr.d['formation'] == 0
        if n == 4:
            assert m.change_formation(he) == [] and pr.d['formation'] == 0                  # wants 6 drones
            assert m.change_formation(ar) and pr.d['formation'] == E['formations'][ar]['id']
            pr.d['formation'] = 0
    # when the drone count changes the buttons are sent again
    names = [f['menuItemId'] for n, f in m.formation_status_msgs()]
    assert set(names) == {ar, dm, he, pi_}
    # if the active formation lacks drones (a drone was sold) it returns to standard
    pr.d['formation'] = E['formations'][he]['id']
    assert len(pr.d['drones']) == 6
    out = m.sell_drone({'droneId': pr.d['drones'][-1]['uid']})
    assert len(pr.d['drones']) == 5 and pr.d['formation'] == 0
    assert ('DroneFormationChangeCommand', {'uid': pr.user_id, 'selectedFormationId': 0}) in out
    assert not pr.menu_status(he)['available'] and pr.menu_status(ar)['available']
    pr.d['formation'] = E['formations'][ar]['id']
    m.sell_drone({'droneId': pr.d['drones'][-1]['uid']})                             # 4 drones: Arrow stays
    assert len(pr.d['drones']) == 4 and pr.d['formation'] == E['formations'][ar]['id']
    print('formations: Arrow/Dome 4, Heart/Pincer 6 drones; selection refusal, button and hint, status messages')


def ore_prices():
    """URETIM-7: Seprom (750 -> 1,500) and Osmium (3,000 -> 6,000) rise with honor, cap at 500,000 honor."""
    assert world_module.ore_prices(0)[7] == 750 and world_module.ore_prices(0)[28] == 3000
    assert world_module.ore_prices(100000)[7] == 900 and world_module.ore_prices(100000)[28] == 3600
    assert world_module.ore_prices(500000)[7] == 1500 and world_module.ore_prices(500000)[28] == 6000
    assert world_module.ore_prices(10 ** 8)[7] == 1500 and world_module.ore_prices(10 ** 8)[28] == 6000
    pr = new_profile('ore')
    w = world(pr)
    pr.d['pilot']['honourPoints'] = 100000
    ti = w.trade_info()[1]
    assert ti['sepromPrice'] == 900 and ti['osmiumPrice'] == 3600, ti        # osmiumPrice is now from ore_prices()
    print('ore prices: Seprom / Osmium by honor (base + honor/divisor, 2 x base at 500,000 honor)')


# ------------------------------------------------------------------ boosters
def boosters():
    """EKIPMAN-4: 1-10 h B01 kinds from Boss/Uber aliens + P-EP-B01 and fixed 1 h DLB / NPC-B01/B02 / REP-S01."""
    d = E['boosters']['drop']
    assert d['kinds_1h'] == ['booster_cd-dlb', 'booster_dmg-dlb', 'booster_ep-dlb', 'booster_hon-dlb', 'booster_hp-dlb', 'booster_shd-dlb',
                               'booster_npc-b01', 'booster_npc-b02', 'booster_rep-s01'] and 'booster_p-ep-b01' in d['kinds']
    assert all(b in E['boosters']['kinds'] for b in d['kinds'] + d['kinds_1h'])
    old = random.random
    random.random = lambda: 0.0                              # let it drop every time
    try:
        random.seed(20261026)
        got = {}
        for k in range(4000):
            loot, hours = BOOSTER.drop_for('..::{ Boss Sibelon }::..' if k % 2 else '( UberSibelon )')
            got.setdefault(loot, set()).add(hours)
        assert set(got) == set(d['kinds']) | set(d['kinds_1h']) and len(got) == 18
        assert all(got[b] == {1} for b in d['kinds_1h'])                    # fixed 1 h
        assert all(len(got[b]) >= 8 and min(got[b]) >= 1 and max(got[b]) <= 10 for b in d['kinds'])      # 1-10 h
        assert BOOSTER.drop_for('-=[ Streuner ]=-') is None
    finally:
        random.random = old
    print('booster drop: 9 kinds 1-10 h (P-EP-B01 included) + 9 kinds fixed 1 h')


# ------------------------------------------------------------------ key packages
def key_packs():
    """KUTULAR-36: Astral / Prosperous / Empyrian / Lucent / Perseus / Laurel / FTL / Treacherous Domain packages."""
    PRE = 'package_event-deal-'
    key = lambda k, n: [['resource_booty-key-' + k, n]]
    ammo = lambda r, u, s: [['ammunition_laser_rcb-140', r], ['ammunition_laser_ucb-100', u], ['resource_ore_seprom', s]]
    WANT, GATE = {}, {}
    for s, n in zip('sml', (3, 6, 12)):
        WANT['astralkey-' + s] = key('astral', n)
    WANT['astralkey-l'] += [['ammunition_laser_ucb-100', 10000]]
    WANT['astralkey-xl'] = key('astral', 9) + key('astral-prime', 5)
    WANT['astralkey-xxl'] = key('astral', 15) + key('astral-prime', 7)
    for fam, ev, k, top in (('cny', 'prosperous', 'prosperous', ('premium', 'platinum')),
                            ('empyrian-', 'empyrian', 'empyrian', ('premium', 'exquisite'))):
        for s, n in zip(('s', 'm', 'l', 'xl'), (5, 10, 20, 40)):
            WANT[fam + s] = key(k, n)
            GATE[fam + s] = ev
        WANT[fam + top[0]] = key(k, 71) + ammo(35000, 60000, 8000)
        WANT[fam + top[1]] = key(k, 155) + ammo(90000, 120000, 15000)
        GATE[fam + top[0]] = GATE[fam + top[1]] = ev
    for fam, k, ev, ns in (('lucent-key-', 'lucent', 'spring', (6, 12, 25, 48)), ('perseus-key-', 'perseus', 'perseus', (6, 12, 25, 48, 64)),
                           ('laurel-key-', 'laurel', 'athena', (5, 10, 24, 40, 88))):
        for s, n in zip(('s', 'm', 'l', 'xl', 'xxl'), ns):
            WANT[fam + s] = key(k, n)
            GATE[fam + s] = ev
    for s, n in zip(('s', 'm', 'l', 'xl', 'xxl'), (1, 5, 20, 50, 150)):
        WANT['ftl-' + s] = [['resource_ftl-key', n]]
        GATE['ftl-' + s] = 'galaxy_trek'
    for s, f, k, h in (('s', 1000, 100, 3), ('m', 2500, 250, 5), ('l', 5000, 500, 10), ('xl', 15000, 750, 10)):
        WANT['worldboss-topup-' + s] = [['resource_collectable_infiltrator-fragment', f], ['ammunition_specialammo_k-300m', k],
                                        ['booster_cd-b02', h], ['booster_hp-b02', h]]
        GATE['worldboss-topup-' + s] = 'world_boss'
    assert len(WANT) == 40 and len(GATE) == 35
    pk = E['payment_packages']
    for k, want in WANT.items():
        assert pk[PRE + k] == want, k
    # the contents are the same as the numbers in the client's description (belgeler/istemci/metinler/loc_en; local-only)
    if not local_only.missing('belgeler/istemci/metinler/loc_en/resource_items.json'):
        desc = json.load(open(os.path.join(SERVER, '..', 'belgeler', 'istemci', 'metinler', 'loc_en', 'resource_items.json'), encoding='utf8'))
        for k, want in WANT.items():
            text = desc['items_%s%s_description' % (PRE, k)].replace(',', '')
            assert str(want[0][1]) in text.replace('.', ' ').split(), (k, want[0][1], text)
    # shop: only while the event runs, the price from the market balance (prices.json), rising by quantity within a family
    pr, m = shop_gated('key')
    for k in GATE:
        assert listed(m, PRE + k, 'extras') is None, k
    price = {}
    for ev in sorted(set(GATE.values())):
        CAL.FORCED.add(ev)
        try:
            for k in (k for k, e in GATE.items() if e == ev):
                it = listed(m, PRE + k, 'extras')
                assert it is not None, (ev, k)
                price[k] = it['price'][0]
                assert price[k] == SHP.PRICE[PRE + k]['price'] > 0 and SHP.PRICE[PRE + k]['currency'] == 'U', k
        finally:
            CAL.FORCED.discard(ev)
    for fam in ('cny', 'empyrian-', 'lucent-key-', 'perseus-key-', 'laurel-key-', 'ftl-', 'worldboss-topup-'):
        seq = [price[k] for k in WANT if k.startswith(fam) and k in GATE and not k.endswith(('premium', 'platinum', 'exquisite'))]
        assert seq == sorted(seq) and len(set(seq)) == len(seq), (fam, seq)
    assert price['cnys'] == price['empyrian-s'] and price['perseus-key-s'] == price['lucent-key-s']
    # Astral: the contents are defined, there is no row since Astral Ascension is not in the calendar
    assert all(listed(m, PRE + 'astralkey-' + s, 'extras') is None for s in ('s', 'm', 'l', 'xl', 'xxl'))
    # purchase: the keys and the package's ammunition / ore / booster contents to the inventory
    CAL.FORCED.add('prosperous')
    try:
        u0 = pr.d['pilot']['uridium']
        m.buy(PRE + 'cnypremium', 1)
        assert u0 - pr.d['pilot']['uridium'] == price['cnypremium']
    finally:
        CAL.FORCED.discard('prosperous')
    assert pr.resource('resource_booty-key-prosperous') == 71 and pr.ammo('ammunition_laser_rcb-140') == 35000
    assert pr.ammo('ammunition_laser_ucb-100') == 60000
    CAL.FORCED.add('world_boss')
    try:
        m.buy(PRE + 'worldboss-topup-s', 1)
    finally:
        CAL.FORCED.discard('world_boss')
    assert pr.resource('resource_collectable_infiltrator-fragment') == 1000 and pr.ammo('ammunition_specialammo_k-300m') == 100
    assert BOOSTER.state(pr)['booster_cd-b02']['remaining'] == 3 * 3600 and BOOSTER.state(pr)['booster_hp-b02']['remaining'] == 3 * 3600
    CAL.FORCED.add('perseus')
    try:
        m.buy(PRE + 'perseus-key-m', 2)
    finally:
        CAL.FORCED.discard('perseus')
    assert pr.resource('resource_booty-key-perseus') == 24
    print('key packages: 40 package contents (with the client description), 35 event rows, price, purchase')


# ------------------------------------------------------------------ P.E.T.
def new_pet(name, level=0):
    pr = new_profile(name)
    pr.d['pet'] = PETM.new_pet(pr)
    pr.d['pet']['level'] = level
    pet = PETM.Pet(pr, lambda s: None)
    pet.out = []
    pet.send = pet.out.extend
    return pr, pet


def pet_heat_fuel():
    """DRON_PET-1, 2: the HEAT bar (75 at level 0) and its gain (+1.8957/min); the per-minute fuel with the record (level 7: 33)."""
    assert [r['threshold'] for r in PETM.HEAT_ROWS] == [0, 75, 150, 225, 300, 375]
    assert PETM.HEAT['gain_per_min'] == 1.8957 and PETM.HEAT['combat_gain_sec'] == 0
    pr, pet = new_pet('pet_heat', 7)
    for heat, lv, cap in ((0.0, 0, 75.0), (74.9, 0, 75.0), (80.0, 1, 150.0), (160.0, 2, 225.0), (300.0, 4, 375.0), (375.0, 5, 375.0)):
        pet.d['heat'] = heat
        pet.d['heat_cooldown'] = time.time() + 10 ** 6                       # cooldown delay: the value is constant
        f = pet.heat_msg()[1]
        assert (f['heatLevel'], f['petHeatAmountMax']) == (lv, cap), (heat, f)
    rows = PETM.PET['levels']
    assert [r['fuel_per_min'] for r in rows[:14]] == [5, 10, 13, 17, 20, 25, 27, 33, 34, 39, 41, 43, 44, 44]       # level 7: 33, 13: 44 (record)
    pet.d['heat'] = 0                                              # the table in the record is the heatless base (+5% per heat level separately)
    assert pet.fuel_per_min() == 33
    pet.d['level'] = 13
    assert pet.fuel_per_min() == 44
    print('P.E.T. HEAT: thresholds 75-based, the bar maximum is the next threshold, gain 1.8957/min; fuel level 7 = 33, 13 = 44')


def pet_slot_repair_rename_fuel():
    """DRON_PET-3, 4, 5, 6: the generator slot does not come with level, 5% health on repair, renaming 3,000 U, fuel 1,000 units = 250 U."""
    pr, pet = new_pet('pet_slot', 7)
    v = pet.view()
    assert (v['maxGeneratorSlots'], v['petGeneratorsSlotPrice'], v['petRenamePrice']) == (2, 5000, 3000), v      # record: level 7
    pet.d['level'] = 20
    assert pet.open_slots('generators') == 2 and pet.slot_price('generators') == 5000
    assert pet.open_slots('lasers') == max(pet.d['slot']['lasers'], pet.row()['slot']['lasers']) > 1       # laser / gear / protocol by level
    gens = pet.config()['generators']
    gens += [pr.new_item('equipment_generator_shield_sg3n-b01') for _ in range(3)]
    assert pet.open_slots('generators') == 3                                                 # the fitted one is always open
    del gens[:]
    pet.d['level'] = 7
    # repair: returns with 5% of the max health (full health made Kamikaze unusable), uridium cost
    assert PETM.PET['repair_hp'] == 0.05
    pet.d.update(destroyed=True, hp=0)
    u0 = pr.d['pilot']['uridium']
    pet.repair()
    assert not pet.d['destroyed'] and abs(pet.d['hp'] / pet.hp_max() - 0.05) < 0.01 and u0 - pr.d['pilot']['uridium'] == pet.row()['repair_uridium']
    # renaming: 3,000 U each time; the name does not change when insufficient
    assert PETM.PET['rename_uridium'] == 3000 and pet.rename_price() == 3000
    u0 = pr.d['pilot']['uridium']
    r = pet.rename({'name': 'Rex'})[0][1]
    assert r['resultId'] == 1 and pet.d['name'] == 'Rex' and u0 - pr.d['pilot']['uridium'] == 3000
    r = pet.rename({'name': 'Max'})[0][1]
    assert r['resultId'] == 1 and pet.d['name'] == 'Max' and u0 - pr.d['pilot']['uridium'] == 6000
    pr.d['pilot']['uridium'] = 2999
    r = pet.rename({'name': 'Zed'})[0][1]
    assert r['resultId'] == 0 and r['errorMessage'] and pet.d['name'] == 'Max' and pr.d['pilot']['uridium'] == 2999
    # fuel: the shortcut 1,000 units = 250 U (credits not touched); automatic purchase 10,000 units = 2,500 U
    assert PETM.PET['fuel_buy'] == {'count': 1000, 'uridium': 250}
    pr.d['pilot']['uridium'] = 10 ** 6
    pet.active = True
    pet.d['fuel'] = 1000
    c0 = pr.d['pilot']['credits']
    pet.buy_fuel()
    assert pet.d['fuel'] == 2000 and pr.d['pilot']['uridium'] == 10 ** 6 - 250 and pr.d['pilot']['credits'] == c0
    pet.buy_fuel(10000)
    assert pet.d['fuel'] == 12000 and pr.d['pilot']['uridium'] == 10 ** 6 - 250 - 2500 and pr.d['pilot']['credits'] == c0
    # in the shop the unit price 0.25 U (uridium), by choosing a quantity
    m = shop(pr)
    it = listed(m, SHP.PET_FUEL, 'petgear')
    assert it['currency'] == 'real' and it['price'] == [0.25], it
    pet.active = False
    u0, y0 = pr.d['pilot']['uridium'], m.pet.d['fuel']
    m.buy(SHP.PET_FUEL, 4000)
    assert u0 - pr.d['pilot']['uridium'] == 1000 and m.pet.d['fuel'] == y0 + 4000
    print('P.E.T.: generator slot 2 (3rd slot 5,000 U), repair 5%, renaming 3,000 U, fuel 250 U / 1,000 units')


def pet_3x_gears():
    """DRON_PET-7, 8: G-EL / G-RL level 4 (50,000 / 25,000 U, level 20) and the range per HEAT level; G-AL / G-AR 3X are not sold."""
    g = PETM.GEARS
    el, rl = g['equipment_petgear_g-el1'], g['equipment_petgear_g-rl1']
    take, ar_ = g['equipment_petgear_g-al1'], g['equipment_petgear_g-ar1']
    assert el['price'] == [6000, 12500, 37500, 50000] and el['range'] == [2000, 3000, 5000, 5000] and el['heat_range'] == [0, 0, 0, 180]
    assert rl['price'] == [2500, 6000, 17500, 25000] and rl['heat_range'] == [0, 0, 0, 180]
    assert take['price'] == [7500, 17500, 37500, 50000] and ar_['price'] == [2500, 6000, 17500, 25000]       # 3X: forum 127074 'special sale' (single player: in the shop)
    assert take['heat_range'][3] == ar_['heat_range'][3] == 108 and PETM.level_need(4) == 20
    pr, pet = new_pet('pet_3x', 20)
    pet.config()['gears'].append(pr.new_item('equipment_petgear_g-el1', 4))
    for lv in (0, 1, 3, 5):
        pet.d['heat'] = float(PETM.HEAT_ROWS[lv]['threshold'])
        pet.d['heat_cooldown'] = time.time() + 10 ** 6
        assert pet.heat_lv() == lv and pet.gear_range(el['type']) == 5000 + 180 * lv, (lv, pet.gear_range(el['type']))
    pet.config()['gears'][:] = [pr.new_item('equipment_petgear_g-el1', 3)]                    # HEAT gives no range at level 3
    assert pet.gear_range(el['type']) == 5000
    pet.config()['gears'][:] = [pr.new_item('equipment_petgear_g-al1', 4)]
    assert pet.gear_range(take['type']) == 3000 + 108 * 5
    # shop: 4 tiers, the price of the 4th tier is the same as the one bought
    m = shop(pr)
    lst = m.shop_list('petgear')[1]['itemList']
    for loot, want in (('equipment_petgear_g-el1', el['price']), ('equipment_petgear_g-rl1', rl['price'])):
        it = next(i for i in lst if i['lootId'] == loot)
        assert [r['price'] for r in it['LevelDataList'][:4]] == want, loot
        assert m.price(loot, 4) == ('uridium', want[3]), loot
    print('P.E.T. 3X gear: G-EL/G-RL 4th tier (price, range + 180 / HEAT), G-AL/G-AR range +108 / HEAT, not sold')


def main():
    laser_list()
    event_ammo()
    mine_rocket_wizx()
    serum()
    technologies()
    boosters()
    shop_test()
    formations()
    ore_prices()
    key_packs()
    pet_heat_fuel()
    pet_slot_repair_rename_fuel()
    pet_3x_gears()


if __name__ == '__main__':
    main()
    print('OK')
