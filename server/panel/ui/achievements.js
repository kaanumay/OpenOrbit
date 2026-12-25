/* Achievements page (in-game menus): every achievement of the client with the pilot's progress, to search, filter and sort, and the title above
   the ship. Rows from the game server (panel_channel.py /achievements), names, descriptions and icons the client's own (achievement_panel.py).
   After panel.js: a classic script in the same global scope. The list refreshes by itself; the filters stay while the panel is open. */
'use strict';

const AC_REFRESH = 5000;
const AC = { data: null, sig: '', search: '', status: 'all', category: '', sort: 'default', open: true, els: null };
const AC_STATUS = [['all', N('All')], ['progress', N('In progress')], ['new', N('Not started')], ['done', N('Completed')]];
const AC_SORT = [['default', N('By category')], ['progress', N('Closest to the next level')], ['recent', N('Latest progress')], ['points', N('Most points left')], ['name', N('Name')]];

const acStatus = r => r.level >= r.levels.length ? 'done' : r.level || r.score ? 'progress' : 'new';
const acLevel = r => r.levels[Math.min(r.level, r.levels.length - 1)];             // the level being worked on (all done: the last)
const acShare = r => acStatus(r) === 'done' ? 1 : Math.min(1, r.score / Math.max(1, acLevel(r).target));
const acPoints = (r, from, to) => r.levels.slice(from, to).reduce((n, x) => n + x.points, 0);
const acText = x => x.description.replace(/%COUNT%/g, fmtN(x.target)).replace(/%TIME%/g, x.time == null ? '?' : fmtN(x.time));
const acFold = s => s.toLocaleLowerCase(LOC()).normalize('NFD').replace(/\p{M}/gu, '');           // "épée" is found by "epee"
const acCategory = id => AC.data.categories.find(c => c.id === id)?.name || id;

function acIcon(x, size) {
  return h('span', { class: 'ac-icon', style: { width: size + 'px', height: size + 'px' } },
    x.icon ? h('img', { src: '/achievement_icon/' + x.icon, alt: '', loading: 'lazy', width: size, height: size }) : icon('award'));   // null: still downloading
}

// rows that match everything but the status (the status buttons count them), then those of the chosen status in the chosen order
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
  const order = AC.data.categories.map(c => c.id), name = r => acLevel(r).name, byName = (a, b) => name(a).localeCompare(name(b), LOC());
  const left = r => acPoints(r, r.level), by = {
    default: (a, b) => order.indexOf(a.category) - order.indexOf(b.category),                    // within a category the client's own order
    progress: (a, b) => (acStatus(a) === 'done') - (acStatus(b) === 'done') || acShare(b) - acShare(a) || byName(a, b),
    recent: (a, b) => (b.date || '').localeCompare(a.date || '') || byName(a, b),
    points: (a, b) => left(b) - left(a) || byName(a, b), name: byName };
  return [...rows].sort(by[AC.sort]);
}

function acProgress(r) {
  const done = acStatus(r) === 'done', x = acLevel(r);
  if (r.state === 'none' && !done) return null;                                      // nothing on this server counts it
  return h('div', { class: 'ac-progress' }, h('div', { class: 'sk-bar' }, h('span', { style: { width: acShare(r) * 100 + '%' } })),
    h('span', { class: 'ac-count' }, done ? T('Completed') : fmtN(r.score) + ' / ' + fmtN(x.target)));
}
const acStateBadge = r => acStatus(r) === 'done' || r.state === 'open' ? null : r.state === 'event'
  ? h('span', { class: 'badge orange', title: T('It only progresses while its event is running.') }, T('Event closed'))
  : h('span', { class: 'badge', title: T('Nothing in OpenOrbit advances this achievement yet.') }, T('Not available'));

function acCard(r) {
  const x = acLevel(r), n = r.levels.length;
  return h('button', { class: 'ac-card ' + acStatus(r), type: 'button', onclick: () => acOpen(r.id) }, acIcon(x, 56),
    h('span', { class: 'ac-body' },
      h('span', { class: 'ac-head' }, h('b', null, x.name), h('span', { class: 'ac-points' }, T('{0} pts', fmtN(x.points)))),
      h('span', { class: 'ac-text' }, acText(x)), acProgress(r),
      h('span', { class: 'ac-foot' }, h('span', { class: 'dim small' }, r.event || acCategory(r.category)), acStateBadge(r),
        n > 1 ? h('span', { class: 'ac-pips', title: T('Level {0} of {1}', r.level, n) }, r.levels.map((_, i) => h('i', { class: i < r.level ? 'on' : null }))) : null)));
}

function acOpen(id) {
  const r = AC.data.rows.find(x => x.id === id);
  const m = modal({ title: acLevel(r).name, sub: [acCategory(r.category), r.event, r.date ? T('Last progress: {0}', fmtWhen(r.date)) : null].filter(Boolean).join(' · '), wide: true,
    body: [acStateBadge(r), h('div', { class: 'ac-levels' }, r.levels.map((x, i) => h('div', { class: 'ac-level' + (i < r.level ? ' on' : '') }, acIcon(x, 48),
      h('div', { class: 'grow' }, h('b', null, x.name), h('div', { class: 'muted small' }, acText(x)), i === r.level ? acProgress(r) : null,
        x.title ? h('div', { class: 'ac-title small' }, icon('award'), T('Title: {0}', x.title)) : null),
      h('span', { class: 'ac-points' }, T('{0} pts', fmtN(x.points))), i < r.level ? icon('check') : null)))],
    foot: [btn(T('Close'), () => m.close(), 'ghost')] });
}

async function acTitle(key) {
  const r = await act(() => api('/api/game/achievements/title', { title: key || null }));
  if (r?.done) { AC.data.title = key || null; toast(key ? T('Title shown above your ship: {0}', AC.data.titles.find(t => t.key === key)?.name || key) : T('Title removed.'), 'ok'); }
  else if (r) toast(T('You do not have this title.'), 'err');
  acSummary();
}

function acSummary() {
  const rows = AC.data.rows, sum = f => rows.reduce((n, r) => n + f(r), 0), stat = (label, a, b) => h('div', { class: 'ac-stat' }, h('div', { class: 'lbl' }, label),
    h('div', null, h('b', null, fmtN(a)), h('span', { class: 'dim' }, ' / ' + fmtN(b))), h('div', { class: 'sk-bar' }, h('span', { style: { width: 100 * a / Math.max(1, b) + '%' } })));
  AC.els.stats.replaceChildren(stat(T('Achievement points'), sum(r => acPoints(r, 0, r.level)), sum(r => acPoints(r, 0))),
    stat(T('Achievements completed'), sum(r => acStatus(r) === 'done'), rows.length), stat(T('Levels completed'), sum(r => r.level), sum(r => r.levels.length)));
  const titles = [...AC.data.titles].sort((a, b) => a.name.localeCompare(b.name, LOC()));
  const sig = JSON.stringify([titles, AC.data.title]);
  if (AC.els.title.dataset.sig === sig && AC.els.title.value === (AC.data.title || '')) return;                       // an open list is not rebuilt
  AC.els.title.dataset.sig = sig;
  AC.els.title.replaceChildren(h('option', { value: '' }, T('No title')), ...titles.map(t => h('option', { value: t.key }, t.name)));
  AC.els.title.value = AC.data.title || '';
  AC.els.title.disabled = !titles.length;
}

function acList() {
  const match = acMatch(), rows = acSorted(match.filter(r => AC.status === 'all' || acStatus(r) === AC.status));
  AC.els.status.replaceChildren(...AC_STATUS.map(([k, name]) => h('button', { class: k === AC.status ? 'on info' : '', type: 'button', onclick: () => { AC.status = k; acList(); } },
    T(name), ' ', h('span', { class: 'dim' }, fmtN(k === 'all' ? match.length : match.filter(r => acStatus(r) === k).length)))));
  AC.els.found.textContent = T('{0} of {1} achievements', fmtN(rows.length), fmtN(AC.data.rows.length));
  AC.els.list.replaceChildren(...rows.map(acCard));
  if (!rows.length) AC.els.list.append(h('div', { class: 'empty' }, icon('search'), h('p', null, T('No achievement matches these filters.')), btn(T('Clear filters'), acClear, 'sm')));
}
function acClear() {
  Object.assign(AC, { search: '', status: 'all', category: '', open: false });
  acFrame();
}

function acFrame() {
  const choice = (value, options, on) => h('select', { class: 'input', onchange: e => { on(e.target.value); acList(); } },
    options.map(([k, name]) => h('option', { value: k, selected: k === value }, name)));
  AC.els = { stats: h('div', { class: 'ac-stats' }), title: h('select', { class: 'input', onchange: e => acTitle(e.target.value) }),
    status: h('div', { class: 'seg' }), found: h('span', { class: 'dim small' }), list: h('div', { class: 'ac-list' }) };
  const search = h('input', { class: 'input', type: 'search', placeholder: T('Search by name, description or title…'), value: AC.search, oninput: e => { AC.search = e.target.value; acList(); } });
  $('#content').replaceChildren(h('div', { class: 'stack' },
    gameHeader(AC.data, 'achievements', btn(null, () => renderAchievements(), 'icon', 'refresh', { title: T('Refresh') })),
    h('div', { class: 'card ac-summary' }, AC.els.stats, field(T('Title above your ship'), AC.els.title)),
    h('div', { class: 'card ac-filters' },
      h('div', { class: 'ac-row' }, search,
        choice(AC.category, [['', T('All categories')], ...AC.data.categories.map(c => [c.id, c.name])], v => { AC.category = v; }),
        choice(AC.sort, AC_SORT.map(([k, name]) => [k, T(name)]), v => { AC.sort = v; })),
      h('div', { class: 'row between wrap', style: { gap: '10px' } }, AC.els.status,
        h('label', { class: 'row', style: { gap: '8px', cursor: 'pointer' }, title: T('Hides achievements of closed events and those nothing in OpenOrbit advances yet. Completed ones always show.') },
          h('span', { class: 'switch' }, h('input', { type: 'checkbox', checked: AC.open, onchange: e => { AC.open = e.target.checked; acList(); } }), h('span')), T('Only those you can progress now')),
        AC.els.found)),
    AC.els.list));
  acSummary();
  acList();
}

async function renderAchievements() {
  let d;
  try { d = await api('/api/game/achievements'); } catch (e) { return gameError(e, 'achievements'); }
  if (S.page !== 'achievements') return;
  AC.data = d; AC.sig = JSON.stringify(d);
  acFrame();
  S.timers.forEach(clearInterval);
  S.timers = [setInterval(acTick, AC_REFRESH)];
}
// quiet refresh while playing: the filters, the search box and the scroll position stay, nothing is redrawn when nothing changed
async function acTick() {
  if (acTick.busy || document.hidden) return;
  acTick.busy = true;
  try {
    const d = await api('/api/game/achievements'), sig = JSON.stringify(d);
    if (S.page !== 'achievements' || sig === AC.sig) return;
    AC.data = d; AC.sig = sig;
    acSummary(); acList();
  } catch (e) { /* the game is closing: the status poll leaves the page */ } finally { acTick.busy = false; }
}
