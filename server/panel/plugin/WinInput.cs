// LiveCheck's real input (user 2026-11-28: "проверь сам работает ли все ... если нету доступа то сделай сам"; controlling the screen needs the
// user's approval at the laptop): key presses and mouse moves / clicks sent to the game's own window as the Windows messages a real key or
// mouse sends (WM_KEYDOWN / WM_KEYUP with the key's scan code, WM_MOUSEMOVE / WM_LBUTTONDOWN / WM_LBUTTONUP with the client-area point), so
// they reach the client's own input handling (Unity's Input, the key bindings, the UI's event system). Only this window gets them: no other
// window, no change of the desktop's focus. Unity's pointer is the real cursor, so a mouse move also puts the cursor there while the
// game is in front, and puts it back afterwards (RestoreCursor).
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;

namespace OpenOrbit;

static class WinInput
{
    const uint WM_KEYDOWN = 0x0100, WM_KEYUP = 0x0101, WM_MOUSEMOVE = 0x0200, WM_LBUTTONDOWN = 0x0201, WM_LBUTTONUP = 0x0202;
    const int MK_LBUTTON = 0x0001;

    delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc callback, IntPtr lParam);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr hWnd, StringBuilder name, int max);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code, uint mapType);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT p);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr hWnd, ref POINT p);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LASTINPUTINFO info);

    [StructLayout(LayoutKind.Sequential)]
    struct LASTINPUTINFO
    {
        public uint cbSize, dwTime;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct RECT
    {
        public int Left, Top, Right, Bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct POINT
    {
        public int X, Y;
    }

    static IntPtr window;
    static int lastX, lastY;
    static bool buttonDown;
    static POINT? savedCursor;

    // the client's own top-level window (Unity's UnityWndClass) of this process
    static IntPtr Window()
    {
        if (window != IntPtr.Zero)
            return window;
        uint me = (uint)Process.GetCurrentProcess().Id;
        IntPtr found = IntPtr.Zero;
        EnumProc proc = (h, l) =>
        {
            GetWindowThreadProcessId(h, out uint pid);
            if (pid != me || !IsWindowVisible(h))
                return true;
            var sb = new StringBuilder(64);
            GetClassName(h, sb, sb.Capacity);
            if (sb.ToString() != "UnityWndClass")
                return true;
            found = h;
            return false;
        };
        EnumWindows(proc, IntPtr.Zero);
        GC.KeepAlive(proc);
        return window = found;
    }

    // seconds since the last real key or mouse input on this computer (a person at it)
    internal static double Idle()
    {
        var li = new LASTINPUTINFO { cbSize = 8 };
        return GetLastInputInfo(ref li) ? unchecked((uint)Environment.TickCount - li.dwTime) / 1000.0 : 0.0;
    }

    // the game's window to the front, only while nobody uses the computer (no real input for a minute): never taken from a person at it
    // (live 2026-11-28: a client started by the test panel stayed behind the window that had the focus)
    internal static string Front()
    {
        var w = Window();
        if (w == IntPtr.Zero)
            return "no window";
        if (GetForegroundWindow() == w)
            return "in front";
        double idle = Idle();
        if (idle < 60.0)
            return $"left behind: the computer was used {idle:0} s ago";
        bool ok = SetForegroundWindow(w);
        return $"brought to the front: {ok}, in front now {GetForegroundWindow() == w} (nobody at the computer for {idle:0} s)";
    }

    internal static string State()
    {
        var w = Window();
        GetClientRect(w, out var r);
        return $"window {(w == IntPtr.Zero ? "none" : "0x" + w.ToString("X"))}, client {r.Right - r.Left}x{r.Bottom - r.Top}, screen {Screen.width}x{Screen.height}, " +
               $"foreground {(w != IntPtr.Zero && GetForegroundWindow() == w)}, focused {Application.isFocused}";
    }

    // "G", "F", "7", "F5", "Escape", "Space"
    static uint Vk(string key)
    {
        key = key.Trim();
        if (key.Length == 1)
            return char.ToUpperInvariant(key[0]);
        if (key.Length >= 2 && (key[0] == 'F' || key[0] == 'f') && int.TryParse(key.Substring(1), out int f) && f >= 1 && f <= 12)
            return (uint)(0x70 + f - 1);
        return key.ToLowerInvariant() switch { "escape" => 0x1B, "space" => 0x20, "enter" => 0x0D, "tab" => 0x09, _ => 0 };
    }

    internal static KeyCode Code(string key)
    {
        key = key.Trim();
        if (key.Length == 1 && char.IsDigit(key[0]))
            return KeyCode.Alpha0 + (key[0] - '0');
        return Enum.TryParse(key, true, out KeyCode k) ? k : KeyCode.None;
    }

    internal static string Key(string key, bool down)
    {
        var w = Window();
        uint vk = Vk(key);
        if (w == IntPtr.Zero || vk == 0)
            return $"not sent (window {w != IntPtr.Zero}, key code {vk})";
        uint scan = MapVirtualKey(vk, 0);
        uint l = 1u | (scan << 16) | (down ? 0u : (1u << 30) | (1u << 31));
        bool ok = PostMessage(w, down ? WM_KEYDOWN : WM_KEYUP, (IntPtr)(int)vk, (IntPtr)unchecked((int)l));   // a 32-bit client: no long casts
        return $"{(down ? "down" : "up")} vk 0x{vk:X2} scan 0x{scan:X2} posted {ok}";
    }

    internal static bool Held(string key)
    {
        var k = Code(key);
        return k != KeyCode.None && Input.GetKey(k);
    }

    // a point in Unity's screen pixels (origin bottom left) to the window's client area (origin top left)
    static (int x, int y) Client(Vector2 p)
    {
        GetClientRect(Window(), out var r);
        float w = Math.Max(1, r.Right - r.Left), h = Math.Max(1, r.Bottom - r.Top);
        float sx = w / Math.Max(1, Screen.width), sy = h / Math.Max(1, Screen.height);
        return ((int)Math.Round(p.x * sx), (int)Math.Round((Screen.height - p.y) * sy));
    }

    static IntPtr Point(int x, int y) => (IntPtr)((y << 16) | (x & 0xFFFF));

    // Unity takes its pointer from the real cursor (live 2026-11-28: after a posted move only, Input.mousePosition stayed where the cursor
    // was), so the cursor is put on the point too: while the game's window is in front, or while nobody uses the computer (no real input
    // for a minute; Windows keeps a client started by the test panel behind the focused window and refuses SetForegroundWindow). The button
    // messages still go to this window only, so a window in front gets no click. The cursor goes back where it was with RestoreCursor.
    internal static string Move(Vector2 p)
    {
        var w = Window();
        if (w == IntPtr.Zero)
            return "no window";
        (lastX, lastY) = Client(p);
        var sp = new POINT { X = lastX, Y = lastY };
        ClientToScreen(w, ref sp);
        bool front = GetForegroundWindow() == w, allowed = front || Idle() >= 60.0, moved = false;
        if (allowed)
        {
            if (savedCursor == null && GetCursorPos(out var cur))
                savedCursor = cur;
            moved = SetCursorPos(sp.X, sp.Y);
        }
        bool ok = PostMessage(w, WM_MOUSEMOVE, (IntPtr)(buttonDown ? MK_LBUTTON : 0), Point(lastX, lastY));
        return $"move to {p.x:0},{p.y:0} (client {lastX},{lastY}, cursor {(moved ? "moved" : allowed ? "not moved" : "left alone: someone uses the computer")}, " +
               $"game in front {front}) posted {ok}";
    }

    internal static string Cursor() => GetCursorPos(out var c) ? $"{c.X},{c.Y}" : "?";

    internal static string RestoreCursor()
    {
        if (savedCursor == null)
            return "cursor not moved";
        var c = savedCursor.Value;
        savedCursor = null;
        return $"cursor back at {c.X},{c.Y}: {SetCursorPos(c.X, c.Y)}";
    }

    internal static string Button(bool down)
    {
        var w = Window();
        if (w == IntPtr.Zero)
            return "no window";
        buttonDown = down;
        bool ok = PostMessage(w, down ? WM_LBUTTONDOWN : WM_LBUTTONUP, (IntPtr)(down ? MK_LBUTTON : 0), Point(lastX, lastY));
        return $"left button {(down ? "down" : "up")} at client {lastX},{lastY} posted {ok}";
    }

    // the screen point (Unity's pixels) of a UI object's middle: its canvas' camera, none for an overlay canvas
    internal static Vector2? Middle(Transform t)
    {
        var rt = t != null ? t.GetComponent<RectTransform>() : null;
        if (rt == null || !rt.gameObject.activeInHierarchy)
            return null;
        var canvas = rt.GetComponentInParent<Canvas>();
        var root = canvas != null ? canvas.rootCanvas : null;
        Camera cam = root != null && root.renderMode != RenderMode.ScreenSpaceOverlay ? root.worldCamera : null;
        var world = rt.TransformPoint(rt.rect.center);
        return RectTransformUtility.WorldToScreenPoint(cam, world);
    }
}
