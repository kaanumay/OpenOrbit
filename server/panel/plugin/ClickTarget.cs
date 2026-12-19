// Clicking a unit among overlapping ones (player report 2026-12-19). The client takes the first collider along the click ray
// (OperaComponentSystem.Update in 3D, Opera2DComponentSystem.GetMouseLeftButtonDown in 2D); game.xml's clickPriority is read but never used.
// A Battleray (click radius 100) hides its Interceptors (30), and the player's own P.E.T. beside the ship takes clicks meant for aliens.
// On the frame of a click the colliders that should lose are switched off while the client looks for its target:
//   - the player's own P.E.T. loses to any other unit or box; another player's P.E.T. loses to ships;
//   - among ships the smallest click radius wins.
// A unit that is alone under the cursor is selected as before, the own P.E.T. too. The order against boxes and station modules is the client's.
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class ClickTarget
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly List<Collider> off = new();
    static readonly List<Collider2D> off2D = new();
    static bool stopped;                                   // after an error, for this session only: the client's own choice

    public static void Apply(Harmony h)
    {
        var click = AccessTools.DeclaredMethod(typeof(OperaComponentSystem), nameof(OperaComponentSystem.Update));
        var click2D = AccessTools.DeclaredMethod(typeof(Opera2DComponentSystem), nameof(Opera2DComponentSystem.GetMouseLeftButtonDown));
        Plugin.Find(click, click2D);
        h.Patch(click, prefix: new HarmonyMethod(typeof(ClickTarget), nameof(Before)), postfix: new HarmonyMethod(typeof(ClickTarget), nameof(Restore)));
        h.Patch(click2D, prefix: new HarmonyMethod(typeof(ClickTarget), nameof(Before2D)), postfix: new HarmonyMethod(typeof(ClickTarget), nameof(Restore)));
    }

    static void Before()
    {
        Restore();                                         // left over if the client threw during the last click
        if (stopped || !Input.GetMouseButtonDown(0) || MapInfo.Camera == null)
            return;
        try
        {
            var hits = new List<(UnitObject, float, Action)>();
            foreach (var hit in Physics.RaycastAll(MapInfo.Camera.ScreenPointToRay(Input.mousePosition), float.MaxValue))
            {
                var c = hit.collider;
                hits.Add((c.gameObject.GetComponentInParent<UnitObject>(), hit.distance, () => { c.enabled = false; off.Add(c); }));
            }
            Choose(hits);
        }
        catch (Exception e)
        {
            Stop(e);
        }
    }

    static void Before2D()
    {
        Restore();
        if (stopped || MapInfo.Camera == null)
            return;
        try
        {
            var p = MapInfo.Camera.ScreenToWorldPoint(Input.mousePosition);
            var hits = new List<(UnitObject, float, Action)>();
            foreach (var hit in Physics2D.RaycastAll(new Vector2(p.x, p.y), Vector2.down, 100f))
            {
                var c = hit.collider;
                hits.Add((c.gameObject.GetComponentInParent<UnitObject>(), hit.distance, () => { c.enabled = false; off2D.Add(c); }));
            }
            Choose(hits);
        }
        catch (Exception e)
        {
            Stop(e);
        }
    }

    static void Choose(List<(UnitObject unit, float distance, Action disable)> hits)
    {
        hits.RemoveAll(x => x.unit == null);
        if (hits.Count < 2)
            return;
        hits.Sort((a, b) => a.distance.CompareTo(b.distance));
        var units = Game.ZoneScene.GetComponent<UnitComponent>();
        var rows = new List<(int rank, int radius, Action disable)>();
        foreach (var (o, _, disable) in hits)
        {
            var u = units.Get(o.GetComponent<UnitInfoBind>().unitId);
            int rank = u == null || !u.IsShip() ? -1 : !u.IsPet() ? 0
                : u.GetComponent<InfoComponent>().UnitInfo.TryCast<PetInfo>()?.OwnerID == Hero.UserId ? 2 : 1;
            rows.Add((rank, rank < 0 ? 0 : u.Config.ClickRadius, disable));
        }
        int best = rows.FindIndex(r => r.rank != 2);       // what the client would take without the own P.E.T.
        if (best < 0)
            return;
        if (rows[best].rank >= 0)
            for (int i = best + 1; i < rows.Count; i++)
                if (rows[i].rank >= 0 && (rows[i].rank, rows[i].radius).CompareTo((rows[best].rank, rows[best].radius)) < 0)
                    best = i;
        for (int i = 0; i < best; i++)
            rows[i].disable();
    }

    static void Restore()
    {
        foreach (var c in off)
            if (c != null)
                c.enabled = true;
        foreach (var c in off2D)
            if (c != null)
                c.enabled = true;
        off.Clear();
        off2D.Clear();
    }

    static void Stop(Exception e)
    {
        Restore();
        stopped = true;
        Log.LogError("click target: " + e);
    }
}
