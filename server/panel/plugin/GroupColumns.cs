// The game's group window in two (or three) columns (user request 2026-11-28: "Сделай в 2 столбика группу если такого нету"; groups go up to
// 32 since the panel's "Group members", and 11 members already filled the screen's height). The client makes a row per member from the
// template _playerItem under the window's body (UIGroupSystem.AddMember: Instantiate under body, SetSiblingIndex), and its body's
// VerticalLayoutGroup + ContentSizeFitter give the height UIGroupSystem.RefreshUISizeData tweens the window to. Here the member rows go into a
// grid inside the body (GridLayoutGroup, just before the invite row), the window is made wider by a column, and the client's own sizing then
// gives the lower height. One member: one column as the game. Panel: Interface > Group window (one / two / three columns, two by default).
// Members' names stay on one line (smaller when long) instead of wrapping over their bars (FitNames).
//   Prefab (tools/uatree UIGroup): UIGroup > windowUI > windowAni (252 wide, Animator) > header | mask | body (252, VerticalLayoutGroup
//   pad 14/0/11/11 spacing 4: Infoloading, _playerItem 230.75 x 50 (template), _top (invite row), _bottom (buttons), _item (invitations)).
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

public class GroupColumns : MonoBehaviour
{
    public GroupColumns(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string GRID = "openorbit_group_grid";
    const float ROW_W = 230.75f, ROW_H = 50f, GAP_X = 6f, GAP_Y = 4f;
    static float baseW = -1f;                  // the window's own width (windowAni, header, body: 252)
    static int cols = 1, lastSig = -1, said;
    static UIGroup last;
    float next;

    internal static int Wanted() => Math.Max(1, Math.Min(3, PanelSettings.Level("group_columns", 1) + 1));

    internal static void Apply(Harmony h)
    {
        var t = typeof(UIGroupSystem);
        int n = 0;
        foreach (var name in new[] { nameof(UIGroupSystem.AddMember), nameof(UIGroupSystem.MemberLeft), nameof(UIGroupSystem.ShowWindow),
                                     nameof(UIGroupSystem.LeaderChange), nameof(UIGroupSystem.GroupClose) })
        {
            var m = AccessTools.Method(t, name);
            if (m == null)
                continue;
            h.Patch(m, postfix: new HarmonyMethod(typeof(GroupColumns), nameof(After)));
            n++;
        }
        if (n == 0)
            throw new MissingMethodException("UIGroupSystem.AddMember / MemberLeft / ShowWindow");
    }

    // right after the client changed the rows: they go into the grid before the client sizes the window
    static void After(UIGroup __0)
    {
        try
        {
            if (__0 == null)
                return;
            last = __0;
            var body = Body(__0);
            if (body != null)
                Arrange(__0, body, false);
        }
        catch (Exception e)
        {
            if (said++ < 6)
                Log?.LogWarning("group window: " + e.Message);
        }
    }

    static Transform Body(UIGroup g)
    {
        var root = g?.View?.UITransform;
        return root != null ? root.Find("windowUI/windowAni/body") : null;
    }

    void LateUpdate()
    {
        try
        {
            var g = last ?? Find();
            var root = g?.View?.UITransform;
            if (root == null || !root.gameObject.activeInHierarchy)
                return;
            var ani = root.Find("windowUI/windowAni");
            var body = ani != null ? ani.Find("body") : null;
            if (body == null)
                return;
            if (Time.unscaledTime >= next)
            {
                next = Time.unscaledTime + 0.25f;
                Arrange(g, body, true);
            }
            Widths(ani, ani.Find("header"), body);
        }
        catch (Exception e)
        {
            if (said++ < 6)
                Log?.LogWarning("group window: " + e.Message);
        }
    }

    static UIGroup Find()
    {
        var zone = Game.ZoneScene;
        var ui = zone != null ? zone.GetComponent<UIComponent>() : null;
        UIBaseWindow bw = null;
        if (ui?.AllWindowsDic == null || !ui.AllWindowsDic.TryGetValue((int)WindowId.WindowIDGroup, out bw) || bw == null)
            return null;
        return last = bw.GetComponent<UIGroup>();
    }

    static bool IsRow(Transform c, Transform template) =>
        c != null && c != template && c.name.StartsWith("_playerItem", StringComparison.Ordinal) && c.gameObject.activeSelf;

    // the member rows into the grid (or back into the body), and the client's sizing again when the shape changed
    static void Arrange(UIGroup g, Transform body, bool refresh)
    {
        var template = g.View?.PlayerItemButton != null ? g.View.PlayerItemButton.transform : null;
        var grid = body.Find(GRID);
        var loose = new List<Transform>();
        for (int i = 0; i < body.childCount; i++)
            if (IsRow(body.GetChild(i), template))
                loose.Add(body.GetChild(i));
        int inGrid = 0;
        if (grid != null)
            for (int i = 0; i < grid.childCount; i++)
                if (grid.GetChild(i).gameObject.activeSelf)
                    inGrid++;
        int rows = loose.Count + inGrid;
        if (rows != fittedRows)
        {
            fittedRows = rows;
            FitNames(body);
        }
        int want = rows >= 2 ? Wanted() : 1;
        if (want > 1)
        {
            if (grid == null)
                grid = MakeGrid(body);
            var gl = grid.GetComponent<GridLayoutGroup>();
            if (gl != null && gl.constraintCount != want)
                gl.constraintCount = want;
            foreach (var r in loose)
                r.SetParent(grid, false);
            var top = g.View?.TopImage != null ? g.View.TopImage.transform : null;
            if (top != null && top.parent == body && grid.GetSiblingIndex() != top.GetSiblingIndex() - 1)
                grid.SetSiblingIndex(Math.Max(0, top.GetSiblingIndex()));
            if (!grid.gameObject.activeSelf)
                grid.gameObject.SetActive(true);
        }
        else if (grid != null && grid.childCount > 0)
        {
            int at = grid.GetSiblingIndex();
            var back = new List<Transform>();
            for (int i = 0; i < grid.childCount; i++)
                back.Add(grid.GetChild(i));
            for (int i = 0; i < back.Count; i++)
            {
                back[i].SetParent(body, false);
                back[i].SetSiblingIndex(at + i);
            }
            grid.gameObject.SetActive(false);
        }
        cols = want;
        int sig = rows * 10 + want;
        if (!refresh || sig == lastSig)
            return;                                             // (right after the client's own change it sizes the window itself)
        lastSig = sig;
        var brt = body.GetComponent<RectTransform>();
        if (brt != null)
            LayoutRebuilder.ForceRebuildLayoutImmediate(brt);
        UIGroupSystem.RefreshUISizeData(g);                     // the client's own height tween for the new shape
        if (said++ < 6)
            Log?.LogInfo($"group window: {rows} member rows in {want} column{(want > 1 ? "s" : "")}");
    }

    // a member's name on one line, smaller when it is long (12 pt down to 7, then "…"), not wrapped over the bars below it (the row's name
    // field is 71 px wide; live 2026-11-28 decorated bot names took two or three lines). The template too, so the next rows are made so.
    static readonly HashSet<IntPtr> fitted = new();
    static int fittedRows = -1;

    static void FitNames(Transform body)
    {
        foreach (var t in body.GetComponentsInChildren<TMPro.TMP_Text>(true))
        {
            if (t == null || t.name != "name" || !fitted.Add(t.Pointer))
                continue;
            float size = t.fontSize > 0f ? t.fontSize : 12f;
            t.enableWordWrapping = false;
            t.fontSizeMax = size;
            t.fontSizeMin = Math.Min(7f, size);
            t.enableAutoSizing = true;
            t.overflowMode = TMPro.TextOverflowModes.Ellipsis;
        }
    }

    static Transform MakeGrid(Transform body)
    {
        var go = new GameObject(GRID);
        go.layer = body.gameObject.layer;
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(body, false);
        rt.anchorMin = rt.anchorMax = new Vector2(0, 1);
        rt.pivot = new Vector2(0, 1);
        var gl = go.AddComponent<GridLayoutGroup>();
        gl.cellSize = new Vector2(ROW_W, ROW_H);
        gl.spacing = new Vector2(GAP_X, GAP_Y);
        gl.startCorner = GridLayoutGroup.Corner.UpperLeft;
        gl.startAxis = GridLayoutGroup.Axis.Horizontal;           // 1 2 / 3 4 / …: the leader stays first
        gl.childAlignment = TextAnchor.UpperLeft;
        gl.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
        gl.constraintCount = 2;
        var fit = go.AddComponent<ContentSizeFitter>();
        fit.horizontalFit = ContentSizeFitter.FitMode.PreferredSize;
        fit.verticalFit = ContentSizeFitter.FitMode.PreferredSize;
        return rt;
    }

    // the window one row (or two) wider while there are columns; written every frame after the window's animator
    static void Widths(Transform ani, Transform header, Transform body)
    {
        var a = ani.GetComponent<RectTransform>();
        if (a == null)
            return;
        if (baseW < 0f)
            baseW = a.sizeDelta.x;                              // the prefab's own width, seen before this ever changed it (live 2026-11-28: taken
                                                                // only with one column, it was never taken when the rows came in pairs at once)
        float w = baseW + (cols - 1) * (ROW_W + GAP_X);
        foreach (var t in new[] { ani, header, body })
        {
            var rt = t != null ? t.GetComponent<RectTransform>() : null;
            if (rt != null && Math.Abs(rt.sizeDelta.x - w) > 0.5f)
                rt.sizeDelta = new Vector2(w, rt.sizeDelta.y);
        }
    }

    // LiveCheck: the names in the window's rows (members, their targets, invitations) and the letters their fonts cannot draw
    internal static string Names()
    {
        var g = last ?? Find();
        var body = Body(g);
        if (body == null)
            return "no group window";
        var rows = new List<string>();
        int bad = 0;
        foreach (var t in body.GetComponentsInChildren<TMPro.TMP_Text>(false))
        {
            if (t == null || (t.name != "name" && t.name != "targetName" && t.name != "playerName"))
                continue;
            string s = t.text;
            if (string.IsNullOrEmpty(s) || s == "name")
                continue;
            var miss = new System.Text.StringBuilder();
            foreach (char c in s)
                if (c > 127 && miss.ToString().IndexOf(c) < 0 && !FontFallback.Draws(t.font, c))
                    miss.Append(c);
            if (miss.Length > 0)
                bad++;
            rows.Add(s + (miss.Length > 0 ? $" [not drawn '{miss}']" : ""));
        }
        return $"{rows.Count} names, {bad} with letters not drawn: {string.Join(" | ", rows)}";
    }

    // LiveCheck
    internal static string Report()
    {
        var g = last ?? Find();
        var body = Body(g);
        if (body == null)
            return "no group window";
        var grid = body.Find(GRID);
        int inGrid = 0;
        if (grid != null)
            for (int i = 0; i < grid.childCount; i++)
                if (grid.GetChild(i).gameObject.activeSelf)
                    inGrid++;
        var ani = body.parent != null ? body.parent.GetComponent<RectTransform>() : null;
        return $"columns {cols} (panel {Wanted()}), rows in the grid {inGrid}, window {(ani != null ? ani.rect.width : -1):0} x {(ani != null ? ani.rect.height : -1):0}, " +
               $"open {body.gameObject.activeInHierarchy}";
    }
}
