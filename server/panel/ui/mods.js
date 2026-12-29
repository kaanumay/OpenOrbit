/* Mods page: one card with the install bar and the mods (on / off, order, settings, approval of code, updates); mod_store.py. Explanations are in
   tooltips (title), only what needs the player is written out. Loaded after panel.js. */
const MD = { data: null, sig: '' };
const modAct = (what, body, ok) => act(() => api('/api/mods/' + what, body || {}), ok).then(r => { if (r) modDraw(r); return r; });
const modBusy = j => j.state === 'downloading' || j.state === 'installing';

async function renderMods() {
  const r = await act(() => api('/api/mods')); if (!r || S.page !== 'mods') return;
  S.timers.forEach(clearInterval);
  S.timers = [setInterval(modTick, 1000)];
  MD.sig = '';
  const repo = h('input', { class: 'input', id: 'mod-repo', placeholder: 'github.com/owner/name', spellcheck: false, 'aria-label': T('GitHub repository'), onkeydown: e => { if (e.key === 'Enter') modInstall(); } });
  $('#content').replaceChildren(h('div', { class: 'card' }, h('div', { class: 'mod-bar' }, repo, h('div', { id: 'mod-actions' })), h('div', { id: 'mod-job' }), h('div', { id: 'mod-list' })));
  modDraw(r);
}

async function modInstall() {
  const box = $('#mod-repo');
  if (!box.value.trim()) return box.focus();
  if (await modAct('install', { repo: box.value })) box.value = '';
}

async function modTick() {
  if (S.page !== 'mods') return;
  let r; try { r = await api('/api/mods'); } catch (e) { return; }         // panel closed: poll reports
  const was = MD.data?.job.state;
  modDraw(r);
  if (was && was !== r.job.state && r.job.state === 'done') toast(T('Installed: {0}', r.mods.find(m => m.id === r.job.id)?.name || r.job.name), 'ok');
}

const modLock = r => r.in_use ? T('Close the game and stop the servers first.') : '';

function modDraw(r) {
  MD.data = r;
  const list = $('#mod-list'); if (!list) return;
  $('#mod-job').replaceChildren(...[modJob(r.job)].filter(Boolean));
  const sig = JSON.stringify([r.mods, r.in_use, r.restart, modBusy(r.job)]);
  if (sig === MD.sig) return;
  MD.sig = sig;
  const off = r.in_use || modBusy(r.job), why = modLock(r);
  $('#mod-actions').replaceChildren(...[
    btn(T('Install'), modInstall, 'primary', 'download', { disabled: off, title: why || T('Installs the latest release') }),
    btn('', e => popMenu(e.currentTarget, [{ label: T('Folder'), ic: 'folder', fn: () => modAct('import') }, { label: T('.zip file'), ic: 'puzzle', fn: () => modAct('file') }]),
      'ghost icon', 'upload', { disabled: off, title: why || T('Import from this computer') }),
    btn('', modDiscover, 'ghost icon', 'search', { title: T('Find mods on GitHub') }),
    btn('', modCheck, 'ghost icon', 'refresh', { disabled: !r.mods.some(m => m.repo), title: T('Check for updates') }),
    btn('', () => modAct('folder'), 'ghost icon', 'folder', { title: T('Open folder') }),
    r.restart ? h('span', { class: 'badge info', title: T('The changes apply when the server restarts.') }, T('Restart needed')) : null].filter(Boolean));
  list.replaceChildren(...(r.mods.length ? r.mods.map((m, i) => modRow(m, i, r))
    : [h('div', { class: 'empty' }, icon('puzzle'), h('div', null, T('No mods yet')))]));
}

function modJob(j) {
  if (j.state === 'error') return h('div', { class: 'alert error mod-job' }, icon('alert'), h('div', null, h('b', null, j.name), ' · ' + j.error));
  if (!modBusy(j)) return null;
  const pct = j.total ? Math.floor(100 * j.done / j.total) : null;
  return h('div', { class: 'mod-job' }, h('div', { class: 'row between' },
    h('div', { class: 'small' }, h('b', null, j.name), h('span', { class: 'muted' }, ' · ' + (pct == null ? fmtBytes(j.done) : pct + '%'))),
    btn('', () => modAct('cancel'), 'ghost sm icon', 'x', { title: T('Cancel') })),
  pct == null ? null : h('div', { class: 'meter' }, h('div', { class: 'meter-bar' }, h('span', { style: { width: pct + '%' } }))));
}

function modRow(m, i, r) {
  const off = r.in_use || modBusy(r.job), why = modLock(r), ask = m.on && (m.code === 'new' || m.code === 'changed');
  const move = (label, down, end) => h('button', { type: 'button', class: down ? 'down' : '', disabled: end, title: T(label) + ' — ' + T('the lower mod wins'), 'aria-label': T(label), onclick: () => modAct('move', { id: m.id, down }) }, icon('chevR'));
  return h('div', { class: 'mod-row' + (m.on ? '' : ' off') },
    r.mods.length > 1 ? h('div', { class: 'mod-order' }, move(N('Move up'), false, i === 0), move(N('Move down'), true, i === r.mods.length - 1)) : null,
    h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: m.on, disabled: !!m.error && !m.on, 'aria-label': m.name, onchange: e => modToggle(m, e.target) }), h('span')),
    h('div', { class: 'mod-main' },
      h('div', { class: 'mod-title' }, h('b', null, m.name), h('span', { class: 'muted small' }, [m.version, m.author].filter(Boolean).join(' · '))),
      m.error ? h('div', { class: 'mod-text small mod-error' }, m.error) : m.description ? h('div', { class: 'mod-text small muted', title: m.description }, m.description) : null),
    h('div', { class: 'mod-tools' },
      m.on && m.missing.length ? h('span', { class: 'badge warn', title: T('This mod stays off until they are installed and on.') }, T('Requires {0}', m.missing.join(', '))) : null,
      ask ? btn(T('Allow code'), () => modApprove(m), 'sm mod-ask', 'shield', { title: m.code === 'new' ? T('The code does not run until you allow it.') : T('The code changed: it does not run until you allow it again.') }) : null,
      m.update ? btn(m.latest, () => modAct('install', { repo: m.repo }), 'primary sm', 'download', { disabled: off, title: why || T('Update') }) : null,
      Object.keys(m.settings).length ? btn('', () => modSettings(m), 'ghost sm icon', 'sliders', { title: T('Settings') }) : null,
      btn('', e => popMenu(e.currentTarget, [
        { label: T('Open folder'), ic: 'folder', fn: () => modAct('folder', { id: m.id }) },
        { label: T('Remove'), ic: 'trash', danger: true, disabled: off, fn: () => modRemove(m) }]), 'ghost sm icon', 'more', { title: T('More') })));
}

async function modCheck() {
  const r = await modAct('check');
  if (r && !r.mods.some(m => m.update)) toast(T('Everything is up to date.'), 'ok');
}

async function modToggle(m, box) {
  if (box.checked && (m.code === 'new' || m.code === 'changed') && !await modApprove(m)) { box.checked = false; return; }
  modAct('set', { id: m.id, on: box.checked });
}

async function modApprove(m) {
  const ok = await confirmBox(T('Allow the code of {0}?', m.name), T('It can read and change the files on your computer. Allow it only if you trust the author.'),
    { ok: T('Allow'), danger: true, detail: m.repo ? h('div', { class: 'muted small' }, 'github.com/' + m.repo) : null });
  return !!(ok && await modAct('approve', { id: m.id, digest: m.digest }));
}

async function modRemove(m) {
  if (await confirmBox(T('Remove {0}?', m.name), T('Your saves are kept.'), { ok: T('Remove'), danger: true })) modAct('remove', { id: m.id }, T('Removed.'));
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
  const w = modal({ title: m.name, foot: [btn(T('Cancel'), () => w.close(), 'ghost'), btn(T('Save'), save, 'primary')],
    body: h('div', null, Object.entries(m.settings).map(([k, s]) => h('div', { class: 'set-row' },
      h('div', null, h('div', { class: 'name' }, s.name), s.help ? h('div', { class: 'help' }, s.help) : null), h('div', { class: 'ctl' }, control(k, s))))) });
}

async function modDiscover() {
  const r = await act(() => api('/api/mods/discover')); if (!r) return;
  const off = MD.data.in_use || modBusy(MD.data.job), why = modLock(MD.data);
  const w = modal({ title: T('Mods on GitHub'), wide: true, body: r.entries.length ? h('div', null, h('div', { class: 'alert warning' }, icon('alert'), h('div', null, T('Anyone can publish a mod: OpenOrbit does not check them.'))), r.entries.map(x => h('div', { class: 'mod-row' },
    h('div', { class: 'mod-main' }, h('div', { class: 'mod-title' }, h('b', null, x.repo), h('span', { class: 'muted small' }, '★ ' + fmtN(x.stars))),
      x.description ? h('div', { class: 'mod-text small muted', title: x.description }, x.description) : null),
    x.installed ? badge(T('Installed'), 'ok') : btn(T('Install'), () => { w.close(); modAct('install', { repo: x.repo }); }, 'sm', 'download', { disabled: off, title: why }))))
    : h('div', { class: 'empty' }, icon('search'), h('div', null, T('Nothing published yet.'))) });
}
