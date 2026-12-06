// The World Editor's Assembly recipes (user request 2026-11-22: change the materials, the result, the build time and the limits of a recipe).
// The server only sends the recipe ids (AssemblyRecipeModule.recipeLootId); the window draws the materials, the result and the time from the
// client's own item data: ItemDataProvider.GetItem(<recipe>).Attributes is a RecipeAttributes (Costs: [RecipeCosts {Parts: [BuildPart
// {LootID, Ammount}], BuildTimeSec}], Result: [BuildPart], UsingStrategy, MaxUses, CostScalingFactor, Stackable). On PLAY the panel writes the
// world's changed recipes to <client>/BepInEx/openorbit/assembly_recipes.json {"<recipe>": {parts, result, time, usage, max, scale, stackable}}
// (panel/worlds.recipe_overrides); they are written into those attributes. Checked every 3 seconds (the item data fills after start and may be
// rebuilt on a login); a recipe that already matches is left alone.
// Build times as the server waits (user request 2026-11-27: "уреж время для сборки в 1с"): the server multiplies a recipe's time by the
// save's "Crafting and waiting times › Assembly" value (at least 1 s), but the window showed the recipe's own time (8:00 ...). The panel
// writes every recipe's waited time to assembly_times.json (worlds.recipe_times; {} at multiplier 1) and it goes into BuildTimeSec.
// Amounts above 2,147,483,647 (2026-11-28): the client's BuildPart.Ammount is an int, so the recipe holds int.MaxValue and Real keeps the real
// amount; the need cell shows it (CostCells.Assembly) and the server charges it (assembly.cost).
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

public class AssemblyRecipes : MonoBehaviour
{
    public AssemblyRecipes(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;

    sealed class Want
    {
        public List<(string loot, int n)> Parts = new(), Result = new();
        public int Time, Max;
        public string Usage;
        public double Scale = 1;
        public bool Stackable;
    }

    static readonly Dictionary<string, Want> recipes = new(StringComparer.Ordinal);
    static readonly Dictionary<string, int> times = new(StringComparer.Ordinal);       // every recipe's waited build time
    static readonly HashSet<string> logged = new(StringComparer.Ordinal);
    static float next;
    // amounts above the client's 32-bit BuildPart.Ammount (user request 2026-11-28 "убери макс лимит в 2.14 лярда"): the client's recipe holds
    // int.MaxValue, the real amount per build is kept here for the need cell (CostCells); recipe -> material -> amount
    internal static readonly Dictionary<string, Dictionary<string, long>> Real = new(StringComparer.Ordinal);

    // a material / result amount: the client's part (at most int.MaxValue) and the real one when bigger
    static int Amount(string recipe, string loot, JsonElement x)
    {
        long n = x.TryGetInt64(out long v) ? v : (long)Math.Min(x.GetDouble(), long.MaxValue);
        if (n <= int.MaxValue)
            return (int)Math.Max(0, n);
        if (!Real.TryGetValue(recipe, out var m))
            Real[recipe] = m = new Dictionary<string, long>(StringComparer.Ordinal);
        m[loot] = n;
        return int.MaxValue;
    }

    internal static void Read()
    {
        ReadTimes();
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", "assembly_recipes.json");
        if (!File.Exists(p))
            return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(p));
            Real.Clear();
            foreach (var r in doc.RootElement.EnumerateObject())
            {
                var v = r.Value;
                var w = new Want();
                if (v.TryGetProperty("parts", out var ps))
                    foreach (var x in ps.EnumerateObject())
                        w.Parts.Add((x.Name, Amount(r.Name, x.Name, x.Value)));
                if (v.TryGetProperty("result", out var rs))
                    foreach (var x in rs.EnumerateObject())
                        w.Result.Add((x.Name, Amount(r.Name + "|result", x.Name, x.Value)));
                if (v.TryGetProperty("time", out var t))
                    w.Time = t.GetInt32();
                if (v.TryGetProperty("max", out var m))
                    w.Max = m.GetInt32();
                if (v.TryGetProperty("usage", out var u))
                    w.Usage = u.GetString();
                if (v.TryGetProperty("scale", out var s))
                    w.Scale = s.GetDouble();
                if (v.TryGetProperty("stackable", out var st))
                    w.Stackable = st.GetBoolean();
                if (w.Result.Count > 0)
                    recipes[r.Name] = w;
            }
            Log?.LogInfo($"assembly recipes: {recipes.Count} recipes from the world" + (Real.Count > 0 ? $", {Real.Count} with amounts above 2,147,483,647" : ""));
        }
        catch (Exception e)
        {
            Log?.LogWarning("assembly recipes could not be read: " + e.Message);
        }
    }

    static void ReadTimes()
    {
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", "assembly_times.json");
        if (!File.Exists(p))
            return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(p));
            foreach (var r in doc.RootElement.EnumerateObject())
                if (r.Value.TryGetInt32(out int s) && s >= 0)
                    times[r.Name] = s;
            if (times.Count > 0)
                Log?.LogInfo($"assembly recipes: {times.Count} build times as the server waits");
        }
        catch (Exception e)
        {
            Log?.LogWarning("assembly times could not be read: " + e.Message);
        }
    }

    // -> 1 when the recipe's time was changed now
    static int FixTime(string key, int sec)
    {
        Item item;
        try { item = ItemDataProvider.GetItem(key); } catch (Exception) { return 0; }
        var a = item?.Attributes?.TryCast<RecipeAttributes>();
        if (a?.Costs == null)
            return 0;
        int changed = 0;
        for (int i = 0; i < a.Costs.Count; i++)
        {
            var c = a.Costs[i];
            if (c != null && c.BuildTimeSec != sec)
            {
                c.BuildTimeSec = sec;
                changed = 1;
            }
        }
        return changed;
    }

    static bool Same(Il2CppSystem.Collections.Generic.List<BuildPart> list, List<(string loot, int n)> want)
    {
        if (list == null || list.Count != want.Count)
            return false;
        for (int i = 0; i < want.Count; i++)
        {
            var b = list[i];
            if (b == null || b.LootID != want[i].loot || b.Ammount != want[i].n)
                return false;
        }
        return true;
    }

    static void Fill(Il2CppSystem.Collections.Generic.List<BuildPart> list, List<(string loot, int n)> want)
    {
        list.Clear();
        foreach (var (loot, n) in want)
        {
            var b = new BuildPart();
            b.LootID = loot;
            b.Ammount = n;
            list.Add(b);
        }
    }

    // -> 1 when the recipe's attributes were changed now
    static int Fix(string key, Want w)
    {
        Item item;
        try { item = ItemDataProvider.GetItem(key); } catch (Exception) { return 0; }      // not loaded yet
        var a = item?.Attributes?.TryCast<RecipeAttributes>();
        if (a == null)
            return 0;
        bool changed = false;
        var costs = a.Costs;
        if (costs != null)
            for (int i = 0; i < costs.Count; i++)
            {
                var c = costs[i];
                if (c == null)
                    continue;
                if (c.Parts == null)
                    c.Parts = new Il2CppSystem.Collections.Generic.List<BuildPart>();
                if (!Same(c.Parts, w.Parts))
                {
                    Fill(c.Parts, w.Parts);
                    changed = true;
                }
                if (c.BuildTimeSec != w.Time)
                {
                    c.BuildTimeSec = w.Time;
                    changed = true;
                }
            }
        if (a.Result == null)
            a.Result = new Il2CppSystem.Collections.Generic.List<BuildPart>();
        if (!Same(a.Result, w.Result))
        {
            Fill(a.Result, w.Result);
            changed = true;
        }
        if (w.Usage != null && a.UsingStrategy != w.Usage)
        {
            a.UsingStrategy = w.Usage;
            changed = true;
        }
        if (w.Max > 0 && a.MaxUses != w.Max)
        {
            a.MaxUses = w.Max;
            changed = true;
        }
        if (Math.Abs(a.CostScalingFactor - w.Scale) > 1e-9)
        {
            a.CostScalingFactor = w.Scale;
            changed = true;
        }
        if (a.Stackable != w.Stackable)
        {
            a.Stackable = w.Stackable;
            changed = true;
        }
        if (changed && logged.Add(key))
            Log?.LogInfo($"assembly recipes: {key} -> {w.Parts.Count} materials, {w.Result.Count} results, {w.Time} s");
        return changed ? 1 : 0;
    }

    int quiet;                                      // passes in a row that changed nothing: then checked less often

    void Update()
    {
        if ((recipes.Count == 0 && times.Count == 0) || Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + (quiet >= 3 ? 15f : 3f);
        int n = 0, t = 0;
        foreach (var kv in recipes)
        {
            try
            {
                n += Fix(kv.Key, kv.Value);
            }
            catch (Exception e)
            {
                if (logged.Add("!" + kv.Key))
                    Log?.LogWarning($"assembly recipes: {kv.Key}: {e.Message}");
            }
        }
        foreach (var kv in times)
        {
            if (recipes.ContainsKey(kv.Key))
                continue;                           // a changed recipe has its waited time in its own row
            try
            {
                t += FixTime(kv.Key, kv.Value);
            }
            catch (Exception e)
            {
                if (logged.Add("!t" + kv.Key))
                    Log?.LogWarning($"assembly times: {kv.Key}: {e.Message}");
            }
        }
        quiet = n + t == 0 ? quiet + 1 : 0;
        if (n > 0)
            Log?.LogInfo($"assembly recipes: {n} recipes updated");
        if (t > 0)
            Log?.LogInfo($"assembly recipes: {t} build times set as the server waits");
    }
}
