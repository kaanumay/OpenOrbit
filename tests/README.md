# Tests

Two suites, one runner. From the repository root (Python 3.10+):

```sh
python tests/run_tests.py                 # the full suite; half the cores in parallel (at least two jobs)
python tests/run_tests.py -j 2 gate bot_  # jobs whose name contains 'gate' or 'bot_', two at once
python tests/run_tests.py --failed        # the jobs that failed last time
python tests/run_tests.py --max-count=10  # leave out the jobs that took longer than 10 seconds last time
python tests/run_tests.py --entries       # list the jobs with their last durations
python tests/run_tests.py -v              # print every finished job (and the reasons of skipped ones)
```

| Folder | Style | Job |
|---|---|---|
| `server/test/test_*.py` | script: `assert`s in `main()`, prints `OK` at the end | one process per file (`python -I <file>`) |
| `tests/test_*.py` | `unittest.TestCase` | one process per class; a class that took over 30 s last time is split into its test methods |

The runner starts the longest job first (durations in `tests/.durations.json`), gives every job its own temporary save and
log folder (`OO_SAVE_DIR`, `OO_LOG_DIR`) and prints the tail of a failed job's output at once. The exit code is 1 if any job
failed.

For one script: `python tests/run_tests.py server/test/test_gate_advanced`; for one class:
`python tests/run_tests.py test_bots.Decisions`. The filter is searched inside the job name; add `--entries` to see the
matches without running them.

Contributors run the full suite before every pull request; see `CONTRIBUTORS.md`.

## Local-only files

Some tests check the game data against files that are not in the repository: research notes (`belgeler/`), recordings of
the official server (`server/recording/`), the client source rewrite, local tools under `tools/` and downloaded clients.
Where those are missing the test is skipped, not failed: a script calls `local_only.require(...)` (prints `SKIP: <reason>`
and exits 0), a unittest test is decorated with `@local_only.needs(...)`. The runner counts such jobs as skipped.

## Writing a new test

- **Never touch the real save.** `paths.SAVE` is fixed on first import: set `os.environ.setdefault('OO_SAVE_DIR', ...)`
  before importing game modules (the shared setup in `test_pve_events` does this). Without it the name registry, clans and
  bot packs are written to `server/save`.
- **Don't depend on the calendar.** Events open by the real clock; use `event_calendar.configure(['x', '--event=none'])` and
  the `_on` wrapper of the other tests (see `test_pve_events.py`). The bot simulation also reads events from the calendar.
- **Don't wait for real time.** The world loop runs on the real clock. Unless you test the jump delay, set
  `map_links.JUMP_DELAY_SEC = 0.3` (the recorded 3.05 s waits on every jump); reset rate limits (e.g. the bot agent's 5 s
  `llm.last_decision`) instead of waiting for them.
- **Pass under load.** The suite runs many processes at once: leave a small margin on time limits, and use port 0.
- To profile: `python -m cProfile -s tottime <test>`. If a test sleeps, usually a `wait_for` is waiting for a real duration.

The native Hellstorm lookup test is optional: it runs when `HELLSTORM_NATIVE_DLL` points at a client's `GameAssembly.dll` and
Unicorn is installed, otherwise it is skipped.
