// Buff timers (player request 2026-11-28: "Is there any chance we could get a timer for the different buffs in the game, like Asmodeus and
// stuff? ... Which level you are at, how long you have left, etc."). The server sends the hero's buffs that the game shows no timer for
// (server/buff_panel.py: Asmodeus Fervor tier, IDB-125 ramp, company winner bonuses, status effects on the ship) in a LegacyModule line
// "0|OO|BUFFS|<json>" when they change (BigNumbers.Line hands it here); this small panel lists them, a row each: name, level, time left
// (counted down here, every quarter second). It shows only while there is a buff; it can be dragged with the mouse and keeps its place
// (PlayerPrefs). Its on/off is the panel setting "buff_timers" (off: the server sends an empty list).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;
using DarkOrbit;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

public class BuffPanel : MonoBehaviour
{
    public BuffPanel(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string ROOT = "openorbit_buff_panel", PREF_X = "openorbit_buffs_x", PREF_Y = "openorbit_buffs_y";
    const float WIDTH = 300f, ROW = 21f, PAD = 6f;
    static readonly Color GOOD = new(0.55f, 0.95f, 0.55f), BAD = new(1f, 0.55f, 0.5f), TEXT = new(0.92f, 0.92f, 0.9f), MUTED = new(0.75f, 0.78f, 0.8f);

    sealed class Buff
    {
        internal string Key, Name, Level, Colour;
        internal float End;
    }

    static readonly List<Buff> buffs = new();
    static readonly List<(TextMeshProUGUI name, TextMeshProUGUI level, TextMeshProUGUI time)> rows = new();
    static RectTransform root, body;
    static TMP_FontAsset font;
    static float next;
    static bool dragging;
    static Vector3 dragFrom;
    static Vector2 posFrom;
    static int said;

    // the server's list (BigNumbers.Line)
    internal static void Take(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            buffs.Clear();
            float now = Time.unscaledTime;
            foreach (var e in doc.RootElement.EnumerateArray())
            {
                buffs.Add(new Buff
                {
                    Key = S(e, "k"), Name = S(e, "n"), Level = S(e, "l"), Colour = S(e, "c"),
                    End = now + (e.TryGetProperty("t", out var t) && t.TryGetDouble(out double sec) ? (float)sec : 0f),
                });
            }
            next = 0f;
            if (said++ < 6)
                Log?.LogInfo($"buff panel: {buffs.Count} buffs" + (buffs.Count > 0 ? " (" + string.Join(", ", buffs.ConvertAll(b => b.Key)) + ")" : ""));
        }
        catch (Exception e)
        {
            Log?.LogWarning("buff panel: " + e.Message);
        }
    }

    // what the panel shows (LiveCheck)
    internal static string Report()
    {
        var l = new List<string>();
        foreach (var r in rows)
            if (r.name != null && r.name.gameObject.activeSelf)
                l.Add($"{r.name.text} | {r.level.text} | {r.time.text}");
        return $"{buffs.Count} buffs, shown: " + (l.Count > 0 ? string.Join("; ", l) : "none") + (root != null ? $", at {root.anchoredPosition}" : "");
    }

    // LiveCheck: the panel while it shows (for a real mouse drag), and its place put back afterwards (PlayerPrefs are the real game's too)
    internal static RectTransform Panel() => root != null && root.gameObject.activeInHierarchy ? root : null;

    internal static void MoveTo(Vector2 p)
    {
        if (root == null)
            return;
        root.anchoredPosition = p;
        PlayerPrefs.SetFloat(PREF_X, p.x);
        PlayerPrefs.SetFloat(PREF_Y, p.y);
        PlayerPrefs.Save();
    }

    static string S(JsonElement e, string key) => e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";

    void Update()
    {
        try
        {
            Drag();
            if (Time.unscaledTime < next)
                return;
            next = Time.unscaledTime + 0.25f;
            float now = Time.unscaledTime;
            buffs.RemoveAll(b => b.End <= now);
            if (buffs.Count == 0)
            {
                if (root != null && root.gameObject.activeSelf)
                    root.gameObject.SetActive(false);
                return;
            }
            if (!Mount())
                return;
            if (!root.gameObject.activeSelf)
                root.gameObject.SetActive(true);
            Draw(now);
        }
        catch (Exception e)
        {
            if (said++ < 10)
                Log?.LogWarning("buff panel: " + e.Message);
        }
    }

    static void Draw(float now)
    {
        while (rows.Count < buffs.Count)
        {
            float y = PAD + rows.Count * ROW;
            rows.Add((Txt(body, 8, y, 170, ROW, 12.5f, TEXT, TextAlignmentOptions.MidlineLeft, true),
                      Txt(body, 176, y, 70, ROW, 12f, MUTED, TextAlignmentOptions.MidlineRight, false),
                      Txt(body, 248, y, 46, ROW, 12.5f, TEXT, TextAlignmentOptions.MidlineRight, true)));
        }
        for (int i = 0; i < rows.Count; i++)
        {
            bool on = i < buffs.Count;
            var (n, l, t) = rows[i];
            n.gameObject.SetActive(on);
            l.gameObject.SetActive(on);
            t.gameObject.SetActive(on);
            if (!on)
                continue;
            var b = buffs[i];
            n.text = b.Name;
            n.color = b.Colour == "bad" ? BAD : GOOD;
            n.rectTransform.sizeDelta = new Vector2(string.IsNullOrEmpty(b.Level) ? 238f : 170f, ROW);   // no level: the name takes its room
            l.text = b.Level;
            t.text = Clock(b.End - now);
        }
        body.sizeDelta = new Vector2(WIDTH, PAD * 2 + buffs.Count * ROW);
    }

    static string Clock(float sec)
    {
        int s = Math.Max(0, (int)Math.Ceiling(sec));
        return s >= 3600 ? $"{s / 3600}:{s / 60 % 60:00}:{s % 60:00}" : $"{s / 60}:{s % 60:00}";
    }

    // under the client's WindowRoot, its own canvas below the windows (WindowRoot 2100: an open window covers it, live 2026-11-28 the group
    // window under it), top left under the menu bars unless dragged elsewhere
    static bool Mount()
    {
        if (root != null)
            return true;
        var parent = WindowRoot();
        if (parent == null)
            return false;
        if (font == null)
        {
            foreach (var t in parent.GetComponentsInChildren<TextMeshProUGUI>(true))
                if (t != null && t.font != null)
                {
                    font = t.font;
                    break;
                }
            font ??= TMP_Settings.defaultFontAsset;
            font = UiText.Pick(font, Log);
        }
        var go = new GameObject(ROOT);
        go.layer = parent.gameObject.layer;
        root = go.AddComponent<RectTransform>();
        root.SetParent(parent, false);
        root.anchorMin = root.anchorMax = new Vector2(0, 1);
        root.pivot = new Vector2(0, 1);
        root.sizeDelta = new Vector2(WIDTH, 40);
        root.anchoredPosition = new Vector2(PlayerPrefs.GetFloat(PREF_X, 10f), PlayerPrefs.GetFloat(PREF_Y, -112f));
        var cv = go.AddComponent<Canvas>();
        cv.overrideSorting = true;
        cv.sortingOrder = 2050;
        go.AddComponent<GraphicRaycaster>();
        body = root;
        var bg = go.AddComponent<Image>();
        bg.sprite = ClanArt.Plain(4);
        bg.type = Image.Type.Sliced;
        bg.color = new Color(0.02f, 0.05f, 0.09f, 0.72f);
        bg.raycastTarget = true;                                 // a drag here does not click into space
        Log?.LogInfo($"buff panel: built under '{parent.name}' at {root.anchoredPosition}");
        return true;
    }

    static void Drag()
    {
        if (root == null || !root.gameObject.activeInHierarchy)
            return;
        if (Input.GetMouseButtonDown(0) && RectTransformUtility.RectangleContainsScreenPoint(root, Input.mousePosition, Cam()) && OnTop())
        {
            dragging = true;
            dragFrom = Input.mousePosition;
            posFrom = root.anchoredPosition;
        }
        if (!dragging)
            return;
        var canvas = root.GetComponentInParent<Canvas>();
        float k = canvas != null && canvas.rootCanvas != null ? canvas.rootCanvas.scaleFactor : 1f;
        var d = (Input.mousePosition - dragFrom) / Math.Max(0.01f, k);
        root.anchoredPosition = posFrom + new Vector2(d.x, d.y);
        if (!Input.GetMouseButton(0))
        {
            dragging = false;
            PlayerPrefs.SetFloat(PREF_X, root.anchoredPosition.x);
            PlayerPrefs.SetFloat(PREF_Y, root.anchoredPosition.y);
            PlayerPrefs.Save();
        }
    }

    // the panel is what the mouse is over, not a window drawn above it (a click there belongs to the window)
    static bool OnTop()
    {
        try
        {
            var es = UnityEngine.EventSystems.EventSystem.current;
            if (es == null)
                return true;
            var data = new UnityEngine.EventSystems.PointerEventData(es);
            data.position = new Vector2(Input.mousePosition.x, Input.mousePosition.y);
            var hits = new Il2CppSystem.Collections.Generic.List<UnityEngine.EventSystems.RaycastResult>();
            es.RaycastAll(data, hits);
            if (hits.Count == 0)
                return true;
            var top = hits[0].gameObject;
            return top != null && top.transform.IsChildOf(root);
        }
        catch (Exception)
        {
            return true;
        }
    }

    static Camera Cam()
    {
        var cv = root != null ? root.GetComponentInParent<Canvas>() : null;
        cv = cv != null ? cv.rootCanvas : null;
        return cv == null || cv.renderMode == RenderMode.ScreenSpaceOverlay ? null : cv.worldCamera;
    }

    static Transform WindowRoot()
    {
        var go = GameObject.Find("WindowRoot");
        if (go != null)
            return go.transform;
        var zone = Game.ZoneScene;
        var ui = zone != null ? zone.GetComponent<UIComponent>() : null;
        if (ui != null && ui.AllWindowsDic != null)
            foreach (var kv in ui.AllWindowsDic)
            {
                var t = kv.Value != null && kv.Value.IsOpen ? kv.Value.UITransform : null;
                if (t != null && t.parent != null && t.parent.name == "WindowRoot")
                    return t.parent;
            }
        return null;
    }

    static TextMeshProUGUI Txt(Transform parent, float x, float y, float w, float h, float size, Color c, TextAlignmentOptions align, bool bold)
    {
        var go = new GameObject("t");
        go.layer = parent.gameObject.layer;
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(parent, false);
        rt.anchorMin = rt.anchorMax = new Vector2(0, 1);
        rt.pivot = new Vector2(0, 1);
        rt.anchoredPosition = new Vector2(x, -y);
        rt.sizeDelta = new Vector2(w, h);
        var t = go.AddComponent<TextMeshProUGUI>();
        if (font != null)
            t.font = font;
        t.fontSize = size;
        t.color = c;
        t.alignment = align;
        t.enableWordWrapping = false;
        t.overflowMode = TextOverflowModes.Ellipsis;
        t.richText = false;
        t.raycastTarget = false;
        if (bold)
            t.fontStyle = FontStyles.Bold;
        return t;
    }
}
