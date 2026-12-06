// Clan Battle Station modules as targets (user report 2026-11-27 on a bot clan's station on 4-1: "не вижу сколько осталось прочки и не
// могу атаковать кнопкой ктрл"). A station's hub and satellites are map assets (BuildUnit, EnumUnitType.Build), not ships:
//   * Ctrl: KeyBoardExecuteEvent.ActivateLaser only attacks a ship target; an asset is attacked by a double click
//     (Opera2DComponentSystem.ExecuteAttackMapAsset: a second click within 500 ms publishes UnitEventType.AttackMapAsset, whose handler
//     sends the attack). With a selected asset (UnitHelper.Target, set by UnitSelectUnit.BuildSelect) Ctrl now takes that path: the
//     double-click clock is set to now and the asset attack runs at once.
//   * the bars: BuildSelect locks the asset's UnitDataComponent (SetLock) but never shows its info, so the HP / shield bars a selected ship
//     has (UnitDataComponentSystem.RefreshBars from the numerics 10011/10021 HP, 10051/10061 shield, which the server's AssetInfoCommand
//     and AttackHitAssetCommand fill) stayed hidden. A locked asset now shows them and they are refreshed while it is the target.
//     Live check 2026-11-27: UpdateInfoVisible only turns on the label object (Obj); the bars' own object (HealthInfoDisplay) stayed off
//     for a station, so it is switched on here while the station is the target and off again when another target is chosen.
using System;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

public class AssetTarget : MonoBehaviour
{
    public AssetTarget(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    static int said;
    float next;

    internal static void Apply(Harmony h)
    {
        var ctrl = AccessTools.Method(typeof(KeyBoardExecuteEvent), nameof(KeyBoardExecuteEvent.ActivateLaser));
        var lockIt = AccessTools.Method(typeof(UnitDataComponentSystem), nameof(UnitDataComponentSystem.SetLock));
        Plugin.Find(ctrl, lockIt);
        h.Patch(ctrl, prefix: new HarmonyMethod(typeof(AssetTarget), nameof(Ctrl)));
        h.Patch(lockIt, postfix: new HarmonyMethod(typeof(AssetTarget), nameof(Locked)));
    }

    // the selected map asset (a Clan Battle Station module) or null; not a station of a map left behind (live 2026-11-27: after the map
    // was loaded again the client still held the old, disposed station as its target, and its GameObject getter threw)
    static IMapUnit Asset()
    {
        var t = UnitHelper.Target;
        if (t == null || t.GetUnitType() != EnumUnitType.Build)
            return null;
        try
        {
            var bu = t.TryCast<BuildUnit>();
            return bu != null && bu.GameObject != null ? t : null;
        }
        catch (Exception)
        {
            return null;
        }
    }

    static UnitDataComponent DataOf(IMapUnit t)
    {
        var bu = t?.TryCast<BuildUnit>();
        return bu != null ? bu.GetComponent<UnitDataComponent>() : null;
    }

    static bool Ctrl()
    {
        try
        {
            var t = Asset();
            if (t == null)
                return true;                                    // a ship or nothing: the client's own Ctrl
            var opera = OperaManagerHelper.GetOperaComponent2D();
            if (opera == null)
                return true;
            Opera2DComponentSystem._lastDoubleClickTime = TimeHelper.ClientNow();
            Opera2DComponentSystem.ExecuteAttackMapAsset(opera, t);
            if (said++ < 3)
                Log?.LogInfo($"asset target: Ctrl attacks map asset {t.GetUnitId()}");
            return false;
        }
        catch (Exception e)
        {
            Log?.LogWarning("asset target: Ctrl: " + e.Message);
            return true;
        }
    }

    static int lockSaid;

    static void Locked(UnitDataComponent __0, bool __1)
    {
        try
        {
            var t = Asset();
            var d = DataOf(t);
            if (t != null && lockSaid++ < 5)
                Log?.LogInfo($"asset target: lock {__1} on an info component; the selected asset {t.GetUnitId()} has {(d == null ? "no info component" : d.Pointer == __0?.Pointer ? "this one" : "another one")}");
            if (d == null || __0 == null || d.Pointer != __0.Pointer)
                return;
            UnitDataComponentSystem.UpdateInfoVisible(__0, __1);
            Bars(__0, __1);
            if (__1)
            {
                UnitDataComponentSystem.RefreshBars(__0);
                shown = __0;
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("asset target: bars: " + e.Message);
        }
    }

    static UnitDataComponent shown;                 // the station whose bars are on

    static void Bars(UnitDataComponent d, bool on)
    {
        var hi = d?.HealthInfoDisplay;
        if (hi != null && hi.activeSelf != on)
            hi.SetActive(on);
    }

    // the bars follow the hits (AttackHitAssetCommand sets the numerics without redrawing them) and go off with another target
    void Update()
    {
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.25f;
        try
        {
            var d = DataOf(Asset());
            if (shown != null && (d == null || d.Pointer != shown.Pointer))
            {
                try
                {
                    Bars(shown, false);
                }
                catch (Exception)
                {
                }
                shown = null;
            }
            if (d != null)
            {
                Bars(d, true);
                UnitDataComponentSystem.RefreshBars(d);
                shown = d;
            }
        }
        catch (Exception)
        {
        }
    }
}
