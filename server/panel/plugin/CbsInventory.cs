// Clan Battle Station window: the "Module Inventory" grid with many modules. The client draws it with UIHelper.RefreshItemRender, which makes one
// real tile per module (no virtual list): with 1,595 modules the window ran at 240+ FPS while still, but scrolling it or dragging the window fell to
// about 6 FPS (tester report, live test 2026-12-11). This shows one tile per group of identical modules (type, upgrade level, whole or damaged)
// with a bold "xN" count in its upper left corner: 78 tiles instead of 1,595 in the test save. The tile holds a real module of its group, so dragging it onto a
// slot works as before; after the equip the server sends the new list and the count drops by one.
// Settings: BepInEx/config/openorbit.patch.cfg, [CBS] GroupModules (on/off), CountColor. Ctrl+Shift+C in the game cycles the count's colour
// through Palette and saves it (the tiles on screen change at once).
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using BepInEx.Configuration;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

static class CbsInventory
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static ConfigEntry<bool> Group;
    static ConfigEntry<string> CountColor;
    static bool stopped;                                   // after an error, for this session only: the client's own list is used
    static readonly Dictionary<int, int> counts = new();   // the tile's module id -> modules in its group
    const string LabelName = "oo_count";
    static readonly List<TextMeshProUGUI> labels = new();  // the counts made so far (recoloured by Ctrl+Shift+C; destroyed ones are dropped)
    internal static readonly string[] Palette = { "#FFFFFF", "#8CE6FF", "#FFD24A", "#7CFF7C", "#FF9E5E", "#D7A6FF", "#5EC8FF", "#FF6E6E" };

    static Color CurrentColor() => ColorUtility.TryParseHtmlString(CountColor.Value, out var c) ? c : new Color(0.55f, 0.9f, 1f);

    // Ctrl+Shift+C: the next colour of Palette, saved in the config and applied to the counts on screen.
    internal static void NextColor()
    {
        int i = Array.IndexOf(Palette, CountColor.Value.ToUpperInvariant());
        CountColor.Value = Palette[(i + 1) % Palette.Length];
        var col = CurrentColor();
        labels.RemoveAll(l => l == null);
        foreach (var l in labels)
            l.color = col;
        Log.LogInfo("CBS window: count colour " + CountColor.Value);
    }

    public static void Apply(Harmony h, ConfigFile c)
    {
        CountColor = c.Bind("CBS", "CountColor", "#FFFFFF", "Colour of the xN count on the grouped tiles (HTML colour, e.g. #8CE6FF light blue, #FFD24A gold, #FFFFFF white).");
        Group = c.Bind("CBS", "GroupModules", true, "Clan Battle Station window: one tile per group of identical modules, with a count (many modules made scrolling slow).");
        var render = AccessTools.DeclaredMethod(typeof(UIHelper), nameof(UIHelper.RefreshItemRender));
        var item = AccessTools.DeclaredMethod(typeof(BattleStationBattleView), nameof(BattleStationBattleView.ItemRenderInventory));
        var tips = AccessTools.DeclaredMethod(typeof(ModuleVo), nameof(ModuleVo.GetToolTips));
        Plugin.Find(render, item, tips);
        h.Patch(tips, postfix: new HarmonyMethod(typeof(CbsInventory), nameof(Tooltip)));
        h.Patch(render, prefix: new HarmonyMethod(typeof(CbsInventory), nameof(BeforeRender)));
        h.Patch(item, postfix: new HarmonyMethod(typeof(CbsInventory), nameof(Rendered)));
        Log.LogInfo("CBS window: group identical modules " + Group.Value);
    }

    // Before the grid is built: only for the station window's inventory list. ShowAvailData (what the tiles show, already filtered by the window's
    // filter) becomes one module per group, and the tile count follows it.
    static void BeforeRender(Il2CppSystem.Collections.Generic.List<GameObject> uiList, ref int count)
    {
        if (!Group.Value || stopped || uiList == null)
            return;
        try
        {
            var mine = BattleStationBattleView.UIInventoryList;
            if (mine == null || uiList.Pointer != mine.Pointer)
                return;
            var data = BattleStationBattleView.ShowAvailData;
            if (data == null || data.Count < 2)
                return;
            var order = new List<ModuleVo>();
            var size = new Dictionary<string, int>();
            var first = new Dictionary<string, ModuleVo>();
            for (int i = 0; i < data.Count; i++)
            {
                var vo = data[i];
                if (vo == null)
                    continue;
                string key = (int)vo.Type + "|" + vo.UpgradeLevel + "|" + (vo.CurrentHitpoints >= vo.MaxHitpoints ? 1 : 0) + "|" + (vo.Draggable ? 1 : 0);
                if (first.TryGetValue(key, out var have))
                {
                    size[key]++;
                    continue;
                }
                first[key] = vo;
                size[key] = 1;
                order.Add(vo);
            }
            counts.Clear();
            foreach (var kv in first)
                counts[kv.Value.ItemId] = size[kv.Key];
            if (order.Count == data.Count)
                return;
            data.Clear();
            foreach (var vo in order)
                data.Add(vo);
            count = data.Count;
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("CBS window grouping stopped for this session: " + e);
        }
    }

    // Each tile: the group's count in its upper right corner (hidden for a single module).
    static void Rendered(Transform render, int index)
    {
        if (!Group.Value || stopped || render == null)
            return;
        try
        {
            var data = BattleStationBattleView.ShowAvailData;
            int n = 1;
            if (data != null && index >= 0 && index < data.Count && data[index] != null)
                counts.TryGetValue(data[index].ItemId, out n);
            var label = Label(render);
            if (label == null)
                return;
            label.gameObject.SetActive(n > 1);
            label.text = n > 1 ? "x" + n : "";
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("CBS window grouping stopped for this session: " + e);
        }
    }

    // The tooltip of a grouped inventory tile: how many modules the group has (fitted modules are not in counts: their tooltip stays as it is).
    static void Tooltip(ModuleVo __instance, ref string __result)
    {
        if (!Group.Value || stopped || __instance == null || string.IsNullOrEmpty(__result))
            return;
        try
        {
            if (counts.TryGetValue(__instance.ItemId, out int n) && n > 0)
                __result += "\nIn inventory: " + n;
        }
        catch (Exception e)
        {
            Log.LogWarning("CBS window: tooltip count: " + e.Message);
        }
    }

    static TextMeshProUGUI Label(Transform render)
    {
        var old = render.Find(LabelName);
        if (old != null)
            return old.GetComponent<TextMeshProUGUI>();
        // styled like the tile's own upgrade level text (II, III ...): its font and material (outline), 2 points bigger, the configured colour
        TextMeshProUGUI like = null;
        foreach (var x in render.GetComponentsInChildren<TextMeshProUGUI>(true))
            if (x.gameObject.name != LabelName) { like = x; break; }
        var go = new GameObject(LabelName);
        var rt = go.AddComponent<RectTransform>();
        rt.SetParent(render, false);
        rt.anchorMin = Vector2.zero;
        rt.anchorMax = Vector2.one;
        rt.offsetMin = new Vector2(2f, 2f);
        rt.offsetMax = new Vector2(-3f, -2f);
        var tmp = go.AddComponent<TextMeshProUGUI>();
        if (like != null)
        {
            tmp.font = like.font;
            tmp.fontSharedMaterial = like.fontSharedMaterial;
            tmp.fontSize = like.fontSize + 2f;
        }
        else
            tmp.fontSize = 12f;
        tmp.fontStyle = FontStyles.Bold;
        tmp.alignment = TextAlignmentOptions.TopLeft;      // the level (II, III ...) is in the upper right corner
        tmp.color = CurrentColor();
        labels.Add(tmp);
        tmp.raycastTarget = false;          // the tile underneath keeps the clicks and drags
        rt.SetAsLastSibling();
        return tmp;
    }
}

// Ctrl+Shift+C (while the game window has the focus): the next colour for the CBS window's counts.
public class CbsWatcher : MonoBehaviour
{
    public CbsWatcher(IntPtr p) : base(p) { }

    [DllImport("user32.dll")]
    static extern short GetAsyncKeyState(int key);

    const int CTRL = 0x11, SHIFT = 0x10, C = 0x43;
    bool was;

    static bool Down(int key) => (GetAsyncKeyState(key) & 0x8000) != 0;

    void Update()
    {
        bool now = Application.isFocused && Down(CTRL) && Down(SHIFT) && Down(C);
        if (now && !was)
        {
            try { CbsInventory.NextColor(); }
            catch (Exception e) { CbsInventory.Log?.LogError("CBS count colour: " + e); }
        }
        was = now;
    }
}
