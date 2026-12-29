// Mods: images and sounds that replace the client's (guide: docs/modding/README.md). Everything the client loads by address goes through
// DarkOrbit.ResourcesComponentSystem.LoadTexture (3D textures of ships, drones, aliens, stations ...), LoadSprite and LoadAudioClip. A postfix gives
// the mod's file instead of the result; the original is still loaded, so the client's own reference counts stay right.
// The file for an address is assets/<address> with any known extension, upper and lower case being the same. The client asks for 3D textures in the size of
// its graphics setting (Texture/goliath_diffuse_512.png): a file without the size (assets/Texture/goliath_diffuse.dds) serves all sizes.
// The replacement is not kept alive here, only its instance id: it goes with Resources.UnloadUnusedAssets (map change) like the client's own and is
// read again when needed. The client is a 32-bit process: past TextureMB of replacements or AddressSpaceMB of address space the original stays.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using BepInEx.Configuration;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using Object = UnityEngine.Object;

namespace OpenOrbit;

static class ModAssets
{
    static readonly Regex SIZE = new(@"_(128|256|512|1024|2048)$", RegexOptions.CultureInvariant);
    static readonly string[] IMAGES = { ".dds", ".png", ".jpg", ".jpeg" };
    static readonly Dictionary<string, string> images = new(), sounds = new();          // key -> file; a later mod replaces an earlier one's
    static readonly Dictionary<string, (int id, long size)> live = new();                // kind + key -> the object made for it
    static readonly HashSet<string> failed = new();
    static ConfigEntry<int> textureMB, addressSpaceMB;
    static bool full;                                                                     // the limit was logged
    static float nextSize = -1;
    static long addressSpace;

    internal static readonly List<(ModContext mod, Func<string, Texture, Texture> fn)> Textures = new();
    internal static readonly List<(ModContext mod, Func<string, Sprite, Sprite> fn)> Sprites = new();
    internal static readonly List<(ModContext mod, Func<string, AudioClip, AudioClip> fn)> Sounds = new();

    internal static int Add(string folder)
    {
        int n = 0;
        folder = Path.Combine(folder, "assets");
        if (!Directory.Exists(folder))
            return 0;
        foreach (string file in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories))
        {
            string rel = file.Substring(folder.Length + 1), end = Path.GetExtension(file).ToLowerInvariant();
            var list = Array.IndexOf(IMAGES, end) >= 0 ? images : end == ".wav" ? sounds : null;
            if (list == null || rel.StartsWith("do_img", StringComparison.OrdinalIgnoreCase))       // do_img: the web server's
                continue;
            list[Key(rel)] = file;
            n++;
        }
        return n;
    }

    internal static void Apply(Harmony h, ConfigFile c)
    {
        textureMB = c.Bind("Mods", "TextureMB", 1024, "Most memory for the images and sounds of mods (MB); past it the client's own are used.");
        addressSpaceMB = c.Bind("Mods", "AddressSpaceMB", 3000, "Past this much address space (MB; the 32-bit client has about 4096) no more images and "
            + "sounds of mods are loaded.");
        Type t = typeof(ResourcesComponentSystem);
        var texture = AccessTools.Method(t, nameof(ResourcesComponentSystem.LoadTexture));
        var sprite = AccessTools.Method(t, nameof(ResourcesComponentSystem.LoadSprite));
        var sound = AccessTools.Method(t, nameof(ResourcesComponentSystem.LoadAudioClip));
        Plugin.Find(texture, sprite, sound);
        h.Patch(texture, postfix: new HarmonyMethod(typeof(ModAssets), nameof(OnTexture)));
        h.Patch(sprite, postfix: new HarmonyMethod(typeof(ModAssets), nameof(OnSprite)));
        h.Patch(sound, postfix: new HarmonyMethod(typeof(ModAssets), nameof(OnSound)));
    }

    static string Key(string address) => Path.ChangeExtension(address, null).Replace('\\', '/').ToLowerInvariant();

    static bool Find(Dictionary<string, string> list, string address, out string file)
    {
        file = null;
        if (list.Count == 0 || string.IsNullOrEmpty(address))
            return false;
        string key = Key(address);
        return list.TryGetValue(key, out file) || list.TryGetValue(SIZE.Replace(key, ""), out file);
    }

    static void OnTexture(string path, ref Texture __result)
    {
        if (Find(images, path, out string file))
        {
            Texture own = __result;
            var t = Get("t", file, () => ReadTexture(file, own, Key(path).EndsWith("_normal") || SIZE.Replace(Key(path), "").EndsWith("_normal")))?.TryCast<Texture>();
            if (t != null)
                __result = t;
        }
        foreach (var (mod, fn) in Textures)
        {
            Texture own = __result;
            var t = mod.Guard("OnTexture", () => fn(path, own));
            if (t != null)
                __result = t;
        }
    }

    static void OnSprite(string path, ref Sprite __result)
    {
        if (Find(images, path, out string file))
        {
            Sprite own = __result;
            var s = Get("s", file, () => ReadSprite(file, own))?.TryCast<Sprite>();
            if (s != null)
                __result = s;
        }
        foreach (var (mod, fn) in Sprites)
        {
            Sprite own = __result;
            var s = mod.Guard("OnSprite", () => fn(path, own));
            if (s != null)
                __result = s;
        }
    }

    static void OnSound(string path, ref AudioClip __result)
    {
        if (Find(sounds, path, out string file))
        {
            var a = Get("a", file, () => ReadSound(file))?.TryCast<AudioClip>();
            if (a != null)
                __result = a;
        }
        foreach (var (mod, fn) in Sounds)
        {
            AudioClip own = __result;
            var a = mod.Guard("OnSound", () => fn(path, own));
            if (a != null)
                __result = a;
        }
    }

    // The object made from a file earlier if Unity still has it, otherwise a new one; null: the client's own stays
    static Object Get(string kind, string file, Func<(Object made, long size)> make)
    {
        string key = kind + file;
        if (failed.Contains(key))
            return null;
        try
        {
            if (live.TryGetValue(key, out var x))
            {
                var o = Object.FindObjectFromInstanceID(x.id);
                if (o != null)
                    return o;
                live.Remove(key);
            }
            if (!Room())
                return null;
            var (made, size) = make();
            live[key] = (made.GetInstanceID(), size);
            return made;
        }
        catch (Exception e)
        {
            failed.Add(key);                                     // one line per file, not one per ship
            Mods.Log.LogError("mods: " + file + ": " + (e is InvalidDataException ? e.Message : e.ToString()));
            return null;
        }
    }

    static bool Room()
    {
        if (Time.realtimeSinceStartup >= nextSize)
        {
            nextSize = Time.realtimeSinceStartup + 2f;
            using var p = Process.GetCurrentProcess();
            addressSpace = p.VirtualMemorySize64 >> 20;
        }
        long used = Used();
        if (used >> 20 >= textureMB.Value)                         // count only what Unity still has
        {
            foreach (string k in new List<string>(live.Keys))
                if (Object.FindObjectFromInstanceID(live[k].id) == null)
                    live.Remove(k);
            used = Used();
        }
        bool room = used >> 20 < textureMB.Value && addressSpace < addressSpaceMB.Value;
        if (!room && !full)
            Mods.Log.LogWarning($"mods: memory limit reached ({used >> 20} MB of mod files, {addressSpace} MB address space): the client's own images are used");
        full = !room;
        return room;
    }

    static long Used()
    {
        long n = 0;
        foreach (var x in live.Values)
            n += x.size;
        return n;
    }

    static (Object, long) ReadTexture(string file, Texture own, bool normal)
    {
        // color or data (normal, mask): as the texture it replaces; the shader expects the same kind
        bool linear = own != null ? !GraphicsFormatUtility.IsSRGBFormat(own.graphicsFormat) : normal;
        var (t, size) = NewTexture(file, linear);
        if (own != null)
        {
            t.name = own.name;
            t.wrapModeU = own.wrapModeU;
            t.wrapModeV = own.wrapModeV;
            t.anisoLevel = Math.Max(own.anisoLevel, 4);
            t.filterMode = own.filterMode;
        }
        return (t, size);
    }

    internal static (Texture2D, long) NewTexture(string file, bool linear)
    {
        Texture2D t;
        if (Path.GetExtension(file).Equals(".dds", StringComparison.OrdinalIgnoreCase))
        {
            var d = DdsImage.Read(file);
            var format = d.Format switch
            {
                DdsFormat.BC1 => TextureFormat.DXT1,
                DdsFormat.BC3 => TextureFormat.DXT5,
                DdsFormat.BC4 => TextureFormat.BC4,
                DdsFormat.BC5 => TextureFormat.BC5,
                DdsFormat.BC7 => TextureFormat.BC7,
                DdsFormat.BGRA32 => TextureFormat.BGRA32,
                _ => TextureFormat.RGBA32,
            };
            if (Math.Max(d.Width, d.Height) > SystemInfo.maxTextureSize || !SystemInfo.SupportsTextureFormat(format))
                throw new InvalidDataException($"the graphics card does not support {format} at {d.Width}x{d.Height}");
            t = new Texture2D(d.Width, d.Height, format, d.Mips, linear);
            try
            {
                t.LoadRawTextureData(new Il2CppStructArray<byte>(d.Data));
                t.Apply(false, true);                             // to the graphics card; the copy in memory goes
            }
            catch
            {
                Object.Destroy(t);
                throw;
            }
            return (t, d.Data.Length);
        }
        t = new Texture2D(2, 2, TextureFormat.RGBA32, true, linear);
        if (!ImageConversion.LoadImage(t, new Il2CppStructArray<byte>(File.ReadAllBytes(file)), true))
        {
            Object.Destroy(t);
            throw new InvalidDataException("not a PNG or JPG image");
        }
        return (t, 4L * t.width * t.height * 4 / 3);
    }

    static (Object, long) ReadSprite(string file, Sprite own)
    {
        var (t, size) = NewTexture(file, false);
        t.wrapMode = TextureWrapMode.Clamp;
        if (own == null)
            return (Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(0.5f, 0.5f), 100f), size);
        Rect r = own.rect;
        float k = t.width / r.width;                               // more pixels at the same size on the screen
        var pivot = new Vector2(own.pivot.x / r.width, own.pivot.y / r.height);
        var s = Sprite.Create(t, new Rect(0, 0, t.width, t.height), pivot, own.pixelsPerUnit * k, 0, SpriteMeshType.FullRect, own.border * k);
        s.name = t.name = own.name;
        t.filterMode = own.texture != null ? own.texture.filterMode : FilterMode.Bilinear;
        return (s, size);
    }

    static (Object, long) ReadSound(string file)
    {
        var w = WavSound.Read(file);
        var a = AudioClip.Create(Path.GetFileNameWithoutExtension(file), w.Frames, w.Channels, w.Rate, false);
        if (!a.SetData(new Il2CppStructArray<float>(w.Samples), 0))
            throw new InvalidDataException("the sound could not be loaded");
        return (a, 4L * w.Samples.Length);
    }
}
