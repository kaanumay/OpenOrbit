"""The panel's Hangar page (panel.js, run in node with a minimal fake DOM): what the inventory card offers for the selected config.

One item can be in both configs of the same ship (as in the game), so the items of the other config are listed too, in a marked box of
their own next to the free copies (player report: the count seemed to drop once per config).
"""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PANEL_JS = Path(__file__).resolve().parents[1] / 'server' / 'panel' / 'ui' / 'panel.js'
HARNESS = r"""
const vm = require('vm'), fs = require('fs');
class El {
  constructor(tag) { this.tagName = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.on = {};
    this.style = { setProperty() {} }; this.classList = { add() {}, remove() {}, toggle() {}, contains() { return false; } }; }
  setAttribute(k, v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } getAttribute(k) { return this.attrs[k]; }
  addEventListener(k, fn) { this.on[k] = fn; } removeEventListener() {} append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; } querySelector() { return null; } querySelectorAll() { return []; }
  remove() {} focus() {} set innerHTML(v) {}
}
const document = { body: new El('body'), documentElement: {}, visibilityState: 'visible', activeElement: null,
  querySelector: s => s.startsWith('meta') ? { content: 't' } : new El('div'),
  querySelectorAll: () => [], addEventListener() {}, createElement: t => new El(t), createElementNS: (n, t) => new El(t),
  createTextNode: s => { const e = new El('#text'); e.text = s; return e; } };
const ctx = vm.createContext({ document, navigator: { languages: ['en'] }, location: { hash: '', reload() {} }, history: { replaceState() {} },
  Node: El, console, fetch: () => Promise.reject(new Error('down')), addEventListener() {},
  innerWidth: 1200, innerHeight: 800, setTimeout: () => 1, clearTimeout() {}, setInterval: () => 1, clearInterval() {} });
ctx.window = ctx; ctx.out = {}; ctx.El = El;
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx, { filename: 'panel.js' });
vm.runInContext(`
  const flat = (el, r = []) => { r.push(el); for (const c of el.children || []) if (c && c.children) flat(c, r); return r; };
  const cls = el => el.className || el.attrs.class || '';
  const text = el => typeof el === 'string' ? el : el.text != null ? el.text : typeof el.textContent === 'string' ? el.textContent : (el.children || []).map(text).join('');
  const LF = 'equipment_weapon_laser_lf-3', laser = (id, configs) => ({ id, lootId: LF, targets: ['ship'], slot: 'laser', configs, selling: configs.length ? null : ['credits', 1] });
  // 4 lasers: 1 and 2 are free, 3 and 4 are in config 1
  const view = { inventory: [laser(1, []), laser(2, []), laser(3, ['1']), laser(4, ['1'])] };
  let sent = [];
  hangarMove = r => { sent.push(r.item); };
  const boxes = config => { HG.config = config; HG.section = 'ship'; sent = [];
    const all = flat(hangarInventory(view, false, () => null, () => null)).filter(e => cls(e).split(' ').includes('hg-item'));
    return all.map(b => { (b.onclick || b.on.click)({ currentTarget: b }); return { fitted: cls(b).split(' ').includes('fitted'), item: sent[sent.length - 1],
      labels: flat(b).filter(e => /hg-(count|where)/.test(cls(e))).map(text) }; }); };
  HG.mode = 'equip';
  out.config2 = boxes('2');
  out.config1 = boxes('1');
  HG.mode = 'sell'; renderHangar = () => {};
  out.sell = boxes('2').map(b => [b.fitted, b.labels]);
`, ctx);
console.log(JSON.stringify(ctx.out));
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class HangarInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.mkdtemp()
        try:
            p = Path(d, 'harness.js')
            p.write_text(HARNESS, encoding='utf8')
            r = subprocess.run(['node', str(p), str(PANEL_JS)], capture_output=True, text=True, encoding='utf8', timeout=60)
        finally:
            shutil.rmtree(d, True)
        assert r.returncode == 0, r.stderr
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_items_of_the_other_config_are_a_marked_box_before_the_free_ones(self):
        self.assertEqual(self.out['config2'], [{'fitted': True, 'item': 3, 'labels': ['2', 'Config 1']},
                                               {'fitted': False, 'item': 1, 'labels': ['2']}])

    def test_items_of_this_config_are_not_offered_again(self):
        self.assertEqual(self.out['config1'], [{'fitted': False, 'item': 1, 'labels': ['2']}])

    def test_equipped_items_are_not_for_sale(self):
        self.assertEqual(self.out['sell'], [[False, ['2']]])


if __name__ == '__main__':
    unittest.main()
