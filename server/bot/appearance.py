"""The bot's appearance: ship design, drones and formation, title, gate rings. Built from the messages the player sends to other players
(game.appearance): ShipCreateCommand.typeId and galaxyGatesDone, "0|n|t" title, "0|n|d" drones.

Design and formation are bought at the shop price like a player: only if it is a small share of its savings, depending on its love of showing off. The design
is only from the cosmetic ones (designs with bonuses change strength; the strength calculation does not know designs). The formation is permanent by personality:
aggressive Arrow/Pincer, cautious Turtle, grinder Star. The title comes from the game's achievement thresholds (alien, EP, honor); whether to
show it depends on personality. The choices are in the bot's record (gear['design'], k['formation'], k['formations']).

Drone designs (per drone like on the player, at the shop price): Havoc with a bonus (aggressive: +10% drone laser if all drones are Havoc) and
Hercules (cautious: +20% HP), plus cosmetic looks. In the bot's record gear['drone_design'] = {'design': [loot], 'appearance': [loot]},
by the ordered layout of the drones (by loot name, the order in the string); if all drones have the same bonus design it takes part in the strength calculation
(catalog values). Some bots collect one (a matching set), some mix it with the other when money is short.
"""
import math, zlib

from legacy_protocol import legacy
from . import catalog as K

FORMATION = {'drone_formation_default': 0, 'drone_formation_f-01-tu': 1, 'drone_formation_f-02-ar': 2,
             'drone_formation_f-04-st': 4, 'drone_formation_f-05-pi': 5}
# the game's minimum (items.json formation_rules: Arrow 4, Pincer 6); Turtle and Star have none in the game, but a bot does not fly a formation
# with 1-3 drones (player report 2026-11-02: formations with 1-2 drones looked odd)
MIN_DRONES = {'drone_formation_f-01-tu': 4, 'drone_formation_f-02-ar': 4, 'drone_formation_f-04-st': 4, 'drone_formation_f-05-pi': 6}
# (title, statistic, threshold): the game's achievements (data/achievements.json achievement_destroy_aliens, _experience, _honor)
TITLES = (('title_achievement_honor-2', 'honor', 2500000), ('title_achievement_experience-2', 'ep', 10000000000),
            ('title_achievement_destroy_aliens-2', 'npc', 1000000), ('title_achievement_honor-1', 'honor', 450000),
            ('title_achievement_experience-1', 'ep', 100000000), ('title_achievement_destroy_aliens-1', 'npc', 1000))


def _stable_hash(bot, salt):
    return zlib.crc32(('%s|%s' % (salt, bot.name)).encode())


def showiness(bot):
    """Love of showing off (0-1): for those who are not thrifty, are competitive and are social."""
    return max(0.0, min(1.0, 0.5 * (1 - bot.o('frugality')) + 0.3 * bot.o('rivalry') + 0.2 * bot.o('sociability')))


def _can_afford(bot, currency, price):
    """If it is a small share of its savings (if it has 4-10 times as much, depending on thriftiness)."""
    return bot.k['credits' if currency == 'C' else 'uridium'] >= price * (4 + 6 * bot.o('frugality'))


def _rich(bot, f):
    """Money is no object (50 times the price): even a bot that rarely shows off buys the look (a gift of millions is spent)."""
    return bool(f) and bot.k['credits' if f[0] == 'C' else 'uridium'] >= f[1] * 50


# ------------------------------------------------------------------------------------------------------------ purchase
def cosmetic_designs(ship):
    return sorted(l for l, f in K.prices().items() if l.startswith(ship + '_design_') and l not in K.ITEMS['designs'])


def drone_count(bot):
    return sum(bot.k['gear'].get('drone', {}).values())


def drone_sequence(bot):
    """The drones' loots, in string order (by loot name)."""
    return [d for d, k in sorted(bot.k['gear'].get('drone', {}).items()) for _ in range(k) if d in K.ITEMS['drones']]


def drone_ids(bot):
    """The client's (design, look) ids for each drone (0 standard), in drone-array order."""
    dt = bot.k['gear'].get('drone_design') or {}
    t, g = dt.get('design') or [], dt.get('appearance') or []
    designs = K.ITEMS['drone_designs']
    out = []
    for i, _ in enumerate(drone_sequence(bot)):
        out.append((designs.get(t[i] if i < len(t) else '', {}).get('id', 0), designs.get(g[i] if i < len(g) else '', {}).get('id', 0)))
    return out


def drone_preference(bot):
    """Drone design with a bonus: Havoc for aggressive, Hercules for cautious."""
    return 'drone_designs_havoc' if bot.o('aggression') >= 0.5 else 'drone_designs_hercules'


def drone_looks():
    """Cosmetic drone looks sold in the shop (except the expensive ones with event prices: at most 100,000)."""
    designs = K.ITEMS['drone_designs']
    return sorted(l for l, v in designs.items() if v.get('slot') == 'visual' and K.price(l) and K.price(l)[1] <= 100000
                  and not v.get('per_event'))


def drone_shopping(bot):
    """One more drone: first the design with a bonus (when money allows; a third of the time, when money is short, it mixes in the other bonus design), then
    sometimes a cosmetic look. At most one purchase per call; True if it bought something."""
    n = len(drone_sequence(bot))
    if not n:
        return False
    dt = bot.k['gear'].setdefault('drone_design', {})
    designs, looks = dt.setdefault('design', []), dt.setdefault('appearance', [])
    del designs[n:], looks[n:]
    designs += [''] * (n - len(designs))
    looks += [''] * (n - len(looks))
    ist = drone_preference(bot)
    mixed = _stable_hash(bot, 'drone') % 3 == 0
    order = [ist] + ([x for x in ('drone_designs_havoc', 'drone_designs_hercules') if x != ist] if mixed else [])
    for i in range(n):
        if designs[i]:
            continue
        for loot in order:
            f = K.price(loot)
            if f and _can_afford(bot, *f) and bot.pay(*f):
                designs[i] = loot
                bot.event('new_design', item=loot)
                bot.loadout_changed()
                return True
        break                                            # not enough money: the next drone waits, move on to cosmetics
    option = drone_looks()
    if not option or '' not in looks:
        return False
    loot = option[_stable_hash(bot, 'appearance') % len(option)]
    f = K.price(loot)
    if _rich(bot, f) or bot.r.random() < 0.5 * showiness(bot):
        for i in range(n):
            if not looks[i] and f and _can_afford(bot, *f) and bot.pay(*f):
                looks[i] = loot
                bot.event('new_design', item=loot)
                return True
    return False


def luxury(bot, now):
    """Purchases for the look and for fun (user request 2026-11-12): a P.E.T. design (each bot's own taste, the same one always) and, at most
    once a day, a pack it has not bought yet (designs, ammo, boosters ...) that costs at most 2% of its wealth: a rich or showy bot."""
    p = bot.k['gear'].get('pet')
    if p and not p.get('design'):
        option = sorted(l for l in K.PET['designs'] if K.price(l))
        loot = option[_stable_hash(bot, 'pet_design') % len(option)] if option else None
        f = K.price(loot) if loot else None
        if loot and (_rich(bot, f) or bot.r.random() < 0.3 * showiness(bot)) and _can_afford(bot, *f) and bot.pay(*f):
            p['design'] = loot
            bot.event('new_design', item=loot)
            bot.loadout_changed()
    if now < bot.k.get('pack_t', 0) or showiness(bot) < 0.4 and not bot.k['uridium'] > 5_000_000:
        return
    bot.k['pack_t'] = now + 86400 * (0.5 + bot.r.random())
    wealth = bot.k['credits'] + bot.k['uridium'] * 100
    owned = set(bot.k.get('packs') or ())
    packs = [(l, K.price(l)) for l, rows in K.ITEMS.get('payment_packages', {}).items()
             if isinstance(rows, list) and l not in owned and K.price(l)]
    packs = [(l, f) for l, f in packs if f[1] * (100 if f[0] == 'U' else 1) <= wealth * 0.02 and _can_afford(bot, *f)]
    if packs:
        loot, f = bot.r.choice(packs)
        if bot.pay(*f) and bot.add(loot):
            bot.event('purchase', item=loot, price=f[1], currency=f[0])


def formation_preference(bot):
    """The formation wanted by personality (the first one the drone count allows)."""
    n = drone_count(bot)
    if not n:
        return 'drone_formation_default'
    if bot.o('aggression') > 0.65:
        order = ('drone_formation_f-05-pi', 'drone_formation_f-02-ar')
    elif bot.o('risk') < 0.35:
        order = ('drone_formation_f-01-tu',)
    elif bot.o('ambition') > 0.6:
        order = ('drone_formation_f-04-st', 'drone_formation_f-02-ar')
    else:
        order = ('drone_formation_f-02-ar', 'drone_formation_f-01-tu')
    return next((f for f in order if n >= MIN_DRONES.get(f, 0)), 'drone_formation_default')


def shopping(bot, now):
    """Every half hour: design and formation (if the shop permission and money allow). Drone designs and looks are bought for every drone
    the money allows in one go (one per call kept a gifted bot buying for a day)."""
    if now < bot.__dict__.get('_cosmetic_t', 0) or not bot.permission.get('shop', True):
        return
    bot._cosmetic_t = now + 1800
    from . import loot as LT
    LT.buy_boosters(bot)                                  # boosters it keeps running (loot.buy_boosters)
    e = bot.k['gear']
    designs = e.get('design')
    if not designs or not designs.startswith(e['ship'] + '_design_'):
        option = cosmetic_designs(e['ship'])
        loot = option[_stable_hash(bot, e['ship']) % len(option)] if option else None   # each bot's taste: always the same design on the same ship
        f = K.price(loot) if loot else None
        if loot and (_rich(bot, f) or bot.r.random() < 0.4 * showiness(bot)):
            if f and _can_afford(bot, *f) and bot.pay(*f):
                e['design'] = loot
                bot.event('new_design', item=loot)
    for _ in range(2 * K.ITEMS['max_drones']):
        if not drone_shopping(bot):
            break
    luxury(bot, now)
    owner = bot.k.setdefault('formations', ['drone_formation_default'])
    ist = formation_preference(bot)
    if ist not in owner:
        f = K.price(ist)
        if f and _can_afford(bot, *f) and bot.pay(*f):
            owner.append(ist)
    if ist in owner:
        bot.k['formation'] = ist
    elif bot.k.get('formation') not in owner or drone_count(bot) < MIN_DRONES.get(bot.k.get('formation'), 0):
        bot.k['formation'] = 'drone_formation_default'


# ------------------------------------------------------------------------------------------------------------ appearance
def tip(bot):
    """ShipCreateCommand.typeId: the design worn or the ship."""
    e = bot.k['gear']
    t = e.get('design')
    return t if t and t.startswith(e['ship'] + '_design_') else e['ship']


def rings(bot):
    """galaxyGatesDone: the bits of the gates it completed (galaxy_gates.RINGS)."""
    import galaxy_gates as GT
    return sum(GT.RINGS.get(k, 0) for k in set((bot.k.get('gate') or {}).get('done', ())))


def drone_level(bot):
    """Drones level up as they kill aliens (drone points in the game): level 2-6 at 200, 800, 1,800, 3,200, 5,000 aliens."""
    return 1 + min(5, int(math.sqrt(bot.k['stats'].get('npc', 0) / 200.0)))


def title(bot):
    """The top title it earned; None for a bot that chose not to show it (not showy)."""
    if showiness(bot) < 0.35:
        return None
    st = {'honor': bot.k['honor'], 'ep': bot.k['ep'], 'npc': bot.k['stats'].get('npc', 0)}
    return next((u for u, a, threshold in TITLES if st[a] >= threshold), None)


# ------------------------------------------------------------------------------------------------------------ P.E.T. in space
# The bot's P.E.T. (catalog.pet_add; user request 2026-11-12: "make the P.E.T.s visible") flies next to its ship: shown with the ship
# (PetActivationCommand, like another player's P.E.T.: pet.view_msgs), every move of the ship moves it to the same point with its offset, and it
# is removed with the ship (pet_traffic, in world.deliver). Its look: the bought P.E.T. design, otherwise the level's look (pet.ship_type).
PET_ID_BASE = 170000000          # bots' P.E.T. ids (players' P.E.T.s 160000000, aliens 150300000, CBS 157000000)
PETS = {}                        # bot ship id -> (P.E.T. id, dx, dy)


def pet_level(bot):
    p = bot.k['gear'].get('pet') or {}
    return max(1, min(len(K.PET['levels']), int(p.get('level') or 1)))


def pet_look(bot):
    p = bot.k['gear'].get('pet') or {}
    t = K.PET['designs'].get(p.get('design') or '')
    if t:
        return t
    lv = pet_level(bot)
    return [t for need, t in K.PET['ship_type'] if lv >= need][-1]


def pet_show(n, x, y, relation=0):
    """The bot's P.E.T. next to the ship at (x, y) -> [PetActivationCommand] (registered for pet_traffic); [] without a P.E.T."""
    b = n.bot
    if not b.k['gear'].get('pet'):
        PETS.pop(n.id, None)
        return []
    a = (_stable_hash(b, 'pet') % 360) * math.pi / 180
    dx, dy = int(math.cos(a) * 150), int(math.sin(a) * 150)
    pid = PET_ID_BASE + n.id % 10 ** 7
    PETS[n.id] = (pid, dx, dy)
    pl = b.profile.d['pilot'] if getattr(b, 'profile', None) is not None else {}
    return [('PetActivationCommand', dict(
        ownerId=n.id, petId=pid, petDesignId=pet_look(b), expansionStage=1, petName='P.E.T. %s' % b.name, petFactionId=b.company,
        petClanID=int(pl.get('clanId') or 0), petLevel=pet_level(b), clanTag=pl.get('clanTag', ''),
        clanRelationship={'_': 'ClanRelationModule', 'type': relation}, x=int(x + dx), y=int(y + dy), petSpeed=int(n.speed()),
        isInIdleMode=False, isVisible=True, minimapStrategyModule={'_': 'MinimapStrategyModule', 'minimapStrategy': 0}))]


def pet_traffic(w, msgs):
    """Messages to a client with the bots' P.E.T.s following: a move of a shown bot ship moves its P.E.T. too, its removal removes the P.E.T."""
    out = []
    for m in msgs:
        out.append(m)
        uid = m[1].get('userId') if isinstance(m[1], dict) else None
        e = PETS.get(uid)
        if e is None:
            continue
        if m[0] == 'MoveCommand' and uid in w.visible:
            out.append(('MoveCommand', dict(userId=e[0], x=int(m[1]['x']) + e[1], y=int(m[1]['y']) + e[2], timeToTarget=m[1]['timeToTarget'])))
        elif m[0] == 'ShipRemoveCommand':
            out.append(('ShipRemoveCommand', {'userId': e[0]}))
    return out


def messages(n):
    """Title and drone messages that go out with the ship (like game.appearance)."""
    import achievement as BS
    b = n.bot
    out = []
    u = title(b)
    if u in BS.TITLES:
        out.append(legacy('0|n|t|%d|%d|%s' % (n.id, BS.TITLES[u], u)))
    drones = drone_sequence(b)
    if drones:
        lv = drone_level(b)
        body = '|'.join('%d|%d|%d|%d' % (K.ITEMS['drones'][d]['type'], lv, t, g) for d, (t, g) in zip(drones, drone_ids(b)))
        f = FORMATION.get(b.k.get('formation') or '', 0)
        out.append(legacy('0|n|d|%d|%d|%s' % (n.id, f, body)))
    return out
