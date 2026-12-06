// The Event Center window: Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop in the game (user request 2026-11-23: "добавь эти
// ивенты с ДД в опен орбит 1 в 1 в игру"; server: dd_events.py; the panel's Event Center page shows the same). Built like the reactors'
// window (ReactorWindow.cs): the server puts a "ddevents" item into the top menu (player_profile.EVENT_CENTER_WINDOW, second row); this
// plugin gives it its icon (DD's ticket) on the other items' background and its tooltip (LocalizationManager "ddevents_title"), and its click
// (UIMainCenterNewSystem.OnClickMenuBtn) opens or closes this window. The window sits under the client's WindowRoot (its own canvas above the
// client's windows): the title bar moves it, the grip resizes it (BepInEx/openorbit/event_window.txt). Tabs as DD's /event page:
//   H.I.T.A.C. Generator  the four tickets (counts; click selects), the generator picture (the ticket flies in, the reward pops out), Spin x1 /
//                         x10, the selected ticket's rewards and chances, the logbook of the last 10 rewards
//   Spaceball Fanshop     the coin balance, the products (price, - / + amount, total, Buy; once-products show "owned"), pages when they do not fit
// Data: GET /ddevents of the game server's local channel (panel_channel.py; every 5 s while open and with every reply), actions POST
// /ddevents/spin {ticket, times} and /ddevents/buy {item, qty}; the reward reaches the game at once (the server's messages). Pictures:
// BepInEx/openorbit/ddevents (the panel copies DD's tickets, coin and generator there at PLAY); item icons from the client's atlases, item
// names from its localization (items_<lootId>_fullname).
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

public class EventWindow : MonoBehaviour
{
    public EventWindow(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string ITEM = "ddevents", TITLE_KEY = "ddevents_title", ROOT = "openorbit_event_window";
    static readonly string[] TICKETS = { "BlueTicket", "GreenTicket", "RedTicket", "YellowTicket" };
    static readonly Color GOLD = ClanArt.Col(0xf6c94a), BLUE = ClanArt.Col(0x8fcaff), TEXT = ClanArt.Col(0xe8eef4), MUTED = ClanArt.Col(0x8b98a5),
        CARD = new(0.03f, 0.10f, 0.17f, 0.82f), EDGE = new(78 / 255f, 161 / 255f, 1f, 0.85f), LINE = new(78 / 255f, 161 / 255f, 1f, 0.34f),
        GREEN = ClanArt.Col(0x6fe39a), RED = ClanArt.Col(0xff7a7a), COUNT = ClanArt.Col(0x9bb4d4), TOTAL = ClanArt.Col(0x4ea1ff);

    static RectTransform root, frame, content, statusRt, noticeRt, grip, headerRt, tabsRt;
    static TextMeshProUGUI titleText, noticeText, statusLeft;
    static Image noticeBg;
    static TMP_FontAsset font;
    static bool open, dirty, dragging, resizing, warned, iconSet;
    static volatile bool fetching, acting, offline;
    static volatile string arrived, replied;
    static string pendingOp;
    static JsonDocument data, older;
    static string raw;
    static float nextFetch, next, nextIcon;
    static string tab = "hitac", ticket = "BlueTicket", result = "";
    static int page;
    static readonly Dictionary<string, int> qty = new();
    static Vector2 size = new(860, 620), pos, dragFrom, startPos, startSize;
    static string notice;
    static bool noticeOk;
    static float noticeUntil;
    static readonly HttpClient http = new() { Timeout = TimeSpan.FromSeconds(8) };
    // the generator's animation (DD event.js: the ticket flies in, the reward pops out)
    static RectTransform genBox, flyRt, popRt;
    static float flyStart = -10f, popStart = -10f;
    static string popLoot;

    // ------------------------------------------------------------ the menu item: click, icon, tooltip
    internal static void Apply(Harmony h)
    {
        var click = AccessTools.Method(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.OnClickMenuBtn));
        if (click != null)
            h.Patch(click, prefix: new HarmonyMethod(typeof(EventWindow), nameof(Click)));
        var create = AccessTools.Method(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.CreateMenuItem));
        if (create != null)
            h.Patch(create, postfix: new HarmonyMethod(typeof(EventWindow), nameof(Created)));
        var text = AccessTools.Method(typeof(LocalizationManager), nameof(LocalizationManager.GetTextById));
        if (text != null)
            h.Patch(text, postfix: new HarmonyMethod(typeof(EventWindow), nameof(Title)));
        MenuIcon.Log ??= Log;
        MenuIcon.Register(h, ITEM, "ddevents");                // its pictogram: ddevents/menu_ddevents_normal.png, _hover.png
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
        Log?.LogInfo("events: window " + (open ? "opened" : "closed"));
    }

    internal static bool IsOpen => open && root != null && root.gameObject.activeInHierarchy;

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

    internal static string Describe() => $"open {IsOpen}, tab {tab}, data {(data != null)}, offline {offline}, notice '{notice}', result '{result}'";

    internal static void TestSpin(string t, int times) => Spin(t, times);

    internal static void TestBuy(string key, int n) => Buy(key, n);

    static void Created(UIMainCenterNew __0, FeatureItemVo __2)
    {
        if (__2 != null && __2.ItemID == ITEM)
        {
            iconSet = false;
            shownOpen = null;
        }
    }

    static void Title(string __0, ref string __result)
    {
        if (__0 == TITLE_KEY)
            __result = L("Event Center", "Центр событий");
    }

    // the client's language (Lang.cs: Russian here, the panel's other languages from plugin_texts.json, else English)
    static string L(string en, string ruText) => Lang.L(en, ruText);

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

    // the item's look (MenuIcon): the client's own background, DD's blue ticket as its pictogram and the client's open look while this
    // window is open; checked every few seconds (a menu refresh builds the item anew) and at once when the window opens or closes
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
            Log?.LogInfo("events: menu item like the others");
    }

    // ------------------------------------------------------------ pictures: DD's files, the client's item icons
    static readonly Dictionary<string, Sprite> pics = new();

    static Sprite Pic(string file)
    {
        if (string.IsNullOrEmpty(file))
            return null;
        if (pics.TryGetValue(file, out var s))
            return s;
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", "ddevents", file);
        s = null;
        try
        {
            if (File.Exists(p))
            {
                var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                ImageConversion.LoadImage(tex, File.ReadAllBytes(p));
                tex.filterMode = FilterMode.Bilinear;
                tex.wrapMode = TextureWrapMode.Clamp;
                tex.hideFlags = HideFlags.DontUnloadUnusedAsset;
                s = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f), 100f);
                s.name = "openorbit_ddevents_" + file;
                s.hideFlags = HideFlags.DontUnloadUnusedAsset;
            }
            else
                Log?.LogWarning("events: picture missing: " + p);
        }
        catch (Exception e)
        {
            Log?.LogWarning("events: picture " + file + ": " + e.Message);
        }
        pics[file] = s;
        return s;
    }

    static readonly Dictionary<string, (Sprite s, float at)> icons = new();

    // the item's icon in the client's atlases, by the same names the panel tries (panel.js itemSprite); looked for again 10 s later when not
    // found (an atlas may load later)
    static Sprite ItemIcon(string loot)
    {
        if (string.IsNullOrEmpty(loot))
            return null;
        if (icons.TryGetValue(loot, out var c) && (c.s != null || Time.unscaledTime - c.at < 10f))
            return c.s;
        Sprite found = null;
        try
        {
            string k = loot.Contains('_') ? loot.Substring(loot.IndexOf('_') + 1) : loot, last = k.Split('_').Last();
            if (loot == "currency_uridium")
                k = last = "uridium";
            var names = new List<string>();
            foreach (var b in new[] { last, k.Replace('_', '-'), k, last + "-eic", last + "-mmo", last + "-vru", last + "-1" })
                foreach (var suffix in new[] { "_100x100", "_63x63", "_top", "_30x30", "" })
                    names.Add(b + suffix);
            var atlases = new List<UnityEngine.U2D.SpriteAtlas>();
            foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppInterop.Runtime.Il2CppType.Of<UnityEngine.U2D.SpriteAtlas>()))
            {
                var a = o.TryCast<UnityEngine.U2D.SpriteAtlas>();
                if (a != null)
                    atlases.Add(a);
            }
            foreach (var n in names)
            {
                foreach (var a in atlases)
                {
                    var s = a.GetSprite(n);
                    if (s != null)
                    {
                        s.hideFlags = HideFlags.DontUnloadUnusedAsset;
                        found = s;
                        break;
                    }
                }
                if (found != null)
                    break;
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("events: icon " + loot + ": " + e.Message);
        }
        icons[loot] = (found, Time.unscaledTime);
        return found;
    }

    static readonly Dictionary<string, string> names = new();

    // the item's name in the client's language (its localization's items_<lootId>_fullname). Asked in the Item category first (2026-12-06):
    // without a category the client answered only part of some names ("(x2)" for "MCB-25 (x2)") and nothing for others, so the window showed
    // raw ids (PET FUEL, ORE SEPROM, SENTINEL ...) in every language.
    static string ItemName(string loot)
    {
        if (string.IsNullOrEmpty(loot))
            return "";
        if (loot == "currency_uridium")
            return L("Uridium", "Уридий");
        if (names.TryGetValue(loot, out var n))
            return n;
        string key = "items_" + loot + "_fullname";
        try { n = LocalizationManager.GetTextById(key, Category.Item); } catch (Exception) { n = null; }
        if (string.IsNullOrWhiteSpace(n) || n == key)
            try { n = LocalizationManager.GetTextById(key); } catch (Exception) { n = null; }
        if (string.IsNullOrWhiteSpace(n) || n == key)
            n = loot.Substring(loot.IndexOf('_') + 1).Replace('_', ' ').Replace('-', ' ').ToUpperInvariant();
        names[loot] = n;
        return n;
    }

    static string Num(double v) => ((long)Math.Round(v)).ToString("#,0", CultureInfo.InvariantCulture).Replace(",", " ");

    static string S(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
    static double D(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : 0;
    static bool B(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.True;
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
                using var req = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{port}/ddevents");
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

    static void Post(string route, string op, Dictionary<string, object> body)
    {
        if (acting)
            return;
        acting = true;
        pendingOp = op;
        string json = JsonSerializer.Serialize(body);
        Log?.LogInfo("events: " + op + " " + json);
        dirty = true;
        Task.Run(async () =>
        {
            try
            {
                var (port, key) = GateTokens.Channel();
                if (port == 0 || key == null)
                {
                    replied = "{\"ok\":false,\"offline\":true}";
                    return;
                }
                using var req = new HttpRequestMessage(HttpMethod.Post, $"http://127.0.0.1:{port}{route}");
                req.Headers.Add("X-Anahtar", key);
                req.Content = new StringContent(json, Encoding.UTF8, "application/json");
                using var res = await http.SendAsync(req).ConfigureAwait(false);
                replied = await res.Content.ReadAsStringAsync().ConfigureAwait(false);
            }
            catch (Exception)
            {
                replied = "{\"ok\":false,\"offline\":true}";
            }
            finally
            {
                acting = false;
            }
        });
    }

    static void Spin(string t, int times)
    {
        ticket = t;
        result = "";
        flyStart = Time.unscaledTime;                         // the ticket flies in while the server rolls
        popStart = -10f;
        Post("/ddevents/spin", "spin", new Dictionary<string, object> { ["ticket"] = t, ["times"] = times });
    }

    static void Buy(string key, int n) => Post("/ddevents/buy", "buy", new Dictionary<string, object> { ["item"] = key, ["qty"] = n });

    static void Take(string text)
    {
        if (text == raw)
            return;
        try
        {
            var doc = JsonDocument.Parse(text);
            if (!doc.RootElement.TryGetProperty("tickets", out _))
            {
                doc.Dispose();
                return;
            }
            older?.Dispose();
            older = data;
            data = doc;
            raw = text;
            dirty = true;
        }
        catch (Exception e)
        {
            Log?.LogWarning("events: bad data: " + e.Message);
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
            ok = B(r, "ok");
            if (B(r, "offline"))
                msg = L("No connection to the game server.", "Нет связи с сервером игры.");
            else
            {
                msg = S(r, "msg");
                if (ok && pendingOp == "spin")
                {
                    var got = A(r, "rewards");
                    msg = got.Count == 1 ? L("You received ", "Вы получили ") + Num(D(got[0], "amount")) + " " + ItemName(S(got[0], "loot")) + "."
                        : L($"{got.Count} rewards: ", $"Наград: {got.Count} — ") + string.Join(", ", got.Take(10).Select(x => Num(D(x, "amount")) + " " + ItemName(S(x, "loot"))));
                    result = msg;
                    var last = O(r, "reward");
                    popLoot = S(last, "loot");
                    popStart = Time.unscaledTime;
                }
                Take(text);
            }
        }
        catch (Exception) { }
        if (string.IsNullOrWhiteSpace(msg))
            msg = ok ? L("Done.", "Готово.") : L("The action failed.", "Действие не выполнено.");
        if (!ok)
            result = pendingOp == "spin" ? msg : result;
        Notice(msg, ok, ok && pendingOp == "spin" ? 4f : 6f);
        Log?.LogInfo($"events: reply {(ok ? "ok" : "failed")}: {msg}");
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
            ShowNotice();
            if (dirty && !dragging && !resizing && Time.unscaledTime >= next)
            {
                next = Time.unscaledTime + 0.15f;
                dirty = false;
                Render();
            }
            Animate();
        }
        catch (Exception e)
        {
            if (!warned)
                Log?.LogWarning("events window: " + e);
            warned = true;
            next = Time.unscaledTime + 2f;
        }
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
        frame = Box(root, "frame", 0, 0, size.x, size.y);              // top-left in root, laid out for Inner and scaled by zoom (Zoom)
        Zoom();
        var bg = Img(frame, 0, 0, 10, 10, ClanArt.Body(), Color.white, true);
        Stretch(bg.rectTransform, 0, 0, 0, 0);
        headerRt = Box(frame, "openorbit_event_header", 0, 0, 10, 34);
        headerRt.anchorMax = new Vector2(1, 1);
        headerRt.sizeDelta = new Vector2(0, 34);
        var hb = headerRt.gameObject.AddComponent<Image>();
        hb.sprite = ClanArt.Head();
        hb.color = Color.white;
        hb.raycastTarget = true;
        titleText = Txt(headerRt, 14, 0, 500, 34, L("Event Center", "Центр событий"), 17, GOLD, TextAlignmentOptions.MidlineLeft, true);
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
        Stretch(content, 12, 76, 12, 40);
        statusRt = Box(frame, "status", 12, 0, 10, 24);
        statusRt.anchorMin = new Vector2(0, 0);
        statusRt.anchorMax = new Vector2(1, 0);
        statusRt.pivot = new Vector2(0, 0);
        statusRt.anchoredPosition = new Vector2(12, 8);
        statusRt.sizeDelta = new Vector2(-24, 22);
        statusLeft = Txt(statusRt, 0, 0, 10, 22, "", 11.5f, MUTED, TextAlignmentOptions.MidlineLeft);
        Stretch(statusLeft.rectTransform, 0, 0, 20, 0);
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
        Log?.LogInfo($"events: window built under '{parent.name}' at {pos} size {size}");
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
            size = new Vector2(Math.Clamp(startSize.x + d.x, 760f, Math.Max(780f, pr.width - 20)),
                               Math.Clamp(startSize.y - d.y, 520f, Math.Max(540f, pr.height - 20)));
            root.sizeDelta = size;
            Zoom();
        }
    }

    // the content grows with the window (user report 2026-11-24, as the reactors' window): laid out for Inner = size / zoom, drawn zoom times
    // larger, zoom = how far the window outgrew its standard 860 x 620 in its shorter direction (never below 1)
    static readonly Vector2 BASE = new(860, 620);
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

    static string PlaceFile() => Path.Combine(Paths.BepInExRootPath, "openorbit", "event_window.txt");

    static void LoadPlace()
    {
        size = new Vector2(860, 620);
        pos = new Vector2(-size.x / 2, size.y / 2);
        try
        {
            var p = File.ReadAllText(PlaceFile()).Trim().Split(' ');
            var v = Array.ConvertAll(p, s => float.Parse(s, CultureInfo.InvariantCulture));
            if (v.Length == 4 && v[2] >= 760 && v[3] >= 520)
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

    static void ShowNotice()
    {
        bool on = notice != null && Time.unscaledTime < noticeUntil;
        if (noticeRt.gameObject.activeSelf != on)
            noticeRt.gameObject.SetActive(on);
        if (!on)
            return;
        noticeRt.SetAsLastSibling();
        noticeRt.sizeDelta = new Vector2(Math.Min(Inner.x - 60, 680), 30);
        noticeBg.color = noticeOk ? new Color(0.03f, 0.16f, 0.09f, 0.95f) : new Color(0.2f, 0.04f, 0.05f, 0.95f);
        noticeText.color = noticeOk ? GREEN : RED;
        SetText(noticeText, notice);
    }

    // a text filled in after it was built (status line, notice): letters the font lacks go to the system font as in Txt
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
        Clear(tabsRt);
        Clear(content);
        genBox = flyRt = popRt = null;
        float cw = Math.Max(500, Inner.x - 24), ch = Math.Max(360, Inner.y - 76 - 40);
        float tx = 0;
        foreach (var (id, label) in new[] { ("hitac", L("H.I.T.A.C. Generator", "Генератор H.I.T.A.C.")), ("fanshop", L("Spaceball Fanshop", "Фан-магазин Спейсбола")) })
        {
            float w = Math.Max(150, Width(label, 13, true) + 34);
            string sel = id;
            var b = Btn(tabsRt, tx, 0, w, 30, () => { tab = sel; page = 0; dirty = true; }, ClanArt.Tab(tab == id));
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
        var tk = O(r, "tickets");
        SetText(statusLeft, L("Tickets", "Билеты") + ": " + string.Join(" · ", A(r, "ticket_info").Select(t => S(t, "name") + " " + Num(D(tk, S(t, "key"))))) +
                            "   |   " + L("Spaceball Coins", "Монеты Спейсбола") + ": " + Num(D(r, "coins")) + "   |   H.I.T.A.C. x" + Num(D(r, "mult")));
        if (tab == "fanshop")
            Fanshop(r, cw, ch);
        else
            Generator(r, cw, ch);
    }

    // a card of DD's look: dark body, the blue frame
    static RectTransform Card(Transform p, float x, float y, float w, float h, bool edge = false)
    {
        var c = Img(p, x, y, w, h, ClanArt.Plain(6), CARD);
        var line = Img(c.transform, 0, 0, w, 1, null, LINE);
        Img(c.transform, 0, h - 1, w, 1, null, LINE);
        Img(c.transform, 0, 0, 1, h, null, LINE);
        Img(c.transform, w - 1, 0, 1, h, null, LINE);
        if (edge)
            Img(c.transform, 0, 0, 4, h, null, EDGE);
        return c.rectTransform;
    }

    static void Generator(JsonElement r, float cw, float ch)
    {
        var info = A(r, "ticket_info");
        if (info.Count == 0)
        {
            Txt(content, 0, 20, cw, 30, L("No tickets in this world.", "В этом мире нет билетов."), 14, MUTED, TextAlignmentOptions.Center);
            return;
        }
        var sel = info.FirstOrDefault(t => S(t, "key") == ticket);
        if (sel.ValueKind != JsonValueKind.Object)
        {
            sel = info[0];
            ticket = S(sel, "key");
        }
        var tk = O(r, "tickets");
        float lw = (float)Math.Floor(cw * 0.52), rw = cw - lw - 12;
        var left = Card(content, 0, 0, lw, ch, true);
        Txt(left, 16, 8, lw - 24, 22, L("H.I.T.A.C. Generator", "Генератор H.I.T.A.C."), 16, TEXT, TextAlignmentOptions.MidlineLeft, true);
        Txt(left, 16, 30, lw - 24, 16, L("Select a ticket · each next H.I.T.A.C. gives x", "Выберите билет · следующий H.I.T.A.C. даст x") + Num(D(r, "mult")),
            10.5f, COUNT, TextAlignmentOptions.MidlineLeft);
        // the tickets
        float tw = 70, tgap = Math.Min(28, (lw - 32 - tw * info.Count) / Math.Max(1, info.Count - 1));
        for (int i = 0; i < info.Count; i++)
        {
            var t = info[i];
            string key = S(t, "key");
            float x = 16 + i * (tw + tgap);
            var b = Btn(left, x, 52, tw, 84, () => { ticket = key; result = ""; dirty = true; }, key == ticket ? ClanArt.Tab(true) : ClanArt.Plain(6));
            b.GetComponent<Image>().color = key == ticket ? Color.white : new Color(0, 0, 0, 0.25f);
            var pic = Pic(S(t, "img"));
            if (pic != null)
            {
                var im = Img(b.transform, 7, 4, 56, 56, pic, Color.white);
                im.preserveAspect = true;
            }
            Txt(b.transform, 0, 60, tw, 20, Num(D(tk, key)), 14, key == ticket ? Color.white : COUNT, TextAlignmentOptions.Center, true);
        }
        // the generator
        float gy = 146, gh = Math.Max(120, ch - gy - 82);
        genBox = Box(left, "generator", 12, gy, lw - 24, gh);
        Img(genBox, 0, 0, lw - 24, gh, ClanArt.Plain(6), new Color(0, 0, 0, 0.25f));
        var gp = Pic("Hitac_generator.png");
        if (gp != null)
        {
            var gi = Img(genBox, 4, 4, lw - 32, gh - 8, gp, Color.white);
            gi.preserveAspect = true;
        }
        var selPic = Pic(S(sel, "img"));
        flyRt = Img(genBox, 0, 0, 64, 64, selPic, new Color(1, 1, 1, 0)).rectTransform;
        popRt = Img(genBox, 0, 0, 80, 80, null, new Color(1, 1, 1, 0)).rectTransform;
        // spin buttons and the result
        int have = (int)D(tk, ticket);
        float by = gy + gh + 10, bx = 16;
        foreach (var n in A(r, "spins").Select(x => (int)x.GetDouble()).DefaultIfEmpty(1))
        {
            int times = n;
            string label = times == 1 ? L("Spin", "Крутить") : L("Spin x", "Крутить x") + times;
            Button(left, bx, by, 130, 30, label, GOLD, () => Spin(ticket, times), have >= times && !acting);
            bx += 138;
        }
        Txt(left, 16, by + 36, lw - 32, 30, result, 12, Color.white, TextAlignmentOptions.TopLeft, true, true);
        // the right column: rewards and chances, the logbook
        var right = Card(content, lw + 12, 0, rw, ch);
        var rows = A(sel, "rewards");
        double total = rows.Sum(x => D(x, "chance"));
        total = total > 0 ? total : 1;
        Txt(right, 12, 8, rw - 24, 20, L("Rewards & Chances", "Награды и шансы") + " · " + S(sel, "name"), 13, TEXT, TextAlignmentOptions.MidlineLeft, true);
        float y = 32, rowH = 21, maxRows = Math.Max(3, (float)Math.Floor((ch * 0.58f - 32) / rowH));
        foreach (var x in rows.Take((int)maxRows))
        {
            string loot = S(x, "loot");
            var ic = ItemIcon(loot);
            if (ic != null)
            {
                var im = Img(right, 12, y + 1, 19, 19, ic, Color.white);
                im.preserveAspect = true;
            }
            Txt(right, 36, y, rw - 190, rowH, ItemName(loot), 11.5f, TEXT, TextAlignmentOptions.MidlineLeft);
            Txt(right, rw - 150, y, 60, rowH, (D(x, "chance") / total * 100).ToString("0.##", CultureInfo.InvariantCulture) + "%", 11.5f, BLUE, TextAlignmentOptions.MidlineRight);
            double lo = D(x, "min"), hi = D(x, "max");
            Txt(right, rw - 86, y, 74, rowH, lo == hi ? Num(lo) : Num(lo) + "–" + Num(hi), 11.5f, TEXT, TextAlignmentOptions.MidlineRight);
            y += rowH;
        }
        if (rows.Count > maxRows)
            Txt(right, 12, y, rw - 24, 16, L($"+ {rows.Count - (int)maxRows} more (the panel's Event Center shows all)", $"+ ещё {rows.Count - (int)maxRows} (все — в «Центре событий» панели)"),
                10.5f, MUTED, TextAlignmentOptions.MidlineLeft);
        float ly = Math.Max(y + 22, ch * 0.6f);
        Img(right, 12, ly - 8, rw - 24, 1, null, LINE);
        Txt(right, 12, ly, rw - 24, 20, L("Logbook (last 10)", "Журнал (последние 10)"), 13, TEXT, TextAlignmentOptions.MidlineLeft, true);
        ly += 24;
        var log = A(r, "log");
        if (log.Count == 0)
            Txt(right, 12, ly, rw - 24, 18, L("No rewards yet.", "Наград пока нет."), 11.5f, MUTED, TextAlignmentOptions.MidlineLeft);
        foreach (var x in log)
        {
            if (ly + 19 > ch - 6)
                break;
            string loot = S(x, "loot");
            var ic = ItemIcon(loot);
            if (ic != null)
            {
                var im = Img(right, 12, ly + 1, 17, 17, ic, Color.white);
                im.preserveAspect = true;
            }
            string tname = S(info.FirstOrDefault(t => S(t, "key") == S(x, "ticket")), "name");
            Txt(right, 34, ly, rw - 46, 19, Num(D(x, "amount")) + " " + ItemName(loot) + (tname.Length > 0 ? "  ·  " + tname : ""), 11, TEXT, TextAlignmentOptions.MidlineLeft);
            ly += 19;
        }
    }

    // the ticket's flight into the generator (0.75 s) and the reward popping out (2.2 s), drawn over the generator picture
    static void Animate()
    {
        if (genBox == null || flyRt == null || popRt == null)
            return;
        var gs = genBox.rect.size;
        float t = Time.unscaledTime - flyStart;
        var fi = flyRt.GetComponent<Image>();
        if (t >= 0 && t < 0.75f)
        {
            float k = t / 0.75f;
            var from = new Vector2(gs.x * 0.08f, -gs.y * 0.85f);
            var to = new Vector2(gs.x / 2 - 32, -gs.y / 2 + 32);
            flyRt.anchoredPosition = Vector2.Lerp(from, to, k * k);
            flyRt.localScale = Vector3.one * (1.1f - 0.7f * k);
            fi.color = new Color(1, 1, 1, k < 0.85f ? Math.Min(1, k * 4) : (1 - k) / 0.15f);
        }
        else if (fi.color.a != 0)
            fi.color = new Color(1, 1, 1, 0);
        float u = Time.unscaledTime - popStart;
        var pi = popRt.GetComponent<Image>();
        if (u >= 0 && u < 2.2f && !string.IsNullOrEmpty(popLoot))
        {
            var ic = ItemIcon(popLoot);
            if (ic != null && pi.sprite != ic)
            {
                pi.sprite = ic;
                pi.preserveAspect = true;
            }
            float s = u < 0.4f ? 0.2f + 1.15f * (u / 0.4f) : u < 0.66f ? 1.35f - 0.35f * ((u - 0.4f) / 0.26f) : 1f;
            popRt.localScale = Vector3.one * s;
            popRt.anchoredPosition = new Vector2(gs.x / 2 - 40, -gs.y / 2 + 40 + (u > 1.76f ? (u - 1.76f) / 0.44f * 40 : 0));
            pi.color = new Color(1, 1, 1, ic == null ? 0 : u < 1.76f ? Math.Min(1, u * 5) : (2.2f - u) / 0.44f);
        }
        else if (pi.color.a != 0)
            pi.color = new Color(1, 1, 1, 0);
    }

    static void Fanshop(JsonElement r, float cw, float ch)
    {
        double coins = D(r, "coins");
        var top = Card(content, 0, 0, cw, 82, true);
        var coin = Pic(S(r, "coin_img"));
        if (coin != null)
        {
            var im = Img(top, 14, 7, 68, 68, coin, Color.white);
            im.preserveAspect = true;
        }
        Txt(top, 92, 6, 300, 46, Num(coins), 34, Color.white, TextAlignmentOptions.MidlineLeft, true);
        Txt(top, 92, 52, 300, 20, L("Spaceball Coins", "Монеты Спейсбола"), 12, COUNT, TextAlignmentOptions.MidlineLeft);
        Txt(top, cw - 360, 10, 344, 60, L("Spaceball Coins come from the boxes of a Spaceball goal (4-4).", "Монеты Спейсбола падают из ящиков за гол в Спейсболе (4-4)."),
            11.5f, BLUE, TextAlignmentOptions.MidlineRight, true, true);
        var prods = A(r, "products");
        float gy = 92, gh = ch - gy - 34, cardW = 196, cardH = 176, gap = 10;
        int cols = Math.Max(1, (int)Math.Floor((cw + gap) / (cardW + gap))), rowsFit = Math.Max(1, (int)Math.Floor((gh + gap) / (cardH + gap)));
        cardW = (cw - gap * (cols - 1)) / cols;
        int per = cols * rowsFit, pages = Math.Max(1, (prods.Count + per - 1) / per);
        page = Math.Clamp(page, 0, pages - 1);
        int i = 0;
        foreach (var p in prods.Skip(page * per).Take(per))
        {
            float x = (i % cols) * (cardW + gap), y = gy + (i / cols) * (cardH + gap);
            Product(r, p, x, y, cardW, cardH, coins);
            i++;
        }
        if (pages > 1)
        {
            float py = ch - 28;
            Button(content, cw / 2 - 120, py, 60, 26, "◀", TEXT, () => { page--; dirty = true; }, page > 0);
            Txt(content, cw / 2 - 56, py, 112, 26, L($"page {page + 1} / {pages}", $"стр. {page + 1} / {pages}"), 12, MUTED, TextAlignmentOptions.Center);
            Button(content, cw / 2 + 60, py, 60, 26, "▶", TEXT, () => { page++; dirty = true; }, page < pages - 1);
        }
    }

    static void Product(JsonElement r, JsonElement p, float x, float y, float w, float h, double coins)
    {
        string key = S(p, "key"), loot = S(p, "loot"), mode = S(p, "mode");
        bool once = mode == "once", batch = mode == "batch", owned = B(p, "owned");
        int step = batch ? Math.Max(1, (int)D(p, "per")) : 1, price = (int)D(p, "coins");
        if (!qty.TryGetValue(key, out int q) || q < step)
            q = step;
        if (batch && q % step != 0)
            q = q / step * step;
        long cost = once ? price : batch ? (long)(q / step) * price : (long)q * price;
        var c = Card(content, x, y, w, h);
        var ic = ItemIcon(loot);
        if (ic != null)
        {
            var im = Img(c, 10, 8, 44, 44, ic, Color.white);
            im.preserveAspect = true;
        }
        Txt(c, 60, 8, w - 68, 44, ItemName(loot), 12.5f, Color.white, TextAlignmentOptions.MidlineLeft, true, true);
        string priceText = once ? L($"Price: {Num(price)} Coins", $"Цена: {Num(price)} мон.") : batch ? L($"Price: {Num(price)} Coin = {Num(step)} shots", $"Цена: {Num(price)} мон. = {Num(step)} выстр.")
            : L($"Price: {Num(price)} Coins = 1", $"Цена: {Num(price)} мон. = 1");
        Txt(c, 10, 56, w - 20, 18, priceText, 11.5f, TEXT, TextAlignmentOptions.MidlineLeft, true);
        // amount: - / + (x10 with the right button), the total
        if (!once)
        {
            Button(c, 10, 80, 30, 26, "−", TEXT, () => { qty[key] = Math.Max(step, q - step); dirty = true; }, q > step);
            Img(c, 44, 80, w - 132, 26, ClanArt.Plain(2), new Color(0, 0, 0, 0.6f));
            Txt(c, 44, 80, w - 132, 26, Num(q), 13, Color.white, TextAlignmentOptions.Center, true);
            Button(c, w - 84, 80, 30, 26, "+", TEXT, () => { qty[key] = q + step; dirty = true; }, true);
            Button(c, w - 50, 80, 40, 26, "+10", TEXT, () => { qty[key] = q + step * 10; dirty = true; }, true);
        }
        else
            Txt(c, 10, 80, w - 20, 26, owned ? L("Already yours", "Уже есть") : L("Once per pilot", "Один раз"), 11.5f, owned ? GREEN : MUTED, TextAlignmentOptions.Center, true);
        Txt(c, 10, 110, w - 20, 16, L($"Total: {Num(cost)} Coins", $"Итого: {Num(cost)} мон."), 11, cost > coins ? RED : TOTAL, TextAlignmentOptions.Center, true);
        int n = once ? 1 : q;
        Button(c, w / 2 - 66, h - 40, 132, 30, owned ? L("Owned", "Уже есть") : L("Buy", "Купить"), GREEN, () => Buy(key, n), !owned && cost <= coins && !acting);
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
            var go = new GameObject("openorbit_event_measure");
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
            catch (Exception e) { Log?.LogWarning("events window (click): " + e.Message); }
        }));
        return b;
    }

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
