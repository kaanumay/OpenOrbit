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
  GET  /assembly  item upgrades (the Upgrade tab of the game's Assembly): everything that can be upgraded with its level, highest level and, if an
                 upgrade is running or waiting to be collected, its target level and remaining time. Not tied to a place: works anywhere on the map
  POST /assembly/quote {items: [[class, id]], level}  -> {count, need, missing, seconds}: what upgrading them all to that level takes
  POST /assembly/upgrade {items, level}  -> {done, count, error}; all or none (assembly.upgrade_many)
  POST /assembly/collect {items}  AssemblyCollectAllRequest -> {done, count}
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
  GET  /quests   the quest window's list (the quests the client sees): state, missing requirements, objectives with their progress, rewards; free
                 quest slots; whether at a quest giver
  POST /quests/accept {quest}  QuestAcceptRequest (only at a quest giver, as in game) -> {done, error}
  POST /quests/cancel {quest}  QuestCancelRequest -> {done, error}
  GET  /season   the seasons of the Season Pass (season.catalog: running, paused, new, finished); the panel changes the season
                 only while the game is closed (profile_tool.py season)
"""
import json, os, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import settings as SET
import shop as SHP
import auction as MZ
import pet as PETM
import combat_items as CIT
import skylab as SKY
import inventory as INV
import upgrades as UPG
import game_data as GD
import map_links as ML
import quest as QU
import quest_tracker as GT

PORT = 8098
KEY_NAMES = {v: k for k, v in SHP.BASEKEY.items()}      # BaseKey number -> name (message_keys.json)


class Error(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def session(game):
    s = game.CURRENT
    if s is None or s.profile is None or getattr(s, 'shop', None) is None:
        raise Error(409, 'game not connected')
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


def handle(s, name, f):
    """As if the client sent it (like game.Session.inject) -> the messages sent to the client in the meantime."""
    outgoing = []
    with s.packet_lock:
        original = s.send

        def capture(msgs, *a, **k):
            outgoing.extend(msgs)
            return original(msgs, *a, **k)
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
            drones[cid] = [{'id': x['uid'], 'lootId': x['lootId'], 'level': x['level'], 'damage': shop.drone_damage(x),
                             'capacity': SHP.DRONES.get(x['lootId'], {}).get('slot', 1),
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
            if (place and place[0] != sid) or l.startswith('ship_') or (l.startswith('drone_') and l not in SHP.DESIGNS):
                # drones and ships are also kept in the item record; drone designs stay (they are fitted via /hangar/move)
                continue
            sale = shop.sale_value(l) if not l.startswith(SHP.QF.PREFIX) else None
            if targets(l) or (sale and not place):
                inventory.append({'id': int(i), 'lootId': l, 'targets': targets(l), 'level': SHP.UPG.item_level(p, int(i)),
                                 'slot': SHP.slot_of(l) or PETM.slot_for(l) or ('design' if l in SHP.DESIGNS else 'other'),
                                 'selling': list(sale) if sale and not place else None, 'configs': sorted(place[1]) if place else []})
        ships = [{'id': k, 'lootId': g['lootId'], 'design': g.get('design'), 'active': k == p.d['active_ship'],
                    'favorite': bool(g.get('favorite')), 'registered': bool(g.get('saved_config'))} for k, g in p.d['ships'].items()]
        petd = shop.pet.d if shop.pet.owned else None
        return dict(wallet(s), ship=sid, active_config=str(ship['active_config']), ships=ships, slots=slots,
                    configs=configs, drones=drones, pet=pet or None, pet_slots=list(PETM.ALL_SLOTS),
                    pet_info={'name': petd.get('name'), 'level': petd.get('level'), 'rename_price': shop.pet.rename_price(),
                               'heat_unlocked': shop.pet.heat_lv() >= PETM.HEAT['slot_level']} if petd else None,
                    designs=shop.designs(sid), appearance=p.ship_look(sid), inventory=inventory, cpus=cpus(s),
                    in_station=in_station(s), portal_hangar=bool(SET.get('portal_hangar')),
                    drone_repair={'price': CIT.drone_repair_price()} if SET.get('drone_damage') else None)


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
    'sell': ('HangarShipSellItemRequest', lambda b, p: {'itemList': [{'itemId': int(i), 'quantity': 1} for i in b.get('items') or []]},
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
    if operation == 'drone_repair':             # one drone or, without 'drone', all; anywhere. Not as a client request: see shop.repair_drone
        with s.packet_lock:
            one = b.get('drone')
            error, msgs = s.shop.repair_drones([x for x in s.profile.d['drones'] if one is None or x['uid'] == int(one)])
            s.send(msgs)
        return {'done': not error, 'error': error}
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


def assembly(game):
    s = session(game)
    with s.packet_lock:
        up, now = s.assembly.up, time.time()
        up.m = s.shop                                    # station modules are looked up through the shop
        fitted, items = s.profile.equipped_ids(), []
        for key, tid, (kind, loot, ref) in up.targets():
            b = up.st.get('%s|%d' % (key, tid))
            items.append({'key': key, 'id': tid, 'lootId': loot, 'kind': kind, 'slot': SHP.slot_of(loot) or 'other' if kind == 'item' else kind,
                          'level': up.level_of(kind, ref), 'max_level': len(UPG.UP[key]['levels']), 'equipped': kind == 'item' and tid in fitted,
                          'target': b['level'] if b else None, 'remaining': max(0, b['end_time'] - now) if b else None})
        return dict(wallet(s), items=items)


def assembly_items(b):
    try:
        return [(str(k), int(i)) for k, i in b.get('items') or []], int(b.get('level') or 0)
    except (TypeError, ValueError):
        raise Error(400, 'items')


def assembly_quote(game, b):
    s = session(game)
    items, level = assembly_items(b)
    with s.packet_lock:
        s.assembly.up.m = s.shop
        plan = s.assembly.up.plan(items, level)
        return {'count': len(plan['rows']), 'need': plan['need'], 'missing': INV.missing(s.profile, plan['need']), 'seconds': plan['seconds']}


def assembly_upgrade(game, b):
    s = session(game)
    items, level = assembly_items(b)
    with s.packet_lock:
        error, count, msgs = s.assembly.upgrade_many(items, level)
        if msgs:
            s.send(msgs, 'Assembly: %d upgrades (panel)' % count)
    return {'done': error is None, 'count': count, 'error': error}


def assembly_collect(game, b):
    s = session(game)
    items, _level = assembly_items(b)
    st = s.assembly.up.st
    waiting = {'%s|%d' % x for x in items} & set(st)
    handle(s, 'AssemblyCollectAllRequest', {'allRequests': [{'lootId': k, 'targetId': i} for k, i in items if k in UPG.UP]})
    count = len(waiting - set(st))
    return {'done': count > 0, 'count': count}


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
                    instant_price=SET.price('service_price', SKY.TRANSPORT['fast_uridium'], 'skylab'))


SKYLAB_ACTIONS = ('upgrade', 'instantUpgrade', 'instantFinishUpgrade', 'abortUpgrade', 'setActive', 'setInactive', 'startTransport', 'instantMax')


def skylab_instant_max(s, module):
    """Quick upgrade (fork): instant upgrades, one level after the other, up to the module's highest level (module 'ALL': every module; the
    base and solar modules first, as the others need their level and energy), each through the game's own SkylabActionRequest and prices. A running
    upgrade is finished first. Stops at the first refusal (uridium, energy, base module level ...)."""
    sky = s.skylab
    first = ['BASE_MODULE', 'SOLAR_MODULE', 'XENO_MODULE', 'STORAGE_MODULE']
    keys = [k for k in first if k in SKY.ORDER] + [k for k in SKY.ORDER if k not in first] if module == 'ALL' else [module]
    if any(k not in SKY.MODULES for k in keys):
        raise Error(400, 'module')
    levels, errors = 0, {}
    for _pass in range(len(keys) * 25):
        progress = False
        for k in keys:
            if k in errors and module != 'ALL':
                continue
            sub = 'instantFinishUpgrade' if sky.module(k).get('upgrade') else 'instantUpgrade'
            if sub == 'instantUpgrade' and sky.level(k) >= SKY.MODULES[k]['maximum']:
                continue
            sky.last_operation = ([], [])
            handle(s, 'SkylabActionRequest', {'construction': k, 'subaction': sub, 'transportMode': ''})
            err = sky.last_operation[0]
            if err:
                errors[k] = err[0]
                continue
            errors.pop(k, None)
            levels += sub == 'instantUpgrade'
            progress = True
        if not progress:
            break
    name = lambda c: error_name(c) if isinstance(c, dict) else KEY_NAMES.get(c, str(c))
    left = [k for k in keys if sky.level(k) < SKY.MODULES[k]['maximum'] and SKY.MODULES[k]['group']]
    first = next((errors[k] for k in keys if k in errors and k in left), None)       # why it stopped: the first module still short of its top
    return {'done': levels > 0 or not left, 'levels': levels, 'left': left, 'errors': [name(first)] if first is not None else [], 'achievements': []}


def skylab_action(game, b):
    s = session(game)
    if b.get('operation') == 'instantMax':
        return skylab_instant_max(s, str(b.get('module') or ''))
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


QUEST_STATE = {QU.NOT_ACCEPTABLE: 'locked', QU.NOT_STARTED: 'available', QU.RUNNING: 'active', QU.COMPLETED: 'done'}
ORE_ITEM = {v: k for k, v in GT.OLD_ORE.items()}        # the client's old ore id -> lootId


def quest_name(qid):
    """The title given in the World Editor, else the game's (a 'title_...' value is not a text but the achievement title the quest grants)."""
    q = QU.QUESTS[qid]
    title = q.get('title') or ''
    return title if title and not title.startswith('title_') else q['name']


def quest_aliens():
    """npc id -> (name, its image in the client's atlas or None); an alien's variants share the id: the first one is the plain alien."""
    out = {}
    for tip, a in GD.load('npc.json')['types'].items():
        if a.get('npc_id') is not None:
            model = str(a.get('model') or tip)
            out.setdefault(str(a['npc_id']), (a['name'].strip(' -=[]{}:.\\/'), 'npc_%s_icon' % model if model.isdigit() else None))
    return out


def quest_goal(book, c, flags, values, aliens, elapsed):
    """An objective for the panel: what (names: aliens, gates ...; items: lootIds; maps; icon: the alien's image) and how far. mandatory False: a restriction or a display."""
    t, m = c['type'], [str(x) for x in c['matches']]
    on_map = next((s['matches'] for s in c['subConditions'] if s['type'] == QU.ON_MAP), [])
    names, items, image = [], [], None
    if t in (6, 27, 29):                                  # KILL_NPC, KILL_NPCS; DAMAGE_NPCS: [count, aliens ...]
        ids = GT.counted(m) if t == 29 else m
        names, image = [aliens.get(x, (x, None))[0] for x in ids], next((aliens[x][1] for x in ids if x in aliens), None)
    elif t in (76, 80):                                   # Skylab module; [count, gates ..., maps ...]
        names = [x.replace('_', ' ').title() for x in (GT.counted(m) if t == 80 else m)]
    elif t in (67, 85, 89):
        items = m
    elif t == 70:
        items = m[-1:]
    elif t == 72:
        names, items = [x.title() for x in m[:1]], ['resource_ore_' + x.lower() for x in m[1:]]        # [LASER | ROCKET | ..., ore]
    elif t in (23, 52):
        items = [ORE_ITEM[x] for x in (m[4:] if t == 23 else m) if x in ORE_ITEM]
    active, done = flags[c['id']]
    return {'type': t, 'target': c['targetValue'], 'mandatory': bool(c['mandatory']), 'active': active, 'done': done,
            'value': elapsed(c['targetValue']) if t in (QU.HASTE, QU.REAL_TIME_HASTE) else QU.cap(c, values.get(str(c['id']), 0)),
            'names': names, 'items': items, 'icon': image,
            'maps': [ML.NAMES.get(int(x), x) if x.isdigit() else x for x in book.resolve(m if t == QU.VISIT_MAP else on_map)]}


def near_giver(s):
    w = getattr(s, 'world', None)
    return w is None or bool(w.near_giver)


def quests(game):
    s = session(game)
    with s.packet_lock:
        book, offer, out = s.quest, QU.offered(), []
        aliens = quest_aliens()
        for qid in sorted(QU.QUESTS):
            if not book.visible(qid, offer):
                continue
            q, state, values = QU.QUESTS[qid], QUEST_STATE[book.status(qid)[0]], book.values(qid)
            flags = QU.evaluate(q['root'], values)[0]
            out.append({'id': qid, 'name': quest_name(qid), 'level': q['level'], 'kinds': q['kinds'], 'state': state, 'rewards': q['rewards'],
                        'previous': [{'id': x, 'name': quest_name(x), 'done': book.done(x)} for x in q['previous'] if x in QU.QUESTS],
                        'exclusive': state == 'locked' and book.exclusive_running(qid),
                        'goals': [quest_goal(book, c, flags, values, aliens, lambda target: book.elapsed_ms(qid, target))
                                  for c in QU.conditions(q['root'])]})
        return dict(wallet(s), quests=out, level=s.profile.d['pilot'].get('level', 1), near_giver=near_giver(s),
                    free=book.free_slots(), free_event=book.free_slots(True))


def quest_arg(b):
    try:
        qid = int(b.get('quest'))
    except (TypeError, ValueError):
        raise Error(400, 'quest')
    if qid not in QU.QUESTS:
        raise Error(400, 'quest')
    return qid


def quest_accept(game, b):
    s, qid = session(game), quest_arg(b)
    if not near_giver(s):
        return {'done': False, 'error': 'quest_giver'}
    if not s.quest.free_slots(QU.EVENT_QUEST in QU.QUESTS[qid]['kinds']):
        return {'done': False, 'error': 'quest_slots'}
    done = response(handle(s, 'QuestAcceptRequest', {'questId': qid}), 'QuestInitializationCommand') is not None
    return {'done': done, 'error': None if done else 'quest_unavailable'}


def quest_cancel(game, b):
    s, qid = session(game), quest_arg(b)
    done = response(handle(s, 'QuestCancelRequest', {'questId': qid}), 'QuestCancelledCommand') is not None
    return {'done': done, 'error': None if done else 'quest_not_active'}


def season_list(game):
    import season as SZN
    s = session(game)
    s.season.ensure()
    return SZN.catalog(s.season.st)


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
            if u.path == '/assembly':
                return self._handle(lambda: assembly(game))
            if u.path == '/skylab':
                return self._handle(lambda: skylab(game))
            if u.path == '/auction':
                return self._handle(lambda: auction(game))
            if u.path == '/auction/events':
                return self._handle(lambda: events(game, q))
            if u.path == '/quests':
                return self._handle(lambda: quests(game))
            if u.path == '/season':
                return self._handle(lambda: season_list(game))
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
                      '/assembly/quote': assembly_quote, '/assembly/upgrade': assembly_upgrade, '/assembly/collect': assembly_collect,
                      '/skylab/action': skylab_action, '/skylab/robot': robot, '/auction/bid': bid, '/auction/all': all_,
                      '/auction/instant': instant, '/auction/auto': lambda g, b: rule(g, b, 'auto'),
                      '/auction/alarm': lambda g, b: rule(g, b, 'alarms'), '/bot/name_log': bot_name_log,
                      '/quests/accept': quest_accept, '/quests/cancel': quest_cancel,
                      '/bot/detail': bot_detail, '/bot/edit': edit_bot}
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
