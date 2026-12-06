// Auto-lock (user request 2026-11-13): Q selects the nearest alien (NPC) to the ship, the way a click on it does (UnitHelper.SelectTarget:
// the client sends its usual selection to the server). Q again while that alien is selected: the next nearest one. Players and bots are not
// selected (Unit.IsNpc). Not while a text field such as the chat has the focus. Units come from the client's own list of the map
// (Game.ZoneScene -> UnitComponent -> GetNPCDict); the hero's position from UnitHelper.GetMyUnitFromZoneScene.
using System;
using System.Collections.Generic;
using DarkOrbit;
using Il2CppInterop.Runtime.InteropTypes;
using UnityEngine;

namespace OpenOrbit;

// Q belongs to the auto-lock only (user request 2026-11-13): the client does not see Q at all. Its key bindings read keys through
// InputHelper.GetKeyDown/GetKeyUp(int) and its built-in debug hotkeys through ClientDebugHelper.RunAttack(KeyCode); UnityEngine.Input.GetKey*
// (KeyCode) is the raw read. All of them answer "not pressed" for Q, except the auto-lock's own read (Own) and while a text field has the focus
// (typing a Q in the chat still works).
static class QOnly
{
    static bool own;
    const int Q = (int)KeyCode.Q, Q_JS = 81;            // Unity KeyCode, browser key code (the client's binding codes)

    internal static void Apply(HarmonyLib.Harmony h)
    {
        var down = HarmonyLib.AccessTools.Method(typeof(InputHelper), nameof(InputHelper.GetKeyDown), new[] { typeof(int) });
        var up = HarmonyLib.AccessTools.Method(typeof(InputHelper), nameof(InputHelper.GetKeyUp), new[] { typeof(int) });
        var debug = HarmonyLib.AccessTools.Method(typeof(ClientDebugHelper), nameof(ClientDebugHelper.RunAttack), new[] { typeof(KeyCode) });
        Plugin.Find(down, up, debug);
        h.Patch(down, prefix: new HarmonyLib.HarmonyMethod(typeof(QOnly), nameof(BlockInt)));
        h.Patch(up, prefix: new HarmonyLib.HarmonyMethod(typeof(QOnly), nameof(BlockIntUp)));
        h.Patch(debug, prefix: new HarmonyLib.HarmonyMethod(typeof(QOnly), nameof(BlockDebug)));
        foreach (var name in new[] { nameof(Input.GetKeyDown), nameof(Input.GetKey), nameof(Input.GetKeyUp) })
        {
            try                                              // the raw Unity read: if it cannot be patched the bindings above still are
            {
                var m = HarmonyLib.AccessTools.Method(typeof(Input), name, new[] { typeof(KeyCode) });
                if (m != null)
                    h.Patch(m, prefix: new HarmonyLib.HarmonyMethod(typeof(QOnly), name == nameof(Input.GetKeyUp) ? nameof(BlockKeyUp) : nameof(BlockKey)));
            }
            catch (Exception e)
            {
                AutolockKeys.Log?.LogWarning("autolock: Input." + name + " not patched: " + e.Message);
            }
        }
    }

    static bool Blocked() => !own && !Zoom.Typing();

    const int Z = (int)KeyCode.Z, Z_JS = 90;

    static bool BlockInt(int __0, ref bool __result)
    {
        if ((__0 == Z || __0 == Z_JS) && GmHotkey.FakeZ)
        {
            __result = true;                                 // Ctrl+Shift: the GM console's Z (GmHotkey)
            return false;
        }
        if ((__0 == Q || __0 == Q_JS) && Blocked())
        {
            __result = false;
            return false;
        }
        return true;
    }

    static bool BlockKey(KeyCode __0, ref bool __result)
    {
        if (__0 == KeyCode.Z && GmHotkey.FakeZ)
        {
            __result = true;                                 // Ctrl+Shift: the GM console's Z (GmHotkey)
            return false;
        }
        if (__0 == KeyCode.Q && Blocked())
        {
            __result = false;
            return false;
        }
        return true;
    }

    static bool BlockDebug(KeyCode __0) => !(__0 == KeyCode.Q && Blocked());

    // the "released" reads: only Q is blocked (the GM console's fake Z is a press, never a release)
    static bool BlockIntUp(int __0, ref bool __result)
    {
        if ((__0 == Q || __0 == Q_JS) && Blocked())
        {
            __result = false;
            return false;
        }
        return true;
    }

    static bool BlockKeyUp(KeyCode __0, ref bool __result)
    {
        if (__0 == KeyCode.Q && Blocked())
        {
            __result = false;
            return false;
        }
        return true;
    }

    // the auto-lock's own read of Q
    internal static bool Pressed()
    {
        own = true;
        try
        {
            return Input.GetKeyDown(KeyCode.Q);
        }
        finally
        {
            own = false;
        }
    }
}

public class AutolockKeys : MonoBehaviour
{
    public AutolockKeys(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;

    void Update()
    {
        try
        {
            if (!QOnly.Pressed() || Zoom.Typing())
                return;
            Lock();
        }
        catch (Exception e)
        {
            Log?.LogWarning("autolock: " + e.Message);
        }
    }

    static void Lock()
    {
        var zone = Game.ZoneScene;
        if (zone == null)
            return;
        var hero = UnitHelper.GetMyUnitFromZoneScene(zone);
        var uc = UnitHelper.GetUnitComponentFromZoneScene(zone);
        if (hero == null || uc == null)
            return;
        var npcs = UnitComponentSystem.GetNPCDict(uc);
        if (npcs == null || npcs.Count == 0)
        {
            Log?.LogInfo("autolock: no alien in sight");
            return;
        }
        Vector3 hp = hero.GetPosition();
        var list = new List<(float d, Unit u)>();
        foreach (var kv in npcs)
        {
            var u = kv.Value;
            if (u == null || !u.IsNpc() || u.GameObject == null)
                continue;
            var p = u.GetPosition();
            list.Add(((p - hp).sqrMagnitude, u));
        }
        if (list.Count == 0)
            return;
        list.Sort((a, b) => a.d.CompareTo(b.d));
        var cur = UnitHelper.Target as Il2CppObjectBase;
        var pick = list[0].u;
        if (cur != null && cur.Pointer == pick.Pointer && list.Count > 1)
            pick = list[1].u;                              // the nearest is already locked: the next one
        UnitHelper.SelectTarget(pick);
        Log?.LogInfo($"autolock: {pick.TypeID} at {Mathf.Sqrt(list.Find(x => x.u.Pointer == pick.Pointer).d):0}");
    }
}
