"""Pilot skill tree (in the profile "skills"; data data/skills.json <- the client's skilltree.xml and the wiki).

Client (protocol; the recording has no reply to SkillTreeListRequest, a level 1 player): SkillTreeListRequest -> SkillTreeListCommand {resetPrice,
list: [SkillTreeInfoCommand {id, curLevel}], researchPoints, resetCount, logFiles, required}; ConvertResearchPointsRequest ->
ConvertResearchPointsCommand {required, success, researchPoints, logfiles}; UpLevelSkillTreeRequest {id} -> UpLevelSkillTreeCommand
{id, researchPoints, stack, success, curLevel}; ResetSkillTreeRequest -> ResetSkillTreeCommand.
Rules: log disks are converted to pilot points (wiki: 1st point 30, 2nd 33 … log disks); each level costs 1 point + credits + Seprom (tier 1:
credits only; Seprom from cargo, any shortfall from the Skylab storage); prerequisites as in the client's tree. A reset gives the points back (credits and Seprom do not
return), its price is uridium, doubling each time (wiki: 1,000, 2,000 …). Log disks are in the Galaxy Gate generator's counter (kapilar.log_disk).
"""
import json, os
import ranks as RT

HERE = os.path.dirname(os.path.abspath(__file__))
Y = json.load(open(os.path.join(HERE, 'data', 'skills.json'), encoding='utf8'))
SKILLS = Y['skills']
SEPROM = 7                       # ore type
SKYLAB_SEPROM = '14'             # its id in the Skylab storage (skylab.json ores)


def mod(name, **f):
    f['_'] = name
    return f


def state(p):
    return p.d.setdefault('skills', {'level': {}, 'points': 0, 'converted': 0, 'resets': 0})


def level(p, sid):
    return state(p)['level'].get(sid, 0)


def maxed(p, sid):
    """Whether the skill is at its final level (the client's final-level visuals: thick laser, rocket trail, shield; world.skilled_laser, rocket_look, skill_shield; the rocket's homing starts from the first point)."""
    return level(p, sid) >= len(SKILLS[sid]['values'])


def shield_cmd(p):
    """The shield's look (AttributeSkillShieldUpdateCommand; client ShieldEffect: shieldSkillId 1 shield1_2D, 2 shield2_2D, 0 none):
    according to the official FAQ, a bubble at the final level of Shield Engineering (17), a white shield at the final level of Shield
    Mechanics (8). Sent on login, when config changes and when a skill changes (always 0 on an account without skills in the recording)."""
    sid = 2 if maxed(p, '8') else 1 if maxed(p, '17') else 0
    return ('AttributeSkillShieldUpdateCommand', {'shieldSkillId': sid, 'minSkinShieldTwinkle': 10, 'maxSkinShieldTwinkle': 100})


def mods(p):
    """The skills' bonuses (added to profile.mods): percentages are ratios, Ship Hull is absolute HP. Tier II continues tier I (skilltree
    successor; values are continuous: Ship Hull 5,000, 10,000 → 15,000, 25,000, 50,000): if II is open, I does not count."""
    out = {}
    for sid, lv in state(p)['level'].items():
        s = SKILLS.get(sid)
        if not s or not lv or not s['effect'] or (sid.endswith('a') and level(p, sid[:-1] + 'b')):
            continue
        v = s['values'][lv - 1]
        out[s['effect']] = out.get(s['effect'], 0) + (v if s['unit'] == 'absolute' else v / 100.0)
    return out


def stacked(p, total, *keys):
    """The bonus multiplier of these mods() keys. Bonuses of one source add up, the sources multiply. Official charts (board-en topics 888, 889):
    the Pilot Bio skill (Alien Hunter, Bounty Hunter, Shield Engineering), the ship's or design's own bonus and the boosters are a factor each
    (LF-4 upgraded 212 with a 5% design, Hunter 12% and two boosters 20% = 299; B02 11,500 with a 10% design and two boosters 50% = 18,975).
    Adaptation: no official text says how a formation or a whole-ship drone design bonus (Spartan, Hermes, Cerberus ...) stacks; they follow the
    same rule, which also keeps 3D X at no damage to players with any booster. The rest (boosters, modules, abilities, events) stays one sum.
    total: the sum of all bonuses of the keys (profile.mods adds them up)."""
    out = 1.0
    for part in (mods(p), p.ship_bonus(), p.formation(), p.design_mods()):
        own = sum(part.get(k, 0) for k in keys)
        total -= own
        out *= 1 + own
    return out * (1 + round(total, 9))


def requirements_met(p, sid):
    for r in SKILLS[sid]['prerequisite']:
        pts = [level(p, x) for x in r['skills']]
        if (sum(pts) if r['type'] == 'total' else min(pts)) < r['points']:
            return False
    return True


def spent(p):
    """The pilot points in the skill levels (a reset gives them back)."""
    return sum(sum(c['points'] for c in SKILLS[s]['cost'][:lv]) for s, lv in state(p)['level'].items() if s in SKILLS)


def points_cap(most=None):
    """The most pilot points log disks can be turned into: the game's 50 (its price table), or the skill_points_max setting above it."""
    return max(len(Y['log_disk']), int(most or 0))


def point_price(converted, cap):
    """Log disks for the next pilot point; -1 at the cap. The points past the price table cost its last price."""
    tbl = Y['log_disk']
    return -1 if converted >= cap else tbl[min(converted, len(tbl) - 1)]


class Abilities:
    def __init__(self, profile, shop, gates, log=print):
        self.p, self.m, self.k, self.log = profile, shop, gates, log

    def logs(self):
        return self.k.d['log_disk']

    def required(self):
        """Log disks for the next pilot point; -1 at the cap. The game's cap is 50 points (its price table); the skill_points_max setting
        (fork) raises it, the points past the table cost the table's last price."""
        import settings as SET
        return point_price(state(self.p)['converted'], points_cap(SET.get('skill_points_max')))

    def reset_price(self):
        tbl, n = Y['resets'], state(self.p)['resets']
        return tbl[n] if n < len(tbl) else tbl[-1] * 2 ** (n - len(tbl) + 1)

    def info_list(self):
        return [mod('SkillTreeInfoCommand', id=sid, curLevel=level(self.p, sid)) for sid in SKILLS]

    def list_cmd(self):
        st = state(self.p)
        return ('SkillTreeListCommand', dict(resetPrice=self.reset_price(), list=self.info_list(), researchPoints=st['points'],
                                             resetCount=st['resets'], logFiles=self.logs(), required=self.required()))

    def convert(self):
        """ConvertResearchPointsRequest: one pilot point if there are enough log disks."""
        need = self.required()
        st = state(self.p)
        ok = 0 < need <= self.logs()
        if ok:
            with self.p.lock:
                self.k.d['log_disk'] -= need
                st['points'] += 1
                st['converted'] += 1
                self.p.dirty = True
            self.log('   pilot point: %d log disks -> 1 point (points left %d)' % (need, st['points']))
        return [('ConvertResearchPointsCommand', dict(required=self.required(), success=ok, researchPoints=st['points'],
                                                      logfiles=self.logs()))]

    def skylab_seprom(self):
        """Seprom in the Skylab storage (Skylab ore 14)."""
        return int((self.p.d.get('skylab') or {}).get('storage', {}).get(SKYLAB_SEPROM, 0))

    def seprom(self):
        """Spendable Seprom: that in cargo and in the Skylab storage (official forum: the skill tree uses the Skylab one; user request
        2026-10-25: only the cargo was counted)."""
        return self.p.ore_count(SEPROM) + self.skylab_seprom()

    def up_level(self, f):
        """UpLevelSkillTreeRequest {id}: points, credits and Seprom are spent (cargo first, the rest from Skylab); prerequisites as in the client's
        tree. The text of whatever is lacking (credits, Seprom, points, prerequisite); before, all of them gave "An error occurred"
        (user report 2026-10-25)."""
        sid = str(f.get('id') or '')
        st = state(self.p)
        s = SKILLS.get(sid)
        cur = level(self.p, sid)
        cost = s['cost'][cur] if s and cur < len(s['values']) else None
        why = ('no skill' if not s else 'top level' if cost is None else 'prerequisite' if not requirements_met(self.p, sid)
               else 'not enough points' if st['points'] < cost['points'] else 'not enough credits' if self.p.d['pilot'].get('credits', 0) < cost['credits']
               else 'not enough Seprom' if self.seprom() < cost['seprom'] else None)
        if why:
            self.log('   skill %s did not level up: %s' % (sid, why))
            stack = {'prerequisite': lambda: self.m.reason('prerequisite'), 'not enough points': lambda: self.m.reason('research_points'),
                     'not enough credits': lambda: self.m.stack('not_enough_credits'),
                     'not enough Seprom': lambda: self.m.stack('tf_message_not_enough_seprom')}.get(why, lambda: self.m.stack('eqt_error_generic'))
            return [('UpLevelSkillTreeCommand', dict(id=sid, researchPoints=st['points'], stack=stack(), success=False, curLevel=cur))]
        with self.p.lock:
            st['points'] -= cost['points']
            self.p.d['pilot']['credits'] -= cost['credits']
            st['level'][sid] = cur + 1
            self.p.dirty = True
        RT.money(self.p, 'credits', -cost['credits'], 'buy_SPECIAL')
        msgs = []
        cargo = min(cost['seprom'], self.p.ore_count(SEPROM))
        if cargo:
            totals = self.p.remove_ores({SEPROM: cargo})
            msgs += [('AttributeOreCountUpdateCommand', {'oreCountList': totals}), self.m.ore_pack([SEPROM])]
        if cost['seprom'] > cargo:
            with self.p.lock:
                storage = self.p.d['skylab']['storage']
                storage[SKYLAB_SEPROM] = storage.get(SKYLAB_SEPROM, 0) - (cost['seprom'] - cargo)
                self.p.dirty = True
            self.log('   skill: %d Seprom from the Skylab storage' % (cost['seprom'] - cargo))
        self.log('   skill %s (%s) level %d (-%d credits, -%d Seprom)' % (sid, s['name'], cur + 1, cost['credits'], cost['seprom']))
        return ([('UpLevelSkillTreeCommand', dict(id=sid, researchPoints=st['points'], stack=None, success=True, curLevel=cur + 1))]
                + self.m.money_msgs() + msgs + self.m.apply_stats() + ([shield_cmd(self.p)] if sid in ('8', '17') else []))

    def reset(self):
        """ResetSkillTreeRequest: all levels are reset, the spent points come back; the price is uridium, doubling each time."""
        st = state(self.p)
        price = self.reset_price()
        back = spent(self.p)
        ok = back > 0 and self.p.d['pilot'].get('uridium', 0) >= price
        if ok:
            with self.p.lock:
                self.p.d['pilot']['uridium'] -= price
                st['level'] = {}
                st['points'] += back
                st['resets'] += 1
                self.p.dirty = True
            RT.money(self.p, 'uridium', -price, 'buy_SPECIAL')
            self.log('   skills reset: %d points back, -%d U' % (back, price))
        msgs = [('ResetSkillTreeCommand', dict(resetPrice=self.reset_price(), stack=None if ok else self.m.stack('eqt_error_generic'),
                                               list=self.info_list(), logFiles=self.logs(), researchPoints=st['points'],
                                               resetCount=st['resets'], success=ok))]
        return msgs + (self.m.money_msgs() + self.m.apply_stats() + [shield_cmd(self.p)] if ok else [])
