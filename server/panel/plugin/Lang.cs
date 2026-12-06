// The plugin's own texts in the client's language (user request 2026-12-06: "проверь если все переведено на др языки с русского"): the
// windows and labels this plugin adds (clan window, Event Center, reactors, the gate window's token button, the Hermes Gate label, timers)
// were in English and Russian only, a few in Turkish too. Every text stays written in English in the code with its Russian next to it;
// BepInEx/openorbit/plugin_texts.json (the panel copies server/panel/plugin/plugin_texts.json there on PLAY) holds the other languages of
// the panel: {"<English>": {"ru": ..., "tr": ..., "de": ..., "es": ..., "fr": ..., "pl": ..., "pt": ...}}. The client's language comes from
// its LocalizationManager; a language or a text the table lacks shows English. LiveCheck can force a language (Override) for screenshots.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

internal static class Lang
{
    internal static BepInEx.Logging.ManualLogSource Log;
    internal static string Override;                     // LiveCheck: the plugin's texts in this language (the client's own stay as they are)
    static string code;
    static float codeAt = -100f;
    static Dictionary<string, Dictionary<string, string>> table;
    static DateTime tableTime;
    static float tableAt = -100f;

    // the client's language, two letters ("ru", "de" ...), read again every two seconds (the player can change it in the settings)
    internal static string Code()
    {
        if (!string.IsNullOrEmpty(Override))
            return Override;
        float now = Now();
        if (code == null || now - codeAt > 2f || now < codeAt)
        {
            codeAt = now;
            string c = "en";
            try { c = (LocalizationManager.GetLocalizedLanguageCode() ?? "en").Trim().ToLowerInvariant(); } catch (Exception) { }
            code = c.Length > 2 ? c.Substring(0, 2) : c.Length == 2 ? c : "en";
        }
        return code;
    }

    internal static bool Ru => Code() == "ru";

    // an English text in the client's language: Russian as written next to it in the code, the other languages from the table
    internal static string L(string en, string ru = null)
    {
        if (string.IsNullOrEmpty(en))
            return en;
        string c = Code();
        if (c == "en")
            return en;
        if (c == "ru")
            return ru ?? Find(en, "ru") ?? en;
        return Find(en, c) ?? en;
    }

    // the same with {0} {1} … filled in
    internal static string F(string en, string ru, params object[] a)
    {
        string s = L(en, ru);
        try { return a.Length > 0 ? string.Format(System.Globalization.CultureInfo.InvariantCulture, s, a) : s; }
        catch (FormatException) { return string.Format(System.Globalization.CultureInfo.InvariantCulture, en, a); }
    }

    internal static string Find(string en, string lang)
    {
        var t = Table();
        return t != null && t.TryGetValue(en, out var m) && m.TryGetValue(lang, out var s) && !string.IsNullOrEmpty(s) ? s : null;
    }

    static Dictionary<string, Dictionary<string, string>> Table()
    {
        float now = Now();
        if (table != null && now - tableAt < 5f && now >= tableAt)
            return table;
        tableAt = now;
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", "plugin_texts.json");
        try
        {
            if (!File.Exists(p))
                return table;
            var t = File.GetLastWriteTimeUtc(p);
            if (table != null && t == tableTime)
                return table;
            var d = new Dictionary<string, Dictionary<string, string>>();
            using (var doc = JsonDocument.Parse(File.ReadAllText(p)))
                foreach (var e in doc.RootElement.EnumerateObject())
                {
                    if (e.Value.ValueKind != JsonValueKind.Object)
                        continue;
                    var m = new Dictionary<string, string>();
                    foreach (var x in e.Value.EnumerateObject())
                        if (x.Value.ValueKind == JsonValueKind.String)
                            m[x.Name] = x.Value.GetString();
                    d[e.Name] = m;
                }
            table = d;
            tableTime = t;
            Log?.LogInfo($"plugin texts: {d.Count} texts in the other languages");
        }
        catch (Exception e)
        {
            Log?.LogWarning("plugin texts not read: " + e.Message);
        }
        return table;
    }

    static float Now()
    {
        try { return Time.unscaledTime; } catch (Exception) { return (float)(DateTime.UtcNow - DateTime.UnixEpoch).TotalSeconds; }
    }

    // a duration: days / hours / minutes / seconds with the language's short units ("2d 5h", "3h 07m", "4m 09s"; Seconds: "45s")
    internal static string Seconds(long s) => s + UnitSet().Item4;

    internal static string Units(long d, long h, long m, long s, int parts = 2)
    {
        var u = UnitSet();
        if (d >= 1)
            return $"{d}{u.Item1} {h}{u.Item2}";
        if (h >= 1)
            return $"{h}{u.Item2} {m:00}{u.Item3}";
        return parts > 1 ? $"{m}{u.Item3} {s:00}{u.Item4}" : $"{m}{u.Item3}";
    }

    static (string, string, string, string) UnitSet()
    {
        return Code() switch
        {
            "ru" => ("д", "ч", "м", "с"),
            "tr" => ("g", "s", "dk", "sn"),
            "de" => ("T", "Std", "Min", "s"),
            "es" => ("d", "h", "min", "s"),
            "fr" => ("j", "h", "min", "s"),
            "pl" => ("d", "godz", "min", "s"),
            "pt" => ("d", "h", "min", "s"),
            _ => ("d", "h", "m", "s"),
        };
    }
}
