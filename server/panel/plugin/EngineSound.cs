// Engine sound (issue #37: "no engine sound", also missing on the official server). The client has the clip (miscSounds_engine0, sound id 4, 0.5 s,
// about 9x quieter than a laser shot) and the code for it (ShipComponentSystem / Engine2DComponentSystem.PlayEngine), but it never plays it: no call with
// id 4 was seen while flying. This plays it while the player's own ship moves (see MoveVisual and Pulse). Settings: BepInEx/config/openorbit.patch.cfg,
// [Sound]: RestoreEngine (on/off), EngineGain (volume multiplier of that one sound; an AudioSource's volume is at most 1), LogEngine (log the client's
// sound calls to BepInEx/LogOutput.log: the first calls of each kind and every sound id once, to see what the client plays).
using System;
using BepInEx.Configuration;
using DarkOrbit;
using HarmonyLib;
using UnityEngine;

namespace OpenOrbit;

static class EngineSound
{
    internal static BepInEx.Logging.ManualLogSource Log;
    static ConfigEntry<bool> LogCalls;
    static ConfigEntry<float> Gain;
    static readonly int[] counts = new int[7];

    public static void Apply(Harmony h, ConfigFile c)
    {
        LogCalls = c.Bind("Sound", "LogEngine", false, "Log the client's engine and sound calls to BepInEx/LogOutput.log (for debugging).");
        Gain = c.Bind("Sound", "EngineGain", 1f, "Multiplies the volume of the engine sound (1 = unchanged; an AudioSource's volume is at most 1, so try 4).");
        var ship = AccessTools.DeclaredMethod(typeof(ShipComponentSystem), nameof(ShipComponentSystem.PlayEngine));
        var engine = AccessTools.DeclaredMethod(typeof(Engine2DComponentSystem), nameof(Engine2DComponentSystem.PlayEngine));
        var shot = AccessTools.DeclaredMethod(typeof(AudioComponentSystem), nameof(AudioComponentSystem.PlayOneShot));
        var sound = AccessTools.DeclaredMethod(typeof(AudioComponentSystem), nameof(AudioComponentSystem.PlaySound));
        Plugin.Find(ship, engine, shot, sound);
        h.Patch(ship, postfix: new HarmonyMethod(typeof(EngineSound), nameof(ShipPlayEngine)));
        h.Patch(engine, postfix: new HarmonyMethod(typeof(EngineSound), nameof(EnginePlayEngine)));
        h.Patch(shot, postfix: new HarmonyMethod(typeof(EngineSound), nameof(OneShot)));
        h.Patch(sound, prefix: new HarmonyMethod(typeof(EngineSound), nameof(PlaySound)));
        var anim = AccessTools.DeclaredMethod(typeof(Engine2DComponentSystem), nameof(Engine2DComponentSystem.PlayEngineAnimator));
        var remove = AccessTools.DeclaredMethod(typeof(Engine2DComponentSystem), nameof(Engine2DComponentSystem.RemoveEngine));
        Plugin.Find(anim, remove);
        h.Patch(anim, postfix: new HarmonyMethod(typeof(EngineSound), nameof(Animator)));
        h.Patch(remove, postfix: new HarmonyMethod(typeof(EngineSound), nameof(Remove)));
        Restore = c.Bind("Sound", "RestoreEngine", true, "The client never plays the engine sound (sound id 4); play it while your ship moves.");
        var visual = AccessTools.DeclaredMethod(typeof(MoveComponentSystem), nameof(MoveComponentSystem.ApplyMovementVisualState));
        Plugin.Find(visual);
        h.Patch(visual, postfix: new HarmonyMethod(typeof(EngineSound), nameof(MoveVisual)));
        Log.LogInfo("engine sound: id " + AudioDefine.SoundIDEngine + ", gain " + Gain.Value + ", restore " + Restore.Value);
    }

    static ConfigEntry<bool> Restore;
    static AudioComponent audio;                // the client's audio component (the scene's one), taken from its own sound calls
    // The client has 10 sound slots; when they are full a sound of a higher priority takes the oldest of a lower one. The hum plays at General,
    // whatever sound was played last: the player's own combat sounds (HeroCombat) still take its slot. (At RemoteCombat the client gave it no
    // slot at all: every call returned null, live 2026-12-08.)
    const AudioPlaybackPriority EnginePriority = AudioPlaybackPriority.General;
    static bool engineOn, stopped;                // stopped: after an error, for this session only (the config file is left as it is)
    static int moveLogged;

    // The client updates a unit's movement state (flames, hover) here, but never asks for the engine sound; for the player's own ship
    // (unit hash = the user id) the sound is started while it moves and stopped when it stops.
    static void MoveVisual(Unit __1, bool __3)
    {
        try
        {
            bool own = __1 != null && __1.Hash == Hero.UserId.ToString();
            if (LogCalls.Value && (own || moveLogged < 10) && moveLogged++ < 40)
                Log.LogInfo("engine sound: movement state unit=" + (__1 == null ? "null" : __1.Hash + " " + __1.Type) + " own=" + own + " moving=" + __3);
            if (!Restore.Value || stopped || !own || audio == null)
                return;
            // the client reports "moving" on every step: act only when the state changes
            if (__3 == engineOn)
                return;
            engineOn = __3;
            // nextPulse is kept as it is: EngineLoop starts a copy at once only if the last one is PulseSeconds old. Steering by hand
            // (holding the mouse button) stops and restarts the movement on almost every frame; starting a copy on each restart asked for
            // up to 71 of them within half a second (live 2026-12-17). A click on the minimap is one long move and never showed it.
            if (__3)
                Note(6, "start, next copy in " + Math.Max(0f, nextPulse - Time.realtimeSinceStartup).ToString("0.00") + " s");
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("engine sound restore stopped for this session: " + e);
        }
    }

    // The client's clip (0.5 s) fades in over ~40 ms, hums and fades out. Played back to back it dips every half second ("tr-tr-tr"), so while the ship
    // moves a new copy is started every PulseSeconds, before the previous one has faded out: the fades overlap into a steady hum. The client's own
    // PlayOneShot is used, so the game's sound-effects volume applies. Pulse() is called every frame by EngineLoop.
    const float PulseSeconds = 0.38f;
    static float nextPulse;

    internal static void Pulse(float now)
    {
        if (!engineOn || audio == null || !Restore.Value || stopped || now < nextPulse)
            return;
        nextPulse = now + PulseSeconds;
        try
        {
            AudioComponentSystem.PlayOneShot(audio, AudioDefine.SoundIDEngine, false, EnginePriority);
        }
        catch (Exception e)
        {
            stopped = true;
            Log.LogError("engine sound restore stopped for this session: " + e);
        }
    }

    static void Note(int kind, string what)
    {
        if (!LogCalls.Value)
            return;
        int n = ++counts[kind];
        if (n <= 30 || n % 1000 == 0)
            Log.LogInfo("engine sound: " + what + " (#" + n + ")");
    }

    static void ShipPlayEngine(bool __1) => Note(0, "ShipComponentSystem.PlayEngine moving=" + __1);

    static void EnginePlayEngine(bool __1) => Note(1, "Engine2DComponentSystem.PlayEngine moving=" + __1);

    static readonly System.Collections.Generic.HashSet<int> seen = new();

    // Every distinct sound id the client plays is logged once: shows which sounds are heard while flying (is the engine clip played under another id?)
    static void Distinct(string via, int id)
    {
        if (LogCalls.Value && seen.Count < 200 && seen.Add(id))
            Log.LogInfo("engine sound: " + via + " first use of sound id " + id);
    }

    static void PlaySound(int __1, bool __2)
    {
        Distinct("PlaySound", __1);
        if (__1 == AudioDefine.SoundIDEngine)
            Note(2, "PlaySound id " + __1 + " loop=" + __2);
    }

    static void Animator(bool __2) => Note(4, "Engine2DComponentSystem.PlayEngineAnimator moving=" + __2);

    static void Remove() => Note(5, "Engine2DComponentSystem.RemoveEngine");

    static void OneShot(AudioComponent __0, int __1, bool __2, AudioPlaybackPriority __3, ref AudioSource __result)
    {
        audio = __0;
        Distinct("PlayOneShot", __1);
        if (__1 != AudioDefine.SoundIDEngine)
            return;
        float before = __result == null ? -1f : __result.volume;
        if (__result != null && Gain.Value != 1f)
            __result.volume = Math.Min(1f, before * Gain.Value);
        Note(3, "PlayOneShot id " + __1 + " loop=" + __2 + " volume " + before + (__result == null ? "" : " -> " + __result.volume));
    }
}

// Calls EngineSound.Pulse every frame (the engine hum while the player's ship moves).
public class EngineLoop : MonoBehaviour
{
    public EngineLoop(IntPtr p) : base(p) { }

    void Update() => EngineSound.Pulse(Time.realtimeSinceStartup);
}
