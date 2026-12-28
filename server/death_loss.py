"""What a destroyed ship costs its pilot: the panel's death settings (all off by default; adaptation, not in the real game).

  death_ship_loss    the ship is gone. The pilot goes on with another ship of the hangar (a favourite first, then the one with the most hit
                     points) or a new Phoenix. Its items return to the inventory; its designs wait for the next ship of that type
                     (inventory.keep_designs). A repair at a portal or on the spot saves the ship.
  death_item_loss    every item fitted on that ship is gone, in both configs: slots, drones, drone designs and P.E.T. The drones and the
                     P.E.T. themselves stay.
  death_level_loss   EP, level, honor and the counters behind the rank points start again (a negative honor stays).
  paid_repair        off: only the free repair at the station; no repair at a portal or on the spot, by uridium or by coupon.

At death only a mark is written (profile 'death_loss'); the loss happens at the repair, or at the next login if the player left the game while
destroyed, so leaving does not save anything. A pilot left without any laser gets an LF-1, as a new pilot has.
Spared: matches and modes that revive the pilot themselves (Team Deathmatch, Sector Control, Mimesis Mutiny, Vortex of Greed) and the Astral
runs (the ship there is rented). The bots' side is in bot/state.py (Bot.lose).
"""
import admin_mode as YM
import inventory as INV
import map_links as H
import settings as SET
import upgrades as UPG

KEY = 'death_loss'
PHOENIX, LF1 = 'ship_phoenix', 'equipment_weapon_laser_lf-1'
SETTINGS = {'ship': 'death_ship_loss', 'items': 'death_item_loss', 'level': 'death_level_loss'}


def rules():
    """The losses that are switched on: {'ship', 'items', 'level'}."""
    return {k for k, s in SETTINGS.items() if SET.get(s)}


def spared(p, gate=None):
    run = ((p.d.get('pve') or {}).get('astral') or {}).get('run') or {}
    return bool(run.get('inside')) or hasattr(gate, 'repair_offers')


def mark(p, gate=None):
    """The ship was destroyed: what this death will cost -> the losses."""
    lost = set() if spared(p, gate) else rules()
    with p.lock:
        p.d.pop(KEY, None)
        if lost:
            p.d[KEY] = sorted(lost)
        p.dirty = True
    return lost


def stranded(p, map_id):
    """Does this death take the level that this map needs: the pilot respawns at X-1 (portals ask for the level on the way back too)."""
    return 'level' in p.d.get(KEY, ()) and not YM.is_open(p) and H.level_required(map_id, p.d['pilot'].get('factionId')) > 1


def next_ship(p):
    """The ship the pilot goes on with -> shipId or None (no other ship)."""
    loan = INV.on_loan(p)[0]
    spare = [sid for sid, s in p.d['ships'].items()
             if sid != str(p.d['active_ship']) and sid not in loan and YM.ship_allowed(p, s['lootId'])]
    return max(spare, key=lambda sid: (bool(p.ship(sid).get('favorite')), p.ship_row(sid).get('hp', 0), -int(sid)), default=None)


def lose_items(p, sid):
    """Deletes the items fitted on the ship -> their ids. An item being upgraded in Assembly stays (its payment would be lost with it)."""
    with p.lock:
        gone = {i for i in p.ship_items(sid) if str(i) in p.d['items'] and not UPG.busy(p, i)}
        s = p.ship(sid)
        for configs in (s['configs'], s.get('drone_config', {}), s.get('pet_config', {})):
            for slots in configs.values():
                for slot, ids in slots.items():
                    slots[slot] = [i for i in ids if i not in gone]
        for config in s.get('drone_design', {}).values():
            for worn in config.values():
                for slot in [k for k, i in worn.items() if i in gone]:
                    del worn[slot]
        for i in gone:
            del p.d['items'][str(i)]
            INV.forget(p, i)
        p.dirty = True
    return sorted(gone)


def lose_level(p):
    import ranks as RT
    with p.lock:
        pl = p.d['pilot']
        pl.update(ep=0, level=1, honourPoints=min(0, pl.get('honourPoints', 0)))
        p.d['counters'] = {'quest': 0}                  # not missing: ranks.counters would count the finished quests again
        p.d.setdefault('rank', {}).update(history={}, rank=1)       # the weekly and monthly gains are differences to these records
        p.dirty = True
    RT.live_rank(p)


def starter_laser(p):
    """A pilot without any laser could not earn the next one: an LF-1 in both configs, like a new pilot's ship -> its id or None."""
    import shop as SHP
    if any(SHP.slot_of(loot) == 'laser' for loot in p.d['items'].values()):
        return None
    iid = p.new_item(LF1)
    with p.lock:
        for config in p.ship()['configs'].values():
            config['laser'] = [iid]
        p.dirty = True
    return iid


def settle(shop, repaired=False):
    """The pilot flies again: the marked losses happen. repaired: the ship was repaired at a portal or on the spot -> messages."""
    p = shop.p
    lost = set(p.d.get(KEY) or ())
    with p.lock:
        if p.d.pop(KEY, None) is None:
            return []
        p.dirty = True
    if repaired:
        lost.discard('ship')
    old, old_loot = str(p.d['active_ship']), p.ship()['lootId']
    if old in INV.on_loan(p)[0]:
        lost -= {'ship', 'items'}
    gone, freed, msgs, counted = [], [], [], [old_loot]
    if 'level' in lost:
        lose_level(p)
    if 'items' in lost:
        gone = lose_items(p, old)
    if 'ship' in lost:
        sid = next_ship(p) or str(p.add_ship(PHOENIX))
        msgs += shop.activate({'shipId': sid}, in_station=True)[0][1:]         # [0]: the hangar's "ship activated" window
        INV.keep_designs(p, old)
        with p.lock:
            freed = p.ship_items(old)
            del p.d['ships'][old]
            p.dirty = True
        counted.append(p.ship()['lootId'])
    if lost & {'ship', 'items'}:
        laser = starter_laser(p)
        freed += [laser] if laser else []
        with p.lock:
            p.sync_equipment()
        msgs += [('InventoryItemRemovedCommand', {'itemId': i}) for i in gone] + shop.item_updates(freed)
        msgs += [shop.ships_cmd()] + ([shop.equipment_cmd()] if shop.equip_tpl else []) + shop.ship_count_msgs(counted)
        msgs += shop.drone_msgs() + shop.apply_stats()
    shop.log('   death: lost %s; now %s, %d items gone, level %d' % (
        ', '.join(sorted(lost)) or 'nothing (ship repaired)', p.ship()['lootId'], len(gone), p.d['pilot'].get('level', 1)))
    return msgs
