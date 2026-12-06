// Bonus box vacuum keys (user request 2026-11-12): Z turns the vacuum on, X turns it off. The vacuum itself runs on the game server
// (world.vacuum_tick: bonus boxes within the radius are collected by themselves); the switch is the save's panel setting "box_vacuum".
// On PLAY the panel writes the save's settings file path to BepInEx/openorbit/settings_path.txt; the key sets "box_vacuum" in that JSON
// (written atomically) and the server picks the change up within a second and shows an on-screen message. Not while a text field such as the
// chat has the focus.
using System;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using BepInEx;
using UnityEngine;

namespace OpenOrbit;

public class VacuumKeys : MonoBehaviour
{
    public VacuumKeys(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;

    void Update()
    {
        try
        {
            bool on = Input.GetKeyDown(KeyCode.Z), off = Input.GetKeyDown(KeyCode.X);
            if (!(on || off) || Zoom.Typing())
                return;
            if (GmHotkey.CtrlShift() || Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl))
                return;                                          // Ctrl(+Shift)+Z: the GM console's keys, not the vacuum
            Set(on);
        }
        catch (Exception e)
        {
            Log?.LogWarning("vacuum keys: " + e.Message);
        }
    }

    static void Set(bool on)
    {
        string pointer = Path.Combine(Paths.BepInExRootPath, "openorbit", "settings_path.txt");
        if (!File.Exists(pointer))
        {
            Log?.LogWarning("vacuum: settings_path.txt is missing (start the game from the panel)");
            return;
        }
        string path = File.ReadAllText(pointer, Encoding.UTF8).Trim();
        JsonObject d = null;
        if (File.Exists(path))
            d = JsonNode.Parse(File.ReadAllText(path, Encoding.UTF8)) as JsonObject;
        d ??= new JsonObject();
        if (d["box_vacuum"] is JsonValue v && v.TryGetValue(out bool cur) && cur == on)
            return;                                              // already so
        d["box_vacuum"] = on;
        string tmp = path + ".plugin.tmp";
        File.WriteAllText(tmp, d.ToJsonString(new JsonSerializerOptions { WriteIndented = true }), new UTF8Encoding(false));
        File.Move(tmp, path, true);
        Log?.LogInfo("vacuum: " + (on ? "on" : "off") + " (" + path + ")");
    }
}
