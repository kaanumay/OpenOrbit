/* OpenOrbit panel — World Editor (worlds.py, /api/dunya...; belgeler/DUNYA_EDITORU.md). Uses panel.js's helpers.
   World: a layer of changes placed on top of the standard game data. The standard world is read-only: changes stay in a draft,
   "Save as new world" turns them into a world. The save's default world opens on PLAY.
   Views: library (world cards, pilots' worlds) and editor (world bar, section menu, section). Changes are saved
   automatically (patch: file + JSON Pointer -> full value). */
'use strict';
// an alien's hit points and shield (worlds.py HP_MAX, SHIELD_MAX): exact here up to 2^53 - 1; the client's 32-bit shield fields get a
// bigger shield scaled (server/fit32.py; it stopped at 2,147,483,647 before 2026-11-28); the 50,000,000 cap was below the game's own
// aliens (Plutus Beacon 2,000,000,000)
const WE_HP_MAX = Number.MAX_SAFE_INTEGER, WE_SHIELD_MAX = Number.MAX_SAFE_INTEGER;

Object.assign(ICONS, {
  map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>',
  alien: '<path d="M12 3c-4.4 0-8 3.1-8 7.4 0 4.6 4.2 10.6 8 10.6s8-6 8-10.6C20 6.1 16.4 3 12 3z"/><path d="M7.5 11.5c1.6-.2 3 .7 3.3 2.2-1.6.3-3-.5-3.3-2.2z"/><path d="M16.5 11.5c-1.6-.2-3 .7-3.3 2.2 1.6.3 3-.5 3.3-2.2z"/>',
  target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
  box: '<path d="M21 16V8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4a2 2 0 0 0 1-1.7z"/><polyline points="3.3 7 12 12 20.7 7"/><line x1="12" y1="22" x2="12" y2="12"/>',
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
  ['gates', N('Galaxy Gates'), 'ring', N('Waves, aliens and gate rewards.'), true],
  ['events', N('Events'), 'calendar', N('Which event is on when in this world; the aliens of map events.'), true],
  ['reactors', N('Reactors'), 'zap', N('Reactors: prices, delivery and the pilot level they need, mining and capacity by level, strength, upgrades, cargo generators, research and rules.'), true],
  ['upgrades', N('Upgrades'), 'star', N('Item upgrades up to level 30: the price per level in credits or uridium, the upgrade time and the materials of each upgrade class.'), true],
  ['economy', N('Rewards and Economy'), 'star', N('Level thresholds, rank point formula, rank thresholds and the log disk cost of pilot points.'), true],
  ['weapons', N('Weapons'), 'zap', N('Laser fire rate, damage of laser ammunition and rockets, ammunition and rocket cooldowns.'), true],
  ['ships', N('Ships and Slots'), 'ship', N('Laser, generator and CPU slots of the ships; P.E.T. slots; drone item slots and the drone limit.'), true],
  ['cooldowns', N('Cooldowns'), 'clock', N('Cooldown and duration of P.E.T. gears, ship abilities, tech items and combat items (mines, Smart Bomb, Insta-Shield, EMP, CPUs).'), true],
  ['assembly', N('Assembly'), 'wand', N('Recipes of the Assembly window: materials, result, build time and limits; add the game\'s other recipes to the window or delete one.'), true],
  ['designs', N('Designs'), 'star', N('Bonuses of ship, drone and P.E.T. designs: damage, shield, HP, speed, cooldowns and more.'), true],
];
// section icon (images/ed_<section>.webp, OP-009); the weapons and ships sections have no painted icon: the game's PLT-2021 rocket, Goliath
const WE_GAME_ICONS = { weapons: 'ammunition_rocket_plt-2021', ships: 'ship_goliath', cooldowns: 'tech_energy-leech', assembly: 'resource_collectable_scrapium', designs: 'drone_designs_havoc',
  upgrades: 'equipment_weapon_laser_lf-4' };
const weIcon = (id, cls = 'we-icon') => {
  if (id === 'reactors') return h('img', { class: cls, src: 'images/reactors/menu_reactors_normal.png', alt: '' });   // Dark Dominion's XENO-R01
  if (!WE_GAME_ICONS[id]) return art('ed_' + id, cls);
  const el = gameIcon(WE_GAME_ICONS[id], cls.includes('large') || cls.includes('medium') ? 30 : 24);
  cls.split(' ').forEach(c => el.classList.add(c));
  return el;
};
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
    return h('tr', null, h('td', null, h('b', null, k.pilot || '?'), ' ', badge(k.company || '?', firmaCls(k.company)), k.active ? ' ' : null,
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
      if (!await confirmBox(T('Delete "{0}"?', w.name), T('The world is deleted; pilots whose default world is this one go back to the standard world. A deleted world is kept in the save/dunyalar/_silinenler folder.'), { ok: T('Delete'), danger: true })) return;
      const x = await act(() => api('/api/world/delete', { id: w.id }), T('World deleted.')); if (x) { DE.entries = x; if (DE.did === w.id) DE.did = null; renderWorld(); } } });
  popMenu(anchor, items);
}

async function weRename(w) {
  const name = await promptBox(T('Rename'), T('World name'), w.name); if (name == null) return;
  const x = await act(() => api('/api/world/update', { id: w.id, name }), T('Saved.')); if (x) { DE.entries = x; renderWorld(); }
}

// new world: name, description, cover, start (standard or a world); if taslaktan=true, the standard world's draft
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
  weMenuHeight();
}

// the section list's own scrollbar: it ends at the bottom of the visible page (the scrolling #content), wherever its top is now
// (below the world bar at first, at the top once it sticks), so the whole scrollbar is always on screen
function weMenuHeight() {
  const c = $('#content'), m = document.querySelector('.de-menu');
  if (!c || !m) return;
  const bottom = c.getBoundingClientRect().bottom, top = m.getBoundingClientRect().top;
  document.documentElement.style.setProperty('--we-menu-h', Math.max(160, Math.floor(bottom - top - 14)) + 'px');
}
window.addEventListener('resize', weMenuHeight);
document.addEventListener('scroll', e => { if (e.target && e.target.id === 'content') weMenuHeight(); }, true);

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
  ({ general: weGeneral, maps: weMaps, alien_spawns: weAliens, quests: weQuests, shop: weShop, auction: weAuction, boxes: weBoxes, gates: weGates, events: weEvents, reactors: weReactors, upgrades: weUpgrades, economy: weEconomy, weapons: weWeapons, ships: weShips, cooldowns: weCooldowns, assembly: weAssembly, designs: weDesigns }[b[0]])(area, b);
}
const weTitle = (b, ...extras) => h('div', { class: 'row between wrap we-section-head' }, h('div', null, h('h2', null, weIcon(b[0], 'we-icon large'), T(b[1])),
  h('div', { class: 'muted small' }, T(b[3]))), h('div', { class: 'row wrap', style: { gap: '8px' } }, ...extras));

// change: patch (file + path -> full value); on standard, to the draft. Debounced (for the same key the last value goes).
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

// number field: −/+ buttons, manual entry; cb(value) on change (decimals: digits kept after the point, whole numbers by default)
function weNumber(v, cb, { min = 0, max = 1e9, step = 1, width = 92, decimals = 0 } = {}) {
  const inp = h('input', { class: 'input num', type: 'number', min, max, step: step, value: v, style: { width: width + 'px' } });
  const set = x => { x = Math.max(min, Math.min(max, +(+x || 0).toFixed(decimals))); inp.value = x; cb(x); };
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

// the euro jackpot as a box reward (shop.JACKPOT_LOOT, user request 2026-11-23): counted in euro cents. Not a client item: only the box
// reward pickers offer it (quest rewards and auction lots are drawn by the client's own windows)
const WE_JACKPOT = 'currency_jackpot';
// the most of an amount the server keeps (worlds.BIG; user request 2026-11-28 "везде убери макс лимит в 2.14 лярда"): rewards, prices,
// item counts, recipe amounts ...; exact in a JavaScript number (below 2^53)
const WE_BIG = 1e15;
const WE_UPG_MAX = 1e15;               // upgrade prices and materials: no 32-bit cap (the plugin shows the real amount, the server charges it)
const weEuroHint = (loot, n) => loot !== WE_JACKPOT ? null
  : h('span', { class: 'small', style: { color: 'var(--ok)' } }, '= ' + [].concat(n).map(c => fmtEuro((+c || 0) / 100)).join(' – '));
const weStartCount = l => l === WE_JACKPOT ? 10 : l.startsWith('ammunition_') ? 100 : 1;
async function pickBoxReward(title) {
  if (!DE.items) { const r = await act(() => api('/api/world/items')); if (!r) return null; DE.items = r.items; }
  return pickItem(title, [WE_JACKPOT, ...DE.items]);
}

// items: the list to pick from (all of the client's items when not given)
async function pickItem(title = T('Select item'), items = null) {
  if (!items && !DE.items) { const r = await act(() => api('/api/world/items')); if (!r) return null; DE.items = r.items; }
  const source = items || DE.items;
  return new Promise(res => {
    let multiplier = 'all', q = '', limit = 120, done = false;
    const grid = h('div', { class: 'we-picker-grid' });
    const render = () => {
      const s = q.trim().toLowerCase();
      const list = source.filter(l => (multiplier === 'all' || itemCategory(l) === multiplier) && (!s || l.includes(s) || itemName(l).toLowerCase().includes(s)));
      fill(grid, ...list.slice(0, limit).map(l => h('button', { type: 'button', class: 'we-picker-item', title: l,
        onclick: () => { done = true; m.close(); res(l); } }, gameIcon(l, 44, null, 'box'), h('span', null, itemName(l)))),
        list.length > limit ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { limit += 240; render(); } }, T('{0} more items', fmtN(list.length - limit))) : null,
        !list.length ? h('div', { class: 'empty small muted' }, T('No matching items.')) : null);
    };
    const seg = h('div', { class: 'seg' }, ITEM_CATEGORY.map(([k, name]) => h('button', { class: k === multiplier ? 'on info' : '', onclick: e => {
      multiplier = k; seg.querySelectorAll('button').forEach(b => b.classList.remove('on', 'info')); e.currentTarget.classList.add('on', 'info'); render(); } }, T(name))));
    const search = h('input', { class: 'input', placeholder: T('Search by name or ID…'), oninput: e => { q = e.target.value; limit = 120; render(); } });
    const m = modal({ title: title, wide: true, onclose: () => { if (!done) res(null); }, body: h('div', { class: 'stack', style: { gap: '10px' } },
      search, seg, !GI.index ? h('div', { class: 'small muted' }, T('The game images are prepared once the game has been started with BepInEx.')) : null, grid) });
    render();
  });
}

async function alienList() {
  if (!DE.alien) { const r = await act(() => api('/api/world/section?section=alien_spawns&world=' + encodeURIComponent(DE.did))); if (!r) return null; DE.alien = r.alien_spawns; npcIconFill(DE.alien); }
  return DE.alien;
}
// aliens whose model has no npc_<model>_icon in the client (event copies, Saturn ships, Emperors, Uber pirates ...): a picture found by the model
// (ships), by the name in the client's sprite names (lanatum_icon, pirate_uber_barracuda_icon, npc_hitac-underboss) or by another alien of the
// same / shorter name that has one (Emperor Kristallon -> Kristallon); else the client's unknown alien picture (user request 2026-11-10)
function npcIconFill(list) {
  const S = GI.index?.sprite; if (!S) return;
  const words = u => (u.name || '').toLowerCase().replace(/[^a-z0-9\- ]+/g, ' ').split(/\s+/).map(x => x.replace(/^-+|-+$/g, '')).filter(Boolean);
  const own = u => u.icon && S[u.icon] ? u.icon : null;
  const byName = {};
  for (const u of list) { const k = words(u).join(' '); if (own(u) && !byName[k]) byName[k] = own(u); }
  const named = w => { const j = (s) => w.join(s);
    return byName[j(' ')] || [j('_') + '_icon', j('-') + '_icon', 'pirate_' + j('_') + '_icon', 'npc_' + j('-'), 'npc_' + j('_') + '_icon', j('_') + '_pink_icon'].find(k => S[k]); };
  for (const u of list) {
    if (own(u)) continue;
    let pic = null;
    const m = String(u.model || '');
    if (m.startsWith('ship_') || m === 'player') pic = itemSprite(m === 'player' ? 'ship_goliath' : m);
    const w = words(u);
    for (let n = w.length; n > 0 && !pic; n--)                 // the longest part of the name first: "boss kristallon oddity" -> "kristallon oddity" ... "kristallon"
      for (let i = 0; i + n <= w.length && !pic; i++) pic = named(w.slice(i, i + n));
    if (!pic && w.includes('mimesis')) pic = S.elite_ai_npc_mimesis_icon ? 'elite_ai_npc_mimesis_icon' : null;
    if (!pic && w.includes('cyborg')) pic = S.ai_npc_cyborg_red_icon ? 'ai_npc_cyborg_red_icon' : null;
    u.icon = pic || (S.npc_unknown_placeholder_icon ? 'npc_unknown_placeholder_icon' : u.icon);
  }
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

// ================================================================== UZAYLILAR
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
    row(T('Hit points'), 'hp', { max: WE_HP_MAX, step: 100, width: 150 }), row(T('Shield'), 'shield', { max: WE_SHIELD_MAX, step: 100, width: 120 }),
    row(T('Damage'), 'damage', { max: 1000000, step: 10 }), row(T('Speed'), 'speed', { max: 2000, step: 5 }),
    h('div', { class: 'we-field-row' + (std && std.aggressive !== t.aggressive ? ' changed' : '') }, h('label', null, T('Hostile')),
      h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: t.aggressive, onchange: e => { t.aggressive = e.target.checked; save(); refreshRows(); } }), h('span')),
      h('span', { class: 'small muted' }, t.aggressive ? T('Attacks you on sight.') : T('Fights back only when attacked.'))),
    h('div', { class: 'we-subtitle' }, T('Kill reward')),
    h('div', { class: 'we-reward-grid' }, REWARD_FIELD.map(([k, name, g]) => h('div', { class: 'we-reward' + (std && (std.reward || {})[k] !== t.reward[k] ? ' changed' : '') },
      art(g, 'we-reward-icon'), h('div', null, h('div', { class: 'small muted' }, T(name)), weNumber(t.reward[k] || 0, v => { t.reward[k] = v; save(); }, { max: WE_BIG, step: k === 'uridium' ? 1 : 10, width: 110 }))))),
    h('div', { class: 'we-subtitle' }, T('Cargo box (ore)')),
    // the ores in the box (× takes one out) and "+ Add ore" for the others (Osmium, Palladium ...); a new ore starts at 1
    h('div', { class: 'we-cargo' }, Object.entries(ORE_NAME).filter(([i]) => i in t.cargo).map(([i, loot]) =>
      h('div', { class: 'we-cargo-item' + (t.cargo[i] ? ' var' : '') }, gameIcon(loot, 26, null, 'box'), h('span', { class: 'small' }, itemName(loot)),
        weNumber(t.cargo[i] || 0, v => { t.cargo[i] = v; save(); }, { max: 100000, step: 1, width: 64 }),
        h('button', { type: 'button', class: 'chip link', title: T('Remove'), onclick: () => { delete t.cargo[i]; save(); refreshRows(); } }, '×'))),
      !Object.keys(t.cargo).length ? h('div', { class: 'small muted' }, T('No ore in the cargo box.')) : null),
    (() => { const free = Object.entries(ORE_NAME).filter(([i]) => !(i in t.cargo));
      return free.length ? h('div', { class: 'row', style: { gap: '8px' } }, h('select', { class: 'input', style: { width: '200px' }, onchange: e => {
        const i = e.target.value; if (!i) return; t.cargo[i] = 1; save(); refreshRows(); } },
        h('option', { value: '' }, '+ ' + T('Add ore')), free.map(([i, loot]) => h('option', { value: i }, itemName(loot))))) : null; })());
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
// "New map": a free client map id (its look in the game comes from the client) -> a custom map at the end of the chain C-1 ... (map_links.py)
async function weNewMap() {
  const r = await act(() => api('/api/world/map_slots?world=' + encodeURIComponent(DE.did))); if (!r) return;
  const free = r.slots.filter(s => s.free);
  if (!free.length) return toast(T('No free map ids left.'), 'warn');
  await alienList();
  const name = h('input', { class: 'input', value: '', maxlength: 24, placeholder: 'Nova' });
  const slot = h('select', { class: 'input' }, free.map(s => h('option', { value: s.id }, s.id + (s.client_name ? ' · ' + s.client_name : ''))));
  let level = 23;
  const hostSel = h('select', { class: 'input' }, ...(WE_MAPS || []).map(x => h('option', { value: x.id }, x.name)));
  const copy = h('select', { class: 'input' }, h('option', { value: '' }, T('Empty (no aliens)')), ...(WE_MAPS || []).map(x => h('option', { value: x.id }, x.name)));
  const m = modal({ title: T('New map'), body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'small muted' }, T('A portal on the map you pick leads to the new map, and a back portal leads back. The look of the map (background, planets) comes from the client map id you pick.')),
    field(T('Name'), name), field(T('Entry portal on the map'), hostSel), field(T('Map id (client)'), slot),
    field(T('Pilot level required'), weNumber(level, v => { level = v; }, { min: 1, max: 100, width: 70 })),
    field(T('Copy the spawn list from'), copy)),
    foot: [btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Create'), async () => {
      const x = await act(() => api('/api/world/new_map', { world: DE.did, name: name.value, slot: +slot.value, level, copy_from: copy.value, host: +hostSel.value }));
      if (!x) return;
      m.close(); DE.summary = Object.assign(DE.summary, x); weMenuCount(); weWarning();
      (DE.sec.hr || (DE.sec.hr = {})).selected = x.new_map; WE_MAPS = null; weRenderSection();
      toast(T('Map created.'), 'ok');
    }, 'primary')] });
}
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
  fill(area, h('div', { class: 'card we-map-card' }, weTitle(b, btn(T('New map'), weNewMap, 'sm primary', 'plus')), entries, h('div', { class: 'we-map' }, canvas, panel)));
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
    const cm = hm.custom, cmSave = (ch) => { const sp = Object.assign({}, cm.spec || {}, { name: cm.name, level: cm.level }, ch);
      Object.assign(cm, ch); return wePatch('custom_maps.json', jp('maps', hm.id), sp, { ms: 0 }); };
    const customBlock = cm ? h('div', { class: 'stack', style: { gap: '8px' } },
      h('div', { class: 'we-subtitle' }, T('Custom map')),
      h('div', { class: 'we-field-row' }, h('label', null, T('Name')), h('input', { class: 'input', value: cm.name, maxlength: 24, style: { width: '150px' },
        onchange: async e => { const r = await cmSave({ name: e.target.value }); if (r) { WE_MAPS = null; weRenderSection(); } else weRenderSection(); } })),
      h('div', { class: 'we-field-row' }, h('label', null, T('Pilot level required')), weNumber(cm.level, v => cmSave({ level: v }), { min: 1, max: 100, width: 60 })),
      cm.new ? btn(T('Delete the map'), async () => {
        if (!await confirmBox(T('Delete {0}?', hm.name), T('The map, its spawn list and its portals are removed; the previous map loses its forward portal.'), { ok: T('Delete'), danger: true })) return;
        const r = await act(() => api('/api/world/delete_map', { world: DE.did, id: hm.id })); if (!r) return;
        DE.summary = Object.assign(DE.summary, r); weMenuCount(); weWarning(); WE_MAPS = null; (DE.sec.hr || {}).selected = null; weRenderSection(); }, 'sm danger', 'trash') : null) : null;
    fill(panel, h('div', { class: 'stack', style: { gap: '10px' } }, customBlock,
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
  13: ['zap', N('Travel distance'), null], 7: ['zap', N('Deal damage'), null], 9: ['shield', N('Take damage'), null] };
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
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = r.quests.filter(g => eligible(g) && (!s || g.name.toLowerCase().includes(s) || String(g.id) === s));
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
    btn(T('New quest'), () => newQuest(), 'primary', 'plus')), h('div', { style: { margin: '12px 0' } }, seg), h('div', { class: 'we-two-col wide' }, entries, detail)));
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
      else if (kind === 'ore') { const l = await new Promise(res => popMenu(box.querySelector('.we-condition[data-i="' + i + '"] .de-kosul-hedef'), Object.entries(ORE_OLD).map(([k, loot]) => ({ label: itemName(loot), ic: 'box', fn: () => res([k]) })))); es = l; }
      else if (kind === 'map') { const l = await pickMap(T('Which map?'), [], { multi: false }); if (l) es = l; }
      if (es) save({ conditions: [{ id: c.id, matches: es }] });
    };
    const mapRestriction = async () => { const l = await pickMap(T('Only on these maps'), subMaps.map(x => String(x).replace(/^@/, ''))); if (l) save({ conditions: [{ id: c.id, map: l }] }); };
    return h('div', { class: 'we-condition', 'data-i': i }, h('div', { class: 'we-condition-icon' }, icon(t[0])),
      h('div', { class: 'we-condition-body' }, h('div', { class: 'small muted' }, T(t[1])),
        h('div', { class: 'row wrap', style: { gap: '8px' } },
          kind === 'duration' ? h('span', { class: 'we-condition-text' }, fmtDur(c.target / 1000)) : c.type === 34 ? null : weNumber(c.target, v => delay(() => save({ conditions: [{ id: c.id, target: v }] }, false)), { min: 0, max: 1e7, width: 70 }),
          kind && kind !== 'duration' ? h('button', { type: 'button', class: 'chip link de-kosul-hedef', onclick: pickTarget, title: T('Switch') },
            kind === 'item' ? gameIcon(c.matches[0], 20, null, 'box') : kind === 'npc' ? npcIcon((DE.alien || []).find(u => String(u.npc_id) === String(c.matches[0])), 20) : icon(t[0]),
            conditionTarget(c) || T('Select'), icon('edit')) : null,
          ['npc', 'item', null].includes(kind) && c.type !== 62 ? h('button', { type: 'button', class: 'chip link', onclick: mapRestriction, title: T('Map restriction') }, icon('map'),
            subMaps.length ? subMaps.map(mapLabel).join(', ') : T('On every map')) : null,
          sc && sc.target !== c.target && kind !== 'duration' ? weStd(sc.target, c.target, () => save({ conditions: [{ id: c.id, target: sc.target }] })) : null)));
  };
  const reward = ([l, n], i) => h('div', { class: 'we-reward-chip' }, gameIcon(l, 36, null, 'gift'), h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis', title: l }, itemName(l)),
    weNumber(n, v => { g.rewards[i][1] = Math.max(1, v); delay(() => save({ rewards: g.rewards }, false)); }, { min: 1, max: WE_BIG, width: 110 })),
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
      else if (x.type === 'sell') { const l = await new Promise(res => popMenu(body.querySelector('[data-h="' + i + '"] .de-kosul-hedef'), Object.entries(ORE_OLD).map(([k, loot]) => ({ label: itemName(loot), ic: 'box', fn: () => res([k, loot]) })))); if (l) { x.matches = [l[0]]; x.tag = itemName(l[1]); x.loot = l[1]; } }
      else if (x.type === 'exploring') { const l = await pickMap(T('Which map?'), [], { multi: false }); if (l) { x.matches = l; x.tag = l[0]; } }
      render();
    };
    const selectable = ['hunt', 'collect', 'sell', 'exploring'].includes(x.type);
    return h('div', { class: 'we-condition', 'data-h': i }, h('div', { class: 'we-condition-icon' }, icon(s[1])), h('div', { class: 'we-condition-body' }, h('div', { class: 'small muted' }, T(s[3])),
      h('div', { class: 'row wrap', style: { gap: '8px' } }, x.type !== 'exploring' ? weNumber(x.target, v => { x.target = Math.max(1, v); }, { min: 1, max: 1e7, width: 70 }) : null,
        selectable ? h('button', { type: 'button', class: 'chip link de-kosul-hedef' + (x.matches?.length ? '' : ' empty'), onclick: sec },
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
        if (['hunt', 'collect', 'exploring'].includes(k)) setTimeout(() => body.querySelector('[data-h="' + (g.targets.length - 1) + '"] .de-kosul-hedef')?.click(), 50); } },
        icon(icon2), h('b', null, T(name)), h('span', { class: 'small muted' }, T(is_open))))),
      g.targets.length ? h('div', { class: 'stack', style: { gap: '8px', marginTop: '14px' } }, g.targets.map(targetRow)) : null];
    else if (step === 1) iconEl = [h('p', { class: 'desc' }, T('What does the pilot earn when the quest is done?')),
      h('div', { class: 'we-rewards' }, g.rewards.map(([l, n], i) => h('div', { class: 'we-reward-chip' }, gameIcon(l, 36, null, 'gift'), h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis' }, itemName(l)),
        weNumber(n, v => { g.rewards[i][1] = Math.max(1, v); }, { min: 1, max: WE_BIG, width: 110 })), btn('', () => { g.rewards.splice(i, 1); render(); }, 'sm ghost icon', 'x'))),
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
  if (!cats.length) return fill(area, h('div', { class: 'card' }, weTitle(b), h('div', { class: 'empty muted' }, T('Shop catalog not found (data/yanitlar.json).'))));
  const f = DE.sec.shop || (DE.sec.shop = { multiplier: cats[0], q: '', filter_by: 'all' });
  if (!cats.includes(f.multiplier)) f.multiplier = cats[0];
  const grid = h('div', { class: 'shop-grid we-shop' });
  const priceText = (u, p) => fmtN(u) + (p === 'C' ? ' C.' : p === 'E' ? ' €' : ' U.');
  const render = () => {
    const s = f.q.trim().toLowerCase();
    const l = r.categories[f.multiplier].filter(it => (f.filter_by === 'all' || (f.filter_by === 'changed' ? it.world : it.world?.on_sale === false)) && (!s || itemName(it.lootId).toLowerCase().includes(s) || it.lootId.includes(s)));
    fill(grid, ...l.map(it => { const d = it.world || {}, closed = d.on_sale === false, changed = d.price != null;
      return h('button', { type: 'button', class: 'shop-card we-shop-card' + (closed ? ' off' : '') + (it.world ? ' changed' : ''), onclick: () => editProduct(it, render, r.categories[f.multiplier]) },
        gameIcon(it.lootId, 64, null, 'cart'), h('div', { class: 'shop-name', title: it.lootId }, itemName(it.lootId)),
        h('div', { class: 'shop-price ' + weCurClass(changed ? d.currency : it.currency) }, closed ? T('Not for sale') : priceText(changed ? d.price : it.price, changed ? d.currency : it.currency)),
        it.added ? h('div', { class: 'small', style: { color: 'var(--amber)' } }, T('Added in this world'))
          : changed && !closed ? h('div', { class: 'small dim we-strikethrough' }, priceText(it.price, it.currency)) : null); }),
      !l.length ? h('div', { class: 'empty small muted' }, T('No products.')) : null);
  };
  const CAT = typeof SHP_CATEGORY !== 'undefined' ? SHP_CATEGORY : {};
  fill(area, h('div', { class: 'stack' }, h('div', { class: 'card' },
    weTitle(b, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search…'), value: f.q, oninput: e => { f.q = e.target.value; render(); } }),
      btn(T('Add item'), () => addProduct(r, f.multiplier, CAT), 'sm primary', 'plus'),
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

// shop currencies: credits, uridium and the bonus-box euro jackpot (E, shop.WORLD_CURRENCY; UGS-HP01 for 5,000 €, 2026-12-05)
const WE_CURRENCY = [['C', N('Credits')], ['U', N('Uridium')], ['E', N('Euro jackpot')]];
const weCurClass = c => c === 'C' ? 'cred' : c === 'E' ? 'euro' : 'uri';

// the template of an added product, the row the game copies (its look in the shop: frame, quantity box): any other product of the tab, also
// one this world added there (UGS-HP01 drawn like SG3N-B03, user request 2026-12-05 "сделай что бы редактор принял образец"); Automatic:
// the tab's product whose id starts most like it (shop.Shop.template_for)
function weTemplateSelect(products, loot, value, onchange) {
  return h('select', { class: 'input', style: { maxWidth: '280px' }, onchange: e => onchange(e.target.value) },
    h('option', { value: '', selected: !value }, T('Automatic')),
    products.filter(p => p.lootId !== loot).map(p => h('option', { value: p.lootId, selected: p.lootId === value },
      itemName(p.lootId) + (p.added ? ' · ' + T('Added in this world') : ''))));
}

// a product the client's shop does not have (LF-4 ...): the items the server can give, into a tab with a price; the game copies a similar row of that
// tab (shop.Shop.add_world_products). The suggested tab: the one whose products share the longest start of the item id.
function addProduct(r, current, CAT) {
  const cats = Object.keys(r.categories);
  const common = (a, b) => { let i = 0; while (i < a.length && a[i] === b[i]) i++; return i; };
  const suggest = loot => cats.reduce((best, c) => { const n = Math.max(0, ...r.categories[c].map(it => common(loot, it.lootId))); return n > best[1] ? [c, n] : best; }, [current, -1])[0];
  pickItem(T('Add item to the shop'), r.sellable.filter(l => !cats.some(c => r.categories[c].some(it => it.lootId === l)))).then(loot => {
    if (!loot) return;
    let cat = suggest(loot), price = 10000, currency = 'U', template = '';
    const tplBox = h('div');
    const fillTemplates = () => fill(tplBox, weTemplateSelect(r.categories[cat], loot, template, v => { template = v; }));
    const tabs = h('select', { class: 'input', onchange: e => { cat = e.target.value; template = ''; fillTemplates(); } },
      cats.map(c => h('option', { value: c, selected: c === cat }, CAT[c] ? T(CAT[c]) : c)));
    fillTemplates();
    const seg = h('div', { class: 'seg' }, WE_CURRENCY.map(([k, name]) => h('button', { class: currency === k ? 'on info' : '',
      onclick: e => { currency = k; seg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === e.currentTarget)); seg.querySelectorAll('button').forEach(x => x.classList.toggle('info', x === e.currentTarget)); } }, T(name))));
    const m = modal({ title: itemName(loot), sub: loot, body: h('div', { class: 'stack', style: { gap: '14px' } },
      h('div', { class: 'row', style: { gap: '14px' } }, gameIcon(loot, 72, null, 'cart'),
        h('div', { class: 'small muted' }, T('The item is not in the game\'s shop. It is added to the chosen tab with this price.'))),
      h('div', { class: 'we-field-row' }, h('label', null, T('Shop tab')), tabs),
      h('div', { class: 'we-field-row' }, h('label', null, T('Price')), weNumber(price, v => { price = v; }, { min: 0, max: WE_BIG, step: 1000, width: 150 }), seg),
      h('div', { class: 'we-field-row wrap' }, h('label', null, T('Template')), tplBox,
        h('span', { class: 'small muted' }, T('The shop draws it like this product.')))),
      foot: [h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Add'), async () => {
        const res = await wePatch('shop', jp('products', loot), Object.assign({ price, currency, category: cat }, template ? { template } : {}), { ms: 0 });
        if (res) { m.close(); DE.sec.shop.multiplier = cat; toast(T('{0} added to the shop.', itemName(loot)), 'ok'); weRenderSection(); }
      }, 'primary', 'check')] });
  });
}

function editProduct(it, refresh, products) {
  const d = Object.assign({}, it.world || {}), fixed = it.fixed;
  let price = d.price ?? it.price, currency = d.currency || it.currency, on_sale = d.on_sale !== false, template = d.template || '';
  const save = async () => {
    const value = {}; if (!fixed && (price !== it.price || currency !== it.currency)) { value.price = price; value.currency = currency; } if (!on_sale) value.on_sale = false;
    if (it.added) Object.assign(value, { price, currency, category: d.category }, template ? { template } : {});   // an added product keeps its tab
    const empty = !Object.keys(value).length;
    const r = empty ? await weRevert('shop', jp('products', it.lootId)) : await wePatch('shop', jp('products', it.lootId), value, { ms: 0 });
    if (r) { it.world = empty ? null : value; if (it.added) { it.price = price; it.currency = currency; } refresh(); m.close(); }
  };
  const seg = h('div', { class: 'seg' }, WE_CURRENCY.map(([k, name]) => h('button', { class: currency === k ? 'on info' : '', disabled: fixed,
    onclick: e => { currency = k; seg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === e.currentTarget)); seg.querySelectorAll('button').forEach(x => x.classList.toggle('info', x === e.currentTarget)); } }, T(name))));
  const m = modal({ title: itemName(it.lootId), sub: it.lootId, body: h('div', { class: 'stack', style: { gap: '14px' } },
    h('div', { class: 'row', style: { gap: '14px' } }, gameIcon(it.lootId, 72, null, 'cart'), h('div', { class: 'small muted' }, it.added
      ? T('Added in this world: not in the game\'s own shop.') : T('Standard price: {0}', fmtN(it.price) + (it.currency === 'C' ? ' C.' : ' U.')))),
    fixed ? h('div', { class: 'alert info' }, icon('info'), h('div', null, T("This product's price is calculated by its own rule (drone count, P.E.T. level); you can only remove it from sale."))) : null,
    h('div', { class: 'we-field-row' }, h('label', null, T('Price')), weNumber(price, v => { price = v; }, { min: 0, max: WE_BIG, step: currency === 'C' ? 1000 : 10, width: 150 }), seg),
    h('div', { class: 'we-field-row' }, h('label', null, T('For sale')), h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: on_sale, onchange: e => { on_sale = e.target.checked; } }), h('span')),
      h('span', { class: 'small muted' }, T("If off, it doesn't appear in the shop and can't be bought."))),
    it.added && products ? h('div', { class: 'we-field-row wrap' }, h('label', null, T('Template')),
      weTemplateSelect(products, it.lootId, template, v => { template = v; }), h('span', { class: 'small muted' }, T('The shop draws it like this product.'))) : null),
    foot: [it.added ? btn(T('Remove from the shop'), async () => { if (await weRevert('shop', jp('products', it.lootId))) { m.close(); weRenderSection(); } }, 'ghost danger', 'trash')
      : it.world ? btn(T('Reset to standard'), async () => { if (await weRevert('shop', jp('products', it.lootId))) { it.world = null; refresh(); m.close(); } }, 'ghost', 'undo') : null,
      h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Save'), save, 'primary', 'check')] });
}

function bulkPrice(products, refresh) {
  let percent = 100;
  const m = modal({ title: T('Bulk price'), sub: T('Sets the price of products in this category to a percentage of the standard price.'), body: h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-field-row' }, h('label', null, T('Standard price')), weNumber(percent, v => { percent = v; }, { min: 0, max: 1000, step: 10, width: 70 }), h('span', null, '%')),
    h('div', { class: 'chips' }, [25, 50, 75, 150, 200].map(p => h('button', { type: 'button', class: 'chip link', onclick: e => { percent = p; e.currentTarget.closest('.body').querySelector('input').value = p; } }, '%' + p)))),
    foot: [btn(T('Cancel'), () => m.close(), 'ghost'), btn(T('Apply'), async () => {
      m.close(); const l = products.filter(it => !it.fixed && !it.added && it.world?.on_sale !== false), did = DE.did;     // added products have no standard price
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
        l.instant ? weNumber(l.price, v => { l.price = v; save(); }, { min: 0, max: WE_BIG, step: 100, width: 110 }) : h('span', { class: 'small dim' }, T('bid only')),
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
  // opening time of every keyed box (boxes.json open_sec -> loot.OPEN_SEC): the ship waits on the box with the collection beam; 0 = at once like a bonus box
  const sec = { v: r.open_sec };
  const saveSec = v => { sec.v = v; return wePatch('boxes.json', jp('open_sec'), v); };
  const fmtOpen = s => s ? s + ' ' + T('s') : T('Instantly');
  const openTime = h('div', { class: 'we-field-row' + (r.open_sec !== r.open_sec_default ? ' changed' : ''), style: { marginTop: '10px' } },
    h('label', { style: { width: '260px' } }, T('Opening time of booty boxes')),
    weNumber(sec.v, saveSec, { min: 0, max: 60, step: 0.1, width: 56, decimals: 1 }), h('span', { class: 'muted small' }, T('s')),
    weStd(r.open_sec_default, sec.v, () => saveSec(r.open_sec_default).then(() => weRenderSection()), fmtOpen),
    h('div', { class: 'chips' }, [0, 0.5, 1, 3, 5].map(s => h('button', { type: 'button', class: 'chip link', onclick: () => saveSec(s).then(() => weRenderSection()) }, fmtOpen(s)))),
    h('span', { class: 'small muted', style: { flexBasis: '100%' } }, T('All boxes opened with a key (pirate booty, Black Light, Astral ...): the ship stays on the box this long. 0 = picked up at once like a bonus box.')));
  // all event boxes at once: always on the maps / only during their event
  const eventBoxes = r.boxes.filter(k => k.event);
  const allWhen = v => async () => {
    for (const k of eventBoxes)
      await wePatch('boxes.json', jp('boxes', k.type), { count: k.count, renew_sec: k.renew_sec, maps: k.maps, reward: k.reward, always: v }, { ms: 0 });
    toast(T('{0} boxes updated.', eventBoxes.length), 'ok'); weRenderSection();
  };
  const allRow = eventBoxes.length ? h('div', { class: 'we-field-row' },
    h('label', { style: { width: '260px' } }, T('Event boxes ({0})', eventBoxes.length)),
    h('span', { class: 'small muted' }, T('{0} of them always on the maps', eventBoxes.filter(k => k.always).length)),
    btn(T('All always'), allWhen(true), 'sm', 'check'), btn(T('All during the event'), allWhen(false), 'sm ghost', 'calendar')) : null;
  fill(area, h('div', { class: 'card' }, weTitle(b), openTime, allRow, h('div', { class: 'we-two-col narrow-list' }, entries, detail)));
  render();
}

function bonusDetail(o, r) {
  const route = jp(o.id === 'bonus' ? 'bonus_boxes' : 'bonus_box_4x'), rows = r[o.id].map(x => x.slice());
  const box = h('div', { class: 'stack', style: { gap: '6px' } });
  // the section's data gets the change too: picking another box and coming back drew this one again from the data loaded when the section
  // opened, so an added reward vanished from view and the next change saved the old list over it (user report 2026-11-25)
  const save = () => { o.changed = true; r[o.id] = rows.map(x => x.slice()); wePatch('npc.json', route, rows); };
  const render = () => fill(box, ...rows.map((x, i) => h('div', { class: 'we-box-row' }, gameIcon(x[0], 32, null, 'gift'),
    h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name', title: x[0] }, itemName(x[0])),
      h('div', { class: 'we-box-controls' }, h('span', { class: 'small muted' }, x[0] === WE_JACKPOT ? T('Cents') : T('Quantity')),
        weNumber(x[1], v => { x[1] = Math.max(1, v); save(); if (x[0] === WE_JACKPOT) render(); }, { min: 1, max: 1e7, width: 70 }), weEuroHint(x[0], x[1]),
        h('span', { class: 'we-percent' }, '%' + (100 / rows.length).toFixed(1)))),
    btn('', () => { if (rows.length < 2) return toast(T('A bonus box needs at least one reward.'), 'info'); rows.splice(i, 1); save(); render(); }, 'sm ghost icon', 'x'))),
    h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickBoxReward(T('Add reward')); if (!l) return; rows.push([l, weStartCount(l)]); save(); render(); } },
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
  const save = () => {
    const v = { count: k.count, renew_sec: k.renew_sec, maps: k.maps, reward: k.reward, always: !!k.always };
    o.changed = true;
    Object.assign(o.box, JSON.parse(JSON.stringify(v)));   // the section's data too (see bonusDetail): coming back shows the change
    return wePatch('boxes.json', route, v);
  };
  // an event box: on the maps only while its event runs, or always (World Editor)
  const when = k.event ? h('div', { class: 'we-field-row' }, h('label', null, T('On the maps')),
    h('div', { class: 'seg' }, [[false, N('During the event')], [true, N('Always')]].map(([v, name]) => h('button', { class: !!k.always === v ? 'on info' : '',
      onclick: async () => { k.always = v; o.box.always = v; o.box.calendar = v ? null : k.event; await save(); weRenderSection(); } }, T(name)))),
    h('span', { class: 'small muted' }, T('Event: {0}', [].concat(k.event).join(', ')))) : null;
  const table = h('div', { class: 'stack', style: { gap: '6px' } });
  const percent = w => { const t = k.reward.reduce((a, x) => a + (+x[2] || 0), 0); return t ? (100 * w / t).toFixed(w * 100 / t < 1 ? 2 : 1) : '0'; };
  const render = () => fill(table, ...k.reward.map((x, i) => {
    const pack = x[0] === 'package';
    const weight = h('input', { class: 'input num we-weight', type: 'number', min: 0, step: 'any', value: x[2], title: T('Weight'),
      onchange: e => { x[2] = Math.max(0, +e.target.value || 0); save(); render(); } });
    return h('div', { class: 'we-box-row' }, pack ? h('span', { class: 'we-bundle' }, x[1].slice(0, 4).map(([l]) => gameIcon(l, 16, null, 'gift'))) : gameIcon(x[0], 32, null, 'gift'),
      h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name', title: pack ? x[1].map(([l, n]) => n + ' × ' + l).join('\n') : x[0] }, pack ? T('Bundle ({0} items)', x[1].length) : itemName(x[0])),
        h('div', { class: 'we-box-controls' },
          pack ? null : h('span', { class: 'small muted' }, x[0] === WE_JACKPOT ? T('Cents') : T('Quantity')),
          pack ? null : Array.isArray(x[1]) ? [weNumber(x[1][0], v => { x[1][0] = Math.max(1, v); save(); if (x[0] === WE_JACKPOT) render(); }, { min: 1, max: 1e7, width: 52 }), '–',
            weNumber(x[1][1], v => { x[1][1] = Math.max(1, v); save(); if (x[0] === WE_JACKPOT) render(); }, { min: 1, max: 1e7, width: 52 })]
            : weNumber(x[1], v => { x[1] = Math.max(1, v); save(); if (x[0] === WE_JACKPOT) render(); }, { min: 1, max: 1e7, width: 70 }),
          pack ? null : weEuroHint(x[0], x[1]),
          h('span', { class: 'small muted' }, T('Weight')), weight, h('span', { class: 'we-percent' }, '%' + percent(+x[2] || 0)))),
      btn('', () => { if (k.reward.length < 2) return toast(T('A box needs at least one reward.'), 'info'); k.reward.splice(i, 1); save(); render(); }, 'sm ghost icon', 'x'));
  }), h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
    const l = await pickBoxReward(T('Add reward')); if (!l) return; k.reward.push([l, weStartCount(l), 5]); save(); render(); } }, icon('plus'), T('Add reward')));
  render();
  const classes = h('div', { class: 'chips' });
  const renderClass = () => fill(classes, ...r.classes.map(s => h('button', { type: 'button', class: 'chip link we-class' + (k.maps.includes(s) ? ' on' : ''),
    onclick: () => { k.maps = k.maps.includes(s) ? k.maps.filter(x => x !== s) : [...k.maps, s]; save(); renderClass(); } },
    k.maps.includes(s) ? icon('check') : icon('plus'), MAP_CLASS_NAME[s] ? T(MAP_CLASS_NAME[s]) : s)));
  renderClass();
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, boxIcon(k, 56), h('div', null, h('div', { class: 'de-h3' }, k.name),
      h('div', { class: 'small muted' }, T('To open: {0}', itemName(k.key)), k.calendar ? ' · ' + T('spawns only while the event is running') : ''))),
    when,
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

// a gate's picture (worlds.gates 'pic' / 'sprites'): its portal (ui/images/gates, from Dark Dominion's portal sheets), else the client's own
// picture from its image dump (the Galaxy Gates window's gate art, the event's top-menu icon), else the section's art
function gatePic(g, large) {
  const size = large ? 56 : 36, cls = 'we-gate-icon' + (large ? ' large' : '');
  if (g.pic) return h('img', { class: cls, src: g.pic, alt: '' });
  const s = (g.sprites || []).find(n => GI.index?.sprite[n]);
  return s ? sprite(s, size) : art('ed_gates', cls);
}

async function weGates(area, b) {
  const r = await act(() => api('/api/world/section?section=gates&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'gates') return;
  const f = DE.sec.qp || (DE.sec.qp = { selected: r.gates[0]?.key, on: {} });
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const item = g => h('button', { type: 'button', class: 'de-npc' + (f.selected === g.key ? ' on' : '') + (g.changed ? ' changed' : ''),
    onclick: () => { f.selected = g.key; render(); } }, gatePic(g),
    h('div', { class: 'we-npc-name' }, h('b', null, g.name), h('div', { class: 'small muted' },
      g.kind === 'event' ? T('{0} waves · {1} lives', g.waves.length, fmtN(g.hp)) : T('{0} waves · {1} parts', g.waves.length, g.part))));
  const group = (title, list) => list.length ? [h('div', { class: 'we-subtitle', style: { margin: '6px 2px 2px' } }, title), ...list.map(item)] : [];
  const render = () => {
    fill(entries, ...group(T('Galaxy Gates'), r.gates.filter(g => g.kind !== 'event')), ...group(T('Event gates'), r.gates.filter(g => g.kind === 'event')));
    const g = r.gates.find(x => x.key === f.selected) || r.gates[0];
    fill(detail, g.kind === 'event' ? eventGateDetail(g, f, r.items) : gateDetail(g, f, r.items));
  };
  fill(area, h('div', { class: 'card' }, weTitle(b), h('div', { class: 'we-two-col narrow-list' }, entries, detail)));
  render();
}

// one wave of a gate (a Galaxy Gate or an event gate: the same wave format): its aliens, switch type, quantity, hit points, shield, damage
function gateWave(g, f, w, n, save) {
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
        value(T('Hit points'), a.hp, v => { a.hp = v; save(); }, { max: WE_HP_MAX, step: 1000, width: 110 }),
        value(T('Shield'), a.shield, v => { a.shield = v; save(); }, { max: WE_SHIELD_MAX, step: 1000, width: 100 }),
        value(T('Damage'), a.damage, v => { a.damage = v; save(); }, { max: 1000000, step: 50, width: 62 })))))) : null;
  const summary = h('span', { class: 'small muted' }, T('{0} aliens', fmtN(total)));
  return h('div', { class: 'we-wave' + (is_open ? ' open' : '') }, h('button', { type: 'button', class: 'we-wave-title', onclick: () => { f.on[g.key + n] = !is_open; weRenderSection(); } },
    icon(is_open ? 'chevR' : 'chevR'), h('b', null, T('Wave {0}', ROMAN(n))), h('span', { class: 'we-wave-icons' }, w.alien_spawns.slice(0, 6).map(a => npcIcon(a, 22))), h('span', { class: 'spacer' }), summary), body);
}

// items: the items the server can give (a new lucky reward is picked from them)
function gateDetail(g, f, items) {
  const route = jp('gates', g.key), std = g.standard;
  // lucky rewards: the whole list; a standard row by its index (std: its special fields stay), a row added here by its item
  const chanceOut = x => x.std != null ? { std: x.std, count: x.count, probability: x.probability } : { item: x.item, count: x.count, probability: x.probability };
  const save = () => {
    g.changed = true;
    return wePatch('gates.json', route, { part: g.part, hp: g.hp, reward: Object.assign({}, g.reward, { ammunition: g.ammunition, chance: g.chance.map(chanceOut) }),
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
  const wave = (w, n) => gateWave(g, f, w, n, save);
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, gatePic(g, true), h('div', null, h('div', { class: 'de-h3' }, g.name), h('div', { class: 'small muted' }, T('{0} waves', g.waves.length)))),
    row(T('Parts required'), 'part', { min: 1, max: 10000, width: 64 }), row(T('Hit points'), 'hp', { min: 1, max: 100, width: 50 }),
    h('div', { class: 'we-subtitle' }, T('Gate reward')),
    h('div', { class: 'we-reward-grid' }, GATE_REWARD_FIELD.filter(([k]) => k in g.reward).map(([k, name, looks]) => h('div', { class: 'we-reward' + (std && std.reward[k] !== g.reward[k] ? ' changed' : '') },
      looks.startsWith('source_') ? art(looks, 'we-reward-icon') : gameIcon(looks || null, 30, null, 'gift'), h('div', null, h('div', { class: 'small muted' }, T(name)),
        weNumber(g.reward[k] || 0, v => { g.reward[k] = v; save(); }, { max: WE_BIG, step: k === 'ep' ? 10000 : k === 'honor' ? 1000 : 10, width: 110 }))))),
    h('div', { class: 'we-subtitle' }, T('Ammo and item reward')), ammo,
    h('div', { class: 'we-subtitle' }, T('Lucky rewards')),
    h('div', { class: 'stack', style: { gap: '6px' } }, g.chance.map((x, i) => h('div', { class: 'we-box-row' + (x.std == null ? ' changed' : '') },
      x.package ? icon('gift') : gameIcon(x.item, 32, null, 'gift'), h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' },
        x.package ? T('Ore bundle') : x.item === 'design_choice' ? T('Design (one of several)') : itemName(x.item), x.std == null ? badge(T('Added'), 'orange') : null),
        h('div', { class: 'we-box-controls' },
          typeof x.count === 'number' && !x.package ? [h('span', { class: 'small muted' }, T('Quantity')), weNumber(x.count, v => { x.count = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 60 })] : null,
          h('span', { class: 'small muted' }, T('Chance')), h('input', { class: 'input num we-weight', type: 'number', min: 0, max: 100, step: 'any', value: +(x.probability * 100).toFixed(3),
            onchange: e => { x.probability = Math.max(0, Math.min(100, +e.target.value || 0)) / 100; save(); } }), h('span', { class: 'we-percent' }, '%'))),
      btn('', async () => { g.chance.splice(i, 1); await save(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove reward') }))),
      h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
        const l = await pickItem(T('Add lucky reward'), items); if (!l) return;
        g.chance.push({ item: l, count: 1, probability: 0.1, std: null, package: false }); await save(); weRenderSection(); } },
        icon('plus'), T('Add reward'))),
    h('div', { class: 'we-subtitle' }, T('Waves')),
    h('p', { class: 'small muted', style: { margin: 0 } }, T("When the quantity changes, the wave's subgroups are split proportionally. The wave alien multiplier from Game Settings is applied on top of this.")),
    h('div', { class: 'stack', style: { gap: '6px' } }, g.waves.map(wave)),
    g.changed ? btn(T('Reset the gate to standard'), async () => { if (await weRevert('gates.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// an event gate (event_gates.json: Gauntlet of Plutus, Trial of Terrors, Birthday, Quarantine Zone, Invasion, Permafrost, The Breach,
// Devolarium; user request 2026-11-23): lives, the completion reward (EP, honor, uridium, items, lucky rewards) and the waves
// (worlds._clean_event_gate); maps, rules and texts stay the game's
function eventGateDetail(g, f, items) {
  const route = jp('gates', g.key), std = g.standard;
  const save = () => {
    g.changed = true;
    return wePatch('event_gates.json', route, { hp: g.hp, reward: Object.assign({}, g.reward, { items: g.items, chance: g.chance.map(x => [x.item, x.count, x.probability]) }),
      waves: g.waves.map(w => ({ alien_spawns: w.alien_spawns.map(a => ({ type: a.type, count: a.count, hp: a.hp, shield: a.shield, damage: a.damage, speed: a.speed })) })) });
  };
  const lives = h('div', { class: 'we-field-row' + (std && std.hp !== g.hp ? ' changed' : '') }, h('label', null, T('Lives')),
    weNumber(g.hp, v => { g.hp = v; save(); }, { min: 1, max: 1000000, width: 80 }), std ? weStd(std.hp, g.hp, () => { g.hp = std.hp; save(); weRenderSection(); }) : null);
  const itemsBox = h('div', { class: 'we-rewards' });
  const renderItems = () => fill(itemsBox, ...g.items.map((row, i) => h('div', { class: 'we-reward-chip' }, gameIcon(row[0], 32, null, 'gift'),
    h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis' }, itemName(row[0])), weNumber(row[1], v => { row[1] = Math.max(1, v); save(); }, { min: 1, max: 1e8, step: 100, width: 80 })),
    btn('', () => { g.items.splice(i, 1); save(); renderItems(); }, 'sm ghost icon', 'x'))),
    h('button', { type: 'button', class: 'we-reward-add', onclick: async () => { const l = await pickItem(T('Add reward'), items); if (!l) return; g.items.push([l, 1]); save(); renderItems(); } },
      icon('plus'), T('Add reward')));
  renderItems();
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, gatePic(g, true), h('div', null, h('div', { class: 'de-h3' }, g.name),
      h('div', { class: 'small muted' }, T('Event gate') + ' · ' + T('{0} waves', g.waves.length)))),
    lives,
    h('div', { class: 'we-subtitle' }, T('Gate reward')),
    h('div', { class: 'we-reward-grid' }, GATE_REWARD_FIELD.filter(([k]) => k in g.reward).map(([k, name, looks]) => h('div', { class: 'we-reward' + (std && std.reward[k] !== g.reward[k] ? ' changed' : '') },
      looks.startsWith('source_') ? art(looks, 'we-reward-icon') : gameIcon(looks || null, 30, null, 'gift'), h('div', null, h('div', { class: 'small muted' }, T(name)),
        weNumber(g.reward[k] || 0, v => { g.reward[k] = v; save(); }, { max: WE_BIG, step: k === 'ep' ? 10000 : k === 'honor' ? 1000 : 10, width: 110 }))))),
    h('div', { class: 'we-subtitle' }, T('Ammo and item reward')), itemsBox,
    h('div', { class: 'we-subtitle' }, T('Lucky rewards')),
    h('div', { class: 'stack', style: { gap: '6px' } }, g.chance.map((x, i) => h('div', { class: 'we-box-row' },
      gameIcon(x.item, 32, null, 'gift'), h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, itemName(x.item)),
        h('div', { class: 'we-box-controls' },
          h('span', { class: 'small muted' }, T('Quantity')), weNumber(x.count, v => { x.count = Math.max(1, v); save(); }, { min: 1, max: 1e7, width: 60 }),
          h('span', { class: 'small muted' }, T('Chance')), h('input', { class: 'input num we-weight', type: 'number', min: 0, max: 100, step: 'any', value: +(x.probability * 100).toFixed(3),
            onchange: e => { x.probability = Math.max(0, Math.min(100, +e.target.value || 0)) / 100; save(); } }), h('span', { class: 'we-percent' }, '%'))),
      btn('', async () => { g.chance.splice(i, 1); await save(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove reward') }))),
      h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
        const l = await pickItem(T('Add lucky reward'), items); if (!l) return;
        g.chance.push({ item: l, count: 1, probability: 0.1 }); await save(); weRenderSection(); } },
        icon('plus'), T('Add reward'))),
    h('div', { class: 'we-subtitle' }, T('Waves')),
    h('p', { class: 'small muted', style: { margin: 0 } }, T("When the quantity changes, the wave's subgroups are split proportionally. The wave alien multiplier from Game Settings is applied on top of this.")),
    h('div', { class: 'stack', style: { gap: '6px' } }, g.waves.map((w, n) => gateWave(g, f, w, n, save))),
    g.changed ? btn(T('Reset the gate to standard'), async () => { if (await weRevert('event_gates.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// ================================================================== EVENTS
const EVENT_FILTER = [['map', N('Map events')], ['yearly', N('Yearly')], ['weekly', N('Weekly')], ['spaceball', N('Spaceball')], ['hitac', N('H.I.T.A.C.')],
  ['fanshop', N('Spaceball Fanshop')], ['changed', N('Modified')]];
const EVENT_STATUS = [['calendar', N('By calendar'), 'info'], ['on', N('Always on'), 'ok'], ['off', N('Off'), 'err']];
const today = (day = 0) => new Date(Date.now() + day * 86400000).toISOString().slice(0, 10);

async function weEvents(area, b) {
  await alienList();
  const r = await act(() => api('/api/world/section?section=events&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'events') return;
  const f = DE.sec.label || (DE.sec.label = { filter_by: 'map', q: '', selected: null, history: false });
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' });
  const render = () => {
    if (f.filter_by === 'hitac' || f.filter_by === 'fanshop') return weDDEvents(r, f, entries, detail, render);      // Dark Dominion's events
    if (f.filter_by === 'spaceball') return weSpaceball(r, f, entries, detail, render);                        // company bonus, goal boxes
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

// Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop (user request 2026-11-23: "в панели для редактирования наград"; dd_events.json,
// worlds._clean_dd_events): the four tickets' reward tables (chance, from, to), the Fanshop's products and the drop rules; the game server reads
// them when it starts. DD's editor shows each reward as "<item>: chance, %", "from", "to".
const DD_IMG = n => 'images/ddevents/' + n;
const DD_MODES = [['each', N('per piece')], ['batch', N('in packs')], ['once', N('once')]];

function weDDEvents(r, f, entries, detail, render) {
  const d = r.dd, hitac = f.filter_by === 'hitac';
  const pick = k => { f.selected = k; render(); };
  const entry = (k, pic, name, sub, changed) => h('button', { type: 'button', class: 'de-npc' + (f.selected === k ? ' on' : '') + (changed ? ' changed' : ''),
    onclick: () => pick(k) }, pic, h('div', { class: 'we-npc-name' }, h('b', null, name), sub ? h('div', { class: 'small muted' }, sub) : null));
  const rulesPic = weIcon('events', 'we-gate-icon');
  if (hitac) {
    if (!f.selected || !(f.selected === 'rules' || d.tickets.some(t => t.key === f.selected))) f.selected = d.tickets[0]?.key || 'rules';
    fill(entries, entry('rules', rulesPic, T('Drop rules'), T('Ticket boxes per destroyed H.I.T.A.C.'), d.rules_changed),
      ...d.tickets.map(t => entry(t.key, h('img', { src: DD_IMG(t.img), class: 'we-dd-ticket', alt: '' }), t.name[I18N.lang] || t.name.en || t.key,
        T('{0} rewards', t.rewards.length), t.changed)));
    fill(detail, f.selected === 'rules' ? ddRules(d, true, r.items) : ddTicket(d.tickets.find(t => t.key === f.selected), r.items));
    return;
  }
  if (!f.selected || !(f.selected === 'rules' || d.products.some(p => p.key === f.selected))) f.selected = 'rules';
  fill(entries, entry('rules', h('img', { src: DD_IMG(d.coin_img), class: 'we-dd-ticket', alt: '' }), T('Drop rules'), T('Spaceball Coins per goal'), d.rules_changed),
    ...d.products.map(p => entry(p.key, gameIcon(p.loot, 34, null, 'gift'), itemName(p.loot),
      p.mode === 'once' ? T('Price: {0} Coins', fmtN(p.coins)) : p.mode === 'batch' ? T('Price: {0} Coin = {1} shots', fmtN(p.coins), fmtN(p.per || 100))
        : T('Price: {0} Coin = 1', fmtN(p.coins)), false)),
    h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
      const l = await pickItem(T('Which item?'), r.items); if (!l) return;
      d.products.push({ key: l.replace(/^[a-z]+_/, '').replace(/[^\w-]/g, ''), loot: l, mode: 'each', coins: 1 });
      f.selected = d.products[d.products.length - 1].key; await ddSaveProducts(d); weRenderSection(); } }, icon('plus'), T('Add product')),
    d.products_changed ? btn(T('Reset to standard'), async () => { if (await weRevert('dd_events.json', '/shop/products')) weRenderSection(); }, 'sm ghost', 'undo') : null);
  fill(detail, f.selected === 'rules' ? ddRules(d, false, r.items) : ddProduct(d, d.products.find(p => p.key === f.selected)));
}

async function ddSaveProducts(d) {
  d.products_changed = true;
  const r = await wePatch('dd_events.json', '/shop/products', d.products.map(p => Object.assign({ key: p.key, loot: p.loot, mode: p.mode, coins: p.coins },
    p.mode === 'batch' ? { per: p.per || 100 } : {})));
  return r;
}

function ddTicket(t, items) {
  if (!t) return h('div', { class: 'empty muted' }, T('Pick an event on the left.'));
  const route = jp('tickets', t.key);
  const save = () => { t.changed = true; return wePatch('dd_events.json', route, { rewards: t.rewards.map(x => ({ loot: x.loot, chance: x.chance, min: x.min, max: x.max })) }); };
  const total = () => t.rewards.reduce((a, x) => a + (+x.chance || 0), 0);
  const sum = h('span', { class: 'small muted' });
  const showSum = () => { sum.textContent = T('Chances are relative: the generator picks one row by its share of the total ({0}).', +total().toFixed(2)); };
  showSum();
  const num = (v, cb, opts) => weNumber(v, cb, Object.assign({ width: 78 }, opts));
  const row = (x, i) => h('div', { class: 'we-box-row' + (JSON.stringify(t.standard[i]) !== JSON.stringify(x) ? ' changed' : '') }, gameIcon(x.loot, 32, null, 'gift'),
    h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, itemName(x.loot)),
      h('div', { class: 'we-box-controls' },
        h('span', { class: 'small muted' }, T('{0}: chance, %', '')), h('input', { class: 'input num we-weight', type: 'number', min: 0, max: 100, step: 'any', value: x.chance,
          onchange: e => { x.chance = Math.max(0, Math.min(100, +e.target.value || 0)); save(); showSum(); } }),
        h('span', { class: 'small muted' }, T('from')), num(x.min, v => { x.min = Math.max(1, v); if (x.max < x.min) x.max = x.min; save(); }, { min: 1, max: WE_BIG }),
        h('span', { class: 'small muted' }, T('to')), num(x.max, v => { x.max = Math.max(x.min, v); save(); }, { min: 1, max: WE_BIG }))),
    btn('', async () => { if (t.rewards.length <= 1) return; t.rewards.splice(i, 1); await save(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove reward') }));
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, h('img', { src: DD_IMG(t.img), class: 'we-dd-ticket large', alt: '' }),
      h('div', null, h('div', { class: 'de-h3' }, 'H.I.T.A.C.: ' + (t.name[I18N.lang] || t.name.en || t.key)),
        h('div', { class: 'small muted' }, T('Rewards, chances and amounts of the four tickets (H.I.T.A.C. Generator).')))),
    sum, h('div', { class: 'stack', style: { gap: '6px' } }, t.rewards.map(row),
      h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
        const l = await pickItem(T('Add reward'), items); if (!l) return;
        t.rewards.push({ loot: l, chance: 1, min: 1, max: 1 }); await save(); weRenderSection(); } }, icon('plus'), T('Add reward'))),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Changes apply when the game server starts.')),
    t.changed ? btn(T('Reset to standard'), async () => { if (await weRevert('dd_events.json', route)) weRenderSection(); }, 'sm ghost', 'undo') : null);
}

function ddProduct(d, p) {
  if (!p) return h('div', { class: 'empty muted' }, T('Pick an event on the left.'));
  const save = () => ddSaveProducts(d);
  const mode = h('div', { class: 'seg' }, DD_MODES.map(([k, name]) => h('button', { class: p.mode === k ? 'on info' : '',
    onclick: () => { p.mode = k; if (k === 'batch' && !p.per) p.per = 100; save(); weRenderSection(); } }, T(name))));
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, gameIcon(p.loot, 56, null, 'gift'), h('div', null, h('div', { class: 'de-h3' }, itemName(p.loot)),
      h('div', { class: 'small muted' }, T('Products and prices of the Spaceball Fanshop (Spaceball Coins).')))),
    h('div', { class: 'we-field-row' }, h('label', null, T('Sold')), mode),
    h('div', { class: 'we-field-row' }, h('label', null, T('Price (coins)')), weNumber(p.coins, v => { p.coins = Math.max(0, v); save(); }, { min: 0, max: WE_BIG, width: 110 })),
    p.mode === 'batch' ? h('div', { class: 'we-field-row' }, h('label', null, T('Pieces per price')), weNumber(p.per || 100, v => { p.per = Math.max(1, v); save(); },
      { min: 1, max: 1e6, width: 90 })) : null,
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Changes apply when the game server starts.')),
    btn(T('Remove product'), async () => { d.products = d.products.filter(x => x !== p); await save(); weRenderSection(); }, 'sm ghost', 'x'));
}

function ddRules(d, hitac, items) {
  const R = d.rules, S0 = d.rules_standard;
  const field = (name, v, cb, opts, std) => h('div', { class: 'we-field-row' + (std != null && std !== v ? ' changed' : '') }, h('label', null, name),
    weNumber(v, cb, Object.assign({ width: 80 }, opts)));
  const out = [h('div', { class: 'we-detail-head' }, hitac ? weIcon('events', 'we-gate-icon large') : h('img', { src: DD_IMG(d.coin_img), class: 'we-dd-ticket large', alt: '' }),
    h('div', null, h('div', { class: 'de-h3' }, T('Drop rules')), h('div', { class: 'small muted' }, hitac ? T('H.I.T.A.C. tickets') : T('Spaceball Coins per goal'))))];
  if (hitac) {
    const hb = R.hitac_boxes;
    const saveHb = () => wePatch('dd_events.json', '/hitac_boxes', hb);
    out.push(field(T('Ticket boxes per destroyed H.I.T.A.C.'), hb.per_kill, v => { hb.per_kill = v; saveHb(); }, { min: 0, max: 50 }, S0.hitac_boxes.per_kill),
      field(T('Highest multiplier'), hb.multiplier_max, v => { hb.multiplier_max = Math.max(1, v); saveHb(); }, { min: 1, max: 100000 }, S0.hitac_boxes.multiplier_max),
      h('p', { class: 'small muted', style: { margin: 0 } }, T('Each box holds one ticket of a random colour x the kill multiplier (+1 per kill).')),
      field(T('Uridium for a ship already owned'), R.owned_ship_uridium, v => { R.owned_ship_uridium = v; wePatch('dd_events.json', '/owned_ship_uridium', v); },
        { min: 0, max: WE_BIG, step: 1000, width: 110 }, S0.owned_ship_uridium));
  } else {
    const sc = R.spaceball_coins;
    const saveSc = () => wePatch('dd_events.json', '/spaceball_coins', sc);
    out.push(field(T('Boxes'), sc.boxes, v => { sc.boxes = v; saveSc(); }, { min: 0, max: 1000 }, S0.spaceball_coins.boxes),
      field(T('Coins per box: from'), sc.per_box[0], v => { sc.per_box[0] = v; if (sc.per_box[1] < v) sc.per_box[1] = v; saveSc(); }, { min: 0, max: 1e6 }, S0.spaceball_coins.per_box[0]),
      field(T('to'), sc.per_box[1], v => { sc.per_box[1] = Math.max(sc.per_box[0], v); saveSc(); }, { min: 0, max: 1e6 }, S0.spaceball_coins.per_box[1]));
    // what each goal box holds besides the coins (Dark Dominion's goal: uridium, credits, UCB-100, RB-214 at 50%), its lifetime, its distance
    const sb = R.spaceball_box, S1 = S0.spaceball_box || {};
    if (sb) {
      const saveSb = () => wePatch('dd_events.json', '/spaceball_box', { life_sec: sb.life_sec, radius: sb.radius, contents: sb.contents });
      out.push(field(T('Box lifetime, s'), sb.life_sec, v => { sb.life_sec = Math.max(10, v); saveSb(); }, { min: 10, max: 3600 }, S1.life_sec),
        field(T('Distance from the goal: from'), sb.radius[0], v => { sb.radius[0] = v; if (sb.radius[1] < v) sb.radius[1] = v; saveSb(); }, { min: 0, max: 3000 },
          (S1.radius || [])[0]),
        field(T('to'), sb.radius[1], v => { sb.radius[1] = Math.max(sb.radius[0], v); saveSb(); }, { min: 0, max: 5000 }, (S1.radius || [])[1]),
        h('div', { class: 'we-subtitle' }, T('Each box also holds')),
        h('div', { class: 'stack', style: { gap: '6px' } }, sb.contents.map((x, i) => h('div', {
          class: 'we-box-row' + (JSON.stringify((S1.contents || [])[i]) !== JSON.stringify(x) ? ' changed' : '') }, gameIcon(x.loot, 32, null, 'gift'),
          h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name' }, itemName(x.loot)),
            h('div', { class: 'we-box-controls' },
              h('span', { class: 'small muted' }, T('Chance')), h('input', { class: 'input num we-weight', type: 'number', min: 0, max: 100, step: 'any', value: x.chance,
                onchange: e => { x.chance = Math.max(0, Math.min(100, +e.target.value || 0)); saveSb(); } }), h('span', { class: 'we-percent' }, '%'),
              h('span', { class: 'small muted' }, T('from')), weNumber(x.min, v => { x.min = Math.max(1, v); if (x.max < x.min) x.max = x.min; saveSb(); }, { min: 1, max: WE_BIG, width: 110 }),
              h('span', { class: 'small muted' }, T('to')), weNumber(x.max, v => { x.max = Math.max(x.min, v); saveSb(); }, { min: 1, max: WE_BIG, width: 110 }))),
          btn('', async () => { sb.contents.splice(i, 1); await saveSb(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove reward') }))),
          h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
            const l = await pickItem(T('Add reward'), items); if (!l) return;
            sb.contents.push({ loot: l, min: 1, max: 1, chance: 100 }); await saveSb(); weRenderSection(); } }, icon('plus'), T('Add reward'))));
    }
  }
  out.push(h('p', { class: 'small muted', style: { margin: 0 } }, T('Changes apply when the game server starts.')));
  if (d.rules_changed) out.push(btn(T('Reset to standard'), async () => {
    for (const route of hitac ? ['/hitac_boxes', '/owned_ship_uridium'] : ['/spaceball_coins', '/spaceball_box']) await weRevert('dd_events.json', route);
    weRenderSection(); }, 'sm ghost', 'undo'));
  return h('div', { class: 'stack', style: { gap: '12px' } }, out);
}

// Spaceball (spaceball.py, extra_events.json "spaceball"; user request 2026-11-24: "редактирование спейсбола по типу бонуса для корп после
// победы и количество ящиков после забивания голов"): the bonuses the day's winning company gets and for how long, the prize boxes a goal
// drops (one box per row) and Dark Dominion's goal boxes (worlds.spaceball / _clean_spaceball)
const SB_BONUS_NAMES = { ep: N('Experience from aliens'), honor: N('Honor from aliens'), credits: N('Credits from aliens'), ore_price: N('Ore selling price'),
  bonus_box: N('Bonus box contents'), speed: N('Ship speed'), laser: N('Laser damage'), rocket: N('Rocket damage'), hp: N('Hit points'), shield: N('Shield'),
  repair: N('Repair speed'), cargo: N('Resources from aliens') };

function weSpaceball(r, f, entries, detail, render) {
  const s = r.spaceball, d = r.dd;
  if (f.selected !== 'bonus' && f.selected !== 'boxes') f.selected = 'bonus';
  const entry = (k, pic, name, sub, changed) => h('button', { type: 'button', class: 'de-npc' + (f.selected === k ? ' on' : '') + (changed ? ' changed' : ''),
    onclick: () => { f.selected = k; render(); } }, pic, h('div', { class: 'we-npc-name' }, h('b', null, name), h('div', { class: 'small muted' }, sub)));
  const nb = Object.keys(s.company_bonus || {}).length, boxes = (s.prizes || []).length + (d.rules.spaceball_coins.boxes || 0);
  fill(entries,
    entry('bonus', art('source_experience', 'we-gate-icon'), T('Company bonus'), T('{0} bonuses for {1} h', nb, s.bonus_hours),
      s.changed.company_bonus || s.changed.bonus_hours),
    entry('boxes', h('img', { src: DD_IMG(d.coin_img), class: 'we-dd-ticket', alt: '' }), T('Boxes after a goal'), T('{0} boxes per goal', fmtN(boxes)),
      s.changed.prizes || s.changed.box_life_sec || JSON.stringify(d.rules.spaceball_coins) !== JSON.stringify(d.rules_standard.spaceball_coins)));
  fill(detail, f.selected === 'bonus' ? sbBonus(s) : sbBoxes(s, d, r.items));
}

function sbBonus(s) {
  const b = s.company_bonus || (s.company_bonus = {}), S0 = s.standard.company_bonus || {};
  const save = () => wePatch('extra_events.json', '/spaceball/company_bonus', b);
  const free = s.bonus_types.filter(k => !(k in b));
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, art('source_experience', 'we-gate-icon large'), h('div', null, h('div', { class: 'de-h3' }, T('Company bonus')),
      h('div', { class: 'small muted' }, T('The company with the most goals of a day gets these bonuses afterwards (a tie: nobody).')))),
    Object.keys(b).map(k => h('div', { class: 'we-field-row' + (S0[k] !== b[k] ? ' changed' : '') }, h('label', null, T(SB_BONUS_NAMES[k] || k)),
      weNumber(+(b[k] * 100).toFixed(2), v => { b[k] = +(v / 100).toFixed(4); save(); }, { min: -90, max: 1000, step: 1, decimals: 2, width: 80 }),
      h('span', { class: 'small muted' }, '%'),
      btn('', async () => { delete b[k]; await save(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove') }))),
    !Object.keys(b).length ? h('div', { class: 'small muted' }, T('No bonus: winning gives nothing.')) : null,
    free.length ? h('select', { class: 'input we-rx-add', onchange: async e => { const k = e.target.value; if (!k) return; b[k] = 0.05; await save(); weRenderSection(); } },
      h('option', { value: '' }, T('Add a bonus…')), free.map(k => h('option', { value: k }, T(SB_BONUS_NAMES[k] || k)))) : null,
    h('div', { class: 'we-field-row' + (s.bonus_hours !== s.standard.bonus_hours ? ' changed' : '') }, h('label', null, T('Bonus lasts, hours')),
      weNumber(s.bonus_hours, v => { s.bonus_hours = v; wePatch('extra_events.json', '/spaceball/bonus_hours', v); }, { min: 1, max: 720, width: 70 })),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Changes apply when the game server starts.')),
    s.changed.company_bonus || s.changed.bonus_hours ? btn(T('Reset to standard'), async () => {
      for (const route of ['/spaceball/company_bonus', '/spaceball/bonus_hours']) await weRevert('extra_events.json', route);
      weRenderSection(); }, 'sm ghost', 'undo') : null);
}

function sbBoxes(s, d, items) {
  const P = s.prizes || (s.prizes = []), S0 = s.standard.prizes || [], sc = d.rules.spaceball_coins;
  const save = () => wePatch('extra_events.json', '/spaceball/prizes', P);
  const total = h('b', null, fmtN(P.length + sc.boxes));
  return h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, h('img', { src: DD_IMG(d.coin_img), class: 'we-dd-ticket large', alt: '' }), h('div', null,
      h('div', { class: 'de-h3' }, T('Boxes after a goal')),
      h('div', { class: 'small muted' }, T('A goal drops the prize boxes (one per row) at the scoring company\'s portal and the goal boxes around it.')))),
    h('div', { class: 'we-field-row' }, h('label', null, T('Boxes per goal')), total),
    h('div', { class: 'we-subtitle' }, T('Prize boxes')),
    h('div', { class: 'we-rewards' }, P.map((x, i) => h('div', { class: 'we-reward-chip' + (JSON.stringify(S0[i]) !== JSON.stringify(x) ? ' changed' : '') },
      gameIcon(x[0], 32, null, 'gift'), h('div', { class: 'we-reward-chip-name' }, h('div', { class: 'small ellipsis' }, itemName(x[0])),
        weNumber(x[1], v => { x[1] = Math.max(1, v); save(); }, { min: 1, max: WE_BIG, step: 10, width: 110 })),
      btn('', async () => { P.splice(i, 1); await save(); weRenderSection(); }, 'sm ghost icon', 'x', { title: T('Remove') }))),
      h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
        const l = await pickItem(T('Add reward'), items); if (!l) return; P.push([l, 1]); await save(); weRenderSection(); } }, icon('plus'), T('Add a prize box'))),
    h('div', { class: 'we-field-row' + (s.box_life_sec !== s.standard.box_life_sec ? ' changed' : '') }, h('label', null, T('Prize boxes stay, s')),
      weNumber(s.box_life_sec, v => { s.box_life_sec = v; wePatch('extra_events.json', '/spaceball/box_life_sec', v); }, { min: 10, max: 3600, step: 10, width: 80 })),
    h('div', { class: 'we-subtitle' }, T('Goal boxes')),
    h('div', { class: 'we-field-row' + (sc.boxes !== d.rules_standard.spaceball_coins.boxes ? ' changed' : '') }, h('label', null, T('Boxes')),
      weNumber(sc.boxes, v => { sc.boxes = v; total.textContent = fmtN(P.length + v); wePatch('dd_events.json', '/spaceball_coins', sc); }, { min: 0, max: 1000, width: 80 })),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Their coins, contents and lifetime: the Spaceball Fanshop tab, Drop rules.')),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Changes apply when the game server starts.')),
    s.changed.prizes || s.changed.box_life_sec ? btn(T('Reset to standard'), async () => {
      for (const route of ['/spaceball/prizes', '/spaceball/box_life_sec']) await weRevert('extra_events.json', route);
      weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// ================================================================== UPGRADES
// Item upgrades up to level 30 (user request 2026-11-27: "30 уровней и прокачка в уридиуме и кредитами ... в редакторе что бы смог изменить
// цену и добавить материалы"): data/upgrade_levels.json (worlds.upgrades / _clean_upgrades; the server's upgrades.table_rows; the plugin's
// LegacyUpgrade.cs gives the client's Assembly these steps and the maximum). Level n costs n x the price of level 1 (and n x each material)
// and takes n x its time. The client's upgrades are per class: a class's items share its prices.
const UPG_SAVE = (route, value) => wePatch('upgrade_levels.json', route, value);
const UPG_CURRENCY = { credits: ['currency_credits', N('Credits')], uridium: ['currency_uridium', N('Uridium')] };

async function weUpgrades(area, b) {
  const r = await act(() => api('/api/world/section?section=upgrades&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'upgrades') return;
  const f = DE.sec.upg || (DE.sec.upg = { open: null });
  const list = h('div', { class: 'stack', style: { gap: '10px' } });
  const render = () => fill(list, r.classes.map(c => upgCard(r, c, f, render)));
  fill(area, h('div', { class: 'card' }, weTitle(b),
    h('p', { class: 'small muted', style: { margin: '0 0 10px' } }, T('Level n costs n × the price of level 1 (and n × each material) and takes n × its time. The items of a class share its prices: the game\'s Assembly upgrades are per class.')),
    rxField(T('Highest level'), r.max_level, v => { r.max_level = v; UPG_SAVE('/max_level', v); render(); }, { min: 2, max: 60, width: 70 }, r.max_standard),
    list,
    h('p', { class: 'small muted', style: { margin: '14px 0 0' } }, T('Changes apply when the game server starts and the game is started from the panel.'))));
  render();
}

function upgCard(r, c, f, render) {
  const route = jp('classes', c.key), S0 = c.standard, open = f.open === c.key;
  const steps = Math.max(1, r.max_level - 1), sum = steps * (steps + 1) / 2;
  // user request 2026-11-27: no 2,147,483,647 cap per step (the client's recipe keeps at most that, the plugin's cells show the real
  // amount and the server charges it: upgrades.table_rows)
  const total = per => per * sum;
  const cur = () => UPG_CURRENCY[c.currency] || UPG_CURRENCY.uridium;
  const headLine = h('div', { class: 'small muted' }), sumLine = h('div', { class: 'small muted' });
  const totals = () => {
    headLine.textContent = T('Level 1: {0} {1} · total to level {2}: {3} {1}', fmtN(c.price), T(cur()[1]), r.max_level, fmtN(total(c.price)));
    sumLine.textContent = T('To level {0}: {1} {2}, {3} of upgrading (before the panel\'s waiting time multiplier).', r.max_level, fmtN(total(c.price)),
      [T(cur()[1])].concat(c.materials.map(m => fmtN(total(m[1])) + ' ' + itemName(m[0]))).join(' + '), fmtDur(c.time_sec * sum));
  };
  const save = () => { c.changed = true; totals(); UPG_SAVE(route, { currency: c.currency, price: c.price, time_sec: c.time_sec, materials: c.materials }); };
  const names = c.items.slice(0, 3).map(itemName).join(', ') + (c.items.length > 3 ? ' ' + T('+{0} more', c.items.length - 3) : '');
  totals();
  const head = h('button', { type: 'button', class: 'we-upg-head', onclick: () => { f.open = open ? null : c.key; render(); } },
    h('div', { class: 'we-upg-icons' }, c.items.slice(0, 4).map(l => gameIcon(l, 30, null, 'box'))),
    h('div', { class: 'grow', style: { minWidth: 0 } }, h('div', { class: 'ellipsis' }, h('b', null, names)), headLine),
    icon(open ? 'minus' : 'plus'));
  if (!open) return h('div', { class: 'we-rx-card we-upg' + (c.changed ? ' changed' : '') }, head);
  const mats = h('div', { class: 'stack', style: { gap: '6px' } });
  const drawMats = () => fill(mats, c.materials.map((m, i) => h('div', { class: 'we-rx-price' }, gameIcon(m[0], 26, null, 'box'),
      h('span', { class: 'we-rx-price-name' }, itemName(m[0]) + ' · ' + T('per level ×n')),
      weNumber(m[1], v => { m[1] = Math.max(1, v); save(); }, { min: 1, max: WE_UPG_MAX, step: 1, width: 130 }),
      btn('', () => { c.materials.splice(i, 1); save(); drawMats(); }, 'sm ghost icon', 'x', { title: T('Remove') }))),
    !c.materials.length ? h('div', { class: 'small muted' }, T('No materials: only the price.')) : null,
    c.materials.length < 10 ? btn(T('Add a material'), async () => {
      if (!DE.items) { const it = await act(() => api('/api/world/items')); if (!it) return; DE.items = it.items; }
      const l = await pickItem(T('Add a material'), DE.items.filter(i => i.startsWith('resource_') && !c.materials.some(m => m[0] === i)));
      if (!l || !l.startsWith('resource_') || c.materials.some(m => m[0] === l)) return;
      c.materials.push([l, 1]); save(); render(); }, 'sm ghost', 'plus') : null);
  drawMats();
  return h('div', { class: 'we-rx-card we-upg open' + (c.changed ? ' changed' : '') }, head,
    h('div', { class: 'we-upg-items small muted' }, c.items.map(itemName).join(', ')),
    h('div', { class: 'we-field-row' + (S0.currency !== c.currency ? ' changed' : '') }, h('label', null, T('Paid in')),
      h('select', { class: 'input', onchange: e => { c.currency = e.target.value; save(); render(); } },
        Object.entries(UPG_CURRENCY).map(([k, v]) => h('option', { value: k, selected: k === c.currency }, T(v[1]))))),
    rxField(T('Price of level 1'), c.price, v => { c.price = v; save(); render(); }, { min: 0, max: WE_UPG_MAX, step: 100, width: 150 }, S0.price),
    rxField(T('Time of level 1, s'), c.time_sec, v => { c.time_sec = v; save(); render(); }, { min: 0, max: 1e7, step: 10, width: 100 }, S0.time_sec),
    h('div', { class: 'we-subtitle' }, T('Materials per level')),
    mats,
    sumLine,
    c.changed ? btn(T('Reset to standard'), async () => { await weRevert('upgrade_levels.json', route); weRenderSection(); }, 'sm ghost', 'undo') : null);
}

// ================================================================== REACTORS
// Dark Dominion's reactors (server reactors.py / reactor_world.py, data/reactors.json; user request 2026-11-24: "редактирование вкладки
// Реакторы ... цен и добычу и вместимость и уровень доступа, короче чтоб смог редактировать все"): the reactors' prices and pilot level,
// the level table (mining, capacity, strength, repair and upgrade), the cargo generators, the research lines and the rules
// (worlds.reactors / _clean_reactors). The game reads them when its server starts.
const RX_IMG = n => 'images/reactors/' + n;
const RX_TABS = [['types', N('Reactors')], ['levels', N('Levels')], ['gems', N('Cargo generators')], ['research', N('Research')], ['rules', N('Rules')]];
const RX_LEVEL_COLS = [['hitpoints', N('Hit points')], ['shield', N('Shield')], ['damage', N('Damage')], ['rate', N('Mining per minute')],
  ['cargo', N('Capacity')], ['repair', N('Repair, uridium')], ['upgrade', N('Upgrade to the next, uridium')],
  ['overall_xeno', N('Research needed: XENO')], ['overall_other', N('Research needed: SEP, OSM')]];
const RX_RULE_ROUTES = ['/slots', '/allowed_maps', '/place', '/collect_cooldown_sec', '/npc', '/bots', '/log_max'];
const rxSave = (route, value) => wePatch('reactors.json', route, value);
const rxReset = routes => btn(T('Reset to standard'), async () => { for (const r of [].concat(routes)) await weRevert('reactors.json', r); weRenderSection(); },
  'sm ghost', 'undo');
const rxField = (label, v, cb, opts, std) => h('div', { class: 'we-field-row' + (std != null && JSON.stringify(std) !== JSON.stringify(v) ? ' changed' : '') },
  h('label', null, label), weNumber(v, cb, opts), std != null && JSON.stringify(std) !== JSON.stringify(v) ? h('span', { class: 'small muted' }, T('Standard: {0}', fmtN(std))) : null);

async function weReactors(area, b) {
  const r = await act(() => api('/api/world/section?section=reactors&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'reactors') return;
  const f = DE.sec.rx || (DE.sec.rx = { tab: 'types', line: r.research[0]?.key });
  const seg = h('div', { class: 'seg' }), body = h('div', { class: 'stack', style: { gap: '14px', marginTop: '14px' } });
  const render = () => {
    fill(seg, RX_TABS.map(([k, name]) => h('button', { class: f.tab === k ? 'on info' : '', onclick: () => { f.tab = k; render(); } }, T(name))));
    fill(body, ({ types: rxTypes, levels: rxLevels, gems: rxGems, research: rxResearch, rules: rxRules })[f.tab](r, f, render));
  };
  fill(area, h('div', { class: 'card' }, weTitle(b), seg, body,
    h('p', { class: 'small muted', style: { margin: '14px 0 0' } }, T('Changes apply when the game server starts.'))));
  render();
}

// a price {lootId: count} (ores and currencies, worlds.RX_COSTS): a row per resource; a resource is added from the list
function rxPrice(cost, costs, save) {
  const box = h('div', { class: 'stack', style: { gap: '6px' } });
  const draw = () => {
    const free = costs.filter(l => !(l in cost));
    fill(box, Object.entries(cost).map(([l, n]) => h('div', { class: 'we-rx-price' }, gameIcon(l, 26, null, 'box'), h('span', { class: 'we-rx-price-name' }, itemName(l)),
      weNumber(n, v => { cost[l] = v; save(); }, { min: 0, max: 1e12, step: 1000, width: 130 }),
      btn('', () => { delete cost[l]; save(); draw(); }, 'sm ghost icon', 'x', { title: T('Remove') }))),
      !Object.keys(cost).length ? h('div', { class: 'small muted' }, T('Free')) : null,
      free.length ? h('select', { class: 'input we-rx-add', onchange: e => { const l = e.target.value; if (!l) return; cost[l] = 1000; save(); draw(); } },
        h('option', { value: '' }, T('Add a resource…')), free.map(l => h('option', { value: l }, itemName(l)))) : null);
  };
  draw();
  return box;
}

function rxTypes(r) {
  return h('div', { class: 'we-rx-cards' }, r.types.map(t => {
    const route = jp('types', t.key), S0 = t.standard;
    const save = () => { t.changed = true; return rxSave(route, { pilot_level: t.pilot_level, order: t.order, buy: t.buy }); };
    return h('div', { class: 'we-rx-card' + (t.changed ? ' changed' : '') },
      h('div', { class: 'we-detail-head' }, gameIcon(t.loot, 44, null, 'box'), h('div', null, h('div', { class: 'de-h3' }, t.name),
        h('div', { class: 'small muted' }, T('Mines {0}', t.resource[I18N.lang] || t.resource.en || itemName(t.loot))))),
      rxField(T('Pilot level required'), t.pilot_level, v => { t.pilot_level = v; save(); }, { min: 1, max: 100, width: 64 }, S0.pilot_level),
      h('div', { class: 'we-subtitle' }, T('Order (delivered later)')),
      rxPrice(t.order.cost, r.costs, save),
      rxField(T('Delivery, hours'), t.order.hours, v => { t.order.hours = v; save(); }, { min: 0, max: 10000, step: 1, decimals: 2, width: 80 }, S0.order.hours),
      h('div', { class: 'we-subtitle' }, T('Buy at once')),
      rxPrice(t.buy, r.costs, save),
      t.changed ? rxReset(route) : null);
  }));
}

function rxLevels(r) {
  const L = r.levels, S0 = r.levels_standard;
  const save = () => rxSave('/levels', L);
  let col = 'rate', factor = 2;
  const cell = (row, k, i) => {
    const differs = () => !!S0[i] && S0[i][k] !== row[k];
    const inp = h('input', { class: 'input num we-rx-num' + (differs() ? ' changed' : ''), type: 'number', min: 0, value: row[k] });
    inp.addEventListener('change', () => { row[k] = Math.max(k === 'hitpoints' ? 1 : 0, Math.round(+inp.value || 0)); inp.value = row[k];
      inp.classList.toggle('changed', differs()); save(); });
    return h('td', null, inp);
  };
  return [h('p', { class: 'small muted', style: { margin: 0 } }, T('One table for XENO, SEP and OSM. Mining is per minute; capacity is the cargo before the generators; "research needed" is the Reactor Overall level a reactor needs to reach this level.')),
    h('div', { class: 'row wrap', style: { gap: '8px', alignItems: 'center' } }, h('span', { class: 'small muted' }, T('Multiply a column')),
      h('select', { class: 'input we-rx-add', onchange: e => { col = e.target.value; } }, RX_LEVEL_COLS.map(([k, n]) => h('option', { value: k, selected: k === col }, T(n)))),
      h('span', { class: 'small muted' }, '×'),
      h('input', { class: 'input num', type: 'number', step: 'any', min: 0, value: factor, style: { width: '80px' }, onchange: e => { factor = Math.max(0, +e.target.value || 0); } }),
      btn(T('Apply'), async () => { L.forEach(x => { x[col] = Math.max(col === 'hitpoints' ? 1 : 0, Math.round(x[col] * factor)); }); await save(); weRenderSection(); }, 'sm', 'zap')),
    h('div', { class: 'table-wrap we-rx-wrap' }, h('table', { class: 'table we-rx-table' },
      h('thead', null, h('tr', null, h('th', null, T('Level')), RX_LEVEL_COLS.map(([, n]) => h('th', null, T(n))))),
      h('tbody', null, L.map((row, i) => h('tr', null, h('td', null, h('b', null, row.level)), RX_LEVEL_COLS.map(([k]) => cell(row, k, i))))))),
    r.levels_changed ? rxReset('/levels') : null];
}

function rxGems(r) {
  return h('div', { class: 'we-rx-cards' }, r.gems.map(g => {
    const route = jp('gems', g.key), S0 = g.standard;
    const save = () => { g.changed = true; return rxSave(route, { capacity: g.capacity, pilot_level: g.pilot_level, sell: g.sell, order: g.order, buy: g.buy }); };
    return h('div', { class: 'we-rx-card' + (g.changed ? ' changed' : '') },
      h('div', { class: 'we-detail-head' }, h('img', { src: RX_IMG(g.icon), class: 'we-rx-icon', alt: '' }), h('div', null, h('div', { class: 'de-h3' }, g.name),
        h('div', { class: 'small muted' }, T('Cargo generator: more capacity in a reactor slot')))),
      rxField(T('Capacity'), g.capacity, v => { g.capacity = v; save(); }, { min: 0, max: WE_BIG, step: 10000, width: 140 }, S0.capacity),
      rxField(T('Pilot level required'), g.pilot_level, v => { g.pilot_level = v; save(); }, { min: 1, max: 100, width: 64 }, S0.pilot_level),
      rxField(T('Sells for, credits'), g.sell, v => { g.sell = v; save(); }, { min: 0, max: WE_BIG, step: 100000, width: 150 }, S0.sell),
      h('div', { class: 'we-subtitle' }, T('Order (delivered later)')),
      rxPrice(g.order.cost, r.costs, save),
      rxField(T('Delivery, hours'), g.order.hours, v => { g.order.hours = v; save(); }, { min: 0, max: 10000, step: 1, decimals: 2, width: 80 }, S0.order.hours),
      h('div', { class: 'we-subtitle' }, T('Buy at once')),
      rxPrice(g.buy, r.costs, save),
      g.changed ? rxReset(route) : null);
  }));
}

function rxResearch(r, f, render) {
  const line = r.research.find(x => x.key === f.line) || r.research[0];
  f.line = line.key;
  const name = x => x.name[I18N.lang] || x.name.en || x.key;
  const list = h('div', { class: 'we-npc-list' }, r.research.map(x => h('button', { type: 'button',
    class: 'de-npc' + (x.key === line.key ? ' on' : '') + (x.changed ? ' changed' : ''), onclick: () => { f.line = x.key; render(); } },
    h('img', { src: RX_IMG(x.icon), class: 'we-gate-icon', alt: '' }), h('div', { class: 'we-npc-name' }, h('b', null, name(x)), h('div', { class: 'small muted' }, T('{0} levels', x.max))))));
  const route = jp('research', line.key), S0 = line.standard;
  const save = () => { line.changed = true; return rxSave(route, { levels: line.levels }); };
  const res = [...new Set(line.levels.flatMap(x => Object.keys(x.cost)))];
  const input = (row, i, get, set, std, opts = {}) => {
    const differs = () => S0[i] != null && JSON.stringify(std(S0[i])) !== JSON.stringify(get(row));
    const inp = h('input', { class: 'input num we-rx-num' + (differs() ? ' changed' : ''), type: 'number', min: opts.min ?? 0, step: opts.step ?? 1, value: get(row) });
    inp.addEventListener('change', () => { set(row, Math.max(opts.min ?? 0, opts.decimals ? +(+inp.value || 0).toFixed(opts.decimals) : Math.round(+inp.value || 0)));
      inp.value = get(row); inp.classList.toggle('changed', differs()); save(); });
    return h('td', null, inp);
  };
  let what = 'cost', factor = 2;
  const bulk = h('div', { class: 'row wrap', style: { gap: '8px', alignItems: 'center' } }, h('span', { class: 'small muted' }, T('Multiply')),
    h('select', { class: 'input we-rx-add', onchange: e => { what = e.target.value; } }, [['cost', N('All costs')], ['seconds', N('All times')], ['bonus', N('All bonuses')]]
      .map(([k, n]) => h('option', { value: k }, T(n)))),
    h('span', { class: 'small muted' }, '×'),
    h('input', { class: 'input num', type: 'number', step: 'any', min: 0, value: factor, style: { width: '80px' }, onchange: e => { factor = Math.max(0, +e.target.value || 0); } }),
    btn(T('Apply'), async () => {
      line.levels.forEach(x => {
        if (what === 'cost') Object.keys(x.cost).forEach(l => { x.cost[l] = Math.round(x.cost[l] * factor); });
        else if (what === 'seconds') x.seconds = Math.round(x.seconds * factor);
        else x.bonus = +(x.bonus * factor).toFixed(4);
      });
      await save(); weRenderSection(); }, 'sm', 'zap'));
  const table = h('div', { class: 'table-wrap we-rx-wrap' }, h('table', { class: 'table we-rx-table' },
    h('thead', null, h('tr', null, h('th', null, T('Level')), h('th', null, T('Pilot level')), h('th', null, T('Time, s')),
      res.map(l => h('th', null, itemName(l))), h('th', null, T('Bonus, %')))),
    h('tbody', null, line.levels.map((row, i) => h('tr', null, h('td', null, h('b', null, row.level)),
      input(row, i, x => x.pilot_level, (x, v) => { x.pilot_level = Math.max(1, v); }, x => x.pilot_level, { min: 1 }),
      input(row, i, x => x.seconds, (x, v) => { x.seconds = v; }, x => x.seconds),
      res.map(l => input(row, i, x => x.cost[l] || 0, (x, v) => { if (v > 0) x.cost[l] = v; else delete x.cost[l]; }, x => x.cost[l] || 0, { step: 100 })),
      input(row, i, x => x.bonus, (x, v) => { x.bonus = v; }, x => x.bonus, { step: 0.05, decimals: 4 }))))));
  return [h('div', { class: 'we-two-col narrow-list' }, list, h('div', { class: 'we-detail' }, h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'we-detail-head' }, h('img', { src: RX_IMG(line.icon), class: 'we-rx-icon', alt: '' }), h('div', null, h('div', { class: 'de-h3' }, name(line)),
      h('div', { class: 'small muted' }, line.description[I18N.lang] || line.description.en || ''))),
    h('p', { class: 'small muted', style: { margin: 0 } }, T('Each level: the pilot level it needs, its research time, its cost and the bonus it adds (the bonuses of the levels reached add up).')),
    bulk, table, line.changed ? rxReset(route) : null)))];
}

function rxRules(r) {
  const R = r.rules, S0 = r.rules_standard;
  const sub = text => h('div', { class: 'we-subtitle' }, T(text));
  const bots = R.bots, B0 = S0.bots;
  const saveBots = () => rxSave('/bots', bots);
  const perMap = h('input', { class: 'input', value: bots.per_map.join(', '), style: { width: '200px' }, onchange: e => {
    const v = e.target.value.split(/[^0-9]+/).filter(x => x !== '').map(x => Math.min(10, +x)).slice(0, 20);
    if (!v.length) { e.target.value = bots.per_map.join(', '); return; }
    bots.per_map = v; e.target.value = v.join(', '); saveBots(); } });
  const mapBox = h('div', { class: 'we-rx-maps' }, r.maps.map(([id, nm]) => h('label', null, h('input', { type: 'checkbox', checked: R.allowed_maps.includes(id),
    onchange: e => { R.allowed_maps = e.target.checked ? [...new Set([...R.allowed_maps, id])] : R.allowed_maps.filter(x => x !== id); rxSave('/allowed_maps', R.allowed_maps); } }), nm)));
  const allMaps = on => { R.allowed_maps = on ? r.maps.map(x => x[0]) : []; mapBox.querySelectorAll('input').forEach(i => { i.checked = on; }); rxSave('/allowed_maps', R.allowed_maps); };
  return [h('div', { class: 'we-rx-rules' },
    h('div', { class: 'we-rx-card' }, sub(N('Reactor')),
      rxField(T('Generator slots per reactor'), R.slots, v => { R.slots = v; rxSave('/slots', v); }, { min: 1, max: 10, width: 60 }, S0.slots),
      rxField(T('Placing again after, s'), R.place.cooldown_sec, v => { R.place.cooldown_sec = v; rxSave('/place', R.place); }, { min: 0, max: 86400, step: 10, width: 90 }, S0.place.cooldown_sec),
      rxField(T('Placed this far from the ship'), R.place.offset, v => { R.place.offset = v; rxSave('/place', R.place); }, { min: 0, max: 5000, step: 50, width: 90 }, S0.place.offset),
      rxField(T('Collecting again after, s'), R.collect_cooldown_sec, v => { R.collect_cooldown_sec = v; rxSave('/collect_cooldown_sec', v); }, { min: 0, max: 3600, width: 80 }, S0.collect_cooldown_sec),
      rxField(T('Logbook lines'), R.log_max, v => { R.log_max = v; rxSave('/log_max', v); }, { min: 1, max: 500, width: 70 }, S0.log_max)),
    h('div', { class: 'we-rx-card' }, sub(N('Reactor\'s fire')),
      rxField(T('Range'), R.npc.range, v => { R.npc.range = v; rxSave('/npc', R.npc); }, { min: 0, max: 10000, step: 50, width: 90 }, S0.npc.range),
      rxField(T('A shot every, s'), R.npc.shot_interval_sec, v => { R.npc.shot_interval_sec = v; rxSave('/npc', R.npc); }, { min: 0.1, max: 60, step: 0.1, decimals: 2, width: 80 }, S0.npc.shot_interval_sec),
      rxField(T('Hit chance, %'), +(R.npc.hit * 100).toFixed(2), v => { R.npc.hit = +(v / 100).toFixed(4); rxSave('/npc', R.npc); }, { min: 0, max: 100, step: 1, decimals: 2, width: 80 }, +(S0.npc.hit * 100).toFixed(2))),
    h('div', { class: 'we-rx-card' }, sub(N('Bots\' reactors')),
      h('div', { class: 'small muted' }, T('Only bots that have reached a reactor\'s pilot level own one of that type.')),
      h('div', { class: 'we-field-row' + (JSON.stringify(bots.per_map) !== JSON.stringify(B0.per_map) ? ' changed' : '') }, h('label', null, T('Per map (one picked per map and day)')), perMap),
      rxField(T('Level from'), bots.levels[0], v => { bots.levels[0] = v; if (bots.levels[1] < v) bots.levels[1] = v; saveBots(); }, { min: 1, max: r.levels.length, width: 60 }, B0.levels[0]),
      rxField(T('to'), bots.levels[1], v => { bots.levels[1] = Math.max(bots.levels[0], v); saveBots(); }, { min: 1, max: r.levels.length, width: 60 }, B0.levels[1]),
      rxField(T('Filled from, %'), Math.round(bots.filled[0] * 100), v => { bots.filled[0] = v / 100; if (bots.filled[1] < bots.filled[0]) bots.filled[1] = bots.filled[0]; saveBots(); }, { min: 0, max: 100, width: 60 }, Math.round(B0.filled[0] * 100)),
      rxField(T('to'), Math.round(bots.filled[1] * 100), v => { bots.filled[1] = Math.max(bots.filled[0], v / 100); saveBots(); }, { min: 0, max: 100, width: 60 }, Math.round(B0.filled[1] * 100)),
      rxField(T('Back after destruction, min'), Math.round(bots.respawn_sec / 60), v => { bots.respawn_sec = v * 60; saveBots(); }, { min: 0, max: 10080, width: 70 }, Math.round(B0.respawn_sec / 60)),
      rxField(T('Attack on your reactors, % a second'), +(bots.attack_chance_per_sec * 100).toFixed(2), v => { bots.attack_chance_per_sec = +(v / 100).toFixed(4); saveBots(); }, { min: 0, max: 100, step: 0.5, decimals: 2, width: 70 }, +(B0.attack_chance_per_sec * 100).toFixed(2)),
      h('div', { class: 'small muted' }, T('Reward for destroying one, per reactor level')),
      [['ep', N('Experience')], ['honor', N('Honor')], ['credits', N('Credits')], ['uridium', N('Uridium')]].map(([k, n]) =>
        rxField(T(n), bots.reward_per_level[k] || 0, v => { bots.reward_per_level[k] = v; saveBots(); }, { min: 0, max: WE_BIG, step: 1000, width: 130 }, B0.reward_per_level[k] || 0)))),
    sub(N('Maps where reactors may stand')),
    h('div', { class: 'row', style: { gap: '8px' } }, btn(T('All'), () => allMaps(true), 'sm ghost'), btn(T('None'), () => allMaps(false), 'sm ghost')),
    mapBox,
    r.rules_changed ? rxReset(RX_RULE_ROUTES) : null];
}

// ================================================================== REWARDS AND ECONOMY
const RANK_FORMULA = [['ep', N('Per experience point')], ['honor', N('Per honor point')], ['level', N('Per level')], ['npc', N('Per alien point')],
  ['quest', N('Per completed quest')], ['player', N("Per defeated player's points")], ['ship', N('Per ship point')], ['day', N('Per day since the save was created')],
  ['friendly', N('Per player destroyed from your own company')], ['death_by_enemy', N('Per defeat by an enemy')], ['death_by_radiation', N('Per death in radiation')],
  ['phoenix', N('Per Phoenix destroyed')]];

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
    weNumber(n, v => { es[i + 1] = v; wePatch('ranks.json', jp('thresholds'), es); }, { min: 1, max: 1e12, step: 100, width: 110 }))));
  const back = (file, route, name) => btn(T('Reset to standard'), async () => { if (await weRevert(file, route)) weRenderSection(); }, 'sm ghost', 'undo', { title: name });
  // pilot points (skill tree): skills.json log_disk = the log disks each next point costs; its length is the most points there are
  const ld = (r.log_disk || []).slice(), ldStd = r.log_disk_default || [];      // an older panel process sends none: no card
  const saveLd = () => wePatch('skills.json', jp('log_disk'), ld);
  const setLdCount = n => {
    n = Math.max(1, Math.min(500, n));
    while (ld.length > n) ld.pop();
    while (ld.length < n) {                      // a new point: the price keeps growing like the last two (at most x1.5)
      const a = ld[ld.length - 1] || 30, b = ld[ld.length - 2] || a;
      ld.push(Math.max(a + 1, Math.round(a * Math.min(1.5, Math.max(1, a / b)))));
    }
    return saveLd().then(() => weRenderSection());
  };
  const ldLimit = f.all_ld ? ld.length : 50;
  const ldGrid = h('div', { class: 'we-level-grid' }, ld.slice(0, ldLimit).map((n, i) => h('label', { class: 'we-wave-value' + (n !== ldStd[i] ? ' changed' : '') },
    h('span', { class: 'we-lv' }, i + 1), weNumber(n, v => { ld[i] = Math.max(1, v); saveLd(); }, { min: 1, max: 1e7, step: 10, width: 92 }))));
  const ldPercent = h('div', { class: 'chips' }, [25, 50, 75, 150, 200].map(p => h('button', { type: 'button', class: 'chip link', onclick: () => {
    ld.forEach((n, i) => { ld[i] = Math.max(1, Math.round((ldStd[i] ?? n) * p / 100)); }); saveLd().then(() => weRenderSection()); } }, '%' + p)));
  const ldCard = !r.log_disk ? null : h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('zap'), T('Pilot points (skill tree)')),
      h('div', { class: 'row', style: { gap: '6px' } }, ldPercent, back('skills.json', jp('log_disk')))),
    h('p', { class: 'desc' }, T('Log disks needed for each next pilot point (point 1, 2, 3 ...). The number of rows is the most pilot points a pilot can get.')),
    h('div', { class: 'we-field-row' + (ld.length !== ldStd.length ? ' changed' : '') }, h('label', { style: { width: '240px' } }, T('Most pilot points')),
      weNumber(ld.length, v => setLdCount(v), { min: 1, max: 500, step: 1, width: 70 }),
      weStd(ldStd.length, ld.length, () => setLdCount(ldStd.length))),
    ldGrid,
    ld.length > 50 ? btn(f.all_ld ? T('Show less') : T('All points ({0})', ld.length), () => { f.all_ld = !f.all_ld; weRenderSection(); }, 'sm ghost', 'chevR') : null);
  fill(area, h('div', { class: 'stack' },
    h('div', { class: 'card' }, weTitle(b)),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('star'), T('Level thresholds')), h('div', { class: 'row', style: { gap: '6px' } }, percent, back('levels.json', jp('levels')))),
      h('p', { class: 'desc' }, T('Total experience (EP) required to reach each level. For faster progression, pick a percentage of the standard thresholds.')), levels,
      lv.length > limit || f.all ? btn(f.all ? T('Show less') : T('All levels ({0})', lv.length), () => { f.all = !f.all; weRenderSection(); }, 'sm ghost', 'chevR') : null),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('shield'), T('Rank point formula')), back('ranks.json', jp('formula'))),
      h('p', { class: 'desc' }, T('Rank points are summed with these coefficients; negative coefficients lower the points.')), formula),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('shield'), T('Rank thresholds')), back('ranks.json', jp('thresholds'))),
      h('p', { class: 'desc' }, T('Minimum rank points required for each rank (in single-player, the rank is awarded by these thresholds).')), thresholds),
    ldCard,
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T("The rewards of the daily login calendar are shown from the game's own file, so they can't be changed here (a changed reward would still look the old way in the calendar).")))));
}

// ================================================================== WEAPONS (laser ammo and rocket damage, rocket cooldown)
// items.json laser_ammo.<loot>.multiplier (pvp_multiplier, shield_multiplier), rockets.<loot>.damage (pvp_damage, cooldown_sec of the special
// rockets), npc.json combat.rocket_cooldown_ms (the shared cooldown of the ordinary rockets). One patch per value (worlds.py clean_up).
const WEAPON_PERCENT = [50, 75, 125, 150, 200, 300];
async function weWeapons(area, b) {
  const r = await act(() => api('/api/world/section?section=weapons&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'weapons') return;
  const f = DE.sec.weapons || (DE.sec.weapons = { all: false });
  const route = (group, loot, k) => jp(group, loot, k);
  const put = (group, row, k, v) => { row[k] = v; return wePatch('items.json', route(group, row.loot, k), v); };
  const changed = (row, keys) => keys.some(k => k in row && row[k] !== row[k + '_default']);
  const fmtX = x => 'x' + String(x);
  const fmtSec = x => String(x) + ' ' + T('s');
  // one value: the number field, the standard hint (click = back to standard)
  const value = (group, row, k, opt, fmt) => h('div', { class: 'row', style: { gap: '6px' } },
    weNumber(row[k], v => put(group, row, k, v), opt),
    weStd(row[k + '_default'], row[k], () => put(group, row, k, row[k + '_default']).then(() => weRenderSection()), fmt));
  // all rows of a group times a percentage of their standard (a click on 100% is the reset)
  const scaleAll = (group, rows, keys, p, round) => {
    const jobs = [];
    rows.forEach(row => keys.forEach(k => { if (k in row) jobs.push(put(group, row, k, round(row[k + '_default'] * p / 100))); }));
    Promise.all(jobs).then(() => weRenderSection());
  };
  const percent = (group, rows, keys, round) => h('div', { class: 'chips' },
    WEAPON_PERCENT.concat([100]).map(p => h('button', { type: 'button', class: 'chip link', title: p === 100 ? T('Reset to standard') : null,
      onclick: () => scaleAll(group, rows, keys, p, round) }, p === 100 ? T('Standard') : '%' + p)));
  const item = loot => h('div', { class: 'row', style: { gap: '8px', width: '210px', flex: 'none' } }, gameIcon(loot, 28),
    h('span', { class: 'ellipsis', title: itemName(loot) }, itemName(loot)));
  const label = t => h('span', { class: 'muted small', style: { width: '74px', textAlign: 'right' } }, t);

  // laser ammunition: the main ones first; the Space Cup and event ammo behind "all"
  const main = r.laser.filter(x => !/spacecup/.test(x.loot));
  const laserRows = (f.all ? r.laser : main).map(x => h('div', { class: 'we-field-row' + (changed(x, ['multiplier', 'pvp_multiplier', 'shield_multiplier', 'interval_sec', 'npc_hp_leech']) ? ' changed' : '') },
    item(x.loot),
    label(T('Damage')), value('laser_ammo', x, 'multiplier', { min: 0, max: 100, step: 0.5, width: 70, decimals: 2 }, fmtX),
    'pvp_multiplier' in x ? [label(T('vs players')), value('laser_ammo', x, 'pvp_multiplier', { min: 0, max: 100, step: 0.5, width: 70, decimals: 2 }, fmtX)] : null,
    'shield_multiplier' in x ? [label(T('Shield')), value('laser_ammo', x, 'shield_multiplier', { min: 0, max: 100, step: 0.5, width: 70, decimals: 2 }, fmtX)] : null,
    // own cooldown (RSB-75, RCB-140): the ammo fires at most once in this time, whatever the laser fire interval
    'interval_sec' in x ? [label(T('Cooldown')), value('laser_ammo', x, 'interval_sec', { min: 0.1, max: 600, step: 0.5, width: 70, decimals: 1 }, fmtSec)] : null,
    // CBO-100: a share of the damage dealt to aliens heals the hull (0.33 = a third of the damage)
    'npc_hp_leech' in x ? [h('span', { class: 'muted small', title: T('Share of the damage dealt to aliens that heals the hull (0.33 = a third); not against players.') }, T('HP from damage (aliens)')),
      value('laser_ammo', x, 'npc_hp_leech', { min: 0, max: 1, step: 0.05, width: 60, decimals: 2 }, v => String(v))] : null));
  const laserRound = v => Math.round(v * 100) / 100;
  // laser fire interval (npc.json combat.laser_interval_sec): time between two salvos of all lasers (player, P.E.T., bots)
  const li = { v: r.laser_interval_sec };
  const saveLi = v => { li.v = v; return wePatch('npc.json', jp('combat', 'laser_interval_sec'), v); };
  const laserRate = h('div', { class: 'we-field-row' + (r.laser_interval_sec !== r.laser_interval_sec_default ? ' changed' : '') },
    h('label', { style: { width: '240px' } }, T('Time between two laser salvos')),
    weNumber(li.v, saveLi, { min: 0.1, max: 60, step: 0.1, width: 70, decimals: 2 }),
    h('span', { class: 'muted small' }, T('s')),
    weStd(r.laser_interval_sec_default, li.v, () => saveLi(r.laser_interval_sec_default).then(() => weRenderSection()), fmtSec),
    h('div', { class: 'chips' }, [0.3, 0.5, 0.8, 1.5, 2].map(s => h('button', { type: 'button', class: 'chip link', onclick: () => saveLi(s).then(() => weRenderSection()) }, fmtSec(s)))));

  // rockets: the ordinary ones (shared cooldown) and the special ones (their own cooldown)
  const rocketRow = x => h('div', { class: 'we-field-row' + (changed(x, ['damage', 'pvp_damage', 'cooldown_sec']) ? ' changed' : '') },
    item(x.loot),
    label(T('Damage')), value('rockets', x, 'damage', { min: 0, max: 1e7, step: 100, width: 92 }),
    'pvp_damage' in x ? [label(T('vs players')), value('rockets', x, 'pvp_damage', { min: 0, max: 1e7, step: 100, width: 92 })] : null,
    'cooldown_sec' in x ? [label(T('Cooldown')), value('rockets', x, 'cooldown_sec', { min: 0, max: 3600, step: 1, width: 70, decimals: 1 }, fmtSec)] : null);
  const ordinary = r.rockets.filter(x => !x.special), special = r.rockets.filter(x => x.special);
  const cd = { v: r.rocket_cooldown_ms / 1000 };
  const saveCd = v => { cd.v = v; return wePatch('npc.json', jp('combat', 'rocket_cooldown_ms'), Math.round(v * 1000)); };
  const cooldown = h('div', { class: 'we-field-row' + (r.rocket_cooldown_ms !== r.rocket_cooldown_ms_default ? ' changed' : '') },
    h('label', { style: { width: '240px' } }, T('Reload between two rockets')),
    weNumber(cd.v, saveCd, { min: 0.1, max: 600, step: 0.5, width: 70, decimals: 1 }),
    h('span', { class: 'muted small' }, T('s')),
    weStd(r.rocket_cooldown_ms_default / 1000, cd.v, () => saveCd(r.rocket_cooldown_ms_default / 1000).then(() => weRenderSection()), fmtSec),
    h('div', { class: 'chips' }, [0.5, 1, 2, 3].map(s => h('button', { type: 'button', class: 'chip link', onclick: () => saveCd(s).then(() => weRenderSection()) }, fmtSec(s)))));
  const cooldownScale = h('div', { class: 'row wrap', style: { gap: '6px' } }, h('span', { class: 'muted small' }, T('Special rocket cooldowns:')),
    h('div', { class: 'chips' }, [25, 50, 75, 100, 150, 200].map(p => h('button', { type: 'button', class: 'chip link', title: p === 100 ? T('Reset to standard') : null,
      onclick: () => scaleAll('rockets', special, ['cooldown_sec'], p, v => Math.round(v * 10) / 10) }, p === 100 ? T('Standard') : '%' + p))));

  fill(area, h('div', { class: 'stack' },
    h('div', { class: 'card' }, weTitle(b)),
    h('div', { class: 'card' }, h('h2', null, icon('clock'), T('Laser fire rate')),
      h('p', { class: 'desc' }, T('How often the lasers fire: one salvo of all lasers per this time (the player, the P.E.T. and the bots). Less is faster; RSB-75 and RCB-140 also keep their own cooldown below.')),
      laserRate),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('zap'), T('Laser ammunition')),
      percent('laser_ammo', r.laser, ['multiplier', 'pvp_multiplier', 'shield_multiplier'], laserRound)),
      h('p', { class: 'desc' }, T('Damage multiplier of each ammunition: the laser damage of the ship is multiplied by it (x4 = four times). The percentage buttons set all of them to a share of the standard.')),
      h('div', { class: 'stack', style: { gap: '2px' } }, laserRows),
      r.laser.length > main.length ? btn(f.all ? T('Show less') : T('All ammunition ({0})', r.laser.length), () => { f.all = !f.all; weRenderSection(); }, 'sm ghost', 'chevR') : null),
    h('div', { class: 'card' }, h('h2', null, icon('clock'), T('Rocket cooldown')),
      h('p', { class: 'desc' }, T('Time between two rockets (R-310, PLT-2026, PLT-2021, PLT-3030, BDR-1211). Premium halves it, the R0K-T01 CPU and other bonuses shorten it further.')),
      cooldown),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('target'), T('Rockets')),
      percent('rockets', ordinary, ['damage', 'pvp_damage'], v => Math.round(v))),
      h('p', { class: 'desc' }, T('Damage of one rocket hit (the actual hit is 85-100% of it).')),
      h('div', { class: 'stack', style: { gap: '2px' } }, ordinary.map(rocketRow))),
    h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('target'), T('Special rockets')),
      percent('rockets', special, ['damage', 'pvp_damage'], v => Math.round(v))),
      h('p', { class: 'desc' }, T('Rockets with an effect (slowing, freezing, shield damage...): damage and their own cooldown.')), cooldownScale,
      h('div', { class: 'stack', style: { gap: '2px' } }, special.map(rocketRow))),
    launcherCard(r, item, label),
    shieldCard(r, item, label),
    speedCard(r, item, label),
    labCard(r),
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T('The game reads these values when the server starts: restart the server after changing them. The item tooltips in the game client keep their own texts.')))));
}

// rocket launcher (Hellstorm): its rockets' damage / damage to players / shield drain and the reload of one rocket (items.json combat_items)
function launcherCard(r, item, label) {
  if (!r.launcher) return null;                     // an older panel process sends none
  const route = (loot, k) => jp('combat_items', 'launcher_ammo', loot, k);
  const put = (x, k, v) => { x[k] = v; return wePatch('items.json', route(x.loot, k), v); };
  const value = (x, k) => h('div', { class: 'row', style: { gap: '6px' } },
    weNumber(x[k], v => put(x, k, v), { min: 0, max: 1e7, step: 100, width: 92 }),
    weStd(x[k + '_default'], x[k], () => put(x, k, x[k + '_default']).then(() => weRenderSection())));
  const keys = ['damage', 'pvp_damage', 'shield_drain'];
  const rows = r.launcher.map(x => h('div', { class: 'we-field-row' + (keys.some(k => k in x && x[k] !== x[k + '_default']) ? ' changed' : '') },
    item(x.loot),
    'damage' in x ? [label(T('Damage')), value(x, 'damage')] : null,
    'pvp_damage' in x ? [label(T('vs players')), value(x, 'pvp_damage')] : null,
    'shield_drain' in x ? [label(T('Shield drain')), value(x, 'shield_drain')] : null));
  const scale = p => async () => {
    for (const x of r.launcher)
      for (const k of ['damage', 'pvp_damage'])
        if (k in x) { const v = Math.round(x[k + '_default'] * p / 100); if (v !== x[k]) await put(x, k, v); }
    weRenderSection();
  };
  const refill = { v: r.launcher_refill_sec };
  const saveRefill = v => { refill.v = v; return wePatch('items.json', jp('combat_items', 'launcher', 'refill_sec'), v); };
  return h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('target'), T('Rocket launcher rockets')),
      h('div', { class: 'chips' }, [50, 75, 125, 150, 200, 300].concat([100]).map(p => h('button', { type: 'button', class: 'chip link', title: p === 100 ? T('Reset to standard') : null,
        onclick: scale(p) }, p === 100 ? T('Standard') : '%' + p)))),
    h('p', { class: 'desc' }, T('Damage of one launcher rocket (a salvo is several of them), damage to players and shield drain; the percentage buttons change the damage of all of them.')),
    h('div', { class: 'we-field-row' + (r.launcher_refill_sec !== r.launcher_refill_sec_default ? ' changed' : '') },
      h('label', { style: { width: '240px' } }, T('Loading one rocket')),
      weNumber(refill.v, saveRefill, { min: 0.1, max: 60, step: 0.1, width: 70, decimals: 1 }), h('span', { class: 'muted small' }, T('s')),
      weStd(r.launcher_refill_sec_default, refill.v, () => saveRefill(r.launcher_refill_sec_default).then(() => weRenderSection()))),
    h('div', { class: 'stack', style: { gap: '2px' } }, rows));
}

// shield generators: shield points, absorption and regeneration (items.json shield_generators.<loot>; ratios shown in %)
function shieldCard(r, item, label) {
  if (!r.shields) return null;                      // an older panel process sends none
  const pct = x => Math.round(x * 10000) / 100;
  const put = (x, k, v) => { x[k] = v; return wePatch('items.json', jp('shield_generators', x.loot, k), v); };
  const pctField = (x, k, max, step = 1) => h('div', { class: 'row', style: { gap: '4px' } },
    weNumber(pct(x[k]), v => put(x, k, Math.round(v * 100) / 10000), { min: 0, max, step, width: 64, decimals: 2 }), h('span', { class: 'muted small' }, '%'),
    weStd(pct(x[k + '_default']), pct(x[k]), () => put(x, k, x[k + '_default']).then(() => weRenderSection()), v => v + '%'));
  const rows = r.shields.map(x => h('div', { class: 'we-field-row wrap' + (['shield', 'absorb', 'regeneration', 'hp_bonus', 'hp_bonus_level'].some(k => k in x && x[k] !== x[k + '_default']) ? ' changed' : '') },
    item(x.loot),
    label(T('Shield')), h('div', { class: 'row', style: { gap: '6px' } },
      weNumber(x.shield, v => put(x, 'shield', v), { min: 0, max: 1e7, step: 500, width: 92 }),
      weStd(x.shield_default, x.shield, () => put(x, 'shield', x.shield_default).then(() => weRenderSection()))),
    label(T('Absorption')), pctField(x, 'absorb', 100),
    'regeneration' in x ? [label(T('Regeneration')), pctField(x, 'regeneration', 100)] : null,
    // UGS-HP01 (2026-12-05): each fitted one adds this share of the ship's maximum HP (items.json hp_bonus, server shop.stats)
    'hp_bonus' in x ? [label(T('Ship hit points per generator')), pctField(x, 'hp_bonus', 100)] : null,
    // and that much more per upgrade level of the generator (items.json hp_bonus_level; user request 2026-12-05: +0.1% per level)
    'hp_bonus_level' in x ? [label(T('Ship hit points per upgrade level')), pctField(x, 'hp_bonus_level', 100, 0.1)] : null,
    x.pet_only ? h('span', { class: 'muted small' }, 'P.E.T.') : null));
  return h('div', { class: 'card' }, h('h2', null, icon('shield'), T('Shield generators')),
    h('p', { class: 'desc' }, T('Shield points of each generator, how much of the damage the shield takes (absorption), the Fusion shields\' regeneration and the HP that UGS-HP01 adds to the ship per fitted generator and per upgrade level.')),
    h('div', { class: 'stack', style: { gap: '2px' } }, rows));
}

// speed generators (user request 2026-12-06 "в панель добавь редактирование генераторов скорости"): the speed one fitted generator adds to
// the ship's base speed (items.json speed_generators.<loot>.speed; server shop.stats), whole points; the percentage buttons scale all of them
function speedCard(r, item, label) {
  if (!r.speeds) return null;                       // an older panel process sends none
  const put = (x, v) => { x.speed = v; return wePatch('items.json', jp('speed_generators', x.loot, 'speed'), v); };
  // the model (G3N-7900) instead of the name: the client's names ("Двигатель G3N-1010") do not fit and their model was cut off
  const model = loot => h('div', { class: 'row', style: { gap: '8px', width: '210px', flex: 'none' } }, gameIcon(loot, 28),
    h('span', { class: 'ellipsis', title: itemName(loot) }, loot.split('_').pop().toUpperCase()));
  const rows = r.speeds.map(x => h('div', { class: 'we-field-row' + (x.speed !== x.speed_default ? ' changed' : '') },
    model(x.loot),
    label(T('Speed')), h('div', { class: 'row', style: { gap: '6px' } },
      h('span', { class: 'muted' }, '+'),
      weNumber(x.speed, v => put(x, v), { min: 0, max: x.max || 1000, step: 1, width: 80 }),
      weStd(x.speed_default, x.speed, () => put(x, x.speed_default).then(() => weRenderSection()), v => '+' + v)),
    x.pet_only ? h('span', { class: 'muted small' }, 'P.E.T.') : null));
  const scale = p => async () => {
    for (const x of r.speeds) { const v = Math.max(0, Math.min(x.max || 1000, Math.round(x.speed_default * p / 100))); if (v !== x.speed) await put(x, v); }
    weRenderSection();
  };
  return h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon('zap'), T('Speed generators')),
      h('div', { class: 'chips' }, [50, 75, 125, 150, 200, 300, 500].concat([100]).map(p => h('button', { type: 'button', class: 'chip link', title: p === 100 ? T('Reset to standard') : null,
        onclick: scale(p) }, p === 100 ? T('Standard') : '%' + p)))),
    h('p', { class: 'desc' }, T('How much speed one fitted generator adds to the ship (G3N-7900: +10). The ship\'s speed is its own speed plus its speed generators, then the drone formation, the refinery and the ship speed multiplier of the Game Settings. The item texts in the game and the panel show the new values; the game reads them when the server starts.')),
    h('div', { class: 'stack', style: { gap: '2px' } }, rows));
}

// refinery (Обогащение): each ore's bonus on lasers / rockets / engine / shield (items.json lab.bonuses.<part>.<ore>, a ratio; shown in %)
const WE_LAB_PARTS = { laser: N('Lasers'), rocket: N('Rockets'), speed: N('Engine'), shield: N('Shield') };
function labCard(r) {
  if (!r.lab) return null;                          // an older panel process sends none
  const pct = x => Math.round(x * 10000) / 100;      // 0.3 -> 30
  const put = (p, o, v) => { o.value = v; return wePatch('items.json', jp('lab', 'bonuses', String(p.part), String(o.ore)), v); };
  const cell = (p, o) => h('div', { class: 'row', style: { gap: '6px', marginRight: '14px' } },
    gameIcon(o.loot, 26), h('span', { class: 'small', style: { width: '78px' } }, itemName(o.loot)),
    weNumber(pct(o.value), v => put(p, o, Math.round(v * 100) / 10000), { min: 0, max: 1000, step: 5, width: 64, decimals: 2 }),
    h('span', { class: 'muted small' }, '%'),
    weStd(pct(o.default), pct(o.value), () => put(p, o, o.default).then(() => weRenderSection()), v => '+' + v + '%'));
  const rows = r.lab.map(p => h('div', { class: 'we-field-row wrap' + (p.ores.some(o => o.value !== o.default) ? ' changed' : '') },
    h('label', { style: { width: '90px', flex: 'none' } }, T(WE_LAB_PARTS[p.name] || p.name)),
    p.ores.map(o => cell(p, o))));
  return h('div', { class: 'card' }, h('h2', null, icon('zap'), T('Refinery bonuses')),
    h('p', { class: 'desc' }, T('How much each ore loaded in the refinery raises the part: lasers and rockets their damage, the engine its speed, the shield its strength (+30% = 30). The game client may still show its own percentages in the refinery window.')),
    h('div', { class: 'stack', style: { gap: '2px' } }, rows));
}

// drone formations: each formation's stats (items.json formations.<loot>, ratios shown in %; shield_refill_max in shield points); add / remove a stat
const WE_FORMATION_STATS = {
  laser: N('Laser damage'), rocket: N('Rocket damage'), npc: N('Damage to aliens'), npc_laser: N('Laser damage to aliens'), pvp_laser: N('Laser damage to players'),
  shield: N('Shield'), hp: N('HP'), speed: N('Speed'), absorb: N('Shield absorption'), evasion: N('Evasion'), shield_penetration: N('Shield penetration'),
  shield_refill_sec: N('Shield refill per second'), shield_refill_max: N('Most shield refill per second'), shield_decay_sec: N('Shield drain per second'),
  rocket_cooldown: N('Rocket cooldown'), launcher_cooldown: N('Rocket launcher cooldown'), mine_lance: N('Mine damage'), ep: N('EP'), honor: N('Honor'),
};
function formationCard(r) {
  if (!r.formations) return null;                   // an older panel process sends none
  const absolute = k => k === 'shield_refill_max';
  const shown = (k, x) => absolute(k) ? x : Math.round(x * 10000) / 100;
  const stored = (k, v) => absolute(k) ? Math.round(v) : Math.round(v * 100) / 10000;
  const same = (a, b) => { const ka = Object.keys(a), kb = Object.keys(b); return ka.length === kb.length && ka.every(k => a[k] === b[k]); };
  const save = f => wePatch('items.json', jp('formations', f.loot), Object.assign({}, f.stats));
  const row = f => {
    const stats = Object.keys(f.stats).map(k => h('div', { class: 'row', style: { gap: '4px', marginRight: '12px' } },
      h('span', { class: 'small', title: k }, T(WE_FORMATION_STATS[k] || k)),
      weNumber(shown(k, f.stats[k]), v => { f.stats[k] = stored(k, v); save(f); },
        absolute(k) ? { min: 0, max: 1e7, step: 500, width: 80 } : { min: -100, max: 1000, step: 1, width: 64, decimals: 2 }),
      absolute(k) ? null : h('span', { class: 'muted small' }, '%'),
      k in f.default && f.default[k] !== f.stats[k] ? h('span', { class: 'muted small' }, '(' + shown(k, f.default[k]) + (absolute(k) ? '' : '%') + ')') : null,
      h('button', { type: 'button', class: 'chip link', title: T('Remove'), onclick: () => { delete f.stats[k]; save(f).then(() => weRenderSection()); } }, '×')));
    const free = r.formation_stats.filter(k => !(k in f.stats));
    const add = free.length ? h('select', { class: 'input', style: { width: '190px' }, onchange: e => {
      const k = e.target.value; if (!k) return; f.stats[k] = absolute(k) ? 1000 : 0.05; save(f).then(() => weRenderSection()); } },
      h('option', { value: '' }, '+ ' + T('Add stat')), free.map(k => h('option', { value: k }, T(WE_FORMATION_STATS[k] || k)))) : null;
    const changed = !same(f.stats, f.default);
    return h('div', { class: 'we-field-row' + (changed ? ' changed' : ''), style: { flexDirection: 'column', alignItems: 'stretch', gap: '6px' } },
      h('div', { class: 'row', style: { gap: '8px' } }, gameIcon(f.loot, 30), h('b', null, itemName(f.loot)),
        changed ? h('button', { type: 'button', class: 'chip link', title: T('Reset to standard'), onclick: () => { f.stats = Object.assign({}, f.default); save(f).then(() => weRenderSection()); } }, T('Standard')) : null),
      h('div', { class: 'row wrap', style: { gap: '6px', paddingLeft: '38px' } },
        stats.length ? stats : h('span', { class: 'muted small', style: { marginRight: '12px' } }, T('No stats')), add));
  };
  return h('div', { class: 'card' }, h('h2', null, icon('layers'), T('Drone formations')),
    h('p', { class: 'desc' }, T('The stats each formation gives while it is selected, in percent (a minus lowers it; cooldowns: a plus makes them longer, a minus shorter). Add a stat from the list, × removes it. The formation tooltips in the game client keep their own texts.')),
    h('div', { class: 'stack', style: { gap: '2px' } }, r.formations.map(row)));
}

// P.E.T. protocols: the bonus at each level 1-4 (items.json pet.protocols.<loot>.<stat>, ratios shown in %)
const WE_PROTOCOL_STATS = { cargo: N('Cargo'), range: N('Range'), box: N('Box collection'), shield: N('Shield'), laser: N('Laser damage'), hit: N('Hit chance'),
  evasion: N('Evasion'), hp: N('HP'), alien: N('Damage to aliens'), fuel: N('Fuel use'), heat: N('HEAT') };
function protocolCard(r) {
  if (!r.protocols) return null;                    // an older panel process sends none
  const pct = x => Math.round(x * 10000) / 100;
  const save = (p, s) => wePatch('items.json', jp('pet', 'protocols', p.loot, s.key), s.value.slice());
  const rows = r.protocols.flatMap(p => p.stats.map(s => {
    const changed = s.value.some((x, i) => x !== s.default[i]);
    return h('div', { class: 'we-field-row wrap' + (changed ? ' changed' : '') },
      h('div', { class: 'row', style: { gap: '8px', width: '230px', flex: 'none' } }, gameIcon(p.loot, 30),
        h('div', { style: { minWidth: 0 } }, h('div', { class: 'ellipsis', title: itemName(p.loot) }, itemName(p.loot)), h('div', { class: 'muted small' }, T(WE_PROTOCOL_STATS[s.key] || s.key)))),
      s.value.map((x, i) => h('div', { class: 'row', style: { gap: '4px', marginRight: '10px' } }, h('span', { class: 'muted small' }, T('Lv {0}', i + 1)),
        weNumber(pct(x), v => { s.value[i] = Math.round(v * 100) / 10000; save(p, s); }, { min: -100, max: 1000, step: 1, width: 60, decimals: 2 }), h('span', { class: 'muted small' }, '%'))),
      changed ? h('button', { type: 'button', class: 'chip link', title: T('Reset to standard'), onclick: () => { s.value = s.default.slice(); save(p, s).then(() => weRenderSection()); } },
        T('Standard') + ': ' + s.default.map(pct).join(' / ') + '%') : null);
  }));
  return h('div', { class: 'card' }, h('h2', null, icon('star'), T('P.E.T. protocols')),
    h('p', { class: 'desc' }, T('The bonus of each protocol at levels 1-4, in percent (fuel use: a minus means less fuel).')),
    h('div', { class: 'stack', style: { gap: '2px' } }, rows));
}

// ================================================================== SHIPS AND SLOTS
// items.json ships.<loot>.laser / generators / extra, pet.start_slots|max_slots.<slot>, drones.<loot>.slot, max_drones (worlds.py ships()).
// Laser / generator and drone slots beyond the client's own: the client plugin ItemSlots.cs draws them (the panel writes item_slots.json on PLAY).
const WE_SPECIAL_SLOTS = [['upgrades', N('Modules'), 10], ['cannon', N('Cannons'), 10], ['cannonShield', N('Breakers'), 20], ['drive', N('Drives'), 20], ['lens', N('Lenses'), 20]];
const WE_PET_SLOTS = [['lasers', N('Lasers')], ['generators', N('Generators')], ['gears', N('Gears')], ['protocols', N('Protocols')], ['heat', N('HEAT')]];
async function weShips(area, b) {
  const r = await act(() => api('/api/world/section?section=ships&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'ships') return;
  const f = DE.sec.ships || (DE.sec.ships = { q: '' });
  const label = t => h('span', { class: 'muted small', style: { width: '70px', textAlign: 'right' } }, t);
  // one number with its standard: file items.json, route, the object/key holding the value
  const num = (route, obj, k, def, opt) => h('div', { class: 'row', style: { gap: '4px' } },
    weNumber(obj[k], v => { obj[k] = v; wePatch('items.json', route, v); }, Object.assign({ width: 44 }, opt)),
    weStd(def, obj[k], () => { obj[k] = def; wePatch('items.json', route, def).then(() => weRenderSection()); }));
  const item = loot => h('div', { class: 'row', style: { gap: '8px', width: '170px', flex: 'none' } }, gameIcon(loot, 30),
    h('span', { class: 'ellipsis', title: itemName(loot) }, itemName(loot)));

  const shipRows = h('div', { class: 'stack', style: { gap: '2px' } });
  const drawShips = () => {
    const s = f.q.trim().toLowerCase();
    fill(shipRows, ...r.ships.filter(x => !s || itemName(x.loot).toLowerCase().includes(s) || x.loot.includes(s)).map(x =>
      h('div', { class: 'we-field-row wrap' + (['laser', 'generators', 'extra', ...WE_SPECIAL_SLOTS.map(y => y[0])].some(k => k in x && x[k] !== x[k + '_default']) ? ' changed' : '') },
        item(x.loot),
        label(T('Lasers')), num(jp('ships', x.loot, 'laser'), x, 'laser', x.laser_default, { min: 0, max: 30 }),
        label(T('Generators')), num(jp('ships', x.loot, 'generators'), x, 'generators', x.generators_default, { min: 0, max: 30 }),
        'extra' in x ? [label(T('CPU')), num(jp('ships', x.loot, 'extra'), x, 'extra', x.extra_default, { min: 0, max: 10 })] : null,
        // modules, particle cannons, breakers, Singularity drives, lenses (standard: the client's own counts)
        'upgrades' in x ? h('div', { class: 'row wrap', style: { gap: '4px', flexBasis: '100%', paddingLeft: '178px' } },
          WE_SPECIAL_SLOTS.map(([k, name, max]) => [label(T(name)), num(jp('ships', x.loot, k), x, k, x[k + '_default'], { min: 0, max })])) : null)));
  };
  // particle cannons of one type per ship (the game: 1; 0 = no limit)
  const sameCannon = 'cannon_same_type' in r ? h('div', { class: 'we-field-row' + (r.cannon_same_type !== r.cannon_same_type_default ? ' changed' : '') },
    h('label', { style: { width: '320px' } }, T('Particle cannons of the same type on a ship (0 = no limit)')),
    num(jp('cannon_same_type'), r, 'cannon_same_type', r.cannon_same_type_default, { min: 0, max: 10 })) : null;
  drawShips();

  const pet = WE_PET_SLOTS.map(([k, name]) => h('div', { class: 'we-field-row' + (r.pet.start_slots[k] !== r.pet_default.start_slots[k] || r.pet.max_slots[k] !== r.pet_default.max_slots[k] ? ' changed' : '') },
    h('label', null, T(name)),
    label(T('At start')), num(jp('pet', 'start_slots', k), r.pet.start_slots, k, r.pet_default.start_slots[k], { min: 0, max: 30 }),
    label(T('Maximum')), num(jp('pet', 'max_slots', k), r.pet.max_slots, k, r.pet_default.max_slots[k], { min: 0, max: 30 })));

  // per drone: item slots (lasers / shields), design slots with a bonus (Havoc, Hercules ...: the bonuses add up), look slots (cosmetic)
  const drones = r.drones.map(x => h('div', { class: 'we-field-row' + (['slot', 'design_slots', 'visual_slots'].some(k => x[k] !== x[k + '_default']) ? ' changed' : ''),
    title: x.single ? T('does not count towards the limit') : null },
    item(x.loot),
    label(T('Items')), num(jp('drones', x.loot, 'slot'), x, 'slot', x.slot_default, { min: 1, max: 4 }),
    label(T('Stats')), num(jp('drones', x.loot, 'design_slots'), x, 'design_slots', x.design_slots_default, { min: 1, max: 4 }),
    label(T('Look')), num(jp('drones', x.loot, 'visual_slots'), x, 'visual_slots', x.visual_slots_default, { min: 1, max: 4 })));
  const maxDrones = h('div', { class: 'we-field-row' + (r.max_drones !== r.max_drones_default ? ' changed' : '') },
    h('label', { style: { width: '240px' } }, T('Most drones on a ship')), num(jp('max_drones'), r, 'max_drones', r.max_drones_default, { min: 1, max: 8 }));

  fill(area, h('div', { class: 'stack' },
    h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '180px' }, placeholder: T('Search ship…'), value: f.q,
      oninput: e => { f.q = e.target.value; drawShips(); } }))),
    h('div', { class: 'card' }, h('h2', null, icon('ship'), T('Ship slots')),
      h('p', { class: 'desc' }, T('Laser, generator (shield and engine) and CPU slots of each ship; its designs get the same. With fewer slots, the items that no longer fit go back to the inventory when the hangar opens.')),
      h('p', { class: 'desc' }, T('Second line: ship modules, particle cannons, breakers, Singularity drives and lenses.')),
      sameCannon, shipRows),
    h('div', { class: 'card' }, h('h2', null, icon('star'), T('P.E.T. slots')),
      h('p', { class: 'desc' }, T('At start: the slots of a newly bought P.E.T. Maximum: how many it can have (laser slots also open with the P.E.T. level, the others are bought in the P.E.T. window; above the standard maximum, at the last price).')),
      h('div', { class: 'stack', style: { gap: '2px' } }, pet)),
    h('div', { class: 'card' }, h('h2', null, icon('layers'), T('Drones')),
      h('p', { class: 'desc' }, T('Slots of each drone: items (laser or shield), stats designs (Havoc, Hercules ...: with more slots their bonuses add up; the same design only once per drone) and look designs (cosmetic). And how many drones a ship can have.')),
      maxDrones, h('div', { class: 'stack', style: { gap: '2px' } }, drones)),
    formationCard(r),
    protocolCard(r),
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T('The game reads these values when the server starts, and the game client when it opens: restart the server and the game after changing them. Slots above the game\'s own are drawn by the panel\'s client fix (BepInEx).')))));
}

// ================================================================== COOLDOWNS (P.E.T. gears, ship abilities, tech items, combat items)
// rows from worlds.py cooldowns(): {route, loot, name, cooldown_sec, duration_sec (+ _default)}; a value is seconds or a list per level (P.E.T. gears
// [L1, L2, L3, 3X]). The patch: <route>/cooldown_sec (items.json, ship abilities: ship_abilities.json)
const WE_CD_GROUPS = [['pet', N('P.E.T. gears'), 'star', 'items.json'], ['skills', N('Ship abilities'), 'ship', 'ship_abilities.json'],
  ['tech', N('Tech items'), 'zap', 'items.json'], ['combat', N('Combat items'), 'target', 'items.json']];
const WE_LEVELS = ['1', '2', '3', '3X'];
async function weCooldowns(area, b) {
  const r = await act(() => api('/api/world/section?section=cooldowns&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'cooldowns') return;
  const f = DE.sec.cooldowns || (DE.sec.cooldowns = { q: '' });
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c);
  const fmtSec = x => (Array.isArray(x) ? x.join(' / ') : String(x)) + ' ' + T('s');
  const put = (file, x, k, v) => { x[k] = v; return wePatch(file, x.route + '/' + k, v); };
  const label = t => h('span', { class: 'muted small', style: { width: '86px', textAlign: 'right' } }, t);
  // one value: a number field, or one per level; the standard hint resets it
  // P.E.T. gear range / damage: whole numbers (distance units, damage points)
  const KIND = { cooldown_sec: [N('Cooldown'), { max: 86400, step: 5, decimals: 1 }, fmtSec], duration_sec: [N('Duration'), { max: 86400, step: 5, decimals: 1 }, fmtSec],
    range: [N('Range'), { max: 10000, step: 50 }, null], damage: [N('Damage'), { max: 1e7, step: 1000 }, null], damage_per_sec: [N('Damage per second'), { max: 1e7, step: 250 }, null] };
  const value = (file, x, k) => {
    const cur = x[k], def = x[k + '_default'], [title, opt, fmt] = KIND[k];
    const wide = k === 'cooldown_sec' || k === 'duration_sec' ? 50 : 70;
    const fields = Array.isArray(cur)
      ? cur.map((n, i) => h('label', { class: 'we-wave-value' }, h('span', null, WE_LEVELS[i] || i + 1),
          weNumber(n, v => { const a = x[k].slice(); a[i] = v; put(file, x, k, a); }, Object.assign({ min: 0, width: wide }, opt))))
      : weNumber(cur, v => put(file, x, k, v), Object.assign({ min: 0, width: wide + 10 }, opt));
    return [label(T(title)), h('div', { class: 'row', style: { gap: '4px' } }, fields,
      weStd(def, cur, () => put(file, x, k, def).then(() => weRenderSection()), fmt || (y => Array.isArray(y) ? y.join(' / ') : String(y))))];
  };
  const KEYS = ['cooldown_sec', 'duration_sec', 'range', 'damage', 'damage_per_sec'];
  const name = x => x.name ? (x.loot && GI.names[x.loot]) || T(x.name) : itemName(x.loot);
  const item = x => h('div', { class: 'row', style: { gap: '8px', width: '260px', flex: 'none' } }, gameIcon(x.loot, 28, null, 'clock'),
    h('span', { class: 'ellipsis', title: name(x) }, name(x)));
  // every cooldown of a group to a share of its standard (a list per level element by element)
  const scale = (file, rows, p) => async () => {
    for (const x of rows)
      if ('cooldown_sec' in x) {
        const d = x.cooldown_sec_default, v = Array.isArray(d) ? d.map(n => Math.round(n * p / 10) / 10) : Math.round(d * p / 10) / 10;
        if (!same(v, x.cooldown_sec)) await put(file, x, 'cooldown_sec', v);
      }
    weRenderSection();
  };
  const s = f.q.trim().toLowerCase();
  const cards = WE_CD_GROUPS.map(([g, title, ic, file]) => {
    const rows = r[g].filter(x => !s || name(x).toLowerCase().includes(s) || (x.loot || '').includes(s));
    if (!rows.length) return null;
    return h('div', { class: 'card' }, h('div', { class: 'row between wrap' }, h('h2', null, icon(ic), T(title), h('span', { class: 'muted small' }, ' ' + rows.length)),
      h('div', { class: 'chips' }, [25, 50, 75, 100, 150, 200].map(p => h('button', { type: 'button', class: 'chip link', title: T('Cooldowns to a share of the standard'),
        onclick: scale(file, r[g], p) }, p === 100 ? T('Standard') : '%' + p)))),
      h('div', { class: 'stack', style: { gap: '2px' } }, rows.map(x => h('div', { class: 'we-field-row wrap' +
        (KEYS.some(k => k in x && !same(x[k], x[k + '_default'])) ? ' changed' : '') },
        item(x), KEYS.filter(k => k in x).map(k => value(file, x, k))))));
  });
  fill(area, h('div', { class: 'stack' },
    h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '200px' }, placeholder: T('Search…'), value: f.q,
      oninput: e => { f.q = e.target.value; clearTimeout(f.t); f.t = setTimeout(() => { weRenderSection(); const i = document.querySelector('#we-field input'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }, 300); } }))),
    ...cards,
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T('In seconds. P.E.T. gears with levels have a value per level (1, 2, 3, 3X). The percentage buttons change the cooldowns of the whole group; the cooldown multipliers in Game Settings and boosters apply on top. The game reads these values when the server starts.')))));
}

// ================================================================== ASSEMBLY (recipes.json)
// every recipe of the game's Assembly window: materials, result, build time, usage limit; put one of the game's other recipes into the window
// or delete one from the game (user request 2026-11-22). The client knows only its own recipe ids: the plugin draws the world's values there.
const WE_RECIPE_WHERE = { list: [N('In the window'), 'check'], event: [N('During its event'), 'calendar'], owned: [N('While the draft is owned'), 'hangar'],
  unlock: [N('After a condition'), 'star'], hidden: [N('Not in the game'), 'x'] };
const WE_RECIPE_USAGE = { ALWAYS_USABLE: N('Unlimited'), USABLE_ONCE: N('Once'), USABLE_ONCE_PER_SCHEDULE: N('Once a day'), USABLE_LIMIT_PER_SCHEDULE: N('Limit per day') };
const WE_RECIPE_TABS = [['list', N('In the window')], ['other', N('Events and conditions')], ['hidden', N('Not in the game')], ['changed', N('Changed')]];
const weRecipeTime = s => { s = +s || 0; if (!s) return T('Instantly');
  const d = Math.floor(s / 86400), hh = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return [d && d + ' ' + T('d'), hh && hh + ' ' + T('h'), m && m + ' ' + T('min'), x && x + ' ' + T('s')].filter(Boolean).join(' '); };

async function weAssembly(area, b) {
  const r = await act(() => api('/api/world/section?section=assembly&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'assembly') return;
  const f = DE.sec.assembly || (DE.sec.assembly = { q: '', tab: 'list', selected: null, limit: 150 });
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c);
  const title = x => itemName(Object.keys(x.result)[0] || x.key);
  const tabOf = x => x.deleted ? 'hidden' : x.where === 'list' ? 'list' : x.where === 'hidden' ? 'hidden' : 'other';
  const inTab = x => f.tab === 'changed' ? x.changed : tabOf(x) === f.tab;
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' }), tabs = h('div', { class: 'seg' });
  const matches = x => { const s = f.q.trim().toLowerCase(); if (!s) return true;
    return x.key.includes(s) || title(x).toLowerCase().includes(s) || Object.keys(x.parts).some(l => l.includes(s) || itemName(l).toLowerCase().includes(s)); };
  const sub = x => x.deleted ? T('Deleted from the game') : T('{0} materials · {1}', Object.keys(x.parts).length, weRecipeTime(x.duration_sec));
  const renderTabs = () => fill(tabs, WE_RECIPE_TABS.map(([k, name]) => h('button', { class: f.tab === k ? 'on info' : '',
    onclick: () => { f.tab = k; f.limit = 150; renderList(); renderTabs(); } }, T(name), h('span', { class: 'muted small' }, ' ' + r.recipes.filter(x => (k === 'changed' ? x.changed : tabOf(x) === k)).length))));
  const renderList = () => {
    const list = r.recipes.filter(x => inTab(x) && matches(x));
    fill(entries, list.slice(0, f.limit).map(x => h('button', { type: 'button', class: 'de-npc' + (f.selected === x.key ? ' on' : '') + (x.changed ? ' changed' : ''),
      title: x.key, onclick: () => { f.selected = x.key; renderList(); renderDetail(); } }, gameIcon(Object.keys(x.result)[0] || x.key, 36, null, 'box'),
      h('div', { class: 'we-npc-name' }, h('b', null, title(x)), h('div', { class: 'small muted' }, sub(x))))),
      list.length > f.limit ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { f.limit += 300; renderList(); } }, T('{0} more items', fmtN(list.length - f.limit))) : null,
      !list.length ? h('div', { class: 'empty small muted' }, T('No matching recipes.')) : null);
  };
  const route = x => jp('recipes', x.key);
  const value = x => ({ parts: x.parts, result: x.result, duration_sec: x.duration_sec, usage: x.usage, max_count: x.max_count, scale: x.scale, stackable: x.stackable, shown: x.shown });
  const save = (x, ms) => { x.changed = !same(Object.fromEntries(Object.keys(x.default).map(k => [k, x[k]])), x.default) || x.shown; return wePatch('recipes.json', route(x), value(x), ms != null ? { ms } : {}); };
  const refresh = () => { renderTabs(); renderList(); renderDetail(); };

  // the rows of one list (materials or result): icon, name, quantity, remove; add with the item picker
  const rows = (x, k, least, most, addTitle) => {
    const box = h('div', { class: 'stack', style: { gap: '6px' } });
    const render = () => fill(box, Object.entries(x[k]).map(([l, n]) => h('div', { class: 'we-box-row' + (x.default[k][l] !== n ? ' changed' : '') }, gameIcon(l, 32, null, 'box'),
      h('div', { class: 'we-box-body' }, h('span', { class: 'we-box-name', title: l }, itemName(l)),
        h('div', { class: 'we-box-controls' }, h('span', { class: 'small muted' }, T('Quantity')),
          // no 1 / 2.14 billion cap (user requests 2026-11-25, 2026-11-28): the client keeps 2,147,483,647 in its recipe, the plugin shows the real need
          weNumber(n, v => { x[k] = Object.assign({}, x[k], { [l]: Math.max(1, v) }); save(x); renderList(); }, { min: 1, max: WE_BIG, width: 140 }),
          x.default[k][l] != null && x.default[k][l] !== n ? h('span', { class: 'muted small' }, T('Standard: {0}', fmtN(x.default[k][l]))) : null)),
      btn('', () => { if (Object.keys(x[k]).length <= least) return toast(T('The recipe needs a result.'), 'info');
        const c = Object.assign({}, x[k]); delete c[l]; x[k] = c; save(x); render(); renderList(); }, 'sm ghost icon', 'x'))),
      Object.keys(x[k]).length < most ? h('button', { type: 'button', class: 'we-reward-add', onclick: async () => {
        const l = await pickItem(addTitle, DE.items ? DE.items.filter(i => !i.startsWith('recipe_') && !(i in x[k])) : null); if (!l || l in x[k]) return;
        x[k] = Object.assign({}, x[k], { [l]: l.startsWith('currency_') ? 1000 : l.startsWith('resource_') ? 10 : 1 }); save(x); render(); renderList(); } }, icon('plus'), addTitle) : null);
    render();
    return box;
  };

  const renderDetail = () => {
    const x = r.recipes.find(y => y.key === f.selected) || r.recipes.find(y => inTab(y) && matches(y));
    if (!x) return fill(detail, h('div', { class: 'empty muted' }, T('Select a recipe.')));
    f.selected = x.key;
    const [whereName, whereIcon] = WE_RECIPE_WHERE[x.deleted ? 'hidden' : x.where];
    const head = h('div', { class: 'we-detail-head' }, gameIcon(Object.keys(x.result)[0] || x.key, 56, null, 'box'),
      h('div', null, h('div', { class: 'de-h3' }, title(x)), h('div', { class: 'small muted mono' }, x.key),
        h('div', { class: 'small' }, icon(whereIcon), ' ', x.deleted ? T('Deleted from the game') : T(whereName),
          x.where_default !== x.where && !x.deleted ? h('span', { class: 'muted' }, ' · ' + T('Standard: {0}', T(WE_RECIPE_WHERE[x.where_default][0]))) : null)));
    const actions = h('div', { class: 'row wrap', style: { gap: '8px' } },
      x.deleted ? btn(T('Restore the recipe'), async () => { if (await weRevert('recipes.json', route(x))) weRenderSection(); }, 'sm primary', 'undo') : [
        x.where !== 'list' ? btn(T('Add to the Assembly window'), async () => { x.shown = true; await save(x, 0); x.where = 'list'; refresh(); }, 'sm primary', 'plus') : null,
        x.shown ? btn(T('Take out of the window'), async () => { x.shown = false; await save(x, 0); x.where = x.where_default; refresh(); }, 'sm ghost', 'x') : null,
        btn(T('Delete from the game'), async () => {
          if (!await confirmBox(T('Delete "{0}"?', title(x)), T('The recipe disappears from the Assembly window of this world. It can be restored here at any time.'), { ok: T('Delete'), danger: true })) return;
          const ok = await wePatch('recipes.json', route(x), { $delete: true }, { ms: 0 }); if (ok) { x.deleted = true; x.changed = true; refresh(); } }, 'sm danger', 'trash')],
      x.changed && !x.deleted ? btn(T('Reset to standard'), async () => { if (await weRevert('recipes.json', route(x))) weRenderSection(); }, 'sm ghost', 'undo') : null);
    if (x.deleted) return fill(detail, h('div', { class: 'stack', style: { gap: '12px' } }, head, actions));
    const field = (name, ...k) => h('div', { class: 'we-field-row wrap' }, h('label', { style: { width: '170px' } }, name), ...k);
    const dur = h('span', { class: 'muted small' }, weRecipeTime(x.duration_sec));
    const setDur = v => { x.duration_sec = v; dur.textContent = weRecipeTime(v); save(x); renderList(); };
    const durField = weNumber(x.duration_sec, setDur, { min: 0, max: 30 * 86400, step: 60, width: 90 });
    const usage = h('div', { class: 'seg' }, r.usage.map(u => h('button', { class: x.usage === u ? 'on info' : '',
      onclick: () => { x.usage = u; save(x); renderDetail(); } }, T(WE_RECIPE_USAGE[u] || u))));
    const showMax = x.usage === 'USABLE_LIMIT_PER_SCHEDULE' || x.usage === 'ALWAYS_USABLE';
    fill(detail, h('div', { class: 'stack', style: { gap: '12px' } }, head, actions,
      h('div', { class: 'de-h3' }, T('Materials')), rows(x, 'parts', 0, r.max_parts, T('Add material')),
      h('div', { class: 'de-h3' }, T('Result')), rows(x, 'result', 1, r.max_results, T('Add result')),
      h('div', { class: 'stack', style: { gap: '4px' } },
        field(T('Build time'), durField, h('span', { class: 'muted small' }, T('s')), dur,
          h('div', { class: 'chips' }, [0, 5, 60, 600, 3600, 36000].map(s => h('button', { type: 'button', class: 'chip link', onclick: () => { setDur(s); renderDetail(); } }, weRecipeTime(s)))),
          weStd(x.default.duration_sec, x.duration_sec, () => { setDur(x.default.duration_sec); renderDetail(); }, weRecipeTime)),
        field(T('Usage'), usage, weStd(x.default.usage, x.usage, () => { x.usage = x.default.usage; save(x); renderDetail(); }, u => T(WE_RECIPE_USAGE[u] || u))),
        showMax ? field(x.usage === 'ALWAYS_USABLE' ? T('Most in one build') : T('Builds per day'),
          weNumber(x.max_count || 0, v => { x.max_count = v || null; save(x); }, { min: 0, max: 100000, width: 80 }), h('span', { class: 'muted small' }, T('0 = the game\'s own')),
          weStd(x.default.max_count || 0, x.max_count || 0, () => { x.max_count = x.default.max_count; save(x); renderDetail(); }, String)) : null,
        field(T('Cost growth per build'), weNumber(x.scale, v => { x.scale = v; save(x); }, { min: 1, max: 10, step: 0.05, width: 70, decimals: 2 }),
          h('span', { class: 'muted small' }, T('x1 = the same price; x1.1 = each build of the day costs 10% more')),
          weStd(x.default.scale, x.scale, () => { x.scale = x.default.scale; save(x); renderDetail(); }, v => 'x' + v)),
        field(T('Several at once'), h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: x.stackable, onchange: e => { x.stackable = e.target.checked; save(x); } }), h('span')),
          h('span', { class: 'muted small' }, T('The amount can be chosen when building')))),
      h('div', { class: 'alert info' }, icon('info'), h('div', null, T('The game reads the recipes when the server starts; the Assembly window shows the new materials, result and time after PLAY (the plugin). Removing a material makes the recipe cheaper; the result is given when it is collected.')))));
  };

  fill(area, h('div', { class: 'card' }, weTitle(b, h('input', { class: 'input', style: { width: '220px' }, placeholder: T('Search by name or ID…'), value: f.q,
    oninput: e => { f.q = e.target.value; f.limit = 150; clearTimeout(f.t); f.t = setTimeout(() => { renderList(); renderTabs(); }, 250); } })),
    tabs, h('div', { class: 'we-two-col narrow-list', style: { marginTop: '10px' } }, entries, detail)));
  if (!DE.items) { const it = await act(() => api('/api/world/items')); if (it) DE.items = it.items; }
  refresh();
}

// ================================================================== DESIGNS (items.json designs / drone_designs / pet.design_bonus)
// the bonuses of ship, drone and P.E.T. designs (user request 2026-11-22): percent rows per stat, added and removed like box rewards
const WE_DESIGN_STAT = { laser: N('Laser damage'), rocket: N('Rocket damage'), npc: N('Damage to aliens'), npc_laser: N('Laser damage to aliens'),
  pvp_laser: N('Laser damage to players'), shield: N('Shield'), hp: N('Hit points'), speed: N('Speed'), absorb: N('Shield absorption'), evasion: N('Evasion'),
  hit: N('Hit chance'), shield_penetration: N('Shield penetration'), rocket_cooldown: N('Rocket cooldown'), launcher_cooldown: N('Rocket launcher cooldown'),
  mine_cooldown: N('Mine cooldown'), cooldown: N('Ship ability cooldown'), ep: N('Experience'), honor: N('Honor'), drone_laser: N('Drone laser damage') };
// tab pictures: the game's own Nostromo, Iris and P.E.T.-10
const WE_DESIGN_TABS = [['ships', N('Ship designs'), 'ship_nostromo'], ['drones', N('Drone designs'), 'drone_iris'], ['pets', N('P.E.T. designs'), 'pet_pet10']];
const weBonusText = b => Object.entries(b || {}).map(([k, v]) => T(WE_DESIGN_STAT[k] || k) + ' ' + (v > 0 ? '+' : '') + +(v * 100).toFixed(2) + '%').join(', ');

async function weDesigns(area, b) {
  const r = await act(() => api('/api/world/section?section=designs&world=' + encodeURIComponent(DE.did))); if (!r || DE.section !== 'designs') return;
  const f = DE.sec.designs || (DE.sec.designs = { tab: 'ships', q: '', selected: {}, limit: 150, only: false });
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c);
  const entries = h('div', { class: 'we-npc-list' }), detail = h('div', { class: 'we-detail' }), tabs = h('div', { class: 'seg' });
  const rowsOf = () => r[f.tab];
  const has = x => f.tab === 'drones' ? Object.keys(x.per_drone).length || Object.keys(x.set_bonus).length : Object.keys(x.bonus).length;
  const matches = x => { const s = f.q.trim().toLowerCase(); return (!f.only || has(x) || x.changed) && (!s || x.loot.includes(s) || itemName(x.loot).toLowerCase().includes(s)); };
  const sub = x => f.tab === 'drones' ? (weBonusText(Object.assign({}, x.per_drone, x.set_bonus)) || (x.slot === 'visual' ? T('Appearance only') : T('No bonus')))
    : weBonusText(x.bonus) || T('No bonus');
  const tabIcon = loot => { const el = gameIcon(loot, 24, null, 'star'); el.style.width = el.style.height = '24px'; el.style.flex = 'none';
    el.querySelectorAll('svg').forEach(s => { s.style.width = s.style.height = '16px'; }); return el; };       // no game picture yet: a small fallback
  const renderTabs = () => fill(tabs, WE_DESIGN_TABS.map(([k, name, loot]) => h('button', { class: f.tab === k ? 'on info' : '',
    style: { display: 'inline-flex', alignItems: 'center', gap: '6px' }, onclick: () => { f.tab = k; f.limit = 150; refresh(); } },
    tabIcon(loot), T(name), h('span', { class: 'muted small' }, r[k].length))));
  const renderList = () => {
    const list = rowsOf().filter(matches);
    fill(entries, list.slice(0, f.limit).map(x => h('button', { type: 'button', class: 'de-npc' + (f.selected[f.tab] === x.loot ? ' on' : '') + (x.changed ? ' changed' : ''),
      title: x.loot, onclick: () => { f.selected[f.tab] = x.loot; renderList(); renderDetail(); } }, gameIcon(x.loot, 36, null, 'star'),
      h('div', { class: 'we-npc-name' }, h('b', null, itemName(x.loot)), h('div', { class: 'small muted ellipsis' }, sub(x))))),
      list.length > f.limit ? h('button', { type: 'button', class: 'btn sm we-more', onclick: () => { f.limit += 300; renderList(); } }, T('{0} more items', fmtN(list.length - f.limit))) : null,
      !list.length ? h('div', { class: 'empty small muted' }, T('No matching designs.')) : null);
  };
  const route = x => f.tab === 'ships' ? jp('designs', x.loot) : f.tab === 'drones' ? jp('drone_designs', x.loot) : jp('pet', 'design_bonus', x.loot);
  const value = x => f.tab === 'ships' ? { bonus: x.bonus } : f.tab === 'drones' ? { per_drone: x.per_drone, set_bonus: x.set_bonus } : x.bonus;
  const isStd = x => f.tab === 'drones' ? same(x.per_drone, x.per_drone_default) && same(x.set_bonus, x.set_bonus_default) : same(x.bonus, x.default);
  const save = x => { x.changed = !isStd(x); renderList(); return wePatch('items.json', route(x), value(x)); };
  const refresh = () => { renderTabs(); renderList(); renderDetail(); };

  // one bonus table: a row per stat (percent), remove; add a stat from the list of the ones not used yet
  const table = (x, k, std, keys) => {
    const box = h('div', { class: 'stack', style: { gap: '6px' } });
    const render = () => {
      const free = keys.filter(s => !(s in x[k]));
      const pick = h('select', { class: 'input', style: { width: 'auto' } }, h('option', { value: '' }, T('Add bonus…')),
        free.map(s => h('option', { value: s }, T(WE_DESIGN_STAT[s] || s))));
      pick.addEventListener('change', () => { const s = pick.value; if (!s) return; x[k] = Object.assign({}, x[k], { [s]: s.endsWith('cooldown') ? -0.05 : 0.05 }); save(x); render(); });
      fill(box, Object.entries(x[k]).map(([s, v]) => h('div', { class: 'we-field-row' + (std[s] !== v ? ' changed' : '') },
        h('label', { style: { width: '220px' } }, T(WE_DESIGN_STAT[s] || s)),
        weNumber(+(v * 100).toFixed(2), p => { x[k] = Object.assign({}, x[k], { [s]: p / 100 }); if (!p) { const c = Object.assign({}, x[k]); delete c[s]; x[k] = c; render(); } save(x); },
          { min: r.limit[0] * 100, max: r.limit[1] * 100, step: 1, width: 70, decimals: 2 }), h('span', { class: 'muted small' }, '%'),
        std[s] != null && std[s] !== v ? h('span', { class: 'muted small' }, T('Standard: {0}', (std[s] > 0 ? '+' : '') + +(std[s] * 100).toFixed(2) + '%')) : null,
        btn('', () => { const c = Object.assign({}, x[k]); delete c[s]; x[k] = c; save(x); render(); }, 'sm ghost icon', 'x'))),
        !Object.keys(x[k]).length ? h('div', { class: 'small muted' }, T('No bonus')) : null,
        Object.keys(x[k]).length < r.max_rows && free.length ? pick : null);
    };
    render();
    return box;
  };

  const renderDetail = () => {
    const x = rowsOf().find(y => y.loot === f.selected[f.tab]) || rowsOf().find(matches);
    if (!x) return fill(detail, h('div', { class: 'empty muted' }, T('Select a design.')));
    f.selected[f.tab] = x.loot;
    const head = h('div', { class: 'we-detail-head' }, gameIcon(x.loot, 56, null, 'star'),
      h('div', null, h('div', { class: 'de-h3' }, itemName(x.loot)), h('div', { class: 'small muted mono' }, x.loot),
        f.tab === 'ships' ? h('div', { class: 'small muted' }, T('Ship: {0}', itemName(x.ship)), Object.keys(x.ship_bonus).length ? ' · ' + T('its own bonus: {0}', weBonusText(x.ship_bonus)) : null) : null,
        f.tab === 'drones' ? h('div', { class: 'small muted' }, x.slot === 'visual' ? T('Appearance slot') : T('Design slot'), x.event ? ' · ' + T('Event: {0}', x.event) : null) : null));
    const reset = x.changed ? btn(T('Reset to standard'), async () => { if (await weRevert('items.json', route(x))) weRenderSection(); }, 'sm ghost', 'undo') : null;
    const body = f.tab === 'drones' ? [
      h('div', { class: 'de-h3' }, T('For each drone with this design')), table(x, 'per_drone', x.per_drone_default, r.drone_stats),
      h('div', { class: 'de-h3' }, T('If all of the drones are equipped with it')), table(x, 'set_bonus', x.set_bonus_default, r.drone_stats)]
      : [h('div', { class: 'de-h3' }, f.tab === 'pets' ? T('Bonus while the P.E.T. is in space') : T('Bonus while the ship wears this design')),
        table(x, 'bonus', x.default, r.stats)];
    const note = f.tab === 'ships' ? T("Added to the ship's own bonus while the design is worn.")
      : f.tab === 'drones' ? T('The per-drone bonus adds up over every drone carrying the design; the set bonus counts once when every drone carries a design of the same group. A bonus on an appearance design counts per drone too.')
      : T('Counts while the P.E.T. wearing this design is out in space.');
    fill(detail, h('div', { class: 'stack', style: { gap: '12px' } }, head, reset, ...body,
      h('div', { class: 'alert info' }, icon('info'), h('div', null, note, ' ', T('In percent: 5 = +5%, -10 = -10% (for cooldowns a minus is faster). The game reads the bonuses when the server starts; the design\'s description in the game shows them after PLAY.')))));
  };

  const only = h('div', { class: 'row', style: { gap: '6px' } }, h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: f.only,
    onchange: e => { f.only = e.target.checked; f.limit = 150; renderList(); renderDetail(); } }), h('span')), h('span', { class: 'small' }, T('Only with a bonus')));
  fill(area, h('div', { class: 'card' }, weTitle(b, only, h('input', { class: 'input', style: { width: '220px' }, placeholder: T('Search by name or ID…'), value: f.q,
    oninput: e => { f.q = e.target.value; f.limit = 150; clearTimeout(f.t); f.t = setTimeout(() => { renderList(); renderDetail(); }, 250); } })),
    tabs, h('div', { class: 'we-two-col narrow-list', style: { marginTop: '10px' } }, entries, detail)));
  refresh();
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
