// Item descriptions with the world's numbers (user request 2026-11-28: "если я поменяю и добавлю лазеры караблю то в описаннии будет мое
// количество а не стандарт ... также с петов и дронами если я добавлю слоты что бы были в описании").
//   * The shop's ship panel (_descriptionPanel: lasers, generators, extras, ship modules, HP, speed, cargo) is filled from the client's own
//     item data, which is neither the server's nor the world's: live Hammerclaw Plus showed lasers 12 / generators 14 while the server
//     gives 14 / 16 and this world 18 / 18. After the client (UIShopSystem.ShowShipInfo and OnClickItem) the plugin writes the server's
//     own counts of every ship and design (panel.write_item_descriptions -> item_descriptions.json 'stats').
//   * Below the description of a ship, drone or the P.E.T. whose slots the world changed: one line with all of its slots in this world
//     ('lines', written in the panel's language), e.g. "Слоты в этом мире: Лазеры 30 · Генераторы 30 · Дополнения 7 · ...". The drone
//     texts' own count ("с 2 отсеками") is replaced by AmmoNames from item_values.json (worlds.drone_slot_subs).
// The file is re-read when it changes (at most once a second).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

static class ItemDescriptions
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly Dictionary<string, Dictionary<string, long>> stats = new(StringComparer.Ordinal);
    static readonly Dictionary<string, string> lines = new(StringComparer.Ordinal);
    static string route;
    static DateTime read = DateTime.MinValue;
    static long lastCheck;
    static int said;

    // the shop panel's text objects -> the stat they show
    static readonly (string text, string key, bool grouped)[] PANEL =
    {
        ("_lasersText", "lasers", false), ("_generatorsText", "generators", false), ("_extrasText", "extras", false),
        ("_upgrade_ModulesText", "ship_upgrades", false), ("_hpText", "hp", true), ("_speedText", "speed", true), ("_cargoText", "cargo", true),
    };

    internal static void Apply(Harmony h)
    {
        route = Path.Combine(Paths.BepInExRootPath, "openorbit", "item_descriptions.json");
        int n = 0;
        var info = AccessTools.Method(typeof(UIShopSystem), nameof(UIShopSystem.ShowShipInfo));
        if (info != null)
        {
            h.Patch(info, postfix: new HarmonyMethod(typeof(ItemDescriptions), nameof(AfterInfo)));
            n++;
        }
        var click = AccessTools.Method(typeof(UIShopSystem), nameof(UIShopSystem.OnClickItem));
        if (click != null)
        {
            h.Patch(click, postfix: new HarmonyMethod(typeof(ItemDescriptions), nameof(AfterClick)));
            n++;
        }
        if (n == 0)
            throw new MissingMethodException("UIShopSystem.ShowShipInfo / OnClickItem");
        Read();
    }

    // the description line of an item whose slots the world changed (AmmoNames adds it below the item's "_description")
    internal static string Line(string loot)
    {
        Read();
        return loot != null && lines.TryGetValue(loot, out var l) ? l : null;
    }

    static void AfterInfo(UIShop __0, Item __1, Transform __2)
    {
        try
        {
            string loot = __1?.Attributes?.LootId;
            Fill(__2 != null ? __2 : __0?.View?.UITransform, loot);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void AfterClick(UIShop __0)
    {
        try
        {
            if (__0 == null)
                return;
            Fill(__0.View?.UITransform, __0.ClickLootId);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void Fill(Transform root, string loot)
    {
        if (root == null || string.IsNullOrEmpty(loot))
            return;
        Read();
        if (!stats.TryGetValue(loot, out var v))
            return;
        int set = 0;
        foreach (var t in root.GetComponentsInChildren<TMP_Text>(true))
        {
            if (t == null)
                continue;
            foreach (var (name, key, grouped) in PANEL)
            {
                if (t.name != name || !v.TryGetValue(key, out long n))
                    continue;
                string s = grouped ? n.ToString("#,0", CultureInfo.InvariantCulture) : n.ToString(CultureInfo.InvariantCulture);
                if (t.text != s)
                {
                    if (said < 4)
                        Log?.LogInfo($"item descriptions: {loot} {key} '{t.text}' -> '{s}'");
                    t.text = s;
                    set++;
                }
                break;
            }
        }
        if (set > 0 && said < 4)
            said++;
    }

    static void Warn(Exception e)
    {
        if (said++ < 6)
            Log?.LogWarning("item descriptions: " + e.Message);
    }

    static void Read()
    {
        long now = Environment.TickCount64;
        if (now - lastCheck < 1000)
            return;
        lastCheck = now;
        try
        {
            var ts = File.Exists(route) ? File.GetLastWriteTimeUtc(route) : DateTime.MinValue;
            if (ts == read)
                return;
            read = ts;
            stats.Clear();
            lines.Clear();
            if (ts == DateTime.MinValue)
                return;
            using var doc = JsonDocument.Parse(File.ReadAllText(route));
            if (doc.RootElement.TryGetProperty("stats", out var st))
                foreach (var item in st.EnumerateObject())
                {
                    var m = new Dictionary<string, long>(StringComparer.Ordinal);
                    foreach (var p in item.Value.EnumerateObject())
                        if (p.Value.TryGetInt64(out long n))
                            m[p.Name] = n;
                    stats[item.Name] = m;
                }
            if (doc.RootElement.TryGetProperty("lines", out var ln))
                foreach (var item in ln.EnumerateObject())
                    if (item.Value.ValueKind == JsonValueKind.String)
                        lines[item.Name] = item.Value.GetString();
            Log?.LogInfo($"item descriptions: {stats.Count} ships with the server's numbers, {lines.Count} descriptions with the world's slots");
        }
        catch (Exception e)
        {
            Log?.LogWarning("item descriptions could not be read: " + e.Message);
        }
    }
}
