// Background pictures of the custom maps, made from DarkOrbit's own painted map art (user request 2026-12-06: "natural for OpenOrbit, not
// the soapy ones: crystals, planets, bases, different per theme"; the first pictures of 2026-11-09 were drawn from noise and looked blurred).
// Each map takes one painted map background of the HTML5 client (Dark Dominion's copy: html5_mirror/html5/assets/map_backgrounds/high/
// high_background_<n>.png, 1589x990) that no map of the Unity client shows, so no custom map looks like a map the player knows. Checked
// against all 96 minimaps of the client (minimaps_assets_all.bundle, tools/uatree --sprite; the minimap is the map's own picture) after the
// user recognised Proxima's first picture (n = 42) as the "???" map with the cubes: 42, 134 (1-BL), 135 (2-BL), 136 (3-BL), 221-223 (LoW,
// Devolarium) and 303/304 (Devolarium's star) are client maps' pictures, and every n the client uses as a background id or a map id is left out.
// It is graded to the colour the user asked for the map (2026-11-09, 7-x on 2026-11-11), scaled to the client's main background size
// (2048x1276, maps-config region="2048,1276") and sharpened, then written to server/data/backgrounds/<file>.jpg with the galaxy map hexagon
// hex_<file>.png (plugin SpaceMap.cs). custom_maps.json names each map's file ("background"); the panel copies them into the client's
// BepInEx/openorbit/backgrounds on PLAY and the plugin (panel/plugin/MapLooks.cs) draws them instead of the map id's own picture.
// Run: dotnet run -c Release [-- --art=<folder with high_background_*.png>] [--out=<folder>] [file or map id ...]
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;

const int W = 2048, H = 1276;      // the size of the client's main map backgrounds

var maps = new Look[]
{
    //  file               id  art  theme (user's colour)                       grade
    // Every company's maps in its own colours (user rule 2026-12-06: EIC light blue or blue, MMO red or Frost World MMO's red-orange, VRU
    // green or yellow-green). The user's picks the same day: Boss A of all three = the asteroid ring (113 red for MMO, 114 green for VRU,
    // 114 light blue for EIC) with the company's homebase in the middle; Boss B of all three = the giant rock under a sun (135, the old Big
    // Boss picture) in red-orange / blue / green. 135 is the client's own 2-BL picture: used anyway, recoloured, because the user chose it.
    // Boss A from 2-3 / 1-3 / 3-3, Boss B from 2-4 / 1-4 / 3-4.
    new("boss_eic_a",      504, 114, "light blue asteroid ring, the EIC homebase in the middle", Map: new[] { "01040a", "0a2a4a", "2a7ab8", "8ad0f5", "f0fbff" }, MapMix: 0.85, Bright: 0.82,
        Gamma: 1.12, Base: "2", BaseX: 0.51, BaseY: 0.51),
    new("boss_eic_b",      112, 135, "blue: a giant rock under a sun, sea mines and asteroids", Map: new[] { "000208", "06183a", "1a4f9a", "5aa6ec", "eaf6ff" }, MapMix: 0.9, Bright: 1.05),
    new("boss_mmo_a",      466, 113, "red asteroid ring, the MMO homebase in the middle", Bright: 1.0, Base: "1", BaseX: 0.48, BaseY: 0.51),
    new("boss_mmo_b",      224, 135, "red-orange: a giant rock under a sun, sea mines and asteroids", Map: new[] { "040000", "3a0602", "a02a08", "f07a18", "ffe8b0" }, MapMix: 0.9, Bright: 1.05),
    new("boss_vru_a",      471, 114, "green asteroid ring, the VRU homebase in the middle", Bright: 1.0, Base: "3", BaseX: 0.51, BaseY: 0.51),
    new("boss_vru_b",       31, 135, "green: a giant rock under a sun, sea mines and asteroids", Map: new[] { "000401", "04260c", "137a32", "62e48a", "eaffef" }, MapMix: 0.9, Bright: 0.88),
    // Frost World: the crystal citadel (light blue / red-orange / green), Dark Frost: the crystal field (blue / dark red / dark green)
    new("frost_world_eic", 420, 229, "light blue crystal citadel", Bright: 1.05),
    new("dark_frost_eic",  421, 226, "blue crystal field", Hue: 6, Sat: 1.1, Bright: 0.85, Gamma: 1.12),
    new("frost_world_mmo", 472, 228, "red-orange crystal citadel", Hue: 12, Sat: 1.35, Bright: 1.05, Mirror: true),
    new("dark_frost_mmo",  467, 225, "dark red crystal field", Hue: -4, Bright: 0.8, Gamma: 1.15, Mirror: true),
    new("frost_world_vru", 505, 230, "green crystal citadel (darker since 2026-12-06: \"too bright\")", Sat: 0.92, Bright: 0.62, Gamma: 1.3),
    new("dark_frost_vru",  506, 227, "dark green crystal field", Hue: -48, Sat: 1.05, Bright: 0.78, Gamma: 1.15),
    // the way up from 1-5 / 2-5 / 3-5
    new("big_boss",        501, 130, "red-orange-dark: a black hole portal under lightning (Zeta gate style)", Map: new[] { "040000", "3a0602", "a02a08", "f07a18", "ffe8b0" }, MapMix: 0.9, Bright: 1.3,
        Gamma: 0.85, Crop: new[] { 0.06, 0.10, 0.94, 0.98 }),
    new("proxima",         502,  62, "red-dark: two planets joined by red lightning", Map: new[] { "050000", "300404", "8a1410", "e0583a", "ffe0d0" }, MapMix: 0.8, Bright: 0.95),
    new("infernal",        503, 301, "orange-dark: burning dust, sun, planet, wrecks", Sat: 1.1, Bright: 0.95, Gamma: 1.05),
    // 7-1 ... 7-3 (from 4-4): purple and black with planets
    new("map_7_1",         422, 199, "purple nebula arc with planets", Hue: 8, Sat: 1.05, Bright: 1.05),
    new("map_7_2",         423,  95, "purple nebula with a planet", Hue: 18, Sat: 1.15, Bright: 1.05, Mirror: true),
    new("map_7_3",         424, 132, "purple: black hole, lightning and asteroids", Sat: 1.05, Bright: 1.1),
};

string root = AppContext.BaseDirectory;
while (root != null && !Directory.Exists(Path.Combine(root, "server", "data")))
    root = Path.GetDirectoryName(root);
string outDir = args.FirstOrDefault(a => a.StartsWith("--out="))?.Substring(6) ?? Path.Combine(root ?? ".", "server", "data", "backgrounds");
string art = args.FirstOrDefault(a => a.StartsWith("--art="))?.Substring(6)
    ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Desktop", "offline games", "DarkDominionOffline",
                    "html5_mirror", "html5", "assets", "map_backgrounds", "high");
if (!Directory.Exists(art))
{
    Console.Error.WriteLine("the painted map backgrounds (high_background_<n>.png) were not found: " + art + "\nname their folder with --art=<folder>");
    return 1;
}
// the companies' homebases (assets/base/factionId<n>_homebase.png: 1 MMO, 2 EIC, 3 VRU) next to the art folder, or --bases=<folder>
string bases = args.FirstOrDefault(a => a.StartsWith("--bases="))?.Substring(8) ?? Path.GetFullPath(Path.Combine(art, "..", "..", "base"));
var only = args.Where(a => !a.StartsWith("--")).ToArray();
Directory.CreateDirectory(outDir);
foreach (var m in maps.Where(m => only.Length == 0 || only.Contains(m.File) || only.Contains(m.Id.ToString())))
{
    var t = DateTime.Now;
    string src = Path.Combine(art, $"high_background_{m.Art}.png");
    if (!File.Exists(src))
    {
        Console.Error.WriteLine($"{m.File}: {src} is missing");
        continue;
    }
    string basePng = m.Base == null ? null : Path.Combine(bases, $"factionId{m.Base}_homebase.png");
    if (basePng != null && !File.Exists(basePng))
    {
        Console.Error.WriteLine($"{m.File}: {basePng} is missing");
        continue;
    }
    var px = Draw(m, src, basePng);
    Save(px, Path.Combine(outDir, m.File + ".jpg"));
    SaveHex(px, Path.Combine(outDir, "hex_" + m.File + ".png"), Accent(px));
    Console.WriteLine($"{m.Id,4} {m.File}.jpg  <- high_background_{m.Art}.png ({m.Theme})  {(DateTime.Now - t).TotalSeconds:0.0} s");
}
return 0;

// the art (its Crop part, if given) scaled to W x H (mirrored if asked), graded, the homebase drawn in (if any), sharpened
static int[] Draw(Look m, string src, string basePng)
{
    using var img = Image.FromFile(src);
    using var bmp = new Bitmap(W, H, PixelFormat.Format32bppRgb);
    using (var g = Graphics.FromImage(bmp))
    {
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.CompositingQuality = CompositingQuality.HighQuality;
        using var wrap = new ImageAttributes();
        wrap.SetWrapMode(WrapMode.TileFlipXY);              // no dark seam at the edges from the filter reading outside the picture
        var c = m.Crop ?? new[] { 0.0, 0.0, 1.0, 1.0 };       // a sparse picture's empty edges cut off (same proportions as the whole)
        var part = new Rectangle((int)(c[0] * img.Width), (int)(c[1] * img.Height), (int)((c[2] - c[0]) * img.Width), (int)((c[3] - c[1]) * img.Height));
        var dst = m.Mirror ? new[] { new Point(W, 0), new Point(0, 0), new Point(W, H) } : new[] { new Point(0, 0), new Point(W, 0), new Point(0, H) };
        g.DrawImage(img, dst, part, GraphicsUnit.Pixel, wrap);
    }
    var px = new int[W * H];
    var data = bmp.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
    for (int y = 0; y < H; y++)
        Marshal.Copy(data.Scan0 + y * data.Stride, px, y * W, W);
    bmp.UnlockBits(data);

    var map = m.Map?.Select(Hex).ToArray();
    Parallel.For(0, H, y =>
    {
        for (int x = 0; x < W; x++)
        {
            int p = px[y * W + x];
            double r = ((p >> 16) & 255) / 255.0, gr = ((p >> 8) & 255) / 255.0, b = (p & 255) / 255.0;
            if (m.Hue != 0 || m.Sat != 1)
            {
                ToHsv(r, gr, b, out double h, out double s, out double v);
                h = (h + m.Hue + 360) % 360;
                s = Math.Clamp(s * m.Sat, 0, 1);
                FromHsv(h, s, v, out r, out gr, out b);
            }
            if (map != null)
            {
                // gradient map: the picture's brightness through the colours asked for (keeps every shape, takes the map's colour)
                double lum = 0.2126 * r + 0.7152 * gr + 0.0722 * b;
                var c = Gradient(map, Math.Clamp(Math.Pow(lum, 0.85) * 1.1, 0, 1));
                r += (c.r - r) * m.MapMix;
                gr += (c.g - gr) * m.MapMix;
                b += (c.b - b) * m.MapMix;
            }
            r = Math.Pow(Math.Clamp(r * m.Bright, 0, 1), m.Gamma);
            gr = Math.Pow(Math.Clamp(gr * m.Bright, 0, 1), m.Gamma);
            b = Math.Pow(Math.Clamp(b * m.Bright, 0, 1), m.Gamma);
            px[y * W + x] = Pack(r, gr, b);
        }
    });
    if (basePng != null)
        DrawBase(px, m, basePng);
    return Sharpen(px, 0.45);
}

// A company's homebase in the middle of a boss arena (user requests 2026-12-06 "добавь eic и mmo в центре как у vru" and, with an example
// picture, "что бы база была как бы в туманности"): the sprite's opaque part scaled to BaseSize of the picture's width at (BaseX, BaseY),
// inside the nebula rather than on it: the hull takes the nebula's colour and is darker than it, the nebula's own light (the picture
// blurred) lies over it as haze, a faint darkening around it instead of a hard shadow.
static void DrawBase(int[] px, Look m, string basePng)
{
    using var sprite = new Bitmap(basePng);
    // the opaque part of the sprite (the PNG has wide transparent margins)
    int x0 = sprite.Width, y0 = sprite.Height, x1 = -1, y1 = -1;
    var sd = sprite.LockBits(new Rectangle(0, 0, sprite.Width, sprite.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    var raw = new int[sprite.Width * sprite.Height];
    for (int y = 0; y < sprite.Height; y++)
        Marshal.Copy(sd.Scan0 + y * sd.Stride, raw, y * sprite.Width, sprite.Width);
    sprite.UnlockBits(sd);
    for (int y = 0; y < sprite.Height; y++)
        for (int x = 0; x < sprite.Width; x++)
            if (((raw[y * sprite.Width + x] >> 24) & 255) > 12)
            {
                x0 = Math.Min(x0, x); x1 = Math.Max(x1, x); y0 = Math.Min(y0, y); y1 = Math.Max(y1, y);
            }
    if (x1 < 0)
        return;
    int tw = (int)(W * m.BaseSize), th = (int)Math.Round(tw * (double)(y1 - y0 + 1) / (x1 - x0 + 1));
    using var small = new Bitmap(tw, th, PixelFormat.Format32bppArgb);
    using (var g = Graphics.FromImage(small))
    {
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.CompositingMode = CompositingMode.SourceCopy;
        g.DrawImage(sprite, new Rectangle(0, 0, tw, th), new Rectangle(x0, y0, x1 - x0 + 1, y1 - y0 + 1), GraphicsUnit.Pixel);
    }
    var spx = new int[tw * th];
    var ld = small.LockBits(new Rectangle(0, 0, tw, th), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    for (int y = 0; y < th; y++)
        Marshal.Copy(ld.Scan0 + y * ld.Stride, spx, y * tw, tw);
    small.UnlockBits(ld);

    int pad = tw / 5, pw = tw + 2 * pad, ph = th + 2 * pad;
    var alpha = new double[pw * ph];
    for (int y = 0; y < th; y++)
        for (int x = 0; x < tw; x++)
            alpha[(y + pad) * pw + x + pad] = ((spx[y * tw + x] >> 24) & 255) / 255.0;
    var dark = Blur(alpha, pw, ph, Math.Max(3, tw / 14));               // a faint darkening around the hull (no hard shadow in a nebula)
    int ox = (int)(m.BaseX * W) - tw / 2 - pad, oy = (int)(m.BaseY * H) - th / 2 - pad;

    // the nebula under and around the base, blurred: its colour tints the hull and its light lies over the hull as haze
    var fr = new double[pw * ph]; var fg = new double[pw * ph]; var fb = new double[pw * ph];
    for (int y = 0; y < ph; y++)
        for (int x = 0; x < pw; x++)
        {
            int xx = Math.Clamp(ox + x, 0, W - 1), yy = Math.Clamp(oy + y, 0, H - 1), p = px[yy * W + xx];
            fr[y * pw + x] = ((p >> 16) & 255) / 255.0; fg[y * pw + x] = ((p >> 8) & 255) / 255.0; fb[y * pw + x] = (p & 255) / 255.0;
        }
    int fogRadius = Math.Max(4, tw / 16);
    fr = Blur(fr, pw, ph, fogRadius); fg = Blur(fg, pw, ph, fogRadius); fb = Blur(fb, pw, ph, fogRadius);
    // every hull as dark against its nebula as in the user's example (VRU's light hull looked washed out): the hull's mean brightness
    // scaled to 0.35 of the nebula's around it (the dark MMO and EIC hulls are about that; at most x1.15 lighter)
    double hullSum = 0, fogSum = 0, wSum = 0;
    for (int y = 0; y < th; y++)
        for (int x = 0; x < tw; x++)
        {
            int q = spx[y * tw + x];
            double a = ((q >> 24) & 255) / 255.0;
            if (a <= 0.5)
                continue;
            int i = (y + pad) * pw + x + pad;
            hullSum += 0.2126 * ((q >> 16) & 255) / 255.0 + 0.7152 * ((q >> 8) & 255) / 255.0 + 0.0722 * (q & 255) / 255.0;
            fogSum += 0.2126 * fr[i] + 0.7152 * fg[i] + 0.0722 * fb[i];
            wSum++;
        }
    double level = wSum == 0 || hullSum <= 0 ? 1 : Math.Clamp(0.35 * fogSum / hullSum, 0.3, 1.15);
    // the haze as in the example (45 % of the nebula's light), less over a brighter nebula (the green ring's middle)
    double fogLum = wSum == 0 ? 0.38 : fogSum / wSum, haze = 0.45 * Math.Min(1, 0.38 / Math.Max(0.05, fogLum));
    Console.WriteLine($"     base {Path.GetFileName(basePng)}: hull {(wSum == 0 ? 0 : hullSum / wSum):0.00}, nebula {fogLum:0.00}, level {level:0.00}, haze {haze:0.00}");

    for (int y = 0; y < ph; y++)
    {
        int yy = oy + y;
        if (yy < 0 || yy >= H)
            continue;
        for (int x = 0; x < pw; x++)
        {
            int xx = ox + x;
            if (xx < 0 || xx >= W)
                continue;
            int p = px[yy * W + xx];
            double r = ((p >> 16) & 255) / 255.0, g = ((p >> 8) & 255) / 255.0, b = (p & 255) / 255.0;
            double d = dark[y * pw + x] * 0.28;
            r *= 1 - d; g *= 1 - d; b *= 1 - d;
            int sxp = x - pad, syp = y - pad;
            if (sxp >= 0 && syp >= 0 && sxp < tw && syp < th)
            {
                int q = spx[syp * tw + sxp];
                double a = ((q >> 24) & 255) / 255.0;
                if (a > 0)
                {
                    double cr = ((q >> 16) & 255) / 255.0, cg = ((q >> 8) & 255) / 255.0, cb = (q & 255) / 255.0;
                    int i = y * pw + x;
                    // the nebula's hue at this point (brightest channel = 1) and its light
                    double nr = fr[i], ng = fg[i], nb = fb[i], top = Math.Max(1e-3, Math.Max(nr, Math.Max(ng, nb)));
                    cr *= level; cg *= level; cb *= level;
                    double lum = 0.2126 * cr + 0.7152 * cg + 0.0722 * cb;
                    // the hull in the nebula's colour (55 %)
                    cr += (lum * nr / top * 1.5 - cr) * 0.55; cg += (lum * ng / top * 1.5 - cg) * 0.55; cb += (lum * nb / top * 1.5 - cb) * 0.55;
                    // haze: the nebula's blurred light over the hull (screen blend)
                    cr = 1 - (1 - cr) * (1 - nr * haze); cg = 1 - (1 - cg) * (1 - ng * haze); cb = 1 - (1 - cb) * (1 - nb * haze);
                    a *= 0.92;                                               // the nebula's texture shows through a little
                    r += (cr - r) * a; g += (cg - g) * a; b += (cb - b) * a;
                }
            }
            px[yy * W + xx] = Pack(r, g, b);
        }
    }
}

// three box blurs ~ a Gaussian of about this radius
static double[] Blur(double[] a, int w, int h, int radius)
{
    var cur = (double[])a.Clone();
    var tmp = new double[a.Length];
    for (int pass = 0; pass < 3; pass++)
    {
        for (int y = 0; y < h; y++)                                   // horizontal
        {
            double sum = 0;
            int n = 0;
            for (int x = -radius; x < w + radius; x++)
            {
                int add = x + radius, del = x - radius - 1;
                if (add >= 0 && add < w) { sum += cur[y * w + add]; n++; }
                if (del >= 0 && del < w) { sum -= cur[y * w + del]; n--; }
                if (x >= 0 && x < w)
                    tmp[y * w + x] = n > 0 ? sum / (2 * radius + 1) : 0;
            }
        }
        for (int x = 0; x < w; x++)                                   // vertical
        {
            double sum = 0;
            int n = 0;
            for (int y = -radius; y < h + radius; y++)
            {
                int add = y + radius, del = y - radius - 1;
                if (add >= 0 && add < h) { sum += tmp[add * w + x]; n++; }
                if (del >= 0 && del < h) { sum -= tmp[del * w + x]; n--; }
                if (y >= 0 && y < h)
                    cur[y * w + x] = n > 0 ? sum / (2 * radius + 1) : 0;
            }
        }
    }
    return cur;
}

// unsharp mask (3x3 blur): the scaling from 1589 to 2048 pixels softens the painting a little
static int[] Sharpen(int[] px, double amount)
{
    var o = new int[px.Length];
    Parallel.For(0, H, y =>
    {
        for (int x = 0; x < W; x++)
        {
            int p = px[y * W + x];
            if (x == 0 || y == 0 || x == W - 1 || y == H - 1)
            {
                o[y * W + x] = p;
                continue;
            }
            double[] sum = new double[3];
            for (int dy = -1; dy <= 1; dy++)
                for (int dx = -1; dx <= 1; dx++)
                {
                    int q = px[(y + dy) * W + x + dx];
                    double w = (dx == 0 ? 2 : 1) * (dy == 0 ? 2 : 1);
                    sum[0] += ((q >> 16) & 255) * w;
                    sum[1] += ((q >> 8) & 255) * w;
                    sum[2] += (q & 255) * w;
                }
            double r = (p >> 16) & 255, g = (p >> 8) & 255, b = p & 255;
            r += (r - sum[0] / 16) * amount;
            g += (g - sum[1] / 16) * amount;
            b += (b - sum[2] / 16) * amount;
            o[y * W + x] = Pack(r / 255, g / 255, b / 255);
        }
    });
    return o;
}

// the hexagon's border colour: the picture's most saturated bright colour, made light
static (double r, double g, double b) Accent(int[] px)
{
    double sr = 0, sg = 0, sb = 0, sw = 0;
    for (int i = 0; i < px.Length; i += 7)
    {
        int p = px[i];
        double r = ((p >> 16) & 255) / 255.0, g = ((p >> 8) & 255) / 255.0, b = (p & 255) / 255.0;
        double mx = Math.Max(r, Math.Max(g, b)), mn = Math.Min(r, Math.Min(g, b));
        double w = (mx - mn) * mx * mx;
        sr += r * w; sg += g * w; sb += b * w; sw += w;
    }
    if (sw <= 0)
        return (0.8, 0.85, 1.0);
    var c = (r: sr / sw, g: sg / sw, b: sb / sw);
    double top = Math.Max(c.r, Math.Max(c.g, c.b));
    c = (c.r / top, c.g / top, c.b / top);
    return Mix(c, (1.0, 1.0, 1.0), 0.35);
}

static void Save(int[] px, string path)
{
    using var bmp = new Bitmap(W, H, PixelFormat.Format32bppRgb);
    var data = bmp.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.WriteOnly, PixelFormat.Format32bppRgb);
    for (int y = 0; y < H; y++)
        Marshal.Copy(px, y * W, data.Scan0 + y * data.Stride, W);
    bmp.UnlockBits(data);
    var jpeg = ImageCodecInfo.GetImageEncoders().First(c => c.FormatID == ImageFormat.Jpeg.Guid);
    using var ps = new EncoderParameters(1);
    ps.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 93L);
    bmp.Save(path, jpeg, ps);
}

// The map's hexagon on the galaxy map window (plugin SpaceMap.cs): the middle of the picture in a flat-topped hexagon (like the client's 60x54 map
// hexes), a thin border in the map's accent colour, transparent outside. Twice the drawn size for sharpness.
static void SaveHex(int[] px, string path, (double r, double g, double b) border)
{
    const int HW = 120, HH = 108;
    int cropW = H * HW / HH, x0 = (W - cropW) / 2;
    double step = (double)H / HH;
    using var bmp = new Bitmap(HW, HH, PixelFormat.Format32bppArgb);
    for (int y = 0; y < HH; y++)
        for (int x = 0; x < HW; x++)
        {
            // distance inside the hexagon edge (pixels): vertical edges top/bottom, slanted ones left/right
            double cx = x + 0.5 - HW / 2.0, cy = y + 0.5 - HH / 2.0;
            double dTop = HH / 2.0 - Math.Abs(cy);
            double slope = (HW / 4.0) / (HH / 2.0);
            double dSide = (HW / 2.0 - Math.Abs(cx) - Math.Abs(cy) * slope) / Math.Sqrt(1 + slope * slope);
            double d = Math.Min(dTop, dSide);
            if (d <= 0)
            {
                bmp.SetPixel(x, y, Color.FromArgb(0, 0, 0, 0));
                continue;
            }
            // box average of the picture under this pixel
            double r = 0, g = 0, b = 0;
            int n = 0, sx0 = x0 + (int)(x * step), sy0 = (int)(y * step);
            for (int yy = sy0; yy < Math.Min(H, sy0 + (int)step); yy += 2)
                for (int xx = sx0; xx < Math.Min(W, sx0 + (int)step); xx += 2)
                {
                    int p = px[yy * W + xx];
                    r += (p >> 16) & 255; g += (p >> 8) & 255; b += p & 255; n++;
                }
            r /= n * 255.0; g /= n * 255.0; b /= n * 255.0;
            // the hexagon is small: lift the dark parts so the picture reads on the galaxy map
            r = Math.Pow(r, 0.8); g = Math.Pow(g, 0.8); b = Math.Pow(b, 0.8);
            double edge = Smooth(3.5, 1.5, d);                          // border band 2-3 px
            (r, g, b) = Mix((r, g, b), border, edge * 0.85);
            double alpha = Math.Clamp(d, 0, 1);                         // antialiased outline
            bmp.SetPixel(x, y, Color.FromArgb((int)(alpha * 255), Math.Clamp((int)(r * 255), 0, 255), Math.Clamp((int)(g * 255), 0, 255),
                                              Math.Clamp((int)(b * 255), 0, 255)));
        }
    bmp.Save(path, ImageFormat.Png);
}

static void ToHsv(double r, double g, double b, out double h, out double s, out double v)
{
    double mx = Math.Max(r, Math.Max(g, b)), mn = Math.Min(r, Math.Min(g, b)), d = mx - mn;
    v = mx;
    s = mx <= 0 ? 0 : d / mx;
    if (d <= 1e-9)
        h = 0;
    else if (mx == r)
        h = 60 * (((g - b) / d + 6) % 6);
    else if (mx == g)
        h = 60 * ((b - r) / d + 2);
    else
        h = 60 * ((r - g) / d + 4);
}

static void FromHsv(double h, double s, double v, out double r, out double g, out double b)
{
    double c = v * s, x = c * (1 - Math.Abs(h / 60 % 2 - 1)), m = v - c;
    (r, g, b) = h switch
    {
        < 60 => (c, x, 0.0),
        < 120 => (x, c, 0.0),
        < 180 => (0.0, c, x),
        < 240 => (0.0, x, c),
        < 300 => (x, 0.0, c),
        _ => (c, 0.0, x),
    };
    r += m; g += m; b += m;
}

static double Smooth(double a, double b, double x)
{
    double t = Math.Clamp((x - a) / (b - a), 0, 1);
    return t * t * (3 - 2 * t);
}

static (double r, double g, double b) Gradient((double r, double g, double b)[] pal, double t)
{
    double f = t * (pal.Length - 1);
    int i = Math.Min(pal.Length - 2, (int)f);
    return Mix(pal[i], pal[i + 1], f - i);
}

static (double r, double g, double b) Mix((double r, double g, double b) a, (double r, double g, double b) b, double t) =>
    (a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t);

static (double r, double g, double b) Hex(string s) =>
    (Convert.ToInt32(s[..2], 16) / 255.0, Convert.ToInt32(s[2..4], 16) / 255.0, Convert.ToInt32(s[4..], 16) / 255.0);

static int Pack(double r, double g, double b) =>
    (Math.Clamp((int)(r * 255 + 0.5), 0, 255) << 16) | (Math.Clamp((int)(g * 255 + 0.5), 0, 255) << 8) | Math.Clamp((int)(b * 255 + 0.5), 0, 255);

// Art = the number of the painted background (high_background_<Art>.png); Hue in degrees, Sat / Bright multipliers, Gamma > 1 darkens the
// middle tones (< 1 lifts them); Map = a gradient (dark -> bright) the picture's brightness is coloured with, MapMix how much of it; Mirror
// flips left-right; Crop = the part of the art used (x0, y0, x1, y1 as parts of its width / height; keep the proportions).
// Base = a company's homebase drawn in ("1" MMO, "2" EIC, "3" VRU), BaseSize its width as a part of the picture's, BaseX / BaseY its
// middle as parts of the picture's width / height.
record Look(string File, int Id, int Art, string Theme, double Hue = 0, double Sat = 1, double Bright = 1, double Gamma = 1,
            string[] Map = null, double MapMix = 0, bool Mirror = false, double[] Crop = null,
            string Base = null, double BaseSize = 0.16, double BaseX = 0.5, double BaseY = 0.5);
