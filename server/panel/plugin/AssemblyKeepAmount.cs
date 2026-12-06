// The Assembly window keeps the amount you chose (user report 2026-11-25: "любое число падает до 1 через несколько секунд"). The client draws
// the recipe list again on every inventory change (credits from an auction auto-bid every 5 seconds, ammo used, boxes collected ...):
// UpdateRecipes -> SetRecipes -> SetCurrentlySelectedData -> SetCurrentRecipe -> ShowType -> AssemblyViewSystem.ShowBuild(AssemblyView), and
// ShowBuild writes "1" into the amount box (1.1.119 disassembly: push "1"; TMP_InputField.set_text; call UpdateSpinBox). When the recipe it
// draws is the one it drew last, the amount that was in the box is put back, and UpdateSpinBox keeps it within the recipe's limit as the
// client does. Another recipe still starts from 1.
using System;
using System.Globalization;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class AssemblyKeepAmount
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static string shown;                    // the recipe ShowBuild drew last: loot id and target item
    static bool logged;

    internal static void Apply(Harmony h)
    {
        var m = AccessTools.Method(typeof(AssemblyViewSystem), "ShowBuild");
        if (m == null)
            throw new MissingMethodException("AssemblyViewSystem.ShowBuild");
        h.Patch(m, prefix: new HarmonyMethod(typeof(AssemblyKeepAmount), nameof(Before)),
            postfix: new HarmonyMethod(typeof(AssemblyKeepAmount), nameof(After)));
    }

    static string Key(AssemblyView v)
    {
        var r = v?._currentRecipe;
        return r == null ? null : r.LootId + "|" + r.TargetId;
    }

    // the amount in the box before ShowBuild resets it, when the same recipe is drawn again
    static void Before(AssemblyView __0, ref int __state)
    {
        __state = 0;
        try
        {
            string key = Key(__0);
            var box = __0?.View?.LabelTMPInputField;
            if (key == null || box == null || key != shown)
                return;
            if (int.TryParse(box.text, NumberStyles.Integer, CultureInfo.InvariantCulture, out int n) && n > 1)
                __state = n;
        }
        catch (Exception e)
        {
            __state = 0;
            Log?.LogWarning("assembly amount: " + e.Message);
        }
    }

    static void After(AssemblyView __0, int __state)
    {
        try
        {
            shown = Key(__0);
            var box = __0?.View?.LabelTMPInputField;
            if (__state <= 1 || box == null)
                return;
            box.text = __state.ToString(CultureInfo.InvariantCulture);
            AssemblyViewSystem.UpdateSpinBox(__0);           // within the recipe's limit, as the client does
            if (!logged)
            {
                logged = true;
                Log?.LogInfo($"assembly: amount {box.text} kept when {shown} was drawn again");
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("assembly amount not kept: " + e.Message);
        }
    }
}
