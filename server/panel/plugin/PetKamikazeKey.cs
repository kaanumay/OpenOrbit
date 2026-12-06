// P.E.T. kamikaze key (player request 2026-11-28: "It would be awesome to be able to have a hotkey to put the p.e.t. in kamikaze."): the key
// chosen on the panel (Interface > P.E.T. kamikaze key: off, K, G, B, N, V, M, T, F; F by default since the user's "Добавь камикадзе на клавишу
// F", K before) sends the server what the P.E.T. window's Kamikaze button sends, PetGearActivationRequest {KAMIKAZE}: the P.E.T. switches to its
// G-KK1 gear and flies at the nearest enemy (the server's own rules: the gear fitted, not on the starter maps, not while cooling down: pet.py;
// a P.E.T. in the hangar is launched first). Not while a text field such as the chat has the focus, not with Ctrl / Shift / Alt.
// F is the client's own key for the performance monitor (key binding PERFORMANCE_MONITORING -> command "toggleDebugView" -> Init.UpdateDebugInfo,
// the Graphy FPS overlay; nothing else calls it): while F is the kamikaze key the server gives the client the monitor on G instead
// (player_profile.client_key_bindings), and whichever key is the kamikaze key never toggles the monitor here. K, G, B, N, V, M, T are free.
using System;
using DarkOrbit;
using HarmonyLib;
using net.bigpoint.darkorbit.com.module;
using UnityEngine;

namespace OpenOrbit;

public class PetKamikazeKey : MonoBehaviour
{
    public PetKamikazeKey(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    internal const int DEFAULT = 8;           // F
    static readonly KeyCode[] KEYS = { KeyCode.None, KeyCode.K, KeyCode.G, KeyCode.B, KeyCode.N, KeyCode.V, KeyCode.M, KeyCode.T, KeyCode.F };
    static int sent, kept;
    internal static bool ForceF;              // LiveCheck's "kamif" part: as if F were held

    internal static int Choice() => PanelSettings.Level("pet_kamikaze_key", DEFAULT);

    internal static void Apply(Harmony h)
    {
        var debug = AccessTools.Method(typeof(Init), nameof(Init.UpdateDebugInfo));
        if (debug == null)
            throw new MissingMethodException("Init.UpdateDebugInfo");
        h.Patch(debug, prefix: new HarmonyMethod(typeof(PetKamikazeKey), nameof(DebugView)));
    }

    // false: the performance monitor is not toggled, the key held is the kamikaze key (F by default; the server then sends the client the
    // monitor on G: player_profile.client_key_bindings, user 2026-11-28 "На клавишу G ставь фпс")
    static bool DebugView()
    {
        try
        {
            int c = Choice();
            if (c > 0 && c < KEYS.Length && (Input.GetKey(KEYS[c]) || ForceF))
            {
                if (kept++ < 3)
                    Log?.LogInfo($"kamikaze key: {KEYS[c]} kept from the performance monitor");
                return false;
            }
        }
        catch (Exception)
        {
        }
        return true;
    }

    void Update()
    {
        try
        {
            int i = Choice();
            if (i <= 0 || i >= KEYS.Length || !Input.GetKeyDown(KEYS[i]) || Zoom.Typing())
                return;
            if (Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl) || Input.GetKey(KeyCode.LeftShift)
                || Input.GetKey(KeyCode.RightShift) || Input.GetKey(KeyCode.LeftAlt) || Input.GetKey(KeyCode.RightAlt))
                return;
            Send();
        }
        catch (Exception e)
        {
            Log?.LogWarning("kamikaze key: " + e.Message);
        }
    }

    // LiveCheck
    internal static string Report()
    {
        int c = Choice();
        return $"key {(c > 0 && c < KEYS.Length ? KEYS[c].ToString() : "off")}, requests sent {sent}, kept from the monitor {kept}";
    }

    internal static void Send()
    {
        var zone = Game.ZoneScene;
        if (zone == null)
            return;
        var request = new PetGearActivationRequest(new PetGearTypeModule(PetGearTypeModule.PetGearType.KAMIKAZE), 0);
        NetConnectionHelper.SendMessage(zone, request.Cast<net.bigpoint.com.module.IModule>());
        if (sent++ < 5)
            Log?.LogInfo("kamikaze key: PetGearActivationRequest KAMIKAZE sent");
    }
}
