// Several clients on one computer (player report 2026-12-13: three clients in auto mode at once, "sometimes the entire PC slows down").
//   Background frame rate: the client draws as many frames as it can (~250 FPS on the reporter's FPS counter) even when its window is in the
//   background, so three clients kept the CPU and the GPU busy with frames nobody looks at. While the game window does not have the focus
//   (another client or program in front, minimized) the client is held to BackgroundFps; with the focus the game's own frame settings return.
//   Web view cache: every client's Chromium (3D WebView: the login page and the web windows) used the same cache folder; the second and third
//   ones could not take it ("Unable to move the cache: Access denied (0x5)", "Shader Cache Creation failed: -2" in their logs) and ran
//   without a disk and shader cache. The first client keeps the usual folder, each further one gets a folder of its own (chromium-cache-N),
//   chosen with a lock file that the process holds until it closes (a crashed client frees its slot).
// Settings: BepInEx/config/openorbit.patch.cfg [Performance].
using System;
using System.IO;
using BepInEx.Configuration;
using UnityEngine;

namespace OpenOrbit;

public class BackgroundFps : MonoBehaviour
{
    public BackgroundFps(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    internal static ConfigEntry<int> Fps;
    static bool capped, stopped;
    static int savedRate, savedVsync;

    internal static void Setup(ConfigFile c)
    {
        Fps = c.Bind("Performance", "BackgroundFps", 30, "Frame rate limit while the game window does not have the focus (another client or program "
            + "in front, minimized). Saves CPU and GPU when several clients run at once. 0: no limit.");
    }

    void Update()
    {
        if (stopped)
            return;
        try
        {
            int cap = Fps.Value;
            bool background = cap > 0 && !Application.isFocused;
            if (background && !capped)
            {
                savedRate = Application.targetFrameRate;
                savedVsync = QualitySettings.vSyncCount;
                QualitySettings.vSyncCount = 0;                     // with vSync on, targetFrameRate is ignored
                Application.targetFrameRate = cap;
                capped = true;
            }
            else if (!background && capped)
            {
                QualitySettings.vSyncCount = savedVsync;
                Application.targetFrameRate = savedRate;
                capped = false;
            }
            else if (capped && (Application.targetFrameRate != cap || QualitySettings.vSyncCount != 0))
            {
                // the game changed its frame settings meanwhile (its settings window): they apply once the window has the focus again
                if (Application.targetFrameRate != cap)
                    savedRate = Application.targetFrameRate;
                if (QualitySettings.vSyncCount != 0)
                    savedVsync = QualitySettings.vSyncCount;
                QualitySettings.vSyncCount = 0;
                Application.targetFrameRate = cap;
            }
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("background frame rate stopped for this session: " + e);
        }
    }
}

static class WebViewCache
{
    internal static BepInEx.Logging.ManualLogSource Log;
    const int Slots = 16;
    static FileStream held;            // kept open (and locked) while the client runs

    // Before the first web view starts (the plugin loads before the login page): the cache folder of this client.
    internal static void Apply()
    {
        string root = Path.Combine(DataFolder(), "Vuplex.WebView");
        Directory.CreateDirectory(root);
        for (int i = 0; i < Slots; i++)
        {
            try
            {
                held = new FileStream(Path.Combine(root, "openorbit-client-" + i + ".lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
            }
            catch (IOException)
            {
                continue;                      // another client holds this slot
            }
            if (i > 0)
            {
                string cache = Path.Combine(root, "chromium-cache-" + i);
                Directory.CreateDirectory(cache);
                Vuplex.WebView.StandaloneWebView.SetCachePath(cache);
                Log.LogInfo("web view cache of this client: " + cache);
            }
            return;
        }
        Log.LogWarning("web view cache: all " + Slots + " slots are taken, this client shares the usual folder");
    }

    // Application.persistentDataPath (…/AppData/LocalLow/Bigpoint/DarkOrbit), where 3D WebView keeps its cache
    static string DataFolder()
    {
        try
        {
            string p = Application.persistentDataPath;
            if (!string.IsNullOrEmpty(p))
                return p;
        }
        catch { }
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        return Path.Combine(Path.GetDirectoryName(local), "LocalLow", "Bigpoint", "DarkOrbit");
    }
}
