// The Dispatch window without its GATE tab (user request 2026-11-23: "удали полностью из игры кнопку", the ТЕЛЕПОРТ tab). The tab's
// button (UIDispatch prefab: body/oneLevelTabRow/_gateBtn, the view's GateBtnButton; read with tools/uatree) is switched off whenever
// the window is shown and kept off while it is open; a window opened on that tab (its select image _gateBtnSelectImg is on) is turned to
// the RETRIEVER tab with that tab's own button, so the retriever list shows. The server side of gate dispatch stays: nothing reaches it.
// A window that was closed is a disposed entity whose own getters throw (live 2026-11-23 and 11-28: "the GATE tab could not be hidden:
// System.NullReferenceException" from the client's get_View after the Expedition window was closed): it is let go quietly (IsDisposed), a
// view not built yet is looked at again, and only a window that keeps failing is given up with one warning.
using System;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

public class DispatchNoGate : MonoBehaviour
{
    public DispatchNoGate(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const int TRIES = 5;                    // failures in a row before a window is given up
    static UIDispatch window;
    static float next;
    static int misses;
    static bool logged, failed;

    internal static void Apply(Harmony h)
    {
        var m = AccessTools.Method(typeof(UIDispatchSystem), "ShowWindow");
        if (m == null)
            throw new MissingMethodException("UIDispatchSystem.ShowWindow");
        h.Patch(m, postfix: new HarmonyMethod(typeof(DispatchNoGate), nameof(Shown)));
    }

    static void Shown(object __0)
    {
        if (__0 is UIDispatch w)
        {
            window = w;
            misses = 0;
            Hide();
        }
    }

    void LateUpdate()
    {
        if (window == null || Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.2f;                    // the window's own refresh may switch the tab on again
        Hide();
    }

    static void Hide()
    {
        var w = window;
        if (w == null)
            return;
        string step = "state";
        try
        {
            if (w.IsDisposed)                               // closed: nothing to watch until the next ShowWindow
            {
                window = null;
                return;
            }
            step = "view";
            var v = w.View;
            var gate = v != null ? v.GateBtnButton : null;
            if (gate == null)                               // its view destroyed (Unity null) or not built yet: looked at again
            {
                Miss(step, null);
                return;
            }
            step = "tab";
            var mark = v.GateBtnSelectImgImage;
            bool onGate = mark != null && mark.gameObject.activeSelf;
            if (gate.gameObject.activeSelf)
            {
                gate.gameObject.SetActive(false);
                if (!logged)
                {
                    logged = true;
                    Log?.LogInfo("dispatch: GATE tab hidden");
                }
            }
            step = "retriever tab";
            if (onGate && v.RetrieverBtnButton != null)
                v.RetrieverBtnButton.onClick.Invoke();
            misses = 0;
        }
        catch (Exception e)
        {
            Miss(step, e);
        }
    }

    // LiveCheck
    internal static string Report()
    {
        string state;
        try
        {
            state = window == null ? "no window watched" : window.IsDisposed ? "watching a disposed window" : "watching the open window";
        }
        catch (Exception e)
        {
            state = "window state error " + e.Message.Split('\n')[0];
        }
        return $"{state}, misses {misses}, warned {failed}";
    }

    static void Miss(string step, Exception e)
    {
        bool gone = false;
        try
        {
            gone = window == null || window.IsDisposed;
        }
        catch (Exception)
        {
            gone = true;
        }
        if (gone || ++misses >= TRIES)
        {
            if (!gone && e != null && !failed)              // no button at all (gate null) is nothing to hide: let go quietly
            {
                failed = true;
                Log?.LogWarning($"dispatch: the GATE tab could not be hidden ({step}, {TRIES} tries): " + e.Message.Split('\n')[0]);
            }
            window = null;
            misses = 0;
        }
    }
}
