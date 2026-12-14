"""Native .115 CBS model IDs and stage fields, tested through real server packets."""
import sys
import struct
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import cbs
import protocol
from player_profile import Profile

# MapInfoComponentAwakeSystem.Awake + BattleStationConstants..cctor.
# These are separate native namespaces, not interchangeable module IDs.
MODULE_IDS = {
    'module_hulm-1': (2, 0), 'module_defm-1': (3, 0), 'module_repm-1': (4, 3),
    'module_ltm-lr': (7, 4), 'module_ltm-mr': (6, 5), 'module_ltm-hr': (5, 6),
    'module_ram-la': (9, 7), 'module_ram-ma': (8, 8), 'module_honm-1': (10, 9),
    'module_dmgm-1': (11, 10), 'module_xpm-1': (12, 11),
}


class ModuleVisualPackets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Profile(path=str(Path(self.tmp.name) / 'pilot.json'))
        self.c = cbs.Cbs(self.p, None, lambda _: None)
        self.a = self.c.ast(2)
        self.a.update(state='built', slots={}, deflector={'on': False})

    def install(self, slot, loot, level, owner='own', dead=False):
        iid = cbs.ITEM_BASE + slot
        row = dict(loot=loot, level=level, hp=0 if dead else 1000, shield=0)
        if owner == 'rival':
            self.a['owner'] = 'rival'
            self.a['slots'][str(slot)] = row
        elif owner == 'shared':
            self.a['slots'][str(slot)] = dict(iid=iid, module=row)
        else:
            self.c.st['modules'][str(iid)] = row
            self.a['slots'][str(slot)] = dict(iid=iid)
        return iid

    def test_all_eleven_families_keep_native_inventory_type_and_map_design_namespaces(self):
        self.assertEqual(set(cbs.MODS), set(MODULE_IDS))
        for loot, (inventory_type, map_design) in MODULE_IDS.items():
            with self.subTest(loot=loot):
                self.assertEqual((cbs.MODS[loot]['type'], cbs.MODS[loot]['design']), (inventory_type, map_design))
                iid = self.install(2, loot, 0)
                self.assertEqual(self.c.module_cmd(iid)['type'], inventory_type)

    def test_satellite_create_and_info_match_installed_family_at_every_native_tier_boundary(self):
        for owner in ('own', 'shared', 'rival'):
            for loot, (_, design) in MODULE_IDS.items():
                if cbs.MODS[loot]['center']: continue
                for level in (0, 4, 5, 9, 10, 15):
                    with self.subTest(owner=owner, loot=loot, level=level):
                        self.a.pop('owner', None); self.a['slots'] = {}
                        self.c.st['modules'] = {}
                        self.install(2, loot, level, owner)
                        cmd = next(cmd[1] for uid, kind, cmd in self.c.map_assets(2) if uid == cbs.asset_id(2, 2))
                        info = self.c.info_cmd(2, 2)[1]
                        self.assertEqual((cmd['type']['typeValue'], cmd['designId'], cmd['expansionStage'], cmd['userName']),
                                         (37, design, level, cbs.MODS[loot]['code']))
                        self.assertEqual((info['designId'], info['expansionStage']), (design, level))

    def test_hub_create_and_info_pack_independent_hull_high_word_and_deflector_low_byte(self):
        for owner in ('own', 'shared', 'rival'):
            for hull, deflector in ((0, 15), (15, 0), (4, 5), (5, 9), (10, 4), (15, 15)):
                with self.subTest(owner=owner, hull=hull, deflector=deflector):
                    self.a.pop('owner', None); self.a['slots'] = {}; self.c.st['modules'] = {}
                    self.install(0, 'module_hulm-1', hull, owner)
                    self.install(1, 'module_defm-1', deflector, owner)
                    cmd = self.c.map_assets(2)[0][2][1]
                    expected = (hull << 16) | deflector
                    self.assertEqual(cmd['expansionStage'], expected)
                    # Selecting the hub calls the same native visual updater.
                    self.assertEqual(self.c.info_cmd(2, 0)[1]['expansionStage'], expected)
                    self.assertEqual(self.c.info_cmd(2, 1)[1]['expansionStage'], expected)

    def test_dead_satellite_uses_wreck_on_creation(self):
        self.install(2, 'module_ram-la', 15, dead=True)
        cmd = self.c.map_assets(2)[1][2][1]
        self.assertEqual((cmd['designId'], cmd['userName']), (0, 'wreck'))

    def test_wire_model_fields_match_native_asset_reader_rotations_and_order(self):
        # AssetCreateCommand.read: 1.1.119 reshuffled the field order (posY, clanRelation, factionId, designId, clanId, expansionStage,
        # assetId, ...); the rotations of the native reader stayed (designId rotl 5, expansionStage rotl 15, assetId rotl 31).
        spec = {s['f']: s.get('x') for s in protocol.spec().by_class['AssetCreateCommand']['steps']}
        self.assertEqual(spec['designId'], ['or', ['shr', 'v', 27], ['shl', 'v', 5]])
        self.assertEqual(spec['expansionStage'], ['or', ['shr', 'v', 17], ['shl', 'v', 15]])
        self.assertEqual(spec['assetId'], ['or', ['shr', 'v', 1], ['shl', 'v', 31]])
        for design in range(3, 12):
            for stage in (0, 4, 5, 9, 10, 15, (15 << 16) | 5):
                with self.subTest(design=design, stage=stage):
                    name, fields = self.c.asset_cmd(157000202, 37, 100, 200, 'model', design, stage)
                    mid, got, out, left, err = protocol.decode_message(protocol.encode_message(name, fields))
                    self.assertFalse(err or left)
                    self.assertEqual((got, out['designId'], out['expansionStage'], out['assetId'], out['modifier']),
                                     ('AssetCreateCommand', design, stage, 157000202, []))
