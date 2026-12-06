// UnityFS bundle tool.
//   info <bundle>                      header, blocks, nodes (the internal CAB names)
//   rename <in> <out> <newLastChar>   unpacks (LZ4 / none), renames every CAB-<hash> of the bundle's nodes by changing the hash's last
//                                      character (same length, so every reference inside the data still fits), writes an uncompressed bundle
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
    if (d != dstLen) throw new Exception($"lz4 size {d} != {dstLen}");
    return dst;
}

var mode = args[0];
var f = File.ReadAllBytes(args[1]);
int p = 0;
string sig = CStr(f, ref p);
uint ver = BE32(f, ref p);
string uv = CStr(f, ref p), ur = CStr(f, ref p);
long size = BE64(f, ref p);
uint cBI = BE32(f, ref p), uBI = BE32(f, ref p), flags = BE32(f, ref p);
int headerEnd = p;
if (ver >= 7) p = (p + 15) & ~15;
Console.WriteLine($"{sig} v{ver} {uv} {ur} size {size} blocksInfo {cBI}/{uBI} flags 0x{flags:x}");
int biOff = (flags & 0x80) != 0 ? f.Length - (int)cBI : p;
byte[] bi = (flags & 0x3f) switch
{
    0 => f[biOff..(biOff + (int)uBI)],
    2 or 3 => Lz4(f, biOff, (int)cBI, (int)uBI),
    var c => throw new Exception("blocksInfo compression " + c)
};
int dataOff = (flags & 0x80) != 0 ? p : biOff + (int)cBI;
if ((flags & 0x200) != 0) dataOff = (dataOff + 15) & ~15;
int q = 16;
int nBlocks = (int)BE32(bi, ref q);
var blocks = new List<(uint u, uint c, ushort fl)>();
for (int i = 0; i < nBlocks; i++) blocks.Add((BE32(bi, ref q), BE32(bi, ref q), BE16(bi, ref q)));
int nNodes = (int)BE32(bi, ref q);
var nodes = new List<(long off, long size, uint fl, string path)>();
for (int i = 0; i < nNodes; i++) nodes.Add((BE64(bi, ref q), BE64(bi, ref q), BE32(bi, ref q), CStr(bi, ref q)));
Console.WriteLine($"{nBlocks} blocks ({string.Join(",", blocks.Select(b => b.fl & 0x3f).Distinct())} compression), {nNodes} nodes:");
foreach (var n in nodes) Console.WriteLine($"  {n.path}  off {n.off} size {n.size} flags {n.fl}");
if (mode == "info")
    return;

// unpack every block
long total = blocks.Sum(b => (long)b.u);
var data = new byte[total];
long w = 0; int r = dataOff;
foreach (var b in blocks)
{
    byte[] u = (b.fl & 0x3f) switch
    {
        0 => f[r..(r + (int)b.c)],
        2 or 3 => Lz4(f, r, (int)b.c, (int)b.u),
        var c => throw new Exception("block compression " + c)
    };
    Buffer.BlockCopy(u, 0, data, (int)w, u.Length);
    w += u.Length; r += (int)b.c;
}
f = null;
// the CAB names: change the last character of the hash
char last = args[3][0];
var names = nodes.Select(n => n.path).Where(s => s.StartsWith("CAB-")).Select(s => s.Split('.')[0]).Distinct().ToList();
int replaced = 0;
var newNodes = new List<(long, long, uint, string)>();
foreach (var cab in names)
{
    var nn = cab[..^1] + last;
    if (nn == cab) throw new Exception("same name");
    var a = Encoding.ASCII.GetBytes(cab); var bb = Encoding.ASCII.GetBytes(nn);
    for (long i = 0; i + a.Length <= data.LongLength; i++)
    {
        if (data[i] != a[0]) continue;
        bool eq = true;
        for (int k = 1; k < a.Length && eq; k++) eq = data[i + k] == a[k];
        if (!eq) continue;
        for (int k = 0; k < bb.Length; k++) data[i + k] = bb[k];
        replaced++;
    }
    Console.WriteLine($"{cab} -> {nn}");
}
Console.WriteLine($"{replaced} references renamed in the data");
foreach (var n in nodes)
{
    var path = n.path;
    foreach (var cab in names) path = path.Replace(cab, cab[..^1] + last);
    newNodes.Add((n.off, n.size, n.fl, path));
}
// write: header, uncompressed blocksInfo right after it (no 0x80), blocks uncompressed (same partition), flags keep 0x40 / 0x200
var info = new MemoryStream();
void W32(Stream s, uint v) { s.WriteByte((byte)(v >> 24)); s.WriteByte((byte)(v >> 16)); s.WriteByte((byte)(v >> 8)); s.WriteByte((byte)v); }
void W16(Stream s, ushort v) { s.WriteByte((byte)(v >> 8)); s.WriteByte((byte)v); }
void W64(Stream s, long v) { W32(s, (uint)(v >> 32)); W32(s, (uint)v); }
void WStr(Stream s, string v) { var x = Encoding.UTF8.GetBytes(v); s.Write(x); s.WriteByte(0); }
info.Write(new byte[16]);
W32(info, (uint)blocks.Count);
foreach (var b in blocks) { W32(info, b.u); W32(info, b.u); W16(info, (ushort)(b.fl & ~0x3f)); }
W32(info, (uint)newNodes.Count);
foreach (var n in newNodes) { W64(info, n.Item1); W64(info, n.Item2); W32(info, n.Item3); WStr(info, n.Item4); }
var infoBytes = info.ToArray();
uint newFlags = (flags & 0x240);            // directory combined + padding; no compression, at the start
using (var o = File.Create(args[2]))
{
    var head = new MemoryStream();
    WStr(head, sig); W32(head, ver); WStr(head, uv); WStr(head, ur);
    W64(head, 0);                           // size, set below
    W32(head, (uint)infoBytes.Length); W32(head, (uint)infoBytes.Length); W32(head, newFlags);
    var hb = head.ToArray();
    long start = hb.Length;
    if (ver >= 7) start = (start + 15) & ~15;
    long dataStart = start + infoBytes.Length;
    if ((newFlags & 0x200) != 0) dataStart = (dataStart + 15) & ~15;
    long fileSize = dataStart + data.LongLength;
    // patch size
    var ms = new MemoryStream();
    WStr(ms, sig); W32(ms, ver); WStr(ms, uv); WStr(ms, ur); W64(ms, fileSize);
    W32(ms, (uint)infoBytes.Length); W32(ms, (uint)infoBytes.Length); W32(ms, newFlags);
    o.Write(ms.ToArray());
    while (o.Position < start) o.WriteByte(0);
    o.Write(infoBytes);
    while (o.Position < dataStart) o.WriteByte(0);
    o.Write(data);
}
Console.WriteLine("written " + args[2] + " " + new FileInfo(args[2]).Length);
