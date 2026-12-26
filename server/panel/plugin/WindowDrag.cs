// Moving windows that change their size (player report: the admin window cannot be moved to the right side). Found by disassembling the client
// (DragWindow, PositionHelper.DragFeatureToUIPos): when a window is dropped the client moves it back until it fits on the screen, but with the size the
// window had when it was first shown (DragWindow.Start, sourceUISize). A page can have another width (UIAdminToolsSystem.SetWindowSize: 1050 or 612),
// and the window's zoom is not counted either: a window that is smaller now stops short of the right and bottom edges, a larger one can be dropped
// partly outside.
// W1 DragEnd, before: sourceUISize = the size the window has now, zoom included; the client's own check then does the rest.
// W2 DragEnd, after: the place is remembered. When a page changes the window's size later, the window moves just enough to stay on the screen, and goes
//    back to where the player dropped it when it fits there again. A window that the client itself moved since then is left alone.
// The chat's window has its own check in the client, which uses the current size.
using System;
using System.Collections.Generic;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class WindowDrag
{
    sealed class Dropped
    {
        public RectTransform Window, Panel;                // the part that moves; the part that has the window's size (the header's parent)
        public Vector2 Size, Place, Now;                   // the panel's size, where the player dropped the window, where it was put last
        public float Zoom;
    }

    internal static ManualLogSource Log;
    static readonly Dictionary<IntPtr, Dropped> dropped = new();
    static readonly List<IntPtr> gone = new();

    internal static void Apply(Harmony h)
    {
        var end = AccessTools.DeclaredMethod(typeof(DragWindow), nameof(DragWindow.DragEnd));
        Plugin.Find(end);
        h.Patch(end, prefix: new HarmonyMethod(typeof(WindowDrag), nameof(UseCurrentSize)), postfix: new HarmonyMethod(typeof(WindowDrag), nameof(Remember)));
    }

    static RectTransform Panel(DragWindow drag) => drag.transform.parent?.TryCast<RectTransform>();

    // The panel's scale as seen from the space the window is placed in: the zoom may be on the window or on the panel
    static float Zoom(RectTransform window, RectTransform panel) => panel.lossyScale.x / window.parent.lossyScale.x;

    static void UseCurrentSize(DragWindow __instance)
    {
        try
        {
            RectTransform window = __instance._targetObject, panel = Panel(__instance);
            if (window == null || panel == null || __instance._adjustScale <= 0f)
                return;
            // DragEnd multiplies it by _adjustScale, the scale Start gave the window: Zoom has it already
            __instance.sourceUISize = panel.sizeDelta * (Zoom(window, panel) / __instance._adjustScale);
        }
        catch (Exception e)
        {
            Log?.LogError("window drag (size): " + e);
        }
    }

    static void Remember(DragWindow __instance)
    {
        try
        {
            RectTransform window = __instance._targetObject, panel = Panel(__instance);
            if (window == null || panel == null || __instance._itemVo?.FeatureWindowVo?.WindowType == "chat")
                return;
            var place = window.anchoredPosition;
            dropped[window.Pointer] = new Dropped
            {
                Window = window, Panel = panel, Size = panel.sizeDelta, Zoom = Zoom(window, panel), Place = place, Now = place,
            };
        }
        catch (Exception e)
        {
            Log?.LogError("window drag (place): " + e);
        }
    }

    internal static void Refit()
    {
        foreach (var kv in dropped)
        {
            var d = kv.Value;
            if (d.Window == null || d.Panel == null)       // destroyed with its window
            {
                gone.Add(kv.Key);
                continue;
            }
            var size = d.Panel.sizeDelta;
            if (size == d.Size)
                continue;
            d.Size = size;
            if (d.Window.anchoredPosition != d.Now)
            {
                gone.Add(kv.Key);
                continue;
            }
            var fit = PositionHelper.DragFeatureToUIPos(new Vector3(d.Place.x, d.Place.y, 0f), size * d.Zoom);
            d.Now = new Vector2(fit.x, fit.y);
            d.Window.anchoredPosition = d.Now;
        }
        foreach (var key in gone)
            dropped.Remove(key);
        gone.Clear();
    }

    internal static void Forget() => dropped.Clear();
}

public class WindowDragWatcher : MonoBehaviour
{
    public WindowDragWatcher(IntPtr p) : base(p) { }

    // Late: a page's new size is seen in the frame it is set, before it is drawn
    void LateUpdate()
    {
        try
        {
            WindowDrag.Refit();
        }
        catch (Exception e)
        {
            WindowDrag.Forget();
            WindowDrag.Log?.LogError("window drag: " + e);
        }
    }
}
