---
name: update-game-version
description: Update OpenOrbit to a new DarkOrbit Unity client version (1.1.119 -> 1.1.120 style bumps). Use when a new client is out, when the game logs in but does not respond, when the panel says the client version is not supported, or when asked to bump the client, protocol, or OpenOrbitPatch.dll.
---

# Updating OpenOrbit to a new DarkOrbit client version

A new client usually reshuffles the protocol (message ids, field order, obfuscated enum names). With a stale protocol table
the client still logs in but the game does not respond. The fix is to regenerate the protocol tables from the new client's
code, rebuild the BepInEx plugin against it, bump the version strings, and update `docs/reverse-engineering/`. Past bumps to copy from: `git log --grep "Client 1.1."`
(1.1.117 = rename only, 1.1.119 and 1.1.120 = new protocol).

Write `X` for the old version and `Y` for the new one below.

## 1. Get the new client

- Find the newest version: `curl -sI https://alicdn-oss-prod.darkorbit.com/release/archive/DarkOrbit_Version1.1.<n>.zip`
  (200 = exists, 404 = not published). Check `Last-Modified`.
- Don't update a client with the official `DarkorbitLauncher.exe`: it updates from the official servers, and the README
  tells players never to run it. Use a separate folder for the new client (`DarkOrbit_Version1.1.<n>/` in the repository
  root, git-ignored) and keep the old one until the bump is done.
- Downloading the ~3.9 GB zip (`server/panel/client_download.py`, `Downloader(..., url=...)`) needs the user's OK.
  Only use one connection (`start(fast=False)`): several parallel connections get the machine's IP blocked by the CDN with
  HTTP 403, on every file, for well over 10 minutes.
- Check the version: `python -c "import client; print(client.version_of(r'<folder>'))"` from `server/panel`.
- What the steps below need: `GameAssembly.dll` and `DarkOrbit_Data/il2cpp_data/Metadata/global-metadata.dat`.

## 2. Bump the version strings

Replace `X` with `Y` in the places that name the *current* version (`git grep -n "1\.1\.X"`). Leave the history notes
alone, such as "client 1.1.119: Xeno Resonators".

| File | What |
|---|---|
| `server/panel/client.py` | `SUPPORTED`, the docstring; `COMPATIBLE` lists older clients with the *same* protocol (empty if the ids changed) |
| `server/panel/client_download.py` | `URL` and the docstring |
| `server/game.py` | the 3 fallbacks in `server_info()` |
| `server/launcher.py` | `CLIENT` and the docstring |
| `tools/il2cpp/protocol_update.py` | `DEFAULT_VERSION` |
| `tools/il2cpp/symbols.py` | the default `ROOT` folder and the comment |
| `server/panel/plugin/OpenOrbitPatch.csproj` | default `ClientDir` |
| `README.md` | the badge, the requirements row, the notes paragraph about older clients, the files table |

Files are CRLF. In Git Bash, `sed -i` turns them into LF and the whole file shows as changed. Edit them with Python
(`open(..., newline='')`) or with the Edit tool, then check that `git diff --stat` shows only a few lines.

## 3. Regenerate the protocol

```bash
python -m pip install --user capstone            # once
python -I tools/il2cpp/protocol_update.py "<client folder>"      # generate + report, does not touch the active files
```

The output goes to `server/data/protocols/Y/` (git-ignored), with the report `protocol_diff_Y.md`. Read the report:

- **Changed id**: harmless. The server looks messages up by name.
- **Changed fields**: usually only order changes and new obfuscated enum type names, which the tables handle. To be sure,
  compare field *names* and primitive types between `server/data/protocol.json` and the new one per message. Any
  real rename/add/remove means grepping the server for that field.
- **Value conversions**: compare every `x` (bit-rotation) entry of `protocol_read.json`, old vs new, per (message, field).
  They have been the same so far; a field that only has one in the *old* file lost its conversion (see below).
- **Ambiguous fields** (`name?` in `protocol_read.json`): compare with the old file. The ones already there before are known
  and handled (`FIXES` in `server/protocol.py`). For a new one, see the next section.

### An int read right after a module (lost rotation)

`read_spec.py` cannot recover the rotation of an int that the client's `read()` reads right after a nested module. Such
fields are listed by hand in `MANUAL_X` in `tools/il2cpp/read_spec.py`. If the field order changed so that a new field now
comes after a module, disassemble the client's `read()`:

```python
# run from tools/il2cpp with OO_CLIENT="<client folder>", no -I (capstone is a user package)
import sys; sys.argv = ['x']
import read_spec as R
cls = 'net.bigpoint.darkorbit.com.module.<...>.<Class>'
ex = R.Extract(cls); print([(n, hex(o) if o is not None else o) for n, t, o in ex.all_fields])   # field -> offset
for i in R.func_insns(R.S.name2addr[cls + '$$read'])[-120:]:
    print('%x %s %s' % (i.address, i.mnemonic, i.op_str))
```

Each `call ecx` on reader slot `0x138` (ReadInt32) is followed by `shl eax, b` / `shr ecx, a` / `or` / `mov [ebx + ofs]`.
That gives `(a, b)` for the field at that offset. Add `('<Class>', '<field>'): (a, b)` to `MANUAL_X`. Also check that the fields
named in declaration order (`x?`) land on the right offsets. Then run the tool again.
`python read_spec.py <protocol.json> NUL <Class>` (from `tools/il2cpp`) prints one class's steps.

### Apply

`apply()` backs up the active files to `server/data/protocols/<active version>/`. The active version is
`server/data/protocols/version.txt`, or `DEFAULT_VERSION`, which step 2 has already bumped. So write the old version first,
so that the backup is named correctly:

```bash
printf '1.1.X\n' > server/data/protocols/version.txt
python -I tools/il2cpp/protocol_update.py --activate=1.1.Y
```

`CLIENT_HASH` in `server/protocol.py` is informational: the server echoes back what the client sends. After the first login
with the new client, take it from `server/logs/gs.log`: `<- VersionRequest(666) {version="..."}`.

## 4. Rebuild the BepInEx plugin (`server/panel/plugin/OpenOrbitPatch.dll`)

1. **Interop assemblies**: BepInEx generates them from `GameAssembly.dll`. After an update they are stale. The panel
   regenerates them on the next PLAY (`client_patch.ready()` compares a fingerprint). To do it now, use a windowless start:
   ```python
   # sys.path: server and server/panel; python -I
   import platform_compat, paths as PTH, client as IST, client_patch as PATCH
   from config import PanelConfig
   cmd, env = IST.command(PanelConfig(PTH.PANEL), folder, os.path.join(PTH.LOGS, 'client.log'))
   PATCH.warm_up(folder, cmd, env, PTH.LOGS)        # about 30 s, -> True
   ```
2. **Build**: `dotnet build server/panel/plugin -c Release "-p:ClientDir=<client folder>"`. Needs the .NET SDK. On success
   the build target copies the DLL next to the csproj.
3. **Fix compile errors**: renamed compiler-generated closures are typical (`__c__DisplayClassNN_0`). Find the new name in the
   IL2CPP symbols. From `tools/il2cpp` with `OO_CLIENT` set:
   `python -c "from il2types import S; print([n for n in S.name2addr if '<MethodName>' in n])"`.
4. **Check at runtime**: every patch logs `istemci yaması: <name>` in `<client>/BepInEx/LogOutput.log`, or
   `istemci yaması uygulanmadı (<name>)` with the exception. Patches looked up by string (`AccessTools.Method(type, "Name")`)
   are only checked here, not by the compiler. `client.command()` copies the new DLL into `<client>/BepInEx/plugins/`.
   A windowless start (`PATCH._hidden(...)` with `cmd + PATCH.WARMUP`, until `Chainloader startup complete` is in the log)
   checks it without opening a game window. The number of `istemci yaması:` lines must match the `Apply("...")` calls in
   `Patches.cs`.
5. Read the header comments of `GmConsole.cs` and the other plugin files that were written from a disassembly. If a
   behaviour depends on client internals that changed, test it in game.

## 5. Update the tests

Some tests pin the current client: the supported version, `CLIENT_HASH`, the protocol version file and addresses in the
live-test helpers. Find them with `git grep -n "1\.1\.X" server/test tests` and update the ones that name the *current*
version (not history notes). Then run the full suite from the repository root: `python tests/run_tests.py`. It must end
with `OK`.

## 6. Update the reverse-engineering documentation (required)

`docs/reverse-engineering/` describes the client, and other agents rely on it. It is part of every bump, also when the protocol did
not change:

1. With `OO_CLIENT="<client folder>"` (no `-I`, needs capstone): `python tools/il2cpp/windows.py --write` renews the table in
   `windows.md`, then `python tools/il2cpp/docs_check.py` lists ignored messages, requests
   that are never sent, names that are gone, and plugin targets that are now merged or not called. Correct the documents.
2. Follow "After a client update" in `docs/reverse-engineering/README.md` for what the tool cannot see, and add what you learned in
   the steps above.
3. Set `Y` in the "Checked against client" lines, only after the check. `tests/test_reverse_engineering_docs.py` fails until then.

## 7. New content in the client

A new client usually brings new items, ships, designs, aliens or settings. List them (compare the client's item and
language data of `X` and `Y`) and note them in the PR as follow-up work, or add them in their own PRs with tests. Don't mix
new content into the protocol bump.

## 8. Check and ship

- `python -I -m py_compile` on the edited Python files. Load the spec: `cd server && python -c "import protocol; protocol.Spec()"`.
- Live test: the user plays from the panel. Or, with their OK, start the servers (`launcher.start_servers([], <profile>)`) and
  the client (`processes.open_client`). `gs.log` should show `VersionRequest`, `LoginRequest` and a steady flow of `<-`
  requests without tracebacks. Afterwards, close only the processes you started.
- Branch from the **upstream** main (`upstream` = kaanumay/OpenOrbit, `origin` = the user's fork), not from a stale local
  branch.
- Don't commit `OpenOrbitPatch.dll`: build it to test, then `git restore server/panel/plugin/OpenOrbitPatch.dll`. The
  maintainer rebuilds it against the new client when merging. Commit the plugin sources (renamed closures etc.).
- Commit and PR title as in `CONTRIBUTORS.md`: `Client 1.1.Y: new protocol and plugin targets`. The body says that clients 1.1.X
  and older no longer connect (if the ids changed), what changed in the protocol, which fields were fixed by hand, which
  plugin targets were renamed, what changed in `docs/reverse-engineering/`, the full-suite summary line, and the new content left for follow-up PRs.
