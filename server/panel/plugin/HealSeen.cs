// LiveCheck's view of the "+amount" numbers (user request 2026-12-04: "HP green, shield blue" on the own ship; player report 2026-12-03:
// Energy Leech healed with no number). The server sends "0|A|HL|<healer>|<target>|HPT or SHD|<new value>|<amount>"; the client's
// SetAttributeAssemblyHelper.AssembleHealInfo writes the value and draws the number (DamageReceivedEffect). This postfix only counts what
// the client handled, by kind and target, so a live check can wait for the next number and say which ones came (nothing is changed).
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;

namespace OpenOrbit;

static class HealSeen
{
    internal static BepInEx.Logging.ManualLogSource Log;
    internal static int Count, Hp, Shield;
    static readonly Queue<string> last = new();

    internal static void Apply(Harmony h)
    {
        var m = AccessTools.Method(typeof(SetAttributeAssemblyHelper), nameof(SetAttributeAssemblyHelper.AssembleHealInfo));
        if (m == null)
            throw new MissingMethodException("SetAttributeAssemblyHelper.AssembleHealInfo");
        h.Patch(m, postfix: new HarmonyMethod(typeof(HealSeen), nameof(After)));
    }

    // cmds: 0, A, HL, healer, target, HPT / SHD, value, amount
    static void After(Il2CppStringArray __0)
    {
        try
        {
            if (__0 == null || __0.Length < 8)
                return;
            Count++;
            if (__0[5] == "HPT")
                Hp++;
            else if (__0[5] == "SHD")
                Shield++;
            last.Enqueue($"{__0[5]} +{__0[7]} on {__0[4]}{(__0[4] == Hero.UserId.ToString() ? " (own ship)" : "")}");
            while (last.Count > 6)
                last.Dequeue();
        }
        catch (Exception)
        {
        }
    }

    internal static string Report() => $"{Count} numbers ({Hp} HP green, {Shield} shield blue); last: {string.Join("; ", last)}";
}
