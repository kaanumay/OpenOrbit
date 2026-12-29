"""Example mod: a portal next to the home station leads to three waves; the best result is kept in the save. /arena goes there from the chat."""
import pve_common

from mods import Mode

MAP = 474                                               # Deep Space Echoes 1: in the client, but no mode of the game uses it
WAVES = [[['example_guard', 2]],
         [['example_guard', 3], ['84', 5]],
         [['example_guard', 6]]]


class Arena(Mode):
    def init(self):
        self.kills = 0

    def portals(self, map_id, station):
        if map_id not in (1, 5, 9):                     # the home maps
            return []
        return [self.portal(1, station[0] + 900, station[1] + 900, MAP)]

    def on_map(self, map_id):
        if map_id == MAP:
            self.kills = 0
            self.waves(WAVES, done=self.won, failed=self.lost, scale=self.harder)

    def harder(self, npc, wave):
        pve_common.scale_npc(npc, hp=self.mod.settings['strength'] * (1 + 0.25 * wave))

    def on_kill(self, npc):
        if self.map_id == MAP:
            self.kills += 1

    def won(self):
        self.store['won'] = self.store.get('won', 0) + 1
        self.save()
        self.gain(uridium=500)
        self.say('Arena cleared: %d aliens' % self.kills, big=True)
        self.home()

    def lost(self):
        self.say('Arena lost')


def setup(mod):
    mod.mode(Arena)

    @mod.command('arena')
    def arena(player, args):
        player.say('Arena cleared %d times' % player.store.get('won', 0))
        if args == 'go':
            player.travel(MAP)
