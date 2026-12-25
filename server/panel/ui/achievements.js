/* Achievements page (in-game menus): every achievement of the client with the pilot's progress, to search, filter and sort, and the title above
   the ship. Rows from the game server (panel_channel.py /achievements), names, descriptions and icons the client's own (achievement_panel.py).
   A card shows only what is needed to choose; the exact numbers, rewards and notes are in its tooltip, all the levels in its window.
   After panel.js and saves.js (fmtShort): a classic script in the same global scope. The filters stay while the panel is open. */
'use strict';

const AC_REFRESH = 5000, AC_ICONS = 1000;
const AC = { data: null, sig: '', search: '', status: 'all', category: '', sort: 'default', open: true, els: null, pending: new Set(), tip: null, tipEl: null, tipTime: 0 };
const AC_STATUS = [['all', N('All')], ['progress', N('In progress')], ['new', N('Not started')], ['done', N('Completed')]];
const AC_SORT = [['default', N('Category')], ['progress', N('Closest to done')], ['recent', N('Recent')], ['points', N('Points')], ['name', N('Name')]];

const acStatus = r => r.level >= r.levels.length ? 'done' : r.level || r.score ? 'progress' : 'new';
const acLevel = r => r.levels[Math.min(r.level, r.levels.length - 1)];             // the level being worked on (all done: the last)
const acShare = r => acStatus(r) === 'done' ? 1 : Math.min(1, r.score / Math.max(1, acLevel(r).target));
const acPoints = (r, from, to) => r.levels.slice(from, to).reduce((n, x) => n + x.points, 0);
const acText = x => x.description.replace(/%COUNT%/g, fmtN(x.target)).replace(/%TIME%/g, x.time == null ? '?' : fmtN(x.time));
const acFold = s => s.toLocaleLowerCase(LOC()).normalize('NFD').replace(/\p{M}/gu, '');           // "épée" is found by "epee"
const acCategory = id => AC.data.categories.find(c => c.id === id)?.name || id;
const acBar = share => h('span', { class: 'ac-bar' }, h('span', { style: { width: share * 100 + '%' } }));

// ---- icons: an empty frame until the download is there, then the image in place (nothing else is redrawn)
const acImage = (name, size) => h('img', { src: '/achievement_icon/' + name, alt: '', loading: 'lazy', width: size, height: size });
const acIcon = (x, size) => h('span', { class: 'ac-icon', 'data-icon': AC.pending.has(x.icon) ? x.icon : null, style: { width: size + 'px', height: size + 'px' } },
  AC.pending.has(x.icon) ? null : acImage(x.icon, size));
function acIconState(v) {
  AC.pending = new Set(v.pending);
  document.querySelectorAll('.ac-icon[data-icon]').forEach(el => {
    if (!AC.pending.has(el.dataset.icon)) { el.append(acImage(el.dataset.icon, parseInt(el.style.width, 10))); el.removeAttribute('data-icon'); }
  });
  clearTimeout(acIconState.timer);
  if (v.loading && S.page === 'achievements') acIconState.timer = setTimeout(acIconTick, AC_ICONS);
}
async function acIconTick() {
  const first = [...document.querySelectorAll('.ac-icon[data-icon]')].filter(el => { const b = el.getBoundingClientRect(); return b.bottom > 0 && b.top < innerHeight; }).map(el => el.dataset.icon);
  try { acIconState(await api('/api/achievement_icons?first=' + encodeURIComponent(first.join(',')))); } catch (e) { /* the next refresh asks again */ }
}

// ---- tooltip (the item tooltip's look, panel.css .tooltip): on hover and on keyboard focus
const acTip = (el, build) => { el.classList.add('ac-tip'); el._tip = build; return el; };
function acTipClose() { clearTimeout(AC.tipTime); AC.tip?.remove(); AC.tip = AC.tipEl = null; }
function acTipOpen(e) {
  const el = e.target.closest?.('.ac-tip') || null;
  if (el === AC.tipEl) return;
  acTipClose();
  if (!el) return;
  AC.tipEl = el;
  AC.tipTime = setTimeout(() => {
    if (!el.isConnected) return;
    AC.tip = h('div', { class: 'tooltip ac-tooltip', role: 'tooltip' }, el._tip());
    document.body.append(AC.tip);
    const r = el.getBoundingClientRect(), t = AC.tip, below = r.bottom + 8 + t.offsetHeight < innerHeight;
    t.style.left = Math.max(8, Math.min(innerWidth - t.offsetWidth - 8, r.left)) + 'px';
    t.style.top = Math.max(8, below ? r.bottom + 8 : r.top - t.offsetHeight - 8) + 'px';
  }, 300);
}
document.addEventListener('mouseover', acTipOpen);
document.addEventListener('focusin', e => { if (e.target.matches?.(':focus-visible')) acTipOpen(e); });
for (const k of ['mousedown', 'scroll', 'focusout', 'keydown']) document.addEventListener(k, acTipClose, true);
const acRow = (name, value, cls = '') => value == null || value === '' ? null : h('div', { class: 'tip-row ' + cls }, h('span', null, name), h('b', null, value));

function acNote(r) {
  if (acStatus(r) === 'done' || r.state === 'open') return null;
  return r.state === 'event' ? T('Only progresses during its event.') : T('Not available in OpenOrbit yet.');
}
function acCardTip(r) {
  const x = acLevel(r), n = r.levels.length, done = acStatus(r) === 'done', note = acNote(r);
  return [h('div', { class: 'tip-head' }, h('div', null, h('b', null, x.name), h('div', { class: 'tip-kind' }, r.event || acCategory(r.category)))),
    h('div', { class: 'tip-description' }, acText(x)),
    h('div', { class: 'tip-block' },
      done || r.state === 'none' ? null : acRow(T('Progress'), fmtN(r.score) + ' / ' + fmtN(x.target) + ' · ' + Math.floor(acShare(r) * 100) + '%'),
      n > 1 ? acRow(T('Level'), r.level + ' / ' + n) : null,
      acRow(T('Points'), done ? fmtN(acPoints(r, 0)) : '+' + fmtN(x.points), 'bonus'), acRow(T('Pilot title'), x.title),
      acRow(T('Last progress'), r.date ? fmtWhen(r.date) : null)),
    note ? h('div', { class: 'ip-not' }, icon('info'), note) : null];
}
function acTotalTip() {
  const rows = AC.data.rows, sum = f => rows.reduce((n, r) => n + f(r), 0), of = (a, b) => fmtN(a) + ' / ' + fmtN(b);
  return h('div', { class: 'tip-block' }, acRow(T('Points'), of(sum(r => acPoints(r, 0, r.level)), sum(r => acPoints(r, 0)))),
    acRow(T('Achievements'), of(rows.filter(r => acStatus(r) === 'done').length, rows.length)), acRow(T('Levels'), of(sum(r => r.level), sum(r => r.levels.length))));
}

// ---- list
// rows that match everything but the status (the status buttons' counts), then those of the chosen status in the chosen order
function acMatch() {
  const words = acFold(AC.search).split(/\s+/).filter(Boolean);
  return AC.data.rows.filter(r => {
    if (AC.category && r.category !== AC.category) return false;
    if (AC.open && r.state !== 'open' && acStatus(r) !== 'done') return false;
    const text = words.length ? acFold([acCategory(r.category), r.event || '', ...r.levels.flatMap(x => [x.name, acText(x), x.title || ''])].join(' ')) : '';
    return words.every(w => text.includes(w));
  });
}
function acSorted(rows) {
  const name = r => acLevel(r).name, byName = (a, b) => name(a).localeCompare(name(b), LOC()), left = r => acPoints(r, r.level), by = {
    default: () => 0,                                                                 // as the panel sends them: by category
    progress: (a, b) => (acStatus(a) === 'done') - (acStatus(b) === 'done') || acShare(b) - acShare(a) || byName(a, b),
    recent: (a, b) => (b.date || '').localeCompare(a.date || '') || byName(a, b),
    points: (a, b) => left(b) - left(a) || byName(a, b), name: byName };
  return [...rows].sort(by[AC.sort]);
}
function acCard(r) {
  const x = acLevel(r), n = r.levels.length, st = acStatus(r);
  return acTip(h('button', { class: 'ac-card ' + st + (acNote(r) ? ' off' : ''), type: 'button', onclick: () => acOpen(r.id) }, acIcon(x, 44),
    h('span', { class: 'ac-body' },
      h('span', { class: 'ac-head' }, h('b', null, x.name), st === 'done' ? icon('check') : n > 1 && r.level ? h('small', null, r.level + '/' + n) : null),
      h('span', { class: 'ac-text' }, acText(x)),
      st === 'progress' && r.state !== 'none' ? h('span', { class: 'ac-progress' }, acBar(acShare(r)), h('small', null, fmtShort(r.score) + ' / ' + fmtShort(x.target))) : null)),
    () => acCardTip(r));
}
function acList() {
  acTipClose();
  const match = acMatch(), rows = acSorted(match.filter(r => AC.status === 'all' || acStatus(r) === AC.status));
  AC.els.status.replaceChildren(...AC_STATUS.map(([k, name]) => h('button', { class: k === AC.status ? 'on info' : '', type: 'button',
    title: fmtN(k === 'all' ? match.length : match.filter(r => acStatus(r) === k).length), onclick: () => { AC.status = k; acList(); } }, T(name))));
  const grid = list => h('div', { class: 'ac-list' }, list.map(acCard));
  AC.els.list.replaceChildren(...!rows.length ? [h('div', { class: 'empty' }, h('p', null, T('Nothing matches.')), btn(T('Clear filters'), acClear, 'sm'))]
    : AC.sort !== 'default' ? [grid(rows)] : AC.data.categories.map(c => [c, rows.filter(r => r.category === c.id)]).filter(([, list]) => list.length)
      .map(([c, list]) => h('section', null, h('h2', { class: 'ac-group' }, c.name, h('small', null, list.filter(r => acStatus(r) === 'done').length + ' / ' + list.length)), grid(list))));
}
function acClear() {
  Object.assign(AC, { search: '', status: 'all', category: '', open: false });
  acFrame();
}

function acOpen(id) {
  acTipClose();
  const r = AC.data.rows.find(x => x.id === id), note = acNote(r);
  const m = modal({ title: acLevel(r).name, sub: r.event || acCategory(r.category),
    body: [note ? h('div', { class: 'ip-not' }, icon('info'), note) : null,
      h('div', { class: 'ac-levels' }, r.levels.map((x, i) => h('div', { class: 'ac-level' + (i < r.level ? ' done' : i > r.level ? ' later' : '') }, acIcon(x, 40),
        h('div', { class: 'ac-body' }, h('b', null, x.name), h('span', { class: 'ac-text' }, acText(x)),
          i === r.level && r.score && r.state !== 'none' ? h('span', { class: 'ac-progress' }, acBar(acShare(r)), h('small', null, fmtN(r.score) + ' / ' + fmtN(x.target))) : null),
        x.title ? h('span', { class: 'badge orange', title: x.title }, T('Pilot title')) : null,
        h('span', { class: 'ac-points', title: T('Points') }, i < r.level ? icon('check') : null, '+' + fmtN(x.points)))))],
    foot: [btn(T('Close'), () => m.close(), 'ghost')] });
}

// ---- top bar: points and title
async function acTitle(key) {
  const r = await act(() => api('/api/game/achievements/title', { title: key || null }));
  if (r?.done) AC.data.title = key || null;
  else if (r) toast(T('You do not have this title.'), 'err');
  acTop();
}
function acTop() {
  AC.els.points.textContent = fmtN(AC.data.rows.reduce((n, r) => n + acPoints(r, 0, r.level), 0));
  const titles = [...AC.data.titles].sort((a, b) => a.name.localeCompare(b.name, LOC())), sig = JSON.stringify([titles, AC.data.title]);
  if (AC.els.title.dataset.sig === sig && AC.els.title.value === (AC.data.title || '')) return;                       // an open list is not rebuilt
  AC.els.title.dataset.sig = sig;
  AC.els.title.replaceChildren(h('option', { value: '' }, T('No pilot title')), ...titles.map(t => h('option', { value: t.key }, t.name)));
  AC.els.title.value = AC.data.title || '';
  AC.els.title.disabled = !titles.length;
}

function acFrame() {
  const choice = (label, value, options, on) => h('select', { class: 'input', title: label, 'aria-label': label, onchange: e => { on(e.target.value); acList(); } },
    options.map(([k, name]) => h('option', { value: k, selected: k === value }, name)));
  AC.els = { points: h('b'), title: h('select', { class: 'input ac-title', title: T('Title above your ship'), 'aria-label': T('Title above your ship'), onchange: e => acTitle(e.target.value) }),
    status: h('div', { class: 'seg' }), list: h('div', { class: 'ac-groups' }) };
  $('#content').replaceChildren(h('div', { class: 'stack' },
    gameHeader(AC.data, 'achievements', acTip(h('span', { class: 'pill', tabindex: 0 }, icon('star'), AC.els.points), acTotalTip), AC.els.title),
    h('div', { class: 'ac-filters' },
      h('input', { class: 'input', type: 'search', placeholder: T('Search…'), 'aria-label': T('Search…'), value: AC.search, oninput: e => { AC.search = e.target.value; acList(); } }),
      choice(T('Category'), AC.category, [['', T('All categories')], ...AC.data.categories.map(c => [c.id, c.name])], v => { AC.category = v; }),
      choice(T('Sort'), AC.sort, AC_SORT.map(([k, name]) => [k, T('Sort') + ': ' + T(name)]), v => { AC.sort = v; }),
      AC.els.status,
      h('label', { class: 'ac-switch', title: T('Hides closed events and what OpenOrbit cannot count yet.') },
        h('span', { class: 'switch' }, h('input', { type: 'checkbox', checked: AC.open, onchange: e => { AC.open = e.target.checked; acList(); } }), h('span')), T('Available now'))),
    AC.els.list));
  acTop();
  acList();
}

// the icon state changes with every download: not part of what a redraw depends on
function acTake(d) {
  const { icons, ...rest } = d, sig = JSON.stringify(rest), changed = sig !== AC.sig;
  AC.data = rest; AC.sig = sig;
  acIconState(icons);
  return changed;
}
async function renderAchievements() {
  let d;
  try { d = await api('/api/game/achievements'); } catch (e) { return gameError(e, 'achievements'); }
  if (S.page !== 'achievements') return;
  acTake(d);
  acFrame();
  S.timers.forEach(clearInterval);
  S.timers = [setInterval(acTick, AC_REFRESH)];
}
// quiet refresh while playing: the filters, the search box and the scroll position stay, nothing is redrawn when nothing changed
async function acTick() {
  if (acTick.busy || document.hidden) return;
  acTick.busy = true;
  try {
    const d = await api('/api/game/achievements');
    if (S.page === 'achievements' && acTake(d)) { acTop(); acList(); }
  } catch (e) { /* the game is closing: the status poll leaves the page */ } finally { acTick.busy = false; }
}
