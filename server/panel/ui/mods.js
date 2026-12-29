/* Mods page: installed mods (on / off, order, settings, approval of code, updates), installing from GitHub or a file (mod_store.py). Loaded after panel.js. */
const MD = { data: null, found: null, sig: '' };
const modAct = (what, body, ok) => act(() => api('/api/mods/' + what, body || {}), ok).then(r => { if (r) modDraw(r); return r; });
const modBusy = j => j.state === 'downloading' || j.state === 'installing';

async function renderMods() {
  const r = await act(() => api('/api/mods')); if (!r || S.page !== 'mods') return;
  S.timers.forEach(clearInterval);
  S.timers = [setInterval(modTick, 1000)];
  MD.sig = '';
  $('#content').replaceChildren(h('div', { class: 'stack' }, h('div', { id: 'mod-job' }), h('div', { class: 'card', id: 'mod-list' }), modAdd(), h('div', { id: 'mod-found' })));
  modDraw(r);
  modFoundDraw();
}

async function modTick() {
  if (S.page !== 'mods') return;
  let r; try { r = await api('/api/mods'); } catch (e) { return; }         // panel closed: poll reports
  const was = MD.data?.job.state;
  modDraw(r);
  if (was && was !== r.job.state && r.job.state === 'done') toast(T('Installed: {0}', r.mods.find(m => m.id === r.job.id)?.name || r.job.name), 'ok');
}

function modDraw(r) {
  MD.data = r;
  const job = $('#mod-job'), list = $('#mod-list'); if (!list) return;
  job.replaceChildren(...[modJob(r.job), r.restart ? h('div', { class: 'alert info' }, icon('refresh'), h('div', null, T('The changes apply when the server restarts.'))) : null].filter(Boolean));
  const sig = JSON.stringify([r.mods, r.in_use, modBusy(r.job)]);
  if (sig === MD.sig || list.contains(document.activeElement) && document.activeElement.matches('input:not([type=checkbox])')) return;   // not under the user's typing
  MD.sig = sig;
  list.replaceChildren(h('div', { class: 'row between wrap' }, h('h2', null, icon('puzzle'), T('Installed mods')),
    h('div', { class: 'row wrap' }, btn(T('Check for updates'), () => modAct('check', {}, T('Updated.')), 'ghost sm', 'refresh', { disabled: !r.mods.some(m => m.repo) }),
      btn(T('Folder'), () => modAct('folder'), 'ghost sm', 'folder'))),
  h('p', { class: 'desc' }, T('They apply from top to bottom: if two mods change the same thing, the lower one wins.')),
  ...(r.mods.length ? r.mods.map((m, i) => modRow(m, i, r)) : [h('p', { class: 'muted' }, T('No mods yet. Install one from GitHub below.'))]));
}

function modJob(j) {
  if (j.state === 'error') return h('div', { class: 'alert error' }, icon('alert'), h('div', null, T('{0} could not be installed: {1}', j.name, j.error)));
  if (!modBusy(j)) return null;
  const pct = j.total ? Math.floor(100 * j.done / j.total) : 0;
  return h('div', { class: 'card compact' }, h('div', { class: 'row between' }, h('div', null, j.state === 'downloading'
    ? T('Downloading {0}: {1}', j.name, j.total ? pct + '% (' + fmtBytes(j.done) + ' / ' + fmtBytes(j.total) + ')' : fmtBytes(j.done)) : T('Installing {0}: {1}', j.name, fmtBytes(j.done))),
  btn(T('Cancel'), () => modAct('cancel'), 'ghost sm', 'x')), j.total ? h('div', { class: 'meter' }, h('div', { class: 'meter-bar' }, h('span', { style: { width: pct + '%' } }))) : null);
}

function modRow(m, i, r) {
  const lock = r.in_use || modBusy(r.job), hint = r.in_use ? T('Close the game and stop the servers first.') : '';
  const notes = [];
  if (m.error) notes.push(['error', m.error]);
  if (m.on && m.missing.length) notes.push(['warning', T('Off until these mods are installed and on: {0}', m.missing.join(', '))]);
  if (m.on && (m.code === 'new' || m.code === 'changed')) notes.push(['warning', m.code === 'new' ? T('This mod contains code. The code does not run until you allow it.')
    : T('The code of this mod changed. It does not run until you allow it again.'), btn(T('Allow…'), () => modApprove(m), 'sm', 'shield')]);
  return h('div', { class: 'mod-row' },
    h('label', { class: 'switch', title: m.on ? T('On') : T('Off') }, h('input', { type: 'checkbox', checked: m.on, disabled: !!m.error && !m.on, 'aria-label': m.name, onchange: e => modToggle(m, e.target) }), h('span')),
    h('div', { class: 'mod-main' },
      h('div', { class: 'mod-title' }, h('b', null, m.name), m.version ? badge(m.version) : null, m.author ? h('span', { class: 'muted small' }, m.author) : null,
        m.code === 'none' ? null : badge(T('Code'), m.code === 'approved' ? 'ok' : 'warn'), m.update ? badge(T('Update: {0}', m.latest), 'info') : null),
      m.description ? h('div', { class: 'mod-text small muted' }, m.description) : null,
      notes.map(([cls, text, b]) => h('div', { class: 'alert mod-note ' + cls }, icon('alert'), h('div', null, text), b || null))),
    h('div', { class: 'mod-tools' },
      m.update ? btn(T('Update'), () => modAct('install', { repo: m.repo }), 'primary sm', 'download', { disabled: lock, title: hint }) : null,
      Object.keys(m.settings).length ? btn(T('Settings'), () => modSettings(m), 'sm', 'sliders') : null,
      btn('↑', () => modAct('move', { id: m.id }), 'ghost sm icon', null, { disabled: i === 0, title: T('Move up') }),
      btn('↓', () => modAct('move', { id: m.id, down: true }), 'ghost sm icon', null, { disabled: i === r.mods.length - 1, title: T('Move down') }),
      btn('', e => popMenu(e.currentTarget, [
        { label: T('Folder'), ic: 'folder', fn: () => modAct('folder', { id: m.id }) },
        { label: T('Remove'), ic: 'trash', danger: true, disabled: lock, fn: () => modRemove(m) }]), 'ghost sm icon', 'more', { title: T('More') })));
}

async function modToggle(m, box) {
  if (box.checked && (m.code === 'new' || m.code === 'changed') && !await modApprove(m)) { box.checked = false; return; }
  modAct('set', { id: m.id, on: box.checked });
}

async function modApprove(m) {
  const ok = await confirmBox(T('Allow the code of {0}?', m.name), T('This mod runs its own programs on your computer, with the same rights as you: they can read and change your files. OpenOrbit does not check them. Allow it only if you trust the author.'),
    { ok: T('Allow'), danger: true, detail: m.repo ? 'github.com/' + m.repo + (m.tag ? ' · ' + m.tag : '') : T('Installed from a file') });
  return !!(ok && await modAct('approve', { id: m.id, digest: m.digest }));
}

async function modRemove(m) {
  if (await confirmBox(T('Remove {0}?', m.name), T('Its files and settings are deleted. What it stored in your saves stays.'), { ok: T('Remove'), danger: true })) modAct('remove', { id: m.id }, T('Removed.'));
}

function modSettings(m) {
  const values = Object.assign({}, m.current);
  const control = (k, s) => {
    const v = values[k];
    if (s.type === 'bool') return h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: v, 'aria-label': s.name, onchange: e => { values[k] = e.target.checked; } }), h('span'));
    if (s.type === 'choice') return h('select', { class: 'input', 'aria-label': s.name, onchange: e => { values[k] = e.target.value; } }, s.choices.map(c => h('option', { value: c, selected: c === v }, c)));
    return h('input', { class: 'input', type: s.type === 'number' ? 'number' : 'text', step: 'any', min: s.min, max: s.max, value: v, 'aria-label': s.name,
      oninput: e => { values[k] = s.type === 'number' ? (e.target.value === '' ? null : Number(e.target.value)) : e.target.value; } });      // null: the default
  };
  const save = async () => {
    for (const k of Object.keys(m.settings)) if (values[k] !== m.current[k] && !await modAct('setting', { id: m.id, key: k, value: values[k] })) return;
    w.close();
    toast(T('Saved.'), 'ok');
  };
  const w = modal({ title: T('Settings: {0}', m.name), foot: [btn(T('Cancel'), () => w.close(), 'ghost'), btn(T('Save'), save, 'primary')],
    body: h('div', null, Object.entries(m.settings).map(([k, s]) => h('div', { class: 'set-row' },
      h('div', null, h('div', { class: 'name' }, s.name), s.help ? h('div', { class: 'help' }, s.help) : null), h('div', { class: 'ctl' }, control(k, s))))) });
}

// ------------------------------------------------------------------ installing
function modAdd() {
  const box = h('input', { class: 'input', style: { flex: 1, minWidth: '220px' }, placeholder: 'owner/name', 'aria-label': T('GitHub repository'), onkeydown: e => { if (e.key === 'Enter') go_(); } });
  const go_ = async () => { if (box.value.trim() && await modAct('install', { repo: box.value })) box.value = ''; };
  return h('div', { class: 'card' }, h('h2', null, icon('download'), T('Install a mod')),
    h('p', { class: 'desc' }, T('Enter the GitHub repository of the mod: its latest release is installed. The game and the servers must be closed.')),
    h('div', { class: 'row wrap' }, box, btn(T('Install'), go_, 'primary', 'download'), btn(T('From a file…'), () => modAct('file'), 'ghost', 'folder'),
      btn(T('Find mods on GitHub'), modDiscover, 'ghost', 'search')));
}

async function modDiscover() {
  const r = await act(() => api('/api/mods/discover')); if (!r) return;
  MD.found = r.entries;
  modFoundDraw();
}

function modFoundDraw() {
  const box = $('#mod-found'); if (!box || !MD.found) return;
  box.replaceChildren(h('div', { class: 'card' }, h('h2', null, icon('search'), T('Mods on GitHub')),
    h('p', { class: 'desc' }, T('Public repositories with the topic openorbit-mod. Anyone can publish one: OpenOrbit does not check them.')),
    MD.found.length ? MD.found.map(x => h('div', { class: 'mod-row' },
      h('div', { class: 'mod-main' }, h('div', { class: 'mod-title' }, h('b', null, x.repo), h('span', { class: 'muted small' }, '★ ' + fmtN(x.stars) + ' · ' + x.updated)),
        x.description ? h('div', { class: 'mod-text small muted' }, x.description) : null),
      h('div', { class: 'mod-tools' }, x.installed ? badge(T('Installed'), 'ok') : btn(T('Install'), () => modAct('install', { repo: x.repo }), 'sm', 'download'))))
      : h('p', { class: 'muted' }, T('Nothing published yet.'))));
}
