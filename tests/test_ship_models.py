"""The panel's 3D ship preview: ship_models.py (which mesh and textures a ship or design uses) and ship3d.js's viewer (PR #68).

- a design takes its ship's template and changes the texture, or has its own mesh; rim light, missing models, file names outside the dump;
- the viewer shows the ship asked for last, however long an earlier one takes to load;
- an answer without a dump is not kept: the models can be made while the panel is open.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL_DIR = ROOT / 'server' / 'panel'
sys.path.insert(0, str(PANEL_DIR))
import ship_models as SM  # noqa: E402

XML = """<lib>
 <shader id="legend"><shader><rimLight color="0xFFD135" strength="9" power="2.5"/></shader></shader>
 <template id="sentinel"><display3D><mesh geometry="goliath-sentinel" texture="goliath-sentinel" scale="0.85"/></display3D></template>
 <asset id="ship_sentinel"><reference selector="template WHERE id==sentinel"/></asset>
 <asset id="ship_sentinel_design_lava"><reference selector="template WHERE id==sentinel">
  <replace selector="display3D>mesh" attributes="glow,diffuse" values="sentinel_lava,sentinel_lava"/>
  <append selector="display3D>mesh"><reference selector="shader WHERE id==legend"/></append></reference></asset>
 <asset id="ship_sentinel_design_neon"><reference selector="template WHERE id==sentinel">
  <replace selector="display3D>mesh" attributes="geometry,texture" values="sentinel-neon,sentinel-neon"/></reference></asset>
 <asset id="ship_lost"><display3D><mesh geometry="lost"/></display3D></asset>
 <asset id="ship_bare"><display3D><mesh geometry="bare"/></display3D></asset>
 <asset id="pet-basic-3"><display3D><mesh geometry="pet-3" texture="pet"/></display3D></asset>
</lib>"""
INDEX = {'version': 'x', 'models': {m: [3, 3, -1, -1, -1, 1, 1, 1] for m in ('ship_goliath_sentinel', 'ship_sentinel_neon', 'ship_bare', 'pet_3')},
         'textures': ['goliath-sentinel_diffuse', 'goliath-sentinel_glow', 'sentinel_lava_diffuse', 'sentinel-neon_diffuse', 'pet_diffuse']}


class ShipModels(unittest.TestCase):
    def setUp(self):
        self.client = tempfile.mkdtemp(prefix='oo_models_')
        self.addCleanup(shutil.rmtree, self.client, True)
        self.d = SM.folder(self.client)
        os.makedirs(os.path.join(self.d, 'tex'))

    def dump(self):
        Path(self.d, 'lib_ships.xml').write_text(XML, encoding='utf8')
        Path(self.d, 'pet_3.bin').write_bytes(b'x')
        Path(self.d, 'tex', 'pet_diffuse.jpg').write_bytes(b'x')
        Path(self.d, 'index.json').write_text(json.dumps(INDEX), encoding='utf8')

    def test_designs_and_ships(self):
        self.assertEqual(SM.preview(self.client, 'ship_sentinel'), {'ready': False})
        self.dump()
        p = SM.preview(self.client, 'ship_sentinel')
        self.assertIsNone(p['design'])
        self.assertEqual((p['base']['model'], p['base']['diffuse'], p['base']['scale'], p['base']['rim']),
                         ('ship_goliath_sentinel', 'tex/goliath-sentinel_diffuse.jpg', 0.85, None))
        p = SM.preview(self.client, 'ship_sentinel_design_lava')
        self.assertEqual(p['base']['lootId'], 'ship_sentinel')
        self.assertEqual((p['design']['model'], p['design']['diffuse']), ('ship_goliath_sentinel', 'tex/sentinel_lava_diffuse.jpg'))
        self.assertEqual(p['design']['glow'], 'tex/goliath-sentinel_glow.jpg')             # the design has no glow texture of its own
        self.assertEqual(p['design']['rim']['color'], '0xFFD135')
        self.assertEqual(SM.preview(self.client, 'ship_sentinel_design_neon')['design']['model'], 'ship_sentinel_neon')
        self.assertEqual(SM.preview(self.client, 'pet-basic-3')['base']['model'], 'pet_3')
        for loot in ('ship_lost', 'ship_bare', 'ship_unknown', '', None):
            self.assertEqual(SM.preview(self.client, loot), {'ready': True, 'design': None, 'base': None})

    def test_only_dumped_files_are_served(self):
        self.dump()
        self.assertTrue(SM.file(self.client, 'pet_3.bin'))
        self.assertTrue(SM.file(self.client, 'tex/pet_diffuse.jpg'))
        for name in ('index.json', '../models/pet_3.bin', 'tex/../pet_3.bin', '..\\pet_3.bin', '/pet_3.bin', 'none.bin', ''):
            self.assertIsNone(SM.file(self.client, name), name)
        self.assertIsNone(SM.file(None, 'pet_3.bin'))


HARNESS = r"""
const vm = require('vm'), fs = require('fs');
const gl = new Proxy({}, { get: (t, k) => k === 'getShaderParameter' || k === 'getProgramParameter' ? () => true : k === 'getExtension' ? () => null : typeof k === 'string' && k === k.toUpperCase() ? 1 : () => ({}) });
const canvas = { getContext: () => gl, addEventListener() {}, isConnected: false };
const slow = {};                                   // file -> the function that lets its fetch finish
let answers = 0;
const ctx = vm.createContext({ console, Float32Array, Uint32Array, matchMedia: () => ({ matches: false }), performance, ICONS: {}, icon() {}, h() {}, T: s => s, N: s => s,
  requestAnimationFrame: () => 1, cancelAnimationFrame() {}, canvas, window: {},
  fetch: u => new Promise(res => { slow[u.split('/').pop()] = () => res({ ok: true, arrayBuffer: async () => new ArrayBuffer(3 * 32 + 12) }); }),
  api: async () => ({ ready: ++answers > 1 }) });
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8') + '\n;globalThis.s3dViewer = s3dViewer; globalThis.s3dInfo = s3dInfo;', ctx);
const tick = () => new Promise(r => setTimeout(r, 5));
(async () => {
  const v = ctx.s3dViewer(canvas), m = k => ({ lootId: k, bin: k + '.bin', vertices: 3, indices: 3, bounds: [0, 0, 0, 1, 1, 1] }), out = {};
  v.set(m('a')); v.set(m('b'));
  slow['b.bin'](); await tick(); out.first = v.key();
  slow['a.bin'](); await tick(); out.late = v.key();              // a comes later: b stays
  v.set(m('c')); v.set(m('b')); slow['c.bin'](); await tick(); out.back = v.key();      // back to the shown one while another loads
  out.ready = [(await ctx.s3dInfo('x')).ready, (await ctx.s3dInfo('x')).ready, (await ctx.s3dInfo('x')).ready];
  out.answers = answers;
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Viewer(unittest.TestCase):
    def test_last_asked_ship_and_answers_without_a_dump(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'harness.js')
            Path(p).write_text(HARNESS, encoding='utf8')
            r = subprocess.run(['node', p, str(PANEL_DIR / 'ui' / 'ship3d.js')], capture_output=True, text=True, encoding='utf8', timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {'first': 'b', 'late': 'b', 'back': 'b', 'ready': [False, True, True], 'answers': 2})


if __name__ == '__main__':
    unittest.main()
