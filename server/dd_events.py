"""H.I.T.A.C. Generator and Spaceball Fanshop from Dark Dominion (user request 2026-11-23: "добавь эти ивенты с ДД в опен орбит 1 в 1 в игру и в
панели для редактирования наград"; data/dd_events.json <- DD's server/data/h5/events.json, h5/eventsw.py, h5/play.py).

DD (the offline HTML5 DarkOrbit) has them on its /event page (server/events.py, js/event.js):
  H.I.T.A.C. Generator  tickets (Blue, Green, Red, Yellow) -> Spin x1 / x10: each ticket one reward from its table (relative chances,
                        amount min-max); a ship already owned gives owned_ship_uridium instead; a logbook of the last 10 rewards
  Spaceball Fanshop     Spaceball Coins -> products: 'each' (coins per piece), 'batch' (coins per `per` pieces: CBO-100 by 100), 'once'
                        (a Goliath design, refused when owned)
Where they come from in OpenOrbit: its own Hitac event (hitac_lottery.py: the mothership, Hitac 2.0 too) drops hitac_boxes.per_kill ticket
boxes on the pilot's kill, each a ticket of a random colour x the kill multiplier (DD: +1 per kill up to multiplier_max, kept in the profile);
its Spaceball goal (spaceball.py) drops DD's 30 goal boxes (goal_boxes: coins 3-9 each, uridium, credits, UCB-100, RB-214) besides
OpenOrbit's own prize boxes (2026-11-24). Tickets and coins
are counters in the profile, not client items: a box's line goes to the client's log as text (world.grant_loot 'dd_event:<what>').
The generator's rewards use the panel's event reward multipliers (shop.prize 'event'); a purchase is exact (shop.reward).
In the profile: dd_events {tickets: {BlueTicket: n ...}, coins, log: [{loot, amount, ticket, ts}] (newest first), mult}.
UI: the panel's in-game page "Event Center" and the plugin's EventWindow.cs, both through panel_channel /ddevents.
"""
import math, random, time

import game_data as DATA
from galaxy_gates import screen

D = DATA.load('dd_events.json')
TICKETS = ('BlueTicket', 'GreenTicket', 'RedTicket', 'YellowTicket')
PREFIX = 'dd_event:'                     # box contents: 'dd_event:BlueTicket', 'dd_event:coin'
COIN = 'coin'
LOG_MAX = 10
TEXTS = {
    'en': {'ticket': 'You received {n} x {name} (H.I.T.A.C. Generator in the Event Center).',
           'coin': 'You received {n} Spaceball Coins (Spaceball Fanshop in the Event Center).',
           'hitac': 'H.I.T.A.C. destroyed: {boxes} ticket boxes! The next one gives x{mult}.',
           'no_ticket': 'You have no tickets of this type.', 'ticket_bad': 'Invalid ticket.', 'not_enough': 'Not enough Spaceball coins.',
           'qty': 'Invalid amount.', 'owned': 'Already owned.', 'unknown': 'Unknown item.', 'bought': 'Purchase successful.',
           'received': 'You received {amount} {item}.', 'uridium': '{n} Uridium (the ship is already yours)'},
    'ru': {'ticket': 'Получено: {name} x{n} (Генератор H.I.T.A.C. в «Центре событий»).',
           'coin': 'Получено монет Спейсбола: {n} (Фан-магазин Спейсбола в «Центре событий»).',
           'hitac': 'H.I.T.A.C. уничтожен: ящиков с билетами {boxes}! Следующий даст x{mult}.',
           'no_ticket': 'У вас нет билетов этого типа.', 'ticket_bad': 'Неверный билет.', 'not_enough': 'Недостаточно монет Спейсбола.',
           'qty': 'Неверное количество.', 'owned': 'Уже есть.', 'unknown': 'Неизвестный товар.', 'bought': 'Покупка совершена.',
           'received': 'Вы получили {amount} {item}.', 'uridium': '{n} уридия (корабль уже есть)'},
    'tr': {'ticket': '{name} x{n} alındı (Etkinlik Merkezi: H.I.T.A.C. Jeneratörü).',
           'coin': '{n} Spaceball Jetonu alındı (Etkinlik Merkezi: Spaceball Taraftar Mağazası).',
           'hitac': 'H.I.T.A.C. yok edildi: {boxes} bilet kutusu! Sıradaki x{mult} verir.',
           'no_ticket': 'Bu tür biletin yok.', 'ticket_bad': 'Geçersiz bilet.', 'not_enough': 'Yeterli Spaceball jetonu yok.',
           'qty': 'Geçersiz miktar.', 'owned': 'Zaten sende var.', 'unknown': 'Bilinmeyen ürün.', 'bought': 'Satın alındı.',
           'received': '{amount} {item} aldın.', 'uridium': '{n} uridium (gemi zaten sende)'},
    # the panel's other languages (user request 2026-12-06: everything added to the game in every language)
    'de': {'ticket': 'Du hast {n} x {name} erhalten (H.I.T.A.C.-Generator im Eventcenter).',
           'coin': 'Du hast {n} Spaceball-Münzen erhalten (Spaceball-Fanshop im Eventcenter).',
           'hitac': 'H.I.T.A.C. zerstört: {boxes} Ticketkisten! Der nächste gibt x{mult}.',
           'no_ticket': 'Du hast keine Tickets dieser Art.', 'ticket_bad': 'Ungültiges Ticket.', 'not_enough': 'Nicht genug Spaceball-Münzen.',
           'qty': 'Ungültige Menge.', 'owned': 'Bereits im Besitz.', 'unknown': 'Unbekannter Artikel.', 'bought': 'Kauf erfolgreich.',
           'received': 'Du hast {amount} {item} erhalten.', 'uridium': '{n} Uridium (das Schiff gehört dir schon)'},
    'es': {'ticket': 'Has recibido {n} x {name} (Generador H.I.T.A.C. en el Centro de eventos).',
           'coin': 'Has recibido {n} monedas de Spaceball (Tienda de fans de Spaceball en el Centro de eventos).',
           'hitac': 'H.I.T.A.C. destruido: ¡{boxes} cajas de billetes! El siguiente da x{mult}.',
           'no_ticket': 'No tienes billetes de este tipo.', 'ticket_bad': 'Billete no válido.', 'not_enough': 'No tienes suficientes monedas de Spaceball.',
           'qty': 'Cantidad no válida.', 'owned': 'Ya lo tienes.', 'unknown': 'Artículo desconocido.', 'bought': 'Compra realizada.',
           'received': 'Has recibido {amount} {item}.', 'uridium': '{n} de uridio (la nave ya es tuya)'},
    'fr': {'ticket': 'Tu as reçu {n} x {name} (Générateur H.I.T.A.C. dans le Centre d\'événements).',
           'coin': 'Tu as reçu {n} pièces Spaceball (Boutique des fans de Spaceball dans le Centre d\'événements).',
           'hitac': 'H.I.T.A.C. détruit : {boxes} boîtes de tickets ! Le prochain donne x{mult}.',
           'no_ticket': 'Tu n\'as aucun ticket de ce type.', 'ticket_bad': 'Ticket non valide.', 'not_enough': 'Pas assez de pièces Spaceball.',
           'qty': 'Quantité non valide.', 'owned': 'Déjà possédé.', 'unknown': 'Article inconnu.', 'bought': 'Achat effectué.',
           'received': 'Tu as reçu {amount} {item}.', 'uridium': '{n} uridium (le vaisseau est déjà à toi)'},
    'pl': {'ticket': 'Otrzymano {n} x {name} (Generator H.I.T.A.C. w Centrum wydarzeń).',
           'coin': 'Otrzymano monety Spaceball: {n} (Sklep kibica Spaceball w Centrum wydarzeń).',
           'hitac': 'H.I.T.A.C. zniszczony: skrzynek z biletami: {boxes}! Następny da x{mult}.',
           'no_ticket': 'Nie masz biletów tego rodzaju.', 'ticket_bad': 'Nieprawidłowy bilet.', 'not_enough': 'Za mało monet Spaceball.',
           'qty': 'Nieprawidłowa ilość.', 'owned': 'Już posiadasz.', 'unknown': 'Nieznany przedmiot.', 'bought': 'Zakup udany.',
           'received': 'Otrzymano {amount} {item}.', 'uridium': '{n} uridium (statek już masz)'},
    'pt': {'ticket': 'Você recebeu {n} x {name} (Gerador H.I.T.A.C. na Central de eventos).',
           'coin': 'Você recebeu {n} moedas de Spaceball (Loja de fãs de Spaceball na Central de eventos).',
           'hitac': 'H.I.T.A.C. destruído: {boxes} caixas de bilhetes! O próximo dá x{mult}.',
           'no_ticket': 'Você não tem bilhetes deste tipo.', 'ticket_bad': 'Bilhete inválido.', 'not_enough': 'Moedas de Spaceball insuficientes.',
           'qty': 'Quantidade inválida.', 'owned': 'Já possui.', 'unknown': 'Item desconhecido.', 'bought': 'Compra realizada.',
           'received': 'Você recebeu {amount} {item}.', 'uridium': '{n} de urídio (a nave já é sua)'},
}


def lang_of(shop):
    """The client's language (shop.lang, set at login): one of the panel's eight, English otherwise."""
    s = str(getattr(shop, 'lang', '') or '').lower()[:2]
    return s if s in TEXTS else 'en'


def text(lang, key, **kw):
    s = (TEXTS.get(lang) or TEXTS['en']).get(key) or TEXTS['en'][key]
    return s.format(**kw)


def tickets():
    """The tickets that have a table (the World Editor may change the tables, not the four kinds)."""
    return [t for t in TICKETS if t in D.get('tickets', {})]


def ticket_name(t, lang='en'):
    n = (D['tickets'].get(t) or {}).get('name') or {}
    return n.get(lang) or n.get('en') or t


def state(p):
    st = p.d.setdefault('dd_events', {})
    st.setdefault('tickets', {})
    st.setdefault('coins', 0)
    st.setdefault('log', [])
    st.setdefault('mult', 1)
    return st


def owned(p, loot):
    return any(x.get('lootId') == loot for x in p.d.get('ships', {}).values())


# ------------------------------------------------------------ drops
def grant(p, what, n, lang='en'):
    """A box's 'dd_event:<what>' row (world.grant_loot): tickets or coins to the profile -> the log line."""
    n = int(n)
    if n <= 0:
        return []
    st = state(p)
    with p.lock:
        if what == COIN:
            st['coins'] = int(st['coins']) + n
        elif what in TICKETS:
            st['tickets'][what] = int(st['tickets'].get(what, 0)) + n
        else:
            return []
        p.dirty = True
    return [screen(text(lang, 'coin', n=n) if what == COIN else text(lang, 'ticket', n=n, name=ticket_name(what, lang)))]


def hitac_kill(p, w, x, y, box_type, lang='en'):
    """The pilot destroyed a Hitac mothership: hitac_boxes.per_kill boxes, each a ticket of a random colour x the kill multiplier; the multiplier
    +1 for the next one (DD eventsw.hitac_removed) -> messages."""
    b = D.get('hitac_boxes') or {}
    kinds = tickets()
    if not kinds:
        return []
    st = state(p)
    mult = max(1, int(st.get('mult', 1)))
    spread = int(b.get('spread', 250))
    for _ in range(int(b.get('per_kill', 3))):
        h = w.drop_box(box_type, x + random.randint(-spread, spread), y + random.randint(-spread, spread), None, b.get('life_sec', 300))
        w.boxes[h]['event'] = {'type': box_type, 'mod': 'all', 'guaranteed': [[PREFIX + random.choice(kinds), mult]]}
    with p.lock:
        st['mult'] = min(int(b.get('multiplier_max', 256)), mult + 1)
        p.dirty = True
    return [screen(text(lang, 'hitac', boxes=int(b.get('per_kill', 3)), mult=st['mult']), big=True)]


def goal_boxes(w, gx, gy, box_type):
    """DD's Spaceball goal (h5/play.py ball_goal): spaceball_coins.boxes boxes for spaceball_box.life_sec, spaceball_box.radius from the
    goal, each with per_box Spaceball Coins and spaceball_box.contents (each row by its chance, the amount from min to max) -> how many.
    OpenOrbit's own prize boxes come on top (spaceball.goal); they used to carry the coins, 7 boxes in all (user report 2026-11-24:
    "нужно больше коробок после мяча")."""
    c, b = D.get('spaceball_coins') or {}, D.get('spaceball_box') or {}
    lo, hi = (c.get('per_box') or [3, 9])[:2]
    r0, r1 = (b.get('radius') or [100, 900])[:2]
    rows = [[x['loot'], [int(x.get('min', 1)), max(int(x.get('min', 1)), int(x.get('max', 1)))], float(x.get('chance', 100))]
            for x in b.get('contents') or [] if x.get('loot')]
    n = int(c.get('boxes', 30))
    for _ in range(n):
        a, r = random.uniform(0, 2 * math.pi), random.uniform(float(r0), float(max(r0, r1)))
        x = min(max(200, gx + r * math.cos(a)), w.map_w - 200)
        y = min(max(200, gy + r * math.sin(a)), w.map_h - 200)
        h = w.drop_box(box_type, int(x), int(y), None, int(b.get('life_sec', 45)))
        coins = random.randint(int(lo), int(max(lo, hi)))
        w.boxes[h]['event'] = {'type': box_type, 'mod': 'all', 'contents': rows,
                               'guaranteed': [[PREFIX + COIN, coins]] if coins > 0 else []}
    return n


# ------------------------------------------------------------ generator
def table(ticket):
    return (D['tickets'].get(ticket) or {}).get('rewards') or []


def pick(ticket):
    """One reward row by its relative chance (DD events._hitac_reward)."""
    rows = [r for r in table(ticket) if float(r.get('chance', 0)) > 0]
    if not rows:
        return None
    x = random.uniform(0, sum(float(r['chance']) for r in rows))
    for r in rows:
        x -= float(r['chance'])
        if x <= 0:
            return r
    return rows[-1]


def spin(p, shop, ticket, times=1, lang='en'):
    """Spin x1 / x10 -> (client messages, result for the UI)."""
    if ticket not in tickets() or not any(float(r.get('chance', 0)) > 0 for r in table(ticket)):
        return [], {'ok': False, 'msg': text(lang, 'ticket_bad')}      # a table with no chance left would eat the tickets for nothing
    times = 10 if int(times or 1) == 10 else 1
    st = state(p)
    with p.lock:
        if int(st['tickets'].get(ticket, 0)) < times:
            return [], {'ok': False, 'msg': text(lang, 'no_ticket')}
        st['tickets'][ticket] = int(st['tickets'][ticket]) - times
        p.dirty = True
    msgs, got = [], []
    for _ in range(times):
        r = pick(ticket)
        if r is None:
            continue
        amount = random.randint(int(r.get('min', 1)), max(int(r.get('min', 1)), int(r.get('max', 1))))
        loot = r['loot']
        if loot.startswith('ship_') and owned(p, loot):
            loot, amount = 'currency_uridium', int(D.get('owned_ship_uridium', 25000))      # DD: an owned design -> 25,000 uridium
        if shop is not None:
            msgs += shop.prize(loot, amount, 'event') or []
        entry = {'loot': loot, 'amount': amount, 'ticket': ticket, 'ts': int(time.time())}
        got.append(entry)
    with p.lock:
        st['log'][:0] = list(reversed(got))
        del st['log'][LOG_MAX:]
        p.dirty = True
    return msgs, {'ok': True, 'rewards': got, 'reward': got[-1] if got else None}


# ------------------------------------------------------------ fanshop
def products():
    return (D.get('shop') or {}).get('products') or []


def cost(prod, qty):
    """(cost in coins, pieces) of a purchase or None for an invalid amount."""
    mode, coins = prod.get('mode', 'each'), int(prod.get('coins', 0))
    if mode == 'once':
        return coins, 1
    qty = int(qty or 0)
    if qty < 1:
        return None
    if mode == 'batch':
        per = max(1, int(prod.get('per', 100)))
        if qty % per:
            return None
        return qty // per * coins, qty
    return qty * coins, qty


def buy(p, shop, key, qty=1, lang='en'):
    """A Fanshop purchase -> (client messages, result)."""
    prod = next((x for x in products() if x.get('key') == key), None)
    if prod is None:
        return [], {'ok': False, 'msg': text(lang, 'unknown')}
    c = cost(prod, qty)
    if c is None:
        return [], {'ok': False, 'msg': text(lang, 'qty')}
    coins, pieces = c
    if prod.get('mode') == 'once' and owned(p, prod['loot']):
        return [], {'ok': False, 'msg': text(lang, 'owned')}
    st = state(p)
    with p.lock:
        if int(st['coins']) < coins:
            return [], {'ok': False, 'msg': text(lang, 'not_enough')}
        st['coins'] = int(st['coins']) - coins
        p.dirty = True
    msgs = shop.reward(prod['loot'], pieces) if shop is not None else []
    return msgs or [], {'ok': True, 'msg': text(lang, 'bought'), 'bought': {'loot': prod['loot'], 'amount': pieces, 'coins': coins}}


# ------------------------------------------------------------ the UI
def view(p, lang='en'):
    """Everything the page / window shows: counters, the logbook, the tables and the products (owned once-products marked)."""
    st = state(p)
    return {'tickets': {t: int(st['tickets'].get(t, 0)) for t in tickets()},
            'ticket_info': [{'key': t, 'name': ticket_name(t, lang), 'img': (D['tickets'][t] or {}).get('img', t + '.png'),
                             'rewards': [{'loot': r['loot'], 'chance': float(r.get('chance', 0)), 'min': int(r.get('min', 1)),
                                          'max': int(r.get('max', 1))} for r in table(t)]} for t in tickets()],
            'coins': int(st['coins']), 'coin_img': (D.get('shop') or {}).get('coin_img', 'Spaceball_coin.png'),
            'log': list(st['log'][:LOG_MAX]), 'mult': int(st.get('mult', 1)), 'spins': D.get('spin_counts', [1, 10]),
            'products': [dict({k: v for k, v in x.items() if not k.startswith('_')}, owned=x.get('mode') == 'once' and owned(p, x['loot']))
                         for x in products()],
            'owned_ship_uridium': int(D.get('owned_ship_uridium', 25000))}
