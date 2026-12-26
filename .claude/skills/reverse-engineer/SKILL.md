---
name: reverse-engineer
description: Find out what the DarkOrbit Unity client (IL2CPP, GameAssembly.dll) does and change it from OpenOrbit. Load it before you read or guess client behaviour, even if nobody says "reverse engineering" - for a bug or feature seen in the game (a window, button, tooltip, text, icon, effect, sound, animation or 2D/3D graphics is wrong, missing or does nothing), a server message or 0|... line without visible effect, a value the client seems to have built in, a client crash, freeze or log exception, a new in-game window or feature, and any work on the BepInEx/Harmony plugin in server/panel/plugin, OpenOrbitPatch.dll, tools/il2cpp, disassembly, decompiling or metadata. Not for pure server rules, the desktop panel, or a new client version (update-game-version).
argument-hint: "[what to find out, fix or add]"
---

# Working on the client

Task given with the command (if empty, take it from the conversation, or ask what to look at): $ARGUMENTS

Facts, maps and traps are in `docs/reverse-engineering/`. Read `README.md` there first (short), then only the file for the step you are at.

1. **Say what the player sees**, in which mode (2D or 3D), window and map, and what should happen instead.
2. **Look at what is known.** `git grep -n "<class, window or message>" -- server docs`, then `git log -S <name> --oneline`.
3. **Look at the server's side.** Is the message sent (`server/logs/gs.log`)? Does the client listen to it at all (`messages.md`), and which message does the window
   wait for (`windows.md`)? Most fixes end
   here, without touching the client.
4. **Find the method** with `client-map.md` and `python tools/il2cpp/query.py find ... + outline ...`. Read `asm` only at the branch that decides.
   No client: `static-analysis.md`, "Setup". If the user does not want the download, say what stays a guess.
5. **Choose the place of the fix** with the list "Where to fix it" in `README.md`. The server comes before the plugin.
6. **Plugin only:** go through the checklist in `plugin.md` before writing (merged? inlined? async? 2D/3D twin?), then build and check the log.
7. **Test** what the server decides in `tests/`. State the evidence level of each finding (live, code, name), and what was not run.
8. **Write the finding down** in the one place that `README.md` names, with `Class.Method` and the client version.

Never connect a tool or a patched client to the official servers. Do not commit game code, decompiler output, interop DLLs or `OpenOrbitPatch.dll`.
