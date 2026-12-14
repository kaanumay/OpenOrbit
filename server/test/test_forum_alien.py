"""Official Turkish forum (board-tr FAQ) findings: aliens, maps, the 5-2 trader, Echoes, Saturn Transmitter, Sunburst Lordakium, Invasion.
Findings: belgeler/forum_tr/karsilastirma/UZAYLI.md, SILAH.md, ILERLEME.md, KAPI.md, BAG3.md, BAG6.md, ARAYUZ.md;
result belgeler/forum_tr/_uygulama/UZAYLI_I.json.

Usage: python -I test_forum_alien.py
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402
import world                      # noqa: E402
import technology as TECH           # noqa: E402
import echoes as EC               # noqa: E402
import shop as SHP               # noqa: E402
import assembly as ASM            # noqa: E402

DATA = os.path.join(HERE, '..', 'data')
N = json.load(open(os.path.join(DATA, 'npc.json'), encoding='utf-8'))
U = json.load(open(os.path.join(DATA, 'alien_abilities.json'), encoding='utf-8'))['skills']
by = {v.get('npc_id'): v for v in N['types'].values() if isinstance(v, dict)}


def data():
    assert [by[i]['speed'] for i in (281, 282, 283, 284, 285)] == [350, 500, 450, 450, 450]
    assert by[281]['range'] == 800 and by[282]['hit'] == 0.85 and by[175]['speed'] == 422 and by[176]['speed'] == 127   # speeds from the official server recording (fadc2d8f)
    assert N['types']['111']['extra_reward']['resource_collectable_bifenon'] == {'count': 1, 'probability': 0.2}
    assert N['types']['npc121']['extra_reward']['resource_collectable_bifenon'] == 2
    assert N['types']['24']['extra_reward']['resource_logfile'] == {'count': 1, 'probability': 0.05}
    assert U['62']['summon_on_hit']['count'] == 7 and U['120']['regeneration']['hp_sec'] == 120000 and U['53']['slowing_shots']
    assert N['maps']['42']['bonus_ucb_cap'][1] == 100000 and 'slow' not in N['maps']['42']
    assert not any(g['tip'] == '252' for g in N['maps']['4']['npc'])          # in X-4 only in the Plague Mutation (etk_plagued_kristallin)
    s = N['types']['event_sunburst_lordakium']
    assert (s['hp'], s['shield'], s['npc_id'], s['reward']['ep']) == (400000, 600000, 76, 51200)
    ev = json.load(open(os.path.join(DATA, 'events.json'), encoding='utf-8'))['events']['sunburst']
    assert ev['map']['alien_spawns'][0]['type'] == 'event_sunburst_lordakium'
    new_systems = json.load(open(os.path.join(DATA, 'new_systems.json'), encoding='utf-8'))['nova']['skills']
    assert new_systems['pet_range-up']['increase'] == 1.7 and new_systems['pet_hp']['base'][0] == 0.9
    ist = json.load(open(os.path.join(DATA, 'extra_events.json'), encoding='utf-8'))['invasion']['gates']
    b = [a for g in ist.values() for w in g['waves'] for a in w['alien_spawns'] if a['name'] == 'Boss Kucurbium']
    assert b and all(a.get('permanent') for a in b)
    s1 = [a for w in ist['invasion_old_1_1']['waves'] for a in w['alien_spawns'] if a['name'] == 'Streuner']
    s3 = [a for w in ist['invasion_old_3_1']['waves'] for a in w['alien_spawns'] if a['name'] == 'Streuner']
    assert s1 and s3 and s1[0]['reward'] == s3[0]['reward']                     # the rewards are equal across the tiers
    print('Speeds, Bifenon table, log file, Battleray 7, Falcon repair, ??? map, Plague, Sunburst, N.O.V.A., Invasion: ok')


def game():
    """5-2 pirate trader x1.05; no technology in Echoes; Saturn Transmitter is open and counts for the PvP quest."""
    pr = T.new_profile('fu_trader', map_id=world.PIRATE_MARKET)
    w, sent = T.world(pr, world.PIRATE_MARKET)
    base = world.ore_prices(pr.d['pilot'].get('honourPoints', 0))
    w.at_trade = lambda: True
    info = w.trade_info()[1]
    assert info['prometiumPrice'] == int(base[0] * 1.05) and info['type'] == world.TRADE_PIRATE
    assert TECH.echoes_map(EC.D['hall']) and TECH.echoes_map(EC.D['maps'][0]) and not TECH.echoes_map(1)
    assert 'recipe_blueprint-ss-cpu' not in ASM.BOT
    c = SHP.ITEMS['combat_items']['alien_cpu']['ammunition_specialammo_ss-cpu']
    assert c['counts_as_player'] and len(c['kinds']) == 9 and all(t in world.CFG['types'] for t in c['kinds'])
    print('5-2 trader, Echoes technology ban, Saturn Transmitter: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    data()
    game()
    print('OK: forum alien findings')
    sys.stdout.flush()
    os._exit(0)
