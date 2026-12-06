// Euro jackpot in the User window (user request 2026-11-14): bonus boxes hold euro cents (server world.jackpot_drop); the client's User window
// (UIUserViewComponent: ID, EP, level, honor, N.O.V.A. on the left; premium, credits, uridium, booty keys, jump vouchers on the right) has no
// jackpot row. The right column has a free line under the booty keys (beside the N.O.V.A. row): the plugin puts a "€ 0.00" row there
// (copies of the keys' text: a gold "€" in place of the icon, the amount in place of the number). If the jump voucher row is in use there,
// the euro row goes one line lower.
// The amount: the total in the client's "0|LM|ST|JPE|<gained>|<total>" line (prefix on BoxCollectResponseAssemblyHelper.AssembleJackpot);
// until the first find, pilot.jackpot from the save's profile.json (next to the settings file named in BepInEx/openorbit/settings_path.txt).
// The window is caught from UIUserSystem.ShowWindow / RefView.
using System;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

public class JackpotRow : MonoBehaviour
{
    public JackpotRow(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    static UIUser window;
    static double amount = -1;               // -1: not read yet
    const string ICON = "openorbit_jackpot_icon", VALUE = "openorbit_jackpot_value";
    float next;
    static bool logged, warned;

    internal static void Apply(Harmony h)
    {
        var show = AccessTools.Method(typeof(UIUserSystem), nameof(UIUserSystem.ShowWindow));
        var refresh = AccessTools.Method(typeof(UIUserSystem), nameof(UIUserSystem.RefView));
        // the client's box line dispatcher answers JPE with "unsupported Command JPE" (live log 2026-11-14) and never reaches
        // AssembleJackpot: the prefix takes the line first
        var jpe = AccessTools.Method(typeof(BoxCollectResponseAssemblyHelper), nameof(BoxCollectResponseAssemblyHelper.AssembleBoxCollectResponse));
        Plugin.Find(show, refresh);
        h.Patch(show, postfix: new HarmonyMethod(typeof(JackpotRow), nameof(Caught)));
        h.Patch(refresh, postfix: new HarmonyMethod(typeof(JackpotRow), nameof(Caught)));
        if (jpe != null)
            h.Patch(jpe, prefix: new HarmonyMethod(typeof(JackpotRow), nameof(Found)));
        else
            Log?.LogWarning("jackpot: AssembleBoxCollectResponse not found (the amount updates only on login)");
        // the Uridium Bank is bought with the euro (server bank.py): after OPEN the server saves the profile and sends the bank info,
        // so the next bank refresh after a click re-reads the amount from the save
        var open = AccessTools.Method(typeof(UIUridiumBankSystem), "OnClickOpenBtn");
        var bank = AccessTools.Method(typeof(UIUridiumBankSystem), "RefView");
        if (open != null && bank != null)
        {
            h.Patch(open, postfix: new HarmonyMethod(typeof(JackpotRow), nameof(Bought)));
            h.Patch(bank, postfix: new HarmonyMethod(typeof(JackpotRow), nameof(BankShown)));
        }
        else
            Log?.LogWarning("jackpot: Uridium Bank methods not found (the amount updates after a bank purchase on the next login)");
    }

    static float reread;                     // the time of the OPEN click (0: none)

    static void Bought() => reread = Time.unscaledTime;

    static void BankShown()
    {
        if (reread > 0 && Time.unscaledTime - reread < 10f)
        {
            reread = 0;
            amount = FromSave();
        }
    }

    static void Caught(UIUser __0)
    {
        if (__0 != null)
            window = __0;
    }

    // the JPE line: [.., JPE, gained, total] -> the total; the client's own handling is skipped (it has none)
    static bool Found(Il2CppStringArray __0)
    {
        try
        {
            if (__0 == null)
                return true;
            int i = -1;
            for (int k = 0; k < __0.Length; k++)
                if (__0[k] == "JPE") { i = k; break; }
            if (i < 0)
                return true;
            if (__0.Length > i + 2 && double.TryParse(__0[i + 2], NumberStyles.Float, CultureInfo.InvariantCulture, out double t))
                amount = t;
            else if (__0.Length > i + 1 && double.TryParse(__0[i + 1], NumberStyles.Float, CultureInfo.InvariantCulture, out double g))
                amount = Math.Max(0, amount) + g;
            return false;
        }
        catch (Exception e)
        {
            Log?.LogWarning("jackpot (line): " + e.Message);
            return true;
        }
    }

    static double FromSave()
    {
        try
        {
            string pointer = Path.Combine(Paths.BepInExRootPath, "openorbit", "settings_path.txt");
            if (!File.Exists(pointer))
                return 0;
            string dir = Path.GetDirectoryName(File.ReadAllText(pointer, Encoding.UTF8).Trim());
            string p = dir != null ? Path.Combine(dir, "profile.json") : null;
            if (p == null || !File.Exists(p))
                return 0;
            using var doc = JsonDocument.Parse(File.ReadAllText(p, Encoding.UTF8));
            if (doc.RootElement.TryGetProperty("pilot", out var pl) && pl.TryGetProperty("jackpot", out var j) && j.ValueKind == JsonValueKind.Number)
                return j.GetDouble();
        }
        catch (Exception e)
        {
            Log?.LogWarning("jackpot (save): " + e.Message);
        }
        return 0;
    }

    // timed Premium's countdown next to the window's "PREMIUM" (user request 2026-11-15: the client's Boosters tab lists only real boosters and
    // drops the server's Premium row): pilot.premium_until from the save (re-read every 30 s; the server writes it when time is added)
    static double premiumUntil;
    static float premiumRead = -100f;
    static string premiumBase;

    static void ReadPremium()
    {
        premiumRead = Time.unscaledTime;
        try
        {
            string pointer = Path.Combine(Paths.BepInExRootPath, "openorbit", "settings_path.txt");
            string dir = File.Exists(pointer) ? Path.GetDirectoryName(File.ReadAllText(pointer, Encoding.UTF8).Trim()) : null;
            string p = dir != null ? Path.Combine(dir, "profile.json") : null;
            premiumUntil = 0;
            if (p == null || !File.Exists(p))
                return;
            using var doc = JsonDocument.Parse(File.ReadAllText(p, Encoding.UTF8));
            if (doc.RootElement.TryGetProperty("pilot", out var pl) && pl.TryGetProperty("premium_until", out var u) && u.ValueKind == JsonValueKind.Number
                && !(pl.TryGetProperty("premium", out var on) && on.ValueKind == JsonValueKind.False))
                premiumUntil = u.GetDouble();
        }
        catch (Exception e)
        {
            Log?.LogWarning("premium (save): " + e.Message);
        }
    }

    static void DrawPremium(UIUserViewComponent v)
    {
        var t = v.IsPremiumTextMeshProUGUI;
        if (t == null)
            return;
        if (Time.unscaledTime - premiumRead > 30f)
            ReadPremium();
        string cur = t.text ?? "";
        int cut = cur.IndexOf(' ');
        if (premiumBase == null || (cut < 0 ? cur : cur.Substring(0, cut)) != premiumBase)
            premiumBase = cut < 0 ? cur : cur.Substring(0, cut);           // the client's own word (PREMIUM / ПРЕМИУМ)
        double left = premiumUntil - DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        string want = left > 0 ? premiumBase + " " + Left(left) : premiumBase;
        if (cur != want)
        {
            t.enableWordWrapping = false;
            if (premiumFont <= 0)
                premiumFont = t.fontSize;
            t.enableAutoSizing = true;                           // a long word (ПРЕМИУМ) shrinks a little instead of ending in "..."
            t.fontSizeMax = premiumFont;
            t.fontSizeMin = premiumFont * 0.7f;
            t.text = want;
        }
    }

    static float premiumFont;

    // the time left (user request 2026-11-23: "PREMIUM 267:..." was cut off): days and hours from one day up, hours and minutes below a day,
    // minutes and seconds in the last hour; the units in the client's language
    static string Left(double left)
    {
        long s = (long)left, d = s / 86400, h = s % 86400 / 3600, m = s % 3600 / 60, sec = s % 60;
        return Lang.Units(d, h, m, sec);              // the panel's 8 languages (Lang.cs), English units otherwise
    }

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.3f;
        try
        {
            var v = window?.View;
            if (v == null || v.KeyTextTextMeshProUGUI == null || v.UserUtidiumTextTextMeshProUGUI == null)
                return;
            if (amount < 0)
                amount = FromSave();
            Draw(v);
            DrawPremium(v);
        }
        catch (Exception e)
        {
            if (!warned)
                Log?.LogWarning("jackpot: " + e);
            warned = true;
            next = Time.unscaledTime + 2f;             // the window may be closed: try again (ShowWindow / RefView catch a new one)
        }
    }

    static void Draw(UIUserViewComponent v)
    {
        var key = v.KeyTextTextMeshProUGUI.rectTransform;
        var uri = v.UserUtidiumTextTextMeshProUGUI.rectTransform;
        var keyIcon = v.UserBootyKeyImage != null ? v.UserBootyKeyImage.rectTransform : null;
        var parent = key.parent;
        if (parent == null)
            return;
        float step = key.anchoredPosition.y - uri.anchoredPosition.y;          // one line (negative: downwards)
        if (Math.Abs(step) < 1f)
            step = -16f;
        var jump = v.JumpTextTextMeshProUGUI;
        bool jumpShown = jump != null && jump.gameObject.activeInHierarchy && !string.IsNullOrWhiteSpace(jump.text)
                         && Math.Abs(jump.rectTransform.anchoredPosition.y - (key.anchoredPosition.y + step)) < Math.Abs(step) / 2;
        float dy = step * (jumpShown ? 2 : 1);
        var value = Make(v.KeyTextTextMeshProUGUI, parent, VALUE);
        var icon = Make(v.KeyTextTextMeshProUGUI, parent, ICON);
        var vr = value.rectTransform;
        vr.anchorMin = key.anchorMin; vr.anchorMax = key.anchorMax; vr.pivot = key.pivot; vr.sizeDelta = key.sizeDelta;
        vr.anchoredPosition = key.anchoredPosition + new Vector2(0, dy);
        var ir = icon.rectTransform;
        if (keyIcon != null && keyIcon.parent == parent)
        {
            ir.anchorMin = keyIcon.anchorMin; ir.anchorMax = keyIcon.anchorMax; ir.pivot = keyIcon.pivot;
            ir.sizeDelta = new Vector2(Math.Max(keyIcon.sizeDelta.x, 16), Math.Max(keyIcon.sizeDelta.y, 16));
            ir.anchoredPosition = keyIcon.anchoredPosition + new Vector2(0, dy);
        }
        else                                                              // the icon sits elsewhere: just left of the amount
        {
            ir.anchorMin = key.anchorMin; ir.anchorMax = key.anchorMax; ir.pivot = key.pivot;
            ir.sizeDelta = new Vector2(16, Math.Max(key.sizeDelta.y, 16));
            ir.anchoredPosition = vr.anchoredPosition + new Vector2(-18, 0);
        }
        icon.alignment = TextAlignmentOptions.Center;
        icon.text = "<color=#F5C542><b>€</b></color>";
        value.text = Math.Max(0, amount).ToString("N2", CultureInfo.InvariantCulture);
        value.gameObject.SetActive(true);
        icon.gameObject.SetActive(true);
        if (!logged)
        {
            logged = true;
            Log?.LogInfo($"jackpot row: keys at {key.anchoredPosition}, step {step}, icon parent ok {keyIcon != null && keyIcon.parent == parent}, jump shown {jumpShown}");
        }
    }

    static TextMeshProUGUI Make(TextMeshProUGUI from, Transform parent, string name)
    {
        var t = parent.Find(name);
        if (t != null)
            return t.GetComponent<TextMeshProUGUI>();
        var go = UnityEngine.Object.Instantiate(from.gameObject, parent);
        go.name = name;
        for (int i = go.transform.childCount - 1; i >= 0; i--)
            UnityEngine.Object.Destroy(go.transform.GetChild(i).gameObject);
        var tmp = go.GetComponent<TextMeshProUGUI>();
        tmp.raycastTarget = false;
        return tmp;
    }
}
