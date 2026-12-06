// GM console on Ctrl+Shift (user request 2026-11-14; the client's own way, Ctrl, then Shift, then Z, still works on 1.1.117). The client's
// ClientDebugHelper.ShowGmWindow crashes when called from outside (NullReference in UIComponentSystem.LoadBaseWindows, live 2026-11-14), so
// on 1.1.117 the client opens the window its own way: when Ctrl and Shift are held down together, the client's next key reads say that Z
// was pressed too (FakeZ, for two frames: QOnly's key patches answer it), exactly as if the player had pressed Z. Once per press (released
// before it opens again). Not while a text field has the focus. The window works only for an admin (panel setting "GM console").
// Client 1.1.119 (2026-11-23) switched the window off in its own code: UIComponentSystem.ShowWindow returns at once for WindowIDAdminTools
// (82) and AdminToolsTest (107) (the new IsAdminToolsDisabled, inlined there), and ClientDebugHelper.ShowGmWindow is an empty method whose
// code is shared with thousands of other empty methods (never patch it: a detour there would run for all of them). Its own UIAdminTools
// prefab is back in the client's bundle. So on such a client the plugin does what 1.1.117's ShowGmWindow did: if the window is open it is
// closed (CloseWindow); otherwise, for an admin (Hero.Admin), GmComponentSystem.SendInitRequest (the window's data from the server) and
// what ShowWindow does after its check (ReadyToShowBaseWindow + RealShowWindow).
using System;
using DarkOrbit;
using UnityEngine;

namespace OpenOrbit;

public class GmHotkey : MonoBehaviour
{
    public GmHotkey(IntPtr p) : base(p) { }

    internal static BepInEx.Logging.ManualLogSource Log;

    // The admin window's prefab is gone since the client's update of 2026-11-08: the catalog only has an almost empty UIAdminToolsTest (the
    // window's code expects ~100 elements; "Resource does not exist: UIAdminTools (GameObject)"). The pre-update client's UI bundle (2026-10-29)
    // is kept as BepInEx/openorbit/gm_window_ui.bundle with its internal archive renamed (CAB-...81a -> ...81b, so Unity loads it next to the
    // client's own ui_assets_all; tool: uabundle rename). When the client asks for "UIAdminTools" the old window's prefab comes from there.
    const string OLD = "UIAdminTools", PREFAB = "Assets/Bundles/UI/UITools/UIAdminTools.prefab";
    static AssetBundle bundle;
    static GameObject prefab;
    static bool tried;

    internal static void Apply(HarmonyLib.Harmony h)
    {
        var sync = HarmonyLib.AccessTools.Method(typeof(DarkOrbit.ResourcesComponentSystem), nameof(DarkOrbit.ResourcesComponentSystem.LoadGameObject));
        if (sync != null)
            h.Patch(sync, prefix: new HarmonyLib.HarmonyMethod(typeof(GmHotkey), nameof(LoadSync)));
        foreach (var name in new[] { nameof(DarkOrbit.ResourcesComponentSystem.LoadAsyncGameObject), nameof(DarkOrbit.ResourcesComponentSystem.InstantiateAsyncObject) })
        {
            var m = HarmonyLib.AccessTools.Method(typeof(DarkOrbit.ResourcesComponentSystem), name);
            if (m != null)
                h.Patch(m, prefix: new HarmonyLib.HarmonyMethod(typeof(GmHotkey), nameof(LoadAsync)));
        }
    }

    static GameObject OldWindow()
    {
        if (prefab != null || tried)
            return prefab;
        tried = true;
        try
        {
            string p = System.IO.Path.Combine(BepInEx.Paths.BepInExRootPath, "openorbit", "gm_window_ui.bundle");
            if (!System.IO.File.Exists(p))
            {
                Log?.LogWarning("GM console: " + p + " is missing (the old client's window)");
                return null;
            }
            bundle = AssetBundle.LoadFromFile(p);
            var o = bundle != null ? bundle.LoadAsset(PREFAB, Il2CppInterop.Runtime.Il2CppType.Of<GameObject>()) : null;
            prefab = o != null ? o.Cast<GameObject>() : null;
            Log?.LogInfo("GM console: old window " + (prefab != null ? "loaded" : "not found in the bundle") + " (" + p + ")");
        }
        catch (Exception e)
        {
            Log?.LogWarning("GM console: old window: " + e.Message);
        }
        return prefab;
    }

    // a client that blocks the admin window in ShowWindow (1.1.119+): the method that does it exists only there (looked up by name, so the
    // plugin also runs on 1.1.117)
    static bool? gated;
    internal static bool Gated()
    {
        gated ??= HarmonyLib.AccessTools.Method(typeof(UIComponentSystem), "IsAdminToolsDisabled") != null;
        return gated.Value;
    }

    static bool LoadSync(string __1, ref GameObject __result)
    {
        if (__1 != OLD || Gated())                   // 1.1.119: the client's own prefab is back, the old one does not belong to its code
            return true;
        var w = OldWindow();
        if (w == null)
            return true;
        __result = w;
        Log?.LogInfo("GM console: UIAdminTools from the old client (sync)");
        return false;
    }

    static void LoadAsync(string __1)
    {
        if (__1 == OLD)
            Log?.LogInfo("GM console: UIAdminTools asked asynchronously (not replaced yet)");
    }
    static bool own;
    bool held;

    // whether the client's key reads must see Z as pressed now: every read in exactly one frame, the one after the key press was seen
    // (live 2026-11-14: Z for 3 frames opened the window 3 times at once -> "Resource does not exist: UIAdminTools"; Z only until its first
    // read was used up in the same frame by the vacuum's own Z read, and the client's check in the next frame saw nothing)
    static int fakeFrame = -1;
    internal static bool FakeZ => !own && Time.frameCount == fakeFrame;

    internal static bool CtrlShift()
    {
        own = true;                                          // our own reads are the real keys
        try
        {
            return (Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl)) &&
                   (Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift));
        }
        finally
        {
            own = false;
        }
    }

    float checkAt = -1;

    // the admin window (not the test one) is shown
    static bool AdminWindowOpen()
    {
        foreach (var t in UnityEngine.Object.FindObjectsOfType<RectTransform>(true))
        {
            string n = t != null ? t.name ?? "" : "";
            if (n.StartsWith("UIAdminTools", StringComparison.Ordinal) && !n.StartsWith("UIAdminToolsTest", StringComparison.Ordinal)
                && t.gameObject.activeInHierarchy)
                return true;
        }
        return false;
    }

    // 1.1.119: open / close the window as 1.1.117's ClientDebugHelper.ShowGmWindow did, past ShowWindow's own check
    internal static void Toggle()
    {
        var scene = Game.ZoneScene;                  // 1.1.117's ShowGmWindow took the UI and GM components from the zone scene (not Game.Scene)
        var ui = scene != null ? scene.GetComponent<UIComponent>() : null;
        if (ui == null)
        {
            Log?.LogWarning("GM console: no UI component yet");
            return;
        }
        if (AdminWindowOpen())
        {
            UIComponentSystem.CloseWindow(ui, WindowId.WindowIDAdminTools);
            Log?.LogInfo("GM console: window closed");
            return;
        }
        if (!Hero.Admin)
        {
            Log?.LogInfo("GM console: not an admin (panel: Developer > GM console is off)");
            return;
        }
        var gm = scene.GetComponent<GmComponent>();
        if (gm != null)
            GmComponentSystem.SendInitRequest(gm);
        var w = UIComponentSystem.ReadyToShowBaseWindow(ui, WindowId.WindowIDAdminTools, null);
        if (w == null)
        {
            Log?.LogWarning("GM console: the client did not prepare the admin window");
            return;
        }
        UIComponentSystem.RealShowWindow(ui, w, WindowId.WindowIDAdminTools, null);
        Log?.LogInfo("GM console: window opened (past the client's own block)" + (gm == null ? ", no GM component" : ""));
    }

    // diagnosis (2026-11-14: the server got the window's CCInitRequest, the player saw no window): where the admin window is
    void Check()
    {
        var b = new System.Text.StringBuilder("GM console: window after Ctrl+Shift:");
        int found = 0;
        foreach (var t in UnityEngine.Object.FindObjectsOfType<RectTransform>(true))
        {
            if (t == null || (t.name ?? "").IndexOf("AdminTools", StringComparison.OrdinalIgnoreCase) < 0)
                continue;
            found++;
            var p = t.position;
            b.Append($" [{t.name} active={t.gameObject.activeInHierarchy} self={t.gameObject.activeSelf} pos {p.x:0},{p.y:0} size {t.rect.width:0}x{t.rect.height:0} scale {t.lossyScale.x:0.##}");
            b.Append(" parent " + (t.parent != null ? t.parent.name : "-") + "]");
            if (found >= 4)
                break;
        }
        if (found == 0)
            b.Append(" none");
        Log?.LogInfo(b.ToString());
    }

    void Update()
    {
        try
        {
            if (checkAt > 0 && Time.unscaledTime >= checkAt)
            {
                checkAt = -1;
                Check();
            }
            if (!CtrlShift())
            {
                held = false;
                return;
            }
            if (held || Zoom.Typing())
                return;
            held = true;
            checkAt = Time.unscaledTime + 1.5f;
            if (Gated())
            {
                Log?.LogInfo("GM console: Ctrl+Shift (the client blocks the window itself: opened by the plugin)");
                Toggle();
                return;
            }
            fakeFrame = Time.frameCount + 1;
            Log?.LogInfo("GM console: Ctrl+Shift -> Z for the client");
        }
        catch (Exception e)
        {
            Log?.LogWarning("GM console hotkey: " + e.Message);
        }
    }
}
