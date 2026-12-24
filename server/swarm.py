"""The defense of a mothership: the Cubikon and its Protegits (alien_abilities.json summon_on_hit with "defense").

The Cubikon is closed and passive until a player (or a bot ship) damages it; the swarm defends it against those who did, never against a
ship that only passes, selects the Cubikon or shoots a Protegit.
  - Release: the first damage starts the encounter; first_cooldown_sec later the Cubikon opens and releases Protegits up to max_count, then
    closes. Every check_sec (random) after that it counts its living Protegits; it opens again only if some are missing AND it took damage
    since the last check, and releases exactly the missing ones. The death of a Protegit never releases anything by itself.
  - Targets: attackers holds those who damaged the Cubikon, in the order of their first hit. main is the target of newly released Protegits
    (the first attacker); NPC.prey is a single Protegit's own target. A Protegit whose attack was due failed_attacks times in a row with its
    prey out of range turns to the next attacker within its range; main changes only once every living Protegit is after the same one.
  - Area: guard.leash around the Cubikon. An attacker who leaves it (dies, jumps, takes shelter in a safe zone) is forgotten and has to
    damage the Cubikon again. With no attacker left the release stops, the Cubikon closes and the Protegits fly back and forth
    through the center until they vanish, each at its own time (summons_scatter_on_death.lifetime_sec).
  - Death of the Cubikon: its last place stays the center; the Protegits fight on against the attackers still in the area.
A ship is ('h', hero id) or ('b', bot ship id), as in the reward tag (world.tag_alien). The map's leader runs tick (shared_maps.py); a
Protegit's own flight and shots run in the world that owns it (world.think -> direct).
"""
import math, random

import admin_mode as YM
from legacy_protocol import legacy

IDLE, RELEASE, CLOSING, WATCH = 'idle', 'release', 'closing', 'watch'


class Center:
    """The place of a destroyed Cubikon, in the summoner's role (world.ward_of)."""

    def __init__(self, mover):
        self.mover = mover


def spec(n):
    """summon_on_hit of a mothership that defends itself this way, else None."""
    v = n.behavior.get('summon_on_hit')
    return v if v and v.get('defense') else None


def worlds(w):
    return list(w.shared.members) if w.shared is not None and w.shared.members else [w]


def hero_world(w, key):
    """The world of a player among the attackers, None if they are not on the map any more."""
    return next((o for o in worlds(w) if o.hid == key[1]), None) if key[0] == 'h' else None


def position(w, key, now):
    if key[0] == 'h':
        o = hero_world(w, key)
        return o.hero_pos(now) if o is not None else None
    t = w.npcs.get(key[1])
    return t.mover.pos(now) if t is not None and t.alive and t.bot is not None else None


def hit(w, n, key, now):
    """The mothership took damage from a player (their P.E.T. counts as them) or a bot ship."""
    if spec(n) is None:
        return
    if n.swarm is None:
        n.swarm = Swarm(n)
    n.swarm.hit(w, key, now)


def tick(w, now):
    """The swarms of the map (the leader's step)."""
    seen = []
    for n in list(w.npcs.values()):
        s = n.swarm or n.defends
        if s is not None and s not in seen:
            seen.append(s)
    for s in seen:
        s.tick(w, now)


def forget(npcs, now):
    """The last player left the map (world.save_state): the encounters are over."""
    for s in {n.swarm or n.defends for n in npcs} - {None}:
        s.attackers = []
        s.calm(None, now)


class Swarm:
    def __init__(self, mother):
        self.mother, self.v = mother, spec(mother)
        self.center = None              # Center once the Cubikon is destroyed
        self.kids = []
        self.attackers = []             # in the order of their first damage
        self.main = None                # the target of newly released ones
        self.phase, self.next = IDLE, 0.0
        self.quota = 0                  # still to come out in this wave
        self.first_wave = False
        self.fresh = False              # damaged since the last check

    # ------------------------------------------------------------ area
    def post(self):
        return self.center or self.mother

    def radius(self):
        return self.v['guard']['leash']

    def inside(self, x, y, now):
        """The point itself, or the nearest one within the defense area."""
        cx, cy = self.post().mover.pos(now)
        d, r = math.hypot(x - cx, y - cy), self.radius()
        return (x, y) if d <= r else (cx + (x - cx) * r / d, cy + (y - cy) * r / d)

    def eligible(self, w, key, now):
        """Whether the ship can be fought: on the map, alive, in the area and not sheltering in a safe zone."""
        p = position(w, key, now)
        if p is None:
            return False
        cx, cy = self.post().mover.pos(now)
        if math.hypot(p[0] - cx, p[1] - cy) > self.radius():
            return False
        if key[0] == 'h':
            o = hero_world(w, key)
            return not (o.hero_dead or o.jumping or YM.spectator(o.p) or (o.in_peace(*p) and not o.hero_fighting(now)))
        from bot import ship as BG
        t = w.npcs[key[1]]
        return not (BG._in_peace(w, p[0], p[1], t.bot) and not BG.fighting(w, t, now))

    def living(self, w):
        self.kids = [c for c in self.kids if c.alive and (w is None or w.npcs.get(c.id) is c)]
        return self.kids

    # ------------------------------------------------------------ encounter
    def hit(self, w, key, now):
        if key not in self.attackers:
            if not self.eligible(w, key, now):
                return
            self.attackers.append(key)
        self.fresh = True
        if self.main is None:
            self.main, self.first_wave = key, True
            for c in self.living(w):                # those left from the previous encounter
                self.aim(w, c, key, now)
            self.quota = max(0, self.v['max_count'] - len(self.kids))
            self.phase, self.next = RELEASE, now + self.v.get('first_cooldown_sec', 0)

    def tick(self, w, now):
        if self.center is None and not (self.mother.alive and w.npcs.get(self.mother.id) is self.mother):
            self.fall(w, now)                       # withdrawn without being destroyed
        self.prune(w, now)
        self.agree(w)
        if self.main is not None and self.center is None:
            self.release(w, now)

    def prune(self, w, now):
        for key in [k for k in self.attackers if not self.eligible(w, k, now)]:
            self.attackers.remove(key)
            if self.main == key:
                self.main = self.attackers[0] if self.attackers else None
            for c in self.living(w):
                if c.prey == key:
                    self.aim(w, c, self.main, now, escaped=True)
        if not self.attackers and self.main is None and (self.phase != IDLE or any('lifetime' not in c.ab for c in self.kids)):
            self.calm(w, now)

    def agree(self, w):
        """The main target follows the swarm only when every living Protegit has the same one."""
        preys = {c.prey for c in self.living(w)}
        if len(preys) == 1 and None not in preys and self.main is not None:
            self.main = preys.pop()

    def calm(self, w, now):
        """No attacker left: nothing more comes out, the Cubikon closes, the Protegits go passive."""
        self.main, self.quota, self.fresh, self.phase = None, 0, False, IDLE
        self.opening(w, False)
        for c in self.living(w):
            self.aim(w, c, None, now)

    def fall(self, w, now):
        """The Cubikon is destroyed: its last place is the center from now on; the attackers no longer in the area are forgotten."""
        from world import Mover
        self.center = Center(Mover(*self.mother.mover.pos(now)))
        self.quota, self.phase = 0, IDLE
        self.prune(w, now)

    # ------------------------------------------------------------ release
    def release(self, w, now):
        if now < self.next:
            return
        if self.phase == RELEASE:
            if self.quota > 0:
                self.opening(w, True)
                k = min(self.quota, random.randint(*self.v['group']) if self.v.get('group') else 1)
                self.quota -= k
                for _ in range(k):
                    self.spawn(w, now)
            if self.quota <= 0:
                self.phase = CLOSING                # stays open for one more interval: a wave of one group would not be seen
            self.next = now + self.v.get('interval_sec', 1)
        elif self.phase == CLOSING:
            self.opening(w, False)
            if self.first_wave:
                self.first_wave = self.fresh = False
            self.watch(now)
        elif self.phase == WATCH:
            missing, fresh = self.v['max_count'] - len(self.living(w)), self.fresh
            self.fresh = False
            if missing > 0 and fresh:
                self.quota, self.phase = missing, RELEASE
                self.release(w, now)
            else:
                self.watch(now)

    def watch(self, now):
        self.phase, self.next = WATCH, now + random.uniform(*self.v['defense']['check_sec'])

    def spawn(self, w, now):
        """One Protegit within spawn_range of the main target (else next to the Cubikon), inside the area; it attacks the main target."""
        m = self.mother
        cx, cy = m.mover.pos(now)
        (ox, oy), reach = (cx, cy), (200, 200)
        if self.v.get('spawn_range'):
            (ox, oy), reach = position(w, self.main, now) or (cx, cy), self.v['spawn_range']
        for _ in range(12):
            a, r = random.uniform(0, 2 * math.pi), random.uniform(*reach)
            x, y = ox + math.cos(a) * r, oy + math.sin(a) * r
            if math.hypot(x - cx, y - cy) <= self.radius():
                break
        x, y = self.inside(x, y, now)
        c = w.spawn_npc_at(self.v['type'], min(max(x, 300), w.map_w - 300), min(max(y, 300), w.map_h - 300))
        w.alien.adopt(m, c)
        c.guard, c.defends = (m.id, self.v['guard']), self
        m.children.add(c.id)
        self.kids.append(c)
        self.aim(w, c, self.main, now)

    def opening(self, w, on):
        """The Cubikon opens / closes on every client that sees it. Client MapEventsAssemblyHelper.AssembleSpawnEnemies: "0|n|s|<id>" plays
        SpawnChildrenEffect (npc_cubikon "open"), "0|n|s|end|<id>" removes it, which puts the ship back in its closed state. While open the
        visual is also in images, for whoever gets it into view later (world.show)."""
        n = self.mother
        images = dict(getattr(n, 'images', None) or {})
        if not self.v.get('swarm_visual') or on == ('swarm' in images):
            return
        if on:
            images['swarm'] = legacy('0|n|s|%d' % n.id)
        else:
            del images['swarm']
        n.images = images
        for o in worlds(w) if w is not None else []:
            if n.id in o.visible:
                o.deliver([images['swarm'] if on else legacy('0|n|s|end|%d' % n.id)])

    # ------------------------------------------------------------ a single Protegit's target
    def aim(self, w, c, key, now, escaped=False):
        """The Protegit's own target (None: passive, with its own time to vanish). escaped: the old one got away."""
        if w is not None and (c.engaged or c.firing):
            o = (hero_world(w, c.prey) if c.prey else None) or w
            if escaped and c.engaged and not (o.hero_dead or o.jumping):
                o.disengage(c, now, flee=False)     # "You escaped the attack."
            o.alien_ceasefire(c)
        c.engaged, c.bot_target, c.prey, c.fails, c.passive, c.next_think = False, None, key, 0, key is None, now
        c.ab.pop('leg', None)
        if key is None:
            life = self.mother.behavior.get('summons_scatter_on_death', {}).get('lifetime_sec', (10, 20))
            c.ab.setdefault('lifetime', now + random.uniform(*life))
            return
        c.ab.pop('lifetime', None)
        p, c.due = position(w, key, now), 0.0
        self.approach(w, c, *(p or c.mover.pos(now)), now)

    @staticmethod
    def interval(w, c):
        return c.d.get('shot_interval_sec', w.alien.S['npc_attack_interval_sec'])

    @staticmethod
    def approach(w, c, px, py, now):
        """It sets out for its target: the next attack is due once it can have flown into range (the way there is no failed attack)."""
        x, y = c.mover.pos(now)
        way = max(0.0, math.hypot(px - x, py - y) - w.npc_range(c))
        c.due = max(c.due, now + way / max(1, c.speed()))

    def attacked(self, c):
        """It could fire at its target."""
        c.fails, c.due = 0, c.next_shot

    def out_of_range(self, w, c, dist, now):
        """Its target is out of its weapon range: if an attack is due it failed. The far leg of its own hit-and-run is no failure."""
        if now < c.due:
            return
        c.due = now + self.interval(w, c)
        away = self.v['guard'].get('hit_and_run')
        if away and c.prey[0] == 'h' and not c.ab.get('nearby') and dist <= away['far'][1]:
            return
        c.fails += 1
        if c.fails < self.v['defense']['failed_attacks'] or c.prey not in self.attackers:
            return
        i, (x, y) = self.attackers.index(c.prey), c.mover.pos(now)
        for key in self.attackers[i + 1:] + self.attackers[:i]:
            o, p = hero_world(w, key), position(w, key, now)
            if (p and math.hypot(p[0] - x, p[1] - y) <= w.npc_range(c) and self.eligible(w, key, now)
                    and not (o is not None and o.hidden(now))):
                self.aim(w, c, key, now)
                self.agree(w)
                return


# ------------------------------------------------------------ world.think
def direct(w, n, now):
    """A Protegit's step before world.think: its engagement follows its prey alone -> True if handled here (passive, waiting, or fighting a
    bot ship); False: think runs the chase of this world's hero."""
    key = n.prey
    if key is not None and key[0] == 'h':
        o = hero_world(w, key)
        # after an EMP (blocked) or while the player is cloaked it does not lock on again; one already attacking ignores the cloak (world.think)
        if o is not None and (n.engaged or (now >= n.blocked and not o.hidden(now))):
            if not n.engaged:
                n.engaged, n.next_think = True, now
                n.defends.approach(w, n, *o.hero_pos(now), now)
            if w.shared is not None and n.foe is not o:
                n.foe, w.shared._owner_at = o, 0.0
            return o is not w                       # another player's: their world flies it from the next step
    n.engaged = False
    if n.firing:
        w.alien_ceasefire(n)
    if key is not None and key[0] == 'b':
        from bot import ship as BG
        t = w.npcs.get(key[1])
        if n.bot_target is None and t is not None and now >= max(n.blocked, t.__dict__.get('emp_lock', 0)):
            n.bot_target, n.next_think = t.id, now
        if n.bot_target is not None and BG.npc_to_bot(w, n, now):
            return True
    wander(w, n, now)
    return True


def wander(w, n, now):
    """Without a target: to the center, a short pause, outward in a random direction, back to the center ..."""
    if now < n.next_think or n.effect.frozen(now) or n.effect.immobile(now) or n.speed() <= 0:
        return
    s = n.defends
    nx, ny = n.mover.pos(now)
    tx, ty = s.post().mover.pos(now)
    pause, leg = random.uniform(*s.v['defense']['center_pause_sec']), 'in'
    if n.ab.get('leg') == 'in':
        a, r = random.uniform(0, 2 * math.pi), random.uniform(*s.v['guard']['radius'])
        tx = min(max(tx + math.cos(a) * r, 300), w.map_w - 300)
        ty = min(max(ty + math.sin(a) * r, 300), w.map_h - 300)
        pause, leg = 0.0, 'out'
    if w.path_near_zone(nx, ny, tx, ty):
        w.stop_npc_motion(n, now)                   # tries again, outward in another direction
        return
    n.ab['leg'], n.flee = leg, False
    ms = n.mover.go(tx, ty, n.speed() * 0.6 * n.effect.speed_factor(now), now)
    w.send([('MoveCommand', dict(userId=n.id, x=int(tx), y=int(ty), timeToTarget=ms))])
    n.next_think = n.mover.t1 + pause
