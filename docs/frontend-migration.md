# Investigation: moving the panel UI to Vite + Vue 3 + TypeScript + Tailwind CSS

Status: **proposal, nothing changed yet.** This document checks whether the panel's hand-written HTML/CSS/JS
(`server/panel/ui/`) can move to a Vite + Vue 3 + TypeScript + Tailwind CSS build **without changing how players start
the panel**: install Python, double-click `OpenOrbit Panel.pyw`, nothing else.

**Short answer: yes.** The build is only needed by people who change the UI. Players never run it, because the built
files are committed to the repository. The repository already does this for the client plugin: `OpenOrbitPatch.dll` is
built from `server/panel/plugin/` and the built DLL is committed. The panel's Python side needs about 15 changed lines,
the self-updater needs no change, and the migration can go one page at a time.

---

## 1. What exists today

| Piece | Where | Size |
|---|---|---|
| Single page | `ui/index.html` | 48 lines: an empty frame plus 5 classic `<script>` and 5 `<link>` tags |
| Logic | `panel.js`, `world_editor.js`, `saves.js`, `bots.js`, `pilot.js` | ~8,200 lines of plain JS: global functions shared across files, a hand-made `h()` hyperscript helper, one `renderX()` per page |
| Styles | `panel.css`, `world_editor.css`, `saves.css`, `bots.css`, `pilot.css` | ~2,300 lines of plain CSS with custom properties |
| Translations | `ui/<code>.json` (7 languages) | Keyed by the English text. Python reads the same files (`lang.py`), and the browser loads them at runtime with `fetch(code + '.json')` |
| Images | `ui/images/**` (~150 `.webp`), `icon.png`, `icon.ico` | Python also uses `icon.png` and `icon.ico` for the desktop shortcut |

How the page reaches the user (`panel.py`):

* `ThreadingHTTPServer` on `127.0.0.1:8077`. `do_GET` serves any file under `UI_DIR`. In `index.html` it replaces
  `{{BELIRTEC}}` with the session token, which the JS reads from `<meta name="panel-token">` and sends as
  `X-Panel-Token`.
* Every UI response has `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'`.
  Inline scripts and `eval` are therefore forbidden.
* The window is Edge or Chrome in `--app` mode, so the browser is always a current Chromium.
* POSTs are rejected unless `Origin` equals `http://<Host>`, and every request is rejected unless `Host` is
  `127.0.0.1` or `localhost`.

How players get updates (`updater.py`): **directly from the source tree of `main`.** There are two modes. With a git
clone, `git fetch` plus `merge --ff-only`. With a ZIP download or no git, it downloads the zipball of the newest commit
on `main`, writes the changed files, and removes files that the new version no longer has. There are no release
artifacts. **This is the constraint that decides the design:** whatever the panel serves has to exist in the source
tree of every commit on `main`.

## 2. Checked in a spike

I built a throwaway Vite 7 + `@vitejs/plugin-vue` 6 + Vue 3.5 + TypeScript 5.9 (`vue-tsc`) + Tailwind 4
(`@tailwindcss/vite`) app and served its `dist/` with a small Python server that sends the panel's exact CSP header.
Results:

* **CSP:** works unchanged. Vite compiles SFC templates ahead of time, so the runtime-only Vue build needs no `eval`.
  The output has no inline `<script>`, only `<script type="module" src="./assets/index-<hash>.js">` and a `<link>` to
  the hashed CSS. In Chromium, clicks were reactive, Tailwind classes applied, and the console showed no CSP
  violations.
* **Token injection:** `<meta name="panel-token" content="{{BELIRTEC}}">` passes through `vite build` untouched, so
  `panel.py`'s replace still works.
* **Size:** Vue runtime plus a small component is 66 KB, or 26 KB gzipped. Tailwind ships only the classes in use. For
  comparison, the current hand-written JS is several hundred KB.
* **Build time:** under 1 s for the spike. The full panel should build in a few seconds.
* **Browser target:** Chromium `--app` only, so ES2022 output with no legacy plugin.

## 3. Proposed layout

```
server/panel/
  ui/                     # unchanged role: static files Python also uses
    images/**             # served as-is (not run through Vite, so they are not duplicated in git)
    <code>.json           # translations: still read by lang.py and fetched at runtime
    icon.png, icon.ico
    dist/                 # ← BUILD OUTPUT, committed (index.html + assets/<name>-<hash>.js|css)
  web/                    # ← NEW: the Vite project (contributors only)
    package.json, package-lock.json, vite.config.ts, tsconfig.json
    index.html
    src/
      main.ts, App.vue
      api.ts              # typed api()/act(), the token, 403→reload (today's api() in panel.js)
      i18n.ts             # T(), N(), setLang(): same JSON files, same English-key scheme
      pages/PlayPage.vue, SavesPage.vue, WorldEditor/…, Bots/…, Pilot/…
      components/…
      style.css           # @import "tailwindcss" + @theme mapped to the current CSS variables
```

`web/node_modules/` goes into `.gitignore`. The updater cannot touch it: in ZIP mode it only removes files that the
*old version* listed.

### Changes in `panel.py`

```python
UI_DIR   = os.path.join(PANEL_DIR, 'ui')
DIST_DIR = os.path.join(UI_DIR, 'dist')

# do_GET, in place of the current UI_DIR lookup:
name = 'index.html' if u.path in ('/', '/index.html') else u.path.lstrip('/')
for root in (DIST_DIR, UI_DIR):                  # built app first, then images / translations / icons
    p = os.path.normpath(os.path.join(root, name))
    if p.startswith(root + os.sep) and os.path.isfile(p):
        break
else:
    return self._send(404, b'none', 'text/plain')
...
cache = {'Cache-Control': 'max-age=31536000, immutable'} if name.startswith('assets/') else {}   # hashed names
```

The CSP, token, Host and Origin checks all stay as they are.

## 4. Keeping it "just Python" for players

| Who | Needs Node? | Workflow |
|---|---|---|
| Player (ZIP or git clone) | **No** | Unchanged. `ui/dist/` is in the tree, the panel serves it, the updater ships it like any other file. |
| Translator | **No** | Edits `ui/<code>.json` as today; the dictionaries stay runtime JSON and are not bundled. |
| Python or server contributor | **No** | Unchanged. |
| UI contributor | **Yes**, Node 20+ | `cd server/panel/web && npm ci && npm run dev`, change things, `npm run build`, commit `src/` **and** `ui/dist/`. |

The only population that gets a new requirement is people who edit the UI. That is the same trade the project already
made with the C# plugin: you need the .NET SDK to change `OpenOrbitPatch.dll`, not to use it.

### Making the committed build trustworthy

The risk of committing build output is a `dist/` that does not match `src/`: someone forgets to rebuild, or a merge
conflict gets resolved badly. Mitigations:

1. **CI check** (the repository's first GitHub Actions workflow). On every PR that touches `server/panel/web/**` or
   `server/panel/ui/dist/**`, run `npm ci && npm run build && git diff --exit-code server/panel/ui/dist`. Vite output
   is deterministic for a given lockfile, so any difference means the committed build is stale. The same job runs
   `vue-tsc --noEmit`, which gives the UI type checking for free.
2. **Contributors commit `dist/` in their PR.** The alternative is a bot that builds and commits after the merge. It
   was considered and rejected: the updater installs the newest commit on `main`, so between the source commit and the
   bot's commit a player could receive new Python with an old UI.
3. `.gitattributes`: `server/panel/ui/dist/** linguist-generated=true -diff`. GitHub then collapses it in PR diffs and
   leaves it out of language statistics. On a merge conflict in `dist/`, the answer is always to rebuild, never to
   merge by hand.
4. Hashed file names mean an old `assets/*.js` is never served next to a new `index.html`. The ZIP-mode updater
   already removes files that the new version no longer contains, so stale assets do not pile up.

### Dev loop

Vite's dev server gives instant HMR, and it proxies the panel's API and runtime files to the real panel on port 8077.
Two details are needed because of the panel's security checks:

```ts
// server/panel/web/vite.config.ts
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

const PANEL = 'http://127.0.0.1:8077'

// the page needs the running panel's token: read it from the panel's own index.html
const panelToken = (): Plugin => ({
  name: 'panel-token',
  apply: 'serve',
  async transformIndexHtml(html) {
    const page = await (await fetch(PANEL + '/')).text()
    const token = /name="panel-token" content="([^"]+)"/.exec(page)?.[1] ?? ''
    return html.replace('{{BELIRTEC}}', token)
  },
})

const toPanel = {
  target: PANEL,
  changeOrigin: true,                                     // Host: 127.0.0.1:8077 (panel's _host_ok)
  configure: (proxy: any) => proxy.on('proxyReq', (req: any) => {
    if (req.getHeader('origin')) req.setHeader('origin', PANEL)   // panel's POST Origin check
  }),
}

export default defineConfig({
  base: './',
  publicDir: false,                                       // images / json are served by the panel, not copied
  plugins: [vue(), tailwindcss(), panelToken()],
  build: { outDir: '../ui/dist', emptyOutDir: true, target: 'es2022' },
  server: {
    proxy: { '/api': toPanel, '/images': toPanel, '/game_images': toPanel, '/season_banner': toPanel,
             '^/[a-z]{2}\\.json$': toPanel, '/icon.png': toPanel },
  },
})
```

Run the panel as usual, then run `npm run dev` and open `http://localhost:5173`. The `fetch()` calls already use
same-origin relative paths such as `/api/...`, so `api.ts` needs no dev-only branch.

## 5. Migrating page by page

A rewrite of all ~10,500 lines at once would be a long-lived branch that conflicts with every UI PR. The current code
is already split into one `renderX()` per page behind `go(id)`, which allows a gradual "strangler" migration:

1. **Shell PR, no visible change.** Add `web/`, the build, the CI check and the `panel.py` lookup. The Vite
   `index.html` keeps loading the legacy scripts and CSS. They move to `ui/legacy/` and load as classic scripts, which
   the CSP allows because they are same-origin, so they keep their globals. The Vue entry only adds a small bridge:
   `window.mountVuePage(id, el)`.
2. **One page per PR.** In `panel.js`, `go(id)` checks a registry. If the page has been ported, it calls
   `mountVuePage(id, contentEl)` and unmounts on leave. Otherwise it calls the old `renderX()`. Good first candidates
   are small, self-contained pages: Panel, Server, Client, Events. The heavy editors (World editor, Saves editor,
   Pilot) go last.
3. **Shared state.** `S.state` (filled by the 0.5 to 1.5 s `/api/status` poll) moves into a reactive store that both
   worlds read, by putting `window.S = reactive(...)` on the bridge. A ported page then updates itself with no manual
   re-render. Pinia is optional; a single `reactive()` store is enough.
4. **Tailwind next to the legacy CSS.** While both worlds share the page, import Tailwind **without Preflight**
   (`@import "tailwindcss/theme"; @import "tailwindcss/utilities";`). Optionally add a `tw:` prefix so utilities such
   as `.hidden` or `.flex` cannot collide with the legacy class names. Map the existing design tokens (colours, radii,
   company colours MMO/EIC/VRU) into `@theme` so both use the same palette. When the last legacy page is gone, turn on
   Preflight and delete `ui/legacy/`.
5. **i18n stays compatible.** `i18n.ts` exports the same `T(s, ...args)` and `N(s)` with the same `{0}` placeholders,
   and loads the same `<code>.json`. Vue templates call `T('Play')`, so every existing translation keeps working and
   `python lang.py <code>` stays the source of truth for missing texts. Changing the language becomes a reactive ref
   instead of a full re-render.

Each step ships a working panel, so the updater can deliver any commit in between.

## 6. Alternatives considered

| Option | Why not |
|---|---|
| **Release artifacts** (CI builds `dist/` and attaches it to a GitHub Release; the updater downloads it) | Breaks *Code › Download ZIP* and `git clone`, which are the two install methods in the README, because neither would contain a UI. It also needs a rewrite of `updater.py` and a release process the project does not have. |
| **Build at first launch** | Would need Node on every player's machine. That violates the requirement. |
| **No-build Vue** (vendored `vue.esm-browser.prod.js` + import maps, no SFC/TS) | Players need no build, and neither do contributors. But Vue's in-browser template compiler needs `'unsafe-eval'` in the CSP. There is also no TypeScript (JSDoc at best) and no Tailwind (its Play CDN compiles at runtime and is not meant for production). It is a fallback if the maintainers refuse any Node tooling. |
| **Tailwind only** (standalone CLI binary, no Node) plus the current JS | Lowest cost, and it would give the styling benefits. But it does not deliver Vue or TS, which are the main goal: structure and types for 8k lines of global functions. |

## 7. Costs and risks

* **A new toolchain for UI contributors.** Node, npm, `package-lock.json`, and dependency updates (Renovate or
  Dependabot recommended). The supply-chain exposure is limited to developer machines and CI, because only the built
  files reach players.
* **The repository's first CI.** It is needed for the `dist/` freshness check, and it is a net gain anyway.
* **PR noise.** `dist/` changes in every UI PR. `.gitattributes` collapses those diffs on GitHub.
* **Effort.** The shell plus the first ported page should take a few days. The full port of ~8,200 lines of JS and
  ~2,300 lines of CSS is a multi-week effort, done incrementally. The World editor (`world_editor.js`, 1.5k lines) and
  the save editor flows are the largest pieces.
* **Behaviour preserved by the shell:** token refresh on panel restart (403 → reload), the `/api/closed` close mark and
  heartbeat, and the language guess from `navigator.languages` all move into `api.ts` and `main.ts` unchanged.

## 8. Recommendation

Go ahead, starting with the shell PR in §5.1 together with the CI check. It changes nothing for players and proves the
build, update and dev-proxy path end to end. Then port one page per PR, smallest first.
