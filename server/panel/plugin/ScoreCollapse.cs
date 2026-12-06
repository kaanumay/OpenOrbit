// The event score box (INFILTRATION, Sector Control, Team Deathmatch: the client's UIScore, WindowIDScore) folds to its title (user request
// 2026-11-28: "сделай что бы сворачивалась infiltration"). A click on the title (a drag still moves the box) hides the three company rows and
// their numbers; a second click shows them again. The choice is kept (PlayerPrefs) for the next event, map and session.
//   The client had a fold of its own that nobody finds: a click on the first row (MMO) folds the EIC and VRU rows away and a second one brings
//   them back (UIScoreSystem.RegisterUIEvent -> PlayAnimator, UIScore.IsOn). It still works while the box is open; the rows it folded stay
//   folded when the box opens again.
//   Prefab (tools/uatree): UIScore > window > bg (sliced Image, ContentSizeFitter + VerticalLayoutGroup: title, mmo, eic, vru) and
//   window > Panel (Animator: company icons, names, scores). Hiding the rows lets the layout shrink the background to the title.
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

static class ScoreCollapse
{
    internal static BepInEx.Logging.ManualLogSource Log;
    const string PREF = "openorbit_score_folded";
    static readonly string[] ROWS = { "window/bg/mmo", "window/bg/eic", "window/bg/vru", "window/Panel" };
    static readonly HashSet<int> hooked = new();
    static UIScore last;
    static int said;

    internal static bool Folded
    {
        get
        {
            try
            {
                return PlayerPrefs.GetInt(PREF, 0) == 1;
            }
            catch (Exception)
            {
                return false;
            }
        }
        set
        {
            PlayerPrefs.SetInt(PREF, value ? 1 : 0);
            PlayerPrefs.Save();
        }
    }

    internal static void Apply(Harmony h)
    {
        var t = typeof(UIScoreSystem);
        var show = AccessTools.Method(t, nameof(UIScoreSystem.ShowWindow));
        var data = AccessTools.Method(t, nameof(UIScoreSystem.SetData));
        if (show == null || data == null)
            throw new MissingMethodException("UIScoreSystem.ShowWindow / SetData");
        h.Patch(show, postfix: new HarmonyMethod(typeof(ScoreCollapse), nameof(After)));
        h.Patch(data, postfix: new HarmonyMethod(typeof(ScoreCollapse), nameof(After)));
    }

    static void After(UIScore __0)
    {
        try
        {
            if (__0 == null)
                return;
            last = __0;
            Hook(__0);
            Show(__0);
        }
        catch (Exception e)
        {
            if (said++ < 6)
                Log?.LogWarning("score box: " + e.Message);
        }
    }

    static Button Title(UIScore w)
    {
        var root = w?.View?.UITransform;
        var title = root != null ? root.Find("window/bg/title") : null;
        return title != null ? title.GetComponent<Button>() : null;
    }

    static void Hook(UIScore w)
    {
        var button = Title(w);
        if (button == null || !hooked.Add(button.GetInstanceID()))
            return;
        button.onClick.AddListener((UnityEngine.Events.UnityAction)(Action)(() => Toggle()));
        if (said++ < 6)
            Log?.LogInfo("score box: a click on its title folds it (" + (Folded ? "folded" : "open") + " now)");
    }

    internal static void Toggle()
    {
        Folded = !Folded;
        Show(last);
        Log?.LogInfo("score box: " + (Folded ? "folded to its title" : "open"));
    }

    static void Show(UIScore w)
    {
        var root = w?.View?.UITransform;
        if (root == null)
            return;
        bool folded = Folded, ownFold = false;
        try
        {
            ownFold = w.IsOn;                                   // the client's own fold (EIC / VRU rows away)
        }
        catch (Exception)
        {
        }
        foreach (var path in ROWS)
        {
            var t = root.Find(path);
            if (t == null)
                continue;
            bool on = !folded && !(ownFold && (path.EndsWith("/eic") || path.EndsWith("/vru")));
            if (t.gameObject.activeSelf != on)
                t.gameObject.SetActive(on);
        }
    }

    // LiveCheck: the title itself (for a real mouse click on it)
    internal static Transform TitleTransform() => Title(last)?.transform;

    // LiveCheck: the title clicked like a player
    internal static void ClickTitle()
    {
        var b = Title(last);
        if (b != null)
            b.onClick.Invoke();
        else
            Log?.LogWarning("score box: no title to click (shown " + (last != null) + ")");
    }

    internal static string Report()
    {
        var root = last?.View?.UITransform;
        if (root == null)
            return "no score box seen";
        var parts = new List<string>();
        foreach (var path in ROWS)
        {
            var t = root.Find(path);
            parts.Add(path.Substring(path.LastIndexOf('/') + 1) + (t == null ? " ?" : t.gameObject.activeSelf ? " on" : " off"));
        }
        var bgT = root.Find("window/bg");
        var bg = bgT != null ? bgT.GetComponent<RectTransform>() : null;
        string title = "";
        try
        {
            title = last.View.TextTextMeshProUGUI != null ? last.View.TextTextMeshProUGUI.text : "";
        }
        catch (Exception)
        {
        }
        return $"'{title}' {(Folded ? "folded" : "open")}: {string.Join(", ", parts)}; box height {(bg != null ? bg.rect.height : -1):0}; visible {root.gameObject.activeInHierarchy}";
    }
}
