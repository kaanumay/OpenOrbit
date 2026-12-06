// The refinery's "Upgrade" without the client's caps (user requests 2026-11-23 "убери лимит в 999999" and 2026-11-28 "обогащение ... убери
// макс лимит в 2.14 лярда"; laser / rockets / engine / shield).
//   The amount dialog (UINote, ChickType "upgrade") gets its choices from UINoteSystem.GenerateNumbers(note, ore count): for an upgrade the
//   client cuts the largest choice to (1,000,000 - current) / 10 and to 0 when 10 or less is left (1.1.119 disassembly: mov edi, 0xF4240;
//   sub/sbb SafeLong(NumStr) (64-bit); ... Math.Min(count, (int)floor(room * 0.1))). For that one call NumStr (the part's current amount) is
//   set so that the room is 10 x int.MaxValue whatever is loaded already: the server keeps up to 10^15 per part (items.json lab maximum,
//   OreCountModule.count is a 64-bit field). Before 2026-11-28 the room was int.MaxValue - current, so a part could not grow past
//   2,147,483,647; until the second request of that day ("Делай дальше что осталось с пределом") it was int.MaxValue, so one action added
//   at most int.MaxValue / 10 ore. Now the largest choice is the whole ore count (the choices are 32-bit numbers: at most int.MaxValue;
//   room * 0.1 = int.MaxValue still converts to an int); NumStr is put back right after.
//   ReturnNumOfOre (an ore count as int) is kept from turning negative above int.MaxValue. The parts' amounts above int.MaxValue: the client
//   keeps them in an int (live: "-2.145.967.296 выстр." for 2,149,000,000), so the plugin takes the real ones from LabUpdateItemCommand
//   (64-bit) and writes them into the Upgrade tab's part rows.
// The refinery window's numbers (ore counts of both tabs, the parts' amounts) are grouped with dots and fit their cells (CostCells.Fix).
using System;
using System.Globalization;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

static class LabNoCap
{
    internal static BepInEx.Logging.ManualLogSource Log;
    const long CAP = int.MaxValue, CLIENT_CAP = 1000000, ROOM = 10L * int.MaxValue;     // room * 0.1 = int.MaxValue: the whole ore count
    static bool logged;
    static int warned;

    internal static void Apply(Harmony h)
    {
        var m = AccessTools.Method(typeof(UINoteSystem), "GenerateNumbers");
        if (m == null)
            throw new MissingMethodException("UINoteSystem.GenerateNumbers");
        h.Patch(m, prefix: new HarmonyMethod(typeof(LabNoCap), nameof(Before)), postfix: new HarmonyMethod(typeof(LabNoCap), nameof(After)));
        var ore = AccessTools.Method(typeof(UIRefinementSystem), nameof(UIRefinementSystem.ReturnNumOfOre));
        if (ore != null)
            h.Patch(ore, postfix: new HarmonyMethod(typeof(LabNoCap), nameof(OreCount)));
        foreach (var name in new[] { nameof(UIRefinementSystem.RefreshBgInfo), nameof(UIRefinementSystem.SetRefiningBgInfo), nameof(UIRefinementSystem.SetUpgradeBgInfo) })
        {
            var r = AccessTools.Method(typeof(UIRefinementSystem), name);
            if (r != null)
                h.Patch(r, postfix: new HarmonyMethod(typeof(LabNoCap), nameof(Numbers)));
        }
        var note = AccessTools.Method(typeof(UINoteSystem), nameof(UINoteSystem.ShowWindowInfo));
        if (note != null)
            h.Patch(note, postfix: new HarmonyMethod(typeof(LabNoCap), nameof(NoteNumbers)));
        var update = AccessTools.Method(typeof(LabUpdateItemCommandHandler), nameof(LabUpdateItemCommandHandler.Handle));
        if (update != null)
            h.Patch(update, prefix: new HarmonyMethod(typeof(LabNoCap), nameof(PartsCame)));
    }

    // the parts' real amounts (LabUpdateItemCommand: OreCountModule.count is a 64-bit field; live 2026-11-28 the client kept the laser's
    // 2,149,000,000 in an int and showed "-2.145.967.296 выстр.") -> LabItem (0 laser, 1 rockets, 2 engine, 3 shield) -> amount
    static readonly System.Collections.Generic.Dictionary<int, long> parts = new();

    static void PartsCame(net.bigpoint.darkorbit.com.module.LabUpdateItemCommand __0)
    {
        try
        {
            var list = __0?.itemsUpdatedInfo;
            if (list == null)
                return;
            parts.Clear();
            for (int i = 0; i < list.Count; i++)
            {
                var u = list[i];
                if (u?.itemToUpdate == null || u.oreCountToUpdateWith == null)
                    continue;
                parts[(int)u.itemToUpdate.itemValue] = u.oreCountToUpdateWith.count;
            }
        }
        catch (Exception e)
        {
            if (warned++ < 3)
                Log?.LogWarning("lab: parts: " + e.Message);
        }
    }

    // the Upgrade tab's part rows (item_1 laser ... item_4 shield under the tab's last line): the real amount instead of the client's int
    static readonly System.Text.RegularExpressions.Regex LEAD = new(@"^\s*-?[\d.,  ]*\d");

    static bool rowsSaid;

    static void RealParts(Transform root)
    {
        if (root == null || parts.Count == 0)
            return;
        if (root.Find("item_1") == null)
        {
            if (!rowsSaid)
            {
                rowsSaid = true;
                var names = new System.Collections.Generic.List<string>();
                for (int i = 0; i < root.childCount; i++)
                    names.Add(root.GetChild(i).name);
                Log?.LogWarning($"lab: no part rows under '{root.name}': {string.Join(", ", names)}");
            }
            return;
        }
        for (int i = 1; i <= 4; i++)
        {
            if (!parts.TryGetValue(i - 1, out long n))
                continue;
            var row = root.Find("item_" + i);
            var low = row != null ? row.Find("low") : null;
            var t = low != null ? low.GetComponentInChildren<TMP_Text>(true) : null;
            if (t == null || string.IsNullOrEmpty(t.text))
                continue;
            string s = LEAD.Replace(t.text, CostCells.Group(n), 1);
            if (s != t.text)
                t.text = s;
        }
    }

    static void Before(UINote __0, ref string __state)
    {
        __state = null;
        try
        {
            if (__0 == null || __0.ChickType != "upgrade")
                return;
            string now = __0.NumStr;
            long have = long.TryParse(now, NumberStyles.Integer, CultureInfo.InvariantCulture, out var v) ? v : 0;
            __state = now ?? "";
            __0.NumStr = (CLIENT_CAP - ROOM).ToString(CultureInfo.InvariantCulture);      // the client's room: 1,000,000 - NumStr = 10 x int.MaxValue
            if (!logged)
            {
                logged = true;
                Log?.LogInfo($"lab: upgrade amount without the client's cap (current {have}, up to {CAP} ore per action, the server keeps up to 10^15)");
            }
        }
        catch (Exception e)
        {
            __state = null;
            Log?.LogWarning("lab: cap not lifted: " + e.Message);
        }
    }

    static void After(UINote __0, string __state)
    {
        if (__state == null || __0 == null)
            return;
        try
        {
            __0.NumStr = __state;
        }
        catch (Exception e)
        {
            Log?.LogWarning("lab: amount not restored: " + e.Message);
        }
    }

    // an ore count above int.MaxValue wraps to a negative int in the client: the most it can show instead
    static void OreCount(ref int __result)
    {
        if (__result < 0)
            __result = int.MaxValue;
    }

    static void Numbers(UIRefinement __0)
    {
        try
        {
            var v = __0?.View;
            if (v == null)
                return;
            RealParts(v.UpgradeBgEndLineTransform);
            foreach (var root in new[] { v.RefiningBgTransform, v.UpgradeBgTransform, v.NoteBgTransform })
                if (root != null)
                    foreach (var t in root.GetComponentsInChildren<TMP_Text>(true))
                        if (t != null && t.GetComponentInParent<UnityEngine.UI.Button>() == null)
                            CostCells.Fix(t);
        }
        catch (Exception e)
        {
            if (warned++ < 3)
                Log?.LogWarning("lab: numbers: " + e.Message);
        }
    }

    static void NoteNumbers(UINote __0)
    {
        try
        {
            var v = __0?.View;
            if (v?.UITransform == null)
                return;
            foreach (var t in v.UITransform.GetComponentsInChildren<TMP_Text>(true))
                if (t != null && t.GetComponentInParent<TMP_InputField>() == null && t.GetComponentInParent<TMP_Dropdown>() == null)
                    CostCells.Fix(t);
        }
        catch (Exception e)
        {
            if (warned++ < 3)
                Log?.LogWarning("lab: dialog numbers: " + e.Message);
        }
    }
}
