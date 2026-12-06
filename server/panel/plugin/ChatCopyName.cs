// Copy a pilot's name from the chat (user request 2026-11-15: bot names could not be copied; the chat text is not selectable).
// Clicking a message's avatar / name opens the client's player menu (UIChatSystem.HandleHeadIconClicked: add friend, group, whisper ...);
// a postfix also puts the sender's name on the clipboard (GUIUtility.systemCopyBuffer), so Ctrl+V pastes it anywhere (search, mail, panel).
using System;
using System.Runtime.InteropServices;
using DarkOrbit;
using HarmonyLib;

namespace OpenOrbit;

static class ChatCopyName
{
    internal static BepInEx.Logging.ManualLogSource Log;

    internal static void Apply(Harmony h)
    {
        var target = AccessTools.Method(typeof(UIChatSystem), "HandleHeadIconClicked");
        Plugin.Find(target);
        h.Patch(target, postfix: new HarmonyMethod(typeof(ChatCopyName), nameof(After)));
    }

    static void After(ChatMessageVo __1)
    {
        try
        {
            string name = __1?.User?.Username;
            if (string.IsNullOrEmpty(name))
                return;
            if (Copy(name))
                Log?.LogInfo("chat: name copied: " + name);
        }
        catch (Exception e)
        {
            Log?.LogWarning("chat name copy: " + e.Message);
        }
    }

    // the Windows clipboard (Unity's GUIUtility.systemCopyBuffer may be stripped from the IL2CPP build)
    [DllImport("user32.dll", SetLastError = true)] static extern bool OpenClipboard(IntPtr owner);
    [DllImport("user32.dll")] static extern bool CloseClipboard();
    [DllImport("user32.dll")] static extern bool EmptyClipboard();
    [DllImport("user32.dll")] static extern IntPtr SetClipboardData(uint format, IntPtr mem);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint flags, UIntPtr bytes);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr mem);
    [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr mem);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr mem);
    const uint CF_UNICODETEXT = 13, GMEM_MOVEABLE = 0x0002;

    static bool Copy(string text)
    {
        for (int i = 0; i < 5 && !OpenClipboard(IntPtr.Zero); i++)
            System.Threading.Thread.Sleep(10);
        try
        {
            EmptyClipboard();
            var bytes = (text.Length + 1) * 2;
            IntPtr mem = GlobalAlloc(GMEM_MOVEABLE, (UIntPtr)bytes);
            if (mem == IntPtr.Zero)
                return false;
            IntPtr p = GlobalLock(mem);
            Marshal.Copy(text.ToCharArray(), 0, p, text.Length);
            Marshal.WriteInt16(p, text.Length * 2, 0);
            GlobalUnlock(mem);
            if (SetClipboardData(CF_UNICODETEXT, mem) == IntPtr.Zero)
            {
                GlobalFree(mem);
                return false;
            }
            return true;
        }
        finally
        {
            CloseClipboard();
        }
    }
}
