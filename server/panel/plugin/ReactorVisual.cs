// Dark Dominion's reactors on the map (user request 2026-11-23: "add the reactors from DD with all the mechanics"; server: reactor_world.py).
// The server shows a reactor as an alien with the carrier model of data/reactors.json (npc.model) and the name "XENO-R01 (pilot)",
// "SEP-R01 (...)" or "OSM-R01 (...)" (ShipCreateCommand.userName = UnitInfo.Username). This draws Dark Dominion's own reactor in its place:
// the map atlas of its HTML5 client (assets/reactor/<type>Reactor.png + .json: 32 directions of 300 x 240; a standing reactor has heading 0,
// which Dark Dominion's index.js frameFor turns into frame 1) at its own pixel size (Dark Dominion draws every ship at its picture's size),
// facing the world camera; the carrier's model is hidden (only the model: the name, the bars and the selection stay the client's). The
// pictures are in BepInEx/openorbit/reactors (the panel copies server/data/reactors there on PLAY). When the reactor goes, the model's
// renderers come back (the client's pool gives the model to the next ship of that type). Optional BepInEx/openorbit/reactors/look.json
// {"scale": 1.0} makes the picture bigger or smaller.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

public class ReactorVisual : MonoBehaviour
{
    public ReactorVisual(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string CHILD = "openorbit_reactor";

    class Entry
    {
        public GameObject go;
        public readonly List<Renderer> hidden = new();
        public string type;
        public float height = 240f;
        public Unit unit;
        public Transform bars;                  // the HP / shield bars' common parent, kept just above the picture (2026-11-28)
        public UnityEngine.UI.Image hpBar, shieldBar;
        public int barsLooked;
    }

    static readonly Dictionary<IntPtr, Entry> live = new();
    // a carrier renderer -> how many live reactors keep it hidden (live 2026-11-23: a moved reactor's new alien got the same pooled model at
    // once, and the old one's removal switched that model back on over Dark Dominion's picture)
    static readonly Dictionary<IntPtr, int> claimed = new();
    static readonly Dictionary<string, Sprite> sprites = new();
    static Material unlit;
    static bool unlitTried;
    static readonly HashSet<string> missing = new();
    static float scale = -1f;
    float next;
    bool warned;

    internal static string TypeOf(string name)
    {
        if (string.IsNullOrEmpty(name))
            return null;
        if (name.StartsWith("XENO-R01", StringComparison.Ordinal)) return "xeno";
        if (name.StartsWith("SEP-R01", StringComparison.Ordinal)) return "sep";
        if (name.StartsWith("OSM-R01", StringComparison.Ordinal)) return "osm";
        return null;
    }

    internal static string Folder() => Path.Combine(Paths.BepInExRootPath, "openorbit", "reactors");

    static float Scale()
    {
        if (scale > 0)
            return scale;
        scale = 1f;
        try
        {
            string p = Path.Combine(Folder(), "look.json");
            if (File.Exists(p))
            {
                using var d = JsonDocument.Parse(File.ReadAllText(p));
                if (d.RootElement.TryGetProperty("scale", out var v) && v.ValueKind == JsonValueKind.Number && v.GetDouble() > 0.05)
                    scale = (float)v.GetDouble();
            }
        }
        catch (Exception) { }
        return scale;
    }

    // frame 1 of the type's atlas (also the window's picture); null without the files
    internal static Sprite SpriteOf(string type)
    {
        if (type == null)
            return null;
        if (sprites.TryGetValue(type, out var s) && s != null)
            return s;
        string png = Path.Combine(Folder(), type + "Reactor.png"), json = Path.Combine(Folder(), type + "Reactor.json");
        if (!File.Exists(png))
        {
            if (missing.Add(type))
                Log?.LogWarning("reactors: no picture " + png + " (the panel copies server/data/reactors on PLAY)");
            return null;
        }
        float x = 0, y = 0, w = 300, h = 240;
        try
        {
            if (File.Exists(json))
            {
                using var d = JsonDocument.Parse(File.ReadAllText(json));
                if (d.RootElement.TryGetProperty("frames", out var fr) && fr.TryGetProperty("1", out var f1))
                {
                    x = f1.GetProperty("x").GetSingle();
                    y = f1.GetProperty("y").GetSingle();
                    w = f1.GetProperty("w").GetSingle();
                    h = f1.GetProperty("h").GetSingle();
                }
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("reactors: atlas " + json + ": " + e.Message);
        }
        var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
        ImageConversion.LoadImage(tex, File.ReadAllBytes(png));
        tex.filterMode = FilterMode.Bilinear;
        tex.wrapMode = TextureWrapMode.Clamp;
        tex.hideFlags = HideFlags.DontUnloadUnusedAsset;            // the client's unloading of unused assets must not take it
        s = Sprite.Create(tex, new Rect(x, tex.height - y - h, w, h), new Vector2(0.5f, 0.5f), 100f);
        s.name = "openorbit_" + type + "_reactor";
        s.hideFlags = HideFlags.DontUnloadUnusedAsset;
        sprites[type] = s;
        return s;
    }

    // a small picture from the reactors folder (research and generator icons of the window)
    internal static Sprite Icon(string file)
    {
        if (string.IsNullOrEmpty(file))
            return null;
        if (sprites.TryGetValue(file, out var s) && s != null)
            return s;
        string p = Path.Combine(Folder(), file);
        if (!File.Exists(p))
        {
            missing.Add(file);
            return null;
        }
        var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
        ImageConversion.LoadImage(tex, File.ReadAllBytes(p));
        tex.filterMode = FilterMode.Bilinear;
        tex.hideFlags = HideFlags.DontUnloadUnusedAsset;
        s = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f), 100f);
        s.hideFlags = HideFlags.DontUnloadUnusedAsset;
        sprites[file] = s;
        return s;
    }

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.3f;
        try
        {
            Scan();
        }
        catch (Exception e)
        {
            if (!warned)
                Log?.LogWarning("reactors on the map: " + e);
            warned = true;
        }
    }

    void LateUpdate()
    {
        if (live.Count == 0)
            return;
        try
        {
            var cam = Camera.main;
            foreach (var e in live.Values)
                if (e.go != null)
                    Place(e, cam);
        }
        catch (Exception) { }
    }

    static void Scan()
    {
        var zone = Game.ZoneScene;
        var uc = zone != null ? UnitHelper.GetUnitComponentFromZoneScene(zone) : null;
        var npcs = uc != null ? UnitComponentSystem.GetNPCDict(uc) : null;
        var seen = new HashSet<IntPtr>();
        if (npcs != null)
            foreach (var kv in npcs)
            {
                var u = kv.Value;
                if (u == null || u.GameObject == null)
                    continue;
                var sc = u.GetComponent<ShipComponent>();
                string name = sc != null && sc.Info != null && sc.Info.Username != null ? sc.Info.Username.Value : null;
                string t = TypeOf(name);
                if (t == null)
                    continue;
                seen.Add(u.Pointer);
                if (live.TryGetValue(u.Pointer, out var e) && e.go != null)
                    continue;
                Attach(u, sc, t, name);
            }
        if (live.Count == seen.Count)
            return;
        var gone = new List<IntPtr>();
        foreach (var k in live.Keys)
            if (!seen.Contains(k))
                gone.Add(k);
        foreach (var k in gone)
            Detach(k);
    }

    static void Attach(Unit u, ShipComponent sc, string type, string name)
    {
        var sprite = SpriteOf(type);
        if (sprite == null)
            return;
        var root = sc.GameObject ?? u.GameObject;
        var e = new Entry { type = type, height = sprite.rect.height, unit = u };
        var model = sc.ShipGo;
        if (model != null)
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
                if (r != null && (r.enabled || claimed.ContainsKey(r.Pointer)) && !r.gameObject.name.StartsWith(CHILD, StringComparison.Ordinal))
                    Hide(e, r);
        var ds = sc.DirectionalSprite;
        if (ds != null && (ds.enabled || claimed.ContainsKey(ds.Pointer)))
            Hide(e, ds);
        var old = root.transform.Find(CHILD);
        if (old != null)
            Destroy(old.gameObject);
        var go = new GameObject(CHILD);
        go.transform.SetParent(root.transform, false);
        go.layer = (model != null ? model : root).layer;
        var sr = go.AddComponent<SpriteRenderer>();
        sr.sprite = sprite;
        var m = Unlit();
        if (m != null)
            sr.sharedMaterial = m;
        if (e.hidden.Count > 0)
        {
            sr.sortingLayerID = e.hidden[0].sortingLayerID;
            sr.sortingOrder = e.hidden[0].sortingOrder;
        }
        e.go = go;
        live[u.Pointer] = e;
        Place(e, Camera.main);
        Log?.LogInfo($"reactors: {name} drawn as Dark Dominion's {type} reactor ({e.hidden.Count} carrier renderers hidden)");
    }

    static void Hide(Entry e, Renderer r)
    {
        r.enabled = false;
        e.hidden.Add(r);
        claimed[r.Pointer] = (claimed.TryGetValue(r.Pointer, out var n) ? n : 0) + 1;
    }

    // the picture's material: an unlit sprite shader (live 2026-11-23: the scene's default, lit sprite material tinted the blue XENO-R01
    // purple; the window's UI picture showed the atlas' own colors), else the UI's default material, else the renderer's own
    static Material Unlit()
    {
        if (unlit != null || unlitTried)
            return unlit;
        unlitTried = true;
        foreach (var name in new[] { "Universal Render Pipeline/2D/Sprite-Unlit-Default", "Sprites/Default", "Unlit/Transparent" })
        {
            var sh = Shader.Find(name);
            if (sh == null)
                continue;
            unlit = new Material(sh) { name = "openorbit_reactor_unlit" };
            unlit.hideFlags = HideFlags.DontUnloadUnusedAsset;
            Log?.LogInfo("reactors: map picture shader " + name);
            return unlit;
        }
        try
        {
            var ui = Canvas.GetDefaultCanvasMaterial();
            if (ui != null)
            {
                unlit = new Material(ui) { name = "openorbit_reactor_unlit" };
                unlit.hideFlags = HideFlags.DontUnloadUnusedAsset;
                Log?.LogInfo("reactors: map picture shader " + (ui.shader != null ? ui.shader.name : "UI default"));
            }
        }
        catch (Exception) { }
        if (unlit == null)
            Log?.LogWarning("reactors: no unlit sprite shader: the scene's own sprite material stays");
        return unlit;
    }

    static void Detach(IntPtr key)
    {
        if (!live.TryGetValue(key, out var e))
            return;
        live.Remove(key);
        foreach (var r in e.hidden)
            try
            {
                if (r == null)
                    continue;
                var p = r.Pointer;
                if (claimed.TryGetValue(p, out var n) && n > 1)
                {
                    claimed[p] = n - 1;                        // another live reactor uses this model now: it stays hidden
                    continue;
                }
                claimed.Remove(p);
                r.enabled = true;
            }
            catch (Exception) { }
        if (e.go != null)
            Destroy(e.go);
    }

    // facing the camera, the picture's own pixel size at the client's camera size (the zoom's matrix scales it with the world)
    static void Place(Entry e, Camera cam)
    {
        var t = e.go.transform;
        if (cam == null)
            return;
        t.rotation = cam.transform.rotation;
        float perPixel;
        if (cam.orthographic)
            perPixel = 2f * cam.orthographicSize / Math.Max(1, Screen.height);
        else
        {
            float dist = Math.Max(0.01f, Vector3.Dot(t.position - cam.transform.position, cam.transform.forward));
            perPixel = 2f * dist * Mathf.Tan(cam.fieldOfView * 0.5f * Mathf.Deg2Rad) / Math.Max(1, Screen.height);
        }
        float wanted = e.height * perPixel * Scale();                  // world height of the picture
        float local = e.height / 100f;                                 // the sprite's own height (100 pixels per unit)
        var parent = t.parent;
        float ps = parent != null ? Math.Max(1e-6f, Math.Abs(parent.lossyScale.y)) : 1f;
        float k = wanted / local / ps;
        if (Math.Abs(t.localScale.x - k) > k * 0.002f)
            t.localScale = new Vector3(k, k, k);
        try
        {
            Bars(e, cam, t.position + cam.transform.up * (wanted * 0.5f));
        }
        catch (Exception) { }
    }

    // the reactor's HP / shield bars (user 2026-11-28: "проверь есть ли полоски хп и щита у реакторов"): they are the client's own
    // (UnitDataComponent HealthDisplay / ShieldDisplay, shown when it is selected) but placed for the small carrier model, so they sat over the
    // middle of Dark Dominion's picture; their common parent is moved so that their lowest corner is just above the picture's top, every frame
    // (after the client's own placing). Never the unit itself or anything holding the picture. The bars are on a UI canvas with a camera of its
    // own, so the move goes through screen pixels (live 2026-11-28: moved in the map camera's world units they went off the screen).
    static readonly Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppStructArray<Vector3> corners = new(4);
    const float BAR_MARGIN = 4f;            // screen pixels between the picture's top and the bars

    static void Bars(Entry e, Camera cam, Vector3 top)
    {
        if (e.bars == null)
        {
            if (e.barsLooked > 40 || Time.frameCount % 10 != 0)
                return;
            e.barsLooked++;
            var d = e.unit?.GetComponent<UnitDataComponent>();
            var a = d?.HealthDisplay;
            var b = d?.ShieldDisplay;
            if (a == null || b == null)
                return;
            var up = new HashSet<IntPtr>();
            for (var p = a.transform; p != null; p = p.parent)
                up.Add(p.Pointer);
            Transform lca = b.transform;
            while (lca != null && !up.Contains(lca.Pointer))
                lca = lca.parent;
            var unitRoot = e.unit.GameObject != null ? e.unit.GameObject.transform : null;
            if (lca == null || lca == unitRoot || (unitRoot != null && unitRoot.IsChildOf(lca)) || e.go.transform.IsChildOf(lca))
            {
                e.barsLooked = 99;
                Log?.LogInfo($"reactors: bars of {e.type} not moved (their common parent '{(lca != null ? lca.name : "-")}' holds the reactor)");
                return;
            }
            e.bars = lca;
            e.hpBar = a;
            e.shieldBar = b;
            Log?.LogInfo($"reactors: {e.type} reactor's HP / shield bars ('{lca.name}' under '{(lca.parent != null ? lca.parent.name : "-")}') kept above the picture");
        }
        var canvas = e.bars.GetComponentInParent<Canvas>();
        var root = canvas != null ? canvas.rootCanvas : null;
        var uiCam = root != null && root.renderMode != RenderMode.ScreenSpaceOverlay ? root.worldCamera : null;
        float lowest = float.MaxValue;
        foreach (var img in new[] { e.hpBar, e.shieldBar })
        {
            if (img == null)
                continue;
            img.rectTransform.GetWorldCorners(corners);
            for (int i = 0; i < 4; i++)
                lowest = Math.Min(lowest, RectTransformUtility.WorldToScreenPoint(uiCam, corners[i]).y);
        }
        if (lowest == float.MaxValue)
            return;
        float want = cam.WorldToScreenPoint(top).y + BAR_MARGIN;
        float dy = want - lowest;                                    // screen pixels
        if (Math.Abs(dy) < 0.5f || Math.Abs(dy) > Screen.height)
            return;
        var parentRect = e.bars.parent != null ? e.bars.parent.GetComponent<RectTransform>() : null;
        if (parentRect == null)
            return;
        var at = RectTransformUtility.WorldToScreenPoint(uiCam, e.bars.position);
        if (RectTransformUtility.ScreenPointToWorldPointInRectangle(parentRect, new Vector2(at.x, at.y + dy), uiCam, out var moved))
            e.bars.position = new Vector3(e.bars.position.x, moved.y, e.bars.position.z);
    }
}
