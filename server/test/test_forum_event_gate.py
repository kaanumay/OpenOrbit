"""Findings from the official Turkish forum (board-tr FAQ): event gates (Plutus, Plutus Experiments, Permafrost, Quarantine, The Breach,
Frozen Labyrinth). Findings: belgeler/forum_tr/karsilastirma/BAG1.md, BAG2.md, BAG4.md, KAPI.md; result belgeler/forum_tr/_uygulama/ETKKAPI_I.json.

Usage: python -I test_forum_event_gate.py
"""
import os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_pve_events as T   # noqa: E402
import event_gate as EKP       # noqa: E402
import labyrinth as LAB            # noqa: E402

G = EKP.GATES


def gates():
    n, k = G['plutus'], G['plutus_easy']
    assert n['rule']['entry_sec'] == 1 and k['rule']['entry_sec'] == 15
    take = lambda g, name: next(a for w in g['waves'] for a in w['alien_spawns'] if a['name'] == name)
    assert take(n, 'Lac Lion')['range'] == 800 and take(n, 'Plutus')['shield_absorb'] == 0.5 and take(n, 'Cote Lo')['hit'] == 0.8
    kbox = [a['box'] for w in k['waves'] for a in w['alien_spawns'] if a.get('box') and a['box'].get('type') == 'GOP_EASY_BOX']
    assert kbox and not any('-xhd01' in r[0] for r in kbox[0]['contents']) and any('-xu01' in r[0] for r in kbox[0]['contents'])
    assert take(n, 'Turret')['behavior']['summon_on_hit']['type'] == 'eg_plutus_ek_fugitive' and n['extra_kinds']['fugitive']['fugitive']
    assert any(r[0] == 'ammunition_mine_acm-01' for r in take(n, 'Plutus')['box']['contents'])
    assert EKP.time_score(0) == 1000 and EKP.time_score(3600) == 0
    assert EKP.D['experiment']['wave_sec'] == 45
    p = G['permafrost']
    assert p['hp'] == 2
    ufo = take(p, 'UFO')['box']
    assert ufo['mod'] == 'one_of' and ufo['additional'][0][1:] == [15, 20]
    q = G['quarantine']['reward']
    assert q['rolls'][1][0] == [1, 1.0] and q['big_pack']['probability'] == 0.00001
    b = G['breach']
    w3 = b['waves'][2]
    assert sorted(a['name'] for a in w3['alien_spawns']) == ['Ice Meteoroid', 'Skoll', 'Super Ice Meteoroid'] and b['rule']['period'] == [['12-11', '01-01']]
    L = LAB.L
    assert L['skoll']['count'] == 3 and L['skoll']['probability'] == 1.0 and L['hours'][0] == [7, 9]
    assert 'lab_iceterion' in L['alien_spawns'] and L['alien_spawns']['lab_iceterion']['mine']['type'] == 'ammunition_mine_ice-01'   # client MINE_ICE, mine_21 (G1)
    sy = L['alien_spawns']['lab_synk']['box']['contents']
    assert any(r[0] == 'ammunition_rocketlauncher_bdr1212' for r in sy)
    print('Plutus (entry, combat values, XU01, runaway, mine, time score), experiment 45 s, Permafrost, Quarantine, Breach, Labyrinth: OK')


def quarantine_rolls():
    """Oil rolls: 1 guaranteed + 2 by chance + 2 (+ 10-15)."""
    pr = T.new_profile('fe_quar')
    m = T.shop(pr)
    extra = EKP.EventGates(pr, lambda s: None)
    extra.m = m
    got = []
    m.prize = lambda loot, n, source=None: got.append((loot, n)) or []
    real = random.random
    random.random = lambda: 0.5                        # 1 guaranteed, the 59% one of 2 drops, the 20% and 0.01% ones do not
    try:
        o = G['quarantine']['reward']
        loot, rows = o['rolls']
        n = sum(a for a, c in rows if not isinstance(a, list) and random.random() < c)
    finally:
        random.random = real
    assert loot == 'resource_collectable_indoctrineoil' and n == 3
    print('Quarantine Oil rolls: OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    gates()
    quarantine_rolls()
    print('OK: forum event gate findings')
    sys.stdout.flush()
    os._exit(0)
