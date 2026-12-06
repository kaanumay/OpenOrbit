// The World Editor's slot counts (user request 2026-11-09: more or fewer laser / generator slots on a ship, item slots on a drone). The client
// draws the hangar's laser and generator slots of a ship and the item / design / look slots of a drone from its own item data (ItemVo.GetSlots:
// Slot.Name "lasers" / "generators" / "default" / "design" / "visual", Slot.Size), not from the server's messages: a ship given more slots on the server showed the old grid and
// its extra items were lost (shop.capacity caps the counts to the client's for that reason). On PLAY the panel writes the world's counts to
// <client>/BepInEx/openorbit/item_slots.json {"<lootId>": {"<slot name>": count}} (panel/worlds.write_item_slots): every Slot of those items gets
// that size. Read once at start (the world is chosen before PLAY).
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class ItemSlots
{
    static readonly Dictionary<string, Dictionary<string, uint>> sizes = new();
    internal static readonly Dictionary<string, int> DesignSlots = new();      // drone lootId -> its design slots (> 1)
    internal static BepInEx.Logging.ManualLogSource Log;

    internal static void Apply(Harmony h)
    {
        Read();
        MethodBase all = AccessTools.Method(typeof(ItemVo), nameof(ItemVo.GetSlots)),
            one = AccessTools.Method(typeof(ItemVo), nameof(ItemVo.GetSlotByType));
        Plugin.Find(all, one);
        h.Patch(all, postfix: new HarmonyMethod(typeof(ItemSlots), nameof(AfterAll)));
        h.Patch(one, postfix: new HarmonyMethod(typeof(ItemSlots), nameof(AfterOne)));
        // the P.E.T.'s cells in the hangar (open + locked): the client's fixed limits -> the world's maximum (item_slots.json pet_pet10)
        var petMax = AccessTools.Method(typeof(HangarAuxiliary), nameof(HangarAuxiliary.ReturnPetMaxSlotCount));
        if (petMax != null)
            h.Patch(petMax, postfix: new HarmonyMethod(typeof(ItemSlots), nameof(PetMax)));
        Log.LogInfo($"eşya yuvaları: {sizes.Count} eşya");
    }

    static void Read()
    {
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", "item_slots.json");
        if (!File.Exists(p))
            return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(p));
            foreach (var item in doc.RootElement.EnumerateObject())
            {
                var m = new Dictionary<string, uint>();
                foreach (var s in item.Value.EnumerateObject())
                    if (s.Value.TryGetInt32(out int n) && n >= 0)
                        m[s.Name] = (uint)n;
                if (m.Count > 0)
                    sizes[item.Name] = m;
                if (m.TryGetValue("design", out uint d) && d > 1)
                    DesignSlots[item.Name] = (int)d;           // drones with more design slots (DroneDesignSlots draws the extra cells)
            }
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları okunamadı: " + e.Message);
        }
    }

    static void Set(ItemVo vo, Slot s)
    {
        if (s == null || vo == null || sizes.Count == 0)
            return;
        var loot = vo.LootID;
        if (loot != null && sizes.TryGetValue(loot, out var m) && s.Name != null && m.TryGetValue(s.Name, out uint n) && s.Size != n)
        {
            if (logged.Add(loot + "|" + s.Name))             // diagnosis (empty hangar 2026-11-14): which slots grew, once each
                Log.LogInfo($"eşya yuvaları: {loot} {s.Name} {s.Size} -> {n}");
            s.Size = n;
        }
    }
    static readonly HashSet<string> logged = new();

    // ---- straight into the client's item data (2026-11-14: the hook on GetSlots never ran, the client reads SlotableTrait.Slots itself;
    // the in-game hangar showed only the standard slots and broke with "Transform child out of bounds" in UINewHangarSystem.CreateItemInfo
    // when the ship had more items than the client's cells). The client's item registry (ItemComponent: the ships, the inventory, every item
    // by internal id, and the item definitions by lootId) is found in its event system; every Slot of the listed items gets the world's size.
    // Checked every 3 seconds (the registry fills after the login and is rebuilt on a new login).
    static float next;
    static int appliedTotal;

    internal static void Tick()
    {
        if (sizes.Count == 0 || UnityEngine.Time.unscaledTime < next)
            return;
        next = UnityEngine.Time.unscaledTime + 3f;
        // the item definitions (ItemDataProvider.GetItem(lootId): Item -> ItemTraits -> SlotableTrait.Slots): the hangar builds its ships
        // from these (live 2026-11-14: the registry below had only the drones, ship_leonov stayed at 6 lasers)
        int defs = 0;
        foreach (var loot in sizes.Keys)
        {
            try
            {
                defs += FixItem(ItemDataProvider.GetItem(loot), loot);
                defs += Fix(ItemDataProviderHelper.GetItem(loot));
            }
            catch (Exception) { }                            // not loaded yet / unknown to the client
        }
        if (defs > 0)
        {
            appliedTotal += defs;
            Log.LogInfo($"eşya yuvaları: {defs} tanım yuvası güncellendi (toplam {appliedTotal})");
        }
        ItemComponent ic = null;
        try
        {
            var es = Init.EventSystem;
            var ents = es != null ? es._allEntities : null;
            if (ents == null)
                return;
            foreach (var kv in ents)
                if (kv.Value != null && kv.Value.GetIl2CppType().Name == "ItemComponent")
                {
                    ic = new ItemComponent(kv.Value.Pointer);
                    break;
                }
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları (arama): " + e.Message);
            return;
        }
        if (ic == null)
            return;
        int changed = 0;
        try
        {
            foreach (var loot in sizes.Keys)
            {
                ItemVo vo = null;
                try { vo = ItemComponentSystem.GetItemVoByLootId(ic, loot); } catch (Exception) { }
                changed += Fix(vo);
            }
            var ships = ic.ShipList;
            if (ships != null)
                for (int i = 0; i < ships.Count; i++)
                    changed += Fix(ships[i]);
            var byId = ic.InternalIdLookUp;
            if (byId != null)
                foreach (var kv in byId)
                    changed += Fix(kv.Value);
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları (veri): " + e.Message);
        }
        if (changed > 0)
        {
            appliedTotal += changed;
            Log.LogInfo($"eşya yuvaları: {changed} yuva güncellendi (toplam {appliedTotal})");
        }
    }

    // an item definition: its slotable traits (and those of its levels, if any)
    static int FixItem(Item item, string loot)
    {
        if (item == null || !sizes.TryGetValue(loot, out var m))
            return 0;
        int n = 0;
        for (uint lv = 0; lv <= 20; lv++)
        {
            Item it = lv == 0 ? item : null;
            if (lv > 0)
            {
                try { it = item.GetItemByLevel(lv); } catch (Exception) { it = null; }
                if (it == null || it.Pointer == item.Pointer)
                    break;
            }
            var traits = it.Traits?.Traits;
            if (traits == null)
                continue;
            for (int i = 0; i < traits.Count; i++)
            {
                var st = traits[i]?.TryCast<SlotableTrait>();
                var list = st?.Slots;
                if (list == null)
                    continue;
                for (int j = 0; j < list.Count; j++)
                {
                    var s = list[j];
                    if (s?.Name != null && m.TryGetValue(s.Name, out uint want) && s.Size != want)
                    {
                        if (logged.Add(loot + "|" + s.Name))
                            Log.LogInfo($"eşya yuvaları: {loot} {s.Name} {s.Size} -> {want}");
                        s.Size = want;
                        n++;
                    }
                }
            }
        }
        return n;
    }

    static int Fix(ItemVo vo)
    {
        if (vo == null)
            return 0;
        var loot = vo.LootID;
        if (loot == null || !sizes.ContainsKey(loot))
            return 0;
        var trait = vo.GetSlotableTrait();
        var list = trait != null ? trait.Slots : null;
        if (list == null)
            return 0;
        int n = 0;
        for (int i = 0; i < list.Count; i++)
        {
            var s = list[i];
            if (s == null)
                continue;
            uint before = s.Size;
            Set(vo, s);
            if (s.Size != before)
                n++;
        }
        return n;
    }

    static void AfterAll(ItemVo __instance, Il2CppSystem.Collections.Generic.List<Slot> __result)
    {
        try
        {
            if (__result == null || sizes.Count == 0)
                return;
            for (int i = 0; i < __result.Count; i++)
                Set(__instance, __result[i]);
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları: " + e.Message);
        }
    }

    static readonly HashSet<string> petLogged = new();

    static void PetMax(string __0, ref int __result)
    {
        try
        {
            if (__0 != null && sizes.TryGetValue("pet_pet10", out var m) && m.TryGetValue(__0, out uint n) && __result != (int)n)
            {
                if (petLogged.Add(__0))
                    Log.LogInfo($"eşya yuvaları: P.E.T. {__0} {__result} -> {n}");
                __result = (int)n;
            }
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları (P.E.T.): " + e.Message);
        }
    }

    static void AfterOne(ItemVo __instance, Slot __result)
    {
        try
        {
            Set(__instance, __result);
        }
        catch (Exception e)
        {
            Log.LogWarning("eşya yuvaları: " + e.Message);
        }
    }
}

// runs ItemSlots.Tick every frame (it works every 3 seconds)
public class ItemSlotsWatcher : UnityEngine.MonoBehaviour
{
    public ItemSlotsWatcher(IntPtr p) : base(p) { }

    void Update()
    {
        try
        {
            ItemSlots.Tick();
        }
        catch (Exception e)
        {
            ItemSlots.Log?.LogWarning("eşya yuvaları: " + e.Message);
        }
    }
}
