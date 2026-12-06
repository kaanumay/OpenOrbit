// GG tokens in the client's Galaxy Gates window (user request 2026-11-23): under "Uridium / Extra energy" a third line with the small gold GG
// coin (the client's GGEU picture) and the number of tokens left, inside the same box; a "Complete now" button (a copy of Buy lives) in the
// bottom bar exactly between "Buy lives" and "Prepare jump".
// Third round (user screenshot 2026-11-23: the token line lay over MULTIPLIER, the box was not taller): the window's layout comes from the
// prefab itself now (UIGalaxyGates in ui_assets_all.bundle, read with a type-tree dump): the box is 'topRight' (262 x 43) with one simple
// picture 'stats_bg' (metal top, row 1, the separator line at pixel row 24, row 2, the bottom border at rows 39-42); stretching it would move
// the line, so the box is drawn from two pieces of the same texture (rows 0-38, then rows 24-42 once more under it): row 3 gets its own
// separator and the box is one row (15) taller. Under the box, as in the prefab: '_mid' (MULTIPLIER, starts at the box's bottom), '_bottom'
// (the energy machine, the materializer's effect group, the LOG title, the log list anchored at the bottom) and '_kgroup' (Kronos, starts
// just under the box). They move one row down, the log list gets one row shorter (its bottom stays: "if the log gets a bit shorter it is
// fine"). '_bottom' has an Animator and the window an opening animation, so the offsets are kept in LateUpdate (after the animators) on top
// of whatever value the client or an animation gives them (KeepPos / KeepSize).
// Earlier lessons (live 2026-11-23): a copied client text keeps the client's localisation (texts here are new ones), the bottom buttons are
// animated (the button's place is recomputed every frame), nothing is added into the client's layout groups (own objects ignore layouts).
// The token is the server's GGEU (galaxy_gates.AUTO_TOKEN); a click completes the shown gate with one token, only a gate the pilot has completed
// by playing it (Gates.auto_complete). The client has no request for this: the plugin asks the game server's local channel (panel_channel.py
// GET /gates, POST /gates/complete; port and key in panel_channel.json, its path in BepInEx/openorbit/channel_path.txt), off the main thread.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

public class GateTokens : MonoBehaviour
{
    public GateTokens(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    static UIGalaxyGates window;
    const string ICON = "openorbit_gg_token_icon", VALUE = "openorbit_gg_token_value", BUTTON = "openorbit_gg_complete";
    const string BOX_TOP = "openorbit_gg_box_top", BOX_BOTTOM = "openorbit_gg_box_bottom";
    // 'stats_bg' (pixel rows top-down): the separator between the rows is row 24, row 2 ends at row 38, the bottom border is rows 39-42
    const int SPRITE_W = 262, SPRITE_H = 43, SEPARATOR = 24, ROW2_END = 38;
    static readonly HttpClient http = new() { Timeout = TimeSpan.FromSeconds(5) };

    // the server's answer (written by the HTTP task, read on the main thread)
    static volatile int tokens = -1;                       // -1: not known yet, -2: the server does not answer
    static volatile string owns = "";                      // "uid:own:key;..." of the gates
    static volatile string notice;                         // a short line on the button after a click (error / done)
    static float noticeUntil, nextPoll, next;
    static volatile bool busy;
    static bool warned, boxWarned;
    static readonly Dictionary<int, Vector2> keptPos = new(), keptSize = new();     // what this plugin last set (instance id -> value)

    internal static void Apply(Harmony h)
    {
        foreach (var name in new[] { "ShowWindow", "RefreshInfo", "HideWindow" })
        {
            var m = AccessTools.Method(typeof(UIGalaxyGatesSystem), name);
            if (m != null)
                h.Patch(m, postfix: new HarmonyMethod(typeof(GateTokens), nameof(Caught)));
        }
    }

    static void Caught(object __0)
    {
        if (__0 is UIGalaxyGates w)
            window = w;
    }

    // the button's texts in the client's language (Lang.cs: Russian here, the panel's other languages from plugin_texts.json)
    static string Text(string key)
    {
        return key switch
        {
            "button" => Lang.L("Complete now", "Закрыть немедленно"),
            "price" => Lang.L("(1 GG token)", "(1 жетон GG)"),
            "no_token" => Lang.L("(no GG token)", "(нет жетонов GG)"),
            "not_own" => Lang.L("(complete it yourself first)", "(сначала пройдите сами)"),
            "not_open" => Lang.L("(prepare the gate first)", "(сначала подготовьте врата)"),
            "inside" => Lang.L("(you are in this gate)", "(вы во вратах)"),
            "offline" => Lang.L("(server not answering)", "(сервер не отвечает)"),
            "done" => Lang.L("(gate completed)", "(врата закрыты)"),
            _ => key,
        };
    }

    // ------------------------------------------------------------ the server's local channel
    internal static (int port, string key) Channel()
    {
        string dir = Path.Combine(Paths.BepInExRootPath, "openorbit");
        string p = null;
        if (File.Exists(Path.Combine(dir, "channel_path.txt")))
            p = File.ReadAllText(Path.Combine(dir, "channel_path.txt"), Encoding.UTF8).Trim();
        else if (File.Exists(Path.Combine(dir, "settings_path.txt")))
        {
            // an older panel writes only the save's settings path: <server>/save/slots/<slot>/settings.json -> <server>/logs/panel_channel.json
            var slot = Path.GetDirectoryName(File.ReadAllText(Path.Combine(dir, "settings_path.txt"), Encoding.UTF8).Trim());
            var server = slot != null ? Directory.GetParent(slot)?.Parent?.Parent : null;
            if (server != null)
                p = Path.Combine(server.FullName, "logs", "panel_channel.json");
        }
        if (p == null || !File.Exists(p))
            return (0, null);
        using var doc = JsonDocument.Parse(File.ReadAllText(p, Encoding.UTF8));
        var r = doc.RootElement;
        return (r.TryGetProperty("port", out var po) ? po.GetInt32() : 0, r.TryGetProperty("key", out var k) ? k.GetString() : null);
    }

    internal static async Task<JsonDocument> Call(string route, string body)
    {
        var (port, key) = Channel();
        if (port == 0 || key == null)
            return null;
        using var req = new HttpRequestMessage(body == null ? HttpMethod.Get : HttpMethod.Post, $"http://127.0.0.1:{port}{route}");
        req.Headers.Add("X-Anahtar", key);
        if (body != null)
            req.Content = new StringContent(body, Encoding.UTF8, "application/json");
        using var res = await http.SendAsync(req).ConfigureAwait(false);
        return JsonDocument.Parse(await res.Content.ReadAsStringAsync().ConfigureAwait(false));
    }

    static void Poll()
    {
        if (busy)
            return;
        busy = true;
        Task.Run(async () =>
        {
            try
            {
                using var d = await Call("/gates", null).ConfigureAwait(false);
                if (d == null)
                {
                    tokens = -2;
                    return;
                }
                var r = d.RootElement;
                tokens = r.TryGetProperty("tokens", out var t) ? t.GetInt32() : 0;
                var sb = new StringBuilder();
                if (r.TryGetProperty("gates", out var gs))
                    foreach (var g in gs.EnumerateArray())
                        sb.Append(g.GetProperty("uid").GetInt32()).Append(':').Append(g.GetProperty("own").GetBoolean() ? 1 : 0).Append(':')
                          .Append(g.GetProperty("key").GetString()).Append(':')
                          // built and prepared (its portal on the map) and the player not in it: only then can a token complete it
                          .Append(g.TryGetProperty("ready", out var rd) && rd.GetBoolean() ? 1 : 0).Append(':')
                          .Append(g.TryGetProperty("inside", out var ins) && ins.GetBoolean() ? 1 : 0).Append(';');
                owns = sb.ToString();
            }
            catch (Exception)
            {
                tokens = -2;
            }
            finally
            {
                busy = false;
            }
        });
    }

    static (bool own, string key, bool open, bool inside) Gate(int uid)
    {
        foreach (var part in (owns ?? "").Split(';'))
        {
            var f = part.Split(':');
            if (f.Length >= 3 && int.TryParse(f[0], out int u) && u == uid)
                return (f[1] == "1", f[2], f.Length > 3 && f[3] == "1", f.Length > 4 && f[4] == "1");
        }
        return (false, null, false, false);
    }

    static void Complete()
    {
        var w = window;
        if (w == null || busy)
            return;
        int uid = 0;
        string name = "";
        try
        {
            uid = w.GateCom != null ? w.GateCom.DisplayedGateID : 0;
            name = w.CurrentName ?? "";
        }
        catch (Exception) { }
        var (_, key, _, _) = Gate(uid);
        string body = JsonSerializer.Serialize(new Dictionary<string, object> { ["id"] = uid, ["gate"] = key ?? "", ["name"] = name });
        busy = true;
        Task.Run(async () =>
        {
            try
            {
                using var d = await Call("/gates/complete", body).ConfigureAwait(false);
                var r = d?.RootElement;
                if (r == null)
                    notice = "offline";
                else if (r.Value.TryGetProperty("done", out var ok) && ok.GetBoolean())
                {
                    notice = "done";
                    if (r.Value.TryGetProperty("tokens", out var t))
                        tokens = t.GetInt32();
                }
                else
                    notice = r.Value.TryGetProperty("error", out var e) ? e.GetString() : "offline";
            }
            catch (Exception)
            {
                notice = "offline";
            }
            finally
            {
                busy = false;
                nextPoll = 0;
            }
        });
        noticeUntil = Time.unscaledTime + 4f;
        Log?.LogInfo($"GG tokens: complete gate {uid} ({key ?? name})");
    }

    // ------------------------------------------------------------ the window (LateUpdate: after the window's animators)
    void LateUpdate()
    {
        var w = window;
        if (w == null)
            return;
        try
        {
            if (!w.IsOpen)
                return;
            var v = w.View;
            if (v == null || v.EnergyNameTextMeshProUGUI == null || v.EnergyTextMeshProUGUI == null || v.UridiumNameTextMeshProUGUI == null)
                return;
            if (Time.unscaledTime >= nextPoll)
            {
                nextPoll = Time.unscaledTime + 3f;
                Poll();
            }
            var box = v.UridiumNameTextMeshProUGUI.rectTransform.parent.TryCast<RectTransform>();       // 'topRight'
            if (box == null)
                return;
            float pitch = Box(box);
            Shift(v, pitch);
            Row(v, box, pitch);
            if (Time.unscaledTime >= next)
            {
                next = Time.unscaledTime + 0.25f;
                Label(w, v);
            }
            Place(v);
        }
        catch (Exception e)
        {
            if (!warned)
                Log?.LogWarning("GG tokens: " + e);
            warned = true;
            window = null;                                     // the window was released (a map change): wait for the next one
        }
    }

    // ------------------------------------------------------------ the box: one row taller, drawn from two pieces of its own picture
    static float Box(RectTransform box)
    {
        var img = box.GetComponent<Image>();
        float ky = box.rect.height / SPRITE_H, kx = box.rect.width / SPRITE_W;
        float pitch = (ROW2_END + 1 - SEPARATOR) * ky;                      // one row (15)
        if (box.Find(BOX_TOP) != null)
        {
            if (img != null && img.enabled)
                img.enabled = false;
            return pitch;
        }
        var sp = img != null ? img.sprite : null;
        if (sp == null || sp.texture == null || Math.Abs(sp.rect.width - SPRITE_W) > 0.5f || Math.Abs(sp.rect.height - SPRITE_H) > 0.5f)
        {
            if (!boxWarned)
                Log?.LogWarning($"GG tokens: the currency box picture is not the {SPRITE_W}x{SPRITE_H} 'stats_bg' ({(sp != null ? sp.name + " " + sp.rect.size : "none")}): the token row goes under it");
            boxWarned = true;
            return pitch;
        }
        var tr = sp.textureRect;
        // texture rows run bottom-up: rows 24-42 (top-down) are the texture's lowest 19 rows, rows 0-38 its highest 39
        Piece(box, BOX_BOTTOM, sp, img, new Rect(tr.x, tr.y, tr.width, SPRITE_H - SEPARATOR), -(ROW2_END + 1) * ky, kx, ky);
        Piece(box, BOX_TOP, sp, img, new Rect(tr.x, tr.y + (SPRITE_H - (ROW2_END + 1)), tr.width, ROW2_END + 1), 0, kx, ky);
        img.enabled = false;
        Log?.LogInfo($"GG tokens: currency box '{box.name}' {box.rect.size} drawn one row ({pitch:0.#}) taller from two pieces of '{sp.name}'");
        return pitch;
    }

    static void Piece(RectTransform box, string name, Sprite sp, Image src, Rect texRect, float top, float kx, float ky)
    {
        var rt = Fresh(box, name);
        rt.anchorMin = rt.anchorMax = new Vector2(0.5f, 1f);
        rt.pivot = new Vector2(0.5f, 1f);
        rt.sizeDelta = new Vector2(texRect.width * kx, texRect.height * ky);
        rt.anchoredPosition = new Vector2(0, top);
        rt.SetAsFirstSibling();                                              // behind the client's texts
        var im = rt.gameObject.AddComponent<Image>();
        im.sprite = Sprite.Create(sp.texture, texRect, new Vector2(0.5f, 0.5f), sp.pixelsPerUnit, 0, SpriteMeshType.FullRect);
        im.type = Image.Type.Simple;
        im.color = src.color;
        if (src.material != null && src.material != src.defaultMaterial)
            im.material = src.material;
        im.raycastTarget = false;
    }

    // ------------------------------------------------------------ under the box: one row lower, the log one row shorter
    static void Shift(UIGalaxyGatesViewComponent v, float pitch)
    {
        var down = new Vector2(0, -pitch);
        KeepPos(Rt(v.MidImage), down);                                       // MULTIPLIER
        var bottom = v.BottomAnimator != null ? v.BottomAnimator.transform : null;
        if (bottom != null)
        {
            if (v.EnergyBtnButton != null)
                KeepPos(v.EnergyBtnButton.transform.parent.TryCast<RectTransform>(), down);     // the energy machine
            KeepPos(Rt(v.EffGroupImage), down);                                // the materializer's effect
            for (int i = 0; i < bottom.childCount; i++)
            {
                var c = bottom.GetChild(i);
                if (c.Find("title") != null)
                    KeepPos(c.TryCast<RectTransform>(), down);                 // LOG
            }
            if (v.LogScrollLoopListView != null)
                KeepSize(v.LogScrollLoopListView.transform.TryCast<RectTransform>(), down);   // the log list: its bottom stays
        }
        if (v.KgroupTransform != null)
            KeepPos(v.KgroupTransform.TryCast<RectTransform>(), new Vector2(0, -pitch * 0.7f));   // Kronos (starts 9 under the box's old bottom)
    }

    static RectTransform Rt(Component c) => c != null ? c.transform.TryCast<RectTransform>() : null;

    // an offset kept on a client element: if its value is still the one set here nothing changes, a new value (the client's code, an animation)
    // gets the offset again
    static void KeepPos(RectTransform rt, Vector2 by)
    {
        if (rt == null)
            return;
        int id = rt.GetInstanceID();
        var cur = rt.anchoredPosition;
        if (keptPos.TryGetValue(id, out var last) && (cur - last).sqrMagnitude < 1e-4f)
            return;
        rt.anchoredPosition = cur + by;
        keptPos[id] = rt.anchoredPosition;
    }

    static void KeepSize(RectTransform rt, Vector2 by)
    {
        if (rt == null)
            return;
        int id = rt.GetInstanceID();
        var cur = rt.sizeDelta;
        if (keptSize.TryGetValue(id, out var last) && (cur - last).sqrMagnitude < 1e-4f)
            return;
        rt.sizeDelta = new Vector2(cur.x + by.x, Math.Max(20f, cur.y + by.y));
        keptSize[id] = rt.sizeDelta;
    }

    // ------------------------------------------------------------ geometry (world space, for the bottom bar's button)
    static Il2CppStructArray<Vector3> corners;

    static (float l, float b, float r, float t) W(RectTransform rt)
    {
        corners ??= new Il2CppStructArray<Vector3>(4);
        rt.GetWorldCorners(corners);
        float l = float.MaxValue, b = float.MaxValue, r = float.MinValue, t = float.MinValue;
        for (int i = 0; i < 4; i++)
        {
            var p = corners[i];
            l = Math.Min(l, p.x); r = Math.Max(r, p.x); b = Math.Min(b, p.y); t = Math.Max(t, p.y);
        }
        return (l, b, r, t);
    }

    static void Ignore(GameObject go)
    {
        var le = go.GetComponent<LayoutElement>() ?? go.AddComponent<LayoutElement>();
        le.ignoreLayout = true;                                  // never moved or sized by a layout group of the client
    }

    static RectTransform Fresh(Transform parent, string name)
    {
        var go = new GameObject(name);
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(parent, false);
        rt.anchorMin = rt.anchorMax = new Vector2(0.5f, 0.5f);
        rt.pivot = new Vector2(0.5f, 0.5f);
        Ignore(go);
        return rt;
    }

    // the small gold GG coin: the client's own GGEU picture (its Items atlas), else a gold coin drawn here
    static Sprite coin;
    static float coinRetry;

    static Sprite Coin()
    {
        if (coin != null)
            return coin;
        if (Time.unscaledTime < coinRetry)
            return ClanArt.GoldCoin();
        coinRetry = Time.unscaledTime + 5f;                    // the Items atlas may load later: look again in a while
        try
        {
            var all = Resources.FindObjectsOfTypeAll(Il2CppInterop.Runtime.Il2CppType.Of<UnityEngine.U2D.SpriteAtlas>());
            foreach (var o in all)
            {
                var atlas = o.TryCast<UnityEngine.U2D.SpriteAtlas>();
                if (atlas == null)
                    continue;
                foreach (var n in new[] { "ggeu_30x30", "ggeu_100x100" })
                {
                    var s = atlas.GetSprite(n);
                    if (s != null)
                    {
                        coin = s;
                        Log?.LogInfo($"GG tokens: coin picture '{n}' from atlas '{atlas.name}'");
                        return coin;
                    }
                }
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("GG tokens (coin): " + e.Message);
        }
        return ClanArt.GoldCoin();
    }

    // the third line, in the box's own units: the coin where the "Extra energy" name starts, the count where the energy value is, one row lower
    static void Row(UIGalaxyGatesViewComponent v, RectTransform box, float pitch)
    {
        var en = v.EnergyNameTextMeshProUGUI.rectTransform;
        var ev = v.EnergyTextMeshProUGUI.rectTransform;
        var iconT = box.Find(ICON);
        var valueT = box.Find(VALUE);
        RectTransform icon = iconT != null ? iconT.TryCast<RectTransform>() : null, value = valueT != null ? valueT.TryCast<RectTransform>() : null;
        if (icon == null)
        {
            icon = Fresh(box, ICON);
            var img = icon.gameObject.AddComponent<Image>();
            img.preserveAspect = true;
            img.raycastTarget = false;
        }
        var pic = icon.GetComponent<Image>();
        var sprite = Coin();
        if (pic != null && pic.sprite != sprite)
            pic.sprite = sprite;
        if (value == null)
        {
            value = Fresh(box, VALUE);
            var src = v.EnergyTextMeshProUGUI;
            var t = value.gameObject.AddComponent<TextMeshProUGUI>();
            t.font = src.font;
            t.fontSharedMaterial = src.fontSharedMaterial;
            t.fontSize = src.fontSize;
            t.fontStyle = src.fontStyle;
            t.color = src.color;
            t.alignment = TextAlignmentOptions.Right;
            t.enableWordWrapping = false;
            t.overflowMode = TextOverflowModes.Overflow;
            t.raycastTarget = false;
        }
        var er = en.rect;
        var ep = en.localPosition;
        float size = Math.Min(er.height, pitch * 0.85f);                    // the coin about as tall as the "Extra energy" text
        float left = ep.x - er.width * en.pivot.x;
        float cy = ep.y + (0.5f - en.pivot.y) * er.height - pitch;
        icon.pivot = new Vector2(0.5f, 0.5f);
        icon.sizeDelta = new Vector2(size, size);
        icon.localPosition = new Vector3(left + size / 2, cy, ep.z);
        value.pivot = ev.pivot;
        value.sizeDelta = ev.rect.size;
        var vp = ev.localPosition;
        value.localPosition = new Vector3(vp.x, vp.y - pitch, vp.z);
        var vt = value.GetComponent<TextMeshProUGUI>();
        string want = tokens >= 0 ? tokens.ToString("N0", CultureInfo.InvariantCulture) : "—";
        if (vt.text != want)
            vt.text = want;
        if (!icon.gameObject.activeSelf) icon.gameObject.SetActive(true);
        if (!value.gameObject.activeSelf) value.gameObject.SetActive(true);
    }

    // ------------------------------------------------------------ the button
    static RectTransform Button(UIGalaxyGatesViewComponent v)
    {
        var lives = v.LivesBtnButton;
        if (lives == null)
            return null;
        var lr = lives.GetComponent<RectTransform>();
        var parent = lr.parent;
        var found = parent.Find(BUTTON);
        if (found != null)
            return found.TryCast<RectTransform>();
        var go = UnityEngine.Object.Instantiate(lives.gameObject, parent);
        go.name = BUTTON;
        foreach (var l in go.GetComponentsInChildren<EventTriggerListener>(true))       // not the client's handlers of the original
            UnityEngine.Object.Destroy(l);
        foreach (var a in go.GetComponentsInChildren<Animator>(true))                  // not animated by the bottom bar's controller
            UnityEngine.Object.Destroy(a);
        Ignore(go);
        var btn = go.GetComponent<UnityEngine.UI.Button>();
        btn.onClick = new UnityEngine.UI.Button.ButtonClickedEvent();
        btn.onClick.AddListener((UnityEngine.Events.UnityAction)(Action)Complete);
        Log?.LogInfo("GG tokens: Complete now button made from Buy lives");
        return go.GetComponent<RectTransform>();
    }

    // every frame: in the middle between Buy lives and Prepare jump, as tall as Buy lives, as wide as the gap allows
    static void Place(UIGalaxyGatesViewComponent v)
    {
        var rt = Button(v);
        if (rt == null || v.JumpBtnButton == null)
            return;
        var lr = v.LivesBtnButton.GetComponent<RectTransform>();
        var jr = v.JumpBtnButton.GetComponent<RectTransform>();
        var a = W(lr);
        var j = W(jr);
        float sx = Math.Abs(rt.lossyScale.x) > 1e-7f ? rt.lossyScale.x : 1f, sy = Math.Abs(rt.lossyScale.y) > 1e-7f ? rt.lossyScale.y : 1f;
        float gap = j.l - a.r, margin = (a.r - a.l) * 0.04f;
        float wW = Math.Min(a.r - a.l, Math.Max((a.r - a.l) * 0.5f, gap - 2 * margin)), hW = a.t - a.b;
        rt.anchorMin = rt.anchorMax = new Vector2(0.5f, 0.5f);
        rt.pivot = new Vector2(0.5f, 0.5f);
        rt.sizeDelta = new Vector2(wW / sx, hW / sy);
        rt.position = new Vector3((a.r + j.l) / 2, (a.b + a.t) / 2, lr.position.z);
        rt.gameObject.SetActive(v.LivesBtnButton.gameObject.activeInHierarchy || v.JumpBtnButton.gameObject.activeInHierarchy);
    }

    static void Label(UIGalaxyGates w, UIGalaxyGatesViewComponent v)
    {
        var rt = Button(v);
        if (rt == null)
            return;
        var btn = rt.GetComponent<UnityEngine.UI.Button>();
        int uid = 0;
        try { uid = w.GateCom != null ? w.GateCom.DisplayedGateID : 0; } catch (Exception) { }
        var (own, _, open, inside) = Gate(uid);
        bool can = own && open && !inside && tokens > 0 && !busy;
        string second = notice != null && Time.unscaledTime < noticeUntil ? Text(notice)
            : tokens == -2 ? Text("offline") : !own ? Text("not_own") : !open ? Text("not_open") : inside ? Text("inside")
            : tokens <= 0 ? Text("no_token") : Text("price");
        if (notice != null && Time.unscaledTime >= noticeUntil)
            notice = null;
        if (btn != null)
            btn.interactable = can;
        var label = rt.GetComponentInChildren<TextMeshProUGUI>(true);
        if (label != null)
        {
            string want = Text("button") + "\n<size=80%>" + second + "</size>";
            if (label.text != want)
            {
                label.enableWordWrapping = false;
                label.enableAutoSizing = true;
                label.fontSizeMax = Math.Max(label.fontSizeMax, label.fontSize);
                label.fontSizeMin = Math.Min(label.fontSizeMin, label.fontSize * 0.55f);
                label.text = want;
            }
        }
    }
}
