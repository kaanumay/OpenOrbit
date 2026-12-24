"""Spaceball (darkorbitwiki events/space-ball, 2022-08-10; fandom Spaceball; the client's SpaceBall* handlers and window). Research:
belgeler/arastirma/PVP_MODLARI.md section 4.

Real rules kept: the ball is on 4-4 (a green dot on the minimap); the companies shoot it to bring it to their own portal on 4-4, the one to
their X-5; a goal drops cargo boxes (FROM_SPACEBALL) at that portal for whoever is quicker (the wiki's prize list: 457 SAB-50, 241 UCB-100,
48 PLT-2021, 149 uridium, 10 extra energy, 3 repair vouchers, 2 jump vouchers); the company that wins gets bonuses for the next day
(the wiki's examples: +10% EP, +5% cargo selling, +2% bonus boxes); the client's window shows each company's goals and the speed arrows of
the company the ball is heading for; "%COMPANY% has just scored a goal!".
Adaptation (data/extra_events.json "_adaptation"): the ball heads for the portal of the company that dealt the most damage in the last
10 seconds, faster the bigger its lead (speed 1-3); one box per prize; the model by season (summer 442, winter 443, football 444).
Matches: while the event runs (calendar or opened on the panel) a one-hour match starts every second hour (data 'match'; back to back with the
panel's session_always_open or the --event option). At its end the ball, the window and its menu icon go, the company with the most goals
wins (a tie: nobody) and its pilots get the bonus for 24 hours, until another company wins a match. The bots sign up for the match
(bot/goals/spaceball.py); while the player is on another map their goals are simulated.
"""
import collections, math, random, time

import event_calendar as CAL
import galaxy_gates as GALAXY
import game_data as DATA
import map_links as H
import settings as SET
from legacy_protocol import stm

EVENT = 'spaceball'
D = DATA.load('extra_events.json').get('spaceball', {})
COMPANIES = (1, 2, 3)
NAMES = {1: 'MMO', 2: 'EIC', 3: 'VRU'}
ITEM = 'spaceball'                                # the window's menu item
MATCH = D.get('match', {})
NEWS_SEC = 120                                    # a result older than this (settled at a later login) is not announced
X5 = {1: 17, 2: 21, 3: 25}                        # the companies' X-5 (1-5, 2-5, 3-5): their portals on 4-4 are the goals


def space_cup(now=None):
    """Space Football (wiki events/spacecup): the Spaceball during Space Cup (data 'mayhem')."""
    mh = D.get('mayhem')
    return bool(mh) and CAL.is_active(mh['event'], now)


def always_open():
    """No pause between the matches: the panel's session_always_open setting or the event named with --event (a developer option)."""
    return bool(SET.get('session_always_open')) or any(k in CAL.FORCED for k in [EVENT] + CAL.COUNTED_AS.get(EVENT, []))


def match(now=None):
    """The match being played (start, end) or None: the event runs and it is a match hour (local time)."""
    now = time.time() if now is None else now
    if not D or not CAL.is_active(EVENT, now):        # also during Space Cup: events.json spacecup counts_as spaceball
        return None
    t = time.localtime(now)
    if t.tm_hour not in MATCH['hours'] and not always_open():
        return None
    start = int(now) - t.tm_min * 60 - t.tm_sec
    return start, start + 3600


def active(now=None):
    """Whether a match is being played."""
    return match(now) is not None


def pvp_factor(map_id, now=None):
    """Space Football's Extra PvP Bonus: a PvP kill on 4-4 during the match gives double rewards (player_combat.on_kill)."""
    return D['mayhem'].get('pvp_factor', 1) if D and int(map_id) == D['map'] and space_cup(now) and active(now) else 1


def state(p):
    """p.d['spaceball']: the match (its start), the companies' goals, the winner's bonus."""
    st = p.d.setdefault('spaceball', {})
    st.setdefault('scores', {'1': 0, '2': 0, '3': 0})
    return st


def begin(p, m, now):
    """The match m starts (or the pilot sees it for the first time): the goals start over."""
    st = state(p)
    st.pop('day', None)                           # the old daily scores
    st.update(match=m[0], scores={'1': 0, '2': 0, '3': 0}, sim_next=now + random.uniform(*MATCH['sim_sec']))
    p.dirty = True


def settle(p, company, now):
    """The match is over -> its winner (0: a tie or no goals). The winning company's pilots get the bonus (wiki) for bonus_hours from the
    end of the match; a win of another company takes it over."""
    st = state(p)
    end = min(now, st.pop('match') + 3600)
    p.dirty = True
    sc = st['scores']
    top = max(sc.values())
    leaders = [int(c) for c, v in sc.items() if v == top]
    winner = leaders[0] if top > 0 and len(leaders) == 1 else 0
    if winner == company:
        st['bonus_until'] = end + MATCH['bonus_hours'] * 3600
    elif winner:
        st.pop('bonus_until', None)
    return winner


def scorer(now):
    """The company of a simulated goal, by the bots playing on 4-4 (0: nobody is there); a uniform company without the bots."""
    import bot.manager as MGR
    y = MGR.ACTIVE
    if y is None:
        return random.choice(COMPANIES)
    here = [b.company for b in list(y.on_map.get(D['map'], ())) if b.target is not None and b.target.name == EVENT and b.dead_until <= now]
    return random.choice(here) if here else 0


def company_mods(p):
    """The winning company's bonus (wiki's examples): +10% EP, +5% cargo selling, +2% bonus box content."""
    if time.time() >= p.d.get('spaceball', {}).get('bonus_until', 0):
        return {}
    b = D.get('company_bonus', {})
    return {'ep': b.get('ep', 0.1), 'ore_price': b.get('ore_price', 0.05), 'bonus_box_extra': b.get('bonus_box', 0.02)}


def model(now=None):
    if space_cup(now):
        return D['mayhem']['model']                  # Space Football: the football look
    m = time.localtime(now or time.time()).tm_mon
    return '444' if m in (6, 7) else '443' if m in (11, 12, 1, 2) else '442'


def goals(map_id):
    """The goal portals on 4-4: company -> (x, y, gate id) of its portal to its X-5."""
    out = {}
    for c, dest in X5.items():
        for g in H.gates(int(map_id), c):
            if int(g['target']) == dest:
                out[c] = (g['x'], g['y'], g.get('id', dest))
    return out


class Spaceball:
    def __init__(self, profile, shop, log=print):
        self.p, self.m, self.log = profile, shop, log
        self.world = None
        self.ball = None
        self.hits = collections.deque()      # (time, company, damage)
        self.owner, self.speed = 0, 0
        self.next_step = 0.0
        self.goal_at = {}
        self.player_hit = 0.0                # the player's last hit on the ball (Mayhem boxes)
        self.shown = None                    # the menu item's visibility the client has (None: not logged in yet)

    def company(self):
        return int(self.p.d['pilot'].get('factionId') or 1)

    def init_cmd(self):
        sc = state(self.p)['scores']
        return ('SpaceBallInitializeScoreCommand', dict(scoreMars=int(sc['1']), scoreEarth=int(sc['2']), scoreVenus=int(sc['3']),
                                                       ownerFactionId=self.owner, speed=self.speed))

    def window(self, visible):
        """The menu item's visibility if it changed (maximized False: closes the window)."""
        if self.shown in (None, visible):               # the login's UILayoutCommand carries the first one (Profile.window_hooks)
            self.shown = visible
            return []
        self.shown = visible
        it = self.p.window_item(ITEM)
        return [('WindowItemCommand', dict(it, visible=visible, maximized=False))] if it else []

    def sync(self, now):
        """The timetable: closes a finished match (result, bonus, window), starts the new one -> messages."""
        m, st, msgs = match(now), state(self.p), []
        if st.get('match') and (m is None or m[0] != st['match']):
            end, sc = st['match'] + 3600, dict(st['scores'])
            winner = settle(self.p, self.company(), now)
            self.log('   Spaceball: match over, %s' % (NAMES[winner] + ' won' if winner else 'no winner'))
            if now - end < NEWS_SEC:
                text = 'Spaceball is over! MMO %d - EIC %d - VRU %d. ' % (sc['1'], sc['2'], sc['3'])
                text += '%s wins!' % NAMES[winner] if winner else 'No winner this time.'
                if winner == self.company():
                    b = D['company_bonus']
                    text += ' Your company bonus for %d hours: +%d%% EP, +%d%% cargo price, +%d%% bonus box content.' % (
                        MATCH['bonus_hours'], round(b['ep'] * 100), round(b['ore_price'] * 100), round(b['bonus_box'] * 100))
                msgs.append(GALAXY.screen(text))
            self.owner, self.speed = 0, 0
            self.hits.clear()
        new = m is not None and st.get('match') != m[0]
        if new:
            begin(self.p, m, now)
        first = self.shown is None
        msgs += self.window(m is not None)
        if new and not first:
            msgs += [self.init_cmd(), GALAXY.screen('Spaceball has started on 4-4! Shoot the ball to your company\'s portal.')]
        return msgs

    def simulate(self, now):
        """The bots' goals while the player is not on 4-4; the window shows them at the next map load."""
        st = state(self.p)
        if not st.get('match') or now < st.get('sim_next', 0):
            return
        st['sim_next'] = now + random.uniform(*MATCH['sim_sec'])
        self.p.dirty = True
        c = 0 if self.ball is not None else scorer(now)
        if c:
            st['scores'][str(c)] += 1

    def login_msgs(self):
        msgs = self.sync(time.time())
        return msgs + [self.init_cmd()] if active() else msgs

    def attach(self, world):
        self.world = world
        self.ball = None
        self.hits.clear()
        self.owner, self.speed = 0, 0
        if D and int(world.map_id) == D['map'] and not active():
            world.later(1.0, lambda: self.purge(world))       # a ball the map's saved state brought back after the event
        msgs = self.sync(time.time())
        if not active() or int(world.map_id) != D['map']:
            return msgs
        self.goal_at = goals(world.map_id)
        x, y = D.get('start') or (world.map_w // 2, world.map_h // 2)
        world.later(1.0, lambda: self.spawn(world, x, y))
        self.next_step = time.time() + 1.5                    # the tick does not place it first (it would, the event running without a ball)
        return msgs + [self.init_cmd()]

    def purge(self, w):
        with w.lock:
            for m in [m for m in w.npcs.values() if m.tip == D['npc']]:
                w.send(w.remove_npc(m))

    def spawn(self, w, x, y):
        if w is not self.world:
            return
        with w.lock:
            # the map's saved state may bring the ball back (re-entering 4-4): that one is used, never a second ball
            n = next((m for m in w.npcs.values() if m.tip == D['npc'] and m.alive), None) or w.spawn_npc_at(D['npc'], x, y, model=model())
            for m in [m for m in w.npcs.values() if m.tip == D['npc'] and m is not n]:
                w.send(w.remove_npc(m))
        n.damage_hook = self.player_hits                                 # the player's (and the P.E.T.'s) hits
        n.company_damage = self.hit                                      # a bot pilot's hits (bot/ship.hit_npc)
        self.ball = n
        self.log('   Spaceball: the ball on %s' % H.name(w.map_id))

    def hit(self, company, dmg):
        if dmg > 0:
            self.hits.append((time.time(), int(company), int(dmg)))

    def player_hits(self, dmg):
        if dmg > 0:
            self.player_hit = time.time()
        self.hit(self.company(), dmg)

    def lead(self, now):
        """The company the ball heads for and its speed (1-3) from the damage of the last seconds."""
        while self.hits and now - self.hits[0][0] > D['window_sec']:
            self.hits.popleft()
        dmg = {c: 0 for c in COMPANIES}
        for _, c, d in self.hits:
            dmg[c] = dmg.get(c, 0) + d
        top = sorted(dmg.items(), key=lambda kv: -kv[1])
        if top[0][1] <= 0 or top[0][1] == top[1][1]:
            return 0, 0
        share = (top[0][1] - top[1][1]) / float(top[0][1])
        return top[0][0], 1 + min(2, int(share * 3))

    def tick(self, now):
        msgs = self.sync(now)
        self.simulate(now)
        return msgs + self.play(now)

    def play(self, now):
        """The ball on 4-4, once a second."""
        w, n = self.world, self.ball
        if w is not None and n is None and now >= self.next_step and D and int(w.map_id) == D['map'] and active(now):
            self.next_step = now + 1.0                        # the match began while the pilot is on 4-4: the ball now
            self.goal_at = goals(w.map_id)
            self.owner, self.speed = 0, 0
            self.spawn(w, *(D.get('start') or (w.map_w // 2, w.map_h // 2)))
            return []
        if w is None or n is None or now < self.next_step:
            return []
        self.next_step = now + 1.0
        if not n.alive or n.id not in w.npcs:
            self.ball = None
            return []
        if not active(now):                            # the match ended while on 4-4: the ball goes (no more goals and prize boxes)
            self.ball = None
            with w.lock:
                return w.remove_npc(n)               # nothing for the window: sync has just closed it
        n.hp, n.shield = n.d['hp'], n.d['shield']         # the ball cannot be destroyed
        msgs = []
        owner, speed = self.lead(now)
        if (owner, speed) != (self.owner, self.speed):
            self.owner, self.speed = owner, speed
            msgs.append(('SpaceBallUpdateSpeedCommand', dict(factionId=owner, speed=speed)))
        bx, by = n.mover.pos(now)
        if owner and owner in self.goal_at:
            gx, gy, gid = self.goal_at[owner]
            if math.hypot(gx - bx, gy - by) <= D['goal_radius']:
                return msgs + self.goal(owner, gx, gy, gid)
            ms = n.mover.go(gx, gy, D['speeds'][speed - 1], now)
            w.send([('MoveCommand', dict(userId=n.id, x=int(gx), y=int(gy), timeToTarget=ms))])
        elif n.mover.t1 > now:
            w.stop_npc_motion(n, now)
        self.bots(w, n, now)
        return msgs

    def bots(self, w, n, now):
        """The bot pilots on 4-4 and the ball: bot/tactics.py."""
        from bot import tactics as TT
        return TT.spaceball_bots(self, w, n, now)

    def goal(self, company, gx, gy, gid):
        """A goal: the company's score, the announcement, the cargo boxes at its portal, the ball back to the middle."""
        w, n = self.world, self.ball
        st = state(self.p)
        st['scores'][str(company)] = st['scores'].get(str(company), 0) + 1
        self.p.dirty = True
        for i, (loot, amount) in enumerate(D['prizes']):
            a = 2 * math.pi * i / len(D['prizes'])
            h = w.drop_box(D['box'], int(gx + math.cos(a) * 250), int(gy + math.sin(a) * 250), None, D['box_life_sec'])
            w.boxes[h]['event'] = {'contents': [[loot, amount]], 'mod': 'all'}
        mh = D.get('mayhem')
        if space_cup() and company == self.company() and time.time() - self.player_hit <= D['window_sec']:
            for i in range(mh['count']):                 # Space Football: Mayhem boxes for the scorers (one item each, no countdown)
                a = 2 * math.pi * (i + 0.5) / mh['count']
                h = w.drop_box(mh['box'], int(gx + math.cos(a) * mh['radius']), int(gy + math.sin(a) * mh['radius']), None, mh['life_sec'],
                               owner=w.hid)
                w.boxes[h]['event'] = {'contents': mh['contents'], 'mod': 'one_of'}
        cx, cy = D.get('start') or (w.map_w // 2, w.map_h // 2)
        n.mover = type(n.mover)(cx, cy)
        self.hits.clear()
        self.owner, self.speed = 0, 0
        self.log('   Spaceball: %s scored (%d)' % (NAMES[company], st['scores'][str(company)]))
        return [('SpaceBallUpdateScoreCommand', dict(factionId=company, score=int(st['scores'][str(company)]), gateId=int(gid))),
                ('SpaceBallUpdateSpeedCommand', dict(factionId=0, speed=0)),
                ('MoveCommand', dict(userId=n.id, x=int(cx), y=int(cy), timeToTarget=0)),
                stm('msg_spaceball_company_scored', '%COMPANY%', NAMES[company])]
