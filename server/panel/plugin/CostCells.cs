// The have / need cells of the Assembly window's tabs (user request 2026-11-27: "Окна уридиума сделай что бы вместились все цыфры и еще вот
// пример 999.999.999 а не 999999999"). Live the Upgrade tab's uridium cell showed "10,553,8…" (the text box cut the player's amount) and
// "1979250" (the need without grouping). Every cell type with a have and a need text (Assembly, Upgrade and its skip cost, Hyperforge cost and
// return, Xeno Resonator materials) gets, after the client wrote its texts:
//   * grouping with dots: 1979250 -> 1.979.250, 10,553,814 -> 10.553.814 (only whole numbers of 4+ digits; decimals stay);
//   * auto size: the text shrinks (down to 45% of its own size) until the whole number fits, instead of being cut with "…".
// Upgrade steps above the client's 32-bit limit (user request the same day: "что бы макс число небыло 2.14 лярда"): the client keeps a step's
// amount in an int (BuildPart.Ammount), so the plugin's recipe holds at most 2,147,483,647 per step while the server charges the real amount.
// The need cell of such a range shows the real total (LegacyUpgrade keeps each step's real amounts; the range is the Upgrade tab's last
// CollectSteps), with the client's own discount ratio kept.
// Assembly recipes above that limit (2026-11-28): the recipe holds int.MaxValue (AssemblyRecipes.Real keeps the real amount per build); the
// need cell shows the client's own total of the cell scaled to the real amount (live: 3,000,000,000 Prismatium -> "3.000.000.000").
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;
using DarkOrbit;
using HarmonyLib;
using TMPro;

namespace OpenOrbit;

static class CostCells
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly Regex NUM = new(@"(?<![\d.])(?:\d{1,3}(?:,\d{3})+|\d{4,})(?![\d.,])", RegexOptions.Compiled);
    static readonly Dictionary<IntPtr, float> sized = new();        // a text that got auto size -> its own font size
    static int said;

    internal static void Apply(Harmony h)
    {
        int n = 0;
        void P(Type t, string name, string post)
        {
            var m = AccessTools.Method(t, name);
            if (m == null)
                return;
            h.Patch(m, postfix: new HarmonyMethod(typeof(CostCells), post));
            n++;
        }
        P(typeof(UpgradeIngredientListItem), nameof(UpgradeIngredientListItem.SetItemData), nameof(Upgrade));
        P(typeof(UpgradeIngredientListItem), nameof(UpgradeIngredientListItem.UpdatePercentage), nameof(Upgrade));
        P(typeof(UpgradeSkipListItem), nameof(UpgradeSkipListItem.SetItemData), nameof(Skip));
        P(typeof(UpgradeSkipListItem), nameof(UpgradeSkipListItem.UpdatePercentage), nameof(Skip));
        P(typeof(AssemblyItemListItem), nameof(AssemblyItemListItem.SetItemData), nameof(Assembly));
        P(typeof(AssemblyItemListItem), nameof(AssemblyItemListItem.UpdateUI), nameof(Assembly));
        P(typeof(HyperforgeCostListItem), nameof(HyperforgeCostListItem.SetItemData), nameof(HyperCost));
        P(typeof(HyperforgeCostListItem), nameof(HyperforgeCostListItem.UpdatePercentage), nameof(HyperCost));
        P(typeof(HyperforgeReturnListItem), nameof(HyperforgeReturnListItem.SetItemData), nameof(HyperReturn));
        P(typeof(HyperforgeReturnListItem), nameof(HyperforgeReturnListItem.UpdatePercentage), nameof(HyperReturn));
        P(typeof(XenoResonatorMaterialListItem), nameof(XenoResonatorMaterialListItem.SetItemData), nameof(Xeno));
        if (n == 0)
            throw new MissingMethodException("no have / need cell methods");
    }

    static void Upgrade(UpgradeIngredientListItem __instance)
    {
        try
        {
            if (__instance == null)
                return;
            string real = RealNeed(__instance);
            if (real != null && __instance.needText != null)
                __instance.needText.text = real;
            Fix(__instance.haveText);
            Fix(__instance.needText);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void Skip(UpgradeSkipListItem __instance) { try { if (__instance != null) { Fix(__instance.haveText); Fix(__instance.needText); } } catch (Exception e) { Warn(e); } }

    static void Assembly(AssemblyItemListItem __instance)
    {
        try
        {
            if (__instance == null)
                return;
            string real = RealAssemblyNeed(__instance);
            if (real != null && __instance.needText != null)
                __instance.needText.text = real;
            Fix(__instance.haveText);
            Fix(__instance.needText);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    // an Assembly material whose amount per build is above the client's 32-bit BuildPart.Ammount (2026-11-28): the recipe the client holds
    // has int.MaxValue; the client's own total of the cell (a double: per build x amount x its cost factor) scaled to the real amount
    static int assemblySaid;

    static string RealAssemblyNeed(AssemblyItemListItem cell)
    {
        if (AssemblyRecipes.Real.Count == 0)
            return null;
        var data = cell.mItemData;
        string loot = data?.LootId;
        var w = AssemblyWindow();                              // the Assembly tab's own view holds the shown recipe (live 2026-11-28)
        string recipe = w?.AssemblyView?._currentRecipe?.LootId;
        if (string.IsNullOrEmpty(recipe))
            recipe = w?._currentRecipe?.LootId;
        if (string.IsNullOrEmpty(loot) || recipe == null || !AssemblyRecipes.Real.TryGetValue(recipe, out var m) || !m.TryGetValue(loot, out long per))
            return null;
        double total = cell.GetTotal(data);
        if (!(total > 0))
            return null;
        decimal real = Math.Ceiling((decimal)total * per / int.MaxValue);
        if (assemblySaid++ < 3)
            Log?.LogInfo(FormattableString.Invariant($"cost cells: assembly {recipe} needs {per} {loot} per build (client total {total:0}) -> {real}"));
        return Group((long)Math.Min(real, long.MaxValue));
    }

    static UIAssembly AssemblyWindow()
    {
        var scene = Game.ZoneScene;
        var ui = scene != null ? scene.GetComponent<UIComponent>() : null;
        UIBaseWindow bw = null;
        if (ui?.AllWindowsDic == null || !ui.AllWindowsDic.TryGetValue((int)WindowId.WindowIDAssembly, out bw) || bw == null)
            return null;
        return bw.GetComponent<UIAssembly>();
    }

    static void HyperCost(HyperforgeCostListItem __instance) { try { if (__instance != null) { Fix(__instance.haveText); Fix(__instance.needText); } } catch (Exception e) { Warn(e); } }

    static void HyperReturn(HyperforgeReturnListItem __instance) { try { if (__instance != null) { Fix(__instance.haveText); Fix(__instance.needText); } } catch (Exception e) { Warn(e); } }

    static void Xeno(XenoResonatorMaterialListItem __instance) { try { if (__instance != null) { Fix(__instance.haveText); Fix(__instance.needText); } } catch (Exception e) { Warn(e); } }

    static void Warn(Exception e)
    {
        if (said++ < 3)
            Log?.LogWarning("cost cells: " + e.Message);
    }

    // grouping and auto size for one text
    internal static void Fix(TMP_Text t)
    {
        if (t == null)
            return;
        string s = t.text;
        if (!string.IsNullOrEmpty(s))
        {
            string f = NUM.Replace(s, m => Group(m.Value));
            if (f != s)
                t.text = f;
        }
        if (!sized.ContainsKey(t.Pointer))
        {
            float own = t.fontSize;
            sized[t.Pointer] = own;
            t.enableWordWrapping = false;
            t.fontSizeMax = own;
            t.fontSizeMin = Math.Max(6f, own * 0.45f);
            t.enableAutoSizing = true;
        }
    }

    // "1979250" / "10,553,814" -> "1.979.250" / "10.553.814"
    static string Group(string v)
    {
        string d = v.Replace(",", "");
        return long.TryParse(d, NumberStyles.None, CultureInfo.InvariantCulture, out long n) ? Group(n) : v;
    }

    internal static string Group(long n) => n.ToString("#,0", CultureInfo.InvariantCulture).Replace(",", ".");

    static long Digits(string s)
    {
        if (string.IsNullOrEmpty(s))
            return 0;
        var m = Regex.Match(s, @"\d[\d.,]*");
        string d = m.Success ? m.Value.Replace(",", "").Replace(".", "") : "";
        return long.TryParse(d, NumberStyles.None, CultureInfo.InvariantCulture, out long n) ? n : 0;
    }

    // a currency's discount as the client applies it in this window (Premium, Upgrade Hour): need / plain amount of a cell nothing capped
    static readonly Dictionary<string, double> ratio = new(StringComparer.Ordinal);
    static bool probed;

    // the real need of an upgrade range whose steps were capped at the client's 32-bit limit, or null. Live 2026-11-28: the client's own
    // need of such a range stops at 2,100,000,000 (the cell's count), so the discount is not taken from it but from a cell of the same
    // currency that nothing capped, else from the client's discount function
    static int debug;

    static string RealNeed(UpgradeIngredientListItem cell)
    {
        var (recipe, from, to) = OldUpgrade.lastRange;
        string loot = cell.mItemData?.ItemVo?.LootID;
        bool known = recipe != null && OldUpgrade.steps.ContainsKey(recipe);
        if (debug++ < 4)
            Log?.LogInfo($"cost cells: need of {loot} in {recipe ?? "-"} steps {from}..{to} (table {known}, over the 32-bit limit {(recipe != null && OldUpgrade.overCap.Contains(recipe))})");
        if (!known || !OldUpgrade.steps.TryGetValue(recipe, out var list))
            return null;
        if (string.IsNullOrEmpty(loot))
            return null;
        long real = 0, capped = 0;
        for (int i = Math.Max(0, from); i < Math.Min(list.Count, Math.Max(to, from + 1)); i++)
            if (list[i].TryGetValue(loot, out long n))
            {
                real += n;
                capped += Math.Min(n, int.MaxValue);
            }
        long shown = Digits(cell.needText != null ? cell.needText.text : null);
        if (real <= 0 || shown <= 0)
            return null;
        if (real == capped)
        {
            if (shown < 2_000_000_000L)
                ratio[loot] = Math.Min(1.0, shown / (double)real);      // the client's own discount on an uncapped amount
            return null;
        }
        if (!ratio.TryGetValue(loot, out double r))
        {
            r = 1.0;
            try
            {
                double probe = ItemDataProviderHelper.GetAmountWithDiscount(loot, 1_000_000.0, recipe);
                if (probe > 0 && probe <= 1_000_000.0)
                    r = probe / 1_000_000.0;
                if (!probed)
                {
                    probed = true;
                    Log?.LogInfo(FormattableString.Invariant($"cost cells: {loot} discount from the client's function: x{r:0.####}"));
                }
            }
            catch (Exception)
            {
            }
        }
        // in whole percent like the server (upgrades.cost: need x (100 - pct) // 100), in decimal: no overflow, no 2,099,999,999
        long keep = (long)Math.Round(r * 100);
        return Group((long)decimal.Floor((decimal)real * keep / 100m));
    }
}
