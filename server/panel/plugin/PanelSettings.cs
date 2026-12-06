// The save's panel settings that the plugin's own features follow (2026-11-28: the P.E.T. kamikaze key, the EMP / Smart Bomb / Insta-Shield
// effect style). PLAY writes the save's settings file path to BepInEx/openorbit/settings_path.txt (VacuumKeys writes "box_vacuum" there);
// the file is read again when it changes, looked at no more than once a second, so a change on the panel applies in the running game.
using System;
using System.IO;
using System.Text;
using System.Text.Json.Nodes;
using BepInEx;
using UnityEngine;

namespace OpenOrbit;

static class PanelSettings
{
    static string file;
    static DateTime stamp = DateTime.MinValue;
    static float next;
    static JsonObject data;

    static JsonObject Data()
    {
        if (Time.unscaledTime < next)
            return data;
        next = Time.unscaledTime + 1f;
        try
        {
            string pointer = Path.Combine(Paths.BepInExRootPath, "openorbit", "settings_path.txt");
            if (File.Exists(pointer))
                file = File.ReadAllText(pointer, Encoding.UTF8).Trim();
            if (string.IsNullOrEmpty(file) || !File.Exists(file))
                return data;
            var ts = File.GetLastWriteTimeUtc(file);
            if (ts != stamp)
            {
                stamp = ts;
                data = JsonNode.Parse(File.ReadAllText(file, Encoding.UTF8)) as JsonObject;
            }
        }
        catch (Exception)
        {
        }
        return data;
    }

    // a 'level' setting (the index of its option) or def
    internal static int Level(string key, int def)
    {
        var d = Data();
        if (d != null && d[key] is JsonValue v)
        {
            if (v.TryGetValue(out int i))
                return i;
            if (v.TryGetValue(out double x))
                return (int)x;
        }
        return def;
    }

    internal static bool Flag(string key, bool def)
    {
        var d = Data();
        return d != null && d[key] is JsonValue v && v.TryGetValue(out bool b) ? b : def;
    }
}
