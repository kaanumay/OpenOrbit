// Quests that cannot be accepted yet are grey in the Mission Control list (player report 2026-12-24: with the "unavailable" filter on, quests
// waiting for a previous quest looked the same as the ones that can be accepted; only a missing level was visible, as "Level N").
// The server sends the right state (QuestAcceptabilityStatusModule 0 and the missing requirements). The client works out the title's color too:
// QuestListItem.SetQuestActive writes QuestListHtmLtitle in white if the quest can be accepted or is in progress and in grey (#9b9b9b) if not, and the
// "Level N" line only for a missing level. But UIMissionSystem.OnGetItemByIndex, which fills a row, shows the plain QuestTitle, so the grey is lost.
// SetToggleItem then colors the titles by selection only: the selected row yellow, all the others white.
//   The two postfixes give the rows that are not selected the client's own grey or white. The list reuses its rows while scrolling, so white is
//   written as well. The selected row keeps the client's yellow.
using System.Reflection;
using DarkOrbit;
using HarmonyLib;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace OpenOrbit;

static class QuestListColors
{
    static readonly Color32 Grey = new(0x9b, 0x9b, 0x9b, 0xff);       // SetQuestActive's <#9b9b9b>

    internal static void Apply(Harmony h)
    {
        MethodBase fill = AccessTools.Method(typeof(UIMissionSystem), nameof(UIMissionSystem.OnGetItemByIndex));
        MethodBase select = AccessTools.Method(typeof(UIMissionSystem), nameof(UIMissionSystem.SetToggleItem));
        Plugin.Find(fill, select);
        h.Patch(fill, postfix: new HarmonyMethod(typeof(QuestListColors), nameof(Filled)));
        h.Patch(select, postfix: new HarmonyMethod(typeof(QuestListColors), nameof(Selected)));
    }

    // OnGetItemByIndex(window, list, index): the row's own ItemIndex is set only after this returns
    static void Filled(UIMission __0, int __2, LoopListViewItem __result) => Paint(__0, __result, __2);

    static void Selected(UIMission __0)
    {
        var scroll = __0?.View?.ScrollViewListScrollRect;
        var list = scroll == null ? null : scroll.GetComponent<LoopListView>();
        var rows = list == null ? null : list.ItemList;
        for (int i = 0; rows != null && i < rows.Count; i++)
            Paint(__0, rows[i], rows[i] == null ? -1 : rows[i].ItemIndex);
    }

    static void Paint(UIMission window, LoopListViewItem row, int index)
    {
        var quests = window?.QuestListItems;
        if (row == null || quests == null || index < 0 || index >= quests.Count)
            return;
        var toggle = row.GetComponent<Toggle>();
        var title = row.transform.GetChild(1).GetChild(0).GetComponent<TMP_Text>();
        if (toggle == null || title == null || toggle.isOn)
            return;
        var quest = quests[index];
        title.color = quest.Acceptable || quest.GetQuestActive() ? Color.white : (Color)Grey;
    }
}
