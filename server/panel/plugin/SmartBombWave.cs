// The Smart Bomb's old look (player request 2026-11-28: "Add in panel buton to switch between old emp, smalt bomb, instant shield effect").
// In 1.1.119 the client's two Smart Bomb looks (PyroEffect2D / PyroEffect3D, pattern smartbomb1) are nearly the same flash, unlike EMP and
// Insta-Shield, so the panel's "Old (2D)" also gets the blast wave of the old game: a fiery ring running out from the bomber to the bomb's
// reach, a thin white shock front just ahead of it and a short flash in the middle. Its reach is the server's (items.json smart_bomb
// radius 600 map units; the client's world units are the map's: live 2026-11-28 the hero at map (12466, 1624) was at (12466, -1624, 0) in
// the 2D view). It faces the camera (the 2D view's map plane is XY under a camera looking along Z; laid on XZ as
// PositionHelper.FlashToUnity3D would put it, it was edge-on and unseen), drawn just after the bomber's ship (its sorting + 100).
// Textures made here; the backgrounds' additive shader (Mobile/Particles/Additive), else an alpha sprite shader. 0.75 s, then destroyed.
using System;
using System.Collections.Generic;
using DarkOrbit;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;

namespace OpenOrbit;

public class SmartBombWave : MonoBehaviour
{
    public SmartBombWave(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const float RADIUS = 600f;          // map units: the server's smart_bomb radius
    const float TIME = 0.75f;           // seconds
    const int SIZE = 256;               // texture pixels
    const float PPU = 100f;             // sprite pixels per unit: SIZE / PPU world units across before scaling
    const float LIFT = 2f;              // in front of the map plane, toward the camera

    sealed class Wave
    {
        public GameObject root;
        public SpriteRenderer ring, front, flash;
        public float start;
    }

    static readonly List<Wave> waves = new();
    static Sprite ringSprite, frontSprite, flashSprite;
    static Material mat;
    static bool made, broken;
    static int played, said;
    internal static string LastReport = "none yet";

    // the bomber's ship by its id: the wave at its position (nothing when the client has no such ship in view)
    internal static void Play(long uid)
    {
        try
        {
            var zone = Game.ZoneScene;
            var u = zone != null ? UnitHelper.GetShip(zone, uid) : null;
            if (u == null)
            {
                LastReport = $"no ship {uid} in view";
                return;
            }
            if (!Make())
                return;
            var ship = u.GameObject;
            int layerId = 0, order = 0;
            var r0 = ship != null ? ship.GetComponentInChildren<Renderer>() : null;
            if (r0 != null)
            {
                layerId = r0.sortingLayerID;
                order = r0.sortingOrder;
            }
            order = Math.Min(order + 100, short.MaxValue - 4);
            var root = new GameObject("openorbit_smartbomb_wave");
            root.layer = ship != null ? ship.layer : 0;
            var cam = Camera.main;
            Vector3 pos = u.GetPosition();
            if (cam != null)
            {
                root.transform.rotation = cam.transform.rotation;           // facing the camera: in the 2D view that is the map plane
                root.transform.position = pos - cam.transform.forward * LIFT;
            }
            else
                root.transform.position = pos;
            var w = new Wave
            {
                root = root,
                flash = Part(root, "flash", flashSprite, layerId, order),
                ring = Part(root, "ring", ringSprite, layerId, order + 1),
                front = Part(root, "front", frontSprite, layerId, order + 2),
                start = Time.time,
            };
            Animate(w, 0f);
            waves.Add(w);
            played++;
            var at = root.transform.position;
            LastReport = $"wave {played} at ship {uid} ({at.x:0}, {at.y:0}, {at.z:0}), camera {(cam != null ? (cam.orthographic ? "orthographic" : "perspective") : "none")}, layer {root.layer}, " +
                         $"sorting {layerId}/{order}, shader {(mat != null && mat.shader != null ? mat.shader.name : "sprite default")}";
            if (said++ < 4)
                Log?.LogInfo("smart bomb wave: " + LastReport);
        }
        catch (Exception e)
        {
            LastReport = "error " + e.Message;
            if (said++ < 6)
                Log?.LogWarning("smart bomb wave: " + e.Message);
        }
    }

    void Update()
    {
        if (waves.Count == 0)
            return;
        float now = Time.time;
        for (int i = waves.Count - 1; i >= 0; i--)
        {
            var w = waves[i];
            float t = (now - w.start) / TIME;
            bool alive;
            try
            {
                alive = w.root != null && t < 1f;
                if (alive)
                    Animate(w, t);
                else if (w.root != null)
                    Destroy(w.root);
            }
            catch (Exception)
            {
                alive = false;
            }
            if (!alive)
                waves.RemoveAt(i);
        }
    }

    // t 0..1: the ring runs out fast and slows (ease out), stays bright for half the time, then fades; the front leads it a little and
    // fades all along; the flash is over in the first third
    static void Animate(Wave w, float t)
    {
        float e = 1f - Mathf.Pow(1f - t, 3f);
        Set(w.ring, RADIUS * (0.08f + 0.92f * e), t < 0.5f ? 1f : 1f - Mathf.Pow((t - 0.5f) / 0.5f, 1.5f));
        float tf = Mathf.Min(1f, t * 1.25f);
        float ef = 1f - (1f - tf) * (1f - tf);
        Set(w.front, RADIUS * (0.1f + 0.92f * ef), 0.85f * (1f - tf));
        float tl = Mathf.Min(1f, t * 3.2f);
        Set(w.flash, RADIUS * 0.42f * (0.55f + 0.45f * (1f - (1f - tl) * (1f - tl))), 1f - tl);
    }

    static void Set(SpriteRenderer r, float radius, float alpha)
    {
        if (r == null)
            return;
        float k = 2f * radius / (SIZE / PPU);
        r.transform.localScale = new Vector3(k, k, 1f);
        r.color = new Color(1f, 1f, 1f, Mathf.Clamp01(alpha));
    }

    static SpriteRenderer Part(GameObject root, string name, Sprite s, int layerId, int order)
    {
        var go = new GameObject(name);
        go.layer = root.layer;
        go.transform.SetParent(root.transform, false);
        var sr = go.AddComponent<SpriteRenderer>();
        sr.sprite = s;
        if (mat != null)
            sr.sharedMaterial = mat;
        sr.sortingLayerID = layerId;
        sr.sortingOrder = order;
        return sr;
    }

    // ---- the pictures, made once
    static bool Make()
    {
        if (made)
            return !broken;
        made = true;
        try
        {
            ringSprite = Picture("ring", Ring);
            frontSprite = Picture("front", Front);
            flashSprite = Picture("flash", Flash);
            foreach (var name in new[] { "Mobile/Particles/Additive", "Legacy Shaders/Particles/Additive", "Particles/Additive", "Sprites/Default" })
            {
                var sh = Shader.Find(name);
                if (sh == null)
                    continue;
                mat = new Material(sh) { name = "openorbit_smartbomb_wave" };
                mat.hideFlags = HideFlags.DontUnloadUnusedAsset;
                break;
            }
            Log?.LogInfo("smart bomb wave: pictures made, shader " + (mat != null ? mat.shader.name : "the sprite default"));
            return true;
        }
        catch (Exception e)
        {
            broken = true;
            Log?.LogWarning("smart bomb wave: pictures not made: " + e.Message);
            return false;
        }
    }

    static Sprite Picture(string name, Func<float, Color> look)
    {
        var raw = new byte[SIZE * SIZE * 4];
        float half = SIZE * 0.5f;
        for (int y = 0; y < SIZE; y++)
            for (int x = 0; x < SIZE; x++)
            {
                float dx = (x + 0.5f - half) / half, dy = (y + 0.5f - half) / half;
                float r = Mathf.Sqrt(dx * dx + dy * dy);
                var c = r >= 1f ? new Color(0f, 0f, 0f, 0f) : look(r);
                int i = (y * SIZE + x) * 4;
                raw[i] = (byte)(Mathf.Clamp01(c.r) * 255f);
                raw[i + 1] = (byte)(Mathf.Clamp01(c.g) * 255f);
                raw[i + 2] = (byte)(Mathf.Clamp01(c.b) * 255f);
                raw[i + 3] = (byte)(Mathf.Clamp01(c.a) * 255f);
            }
        var tex = new Texture2D(SIZE, SIZE, TextureFormat.RGBA32, false);
        tex.name = "openorbit_smartbomb_" + name;
        tex.wrapMode = TextureWrapMode.Clamp;
        tex.filterMode = FilterMode.Bilinear;
        tex.LoadRawTextureData(new Il2CppStructArray<byte>(raw));
        tex.Apply(false, true);
        tex.hideFlags = HideFlags.DontUnloadUnusedAsset;
        var s = Sprite.Create(tex, new Rect(0, 0, SIZE, SIZE), new Vector2(0.5f, 0.5f), PPU);
        s.hideFlags = HideFlags.DontUnloadUnusedAsset;
        return s;
    }

    static float Smooth(float a, float b, float x)
    {
        float t = Mathf.Clamp01((x - a) / (b - a));
        return t * t * (3f - 2f * t);
    }

    // the fiery ring: a white-hot band near the edge, an orange glow growing toward it from inside, a soft outer edge
    static Color Ring(float r)
    {
        float band = Mathf.Exp(-Mathf.Pow((r - 0.86f) / 0.07f, 2f));
        float inner = r < 0.86f ? Mathf.Pow(Mathf.Clamp01((r - 0.2f) / 0.66f), 2f) * 0.5f : 0f;
        float a = Mathf.Clamp01(band + inner) * (1f - Smooth(0.94f, 1f, r));
        var orange = new Color(1f, 0.42f, 0.08f);
        var hot = new Color(1f, 0.93f, 0.7f);
        var c = Color.Lerp(orange, hot, band);
        c.a = a;
        return c;
    }

    // the shock front: a thin bluish-white line at the very edge
    static Color Front(float r)
    {
        float a = Mathf.Exp(-Mathf.Pow((r - 0.955f) / 0.022f, 2f)) * 0.9f;
        return new Color(0.86f, 0.93f, 1f, a);
    }

    // the flash: white in the middle, orange toward its edge, fading out
    static Color Flash(float r)
    {
        var c = Color.Lerp(new Color(1f, 1f, 0.95f), new Color(1f, 0.6f, 0.2f), r);
        c.a = Mathf.Pow(1f - r, 2.2f);
        return c;
    }

    // LiveCheck
    internal static int Played => played;

    internal static string Report() => $"{played} waves played, {waves.Count} running; last: {LastReport}";
}
