"""Deep Space Echoes was shut down on the official servers on 2026-12-20 (board-en 130726): nothing in the game leads to it any more, and a
save, an Auto Mode setting or a pass list from before goes on without it."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_dse_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'test'))
_ARGV = list(sys.argv)
import test_pve_events as T      # noqa: E402  (temporary save, profile, world, session; the calendar independent of the date)
sys.argv = _ARGV
import event_calendar as CAL     # noqa: E402
import galaxy_trek as GTR        # noqa: E402
import map_links as H            # noqa: E402
import return_pass as RP         # noqa: E402
import season as SE              # noqa: E402
from pilot import config as C    # noqa: E402

H.JUMP_DELAY_SEC = 0.3
OLD_QUEST = 701059               # a daily Season Pass quest that was played on the DSE maps


def quest_maps(o):
    """The map ids a quest's map conditions name."""
    if isinstance(o, dict):
        return {str(m) for m in o.get('matches') or []} | set().union(*map(quest_maps, o.values()))
    return set().union(*map(quest_maps, o)) if isinstance(o, list) else set()


class Shutdown(unittest.TestCase):
    def session(self, name, map_id=None, setup=None):
        pr = T.new_profile('dse_' + name, level=30)
        if map_id:
            pr.d['position'].update(mapId=map_id, x=10000, y=6000, at_portal=True)
        if setup:
            setup(pr)
        o = T.Session(pr)
        self.addCleanup(o.stop)
        return o

    def test_a_save_left_on_a_dse_map_starts_at_the_home_station(self):
        def old(pr):
            pr.d.setdefault('pve', {})['echoes'] = dict(period='2026-12', level=4, highest=3, duration=900, first=[1, 2, 3], roster=[1],
                                                        none=[], order={}, run=True)
        for map_id in (473, 476, 481):
            with self.subTest(map=map_id):
                o = self.session('save_%d' % map_id, map_id, old)
                home = T.game.HOME_MAP[o.pr.d['pilot']['factionId']]
                st = T.game.TEMPLATE.station(home)
                k = o.pr.d['position']
                self.assertEqual((int(k['mapId']), k['x'], k['y']), (home, st['posX'], st['posY']))
                self.assertEqual(int(o.w.map_id), home)
                o.stop()

    def test_a_save_on_another_map_stays_there(self):
        o = self.session('other', 13)
        self.assertEqual((int(o.w.map_id), int(o.pr.d['position']['mapId'])), (13, 13))

    def test_no_portal_window_or_event_leads_there(self):
        o = self.session('x1')
        self.assertEqual(int(o.w.map_id), 5)
        self.assertFalse([g for g in o.w.gates if g.get('designId') == 300 or int(g.get('target') or 0) in H.CLOSED_MAPS])
        self.assertFalse([f for n, f in o.sock.msgs if n == 'JumpgateCreateCommand' and f['designId'] == 300])
        ui = next(f for n, f in o.sock.msgs if n == 'UILayoutCommand')
        items = [it for b in ui['featureBars'] for it in b['featureBarItems'] if it['itemId'] == 'expedition']
        self.assertFalse([it for it in items if it['visible']])
        self.assertNotIn('Expedition', {m['type'] for m in CAL.event_cmd(time.time())[1]['activeCommands']})
        i = o.mark()
        for name in ('ExpeditionInfoRequest', 'ExpeditionBackRequest', 'ExpeditionBuyTicketRequest', 'ExpeditionShipListRequest'):
            o.req(name)                                      # an old window's button: no answer, no error
        self.assertFalse([n for n, f in o.sock.msgs[i:] if n.startswith('Expedition')])

    def test_the_permit_keys_and_packages_are_not_sold(self):
        m = self.session('shop').s.shop
        sold = {it['lootId'] for c in m.lists for it in m.shop_list(c)[1]['itemList']}
        self.assertGreater(len(sold), 100)
        self.assertEqual([x for x in sold if 'dse' in x or 'echo-key' in x], [])
        u = m.p.d['pilot']['uridium']
        for loot in ('resource_key_access-dse', 'resource_echo-key-red', 'package_event-deal-dse-key-r-s'):
            m.buy(loot, 1, 'extras', 'extras')
            self.assertEqual((m.p.resource(loot), m.p.d['pilot']['uridium']), (0, u), loot)

    def test_no_quest_is_played_only_there(self):
        closed = {str(m) for m in H.CLOSED_MAPS}
        for what, quests in (('season', SE.MISSIONS), ('galaxy trek', GTR.QUEST_BY_ID)):
            for q, d in quests.items():
                self.assertFalse(quest_maps(d['definition']['rootCase']) & closed, (what, q))

    def test_return_pass_draws_a_list_with_a_removed_quest_again(self):
        CAL.configure(['x', '--event=' + RP.EVENT])
        self.addCleanup(CAL.configure, ['x', '--event=none'])
        pr = T.new_profile('dse_return')
        r = RP.ReturnPass(pr, T.shop(pr), lambda s: None)
        r.ensure()
        old = 10 ** 6 + OLD_QUEST                    # the Return Pass's ids
        r.st['daily'][0] = old
        r.st['done'].append(old)
        weekly = list(r.st['weekly'])
        r.ensure()
        self.assertTrue(r.st['daily'] and all(q in RP.MISSIONS for q in r.st['daily'] + r.st['done']), r.st)
        self.assertEqual(r.st['weekly'], weekly)

    def test_season_event_before_the_list_is_drawn_again(self):
        pr = T.new_profile('dse_season')
        s = SE.Season(pr, lambda *a: None)
        s.ensure()
        s.st['daily'][0] = OLD_QUEST
        s.event('monthly_general')                   # the login sends events before ensure()
        s.ensure()
        self.assertNotIn(OLD_QUEST, s.missions())

    def test_auto_mode_ends_on_a_saved_gate_list_with_echoes(self):
        o = self.session('pilot')
        pilot = next(x for x in o.s.extra.systems if type(x).__name__ == 'Pilot')
        self.assertNotIn('echoes', [g['key'] for g in pilot.act.gates_catalog()])
        C.save(pilot.cfg_path, dict(C.load(pilot.cfg_path), enabled=True, mode='gate', gates=dict(keys=['echoes'], then='stop')))
        end = time.time() + 15
        while time.time() < end and (pilot.cfg['enabled'] or not pilot.stats['stop_reason']):
            pilot.tick(time.time())
            time.sleep(0.05)
        self.assertEqual((pilot.cfg['enabled'], pilot.stats['stop_reason']), (False, 'gate_none'))

    def test_data_names_no_dse_map(self):
        data = ROOT / 'server' / 'data'
        self.assertFalse({str(m) for m in H.CLOSED_MAPS} & set(json.loads((data / 'map_layout.json').read_text(encoding='utf-8'))['maps']))


if __name__ == '__main__':
    unittest.main()
