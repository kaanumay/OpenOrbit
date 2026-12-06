// Old upgrade system (panel: eski_yukseltme; user request 2026-10-31): the 2018 Skylab > Tech Factory > Item Upgrading window is
// not in the Unity client; upgrades stay in the Assembly's Upgrade tab, and the cost is uridium only. The client shows the cost from its own recipe
// and checks affordability against it (TargetItemRecipeModel.CollectSteps / GetIngredients: RecipeAttributes.Costs[level].Parts;
// recipes are built in DarkOrbit.Upgrade.Initialize).
// On PLAY and when settings are saved, the panel writes the server's costs (yukseltme.eski_tablo) to <client>/BepInEx/openorbit/eski_yukseltme.json:
// {"upgrade_upgrade-class1": [level 1's U., level 2's U., ...]}; {} when off. E1: once recipes are built, once the recipe model is
// built and before the cost is calculated, the recipe's Parts list is replaced with the uridium from the table (0: free, an empty list); a recipe not in the table returns to the client's
// own ingredients (a new list each time). The skip cost (Isochronate) does not change. The file is checked once a second (OldUpgradeWatcher), and when it changes
// all recipes are adapted at once. The recipe model builds the ingredient rows (Ingredients) in its constructor from the recipe's ingredients at that moment; afterwards
// if the ingredient type changes GetIngredients throws NullReferenceException, the window stays at the old cost (live 2026-11-01: on the switch
// from on to off uridium stayed). So when the setting changes the server resends the recipe list (after 2 s) (yukseltme.Yukseltme.tick):
// the models are rebuilt with the current recipe.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class OldUpgrade
{
    const string URIDIUM = "currency_uridium";
    static readonly Dictionary<string, int[]> table = new();
    static readonly Dictionary<IntPtr, (string, int)[]> original = new();       // RecipeCosts -> its own ingredients (a new list is built each time)
    static readonly Dictionary<IntPtr, int> applied = new();                                          // RecipeAttributes -> version
    static readonly Dictionary<string, RecipeAttributes> known = new();   // Upgrade.Initialize's recipes: all at once when the file changes

    // LiveCheck: the recipe's targets that have this text in their id, and its number of steps
    internal static string Targets(string recipe, string part)
    {
        if (!known.TryGetValue(recipe, out var a) || a == null)
            return recipe + ": unknown recipe";
        var hits = new List<string>();
        int n = 0;
        if (a.Targets != null)
            foreach (var t in a.Targets)
            {
                n++;
                if (t != null && t.Contains(part))
                    hits.Add(t);
            }
        return $"{recipe}: {n} targets, with '{part}': {(hits.Count > 0 ? string.Join(", ", hits) : "none")}, steps {(a.Costs?.Count ?? 0)}";
    }
    static string route;
    static DateTime lastRead = DateTime.MinValue;
    static long lastCheck;
    static int version = 1;
    // steps above the client's 32-bit limit (user request 2026-11-27): each class's real amounts per step, the classes that have one, and
    // the Upgrade tab's last range (TargetItemRecipeModel.CollectSteps(source, target)); CostCells shows the real need from them
    internal static readonly Dictionary<string, List<Dictionary<string, long>>> steps = new(StringComparer.Ordinal);
    internal static readonly HashSet<string> overCap = new(StringComparer.Ordinal);
    internal static (string recipe, int from, int to) lastRange;

    internal static void Apply(Harmony h)
    {
        route = Path.Combine(Paths.BepInExRootPath, "openorbit", "legacy_upgrade.json");
        Type t = typeof(TargetItemRecipeModel);
        MethodBase recipes = AccessTools.Method(typeof(Upgrade), nameof(Upgrade.Initialize));
        MethodBase ctor = AccessTools.Constructor(t, new[] { typeof(ItemVo), typeof(Il2CppSystem.Collections.Generic.List<ItemVo>), typeof(int), typeof(string) }),
            steps = AccessTools.Method(t, nameof(TargetItemRecipeModel.CollectSteps)),
            ingredient = AccessTools.Method(t, nameof(TargetItemRecipeModel.GetIngredients));
        Plugin.Find(recipes, ctor, steps, ingredient);
        h.Patch(recipes, postfix: new HarmonyMethod(typeof(OldUpgrade), nameof(Installed)));
        var y = new HarmonyMethod(typeof(OldUpgrade), nameof(Prepare));
        h.Patch(ctor, postfix: y);
        h.Patch(steps, prefix: y, postfix: new HarmonyMethod(typeof(OldUpgrade), nameof(StepRange)));
        h.Patch(ingredient, prefix: y);
    }

    static void StepRange(TargetItemRecipeModel __instance, int __0, int __1)
    {
        try
        {
            lastRange = (__instance?.LootId, __0, __1);
        }
        catch (Exception)
        {
        }
    }

    static void Installed(Il2CppSystem.Collections.Generic.Dictionary<string, Item> items)
    {
        foreach (var kv in items)
            if (kv.Key != null && kv.Key.StartsWith("upgrade_", StringComparison.Ordinal) && kv.Value?.Attributes?.TryCast<RecipeAttributes>() is RecipeAttributes a)
                known[kv.Key] = a;
        Levels(items);
        Read(true);
        foreach (var kv in known)
            Adapt(kv.Key, kv.Value);
    }

    // Item upgrades to 30 levels like Dark Dominion (user request 2026-11-27): the panel writes the world's steps to upgrade_levels.json
    // (worlds.write_upgrade_levels: per class [{cost: [[loot, n]], sec, skip: [[loot, n]]}], max_level). Each upgrade recipe gets these steps
    // as its Costs (Level, Parts in credits / uridium and materials, BuildTimeSec, SkipCosts; missing rows are created) and every item's
    // UpgradableTrait the maximum (it was 16 / 20), so the Assembly's Upgrade tab goes up to max_level with the server's prices. Before
    // the old system's table (Adapt): with it on, the steps are paid in uridium as before.
    static void Levels(Il2CppSystem.Collections.Generic.Dictionary<string, Item> items)
    {
        string path = Path.Combine(Paths.BepInExRootPath, "openorbit", "upgrade_levels.json");
        if (!File.Exists(path))
            return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var root = doc.RootElement;
            int max = root.TryGetProperty("max_level", out var m) && m.TryGetInt32(out int mx) ? mx : 30;
            int recipes = 0, traits = 0;
            if (root.TryGetProperty("classes", out var classes))
                foreach (var cls in classes.EnumerateObject())
                {
                    if (!known.TryGetValue(cls.Name, out var a) || a?.Costs == null)
                        continue;
                    var costs = a.Costs;
                    int i = 0;
                    var real = new List<Dictionary<string, long>>();
                    steps[cls.Name] = real;
                    foreach (var row in cls.Value.EnumerateArray())
                    {
                        var amounts = new Dictionary<string, long>(StringComparer.Ordinal);
                        if (row.TryGetProperty("cost", out var cp) && cp.ValueKind == JsonValueKind.Array)
                            foreach (var p in cp.EnumerateArray())
                                if (p.ValueKind == JsonValueKind.Array && p.GetArrayLength() >= 2 && p[1].TryGetInt64(out long amount) && amount > 0)
                                {
                                    amounts[p[0].GetString()] = amount;
                                    if (amount > int.MaxValue)
                                        overCap.Add(cls.Name);
                                }
                        real.Add(amounts);
                        RecipeCosts c = i < costs.Count ? costs[i] : null;
                        if (c == null)
                        {
                            c = new RecipeCosts();
                            costs.Add(c);
                        }
                        c.Level = i + 1;
                        c.BuildTimeSec = row.TryGetProperty("sec", out var s) && s.TryGetInt32(out int sec) ? sec : 0;
                        c.Parts = Parts(row, "cost");
                        c.SkipCosts = Parts(row, "skip");
                        original.Remove(c.Pointer);                 // the old system's restore point: these parts
                        i++;
                    }
                    while (costs.Count > i)
                        costs.RemoveAt(costs.Count - 1);
                    recipes++;
                }
            foreach (var kv in items)
            {
                var list = kv.Value?.Traits?.Traits;
                if (list == null)
                    continue;
                foreach (var t in list)
                    if (t?.TryCast<UpgradableTrait>() is UpgradableTrait u && u.Levels != max)
                    {
                        u.Levels = max;
                        traits++;
                    }
            }
            // items the client's own recipes leave out (worlds.write_upgrade_levels "targets", upgrade_levels.json extra_items; user request
            // 2026-12-05: UGS-HP01, in LF-5's class6): added to the recipe's Targets, so the Upgrade tab offers them
            int added = 0;
            if (root.TryGetProperty("targets", out var targets) && targets.ValueKind == JsonValueKind.Object)
                foreach (var cls in targets.EnumerateObject())
                {
                    if (!known.TryGetValue(cls.Name, out var a) || a == null || cls.Value.ValueKind != JsonValueKind.Array)
                        continue;
                    var tg = a.Targets;
                    if (tg == null)
                    {
                        tg = new Il2CppSystem.Collections.Generic.List<string>();
                        a.Targets = tg;
                    }
                    foreach (var x in cls.Value.EnumerateArray())
                    {
                        string loot = x.GetString();
                        if (!string.IsNullOrEmpty(loot) && !tg.Contains(loot))
                        {
                            tg.Add(loot);
                            added++;
                        }
                    }
                }
            ImageDump.Log?.LogInfo($"upgrades: {recipes} recipes with the world's steps, {traits} item maximums -> {max}, {added} items added to recipes");
        }
        catch (Exception e)
        {
            ImageDump.Log?.LogWarning("upgrade levels: " + e.Message);
        }
    }

    static Il2CppSystem.Collections.Generic.List<BuildPart> Parts(JsonElement row, string key)
    {
        var list = new Il2CppSystem.Collections.Generic.List<BuildPart>();
        if (row.TryGetProperty(key, out var parts) && parts.ValueKind == JsonValueKind.Array)
            foreach (var p in parts.EnumerateArray())
                if (p.ValueKind == JsonValueKind.Array && p.GetArrayLength() >= 2 && p[1].TryGetInt64(out long n) && n > 0)
                    list.Add(Part(p[0].GetString(), (int)Math.Min(n, int.MaxValue)));
        return list;
    }

    static void Prepare(TargetItemRecipeModel __instance)
    {
        Read();
        if (__instance != null)
            Adapt(__instance.LootId, __instance.Attribute);
    }

    static void Adapt(string loot, RecipeAttributes a)
    {
        if (a?.Costs == null || (applied.TryGetValue(a.Pointer, out int s) && s == version))
            return;
        applied[a.Pointer] = version;
        table.TryGetValue(loot ?? "", out var cost);
        foreach (var c in a.Costs)
        {
            if (!original.TryGetValue(c.Pointer, out var own))
            {
                own = new (string, int)[c.Parts.Count];
                for (int j = 0; j < own.Length; j++)
                    own[j] = (c.Parts[j].LootID, c.Parts[j].Ammount);
                original[c.Pointer] = own;
            }
            int i = c.Level - 1;
            var new_ = new Il2CppSystem.Collections.Generic.List<BuildPart>();
            if (cost == null || i < 0 || i >= cost.Length)
                foreach (var (l, n) in own)
                    new_.Add(Part(l, n));
            else if (cost[i] > 0)
                new_.Add(Part(URIDIUM, cost[i]));
            c.Parts = new_;
        }
    }

    static BuildPart Part(string loot, int n)
    {
        var p = new BuildPart();
        p.LootID = loot;
        p.Ammount = n;
        return p;
    }

    internal static void Read(bool immediate = false)
    {
        long now = Environment.TickCount64;
        if (!immediate && now - lastCheck < 1000)
            return;
        lastCheck = now;
        var timestamp = File.Exists(route) ? File.GetLastWriteTimeUtc(route) : DateTime.MinValue;
        if (timestamp == lastRead)
            return;
        lastRead = timestamp;
        version++;
        table.Clear();
        if (timestamp != DateTime.MinValue)
            Load();
        foreach (var kv in known)
            Adapt(kv.Key, kv.Value);
    }

    static void Load()
    {
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(route));
            foreach (var g in doc.RootElement.EnumerateObject())
            {
                if (g.Value.ValueKind != JsonValueKind.Array)
                    continue;
                var d = new int[g.Value.GetArrayLength()];
                int i = 0;
                foreach (var n in g.Value.EnumerateArray())
                    d[i++] = n.TryGetInt32(out int x) ? x : 0;
                table[g.Name] = d;
            }
        }
        catch (Exception e)
        {
            ImageDump.Log?.LogWarning("eski yükseltme bedelleri okunamadı: " + e.Message);
        }
    }
}

// checks the file once a second even while the game is open (so the data is current before the recipe list comes from the server again)
public class OldUpgradeWatcher : UnityEngine.MonoBehaviour
{
    public OldUpgradeWatcher(IntPtr p) : base(p) { }

    void Update() => OldUpgrade.Read();
}
