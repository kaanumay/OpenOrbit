# The client plugin

`server/panel/plugin/`: C# classes, one topic each, registered in `Plugin.Load()` in `Patches.cs`. BepInEx 6 loads the built DLL into
the game. This file is about writing a patch that works; building and checking are in
`.claude/skills/update-game-version/SKILL.md`, step 4.

## Before you write a patch

All answers must be known, or the patch is a guess:

- [ ] Can the server do it instead? (`README.md`, "Where to fix it")
- [ ] Which method decides, in which client version, and what shows it (**code** or **live**)?
- [ ] Is it the only method at its address ? `query.py callers` prints `merged: N` if not: then patch a caller.
- [ ] Is it really called there, not inlined (`query.py callers`)? Does every path that matters go through it?
- [ ] Async? A prefix runs before the start; a postfix runs when the method *returns its task*, not when the work is done.
- [ ] How often is it called? Per frame or per unit: no allocations, no logging, no file access.

If one is open, first make a log-only patch, play the case, read the log, and remove it again.

## Shape of a patch

```csharp
// <What the player sees, who reported it, date>. <Cause: Class.Method, how it was found, client version>. <What this patch does>.
using System;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class MyFix
{
    internal static ManualLogSource Log;
    static bool stopped;                        // after an error, for this session only: the client's own behaviour

    internal static void Apply(Harmony h)
    {
        var target = AccessTools.DeclaredMethod(typeof(SomeSystem), nameof(SomeSystem.SomeMethod));
        Plugin.Find(target);                    // throws if the target is missing: nothing is patched, the log says so
        h.Patch(target, prefix: new HarmonyMethod(typeof(MyFix), nameof(Before)));
    }

    static bool Before(SomeComponent self, ref bool __result)
    {
        if (stopped)
            return true;                        // true: run the original
        try
        {
            if (self == null || !self.IsMine)
                return true;
            __result = true;
            return false;                       // false: skip the original, the caller gets __result
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("my fix stopped for this session: " + e);
            return true;
        }
    }
}
```

In `Plugin.Load()`: `Apply("my fix", () => { MyFix.Log = Log; MyFix.Apply(h); });`

- Collect **all** targets before the first `h.Patch`, so that a missing one leaves nothing half patched.
- Prefer `nameof` to a string: the compiler then finds a renamed method. A string is only checked when the game starts.
- For overloads pass the parameter types: `AccessTools.Method(type, name, new[] { typeof(int) })`.
- Prefer a postfix to a prefix, and a prefix that returns `true` to one that skips the original.
- A flag set in a prefix is reset in a **finalizer**, which also runs after an exception (`ResearchPoints` in `Patches.cs`).
- Parameters are matched by name (`self`, `isFromServer`) or position (`__0`, `__1`). In static methods `__0` is the first parameter;
  most game methods are static `...System` methods whose first parameter is `self`.

## What Harmony cannot do here

Checked in the code of Il2CppInterop 1.5.3, the version the plugin runs with:

| Case | What happens |
|---|---|
| Your prefix or postfix **throws** | The exception is logged ("During invoking native->managed trampoline"), and the game gets the default value (`0`, `null`, `false`). After a throwing prefix the original has not run |
| Patching a **field** | In the interop a field looks like a property. Its getter and setter are not game methods: the patch never fires for the game's own code. Patch a method that reads or writes the field |
| **Transpiler** | It would edit the C# wrapper, not the game's machine code. Use a prefix and postfix |
| Patching an **inlined** method | The call you patched does not exist at that place. `IsAdminToolsDisabled` has no caller left in 1.1.121, so the patch on it in `GmConsole.cs` never fires; the rest of that file does the work |
| Patching a **merged** method | Hits every method at that address |
| A Unity method that was **stripped** from the build | It may be missing (`Mesh.GetVertexBuffer`), or compile and throw "Method unstripping failed" when called. Look for the `...Impl` or `..._Native` variant (`ShipModels.cs`) |

## Game objects in C#

An interop object is a C# wrapper around a pointer into the game.

- **Same object?** Compare `a.Pointer == b.Pointer`. The wrappers can differ.
- **Cast** with `obj.TryCast<T>()` (null if it fails) or `Cast<T>()`. C#'s `as` and `(T)` only look at the wrapper's type.
- **Keep it alive:** a wrapper you hold keeps its game object alive. A bare `IntPtr` does not. So keep the wrapper if you store something
  for later, and drop it when done: a static dictionary of wrappers is a memory leak in a 32-bit process.
- **Store a new object in a game field** with `GameField.Set(obj, "Field", value)`. The generated setter writes the pointer without
  telling the game's incremental garbage collector, which may then free an object still in use.
- **Destroyed Unity objects** compare equal to `null` with `==`. `?.` and `??` do not see that: use `== null` for a `GameObject`,
  component or `Transform` that may be gone.
- **Collections:** `Il2CppSystem.Collections.Generic.List<T>` is not C#'s `List<T>`. Do not change one while you loop over it.
- **Delegates:** `DelegateSupport.ConvertDelegate<UnityAction<bool>>(new Action<bool>(F))`. Parameter count and types must match exactly.
- **Threads:** call game and Unity code only on the main thread.

## Work that needs time or every frame

`AddComponent<MyWatcher>()` in `Load()` adds a component whose `Update()` runs every frame:

```csharp
public class MyWatcher : MonoBehaviour
{
    public MyWatcher(IntPtr p) : base(p) { }    // required
    void Update() { }
}
```

It must be a public class, not generic, with a full name used once. In `Update()` leave early when there is nothing to do, and stop for
the session after an error (`FrameWatch.cs`).

## Talking to the server

| Direction | How | Example |
|---|---|---|
| Server → plugin | A line of the old text protocol, `0\|OO?\|...`, sent with `legacy(...)`. The plugin takes it in a prefix on `NetConnectionHelper.OnData` and returns `false`; other lines return `true` | `ShipStats.cs` (`OOS`), `Recipes.cs` (`OOR`), `UpgradeLevels.cs` (`OOU`), `Modding.cs` (`OOM`, the mods' own texts) |
| Plugin → server | `NetConnectionHelper.SendLegacyModule(parts)`, handled at `LegacyModule` in `server/game.py` | `AutoEquip` (`AEQ`) |
| Panel → plugin | A JSON file in `<client>/BepInEx/openorbit/`, checked once a second (`mods.json`: only at the start) | `QuestTexts.cs`, `LegacyUpgrade.cs`, `Modding.cs` |
| Player's settings | `Config.Bind(...)` → `BepInEx/config/openorbit.patch.cfg` | `MemoryGuard.cs` |

- Values changed for one world need a `reset` line that puts the client's own values back: the same client may play another world next.
- Send the line **before** the message whose handler uses the value.
- A client without the plugin, or with an older one, must still play. The server may not depend on an answer.
- An existing config file keeps its old value. To change a default for everybody, use a new key.

## Check it

1. Build (`CONTRIBUTORS.md`). A stale `BepInEx/interop` gives misleading compile errors after a client update.
2. `<client>/BepInEx/LogOutput.log`: one `istemci yaması: <name>` per `Apply("...")`, no `istemci yaması uygulanmadı`, no
   "trampoline" error.
3. Play the case. Try it with the patch and without it, or the test proves nothing.
4. Also try: a map jump, logging out and in again, the 2D **and** the 3D mode if the patch touches units or the map (they use different
   classes), and a second world if values are changed.
5. Put a rule that the server also knows (limits, costs, line format) in a Python test.
6. `git restore server/panel/plugin/OpenOrbitPatch.dll`, and commit only the sources.

| Symptom | Likely cause |
|---|---|
| "uygulanmadı" + `MissingMethodException` | Renamed or removed in this version. Look at the compiler-generated classes first |
| Loaded, never fires | Inlined, another overload, 2D/3D twin, a field accessor, or the code runs in `MoveNext` |
| Fires, no visible effect | The value is overwritten later, or the window was already drawn |
| Works once, then odd values | State left from the last map, window or world: reset it |
| Crash minutes later | A raw pointer to a freed object, or a field written without `GameField.Set` |
| Crash after hours | Address space: `BepInEx/openorbit/memory.log` |
| White screen at the first start | BepInEx settings: see `setting()` in `client_patch.py` |
