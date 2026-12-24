// Clan Battle Station window: the countdown on a module being installed. Every clan member can install one module at a time, so several can run at
// once, but the client has a single timer for all slots (BattleStationBattleView._buildTimer): AddProgressBarCountdown stops the one before it, so
// only the last slot's overlay counted down and the others stood still until the server's next status, when a module finished (player report).
// The time itself was always right: ModuleVo.InstallationDuration is the real rest. This draws the other slots' overlays from it.
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

static class CbsTimers
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static bool stopped;                                   // after an error, for this session only: the client's own timer is left alone
    static readonly List<(Image overlay, ModuleVo module)> running = new();     // in slot order: the client's own timer is on the last one

    public static void Apply(Harmony h)
    {
        var refresh = AccessTools.DeclaredMethod(typeof(BattleStationBattleView), nameof(BattleStationBattleView.RefreshInstallation));
        var add = AccessTools.DeclaredMethod(typeof(BattleStationBattleView), nameof(BattleStationBattleView.AddProgressBarCountdown));
        Plugin.Find(refresh, add);
        h.Patch(refresh, prefix: new HarmonyMethod(typeof(CbsTimers), nameof(BeforeRefresh)));
        h.Patch(add, postfix: new HarmonyMethod(typeof(CbsTimers), nameof(Added)));
    }

    // The slots are drawn again: the modules still being installed are added again below.
    static void BeforeRefresh() => running.Clear();

    static void Added(Image __0, ModuleVo __1)
    {
        if (!stopped && __0 != null && __1 != null)
            running.Add((__0, __1));
    }

    internal static void Draw()
    {
        if (stopped || running.Count == 0)
            return;
        try
        {
            int n = running.Count;
            if (BattleStationBattleView._buildTimer != null)
                n--;                                       // the last slot: the client counts it down itself
            for (int i = 0; i < n; i++)
            {
                var (overlay, module) = running[i];
                if (overlay == null || !overlay.gameObject.activeInHierarchy)
                    continue;                              // window closed, or this one is done
                int left = module.InstallationDuration;
                if (left <= 0)
                {
                    overlay.gameObject.SetActive(false);   // as the client does when its own timer ends
                    continue;
                }
                overlay.fillAmount = left / (float)Math.Max(1, module.InstallationSecondsTotal);
                var text = overlay.GetComponentInChildren<TMP_Text>();
                if (text != null)
                    text.text = TimeHelper.FormatTime(left);
            }
        }
        catch (Exception e)
        {
            stopped = true;
            running.Clear();
            Log.LogError("CBS installation timers stopped for this session: " + e);
        }
    }
}

public class CbsTimerWatcher : MonoBehaviour
{
    public CbsTimerWatcher(IntPtr p) : base(p) { }

    float next;

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.25f;
        CbsTimers.Draw();
    }
}
