// The World Editor's quest texts (2026-10-29): the client looks up a quest's title and description by quest id in its own texts
// (DarkOrbit.QuestLocale.GetTitleEx / GetTitle / GetDescriptionEx / GetDescription; Quest.get_Description first
// tries GetLabelEx("quest_description", quest, ...) and if non-empty does not fall to GetDescription); quests added to the world had no text (the title
// line was empty, live 2026-10-28). On PLAY the panel writes the world's quest texts to <client>/BepInEx/openorbit/gorev_metinleri.json:
// {"<quest>": {"title": "...", "description": "..."}} (panel/dunyalar.gorev_metinleri). It is re-read when the file changes (checked at most once
// a second); a quest not in the file and an empty field use the client's own text.
// Since 2026-12-06 a quest written in Russian (Dark Dominion's quests, Dark Age's clean-up quests) also has "i18n": {"<lang>": {"title",
// "description"}} for the panel's other languages (panel/quest_i18n.py): a client in another language gets its own, English when the table
// lacks the client's language; the Russian client gets the texts as written.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class QuestTexts
{
    static readonly Dictionary<int, string> titles = new(), descriptions = new();
    static readonly Dictionary<string, Dictionary<int, string>> titlesBy = new(), descriptionsBy = new();      // language -> quest -> text
    static string route;
    static DateTime lastRead = DateTime.MinValue;
    static long lastCheck;

    internal static void Apply(Harmony h)
    {
        route = Path.Combine(Paths.BepInExRootPath, "openorbit", "quest_texts.json");
        Type t = typeof(QuestLocale);
        MethodBase titleEx = AccessTools.Method(t, "GetTitleEx"), title = AccessTools.Method(t, "GetTitle"),
            descriptionEx = AccessTools.Method(t, "GetDescriptionEx"), description = AccessTools.Method(t, "GetDescription"),
            tag = AccessTools.Method(t, "GetLabelEx");
        Plugin.Find(titleEx, title, descriptionEx, description, tag);
        h.Patch(titleEx, prefix: Y(nameof(Title)));
        h.Patch(title, prefix: Y(nameof(Title)));
        h.Patch(descriptionEx, prefix: Y(nameof(Description)));
        h.Patch(description, prefix: Y(nameof(Description)));
        h.Patch(tag, prefix: Y(nameof(Label)));
    }

    static HarmonyMethod Y(string name) => new HarmonyMethod(typeof(QuestTexts), name);

    static bool Title(int __0, ref string __result) => Give(titles, titlesBy, __0, ref __result);

    static bool Description(int __0, ref string __result) => Give(descriptions, descriptionsBy, __0, ref __result);

    // GetLabelEx(label, quest, text key, ...): only the description label
    static bool Label(string __0, int __1, ref string __result) => __0 != "quest_description" || Give(descriptions, descriptionsBy, __1, ref __result);

    static bool Give(Dictionary<int, string> mapping, Dictionary<string, Dictionary<int, string>> by, int quest, ref string result)
    {
        Read();
        string c = Lang.Code();
        if (c != "ru" && (by.TryGetValue(c, out var m) || by.TryGetValue("en", out m)) && m.TryGetValue(quest, out var t))
        {
            result = t;                              // the client's language (English for one the table lacks)
            return false;
        }
        if (!mapping.TryGetValue(quest, out var text))
            return true;
        result = text;
        return false;
    }

    // what a quest's title and description are now in the client's language (LiveCheck part "quest", 2026-12-06); null = the client's own text
    internal static string Peek(int quest)
    {
        string t = null, d = null;
        Give(titles, titlesBy, quest, ref t);
        Give(descriptions, descriptionsBy, quest, ref d);
        return $"{quest} [{Lang.Code()}] title '{t}' | description '{d?.Replace("\n", " / ")}'";
    }

    static void Read()
    {
        long now = Environment.TickCount64;
        if (now - lastCheck < 1000)
            return;
        lastCheck = now;
        try
        {
            var timestamp = File.Exists(route) ? File.GetLastWriteTimeUtc(route) : DateTime.MinValue;
            if (timestamp == lastRead)
                return;
            lastRead = timestamp;
            titles.Clear();
            descriptions.Clear();
            titlesBy.Clear();
            descriptionsBy.Clear();
            if (timestamp == DateTime.MinValue)
                return;
            using var doc = JsonDocument.Parse(File.ReadAllText(route));
            foreach (var g in doc.RootElement.EnumerateObject())
            {
                if (!int.TryParse(g.Name, out int uid))
                    continue;
                if (g.Value.TryGetProperty("title", out var b) && b.ValueKind == JsonValueKind.String && b.GetString().Length > 0)
                    titles[uid] = b.GetString();
                if (g.Value.TryGetProperty("description", out var a) && a.ValueKind == JsonValueKind.String && a.GetString().Length > 0)
                    descriptions[uid] = a.GetString();
                if (g.Value.TryGetProperty("i18n", out var i) && i.ValueKind == JsonValueKind.Object)
                    foreach (var l in i.EnumerateObject())
                    {
                        if (l.Value.ValueKind != JsonValueKind.Object)
                            continue;
                        if (l.Value.TryGetProperty("title", out var lt) && lt.ValueKind == JsonValueKind.String && lt.GetString().Length > 0)
                            (titlesBy.TryGetValue(l.Name, out var tm) ? tm : titlesBy[l.Name] = new())[uid] = lt.GetString();
                        if (l.Value.TryGetProperty("description", out var ld) && ld.ValueKind == JsonValueKind.String && ld.GetString().Length > 0)
                            (descriptionsBy.TryGetValue(l.Name, out var dm) ? dm : descriptionsBy[l.Name] = new())[uid] = ld.GetString();
                    }
            }
        }
        catch (Exception e)
        {
            ImageDump.Log?.LogWarning("görev metinleri okunamadı: " + e.Message);
        }
    }
}
