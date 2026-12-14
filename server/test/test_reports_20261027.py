"""Reports F (2026-10-27) - a joint report from three players and own notes:
- P.E.T.: E launches a closed P.E.T. in passive mode, the R/D and gear shortcuts launch a closed P.E.T. with that gear (test_pet.py);
- aliens: Curcubitor aggressive, Plagued Kristallin passive; the gate aliens' shield absorption is 50% (with Moth it dies before the shield runs out);
- Halloween: the bosses and Trial of Terrors aliens are ghosts (GHOST_EFFECT), the bosses' uridium is doubled;
- Trial of Terrors: maps are mixed, 3 portals on transit + return to the base on the left (test_event_gate.py).
Evidence and decisions: bildirimler/2026-10-27/RAPOR.md (archived: belgeler/arsiv/OZET.md).

Usage: python -I test_reports_20261027.py
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import test_pve_events as T   # common layout: fake socket, Session, new_profile, world
import world                      # noqa: E402
import galaxy_gates as GALAXY               # noqa: E402
import combat_items as CIT           # noqa: E402
import upgrades as UPG            # noqa: E402
import time                       # noqa: E402
import tempfile                   # noqa: E402
import settings as SET                 # noqa: E402

GHOST = CIT.S['ghost']['visual']


def ghosts(w, n):
    return [m for m in w.ship_create(n)[1]['modifier'] if m['modifier'] == GHOST]


def aliens():
    """Aggression, the gate aliens' shield absorption, and dying with the Moth formation before the shield runs out."""
    tip = world.CFG['types']
    assert all(tip['event_curcubitor_x%d' % x]['aggressive'] for x in range(2, 9))
    assert tip['252']['aggressive'] is False                                 # Plagued Kristallin
    gg = [k for k in tip if k.startswith('gg_')]
    assert gg and all(tip[k]['shield_absorb'] == GALAXY.GATE_ABSORB == 0.5 for k in gg)
    assert all(tip[k]['shield_absorb'] == 0.5 for k in tip if k.startswith('eg_vortex_'))
    assert tip['80']['shield_absorb'] == 0.8 and 'shield_absorb' not in tip['78']    # the map aliens did not change
    T.events()
    pr = T.new_profile('bf_moth')
    w, sent = T.world(pr, 5)
    try:
        key = next(k for k in gg if tip[k]['hp'] >= tip[k]['shield'] > 0)
        with w.lock:
            n = w.spawn_npc_at(key, *w.hero_pos())
        pr.mods = lambda: {'shield_penetration': 0.2}                                # Moth: the share going to the shield is 50% x 0.8
        step = max(1, tip[key]['hp'] // 50)
        while n.alive and n.shield > 0:
            w.hit_npc(n.id, step, 1)
        assert not n.alive, (key, n.hp, n.shield)                              # the hull ends before the shield
    finally:
        w.stop()
    print('aliens: ok')


def halloween():
    """On Halloween the boss is a ghost and its uridium doubled; an ordinary alien and a non-event day do not change; Trial of Terrors all of them."""
    pr = T.new_profile('bf_ghost')
    for on in (False, True):
        T.events(*(['halloween'] if on else []))
        w, sent = T.world(pr, 7)                                            # 2-3: no X-1 interruption
        try:
            with w.lock:
                boss, plain = w.spawn_npc_at('29', 1000, 1000), w.spawn_npc_at('78', 1200, 1000)
                assert bool(ghosts(w, boss)) is on and not ghosts(w, plain)
                base = world.CFG['types']['29']['reward']['uridium']
                assert base and w.kill_reward(boss)['uridium'] == (2 * base if on else base)
                assert w.kill_reward(plain)['uridium'] == world.CFG['types']['78']['reward']['uridium']
        finally:
            w.stop()
    T.events('halloween')
    w, sent = T.world(pr, 227)
    try:
        with w.lock:
            n = w.spawn_npc_at('eg_vortex_0_0', 1000, 1000, wave=True)
            assert ghosts(w, n)
    finally:
        w.stop()
    T.events()
    print('Halloween: ok')


def loot_and_aim():
    """The alien's extra resources are in the cargo box (when collected); the aim CPU's counter is Xenomit / 10."""
    T.events()
    pr = T.new_profile('bf_loot')
    w, sent = T.world(pr, 7)
    try:
        before = pr.resource('resource_collectable_bifenon')
        with w.lock:
            n = w.spawn_npc_at('80', *w.hero_pos())                         # Cubikon: 2 Biphenon
            w.kill(n)
        time.sleep(world.COMBAT['box_delay_sec'] + 0.3)
        with w.lock:
            w.step(time.time())
            assert pr.resource('resource_collectable_bifenon') == before
            h = next(h for h, b in w.boxes.items() if b.get('extra'))
            assert w.boxes[h]['extra'] == {'resource_collectable_bifenon': 2}
            assert w.take_box(h) is not False
        assert pr.resource('resource_collectable_bifenon') == before + 2
    finally:
        w.stop()
    menu = CIT.S['aim_cpu']['menu']
    pr.d['equipment'].setdefault('extra', []).append('equipment_extra_cpu_aim-02')
    pr.add_ores({CIT.XENOMIT: 125 - pr.ore_count(CIT.XENOMIT)})
    st = CIT.menu_status(pr, menu, {})
    assert st['counterValue'] == 12 and st['counterStyle'] == 4, st
    print('loot box, aim CPU counter: ok')


def cbs_assembly():
    """An idle CBS module is in the inventory (level, health); it is upgraded in Assembly, its level and maximum health rise."""
    T.events()
    pr = T.new_profile('bf_cbs')
    pr.d.setdefault('other_items', {})['module_ltm-lr'] = 1
    o = T.Session(pr)
    try:
        c = o.s.cbs
        iid, m = next(iter(c.st['modules'].items()))
        inv = [it for it in (f['item'] for n, f in o.sock.msgs if n == 'InventoryItemUpdatedCommand') if it['itemId'] == int(iid)]
        assert inv and inv[-1]['lootId'] == 'module_ltm-lr' and inv[-1]['upgradeLevel'] == 0, inv
        key = UPG.UP_OF['module_ltm-lr']
        hp0 = c.mx(m)[0]
        need, secs = o.s.assembly.up.cost(key, 0, 1)
        for loot, a in need.items():
            if loot == 'currency_uridium':
                pr.d['pilot']['uridium'] += a
            elif loot == 'currency_credits':
                pr.d['pilot']['credits'] += a
            else:
                pr.add_resource(loot, a)
        up = o.s.assembly.up
        o.req('AssemblyBuildRequest', recipeLootId=key, targetItemId=int(iid), amount=1)      # the client's request
        assert '%s|%s' % (key, iid) in up.st
        up.st['%s|%s' % (key, iid)]['end_time'] = 0
        i = o.mark()
        o.req('AssemblyCollectRequest', recipeLootId=key, targetItemId=int(iid))
        inv = [f['item'] for n, f in o.sock.msgs[i:] if n == 'InventoryItemUpdatedCommand' and f['item']['itemId'] == int(iid)]
        assert inv and inv[-1]['upgradeLevel'] == 1, inv
        assert m['level'] == 1 and c.mx(m)[0] > hp0 and m['hp'] == c.mx(m)[0]
    finally:
        o.stop()
    print('CBS module Assembly upgrade: ok')


def unique_package():
    """The Defcom-Raven package is bought once, then leaves the list; it reappears when the panel's pack_limit setting is turned off."""
    T.events()
    pr = T.new_profile('bf_package')
    m = T.shop(pr)
    loot, cat = 'package_pack-defcom-raven', 'ship'
    ids = lambda: {it['lootId'] for it in m.shop_list(cat)[1]['itemList']}
    path = os.path.join(tempfile.mkdtemp(prefix='oo_reports_f_settings_'), 'settings.json')
    SET.configure(['x'], path)
    SET.REFRESH_SEC = 0
    try:
        assert loot in ids() and not m.package_done(loot)
        pr.d['pilot']['uridium'] = 10 ** 8
        m.buy(loot, 1, cat, cat)
        assert any(s_['lootId'] == 'ship_defcom-raven' for s_ in pr.d['ships'].values())
        assert loot not in ids() and m.package_done(loot) and loot in pr.d['unique_packages']
        u = pr.d['pilot']['uridium']
        m.buy(loot, 1, cat, cat)                                              # not bought a second time
        assert pr.d['pilot']['uridium'] == u
        SET.write(path, {'pack_limit': False})
        SET._state['mtime'] = None
        assert loot in ids() and not m.package_done(loot)
        assert 'package_event-deal-halloween-ammo-pack' not in pr.d['unique_packages']    # ordinary packages are unlimited
    finally:
        SET.configure(['x'], None)
    print('unique package: ok')


if __name__ == '__main__':
    aliens()
    halloween()
    loot_and_aim()
    cbs_assembly()
    unique_package()
    print('ALL OK')
