# AGENTS.md

Guidance for AI coding agents (Claude Code, Copilot, Codex, Cursor …) working on OpenOrbit. Humans are welcome to read it too.

OpenOrbit is a local, single-player server for the official DarkOrbit Unity client, with a desktop panel to run and tune it. It
does not ship or modify the game: the panel downloads the official client and loads a few client fixes through BepInEx.

## Commits and pull requests: Conventional Commits

**Every commit message and every pull request title follows [Conventional Commits](https://www.conventionalcommits.org/).**

```
<type>(<optional scope>): <summary>

<optional body: what changed and why, wrapped at ~100 columns>

<optional footers: BREAKING CHANGE: …, Refs #123, Co-Authored-By: …>
```

- **Types:** `feat` (new behaviour), `fix` (bug fix), `perf`, `refactor` (no behaviour change), `docs`, `test`, `build`
  (built artifacts, e.g. a rebuilt `OpenOrbitPatch.dll`, packaging), `ci`, `chore` (maintenance, version bumps, data
  refreshes), `style`, `revert`.
- **Scopes** (optional, lowercase, the area touched): `server`, `panel`, `plugin`, `protocol`, `client`, `bots`, `auto-mode`,
  `world-editor`, `save-editor`, `combat`, `quests`, `events`, `shop`, `i18n`, `tools`, `docs`. Use a game system name
  (`assembly`, `skylab`, `cbs`, `galaxy-gates` …) when that is clearer.
- **Summary:** imperative mood, lowercase start, no trailing period, at most ~72 characters, and a space after the colon:
  `fix(combat): stop double damage on Hellstorm salvos`. Not `Fixed combat.` and not `fix(combat)stop …`.
- **Breaking changes** (old saves or old clients no longer work, removed settings): `!` after the type or scope and a
  `BREAKING CHANGE:` footer. Example: `feat(protocol)!: support client 1.1.120`.
- One logical change per commit. A rebuilt plugin DLL may go in its own `build(plugin): …` commit or with the source change
  that needs it, but never with unrelated work.
- **PR titles use the same format.** A squash merge uses the title as the commit message. The PR body says what changed and
  why, how it was tested, and what is left for later. Keep it short; link related PRs and issues.
- No `Merge branch …` noise on topic branches: rebase on the target branch instead of merging it in.

## Repository layout

| Path | What |
|---|---|
| `OpenOrbit Panel.pyw` | Entry point: opens the panel (`server/panel/panel.py`) |
| `server/` | Game server (`game.py`, TCP 8081), web server (`web.py`, HTTP 8090) and one module per game system |
| `server/data/` | Game data (JSON). `protocol.json` / `protocol_read.json` are generated from the client: never edit them by hand |
| `server/bot/` | Bot players (behaviour, chat, optional language model) |
| `server/panel/` | Desktop panel: Python backend (`panel.py`) and web UI (`ui/`) |
| `server/panel/ui/<lang>.json` | Translations of the panel (8 languages) |
| `server/panel/plugin/` | BepInEx client plugin (C#) and its built `OpenOrbitPatch.dll` (committed) |
| `tools/il2cpp/` | Reads the client's `GameAssembly.dll`: protocol extraction, symbols, disassembly helpers |
| `server/save/`, `server/logs/` | The user's saves and logs: git-ignored, never commit or delete them |

## Working rules

- **Python 3.10+, standard library only.** `pyproject.toml` has no dependencies; keep it that way for the server and the panel.
  Optional dev tools (e.g. `capstone` for `tools/il2cpp`) are mentioned in the docs and imported only by those tools.
- **Run Python with `-I`** (isolated mode), as the panel and the launcher do: `python -I server/game.py …`. Modules put their
  own folder on `sys.path`. Note that `-I` also ignores user-site packages and `PYTHONIOENCODING`.
- **Line endings:** most source files are CRLF, some are LF; keep each file's own. Tools that rewrite files (`sed -i` in Git
  Bash, editors set to LF) can silently convert a whole file. Check `git diff --stat` after editing: a one-line change must
  not show the whole file as changed. In Python, read and write with `newline=''` to keep them as they are.
- **Comments and docstrings in English.** Some log messages and plugin strings are still Turkish (the project's first
  language), e.g. `istemci yaması:` in the plugin log. Don't translate strings that other code or docs search for.
- **Panel texts are translated.** User-facing panel strings are written in English in the code (`_()` in Python, `T()` in
  `panel.js`) and the English text is the key in `server/panel/ui/<lang>.json`. When you add or change one, add it to every
  language file. Every key must exist in `tr.json`. Format: `%s` in Python texts, `{0}` `{1}` in UI texts.
- **Game data comes from sources.** Values in `server/data/` cite their source (the client's code, the official wiki, the
  forum, recordings of the official server). When a value is an adaptation (a guess where no source exists), say so in the
  data's `_description` or next to the code, as the existing files do.
- **Saves must keep working.** Profile changes go through `save_migration.py`; never break loading an existing save.
- **The client is not modified.** Fixes go into the BepInEx plugin (`server/panel/plugin`), which hooks methods at runtime.
  After changing plugin sources, rebuild the DLL
  (`dotnet build server/panel/plugin -c Release -p:ClientDir=<client folder>`) and commit it. Check that the patch loads:
  `<client>/BepInEx/LogOutput.log` has an `istemci yaması: <name>` line per patch, or `istemci yaması uygulanmadı`.
- **New client version:** follow `.claude/skills/update-game-version/SKILL.md` (protocol regeneration, plugin rebuild,
  version strings).
- **No automated test suite is in the repo.** Check your work: `python -I -m py_compile` on edited files, load what you changed
  (e.g. `cd server && python -c "import protocol; protocol.Spec()"`), and for gameplay changes run the game from the panel and
  read `server/logs/gs.log` (`<-` = client requests, `->` = replies, tracebacks). Say in the PR what you tested and what not.
- **Leave the user's environment as you found it.** Don't commit `server/save/`, `server/logs/`, downloaded clients
  (`DarkOrbit_Version*/`, `client_downloading/`) or generated protocol versions (`server/data/protocols/`). Close any game
  or server process you start.
- **Official servers and CDN:** the client is downloaded from the official CDN. Download with one connection: parallel
  range requests get the IP blocked (HTTP 403) for a long time. Never connect the client or tools to the official game servers.

## Remotes and branches

- Upstream: `kaanumay/OpenOrbit` (`main`). Contributors work on a fork and open PRs to upstream `main`.
- Start topic branches from the **current upstream `main`** (`git fetch upstream && git switch -c <type>/<topic> upstream/main`),
  not from a stale local `main` or an already-merged branch. Name branches after the commit type: `feat/…`, `fix/…`,
  `chore/…`.
- A conflict on the binary `OpenOrbitPatch.dll` is resolved by rebuilding it from the merged sources, never by picking one side.
