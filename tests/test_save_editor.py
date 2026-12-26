"""The panel's character editor (server/panel/save_editor.py through saves.Saves).

Edits go to a draft (edit_base.json) through the game's own hangar and reward code; Save backs the profile up and writes the draft,
Discard drops it. A save that is in the game is read-only, and a draft goes stale once the profile changes underneath it.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import saves as SAV  # noqa: E402


class Cfg(dict):
    def update(self, d):
        super().update(d)


class SaveEditorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='oo_editor_')
        cls.k = SAV.Saves(Cfg(backup_count=5), root=os.path.join(cls.tmp, 'slots'), trash=os.path.join(cls.tmp, 'trash'),
                             legacy=os.path.join(cls.tmp, 'profile.json'))
        cls.base = cls.k.create('Editor', 'EditorPilot', 2, credits=1000)
        with open(cls.k.profile(cls.base), encoding='utf8') as fh:
            cls.seed = fh.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.k.in_use = lambda slot: False
        self.k.editor_discard(self.base)
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            fh.write(self.seed)

    def profile(self):
        with open(self.k.profile(self.base), encoding='utf8') as fh:
            return json.load(fh)

    def test_pet_heat_slots(self):
        """HEAT slots open in the editor as with uridium in the game (wiki: 7, none come with the level), for lasers and shield generators only."""
        laser, gear = 'equipment_weapon_laser_lf-px01', 'equipment_petgear_g-al1'
        v = self.k.editor_apply(self.base, [{'operation': 'pet', 'give': True, 'level': 20},
                                            {'operation': 'give', 'items': [[laser, 1], [gear, 1]]}])
        self.assertEqual((v['pet']['slot']['heat'], v['pet']['max_slots']['heat']), (0, 7))
        v = self.k.editor_apply(self.base, [{'operation': 'pet', 'slot': {'heat': 2}}])
        self.assertEqual(v['pet']['slot']['heat'], 2)
        self.assertFalse(v['pet']['heat_unlocked'])                   # a cold P.E.T.: the slots work from HEAT level 4
        ship = next(g for g in v['ships'] if g['active'])['id']
        ids = {e['lootId']: e['id'] for e in v['inventory']}
        equip = {'operation': 'carry', 'direction': 'equip', 'ship': ship, 'config': 1, 'target': 'pet', 'set': 'heat'}
        v = self.k.editor_apply(self.base, [dict(equip, item=ids[laser])])
        heat = next(g for g in v['ships'] if g['active'])['pet']['1']['heat']
        self.assertEqual((heat['capacity'], [e['id'] for e in heat['items']]), (2, [ids[laser]]))
        v = self.k.editor_apply(self.base, [dict(equip, item=ids[gear]), {'operation': 'pet', 'slot': {'heat': 99}}])
        heat = next(g for g in v['ships'] if g['active'])['pet']['1']['heat']
        self.assertEqual((heat['capacity'], len(heat['items'])), (7, 1))      # the gear did not go into a HEAT slot; at most 7

    def test_open_without_changes_makes_no_draft(self):
        v = self.k.editor_open(self.base)
        self.assertNotIn('diff', v)
        self.assertFalse(v['read_only'])
        self.assertFalse(os.path.exists(self.k.draft(self.base)))
        self.assertEqual(v['pilot']['credits'], 1000)
        self.assertTrue(any(g['active'] for g in v['ships']))

    def test_edits_stay_in_the_draft_until_saved(self):
        v = self.k.editor_apply(self.base, [{'operation': 'pilot', 'credits': 5555, 'level': 10},
                                            {'operation': 'give', 'items': [['ship_goliath', 1], ['equipment_weapon_laser_lf-3', 2]]},
                                            {'operation': 'ammunition', 'counts': {'ammunition_laser_ucb-100': 777}}])
        self.assertEqual(v['pilot']['credits'], 5555)
        self.assertEqual(v['pilot']['level'], 10)
        self.assertEqual(v['diff']['added'].get('ship_goliath'), 1)
        self.assertEqual(next(a for a in v['diff']['counts'] if a[0] == 'ammunition_laser_ucb-100')[2], 777)
        self.assertTrue(self.k.summary(self.base)['draft'])
        self.assertEqual(self.profile()['pilot']['credits'], 1000)          # the save itself is untouched
        safety = self.k.editor_commit(self.base)
        self.assertTrue(safety.startswith('before_'))
        p = self.profile()
        self.assertEqual(p['pilot']['credits'], 5555)
        self.assertIn('ship_goliath', [s['lootId'] for s in p['ships'].values()])
        self.assertFalse(os.path.exists(self.k.draft(self.base)))
        self.assertFalse(self.k.summary(self.base)['draft'])

    def test_equip_and_unequip_follow_the_game(self):
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['equipment_weapon_laser_lf-4', 1]]}])
        ship = next(g for g in v['ships'] if g['active'])
        cfg = ship['configs'][ship['active_config']]['laser']['items']
        lf4 = next((e for e in cfg if e['lootId'] == 'equipment_weapon_laser_lf-4'), None) or \
            next(e for e in v['inventory'] if e['lootId'] == 'equipment_weapon_laser_lf-4')
        v = self.k.editor_apply(self.base, [{'operation': 'carry', 'direction': 'kick', 'target': 'ship', 'ship': ship['id'],
                                             'config': int(ship['active_config']), 'item': lf4['id']}])
        self.assertIn(lf4['id'], [e['id'] for e in v['inventory']])
        v = self.k.editor_apply(self.base, [{'operation': 'item_level', 'item': lf4['id'], 'upgrade': 5},
                                            {'operation': 'carry', 'direction': 'equip', 'target': 'ship', 'ship': ship['id'],
                                             'config': int(ship['active_config']), 'item': lf4['id']}])
        ship = next(g for g in v['ships'] if g['active'])
        took = [e for e in ship['configs'][ship['active_config']]['laser']['items'] if e['id'] == lf4['id']]
        self.assertEqual(took[0].get('upgrade'), 5)
        # an equipped item can't be deleted: the operation is refused and the draft keeps its last good state
        with self.assertRaises(SAV.SaveError):
            self.k.editor_apply(self.base, [{'operation': 'delete', 'items': [lf4['id']]}])

    def test_grant_and_equip_into_another_ship(self):
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['ship_goliath', 1]]}])
        gol = next(g for g in v['ships'] if g['lootId'] == 'ship_goliath')
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['equipment_weapon_laser_lf-3', 20]],
                                             'equip': {'target': 'ship', 'ship': gol['id'], 'config': 2}}])
        gol = next(g for g in v['ships'] if g['lootId'] == 'ship_goliath')
        lasers = gol['configs']['2']['laser']
        self.assertEqual(len(lasers['items']), lasers['capacity'])     # filled up to the ship's slots, the rest waits in inventory
        self.assertEqual(sum(e['lootId'] == 'equipment_weapon_laser_lf-3' and not e.get('configs') for e in v['inventory']),
                         20 - lasers['capacity'])     # free ones (equipped items are listed too, tagged with configs)
        with self.assertRaises(SAV.SaveError):                      # one of each ship, as in the game
            self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['ship_goliath', 1]]}])

    def test_discard_and_stale_draft(self):
        self.k.editor_apply(self.base, [{'operation': 'pilot', 'uridium': 42}])
        self.k.editor_discard(self.base)
        self.assertNotIn('diff', self.k.editor_open(self.base))
        self.k.editor_apply(self.base, [{'operation': 'pilot', 'uridium': 43}])
        time.sleep(0.02)
        p = self.profile()                                              # the game saved meanwhile
        p['pilot']['honourPoints'] = 9
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        v = self.k.editor_open(self.base)
        self.assertTrue(v['discarded'])
        self.assertEqual(v['pilot']['honor'], 9)
        self.assertFalse(os.path.exists(self.k.draft(self.base)))

    def test_stale_draft_is_not_silently_replaced_on_apply(self):
        """Player report 2026-11-02: a design added in the draft, then the save changed: the next click silently started a new draft without
        the design -> "The game didn't allow this: eqt_error_generic", and the design never reached the game."""
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['ship_goliath', 1], ['ship_goliath_design_amber', 1]]}])
        gol = next(g for g in v['ships'] if g['lootId'] == 'ship_goliath')
        self.assertIn('ship_goliath_design_amber', gol['designs'])
        time.sleep(0.02)
        p = self.profile()                                              # the game saved meanwhile
        p['pilot']['honourPoints'] = 7
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        v = self.k.editor_apply(self.base, [{'operation': 'design', 'ship': gol['id'], 'lootId': 'ship_goliath_design_amber'}])
        self.assertTrue(v['discarded'])                                  # no error: the fresh save's view and a notice
        self.assertEqual(v['pilot']['honor'], 7)
        self.assertFalse(os.path.exists(self.k.draft(self.base)))
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['ship_goliath', 1], ['ship_goliath_design_amber', 1]]}])
        gol = next(g for g in v['ships'] if g['lootId'] == 'ship_goliath')
        v = self.k.editor_apply(self.base, [{'operation': 'design', 'ship': gol['id'], 'lootId': 'ship_goliath_design_amber'}])
        self.assertFalse(v['discarded'])
        self.assertEqual(next(g for g in v['ships'] if g['id'] == gol['id'])['appearance'], 'ship_goliath_design_amber')

    def test_random_attributes_and_charges_are_editable(self):
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['equipment_shipupgrade_dmg-xa01', 1], ['equipment_weapon_cannon_c-helios', 1],
                                                                         ['equipment_core_ax-10', 1], ['equipment_extra_cpu_jp-01', 1]]}])
        ids = {e['lootId']: e for e in v['inventory']}
        for g in v['ships']:                                          # the reward path may have fitted it into an empty slot
            for c in g['configs'].values():
                ids.update({e['lootId']: e for y in c.values() for e in y['items']})
        mod, top, qfc = (ids[l] for l in ('equipment_shipupgrade_dmg-xa01', 'equipment_weapon_cannon_c-helios', 'equipment_core_ax-10'))
        self.assertEqual(v['pools']['equipment_shipupgrade_dmg-xa01']['unit'], 'fraction')
        v = self.k.editor_apply(self.base, [
            {'operation': 'rng', 'item': mod['id'], 'attribute': [['damage', 0.2], ['speed', 0.05]], 'ships': ['ship_goliath', 'ship_sentinel'], 'right': 2},
            {'operation': 'rng', 'item': top['id'], 'attribute': [['cannon_damage_thermal', 9.5]], 'star': 5, 'right': 1},
            {'operation': 'rng', 'item': qfc['id'], 'attribute': [['damage', 20], ['hitchance_laser', 5]], 'ship': 'ship_sentinel', 'level': 12},
            {'operation': 'cpu_charges', 'lootId': 'equipment_extra_cpu_jp-01', 'right': 99}])
        p = json.load(open(self.k.draft(self.base), encoding='utf8'))
        self.assertEqual(p['unstable'][str(mod['id'])]['attribute'], [['damage', 0.2], ['speed', 0.05]])
        self.assertEqual(p['unstable'][str(mod['id'])]['ships'], ['ship_goliath', 'ship_sentinel'])
        self.assertEqual((p['particle'][str(top['id'])]['star'], p['particle'][str(top['id'])]['right']), (5, 1))
        self.assertEqual((p['qfc'][str(qfc['id'])]['ship'], p['qfc'][str(qfc['id'])]['level']), ('ship_sentinel', 12))
        self.assertEqual(v['rights']['equipment_extra_cpu_jp-01'][0], 99)
        self.assertIn('equipment_shipupgrade_dmg-xa01', v['diff']['added'])      # new in the draft: counted in the added ones
        with self.assertRaises(SAV.SaveError):                      # an attribute that is not in the cannon's pool
            self.k.editor_apply(self.base, [{'operation': 'rng', 'item': top['id'], 'attribute': [['damage', 5]]}])

    def edit(self, *ops):
        """The change summary of these operations, each made alone on the untouched save."""
        self.k.editor_discard(self.base)
        return self.k.editor_apply(self.base, list(ops))['diff']

    def test_drone_damage_is_shown_and_repaired(self):
        """The game's drone damage (setting drone_damage) in the Drones tab; a repair in the editor is free and keeps the level."""
        self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['drone_iris', 1]]}])
        self.k.editor_commit(self.base)
        d = self.profile()
        d['drones'][-1].update(damage=96, level=3)
        with open(self.k.profile(self.base), 'w', encoding='utf8') as fh:
            json.dump(d, fh)
        shown = self.k.editor_open(self.base)['drones'][-1]
        self.assertEqual((shown['damage'], shown['level']), (96, 3))
        v = self.k.editor_apply(self.base, [{'operation': 'drone', 'drone': shown['id'], 'repair': True}])
        self.assertEqual((v['drones'][-1]['damage'], v['drones'][-1]['level'], v['diff']['levels']), (0, 3, ['drone_iris']))

    def test_ship_designs_and_looks_count_as_changes(self):
        """PR #67: with a design added or a look chosen the panel said "0 changes" and Save stayed off."""
        ship, design = 'ship_goliath', 'ship_goliath_design_amber'
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [[ship, 1]]}])
        sid = next(g['id'] for g in v['ships'] if g['lootId'] == ship)
        self.k.editor_commit(self.base)
        f = self.edit({'operation': 'give', 'items': [[design, 1]]})
        self.assertEqual((f['added'], f['number']), ({design: 1}, 1))
        f = self.edit({'operation': 'give', 'items': [[design, 1]]}, {'operation': 'design', 'ship': sid, 'lootId': design})
        self.assertEqual((f['fields'], f['number']), ([['look', ship, design]], 2))
        self.k.editor_commit(self.base)
        self.assertEqual(self.profile()['ships'][sid]['design'], design)

    def test_the_smart_bomb_button_is_not_an_ammo(self):
        """The Smart Bomb uses 10 ACM-01 mines and 100 Xenomit (wiki SMB-01): 'ammunition_mine_smb-01' is only its button, so there is no
        such mine to see, set or give, also with a stock from an older version. The Insta-Shield's button is its CPU."""
        smb = 'ammunition_mine_smb-01'
        p = self.profile()
        p['ammunition'][smb] = 500
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        ammo = [a[0] for a in self.k.editor_open(self.base)['ammunition']]
        self.assertNotIn(smb, ammo)
        self.assertIn('ammunition_mine_acm-01', ammo)
        catalog = [i[0] for i in self.k.editor_catalog()['items']]
        self.assertNotIn(smb, catalog)
        for loot in ('ammunition_mine_acm-01', 'equipment_extra_cpu_smb-01', 'equipment_extra_cpu_ish-01'):
            self.assertIn(loot, catalog)
        for op in ({'operation': 'ammunition', 'counts': {smb: 5}}, {'operation': 'give', 'items': [[smb, 5]]}):
            with self.subTest(op['operation']), self.assertRaises(SAV.SaveError):
                self.k.editor_apply(self.base, [op])

    def test_fill_drones(self):
        """One laser on every empty drone slot of a config: owned copies first (most upgraded), then new ones; what is fitted stays."""
        laser, shield = 'equipment_weapon_laser_lf-3', 'equipment_generator_shield_sg3n-b02'
        self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['drone_iris', 2], ['drone_flax', 1], [shield, 1], [laser, 2]]}])
        self.k.editor_commit(self.base)
        p = self.profile()
        sid, drones = p['active_ship'], [d['uid'] for d in p['drones']]
        for c in p['ships'][sid].get('drone_config', {}).values():
            c.clear()
        lasers = [int(i) for i, l in p['items'].items() if l == laser]
        p.setdefault('upgrade_level', {})[str(lasers[-1])] = 5
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        own = next(int(i) for i, l in p['items'].items() if l == shield)
        fill = {'operation': 'fill_drones', 'ship': sid, 'config': 2, 'lootId': laser}
        v = self.k.editor_apply(self.base, [{'operation': 'carry', 'ship': sid, 'config': 2, 'item': own, 'direction': 'equip', 'target': 'drone',
                                             'drone': drones[0]}, fill])
        ship = next(g for g in v['ships'] if g['id'] == sid)
        fitted = {d['id']: ship['drones']['2'][str(d['id'])]['items'] for d in v['drones']}
        self.assertTrue(all(len(fitted[d['id']]) == d['capacity'] for d in v['drones']))
        ids = [e['id'] for d in v['drones'] for e in fitted[d['id']]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[:2], [own, lasers[-1]])
        self.assertEqual({e['lootId'] for es in fitted.values() for e in es if e['id'] != own}, {laser})
        note = v['notes'][-1]
        self.assertEqual((note['kind'], note['done']), ('fill_drones', len(ids) - 1))
        self.assertLess(note['made'], note['done'])
        self.assertFalse(any(ship['drones']['1'].get(str(u), {}).get('items') for u in drones))       # the other config stays as it was
        self.assertEqual(self.k.editor_apply(self.base, [fill])['notes'][-1]['done'], 0)                 # no empty slot left
        for bad in ('equipment_generator_speed_g3n-7900', 'equipment_extra_cpu_alb-x', 'equipment_weapon_laser_lf-p01', 'x_unknown'):
            with self.subTest(bad), self.assertRaises(Exception):
                self.k.editor_apply(self.base, [dict(fill, config=1, lootId=bad)])

    def test_every_other_operation_counts_as_a_change(self):
        """Changes without a value to show are counted too: the panel can save only when the number is not 0."""
        p = self.profile()
        sid = p['active_ship']
        p.update(key_bindings=[], tips_shown=[1], ui={'featureBars': [], 'moved': 1}, settings={'x': 1}, logbook=[{'info': 'old'}])
        p.setdefault('quests', {})['active'] = {'1': {}}
        p['position']['x'] += 500
        p['ship']['hitPoints'] = p['ship']['hitMax']
        p['ship']['shield'] = 0
        p['ship']['shieldMax'] = 1000
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        self.assertEqual(self.edit({'operation': 'ammunition', 'counts': {}})['number'], 0)      # nothing changed: nothing counted
        config = 1 if p['ships'][sid]['active_config'] == 2 else 2
        for key, op in (('favorite', {'operation': 'favorite', 'ship': sid, 'favorite': True}),
                        ('config', {'operation': 'config', 'ship': sid, 'config': config}),
                        ('position', {'operation': 'home_base'}),
                        ('key_bindings', {'operation': 'keybinds'}),
                        ('hints', {'operation': 'reset', 'sections': ['hints']}),
                        ('ui', {'operation': 'reset', 'sections': ['ui']}),
                        ('game_settings', {'operation': 'reset', 'sections': ['game_settings']}),
                        ('active_quests', {'operation': 'reset', 'sections': ['active_quests']}),
                        ('history', {'operation': 'reset', 'sections': ['history']})):
            with self.subTest(key):
                f = self.edit(op)
                self.assertEqual((f['other'], f['number']), ([key], 1))
        self.assertEqual([x[0] for x in self.edit({'operation': 'repair'})['fields']], ['shield'])
        self.edit({'operation': 'keybinds'})
        self.k.editor_commit(self.base)
        self.assertTrue(self.profile()['key_bindings'])

    def test_titles(self):
        """The Titles tab: permanent titles, the one over the ship and the 18 transferable ones; every step counts as a change."""
        gold, shown = 'title_achievement_event_solarclash-2012-completegold-3', self.k.editor_titles()
        self.assertEqual((shown['titles'][gold]['colour'], shown['default_colour']), ('aaaa00', 'ffff00'))
        v = self.k.editor_open(self.base)
        self.assertEqual((v['titles']['worn'], v['titles']['owned'], len(v['titles']['stealable'])), (None, [], 18))
        self.assertEqual({x['holder'] for x in v['titles']['stealable']}, {None})
        for op in ({'operation': 'title', 'title': gold}, {'operation': 'title', 'title': 'title_1'}, {'operation': 'titles', 'give': ['title_1']},
                   {'operation': 'titles', 'give': ['title_no_such']}, {'operation': 'hold_title', 'title': gold, 'hold': True}):
            with self.subTest(op), self.assertRaises(SAV.SaveError):
                self.k.editor_apply(self.base, [op])
        self.assertEqual((self.edit({'operation': 'titles', 'give': [gold]})['titles']), [[gold, True]])
        f = self.edit({'operation': 'titles', 'give': [gold]}, {'operation': 'title', 'title': gold})
        self.assertEqual((f['fields'], f['number']), ([['title', None, gold]], 2))
        # an event title is not in the achievement table: its id is resolved again when the save is read
        v = self.k.editor_apply(self.base, [{'operation': 'titles', 'give': ['title_222']}, {'operation': 'title', 'title': 'title_222'}])
        self.assertEqual((v['titles']['worn'], v['titles']['owned']), ('title_222', [gold, 'title_222']))
        # a transferable title is put on when taken; giving it up brings the old one back
        v = self.k.editor_apply(self.base, [{'operation': 'hold_title', 'title': 'title_5', 'hold': True}])
        row = next(x for x in v['titles']['stealable'] if x['key'] == 'title_5')
        self.assertEqual((v['titles']['worn'], row['holder']), ('title_5', 'me'))
        self.assertIn(['title_5', True], v['diff']['titles'])
        self.k.editor_commit(self.base)
        d = self.profile()
        self.assertEqual((d['achievements']['title'], d['stealable_titles']['5']['owner'], d['stealable_titles']['5']['host']), (5, 'player', True))
        v = self.k.editor_apply(self.base, [{'operation': 'hold_title', 'title': 'title_5', 'hold': False}])
        row = next(x for x in v['titles']['stealable'] if x['key'] == 'title_5')
        self.assertEqual((v['titles']['worn'], row['holder']), ('title_222', 'npc'))
        self.assertTrue(row['name'] and row['map'])
        v = self.k.editor_apply(self.base, [{'operation': 'titles', 'remove': ['title_222']}])
        self.assertEqual((v['titles']['worn'], v['titles']['owned']), (None, [gold]))

    def test_levels_and_undrawn_attributes_count_as_changes(self):
        gear, cannon = 'equipment_petgear_g-al1', 'equipment_weapon_cannon_c-helios'
        self.k.editor_apply(self.base, [{'operation': 'give', 'items': [[gear, 1], [cannon, 1]]}])
        self.k.editor_commit(self.base)
        p = self.profile()
        p.pop('particle', None)                                         # an item whose attributes were never drawn
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        item = {l: i for i, l in p['items'].items()}
        self.assertIn(gear, self.edit({'operation': 'item_level', 'item': item[gear], 'level': 3})['levels'])
        self.assertIn(cannon, self.edit({'operation': 'rng', 'item': item[cannon], 'right': 1})['levels'])

    def test_pilot_sheet_follows_the_skill_tree(self):
        """Pilot sheet: levels through the game's prerequisites, points given as if converted from log disks (skill_tree.py, the client's skilltree.xml)."""
        skill = lambda v, sid: next(k for k in v['skills']['tree'] if k['id'] == sid)
        do = lambda **o: self.k.editor_apply(self.base, [dict({'operation': 'skills'}, **o)])
        v = self.k.editor_open(self.base)
        self.assertEqual((v['skills']['spent'], v['skills']['cap'], v['skills']['next_price']), (0, 50, 30))
        self.assertTrue(skill(v, '18a')['open'])
        self.assertFalse(skill(v, '13')['open'])                        # Engineering: 1 point in Detonation I, Tactics or Ship Hull I
        with self.assertRaises(SAV.SaveError):
            do(levels={'13': 1})
        hp = lambda v: next(g for g in v['ships'] if g['active'])['value']['hp']
        before = hp(v)
        v = do(levels={'18a': 2})                                       # Ship Hull I: 5,000 and 10,000 HP
        self.assertEqual(hp(v) - before, 10000)
        self.assertEqual((v['skills']['points'], v['skills']['converted'], v['skills']['next_price']), (0, 2, 36))
        self.assertEqual((v['diff']['skills'], v['diff']['number']), ([['18a', 0, 2]], 1))
        v = do(levels={'13': 5})
        self.assertEqual(v['skills']['spent'], 7)
        v = do(levels={'18a': 0})                                       # Engineering no longer meets its prerequisite
        self.assertEqual(v['notes'], [{'kind': 'skills', 'dropped': ['13']}])
        self.assertEqual((v['skills']['spent'], v['skills']['points'], v['skills']['converted']), (0, 7, 7))
        v = do(levels={'2': 5})                                         # unspent points go first
        self.assertEqual((v['skills']['points'], v['skills']['converted']), (2, 7))
        v = do(points=999, log_disks=1234, resets=2)
        self.assertEqual((v['skills']['points'], v['skills']['converted'], v['skills']['next_price']), (45, 50, -1))      # 50 in total
        self.assertEqual((v['skills']['log_disks'], v['skills']['reset_price']), (1234, 4000))
        self.assertEqual({f[0] for f in v['diff']['fields']}, {'skill_points', 'log_disks', 'skill_resets'})
        self.k.editor_commit(self.base)
        p = self.profile()
        self.assertEqual((p['skills']['level'], p['gates']['log_disk']), ({'2': 5}, 1234))

    def test_pilot_points_cap_is_the_saves_own_setting(self):
        every = {k['id']: len(k['values']) for k in self.k.editor_open(self.base)['skills']['tree']}
        path = self.k.settings(self.base)
        with open(path, encoding='utf8') as fh:
            old = fh.read()
        try:
            with self.assertRaises(SAV.SaveError):                      # 95 levels in the tree, 50 points in the game
                self.k.editor_apply(self.base, [{'operation': 'skills', 'levels': every}])
            with open(path, 'w', encoding='utf8') as fh:
                json.dump({'skill_points_max': 100}, fh)
            v = self.k.editor_apply(self.base, [{'operation': 'skills', 'levels': every}])
            self.assertEqual((v['skills']['spent'], v['skills']['cap']), (95, 100))
        finally:
            with open(path, 'w', encoding='utf8') as fh:
                fh.write(old)

    def test_a_number_of_items_gets_the_same_upgrade_level(self):
        """The Edit item window: how many items of a kind should be at a level; the missing ones are added only when asked for."""
        loot = 'equipment_weapon_laser_lf-4'
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [[loot, 6]]}])
        ids = sorted(e['id'] for e in v['inventory'] if e['lootId'] == loot)
        n = len(ids)
        levels = lambda v: {e['id']: e.get('upgrade', 0) for e in v['inventory'] if e['lootId'] == loot}
        others = {e['id']: e.get('upgrade', 0) for e in v['inventory'] if e['lootId'] != loot}
        self.k.editor_apply(self.base, [{'operation': 'item_level', 'item': ids[0], 'upgrade': 12},
                                        {'operation': 'item_level', 'item': ids[1], 'upgrade': 5}])
        op = {'operation': 'level_count', 'item': ids[-1], 'upgrade': 5}
        v = self.k.editor_apply(self.base, [dict(op, count=3)])          # the edited one, the one already at +5 and one more; not the +12 one
        self.assertEqual(levels(v), dict.fromkeys(ids, 0) | {ids[0]: 12, ids[1]: 5, ids[2]: 5, ids[-1]: 5})
        self.assertEqual(v['notes'], [{'kind': 'level_many', 'count': 2}])
        v = self.k.editor_apply(self.base, [dict(op, count=n + 4)])      # more than there are, without add: only those change
        self.assertEqual(levels(v), dict.fromkeys(ids, 5))
        v = self.k.editor_apply(self.base, [dict(op, count=n + 4, upgrade=7, add=True)])
        self.assertEqual(sorted(levels(v).values()), [7] * (n + 4))
        self.assertEqual(v['notes'][-1], {'kind': 'duplicate', 'made': 4, 'fitted': 0})
        self.assertEqual({e['id']: e.get('upgrade', 0) for e in v['inventory'] if e['lootId'] != loot}, others)
        v = self.k.editor_apply(self.base, [dict(op, count=2, upgrade=0)])
        self.assertEqual(sorted(levels(v).values()), [0] * 2 + [7] * (n + 2))
        with self.assertRaises(SAV.SaveError):
            self.k.editor_apply(self.base, [dict(op, item=10 ** 9, count=2)])

    def test_reset_clan_battle_stations(self):
        """Maintenance > Clan Battle Stations (player request: stale station records were hard to recover from): the stations on the pilot's
        map or all of them become empty asteroids; the player's modules come back to the inventory as they were, other owners' wait in
        cbs.pending (cbs.Cbs.give_back), the rival's built-in modules go with its station."""
        import cbs as CBS
        here, other, rival, race, quiet = 1, 2, 3, 4, 5                  # asteroids 1 and 2 are on different maps (data/cbs.json)
        self.assertNotEqual(CBS.ASTEROIDS[here]['map'], CBS.ASTEROIDS[other]['map'])
        me = 'editorpilot'
        mod = lambda hp=1000: {'loot': 'module_hulm-1', 'level': 2, 'hp': hp, 'shield': 10}
        p = self.profile()
        p['position']['mapId'] = CBS.ASTEROIDS[here]['map']
        p['cbs'] = {'order': 2, 'modules': {'157500001': mod(), '157500002': mod(500)}, 'asteroids': {
            # single player: the slots point at the modules in cbs.modules
            str(here): {'state': 'built', 'slots': {'0': {'iid': 157500001}, '2': {'iid': 157500002}}, 'build_end': 1,
                        'deflector': {'on': True, 'sec': 3600, 'closed_until': 0, 'last': 1}, 'version': 4},
            # shared record: the modules sit in the slots with their owners
            str(other): {'state': 'building', 'clan': 77, 'build_end': 9e9, 'slots': {
                '0': {'iid': 158500001, 'module': mod(), 'owner': me}, '3': {'iid': 158500002, 'module': mod(), 'owner': 'friend'},
                '4': {'iid': 158500003, 'module': mod(), 'owner': '@klan:9'}}},
            str(rival): {'state': 'built', 'owner': 'rival', 'rival': 'Nemesis', 'rival_round': 2,
                         'slots': {'0': {'loot': 'module_hulm-1', 'level': 1, 'hp': 5, 'shield': 0, 'maximum': 9}}},
            str(race): {'state': 'vacant', 'slots': {}, 'race': {'9': {'modules': [mod(), mod()], 't': 1}}},
            str(quiet): {'state': 'vacant', 'slots': {}, 'rival': 'Nemesis', 'rival_progress': 0.4}},    # the game's normal state: not listed
            'unknown_asteroids': {'24': {'state': 'built', 'slots': {}}}}
        with open(self.k.profile(self.base), 'w', encoding='utf8', newline='\n') as fh:
            json.dump(p, fh)
        listed = {x['key']: x for x in self.k.editor_open(self.base)['cbs_stations']}
        self.assertEqual(set(listed), {str(here), str(other), str(rival), str(race), 'unknown:24'})
        self.assertEqual((listed[str(here)]['owner'], listed[str(here)]['modules'], listed[str(here)]['deflector']), ('own', 2, True))
        self.assertEqual((listed[str(other)]['owner'], listed[str(other)]['clan']), ('clan', 77))
        self.assertEqual((listed[str(rival)]['owner'], listed[str(rival)]['clan']), ('rival', 'Nemesis'))
        self.assertEqual((listed[str(race)]['race'], listed[str(race)]['owner']), (2, ''))     # nobody's station yet, not the player's
        # the stations on the pilot's map only
        v = self.k.editor_apply(self.base, [{'operation': 'reset_cbs', 'stations': [x for x, s in listed.items() if s['map'] == p['position']['mapId']]}])
        self.assertEqual(v['notes'], [{'kind': 'reset_cbs', 'stations': 1, 'modules': 2, 'pending': 0}])
        self.assertEqual((v['diff']['other'], v['diff']['number']), (['cbs_stations'], 1))     # Save is enabled
        self.assertNotIn(str(here), {x['key'] for x in v['cbs_stations']})
        self.assertEqual(sum(len(x['ids']) for x in v['cbs_modules']), 2)               # both are free in the inventory again
        self.assertEqual(self.profile()['cbs']['asteroids'][str(here)]['state'], 'built')    # only the draft changed (Cancel = undo)
        # everything
        v = self.k.editor_apply(self.base, [{'operation': 'reset_cbs', 'stations': [x['key'] for x in v['cbs_stations']]}])
        self.assertEqual(v['notes'], [{'kind': 'reset_cbs', 'stations': 4, 'modules': 1, 'pending': 4}])
        self.assertEqual(v['cbs_stations'], [])
        safety = self.k.editor_commit(self.base)
        self.assertTrue(safety.startswith('before_'))                                    # the state before the reset is backed up
        st = self.profile()['cbs']
        for aid in (here, other, rival, race):
            self.assertEqual((st['asteroids'][str(aid)]['state'], st['asteroids'][str(aid)]['slots']), ('vacant', {}))
            self.assertNotIn('race', st['asteroids'][str(aid)])
        self.assertNotIn('deflector', st['asteroids'][str(here)])
        self.assertEqual(st['asteroids'][str(rival)]['rival_round'], 3)                  # a new rival next time, as after its destruction
        self.assertEqual(st['asteroids'][str(quiet)]['rival_progress'], 0.4)             # not selected: untouched
        self.assertEqual(st['unknown_asteroids'], {})
        self.assertEqual(st['modules']['158500001'], mod())                              # the player's module, not destroyed
        self.assertEqual(list(st['pending']['friend']), ['158500002'])
        self.assertEqual(len(st['pending']['@klan:9']), 3)                               # its slot module and its two race modules

    def test_pet_exact_ep_sets_its_level(self):
        pet = self.k.editor_apply(self.base, [{'operation': 'pet', 'give': True}, {'operation': 'pet', 'level': 2}])['pet']
        need2 = pet['ep']
        need3 = self.k.editor_apply(self.base, [{'operation': 'pet', 'level': 3}])['pet']['ep']
        for ep, want in ((0, (0, 0)), (need2 - 1, (need2 - 1, 1)), (need2 + 123, (need2 + 123, 2)), (need3, (need3, 3)), (-5, (0, 0))):
            pet = self.k.editor_apply(self.base, [{'operation': 'pet', 'ep': ep}])['pet']
            self.assertEqual((pet['ep'], pet['level']), want)
        pet = self.k.editor_apply(self.base, [{'operation': 'pet', 'ep': 10 ** 12}])['pet']      # above the last threshold: kept
        self.assertEqual((pet['ep'], pet['level']), (10 ** 12, pet['max_level']))

    def test_design_on_all_drones_reuses_the_other_configs_copies(self):
        # as in the game, one item can be in both configs of a ship: the second config must not use up the free copies
        design = 'drone_designs_havoc'
        v = self.k.editor_apply(self.base, [{'operation': 'give', 'items': [['drone_iris', 2], [design, 4]]}])
        ship = next(g for g in v['ships'] if g['active'])['id']
        ids = sorted(e['id'] for e in v['inventory'] if e['lootId'] == design)
        self.assertEqual((len(ids), len(v['drones'])), (4, 2))
        # config 1 has the last two, so the free ones come first in the item list
        worn = ids[2:]
        self.k.editor_apply(self.base, [{'operation': 'carry', 'ship': ship, 'config': 1, 'target': 'drone', 'drone': d['id'],
                                         'direction': 'equip', 'item': i} for d, i in zip(v['drones'], worn)])
        v = self.k.editor_apply(self.base, [{'operation': 'design_all', 'lootId': design, 'ship': ship, 'config': 2}])
        self.assertEqual([(n['done'], n['made']) for n in v['notes'] if n['kind'] == 'design_all'], [(2, 0)])
        self.assertEqual({e['id']: e['configs'] for e in v['inventory'] if e['lootId'] == design},
                         {ids[0]: [], ids[1]: [], ids[2]: ['1', '2'], ids[3]: ['1', '2']})

    def test_item_info_for_tooltips(self):
        info = self.k.item_info()
        self.assertIn(['damage', 200, 'n'], info['equipment_weapon_laser_lf-4']['stats'])
        self.assertTrue(info['equipment_weapon_laser_lf-4']['up'])
        self.assertIn('ship_cyborg', info['equipment_shipupgrade_dmg-cht01']['gm'])
        self.assertIn(['hitpoints', 0.1], info['booster_hp-b01']['m'])
        self.assertEqual(info['ship_sentinel']['slot_info']['lasers'], 15)

    def test_save_in_the_game_is_read_only(self):
        self.k.in_use = lambda slot: True
        v = self.k.editor_open(self.base)
        self.assertTrue(v['read_only'])
        with self.assertRaises(SAV.SaveError):
            self.k.editor_apply(self.base, [{'operation': 'pilot', 'credits': 1}])


if __name__ == '__main__':
    unittest.main()
