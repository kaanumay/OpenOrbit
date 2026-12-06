<p align="center">
  <img src="docs/img/banner.jpg" alt="OpenOrbit" width="100%">
</p>

<p align="center">
  <b>A single-player, offline server for the original DarkOrbit Unity client, with a desktop panel to run it all.</b>
</p>

<p align="center">
  <a href="https://discord.com/invite/openorbit"><img src="https://img.shields.io/badge/Discord-Join%20the%20community-5865F2?logo=discord&logoColor=white" alt="Discord"></a>
  <img src="https://img.shields.io/badge/client-1.1.119-40DFFF" alt="Client 1.1.119">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-0B1323" alt="Windows, Linux, macOS">
  <img src="https://img.shields.io/badge/panel-8%20languages-FFB94D" alt="8 languages">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3EE59B" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#changes-in-this-build">This build's changes</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#features">Features</a> ·
  <a href="#playing-with-friends">Play with friends</a> ·
  <a href="#linux-and-macos">Linux and macOS</a> ·
  <a href="#faq-and-tips">FAQ</a> ·
  <a href="https://discord.com/invite/openorbit">Discord</a>
</p>

<p align="center">
  <img src="docs/img/game.jpg" alt="The original client on the local server" width="100%">
</p>

## What is OpenOrbit?

OpenOrbit runs a game server on your own computer and starts the **original DarkOrbit client** against it. You play
alone, offline, at your own pace: the client never talks to the official servers, your progress is saved locally, and
everything about the game can be tuned from a desktop panel.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🛰️ The whole game, offline</h3>
      Aliens on every map, Galaxy Gates, events on the real calendar, Season Pass, Skylab, Assembly and much more, on the
      unmodified client.
    </td>
    <td width="33%" valign="top">
      <h3>🎛️ A panel for everything</h3>
      One-click PLAY, save slots with backups, a full character editor, a world editor, game rules and multipliers. In 8
      languages.
    </td>
    <td width="33%" valign="top">
      <h3>🤝 Play with friends</h3>
      Host a server or join a friend's. Everyone keeps their own save, and you share the maps, the aliens and the chat.
    </td>
  </tr>
</table>

> **This copy is a reworked OpenOrbit build.** It runs client 1.1.119 and adds 18 custom maps, reactors
> and events from Dark Dominion, the Xeno Resonator, a new clan window, the euro jackpot, new World Editor sections, in-game zoom,
> autolock and a box vacuum, and stronger bots. Everything that differs from the original OpenOrbit is listed in
> [Changes in this build](#changes-in-this-build).
>
> **This copy comes without the game client:** on the first start the panel downloads DarkOrbit 1.1.119 (Client page). The game worlds, bot packs and settings of the build are included, no saves: create a pilot on the Saves page (it starts in the Dark Age world). The bots' language model for Advanced mode (about 2.5 GB) is not: the Bots page downloads it, and until then the bots chat with Normal mode's phrases.

## Support

A card at the bottom of the panel's sidebar:
- **Buy me a coffee** supports kaanumay, the author of OpenOrbit (buymeacoffee.com/kaanumay).

## Quick start

1. **Download** this repository (*Code › Download ZIP*) and extract it, or clone it.
2. **Double-click `OpenOrbit Panel.pyw`.** The panel opens in its own window.
3. **Follow the setup wizard:** choose a language, pick the game folder (the wizard **downloads the game for you** if it
   isn't on your computer), create your first pilot and choose a preset.
4. **Press PLAY.** The servers start and the game opens; press START on the client's login screen.

| You need | |
| --- | --- |
| **Windows 10 or 11** | Linux and macOS work too, through Proton or Wine: see [Linux and macOS](#linux-and-macos) |
| **[Python](https://www.python.org/downloads/) 3.10 or newer** | Nothing else to install |
| **The DarkOrbit Unity client 1.1.119** | Not included. The wizard downloads it from the official download server (about 3.5 GB; 4.4 GB of free space). If you have it already, the folder must contain `DarkOrbit.exe` and `DarkOrbit_Data` |
| **Edge or Chrome** | For the panel window; otherwise your default browser opens it |

You can run the wizard again at any time from the **Panel** page, where you can also switch the language and create a
desktop shortcut.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/img/play.jpg" alt="Play page"><br><b>Play</b> · your pilot, the PLAY button, live status and extra clients</td>
    <td width="50%"><img src="docs/img/saves.jpg" alt="Saves page"><br><b>Saves</b> · save slots with your ship, level, wallet and backups</td>
  </tr>
  <tr>
    <td><img src="docs/img/editor.jpg" alt="Character editor, Hangar"><br><b>Character editor</b> · ships, designs, both configs and their stats</td>
    <td><img src="docs/img/editor-slots.jpg" alt="Item tooltip"><br><b>Item tooltips</b> · the game's own texts and the real values, in your language</td>
  </tr>
  <tr>
    <td><img src="docs/img/editor-items.jpg" alt="Unstable module tooltip"><br><b>Inventory</b> · each item's rolled attributes and ships at a glance</td>
    <td><img src="docs/img/editor-edit.jpg" alt="Edit item"><br><b>Edit any item</b> · upgrade levels, random attributes, ships, rerolls, charges</td>
  </tr>
  <tr>
    <td><img src="docs/img/editor-catalog.jpg" alt="Item catalog"><br><b>Catalog</b> · add any of almost 2,000 items, or equip one straight into a slot</td>
    <td><img src="docs/img/world-editor.jpg" alt="World Editor, aliens"><br><b>World Editor</b> · aliens, rewards, quests, shop and auction</td>
  </tr>
  <tr>
    <td><img src="docs/img/world-maps.jpg" alt="World Editor, maps"><br><b>Maps</b> · spawns, portals, safe zones and lairs on a drag-and-drop map</td>
    <td><img src="docs/img/settings.jpg" alt="Game Settings"><br><b>Game Settings</b> · presets, multipliers and rules, most applied while you play</td>
  </tr>
  <tr>
    <td><img src="docs/img/friends.jpg" alt="Play with Friends"><br><b>Play with Friends</b> · host or join, with addresses and ports explained</td>
    <td><img src="docs/img/calendar.jpg" alt="Event Calendar"><br><b>Event Calendar</b> · every event and session by hour, day, week or month</td>
  </tr>
  <tr>
    <td colspan="2" align="center"><img src="docs/img/setup.jpg" alt="Setup wizard" width="50%"><br><b>Setup wizard</b> · language, game folder (or download), first pilot and preset</td>
  </tr>
</table>

## Features

### In the game

- **Your own account:** the full account interface (windows, missions, Season Pass, Battle Pass, Command Center) with
  progress saved on your computer.
- **Combat and the world:** aliens on every map, lasers, rockets, launchers, mines, ship abilities, bonus and cargo boxes,
  mining and refining, portals and death screens.
- **Equipment:** shop, hangar, ships and designs, drones and formations, P.E.T., boosters. Items sold for real money on the
  official servers can be bought with uridium.
- **Galaxy Gates and modes:** Galaxy Gates (Kronos included), event gates, Voyagers' Ascent, Trinity Trials, Astral
  Ascension, Deep Space Echoes, Eternal Black Light and more.
- **Systems:** Assembly, Dispatch, Skylab, Uridium Bank, Synthesis, N.O.V.A., Armory, Quantum Fluid Cores, unstable
  modules, particle cannons and refractors, Singularity Drive, Omega AutoTactic, pilot skills, achievements and titles,
  ranks, daily login.
- **Events:** yearly and weekly events follow the real calendar; switch each one on or off in the panel.
- **Social, single-player:** chat, mail, clans and the auction, with bot players and optional virtual rivals.

### In the panel

| Page | What you do there |
| --- | --- |
| **Play** | See your active pilot, press PLAY and follow the launch steps; open other saves in extra clients side by side |
| **Play with Friends** | Host a server or join a friend's (see [below](#playing-with-friends)) |
| **Saves** | Create, rename, copy, export and import save slots (.zip); automatic and manual backups you can restore |
| **Character editor** | Edit everything in a save with the game's own images: pilot, company, level, honor and wallet; ships, designs and both configs; drones, P.E.T., inventory, ammunition, ores, resources and boosters. Equip by clicking a slot, hover any item for its description and values, and edit upgrade levels, unstable-module and particle-weapon attributes, Quantum Fluid Cores and CPU charges. Changes follow the game's own hangar rules and stay in a draft until you save; the previous state is backed up |
| **Game Settings** | Multipliers and rules (damage, rewards, drop chances, alien and box counts, prices, cooldowns …), presets such as Relaxed, Fast progress and Hard, your own templates, and settings per save |
| **World Editor** | Build your own worlds on top of the standard game: aliens (stats, rewards, new variants), maps, quests (targets, rewards, prerequisites, new quests in a few clicks), shop prices, boxes and loot, Galaxy Gate waves, events and economy. Each save picks its world, and worlds can be shared as a file or a code |
| **Events** and **Event Calendar** | Each event by calendar or on / off by hand, and every session laid out over time |
| **In-game pages** | Shop, Hangar, Skylab and Auction right in the panel, applied to the running game at once; in this build they also work while the game is closed |
| **Client**, **Server**, **Panel** | Game folder, download and version check, display; processes, ports and live logs; language, updates, shortcut and folders |

## Playing with friends

- **Host:** on *Play with Friends*, **HOST** starts the server for everyone and opens the game with your own save. Set a
  join password and the number of guests; the page shows the addresses to give your friends and lists who is connected.
- **Join:** enter your friend's address (and password), pick a save and press **JOIN**. Your save is backed up and sent to
  your friend's server, and your progress is written back to your own computer every few seconds and when you leave.
- **Ports:** TCP **8081** (game) and TCP **7771** (chat); no UDP. On the same home network nothing else is needed. Over the
  internet, forward those two ports on your router, or use a virtual network (Radmin VPN, ZeroTier, Tailscale) if your
  provider uses CGNAT. Allow Python through the firewall when asked.
- **What is shared:** company, battle and Blacklight maps (aliens, boxes and ores) and the chat; you see each other.
  Gates, modes and event maps are each player's own copy; mail, clans and the auction stay personal. The host's game
  settings and world apply to everyone. There is no PvP.
- Your save stays yours: the host keeps guests' saves in memory only. Both sides need the same panel and game version.

## Client fixes (BepInEx)

The panel installs [BepInEx](https://github.com/BepInEx/BepInEx) 6 next to the game (about 32 MB; on Linux and macOS it
loads through Wine or Proton) with a small OpenOrbit plugin. It fixes a few bugs of the client itself (the auction countdown,
the rank window, the shop's total), shows your world's quest titles and descriptions in the game, and prepares the game's
icons and item texts in all 8 languages for the panel's Shop, Hangar and character editor.

The client's own files are never changed, and BepInEx is active only when the panel starts the game. The first start after
installing takes about half a minute longer while BepInEx prepares. The plugin's source is in `server/panel/plugin/`.

In this build the plugin does much more (zoom, autolock, the box vacuum, new windows, your world's values in item texts …): see
[In the game client (BepInEx plugin)](#in-the-game-client-bepinex-plugin).

## Linux and macOS

The panel and the servers are plain Python; the game client is a 32-bit Windows program, so the panel starts it with
**Proton** or **Wine**. On the **Client** page you can pick one, point to its path or use your own command.

<details>
<summary><b>macOS</b> (macOS 14 Sonoma or newer)</summary>

<br>

Nothing to install by hand besides Python. *Automatic* uses the panel's own Wine: an open-source Wine build with
[DXMT](https://github.com/3Shain/dxmt), which translates the game's Direct3D 11 to Metal. The panel downloads it (about
500 MB) together with the game in the setup wizard, or on the first PLAY. On Apple Silicon, Wine needs Rosetta 2: the panel
offers an *Install Rosetta* button that asks for your administrator password once.

1. Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/macos/), and Chrome, Edge, Chromium or
   Brave for the panel window.
2. Start the panel in the project folder with `python3 "OpenOrbit Panel.pyw"`. *Create shortcut* on the **Panel** page
   puts `OpenOrbit.app` on your desktop.

</details>

<details>
<summary><b>Linux</b></summary>

<br>

*Automatic* uses Steam's Proton (through [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) if it is
installed), otherwise Wine.

1. Install Python 3.10 or newer (Debian/Ubuntu: also `python3-tk`), and Chrome, Chromium, Edge or Brave for the panel
   window.
2. Install a Proton version in Steam (*Library › Tools*, e.g. Proton Experimental or GE-Proton), or Wine
   (`sudo apt install wine`; Debian and Ubuntu also need `wine32:i386`).
3. Once: the client expects its web login on port 80, which Linux opens only to root. This lets programs open ports from
   80 up without root (the panel reminds you until it's done):
   ```bash
   echo net.ipv4.ip_unprivileged_port_start=80 | sudo tee /etc/sysctl.d/90-openorbit.conf && sudo sysctl --system
   ```
4. Start the panel in the project folder with `python3 "OpenOrbit Panel.pyw"`. *Create shortcut* on the **Panel** page
   adds OpenOrbit to your desktop and app menu.

</details>

The game runs in its own prefix (`server/save/proton` or `server/save/wine`), set up the first time it opens. For *Play with
Friends*, allow incoming connections for Python (on Linux with ufw: TCP 8081 and 7771). Linux and macOS support is newer:
please report problems on [Discord](https://discord.com/invite/openorbit).

## Updates

In this build the panel never checks for updates or installs them by itself. On the **Panel** page, **Check now** asks this
repository for the latest version and **Install update** installs it. **Don't install the author's updates over this build:**
in ZIP mode an update replaces every file that differs from the original, so this build's changes would be gone (the old
files only stay in `server/save/update/`).

<details>
<summary>How updates work</summary>

<br>

- **Downloaded as a ZIP** (no Git needed): the new version's archive (about 2 MB) is downloaded, changed files are replaced
  and removed files are taken out. Old versions are kept in `server/save/update/` (last two updates).
- **Cloned with Git:** the panel fast-forwards with `git`. If you changed tracked files or have commits of your own, it
  changes nothing and tells you.
- Your saves, settings, logs, worlds, downloaded game images and the game client are never touched.
- **Coming from the old name (DarkOrbit Server Emulator):** versions from before 24 October 2026 can't update themselves.
  Download the ZIP once more and copy its contents over your folder; your saves, settings and the game stay.

</details>

## FAQ and tips

<details>
<summary><b>In-game tips</b></summary>

<br>

- Pick the game's own language on the client's login screen (the selector at the top, before START).
- 2D or 3D: *Settings › Display › Choose 2D version*, Save, OK; the game opens in that mode next time.
- Missions are taken at Mission Control in the stations. Quit with the in-game logout button: it saves cleanly.
- *Game Settings › Developer › GM console* turns on the game's hidden admin window (Ctrl+Shift in the game):
  teleport, spawn aliens and boxes, give items, finish missions, reset cooldowns.

</details>

<details>
<summary><b>Good to know</b></summary>

<br>

- Don't run `DarkorbitLauncher.exe` from the client folder: it may update the client from the official servers and break
  compatibility. Start the game from the panel. When a new client version comes out, the panel offers a one-click update.
- This build runs client 1.1.119; its protocol was adapted from the client's code. The server keeps 1.1.117's protocol, so a
  1.1.117 client works after a rollback (see [Notes for maintainers](#notes-for-maintainers)); this copy no longer has that client. For another version the panel can adapt the protocol from the new client's code (*Client* page; needs
  `pip install capstone`).
- A save that is being played opens read-only in the character editor; every save from the editor keeps a backup of the
  previous state.
- Bot players (the **Bots** page) fill the maps, the chat, the clans and the auction: see [Bots](#bots).

</details>

<details>
<summary><b>Where your data is</b></summary>

<br>

| Path | Contents |
| --- | --- |
| `server/save/slots/<save>/` | A save slot: `profile.json`, its settings and its backups (`backups/`) |
| `server/save/worlds/` | Your worlds from the World Editor |
| `server/save/panel.json` | Panel settings (language, game folder, display, backups) |
| `server/logs/` | Server, client and panel logs |
| `DarkOrbit_Version1.1.119/`, `DarkOrbit_Version1.1.117/` | The game clients, if the panel downloaded them |
| `server/save/update/` | Backups made before each change of this build (`backup_<name>_<time>/`) and by updates |
| `server/cdn/do_img/` | Game images fetched from the official CDN the first time the game shows them |
| `server/save/proton/`, `server/save/wine/`, `server/save/wine_engine/` | Linux and macOS: the game's prefix and the panel's Wine |

Everything is created on first run and stays on your computer.

</details>

## Changes in this build

This build is based on [OpenOrbit](https://github.com/kaanumay/OpenOrbit) by kaanumay, upstream commit `5511c73` (7 November 2026). It was reworked between **9 November and 6 December 2026**. This section lists everything that was added, changed, fixed and removed in that time.

- **Client:** DarkOrbit **1.1.119**. The old client 1.1.117 was deleted on 6 December (user request); the server keeps its protocol, so a 1.1.117 client put back still works after a rollback, see [Notes for maintainers](#notes-for-maintainers).
- **Panel name:** "OpenOrbit" (`server/panel/build.json`). From 13 November to 6 December the build was called "World of Dark Space Age".
- **Main game world:** "Dark Age", in `server/save/worlds/dark_age.json`.
- **Author's later updates:** only their bug fixes were taken. Everything else stays this build's own version, see [Fixes taken from the author's updates](#fixes-taken-from-the-authors-updates).

Contents:
1. [Highlights](#highlights)
2. [In the game client (BepInEx plugin)](#in-the-game-client-bepinex-plugin)
3. [Gameplay and server](#gameplay-and-server)
4. [Clans](#clans)
5. [Passes](#passes)
6. [Panel](#panel)
7. [World Editor](#world-editor)
8. [Auto Mode](#auto-mode)
9. [Bots](#bots)
10. [Settings added or changed](#settings-added-or-changed)
11. [Bug fixes](#bug-fixes)
12. [Removed](#removed)
13. [Notes for maintainers](#notes-for-maintainers)
14. [Timeline](#timeline)

---

### Highlights

- **18 custom maps:** Boss A/B for every company, Frost World and Dark Frost for every company, Big Boss, Proxima, Infernal and 7-1 to 7-3. Each has its own background, name, minimap and spot on the galaxy map. Since 6 December the backgrounds are DarkOrbit's own painted map art in each map's colour: crystal citadels and crystal fields, planets, a station, a mothership, a black hole. Every company's maps are in its colour (EIC light blue or blue, MMO red or red-orange, VRU green); each Boss A arena is an asteroid ring with the company's homebase inside the nebula.
- **Every language:** everything this build added speaks the panel's eight languages: the panel itself, the plugin's windows in the game, the server's messages and the quests that were written in Russian.
- **Dark Age is the default world:** every save on the standard world moves to it once, and new saves start in it.
- **Ported from Dark Dominion:**
  - Reactors, with all their mechanics.
  - The H.I.T.A.C. Generator and Spaceball Fanshop events.
  - Ghost Attack.
  - The Hermes Gate, built on the panel's Galaxy Gates page or as the 12th gate of the game's Galaxy Gates window.
  - 86 quests for levels 20–28.
  - Item upgrades up to level 30, paid in credits or uridium.
- **Friendly fire is back:** your own company and allied clans can be attacked everywhere except on X-1 and X-2. Your own clan and group can never be attacked.
- **Xeno Resonator** support for client 1.1.119.
- **Euro jackpot:**
  - Bonus boxes drop euro cents.
  - Euro buys the Uridium Bank, Ghost Attack and Galaxy Gate auto-complete tokens.
- **Galaxy Gate auto-complete tokens:** a "Complete now" button with full rewards, after you have completed the gate once yourself.
- **A new in-game clan window** that replaces the old one.
- **Seven new World Editor sections:** Weapons, Ships and Slots, Cooldowns, Assembly, Designs, Reactors and Upgrades. Most other sections can edit far more than before.
- **New in-game controls:**
  - zoom with + / − and the mouse wheel;
  - autolock on Q;
  - box vacuum on Z (on) and X (off);
  - the P.E.T.'s Kamikaze gear on F, the FPS monitor on G;
  - folding the event score box (Infiltration …) with a click on its title;
  - copying names from chat.
- **Buff timers** in the game for Asmodeus Fervor, the IDB-125 ramp, company bonuses and the effects on your ship, and a choice between the old (2D) and new (3D) EMP, Smart Bomb and Insta-Shield look.
- **Item names and tooltips** show the values of your world, for example ammo damage and generator stats.
- **Bots:**
  - They play 14–16 hours a day, and around the clock while your Auto Mode runs.
  - They go to events, save up for top gear and respect top-ranked pilots.
  - They buy and use P.E.T.s, and take revenge for a friendly kill together with their friends and clan mates.
  - Lag with 3,000 bots is fixed.
- **Passes:**
  - Season Pass seasons last 7 days.
  - The days of every pass can be edited in the panel.
- **The panel no longer checks for or installs updates on its own.**

---

### In the game client (BepInEx plugin)

The plugin is `server/panel/plugin/OpenOrbitPatch.dll`. Its source is in the same folder, and every new feature has its own `.cs` file registered in `Patches.cs`. The panel installs the DLL into the client on PLAY. It also writes the data files the plugin reads into `<client>/BepInEx/openorbit/`.

| Feature | How it works in the game | File |
|---|---|---|
| Custom map looks | Background, name at teleport and minimap of the custom maps and of the Hermes Gate map; planets and decor kept. A map whose client map has no background layer at all (the Hermes Gate on "GG Orb") gets its picture on a backdrop of its own that follows the camera and the zoom | `MapLooks.cs` |
| Custom maps on the galaxy map | The new maps are drawn as hexes on the star system map; their pictures are loaded once per session | `SpaceMap.cs` |
| Zoom | + / − keys and the mouse wheel zoom out and in, in 2D and 3D; name labels and the background stay correct | `Zoom.cs` |
| Background covers the screen | On every map and at every zoom the map's picture fills the whole screen. Near a map's edge the client's parallax used to slide the picture away until up to half the screen was black; now the picture stops at the screen's edge and moves on again once it covers by itself. Only the visible part of the picture counts (most pictures fill the top 62–64% of their texture), and a picture smaller than the view is enlarged about its own centre | `Zoom.cs` |
| Autolock | **Q** locks the nearest alien, Q again picks the next nearest; Q does nothing else | `Autolock.cs` |
| Target HP / shield | The HP and shield of the selected alien or bot are shown in the top message line, at most once a second and only when they change | `Autolock.cs` |
| Box vacuum | **Z** turns it on, **X** turns it off; an on-screen message shows the state | `Vacuum.cs` |
| Slots from the world | Ship, drone (including design cells) and P.E.T. slot counts from the World Editor show in the in-game hangar | `ItemSlots.cs`, `DroneDesignSlots.cs` |
| Names and tooltips with your values | Ammo names show damage in brackets, e.g. "RSB-75 (x7.5)" or "Hellstorm (6000)". Tooltips of ammo, rockets, launcher rockets, mines, CPUs, shield generators, P.E.T. gear and protocols, techs, formations and refinery ores show the world's numbers instead of the standard ones (68 items in Dark Age) | `AmmoNames.cs` |
| Ship, drone and P.E.T. descriptions with your slots | The shop's ship panel (lasers, generators, extras, ship modules, HP, speed, cargo) shows the server's own numbers of every ship and design; the client showed its own, e.g. Hammerclaw Plus 12 / 14 while the server gives 14 / 16 and Dark Age 18 / 18. A ship, drone or the P.E.T. whose slots the world changed gets a line below its description with all its slots ("Слоты в этом мире: Лазеры 30 · Генераторы 30 · Дополнения 7 · …"), and a drone's own count in its text follows the world ("Эпический дроид с 4 отсеками") | `ItemDescriptions.cs`, `AmmoNames.cs` |
| Assembly recipes | The Assembly window shows recipes as edited in the World Editor, with the build time the server really waits: the panel's Assembly waiting time applies (at 0 every build shows and takes 1 second) | `AssemblyRecipes.cs` |
| Have / need numbers | The have / need cells of Assembly, Upgrade (and its skip cost), Hyperforge and Xeno Resonator group numbers with dots, e.g. 999.999.999 instead of 999999999, and the text shrinks until every digit fits (it was cut with "…"). An Assembly material above 2,147,483,647 per build shows its real need (the client keeps 2,147,483,647 in the recipe) | `CostCells.cs`, `AssemblyRecipes.cs` |
| Euro jackpot and premium | A jackpot row in the User window, updated as soon as euro is collected; a premium countdown next to PREMIUM | `JackpotRow.cs` |
| Hit points line in the Upgrade tab | An item whose upgrade also raises the ship's HP (UGS-HP01: +0.1% per level) gets a second bonus line under the shield's, with the game's hit points icon and a tooltip; it follows the levels of the shield line | `UpgradeHpBuff.cs` |
| Copy names from chat | Clicking a name or avatar in chat copies the name to the Windows clipboard | `ChatCopyName.cs` |
| Missing pictures and texts | The blue and red keys get their large pictures (they were white squares). The Extra Gold Pass gets the Gold Pass picture. The Extra Gold Pass and Monthly Deluxe get a name and a description; the panel writes them in its language. Since 5 December a picture the client has none of at all comes from the panel (`ui/images/items`, copied on PLAY to `BepInEx/openorbit/item_icons`): when the client's atlas has no such picture, the plugin gives its own (UGS-HP01: seen in the Assembly's Upgrade tab and the shop; the hangar takes the same item pictures). An item the client has no code for gets the world's name on its shop tile and above the amount, and its kind under the name (UGS-HP01: "ГЕНЕРАТОР ЩИТА"); they were empty. The Upgrade tab offers items the panel adds to an upgrade class | `MissingIcons.cs`, `AmmoNames.cs`, `LegacyUpgrade.cs` |
| GM window | Opens with **Ctrl+Shift**; it was restored from the old client bundle and still works in 1.1.119, where the client blocks it | `GmHotkey.cs` |
| No refinery cap | Refinery (lab) upgrade counters go past 999,999 and, since 28 November, past 2,147,483,647: the client kept a part's amount in an int and showed "-2.145.967.296 выстр.", the plugin writes the real amount. The refinery's numbers are grouped with dots. The amount list's largest choice is all of the ore, up to 2,147,483,647 per action (it stopped at 214,748,364) | `LabNoCap.cs` |
| Numbers above 2,147,483,647 | Shields, hit points and Skylab storage bigger than the client's 32-bit fields: the server sends them scaled so the bars keep their ratio, and their real numbers on the side; the ship window's shield and nano hull, the P.E.T. window, the hangar's ship info and the Skylab storage show the real numbers, shrunk to fit their cell. A credits or uridium gain above 2,147,483,647 shows as one log line with the real amount ("Получено 3000261048 кред.") | `BigNumbers.cs` |
| Assembly amount | The amount chosen in the Assembly window stays while the same recipe is selected, even when the window redraws | `AssemblyKeepAmount.cs` |
| Galaxy Gate window | A small gold GG icon with the token count under "Extra energy", and a "Complete now" button between "Buy lives" and "Prepare to teleport" | `GateTokens.cs` |
| Hermes Gate in the gate window | A 12th button, "ТЕЛЕПОРТ «ГЕРМЕС»", under the client's 11 gates. It shows the Hermes Gate with its title, background, Dark Dominion's gate picture as the door (it appears with the parts found, from 30% to fully visible, because the client has no part pictures for this gate), parts (of 264), waves (of 15), lives and multiplier from the server, and the energy button builds it like the other gates. The plugin tells the server it has the button, so the gate appears in the window only with this plugin | `GateTwelve.cs` |
| Clan window | A full replacement of the old window, see [Clans](#clans). Since 28 November its numbers are grouped with dots (8.909.134.402), and "Members" shows the panel's clan size ("50 / 300"; it always said "/ 50") | `ClanWindow.cs`, `ClanArt.cs` |
| Buff timers | A small panel at the top left, under the menu bars, lists the buffs the game shows no timer for, each with its level and the time left, counted down every quarter second: Asmodeus Fervor ("3/5 · +48%"), the IDB-125 ramp ("x2.44 / x6"), the Spaceball, Team Deathmatch and Capture the Beacon winner bonuses, and the effects on the ship (slowed −30%, frozen, accuracy loss, weakness −15%, poison, infection, invulnerable, speed limit or boost). Good ones are green, bad ones red. It shows only while there is a buff, can be dragged with the mouse and keeps its place; open windows are drawn over it. The server sends the list when it changes (at most once a second). Panel: Interface > Buff timers | `BuffPanel.cs`, `server/buff_panel.py` |
| P.E.T. kamikaze key | **F** (or K, G, B, N, V, M, T, or off: Interface > P.E.T. kamikaze key) switches the P.E.T. to its Kamikaze gear like the P.E.T. window's button, and launches the P.E.T. first if it is in the hangar. The G-KK1 gear must be fitted; not while typing in a text field, not with Ctrl / Shift / Alt. F is the game's own key for the performance monitor (the Graphy FPS overlay, a debug tool): while F is the kamikaze key, the server gives the client the monitor on **G** at login (`player_profile.client_key_bindings`; the save keeps its own keys), and whichever key is the kamikaze key never toggles the monitor. The other letters are free in the game's key bindings | `PetKamikazeKey.cs`, `PanelSettings.cs` |
| Group window in columns | The group window lists its members in two columns (or three, or one as the game: Interface > Group window), so a big group stays low on the screen: 11 members take 6 rows. The member rows go into a grid inside the window's body, the window is widened by a column, and the client's own sizing gives the height. Since 28 November a long name stays on one line, made smaller (12 pt down to 7, then "…"), instead of wrapping over the member's bars | `GroupColumns.cs` |
| Event score box folds | A click on the title of the event score box (INFILTRATION, Sector Control, Team Deathmatch) folds it to its title; a second click opens it again. A drag still moves it, and the choice is kept for the next event and session. The client's own fold (a click on the first row) only hid the EIC and VRU rows | `ScoreCollapse.cs` |
| EMP, Smart Bomb and Insta-Shield look | Each can be drawn as the 2D mode's effect (the old, classic one) or the 3D mode's, whatever graphics mode you play in (Interface > EMP effect / Smart Bomb effect / Insta-Shield effect: as the graphics mode, old (2D), new (3D)). EMP: blue rings (2D) or lightning over the ship (3D); Insta-Shield: a dark swirl with a hexagon ring (2D) or a glowing hexagon sphere (3D). The client's two Smart Bomb looks are almost the same short flash, so old (2D) also draws the old game's blast wave: a fiery ring with a white shock front runs out from the bomber to the bomb's reach (600) in 0.75 s, over the client's flash. Changes apply in the running game | `EffectStyle.cs`, `SmartBombWave.cs`, `PanelSettings.cs` |
| Reactors | The Dark Dominion reactor animation on the map, and a Reactors window (reactors, research, shop, log) opened from the top menu; its text scales with the window. Since 28 November a selected reactor's HP and shield bars stand just above the picture (the client placed them for the small carrier model, over the picture's middle) | `ReactorVisual.cs`, `ReactorWindow.cs` |
| Event Center | Dark Dominion's H.I.T.A.C. Generator and Spaceball Fanshop window, opened from the top menu | `EventWindow.cs` |
| Top-menu icons | The new Reactors and Event Center items use the same background as the other menu items | `MenuIcon.cs` |
| The plugin's languages | Since 6 December the plugin's own windows and lines (clan window, Reactors, Event Center, gate tokens, Hermes Gate, jackpot row) speak the client's language: their 284 texts in Russian, Turkish, German, Spanish, French, Polish and Portuguese (English as written), with time units per language (4T 3Std, 4j 3h …). The panel copies the table into the client on PLAY | `Lang.cs`, `plugin_texts.json` |
| Dispatch window | The GATE (teleport) tab is removed. Since 28 November a closed window is let go quietly (the log warned "the GATE tab could not be hidden: NullReferenceException" after the Expedition window was closed) | `DispatchNoGate.cs` |
| Text helper | New windows fall back to a font that has Cyrillic letters, so there are no squares | `UiText.cs` |
| Russian letters in client fonts | Client fonts that lack some Russian letters take them from a complete client font. Trinity Trials showed "□егко" and "□ксперт" | `FontFallback.cs` |
| Nicknames without squares | Letters no client font has are drawn with the client's own letters: superscript letters (ᵀᴹ, ᴿᵃᵀᶜᴴᵉᴸ) as the plain letter at 62%, raised like ™; small capitals (ᴀʙᴄ) as the capital at 80%; a few decorations of bot names (Ƭ, Λ, Ł, Š, ㅤ …) as a similar letter. Since 28 November they come from a font made of the complete client font's own glyphs (ARIALUNI), the last fallback of every client font, so every text shows them: the group window (bot names like "ᴄʜɪᴄᴄᴏ" were squares there), clan, log, chat and the names over ships. A client font that has the letter still draws it itself. Windows fonts could not be used: the client cannot make game fonts from them | `FontFallback.cs` |
| Clickable aliens | Aliens the client made unclickable (click radius 0, such as -=[ Command Freighter ]=- on 7-2) can be selected | `Patches.cs` |
| Battle station targets | **Ctrl** attacks a selected Clan Battle Station module, and its HP and shield bars show and follow the damage | `AssetTarget.cs` |
| No red frame | The red warning frame (low hull, radiation) is not drawn. It used to stay on screen as red stripes along the left and top edges | `Patches.cs` |
| Omega AutoTactic window | Opens only from its menu icon or F12, no longer by itself: any other opening is skipped before the window shows. Since 28 November a second guard also catches the window when the client puts it on screen past its window system (about a minute after a login, seen on a fresh save copy): it is switched off at once, and its icon opens and closes it as usual | `OmegaWindowGuard.cs` |
| Euro in the shop total | A product priced in euro shows € in the total (it showed "URI") | `Patches.cs` |
| No booster subscription | The booster "Subscribe" / "Cancel subscription" button is gone | `Patches.cs` |
| Upgrades to level 30 | The Assembly's Upgrade tab goes up to level 30 with the world's prices in credits or uridium and its materials. The time shown follows the panel's upgrade waiting time (at 0: 1 second per step). A step above 2,147,483,647 (the client keeps a step in a 32-bit field) shows its real amount in the need cell, and the server charges the real amount | `LegacyUpgrade.cs`, `CostCells.cs` |
| Test helpers | A scripted live check (Xeno Resonator, reactors and, since 27 November, the client fixes: Omega window, red frame, fonts, background cover, alien click, battle station, shop total, Assembly levels; since 28 November the background cover measured on every map, the gate window's 12th button, the texts of the shop, hangar, clan window and refinery, the refinery's Upgrade tab, one Assembly recipe and item texts as the client gets them, numbers above 2,147,483,647 in the ship, P.E.T., hangar and Skylab windows and the bars, the refinery's amount choices, the EMP / Smart Bomb / Insta-Shield effects drawn 2D and 3D, the kamikaze key and the buff panel, F against the FPS monitor, the score box fold and the Omega window's guards, the key bindings the client got, the group window's columns and a selected reactor's bars, the names in the group window and which letters the fonts draw, and real input: keys and mouse clicks / drags sent to the game's own window as the Windows messages a real key or mouse sends (the cursor is moved only while nobody uses the computer and put back after), a Smart Bomb sent by the server awaited, the Expedition window destroyed by the window system; since 4 December the "+amount" heal numbers the client drew, counted by kind and awaited, and screenshot bursts; since 6 December a map's background alone, windows hidden and zoomed out, the plugin's texts in a language chosen for the check, and a quest's texts in it with the quest window; several checks one after another in one session) and a one-time "Start" on the launch screen, used for testing; they act only when their trigger file (`live_check.json`, `start_once.txt`) exists. The heal-number count (`HealSeen.cs`) only counts, it changes nothing | `LiveCheck.cs`, `WinInput.cs`, `HealSeen.cs`, `StartOnce.cs` |

The plugin files that existed before were extended:
- `Images.cs` dumps item icons from all atlases for the panel.
- `QuestTexts.cs` and `LegacyUpgrade.cs` were kept working with the new data. `QuestTexts.cs` also shows the titles and descriptions of the Dark Dominion quests; since 6 December a quest written in Russian shows its text in the client's language (English for a language without one).

---

### Gameplay and server

#### New content
- **Custom maps (18).** Each has an entry level, a portal and its own space color.

  | Maps | Entry portal | Entry level | Background (since 6 December) |
  |---|---|---|---|
  | Boss EIC A / Boss MMO A / Boss VRU A | 2-3 / 1-3 / 3-3 | 7 | An asteroid ring with the company's homebase inside the nebula: light blue / red / green |
  | Boss EIC B / Boss MMO B / Boss VRU B | 2-4 / 1-4 / 3-4 | 8 | A giant rock under a sun among sea mines and asteroids: blue / red-orange / green |
  | Big Boss | 1-5, 2-5, 3-5 | 17 | Red-orange: a black hole portal under lightning (in the spirit of the Zeta gate) |
  | Proxima | Big Boss | 18 | Red: two planets joined by red lightning |
  | Infernal | Proxima | 19 | Orange: burning dust, a sun, a planet and wrecks |
  | Frost World EIC / MMO / VRU | 2-7 / 1-7 / 3-7 | 19 | A crystal citadel: light blue / red-orange / green (VRU's darker since the user found it too bright) |
  | Dark Frost EIC / MMO / VRU | from the Frost World of the same company | 20 | A crystal field: blue / dark red / dark green |
  | 7-1, 7-2, 7-3 | 4-4 → 7-1 → 7-2 → 7-3 | 21 / 22 / 23 | Purple: a nebula arc with planets / a nebula with a planet / a black hole with lightning and asteroids |

  - The maps live in the Dark Age world and in the World Editor's standard draft. The standard world itself has none.
  - **Backgrounds** (6 December, user request "natural for OpenOrbit, not soapy: crystals, planets, bases"): each is one of the painted map backgrounds of DarkOrbit's HTML5 client (Dark Dominion's copy) that no map of the Unity client shows, so no custom map looks like a map you know. Each is graded to the colour asked for that map, scaled to the client's 2048 × 1276 and sharpened, and its galaxy map hexagon is cut from it (`tools/map_backgrounds`). The first pictures (9 and 11 November) were drawn from noise and looked blurred. The Hermes Gate map keeps its painted picture. The stations, planets and asteroids of the client maps the custom maps stand on stay in front of the picture (WarGame stations on Frost World / Dark Frost EIC and 7-1 to 7-3, for example).
  - **Company colours** (user rule, 6 December): EIC's maps are light blue or blue, MMO's red or Frost World MMO's red-orange, VRU's green or yellow-green. The three Boss A maps are one asteroid ring in the three colours, and the three Boss B maps one picture (the giant rock under a sun) in the three colours, both picked by the user.
  - **Homebases in the Boss A rings:** each company's homebase from Dark Dominion's art sits in the middle of its ring, inside the nebula as in the user's example: the hull takes the nebula's colour, is darker than the nebula around it and has its light over it as haze.
  - **No borrowed looks:** the user recognised the first Proxima picture as the "???" map with the cubes. Every candidate picture was then compared with all 96 minimaps of the client (a minimap is its map's own picture): Proxima's was "???" (42), Big Boss's was 2-BL and Boss VRU B's 1-BL, Boss VRU A's had Devolarium's star and Boss MMO B's the look of the 5-x maps. Those five were replaced, Boss MMO A's too (it repeated 7-1's picture in another colour). The pictures match no minimap except the Boss B one: it is the client's 2-BL painting, recoloured, used because the user chose it.
  - Mode exit portals that led to X-1 were removed from these maps.
- **Dark Age world content:**
  - The aliens of 2-1 to 2-8 were copied to 1-x and 3-x.
  - Quests were matched to the aliens and ores on each map, and 18 new clean-up quests were added for the new maps.
- **Leonov bonus** works on the Boss A and Boss B maps of your own company, like on the home maps.
- **Ghost Attack** (from Dark Dominion) takes the place of the "NPC blast" tech:
  - 75,000 hull damage per second for 10 seconds to every alien within 5,000;
  - 2-minute cooldown;
  - sold for 5 € of euro jackpot.
- **Xeno Resonator (client 1.1.119)** works on the server:
  - window, inventory, upgrade, effects and slots;
  - drive field, recycling and the synthesis tabs;
  - a top-menu item.

  It falls back cleanly on client 1.1.117.
- **New 1.1.119 content:**
  - The 34 new client items can be given and edited in the World Editor.
  - The 4 new designs appear in the Designs section.
  - Erebus has capacity 5 and deals ×3.5 damage to Black Light aliens.
- **Reactors** (from Dark Dominion, `reactors.py`, `reactor_world.py`, `data/reactors.json`):
  - **Types:** XENO-R01, SEP-R01 and OSM-R01 mine Xenomit, Seprom and Osmium, including while you are offline.
  - **Buying:** order with delivery or buy at once; cargo generators in 5 slots.
  - **Growth:** levels 1–20, six research lines, repair and upgrade.
  - **Placing:** within 250 of your ship on allowed maps; collect into the cargo.
  - **Combat:** reactors shoot at attackers. Bots' reactors can be destroyed for loot. Enemy bots attack your reactors. Since 28 November a reactor's range (1,000) grows with the panel's laser weapon range, so it reaches as far as the pilot's lasers do (lasers at ×1.6 = 1,120: reactor 1,600; before, the pilot outranged it). A selected reactor shows the client's HP and shield bars just above its picture (they sat over its middle).
  - **Bots' reactors** stand only on maps where a bot has reached the level the type needs (XENO 23, SEP 24, OSM 25). None of the current bots has, so the maps have none.
  - **Waiting times:** follow a "Reactors" multiplier in the Timers settings.
- **Dark Dominion events** (`dd_events.py`, `data/dd_events.json`):
  - **H.I.T.A.C. Generator:** tickets drop from the H.I.T.A.C. mothership.
  - **Spaceball Fanshop:** coins come from Spaceball goals.
  - Both are opened in the in-game Event Center, the panel's Event Center page and the World Editor.
- **Spaceball goals:**
  - 30 Dark Dominion goal boxes (coins, uridium, credits and ammo) on top of the 7 prize boxes.
  - The winning company's bonus is any of 12 bonuses for a set number of hours.
- **Galaxy Gate auto-complete tokens (GGEU):**
  - A token completes a built gate at once with its full rewards, including EP and honor.
  - It works only after you have completed that gate once yourself.
  - Sold for 10 € of euro jackpot.
  - Used from the panel's Galaxy Gates page or from the in-game gate window.
- **Enemy-summoning CPUs.** All 9 were checked:
  - They work on every map except X-1 and X-2, and not inside a gate. The CPUs that open a teleport work as before.
  - The Frozen Portal CPU got its data (X-3 to X-8, cooldown group 54, 60 s).
  - The Bountiful CPU works at any time.
  - A refused use shows the reason on screen: cooldown, wrong map or event not running.
- **Hermes Gate** (from Dark Dominion, `data/gates.json`, `galaxy_gates.py`):
  - The client's Galaxy Gates window has a fixed set of 11 gates, so the Hermes Gate was built on the panel's **Galaxy Gates** page. Since 28 November the plugin adds a 12th button for it to the game's own window (`GateTwelve.cs`), where it is built with energy like the other gates. The panel page still works.
  - **Building:** 264 parts from the generator, which spends free energy first and then uridium; duplicates raise the multiplier.
  - **Playing:** "Prepare jump" opens its portal next to your base in X-1. The gate plays on its own map with its own name and background: 15 waves, 5 lives, from pilot level 23.
  - **Rewards:** EP, honor, credits, uridium, UCB-100 and RSB-75, log disks, Schism and red booty keys. Lucky rewards: LF-5 (50%), the Hermes drone design (33%), and the SG3N-B03 shield when neither of those comes.
  - Quests that ask for gate completions count it.
- **Dark Dominion quests from level 20** (`data/quests.json`, ids 402000–402800):
  - 86 quests for levels 20–28, with their Russian titles and descriptions.
  - Their conditions use the client's own types: kill, damage, travel in radiation, collect, salvage, sell ore, visit a spot, use ammo, complete gates, no death, time limits.
  - Adapted to the Dark Age world: an alien or map the world does not have is replaced by the nearest one or dropped, and a reward item OpenOrbit lacks is replaced.
  - Since 6 December a client in another language gets them in its own: the panel translates their Russian lines (the level line, kill / collect / sell / damage / visit / time conditions, maps, ores) into the other seven languages when it writes the quest texts on PLAY (`server/panel/quest_i18n.py`). The same goes for the Dark Age world's clean-up quests.

#### Languages (6 December)
- **Server messages added by this build** come in the client's language (the one it logs in with), in the panel's eight languages, English for any other: the euro shortage, the Hermes Gate's completion, lives and loss, the world boss Dreadfyre's buffs, the summoning CPUs, the target and box-vacuum lines, the Reactors window and its messages (resource and research names too), the Event Center's messages and ticket names (`server/texts.py`, the tables in `reactors.py`, `dd_events.py`, `world.py`, `combat_items.py`, and `data/reactors.json`, `data/dd_events.json`). Before, they were in Russian or English only.
- The plugin's windows and the quests: see [In the game client](#in-the-game-client-bepinex-plugin) and the Dark Dominion quests above. The panel: see [Panel](#panel).

#### Ship and combat
- **Friendly fire:** players and bots of your own company and of allied clans (alliance or non-aggression pact) can be attacked again.
  - Not on X-1 and X-2 (1-1, 1-2, 2-1, 2-2, 3-1, 3-2).
  - Never your own clan or your group.
  - An allied bot fights back only when you have attacked it in the last 60 seconds.
  - Same-company reactors can be attacked under the same rule.
- **Emperors** (-=[ Emperor … ]=-) are always on the minimap, at any distance.
- **P.E.T.** levels go up to 50; the original stopped at 20.
- **View range and weapon range** settings, with fine-tuning rows. The values are shown in game units, not ×1 / ×2.
- **Box vacuum:**
  - **What it collects:** bonus boxes, resource boxes (Scrapium, Mucosum …), cargo you may take (your own, your group's or nobody's), and every event drop opened by touch. Event drops include Spaceball, H.I.T.A.C., Chromin, map events, boss chests, Vortex coins, Plutus' Experiments, world-boss buffs and Galactic Strife crates.
  - **What it leaves:** boxes opened with a key (booty, Echo chests, Apotheosis booty). The ship opens those by standing on them.
  - **How much:** up to 30 boxes per pass, within the vacuum radius.
- **Booty chests:**
  - Opening time is set in the World Editor in tenths of a second; Dark Age uses 0.5 s instead of 3 s.
  - Each booty box can drop on the maps only during its event or all the time.
- **CBO-100** also restores hull, not only shield, when firing at aliens.
- **Refinery (lab):** the 1,000,000 cap on upgrade charges is gone on the server, and the client's 999,999 cap is gone too. Since 28 November a part holds up to 10<sup>15</sup> (it stopped at 2,147,483,647).
- **No 2.14 billion cap on amounts** (28 November, `worlds.BIG` = 10<sup>15</sup>): rewards of aliens, gates, boxes and events, shop and auction prices, item counts, quest targets, reactor capacity and HP, bot rewards, Assembly amounts and the save editor's item, ore and ammo counts. Credits, uridium, EP, honor, item amounts and ore counts are 64-bit in the profile and in the client. Later the same day the rest went too: the shields of your ship, aliens, Clan Battle Station modules and reactors, those modules' HP, the Skylab storage (with the storage multiplier), prices of services (P.E.T., Skylab, warp) and ore prices have no cap on the server, and the Skylab auto-build can keep up to 10<sup>15</sup> credits (2,000,000,000 before). The client keeps shields, module HP and the storage in 32-bit fields, so `fit32.py` sends them scaled (bars keep their ratio) and the plugin shows the real numbers (`BigNumbers.cs`). A credits or uridium gain over 2,147,483,647 goes as one log line with the real amount (as up to 5 lines that add up to it for a client without this plugin; EP and honor lines were never cut). With the panel's own limits a service price is at most about 1.2 billion and an ore price about 60 million, so the client's 32-bit price fields are never reached. What the client itself cannot go past: 2,147,483,647 per action when refining, selling ore or moving it from the Skylab, and one damage number per hit.
- **Galaxy Gates:** aliens hiding in a corner regenerate only their shield, not their hull. Since 28 November gate aliens do not regenerate at all: no HP, no shield refill, also not the Cubikon-like regeneration, in Galaxy Gates, event gates and mode waves (and the raiders of a Clan Battle Station).
- **Cloak:** a cloaked ship is now shown cloaked to yourself after login and map changes, not only your P.E.T.
- **Energy Leech with every laser ammo but SAB-50** (28 November): the tech's 10% HP transfer worked only with LCB-10, MCB-25, MCB-50 and UCB-100; now with every laser ammo (A-BL, PIB-100, EMAA-20, IDB-125, JOB-100, RB-214, SBL-100, VB-142, RSB-75, RCB-140, CBO-100, the Spacecup ammo) except SAB-50, which deals shield damage only (`items.json` technology `no_leech`).
- **Buff timers, kamikaze key, effect looks** (28 November): see the plugin table above.
- **Singularity on clan bases** (4 December, player report): Venom's and Cyborg's Singularity can target a Clan Battle Station module you may attack (centre or satellite, within the ability's reach). The poison hits the module's hull once a second with the same values as on an alien (Venom 1,500 rising by 200, Cyborg 6,900 rising by 300), shows a damage number and the module's HP bar, and ends with the ability; Cyborg's still ends when another target is clicked, a module too. A module that may not be attacked (own clan, same company, a protecting deflector) refuses it with the game's own message. The client draws Singularity's swirl only on ships, so a module shows the numbers and the bar.
- **Heal numbers on your own ship** (4 December, player report and user request): every HP or shield gain shows as a rising "+amount", HP green and shield blue (the client's own heal line). New: Energy Leech (one number per shot, together with CBO-100's hull leech), the shield drained by SAB-50 and CBO-100 from aliens, Clan Battle Station modules and players, SAR / CBR / PIR launcher rockets and SR-5, Orcus' Assimilate, Pusat Plus' Stim Barrier, the World Boss healing beacon and Dreadfyre boxes, the Astral boss heal, a P.E.T.'s Friendly Sacrifice and Aegis' shield repair on group members. Already shown before: repair bot, Solace, Aegis / Hammerclaw repairs, Backup Shield, Battle Repair Bot, instant repair, P.E.T. repair, mimesis chest, LoW and Sector Control repairs. The shield's own refill over time (and Diamond's) shows no number, as in the game.
- **Mines and the nano hull** (4 December, player report): ACM-01, DDM-01, IM-01 and Curcubitor's mine take the hull part of their damage from the nano hull first, then from HP, like every other damage. ACM-01 and IM-01 still never destroy a ship on their own.

#### Economy
- **Euro jackpot:**
  - Bonus boxes give euro cents; chance and amount are settings.
  - The full Uridium Bank costs 10 € (half full: 5 €).
  - Shop items can be priced in euro (unit "€").
  - Euro can be a reward in boxes, set in the World Editor.
- **Auction:**
  - An outbid bid loses 50% at once, for players and bots alike.
  - Bots bid more aggressively and may raise a bid up to 10,000% (×100) of the lot's price.
  - Auto-bid has an "Off" button.
- **Premium:**
  - The panel switch is respected.
  - Daily, weekly and monthly premium items activate at once.
  - The client is told about every premium change.
  - A countdown shows in the User window.
- **Skylab auto-build** (setting and Skylab page): modules are built and upgraded automatically, keeping a minimum amount of credits.
- **Selling:**
  - All ammo and whole extras tabs can be sold from the panel's Hangar.
  - Special ammo without a price sells for 1,000 credits each.
- **Shop quantity box:** every product that can be bought more than once has the "Quantity" box with 5 / 20 / MAX. The real game gave it only to some. Products owned once keep none: ships, designs, drones, levelled P.E.T. gear, once-only packages, N.O.V.A. captains and packages with a unique item.
- **Item upgrades up to level 30** (like Dark Dominion; `upgrades.py`, `data/upgrade_levels.json`):
  - Every upgrade class of the Assembly's Upgrade tab has a currency (credits or uridium), the price and time of level 1, and optional materials.
  - Level n costs n × the price and n × each material, and takes n × the time. The panel's upgrade waiting-time multiplier still applies, and since 28 November the client shows the waited time too (at 0: 1 second per step).
  - The prices follow Dark Dominion's: LF-3 2,151,000 credits, LF-4 7,500 uridium, LF-5 110,100 uridium per level step, and so on.
  - The client shows the same steps and prices, up to level 30. Since 28 November a step may cost more than 2,147,483,647 (up to 10<sup>15</sup> per step in the World Editor): the server charges the real amount, and the plugin shows it in the Upgrade tab although the client keeps 2,147,483,647 for the step internally.
  - Edited in the World Editor's new **Upgrades** section.
  - Since 5 December the UGS-HP01 shield generator can be upgraded: the client's own classes left it out. It is upgraded like LF-5, in LF-5's class (class 6: step 1 costs 110,100 uridium, step n n × that; user request, it was in class 2 with 7,500 for a few hours). `data/upgrade_levels.json` `extra_items` adds it on the server, and the plugin adds it to the client's recipe (the Upgrade tab lists it with its picture). Each level gives +1.0% shield and +0.1% to the ship's maximum HP (`items.json` `hp_bonus_level`, World Editor > Weapons); the Upgrade tab shows both, the HP line with the game's own hit points icon (`UpgradeHpBuff.cs`).
- **UGS-HP01 shield generator** (5 December, user request): 30,000 shield, 80% absorption, and each fitted one, on the ship or a drone, adds 10% of the ship's base maximum HP, +0.1% more per upgrade level of that generator (12.9% at level 30; `items.json` `hp_bonus`, `hp_bonus_level`, `shop.stats`; World Editor > Weapons). The 1.1.119 client has its data but no picture, name or text: the panel and the game now show a picture made from the item's original artwork, the name UGS-HP01 and a full description with the world's values in the panel's language. Since 5 December it is also in the shop's Generators tab for **5,000 € of the bonus-box euro jackpot per generator** (user request; World Editor > Shop, where the price and currency can be changed), and still at the auction. The shop draws it like SG3N-B03, its template (the editor's new Template field), with the same emblem as the other top shield generators. The shop's multipliers and Shop Discount do not apply to euro prices; without enough euro the purchase is refused with "Not enough euro: … Euro comes from bonus boxes."
- **Assembly times:** the times the Assembly window shows follow the panel's Assembly waiting time, as the server waits them (at 0: 1 second for every recipe).
- **Booster subscriptions are gone:** the shop no longer offers them, the button is hidden in the client, and a subscription in a save ends.
- **Every EP and honor bonus on quests and gates** (28 November): quest rewards and Galaxy Gate / event gate completions get the same EP and honor bonuses as an alien: boosters, ship modules (SPC-XP), formations, designs, skills and CBS boosters. Before, a quest counted only the CBS boosters (a 20,000,000 EP quest at ×5 gave 100,000,000 with +70% booster and +20% module, now 190,000,000) and a gate only the gate EP bonus and the CBS boosters. A Dispatch completion still gets no bonus (it is not played); the panel's reward list follows.
- **Shop caps per purchase:** the real game's caps are gone: 200 in the extras tab, 30 for boosters, generators and lasers.
  - Boosters, resources and ammo: any quantity the money affords.
  - Equipment (lasers, generators, CPUs, repair bots …): up to 1,000 per purchase. Each piece is an item of its own, and tens of thousands at once would hang the client.
  - Only the real limited products keep their limit: Luminaflux Alloy and the Echo keys.

---

### Clans

- **A new in-game clan window** fully replaces the old one. It can be moved and resized like the other windows, and it has:
  - **Members:** the member list, ranks and rights.
  - **Applications:** accept or decline buttons.
  - **Diplomacy:** alliance requests to accept or decline, and a list of all clans to propose an alliance or declare war.
  - **Clan life:** news, round mail, a change of company, leaving the clan and the clan info.
- **Clan logo:** a button changes it. Any image size is accepted, e.g. 4K, and it is resized automatically.
- **Treasury:**
  - No weekly payout limit.
  - A uridium tax of 0–5% next to the credit tax.
  - Payouts in uridium with a 20% fee; credit payouts keep their 10% fee.
- **Clan and group size** (28 November, settings **Clan members** 5–300 and **Group members** 2–32): the most players in one clan (game value 50) and in one group (game value 8). The clan size counts for your clan, rival and bot clans; lowering it removes nobody, a full clan just takes no new member. The game's group window grows with every member (checked with 12). The clan window and the panel's Bots > Clans tab show "members / size".
- **Fixes:**
  - The right company crest (EIC showed MMO).
  - No squares in bot names.
  - No client system popup when the tax is changed.

Server side: `clan_view.py` and the clan actions in `panel_channel.py`.

---

### Passes

- **Season Pass:**
  - Seasons last **7 days** by default; the original was 90.
  - The length is edited right on the Events page card and in the "Season Pass seasons" window.
  - A season that has already run longer ends, and its unclaimed rewards are booked to you.
- **Battle Pass:** its length is edited on its Events page card.
- **Voyagers' Ascent and Trinity Trials passes** have a length in days:
  - **0** is the calendar month, as before.
  - **N** starts a new pass every N days from Monday 1 January 2024, so 7 means every Monday.
  - Changing the length keeps the running pass until the end of the current period.
- **Season Pass window fix:** its data is sent at login even when login pop-ups are hidden. Before, the window said the season had not started.

---

### Panel

- **Name, shortcut and support cards** (6 December): they come from `server/panel/build.json`, so two copies of this build can differ only there.
  - `name`: the window title, the sidebar brand (a long name on two lines), the label above each page title, the setup wizard and its welcome page, notifications and the desktop shortcut. Creating the shortcut removes the shortcut under the other name only if it opens this copy's panel; another copy's shortcut stays.
  - `donate_author`: the author's **Buy me a coffee** card with the strip of recent supporters.
  - `crysis`: a second card right under it, **COFFEE FOR CRYSIS♥️** with a cup and a heart. A click opens its `url` in the browser. A USDT (TRC-20) address in `usdt_trc20` shows in a window with a Copy button and a warning to send only USDT on TRC-20. With neither set, the card says the link comes with the next version.
  - This copy: **OpenOrbit**, both cards. The working copy it was made from keeps the name **World of Dark Space Age** (used since 13 November) without cards.
- **In-game pages without the client:** Shop, Hangar, Skylab and Auction work without starting the game. The panel starts the game server in the background when needed.
- **Item tooltips with the world's slots** (28 November): ships and designs show the server's lasers, generators, extras, modules, cannons, refractors, drives and lenses and the world's HP, speed and cargo; drones their item, design and look slots, with the count in their text following the world; the P.E.T. its most slots.
- **Hangar:**
  - Selling ammo and whole extras tabs.
  - Locked P.E.T. gear levels say which P.E.T. level they need.
- **Galaxy Gates page:**
  - Auto-complete tokens and a "Complete gate" button.
  - The Hermes Gate builder: parts, multiplier, energy, generator, "Prepare jump", lives, rewards and waves.
- **Event Center page:** H.I.T.A.C. Generator and Spaceball Fanshop.
- **Events page:** day editors on the Season Pass, Battle Pass and Voyagers' / Trinity pass cards.
- **Save editor:**
  - **Pilot ID:** editable.
  - **"Reset all progress":** back to level 1 keeping only the name; the client settings, Auto Mode settings, hints and premium stay.
  - **Item copies:** one or many, with the same upgrade level, P.E.T. gear level, random attributes, rerolls and stars.
- **Client page:**
  - A check for a newer client.
  - Download of client 1.1.119, BepInEx installation and protocol adaptation.
- **Updates card:**
  - No automatic check and no automatic install; GitHub is asked only when **Check now** is pressed.
  - The "Automatic updates" switch was removed.
  - The raw word "exists" is replaced by "A new version is available."
- **Bots page:** an "Attitude toward you" slider for bots in your clan, which can be pinned or released.
- **Item pictures:**
  - Icons are taken from every client atlas.
  - Shop pack tooltips show the items inside.
  - Booster tooltips show their hours.
- **Panel texts:** every text of the panel exists in its eight languages. Until 6 December the new texts had only Russian and Turkish; that day the 637 missing ones were translated into German, Spanish, French, Polish and Portuguese (`server/panel/lang.py <code>` lists a language's missing texts: none now).
- **Default world** (6 December, user request "ставь мир dark age как стандартный"): `default_world` in `server/panel/build.json` (both copies: `dark_age`). At the first start with it every save on the standard world moves to Dark Age, once (`default_world_done` in `panel.json` remembers it); a new or imported save starts in it. A save can still be set to the standard world in the World Editor afterwards.

---

### World Editor

New sections:
- **Weapons:**
  - Damage and cooldowns of lasers, ammo, rockets and launcher rockets.
  - The CBO-100 hull leech on aliens.
  - Shield generator stats; since 5 December also UGS-HP01's bonus to the ship's maximum HP per fitted generator and per upgrade level.
  - **Speed generators** (6 December, user request): the speed each G3N adds to the ship (G3N-1010 +2 … G3N-7900 +10), 0 to 1,000, with the standard next to each and percentage buttons for all of them (`items.json` `speed_generators`, `shop.stats`). The rows show the model (G3N-7900): the client's names were cut off. The item texts in the game and the panel's tooltips follow ("Увеличивает скорость на 25."), and since the same day the ship has the new speed from the login on.
  - Refinery ore bonuses for lasers, rockets, engine and shield.
- **Ships and Slots:**
  - **Ships:** laser, generator and extra slots per ship.
  - **Drones:** slots, including drone stat and cosmetic slots.
  - **P.E.T.:** slots.
  - **Special slots:** modules, particle cannons, breakers, singularity drives and lenses, plus the limit of one particle cannon type.
  - Items over a new maximum are removed automatically.
  - Drone formation stats, which can be added or removed.
  - P.E.T. protocol stats at levels 1–4.
- **Cooldowns:** P.E.T. gears (also range and damage), ship abilities, techs and combat items.
- **Assembly:** the game's recipes, with parts, result, build time and limits. Recipes can be added and removed, and the client shows the edited ones. An amount can go up to 10<sup>15</sup> since 28 November (before: 2,147,483,647, and 1,000,000,000 before that); above 2,147,483,647 the client keeps that much in its recipe while the need cell shows the real amount and the server charges it.
- **Designs:** stat bonuses of ship, P.E.T. and drone designs, with the new 1.1.119 designs.
- **Reactors:** everything about reactors:
  - prices, delivery and the pilot level each type needs;
  - mining and capacity by level, strength, upgrades;
  - cargo generators, research and rules.
- **Upgrades:** item upgrades up to level 30:
  - the highest level;
  - one card per upgrade class with its items, the currency, the price and time of level 1, and up to 10 materials per level (resources and ores); prices and materials go up to 10<sup>15</sup> per level since 28 November (they stopped at 2,147,483,647);
  - the totals up to the highest level, and a reset to standard per class.

Extended sections:
- **Shop:**
  - Any client item can be added, e.g. LF-4.
  - Prices can be in credits, uridium or euro.
- **Boxes and Loot:**
  - Booty opening time in tenths of a second.
  - The "only during the event / always" switch per box.
  - Euro jackpot as a box reward.
- **Galaxy Gates:**
  - Lucky rewards can be added and removed.
  - Gate pictures.
  - Every gate can be edited, event gates too, including their waves. The Hermes Gate is listed with its picture.
- **Aliens:**
  - Icons for aliens that had none.
  - Cargo ores can be added or removed per alien.
  - HP and shield limits raised to what the client accepts; the old limit was 50,000,000. Since 28 November the shield goes up to 2<sup>53</sup> − 1 like the HP (it stopped at 2,147,483,647), and so does a reactor level's shield.
- **Events:**
  - H.I.T.A.C. Generator and Spaceball Fanshop tables.
  - A Spaceball tab: the company bonus and its hours, prize boxes, and the number of goal boxes.
- **Rewards and Economy:** log disk cost per skill point and the maximum skill points.
- **Section list:** it has its own scrollbar, so the last section is always reachable.

---

### Auto Mode

- **Collecting:**
  - Collects booty boxes, opening them with a key or with the green auto-buy.
  - Mining also collects bonus boxes and cargo boxes; these options are on the Mining tab, not under Quests.
- **Quests:** they send the pilot to the custom boss maps (Boss A, Boss B, Big Boss) instead of always 4-5. Routes include the portals to custom maps.
- **Galaxy Gates options:**
  - Jump into another ready gate on X-1 after a gate is done.
  - Complete gates in a circle: Alpha → Beta → Gamma → Delta → Epsilon → Zeta → Kappa → Lambda → Kronos → Hades.
- **Layout:** the left column scrolls, so the last tab is visible.

---

### Bots

- **Help and chat:**
  - Clanmates always answer help calls.
  - Bots can chat in Russian with the built-in model, and the INT7 pack was switched to Russian.
- **Shop:** bots buy everything:
  - World Editor items, packs, P.E.T.s and their items;
  - boosters and keys;
  - modules, particle cannons, singularity drives, lenses and breakers.
- **Visible P.E.T.s.**
- **They buy and use the P.E.T.** (28 November): from level 8 a bot without a P.E.T. saves its uridium for one (50,000 U), before its top-gear saving; then its gears and protocols are ordinary buys. Its P.E.T. fires next to it at the same target, and its share of the damage (level, protocols, gears) counts in the bot's own hits, not only in its power. Before, the P.E.T. (+7% power) never won against cheaper buys: in the 3,000-bot pack 28 of the 736 bots of level 8+ had one, none with a gear or protocol.
- **Revenge for a friendly kill** (28 November, `bot/revenge.py`): a bot of your own company that you shoot down swears revenge (a whisper) and hunts you for 30 minutes, also though you are of its company. When it is weaker than you it calls its friends first, then its clan mates: online bots of the company that can go hunting (PvP level, power), can reach your map and are not in your clan, until their power together is 1.3× yours (at most 4). They head for your map, the caller writes in the clan chat or whispers to them, and one helper answers. The hunt comes before their other jobs and map events (not before a gate or mode run); it ends when one of them destroys you (the killer tells you), after 30 minutes, or with bot PvP off in the pack. Never on X-1 / X-2, not after an agreed duel. Chat lines in 8 languages, at most one whisper a minute to you.
- **Cargo:** bots collect their own cargo boxes.
- **Auction:** bots bid more aggressively, and they lose half of an outbid bid at once, like you.
- **Events:**
  - **Spaceball:** every bot that can enter 4-4 joins.
  - **H.I.T.A.C.:** about 75% of the bots join.
  - **Other map events:** 60% join.
  - PvE events are chosen far more often.
- **Playing time:**
  - 14–16 hours online a day.
  - Around the clock while your Auto Mode is running.
  - They grind harder and rest less.
- **Top gear:**
  - From level 12, bots save up for top items: Mortifier LF-5 and LF-5, IgniDrive Prime, Grav-Lens Omega, MA-Nidhogg and LEG-Nidhogg, MR-C06, the SG3N-B03 shield and the Plus ships.
  - All 12 Plus ships are now in the shop.
- **Attitude toward you:** set in the panel for bots in your clan.
- **Respect for the top 3 ranks:**
  - **Team calls:** accepted almost always.
  - **Clan invites:** accepted if you hold the highest rank.
  - **Orders:** followed, e.g. hunting on 4-4 or alien hunts.
  - **1-on-1 duels:** accepted with another company if the bot flies at least a Goliath with full LF-3.
- **Performance:** a world with 3,000 bots and 80 online at levels 16–18 no longer lags.
  - The fix is in the lock contention around auction bids, clan lookups and the minute save.
  - The mean world tick went from 75 to 46 ms, and p95 from 319 to 156 ms.

---

### Settings added or changed

New settings, on the panel's **Game settings** page:

| Setting | Group | Meaning |
|---|---|---|
| `view_range` | Your ship | View range, shown in units, with fine-tuning |
| `weapon_range` | Your ship | Weapon range, shown in units, with fine-tuning |
| `box_vacuum` | Your ship | Bonus box vacuum on or off; also Z / X in the game |
| `box_vacuum_radius` | Your ship | Vacuum radius |
| `jackpot` | Rewards | Euro jackpot in bonus boxes |
| `jackpot_chance` | Rewards | Chance of a jackpot drop |
| `jackpot_cents` | Rewards | Cents per box |
| `skylab_auto_build` | Economy | Skylab auto-build |
| `skylab_auto_keep` | Economy | Credits kept by auto-build |
| `mode_pass_duration` | Progression | Voyagers' and Trinity pass length in days (0 = calendar month) |
| `clan_max_members` | World | Clan members: most players in one clan, 5–300 (game value 50) |
| `group_max_members` | World | Group members: most players in one group, 2–32 (game value 8) |
| `buff_timers` | Interface | Buff timers panel in the game (on by default) |
| `pet_kamikaze_key` | Interface | P.E.T. kamikaze key: off, K, G, B, N, V, M, T, F (default) |
| `fx_emp`, `fx_smart_bomb`, `fx_insta_shield` | Interface | EMP / Smart Bomb / Insta-Shield look: as the graphics mode, old (2D), new (3D); the old Smart Bomb with the old game's blast wave |
| `group_columns` | Interface | Group window: one, two (default) or three columns |

Changed:
- `season_duration`: 7 days by default instead of 90.
- `company_pvp` ("Attacking your own company", on by default): it now covers allied clans too, is forbidden on X-1 and X-2, and never allows your own clan or group.

---

### Bug fixes

#### Client and plugin
- **Assembly amount fell back to 1:** the client draws the recipe list again on every inventory change, and each redraw wrote 1 into the amount box. With auction auto-bids that happened every 5 seconds. The plugin now puts the chosen amount back.
- **Client crashes after about 3 hours:** the galaxy-map pictures were loaded again on every opening and never freed, about 190 MB each time in a 32-bit client. They are now cached.
- **Booster list errors:** the premium row the client could not handle was removed, and the timer moved to the User window.
- **Euro jackpot not updating:** the client threw away the jackpot line as "unsupported Command JPE". The plugin now catches it first.
- **Custom maps:**
  - **Black backgrounds:** a renamed map lost its prefab.
  - **Blank IP for map 420:** the maps XML rewrite broke the login data.
- **Zoom:**
  - 2D size runaway.
  - Labels drifting.
  - The background turning black or vanishing while the ship moves.
- **In-game hangar:**
  - Empty after slot changes ("Transform child out of bounds").
  - Fitted CPUs missing.
  - Drone design cells and P.E.T. slots wrong.
- **GM window** broken by the 8 November client update; restored from the old bundle.
- **Key pictures:** the patch never applied (AmbiguousMatchException); it now targets the exact methods.
- **Tooltip numbers:** the wrong number was replaced, e.g. CBR's shield transfer instead of its damage. Only the standard value is replaced now.
- **Windows:**
  - Windows opened directly were invisible; they are now built under the window root.
  - The reactor window text did not scale and Cyrillic letters showed as squares.
  - The Reactors and Event Center menu items had a green background.
  - The Omega AutoTactic window opened by itself in every session.
- **Red stripes** along the left and top screen edges after about 30 minutes of play: the client's warning frame stayed on screen.
- **Squares instead of Russian letters** in some client texts, e.g. "□егко" and "□ксперт" in the Trinity Trials difficulty list.
- **Black screen edges:** the map background did not cover the whole screen on some maps and zoom levels. The Hermes Gate map was all black: its client map ("GG Orb") has no background layer.
- **Black screen edges near a map's edges and corners** (28 November): the 27 November cover enlarged the picture about the screen's centre, which cannot help once the picture's edge has passed the centre, and it measured the whole texture although only its top part holds the picture. On 1-1 at the top-left corner the picture covered only the bottom-right quarter of the screen. Checked on all 56 maps at two corners and at the farthest zoom.
- **Numbers cut in the have / need cells:** the player's uridium showed as "10,553,8…" in the Upgrade tab, and needs had no grouping ("1979250").
- **Squares in nicknames:** letters like ᵀᴹ in a pilot's name showed as squares over the ship and in chat.
- **Build and upgrade times:** the Assembly window showed the recipes' standard times (hours) and the Upgrade tab the table's time, while the server finished in 1 second with the waiting time at 0.
- **Ship numbers in the shop** (28 November): the ship panel showed the client's own lasers / generators, which match neither the server nor the world (Hammerclaw Plus 12 / 14, Defcom 3 / 5, Yamato 2 / 2 while the server gives 14 / 16, 12 / 8, 8 / 12).
- **Refinery part over 2,147,483,647** (28 November): the client showed it as a negative number ("-2.145.967.296 выстр."); the server also stopped a part at 2,147,483,647.
- **Clan income in the client's own clan data** was cut at 2,147,483,647 with a warning at every login (8,756,821,433 on 25 November); the plugin's clan window always showed the real amount.
- **-=[ Command Freighter ]=-** on 7-2 could not be clicked.
- **Clan Battle Station** (e.g. a bot clan's station on 4-1): its HP was not shown and Ctrl did not attack it.
- **Shop total for euro products:** a product priced at 10 € showed "10 URI" in the total.
- **"Members: N / 50"** in the clan window stayed at 50 whatever the clan size (28 November).
- **The Omega AutoTactic window on screen again** about a minute after a login (28 November): the client showed it past its window system, so the 27 November guard did not see it; a second guard switches it off.
- **Squares in bot names in the group window** (28 November): only the names over ships and chat lines were rewritten for superscript and small-capital letters; every text now gets them from the look-alike font. Long names also wrapped over the member's bars.
- **"dispatch: the GATE tab could not be hidden: NullReferenceException"** in the client log (28 November): the plugin kept reading a closed Expedition window, whose own getters throw.
- **Raw item ids in the Event Center** (6 December, found in the live check): the reward list and the Fanshop showed "PET FUEL", "ORE SEPROM", "SENTINEL" or only "(x2)" instead of the item names, in every language. The window asked the client for the names without the item category; it now gets "Топливо для P.E.T.", "Сепром", "MCB-25 (x2)" and so on in the client's language.

#### Server
- **Premium:**
  - A daily premium won at auction went to storage instead of activating.
  - Premium won mid-session was not shown until relogin.
- **"Reset all progress"** also reset the client settings; it keeps them now, and the lost settings were restored once.
- **Season Pass** said "not started" when login pop-ups were hidden.
- **Xeno Resonator:**
  - Rewards went into invisible storage.
  - Recycling left the client waiting.
- **Apotheosis portal:** it could not be opened because bot kills were not counted.
- **Galaxy Gates:**
  - "Complete now" could be pressed any number of times, even for a gate that was not built or open.
  - Its rewards lacked EP and honor.
  - Aliens restored their hull in a corner.
  - Completions (and event gates) ignored the EP / honor boosters, ship modules and other bonuses (28 November), and gate aliens still refilled their shield (28 November, player reports).
- **Quests ignored EP boosters and modules** (28 November, player report): only CBS boosters counted.
- **Energy Leech did nothing with A-BL** and the other laser ammo outside LCB-10, MCB-25, MCB-50 and UCB-100 (28 November, player report); now only SAB-50 is left out.
- **Item copies:** the save editor's copy left out the Xeno Resonator effect and the paid upgrade record; a copy now takes every per-item record, up to 1,000 copies at once (28 November, player request; 100 before).
- **Bots without a P.E.T.:** bots of level 8+ almost never bought one and never used one in a fight (28 November, player report).
- **Singularity (Venom / Cyborg) could not be used on clan bases** (4 December, player report): a targeted ability looked for its target only among the aliens, so a selected station module got "no target".
- **ACM-01 / DDM-01 ignored the nano hull** (4 December, player report): health-damage mines took their hull damage straight from the hit points.
- **Energy Leech healed with no number** (4 December, player report): the HP rose on every shot, but no green "+amount" appeared; the shield leech had no blue one either. See [Ship and combat](#ship-and-combat).
- **Rocket launcher salvos at aliens did nothing** (4 December, found in the game's log, 31 times up to 25 November): the launcher's damage against aliens stopped with `NameError: name 'LASERS' is not defined` after the rockets were spent, for manual salvos and the automatic RL-LB1 alike. Salvos at Clan Battle Stations were not affected.
- **Upgrade price shown with an old discount** (5 December, found in the live check): a Shop Discount that started after the login (an auction win, a login reward) or ended while the game was open never reached the client. The Assembly's Upgrade tab kept the login's discount (104,595 U. with 5%) while the server charged the real one (77,070 U. with 30%). The server now sends the new discount at once.
- **Old speed after the login** (6 December, found in the live check of the speed generators): the ship's speed is stored when the equipment changes, and the login sent the stored one. A speed generator, ship or speed multiplier changed in the panel showed only after the next change in the hangar (1,436 at the login with G3N-7900 set to +25, 2,462 after it). The login now takes the speed from the world's values (`game.py` `refresh_speed`).
- **Own ship visible to yourself** although cloaked.
- **World Editor:**
  - Editing an event gate shrank its waves.
  - A gate event's end crashed after the Bountiful CPU lost its event.
  - The Reactors section failed to load.
  - Spaceball prize vouchers were refused.
- **Reactors:**
  - A smaller generator slot count left extra generators in place; they are now returned to stock.
  - A same-company bot's reactor could not be fired at.
  - Bots got reactors before reaching the level a reactor needs.
  - Reactors from a map's stored state stayed on the client after you came back to the map or logged in again: the server had already shown them, then replaced them without telling the client, so they could be neither selected nor hit (28 November).
- **Event Center:** a spin table with no chance left could be spun.
- **Shop products copied from another row** (Pulse Core, the resonator materials, the ship energies and others) took that row's purchase limit. They showed "Limit 1000/1000" of Luminaflux Alloy with its countdown, and the client cut every purchase to it.
- **Shop, Extra Gold Pass and Monthly Deluxe:** they showed a blank title and description, and the pass a white square. The 1.1.119 client has no name, text or picture for them.
- **Contacts:** fake ids could overflow 32 bits.
- **Panel channel:** spin times were not parsed safely.
- **Server lag with thousands of bots,** see [Bots](#bots).

#### Panel
- **World Editor, Shop** (5 December, user request): a product added in the world could not take another added product as its template (UGS-HP01 drawn like SG3N-B03); the editor dropped it and the game took the closest row. Any other product of the tab is accepted now, chosen in the product window's new **Template** field (Automatic: the closest row). Euro jackpot prices show as €, and the euro jackpot can be chosen next to credits and uridium.
- **World Editor, Boxes and Loot:** after you switched to another box and back, rewards just added to a bonus box or a keyed box vanished from view, and the next change saved the old list over them. The editor now keeps its view in step with what it saved.
- **World Editor, Spaceball:** the goal boxes no longer carry "Dark Dominion" in their title and text.
- **Standard world:** quests with their own texts (the Dark Dominion quests) are no longer blank in the game.
- **Client version of a fresh copy** (6 December, found while preparing a pull request): `client.py` still named 1.1.117 as the supported client. This build's protocol is 1.1.119, and the file that says so (`server/data/protocols/version.txt`) is outside the repository (`.gitignore`), so a fresh copy from GitHub treated 1.1.119 as unsupported and its Client page would have downloaded 1.1.117.
- **Turkish:** 12 texts of the World Editor's "New map" dialog had no Turkish translation.
- **Updates card:** showed the raw state "exists". A key there still had its old Turkish name.
- **Panel script:** a stray `)` in `panel.js` stopped the whole panel.
- **New panel script with an old panel process:** the pages no longer break. New fields are optional until the panel restarts.

#### Fixes taken from the author's updates
- From the author's commit `4723cf6` ("Full audit"), only the fixes of bugs that also exist in this build were taken, across 102 files. Content, balance, data, performance and refactoring changes were left out.
- Commit `01a1a8f` (the author's own 1.1.119 work) was skipped. This build keeps its own Xeno Resonator, and its Erebus value of ×3.5 against Black Light aliens, which matches the client text.
- The audit's dead code and unused imports were then removed from 55 files.

---

### Removed

- **Panel:**
  - The automatic update check, the automatic install and the "Automatic updates" switch.
  - The donation ("Buy me a coffee") card, from 13 November to 6 December. It is back in this copy, with COFFEE FOR CRYSIS♥️ next to it (`server/panel/build.json`).
- **Client:** the GATE (teleport) tab of the Dispatch window.
- **The old client 1.1.117** (`DarkOrbit_Version1.1.117`, 5.3 GB; 6 December, user request): moved to the Recycle Bin. The game runs on 1.1.119; the server's 1.1.117 protocol stays for a rollback.
- **Code:** dead code and unused imports, see above.
- **Dropped at the user's request:**
  - A first try at thumbnails, reverted.
  - Hiding stations and portals on the custom maps, reverted.

---

### Notes for maintainers

- **Backups:**
  - Every round of changes made a backup before editing, in `server/save/update/backup_<name>_<time>/`.
  - Each backup has `files.txt` (changed files) and `new_files.txt` (added files).
  - Copy the files back to roll a round back. The backups stayed in the working copy; this copy has none.
- **Do not use the panel's "Install update" on this build.** In ZIP mode it overwrites every file that differs from the author's version, which removes this build's work. The old files would only be left in a backup.
- **Plugin build:** `cd server/panel/plugin; dotnet build -c Release`. The panel copies the DLL into the client on PLAY; the client must be closed.
- **Custom map backgrounds:** `dotnet run -c Release --project tools/map_backgrounds` writes `server/data/backgrounds/<map>.jpg` and `hex_<map>.png` from the painted backgrounds `high_background_<n>.png` of Dark Dominion's HTML5 client (`DarkDominionOffline/html5_mirror/html5/assets/map_backgrounds/high` on the Desktop's `offline games`, or `--art=<folder>`). The table in `Program.cs` names each map's picture and colour grade, and for the Boss A maps the company homebase drawn in (`assets/base/factionId<n>_homebase.png` next to the art, or `--bases=<folder>`); give file names or map ids to make only those.
- **Copy name, default world and support cards:** `server/panel/build.json` (see [Panel](#panel)); the panel reads it at start.
- **Translations:** the panel's texts in `server/panel/ui/<code>.json`, the plugin's in `server/panel/plugin/plugin_texts.json` (English key, a text per language), the server's in `server/texts.py` and the tables of the modules that use them, the Russian quest lines' patterns in `server/panel/quest_i18n.py`.
- **Panel restarts:**
  - Changes to panel Python code need a panel restart.
  - Closing the window while the game runs keeps the old panel process alive, so close the game first.
  - Game data and server code take effect on the next PLAY.
- **Client version:**
  - Client 1.1.119 goes into `DarkOrbit_Version1.1.119` (this copy comes without it: the panel downloads it).
  - To go back to 1.1.117, stop the servers and run `python -I -X utf8 tools/il2cpp/protocol_update.py --activate=1.1.117`. That needs a `DarkOrbit_Version1.1.117` folder: the one here was deleted on 6 December (user request).
  - With no client chosen on the panel, the panel, `server/launcher.py` and `tools/il2cpp/symbols.py` take the newest `DarkOrbit_Version<x.y.z>` folder (launcher.py and symbols.py named 1.1.117 until 6 December).
- **Game ports:**
  - 8090, 80, 8081, 7771 and 8098.
  - If PLAY says another process holds them, a server from an earlier run is still alive. Stop `game.py` with its stop file (`server/logs/.stop_game`) so the profile is saved, then stop `web.py`.
- **Testing:** most changes were tested in-process on copies of the save. Panel pages were checked on a test panel (port 8078) over a copy of the save. Live checks in the client were done where noted in the history.

---

### Timeline

| Date (2026) | Main work |
|---|---|
| 9 Nov | **Maps:** 15 custom maps (backgrounds, names, minimap, galaxy map), moved into the Dark Age world. **World Editor:** Weapons, Ships and Slots, all shop items, gate lucky rewards. |
| 10 Nov | **World Editor:** booty opening time and always/event switch, Cooldowns, log disks, refinery bonuses, formations, shield and protocol stats, alien icons and ores, P.E.T. gear range and damage. **Other:** booty boxes in Auto Mode; bots help clanmates and chat in Russian; CBO-100 hull leech; no refinery cap. |
| 11 Nov | Maps 7-1 to 7-3; aliens copied to 1-x and 3-x; quests fixed and 18 new ones. |
| 12 Nov | **Bots:** buy everything, visible P.E.T.s, collect cargo. **World Editor:** special slots and particle cannon limit. **Settings:** view and weapon range in units. **In game:** zoom, box vacuum (Z / X, 30 per pass). |
| 13 Nov | Autolock (Q) and target HP; panel renamed; World Editor scrollbar; zoom fixes; aggressive auction bots; pilot ID. |
| 14 Nov | **In game:** hangar slots for ships, drones and P.E.T. shown; GM window restored. **Server:** premium fixes and timer; full progress reset; Season Pass fix; euro jackpot and Uridium Bank in euro; names and tooltips with world values. **Auction:** outbid burns 50%. **Panel:** in-game pages without the client; Skylab auto-build; hangar selling; Leonov bonus on boss maps; copy names from chat. |
| 15 Nov | Key pictures; Auto Mode routes to boss maps; vacuum takes resource and cargo boxes; booty chests open in 0.5 s; Auto Mode gate options; no hull regen in gates; crash fix (galaxy-map memory). |
| 16 Nov | Live premium status; bots join Spaceball, H.I.T.A.C. and other events. |
| 19 Nov | Attitude control for clan bots; bots online 14–16 h and 24/7 with Auto Mode; top-gear goals and Plus ships; item copies in the save editor; cloak fix. |
| 22 Nov | Ghost Attack; Assembly editor; Designs editor; Galaxy Gate auto-complete tokens; euro as a box reward; particle cannon texts. |
| 23 Nov | **Clans:** new in-game clan window and clan treasury rules; clan logo. **Gates:** gate window tokens; GG exploit fix, gate pictures, event gate editing. **Client 1.1.119:** downloaded and adapted; Xeno Resonator; GM window and 1.1.119 items. **Ports:** reactors from Dark Dominion; author's bug fixes; DD events. **Clean-up:** dead code removed. **Fixes:** 3,000-bot lag; alien HP limits; Dispatch tab removed; refinery 999,999 cap; Apotheosis fix; full GG rewards; bot respect. |
| 24 Nov | Menu icon backgrounds; bug check of the day's work; reactor window text; more Spaceball boxes; summoning CPUs; World Editor Reactors and Spaceball; vacuum takes event drops but never keyed boxes; Season Pass 7 days and editable pass days; Voyagers' / Trinity pass days; no automatic update check. |
| 25 Nov | World Editor: Assembly amounts up to the client's limit; rewards added to boxes no longer vanish after switching boxes. In game: the Assembly window keeps the chosen amount; the shop sells without the 200 / 30 caps per purchase (equipment up to 1,000). |
| 27 Nov | **Shop:** a quantity box on every repeatable product; name, description and picture for the Extra Gold Pass, name and description for Monthly Deluxe; no booster subscription; € in the total of euro products. **From Dark Dominion:** Hermes Gate, 86 quests from level 20, item upgrades to level 30 (World Editor Upgrades section). **Combat:** friendly fire back, except on X-1 and X-2; summoning CPUs on every map except X-1 and X-2; reactors can be fired at; bots' reactors only at their level. **In game:** red stripes gone, Russian letters in every font, Omega window no longer opens by itself, background covers the screen, Command Freighter clickable, battle station bars and Ctrl. **Other:** P.E.T. to level 50; Emperors always on the minimap. **Live check** of all client fixes on a copy of the save; found and fixed there: the Omega window guard, the battle station bars, the Hermes Gate map background. |
| 28 Nov | **In game:** Hermes Gate as the 12th button of the Galaxy Gates window; have / need numbers grouped with dots and shrunk to fit; nicknames with ᵀᴹ and similar letters readable; Assembly and upgrade times as the server waits them (1 s at 0); upgrade steps above 2,147,483,647 shown and charged in full (World Editor up to 10<sup>15</sup>); the background covers the screen near every map's edges and corners. **Live check** on a copy of the save: all of it, the background on all 56 maps at two corners and the farthest zoom; found and fixed there: the background cover near map corners (rewritten), the cost cell total above 2.1 billion, white part copies over the Hermes door. **Table:** upgrade prices and times to level 30 for all 17 classes, published as a page. **Later the same day:** ship, drone and P.E.T. descriptions with the world's slots in the game (shop panel of every ship, a slots line, drone texts) and in the panel's tooltips; clan window numbers with dots; refinery parts past 2,147,483,647 (server and display) and its numbers with dots; no 2.14 billion cap on amounts anywhere the client allows (World Editor and save editor up to 10<sup>15</sup>, Assembly amounts with the real need shown, loot lines split). Checked live on a copy of the save. **Then the rest of the 2.14 billion limits:** shields of the ship, aliens, battle station modules and reactors, module HP and the Skylab storage without a cap (the client gets them scaled, the ship window, P.E.T. window, hangar and Skylab show the real numbers), service and ore prices uncapped on the server, the refinery's amount list up to all of the ore per action, a big credits / uridium gain as one log line. Checked live on a copy of the save: a 5,000,000,000 shield in the ship window and the hangar, an alien's 10,000,000,000 shield bar, 5,000,000,000 of 8,170,170,000 in the Skylab, "Получено 3000261048 кред.", a 2,000,000,000 refinery choice; fixed there: the Skylab's ore rows inside its view message, a number wrapping in the ship window. **Then ten player requests:** EP / honor boosters and modules on quests and gate completions; gate aliens without regeneration; Energy Leech with A-BL and every damage ammo; item copies with every record, up to 1,000; clan size up to 300 and group size up to 32 (panel); bots buy and use the P.E.T.; revenge for a friendly kill with friends and clan mates; buff timers in the game; a P.E.T. kamikaze key; old (2D) or new (3D) EMP / Smart Bomb / Insta-Shield look. Checked live on a copy of the save: the buff panel, both looks of the three effects, the kamikaze key launching the P.E.T. with G-KK1, a 12-member group window, "Members 50 / 300", a whole revenge (threat, friends called, they came to the map and shot the pilot down, the killer's whisper); fixed there: helpers that could never hunt, the hunt losing to map events, the pilot's name in lower case in the chat, the buff list resent too often, the buff panel over open windows, "/ 50" in the clan window. **Then:** Energy Leech with every laser ammo but SAB-50; the kamikaze key on F by default (F then leaves the game's FPS monitor alone); the event score box (INFILTRATION) folds on a click on its title; a second guard for the Omega window, which a fresh save copy showed on screen about a minute after the login past the client's window system. Checked live on a fresh copy: no Omega or Expedition window after the login, the box folded and opened, F kept from the FPS monitor (on without it), the kamikaze request with F chosen, the Omega window caught and then opened and closed by its icon. **Then:** the FPS monitor on G while F is the kamikaze key; the group window in two columns (panel: one / two / three); reactors fire as far as the pilot's lasers reach (×laser range) and show their HP / shield bars above the picture; stray reactors left on the client after a relogin removed for real. Checked live on a fresh copy: the client's binding "PERFORMANCE_MONITORING -> G", 11 members in two columns (window 489 wide), a reactor selected with its bars (HP 70%, shield 42%) above it and a range of 1,600, no stray reactor after a relogin; fixed there: the window width (taken before the first pair of rows), the bars moved in the wrong camera's units. **Then:** bot names readable in every window (a look-alike font made of the client's own letters for superscripts, small capitals and a few decorations; long group names on one line); the old (2D) Smart Bomb with the old game's blast wave; the Expedition window's warning after it was closed. Checked live on a fresh copy: 11 decorated bot names in the group window with every letter drawn ("ᴄʜɪᴄᴄᴏ", "TĦΞCЯØW", "ヅᴿᵃᵀᶜᴴᵉᴸヅ"), the blast wave in 2D and none in 3D, the Expedition window opened, closed and opened again by its icon without its GATE tab or a warning; fixed there: superscripts tiny and a line too high with the font's own superscript values, the wave edge-on to the 2D view's camera, a wrong letter count in the check (TMP caches fallback letters in each font). **Then a full check with real input** on a fresh copy (the day's server tests all passed first: requests, 27 November round, upgrades / Hermes, big numbers): G turned the FPS monitor on (the client steps it through four views and off on each press), F launched the P.E.T. in Kamikaze gear without touching the monitor, a click on INFILTRATION's title folded the box and a second opened it, the buff panel dragged 120 px and put back; the hero's own Smart Bomb through the server (mines paid, cooldown) and a bot's drew the blast wave from each ship; a group of 32 in two columns (489 x 969, every decorated name drawn), the Expedition window destroyed by the window system let go quietly and opened again without its GATE tab, the clan window "50 / 300", Omega by its icon, all six effect looks, a reactor's bars and its range of 1,600, the panel's settings page with the new options; no plugin warning in the client log. |
| 4 Dec | **Player reports:** Singularity (Venom / Cyborg) on Clan Battle Station modules; ACM-01 / DDM-01 / IM-01 / Curcubitor mines take the nano hull first; Energy Leech and every other HP / shield gain on your own ship as a green / blue "+amount". **Found in the game's log:** rocket launcher salvos at aliens did no damage (`NameError`), fixed. **Tests** on a copy of the save: a new test (Singularity on a module for Venom and Cyborg with the refusals, the four mines with and without nano hull, the numbers of every leech, Assimilate, Stim Barrier, none for the shield's refill, a launcher salvo) and the earlier ones all passed (`cpu_test` still expects the summoning CPUs' old maps from before 27 November). **Live check** on a fresh copy: Singularity II on a bot clan's station centre on 4-3 ("«Паралич II» включен", damage numbers 1,500 / 1,700 / 1,900 rising by 200 a second, hull −43,500 in 15 s, shield untouched); Energy Leech shots with green numbers (+11,036 … +13,813) and SAB-50 with blue ones (+23,874 … +68,964) above the ship, none once the shield was full; DDM-01 with 300,000 nano hull: −74,200 nano, HP still 621,980 in the ship window; a launcher salvo at an alien landed without an error. The client draws Singularity's swirl only on ships, and shows a building's damage numbers more slowly than they come (lasers too). |
| 5 Dec | **UGS-HP01 shield generator** (user request): a picture made from the item's original artwork (100×100, 30×30 and the shop's large sizes) in the panel and the game; its name and full description with the world's values in the panel's language (7 languages); each fitted one adds 10% of the ship's base maximum HP (World Editor > Weapons); upgradable to level 30 in class 2 with the best shield generators. **Tests** on a copy of the save: the class and its 29 steps, an upgrade of the save's own UGS-HP01 charged class 2's price, +10% / +30% HP with one / three fitted (ship or drone) and back when taken off, the World Editor's sections and checks, the PLAY files, the tooltip and the translations. **Live check** on a fresh copy: the client's recipe lists it (18 targets, 29 steps), the item picture loader gives the new picture, the Assembly's Upgrade tab shows UGS-HP01 with it (level 1, +1.0%, 5,250 U. with the save's discounts), the name and Russian description as the client reads them; in the test panel the World Editor row, its tooltip and the class 2 card. **Then:** UGS-HP01 in the shop's Generators tab for 5,000 € of the euro jackpot per generator (user request). **Tests** on a copy of the save: listed as 5,000 €, refused at the save's 3.38 € with nothing taken, with 6,000 € one bought and 1,000 € left (the User window's euro row updated). **Live check** on a fresh copy: the tile and card (UGS-HP01, "ГЕНЕРАТОР ЩИТА", the description, 5,000 €, 10,000 € for two), the client's confirmation "…«UGS-HP01» (2 шт.) за 10,000 €?", and after OK 2 generators more and 12,345 € → 2,345 € in the Pilot window; fixed there: the empty tile title and name label (the client reads them from an item code it has none of for UGS-HP01) and the line under the name. **Then (user request):** UGS-HP01 upgraded like LF-5 (step 1 110,100 U.), +1.0% shield and +0.1% HP per level with a second line in the Upgrade tab; the World Editor accepts a product the world added as a shop template (UGS-HP01 drawn like SG3N-B03, set in the Dark Age world), with a Template field and the euro currency in the product window. **Tests** on a copy of the save: class 6 and its prices, a class 2 request refused, +10% / +10.5% / +12.9% HP at levels 1 / 6 / 30 on the ship, +10.7% at level 8 on a drone, the template in either order and in a loop, the editor's checks, the PLAY files and texts in three languages; the earlier shop tests passed. **Live check** on a fresh copy: the template chosen in the World Editor's new field and saved, the HP per level field, the LF-5 card listing UGS-HP01; in the game the Upgrade tab with "0% \| +1.0%" and the hit points icon's "0% \| +0.1%", a real upgrade to level 2 (77,070 U. taken), the shop card with B03's emblem; found and fixed there: the Upgrade tab's price ignored a Shop Discount won at the auction after the login (5% shown, 30% charged), then both 30 → 5% and 5 → 30% reached the tab while the game was open. |
| 6 Dec | **Custom map backgrounds** (user request): the 18 noise pictures replaced with DarkOrbit's own painted map art, each in its map's colour (crystal citadels for Frost World, crystal fields for Dark Frost, planets for 7-x, Proxima and the Boss B maps, galaxies, lightning and black holes), with new galaxy map hexagons; `tools/map_backgrounds` rewritten for it. The user spotted Proxima's first picture as the "???" map; all pictures were then checked against the client's 96 minimaps and five more borrowed or repeated looks replaced (2-BL, 1-BL, Devolarium's star, the 5-x look, 7-1's picture). **Live check** on a copy of the save: the plugin put every new picture on its map (all 18 flown to, windows hidden, zoomed out; the jump banner names each map); the Omega window seen on the first round of pictures was the check's own doing (its "close the other windows" step clicked the menu icons), the client's 27 openings at the login were stopped by the guard. **Panel:** `server/panel/build.json` for the copy's name and support cards; the author's Buy me a coffee card can come back, with a COFFEE FOR CRYSIS♥️ card next to it (link or USDT TRC-20 address). **OpenOrbit copy:** the build copied to `Desktop\OpenOrbit` under the name OpenOrbit with both cards and without the game client (the panel downloads 1.1.119 on the first start). **Then (user requests):** Dark Age as the default world (`build.json` `default_world`, every save on the standard world moved once); every company's maps in its colour, the Boss A maps as one asteroid ring with the company's homebase inside the nebula and the Boss B maps as one picture (a giant rock under a sun), both in the three colours and picked by the user; Frost World VRU darker. **Languages:** 637 panel texts translated into German, Spanish, French, Polish and Portuguese (every panel text now in all eight languages); the plugin's windows, this build's server messages and the quests written in Russian in all eight languages. **Tests** on a copy of the save: the server texts, the quest translations and the PLAY quest file (104 translated quests) and the default world all passed; every panel language reports no missing text. **Live check** on a fresh copy: the panel in German (World Editor sections scanned for English: none), the quest texts in German from the plugin, the Event Center and the Reactors window in German (the session switched to German on the server); the Boss A / Boss B maps and Frost World VRU in the game (its brightness in the game 120 → 81, Frost World EIC 88); found and fixed there: raw item ids in the Event Center's lists. **Clean-up (user request):** the old client 1.1.117 deleted (to the Recycle Bin); `server/launcher.py` and `tools/il2cpp/symbols.py` now take the newest client folder like the panel (they named 1.1.117); checked: the panel finds only 1.1.119, valid and compatible. **Then (user request):** World Editor > Weapons edits the speed generators (G3N-1010 … G3N-7900, 0 to 1,000 each, percentage buttons, standard next to each). **Tests** on a copy of the save: the six generators with their standards, a change saved, rounded and capped (0 … 1,000), another field or an unknown generator refused, the item texts' 10 → 25 and nothing after a reset. **Live check** on a fresh copy: in the test panel the card in Russian, G3N-7900 set to +25 like a player (saved, "Стандарт: +10"); in the game the server's speed 2,462 instead of 1,436 (30 × G3N-7900), the ship window's 2,462 and "Увеличивает скорость на 25." in the item's text (G3N-6900 still 7); found and fixed there: the login sent the stored old speed, and the rows' names cut off the model. **GitHub:** a branch with this build prepared for a pull request to the author's repository; found there: a fresh copy treated client 1.1.119 as unsupported (`client.py`). |

## Community

Join the **[OpenOrbit Discord](https://discord.com/invite/openorbit)** for announcements, help, bug reports and
suggestions, with English and Turkish channels, a screenshots channel and a place to find people to play with. You can also
join from the panel's **Panel** page.

**Translating the panel:** the texts live in `server/panel/ui/<code>.json` (the key is the English text). Add the
language to `LANGUAGES` in `server/panel/lang.py`; `python server/panel/lang.py <code>` lists the texts still missing, with their
English. Missing texts fall back to English, so a partial translation already works.

## Legal

OpenOrbit is a fan project for personal, offline use. It is not affiliated with or endorsed by Bigpoint GmbH. DarkOrbit, the
client, graphics, sounds and texts belong to Bigpoint GmbH; part of the game data is compiled from darkorbitwiki.com. Don't
use it to connect to or harm the official servers.

The repository contains neither the game client nor the game's images: you download the client from Bigpoint's official
download server (or the panel does it for you), and the game's images are fetched from the official CDN or prepared from
your own client, and stay on your computer. The software is provided as is, without any warranty.

The project's own code is released under the [MIT License](LICENSE). It doesn't cover Bigpoint's client, graphics, sounds,
texts or game data.
