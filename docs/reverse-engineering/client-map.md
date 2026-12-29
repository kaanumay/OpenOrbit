# Map of the client

How the client is built and where to look for what. Checked against client **1.1.121**, in its machine code (evidence
level **code**, see `README.md`), where a line does not say otherwise. Names are in the namespace `DarkOrbit` and in `Assembly-CSharp.dll`; the messages
are in `darkorbit-protocol.dll`. `Q` stands for `python tools/il2cpp/query.py` (`static-analysis.md`).

## How the code is organised

The game's code follows the pattern of the ET framework: objects that only hold data, and static classes with the logic.

| Name | What it is |
|---|---|
| `XxxComponent`, `UIXxx` | **State.** An `Entity` attached to a scene or a unit. `entity.GetComponent<XxxComponent>()` finds it |
| `XxxComponentSystem`, `UIXxxSystem` | **Logic** (882 classes): static methods whose first parameter `self` is the state. Patch these |
| `UIXxxViewComponent` | The buttons, texts and lists of a window; `self.View` in the system |
| `UIXxxEventHandler` | Life of a window: `OnInitWindowCoreData`, `OnInitComponent`, `OnRegisterUIEvent`, `OnShowWindow`, `OnHideWindow`, `BeforeUnload` |
| `FooCommandHandler` | `Handle(message)`: what the client does with a server message (`messages.md`) |
| Subclasses of `EventModel` | Listeners on internal events, code in `Run`. Created in `GameEventModel.InitEvent` |
| `...EventType` enums | Names of the internal events (`EventType`, `WindowEventType`, `PetEventType`, `QuestEventType`, ...). `Init.EventSystem.Publish(name, data)` raises one |
| `<Name>d__N.MoveNext` | The code of the async method or iterator `Name` |
| `<>c__DisplayClassN_M.<Name>b__K` | A lambda of the method `Name`: click handlers are often here |

`Game.Scene` is the root and lives as long as the process. The scene from `ZoneSceneManagerComponentSystem.ZoneScene(entity)` holds the
session, the player's data and the windows. The scene of the current map is made again at every jump.

Who listens to an internal event is not visible in `callers`. `outline` names the event (`enum EnumWindowEventType.RefreshShopInfo`) before `Publish`
or `AddListener`; `Q uses EnumWindowEventType` lists the methods to look at. For windows, `windows.md` has the result.

## From the start to the map

| Step | Where |
|---|---|
| Command line: `-steam`, `-acp=`, `-mode=dev\|prod`, `-instance=` (default 175), `darkorbit://...` | `Init.Start` |
| Settings files, services, internal events | `Init.LoadConfig`, `InitEngine`, `StartGame` |
| Login page in a web view | `GameLoadingManager.EnterGame` → `OpenWebLogin` |
| The page's answer (JSON with `userID`, `sessionID`, ...) | `GameLoadingManager.UpdateMessage` → `UpdateWebData` → `StartGame` |
| Map list and command centre files | `GameLoadingManager.InitDynamicXml` |
| Socket, then `VersionRequest` | `NetConnectionHelper.Connect` |
| Versions equal → `LoginRequest`; otherwise "not using the same Netty Protocol Version" | `NetConnectionHelper.HandleVersionResponse` |
| Own ship and map, also after every jump | `ShipInitializationCommandHandler.Handle` → `UnitFactory.InitMyUnit` → `SceneChangeHelper.SceneChangeTo` |

Per frame, `Init.Update` runs `GameEventModel.Update` → `Game.Update` (work posted to the main thread) →
`InboundVisualStateCoalescer.Flush` → `EventSystem.Update` (every `...UpdateSystem`).

Things worth knowing here:

- **On crowded maps the client drops moves**: of several `MoveCommand`s for one unit within a frame only the last is played
  (`MoveCommandHandler.Handle` → `InboundVisualStateCoalescer`). The own ship and a move with time 0 are applied at once. The maps are fixed in
  `CrowdedCombatPreset`: 13, 14, 15, 16, 29 and 482 to 492. A movement bug seen only there may come from this.
- **The client does not send everything it is asked to** (`NetConnectionHelper.SendMessage`). While `LoginMode` is on, requests other than
  version, login, repair and channel close wait in `CommandQueue`. While `Hero.IsKilled` is set, all but
  `KillScreenRepairRequest`, `KeepAlive` and `ChannelCloseRequest` are **dropped without a log line**. "The button does nothing" after a
  death can be this flag.
- **The item catalog is built in**: `ItemDataProvider.Initialize` fills it from the classes `Ammunition`, `Booster`, `Equipment`, `Module`,
  `Recipe`, `Resource` and so on, partly in its own thread. The server cannot change it with a normal message; `Recipes.cs` and
  `UpgradeLevels.cs` do it from the plugin.

## Windows

`WindowId` has 154 values: `Q type DarkOrbit.WindowId`. The class of window `WindowIDShop` is normally `UIShop` + `UIShopSystem`, but some
names differ, so check with `Q find`.

Opening: `UIComponentSystem.ShowWindow` or `ShowWindowAsync` → `ReadyToShowBaseWindow` / `ShowBaseWindowAsync` (loads the prefab, sets
canvas order) → `RealShowWindow` → `OnShowWindow` of the window's event handler. Closing: `HideWindow` keeps the window in
memory, `UnLoadWindow` removes it, `CloseWindow` does both. A hidden window that is shown again runs `OnShowWindow`, not `OnInitComponent`.

`WindowIDAdminTools` (82, `UIAdminToolsSystem`) and `WindowIDEffectsPanel` (108) are complete developer windows in the released client.
`UIComponentSystem.IsAdminToolsDisabled` blocks the first; the check is inlined everywhere (`GmConsole.cs`).

## Where is ...?

"Server" names the file whose comments say more about the client's behaviour.

| Topic | Client classes | Server |
|---|---|---|
| Login, server choice | `GameLoadingManager`, `NetConnectionHelper`, `LoginResponseHandler` | `web.py`, `game.py` |
| Sending, connection, old text protocol | `NetConnectionHelper`, `SessionSystem`, `LegacyModuleHandler` | `game.py`, `legacy_protocol.py` |
| Units: create, find, select | `UnitFactory`, `UnitHelper`, `UnitComponentSystem`, `UnitDataComponentSystem` (name, icons) | `world.py` |
| Movement | `MoveComponentSystem.MoveToAsync` (takes 1.05 × the time that the server names), `MoveHelper` (own ship) | `world.py` |
| Ship on screen, engine sound (`PlayEngine`), tilt, drones | `ShipComponentSystem`, `DroneComponentSystem`, `Engine2DComponentSystem` | `particle.py` |
| Damage numbers, hits | `AttackHitCommandHandler` → `FightHelper.Damage` | `player_combat.py` |
| Laser shots | `AttackLaserRunCommandHandler` → `LaserEffect3D.Fire` / `LaserEffect2D.Fire`, `LaserSalvo3DNew` / `LaserSalvo2DNew` | `lasers.py` |
| Rockets | `RocketComponentSystem`, `RocketLauncherAssemblyHelper` | `player_combat.py` |
| Effects on units | `ParticleEffectComponentSystem`, `VisualModifierAssemblyHelper`, `AbilityEffectActivationAssemblyHelper` | `status_effects.py`, `ship_ability.py` |
| Death and repair | `KillScreenComponentSystem`, `ShipDestroyedCommandHandler` | `world.py` |
| Map, zones, music, minimap | `MapInfoComponentSystem`, `MapViewComponentSystem`, `PoiZoneManager` (barriers), `UIMiniMapNewSystem` | `map_layout.py` |
| Portals and jumps | `PortalCreateHelper`, `SceneChangeHelper`, `NetConnectionHelper.PortalJump` | `map_links.py` |
| Hangar, equipment, tooltips | `UINewHangarSystem`, `TooltipPreparerFactory` | `shop.py`, `ship_module.py` |
| Item data | `ItemDataProvider`, `ItemDataProviderHelper`, `ItemComponentSystem` | `inventory.py` |
| Shop, prices, discounts | `UIShopSystem`, `DiscountComponentSystem` | `shop.py`, `upgrades.py` |
| Assembly, upgrade, reroll, scrap, hyperforge | `AssemblyViewSystem`, `UpgradeViewSystem`, `ReRollViewSystem`, `DisassemblyViewSystem`, `HyperforgeViewSystem` | `assembly.py`, `upgrades.py` |
| Auction, mail, vouchers | `UIAuctionSystem`, `UIMailSystem`, `UIVouchersSystem` | `auction.py`, `mail.py` |
| Quick slots, item bar | `UIBagSystem`, `UIBagHelper`, `UIItemSystem` | `settings.py` |
| Main menu, which icons are shown | `UIMainCenterNewSystem.ShowMenuList` / `InitWindows`, `FeatureMenuHelper` | `player_profile.py` |
| Settings | `UISettingsSystem`, `SettingComponentSystem` | `settings.py` |
| P.E.T. | `UIPetSystem`, `PetAssemblyHelper` | `pet.py` |
| Auto mode of the client | `UIAssistantSystem`, `HangUpAI` | `autopilot.py` |
| Quests | `QuestComponentSystem`, `UIMissionSystem`, `UIQuestSystem`, `QuestLocale` (texts) | `quest.py` |
| Galaxy gates | `GalaxyGateComponentSystem`, `UIGalaxyGatesSystem` | `galaxy_gates.py` |
| Skylab, dispatch, synthesis, nova | `UISkylabSystem`, `UIDispatchSystem`, `UISynthesisSystem`, `UINovaSystem` | same names |
| Pilot sheet, ranks, hall of fame | `UIPilotSheetSystem`, `SkillTreeData`, `UIHallOfFameSystem`, `UIRankingsSystem` | `skill_tree.py`, `ranks.py`, `rankings.py` |
| Chat, clan, group, contacts | `UIChatSystem`, `ChatComponentSystem`, `ClanComponentSystem`, `GroupComponentSystem`, `ContactsComponentSystem` | `chat.py`, `clan.py`, `group.py`, `contacts.py` |
| Battle stations | `BattleStationComponentSystem`, `UIBattleStationSystem` | `cbs.py` |
| Names, icons and types of ships and aliens | `GameDefineSystem` | `names.py`, `alien.py` |
| Texts and languages | `LocalizationManager`, `TextHelper` | `names.py` |
| Web pages, payment | `JavascriptHelper` | `payment.py` |
| Server time | `GameLoadingManager.InitServerTime`, `TimeInfo` | `web.py` |

**2D and 3D are separate code.** Many effects exist twice (`LaserEffect2D` / `LaserEffect3D`, methods ending in `_In2D`, `Drone...2D`).
A bug that a player reports in one mode is not automatically in the other, and a patch on one class does nothing for the other.

## Targets of our plugin

All direct targets were checked in 1.1.121: none shares its address with another method. Check again after a client update with
`Q callers <Class.Method>`, which also prints `merged: N`.

| Target | Note |
|---|---|
| `UIComponentSystem.IsAdminToolsDisabled` | **No direct call left**, inlined into its callers: the patch on it does nothing. The console opens because `GmConsole.cs` calls `ReadyToShowBaseWindow` and `RealShowWindow` itself |
| `WindowItemCommandHandler.Handle`, `PetPetIsDestroyed.Run`, `BattleStationBattleView.ItemRenderInventory`, `ItemItemChangeUpdate.Run`, `UpgradeViewSystem.ShowBuild`, `UIMissionSystem.OnGetItemByIndex`, `QuestLocale.GetDescriptionEx` | No direct caller. The first six are handlers, which are called through a delegate or a table; the last was not followed further |
| `ResourcesComponentSystem.LoadTexture`, `LoadSprite`, `LoadAudioClip` | Every load by address: 3D model textures (`Texture/<model>_<map>_<128\|256\|512>.png`, the number is the quality setting), rockets, lasers, minimaps, sounds. Not the textures inside prefabs and scenes, nor the atlases (`ModAssets.cs`) |
| Closures (`__c__DisplayClass...`) | Their numbers change with the client version: check these first when a patch stops loading |

## Add to this map

One row for a class that others will look for, with the server file or plugin file that explains it. No descriptions of whole methods:
`Q outline` prints those faster than they can be read here, and never out of date.
