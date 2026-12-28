/* OpenOrbit panel — World Editor (worlds.py, /api/world...; belgeler/DUNYA_EDITORU.md). Uses panel.js's helpers.
   World: a layer of changes placed on top of the standard game data. The standard world is read-only: changes stay in a draft,
   "Save as new world" turns them into a world. The save's default world opens on PLAY.
   Views: library (world cards, pilots' worlds) and editor (world bar, section menu, section). Changes are saved
   automatically (patch: file + JSON Pointer -> full value). */
'use strict';

Object.assign(ICONS, {
  map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>',
  alien: '<path d="M12 3c-4.4 0-8 3.1-8 7.4 0 4.6 4.2 10.6 8 10.6s8-6 8-10.6C20 6.1 16.4 3 12 3z"/><path d="M7.5 11.5c1.6-.2 3 .7 3.3 2.2-1.6.3-3-.5-3.3-2.2z"/><path d="M16.5 11.5c-1.6-.2-3 .7-3.3 2.2 1.6.3 3-.5 3.3-2.2z"/>',
  target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
  box: '<path d="M21 16V8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4a2 2 0 0 0 1-1.7z"/><polyline points="3.3 7 12 12 20.7 7"/><line x1="12" y1="22" x2="12" y2="12"/>',
  flag: '<path d="M5 22V3"/><path d="M5 4h13l-3 4.5L18 13H5"/>',
  ring: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5" stroke-dasharray="3 2"/>',
  lock: '<rect x="4" y="11" width="16" height="11" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
  move: '<polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/>',
  crosshair: '<circle cx="12" cy="12" r="9"/><line x1="12" y1="1" x2="12" y2="6"/><line x1="12" y1="18" x2="12" y2="23"/><line x1="1" y1="12" x2="6" y2="12"/><line x1="18" y1="12" x2="23" y2="12"/>',
  minus: '<line x1="5" y1="12" x2="19" y2="12"/>',
  nest: '<polygon points="12 2 20.7 7 20.7 17 12 22 3.3 17 3.3 7 12 2"/><circle cx="12" cy="12" r="3"/>',
  maximize: '<polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/>',
  gift: '<polyline points="20 12 20 22 4 22 4 12"/><rect x="2" y="7" width="20" height="5"/><line x1="12" y1="22" x2="12" y2="7"/><path d="M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7z"/><path d="M12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z"/>',
});

const DE = { entries: null, did: null, section: 'general', summary: null, timer: {}, state: 'ready', items: null, alien: null, sec: {} };
// section: id, name, icon, description, whether ready (those coming soon are dimmed in the menu)
const WE_SECTIONS = [
  ['general', N('Overview'), 'globe', N("The world's card, a summary of changes and the pilots playing in this world."), true],
  ['maps', N('Maps'), 'map', N('Alien spawn list and zones, bonus boxes, portals, safe zones and lairs.'), true],
  ['alien_spawns', N('Aliens'), 'alien', N('Hit points, shield, damage, speed, aggression and rewards; derive a new one from an existing alien.'), true],
  ['quests', N('Quests'), 'target', N('Objectives, rewards, level and prerequisites; a new quest in a few clicks.'), true],
  ['shop', N('Shop'), 'cart', N('Price and currency of products; remove a product from sale.'), true],
  ['auction', N('Auction'), 'gavel', N('Hourly, daily and weekly lots: item, quantity, buy-now price.'), true],
  ['boxes', N('Boxes and Loot'), 'gift', N('Contents of bonus boxes and booty boxes.'), true],
  ['assembly', N('Assembly'), 'gear', N('Assembly recipes: change ingredients, results and build time, or make your own.'), true],
  ['ships', N('Ships'), 'ship', N('Hit points, slots, cargo, speed and passive bonuses of ships and their designs.'), true],
  ['gates', N('Galaxy Gates'), 'ring', N('Waves, aliens and gate rewards.'), true],
  ['events', N('Events'), 'calendar', N('Which event is on when in this world; the aliens of map events.'), true],
  ['economy', N('Rewards and Economy'), 'star', N('Level thresholds, rank point formula and rank thresholds.'), true],
];
const WE_ART = { ships: 'shop' };                                     // sections without their own picture yet: another section's
const weIcon = (id, cls = 'we-icon') => art('ed_' + (WE_ART[id] || id), cls);         // section icon (images/ed_<section>.webp, OP-009)
const WE_COVER_IMAGES = new Set(['standard', 'nebula', 'crimson', 'ice', 'mining', 'crystal', 'toxic', 'void']);   // images/world_<cover>.webp (OP-010)
// replaceChildren would add null/false as text ("null"): conditional children are filtered out
const fill = (el, ...k) => el.replaceChildren(...k.flat(Infinity).filter(x => x != null && x !== false));
const jp = (...p) => p.map(x => '/' + String(x).replace(/~/g, '~0').replace(/\//g, '~1')).join('');   // JSON Pointer (game_data.py)
const weIsStandard = () => DE.did === 'standard';

function weCover(cover, cls = '') {
  const el = h('div', { class: 'we-cover k-' + (cover || 'nebula') + ' ' + cls });
  if (WE_COVER_IMAGES.has(cover)) el.style.backgroundImage = 'url(images/world_' + cover + '.webp)';
  else el.append(h('i', { class: 'gz' }), h('i', { class: 'hl' }));      // planet and ring (in code)
  return el;
}

// ------------------------------------------------------------------ entry point
async function renderWorld() {
  await loadGameImages();
  const r = await act(() => api('/api/worlds')); if (!r || S.page !== 'world') return;
  DE.entries = r;
  if (DE.did && !r.entries.some(w => w.id === DE.did)) DE.did = null;
  if (!DE.did) return weLibrary();
  weEditor();
}
function weOpen(did, section) { DE.did = did; DE.section = section || 'general'; DE.alien = null; DE.sec = {}; renderWorld(); }

// ================================================================== LIBRARY
function weLibrary() {
  const r = DE.entries, special = r.entries.filter(w => !w.standard);
  const card = w => {
    const pilots = w.users || [];
    return h('div', { class: 'we-card' + (w.standard ? ' standard' : ''), onclick: e => { if (!e.target.closest('button')) weOpen(w.id); } },
      weCover(w.cover, 'caps'),
      h('div', { class: 'we-card-body' },
        h('div', { class: 'row between', style: { gap: '8px' } }, h('div', { class: 'we-card-name' }, w.standard ? icon('lock') : null, w.name),
          w.standard ? badge(T('Read-only'), 'info') : badge(w.changes ? T('{0} changes', w.changes) : T('No changes'), w.changes ? 'orange' : '')),
        h('div', { class: 'we-card-desc muted small' }, w.description || T('No description.')),
        h('div', { class: 'we-card-pilot' }, pilots.length ? [icon('users'), h('span', null, pilots.slice(0, 3).map(p => p.pilot || p.name).join(', ')
          + (pilots.length > 3 ? ' +' + (pilots.length - 3) : ''))] : h('span', { class: 'dim' }, T('No pilot has this as their default world'))),
        h('div', { class: 'row', style: { gap: '6px', marginTop: 'auto' } },
          btn(w.standard ? T('View') : T('Edit'), () => weOpen(w.id), 'sm primary', w.standard ? 'search' : 'edit'),
          btn(T('Assign to pilot'), ev => weAssignMenu(ev.currentTarget, w), 'sm', 'users'),
          h('span', { class: 'spacer' }),
          btn('', ev => weWorldMenu(ev.currentTarget, w), 'sm ghost icon', 'more', { title: T('More') }))));
  };
  const new_ = h('button', { class: 'we-card new', type: 'button', onclick: () => weNewWorld() },
    h('div', { class: 'we-new-icon' }, icon('plus')), h('b', null, T('New world')), h('span', { class: 'muted small' }, T('Start from the standard world or copy a world.')));
  const pilotRow = k => {
    const sel = h('select', { class: 'input', onchange: e => act(() => api('/api/saves/world', { id: k.id, world: e.target.value }),
      T('{0}: default world changed.', k.pilot || k.name)).then(x => { if (x) { DE.entries = x; weLibrary(); poll(); } }) },
      r.entries.map(w => h('option', { value: w.id, selected: w.id === k.world }, w.name)));
    return h('tr', null, h('td', null, h('b', null, k.pilot || '?'), ' ', badge(k.company || '?', companyCls(k.company)), k.active ? ' ' : null,
      k.active ? badge(T('Active save'), 'ok') : null), h('td', { class: 'muted' }, k.name), h('td', null, lvl(k.level)), h('td', null, sel));
  };
  fill($('#content'), h('div', { class: 'stack' },
    h('div', { class: 'we-intro card' },
      h('div', null, h('h2', null, icon('globe'), T('Worlds')),
        h('p', { class: 'desc', style: { maxWidth: '640px', marginBottom: '0' } }, T("A world is a universe where you change the game's maps, aliens, quests, shop and auction to your liking. Each pilot enters their own default world; PLAY opens that world. The standard world is protected: to keep your changes, create a new world."))),
      h('div', { class: 'row wrap', style: { gap: '8px' } }, btn(T('New world'), () => weNewWorld(), 'primary', 'plus'),
        btn(T('Import'), () => weImport(), '', 'upload')),
      art('drone_editor', 'we-intro-art')),
    h('div', { class: 'we-grid' }, r.entries.map(card), new_),
    !special.length ? h('div', { class: 'card we-empty' }, art('empty_world', 'we-empty-art'), h('div', null, T('You don\'t have a world of your own yet. Open the standard world and change whatever you like, then choose "Save as new world"; or start from a blank copy with "New world".'))) : null,
    r.saves.length ? h('div', { class: 'card' }, h('h2', null, icon('users'), T("Pilots' worlds")),
      h('p', { class: 'desc' }, T("Each save enters its own default world when you press PLAY. When you play with friends, the host's world applies to everyone.")),
      h('table', { class: 'table' }, h('thead', null, h('tr', null, [T('Pilot'), T('Save file'), T('Level'), T('Default world')].map(x => h('th', null, x)))),
        h('tbody', null, r.saves.map(pilotRow)))) : null));
}

function weAssignMenu(anchor, w) {
  const ks = DE.entries.saves;
  if (!ks.length) return toast(T('Create a save first.'), 'info');
  popMenu(anchor, ks.map(k => ({ label: (k.pilot || k.name) + (k.world === w.id ? '  ✓' : ''), ic: k.world === w.id ? 'check' : 'users',
    fn: () => act(() => api('/api/saves/world', { id: k.id, world: w.id }), T('{0} now enters the world "{1}".', k.pilot || k.name, w.name))
      .then(x => { if (x) { DE.entries = x; poll(); S.page === 'world' && (DE.did ? weEditor() : weLibrary()); } }) })));
}

function weWorldMenu(anchor, w) {
  const items = [
    { label: w.standard ? T('View') : T('Edit'), iconEl: 'edit', fn: () => weOpen(w.id) },
    { label: T('Copy'), ic: 'copy', fn: async () => {
      const name = await promptBox(T('Copy world'), T('Name of the new world'), w.standard ? T('New world') : T('{0} (copy)', w.name)); if (name == null) return;
      const x = await act(() => api('/api/world/copy', { id: w.id, name }), T('Copied.')); if (x) { DE.entries = x; weLibrary(); } } },
    { label: T('Share / export'), ic: 'download', fn: () => weExport(w) },
  ];
  if (!w.standard) items.push({ label: T('Rename'), ic: 'edit', fn: () => weRename(w) }, '-',
    { label: T('Delete'), ic: 'trash', danger: true, fn: async () => {
      if (!await confirmBox(T('Delete "{0}"?', w.name), T('The world is deleted; pilots whose default world is this one go back to the standard world. A deleted world is kept in the save/worlds/_trash folder.'), { ok: T('Delete'), danger: true })) return;
      const x = await act(() => api('/api/world/delete', { id: w.id }), T('World deleted.')); if (x) { DE.entries = x; if (DE.did === w.id) DE.did = null; renderWorld(); } } });
  popMenu(anchor, items);
}

async function weRename(w) {
  const name = await promptBox(T('Rename'), T('World name'), w.name); if (name == null) return;
  const x = await act(() => api('/api/world/update', { id: w.id, name }), T('Saved.')); if (x) { DE.entries = x; renderWorld(); }
}

// new world: name, description, cover, start (standard or a world); if from_draft=true, the standard world's draft
function weNewWorld({ from_draft = false } = {}) {
  const w = { name: '', description: '', cover: 'nebula', source: 'standard', record: null };
  const active = DE.entries.saves.find(k => k.active);
  const name = h('input', { class: 'input', placeholder: T("e.g. Hard Space, Hunter's Paradise"), maxlength: 40, oninput: e => { w.name = e.target.value; } });
  const is_open = h('textarea', { class: 'input', rows: 2, maxlength: 240, placeholder: T("What's different in this world? (optional)"), oninput: e => { w.description = e.target.value; } });
  const covers = h('div', { class: 'we-covers' });
  const renderCover = () => fill(covers, ...DE.entries.covers.filter(k => k !== 'standard').map(k =>
    h('button', { type: 'button', class: 'we-cover-pick' + (w.cover === k ? ' on' : ''), onclick: () => { w.cover = k; renderCover(); } }, weCover(k))));
  renderCover();
  const source = from_draft ? null : h('select', { class: 'input', onchange: e => { w.source = e.target.value; } },
    DE.entries.entries.map(x => h('option', { value: x.id }, x.standard ? T('Standard world (start empty)') : T('Copy: {0}', x.name))));
  const assign = active ? h('label', { class: 'row', style: { gap: '8px', cursor: 'pointer' } }, h('label', { class: 'switch' },
    h('input', { type: 'checkbox', checked: true, onchange: e => { w.record = e.target.checked ? active.id : null; } }), h('span')),
    h('span', null, T('{0} enters this world (make it their default world)', active.pilot || active.name))) : null;
  if (active) w.record = active.id;
  const m = modal({ title: from_draft ? T('Save as new world') : T('New world'), wide: true,
    sub: from_draft ? T('The {0} changes you made in the standard world are moved to this world; the standard world stays as it was.', DE.summary?.changes || 0) : null,
    body: h('div', { class: 'stack', style: { gap: '14px' } }, from_draft ? art('drone_record', 'we-save-art') : null, field(T('Name'), name), field(T('Description'), is_open),
      field(T('Cover'), covers), source ? field(T('Start from'), source) : null, assign),
    foot: [btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Create'), async () => {
      const x = await act(() => api('/api/world/create', Object.assign({}, w, { from_draft })), T('World created: {0}', w.name.trim()));
      if (!x) return;
      m.close(); DE.entries = x; poll(); weOpen(x.new, from_draft ? DE.section : 'general');
    }, 'primary', 'check')] });
}

// ================================================================== EDITOR
async function weEditor() {
  const summary = await act(() => api('/api/world?world=' + encodeURIComponent(DE.did))); if (!summary || S.page !== 'world') return;
  DE.summary = summary;
  const root = h('div', { class: 'stack', id: 'we-root' });
  fill($('#content'), root);
  root.append(weBar(), h('div', { id: 'we-warning' }), h('div', { class: 'we-layout' }, deMenu(), h('div', { class: 'we-field', id: 'we-field' })));
  weWarning();
  weRenderSection();
}

function weBar() {
  const w = DE.summary;
  return h('div', { class: 'card we-bar' },
    btn('', () => { DE.did = null; renderWorld(); }, 'ghost icon', 'arrowL', { title: T('Worlds') }),
    weCover(w.cover, 'lowercase'),
    h('div', { class: 'we-bar-name' }, h('div', { class: 'row', style: { gap: '8px' } }, h('b', null, w.name),
      w.standard ? badge([icon('lock'), T('Standard · read-only')], 'info') : badge(T('Custom world'), 'orange')),
      h('div', { class: 'muted small ellipsis' }, w.description || (w.standard ? '' : T('No description.')))),
    h('span', { class: 'spacer' }),
    h('span', { class: 'we-save-status', id: 'we-save-status' }),
    btn(T('Switch world'), ev => popMenu(ev.currentTarget, DE.entries.entries.map(x => ({ label: x.name + (x.id === DE.did ? '  ✓' : ''),
      ic: x.standard ? 'lock' : 'globe', fn: () => weOpen(x.id, DE.section) }))), 'sm', 'refresh'),
    btn('', ev => weWorldMenu(ev.currentTarget, DE.entries.entries.find(x => x.id === DE.did) || w), 'sm ghost icon', 'more', { title: T('More') }));
}

function weSaveStatus(d) {
  DE.state = d;
  const el = $('#we-save-status'); if (!el) return;
  el.className = 'we-save-status ' + d;
  fill(el, ...(d === 'saving' ? [h('span', { class: 'spin' }), T('Saving…')] : d === 'saved'
    ? [icon('check'), weIsStandard() ? T('Written to draft') : T('Saved')] : []));
}

function weWarning() {
  const el = $('#we-warning'); if (!el) return;
  const w = DE.summary, out = [];
  if (w.standard) out.push(h('div', { class: 'we-draft' + (w.changes ? ' filled' : '') }, art('drone_lock', 'we-draft-art'),
    h('div', null, h('b', null, w.changes ? T('{0} unsaved changes', w.changes) : T("The standard world can't be edited")),
      h('div', { class: 'small' }, w.changes ? T('The standard world is protected. To keep these changes, save them to a new world.')
        : T('You can change anything you like: changes are kept in a draft, and you save them as a new world to bring them into the game.'))),
    w.changes ? btn(T('Discard draft'), async () => {
      if (await confirmBox(T('Discard the draft?'), T('The {0} changes you made in the standard world are deleted.', w.changes), { ok: T('Discard'), danger: true }))
        act(() => api('/api/world/discard_draft', {}), T('Draft discarded.')).then(x => x && weEditor());
    }, 'sm ghost', 'trash') : null,
    btn(T('Save as new world'), () => weNewWorld({ from_draft: true }), 'sm orange', 'save', { disabled: !w.changes })));
  if (w.server_in_this_world && !w.restart_needed) out.push(h('div', { class: 'alert info' }, icon('zap'),
    h('div', null, T('The server is running with this world: shop and auction changes take effect in game immediately. For changes in other sections, the server must restart.'))));
  if (w.server_in_this_world && w.restart_needed) out.push(h('div', { class: 'alert warning' }, icon('alert'),
    h('div', null, T('Some changes take effect when the server restarts (when the game is closed, PLAY restarts it automatically). Shop and auction changes are already live in game.')),
    btn(T('Restart the server'), async () => {
      if (await confirmBox(T('Restart the server?'), T("If you're in the game, your connection drops; the client reconnects. Your save is kept."), { ok: T('Restart') }))
        act(() => api('/api/world/server_restart', {}), T('The server was restarted.')).then(x => x && weEditor());
    }, 'sm', 'refresh')));
  fill(el, ...out);
  el.style.display = out.length ? '' : 'none';
}

function deMenu() {
  return h('nav', { class: 'de-menu', id: 'de-menu' }, WE_SECTIONS.map(([id, name, iconEl, , ready]) => {
    const n = DE.summary.sections[id] || 0;
    return h('button', { type: 'button', class: (DE.section === id ? 'on ' : '') + (ready ? '' : 'soon'), 'data-b': id, disabled: !ready,
      title: ready ? null : T('Coming soon'), onclick: () => { DE.section = id; DE.sec = {}; weMenuCount(); weRenderSection(); } },
      weIcon(id), h('span', null, T(name)), ready ? (n ? h('span', { class: 'we-count' }, n) : null) : h('span', { class: 'we-soon' }, T('Coming soon')));
  }));
}
function weMenuCount() {
  document.querySelectorAll('#de-menu button').forEach(b => {
    b.classList.toggle('on', b.dataset.b === DE.section);
    const n = DE.summary.sections[b.dataset.b] || 0, s = b.querySelector('.we-count');
    if (b.disabled) return;
    if (n && s) s.textContent = n; else if (n) b.append(h('span', { class: 'we-count' }, n)); else if (s) s.remove();
  });
}

function weRenderSection() {
  const b = WE_SECTIONS.find(x => x[0] === DE.section) || WE_SECTIONS[0];
  const area = $('#we-field'); if (!area) return;
  area.parentNode.classList.toggle('narrow', b[0] === 'maps');          // room for the map canvas: menu icon strip
  fill(area, h('div', { class: 'empty' }, h('div', { class: 'spin', style: { margin: '30px auto' } })));
  ({ general: weGeneral, maps: weMaps, alien_spawns: weAliens, quests: weQuests, shop: weShop, auction: weAuction, boxes: weBoxes, assembly: weAssembly, ships: weShips, gates: weGates, events: weEvents, economy: weEconomy }[b[0]])(area, b);
}
const weTitle = (b, ...extras) => h('div', { class: 'row between wrap we-section-head' }, h('div', null, h('h2', null, weIcon(b[0], 'we-icon large'), T(b[1])),
  h('div', { class: 'muted small' }, T(b[3]))), h('div', { class: 'row wrap', style: { gap: '8px' } }, ...extras));

// change: patch (file + path -> full value); on standard, to the draft. Debounced (for the same key the last value goes).
// The world is taken when the change is made: a change still waiting when another world opens goes to its own world.
function wePatch(file, route, value, { ms = 450, after } = {}) {
  const did = DE.did, k = did + file + route;
  clearTimeout(DE.timer[k]); weSaveStatus('saving');
  return new Promise(res => {
    DE.timer[k] = setTimeout(async () => {
      delete DE.timer[k];
      const r = await act(() => api('/api/world/patch', { world: did, file, route, value }));
      if (r && did !== DE.did) { /* another world is open now: its view stays */ }
      else if (r) { DE.summary = Object.assign(DE.summary, r); weMenuCount(); weWarning(); weSaveStatus('saved'); if (after) after(r); }
      else weSaveStatus('ready');
      res(r);
    }, ms);
  });
}
async function weRevert(file, route, section) {
  const r = await act(() => api('/api/world/undo', { world: DE.did, file, route, section }), T('Reset to standard.'));
  if (r) { DE.summary = Object.assign(DE.summary, r); weMenuCount(); weWarning(); }
  return r;
}

// number field: −/+ buttons, manual entry; cb(value) on change
function weNumber(v, cb, { min = 0, max = 1e9, step = 1, width = 92 } = {}) {
  const inp = h('input', { class: 'input num', type: 'number', min, max, step: step, value: v, style: { width: width + 'px' } });
  const set = x => { x = Math.max(min, Math.min(max, Math.round(+x || 0))); inp.value = x; cb(x); };
  inp.addEventListener('change', () => set(inp.value));
  return h('div', { class: 'we-number' }, h('button', { type: 'button', onclick: () => set(+inp.value - step), tabindex: -1 }, icon('minus')), inp,
    h('button', { type: 'button', onclick: () => set(+inp.value + step), tabindex: -1 }, icon('plus')));
}
// "standard: X" hint and one-click undo
const weStd = (std, now, back, fmt = fmtN) => std == null || JSON.stringify(std) === JSON.stringify(now) ? null
  : h('button', { type: 'button', class: 'we-standard', title: T('Reset to the standard value'), onclick: back }, icon('undo'), T('Standard: {0}', fmt(std)));

// ================================================================== SHARED PICKERS
const ITEM_CATEGORY = [['all', N('All')], ['ammunition', N('Ammunition')], ['equipment', N('Equipment')], ['ship', N('Ships')],
  ['drone', N('Drones')], ['resource', N('Resources')], ['booster', N('Boosters')], ['currency', N('Currency')], ['other', N('More')]];
const itemCategory = l => { const p = l.split('_')[0]; return ITEM_CATEGORY.some(k => k[0] === p) ? p : 'other'; };

async function pickItem(title = T('Select item'), only = null) {     // only: the list to choose from
  if (!only && !DE.items) { const r = await act(() => api('/api/world/items')); if (!r) return null; DE.items = r.items; }
  return new Promise(res => {
    let multiplier = 'all', q = '', limit = 120, done = false;
    const grid = h('div', { class: 'we-picker-grid' });
    const render = () => {
      const s = q.trim().toLowerCase();
      const list = (only || DE.items).filter(l => (multiplier === 'all' || itemCategory(l) === multiplier) && (!s || l.includes(s) || itemName(l).toLowerCase().includes(s)));
      fill(grid, ...list.slice(0, limit).map(l => h('button', { type: 'button', class: 'we-picker-item', title: l,
        onclick: () => { done = true; m.close(); res(l); } }, gameIcon(l, 44, null, 'box'), h('span', null, itemName(l)))),
        list.length > limit ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { limit += 240; render(); } }, T('{0} more items', fmtN(list.length - limit))) : null,
        !list.length ? h('div', { class: 'empty small muted' }, T('No matching items.')) : null);
    };
    const seg = h('div', { class: 'seg' }, ITEM_CATEGORY.map(([k, name]) => h('button', { class: k === multiplier ? 'on info' : '', onclick: e => {
      multiplier = k; seg.querySelectorAll('button').forEach(b => b.classList.remove('on', 'info')); e.currentTarget.classList.add('on', 'info'); render(); } }, T(name))));
    const search = h('input', { class: 'input', placeholder: T('Search by name or ID…'), oninput: e => { q = e.target.value; limit = 120; render(); } });
    const m = modal({ title: title, wide: true, onclose: () => { if (!done) res(null); }, body: h('div', { class: 'stack', style: { gap: '10px' } },
      search, seg, !GI.index ? h('div', { class: 'row wrap images-hint' }, h('span', { class: 'small muted' }, T('The game images are not prepared yet: items show without their icons.')),
        btn(T('Prepare the game images'), () => prepareImages(true), 'sm', 'zap')) : null, grid) });     // stays: the world being edited is not left
    render();
  });
}

async function alienList() {
  if (!DE.alien) { const r = await act(() => api('/api/world/section?section=alien_spawns&world=' + encodeURIComponent(DE.did))); if (!r) return null; DE.alien = r.alien_spawns; }
  return DE.alien;
}
const npcIcon = (u, size) => u && u.icon && GI.index?.sprite[u.icon] ? sprite(u.icon, size) : h('span', { class: 'sprite vacant we-npc-empty', style: { width: size + 'px', height: size + 'px' } }, icon('alien'));
const npcName = u => (u?.name || '').replace(/^[-=\[\]:.{}\s]+|[-=\[\]:.{}\s]+$/g, '') || u?.tip || '?';

async function pickAlien(title = T('Select alien'), { with_id = false, numeric = false } = {}) {
  const entries = await alienList(); if (!entries) return null;
  return new Promise(res => {
    let q = '', filter_by = 'map', done = false;
    const grid = h('div', { class: 'we-picker-grid npc' });
    const render = () => {
      const s = q.trim().toLowerCase();
      const l = entries.filter(u => (!with_id || u.npc_id != null) && (!numeric || /^\d+$/.test(u.tip)) && (filter_by === 'all' || (filter_by === 'map' ? u.used_in.length || u.new : u.event))
        && (!s || npcName(u).toLowerCase().includes(s)));
      fill(grid, ...l.map(u => h('button', { type: 'button', class: 'we-picker-item', onclick: () => { done = true; m.close(); res(u); } },
        npcIcon(u, 44), h('span', null, npcName(u)), h('small', { class: 'muted' }, T('HP {0}', fmtN(u.hp))))),
        !l.length ? h('div', { class: 'empty small muted' }, T('No matching aliens.')) : null);
    };
    const seg = h('div', { class: 'seg' }, [['map', N('Spawning on maps')], ['event', N('Event')], ['all', N('All')]].map(([k, name]) =>
      h('button', { class: k === filter_by ? 'on info' : '', onclick: e => { filter_by = k; seg.querySelectorAll('button').forEach(b => b.classList.remove('on', 'info')); e.currentTarget.classList.add('on', 'info'); render(); } }, T(name))));
    const m = modal({ title: title, wide: true, onclose: () => { if (!done) res(null); }, body: h('div', { class: 'stack', style: { gap: '10px' } },
      h('input', { class: 'input', placeholder: T('Search aliens…'), oninput: e => { q = e.target.value; render(); } }), seg, grid) });
    render();
  });
}

let WE_MAPS = null;
async function pickMap(title, selected = [], { multi = true } = {}) {
  if (!WE_MAPS) { const r = await act(() => api('/api/world/section?section=maps&world=' + encodeURIComponent(DE.did))); if (!r) return null; WE_MAPS = r.maps; }
  return new Promise(res => {
    const sec = new Set(selected.map(String)); let done = false;
    const group = h('div', { class: 'we-map-chips' });
    const render = () => fill(group, ...WE_MAPS.map(x => h('button', { type: 'button', class: 'we-map-chip f-' + x.company + (sec.has(x.name) ? ' on' : ''),
      onclick: () => { if (!multi) { done = true; m.close(); return res([x.name]); } sec.has(x.name) ? sec.delete(x.name) : sec.add(x.name); render(); } }, x.name)));
    const m = modal({ title: title, wide: true, onclose: () => { if (!done) res(null); }, body: h('div', { class: 'stack', style: { gap: '10px' } },
      multi ? h('div', { class: 'small muted' }, T('If none is selected, it applies on every map.')) : null, group),
      foot: multi ? [btn(T('Clear'), () => { sec.clear(); render(); }, 'ghost'), btn(T('OK'), () => { done = true; m.close(); res([...sec]); }, 'primary')] : null });
    render();
  });
}

// ================================================================== OVERVIEW
function weGeneral(area, b) {
  const w = DE.summary;
  const covers = h('div', { class: 'we-covers' });
  const renderCover = () => fill(covers, ...DE.entries.covers.filter(k => k !== 'standard').map(k =>
    h('button', { type: 'button', class: 'we-cover-pick' + (w.cover === k ? ' on' : ''), disabled: w.standard, onclick: () =>
      act(() => api('/api/world/update', { id: w.id, cover: k })).then(x => { if (x) { DE.entries = x; w.cover = k; renderCover(); $('#we-root .we-bar .we-cover').replaceWith(weCover(k, 'lowercase')); } }) }, weCover(k))));
  renderCover();
  const saveMeta = (fieldName, v) => act(() => api('/api/world/update', { id: w.id, [fieldName]: v })).then(x => { if (x) { DE.entries = x; w[fieldName] = v; weSaveStatus('saved'); } });
  const card = h('div', { class: 'card we-overview-card' }, weCover(w.cover, 'caps'),
    h('div', { class: 'stack', style: { gap: '12px' } },
      w.standard ? h('div', null, h('h3', { class: 'de-h3' }, icon('lock'), w.name), h('p', { class: 'muted' }, w.description))
        : [field(T('Name'), h('input', { class: 'input', value: w.name, maxlength: 40, onchange: e => saveMeta('name', e.target.value).then(() => weEditor()) })),
          field(T('Description'), h('textarea', { class: 'input', rows: 2, maxlength: 240, onchange: e => saveMeta('description', e.target.value) }, w.description || '')),
          field(T('Cover'), covers)],
      h('div', { class: 'row wrap small muted', style: { gap: '14px' } }, w.created ? h('span', null, T('Created {0}', fmtWhen(w.created))) : null,
        w.update ? h('span', null, T('Last changed {0}', fmtWhen(w.update))) : null)));
  const sections = h('div', { class: 'card' }, h('h2', null, icon('layers'), T('Changes')),
    h('p', { class: 'desc' }, w.changes ? T('What differs from standard in this world. You can reset a section to standard with one click.') : T('This world is still identical to the standard world. Start editing from the sections on the left.')),
    h('div', { class: 'we-summary-grid' }, WE_SECTIONS.filter(x => x[0] !== 'general').map(x => {
      const n = w.sections[x[0]] || 0;
      return h('div', { class: 'we-summary-box' + (n ? ' filled' : '') + (x[4] ? '' : ' soon') },
        h('div', { class: 'row', style: { gap: '8px' } }, weIcon(x[0], 'we-icon medium'), h('b', null, T(x[1]))),
        h('div', { class: 'we-summary-count' }, x[4] ? (n ? T('{0} changes', n) : T('Standard')) : T('Coming soon')),
        h('div', { class: 'row', style: { gap: '6px' } }, x[4] ? btn(T('Open'), () => { DE.section = x[0]; weMenuCount(); weRenderSection(); }, 'sm', 'chevR') : null,
          n ? btn('', async () => {
            if (await confirmBox(T('Reset {0} to standard?', T(x[1])), T('{0} changes in this section will be deleted.', n), { ok: T('Reset to standard'), danger: true }))
              weRevert(null, null, x[0]).then(r => r && weRenderSection());
          }, 'sm ghost icon', 'undo', { title: T('Reset to standard') }) : null));
    })));
  const users = (DE.entries.entries.find(x => x.id === w.id) || {}).users || [];
  const pilots = h('div', { class: 'card' }, h('h2', null, icon('users'), T('Playing in this world')),
    h('p', { class: 'desc' }, users.length ? T('These pilots enter this world when they press PLAY.') : T('No pilot has made this world their default yet.')),
    h('div', { class: 'chips' }, users.map(p => h('span', { class: 'chip' }, icon('users'), p.pilot || p.name))),
    h('div', { class: 'row', style: { marginTop: '12px' } }, btn(T('Assign to pilot'), ev => weAssignMenu(ev.currentTarget, w), 'sm', 'users')));
  fill(area, h('div', { class: 'stack' }, card, sections, pilots,
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T("Client limits: new maps or new items can't be added (both are in the game's own files). New aliens are copies of an existing model with new values; their names show in the game.")))));
}

// ================================================================== ALIENS
const ORE_NAME = { 0: 'resource_ore_prometium', 1: 'resource_ore_endurium', 2: 'resource_ore_terbium', 3: 'resource_ore_xenomit', 4: 'resource_ore_prometid',
  5: 'resource_ore_duranium', 6: 'resource_ore_promerium', 7: 'resource_ore_seprom', 8: 'resource_ore_palladium', 28: 'resource_ore_osmium' };
const REWARD_FIELD = [['ep', N('Experience'), 'source_experience'], ['honor', N('Honor'), 'source_honor'], ['credits', N('Credits'), 'source_credits'], ['uridium', N('Uridium'), 'source_uridium']];

async function weAliens(area, b) {
  DE.alien = null;
  const entries = await alienList(); if (!entries || DE.section !== 'alien_spawns') return;
  const f = DE.sec.aliens || (DE.sec.aliens = { q: '', filter_by: 'map', selected: null });
  const grid = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const maxHp = Math.max(...entries.map(u => u.hp)), scale = v => Math.max(3, Math.log10(1 + v) / Math.log10(1 + maxHp) * 100);   // HP/shield bar (logarithmic)
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = entries.filter(u => (f.filter_by === 'all' || (f.filter_by === 'map' ? u.used_in.length || u.new : f.filter_by === 'event' ? u.event
      : f.filter_by === 'changed' ? u.changed : u.new)) && (!s || npcName(u).toLowerCase().includes(s)));
    fill(grid, ...l.map(u => h('button', { type: 'button', class: 'de-npc' + (f.selected === u.tip ? ' on' : '') + (u.changed ? ' changed' : ''),
      onclick: () => { f.selected = u.tip; render(); } }, npcIcon(u, 40),
      h('div', { class: 'we-npc-name' }, h('b', null, npcName(u)), h('div', { class: 'we-bars' },
        h('i', { class: 'hp', style: { width: scale(u.hp) + '%' } }), h('i', { class: 'sh', style: { width: scale(u.shield) + '%' } }))),
      u.new ? badge(T('New'), 'orange') : u.aggressive ? h('span', { class: 'we-aggressive', title: T('Hostile') }, icon('zap')) : null)),
      !l.length ? h('div', { class: 'empty small muted' }, T('No matching aliens.')) : null);
    const u = entries.find(x => x.tip === f.selected) || l[0];
    if (u && !f.selected) { f.selected = u.tip; grid.querySelector('.de-npc')?.classList.add('on'); }
    fill(detail, u ? alienDetail(u, entries, render) : h('div', { class: 'empty muted' }, T('Pick an alien from the left.')));
  };
  const seg = h('div', { class: 'seg' }, [['map', N('On maps')], ['event', N('Event')], ['changed', N('Modified')], ['new', N('New')], ['all', N('All')]].map(([k, name]) =>
    h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; weRenderSection(); } }, T(name))));
  fill(area, h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '200px' }, placeholder: T('Search aliens…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } }), seg),
    h('div', { class: 'we-two-col' }, grid, detail)));
  render();
}

function alienDetail(u, entries, refresh) {
  const t = JSON.parse(JSON.stringify(u.full)), std = u.standard;
  const route = jp('types', u.tip);
  const save = () => {
    Object.assign(u, { name: t.name, hp: t.hp, shield: t.shield, damage: t.damage, speed: t.speed, aggressive: t.aggressive, reward: t.reward, cargo: t.cargo, full: t, changed: true });
    wePatch('npc.json', route, t);
  };
  const back = async () => { if (await weRevert('npc.json', route)) { DE.alien = null; weRenderSection(); } };
  const row = (name, fieldName, opts) => h('div', { class: 'we-field-row' + (std && std[fieldName] !== t[fieldName] ? ' changed' : '') },
    h('label', null, name), weNumber(t[fieldName], v => { t[fieldName] = v; save(); refreshRows(); }, opts),
    std ? weStd(std[fieldName], t[fieldName], () => { t[fieldName] = std[fieldName]; save(); refreshRows(); }) : null);
  const box = h('div', { class: 'stack', style: { gap: '8px' } });
  const refreshRows = () => fill(box, 
    row(T('Hit points'), 'hp', { max: 50000000, step: 100, width: 110 }), row(T('Shield'), 'shield', { max: 50000000, step: 100, width: 110 }),
    row(T('Damage'), 'damage', { max: 1000000, step: 10 }), row(T('Speed'), 'speed', { max: 2000, step: 5 }),
    h('div', { class: 'we-field-row' + (std && std.aggressive !== t.aggressive ? ' changed' : '') }, h('label', null, T('Hostile')),
      h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: t.aggressive, onchange: e => { t.aggressive = e.target.checked; save(); refreshRows(); } }), h('span')),
      h('span', { class: 'small muted' }, t.aggressive ? T('Attacks you on sight.') : T('Fights back only when attacked.'))),
    h('div', { class: 'we-subtitle' }, T('Kill reward')),
    h('div', { class: 'we-reward-grid' }, REWARD_FIELD.map(([k, name, g]) => h('div', { class: 'we-reward' + (std && (std.reward || {})[k] !== t.reward[k] ? ' changed' : '') },
      art(g, 'we-reward-icon'), h('div', null, h('div', { class: 'small muted' }, T(name)), weNumber(t.reward[k] || 0, v => { t.reward[k] = v; save(); }, { max: 1e9, step: k === 'uridium' ? 1 : 10, width: 86 }))))),
    h('div', { class: 'we-subtitle' }, T('Cargo box (ore)')),
    h('div', { class: 'we-cargo' }, Object.entries(ORE_NAME).filter(([i]) => t.cargo[i] || +i < 8).map(([i, loot]) =>
      h('div', { class: 'we-cargo-item' + (t.cargo[i] ? ' var' : '') }, gameIcon(loot, 26, null, 'box'), h('span', { class: 'small' }, itemName(loot)),
        weNumber(t.cargo[i] || 0, v => { if (v) t.cargo[i] = v; else delete t.cargo[i]; save(); }, { max: 100000, step: 1, width: 64 })))));
  refreshRows();
  const nameInp = h('input', { class: 'input we-name-input', value: t.name, maxlength: 60, onchange: e => { t.name = e.target.value; save(); } });
  const deriveAlien = async () => {
    const name = await promptBox(T('Derive new alien'), T("The new alien's name shown in the game"), '-=[ ' + npcName(u) + ' X ]=-'); if (name == null) return;
    const n = Math.max(0, ...entries.filter(x => x.tip.startsWith('custom_')).map(x => +x.tip.slice('custom_'.length) || 0)) + 1;
    const new_ = Object.assign(JSON.parse(JSON.stringify(t)), { name, model: t.model || u.tip, npc_id: null, _source: 'World Editor: ' + u.tip });
    delete new_.npc_id; delete new_.event; delete new_.maps;
    const r = await wePatch('npc.json', jp('types', 'custom_' + n), new_, { ms: 0 });
    if (r) { toast(T("New alien created. You can add it to a map's spawn list from the Maps section."), 'ok'); DE.alien = null; DE.sec.aliens.selected = 'custom_' + n; DE.sec.aliens.filter_by = 'new'; weRenderSection(); }
  };
  return h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'we-detail-head' }, npcIcon(u, 64), h('div', { style: { flex: 1, minWidth: 0 } }, nameInp,
      h('div', { class: 'small muted' }, u.new ? T('New alien · model: {0}', u.model) : T('Type {0}', u.tip), std && std.name !== t.name ? [' · ', weStd(std.name, t.name, () => { t.name = std.name; nameInp.value = std.name; save(); }, x => x)] : null))),
    box,
    h('div', { class: 'we-subtitle' }, T('Where it spawns')),
    u.used_in.length ? h('div', { class: 'chips' }, u.used_in.map(m => h('button', { type: 'button', class: 'chip link', onclick: () => {
      const hm = (WE_MAPS || []).find(x => x.name === m); DE.section = 'maps'; DE.sec = { hr: { selected: hm ? hm.id : null } }; weMenuCount(); weRenderSection(); } }, icon('map'), m)))
      : h('div', { class: 'small muted' }, T("Not in any map's spawn list.")),
    h('div', { class: 'row wrap', style: { gap: '8px', marginTop: '6px' } },
      btn(T('Derive a new alien from this'), deriveAlien, 'sm', 'copy'),
      u.changed && !u.new ? btn(T('Reset to standard'), back, 'sm ghost', 'undo') : null,
      u.new ? btn(T('Delete'), async () => {
        if (await confirmBox(T('Delete the alien?'), T('Its rows in the spawn lists are removed too.'), { ok: T('Delete'), danger: true })) {
          const r = await wePatch('npc.json', route, { $delete: true }, { ms: 0 }); if (r) { DE.alien = null; DE.sec.aliens.selected = null; weRenderSection(); } }
      }, 'sm danger', 'trash') : null));
}

// ================================================================== MAPS
const MAP_TOOL = [['sec', N('Select and move'), 'move'], ['region', N('Spawn zone'), 'target'], ['in', N('Lair (fixed spawn point)'), 'nest'], ['safe', N('Safe zone'), 'shield']];
const MAP_LAYER = [['gridline', N('Grid')], ['block', N('Obstacles')], ['safe', N('Safe zones')], ['portal', N('Portals')], ['region', N('Spawn zones')], ['in', N('Lairs')]];
const MAP_COMPANY = { mmo: N('MMO'), eic: N('EIC'), vru: N('VRU'), combat: N('Battle'), pirate: N('Pirate'), bl: N('Black Light'), other: N('More') };

async function weMaps(area, b) {
  const r = await act(() => api('/api/world/section?section=maps&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'maps') return;
  WE_MAPS = r.maps;
  await alienList();
  const f = DE.sec.hr || (DE.sec.hr = {});
  f.tool = f.tool || 'sec'; f.layer = f.layer || { gridline: true, block: true, safe: true, portal: true, region: true, in: true };
  if (!f.selected || !r.maps.some(x => x.id === f.selected)) f.selected = r.maps[0]?.id;
  const groups = {};
  r.maps.forEach(x => (groups[x.company] = groups[x.company] || []).push(x));
  const entries = h('div', { class: 'we-map-list' }, Object.entries(groups).map(([fi, xs]) => h('div', { class: 'we-map-group' },
    h('div', { class: 'we-map-group-name f-' + fi }, T(MAP_COMPANY[fi] || fi)),
    h('div', { class: 'we-map-group-chips' }, xs.map(x => h('button', { type: 'button', class: 'we-map-chip f-' + x.company + (x.id === f.selected ? ' on' : '') + (x.changed ? ' changed' : ''),
      title: T('{0} aliens', fmtN(x.alien)), onclick: () => { f.selected = x.id; f.object = null; weRenderSection(); } }, x.name))))));
  const canvas = h('div', { class: 'we-canvas-card' }), panel = h('div', { class: 'we-map-panel' });
  fill(area, h('div', { class: 'card we-map-card' }, weTitle(b), entries, h('div', { class: 'we-map' }, canvas, panel)));
  const hm = await act(() => api('/api/world/map?world=' + encodeURIComponent(DE.did) + '&id=' + f.selected)); if (!hm || DE.section !== 'maps') return;
  mapEditor(hm, canvas, panel, f);
}

function mapEditor(hm, canvas, panel, f) {
  const [W, H] = hm.size, layout = JSON.parse(JSON.stringify(hm.layout || {}));
  layout.safe = layout.safe || []; layout.lairs = layout.lairs || {}; layout.portals = layout.portals || {};
  const npc = hm.npc.map(g => Object.assign({}, g));
  const aliens = tip => (DE.alien || []).find(u => u.tip === tip);
  const saveNpc = () => { wePatch('npc.json', jp('maps', hm.id, 'npc'), npc.map(g => g.region ? { tip: g.tip, count: g.count, region: g.region } : { tip: g.tip, count: g.count })); markSelected(); };
  const saveLayout = () => { const d = JSON.parse(JSON.stringify(layout)); if (!d.safe.length) delete d.safe; if (!Object.keys(d.lairs).length) delete d.lairs;
    if (!Object.keys(d.portals).length) delete d.portals; wePatch('map_layout.json', jp('maps', hm.id), d); markSelected(); };
  const markSelected = () => { const c = document.querySelector('.we-map-chip.on'); if (c) c.classList.add('changed'); };

  // ---- canvas (SVG, game units)
  const svg = document.createElementNS(SVGNS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('class', 'de-svg');
  svg.style.setProperty('--s', W / 21000);      // label size follows the map scale
  const el = (tag, at, ...kids) => { const e = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(at || {})) e.setAttribute(k, v); kids.forEach(k => k && e.append(k)); return e; };
  const S1 = W / 21000;            // scale: at 2x map the markers grow too
  // top-down marker (images/map_<name>.webp, OP-011): center (x, y), size in game units
  const beacon = (name, x, y, size) => el('image', { href: 'images/map_' + name + '.webp', x: x - size * S1 / 2, y: y - size * S1 / 2, width: size * S1, height: size * S1, class: 'beacon' });
  const point = e => { const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY; const q = p.matrixTransform(svg.getScreenCTM().inverse()); return [Math.round(Math.max(0, Math.min(W, q.x))), Math.round(Math.max(0, Math.min(H, q.y)))]; };
  let drag = null;
  const dragStart = (e, obj, update, finished) => { e.stopPropagation(); e.preventDefault(); f.object = obj; drag = { update, finished, moved: false }; svg.setPointerCapture(e.pointerId); renderMapPanel(); render(); };
  svg.addEventListener('pointermove', e => { if (!drag) return; drag.moved = true; drag.update(point(e)); render(); });
  svg.addEventListener('pointerup', () => { if (drag) { const s = drag; drag = null; if (s.moved) s.finished(); renderMapPanel(); } });
  svg.addEventListener('pointerdown', async e => {
    if (e.target !== svg && !e.target.classList.contains('we-ground')) return;
    const [x, y] = point(e);
    if (f.tool === 'safe') { layout.safe.push([x, y, 1500 * S1 | 0]); f.object = { type: 'safe', i: layout.safe.length - 1 }; saveLayout(); }
    else if (f.tool === 'region' || f.tool === 'in') {
      const candidates = f.tool === 'region' ? npc.filter(g => !g.region) : npc;
      if (!candidates.length) return toast(f.tool === 'region' ? T('Every type has a zone. Add an alien to the list first.') : T('Add an alien to the list first.'), 'info');
      const sec = candidates.length === 1 ? candidates[0] : await new Promise(res => popMenuAt(e.clientX, e.clientY, candidates.map(g => ({ label: npcName(aliens(g.tip)) + ' ×' + g.count, ic: 'alien', fn: () => res(g) }))));
      if (!sec) return;
      if (f.tool === 'region') { sec.region = [x, y, 2500 * S1 | 0]; f.object = { type: 'region', tip: sec.tip }; saveNpc(); }
      else { (layout.lairs[sec.tip] = layout.lairs[sec.tip] || []).push([x, y]); f.object = { type: 'in', tip: sec.tip, i: layout.lairs[sec.tip].length - 1 }; saveLayout(); }
    } else { f.object = null; }
    renderMapPanel(); render();
  });
  const render = () => {
    fill(svg);
    svg.append(el('rect', { x: 0, y: 0, width: W, height: H, class: 'we-ground' }));
    if (f.layer.gridline) for (let x = 1000; x < W; x += 1000) svg.append(el('line', { x1: x, y1: 0, x2: x, y2: H, class: x % 5000 ? 'iz' : 'iz thick' }));
    if (f.layer.gridline) for (let y = 1000; y < H; y += 1000) svg.append(el('line', { x1: 0, y1: y, x2: W, y2: y, class: y % 5000 ? 'iz' : 'iz thick' }));
    if (f.layer.block) hm.obstacles.forEach(([x0, y0, x1, y1]) => svg.append(el('rect', { x: x0, y: y0, width: x1 - x0, height: y1 - y0, class: 'block' })));
    if (hm.station) { const [sx, sy] = hm.station; svg.append(el('circle', { cx: sx, cy: sy, r: 1800 * S1, class: 'station-area' }), beacon('station', sx, sy, 1100),
      el('text', { x: sx, y: sy + 860 * S1, class: 'tag' }, document.createTextNode(T('Station')))); }
    if (hm.structure) svg.append(beacon('quest_giver', hm.structure[0], hm.structure[1], 700));
    if (f.layer.safe) layout.safe.forEach((z, i) => { const on = f.object?.type === 'safe' && f.object.i === i;
      const c = el('circle', { cx: z[0], cy: z[1], r: z[2], class: 'safe' + (on ? ' on' : '') });
      c.addEventListener('pointerdown', e => f.tool === 'sec' && dragStart(e, { type: 'safe', i }, ([x, y]) => { z[0] = x; z[1] = y; }, saveLayout));
      svg.append(c, beacon('safe', z[0], z[1], 520)); if (on) svg.append(handle(z, () => saveLayout())); });
    if (f.layer.region) npc.filter(g => g.region).forEach(g => { const z = g.region, on = f.object?.type === 'region' && f.object.tip === g.tip;
      const gr = el('g', { class: 'region' + (on ? ' on' : '') + (aliens(g.tip)?.aggressive ? ' aggressive' : '') });
      gr.append(el('circle', { cx: z[0], cy: z[1], r: z[2] }), el('text', { x: z[0], y: z[1], class: 'label centered' }, document.createTextNode(npcName(aliens(g.tip)) + ' ×' + g.count)));
      gr.addEventListener('pointerdown', e => f.tool === 'sec' && dragStart(e, { type: 'region', tip: g.tip }, ([x, y]) => { z[0] = x; z[1] = y; }, saveNpc));
      svg.append(gr); if (on) svg.append(handle(z, () => saveNpc())); });
    if (f.layer.in) Object.entries(layout.lairs).forEach(([tip, pts]) => pts.forEach((p, i) => { const on = f.object?.type === 'in' && f.object.tip === tip && f.object.i === i;
      const pg = el('g', { class: 'in' + (on ? ' on' : '') }, el('circle', { cx: p[0], cy: p[1], r: 420 * S1, class: 'in-halo' }), beacon('in', p[0], p[1], 720));
      pg.addEventListener('pointerdown', e => f.tool === 'sec' && dragStart(e, { type: 'in', tip, i }, ([x, y]) => { p[0] = x; p[1] = y; }, saveLayout));
      svg.append(pg, el('text', { x: p[0], y: p[1] + 620 * S1, class: 'label lowercase' }, document.createTextNode(npcName(aliens(tip))))); }));
    if (f.layer.portal) hm.portals.forEach(g => { const on = f.object?.type === 'portal' && f.object.key === g.key, r = 330 * S1;
      const gr = el('g', { class: 'portal' + (on ? ' on' : '') + (layout.portals[g.key] ? ' moved' : '') });
      gr.append(el('circle', { cx: g.x, cy: g.y, r: r * 1.9, class: 'portal-area' }), el('circle', { cx: g.x, cy: g.y, r: r * 1.25, class: 'portal-halo' }), beacon('portal', g.x, g.y, 900),
        el('text', { x: g.x, y: g.y - r * 2.3, class: 'tag' }, document.createTextNode('→ ' + g.target)));
      gr.addEventListener('pointerdown', e => f.tool === 'sec' && dragStart(e, { type: 'portal', key: g.key }, ([x, y]) => { g.x = x; g.y = y; layout.portals[g.key] = [x, y]; }, saveLayout));
      svg.append(gr); });
  };
  // radius handle (selected circle): drag from its right edge
  const handle = (z, finished) => { const t = el('circle', { cx: z[0] + z[2], cy: z[1], r: 160 * S1, class: 'handle' });
    t.addEventListener('pointerdown', e => dragStart(e, f.object, ([x, y]) => { z[2] = Math.max(200, Math.round(Math.hypot(x - z[0], y - z[1]))); }, finished)); return t; };

  const tools = h('div', { class: 'we-tools' }, h('div', { class: 'seg' }, MAP_TOOL.map(([k, name, iconEl]) => h('button', { class: f.tool === k ? 'on info' : '', title: T(name),
    onclick: e => { f.tool = k; e.currentTarget.parentNode.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === e.currentTarget)); e.currentTarget.parentNode.querySelectorAll('button').forEach(x => x.classList.toggle('info', x === e.currentTarget)); svg.dataset.tool = k; hint(); } },
      k === 'in' || k === 'safe' ? art('map_' + k, 'we-tool-icon') : icon(iconEl)))),
    h('span', { class: 'we-tool-tip small muted', id: 'we-tool-tip' }), h('span', { class: 'spacer' }),
    btn('', ev => popMenu(ev.currentTarget, MAP_LAYER.map(([k, name]) => ({ label: T(name) + (f.layer[k] ? '  ✓' : ''), ic: f.layer[k] ? 'check' : 'layers', fn: () => { f.layer[k] = !f.layer[k]; render(); } }))), 'sm ghost icon', 'layers', { title: T('Layers') }));
  const hint = () => { const e = $('#we-tool-tip'); if (e) e.textContent = { sec: T("Drag objects; change the selected circle's radius with the dot on its edge."),
    region: T('Click the map: the alien type you chose spawns inside this circle.'), in: T("Click the map: the type's fixed spawn point (aliens appear here)."),
    safe: T('Click the map: safe zone (aliens neither attack nor spawn).') }[f.tool]; };
  svg.dataset.tool = f.tool;
  fill(canvas, tools, h('div', { class: 'we-svg-wrap' }, svg), h('div', { class: 'we-canvas-bottom small muted' },
    h('span', null, hm.name + ' · ' + fmtN(W) + ' × ' + fmtN(H)), h('span', { class: 'spacer' }),
    h('span', { class: 'we-legend' }, art('map_portal'), T('Portal'), art('map_safe'), T('Safe'), h('i', { class: 'l-zone' }), T('Spawn zone'), art('map_in'), T('Lair'), h('i', { class: 'l-obstacle' }), T('Obstacle'))));
  hint(); render();

  // ---- right panel: selected object or spawn list
  const renderMapPanel = () => {
    const n = f.object, out = [];
    if (n) {
      const back = btn(T('Deselect'), () => { f.object = null; renderMapPanel(); render(); }, 'sm ghost', 'arrowL');
      if (n.type === 'portal') {
        const g = hm.portals.find(x => x.key === n.key);
        out.push(h('div', { class: 'we-subtitle' }, T('Portal → {0}', g.target)), position(g, v => { g.x = v[0]; g.y = v[1]; layout.portals[g.key] = v; saveLayout(); render(); }),
          layout.portals[g.key] ? btn(T('Return to the standard position'), () => { delete layout.portals[g.key]; saveLayout(); toast(T('The portal is at its standard position (visible after you refresh the page).'), 'info'); }, 'sm ghost', 'undo') : null);
      } else if (n.type === 'safe') {
        const z = layout.safe[n.i];
        out.push(h('div', { class: 'we-subtitle' }, T('Safe zone')), position(z, v => { z[0] = v[0]; z[1] = v[1]; saveLayout(); render(); }),
          h('div', { class: 'we-field-row' }, h('label', null, T('Radius')), weNumber(z[2], v => { z[2] = v; saveLayout(); render(); }, { min: 100, max: 6000, step: 100 })),
          btn(T('Delete the zone'), () => { layout.safe.splice(n.i, 1); f.object = null; saveLayout(); renderMapPanel(); render(); }, 'sm danger', 'trash'));
      } else if (n.type === 'region') {
        const g = npc.find(x => x.tip === n.tip);
        out.push(h('div', { class: 'we-subtitle' }, T('Spawn zone')), h('div', { class: 'row', style: { gap: '8px' } }, npcIcon(aliens(g.tip), 32), h('b', null, npcName(aliens(g.tip)) + ' ×' + g.count)),
          position(g.region, v => { g.region[0] = v[0]; g.region[1] = v[1]; saveNpc(); render(); }),
          h('div', { class: 'we-field-row' }, h('label', null, T('Radius')), weNumber(g.region[2], v => { g.region[2] = v; saveNpc(); render(); }, { min: 200, max: 15000, step: 100 })),
          h('p', { class: 'small muted' }, T('Aliens spawn and respawn inside this circle; then they roam the map.')),
          btn(T('Remove the zone (scatter over the map)'), () => { delete g.region; f.object = null; saveNpc(); renderMapPanel(); render(); }, 'sm danger', 'trash'));
      } else if (n.type === 'in') {
        const p = layout.lairs[n.tip][n.i];
        out.push(h('div', { class: 'we-subtitle' }, T('Lair: {0}', npcName(aliens(n.tip)))), position(p, v => { p[0] = v[0]; p[1] = v[1]; saveLayout(); render(); }),
          h('p', { class: 'small muted' }, T('Aliens of this type spawn only in their lairs (in a free one if there are several).')),
          btn(T('Delete the lair'), () => { layout.lairs[n.tip].splice(n.i, 1); if (!layout.lairs[n.tip].length) delete layout.lairs[n.tip]; f.object = null; saveLayout(); renderMapPanel(); render(); }, 'sm danger', 'trash'));
      }
      fill(panel, h('div', { class: 'stack', style: { gap: '10px' } }, back, ...out));
      return;
    }
    const total = npc.reduce((a, g) => a + g.count, 0);
    const row = g => { const u = aliens(g.tip);
      return h('div', { class: 'we-spawn' }, npcIcon(u, 34), h('div', { class: 'we-spawn-name' }, h('b', { title: npcName(u) }, npcName(u)),
        h('div', { class: 'small muted' }, u?.aggressive ? T('Hostile') : T('Peaceful'), g.region ? ' · ' + T('in zone') : '', layout.lairs[g.tip] ? ' · ' + T('{0} lairs', layout.lairs[g.tip].length) : ''),
        weNumber(g.count, v => { g.count = v; saveNpc(); totalEl.textContent = T('{0} aliens', fmtN(npc.reduce((a, x) => a + x.count, 0))); render(); }, { max: 300, width: 52 })),
        h('div', { class: 'we-spawn-action' },
          btn('', () => { if (g.region) { f.object = { type: 'region', tip: g.tip }; } else { g.region = [W / 2 | 0, H / 2 | 0, 2500 * S1 | 0]; f.object = { type: 'region', tip: g.tip }; saveNpc(); } renderMapPanel(); render(); },
            'sm ghost icon' + (g.region ? ' on' : ''), 'target', { title: g.region ? T('Select the zone') : T('Add spawn zone') }),
          btn('', () => { npc.splice(npc.indexOf(g), 1); saveNpc(); renderMapPanel(); render(); }, 'sm ghost icon', 'x', { title: T('Remove from list') })));
    };
    const totalEl = h('span', { class: 'badge info' }, T('{0} aliens', fmtN(total)));
    const std = hm.standard;
    fill(panel, h('div', { class: 'stack', style: { gap: '10px' } },
      h('div', { class: 'row between' }, h('div', { class: 'we-subtitle', style: { margin: 0 } }, T('Spawning aliens')), totalEl),
      npc.length ? h('div', { class: 'stack', style: { gap: '6px' } }, npc.map(row)) : h('div', { class: 'small muted' }, T('No aliens spawn on this map.')),
      btn(T('Add alien'), async () => { const u = await pickAlien(T('Add an alien to the map')); if (!u) return;
        const v = npc.find(g => g.tip === u.tip); if (v) v.count += 5; else npc.push({ tip: u.tip, count: 10 }); saveNpc(); renderMapPanel(); render(); }, 'sm primary', 'plus'),
      h('div', { class: 'we-subtitle' }, T('Bonus boxes')),
      h('div', { class: 'we-field-row' }, art('source_credits', 'we-reward-icon'), weNumber(hm.bonus_boxes, v => { hm.bonus_boxes = v; wePatch('npc.json', jp('maps', hm.id, 'bonus_boxes'), v); markSelected(); }, { max: 300, width: 60 }),
        weStd(std.bonus_boxes, hm.bonus_boxes, () => { hm.bonus_boxes = std.bonus_boxes; wePatch('npc.json', jp('maps', hm.id, 'bonus_boxes'), std.bonus_boxes); renderMapPanel(); })),
      h('p', { class: 'small muted' }, T('Quantities are multiplied by the alien count and box abundance multipliers in Game Settings.')),
      oreBlock(hm, markSelected),
      (hm.changed.npc || hm.changed.layout || hm.changed.bonus_boxes || hm.ore.special) ? btn(T('Reset the map to standard'), async () => {
        if (!await confirmBox(T('Reset {0} to standard?', hm.name), T('The spawn list, zones, lairs, safe zones, portal locations and ores return to standard.'), { ok: T('Reset to standard'), danger: true })) return;
        for (const [d, y] of [['npc.json', jp('maps', hm.id, 'npc')], ['npc.json', jp('maps', hm.id, 'bonus_boxes')], ['map_layout.json', jp('maps', hm.id)], ['items.json', hm.ore.route]]) await weRevert(d, y);
        weRenderSection(); }, 'sm ghost', 'undo') : null));
  };
  const position = (v, cb) => h('div', { class: 'we-field-row' }, h('label', null, T('Position')), weNumber(v[0], x => cb([x, v[1]]), { max: W, step: 100, width: 76 }),
    weNumber(v[1], y => cb([v[0], y]), { max: H, step: 100, width: 76 }));
  renderMapPanel();
}
function popMenuAt(x, y, items) {
  const a = h('span', { style: { position: 'fixed', left: x + 'px', top: y + 'px', width: '1px', height: '1px' } }); document.body.append(a);
  popMenu(a, items); setTimeout(() => a.remove(), 0);
}

// ================================================================== QUESTS
const QU_KIND = { 6: ['alien', N('Kill'), 'npc'], 27: ['alien', N('Kill (total)'), 'npc'], 67: ['box', N('Collect'), 'item'], 34: ['map', N('Go to map'), 'map'],
  52: ['cart', N('Sell ore'), 'ore'], 55: ['gift', N('Collect bonus boxes'), null], 51: ['box', N('Collect cargo boxes'), null], 28: ['users', N('Defeat a player'), null],
  2: ['clock', N('Time limit'), 'duration'], 63: ['clock', N('Real-time duration'), 'duration'], 3: ['clock', N('Stay on the map'), 'duration'], 62: ['flag', N('Return to the quest giver'), null],
  53: ['star', N('Reach a level'), null], 35: ['x', N('Die'), null], 42: ['link', N('Use a portal'), null], 80: ['ring', N('Complete a Galaxy Gate'), null],
  13: ['zap', N('Travel distance'), null], 7: ['zap', N('Deal damage'), null], 9: ['shield', N('Take damage'), null],
  8: ['shield', N('Damage limit'), null], 10: ['shield', N('Stay alive'), null], 12: ['zap', N('Travel distance'), null], 21: ['x', N('Forbidden ammunition'), null],
  22: ['zap', N('Use ammunition'), null], 23: ['box', N('Collect ore from cargo boxes'), null], 24: ['box', N("Take another pilot's cargo"), null],
  29: ['zap', N('Damage aliens'), null], 30: ['zap', N('Damage players'), null], 40: ['x', N("Don't damage other players"), null],
  68: ['ring', N('Complete the starter gate'), null], 70: ['target', N('Put an item in the action bar'), null], 72: ['lab', N('Upgrade with ore in the laboratory'), null],
  75: ['flag', N('Visit a building at the station'), null], 76: ['lab', N('Upgrade a Skylab module'), null], 85: ['box', N('Build in the Assembly'), null],
  89: ['box', N('Use items'), null] };
const QU_FILTER = [['all', N('All')], ['main', N('Main quests')], ['repeat', N('Daily and weekly')], ['event', N('Event')], ['changed', N('Modified')], ['new', N('New')], ['off', N('Off')]];
const ORE_OLD = { 1: 'resource_ore_prometium', 2: 'resource_ore_endurium', 3: 'resource_ore_terbium', 4: 'resource_ore_xenomit', 11: 'resource_ore_prometid',
  12: 'resource_ore_duranium', 13: 'resource_ore_promerium', 14: 'resource_ore_seprom', 15: 'resource_ore_palladium', 42: 'resource_ore_osmium' };

// map in a quest match: "@1-1" -> 1-1; "@own X-3" -> own X-3 (resolved by company)
function mapLabel(x) {
  x = String(x).replace(/^@/, '');
  const m = x.match(/^(own|enemy|any) (.+)$/);
  return m ? T({ own: N('Own {0}'), enemy: N('Enemy {0}'), any: N('Any {0}') }[m[1]], m[2]) : x;
}
// the condition's target (what): alien, item, ore, map names
function conditionTarget(c) {
  const t = QU_KIND[c.type], es = c.matches || [];
  if (!t) return '';
  if (t[2] === 'npc') return es.map(k => npcName((DE.alien || []).find(u => String(u.npc_id) === String(k))) || k).join(', ') || T('alien');
  if (t[2] === 'item') return es.map(itemName).join(', ');
  if (t[2] === 'ore') return es.map(k => ORE_OLD[k] ? itemName(ORE_OLD[k]) : k).join(', ');
  if (t[2] === 'map') return es.map(mapLabel).join(', ');
  return '';
}
function conditionText(c) {
  const t = QU_KIND[c.type];
  if (!t) return T('Custom condition (type {0})', c.type);
  if (t[2] === 'map') return conditionTarget(c);
  const target = t[2] === 'duration' ? fmtDur(c.target / 1000) : fmtN(c.target), ne = conditionTarget(c);
  return ne ? T('{0} {1}', target, ne) : target;
}

async function weQuests(area, b) {
  await alienList();
  const r = await act(() => api('/api/world/section?section=quests&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'quests') return;
  const f = DE.sec.quests || (DE.sec.quests = { q: '', filter_by: 'main', selected: null, cap: 150 });
  const entries = h('div', { class: 'we-quest-list' }), detail = h('div', { class: 'we-detail' });
  const eligible = g => ({ all: true, main: !g.pool && !g.event && g.kinds.includes(2), repeat: g.pool || g.kinds.some(t => t === 3 || t === 6),
    event: g.event || g.kinds.includes(5), changed: g.changed, new: g.new, off: g.off })[f.filter_by];
  const listed = () => {
    const s = f.q.trim().toLowerCase();
    return r.quests.filter(g => eligible(g) && (!s || g.name.toLowerCase().includes(s) || String(g.id) === s));
  };
  // every quest of the open filter and search, also those behind "more quests"
  const switchAll = async off => {
    const did = DE.did, ids = listed().filter(g => g.off !== off).map(g => g.id);
    if (!await confirmBox(off ? T('Turn off {0} quests?', fmtN(ids.length)) : T('Turn on {0} quests?', fmtN(ids.length)),
      off ? T('Pilots and bots can no longer take them. Quests already in progress can still be finished.') : T('Pilots and bots who meet the conditions can take them again.'),
      { ok: off ? T('Turn off') : T('Turn on') })) return;
    weSaveStatus('saving');
    const x = await act(() => api('/api/world/quests_off', { world: did, ids, off }));
    if (did !== DE.did) return;                 // another world was opened meanwhile
    if (!x) return weSaveStatus('ready');
    DE.summary = Object.assign(DE.summary, x.summary); weMenuCount(); weWarning(); weSaveStatus('saved');
    r.quests = x.quests;
    if (!listed().some(g => g.id === f.selected)) f.selected = null;
    if (DE.section === 'quests') render();
  };
  const bulk = h('div', { class: 'row between wrap', style: { gap: '8px', margin: '0 0 12px' } });
  const render = () => {
    const l = listed(), nOff = l.filter(g => g.off).length;
    fill(bulk, h('span', { class: 'small muted' }, T('{0} quests, {1} off', fmtN(l.length), fmtN(nOff))), h('div', { class: 'row wrap', style: { gap: '8px' } },
      nOff < l.length ? btn(T('Turn off all {0}', fmtN(l.length - nOff)), () => switchAll(true), 'sm') : null, nOff ? btn(T('Turn on all {0}', fmtN(nOff)), () => switchAll(false), 'sm') : null));
    fill(entries, ...l.slice(0, f.cap).map(g => h('button', { type: 'button', class: 'we-quest' + (f.selected === g.id ? ' on' : '') + (g.changed ? ' changed' : '') + (g.off ? ' off' : ''),
      onclick: () => { f.selected = g.id; render(); } }, h('span', { class: 'we-lv' }, g.level || '—'),
      h('div', { class: 'we-quest-name' }, h('b', null, g.name), h('div', { class: 'small muted ellipsis' }, g.conditions.slice(0, 3).map(c => (QU_KIND[c.type] ? T(QU_KIND[c.type][1]) : '?') + ' ' + conditionText(c)).join(' · '))),
      h('div', { class: 'we-quest-reward' }, g.rewards.slice(0, 3).map(([l]) => gameIcon(l, 22, null, 'gift'))),
      g.new ? badge(T('New'), 'orange') : g.off ? badge(T('Off'), '') : null)),
      l.length > f.cap ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { f.cap += 300; render(); } }, T('{0} more quests', fmtN(l.length - f.cap))) : null,
      !l.length ? h('div', { class: 'empty small muted' }, T('No matching quests.')) : null);
    if (!f.selected && l[0]) f.selected = l[0].id;
    if (f.selected) questDetail(f.selected, detail, g2 => { Object.assign(r.quests.find(x => x.id === g2.id) || {}, g2); render(); });
    else fill(detail, h('div', { class: 'empty muted' }, T('Pick a quest from the left.')));
  };
  const seg = h('div', { class: 'seg' }, QU_FILTER.map(([k, name]) => h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; f.selected = null; weRenderSection(); } }, T(name))));
  fill(area, h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '200px' }, placeholder: T('Search quests…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } }),
    btn(T('New quest'), () => newQuest(), 'primary', 'plus')), h('div', { style: { margin: '12px 0' } }, seg), bulk, h('div', { class: 'we-two-col wide' }, entries, detail)));
  render();
}

async function questDetail(qid, box, updated) {
  if (box.dataset.q !== String(qid)) fill(box, h('div', { class: 'empty' }, h('div', { class: 'spin', style: { margin: '30px auto' } })));
  box.dataset.q = qid;
  const g = await act(() => api('/api/world/quest?world=' + encodeURIComponent(DE.did) + '&id=' + qid)); if (!g || box.dataset.q !== String(qid)) return;
  const std = g.standard, did = DE.did;
  const save = async (changes, regenerate = true) => {
    weSaveStatus('saving');
    const x = await act(() => api('/api/world/quest', { world: did, id: qid, changes }));
    if (!x) return weSaveStatus('ready');
    if (did !== DE.did) return;                 // a delayed change finished after another world opened
    const summary = await api('/api/world?world=' + encodeURIComponent(DE.did)).catch(() => null); if (summary) { DE.summary = summary; weMenuCount(); weWarning(); }
    weSaveStatus('saved'); updated({ id: x.id, rewards: x.rewards, level: x.level, conditions: x.conditions.map(c => ({ type: c.type, target: c.target, matches: c.matches })), changed: x.changed, off: x.off, name: x.name });
    if (regenerate) questDetail(qid, box, updated);
  };
  let timer = null;
  const delay = (fn, ms = 500) => { clearTimeout(timer); weSaveStatus('saving'); timer = setTimeout(fn, ms); };
  const condition = (c, i) => {
    const t = QU_KIND[c.type] || ['info', N('Custom condition'), null], kind = t[2], sc = std?.conditions?.[i];
    const subMaps = (c.sub.find(a => a.type === 77) || {}).matches || [];
    const pickTarget = async () => {
      let es = null;
      if (kind === 'npc') { const u = await pickAlien(T('Which alien?'), { with_id: true }); if (u) es = [String(u.npc_id)]; }
      else if (kind === 'item') { const l = await pickItem(T('Which item should be collected?')); if (l) es = [l]; }
      else if (kind === 'ore') { const l = await new Promise(res => popMenu(box.querySelector('.we-condition[data-i="' + i + '"] .we-condition-target'), Object.entries(ORE_OLD).map(([k, loot]) => ({ label: itemName(loot), ic: 'box', fn: () => res([k]) })))); es = l; }
      else if (kind === 'map') { const l = await pickMap(T('Which map?'), [], { multi: false }); if (l) es = l; }
      if (es) save({ conditions: [{ id: c.id, matches: es }] });
    };
    const mapRestriction = async () => { const l = await pickMap(T('Only on these maps'), subMaps.map(x => String(x).replace(/^@/, ''))); if (l) save({ conditions: [{ id: c.id, map: l }] }); };
    return h('div', { class: 'we-condition', 'data-i': i }, h('div', { class: 'we-condition-icon' }, icon(t[0])),
      h('div', { class: 'we-condition-body' }, h('div', { class: 'small muted' }, T(t[1])),
        h('div', { class: 'row wrap', style: { gap: '8px' } },
          kind === 'duration' ? h('span', { class: 'we-condition-text' }, fmtDur(c.target / 1000)) : c.type === 34 ? null : weNumber(c.target, v => delay(() => save({ conditions: [{ id: c.id, target: v }] }, false)), { min: 0, max: 1e7, width: 70 }),
          kind && kind !== 'duration' ? h('button', { type: 'button', class: 'chip link we-condition-target', onclick: pickTarget, title: T('Switch') },
            kind === 'item' ? gameIcon(c.matches[0], 20, null, 'box') : kind === 'npc' ? npcIcon((DE.alien || []).find(u => String(u.npc_id) === String(c.matches[0])), 20) : icon(t[0]),
            conditionTarget(c) || T('Select'), icon('edit')) : null,
          ['npc', 'item', null].includes(kind) && c.type !== 62 ? h('button', { type: 'button', class: 'chip link', onclick: mapRestriction, title: T('Map restriction') }, icon('map'),
            subMaps.length ? subMaps.map(mapLabel).join(', ') : T('On every map')) : null,
          sc && sc.target !== c.target && kind !== 'duration' ? weStd(sc.target, c.target, () => save({ conditions: [{ id: c.id, target: sc.target }] })) : null)));
  };
  const reward = ([l, n], i) => h('div', { class: 'we-reward-chip' }, gameIcon(l, 36, null, 'gift'), h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis', title: l }, itemName(l)),
    weNumber(n, v => { g.rewards[i][1] = Math.max(1, v); delay(() => save({ rewards: g.rewards }, false)); }, { min: 1, max: 1e9, width: 84 })),
    btn('', () => { g.rewards.splice(i, 1); save({ rewards: g.rewards }); }, 'sm ghost icon', 'x', { title: T('Remove reward') }));
  const fast = [['currency_credits', 10000], ['currency_uridium', 500], ['currency_experience', 5000], ['currency_honour', 100]];
  fill(box, h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'we-detail-head' }, h('div', { class: 'we-quest-badge' }, icon('target')), h('div', { style: { flex: 1, minWidth: 0 } },
      g.new ? h('input', { class: 'input we-name-input', value: g.name, maxlength: 60, onchange: e => save({ name: e.target.value }) }) : h('div', { class: 'de-h3' }, g.name),
      h('div', { class: 'small muted' }, T('Quest {0}', g.id), g.new ? ' · ' + T('Belongs to this world') : '', g.changed && !g.new ? ' · ' + T('modified') : ''))),
    h('div', { class: 'we-subtitle' }, T('In-game text')),
    field(T('Title'), h('input', { class: 'input', value: g.title, maxlength: 80, placeholder: g.new ? T('No title') : T("The game's own title"),
      onchange: e => save({ title: e.target.value }) })),
    field(T('Description'), h('textarea', { class: 'input', rows: 3, maxlength: 600, placeholder: T("The game's own description"), onchange: e => save({ description: e.target.value }) }, g.description)),
    h('div', { class: 'small dim' }, T("If you leave it empty, the game's own text is shown. The title and description are shown in the game by the OpenOrbit plugin (BepInEx).")),
    h('div', { class: 'we-field-row' }, h('label', null, T('Required level')), weNumber(g.level, v => delay(() => save({ level: v }, false)), { min: 0, max: 40, width: 56 }),
      std ? weStd(std.level, g.level, () => save({ level: std.level })) : null),
    h('div', { class: 'we-field-row' }, h('label', null, T('Quest is listed')), h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: !g.off, onchange: e => save({ off: !e.target.checked }) }), h('span')),
      h('span', { class: 'small muted' }, g.off ? T('Off: not shown at the quest giver (can still be finished if already in progress).') : T('On: any pilot who meets the conditions can take it.'))),
    h('div', { class: 'we-subtitle' }, T('Objectives')),
    g.conditions.length ? h('div', { class: 'stack', style: { gap: '8px' } }, g.conditions.map(condition)) : h('div', { class: 'small muted' }, T('This quest has no objectives.')),
    h('div', { class: 'we-subtitle' }, T('Rewards')),
    h('div', { class: 'we-rewards' }, g.rewards.map(reward),
      h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickItem(T('Add reward')); if (!l) return; g.rewards.push([l, l.startsWith('currency_') ? 1000 : 1]); save({ rewards: g.rewards }); } }, icon('plus'), T('Add reward'))),
    h('div', { class: 'chips' }, fast.map(([l, n]) => h('button', { type: 'button', class: 'chip link', onclick: () => { const v = g.rewards.find(o => o[0] === l); if (v) v[1] += n; else g.rewards.push([l, n]); save({ rewards: g.rewards }); } },
      icon('plus'), fmtN(n) + ' ' + itemName(l)))),
    std && JSON.stringify(std.rewards) !== JSON.stringify(g.rewards) ? h('div', null, weStd(std.rewards, g.rewards, () => save({ rewards: std.rewards }), o => T('{0} rewards', o.length))) : null,
    h('div', { class: 'we-subtitle' }, T('Prerequisites')),
    h('div', { class: 'chips' }, g.previous.map(x => h('span', { class: 'chip' }, icon('target'), g.names[x] || x,
      h('button', { type: 'button', class: 'we-chip-x', onclick: () => save({ previous: g.previous.filter(y => y !== x) }) }, icon('x')))),
      h('button', { type: 'button', class: 'chip link', onclick: async () => { const q = await pickQuest(); if (q) save({ previous: [...g.previous, q.id] }); } }, icon('plus'), T('Add prerequisite'))),
    h('div', { class: 'row wrap', style: { gap: '8px', marginTop: '6px' } },
      g.changed && !g.new ? btn(T('Reset to standard'), async () => { if (await weRevert(_quFile(g), jp('quests', g.id))) { updated({ id: g.id, changed: false }); questDetail(qid, box, updated); } }, 'sm ghost', 'undo') : null,
      g.new ? btn(T('Delete quest'), async () => {
        if (!await confirmBox(T('Delete the quest?'), T('The quests you added to this world will be deleted.'), { ok: T('Delete'), danger: true })) return;
        const r = await wePatch('quest_extras.json', jp('quests', g.id), { $delete: true }, { ms: 0 }); if (r) { DE.sec.quests.selected = null; weRenderSection(); } }, 'sm danger', 'trash') : null)));
}
const _quFile = g => g.source === 'main' ? 'quests.json' : 'quest_extras.json';

async function pickQuest() {
  const r = await act(() => api('/api/world/section?section=quests&world=' + encodeURIComponent(DE.did))); if (!r) return null;
  return new Promise(res => {
    let q = '', done = false;
    const l = h('div', { class: 'we-quest-list short' });
    const render = () => { const s = q.trim().toLowerCase();
      fill(l, ...r.quests.filter(g => !s || g.name.toLowerCase().includes(s)).slice(0, 120).map(g => h('button', { type: 'button', class: 'we-quest', onclick: () => { done = true; m.close(); res(g); } },
        h('span', { class: 'we-lv' }, g.level || '—'), h('div', { class: 'we-quest-name' }, h('b', null, g.name))))); };
    const m = modal({ title: T('Prerequisite quest'), onclose: () => { if (!done) res(null); }, body: h('div', { class: 'stack', style: { gap: '10px' } },
      h('input', { class: 'input', placeholder: T('Search quests…'), oninput: e => { q = e.target.value; render(); } }), l) });
    render();
  });
}

// new quest wizard: 1 goals, 2 rewards, 3 name and level
const QU_TEMPLATE = [['hunt', 'alien', N('Hunt'), N('Kill aliens')], ['collect', 'box', N('Collect'), N('Collect items or ore')], ['exploring', 'map', N('Explore'), N('Go to a map')],
  ['sell', 'cart', N('Trade'), N('Sell ore')], ['box', 'gift', N('Bonus box'), N('Collect bonus boxes')], ['cargo', 'box', N('Cargo'), N('Collect cargo boxes')]];
function newQuest() {
  const g = { name: '', level: 1, targets: [], rewards: [['currency_credits', 10000], ['currency_experience', 2000]] };
  let step = 0;
  const body = h('div'), sub = h('div', { class: 'foot' });
  const m = modal({ title: T('New quest'), wide: true, body: body });
  m.box.append(sub);
  const targetRow = (x, i) => {
    const s = QU_TEMPLATE.find(y => y[0] === x.type);
    const sec = async () => {
      if (x.type === 'hunt') { const u = await pickAlien(T('Which alien?'), { with_id: true }); if (u) { x.matches = [String(u.npc_id)]; x.tag = npcName(u); x.icon = u; } }
      else if (x.type === 'collect') { const l = await pickItem(T('Which item should be collected?')); if (l) { x.matches = [l]; x.tag = itemName(l); x.loot = l; } }
      else if (x.type === 'sell') { const l = await new Promise(res => popMenu(body.querySelector('[data-h="' + i + '"] .we-condition-target'), Object.entries(ORE_OLD).map(([k, loot]) => ({ label: itemName(loot), ic: 'box', fn: () => res([k, loot]) })))); if (l) { x.matches = [l[0]]; x.tag = itemName(l[1]); x.loot = l[1]; } }
      else if (x.type === 'exploring') { const l = await pickMap(T('Which map?'), [], { multi: false }); if (l) { x.matches = l; x.tag = l[0]; } }
      render();
    };
    const selectable = ['hunt', 'collect', 'sell', 'exploring'].includes(x.type);
    return h('div', { class: 'we-condition', 'data-h': i }, h('div', { class: 'we-condition-icon' }, icon(s[1])), h('div', { class: 'we-condition-body' }, h('div', { class: 'small muted' }, T(s[3])),
      h('div', { class: 'row wrap', style: { gap: '8px' } }, x.type !== 'exploring' ? weNumber(x.target, v => { x.target = Math.max(1, v); }, { min: 1, max: 1e7, width: 70 }) : null,
        selectable ? h('button', { type: 'button', class: 'chip link we-condition-target' + (x.matches?.length ? '' : ' empty'), onclick: sec },
          x.loot ? gameIcon(x.loot, 20, null, 'box') : x.icon ? npcIcon(x.icon, 20) : icon(s[1]), x.tag || T('Select'), icon('edit')) : null,
        x.type !== 'exploring' ? h('button', { type: 'button', class: 'chip link', onclick: async () => { const l = await pickMap(T('Only on these maps'), x.map || []); if (l) { x.map = l; render(); } } },
          icon('map'), x.map?.length ? x.map.join(', ') : T('On every map')) : null)),
      btn('', () => { g.targets.splice(i, 1); render(); }, 'sm ghost icon', 'x'));
  };
  const render = () => {
    const steps = h('div', { class: 'we-steps' }, [N('Objectives'), N('Rewards'), N('Name and level')].map((a, i) => h('div', { class: 'we-step' + (i === step ? ' on' : i < step ? ' finished' : '') }, h('b', null, i + 1), T(a))));
    let iconEl;
    if (step === 0) iconEl = [h('p', { class: 'desc' }, T('What should the pilot do? Add one or more objectives; the quest ends when all are complete.')),
      h('div', { class: 'we-templates' }, QU_TEMPLATE.map(([k, icon2, name, is_open]) => h('button', { type: 'button', class: 'we-template', onclick: () => {
        g.targets.push({ type: k, target: k === 'exploring' ? 1 : k === 'hunt' ? 20 : k === 'sell' ? 100 : 10, matches: [] }); render();
        if (['hunt', 'collect', 'exploring'].includes(k)) setTimeout(() => body.querySelector('[data-h="' + (g.targets.length - 1) + '"] .we-condition-target')?.click(), 50); } },
        icon(icon2), h('b', null, T(name)), h('span', { class: 'small muted' }, T(is_open))))),
      g.targets.length ? h('div', { class: 'stack', style: { gap: '8px', marginTop: '14px' } }, g.targets.map(targetRow)) : null];
    else if (step === 1) iconEl = [h('p', { class: 'desc' }, T('What does the pilot earn when the quest is done?')),
      h('div', { class: 'we-rewards' }, g.rewards.map(([l, n], i) => h('div', { class: 'we-reward-chip' }, gameIcon(l, 36, null, 'gift'), h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis' }, itemName(l)),
        weNumber(n, v => { g.rewards[i][1] = Math.max(1, v); }, { min: 1, max: 1e9, width: 84 })), btn('', () => { g.rewards.splice(i, 1); render(); }, 'sm ghost icon', 'x'))),
        h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickItem(T('Add reward')); if (l) { g.rewards.push([l, l.startsWith('currency_') ? 1000 : 1]); render(); } } }, icon('plus'), T('Add reward')))];
    else iconEl = [field(T('Quest name'), h('input', { class: 'input', value: g.name, maxlength: 60, placeholder: T('e.g. Streuner Hunt'), oninput: e => { g.name = e.target.value; } })),
      h('div', { class: 'we-field-row' }, h('label', null, T('Required level')), weNumber(g.level, v => { g.level = v; }, { min: 1, max: 40, width: 56 })),
      h('div', { class: 'small muted' }, T("The quest is listed at your company's quest giver (station); the name becomes the quest's title in the game."))];
    fill(body, h('div', { class: 'stack', style: { gap: '12px' } }, steps, ...iconEl));
    const missing = step === 0 && (!g.targets.length || g.targets.some(x => ['hunt', 'collect', 'sell', 'exploring'].includes(x.type) && !x.matches?.length));
    fill(sub, btn(step ? T('Back') : T('Cancel'), () => { if (step) { step--; render(); } else m.close(); }, 'ghost', step ? 'arrowL' : null),
      step < 2 ? btn(T('Next'), () => { step++; render(); }, 'primary', 'arrowR', { disabled: missing, title: missing ? T('Choose what to do for each objective.') : null })
        : btn(T('Create quest'), async () => {
          const x = await act(() => api('/api/world/new_quest', { world: DE.did, name: g.name, level: g.level, targets: g.targets.map(y => ({ type: y.type, target: y.target, matches: y.matches, map: y.map })), rewards: g.rewards }), T('Quest created.'));
          if (!x) return;
          m.close(); DE.sec.quests = { q: '', filter_by: 'new', selected: x.id, cap: 150 };
          const summary = await api('/api/world?world=' + encodeURIComponent(DE.did)).catch(() => null); if (summary) { DE.summary = summary; weMenuCount(); weWarning(); }
          weRenderSection();
        }, 'primary', 'check'));
  };
  render();
}

// ================================================================== SHOP
async function weShop(area, b) {
  const r = await act(() => api('/api/world/section?section=shop&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'shop') return;
  const cats = Object.keys(r.categories);
  if (!cats.length) return fill(area, h('div', { class: 'card' }, weTitle(b), h('div', { class: 'empty muted' }, T('Shop catalog not found (data/responses.json).'))));
  const f = DE.sec.shop || (DE.sec.shop = { multiplier: cats[0], q: '', filter_by: 'all' });
  if (!cats.includes(f.multiplier)) f.multiplier = cats[0];
  const grid = h('div', { class: 'shop-grid we-shop' });
  const priceText = (u, p) => fmtN(u) + (p === 'C' ? ' C.' : ' U.');
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = r.categories[f.multiplier].filter(it => (f.filter_by === 'all' || (f.filter_by === 'changed' ? it.world : it.world?.on_sale === false)) && (!s || itemName(it.lootId).toLowerCase().includes(s) || it.lootId.includes(s)));
    fill(grid, ...l.map(it => { const d = it.world || {}, closed = d.on_sale === false, changed = d.price != null;
      return h('button', { type: 'button', class: 'shop-card we-shop-card' + (closed ? ' off' : '') + (it.world ? ' changed' : ''), onclick: () => editProduct(it, render) },
        gameIcon(it.lootId, 64, null, 'cart'), h('div', { class: 'shop-name', title: it.lootId }, itemName(it.lootId)),
        h('div', { class: 'shop-price ' + ((changed ? d.currency : it.currency) === 'C' ? 'cred' : 'uri') }, closed ? T('Not for sale') : priceText(changed ? d.price : it.price, changed ? d.currency : it.currency)),
        changed && !closed ? h('div', { class: 'small dim we-strikethrough' }, priceText(it.price, it.currency)) : null); }),
      !l.length ? h('div', { class: 'empty small muted' }, T('No products.')) : null);
  };
  const CAT = typeof SHP_CATEGORY !== 'undefined' ? SHP_CATEGORY : {};
  fill(area, h('div', { class: 'stack' }, h('div', { class: 'card' },
    weTitle(b, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } }),
      btn(T('Bulk price'), () => bulkPrice(r.categories[f.multiplier], render), 'sm', 'sliders')),
    h('div', { class: 'row wrap', style: { gap: '10px', marginTop: '12px' } },
      h('div', { class: 'seg' }, cats.map(c => h('button', { class: c === f.multiplier ? 'on info' : '', onclick: () => { f.multiplier = c; weRenderSection(); } }, CAT[c] ? T(CAT[c]) : c,
        r.categories[c].some(it => it.world) ? h('span', { class: 'we-dot' }) : null))),
      h('div', { class: 'seg' }, [['all', N('All')], ['changed', N('Modified')], ['off', N('Removed from sale')]].map(([k, name]) =>
        h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; weRenderSection(); } }, T(name))))),
    h('p', { class: 'small muted', style: { margin: '10px 0 0' } }, T('The shop price multiplier in Game Settings is applied on top of these prices. Drones and leveled P.E.T. products follow their own pricing rule.'))),
    grid));
  render();
}

function editProduct(it, refresh) {
  const d = Object.assign({}, it.world || {}), fixed = it.fixed;
  let price = d.price ?? it.price, currency = d.currency || it.currency, on_sale = d.on_sale !== false;
  const save = async () => {
    const value = {}; if (!fixed && (price !== it.price || currency !== it.currency)) { value.price = price; value.currency = currency; } if (!on_sale) value.on_sale = false;
    const empty = !Object.keys(value).length;
    const r = empty ? await weRevert('shop', jp('products', it.lootId)) : await wePatch('shop', jp('products', it.lootId), value, { ms: 0 });
    if (r) { it.world = empty ? null : value; refresh(); m.close(); }
  };
  const seg = h('div', { class: 'seg' }, [['C', N('Credits')], ['U', N('Uridium')]].map(([k, name]) => h('button', { class: currency === k ? 'on info' : '', disabled: fixed,
    onclick: e => { currency = k; seg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === e.currentTarget)); seg.querySelectorAll('button').forEach(x => x.classList.toggle('info', x === e.currentTarget)); } }, T(name))));
  const m = modal({ title: itemName(it.lootId), sub: it.lootId, body: h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'row', style: { gap: '14px' } }, gameIcon(it.lootId, 72, null, 'cart'), h('div', { class: 'small muted' }, T('Standard price: {0}', fmtN(it.price) + (it.currency === 'C' ? ' C.' : ' U.')))),
    fixed ? h('div', { class: 'alert info' }, icon('info'), h('div', null, T("This product's price is calculated by its own rule (drone count, P.E.T. level); you can only remove it from sale."))) : null,
    h('div', { class: 'we-field-row' }, h('label', null, T('Price')), weNumber(price, v => { price = v; }, { min: 0, max: 1e10, step: currency === 'C' ? 1000 : 10, width: 130 }), seg),
    h('div', { class: 'we-field-row' }, h('label', null, T('For sale')), h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: on_sale, onchange: e => { on_sale = e.target.checked; } }), h('span')),
      h('span', { class: 'small muted' }, T("If off, it doesn't appear in the shop and can't be bought.")))),
    foot: [it.world ? btn(T('Reset to standard'), async () => { if (await weRevert('shop', jp('products', it.lootId))) { it.world = null; refresh(); m.close(); } }, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

function bulkPrice(products, refresh) {
  let percent = 100;
  const m = modal({ title: T('Bulk price'), sub: T('Sets the price of products in this category to a percentage of the standard price.'), body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-field-row' }, h('label', null, T('Standard price')), weNumber(percent, v => { percent = v; }, { min: 0, max: 1000, step: 10, width: 70 }), h('span', null, '%')),
    h('div', { class: 'chips' }, [25, 50, 75, 150, 200].map(p => h('button', { type: 'button', class: 'chip link', onclick: e => { percent = p; e.currentTarget.closest('.body').querySelector('input').value = p; } }, '%' + p)))),
    foot: [btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Apply'), async () => {
      m.close(); const l = products.filter(it => !it.fixed && it.world?.on_sale !== false), did = DE.did;
      for (const it of l) {
        if (did !== DE.did) return;               // another world was opened meanwhile: the rest are not written to it
        const value = { price: Math.round(it.price * percent / 100), currency: it.currency };
        const r = percent === 100 ? await weRevert('shop', jp('products', it.lootId)) : await act(() => api('/api/world/patch', { world: did, file: 'shop', route: jp('products', it.lootId), value }));
        if (r) { it.world = percent === 100 ? null : value; DE.summary = Object.assign(DE.summary, r); }
      }
      weMenuCount(); weWarning(); weSaveStatus('saved'); toast(T('Price of {0} products updated.', l.length), 'ok'); refresh();
    }, 'primary', 'check')] });
}

// ================================================================== AUCTION
const WE_AUCTION_KIND = [['hour', N('Hourly')], ['day', N('Daily')], ['week', N('Weekly')]];
async function weAuction(area, b) {
  const r = await act(() => api('/api/world/section?section=auction&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'auction') return;
  const lots = r.lots;
  const save = () => wePatch('social.json', jp('auction', 'lots'), lots.map(l => [l.loot, l.group, l.type, l.count, l.instant, l.price]));
  const groupOf = loot => loot.startsWith('ammunition_laser') ? 'battery' : loot.startsWith('ammunition_rocket') ? 'rocket' : loot.startsWith('ship_') ? 'ship'
    : loot.startsWith('drone_') ? 'drone' : loot.startsWith('equipment_') ? 'equipment' : loot.startsWith('booster_') ? 'booster' : 'other';
  const f = DE.sec.auction || (DE.sec.auction = { type: 'hour', q: '' });
  const columns = h('div', { class: 'stack', style: { gap: '10px' } });
  const render = () => {
    const s = f.q.trim().toLowerCase(), ls = lots.filter(l => l.type === f.type && (!s || itemName(l.loot).toLowerCase().includes(s)));
    const tab = h('div', { class: 'seg' }, WE_AUCTION_KIND.map(([kind, name]) => h('button', { class: f.type === kind ? 'on info' : '', onclick: () => { f.type = kind; render(); } },
      T(name), ' ', h('span', { class: 'we-count blue' }, lots.filter(l => l.type === kind).length))));
    const add = btn(T('Add lot'), async () => {
      const loot = await pickItem(T('Add lot: {0}', T(WE_AUCTION_KIND.find(x => x[0] === f.type)[1]))); if (!loot) return;
      if (lots.some(l => l.type === f.type && l.loot === loot)) return toast(T('This item is already in this period.'), 'info');
      lots.push({ loot, group: groupOf(loot), type: f.type, count: 1, instant: true, price: 1000 }); save(); render(); }, 'sm primary', 'plus');
    fill(columns, h('div', { class: 'row wrap', style: { gap: '10px' } }, tab,
      h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; render(); setTimeout(() => columns.querySelector('input.input')?.focus(), 0); } }),
      h('span', { class: 'spacer' }), add),
      h('div', { class: 'we-lot-head small muted' }, h('span'), h('span', null, T('Item')), h('span', null, T('Quantity')), h('span', null, T('Buy now')), h('span', null, T('Price (U.)')), h('span')),
      ls.length ? h('div', { class: 'we-lots' }, ls.map(l => h('div', { class: 'we-lot' }, gameIcon(l.loot, 34, null, 'gavel'),
        h('div', { class: 'we-lot-name', title: l.loot }, itemName(l.loot)),
        weNumber(l.count, v => { l.count = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 76 }),
        h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: l.instant, onchange: e => { l.instant = e.target.checked; save(); render(); } }), h('span')),
        l.instant ? weNumber(l.price, v => { l.price = v; save(); }, { min: 0, max: 1e9, step: 100, width: 86 }) : h('span', { class: 'small dim' }, T('bid only')),
        btn('', () => { lots.splice(lots.indexOf(l), 1); save(); render(); }, 'sm ghost icon', 'x', { title: T('Remove lot') }))))
        : h('div', { class: 'empty small muted' }, T('No lots in this period.')));
  };
  fill(area, h('div', { class: 'card' }, weTitle(b, r.changed ? btn(T('Reset to standard'), async () => {
    if (await confirmBox(T('Reset the auction to standard?'), T("The lot list returns to the game's own {0} lots.", r.default_count), { ok: T('Reset to standard'), danger: true }))
      if (await weRevert('social.json', jp('auction', 'lots'))) weRenderSection(); }, 'sm ghost', 'undo') : null),
    h('p', { class: 'small muted', style: { margin: '10px 0 14px' } }, T('Bids are placed with credits; buy-now with uridium. Lots refresh every period (at minute 30 of every hour, 22:30 UTC, Sunday 22:30 UTC).')),
    columns));
  render();
}

// ---- map panel: ores (items.json ores.maps: by the map's name, otherwise the map class's)
function oreBlock(hm, markSelected) {
  const c = hm.ore, count = Object.assign({}, c.count), box = h('div', { class: 'stack', style: { gap: '6px' } });
  const save = () => { c.special = true; wePatch('items.json', c.route, count); markSelected(); render(); };
  const render = () => {
    const var_ = Object.keys(c.kinds).filter(t => count[t] > 0);
    fill(box, 
      h('div', { class: 'small muted' }, c.special ? T('Specific to this map.') : T('Values of class {0} (all maps in the same class). Changing them makes them specific to this map only.', c.class_name)),
      ...var_.map(t => h('div', { class: 'we-ore' }, gameIcon(c.kinds[t], 24, null, 'box'), h('span', { class: 'small ellipsis' }, itemName(c.kinds[t])),
        weNumber(count[t], v => { count[t] = v; save(); }, { max: 1000, step: 5, width: 52 }))),
      !var_.length ? h('div', { class: 'small dim' }, T('There is no ore on this map.')) : null,
      h('div', { class: 'row wrap', style: { gap: '6px' } },
        btn(T('Add ore'), ev => popMenu(ev.currentTarget, Object.keys(c.kinds).filter(t => !(count[t] > 0)).map(t => ({ label: itemName(c.kinds[t]), ic: 'plus',
          fn: () => { count[t] = 20; save(); } }))), 'sm', 'plus'),
        c.special ? btn(T('Reset to the class value'), async () => { if (await weRevert('items.json', c.route)) weRenderSection(); }, 'sm ghost', 'undo') : null),
      h('div', { class: 'we-field-row' }, h('label', null, T('Respawn')), weNumber(c.renew_sec[0], v => { c.renew_sec[0] = v; regeneration(); }, { min: 1, max: 3600, width: 46 }),
        h('span', { class: 'small muted' }, '–'), weNumber(c.renew_sec[1], v => { c.renew_sec[1] = v; regeneration(); }, { min: 1, max: 3600, width: 46 }), h('span', { class: 'small muted' }, T('s'))),
      h('div', { class: 'small dim' }, T('Respawn time applies on all maps.')));
  };
  const regeneration = () => wePatch('items.json', jp('ores', 'respawn_sec'), [Math.min(...c.renew_sec), Math.max(...c.renew_sec)]);
  render();
  return h('div', { class: 'stack', style: { gap: '8px' } }, h('div', { class: 'we-subtitle' }, T('Ores')), box);
}

// ================================================================== BOXES AND LOOT
const MAP_CLASS_NAME = { 'X-1..X-8': N('Company maps (X-1 – X-8)'), 'X-2..X-8': N('Company maps (X-2 – X-8)'), '4-X': N('Battle maps (4-X)'),
  '5-X': N('Pirate maps (5-1 – 5-3)'), '5-4': '5-4', 'BL': 'Black Light' };
// the box's in-game image (atlas), otherwise its key's icon
const BOX_SPRITE = { PIRATE_BOOTY: 'booty_box_green', PIRATE_BOOTY_GOLD: 'booty_box_gold', PIRATE_BOOTY_RED: 'booty_box_red', PIRATE_BOOTY_BLUE: 'booty_box_blue',
  PIRATE_BOOTY_SILVER: 'booty_box_silver', BLACK_BOOTY_BOX: 'blackBooty_100x100', MASQUE_BOOTY_BOX: 'masqueBooty_100x100' };
const boxIcon = (k, size) => GI.index?.sprite[BOX_SPRITE[k.type]] ? sprite(BOX_SPRITE[k.type], size) : gameIcon(k.key, size, null, 'gift');

async function weBoxes(area, b) {
  const r = await act(() => api('/api/world/section?section=boxes&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'boxes') return;
  const f = DE.sec.box_kinds || (DE.sec.box_kinds = { selected: 'bonus' });
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const items = [{ id: 'bonus', name: T('Bonus box'), sub: T('On all maps (except 4-X)'), icon: 'bonus_box', changed: r.bonus_changed },
    { id: 'bonus_4x', name: T('Rich bonus box'), sub: T('On battle maps (4-X)'), icon: 'bonus_box_green', changed: r.bonus_4x_changed },
    ...r.boxes.map(k => ({ id: k.type, name: k.name, sub: !k.spawns ? T('Does not spawn on maps') : k.calendar ? T('During the event') : T('Always'), box: k, changed: k.changed }))];
  const render = () => {
    fill(entries, ...items.map(o => h('button', { type: 'button', class: 'de-npc' + (f.selected === o.id ? ' on' : '') + (o.changed ? ' changed' : ''),
      onclick: () => { f.selected = o.id; render(); } }, o.box ? boxIcon(o.box, 36) : (GI.index?.sprite[o.icon] ? sprite(o.icon, 36) : icon('gift')),
      h('div', { class: 'we-npc-name' }, h('b', null, o.name), h('div', { class: 'small muted' }, o.sub)))));
    const o = items.find(x => x.id === f.selected) || items[0];
    fill(detail, o.box ? boxDetail(o, r) : bonusDetail(o, r));
  };
  fill(area, h('div', { class: 'card' }, weTitle(b), h('div', { class: 'we-two-col narrow-list' }, entries, detail)));
  render();
}

function bonusDetail(o, r) {
  const route = jp(o.id === 'bonus' ? 'bonus_boxes' : 'bonus_box_4x'), rows = r[o.id].map(x => x.slice());
  const box = h('div', { class: 'stack', style: { gap: '6px' } });
  // r is the section's data from when it was opened: the new rows go back into it, or opening the box again (another box, then back) shows the standard
  // rows and the next edit saves them over this one
  const save = () => { o.changed = true; r[o.id] = rows.map(x => x.slice()); wePatch('npc.json', route, rows); };
  const render = () => fill(box, ...rows.map((x, i) => h('div', { class: 'we-box-row' }, gameIcon(x[0], 32, null, 'gift'),
    h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name', title: x[0] }, itemName(x[0])),
      h('div', { class: 'we-box-controls' }, h('span', { class: 'small muted' }, T('Quantity')), weNumber(x[1], v => { x[1] = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 70 }),
        h('span', { class: 'we-percent' }, '%' + (100 / rows.length).toFixed(1)))),
    btn('', () => { if (rows.length < 2) return toast(T('A bonus box needs at least one reward.'), 'info'); rows.splice(i, 1); save(); render(); }, 'sm ghost icon', 'x'))),
    h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickItem(T('Add reward')); if (!l) return; rows.push([l, l.startsWith('ammunition_') ? 100 : 1]); save(); render(); } },
      icon('plus'), T('Add reward')));
  render();
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, GI.index?.sprite[o.icon] ? sprite(o.icon, 56) : icon('gift'), h('div', null, h('div', { class: 'de-h3' }, o.name), h('div', { class: 'small muted' }, o.sub))),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('When a box is collected, one of the rows drops with equal chance. The number of boxes on the map is in the Maps section.')),
    box,
    o.changed ? btn(T('Reset to standard'), async () => { if (await weRevert('npc.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

function boxDetail(o, r) {
  const k = JSON.parse(JSON.stringify(o.box)), route = jp('boxes', k.type);
  // o.box is the section's data from when it was opened: the edit goes back into it (see bonusDetail)
  const save = () => { o.changed = true; Object.assign(o.box, JSON.parse(JSON.stringify({ count: k.count, renew_sec: k.renew_sec, maps: k.maps, reward: k.reward })));
    wePatch('boxes.json', route, { count: k.count, renew_sec: k.renew_sec, maps: k.maps, reward: k.reward }); };
  const table = h('div', { class: 'stack', style: { gap: '6px' } });
  const percent = w => { const t = k.reward.reduce((a, x) => a + (+x[2] || 0), 0); return t ? (100 * w / t).toFixed(w * 100 / t < 1 ? 2 : 1) : '0'; };
  const render = () => fill(table, ...k.reward.map((x, i) => {
    const pack = x[0] === 'package';
    const weight = h('input', { class: 'input num we-weight', type: 'number', min: 0, step: 'any', value: x[2], title: T('Weight'),
      onchange: e => { x[2] = Math.max(0, +e.target.value || 0); save(); render(); } });
    return h('div', { class: 'we-box-row' }, pack ? h('span', { class: 'we-bundle' }, x[1].slice(0, 4).map(([l]) => gameIcon(l, 16, null, 'gift'))) : gameIcon(x[0], 32, null, 'gift'),
      h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name', title: pack ? x[1].map(([l, n]) => n + ' × ' + l).join('\n') : x[0] }, pack ? T('Bundle ({0} items)', x[1].length) : itemName(x[0])),
        h('div', { class: 'we-box-controls' },
          pack ? null : h('span', { class: 'small muted' }, T('Quantity')),
          pack ? null : Array.isArray(x[1]) ? [weNumber(x[1][0], v => { x[1][0] = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 52 }), '–',
            weNumber(x[1][1], v => { x[1][1] = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 52 })]
            : weNumber(x[1], v => { x[1] = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 70 }),
          h('span', { class: 'small muted' }, T('Weight')), weight, h('span', { class: 'we-percent' }, '%' + percent(+x[2] || 0)))),
      btn('', () => { if (k.reward.length < 2) return toast(T('A box needs at least one reward.'), 'info'); k.reward.splice(i, 1); save(); render(); }, 'sm ghost icon', 'x'));
  }), h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
    const l = await pickItem(T('Add reward')); if (!l) return; k.reward.push([l, 1, 5]); save(); render(); } }, icon('plus'), T('Add reward')));
  render();
  const classes = h('div', { class: 'chips' });
  const renderClass = () => fill(classes, ...r.classes.map(s => h('button', { type: 'button', class: 'chip link we-class' + (k.maps.includes(s) ? ' on' : ''),
    onclick: () => { k.maps = k.maps.includes(s) ? k.maps.filter(x => x !== s) : [...k.maps, s]; save(); renderClass(); } },
    k.maps.includes(s) ? icon('check') : icon('plus'), MAP_CLASS_NAME[s] ? T(MAP_CLASS_NAME[s]) : s)));
  renderClass();
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, boxIcon(k, 56), h('div', null, h('div', { class: 'de-h3' }, k.name),
      h('div', { class: 'small muted' }, T('To open: {0}', itemName(k.key)), k.calendar ? ' · ' + T('spawns only while the event is running') : ''))),
    h('div', { class: 'we-field-row' }, h('label', null, T('Quantity on map')), weNumber(k.count, v => { k.count = v; save(); }, { min: 0, max: 100, width: 56 }),
      h('span', { class: 'small muted' }, T('at the same time on each map'))),
    k.renew_sec ? h('div', { class: 'we-field-row' }, h('label', null, T('Respawn')),
      weNumber(k.renew_sec[0], v => { k.renew_sec[0] = v; save(); }, { min: 10, max: 86400, step: 30, width: 64 }), '–',
      weNumber(k.renew_sec[1], v => { k.renew_sec[1] = v; save(); }, { min: 10, max: 86400, step: 30, width: 64 }), h('span', { class: 'small muted' }, T('s'))) : null,
    h('div', { class: 'we-subtitle' }, T('Spawn maps')), classes,
    h('div', { class: 'we-subtitle' }, T('Reward table')),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('When opened, one row is drawn by its weight: weight / total weight = chance.')),
    table,
    o.changed ? btn(T('Reset to standard'), async () => { if (await weRevert('boxes.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// ================================================================== GALAXY GATES
const GATE_REWARD_FIELD = [['ep', N('Experience'), 'source_experience'], ['honor', N('Honor'), 'source_honor'], ['uridium', N('Uridium'), 'source_uridium'],
  ['xenomit', N('Xenomit'), 'resource_ore_xenomit'], ['log_disk', N('Log disk'), 'resource_logfile'], ['voucher', N('Coupon'), '']];
const ROMAN = n => ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV'][n] || String(n + 1);

// ================================================================== ASSEMBLY
// fmtDur drops the seconds of a duration over a minute; a build time of 90 s must not read as 1 min
const weBuildTime = s => s > 60 && s < 3600 && s % 60 ? fmtDur(s - s % 60) + ' ' + fmtDur(s % 60) : fmtDur(s);

async function weAssembly(area, b) {
  const r = await act(() => api('/api/world/section?section=assembly&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'assembly') return;
  const f = DE.sec.assembly || (DE.sec.assembly = { q: '', filter_by: 'all', limit: 120, view: 'recipes' });
  const views = h('div', { class: 'seg' }, [['recipes', N('Recipes')], ['upgrades', N('Upgrades')]].map(([k, name]) =>
    h('button', { class: (f.view || 'recipes') === k ? 'on info' : '', onclick: () => { f.view = k; weRenderSection(); } }, T(name))));
  if (f.view === 'upgrades') return weUpgrades(area, b, r.upgrades, views);
  const grid = h('div', { class: 'shop-grid we-shop' });
  const main = it => Object.keys(it.result)[0] || it.key;
  const title = it => itemName(main(it)) + ((it.result[main(it)] || 1) > 1 ? ' × ' + fmtN(it.result[main(it)]) : '');
  const parts = it => h('div', { class: 'row wrap', style: { gap: '4px', justifyContent: 'center' } }, Object.entries(it.parts).slice(0, 5).map(([l, n]) =>
    h('span', { title: itemName(l) + ' × ' + fmtN(n) }, gameIcon(l, 22, null, 'box'))), Object.keys(it.parts).length > 5 ? h('span', { class: 'small muted' }, '…') : null);
  const newRecipe = () => {
    const n = Math.max(0, ...r.recipes.filter(it => it.custom).map(it => +it.key.split('_').pop() || 0)) + 1;
    editRecipe({ key: 'recipe_custom_' + n, parts: {}, result: {}, duration_sec: 60, disabled: false, custom: true, changed: false, standard: null, fresh: true }, T('New recipe'), r);
  };
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const has = rows => Object.keys(rows).some(x => x.includes(s) || itemName(x).toLowerCase().includes(s));
    const l = r.recipes.filter(it => (f.filter_by === 'all' || (f.filter_by === 'changed' ? it.changed : f.filter_by === 'new' ? it.custom : it.disabled))
      && (!s || it.key.includes(s) || has(it.result) || has(it.parts)));
    fill(grid, ...l.slice(0, f.limit).map(it => h('button', { type: 'button', class: 'shop-card we-shop-card' + (it.disabled ? ' off' : '') + (it.changed ? ' changed' : ''),
      onclick: () => editRecipe(it, title(it), r) }, gameIcon(main(it), 64, null, 'box'), h('div', { class: 'shop-name', title: it.key }, title(it)),
      parts(it), h('div', { class: 'shop-price' }, it.disabled ? T('Switched off') : weBuildTime(it.duration_sec)),
      it.custom ? h('div', { class: 'small dim' }, T('New recipe')) : null)),
      l.length > f.limit ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { f.limit += 240; render(); } }, T('{0} more recipes', fmtN(l.length - f.limit))) : null,
      !l.length ? h('div', { class: 'empty small muted' }, T('No recipes.')) : null);
  };
  fill(area, h('div', { class: 'stack' }, h('div', { class: 'card' },
    weTitle(b, views, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; f.limit = 120; render(); } }),
      btn(T('New recipe'), newRecipe, 'sm primary', 'plus')),
    h('div', { class: 'seg', style: { marginTop: '12px' } }, [['all', N('All')], ['changed', N('Modified')], ['new', N('Your own')], ['off', N('Switched off')]].map(([k, name]) =>
      h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; f.limit = 120; weRenderSection(); } }, T(name)))),
    h('p', { class: 'small muted', style: { margin: '10px 0 0' } }, T('Ingredients, results and times reach the game through the client plugin the panel installs, when you log in. The "Assembly crafting" time multiplier in Game Settings is applied to the countdown.'))),
    grid));
  render();
}

function editRecipe(it, name, r) {
  let sec = it.duration_sec, on = !it.disabled;
  const parts = Object.entries(it.parts).map(x => [...x]), result = Object.entries(it.result).map(x => [...x]);
  const route = jp('recipes', it.key);
  const rows = (list, allowed, most, pickTitle) => {
    const box = h('div', { class: 'stack', style: { gap: '8px' } });
    const draw = () => fill(box, ...list.map((row, i) => h('div', { class: 'row', style: { gap: '10px', alignItems: 'center' } },
      gameIcon(row[0], 40, null, 'box'), h('span', { style: { flex: '1', minWidth: '0' }, title: row[0] }, itemName(row[0])),
      weNumber(row[1], v => { row[1] = v; }, { min: 1, max: 1e9, step: 1, width: 110 }),
      h('button', { type: 'button', class: 'btn sm ghost', title: T('Remove'), onclick: () => { list.splice(i, 1); draw(); } }, icon('minus')))),
      list.length < most ? btn(T('Add'), async () => {
        const loot = await pickItem(pickTitle, allowed.filter(l => !list.some(x => x[0] === l)));
        if (loot) { list.push([loot, 1]); draw(); }
      }, 'sm', 'plus') : null);
    draw();
    return box;
  };
  const reload = () => { m.close(); weRenderSection(); };
  const save = async () => {
    if (!parts.length || !result.length) return toast(T('Add at least one ingredient and one result.'), 'err');
    const value = { parts: Object.fromEntries(parts), result: Object.fromEntries(result), duration_sec: sec };
    if (!on) value.disabled = true;
    if (await wePatch('recipes.json', route, value, { ms: 0 })) reload();
  };
  const label = t => h('div', { class: 'small muted', style: { textTransform: 'uppercase', letterSpacing: '.06em' } }, t);
  const m = modal({ title: name, sub: it.key, wide: true, body: h('div', { class: 'stack', style: { gap: '14px' } },
    label(T('Ingredients')), rows(parts, r.ingredients, r.max_parts, T('Add an ingredient')),
    label(T('Result')), rows(result, r.results, r.max_results, T('Add a result')),
    h('div', { class: 'we-field-row' }, h('label', null, T('Build time (seconds)')), weNumber(sec, v => { sec = v; }, { min: 1, max: 2592000, step: 60, width: 130 }),
      it.standard ? h('span', { class: 'small muted' }, T('Standard: {0}', weBuildTime(it.standard.duration_sec))) : null),
    h('div', { class: 'we-field-row' }, h('label', null, T('Available')), h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: on, onchange: e => { on = e.target.checked; } }), h('span')),
      h('span', { class: 'small muted' }, T("If off, the recipe doesn't appear in the Assembly.")))),
    foot: [it.custom && !it.fresh ? btn(T('Delete recipe'), async () => { if (await weRevert('recipes.json', route)) reload(); }, 'ghost', 'trash') : null,
      !it.custom && it.changed ? btn(T('Reset to standard'), async () => { if (await weRevert('recipes.json', route)) reload(); }, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

// ---- item upgrades (worlds.upgrades, upgrades.py): a class's highest level and each item's bonus per level
const UPGRADE_TYPE = { LASER_DAMAGE_UPGRADE: N('Laser damage'), GENERATOR_SHIELD_UPGRADE: N('Shield'), ROCKETLAUNCHER_DAMAGE_UPGRADE: N('Rocket launcher damage'),
  DRONE_DAMAGE_UPGRADE: N('Drone damage'), DRONE_SHIELD_UPGRADE: N('Drone shield'), CANNON_DAMAGE_UPGRADE: N('Cannon damage'),
  CANNON_DEF_UPGRADE: N('Cannon defense'), DRIVE_DAMAGE_UPGRADE: N('Drive damage'), DRIVE_DEF_UPGRADE: N('Drive defense') };
const upgradeType = t => UPGRADE_TYPE[t] ? T(UPGRADE_TYPE[t]) : t;
const upgradeClassName = c => itemName(c.items[0].loot) + (c.items.length > 1 ? ' ' + T('+{0} more', c.items.length - 1) : '');
// a percent field (two decimals; weNumber only takes whole numbers)
const wePercent = (v, cb, max = 100) => h('span', { class: 'row', style: { gap: '4px', alignItems: 'center' } },
  h('input', { class: 'input num we-weight', type: 'number', min: 0, max, step: 0.05, value: +(+v).toFixed(3),
    onchange: e => { const x = Math.max(0, Math.min(max, +e.target.value || 0)); e.target.value = x; cb(x); } }), h('span', { class: 'we-percent' }, '%'));

function weUpgrades(area, b, u, views) {
  const f = DE.sec.assembly;
  const grid = h('div', { class: 'shop-grid we-shop' });
  const render = () => {
    const s = (f.q || '').trim().toLowerCase();
    const l = u.classes.filter(c => (f.filter_by !== 'changed' || c.changed) && (!s || c.key.includes(s) || c.items.some(x => x.loot.includes(s) || itemName(x.loot).toLowerCase().includes(s))));
    fill(grid, ...l.map(c => h('button', { type: 'button', class: 'shop-card we-shop-card' + (c.changed ? ' changed' : ''), onclick: () => editUpgradeClass(c, u) },
      gameIcon(c.items[0].loot, 64, null, 'box'), h('div', { class: 'shop-name', title: c.key }, upgradeClassName(c)),
      h('div', { class: 'small muted' }, [...new Set(c.items.flatMap(x => x.bonus.map(y => upgradeType(y.type))))].join(' · ')),
      h('div', { class: 'shop-price' }, c.max_level > c.standard_max ? T('Max level {0} → {1}', c.standard_max, c.max_level) : T('Max level {0}', c.max_level)))),
      !l.length ? h('div', { class: 'empty small muted' }, T('No upgrade classes.')) : null);
  };
  fill(area, h('div', { class: 'stack' }, h('div', { class: 'card' },
    weTitle(b, views, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } })),
    h('div', { class: 'seg', style: { marginTop: '12px' } }, [['all', N('All')], ['changed', N('Modified')]].map(([k, name]) =>
      h('button', { class: (f.filter_by === 'changed' ? 'changed' : 'all') === k ? 'on info' : '', onclick: () => { f.filter_by = k; weRenderSection(); } }, T(name)))),
    h('p', { class: 'small muted', style: { margin: '10px 0 0' } }, T('Raise the highest upgrade level of a group of items and change what each level gives. Untouched values keep the game\'s standard. Extra levels reach the game through the client plugin when you log in; bonuses are applied by the server.'))),
    grid));
  render();
}

function editUpgradeClass(c, u) {
  let top = c.max_level, growth = c.growth;
  const items = c.items.map(x => ({ loot: x.loot, bonus: x.bonus.map(y => Object.assign({}, y)) }));
  const route = jp('classes', c.key);
  const lastCost = h('div', { class: 'small muted' });
  const drawCost = () => {
    const extra = top - c.standard_max;
    if (extra <= 0) return fill(lastCost, T('Standard levels only.'));
    const g = Math.pow(growth, extra);
    fill(lastCost, T('Level {0} costs:', top) + ' ',
      Object.entries(c.last.cost).map(([l, n]) => h('span', { class: 'row', style: { display: 'inline-flex', gap: '4px', marginRight: '10px', alignItems: 'center' } },
        gameIcon(l, 18, null, 'box'), fmtN(Math.ceil(n * g)))), ' · ' + weBuildTime(Math.ceil(c.last.duration_sec * g)));
  };
  drawCost();
  const atTop = (y, el) => { el.textContent = T('+{0}% at level {1}', +((top - 1) * y.percent).toFixed(2), top); };
  const readouts = [];
  const redrawTop = () => { readouts.forEach(([y, el]) => atTop(y, el)); drawCost(); };
  const allOf = type => items.flatMap(x => x.bonus.filter(y => y.type === type));
  const types = [...new Set(items.flatMap(x => x.bonus.map(y => y.type)))];
  const itemRows = h('div', { class: 'stack', style: { gap: '6px' } });
  const drawItems = () => { readouts.length = 0; fill(itemRows, ...items.map(x => h('div', { class: 'we-box-row' }, gameIcon(x.loot, 32, null, 'box'),
    h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, itemName(x.loot)),
      h('div', { class: 'we-box-controls' }, x.bonus.map(y => {
        const out = h('span', { class: 'small muted' }); readouts.push([y, out]); atTop(y, out);
        return [h('span', { class: 'small muted' }, upgradeType(y.type)), wePercent(y.percent, v => { y.percent = v; atTop(y, out); }),
          y.percent !== y.standard ? h('button', { type: 'button', class: 'we-standard', title: T('Reset to the standard value'), onclick: () => { y.percent = y.standard; drawItems(); } },
            icon('undo'), T('Standard: {0}', y.standard + '%')) : null, out];
      }))), h('span')))); };
  drawItems();
  const save = async () => {
    if (!c.fixed && !await wePatch('upgrades', route, { max_level: top, growth }, { ms: 0 })) return;
    for (const x of items) if (!await wePatch('upgrades', jp('bonus', x.loot), Object.fromEntries(x.bonus.map(y => [y.type, y.percent])), { ms: 0 })) return;
    m.close(); weRenderSection();
  };
  const reset = async () => {
    if (!await weRevert('upgrades', route)) return;
    for (const x of c.items) if (x.changed && !await weRevert('upgrades', jp('bonus', x.loot))) return;
    m.close(); weRenderSection();
  };
  const label = t => h('div', { class: 'small muted', style: { textTransform: 'uppercase', letterSpacing: '.06em' } }, t);
  const m = modal({ title: upgradeClassName(c), sub: c.key, wide: true, body: h('div', { class: 'stack', style: { gap: '14px' } },
    c.fixed ? h('p', { class: 'small muted', style: { margin: 0 } }, T("Clan Battle Station modules take their values from per-level tables: their highest level can't be raised.")) : [
      h('div', { class: 'we-field-row' }, h('label', null, T('Highest level')), weNumber(top, v => { top = v; redrawTop(); }, { min: c.standard_max, max: u.max_shown, step: 1, width: 70 }),
        h('span', { class: 'small muted' }, T('Standard: {0}', c.standard_max))),
      h('div', { class: 'we-field-row' }, h('label', null, T('Cost growth per extra level')),
        h('input', { class: 'input num we-weight', type: 'number', min: 1, max: u.growth_max, step: 0.05, value: growth,
          onchange: e => { growth = Math.max(1, Math.min(u.growth_max, +e.target.value || 1)); e.target.value = growth; drawCost(); } }),
        h('span', { class: 'small muted' }, T('× the last standard level, compounded (1: every extra level costs the same as the last one).'))),
      lastCost],
    types.length ? [label(T('Bonus per level')),
      types.length && items.length > 1 ? h('div', { class: 'row wrap', style: { gap: '10px', alignItems: 'center' } }, h('span', { class: 'small muted' }, T('Set for every item:')),
        types.map(t => [h('span', { class: 'small' }, upgradeType(t)), wePercent(allOf(t)[0].percent, v => { allOf(t).forEach(y => { y.percent = v; }); drawItems(); })])) : null,
      itemRows] : null),
    foot: [c.changed ? btn(T('Reset to standard'), reset, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

async function weGates(area, b) {
  const r = await act(() => api('/api/world/section?section=gates&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'gates') return;
  const f = DE.sec.qp || (DE.sec.qp = { selected: r.gates[0]?.key, on: {} });
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const render = () => {
    fill(entries, ...r.gates.map(g => h('button', { type: 'button', class: 'de-npc' + (f.selected === g.key ? ' on' : '') + (g.changed ? ' changed' : ''),
      onclick: () => { f.selected = g.key; render(); } }, art('ed_gates', 'we-gate-icon'),
      h('div', { class: 'we-npc-name' }, h('b', null, g.name), h('div', { class: 'small muted' }, T('{0} waves · {1} parts', g.waves.length, g.part))))));
    const g = r.gates.find(x => x.key === f.selected) || r.gates[0];
    fill(detail, gateDetail(g, f));
  };
  fill(area, h('div', { class: 'card' }, weTitle(b), h('div', { class: 'we-two-col narrow-list' }, entries, detail)));
  render();
}

function gateDetail(g, f) {
  const route = jp('gates', g.key), std = g.standard;
  const save = () => {
    g.changed = true;
    return wePatch('gates.json', route, { part: g.part, hp: g.hp, reward: Object.assign({}, g.reward, { ammunition: g.ammunition, chance: g.chance.map(x => ({ count: x.count, probability: x.probability })) }),
      waves: g.waves.map(w => ({ alien_spawns: w.alien_spawns.map(a => ({ type: a.type, count: a.count, hp: a.hp, shield: a.shield, damage: a.damage, speed: a.speed })) })) });
  };
  const row = (name, k, opts) => h('div', { class: 'we-field-row' + (std && std[k] !== g[k] ? ' changed' : '') }, h('label', null, name),
    weNumber(g[k], v => { g[k] = v; save(); }, opts), std ? weStd(std[k], g[k], () => { g[k] = std[k]; save(); weRenderSection(); }) : null);
  const ammo = h('div', { class: 'we-rewards' });
  const renderAmmo = () => fill(ammo, ...Object.entries(g.ammunition).map(([l, n]) => h('div', { class: 'we-reward-chip' }, gameIcon(l, 32, null, 'gift'),
    h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis' }, itemName(l)), weNumber(n, v => { g.ammunition[l] = Math.max(1, v); save(); }, { min: 1, max: 1e8, step: 100, width: 80 })),
    btn('', () => { delete g.ammunition[l]; save(); renderAmmo(); }, 'sm ghost icon', 'x'))),
    h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickItem(T('Add reward')); if (!l) return; g.ammunition[l] = (g.ammunition[l] || 0) + 1000; save(); renderAmmo(); } },
      icon('plus'), T('Add reward')));
  renderAmmo();
  const wave = (w, n) => {
    const is_open = !!f.on[g.key + n], total = w.alien_spawns.reduce((a, x) => a + x.count, 0);
    const value = (name, v, cb, opts) => h('label', { class: 'we-wave-value' }, h('span', null, name), weNumber(v, cb, opts));
    const body = is_open ? h('div', { class: 'we-wave-body' }, w.alien_spawns.map(a => h('div', { class: 'we-wave-row' }, npcIcon(a, 30),
      h('div', { class: 'we-box-body' }, h('div', { class: 'we-npc-name' }, h('b', null, npcName(a)), a.permanent ? badge(T('Boss'), 'orange') : null,
          a.changed_kind ? badge(T('Changed'), 'orange') : null, h('span', { class: 'spacer' }),
          a.fixed ? null : btn(T('Switch'), async () => {
            const u = await pickAlien(T('Which alien should this wave have?'), { numeric: true }); if (!u) return;
            Object.assign(a, { type: u.tip, name: u.name, icon: u.icon, hp: u.hp, shield: u.shield, damage: u.damage, speed: u.speed, changed_kind: true });
            await save(); weRenderSection(); }, 'sm ghost', 'refresh', { title: T('Replace the alien with a different type (quantity and position stay the same)') })),
        h('div', { class: 'we-box-controls' },
          value(T('Quantity'), a.count, v => { a.count = Math.max(a.min_value, v); save(); summary.textContent = T('{0} aliens', fmtN(w.alien_spawns.reduce((t, x) => t + x.count, 0))); }, { min: a.min_value, max: 5000, width: 46 }),
          value(T('Hit points'), a.hp, v => { a.hp = v; save(); }, { max: 50000000, step: 1000, width: 80 }),
          value(T('Shield'), a.shield, v => { a.shield = v; save(); }, { max: 50000000, step: 1000, width: 80 }),
          value(T('Damage'), a.damage, v => { a.damage = v; save(); }, { max: 1000000, step: 50, width: 62 })))))) : null;
    const summary = h('span', { class: 'small muted' }, T('{0} aliens', fmtN(total)));
    return h('div', { class: 'we-wave' + (is_open ? ' open' : '') }, h('button', { type: 'button', class: 'we-wave-title', onclick: () => { f.on[g.key + n] = !is_open; weRenderSection(); } },
      icon(is_open ? 'chevR' : 'chevR'), h('b', null, T('Wave {0}', ROMAN(n))), h('span', { class: 'we-wave-icons' }, w.alien_spawns.slice(0, 6).map(a => npcIcon(a, 22))), h('span', { class: 'spacer' }), summary), body);
  };
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, art('ed_gates', 'we-gate-icon large'), h('div', null, h('div', { class: 'de-h3' }, g.name), h('div', { class: 'small muted' }, T('{0} waves', g.waves.length)))),
    row(T('Parts required'), 'part', { min: 1, max: 10000, width: 64 }), row(T('Hit points'), 'hp', { min: 1, max: 100, width: 50 }),
    h('div', { class: 'we-subtitle' }, T('Gate reward')),
    h('div', { class: 'we-reward-grid' }, GATE_REWARD_FIELD.filter(([k]) => k in g.reward).map(([k, name, looks]) => h('div', { class: 'we-reward' + (std && std.reward[k] !== g.reward[k] ? ' changed' : '') },
      looks.startsWith('source_') ? art(looks, 'we-reward-icon') : gameIcon(looks || null, 30, null, 'gift'), h('div', null, h('div', { class: 'small muted' }, T(name)),
        weNumber(g.reward[k] || 0, v => { g.reward[k] = v; save(); }, { max: 1e10, step: k === 'ep' ? 10000 : k === 'honor' ? 1000 : 10, width: 92 }))))),
    h('div', { class: 'we-subtitle' }, T('Ammo and item reward')), ammo,
    g.chance.length ? [h('div', { class: 'we-subtitle' }, T('Lucky rewards')), h('div', { class: 'stack', style: { gap: '6px' } }, g.chance.map(x => h('div', { class: 'we-box-row' },
      x.package ? icon('gift') : gameIcon(x.item, 32, null, 'gift'), h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, x.package ? T('Ore bundle') : itemName(x.item)),
        h('div', { class: 'we-box-controls' },
          typeof x.count === 'number' && !x.package ? [h('span', { class: 'small muted' }, T('Quantity')), weNumber(x.count, v => { x.count = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 60 })] : null,
          h('span', { class: 'small muted' }, T('Chance')), h('input', { class: 'input num we-weight', type: 'number', min: 0, max: 100, step: 'any', value: +(x.probability * 100).toFixed(3),
            onchange: e => { x.probability = Math.max(0, Math.min(100, +e.target.value || 0)) / 100; save(); } }), h('span', { class: 'we-percent' }, '%'))), h('span'))))] : null,
    h('div', { class: 'we-subtitle' }, T('Waves')),
    h('p', { class: 'small muted', style: { margin: 0 } }, T("When the quantity changes, the wave's subgroups are split proportionally. The wave alien multiplier from Game Settings is applied on top of this.")),
    h('div', { class: 'stack', style: { gap: '6px' } }, g.waves.map(wave)),
    g.changed ? btn(T('Reset the gate to standard'), async () => { if (await weRevert('gates.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// ================================================================== EVENTS
const EVENT_FILTER = [['map', N('Map events')], ['yearly', N('Yearly')], ['weekly', N('Weekly')], ['changed', N('Modified')]];
const EVENT_STATUS = [['calendar', N('By calendar'), 'info'], ['on', N('Always on'), 'ok'], ['off', N('Off'), 'err']];
const today = (day = 0) => new Date(Date.now() + day * 86400000).toISOString().slice(0, 10);

async function weEvents(area, b) {
  await alienList();
  const r = await act(() => api('/api/world/section?section=events&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'events') return;
  const f = DE.sec.label || (DE.sec.label = { filter_by: 'map', q: '', selected: null, history: false });
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = r.events.filter(e => (f.filter_by === 'changed' ? e.changed : e.type === f.filter_by) && (!s || e.name.toLowerCase().includes(s)));
    fill(entries, ...l.map(e => h('button', { type: 'button', class: 'de-npc' + (f.selected === e.key ? ' on' : '') + (e.changed ? ' changed' : ''),
      onclick: () => { f.selected = e.key; render(); } }, e.map?.alien_spawns[0] ? npcIcon(e.map.alien_spawns[0], 34) : weIcon('events', 'we-gate-icon'),
      h('div', { class: 'we-npc-name' }, h('b', null, e.name), h('div', { class: 'small muted' },
        e.world_status === 'on' ? T('Always on in this world') : e.world_status === 'off' ? T('Off in this world') : T('By calendar')))) ),
      !l.length ? h('div', { class: 'empty small muted' }, T('No matching events.')) : null);
    const e = r.events.find(x => x.key === f.selected) || l[0];
    if (e && !f.selected) f.selected = e.key;
    fill(detail, e ? eventDetail(e, r, f) : h('div', { class: 'empty muted' }, T('Pick an event on the left.')));
  };
  const seg = h('div', { class: 'seg' }, EVENT_FILTER.map(([k, name]) => h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; f.selected = null; weRenderSection(); } }, T(name))));
  fill(area, h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search events…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } }), seg),
    h('p', { class: 'small muted', style: { margin: '10px 0 0' } }, T("An event you turned on or off by hand on the save's Events page takes priority over the world's setting.")),
    h('div', { class: 'we-two-col narrow-list' }, entries, detail)));
  render();
}

function eventDetail(e, r, f) {
  const route = jp('events', e.key);
  const save = () => { e.changed = true; wePatch('events.json', route, { world_status: e.world_status, periods: e.periods || undefined,
    map: e.map ? { maps: e.map.maps, alien_spawns: e.map.alien_spawns.map(a => ({ count: a.count })), quota: e.map.quota, boss: e.map.boss } : undefined }); };
  const state = h('div', { class: 'seg' }, EVENT_STATUS.map(([k, name, c]) => h('button', { class: e.world_status === k ? 'on ' + c : '',
    onclick: () => { e.world_status = k; save(); weRenderSection(); } }, T(name))));
  const out = [h('div', { class: 'we-detail-head' }, e.map?.alien_spawns[0] ? npcIcon(e.map.alien_spawns[0], 56) : weIcon('events', 'we-gate-icon large'),
    h('div', null, h('div', { class: 'de-h3' }, e.name), h('div', { class: 'small muted' }, { map: T('Map event'), yearly: T('Yearly event'), weekly: T('Weekly event') }[e.type]))),
    h('div', { class: 'we-field-row' }, h('label', null, T('In this world')), state)];
  if (e.periods) {
    const box = h('div', { class: 'stack', style: { gap: '6px' } });
    const renderPeriods = () => {
      const todayStr = today();
      const lines = e.periods.map((d, i) => [d, i]).filter(([d]) => f.history || d[0].length === 5 || d[1] >= todayStr);
      fill(box, ...lines.map(([d, i]) => {
        const yearly = d[0].length === 5;
        const entry = (j) => h('input', { class: 'input we-date', type: yearly ? 'text' : 'date', value: d[j], placeholder: yearly ? T('MM-DD') : null,
          onchange: ev => {        // an emptied or malformed date snaps back (an empty end hid the row while every later save of the event failed)
            if (!(yearly ? /^\d\d-\d\d$/ : /^\d{4}-\d\d-\d\d$/).test(ev.target.value.trim())) { ev.target.value = d[j]; return; }
            d[j] = ev.target.value.trim(); save(); } });
        return h('div', { class: 'we-period' + (!yearly && d[1] < todayStr ? ' past' : '') + (!yearly && d[0] <= todayStr && todayStr <= d[1] ? ' now' : '') },
          entry(0), h('span', { class: 'muted' }, '–'), entry(1), yearly ? badge(T('Every year'), 'info') : null,
          !yearly && d[0] <= todayStr && todayStr <= d[1] ? badge(T('Now'), 'ok') : null, h('span', { class: 'spacer' }),
          btn('', () => { e.periods.splice(i, 1); save(); renderPeriods(); }, 'sm ghost icon', 'x', { title: T('Delete period') }));
      }), !lines.length ? h('div', { class: 'small dim' }, T('No upcoming periods.')) : null,
      h('div', { class: 'row wrap', style: { gap: '6px' } },
        btn(T('Add period'), () => { e.periods.push([today(), today(7)]); save(); renderPeriods(); }, 'sm', 'plus'),
        btn(T('Period that repeats every year'), () => { const d = today().slice(5); e.periods.push([d, today(7).slice(5)]); save(); renderPeriods(); }, 'sm ghost', 'refresh'),
        h('label', { class: 'row small muted', style: { gap: '6px', cursor: 'pointer' } }, h('input', { type: 'checkbox', checked: f.history, onchange: ev => { f.history = ev.target.checked; renderPeriods(); } }),
          T('Show past periods'))));
    };
    renderPeriods();
    out.push(h('div', { class: 'we-subtitle' }, T('Periods')), h('p', { class: 'small muted', style: { margin: 0 } }, T('The event opens between these dates (end day included). "Every year" periods repeat on the same days every year.')), box);
  } else if (e.days || e.hours) {
    const WEEKDAYS = [N('Mon'), N('Tue'), N('Wed'), N('Thu'), N('Fri'), N('Sat'), N('Sun')];
    out.push(h('div', { class: 'we-subtitle' }, T('Weekly schedule')), h('div', { class: 'small muted' },
      (e.days ? e.days.map(g => T(WEEKDAYS[g])).join(', ') : T('Every day')) + (e.hours ? ' · ' + e.hours.map(([a, b2]) => String(a).padStart(2, '0') + ':00–' + String(b2).padStart(2, '0') + ':00').join(', ') : '')),
      h('div', { class: 'small dim' }, T('The weekly schedule can\'t be changed; you can pin it in this world with "Always on" or "Off".')));
  }
  if (e.map) {
    const gameMap = e.map;
    const classes = h('div', { class: 'chips' }, r.classes.map(m => { const var_ = gameMap.maps.includes(m), allowed = gameMap.selectable.includes(m);
      return h('button', { type: 'button', class: 'chip link we-class' + (var_ ? ' on' : ''), disabled: !allowed && !var_, title: allowed ? null : T('This event has no alien for this map class'),
        onclick: () => { gameMap.maps = var_ ? gameMap.maps.filter(x => x !== m) : [...gameMap.maps, m]; if (!var_ && gameMap.quota[m] == null) gameMap.quota[m] = Math.max(20, ...Object.values(gameMap.quota)); save(); weRenderSection(); } },
        var_ ? icon('check') : icon('plus'), m); }));
    out.push(h('div', { class: 'we-subtitle' }, T('Map event')), h('div', { class: 'small muted' }, T("Map classes where the event's aliens spawn:")), classes,
      ...gameMap.alien_spawns.map(a => h('div', { class: 'we-field-row' }, npcIcon(a, 28), h('b', { class: 'small', style: { minWidth: '120px' } }, npcName(a)),
        weNumber(a.count, v => { a.count = v; save(); }, { max: 200, width: 56 }), h('span', { class: 'small muted' }, T('at once on the map')))),
      Object.keys(gameMap.quota).length ? h('div', { class: 'small muted' }, T('Quota per map (the most that spawn on that map during the event):')) : null,
      Object.keys(gameMap.quota).length ? h('div', { class: 'we-quota' }, gameMap.maps.filter(m => m in gameMap.quota).map(m => h('label', { class: 'we-wave-value' }, h('span', null, m),
        weNumber(gameMap.quota[m], v => { gameMap.quota[m] = v; save(); }, { max: 10000, width: 56 })))) : null,
      gameMap.boss ? h('div', { class: 'we-field-row' }, h('label', null, T('Boss')), h('label', { class: 'we-wave-value' }, h('span', null, T('Quantity')),
        weNumber(gameMap.boss.count, v => { gameMap.boss.count = v; save(); }, { max: 50, width: 46 })),
        h('label', { class: 'we-wave-value' }, h('span', null, T('Duration (min)')), weNumber(Math.round(gameMap.boss.duration_sec / 60), v => { gameMap.boss.duration_sec = Math.max(1, v) * 60; save(); }, { min: 1, max: 1440, width: 52 }))) : null);
  }
  if (e.changed) out.push(btn(T('Reset event to standard'), async () => { if (await weRevert('events.json', route)) weRenderSection(); }, 'sm ghost', 'undo'));
  return h('div', { class: 'stack', style: { gap: '12px' } }, out);
}

// ================================================================== REWARDS AND ECONOMY
const RANK_FORMULA = [['ep', N('Per experience point')], ['honor', N('Per honor point')], ['level', N('Per level')], ['npc', N('Per alien point')],
  ['quest', N('Per completed quest')], ['player', N("Per defeated player's points")], ['ship', N('Per ship point')], ['day', N('Per day since the save was created')],
  ['friendly', N('Per player destroyed from your own company')], ['death_by_enemy', N('Per defeat by an enemy')], ['death_by_radiation', N('Per death in radiation')],
  ['phoenix', N('Per Phoenix destroyed')]];

// ---- ships (worlds.ships; items.json ships and designs, player_profile.ship_row): HP, slots, cargo, speed and the passive bonus
const SHIP_NUMBER = [['hp', N('Hit points'), 1000], ['laser', N('Lasers'), 1], ['generators', N('Generators'), 1], ['extra', N('Extras'), 1],
  ['rocket', N('Rocket launchers'), 1], ['cargo', N('Cargo'), 100], ['base_speed', N('Base speed'), 5]];
const SHIP_BONUS = { laser: N('Laser damage'), rocket: N('Rocket damage'), hp: N('Hit points'), shield: N('Shield'), evasion: N('Evasion'),
  hit: N('Hit chance'), honor: N('Honor'), ep: N('Experience'), shield_penetration: N('Shield penetration'), pvp_damage: N('Damage to players') };
const shipBonusName = k => SHIP_BONUS[k] ? T(SHIP_BONUS[k]) : k;
const shipPct = x => (x > 0 ? '+' : '') + +(x * 100).toFixed(2) + '%';
// a bonus field in percent (stored as a ratio: 10 -> 0.1); negatives allowed
const weBonus = (ratio, cb, [lo, hi]) => h('span', { class: 'row', style: { gap: '4px', alignItems: 'center' } },
  h('input', { class: 'input num we-weight', type: 'number', min: lo * 100, max: hi * 100, step: 1, value: +(ratio * 100).toFixed(2),
    onchange: e => { const x = Math.max(lo * 100, Math.min(hi * 100, +e.target.value || 0)); e.target.value = x; cb(Math.round(x * 100) / 10000); } }), h('span', { class: 'we-percent' }, '%'));

async function weShips(area, b) {
  const r = await act(() => api('/api/world/section?section=ships&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'ships') return;
  const f = DE.sec.ships || (DE.sec.ships = { q: '', filter_by: 'all' });
  const grid = h('div', { class: 'shop-grid we-shop' });
  const changed = x => x.changed || x.designs.some(d => d.changed);
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = r.ships.filter(x => (f.filter_by !== 'changed' || changed(x)) && (!s || x.loot.includes(s) || itemName(x.loot).toLowerCase().includes(s)))
      .sort((a, c) => itemName(a.loot).localeCompare(itemName(c.loot)));
    fill(grid, ...l.map(x => h('button', { type: 'button', class: 'shop-card we-shop-card' + (changed(x) ? ' changed' : ''), onclick: () => editShip(x, r) },
      gameIcon(x.loot, 64, null, 'ship'), h('div', { class: 'shop-name', title: x.loot }, itemName(x.loot)),
      h('div', { class: 'small muted' }, fmtN(x.values.hp) + ' ' + T('HP') + ' · ' + x.values.laser + ' / ' + x.values.generators),
      Object.keys(x.values.bonus).length ? h('div', { class: 'small muted' }, Object.entries(x.values.bonus).map(([k, v]) => shipBonusName(k) + ' ' + shipPct(v)).join(' · ')) : null)),
      !l.length ? h('div', { class: 'empty small muted' }, T('No ships.')) : null);
  };
  fill(area, h('div', { class: 'stack' }, h('div', { class: 'card' },
    weTitle(b, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } })),
    h('div', { class: 'seg', style: { marginTop: '12px' } }, [['all', N('All')], ['changed', N('Modified')]].map(([k, name]) =>
      h('button', { class: f.filter_by === k ? 'on info' : '', onclick: () => { f.filter_by = k; weRenderSection(); } }, T(name)))),
    h('p', { class: 'small muted', style: { margin: '10px 0 0' } }, T("Change what a ship and each of its designs give. Untouched values keep the game's standard. Slots, hit points, speed and cargo reach the game through the client plugin when you log in."))),
    grid));
  render();
}

// the number and bonus fields of a ship (own: every number has a value) or a design (empty: the ship's value)
function shipFields(v, std, r, { design = false, ship = null } = {}) {
  const label = t => h('div', { class: 'small muted', style: { textTransform: 'uppercase', letterSpacing: '.06em' } }, t);
  const numbers = SHIP_NUMBER.filter(([k]) => design || k in std).map(([k, name, step]) => {
    const [lo, hi] = r.numbers[k];
    if (design) return h('div', { class: 'we-field-row' }, h('label', null, T(name)),
      h('input', { class: 'input num', type: 'number', min: lo, max: hi, step, value: v[k] ?? '', placeholder: ship[k] ?? '', style: { width: '120px' },
        onchange: e => { if (e.target.value === '') delete v[k]; else { v[k] = Math.max(lo, Math.min(hi, Math.round(+e.target.value || 0))); e.target.value = v[k]; } } }),
      std[k] != null && std[k] !== v[k] ? h('span', { class: 'small muted' }, T('Standard: {0}', fmtN(std[k]))) : null);
    const row = h('div', { class: 'we-field-row' });
    const draw = () => fill(row, h('label', null, T(name)), weNumber(v[k], x => { v[k] = x; draw(); }, { min: lo, max: hi, step, width: 110 }),
      weStd(std[k], v[k], () => { v[k] = std[k]; draw(); }));
    draw();
    return row;
  });
  const bonus = h('div', { class: 'stack', style: { gap: '4px' } });
  const drawBonus = () => fill(bonus, r.bonus_keys.map(k => h('div', { class: 'we-field-row' }, h('label', null, shipBonusName(k)),
    weBonus(v.bonus[k] || 0, x => { if (x) v.bonus[k] = x; else delete v.bonus[k]; drawBonus(); }, r.bonus_range),
    (std.bonus[k] || 0) !== (v.bonus[k] || 0) ? h('button', { type: 'button', class: 'we-standard', title: T('Reset to the standard value'),
      onclick: () => { if (std.bonus[k]) v.bonus[k] = std.bonus[k]; else delete v.bonus[k]; drawBonus(); } }, icon('undo'), T('Standard: {0}', shipPct(std.bonus[k] || 0))) : null,
    design && ship.bonus[k] ? h('span', { class: 'small muted' }, T('Ship: {0}', shipPct(ship.bonus[k]))) : null)));
  drawBonus();
  return [numbers, label(T('Passive bonuses')), bonus];
}

function editShip(x, r) {
  const v = Object.assign({}, x.values, { bonus: Object.assign({}, x.values.bonus) });
  const route = jp('ships', x.loot);
  let q = '', dirty = false;                // dirty: saved (the ship or a design): the grid is drawn again when the window closes
  const save = async () => { if (await wePatch('items.json', route, v, { ms: 0 })) { dirty = true; m.close(); } };
  const reset = async () => { if (await weRevert('items.json', route)) { dirty = true; m.close(); } };
  const list = h('div', { class: 'stack', style: { gap: '6px' } });
  const drawDesigns = () => { const s = q.trim().toLowerCase();
    fill(list, x.designs.filter(d => !s || d.loot.includes(s) || itemName(d.loot).toLowerCase().includes(s)).map(d => h('button', { type: 'button',
      class: 'we-box-row' + (d.changed ? ' changed' : ''), style: { textAlign: 'left', width: '100%', cursor: 'pointer' }, onclick: () => editDesign(d, v, r, () => { dirty = true; drawDesigns(); }) }, gameIcon(d.loot, 32, null, 'ship'),
      h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, itemName(d.loot)),
        h('span', { class: 'small muted' }, [...SHIP_NUMBER.filter(([k]) => d.values[k] != null).map(([k, name]) => T(name) + ' ' + fmtN(d.values[k])),
          ...Object.entries(d.values.bonus).map(([k, b]) => shipBonusName(k) + ' ' + shipPct(b))].join(' · '))), d.changed ? h('span', { class: 'we-dot' }) : h('span')))); };
  drawDesigns();
  const m = modal({ title: itemName(x.loot), sub: x.loot, wide: true, onclose: () => { if (dirty) weRenderSection(); }, body: h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'row', style: { gap: '14px' } }, gameIcon(x.loot, 72, null, 'ship'),
      x.base ? h('div', { class: 'small muted' }, T('Derived from {0}: its own values are edited here.', itemName(x.base))) : null),
    shipFields(v, x.standard, r),
    x.designs.length ? [h('div', { class: 'row between wrap' }, h('div', { class: 'small muted', style: { textTransform: 'uppercase', letterSpacing: '.06em' } }, T('Ship designs')),
      h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), oninput: e => { q = e.target.value; drawDesigns(); } })), list] : null),
    foot: [x.changed ? btn(T('Reset to standard'), reset, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

function editDesign(d, vShip, r, saved) {
  const v = Object.assign({}, d.values, { bonus: Object.assign({}, d.values.bonus) });
  const route = jp('designs', d.loot);
  const done = (values, changed) => { d.values = values; d.changed = changed; m.close(); saved(); };
  const save = async () => { if (await wePatch('items.json', route, v, { ms: 0 })) done(v, SHIP_NUMBER.some(([k]) => v[k] !== d.standard[k]) || r.bonus_keys.some(k => v.bonus[k] !== d.standard.bonus[k])); };
  const reset = async () => { if (await weRevert('items.json', route)) done(d.standard, false); };
  const m = modal({ title: itemName(d.loot), sub: d.loot, wide: true, body: h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'row', style: { gap: '14px' } }, gameIcon(d.loot, 72, null, 'ship'),
      h('div', { class: 'small muted' }, T("A design gives its own value only where one is set; an empty field keeps the ship's. Its bonuses are added to the ship's."))),
    shipFields(v, d.standard, r, { design: true, ship: vShip })),
    foot: [d.changed ? btn(T('Reset to standard'), reset, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

async function weEconomy(area, b) {
  const r = await act(() => api('/api/world/section?section=economy&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'economy') return;
  const f = DE.sec.extra || (DE.sec.extra = { all: false });
  const lv = r.levels.map(x => x.slice()), es = r.thresholds.slice(), fo = Object.assign({}, r.formula);
  const saveLevels = () => wePatch('levels.json', jp('levels'), lv.map(x => x[1]));
  const limit = f.all ? lv.length : 26;
  const levels = h('div', { class: 'we-level-grid' }, lv.slice(1, limit).map((x, i) => h('label', { class: 'we-wave-value' + (x[1] !== r.levels_default[i + 1][1] ? ' changed' : '') },
    h('span', { class: 'we-lv' }, x[0]), weNumber(x[1], v => { x[1] = v; saveLevels(); }, { min: 1, max: 2 ** 62, step: 1000, width: 112 }))));
  const percent = h('div', { class: 'chips' }, [50, 75, 125, 200].map(p => h('button', { type: 'button', class: 'chip link', onclick: () => {
    lv.forEach((x, i) => { if (i) x[1] = Math.max(lv[i - 1][1] + 1, Math.round(r.levels_default[i][1] * p / 100)); }); saveLevels().then(() => weRenderSection()); } }, '%' + p)));
  const formula = h('div', { class: 'stack', style: { gap: '4px' } }, RANK_FORMULA.filter(([k]) => k in fo).map(([k, name]) => h('div', { class: 'we-field-row' + (fo[k] !== r.formula_default[k] ? ' changed' : '') },
    h('label', { style: { width: '240px' } }, T(name)), h('input', { class: 'input num', type: 'number', step: 'any', value: fo[k], style: { width: '110px' },
      onchange: ev => { fo[k] = +ev.target.value || 0; wePatch('ranks.json', jp('formula'), fo); } }),
    weStd(r.formula_default[k], fo[k], () => { fo[k] = r.formula_default[k]; wePatch('ranks.json', jp('formula'), fo).then(() => weRenderSection()); }, x => String(x)))));
  const thresholds = h('div', { class: 'we-level-grid wide' }, es.slice(1).map((n, i) => h('label', { class: 'we-wave-value' + (n !== r.thresholds_default[i + 1] ? ' changed' : '') },
    h('span', { class: 'ellipsis', style: { width: '150px' } }, r.ranks[i + 1] || i + 2),
    weNumber(n, v => { es[i + 1] = v; wePatch('ranks.json', jp('thresholds'), es); }, { min: 1, max: 1e9, step: 100, width: 92 }))));
  const back = (file, route, name) => btn(T('Reset to standard'), async () => { if (await weRevert(file, route)) weRenderSection(); }, 'sm ghost', 'undo', { title: name });
  fill(area, h('div', { class: 'stack' },
    h('div', { class: 'card' }, weTitle(b)),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('star'), T('Level thresholds')), h('div', { class: 'row', style: { gap: '6px' } }, percent, back('levels.json', jp('levels')))),
      h('p', { class: 'desc' }, T('Total experience (EP) required to reach each level. For faster progression, pick a percentage of the standard thresholds.')), levels,
      lv.length > limit || f.all ? btn(f.all ? T('Show less') : T('All levels ({0})', lv.length), () => { f.all = !f.all; weRenderSection(); }, 'sm ghost', 'chevR') : null),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('shield'), T('Rank point formula')), back('ranks.json', jp('formula'))),
      h('p', { class: 'desc' }, T('Rank points are summed with these coefficients; negative coefficients lower the points.')), formula),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('shield'), T('Rank thresholds')), back('ranks.json', jp('thresholds'))),
      h('p', { class: 'desc' }, T('Minimum rank points required for each rank (in single-player, the rank is awarded by these thresholds).')), thresholds),
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T("The rewards of the daily login calendar are shown from the game's own file, so they can't be changed here (a changed reward would still look the old way in the calendar).")))));
}

// ================================================================== SHARING (export / import, share code)
async function weExport(w) {
  const r = await act(() => api('/api/world/code', { world: w.id })); if (!r) return;
  const long = r.code.length > 1900;
  const code = h('textarea', { class: 'input mono we-code', rows: 4, readonly: true }, r.code);
  const m = modal({ title: T('Share world "{0}"', w.name), wide: true, body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-share-summary' }, weCover(w.cover, 'lowercase'), h('div', null, h('b', null, w.name), h('div', { class: 'small muted' },
      w.standard ? T('Draft of the standard world') : T('{0} changes', w.changes)))),
    h('div', { class: 'we-share-paths' },
      h('div', { class: 'we-share-path' }, icon('download'), h('b', null, T('As a file')), h('div', { class: 'small muted' }, T('A .json file: your friend adds it with "Import" in their World Editor.')),
        btn(T('Save to file'), () => act(() => api('/api/world/export', { world: w.id })).then(x => { if (x && x.route) { toast(T('Saved: {0}', x.route), 'ok'); m.close(); } }), 'sm primary', 'download')),
      h('div', { class: 'we-share-path' }, icon('copy'), h('b', null, T('Share code')), h('div', { class: 'small muted' },
        long ? T("The code is {0} characters long: it won't fit in a Discord message, so share it as a file or send it as a text file.", fmtN(r.code.length))
          : T('The code is {0} characters long: you can paste it into chat or Discord.', fmtN(r.code.length))),
        btn(T('Copy code'), async () => { try { await navigator.clipboard.writeText(r.code); toast(T('Code copied.'), 'ok'); } catch (e) { code.select(); document.execCommand('copy'); toast(T('Code copied.'), 'ok'); } }, 'sm', 'copy'))),
    code,
    h('div', { class: 'small dim' }, T('A shared world carries only the changes; saves, pilots and progress are not shared.'))),
    foot: [btn(T('Close'), () => m.close(), 'ghost')] });
}

function weImport() {
  const code = h('textarea', { class: 'input mono we-code', rows: 4, placeholder: 'OODUNYA1:…' });
  const result = x => { if (!x || x.cancelled) return; m.close(); DE.entries = x; weImportReport(x); };
  const m = modal({ title: T('Import world'), wide: true, body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-share-paths' },
      h('div', { class: 'we-share-path' }, icon('folder'), h('b', null, T('From file')), h('div', { class: 'small muted' }, T('Choose the shared .json file.')),
        btn(T('Choose file…'), () => act(() => api('/api/world/import', {})).then(result), 'sm primary', 'upload')),
      h('div', { class: 'we-share-path' }, icon('copy'), h('b', null, T('From share code')), h('div', { class: 'small muted' }, T('Paste the code below.')),
        btn(T('Import from code'), () => code.value.trim() ? act(() => api('/api/world/import', { code: code.value })).then(result) : toast(T('Paste the code first.'), 'info'), 'sm', 'upload'))),
    code, h('div', { class: 'small dim' }, T('An imported world is added as a new world; it never overwrites any world.'))),
    foot: [btn(T('Cancel'), () => m.close(), 'ghost')] });
}

function weImportReport(x) {
  const r = x.report || {}, w = x.entries.find(d => d.id === x.new);
  const m = modal({ title: T('World imported'), body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-share-summary' }, art('drone_record', 'we-report-art'), h('div', null, h('b', null, w ? w.name : x.new), h('div', { class: 'small muted' }, T('{0} changes', r.changes || 0)))),
    r.data_differs?.length ? h('div', { class: 'alert warning' }, icon('alert'), h('div', null, T('This world was prepared with different game data ({0}). The changes are applied, but some may not work as expected.', r.data_differs.join(', ')))) : null,
    r.skipped ? h('div', { class: 'alert warning' }, icon('alert'), h('div', null, T('Changes skipped because they could not be applied: {0}.', r.skipped),
      r.issues?.length ? h('ul', { class: 'small we-issues' }, r.issues.map(s2 => h('li', null, s2))) : null)) : null,
    !r.data_differs?.length && !r.skipped ? h('div', { class: 'alert info' }, icon('check'), h('div', null, T('All changes were applied.'))) : null),
    foot: [btn(T('Close'), () => { m.close(); renderWorld(); }, 'ghost'), btn(T('Open the world'), () => { m.close(); weOpen(x.new); }, 'primary', 'chevR')] });
}

// ================================================================== PLAY PAGE: the save's world
function playWorldChip(a) {
  const w = a.world_info;
  return h('button', { type: 'button', class: 'game-world', title: T('PLAY opens this world. Click to change.'), onclick: ev => playWorldMenu(ev.currentTarget, a) },
    weCover(w.cover, 'mini'), h('span', { class: 'game-world-name' }, h('small', null, T('World')), h('b', null, w.name)),
    w.standard ? icon('lock') : w.changes ? badge(T('{0} changes', w.changes), 'orange') : null, icon('chevR'));
}
async function playWorldMenu(anchor, a) {
  const r = await act(() => api('/api/worlds')); if (!r) return;
  popMenu(anchor, [...r.entries.map(w => ({ label: w.name + (w.id === a.world_info.id ? '  ✓' : ''), ic: w.standard ? 'lock' : 'globe',
    fn: () => act(() => api('/api/saves/world', { id: a.id, world: w.id }), T('{0} now enters the world "{1}".', a.pilot, w.name)).then(x => x && poll()) })),
    '-', { label: T('World Editor'), ic: 'edit', fn: () => { DE.did = a.world_info.id; DE.section = 'general'; go('world'); } }]);
}

// PLAY WITH FRIENDS > Host: the server's world (panel setting friend_world; empty: the save's world)
function hostWorldChip(v) {
  const w = v.world.valid;
  return h('button', { type: 'button', class: 'game-world', title: T('The server starts with this world; guests play in it too. Click to change.'),
    onclick: ev => popMenu(ev.currentTarget, [{ label: T("Your save's world ({0})", v.world.save_world.name) + (!v.world.choice ? '  ✓' : ''), ic: 'save', fn: () => hostPickWorld('') },
      ...v.world.entries.map(x => ({ label: x.name + (v.world.choice === x.id ? '  ✓' : ''), ic: x.standard ? 'lock' : 'globe', fn: () => hostPickWorld(x.id) })), '-',
      { label: T('World Editor'), ic: 'edit', fn: () => { DE.did = w.id; DE.section = 'general'; go('world'); } }]) },
    weCover(w.cover, 'mini'), h('span', { class: 'game-world-name' }, h('small', null, T("Server's world")), h('b', null, w.name)),
    w.standard ? icon('lock') : w.changes ? badge(T('{0} changes', w.changes), 'orange') : null, icon('chevR'));
}
function hostPickWorld(id) {
  act(() => api('/api/friend/settings', { world: id }), FRD.data?.host?.on ? T('This world opens when the server restarts.') : T('Saved.'))
    .then(r => { if (r) { FRD.data = r; drawFriends(); } });
}
