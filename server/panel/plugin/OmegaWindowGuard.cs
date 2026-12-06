// The Omega AutoTactic window opening by itself (user report 2026-11-27: "fix this bcz every time window open itself"). The client's
// UIAssistant (WindowIDAssistant) came up in every session without the player opening it (client logs: its resources are released at every
// logout). It now opens only from the player's own way: its top-menu icon (UIMainCenterNewSystem.OnClickMenuBtn, item "assistant") or the
// autopilot key F12 shortly before. Any other opening is skipped before the window is shown (a prefix on UIComponentSystem.RealShowWindow):
// the window stays loaded and hidden, and the next click opens it normally. The first few skipped openings write their call stack to the
// BepInEx log, so the trigger can be found; later ones are counted once a minute.
//   Live check 2026-11-27: the first version let the window open and hid it on the next frame (HideWindow). The client then showed it
//   again at once from its own window queue, the window asked the server for its settings on every showing (UIWindowUpdateRequest +
//   AutopilotInfoRequest, up to 40 a second) and flashed on the screen; skipping the showing itself leaves nothing to show again.
//   2026-11-28 ("почему снова открывается окно омега"): in the first session on a fresh save copy the window was on screen although the skip
//   had worked in other sessions, so something showed it past RealShowWindow. Second guard: twice a second, a visible Omega window (under
//   WindowRoot, active) that the player did not open is switched off by its own object (the window system is not told, so there is no queue
//   to loop) and logged with what was known (live: "on screen without the player ... open False, 68 s after the start"); a click on its icon
//   switches it on again and the client's toggle then opens or closes it as the client counts it. F12 lets the client toggle as before.
using System;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

public class OmegaWindowGuard : MonoBehaviour
{
    public OmegaWindowGuard(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string ITEM = "assistant";
    const float GRACE = 10f;                // a click's window may take a moment to load
    static float asked = -100f;
    static bool allowed;                    // the window on screen is the player's (icon / F12 within GRACE before it showed)
    static GameObject hidden;               // the window object this guard switched off (second guard)
    static int said, skipped, caught;
    float nextCount = 60f, nextLook;

    internal static void Apply(Harmony h)
    {
        var real = AccessTools.Method(typeof(UIComponentSystem), nameof(UIComponentSystem.RealShowWindow));
        var click = AccessTools.Method(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.OnClickMenuBtn));
        Plugin.Find(real, click);
        h.Patch(click, prefix: new HarmonyMethod(typeof(OmegaWindowGuard), nameof(Clicked)));
        h.Patch(real, prefix: new HarmonyMethod(typeof(OmegaWindowGuard), nameof(Showing)));
    }

    // the player's icon: the window this guard had switched off is switched on again and the client's own toggle runs as usual, so the
    // client's state (menu item, open window) follows the player (live 2026-11-28: with the toggle skipped, the next two clicks were needed
    // to close it)
    static void Clicked(FeatureItemVo __1)
    {
        try
        {
            if (__1 == null || __1.ItemID != ITEM)
                return;
            asked = Time.unscaledTime;
            if (hidden != null)
            {
                hidden.SetActive(true);
                hidden = null;
                Log?.LogInfo("Omega window: switched on again by its icon");
            }
        }
        catch (Exception)
        {
        }
    }

    // false: the window is not shown (nobody clicked its icon or pressed F12 just before)
    static bool Showing(WindowId __2)
    {
        if (__2 != WindowId.WindowIDAssistant)
            return true;
        if (Time.unscaledTime - asked <= GRACE)
        {
            allowed = true;
            hidden = null;
            return true;
        }
        skipped++;
        if (said++ < 3)
            Log?.LogInfo("Omega window: opening without the player skipped\n" + Environment.StackTrace);
        return false;
    }

    void Update()
    {
        try
        {
            if (Input.GetKeyDown(KeyCode.F12))
            {
                asked = Time.unscaledTime;
                hidden = null;                              // the client's own F12 toggle decides (a second press if it only closed it)
            }
            if (Time.unscaledTime >= nextLook)
            {
                nextLook = Time.unscaledTime + 0.5f;
                Look();
            }
            if (Time.unscaledTime < nextCount)
                return;
            nextCount = Time.unscaledTime + 60f;
            if (skipped > 0)
                Log?.LogInfo($"Omega window: {skipped} openings without the player skipped in the last minute");
            skipped = 0;
        }
        catch (Exception e)
        {
            Log?.LogWarning("Omega window: " + e.Message);
        }
    }

    // the second guard: the Omega window on screen without the player
    static void Look()
    {
        var zone = Game.ZoneScene;
        var ui = zone != null ? zone.GetComponent<UIComponent>() : null;
        if (ui == null || ui.AllWindowsDic == null)
            return;
        UIBaseWindow win = null;
        foreach (var kv in ui.AllWindowsDic)
            if ((WindowId)kv.Key == WindowId.WindowIDAssistant)
            {
                win = kv.Value;
                break;
            }
        var t = win?.UITransform;
        bool onScreen = t != null && t.gameObject.activeInHierarchy && UnderWindowRoot(t);
        if (!onScreen)
        {
            if (hidden == null)
                allowed = false;                            // closed (or never shown): the next showing needs the player again
            return;
        }
        if (allowed || Time.unscaledTime - asked <= GRACE)
            return;
        hidden = t.gameObject;
        hidden.SetActive(false);
        caught++;
        if (caught <= 3)
            Log?.LogInfo($"Omega window: on screen without the player (past RealShowWindow; open {win.IsOpen}, {Time.unscaledTime:0} s after the start, " +
                         $"last icon / F12 {(asked < 0 ? "never" : (Time.unscaledTime - asked).ToString("0") + " s ago")}): switched off");
    }

    static bool UnderWindowRoot(Transform t)
    {
        for (var p = t; p != null; p = p.parent)
            if (p.name == "WindowRoot")
                return true;
        return false;
    }

    // LiveCheck
    internal static string Report()
    {
        var zone = Game.ZoneScene;
        var ui = zone != null ? zone.GetComponent<UIComponent>() : null;
        UIBaseWindow win = null;
        if (ui?.AllWindowsDic != null)
            foreach (var kv in ui.AllWindowsDic)
                if ((WindowId)kv.Key == WindowId.WindowIDAssistant)
                    win = kv.Value;
        var t = win?.UITransform;
        return $"loaded {win != null}, open {(win != null && win.IsOpen)}, on screen {(t != null && t.gameObject.activeInHierarchy && UnderWindowRoot(t))}, " +
               $"switched off by the guard {hidden != null}, skipped {said}, caught {caught}";
    }
}
