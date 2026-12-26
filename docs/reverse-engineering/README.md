# Reverse engineering the client

How to find out what the DarkOrbit Unity client does, and how to change it. For AI agents and for people new to this.
The contribution rules are in `CONTRIBUTORS.md`; a new client version is handled by
`.claude/skills/update-game-version/SKILL.md`. This folder does not repeat them.

Checked against client **1.1.121**. If the current client (`SUPPORTED` in `server/panel/client.py`) is newer, see "After a client update" below.

Claude Code loads this guide by itself when a task needs it (skill `reverse-engineer`), or by hand: `/reverse-engineer <task>`. With any other
agent, tell it to read this file first.

Read only the file you need:

| File | Read it when |
|---|---|
| this one | first: the facts that decide the approach |
| [`client-map.md`](client-map.md) | you need to know which client class does something |
| [`windows.md`](windows.md) | a window is empty or wrong, or a button does nothing |
| [`static-analysis.md`](static-analysis.md) | you need to read the client's code (`GameAssembly.dll`) |
| [`plugin.md`](plugin.md) | you write or debug a patch in `server/panel/plugin/` |
| [`messages.md`](messages.md) | the server sends something and nothing happens, or before you send something new |

## What the client is

| Fact | Consequence |
|---|---|
| Unity 2022.3.58, **IL2CPP** | The C# was compiled to machine code. There is no `Assembly-CSharp.dll` with method bodies: ILSpy or dnSpy cannot show the game's logic |
| **32-bit x86** | Code runs in `GameAssembly.dll`. Most IL2CPP guides assume x64 or ARM64: offsets, registers and calling convention differ. About 4 GB of address space, which long sessions can exhaust (`MemoryGuard.cs`) |
| `global-metadata.dat`, **version 31** | Holds the names of types, methods, fields and strings. Game class names are readable; many protocol enum names are obfuscated and change with each version |
| **BepInEx 6 + Il2CppInterop + HarmonyX** | Our C# plugin runs in a .NET runtime next to the game and hooks the machine code in memory. No game file is changed |
| Our server is Python | The server decides most of what the client shows. Many "client bugs" are a wrong or missing server message |

Exact versions: `BEPINEX` and `UNITY` in `server/panel/client_patch.py`, `SUPPORTED` in `server/panel/client.py`.

## Three things called "the DLL"

| File | What it is | Use it for |
|---|---|---|
| `<client>/GameAssembly.dll` | The game's real machine code | Finding out **how** something works |
| `<client>/BepInEx/interop/*.dll` | C# wrappers generated from the metadata. Each body only calls into `GameAssembly.dll` | Names, signatures, compile references. Never for logic |
| `server/panel/plugin/OpenOrbitPatch.dll` | Our plugin, built from the `.cs` files next to it | Changing behaviour. Do not commit it |

## Where to fix it

Take the first line that fits. A fix on the server needs no client, no DLL, and survives client updates.

1. **The server sends the wrong thing, or nothing** → fix the server. Check with `server/logs/gs.log` (`<-` request, `->` reply).
   Also check that the client listens: it ignores about 200 message classes without a word (`messages.md`).
2. **The client would do it if it got a message we never send** → send that message (`protocol.json`, `messages.md`).
3. **The client has the value built in** (recipes, ship stats, item levels) → the server sends the change, a patch applies it.
   Copy the pattern of `ShipStats.cs`.
4. **The client's own code is wrong or has no code for it** → a Harmony patch.
5. **A new window or asset** → reuse a window, prefab or sprite that is already in the client. The GM console was complete but
   switched off (`GmConsole.cs`).

## What newcomers miss

- **Read the server first.** Its comments already name over 100 client methods, with what they do.
- **A patch can load and still do nothing.** The compiler may have inlined the method into its callers, or the async method you
  hooked only starts a state machine. "Loaded" in the log is not "works".
- **One address can belong to many methods.** The linker merges identical functions. Patching a merged one hits all of them:
  `ClientDebugHelper.ShowGmWindow` shares its address with 1,876 other empty methods (client 1.1.121).
- **An exception in a patch does not crash or show.** It is written to the log, the original does not run, and the game gets `0` or
  `null` back. See `plugin.md`.
- **Two garbage collectors.** The game's does not see references held by C#, and an interop setter does not tell it about a
  stored object. Use `GameField.Set` for an object that only that field keeps alive.
- **RVA or VA?** VA = image base + RVA. The tools in `tools/il2cpp` print VAs, the profiler prints `GA+<rva>`, and older source
  comments use both. At run time Windows may load the DLL elsewhere: only the RVA stays the same.
- **Addresses last one client version.** Write down `Class.Method`, and the address only together with the version.
- **Obfuscated names are not stable either.** Neither are compiler-generated ones (`__c__DisplayClass27_0`, `_Foo_b__0`): 1.1.121
  moved one and broke a patch.

## What works where

| Task | Cloud session / no client | Computer with the client |
|---|---|---|
| Server code, tests, message fields (`server/data/protocol*.json`) | yes | yes |
| Editing plugin sources | yes, **not compiled** | yes |
| Disassembly (`tools/il2cpp`) | after fetching two files | yes, needs only `GameAssembly.dll`, `global-metadata.dat` and `capstone` |
| Building the plugin | no | yes, needs `<client>/BepInEx/interop` and the .NET SDK |
| Checking a patch in the game | no | yes |

Without a client, say which parts are not verified. Never invent a client method, field or offset: if no source comment, protocol
file or disassembly shows it, it is a guess and must be called one. A cloud session can fetch the two files it needs for disassembly
(27 MB instead of 3.9 GB, with the user's OK): `static-analysis.md`, "Setup".

## How sure are we?

Mark each finding, in comments and in the PR:

| Level | Evidence |
|---|---|
| **live** | Seen in the running game, or in a recording of the official server |
| **code** | Read in the machine code of the named version |
| **name** | Guessed from a class, method or string name. Fine as a lead, never as the reason for a fix |

## Spending few tokens

- `protocol.json` and `protocol_read.json` are about 480 KB **each**, `client_items.json` 1.1 MB. Never open them whole; query them
  (`static-analysis.md`).
- Search before you disassemble: `git grep -n "UIShopSystem" -- server`, then `git log -S UIShopSystem --oneline`.
- `query.py outline` before `query.py asm`: the calls and strings of a method are often the whole answer, in a tenth of the lines.
- Ask several questions in one run (`query.py find X + type Y`). Send long output to a scratch file and read the lines you need.
- Read the header comment of a plugin file before its code: it states the symptom, the cause and the method.
- Stop when the question is answered. You need the branch that decides, not the whole method.
- Save what you learned (below), so that the next agent does not pay for it again.

## After a client update

**Whoever moves OpenOrbit to a new client also updates this folder, in the same pull request.** `tests/test_reverse_engineering_docs.py` fails
until it is done.

1. `python tools/il2cpp/windows.py --write` (with `OO_CLIENT`) renews the table in `windows.md`. `python tools/il2cpp/docs_check.py` lists what no longer fits: ignored messages, requests never sent, names that are gone,
   plugin targets that are now merged or not called. Correct the documents until it says that they fit.
2. It does not read prose. Check the claims with numbers or conditions in `client-map.md` and `windows.md` again with `query.py` (start-up, windows, dropped
   moves and requests), and add new classes that others will look for.
3. Correct or delete what changed. No history of old versions: `git log` has it.
4. Only then set the new version in the "Checked against client" line of `README.md`, `client-map.md`, `messages.md` and `windows.md`. Never change that line
   without the check: the next agent relies on it.

## Keeping this folder useful

A new finding goes to **one** place:

| Finding | Place |
|---|---|
| Why a patch exists and how the client behaves there | Header comment of the plugin file |
| Which field or value a message needs | Comment next to the server code that sends it |
| A class or method that others will look for | A row in `client-map.md` |
| A trap in the tools, Harmony or IL2CPP | `static-analysis.md` or `plugin.md` |

Correct or delete a wrong line instead of adding a second one. Do not commit game code, decompiler output, interop DLLs or
assets; a few instructions quoted as evidence are fine.
