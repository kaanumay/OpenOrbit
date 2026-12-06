// The font of the plugin's own windows (ReactorWindow, EventWindow): one that has every Russian letter (user report 2026-11-24: the
// reactors' title bar showed "□ровень пилота 16" and the status line "□епром"). The windows took the font of the top bar's label
// (UIMainCenterNew _barLabel), which lacks some capitals (У, С); texts built with their words went to the system font through the coverage
// check, but texts filled in later (status line, title bar) did not, and their missing letters came out as squares. Here the font comes from
// the client's own texts, the most used first, the first one that covers the alphabet (with its fallbacks); the bar label's stays when none
// does (the system font then draws what is missing, as before).
using System;
using System.Collections.Generic;
using System.Linq;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

internal static class UiText
{
    const string RU = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя";
    const string RU_CORE = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЫЬЭЮЯабвгдежзийклмнопрстуфхцчшщыьэюя";    // without Ё / Ъ
    static TMP_FontAsset picked;

    internal static bool Covers(TMP_FontAsset f, string text)
    {
        if (f == null || string.IsNullOrEmpty(text))
            return f != null;
        try { return f.HasCharacters(text, out Il2CppStructArray<uint> _, true, true); }
        catch (Exception) { return false; }
    }

    internal static TMP_FontAsset Pick(TMP_FontAsset first, BepInEx.Logging.ManualLogSource log)
    {
        if (picked != null)
            return picked;
        var used = new Dictionary<int, (TMP_FontAsset f, int n)>();
        try
        {
            foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TextMeshProUGUI>()))
            {
                var t = o.TryCast<TextMeshProUGUI>();
                var f = t != null ? t.font : null;
                if (f == null)
                    continue;
                int id = f.GetInstanceID();
                used[id] = used.TryGetValue(id, out var c) ? (f, c.n + 1) : (f, 1);
            }
        }
        catch (Exception e)
        {
            log?.LogWarning("window font: client texts not read: " + e.Message);
        }
        var all = new List<TMP_FontAsset>();
        try
        {
            foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_FontAsset>()))
            {
                var f = o.TryCast<TMP_FontAsset>();
                if (f != null)
                    all.Add(f);
            }
        }
        catch (Exception) { }
        foreach (var test in new[] { RU, RU_CORE })
        {
            var order = new List<(TMP_FontAsset f, string why)> { (first, "the top bar's") };
            order.AddRange(used.Values.OrderByDescending(c => c.n).Select(c => (c.f, $"used by {c.n} client texts")));
            order.Add((TMP_Settings.defaultFontAsset, "TMP default"));
            order.AddRange(all.Select(f => (f, "loaded")));
            foreach (var (f, why) in order)
                if (f != null && Covers(f, test))
                {
                    picked = f;
                    log?.LogInfo($"window font: '{f.name}' ({why}){(test == RU ? "" : ", without Ё/Ъ")}");
                    return f;
                }
        }
        log?.LogWarning("window font: none has every Russian letter; the system font draws the missing ones");
        return first;
    }
}
