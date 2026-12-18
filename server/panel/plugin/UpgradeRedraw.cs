// Assembly Upgrade tab redraws (player report 2026-12-14: with the Upgrade tab open the game froze for seconds after a map jump, the frame
// rate dropped while Omega AutoTactic was running, and the chosen target level went back to the next level after every autopilot action).
// The cause is in the client (the official server sends the same messages): every item change (InventoryItemUpdatedCommand ->
// ItemComponentSystem.UpdateItem -> the ItemChangeUpdate event) runs ItemItemChangeUpdate.Run, which calls
// UpgradeViewSystem.DisplayState(view, true) whenever the Upgrade tab is shown. DisplayState hides every panel, draws the state again
// (ShowBuild writes the next level into the target level box) and UpdateGridList destroys and rebuilds the whole item grid (icons, tooltips,
// timers). The server sends an item change for each laser shot or rocket (the ammo counter, as in the recording), for each box and reward
// (credits, uridium, resources) and for every counter after a map jump, so the grid was rebuilt about once a second in a fight and a hundred
// times in a row after a jump. ItemChangeUpdate carries no data, so the client cannot tell which item changed.
//   R1: a redraw caused by an item change waits until the changes stop for QUIET seconds (at most MAX_WAIT) and runs once, with the
//       client's own DisplayState(view, true); a redraw for another reason (a recipe's state, the selected item) runs as before and makes
//       a waiting one unnecessary. UpdateGridList scrolls the list to the top; the waiting redraw puts the player's
//       place back. Ammo counters (ammunition_*) cause none: nothing in the Upgrade tab uses ammo.
//   R2: when ShowBuild draws the item it drew last, the target level typed in the box is put back if it is above the level ShowBuild
//       wrote (HandleBuildAmountChanged -> UpdateCraftingState caps it at the item's highest level); another item starts at its next level
//       as before (the same idea as AssemblyAmount for the Build tab).
using System;
using System.Reflection;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class UpgradeRedraw
{
    const float QUIET = 0.4f, MAX_WAIT = 2f;

    static int inChange;                // inside ItemItemChangeUpdate.Run
    static string changed;              // the lootId ItemComponentSystem.UpdateItem is updating (null: unknown, e.g. an item added)
    static bool running;                // the waiting redraw is running: DisplayState goes through
    internal static UpgradeView Pending;
    internal static float Due, Deadline;

    static string shown;                // the item (its id) the target level box belongs to: the one ShowBuild drew last
    static string level;                // the box's text when ShowBuild starts
    static MethodInfo amountChanged;

    internal static void Apply(Harmony h)
    {
        MethodBase run = AccessTools.Method(typeof(ItemItemChangeUpdate), nameof(ItemItemChangeUpdate.Run));
        MethodBase update = AccessTools.Method(typeof(ItemComponentSystem), nameof(ItemComponentSystem.UpdateItem));
        MethodBase display = AccessTools.Method(typeof(UpgradeViewSystem), nameof(UpgradeViewSystem.DisplayState));
        MethodBase build = AccessTools.Method(typeof(UpgradeViewSystem), "ShowBuild");
        amountChanged = AccessTools.Method(typeof(UpgradeViewSystem), "HandleBuildAmountChanged");
        Plugin.Find(run, update, display, build, amountChanged);
        h.Patch(run, prefix: new HarmonyMethod(typeof(UpgradeRedraw), nameof(ChangeStart)),
            finalizer: new HarmonyMethod(typeof(UpgradeRedraw), nameof(ChangeEnd)));
        h.Patch(update, prefix: new HarmonyMethod(typeof(UpgradeRedraw), nameof(UpdateStart)),
            finalizer: new HarmonyMethod(typeof(UpgradeRedraw), nameof(UpdateEnd)));
        h.Patch(display, prefix: new HarmonyMethod(typeof(UpgradeRedraw), nameof(Display)));
        h.Patch(build, prefix: new HarmonyMethod(typeof(UpgradeRedraw), nameof(BuildStart)),
            postfix: new HarmonyMethod(typeof(UpgradeRedraw), nameof(BuildEnd)));
    }

    static void ChangeStart() => inChange++;

    static Exception ChangeEnd(Exception __exception)
    {
        inChange = Math.Max(0, inChange - 1);
        return __exception;
    }

    static void UpdateStart(ItemVo newItemVo) => changed = newItemVo?.LootID;

    static Exception UpdateEnd(Exception __exception)
    {
        changed = null;
        return __exception;
    }

    // R1
    static bool Display(UpgradeView self, bool isFromServer)
    {
        if (running || self == null)
            return true;
        if (inChange > 0)
        {
            if (changed != null && changed.StartsWith("ammunition_", StringComparison.Ordinal))
                return false;
            float now = Time.realtimeSinceStartup;
            if (Pending == null)
                Deadline = now + MAX_WAIT;
            Pending = self;
            Due = now + QUIET;
            return false;
        }
        if (isFromServer)
            Pending = null;               // this one redraws the grid too
        return true;
    }

    internal static void RunPending()
    {
        var view = Pending;
        Pending = null;
        if (view == null || !view.IsShow)
            return;                       // a closed tab is drawn again when it is shown (UpgradeViewSystem.Show)
        var list = view.View?.UpMiddleScrollScrollRect?.content;
        var type = view._selectedUpgradeTypeVo;
        Vector2 place = list == null ? default : list.anchoredPosition;
        running = true;
        try
        {
            UpgradeViewSystem.DisplayState(view, true);
        }
        finally
        {
            running = false;
        }
        if (list != null && type != null && view._selectedUpgradeTypeVo?.Pointer == type.Pointer)
            list.anchoredPosition = place;
    }

    // R2
    static string Key(UpgradeView self)
    {
        var item = self._target?.Item;      // (_target.Recipe is set only while the item is being upgraded)
        return item == null ? null : item.ID.ToString();
    }

    static void BuildStart(UpgradeView self) => level = self.View?.UpLabelTMPInputField?.text;

    static void BuildEnd(UpgradeView self)
    {
        string key = Key(self), owner = shown, text = level;
        shown = key;
        level = null;
        var box = self.View?.UpLabelTMPInputField;
        if (key == null || key != owner || box == null || !int.TryParse(text, out int n) || !int.TryParse(box.text, out int next) || n <= next)
            return;
        box.text = text;
        amountChanged.Invoke(null, new object[] { self });
    }
}

public class UpgradeRedrawWatcher : MonoBehaviour
{
    public UpgradeRedrawWatcher(IntPtr p) : base(p) { }

    void Update()
    {
        if (UpgradeRedraw.Pending == null)
            return;
        float now = Time.realtimeSinceStartup;
        if (now >= UpgradeRedraw.Due || now >= UpgradeRedraw.Deadline)
        {
            try
            {
                UpgradeRedraw.RunPending();
            }
            catch (Exception e)
            {
                UpgradeRedraw.Pending = null;
                Debug.LogWarning("OpenOrbit upgrade redraw: " + e);
            }
        }
    }
}
