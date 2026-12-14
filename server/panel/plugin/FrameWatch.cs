// Slow frames and where they go (player report 2026-12-13: "intermittent lag", single frames of 1.4 s on the FPS counter, no pattern).
//   Frame log (on by default, nearly free): every frame longer than SpikeMs is written to BepInEx/openorbit/frames.log with the time, whether
//   the window had the focus and the IL2CPP garbage collections since the last line, so a player's lag can be matched with what happened.
//   Sampling profiler (off by default, [Diagnostics] Profiler = true): a background thread stops the game's main thread SampleHz times a
//   second, reads its instruction pointer and walks the EBP chain (IL2CPP and Unity code keep frame pointers on x86), and resumes it. The
//   stacks of every slow frame go to BepInEx/openorbit/profile.log, and every ReportMinutes the most frequent stacks of all frames. Addresses
//   are written as module+offset (GA = GameAssembly.dll, UP = UnityPlayer.dll); tools/il2cpp/profile_report.py turns the GA ones into
//   method names with the client's metadata. Between SuspendThread and ResumeThread the sampler neither allocates nor takes a lock: the
//   stopped thread may hold the heap or the runtime's locks.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using BepInEx;
using BepInEx.Configuration;
using UnityEngine;

namespace OpenOrbit;

public class FrameWatch : MonoBehaviour
{
    public FrameWatch(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    internal static ConfigEntry<bool> FrameLog, Profiler;
    internal static ConfigEntry<int> SpikeMs, SampleHz, ReportMinutes;

    static string dir, frameFile;
    static bool started, stopped;
    static int lastGc;
    static float lastSpikeLine;
    internal static volatile int Frame;              // the main thread's frame counter (the sampler tags its samples with it)

    internal static void Setup(ConfigFile c)
    {
        FrameLog = c.Bind("Diagnostics", "FrameLog", true, "Write frames longer than SpikeMs to BepInEx/openorbit/frames.log.");
        SpikeMs = c.Bind("Diagnostics", "SpikeMs", 250, "A frame longer than this many milliseconds is a slow frame.");
        Profiler = c.Bind("Diagnostics", "Profiler", false, "Sample the game's main thread and write the stacks of slow frames to "
            + "BepInEx/openorbit/profile.log (costs a few percent of frame time; for finding the cause of lag).");
        SampleHz = c.Bind("Diagnostics", "SampleHz", 1000, "Profiler samples per second.");
        ReportMinutes = c.Bind("Diagnostics", "ReportMinutes", 5, "Minutes between the profiler's reports of the most frequent stacks of all frames.");
    }

    void Update()
    {
        if (stopped)
            return;
        try
        {
            if (!started)
            {
                started = true;
                dir = Path.Combine(Paths.BepInExRootPath, "openorbit");
                Directory.CreateDirectory(dir);
                frameFile = Path.Combine(dir, "frames.log");
                if (File.Exists(frameFile) && new FileInfo(frameFile).Length > 1_000_000)
                    File.Move(frameFile, frameFile + ".old", true);
                lastGc = Il2CppSystem.GC.CollectionCount(0);
                if (Profiler.Value)
                    Sampler.Start(dir, Math.Clamp(SampleHz.Value, 50, 2000), Math.Max(1, ReportMinutes.Value), Log);
                Frame++;
                return;
            }
            float ms = Time.unscaledDeltaTime * 1000f;
            int frame = Frame;
            if (ms >= SpikeMs.Value && Time.realtimeSinceStartup > 30f)       // the loading at start-up is not lag
            {
                int gc = Il2CppSystem.GC.CollectionCount(0);
                if (FrameLog.Value && Time.realtimeSinceStartup - lastSpikeLine >= 0.5f)
                {
                    lastSpikeLine = Time.realtimeSinceStartup;
                    File.AppendAllText(frameFile, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " slow frame " + (int)ms + " ms, focus "
                        + Application.isFocused + ", gc " + (gc - lastGc) + ", frame " + frame + ", t=" + (int)Time.realtimeSinceStartup + "s\n");
                }
                lastGc = gc;
                Sampler.Spike(frame, ms);
            }
            Frame = frame + 1;
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("frame watch stopped for this session: " + e);
        }
    }
}

static class Sampler
{
    const int MaxDepth = 24, Ring = 16384, ContextSize = 716, CtxEbp = 180, CtxEip = 184, CtxEsp = 196;
    const uint ContextControl = 0x00010001;

    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("kernel32.dll")] static extern IntPtr OpenThread(uint access, bool inherit, uint id);
    [DllImport("kernel32.dll")] static extern uint SuspendThread(IntPtr thread);
    [DllImport("kernel32.dll")] static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll")] static extern bool GetThreadContext(IntPtr thread, IntPtr context);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll")] static extern bool ReadProcessMemory(IntPtr process, IntPtr address, IntPtr buffer, IntPtr size, out IntPtr read);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandle(string name);
    [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);

    static readonly uint[] stacks = new uint[Ring * MaxDepth];
    static readonly int[] depths = new int[Ring], frames = new int[Ring];
    static long written;                              // samples written so far (ring position = written % Ring)
    static readonly Queue<(int frame, float ms)> spikes = new();
    static IntPtr thread, context, word;
    static uint gaBase, gaEnd, upBase, upEnd;
    static string profileFile;
    static BepInEx.Logging.ManualLogSource log;
    static readonly Dictionary<string, int> period = new();
    static long periodSamples;

    internal static void Start(string dir, int hz, int reportMinutes, BepInEx.Logging.ManualLogSource l)
    {
        log = l;
        profileFile = Path.Combine(dir, "profile.log");
        thread = OpenThread(0x0002 | 0x0008 | 0x0040, false, GetCurrentThreadId());     // suspend/resume, get context, query
        if (thread == IntPtr.Zero)
            throw new InvalidOperationException("OpenThread failed");
        context = Marshal.AllocHGlobal(ContextSize);
        word = Marshal.AllocHGlobal(4);
        Module("GameAssembly.dll", out gaBase, out gaEnd);
        Module("UnityPlayer.dll", out upBase, out upEnd);
        timeBeginPeriod(1);
        var head = new StringBuilder("# " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " profiler started, " + hz + " Hz\n");
        foreach (ProcessModule m in Process.GetCurrentProcess().Modules)       // for naming the other addresses (ntdll, d3d11 …)
            head.Append("# module ").Append(m.ModuleName).Append(' ').Append(m.BaseAddress.ToInt32().ToString("x")).Append(' ')
                .Append(m.ModuleMemorySize.ToString("x")).Append('\n');
        File.AppendAllText(profileFile, head.ToString());
        var t = new Thread(() => Loop(hz, reportMinutes)) { IsBackground = true, Name = "openorbit-sampler", Priority = System.Threading.ThreadPriority.Highest };
        t.Start();
        log.LogInfo("profiler: sampling the main thread at " + hz + " Hz, " + profileFile);
    }

    static void Module(string name, out uint start, out uint end)
    {
        start = (uint)GetModuleHandle(name).ToInt32();
        end = start;
        foreach (ProcessModule m in Process.GetCurrentProcess().Modules)
            if (string.Equals(m.ModuleName, name, StringComparison.OrdinalIgnoreCase))
                end = start + (uint)m.ModuleMemorySize;
    }

    internal static void Spike(int frame, float ms)
    {
        if (context == IntPtr.Zero)
            return;
        lock (spikes)
            spikes.Enqueue((frame, ms));
    }

    static void Loop(int hz, int reportMinutes)
    {
        var clock = Stopwatch.StartNew();
        double step = 1000.0 / hz, next = 0;
        long nextReport = reportMinutes * 60_000L;
        try
        {
            while (true)
            {
                Sample();
                if (written - reported >= 1000)
                    Fold();
                while (true)
                {
                    (int frame, float ms) s;
                    lock (spikes)
                    {
                        if (spikes.Count == 0)
                            break;
                        s = spikes.Dequeue();
                    }
                    WriteSpike(s.frame, s.ms);
                }
                if (clock.ElapsedMilliseconds >= nextReport)
                {
                    nextReport += reportMinutes * 60_000L;
                    WriteReport();
                }
                next += step;
                double wait = next - clock.Elapsed.TotalMilliseconds;
                if (wait >= 1)
                    Thread.Sleep((int)wait);
                else if (wait < -100)
                    next = clock.Elapsed.TotalMilliseconds;     // fell behind (the system was busy): no burst of samples to catch up
            }
        }
        catch (Exception e)
        {
            log.LogError("profiler stopped: " + e);
        }
    }

    // no allocation and no lock between SuspendThread and ResumeThread
    static void Sample()
    {
        long slot = written % Ring;
        int at = (int)slot * MaxDepth, n = 0;
        int frame = FrameWatch.Frame;
        if (SuspendThread(thread) == 0xFFFFFFFF)
            return;
        try
        {
            Marshal.WriteInt32(context, 0, unchecked((int)ContextControl));
            if (!GetThreadContext(thread, context))
                return;
            uint eip = (uint)Marshal.ReadInt32(context, CtxEip), ebp = (uint)Marshal.ReadInt32(context, CtxEbp);
            uint esp = (uint)Marshal.ReadInt32(context, CtxEsp);
            stacks[at + n++] = eip;
            while (n < MaxDepth && ebp >= esp && ebp - esp < 0x400000 && (ebp & 3) == 0)
            {
                uint ret = Read(ebp + 4), up = Read(ebp);
                if (ret == 0)
                    break;
                stacks[at + n++] = ret;
                if (up <= ebp)
                    break;
                ebp = up;
            }
        }
        finally
        {
            ResumeThread(thread);
        }
        depths[slot] = n;
        frames[slot] = frame;
        written++;
    }

    static uint Read(uint address)
    {
        if (!ReadProcessMemory(GetCurrentProcess(), new IntPtr(unchecked((int)address)), word, new IntPtr(4), out IntPtr read) || read.ToInt32() != 4)
            return 0;
        return (uint)Marshal.ReadInt32(word);
    }

    static string Name(uint a)
    {
        if (a >= gaBase && a < gaEnd)
            return "GA+" + (a - gaBase).ToString("x");
        if (a >= upBase && a < upEnd)
            return "UP+" + (a - upBase).ToString("x");
        return "0x" + a.ToString("x");
    }

    static string Key(long slot, int depth)
    {
        var sb = new StringBuilder();
        int at = (int)slot * MaxDepth, n = Math.Min(depth, depths[slot]);
        for (int i = 0; i < n; i++)
            sb.Append(i == 0 ? "" : " < ").Append(Name(stacks[at + i]));
        return sb.ToString();
    }

    static void WriteSpike(int frame, float ms)
    {
        var count = new Dictionary<string, int>();
        int total = 0;
        long end = written, start = Math.Max(0, end - Ring);
        for (long i = start; i < end; i++)
        {
            long slot = i % Ring;
            if (frames[slot] != frame)
                continue;
            string k = Key(slot, MaxDepth);
            count[k] = count.GetValueOrDefault(k) + 1;
            total++;
        }
        var sb = new StringBuilder();
        sb.Append("\n## ").Append(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff")).Append(" slow frame ").Append((int)ms).Append(" ms, frame ")
          .Append(frame).Append(", ").Append(total).Append(" samples\n");
        foreach (var kv in count.OrderByDescending(kv => kv.Value).Take(40))
            sb.Append(kv.Value).Append("  ").Append(kv.Key).Append('\n');
        File.AppendAllText(profileFile, sb.ToString());
    }

    static long reported;

    // the samples since the last fold into the period's counts (the ring holds only the last ~16 s)
    static void Fold()
    {
        long end = written, start = Math.Max(reported, end - Ring);
        for (long i = start; i < end; i++)
        {
            string k = Key(i % Ring, 12);
            period[k] = period.GetValueOrDefault(k) + 1;
            periodSamples++;
        }
        reported = end;
    }

    static void WriteReport()
    {
        Fold();
        var sb = new StringBuilder();
        sb.Append("\n## ").Append(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")).Append(" all frames, ").Append(periodSamples).Append(" samples\n");
        foreach (var kv in period.OrderByDescending(kv => kv.Value).Take(150))
            sb.Append(kv.Value).Append("  ").Append(kv.Key).Append('\n');
        File.AppendAllText(profileFile, sb.ToString());
        period.Clear();
        periodSamples = 0;
    }
}
