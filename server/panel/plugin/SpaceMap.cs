// The custom maps on the galaxy map window (UISpaceMap, "Star system"; user request 2026-11-09). The window's map hexes are a fixed prefab:
// buttons named by map id under View.ConnectionDiagramTransform (60x54, large maps 96x84; coordinates about x -338..338, y -201..201, y up), and
// the lines between them are one baked picture (mapLines). Each custom map with a 'galaxy' position (custom_maps.json -> the panel's
// BepInEx/openorbit/custom_maps.json) gets a smaller hexagon (40x36, its picture hex_<file>.png made by tools/map_backgrounds) with its name, and a
// line to each map of its entries ('links'). Only a picture: no button (the custom maps are not jump CPU targets: combat_items.jcpu_list).
// Everything sits in one object (openorbit_custom) under the diagram, first among its children: below the client's hexes.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

static class SpaceMap
{
    const string ROOT = "openorbit_custom";
    static readonly Vector2 HEX = new(40f, 36f);
    static readonly Color LINE = new(0.30f, 0.82f, 1f, 0.9f);
    const float LINE_WIDTH = 1.5f;

    class Node
    {
        public int Id;
        public string Name, Hex;
        public Vector2 Pos;
        public List<int> Links = new();
    }

    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly List<Node> nodes = new();
    static string folder;

    internal static void Apply(Harmony h)
    {
        folder = Path.Combine(Paths.BepInExRootPath, "openorbit");
        Read();
        MethodBase create = AccessTools.Method(typeof(UISpaceMapSystem), nameof(UISpaceMapSystem.CreatSpaceMapInfo), new[] { typeof(UISpaceMap) }),
            show = AccessTools.Method(typeof(UISpaceMapSystem), nameof(UISpaceMapSystem.ShowWindow));
        Plugin.Find(create, show);
        h.Patch(create, postfix: new HarmonyMethod(typeof(SpaceMap), nameof(After)));
        h.Patch(show, postfix: new HarmonyMethod(typeof(SpaceMap), nameof(After)));
    }

    static void Read()
    {
        string p = Path.Combine(folder, "custom_maps.json");
        if (!File.Exists(p))
            return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(p));
            foreach (var m in doc.RootElement.EnumerateObject())
            {
                if (!int.TryParse(m.Name, out int id) || !m.Value.TryGetProperty("galaxy", out var g) || g.GetArrayLength() != 2)
                    continue;
                var n = new Node { Id = id, Pos = new Vector2(g[0].GetSingle(), g[1].GetSingle()) };
                n.Name = m.Value.TryGetProperty("name", out var a) ? a.GetString() : id.ToString();
                if (m.Value.TryGetProperty("hex", out var x) && x.ValueKind == JsonValueKind.String)
                    n.Hex = x.GetString();
                if (m.Value.TryGetProperty("links", out var l) && l.ValueKind == JsonValueKind.Array)
                    foreach (var t in l.EnumerateArray())
                        n.Links.Add(t.GetInt32());
                nodes.Add(n);
            }
        }
        catch (Exception e)
        {
            Log.LogWarning("yıldız haritası: custom_maps.json okunamadı: " + e.Message);
        }
    }

    static void After(UISpaceMap self)
    {
        try
        {
            var diagram = self?.View?.ConnectionDiagramTransform;
            if (diagram == null || nodes.Count == 0 || diagram.Find(ROOT) != null)
                return;
            Draw(diagram);
        }
        catch (Exception e)
        {
            Log.LogError("yıldız haritası: " + e);
        }
    }

    static void Draw(Transform diagram)
    {
        var root = Rect(ROOT, diagram);
        root.SetAsFirstSibling();
        var lines = Rect("lines", root);
        var hexes = Rect("hexes", root);
        var pos = new Dictionary<int, Vector2>();
        foreach (var n in nodes)
            pos[n.Id] = n.Pos;
        GameObject textTemplate = null;
        for (int i = 0; i < diagram.childCount && textTemplate == null; i++)
        {
            var c = diagram.GetChild(i);
            if (int.TryParse(c.name, out int id))
            {
                pos.TryAdd(id, c.TryCast<RectTransform>()?.anchoredPosition ?? Vector2.zero);
                textTemplate = c.Find("Text")?.gameObject;
            }
        }
        for (int i = 0; i < diagram.childCount; i++)            // every client hex position (the loop above stops at the first text)
        {
            var c = diagram.GetChild(i);
            if (int.TryParse(c.name, out int id) && c.TryCast<RectTransform>() is RectTransform rt)
                pos.TryAdd(id, rt.anchoredPosition);
        }
        int drawn = 0;
        foreach (var n in nodes)
        {
            foreach (var l in n.Links)
                if (pos.TryGetValue(l, out var from))
                    Line(lines, from, n.Pos);
            Hexagon(hexes, n, textTemplate);
            drawn++;
        }
        Log.LogInfo($"yıldız haritası: {drawn} özel harita çizildi");
    }

    static RectTransform Rect(string name, Transform parent)
    {
        var go = new GameObject(name);
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(parent, false);
        rt.anchorMin = rt.anchorMax = rt.pivot = new Vector2(0.5f, 0.5f);
        rt.anchoredPosition = Vector2.zero;
        rt.sizeDelta = Vector2.zero;
        return rt;
    }

    static void Line(RectTransform parent, Vector2 a, Vector2 b)
    {
        var rt = Rect("line", parent);
        var d = b - a;
        rt.anchoredPosition = (a + b) / 2f;
        rt.sizeDelta = new Vector2(d.magnitude, LINE_WIDTH);
        rt.localEulerAngles = new Vector3(0, 0, Mathf.Atan2(d.y, d.x) * Mathf.Rad2Deg);
        var img = rt.gameObject.AddComponent<Image>();
        img.color = LINE;
        img.raycastTarget = false;
    }

    static void Hexagon(RectTransform parent, Node n, GameObject textTemplate)
    {
        var rt = Rect("map_" + n.Id, parent);
        rt.anchoredPosition = n.Pos;
        rt.sizeDelta = HEX;
        var img = rt.gameObject.AddComponent<Image>();
        img.raycastTarget = false;
        img.preserveAspect = true;
        var s = Sprite(n.Hex);
        if (s != null)
            img.sprite = s;
        else
            img.color = new Color(0.1f, 0.25f, 0.35f, 0.9f);
        if (textTemplate == null)
            return;
        var t = UnityEngine.Object.Instantiate(textTemplate, rt, false);
        t.name = "Text";
        var trt = t.GetComponent<RectTransform>();
        trt.anchorMin = Vector2.zero;
        trt.anchorMax = Vector2.one;
        trt.pivot = new Vector2(0.5f, 0.5f);
        trt.offsetMin = new Vector2(2, 1);
        trt.offsetMax = new Vector2(-2, -1);
        var tmp = t.GetComponent<TextMeshProUGUI>();
        if (tmp == null)
            return;
        tmp.text = Label(n.Name);
        tmp.alignment = TextAlignmentOptions.Center;
        tmp.enableWordWrapping = true;
        tmp.enableAutoSizing = true;
        tmp.fontSizeMin = 4.5f;
        tmp.fontSizeMax = 7.5f;
        tmp.raycastTarget = false;
    }

    // "Frost World EIC" -> "Frost World\nEIC": the company or the A/B on its own line
    static string Label(string name)
    {
        int i = name.LastIndexOf(' ');
        return i > 0 && name.Length > 9 ? name.Substring(0, i) + "\n" + name.Substring(i + 1) : name;
    }

    // one sprite per picture for the whole session: the star map window is built again on every opening, and a new 2048x1276 RGBA texture
    // per custom map each time (never unloaded: DontUnloadUnusedAsset) used ~190 MB per opening until the 32-bit client crashed with an
    // access violation in UnityPlayer.dll (user report 2026-11-15, after ~3 hours)
    static readonly Dictionary<string, Sprite> sprites = new();

    static Sprite Sprite(string file)
    {
        if (string.IsNullOrEmpty(file))
            return null;
        if (sprites.TryGetValue(file, out var cached) && cached != null)
            return cached;
        string p = Path.Combine(folder, "backgrounds", file);
        if (!File.Exists(p))
            return null;
        var t = new Texture2D(2, 2, TextureFormat.RGB24, false);
        if (!ImageConversion.LoadImage(t, (Il2CppStructArray<byte>)File.ReadAllBytes(p), true))
        {
            UnityEngine.Object.Destroy(t);
            return null;
        }
        t.filterMode = FilterMode.Bilinear;
        t.wrapMode = TextureWrapMode.Clamp;
        t.hideFlags = HideFlags.DontUnloadUnusedAsset;
        var s = UnityEngine.Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(0.5f, 0.5f), 100f);
        s.hideFlags = HideFlags.DontUnloadUnusedAsset;
        sprites[file] = s;
        return s;
    }
}
