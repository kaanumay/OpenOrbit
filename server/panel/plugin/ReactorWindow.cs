// The reactors' window (user request 2026-11-23: "add the reactors from DD with all the mechanics"; server: reactors.py, reactor_world.py).
// The client has no such window: the server puts a "reactors" item into the top menu (player_profile.REACTOR_WINDOW, second row); this
// plugin gives the item its icon (Dark Dominion's XENO-R01) and its tooltip (LocalizationManager.GetTextById "reactors_title"), and its
// click (UIMainCenterNewSystem.OnClickMenuBtn) opens or closes this window instead of a client window. The window lives where the
// client's windows are (WindowRoot, drawn by the UI camera; a canvas of its own above them), in the style of the plugin's clan window
// (ClanArt): its title bar moves it, the grip resizes it (position and size: BepInEx/openorbit/reactor_window.txt), tabs Reactors /
// Research / Shop / Logbook. Data: GET /reactors of the game server's local channel (panel_channel.py; every 5 s while open and after
// every action), actions: POST /reactor/action (order, buy, sell, cargo generators in and out, upgrade, repair, research, place here,
// collect); the reply's text shows at the bottom (the server also sends the on-screen line, cargo and money to the client). Texts: the
// server's (data/reactors.json, in the client's language). Times count down here and the data is fetched again when one runs out.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

public class ReactorWindow : MonoBehaviour
{
    public ReactorWindow(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string ITEM = "reactors", TITLE_KEY = "reactors_title", ROOT = "openorbit_reactor_window";
    static readonly Color GOLD = ClanArt.Col(0xf6c94a), BLUE = ClanArt.Col(0x8fcaff), TEXT = ClanArt.Col(0xe8eef4), MUTED = ClanArt.Col(0x8b98a5),
        LINE = new(74 / 255f, 146 / 255f, 206 / 255f, 0.38f), CARD = new(0.03f, 0.10f, 0.17f, 0.82f), ACCENT = ClanArt.Col(0x40dfff),
        GREEN = ClanArt.Col(0x6fe39a), RED = ClanArt.Col(0xff7a7a), DIM = new(1f, 1f, 1f, 0.35f);

    static RectTransform root, frame, content, statusRt, noticeRt, grip, headerRt, tabsRt;
    static TextMeshProUGUI titleText, noticeText, statusLeft, statusRight;
    static Image noticeBg;
    static TMP_FontAsset font;
    static bool open, dirty, dragging, resizing, warned, iconSet;
    static volatile bool fetching, acting, offline;
    static volatile string arrived, replied;
    static JsonDocument data, older;
    static string raw;
    static float fetchedAt, nextFetch, next, nextIcon;
    static string tab = "reactors";
    static Vector2 size = new(800, 600), pos, dragFrom, startPos, startSize;
    static string notice;
    static bool noticeOk;
    static float noticeUntil;
    static readonly List<(TextMeshProUGUI t, float end, string fmt)> clocks = new();
    static readonly HttpClient http = new() { Timeout = TimeSpan.FromSeconds(8) };

    // ------------------------------------------------------------ the menu item: click, icon, tooltip
    internal static void Apply(Harmony h)
    {
        var click = AccessTools.Method(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.OnClickMenuBtn));
        if (click != null)
            h.Patch(click, prefix: new HarmonyMethod(typeof(ReactorWindow), nameof(Click)));
        var create = AccessTools.Method(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.CreateMenuItem));
        if (create != null)
            h.Patch(create, postfix: new HarmonyMethod(typeof(ReactorWindow), nameof(Created)));
        var text = AccessTools.Method(typeof(LocalizationManager), nameof(LocalizationManager.GetTextById));
        if (text != null)
            h.Patch(text, postfix: new HarmonyMethod(typeof(ReactorWindow), nameof(Title)));
        MenuIcon.Log ??= Log;
        MenuIcon.Register(h, ITEM, "reactors");                // its pictogram: reactors/menu_reactors_normal.png, _hover.png
    }

    static bool Click(UIMainCenterNew __0, FeatureItemVo __1)
    {
        if (__1 == null || __1.ItemID != ITEM)
            return true;
        Toggle();
        return false;
    }

    internal static void Toggle()
    {
        open = !open;
        if (open)
        {
            nextFetch = 0;
            dirty = true;
        }
        Log?.LogInfo("reactors: window " + (open ? "opened" : "closed"));
    }

    internal static bool IsOpen => open && root != null && root.gameObject.activeInHierarchy;

    // the live check's hands (LiveCheck.cs, part "reactors"): what the window's own buttons do
    internal static void SetOpen(bool on)
    {
        if (open != on)
            Toggle();
    }

    internal static void ShowTab(string t)
    {
        tab = t;
        dirty = true;
    }

    internal static void TestAct(params (string key, object value)[] kv) => Act(Body(kv));

    internal static string Describe() => $"open {IsOpen}, tab {tab}, data {(data != null)}, offline {offline}, notice '{notice}'";

    static void Created(UIMainCenterNew __0, FeatureItemVo __2)
    {
        if (__2 != null && __2.ItemID == ITEM)
        {
            iconSet = false;                                   // checked at the next look (the menu's dictionary has the item by then)
            shownOpen = null;
        }
    }

    static void Title(string __0, ref string __result)
    {
        if (__0 == TITLE_KEY)
            __result = L("Reactors", "Реакторы");
    }

    static UIMainCenterNew MainCenter()
    {
        var zone = Game.ZoneScene;
        var ui = zone != null ? zone.GetComponent<UIComponent>() : null;
        if (ui == null || ui.AllWindowsDic == null)
            return null;
        UIBaseWindow bw = null;
        if (!ui.AllWindowsDic.TryGetValue((int)WindowId.WindowIDMainCenterNew, out bw) || bw == null)
            return null;
        return bw.GetComponent<UIMainCenterNew>();
    }

    // the item's look (MenuIcon): the client's own background, DD's reactor as its pictogram (GetMenuItemIcon gives it when the client
    // builds the item) and the client's open look while this window is open; checked every few seconds (a menu refresh builds the item
    // anew) and at once when the window opens or closes
    static bool? shownOpen;

    static void IconCheck()
    {
        bool change = shownOpen.HasValue && shownOpen.Value != open;
        if (!change && Time.unscaledTime < nextIcon)
            return;
        nextIcon = Time.unscaledTime + (iconSet ? 5f : 2f);
        var mc = MainCenter();
        if (mc == null || mc.MenuItemDic == null)
            return;
        GameObject go = null;
        if (!mc.MenuItemDic.TryGetValue(ITEM, out go) || go == null)
            return;
        bool was = iconSet;
        iconSet = MenuIcon.Fix(go, ITEM, open, shownOpen != open);
        shownOpen = open;
        if (iconSet && !was)
            Log?.LogInfo("reactors: menu item like the others");
    }

    // ------------------------------------------------------------ texts and numbers
    static string T(string key, params object[] a)
    {
        string s = null;
        if (data != null && data.RootElement.TryGetProperty("texts", out var tx) && tx.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String)
            s = v.GetString();
        s ??= key;
        if (a.Length == 0)
            return s;
        try
        {
            var parts = s.Split("%s");
            if (parts.Length > 1)
            {
                var b = new StringBuilder(parts[0]);
                for (int i = 1; i < parts.Length; i++)
                    b.Append(i - 1 < a.Length ? Convert.ToString(a[i - 1], CultureInfo.InvariantCulture) : "").Append(parts[i]);
                s = b.ToString();
            }
            if (s.Contains("%d") && a.Length > 0)
                s = s.Replace("%d", Convert.ToString(a[a.Length - 1], CultureInfo.InvariantCulture));
        }
        catch (Exception) { }
        return s;
    }

    // the client's language (Lang.cs; the window's own texts come from the server in it: reactors.view 'texts')
    static string L(string en, string ruText) => Lang.L(en, ruText);

    static string Num(double n) => ((long)Math.Round(n)).ToString("#,0", CultureInfo.InvariantCulture).Replace(",", " ");

    static string Hms(double s)
    {
        long t = Math.Max(0, (long)Math.Ceiling(s));
        long h = t / 3600, m = t % 3600 / 60, sec = t % 60;
        return h > 0 ? $"{h}:{m:00}:{sec:00}" : $"{m}:{sec:00}";
    }

    static readonly Dictionary<string, (string en, string ru)> LOOT = new()
    {
        ["currency_uridium"] = ("uridium", "уридий"), ["currency_credits"] = ("credits", "кредитов"),
        ["resource_ore_promerium"] = ("Promerium", "Прометиум"), ["resource_ore_xenomit"] = ("Xenomit", "Ксеномит"),
        ["resource_ore_seprom"] = ("Seprom", "Сепром"), ["resource_ore_osmium"] = ("Osmium", "Осмий"),
    };

    static string LootName(string k) => LOOT.TryGetValue(k, out var n) ? L(n.en, n.ru) : k;

    static bool Afford(JsonElement cost)
    {
        if (cost.ValueKind != JsonValueKind.Object || data == null)
            return true;
        var w = data.RootElement.TryGetProperty("wallet", out var x) ? x : default;
        foreach (var p in cost.EnumerateObject())
            if (D(w, p.Name) < p.Value.GetDouble())
                return false;
        return true;
    }

    static string Cost(JsonElement cost)
    {
        if (cost.ValueKind != JsonValueKind.Object)
            return "";
        var parts = new List<string>();
        foreach (var p in cost.EnumerateObject())
            parts.Add(Num(p.Value.GetDouble()) + " " + LootName(p.Name));
        return string.Join(", ", parts);
    }

    static string S(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
    static double D(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : 0;
    static bool B(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.True;
    static bool Has(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind != JsonValueKind.Null;
    static JsonElement O(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) ? v : default;

    static List<JsonElement> A(JsonElement e, string key)
    {
        var l = new List<JsonElement>();
        if (e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.Array)
            foreach (var x in v.EnumerateArray())
                l.Add(x);
        return l;
    }

    // ------------------------------------------------------------ the game server's local channel
    static void Fetch()
    {
        if (fetching)
            return;
        fetching = true;
        Task.Run(async () =>
        {
            try
            {
                var (port, key) = GateTokens.Channel();
                if (port == 0 || key == null)
                {
                    offline = true;
                    return;
                }
                using var req = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{port}/reactors");
                req.Headers.Add("X-Anahtar", key);
                using var res = await http.SendAsync(req).ConfigureAwait(false);
                string text = await res.Content.ReadAsStringAsync().ConfigureAwait(false);
                offline = !res.IsSuccessStatusCode;
                if (res.IsSuccessStatusCode)
                    arrived = text;
            }
            catch (Exception)
            {
                offline = true;
            }
            finally
            {
                fetching = false;
            }
        });
    }

    static void Act(Dictionary<string, object> body)
    {
        if (acting)
            return;
        acting = true;
        string json = JsonSerializer.Serialize(body);
        Notice(L("Please wait…", "Подождите…"), true, 10f);
        Log?.LogInfo("reactors: action " + json);
        dirty = true;
        Task.Run(async () =>
        {
            try
            {
                var (port, key) = GateTokens.Channel();
                if (port == 0 || key == null)
                {
                    replied = "{\"done\":false,\"offline\":true}";
                    return;
                }
                using var req = new HttpRequestMessage(HttpMethod.Post, $"http://127.0.0.1:{port}/reactor/action");
                req.Headers.Add("X-Anahtar", key);
                req.Content = new StringContent(json, Encoding.UTF8, "application/json");
                using var res = await http.SendAsync(req).ConfigureAwait(false);
                replied = await res.Content.ReadAsStringAsync().ConfigureAwait(false);
            }
            catch (Exception)
            {
                replied = "{\"done\":false,\"offline\":true}";
            }
            finally
            {
                acting = false;
            }
        });
    }

    static Dictionary<string, object> Body(params (string key, object value)[] kv)
    {
        var d = new Dictionary<string, object>();
        foreach (var (k, v) in kv)
            if (v != null)
                d[k] = v;
        return d;
    }

    static void Take(string text)
    {
        if (text == raw)
            return;
        try
        {
            var doc = JsonDocument.Parse(text);
            older?.Dispose();
            older = data;
            data = doc;
            raw = text;
            fetchedAt = Time.unscaledTime;
            dirty = true;
        }
        catch (Exception e)
        {
            Log?.LogWarning("reactors: bad data: " + e.Message);
        }
    }

    static void Reply(string text)
    {
        bool ok = false;
        string msg = "";
        try
        {
            using var d = JsonDocument.Parse(text);
            var r = d.RootElement;
            ok = B(r, "done");
            if (B(r, "offline"))
                msg = L("No connection to the game server.", "Нет связи с сервером игры.");
            else
            {
                msg = ok ? S(r, "message") : S(r, "error");
                if (r.TryGetProperty("state", out var st) && st.ValueKind == JsonValueKind.Object)
                    Take(st.GetRawText());
            }
        }
        catch (Exception) { }
        if (string.IsNullOrWhiteSpace(msg))
            msg = ok ? L("Done.", "Готово.") : L("The action failed.", "Действие не выполнено.");
        Notice(msg, ok, 6f);
        Log?.LogInfo($"reactors: reply {(ok ? "ok" : "failed")}: {msg}");
        dirty = true;
    }

    static void Notice(string text, bool ok, float seconds)
    {
        notice = text;
        noticeOk = ok;
        noticeUntil = Time.unscaledTime + seconds;
    }

    // ------------------------------------------------------------ the loop
    void Update()
    {
        try
        {
            var got = arrived;
            if (got != null)
            {
                arrived = null;
                Take(got);
            }
            var rep = replied;
            if (rep != null)
            {
                replied = null;
                Reply(rep);
            }
            IconCheck();
            if (!open)
            {
                if (root != null && root.gameObject.activeSelf)
                    root.gameObject.SetActive(false);
                dragging = resizing = false;
                return;
            }
            if (!Mount())
                return;
            if (!root.gameObject.activeSelf)
            {
                root.gameObject.SetActive(true);
                root.SetAsLastSibling();
            }
            if (Time.unscaledTime >= nextFetch)
            {
                nextFetch = Time.unscaledTime + 5f;
                Fetch();
            }
            DragAndSize();
            Clocks();
            ShowNotice();
            if (dirty && !dragging && !resizing && Time.unscaledTime >= next)
            {
                next = Time.unscaledTime + 0.15f;
                dirty = false;
                Render();
            }
        }
        catch (Exception e)
        {
            if (!warned)
                Log?.LogWarning("reactors window: " + e);
            warned = true;
            next = Time.unscaledTime + 2f;
        }
    }

    // the client's WindowRoot: the canvas its shown windows sit under (live 2026-11-23: the top menu's own parent UIRoot is not drawn;
    // a window built there stayed invisible)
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

    // the window under the client's WindowRoot: its own canvas above the client's windows
    static bool Mount()
    {
        if (root != null)
            return true;
        var mc = MainCenter();
        var parent = WindowRoot();
        if (parent == null || mc == null || mc.View == null)
            return false;
        if (font == null)
        {
            var label = mc.View.BarLabelTextMeshProUGUI;
            font = label != null ? label.font : null;
            if (font == null)
                foreach (var t in parent.GetComponentsInChildren<TextMeshProUGUI>(true))
                    if (t != null && t.font != null)
                    {
                        font = t.font;
                        break;
                    }
            font ??= TMP_Settings.defaultFontAsset;
            font = UiText.Pick(font, Log);                       // one with every Russian letter (UiText.cs)
        }
        LoadPlace();
        var go = new GameObject(ROOT);
        go.layer = parent.gameObject.layer;
        root = go.AddComponent<RectTransform>();
        root.SetParent(parent, false);
        root.anchorMin = root.anchorMax = new Vector2(0.5f, 0.5f);
        root.pivot = new Vector2(0, 1);
        root.sizeDelta = size;
        root.anchoredPosition = pos;
        var cv = go.AddComponent<Canvas>();
        cv.overrideSorting = true;
        cv.sortingOrder = 2400;
        go.AddComponent<GraphicRaycaster>();
        // the frame (drawn once): body, title bar, tabs, content, status line, grip
        frame = Box(root, "frame", 0, 0, size.x, size.y);              // top-left in root, laid out for Inner and scaled by zoom (Zoom)
        Zoom();
        var bg = Img(frame, 0, 0, 10, 10, ClanArt.Body(), Color.white, true);
        Stretch(bg.rectTransform, 0, 0, 0, 0);
        headerRt = Box(frame, "openorbit_reactor_header", 0, 0, 10, 34);
        headerRt.anchorMax = new Vector2(1, 1);
        headerRt.sizeDelta = new Vector2(0, 34);
        var hb = headerRt.gameObject.AddComponent<Image>();
        hb.sprite = ClanArt.Head();
        hb.color = Color.white;
        hb.raycastTarget = true;
        titleText = Txt(headerRt, 14, 0, 500, 34, L("Reactors", "Реакторы"), 17, GOLD, TextAlignmentOptions.MidlineLeft, true);
        var close = Btn(headerRt, 0, 5, 26, 24, () => { open = false; });
        var crt = close.GetComponent<RectTransform>();
        crt.anchorMin = crt.anchorMax = new Vector2(1, 1);
        crt.pivot = new Vector2(1, 1);
        crt.anchoredPosition = new Vector2(-8, -5);
        Txt(close.transform, 0, 0, 26, 24, "×", 18, TEXT, TextAlignmentOptions.Center, true);
        tabsRt = Box(frame, "tabs", 12, 40, 10, 30);
        tabsRt.anchorMax = new Vector2(1, 1);
        tabsRt.sizeDelta = new Vector2(-24, 30);
        content = Box(frame, "content", 12, 76, 10, 10);
        Stretch(content, 12, 76, 12, 58);
        statusRt = Box(frame, "status", 12, 0, 10, 24);
        statusRt.anchorMin = new Vector2(0, 0);
        statusRt.anchorMax = new Vector2(1, 0);
        statusRt.pivot = new Vector2(0, 0);
        statusRt.anchoredPosition = new Vector2(12, 8);
        statusRt.sizeDelta = new Vector2(-24, 22);
        statusLeft = Txt(statusRt, 0, 0, 10, 22, "", 11.5f, MUTED, TextAlignmentOptions.MidlineLeft);
        Stretch(statusLeft.rectTransform, 0, 0, 20, 0);
        statusRight = Txt(headerRt, 0, 0, 420, 34, "", 12, BLUE, TextAlignmentOptions.MidlineRight);  // the pilot's level and map, in the title bar
        var srt = statusRight.rectTransform;
        srt.anchorMin = srt.anchorMax = new Vector2(1, 1);
        srt.pivot = new Vector2(1, 1);
        srt.anchoredPosition = new Vector2(-44, 0);
        noticeRt = Box(frame, "notice", 0, 0, 10, 30);
        noticeRt.anchorMin = noticeRt.anchorMax = new Vector2(0.5f, 0);
        noticeRt.pivot = new Vector2(0.5f, 0);
        noticeRt.anchoredPosition = new Vector2(0, 34);
        noticeBg = noticeRt.gameObject.AddComponent<Image>();
        noticeBg.sprite = ClanArt.Plain(4);
        noticeBg.type = Image.Type.Sliced;
        noticeBg.raycastTarget = false;
        noticeText = Txt(noticeRt, 8, 0, 10, 30, "", 13, Color.white, TextAlignmentOptions.Center, true, true);
        Stretch(noticeText.rectTransform, 10, 2, 10, 2);
        noticeRt.gameObject.SetActive(false);
        var g = Img(frame, 0, 0, 16, 16, ClanArt.Rivet(), GOLD, true);
        grip = g.rectTransform;
        grip.anchorMin = grip.anchorMax = new Vector2(1, 0);
        grip.pivot = new Vector2(1, 0);
        grip.anchoredPosition = new Vector2(-2, 2);
        Log?.LogInfo($"reactors: window built under '{parent.name}' at {pos} size {size}");
        return true;
    }

    static void Stretch(RectTransform rt, float left, float top, float right, float bottom)
    {
        rt.anchorMin = Vector2.zero;
        rt.anchorMax = Vector2.one;
        rt.pivot = new Vector2(0, 1);
        rt.offsetMin = new Vector2(left, bottom);
        rt.offsetMax = new Vector2(-right, -top);
    }

    static Camera Cam()
    {
        var cv = root != null ? root.GetComponentInParent<Canvas>() : null;
        cv = cv != null ? cv.rootCanvas : null;
        return cv == null || cv.renderMode == RenderMode.ScreenSpaceOverlay ? null : cv.worldCamera;
    }

    // the title bar moves the window, the grip resizes it
    static void DragAndSize()
    {
        var cam = Cam();
        var parent = root.parent != null ? root.parent.TryCast<RectTransform>() : null;
        if (parent == null)
            return;
        if (!dragging && !resizing)
        {
            if (!Input.GetMouseButtonDown(0))
                return;
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(parent, Input.mousePosition, cam, out dragFrom))
                return;
            if (RectTransformUtility.RectangleContainsScreenPoint(grip, Input.mousePosition, cam))
            {
                resizing = true;
                startSize = size;
            }
            else if (RectTransformUtility.RectangleContainsScreenPoint(headerRt, Input.mousePosition, cam))
            {
                dragging = true;
                startPos = pos;
            }
            return;
        }
        if (!Input.GetMouseButton(0))
        {
            if (resizing)
                dirty = true;
            dragging = resizing = false;
            SavePlace();
            return;
        }
        if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(parent, Input.mousePosition, cam, out var p))
            return;
        var d = p - dragFrom;
        var pr = parent.rect;
        if (dragging)
        {
            pos = new Vector2(Math.Clamp(startPos.x + d.x, -pr.width / 2 - size.x + 80, pr.width / 2 - 80),
                              Math.Clamp(startPos.y + d.y, -pr.height / 2 + 40, pr.height / 2));
            root.anchoredPosition = pos;
        }
        else
        {
            size = new Vector2(Math.Clamp(startSize.x + d.x, 680f, Math.Max(700f, pr.width - 20)),
                               Math.Clamp(startSize.y - d.y, 460f, Math.Max(480f, pr.height - 20)));
            root.sizeDelta = size;
            Zoom();
        }
    }

    // the content grows with the window (user report 2026-11-24: "при растягивании окна должно увеличиться и текст"): it is laid out for
    // Inner = size / zoom and drawn zoom times larger, zoom = how far the window outgrew its standard 800 x 600 in its shorter direction
    // (never below 1: a smaller window lays the content out tighter, as before); the layout follows a new proportion when the grip is let go
    static readonly Vector2 BASE = new(800, 600);
    static float zoom = 1f;
    static Vector2 Inner => size / zoom;

    static void Zoom()
    {
        zoom = Math.Clamp(Math.Min(size.x / BASE.x, size.y / BASE.y), 1f, 3f);
        if (frame == null)
            return;
        frame.localScale = new Vector3(zoom, zoom, 1f);
        frame.sizeDelta = Inner;
    }

    static string PlaceFile() => Path.Combine(Paths.BepInExRootPath, "openorbit", "reactor_window.txt");

    static void LoadPlace()
    {
        size = new Vector2(800, 600);
        pos = new Vector2(-size.x / 2, size.y / 2);
        try
        {
            var p = File.ReadAllText(PlaceFile()).Trim().Split(' ');
            var v = Array.ConvertAll(p, s => float.Parse(s, CultureInfo.InvariantCulture));
            if (v.Length == 4 && v[2] >= 680 && v[3] >= 460)
            {
                pos = new Vector2(v[0], v[1]);
                size = new Vector2(v[2], v[3]);
            }
        }
        catch (Exception) { }
    }

    static void SavePlace()
    {
        try
        {
            File.WriteAllText(PlaceFile(), string.Join(" ", new[] { pos.x, pos.y, size.x, size.y }.Select(f => f.ToString("0.#", CultureInfo.InvariantCulture))));
        }
        catch (Exception) { }
    }

    static void Clocks()
    {
        bool due = false;
        foreach (var (t, end, fmt) in clocks)
        {
            if (t == null)
                continue;
            double left = end - Time.unscaledTime;
            if (left <= 0)
                due = true;
            SetText(t, fmt.Replace("{t}", Hms(left)));               // (a system-font copy ticks too: it froze at its first text)
        }
        if (due && Time.unscaledTime < nextFetch - 1.5f)
            nextFetch = Time.unscaledTime + 1.5f;                  // a delivery or research has ended: the new state soon
    }

    static void ShowNotice()
    {
        bool on = notice != null && Time.unscaledTime < noticeUntil;
        if (noticeRt.gameObject.activeSelf != on)
            noticeRt.gameObject.SetActive(on);
        if (!on)
            return;
        noticeRt.SetAsLastSibling();
        noticeRt.sizeDelta = new Vector2(Math.Min(Inner.x - 60, 620), 30);
        noticeBg.color = noticeOk ? new Color(0.03f, 0.16f, 0.09f, 0.95f) : new Color(0.2f, 0.04f, 0.05f, 0.95f);
        noticeText.color = noticeOk ? GREEN : RED;
        SetText(noticeText, notice);
    }

    // a text filled in after it was built (status line, title bar, notice): letters the font lacks go to the system font as in Txt
    static void SetText(TextMeshProUGUI t, string text)
    {
        if (t == null)
            return;
        text ??= "";
        var old = t.transform.Find("openorbit_text_legacy");
        var u = old != null ? old.GetComponent<Text>() : null;
        if (u != null)
            u.color = t.color;
        if (t.text == text)
            return;
        t.text = text;
        if (Covered(text))
        {
            if (old != null)
            {
                Destroy(old.gameObject);
                t.canvasRenderer.SetAlpha(1f);
            }
            return;
        }
        if (u != null)
            u.text = text;
        else
            Legacy(t, text, t.fontSize, t.color, t.alignment, (t.fontStyle & FontStyles.Bold) != 0, t.enableWordWrapping);
    }

    // ------------------------------------------------------------ drawing
    static void Clear(Transform t)
    {
        for (int i = t.childCount - 1; i >= 0; i--)
            Destroy(t.GetChild(i).gameObject);
    }

    static void Render()
    {
        clocks.Clear();
        Clear(tabsRt);
        Clear(content);
        float cw = Math.Max(400, Inner.x - 24), ch = Math.Max(300, Inner.y - 76 - 58);
        // tabs
        float tx = 0;
        foreach (var (id, key) in new[] { ("reactors", "tab_reactors"), ("research", "tab_research"), ("shop", "tab_shop"), ("log", "tab_log") })
        {
            string label = data != null ? T(key) : L(id, id);
            float w = Math.Max(110, Width(label, 13, true) + 30);
            string sel = id;
            var b = Btn(tabsRt, tx, 0, w, 30, () => { tab = sel; dirty = true; }, ClanArt.Tab(tab == id));
            Txt(b.transform, 0, 0, w, 30, label, 13, tab == id ? GOLD : TEXT, TextAlignmentOptions.Center, true);
            tx += w + 4;
        }
        if (data == null)
        {
            Txt(content, 0, 20, cw, 40, offline ? L("No connection to the game server.", "Нет связи с сервером игры.") : L("Loading…", "Загрузка…"),
                15, offline ? RED : MUTED, TextAlignmentOptions.Center, true);
            return;
        }
        var r = data.RootElement;
        SetText(titleText, T("title"));
        // the status line: money and ores, the pilot's level and map
        var w0 = O(r, "wallet");
        SetText(statusLeft, $"C {Num(D(w0, "currency_credits"))}  ·  U {Num(D(w0, "currency_uridium"))}  ·  {LootName("resource_ore_promerium")} {Num(D(w0, "resource_ore_promerium"))}" +
                            $"  ·  {LootName("resource_ore_xenomit")} {Num(D(w0, "resource_ore_xenomit"))}  ·  {LootName("resource_ore_seprom")} {Num(D(w0, "resource_ore_seprom"))}" +
                            $"  ·  {LootName("resource_ore_osmium")} {Num(D(w0, "resource_ore_osmium"))}");
        var here = O(r, "here");
        string mapLine = B(here, "in_space") ? S(here, "name") + (B(here, "allowed") ? L(" (reactors allowed)", " (можно ставить)") : L(" (not here)", " (здесь нельзя)")) : "";
        SetText(statusRight, T("pilot_level", (int)D(r, "level")) + (mapLine.Length > 0 ? "  ·  " + mapLine : ""));
        switch (tab)
        {
            case "research": Research(r, cw, ch); break;
            case "shop": Shop(r, cw, ch); break;
            case "log": Logbook(r, cw, ch); break;
            default: Reactors(r, cw, ch); break;
        }
    }

    static void Clock(TextMeshProUGUI t, double seconds, string fmt)
    {
        clocks.Add((t, fetchedAt + (float)seconds, fmt));
        SetText(t, fmt.Replace("{t}", Hms(seconds - (Time.unscaledTime - fetchedAt))));
    }

    static void Bar(Transform p, float x, float y, float w, float h, double frac, Color c)
    {
        Img(p, x, y, w, h, ClanArt.Plain(2), new Color(0, 0, 0, 0.45f));
        float f = (float)Math.Clamp(frac, 0, 1);
        if (f > 0)
            Img(p, x + 1, y + 1, Math.Max(2, (w - 2) * f), h - 2, ClanArt.Plain(2), c);
    }

    static void Row(Transform p, float x, float y, float w, string label, double cur, double max, Color c, string unit = "")
    {
        Txt(p, x, y, 90, 16, label, 11.5f, MUTED, TextAlignmentOptions.MidlineLeft);
        Bar(p, x + 92, y + 4, w - 92, 9, max > 0 ? cur / max : 0, c);
        Txt(p, x + 92, y + 12, w - 92, 14, Num(cur) + " / " + Num(max) + unit, 10.5f, TEXT, TextAlignmentOptions.MidlineRight);
    }

    // the three reactors side by side
    static void Reactors(JsonElement r, float cw, float ch)
    {
        var list = A(r, "reactors");
        float gap = 10, w = (cw - gap * (list.Count - 1)) / Math.Max(1, list.Count);
        float x = 0;
        bool noLimit = B(r, "no_level_limit");
        int lvl = (int)D(r, "level");
        foreach (var it in list)
        {
            var card = Img(content, x, 0, w, ch, ClanArt.Frame(), Color.white).rectTransform;
            Img(card, 3, 3, w - 6, ch - 6, ClanArt.Plain(3), CARD);
            string t = S(it, "type");
            float y = 8, ih = Math.Clamp(ch - 340, 64, 168), iw = Math.Min(w - 20, ih / 0.8f);     // the picture takes what the rows leave
            ih = iw * 0.8f;
            Img(card, (w - iw) / 2, y, iw, ih, ReactorVisual.SpriteOf(t), B(it, "owned") ? Color.white : DIM).preserveAspect = true;
            y += ih + 2;
            Txt(card, 10, y, w - 20, 22, S(it, "name"), 17, GOLD, TextAlignmentOptions.MidlineLeft, true);
            Txt(card, 10, y, w - 20, 22, B(it, "owned") ? $"{T("level")} {(int)D(it, "level")}/{(int)D(it, "max_level")}" : "", 12.5f, BLUE,
                TextAlignmentOptions.MidlineRight, true);
            y += 24;
            string state = !B(it, "owned") ? T("not_owned") : B(it, "destroyed") ? T("state_destroyed") : B(it, "active") ? T("state_active", S(it, "map_name")) : T("state_idle");
            Color sc = !B(it, "owned") ? MUTED : B(it, "destroyed") ? RED : B(it, "active") ? GREEN : TEXT;
            Txt(card, 10, y, w - 20, 18, state, 12, sc, TextAlignmentOptions.MidlineLeft, true);
            y += 22;
            if (!B(it, "owned"))
            {
                Offer(card, it, 10, y, w - 20, noLimit, lvl, "reactor");
                x += w + gap;
                continue;
            }
            Row(card, 10, y, w - 20, T("hitpoints"), D(it, "hitpoints"), D(it, "hitpoints_max"), GREEN);
            y += 30;
            Row(card, 10, y, w - 20, T("shield"), D(it, "shield"), D(it, "shield_max"), BLUE);
            y += 30;
            Row(card, 10, y, w - 20, T("stored"), D(it, "stored"), D(it, "capacity"), GOLD, " " + S(it, "resource"));
            y += 32;
            Txt(card, 10, y, w - 20, 16, $"{T("rate")}: {Num(D(it, "rate"))}   ·   {T("damage")}: {Num(D(it, "damage"))}", 11.5f, TEXT,
                TextAlignmentOptions.MidlineLeft);
            y += 20;
            // cargo generators: a filled slot is taken out on a click, an empty one gets the biggest generator in stock
            Txt(card, 10, y, w - 20, 16, T("cargo_generators"), 11.5f, MUTED, TextAlignmentOptions.MidlineLeft);
            y += 18;
            var slots = A(it, "slots");
            int ns = Math.Max(1, slots.Count);                    // the world may give more or fewer than 5 (World Editor: Reactors > Rules)
            float sw = Math.Min(34, (w - 20 - 5 * (ns - 1)) / ns);
            for (int i = 0; i < slots.Count; i++)
            {
                int slot = i;
                string gem = slots[i].ValueKind == JsonValueKind.String ? slots[i].GetString() : null;
                var b = Btn(card, 10 + i * (sw + 5), y, sw, sw, gem != null
                    ? () => Act(Body(("op", "gem_out"), ("type", t), ("slot", slot)))
                    : () => Install(t, slot), ClanArt.Button());
                if (gem != null)
                    Img(b.transform, 3, 3, sw - 6, sw - 6, ReactorVisual.Icon(gem + ".png"), Color.white).preserveAspect = true;
                else
                    Txt(b.transform, 0, 0, sw, sw, "+", 15, MUTED, TextAlignmentOptions.Center, true);
                b.interactable = !acting;
            }
            y += sw + 8;
            float bw = (w - 26) / 2;
            bool destroyed = B(it, "destroyed");
            var place = Button(card, 10, y, bw, 26, T("place"), ACCENT, () => Act(Body(("op", "place"), ("type", t))), !destroyed && B(HereOf(r), "allowed"));
            if (D(it, "place_in") > 0)
                Clock(place, D(it, "place_in"), T("place") + " {t}");
            var collect = Button(card, 16 + bw, y, bw, 26, T("collect"), GOLD, () => Act(Body(("op", "collect"), ("type", t))), D(it, "stored") > 0 && B(HereOf(r), "in_space"));
            if (D(it, "collect_in") > 0)
                Clock(collect, D(it, "collect_in"), T("collect") + " {t}");
            y += 32;
            if (destroyed)
            {
                var cost = O(it, "repair_cost");
                Button(card, 10, y, w - 20, 26, T("repair") + " · " + Cost(cost), Afford(cost) ? GREEN : RED, () => Act(Body(("op", "repair"), ("type", t))), true);
            }
            else if (Has(it, "next"))
            {
                var nx = O(it, "next");
                var cost = O(nx, "cost");
                int need = (int)D(nx, "research_needed"), have = ResearchLevel(r, "reactor_overall");
                bool ok = have >= need && Afford(cost);
                Button(card, 10, y, w - 20, 26, $"{T("upgrade")} → {(int)D(nx, "level")} · {Cost(cost)}", ok ? GOLD : RED,
                    () => Act(Body(("op", "upgrade"), ("type", t))), true);
                y += 30;
                Txt(card, 10, y, w - 20, 30, (have < need ? T("research_needed", need) + "\n" : "") +
                    $"{T("next_level")}: {Num(D(nx, "hitpoints"))} / {Num(D(nx, "shield"))} · {Num(D(nx, "rate"))}/min · {T("cargo")} {Num(D(nx, "cargo"))}",
                    10.5f, have < need ? RED : MUTED, TextAlignmentOptions.TopLeft, false, true);
            }
            else
                Txt(card, 10, y, w - 20, 22, T("max_level"), 12, GOLD, TextAlignmentOptions.MidlineLeft, true);
            x += w + gap;
        }
    }

    static JsonElement HereOf(JsonElement r) => O(r, "here");

    static int ResearchLevel(JsonElement r, string line)
    {
        foreach (var x in A(r, "research"))
            if (S(x, "line") == line)
                return (int)D(x, "level");
        return 0;
    }

    // an empty cargo slot: the biggest generator in stock goes in
    static void Install(string type, int slot)
    {
        string best = null;
        double cap = -1;
        foreach (var g in A(data.RootElement, "gems"))
            if (D(g, "count") > 0 && D(g, "capacity") > cap)
            {
                cap = D(g, "capacity");
                best = S(g, "key");
            }
        if (best == null)
        {
            Notice(T("msg_no_gem"), false, 4f);
            return;
        }
        Act(Body(("op", "gem_in"), ("type", type), ("key", best), ("slot", slot)));
    }

    // a reactor or generator that is not owned: order (ore, delivery) or buy at once; or its delivery
    static void Offer(Transform p, JsonElement it, float x, float y, float w, bool noLimit, int lvl, string kind)
    {
        string key = kind == "reactor" ? S(it, "type") : S(it, "key");
        int need = (int)D(it, "pilot_level");
        Txt(p, x, y, w, 18, T("pilot_level", need), 11.5f, noLimit || lvl >= need ? MUTED : RED, TextAlignmentOptions.MidlineLeft);
        y += 22;
        if (Has(it, "delivery_in"))
        {
            var t = Txt(p, x, y, w, 20, "", 13, GOLD, TextAlignmentOptions.MidlineLeft, true);
            Clock(t, D(it, "delivery_in"), T("in_delivery", "{t}"));
            return;
        }
        var order = O(it, "order");
        var oc = O(order, "cost");
        Txt(p, x, y, w, 30, T("order") + ": " + Cost(oc) + "\n" + T("delivery", Hms(D(order, "seconds"))), 11, Afford(oc) ? TEXT : RED,
            TextAlignmentOptions.TopLeft, false, true);
        y += 34;
        Button(p, x, y, w, 26, T("order"), GOLD, () => Act(Body(("op", "order"), ("kind", kind), ("key", key))), true);
        y += 34;
        var buy = O(it, "buy");
        Txt(p, x, y, w, 18, T("buy") + ": " + Cost(buy), 11, Afford(buy) ? TEXT : RED, TextAlignmentOptions.MidlineLeft);
        y += 22;
        Button(p, x, y, w, 26, T("buy"), ACCENT, () => Act(Body(("op", "buy"), ("kind", kind), ("key", key))), true);
    }

    static void Research(JsonElement r, float cw, float ch)
    {
        var list = A(r, "research");
        float rh = Math.Min(70, Math.Max(52, ch / Math.Max(1, list.Count) - 6)), y = 0;
        bool running = B(r, "running"), noLimit = B(r, "no_level_limit");
        int lvl = (int)D(r, "level");
        foreach (var it in list)
        {
            var row = Img(content, 0, y, cw, rh, ClanArt.Frame(), Color.white).rectTransform;
            Img(row, 3, 3, cw - 6, rh - 6, ClanArt.Plain(3), CARD);
            Img(row, 8, (rh - 44) / 2, 44, 44, ReactorVisual.Icon(S(it, "icon")), Color.white).preserveAspect = true;
            float x = 62, nw = cw * 0.34f;
            Txt(row, x, 6, nw, 20, S(it, "name"), 14, GOLD, TextAlignmentOptions.MidlineLeft, true);
            Txt(row, x, 26, nw, rh - 30, S(it, "description"), 11, MUTED, TextAlignmentOptions.TopLeft, false, true);
            x += nw + 8;
            Txt(row, x, 6, 120, 20, $"{T("level")} {(int)D(it, "level")}/{(int)D(it, "max")}", 13, TEXT, TextAlignmentOptions.MidlineLeft, true);
            Txt(row, x, 26, 120, 18, D(it, "bonus") > 0 ? $"{T("bonus")} +{D(it, "bonus").ToString("0.##", CultureInfo.InvariantCulture)}%" : "", 11.5f, GREEN,
                TextAlignmentOptions.MidlineLeft);
            x += 126;
            float bw = 150, iw = cw - x - bw - 16;
            if (Has(it, "running_in"))
            {
                var t = Txt(row, x, 0, iw + bw, rh, "", 13, GOLD, TextAlignmentOptions.MidlineLeft, true);
                Clock(t, D(it, "running_in"), T("running") + ": {t}");
            }
            else if (Has(it, "next"))
            {
                var nx = O(it, "next");
                var cost = O(nx, "cost");
                int need = (int)D(nx, "pilot_level");
                bool lvOk = noLimit || lvl >= need;
                Txt(row, x, 6, iw, rh - 12, $"{T("cost")}: {Cost(cost)}\n{Hms(D(nx, "seconds"))} · {T("pilot_level", need)} · +{D(nx, "bonus").ToString("0.##", CultureInfo.InvariantCulture)}%",
                    11, Afford(cost) && lvOk ? TEXT : RED, TextAlignmentOptions.MidlineLeft, false, true);
                string line = S(it, "line");
                Button(row, cw - bw - 10, (rh - 26) / 2, bw, 26, T("start"), GOLD, () => Act(Body(("op", "research"), ("line", line))), !running);
            }
            else
                Txt(row, x, 0, iw, rh, T("msg_research_max"), 12, GOLD, TextAlignmentOptions.MidlineLeft, true);
            y += rh + 6;
        }
    }

    static void Shop(JsonElement r, float cw, float ch)
    {
        bool noLimit = B(r, "no_level_limit");
        int lvl = (int)D(r, "level");
        float y = 0;
        Txt(content, 0, y, cw, 20, T("tab_reactors"), 14, GOLD, TextAlignmentOptions.MidlineLeft, true);
        y += 22;
        foreach (var it in A(r, "reactors"))
        {
            y = ShopRow(content, it, y, cw, "reactor", noLimit, lvl);
        }
        y += 6;
        Txt(content, 0, y, cw, 20, T("cargo_generators"), 14, GOLD, TextAlignmentOptions.MidlineLeft, true);
        y += 22;
        foreach (var it in A(r, "gems"))
            y = ShopRow(content, it, y, cw, "gem", noLimit, lvl);
    }

    static float ShopRow(Transform p, JsonElement it, float y, float cw, string kind, bool noLimit, int lvl)
    {
        float rh = 40;
        var row = Img(p, 0, y, cw, rh, ClanArt.Plain(3), CARD).rectTransform;
        bool reactor = kind == "reactor";
        string key = reactor ? S(it, "type") : S(it, "key");
        Img(row, 6, 4, 32, 32, reactor ? ReactorVisual.SpriteOf(key) : ReactorVisual.Icon(S(it, "icon")), Color.white).preserveAspect = true;
        int need = (int)D(it, "pilot_level");
        Txt(row, 44, 2, 150, 20, S(it, "name"), 13, GOLD, TextAlignmentOptions.MidlineLeft, true);
        string info = reactor ? (B(it, "owned") ? T("owned") : S(it, "resource")) : $"+{Num(D(it, "capacity"))} · {T("in_stock", (int)D(it, "count"))}";
        Txt(row, 44, 20, 160, 18, info + "  ·  " + T("pilot_level", need), 10.5f, noLimit || lvl >= need ? MUTED : RED, TextAlignmentOptions.MidlineLeft);
        float x = 214;
        var order = O(it, "order");
        var oc = O(order, "cost");
        var buy = O(it, "buy");
        float right = cw - 8;
        if (reactor && B(it, "owned"))
            return y + rh + 4;
        var deliveries = reactor ? (Has(it, "delivery_in") ? new List<double> { D(it, "delivery_in") } : new List<double>())
                                 : A(it, "deliveries").ConvertAll(e => e.GetDouble());
        if (deliveries.Count > 0)
        {
            var t = Txt(row, x, 0, 160, rh, "", 11.5f, GOLD, TextAlignmentOptions.MidlineLeft, true);
            deliveries.Sort();
            Clock(t, deliveries[0], T("in_delivery", "{t}") + (deliveries.Count > 1 ? $" (+{deliveries.Count - 1})" : ""));
            x += 164;
        }
        if (!reactor || deliveries.Count == 0)
        {
            float bw = Math.Min(230, (right - x) / (reactor ? 2 : 3) - 6);
            Button(row, x, 7, bw, 26, $"{T("order")}: {Cost(oc)} · {Hms(D(order, "seconds"))}", Afford(oc) ? GOLD : RED,
                () => Act(Body(("op", "order"), ("kind", kind), ("key", key))), true);
            x += bw + 6;
            Button(row, x, 7, bw, 26, $"{T("buy")}: {Cost(buy)}", Afford(buy) ? ACCENT : RED, () => Act(Body(("op", "buy"), ("kind", kind), ("key", key))), true);
            x += bw + 6;
            if (!reactor)
                Button(row, x, 7, bw, 26, $"{T("sell")}: {Num(D(it, "sell"))} C", TEXT, () => Act(Body(("op", "sell"), ("key", key))), D(it, "count") > 0);
        }
        return y + rh + 4;
    }

    static void Logbook(JsonElement r, float cw, float ch)
    {
        var list = A(r, "log");
        if (list.Count == 0)
        {
            Txt(content, 0, 10, cw, 30, T("log_empty"), 13, MUTED, TextAlignmentOptions.MidlineLeft);
            return;
        }
        float y = 0;
        foreach (var e in list)
        {
            if (y > ch - 26)
                break;
            Img(content, 0, y, cw, 26, ClanArt.Plain(3), CARD);
            string line = T("log_line", S(e, "pilot"), S(e, "reactor"), Num(D(e, "amount")), ResName(r, S(e, "type")));
            Txt(content, 8, y, cw - 140, 26, line, 12, TEXT, TextAlignmentOptions.MidlineLeft);
            Txt(content, cw - 130, y, 122, 26, Ago(D(e, "ago")), 11, MUTED, TextAlignmentOptions.MidlineRight);
            y += 30;
        }
    }

    static string ResName(JsonElement r, string type)
    {
        foreach (var x in A(r, "reactors"))
            if (S(x, "type") == type)
                return S(x, "resource");
        return "";
    }

    static string Ago(double s)
    {
        if (s < 3600)
            return L($"{Math.Max(1, (int)(s / 60))} min ago", $"{Math.Max(1, (int)(s / 60))} мин назад");
        if (s < 86400)
            return L($"{(int)(s / 3600)} h ago", $"{(int)(s / 3600)} ч назад");
        return L($"{(int)(s / 86400)} d ago", $"{(int)(s / 86400)} дн назад");
    }

    // ------------------------------------------------------------ building blocks (top-left placement in the parent; UI layer of the window)
    static RectTransform Box(Transform parent, string name, float x, float y, float w, float h)
    {
        var go = new GameObject(name);
        go.layer = parent.gameObject.layer;
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(parent, false);
        rt.anchorMin = rt.anchorMax = new Vector2(0, 1);
        rt.pivot = new Vector2(0, 1);
        rt.anchoredPosition = new Vector2(x, -y);
        rt.sizeDelta = new Vector2(Math.Max(0, w), Math.Max(0, h));
        return rt;
    }

    static Image Img(Transform parent, float x, float y, float w, float h, Sprite s, Color c, bool ray = false)
    {
        var rt = Box(parent, "i", x, y, w, h);
        var i = rt.gameObject.AddComponent<Image>();
        i.sprite = s;
        i.type = s != null && s.border.sqrMagnitude > 0 ? Image.Type.Sliced : Image.Type.Simple;
        i.color = s == null && c == Color.white ? new Color(0, 0, 0, 0) : c;
        i.raycastTarget = ray;
        return i;
    }

    static TextMeshProUGUI Txt(Transform parent, float x, float y, float w, float h, string text, float size, Color c, TextAlignmentOptions align,
                               bool bold = false, bool wrap = false)
    {
        var rt = Box(parent, "t", x, y, w, h);
        var t = rt.gameObject.AddComponent<TextMeshProUGUI>();
        if (font != null)
            t.font = font;
        t.fontSize = size;
        t.color = c;
        t.alignment = align;
        t.enableWordWrapping = wrap;
        t.overflowMode = wrap ? TextOverflowModes.Overflow : TextOverflowModes.Ellipsis;
        t.richText = false;
        t.raycastTarget = false;
        if (bold)
            t.fontStyle = FontStyles.Bold;
        t.text = text ?? "";
        if (!Covered(t.text))
            Legacy(t, t.text, size, c, align, bold, wrap);
        return t;
    }

    // letters the game's font lacks (pilots' fancy names in the logbook): a legacy Text with the system's fonts over the TMP text
    static Font osFont;
    static readonly string[] OS_FONTS = { "Segoe UI", "Segoe UI Symbol", "Segoe UI Historic", "Arial Unicode MS", "Arial", "Tahoma" };

    static bool Covered(string text)
    {
        if (font == null || string.IsNullOrEmpty(text))
            return true;
        try { return font.HasCharacters(text.Replace("\n", "").Replace("\r", ""), out Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppStructArray<uint> _, true, true); }
        catch (Exception) { return true; }
    }

    static void Legacy(TextMeshProUGUI t, string text, float size, Color c, TextAlignmentOptions align, bool bold, bool wrap)
    {
        osFont ??= Font.CreateDynamicFontFromOSFont(OS_FONTS, 16);
        var go = new GameObject("openorbit_text_legacy");
        go.layer = t.gameObject.layer;
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(t.rectTransform, false);
        rt.anchorMin = Vector2.zero;
        rt.anchorMax = Vector2.one;
        rt.offsetMin = rt.offsetMax = Vector2.zero;
        var u = go.AddComponent<Text>();
        u.font = osFont;
        u.fontSize = Math.Max(1, (int)Math.Round(size));
        u.fontStyle = bold ? FontStyle.Bold : FontStyle.Normal;
        u.color = c;
        u.alignment = align switch
        {
            TextAlignmentOptions.Center or TextAlignmentOptions.Midline => TextAnchor.MiddleCenter,
            TextAlignmentOptions.MidlineRight or TextAlignmentOptions.Right => TextAnchor.MiddleRight,
            TextAlignmentOptions.TopLeft => TextAnchor.UpperLeft,
            _ => TextAnchor.MiddleLeft,
        };
        u.horizontalOverflow = HorizontalWrapMode.Wrap;
        u.verticalOverflow = wrap ? VerticalWrapMode.Overflow : VerticalWrapMode.Truncate;
        u.raycastTarget = false;
        u.text = text;
        t.canvasRenderer.SetAlpha(0f);
    }

    static TextMeshProUGUI measure;

    static float Width(string text, float size, bool bold = false)
    {
        if (measure == null)
        {
            var go = new GameObject("openorbit_reactor_measure");
            go.layer = root.gameObject.layer;
            go.transform.SetParent(root, false);
            measure = go.AddComponent<TextMeshProUGUI>();
            if (font != null)
                measure.font = font;
            measure.enableWordWrapping = false;
            measure.raycastTarget = false;
            measure.color = new Color(0, 0, 0, 0);
        }
        measure.fontSize = size;
        measure.fontStyle = bold ? FontStyles.Bold : FontStyles.Normal;
        return measure.GetPreferredValues(text ?? "", 10000, 1000).x;
    }

    static Button Btn(Transform parent, float x, float y, float w, float h, Action click, Sprite s = null)
    {
        var img = Img(parent, x, y, w, h, s ?? ClanArt.Button(), Color.white, true);
        var b = img.gameObject.AddComponent<Button>();
        b.targetGraphic = img;
        var cb = b.colors;
        cb.highlightedColor = new Color(0.85f, 0.94f, 1f, 1f);
        cb.pressedColor = new Color(0.7f, 0.82f, 0.92f, 1f);
        cb.selectedColor = Color.white;
        cb.disabledColor = new Color(0.55f, 0.55f, 0.6f, 0.55f);
        b.colors = cb;
        var nav = b.navigation;
        nav.mode = Navigation.Mode.None;
        b.navigation = nav;
        b.onClick.AddListener((UnityEngine.Events.UnityAction)(Action)(() =>
        {
            try { click(); }
            catch (Exception e) { Log?.LogWarning("reactors window (click): " + e.Message); }
        }));
        return b;
    }

    // a button with its text (smaller to fit); the text object (a clock can run in it)
    static TextMeshProUGUI Button(Transform p, float x, float y, float w, float h, string text, Color fg, Action click, bool enabled)
    {
        var b = Btn(p, x, y, w, h, click);
        b.interactable = enabled && !acting;
        var t = Txt(b.transform, 6, 0, w - 12, h, text, 12, enabled ? fg : MUTED, TextAlignmentOptions.Center, true);
        t.enableAutoSizing = true;
        t.fontSizeMax = 12;
        t.fontSizeMin = 7.5f;
        return t;
    }
}
