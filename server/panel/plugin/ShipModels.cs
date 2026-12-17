// Dump of the ships' 3D models for the panel's 3D ship preview (Hangar / Save editor, with and without the design applied). Like ImageDump,
// Unity does the work; the files go to <client>/BepInEx/openorbit/models/ (the game's copyrighted assets: not added to the repo).
// It runs only in the panel's windowless preparation start (client_patch.dump_images: -batchmode with a graphics device), never while somebody
// plays: it holds the game's ship bundle for seconds (the game then fails to load its ships), packs the game has loaded can't be opened (their
// textures were missing from the dump) and reading a pack stops the main thread for up to a second. What is written:
//   lib_ships.xml           the client's ship list (Assets/Bundles/XML/data/lib_ships.xml): lootId -> geometry, texture, diffuse, glow, scale. The panel
//                           resolves a lootId (ship_sentinel_design_sentinel-lava) with it (panel/ship_models.py).
//   <prefab>.bin            the mesh of Assets/Res/Prefabs/Ships/**/<prefab>_3D.prefab (ship_assets_all.bundle) and of the P.E.T.'s
//                           Assets/Res/Prefabs/Pets/pet_<n>_3D.prefab (pet_assets_all.bundle; one mesh per level group, not the P.E.T. designs),
//                           all its MeshRenderers merged in the prefab's space: float32 positions (3), normals (3), uv (2) per vertex, then uint32 triangle indices.
//   tex/<name>_<kind>.jpg   the 512 (otherwise 256) diffuse and glow textures of Assets/Res/Textures/3DTexture (3dtexture_assets_bundle_pack_*.bundle) whose
//                           name appears in lib_ships.xml.
//   index.json              written last, only when everything was read: {"version", "models": {prefab: [vertices, indices, minX, minY, minZ, maxX,
//                           maxY, maxZ]}, "textures": [...]}. The version is the sizes of the bundles and the dump format (client_patch.models_ready).
//   failed.txt              the error, if the dump stopped (the panel does not wait any longer).
// The meshes are not readable on the CPU (Read/Write off in the build): their vertex and index buffers are read back from the GPU
// (Mesh.GetVertexBufferImpl / GetIndexBufferImpl; the public GetVertexBuffer was stripped from the build). One prefab or one bundle per frame.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using BepInEx;
using UnityEngine;
using UnityEngine.Rendering;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes.Arrays;

namespace OpenOrbit;

public class ShipModelDump : MonoBehaviour
{
    public ShipModelDump(IntPtr p) : base(p) { }

    const string FORMAT = "model3";        // client_patch.MODEL_FORMAT
    const string SHIPS = "Assets/Res/Prefabs/Ships/";
    const string PETS = "Assets/Res/Prefabs/Pets/";
    const string TEXTURES = "Assets/Res/Textures/3DTexture/";
    const string LOADED = "loaded:";      // a texture source that is a bundle the game has loaded, not a file

    internal static BepInEx.Logging.ManualLogSource Log;
    static string folder, version, bundles;
    internal static bool Wanted => Application.isBatchMode && SystemInfo.graphicsDeviceType != GraphicsDeviceType.Null;

    static int state;                   // 0 waiting, 1 meshes, 2 finding textures, 3 writing textures, 4 done
    static readonly List<(AssetBundle bundle, bool ours)> opened = new();
    static readonly Queue<(AssetBundle bundle, string asset)> prefabs = new();
    static readonly Queue<string> packs = new();
    static int loaded;                  // texture packs the game had loaded at the start
    static readonly HashSet<string> wanted = new();
    static readonly Dictionary<string, (int size, string asset, string pack)> found = new();     // name_kind -> best texture
    static readonly Queue<(string pack, List<(string key, string asset)> items)> loads = new();
    static readonly StringBuilder models = new();
    static readonly List<string> textures = new();

    void Update()
    {
        if (state == 4 || Time.realtimeSinceStartup < 6f)
            return;
        try
        {
            if (state == 0)
                Begin();
            else if (state == 1)
            {
                if (prefabs.Count > 0)
                    Model(prefabs.Dequeue());
                else
                {
                    foreach (var (b, ours) in opened)
                        if (ours)
                            b.Unload(false);
                    opened.Clear();
                    state = 2;
                }
            }
            else if (state == 2)
            {
                if (packs.Count > 0)
                    Scan(packs.Dequeue());
                else
                {
                    foreach (var g in found.GroupBy(kv => kv.Value.pack))
                        loads.Enqueue((g.Key, g.Select(kv => (kv.Key, kv.Value.asset)).ToList()));
                    state = 3;
                }
            }
            else if (loads.Count > 0)
                Load(loads.Dequeue());
            else
                Finish();
        }
        catch (Exception e)
        {
            state = 4;
            Log.LogError("ship models: " + e);
            Directory.CreateDirectory(folder);
            File.WriteAllText(Path.Combine(folder, "failed.txt"), e.ToString());
        }
    }

    static void Begin()
    {
        folder = Path.Combine(Paths.BepInExRootPath, "openorbit", "models");
        bundles = Path.Combine(Application.streamingAssetsPath, "aa", "BuildTarget");
        version = string.Join("-", new[] { "ship", "pet", "xml" }.Select(n => new FileInfo(Path.Combine(bundles, n + "_assets_all.bundle")).Length)) + "-" + FORMAT;
        string d = Path.Combine(folder, "index.json");
        if (File.Exists(d) && File.ReadAllText(d).Contains("\"version\": \"" + version + "\""))
        {
            state = 4;
            return;
        }
        Directory.CreateDirectory(Path.Combine(folder, "tex"));

        var xml = Open("xml_assets_all", "Assets/Bundles/XML/data/lib_ships.xml", out bool ours);
        string text = xml.LoadAsset("Assets/Bundles/XML/data/lib_ships.xml", Il2CppType.Of<TextAsset>()).Cast<TextAsset>().text;
        if (ours)
            xml.Unload(false);
        File.WriteAllText(Path.Combine(folder, "lib_ships.xml"), text);
        foreach (Match m in Regex.Matches(text, @"[A-Za-z0-9_\-]+"))
            wanted.Add(m.Value.ToLowerInvariant());

        Prefabs("ship_assets_all", SHIPS + "Goliath/ship_goliath_3D.prefab", n => n.StartsWith(SHIPS, StringComparison.OrdinalIgnoreCase));
        // the P.E.T.'s level meshes (pet_1 .. pet_15); its designs (pet_goliath_x, pet_chimera ...) are left out
        Prefabs("pet_assets_all", PETS + "pet_1_3D.prefab", n => Regex.IsMatch(n, "^" + Regex.Escape(PETS) + @"pet_\d+_3d\.prefab$", RegexOptions.IgnoreCase));
        foreach (var f in Directory.GetFiles(bundles, "3dtexture_assets_bundle_pack_*.bundle"))
            packs.Enqueue(f);
        // the packs the game has already loaded (AssetBundle.LoadFromFile refuses them): their textures from the loaded bundle
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles_Native())
            if (b != null && Names(b, null))
                loaded++;
        Log.LogInfo($"ship models: {prefabs.Count} models, {packs.Count} texture packs -> {folder}");
        state = 1;
    }

    static void Prefabs(string bundle, string probe, Func<string, bool> take)
    {
        var b = Open(bundle, probe, out bool ours);
        opened.Add((b, ours));
        foreach (var n in b.GetAllAssetNames())
            if (n.EndsWith("_3D.prefab", StringComparison.OrdinalIgnoreCase) && take(n))
                prefabs.Enqueue((b, n));
    }

    static AssetBundle Open(string name, string asset, out bool ours)
    {
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles_Native())
            if (b != null && b.Contains(asset))
            {
                ours = false;
                return b;
            }
        ours = true;
        return AssetBundle.LoadFromFile(Path.Combine(bundles, name + ".bundle")) ?? throw new FileLoadException("bundle not loaded: " + name);
    }

    // ---------------------------------------------------------------- meshes

    static void Model((AssetBundle bundle, string asset) job)
    {
        string asset = job.asset;
        var go = job.bundle.LoadAsset(asset, Il2CppType.Of<GameObject>())?.Cast<GameObject>();
        if (go == null)
            return;
        string name = Path.GetFileName(asset);
        name = name.Substring(0, name.Length - "_3D.prefab".Length);
        var pos = new List<float>();
        var nor = new List<float>();
        var uv = new List<float>();
        var idx = new List<uint>();
        foreach (var r in go.GetComponentsInChildren<Renderer>(true))
        {
            Mesh mesh = null;
            var sk = r.TryCast<SkinnedMeshRenderer>();
            if (sk != null)
                mesh = sk.sharedMesh;
            else if (r.TryCast<MeshRenderer>() != null)
                mesh = r.GetComponent<MeshFilter>()?.sharedMesh;
            if (mesh == null || mesh.vertexCount == 0)
                continue;
            var mat = r.sharedMaterial;                  // the hull (BlinnPhong, textures set at runtime); not the laser point markers
            if (mat == null || !mat.HasProperty("_Diffuse"))
                continue;
            try
            {
                Read(mesh, Chain(r.transform), pos, nor, uv, idx);
            }
            catch (Exception e)
            {
                Log.LogWarning($"ship models: {name}/{r.name}: {e.Message}");
            }
        }
        if (idx.Count == 0)
            return;
        int n = pos.Count / 3;
        using (var w = new BinaryWriter(File.Create(Path.Combine(folder, name + ".bin"))))
        {
            foreach (var f in pos) w.Write(f);
            foreach (var f in nor) w.Write(f);
            foreach (var f in uv) w.Write(f);
            foreach (var i in idx) w.Write(i);
        }
        float[] lo = { float.MaxValue, float.MaxValue, float.MaxValue }, hi = { float.MinValue, float.MinValue, float.MinValue };
        for (int i = 0; i < pos.Count; i++)
        {
            lo[i % 3] = Math.Min(lo[i % 3], pos[i]);
            hi[i % 3] = Math.Max(hi[i % 3], pos[i]);
        }
        models.Append(models.Length > 0 ? ",\n" : "").Append($"  \"{name}\": [{n}, {idx.Count}, {F(lo[0])}, {F(lo[1])}, {F(lo[2])}, {F(hi[0])}, {F(hi[1])}, {F(hi[2])}]");
    }

    // the renderer's transforms up to and with the prefab's root (the game puts the prefab under its own model root, so the root's rotation
    // counts too: some hulls are modelled standing up and turned by it), applied leaf first: scale, rotation, position
    static List<Transform> Chain(Transform t)
    {
        var list = new List<Transform>();
        for (; t != null; t = t.parent)
            list.Add(t);
        return list;
    }

    static void Apply(List<Transform> chain, ref float x, ref float y, ref float z, bool vector)
    {
        foreach (var t in chain)
        {
            if (!vector)
            {
                var s = t.localScale;
                x *= s.x; y *= s.y; z *= s.z;
            }
            var q = t.localRotation;
            // v' = q v q*  (expanded)
            float tx = 2 * (q.y * z - q.z * y), ty = 2 * (q.z * x - q.x * z), tz = 2 * (q.x * y - q.y * x);
            float rx = x + q.w * tx + (q.y * tz - q.z * ty), ry = y + q.w * ty + (q.z * tx - q.x * tz), rz = z + q.w * tz + (q.x * ty - q.y * tx);
            x = rx; y = ry; z = rz;
            if (!vector)
            {
                var p = t.localPosition;
                x += p.x; y += p.y; z += p.z;
            }
        }
    }

    static byte[] Buffer(GraphicsBuffer gb)
    {
        try
        {
            var data = new Il2CppStructArray<byte>(gb.count * gb.stride);
            gb.InternalGetData(data.Cast<Il2CppSystem.Array>(), 0, 0, data.Length, 1);      // GetData(Array) needs the stripped Object.GetType
            return data.ToArray();
        }
        finally
        {
            gb.Dispose();
        }
    }

    static void Read(Mesh mesh, List<Transform> chain, List<float> pos, List<float> nor, List<float> uv, List<uint> idx)
    {
        int count = mesh.vertexCount, base0 = pos.Count / 3;
        var streams = new Dictionary<int, byte[]>();
        var strides = new Dictionary<int, int>();
        var offsets = new Dictionary<int, int>();
        var at = new Dictionary<VertexAttribute, (int stream, int offset, VertexAttributeFormat format, int dim)>();
        for (int i = 0; i < mesh.vertexAttributeCount; i++)
        {
            var d = mesh.GetVertexAttribute(i);
            offsets.TryGetValue(d.stream, out int off);
            at[d.attribute] = (d.stream, off, d.format, d.dimension);
            offsets[d.stream] = off + Size(d.format) * d.dimension;
        }
        foreach (var s in offsets.Keys)
        {
            streams[s] = Buffer(mesh.GetVertexBufferImpl(s));
            strides[s] = mesh.GetVertexBufferStride(s);
        }
        float[] Get(VertexAttribute a, int v, int want)
        {
            var r = new float[want];
            if (!at.TryGetValue(a, out var d))
                return r;
            var b = streams[d.stream];
            int o = v * strides[d.stream] + d.offset;
            for (int k = 0; k < Math.Min(want, d.dim); k++)
                r[k] = Decode(b, o + k * Size(d.format), d.format);
            return r;
        }
        for (int v = 0; v < count; v++)
        {
            var p = Get(VertexAttribute.Position, v, 3);
            var n = Get(VertexAttribute.Normal, v, 3);
            var t = Get(VertexAttribute.TexCoord0, v, 2);
            Apply(chain, ref p[0], ref p[1], ref p[2], false);
            Apply(chain, ref n[0], ref n[1], ref n[2], true);
            float len = (float)Math.Sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
            if (len > 0)
            {
                n[0] /= len; n[1] /= len; n[2] /= len;
            }
            pos.AddRange(p);
            nor.AddRange(n);
            uv.AddRange(t);
        }
        var ib = Buffer(mesh.GetIndexBufferImpl());
        bool wide = mesh.indexFormat == IndexFormat.UInt32;
        for (int s = 0; s < mesh.subMeshCount; s++)
        {
            if (mesh.GetTopology(s) != MeshTopology.Triangles)
                continue;
            uint start = mesh.GetIndexStartImpl(s), n = mesh.GetIndexCountImpl(s), bv = mesh.GetBaseVertexImpl(s);
            for (uint i = start; i < start + n; i++)
            {
                uint v = wide ? BitConverter.ToUInt32(ib, (int)i * 4) : BitConverter.ToUInt16(ib, (int)i * 2);
                idx.Add((uint)base0 + bv + v);
            }
        }
    }

    static int Size(VertexAttributeFormat f) => f switch
    {
        VertexAttributeFormat.Float32 or VertexAttributeFormat.UInt32 or VertexAttributeFormat.SInt32 => 4,
        VertexAttributeFormat.Float16 or VertexAttributeFormat.UNorm16 or VertexAttributeFormat.SNorm16 or VertexAttributeFormat.UInt16 or VertexAttributeFormat.SInt16 => 2,
        _ => 1,
    };

    static float Decode(byte[] b, int o, VertexAttributeFormat f) => f switch
    {
        VertexAttributeFormat.Float32 => BitConverter.ToSingle(b, o),
        VertexAttributeFormat.Float16 => (float)BitConverter.ToHalf(b, o),
        VertexAttributeFormat.UNorm16 => BitConverter.ToUInt16(b, o) / 65535f,
        VertexAttributeFormat.SNorm16 => Math.Max(-1f, BitConverter.ToInt16(b, o) / 32767f),
        VertexAttributeFormat.UNorm8 => b[o] / 255f,
        VertexAttributeFormat.SNorm8 => Math.Max(-1f, (sbyte)b[o] / 127f),
        VertexAttributeFormat.UInt32 => BitConverter.ToUInt32(b, o),
        VertexAttributeFormat.SInt32 => BitConverter.ToInt32(b, o),
        VertexAttributeFormat.UInt16 => BitConverter.ToUInt16(b, o),
        VertexAttributeFormat.SInt16 => BitConverter.ToInt16(b, o),
        VertexAttributeFormat.UInt8 => b[o],
        _ => (sbyte)b[o],
    };

    // ---------------------------------------------------------------- textures

    static void Scan(string file)
    {
        var ab = AssetBundle.LoadFromFile(file);
        if (ab == null)
        {
            if (loaded == 0)       // refused and not among the game's own bundles read in Begin: a dump without it would stay incomplete
                throw new FileLoadException("texture pack not loaded: " + file);
            loaded--;
            return;
        }
        try
        {
            Names(ab, file);
        }
        finally
        {
            ab.Unload(true);
        }
    }

    // <name>_<kind>_<size>.png -> the largest size up to 512; is it a pack of ship textures
    static bool Names(AssetBundle ab, string file)
    {
        bool pack = false;
        foreach (var a in ab.GetAllAssetNames())
        {
            if (!a.StartsWith(TEXTURES, StringComparison.OrdinalIgnoreCase))
                continue;
            pack = true;
            var m = Regex.Match(a.Substring(TEXTURES.Length), @"^(.+)_(diffuse|glow)_(\d+)\.png$", RegexOptions.IgnoreCase);
            if (!m.Success || !wanted.Contains(m.Groups[1].Value.ToLowerInvariant()))
                continue;
            int size = int.Parse(m.Groups[3].Value);
            string key = m.Groups[1].Value.ToLowerInvariant() + "_" + m.Groups[2].Value.ToLowerInvariant();
            if (size <= 512 && (!found.TryGetValue(key, out var old) || old.size < size))
                found[key] = (size, a, file ?? LOADED + ab.Pointer.ToInt64());
        }
        return pack;
    }

    static void Load((string pack, List<(string key, string asset)> items) job)
    {
        AssetBundle ab = null;
        bool ours = !job.pack.StartsWith(LOADED, StringComparison.Ordinal);
        if (ours)
            ab = AssetBundle.LoadFromFile(job.pack);
        else
            foreach (var b in AssetBundle.GetAllLoadedAssetBundles_Native())
                if (b != null && LOADED + b.Pointer.ToInt64() == job.pack)
                    ab = b;
        if (ab == null)
            throw new FileLoadException("texture pack not loaded: " + job.pack);
        try
        {
            foreach (var (key, asset) in job.items)
            {
                var t = ab.LoadAsset(asset, Il2CppType.Of<Texture2D>())?.Cast<Texture2D>() ?? throw new FileLoadException("texture not loaded: " + asset);
                Write(t, Path.Combine(folder, "tex", key + ".jpg"));
                textures.Add(key);
            }
        }
        finally
        {
            if (ours)
                ab.Unload(true);
        }
    }

    static void Write(Texture2D t, string path)
    {
        var rt = RenderTexture.GetTemporary(t.width, t.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        var once = RenderTexture.active;
        Graphics.Blit(t, rt);
        RenderTexture.active = rt;
        var output = new Texture2D(t.width, t.height, TextureFormat.RGB24, false);
        output.ReadPixels(new Rect(0, 0, t.width, t.height), 0, 0);
        output.Apply(false);
        RenderTexture.active = once;
        RenderTexture.ReleaseTemporary(rt);
        File.WriteAllBytes(path, ImageConversion.EncodeToJPG(output, 88));
        UnityEngine.Object.Destroy(output);
    }

    static void Finish()
    {
        string d = Path.Combine(folder, "index.json");
        textures.Sort(StringComparer.Ordinal);
        File.WriteAllText(d + ".tmp", "{\"version\": \"" + version + "\",\n\"models\": {\n" + models + "\n},\n\"textures\": [\n"
            + string.Join(",\n", textures.Select(t => "  \"" + t + "\"")) + "\n]}\n");
        File.Move(d + ".tmp", d, true);
        models.Clear();
        found.Clear();
        Resources.UnloadUnusedAssets();
        state = 4;
        Log.LogInfo($"ship models: done, {textures.Count} textures");
    }

    static string F(float v) => v.ToString("0.###", CultureInfo.InvariantCulture);
}
