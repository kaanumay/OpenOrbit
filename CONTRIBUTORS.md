# CONTRIBUTORS.md

How to contribute to OpenOrbit. It is written for AI coding agents (Claude Code, Codex, Copilot, Cursor, Gemini …), since most
contributions are made with one, and it applies the same way to people. Read all of it before you change anything. The
maintainer works by these rules; a pull request that ignores them is sent back or rewritten.

OpenOrbit runs the official DarkOrbit Unity client against a local, single-player Python server, with a desktop panel to
start and tune it. It does not ship or modify the game: the panel downloads the official client and loads a few client fixes
through a BepInEx plugin.

## The short version

1. One topic per pull request, branched from the current upstream `main`.
2. Every change comes with a test, and **the full test suite passes before you open the PR**
   (`python tests/run_tests.py`). Paste its summary line into the PR description.
3. Gameplay or panel changes are also tried in the running game or panel, the way a player uses them.
4. Never commit `server/panel/plugin/OpenOrbitPatch.dll`. The maintainer builds it from the merged sources.
5. Never add personal agent files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.github/copilot-instructions.md` …).
   This file is the only shared agent guide; propose changes to it in a PR of its own.
6. Code, comments, commit messages and PR text are English. Panel texts exist in all 8 languages.
7. Values in the game data come from a source, and the PR names it.

## Repository layout

| Path | What |
|---|---|
| `OpenOrbit Panel.pyw` | Entry point: opens the panel (`server/panel/panel.py`) |
| `server/` | Game server (`game.py`), web server (`web.py`) and one module per game system |
| `server/data/` | Game data (JSON). `protocol.json` and `protocol_read.json` are generated from the client: never edit them by hand |
| `server/bot/` | Bot players: behaviour, tactics, chat, the optional language model |
| `server/panel/` | Desktop panel: Python backend (`panel.py`) and the web UI (`ui/`) |
| `server/panel/ui/<lang>.json` | Panel translations (8 languages) |
| `server/panel/plugin/` | BepInEx client plugin (C#). Its `OpenOrbitPatch.dll` is built by the maintainer |
| `server/test/` | Script tests: one file per system, plain `assert`s |
| `docs/modding/` | Guide for mod authors and the example mod that the tests run (`server/mods.py`, `server/panel/mod_store.py`, `plugin/Modding.cs`) |
| `tests/` | unittest tests and the test runner `run_tests.py` |
| `tools/il2cpp/` | Reads the client's `GameAssembly.dll`: protocol extraction, symbols, disassembly helpers |
| `server/save/`, `server/logs/` | The player's saves and logs: git-ignored, never commit, edit or delete them |

## Tests

Two suites, one runner. Run it from the repository root:

```
python tests/run_tests.py                  # the full suite (parallel jobs = half the cores)
python tests/run_tests.py gate bot_        # only the jobs whose name contains "gate" or "bot_"
python tests/run_tests.py --failed         # only what failed last time
python tests/run_tests.py --entries        # list the jobs without running them
python tests/run_tests.py -j 2 -v          # 2 jobs at once, print every job
```

- While you work, run the tests of the area you touch (a name filter). **Before the PR, run the full suite.** It ends with
  `OK: <passed>/<jobs> jobs passed, <n> skipped …` or `FAILED: …` plus the failing jobs. Only `OK` may be submitted.
- **A failing test is never "unrelated".** Find out why it fails. If your change broke it, fix your change. If the test's
  expectation is outdated because of an intended change, update the test and say so in the PR. If it also fails on a clean
  `main`, fix it or report it in the PR with the cause; don't leave it silently red. A test that fails only sometimes is
  investigated too: run it alone a few times and fix the race or the timing it depends on.
- **Skipped jobs** need files that only the maintainer's machine has (research notes, recordings of the official server, the
  client source rewrite, local tools). Skipping is fine; the maintainer runs them on merge. Don't make a test skip to hide a
  failure.
- The runner gives each job a temporary save and log folder (`OO_SAVE_DIR`, `OO_LOG_DIR`). If you run a test or a server
  module outside the runner, set both to temporary folders first, or the code writes to the real `server/save/` and may
  migrate the player's saves.
- Tests need no client, no network and no fixed ports. They run the server code headless: a real `World`, sessions talking
  the real protocol, temporary profiles.

### Writing tests

- New behaviour and every bug fix get a test that fails without the change. Put it in the file of that system
  (`server/test/test_<system>.py` or `tests/test_<system>.py`), or start a new file named after the system or the feature
  (`test_pet_cargo_trader.py`), never after a date, a ticket letter or an agent.
- `server/test/` files are scripts: `main()` with plain `assert`s, run as `python -I <file>` from that folder; they put their
  folder and `server/` on `sys.path` themselves. `tests/` files are `unittest.TestCase` classes; the runner runs each class
  as one job, so keep a class focused and fast.
- A test that needs a local-only file guards itself: `local_only.require(...)` in a script test, `@local_only.needs(...)` in a
  unittest test (`server/test/local_only.py`, `tests/local_only.py`). Guard only the part that needs the file.
- English names, docstrings, comments and messages. Turkish (or other) strings stay only where they are test data: a
  translation, a bot chat line in that language, a name from the game.
- Assert the observable result (what the client receives, what the profile stores), with the source of the expected value in
  a comment when it comes from the game (wiki page, forum post, a recording of the official server).

## Working rules

- **Python 3.10+, standard library only** for the server and the panel. Optional developer tools may need packages (e.g.
  `capstone` for `tools/il2cpp`); only those tools import them.
- **Run Python with `-I`** (isolated mode), as the panel and the launcher do. Modules put their own folder on `sys.path`.
- **Keep each file's line endings** (most sources are CRLF, some LF). `sed -i` in Git Bash and editors set to LF convert whole
  files. In Python read and write with `newline=''`. After any scripted edit check `git diff --stat`: a one-line change must
  not show the whole file as changed.
- **Make the smallest change that solves the task.** Don't reformat, rename or refactor code the task doesn't need. Mention
  an unrelated problem in the PR instead of fixing it on the side, or fix it in its own PR.
- **Panel texts in 8 languages.** User-facing strings are written in English in the code (`_()` in Python, `T()` in the UI
  scripts) and the English text is the key in `server/panel/ui/<lang>.json`. Add every new or changed text to all of
  `tr, en, de, es, fr, pl, pt, ru`, and remove texts that are no longer used. Placeholders: `%s` in Python texts, `{0}` `{1}`
  in UI texts. `server/panel/lang.py` has the rules, and the tests check them.
- **The panel's UI scripts share one global scope** (classic scripts loaded by `server/panel/ui/index.html`). A new top-level
  name must not exist in another script, or that script fails to load. Check with `node --check` and reload the page.
- **Game data comes from sources:** the client's own data and code, the official wiki, the official forum, recordings of the
  official server. Say in the PR where each new or changed value comes from. When there is no source and a value is an
  adaptation for single-player, say so in the data's description or next to the code, as the existing files do.
- **Saves must keep loading.** A change to the profile format goes through `server/save_migration.py`; an existing save must
  load unchanged after your change.
- **The client is not modified.** Client-side fixes go into the BepInEx plugin, which hooks methods at runtime. Build it
  locally to test (`dotnet build server/panel/plugin -c Release "-p:ClientDir=<client folder>"`), check that every patch
  loads (`<client>/BepInEx/LogOutput.log` has one `client patch: <name>` line per `Apply("...")` in `Patches.cs`, and no
  `client patch not applied`), then restore the DLL before committing: `git restore server/panel/plugin/OpenOrbitPatch.dll`.
  Commit only the C# sources.
- **Never connect anything to the official game servers.** The panel downloads the client from the official CDN with one
  connection; parallel range requests get the IP blocked. Don't add other network access to the server or the panel.
- **Leave the user's machine as you found it.** Close only the game, server and panel processes you started. Don't touch
  `server/save/`, `server/logs/`, downloaded clients (`DarkOrbit_Version*/`) or generated protocol versions
  (`server/data/protocols/`).
- Code, comments, log lines and plugin messages are in English. The Turkish that remains is there on purpose: translations,
  chat recognition, and names that saves, the protocol or old installs still use. Don't rename those.

## Checking a change in the game

Tests prove the server logic; a gameplay or panel change is also checked where the player meets it.

- **Panel:** start it without a window (`python -I server/panel/panel.py --no-window`, then `http://127.0.0.1:8077`), open
  the page you changed, and look at it in at least one other language than English. Check the Play page still works.
- **Game:** play from the panel with a copy of a save (or a fresh pilot), do what the change is about, and read
  `server/logs/gs.log`: `<-` client requests, `->` replies, and no tracebacks.
- If the player's own game or panel is open, ask them to close it first; never drive their mouse and keyboard.
- Say in the PR what you checked in the game and what you could not.

## Bug reports

Handle reports one at a time: write down what the player saw and what they expected, reproduce it on the current `main`,
compare the expected mechanic with the official wiki and the forum, then fix it with a test that reproduces it. A report
that turns out to be the original game's behaviour is answered, not "fixed".

## Commits and pull requests

- **Branch** from the current upstream `main` (`git fetch upstream && git switch -c <topic> upstream/main`). Rebase on
  `main` instead of merging it into your branch.
- **Commit messages:** an English title in the imperative, starting with the area it touches, then a colon:
  `Bots: bulk edit, reset and delete from the roster`, `Assembly: show a world's upgrade bonus per level in the client`.
  At most ~72 characters, no trailing period, no type prefixes (`feat:`, `fix(...)`). The body (wrapped at ~100 columns)
  says what changed and why, and anything a reviewer must know: a changed save format, a data source, a hand-made value.
- One logical change per commit; no unrelated changes, no generated noise (caches, logs, saves, `__pycache__`).
- **The PR description** says: what changed and why; where new game values come from; the full-suite summary line; what
  you checked in the game or panel; what is left for later. Keep it short.
- The maintainer reviews every line, runs the full suite and a live test, and merges with a merge commit. Binary files,
  minified or obfuscated code, new network endpoints and new dependencies are not accepted without a discussion first.

## A new client version

When a new DarkOrbit client is released, follow `.claude/skills/update-game-version/SKILL.md`: regenerate the protocol from
the client, bump the version strings, update the client-specific test values, and check the plugin. The maintainer rebuilds
the DLL.
