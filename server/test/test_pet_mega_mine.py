"""G-MM1 Mega Mine targets (darkorbitwiki p-e-t: "all players not in the group"): an enemy bot ship in range is hit; a bot of the pilot's
own company (attack rules), a group-member bot, a far one and aliens are not.
No real save is used (temporary folder). Usage: python -I test_pet_mega_mine.py
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_bot_mob as TM                 # noqa: E402  (bot and world setup)
import pet as PETM                        # noqa: E402


def main():
    w, sent, n = TM.rate()
    pr = w.p
    pr.d['pet'] = PETM.new_pet(pr)
    pet = PETM.Pet(pr, lambda m: None)
    pet.w = w
    now = time.time()
    hx, hy = w.hero_pos(now)
    pr.d['pilot'].update(factionId=1, clanId=0)
    n.bot.k['company'] = 2
    n.mover = type(n.mover)(hx + 4000, hy)
    w.hero = type(w.hero)(hx, hy)
    mx, my = hx + 4000, hy + 100                       # the mine far from the safe zones, next to the bot
    alien = w.spawn_npc_at('84', mx + 50, my)
    bots, players = pet.mine_targets(now, mx, my, 450)
    assert bots == [n] and players == [] and alien not in bots, bots
    n.bot.k['company'] = 1                                # own company: hit only while the panel allows attacking it (company_pvp)
    import settings as SET
    get = SET.get
    SET.get = lambda k, *a: True if k == 'company_pvp' else get(k, *a)
    assert pet.mine_targets(now, mx, my, 450)[0] == [n], 'company PvP on: the own-company bot was not hit'
    SET.get = lambda k, *a: False if k == 'company_pvp' else get(k, *a)
    assert pet.mine_targets(now, mx, my, 450)[0] == [], 'company PvP off: a bot of the own company was hit'
    SET.get = get
    n.bot.k['company'] = 2
    w.is_group_member = lambda uid: uid == n.bot.uid
    assert pet.mine_targets(now, mx, my, 450)[0] == [], 'a group-member bot was hit'
    w.is_group_member = lambda uid: False
    assert pet.mine_targets(now, mx + 3000, my, 450)[0] == [], 'a far bot was hit'
    print('OK: Mega Mine targets (enemy bot yes; own company, group, far, alien no)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
