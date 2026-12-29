// Client fixes: a BepInEx 6 (IL2CPP) plugin, Harmony patches. The panel installs BepInEx into the client folder, puts the compiled
// OpenOrbitPatch.dll from this folder into BepInEx/plugins and enables Doorstop only in the client it opened itself
// (panel/client_patch.py). The client's own files do not change, the patches are in memory. Written for 1.1.115: if one of a patch's targets
// is not found that patch is not applied at all; the log is BepInEx/LogOutput.log. A user-approved exception to the README's "the client is not patched" rule
// (2026-10-24; the move to BepInEx 2026-10-25).
using System;
using System.Reflection;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using DarkOrbit;
using DG.Tweening;
using DG.Tweening.Core;
using HarmonyLib;
using Il2CppInterop.Runtime;
using net.bigpoint.darkorbit.com.module.porting.halloffame;
using net.bigpoint.darkorbit.com.module.porting.hangar;
using UnityEngine;
using UnityEngine.Events;

namespace OpenOrbit;

[BepInPlugin("openorbit.patch", "OpenOrbit client patches", "1.0.0")]
public class Plugin : BasePlugin
{
    public override void Load()
    {
        Apply("web view cache", () =>
        {
            WebViewCache.Log = Log;
            WebViewCache.Apply();
        });
        var h = new Harmony("openorbit.patch");
        Apply("Omega AutoTactic box selection", () => SelectedBoxes.Apply(h));
        Apply("drone equipment removal", () => DroneRemoval.Apply(h));
        Apply("P.E.T. destruction log", () => PetDestructionLog.Apply(h));
        Apply("auction countdown", () => Auction.Apply(h));
        Apply("rank window", () => RankWindow.Apply(h));
        Apply("shop amount", () => ShopAmount.Apply(h));
        Apply("assembly amount on redraw", () => AssemblyAmount.Apply(h));
        Apply("upgrade tab redraw", () =>
        {
            UpgradeRedraw.Apply(h);
            AddComponent<UpgradeRedrawWatcher>();
        });
        Apply("autopilot escape", () => AutopilotEscape.Apply(h));
        Apply("chat moderator color", () => ModeratorColor.Apply(h));
        Apply("auto-equip setting", () => AutoEquip.Apply(h));
        Apply("automatic login", () =>
        {
            AutoStart.Apply(h);
            AddComponent<AutoStartWatcher>();
        });
        Apply("volume sliders", () => VolumeSliders.Apply(h));
        Apply("settings reset", () =>
        {
            SettingsReset.Apply(h);
            AddComponent<SettingsResetWatcher>();
        });
        Apply("ship engine trail", () => ShipTrail.Apply(h));
        Apply("quest texts", () => QuestTexts.Apply(h));
        Apply("quest list colors", () => QuestListColors.Apply(h));
        Apply("pilot points past 50", () => ResearchPoints.Apply(h));
        Apply("old upgrade system", () =>
        {
            OldUpgrade.Apply(h);
            AddComponent<OldUpgradeWatcher>();
        });
        Apply("world recipes", () =>
        {
            WorldRecipes.Log = Log;
            WorldRecipes.Apply(h);
        });
        Apply("world upgrade levels", () =>
        {
            UpgradeLevels.Log = Log;
            UpgradeLevels.Apply(h);
        });
        Apply("world ship stats", () =>
        {
            ShipStats.Log = Log;
            ShipStats.Apply(h);
        });
        Apply("menu buttons", () =>
        {
            MenuButtons.Log = Log;
            MenuButtons.Apply(h);
        });
        Apply("GM console", () =>
        {
            GmConsole.Log = Log;
            GmConsole.Apply(h);
            AddComponent<GmWatcher>();
        });
        Apply("window drag", () =>
        {
            WindowDrag.Log = Log;
            WindowDrag.Apply(h);
            AddComponent<WindowDragWatcher>();
        });
        Apply("click target", () =>
        {
            ClickTarget.Log = Log;
            ClickTarget.Apply(h);
        });
        Apply("reused ship objects", () => ReusedShips.Apply(h));
        Apply("engine sound", () =>
        {
            EngineSound.Log = Log;
            EngineSound.Apply(h, Config);
            AddComponent<EngineLoop>();
        });
        Apply("engine flames", () =>
        {
            EngineFlames.Log = Log;
            EngineFlames.Apply(h);
            AddComponent<EngineFlameLoop>();
        });
        Apply("memory watch", () =>
        {
            MemoryGuard.Log = Log;
            MemoryGuard.Setup(Config);
            AddComponent<MemoryGuard>();
        });
        Apply("frame watch", () =>
        {
            FrameWatch.Log = Log;
            FrameWatch.Setup(Config);
            AddComponent<FrameWatch>();
        });
        Apply("background frame rate", () =>
        {
            BackgroundFps.Log = Log;
            BackgroundFps.Setup(Config);
            AddComponent<BackgroundFps>();
        });
        Apply("CBS window", () =>
        {
            CbsInventory.Log = Log;
            CbsInventory.Apply(h, Config);
            AddComponent<CbsWatcher>();
        });
        Apply("CBS installation timers", () =>
        {
            CbsTimers.Log = Log;
            CbsTimers.Apply(h);
            AddComponent<CbsTimerWatcher>();
        });
        Apply("image dump", () =>
        {
            ImageDump.Log = Log;
            AddComponent<ImageDump>();
        });
        Apply("ship models", () =>
        {
            ShipModelDump.Log = Log;
            if (ShipModelDump.Wanted)
                AddComponent<ShipModelDump>();
        });
        Apply("mods", () =>                      // last: a mod can build on the patches above
        {
            Mods.Log = Log;
            if (!Mods.Read(this))
                return;
            Mods.Apply(h);
            ModAssets.Apply(h, Config);
            AddComponent<ModLoop>();
        });
    }

    void Apply(string name, Action patch)
    {
        try
        {
            patch();
            Log.LogInfo("client patch: " + name);
        }
        catch (Exception e)
        {
            Log.LogError("client patch not applied (" + name + "): " + e);
        }
    }

    // If the targets are not found, an error without patching anything
    internal static void Find(params MethodBase[] targets)
    {
        if (Array.IndexOf(targets, null) >= 0)
            throw new MissingMethodException("the client lacks the expected method (not version 1.1.115?)");
    }
}

static class SelectedBoxes
{
    public static void Apply(Harmony h)
    {
        var target = AccessTools.DeclaredMethod(typeof(UnitComponentSystem.__c__DisplayClass10_0),
            nameof(UnitComponentSystem.__c__DisplayClass10_0._GetCollectables_b__0));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(SelectedBoxes), nameof(MatchType)));
    }

    static bool MatchType(UnitComponentSystem.__c__DisplayClass10_0 __instance, string __0, ref bool __result)
    {
        // A single localized menu entry can represent several comma-separated box type IDs.
        var type = __instance.keyVal.Value.TypeID;
        __result = __0 == type || (__0 != null && __0.Contains(',') && Array.IndexOf(__0.Split(','), type) >= 0);
        return false;
    }
}

static class DroneRemoval
{
    public static void Apply(Harmony h)
    {
        var target = AccessTools.DeclaredMethod(typeof(HangarEquipmentMoveExtensions), nameof(HangarEquipmentMoveExtensions.TrySendEquipmentMove));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(DroneRemoval), nameof(SetInventorySlot)));
    }

    static void SetInventorySlot(HangarShipMoveItemsRequest __1)
    {
        // A bulk removal has no destination slot. The wire format requires a string.
        if (__1.source == "drone" && __1.destination == "inventory" && __1.slotSet == null)
            __1.slotSet = "";
    }
}

// The native command also plays the sound, clears effects and logs the destruction.
static class PetDestructionLog
{
    public static void Apply(Harmony h)
    {
        var target = AccessTools.DeclaredMethod(typeof(PetPetIsDestroyed), "Run");
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(PetDestructionLog), nameof(SkipDuplicateLog)));
    }

    static bool SkipDuplicateLog() => false;
}

// Auction counter (CANLI_TEST H175; the client's own bug, the server sends the right time in every list):
//   UIAuctionSystem.StartCountdown sets up a new DOTween counter on every call and does not stop the old one; the counters' writer (b__1) writes to the selected tab's field
//   at that moment and to the single time text. The counter is set up only on the window's first list and on a tab click (later lists,
//   refresh and the list the counter asks for when it ends are not set up). Result: when the hourly period ends the daily counter shows on the hourly tab (22:57:22), if no
//   tab was browsed it stays at 00:00:00; a tab click uses the last list's stale time.
//   P1 SetAuctionInfo: in every list the selected tab's counter is set up again with the list's time (OnChickBTN; the tab does not change)
//   P2 DOTween.To: the last counter StartCountdown set up (the closing object) is recorded
//   P3, P4 the counter's writer and its end: if it is not the last counter it does nothing (old counters do not write, do not ask for a list when they end)
//   P5 OnChickBTN: on a tab click, instead of setting up with a stale time it asks for a list (RefreshUI); P1 sets up on the reply
static class Auction
{
    static IntPtr last;                  // the closing object of the last counter set up
    static bool inTab, fromList;      // OnChickBTN is running; P1 called it

    internal static void Apply(Harmony h)
    {
        Type s = typeof(UIAuctionSystem), k = typeof(UIAuctionSystem.__c__DisplayClass26_0);
        MethodBase info = AccessTools.Method(s, nameof(UIAuctionSystem.SetAuctionInfo)),
            tab = AccessTools.Method(s, nameof(UIAuctionSystem.OnChickBTN)),
            counter = AccessTools.Method(s, nameof(UIAuctionSystem.StartCountdown)),
            to = AccessTools.Method(typeof(DOTween), nameof(DOTween.To),
                new[] { typeof(DOGetter<int>), typeof(DOSetter<int>), typeof(int), typeof(float) }),
            writer = AccessTools.Method(k, nameof(UIAuctionSystem.__c__DisplayClass26_0._StartCountdown_b__1)),
            end_time = AccessTools.Method(k, nameof(UIAuctionSystem.__c__DisplayClass26_0._StartCountdown_b__2));
        Plugin.Find(info, tab, counter, to, writer, end_time);
        h.Patch(info, prefix: Y(nameof(InfoBefore)), postfix: Y(nameof(InfoAfter)));
        h.Patch(tab, prefix: Y(nameof(TabBefore)), finalizer: Y(nameof(TabAfter)));
        h.Patch(counter, prefix: Y(nameof(CounterBefore)));
        h.Patch(to, prefix: Y(nameof(CounterInstalled)));
        h.Patch(writer, prefix: Y(nameof(OnlyLast)));
        h.Patch(end_time, prefix: Y(nameof(OnlyLast)));
    }

    static HarmonyMethod Y(string name) => new HarmonyMethod(typeof(Auction), name);

    // P1: if there is no TabType (first list) the client's own path (first tab; P5 asks for a list); if there is, the tab's order (0 hour, 1 day, 2 week)
    static void InfoBefore(UIAuction self, out string __state) => __state = self.TabType;

    static void InfoAfter(UIAuction self, string __state)
    {
        if (__state == null)
            return;
        fromList = true;
        try
        {
            UIAuctionSystem.OnChickBTN(self, true, __state == "day" ? 1 : __state == "week" ? 2 : 0);
        }
        finally
        {
            fromList = false;
        }
    }

    static void TabBefore() => inTab = true;

    static void TabAfter() => inTab = false;

    // P5: if the counter inside OnChickBTN comes from P1 it is set up, if it is a tab click a list is asked for (ShowEndTime's does not change)
    static bool CounterBefore(UIAuction self)
    {
        if (!inTab || fromList)
            return true;
        UIAuctionSystem.RefreshUI(self);
        return false;
    }

    static void CounterInstalled(DOGetter<int> getter)
    {
        var k = getter.Target?.TryCast<UIAuctionSystem.__c__DisplayClass26_0>();
        if (k != null)
            last = k.Pointer;
    }

    static bool OnlyLast(UIAuctionSystem.__c__DisplayClass26_0 __instance) => __instance.Pointer == last;
}

// Rank window (Hall of Fame "Your Rank"; user report 2026-10-24: even when becoming Sergeant it said "You currently have the lowest rank."):
//   UIHallOfFameSystem.UpdateDailyRankForServer builds the bottom line according to yourRanking ("hof_your_rank_below" rank 2-20, "hof_rank_lowest" 1,
//   "hof_rank_highest" 21) but throws the result away and always puts GetTextById("hof_rank_lowest") in the text array. The array is joined and written to MiddleDesc
//   (hint, empty line, upper rank line, line break, bottom line, empty line, ...): R1 makes the "hof_rank_lowest" line in the text the line that was built.
static class RankWindow
{
    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(UIHallOfFameSystem), nameof(UIHallOfFameSystem.UpdateDailyRankForServer));
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(RankWindow), nameof(After)));
    }

    static void After(UIHallOfFame self, HallOfFameTopDataListCommand info)
    {
        var p = info.myRankingPoints;
        if (p.yourRanking <= 1)
            return;
        string row = p.yourRanking >= 21 ? LocalizationManager.GetTextById("hof_rank_highest", Category.Resource)
            : LocalizationManager.GetTextById("hof_your_rank_below", Category.Resource)
                .Replace("%RANK_BELOW%", LocalizationManager.GetTextById("rang_" + (p.yourRanking - 1), Category.Resource_system_inc))
                .Replace("%RANKPOINTS_BELOW%", p.belowPoints.ToString());
        var text = self.View.MiddleDescTextMeshProUGUI;
        string old = "\r\n" + LocalizationManager.GetTextById("hof_rank_lowest", Category.Resource) + "\r\n\r\n", t = text.text;
        int i = t.IndexOf(old, StringComparison.Ordinal);
        if (i >= 0)
            text.text = t.Substring(0, i) + "\r\n" + row + "\r\n\r\n" + t.Substring(i + old.Length);
    }
}

// Shop amount (user report 2026-10-25, CANLI_TEST H233): for a free item the server sends price[0] as 1e-9 (shop.FREE_PRICE;
//   with 0 the client disables Buy on an item with a quantity selector). When an item is clicked the total box comes from UIShopSystem.ReturnPriceName and formats the price
//   without rounding ("0.000000001 U."); when the quantity changes the client rounds the amount to 2 digits (CalculatePurchaseCost: Decimal.Round(x,
//   2, AwayFromZero)). M1: ReturnPriceName's ReturnCostStr call goes through the same rounding ("0 U."). The shop's other prices have no more than 2
//   decimals: unchanged.
static class ShopAmount
{
    static bool inPrice;                // ReturnPriceName is running

    internal static void Apply(Harmony h)
    {
        MethodBase price = AccessTools.Method(typeof(UIShopSystem), nameof(UIShopSystem.ReturnPriceName)),
            amount = AccessTools.Method(typeof(UIShopSystem), nameof(UIShopSystem.ReturnCostStr));
        Plugin.Find(price, amount);
        h.Patch(price, prefix: Y(nameof(PriceBefore)), finalizer: Y(nameof(PriceAfter)));
        h.Patch(amount, prefix: Y(nameof(AmountBefore)));
    }

    static HarmonyMethod Y(string name) => new HarmonyMethod(typeof(ShopAmount), name);

    static void PriceBefore() => inPrice = true;

    static void PriceAfter() => inPrice = false;

    static void AmountBefore(ref Il2CppSystem.Decimal cost)
    {
        if (inPrice)
            cost = Il2CppSystem.Decimal.Round(cost, 2, Il2CppSystem.MidpointRounding.AwayFromZero);
    }
}

// Assembly amount on a redraw (reported in PR #49, live 2026-12-08: 3 -> 1): the server sends the recipe list again when a build or upgrade
//   time is up or the discount changes; the client selects the same recipe again (AssemblyViewSystem.SetCurrentlySelectedData ->
//   SetCurrentRecipe -> ShowType -> ShowBuild) and ShowBuild writes "1" in the amount box. When the recipe is the one shown before, the typed
//   amount is put back (UpdateSpinBox caps it at what the recipe allows, UpdateBuildButton takes it as the build amount); another recipe
//   starts at 1 as before.
static class AssemblyAmount
{
    static string shown;                // the recipe (lootId|targetId) the amount box belongs to: the one drawn last
    static string amount;               // the box's text when the selection is drawn again
    static MethodInfo spinBox, buildButton;

    internal static void Apply(Harmony h)
    {
        MethodBase select = AccessTools.Method(typeof(AssemblyViewSystem), "SetCurrentlySelectedData");
        spinBox = AccessTools.Method(typeof(AssemblyViewSystem), "UpdateSpinBox");
        buildButton = AccessTools.Method(typeof(AssemblyViewSystem), "UpdateBuildButton");
        Plugin.Find(select, spinBox, buildButton);
        h.Patch(select, prefix: new HarmonyMethod(typeof(AssemblyAmount), nameof(Before)),
            postfix: new HarmonyMethod(typeof(AssemblyAmount), nameof(After)));
    }

    static string Key(AssemblyView self)
    {
        var r = self._currentRecipe;
        return r == null ? null : r.LootId + "|" + r.TargetId;
    }

    static void Before(AssemblyView self) => amount = self.View?.LabelTMPInputField?.text;

    // (a click on another recipe sets _currentRecipe before this call: the box's recipe is the one drawn last, not the one in the prefix)
    static void After(AssemblyView self)
    {
        string key = Key(self), owner = shown, text = amount;
        shown = key;
        amount = null;
        if (key == null || key != owner || !int.TryParse(text, out int n) || n <= 1 || self.View?.LabelTMPInputField == null)
            return;
        self.View.LabelTMPInputField.text = text;
        spinBox.Invoke(null, new object[] { self });
        buildButton.Invoke(null, new object[] { self, 0.0 });
    }
}

// Autopilot escape (Omega AutoTactic; user report 2026-10-28: a ship faster than the alien fled endlessly without being able to fire):
//   HangUpAI.ExecuteAttackAction fires when the target is within attackRange and then calls UpdateCloseRangeEscapeMovement. If the nearest
//   threat is closer than attackRange - 5 (+ 45 with multiple threats) it makes the ship flee from the threat (range - distance) + 120 (250 with multiple threats)
//   units, at least that much, at most 650 away: the escape ends each time at range + 115 / + 290, the target falls out of range, is chased,
//   and when it comes close again it flees. O1: when computing the escape attackRange is ESCAPE_MARGIN lower: the escape starts only when the threat is really close and leaves the ship
//   within range (range - 10 with multiple threats); firing and chasing use their own range (the finalizer puts it back).
static class AutopilotEscape
{
    const float ESCAPE_MARGIN = 300f;      // 250 escape + 45 group gap + 5 margin
    static float reach = -1f;

    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(HangUpAI), nameof(HangUpAI.UpdateCloseRangeEscapeMovement));
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(AutopilotEscape), nameof(Once)),
            finalizer: new HarmonyMethod(typeof(AutopilotEscape), nameof(Last)));
    }

    static void Once(HangUpAI __instance)
    {
        reach = __instance.attackRange;
        __instance.attackRange = Math.Max(0f, reach - ESCAPE_MARGIN);
    }

    static void Last(HangUpAI __instance)
    {
        if (reach >= 0f)
            __instance.attackRange = reach;
        reach = -1f;
    }
}

// Chat moderator color (user request 2026-10-31): the server's moderator bots write in chat with the "mod" role and the [CM] tag
// (server/bot/moderation.py). The client's UIChatSystem.BuildMessageText chooses the color by role: admin #FF0000 (hides the tag, writes "Yönetici"
// instead of the channel), system gray, chatter the company color, other roles (mod included) #FFFFFF. R1: the line of a sender with the "mod" role
// is drawn with COLOR; the tag and channel name stay as they are ("[Global] [CM] Name").
static class ModeratorColor
{
    const string ROLE = "mod", COLOR = "#FFC83D", WHITE = "<color=#FFFFFF>";

    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(UIChatSystem), nameof(UIChatSystem.BuildMessageText));
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(ModeratorColor), nameof(Last)));
    }

    static void Last(ChatMessageVo message, ref string __result)
    {
        var u = message?.User;
        if (u == null || u.Usertype != ROLE || __result == null)
            return;
        int i = __result.IndexOf(WHITE, StringComparison.Ordinal);
        if (i >= 0)
            __result = __result.Substring(0, i) + "<color=" + COLOR + ">" + __result.Substring(i + WHITE.Length);
    }
}

// Auto-equip setting (user report 2026-10-31: even with "Auto-equip new items" off, reward items were being fitted): the box in Settings >
//   Gameplay (Tog9GameplayToggle) is set up on the client only with its label (UISettingsSystem.InitGameplay; no listener, not saved,
//   no field in GameplaySettingsRequest), and the server always fitted reward equipment into an empty slot (shop._reward). K1: after InitGameplay
//   the box is set up with the value in PlayerPrefs (default on); it is saved when it changes. When set up and when changed it sends the server a LegacyModule
//   "AEQ|1" / "AEQ|0" (game.py -> player profile auto_equip).
static class AutoEquip
{
    const string KEY = "openorbit_autoEquip";

    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(UISettingsSystem), nameof(UISettingsSystem.InitGameplay));
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(AutoEquip), nameof(After)));
    }

    static void After(UISettings self)
    {
        var box = self?.View?.Tog9GameplayToggle;
        if (box == null)
            return;
        bool is_open = PlayerPrefs.GetInt(KEY, 1) != 0;
        box.onValueChanged.RemoveAllListeners();
        box.SetIsOnWithoutNotify(is_open);
        box.onValueChanged.AddListener(DelegateSupport.ConvertDelegate<UnityAction<bool>>(new Action<bool>(Changed)));
        Send(is_open);
    }

    static void Changed(bool is_open)
    {
        PlayerPrefs.SetInt(KEY, is_open ? 1 : 0);
        PlayerPrefs.Save();
        Send(is_open);
    }

    static void Send(bool is_open)
    {
        var parts = new Il2CppSystem.Collections.Generic.List<string>();
        parts.Add("AEQ");
        parts.Add(is_open ? "1" : "0");
        NetConnectionHelper.SendLegacyModule(parts);
    }
}

// "Log into client automatically" (Settings > Gameplay, GameplaySettingsModule.autoStart): the client saves and shows the box but nothing reads
//   it; LoginNodeData.AutoStartEnabled and Settings.SingleSessionAutoStartEnabled are set and never used (1.1.119). The server puts the
//   player's choice into the login data (web.auto_start). A1: when the login data arrives (GameLoadingManager.UpdateWebData, which shows
//   the launcher; LaunchShow.UpdateButton runs only inside StartGame) and autoStartEnabled is 1, START is pressed once, a second later
//   (AutoStartWatcher, after the launcher's 0.5 s start cooldown); after a logout the launcher waits as before.
static class AutoStart
{
    internal static bool Done;
    internal static float At = -1f;
    internal static LaunchShow Show;

    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(GameLoadingManager), "UpdateWebData");
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(AutoStart), nameof(After)));
    }

    static void After(GameLoadingManager __instance)
    {
        if (Done)
            return;
        var data = __instance.loginNodeData;
        if (data == null)
            return;
        Done = true;
        if (data.AutoStartEnabled != 1)
            return;
        Show = __instance.launchShow;
        At = Time.realtimeSinceStartup + 1f;
    }
}

public class AutoStartWatcher : MonoBehaviour
{
    public AutoStartWatcher(IntPtr p) : base(p) { }

    void Update()
    {
        if (AutoStart.At < 0f || Time.realtimeSinceStartup < AutoStart.At)
            return;
        AutoStart.At = -1f;
        var show = AutoStart.Show;
        if (show != null && show.gameObject.activeInHierarchy && show.btnStart != null && show.btnStart.interactable)
            show.btnStart.onClick.Invoke();
    }
}

// Sound volume drops each time Settings opens (1.1.119): ShowSound puts volume - 1 on the sound, music and voice sliders (volume 1 is off,
//   PlaySfx/PlayMusic/PlayVoice need more than 1), but the slider listener writes the slider value back as the volume without adding 1
//   (verified in machine code: UISettingsSystem.SliderValueChanged 0x613E20, <InitSound>b__0 0x616BF0). Opening the window applied and
//   saved one step less each time, down to silence. V1: the three volume sliders add 1 to the slider value.
static class VolumeSliders
{
    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(UISettingsSystem), "SliderValueChanged");
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(VolumeSliders), nameof(Before)));
    }

    static void Before(ref int value, int sliderId)
    {
        if (sliderId >= SettingsSliderNStepsItemVo.SETTINGS_SLIDER_N_STEPS_ID_SOUND_EFFECTS_VOLUME
            && sliderId <= SettingsSliderNStepsItemVo.SETTINGS_SLIDER_N_STEPS_ID_BOARDCOMPUTER_VOLUME)
            value += 1;
    }
}

// Settings > Reset never reached the server (CANLI_TEST N12): the confirmation (<ResetBtnOnClick>b__0) queues ResetSettingsRequest
//   (KeyboardComponent.Reset) and the logout window's state, then ChangeToInitScene disposes the session in the same frame and the queued
//   messages are dropped; the next login brought the old settings back. R1: the first call runs only KeyboardComponent.Reset and the
//   confirmation runs again half a second later (SettingsResetWatcher), after the request has been sent. Client 1.1.121: the confirmation
//   takes the scene from Game.Scene and captures nothing, so it moved from <>c__DisplayClass27_0.<ResetBtnOnClick>b__0 to the static
//   lambda <>c.<ResetBtnOnClick>b__27_0 (same calls).
static class SettingsReset
{
    static MethodInfo target;
    static object Pending;
    internal static float At = -1f;
    static bool go;

    internal static void Apply(Harmony h)
    {
        // One plugin ships for both clients. Neither confirmation method exists in both interop assemblies.
        const BindingFlags nested = BindingFlags.Public | BindingFlags.NonPublic;
        target = typeof(UISettingsSystem).GetNestedType("__c", nested)?.GetMethod("_ResetBtnOnClick_b__27_0", Type.EmptyTypes)
            ?? typeof(UISettingsSystem).GetNestedType("__c__DisplayClass27_0", nested)?.GetMethod("_ResetBtnOnClick_b__0", Type.EmptyTypes);
        Plugin.Find(target);
        h.Patch(target, prefix: new HarmonyMethod(typeof(SettingsReset), nameof(Before)));
    }

    static bool Before(object __instance)
    {
        if (go)
        {
            go = false;
            return true;
        }
        if (At >= 0f)
            return false;
        KeyboardComponent.Reset();
        Pending = __instance;
        At = Time.realtimeSinceStartup + 0.5f;
        return false;
    }

    internal static void Run()
    {
        At = -1f;
        var pending = Pending;
        Pending = null;
        go = true;
        try
        {
            target.Invoke(pending, null);
        }
        finally
        {
            go = false;
        }
    }
}

public class SettingsResetWatcher : MonoBehaviour
{
    public SettingsResetWatcher(IntPtr p) : base(p) { }

    void Update()
    {
        if (SettingsReset.At >= 0f && Time.realtimeSinceStartup >= SettingsReset.At)
            SettingsReset.Run();
    }
}

// Engine trail streak (player report 2026-11-03): ship models come from an object pool (AAObjectPoolComponentSystem) and keep the position
//   they were released at; their TrailRenderer is cleared only in EnableClearTrail.OnEnable, before AfterUnitCreateCreateUnitView.RunAsync
//   moves the model to the new ship (ShipComponent.set_RealPosition). A ship that appeared drew one long trail from where the last ship of the
//   same model had left (bots log out at their station and jump at portals: a line towards the base or a portal; reproduced live by
//   removing a Piranha on the left of the screen and creating another one on the right). T1: after ResetShipTrail (the end of the
//   creation, after the move) the ship's trails are cleared.
static class ShipTrail
{
    internal static void Apply(Harmony h)
    {
        MethodBase target = AccessTools.Method(typeof(ShipComponentSystem), nameof(ShipComponentSystem.ResetShipTrail));
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(ShipTrail), nameof(After)));
    }

    static void After(ShipComponent self)
    {
        var go = self?.GameObject;
        if (go == null)
            return;
        foreach (var trail in go.GetComponentsInChildren<TrailRenderer>(true))
            trail.Clear();
    }
}

// Pilot points past 50 (fork; the server's skill_points_max setting): UIPilotSheetSystem.SatisfyExchange greys the Exchange button once the
// pilot has 50 points (SkillTreeData.GetUserResearchPointCount, the points spent, + the unspent ones < 50: a constant in the client, user
// report 2026-11-23). The server decides the cap (skill_tree.Abilities.required: -1 at its cap, a conversion past it fails), so while
// SatisfyExchange runs GetUserResearchPointCount answers a very low count and only the log disks decide. Elsewhere (the "50 of 50" line)
// nothing changes.
static class ResearchPoints
{
    static bool inExchange;

    internal static void Apply(Harmony h)
    {
        MethodBase exchange = AccessTools.Method(typeof(UIPilotSheetSystem), nameof(UIPilotSheetSystem.SatisfyExchange)),
            count = AccessTools.Method(typeof(SkillTreeData), nameof(SkillTreeData.GetUserResearchPointCount));
        Plugin.Find(exchange, count);
        h.Patch(exchange, prefix: new HarmonyMethod(typeof(ResearchPoints), nameof(Before)),
            finalizer: new HarmonyMethod(typeof(ResearchPoints), nameof(After)));
        h.Patch(count, postfix: new HarmonyMethod(typeof(ResearchPoints), nameof(Count)));
    }

    static void Before() => inExchange = true;

    static Exception After(Exception __exception)
    {
        inExchange = false;
        return __exception;
    }

    static void Count(ref int __result)
    {
        if (inExchange)
            __result = -1000000;
    }
}
