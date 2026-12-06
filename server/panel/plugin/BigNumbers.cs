// Numbers above the client's 32-bit fields (user requests 2026-11-28: "везде убери макс лимит в 2.14 лярда", then "Делай дальше что
// осталось с пределом"). A shield, hit points or a Skylab amount above 2,147,483,647 comes from the server in its 32-bit field scaled so
// that its maximum is 2,147,483,647 (the bars keep their ratio) or, for the Skylab storage, as a mark just below that (server/fit32.py),
// and its real numbers in a LegacyModule line right before the message:
//   "0|OO|BIG|<key>|<value>|<maximum>|<sent value>|<sent maximum>"; "0|OO|BIG|<key>|-": it fits again; "0|OO|BIG|*|-": login, map change.
//   B1 LegacyModuleHandler.Handle: such a line is kept here and goes no further (the client knows no OO).
//   B2 UIShipSystem.RefreshUI (the ship window): the shield and nano hull numbers are the real ones (hero.shield, hero.nano); a number
//      between two lines (the client's own regeneration or tween) is turned to the real scale by the ratio.
//   B3 UIPetSystem.ShieldUpdate / HitPointsUpdate (the P.E.T. window; 64-bit arguments): the real value and maximum (pet.shield, pet.hp).
//   B4 UINewHangarSystem.OnChickInfoBtn (the hangar's ship info): hit points, shield and nano hull (hangar.hp, hangar.shield, hangar.nano).
//   B5 the Skylab window (UISkylabSystem's pages and rows): a mark in a text becomes the real number (skylab.<ore id>).
//   B6 a credits / uridium gain line over 2,147,483,647 ("0|LM|ST|CRE|<gain>|<total>"): the client reads the gain as SafeInt (a bigger one
//      parses as 0: "0 ... deducted"), so BoxCollectResponseAssemblyHelper.AssembleCredits / AssembleUridium get 2,147,483,647 and the log
//      line (MessageHelper.ShowLog) the real gain; the total (SafeLong) was right already. At every reset line the server is told "BIG|1", so
//      it sends such a line whole instead of cut into several (legacy_protocol.split_gain).
// Everything else that shows these values draws bars (selected ships, battle station modules, group members): the ratio is right already.
using System;
using System.Collections.Generic;
using System.Globalization;
using DarkOrbit;
using HarmonyLib;
using net.bigpoint.darkorbit.com.module;
using net.bigpoint.darkorbit.com.module.porting.hangar;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

static class BigNumbers
{
    internal static BepInEx.Logging.ManualLogSource Log;
    const string TAG = "0|OO|BIG|", BUFFS = "0|OO|BUFFS|";

    sealed class Big
    {
        internal long Value, Max, SentValue, SentMax;
        internal bool HasMax;

        public override string ToString() => HasMax ? $"{Value}/{Max} (sent {SentValue}/{SentMax})" : $"{Value} (sent {SentValue})";
    }

    static readonly Dictionary<string, Big> big = new(StringComparer.Ordinal);
    static int said, lines, gainsSaid;
    static bool gains;                          // the gain line patches are in: the server may send a line whole (B6)
    static string gainSent, gainReal;           // the gain line being shown: its 2,147,483,647 and the real gain (B6)

    internal static void Apply(Harmony h)
    {
        var line = AccessTools.Method(typeof(LegacyModuleHandler), nameof(LegacyModuleHandler.Handle));
        Plugin.Find(line);
        h.Patch(line, prefix: Y(nameof(Line)));
        int n = 0;
        n += Patch(h, AccessTools.Method(typeof(UIShipSystem), nameof(UIShipSystem.RefreshUI)), null, nameof(ShipWindow));
        n += Patch(h, AccessTools.Method(typeof(UIPetSystem), nameof(UIPetSystem.ShieldUpdate)), nameof(PetShield), null);
        n += Patch(h, AccessTools.Method(typeof(UIPetSystem), nameof(UIPetSystem.HitPointsUpdate)), nameof(PetHitPoints), null);
        n += Patch(h, AccessTools.Method(typeof(UINewHangarSystem), nameof(UINewHangarSystem.OnChickInfoBtn)), null, nameof(HangarInfo));
        foreach (string m in new[] { nameof(UISkylabSystem.WriteInfo), nameof(UISkylabSystem.WriteInfoPage), nameof(UISkylabSystem.ShowSecondPage),
                     nameof(UISkylabSystem.WriteRefineryInfo), nameof(UISkylabSystem.WriteItemInfo), nameof(UISkylabSystem.WriteBaseItemInfo),
                     nameof(UISkylabSystem.ShowTimeTransport) })
            n += Patch(h, AccessTools.Method(typeof(UISkylabSystem), m), null, nameof(Skylab));
        n += Patch(h, AccessTools.Method(typeof(UISkylabSystem), nameof(UISkylabSystem.RefreshUI)), null, nameof(SkylabPart));
        var credits = AccessTools.Method(typeof(BoxCollectResponseAssemblyHelper), nameof(BoxCollectResponseAssemblyHelper.AssembleCredits));
        var uridium = AccessTools.Method(typeof(BoxCollectResponseAssemblyHelper), nameof(BoxCollectResponseAssemblyHelper.AssembleUridium));
        var log = AccessTools.Method(typeof(MessageHelper), nameof(MessageHelper.ShowLog));
        if (credits != null && uridium != null && log != null)
        {
            foreach (var m in new[] { credits, uridium })
                h.Patch(m, prefix: Y(nameof(GainBefore)), finalizer: Y(nameof(GainAfter)));
            h.Patch(log, prefix: Y(nameof(GainText)));
            gains = true;
            n += 2;
        }
        Log?.LogInfo($"big numbers: {n} window methods print the real numbers" + (gains ? ", gain lines whole" : ", gain lines cut by the server"));
    }

    static HarmonyMethod Y(string name) => new HarmonyMethod(typeof(BigNumbers), name);

    static int Patch(Harmony h, System.Reflection.MethodBase m, string prefix, string postfix)
    {
        if (m == null)
            return 0;
        h.Patch(m, prefix: prefix != null ? Y(prefix) : null, postfix: postfix != null ? Y(postfix) : null);
        return 1;
    }

    // ------------------------------------------------------------ B1 the server's lines
    static bool Line(LegacyModule __0)
    {
        string text;
        try
        {
            text = __0?.message;
        }
        catch (Exception)
        {
            return true;
        }
        if (text != null && text.StartsWith(BUFFS, StringComparison.Ordinal))
        {
            BuffPanel.Take(text.Substring(BUFFS.Length));          // the buff timers (BuffPanel.cs; server/buff_panel.py)
            return false;
        }
        if (text == null || !text.StartsWith(TAG, StringComparison.Ordinal))
            return true;
        try
        {
            Keep(text.Substring(TAG.Length));
        }
        catch (Exception e)
        {
            Warn(e);
        }
        return false;
    }

    static void Keep(string rest)
    {
        var p = rest.Split('|');
        string key = p[0];
        if (p.Length < 2 || p[1] == "-")
        {
            if (key == "*")
            {
                big.Clear();
                Tell();
            }
            else
                big.Remove(key);
            return;
        }
        var b = new Big { Value = Long(p, 1), HasMax = p.Length > 2 && p[2].Length > 0, Max = Long(p, 2), SentValue = Long(p, 3), SentMax = Long(p, 4) };
        big[key] = b;
        if (lines++ < 8)
            Log?.LogInfo($"big numbers: {key} {b}");
    }

    static long Long(string[] p, int i) => i < p.Length && long.TryParse(p[i], NumberStyles.Integer, CultureInfo.InvariantCulture, out long v) ? v : 0;

    // the server: "gain lines over 32 bits may come whole" (every login and map change)
    static void Tell()
    {
        if (!gains)
            return;
        try
        {
            var parts = new Il2CppSystem.Collections.Generic.List<string>();
            parts.Add("BIG");
            parts.Add("1");
            NetConnectionHelper.SendLegacyModule(parts);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    // ------------------------------------------------------------ B6 gain lines
    static void GainBefore(Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppStringArray __0)
    {
        gainSent = gainReal = null;
        try
        {
            if (__0 == null || __0.Length <= 4)
                return;
            string g = __0[4];
            if (!long.TryParse(g, NumberStyles.Integer, CultureInfo.InvariantCulture, out long v) || (v <= int.MaxValue && v >= -int.MaxValue))
                return;
            __0[4] = (v > 0 ? int.MaxValue : -int.MaxValue).ToString(CultureInfo.InvariantCulture);
            gainSent = int.MaxValue.ToString(CultureInfo.InvariantCulture);    // the client prints the gain's absolute value
            gainReal = Math.Abs(v).ToString(CultureInfo.InvariantCulture);
            if (gainsSaid++ < 4)
                Log?.LogInfo($"big numbers: gain line {__0[3]} {g}");
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void GainAfter() => gainSent = gainReal = null;

    static void GainText(ref string __0)
    {
        if (gainSent == null || __0 == null)
            return;
        try
        {
            if (__0.Contains(gainSent))
            {
                __0 = __0.Replace(gainSent, gainReal);
                gainSent = gainReal = null;
                if (gainsSaid++ < 8)
                    Log?.LogInfo("big numbers: gain text '" + __0 + "'");
            }
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    // what the plugin holds (LiveCheck)
    internal static string Report()
    {
        var parts = new List<string>();
        foreach (var kv in big)
            parts.Add(kv.Key + " " + kv.Value);
        return parts.Count > 0 ? string.Join("; ", parts) : "none";
    }

    // ------------------------------------------------------------ B2 the ship window
    static void ShipWindow(UIShip __0)
    {
        if (big.Count == 0)
            return;
        try
        {
            var v = __0?.View;
            if (v == null)
                return;
            Scaled(v.ShieldTextMeshProUGUI, "hero.shield");
            Scaled(v.NanoHullTextMeshProUGUI, "hero.nano");
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    // a number the client printed from a scaled value: the real one, in the client's own format
    static void Scaled(TMP_Text t, string key)
    {
        if (t == null || !big.TryGetValue(key, out var b))
            return;
        long shown = Digits(t.text);
        if (shown < 0)
            return;
        string s = TextHelper.GetRoundInteger(Real(b, shown));
        if (t.text != s)
        {
            t.text = s;
            Fit(t);
        }
    }

    // a longer number than the cell was made for (live 2026-11-28: the ship window's "5,000,000,000" wrapped onto a second line): one line,
    // the font sized down to fit (at most to 45%), as CostCells does
    static readonly HashSet<int> fitted = new();             // by instance id (a native pointer can be reused by a new object)

    static void Fit(TMP_Text t)
    {
        if (t == null || !fitted.Add(t.GetInstanceID()))
            return;
        float own = t.fontSize;
        t.enableWordWrapping = false;
        t.fontSizeMax = own;
        t.fontSizeMin = Math.Max(6f, own * 0.45f);
        t.enableAutoSizing = true;
    }

    static long Real(Big b, long shown)
    {
        if (shown == b.SentValue)
            return b.Value;
        if (!b.HasMax || b.SentMax <= 0)
            return shown;
        return (long)Math.Round((decimal)shown * b.Max / b.SentMax);
    }

    static long Digits(string text)
    {
        if (string.IsNullOrEmpty(text))
            return -1;
        long n = 0;
        int k = 0;
        foreach (char c in text)
            if (c >= '0' && c <= '9')
            {
                if (++k > 18)
                    return -1;
                n = n * 10 + (c - '0');
            }
        return k > 0 ? n : -1;
    }

    // ------------------------------------------------------------ B3 the P.E.T. window
    static void PetShield(ref long __1, ref long __2) => Pet("pet.shield", ref __1, ref __2);

    static void PetHitPoints(ref long __1, ref long __2) => Pet("pet.hp", ref __1, ref __2);

    static void Pet(string key, ref long value, ref long max)
    {
        if (big.Count == 0 || !big.TryGetValue(key, out var b) || !b.HasMax || max != b.SentMax)
            return;
        value = Real(b, value);
        max = b.Max;
    }

    // ------------------------------------------------------------ B4 the hangar's ship info
    static void HangarInfo(UINewHangar __0, HangarShipDetailCommand __1)
    {
        if (big.Count == 0 || __0 == null || __1 == null)
            return;
        try
        {
            var v = __0.View;
            if (v == null)
                return;
            if (big.TryGetValue("hangar.hp", out var hp) && __1.hp == hp.SentValue && __1.maxHp == hp.SentMax)
            {
                Set(v.PanelHpTextTextMeshProUGUI, hp.SentValue, hp.Value);
                Set(v.PanelMaxHpTextTextMeshProUGUI, hp.SentMax, hp.Max);
            }
            if (big.TryGetValue("hangar.nano", out var nano) && __1.nano == nano.SentValue && __1.maxNano == nano.SentMax)
            {
                Set(v.PanelNanoTextTextMeshProUGUI, nano.SentValue, nano.Value);
                Set(v.PanelMaxNanoTextTextMeshProUGUI, nano.SentMax, nano.Max);
            }
            if (big.TryGetValue("hangar.shield", out var sh) && __1.shield == sh.SentValue)
                Set(v.PanelShieldsTextTextMeshProUGUI, sh.SentValue, sh.Value);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void Set(TMP_Text t, long sent, long real)
    {
        if (t == null || sent == real)
            return;
        string s = Swap(t.text, sent, real);
        if (s != t.text)
        {
            t.text = s;
            Fit(t);
        }
    }

    // the sent number in a text (in the formats the client writes numbers in) -> the real one in the same format; a short number only as
    // the whole text
    static string Swap(string text, long sent, long real)
    {
        if (string.IsNullOrEmpty(text) || sent == real)
            return text;
        var inv = CultureInfo.InvariantCulture;
        string grouped = sent.ToString("#,0", inv), realGrouped = real.ToString("#,0", inv);
        var forms = new[]
        {
            (TextHelper.GetRoundInteger(sent), TextHelper.GetRoundInteger(real)), (grouped, realGrouped),
            (grouped.Replace(",", "."), realGrouped.Replace(",", ".")), (sent.ToString(inv), real.ToString(inv)),
        };
        foreach (var (a, b) in forms)
        {
            if (string.IsNullOrEmpty(a))
                continue;
            if (text == a)
                return b;
            if (a.Length >= 4 && text.Contains(a))
                text = text.Replace(a, b);
        }
        return text;
    }

    // ------------------------------------------------------------ B5 the Skylab window
    static void Skylab(UISkylab __0)
    {
        if (big.Count == 0 || __0 == null)
            return;
        try
        {
            var root = __0.Window;
            Marks(root != null ? root : __0.View?.UITransform);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void SkylabPart(Transform __0)
    {
        if (big.Count == 0)
            return;
        try
        {
            Marks(__0);
        }
        catch (Exception e)
        {
            Warn(e);
        }
    }

    static void Marks(Transform root)
    {
        if (root == null)
            return;
        List<Big> marks = null;
        foreach (var kv in big)
            if (kv.Key.StartsWith("skylab.", StringComparison.Ordinal))
                (marks ??= new List<Big>()).Add(kv.Value);
        if (marks == null)
            return;
        foreach (var t in root.GetComponentsInChildren<TMP_Text>(true))
        {
            if (t == null)
                continue;
            string o = t.text, s = o;
            foreach (var b in marks)
            {
                if (b.HasMax)
                    s = Swap(s, b.SentMax, b.Max);
                s = Swap(s, b.SentValue, b.Value);
            }
            if (s != o)
            {
                t.text = s;
                Fit(t);
            }
        }
    }

    static void Warn(Exception e)
    {
        if (said++ < 6)
            Log?.LogWarning("big numbers: " + e.Message);
    }
}
