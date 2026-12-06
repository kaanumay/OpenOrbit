// Item pictures the client's atlas lacks (user report 2026-11-15: the red and blue booty keys were white squares in the shop): the atlas has
// only their 30x30 pictures (booty-key-red_30x30, booty-key-blue_30x30) while the shop asks for the 100x100 ones; the same keys' big pictures
// are there under the "overhaul-march" deal names. A prefix on the client's picture loaders changes the missing name to the existing one.
// Pictures the client has none of at all (user request 2026-12-05: the UGS-HP01 shield generator, whose data the client has, had no icon):
// the panel copies its own on PLAY to BepInEx/openorbit/item_icons/<sprite name>.png (ugs-hp01_100x100.png ...). Every icon of the client
// ends in SpriteAtlas.GetSprite (IconHelper.LoadIconSprite -> ResourcesComponentSystem.LoadSpriteAtlas -> GetSprite; UIItemSystem.
// SplitIconIdToSprite goes the same way): when the atlas answers "no such picture" for one of those names, a postfix gives the plugin's
// own sprite; ResourcesComponentSystem.LoadSprite (by path) the same.
using System;
using System.Collections.Generic;
using System.IO;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;
using UnityEngine.U2D;

namespace OpenOrbit;

static class MissingIcons
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly Dictionary<string, string> SAME = new()
    {
        ["booty-key-red_100x100"] = "booty-key-overhaul-march-red_100x100",
        ["booty-key-blue_100x100"] = "booty-key-overhaul-march-blue_100x100",
        // the Extra Gold Pass has no picture at all in 1.1.119 (user report 2026-11-27): the Gold Pass's
        ["ext-gold-pass_100x100"] = "gold-pass_100x100",
        ["ext-gold-pass_30x30"] = "gold-pass_30x30",
    };
    static int shown;

    internal static void Apply(Harmony h)
    {
        int n = 0;
        // (type, method, parameter types, prefix): the exact overload (a name alone was ambiguous: AmbiguousMatchException, live log
        // 2026-11-15) and the prefix that names its string parameters
        foreach (var (type, name, args, pre) in new[] {
                     (typeof(IconHelper), "LoadIconSprite", new[] { typeof(string), typeof(string) }, nameof(Two)),
                     (typeof(IconHelper), "LoadIconSpriteAsync", new[] { typeof(string), typeof(string) }, nameof(Two)),
                     (typeof(UIItemSystem), "SplitIconIdToSprite", new[] { typeof(string) }, nameof(First)),
                     (typeof(ResourcesComponentSystem), "LoadSprite", new[] { typeof(ResourcesComponent), typeof(string) }, nameof(Second)) })
        {
            try
            {
                var m = AccessTools.Method(type, name, args);
                if (m == null)
                    continue;
                h.Patch(m, prefix: new HarmonyMethod(typeof(MissingIcons), pre));
                n++;
            }
            catch (Exception e)
            {
                Log?.LogWarning($"missing pictures: {type.Name}.{name} not patched: {e.Message}");
            }
        }
        if (n == 0)
            throw new MissingMethodException("no picture loader found");
        try
        {
            ApplyOwn(h);
        }
        catch (Exception e)
        {
            Log?.LogWarning("own item pictures not patched: " + e.Message);
        }
    }

    // ---- the plugin's own pictures (item_icons)
    static readonly Dictionary<string, string> ownFiles = new(StringComparer.OrdinalIgnoreCase);     // sprite name -> file
    static readonly Dictionary<string, Sprite> ownSprites = new(StringComparer.OrdinalIgnoreCase);
    static readonly HashSet<string> ownBases = new(StringComparer.OrdinalIgnoreCase);                 // ugs-hp01 (a size the folder lacks is logged)
    static readonly HashSet<string> missed = new(StringComparer.OrdinalIgnoreCase);
    static int ownShown;

    static void ApplyOwn(Harmony h)
    {
        string dir = Path.Combine(Paths.BepInExRootPath, "openorbit", "item_icons");
        if (Directory.Exists(dir))
            foreach (var f in Directory.GetFiles(dir, "*.png"))
            {
                string name = Path.GetFileNameWithoutExtension(f);
                ownFiles[name] = f;
                int cut = name.LastIndexOf('_');
                ownBases.Add(cut > 0 ? name.Substring(0, cut) : name);
            }
        if (ownFiles.Count == 0)
            return;
        var get = AccessTools.Method(typeof(SpriteAtlas), nameof(SpriteAtlas.GetSprite), new[] { typeof(string) });
        if (get == null)
            throw new MissingMethodException("SpriteAtlas.GetSprite");
        h.Patch(get, postfix: new HarmonyMethod(typeof(MissingIcons), nameof(AtlasAfter)));
        var load = AccessTools.Method(typeof(ResourcesComponentSystem), "LoadSprite", new[] { typeof(ResourcesComponent), typeof(string) });
        if (load != null)
            h.Patch(load, postfix: new HarmonyMethod(typeof(MissingIcons), nameof(PathAfter)));
        Log?.LogInfo($"own item pictures: {ownFiles.Count} ({string.Join(", ", ownFiles.Keys)})");
    }

    static void AtlasAfter(string __0, ref Sprite __result)
    {
        if (__result != null || string.IsNullOrEmpty(__0))
            return;
        var s = Own(__0);
        if (s != null)
            __result = s;
    }

    static void PathAfter(string __1, ref Sprite __result)
    {
        if (__result != null || string.IsNullOrEmpty(__1))
            return;
        var s = Own(Path.GetFileNameWithoutExtension(__1));
        if (s != null)
            __result = s;
    }

    // the sprite of an own picture (made once, kept for the session) or null
    static Sprite Own(string name)
    {
        if (!ownFiles.TryGetValue(name, out var file))
        {
            foreach (var b in ownBases)                   // one of ours in a size the folder lacks: said once (live checks name the size)
                if (name.StartsWith(b, StringComparison.OrdinalIgnoreCase) && missed.Add(name))
                    Log?.LogInfo($"own item picture: the client asked for {name}, no such file");
            return null;
        }
        if (ownSprites.TryGetValue(name, out var s) && s != null)
            return s;
        try
        {
            var t = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            if (!ImageConversion.LoadImage(t, (Il2CppStructArray<byte>)File.ReadAllBytes(file), true))
                return null;
            t.name = "openorbit_" + name;
            t.wrapMode = TextureWrapMode.Clamp;
            t.hideFlags = HideFlags.DontUnloadUnusedAsset;
            s = Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(0.5f, 0.5f), 100f);
            s.name = name;
            s.hideFlags = HideFlags.DontUnloadUnusedAsset;
            ownSprites[name] = s;
            if (ownShown++ < 8)
                Log?.LogInfo($"own item picture: {name} ({t.width}x{t.height}) given to the client");
            return s;
        }
        catch (Exception e)
        {
            Log?.LogWarning($"own item picture {name}: {e.Message}");
            return null;
        }
    }

    // LiveCheck: the own pictures and what was asked
    internal static string Report() => $"own pictures {ownFiles.Count}, made {ownSprites.Count} ({string.Join(", ", ownSprites.Keys)}), asked without a file: {string.Join(", ", missed)}";

    static void Two(ref string __0, ref string __1)
    {
        __0 = Fix(__0);
        __1 = Fix(__1);
    }

    static void First(ref string __0) => __0 = Fix(__0);

    static void Second(ref string __1) => __1 = Fix(__1);

    // a missing picture's name (alone or in a path) becomes the existing one; a quick look first: every picture load goes through here
    static string Fix(string s)
    {
        if (string.IsNullOrEmpty(s) || (s.IndexOf("booty-key-", StringComparison.Ordinal) < 0 && s.IndexOf("ext-gold-pass", StringComparison.Ordinal) < 0))
            return s;
        foreach (var kv in SAME)
        {
            if (!s.Contains(kv.Key))
                continue;
            string r = s.Replace(kv.Key, kv.Value);
            if (shown++ < 4)
                Log?.LogInfo($"missing picture: {s} -> {r}");
            return r;
        }
        return s;
    }
}
