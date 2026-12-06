// A one-shot "Start" on the client's launch screen (2026-11-23: checking a new client from the logs while nobody is at the computer;
// the client's own Autostart setting stays as the player set it). If BepInEx/openorbit/start_once.txt exists when the launch screen is
// ready (the web login data has arrived), the plugin calls the Start button's own GameLoadingManager.StartGame() once and deletes the
// file. Without the file it stops looking after two minutes and nothing changes.
using System;
using System.IO;
using BepInEx;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

public class StartOnce : MonoBehaviour
{
    public StartOnce(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    float next, readySince = -1f;

    static string Trigger() => Path.Combine(Paths.BepInExRootPath, "openorbit", "start_once.txt");

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 1f;
        try
        {
            if (!File.Exists(Trigger()))
            {
                if (Time.unscaledTime > 120f)
                    enabled = false;                                   // no trigger: nothing to do in this session
                return;
            }
            var m = UnityEngine.Object.FindObjectOfType<GameLoadingManager>();
            if (m == null || m.loginData == null)
            {
                readySince = -1f;
                return;
            }
            if (readySince < 0f)
                readySince = Time.unscaledTime;
            if (Time.unscaledTime - readySince < 3f)                   // let the launch screen settle
                return;
            File.Delete(Trigger());
            enabled = false;
            Log?.LogInfo("start once: pressing Start on the launch screen (start_once.txt)");
            m.StartGame();
        }
        catch (Exception e)
        {
            Log?.LogWarning("start once: " + e.Message);
            enabled = false;
        }
    }
}
