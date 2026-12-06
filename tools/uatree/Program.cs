// Dumps prefab hierarchies from a UnityFS bundle with type trees: uatree <bundle> <UnityPlayer.dll> <out.txt> <RootName> [RootName...]
// Each node: name (active), RectTransform anchors/pos/size/pivot, components (Image sprite/type, TMP text, layout groups, ...),
// the ReferenceCollector key that names it.
using System.Text;

static uint BE32(byte[] b, ref int o) { uint v = (uint)(b[o] << 24 | b[o + 1] << 16 | b[o + 2] << 8 | b[o + 3]); o += 4; return v; }
static ushort BE16(byte[] b, ref int o) { ushort v = (ushort)(b[o] << 8 | b[o + 1]); o += 2; return v; }
static long BE64(byte[] b, ref int o) { long v = ((long)BE32(b, ref o) << 32) | BE32(b, ref o); return v; }
static string CStr(byte[] b, ref int o) { int s = o; while (b[o] != 0) o++; var r = Encoding.UTF8.GetString(b, s, o - s); o++; return r; }

static byte[] Lz4(byte[] src, int srcOff, int srcLen, int dstLen)
{
    var dst = new byte[dstLen];
    int s = srcOff, end = srcOff + srcLen, d = 0;
    while (s < end)
    {
        int token = src[s++];
        int lit = token >> 4;
        if (lit == 15) { int x; do { x = src[s++]; lit += x; } while (x == 255); }
        Buffer.BlockCopy(src, s, dst, d, lit); s += lit; d += lit;
        if (s >= end) break;
        int off = src[s] | src[s + 1] << 8; s += 2;
        int len = token & 15;
        if (len == 15) { int x; do { x = src[s++]; len += x; } while (x == 255); }
        len += 4;
        int from = d - off;
        for (int i = 0; i < len; i++) dst[d++] = dst[from + i];
    }
    return dst;
}

// ---------------------------------------------------------------- the bundle: the first node (the serialized file)
var f = File.ReadAllBytes(args[0]);
int p = 0;
CStr(f, ref p); uint ver = BE32(f, ref p); CStr(f, ref p); CStr(f, ref p);
BE64(f, ref p);
uint cBI = BE32(f, ref p), uBI = BE32(f, ref p), flags = BE32(f, ref p);
if (ver >= 7) p = (p + 15) & ~15;
int biOff = (flags & 0x80) != 0 ? f.Length - (int)cBI : p;
byte[] bi = (flags & 0x3f) switch { 0 => f[biOff..(biOff + (int)uBI)], _ => Lz4(f, biOff, (int)cBI, (int)uBI) };
int dataOff = (flags & 0x80) != 0 ? p : biOff + (int)cBI;
if ((flags & 0x200) != 0) dataOff = (dataOff + 15) & ~15;
int q = 16;
int nBlocks = (int)BE32(bi, ref q);
var blocks = new List<(uint u, uint c, ushort fl)>();
for (int i = 0; i < nBlocks; i++) blocks.Add((BE32(bi, ref q), BE32(bi, ref q), BE16(bi, ref q)));
int nNodes = (int)BE32(bi, ref q);
var nodes = new List<(long off, long size, uint fl, string path)>();
for (int i = 0; i < nNodes; i++) nodes.Add((BE64(bi, ref q), BE64(bi, ref q), BE32(bi, ref q), CStr(bi, ref q)));
var node0 = nodes[0];
var sf = new byte[node0.size];
{
    long w = 0; int r = dataOff;
    foreach (var b in blocks)
    {
        if (w >= node0.off + node0.size) break;
        byte[] u = (b.fl & 0x3f) == 0 ? f[r..(r + (int)b.c)] : Lz4(f, r, (int)b.c, (int)b.u);
        long s0 = Math.Max(w, node0.off), s1 = Math.Min(w + u.Length, node0.off + node0.size);
        if (s1 > s0) Buffer.BlockCopy(u, (int)(s0 - w), sf, (int)(s0 - node0.off), (int)(s1 - s0));
        w += u.Length; r += (int)b.c;
    }
}
var bundle = f;

// ---------------------------------------------------------------- Unity's common strings (from the player)
var common = new Dictionary<uint, string>();
{
    var up = File.ReadAllBytes(args[1]);
    var pat = Encoding.ASCII.GetBytes("AABB\0AnimationClip\0");
    int at = -1;
    for (int i = 0; i + pat.Length < up.Length && at < 0; i++)
    {
        if (up[i] != pat[0]) continue;
        bool eq = true;
        for (int k = 1; k < pat.Length && eq; k++) eq = up[i + k] == pat[k];
        if (eq) at = i;
    }
    uint off = 0;
    int c = at;
    while (up[c] != 0)
    {
        int s = c;
        while (up[c] != 0) c++;
        common[off] = Encoding.ASCII.GetString(up, s, c - s);
        off += (uint)(c - s + 1);
        c++;
    }
}

// ---------------------------------------------------------------- the serialized file
p = 0;
uint metaSize = BE32(sf, ref p); BE32(sf, ref p); uint sver = BE32(sf, ref p); long dataOffset = BE32(sf, ref p);
byte endian = 0;
if (sver >= 9) { endian = sf[p]; p += 4; }
if (sver >= 22) { metaSize = BE32(sf, ref p); BE64(sf, ref p); dataOffset = BE64(sf, ref p); p += 8; }
var rd = new Rd(sf, p, endian != 0);
string unityVer = rd.CStr(); rd.I32(); bool typeTree = rd.U8() != 0;
Console.WriteLine($"serialized file v{sver} unity {unityVer} type trees {typeTree}");
int typeCount = rd.I32();
var types = new List<SType>();
for (int i = 0; i < typeCount; i++) types.Add(ReadType(rd, sver, typeTree, false, common));
int objCount = rd.I32();
var objs = new Dictionary<long, Obj>();
for (int i = 0; i < objCount; i++)
{
    rd.Align();
    long pid = rd.I64();
    long start = (sver >= 22 ? rd.I64() : rd.U32()) + dataOffset;
    uint size = rd.U32();
    int tid = rd.I32();
    objs[pid] = new Obj { Pid = pid, Start = start, Size = size, Type = types[tid] };
}
Console.WriteLine($"{typeCount} types, {objCount} objects");

var cache = new Dictionary<long, Dictionary<string, object>>();
Dictionary<string, object> Get(long pid)
{
    if (pid == 0 || !objs.TryGetValue(pid, out var o)) return null;
    if (cache.TryGetValue(pid, out var v)) return v;
    var r = new Rd(sf, (int)o.Start, endian != 0);
    int i = 0;
    try { v = ReadValue(o.Type.Nodes, r, ref i, (int)o.Start) as Dictionary<string, object>; }
    catch (Exception e) { v = new Dictionary<string, object> { ["_error"] = e.Message }; }
    cache[pid] = v;
    return v;
}
long Pid(object pptr) => pptr is Dictionary<string, object> d && d.TryGetValue("m_PathID", out var x) && d.TryGetValue("m_FileID", out var fid) && Convert.ToInt32(fid) == 0 ? Convert.ToInt64(x) : 0;
string S(Dictionary<string, object> d, string k) => d != null && d.TryGetValue(k, out var v) ? v?.ToString() : null;
string V2(object o) => o is Dictionary<string, object> d ? $"({F(d["x"])},{F(d["y"])})" : "?";
string F(object x) => Convert.ToDouble(x).ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);

if (args[3] == "--list")
{
    // uatree <bundle> <UnityPlayer.dll> <out.txt> --list [part]: every sprite (name, size, atlas or texture), the names containing part
    // (case-insensitive) when given; finds a picture whose prefab reference is external ('ext') in another bundle
    var lines = new List<string>();
    string part = args.Length > 4 ? args[4].ToLowerInvariant() : null;
    foreach (var o in objs.Values)
    {
        if (o.Type.ClassId != 213) continue;
        var s = Get(o.Pid);
        string n = S(s, "m_Name");
        if (part != null && !n.ToLowerInvariant().Contains(part)) continue;
        var r = (Dictionary<string, object>)s["m_Rect"];
        long atl = Pid(s["m_SpriteAtlas"]);
        string an = atl != 0 && objs.ContainsKey(atl) ? S(Get(atl), "m_Name") : "-";
        long tx = Pid(((Dictionary<string, object>)s["m_RD"])["texture"]);
        string tn = "-";
        if (tx != 0 && objs.ContainsKey(tx))
        {
            var t = Get(tx);
            tn = $"{S(t, "m_Name")} format {t["m_TextureFormat"]}";
        }
        lines.Add($"{n}\t{F(r["width"])}x{F(r["height"])}\tatlas {an}\ttexture {tn}");
    }
    lines.Sort(StringComparer.OrdinalIgnoreCase);
    File.WriteAllLines(args[2], lines);
    Console.WriteLine($"  {lines.Count} sprites -> {args[2]}");
    return;
}
if (args[3] == "--sprite")
{
    // uatree <bundle> <UnityPlayer.dll> <out.png> --sprite <name>: the sprite's pixels (its rectangle of the texture or atlas page)
    foreach (var o in objs.Values)
    {
        if (o.Type.ClassId != 213) continue;
        var s = Get(o.Pid);
        if (S(s, "m_Name") != args[4]) continue;
        var rd2 = s["m_RD"] as Dictionary<string, object>;
        long tex = Pid(rd2["texture"]);
        var rect = rd2["textureRect"] as Dictionary<string, object>;
        Console.WriteLine($"sprite {args[4]}: rect {F(((Dictionary<string, object>)s["m_Rect"])["width"])}x{F(((Dictionary<string, object>)s["m_Rect"])["height"])} border {string.Join(",", ((Dictionary<string, object>)s["m_Border"]).Values.Select(F))} texture {tex} atlas {Pid(s["m_SpriteAtlas"])} textureRect x{F(rect["x"])} y{F(rect["y"])} w{F(rect["width"])} h{F(rect["height"])}");
        if (tex == 0 && Pid(s["m_SpriteAtlas"]) != 0)
        {
            var atlas = Get(Pid(s["m_SpriteAtlas"]));
            var key = s["m_RenderDataKey"] as Dictionary<string, object>;
            foreach (var it in (List<object>)atlas["m_RenderDataMap"])
            {
                var kv = (Dictionary<string, object>)it;
                var k1 = (Dictionary<string, object>)kv["first"];
                if (k1["first"].ToString() != key["first"].ToString() || k1["second"].ToString() != key["second"].ToString()) continue;
                var data = (Dictionary<string, object>)kv["second"];
                tex = Pid(data["texture"]);
                rect = (Dictionary<string, object>)data["textureRect"];
                Console.WriteLine($"  atlas page {tex} rect x{F(rect["x"])} y{F(rect["y"])} w{F(rect["width"])} h{F(rect["height"])}");
            }
        }
        var t = Get(tex);
        int w = Convert.ToInt32(t["m_Width"]), h = Convert.ToInt32(t["m_Height"]), fmt = Convert.ToInt32(t["m_TextureFormat"]);
        var sd = t["m_StreamData"] as Dictionary<string, object>;
        long off = Convert.ToInt64(sd["offset"]); long size = Convert.ToInt64(sd["size"]);
        Console.WriteLine($"  texture '{S(t, "m_Name")}' {w}x{h} format {fmt} stream {off}+{size} '{sd["path"]}' inline {((byte[])t["image data"]).Length}");
        byte[] raw = size > 0 ? Range(nodes[1].off + off, size) : (byte[])t["image data"];
        var px = Decode(raw, w, h, fmt);
        if (px == null) { Console.WriteLine("  format not decoded"); return; }
        int rx = (int)Math.Round(Convert.ToDouble(rect["x"])), ry = (int)Math.Round(Convert.ToDouble(rect["y"]));
        int rw = (int)Math.Round(Convert.ToDouble(rect["width"])), rh = (int)Math.Round(Convert.ToDouble(rect["height"]));
        var cut = new byte[rw * rh * 4];
        for (int y = 0; y < rh; y++)          // texture rows bottom-up -> PNG rows top-down
            Buffer.BlockCopy(px, ((ry + rh - 1 - y) * w + rx) * 4, cut, y * rw * 4, rw * 4);
        Png(args[2], cut, rw, rh, 6);
        Console.WriteLine($"  written {args[2]} ({rw}x{rh}, shown x6)");
        // the rows' brightness (top-down): where the lines are
        for (int y = 0; y < rh; y++)
        {
            double sum = 0, al = 0;
            for (int x = 0; x < rw; x++) { int i = (y * rw + x) * 4; sum += (cut[i] + cut[i + 1] + cut[i + 2]) / 3.0 * cut[i + 3] / 255.0; al += cut[i + 3]; }
            int mid = (y * rw + rw / 2) * 4;
            Console.WriteLine($"  row {y,2}: mean lum {sum / rw,6:0.0} alpha {al / rw,5:0} mid rgba({cut[mid]},{cut[mid + 1]},{cut[mid + 2]},{cut[mid + 3]})");
        }
        return;
    }
    Console.WriteLine("no sprite " + args[4]);
    return;
}

byte[] Range(long start, long len)
{
    var res = new byte[len];
    long w = 0; int r = dataOff;
    foreach (var b in blocks)
    {
        if (w >= start + len) break;
        if (w + b.u > start)
        {
            byte[] u = (b.fl & 0x3f) == 0 ? bundle[r..(r + (int)b.c)] : Lz4(bundle, r, (int)b.c, (int)b.u);
            long s0 = Math.Max(w, start), s1 = Math.Min(w + u.Length, start + len);
            Buffer.BlockCopy(u, (int)(s0 - w), res, (int)(s0 - start), (int)(s1 - s0));
        }
        w += b.u; r += (int)b.c;
    }
    return res;
}

static byte[] Decode(byte[] d, int w, int h, int fmt)
{
    var o = new byte[w * h * 4];
    switch (fmt)
    {
        case 4: Buffer.BlockCopy(d, 0, o, 0, o.Length); return o;                                  // RGBA32
        case 5: for (int i = 0; i < w * h; i++) { o[i * 4] = d[i * 4 + 1]; o[i * 4 + 1] = d[i * 4 + 2]; o[i * 4 + 2] = d[i * 4 + 3]; o[i * 4 + 3] = d[i * 4]; } return o;
        case 14: for (int i = 0; i < w * h; i++) { o[i * 4] = d[i * 4 + 2]; o[i * 4 + 1] = d[i * 4 + 1]; o[i * 4 + 2] = d[i * 4]; o[i * 4 + 3] = d[i * 4 + 3]; } return o;
        case 3: for (int i = 0; i < w * h; i++) { o[i * 4] = d[i * 3]; o[i * 4 + 1] = d[i * 3 + 1]; o[i * 4 + 2] = d[i * 3 + 2]; o[i * 4 + 3] = 255; } return o;
        case 10:
        case 12:
            {
                int bs = fmt == 10 ? 8 : 16, p0 = 0;
                for (int by = 0; by < (h + 3) / 4; by++)
                    for (int bx = 0; bx < (w + 3) / 4; bx++, p0 += bs)
                    {
                        var alpha = new byte[16];
                        int cp = p0;
                        if (fmt == 12)
                        {
                            byte a0 = d[p0], a1 = d[p0 + 1];
                            ulong bits = 0; for (int k = 0; k < 6; k++) bits |= (ulong)d[p0 + 2 + k] << (8 * k);
                            var pal = new byte[8]; pal[0] = a0; pal[1] = a1;
                            if (a0 > a1) for (int k = 1; k < 7; k++) pal[k + 1] = (byte)(((7 - k) * a0 + k * a1) / 7);
                            else { for (int k = 1; k < 5; k++) pal[k + 1] = (byte)(((5 - k) * a0 + k * a1) / 5); pal[6] = 0; pal[7] = 255; }
                            for (int k = 0; k < 16; k++) alpha[k] = pal[(bits >> (3 * k)) & 7];
                            cp = p0 + 8;
                        }
                        else for (int k = 0; k < 16; k++) alpha[k] = 255;
                        int c0 = d[cp] | d[cp + 1] << 8, c1 = d[cp + 2] | d[cp + 3] << 8;
                        uint idx = (uint)(d[cp + 4] | d[cp + 5] << 8 | d[cp + 6] << 16 | d[cp + 7] << 24);
                        var cols = new int[4, 4];
                        void C(int i, int c) { cols[i, 0] = (c >> 11 & 31) * 255 / 31; cols[i, 1] = (c >> 5 & 63) * 255 / 63; cols[i, 2] = (c & 31) * 255 / 31; cols[i, 3] = 255; }
                        C(0, c0); C(1, c1);
                        for (int ch = 0; ch < 3; ch++)
                        {
                            if (c0 > c1 || fmt == 12) { cols[2, ch] = (2 * cols[0, ch] + cols[1, ch]) / 3; cols[3, ch] = (cols[0, ch] + 2 * cols[1, ch]) / 3; }
                            else { cols[2, ch] = (cols[0, ch] + cols[1, ch]) / 2; cols[3, ch] = 0; }
                        }
                        cols[2, 3] = 255; cols[3, 3] = (c0 > c1 || fmt == 12) ? 255 : 0;
                        for (int k = 0; k < 16; k++)
                        {
                            int x = bx * 4 + k % 4, y = by * 4 + k / 4;
                            if (x >= w || y >= h) continue;
                            int ci = (int)(idx >> (2 * k) & 3), i = (y * w + x) * 4;
                            o[i] = (byte)cols[ci, 0]; o[i + 1] = (byte)cols[ci, 1]; o[i + 2] = (byte)cols[ci, 2];
                            o[i + 3] = fmt == 12 ? alpha[k] : (byte)cols[ci, 3];
                        }
                    }
                return o;
            }
    }
    return null;
}

static void Png(string path, byte[] rgba, int w, int h, int scale)
{
    int W = w * scale, H = h * scale;
    var raw = new MemoryStream();
    for (int y = 0; y < H; y++)
    {
        raw.WriteByte(0);
        for (int x = 0; x < W; x++) raw.Write(rgba, ((y / scale) * w + x / scale) * 4, 4);
    }
    var z = new MemoryStream();
    using (var zs = new System.IO.Compression.ZLibStream(z, System.IO.Compression.CompressionLevel.Optimal, true)) raw.WriteTo(zs);
    using var fs = File.Create(path);
    void Chunk(string type, byte[] data)
    {
        var len = BitConverter.GetBytes(data.Length); Array.Reverse(len); fs.Write(len);
        var td = Encoding.ASCII.GetBytes(type).Concat(data).ToArray();
        fs.Write(td);
        uint crc = 0xffffffff;
        foreach (var b in td) { crc ^= b; for (int k = 0; k < 8; k++) crc = (crc & 1) != 0 ? 0xedb88320 ^ (crc >> 1) : crc >> 1; }
        var c = BitConverter.GetBytes(~crc); Array.Reverse(c); fs.Write(c);
    }
    fs.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
    var ihdr = new byte[13];
    var bw = BitConverter.GetBytes(W); Array.Reverse(bw); Buffer.BlockCopy(bw, 0, ihdr, 0, 4);
    var bh = BitConverter.GetBytes(H); Array.Reverse(bh); Buffer.BlockCopy(bh, 0, ihdr, 4, 4);
    ihdr[8] = 8; ihdr[9] = 6;
    Chunk("IHDR", ihdr);
    Chunk("IDAT", z.ToArray());
    Chunk("IEND", Array.Empty<byte>());
}

// the GameObjects by name, the ReferenceCollector keys by GameObject
var byName = new Dictionary<string, List<long>>();
var rcKey = new Dictionary<long, string>();
foreach (var o in objs.Values)
{
    if (o.Type.ClassId == 1)
    {
        var g = Get(o.Pid);
        var n = S(g, "m_Name") ?? "";
        if (!byName.TryGetValue(n, out var l)) byName[n] = l = new List<long>();
        l.Add(o.Pid);
    }
}
var outp = new StringBuilder();
foreach (var rootName in args.Skip(3))
{
    if (!byName.TryGetValue(rootName, out var cands)) { outp.AppendLine($"!! {rootName}: no GameObject"); continue; }
    foreach (var gid in cands)
    {
        var g = Get(gid);
        var tr = Transform(g);
        if (tr == null || Pid(tr.Value.d["m_Father"]) != 0) continue;   // the prefab's root only
        // keys from ReferenceCollectors anywhere in the prefab
        rcKey.Clear();
        Walk(tr.Value.pid, 0, (t, depth) =>
        {
            foreach (var (cid, c, cls) in Components(Get(Pid(t["m_GameObject"]))))
                if (cls == 114 && c.TryGetValue("data", out var data) && data is List<object> lst)
                    foreach (var it in lst)
                        if (it is Dictionary<string, object> kv && kv.TryGetValue("key", out var key) && kv.TryGetValue("gameObject", out var go))
                            rcKey[Pid(go)] = key.ToString();
        });
        outp.AppendLine($"==== {rootName} (GameObject {gid})");
        Walk(tr.Value.pid, 0, (t, depth) =>
        {
            long goid = Pid(t["m_GameObject"]);
            var go = Get(goid);
            var sb = new StringBuilder(new string(' ', depth * 2));
            sb.Append(S(go, "m_Name"));
            if (rcKey.TryGetValue(goid, out var key)) sb.Append($" [{key}]");
            if (go != null && go.TryGetValue("m_IsActive", out var act) && Convert.ToInt32(act) == 0) sb.Append(" (inactive)");
            if (t.ContainsKey("m_AnchorMin"))
                sb.Append($"  a{V2(t["m_AnchorMin"])}-{V2(t["m_AnchorMax"])} pos{V2(t["m_AnchoredPosition"])} size{V2(t["m_SizeDelta"])} piv{V2(t["m_Pivot"])}");
            if (t.TryGetValue("m_LocalScale", out var sc) && sc is Dictionary<string, object> s3 && (Convert.ToDouble(s3["x"]) != 1 || Convert.ToDouble(s3["y"]) != 1))
                sb.Append($" scale({F(s3["x"])},{F(s3["y"])})");
            var parts = new List<string>();
            foreach (var (cid, c, cls) in Components(go))
            {
                if (cls == 4 || cls == 224 || cls == 222) continue;
                parts.Add(Label(c, cls));
            }
            if (parts.Count > 0) sb.Append("  {" + string.Join("; ", parts) + "}");
            outp.AppendLine(sb.ToString());
        });
    }
}
File.WriteAllText(args[2], outp.ToString(), new UTF8Encoding(false));
Console.WriteLine("written " + args[2]);

(long pid, Dictionary<string, object> d)? Transform(Dictionary<string, object> go)
{
    foreach (var (cid, c, cls) in Components(go))
        if (cls == 4 || cls == 224) return (cid, c);
    return null;
}

IEnumerable<(long, Dictionary<string, object>, int)> Components(Dictionary<string, object> go)
{
    if (go == null || !go.TryGetValue("m_Component", out var comps) || comps is not List<object> lst) yield break;
    foreach (var it in lst)
    {
        var pair = it as Dictionary<string, object>;
        object pp = pair != null && pair.TryGetValue("component", out var x) ? x : it;
        long cid = Pid(pp);
        if (cid == 0 || !objs.TryGetValue(cid, out var o)) continue;
        var c = Get(cid);
        if (c != null) yield return (cid, c, o.Type.ClassId);
    }
}

void Walk(long tpid, int depth, Action<Dictionary<string, object>, int> act)
{
    var t = Get(tpid);
    if (t == null) return;
    act(t, depth);
    if (t.TryGetValue("m_Children", out var ch) && ch is List<object> lst)
        foreach (var c in lst) Walk(Pid(c), depth + 1, act);
}

string Label(Dictionary<string, object> c, int cls)
{
    string en = c.TryGetValue("m_Enabled", out var e) && Convert.ToInt32(e) == 0 ? "(off)" : "";
    if (cls != 114)
        return (cls switch { 95 => "Animator", 223 => "Canvas", 225 => "CanvasGroup", 1 => "GameObject", _ => "class" + cls }) + en;
    if (c.ContainsKey("m_Sprite"))
    {
        string sp = "";
        long sid = Pid(c["m_Sprite"]);
        if (sid != 0) sp = S(Get(sid), "m_Name");
        else if (c["m_Sprite"] is Dictionary<string, object> d && Convert.ToInt32(d["m_FileID"]) != 0) sp = "ext";
        string ty = c.TryGetValue("m_Type", out var t) ? (Convert.ToInt32(t) switch { 0 => "simple", 1 => "sliced", 2 => "tiled", 3 => "filled", _ => "?" }) : "";
        string col = c.TryGetValue("m_Color", out var co) && co is Dictionary<string, object> cc ? $" rgba({F(cc["r"])},{F(cc["g"])},{F(cc["b"])},{F(cc["a"])})" : "";
        string rc = c.TryGetValue("m_RaycastTarget", out var rt) && Convert.ToInt32(rt) == 0 ? " noray" : "";
        return $"Image{en} '{sp}' {ty}{col}{rc}";
    }
    if (c.ContainsKey("m_text"))
    {
        string tx = (S(c, "m_text") ?? "").Replace("\n", "\\n");
        if (tx.Length > 40) tx = tx[..40] + "…";
        string fs = c.TryGetValue("m_fontSize", out var fz) ? F(fz) : "";
        string auto = c.TryGetValue("m_enableAutoSizing", out var au) && Convert.ToInt32(au) != 0 ? " auto" : "";
        string al = c.TryGetValue("m_HorizontalAlignment", out var ha) ? $" h{ha}" : "";
        return $"TMP{en} \"{tx}\" {fs}{auto}{al}";
    }
    if (c.ContainsKey("m_OnClick")) return "Button" + en;
    if (c.ContainsKey("toggleTransition")) return "Toggle" + en;
    if (c.ContainsKey("m_IgnoreLayout")) return $"LayoutElement{en}" + (Convert.ToInt32(c["m_IgnoreLayout"]) != 0 ? " ignore" : "") +
        $" min({F(c["m_MinWidth"])},{F(c["m_MinHeight"])}) pref({F(c["m_PreferredWidth"])},{F(c["m_PreferredHeight"])}) flex({F(c["m_FlexibleWidth"])},{F(c["m_FlexibleHeight"])})";
    if (c.ContainsKey("m_CellSize")) return "GridLayout" + en;
    if (c.ContainsKey("m_ChildForceExpandWidth"))
    {
        var pad = c["m_Padding"] as Dictionary<string, object>;
        return $"LayoutGroup{en} sp {F(c["m_Spacing"])} align {c["m_ChildAlignment"]} ctrl({c["m_ChildControlWidth"]},{c["m_ChildControlHeight"]}) " +
               $"expand({c["m_ChildForceExpandWidth"]},{c["m_ChildForceExpandHeight"]}) pad({pad?["m_Left"]},{pad?["m_Right"]},{pad?["m_Top"]},{pad?["m_Bottom"]})" +
               (c.ContainsKey("m_ReverseArrangement") ? "" : "");
    }
    if (c.ContainsKey("m_HorizontalFit")) return $"ContentSizeFitter{en} h{c["m_HorizontalFit"]} v{c["m_VerticalFit"]}";
    if (c.ContainsKey("m_ShowMaskGraphic")) return "Mask" + en;
    if (c.ContainsKey("m_Softness")) return "RectMask2D" + en;
    if (c.ContainsKey("m_Viewport")) return "ScrollRect" + en;
    if (c.ContainsKey("m_HandleRect")) return "Scrollbar/Slider" + en;
    if (c.ContainsKey("m_Texture") && c.ContainsKey("m_UVRect")) return "RawImage" + en;
    if (c.ContainsKey("data") && c["data"] is List<object>) return "ReferenceCollector";
    if (c.ContainsKey("m_EffectColor")) return "Shadow/Outline" + en;
    if (c.ContainsKey("m_Template") && c.ContainsKey("m_CaptionText")) return "TMP_Dropdown" + en;
    var keys = c.Keys.Where(k => !k.StartsWith("m_GameObject") && k != "m_Enabled" && k != "m_Script" && k != "m_Name" && k != "m_EditorHideFlags" && k != "m_EditorClassIdentifier" && k != "m_ObjectHideFlags" && k != "m_CorrespondingSourceObject" && k != "m_PrefabInstance" && k != "m_PrefabAsset").Take(8);
    return $"MB{en}[{string.Join(", ", keys.Select(k => k + "=" + Show(c[k], 0)))}]";
}

string Show(object v, int depth)
{
    switch (v)
    {
        case null: return "null";
        case string s: return "\"" + (s.Length > 30 ? s[..30] + "…" : s) + "\"";
        case byte[] b: return $"bytes[{b.Length}]";
        case List<object> l: return depth > 1 ? $"[{l.Count}]" : "[" + string.Join(" ", l.Take(4).Select(x => Show(x, depth + 1))) + (l.Count > 4 ? $" …{l.Count}" : "") + "]";
        case Dictionary<string, object> d:
            if (d.ContainsKey("m_PathID") && d.ContainsKey("m_FileID"))
            {
                long id = Pid(d);
                if (id == 0) return Convert.ToInt64(d["m_PathID"]) == 0 ? "none" : "ext";
                var o2 = Get(id);
                string nm = S(o2, "m_Name");
                if (string.IsNullOrEmpty(nm) && o2 != null && o2.TryGetValue("m_GameObject", out var g2)) nm = S(Get(Pid(g2)), "m_Name") + "." + objs[id].Type.ClassId;
                return "->" + nm;
            }
            if (d.ContainsKey("x") && d.ContainsKey("y") && d.Count <= 4) return "(" + string.Join(",", d.Values.Select(x => x is float or double ? F(x) : x?.ToString())) + ")";
            return depth > 1 ? "{…}" : "{" + string.Join(" ", d.Take(5).Select(kv => kv.Key + ":" + Show(kv.Value, depth + 1))) + "}";
        case float or double: return F(v);
        default: return v.ToString();
    }
}

static SType ReadType(Rd r, uint version, bool typeTree, bool isRef, Dictionary<uint, string> common)
{
    var t = new SType { ClassId = r.I32() };
    if (version >= 16) r.U8();
    short sti = version >= 17 ? r.I16() : (short)-1;
    if (version >= 13)
    {
        if ((isRef && sti >= 0) || (version < 16 && t.ClassId < 0) || (version >= 16 && t.ClassId == 114)) r.Skip(16);
        r.Skip(16);
    }
    if (typeTree)
    {
        int n = r.I32(), sbs = r.I32();
        var raw = new List<(int level, uint tOff, uint nOff, int size, uint meta)>();
        for (int i = 0; i < n; i++)
        {
            r.I16(); int level = r.U8(); r.U8();
            uint tOff = r.U32(), nOff = r.U32(); int size = r.I32(); r.I32(); uint meta = r.U32();
            if (version >= 19) r.Skip(8);
            raw.Add((level, tOff, nOff, size, meta));
        }
        var buf = r.Bytes(sbs);
        string Str(uint o)
        {
            if ((o & 0x80000000) != 0) return common.TryGetValue(o & 0x7fffffff, out var s) ? s : "?" + (o & 0x7fffffff);
            int e = (int)o; while (e < buf.Length && buf[e] != 0) e++;
            return Encoding.UTF8.GetString(buf, (int)o, e - (int)o);
        }
        t.Nodes = raw.Select(x => new TNode { Level = x.level, Type = Str(x.tOff), Name = Str(x.nOff), Size = x.size, Meta = x.meta }).ToList();
        if (version >= 21)
        {
            if (isRef) { r.CStr(); r.CStr(); r.CStr(); }
            else { int dc = r.I32(); r.Skip(dc * 4); }
        }
    }
    return t;
}

static List<TNode> Sub(List<TNode> nodes, int i)
{
    var l = new List<TNode> { nodes[i] };
    for (int k = i + 1; k < nodes.Count && nodes[k].Level > nodes[i].Level; k++) l.Add(nodes[k]);
    return l;
}

static object ReadValue(List<TNode> nodes, Rd r, ref int i, int origin)
{
    var n = nodes[i];
    bool align = (n.Meta & 0x4000) != 0;
    object v;
    switch (n.Type)
    {
        case "SInt8": v = (sbyte)r.U8(); break;
        case "UInt8": case "char": v = r.U8(); break;
        case "bool": v = r.U8(); break;
        case "SInt16": case "short": v = r.I16(); break;
        case "UInt16": case "unsigned short": v = (ushort)r.I16(); break;
        case "SInt32": case "int": v = r.I32(); break;
        case "UInt32": case "unsigned int": case "Type*": v = r.U32(); break;
        case "SInt64": case "long long": v = r.I64(); break;
        case "UInt64": case "unsigned long long": case "FileSize": v = (ulong)r.I64(); break;
        case "float": v = r.F32(); break;
        case "double": v = r.F64(); break;
        case "string":
            {
                int len = r.I32();
                v = Encoding.UTF8.GetString(r.Bytes(len));
                r.AlignFrom(origin);
                i += 3;
                break;
            }
        case "TypelessData":
            {
                int len = r.I32();
                v = r.Bytes(len);
                i += 2;
                break;
            }
        case "map":
            {
                if ((nodes[i + 1].Meta & 0x4000) != 0) align = true;
                var m = Sub(nodes, i);
                i += m.Count - 1;
                var first = Sub(m, 4);
                var second = Sub(m, 4 + first.Count);
                int size = r.I32();
                var lst = new List<object>();
                for (int k = 0; k < size; k++)
                {
                    int a = 0, b = 0;
                    var kk = ReadValue(first, r, ref a, origin);
                    var vv = ReadValue(second, r, ref b, origin);
                    lst.Add(new Dictionary<string, object> { ["first"] = kk, ["second"] = vv });
                }
                v = lst;
                break;
            }
        default:
            if (i < nodes.Count - 1 && nodes[i + 1].Type == "Array")
            {
                if ((nodes[i + 1].Meta & 0x4000) != 0) align = true;
                var vec = Sub(nodes, i);
                i += vec.Count - 1;
                int size = r.I32();
                var lst = new List<object>(Math.Min(size, 4096));
                for (int k = 0; k < size; k++) { int a = 3; lst.Add(ReadValue(vec, r, ref a, origin)); }
                v = lst;
            }
            else if (n.Type == "Array")
            {
                var vec = Sub(nodes, i);
                i += vec.Count - 1;
                int size = r.I32();
                var lst = new List<object>();
                for (int k = 0; k < size; k++) { int a = 2; lst.Add(ReadValue(vec, r, ref a, origin)); }
                v = lst;
            }
            else
            {
                var cls = Sub(nodes, i);
                i += cls.Count - 1;
                var d = new Dictionary<string, object>();
                for (int j = 1; j < cls.Count; j++)
                {
                    var child = cls[j];
                    d[child.Name] = ReadValue(cls, r, ref j, origin);
                }
                v = d;
            }
            break;
    }
    if (align) r.AlignFrom(origin);
    return v;
}

class TNode { public int Level; public string Type, Name; public int Size; public uint Meta; }
class SType { public int ClassId; public List<TNode> Nodes; }
class Obj { public long Pid, Start; public uint Size; public SType Type; }

class Rd
{
    readonly byte[] b; public int P; readonly bool be;
    public Rd(byte[] b, int p, bool be) { this.b = b; P = p; this.be = be; }
    byte[] Take(int n) { var x = new byte[n]; Buffer.BlockCopy(b, P, x, 0, n); P += n; if (be) Array.Reverse(x); return x; }
    public byte U8() => b[P++];
    public short I16() => BitConverter.ToInt16(Take(2));
    public int I32() => BitConverter.ToInt32(Take(4));
    public uint U32() => BitConverter.ToUInt32(Take(4));
    public long I64() => BitConverter.ToInt64(Take(8));
    public float F32() => BitConverter.ToSingle(Take(4));
    public double F64() => BitConverter.ToDouble(Take(8));
    public byte[] Bytes(int n) { var x = new byte[n]; Buffer.BlockCopy(b, P, x, 0, n); P += n; return x; }
    public void Skip(int n) => P += n;
    public void Align() => P = (P + 3) & ~3;
    public void AlignFrom(int origin) { int rel = P - origin; P = origin + ((rel + 3) & ~3); }
    public string CStr() { int s = P; while (b[P] != 0) P++; var r = Encoding.UTF8.GetString(b, s, P - s); P++; return r; }
}
