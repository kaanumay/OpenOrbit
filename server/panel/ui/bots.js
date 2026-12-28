/* OpenOrbit panel — Bots (bots.py, /api/bot...; belgeler/BOTLAR.md). Uses panel.js's helpers.
   Bot pack: bots generated once when the roster is created (name, company, personality) and their settings. A pack is assigned to a world; when the player
   enters the game in that world the bots come into play. Modes: Simple (wander the maps, do not change maps), Normal (develop like a real player,
   make decisions, social), Advanced (Normal + local language model: chat and decisions).
   Views: library (pack cards), wizard (name and world -> mode -> settings), editor (tabs). Changes are saved
   automatically. */
'use strict';

Object.assign(ICONS, {
  bot: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 8V4"/><circle cx="12" cy="3" r="1"/><circle cx="9" cy="13" r="1.3"/><circle cx="15" cy="13" r="1.3"/><path d="M9 17h6"/>',
  brain: '<path d="M9 4a3 3 0 0 0-3 3v.5A3 3 0 0 0 4 10.5 3 3 0 0 0 5 13a3 3 0 0 0 1 5 3 3 0 0 0 6 1V5a2 2 0 0 0-3-1z"/><path d="M15 4a3 3 0 0 1 3 3v.5a3 3 0 0 1 2 3 3 3 0 0 1-1 2.5 3 3 0 0 1-1 5 3 3 0 0 1-6 1"/>',
  chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  up: '<path d="M12 19V5"/><path d="M6 11l6-6 6 6"/>',
  down: '<path d="M12 5v14"/><path d="M6 13l6 6 6-6"/>',
  list: '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
});

const BT = { entries: null, pid: null, d: null, tab: 'general', timer: null, pending: {}, pendingId: null };
const BT_MODES = {
  simple: { name: N('Simple'), ic: 'bot', summary: N('Bots that wander the maps like NPCs without changing maps. They kill aliens; enemy bots attack or flee depending on strength when they see you.') },
  normal: { name: N('Normal'), ic: 'users', summary: N('Like a real player: starts at the base, does quests, grinds, buys ships and lasers, does PvP, founds a clan, makes friends, chats. Each bot has its own personality and decisions.') },
  advanced: { name: N('Advanced'), ic: 'brain', summary: N('Normal mode plus a language model (built-in Qwen3 4B, OpenAI, Claude, Gemini or your own local LLM): bots really talk with you and with each other, think over your requests and decide, and answer calls for help.') },
};
const BT_ARCHETYPE = { grinder: N('PvE grinder'), hunter: N('PvP hunter'), social: N('Social'), trader: N('Trader'), quester: N('Quester'), casual: N('Relaxed'), leader: N('Leader') };
const BT_TARGET = { grinding: N('Farming aliens'), quest: N('Doing quests'), pvp: N('Hunting PvP'), shopping: N('Shopping'), resting: N('Resting'),
  exploring: N('Exploring'), group: N('In a group'), assist: N('Going to help'), simple: N('Farming aliens'), selling: N('Selling cargo'),
  mod: N('In a mode'), gate: N('In a galaxy gate'), duel: N('Dueling'), pass: N('Doing pass quests') };
const BT_PERMS = {
  shop: [N('Shop'), N('They buy ships, lasers, generators and drones with credits and uridium.')],
  quest: [N('Quests'), N('They complete the quest chain.')],
  pvp: [N('PvP'), N('Bots fight each other.')],
  attack_player: [N('Attack you'), N('Bots of the enemy company may attack when they see you.')],
  chat: [N('Chat'), N('They write in global, company, clan and group chat, and reply to whispers.')],
  clan: [N('Joining clans'), N('They apply to clans that match their personalities (yours too).')],
  clan_found: [N('Founding clans'), N('Bots with a leader spirit and plenty of money found clans and evaluate applications.')],
  friend: [N('Friendship'), N('They consider friend requests and send requests to people they have played with.')],
  group: [N('Group'), N('They can accept group invites and follow the leader in the group.')],
  auction: [N('Auction'), N('They bid in auctions and compete with you.')],
  assist: [N('Calls for help'), N('Some bots come to a call for help in chat (e.g. "2-4 help").')],
  cargo: [N('Cargo and ore selling'), N("They collect aliens' cargo boxes; when the cargo is full they return to their own station (X-1, X-8) and sell the ore.")],
  rocket: [N('Rockets'), N("They buy rockets and fire them in combat (from R-310 to PLT-3030, depending on their money).")],
  custom_ammunition: [N('Special ammo'), N("They use x2/x3 (MCB-25/50) on tough aliens and RSB-75 in PvP, bought with uridium. If off, LCB-10 only.")],
  extras: [N("CPUs and extras"), N("They buy and use repair bots, the rocket CPU, cargo CPU, HM-7, jump and cloaking CPUs, Insta-Shield and Smart Bomb.")],
  mine: [N('Mines'), N('Aggressive bots buy mines and drop them behind them when fleeing from you.')],
  lab: [N('Refining and lab'), N('They refine ore from their cargo and load it into their lasers, rockets and shields (Prometid, Duranium, Promerium, Seprom).')],
  skylab: [N('Skylab'), N('They build and upgrade a Skylab; they transport its ore to their ship and sell it or use it in the lab.')],
  technology: [N('Tech items'), N("They build tech items in the Assembly (Backup Shields, Battle Repair Bot, Chain Impulse, Energy Leech, Precision Targeter) and use them in combat.")],
  booty: [N('Booty boxes'), N('They open the key-locked boxes on the map with keys; for green boxes they buy a key with uridium if it is worth it.')],
  assembly: [N('Assembly'), N("They use the resources collected from aliens to build keys, items and ammo in the Assembly.")],
  gate: [N('Galaxy Gates'), N('They collect parts at the generator with gate energy (or uridium), build the gate and run it once they are strong enough.')],
  event: [N("Events and passes"), N('They take part in events (event aliens, boxes and currency) and progress the Battle Pass and Season Pass to collect rewards.')],
  clan_diplomacy: [N('Clan diplomacy'), N("Bot clan leaders propose alliances, non-aggression pacts, wars and peace, and answer incoming requests (including your clan's). They don't attack allies and prioritise members of clans they are at war with.")],
  clan_cbs: [N('Clan battle stations'), N('Bot clans build, upgrade and defend Clan Battle Stations with their treasury; they race you and each other for the free asteroids. While on, there are no fake rival clans.')],
  clan_order: [N('Clan orders'), N('You give the bots in your clan orders in clan chat: "everyone farm", "3 of you go to 4-4", "defend our base", "come help me", "get lf-3", "use goliath", "full shield", "stop". They obey according to their loyalty.')],
  gate_filler: [N('Gate fillers'), N('When you write "need fillers for hades" in chat, bots with a high enough level say "inv me". Bots in your group enter the Galaxy Gate, Hades, LoW or QZ with you and you clear the waves together.')],
  abilities: [N('Ship abilities'), N('Bots flying a ship with abilities use them: they repair themselves and their teammates (you too when you are on their side), shield, cloak, weaken and slow their targets.')],
  modes: [N('Event and PvE modes'), N('Event gates, Voyagers, Trinity, Astral, Black Light, LoW, Vortex, Mimesis, World Boss, Apotheosis, Labyrinth; Dispatch and Galaxy Trek. They enter the modes they can handle and are rewarded for how far they get.')],
  box_stealing: [N('Cargo stealing'), N("Rude bots now and then collect someone else's cargo box (yours too); if it belongs to their own company they lose honor.")],
};
const BT_CLASS_NAME = s => ({ '4-X': '4-1…4-4', '5-X': '5-1…5-3', BL: 'BL-1…BL-3' })[s] || s;
const btFill = (el, ...k) => el.replaceChildren(...k.flat(Infinity).filter(x => x != null && x !== false));
const btCompany = ['MMO', 'EIC', 'VRU'];
function btArt(name, backup, cls = 'bt-art') {         // if the image has not arrived (Orders.md), an existing image
  const im = art(name, cls);
  im.onerror = () => { im.onerror = null; im.src = 'images/' + backup + '.webp'; };
  return im;
}
const btWorldName = id => (BT.entries?.worlds || []).find(w => w.id === id)?.name || T('Unassigned');

// ------------------------------------------------------------------ entry point
async function renderBots() {
  await btFlush();
  const r = await act(() => api('/api/bots')); if (!r || S.page !== 'bots') return;
  BT.entries = r;
  if (BT.pid && !r.entries.some(p => p.id === BT.pid)) BT.pid = null;
  if (!BT.pid) return btLibrary();
  btEditor();
}
function btOpen(pid, tab) { BT.pid = pid; BT.tab = tab || 'general'; renderBots(); }

function btCompanyBar(f) {
  const top = f.reduce((a, b) => a + b, 0) || 1;
  return h('div', { class: 'bt-companies', title: btCompany.map((x, i) => x + ' ' + f[i]).join(' · ') },
    f.map((n, i) => h('i', { class: btCompany[i].toLowerCase(), style: { width: (100 * n / top) + '%' } })));
}

// ================================================================== LIBRARY
function btLibrary() {
  const r = BT.entries;
  const broken = p => h('div', { class: 'bt-card' },        // a pack file damaged by hand (bots.entries): it can only be deleted
    h('div', { class: 'bt-card-top' }, h('div', null, h('b', null, p.name), h('div', null, badge(T('CORRUPT'), 'err')))),
    h('div', { class: 'bt-card-body' }, h('div', { class: 'small muted' }, T("This pack file is damaged and can't be opened; you can delete it."))),
    h('div', { class: 'bt-card-bottom' }, btn(T('Delete'), () => btDeletePack(p), 'sm ghost', 'trash')));
  const card = p => p.corrupt ? broken(p) : h('div', { class: 'bt-card', onclick: e => { if (!e.target.closest('button')) btOpen(p.id); } },
    h('div', { class: 'bt-card-top k-' + p.mode }, btArt('bot_mode_' + p.mode, 'drone_editor', 'bt-card-art'),
      h('div', null, h('b', null, p.name), h('div', { class: 'small muted' }, T(BT_MODES[p.mode].name) + ' · ' + T('{0} bots', p.count)))),
    h('div', { class: 'bt-card-body' },
      h('div', { class: 'row wrap', style: { gap: '6px' } }, p.world ? badge([icon('globe'), btWorldName(p.world)], 'info') : badge(T('Not assigned to a world'), 'warn'),
        p.mode !== 'simple' ? badge(p.progression === 'jumpstart' ? 'Jumpstart' : 'Progressive', '') : null),
      btCompanyBar(p.companies),
      h('div', { class: 'small muted' }, p.level_avg != null ? T('Average level {0} · highest {1}', p.level_avg, p.level_max)
        : T('Not played yet: bots start on first login.')),
      p.description ? h('div', { class: 'small ellipsis' }, p.description) : null),
    h('div', { class: 'bt-card-bottom' }, btn(T('Open'), () => btOpen(p.id), 'sm primary', 'edit'),
      btn('', ev => btPackMenu(ev.currentTarget, p), 'sm ghost icon', 'more', { title: T('More') })));
  btFill($('#content'), h('div', { class: 'stack' },
    h('div', { class: 'card bt-intro' }, btArt('bot_login', 'drone_welcome', 'bt-intro-art'),
      h('div', null, h('h2', null, icon('bot'), T('Bots')),
        h('p', { class: 'desc' }, T("Create a bot pack and assign it to a world: while you play in that world, the bots are on the maps like real players. The roster is generated once; you meet the same bots every time you log in, and they keep progressing even when you're away.")),
        h('div', { class: 'row wrap' }, btn(T('New bot pack'), () => btWizard(), 'primary', 'plus')))),
    h('div', { class: 'bt-grid' }, r.entries.map(card), h('button', { class: 'bt-card new', onclick: () => btWizard() }, icon('plus'), h('span', null, T('New bot pack'))))));
}

function btPackMenu(anchor, p) {
  popMenu(anchor, [
    { label: T('Open'), ic: 'edit', fn: () => btOpen(p.id) },
    { label: T('Assign to world'), ic: 'globe', fn: () => btAssignMenu(anchor, p) },
    { label: T('Rename'), ic: 'edit', fn: async () => {
      const name = await promptBox(T('Rename'), T('Pack name'), p.name); if (name == null) return;
      if (await act(() => api('/api/bot/update', { id: p.id, name }), T('Saved.'))) renderBots(); } },
    '-',
    { label: T('Delete'), ic: 'trash', danger: true, fn: () => btDeletePack(p) },
  ]);
}
async function btDeletePack(p) {
  if (!await confirmBox(T('Delete "{0}"?', p.name), T("The pack and the bots' progress are deleted (kept in the save/bots/_trash folder)."), { ok: T('Delete'), danger: true })) return;
  const x = await act(() => api('/api/bot/delete', { id: p.id }), T('Bot pack deleted.')); if (x) { BT.entries = x; if (BT.pid === p.id) BT.pid = null; renderBots(); }
}

function btAssignMenu(anchor, p) {
  const items = BT.entries.worlds.map(w => ({ label: w.name + (p.world === w.id ? '  ✓' : ''), ic: p.world === w.id ? 'check' : 'globe',
    fn: () => btAssign(p, w.id) }));
  items.push('-', { label: T('Remove assignment'), ic: 'x', fn: () => btAssign(p, null), disabled: !p.world });
  popMenu(anchor, items);
}
async function btAssign(p, did) {
  const old = did && BT.entries.entries.find(x => x.world === did && x.id !== p.id);
  if (old && !await confirmBox(T("Change the world's pack?"), T('The world "{0}" currently has the pack "{1}"; that pack will be left unassigned.', btWorldName(did), old.name))) return;
  const x = await act(() => api('/api/bot/assign', { id: p.id, world: did }), did ? T('"{0}" is now in the world "{1}".', p.name, btWorldName(did)) : T('Assignment removed.'));
  if (x) { BT.entries = x; renderBots(); }
}

// ================================================================== WIZARD
function btWizard() {
  const r = BT.entries;
  const w = { name: '', description: '', world: (r.worlds.find(d => !r.entries.some(p => p.world === d.id)) || r.worlds[0] || {}).id || null, mode: 'normal',
    progression: 'progressive', count: 80, lang: 'mixed', name_lang: 'mixed', name_source: 'production', company_distribution: [1, 1, 1], special: '', settings: { jumpstart_hours: 60, simple_power: 1, simple_friendly: 0.5,
      simple_maps: { 'X-1': 2, 'X-2': 2, 'X-3': 2, 'X-4': 2, '4-X': 3, 'X-5': 1, 'X-6': 1, 'X-7': 1, 'X-8': 1, '4-5': 2, '5-X': 4, BL: 8 } } };
  let step = 0;
  const body = h('div', { class: 'stack', style: { gap: '14px' } });
  const footer = h('div', { class: 'row', style: { gap: '8px', justifyContent: 'flex-end', width: '100%' } });
  const m = modal({ title: T('New bot pack'), wide: true, body: body, foot: footer });
  const steps = [T('Name and world'), T('Mode'), T('Settings')];
  function render() {
    const parent = h('div', { class: 'bt-steps' }, steps.map((a, i) => h('span', { class: i === step ? 'on' : i < step ? 'done' : '' }, h('b', null, i + 1), a)));
    btFill(body, parent, [btStep1, btStep2, btStep3][step](w, render));
    btFill(footer, btn(T('Cancel'), () => m.close(), 'ghost'), h('span', { class: 'spacer' }),
      step ? btn(T('Back'), () => { step--; render(); }, 'ghost', 'arrowL') : null,
      step < 2 ? btn(T('Next'), () => {
        if (step === 0 && !w.name.trim()) return toast(T('Give the bot pack a name.'), 'err');
        step++; render();
      }, 'primary') : btn(T('Create'), async () => {
        const x = await act(() => api('/api/bot/create', w), T('Bot pack created: {0}', w.name.trim()));
        if (!x) return;
        m.close(); BT.entries = x; btOpen(x.new, w.mode === 'advanced' ? 'advanced' : 'roster');
      }, 'primary', 'check'));
  }
  render();
}

function btStep1(w) {
  const r = BT.entries;
  const name = h('input', { class: 'input', value: w.name, placeholder: T('e.g. Crowded Server, Hunters'), maxlength: 40, oninput: e => { w.name = e.target.value; } });
  const is_open = h('textarea', { class: 'input', rows: 2, maxlength: 240, placeholder: T('What kind of server is this pack? (optional)'), oninput: e => { w.description = e.target.value; } }, w.description);
  const world = h('select', { class: 'input', onchange: e => { w.world = e.target.value || null; } },
    r.worlds.map(d => {
      const p = r.entries.find(x => x.world === d.id);
      return h('option', { value: d.id, selected: w.world === d.id }, d.name + (p ? ' — ' + T('Currently: {0}', p.name) : ''));
    }), h('option', { value: '', selected: !w.world }, T('No assignment for now')));
  return h('div', { class: 'stack', style: { gap: '14px' } }, field(T('Name'), name), field(T('Description'), is_open),
    field(T('World to run in'), world, h('div', { class: 'small muted' }, T('When a player enters the game in this world, the pack kicks in. A world can have only one pack.'))));
}

function btStep2(w, render) {
  const card = k => h('button', { type: 'button', class: 'bt-mode' + (w.mode === k ? ' on' : ''), onclick: () => { w.mode = k; render(); } },
    btArt('bot_mode_' + k, 'drone_editor', 'bt-mode-art'), h('b', null, icon(BT_MODES[k].ic), T(BT_MODES[k].name)), h('div', { class: 'small' }, T(BT_MODES[k].summary)));
  return h('div', { class: 'stack', style: { gap: '12px' } }, h('div', { class: 'bt-modes' }, ['simple', 'normal', 'advanced'].map(card)),
    w.mode === 'advanced' ? btLlmWarning(true) : null);
}

function btLlmWarning(wizard = false) {
  return h('div', { class: 'alert warning' }, icon('alert'), h('div', null,
    h('b', null, T('Advanced mode can put a heavy load on your computer.')),
    h('div', null, T("The bots' chat and decisions come from the Qwen3 4B (Q4_K_M) language model running on your computer: about 2.5 GB download, 4 GB of free memory and a powerful CPU or graphics card required. The game may slow down on weak computers.")),
    h('div', { style: { marginTop: '6px' } }, T("If your computer can't handle it, pick a provider like OpenAI, Claude, Gemini or DeepSeek with your API key, or your own local LLM server (Ollama, LM Studio), on the Advanced tab; bots can then also speak their own languages.")),
    h('div', { style: { marginTop: '6px' } }, T("If your computer can't handle it, Normal mode still gives a very advanced bot experience: bots still decide by personality, progress, found clans and chat like real players: they read what you write, answer with real game knowledge and talk to each other.")),
    wizard ? h('div', { class: 'small muted', style: { marginTop: '6px' } }, T("You'll install and test the model from the Advanced tab after the pack is created.")) : null));
}

function btNumber(value, onchange, { min = 0, max = 999, step = 1, cls = 'num' } = {}) {
  return h('input', { class: 'input ' + cls, type: 'number', value: value, min, max, step, onchange: e => {
    let v = Number(e.target.value); if (!isFinite(v)) v = min; v = Math.max(min, Math.min(max, v)); e.target.value = v; onchange(v); } });
}
function btSlider(value, onchange, { min, max, step, fmt = v => v }) {
  const tag = h('span', { class: 'bt-value' }, fmt(value));
  // the fill (panel.css: --p) together with the value: the glow follows the handle
  const paint = el => el.style.setProperty('--p', (100 * (Number(el.value) - min) / ((max - min) || 1)) + '%');
  const r = h('input', { type: 'range', min, max, step, value: value, class: 'bt-range',
    oninput: e => { tag.textContent = fmt(Number(e.target.value)); paint(e.target); }, onchange: e => onchange(Number(e.target.value)) });
  paint(r);
  return h('div', { class: 'row', style: { gap: '10px' } }, r, tag);
}
function btSeg(options, value, onchange) {
  // the selection shows at once (does not wait for a redraw: in Roster it only showed after Apply)
  const el = h('div', { class: 'seg' }, options.map(([v, name]) => h('button', { type: 'button', class: v === value ? 'on' : '', onclick: e => {
    el.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === e.currentTarget)); onchange(v);
  } }, name)));
  return el;
}
// the language of names and chat (bot/languages/<code>.json); language names in their own languages
const BT_LANGS = [['tr', 'Türkçe'], ['en', 'English'], ['de', 'Deutsch'], ['es', 'Español'], ['fr', 'Français'], ['pl', 'Polski'],
  ['pt', 'Português'], ['ru', 'Русский']];
function btPickLang(value, onchange, mixedName, locked) {
  return h('select', { class: 'input bt-lang', disabled: !!locked, onchange: e => onchange(e.target.value) },
    [['mixed', mixedName]].concat(BT_LANGS).map(([v, name]) => h('option', { value: v, selected: v === value }, name)));
}
// the source of names (panel/bots.NAME_SOURCES): the generator in the style of real servers, or real players from dostats.info
const BT_NAME_SOURCE_DESCRIPTION = N("Generated names are decorated like on real servers (-»Λd«-, ツ, ᵀᴹ). With DOStats, names and clan tags are taken from real players on dostats.info (needs internet; applies to newly added bots and regeneration).");
function btNameSource(value, onchange) {
  return h('select', { class: 'input', onchange: e => onchange(e.target.value) },
    [['production', T('Generated')], ['dostats', T('DOStats (real players)')]].map(([v, name]) => h('option', { value: v, selected: v === value }, name)));
}
// the built-in language model writes a few languages well (bot/llm_provider.py LOCAL_LANGS), another provider all of them: the choice is
// free, a note tells which languages fall back to English
const btLangLocked = () => false;
const btLangNote = mode => mode === 'advanced' && !BT.entries?.llm_multilingual ? h('div', { class: 'small muted' }, T('With the built-in language model, bots chat in English, French, German, Spanish or Portuguese; the other languages fall back to English.')) : null;
function btChatLang(mode, value, onchange) {
  return btLangLocked(mode) ? btPickLang('en', () => {}, T("Each bot in its name's language"), true) : btPickLang(value, onchange, T("Each bot in its name's language"));
}
function btDistribution(f, onchange) {
  return h('div', { class: 'row bt-distribution', style: { gap: '8px' } }, btCompany.map((x, i) => h('label', { class: 'row', style: { gap: '4px' } },
    badge(x, x.toLowerCase()), btNumber(f[i], v => { f[i] = v; onchange(f); }, { min: 0, max: 100 }))));
}

function btStep3(w, render) {
  if (w.mode === 'simple') return btSimpleSettings(w.settings, () => render(), true);
  return h('div', { class: 'stack', style: { gap: '14px' } },
    field(T('Total bots'), btSlider(w.count, v => { w.count = v; }, { min: 5, max: 3000, step: 5 }),
      h('div', { class: 'small muted' }, T('Not all are online at once: each bot has its own play hours. Hundreds of bots are no problem; the number shown as ships on your map is limited.'))),
    field(T('Company distribution (ratio)'), btDistribution(w.company_distribution, f => { w.company_distribution = f; })),
    field(T('Progress'), btSeg([['progressive', 'Progressive'], ['jumpstart', 'Jumpstart']], w.progression, v => { w.progression = v; render(); }),
      h('div', { class: 'small muted' }, w.progression === 'progressive'
        ? T('Everyone starts at level 1 as at the beginning of the game, with the Phoenix at their own base, and develops like a real player.')
        : T('The roster starts with a realistic distribution: many beginners, many mid-level, few strong players. Equipment, money and levels are consistent.'))),
    w.progression === 'jumpstart' ? field(T('Average play time (hours)'), btSlider(w.settings.jumpstart_hours, v => { w.settings.jumpstart_hours = v; }, { min: 5, max: 500, step: 5 })) : null,
    field(T('Name language'), btPickLang(w.name_lang, v => { w.name_lang = v; }, T('Mixed')),
      h('div', { class: 'small muted' }, T("The bots' usernames look like those of players of this language."))),
    field(T('Name source'), btNameSource(w.name_source, v => { w.name_source = v; }),
      h('div', { class: 'small muted' }, T(BT_NAME_SOURCE_DESCRIPTION))),
    field(T('Chat language'), btChatLang(w.mode, w.lang, v => { w.lang = v; }),
      h('div', { class: 'small muted' }, T('The language bots use in chat. With "Each bot in its name\'s language", a bot with a German name speaks German.')),
      btLangNote(w.mode)),
    field(T('Your own bots (optional)'), btCustomField(w.special, v => { w.special = v; })));
}

// the user's own bots (panel/bots.parse_custom): one per line "name, company, behavior, language"; all but the name are optional
function btCustomField(value, onchange) {
  return h('div', { class: 'stack', style: { gap: '6px' } },
    h('textarea', { class: 'input bt-custom', rows: 5, spellcheck: false, placeholder: 'Kaan\nStarHunter, VRU\nOldMiner, MMO, grinder, tr\nRedBaron, EIC, hunter', oninput: e => onchange(e.target.value) }, value || ''),
    h('div', { class: 'small muted' }, T('One bot per line: name, then optionally company (MMO, EIC, VRU), behaviour ({0}) and chat language ({1}). Anything left out, and all other bots, are generated as usual.',
      Object.keys(BT_ARCHETYPE).join(', '), BT_LANGS.map(d => d[0]).join(', '))));
}

function btSimpleSettings(a, render, wizard = false, save = null) {
  const top = () => Object.entries(a.simple_maps).reduce((s, [k, v]) => s + v * (k === '4-X' ? 4 : ['4-5'].includes(k) ? 1 : 3), 0);
  const total = h('b', null, top());
  const parent = h('div', { class: 'bt-classes' }, (BT.entries?.classes || Object.keys(a.simple_maps)).map(s => h('label', { class: 'bt-class' },
    h('span', null, BT_CLASS_NAME(s)), btNumber(a.simple_maps[s] ?? 0, v => { a.simple_maps[s] = v; total.textContent = top(); save && save(); }, { min: 0, max: 20 }))));
  return h('div', { class: 'stack', style: { gap: '14px' } },
    field(T('Bots per map'), parent, h('div', { class: 'small muted' }, T("On company maps, once for each company's map (X-3 = 1-3, 2-3, 3-3), and once for shared maps (4-1–4-5). Total:"), total)),
    field(T('Strength ratio'), btSlider(a.simple_power, v => { a.simple_power = v; save && save(); }, { min: 0.3, max: 3, step: 0.1, fmt: v => '×' + v.toFixed(1) }),
      h('div', { class: 'small muted' }, T("Based on the equipment of the map's typical player: 1 is the same, 2 is twice as strong, 0.5 is weaker."))),
    field(T('Friendly bot share'), btSlider(a.simple_friendly, v => { a.simple_friendly = v; save && save(); }, { min: 0, max: 1, step: 0.05, fmt: v => '%' + Math.round(v * 100) }),
      h('div', { class: 'small muted' }, T("How many of the bots on a company map are from that map's company (the rest are enemies)."))));
}

// ================================================================== EDITOR
const BT_TABS = [
  ['general', N('Public'), 'sliders'], ['roster', N('Roster'), 'users'], ['behavior', N('Behavior'), 'target'], ['access', N('Permissions'), 'shield'],
  ['chat', N('Chat'), 'chat'], ['clans', N('Clans'), 'star'], ['simple', N('Simple mode'), 'bot'], ['advanced', N('Advanced mode'), 'brain'],
];

async function btEditor() {
  await btFlush();
  const [d] = await Promise.all([act(() => api('/api/bot?id=' + encodeURIComponent(BT.pid))), loadGameImages()]);   // the game's images: ship, rank
  if (!d || S.page !== 'bots') return;
  BT.d = d;
  const tabs = BT_TABS.filter(([k]) => (k !== 'simple' || d.mode === 'simple') && (k !== 'advanced' || d.mode === 'advanced')
    && (d.mode !== 'simple' || !['behavior', 'chat'].includes(k)));
  if (!tabs.some(([k]) => k === BT.tab)) BT.tab = 'general';
  btFill($('#content'), h('div', { class: 'stack' },
    h('div', { class: 'card bt-bar' }, btn('', () => { BT.pid = null; renderBots(); }, 'ghost icon', 'arrowL', { title: T('Bot packs') }),
      btArt('bot_mode_' + d.mode, 'drone_editor', 'bt-bar-art'),
      h('div', { class: 'bt-bar-name' }, h('div', { class: 'row', style: { gap: '8px' } }, h('b', null, d.name), badge(T(BT_MODES[d.mode].name), 'orange'),
        d.world ? badge([icon('globe'), btWorldName(d.world)], 'info') : badge(T('Not assigned to a world'), 'warn')),
        h('div', { class: 'muted small ellipsis' }, T('{0} bots', d.count) + (d.level_avg != null ? ' · ' + T('average level {0}', d.level_avg) : ''))),
      h('span', { class: 'spacer' }), h('span', { class: 'we-save-status', id: 'bt-save' }),
      btn(T('Assign to world'), ev => btAssignMenu(ev.currentTarget, d), 'sm', 'globe'),
      btn('', ev => btPackMenu(ev.currentTarget, d), 'sm ghost icon', 'more', { title: T('More') })),
    d.server_in_pack ? h('div', { class: 'alert ' + (d.restart_needed ? 'warning' : 'info') }, icon(d.restart_needed ? 'alert' : 'info'),
      h('div', null, d.restart_needed ? T('The pack changed after the game opened: changes take effect when the server restarts.')
        : T("This pack is currently running in the game. The roster list comes from the server's per-minute save.")),
      d.restart_needed ? btn(T('Restart the server'), () => act(() => api('/api/bot/server_restart', {}), T('Server is restarting.')).then(() => setTimeout(btEditor, 1500)), 'sm orange', 'refresh') : null) : null,
    h('div', { class: 'seg bt-tabs' }, tabs.map(([k, name, iconEl]) => h('button', { type: 'button', class: BT.tab === k ? 'on' : '',
      onclick: () => { BT.tab = k; btEditor(); } }, icon(iconEl), T(name)))),
    h('div', { id: 'bt-area' }, ({ general: btGeneral, roster: btRoster, behavior: btBehavior, access: btAccess, chat: btChat, clans: btClans, simple: btSimple, advanced: btAdvanced })[BT.tab](d))));
}

function btSaveStatus(state) {
  const el = $('#bt-save'); if (!el) return;
  el.className = 'we-save-status ' + state;
  btFill(el, ...(state === 'saving' ? [h('span', { class: 'spin' }), T('Saving…')] : state === 'saved' ? [icon('check'), T('Saved')] : []));
}
// a change: waits 450 ms and goes in a single request (settings are merged); it belongs to the pack it was made on (BT.pendingId), even
// if another pack, tab or page is opened meanwhile (btFlush sends it first)
async function btFlush(redraw) {
  clearTimeout(BT.timer);
  if (!BT.pendingId) return;
  const body = Object.assign({ id: BT.pendingId }, BT.pending); BT.pending = {}; BT.pendingId = null;
  const x = await act(() => api('/api/bot/update', body));
  if (!x) return btSaveStatus('');
  if (x.id !== BT.pid || !BT.d) return;
  const mode = BT.d.mode;
  BT.d = x; btSaveStatus('saved');
  if (redraw && (body.mode && body.mode !== mode || body.name)) btEditor();
}
function btPatch(fields) {
  if (BT.pendingId && BT.pendingId !== BT.pid) btFlush();
  for (const [k, v] of Object.entries(fields)) {
    if (k === 'settings') BT.pending.settings = Object.assign(BT.pending.settings || {}, v);
    else BT.pending[k] = v;
  }
  BT.pendingId = BT.pid;
  btSaveStatus('saving');
  clearTimeout(BT.timer);
  BT.timer = setTimeout(() => btFlush(true), 450);
}
const btSetting = (k, v) => btPatch({ settings: { [k]: v } });

function btRow(name, description, ctl) {
  return h('div', { class: 'set-row' }, h('div', null, h('div', { class: 'name' }, name), description ? h('div', { class: 'help' }, description) : null), h('div', { class: 'ctl' }, ctl));
}
function btKey(value, onchange) {
  return h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: !!value, onchange: e => onchange(e.target.checked) }), h('span'));
}

// ------------------------------------------------------------------ General
function btGeneral(d) {
  const a = d.settings;
  const name = h('input', { class: 'input', value: d.name, maxlength: 40, onchange: e => btPatch({ name: e.target.value }) });
  const is_open = h('input', { class: 'input', value: d.description || '', maxlength: 240, placeholder: T('No description.'), onchange: e => btPatch({ description: e.target.value }) });
  const pickMode = async v => {
    if (v === d.mode) return;
    if (v === 'advanced' && !await confirmBox(T('Switch to Advanced mode?'), btLlmWarning(), { ok: T('Switch to Advanced mode') })) return;
    if ((v === 'simple') !== (d.mode === 'simple') && !await confirmBox(T('Change the mode?'),
      T('In Simple mode the roster is spread across maps and the count comes from the map settings; in Normal and Advanced mode bots develop on their own. Progress is kept.'))) return;
    btPatch({ mode: v });
  };
  const fg = a.company_power || [1, 1, 1];
  return h('div', { class: 'stack' },
    h('div', { class: 'card' }, h('h2', null, icon('edit'), T('Pack')),
      btRow(T('Name'), null, name), btRow(T('Description'), null, is_open),
      btRow(T('Mode'), T(BT_MODES[d.mode].summary), btSeg(['simple', 'normal', 'advanced'].map(k => [k, T(BT_MODES[k].name)]), d.mode, pickMode)),
      d.mode !== 'simple' ? btRow(T('Progress'), d.progression === 'jumpstart' ? T('The roster starts with a realistic distribution (on first launch).') : T('Everyone starts at level 1 at their own base.'),
        btSeg([['progressive', 'Progressive'], ['jumpstart', 'Jumpstart']], d.progression, v => btPatch({ progression: v }))) : null,
      d.mode !== 'simple' && d.progression === 'jumpstart' ? btRow(T('Average play time (hours)'), T('The middle of the Jumpstart distribution: a few bots start at multiples of it, most start below.'),
        btNumber(a.jumpstart_hours, v => btSetting('jumpstart_hours', v), { min: 1, max: 2000 })) : null),
    d.mode !== 'simple' ? h('div', { class: 'card' }, h('h2', null, icon('clock'), T('Time and progress')),
      btRow(T('Progression speed'), T('Multiplier of gains: 1 is the pace of a real player.'), btSlider(a.speed, v => btSetting('speed', v), { min: 0.1, max: 10, step: 0.1, fmt: v => '×' + v.toFixed(1) })),
      btRow(T('Tendency to be online'), T("Bots' desire to be online according to their play hours; the higher it is, the more bots at once."),
        btSlider(a.online_ratio, v => btSetting('online_ratio', v), { min: 0.05, max: 2, step: 0.05, fmt: v => '%' + Math.round(v * 100) })),
      btRow(T('Most online at the same time'), T('0: unlimited.'), btNumber(a.max_online, v => btSetting('max_online', v), { min: 0, max: 3000 })),
      btRow(T("Progress while you're away (hours)"), T('On return to the game, at most this much of the elapsed time is simulated. 0: bots progress only while you play.'),
        btNumber(a.catchup_hours, v => btSetting('catchup_hours', v), { min: 0, max: 48 })),
      d.progression !== 'jumpstart' ? btRow(T('New pilot sign-up (seconds)'), T('Progressive: on average one new pilot per company signs up and starts playing every this many seconds (like a freshly opened server; they do not all spawn at once). 0: everyone is signed up from the start.'),
        btNumber(a.signup_sec ?? 15, v => btSetting('signup_sec', v), { min: 0, max: 300 })) : null,
      btRow(T('Company strength'), T("Development multiplier of the company's bots (1 = equal)."), h('div', { class: 'row', style: { gap: '8px' } }, btCompany.map((x, i) =>
        h('label', { class: 'row', style: { gap: '4px' } }, badge(x, x.toLowerCase()), btNumber(fg[i], v => { fg[i] = v; btSetting('company_power', fg); }, { min: 0.2, max: 5, step: 0.1 })))))) : null,
    btGameSettingCard(d),
    h('div', { class: 'card' }, h('h2', null, icon('trash'), T('Progression')),
      btRow(T('Reset progress'), T("The bots' level, money, equipment, clans and relationships are deleted; names and personalities stay."),
        btn(T('Reset'), async () => {
          if (!await confirmBox(T('Reset progress?'), T('Bots start from scratch (redistributed in Jumpstart).'), { ok: T('Reset'), danger: true })) return;
          const x = await act(() => api('/api/bot/reset', { id: d.id }), T('Progress reset.')); if (x) { BT.d = x; btEditor(); }
        }, 'sm danger', 'trash'))));
}

// ------------------------------------------------------------------ Roster
function btRoster(d) {
  const byArchetype = {};
  d.roster.forEach(b => { byArchetype[b.archetype] = (byArchetype[b.archetype] || 0) + 1; });
  const f = d.company_distribution.slice();
  let count = d.count, lang = d.lang || 'mixed', nameLang = d.name_lang || lang, nameSource = d.name_source || 'production', special = '';
  const control = d.mode === 'simple' ? h('div', { class: 'alert info' }, icon('info'), h('div', null, T('In Simple mode, the bot count comes from the map counts in the Simple mode tab.')))
    : h('div', { class: 'stack', style: { gap: '10px' } },
      btRow(T('Bot count'), T("Increasing adds new bots, decreasing removes the last ones; existing bots don't change."), btNumber(count, v => { count = v; }, { min: 1, max: 3000 })),
      btRow(T('Company distribution (ratio)'), T('Applies to newly added bots and to regeneration.'), btDistribution(f, x => { f.splice(0, 3, ...x); })),
      btRow(T('Name language'), T('Applies to newly added bots and to regeneration; existing bots keep their names.'),
        btPickLang(nameLang, v => { nameLang = v; }, T('Mixed'))),
      btRow(T('Name source'), T(BT_NAME_SOURCE_DESCRIPTION), btNameSource(nameSource, v => { nameSource = v; })),
      btRow(T('Chat language'), d.mode === 'advanced' && !BT.entries?.llm_multilingual ? T('After Apply, all bots speak this language.') + ' ' + T('With the built-in language model, bots chat in English, French, German, Spanish or Portuguese; the other languages fall back to English.')
        : T('After Apply, all bots speak this language.'), btChatLang(d.mode, lang, v => { lang = v; })),
      field(T('Your own bots'), btCustomField('', v => { special = v; }), h('div', { class: 'small muted' }, T('Apply: names not in the roster are added as new bots. Regenerate: they come first in the roster.'))),
      h('div', { class: 'row wrap', style: { justifyContent: 'flex-end' } },
        btn(T('Apply'), async () => { const x = await act(() => api('/api/bot/roster', { id: d.id, count, company_distribution: f, lang, name_lang: nameLang, name_source: nameSource, special }), T('Roster updated.')); if (x) { BT.d = x; btEditor(); } }, 'sm primary', 'check'),
        btn(T('Regenerate'), async () => {
          if (!await confirmBox(T('Regenerate the roster?'), T('All bots are regenerated with new names and personalities, and their progress is deleted.'), { ok: T('Regenerate'), danger: true })) return;
          const x = await act(() => api('/api/bot/roster', { id: d.id, count, company_distribution: f, lang, name_lang: nameLang, name_source: nameSource, special, regenerate: true }), T('Roster regenerated.')); if (x) { BT.d = x; btEditor(); }
        }, 'sm danger', 'refresh')));
  return h('div', { class: 'stack' },
    h('div', { class: 'card' }, h('h2', null, icon('users'), T('Roster')),
      h('p', { class: 'desc' }, T('Personalities were set once when the roster was generated: each bot has its own archetype, traits (aggression, patience, sociability …), play hours and writing style.')),
      h('div', { class: 'row wrap', style: { gap: '6px', marginBottom: '12px' } }, Object.entries(byArchetype).sort((a, b) => b[1] - a[1]).map(([k, n]) => badge(T(BT_ARCHETYPE[k] || k) + ' ' + n, ''))),
      control),
    h('div', { class: 'card' }, h('h2', null, icon('list'), T('Bots')),
      h('p', { class: 'desc' }, d.has_state ? T("Level, ship, map and activity come from the server's last save (once a minute while the game is open). Click a row to open the bot's editor.") : T("The bots haven't played yet: they start when you enter the game in this world.")),
      btRosterTable(d.roster, d)));
}

// Roster table: search by name, company and personality filter, sorting (player request 2026-10-30). The sorted value is always visible in the table:
// if it has no column of its own (EP, honor, credits ...) a highlighted column opens next to Level. # is the place in the filtered and sorted list.
const BT_SORT = [['name', N('Pilot')], ['level', N('Level')], ['rank', N('Rank')], ['ship', N('Ship')], ['map', N('Map')], ['target', N("What it's doing")],
  ['npc', N('Aliens')], ['player', N('Players')], ['death', N('Deaths')]];
const BT_SORT_EXTRA = [['ep', N('Experience (EP)')], ['honor', N('Honor')], ['credits', N('Credits')], ['uridium', N('Uridium')], ['gate', N('Galaxy gates finished')],
  ['company', N('Company')], ['archetype', N('Personality')]];
const BT_SORT_VALUE = { npc: b => b.stats.npc || 0, player: b => b.stats.player || 0, death: b => b.stats.death || 0, gate: b => b.stats.gate_done || 0,
  map: b => b.map_name || '', ship: b => btShipName(b.ship) };
const BT_SORT_TEXT = ['name', 'ship', 'map', 'target', 'archetype', 'company'];
const BT_SORT_NUMBER = new Set(['level', 'rank', 'npc', 'player', 'death', 'ep', 'honor', 'credits', 'uridium', 'gate']);
const BT_CURRENCY = { ep: 'experience', honor: 'honor', credits: 'credits', uridium: 'uridium' };
const btShipName = l => String(l || '').replace('ship_', '').replace(/^\w/, c => c.toUpperCase());
const btRank = (r, size) => GI.index?.sprite['rank' + r] ? h('span', { class: 'bt-rank', title: T('Rank {0}', r) }, sprite('rank' + r, size)) : h('span', null, r);
// Large rosters (up to 3000 bots): rows are built in chunks as the table scrolls (BT_ROW_CHUNK at a time), one listener on the table body
// handles every row, and the sort and search keys are computed once per table rather than on every comparison or keystroke.
const BT_ROW_CHUNK = 120;
function btRosterTable(roster, d) {
  const s = BT.rosterFilter = BT.rosterFilter || { search: '', company: 0, archetype: '', special: false, order: 'no', reverse: false };
  const table = h('table', { class: 'table bt-roster' }), counter = h('span', { class: 'bt-counter' });
  const scroller = h('div', { class: 'bt-table' }, table);
  // selection for bulk actions (btBulkBar): kept across redraws of the same pack, emptied of bots that no longer exist
  if (BT.selPid !== d.id) { BT.sel = new Set(); BT.selPid = d.id; }
  const sel = BT.sel, byNo = new Map(roster.map(b => [b.no, b]));
  [...sel].forEach(no => { if (!byNo.has(no)) sel.delete(no); });
  // keys computed once: lower-case name for search, display text for text sorts
  const loc = LOC(), collator = new Intl.Collator(loc, { numeric: true });
  const lname = new Map(roster.map(b => [b.no, b.name.toLocaleLowerCase(loc)]));
  const textKey = { name: b => b.name, ship: b => btShipName(b.ship), map: b => b.map_name || '', target: b => b.target || '', archetype: b => b.archetype || '',
    company: b => String(b.company) };
  const keyCache = {};
  const keysFor = k => keyCache[k] || (keyCache[k] = new Map(roster.map(b => [b.no, textKey[k] ? textKey[k](b) : k === 'no' ? b.no : Number(BT_SORT_VALUE[k] ? BT_SORT_VALUE[k](b) : b[k]) || 0])));
  let shown = [], drawn = 0, tbody = null, column = [], classes = {};
  const allBox = h('input', { type: 'checkbox', class: 'bt-check', title: T('Select all shown'), onclick: e => e.stopPropagation(),
    onchange: e => {
      const on = e.target.checked;
      shown.forEach(b => on ? sel.add(b.no) : sel.delete(b.no));
      tbody.querySelectorAll('.bt-check').forEach(c => { c.checked = on; c.closest('tr').classList.toggle('sel', on); });
      selChanged();
    } });
  const bar = h('div', { class: 'bt-bulk' });
  const selChanged = () => {
    let n = 0; for (const b of shown) if (sel.has(b.no)) n++;
    allBox.checked = !!shown.length && n === shown.length; allBox.indeterminate = n > 0 && n < shown.length;
    btBulkBar(bar, d, roster, shown, render);
  };
  const value = (b, k) => BT_SORT_VALUE[k] ? BT_SORT_VALUE[k](b) : k === 'no' ? b.no : b[k] ?? '';
  const highlight = () => BT_SORT_EXTRA.find(([k]) => k === s.order && BT_SORT_NUMBER.has(k));       // the sorted value has no column of its own
  const sortBy = k => { if (s.order === k) s.reverse = !s.reverse; else { s.order = k; s.reverse = !BT_SORT_TEXT.includes(k); } render(); };
  const cell = (b, k) => {
    const f = btCompany[b.company - 1], n = value(b, k);
    if (k === 'name') return h('div', { class: 'bt-pilot' },
      h('div', { class: 'bt-pilot-name' }, h('a', { href: '#', class: 'bt-name' }, b.name),
        b.special ? h('span', { class: 'badge info bt-custom-badge', title: T('A bot you added') }, T('Custom')) : null),
      h('div', { class: 'bt-pilot-sub' }, h('span', { class: 'bt-company-label' }, f), T(BT_ARCHETYPE[b.archetype] || b.archetype),
        h('span', { class: 'dim' }, btTraitSummary(b.traits))));
    if (k === 'level') return h('b', { class: 'bt-lv' }, n);
    if (k === 'rank') return btRank(n || 1, 22);
    if (k === 'ship') return h('div', { class: 'bt-ship' }, shipImage(b.ship, 30, f.toLowerCase()), h('span', null, n));
    if (k === 'map') return n || h('span', { class: 'dim' }, '—');
    if (k === 'target') return [b.target ? h('span', { class: 'bt-activity' }, T(BT_TARGET[b.target] || b.target)) : h('span', { class: 'dim' }, '—'), btAgentTrace(b)];
    if (BT_CURRENCY[k]) return h('span', { class: 'bt-resource' }, art('source_' + BT_CURRENCY[k], 'bt-resource-icon'), fmtN(n));
    return n ? fmtN(n) : h('span', { class: 'dim' }, '0');
  };
  const row = (b, i) => h('tr', { class: 'f-' + btCompany[b.company - 1].toLowerCase() + (sel.has(b.no) ? ' sel' : ''), 'data-no': b.no },
    h('td', { class: 'bt-select' }, h('input', { type: 'checkbox', class: 'bt-check', checked: sel.has(b.no) })),
    h('td', { class: 'num bt-row-no' }, i + 1), column.map(([k]) => h('td', { class: classes[k] }, cell(b, k))));
  // the next chunk of rows, while the end of the drawn rows is near the bottom of the scroll box
  const more = () => {
    if (!tbody || drawn >= shown.length) return;
    const end = Math.min(shown.length, drawn + BT_ROW_CHUNK), frag = document.createDocumentFragment();
    for (let i = drawn; i < end; i++) frag.append(row(shown[i], i));
    tbody.append(frag); drawn = end;
  };
  scroller.addEventListener('scroll', () => { if (scroller.scrollTop + scroller.clientHeight > scroller.scrollHeight - 800) more(); }, { passive: true });
  const rowOf = e => { const tr = e.target.closest('tr[data-no]'); return tr && byNo.get(Number(tr.dataset.no)); };
  const render = () => {
    const search = s.search.trim().toLocaleLowerCase(loc);
    const entries = roster.filter(b => (!search || lname.get(b.no).includes(search)) && (!s.company || b.company === s.company)
      && (!s.archetype || b.archetype === s.archetype) && (!s.special || b.special));
    const direction = s.reverse ? -1 : 1, keys = keysFor(s.order);
    const cmp = BT_SORT_TEXT.includes(s.order) ? (x, y) => collator.compare(x, y) : (x, y) => x - y;
    entries.sort((a, b) => direction * cmp(keys.get(a.no), keys.get(b.no)) || a.no - b.no);
    column = BT_SORT.slice();
    const hl = highlight();
    if (hl) column.splice(2, 0, hl);
    classes = {};
    column.forEach(([k]) => { classes[k] = [BT_SORT_NUMBER.has(k) ? 'num' : '', k === s.order ? 'on' : '', hl?.[0] === k ? 'highlight' : '', 'k-' + k].join(' '); });
    tbody = h('tbody', {
      onclick: e => {
        if (e.target.closest('.bt-select')) return;             // the checkbox cell: its change event below
        const b = rowOf(e); if (!b) return;
        e.preventDefault(); btBotDetail(b.no);
      },
      onchange: e => {
        if (!e.target.classList.contains('bt-check')) return;
        const b = rowOf(e); if (!b) return;
        e.target.checked ? sel.add(b.no) : sel.delete(b.no); e.target.closest('tr').classList.toggle('sel', e.target.checked); selChanged();
      } });
    table.replaceChildren(
      h('thead', null, h('tr', null, h('th', { class: 'bt-select' }, allBox), h('th', { class: 'num bt-row-no' }, '#'), column.map(([k, name]) => h('th', { class: 'bt-sorted ' + classes[k], title: T('Click to sort'),
        onclick: () => sortBy(k) }, T(name), icon(k === s.order && s.reverse ? 'down' : 'up'))))),
      tbody);
    shown = entries; drawn = 0; scroller.scrollTop = 0;
    if (entries.length) more();
    else tbody.append(h('tr', null, h('td', { colspan: column.length + 2, class: 'bt-empty' }, T('No bots match the filter.'))));
    selChanged();
    counter.textContent = T('{0} / {1} bots', entries.length, roster.length);
    companySec.querySelectorAll('button').forEach((x, i) => x.classList.toggle('on', i === s.company));
    sortSelect.value = s.order;
    directionBtn.replaceChildren(icon(s.reverse ? 'down' : 'up'));
    directionBtn.title = s.reverse ? T('Descending: click for ascending') : T('Ascending: click for descending');
  };
  const choice = (value, options, on) => h('select', { class: 'input', onchange: e => { on(e.target.value); render(); } },
    options.map(([v, name]) => h('option', { value: v, selected: String(v) === String(value) }, name)));
  const companySec = h('div', { class: 'seg bt-company-pick' }, [T('All'), ...btCompany].map((name, i) =>
    h('button', { type: 'button', class: i ? 'f-' + name.toLowerCase() : '', onclick: () => { s.company = i; render(); } }, name)));
  const sortSelect = choice(s.order, [['no', T('Roster order')]].concat(BT_SORT.concat(BT_SORT_EXTRA).map(([k, name]) => [k, T(name)])), v => {
    s.order = v; s.reverse = !BT_SORT_TEXT.includes(v) && v !== 'no'; });
  const directionBtn = btn('', () => { s.reverse = !s.reverse; render(); }, 'ghost icon');
  const tool = h('div', { class: 'bt-filter' },
    h('label', { class: 'bt-search' }, icon('search'), h('input', { class: 'input', type: 'search', placeholder: T('Search by name'), value: s.search,
      // once the typing pauses, not on every key
      oninput: e => { s.search = e.target.value; clearTimeout(BT.searchTimer); BT.searchTimer = setTimeout(render, 180); } })),
    companySec,
    choice(s.archetype, [['', T('All personalities')]].concat(Object.entries(BT_ARCHETYPE).map(([k, name]) => [k, T(name)])), v => { s.archetype = v; }),
    h('div', { class: 'bt-sort' }, h('span', { class: 'small muted' }, T('Sort')), sortSelect, directionBtn),
    h('label', { class: 'row small bt-custom-toggle' }, btKey(s.special, v => { s.special = v; render(); }), T('Only your own bots')),
    h('span', { class: 'spacer' }), counter);
  render();
  return h('div', null, tool, bar, scroller);
}

// ------------------------------------------------------------------ bulk actions on the selected bots (panel/bots.bulk_*, /api/bot/bulk)
function btBulkBar(bar, d, roster, shown, redraw) {
  const sel = BT.sel, n = sel.size;
  const visible = new Set(shown.map(b => b.no)), hiddenN = [...sel].filter(no => !visible.has(no)).length;
  const nos = () => [...sel];
  const closed = !d.server_in_pack, closedNote = closed ? null : T('This pack is open in the game: close the game first.');
  if (!n) return btFill(bar, h('span', { class: 'small muted' }, T('Tick bots to edit, reset or delete several at once.')),
    shown.length ? btn(T('Select all {0} shown', shown.length), () => { shown.forEach(b => sel.add(b.no)); redraw(); }, 'ghost sm', 'check') : null);
  const BT_BULK_DONE = {
    edit: r => r.skipped ? T('{0} bots edited; {1} skipped (not in the game yet).', r.done, r.skipped) : T('{0} bots edited.', r.done),
    reset: r => r.skipped ? T('{0} bots reset; {1} had no progress yet.', r.done, r.skipped) : T('{0} bots reset.', r.done),
    delete: r => T('{0} bots deleted.', r.done) };
  const run = async (action, changes) => {
    const x = await act(() => api('/api/bot/bulk', { id: d.id, nos: nos(), action, changes }), r => BT_BULK_DONE[action](r.bulk));
    if (!x) return false;
    if (action === 'delete') sel.clear();
    BT.d = x; btEditor(); return true;
  };
  const names = () => { const k = roster.filter(b => sel.has(b.no)).map(b => b.name); return k.slice(0, 12).join(', ') + (k.length > 12 ? ' … +' + (k.length - 12) : ''); };
  btFill(bar, h('b', { class: 'bt-bulk-count' }, T('{0} selected', n)), hiddenN ? h('span', { class: 'small muted' }, T('({0} hidden by the filter)', hiddenN)) : null,
    btn(T('Clear'), () => { sel.clear(); redraw(); }, 'ghost sm', 'x'),
    h('span', { class: 'spacer' }),
    btn(T('Edit…'), () => btBulkEdit(d, nos(), run), 'sm primary', 'edit'),
    btn(T('Reset progress'), async () => {
      if (!await confirmBox(T('Reset the progress of {0} bots?', n), T('They start from scratch: level, money, equipment, clan and relationships are deleted; names and personalities stay.'),
        { ok: T('Reset'), danger: true, detail: h('div', { class: 'small muted', style: { marginTop: '8px' } }, names()) })) return;
      run('reset', {});
    }, 'sm', 'refresh', { disabled: !closed, title: closedNote }),
    d.mode !== 'simple' ? btn(T('Delete'), async () => {
      if (!await confirmBox(T('Delete {0} bots?', n), T('They leave the roster for good with their progress, and are removed from clans and friend lists.'),
        { ok: T('Delete'), danger: true, detail: h('div', { class: 'small muted', style: { marginTop: '8px' } }, names()) })) return;
      run('delete', {});
    }, 'sm danger', 'trash', { disabled: !closed || n >= roster.length, title: closedNote || (n >= roster.length ? T('At least one bot must stay in the pack.') : null) }) : null);
}

// the bulk edit window: each field has a switch; only the switched-on fields are written, the same value for every selected bot
async function btBulkEdit(d, nos, run) {
  let c; try { c = await api('/api/bot/catalog'); } catch (e) { return toast(e.message, 'err'); }
  const on = {}, val = { habit: 'evening', daily_h: 4, spend: 'balanced', ep: 0, credits: 0, uridium: 0, honor: 0, map: (c.maps[0] || {}).id, ship: (c.ships[0] || {}).loot,
    empty_cargo: true, cancel_quest: true, clear_agent: true, clear_reminder: true };
  const count = h('span', { class: 'small muted' });
  const apply = btn(T('Apply to {0} bots', nos.length), async () => {
    const changes = {}; Object.keys(on).filter(k => on[k]).forEach(k => { changes[k] = val[k]; });
    if (await run('edit', changes)) m.close();
  }, 'primary', 'check', { disabled: true });
  const sync = () => { const k = Object.values(on).filter(Boolean).length; apply.disabled = !k; count.textContent = k ? T('{0} fields will change', k) : T('Switch on the fields to change.'); };
  const ctl = el => { el.disabled = true; return el; };
  const row = (k, name, help, el) => {
    if (el) ctl(el);
    const sw = btKey(false, x => { on[k] = x; if (el) el.disabled = !x; r.classList.toggle('on', x); sync(); });
    const r = h('div', { class: 'set-row bt-bulk-row' }, h('div', { class: 'row', style: { gap: '10px' } }, sw, h('div', null, h('div', { class: 'name' }, name), help ? h('div', { class: 'help' }, help) : null)),
      h('div', { class: 'ctl' }, el));
    return r;
  };
  const select = (k, options) => h('select', { class: 'input', onchange: e => { val[k] = typeof val[k] === 'number' ? Number(e.target.value) : e.target.value; } }, options.map(([v, name]) => h('option', { value: v, selected: v === val[k] }, name)));
  const number = (k, o) => btNumber(val[k], v => { val[k] = v; }, o);
  const section = (title, iconEl, ...rows) => h('div', { class: 'bt-bulk-section' }, h('h3', { class: 'bt-sub' }, icon(iconEl), title), ...rows);
  const body = h('div', { class: 'stack', style: { gap: '12px' } },
    h('div', { class: 'small muted' }, d.server_in_pack ? T('The game is running: changes take effect in game at once. Online bots keep their map.') : T("Bots that haven't appeared in the game yet only get the play time and spending fields.")),
    section(T('Play time'), 'clock',
      row('habit', T('Play hours'), T('When in the day the bot logs in, and how long its sessions are.'), select('habit', Object.entries(BT_HABIT).map(([k, n]) => [k, T(n)]))),
      row('daily_h', T('Daily play time (hours)'), T('The most it plays in 24 hours; once reached it rarely logs in again that day.'), number('daily_h', { min: 0.5, max: 24, step: 0.5 }))),
    section(T('Play style'), 'gauge',
      row('spend', T('Spending'), null, select('spend', Object.entries(BT_SPEND).map(([k, n]) => [k, T(n)])))),
    section(T('Level and wallet'), 'star',
      row('ep', T('Experience (EP)'), T('Sets the level to match.'), number('ep', { min: 0, max: 1e12, cls: 'num wide' })),
      row('credits', T('Credits'), null, number('credits', { min: 0, max: 2e12, cls: 'num wide' })),
      row('uridium', T('Uridium'), null, number('uridium', { min: 0, max: 2e12, cls: 'num wide' })),
      row('honor', T('Honor'), null, number('honor', { min: -2e12, max: 2e12, cls: 'num wide' }))),
    section(T('Ship and location'), 'ship',
      row('ship', T('Ship'), T('Equipment that does not fit stays in storage.'), select('ship', c.ships.map(x => [x.loot, x.name]))),
      row('map', T('Map'), T('Where it starts the next time it logs in.'), select('map', c.maps.map(x => [x.id, x.name])))),
    section(T('Clean up'), 'trash',
      row('empty_cargo', T('Empty the cargo')), row('cancel_quest', T('Drop the quest')), row('clear_reminder', T('Delete reminders')), row('clear_agent', T('Clear thoughts'))));
  const m = modal({ title: T('Edit {0} bots', nos.length), sub: d.name, wide: true, body, foot: [count, h('span', { class: 'spacer' }), btn(T('Cancel'), () => m.close(), 'ghost'), apply] });
  m.box.classList.add('bt-bulk-modal');
  sync();
}

const BT_TRAIT = { aggression: N('aggressive'), rivalry: N('competitive'), sociability: N('social'), patience: N('patient'), risk: N('risk-taking'), loyalty: N('loyal'),
  helpfulness: N('helpful'), talkativeness: N('talkative'), frugality: N('thrifty'), ambition: N('ambitious') };
function btTraitSummary(o) {
  const en = Object.entries(o || {}).sort((a, b) => b[1] - a[1]).slice(0, 2);
  return en.map(([k]) => T(BT_TRAIT[k] || k)).join(', ');
}

// ------------------------------------------------------------------ Behavior, Permissions, Chat
function btBehavior(d) {
  const a = d.settings;
  return h('div', { class: 'card' }, h('h2', null, icon('target'), T('Behavior')),
    btRow(T('Minimum level for PvP'), T("Bots below this level don't go PvP hunting."), btNumber(a.pvp_level, v => btSetting('pvp_level', v), { min: 1, max: 32 })),
    btRow(T("Other companies' maps"), T("Bots can enter enemy companies' maps."), btKey(a.foreign_map, v => btSetting('foreign_map', v))),
    btRow(T('Most shown as ships on your map'), T('At most this many of the bots on your map appear as ships; the others play in the background (performance).'),
      btNumber(a.max_concrete, v => btSetting('max_concrete', v), { min: 1, max: 150 })),
    btRow(T('One bot clan for every how many bots'), T('Number of clans the bots can found, relative to the roster.'), btNumber(a.bots_per_clan, v => btSetting('bots_per_clan', v), { min: 3, max: 100 })),
    btRow(T('Most to answer a call for help'), T('Maximum number of bots that answer a call for help in chat.'), btNumber(a.help_max, v => btSetting('help_max', v), { min: 0, max: 20 })),
    h('h3', null, T('Prime time')),
    btRow(T('Start and end hour'), T("The busy evening hours (your computer's clock): more bots are online and PvP heats up. If start equals end there is no prime time."),
      h('div', { class: 'row', style: { gap: '6px' } }, btNumber(a.prime_start, v => btSetting('prime_start', v), { min: 0, max: 23 }), h('span', null, '–'),
        btNumber(a.prime_end, v => btSetting('prime_end', v), { min: 0, max: 23 }))),
    btRow(T('PvP drive in prime time'), T('Multiplier of the wish to go PvP hunting (1: no change).'),
      btSlider(a.prime_pvp, v => btSetting('prime_pvp', v), { min: 1, max: 5, step: 0.5, fmt: v => 'x' + v })),
    btRow(T('Big battles'), T('In prime time the PvP bots of all three companies gather on a front map that changes every hour (4-4, 4-5, 4-1/2/3). Raise the number of ships shown on your map for bigger fights.'),
      btKey(a.big_battle, v => btSetting('big_battle', v))));
}

function btAccess(d) {
  const trace = Object.assign({}, d.settings.permissions);
  const permissions = (BT.entries?.permissions || Object.keys(BT_PERMS)).filter(k => d.mode !== 'simple' || ['pvp', 'attack_player'].includes(k));
  return h('div', { class: 'card' }, h('h2', null, icon('shield'), T('Permissions')),
    h('p', { class: 'desc' }, T('Which parts of the game the bots will use. No bot uses a disabled part.')),
    permissions.map(k => btRow(T(BT_PERMS[k][0]), T(BT_PERMS[k][1]), btKey(trace[k] !== false, v => { trace[k] = v; btSetting('permissions', { [k]: v }); }))));
}

function btChat(d) {
  const a = d.settings;
  return h('div', null, h('div', { class: 'card' }, h('h2', null, icon('chat'), T('Chat')),
    btRow(T('Trash talk'), T('How much bots provoke: Off (always polite), Light, Harsh (taunts in global after a kill, answers insults hard), Very harsh (often taunts enemy companies and you). Never swearing or real threats.'),
      btSeg([[0, T('Off')], [1, T('Light')], [2, T('Harsh')], [3, T('Very harsh')]], a.rude_chat, v => btSetting('rude_chat', v))),
    btRow(T('Chat'), T(BT_PERMS.chat[1]), btKey(a.permissions.chat !== false, v => btSetting('permissions', { chat: v }))),
    btRow(T('Channel density'), T("Maximum bot lines per minute in global and company chat (so chat doesn't get flooded)."),
      btSlider(a.chat_min, v => btSetting('chat_min', v), { min: 0, max: 30, step: 1, fmt: v => T('{0}/min', v) })),
    h('div', { class: 'alert info' }, icon('info'), h('div', null, d.mode === 'advanced'
      ? T("In Advanced mode, bots talk using the language model; if the model can't keep up, the Normal mode chat takes over.")
      : T('In Normal mode, bots read what is written and answer like real players: game questions with real game knowledge, personal questions with their own lasting story, each in their own typing style. They also talk to each other, greet, and reply to calls for help and whispers.')))),
    btModeration(d));
}

// bot clans (bot/clan_management.py, bot/clan_stations.py): logo (Orders.md OP-017; otherwise the tag), leader, vault, budget, station, diplomacy
const BT_DIPLOMACY = { 1: N('alliance'), 2: N('non-aggression'), 3: N('war') };
function btClanLogo(k) {
  if (!k.logo) return h('div', { class: 'bt-clan-logo vacant' }, String(k.tag || '?').slice(0, 4));
  const im = h('img', { class: 'bt-clan-logo', src: 'images/clan_logo/' + k.logo + '.webp', alt: '' });
  im.onerror = () => im.replaceWith(btClanLogo({ tag: k.tag }));
  return im;
}
function btClans(d) {
  const clans = d.clans || [];
  const card = k => h('div', { class: 'bt-clan' }, btClanLogo(k),
    h('div', { class: 'bt-clan-body' },
      h('div', { class: 'bt-clan-name' }, h('b', null, '[' + k.tag + '] ' + k.name), badge(T('{0} members', k.member), '')),
      h('div', { class: 'small muted' }, [T('Leader: {0}', k.leader), T('Treasury: {0} credits', fmtN(k.treasury)), T('Tax: {0}%', k.tax)].join(' · ')),
      k.budget ? h('div', { class: 'small muted' }, T('Budget: station {0}%, payouts {1}%, war {2}%', ...['cbs', 'payment', 'combat'].map(a => Math.round(100 * (k.budget[a] || 0))))) : null,
      k.ranks.length ? h('div', { class: 'small muted' }, T('Ranks: {0}', k.ranks.join(', '))) : null,
      h('div', { class: 'small' }, k.stations.length ? T('Station: {0}', k.stations.join(', ')) : k.race ? T('Racing for a station: {0}', k.race) : T('No station')),
      k.diplomacy.length ? h('div', { class: 'small muted' }, k.diplomacy.map(x => T(BT_DIPLOMACY[x.type] || '?') + ': ' + x.name).join(' · ')) : null,
      k.clan_news.length ? h('div', { class: 'small muted bt-clan-news' }, '“' + k.clan_news[0] + '”') : null));
  return h('div', { class: 'stack' }, h('div', { class: 'card' }, h('h2', null, icon('star'), T('Clans')),
    h('p', { class: 'desc' }, T("Clans founded or joined by the bots (from the server's last save). Leaders manage ranks, description, news, tax, the treasury budget and Clan Battle Stations themselves.")),
    clans.length ? h('div', { class: 'bt-clans' }, clans.map(card))
      : h('div', { class: 'small muted' }, T('No bot clans yet: leader-minded bots found one once they have the level and the money.'))));
}

// chat moderators (bot/moderation.py): whoever breaks the rule is warned first, then muted, then banned
function btModeration(d) {
  const a = d.settings;
  return h('div', { class: 'card' }, h('h2', null, icon('shield'), T('Chat moderators')),
    h('p', { class: 'desc' }, T('A few calm, patient bots become chat moderators (names in the moderator colour). Whoever breaks a rule (you or bots) is warned first, muted if they do it again, and banned from chat after too many mutes. Only global and company chat; an online moderator decides.')),
    btRow(T('Moderators'), T('When on, moderator bots enforce the rules.'), btKey(a.moderator, v => btSetting('moderator', v))),
    btRow(T('Number of moderators'), T('How many bots of the roster are moderators.'), btNumber(a.mod_count, v => btSetting('mod_count', v), { min: 1, max: 10 })),
    btRow(T('No CAPS'), T('Messages written mostly in capitals.'), btKey(a.rule_caps, v => btSetting('rule_caps', v))),
    btRow(T('No spam'), T('The same message three times, or five messages in 10 seconds.'), btKey(a.rule_flood, v => btSetting('rule_flood', v))),
    btRow(T('No insults'), T('Insults and harmful words.'), btKey(a.rule_insult, v => btSetting('rule_insult', v))),
    btRow(T('No ads'), T('Links and advertising.'), btKey(a.rule_ads, v => btSetting('rule_ads', v))),
    btRow(T('Mute length (min)'), null, btNumber(a.mute_min, v => btSetting('mute_min', v), { min: 1, max: 1440 })),
    btRow(T('Mutes before a ban'), null, btNumber(a.ban_threshold, v => btSetting('ban_threshold', v), { min: 1, max: 10 })),
    btRow(T('Ban length (hours)'), null, btNumber(a.ban_hours, v => btSetting('ban_hours', v), { min: 1, max: 720 })));
}

function btSimple(d) {
  const a = JSON.parse(JSON.stringify(d.settings));
  const save = () => btPatch({ settings: { simple_maps: a.simple_maps, simple_power: a.simple_power, simple_friendly: a.simple_friendly } });
  return h('div', { class: 'card' }, h('h2', null, icon('bot'), T('Simple mode')),
    h('p', { class: 'desc' }, T('Bots are distributed to maps by level and stay there: they kill aliens, and enemy bots attack or flee depending on strength when they see you; when they die, they respawn on the same map.')),
    btSimpleSettings(a, null, false, save));
}

// the bot's latest thought (the model's own note, in English); clicking opens the editor's Thoughts or Memory section (bot/memories.py, bot/agent.py)
function btAgentTrace(b) {
  const last = (b.agent || []).filter(x => x.thought).slice(-1)[0];
  if (!last && !b.memory) return null;
  return h('a', { href: '#', class: 'small muted bt-agent', title: T('Click for details'),
    onclick: e => { e.preventDefault(); e.stopPropagation(); btBotDetail(b.no, last ? 'thought' : 'memory'); } }, icon('brain'), last ? last.thought : T('On their mind'));
}
const BT_PURPOSE = { promise: N('promise'), revenge: N('revenge'), thanks: N('thanks'), rivalry: N('rivalry'), curiosity: N('a question') };
const BT_MOOD = { anger: N('Anger'), morale: N('Morale'), boredom: N('Boredom'), fatigue: N('Tiredness'), confidence: N('Confidence') };
// Play style (bot/playstyle.py): skill domains, activities it enjoys, habits, spending
const BT_SKILL = { combat: N('Alien combat'), pvp: N('PvP'), survival: N('Survival instinct'), economy: N('Money sense'), navigation: N('Map knowledge'),
  focus: N('Focus') };
const BT_LIKE = { grind: N('Grinding'), quest: N('Quests'), pvp: N('PvP'), gate: N('Gates and modes'), explore: N('Exploring maps'), social: N('Playing with others'),
  rest: N('Hanging out'), trade: N('Ore trading'), collect: N('Box hunting') };
const BT_QUIRK = { box_hunter: N('Box hunter'), map_loyal: N('Loyal to its map'), nomad: N('Nomad'), kamikaze: N('Kamikaze'), coward: N('Cautious to a fault'),
  afk: N('Often AFK'), hoarder: N('Hoarder'), shopaholic: N('Shopaholic'), lone_wolf: N('Lone wolf'), ore_trader: N('Ore trader'),
  weekend_warrior: N('Weekend player'), binge: N('Long binges'), short_sessions: N('Short sessions'), portal_camper: N('Portal camper') };
const BT_SPEND = { saver: N('Saver'), balanced: N('Balanced'), spender: N('Spender'), impulsive: N('Impulsive') };
const BT_WALLET = { none: N('Never pays'), small: N('Buys small uridium packs'), whale: N('Pays a lot') };
const BT_GEAR = [['laser', N('Lasers'), 'laser'], ['shield', N('Shield generators'), 'gen'], ['speed', N('Speed generators'), 'gen'], ['drone', N('Drones')], ['extras', N('Extras'), 'extras']];
const BT_STATS = { npc: N('Aliens killed'), player: N('Players killed'), death: N('Deaths'), box: N('Bonus box'), cargo_box: N('Cargo boxes'),
  box_stolen: N("Others' cargo boxes"), purchase: N('Purchases'), quest: N('Quests finished'), duration_sec: N('Time played'),
  spend_credits: N('Credits spent'), spend_uridium: N('Uridium spent'), ore_credits: N('Credits from ore sales'), resupply: N('Ammo restocks'),
  box_opened: N('Booty boxes opened'), key_pickup: N('Keys bought'), refining: N('Refining'), lab_load: N('Lab upgrades loaded'),
  skylab_upgrade: N('Skylab upgrades'), skylab_transport: N('Skylab transports'), technology: N('Tech items built'), assembly: N('Assembly crafting'),
  mode_run: N('Mode runs'), gate_done: N('Galaxy gates finished'), gate_lost: N('Galaxy gates lost'), gate_draw: N('Gate spins'),
  event_npc: N('Event alien'), event_box: N('Event box'), event_drop: N('Event loot'), pass_quest: N('Battle Pass tasks'),
  battle_pass: N('Battle Pass'), season_quest: N('Season Pass quests'), season_level: N('Season Pass levels'), gold_pass: N('Gold Pass bought'),
  dispatch: N('Dispatch'), galaxy_trek: N('Galaxy Trek'), mine: N('Mines'),
  smart_bomb: N('Smart Bomb'), emp: N('EMP'), salvo: N('Rocket salvos'), hidden: N('Cloaking'), jump_cpu: N("Jump CPU") };
const BT_STATS_FEATURED = ['npc', 'player', 'death', 'quest', 'gate_done', 'duration_sec'];          // the big boxes of the Statistics section
const BT_WARNING = { chat: N('chat'), pvp: N('PvP'), box: N('cargo box') };
const seDurationBt = sec => sec ? (sec >= 3600 ? Math.floor(sec / 3600) + ':' : '') + String(Math.floor(sec / 60) % 60).padStart(sec >= 3600 ? 2 : 1, '0') + ':' + String(Math.round(sec) % 60).padStart(2, '0') : '—';
const btCapitalize = m => m ? m.charAt(0).toLocaleUpperCase(LOC()) + m.slice(1) : m;
const BT_EVENT = { killed_me: N('shot me down'), i_killed: N('I shot him down'), helped_me: N('helped me'), i_helped: N('I helped'),
  chat: N('chat'), insult: N('insult'), praise: N('praise'), group: N('group'), clan: N('clan'), friend: N('friendship'), declined: N('turned me down'),
  hunted_together: N('farmed together'), challenge: N('challenged me'), gossip_good: N('good gossip'), gossip_bad: N('bad gossip'),
  warned: N('warned by the admin') };
const BT_HABIT = { daytime: N('Daytime player'), evening: N('Evening player'), night_owl: N('Night owl'), devoted: N('Devoted') };

// personality radar: ten traits as a polygon (0 center, 1 outer ring); update(o) updates the shape together with the slider
function btRadar(o) {
  const NS = 'http://www.w3.org/2000/svg', K = Object.keys(BT_TRAIT), R = 92, M = 130;
  const el = (name, a) => { const e = document.createElementNS(NS, name); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const point = (i, r) => { const a = -Math.PI / 2 + i * 2 * Math.PI / K.length; return [M + Math.cos(a) * r, M + Math.sin(a) * r]; };
  const svg = el('svg', { viewBox: '0 0 260 260', class: 'bt-radar', role: 'img', 'aria-label': T('Personality') });
  for (const r of [.25, .5, .75, 1]) svg.append(el('polygon', { class: 'gridline', points: K.map((_, i) => point(i, R * r).join(',')).join(' ') }));
  K.forEach((k, i) => {
    const [x, y] = point(i, R), [tx, ty] = point(i, R + 16);
    svg.append(el('line', { class: 'gridline', x1: M, y1: M, x2: x, y2: y }));
    const t = el('text', { x: tx, y: ty + 4, 'text-anchor': Math.abs(tx - M) < 8 ? 'middle' : tx > M ? 'start' : 'end' });
    t.textContent = btCapitalize(T(BT_TRAIT[k])); svg.append(t);
  });
  const shape = el('polygon', { class: 'shape' }), waypoints = K.map(() => el('circle', { r: 3 }));
  svg.append(shape, ...waypoints);
  const update = d => {
    const p = K.map((k, i) => point(i, R * Math.max(.03, d[k] ?? .5)));
    shape.setAttribute('points', p.map(x => x.join(',')).join(' '));
    waypoints.forEach((c, i) => { c.setAttribute('cx', p[i][0]); c.setAttribute('cy', p[i][1]); });
  };
  update(o);
  return { svg, update };
}

// ------------------------------------------------------------------ bot editor: identity card and section menu on the left, section on the right
// (bot/edit.py; /api/bot/detail). Changes accumulate, Save writes in a single request. While the game is open with this pack the live bot is read and
// the edit takes effect in the game at once.
const BT_D_TABS = [['profile', N('Profile'), 'user', N('Name, level, wallet, map and current activity.')],
  ['personality', N('Personality'), 'brain', N('The traits behind its decisions and its current mood.')],
  ['hangar', N('Hangar'), 'ship', N('Ship, equipment, ammo and cargo. The best items go into the slots, the rest stays in storage.')],
  ['memory', N('Memory'), 'note', N('What it thinks of people, its memories, goals and reminders.')],
  ['thought', N('Thoughts'), 'chat', N("The language model's latest decisions and the tools it used.")],
  ['stats', N('Statistics'), 'gauge', N('Counters, gate times, warnings, friends and Skylab.')]];
const BT_D_IMAGE = { profile: 'ke_pilot', hangar: 'ke_hangar', personality: 'bt_personality', memory: 'bt_memory', thought: 'bt_thought', stats: 'bt_stats' };   // Orders.md OP-013, OP-019
const btDetailIcon = s => BT_D_IMAGE[s[0]] ? h('span', { class: 'se-tab-icon image' }, art(BT_D_IMAGE[s[0]], 'se-tab-art')) : h('span', { class: 'se-tab-icon' }, icon(s[2]));

async function btBotDetail(no, tab = 'profile') {
  const pid = BT.d.id;
  let v;
  try { [v] = await Promise.all([api('/api/bot/detail?id=' + encodeURIComponent(pid) + '&no=' + no), loadGameImages()]); } catch (e) { toast(e.message, 'err'); return; }
  let value = {};
  const multiplier = v.catalog;
  const lock = !!v.read_only;
  const fc = () => btCompany[v.company - 1].toLowerCase();
  const side = h('aside', { class: 'bt-detail-side' }), main = h('div', { class: 'bt-detail-main' }), state = h('div', { class: 'bt-detail-status' });
  const save = btn(T('Save'), async () => {
    const x = await act(() => api('/api/bot/detail', { id: pid, no, changes: value }), T('Saved.'));
    if (x) { v = x; value = {}; render(); BT.d = await api('/api/bot?id=' + encodeURIComponent(pid)).catch(() => BT.d); }
  }, 'primary', 'check');
  const cancel = btn(T('Cancel'), () => { value = {}; render(); }, 'ghost', 'undo');
  // change counter (bottom bar): the number of unsaved fields
  const handle = () => {
    const n = Object.keys(value).length;
    save.disabled = lock || !n; cancel.disabled = !n;
    btFill(state, lock ? [icon('lock'), T('Read-only')] : n ? [h('span', { class: 'se-pulse' }), T('{0} unsaved changes', n)] : [icon('check'), T('Same as the save')]);
    state.className = 'bt-detail-status' + (n && !lock ? ' exists' : '');
  };
  const change = (a, val) => { value[a] = val; handle(); };
  const get_value = (a, backup) => value[a] !== undefined ? value[a] : backup;
  const entries = (a, extra) => { value[a] = (value[a] || []).concat([extra]); render(); };
  const mapping = (a, k, val) => { value[a] = Object.assign({}, value[a], { [k]: val }); handle(); };
  const card = (title, iconEl, ...body) => h('div', { class: 'card se-card bt-detail-card' }, title ? h('h2', null, icon(iconEl), title) : null, ...body);
  const empty = text => h('div', { class: 'bt-detail-empty' }, text || T('Nothing yet.'));
  const missing = () => h('div', { class: 'alert info' }, icon('info'), h('div', null, T("This bot hasn't appeared in the game yet: only its name and personality can be edited.")));
  const remove = (onclick, title = T('Delete')) => btn('', onclick, 'ghost sm icon', 'trash', { title, disabled: lock });
  const count = (n, on, o = {}) => { const el = btNumber(n, on, o); el.disabled = lock; return el; };
  const percent = (n, on, cls = '') => slider({ min: 0, max: 100, step: 1, value: Math.round(n * 100), disabled: lock, oninput: e => on(+e.target.value / 100) }, cls);
  const now = Date.now() / 1000;

  // ---- left: identity card (saved values) and section menu
  function uid() {
    const p = v.profile || {}, f = fc(), e = v.gear || {};
    const sell = (name, n, tag) => h('div', { class: 'se-wallet-row' }, art('source_' + name, 'se-currency-icon'), h('span', null, tag), h('b', null, fmtN(n)));
    const stats = (iconEl, n, title) => h('div', { class: 'se-value', title: title }, h('span', { class: 'bt-value-icon' }, icon(iconEl)), h('b', null, n));
    const cargo = Object.values(v.cargo || {}).reduce((a, n) => a + n, 0);
    return h('div', { class: 'card se-identity f-' + f },
      h('div', { class: 'se-identity-scene' }, h('div', { class: 'se-ring' }), shipImage(e.ship || 'ship_phoenix', 150, f)),
      h('div', { class: 'se-identity-head' }, portrait(v.company, 'se-portrait lowercase', 84),
        h('div', { style: { minWidth: 0 } }, h('div', { class: 'se-identity-name', title: v.name }, v.name),
          h('div', { class: 'se-pilot small' }, p.clan ? h('span', { class: 'se-clan' }, '[' + p.clan + ']') : null, badge(btCompany[v.company - 1], f),
            v.online ? badge(T('Online'), 'ok') : null))),
      h('div', { class: 'bt-detail-label' }, h('div', null, h('b', null, T(BT_ARCHETYPE[v.archetype] || v.archetype)),
        v.habit ? T(BT_HABIT[v.habit] || v.habit) : null), h('div', { class: 'dim' }, btTraitSummary(v.traits))),
      v.exists ? [
        h('div', { class: 'se-lv sm' }, h('div', { class: 'se-lv-num' }, h('small', null, T('Lv')), h('b', null, p.level)),
          h('div', { class: 'grow' }, h('div', { class: 'row between small muted' }, btRank((BT.d.roster.find(b => b.no === no) || {}).rank || 1, 18), h('span', { class: 'mono' }, fmtShort(p.ep) + ' EP')),
            epBar(p.ep, p.base_ep || 0, p.next_ep))),
        h('div', { class: 'se-wallet' }, sell('credits', p.credits, T('Credits')), sell('uridium', p.uridium, T('Uridium')), sell('honor', p.honor, T('Honor'))),
        h('div', { class: 'se-values' }, stats('zap', fmtShort(v.power.power), T('Power')), stats('crosshair', fmtShort(v.power.dps), T('Damage/s')),
          stats('heart', fmtShort(v.power.ehp), T('Effective HP')), stats('box', fmtShort(cargo) + '/' + fmtShort(v.cargo_capacity), T('Cargo')))] : null);
  }
  function menu() {
    const n = { hangar: v.exists ? BT_GEAR.reduce((a, [k]) => a + Object.keys(v.gear[k] || {}).length, 0) : 0, memory: v.exists ? v.memories.length + v.relations.length : 0,
      thought: (v.agent || []).length };
    return h('nav', { class: 'card se-menu' }, BT_D_TABS.map(s => h('button', { class: s[0] === tab ? 'on' : '', type: 'button',
      onclick: () => { if (tab !== s[0]) { tab = s[0]; main.scrollTop = 0; render(); } } },
    btDetailIcon(s), h('span', null, T(s[1])), n[s[0]] ? h('span', { class: 'se-count' }, fmtN(n[s[0]])) : null)));
  }

  // ---- Profile
  function profile() {
    const p = v.profile || {};
    let name = v.name;
    const nameCard = card(T('Name'), 'edit', h('div', { class: 'bt-detail-name' },
      h('input', { class: 'input', value: v.name, maxlength: 20, disabled: lock, oninput: e => { name = e.target.value.trim(); regenerate.disabled = lock || name === v.name; },
        onkeydown: e => { if (e.key === 'Enter') regenerate.click(); } }),
      regenerate = btn(T('Rename'), async () => {
        if (name === v.name) return;
        const x = await act(() => api('/api/bot/name', { id: pid, no, name }), T('Saved.'));
        if (x) { BT.d = x; v.name = name; render(); }
      }, '', 'edit', { disabled: true })),
      h('div', { class: 'small dim' }, T('3-20 characters: letters, digits, _ . -  The name changes right away, without Save.')));
    if (!v.exists) return [nameCard, missing()];
    const currency = (key, icon, tag, n, o) => h('div', { class: 'se-currency' }, art('source_' + icon, 'se-currency-icon lg'),
      h('div', { class: 'grow' }, h('label', { class: 'lbl' }, tag), count(get_value(key, n), x => change(key, x), Object.assign({ min: 0, max: 2e12, cls: 'num wide' }, o))));
    const lv = p.next_ep ? T('Level {0}; next level at {1} EP.', p.level, fmtN(p.next_ep)) : T('Level {0}.', p.level);
    const job = [p.target ? T(BT_TARGET[p.target] || p.target) : '—', p.intent && p.intent !== p.target ? T('Intends: {0}', T(BT_TARGET[p.intent] || p.intent)) : null];
    return [nameCard,
      card(T('Level and wallet'), 'star', h('div', { class: 'bt-detail-currencies' },
        h('div', null, currency('ep', 'experience', T('Experience (EP)'), p.ep, { max: 1e12 }), h('div', { class: 'small dim bt-detail-note' }, lv)),
        currency('credits', 'credits', T('Credits'), p.credits), currency('uridium', 'uridium', T('Uridium'), p.uridium),
        currency('honor', 'honor', T('Honor'), p.honor, { min: -2e12 }))),
      card(T('Location and activity'), 'map',
        btRow(T('Map'), v.online ? T("An online bot's map can't be changed: try once it is offline.") : T('The bot starts on this map the next time it logs in.'),
          h('select', { class: 'input', disabled: lock || !!v.online, onchange: e => change('map', Number(e.target.value)) },
            multiplier.maps.map(m => h('option', { value: m.id, selected: m.id === get_value('map', p.map) }, m.name)))),
        btRow(T("What it's doing"), job[1], h('span', { class: 'bt-activity' }, job[0])),
        btRow(T('Quest'), v.done ? T('Finished {0} quests.', v.done) : null, v.quest && !value.cancel_quest
          ? h('div', { class: 'row', style: { gap: '8px' } }, h('b', null, v.quest.name), btn(T('Drop the quest'), () => { change('cancel_quest', true); render(); }, 'ghost sm', 'x', { disabled: lock }))
          : h('span', { class: 'dim' }, value.cancel_quest ? T('Will be dropped') : '—')),
        btRow(T('Clan'), null, h('span', null, p.clan ? '[' + p.clan + ']' : '—')))];
  }

  // ---- Personality: radar + trait sliders, mood
  function personality() {
    const traits = Object.assign({}, v.traits, value.traits);
    const r = btRadar(traits);
    const traitRow = ([k, name_]) => {
      const value = h('b', null, Math.round(traits[k] * 100));
      return h('div', { class: 'bt-trait' }, h('span', null, btCapitalize(T(name_))), value,
        percent(traits[k], x => { traits[k] = x; value.textContent = Math.round(x * 100); r.update(traits); mapping('traits', k, x); }));
    };
    const mood = Object.assign({}, v.mood, value.mood);
    const moodRow = ([k, name_]) => {
      const value = h('b', null, Math.round((mood[k] ?? 0) * 100));
      return h('div', { class: 'bt-trait mood-' + k }, h('span', null, T(name_)), value,
        percent(mood[k] ?? 0, x => { value.textContent = Math.round(x * 100); mapping('mood', k, x); }, 'bt-mood'));
    };
    return [card(T('Traits'), 'brain', h('p', { class: 'desc' }, T('Set when the roster was generated; change it and the bot decides accordingly (aggressive bots lean to PvP, social ones to chat, thrifty ones to saving).')),
      h('div', { class: 'bt-personality' }, h('div', { class: 'bt-radar-box' }, r.svg), h('div', { class: 'bt-traits' }, Object.entries(BT_TRAIT).map(traitRow)))),
    v.exists ? card(T('Mood'), 'heart', h('p', { class: 'desc' }, T('Its current feelings: they settle back over time. An angry bot seeks revenge, a tired one logs off early.')),
      h('div', { class: 'bt-traits two' }, Object.entries(BT_MOOD).map(moodRow))) : null, play()];
  }

  // ---- Play style: skill (now / ceiling), what it enjoys, habits, spending (bot/playstyle.py)
  function play() {
    const pl = v.play;
    if (!pl) return null;
    const skill = Object.assign({}, pl.skill, value.skill), talent = Object.assign({}, pl.talent, value.talent);
    const likes = Object.assign({}, pl.likes, value.likes);
    const skillRow = ([k, name_]) => {
      const val = h('b', null, Math.round(skill[k] * 100) + ' / ' + Math.round(talent[k] * 100));
      const show = () => { val.textContent = Math.round(skill[k] * 100) + ' / ' + Math.round(talent[k] * 100); };
      return h('div', { class: 'bt-trait wide' }, h('span', null, T(name_)), val,
        h('div', { class: 'bt-skill-pair' },
          v.exists ? percent(skill[k], x => { skill[k] = x; show(); mapping('skill', k, x); }) : null,
          percent(talent[k], x => { talent[k] = Math.max(.05, x); show(); mapping('talent', k, Math.max(.05, x)); }, 'bt-mood')));
    };
    const likeRow = ([k, name_]) => {
      const val = h('b', null, '×' + likes[k].toFixed(2));
      return h('div', { class: 'bt-trait wide' }, h('span', null, T(name_)), val,
        percent(Math.min(1, likes[k] / 2.5), x => { likes[k] = Math.max(.15, x * 2.5); val.textContent = '×' + likes[k].toFixed(2); mapping('likes', k, likes[k]); }));
    };
    const spend = value.spend || pl.spend;
    const chips = pl.quirks.length ? h('div', { class: 'row wrap', style: { gap: '6px' } }, pl.quirks.map(q => h('span', { class: 'chip' }, T(BT_QUIRK[q] || q))))
      : h('span', { class: 'dim' }, '—');
    const brk = pl.break_until > now;
    return card(T('Play style'), 'gauge',
      h('p', { class: 'desc' }, T('Everyone can do everything, but not everyone is good at everything. Skill grows with practice up to the ceiling (talent); what it enjoys steers its choices.')),
      h('h3', { class: 'bt-sub' }, T('Skills (now / ceiling)')),
      h('div', { class: 'bt-traits' }, Object.entries(BT_SKILL).map(skillRow)),
      h('h3', { class: 'bt-sub' }, T('What it enjoys')),
      h('div', { class: 'bt-traits two' }, Object.entries(BT_LIKE).map(likeRow)),
      btRow(T('Habits'), null, chips),
      btRow(T('Spending'), null, h('select', { class: 'input', disabled: lock, onchange: e => change('spend', e.target.value) },
        Object.entries(BT_SPEND).map(([k, n]) => h('option', { value: k, selected: k === spend }, T(n))))),
      btRow(T('Wallet'), null, h('span', null, T(BT_WALLET[pl.wallet] || pl.wallet))),
      btRow(T('Motivation'), brk ? T('Taking a break until {0}.', new Date(pl.break_until * 1000).toLocaleString(LOC())) : null,
        h('span', null, Math.round((value.motivation ?? pl.motivation) * 100))),
      btRow(T('Play hours'), T('When in the day the bot logs in, and how long its sessions are.'), h('select', { class: 'input', disabled: lock, onchange: e => change('habit', e.target.value) },
        Object.entries(BT_HABIT).map(([k, n]) => h('option', { value: k, selected: k === (value.habit || v.habit) }, T(n))))),
      btRow(T('Daily play time (hours)'), T('The most it plays in 24 hours; once reached it rarely logs in again that day.'),
        count(Math.round((value.daily_h ?? pl.daily_h ?? 4) * 10) / 10, x => change('daily_h', x), { min: 0.5, max: 24, step: 0.5 })));
  }

  // ---- Hangar: ship, equipment boxes, ammo, cargo
  function hangar() {
    if (!v.exists) return [missing()];
    const e = v.gear, f = fc();
    const ship = get_value('ship', e.ship);
    const g = multiplier.ships.find(x => x.loot === ship) || {};
    const slot = { laser: g.laser, gen: g.gen, extras: g.extras };
    const item = (l, n, update, remove_, maximum) => h('div', { class: 'bt-item' }, gameIcon(l, 44, f, 'box'),
      h('div', { class: 'bt-item-name', title: itemName(l) }, itemName(l)),
      h('div', { class: 'bt-item-bottom' }, count(n, update, { min: 0, max: maximum, cls: 'num' }), remove_ ? remove(remove_) : null));
    const addSelect = (options, on) => h('select', { class: 'input bt-add', disabled: lock, onchange: ev => { if (ev.target.value) on(ev.target.value); } },
      [h('option', { value: '' }, T('Add…'))].concat(options.map(x => h('option', { value: x.loot }, x.name))));
    const category = ([k, name_, slot_info]) => {
      const fresh = () => Object.assign({}, e[k], (value.gear || {})[k]), owner = fresh();     // fresh(): two edits without a redraw both stay
      const write = new_ => { value.gear = Object.assign({}, value.gear, { [k]: new_ }); handle(); };
      const var_ = Object.entries(owner).filter(([, n]) => n > 0);
      const equipped = x => Object.values(Object.assign({}, e[x], (value.gear || {})[x])).reduce((a, n) => a + n, 0);
      // shield and speed share the same generator slots; an extra's count is the uses left (JP-01 10 uses): each takes a slot
      const total = slot_info === 'gen' ? equipped('shield') + equipped('speed') : k === 'extras' ? var_.length : equipped(k);
      return h('div', { class: 'bt-cat' },
        h('div', { class: 'bt-cat-head' }, h('b', null, T(name_)), h('span', { class: 'se-count' }, slot_info && slot[slot_info] != null ? T('{0} / {1} slots', total, slot[slot_info]) : fmtN(total)),
          h('span', { class: 'spacer' }), addSelect(multiplier[k].filter(x => !owner[x.loot]), l => { write(Object.assign(fresh(), { [l]: (multiplier[k].find(x => x.loot === l) || {}).right || 1 })); render(); })),
        var_.length ? h('div', { class: 'bt-items' }, var_.map(([l, n]) => item(l, n, x => write(Object.assign(fresh(), { [l]: x })),
          () => { const y = fresh(); delete y[l]; write(y); render(); }, k === 'extras' ? 100000 : k === 'drone' ? 10 : 100))) : empty(T('Nothing equipped.')));
    };
    const stock = Object.assign({}, v.stock, value.stock);
    const cargo = Object.values(v.cargo).reduce((a, n) => a + n, 0), capacity = v.cargo_capacity || 1;
    return [
      card(T('Ship'), 'ship', h('div', { class: 'bt-ship-card' },
        h('div', { class: 'bt-ship-scene' }, shipImage(ship, 132, f)),
        h('div', { class: 'bt-ship-right' },
          field(T('Ship'), h('select', { class: 'input', disabled: lock, onchange: ev => { change('ship', ev.target.value); render(); } },
            multiplier.ships.map(x => h('option', { value: x.loot, selected: x.loot === ship }, x.name)))),
          h('div', { class: 'bt-slots' }, [['zap', g.laser, T('laser')], ['shield', g.gen, T('generator')], ['cpu', g.extras, T('extra')]].map(([iconEl, n, name_]) =>
            h('span', { class: 'chip' }, icon(iconEl), h('b', null, n ?? '?'), name_))),
          field(T('Ammo in use'), h('select', { class: 'input', disabled: lock, onchange: ev => change('ammunition', ev.target.value) },
            multiplier.ammunition.filter(x => x.loot.includes('_laser_')).map(x => h('option', { value: x.loot, selected: x.loot === get_value('ammunition', e.ammunition) }, x.name)))),
          h('div', { class: 'bt-power' }, [[T('Power'), v.power.power], [T('Damage/s'), fmtN(v.power.dps)], [T('Effective HP'), fmtN(v.power.ehp)]].map(([k, n]) =>
            h('div', null, h('span', null, k), h('b', null, n)))),
          value.ship || value.gear ? h('div', { class: 'small dim' }, T('Power is recalculated on save.')) : null))),
      card(T('Equipment'), 'layers', ...BT_GEAR.map(category)),
      card(T('Ammo and rockets'), 'ammo',
        h('div', { class: 'bt-cat-head' }, h('span', { class: 'small muted' }, T('Ammo, rockets and resources in storage.')), h('span', { class: 'spacer' }),
          addSelect(multiplier.ammunition.filter(x => stock[x.loot] === undefined), l => { mapping('stock', l, 100); render(); })),
        Object.keys(stock).length ? h('div', { class: 'bt-items' }, Object.entries(stock).map(([l, n]) => item(l, n, x => mapping('stock', l, x), null, 1e9))) : empty()),
      card(T('Cargo'), 'box',
        h('div', { class: 'bt-cargo' }, h('div', { class: 'bt-cargo-bar' }, h('span', { style: { width: Math.min(100, 100 * cargo / capacity) + '%' } })),
          h('span', { class: 'small muted' }, T('{0} of {1}', fmtN(cargo), fmtN(capacity)))),
        Object.keys(v.cargo).length && !value.empty_cargo
          ? h('div', { class: 'row wrap', style: { gap: '6px', alignItems: 'center', marginTop: '10px' } }, Object.entries(v.cargo).map(([o, n]) => h('span', { class: 'chip' }, o, h('b', null, fmtN(n)))),
            h('span', { class: 'spacer' }), btn(T('Empty the cargo'), () => { change('empty_cargo', true); render(); }, 'ghost sm', 'trash', { disabled: lock }))
          : empty(value.empty_cargo ? T('Will be emptied on save.') : T('Cargo is empty.'))),
    ];
  }

  // ---- Memory
  function memory() {
    if (!v.exists) return [missing()];
    const deleted = (a, k) => (value[a] || []).includes(k);
    const relation = v.relations.filter(x => !deleted('delete_relation', x.key)).map(x => {
      const d = get_value('relation', {})[x.key] ?? x.d;
      const value = h('b', { class: d >= 0 ? 'good' : 'bad' }, (d > 0 ? '+' : '') + d.toFixed(2));
      const saves = slider({ min: -100, max: 100, step: 5, value: Math.round(d * 100), disabled: lock, oninput: e => {
        const y = +e.target.value / 100; value.textContent = (y > 0 ? '+' : '') + y.toFixed(2); value.className = y >= 0 ? 'good' : 'bad'; mapping('relation', x.key, y); } }, 'bt-relation-range');
      return h('div', { class: 'bt-relation' }, h('div', null, h('b', null, x.name),
        h('div', { class: 'small dim' }, Object.entries(x.n || {}).map(([t, n]) => (BT_EVENT[t] ? T(BT_EVENT[t]) : t) + ' ' + n).join(', '))),
      h('div', { class: 'bt-relation-scale' }, h('span', { class: 'small dim' }, T('Enemy')), saves, h('span', { class: 'small dim' }, T('Friend'))), value,
      remove(() => entries('delete_relation', x.key)));
    });
    const impression = v.impression.filter(x => !deleted('delete_impression', x.key)).map(x => h('div', { class: 'bt-note' }, h('b', null, x.name),
      h('textarea', { class: 'input', rows: 2, disabled: lock, oninput: e => mapping('impression', x.key, e.target.value) }, get_value('impression', {})[x.key] ?? x.text),
      remove(() => entries('delete_impression', x.key))));
    const memories = v.memories.filter(a => !deleted('delete_memory', a.id)).map(a => {
      const waiting = a.followup && !a.followup.finished && !deleted('cancel_followup', a.id);
      return h('div', { class: 'bt-memory' }, h('div', { class: 'bt-memory-head' }, h('b', null, a.who), h('span', { class: 'small dim' }, T('{0} ago', fmtDur(now - a.t))),
        a.n > 1 ? h('span', { class: 'se-count' }, '×' + a.n) : null, waiting ? badge(T('Pending: {0}', T(BT_PURPOSE[a.followup.purpose] || a.followup.purpose)), 'warn') : null,
        h('span', { class: 'spacer' }), waiting ? btn('', () => entries('cancel_followup', a.id), 'ghost sm icon', 'x', { title: T('Cancel the pending plan'), disabled: lock }) : null,
        remove(() => entries('delete_memory', a.id))),
      h('input', { class: 'input', value: get_value('memory_log', {})[a.id] ?? a.summary, disabled: lock, oninput: e => mapping('memory_log', a.id, e.target.value) }));
    });
    const ledger = get_value('ledger', v.ledger);
    const notebookRow = (m, i) => h('div', { class: 'bt-ledger' }, h('span', { class: 'bt-ledger-no' }, i + 1),
      h('input', { class: 'input', value: m, disabled: lock, oninput: e => { const d = get_value('ledger', v.ledger).slice(); d[i] = e.target.value; change('ledger', d); } }),
      remove(() => { change('ledger', get_value('ledger', v.ledger).filter((_, j) => j !== i)); render(); }));
    return [
      card(T('Relationships'), 'users', h('p', { class: 'desc' }, T('How it sees people: it helps friends and attacks enemies.')), relation.length ? relation : empty()),
      card(T('Impressions of people'), 'note', impression.length ? h('div', { class: 'bt-notes' }, impression) : empty()),
      card(T('Memories'), 'clock', memories.length ? h('div', { class: 'bt-memories' }, memories) : empty()),
      h('div', { class: 'grid g2' },
        card(T('Goal list'), 'target', ...(ledger.length ? ledger.map(notebookRow) : [empty()]),
          h('div', { class: 'row', style: { justifyContent: 'flex-end', marginTop: '8px' } },
            btn(T('Add goal'), () => { change('ledger', get_value('ledger', v.ledger).concat([''])); render(); }, 'ghost sm', 'plus', { disabled: lock }))),
        card(T('Reminders and savings'), 'bell',
          v.reminder.length && !value.clear_reminder
            ? [h('ul', { class: 'bt-mind' }, v.reminder.map(x => h('li', null, x.text, h('span', { class: 'dim' }, ' (' + T('in {0}', fmtDur(x.time_left_sec)) + ')')))),
              h('div', { class: 'row', style: { justifyContent: 'flex-end', marginTop: '6px' } }, btn(T('Delete reminders'), () => { change('clear_reminder', true); render(); }, 'ghost sm', 'trash', { disabled: lock }))]
            : empty(T('No reminders.')),
          h('div', { class: 'bt-savings' }, h('span', { class: 'lbl' }, T('Saving up for')), v.savings && !value.clear_savings
            ? h('div', { class: 'row', style: { gap: '8px' } }, gameIcon(v.savings, 28, fc(), 'box'), h('b', null, itemName(v.savings)), h('span', { class: 'spacer' }),
              btn(T('Stop saving'), () => { change('clear_savings', true); render(); }, 'ghost sm', 'x', { disabled: lock }))
            : h('span', { class: 'dim' }, '—')))),
    ];
  }

  // ---- Thoughts: the language model's steps (newest first)
  function thought() {
    const trace = value.clear_agent ? [] : (v.agent || []).slice().reverse();
    const step = x => [h('b', null, x.tool), x.arg && Object.keys(x.arg).length ? ' ' + JSON.stringify(x.arg) : '', x.result ? h('span', { class: 'dim' }, ' → ' + x.result) : null];
    return [card(T('Latest thoughts'), 'chat', h('p', { class: 'desc' }, T("The bot's own notes; the language model keeps them in English.")),
      trace.length ? h('ol', { class: 'bt-thoughts' }, trace.map(x => h('li', null, x.thought ? h('div', null, x.thought) : null, h('div', { class: 'bt-step' }, step(x)))))
        : empty(value.clear_agent ? T('Will be cleared on save.') : T('No thoughts yet: fills up as the language model makes decisions in Advanced mode.')),
      trace.length ? h('div', { class: 'row', style: { justifyContent: 'flex-end', marginTop: '10px' } }, btn(T('Clear thoughts'), () => { change('clear_agent', true); render(); }, 'ghost sm', 'trash', { disabled: lock })) : null)];
  }

  // ---- Statistics
  function stats() {
    if (!v.exists) return [missing()];
    const ist = v.stats || {};
    const value = (k, n) => k === 'duration_sec' ? fmtDur(n) : fmtN(Math.round(n));
    const remaining = Object.entries(ist).filter(([k]) => !BT_STATS_FEATURED.includes(k)).sort((a, b) => (BT_STATS[a[0]] ? 0 : 1) - (BT_STATS[b[0]] ? 0 : 1));
    return [
      h('div', { class: 'stats bt-detail-stats' }, BT_STATS_FEATURED.map(k => h('div', { class: 'stat' }, h('div', { class: 'k' }, T(BT_STATS[k])), h('div', { class: 'v' }, value(k, ist[k] || 0))))),
      card(T('All counters'), 'list', remaining.length ? h('div', { class: 'kv bt-kv' }, remaining.map(([k, n]) => h('div', null, BT_STATS[k] ? T(BT_STATS[k]) : k, h('b', null, value(k, n))))) : empty()),
      h('div', { class: 'grid g2' },
        card(T('Gate times'), 'clock', Object.keys(v.gate_times || {}).length ? h('div', { class: 'kv one' },
          Object.entries(v.gate_times).map(([g, x]) => h('div', null, g.charAt(0).toUpperCase() + g.slice(1), h('b', null, T('best {0}', seDurationBt(x.best)) + ' · ' + T('{0} times', fmtN(x.number))))))
          : empty()),
        card(T('Friends'), 'users', (v.profile.friends || []).length ? h('div', { class: 'row wrap', style: { gap: '6px' } }, v.profile.friends.map(a => h('span', { class: 'chip' }, a))) : empty()),
        card(T('Admin warning'), 'alert', Object.keys(v.warning || {}).length ? h('div', { class: 'row wrap', style: { gap: '6px' } },
          Object.entries(v.warning).map(([k, t]) => badge(T(BT_WARNING[k] || k) + ' · ' + T('{0} left', fmtDur(Math.max(0, t - Date.now() / 1000))), 'warn'))) : empty(T('No warnings.'))),
        card(T('Skylab'), 'layers', Object.keys(v.skylab || {}).length ? h('div', { class: 'row wrap', style: { gap: '6px' } }, Object.entries(v.skylab).map(([m, n]) => h('span', { class: 'chip' }, m, h('b', null, n)))) : empty())),
    ];
  }

  let regenerate;
  function render() {
    const s = BT_D_TABS.find(x => x[0] === tab) || BT_D_TABS[0], sc = main.scrollTop;
    btFill(side, uid(), menu());
    btFill(main, h('div', { class: 'se-main-head' }, btDetailIcon(s), h('div', null, h('h2', null, T(s[1])), h('div', { class: 'small muted' }, T(s[3])))),
      lock ? h('div', { class: 'alert warning' }, icon('alert'), h('div', null, T('The game is running with this pack but its server did not answer: showing the last save, editing is off.')))
        : v.live ? h('div', { class: 'alert info' }, icon('info'), h('div', null, T('The game is running: changes take effect in game as soon as you save.'))) : null,
      ({ profile, personality, hangar, memory, thought, stats })[s[0]]());
    main.scrollTop = sc;
    handle();
  }
  render();
  const m = modal({ title: T('Bot editor'), sub: T('{0} pack · bot #{1}', BT.d.name, no), body: h('div', { class: 'bt-detail' }, side, main), onclose: () => btEditor(),
    foot: [state, h('span', { class: 'spacer' }), btn(T('Close'), async () => {
      if (Object.keys(value).length && !await confirmBox(T('Changes not saved'), T('Closing discards the unsaved changes.'), { ok: T('Close without saving'), danger: true })) return;
      m.close();
    }, 'ghost'), cancel, save] });
  m.box.classList.add('bt-detail-modal');
}

function btUsage(u) {
  if (!u) return h('div', { class: 'small muted' }, T('Measured once the game runs with this pack.'));
  const s = u.hour || {}, pay = s.input ? Math.round(100 * (s.cache || 0) / s.input) : 0;
  return h('div', { class: 'small', style: { textAlign: 'right' } },
    h('div', null, T('{0} requests · {1} input tokens ({2}% cached) · {3} output tokens', fmtN(s.request || 0), fmtN(s.input || 0), pay, fmtN(s.output || 0))),
    h('div', { class: 'muted' }, [u.provider, u.cap ? T('Hourly limit: {0} / {1} requests', fmtN(s.request || 0), fmtN(u.cap)) : T('No hourly limit'),
      u.duration_min < 60 ? T('in the last {0} minutes', u.duration_min) : null].filter(Boolean).join(' · ')),
    u.at_limit ? h('div', { style: { color: 'var(--warn)' } }, T('Limit reached: for now bots chat as in Normal mode and play by rules.')) : null);
}

function btAdvanced(d) {
  return typeof btLlmCard === 'function' ? btLlmCard(d) : h('div', { class: 'card' }, btLlmWarning());
}

// ------------------------------------------------------------------ Advanced mode: language model (llm_setup.py, /api/bot/llm)
function btLlmCard(d) {
  const box = h('div'), right = h('div');
  const a = d.settings;
  btLlmWatch(box, right);
  return h('div', { class: 'stack' },
    h('div', { class: 'card' }, h('h2', null, icon('brain'), T('Language model')),
      h('div', { class: 'bt-llm' }, btArt('bot_llm', 'drone_settings', 'bt-llm-art'), h('div', { class: 'stack', style: { gap: '10px' } }, right, box))),
    h('div', { class: 'card' }, h('h2', null, icon('sliders'), T('Advanced mode settings')),
      btRow(T('Usage in the last hour'), T('Requests and tokens the bots sent to the language model in the last hour (chat, memories and decisions). Providers bill by tokens; cached input is much cheaper.'),
        btUsage(d.llm_usage)),
      btRow(T('Bots thinking at the same time'), T("The model's parallel slots: requests are processed in batches. Higher means more bots talk at once, but the computer is strained more."),
        btNumber(a.llm_batch, v => btSetting('llm_batch', v), { min: 1, max: 16 })),
      btRow(T('Chat with model'), T('If off, bots talk as in Normal mode; the model is only used for decisions.'), btKey(a.llm_chat, v => btSetting('llm_chat', v))),
      btRow(T('Group orders'), T('Bots in your group stay with you and do the job you give them in group chat ("follow me", "we\'re farming boss kristallon on 1-7", "stop") until you say something else. The model reads the order; without it simple rules do.'),
        btKey(a.group_orders ?? true, v => btSetting('group_orders', v))),
      btRow(T('Review decisions (minutes)'), T('Each bot consults the model about its situation this often, in minutes (0: never). Shorter is livelier but heavier.'),
        btNumber(a.llm_decision_min, v => btSetting('llm_decision_min', v), { min: 0, max: 120 })),
      // the tool loop only for providers other than the built-in model (bot/agent.py)
      btRow(T('Play with tools'), T('With providers other than the built-in model, a bot first looks at its status, the maps, the shop and quests like a player, then decides with tools; it keeps a goal list and sets itself reminders.'),
        btKey(a.llm_agent, v => btSetting('llm_agent', v))),
      btRow(T('Max steps per thought'), T('How many times at most the model is asked in one thought (several tools each time). Most thoughts finish in 1-2 requests; a higher value means more requests.'),
        btNumber(a.llm_agent_steps, v => btSetting('llm_agent_steps', v), { min: 1, max: 10 })),
      btRow(T('Hourly request limit'), T('At most this many requests per hour go to a provider other than the built-in model (chat, memories and decisions included; 0: no limit). At the limit bots chat as in Normal mode and play by rules; this caps spending.'),
        btNumber(a.llm_hourly, v => btSetting('llm_hourly', v), { min: 0, max: 20000 })),
      btRow(T('Kept for real players (%)'), T('This share of the hourly limit is only for answering you and other real players (whispers, chat replies, group orders). Bot-to-bot chat, decisions and memories stop at the rest, so they can never use up the requests a reply to you needs.'),
        btNumber(a.llm_reserve ?? 25, v => btSetting('llm_reserve', v), { min: 0, max: 90 }))));
}

function btLlmWatch(box, right) {
  let signature = '', selected = null;
  // the provider form is redrawn only when the choice changes (so polling does not erase what is typed); the lower box is setup for the built-in model, test for the others
  const render = s => {
    signature = JSON.stringify(s);
    if (BT.entries) BT.entries.llm_multilingual = s.provider.multilingual;
    if (selected !== s.provider.selected || s.new_form) { selected = s.provider.selected; btFill(right, btLlmProvider(s.provider, x => render(Object.assign(x, { new_form: true })))); }
    btFill(box, selected === 'local' ? h('div', { class: 'stack', style: { gap: '10px' } }, btLlmWarning(), btLlmBox(s, render)) : btLlmRemoteBox(s, render));
  };
  api('/api/bot/llm').then(render).catch(e => btFill(box, h('div', { class: 'alert error' }, icon('alert'), h('div', null, e.message))));
  const id = setInterval(async () => {
    if (!box.isConnected) return clearInterval(id);
    let s; try { s = await api('/api/bot/llm'); } catch (e) { return; }
    if (JSON.stringify(s) !== signature) render(s);
  }, 1000);
}

// provider names (the other providers' names are their own brand)
const BT_PROVIDER_NAME = { local: N('Built-in local model (Qwen3 4B)'), special: N('Custom (OpenAI-compatible)') };
function btLlmProvider(provider, new_) {
  const p = provider.entries.find(x => x.uid === provider.selected);
  const f = { address: p.address, model: p.model, key: '', player_model: p.player_model || '' };
  const send = (body, msg) => act(() => api('/api/bot/llm/provider', body), msg).then(x => { if (x) new_(x); });
  const sec = h('select', { class: 'input', onchange: e => send({ uid: e.target.value }, T('Saved.')) },
    provider.entries.map(x => h('option', { value: x.uid, selected: x.uid === provider.selected }, BT_PROVIDER_NAME[x.uid] ? T(BT_PROVIDER_NAME[x.uid]) : x.name)));
  const rows = [btRow(T('Provider'), T("The bots' chat and decisions come from this model."), sec)];
  if (provider.selected === 'local') return h('div', null, rows);
  // model: typed by hand first; when models are fetched it becomes a dropdown (a datalist filtered and did not open in a filled box)
  const modelBox = h('div', null, h('input', { class: 'input', value: f.model, oninput: e => { f.model = e.target.value.trim(); } }));
  const load = async () => {
    const x = await act(() => api('/api/bot/llm/models', { uid: provider.selected, address: f.address, key: f.key }), r => T('{0} models found.', r.models.length));
    if (!x || !x.models.length) return;
    const models = x.models.includes(f.model) || !f.model ? x.models : [f.model].concat(x.models);
    if (!f.model) f.model = models[0];
    btFill(modelBox, h('select', { class: 'input', onchange: e => { f.model = e.target.value; } }, models.map(m => h('option', { value: m, selected: m === f.model }, m))));
  };
  rows.push(
    btRow(T('Address'), p.local ? T('The OpenAI-compatible address of the server running on your computer (…/v1). The server must be running.') : T('You usually do not need to change this.'),
      h('input', { class: 'input', value: f.address, placeholder: p.default_url, oninput: e => { f.address = e.target.value.trim(); } })),
    btRow(p.key_required ? T('API key') : T('API key (optional)'), T('Stored only on this computer; it never goes into bot packs.'),
      h('input', { class: 'input', type: 'password', autocomplete: 'off', oninput: e => { f.key = e.target.value.trim(); },
        placeholder: p.has_key ? T('Saved ({0}); type to change', p.key) : p.key_required ? T('Paste your API key') : T('Leave empty if not needed') })),
    btRow(T('Model'), T('A fast, cheap chat model is enough; reasoning models answer slowly.'),
      h('div', { class: 'row', style: { gap: '6px' } }, modelBox, btn(T('Fetch models'), load, 'ghost sm', 'download'))),
    btRow(T('Model for talking with players (optional)'), T('Used only when bots answer you or other real players (whispers, chat replies, group orders); everything else uses the model above. Same address and key. Leave empty to use one model.'),
      h('input', { class: 'input', value: f.player_model, placeholder: T('e.g. anthropic/claude-haiku-5.5'), oninput: e => { f.player_model = e.target.value.trim(); } })),
    h('div', { class: 'row', style: { gap: '8px', justifyContent: 'flex-end' } },
      p.has_key ? btn(T('Remove key'), () => send({ uid: provider.selected, key: '-' }, T('Deleted.')), 'ghost sm', 'trash') : null,
      btn(T('Save'), () => send({ uid: provider.selected, address: f.address, model: f.model, key: f.key, player_model: f.player_model }, T('Saved.')), 'primary sm', 'check')),
    h('div', { class: 'alert info' }, icon('info'), h('div', null, T('With this provider bots speak their own chat language (chosen on the Roster tab). With paid providers the requests are billed to your account: the "Bots thinking at the same time" and "Review decisions" settings set how many requests are made.'))));
  return h('div', { class: 'stack', style: { gap: '4px' } }, rows);
}

function btLlmRemoteBox(s, render) {
  const t = s.test && s.test.provider === s.provider.selected ? s.test : {};
  return h('div', { class: 'bt-llm-step' }, icon(t.state === 'ok' ? 'check' : 'play'),
    h('div', null, h('b', null, t.state === 'ok' ? T('The provider works') : T('Test')),
      h('div', { class: 'small muted' }, t.state === 'running' ? T('Asking the provider a short question…') : t.state === 'error' ? t.error
        : t.state === 'ok' ? T('Answer in {0} s: "{1}"', t.duration_sec, t.response ?? '') : T('After saving, the provider is asked a short question; if it answers, the bots talk through it.'))),
    t.state === 'running' ? h('span', { class: 'spin' }) : btn(T('Test'), () => act(() => api('/api/bot/llm/test', {})).then(x => { if (x) render(x); }), 'primary sm', 'play'));
}

function btLlmBox(s, render) {
  const call = (route, msg) => act(() => api('/api/bot/llm/' + route, {}), msg).then(x => { if (x) render(x); });
  const pct = s.total ? Math.floor(100 * s.claimed / s.total) : 0;
  const t = s.test && !s.test.provider ? s.test : {};          // not the remote provider's test
  const low = s.memory_gb != null && s.memory_gb < s.min_memory_gb;
  const hardware = h('div', { class: 'small muted' }, T('This computer: {0} GB memory, {1} cores.', s.memory_gb ?? '?', s.cores ?? '?'),
    low ? h('b', { style: { color: 'var(--warn)', marginLeft: '6px' } }, T('Recommended at least {0} GB.', s.min_memory_gb)) : null);
  if (!s.supported) return h('div', { class: 'alert error' }, icon('alert'), h('div', null, T("There is no ready-made language model server for this computer's processor: use Normal mode.")));
  const step1 = s.running
    ? h('div', { class: 'dl-box' }, h('b', null, s.state === 'installing' ? T('Installing…') : T('Downloading: %{0}', pct)),
      h('div', { class: 'meter' }, h('div', { class: 'meter-bar' }, h('span', { style: { width: pct + '%' } }))),
      h('div', { class: 'small muted dl-info' }, [`${fmtBytes(s.claimed)} / ${fmtBytes(s.total)}`, s.speed ? `${fmtBytes(s.speed)}/${T('s')}` : null,
        s.time_left_sec != null && s.speed ? T('{0} remaining', fmtDur(s.time_left_sec)) : null, s.part].filter(Boolean).join(' · ')),
      h('div', { class: 'row' }, btn(T('Stop'), () => call('stop', T('Stopping the download…')), 'ghost sm', 'stop')))
    : ['built', 'ready'].includes(s.state)
      ? h('div', { class: 'bt-llm-step' }, icon('check'), h('div', null, h('b', null, T('Installed')), h('div', { class: 'small muted' }, s.model + ' · llama.cpp ' + s.version)),
        btn(T('Remove'), async () => { if (await confirmBox(T('Delete the language model?'), T('The downloaded 2.5 GB is deleted; Advanced mode works like Normal mode until it is installed again.'), { ok: T('Delete'), danger: true })) call('delete', T('Deleted.')); }, 'ghost sm', 'trash'))
      : h('div', { class: 'bt-llm-step' }, icon('download'), h('div', null, h('b', null, s.state === 'error' ? T('Could not be installed') : s.state === 'stopped' ? T('Download stopped') : T('1. Install the language model')),
        h('div', { class: 'small muted' }, s.state === 'error' ? s.error : T('{0} will be downloaded (resumes where it left off if interrupted).', fmtBytes(s.size))), hardware),
        btn(s.state === 'error' || s.state === 'stopped' || s.partial ? T('Resume') : T('Download and install'), () => call('install'), 'primary sm', 'download'));
  const installed = ['built', 'ready'].includes(s.state);
  const step2 = h('div', { class: 'bt-llm-step' }, icon(s.state === 'ready' ? 'check' : 'play'),
    h('div', null, h('b', null, s.state === 'ready' ? T('Setup complete: the model is running') : T('2. Test')),
      h('div', { class: 'small muted' }, t.state === 'running' ? T('The model is loading and a short question is being asked (the first launch can take up to half a minute)…')
        : t.state === 'error' ? t.error : t.state === 'ok' || s.last_test ? T('Opening {0} s, reply {1} s: "{2}"', (t.startup_sec ?? s.last_test?.startup_sec), (t.duration_sec ?? s.last_test?.duration_sec), (t.response ?? s.last_test?.response ?? ''))
        : T('The model is loaded once and answers a short question; if it replies, setup is complete.'))),
    t.state === 'running' ? h('span', { class: 'spin' }) : btn(T('Test'), () => call('test'), (installed && s.state !== 'ready' ? 'primary' : 'ghost') + ' sm', 'play', { disabled: !installed }));
  return h('div', { class: 'stack', style: { gap: '4px' } }, step1, step2,
    s.state === 'ready' ? h('div', { class: 'alert info' }, icon('info'), h('div', null, T("When the game opens, the model opens too; the bots' chat and decisions come from it. If the model can't keep up, the bots behave as in Normal mode."))) : null);
}

// ------------------------------------------------------------------ the bots' game settings profile (bot/game_settings.py)
function btGameSettingCard(d) {
  const game_settings = JSON.parse(JSON.stringify(d.settings.game_settings || { profile: 'standard', values: {} }));
  const info = BT.entries?.game_settings || { ready: [], fields: [] };
  const options = [['standard', T("Standard (the game's own values)")], ['player', T('My game settings')]]
    .concat(info.ready.map(x => [x.id, T(x.name)]), [['special', T('Custom')]]);
  const save = () => btSetting('game_settings', game_settings);
  const sec = h('select', { class: 'input', onchange: e => { game_settings.profile = e.target.value; save(); btFill(special, renderCustom()); description.textContent = describe(); } },
    options.map(([v, name]) => h('option', { value: v, selected: game_settings.profile === v }, name)));
  const describe = () => {
    const preset = info.ready.find(x => x.id === game_settings.profile);
    return preset ? T(preset.description) : game_settings.profile === 'player' ? T('Bots also play with the multipliers from the Game Settings page (on an easy setting they level up fast too).')
      : game_settings.profile === 'special' ? T('The multipliers below apply to bots only.') : T("Bots play with the game's own rewards and aliens; your game settings don't affect them.");
  };
  const description = h('div', { class: 'help' }, describe());
  const renderCustom = () => game_settings.profile !== 'special' ? null : info.fields.map(a => btRow(T(a.name), T(a.description),
    btSlider(game_settings.values[a.key] ?? 1, v => { game_settings.values[a.key] = v; save(); }, { min: a.min_value, max: a.max_count, step: 0.05, fmt: v => '×' + v.toFixed(2) })));
  const special = h('div', null, renderCustom());
  return h('div', { class: 'card' }, h('h2', null, icon('sliders'), T('Game settings')),
    h('p', { class: 'desc' }, T("Bots' reward and difficulty multipliers are separate from your game settings: even if you pick an easy setting for yourself, bots progress with what you choose here.")),
    h('div', { class: 'set-row' }, h('div', null, h('div', { class: 'name' }, T('Profile')), description), h('div', { class: 'ctl' }, sec)), special);
}
