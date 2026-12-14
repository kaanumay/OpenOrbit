"""Audit 2026-11-22 (P2): World Editor and save management findings.

  - a new alien deleted (or the Aliens section reset) left its rows in the map spawn lists: the server's NPC(tip) raised KeyError
    when that map started;
  - a deleted new quest's id was given to the next new quest: saves that had finished the old one saw the new one as done;
  - a save named after a Windows device (NUL) could not be created (the folder 'nul' cannot exist);
  - zip import read every member into memory however large (zip bomb);
  - a profile that is valid JSON but not an object (hand-edited) broke the whole Saves page.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

if not os.environ.get('OO_SAVE_DIR'):            # direct run: never touch the real save
    _T = tempfile.mkdtemp(prefix='oo_p2_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_T, 'save'), os.path.join(_T, 'logs')
os.environ.pop('OO_WORLD', None)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import game_data as DATA  # noqa: E402
import saves as SAV  # noqa: E402
import worlds as WLD  # noqa: E402


class Cfg(dict):
    def update(self, d):
        super().update(d)


class WorldIntegrity(unittest.TestCase):
    def setUp(self):
        self.did = WLD.create('Audit P2 %d' % id(self))
        base = WLD.raw('npc.json')['types']['84']
        WLD.patch(self.did, 'npc.json', DATA.build_path('types', 'custom_1'), dict(base, name='Copy', model='84'))
        rows = WLD.world_data(self.did, 'npc.json')['maps']['5']['npc'] + [{'tip': 'custom_1', 'count': 3}]
        WLD.patch(self.did, 'npc.json', DATA.build_path('maps', '5', 'npc'), rows)
        self.assertIn('custom_1', [g['tip'] for g in WLD.world_data(self.did, 'npc.json')['maps']['5']['npc']])

    def tips(self):
        d = WLD.world_data(self.did, 'npc.json')
        rows = d['maps']['5']['npc']
        self.assertTrue(all(g['tip'] in d['types'] for g in rows), rows)       # world.NPC: CFG['types'][tip]
        return [g['tip'] for g in rows]

    def test_deleting_new_alien_drops_its_spawn_rows(self):
        WLD.patch(self.did, 'npc.json', DATA.build_path('types', 'custom_1'), {DATA.DELETE: True})
        self.assertNotIn('custom_1', self.tips())
        self.assertIn('84', self.tips())

    def test_section_reset_drops_spawn_rows_of_new_aliens(self):
        WLD.revert(self.did, section='alien_spawns')
        self.assertNotIn('custom_1', self.tips())

    def test_import_drops_rows_of_a_skipped_alien(self):
        data = WLD.export(self.did)
        del data['patches']['npc.json'][DATA.build_path('types', 'custom_1')]['model']     # the filter skips a new alien without a model
        self.did, report = WLD.import_(data)
        self.assertEqual(report['skipped'], 1)
        self.assertNotIn('custom_1', self.tips())

    def test_layout_keeps_only_the_edited_parts(self):
        """The map layout patch is the whole entry: an imported world's other keys reached map_layout.py as they were (obstacles
        [5] -> TypeError on import: the server did not start)."""
        base = WLD.raw('map_layout.json')['maps'].get('5') or {}
        data = {'openorbit_world': 1, 'name': 'Bad layout', 'patches': {'map_layout.json': {
            '/maps/5': {'obstacles': [5], 'mine_fields': 'x', 'safe': [[100, 100, 500]]}}}}
        did, report = WLD.import_(data)
        lay = WLD.world_data(did, 'map_layout.json')['maps']['5']
        self.assertEqual(lay.get('obstacles'), base.get('obstacles'))
        self.assertEqual(lay.get('mine_fields'), base.get('mine_fields'))
        self.assertEqual(lay['safe'], [[100, 100, 500]])
        WLD.patch(did, 'map_layout.json', '/maps/5', {k: v for k, v in lay.items() if k != 'safe'})      # the editor drops an emptied list
        self.assertEqual(WLD.world_data(did, 'map_layout.json')['maps']['5'].get('safe'), None)

    def test_new_quest_id_not_reused_after_delete(self):
        target = [{'type': 'box', 'target': 3}]
        q1 = WLD.new_quest(self.did, 'One', 1, target, [])
        WLD.patch(self.did, 'quest_extras.json', DATA.build_path('quests', q1), {DATA.DELETE: True})
        q2 = WLD.new_quest(self.did, 'Two', 1, target, [])
        self.assertNotEqual(q1, q2)


class SaveFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='oo_p2s_')
        self.k = SAV.Saves(Cfg(backup_count=5), root=os.path.join(self.tmp, 'slots'), trash=os.path.join(self.tmp, 'trash'),
                           legacy=os.path.join(self.tmp, 'profile.json'))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def slot(self, sid, profile):
        os.makedirs(os.path.join(self.tmp, 'slots', sid, 'backups'))
        with open(os.path.join(self.tmp, 'slots', sid, 'profile.json'), 'w', encoding='utf8') as fh:
            fh.write(profile if isinstance(profile, str) else json.dumps(profile))

    def test_device_names_get_a_usable_folder(self):
        for name in ('NUL', 'con', 'Aux', 'COM1', 'lpt9'):
            sid = self.k.new_id(name)
            os.makedirs(os.path.join(self.k.root, sid, 'backups'))
            self.assertTrue(os.path.isdir(os.path.join(self.k.root, sid, 'backups')), sid)

    def test_non_object_profile_does_not_break_the_list(self):
        self.slot('good', {'pilot': {'userName': 'Good'}, 'ship': {}, 'position': {'mapId': 1}})
        self.slot('bad', '[1, 2]')
        out = {x['id']: x for x in self.k.list()}
        self.assertTrue(out['bad']['corrupt'])
        self.assertFalse(out['good']['corrupt'])

    def test_zip_import_skips_huge_members(self):
        prof = {'pilot': {'userName': 'Zip'}, 'ship': {}, 'position': {'mapId': 1}}
        z = os.path.join(self.tmp, 'in.zip')
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
            f.writestr('s/profile.json', json.dumps(prof))
            f.writestr('s/backups/auto_20260101_000000.json', json.dumps(dict(prof, pad='x' * 5000)))
        old = SAV.ZIP_MEMBER_MAX
        SAV.ZIP_MEMBER_MAX = 2000
        try:
            sid = self.k.import_file(z)
            self.assertEqual(self.k.backup_files(sid), [])
            with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
                f.writestr('s/profile.json', json.dumps(dict(prof, pad='x' * 5000)))
            with self.assertRaises(SAV.SaveError):
                self.k.import_file(z)
        finally:
            SAV.ZIP_MEMBER_MAX = old


class EditorWorldLevels(unittest.TestCase):
    """The character editor took the level from the standard EP table: in a world with other thresholds the game (level only grows:
    player_profile.gain) kept a wrong level."""

    def test_level_follows_the_saves_world(self):
        tmp = tempfile.mkdtemp(prefix='oo_p2e_')
        try:
            k = SAV.Saves(Cfg(backup_count=5), root=os.path.join(tmp, 'slots'), trash=os.path.join(tmp, 'trash'),
                          legacy=os.path.join(tmp, 'profile.json'))
            sid = k.create('Levels', 'LevelPilot', 1)
            base = WLD.raw('levels.json')['levels']
            did = WLD.create('Slow levels')
            WLD.patch(did, 'levels.json', '/levels', [n * 2 for _lv, n in base])
            k.set_meta(sid, world=did)
            v = k.editor_apply(sid, [{'operation': 'pilot', 'ep': base[9][1]}])          # standard level 10, level 5-6 at double thresholds
            want = max(lv for lv, n in base if n * 2 <= base[9][1])
            self.assertEqual(v['pilot']['level'], want)
            v = k.editor_apply(sid, [{'operation': 'pilot', 'level': 4}])
            self.assertEqual(v['pilot']['ep'], base[3][1] * 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
