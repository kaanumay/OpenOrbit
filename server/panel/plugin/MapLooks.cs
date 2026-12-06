// The custom maps' names and backgrounds (user request 2026-11-09). The custom maps (server/data/custom_maps.json) live on client map ids the
// server never used, so the client showed that id's own name ("Genome I", "Hellfire III", "WarGame 1" ...) on the jump, the minimap and the map
// window, and drew that id's background and planets. On PLAY the panel writes <client>/BepInEx/openorbit/custom_maps.json
// {"<map id>": {"name", "level", "background"}} and copies the pictures to BepInEx/openorbit/backgrounds (panel/worlds.write_map_looks).
//   L1 a maps-config text that passes XMLComponentSystem.InitMapXml / InitXmlElements is rewritten (name + backgrounds); in 1.1.117 the
//      maps-config does not come this way (only the server list maps.php, which is never touched), L2 does the work.
//   L2 after MapsConfigPattern.Parse the custom maps' patterns get the name; the resource key stays the old map's, because the map's prefab
//      (map_<key>_2D: the background sprite with MapBackground, planets, asteroids) is looked up by it (live 2026-11-09: with the key
//      changed the space was black).
//   L3 MapViewComponentSystem.GetMapName: the custom map's name.
//   L4 four times a second (MapLooksWatcher; the client's per-frame map update is not reachable by Harmony) on a custom map with a picture:
//      the MapBackground layer's sprite is the picture, at least the old sprite's world size, so the client's parallax and zoom stay as they
//      are. The map's planets and asteroids stay (user request). Checked again and again: the prefab loads asynchronously.
//   L5 the minimap's background image (UIMiniMapNewViewComponent.BackgroundMapImage) is the picture too.
//   L6 a custom map whose client map has no MapBackground layer at all (live 2026-11-27: map 56 "GG Orb" under the Hermes Gate was black
//      space): after two seconds without a layer the picture goes on a backdrop of our own, a sprite under the world camera, far behind
//      everything, fitted to the view on every drawing (Zoom.PreCull, so the zoom is covered too).
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;

namespace OpenOrbit;

static class MapLooks
{
    const int CARRIER = 500;            // Genome I's main background (maps-config: typeID 500, region 2048,1276)
    const string STARS = "<background typeID=\"2001\" pFactor=\"10\" layer=\"0\" hideLensflare=\"false\" scale=\"2.5\"/>";

    class Look
    {
        public string Name, Picture;
        public int Level;
    }

    static readonly Dictionary<int, Look> looks = new();
    static readonly Dictionary<string, Texture2D> textures = new();
    static readonly Dictionary<IntPtr, Sprite> sprites = new();     // the carrier sprite -> our sprite of the same world size
    static readonly HashSet<int> logged = new();
    static string folder;
    internal static BepInEx.Logging.ManualLogSource Log;

    internal static void Apply(Harmony h)
    {
        folder = Path.Combine(Paths.BepInExRootPath, "openorbit");
        Read();
        Type x = typeof(XMLComponentSystem), v = typeof(MapViewComponentSystem);
        MethodBase initMap = AccessTools.Method(x, nameof(XMLComponentSystem.InitMapXml)),
            initElements = AccessTools.Method(x, nameof(XMLComponentSystem.InitXmlElements)),
            parse = AccessTools.Method(typeof(MapsConfigPattern), nameof(MapsConfigPattern.Parse)),
            name = AccessTools.Method(v, nameof(MapViewComponentSystem.GetMapName)),
            init = AccessTools.Method(v, nameof(MapViewComponentSystem.Init)),
            load = AccessTools.Method(v, nameof(MapViewComponentSystem.LoadMap)),
            set = AccessTools.Method(v, nameof(MapViewComponentSystem.SetMap));
        Plugin.Find(initMap, initElements, parse, name, init, load, set);
        h.Patch(initMap, prefix: Y(nameof(MapText)));
        h.Patch(initElements, prefix: Y(nameof(ElementText)));
        h.Patch(parse, postfix: Y(nameof(AfterParse)));
        h.Patch(name, postfix: Y(nameof(MapName)));
        h.Patch(init, prefix: Y(nameof(MapOpened)));
        h.Patch(load, prefix: Y(nameof(MapOpened)));
        h.Patch(set, postfix: Y(nameof(MapSet)));
        // L5 the minimap's picture: the minimap window is remembered from the methods that run when the map changes; Tick puts the picture in
        foreach (var n in new[] { "UpdateMapBackImage", "DisplayMiniMapBackgroundImage", "WriteMapName", "UpdateMap", "ShowWindow", "SetSpaceImage" })
        {
            var m = AccessTools.Method(typeof(UIMiniMapNewSystem), n);
            if (m != null)
                h.Patch(m, postfix: Y(nameof(MinimapSeen)));
        }
        Log.LogInfo($"özel haritalar: {looks.Count} harita");
    }

    static HarmonyMethod Y(string n) => new HarmonyMethod(typeof(MapLooks), n);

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
                if (!int.TryParse(m.Name, out int id))
                    continue;
                var l = new Look();
                if (m.Value.TryGetProperty("name", out var a) && a.ValueKind == JsonValueKind.String)
                    l.Name = a.GetString();
                if (m.Value.TryGetProperty("background", out var b) && b.ValueKind == JsonValueKind.String)
                    l.Picture = b.GetString();
                if (m.Value.TryGetProperty("level", out var c) && c.ValueKind == JsonValueKind.Number)
                    l.Level = c.GetInt32();
                if (!string.IsNullOrEmpty(l.Name))
                    looks[id] = l;
            }
        }
        catch (Exception e)
        {
            Log.LogWarning("özel haritalar okunamadı: " + e.Message);
        }
    }

    // ---- L1: the maps-config text
    static void MapText(ref string __1) => Rewrite(ref __1, "InitMapXml");

    static void ElementText(string __1, ref string __2) => Rewrite(ref __2, "InitXmlElements " + __1);

    static void Rewrite(ref string xml, string where)
    {
        // the same method also reads the server list (/spacemap/xml/maps.php: <map id><gameserverIP>): never touched, a custom map without its
        // address cannot be logged into (live 2026-11-09: "connect to server holding mapID: 420 - IP: ")
        if (looks.Count == 0 || xml == null || xml.IndexOf("<map id=", StringComparison.Ordinal) < 0
            || xml.IndexOf("gameserverIP", StringComparison.Ordinal) >= 0 || xml.IndexOf("<backgrounds", StringComparison.Ordinal) < 0)
            return;
        int changed = 0;
        string s = xml;
        foreach (var kv in looks)
        {
            var m = new Regex("<map id=\"" + kv.Key + "\"([^>]*?)(/>|>(.*?)</map>)", RegexOptions.Singleline).Match(s);
            if (!m.Success)
                continue;
            s = s.Substring(0, m.Index) + Element(kv.Key, kv.Value, m.Groups[1].Value) + s.Substring(m.Index + m.Length);
            changed++;
        }
        if (changed == 0)
            return;
        xml = s;
        Log.LogInfo($"özel haritalar: {where}: {changed} harita yeniden yazıldı");
    }

    static string Element(int id, Look l, string attributes)
    {
        string n = Escape(l.Name);
        string a = SetAttribute(attributes, "name", n);
        foreach (var other in new[] { "groupSystemName", "groupSystemToolTip", "missionName" })
            if (Regex.IsMatch(a, "\\s" + other + "=\""))
                a = SetAttribute(a, other, n);
        a = SetAttribute(a, "groupSystemToolTip", n);
        var b = new StringBuilder();
        b.Append("<map id=\"").Append(id).Append('"').Append(a).Append('>');
        b.Append("<spacemapInfo type=\"normal\"/><starfield>true</starfield><backgrounds>").Append(STARS);
        b.Append("<background typeID=\"").Append(CARRIER).Append("\" pFactor=\"10\" layer=\"1\" isMain=\"true\" region=\"2048,1276\"/>");
        b.Append("</backgrounds>");
        if (l.Level > 0)
            b.Append("<level min=\"0\" habitant=\"").Append(l.Level).Append("\" foreign=\"").Append(l.Level).Append("\"/>");
        b.Append("</map>");
        return b.ToString();
    }

    static string SetAttribute(string attributes, string key, string value)
    {
        var r = new Regex("(\\s" + key + "=\")[^\"]*(\")");
        return r.IsMatch(attributes) ? r.Replace(attributes, "${1}" + value.Replace("$", "$$") + "${2}", 1) : " " + key + "=\"" + value + "\"" + attributes;
    }

    static string Escape(string s) => s.Replace("&", "&amp;").Replace("\"", "&quot;").Replace("<", "&lt;").Replace(">", "&gt;");

    // ---- L2, L3: the name
    static void AfterParse(Il2CppSystem.Collections.Generic.Dictionary<int, MapsConfigPattern> __1)
    {
        if (__1 == null)
            return;
        foreach (var kv in looks)
            if (__1.ContainsKey(kv.Key))
            {
                var p = __1[kv.Key];
                // the map's prefab (map_<key>_2D) is looked up by its resource key, which may come from the name: the key stays the old map's
                // (live 2026-11-09: renamed maps loaded no prefab at all, the space was black)
                string key = p.GetMapResKey(), oldName = p.Name, oldResKey = p.ResKey;
                p.Name = kv.Value.Name;
                if (p.GetMapResKey() != key)
                {
                    p.ResKey = key;
                    if (p.GetMapResKey() != key)
                    {
                        p.ResKey = oldResKey;
                        p.Name = oldName;
                    }
                }
                Log.LogInfo($"özel harita {kv.Key}: ad {oldName} -> {p.Name}, kaynak {key} -> {p.GetMapResKey()} (ResKey {oldResKey} -> {p.ResKey})");
                p.GroupSystemToolTip = kv.Value.Name;
                if (!string.IsNullOrEmpty(p.GroupSystemName))
                    p.GroupSystemName = kv.Value.Name;
            }
    }

    static void MapName(int mapId, ref string __result)
    {
        if (looks.TryGetValue(mapId, out var l))
            __result = l.Name;
    }

    // ---- L4: the background picture. The map being opened is recorded by MapViewComponentSystem.Init / LoadMap (once per map; the per-frame
    // LateUpdate is not reachable by Harmony: the native code calls it directly), the swap runs from the Watcher component (MapLooksWatcher)
    internal static int CurrentMap;
    static MapViewComponent view;

    static void MapOpened(MapViewComponent self, int mapId)
    {
        view = self;
        if (CurrentMap != mapId)
            Log.LogInfo($"özel haritalar: harita açılıyor {mapId}" + (looks.TryGetValue(mapId, out var l) ? " (" + l.Name + ")" : ""));
        CurrentMap = mapId;
    }

    static void MapSet(MapViewComponent self)
    {
        view = self;
        if (self != null && self.MapId != 0)
            CurrentMap = self.MapId;
    }

    static UIMiniMapNew minimap;
    static readonly Dictionary<string, Sprite> minimapSprites = new();

    static void MinimapSeen(UIMiniMapNew self)
    {
        minimap = self;
        try
        {
            Minimap();
        }
        catch (Exception e)
        {
            if (logged.Add(-9000))
                Log.LogWarning("özel harita miniharitası: " + e.Message);
        }
    }

    static void Minimap()
    {
        var img = minimap?.View?.BackgroundMapImage;
        if (img == null || !looks.TryGetValue(minimap.MapID, out var l) || string.IsNullOrEmpty(l.Picture))
            return;
        var tex = Picture(l.Picture);
        if (tex == null || (img.sprite != null && img.sprite.texture == tex))
            return;
        if (!minimapSprites.TryGetValue(l.Picture, out var s) || s == null)
        {
            s = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f), 100f);
            s.hideFlags = HideFlags.DontUnloadUnusedAsset;
            minimapSprites[l.Picture] = s;
        }
        img.sprite = s;
        img.color = Color.white;
    }

    internal static void Tick()
    {
        try
        {
            Minimap();
        }
        catch (Exception e)
        {
            if (logged.Add(-9001))
                Log.LogWarning("özel harita miniharitası: " + e.Message);
        }
        try
        {
            if (view != null && view.MapId != 0 && view.MapId != CurrentMap)      // a jump through a portal does not run Init / LoadMap
            {
                CurrentMap = view.MapId;
                Log.LogInfo($"özel haritalar: harita {CurrentMap}" + (looks.TryGetValue(CurrentMap, out var j) ? " (" + j.Name + ")" : ""));
            }
            if (!looks.TryGetValue(CurrentMap, out var l) || string.IsNullOrEmpty(l.Picture))
            {
                backdropTex = null;
                return;
            }
            var tex = Picture(l.Picture);
            if (tex == null)
            {
                backdropTex = null;
                return;
            }
            var list = new Il2CppSystem.Collections.Generic.List<MapBackground>();
            var own = view?.BackgroundTransforms;
            if (own != null)
                for (int i = 0; i < own.Count; i++)
                    if (own[i] != null)
                        list.Add(own[i]);
            if (list.Count == 0)
                foreach (var o in UnityEngine.Object.FindObjectsOfType<MapBackground>())
                    list.Add(o);
            if (list.Count == 0)
            {
                // L6: the map's prefab loads asynchronously; a map that still has no layer after two seconds gets our backdrop
                if (noLayerMap != CurrentMap)
                {
                    noLayerMap = CurrentMap;
                    noLayerSince = Time.unscaledTime;
                }
                if (Time.unscaledTime - noLayerSince >= 2f)
                {
                    if (backdropTex != tex && logged.Add(-CurrentMap - 5000))
                        Log.LogInfo($"özel harita {CurrentMap}: MapBackground katmanı yok, resim kendi arka planımızda ({l.Picture})");
                    backdropTex = tex;
                }
                return;
            }
            noLayerMap = int.MinValue;
            backdropTex = null;
            if (logged.Add(CurrentMap))
                Describe(CurrentMap, list);
            var main = Main(list);
            if (main == null)
                return;
            foreach (var r in main.GetComponentsInChildren<SpriteRenderer>(true))
            {
                var s = r.sprite;
                if (s == null || s.texture == tex)
                    continue;
                if (!sprites.TryGetValue(s.Pointer, out var ours) || ours == null)
                {
                    // at least the carrier's world size on both sides (world size = rect size / pixelsPerUnit; the map pictures are 2048x2048)
                    float ppu = s.pixelsPerUnit * Math.Min(tex.width / s.rect.width, tex.height / s.rect.height);
                    var pivot = new Vector2(s.pivot.x / s.rect.width, s.pivot.y / s.rect.height);
                    ours = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), pivot, ppu);
                    ours.hideFlags = HideFlags.DontUnloadUnusedAsset;
                    sprites[s.Pointer] = ours;
                }
                r.sprite = ours;
                r.color = Color.white;
            }
            foreach (var r in main.GetComponentsInChildren<MeshRenderer>(true))
            {
                var m = r.material;
                if (m != null && m.mainTexture != tex)
                    m.mainTexture = tex;
            }
        }
        catch (Exception e)
        {
            if (logged.Add(-CurrentMap - 1))
                Log.LogError("özel harita arka planı: " + e);
        }
    }

    // ---- L6: the backdrop of a map without a background layer
    static Texture2D backdropTex;                   // the picture to show on the backdrop (null: none)
    static int noLayerMap = int.MinValue;
    static float noLayerSince;
    static GameObject backdrop;
    static Material backdropMat;
    static bool backdropMatTried;

    // every drawing of the world camera (Zoom.PreCull): the backdrop under the camera, far behind everything, covering the (zoomed) view
    internal static void Backdrop(Camera cam, float zoom)
    {
        if (backdropTex == null || cam == null)
        {
            if (backdrop != null && backdrop.activeSelf)
                backdrop.SetActive(false);
            return;
        }
        if (backdrop == null)
        {
            backdrop = new GameObject("openorbit_backdrop");
            backdrop.AddComponent<SpriteRenderer>();
        }
        var sr = backdrop.GetComponent<SpriteRenderer>();
        if (sr.sprite == null || sr.sprite.texture != backdropTex)
        {
            var s = Sprite.Create(backdropTex, new Rect(0, 0, backdropTex.width, backdropTex.height), new Vector2(0.5f, 0.5f), 100f);
            s.hideFlags = HideFlags.DontUnloadUnusedAsset;
            sr.sprite = s;
            sr.color = Color.white;
            sr.sortingOrder = short.MinValue + 1;        // drawn before everything else on its sorting layer
            var m = BackdropMaterial();
            if (m != null)
                sr.sharedMaterial = m;
        }
        var t = backdrop.transform;
        if (t.parent != cam.transform)
        {
            t.SetParent(cam.transform, false);
            backdrop.layer = BackdropLayer(cam);
        }
        if (!backdrop.activeSelf)
            backdrop.SetActive(true);
        float depth = cam.farClipPlane * 0.95f;
        float halfH = cam.orthographic ? cam.orthographicSize * zoom
            : depth * Mathf.Tan(Mathf.Atan(Mathf.Tan(cam.fieldOfView * 0.5f * Mathf.Deg2Rad) * zoom));
        float halfW = halfH * cam.aspect;
        var size = sr.sprite.bounds.size;
        if (size.x <= 0 || size.y <= 0)
            return;
        float k = Math.Max(2f * halfW / size.x, 2f * halfH / size.y) * 1.02f;
        t.localPosition = new Vector3(0f, 0f, depth);
        t.localRotation = Quaternion.identity;
        t.localScale = new Vector3(k, k, 1f);
    }

    // the layer the world camera draws: the hero ship's, else the first one in the camera's culling mask
    static int BackdropLayer(Camera cam)
    {
        try
        {
            var zone = Game.ZoneScene;
            var hero = zone != null ? UnitHelper.GetMyUnitFromZoneScene(zone) : null;
            var go = hero?.GameObject;
            if (go != null && (cam.cullingMask & (1 << go.layer)) != 0)
                return go.layer;
        }
        catch (Exception)
        {
        }
        for (int i = 0; i < 32; i++)
            if ((cam.cullingMask & (1 << i)) != 0)
                return i;
        return 0;
    }

    // an unlit sprite material (the scene's default sprite material is lit: ReactorVisual's live finding 2026-11-23)
    static Material BackdropMaterial()
    {
        if (backdropMat != null || backdropMatTried)
            return backdropMat;
        backdropMatTried = true;
        foreach (var name in new[] { "Universal Render Pipeline/2D/Sprite-Unlit-Default", "Sprites/Default", "Unlit/Transparent" })
        {
            var sh = Shader.Find(name);
            if (sh == null)
                continue;
            backdropMat = new Material(sh) { name = "openorbit_backdrop" };
            backdropMat.hideFlags = HideFlags.DontUnloadUnusedAsset;
            return backdropMat;
        }
        return null;
    }

    // the carrier's layer: its MapBackground name or the object's name mentions the carrier's id; otherwise the last layer (the XML's order: stars first)
    static Transform Main(Il2CppSystem.Collections.Generic.List<MapBackground> list)
    {
        Transform last = null;
        for (int i = 0; i < list.Count; i++)
        {
            var mb = list[i];
            if (mb == null)
                continue;
            var t = mb.transform;
            last = t;
            if ((mb.backName != null && mb.backName.Contains(CARRIER.ToString())) || t.name.Contains(CARRIER.ToString()))
                return t;
        }
        return last;
    }

    static Texture2D Picture(string file)
    {
        if (textures.TryGetValue(file, out var t) && t != null)
            return t;
        string p = Path.Combine(folder, "backgrounds", file);
        if (!File.Exists(p))
        {
            textures[file] = null;
            return null;
        }
        t = new Texture2D(2, 2, TextureFormat.RGB24, false);
        if (!ImageConversion.LoadImage(t, (Il2CppStructArray<byte>)File.ReadAllBytes(p), true))
        {
            Log.LogWarning("özel harita resmi açılamadı: " + p);
            textures[file] = null;
            return null;
        }
        t.name = "openorbit_" + file;
        t.wrapMode = TextureWrapMode.Clamp;
        t.filterMode = FilterMode.Bilinear;
        t.hideFlags = HideFlags.DontUnloadUnusedAsset;
        textures[file] = t;
        return t;
    }

    static void Describe(int mapId, Il2CppSystem.Collections.Generic.List<MapBackground> list)
    {
        var b = new StringBuilder($"özel harita {mapId}: {list.Count} arka plan katmanı");
        for (int i = 0; i < list.Count; i++)
        {
            var mb = list[i];
            if (mb == null)
                continue;
            var t = mb.transform;
            b.Append($"\n  [{i}] {t.name} backName={mb.backName} pos={t.position} scale={t.lossyScale} children={t.childCount}");
            foreach (var c in t.GetComponentsInChildren<Component>(true))
                b.Append($"\n     comp {c.GetIl2CppType().Name} on {c.name}");
            foreach (var r in t.GetComponentsInChildren<Renderer>(true))
            {
                b.Append($"\n     {r.GetIl2CppType().Name} {r.name} bounds={r.bounds.size} layer={r.sortingLayerName}/{r.sortingOrder}");
                var sr = r.TryCast<SpriteRenderer>();
                if (sr?.sprite != null)
                    b.Append($" sprite={sr.sprite.name} rect={sr.sprite.rect} ppu={sr.sprite.pixelsPerUnit}");
                else if (r.sharedMaterial != null)
                    b.Append($" material={r.sharedMaterial.name} tex={r.sharedMaterial.mainTexture?.name}");
            }
        }
        Log.LogInfo(b.ToString());
    }
}

// Runs MapLooks.Tick four times a second (a component on the plugin's object: Harmony cannot reach the client's per-frame map update)
public class MapLooksWatcher : MonoBehaviour
{
    public MapLooksWatcher(IntPtr p) : base(p) { }

    float next;

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.25f;
        MapLooks.Tick();
    }
}
