// A one-shot live check of the 1.1.119 Xeno Resonator (user request 2026-11-23: "launch the game and check the resonator live", with nobody
// clicking in the game). If BepInEx/openorbit/live_check.json exists when the hero is in space, the plugin deletes it and does what the
// client's own buttons do, step by step: opens the resonator window, selects the given UL resonator, activates and calibrates its effect
// with the client's own request method, recycles the given C resonator (its recycle button, then the confirmation's OK), opens the Synthesis
// window's xeno_resonator tab and synthesises the given C resonators, opens the hangar on its drives tab and the GM window; after each step
// the game's own screenshot goes to BepInEx/openorbit/live_check/<date_time>/, next to the cameras' own picture (*_cameras.png: the
// windows are drawn by UICamera and only show there). Each step is logged ("live check: ..."). It starts once the hero is in space.
// Without the file nothing happens.
//   live_check.json: {"ul": <UL itemId>, "c": [<5 C itemIds of one type>], "recycle": <itemId>, "only": [<parts>]}
//   every key is optional; "only" runs just these parts: effects, recycle, synthesis, hangar, gm (without it all of them) and, only when
//   named, menu: the resonator and hangar windows opened from their top-menu icons like a player (the other parts open windows directly)
// Checks of the 2026-11-27 client fixes (only when named; one live check after another in the same session: once a check has run, a new
// live_check.json is picked up after "settle" seconds, default 3):
//   icons     the top menu's items; shot: a screenshot ("label"), with "where": the objects whose name has that text
//   omega     the Omega AutoTactic window opened directly (as the client did by itself) and from its menu icon (OmegaWindowGuard.cs)
//   redalert  the client's warning check (BeaconCommandHandler.UpdateWarnings) and any "RedAlert" frame left (NoRedAlert)
//   fonts     every Russian text on screen checked for letters its font cannot draw (FontFallback.cs); "window": "trinity" opens the
//             Trinity Trials window from the menu first
//   cover     the farthest zoom ("far" steps) and back, with screenshots (the background cover in Zoom.cs)
//   bg        (2026-12-06) a map's background alone: windows hidden, "far" steps out (default 3), one screenshot "tag", back again
//   click    the nearest alien whose name has "name": its collider and a click at "frac" of its radius from the centre (ClickableShips)
//   asset     the nearest map asset (a battle station module; "build": a text of its resource path): clicked, then Ctrl (AssetTarget.cs)
//   shop      the shop: the "tab" tab, the "loot" item (its tile scrolled into view), its total, one more, with "buy": "1" that amount
//             bought (Buy, the confirmation's OK), then the booster tab (euro total, no subscription button)
//   assembly  the Assembly window's Upgrade tab: the level line (upgrades to level 30, LegacyUpgrade.cs)
// Checks of 2026-11-28:
//   coverage  the background's cover at the normal and the farthest zoom ("far" steps, 0 = normal only; "tag": a name): the main layer's
//             screen part from Zoom and the bare clear colour's share along the edges, with a world picture (Coverage below)
//   gg        the Galaxy Gates window: its 12th button (Hermes Gate, GateTwelve.cs), with "spin" its energy button on that gate
//   desc, lab, craft, text: the shop / hangar / clan / refinery texts, the refinery's Upgrade tab, an Assembly recipe, item texts
//   big       numbers above 2,147,483,647 (BigNumbers.cs): the hero's shield as held and drawn, with "npc" an alien's bar, the ship,
//             P.E.T., hangar and Skylab windows' texts; labnote: the refinery dialog's amount choices
//   fx        the EMP, Smart Bomb and Insta-Shield effects on the hero drawn 2D and 3D (EffectStyle.cs); kami: the kamikaze key's request;
//             buffs: the buff timers panel (BuffPanel.cs)
// Checks of 2026-12-04:
//   healwait  waits for the client's next "+amount" number (HealSeen.cs; "kind" HPT / SHD, "rounds", "sec") and screenshots "times" s after it
//   burst     "count" screenshots "every" s apart ("tag", "hide"), with the numbers seen and the selected target (Singularity on a module)
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

public class LiveCheck : MonoBehaviour
{
    public LiveCheck(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const string ACTIVATION = "resource_resonance-activation-chip", CALIBRATION = "resource_resonance-calibration-chip";
    float next, seenAt = -1f, lastWait, settle = 20f;
    int step = -1, shot;
    long ul, recycle;
    readonly List<long> cs = new();
    string dir;
    List<Func<float>> steps;
    bool used;                                  // a check ran in this session: later trigger files are picked up too
    JsonElement args;                           // the trigger file's keys (the 2026-11-27 parts read theirs from it)

    static string Trigger() => Path.Combine(Paths.BepInExRootPath, "openorbit", "live_check.json");

    void Update()
    {
        if (frames != null)
            frames.Add(Time.unscaledDeltaTime);             // the "perf" part: every frame's time
        if (Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 0.5f;
        try
        {
            if (step < 0)
            {
                if (!File.Exists(Trigger()))
                {
                    if (Time.unscaledTime > 300f && !used)
                        enabled = false;                  // no check in this session
                    return;
                }
                // in space: the hero id and the UI component exist already on the loading screen (live 2026-11-23: a slow login, the check
                // ran before the login data and the window stayed empty); level and ship come with the login data
                bool ui = UI() != null, inSpace = Hero.Level > 0 && !string.IsNullOrEmpty(Hero.ShipType);
                if (Time.unscaledTime - lastWait > 15f)
                {
                    lastWait = Time.unscaledTime;
                    Log?.LogInfo($"live check: waiting (hero {Hero.UserId}, level {Hero.Level}, ship {Hero.ShipType}, UI component {ui})");
                }
                if (!ui || !inSpace)
                {
                    seenAt = -1f;
                    return;
                }
                if (seenAt < 0f)
                {
                    seenAt = Time.unscaledTime;
                    settle = used ? 3f : 20f;
                    try
                    {
                        using var d = JsonDocument.Parse(File.ReadAllText(Trigger()));
                        if (d.RootElement.TryGetProperty("settle", out var st))
                            settle = (float)st.GetDouble();
                    }
                    catch (Exception)
                    {
                    }
                }
                if (Time.unscaledTime - seenAt < settle)     // let the map, the hangar data and the menus settle
                    return;
                Begin();
                return;
            }
            if (step >= steps.Count)
            {
                Log?.LogInfo("live check: finished");
                Lang.Override = null;                        // "lang": the plugin's texts back in the client's language
                step = -1;                                   // the next trigger file starts another check
                seenAt = -1f;
                steps = null;
                return;
            }
            var s = steps[step++];
            float wait;
            try
            {
                wait = s();
            }
            catch (Exception e)
            {
                Log?.LogWarning($"live check: step {step} failed: {e}");
                wait = 2f;
            }
            next = Time.unscaledTime + wait;
        }
        catch (Exception e)
        {
            Log?.LogWarning("live check: " + e);
            enabled = false;
        }
    }

    void Begin()
    {
        string text = File.ReadAllText(Trigger());
        File.Delete(Trigger());
        used = true;
        ul = recycle = 0;
        cs.Clear();
        shot = 0;
        var only = new HashSet<string>();
        using (var doc = JsonDocument.Parse(text))
        {
            var r = doc.RootElement;
            args = r.Clone();
            JsonElement e;
            if (r.TryGetProperty("ul", out e))
                ul = e.GetInt64();
            if (r.TryGetProperty("recycle", out e))
                recycle = e.GetInt64();
            if (r.TryGetProperty("c", out e))
                foreach (var x in e.EnumerateArray())
                    cs.Add(x.GetInt64());
            if (r.TryGetProperty("only", out e))
                foreach (var x in e.EnumerateArray())
                    only.Add(x.GetString());
            if (r.TryGetProperty("perf_sec", out e))
                perfSec = (float)e.GetDouble();
            if (r.TryGetProperty("shots", out e))
                perfShots = Math.Max(1, e.GetInt32());
        }
        bool Want(string part) => only.Count == 0 || only.Contains(part);
        // each run in its own folder (a second run must not overwrite the first one's screenshots)
        dir = Path.Combine(Paths.BepInExRootPath, "openorbit", "live_check", DateTime.Now.ToString("yyyyMMdd_HHmmss"));
        Directory.CreateDirectory(dir);
        Log?.LogInfo($"live check: start (UL {ul}, C {string.Join(",", cs)}, recycle {recycle}, parts {(only.Count == 0 ? "all" : string.Join(",", only))}) -> {dir}");
        Lang.Override = Arg("lang");                     // (2026-12-06) "lang": "de" shows the plugin's own texts in that language for this check
        steps = new List<Func<float>>();
        bool effects = Want("effects") && ul != 0, recycling = Want("recycle") && recycle != 0;
        if (effects || recycling)
        {
            steps.Add(() => { Show(WindowId.WindowIDXenoResonator); return 5f; });
            steps.Add(() => { Shot("resonator_window"); Report("opened"); Where("XenoResonator"); Cameras(); return 1f; });
        }
        if (effects)
        {
            steps.Add(() => { SelectResonator(ul); return 2f; });
            steps.Add(() => { Shot("ul_selected"); Report("UL selected"); return 1f; });
            steps.Add(() => { Effect(ACTIVATION); return 4f; });
            steps.Add(() => { Shot("after_activation"); Report("after activation"); return 1f; });
            steps.Add(() => { SelectResonator(ul); return 2f; });
            steps.Add(() => { Effect(CALIBRATION); return 4f; });
            steps.Add(() => { Shot("after_calibration"); Report("after calibration"); return 1f; });
        }
        if (recycling)
        {
            steps.Add(() => { SelectResonator(recycle); return 2f; });
            steps.Add(() => { RecycleButton(); return 2f; });
            steps.Add(() => { Shot("recycle_confirmation"); return 1f; });
            steps.Add(() => { RecycleConfirm(); return 4f; });
            steps.Add(() => { Shot("after_recycle"); Report("after recycling"); return 1f; });
        }
        if (effects || recycling)
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDXenoResonator); return 2f; });
        if (Want("synthesis") && cs.Count > 0)
        {
            steps.Add(() => { Show(WindowId.WindowIDSynthesis); return 5f; });
            steps.Add(() => { XenoTab(); return 5f; });
            steps.Add(() => { Shot("synthesis_xeno_tab"); return 1f; });
            steps.Add(() => { Upgrade(); return 5f; });
            steps.Add(() => { Shot("after_synthesis"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDSynthesis); return 2f; });
        }
        if (Want("hangar"))
        {
            steps.Add(() => { Show(WindowId.WindowIDNewHangar); return 6f; });
            steps.Add(() => { Shot("hangar"); Where("NewHangar"); return 1f; });
            steps.Add(() => { DrivesTab(); return 4f; });
            steps.Add(() => { Shot("hangar_drives"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDNewHangar); return 2f; });
        }
        if (Want("gm"))
        {
            steps.Add(() => { GmHotkey.Toggle(); return 6f; });
            steps.Add(() => { Shot("gm_window"); return 1f; });
            steps.Add(() => { GmHotkey.Toggle(); return 2f; });
        }
        if (only.Contains("reactors"))                   // only when asked: Dark Dominion's reactors (ReactorWindow.cs, ReactorVisual.cs)
        {
            steps.Add(() => { ItemClick("reactors"); return 4f; });
            steps.Add(() => { Shot("reactor_window"); Log?.LogInfo("live check: reactors: " + ReactorWindow.Describe()); return 1f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "buy"), ("kind", "reactor"), ("key", "xeno")); return 3f; });
            steps.Add(() => { Shot("reactor_bought"); Log?.LogInfo("live check: reactors: " + ReactorWindow.Describe()); return 1f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "buy"), ("kind", "gem"), ("key", "gem_xi")); return 3f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "gem_in"), ("type", "xeno"), ("key", "gem_xi"), ("slot", 0)); return 3f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "place"), ("type", "xeno")); return 4f; });
            steps.Add(() => { Shot("reactor_placed"); Log?.LogInfo("live check: reactors: " + ReactorWindow.Describe()); return 1f; });
            steps.Add(() => { ReactorWindow.SetOpen(false); CloseOthers(); return 3f; });
            steps.Add(() => { Shot("reactor_on_map"); Where("openorbit_reactor"); return 20f; });
            steps.Add(() => { ReactorWindow.SetOpen(true); return 3f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "collect"), ("type", "xeno")); return 3f; });
            steps.Add(() => { Shot("reactor_collected"); Log?.LogInfo("live check: reactors: " + ReactorWindow.Describe()); return 1f; });
            steps.Add(() => { ReactorWindow.TestAct(("op", "research"), ("line", "reactor_overall")); return 3f; });
            steps.Add(() => { ReactorWindow.ShowTab("research"); return 2f; });
            steps.Add(() => { Shot("reactor_research"); return 1f; });
            steps.Add(() => { ReactorWindow.ShowTab("shop"); return 2f; });
            steps.Add(() => { Shot("reactor_shop"); return 1f; });
            steps.Add(() => { ReactorWindow.ShowTab("log"); return 2f; });
            steps.Add(() => { Shot("reactor_log"); return 1f; });
            steps.Add(() => { ReactorWindow.ShowTab("reactors"); ReactorWindow.SetOpen(false); return 2f; });
        }
        if (only.Contains("dispatch"))                   // only when asked: the Dispatch window without its GATE tab (DispatchNoGate.cs)
        {
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 5f; });
            steps.Add(() => { Shot("dispatch_window"); Log?.LogInfo("live check: dispatch: " + DispatchState()); return 1f; });
            steps.Add(() =>
            {
                var v = Window<UIDispatch>(WindowId.WindowIDDispatch)?.View;
                v?.GateBtnButton?.onClick.Invoke();          // the hidden tab selected from code anyway: the window must go back to RETRIEVER
                return 2f;
            });
            steps.Add(() => { Shot("dispatch_gate_forced"); Log?.LogInfo("live check: dispatch after forcing the gate tab: " + DispatchState()); return 1f; });
            // closed and opened again by its icon like a player (2026-11-28: a closed window is let go quietly, the next one watched)
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 3f; });
            steps.Add(() => { Log?.LogInfo($"live check: dispatch closed by its icon, open {IsOpen(WindowId.WindowIDDispatch)}; {DispatchNoGate.Report()}"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 5f; });
            steps.Add(() => { Shot("dispatch_again"); Log?.LogInfo("live check: dispatch opened again: " + DispatchState() + "; " + DispatchNoGate.Report()); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 3f; });
            steps.Add(() => { Log?.LogInfo($"live check: dispatch closed again, open {IsOpen(WindowId.WindowIDDispatch)}; {DispatchNoGate.Report()}"); return 1f; });
        }
        if (only.Contains("perf"))                       // only when asked: frame times over perf_sec with screenshots spread over it (bot crowd check)
        {
            float part = perfSec / perfShots;
            steps.Add(() => { frames = new List<float>(200000); perfStart = Time.unscaledTime; Shot("perf_0"); return part; });
            for (int i = 1; i <= perfShots; i++)
            {
                int k = i;
                steps.Add(() => { Shot("perf_" + k); return k < perfShots ? part : 1f; });
            }
            steps.Add(() => { PerfReport(); return 1f; });
        }
        if (only.Contains("menu"))                       // only when asked: the windows opened the player's way, from their top-menu icons
        {
            steps.Add(() => { MenuClick(WindowId.WindowIDXenoResonator); return 6f; });
            steps.Add(() => { Shot("menu_resonator"); Report("opened from the menu"); Where("XenoResonator"); return 1f; });
            if (ul != 0)
            {
                steps.Add(() => { SelectResonator(ul); return 2f; });
                steps.Add(() => { Shot("menu_ul_selected"); Report("UL selected"); return 1f; });
            }
            steps.Add(() => { MenuClick(WindowId.WindowIDXenoResonator); return 3f; });
            steps.Add(() => { Shot("menu_resonator_icon_again"); Report("icon clicked again"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDXenoResonator); return 2f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 7f; });
            steps.Add(() => { Shot("menu_hangar"); Where("NewHangar"); return 1f; });
            steps.Add(() => { DrivesTab(); return 4f; });
            steps.Add(() => { Shot("menu_hangar_drives"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 3f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDNewHangar); return 2f; });
        }
        Fixes1127(only);
        step = 0;
    }

    // ------------------------------------------------------------------ the 2026-11-27 client fixes (parts only when named)
    // every non-ASCII letter bot names are decorated with (bot/name_style.py: wraps, suffixes, separators, look-alikes, small caps, Cyrillic)
    const string NAME_CHARS = "¢¥«®°»ÇÐ×ØøĐĢĦĶĸŁłŞŠŦŹƬɢɪɴʀʏʙʜʟ˘ΔΘΙΛΞΣαβεηιρσυωИЦШЯабвгдежзийклмнопрстуфхцчшщюяёєѕ٠ᴀᴄᴅᴇᴊᴋᴍᴏᴘᴛᴜᴠᴡᴢᴹᵀ†•ℓ™★☆　「」【】ッツㅤ亗彡ꜰꜱ";

    string Arg(string key, string def = null) => args.ValueKind == JsonValueKind.Object && args.TryGetProperty(key, out var v)
        ? (v.ValueKind == JsonValueKind.String ? v.GetString() : v.ToString()) : def;

    float ArgF(string key, float def) => float.TryParse(Arg(key), System.Globalization.NumberStyles.Float,
        System.Globalization.CultureInfo.InvariantCulture, out float f) ? f : def;

    void Fixes1127(HashSet<string> only)
    {
        if (only.Contains("icons"))
            steps.Add(() => { Icons(); return 1f; });
        if (only.Contains("shot"))
            steps.Add(() => { if (Arg("where") != null) Where(Arg("where")); Shot(Arg("label", "screen")); return 1f; });
        if (only.Contains("omega"))
        {
            steps.Add(() => { Log?.LogInfo("live check: omega: open at the start " + IsOpen(WindowId.WindowIDAssistant)); CloseOthers(); return 2f; });
            steps.Add(() => { Show(WindowId.WindowIDAssistant); return 4f; });      // the way the client opened it by itself
            steps.Add(() => { Log?.LogInfo("live check: omega: after a direct opening, open " + IsOpen(WindowId.WindowIDAssistant)); Where("Assistant"); Shot("omega_direct"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 5f; });  // the player's way
            steps.Add(() => { Log?.LogInfo("live check: omega: after the menu icon, open " + IsOpen(WindowId.WindowIDAssistant)); Where("Assistant"); Shot("omega_menu"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 3f; });  // closed the player's way: the icon again
            steps.Add(() => { Log?.LogInfo("live check: omega: after the icon again, open " + IsOpen(WindowId.WindowIDAssistant)); return 15f; });
            steps.Add(() => { Log?.LogInfo("live check: omega: 15 s later, open " + IsOpen(WindowId.WindowIDAssistant)); Shot("omega_later"); return 1f; });
        }
        if (only.Contains("icon"))                       // a top-menu item clicked like a player ("item")
            steps.Add(() => { ItemClick(Arg("item", "assistant")); return 3f; });
        if (only.Contains("coverage"))                   // the background's uncovered part at the normal and the farthest zoom ("tag": a name)
        {
            string tag = Arg("tag", "map");
            int far = (int)ArgF("far", 8);
            steps.Add(() => { Coverage(tag + "_normal"); return 1f; });
            if (far > 0)                                 // "far": 0 = the normal zoom only
            {
                steps.Add(() => { for (int i = 0; i < far; i++) Zoom.Step(-1); return 3f; });
                steps.Add(() => { Coverage(tag + "_far"); return 1f; });
                steps.Add(() => { Zoom.Step(0); return 1f; });
            }
        }
        if (only.Contains("gg"))                         // the Galaxy Gates window and its 12th button (GateTwelve.cs)
        {
            steps.Add(() => { CloseOthers(); return 2f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDGalaxyGates); return 6f; });
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDGalaxyGates)) MenuClick(WindowId.WindowIDGalaxyGates); return 5f; });
            steps.Add(() => { GgReport("opened"); Shot("gg_window"); return 1f; });
            steps.Add(() => { GgToggle("gateBtn11"); return 5f; });
            steps.Add(() => { GgReport("12th button"); Shot("gg_hermes"); return 1f; });
            if (Arg("spin") != null)                    // the window's energy button on the 12th gate (spins with the window's amount)
            {
                steps.Add(() => { UIGalaxyGatesSystem.OnClickEnergy(Window<UIGalaxyGates>(WindowId.WindowIDGalaxyGates)); Log?.LogInfo("live check: gg: energy button"); return 5f; });
                steps.Add(() => { GgReport("after a spin"); Shot("gg_hermes_spin"); return 1f; });
            }
            steps.Add(() => { GgToggle("gateBtn0"); return 4f; });
            steps.Add(() => { GgReport("first button again"); Shot("gg_alpha"); return 1f; });
        }
        if (only.Contains("redalert"))
        {
            steps.Add(() => { BeaconCommandHandler.UpdateWarnings(); Log?.LogInfo("live check: redalert: warnings checked"); return 3f; });
            steps.Add(() => { Where("RedAlert"); Shot("redalert"); return 1f; });
        }
        if (only.Contains("fonts"))
        {
            if (Arg("window") == "trinity")
            {
                steps.Add(() => { CloseOthers(); return 2f; });
                steps.Add(() => { MenuClick(WindowId.WindowIDTrinityTrials); return 4f; });
                steps.Add(() =>
                {
                    if (!IsOpen(WindowId.WindowIDTrinityTrials))      // the first click only closed it in the menu's state
                        MenuClick(WindowId.WindowIDTrinityTrials);
                    return ArgF("wait", 15f);
                });
                steps.Add(() => { Where("Trinity"); Fonts("Trinity"); Shot("trinity"); return 1f; });
                if (Arg("tab") != null)                     // a tab of the window ("tab": its label), then its texts again
                {
                    steps.Add(() => { Press("Trinity", Arg("tab")); return ArgF("tab_wait", 6f); });
                    steps.Add(() => { Fonts("Trinity"); Shot("trinity_tab"); return 1f; });
                }
                steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDTrinityTrials); return 2f; });
            }
            steps.Add(() => { Fonts(null); Shot("fonts_screen"); return 1f; });
        }
        if (only.Contains("bg"))                         // a map's background (2026-12-06): windows hidden, "far" steps out, a screenshot ("tag"), back
        {
            int far = (int)ArgF("far", 3);
            string tag = Arg("tag", "bg");
            steps.Add(() => { HideWindows(true); for (int i = 0; i < far; i++) Zoom.Step(-1); return 3f; });
            steps.Add(() => { Shot(tag); return 1f; });
            steps.Add(() => { Zoom.Step(0); HideWindows(false); return 1f; });
        }
        if (only.Contains("cover"))
        {
            int far = (int)ArgF("far", 8);
            steps.Add(() => { CloseOthers(); Shot("cover_start"); return 1f; });
            steps.Add(() => { for (int i = 0; i < far; i++) Zoom.Step(-1); return 4f; });
            steps.Add(() => { Shot("cover_far"); return 1f; });
            steps.Add(() => { Zoom.Step(0); return 3f; });
            steps.Add(() => { Shot("cover_normal"); return 1f; });
        }
        if (only.Contains("click"))
        {
            string name = Arg("name", "Freighter");
            float frac = ArgF("frac", 0.6f);
            steps.Add(() => { CloseOthers(); ClickNpc(name, frac); return 2f; });
            steps.Add(() => { TargetReport("after the click"); Shot("clicked"); return 1f; });
        }
        if (only.Contains("asset"))
        {
            string build = Arg("build", "");
            float frac = ArgF("frac", 0.3f);
            steps.Add(() => { CloseOthers(); ClickAsset(build, frac); return 2f; });
            steps.Add(() => { TargetReport("after the click"); Shot("asset_selected"); return 1f; });
            if (Arg("ctrl") != "no")                    // "ctrl": "no" only selects it (Singularity on a module, 2026-12-04)
            {
                steps.Add(() => { new KeyBoardExecuteEvent().ActivateLaser(); Log?.LogInfo("live check: asset: Ctrl"); return 4f; });
                steps.Add(() => { TargetReport("after Ctrl"); Shot("asset_ctrl"); return 1f; });
            }
        }
        if (only.Contains("shop"))
        {
            string tab = Arg("tab", "extras"), loot = Arg("loot", ""), booster = Arg("booster", "booster");
            steps.Add(() => { CloseOthers(); MenuClick(WindowId.WindowIDShop); return 7f; });
            steps.Add(() => { ShopTab(tab); return 4f; });
            steps.Add(() => { ShopItem(loot); return 3f; });
            steps.Add(() => { ShopReport("item"); Shot("shop_item"); return 1f; });
            steps.Add(() => { Window<UIShop>(WindowId.WindowIDShop)?.View?.AddButtonButton?.onClick.Invoke(); return 2f; });
            steps.Add(() => { ShopReport("one more"); Shot("shop_amount"); return 1f; });
            if (Arg("buy") == "1")                       // "buy": "1" buys that amount like a player: Buy, the client's confirmation, its OK (UGS-HP01 for euro, 2026-12-05)
            {
                steps.Add(() => { Window<UIShop>(WindowId.WindowIDShop)?.View?.RightBuyBtnButton?.onClick.Invoke(); return 2f; });
                steps.Add(() =>
                {
                    var v = Window<UIShop>(WindowId.WindowIDShop)?.View;
                    var ok = v?.TipsOkButtonButton;
                    var box = ok == null ? null : ok.transform.parent != null && ok.transform.parent.parent != null ? ok.transform.parent.parent : ok.transform.parent;
                    var tips = new List<string>();
                    if (v != null)
                        foreach (var pi in v.GetType().GetProperties())
                            if (pi.Name.StartsWith("Tips", StringComparison.Ordinal))
                                tips.Add(pi.Name);
                    Log?.LogInfo($"live check: shop buy: confirmation shown {(ok != null && ok.gameObject.activeInHierarchy)} ({box?.name}); view fields {string.Join(", ", tips)}");
                    Texts("shop confirmation", box);
                    Shot("shop_confirm");
                    return 1f;
                });
                steps.Add(() => { Window<UIShop>(WindowId.WindowIDShop)?.View?.TipsOkButtonButton?.onClick.Invoke(); return 5f; });
                steps.Add(() => { ShopReport("bought"); Shot("shop_bought"); return 1f; });
            }
            steps.Add(() => { ShopTab(booster); return 4f; });
            steps.Add(() => { ShopItem(""); return 3f; });
            steps.Add(() => { ShopReport("booster"); Shot("shop_booster"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDShop); return 2f; });
        }
        if (only.Contains("desc"))                       // descriptions and big numbers (2026-11-28): every text of the shop's ship / drone info,
        {                                                // the hangar, the clan window (information, players) and the refinery
            steps.Add(() => { CloseOthers(); MenuClick(WindowId.WindowIDShop); return 7f; });
            foreach (var (tab, loot) in new[] { (Arg("ship_tab", "ship"), Arg("ship", "ship_goliath-plus")), (Arg("drone_tab", "drone"), Arg("drone", "drone_apis")),
                                                (Arg("pet_tab", "pet"), Arg("pet", "")) })
            {
                string t = tab, l = loot;
                steps.Add(() => { ShopTab(t); return 4f; });
                steps.Add(() => { ShopItem(l); return 3f; });
                steps.Add(() => { ShopReport("desc " + l); Texts("shop " + l, Window<UIShop>(WindowId.WindowIDShop)?.View?.UITransform); Shot("desc_shop_" + (l.Length > 0 ? l : t)); return 1f; });
            }
            steps.Add(() => { MenuClick(WindowId.WindowIDShop); return 3f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 9f; });
            steps.Add(() => { Texts("hangar", Window<UINewHangar>(WindowId.WindowIDNewHangar)?.View?.UITransform); Shot("desc_hangar"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 3f; });
            steps.Add(() => { ClanWindow.section = "info"; ClanWindow.Redraw(); MenuClick(WindowId.WindowIDClan); return 8f; });
            steps.Add(() => { Texts("clan info", Named("openorbit_clan_window")); Shot("desc_clan_info"); return 1f; });
            steps.Add(() => { ClanWindow.section = "members"; ClanWindow.Redraw(); return 4f; });
            steps.Add(() => { Texts("clan players", Named("openorbit_clan_window")); Shot("desc_clan_players"); return 1f; });
            steps.Add(() => { ClanWindow.section = "info"; ClanWindow.Redraw(); MenuClick(WindowId.WindowIDClan); return 3f; });
            steps.Add(() => { Show(WindowId.WindowIDRefinement); return 6f; });
            steps.Add(() => { Where("Refine"); Texts("refinery", Window<UIRefinement>(WindowId.WindowIDRefinement)?.View?.UITransform); Shot("desc_refinery"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDRefinement); return 2f; });
        }
        if (only.Contains("text"))                       // item texts as the client gets them ("keys", comma separated): AmmoNames / ItemDescriptions
        {
            string keys = Arg("keys", "items_drone_apis_description,items_drone_zeus_description,items_drone_flax_description,items_ship_goliath-plus_description,items_pet_pet10_description");
            steps.Add(() =>
            {
                foreach (var k in keys.Split(','))
                    Log?.LogInfo($"live check: text {k.Trim()} = '{(LocalizationManager.GetTextById(k.Trim(), Category.Item) ?? "").Replace("\n", " / ")}'");
                return 1f;
            });
        }
        if (only.Contains("lab"))                        // the refinery's Upgrade tab: the parts' amounts (LabNoCap, 2026-11-28)
        {
            steps.Add(() => { Show(WindowId.WindowIDRefinement); return 5f; });
            steps.Add(() =>
            {
                var t = Window<UIRefinement>(WindowId.WindowIDRefinement)?.View?.UpgradeToggle;
                Log?.LogInfo("live check: lab: upgrade tab " + (t != null));
                if (t != null)
                {
                    t.isOn = false;
                    t.isOn = true;
                }
                return 4f;
            });
            steps.Add(() => { Texts("refinery upgrade", Window<UIRefinement>(WindowId.WindowIDRefinement)?.View?.UITransform); Shot("lab_upgrade"); return 1f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDRefinement); return 2f; });
        }
        if (only.Contains("craft"))                      // one Assembly recipe ("recipe") opened like a click: its need cells (CostCells, 2026-11-28)
        {
            string recipe = Arg("recipe", "recipe_blueprint-booty-key-silver");
            steps.Add(() => { CloseOthers(); MenuClick(WindowId.WindowIDAssembly); return 7f; });
            steps.Add(() =>
            {
                var w = Window<UIAssembly>(WindowId.WindowIDAssembly);
                var list = w?.AssemblyView?._vectorCollection;
                int at = -1;
                if (list != null)
                    for (int i = 0; i < list.Count; i++)
                        if (list[i] != null && list[i].LootId == recipe)
                            at = i;
                Log?.LogInfo($"live check: craft: window {(w != null)}, view {(w?.AssemblyView != null)}, {(list != null ? list.Count : -1)} recipes listed, '{recipe}' at {at}");
                if (w?.AssemblyView != null)
                {
                    if (at >= 0)
                        AssemblyViewSystem.HandleSelectionChanged(w.AssemblyView, list[at], at);     // like a click on the list row
                    else
                        AssemblyViewSystem.OpenAssemblyRecipeModel(w.AssemblyView, recipe);
                }
                return 5f;
            });
            steps.Add(() =>
            {
                var w = Window<UIAssembly>(WindowId.WindowIDAssembly);
                Log?.LogInfo($"live check: craft: current {w?.AssemblyView?._currentRecipe?.LootId}, amount {w?.buildAmount}, factor {w?.costFactor}");
                Texts("assembly " + recipe, w?.View?.UITransform);
                Shot("craft");
                return 1f;
            });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssembly); return 3f; });
        }
        if (only.Contains("fx"))                         // the EMP, Smart Bomb and Insta-Shield effects on the hero, drawn 2D and 3D (EffectStyle.cs)
        {
            steps.Add(() => { HideWindows(true); return 1f; });              // a window over the ship (Omega, Dispatch …) would hide the effects
            string pick = Arg("effects", "ISH,EMP,SMB");                     // "effects": which ones; "times": "0.15,0.5,1" shots after each
            var times = new List<float>();
            foreach (var t in Arg("times", "0.5").Split(','))
                if (float.TryParse(t, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f) && f >= 0f)
                    times.Add(f);
            if (times.Count == 0)
                times.Add(0.5f);
            foreach (int style in new[] { 1, 2 })
                foreach (var (code, label) in new[] { ("ISH", "insta_shield"), ("EMP", "emp"), ("SMB", "smart_bomb") })
                {
                    if (!pick.Contains(code))
                        continue;
                    int s = style;
                    string c = code, l = label;
                    steps.Add(() =>
                    {
                        var hero = MyUnit();
                        if (hero == null)
                            return 1f;
                        EffectStyle.TestMode = s;
                        var cmds = new Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppStringArray(new[] { "0", "n", c, hero.Id.ToString() });
                        try
                        {
                            if (c == "ISH")
                                MapEventsAssemblyHelper.AssembleInstashield(cmds);
                            else if (c == "EMP")
                                MapEventsAssemblyHelper.AssembleEmp(cmds);
                            else
                                MapEventsAssemblyHelper.AssembleSmartbomb(cmds);
                        }
                        finally
                        {
                            EffectStyle.TestMode = -1;
                        }
                        Log?.LogInfo($"live check: fx {l} drawn {(s == 1 ? "2D" : "3D")} (graphics mode {EffectStyle.Graphics()})" +
                                     (c == "SMB" ? "; blast wave: " + SmartBombWave.Report() : ""));
                        return times[0];
                    });
                    for (int k = 0; k < times.Count; k++)
                    {
                        int kk = k;
                        steps.Add(() =>
                        {
                            Shot($"fx_{l}_{(s == 1 ? "2d" : "3d")}" + (times.Count > 1 ? "_" + times[kk].ToString("0.##", System.Globalization.CultureInfo.InvariantCulture) + "s" : ""));
                            return kk + 1 < times.Count ? Math.Max(0.05f, times[kk + 1] - times[kk]) : 2.5f;
                        });
                    }
                }
            steps.Add(() => { HideWindows(false); return 1f; });
        }
        if (only.Contains("kami"))                       // the P.E.T. kamikaze key's request (PetKamikazeKey.cs)
        {
            steps.Add(() => { Log?.LogInfo($"live check: kami: key setting {PetKamikazeKey.Choice()}"); PetKamikazeKey.Send(); return 3f; });
            steps.Add(() => { Shot("kami"); HideWindows(true); return 0.5f; });
            steps.Add(() => { Shot("kami_no_windows"); HideWindows(false); return 1f; });
        }
        if (only.Contains("kamif"))                      // F as the kamikaze key: the client's performance monitor (Init.UpdateDebugInfo) is left alone
        {                                                // while F is held, and still works otherwise
            steps.Add(() =>
            {
                var init = UnityEngine.Object.FindObjectOfType<Init>();
                PetKamikazeKey.ForceF = true;
                try
                {
                    init?.UpdateDebugInfo();
                }
                finally
                {
                    PetKamikazeKey.ForceF = false;
                }
                Log?.LogInfo($"live check: kamif: monitor called with F held (key setting {PetKamikazeKey.Choice()}, Init {init != null}); {Graphy()}");
                return 1.5f;
            });
            steps.Add(() => { Shot("kamif_f_held"); return 0.5f; });
            steps.Add(() => { UnityEngine.Object.FindObjectOfType<Init>()?.UpdateDebugInfo(); Log?.LogInfo("live check: kamif: monitor called without F; " + Graphy()); return 1.5f; });
            steps.Add(() => { Shot("kamif_monitor_on"); return 0.5f; });
            steps.Add(() => { UnityEngine.Object.FindObjectOfType<Init>()?.UpdateDebugInfo(); return 1f; });
        }
        if (only.Contains("keys"))                       // the key bindings the client got at login (KeyboardComponent.BindingsUpdate): F, G and the
        {                                                // performance monitor (moved to G by the server while F is the kamikaze key)
            steps.Add(() =>
            {
                var parts = new List<string>();
                try
                {
                    var u = KeyboardComponent.BindingsUpdate;
                    if (u?.changedKeyBindings != null)
                        foreach (var b in u.changedKeyBindings)
                        {
                            if (b == null || b.keyCodes == null)
                                continue;
                            var codes = new List<int>();
                            foreach (var k in b.keyCodes)
                                codes.Add(k);
                            if (b.actionType == net.bigpoint.darkorbit.com.module.UserKeyBindingsModule.ActionType.PERFORMANCE_MONITORING
                                || codes.Contains(70) || codes.Contains(71))
                                parts.Add($"{b.actionType} -> {string.Join("+", codes)}");
                        }
                }
                catch (Exception e)
                {
                    parts.Add("error " + e.Message);
                }
                Log?.LogInfo($"live check: keys: kamikaze key {PetKamikazeKey.Choice()}; client bindings: {string.Join("; ", parts)}");
                return 1f;
            });
        }
        if (only.Contains("groupcols"))                  // the group window's columns (GroupColumns.cs): opened from its icon, its shape, a screenshot
        {
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDGroup)) MenuClick(WindowId.WindowIDGroup); return 4f; });
            steps.Add(() => { Log?.LogInfo("live check: groupcols: " + GroupColumns.Report()); Shot("groupcols"); return 1f; });
        }
        if (only.Contains("glyphs"))                     // letters no client font has (FontFallback's look-alike font): which of the bot names'
        {                                                // letters ("chars") a client font has, then the group window's names and a screenshot
            steps.Add(() => { Log?.LogInfo("live check: glyphs: " + FontFallback.Report(Arg("chars", NAME_CHARS))); return 1f; });
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDGroup)) MenuClick(WindowId.WindowIDGroup); return 4f; });
            steps.Add(() => { Log?.LogInfo("live check: glyphs: group window " + GroupColumns.Names()); Shot("glyphs_group"); return 1f; });
        }
        // ---- the whole check of 2026-11-28 with real input (user: "проверь сам работает ли все"): keys and mouse as Windows messages to the
        // game's own window (WinInput), Smart Bombs sent by the server, the Expedition window destroyed by the window system
        if (only.Contains("state"))                      // what each of the day's fixes holds now, then a screenshot
        {
            steps.Add(() =>
            {
                Log?.LogInfo("live check: state: input " + WinInput.State());
                Log?.LogInfo("live check: state: kamikaze " + PetKamikazeKey.Report() + "; " + Graphy());
                Log?.LogInfo("live check: state: buffs " + BuffPanel.Report());
                Log?.LogInfo("live check: state: score box " + ScoreCollapse.Report());
                Log?.LogInfo("live check: state: omega " + OmegaWindowGuard.Report());
                Log?.LogInfo("live check: state: group " + GroupColumns.Report());
                Log?.LogInfo("live check: state: smart bomb " + EffectStyle.Mode("fx_smart_bomb") + ", " + SmartBombWave.Report());
                Log?.LogInfo("live check: state: dispatch " + DispatchNoGate.Report());
                Shot("state");
                return 1f;
            });
        }
        if (only.Contains("winkey"))                     // real key presses, each held a moment ("keys": "G,G,F"): whether Unity saw the key held, the
        {                                                // performance monitor and the kamikaze key's requests after each
            steps.Add(() => { Log?.LogInfo("live check: winkey: window " + WinInput.Front()); return 0.6f; });
            steps.Add(() => { Log?.LogInfo($"live check: winkey: {WinInput.State()}; {Graphy()}; kamikaze {PetKamikazeKey.Report()}"); return 0.5f; });
            int n = 0;
            foreach (var raw in Arg("keys", "G,G,F").Split(','))
            {
                string key = raw.Trim();
                int nn = ++n;
                bool held = false;
                steps.Add(() => { Log?.LogInfo($"live check: winkey {key}: " + WinInput.Key(key, true)); return 0.12f; });
                steps.Add(() => { held = WinInput.Held(key); return 0.05f; });
                steps.Add(() => { Log?.LogInfo($"live check: winkey {key}: " + WinInput.Key(key, false) + $"; Unity saw it held: {held}"); return 1.5f; });
                steps.Add(() => { Log?.LogInfo($"live check: winkey after {key}: {Graphy()}; kamikaze {PetKamikazeKey.Report()}"); Shot($"winkey{nn}_{key}"); return 0.5f; });
            }
        }
        if (only.Contains("winmouse"))                   // real mouse input: does Unity's pointer follow a move; the event score box's title clicked twice
        {                                                // (folded, open again); the buff panel dragged by 120,-72 px, then put back where it was
            Vector2 sent = default, from = default, place = default;
            steps.Add(() => { Log?.LogInfo("live check: winmouse: window " + WinInput.Front()); return 0.6f; });
            steps.Add(() =>
            {
                sent = new Vector2(Screen.width * 0.5f, Screen.height * 0.4f);
                Log?.LogInfo("live check: winmouse: " + WinInput.State() + "; " + WinInput.Move(sent));
                return 0.3f;
            });
            steps.Add(() => { Log?.LogInfo($"live check: winmouse: Unity's pointer at {Input.mousePosition.x:0},{Input.mousePosition.y:0} after a move to {sent.x:0},{sent.y:0} (real cursor {WinInput.Cursor()})"); return 0.2f; });
            for (int k = 1; k <= 2; k++)
            {
                int kk = k;
                steps.Add(() =>
                {
                    var p = WinInput.Middle(ScoreCollapse.TitleTransform());
                    if (p == null)
                    {
                        Log?.LogWarning("live check: winmouse: no score box title on screen");
                        return 0.1f;
                    }
                    Log?.LogInfo("live check: winmouse: score box title " + WinInput.Move(p.Value));
                    return 0.15f;
                });
                steps.Add(() => { WinInput.Button(true); return 0.1f; });
                steps.Add(() => { WinInput.Button(false); return 1f; });
                steps.Add(() => { Log?.LogInfo($"live check: winmouse: score box after click {kk} on its title: " + ScoreCollapse.Report()); Shot("winmouse_score" + kk); return 0.5f; });
            }
            steps.Add(() =>
            {
                var panel = BuffPanel.Panel();
                var p = WinInput.Middle(panel);
                if (p == null)
                {
                    Log?.LogWarning("live check: winmouse: no buff panel on screen");
                    return 0.1f;
                }
                place = panel.anchoredPosition;
                from = p.Value;
                Log?.LogInfo($"live check: winmouse: buff panel at {place}, " + WinInput.Move(from));
                return 0.15f;
            });
            steps.Add(() => { if (from != default) WinInput.Button(true); return 0.1f; });
            for (int k = 1; k <= 6; k++)
            {
                int kk = k;
                steps.Add(() => { if (from != default) WinInput.Move(from + new Vector2(20f * kk, -12f * kk)); return 0.06f; });
            }
            steps.Add(() => { if (from != default) WinInput.Button(false); return 0.6f; });
            steps.Add(() =>
            {
                var panel = BuffPanel.Panel();
                Log?.LogInfo("live check: winmouse: buff panel after a drag by 120,-72 px: " + BuffPanel.Report() +
                             (panel != null && from != default ? $" (moved {panel.anchoredPosition - place})" : ""));
                Shot("winmouse_buffs");
                if (from != default)
                    BuffPanel.MoveTo(place);                // put back: its place is in the real game's PlayerPrefs too
                return 0.5f;
            });
            steps.Add(() => { Log?.LogInfo("live check: winmouse: " + WinInput.RestoreCursor() + "; buff panel put back: " + BuffPanel.Report()); return 0.3f; });
        }
        if (only.Contains("smbwait"))                    // a Smart Bomb sent by the server (the hero's own or a bot's, started over the control channel):
        {                                                // waits up to "sec" s for the old look's blast wave, then screenshots "times" s after it
            int before = 0;
            float until = 0f;
            var times = new List<float>();
            foreach (var t in Arg("times", "0.1,0.25,0.4").Split(','))
                if (float.TryParse(t, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f) && f >= 0f)
                    times.Add(f);
            if (times.Count == 0)
                times.Add(0.2f);
            string tag = Arg("tag", "smb");
            steps.Add(() =>
            {
                before = SmartBombWave.Played;
                until = Time.unscaledTime + ArgF("sec", 60f);
                HideWindows(true);
                Log?.LogInfo($"live check: smbwait {tag}: waiting (Smart Bomb effect {EffectStyle.Mode("fx_smart_bomb")}, {before} waves so far)");
                return 0.05f;
            });
            steps.Add(() =>
            {
                if (SmartBombWave.Played == before && Time.unscaledTime < until)
                {
                    step--;                                 // this step again next frame
                    return 0.01f;
                }
                Log?.LogInfo($"live check: smbwait {tag}: " + (SmartBombWave.Played > before ? "wave started: " : "no wave in time: ") + SmartBombWave.Report());
                return times[0];
            });
            for (int k = 0; k < times.Count; k++)
            {
                int kk = k;
                steps.Add(() =>
                {
                    Shot($"smbwait_{tag}_{times[kk].ToString("0.##", System.Globalization.CultureInfo.InvariantCulture)}s");
                    return kk + 1 < times.Count ? Math.Max(0.02f, times[kk + 1] - times[kk]) : 1.5f;
                });
            }
            steps.Add(() => { HideWindows(false); return 0.5f; });
        }
        if (only.Contains("healwait"))                   // the "+amount" numbers (HealSeen.cs; 2026-12-04): "rounds" times waits up to "sec" s for the
        {                                                // client's next number ("kind": HPT or SHD, empty = either), then screenshots "times" s after it
            var times = new List<float>();
            foreach (var t in Arg("times", "0.05,0.3").Split(','))
                if (float.TryParse(t, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f) && f >= 0f)
                    times.Add(f);
            if (times.Count == 0)
                times.Add(0.1f);
            string tag = Arg("tag", "heal"), kind = Arg("kind", "");
            int rounds = Math.Max(1, (int)ArgF("rounds", 2));
            steps.Add(() => { HideWindows(true); Log?.LogInfo($"live check: healwait {tag}: start, {HealSeen.Report()}"); return 0.05f; });
            for (int r = 0; r < rounds; r++)
            {
                int rr = r, before = 0;
                float until = 0f;
                steps.Add(() =>
                {
                    before = kind == "HPT" ? HealSeen.Hp : kind == "SHD" ? HealSeen.Shield : HealSeen.Count;
                    until = Time.unscaledTime + ArgF("sec", 20f);
                    return 0.01f;
                });
                steps.Add(() =>
                {
                    int now = kind == "HPT" ? HealSeen.Hp : kind == "SHD" ? HealSeen.Shield : HealSeen.Count;
                    if (now == before && Time.unscaledTime < until)
                    {
                        step--;                             // this step again next frame
                        return 0.01f;
                    }
                    Log?.LogInfo($"live check: healwait {tag} #{rr + 1}: " + (now > before ? "number drawn: " : "no number in time: ") + HealSeen.Report());
                    return times[0];
                });
                for (int k = 0; k < times.Count; k++)
                {
                    int kk = k;
                    steps.Add(() =>
                    {
                        Shot($"healwait_{tag}_{rr + 1}_{times[kk].ToString("0.##", System.Globalization.CultureInfo.InvariantCulture)}s");
                        return kk + 1 < times.Count ? Math.Max(0.02f, times[kk + 1] - times[kk]) : 0.2f;
                    });
                }
            }
            steps.Add(() => { HideWindows(false); Log?.LogInfo($"live check: healwait {tag}: end, {HealSeen.Report()}"); return 0.5f; });
        }
        if (only.Contains("ugs"))                        // UGS-HP01 (2026-12-05): the class 2 recipe's targets, the client's icon loader for it, its texts
        {                                                // as the client gets them (AmmoNames) and the plugin's own pictures (MissingIcons)
            steps.Add(() =>
            {
                const string loot = "equipment_generator_shield_ugs-hp01";
                Log?.LogInfo("live check: ugs: " + OldUpgrade.Targets(Arg("class", "upgrade_upgrade-class6"), "ugs-hp01"));
                Sprite s = null;
                try
                {
                    s = UIItemSystem.SplitIconIdToSprite(loot);
                }
                catch (Exception e)
                {
                    Log?.LogWarning("live check: ugs: SplitIconIdToSprite " + e.Message);
                }
                Log?.LogInfo($"live check: ugs: the client's icon for {loot}: " + (s != null ? $"{s.name} {s.rect.width}x{s.rect.height}" : "none"));
                foreach (var name in new[] { "ugs-hp01_100x100", "ugs-hp01_30x30", "sg3n-b02_100x100" })      // the item atlas the hangar and shop use
                {
                    Sprite x = null;
                    try
                    {
                        x = IconHelper.LoadIconSprite("Items", name);
                    }
                    catch (Exception e)
                    {
                        Log?.LogWarning($"live check: ugs: LoadIconSprite(Items, {name}) {e.Message}");
                    }
                    Log?.LogInfo($"live check: ugs: LoadIconSprite(Items, {name}) -> " + (x != null ? $"{x.name} {x.rect.width}x{x.rect.height}" : "none"));
                }
                var dic = IconHelper.SpriteAtlasDic;
                var keys = new List<string>();
                if (dic != null)
                    foreach (var kv in dic)
                        keys.Add(kv.Key);
                Log?.LogInfo("live check: ugs: loaded atlases: " + string.Join(", ", keys));
                foreach (var end in new[] { "_fullname", "_tooltip_description", "_description" })
                    Log?.LogInfo($"live check: ugs: text {end} = '{(LocalizationManager.GetTextById("items_" + loot + end, Category.Item) ?? "(null)").Replace("\n", " / ")}'");
                Log?.LogInfo("live check: ugs: " + MissingIcons.Report());
                return 1f;
            });
        }
        if (only.Contains("upgugs"))                     // the Assembly's Upgrade tab: UGS-HP01 among the targets, selected like a click, its picture,
        {                                                // name and level line (2026-12-05)
            const string loot = "equipment_generator_shield_ugs-hp01";
            UpgradeTypeModel type = null;
            UpgradeRecipeItemPair pair = null;
            int typeAt = -1, pairAt = -1;
            steps.Add(() => { CloseOthers(); MenuClick(WindowId.WindowIDAssembly); return 7f; });
            steps.Add(() =>
            {
                var t = Window<UIAssembly>(WindowId.WindowIDAssembly)?.View?.TabUpgradeToggle;
                if (t != null)
                    t.isOn = true;
                return 5f;
            });
            steps.Add(() =>
            {
                var uv = Window<UIAssembly>(WindowId.WindowIDAssembly)?.UpgradeView;
                var types = uv?._vectorCollection;
                var rows = new List<string>();
                if (types != null)
                    for (int i = 0; i < types.Count; i++)
                    {
                        var tm = types[i];
                        var list = tm?.TargetsLevelSorted ?? tm?.Targets;
                        int n = list?.Count ?? 0;
                        rows.Add($"{tm?.TargetItemType?.LootID}:{n}");
                        for (int j = 0; j < n; j++)
                            if (list[j]?.Item?.LootID == loot && pair == null)
                            {
                                type = tm; pair = list[j]; typeAt = i; pairAt = j;
                            }
                    }
                Log?.LogInfo($"live check: upgugs: {types?.Count ?? -1} upgrade types [{string.Join(", ", rows)}]; UGS-HP01 " +
                             (pair != null ? $"in type {typeAt} at {pairAt} (item {pair.Item.ID}, level {pair.Item.UpgradeLevel})" : "not listed"));
                if (uv != null && type != null)
                    UpgradeViewSystem.TargetTypeSelectionChanged(uv, type, typeAt);
                return 3f;
            });
            steps.Add(() =>
            {
                var uv = Window<UIAssembly>(WindowId.WindowIDAssembly)?.UpgradeView;
                if (uv != null && pair != null)
                {
                    var go = uv.ItemPairs != null && pairAt < uv.ItemPairs.Count ? uv.ItemPairs[pairAt] : null;
                    UpgradeViewSystem.TargetSelectionChanged(uv, go, pair, pairAt);
                }
                return 4f;
            });
            steps.Add(() =>
            {
                var uv = Window<UIAssembly>(WindowId.WindowIDAssembly)?.UpgradeView;
                Log?.LogInfo($"live check: upgugs: selected {uv?._selectedTarget?.Item?.LootID ?? "-"}; " + MissingIcons.Report());
                AssemblyReport();
                // the bonus lines (UpgradeHpBuff.cs, 2026-12-05): the hit points line next to the shield's, their icons and texts
                Log?.LogInfo("live check: upgugs: hit points line: " + UpgradeHpBuff.last);
                var root = Window<UIAssembly>(WindowId.WindowIDAssembly)?.View?.UITransform;
                var icons = new List<string>();
                if (root != null)
                    foreach (var im in root.GetComponentsInChildren<UnityEngine.UI.Image>(false))
                        if (im != null && im.sprite != null && (im.sprite.name == "hitpoints" || im.sprite.name.EndsWith("_upgrade", StringComparison.Ordinal)))
                            icons.Add(im.sprite.name);
                Sprite own = null;
                try
                {
                    own = IconHelper.LoadIconSprite("Assembly", "hitpoints");
                }
                catch (Exception)
                {
                }
                Log?.LogInfo($"live check: upgugs: bonus icons shown [{string.Join(", ", icons)}]; the Assembly atlas has 'hitpoints': {own != null}");
                Texts("upgrade tab", root);
                Shot("upgrade_ugs");
                return 1f;
            });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssembly); return 3f; });       // by its icon: CloseWindow left the menu "open" (next click closed)
        }
        if (only.Contains("burst"))                      // "count" screenshots "every" s apart ("tag"; "hide": windows hidden), the numbers seen by then
        {
            string tag = Arg("tag", "burst");
            int count = Math.Max(1, (int)ArgF("count", 6));
            float every = Math.Max(0.05f, ArgF("every", 0.3f));
            bool hide = Arg("hide", "yes") != "no";
            steps.Add(() => { if (hide) HideWindows(true); Log?.LogInfo($"live check: burst {tag}: start, {HealSeen.Report()}; target: {TargetText()}"); return 0.1f; });
            for (int k = 0; k < count; k++)
            {
                int kk = k;
                steps.Add(() => { Shot($"burst_{tag}_{kk + 1:00}"); return every; });
            }
            steps.Add(() => { if (hide) HideWindows(false); Log?.LogInfo($"live check: burst {tag}: end, {HealSeen.Report()}; target: {TargetText()}"); return 0.5f; });
        }
        if (only.Contains("dispatch2"))                  // the Expedition window destroyed by the window system (CloseWindow, as some client flows close it;
        {                                                // live 2026-11-23 such a close made the old guard warn), then opened again by its icon
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDDispatch)) MenuClick(WindowId.WindowIDDispatch); return 4f; });
            steps.Add(() => { Log?.LogInfo("live check: dispatch2: open: " + DispatchState() + "; " + DispatchNoGate.Report()); return 0.5f; });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDDispatch); return 2f; });
            steps.Add(() => { Log?.LogInfo($"live check: dispatch2: after CloseWindow, open {IsOpen(WindowId.WindowIDDispatch)}; {DispatchNoGate.Report()}"); return 0.5f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 4f; });            // the menu may still count it open: then this only "closes"
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDDispatch)) MenuClick(WindowId.WindowIDDispatch); return 4f; });
            steps.Add(() => { Shot("dispatch2_again"); Log?.LogInfo("live check: dispatch2: opened again: " + DispatchState() + "; " + DispatchNoGate.Report()); return 0.5f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDDispatch); return 2f; });
            steps.Add(() => { Log?.LogInfo($"live check: dispatch2: closed by its icon, open {IsOpen(WindowId.WindowIDDispatch)}; {DispatchNoGate.Report()}"); return 0.5f; });
        }
        if (only.Contains("quest"))                      // (2026-12-06) the texts of quests "ids" ("402000,402100") in this check's language, then the
        {                                                // quest window from its icon, a screenshot, closed again
            steps.Add(() =>
            {
                foreach (var s in (Arg("ids") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries))
                    if (int.TryParse(s.Trim(), out int q))
                        Log?.LogInfo("live check: quest: " + QuestTexts.Peek(q));
                MenuClick(WindowId.WindowIDQuest);
                return 6f;
            });
            steps.Add(() => { if (!IsOpen(WindowId.WindowIDQuest)) MenuClick(WindowId.WindowIDQuest); return 5f; });
            steps.Add(() => { Log?.LogInfo("live check: quest window open " + IsOpen(WindowId.WindowIDQuest)); Shot("quest_window"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDQuest); return 3f; });
        }
        if (only.Contains("clanwin"))                    // the clan window from its icon: its info texts ("Members: N / max") and a screenshot, closed again
        {
            steps.Add(() => { ClanWindow.section = "info"; ClanWindow.Redraw(); MenuClick(WindowId.WindowIDClan); return 8f; });
            steps.Add(() => { Texts("clan info", Named("openorbit_clan_window")); Shot("clanwin_info"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDClan); return 3f; });
        }
        if (only.Contains("rbars"))                      // a reactor on the map selected like a player (a click on it): its HP / shield bars and data
        {                                                // (ReactorVisual hides only the carrier's model)
            string rname = Arg("name", "-R01");
            steps.Add(() => { ClickNpc(rname, ArgF("frac", 0.2f)); return 3f; });
            steps.Add(() => { TargetReport("reactor"); Bars("reactor", SelectedShip()); Shot("reactor_selected"); return 1f; });
        }
        if (only.Contains("score"))                      // the event score box folded and opened by a click on its title (ScoreCollapse.cs)
        {
            steps.Add(() => { Log?.LogInfo("live check: score: " + ScoreCollapse.Report()); Shot("score_start"); return 1f; });
            steps.Add(() => { ScoreCollapse.ClickTitle(); return 1.5f; });
            steps.Add(() => { Log?.LogInfo("live check: score: after a title click " + ScoreCollapse.Report()); Shot("score_click1"); return 1f; });
            steps.Add(() => { ScoreCollapse.ClickTitle(); return 1.5f; });
            steps.Add(() => { Log?.LogInfo("live check: score: after a second click " + ScoreCollapse.Report()); Shot("score_click2"); return 1f; });
        }
        if (only.Contains("omega2"))                     // the Omega window's guards (OmegaWindowGuard.cs): state, then its icon twice like a player
        {
            steps.Add(() => { Log?.LogInfo("live check: omega2: " + OmegaWindowGuard.Report()); Shot("omega2_start"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 5f; });
            steps.Add(() => { Log?.LogInfo("live check: omega2: after its icon " + OmegaWindowGuard.Report()); Shot("omega2_icon"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 4f; });
            steps.Add(() => { Log?.LogInfo("live check: omega2: after the icon again " + OmegaWindowGuard.Report()); Shot("omega2_icon_again"); return 1f; });
        }
        if (only.Contains("omega3"))                     // the second guard: the window switched on past the window system (as live 2026-11-28,
        {                                                // "open False" yet on screen), caught, then its icon opens and closes it
            steps.Add(() => { if (!OmegaLoaded()) MenuClick(WindowId.WindowIDAssistant); return 5f; });
            steps.Add(() => { if (IsOpen(WindowId.WindowIDAssistant)) MenuClick(WindowId.WindowIDAssistant); return 11f; });   // past the guard's 10 s
            steps.Add(() =>
            {
                var t = OmegaRoot();
                t?.gameObject.SetActive(true);
                Log?.LogInfo("live check: omega3: window object switched on by hand (" + (t != null) + "); " + OmegaWindowGuard.Report());
                return 2f;
            });
            steps.Add(() => { Log?.LogInfo("live check: omega3: 2 s later " + OmegaWindowGuard.Report()); Shot("omega3_caught"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 5f; });
            steps.Add(() => { Log?.LogInfo("live check: omega3: after its icon " + OmegaWindowGuard.Report()); Shot("omega3_icon"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDAssistant); return 4f; });
            steps.Add(() => { Log?.LogInfo("live check: omega3: after the icon again " + OmegaWindowGuard.Report()); Shot("omega3_icon_again"); return 1f; });
        }
        if (only.Contains("buffs"))                      // the buff timers panel (BuffPanel.cs)
        {
            steps.Add(() => { Log?.LogInfo("live check: buffs: " + BuffPanel.Report()); Shot("buffs"); return 3f; });
            steps.Add(() => { Log?.LogInfo("live check: buffs 3 s later: " + BuffPanel.Report()); return 1f; });
        }
        if (only.Contains("labnote"))                    // the refinery Upgrade dialog's amount choices (UINoteSystem.GenerateNumbers with LabNoCap) for
        {                                                // a few ore counts, on a dialog object of its own
            steps.Add(() =>
            {
                foreach (int count in new[] { 2_000_000_000, 500_000_000, 7 })
                {
                    var note = new UINote();
                    note.ChickType = "upgrade";
                    note.NumStr = "123456";
                    note.Numbers = new Il2CppSystem.Collections.Generic.List<int>();
                    note.FilteredNumbers = new Il2CppSystem.Collections.Generic.List<int>();
                    var list = UINoteSystem.GenerateNumbers(note, count);
                    var shown = new List<string>();
                    if (list != null)
                        for (int i = 0; i < list.Count; i++)
                            shown.Add(list[i].ToString());
                    Log?.LogInfo($"live check: labnote ore {count}: choices [{string.Join(", ", shown)}], NumStr after '{note.NumStr}'");
                }
                return 1f;
            });
        }
        if (only.Contains("big"))                        // numbers above 2,147,483,647 (BigNumbers.cs, 2026-11-28): what the plugin holds, the hero's
        {                                                // shield (numbers, bar), an alien's ("npc") bar, the ship, P.E.T., hangar and Skylab windows
            string npc = Arg("npc", "");
            steps.Add(() => { CloseOthers(); Log?.LogInfo("live check: big: " + BigNumbers.Report()); Bars("hero", MyUnit()); return 1f; });
            steps.Add(() => { Texts("ship window", Window<UIShip>(WindowId.WindowIDShip)?.View?.UITransform); Shot("big_ship"); return 1f; });
            if (npc.Length > 0)
            {
                steps.Add(() => { ClickNpc(npc, ArgF("frac", 0.3f)); return 3f; });
                steps.Add(() => { TargetReport("big"); Bars("target", SelectedShip()); Shot("big_target"); return 1f; });
            }
            steps.Add(() => { MenuClick(WindowId.WindowIDPet); return 5f; });
            steps.Add(() => { Texts("pet window", Window<UIPet>(WindowId.WindowIDPet)?.View?.UITransform); Shot("big_pet"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDPet); return 3f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 9f; });
            steps.Add(() => { Texts("hangar", Window<UINewHangar>(WindowId.WindowIDNewHangar)?.View?.UITransform); Shot("big_hangar"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDNewHangar); return 3f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDSkylab); return 8f; });
            steps.Add(() => { Texts("skylab", Window<UISkylab>(WindowId.WindowIDSkylab)?.View?.UITransform); Shot("big_skylab"); return 1f; });
            steps.Add(() => { MenuClick(WindowId.WindowIDSkylab); return 3f; });
            steps.Add(() => { Log?.LogInfo("live check: big after: " + BigNumbers.Report()); Bars("hero after", MyUnit()); return 1f; });
        }
        if (only.Contains("assembly"))
        {
            steps.Add(() => { CloseOthers(); MenuClick(WindowId.WindowIDAssembly); return 7f; });
            steps.Add(() =>
            {
                var t = Window<UIAssembly>(WindowId.WindowIDAssembly)?.View?.TabUpgradeToggle;
                Log?.LogInfo("live check: assembly: upgrade tab " + (t != null));
                if (t != null)
                    t.isOn = true;
                return 5f;
            });
            steps.Add(() => { AssemblyReport(); Shot("assembly_upgrade"); return 1f; });
            steps.Add(() =>
            {
                var v = Window<UIAssembly>(WindowId.WindowIDAssembly)?.View;          // the target level's "+" pressed 40 times: where it stops
                for (int i = 0; i < 40 && v?.UpPlusButton != null; i++)
                    v.UpPlusButton.onClick.Invoke();
                return 2f;
            });
            steps.Add(() =>
            {
                var v = Window<UIAssembly>(WindowId.WindowIDAssembly)?.View;
                Log?.LogInfo($"live check: assembly: after 40 x '+': target '{(v?.UpLabelTMPInputField != null ? v.UpLabelTMPInputField.text : "-")}', time '{(v?.UpTimeTextTextMeshProUGUI != null ? v.UpTimeTextTextMeshProUGUI.text : "-")}'");
                AssemblyReport();
                Shot("assembly_max");
                return 1f;
            });
            steps.Add(() => { UIComponentSystem.CloseWindow(UI(), WindowId.WindowIDAssembly); return 2f; });
        }
    }

    // the background's cover of the view, two ways (live 2026-11-28: the main background layer is drawn additively, so a magenta clear
    // colour shone through the whole picture and could not tell an uncovered edge from dark space):
    //   * geometry: the main layer's screen part after Zoom's cover and the factor the view needs (Zoom.coverInfo of this very drawing);
    //   * picture: the world cameras' own picture (their own clear colour, no windows), the share of pixels of the bare clear colour overall
    //     and in the 8% bands along each edge (an uncovered edge: a band near 100%), saved quarter-size in the check's folder
    void Coverage(string tag)
    {
        int w = Math.Max(160, Screen.width / 4), h = Math.Max(90, Screen.height / 4);
        var cams = new List<Camera>();
        foreach (var c in Camera.allCameras)
            if (c != null && c.isActiveAndEnabled && (c.name ?? "").IndexOf("UI", StringComparison.OrdinalIgnoreCase) < 0 && c.targetTexture == null)
                cams.Add(c);
        cams.Sort((a, b) => a.depth.CompareTo(b.depth));
        if (cams.Count == 0)
        {
            Log?.LogWarning("live check: coverage: no world camera");
            return;
        }
        var rt = RenderTexture.GetTemporary(w, h, 24);
        var before = RenderTexture.active;
        var first = cams[0];
        Color32 clear = first.backgroundColor;
        try
        {
            Zoom.diagnose = true;
            Zoom.coverInfo = "no drawing of the world camera";
            foreach (var c in cams)
            {
                var old = c.targetTexture;
                c.targetTexture = rt;
                c.Render();
                c.targetTexture = old;
            }
            string geometry = Zoom.coverInfo;
            RenderTexture.active = rt;
            var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            tex.Apply();
            var px = tex.GetPixels32();
            int bx = Math.Max(1, w * 8 / 100), by = Math.Max(1, h * 8 / 100);
            long all = 0, left = 0, right = 0, top = 0, bottom = 0;
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    var p = px[y * w + x];
                    if (Math.Abs(p.r - clear.r) > 6 || Math.Abs(p.g - clear.g) > 6 || Math.Abs(p.b - clear.b) > 6)
                        continue;
                    all++;
                    if (x < bx) left++;
                    if (x >= w - bx) right++;
                    if (y < by) bottom++;                   // texture rows start at the bottom
                    if (y >= h - by) top++;
                }
            double P(long n, long of) => of > 0 ? 100.0 * n / of : 0;
            string line = FormattableString.Invariant($"bare clear colour {clear.r},{clear.g},{clear.b} ({first.clearFlags}): total {P(all, (long)w * h):0.00}%, left {P(left, (long)bx * h):0.0}%, right {P(right, (long)bx * h):0.0}%, top {P(top, (long)by * w):0.0}%, bottom {P(bottom, (long)by * w):0.0}%");
            Log?.LogInfo($"live check: coverage {tag} (map {MapLooks.CurrentMap}, zoom x{Zoom.factor:0.00}, cameras {string.Join("/", cams.ConvertAll(c => c.name))}): {geometry} | {line}");
            File.WriteAllBytes(Path.Combine(dir, $"{++shot:00}_cov_{tag}.png"), ImageConversion.EncodeToPNG(tex));
            UnityEngine.Object.Destroy(tex);
        }
        finally
        {
            Zoom.diagnose = false;
            RenderTexture.active = before;
            RenderTexture.ReleaseTemporary(rt);
        }
    }

    static void GgToggle(string name)
    {
        var v = Window<UIGalaxyGates>(WindowId.WindowIDGalaxyGates)?.View;
        Transform t = null;
        if (v != null)
            foreach (var x in v.UITransform.GetComponentsInChildren<Transform>(true))
                if (x != null && x.name == name)
                {
                    t = x;
                    break;
                }
        var tg = t != null ? t.GetComponent<UnityEngine.UI.Toggle>() : null;
        Log?.LogInfo($"live check: gg: toggle {name}: {(tg != null ? "found, active " + tg.gameObject.activeInHierarchy : "not found")}");
        if (tg != null)
        {
            tg.isOn = false;
            tg.isOn = true;
        }
    }

    static void GgReport(string when)
    {
        var w = Window<UIGalaxyGates>(WindowId.WindowIDGalaxyGates);
        var v = w?.View;
        if (v == null)
        {
            Log?.LogWarning("live check: gg: no window");
            return;
        }
        var com = w.GateCom;
        int buttons = 0;
        foreach (var x in v.UITransform.GetComponentsInChildren<Transform>(true))
            if (x != null && x.name.StartsWith("gateBtn", StringComparison.Ordinal))
                buttons++;
        string S(UnityEngine.UI.Image i) => i == null ? "-" : (i.sprite != null ? i.sprite.name : "no sprite") + (i.gameObject.activeInHierarchy ? "" : " (hidden)");
        Log?.LogInfo($"live check: gg {when}: open {IsOpen(WindowId.WindowIDGalaxyGates)}, buttons {buttons}, gate {(com != null ? com.DisplayedGateID : -1)}, " +
                     $"relations {(com?.RelationList != null ? com.RelationList.Count : -1)}, title '{(v.TitleTextMeshProUGUI != null ? Clip(v.TitleTextMeshProUGUI.text) : "-")}', " +
                     $"door {S(v.DoorImage)}, space {S(v.SpaceBgImage)}");
        // what draws as a plain white area (live 2026-11-28: a white rectangle over the 12th gate's door): visible graphics without a
        // picture of their own (Unity draws an Image without a sprite and a RawImage without a texture white)
        var b = new System.Text.StringBuilder($"live check: gg {when}: white graphics:");
        int n = 0;
        foreach (var g in v.UITransform.GetComponentsInChildren<UnityEngine.UI.Graphic>(false))
        {
            if (g == null || !g.enabled || g.color.a < 0.05f || g.TryCast<TMPro.TMP_Text>() != null)
                continue;
            var tex = g.mainTexture;
            string tn = tex != null ? tex.name ?? "" : "";
            if (tex != null && tn.IndexOf("white", StringComparison.OrdinalIgnoreCase) < 0 && tn.Length > 0)
                continue;
            var rt = g.rectTransform;
            string path = g.name;
            for (var p = g.transform.parent; p != null && p != v.UITransform && path.Length < 160; p = p.parent)
                path = p.name + "/" + path;
            b.Append(FormattableString.Invariant($" [{path} {g.GetIl2CppType().Name} {rt.rect.width:0}x{rt.rect.height:0} colour {g.color.r:0.##},{g.color.g:0.##},{g.color.b:0.##},{g.color.a:0.##} tex '{tn}']"));
            n++;
        }
        Log?.LogInfo(n > 0 ? b.ToString() : $"live check: gg {when}: no white graphics");
        // the door's own state and what is drawn around it (order: a later sibling is drawn over an earlier one)
        string G(UnityEngine.UI.Graphic g)
        {
            if (g == null)
                return "-";
            var rt = g.rectTransform;
            float a = 1f;
            for (var p = g.transform; p != null; p = p.parent)
            {
                var cg = p.GetComponent<CanvasGroup>();
                if (cg != null)
                    a *= cg.alpha;
            }
            var img = g.TryCast<UnityEngine.UI.Image>();
            return FormattableString.Invariant($"{g.name} active {g.gameObject.activeSelf}/{g.gameObject.activeInHierarchy} enabled {g.enabled} colour a {g.color.a:0.##} groups a {a:0.##} rect {rt.rect.width:0}x{rt.rect.height:0} scale {rt.lossyScale.x:0.###} sibling {g.transform.GetSiblingIndex()}/{(g.transform.parent != null ? g.transform.parent.childCount : 0)} sprite {(img?.sprite != null ? img.sprite.name : "-")} type {(img != null ? img.type.ToString() : "-")} fill {(img != null ? img.fillAmount : 1):0.##}");
        }
        var door = v.DoorImage;
        var dp = door != null ? door.transform.parent : null;
        var kids = new System.Text.StringBuilder();
        if (dp != null)
            for (int i = 0; i < dp.childCount; i++)
            {
                var c = dp.GetChild(i);
                kids.Append($" {i}:{c.name}{(c.gameObject.activeSelf ? "" : "(off)")}");
            }
        Log?.LogInfo($"live check: gg {when}: door {G(door)} | pre {G(v.DoorPreImage)} | mid {G(v.MidImage)} | space {G(v.SpaceBgImage)} | door parent '{(dp != null ? dp.name : "-")}' children:{kids}");
    }

    static bool IsOpen(WindowId id)
    {
        var ui = UI();
        UIBaseWindow bw = null;
        return ui != null && ui.AllWindowsDic != null && ui.AllWindowsDic.TryGetValue((int)id, out bw) && bw != null && bw.IsOpen;
    }

    static void Icons()
    {
        var mc = Window<UIMainCenterNew>(WindowId.WindowIDMainCenterNew);
        var b = new System.Text.StringBuilder("live check: icons:");
        if (mc?.MenuItemDic != null)
            foreach (var kv in mc.MenuItemDic)
                b.Append($" {kv.Key}{(kv.Value != null && kv.Value.activeInHierarchy ? "" : "(hidden)")}");
        if (mc?.WindowIdToConstants != null)
        {
            b.Append(" | windows:");
            foreach (var kv in mc.WindowIdToConstants)
                b.Append($" {kv.Key}={kv.Value}");
        }
        Log?.LogInfo(b.ToString());
    }

    // Russian texts that are on screen: letters their font (with its fallbacks) has no glyph for would show as squares
    static void Fonts(string under)
    {
        int texts = 0, bad = 0;
        var fonts = new HashSet<string>();
        foreach (var t in UnityEngine.Object.FindObjectsOfType<TMPro.TextMeshProUGUI>())
        {
            if (t == null || !t.isActiveAndEnabled || t.font == null || string.IsNullOrEmpty(t.text))
                continue;
            if (under != null)
            {
                bool inside = false;
                for (var p = t.transform; p != null && !inside; p = p.parent)
                    inside = (p.name ?? "").IndexOf(under, StringComparison.OrdinalIgnoreCase) >= 0;
                if (!inside)
                    continue;
            }
            string s = t.text;
            var missing = new System.Text.StringBuilder();
            bool ru = false;
            foreach (char c in s)
            {
                if (c < 'Ѐ' || c > 'ӿ')
                    continue;
                ru = true;
                if (!t.font.HasCharacter(c, true, true) && missing.ToString().IndexOf(c) < 0)
                    missing.Append(c);
            }
            if (!ru)
                continue;
            texts++;
            fonts.Add(t.font.name);
            if (missing.Length > 0)
            {
                bad++;
                if (bad <= 15)
                    Log?.LogWarning($"live check: fonts: '{Clip(s)}' in '{t.font.name}' ({t.name}) cannot draw {missing}");
            }
            else if (under != null && texts <= 40)
                Log?.LogInfo($"live check: fonts: '{Clip(s)}' in '{t.font.name}' ({t.name}) ok");
        }
        Log?.LogInfo($"live check: fonts{(under != null ? " under " + under : "")}: {texts} Russian texts, {bad} with letters the font cannot draw; fonts {string.Join(", ", fonts)}");
    }

    static string Clip(string s)
    {
        s = (s ?? "").Replace("\n", " ").Replace("\r", "");
        return s.Length > 60 ? s.Substring(0, 60) + "…" : s;
    }

    static Unit MyUnit() => Game.ZoneScene != null ? UnitHelper.GetMyUnitFromZoneScene(Game.ZoneScene) : null;

    static Vector3 HeroPos()
    {
        var h = MyUnit();
        return h != null && h.GameObject != null ? h.GameObject.transform.position : Vector3.zero;
    }

    // the nearest alien whose shown name has the text, clicked the way the client handles a click on space (a 2D raycast at the point,
    // then Opera2DComponentSystem.ClickIsEnemyOrPlayer with the hit)
    static void ClickNpc(string name, float frac)
    {
        var zone = Game.ZoneScene;
        var uc = zone != null ? UnitHelper.GetUnitComponentFromZoneScene(zone) : null;
        var npcs = uc != null ? UnitComponentSystem.GetNPCDict(uc) : null;
        Vector3 hp = HeroPos();
        GameObject best = null;
        string bestName = null;
        float bestD = float.MaxValue;
        int n = 0;
        if (npcs != null)
            foreach (var kv in npcs)
            {
                var u = kv.Value;
                if (u == null || u.GameObject == null)
                    continue;
                var sc = u.GetComponent<ShipComponent>();
                string un = sc != null && sc.Info != null && sc.Info.Username != null ? sc.Info.Username.Value : null;
                if (un == null || un.IndexOf(name, StringComparison.OrdinalIgnoreCase) < 0)
                    continue;
                n++;
                var go = u.GameObject;
                float d = (go.transform.position - hp).sqrMagnitude;
                if (d < bestD)
                {
                    bestD = d;
                    best = go;
                    bestName = un + " (key " + kv.Key + ")";
                }
            }
        Log?.LogInfo($"live check: click: {n} aliens named like '{name}' among {(npcs != null ? npcs.Count : -1)}; nearest {bestName ?? "-"} at {Mathf.Sqrt(bestD):0.#} from the hero");
        if (best != null)
            ClickAt(best, frac, bestName);
    }

    static void ClickAsset(string build, float frac)
    {
        var zone = Game.ZoneScene;
        var mi = zone != null ? zone.GetComponent<MapInfoComponent>() : null;
        if (mi == null || mi.BuildUnits == null)
        {
            Log?.LogWarning("live check: asset: no map info");
            return;
        }
        Vector3 hp = HeroPos();
        BuildUnit best = null;
        float bestD = float.MaxValue;
        var rows = new List<(float, string)>();
        foreach (var kv in mi.BuildUnits)
        {
            var bu = kv.Value;
            if (bu == null || bu.GameObject == null)
                continue;
            float d = (bu.GameObject.transform.position - hp).magnitude;
            string path = bu.ResPath ?? "";
            rows.Add((d, $"{kv.Key} asset {bu.AssetId} id {bu.GetUnitId()} '{path}' shown {bu.IsShowBuild()} {d:0.#}"));
            if (path.IndexOf(build, StringComparison.OrdinalIgnoreCase) < 0 || !bu.GameObject.activeInHierarchy)
                continue;
            if (d < bestD)
            {
                bestD = d;
                best = bu;
            }
        }
        rows.Sort((a, b) => a.Item1.CompareTo(b.Item1));
        var near = new List<string>();
        for (int i = 0; i < rows.Count && i < 12; i++)
            near.Add(rows[i].Item2);
        Log?.LogInfo($"live check: asset: {rows.Count} map assets; nearest: {string.Join(" | ", near)}");
        if (best == null)
            return;
        // a map asset is clicked through its own button (BuildGameObjectComponent.ClickBtn), not the space click's raycast
        var bgc = best.BuildGameObjectComponent;
        var btn = bgc != null ? bgc.ClickBtn : null;
        Log?.LogInfo($"live check: asset {best.AssetId} '{best.ResPath}': click button {(btn != null ? btn.name + " active " + btn.gameObject.activeInHierarchy + " interactable " + btn.interactable : "none")}");
        if (btn != null)
            btn.onClick.Invoke();
        else
            ClickAt(best.GameObject, frac, $"asset {best.AssetId} '{best.ResPath}'");
    }

    // a button or tab whose label has the text, under the objects whose name has "under", clicked like a player
    static void Press(string under, string text)
    {
        var hits = new List<string>();
        foreach (var t in UnityEngine.Object.FindObjectsOfType<TMPro.TextMeshProUGUI>())
        {
            if (t == null || !t.isActiveAndEnabled || string.IsNullOrEmpty(t.text) || t.text.IndexOf(text, StringComparison.OrdinalIgnoreCase) < 0)
                continue;
            bool inside = string.IsNullOrEmpty(under);
            for (var p = t.transform; p != null && !inside; p = p.parent)
                inside = (p.name ?? "").IndexOf(under, StringComparison.OrdinalIgnoreCase) >= 0;
            if (!inside)
                continue;
            var tg = t.GetComponentInParent<UnityEngine.UI.Toggle>();
            var b = t.GetComponentInParent<UnityEngine.UI.Button>();
            hits.Add($"'{Clip(t.text)}' ({t.name}) toggle {(tg != null ? tg.name : "-")} button {(b != null ? b.name : "-")}");
            if (tg != null)
            {
                tg.isOn = true;
                tg.onValueChanged.Invoke(true);
            }
            else if (b != null)
                b.onClick.Invoke();
            else
                continue;
            break;
        }
        Log?.LogInfo($"live check: press '{text}' under '{under}': {(hits.Count > 0 ? string.Join(" | ", hits) : "nothing found")}");
    }

    static void ClickAt(GameObject go, float frac, string what)
    {
        var cols = go.GetComponentsInChildren<Collider2D>(true);
        var b = new System.Text.StringBuilder($"live check: click on {what}: '{go.name}' at {go.transform.position}, colliders:");
        Collider2D col = null;
        foreach (var c in cols)
        {
            if (c == null)
                continue;
            var cc = c.TryCast<CircleCollider2D>();
            b.Append($" [{c.gameObject.name} {c.GetIl2CppType().Name} on {c.enabled}/{c.gameObject.activeInHierarchy}" +
                     (cc != null ? $" radius {cc.radius} scale {cc.transform.lossyScale.x:0.###}" : "") + $" bounds {c.bounds.extents}]");
            if (col == null && c.enabled && c.gameObject.activeInHierarchy)
                col = c;
        }
        Log?.LogInfo(b.ToString());
        Vector3 center = col != null ? col.bounds.center : go.transform.position;
        float r = col != null ? Math.Max(col.bounds.extents.x, col.bounds.extents.y) : 0f;
        var point = new Vector2(center.x + r * frac, center.y);
        var hits = Physics2D.RaycastAll(point, Vector2.zero);
        Log?.LogInfo($"live check: click: raycast at {point} ({frac:0.##} of the radius {r:0.###} from the centre): {hits.Length} hits");
        RaycastHit2D? mine = null;
        for (int i = 0; i < hits.Length; i++)
        {
            var h = hits[i];
            var hc = h.collider;
            if (hc == null)
                continue;
            bool own = hc.transform.IsChildOf(go.transform) || go.transform.IsChildOf(hc.transform);
            Log?.LogInfo($"live check: click: hit '{hc.gameObject.name}' (parent {(hc.transform.parent != null ? hc.transform.parent.name : "-")}) {(own ? "= the target" : "")}");
            if (own && mine == null)
                mine = h;
        }
        if (mine == null)
        {
            Log?.LogWarning("live check: click: the target was not hit");
            return;
        }
        var opera = OperaManagerHelper.GetOperaComponent2D();
        Opera2DComponentSystem.ClickIsEnemyOrPlayer(opera, mine.Value);
        Log?.LogInfo("live check: click: handled by ClickIsEnemyOrPlayer");
    }

    static string TargetText()
    {
        try
        {
            var t = UnitHelper.Target;
            return t != null ? t.GetUnitType() + " " + t.GetUnitId() : "none";
        }
        catch (Exception e)
        {
            return "? (" + e.GetType().Name + ")";
        }
    }

    static void TargetReport(string when)
    {
        var t = UnitHelper.Target;
        string ship = "-";
        if (t != null && t.GetUnitType() != EnumUnitType.Build)          // GetSelectedShip casts the target to a ship (a station throws)
        {
            var s = UnitHelper.GetSelectedShip();
            ship = s != null ? s.Id.ToString() : "none";
        }
        Log?.LogInfo($"live check: target {when}: {(t != null ? t.GetUnitType() + " " + t.GetUnitId() : "none")}, selected ship {ship}");
        var bu = t?.TryCast<BuildUnit>();
        if (bu != null)
        {
            try
            {
                AssetInfo(bu, when);
            }
            catch (Exception e)
            {
                Log?.LogWarning($"live check: asset {when}: the target is a station of a map left behind ({e.GetType().Name})");
            }
        }
    }

    static Unit SelectedShip()
    {
        var t = UnitHelper.Target;
        return t != null && t.GetUnitType() != EnumUnitType.Build ? UnitHelper.GetSelectedShip() : null;
    }

    // a ship's shield and hit points as the client holds them (NumericComponent: 10051 / 10061 shield, 10011 / 10021 hit points) and its bars
    static void Bars(string label, Unit u)
    {
        if (u == null)
        {
            Log?.LogInfo($"live check: bars {label}: no ship");
            return;
        }
        var n = u.GetComponent<NumericComponent>();
        var d = u.GetComponent<UnitDataComponent>();
        long N(int k) => n != null ? NumericComponentSystem.GetAsLong(n, k) : -1;
        string Img(UnityEngine.UI.Image i) => i == null ? "none" : $"fill {i.fillAmount:0.###} on {i.isActiveAndEnabled}";
        Log?.LogInfo($"live check: bars {label} {u.Id}: shield {N(10051)} / {N(10061)}, HP {N(10011)} / {N(10021)}, " +
                     $"bars: shield {Img(d?.ShieldDisplay)}, HP {Img(d?.HealthDisplay)}");
    }

    // a selected map asset's info component: where its HP / shield bars are and whether they show
    static void AssetInfo(BuildUnit bu, string when)
    {
        var d = bu.GetComponent<UnitDataComponent>();
        bool On(GameObject g) => g != null && g.activeInHierarchy;
        string Img(UnityEngine.UI.Image i) => i == null ? "none" : $"{i.name} fill {i.fillAmount:0.##} on {i.isActiveAndEnabled}";
        if (d == null)
        {
            var kinds = new List<string>();
            var names = new List<string>();
            foreach (var tr in bu.GameObject.GetComponentsInChildren<Transform>(true))
                if (names.Count < 30)
                    names.Add(tr.name + (tr.gameObject.activeInHierarchy ? "" : "(off)"));
            Log?.LogInfo($"live check: asset {bu.AssetId} {when}: no UnitDataComponent on the asset entity; objects: {string.Join(", ", names)}");
            return;
        }
        Log?.LogInfo($"live check: asset {bu.AssetId} {when}: info component: Obj {On(d.Obj)}, top {On(d.TopDisplay)}, health info {On(d.HealthInfoDisplay)}, " +
                     $"ship info {On(d.ShipInfoDisplay)}, HP {Img(d.HealthDisplay)}, shield {Img(d.ShieldDisplay)}, lock type {d.LockType}, " +
                     $"lock obj {On(d.LockObj)}, name '{(d.NameLable != null ? d.NameLable.text : "-")}'");
    }

    void ShopTab(string want)
    {
        var shop = Window<UIShop>(WindowId.WindowIDShop);
        if (shop == null || shop.ToggleList == null)
        {
            Log?.LogWarning("live check: shop: no window");
            return;
        }
        var names = new List<string>();
        UnityEngine.UI.Toggle pick = null;
        for (int i = 0; i < shop.ToggleList.Count; i++)
        {
            var t = shop.ToggleList[i];
            if (t == null)
                continue;
            string label = "";
            foreach (var tx in t.GetComponentsInChildren<TMPro.TextMeshProUGUI>(true))
                if (tx != null && !string.IsNullOrEmpty(tx.text))
                    label += tx.text + " ";
            names.Add($"{i}:{t.name}:{label.Trim()}");
            if (pick == null && (t.name.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0 || label.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0))
                pick = t;
        }
        Log?.LogInfo($"live check: shop: tabs {string.Join(" | ", names)}; current {shop.CurrentTab}; '{want}' -> {(pick != null ? pick.name : "none")}");
        if (pick != null)
        {
            pick.isOn = false;
            pick.isOn = true;
        }
    }

    // the tab's items are the children of the item grid (ButtonList stays empty in 1.1.119): each clicked through its own Button until the
    // wanted one is selected
    void ShopItem(string loot)
    {
        var shop = Window<UIShop>(WindowId.WindowIDShop);
        var grid = shop?.View?.ItemContentGridLayoutGroup;
        if (grid == null)
        {
            Log?.LogWarning("live check: shop: no item grid");
            return;
        }
        var seen = new List<string>();
        var t = grid.transform;
        Transform picked = null;
        for (int i = 0; i < t.childCount; i++)
        {
            var ch = t.GetChild(i);
            if (ch == null || !ch.gameObject.activeInHierarchy)
                continue;
            var button = ch.GetComponentInChildren<UnityEngine.UI.Button>(true);
            if (button == null)
                continue;
            button.onClick.Invoke();
            seen.Add(shop.ClickLootId);
            if (string.IsNullOrEmpty(loot) || shop.ClickLootId == loot)
            {
                picked = ch;
                break;
            }
        }
        string tile = "", scrolled = "no";
        if (picked != null)
        {
            foreach (var tx in picked.GetComponentsInChildren<TMPro.TextMeshProUGUI>(true))
                if (tx != null && !string.IsNullOrEmpty(tx.text))
                    tile += (tile.Length > 0 ? " | " : "") + Clip(tx.text);
            // the picked tile scrolled into view: one far down the tab stayed out of the screenshots (UGS-HP01, 2026-12-05)
            var sr = picked.GetComponentInParent<UnityEngine.UI.ScrollRect>();
            var content = sr != null ? sr.content : null;
            var view = sr == null ? null : sr.viewport != null ? sr.viewport : sr.GetComponent<RectTransform>();
            if (content != null && view != null)
            {
                Canvas.ForceUpdateCanvases();
                float room = content.rect.height - view.rect.height;
                if (room > 0f)
                {
                    float fromTop = content.rect.yMax - content.InverseTransformPoint(picked.position).y;
                    sr.verticalNormalizedPosition = Mathf.Clamp01(1f - (fromTop - view.rect.height / 2f) / room);
                    scrolled = sr.verticalNormalizedPosition.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture);
                }
            }
        }
        Log?.LogInfo($"live check: shop: tab {shop.CurrentTab}, {t.childCount} items in the grid, clicked {string.Join(",", seen)}; now {shop.ClickLootId}; " +
                     $"its tile '{tile}', scrolled to {scrolled}");
    }

    static void ShopReport(string what)
    {
        var shop = Window<UIShop>(WindowId.WindowIDShop);
        var v = shop?.View;
        if (v == null)
            return;
        string T(TMPro.TextMeshProUGUI t) => t != null ? Clip(t.text) : "-";
        bool On(Component c) => c != null && c.gameObject.activeInHierarchy;
        Log?.LogInfo($"live check: shop {what}: item {shop.ClickLootId} cost '{shop.ShopItemInfo?.cost}', name '{T(v.RightNameTextTextMeshProUGUI)}', " +
                     $"price '{T(v.RightPriceTextTextMeshProUGUI)}', mid price '{T(v.MidPriceTextTextMeshProUGUI)}', amount '{(v.QuantityPanelInputFieldTMPInputField != null ? v.QuantityPanelInputFieldTMPInputField.text : "-")}', " +
                     $"subscribe button shown {On(v.RightSubscribeBtnTransform)}, buy shown {On(v.RightBuyBtnButton)}");
    }

    // every visible text under a window (TMP and the old UI Text): path, text; in pieces of 25 so the log lines stay readable
    static void Texts(string label, Transform root)
    {
        if (root == null)
        {
            Log?.LogWarning($"live check: texts {label}: no window");
            return;
        }
        var rows = new List<string>();
        foreach (var g in root.GetComponentsInChildren<UnityEngine.UI.Graphic>(false))
        {
            if (g == null || !g.isActiveAndEnabled)
                continue;
            string s = null;
            var tmp = g.TryCast<TMPro.TMP_Text>();
            if (tmp != null)
                s = tmp.text;
            else
            {
                var ut = g.TryCast<UnityEngine.UI.Text>();
                if (ut != null)
                    s = ut.text;
            }
            if (string.IsNullOrWhiteSpace(s))
                continue;
            string path = g.name;
            var p = g.transform.parent;
            for (int i = 0; i < 2 && p != null && p != root; i++, p = p.parent)
                path = p.name + "/" + path;
            rows.Add($"{path}='{Clip(s)}'");
        }
        Log?.LogInfo($"live check: texts {label}: {rows.Count} texts");
        for (int i = 0; i < rows.Count; i += 25)
            Log?.LogInfo($"live check: texts {label} [{i}]: " + string.Join(" | ", rows.GetRange(i, Math.Min(25, rows.Count - i))));
    }

    static Transform Named(string name)
    {
        var go = GameObject.Find(name);
        if (go != null)
            return go.transform;
        foreach (var t in UnityEngine.Object.FindObjectsOfType<RectTransform>(true))
            if (t != null && t.name == name)
                return t;
        return null;
    }

    static void AssemblyReport()
    {
        var a = Window<UIAssembly>(WindowId.WindowIDAssembly);
        var v = a?.View;
        if (v == null)
        {
            Log?.LogWarning("live check: assembly: no window");
            return;
        }
        var texts = new List<string>();
        if (v.UpgradeBGTransform != null)
            foreach (var t in v.UpgradeBGTransform.GetComponentsInChildren<TMPro.TextMeshProUGUI>())
                if (t != null && t.isActiveAndEnabled && !string.IsNullOrEmpty(t.text) && texts.Count < 40)
                    texts.Add(Clip(t.text));
        Log?.LogInfo($"live check: assembly: upgrade shown {(v.UpgradeBGTransform != null && v.UpgradeBGTransform.gameObject.activeInHierarchy)}, level '{(v.LevelTextTextMeshProUGUI != null ? v.LevelTextTextMeshProUGUI.text : "-")}', texts: {string.Join(" | ", texts)}");
    }

    static string DispatchState()
    {
        var v = Window<UIDispatch>(WindowId.WindowIDDispatch)?.View;
        if (v == null)
            return "window not open";
        bool On(Component c) => c != null && c.gameObject.activeInHierarchy;
        return $"gate tab visible {On(v.GateBtnButton)}, gate selected {On(v.GateBtnSelectImgImage)}, retriever tab visible {On(v.RetrieverBtnButton)}, " +
               $"retriever selected {On(v.RetrieverBtnSelectImgImage)}";
    }

    List<float> frames;
    float perfSec = 120f, perfStart;
    int perfShots = 4;

    void PerfReport()
    {
        // the client's side of a crowd: FPS and how many frames stalled (a server stall shows as ships freezing, not as slow frames)
        var f = frames ?? new List<float>();
        frames = null;
        var ms = new List<double>(f.Count);
        double total = 0;
        foreach (float x in f)
        {
            ms.Add(x * 1000.0);
            total += x;
        }
        ms.Sort();
        double Q(double q) => ms.Count == 0 ? 0 : ms[Math.Min(ms.Count - 1, (int)(q * ms.Count))];
        int Over(double t) { int n = 0; foreach (double x in ms) if (x > t) n++; return n; }
        string json = "{" + string.Join(", ", new[] {           // invariant: a Russian Windows wrote "181,0" (not JSON)
            FormattableString.Invariant($"\"seconds\": {total:0.0}"), $"\"frames\": {ms.Count}",
            FormattableString.Invariant($"\"fps_avg\": {(total > 0 ? ms.Count / total : 0):0.0}"),
            FormattableString.Invariant($"\"frame_ms_median\": {Q(0.5):0.0}"), FormattableString.Invariant($"\"frame_ms_p95\": {Q(0.95):0.0}"),
            FormattableString.Invariant($"\"frame_ms_p99\": {Q(0.99):0.0}"),
            FormattableString.Invariant($"\"frame_ms_max\": {(ms.Count > 0 ? ms[ms.Count - 1] : 0):0.0}"), $"\"frames_over_50ms\": {Over(50)}",
            $"\"frames_over_100ms\": {Over(100)}", $"\"frames_over_250ms\": {Over(250)}",
            $"\"screen\": \"{Screen.width}x{Screen.height}\"" }) + "}";
        File.WriteAllText(Path.Combine(dir, "perf.json"), json);
        Log?.LogInfo("live check: perf " + json);
    }

    static UIComponent UI()
    {
        var scene = Game.ZoneScene;                  // the windows live on the zone scene (1.1.117's ShowGmWindow), not on Game.Scene
        return scene != null ? scene.GetComponent<UIComponent>() : null;
    }

    static T Window<T>(WindowId id) where T : Entity
    {
        var ui = UI();
        if (ui == null || ui.AllWindowsDic == null)
            return null;
        UIBaseWindow bw = null;
        if (!ui.AllWindowsDic.TryGetValue((int)id, out bw) || bw == null)
            return null;
        return bw.GetComponent<T>();
    }

    static void Show(WindowId id)
    {
        UIComponentSystem.ShowWindow(UI(), id, null);
        Log?.LogInfo("live check: window " + id + " asked to open");
    }

    static Transform OmegaRoot()
    {
        var ui = UI();
        if (ui?.AllWindowsDic != null)
            foreach (var kv in ui.AllWindowsDic)
                if ((WindowId)kv.Key == WindowId.WindowIDAssistant)
                    return kv.Value?.UITransform;
        return null;
    }

    static bool OmegaLoaded() => OmegaRoot() != null;

    // the client's performance monitor (Tayx Graphy) objects and which are on (the "kamif" part)
    static string Graphy()
    {
        var parts = new List<string>();
        foreach (var go in Resources.FindObjectsOfTypeAll<GameObject>())
        {
            if (go == null || !go.name.Contains("Graphy") || go.transform.parent != null && go.transform.parent.name.Contains("Graphy"))
                continue;
            var kids = new List<string>();
            for (int i = 0; i < go.transform.childCount; i++)
            {
                var c = go.transform.GetChild(i).gameObject;
                kids.Add(c.name + (c.activeSelf ? " on" : " off"));
            }
            parts.Add($"{go.name} {(go.activeInHierarchy ? "on" : "off")} [{string.Join(", ", kids)}]");
        }
        return parts.Count > 0 ? "monitor: " + string.Join("; ", parts) : "no monitor object";
    }

    // every window made see-through for a screenshot of the ship itself and shown again (the fx and kami parts: closing them through their
    // icons can open a window the client counts as open but does not show, live 2026-11-28 Dispatch). A CanvasGroup's alpha on WindowRoot,
    // not the object switched off: switched off and on, the client no longer drew its HUD windows until a restart (live 2026-11-28)
    static CanvasGroup hideGroup;
    static bool hideAdded;
    static float hideAlpha = 1f;

    static void HideWindows(bool hide)
    {
        var go = GameObject.Find("WindowRoot");
        if (hide && go != null && hideGroup == null)
        {
            hideGroup = go.GetComponent<CanvasGroup>();
            hideAdded = hideGroup == null;
            if (hideAdded)
                hideGroup = go.AddComponent<CanvasGroup>();
            hideAlpha = hideGroup.alpha;
            hideGroup.alpha = 0f;
        }
        else if (!hide && hideGroup != null)
        {
            if (hideAdded)
                UnityEngine.Object.Destroy(hideGroup);
            else
                hideGroup.alpha = hideAlpha;
            hideGroup = null;
        }
        Log?.LogInfo("live check: windows " + (hide ? "hidden" : "shown") + (go == null ? " (no WindowRoot)" : ""));
    }

    // the client's open windows other than the HUD ones are closed (live 2026-11-23: the saved autopilot window covered the ship)
    static void CloseOthers()
    {
        var ui = UI();
        if (ui == null || ui.AllWindowsDic == null)
            return;
        var keep = new HashSet<WindowId> { WindowId.WindowIDMainCenterNew, WindowId.WindowIDUser, WindowId.WindowIDShip, WindowId.WindowIDMiniMapNew,
            WindowId.WindowIDLog, WindowId.WindowIDChat, WindowId.WindowIDGroup };
        var close = new List<WindowId>();
        var unseen = new List<WindowId>();
        foreach (var kv in ui.AllWindowsDic)
            if (kv.Value != null && kv.Value.IsOpen && !keep.Contains((WindowId)kv.Key))
            {
                // counted as open but not on screen (not under WindowRoot or switched off): left alone, its icon would open it (live
                // 2026-11-28: the Dispatch window, then saved as open in the copy and back at every login of the check)
                var t = kv.Value.UITransform;
                bool shown = t != null && t.gameObject.activeInHierarchy;
                for (var p = t; shown && p != null && p.name != "WindowRoot"; p = p.parent)
                    shown = p.parent != null;
                (shown ? close : unseen).Add((WindowId)kv.Key);
            }
        if (unseen.Count > 0)
            Log?.LogInfo("live check: open but not on screen, left alone: " + string.Join(", ", unseen));
        // a window with a top-menu icon is closed with its icon like a player (live 2026-11-27: CloseWindow left the menu's state "open",
        // the client opened that window again at the next login and the next icon click only "closed" it)
        var mc = Window<UIMainCenterNew>(WindowId.WindowIDMainCenterNew);
        close.Remove(WindowId.WindowIDAssistant);           // live 2026-11-28: after the guard skipped its showing it counts as open; its icon would open it
        foreach (var id in close)
        {
            string item = null;
            if (mc?.WindowIdToConstants != null && mc.WindowIdToConstants.TryGetValue(id, out item) && item != null)
                MenuClick(id);
            if (IsOpen(id))
                UIComponentSystem.CloseWindow(ui, id);
        }
        Log?.LogInfo("live check: closed " + string.Join(", ", close));
    }

    // a top-menu item clicked through its own Button, also one without a client window of its own (the plugin's "reactors")
    static void ItemClick(string item)
    {
        var mc = Window<UIMainCenterNew>(WindowId.WindowIDMainCenterNew);
        GameObject go = null;
        if (mc == null || mc.MenuItemDic == null || !mc.MenuItemDic.TryGetValue(item, out go) || go == null)
        {
            Log?.LogWarning("live check: no menu icon " + item);
            return;
        }
        var button = go.GetComponentInChildren<UnityEngine.UI.Button>(true);
        Log?.LogInfo($"live check: menu icon {item}: active {go.activeInHierarchy}, button {button != null}");
        if (button != null)
            button.onClick.Invoke();
    }

    // the player's way (live 2026-11-23: windows opened with UIComponentSystem.ShowWindow stayed on a 0x0 world-space canvas without a
    // camera, unseen): the window's icon in the top menu, clicked through its own Button (CreateMenuItem: UIHelper.AddListener ->
    // UIMainCenterNewSystem.OnClickMenuBtn); the icon of a window comes from the menu's own maps (WindowIdToConstants, MenuItemDic)
    static void MenuClick(WindowId id)
    {
        var mc = Window<UIMainCenterNew>(WindowId.WindowIDMainCenterNew);
        if (mc == null || mc.WindowIdToConstants == null || mc.MenuItemDic == null)
        {
            Log?.LogWarning("live check: no top menu");
            return;
        }
        string item = null;
        GameObject go = null;
        if (!mc.WindowIdToConstants.TryGetValue(id, out item) || item == null || !mc.MenuItemDic.TryGetValue(item, out go) || go == null)
        {
            var icons = new List<string>();
            foreach (var k in mc.MenuItemDic.Keys)
                icons.Add(k);
            Log?.LogWarning($"live check: menu: no icon for {id} (item {item ?? "-"}; icons: {string.Join(",", icons)})");
            return;
        }
        var button = go.GetComponentInChildren<UnityEngine.UI.Button>(true);
        Log?.LogInfo($"live check: menu icon {item} for {id}: {go.name} active {go.activeInHierarchy}, button {button != null}");
        if (button != null)
            button.onClick.Invoke();
    }

    void Shot(string name)
    {
        string p = Path.Combine(dir, $"{++shot:00}_{name}.png");
        ScreenCapture.CaptureScreenshot(p);
        string c = Path.Combine(dir, $"{shot:00}_{name}_cameras.png");
        try
        {
            CameraShot(c);
        }
        catch (Exception e)
        {
            Log?.LogWarning("live check: camera picture: " + e.Message);
        }
        Log?.LogInfo("live check: screenshot " + p + " (+ cameras)");
    }

    // the cameras' own picture (live 2026-11-23: ScreenCapture had the world and the screen-space HUD but never the windows, which are
    // world-space canvases on layer 5 drawn by UICamera): every camera in depth order into one texture
    static void CameraShot(string path)
    {
        int w = Screen.width, h = Screen.height;
        var cams = new List<Camera>();
        foreach (var cam in Camera.allCameras)
            cams.Add(cam);
        cams.Sort((a, b) => a.depth.CompareTo(b.depth));
        var rt = RenderTexture.GetTemporary(w, h, 24);
        var before = RenderTexture.active;
        try
        {
            foreach (var cam in cams)
            {
                var old = cam.targetTexture;
                cam.targetTexture = rt;
                cam.Render();
                cam.targetTexture = old;
            }
            RenderTexture.active = rt;
            var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            tex.Apply();
            byte[] png = ImageConversion.EncodeToPNG(tex);
            File.WriteAllBytes(path, png);
            UnityEngine.Object.Destroy(tex);
        }
        finally
        {
            RenderTexture.active = before;
            RenderTexture.ReleaseTemporary(rt);
        }
    }

    // where a window's objects are and whether they can be seen (live 2026-11-23: the windows opened, the client worked with them, but
    // the game's own screenshots showed only the HUD): the topmost objects whose name contains the text
    static void Where(string part)
    {
        var b = new System.Text.StringBuilder($"live check: where {part}: timeScale {Time.timeScale}, focused {Application.isFocused}, screen {Screen.width}x{Screen.height}");
        int found = 0;
        foreach (var t in UnityEngine.Object.FindObjectsOfType<RectTransform>(true))
        {
            string n = t != null ? t.name ?? "" : "";
            if (n.IndexOf(part, StringComparison.OrdinalIgnoreCase) < 0
                || (t.parent != null && (t.parent.name ?? "").IndexOf(part, StringComparison.OrdinalIgnoreCase) >= 0))
                continue;
            if (++found > 4)
                break;
            float alpha = 1f;
            for (Transform p = t; p != null; p = p.parent)
            {
                var g = p.GetComponent<CanvasGroup>();
                if (g != null)
                    alpha *= g.alpha;
            }
            var c = t.GetComponentInParent<Canvas>();
            b.Append($" [{n} active {t.gameObject.activeInHierarchy} layer {t.gameObject.layer} pos {t.position} scale {t.lossyScale} size {t.rect.size} alpha {alpha:0.##}");
            b.Append(" parent " + (t.parent != null ? t.parent.name : "-"));
            if (c != null)
            {
                var cam = c.worldCamera;
                b.Append($" canvas {c.name} on {c.enabled} {c.renderMode} order {c.sortingOrder}");
                b.Append(cam != null ? $" camera {cam.name} on {cam.enabled} mask {cam.cullingMask} depth {cam.depth}" : " no camera");
                var root = c.rootCanvas;
                if (root != null)
                {
                    var rc = root.worldCamera;
                    var rt = root.GetComponent<RectTransform>();
                    b.Append($" root {root.name} {root.renderMode} order {root.sortingOrder} size {(rt != null ? rt.rect.size.ToString() : "-")}");
                    b.Append(rc != null ? $" camera {rc.name} on {rc.enabled} target {(rc.targetTexture != null ? rc.targetTexture.name : "screen")}" : " no camera");
                }
            }
            b.Append(']');
        }
        if (found == 0)
            b.Append(" none");
        Log?.LogInfo(b.ToString());
    }

    // the cameras drawing this frame: a window's canvas camera that draws into a texture would explain windows missing on the screenshots
    static void Cameras()
    {
        var b = new System.Text.StringBuilder("live check: cameras:");
        foreach (var cam in Camera.allCameras)
            b.Append($" [{cam.name} depth {cam.depth} mask {cam.cullingMask} target {(cam.targetTexture != null ? cam.targetTexture.name : "screen")}" +
                     $" ortho {cam.orthographic} rect {cam.rect}]");
        Log?.LogInfo(b.ToString());
    }

    static string Effect(net.bigpoint.darkorbit.com.module.porting.hangar.HangarShipEquipmentInventoryItem it)
    {
        if (it == null)
            return "-";
        string id = "?", lv = "?";
        if (it.extAttributes != null)
            foreach (var a in it.extAttributes)
            {
                if (a.param0 == "xenoEffectId") id = a.param1;
                if (a.param0 == "xenoEffectLevel") lv = a.param1;
            }
        return $"{it.lootId} level {it.level} hangar {it.hangarId} effect {id}/{lv}";
    }

    void Report(string what)
    {
        var x = Window<UIXenoResonator>(WindowId.WindowIDXenoResonator);
        if (x == null)
        {
            Log?.LogWarning($"live check: {what}: no resonator window entity");
            return;
        }
        var sel = x.Selection;
        int n = sel != null && sel.Items != null ? sel.Items.Count : -1;
        Log?.LogInfo($"live check: {what}: open {x.IsOpen}, busy {x.Busy}, ready {sel?.Ready}, items {n}, selected {sel?.SelectedItemId}" +
                     $" [{Effect(sel?.SelectedItem)}], materials {x.Materials?.Items?.Count} selected {x.Materials?.SelectedLootId}");
    }

    void SelectResonator(long id)
    {
        var x = Window<UIXenoResonator>(WindowId.WindowIDXenoResonator);
        var sel = x?.Selection;
        if (sel == null || sel.Types == null)
        {
            Log?.LogWarning("live check: no selection state");
            return;
        }
        bool ok = false;
        for (int i = 0; i < sel.Types.Count && !ok; i++)
        {
            sel.SelectType(sel.Types[i]);
            ok = sel.SelectItem(id);
        }
        UIXenoResonatorSystem.RefreshXenoResonator(x, true);
        Log?.LogInfo($"live check: select {id}: {ok}");
    }

    void Effect(string material)
    {
        var x = Window<UIXenoResonator>(WindowId.WindowIDXenoResonator);
        if (x == null)
            return;
        bool picked = x.Materials.Toggle(material);
        Log?.LogInfo($"live check: material {material}: {picked} (selected {x.Materials.SelectedLootId})");
        UIXenoResonatorSystem.SendXenoEffectRequest(x);
        Log?.LogInfo($"live check: effect request sent: pending {x.Effect?.Pending}");
    }

    // the window's recycle button: the client checks the item against its recycling recipe (CanDisassemble), remembers it
    // (DisassemblyConfirmationItemId) and asks "recycle?"; without this the confirmation's request sends nothing (live 2026-11-23)
    void RecycleButton()
    {
        var x = Window<UIXenoResonator>(WindowId.WindowIDXenoResonator);
        if (x == null)
            return;
        var item = x.Selection?.SelectedItem;
        var recipe = UIXenoResonatorSystem.GetXenoDisassemblyRecipe(x);
        bool can = item != null && recipe != null && XenoResonatorDisassemblyState.CanDisassemble(item, recipe);
        UIXenoResonatorSystem.ShowXenoDisassemblyConfirmation(x);
        Log?.LogInfo($"live check: recycle button: [{Effect(item)}], recipe {recipe != null}, can {can}, confirmation for {x.DisassemblyConfirmationItemId}");
    }

    // the confirmation's OK button: the request goes out only for the item the confirmation remembered
    void RecycleConfirm()
    {
        var x = Window<UIXenoResonator>(WindowId.WindowIDXenoResonator);
        if (x == null)
            return;
        UIXenoResonatorSystem.SendXenoDisassemblyRequest(x);
        Log?.LogInfo($"live check: recycling confirmed: pending {x.Disassembly?.Pending}, item {x.Disassembly?.ItemId}");
    }

    void XenoTab()
    {
        var sy = Window<UISynthesis>(WindowId.WindowIDSynthesis);
        if (sy == null)
        {
            Log?.LogWarning("live check: no Synthesis window entity");
            return;
        }
        UISynthesisSystem.ChickTab(sy, "xeno_resonator", true, true);
        Log?.LogInfo($"live check: Synthesis tab {sy.CurrentTab}, type {sy.CurrentType}");
    }

    void Upgrade()
    {
        var sy = Window<UISynthesis>(WindowId.WindowIDSynthesis);
        if (sy == null)
            return;
        UISynthesisSystem.SelectXenoTargetLevel(sy, 0, true, false);
        var up = sy.XenoUpgrade;
        var toggled = new List<string>();
        foreach (long id in cs)
            toggled.Add(id + ":" + up.Toggle(id));
        Log?.LogInfo($"live check: synthesis target {up.TargetLevel}, main {up.MainItemId}, picked {string.Join(" ", toggled)}, can {up.CanUpgrade}");
        UISynthesisSystem.SendXenoUpgradeRequest(sy);
        Log?.LogInfo($"live check: synthesis sent: pending {up.UpgradePending}");
    }

    void DrivesTab()
    {
        var hg = Window<UINewHangar>(WindowId.WindowIDNewHangar);
        if (hg == null)
        {
            Log?.LogWarning("live check: no hangar window entity");
            return;
        }
        UINewHangarSystem.OnClickTab(hg, "drives", true, false);
        Log?.LogInfo("live check: hangar drives tab");
    }
}
