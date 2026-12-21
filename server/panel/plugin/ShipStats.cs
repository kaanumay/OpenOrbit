// World Editor > Ships: a world can change a ship's or design's HP, speed, cargo and laser and generator slots (items.json ships/designs,
// player_profile.ship_row). The client keeps these in its own ship data and draws the hangar's laser and generator slots from it (its
// SlotableTrait), so a ship with more slots than the client's own showed only the client's number. The server sends the world's values at
// login (shop.ship_msgs) as old-protocol lines:
//   0|OOS|reset                                                        the values changed for another world are put back
//   0|OOS|set|<lootId>|<hp>|<speed>|<cargo>|<lasers>|<generators>|<rocket>|<extra>      one ship or design; -1 leaves a value as it is
// NetConnectionHelper.OnData handles these lines (the client does not know them). ShipAttributes (MaxHitPoints, Speed, MaxSpace, MaxLaser,
// MaxGen) and the "lasers" / "generators" / "heavy_guns" / "extras" slots of the item's SlotableTrait are set; every value changed here is put back on reset.
using System;
using System.Collections.Generic;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class ShipStats
{
    internal static ManualLogSource Log;
    const string PREFIX = "0|OOS|";

    // what was changed, with the client's own value (put back on reset)
    static readonly List<Action> undo = new();
    static readonly HashSet<string> changed = new();

    internal static void Apply(Harmony h)
    {
        var target = AccessTools.Method(typeof(NetConnectionHelper), nameof(NetConnectionHelper.OnData));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(ShipStats), nameof(Before)));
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
            else if (f[2] == "set" && f.Length >= 11)
                Set(f[3], int.Parse(f[4]), int.Parse(f[5]), int.Parse(f[6]), int.Parse(f[7]), int.Parse(f[8]), int.Parse(f[9]), int.Parse(f[10]));
        }
        catch (Exception e)
        {
            Log?.LogError("ship stats (" + cmd + "): " + e);
        }
        return false;
    }

    static void Set(string loot, int hp, int speed, int cargo, int lasers, int generators, int rocket, int extra)
    {
        var items = ItemDataProvider.Items;
        if (!items.ContainsKey(loot))
            return;
        var item = items[loot];
        if (!changed.Add(loot))
            return;                                   // set once per world: a second line for the same ship would lose the client's value
        var a = item.Attributes?.TryCast<ShipAttributes>();
        if (a != null)
        {
            if (hp >= 0) { var old = a.MaxHitPoints; undo.Add(() => a.MaxHitPoints = old); a.MaxHitPoints = (uint)hp; }
            if (speed >= 0) { var old = a.Speed; undo.Add(() => a.Speed = old); a.Speed = (uint)speed; }
            if (cargo >= 0) { var old = a.MaxSpace; undo.Add(() => a.MaxSpace = old); a.MaxSpace = (uint)cargo; }
            if (lasers >= 0) { var old = a.MaxLaser; undo.Add(() => a.MaxLaser = old); a.MaxLaser = (uint)lasers; }
            if (generators >= 0) { var old = a.MaxGen; undo.Add(() => a.MaxGen = old); a.MaxGen = (uint)generators; }
        }
        var traits = item.Traits?.Traits;
        if (traits != null)
            foreach (var t in traits)
            {
                var st = t.Type == SlotableTrait.TYPE ? t.TryCast<SlotableTrait>() : null;
                if (st?.Slots == null)
                    continue;
                foreach (var s in st.Slots)
                {
                    int n = s.Name == "lasers" ? lasers : s.Name == "generators" ? generators :
                            s.Name == "heavy_guns" ? rocket : s.Name == "extras" ? extra : -1;
                    if (n < 0)
                        continue;
                    var slot = s;
                    var old = slot.Size;
                    undo.Add(() => slot.Size = old);
                    slot.Size = (uint)n;
                }
            }
        Log?.LogInfo("ship stats: " + loot + " hp " + hp + " speed " + speed + " cargo " + cargo + " lasers " + lasers + " generators " + generators + " rocket " + rocket + " extra " + extra);
    }

    static void Reset()
    {
        for (int i = undo.Count - 1; i >= 0; i--)
            undo[i]();
        undo.Clear();
        changed.Clear();
    }
}
