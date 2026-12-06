// Russian letters missing from some of the client's fonts (user report 2026-11-27, Trinity Trials window: the difficulty list showed
// "□егко" and "□ксперт"; earlier the top bar showed "□ровень", "□епром"). Several TMP font assets of the client lack a few Russian capitals
// (Л, Э, У, С ...), and a text in such a font draws a square for them. Every client font that does not cover the alphabet gets the client's
// own complete font (UiText.Pick: the most used font with every Russian letter) as a fallback, so TMP takes the missing letters from it;
// fonts loaded later (a window's bundle) are checked every two seconds, and the texts on screen in a font that just got its fallback are
// redrawn once.
// Letters no client font has (user report 2026-11-27: the nickname "ᵀᴹCRYSISᵀᴹ" showed "▫▫CRYSIS▫▫" over the ship): superscript and
// small-capital letters. Windows' Arial (also Segoe UI, Calibri) has them, but in this client a Windows font cannot be made a TMP font
// (CreateFontAsset returns null), so the name over a ship (UnitDataComponentSystem.UpdateName) and chat lines were written with the font's
// own letters: superscripts as <sup>, small capitals as <smallcaps>.
// Since 2026-11-28 (the group window's bot names, "ッᴅᴀʀᴋɪᴇッ" showed "ッ□□□□□□□ッ": only the ship name and chat were rewritten) such
// letters come from a font made here out of the complete font's own glyphs (same atlas and material), the look-alike font: a superscript is
// its plain letter at the font's superscript size, raised by its superscript offset (what TMP does for <sup>), a small capital is the
// capital at 0.8 (what <smallcaps> does), and a few decorations of bot names (bot/name_style.py) a client font may lack are a similar
// letter (Ƭ T, Λ Л, ㅤ a wide space ...). It is the last fallback of every client font and of TMP's settings, so a font that has the letter
// itself still draws it, and every text of the game gets them: group, clan, log, chat, names. The rewriting stays for when it cannot be made.
using System;
using System.Collections.Generic;
using System.Text;
using HarmonyLib;
using Il2CppInterop.Runtime;
using TMPro;
using UnityEngine;
using UnityEngine.TextCore;

namespace OpenOrbit;

public class FontFallback : MonoBehaviour
{
    public FontFallback(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string RU = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя";
    static readonly HashSet<int> done = new(), osDone = new();
    static TMP_FontAsset os, look;
    static bool osTried, lookTried;
    static readonly HashSet<char> lookChars = new();
    float next = 8f;                    // after the login screen: the client's fonts are loaded by then

    internal static void Apply(Harmony h)
    {
        var m = AccessTools.Method(typeof(DarkOrbit.UnitDataComponentSystem), nameof(DarkOrbit.UnitDataComponentSystem.UpdateName));
        if (m != null)
            h.Patch(m, postfix: new HarmonyMethod(typeof(FontFallback), nameof(NameAfter)));
        var chat = AccessTools.Method(typeof(DarkOrbit.UIChatSystem), nameof(DarkOrbit.UIChatSystem.BuildMessageText));
        if (chat != null)
            h.Patch(chat, postfix: new HarmonyMethod(typeof(FontFallback), nameof(ChatAfter)));
    }

    // a chat line: when neither a Windows font nor the look-alike font could be used, such letters are written with the font's own letters
    static void ChatAfter(ref string __result)
    {
        try
        {
            if (os == null && osTried && look == null && lookTried && Special(__result))
                __result = Plain(__result);
        }
        catch (Exception)
        {
        }
    }

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 2f;
        try
        {
            Check();
            Extra();
        }
        catch (Exception e)
        {
            Log?.LogWarning("font fallback: " + e.Message);
            next = Time.unscaledTime + 30f;
        }
    }

    static void Check()
    {
        var full = UiText.Pick(null, Log);
        if (full == null)
            return;                                         // no complete font loaded yet: again later
        var fixedNow = new HashSet<int>();
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_FontAsset>()))
        {
            var f = o.TryCast<TMP_FontAsset>();
            if (f == null)
                continue;
            int id = f.GetInstanceID();
            if (done.Contains(id) || f.GetInstanceID() == full.GetInstanceID() || Ours(id))
                continue;
            done.Add(id);
            if (UiText.Covers(f, RU))
                continue;
            if (AddFallback(f, full))
                fixedNow.Add(id);
            Log?.LogInfo($"font fallback: '{f.name}' lacks Russian letters -> falls back to '{full.name}'");
        }
        if (fixedNow.Count == 0)
            return;
        // texts already drawn in those fonts: drawn again with the fallback
        int n = 0;
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_Text>()))
        {
            var t = o.TryCast<TMP_Text>();
            if (t == null || t.font == null || !fixedNow.Contains(t.font.GetInstanceID()))
                continue;
            if (Redraw(t, false))
                n++;
        }
        if (n > 0)
            Log?.LogInfo($"font fallback: {n} texts redrawn");
    }

    static bool Ours(int id) => (os != null && id == os.GetInstanceID()) || (look != null && id == look.GetInstanceID());

    static bool AddFallback(TMP_FontAsset f, TMP_FontAsset fallback)
    {
        var table = f.fallbackFontAssetTable;
        if (table == null)
        {
            table = new Il2CppSystem.Collections.Generic.List<TMP_FontAsset>();
            f.fallbackFontAssetTable = table;
        }
        for (int i = 0; i < table.Count; i++)
            if (table[i] != null && table[i].GetInstanceID() == fallback.GetInstanceID())
                return false;
        table.Add(fallback);
        return true;
    }

    // a text drawn again with its letters looked up again (TMP keeps the letters it found until the text is parsed anew: a plain
    // SetAllDirty only redraws them): its own text set again; only texts with a non-ASCII letter (the others cannot have changed)
    static bool Redraw(TMP_Text t, bool needSpecial)
    {
        string s = t.text;
        if (string.IsNullOrEmpty(s))
            return false;
        bool wide = false;
        foreach (char c in s)
            if (c > 127)
            {
                wide = true;
                break;
            }
        if (!wide || (needSpecial && !Special(s) && !HasLook(s)))
            return false;
        t.SetText(s, true);
        return true;
    }

    // ---- letters no client font has: Windows' Arial as the last fallback of every font (fails in this client: see the top)
    static TMP_FontAsset OsFont()
    {
        if (os != null || osTried)
            return os;
        osTried = true;
        foreach (var name in new[] { "Arial", "Segoe UI", "Calibri" })
        {
            try
            {
                var font = Font.CreateDynamicFontFromOSFont(name, 36);
                var fa = font != null ? TMP_FontAsset.CreateFontAsset(font) : null;
                if (fa == null)
                {
                    Log?.LogInfo($"font fallback: Windows font '{name}' could not be made a TMP font");
                    continue;
                }
                fa.name = "openorbit_os_" + name;
                fa.hideFlags = HideFlags.DontUnloadUnusedAsset;
                var full = UiText.Pick(null, Log);
                var sh = fa.material != null ? fa.material.shader : null;
                if ((sh == null || !sh.isSupported) && full != null && full.material != null)
                {
                    var m = new Material(full.material);         // the client's own SDF shader with this font's atlas
                    m.mainTexture = fa.atlasTexture;
                    m.hideFlags = HideFlags.DontUnloadUnusedAsset;
                    fa.material = m;
                }
                if (!fa.HasCharacter('ᵀ', false, true))
                {
                    Log?.LogInfo($"font fallback: Windows font '{name}' has no superscript letters");
                    continue;
                }
                os = fa;
                Log?.LogInfo($"font fallback: Windows font '{name}' is the last fallback for letters no client font has " +
                             $"(shader {(fa.material != null && fa.material.shader != null ? fa.material.shader.name : "none")})");
                return os;
            }
            catch (Exception e)
            {
                Log?.LogWarning($"font fallback: Windows font '{name}': {e.Message}");
            }
        }
        Log?.LogInfo("font fallback: no Windows font could be used; the look-alike font draws such letters");
        return null;
    }

    // ---- the look-alike font: such letters drawn with the complete font's own glyphs
    const int SUP = 0, SMALL = 1, SAME = 2, WIDE = 3;
    // decorations of bot names a client font may lack (bot/name_style.py: look-alikes, separators), drawn with a similar letter
    const string LOOK_FROM = "ƬĸℓєѕΛΔΣΞΙΘβαεηιρσυωĐĢĦĶŁłŞŠŦŹÐÇØø«»×¢¥•٠★☆†";
    const string LOOK_TO = "TкlеsЛДЕЕIОßaеnipouwDGHKLlSSTZDCOo<>xcY··**+";
    const string WIDE_FROM = "　ㅤ";                  // ideographic space, Hangul filler (names use it between words): a space twice as wide
    const string WIDE_TO = "  ";

    static TMP_FontAsset LookAlikes()
    {
        if (look != null || lookTried)
            return look;
        var full = UiText.Pick(null, Log);
        if (full == null)
            return null;                                    // the client's fonts are not loaded yet: again later
        lookTried = true;
        try
        {
            // superscripts at 0.62 of the letter, a capital's top just over the capitals' top (like ™). Not the font's own superscript values
            // (what <sup> uses): live 2026-11-28 they made "ヅᴿᵃᵀᶜᴴᵉᴸヅ" tiny letters a whole line high, unreadable
            const float supSize = 0.62f;
            float capH = CapHeight(full);
            float raise = capH * (1.05f / supSize - 1f);    // in the glyph's own units (it is drawn at supSize)
            var glyphs = new Il2CppSystem.Collections.Generic.List<Glyph>();
            var chars = new Il2CppSystem.Collections.Generic.List<TMP_Character>();
            var inTable = new HashSet<uint>();
            var skipped = new StringBuilder();
            uint fresh = 0x7F000000;                        // glyph indices of the raised copies (the font's own are small)
            int nSup = 0, nSmall = 0, nSame = 0;
            void Add(char c, char b, int kind)
            {
                if (lookChars.Contains(c))
                    return;
                var bc = BaseChar(full, b);
                var g = bc?.glyph;
                if (g == null)
                {
                    skipped.Append(c);
                    return;
                }
                var use = g;
                float scale = kind == SMALL ? 0.8f : kind == WIDE ? 2f : 1f;
                if (kind == SUP)
                {
                    var m = g.metrics;
                    use = new Glyph(fresh++, new GlyphMetrics(m.width, m.height, m.horizontalBearingX, m.horizontalBearingY + raise, m.horizontalAdvance),
                                    g.glyphRect, g.scale * supSize, g.atlasIndex);
                }
                if (inTable.Add(use.index))
                    glyphs.Add(use);
                var ch = new TMP_Character((uint)c, use);
                ch.scale = scale;
                chars.Add(ch);
                lookChars.Add(c);
                if (kind == SUP)
                    nSup++;
                else if (kind == SMALL)
                    nSmall++;
                else
                    nSame++;
            }
            for (int i = 0; i < SUP_FROM.Length; i++)
                Add(SUP_FROM[i], SUP_TO[i], SUP);
            for (int i = 0; i < SMALL_FROM.Length; i++)
                Add(SMALL_FROM[i], char.ToUpperInvariant(SMALL_TO[i]), SMALL);
            for (int i = 0; i < LOOK_FROM.Length; i++)
                Add(LOOK_FROM[i], LOOK_TO[i], SAME);
            for (int i = 0; i < WIDE_FROM.Length; i++)
                Add(WIDE_FROM[i], WIDE_TO[i], WIDE);
            if (chars.Count == 0)
            {
                Log?.LogWarning($"font fallback: no look-alike letters from '{full.name}'");
                return null;
            }
            var f = UnityEngine.Object.Instantiate(full);   // face, atlas and material of the complete font; its tables replaced below
            f.name = "openorbit_lookalikes";
            f.hideFlags = HideFlags.DontUnloadUnusedAsset;
            f.atlasPopulationMode = AtlasPopulationMode.Static;          // never draws glyphs of its own into the shared atlas
            f.fallbackFontAssetTable = new Il2CppSystem.Collections.Generic.List<TMP_FontAsset>();
            f.glyphTable = glyphs;
            f.characterTable = chars;
            f.ReadFontAssetDefinition();
            look = f;
            bool general = false;
            try
            {
                var list = TMP_Settings.fallbackFontAssets;     // TMP's own last fallbacks: fonts loaded later have it at once
                if (list != null)
                {
                    if (!list.Contains(f))
                        list.Add(f);
                    general = true;
                }
            }
            catch (Exception) { }
            Log?.LogInfo($"font fallback: look-alike font from '{full.name}': {nSup} superscripts (size {supSize:0.##}, capitals {capH:0.#}, raised {raise:0.#}), " +
                         $"{nSmall} small capitals, {nSame} look-alikes; {(general ? "in TMP's general fallbacks" : "no TMP settings")}" +
                         (skipped.Length > 0 ? $"; no base letter for '{skipped}'" : ""));
            return look;
        }
        catch (Exception e)
        {
            Log?.LogWarning("font fallback: look-alike font not made: " + e.Message);
            return null;
        }
    }

    // the capitals' height in the font's units: its H, else the face's cap line, else most of its ascent
    static float CapHeight(TMP_FontAsset f)
    {
        var h = BaseChar(f, 'H')?.glyph;
        if (h != null && h.metrics.horizontalBearingY > 0f)
            return h.metrics.horizontalBearingY;
        var face = f.faceInfo;
        return face.capLine > 0f ? face.capLine : Math.Max(1f, face.ascentLine * 0.7f);
    }

    // the base letter in the complete font itself (a dynamic font draws it into its atlas first)
    static TMP_Character BaseChar(TMP_FontAsset f, char b)
    {
        try
        {
            f.HasCharacter(b, false, true);
            var table = f.characterLookupTable;
            return table != null && table.TryGetValue(b, out TMP_Character c) ? c : null;
        }
        catch (Exception)
        {
            return null;
        }
    }

    static bool HasLook(string s)
    {
        if (string.IsNullOrEmpty(s) || lookChars.Count == 0)
            return false;
        foreach (char c in s)
            if (lookChars.Contains(c))
                return true;
        return false;
    }

    static void Extra()
    {
        if (UiText.Pick(null, Log) == null)
            return;                                         // the client's fonts are not loaded yet
        var extras = new List<TMP_FontAsset>();
        if (OsFont() is TMP_FontAsset w)
            extras.Add(w);
        if (LookAlikes() is TMP_FontAsset l)
            extras.Add(l);
        if (extras.Count == 0)
            return;
        int added = 0;
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_FontAsset>()))
        {
            var f = o.TryCast<TMP_FontAsset>();
            if (f == null || Ours(f.GetInstanceID()) || !osDone.Add(f.GetInstanceID()))
                continue;
            foreach (var x in extras)
                if (AddFallback(f, x))
                    added++;
        }
        if (added == 0)
            return;
        int n = 0;
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_Text>()))
        {
            var t = o.TryCast<TMP_Text>();
            if (t != null && Redraw(t, true))
                n++;
        }
        Log?.LogInfo($"font fallback: {added} fallbacks added ('{string.Join("', '", extras.ConvertAll(x => x.name))}' last); " +
                     $"{n} texts with such letters redrawn");
    }

    // ---- the name over a ship, when even the look-alike font is missing
    static void NameAfter(DarkOrbit.UnitDataComponent __0)
    {
        try
        {
            var l = __0?.NameLable;
            if (l == null || l.font == null)
                return;
            string s = l.text;
            if (!Special(s))
                return;
            bool missing = false;
            foreach (char c in s)
                if (Map(c) != null && !l.font.HasCharacter(c, true, true))
                {
                    missing = true;
                    break;
                }
            if (!missing)
                return;
            l.richText = true;
            l.text = Plain(s);
        }
        catch (Exception)
        {
        }
    }

    static bool Special(string s)
    {
        if (string.IsNullOrEmpty(s))
            return false;
        foreach (char c in s)
            if (Map(c) != null)
                return true;
        return false;
    }

    // superscript letters and digits -> (letter, true); small capitals -> (letter, false)
    static (char ch, bool sup)? Map(char c)
    {
        int i = SUP_FROM.IndexOf(c);
        if (i >= 0)
            return (SUP_TO[i], true);
        i = SMALL_FROM.IndexOf(c);
        if (i >= 0)
            return (SMALL_TO[i], false);
        return null;
    }

    const string SUP_FROM = "ᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ⁰¹²³⁴⁵⁶⁷⁸⁹";
    const string SUP_TO = "ABDEGHIJKLMNOPRTUVWabcdefghijklmnoprstuvwxyz0123456789";
    const string SMALL_FROM = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ";
    const string SMALL_TO = "abcdefghijklmnoprstuvwyz";

    static string Plain(string s)
    {
        var b = new StringBuilder();
        string open = null;
        foreach (char c in s)
        {
            var m = Map(c);
            string tag = m == null ? null : m.Value.sup ? "sup" : "smallcaps";
            if (tag != open)
            {
                if (open != null)
                    b.Append("</").Append(open).Append('>');
                if (tag != null)
                    b.Append('<').Append(tag).Append('>');
                open = tag;
            }
            b.Append(m == null ? c : m.Value.ch);
        }
        if (open != null)
            b.Append("</").Append(open).Append('>');
        return b.ToString();
    }

    // ---- LiveCheck
    // does a text in this font draw the letter: its own table, its fallbacks (as TMP looks them up, nulls skipped), TMP's general ones
    internal static bool Draws(TMP_FontAsset f, char c)
    {
        var seen = new HashSet<int>();
        if (Draws(f, c, seen))
            return true;
        try
        {
            var g = TMP_Settings.fallbackFontAssets;
            if (g != null)
                for (int i = 0; i < g.Count; i++)
                    if (Draws(g[i], c, seen))
                        return true;
        }
        catch (Exception) { }
        return false;
    }

    static bool Draws(TMP_FontAsset f, char c, HashSet<int> seen)
    {
        if (f == null || !seen.Add(f.GetInstanceID()))
            return false;
        try
        {
            if (f.HasCharacter(c, false, true))
                return true;
        }
        catch (Exception) { }
        var t = f.fallbackFontAssetTable;
        if (t != null)
            for (int i = 0; i < t.Count; i++)
                if (Draws(t[i], c, seen))
                    return true;
        return false;
    }

    // which of these letters a client font has itself, which only the look-alike font draws, which none
    internal static string Report(string letters)
    {
        var sb = new StringBuilder();
        sb.Append(look != null ? $"look-alike font '{look.name}' with {lookChars.Count} letters" : lookTried ? "no look-alike font (failed)" : "look-alike font not made yet");
        bool general = false;
        try
        {
            var l = TMP_Settings.fallbackFontAssets;
            general = look != null && l != null && l.Contains(look);
        }
        catch (Exception) { }
        sb.Append(general ? ", in TMP's general fallbacks" : ", not in TMP's general fallbacks");
        var fonts = new List<TMP_FontAsset>();
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppType.Of<TMP_FontAsset>()))
        {
            var f = o.TryCast<TMP_FontAsset>();
            if (f != null && !Ours(f.GetInstanceID()))
                fonts.Add(f);
        }
        // the fonts' own character tables (their lookup tables also cache letters found in a fallback, live 2026-11-28: "a client font has
        // 117 of 117" once the look-alike font was a fallback); dynamic fonts may still add letters from their font files
        var own = new HashSet<uint>();
        int dynamic = 0;
        foreach (var f in fonts)
            try
            {
                if (f.atlasPopulationMode != AtlasPopulationMode.Static)
                    dynamic++;
                var t = f.characterTable;
                if (t != null)
                    for (int i = 0; i < t.Count; i++)
                        if (t[i] != null)
                            own.Add(t[i].unicode);
            }
            catch (Exception) { }
        var client = new StringBuilder();
        var only = new StringBuilder();
        var none = new StringBuilder();
        var seen = new HashSet<char>();
        foreach (char c in letters ?? "")
        {
            if (!seen.Add(c))
                continue;
            (own.Contains(c) ? client : lookChars.Contains(c) ? only : none).Append(c);
        }
        sb.Append($"; {fonts.Count} client fonts ({dynamic} dynamic); of {seen.Count} letters the client fonts' own tables have {client.Length}, " +
                  $"only the look-alike font '{only}', neither '{none}'");
        return sb.ToString();
    }
}
