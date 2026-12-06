"""Local channel for the panel's game menus (user request 2026-10-28: after PLAY, Shop, Hangar, Skylab, Auction in the panel).

While the game is open the save file cannot be edited (the server saves every 10 seconds; panel/saves.guard): the panel changes the game from
inside the server. Requests go through the session's on_packet as if the client sent them (price, rules, quest and achievement counters are the same as in game);
the server's replies also go to the real client, and the windows and HUD in the game update instantly.

HTTP, only 127.0.0.1:PORT. The key is random on every start: <log folder>/panel_channel.json {port, anahtar} (the panel reads it, requests carry the
X-Anahtar header). 409 if the server's own player (game.CURRENT) is not connected.
  GET  /shop   credits, uridium, categories and each category's products (shop.shop_list: the list the client sees)
  POST /shop/buy {lootId, category, amount, level}  ShopItemBuyRequest -> {done, error (BaseKey name of ShopItemBuyCommand.errorMessage
                 or the raw text; the panel translates, the client also shows it on its own screen), credits, uridium}
  POST /shop/subscribe {lootId, category}  turn a booster subscription on/off (ShopItemBuyRequest action toggleSubscription)
  GET  /hangar?ship=<id>  ships (favorite, saved config), the two configs of the selected ship (or the active one): ship slots, drones
                 (items, design and appearance slot), P.E.T. (name, level, slots and HEAT, slot-unlock prices); the ship's designs;
                 CPUs (on/off, ammo of the auto-buy); items in the inventory not fitted anywhere: where they can be fitted
                 (ship, drone, pet), upgrade level, sale value; whether at the station
  POST /hangar/move {ship, config, item, direction: equip|unequip, target: ship|drone|pet, drone, set: heat}  HangarShipMoveItemsRequest
  POST /hangar/activate {ship}  HangarShipActivateShipRequest (only at the station, as in game) -> {done, error}
  POST /hangar/design {ship, lootId}  HangarShipChangeShipModelRequest -> {done, error}
  POST /hangar/action {operation, ...}  the other operations of the game's hangar menu (OPS): making a config active, clearing, saving,
                 loading, transferring to another ship, favorite, selling items and drones, P.E.T. name and slot, CPU on/off and auto-buy ammo
Safe zone: in game equipment changes only at the station (with the panel's "Hangar at portals" setting also in the portal's safe zone) and some time
  after combat; the client checks this (BeaconCommand inStation / inPeaceArea), the server handles a fitting request regardless of position.
  Since the panel bypasses the client, the channel applies the same rule with the world's in_station (STATION operations; error 'station').
  GET  /skylab   modules (level, state, energy, production, upgrade cost and remaining time), storage, energy, transport; the accumulated
                 production is processed first (the client's window refresh: SkylabActionRequest, construction empty: no window opens in the client)
  POST /skylab/action {module, operation, mod, amounts: {ore id: count}}  SkylabActionRequest (upgrade, instantUpgrade,
                 instantFinishUpgrade, abortUpgrade, setActive, setInactive, startTransport) -> {done, errors, achievements}
                 (BaseKey names; skylab.last_operation)
  POST /skylab/robot {module, tip: 1|2}  SkylabPurchaseRobotRequest -> {done, errors}
  GET  /auction  lots (highest bid and its owner, the player's bid, whether leading, lowest valid bid, instant buy, auto-bid
                 and alarm rule), remaining times of the periods, history, events; first as in the client's list (the period end is processed)
  POST /auction/bid {type, loot, price}  AuctionBidRequest -> {done, error}
  POST /auction/all {lots: [[type, loot]]}  the lowest valid bid on every lot (those not leading) -> {given, amount, errors}
  POST /auction/instant {type, loot}  AuctionQuickBuyRequest -> {done, error}
  POST /auction/auto {type, loot, maximum}  auto-bid rule (maximum 0: off; auction.auto)
  POST /auction/alarm {type, loot, when_outbid, min}  alarm rule (removed if both are empty)
  GET  /auction/events?last=<no>  events after this number (the panel's notifications)
  GET  /reactors  Dark Dominion's reactors for the plugin's window (reactors.view: reactors, cargo generators, research, orders, logbook)
  POST /reactor/action {op, type, kind, key, slot, line}  order, buy, sell, gem_in, gem_out, upgrade, repair, research, place, collect
                 (reactor_world.action) -> {done, error | message, state}
  GET  /season   the seasons of the Season Pass (season.catalog: running, paused, new, finished); the panel changes the season
                 only while the game is closed (profile_tool.py season). ?days=N: the times counted with the panel's season length
  GET  /gates    the Galaxy Gate auto-complete page: tokens (GGEU), jackpot, the token's shop product, every gate (completions, completed by
                 playing it, rewards) (galaxy_gates.Gates.auto_list)
  POST /gates/complete {gate}  1 token -> the gate's rewards (Gates.auto_complete) -> {done, error, currency, lucky, tokens}
  GET  /clans    the clans with the player or a bot in them (clan_view.summarize): the game's clan window drawn in the panel's style
  POST /clan/action {action, ...}  the clan window's buttons as the client's clan requests (CLAN_ACTIONS: applications, diplomacy, payout,
                 removal, tax, news, description, ranks, leadership, mail, leaving / dissolving, company, clan info) -> {done, message}
  POST /clan/logo {png: base64 PNG | ''}  the leader's clan picture (the plugin shrinks any picture to 256 x 256 first; '' removes it):
                 save/clan_logos/custom_<clan>_<time>.png, k['logo'] = its name -> {done, logo, message}
  GET  /clan/logo?name=custom_<clan>_<time>  that picture -> {png: base64}
  GET  /ddevents  Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop (dd_events.view): tickets, coins, logbook, ticket tables,
                 products (the panel's Event Center page, the plugin's EventWindow.cs)
  POST /ddevents/spin {ticket, times}  1 or 10 tickets -> rewards (dd_events.spin) -> {ok, msg | rewards, state}
  POST /ddevents/buy {item, qty}  a Fanshop product for Spaceball Coins (dd_events.buy) -> {ok, msg, state}
"""
import json, os, re, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import settings as SET
import shop as SHP
import auction as MZ
import pet as PETM
import combat_items as CIT
import skylab as SKY

PORT = 8098
KEY_NAMES = {v: k for k, v in SHP.BASEKEY.items()}      # BaseKey number -> name (message_keys.json)


class Error(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def session(game):
    """The connected client's session; without a client the server's offline session (game.offline_session: the panel's menus work
    without entering the game, user request 2026-11-14)."""
    s = game.CURRENT
    if s is None or s.profile is None or getattr(s, 'shop', None) is None:
        s = game.offline_session()
    return s


def wallet(s):
    pl = s.profile.d['pilot']
    return {'credits': pl.get('credits', 0), 'uridium': pl.get('uridium', 0), 'in_station': in_station(s),
            'company': {1: 'mmo', 2: 'eic', 3: 'vru'}.get(pl.get('factionId'), 'eic')}     # ship icons by company


def shop(game):
    s = session(game)
    with s.packet_lock:
        by_category = {}
        for c in s.shop.lists:
            m = s.shop.shop_list(c)            # ('ShopItemListCommand', alanlar)
            if m and m[1]['itemList']:
                by_category[c] = m[1]['itemList']
        order = [p['category'] for p in next(iter(s.shop.lists.values()), {}).get('promptList', []) if p['category'] in by_category]
        return dict(wallet(s), categories=order + [c for c in by_category if c not in order], items=by_category)


def bot_name_log(game, b):
    """The panel renamed a bot (name_log.py): applied immediately while the game is open (bots, clans, the directory of connected players)."""
    from bot import manager as MGR
    y = MGR.ACTIVE
    return {'done': True, 'changed': y.apply_name_log() if y is not None else 0}


def _bot(b):
    from bot import manager as MGR
    y = MGR.ACTIVE
    if y is None:
        raise Error(409, 'bots are not on')
    bot = next((x for x in y.bots if x.k['no'] == int(b.get('no') or 0)), None)
    roster_row = next((x for x in y.package.get('roster', []) if x['no'] == int(b.get('no') or 0)), None)
    if bot is None or roster_row is None:
        raise Error(404, 'no such bot')
    return y, bot, roster_row


def bot_detail(game, b):
    """The panel's bot window, while the game is open: the live bot's state (bot/edit.view)."""
    from bot import edit as ED
    y, bot, roster_row = _bot(b)
    with y.lock:
        bot.save()                                    # mood from object to dict
        return ED.appearance(bot.k, roster_row, online=bot.online)


def edit_bot(game, b):
    """The panel edited a bot, while the game is open: applied to the live bot immediately (mood object, equipment cache, profile synced).
    The error code is in the reply (the panel reports it in its own language)."""
    from bot import edit as ED, society
    y, bot, roster_row = _bot(b)
    value = b.get('changes') or {}
    with y.lock:
        bot.save()
        try:
            ED.apply(bot.k, roster_row, value, online=bot.online)
        except ED.EditError as e:
            return {'error': e.code, 'area': e.area}
        if 'mood' in value:
            bot.mood.d.update(bot.k['mood'])
        if any(a in value for a in ('ship', 'gear', 'ammunition')):
            bot.loadout_changed()
        society.update(bot)
        return ED.appearance(bot.k, roster_row, online=bot.online)


def handle(s, name, f, hide=()):
    """As if the client sent it (like game.Session.inject) -> the messages sent to the client in the meantime. hide: commands that are kept
    from the client (the clan window's replies: the plugin shows the result itself, the client would open its system window)."""
    outgoing = []
    with s.packet_lock:
        original = s.send

        def capture(msgs, *a, **k):
            msgs = list(msgs)
            outgoing.extend(msgs)
            shown = [m for m in msgs if not (isinstance(m, tuple) and m and m[0] in hide)] if hide else msgs
            if shown:
                return original(shown, *a, **k)
        s.send = capture              # subsystems look up self.send at call time (lambda m: self.send(...)): all of them are caught
        try:
            s.on_packet(name, -1, f, None)
        finally:
            del s.send
    return outgoing


def buy(game, b):
    s = session(game)
    lid = str(b.get('lootId') or '')
    if not lid:
        raise Error(400, 'lootId')
    f = {'lootId': lid, 'category': str(b.get('category') or ''), 'amount': max(1, int(b.get('amount') or 1)),
         'level': max(1, int(b.get('level') or 1)), 'buyCategory': '', 'petName': ''}
    cmd = response(handle(s, 'ShopItemBuyRequest', f), 'ShopItemBuyCommand')
    if cmd is None:
        return dict(wallet(s), done=False, error='shop_item_not_found')
    return dict(wallet(s), done=cmd.get('resultId') == 1, error=error_name(cmd.get('errorMessage')))


def response(outgoing, name):
    return next((m[1] for m in outgoing if isinstance(m, tuple) and m[0] == name), None)


def error_name(e):
    """The reply command's BaseStackCommand -> BaseKey name (type 0) or raw text (type 1)."""
    if not e:
        return None
    return e.get('stringBasekey') if e.get('type') == 1 else KEY_NAMES.get(e.get('enumBaseKey'))


def in_station(s):
    """Where equipment can change in game (world.in_station: station, depending on the setting the portal's safe zone; wait after combat).
    If no map is loaded (login screen, hangar) the client allows it too."""
    w = getattr(s, 'world', None)
    return w is None or w.in_station()


def cpus(s):
    """The on/off CPUs and auto-buy CPUs in the active ship's active config (drones included) (with the ammo that can be chosen)."""
    p, shop = s.profile, s.shop
    equipped = SHP.EX.equipped(p)
    ids = {l: int(i) for i, l in p.d['items'].items() if l in equipped}
    out = []
    for l in dict.fromkeys(equipped):
        if l in CIT.TOGGLES:
            out.append({'lootId': l, 'type': 'ackapa', 'on': CIT.toggled(p, l)})
        cfg = SHP.EX.X.get(l, {}).get('auto_pickup')
        if cfg and cfg['type'] in ('laser', 'rocket') and l in ids:
            pre = ('ammunition_laser_',) if cfg['type'] == 'laser' else ('ammunition_rocket_', 'ammunition_rocketlauncher_')
            out.append({'lootId': l, 'id': ids[l], 'type': 'ammunition', 'threshold': cfg['threshold'], 'count': cfg['count'],
                        'selected': p.d.get('auto_buy_ammo', {}).get(l),
                        'options': sorted(c for c in shop.catalog if c.startswith(pre) and shop.price(c))})
    return out


def hangar(game, q):
    s = session(game)
    p, shop = s.profile, s.shop
    with s.packet_lock:
        sid = str(q.get('ship') or '') if str(q.get('ship') or '') in p.d['ships'] else p.d['active_ship']
        ship = p.ship(sid)
        slots = [y for _p, y in SHP.SLOTS if shop.capacity(y, sid) > 0]
        places = p.item_places()
        configs = {}
        for cid in sorted(ship['configs']):
            cfg = p.config(cid, sid)
            configs[cid] = {y: {'capacity': shop.capacity(y, sid, cid),
                                  'items': [{'id': i, 'lootId': p.d['items'][str(i)]} for i in cfg.get(y, []) if str(i) in p.d['items']]}
                              for y in slots}
        item = lambda i: {'id': i, 'lootId': p.d['items'][str(i)]} if i and str(i) in p.d['items'] else None
        drones, pet = {}, {}
        for cid in sorted(ship['configs']):
            dcfg = p.drone_config(cid, sid)
            drones[cid] = [{'id': x['uid'], 'lootId': x['lootId'], 'capacity': SHP.DRONES.get(x['lootId'], {}).get('slot', 1),
                             'items': [item(i) for i in dcfg.get(str(x['uid']), []) if item(i)],
                             'design': item(p.drone_design_id(x, 'design', cid, sid)), 'appearance': item(p.drone_design_id(x, 'visual', cid, sid))}
                            for x in p.d['drones']]
            if shop.pet.owned:
                pc = shop.pet.config(cid, sid)
                pet[cid] = {y: {'capacity': shop.pet.open_slots(y), 'items': [item(i) for i in pc.get(y, []) if item(i)],
                                'price': shop.pet.slot_price(y) if y in PETM.PET['slot_prices'] else 0} for y in PETM.ALL_SLOTS}

        def targets(l):
            h = (['ship'] if SHP.slot_of(l) in slots else []) + (['drone'] if SHP.drone_ok(l) or l in SHP.DESIGNS else [])
            return h + (['pet'] if shop.pet.owned and PETM.slot_for(l) else [])
        inventory = []
        for i, l in p.d['items'].items():
            place = places.get(int(i))
            # items on another ship are hidden; items in a config of this ship stay listed for the other config (as in game)
            if (place and place[0] != sid) or l.startswith(('drone_', 'ship_')):          # drones and ships are also kept in the item record
                continue
            sale = shop.sale_value(l) if not l.startswith(SHP.QF.PREFIX) else None
            if targets(l) or (sale and not place):
                inventory.append({'id': int(i), 'lootId': l, 'targets': targets(l), 'level': SHP.UPG.item_level(p, int(i)),
                                 'slot': SHP.slot_of(l) or PETM.slot_for(l) or ('design' if l in SHP.DESIGNS else 'other'),
                                 'selling': list(sale) if sale and not place else None, 'configs': sorted(place[1]) if place else []})
        ships = [{'id': k, 'lootId': g['lootId'], 'design': g.get('design'), 'active': k == p.d['active_ship'],
                    'favorite': bool(g.get('favorite')), 'registered': bool(g.get('saved_config'))} for k, g in p.d['ships'].items()]
        # ammo for the panel's sale tab (user request 2026-11-14): the client's ammo item id (shop.item_id, as HangarShipSellItemRequest wants it),
        # the count and the value of one
        ammo = []
        for l in sorted(p.d.get('ammunition') or {}):
            n, val = p.ammo(l), shop.sale_value(l)
            if n > 0 and val:
                ammo.append({'id': shop.item_id(l), 'lootId': l, 'count': int(n), 'selling': list(val)})
        petd = shop.pet.d if shop.pet.owned else None
        return dict(wallet(s), ship=sid, active_config=str(ship['active_config']), ships=ships, slots=slots,
                    configs=configs, drones=drones, pet=pet or None, pet_slots=list(PETM.ALL_SLOTS),
                    pet_info={'name': petd.get('name'), 'level': petd.get('level'), 'rename_price': shop.pet.rename_price(),
                               'heat_unlocked': shop.pet.heat_lv() >= PETM.HEAT['slot_level']} if petd else None,
                    designs=shop.designs(sid), appearance=p.ship_look(sid), inventory=inventory, ammo=ammo, cpus=cpus(s),
                    in_station=in_station(s), portal_hangar=bool(SET.get('portal_hangar')))


def carry(game, b):
    s = session(game)
    sid = str(b.get('ship') or '')
    if sid not in s.profile.d['ships']:
        raise Error(400, 'ship')
    if not in_station(s):
        return {'done': False, 'error': 'station'}
    equip, target = b.get('direction') == 'equip', b.get('target') if b.get('target') in ('ship', 'drone', 'pet') else 'ship'
    f = {'items': [int(b.get('item') or 0)], 'source': 'inventory' if equip else target, 'destination': target if equip else 'inventory',
         'configId': int(b.get('config') or 1), 'hangarId': s.profile.ship(sid)['hangarId'], 'droneId': int(b.get('drone') or 0),
         'slotSet': 'default' if target == 'drone' else 'heat' if b.get('set') == 'heat' else ''}
    cmd = response(handle(s, 'HangarShipMoveItemsRequest', f), 'HangarShipMoveItemsCommand') or {}
    return {'done': cmd.get('result') == 1, 'error': error_name(cmd.get('errorMessage'))}


def active(game, b):
    s = session(game)
    cmd = response(handle(s, 'HangarShipActivateShipRequest', {'shipId': str(b.get('ship') or '')}), 'HangarShipActivateShipCommand') or {}
    return {'done': cmd.get('result') == 1, 'error': None if cmd.get('result') == 1 else error_name(cmd.get('errorMessage'))}


def design(game, b):
    s = session(game)
    if not in_station(s):
        return {'done': False, 'error': 'station'}
    f = {'shipId': str(b.get('ship') or ''), 'lootId': str(b.get('lootId') or '')}
    cmd = response(handle(s, 'HangarShipChangeShipModelRequest', f), 'HangarShipChangeShipModelCommand') or {}
    return {'done': cmd.get('resultId') == 1, 'error': error_name(cmd.get('errorMessage'))}


def result(outgoing, name):
    """Reply command -> {done, error}: resultId or result 1 is success; the error is errorMessage or (loading window) description."""
    cmd = response(outgoing, name) or {}
    ok = (cmd.get('resultId') if 'resultId' in cmd else cmd.get('result')) == 1
    return {'done': ok, 'error': None if ok else error_name(cmd.get('errorMessage') or cmd.get('description')) or 'eqt_error_generic'}


# operation -> (request, fields(b, profile), reply command); those in STATION only at the station in game (equipment changes)
OPS = {
    'clean_up': ('HangarShipClearConfigRequest', lambda b, p: {'wipe': 0, 'configId': int(b.get('config') or 1), 'shipId': str(b.get('ship'))},
                'HangarShipClearConfigCommand'),
    'save': ('HangarShipSaveConfigRequest', lambda b, p: {'shipId': str(b.get('ship'))}, 'HangarShipSaveConfigCommand'),
    'load': ('HangarShipLoadConfigRequest', lambda b, p: {'shipId': str(b.get('ship'))}, 'HangarShipLoadConfigCommand'),
    'import_action': ('HangarShipImportConfigRequest', lambda b, p: {'originShipId': str(b.get('ship')), 'targetShipId': str(b.get('target_ship'))},
              'HangarShipImportConfigCommand'),
    'favorite': ('HangarShipFavouriteRequest', lambda b, p: {'shipId': str(b.get('ship')), 'favourite': bool(b.get('favorite'))},
               'HangarShipFavouriteCommand'),
    # items: item ids (one each) or [id, count] pairs (ammo: how many to sell)
    'sell': ('HangarShipSellItemRequest', lambda b, p: {'itemList': [{'itemId': int(i[0]), 'quantity': max(1, int(i[1]))} if isinstance(i, (list, tuple))
                                                                     else {'itemId': int(i), 'quantity': 1} for i in b.get('items') or []]},
            'HangarShipSellItemCommand'),
    'drone_sell': ('HangarShipSellDroneRequest', lambda b, p: {'droneId': int(b.get('drone') or 0)}, 'HangarShipSellDroneCommand'),
    'pet_name': ('HangarShipRenamePetRequest', lambda b, p: {'name': str(b.get('name') or '')}, 'HangarShipRenamePetCommand'),
    'pet_slot': ('HangarShipUnlockSlotRequest', lambda b, p: {'slotset': str(b.get('slot') or '')}, 'HangarShipUnlockSlotCommand'),
    'cpu_ammo': ('HangarShipAutoBuyCpuAmmoRequest', lambda b, p: {'itemId': int(b.get('item') or 0), 'ammoLootId': str(b.get('ammunition') or '')},
                    'HangarShipAutoBuyCpuAmmoCommand'),
}
STATION = ('clean_up', 'load', 'import_action', 'drone_sell')


def hangar_action(game, b):
    s = session(game)
    operation = b.get('operation')
    if operation == 'config':                   # like the shortcut bar's config button (the old text request S|CFG; anywhere in game, with a wait)
        n = str(int(b.get('config') or 1))
        once = s.profile.ship()['active_config']
        handle(s, 'LegacyModule', {'message': 'S|CFG|%s|%d' % (n, s.profile.user_id)})
        ok = str(s.profile.ship()['active_config']) == n
        return {'done': ok, 'error': None if ok else 'config_change_failed_time' if str(once) != n else None}
    if operation == 'cpu':                      # on/off CPU: like clicking its item in the shortcut bar
        l = str(b.get('lootId') or '')
        if l not in CIT.TOGGLES or getattr(s, 'world', None) is None:
            raise Error(400, 'cpu')
        once = CIT.toggled(s.profile, l)
        handle(s, 'MenuActionRequest', {'menuItemId': l, 'actionType': 0})
        return {'done': CIT.toggled(s.profile, l) != once, 'error': None}
    if operation not in OPS:
        raise Error(400, 'operation')
    if operation in STATION and not in_station(s):
        return {'done': False, 'error': 'station'}
    request, fields, reply_name = OPS[operation]
    return result(handle(s, request, fields(b, s.profile)), reply_name)


def subscriber(game, b):
    s = session(game)
    f = {'lootId': str(b.get('lootId') or ''), 'category': str(b.get('category') or ''), 'amount': 1, 'action': 'toggleSubscription',
         'buyCategory': '', 'level': 1, 'petName': ''}
    cmd = response(handle(s, 'ShopItemBuyRequest', f), 'ShopItemBuyCommand') or {}
    return dict(wallet(s), done=cmd.get('resultId') == 1, error=error_name(cmd.get('errorMessage')))


def skylab(game):
    s = session(game)
    skylab = s.skylab
    handle(s, 'SkylabActionRequest', {'construction': '', 'subaction': ''})       # accumulated production, finished upgrades and transport
    with s.packet_lock:
        now, st = time.time(), skylab.st
        modules = []
        for k in SKY.ORDER:
            m, c = skylab.module(k), skylab.upgrade_cost(k)
            modules.append({'id': k, 'level': m['level'], 'maximum': SKY.MODULES[k]['maximum'], 'state': skylab.state(k),
                             'energy': skylab.energy(k), 'production': skylab.production(k),
                             'cost': dict(c, duration_sec=SET.duration(c['duration_sec'], 'skylab')) if c else None,     # with the panel's wait multiplier
                             'remaining': max(0, int(m['upgrade'] - now)) if m.get('upgrade') else None, 'finish': skylab.finish_price(k, now),
                             'toggleable': k not in SKY.ALWAYS_ON, 'efficiency': skylab.efficiency(k) if k in SKY.COLLECTORS else None,
                             'robot': {'enabled': len(st['robots'].get(k, [])), 'in_storage': len(st['backup'].get(k, [])),
                                       'maximum': SKY.ROBOTS['maximum'], 'price': {t: skylab.robot_price(t) for t in ('1', '2')}}
                             if k in SKY.COLLECTORS else None})
        t = st.get('transport')
        return dict(wallet(s), modules=modules, energy={'used': skylab.consumption(), 'solar': skylab.solar()},
                    storage=[{'id': o, 'name': SKY.ORES[o][0], 'amount': skylab.amount(o), 'capacity': skylab.capacity(o)} for o in SKY.ORE_ORDER],
                    transport={'remaining': max(0, int(t['end_time'] - now)), 'cargo': t['cargo']} if t else None,
                    instant_price=SET.price('service_price', SKY.TRANSPORT['fast_uridium'], 'skylab'),
                    auto_build=bool(SET.get('skylab_auto_build')), auto_keep=int(SET.get('skylab_auto_keep') or 0))


SKYLAB_ACTIONS = ('upgrade', 'instantUpgrade', 'instantFinishUpgrade', 'abortUpgrade', 'setActive', 'setInactive', 'startTransport')


def skylab_action(game, b):
    s = session(game)
    if b.get('operation') not in SKYLAB_ACTIONS:
        raise Error(400, 'operation')
    f = {'construction': str(b.get('module') or ''), 'subaction': b['operation'], 'transportMode': str(b.get('mod') or '')}
    for o, n in (b.get('amounts') or {}).items():
        if o in SKY.ORES:
            f['count' + SKY.ORES[o][0]] = max(0, int(n or 0))
    s.skylab.last_operation = ([], [])
    handle(s, 'SkylabActionRequest', f)
    name = lambda c: error_name(c) if isinstance(c, dict) else KEY_NAMES.get(c, str(c))
    err, ok = s.skylab.last_operation
    return {'done': not err, 'errors': [name(c) for c in err], 'achievements': [name(c) for c in ok]}


def robot(game, b):
    s = session(game)
    if b.get('module') not in SKY.COLLECTORS or str(b.get('tip')) not in ('1', '2'):
        raise Error(400, 'robot')
    s.skylab.last_operation = ([], [])
    handle(s, 'SkylabPurchaseRobotRequest', {'construction': b['module'], 'robotType': int(b['tip'])})
    err = s.skylab.last_operation[0]
    return {'done': not err, 'errors': [KEY_NAMES.get(c, str(c)) for c in err]}


def auction(game):
    s = session(game)
    auc = s.social.auction
    handle(s, 'AuctionListRequest', {})                 # the period end and outbid bids are processed; the client's list is refreshed too
    with s.packet_lock:
        now = time.time()
        lots = []
        for lot in MZ.LOTS.values():
            if auc.owned(lot) and not auc.bid_rec(lot, now):
                continue
            d, key = auc.data(lot, now), '%s|%s' % (lot['type'], lot['loot'])
            lots.append({'type': lot['type'], 'loot': lot['loot'], 'group': lot['group'], 'count': lot['count'], 'instant': bool(lot['instant'] and lot['price']),
                           'price': auc.unit_price(lot), 'highest': d['highestBid'], 'highest_name': d['highestBidderName'], 'mine': d['myBid'],
                           'leading': auc.top(lot, now)[1], 'next': auc.next_bid(lot, now), 'auto': auc.d['auto'].get(key),
                           'alarm': auc.d['alarms'].get(key)})
        return dict(wallet(s), lots=lots, remaining={k: MZ.period_end(k, now) - int(now) for k in MZ.SPAN}, increase=MZ.D['increase'],
                    min_value=MZ.D['min_bid'], history=auc.history(now)[:30], events=auc.d['events'][:30], rival=MZ.rival_level(),
                    uid=s.profile.user_id)


def auction_bid(s, kind, loot, price):
    cmd = response(handle(s, 'AuctionBidRequest', {'type': kind, 'lootId': loot, 'price': int(price)}), 'AuctionBidCommand') or {}
    return {'done': bool(cmd.get('success')), 'error': None if cmd.get('success') else error_name(cmd.get('stack'))}


def bid(game, b):
    return dict(auction_bid(session(game), str(b.get('type')), str(b.get('loot')), int(b.get('price') or 0)))


def all_(game, b):
    """Join all: the lowest valid bid on every lot not leading (as long as credits last)."""
    s = session(game)
    auc, given, amount, errors = s.social.auction, 0, 0, {}
    for kind, loot in b.get('lots') or []:
        lot = MZ.LOTS.get((str(kind), str(loot)))
        now = time.time()
        if not lot or auc.top(lot, now)[1]:
            continue
        price = auc.next_bid(lot, now)
        r = auction_bid(s, lot['type'], lot['loot'], price)
        if r['done']:
            given, amount = given + 1, amount + price
        else:
            errors[r['error']] = errors.get(r['error'], 0) + 1
    return dict(wallet(s), given=given, amount=amount, errors=errors)


def instant(game, b):
    s = session(game)
    cmd = response(handle(s, 'AuctionQuickBuyRequest', {'type': str(b.get('type')), 'lootId': str(b.get('loot'))}), 'AuctionQuickBuyCommand') or {}
    return {'done': bool(cmd.get('success')), 'error': None if cmd.get('success') else error_name(cmd.get('stack'))}


def rule(game, b, area):
    """Auto-bid or alarm rule (in the profile; auction.auto applies it on the tick)."""
    s = session(game)
    lot = MZ.LOTS.get((str(b.get('type')), str(b.get('loot'))))
    if not lot:
        raise Error(400, 'lot')
    key, auc = '%s|%s' % (lot['type'], lot['loot']), s.social.auction
    if area == 'auto':
        maximum = max(0, int(b.get('maximum') or 0))
        new_ = {'maximum': maximum} if maximum >= MZ.D['min_bid'] else None
    else:
        new_ = {'when_outbid': bool(b.get('when_outbid')), 'min': max(0, min(10080, int(b.get('min') or 0)))}
        new_ = new_ if new_['when_outbid'] or new_['min'] else None
    with s.profile.lock:
        if new_:
            auc.d[area][key] = new_
        else:
            auc.d[area].pop(key, None)
        s.profile.dirty = True
    return {'done': True}


def events(game, q):
    s = session(game)
    last = int(q.get('last') or 0)
    return {'events': [o for o in s.social.auction.d['events'] if o['no'] > last]}


def gates(game):
    """The panel's Galaxy Gates page (user request 2026-11-22): the auto-complete tokens (GGEU), the euro jackpot, every gate with its
    completions and rewards; the token's shop product (the world's price) so the page can sell it."""
    s = session(game)
    with s.packet_lock:
        d = s.gates.auto_list()
        loot = d['token']
        s.shop.add_world_products()                   # a product the world added since the last list
        it = s.shop.catalog.get(loot)
        price = s.shop.world_price(loot) if it else None
        d['product'] = {'lootId': loot, 'category': it.get('category') if it else None, 'price': price[1] if price else None,
                        'currency': price[0] if price else None} if it else None
        d['jackpot'] = round(float(s.profile.d['pilot'].get('jackpot', 0) or 0), 2)
        # the gates the client's builder window does not have (Hermes, 2026-11-27): built on this page
        d['builders'] = [s.gates.builder_state(k) for k in s.gates.builder_gates()]
        return dict(wallet(s), **d)


def gate_build(game, b):
    """POST /gates/build {gate, op: spin | prepare | life, amount, multiplier}: the panel's builder of a gate the client's window does not
    have (Hermes); the money, ammo and cargo updates also go to the client."""
    s = session(game)
    key = str(b.get('gate') or '').strip().lower()
    with s.packet_lock:
        msgs, r = s.gates.builder_action(key, str(b.get('op') or ''), b.get('amount') or 1, bool(b.get('multiplier')))
        if msgs:
            s.send(msgs)
        return dict(wallet(s), **r)


def gate_complete(game, b):
    """Complete gate: 1 token -> the gate's rewards; the messages also go to the client (counters, log lines, the big notification).
    The gate: its key (the panel), or the uid / name the client's Galaxy Gates window shows (the plugin's Complete now button, GateTokens.cs)."""
    import galaxy_gates as GALAXY
    s = session(game)
    key = str(b.get('gate') or '').strip().lower()
    if key not in GALAXY.GATES:
        try:
            key = GALAXY.BY_ID.get(int(b.get('id') or 0), key)
        except (TypeError, ValueError):
            pass
    if key not in GALAXY.GATES:
        name = str(b.get('name') or '').strip().lower().replace(' gate', '')
        key = next((k for k, g in GALAXY.GATES.items() if name and (name == k or name == g['name'].lower().replace(' gate', ''))), key)
    with s.packet_lock:
        msgs, r = s.gates.auto_complete(key)
        if msgs:
            s.send(msgs)
        return dict(wallet(s), **r)


def ddevents_get(game):
    """Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop (dd_events.py): the panel's Event Center page and the plugin's EventWindow.cs."""
    import dd_events as DDE
    s = session(game)
    with s.packet_lock:
        return dict(wallet(s), lang=DDE.lang_of(getattr(s, 'shop', None)), **DDE.view(s.profile, DDE.lang_of(getattr(s, 'shop', None))))


def ddevents_spin(game, b):
    """Spin x1 / x10 {ticket, times}: the rewards go to the game at once (messages to the client) -> the new state + the rewards."""
    import dd_events as DDE
    s = session(game)
    with s.packet_lock:
        lg = DDE.lang_of(getattr(s, 'shop', None))
        try:
            times = int(b.get('times') or 1)
        except (TypeError, ValueError):
            times = 1
        msgs, r = DDE.spin(s.profile, getattr(s, 'shop', None), str(b.get('ticket') or ''), times, lg)
        if msgs:
            s.send(msgs)
        return dict(wallet(s), lang=lg, **dict(DDE.view(s.profile, lg), **r))


def ddevents_buy(game, b):
    """A Fanshop purchase {item, qty} -> the new state + the message."""
    import dd_events as DDE
    s = session(game)
    with s.packet_lock:
        lg = DDE.lang_of(getattr(s, 'shop', None))
        try:
            qty = int(b.get('qty') or 1)
        except (TypeError, ValueError):
            qty = 0
        msgs, r = DDE.buy(s.profile, getattr(s, 'shop', None), str(b.get('item') or ''), qty, lg)
        if msgs:
            s.send(msgs)
        return dict(wallet(s), lang=lg, **dict(DDE.view(s.profile, lg), **r))


def reactors_get(game):
    """The plugin's reactor window (ReactorWindow.cs; Dark Dominion's reactors, reactors.py): reactors, cargo generators, research, orders,
    logbook, the pilot's map. Due orders and research end here too (their message goes to the client)."""
    import reactors as RE, reactor_world as RW
    s = session(game)
    with s.packet_lock:
        lg = RE.lang_of(getattr(s, 'shop', None))
        done = RE.deliver(s.profile)
        if done and s is game.CURRENT:
            s.send([RW.screen(t) for t in RE.done_texts(done, lg)])
        return dict(wallet(s), **RE.view(s.profile, lg, here=RW.here(s)))


def reactor_action(game, b):
    """POST /reactor/action {op: order | buy | sell | gem_in | gem_out | upgrade | repair | research | place | collect, type, kind, key, slot,
    line} -> {done, error | message, state (as GET /reactors)}; the messages (screen text, cargo, money) also go to the client."""
    import reactors as RE, reactor_world as RW
    s = session(game)
    with s.packet_lock:
        msgs, r = RW.action(s, b)
        if msgs and s is game.CURRENT:
            s.send(msgs)
        lg = RE.lang_of(getattr(s, 'shop', None))
        return dict(r, state=dict(wallet(s), **RE.view(s.profile, lg, here=RW.here(s))))


def clans(game):
    """The game's own clan window in the panel's style (user request 2026-11-23; the plugin's ClanWindow.cs): the clans with the player or a
    bot in them, as clan_view.summarize (the live main records clan.CLANS, the bots of the running pack, the player's profile)."""
    import copy
    import clan as KL
    import clan_view as CV
    s = session(game)
    with KL.LOCK:
        every = copy.deepcopy(KL.CLANS)
    names = set()
    try:
        from bot import manager as MGR
        y = MGR.ACTIVE
        if y is not None:
            names = {str(x.get('name', '')).lower() for x in (y.package.get('roster') or [])}
    except Exception:
        pass
    with s.profile.lock:
        prof = {'pilot': dict(s.profile.d.get('pilot') or {}), 'cbs': copy.deepcopy(s.profile.d.get('cbs') or {}),
                'position': dict(s.profile.d.get('position') or {})}
    return {'clans': CV.summarize(every, names, prof, KL.max_members()), 'lang': None}


# the clan window's actions (the plugin's ClanWindow.cs): the client's own clan requests, sent as if the client sent them (rights, limits,
# news and the other clans' copies as in game); action -> (request, its fields from the body, the reply command)
CLAN_ACTIONS = {
    'accept': ('ApplyAcceptRequest', lambda b: {'applyId': int(b.get('id') or 0)}, 'ApplyAcceptCommand'),
    'decline': ('ApplyDeclineRequest', lambda b: {'applyId': int(b.get('id') or 0)}, 'ApplyDeclineCommand'),
    'diplo_allow': ('ClanEditDiploOfferRequest', lambda b: {'diploId': int(b.get('id') or 0), 'status': 'allow'}, 'ClanEditDiploOfferCommand'),
    'diplo_deny': ('ClanEditDiploOfferRequest', lambda b: {'diploId': int(b.get('id') or 0), 'status': 'deny'}, 'ClanEditDiploOfferCommand'),
    'diplo_new': ('ClanNewDiplomacyRequest', lambda b: {'diploClanID': int(b.get('clan') or 0), 'diploForm': int(b.get('form') or 0),
                                                        'desc': str(b.get('text') or '')[:500]}, 'ClanNewDiplomacyCommand'),
    'diplo_end': ('ClanDeleteDiploRequest', lambda b: {'diploId': int(b.get('id') or 0)}, 'ClanDeleteDiploCommand'),
    'diplo_cancel': ('ClanDeleteOpenDiploRequest', lambda b: {'diploId': int(b.get('id') or 0)}, 'ClanDeleteOpenDiploCommand'),
    'payout': ('PayoutClanRequest', lambda b: {'amount': int(b.get('amount') or 0), 'payoutUserId': int(b.get('uid') or 0),
                                               'reason': str(b.get('text') or '')[:100]}, 'PayoutClanCommand'),
    'kick': ('DeleteClanMemberRequest', lambda b: {'removeUserID': int(b.get('uid') or 0)}, 'DeleteClanMemberCommand'),
    'tax': ('ChangeClanTaxRequest', lambda b: {'tax': int(b.get('amount') or 0)}, 'ChangeClanTaxCommand'),
    'news': ('ClanAddNewsRequest', lambda b: {'newsMessage': str(b.get('text') or '')[:500]}, 'ClanAddNewsCommand'),
    'description': ('ChangeClanDescriptionRequest', lambda b: {'desc': str(b.get('text') or '')[:2000]}, 'ChangeClanDescriptionCommand'),
    # the rest of the client's old window (user request 2026-11-23: ranks, leadership, mail, leaving, company, clan info)
    'rank_new': ('ClanNewRankRequest', lambda b: {'newRank': str(b.get('text') or '').strip()[:30]}, 'ClanNewRankCommand'),
    'rank_delete': ('ClanDeleteRankRequest', lambda b: {'deleteRankId': int(b.get('id') or 0)}, 'ClanDeleteRankCommand'),
    'rank_edit': ('EditClanRanksRequest', lambda b: {'ranks': [{'rankId': int(b.get('id') or 0), 'rankName': str(b.get('text') or '').strip()[:30],
                                                                'rights': [str(x) for x in b.get('rights') or []]}]}, 'EditClanRanksCommand'),
    'member_rank': ('EditClanMemberRequest', lambda b: {'rankId': int(b.get('id') or 0), 'memberId': int(b.get('uid') or 0)}, 'EditClanMemberCommand'),
    'leader': ('ChangeClanLeaderRequest', lambda b: {'newLeaderId': int(b.get('uid') or 0)}, 'ChangeClanLeaderCommand'),
    'mail': ('ClanSendMessageRequest', lambda b: {'subject': str(b.get('subject') or '')[:50], 'msgText': str(b.get('text') or '')[:5000],
                                                  'toUserId': int(b.get('uid') or 0)}, 'ClanSendMessageCommand'),
    'mail_all': ('ClanSendAllMessageRequest', lambda b: {'subject': str(b.get('subject') or '')[:50], 'msgText': str(b.get('text') or '')[:5000]},
                 'ClanSendAllMessageCommand'),
    'mail_delete': ('ClanDeleteMessageRequest', lambda b: {'messageId': int(b.get('id') or 0)}, 'ClanDeleteMessageCommand'),
    'mail_delete_all': ('ClanDeleteAllMessageRequest', lambda b: {}, 'ClanDeleteAllMessageCommand'),
    'leave': ('LeaveClanRequest', lambda b: {}, 'LeaveClanCommand'),
    'dissolve': ('DeleteClanRequest', lambda b: {}, 'DeleteClanCommand'),
    'company': ('ChangeClanFirmaRequest', lambda b: {'firma': int(b.get('firma') or 0)}, 'ChangeClanFirmaCommand'),
    'info': ('EditClanInfoRequest', lambda b: {'clanName': str(b.get('name') or '').strip(), 'clanTag': str(b.get('tag') or '').strip(),
                                               'clanTS': str(b.get('ts') or '')[:100], 'recruitingStatus': int(b.get('recruit_status') or 0),
                                               'recuritingInfo': int(b.get('recruit_info') or 0), 'newFraction': int(b.get('company') or 0),
                                               'clanHp': 0}, 'EditClanInfoCommand'),
}


ARG_NAMES = {v: k for k, v in SHP.ARG_KEYS.items()}       # ArgKey number -> its placeholder ("_X_" is %X% in the text)


def stack_text(e):
    """A reply's BaseStackCommand -> {key: the client's localization key (type 0) | None, text: the raw text (type 1, "XXX..."), args: [[placeholder,
    value]]}: the plugin localizes the key (LocalizationManager.GetTextById) and fills the placeholders from the last one (":res:<key>" values
    are localized too), like the client's ShowCallBackText.ReturnTipString."""
    if not isinstance(e, dict):
        return {'key': None, 'text': str(e) if e else None, 'args': []}
    args = []
    for a in e.get('argsList') or []:
        n = ARG_NAMES.get(a.get('key'), '')
        args.append(['%' + n.strip('_') + '%' if len(n) > 2 and n.startswith('_') and n.endswith('_') else n,
                     '' if a.get('value') is None else str(a.get('value'))])
    if e.get('type') == 1:
        return {'key': None, 'text': e.get('stringBasekey') or '', 'args': args}
    return {'key': KEY_NAMES.get(e.get('enumBaseKey')), 'text': None, 'args': args}


def clan_uridium(s, action, b):
    """The clan's uridium (clan.set_tax_uri / payout_uri: the client has no request for it) -> {done, message}; the money update of a payout
    to oneself goes to the client."""
    c = getattr(getattr(s, 'social', None), 'clan', None)
    if c is None or not c.k:
        return {'done': False, 'message': {'key': 'err_clan_no_access', 'text': None, 'args': []}}
    msgs = []
    with s.packet_lock:
        if action == 'tax_uri':
            ok, key, args = c.set_tax_uri(int(b.get('amount') or 0))
        else:
            ok, key, args, msgs = c.payout_uri(int(b.get('amount') or 0), int(b.get('uid') or 0))
        if msgs:
            s.send(msgs, 'clan uridium payout')
    return {'done': ok, 'message': {'key': key, 'text': None, 'args': [[ph, v] for ph, v in args.items()]}}


def clan_action(game, b):
    """POST /clan/action {action, id | uid | clan + form | amount | text} -> {done, message: stack_text of the reply's error/success text}."""
    if str(b.get('action') or '') in ('tax_uri', 'payout_uri'):
        return clan_uridium(session(game), str(b['action']), b)
    act = CLAN_ACTIONS.get(str(b.get('action') or ''))
    if act is None:
        raise Error(400, 'action')
    name, fields, reply = act
    s = session(game)
    # the reply itself stays here (the client showed it in its system window: user report 2026-11-23, "remove that window"); the rest
    # (money, tag, the clan's new state) goes on. The company switch's reply refreshes the client's own company: it goes on too.
    cmd = response(handle(s, name, fields(b), hide=() if b.get('action') == 'company' else (reply,)), reply)
    if cmd is None:
        return {'done': False, 'message': {'key': 'err_clan_no_access', 'text': None, 'args': []}}
    e = cmd.get('errorMsg') or cmd.get('stack') or cmd.get('baseStackCommand')
    return {'done': bool(cmd.get('success')), 'message': stack_text(e)}


# the clan's picture (user request 2026-11-23: "a button to change the clan portrait; any picture size, 4K too, shrunk by itself"): the
# client's own upload is not supported by the server (ClanInfoCommand.clanIcon is empty), so the plugin's clan window picks a file, shrinks it
# to a 256 x 256 PNG and sends it here; the picture is a file in save/clan_logos, the clan record keeps its name (k['logo'], beside the bot
# clans' clan_001..clan_060 pictures of the panel). A new name on every change: no window shows an old picture from its cache.
LOGO_NAME = re.compile(r'^custom_\d+_\d+$')
LOGO_MAX = 2 * 1024 * 1024
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def logo_folder():
    import paths as PTH
    return os.path.join(PTH.SAVE, 'clan_logos')


def clan_logo_set(game, b):
    """POST /clan/logo {png: base64 PNG | ''}: the leader's clan picture (an empty png removes it) -> {done, logo, message}."""
    import base64, glob
    import clan as KL
    s = session(game)
    c = getattr(getattr(s, 'social', None), 'clan', None)
    k = c.k if c is not None else None
    if not k or k.get('leader') != c.me:
        return {'done': False, 'logo': None, 'message': {'key': 'err_clan_no_access', 'text': None, 'args': []}}
    data = b''
    if b.get('png'):
        try:
            data = base64.b64decode(str(b['png']), validate=True)
        except ValueError:
            raise Error(400, 'png')
        if not data.startswith(PNG_SIGNATURE) or len(data) > LOGO_MAX:
            raise Error(400, 'png')
    folder = logo_folder()
    os.makedirs(folder, exist_ok=True)
    cid = int(k['id'])
    name = 'custom_%d_%d' % (cid, int(time.time())) if data else None
    if name:
        path = os.path.join(folder, name + '.png')
        with open(path + '.tmp', 'wb') as fh:
            fh.write(data)
        os.replace(path + '.tmp', path)
    for old in glob.glob(os.path.join(folder, 'custom_%d_*.png' % cid)):        # the clan's earlier pictures
        if name is None or os.path.basename(old) != name + '.png':
            try:
                os.remove(old)
            except OSError:
                pass
    with s.packet_lock:
        with KL.LOCK:
            k['logo'] = name
        c.changed(k)                                     # the copies (the player's profile too) and the other members' open windows
    return {'done': True, 'logo': name, 'message': {'key': 'oo_clan_logo_set' if name else 'oo_clan_logo_removed', 'text': None, 'args': []}}


def clan_logo_get(q):
    """GET /clan/logo?name=custom_<clan>_<time> -> {png: base64} (404 if there is no such picture)."""
    import base64
    name = str(q.get('name') or '')
    if not LOGO_NAME.match(name):
        raise Error(400, 'name')
    try:
        with open(os.path.join(logo_folder(), name + '.png'), 'rb') as fh:
            return {'png': base64.b64encode(fh.read()).decode('ascii')}
    except OSError:
        raise Error(404, 'logo')


def season_list(game, q=None):
    """q['days']: the panel's season length (just changed in the season window, user request 2026-11-24: the game reads the settings file at
    most once a second); otherwise the game's own."""
    import season as SZN
    s = session(game)
    s.season.ensure()
    days = str((q or {}).get('days') or '')
    return SZN.catalog(s.season.st, length=max(1, int(days)) * 86400 if days.isascii() and days.isdigit() and len(days) < 7 else None)


def start(game, folder, log=print):
    key = secrets.token_hex(16)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _reply(self, code, d):
            data = json.dumps(d, ensure_ascii=False).encode('utf8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self, fn):
            if not secrets.compare_digest(self.headers.get('X-Anahtar') or '', key):
                return self._reply(403, {'error': 'key'})
            try:
                return self._reply(200, fn())
            except Error as e:
                return self._reply(e.code, {'error': str(e)})
            except Exception as e:
                log('panel channel: error in %s: %r' % (self.path, e))
                return self._reply(500, {'error': repr(e)})

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == '/shop':
                return self._handle(lambda: shop(game))
            if u.path == '/hangar':
                return self._handle(lambda: hangar(game, q))
            if u.path == '/skylab':
                return self._handle(lambda: skylab(game))
            if u.path == '/auction':
                return self._handle(lambda: auction(game))
            if u.path == '/auction/events':
                return self._handle(lambda: events(game, q))
            if u.path == '/season':
                return self._handle(lambda: season_list(game, q))
            if u.path == '/gates':
                return self._handle(lambda: gates(game))
            if u.path == '/clans':
                return self._handle(lambda: clans(game))
            if u.path == '/reactors':
                return self._handle(lambda: reactors_get(game))
            if u.path == '/ddevents':
                return self._handle(lambda: ddevents_get(game))
            if u.path == '/clan/logo':
                return self._handle(lambda: clan_logo_get(q))
            self._reply(404, {'error': 'none'})

        def do_POST(self):
            if not secrets.compare_digest(self.headers.get('X-Anahtar') or '', key):
                return self._reply(403, {'error': 'key'})           # before the body: an unauthenticated request reads nothing
            try:
                n = int(self.headers.get('Content-Length') or 0)
                b = json.loads(self.rfile.read(n).decode('utf8') or '{}') if n > 0 else {}
            except ValueError:
                return self._reply(400, {'error': 'json'})
            paths = {'/shop/buy': buy, '/shop/subscribe': subscriber, '/hangar/move': carry, '/hangar/activate': active, '/hangar/design': design,
                      '/hangar/action': hangar_action,
                      '/skylab/action': skylab_action, '/skylab/robot': robot, '/auction/bid': bid, '/auction/all': all_,
                      '/auction/instant': instant, '/auction/auto': lambda g, b: rule(g, b, 'auto'),
                      '/auction/alarm': lambda g, b: rule(g, b, 'alarms'), '/bot/name_log': bot_name_log,
                      '/bot/detail': bot_detail, '/bot/edit': edit_bot, '/gates/complete': gate_complete, '/gates/build': gate_build,
                      '/clan/action': clan_action,
                      '/clan/logo': clan_logo_set, '/reactor/action': reactor_action, '/ddevents/spin': ddevents_spin, '/ddevents/buy': ddevents_buy}
            if self.path in paths and isinstance(b, dict):
                return self._handle(lambda: paths[self.path](game, b))
            self._reply(404, {'error': 'none'})

    try:
        srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as e:
        log('panel channel could not open (%d): %r' % (PORT, e))
        return None
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    path = os.path.join(folder, 'panel_channel.json')
    with open(path + '.tmp', 'w', encoding='utf8') as fh:
        json.dump({'port': srv.server_address[1], 'key': key, 'pid': os.getpid()}, fh)
    os.replace(path + '.tmp', path)
    return srv
