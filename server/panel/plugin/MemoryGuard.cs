// Memory watch for long sessions (issue #45: the 32-bit client died with a null-buffer write at ~4 GB of address space in UnityPlayer.dll after
// hours of auto mode). The crash is inside the closed engine and cannot be fixed here, so this only (1) records the client's memory once a minute to
// BepInEx/openorbit/memory.log, so a leak can be seen and tied to events, and (2) lets Unity free unused assets now and then
// (Resources.UnloadUnusedAssets + the IL2CPP garbage collector): every CleanupMinutes, and sooner when the process passes PressureMB.
// PressureMB and WarnMB are compared with the virtual size (the used address space): that is what ran out in #45 (~3996 MB virtual), and the
// private bytes stay well below it.
// Every cleanup logs the memory before and after, so the log also shows whether it helps. Settings: BepInEx/config/openorbit.patch.cfg [Memory].
using System;
using System.Diagnostics;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using UnityEngine;
using UnityEngine.Profiling;

namespace OpenOrbit;

public class MemoryGuard : MonoBehaviour
{
    public MemoryGuard(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    internal static ConfigEntry<bool> Enabled, Cleanup;
    internal static ConfigEntry<int> LogSeconds, CleanupMinutes, PressureMB, WarnMB;

    static string file;
    static float nextLog, lastCleanup, lastWarn = -1000f;      // lastWarn: the first warning is not held back for 5 minutes
    static bool started, stopped;      // stopped: after an error, for this session only (the config file is left as it is)
    static long peak;

    internal static void Setup(ConfigFile c)
    {
        Enabled = c.Bind("Memory", "Enabled", true, "Write the client's memory use to BepInEx/openorbit/memory.log.");
        LogSeconds = c.Bind("Memory", "LogSeconds", 60, "Seconds between memory log lines.");
        Cleanup = c.Bind("Memory", "Cleanup", true, "Let Unity free unused assets and run the garbage collector now and then.");
        CleanupMinutes = c.Bind("Memory", "CleanupMinutes", 30, "Minutes between cleanups.");
        PressureMB = c.Bind("Memory", "PressureMB", 2800, "Clean up sooner (at most every 5 minutes) when the process's address space (virtual size) passes this many MB.");
        WarnMB = c.Bind("Memory", "WarnMB", 3400, "Log a warning when the process's address space (virtual size) passes this many MB (the 32-bit client has about 4096 MB).");
    }

    void Update()
    {
        if (!Enabled.Value || stopped)
            return;
        float now = Time.realtimeSinceStartup;
        try
        {
            if (!started)
            {
                started = true;
                string dir = Path.Combine(Paths.BepInExRootPath, "openorbit");
                Directory.CreateDirectory(dir);
                file = Path.Combine(dir, "memory.log");
                if (File.Exists(file) && new FileInfo(file).Length > 2_000_000)
                    File.Move(file, file + ".old", true);
                File.AppendAllText(file, "# " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " client started (32-bit: " + !Environment.Is64BitProcess + ")\n");
                nextLog = now + 10f;
                lastCleanup = now;
                return;
            }
            if (now < nextLog)
                return;
            nextLog = now + Math.Max(10, LogSeconds.Value);
            long mb = Virtual();
            if (mb > peak)
                peak = mb;
            Write("mem", mb);
            if (WarnMB.Value > 0 && mb >= WarnMB.Value && now - lastWarn > 300f)
            {
                lastWarn = now;
                Log.LogWarning("client address space is " + mb + " MB, close to the 32-bit limit (~4096 MB): restart the client soon");
                Write("WARNING near the limit", mb);
            }
            if (Cleanup.Value)
            {
                float since = now - lastCleanup;
                bool due = since >= Math.Max(1, CleanupMinutes.Value) * 60f;
                bool pressure = PressureMB.Value > 0 && mb >= PressureMB.Value && since >= 300f;
                if (due || pressure)
                    Clean(now, mb, pressure ? "pressure" : "timer");
            }
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("memory watch stopped for this session: " + e);
        }
    }

    static void Clean(float now, long before, string why)
    {
        lastCleanup = now;
        Resources.UnloadUnusedAssets();
        Il2CppSystem.GC.Collect();
        // UnloadUnusedAssets works over the next frames: the result is read at the following log lines ("mem")
        Write("cleanup (" + why + ")", before);
        nextLog = Math.Min(nextLog, now + 15f);
    }

    static long Virtual()
    {
        using var p = Process.GetCurrentProcess();
        return p.VirtualMemorySize64 / 1048576;
    }

    static void Write(string what, long virt)
    {
        long unity = 0, reserved = 0, mono = 0;
        try
        {
            unity = Profiler.GetTotalAllocatedMemoryLong() / 1048576;
            reserved = Profiler.GetTotalReservedMemoryLong() / 1048576;
            mono = Profiler.GetMonoUsedSizeLong() / 1048576;
        }
        catch { }
        long mb = 0;
        try
        {
            using var p = Process.GetCurrentProcess();
            mb = p.PrivateMemorySize64 / 1048576;
        }
        catch { }
        File.AppendAllText(file, DateTime.Now.ToString("HH:mm:ss") + " " + what + " private=" + mb + "MB virtual=" + virt + "MB unity=" + unity + "MB reserved=" + reserved
            + "MB mono=" + mono + "MB peak(virtual)=" + peak + "MB t=" + (int)Time.realtimeSinceStartup + "s\n");
    }
}
