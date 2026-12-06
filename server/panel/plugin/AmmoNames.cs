// Ammo names with the world's damage (user request 2026-11-14): laser ammo, rockets and rocket launcher rockets show the damage set in the
// World Editor's Weapons section: "RSB-75 (x7.5)", "R-310 (1000)", "Hellstorm (6000)". In the tooltip line and the description the game's
// standard value is replaced with the world's ("Base Laser Damage Multiplied x6" -> x7.5, "Average damage: 3000, shield transfer: 9000" ->
// only the 3000; replacing the last number changed the shield transfer of CBR, user report 2026-11-14). On PLAY the panel writes
// <client>/BepInEx/openorbit/ammo_names.json: {"<lootId>": {"tag": "x7.5", "value": "7.5", "std": "6"}} (panel/worlds.ammo_names). The
// client reads item texts with LocalizationManager.GetTextById("items_<lootId>_fullname" / "_tooltip_description" / "_description", ...):
// a postfix changes the result. The file is re-read when it changes (checked at most once a second). An item the client has no code for
// (UGS-HP01) gets the world's name as its "_code" (the shop's tile title and name label) and its kind as "_short" (the line under the name);
// any other text the client lacks comes from "key:<text id>" (the Upgrade tab's hit points line tooltip).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Text.RegularExpressions;
using BepInEx;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class AmmoNames
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly Dictionary<string, (string tag, string value, Regex std)> ammo = new(StringComparer.Ordinal);
    static string route;
    static DateTime lastRead = DateTime.MinValue;
    static long lastCheck;
    static int shown;
    const string NAME = "_fullname", TIP = "_tooltip_description", DESCRIPTION = "_description", PREFIX = "items_ammunition_";
    const string CODE = "_code", SHORT = "_short";

    internal static void Apply(Harmony h)
    {
        route = Path.Combine(Paths.BepInExRootPath, "openorbit", "ammo_names.json");
        var target = AccessTools.Method(typeof(LocalizationManager), nameof(LocalizationManager.GetTextById));
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(AmmoNames), nameof(After)));
    }

    // the standard number as the texts write it: 3000, 3,000, 3.000, 3 000; 7.5 or 7,5; not part of a longer number. A phrase with letters
    // (a drone's slot count, 2026-11-28: "с 2 отсеками", "two slots") as it is written, whole words only
    static Regex StdPattern(string std)
    {
        if (string.IsNullOrEmpty(std) || std == "0")
            return null;
        foreach (char ch in std)
            if (char.IsLetter(ch))
                return new Regex(@"(?<![\p{L}\d])" + Regex.Escape(std) + @"(?![\p{L}\d])");
        string body;
        var parts = std.Split('.');
        string whole = parts[0], frac = parts.Length > 1 ? parts[1] : null;
        var groups = new List<string>();
        for (int i = whole.Length; i > 0; i -= 3)
            groups.Insert(0, whole.Substring(Math.Max(0, i - 3), Math.Min(3, i)));
        body = string.Join(@"[,.  ]?", groups);
        if (frac != null)
            body += "[.,]" + frac;
        return new Regex(@"(?<![\d.,])" + body + @"(?![\d]|[.,]\d)");
    }

    // items whose whole description the world changed (formations; panel.formation_texts -> item_texts.json {lootId: text})
    static readonly Dictionary<string, string> texts = new(StringComparer.Ordinal);
    static string textRoute;
    static DateTime textRead = DateTime.MinValue;

    // refinery ore tooltips the world changed (worlds.lab_effects -> lab_effects.json {ore: [[label key, percent]]}): client key lab_effect_<ore>
    static readonly Dictionary<string, List<(string key, double pct)>> lab = new(StringComparer.Ordinal);
    static string labRoute;
    static DateTime labRead = DateTime.MinValue;
    static bool inLab;

    static void After(string __0, Category __1, ref string __result)
    {
        if (__0 == null)
            return;
        // an item the client has no code for (UGS-HP01, our own generator, 2026-12-05): the shop's grid tile title and the name above the
        // amount read items_<lootId>_code and stayed empty, the line under the name items_<lootId>_short (the item's kind, "Shield
        // generator"). Only where the client has none: the world's name ("name:<lootId>") and kind ("short:<lootId>", the panel's
        // item_texts.json) stand in
        if (string.IsNullOrEmpty(__result) || __result == __0)
        {
            Read();
            // any other client text the client has none of: "key:<id>" (the Upgrade tab's hit points line tooltip, UpgradeHpBuff.cs)
            if (texts.TryGetValue("key:" + __0, out var given))
            {
                __result = given;
                return;
            }
            string tail = !__0.StartsWith("items_", StringComparison.Ordinal) ? null : __0.EndsWith(CODE, StringComparison.Ordinal) ? CODE
                : __0.EndsWith(SHORT, StringComparison.Ordinal) ? SHORT : null;
            if (tail != null)
            {
                string key = (tail == CODE ? "name:" : "short:") + __0.Substring("items_".Length, __0.Length - "items_".Length - tail.Length);
                if (texts.TryGetValue(key, out var own))
                    __result = own;
                return;
            }
        }
        if (__result == null)
            return;
        if (!inLab && __0.StartsWith("lab_effect_", StringComparison.Ordinal))
        {
            Read();
            if (!lab.TryGetValue(__0.Substring("lab_effect_".Length), out var rows))
                return;
            inLab = true;                            // the labels below come through this method too
            try
            {
                var parts = new List<string>();
                foreach (var (key, pct) in rows)
                {
                    string label = LocalizationManager.GetTextById(key, __1);
                    parts.Add((string.IsNullOrEmpty(label) || label == key ? key : label) + " " + (pct > 0 ? "+" : "")
                              + pct.ToString("0.##", CultureInfo.InvariantCulture) + "%");
                }
                __result = string.Join(", ", parts);
            }
            finally
            {
                inLab = false;
            }
            return;
        }
        if (!__0.StartsWith("items_", StringComparison.Ordinal))
            return;
        string end = __0.EndsWith(NAME, StringComparison.Ordinal) ? NAME : __0.EndsWith(TIP, StringComparison.Ordinal) ? TIP
            : __0.EndsWith(DESCRIPTION, StringComparison.Ordinal) ? DESCRIPTION : null;
        if (end == null)
            return;
        Read();
        string loot = __0.Substring("items_".Length, __0.Length - "items_".Length - end.Length);
        string was = __result;
        if (end == NAME)
        {
            if (texts.TryGetValue("name:" + loot, out var nm))
                __result = nm;                           // the world renamed it (NPC Nuke -> Ghost Attack)
            else if (__0.StartsWith(PREFIX, StringComparison.Ordinal) && ammo.TryGetValue(loot, out var a))
                __result = __result + " (" + a.tag + ")";
        }
        else if (texts.TryGetValue(loot, out var t))
            __result = t;                                // the world rewrote the whole text (formations)
        else if (values.TryGetValue(loot, out var subs))
            __result = Substitute(__result, subs);       // the world's values in place of the game's (one pass)
        if (end == DESCRIPTION)
        {
            string line = ItemDescriptions.Line(loot);   // a ship, drone or the P.E.T. whose slots the world changed: its slots below
            if (!string.IsNullOrEmpty(line))
                __result = (__result ?? "").TrimEnd() + "\n\n" + line;
        }
        if (shown < 6 && !ReferenceEquals(was, __result) && was != __result)
        {
            shown++;
            Log?.LogInfo($"item texts: {__0} -> {__result}");
        }
    }

    // changed values (worlds.item_changes -> item_values.json {lootId: [[standard, world], ...]})
    static readonly Dictionary<string, List<(Regex std, string value)>> values = new(StringComparer.Ordinal);
    static string valueRoute;
    static DateTime valueRead = DateTime.MinValue;

    // every standard number is first marked, then the marks become the world's values: a value is never replaced again by a later pair
    static string Substitute(string s, List<(Regex std, string value)> subs)
    {
        for (int i = 0; i < subs.Count; i++)
        {
            int k = i;
            s = subs[i].std.Replace(s, _ => "\u0001" + k + "\u0002");
        }
        return Regex.Replace(s, "\u0001(\\d+)\u0002", m => subs[int.Parse(m.Groups[1].Value)].value);
    }

    static void Read()
    {
        long now = Environment.TickCount64;
        if (now - lastCheck < 1000)
            return;
        lastCheck = now;
        try
        {
            textRoute ??= Path.Combine(Paths.BepInExRootPath, "openorbit", "item_texts.json");
            var ts = File.Exists(textRoute) ? File.GetLastWriteTimeUtc(textRoute) : DateTime.MinValue;
            if (ts != textRead)
            {
                textRead = ts;
                texts.Clear();
                if (ts != DateTime.MinValue)
                {
                    using var td = JsonDocument.Parse(File.ReadAllText(textRoute));
                    foreach (var g in td.RootElement.EnumerateObject())
                        if (g.Value.ValueKind == JsonValueKind.String)
                            texts[g.Name] = g.Value.GetString();
                    Log?.LogInfo($"item texts: {texts.Count} items with the world's text");
                }
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("item texts could not be read: " + e.Message);
        }
        try
        {
            valueRoute ??= Path.Combine(Paths.BepInExRootPath, "openorbit", "item_values.json");
            var ts = File.Exists(valueRoute) ? File.GetLastWriteTimeUtc(valueRoute) : DateTime.MinValue;
            if (ts != valueRead)
            {
                valueRead = ts;
                values.Clear();
                if (ts != DateTime.MinValue)
                {
                    using var vd = JsonDocument.Parse(File.ReadAllText(valueRoute));
                    foreach (var g in vd.RootElement.EnumerateObject())
                    {
                        var subs = new List<(Regex, string)>();
                        foreach (var r in g.Value.EnumerateArray())
                        {
                            var re = StdPattern(r[0].GetString());
                            if (re != null)
                                subs.Add((re, r[1].GetString()));
                        }
                        if (subs.Count > 0)
                            values[g.Name] = subs;
                    }
                    Log?.LogInfo($"item values: {values.Count} items with the world's values");
                }
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("item values could not be read: " + e.Message);
        }
        try
        {
            labRoute ??= Path.Combine(Paths.BepInExRootPath, "openorbit", "lab_effects.json");
            var ts = File.Exists(labRoute) ? File.GetLastWriteTimeUtc(labRoute) : DateTime.MinValue;
            if (ts != labRead)
            {
                labRead = ts;
                lab.Clear();
                if (ts != DateTime.MinValue)
                {
                    using var ld = JsonDocument.Parse(File.ReadAllText(labRoute));
                    foreach (var g in ld.RootElement.EnumerateObject())
                    {
                        var rows = new List<(string, double)>();
                        foreach (var r in g.Value.EnumerateArray())
                            rows.Add((r[0].GetString(), r[1].GetDouble()));
                        lab[g.Name] = rows;
                    }
                    Log?.LogInfo($"lab effects: {lab.Count} ores with the world's refinery bonus");
                }
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("lab effects could not be read: " + e.Message);
        }
        try
        {
            var timestamp = File.Exists(route) ? File.GetLastWriteTimeUtc(route) : DateTime.MinValue;
            if (timestamp == lastRead)
                return;
            lastRead = timestamp;
            ammo.Clear();
            if (timestamp == DateTime.MinValue)
                return;
            using var doc = JsonDocument.Parse(File.ReadAllText(route));
            foreach (var g in doc.RootElement.EnumerateObject())
            {
                if (g.Value.ValueKind != JsonValueKind.Object || !g.Value.TryGetProperty("tag", out var t) || !g.Value.TryGetProperty("value", out var v))
                    continue;
                string std = g.Value.TryGetProperty("std", out var s) ? s.GetString() : null;
                string value = v.GetString();
                ammo[g.Name] = (t.GetString(), value, std != value ? StdPattern(std) : null);
            }
            Log?.LogInfo($"ammo names: {ammo.Count} ammo with the world's damage");
        }
        catch (Exception e)
        {
            Log?.LogWarning("ammo names could not be read: " + e.Message);
        }
    }
}
