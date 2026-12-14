"""Ship abilities test (without a client, at session level):
- menu: only the active ship's abilities are visible (MenuInitializationCommand in the ready bundle when the ship changes), the cooldown running at login;
- timer: ACTIVE (duration) -> COOLING_DOWN (cooldown) -> READY; no second press while cooling down; instant abilities go straight to cooldown;
- effects: Travel (fixed speed 450, speed effect), Fortify (damage -50%, cannot move), Draw Fire (aliens in range attack),
  Ultimate Cloak (chasers let go, ends on attacking), Recon (double view), Target Marker (damage +5%; not without a target),
  JAM-X (instant, its visual goes away), Solace (instantly 35% of health), Venom (1,500 to the hull, 1,700 ...), Diminisher (30% of the shield, weak
  shield), Spectrum (incoming laser -90%, own laser -25%), Aegis shield repair (15,000 per second), Tartarus Speed Boost (on/off)
  and Rapid Fire (rocket 1 s);
- the CD booster shortens the cooldown, the C-Elite Travel duration -15%, the running effect ends on death, none on a ship without abilities, the achievement counter.
Every frame sent is decoded with protocol.py. No real profile is used.

Usage: python -I test_ship_skill.py
"""
import os, sys, time, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..')
sys.path.insert(0, SERVER)
TMP = tempfile.mkdtemp(prefix='oo_ship_skill_')
sys.argv = ['game.py', TMP]
import protocol as P          # noqa: E402
import game                   # noqa: E402
import event_calendar as CAL        # noqa: E402
CAL._on = (lambda _o: lambda k, now=None: _o(k, now) and (now is not None and abs(now - __import__('time').time()) > 60 or CAL.forced(k) or 'periods' in CAL.EVENTS[k] or CAL.EVENTS[k].get('days') == list(range(7)) and not {'week_cycle', 'hours'} & set(CAL.EVENTS[k])))(CAL._on)   # tests are independent of the date: --event=none does not close day-bound weeklies (gg_hafta_sonu_* ...); for the current moment only force-opened, yearly and every-day events are open (queries with an explicit date follow the calendar)
CAL.configure(['x', '--event=none'])     # yearly events are closed (tests are independent of the date)
import world                  # noqa: E402
import booster as BOOSTER     # noqa: E402
import achievement as BS          # noqa: E402
import ship_ability as SA     # noqa: E402
from player_profile import Profile     # noqa: E402

STATION = (18500, 2000)        # the 2-1 station
OUT = (9000, 7000)             # outside the safe zone


class FakeSock:
    def __init__(self):
        self.fr = P.Framer(client_side=False)
        self.msgs = []

    def sendall(self, data):
        for p in self.fr.feed(data):
            mid, name, f, left, err = P.decode_message(p)
            assert not err and not left, (name, err, left)
            self.msgs.append((time.time(), name, f))

    def all(self, i, name):
        return [f for t, n, f in self.msgs[i:] if n == name]

    def first(self, i, name):
        return next((f for t, n, f in self.msgs[i:] if n == name), None)


def main():
    world.HIT_WINDOW = 0                     # each hit on the hero goes alone here (merging: test_reports_20261104)
    seed = game.TEMPLATE.entry.get('seed')
    pr = Profile(seed, os.path.join(TMP, 'profile.json'))
    pr.d['position'].update(mapId=5, x=STATION[0], y=STATION[1])
    pr.d['pilot'].update(credits=10 ** 7, uridium=10 ** 6)
    game.PROFILE = pr
    sock = FakeSock()
    s = game.Session(sock, ('test', 0))
    req = lambda name, **f: s.on_packet(name, 0, f, None)
    req('VersionRequest', version='x')
    req('LoginRequest')
    req('ReadyRequest', readyTypeStr='', readyType=1)
    w = s.world
    timers = lambda i, item: [(f['timerState']['timerStateValue'], f['maxTime'], f['activatable'])
                              for f in sock.all(i, 'MenuItemTimerCommand') if f['menuItemId'] == item]
    use = lambda item: req('MenuActionRequest', menuItemId=item, actionType=1)
    lines = lambda i: [f['message'][8:] for t, n, f in sock.msgs[i:] if n == 'LegacyModule' and f['message'].startswith('0|A|STM|msg_')]
    spec = lambda i: [f['message'] for t, n, f in sock.msgs[i:] if n == 'LegacyModule' and f['message'].startswith('0|n|SD|')]

    def wait(cond, sec=5):
        t = time.time()
        while not cond() and time.time() - t < sec:
            time.sleep(0.05)
        world.sync()                 # let the messages of the running loop step go out (send collection)
        assert cond()

    def expire(item, ready=False):
        """Finish the duration (ready: the cooldown too); the world loop processes the end."""
        with w.lock:
            st = SA.state(pr)[item]
            now = time.time()
            if st.get('end_time', 0) > now:
                st['ready'] -= st['end_time'] - now + 0.01
                st['end_time'] = now - 0.01
                if item in w.abilities.ending:
                    w.abilities.ending[item] = now - 0.01
            if ready:
                st['ready'] = now - 0.01

    def ship(loot):
        """Activate the ship at the station; the ready bundle's menu -> {ability item: visible?}."""
        with w.lock:
            w.hero = world.Mover(*STATION)
            w.last_combat = 0                     # station operations need out of combat (the out-of-combat seconds)
        sid = pr.add_ship(loot)
        req('HangarShipActivateShipRequest', shipId=int(sid))
        assert pr.ship()['lootId'] == loot
        i = len(sock.msgs)
        req('ReadyRequest', readyTypeStr='', readyType=1)
        menu = sock.first(i, 'MenuInitializationCommand')
        cat = next(c for c in menu['categories'] if c['categoryId'] == 'ship_abilities')
        with w.lock:
            w.hero = world.Mover(*OUT)
            pr.set_hull(hp=pr.d['ship']['hitMax'], shield=pr.d['ship'].get('shieldMax', 0))
        return {it['status']['menuItemId']: it['status']['visible'] for it in cat['menuItems']}, cat

    def npc(key, d=300):
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            n = w.spawn_npc_at(key, hx + d, hy)
            w.target = n.id
            return n

    try:
        # a ship without abilities (Liberator): no ability in the menu, cannot be used
        i = len(sock.msgs)
        use('ability_citadel_travel')
        assert not SA.state(pr) and not sock.first(i, 'AbilityEffectActivationCommand')

        # ---------------------------------------------- Citadel: menu, Travel, Fortify, Draw Fire
        vis, cat = ship('ship_citadel')
        assert {k for k, v in vis.items() if v} == {'ability_citadel_draw-fire', 'ability_citadel_travel', 'ability_citadel_protection',
                                                     'ability_citadel_fortify'}, vis
        disp0 = pr.d['shown_speed']
        i = len(sock.msgs)
        use('ability_citadel_travel')
        assert timers(i, 'ability_citadel_travel') == [(1, 5000, False)]
        # Travel: the client's own id 107 (GameDefine.ShipAbilityCitadelTravelMode; AbilityEffectActivation -> SpeedBuffEffect), not SD 6
        assert not spec(i) and sock.first(i, 'AbilityEffectActivationCommand')['selectedAbilityId'] == 107
        sp = sock.first(i, 'AttributeShipSpeedUpdateCommand')
        assert sp['displaySpeed'] == 450 and sp['newSpeed'] == 450 - 56, sp
        i = len(sock.msgs)
        use('ability_citadel_travel')                                         # no second press while active
        assert timers(i, 'ability_citadel_travel')[0][0] == 1 and not spec(i)
        i = len(sock.msgs)
        expire('ability_citadel_travel')
        wait(lambda: timers(i, 'ability_citadel_travel'))
        assert timers(i, 'ability_citadel_travel') == [(2, 45000, False)]
        wait(lambda: sock.first(i, 'AttributeShipSpeedUpdateCommand'))
        assert sock.first(i, 'AttributeShipSpeedUpdateCommand')['displaySpeed'] == disp0 and pr.d['shown_speed'] == disp0
        assert not spec(i) and sock.first(i, 'AbilityStopCommand')['selectedAbilityId'] == 107
        i = len(sock.msgs)
        expire('ability_citadel_travel', ready=True)
        wait(lambda: timers(i, 'ability_citadel_travel'))
        assert timers(i, 'ability_citadel_travel') == [(0, 0, True)]
        # Fortify: cannot move, damage halved
        i = len(sock.msgs)
        use('ability_citadel_fortify')
        fv = [f for f in sock.all(i, 'VisualModifierCommand') if f['modifier'] == 8]
        assert fv and fv[-1]['activated'] is True                                    # FORTIFY armor appearance (live trial)
        assert sock.first(i, 'AttributeShipSpeedUpdateCommand')['displaySpeed'] == 0
        n = npc('72')                                                         # Devolarium: 1,200 damage
        old = world.COMBAT['npc_hit_chance']
        world.COMBAT['npc_hit_chance'] = 2                                         # let every shot hit
        try:
            dmgs = []
            for _ in range(6):
                with w.lock:
                    j = len(sock.msgs)
                    pr.set_hull(hp=pr.d['ship']['hitMax'])
                    w.hit_until.clear()                     # every shot in its own window (merge_hits)
                    w.npc_shoot(n, time.time()); w.npc_hit_flush(n)
                dmgs.append(next(f['damage'] for f in sock.all(j, 'AttackHitCommand') if f['victimId'] == pr.user_id))
            assert all(1200 * 0.7 * 0.5 - 1 <= d <= 1200 * 0.5 for d in dmgs), dmgs
        finally:
            world.COMBAT['npc_hit_chance'] = old
        expire('ability_citadel_fortify')
        wait(lambda: [f for f in sock.all(i, 'VisualModifierCommand') if f['modifier'] == 8 and not f['activated']])   # the armor goes away
        with w.lock:
            w.kill(n)
        # Draw Fire: the passive aliens in range (1,000) attack, the far ones do not
        near, far = npc('84', 600), npc('84', 1800)
        a0 = BS.state(pr)['score'].get('achievement_ability_draw-fire', 0)
        i = len(sock.msgs)
        use('ability_citadel_draw-fire')
        assert near.engaged and not far.engaged
        assert sock.first(i, 'AbilityStartCommand') == {'selectedAbilityId': 102, 'activatorId': pr.user_id, 'noStopCommand': False}
        assert BS.state(pr)['score']['achievement_ability_draw-fire'] == a0 + 1           # achievement: ability use
        i = len(sock.msgs)
        expire('ability_citadel_draw-fire')
        wait(lambda: sock.first(i, 'AbilityStopCommand'))
        with w.lock:
            w.kill(near)
            w.kill(far)
        # the running cooldown at login too (the menu in the ready bundle)
        tm = next(it['timer'] for c in dict(game.login_batch('ready'))['MenuInitializationCommand']['categories']
                  for it in c['menuItems'] if it['timer']['menuItemId'] == 'ability_citadel_fortify')
        assert tm['timerState']['timerStateValue'] == 2 and 0 < tm['time'] <= 360000 and not tm['activatable'], tm

        # ---------------------------------------------- C-Elite: Travel 4 s (the client's ship data); the CD booster shortens the cooldown by 20%
        ship('ship_c-elite')
        BOOSTER.add(pr, 'booster_cd-b01', 1)
        i = len(sock.msgs)
        use('ability_citadel_travel')
        assert timers(i, 'ability_citadel_travel') == [(1, 4000, False)]
        assert SA.state(pr)['ability_citadel_travel']['cooldown_ms'] == int(45 * 0.8 * 1000)
        # the running effect ends on death, the cooldown starts
        i = len(sock.msgs)
        with w.lock:
            w.hero_death([], None)
        assert timers(i, 'ability_citadel_travel')[0][0] == 2 and not SA.is_active(pr, 'ability_citadel_travel')
        with w.lock:
            w.hero_dead = False
        pr.d['boosters'].pop('booster_cd-b01', None)

        # ---------------------------------------------- Spearhead: cloaking, Recon, Target Marker, JAM-X
        ship('ship_spearhead')
        n = npc('72')
        with w.lock:
            n.engaged = True
        use('ability_spearhead_ultimate-cloak')
        assert not n.engaged and w.abilities.cloaked()
        time.sleep(0.4)
        assert not n.engaged                                                  # an attacking alien does not see it while cloaked
        i = len(sock.msgs)
        req('AttackLaserRequest', targetId=n.id)                              # ends on attacking
        assert not w.abilities.cloaked()
        wait(lambda: timers(i, 'ability_spearhead_ultimate-cloak'))
        assert timers(i, 'ability_spearhead_ultimate-cloak')[0][0] == 2
        req('AttackAbortLaserRequest')
        use('ability_spearhead_double-minimap')
        assert w.abilities.view_factor() == 2.0
        with w.lock:
            hx, hy = w.hero_pos(time.time())
            m = w.spawn_npc_at('84', hx + 3000, hy)
            assert w.in_view(m, time.time())                                  # 3,000 units: normally invisible
        expire('ability_spearhead_double-minimap')
        wait(lambda: w.abilities.view_factor() == 1.0)                        # the loop's end processed it
        with w.lock:
            assert not w.in_view(m, time.time())
            w.target = None
        i = len(sock.msgs)
        use('ability_spearhead_target-marker')                               # no target
        assert 'ability_spearhead_target-marker' not in SA.state(pr) and timers(i, 'ability_spearhead_target-marker')[0][0] == 0
        with w.lock:
            w.target = n.id
        i = len(sock.msgs)
        use('ability_spearhead_target-marker')
        assert sock.first(i, 'AbilityStartCommand')['selectedAbilityId'] == 106
        assert sock.first(i, 'MarkTargetCommand')['userId'] == n.id                 # red marker on the minimap
        i = len(sock.msgs)
        w.hit_npc(n.id, 1000, 1)
        assert sock.first(i, 'AttackHitCommand')['damage'] == 1050
        i = len(sock.msgs)
        use('ability_spearhead_jam-x')                                        # the client's ship data: 5 s active, then 180 s cooldown
        assert timers(i, 'ability_spearhead_jam-x') == [(1, 5000, False)]
        assert sock.first(i, 'AbilityStartCommand')['selectedAbilityId'] == 110
        i = len(sock.msgs)
        expire('ability_spearhead_jam-x')
        wait(lambda: any(f['selectedAbilityId'] == 110 for f in sock.all(i, 'AbilityStopCommand')))
        wait(lambda: timers(i, 'ability_spearhead_jam-x'))
        assert timers(i, 'ability_spearhead_jam-x') == [(2, 180000, False)]
        with w.lock:
            w.kill(n)
            w.kill(m)

        # ---------------------------------------------- Solace, Venom, Diminisher, Spectrum, Aegis
        ship('ship_solace')
        g = pr.d['ship']
        pr.set_hull(hp=g['hitMax'] // 2)
        i = len(sock.msgs)
        use('ability_solace')
        assert g['hitPoints'] == min(g['hitMax'], g['hitMax'] // 2 + round(g['hitMax'] * 0.35)), (g['hitPoints'], g['hitMax'])
        assert timers(i, 'ability_solace') == [(2, 90000, False)]
        assert lines(i) == ['msg_instant_heal_activated']                      # E9: an instant ability, no end row
        assert sock.first(i, 'AbilityEffectActivationCommand')['selectedAbilityId'] == 1
        ship('ship_venom')
        n = npc('72')
        hp0, sh0 = n.hp, n.shield
        use('ability_venom')
        wait(lambda: n.hp <= hp0 - 1500)
        assert n.hp == hp0 - 1500 and n.shield == sh0                          # to the hull, the shield as it is
        with w.lock:
            n.effect.get('poison')[0]['next'] = time.time()        # the venom is the target's status effect (status_effects.py)
        wait(lambda: n.hp <= hp0 - 3200)
        assert n.hp == hp0 - 3200
        with w.lock:
            w.kill(n)
        ship('ship_diminisher')
        n = npc('72')
        sh0 = n.shield
        i = len(sock.msgs)
        use('ability_diminisher')
        assert n.shield == sh0 and spec(i) == ['0|n|SD|A|2|1|%d|%d' % (pr.user_id, n.id)]      # at the start the target's shield is not wiped
        sh1, hp1 = n.shield, n.hp
        w.hit_npc(n.id, 1000, 1)
        assert sh1 - n.shield == 1050 and hp1 - n.hp == 300                   # the shield would normally absorb 700: damage that goes to the shield +50% (SHIPS-1)
        own = pr.d['ship']['shield']
        assert lines(i) == ['msg_weaken_shield_activated']                     # E9: the client's "Weaken Shield activated"
        i = len(sock.msgs)
        expire('ability_diminisher')
        wait(lambda: 'msg_weaken_shield_stopped' in lines(i))
        assert pr.d['ship']['shield'] == int(own * (1 - 0.3))                  # when it ends 30% of ITS OWN shield goes; the target's shield does not change
        assert n.shield == sh1 - 1050
        with w.lock:
            w.kill(n)
        ship('ship_spectrum')
        use('ability_spectrum')
        assert SA.mods(pr) == {'laser': -0.25, 'laser_taken': -0.9}
        n = npc('72')
        world.COMBAT['npc_hit_chance'] = 2
        try:
            with w.lock:
                i = len(sock.msgs)
                w.npc_shoot(n, time.time()); w.npc_hit_flush(n)
            run = sock.first(i, 'AttackLaserRunCommand')
            hit = next(f for f in sock.all(i, 'AttackHitCommand') if f['victimId'] == pr.user_id)
            assert run['isDiminishedBySkillShield'] is True and 1200 * 0.7 * 0.1 - 1 <= hit['damage'] <= 120, hit
        finally:
            world.COMBAT['npc_hit_chance'] = old
        with w.lock:
            w.kill(n)
        ship('ship_aegis')
        pr.set_hull(shield=0)
        sh_max = pr.d['ship'].get('shieldMax', 0)
        use('ability_aegis_shield-repair')
        with w.lock:
            w.abilities.next_heal = 0
            w.abilities.tick(time.time())
        assert pr.d['ship']['shield'] == min(sh_max, 15000), (pr.d['ship']['shield'], sh_max)
        # Repair Pod: a HEALING_POD (33) object on the map, goes away when the effect ends (live trial: it had no visual)
        i = len(sock.msgs)
        use('ability_aegis_repair-pod')
        pod = sock.first(i, 'AssetCreateCommand')
        assert pod and pod['type']['typeValue'] == 33, pod
        expire('ability_aegis_repair-pod')
        wait(lambda: sock.first(i, 'AssetRemoveCommand'))
        assert sock.first(i, 'AssetRemoveCommand')['uid'] == pod['assetId']

        # ---------------------------------------------- Tartarus: Speed Boost on/off, Rapid Fire
        ship('ship_tartarus')
        d0 = pr.d['shown_speed']
        i = len(sock.msgs)
        use('ability_tartarus_speed-boost')
        assert pr.d['shown_speed'] == int(d0 * 1.3) and timers(i, 'ability_tartarus_speed-boost') == [(1, 0, False)]
        use('ability_tartarus_speed-boost')                                   # does not close before 10 s are up
        assert SA.is_active(pr, 'ability_tartarus_speed-boost')
        expire('ability_tartarus_speed-boost', ready=True)
        i = len(sock.msgs)
        use('ability_tartarus_speed-boost')
        assert not SA.is_active(pr, 'ability_tartarus_speed-boost') and pr.d['shown_speed'] == d0
        assert timers(i, 'ability_tartarus_speed-boost') == [(2, 10000, False)]
        use('ability_tartarus_rapid-fire')
        assert w.abilities.rocket_ms(3000) == 1000
        # Paladin Last Stand: set up on pressing (cooldown does not start), health refills on a lethal hit and the cooldown starts then (live test H42)
        ship('ship_paladin')
        ls = 'ability_paladin_last-stand'
        i = len(sock.msgs)
        use(ls)
        assert SA.state(pr)[ls]['built'] and not SA.state(pr)[ls].get('ready') and '0|A|STM|msg_last_stand_activated' in [f.get('message') for t, n, f in sock.msgs[i:] if n == 'LegacyModule']
        assert pr.menu_status(ls)['selected']
        # the %DURATION% in the hint: the ship's duration (user 2026-10-23: on Solaris Plus it said "%DURATION% seconds")
        ship('ship_solaris-plus')
        inc = 'ability_solaris-plus_incinerate-plus'
        reps = [r for k in ('toolTipSlotBar', 'toolTipItemBar') for l in pr.menu_status(inc)[k]['commandList'] for r in l['wildCardReplacements']]
        assert reps and all((r['wildcard'], r['replacement']) == ('%DURATION%', '%g' % SA.duration(pr, inc)) for r in reps), reps
        ship('ship_paladin')
        now = time.time()
        assert w.abilities.last_stand(now) and not SA.state(pr)[ls]['built'] and SA.state(pr)[ls]['ready'] > now
        assert not w.abilities.last_stand(now)                                  # no second time while on cooldown
        # the ability visuals (the client's VisualModifierAssemblyHelper): on the ship, on the target, link and extra area
        V = lambda k: SA.ABILITIES[k]['visual']['appearance']
        vm = lambda i: [(f['userId'], f['modifier'], f['attribute'], f['additionalAttribute'], f['activated'])
                        for f in sock.all(i, 'VisualModifierCommand')]
        i = len(sock.msgs)
        with w.lock:
            w.abilities.flash[ls] = 0
        wait(lambda: (pr.user_id, V(ls), 0, '', False) in vm(i))              # Last Stand: a short visual when triggered
        ship('ship_berserker')
        i = len(sock.msgs)
        use('ability_berserker_bsk')
        assert (pr.user_id, V('ability_berserker_bsk'), 0, '', True) in vm(i), vm(i)          # BERSERK on the ship
        use('ability_berserker_shl')
        assert (pr.user_id, V('ability_berserker_shl'), pr.user_id, '', True) in vm(i), vm(i)  # SHIELD_LINK: without a group on the ship
        i = len(sock.msgs)
        expire('ability_berserker_bsk')
        wait(lambda: (pr.user_id, V('ability_berserker_bsk'), 0, '', False) in vm(i))
        ship('ship_disruptor')
        n = npc('84')
        i = len(sock.msgs)
        use('ability_disruptor_shield-disarray')
        assert (n.id, V('ability_disruptor_shield-disarray'), 0, '', True) in vm(i), vm(i)     # SHIELD_DISARRAY on the target
        i = len(sock.msgs)
        expire('ability_disruptor_shield-disarray')
        wait(lambda: (n.id, V('ability_disruptor_shield-disarray'), 0, '', False) in vm(i))  # goes away from the same unit
        ship('ship_retiarus')
        n = npc('84')
        i = len(sock.msgs)
        use('ability_retiarus_chs')
        assert (pr.user_id, V('ability_retiarus_chs'), 0, str(n.id), True) in vm(i), vm(i)    # CHARGESHOT: extra area target
    finally:
        if s.world:
            s.world.stop()
    print('OK: menu (only the active ship\'s abilities, cooldown at login), timer (active -> cooldown -> ready), Travel, Fortify, '
          'Draw Fire, cloaking, Recon, Target Marker, JAM-X, Solace, Venom, Diminisher, Spectrum, Aegis shield repair, Speed Boost, '
          'Rapid Fire, CD booster, C-Elite, death, ship without abilities, achievement (%d messages)' % len(sock.msgs))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
