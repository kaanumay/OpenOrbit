"""Event wave 2026-11-23 (BY): ship abilities of the bot ships (server/bot/abilities.py; wiring in bot/ship.py). Headless worlds, no client,
ports or real saves: the abilities' classes and data values, heals of allies (the player too) with the client's messages, defence and
debuffs through the existing damage paths (bot to bot, the player's hits, the player as target), cooldowns that outlive the ship, the
decisions (reaction time, support flight), permissions, map reload."""
import os, random, sys, tempfile, time, unittest

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never the real save
    _T = tempfile.mkdtemp(prefix='oo_by_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'test'))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import test_pve_events as T        # noqa: E402  (profile, world; sets argv and a temporary folder)
import world as WD                   # noqa: E402
import ship_ability as SA            # noqa: E402
from bot import manager as MGR       # noqa: E402
from bot import personality as PS    # noqa: E402
from bot import ship as BG           # noqa: E402
from bot import abilities as AB      # noqa: E402


PROT = 'ability_citadel_protection'


class Arena:
    """A team mode stand-in (team_mode, bot_think that leaves the body's own combat on)."""
    team_mode = True
    key = None

    def bot_think(self, w, n, now):
        return False


def setup(test, pilots=6):
    random.seed(3)
    pr = T.new_profile('by', level=20, map_id=5)
    pr.d['pilot'].update(factionId=1, clanId=0)
    w, sent = T.world(pr, 5)
    w.running = True
    package = dict(name='by', mode='normal', settings=dict(signup_sec=0, catchup_hours=0),
                   roster=PS.generate_roster(5, pilots, (1, 1, 1), 'en'))
    y = MGR.Manager(package, None, log=lambda *x: None)
    old = MGR.ACTIVE
    MGR.ACTIVE = y
    test.addCleanup(lambda: setattr(MGR, 'ACTIVE', old))
    w.hero = WD.Mover(w.map_w // 2, w.map_h // 2)
    return w, sent, y


def ship(w, y, i, loot, company, dx=0, dy=0, now=None):
    b = y.bots[i]
    b.k['company'], b.k['clan'] = company, None
    b.k['gear']['ship'] = loot
    b.k['gear'].pop('design', None)
    b.k['gear']['laser'] = {'equipment_weapon_laser_lf-3': 10}
    b.loadout_changed()
    b.__dict__.pop('ab_ready', None)
    n = BG.BotShip(b, w.map_w // 2 + dx, w.map_h // 2 + dy, now or time.time())
    w.npcs[n.id] = n
    b.body = n
    return n


def msgs(sent, name):
    WD.sync()
    return [f for m, f in sent if m == name]


def legacy_lines(sent, start):
    WD.sync()
    return [f.get('message', '') for m, f in sent if m == 'LegacyModule' and str(f.get('message', '')).startswith(start)]


class Data(unittest.TestCase):
    def test_classes_and_values_come_from_the_ship_data(self):
        w, sent, y = setup(self)
        a = ship(w, y, 0, 'ship_aegis', 1)
        self.assertEqual(AB.kinds(a), {'heal_self', 'heal_ally', 'shield_ally'})
        c = ship(w, y, 1, 'ship_citadel', 1)
        self.assertTrue({'taunt', 'defense', 'speed', 'shield_ally'} <= AB.kinds(c))
        self.assertEqual(AB.kinds(ship(w, y, 2, 'ship_phoenix', 1)), set())
        r = AB.row(a.bot)
        self.assertEqual((AB.duration(r, 'ability_aegis_hp-repair'), AB.cooldown(r, 'ability_aegis_hp-repair')), (7.0, 90.0))
        y.bots[1].k['gear']['ship'] = 'ship_c-elite'           # Citadel Elite: the client's own 8 s Draw Fire, 15 s Protection
        self.assertEqual(AB.duration(AB.row(y.bots[1]), 'ability_citadel_draw-fire'), 8.0)
        self.assertEqual(AB.duration(AB.row(y.bots[1]), PROT), 15.0)
        for item in AB.LEFT_OUT:
            self.assertNotIn(item, AB.CLASS)
        every = {i for s in SA.SHIPS.values() for i in s.get('skills', ())}
        self.assertFalse(every - set(AB.CLASS) - set(AB.LEFT_OUT), 'an ability with neither a class nor a reason to leave it out')


class Heals(unittest.TestCase):
    def test_nano_cluster_repairs_the_ship_its_allies_and_the_player_on_its_side(self):
        w, sent, y = setup(self)
        w.gate = Arena()                                        # a team mode: the company is the side
        now = time.time()
        s = ship(w, y, 0, 'ship_solace', 1, now=now)
        mate = ship(w, y, 1, 'ship_goliath', 1, 300, 0, now)
        foe = ship(w, y, 2, 'ship_goliath', 2, 400, 0, now)
        w.visible.update({s.id, mate.id, foe.id})
        for n in (s, mate, foe):
            n.hp = n.d['hp'] * 0.3
        g = w.p.d['ship']
        g['hitPoints'] = g['hitMax'] // 4
        self.assertEqual(AB.allies(w, s, now), {mate.id, w.hid})
        self.assertTrue(AB.use(w, s, 'ability_solace', now))
        self.assertAlmostEqual(s.hp, s.d['hp'] * 0.65, delta=2)
        self.assertAlmostEqual(mate.hp, mate.d['hp'] * 0.65, delta=2)
        self.assertAlmostEqual(foe.hp, foe.d['hp'] * 0.3, delta=1)            # the enemy is not repaired
        self.assertGreater(g['hitPoints'], g['hitMax'] // 4)
        hl = legacy_lines(sent, '0|A|HL|%d|' % s.id)
        self.assertTrue(any('|%d|HPT|' % w.hid in x for x in hl) and any('|%d|HPT|' % mate.id in x for x in hl), hl)
        sd = legacy_lines(sent, '0|n|SD|A|1|0|%d' % s.id)
        self.assertTrue(sd and str(mate.id) in sd[0] and str(w.hid) in sd[0], sd)     # drawn on every repaired ally
        self.assertEqual(AB.ready_at(s.bot, 'ability_solace'), now + 90.0)
        self.assertEqual(s.bot.events[-1]['type'], 'team')
        self.assertEqual(s.bot.events[-1]['sub'], 'healed')

    def test_aegis_repairs_an_ally_over_time_with_the_beam_and_the_cooldown_starts_at_the_end(self):
        w, sent, y = setup(self)
        w.gate = Arena()
        now = time.time()
        a = ship(w, y, 0, 'ship_aegis', 1, now=now)
        mate = ship(w, y, 1, 'ship_goliath', 1, 500, 0, now)
        w.visible.update({a.id, mate.id})
        mate.hp = 1000
        self.assertTrue(AB.use(w, a, 'ability_aegis_hp-repair', now, ally=mate.id))
        beam = [f for f in msgs(sent, 'AbilityEffectActivationCommand') if f['selectedAbilityId'] == 101]
        self.assertEqual(beam[0]['targetIds'], [mate.id])                    # the heal beam from the Aegis to the ally
        for k in range(0, 8):
            AB.tick(w, a, now + k + 0.01)
        self.assertAlmostEqual(mate.hp, min(mate.d['hp'], 1000 + 280000), delta=5)          # ALLY_REPAIR over the 7 s
        self.assertTrue(msgs(sent, 'AbilityStopCommand'))
        self.assertNotIn('ability_aegis_hp-repair', AB.on(a))
        self.assertEqual(AB.ready_at(a.bot, 'ability_aegis_hp-repair'), now + 7 + 90)

    def test_cooldown_outlives_the_ship_and_an_early_end_moves_it_forward(self):
        w, sent, y = setup(self)
        now = time.time()
        a = ship(w, y, 0, 'ship_aegis', 1, now=now)
        self.assertTrue(AB.use(w, a, 'ability_aegis_hp-repair', now))
        w.send(BG.remove(w, a))                                 # the ship leaves at once: the effect ends, its 7 s are given back
        self.assertAlmostEqual(AB.ready_at(a.bot, 'ability_aegis_hp-repair'), now + 90, delta=0.5)
        b2 = BG.BotShip(a.bot, 100, 100, now + 3)
        self.assertFalse(AB.is_ready(b2, 'ability_aegis_hp-repair', now + 3))
        self.assertFalse(AB.use(w, b2, 'ability_aegis_hp-repair', now + 3))

    def test_a_healer_flies_to_a_hurt_ally_out_of_range_then_repairs_it_in_reach(self):
        w, sent, y = setup(self)
        w.gate = Arena()
        now = time.time()
        h = ship(w, y, 0, 'ship_solace', 1, now=now)
        mate = ship(w, y, 1, 'ship_goliath', 1, 2200, 0, now)
        mate.hp = mate.d['hp'] * 0.2
        wish = AB.support_wish(w, h, now)
        self.assertEqual(wish[0], mate.id)
        self.assertTrue(BG.support(w, h, now))                  # out of range: flies there
        self.assertIsNotNone(h.movement)
        h.mover = WD.Mover(w.map_w // 2 + 1900, w.map_h // 2)  # arrived within range
        used = False
        for k in range(12):
            t = now + 1 + k * 0.5
            h.ab_decide = 0
            used = AB.think(w, h, t) or used
            if used:
                break
        self.assertTrue(used, 'the healer did not repair the ally in reach')
        self.assertGreater(mate.hp, mate.d['hp'] * 0.5)


class Defence(unittest.TestCase):
    def test_spectrum_cuts_laser_damage_from_a_bot_and_from_the_player(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_spectrum', 2, now=now)
        foe = ship(w, y, 1, 'ship_goliath', 3, 300, 0, now)
        s.hp, s.shield = 100000, 0
        w.visible.update({s.id, foe.id})
        BG.bot_damage(w, s, 10000, foe.id, now, killer_bot=foe.bot, laser=True)
        self.assertEqual(s.hp, 90000)
        self.assertTrue(AB.use(w, s, 'ability_spectrum', now))
        BG.bot_damage(w, s, 10000, foe.id, now, killer_bot=foe.bot, laser=True)
        self.assertAlmostEqual(s.hp, 89000, delta=1)             # laser_taken -0.9
        BG.bot_damage(w, s, 10000, foe.id, now, killer_bot=foe.bot)     # a rocket: no laser reduction
        self.assertAlmostEqual(s.hp, 79000, delta=1)
        self.assertAlmostEqual(1 - s.damage_reduction(), 0.1)    # the player's hits (world.hit_npc's damage_reduction)
        self.assertEqual(legacy_lines(sent, '0|n|SD|A|3'), ['0|n|SD|A|3|1|%d' % s.id])      # Engine.visual_on's old text, the bot activating

    def test_last_stand_refills_the_hull_on_the_players_lethal_hit(self):
        w, sent, y = setup(self)
        now = time.time()
        p = ship(w, y, 0, 'ship_paladin', 2, 200, 0, now)
        self.assertTrue(AB.use(w, p, 'ability_paladin_last-stand', now))      # set up once
        p.hp, p.shield = 500, 0
        p.ab_w = w
        w.hit_npc(p.id, 50000, 1)
        self.assertTrue(p.alive and p.hp == p.d['hp'], (p.alive, p.hp))
        self.assertGreater(AB.ready_at(p.bot, 'ability_paladin_last-stand'), now + 500)
        p.hp = 500
        w.hit_npc(p.id, 50000, 1)                                # used: the next lethal hit kills
        self.assertFalse(p.alive)

    def test_revenge_sends_the_players_damage_back(self):
        w, sent, y = setup(self)
        now = time.time()
        r = ship(w, y, 0, 'ship_berserker', 2, 200, 0, now)
        r.ab_w = w
        self.assertTrue(AB.use(w, r, 'ability_berserker_rvg', now))
        g = w.p.d['ship']
        hp0, sh0 = g['hitPoints'], g['shield']
        r.hp, r.shield = 400000, 0
        w.hit_npc(r.id, 20000, 1)
        self.assertEqual(r.hp, 400000 - 1000)                    # damage_taken -0.95
        self.assertLess(g['hitPoints'] + g['shield'], hp0 + sh0)  # the raw 20,000 came back to the player

    def test_protection_takes_a_quarter_of_an_allys_damage(self):
        w, sent, y = setup(self)
        w.gate = Arena()
        now = time.time()
        c = ship(w, y, 0, 'ship_citadel', 1, now=now)
        mate = ship(w, y, 1, 'ship_goliath', 1, 300, 0, now)
        foe = ship(w, y, 2, 'ship_goliath', 2, 600, 0, now)
        w.visible.update({c.id, mate.id, foe.id})
        self.assertTrue(AB.use(w, c, PROT, now, ally=mate.id))
        mate.shield = c.shield = 0
        h0, c0 = mate.hp, c.hp
        BG.bot_damage(w, mate, 10000, foe.id, now, killer_bot=foe.bot, laser=True)
        self.assertEqual((h0 - mate.hp, c0 - c.hp), (7500, 2500))
        launch = [f['selectedAbilityId'] for f in msgs(sent, 'AbilityEffectActivationCommand')]
        self.assertIn(108, launch)


class Debuffs(unittest.TestCase):
    def test_marker_and_frozen_claw_reach_the_player_through_the_hero_effects(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_spearhead', 2, 300, 0, now)
        g = ship(w, y, 1, 'ship_goliath-x', 2, 300, 50, now)
        w.invuln_until, w.invulnerable = 0, False
        self.assertTrue(AB.use(w, s, 'ability_spearhead_target-marker', now, target=w.hid))
        self.assertAlmostEqual(w.p.mods().get('damage_taken', 0), 0.05)
        self.assertTrue(AB.use(w, g, 'ability_goliath-x_frozen-claw', now, target=w.hid))
        self.assertTrue(w.hero_effects.frozen(now))

    def test_venom_poisons_the_players_hull_through_the_shield(self):
        w, sent, y = setup(self)
        now = time.time()
        v = ship(w, y, 0, 'ship_venom', 2, 300, 0, now)
        w.invuln_until, w.invulnerable = 0, False
        g = w.p.d['ship']
        g.update(hitMax=500000, hitPoints=500000, shieldMax=200000, shield=200000)
        self.assertTrue(AB.hull_ok(w))                          # world.hurt_hero takes hull_only
        v.attacker[w.hid] = now
        v.target = w.hid
        sit = AB.situation(w, v, now)
        self.assertEqual(AB._want(w, v, 'ability_venom', sit, now)[0], w.hid)
        self.assertTrue(AB.use(w, v, 'ability_venom', now, target=w.hid))
        for k in range(5):
            AB.dots(w, now + k + 0.01)
        self.assertEqual(g['shield'], 200000)                   # the shield is passed
        self.assertEqual(500000 - g['hitPoints'], 1500 + 1700 + 1900 + 2100 + 2300)     # first 1,500, +200 a second

    def test_marker_on_an_enemy_bot_raises_the_players_and_the_bots_damage(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_spearhead', 1, now=now)
        foe = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
        self.assertTrue(AB.use(w, s, 'ability_spearhead_target-marker', now, target=foe.id))
        foe.shield, foe.hp = 0, 100000
        BG.bot_damage(w, foe, 10000, s.id, now, killer_bot=s.bot, laser=True)
        self.assertEqual(foe.hp, 100000 - 10500)

    def test_frozen_bot_neither_moves_nor_fires(self):
        w, sent, y = setup(self)
        now = time.time()
        g = ship(w, y, 0, 'ship_goliath-x', 1, now=now)
        foe = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
        self.assertTrue(AB.use(w, g, 'ability_goliath-x_frozen-claw', now, target=foe.id))
        foe.target = g.id
        BG.fire(w, foe, now)
        self.assertFalse(foe.fire)
        BG._go_to(w, foe, 100, 100, now)
        self.assertIsNone(foe.movement)


class ActiveItems(unittest.TestCase):
    def test_emp_in_a_match_when_focused_by_several_ships(self):
        from bot import active_items as AC
        w, sent, y = setup(self)
        w.gate = Arena()
        w.gate.key = 'arena'                                    # a mode map: no fleeing, the old EMP path (flee) never ran
        now = time.time()
        n = ship(w, y, 0, 'ship_goliath', 1, now=now)
        f1 = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
        f2 = ship(w, y, 2, 'ship_goliath', 2, 300, 100, now)
        n.bot.k['stock'] = dict(n.bot.k.get('stock') or {}, **{AC.EMP: 5})
        f1.target = f2.target = n.id
        n.attacker.update({f1.id: now, f2.id: now})
        AC.combat(w, n, now, n.bot.value(), 0.8, [f1.id, f2.id])
        self.assertEqual((f1.target, f2.target), (None, None))
        self.assertFalse(BG.can_attack_bot(w, f1, n, now + 1))           # not selectable again during the daze
        f3 = ship(w, y, 3, 'ship_goliath', 2, 300, 200, now)
        n2 = ship(w, y, 4, 'ship_goliath', 1, -300, 0, now)
        n2.bot.k['stock'] = dict(n2.bot.k.get('stock') or {}, **{AC.EMP: 5})
        f3.target = n2.id
        AC.combat(w, n2, now, n2.bot.value(), 0.8, [f3.id])           # one attacker, healthy: kept for later
        self.assertEqual(f3.target, n2.id)


class ModeKills(unittest.TestCase):
    def test_a_bot_kill_in_a_rewarding_mode_pays_the_killer_and_leaves_the_death_to_the_mode(self):
        w, sent, y = setup(self)
        now = time.time()
        k = ship(w, y, 0, 'ship_goliath', 1, now=now)
        v = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
        for answer, paid in (('reward', True), (True, False)):
            v = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
            w.gate = Arena()
            w.gate.bot_died = lambda w_, t, uid, a=answer: a
            h0, kills0, d0 = k.bot.k.get('honor', 0), k.bot.k['stats'].get('player', 0), v.bot.k['stats'].get('death', 0)
            BG.bot_damage(w, v, 10 ** 9, k.id, now, killer_bot=k.bot)
            y.run_deferred()
            self.assertFalse(v.alive)
            self.assertEqual(k.bot.k['stats'].get('player', 0) - kills0, 1 if paid else 0, answer)
            self.assertEqual(v.bot.k['stats'].get('death', 0), d0)       # no abstract death in a mode
            if paid:
                self.assertGreater(k.bot.k.get('honor', 0) + k.bot.k.get('ep', 0), h0)


class ShipWish(unittest.TestCase):
    """Round 2: the pilots save uridium for a ship with abilities that fits them (goals/shopping.wish, brain.decision's reserve)."""

    def pilots(self):
        w, sent, y = setup(self, pilots=40)
        from bot.goals import shopping as SH
        for b in y.bots:
            b.k['level'], b.k['uridium'] = 13, 60000
            b.k['gear'].update(ship='ship_bigboy', laser={'equipment_weapon_laser_lf-3': 8})
            b.k.pop('ship_wish', None)
            b.loadout_changed()
            b.permission = y.settings['permissions']
        return y, SH

    def test_the_wish_follows_the_pilots_role(self):
        y, SH = self.pilots()
        from bot import playstyle as PL
        roles = {}
        for b in y.bots:
            PL.profile(b)['spend'], PL.profile(b)['quirks'] = 'saver', []
            t = b.k['personality']['traits']
            t.update(helpfulness=1.0, sociability=1.0, aggression=0.0, rivalry=0.0, patience=0.2, loyalty=0.2, risk=0.9)
            b.k.pop('ship_wish', None)
            healer = SH.wish(b)
            t.update(helpfulness=0.0, sociability=0.0, aggression=1.0, rivalry=1.0)
            b.k.pop('ship_wish', None)
            hunter = SH.wish(b)
            roles[b.name] = (healer and SH.ship_roles(healer), hunter and SH.ship_roles(hunter))
        self.assertGreater(sum(1 for h, _ in roles.values() if h and 'support' in h), len(roles) * 0.5, roles)
        self.assertGreater(sum(1 for _, k in roles.values() if k and 'hunter' in k), len(roles) * 0.5, roles)

    def test_some_never_save_and_the_mix_is_not_one_ship(self):
        y, SH = self.pilots()
        got = [SH.wish(b) for b in y.bots]
        self.assertIn(None, got)
        self.assertGreaterEqual(len({g for g in got if g}), 3, got)

    def test_the_kept_uridium_is_not_shot_away_and_buys_the_ship(self):
        y, SH = self.pilots()
        from bot import brain as BR, weapons as WP
        b = next(b for b in y.bots if SH.wish(b))
        price = SH.K.price(SH.wish(b))[1]
        b.k['uridium'] = int(price * 0.6)
        WP.stock(b).pop(WP.MCB25, None)
        WP.stock(b).pop(WP.MCB50, None)
        kept = SH.held(b)
        self.assertGreater(kept, 0)
        BR.decision(b, y, b.hour())                      # resupply, CPUs, gates ... run with the kept uridium out of reach
        self.assertGreaterEqual(b.k['uridium'], kept)
        b.k['uridium'] = price
        c, goal = SH.candidate(b)
        self.assertEqual((c[3], goal[3]), (SH.wish(b), SH.wish(b)))      # affordable: the wish is what it buys (the saver's reserve aside)


class Decisions(unittest.TestCase):
    def test_permission_off_means_no_ability(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_solace', 1, now=now)
        s.hp = 1000
        s.attacker[12345] = now
        s.bot.permission = dict(s.bot.permission, abilities=False)
        for k in range(10):
            s.ab_decide = 0
            self.assertFalse(AB.think(w, s, now + k))

    def test_self_heal_waits_for_the_reaction_time_then_goes(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_solace', 1, now=now)
        s.hp = s.d['hp'] * 0.2
        s.attacker[12345] = now + 5
        s.ab_forget = {'ability_solace': 0}                     # not overlooked this time
        s.ab_decide = 0
        first = AB.think(w, s, now)
        self.assertFalse(first, 'pressed in the same instant it noticed')
        t = now
        while t < now + 6 and 'ability_solace' not in AB.on(s) and AB.is_ready(s, 'ability_solace', t):
            t += 0.3
            s.ab_decide = 0
            AB.think(w, s, t)
        self.assertFalse(AB.is_ready(s, 'ability_solace', t), 'never healed itself')
        self.assertGreater(t - now, 0.05)

    def test_a_fleeing_pilot_uses_its_speed_ability_and_the_body_thinks_abilities_while_fleeing(self):
        w, sent, y = setup(self)
        now = time.time()
        v = ship(w, y, 0, 'ship_v-lightning', 1, now=now)
        foe = ship(w, y, 1, 'ship_goliath', 2, 300, 0, now)
        v.ab_forget = {'ability_lightning': 0}
        v.hp = v.d['hp'] * 0.2
        v.shelter = (w.map_w // 2 - 5000, w.map_h // 2, 800)                   # fled toward a safe zone
        t = now
        while t < now + 8 and AB.is_ready(v, 'ability_lightning', t):
            t += 0.5
            v.attacker[foe.id] = t
            v.next_think = 0
            BG.think(w, v, t)                                   # the body's think (the shelter branch returns early)
        self.assertFalse(AB.is_ready(v, 'ability_lightning', t), 'no Afterburner while fleeing')
        self.assertGreater(v.speed(), v.d['speed'])

    def test_trash_aliens_do_not_get_long_cooldowns(self):
        w, sent, y = setup(self)
        now = time.time()
        s = ship(w, y, 0, 'ship_venom', 1, now=now)
        m = w.spawn_npc_at('85', w.map_w // 2 + 200, w.map_h // 2)          # a Streuner
        s.target = m.id
        s.attacker[m.id] = now
        sit = AB.situation(w, s, now)
        self.assertIsNone(AB._want(w, s, 'ability_venom', sit, now))

    def test_reload_shows_the_running_look(self):
        w, sent, y = setup(self)
        now = time.time()
        c = ship(w, y, 0, 'ship_citadel', 1, now=now)
        self.assertTrue(AB.use(w, c, 'ability_citadel_fortify', now))
        create = BG.appearance(w, c)[1]
        self.assertTrue(any(m['modifier'] == 8 and m['activated'] for m in create['modifier']), create['modifier'])
        self.assertEqual(c.speed(), 0)
        AB.tick(w, c, now + 11)
        self.assertNotIn('ab|ability_citadel_fortify', c.vm)
        s = ship(w, y, 1, 'ship_sentinel', 1, now=now)
        self.assertTrue(AB.use(w, s, 'ability_sentinel', now))
        self.assertIn(('LegacyModule', {'message': '0|n|SD|A|4|1|%d' % s.id}),
                      [(m[0], {'message': m[1].get('message')}) for m in BG.extra_look(s) if m[0] == 'LegacyModule'])

    def test_protection_covers_the_player_once_the_world_asks(self):
        w, sent, y = setup(self)
        w.gate = Arena()
        now = time.time()
        c = ship(w, y, 0, 'ship_citadel', 1, 300, 0, now)
        self.assertTrue(AB.use(w, c, PROT, now, ally=w.hid))
        c.shield, h0 = 0, c.hp
        self.assertEqual(BG.cover_hero(w, 10000, now), 7500)
        self.assertEqual(h0 - c.hp, 2500)
        self.assertNotIn(0, c.attacker)


if __name__ == '__main__':
    unittest.main()
