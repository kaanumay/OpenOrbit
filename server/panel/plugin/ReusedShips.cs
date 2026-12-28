// Aliens that could not be selected after a P.E.T. was destroyed (player report: Cubikon with Kamikaze, one Kristallin takes clicks, the other does not).
// The client keeps the root object of every ship that leaves in one pool (ShipBase_2D / ShipBase_3D) and gives it to the next ship of any kind, with the
// old owner's marker (PetObject, NPCObject, PlayerObject) still on it; AfterUnitCreateCreateUnitView only adds the new one. GetComponent returns the
// first, so an alien on a P.E.T.'s old root passes for a P.E.T.: the 2D click (Opera2DComponentSystem.GetMouseLeftButtonDown) takes aliens and players
// only and does nothing, and the attack cursor is missing in 2D and 3D. The old markers go when the root is handed out, before the client adds its own.
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class ReusedShips
{
    public static void Apply(Harmony h)
    {
        var root = AccessTools.DeclaredMethod(typeof(AfterUnitCreateCreateUnitView), nameof(AfterUnitCreateCreateUnitView.InstantiateShipRoot));
        Plugin.Find(root);
        h.Patch(root, postfix: new HarmonyMethod(typeof(ReusedShips), nameof(Clean)));
    }

    static void Clean(GameObject __result)
    {
        if (__result == null)
            return;
        for (int i = 0; i < 8; i++)                        // one marker of each kind at most (7 kinds); bounded, so a marker that stays cannot hang the client
        {
            var old = __result.GetComponent<UnitObject>();
            if (old == null)
                return;
            UnityEngine.Object.DestroyImmediate(old);      // at once: a plain Destroy leaves it until the end of the frame, after the client's check
        }
    }
}
