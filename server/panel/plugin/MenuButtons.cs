// The menu buttons at the top of the game screen, when the server hides or shows one (settings.hidden_buttons, event windows, Urgent Missions).
// The client builds the icons only at login and when a map loads (UIMainCenterNewSystem.ShowMenuList), and only those that are visible then:
//   - a button hidden since login has no icon (MenuItemDic), so its window cannot be opened from anywhere else either: the minimap's
//     "Star system" button, a link in another window (OpenWindow: KeyNotFoundException);
//   - with no visible button in the top row the bar has no list for it (FeatureBar._itemList): building the menu stops with a
//     KeyNotFoundException and the whole menu is gone, Settings and Log out included;
//   - a WindowItemCommand during play changes the item's data, its icon only at the next map.
// M1 ShowMenuList: first every button that has a window gets its icon, in the layout's order; the method itself hides the invisible ones.
// M2 InitWindows: closes the hidden buttons' windows (every map load) but leaves them marked as open, and the next click would only clear the
//    mark: the mark is cleared first.
// M3 WindowItemCommandHandler: a changed visibility rebuilds the menu at once. A window the server opens on purpose for a hidden button
//    (visible false, maximized true: the Advanced Jump CPU's space map) opens; the original closes it.
using System;
using System.Collections.Generic;
using BepInEx.Logging;
using DarkOrbit;
using HarmonyLib;
using net.bigpoint.darkorbit.com.module;

namespace OpenOrbit;

static class MenuButtons
{
    internal static ManualLogSource Log;

    internal static void Apply(Harmony h)
    {
        var menu = AccessTools.DeclaredMethod(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.ShowMenuList));
        var windows = AccessTools.DeclaredMethod(typeof(UIMainCenterNewSystem), nameof(UIMainCenterNewSystem.InitWindows));
        var item = AccessTools.DeclaredMethod(typeof(WindowItemCommandHandler), nameof(WindowItemCommandHandler.Handle));
        Plugin.Find(menu, windows, item);
        h.Patch(menu, prefix: new HarmonyMethod(typeof(MenuButtons), nameof(CreateIcons)));
        h.Patch(windows, prefix: new HarmonyMethod(typeof(MenuButtons), nameof(ClearMarks)));
        h.Patch(item, prefix: new HarmonyMethod(typeof(MenuButtons), nameof(BeforeItem)), postfix: new HarmonyMethod(typeof(MenuButtons), nameof(AfterItem)));
    }

    // A copy: creating an icon must not run while the client's dictionary is being read
    static List<FeatureItemVo> Items()
    {
        var items = new List<FeatureItemVo>();
        foreach (var kv in Game.Scene.GetComponent<FeatureMenuComponent>().FeatureItemVoDic)
            if (kv.Value != null && kv.Value.FeatureWindowVo != null)
                items.Add(kv.Value);
        return items;
    }

    static void CreateIcons(UIMainCenterNew __0)
    {
        try
        {
            foreach (var item in Items())
            {
                if (__0.MenuItemDic.ContainsKey(item.ItemID) || !__0.WindowDic.ContainsKey(item.FeatureWindowVo.WindowType))
                    continue;
                if (item.BarID == "gameFeaturesBar" || item.BarID == "gameNewFeatureBar")
                    UIMainCenterNewSystem.CreateMenuItem(__0, __0.TopLeftBar, item);
                else if (item.BarID == "genericFeaturesBar")
                    UIMainCenterNewSystem.CreateMenuItem(__0, __0.TopRightBar, item);
            }
        }
        catch (Exception e)
        {
            Log?.LogError("menu buttons (icons): " + e);
        }
    }

    static void ClearMarks()
    {
        try
        {
            foreach (var item in Items())
                if (!item.Visible)
                    item.FeatureWindowVo.Maximized = false;
        }
        catch (Exception e)
        {
            Log?.LogError("menu buttons (windows): " + e);
        }
    }

    static UIMainCenterNew Center => Game.ZoneScene?.GetComponent<UIComponent>()?.GetWindowLogic<UIMainCenterNew>(false);

    static bool BeforeItem(WindowItemCommand __0, out bool __state)
    {
        __state = false;
        try
        {
            var item = FeatureMenuHelper.GetFeatureItemById(__0.itemId);
            __state = item != null && item.Visible != __0.visible;
            var center = Center;
            if (__0.visible || !__0.maximized || item?.FeatureWindowVo == null || center == null || !center.MenuItemDic.ContainsKey(item.ItemID))
                return true;
            FeatureMenuHelper.UpdateFeatureItemVo(__0);
            UIMainCenterNewSystem.OpenWindow(center, item, null, true);
            return false;
        }
        catch (Exception e)
        {
            Log?.LogError("menu buttons (" + __0.itemId + "): " + e);
            return true;
        }
    }

    static void AfterItem(WindowItemCommand __0, bool __state)
    {
        if (!__state)
            return;
        try
        {
            var center = Center;
            if (center != null && center.MenuItemDic.Count > 0)
                UIMainCenterNewSystem.ShowMenuList(center);
        }
        catch (Exception e)
        {
            Log?.LogError("menu buttons (" + __0.itemId + "): " + e);
        }
    }
}
