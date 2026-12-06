// Zoom in and out in space with + and - and the mouse wheel (user request 2026-11-12), keypad 0 = normal, factor 0.5 - 3.
// How (after several tries, 2026-11-13):
//   - the client sets the world camera's field of view / orthographic size ('Main Camera') itself every frame and places the name labels
//     over the ships from the camera; changing fov/size directly made the labels drift away from the ships and in 2D the size ran away
//     (the client eases from the current value); the client has no zoom component of its own on these maps (only CameraComponent2D);
//   - so the zoom goes into the camera's PROJECTION MATRIX: the client never touches it, its fov/size stays the client's, and everything
//     that uses the camera (drawing, culling, WorldToScreenPoint for the labels, mouse clicks) uses the zoomed matrix the same way;
//   - the map's background (MapBackground objects, the star field) is one picture sized for the normal view: zoomed out it no longer
//     covered the screen. Just before the world camera draws, the background is stretched by the factor around the camera's axis (so it
//     looks exactly as without zoom and fills the screen) and right after drawing it is put back, so the client's own logic (parallax,
//     moving the ship) always sees it untouched. (A separate background camera lost the background as soon as the ship moved.)
// Objects appear within the server's view distance: far out the edges can be empty (panel setting "View range").
// Covering background (user requests 2026-11-27 "растяни фон что бы небыло видно черного фона на всех картах" and 2026-11-28 "Фоны всех
//   карт что бы небыло черных краев проверь"): the client moves the background with parallax (MapViewComponentSystem.UpdateBackGround:
//   screen position - camera / pFactor), so near a map's edge the picture ended and the black space behind showed (the main picture is
//   drawn additively, Mobile/Particles/Additive: where it ends there is only the camera's black). In the same stretch before drawing, the
//   main background layer (the largest MapBackground; not the star field) is enlarged about its own centre if it is smaller than the view
//   and held at the edge of the view it would leave (Stretch below). The first version (27.11) enlarged it about the camera's axis, which
//   cannot help once the picture's edge has passed the screen's centre: near the corners up to half the screen stayed black (live 28.11).
using System;
using System.Collections.Generic;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

static class Zoom
{
    internal static BepInEx.Logging.ManualLogSource Log;
    internal static float factor = 1f;                  // > 1: farther (zoomed out), < 1: closer
    internal const float STEP = 1.15f, MIN = 0.5f, MAX = 3.0f;
    static Camera cam;
    static bool custom;                                 // our matrix is on the camera

    internal static void Apply(Harmony h)
    {
        Camera.onPreCull = Il2CppSystem.Delegate.Combine(Camera.onPreCull, (Camera.CameraCallback)new Action<Camera>(PreCull)).Cast<Camera.CameraCallback>();
        Camera.onPostRender = Il2CppSystem.Delegate.Combine(Camera.onPostRender, (Camera.CameraCallback)new Action<Camera>(PostRender)).Cast<Camera.CameraCallback>();
        // the client places the background and the planets (parallax) only when the camera moves, from the camera: with our zoomed matrix
        // the background landed far away and vanished as soon as the ship moved (live 2026-11-13; standing still it stayed). During these
        // updates the camera has its normal matrix; ours is back right after.
        foreach (var name in new[] { nameof(DarkOrbit.MapViewComponentSystem.UpdateBackGround), nameof(DarkOrbit.MapViewComponentSystem.UpdatePlanet),
                                     nameof(DarkOrbit.MapViewComponentSystem.UpdatePlanet3D), nameof(DarkOrbit.MapViewComponentSystem.Refresh2DMapPosition) })
        {
            try
            {
                var m = AccessTools.Method(typeof(DarkOrbit.MapViewComponentSystem), name, new[] { typeof(DarkOrbit.MapViewComponent) });
                if (m == null)
                    continue;
                h.Patch(m, prefix: new HarmonyMethod(typeof(Zoom), nameof(Normal)), postfix: new HarmonyMethod(typeof(Zoom), nameof(Zoomed)));
            }
            catch (Exception e)
            {
                Log?.LogWarning("zoom: " + name + " not patched: " + e.Message);
            }
        }
    }

    static bool suspended;
    static int normalCalls;

    static void Normal()
    {
        try
        {
            if (custom && cam != null)
            {
                cam.ResetProjectionMatrix();
                custom = false;
                suspended = true;
                if (normalCalls++ == 0)
                    Log?.LogInfo("zoom: the client's background update runs with the normal camera");
            }
        }
        catch (Exception) { }
    }

    static void Zoomed()
    {
        try
        {
            if (suspended)
            {
                suspended = false;
                Project();
            }
        }
        catch (Exception) { }
    }

    static void PreCull(Camera c)
    {
        try
        {
            if (c != null && c == cam)
            {
                Project();
                Stretch();
                MapLooks.Backdrop(c, factor);              // a map without a background layer: our backdrop fitted to this view
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("zoom precull: " + e.Message);
        }
    }

    static void PostRender(Camera c)
    {
        try
        {
            if (c != null && c == cam)
                Unstretch();
        }
        catch (Exception e)
        {
            Log?.LogWarning("zoom postrender: " + e.Message);
        }
    }

    static Camera World()
    {
        var main = Camera.main;
        if (main != null && main.isActiveAndEnabled)
            return main;
        Camera best = null;
        foreach (var c in Camera.allCameras)
        {
            if (c == null || !c.isActiveAndEnabled)
                continue;
            var n = (c.name ?? "").ToLowerInvariant();
            if (n.Contains("ui") || n.Contains("minimap") || n.Contains("render"))
                continue;
            if (best == null || c.depth < best.depth)          // the world is drawn first, UI cameras later (higher depth)
                best = c;
        }
        return best;
    }

    // LateUpdate: the world camera (a new one after a map change: the old one's matrix back to normal) and its matrix
    internal static void Pick()
    {
        var c = World();
        if (c != cam)
        {
            Unstretch();
            Off();
            cam = c;
            roots.Clear();
            cover.Clear();
            nextScan = 0;
        }
        Project();
    }

    // the projection matrix from the client's own fov / size x factor
    static void Project()
    {
        var c = cam;
        if (c == null)
            return;
        if (Math.Abs(factor - 1f) < 0.001f)
        {
            Off();
            return;
        }
        float aspect = c.aspect, near = c.nearClipPlane, far = c.farClipPlane;
        if (!(aspect > 0) || !(far > near))
            return;
        Matrix4x4 m;
        if (c.orthographic)
        {
            float size = c.orthographicSize * factor;
            if (!(size > 0) || float.IsInfinity(size))
                return;
            m = Matrix4x4.Ortho(-size * aspect, size * aspect, -size, size, near, far);
        }
        else
        {
            // the picture scales linearly with tan(fov / 2): x factor
            float half = Mathf.Atan(Mathf.Tan(c.fieldOfView * 0.5f * Mathf.Deg2Rad) * factor) * Mathf.Rad2Deg;
            float fov = Mathf.Clamp(half * 2f, 1f, 170f);
            m = Matrix4x4.Perspective(fov, aspect, near, far);
        }
        c.projectionMatrix = m;
        custom = true;
    }

    internal static void Off()
    {
        if (custom && cam != null)
            cam.ResetProjectionMatrix();
        custom = false;
    }

    // ---- the background stretched only while the world camera draws
    static readonly List<Transform> roots = new();
    static readonly List<(Transform t, Vector3 pos, Vector3 scale)> saved = new();
    static readonly Dictionary<IntPtr, Renderer[]> layerRenderers = new();      // a background layer's renderers (Scan)
    static readonly Dictionary<IntPtr, float> cover = new();                    // the main layer's covering factor on this map
    static IntPtr starField;
    static int coverMap = int.MinValue;
    static float nextScan;
    static int lastCount = -1;

    // the background's top objects (a MapBackground inside another one is moved with its parent: not twice), refreshed twice a second
    static void Scan()
    {
        if (Time.unscaledTime < nextScan)
            return;
        nextScan = Time.unscaledTime + 0.5f;
        roots.Clear();
        layerRenderers.Clear();
        var all = new List<Transform>();
        foreach (var o in UnityEngine.Object.FindObjectsOfType<MapBackground>())
            if (o != null)
                all.Add(o.transform);
        Transform stars = null;
        try { stars = DarkOrbit.MapInfo.StarField; } catch (Exception) { }
        starField = stars != null ? stars.Pointer : IntPtr.Zero;
        if (stars != null)
            all.Add(stars);
        foreach (var t in all)
        {
            bool inner = false;
            for (var p = t.parent; p != null && !inner; p = p.parent)
                foreach (var o in all)
                    if (o.Pointer == p.Pointer)
                    {
                        inner = true;
                        break;
                    }
            if (!inner && !roots.Exists(r => r.Pointer == t.Pointer))
                roots.Add(t);
        }
        foreach (var t in roots)
        {
            var arr = t.GetComponentsInChildren<Renderer>(true);
            var list = new Renderer[arr.Length];
            for (int i = 0; i < arr.Length; i++)
                list[i] = arr[i];
            layerRenderers[t.Pointer] = list;
        }
        if (roots.Count != lastCount)
        {
            lastCount = roots.Count;
            Log?.LogInfo($"zoom: {roots.Count} background layers stretched with the zoom");
        }
    }

    // diagnosis (background vanishing when the ship moves, 2026-11-13): the background's state in the log whenever it changes
    static string lastState;
    static void Describe()
    {
        var b = new System.Text.StringBuilder();
        foreach (var t in roots)
        {
            if (t == null)
                continue;
            int on = 0, all = 0;
            foreach (var r in t.GetComponentsInChildren<Renderer>(true))
            {
                all++;
                if (r.enabled && r.gameObject.activeInHierarchy)
                    on++;
            }
            var p = t.position;
            var o = cam != null ? p - cam.transform.position : Vector3.zero;
            // offset from the camera rounded to 500 (it stays in the comparison: a jump while moving shows up)
            b.Append($" [{t.name} active={t.gameObject.activeInHierarchy} renderers {on}/{all} pos {p.x:0},{p.y:0},{p.z:0} off~ {Mathf.Round(o.x / 500) * 500:0}/{Mathf.Round(o.y / 500) * 500:0} scale {t.localScale.x:0.##}]");
        }
        if (cam != null)
        {
            var c = cam.transform.position;
            b.Append($" camera {c.x:0},{c.y:0},{c.z:0} size {cam.orthographicSize:0} mask {cam.cullingMask} clear {cam.clearFlags}");
        }
        // positions change all the time while moving: compared without them, logged at most every 2 s
        string key = System.Text.RegularExpressions.Regex.Replace(b.ToString(), @"pos [-\d,]+|camera [-\d,]+", "");
        if (key != lastState && Time.unscaledTime >= nextDescribe)
        {
            lastState = key;
            nextDescribe = Time.unscaledTime + 2f;
            Log?.LogInfo("zoom: background" + b);
        }
    }
    static float nextDescribe;

    static void Stretch()
    {
        Unstretch();                                       // not put back since the last drawing: the client's state first
        if (cam == null)
            return;
        Scan();
        int map = MapLooks.CurrentMap;
        if (map != coverMap)
        {
            coverMap = map;
            cover.Clear();                                 // a new map: its own covering factor
        }
        Vector3 axis = cam.transform.position, fwd = cam.transform.forward;
        bool zoomed = Math.Abs(factor - 1f) >= 0.001f;
        foreach (var t in roots)
        {
            if (t == null)
                continue;
            saved.Add((t, t.position, t.localScale));
            if (zoomed)
                Scale(t, axis, fwd, factor);              // around the camera's axis: the background then looks as without zoom
        }
        // the main layer covers the whole view (the zoom's stretch included). Live 2026-11-28 near a map's corner the client's parallax had
        // moved the picture so far that its edge passed the screen's centre (1-1 at 400,400: the picture on x 0.51..1.54, y -1.33..0.50
        // of the view), and enlarging it about the camera's axis (the cover of 27.11) only pushed it farther away: up to half the screen
        // stayed black. Now the picture is enlarged about its own centre only if it is smaller than the view (the map pictures are 1 to 4
        // views large, the zoom's stretch keeps that) and then held at the edge of the view it would leave: it never blurs for the cover
        // and follows the parallax again as soon as it covers by itself.
        Transform main = null;
        Renderer[] mainRs = null;
        float area = 0f;
        Rect best = default;
        foreach (var t in roots)
        {
            if (t == null || t.Pointer == starField || !layerRenderers.TryGetValue(t.Pointer, out var rs))
                continue;
            if (!Viewport(rs, out var r))
                continue;
            float a = r.width * r.height;                  // the whole picture's projected size (not cut at the screen): its own size
            if (a > area)
            {
                area = a;
                main = t;
                mainRs = rs;
                best = r;
            }
        }
        if (main == null)
        {
            if (diagnose)
                coverInfo = "no main background layer on screen";
            return;
        }
        float depth = Depth(mainRs);
        if (!(depth > 0f))
            return;
        // the picture's visible part, not the renderer's bounds (live 2026-11-28: the main pictures fill only the top 1276 of 2048 rows of
        // their texture; held by its bounds, the black rest covered the lower half of the screen near a map's bottom edge)
        if (!Visible(mainRs, out var vis))
            vis = best;
        float s = Math.Min(COVER_MAX, Math.Max(1f, Math.Max(1.02f / vis.width, 1.02f / vis.height)));
        float cx = vis.center.x, cy = vis.center.y;
        if (s > 1.0005f)
        {
            Scale(main, cam.ViewportToWorldPoint(new Vector3(cx, cy, depth)), fwd, s);
            if (!cover.TryGetValue(main.Pointer, out var was) || Math.Abs(s - was) > was * 0.05f)
            {
                cover[main.Pointer] = s;
                Log?.LogInfo($"background: '{main.name}' enlarged x{s:0.00} to the view's size (map {map})");
            }
        }
        var q = Rect.MinMaxRect(cx + (vis.xMin - cx) * s, cy + (vis.yMin - cy) * s, cx + (vis.xMax - cx) * s, cy + (vis.yMax - cy) * s);
        float dx = Hold(q.xMin, q.xMax), dy = Hold(q.yMin, q.yMax);
        if (dx != 0f || dy != 0f)
        {
            main.position += cam.ViewportToWorldPoint(new Vector3(cx + dx, cy + dy, depth)) - cam.ViewportToWorldPoint(new Vector3(cx, cy, depth));
            if (held.Add(map))
                Log?.LogInfo($"background: '{main.name}' held at the view's edge (map {map})");
        }
        if (diagnose)
            coverInfo = CoverInfo(main, mainRs, best, vis, s, dx, dy);
    }

    // ---- the visible part of a layer's picture
    // texture (instance id: never reused in a session, unlike the native pointer of a texture unloaded with its map) -> its non-black box
    // (0..1, v from the bottom)
    static readonly Dictionary<int, Rect> content = new();

    // the screen part (viewport 0..1) of the visible part of a layer's pictures: per renderer its texture's non-black box mapped onto
    // the renderer's bounds (a sprite: through its rect in the texture; a mesh: through the material's texture scale and offset)
    static bool Visible(Renderer[] rs, out Rect r)
    {
        float x0 = float.MaxValue, y0 = float.MaxValue, x1 = float.MinValue, y1 = float.MinValue;
        bool any = false;
        foreach (var rd in rs)
        {
            if (rd == null || !rd.enabled || !rd.gameObject.activeInHierarchy)
                continue;
            var b = rd.bounds;
            if (b.size.x <= 0 || b.size.y <= 0)
                continue;
            Rect n = new(0f, 0f, 1f, 1f);                      // the visible part within the bounds (0..1)
            try
            {
                var sr = rd.TryCast<SpriteRenderer>();
                if (sr != null && sr.sprite != null && sr.sprite.texture != null)
                {
                    var tex = sr.sprite.texture;
                    var c = Content(tex);
                    var tr = sr.sprite.textureRect;
                    var t = new Rect(tr.x / tex.width, tr.y / tex.height, tr.width / tex.width, tr.height / tex.height);
                    n = Within(c, t);
                    if (sr.flipX) n = Rect.MinMaxRect(1f - n.xMax, n.yMin, 1f - n.xMin, n.yMax);
                    if (sr.flipY) n = Rect.MinMaxRect(n.xMin, 1f - n.yMax, n.xMax, 1f - n.yMin);
                }
                else if (rd.sharedMaterial != null && rd.sharedMaterial.mainTexture != null)
                {
                    var m = rd.sharedMaterial;
                    var c = Content(m.mainTexture);
                    Vector2 sc = m.mainTextureScale, of = m.mainTextureOffset;
                    if (Math.Abs(sc.x) > 1e-4f && Math.Abs(sc.y) > 1e-4f)
                    {
                        float u0 = (c.xMin - of.x) / sc.x, u1 = (c.xMax - of.x) / sc.x, v0 = (c.yMin - of.y) / sc.y, v1 = (c.yMax - of.y) / sc.y;
                        n = Rect.MinMaxRect(Mathf.Clamp01(Math.Min(u0, u1)), Mathf.Clamp01(Math.Min(v0, v1)), Mathf.Clamp01(Math.Max(u0, u1)), Mathf.Clamp01(Math.Max(v0, v1)));
                    }
                }
            }
            catch (Exception)
            {
                n = new Rect(0f, 0f, 1f, 1f);
            }
            if (n.width <= 0f || n.height <= 0f)
                continue;
            float z = b.center.z;
            float wx0 = b.min.x + n.xMin * b.size.x, wx1 = b.min.x + n.xMax * b.size.x, wy0 = b.min.y + n.yMin * b.size.y, wy1 = b.min.y + n.yMax * b.size.y;
            foreach (var p in new[] { new Vector3(wx0, wy0, z), new Vector3(wx1, wy0, z), new Vector3(wx0, wy1, z), new Vector3(wx1, wy1, z) })
            {
                var v = cam.WorldToViewportPoint(p);
                if (v.z <= 0)
                    continue;
                any = true;
                x0 = Math.Min(x0, v.x); x1 = Math.Max(x1, v.x);
                y0 = Math.Min(y0, v.y); y1 = Math.Max(y1, v.y);
            }
        }
        r = any ? Rect.MinMaxRect(x0, y0, x1, y1) : default;
        return any && x1 > x0 && y1 > y0;
    }

    // the part c of the texture inside the sprite's rect t, in the sprite's own units (0..1)
    static Rect Within(Rect c, Rect t)
    {
        float a = Mathf.Clamp01((c.xMin - t.xMin) / t.width), b = Mathf.Clamp01((c.xMax - t.xMin) / t.width);
        float d = Mathf.Clamp01((c.yMin - t.yMin) / t.height), e = Mathf.Clamp01((c.yMax - t.yMin) / t.height);
        return Rect.MinMaxRect(a, d, b, e);
    }

    // a texture's non-black box (0..1, v from the bottom), measured once on a small copy drawn by the graphics card (the pictures are not
    // readable from the CPU); what the additive shader adds is the colour times the alpha, so both count
    static Rect Content(Texture tex)
    {
        int id = tex.GetInstanceID();
        if (content.TryGetValue(id, out var c))
            return c;
        c = new Rect(0f, 0f, 1f, 1f);
        RenderTexture rt = null;
        var before = RenderTexture.active;
        try
        {
            int w = 256, h = Math.Max(16, Math.Min(1024, (int)(256f * tex.height / Math.Max(1, tex.width))));
            rt = RenderTexture.GetTemporary(w, h, 0, RenderTextureFormat.ARGB32);
            Graphics.Blit(tex, rt);
            RenderTexture.active = rt;
            var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
            t.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            t.Apply();
            var px = t.GetPixels32();
            UnityEngine.Object.Destroy(t);
            int x0 = w, x1 = -1, y0 = h, y1 = -1;
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    var p = px[y * w + x];
                    if (Math.Max(p.r, Math.Max(p.g, p.b)) * p.a <= 3 * 255)
                        continue;
                    if (x < x0) x0 = x;
                    if (x > x1) x1 = x;
                    if (y < y0) y0 = y;
                    if (y > y1) y1 = y;
                }
            if (x1 >= x0 && y1 >= y0)
                c = Rect.MinMaxRect(x0 / (float)w, y0 / (float)h, (x1 + 1) / (float)w, (y1 + 1) / (float)h);
            Log?.LogInfo(FormattableString.Invariant($"background: picture '{tex.name}' {tex.width}x{tex.height}: visible part u {c.xMin:0.000}..{c.xMax:0.000}, v {c.yMin:0.000}..{c.yMax:0.000}"));
        }
        catch (Exception e)
        {
            Log?.LogWarning($"background: picture '{tex.name}' not measured: {e.Message}");
        }
        finally
        {
            RenderTexture.active = before;
            if (rt != null)
                RenderTexture.ReleaseTemporary(rt);
        }
        content[id] = c;
        return c;
    }

    const float COVER_MAX = 4f;                            // the most a picture smaller than the view is enlarged
    const float EDGE = 0.002f;                             // the picture's edge this far beyond the view's edge (no seam)
    static readonly HashSet<int> held = new();             // maps where the hold was logged

    // the shift (in view units) that puts a picture's side back over the view's edge it left; a picture narrower than the view is centred
    static float Hold(float min, float max)
    {
        if (max - min < 1f + 2f * EDGE)
            return 0.5f - (min + max) * 0.5f;
        if (min > -EDGE)
            return -EDGE - min;
        if (max < 1f + EDGE)
            return 1f + EDGE - max;
        return 0f;
    }

    // the distance of a layer's plane from the camera (the first visible renderer's centre)
    static float Depth(Renderer[] rs)
    {
        foreach (var rd in rs)
            if (rd != null && rd.enabled && rd.gameObject.activeInHierarchy)
            {
                float z = cam.WorldToViewportPoint(rd.bounds.center).z;
                if (z > 0f)
                    return z;
            }
        return 0f;
    }

    // LiveCheck "coverage": the main layer's screen part before (zoom stretch only) and after the cover, the enlargement and the hold, the
    // layer's shaders, and the other layers' screen parts
    internal static bool diagnose;
    internal static string coverInfo = "";

    static string CoverInfo(Transform main, Renderer[] rs, Rect bounds, Rect before, float s, float dx, float dy)
    {
        static string R(Rect r) => FormattableString.Invariant($"x {r.xMin:0.000}..{r.xMax:0.000} y {r.yMin:0.000}..{r.yMax:0.000}");
        var shaders = new HashSet<string>();
        var kinds = new List<string>();
        foreach (var r in rs)
        {
            if (r == null)
                continue;
            if (r.sharedMaterial != null && r.sharedMaterial.shader != null)
                shaders.Add(r.sharedMaterial.shader.name);
            var sr = r.TryCast<SpriteRenderer>();
            kinds.Add(sr != null && sr.sprite != null
                ? FormattableString.Invariant($"sprite {sr.sprite.name} rect {sr.sprite.textureRect.width:0}x{sr.sprite.textureRect.height:0} of {sr.sprite.texture?.width}x{sr.sprite.texture?.height}")
                : $"{r.GetIl2CppType().Name} {r.sharedMaterial?.mainTexture?.name}");
        }
        bool after = Visible(rs, out var a);
        bool covered = after && a.xMin <= 0f && a.xMax >= 1f && a.yMin <= 0f && a.yMax >= 1f;
        var others = new List<string>();
        foreach (var t in roots)
            if (t != null && t.Pointer != main.Pointer && layerRenderers.TryGetValue(t.Pointer, out var ors))
                others.Add($"{t.name}{(t.Pointer == starField ? " (stars)" : "")} {(Viewport(ors, out var o) ? R(o) : "off")}");
        return FormattableString.Invariant($"main '{main.name}' ({string.Join(", ", kinds)}; {string.Join("/", shaders)}) bounds {R(bounds)}, picture {R(before)}, enlarged x{s:0.00}, held {dx:+0.000;-0.000;0} {dy:+0.000;-0.000;0}, picture after {(after ? R(a) : "-")}, covered {covered}; other layers: {(others.Count > 0 ? string.Join("; ", others) : "none")}");
    }

    static void Scale(Transform t, Vector3 axis, Vector3 fwd, float k)
    {
        Vector3 p = t.position, s = t.localScale;
        Vector3 d = p - axis;
        Vector3 along = fwd * Vector3.Dot(d, fwd);         // in the plane across the view: the depth stays
        t.position = axis + along + (d - along) * k;
        t.localScale = new Vector3(s.x * k, s.y * k, s.z * k);
    }

    // the screen part (viewport 0..1) a layer's visible renderers cover with the camera's current matrix
    static bool Viewport(Renderer[] rs, out Rect r)
    {
        float x0 = float.MaxValue, y0 = float.MaxValue, x1 = float.MinValue, y1 = float.MinValue;
        bool any = false;
        foreach (var rd in rs)
        {
            if (rd == null || !rd.enabled || !rd.gameObject.activeInHierarchy)
                continue;
            var b = rd.bounds;
            if (b.size.x <= 0 && b.size.y <= 0)
                continue;
            float z = b.center.z;
            foreach (var c in new[] { new Vector3(b.min.x, b.min.y, z), new Vector3(b.max.x, b.min.y, z), new Vector3(b.min.x, b.max.y, z), new Vector3(b.max.x, b.max.y, z) })
            {
                var v = cam.WorldToViewportPoint(c);
                if (v.z <= 0)
                    continue;                                // behind the camera
                any = true;
                x0 = Math.Min(x0, v.x); x1 = Math.Max(x1, v.x);
                y0 = Math.Min(y0, v.y); y1 = Math.Max(y1, v.y);
            }
        }
        r = any ? Rect.MinMaxRect(x0, y0, x1, y1) : default;
        return any && x1 > x0 && y1 > y0;
    }

    static void Unstretch()
    {
        for (int i = saved.Count - 1; i >= 0; i--)
        {
            var (t, p, s) = saved[i];
            try
            {
                if (t != null)
                {
                    t.position = p;
                    t.localScale = s;
                }
            }
            catch (Exception) { }                          // destroyed with the old map
        }
        saved.Clear();
    }

    internal static void Step(int dir)
    {
        factor = dir == 0 ? 1f : Mathf.Clamp(dir > 0 ? factor / STEP : factor * STEP, MIN, MAX);
        Log?.LogInfo($"zoom: x{factor:0.00} on camera '{(cam != null ? cam.name : "none")}'" +
                     (cam != null ? (cam.orthographic ? $" (size {cam.orthographicSize:0.#})" : $" (fov {cam.fieldOfView:0.#})") : ""));
    }

    internal static bool Typing()
    {
        var es = UnityEngine.EventSystems.EventSystem.current;
        var go = es != null ? es.currentSelectedGameObject : null;
        return go != null && (go.GetComponent<TMP_InputField>() != null || go.GetComponent<UnityEngine.UI.InputField>() != null);
    }
}

// Reads + / - / keypad 0 and the mouse wheel every frame and builds the zoomed matrix after the client's camera update
public class ZoomKeys : MonoBehaviour
{
    public ZoomKeys(IntPtr p) : base(p) { }

    void Update()
    {
        try
        {
            bool plus = Input.GetKeyDown(KeyCode.KeypadPlus) || Input.GetKeyDown(KeyCode.Equals) || Input.GetKeyDown(KeyCode.Plus);
            bool minus = Input.GetKeyDown(KeyCode.KeypadMinus) || Input.GetKeyDown(KeyCode.Minus);
            bool zero = Input.GetKeyDown(KeyCode.Keypad0);
            float wheel = Input.mouseScrollDelta.y;                 // the mouse wheel over space (not over a window: it scrolls the window)
            if (wheel != 0 && !(plus || minus || zero))
            {
                var es = UnityEngine.EventSystems.EventSystem.current;
                if (es != null && es.IsPointerOverGameObject())
                    return;
                plus = wheel > 0;
                minus = wheel < 0;
            }
            if (!(plus || minus || zero))
                return;
            if (Zoom.Typing())
            {
                Zoom.Log?.LogInfo("zoom: key ignored (a text field has the focus)");
                return;
            }
            Zoom.Step(zero ? 0 : plus ? 1 : -1);
            Zoom.Pick();                                           // at once: the labels placed later this frame already use it
        }
        catch (Exception e)
        {
            Zoom.Log?.LogWarning("zoom keys: " + e);
        }
    }

    void LateUpdate()
    {
        try
        {
            Zoom.Pick();
        }
        catch (Exception e)
        {
            Zoom.Log?.LogWarning("zoom: " + e.Message);
        }
    }
}
