// The EMP, Smart Bomb and Insta-Shield effect style (player request 2026-11-28: "Add in panel buton to switch between old emp, smalt bomb,
// instant shield effect"). The client draws each of them in two looks and picks one by its graphics mode: the 2D mode's (the classic sprite
// effects: EmpEffect2D, PyroEffect, InstaShieldEffect2D) or the 3D mode's (EmpEffect3D, PyroEffect3D, InstaShieldEffect3D); the legacy lines
// "0|n|EMP|uid", "0|n|SMB|uid", "0|n|ISH|uid" go to MapEventsAssemblyHelper.AssembleEmp / AssembleSmartbomb / AssembleInstashield, which read
// Settings.Force2D (a BindableBoolean, its _value; 1.1.119 disassembly). The panel setting (Interface > EMP effect / Smart Bomb effect /
// Insta-Shield effect: as the graphics mode, old (2D), new (3D)) sets that flag for the one call only: the field itself, so nothing else of the
// client hears of it (its Changed event is not raised), and it is put back right after (finalizer).
// The client's two Smart Bomb looks are nearly the same flash, so Old (2D) also draws the old game's blast wave (SmartBombWave.cs) after
// the client's own effect (a postfix: the bomber is the line's uid).
using System;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;

namespace OpenOrbit;

static class EffectStyle
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static int pending = -1;            // the flag's value before the call (0 / 1), -1: untouched
    static int said;
    internal static int TestMode = -1;  // LiveCheck's "fx" part: this style for every effect instead of the panel's (1 2D, 2 3D)

    internal static void Apply(Harmony h)
    {
        var t = typeof(MapEventsAssemblyHelper);
        int n = 0;
        foreach (var (m, pre) in new[] { (nameof(MapEventsAssemblyHelper.AssembleEmp), nameof(Emp)),
                                         (nameof(MapEventsAssemblyHelper.AssembleSmartbomb), nameof(SmartBomb)),
                                         (nameof(MapEventsAssemblyHelper.AssembleInstashield), nameof(InstaShield)) })
        {
            var method = AccessTools.Method(t, m);
            if (method == null)
                continue;
            h.Patch(method, prefix: new HarmonyMethod(typeof(EffectStyle), pre), finalizer: new HarmonyMethod(typeof(EffectStyle), nameof(Restore)),
                    postfix: pre == nameof(SmartBomb) ? new HarmonyMethod(typeof(EffectStyle), nameof(SmartBombAfter)) : null);
            n++;
        }
        if (n == 0)
            throw new MissingMethodException("MapEventsAssemblyHelper.AssembleEmp / AssembleSmartbomb / AssembleInstashield");
        Log?.LogInfo($"effect style: {n} effects follow the panel");
    }

    // after the client's Smart Bomb ("0|n|SMB|uid"): the old game's blast wave when the panel says Old (2D)
    static void SmartBombAfter(Il2CppStringArray __0)
    {
        try
        {
            int mode = TestMode >= 0 ? TestMode : PanelSettings.Level("fx_smart_bomb", 0);
            if (mode != 1 || __0 == null || __0.Length < 4)
                return;
            if (long.TryParse(__0[3], out long uid))
                SmartBombWave.Play(uid);
        }
        catch (Exception e)
        {
            if (said++ < 6)
                Log?.LogWarning("smart bomb wave: " + e.Message);
        }
    }

    static void Emp() => Force("fx_emp");

    static void SmartBomb() => Force("fx_smart_bomb");

    static void InstaShield() => Force("fx_insta_shield");

    // what the graphics mode would pick, as the panel says: 1 old (2D), 2 new (3D), 0 the mode's own
    internal static string Mode(string key) => PanelSettings.Level(key, 0) switch { 1 => "2D", 2 => "3D", _ => "mode" };

    static void Force(string key)
    {
        pending = -1;
        try
        {
            int mode = TestMode >= 0 ? TestMode : PanelSettings.Level(key, 0);
            if (mode != 1 && mode != 2)
                return;
            var f = DarkOrbit.Settings.Force2D;
            if (f == null)
                return;
            bool before = f._value;
            pending = before ? 1 : 0;
            f._value = mode == 1;
            if (said++ < 6)
                Log?.LogInfo($"effect style: {key} drawn {(mode == 1 ? "2D" : "3D")} (graphics mode {(before ? "2D" : "3D")})");
        }
        catch (Exception e)
        {
            pending = -1;
            if (said++ < 6)
                Log?.LogWarning("effect style: " + e.Message);
        }
    }

    static void Restore()
    {
        if (pending < 0)
            return;
        try
        {
            var f = DarkOrbit.Settings.Force2D;
            if (f != null)
                f._value = pending == 1;
        }
        catch (Exception)
        {
        }
        pending = -1;
    }

    // the client's graphics mode now (LiveCheck)
    internal static string Graphics()
    {
        try
        {
            var f = DarkOrbit.Settings.Force2D;
            return f == null ? "?" : f._value ? "2D" : "3D";
        }
        catch (Exception)
        {
            return "?";
        }
    }
}
