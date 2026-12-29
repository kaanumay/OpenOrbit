// Mods in the client: the API for a mod's DLL and its loader (guide: docs/modding/README.md; the server's part: server/mods.py).
// On PLAY the panel writes BepInEx/openorbit/mods.json: {"mods": [{"id", "folder", "dlls", "settings"}]}, the mods that are on in the order they
// apply. "dlls" ([{"file", "sha256"}]) has only files whose code the player approved (panel/mod_store.py); one that changed since is not loaded. A DLL's classes with IClientMod are created once at the start.
// The mod's server part and the DLL talk over the old text protocol: 0|OOM|<mod id>|<text> to the client, OOM|<mod id>|<text> to the server.
// An error in a mod's function goes to BepInEx/LogOutput.log with the mod's name; the client goes on.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using BepInEx;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

/// <summary>A mod's client part: a public class with a constructor without parameters in client/*.dll.</summary>
public interface IClientMod
{
    /// <summary>The client starts; the game's own objects do not exist yet.</summary>
    void Load(ModContext mod);
}

/// <summary>What a mod's DLL gets. With Harmony any method of the client can be patched; the rest covers the usual cases.</summary>
public sealed class ModContext
{
    /// <summary>The version of this API (mod.json "api").</summary>
    public const int Api = 1;

    public string Id { get; }
    public string Folder { get; }
    public ManualLogSource Log { get; }
    public Harmony Harmony { get; }
    /// <summary>The BepInEx plugin, for AddComponent and the like.</summary>
    public Plugin Plugin { get; }
    /// <summary>What other mods may use: Other("id").Exports["name"].</summary>
    public Dictionary<string, object> Exports { get; } = new();

    /// <summary>A text from the mod's server part (Player.send_client).</summary>
    public event Action<string> OnMessage;
    /// <summary>Every frame, on the main thread. A function that fails is not called again.</summary>
    public event Action OnUpdate;
    /// <summary>Every line of the server's text protocol ("0|A|STM|..."). Returning false: the client does not get it.</summary>
    public event Func<string, bool> OnServerLine;

    readonly JsonElement settings;

    internal ModContext(string id, string folder, JsonElement settings, Plugin plugin, ManualLogSource log)
    {
        Id = id;
        Folder = folder;
        this.settings = settings;
        Plugin = plugin;
        Log = log;
        Harmony = new Harmony("openorbit.mod." + id);
    }

    /// <summary>A setting of mod.json with the player's value: bool, double, int or string.</summary>
    public T Setting<T>(string key, T other = default)
    {
        try
        {
            if (settings.ValueKind == JsonValueKind.Object && settings.TryGetProperty(key, out var v))
                return typeof(T) == typeof(int) ? (T)(object)(int)v.GetDouble() : v.Deserialize<T>();
        }
        catch (Exception e)
        {
            Log.LogError($"mod {Id}: setting {key}: {e.Message}");
        }
        return other;
    }

    /// <summary>A text to the mod's server part (Mode.on_client).</summary>
    public void Send(string text)
    {
        var parts = new Il2CppSystem.Collections.Generic.List<string>();
        parts.Add("OOM");
        parts.Add(Id);
        parts.Add(text);
        NetConnectionHelper.SendLegacyModule(parts);
    }

    /// <summary>fn(address, texture) for every 3D texture the client loads; another texture, or null for no change. The mod keeps its textures
    /// alive itself (hideFlags = HideFlags.HideAndDontSave).</summary>
    public void OnTexture(Func<string, Texture, Texture> fn) => ModAssets.Textures.Add((this, fn));

    /// <summary>The same for sprites.</summary>
    public void OnSprite(Func<string, Sprite, Sprite> fn) => ModAssets.Sprites.Add((this, fn));

    /// <summary>The same for sounds.</summary>
    public void OnSound(Func<string, AudioClip, AudioClip> fn) => ModAssets.Sounds.Add((this, fn));

    /// <summary>A texture from a DDS, PNG or JPG file in the mod's folder. linear: not a color (normal map, mask).</summary>
    public Texture2D LoadTexture(string file, bool linear = false)
    {
        var t = ModAssets.NewTexture(Path.Combine(Folder, file), linear).Item1;
        t.hideFlags = HideFlags.HideAndDontSave;
        return t;
    }

    /// <summary>Another mod that is on, or null.</summary>
    public ModContext Other(string id) => Mods.Find(id);

    internal T Guard<T>(string what, Func<T> fn, T other = default)
    {
        try
        {
            return fn();
        }
        catch (Exception e)
        {
            Log.LogError($"mod {Id}: error in {what}: {e}");
            return other;
        }
    }

    internal void Message(string text)
    {
        if (OnMessage != null)
            foreach (Action<string> fn in OnMessage.GetInvocationList())
                Guard("OnMessage", () => { fn(text); return true; });
    }

    internal bool Line(string line)
    {
        bool keep = true;
        if (OnServerLine != null)
            foreach (Func<string, bool> fn in OnServerLine.GetInvocationList())
                keep &= Guard("OnServerLine", () => fn(line), true);
        return keep;
    }

    internal void Frame()
    {
        if (OnUpdate != null)
            foreach (Action fn in OnUpdate.GetInvocationList())
                if (!Guard("OnUpdate", () => { fn(); return true; }))
                    OnUpdate -= fn;                                    // otherwise the same error every frame
    }
}

static class Mods
{
    internal static ManualLogSource Log;
    static readonly List<ModContext> all = new();

    internal static ModContext Find(string id) => all.Find(m => m.Id == id);

    /// <returns>Whether a mod is on: without one nothing in the client is patched.</returns>
    internal static bool Read(Plugin plugin)
    {
        string list = Path.Combine(Paths.BepInExRootPath, "openorbit", "mods.json");
        if (!File.Exists(list))
            return false;
        using var doc = JsonDocument.Parse(File.ReadAllText(list));
        var dlls = new List<(ModContext mod, string file)>();
        foreach (var x in doc.RootElement.GetProperty("mods").EnumerateArray())
        {
            string id = x.GetProperty("id").GetString(), folder = x.GetProperty("folder").GetString();
            try
            {
                var m = new ModContext(id, folder, x.GetProperty("settings").Clone(), plugin, Log);
                int n = ModAssets.Add(folder);
                all.Add(m);
                var own = new List<(ModContext, string)>();
                foreach (var f in x.GetProperty("dlls").EnumerateArray())
                {
                    string file = Path.Combine(folder, f.GetProperty("file").GetString().Replace('/', Path.DirectorySeparatorChar));
                    if (!Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(file))).Equals(f.GetProperty("sha256").GetString(), StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException(f.GetProperty("file").GetString() + " changed after it was approved: start the game from the panel");
                    own.Add((m, file));
                }
                dlls.AddRange(own);                                    // all of a mod's DLLs or none
                Log.LogInfo($"mod {id}: {n} images and sounds");
            }
            catch (Exception e)
            {
                Log.LogError($"mod {id} could not be read: {e}");
            }
        }
        if (dlls.Count > 0)                                            // a mod is compiled against this file under its own name
            AppDomain.CurrentDomain.AssemblyResolve += (_, a) => new AssemblyName(a.Name).Name == typeof(Mods).Assembly.GetName().Name ? typeof(Mods).Assembly : null;
        foreach (var (m, file) in dlls)
            m.Guard(Path.GetFileName(file), () =>
            {
                foreach (Type t in Assembly.LoadFrom(file).GetTypes())
                    if (typeof(IClientMod).IsAssignableFrom(t) && !t.IsAbstract)
                    {
                        ((IClientMod)Activator.CreateInstance(t)).Load(m);
                        Log.LogInfo($"mod {m.Id}: {t.FullName} loaded");
                    }
                return true;
            });
        return all.Count > 0;
    }

    internal static void Apply(Harmony h)
    {
        var target = AccessTools.Method(typeof(NetConnectionHelper), nameof(NetConnectionHelper.OnData));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(Mods), nameof(OnLine)));
    }

    static bool OnLine(string cmd)
    {
        if (cmd == null)
            return true;
        if (cmd.StartsWith("0|OOM|", StringComparison.Ordinal))
        {
            string[] p = cmd.Split('|', 4);
            if (p.Length == 4)
                Find(p[2])?.Message(p[3]);
            return false;
        }
        bool keep = true;
        foreach (var m in all)
            keep &= m.Line(cmd);
        return keep;
    }

    internal static void Frame()
    {
        foreach (var m in all)
            m.Frame();
    }
}

public class ModLoop : MonoBehaviour
{
    public ModLoop(IntPtr p) : base(p) { }

    void Update() => Mods.Frame();
}
