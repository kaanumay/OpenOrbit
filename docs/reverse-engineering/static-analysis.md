# Reading the client's code

From a question about the client to the few instructions that answer it. Needs the client; without one, only the first section works.

## Messages (no client needed)

`server/data/protocol.json` has every message: id, fields with type and object offset. `protocol_read.json` has the order on the wire
and the bit rotation of each value. Both are generated. Print single messages, from the repository root:

```bash
python - Hellstorm <<'EOF'
import json, sys
for name, d in json.load(open('server/data/protocol.json', encoding='utf8')).items():
    if sys.argv[1].lower() in name.split('.')[-1].lower():
        print(d['id'], name.split('.')[-1], ', '.join('%s %s' % (t.split('.')[-1], f) for f, t, o in d['fields']))
EOF
```

The server never needs the rotations by hand: `protocol.encode_message(name, fields)` applies them.

## Setup

```bash
python -m pip install --user capstone
```

`OO_CLIENT` is the client folder (default: `DarkOrbit_Version<current>/` in the repository root). Run the tools without `-I`, which
hides user packages. The first run takes a few seconds and builds a symbol cache, `tools/il2cpp/symbols_<folder name>.pkl`. **It is tied
to the folder's name, not to its content**: delete it if a client was updated in place.

**No client?** The two files are enough. This reads them out of the zip on the official CDN (27 MB, about a minute). Ask the user first, and
never start it twice at the same time: parallel connections get the IP blocked.

```bash
python - <scratch folder> <<'EOF'
import os, sys, threading, zipfile
sys.path[:0] = ['server/panel', 'server']
import client_download as C
z = zipfile.ZipFile(C.HttpFile(C.URL, threading.Event()))
for i in z.infolist():
    if i.filename.endswith(('/GameAssembly.dll', '/global-metadata.dat')):
        print(z.extract(i, sys.argv[1]))
EOF
```

## `query.py`

`python tools/il2cpp/query.py <command> <name>`; a class may be written without its namespace.

| Command | Gives |
|---|---|
| `find Auction` | Classes and methods whose name contains the text |
| `type UIAuction` | Base class, fields with offsets, enum values, method signatures with addresses |
| `outline UIShopSystem.ReturnPriceName` | **Read this first**: only the named calls, strings, types, numbers and events (`enum`) of the method, in order. Includes the state machine of an async method |
| `asm UIShopSystem.ReturnPriceName` | The whole method with notes. `--from=<address> --max=N` for a part |
| `callers UIShopSystem.ReturnPriceName` | Direct calls, and methods that take its address (delegates) |
| `uses VersionRequest` | Methods that create a class, cast to it or read its static fields |
| `string msg_loot_error_generic` | Methods that use a string literal containing the text |
| `at GA+2ce54e` | The method at an address (VA or RVA), and those merged with it |

Join questions with `+` to load the files only once: `query.py type UIAuction + callers UIAuctionSystem.StartCountdown`.

`windows.py UIShop` shows the messages and requests of a window, with the way they take. `docs_check.py` compares this folder with a client (`README.md`, "After a client update"). The older tools stay useful for: `read_spec.py <protocol.json> NUL <Class>` (how the client reads one message; `/dev/null` outside
Windows), `profile_report.py <profile.log> --summary` (method names for the plugin's profiler) and the protocol update.

## From a symptom to a method

1. **On-screen text** → its localization key → `string <key>`. A key put together from parts is found only by its parts.
2. **A server message** `FooCommand` → `outline FooCommandHandler.Handle` → the `...System` methods it calls. Exceptions and ignored
   messages: `messages.md`.
3. **Old text protocol** `0|<key>|...` → the tables in `messages.md` → `outline` of the `Assemble...` method.
4. **A window** → `UI<Name>System` (code), `UI<Name>` (state), `UI<Name>ViewComponent` (buttons and texts). Clicks: `OnRegisterUIEvent`
   and the lambdas `<Method>b__N`.
5. **A click that sends something** → the `...Request` class → `uses FooRequest`.
6. **An exception in the client's log** → its stack names the method.
7. **Slow frames** → `[Diagnostics] Profiler = true` in `BepInEx/config/openorbit.patch.cfg`, then `profile_report.py`.

Before you rely on a method, run `callers`: it shows every overload, `merged: N`, and "nobody directly" (inlined, called through a pointer, or
dead). For async see below.

## Reading x86 IL2CPP code

| You see | It means |
|---|---|
| `[ebp + 8]`, `[ebp + 0xc]`, ... | Arguments from left to right. Instance method: `this` first. Static: the first parameter |
| One extra last argument, often 0 | The hidden `MethodInfo*` that IL2CPP adds to every method |
| Result in `eax`; `edx:eax`; `st(0)` | int, pointer or bool; 64-bit; float or double |
| A method returning a struct with a surprising first argument | The address where the result is written (sizes other than 1, 4 and 8 bytes) |
| `[reg + 8]` and up | Fields. An object starts with 8 bytes of header, so the first field is at 8: look the offset up with `type` |
| string: length at `+8`, characters at `+0xC` | UTF-16 |
| array: length at `+0xC`, elements at `+0x10` | `List<T>`: array at `+8`, count at `+0xC` |
| `mov eax, [obj]`, `push [eax + N + 4]`, `call [eax + N]` | Virtual call: the slot at offset N of the class |
| `cmp byte ptr [global], 0` at the start, then calls | One-time metadata setup. Skip it |
| `test reg, reg` / `je` to a call at the end | Null check that throws `NullReferenceException`. Skip it |
| `xor`/`ret` or a bare `ret` | An empty or constant method, very likely merged with others |

**Struct fields** are listed as if the struct were boxed: subtract 8 from the listed offset when it lies inside another object, array
or stack slot.

**Async methods** (`RunAsync`, `...Async`): the method itself only starts a state machine. The code is in `MoveNext` of the nested type
`<Name>d__N`.

**Inlined checks** look like a compare against numbers or a field of a static class in the middle of a method, without a call. `mov eax, [class]`,
`mov eax, [eax + 0x5c]`, `[eax + N]` reads the static field at offset N (`type` shows it).

## Traps in our tools

- **`outline` leaves things out.** It shows no conditions, no field access and no virtual calls. Read `asm` at the branch that matters before you
  claim why something happens.
- **"merged: N" next to a call** means that the name is only one of N methods with the same code. The real one may be another: the types and
  the arguments around it tell.
- **`callers` misses** virtual calls, delegates stored elsewhere, dispatcher tables and inlined copies, and can report a false hit inside data.
  An empty list does not prove that a method is never called. `uses` misses a static class whose methods were all inlined, and a
  method that only gets the class as a parameter, such as the handler of a message.
- **`asm` can run on** into unnamed helpers or a switch table after the method: garbage instructions mark the end.
- **An address of `00000000`** is a generic or abstract method: there is no code under this name. Look at the callers' `method Foo<Bar>` lines.
- **Names from `symbols.py`** (`Namespace.Class$$Method`, also in `profile_report.py`) leave out the outer class, so
  `<>c__DisplayClass27_0$$...` can belong to any of several classes. Its `disasm` stops at the first `ret`; `query.py` does neither.
- **Calls without a name** are IL2CPP runtime helpers, or generic code. For generics the name is in the `method` line just before.

## A decompiler for long methods

For a method of several hundred instructions, C-like output is shorter and easier to follow. The repository has no script for this,
and the options below have not been tried with this client:

- **Ghidra**, headless: import with `-noanalysis` (analysing the whole DLL takes very long), then decompile one function at its
  address in a `-postScript`. Set the names of called functions from `S.addr2name` in `symbols.py`.
- **Cpp2IL**: supports metadata 31 and 32-bit x86; the `isil` output is a readable pseudo-assembly per method, `diffable-cs` lists
  the signatures of every class. Write to a scratch folder and search it with `rg`. Never read it whole.
- **Il2CppDumper** 6.7.40 refuses metadata 31 (reported by users): check the tool's supported versions before you install one.

Decompiler output is a guess at types and names. Confirm the line that matters in the disassembly.
