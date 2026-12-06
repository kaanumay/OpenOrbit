// The Upgrade tab's hit points line (user request 2026-12-05, UGS-HP01: "+1,0% щита и 0.1 к прочки" per level). The client draws one line
// per upgrade bonus of the item (UpgradeBuff.GetBuffsByItemLevel(item, target level) -> UpgradeBuffListItem.SetItemData: an icon from the
// Assembly atlas named after the bonus type, the current "x% |" and the gain "+y%", a tooltip crafting_<type>_buff_tooltip), and its data
// gives a shield generator only the shield bonus. The panel writes per generator the world's HP share per upgrade level and the item's shield
// percent per level (worlds.write_upgrade_levels: "hp_buffs" in upgrade_levels.json, read when the file changes). A postfix adds a HITPOINTS
// line that follows the client's own shield line (its percent / the shield percent per level x the HP percent per level), so both show the
// same levels. Its icon is the client's own "hitpoints" picture of the Items atlas when the Assembly atlas has none; the tooltip text comes
// from AmmoNames ("key:crafting_hitpoints_buff_tooltip" in item_texts.json, the panel's language). The server's shop.stats gives the HP.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class UpgradeHpBuff
{
    internal static BepInEx.Logging.ManualLogSource Log;
    internal const string TYPE = "HITPOINTS";
    const string SHIELD = "GENERATOR_SHIELD_UPGRADE";
    static readonly Dictionary<string, (float hp, float shield)> buffs = new(StringComparer.Ordinal);
    static string route;
    static DateTime read = DateTime.MinValue;
    static long lastCheck;
    static int shown, warned;
    internal static string last = "";             // LiveCheck: the last line added

    internal static void Apply(Harmony h)
    {
        route = Path.Combine(Paths.BepInExRootPath, "openorbit", "upgrade_levels.json");
        var get = AccessTools.Method(typeof(UpgradeBuff), nameof(UpgradeBuff.GetBuffsByItemLevel));
        var item = AccessTools.Method(typeof(UpgradeBuffListItem), nameof(UpgradeBuffListItem.SetItemData));
        Plugin.Find(get, item);
        h.Patch(get, postfix: new HarmonyMethod(typeof(UpgradeHpBuff), nameof(Buffs)));
        h.Patch(item, postfix: new HarmonyMethod(typeof(UpgradeHpBuff), nameof(Icon)));
    }

    static void Read()
    {
        long now = Environment.TickCount64;
        if (now - lastCheck < 1000)
            return;
        lastCheck = now;
        try
        {
            var ts = File.Exists(route) ? File.GetLastWriteTimeUtc(route) : DateTime.MinValue;
            if (ts == read)
                return;
            read = ts;
            buffs.Clear();
            if (ts == DateTime.MinValue)
                return;
            using var doc = JsonDocument.Parse(File.ReadAllText(route));
            if (doc.RootElement.TryGetProperty("hp_buffs", out var all) && all.ValueKind == JsonValueKind.Object)
                foreach (var g in all.EnumerateObject())
                    if (g.Value.TryGetProperty("hp", out var hp) && g.Value.TryGetProperty("shield", out var sh) && hp.TryGetDouble(out double h)
                        && sh.TryGetDouble(out double s) && h > 0 && s > 0)
                        buffs[g.Name] = ((float)h, (float)s);
            Log?.LogInfo($"upgrade hit points lines: {buffs.Count} items ({string.Join(", ", buffs.Keys)})");
        }
        catch (Exception e)
        {
            Log?.LogWarning("upgrade hit points lines could not be read: " + e.Message);
        }
    }

    // the item's bonus lines: a hit points line after the shield line, at the same levels
    static void Buffs(ItemVo __0, ref Il2CppSystem.Collections.Generic.List<UpgradeBuff> __result)
    {
        try
        {
            if (__result == null || __0 == null)
                return;
            Read();
            string loot = __0.LootID;
            if (string.IsNullOrEmpty(loot) || !buffs.TryGetValue(loot, out var b))
                return;
            UpgradeBuff shield = null;
            foreach (var u in __result)
            {
                string kind = u?.CurrentBuff?.BuffType;
                if (kind == TYPE)
                    return;                              // already there
                if (kind == SHIELD && shield == null)
                    shield = u;
            }
            if (shield == null)
                return;
            float k = b.hp / b.shield;
            float cur = (float)Math.Round(shield.CurrentBuff.BonusPercent * k, 4);
            float next = (float)Math.Round((shield.TargetBuff != null ? shield.TargetBuff.BonusPercent : shield.CurrentBuff.BonusPercent) * k, 4);
            var line = new UpgradeBuff();
            line.CurrentBuff = new ItemBuff(TYPE, cur);
            line.TargetBuff = new ItemBuff(TYPE, next);
            __result.Add(line);
            last = $"{loot}: shield {shield.CurrentBuff.BonusPercent}% -> {(shield.TargetBuff != null ? shield.TargetBuff.BonusPercent : -1f)}%, hit points {cur}% -> {next}%";
            if (shown++ < 4)
                Log?.LogInfo("upgrade hit points line: " + last);
        }
        catch (Exception e)
        {
            if (warned++ < 3)
                Log?.LogWarning("upgrade hit points line: " + e.Message);
        }
    }

    // the line's icon: the client's own hit points picture when the Assembly atlas has none for HITPOINTS
    static void Icon(UpgradeBuffListItem __instance, UpgradeBuff __0)
    {
        try
        {
            if (__0?.CurrentBuff?.BuffType != TYPE || __instance == null)
                return;
            var image = __instance.image;
            if (image == null || image.sprite != null)
                return;
            var s = IconHelper.LoadIconSprite("Items", "hitpoints");
            if (s != null)
            {
                image.sprite = s;
                image.enabled = true;
            }
        }
        catch (Exception e)
        {
            if (warned++ < 3)
                Log?.LogWarning("upgrade hit points icon: " + e.Message);
        }
    }
}
