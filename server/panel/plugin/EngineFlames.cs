// Engine flames of a ship that stands still (3D ships; player report: the engines burn while the ship does not move). Read from the
// disassembly of 1.1.121: MoveComponentSystem.ApplyMovementVisualState is told when a unit starts and stops, but on the 3D model it only
// switches ShipAsset.the19thEngine and the idle/move animation. The ordinary flames (ShipAsset.engines, speedEngines) only follow the
// display setting (ShipAsset.RefreshEngineVisibility: Settings.ShowShipEngines, FPSOptimizer), so they burn all the time.
// The 2D ships do it right (Engine2DComponentSystem.PlayEngine) and are not touched.
//   T1: SetEngineVisible / SetSpeedEngineVisible (the only switches of the flames; the client calls them again at any time) do not turn on
//       the flames of a ship that stands still. Off stays off: the display setting and the low-FPS mode work as before.
//   T2: ApplyMovementVisualState starts the flames at once and stops them HideDelay seconds after the ship stopped (Tick).
//   T3: ResetShipTrail (the end of a ship's creation): a ship that appears standing still starts without flames.
// Models come from an object pool that the hangar preview shares: an entry only counts while its ship still has that model.
using System;
using System.Collections.Generic;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class EngineFlames
{
    // Steering by hand stops and restarts the movement on almost every frame (see EngineSound): without a delay the flames would flicker.
    // 0.3 s is also the time a player ship's trail takes to fade (ResetShipTrail -> SetTrailTime), which hangs on the same objects.
    const float HideDelay = 0.3f;
    const float CleanSeconds = 10f;

    class Entry
    {
        public ShipAsset Asset;
        public ShipComponent Ship;
        public GameObject Model;
        public float HideAt;        // realtimeSinceStartup; PositiveInfinity while the ship moves
        public bool Hidden;

        public bool Current => Asset != null && Model != null && !Ship.IsDisposed && Ship.ShipGo == Model;
    }

    internal static BepInEx.Logging.ManualLogSource Log;
    static readonly Dictionary<int, Entry> ships = new();        // by the ShipAsset's instance id
    static readonly List<int> gone = new();
    static float nextClean;
    static bool stopped;            // after an error, for this session: the client's own behaviour

    internal static void Apply(Harmony h)
    {
        var engines = AccessTools.DeclaredMethod(typeof(ShipAsset), nameof(ShipAsset.SetEngineVisible));
        var speed = AccessTools.DeclaredMethod(typeof(ShipAsset), nameof(ShipAsset.SetSpeedEngineVisible));
        var visual = AccessTools.DeclaredMethod(typeof(MoveComponentSystem), nameof(MoveComponentSystem.ApplyMovementVisualState));
        var created = AccessTools.DeclaredMethod(typeof(ShipComponentSystem), nameof(ShipComponentSystem.ResetShipTrail));
        Plugin.Find(engines, speed, visual, created);
        h.Patch(engines, prefix: new HarmonyMethod(typeof(EngineFlames), nameof(BeforeVisible)));
        h.Patch(speed, prefix: new HarmonyMethod(typeof(EngineFlames), nameof(BeforeVisible)));
        h.Patch(visual, postfix: new HarmonyMethod(typeof(EngineFlames), nameof(Moved)));
        h.Patch(created, postfix: new HarmonyMethod(typeof(EngineFlames), nameof(Created)));
    }

    static void BeforeVisible(ShipAsset __instance, ref bool __0)
    {
        if (!__0 || stopped)
            return;
        try
        {
            if (ships.TryGetValue(__instance.GetInstanceID(), out var e) && Time.realtimeSinceStartup >= e.HideAt && e.Current)
            {
                __0 = false;
                e.Hidden = true;
            }
        }
        catch (Exception x)
        {
            Stop(x);
        }
    }

    static void Moved(Unit __1, ShipComponent __2, bool __3)
    {
        if (stopped)
            return;
        try
        {
            Set(__1, __2, __3, HideDelay);
        }
        catch (Exception x)
        {
            Stop(x);
        }
    }

    static void Created(ShipComponent self)
    {
        if (stopped || self == null)
            return;
        try
        {
            var unit = self.GetParent<Unit>();
            Set(unit, self, unit?.GetComponent<MoveComponent>()?.IsMoving?.Value == true, 0f);
        }
        catch (Exception x)
        {
            Stop(x);
        }
    }

    static void Set(Unit unit, ShipComponent ship, bool moving, float delay)
    {
        if (unit == null || ship == null || unit.IsDisposed || ship.IsDisposed || !unit.IsShip())
            return;
        var model = ship.ShipGo;
        var asset = model == null ? null : model.GetComponent<ShipAsset>();
        if (asset == null)              // a 2D ship
            return;
        int id = asset.GetInstanceID();
        if (!ships.TryGetValue(id, out var e) || e.Ship.Pointer != ship.Pointer || !e.Current)
            ships[id] = e = new Entry { Asset = asset, Ship = ship, Model = model, HideAt = float.PositiveInfinity };
        if (moving)
        {
            e.HideAt = float.PositiveInfinity;
            if (e.Hidden)
            {
                e.Hidden = false;
                asset.RefreshEngineVisibility();
            }
        }
        else if (float.IsPositiveInfinity(e.HideAt))        // a ship that already stands still is reported again: keep its time
        {
            e.HideAt = Time.realtimeSinceStartup + delay;
            if (delay <= 0f)
                Hide(e);
        }
    }

    static void Hide(Entry e)
    {
        e.Hidden = true;
        e.Asset.RefreshEngineVisibility();          // -> SetEngineVisible -> BeforeVisible
    }

    // Every frame (EngineFlameLoop): the ships whose delay is over
    internal static void Tick(float now)
    {
        if (stopped || ships.Count == 0)
            return;
        try
        {
            bool clean = now >= nextClean;
            if (clean)
                nextClean = now + CleanSeconds;
            foreach (var (id, e) in ships)
            {
                bool due = !e.Hidden && now >= e.HideAt;
                if (!due && !clean)
                    continue;
                if (!e.Current)
                    gone.Add(id);
                else if (due)
                    Hide(e);
            }
            foreach (int id in gone)
                ships.Remove(id);
            gone.Clear();
        }
        catch (Exception x)
        {
            Stop(x);
        }
    }

    static void Stop(Exception x)
    {
        stopped = true;
        Log.LogError("engine flames stopped for this session: " + x);
        foreach (var e in ships.Values)
        {
            try
            {
                if (e.Hidden && e.Current)
                    e.Asset.RefreshEngineVisibility();      // stopped: the flames come back
            }
            catch (Exception)
            {
                // that ship's model is gone
            }
        }
    }
}

// Calls EngineFlames.Tick every frame.
public class EngineFlameLoop : MonoBehaviour
{
    public EngineFlameLoop(IntPtr p) : base(p) { }

    void Update() => EngineFlames.Tick(Time.realtimeSinceStartup);
}
