// The pictures of the clan window in the panel's style (ClanWindow.cs), drawn in code once: metal menu buttons with a border and the
// light-blue glowing selected button, the navy panel, the frame, the tabs, the bars and the Battle Station schematic (the panel's SVG).
using System;
using System.Collections.Generic;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;

namespace OpenOrbit;

static class ClanArt
{
    static readonly List<UnityEngine.Object> hold = new();     // the textures and sprites live as long as the game
    static readonly Dictionary<string, Sprite> cache = new();

    internal static Color32 C(uint rgb, byte a = 255) => new((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb, a);
    internal static Color Col(uint rgb, float a = 1f) => new(((rgb >> 16) & 255) / 255f, ((rgb >> 8) & 255) / 255f, (rgb & 255) / 255f, a);

    static Color32 Lerp(Color32 a, Color32 b, float t)
    {
        t = Math.Clamp(t, 0f, 1f);
        return new Color32((byte)(a.r + (b.r - a.r) * t), (byte)(a.g + (b.g - a.g) * t), (byte)(a.b + (b.b - a.b) * t), (byte)(a.a + (b.a - a.a) * t));
    }

    // a gradient through stops [(position 0..1, colour)]
    static Color32 Stops((float at, Color32 c)[] stops, float t)
    {
        if (t <= stops[0].at)
            return stops[0].c;
        for (int i = 1; i < stops.Length; i++)
            if (t <= stops[i].at)
                return Lerp(stops[i - 1].c, stops[i].c, (t - stops[i - 1].at) / Math.Max(1e-5f, stops[i].at - stops[i - 1].at));
        return stops[^1].c;
    }

    static Sprite Make(string key, int w, int h, Func<int, int, Color32> px, Vector4 border)
    {
        if (cache.TryGetValue(key, out var s) && s != null)
            return s;
        var tex = new Texture2D(w, h, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
        var arr = new Il2CppStructArray<Color32>(w * h);
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                arr[y * w + x] = px(x, y);
        tex.SetPixels32(arr);
        tex.Apply(false, false);
        tex.hideFlags = HideFlags.HideAndDontSave;
        s = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0, SpriteMeshType.FullRect, border);
        s.hideFlags = HideFlags.HideAndDontSave;
        hold.Add(tex);
        hold.Add(s);
        cache[key] = s;
        return s;
    }

    // signed distance from a pixel centre to a rounded rectangle (negative inside); y grows upwards
    static float Box(float x, float y, float w, float h, float r)
    {
        float qx = Math.Abs(x - w / 2f) - (w / 2f - r), qy = Math.Abs(y - h / 2f) - (h / 2f - r);
        float ox = Math.Max(qx, 0), oy = Math.Max(qy, 0);
        return (float)Math.Sqrt(ox * ox + oy * oy) + Math.Min(Math.Max(qx, qy), 0) - r;
    }

    // a rounded rectangle: fill(x, y) inside, a border of width bw, antialiased edges
    static Color32 Rounded(int x, int y, int w, int h, float r, float bw, Color32 border, Func<float, float, Color32> fill)
    {
        float d = Box(x + 0.5f, y + 0.5f, w, h, r);
        if (d > 0.5f)
            return new Color32(0, 0, 0, 0);
        var inner = fill((x + 0.5f) / w, (y + 0.5f) / h);
        var c = bw > 0 ? Lerp(inner, border, Math.Clamp(d + bw + 0.5f, 0f, 1f)) : inner;
        c.a = (byte)(c.a * Math.Clamp(0.5f - d, 0f, 1f));
        return c;
    }

    // ---------------------------------------------------------------- the window
    internal static Sprite Frame() => Make("frame", 64, 64, (x, y) => Rounded(x, y, 64, 64, 6, 1,
        C(0x2c3540), (u, v) => Lerp(C(0x0f1317), C(0x20262d), v)), new Vector4(8, 8, 8, 8));

    // a metal button: dark gradient with a hard middle line, a light top edge, a grey border
    static readonly (float, Color32)[] METAL = { (0f, C(0x2a2e33)), (0.47f, C(0x1a1d21)), (0.53f, C(0x2b2f34)), (1f, C(0x4b5159)) };

    internal static Sprite Button(bool hover = false) => Make(hover ? "btn_h" : "btn", 48, 40, (x, y) =>
    {
        var c = Rounded(x, y, 48, 40, 7, 2, hover ? C(0x8d969f) : C(0x5f666e), (u, v) => Stops(METAL, v));
        if (y == 37 && x > 3 && x < 44)
            c = Lerp(c, C(0xffffff, c.a), 0.25f);                                // inset highlight at the top
        return c;
    }, new Vector4(10, 10, 10, 10));

    // the selected button: a radial light-blue glow (white middle) and a pale border
    static readonly (float, Color32)[] GLOWING = { (0f, C(0xffffff)), (0.34f, C(0xcdeeff)), (0.70f, C(0x6fc6f3)), (1f, C(0x2a89c9)) };

    internal static Sprite ButtonOn() => Make("btn_on", 256, 48, (x, y) => Rounded(x, y, 256, 48, 8, 2, C(0xe3f6ff), (u, v) =>
    {
        float dx = (u - 0.5f) / 0.5f, dy = (v - 0.5f) / 0.5f;
        return Stops(GLOWING, (float)Math.Sqrt(dx * dx + dy * dy) / 1.25f);
    }), Vector4.zero);

    // the glow around the selected button (a soft cyan halo)
    internal static Sprite Glow() => Make("glow", 288, 80, (x, y) =>
    {
        float d = Box(x + 0.5f, y + 0.5f, 288, 80, 22) + 16f;                   // 16 px of fade around the plate
        float a = Math.Clamp(1f - (d + 16f) / 16f, 0f, 1f);
        return C(0x78c8ff, (byte)(190 * a * a));
    }, Vector4.zero);

    internal static Sprite Rivet() => Make("rivet", 4, 16, (x, y) => (y % 4) < 2 ? C(0xa3acb5, 215) : new Color32(0, 0, 0, 0), Vector4.zero);

    // the navy content panel with its blue border
    static readonly (float, Color32)[] NAVY = { (0f, C(0x08121e)), (0.62f, C(0x0a1828)), (1f, C(0x0f2236)) };

    internal static Sprite Body() => Make("body", 32, 128, (x, y) => Rounded(x, y, 32, 128, 4, 1, C(0x2f6c98), (u, v) => Stops(NAVY, v)),
        new Vector4(6, 6, 6, 6));

    internal static Sprite Head() => Make("head", 4, 32, (x, y) => Lerp(C(0x0a1828, 38), C(0x16304a, 140), y / 31f), Vector4.zero);

    // a tab: rounded at the top, a light border without the bottom line
    internal static Sprite Tab(bool on) => Make(on ? "tab_on" : "tab", 48, 40, (x, y) =>
    {
        float d = Box(x + 0.5f, y + 0.5f - 12f, 48, 52, 10);                    // the rectangle reaches below the picture: no bottom corners
        if (d > 0.5f)
            return new Color32(0, 0, 0, 0);
        var fill = on ? Lerp(C(0x0a0c0e), C(0x050607), y / 39f) : Lerp(C(0x000000), C(0x16191d), y / 39f);
        var c = Lerp(fill, C(0xd3d9de), Math.Clamp(d + 1.5f, 0f, 1f));
        c.a = (byte)(255 * Math.Clamp(0.5f - d, 0f, 1f));
        return c;
    }, new Vector4(12, 2, 12, 12));

    internal static Sprite Plain(float r = 3) => Make("plain" + r, 32, 32, (x, y) => Rounded(x, y, 32, 32, r, 0, C(0xffffff), (u, v) => C(0xffffff)),
        new Vector4(r + 1, r + 1, r + 1, r + 1));

    internal static Sprite BarFill() => Make("bar", 64, 8, (x, y) => Lerp(C(0x2a89c9), C(0x8fcaff), x / 63f), Vector4.zero);

    // a small gold coin with "GG" (GateTokens.cs, when the client's GGEU picture is not loaded): gold disc, darker rim, two G letters
    internal static Sprite GoldCoin() => Make("gold_coin", 64, 64, (x, y) =>
    {
        float cx = x + 0.5f - 32, cy = y + 0.5f - 32, d = (float)Math.Sqrt(cx * cx + cy * cy);
        if (d > 31.5f)
            return new Color32(0, 0, 0, 0);
        var c = d > 27 ? C(0x9a6410) : Stops(new[] { (0f, C(0xfff0b0)), (0.55f, C(0xf2c040)), (1f, C(0xc88a18)) }, (float)Math.Sqrt((cx + 8) * (cx + 8) + (cy - 8) * (cy - 8)) / 34f);
        // two G letters: a ring opened on the right with a short bar, at x = -10 and +10
        foreach (float gx in new[] { -10.5f, 10.5f })
        {
            float lx = cx - gx, ly = cy, r = (float)Math.Sqrt(lx * lx + ly * ly), ang = (float)Math.Atan2(ly, lx);
            bool ring = r > 6.5f && r < 10f && !(ang > -0.35f && ang < 0.75f);
            bool bar = ly > -1.6f && ly < 1.6f && lx > 1f && lx < 9.5f || lx > 6.5f && lx < 10f && ly < 1.6f && ly > -5f;
            if (ring || bar)
                c = C(0x7a4a08);
        }
        c.a = (byte)(255 * Math.Clamp(31.5f - d, 0f, 1f));
        return c;
    }, Vector4.zero);

    // ---------------------------------------------------------------- the Battle Station schematic (the panel's SVG, 420 x 172)
    internal static Sprite Station()
    {
        var s = Make("station", 420, 172, (x, y) => default, Vector4.zero);
        if (!painted)
            Paint(s);
        return s;
    }

    static bool painted;

    static void Paint(Sprite s)
    {
        painted = true;
        const int W = 420, H = 172;
        var px = new Color32[W * H];
        void Blend(int x, int y, Color32 c, float a)
        {
            if (x < 0 || y < 0 || x >= W || y >= H || a <= 0)
                return;
            int i = (H - 1 - y) * W + x;                                       // the SVG's y grows downwards
            var o = px[i];
            float k = Math.Clamp(a, 0f, 1f) * c.a / 255f;
            px[i] = new Color32((byte)(o.r + (c.r - o.r) * k), (byte)(o.g + (c.g - o.g) * k), (byte)(o.b + (c.b - o.b) * k), 255);
        }
        void Dot(float x, float y, float r, Color32 c, float a)
        {
            for (int yy = (int)Math.Floor(y - r - 1); yy <= (int)Math.Ceiling(y + r + 1); yy++)
                for (int xx = (int)Math.Floor(x - r - 1); xx <= (int)Math.Ceiling(x + r + 1); xx++)
                {
                    float d = (float)Math.Sqrt((xx + 0.5f - x) * (xx + 0.5f - x) + (yy + 0.5f - y) * (yy + 0.5f - y));
                    Blend(xx, yy, c, a * Math.Clamp(r + 0.5f - d, 0f, 1f));
                }
        }
        void Line(float x0, float y0, float x1, float y1, float wdt, Color32 c, float a, float on = 0, float off = 0)
        {
            float len = (float)Math.Sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0));
            for (float t = 0; t <= len; t += 0.5f)
            {
                if (on > 0 && (t % (on + off)) > on)
                    continue;
                Dot(x0 + (x1 - x0) * t / Math.Max(len, 1e-4f), y0 + (y1 - y0) * t / Math.Max(len, 1e-4f), wdt / 2f, c, a);
            }
        }
        void Ring(float cx, float cy, float r, float wdt, Color32 c, float a, float on = 0, float off = 0, float from = 0, float to = (float)(2 * Math.PI))
        {
            float step = 0.5f / r, run = 0;
            for (float t = from; t <= to; t += step, run += 0.5f)
            {
                if (on > 0 && (run % (on + off)) > on)
                    continue;
                Dot(cx + r * (float)Math.Cos(t), cy + r * (float)Math.Sin(t), wdt / 2f, c, a);
            }
        }
        (float x, float y)[] Hex(float cx, float cy, float r)
        {
            var p = new (float, float)[6];
            for (int i = 0; i < 6; i++)
            {
                double a = Math.PI / 3 * i + Math.PI / 6;
                p[i] = (cx + r * (float)Math.Cos(a), cy + r * (float)Math.Sin(a));
            }
            return p;
        }
        void Poly((float x, float y)[] p, Color32? fill, Color32 stroke, float wdt)
        {
            if (fill.HasValue)
            {
                float minx = float.MaxValue, maxx = float.MinValue, miny = float.MaxValue, maxy = float.MinValue;
                foreach (var (x, y) in p) { minx = Math.Min(minx, x); maxx = Math.Max(maxx, x); miny = Math.Min(miny, y); maxy = Math.Max(maxy, y); }
                for (int yy = (int)miny; yy <= (int)maxy + 1; yy++)
                    for (int xx = (int)minx; xx <= (int)maxx + 1; xx++)
                    {
                        bool inside = false;
                        for (int i = 0, j = p.Length - 1; i < p.Length; j = i++)
                            if ((p[i].y > yy + 0.5f) != (p[j].y > yy + 0.5f) &&
                                xx + 0.5f < (p[j].x - p[i].x) * (yy + 0.5f - p[i].y) / (p[j].y - p[i].y) + p[i].x)
                                inside = !inside;
                        if (inside)
                            Blend(xx, yy, fill.Value, 1f);
                    }
            }
            for (int i = 0; i < p.Length; i++)
                Line(p[i].x, p[i].y, p[(i + 1) % p.Length].x, p[(i + 1) % p.Length].y, wdt, stroke, 1f);
        }
        void Rect(float x, float y, float w, float h, Color32? fill, Color32 stroke)
        {
            if (fill.HasValue)
                for (int yy = (int)y; yy < (int)(y + h); yy++)
                    for (int xx = (int)x; xx < (int)(x + w); xx++)
                        Blend(xx, yy, fill.Value, 1f);
            Line(x, y, x + w, y, 1.2f, stroke, 1f); Line(x + w, y, x + w, y + h, 1.2f, stroke, 1f);
            Line(x + w, y + h, x, y + h, 1.2f, stroke, 1f); Line(x, y + h, x, y, 1.2f, stroke, 1f);
        }
        var bg = C(0x05101b);
        for (int i = 0; i < px.Length; i++)
            px[i] = bg;
        for (int g = 0; g <= W; g += 14)
            Line(g, 0, g, H, 0.6f, C(0x173f60), 1f);
        for (int g = 0; g <= H; g += 14)
            Line(0, g, W, g, 0.6f, C(0x173f60), 1f);
        var blue = C(0x4fb8ff);
        float cx = 300, cy = 86, R = 56;
        for (int yy = (int)(cy - 78); yy <= cy + 78; yy++)                          // the deflector's glow
            for (int xx = (int)(cx - 78); xx <= cx + 78; xx++)
            {
                float d = (float)Math.Sqrt((xx - cx) * (xx - cx) + (yy - cy) * (yy - cy));
                if (d < 78)
                    Blend(xx, yy, C(0x3aa8ff), 0.42f * (1 - d / 78f));
            }
        Ring(cx, cy, 82, 1.2f, blue, 0.7f, 2, 5, (float)Math.PI, (float)(2 * Math.PI));
        Ring(cx, cy, R, 1.2f, blue, 0.8f, 3, 4);
        for (int i = 0; i < 8; i++)
        {
            double a = Math.PI / 4 * i;
            float sx = cx + R * (float)Math.Cos(a), sy = cy + R * (float)Math.Sin(a);
            Line(cx, cy, sx, sy, 1.2f, blue, 0.35f);
            Poly(Hex(sx, sy, 9), C(0x0b2a44), blue, 1.2f);
        }
        Poly(Hex(cx, cy, 24), C(0x0d3354), blue, 1.6f);
        Dot(cx, cy, 11, C(0x1b5f92), 1f);
        Ring(cx, cy, 11, 1.2f, blue, 1f);
        Dot(cx, cy, 4, C(0xbfe6ff), 1f);
        Rect(22, 22, 70, 78, null, blue);
        Line(38, 86, 56, 40, 1.2f, blue, 1f); Line(56, 40, 74, 86, 1.2f, blue, 1f); Line(44, 70, 68, 70, 1.2f, blue, 1f);
        Line(57, 40, 57, 28, 1.2f, blue, 1f); Line(57, 28, 70, 28, 1.2f, blue, 1f);
        Rect(104, 22, 34, 24, null, blue); Rect(104, 54, 34, 24, null, blue); Rect(104, 86, 34, 24, null, blue);
        Line(22, 118, 60, 112, 1.2f, blue, 0.6f); Line(60, 112, 84, 122, 1.2f, blue, 0.6f); Line(84, 122, 120, 104, 1.2f, blue, 0.6f);
        for (int i = 0; i < 5; i++)
            Rect(22 + i * 36, 136, 30, 24, C(0x0b2338), blue);
        Poly(Hex(390, 140, 10), null, blue, 1.2f); Poly(Hex(402, 158, 10), null, blue, 1.2f); Poly(Hex(378, 158, 10), null, blue, 1.2f);
        var tex = s.texture;
        var arr = new Il2CppStructArray<Color32>(px.Length);
        for (int i = 0; i < px.Length; i++)
            arr[i] = px[i];
        tex.SetPixels32(arr);
        tex.Apply(false, false);
    }
}
