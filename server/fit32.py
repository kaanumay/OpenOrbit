"""Numbers above the client's 32-bit fields (user requests 2026-11-28: "везде убери макс лимит в 2.14 лярда", then "Делай дальше что
осталось с пределом"). The server keeps the real values: the shield of a ship, an alien, a battle station module and a reactor, the hit points
of a battle station module and a P.E.T., the Skylab storage. The client 1.1.119 keeps a ship's shield as a 64-bit number of its own
(NumericComponent), but the messages carry these values in 32-bit fields (ShipInitializationCommand, ShipSelectionCommand,
AttributeShieldUpdateCommand, AttackHitCommand, PetStatusCommand, StationModuleModule, HangarShipDetailCommand, SkylabStorageOreCommand ...;
protocol_read.json). Before, the server capped them at 2,147,483,647 and protocol.py clamps whatever is still bigger.

Every message to the client passes Fit.out (game.Session.send, right before it is encoded):
- a value and its maximum (PAIRS), when one of them is above 2,147,483,647, go scaled so that the bigger one is 2,147,483,647: the bars
  keep their ratio;
- a lone value of a ship (SINGLES: AttackHitCommand.victimShield; the client keeps the maximum from the ship's last selection) goes with the
  scale of the last maximum this client got for that ship; a lone value above the limit without one is clamped;
- the Skylab storage (MARKS) is not scaled: an amount above the limit goes as a mark just below it, one per ore;
- where the client prints the number (the hero's shield and nano hull in the ship window, the P.E.T. window, the hangar's ship info, the
  Skylab storage) a LegacyModule line '0|OO|BIG|<key>|<value>|<maximum>|<sent value>|<sent maximum>' goes right before the message, and
  '0|OO|BIG|<key>|-' once it fits again ('0|OO|BIG|*|-' before the hero's ShipInitializationCommand: login and map change); the plugin
  (BigNumbers.cs) prints the real numbers from it (the client does not know OO).
While every value fits nothing changes and nothing is copied (the usual case)."""
I32 = 2 ** 31 - 1
HERO, PET = '@hero', '@pet'          # the unit of a message that names none: the hero's own ship, the P.E.T.
TAG = '0|OO|BIG|'
LEGACY = 'LegacyModule'

# command or module -> [(value field, maximum field, unit: id field / HERO / PET / None, scale kind, display key)]
# The display key: '{unit}.<kind>' is shown only when the unit is the hero or the P.E.T. ('hero.shield', 'pet.hp'); '{oreId}' from the fields.
PAIRS = {
    'ShipInitializationCommand': [('shield', 'shieldMax', 'userId', 'shield', '{unit}.shield'),
                                  ('nanoHull', 'maxNanoHull', 'userId', 'nano', '{unit}.nano')],
    'ShipSelectionCommand': [('shield', 'shieldMax', 'userId', 'shield', '{unit}.shield'),
                             ('nanoHull', 'maxNanoHull', 'userId', 'nano', '{unit}.nano')],
    'AttributeShieldUpdateCommand': [('shieldNow', 'shieldMax', HERO, 'shield', '{unit}.shield')],
    'HitpointInfoCommand': [('nanoHull', 'nanoHullMax', HERO, 'nano', '{unit}.nano')],
    'AttackHitNoLockCommand': [('victimShield', 'victimMaxShield', 'victimId', 'shield', '{unit}.shield'),
                               ('victimNanoHull', 'victimMaxNanohull', 'victimId', 'nano', '{unit}.nano')],
    'AssetInfoCommand': [('shieldEnergy', 'maxShieldEnergy', 'assetId', 'shield', None)],
    'ModuleStatusUpdateCommand': [('hitpoints', 'hitpointsMax', None, None, None), ('shield', 'shieldMax', None, None, None)],
    'HangarShipRepairModuleCommand': [('currentHitPoints', 'maxHitPoints', None, None, None)],
    'HangarShipDetailCommand': [('hp', 'maxHp', None, None, 'hangar.hp'), ('nano', 'maxNano', None, None, 'hangar.nano')],
    'ExpeditionShipCommand': [('hp', 'maxHp', None, None, None), ('shield', 'maxShield', None, None, None),
                              ('nano', 'maxNano', None, None, None)],
    'PetStatusCommand': [('petHitPoints', 'petHitPointsMax', PET, 'hp', '{unit}.hp'),
                         ('petShieldEnergyNow', 'petShieldEnergyMax', PET, 'shield', '{unit}.shield')],
    'PetShieldUpdateCommand': [('petShieldNow', 'petShieldMax', PET, 'shield', '{unit}.shield')],
    'PetHitpointsUpdateCommand': [('hitpointsNow', 'hitpointsMax', PET, 'hp', '{unit}.hp')],
    # modules inside messages (group members, battle station modules, the hangar's module items)
    'HealthModule': [('shield', 'shieldMax', None, None, None), ('nanoHull', 'nanoHullMax', None, None, None)],
    'StationModuleModule': [('currentHitpoints', 'maxHitpoints', None, None, None), ('currentShield', 'maxShield', None, None, None)],
    'HangarShipEquipmentInventoryItem': [('currentHitPoints', 'maxHitPoints', None, None, None)],
}
# command -> [(value field, unit id field or None, scale kind, display key)]
SINGLES = {
    'AttackHitCommand': [('victimShield', 'victimId', 'shield', '{unit}.shield'), ('victimNanoHull', 'victimId', 'nano', '{unit}.nano')],
    'HangarShipDetailCommand': [('shield', None, None, 'hangar.shield')],
}
# A stored amount and its capacity that are not scaled (the Skylab transport takes the stored amount the window got: a scaled one would
# let it carry less): above the limit each goes as a mark of its own just below 2,147,483,647 (MARK - 2 x ore id for the capacity, one less
# for the amount), which the plugin replaces with the real number in the window. command -> [(value field, maximum field, display key)]
MARKS = {
    'SkylabStorageOreCommand': [('current', 'capacity', 'skylab.{oreId}')],
}
MARK = I32 - 1


def scaled(v, top):
    """v on a scale whose top is 2,147,483,647 (top: the bigger of the value and its maximum); a value above 0 stays at least 1."""
    if v <= 0:
        return 0
    return max(1, min(I32, v * I32 // top))


def number(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


class Fit:
    """One client's view: hero() gives the hero's id; the scale of every unit whose maximum went scaled (unit id, kind) -> real maximum."""

    def __init__(self, hero=None):
        self.hero = hero or (lambda: None)
        self.plugin = False             # the client's plugin told "BIG|1": it prints a gain line over 32 bits itself (game.encode)
        self.pet_id = None
        self.scale = {}
        self.shown = {}                 # display key -> the last line sent for it

    # ------------------------------------------------------------ units
    def unit(self, rule_unit, f):
        """(unit id, display name 'hero' / 'pet' / None) of a rule's unit in the fields f."""
        if rule_unit is None:
            return None, None
        if rule_unit == HERO:
            return self.hero(), 'hero'
        if rule_unit == PET:
            return self.pet_id if self.pet_id is not None else PET, 'pet'
        uid = f.get(rule_unit)
        if uid is not None and uid == self.hero():
            return uid, 'hero'
        if uid is not None and uid == self.pet_id:
            return uid, 'pet'
        return uid, None

    @staticmethod
    def key(template, name, f):
        if not template:
            return None
        if '{unit}' in template:
            return template.replace('{unit}', name) if name else None
        if '{oreId}' in template:
            return template.replace('{oreId}', str(f.get('oreId', '')))
        return template

    # ------------------------------------------------------------ display lines
    def note(self, pre, key, v, m, sv, sm):
        text = '%s%s|%d|%s|%d|%s' % (TAG, key, v, '' if m is None else '%d' % m, sv, '' if sm is None else '%d' % sm)
        if self.shown.get(key) != text:
            self.shown[key] = text
            pre.append((LEGACY, {'message': text}))

    def clear(self, pre, key):
        if key in self.shown:
            del self.shown[key]
            pre.append((LEGACY, {'message': '%s%s|-' % (TAG, key)}))

    # ------------------------------------------------------------ messages
    def out(self, msgs):
        """The messages as they go to the client (the same list when nothing changes)."""
        res = None
        for i, m in enumerate(msgs):
            try:
                n, f = m[0], m[1]
            except (TypeError, IndexError, KeyError):
                continue
            if n == LEGACY or not isinstance(f, dict):
                if res is not None:
                    res.append(m)
                continue
            if n == 'PetStatusCommand' and f.get('petId') is not None:
                self.pet_id = f['petId']
            pre = []
            if n == 'ShipInitializationCommand' and f.get('userId') == self.hero():
                # login and every map change: the plugin forgets every real number (a reconnect leaves none behind) and gets them again
                self.shown.clear()
                pre.append((LEGACY, {'message': TAG + '*|-'}))
            g = f
            if n in PAIRS:
                g = self.pairs(PAIRS[n], g, pre)
            if n in SINGLES:
                g = self.singles(SINGLES[n], g, pre)
            if n in MARKS:
                g = self.marks(MARKS[n], g, pre)
            for k, v in list(g.items()):
                if isinstance(v, (dict, list)):          # modules inside (not the message's own rules again)
                    w = self.walk(v, pre)
                    if w is not v:
                        if g is f:
                            g = dict(f)
                        g[k] = w
            if g is f and not pre:
                if res is not None:
                    res.append(m)
                continue
            if res is None:
                res = list(msgs[:i])
            res.extend(pre)
            res.append((n, g))
        return msgs if res is None else res

    def pairs(self, rules, f, pre):
        g = f
        for vf, mf, ru, kind, show in rules:
            if vf not in f or mf not in f:
                continue
            v, m = number(f[vf]), number(f[mf])
            uid, name = self.unit(ru, f)
            key = self.key(show, name, f)
            top = max(v, m)
            if top > I32:
                sv, sm = scaled(v, top), scaled(m, top)
                if g is f:
                    g = dict(f)
                g[vf], g[mf] = sv, sm
                if kind and uid is not None:
                    self.scale[(uid, kind)] = top
                if key:
                    self.note(pre, key, v, m, sv, sm)
            else:
                if kind and uid is not None:
                    self.scale.pop((uid, kind), None)
                if key:
                    self.clear(pre, key)
        return g

    def singles(self, rules, f, pre):
        g = f
        for vf, idf, kind, show in rules:
            if vf not in f:
                continue
            v = number(f[vf])
            uid, name = self.unit(idf, f) if idf else (None, None)
            key = self.key(show, name, f)
            top = self.scale.get((uid, kind)) if kind and uid is not None else None
            if top:
                sv = scaled(min(v, top), top) if v <= top else I32
                if key:
                    self.note(pre, key, v, top, sv, I32)
            elif v > I32:
                sv = I32
                if key:
                    self.note(pre, key, v, None, sv, None)
            else:
                if key and not kind:
                    self.clear(pre, key)          # a lone value that fits again (the hangar's shield)
                continue
            if sv != v:
                if g is f:
                    g = dict(f)
                g[vf] = sv
        return g

    def marks(self, rules, f, pre):
        g = f
        for vf, mf, show in rules:
            if vf not in f or mf not in f:
                continue
            v, m = number(f[vf]), number(f[mf])
            key = self.key(show, None, f)
            if max(v, m) <= I32:
                if key:
                    self.clear(pre, key)
                continue
            k = number(f.get('oreId')) % 1000
            sm = MARK - 2 * k if m > I32 else m
            sv = sm - 1 if v > I32 else min(v, sm - 1) if m > I32 else v
            if g is f:
                g = dict(f)
            g[vf], g[mf] = sv, sm
            if key:
                self.note(pre, key, v, m, sv, sm)
        return g

    def walk(self, o, pre):
        """Modules inside a message (lists of them too): their pairs scaled (no unit, no display line), their marks set with display lines
        (the Skylab's SkylabStorageOreCommand modules come inside its view messages); a new object only where something changed."""
        if isinstance(o, dict):
            new = None
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    w = self.walk(v, pre)
                    if w is not v:
                        if new is None:
                            new = dict(o)
                        new[k] = w
            name = o.get('_') if '_' in o else None
            for table, apply in ((PAIRS, lambda r, src: self.pairs(r, src, [])), (MARKS, lambda r, src: self.marks(r, src, pre))):
                rules = table.get(name) if name else None
                if rules:
                    src = new if new is not None else o
                    r = apply(rules, src)
                    if r is not src:
                        new = r
            return new if new is not None else o
        if isinstance(o, list):
            new = None
            for i, v in enumerate(o):
                if isinstance(v, (dict, list)):
                    w = self.walk(v, pre)
                    if w is not v:
                        if new is None:
                            new = list(o)
                        new[i] = w
            return new if new is not None else o
        return o
