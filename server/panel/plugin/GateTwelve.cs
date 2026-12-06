// The Hermes Gate as the 12th gate of the client's Galaxy Gates window (user request 2026-11-27: "Добавь в игру 12 порт а не только в панели
// ... добавить двенадцатый порт в окно к другим 11"). The 1.1.119 client knows 11 gates:
//   * GalaxyGateComponentSystem.InitApplicationModesList: mode -> id (alpha 201 ... streuner 19) in GalaxyGateComponent.ApplicationModes;
//   * GalaxyGateBuilderModel: one GalaxyGateBuilderAssets (multiplier, probabilities, rewards) and one RelationData {GateId, Name, State,
//     Assets} per gate in RelationList; the window's toggle n selects RelationList[n] (UIGalaxyGatesSystem.OnClickGate -> SetGate);
//   * GetGateMaxPartsCount / GetGateTotalWaves: a switch up to id 19; GetGateVo: the gate's data from GalaxyGateComponent.Gates;
//   * the prefab's 11 toggles (_groupGate: gateBtn0 ... gateBtn10).
// This adds mode "hermes" = 20, 264 parts and 15 waves, a GateVo when the client has none, and a 12th toggle (a copy of gateBtn10) that
// selects gate 20 the way OnClickGate selects the others (SetGate, then the window's own Ref* methods with the gate's data). Live check
// 2026-11-28: a RelationData added to RelationList reached the client's list as a pointer (the interop passes this struct boxed), the window
// then read a pointer as the gate id; so no relation is added and the 12th toggle does not go through OnClickGate. The client has no part
// pictures for it: the door is Dark Dominion's Hermes Gate picture (BepInEx/openorbit/gates/hermes.png, written by the panel), kept on
// while the gate is unfinished (the client turns an unfinished gate's door off and draws its parts) and appearing with the parts found
// (30% to 100%), and the space background the Hermes map's (backgrounds/hermes_gate.jpg); the part loader is skipped. The client still puts a pooled copy of _doorPre on
// the door for every part, which normally gets that part's picture: without one Unity drew each copy white (live 2026-11-28: 14 white
// rectangles hid the door), so the empty copies get a transparent picture (NoWhiteParts; the client gives them a part picture again when
// it reuses them for another gate). The server is told "GG12|1" (LegacyModule) and only then puts Hermes into the window's builder info
// (galaxy_gates.Gates.hidden).
using System;
using System.IO;
using BepInEx;
using DarkOrbit;
using HarmonyLib;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using TMPro;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UI;

namespace OpenOrbit;

public class GateTwelve : MonoBehaviour
{
    public GateTwelve(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;
    const int ID = 20, PARTS = 264, WAVES = 15, INDEX = 11;
    const string MODE = "hermes";
    static GalaxyGateBuilderAssets assets;
    static Sprite door, space;
    static bool told;
    static int said;
    float next;

    internal static void Apply(Harmony h)
    {
        Type g = typeof(GalaxyGateComponentSystem), w = typeof(UIGalaxyGatesSystem);
        var modes = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.InitApplicationModesList));
        var model = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.GalaxyGateBuilderModel));
        var parts = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.GetGateMaxPartsCount));
        var waves = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.GetGateTotalWaves));
        var vo = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.GetGateVo));
        var info = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.ParseInitUserData));
        if (info != null)
            h.Patch(info, postfix: Y(nameof(Info)));
        var load = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.LoadGateImage));
        var remote = AccessTools.Method(g, nameof(GalaxyGateComponentSystem.GetGateImageRemote));
        var btn = AccessTools.Method(w, nameof(UIGalaxyGatesSystem.InitGateBtn));
        var click = AccessTools.Method(w, nameof(UIGalaxyGatesSystem.OnClickGate));
        var doorM = AccessTools.Method(w, nameof(UIGalaxyGatesSystem.RefDoorImage));
        Plugin.Find(modes, parts, waves, vo, btn, click, doorM);
        h.Patch(modes, postfix: Y(nameof(Modes)));
        h.Patch(parts, postfix: Y(nameof(Parts)));
        h.Patch(waves, postfix: Y(nameof(Waves)));
        h.Patch(vo, postfix: Y(nameof(Vo)));
        if (load != null)
            h.Patch(load, prefix: Y(nameof(NoPartImages)));
        if (remote != null)
            h.Patch(remote, prefix: Y(nameof(NoRemoteImage)));
        h.Patch(btn, postfix: Y(nameof(Buttons)));
        h.Patch(click, postfix: Y(nameof(Clicked)));
        h.Patch(doorM, postfix: Y(nameof(Door)));
    }

    static HarmonyMethod Y(string name) => new HarmonyMethod(typeof(GateTwelve), name);

    static void Say(string s)
    {
        if (said++ < 40)
            Log?.LogInfo("gate 12: " + s);
    }

    // ---- the gate's data
    static void Modes(GalaxyGateComponent __0)
    {
        try
        {
            var d = __0?.ApplicationModes;
            if (d != null && !d.ContainsKey(MODE))
            {
                d.Add(MODE, ID);
                Say("mode hermes = 20 added");
            }
            // its data before the server's builder info comes (live 2026-11-28: the info filled only gates the client already had: 0/264)
            var gates = __0?.Gates;
            if (gates != null && !gates.ContainsKey(ID))
            {
                var v = new GateVo(0, PARTS, -1, -1, false, null, null);
                v.GateId = ID;
                v.Name = MODE;
                v.TotalWave = WAVES;
                gates[ID] = v;
                Say("gate data created before the builder info");
            }
            Tell();
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: modes: " + e.Message);
        }
    }

    // the server's builder info: its Hermes row into the gate's data (the client fills only the gates of its own list)
    static void Info(GalaxyGateComponent __0, net.bigpoint.darkorbit.com.module.GalaxyGateBuilderInfoCommand __1)
    {
        try
        {
            var rows = __1?.gates;
            if (rows == null || __0 == null)
                return;
            for (int i = 0; i < rows.Count; i++)
            {
                var m = rows[i];
                if (m == null || m.id != ID)
                    continue;
                var v = GalaxyGateComponentSystem.GetGateVo(__0, ID);
                if (v == null)
                    return;
                v.PartsCount = m.currPart;
                v.PartsTotal = PARTS;
                v.LivesLeft = m.livesLeft;
                v.LifePrice = m.lifePrice;
                v.FinishState = (int)m.state == 1;                       // galaxy_gates FINISHED
                v.CurrentWave = m.currWave;
                v.TotalWave = WAVES;
                assets ??= new GalaxyGateBuilderAssets("&hermes=1");
                assets.SetMultiplierValue(m.multiplier);
                Say($"server info: parts {m.currPart}/{PARTS}, lives {m.livesLeft}, finished {(int)m.state == 1}, multiplier {m.multiplier}");
                return;
            }
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: info: " + e.Message);
        }
    }

    static void Parts(int __0, ref int __result)
    {
        if (__0 == ID)
            __result = PARTS;
    }

    static void Waves(int __0, ref int __result)
    {
        if (__0 == ID)
            __result = WAVES;
    }

    static void Vo(GalaxyGateComponent __0, int __1, ref GateVo __result)
    {
        if (__1 != ID || __result != null)
            return;
        try
        {
            var gates = __0?.Gates;
            if (gates == null)
                return;
            if (!gates.TryGetValue(ID, out var v) || v == null)
            {
                v = new GateVo(0, PARTS, -1, -1, false, null, null);
                v.GateId = ID;
                v.Name = MODE;
                v.TotalWave = WAVES;
                gates[ID] = v;
                Say("gate data created");
            }
            __result = v;
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: data: " + e.Message);
        }
    }

    static UIGalaxyGates win;                       // the window last seen (Buttons / Select)

    // the client has no part pictures of this gate: its door is drawn whole (Door); the part list still counts (live 2026-11-28: after a
    // spin the window stayed at 0 / 264, the client counts the parts when their pictures are loaded)
    static bool NoPartImages(GalaxyGateComponent __0, int __1, Il2CppSystem.Collections.Generic.List<short> __2)
    {
        if (__1 != ID)
            return true;
        try
        {
            int n = __2 != null ? __2.Count : 0;
            var v = __0 != null ? GalaxyGateComponentSystem.GetGateVo(__0, ID) : null;
            if (v != null)
            {
                v.PartsCount = n;
                v.PartsTotal = PARTS;
                if (n >= PARTS)
                    v.FinishState = true;
            }
            if (win != null && __0 != null && __0.DisplayedGateID == ID && win.IsOpen)
            {
                UIGalaxyGatesSystem.RefProgress(win, n, PARTS, false);
                UIGalaxyGatesSystem.RefJumpBtn(win, n >= PARTS);
                if (v != null)
                    UIGalaxyGatesSystem.RefDoorImage(win, v);
            }
            Say($"parts {n}/{PARTS}");
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: parts: " + e.Message);
        }
        return false;
    }

    static bool NoRemoteImage(int __1) => __1 != ID;

    // ---- the window
    static void Buttons(UIGalaxyGates __0)
    {
        try
        {
            win = __0;
            var v = __0?.View;
            if (v == null)
                return;
            Transform root = v.GroupGateToggleGroup != null ? v.GroupGateToggleGroup.transform : null;
            var last = Find(root, "gateBtn10") ?? Find(v.UITransform, "gateBtn10");
            if (last == null)
            {
                Say("no gateBtn10 in the window");
                return;
            }
            if (last.parent.Find("gateBtn11") != null)
                return;
            var go = UnityEngine.Object.Instantiate(last.gameObject, last.parent);
            go.name = "gateBtn11";
            go.transform.SetSiblingIndex(last.GetSiblingIndex() + 1);
            string label = null;
            foreach (var t in go.GetComponentsInChildren<TMP_Text>(true))
            {
                if (t == null)
                    continue;
                label ??= Label(t.text);
                t.text = label;
            }
            var tg = go.GetComponent<Toggle>();
            if (tg != null)
            {
                tg.onValueChanged.RemoveAllListeners();
                tg.SetIsOnWithoutNotify(false);
                tg.group = v.GroupGateToggleGroup;
                var self = __0;
                tg.onValueChanged.AddListener(DelegateSupport.ConvertDelegate<UnityAction<bool>>(new Action<bool>(on =>
                {
                    if (on)
                        Select(self);
                })));
            }
            Say($"12th button '{label}' added");
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: button: " + e);
        }
    }

    // another gate's label in the window's own words: the name between « » or the Latin gate name replaced ("ТЕЛЕПОРТ «КОЙПЕР»" ->
    // "ТЕЛЕПОРТ «ГЕРМЕС»", "KUIPER GATE" -> "HERMES GATE"); otherwise "Hermes Gate" in the label's letters
    static string Label(string other)
    {
        other ??= "";
        bool caps = true, ru = false;
        foreach (char c in other)
        {
            if (c >= 'Ѐ' && c <= 'ӿ')
                ru = true;
            if (char.IsLetter(c) && char.IsLower(c))
                caps = false;
        }
        string name = ru ? "Гермес" : "Hermes";
        if (caps)
            name = name.ToUpperInvariant();
        int a = other.IndexOf('«'), b = other.IndexOf('»');
        if (a >= 0 && b > a)
            return other.Substring(0, a + 1) + name + other.Substring(b);
        var m = System.Text.RegularExpressions.Regex.Match(other, @"\b(ALPHA|BETA|GAMMA|DELTA|EPSILON|ZETA|KAPPA|LAMBDA|KRONOS|HADES|KUIPER)\b",
            System.Text.RegularExpressions.RegexOptions.IgnoreCase);
        if (m.Success)
            return other.Substring(0, m.Index) + name + other.Substring(m.Index + m.Length);
        string s = ru ? "Врата Гермес" : Lang.L("Hermes Gate", "Врата Гермес");
        return caps ? s.ToUpperInvariant() : s;
    }

    static Transform Find(Transform root, string name)
    {
        if (root == null)
            return null;
        if (root.name == name)
            return root;
        for (int i = 0; i < root.childCount; i++)
        {
            var r = Find(root.GetChild(i), name);
            if (r != null)
                return r;
        }
        return null;
    }

    static int Selected(UIGalaxyGates w)
    {
        var com = w?.GateCom;
        return com != null ? com.DisplayedGateID : 0;
    }

    // another gate chosen with its own toggle: the 12th toggle goes off (it is not in the client's own list of toggles)
    static void Clicked(UIGalaxyGates __0, bool __1, int __2)
    {
        try
        {
            if (!__1)
                return;
            var v = __0?.View;
            var t = v != null ? Find(v.UITransform, "gateBtn11") : null;
            var tg = t != null ? t.GetComponent<Toggle>() : null;
            if (tg != null && tg.isOn)
                tg.SetIsOnWithoutNotify(false);
        }
        catch (Exception)
        {
        }
    }

    // gate 20 selected the way OnClickGate selects a gate: SetGate, the title, the background, then the window's own Ref* methods with its data
    static void Select(UIGalaxyGates w)
    {
        try
        {
            var com = w?.GateCom;
            var v = w?.View;
            if (com == null || v == null)
                return;
            win = w;
            if (v.ChancePanelTransform != null)
                v.ChancePanelTransform.gameObject.SetActive(false);
            GalaxyGateComponentSystem.SetGate(com, ID);
            assets ??= new GalaxyGateBuilderAssets("&hermes=1");
            try
            {
                if (com.CurrentAssets == null)
                    com.CurrentAssets = assets.Cast<IGalaxyGateBuilderAssets>();
            }
            catch (Exception)
            {
            }
            if (v.TitleTextMeshProUGUI != null)                    // the title of the gate shown before: the window's own words
                v.TitleTextMeshProUGUI.text = Label(v.TitleTextMeshProUGUI.text);
            var bg = Space();
            if (bg != null && v.SpaceBgImage != null)
            {
                v.SpaceBgImage.sprite = bg;
                v.SpaceBgImage.color = Color.white;
            }
            var vo = GalaxyGateComponentSystem.GetGateVo(com, ID);
            if (vo != null)
            {
                int total = vo.PartsTotal > 0 ? vo.PartsTotal : PARTS;
                UIGalaxyGatesSystem.RefWave(w, vo.CurrentWave, vo.TotalWave > 0 ? vo.TotalWave : WAVES, false);
                UIGalaxyGatesSystem.RefProgress(w, vo.PartsCount, total, false);
                UIGalaxyGatesSystem.RefJumpBtn(w, vo.FinishState);
                UIGalaxyGatesSystem.RefLivesLeft(w, vo.LivesLeft);
                UIGalaxyGatesSystem.RefLifePrice(w, vo.LifePrice);
                UIGalaxyGatesSystem.RefBuyLivesBtn(w, vo.FinishState);
                UIGalaxyGatesSystem.RefMult(w, com.CurrentAssets != null ? com.CurrentAssets.GetMultiplierValue() : 0);
                UIGalaxyGatesSystem.RefKronos(w, vo);
                UIGalaxyGatesSystem.RefDoorImage(w, vo);
            }
            Say($"selected: gate {Selected(w)}, parts {(vo != null ? vo.PartsCount + "/" + vo.PartsTotal : "-")}, lives {(vo != null ? vo.LivesLeft : 0)}, finished {(vo != null && vo.FinishState)}");
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: select: " + e);
        }
    }

    static void Door(UIGalaxyGates __0, GateVo __1)
    {
        try
        {
            if (__1 == null)
                return;
            if (__1.GateId != ID)
            {
                // the door image is the window's own for every gate: another gate gets it back without this gate's transparency
                var img = __0?.View?.DoorImage;
                if (tinted && img != null)
                {
                    img.color = Color.white;
                    tinted = false;
                }
                return;
            }
            ShowDoor(__0?.View, __1);
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: door: " + e.Message);
        }
    }

    // the whole Hermes Gate picture on the door. The client turns the door image off (Image.enabled) while a gate is unfinished and draws
    // the parts found so far instead (live 2026-11-28: enabled False for gate 20); this gate has no part pictures, so its picture stays on
    // and appears with the parts: 30% at 0 parts, 100% when all are found
    static bool tinted;                             // the door image carries this gate's transparency

    static void ShowDoor(UIGalaxyGatesViewComponent v, GateVo vo)
    {
        var d = Picture(ref door, Path.Combine("gates", "hermes.png"));
        var img = v?.DoorImage;
        if (img == null || d == null)
            return;
        int total = vo != null && vo.PartsTotal > 0 ? vo.PartsTotal : PARTS;
        float shown = vo == null ? 1f : vo.FinishState ? 1f : 0.3f + 0.7f * Mathf.Clamp01(vo.PartsCount / (float)total);
        if (img.sprite == null || img.sprite.Pointer != d.Pointer)
            img.sprite = d;
        if (!img.enabled)
            img.enabled = true;
        if (!img.preserveAspect)
            img.preserveAspect = true;
        if (Math.Abs(img.color.a - shown) > 0.004f || img.color.r < 0.99f || img.color.g < 0.99f || img.color.b < 0.99f)
            img.color = new Color(1f, 1f, 1f, shown);
        tinted = shown < 0.999f;
        if (!img.gameObject.activeSelf)
            img.gameObject.SetActive(true);
        if (v.DoorPreImage != null && v.DoorPreImage.gameObject.activeSelf)
            v.DoorPreImage.gameObject.SetActive(false);
        NoWhiteParts(v);
    }

    // the part copies on the door (siblings of _doorPre named "_doorPre(Clone)") that have no picture: a transparent one instead of white
    static int whiteSaid;

    static void NoWhiteParts(UIGalaxyGatesViewComponent v)
    {
        var pre = v?.DoorPreImage;
        var parent = pre != null ? pre.transform.parent : null;
        if (parent == null)
            return;
        int n = 0;
        for (int i = 0; i < parent.childCount; i++)
        {
            var c = parent.GetChild(i);
            if (c == null || c.Pointer == pre.transform.Pointer || !c.name.StartsWith("_doorPre", StringComparison.Ordinal))
                continue;
            var img = c.GetComponent<Image>();
            if (img == null || img.sprite != null)
                continue;
            img.sprite = Clear();
            n++;
        }
        if (n > 0 && whiteSaid++ < 3)
            Say($"door: {n} part copies without a picture made transparent");
    }

    static Sprite clear;

    static Sprite Clear()
    {
        if (clear != null)
            return clear;
        var t = new Texture2D(1, 1, TextureFormat.RGBA32, false) { name = "openorbit_clear" };
        t.SetPixel(0, 0, new Color(0f, 0f, 0f, 0f));
        t.Apply();
        t.hideFlags = HideFlags.DontUnloadUnusedAsset;
        clear = Sprite.Create(t, new Rect(0, 0, 1, 1), new Vector2(0.5f, 0.5f), 100f);
        clear.name = "openorbit_clear";
        clear.hideFlags = HideFlags.DontUnloadUnusedAsset;
        return clear;
    }

    static Sprite Space() => Picture(ref space, Path.Combine("backgrounds", "hermes_gate.jpg"));

    static Sprite Picture(ref Sprite cache, string rel)
    {
        if (cache != null)
            return cache;
        string p = Path.Combine(Paths.BepInExRootPath, "openorbit", rel);
        if (!File.Exists(p))
            return null;
        var t = new Texture2D(2, 2, TextureFormat.RGBA32, false);
        if (!ImageConversion.LoadImage(t, (Il2CppStructArray<byte>)File.ReadAllBytes(p), true))
            return null;
        t.name = "openorbit_" + Path.GetFileNameWithoutExtension(rel);
        t.hideFlags = HideFlags.DontUnloadUnusedAsset;
        cache = Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(0.5f, 0.5f), 100f);
        cache.name = "openorbit_" + Path.GetFileNameWithoutExtension(rel);
        cache.hideFlags = HideFlags.DontUnloadUnusedAsset;
        return cache;
    }

    // ---- the server: "the window has a 12th button" (once per connection, after the login data)
    static void Tell()
    {
        if (told)
            return;
        try
        {
            var parts = new Il2CppSystem.Collections.Generic.List<string>();
            parts.Add("GG12");
            parts.Add("1");
            NetConnectionHelper.SendLegacyModule(parts);
            told = true;
            Say("server told: GG12|1");
        }
        catch (Exception e)
        {
            Log?.LogWarning("gate 12: tell: " + e.Message);
        }
    }

    float nextParts;

    void Update()
    {
        // the client may turn the door off or put part copies on it after RefDoorImage (a spin, the server's reply): checked 4 times a second
        // while the window shows this gate
        if (win != null && Time.unscaledTime >= nextParts)
        {
            nextParts = Time.unscaledTime + 0.25f;
            try
            {
                if (Selected(win) == ID && win.View != null && win.View.UITransform != null && win.View.UITransform.gameObject.activeInHierarchy)
                    ShowDoor(win.View, win.GateCom != null ? GalaxyGateComponentSystem.GetGateVo(win.GateCom, ID) : null);
            }
            catch (Exception)
            {
                win = null;                                 // the window was destroyed
            }
        }
        if (told || Time.unscaledTime < next)
            return;
        next = Time.unscaledTime + 3f;
        if (Hero.Level > 0 && !string.IsNullOrEmpty(Hero.ShipType))
            Tell();
    }
}
