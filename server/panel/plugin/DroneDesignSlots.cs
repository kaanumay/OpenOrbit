// More drone design cells in the in-game hangar (user request 2026-11-14: the World Editor gives a drone up to 4 design slots, the
// client's drone row draws one design cell). The row (live dump 2026-11-14): drone_N { item { icon, default, default }, lvText ...,
// designText "Design" { visual "C" (0,-23), design "S" (42,-23) }, shieldText }. The client fills its own "design" cell with the drone's
// first design (SingleDroneEquipmentMsg.design[0]); the server puts a dropped design in the first free design slot (shop.py), so fitting
// more works by dropping them on the S cell one after another. The plugin adds the missing cells as copies of the S cell (without the
// client's drag handlers): they show designs 2..n of the drone in the config chosen in the window (UINewHangar.ConfigID; the drone order
// is SingleDroneEquipmentMsg.position = row N-1) and a click on one sends that design back to the inventory (UINewHangarSystem.
// SendMoveItemRequest, like the client's own unequip). The number of cells: the drone's design slots in item_slots.json (ItemSlots).
// The window and the last equipment message are caught from UINewHangarSystem.ShowShipManageWindow / OnCallBackHangar.
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using net.bigpoint.darkorbit.com.module.porting.hangar;
using TMPro;
using UnityEngine;

namespace OpenOrbit;

public class DroneDesignSlots : MonoBehaviour
{
    public DroneDesignSlots(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    static UINewHangar hangar;
    static HangarShipEquipmentCommand info;
    const string CLONE = "openorbit_design_";
    float next;

    internal static void Apply(Harmony h)
    {
        foreach (var name in new[] { nameof(UINewHangarSystem.ShowShipManageWindow), nameof(UINewHangarSystem.OnCallBackHangar) })
        {
            var m = AccessTools.Method(typeof(UINewHangarSystem), name, new[] { typeof(UINewHangar), typeof(HangarShipEquipmentCommand) });
            if (m != null)
                h.Patch(m, postfix: new HarmonyMethod(typeof(DroneDesignSlots), nameof(Caught)));
            else
                Log?.LogWarning("drone design cells: " + name + " not found");
        }
    }

    static void Caught(UINewHangar __0, HangarShipEquipmentCommand __1)
    {
        if (__0 != null)
            hangar = __0;
        if (__1 != null)
            info = __1;
        if (!caughtOnce)
            Log?.LogInfo("drone design cells: hangar window caught");
        caughtOnce = true;
    }
    static bool caughtOnce;

    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.25f;
        try
        {
            if (hangar == null || info == null || ItemSlots.DesignSlots.Count == 0)
                return;
            foreach (var row in Rows())
                Fill(row);
        }
        catch (Exception e)
        {
            Log?.LogWarning("drone design cells: " + e.Message);
            next = Time.unscaledTime + 5f;
        }
    }

    // the active drone rows of the hangar: drone_N with its designText
    static List<Transform> Rows()
    {
        var out_ = new List<Transform>();
        foreach (var t in UnityEngine.Object.FindObjectsOfType<TextMeshProUGUI>())
        {
            if (t == null || !t.isActiveAndEnabled || t.name != "designText")
                continue;
            var row = t.transform.parent;
            if (row != null && row.name.StartsWith("drone_"))
                out_.Add(row);
        }
        return out_;
    }

    // the drone's lootId from the bar above its row ("Iris" -> drone_iris)
    static string LootOf(Transform row)
    {
        var parent = row.parent;
        int i = row.GetSiblingIndex();
        if (parent == null || i == 0)
            return null;
        var bar = parent.GetChild(i - 1);
        var txt = bar.GetComponentInChildren<TextMeshProUGUI>();
        var name = txt != null ? (txt.text ?? "").Trim().ToLowerInvariant() : "";
        return name.Length > 0 ? "drone_" + name : null;
    }

    static void Fill(Transform row)
    {
        var designText = row.Find("designText");
        var cell = designText != null ? designText.Find("design") : null;
        if (cell == null || !int.TryParse(row.name.Substring("drone_".Length), out int n))
            return;
        var loot = LootOf(row);
        int cap = loot != null && ItemSlots.DesignSlots.TryGetValue(loot, out int c) ? c : 1;
        var msg = DroneMsg(n - 1);
        var designs = msg != null ? msg.design : null;
        int have = designs != null ? designs.Count : 0;
        int cells = Math.Max(cap, have);
        // copies 2..cells (the client's own cell is the first)
        for (int k = 2; k <= Math.Max(cells, 4); k++)
        {
            var name = CLONE + k;
            var copy = designText.Find(name);
            if (k > cells)
            {
                if (copy != null)
                    copy.gameObject.SetActive(false);
                continue;
            }
            if (copy == null)
                copy = MakeCopy(cell, designText, name, k);
            copy.gameObject.SetActive(true);
            int id = designs != null && k - 1 < designs.Count ? designs[k - 1] : 0;
            Show(copy, id, msg != null ? msg.droneId : 0);
        }
        if (cells > 1)
        {
            var shield = row.Find("shieldText")?.TryCast<RectTransform>();
            if (shield != null && shield.anchoredPosition.y > -40)
                shield.anchoredPosition = new Vector2(150, -48);          // out of the way of the extra cells
        }
    }

    static SingleDroneEquipmentMsg DroneMsg(int position)
    {
        var cfgs = info.droneConfigs;
        if (cfgs == null)
            return null;
        int cid = hangar.ConfigID > 0 ? hangar.ConfigID : info.currentConfigId;
        for (int i = 0; i < cfgs.Count; i++)
        {
            var c = cfgs[i];
            if (c == null || c.setId != cid || c.setDroneEquipment == null)
                continue;
            var list = c.setDroneEquipment;
            for (int j = 0; j < list.Count; j++)
                if (list[j] != null && list[j].position == position)
                    return list[j];
            return position < list.Count ? list[position] : null;
        }
        return null;
    }

    // positions next to the client's cells: S2 right of S, S3 and S4 on the line below (relative to designText)
    static readonly Vector2[] PLACES = { Vector2.zero, Vector2.zero, new(84, -23), new(42, -60), new(84, -60) };

    static Transform MakeCopy(Transform cell, Transform parent, string name, int k)
    {
        var go = UnityEngine.Object.Instantiate(cell.gameObject, parent);
        go.name = name;
        foreach (var l in go.GetComponents<EventTriggerListener>())        // not the client's drag / drop of the S cell
            UnityEngine.Object.Destroy(l);
        var rt = go.GetComponent<RectTransform>();
        if (rt != null && k < PLACES.Length)
            rt.anchoredPosition = PLACES[k];
        var label = go.transform.Find("Text")?.GetComponent<TextMeshProUGUI>();
        if (label != null)
            label.text = "S" + k;
        return go.transform;
    }

    // the design's picture in the copy (the client's own drawing of an item into a cell); a click sends it back to the inventory
    static void Show(Transform copy, int id, int droneId)
    {
        var img = copy.Find("Image")?.GetComponent<UnityEngine.UI.Image>();
        if (img != null)
        {
            if (id > 0)
            {
                UINewHangarSystem.SetImageSprite(hangar, id, img);
                img.enabled = true;
            }
            else
                img.enabled = false;
        }
        var btn = copy.GetComponent<UnityEngine.UI.Button>();
        if (btn == null)
            return;
        btn.onClick.RemoveAllListeners();
        if (id > 0)
        {
            int item = id, drone = droneId;
            btn.onClick.AddListener((UnityEngine.Events.UnityAction)(Action)(() => Unequip(item, drone)));
        }
    }

    static void Unequip(int item, int drone)
    {
        try
        {
            var ids = new Il2CppSystem.Collections.Generic.List<long>();
            ids.Add(item);
            UINewHangarSystem.SendMoveItemRequest(hangar, "drone", ids, "inventory", "design", drone);
            Log?.LogInfo($"drone design cells: design {item} of drone {drone} -> inventory");
        }
        catch (Exception e)
        {
            Log?.LogWarning("drone design cells (unequip): " + e.Message);
        }
    }
}
