// The image and sound files of a mod, as the numbers Unity needs. No Unity type here: the format is checked before anything is created.
// DDS: BC1, BC3, BC4, BC5, BC7 or 8-bit RGBA/BGRA with its mip levels, the rows from bottom to top as Unity stores them (texconv -vflip).
// WAV: PCM of 8, 16, 24 or 32 bits or 32-bit float.
using System;
using System.IO;

namespace OpenOrbit;

enum DdsFormat { BC1, BC3, BC4, BC5, BC7, RGBA32, BGRA32 }

sealed class DdsImage
{
    internal int Width, Height, Mips;
    internal DdsFormat Format;
    internal byte[] Data;               // all mip levels, the largest first

    internal static DdsImage Read(string path) => Parse(File.ReadAllBytes(path));

    internal static DdsImage Parse(byte[] b)
    {
        if (b.Length < 128 || BitConverter.ToUInt32(b, 0) != 0x20534444 || BitConverter.ToInt32(b, 4) != 124)
            throw new InvalidDataException("not a DDS file");
        var d = new DdsImage { Height = BitConverter.ToInt32(b, 12), Width = BitConverter.ToInt32(b, 16), Mips = Math.Max(1, BitConverter.ToInt32(b, 28)) };
        uint code = BitConverter.ToUInt32(b, 84), caps2 = BitConverter.ToUInt32(b, 112);
        int start = 128;
        if (code == Code("DX10"))
        {
            if (b.Length < 148)
                throw new InvalidDataException("the DDS header is cut off");
            start = 148;
            if (BitConverter.ToInt32(b, 132) != 3 || BitConverter.ToInt32(b, 140) > 1)          // some tools write 0 for a single image
                throw new InvalidDataException("only plain 2D textures are supported");
            d.Format = BitConverter.ToInt32(b, 128) switch     // DXGI_FORMAT: typeless, UNORM or UNORM_SRGB (the client's texture decides which one is used)
            {
                70 or 71 or 72 => DdsFormat.BC1,
                76 or 77 or 78 => DdsFormat.BC3,
                79 or 80 => DdsFormat.BC4,
                82 or 83 => DdsFormat.BC5,
                97 or 98 or 99 => DdsFormat.BC7,
                28 or 29 => DdsFormat.RGBA32,
                87 or 91 => DdsFormat.BGRA32,
                int f => throw new InvalidDataException("DXGI format " + f + " is not supported"),
            };
        }
        else if (code == Code("DXT1"))
            d.Format = DdsFormat.BC1;
        else if (code == Code("DXT5"))
            d.Format = DdsFormat.BC3;
        else if (code == Code("ATI1") || code == Code("BC4U"))
            d.Format = DdsFormat.BC4;
        else if (code == Code("ATI2") || code == Code("BC5U"))
            d.Format = DdsFormat.BC5;
        else
            throw new InvalidDataException("the DDS format is not supported");
        if ((caps2 & 0x200200) != 0)
            throw new InvalidDataException("only plain 2D textures are supported");
        if (d.Width < 1 || d.Height < 1 || d.Width > 16384 || d.Height > 16384 || d.Mips > 15)
            throw new InvalidDataException("bad size");
        bool blocks = d.Format < DdsFormat.RGBA32;
        if (blocks && ((d.Width | d.Height) & 3) != 0)
            throw new InvalidDataException("the size of a compressed texture must be a multiple of 4");
        long size = 0;
        for (int i = 0, w = d.Width, h = d.Height; i < d.Mips; i++, w = Math.Max(1, w / 2), h = Math.Max(1, h / 2))
            size += blocks ? (long)((w + 3) / 4) * ((h + 3) / 4) * (d.Format is DdsFormat.BC1 or DdsFormat.BC4 ? 8 : 16) : 4L * w * h;
        if (d.Mips > 1 + (int)Math.Log2(Math.Max(d.Width, d.Height)) || b.Length - start < size)
            throw new InvalidDataException("the DDS data does not match its size and mip levels");
        d.Data = new byte[size];
        Buffer.BlockCopy(b, start, d.Data, 0, (int)size);
        return d;
    }

    static uint Code(string s) => (uint)(s[0] | s[1] << 8 | s[2] << 16 | s[3] << 24);
}

sealed class WavSound
{
    internal int Channels, Rate, Frames;
    internal float[] Samples;

    internal static WavSound Read(string path) => Parse(File.ReadAllBytes(path));

    internal static WavSound Parse(byte[] b)
    {
        if (b.Length < 12 || Tag(b, 0) != "RIFF" || Tag(b, 8) != "WAVE")
            throw new InvalidDataException("not a WAV file");
        var w = new WavSound();
        int kind = 0, bits = 0;
        for (long p = 12; p + 8 <= b.Length;)
        {
            string tag = Tag(b, (int)p);
            long n = BitConverter.ToUInt32(b, (int)p + 4), at = p + 8;
            if (tag == "fmt " && n >= 16 && at + n <= b.Length)
            {
                kind = BitConverter.ToUInt16(b, (int)at);
                w.Channels = BitConverter.ToUInt16(b, (int)at + 2);
                w.Rate = BitConverter.ToInt32(b, (int)at + 4);
                bits = BitConverter.ToUInt16(b, (int)at + 14);
                if (kind == 0xFFFE && n >= 40)
                    kind = BitConverter.ToUInt16(b, (int)at + 24);      // WAVE_FORMAT_EXTENSIBLE: the format is in the sub-format
            }
            else if (tag == "data" && w.Channels > 0)
            {
                bool real = kind == 3 && bits == 32;
                if (!real && (kind != 1 || bits is not (8 or 16 or 24 or 32)) || w.Channels > 8 || w.Rate < 1000 || w.Rate > 192000)
                    throw new InvalidDataException("only PCM and 32-bit float WAV files are supported");
                int step = bits / 8;
                w.Frames = (int)(Math.Min(n, b.Length - at) / (step * w.Channels));
                if (w.Frames == 0)
                    throw new InvalidDataException("the WAV file has no sound");
                w.Samples = new float[w.Frames * w.Channels];
                for (int i = 0, q = (int)at; i < w.Samples.Length; i++, q += step)
                    w.Samples[i] = real ? BitConverter.ToSingle(b, q) : bits switch
                    {
                        8 => (b[q] - 128) / 128f,
                        16 => BitConverter.ToInt16(b, q) / 32768f,
                        24 => (b[q] << 8 | b[q + 1] << 16 | b[q + 2] << 24) / 2147483648f,
                        _ => BitConverter.ToInt32(b, q) / 2147483648f,
                    };
                return w;
            }
            p = at + n + (n & 1);
        }
        throw new InvalidDataException("the WAV file has no sound");
    }

    static string Tag(byte[] b, int i) => System.Text.Encoding.ASCII.GetString(b, i, 4);
}
