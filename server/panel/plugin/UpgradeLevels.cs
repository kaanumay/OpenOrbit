// World Editor > Assembly > Upgrades: a world can raise an upgrade class's highest level (upgrades.py). The client keeps the upgrade recipes in its
// own data (RecipeAttributes.Costs: one RecipeCosts row per level, built in DarkOrbit.Upgrade.Initialize) and only offers levels it has a row for,
// so the server sends the extra rows at login (upgrades.client_overrides, before the recipe list) as old-protocol lines:
//   0|OOU|reset                                                         the rows added for another world are dropped
//   0|OOU|set|<class>|<level>|<seconds>|<loot>:<n>,...|<loot>:<n>,...    time, cost and skip cost of one extra level (the skip cost
//                                                                       is the last row's, as on the server: taken from that row)
//   0|OOU|items|<levels>|<loot>,...                                     the class's items: their own highest level (UpgradableTrait.Levels)
//                                                                       raised too, as the Upgrade window stops at the lower of the two
// U1: NetConnectionHelper.OnData handles these lines (the client does not know them). A level the recipe already has is updated if it was added
// here, left alone if it is the client's own; a new level is appended after the last row. The old upgrade system (LegacyUpgrade.cs) is
// re-applied afterwards so the new rows get its uridium cost too.
// The bonus per level a world changes is applied by the server (ship stats); the item tooltip keeps the client's own percent.
using System;
using System.Collections.Generic;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;
using Parts = Il2CppSystem.Collections.Generic.List<DarkOrbit.BuildPart>;

namespace OpenOrbit;

static class UpgradeLevels
{
    internal static ManualLogSource Log;
    const string PREFIX = "0|OOU|";

    // recipe -> the rows added here (removed again on reset)
    static readonly Dictionary<string, List<RecipeCosts>> added = new();
    // upgradable trait -> its own Levels (put back on reset)
    static readonly List<(UpgradableTrait trait, int levels)> raised = new();

    internal static void Apply(Harmony h)
    {
        var target = AccessTools.Method(typeof(NetConnectionHelper), nameof(NetConnectionHelper.OnData));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(UpgradeLevels), nameof(Before)));
    }

    static bool Before(string cmd)
    {
        if (cmd == null || !cmd.StartsWith(PREFIX, StringComparison.Ordinal))
            return true;
        try
        {
            var f = cmd.Split('|');
            if (f[2] == "reset")
                Reset();
            else if (f[2] == "set" && f.Length >= 8)
                Set(f[3], int.Parse(f[4]), int.Parse(f[5]), Read(f[6]));
            else if (f[2] == "items" && f.Length >= 5)
                Raise(int.Parse(f[3]), f[4].Split(','));
            OldUpgrade.Refresh();
        }
        catch (Exception e)
        {
            Log?.LogError("upgrade levels (" + cmd + "): " + e);
        }
        return false;
    }

    static Parts Read(string text)
    {
        var list = new Parts();
        if (string.IsNullOrEmpty(text))
            return list;
        foreach (var pair in text.Split(','))
        {
            var p = pair.Split(':');
            var part = new BuildPart();
            part.LootID = p[0];
            part.Ammount = int.Parse(p[1]);
            list.Add(part);
        }
        return list;
    }

    static RecipeAttributes Attributes(string key)
    {
        var items = ItemDataProvider.Items;
        return items.ContainsKey(key) ? items[key].Attributes?.TryCast<RecipeAttributes>() : null;
    }

    static void Set(string key, int level, int seconds, Parts parts)
    {
        var a = Attributes(key);
        if (a?.Costs == null || a.Costs.Count == 0)
            throw new InvalidOperationException(key + " is not an upgrade recipe");
        if (!added.TryGetValue(key, out var mine))
            added[key] = mine = new List<RecipeCosts>();
        foreach (var c in a.Costs)
            if (c.Level == level)
            {
                if (!mine.Exists(x => x.Pointer == c.Pointer))
                    return;                                       // the client's own level
                c.BuildTimeSec = seconds;
                c.Parts = parts;
                return;
            }
        var last = a.Costs[a.Costs.Count - 1];
        var cost = new RecipeCosts();
        cost.Level = level;
        cost.BuildTimeSec = seconds;
        cost.Parts = parts;
        cost.SkipCosts = last.SkipCosts;                   // the skip cost of an extra level is the last level's (upgrades.extra_rows)
        a.Costs.Add(cost);
        mine.Add(cost);
        Log?.LogInfo("upgrade levels: " + key + " level " + level);
    }

    static void Raise(int levels, string[] loots)
    {
        var items = ItemDataProvider.Items;
        foreach (var loot in loots)
        {
            if (!items.ContainsKey(loot))
                continue;
            var traits = items[loot].Traits?.Traits;
            if (traits == null)
                continue;
            foreach (var t in traits)
            {
                var up = t.Type == UpgradableTrait.TYPE ? t.TryCast<UpgradableTrait>() : null;
                if (up == null || up.Levels >= levels)
                    continue;
                if (!raised.Exists(x => x.trait.Pointer == up.Pointer))
                    raised.Add((up, up.Levels));
                up.Levels = levels;
            }
        }
    }

    static void Reset()
    {
        foreach (var (trait, levels) in raised)
            trait.Levels = levels;
        raised.Clear();
        foreach (var kv in added)
        {
            var a = Attributes(kv.Key);
            if (a?.Costs == null)
                continue;
            for (int i = a.Costs.Count - 1; i >= 0; i--)
                if (kv.Value.Exists(x => x.Pointer == a.Costs[i].Pointer))
                    a.Costs.RemoveAt(i);
        }
        added.Clear();
    }
}
