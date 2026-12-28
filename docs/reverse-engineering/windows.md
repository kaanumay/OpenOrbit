# Windows and their messages

Which server messages change a window, and which requests it sends. Checked against client **1.1.121**, evidence level **code**. Search for one
window (`grep '`UIShop`'`) instead of reading the table.

With a client, `python tools/il2cpp/windows.py UIShop` also shows the way: handler → internal event → method of the window.

## "The window stays empty"

1. **Is the message sent?** Find it in the table and in `server/logs/gs.log`. If the server sends another one, see "Sending these has no
   effect" in `messages.md`.
2. **Is it sent at the right time?** Many handlers look the window up (`GetWindowLogic<UIShop>`) and draw only if it is already loaded. Others
   keep the data in a component, which the window reads when it opens (hangar, clan, quests, gates).
3. **Is the data complete?** An exception in the handler ends it in the middle: look for it in the client's log.
4. **Is the request answered at all?** All requests in the table are handled by our server, except those under "Not served".

## What the main menu asks for

`UIMainCenterNewSystem.ToOpenMenuUI` sends one request with the opening of these windows. All others ask in their own `ShowWindow`, or show what they
already have.

| Window | Request | Window | Request |
|---|---|---|---|
| Shop | `UIButtonTriggerRequest` `shop` | Assembly, Synthesis | `SynthesisInventoryRequest` |
| Ship warp | `UIButtonTriggerRequest` `ship_warp` | Armory | `ArmoryUnlockInfoRequest` |
| Refinement | `UIButtonTriggerRequest` `refinement`, `LabUpdateRequest` | Assistant | `AutopilotInfoRequest` |
| Auction | `AuctionListRequest` | World boss 2025 | `PublicWorldBossRequest` |
| Skylab | `SkylabActionRequest` | Strike and Exit | `StrikeAndExitInfoRequest` |
| N.O.V.A. | `CaptainActionRequest` `getRosterList` | Birthday gate | `Birthday2025PointRewardRequest` |
| Mail | `UserMessageGetTargetRequest`, `UserMessageInitRequest` | Trinity Trials | `TrinityTrialsUIRequest` |
| Expedition | `ExpeditionInfoRequest` | Voyager's Ascent, Dark Matter War | `VoyagersUIRequest`, `ApotheosisProgressRequest` |

## Notes on single windows

- **Auction** (`UIAuction`): the tick "mail me" is only a `GameObject` that is switched on and off. `SendUpdateFIagRequest` sends the opposite of what
  is on the screen. Only `UpdateNamFIagCommand` with `success` moves the tick; `GetNamFlagCommand` is ignored, and nothing in the client raises the event
  that its listener waits for. So a setting that was saved earlier is not shown in a new session.
- **Clan** (`UIClan`): one class per tab (`ClanSubViewInfo`, `ClanSubViewMembers`, `ClanSubViewMail`, ..., `ClanSubVIewJoin` with a capital I). The data
  come with `LoginInitClanCommand` and stay in `ClanComponent`; each answer changes one part and redraws one tab. The `...List...` messages are
  ignored. `ClanTagChangedCommand` decides which tabs are visible (`RefreshTabShow`).
- **Hangar** (`UINewHangar`): `HangarShipsCommand` fills `HangarInventoryInfoComponent`, then redraws. The window sends `HangarListRequest` when it opens, and
  once more after `ShipWarpCompletedCommand` if it is open.
- **Shop** (`UIShop`): `ShopItemListCommand` draws only if the window is loaded. The list is not kept for later by the window.
- **Galaxy gates** (`UIGalaxyGates`): sends `GalaxyGateBuilderInfoRequest` at every opening.
- **Missions** (`UIMission`): the quests are in `QuestComponent`; the window asks per tab through `QuestComponentSystem.HandleUpdateTabRequest`.
- **P.E.T.** (`UIPet`): the list of gears is rebuilt with every `PetGearAddCommand` and `PetGearRemoveCommand`.
- **Money and cargo in windows**: shop, auction and the ship and user windows redraw them on the event `RefreshHeroInfo`, which many combat messages
  raise too. That is why `AttackHitCommand` stands next to `UIShop`: it does not mean that a hit changes the shop.

## Not served

In the client, but our server neither sends the messages nor answers the requests:

- Expedition: `UIExpeditionMain`, `UIExpeditionNewTips`, `UIExpeditionShipHangar`, `UIExpeditionShipWarp`.
- `UIWorldBoss` (the old one; `UIWorldBoss2025` is served) and `UICurcubitor2019`.

## Table

`Command` and `Request` at the end of the names are left out. The names are found by following calls and events a few steps, not by playing: a
message can be missing when a window reads the data later, and a message can be listed that changes little. The main menu bar and the minimap
are not listed; nearly everything reaches them.

<!-- table: tools/il2cpp/windows.py --write -->
| Window | Messages that reach it | Requests it sends |
|---|---|---|
| `UI19thBirthdayGate` | Birthday2025PointReward | Birthday2025Claim |
| `UI19thGateTips` | Birthday2025GateWindow | Birthday2025GateEnter |
| `UIANewHope` | BattlePassKeyExchangeUpdate, EventANewHopeAction, EventReturnOfHeroAction, QuestCompleted, QuestConditionUpdate | EventANewHopeAction, EventReturnOfHeroAction |
| `UIActivityWindow` | QuestCompleted, QuestConditionUpdate, SpaceSearchMissionList, SpaceSearchSectorRewards | SpaceSearch |
| `UIAdminTools` | CCInit | CCommand, EggTrigger |
| `UIAdminToolsTest` | - | CCommand |
| `UIAgatus` | AgatusEventBossInfo, AgatusEventInfo | - |
| `UIArmoryUnlock` | ArmoryUnlockInfo | ArmoryUnlockClaim, ArmoryUnlockDraw, ArmoryUnlockSelectGroup |
| `UIAssembly` | AssemblyRecipeContentModule, CannonUnstableModuleModule, HangarShipEquipment, HangarShips, InventoryItemPack, InventoryItemRemoved, InventoryItemUpdated, LockAttributeItemList, LockAttributeItemModule, QuantumFluidCoreDataList, SynthesisInventory, UnstableModuleModule, UnstableModuleRecycleResult, UnstableModulesList, UserInventoryModule | AssemblyBuild, AssemblyCollect, AssemblyCollectAll, AssemblySetFilter, AssemblySkip, Disassembly, QuantumFluidCore, RerollWindowSettings, UnstableModuleRecycle, UnstableModuleReroll |
| `UIAssetsPanel` | - | EggTrigger |
| `UIAssistant` | AutopilotInfo, HangarShipActivateShip | AutopilotInfoSave |
| `UIAuction` | AttackHit, AttackHitAsset, AttackHitNoLock, AttributeOreCountUpdate, AttributeShieldUpdate, AttributeShipSpeedUpdate, AuctionList, HitpointInfo, ShipInitialization, UpdateCargoSpace, UpdateNamFIag | AuctionBid, AuctionList, AuctionQuickBuy, GetNamFIag, UpdateNamFIag |
| `UIBag` | MenuInitialization, MenuItemCooldownGroupTimer, MenuItemStatus, MenuItemTimer, RefreshSelectedUICategory, UIItemAddHighlight | ProActionBarOpenStateChange |
| `UIBattlePass` | BattlePassKeyExchangeUpdate, BattlePassUpdateStatus, BattlePassWindowSettingsModule, QuestCompleted, QuestConditionUpdate | BattlePassCollect, BattlePassKeyExchange, BattlePassSetFilter |
| `UIBattleStation` | AsteroidProgress, AvailableModules, BattleStationBuildingState, BattleStationBuildingUiInitialization, BattleStationManagementUiInitialization, BattleStationStatus, StationModuleModule | BuildStation, CompanyHierarchy, DeflectorShieldStatusChange, EmergencyRepair, EquipModule, ExpeditionShipList, InstantRepair, Jump, MapAssetActivation, QuestGiverApproached, QuestInfo, QuestList, SectorControlMatchExit, SectorControlMatchOverview, TeamDeathMatchOverviewInit, Trade, UnequipModule |
| `UIBoosters` | AttributeBoosterUpdate | - |
| `UICaptureBeacon` | CTBBeaconPosition | - |
| `UIChat` | ChangeClanFirma, ClanTagChanged | Contact, InvitationCreation |
| `UIChatWhisper` | ContactListRemoveContacts | - |
| `UIChrominRush` | ChrominUpdate | - |
| `UIClan` | ApplyAccept, ApplyClan, ApplyDecline, BattleStationHistoryList, ChangeClanDescription, ChangeClanFirma, ChangeClanLeader, ChangeClanTax, ClanAddNews, ClanBattleStationInfo, ClanDeleteAllMessage, ClanDeleteDiplo, ClanDeleteMessage, ClanDeleteOpenDiplo, ClanDeleteRank, ClanEditDiploOffer, ClanFilterSearchInfo, ClanList, ClanNewDiplomacy, ClanNewRank, ClanSearchNameTag, ClanSendAllMessage, ClanSendMessage, ClanTagChanged, DeleteClan, DeleteClanMember, DeleteMyRank, EditClanInfo, EditClanMember, EditClanRanks, LoginInitClan, LoginInitMyApply, PayoutClan, ShowClanInfo | ApplyAccept, ApplyClan, ApplyDecline, BattleStationHistoryList, ChangeClanDescription, ChangeClanFirma, ChangeClanLeader, ChangeClanTax, ClanAddNews, ClanBattleStationInfo, ClanDeleteAllMessage, ClanDeleteDiplo, ClanDeleteMessage, ClanDeleteOpenDiplo, ClanDeleteRank, ClanEditDiploOffer, ClanFilterSearch, ClanList, ClanNewDiplomacy, ClanNewRank, ClanSearchNameTag, ClanSendAllMessage, ClanSendMessage, DeleteClan, DeleteClanMember, DeleteMyRank, EditClanInfo, EditClanMember, EditClanRanks, FoundClan, LeaveClan, LoginInitClan, PayoutClan, ShowClanInfo |
| `UICommandCenter` | CommandCenterDontShowInfo, CommandCenterInfo | CommandCenterGetDontShow, CommandCenterNewsClicked, CommandCenterNewsInfo, CommandCenterUpdateDontShow |
| `UICompanyHierarchyWindow` | CompanyHierarchyInitialization | - |
| `UIContacts` | ContactListBlockInvitationsModule, ContactListEntryAttribute, ContactListEntryType, ContactListInitialization, ContactListRemoveContacts, ContactListUpdateContacts, ContactUiUnblock, Message, MessageGameEvent, ShipSelection, VisualModifier | Contact, GroupInvitation |
| `UICurcubitor2019` | Curcubitor2019, Curcubitor2019TimeUpdate | - |
| `UIDarkMatterWar` | ApotheosisProgress | - |
| `UIDiminishingQuest` | DiminishingQuestAcceptQuestResponse, DiminishingQuestInitialization, DiminishingQuestRemoveQuest, QuestConditionUpdate | DiminishingQuestAcceptQuest |
| `UIDispatch` | DispatchActiveEvent, DispatchGetGateList, DispatchGetRetrieverList, DispatchLootMessage, DispatchMessage, DispatchSlotInfo | DispatchBuySlot, DispatchCollectGateReward, DispatchCollectRetriever, DispatchGetGateList, DispatchGetRetrieverList, DispatchGetRewardPackage, DispatchInstantComplete, DispatchSendGate, DispatchSendRetriever |
| `UIDispatchChance` | DispatchGetRewardPackage | - |
| `UIDrawResults` | ArmoryUnlockDraw | - |
| `UIEditProfile` | - | InternalPilotBioUpdate, InternalPilotBioUpdateUserName |
| `UIEffectsPanel` | - | EggTrigger |
| `UIEternalBlackLight` | EternalBlacklightBoosterInfo, EternalBlacklightCpuInfo, EternalBlacklightInfo, EternalBlacklightRankInfo, EternalBlacklightRankingEventInfo, EternalBlacklightSkillPointInfo, EternalBlacklightWaveInfo, RankReward | EternalBlacklightChooseOption |
| `UIExpeditionMain` | ExpeditionInfo, ExpeditionStartInstance | - |
| `UIExpeditionNewTips` | - | ExpeditionBack, ExpeditionBuyTicket, ExpeditionReset |
| `UIExpeditionShipHangar` | ExpeditionSelectedShipList | ExpeditionActivateShip |
| `UIExpeditionShipWarp` | - | ExpeditionSelectShip |
| `UIFrozenLabyrinth` | FrozenLabyrinthInfo, FrozenLabyrinthKeyInfo, FrozenLabyrinthRankInfo, FrozenLabyrinthSynkInfo, FrozenLabyrinthTimeInfo, FrozenLabyrinthTopRankerInfo | - |
| `UIGalaxyGates` | GalaxyGateBuilderBuyLife, GalaxyGateBuilderGateComplete, GalaxyGateBuilderGateLifeLost, GalaxyGateBuilderGateWaveUpdate, GalaxyGateBuilderGetGateParts, GalaxyGateBuilderInfo, GalaxyGateBuilderMultiEnergy, GalaxyGateBuilderSetupGate | GalaxyGateBuilderBuyLife, GalaxyGateBuilderInfo, GalaxyGateBuilderMultiEnergy, GalaxyGateBuilderSaveSpinAmount, GalaxyGateBuilderSetupGate |
| `UIGroup` | GroupClose, GroupInitialization, GroupMemberInitialization, GroupMemberUpdate, InvitationError, InvitationInitialization, InvitationModeModule, InvitationRemoval, LeaderChange, MemberLeave, PlayerUpdate, ShipSelection, VisualModifier | ChangeLeader, Follow, GroupInvitationBlockToggle, InvitationAccept, InvitationCancel, InvitationCreation, InvitationMode, InvitationReject, KickMember, LeaveGroup, PingMember |
| `UIHallOfFame` | HallOfFameDataList, HallOfFamePages, HallOfFameTopDataList, TitleFrenzyRankingInfo, WorldBossRankingInfo | HallOfFameDataList, HallOfFamePages, HallOfFameTop, RankingsEventsInfo |
| `UIHelp` | DestructionTypeModule, KillScreenOptionModule, KillScreenPost, KillScreenUpdate | KillScreenRepair |
| `UIHintWindow` | - | HintWindowClosed |
| `UIInfiltration` | InfiltrationStatus | - |
| `UIInvasion` | InvasionEventInit | - |
| `UILog` | InvitationError | - |
| `UILogBook` | LogbookDataList | LogbookDataList |
| `UILogout` | - | DisplaySettings |
| `UIMail` | BlackListAdd, BlackListDelete, BlackListGet, ContactList, ContactListBlockInvitationsModule, ContactListEntryModule, ContactListEntryType, ContactListInitialization, ContactListRemoveContacts, UserMessageDelete, UserMessageInboxList, UserMessageInit, UserMessageNoteAdd, UserMessageNoteDelete, UserMessageNoteList, UserMessageNoteUpdate, UserMessageOutboxList, UserMessageSend, UserMessageUpdateStatus | BlackListGet, Contact, ContactList, UserMessageDelete, UserMessageInboxList, UserMessageLoot, UserMessageNoteAdd, UserMessageNoteDelete, UserMessageNoteList, UserMessageNoteUpdate, UserMessageOutboxList, UserMessageSend, UserMessageUpdateStatus |
| `UIMileageMarket` | MileageMarketInfo, MileageMarketPackageUpdate | MileageMarketEventBuy, MileageMarketExchange, MileageMarketPackageBuy |
| `UIMimesisMutiny` | PayloadEscortInfo, PayloadEscortKeyInfo, PayloadEscortScore, PayloadEscortTimeInfo | RankReward |
| `UIMiniClientReward` | MiniClientRewardDayInfo, MiniClientRewardInfo | MiniClientRewardClaim |
| `UIMission` | QuestInfo, QuestInitialization, QuestList, QuestSettingsModule | QuestAccept, QuestInfo, QuestSettings |
| `UIMonthlyDeluxe` | MonthlyDeluxeDayInfo, MonthlyDeluxeInfo | MonthlyDeluxeClaim |
| `UINPCWindow` | NpcEventBossInfo, NpcEventInfo, NpcEventTimeInfo | - |
| `UINewHangar` | Beacon, HangarShipActivateShip, HangarShipAutoBuyCpuAmmo, HangarShipChangeShipModel, HangarShipClearConfig, HangarShipDetail, HangarShipEquipment, HangarShipFavourite, HangarShipImportConfig, HangarShipLoadConfig, HangarShipMoveItems, HangarShipRenamePet, HangarShipRepairDrone, HangarShipRepairModule, HangarShipSaveConfig, HangarShipSellDrone, HangarShipSellItem, HangarShipUnlockSlot, HangarShips, InventoryItemPack, InventoryItemRemoved, ShipWarpCompleted, SynthesisInventory, XenoResonatorConfigResult | HangarList, HangarShipActivateShip, HangarShipAutoBuyCpuAmmo, HangarShipChangeShipModel, HangarShipClearConfig, HangarShipDetail, HangarShipEquipment, HangarShipFavourite, HangarShipImportConfig, HangarShipLoadConfig, HangarShipMoveItems, HangarShipRenamePet, HangarShipRepairDrone, HangarShipRepairModule, HangarShipSaveConfig, HangarShipSellDrone, HangarShipSellItem, HangarShipUnlockSlot, XenoResonatorConfig |
| `UINewInstance` | EventUnityClientRewardQuest, QuestCompleted, QuestConditionUpdate | ClaimUnityClientReward |
| `UINote` | - | ExpeditionJumpTargetLevel, LabRefinement, LabUpdate, LabUpdateItem |
| `UINova` | CaptainDismissBack, CaptainGetResourcesBack, CaptainRosterList, CaptainUpdateActiveBack, CaptainUpgradPerkBack | CaptainAction |
| `UIPet` | PetActivation, PetBlockUI, PetBuff, PetDeactivation, PetExperiencePointsUpdate, PetFuelUpdate, PetGearActivationChange, PetGearAdd, PetGearRemove, PetGearReset, PetGearSelect, PetHeatUpdate, PetHitpointsUpdate, PetInitialization, PetIsDestroyed, PetLevelUpdate, PetRepairComplete, PetShieldUpdate, PetStatus, PetUIRepairButton, ShipInitialization, VisualModifier | Pet, PetGearActivation |
| `UIPilotSheet` | AchievementList, ConvertResearchPoints, InternalPilotBioUpdateResults, InternalPilotBioUserProfile, InventoryItemUpdated, ResetSkillTree, SkillTreeList, UpLevelSkillTree | AchievementList, ConvertResearchPoints, InternalPilotBio, InternalPilotBioUpdateStatus, ResetSkillTree, SkillTreeList, SkylabAction, UpLevelSkillTree |
| `UIPreBlackFridaySales` | PreBlackFridaySalesInfo | - |
| `UIPvpSummer` | PVPSummerEventFeverInfo, PVPSummerEventInfo, PVPSummerEventSelfReputationUpdate, PVPSummerEventShuffleInfo, RankReward, RewardContent | RankReward, RewardContent |
| `UIQuest` | - | QuestCancel, QuestPrivilege |
| `UIRankings` | - | HallOfFameDataList, RankingsEventsInfo |
| `UIRecallBattlePass` | RecallBattlePassActionResult, RecallBattlePassLevelPurchase, RecallBattlePassMissionInfo, RecallBattlePassMissionRefreshResult, RecallBattlePassPointsInfo, RecallBattlePassRewardClaimAllResult, RecallBattlePassRewardClaimResult, RecallBattlePassView | RecallBattlePassAction, RecallBattlePassLevelPurchase, RecallBattlePassMission, RecallBattlePassMissionRefresh, RecallBattlePassRewardClaim, RecallBattlePassRewardClaimAll |
| `UIRefinement` | AttributeOreCountUpdate, LabUpdateItem, OreTradeInfo | - |
| `UIRefractions` | - | RzoneCancel, RzoneCancelSignUp, RzoneConfirm, RzoneLeaveMap, RzoneSignUp |
| `UIRerollResult` | - | UnstableModuleRestabilise |
| `UIReturneeLogin` | - | ReturneeLoginBundleBuy, ReturneeLoginHideUIItem, ReturneeLoginRewardClaim |
| `UIRogueLite` | RogueLiteCashOut, RogueLiteInfo, RogueLiteInventory, RogueLiteRankEventInfo, RogueLiteRankInfo, RogueLiteScoreInfo, RogueLiteSelectReward | RogueLiteChangeEquipment, RogueLiteSelectReward |
| `UIRogueLiteRewards` | EventRewardConfirmation | - |
| `UIRogueLiteSelectShip` | - | RogueLiteSelectShip |
| `UIScore` | UpdateEventSummaryScore | - |
| `UISeasonPass` | QuestCompleted, QuestConditionUpdate, SeasonPassCaptainLimit, SeasonPassLevelPurchase, SeasonPassMissionInfo, SeasonPassRewardClaim, SeasonPassRewardInfo, SeasonPassRewardUnclaimedInfo, SeasonPassStatus, SeasonPointsInfo | SeasonPassLevelPurchase, SeasonPassRefresh, SeasonPassRewardClaim, SeasonPassRewardClaimAll |
| `UISectorControl` | SectorControlMatchDetail, SectorControlMatchOverview | SectorControlMatchDetail, SectorControlMatchJoin, SectorControlMatchLeaveQueue |
| `UISectorControlGame` | SectorControlMatchStateInfo, ShipInitialization | - |
| `UISettings` | UserSettings | AudioSettings, DisplaySettings, GameplaySettings, QualitySettings, ResetSettings |
| `UIShip` | AttackHit, AttackHitAsset, AttackHitNoLock, AttributeOreCountUpdate, AttributeShieldUpdate, AttributeShipSpeedUpdate, HitpointInfo, ShipInitialization, UpdateCargoSpace | - |
| `UIShipBoost` | ShipBoostEventInfo | - |
| `UIShipWarp` | ShipWarpNotAllowed, ShipWarpWindow | HangarShipActivateShip, ShipWarp |
| `UIShop` | AttackHit, AttackHitAsset, AttackHitNoLock, AttributeOreCountUpdate, AttributeShieldUpdate, AttributeShipSpeedUpdate, ExpeditionBuyTicket, HitpointInfo, ShipInitialization, ShopItemBuy, ShopItemList, UpdateCargoSpace | HangarShipEquipment, HangarShipMoveItems, ShopItemBuy, ShopItemList |
| `UISignIn` | DailyLoginClaimToday, DailyLoginRewardDay | DailyLoginClaimToday |
| `UISingularityDrive` | CannonUnstableModuleModule, HangarShipEquipment, HangarShips, InventoryItemPack, InventoryItemRemoved, InventoryItemUpdated, LockAttributeItemList, LockAttributeItemModule, SynthesisInventory, UnstableModuleModule, UnstableModuleRecycleResult, UnstableModulesList, UserInventoryModule | AssemblyBuild, AssemblyCollect, AssemblyCollectAll, AssemblySkip, LockAttributeItemReroll |
| `UISkylab` | SkylabMainView, SkylabModuleProductivity, SkylabUnifiedReceipt, SkylabViewModuleBack | SkylabAction, SkylabPurchaseRobot, SkylabViewModule |
| `UISpaceBall` | SpaceBallInitializeScore, SpaceBallUpdateScore, SpaceBallUpdateSpeed | - |
| `UISpaceMap` | CPUInitialization | - |
| `UISpaceSearch` | SpaceSearchEvents, SpaceSearchInfo, SpaceSearchSectorRewards, UpdateSpaceSearchKey | SpaceSearch |
| `UISpecialConversionOffers` | - | ExpeditionInfo |
| `UIStellarPathfinder` | LevelUp | - |
| `UIStrikeAndExit` | ExchangeShop, StrikeAndExitInfo | ExchangeShop |
| `UIStrikeAndExitInfo` | StrikeAndExitMapInfo, StrikeAndExitRemoveScore | - |
| `UISwitchShip` | - | EggTrigger |
| `UISynthesis` | LoginResponse, SynthesisInventory, SynthesisList, XenoResonatorConfigResult, XenoResonatorInventoryResult, XenoResonatorUpgradeResult | SynthesisItem, XenoResonatorConfig, XenoResonatorInventory, XenoResonatorUpgrade |
| `UITeamDeathMatch` | TeamDeathMatchDetail, TeamDeathMatchOverview, TeamDeathMatchOverviewInit | TeamDeathMatchDetail, TeamDeathMatchJoin, TeamDeathMatchLeaveQueue |
| `UITeamDeathMatchErrorPopUp` | TeamDeathMatchError | - |
| `UITeamDeathMatchLogOut` | - | TeamDeathMatchExit |
| `UITeamDeathMatchParticipationPopup` | - | TeamDeathMatchDraftConfirmation |
| `UITeamDeathMatchResults` | TeamDeathMatchResultScreen | - |
| `UITeamDeathMatchStatus` | TeamDeathMatchStatusUpdate | - |
| `UITitleFrenzy` | RankReward, TitleFrenzyInfo, TitleFrenzyOwnerUpdate, TitleFrenzyScheduleUpdate | - |
| `UITrade` | AttributeOreCountUpdate, LabUpdateItem, OreTradeInfo | TradeSellOre |
| `UITrinityTrials` | TrinityTrialsDropLevel, TrinityTrialsPass, TrinityTrialsRewardDescription | TrinityTrialsClaimPassReward, TrinityTrialsDropLevelOptional, TrinityTrialsUI |
| `UITrinityTrialsGateTips` | TrinityTrialsGateWindow | TrinityTrialsGateEnter |
| `UIUridiumBank` | UridiumBankInfo | UridiumBankClaim |
| `UIUser` | AttackHit, AttackHitAsset, AttackHitNoLock, AttributeOreCountUpdate, AttributeShieldUpdate, AttributeShipSpeedUpdate, HitpointInfo, ShipInitialization, UpdateCargoSpace | - |
| `UIVipMerchantExchange` | VIPMerchantExchangeInfo, VIPMerchantExchangePackageUpdate | VIPMerchantExchange, VIPMerchantExchangeBuy |
| `UIVouchers` | BalanceInfoList, EvoucherHistoryList, LotteryRequest | BalanceInfoList, EvoucherHistoryList, Lottery |
| `UIVoyagersAscent` | VoyagersPass | VoyagersClaimPassReward, VoyagersUI |
| `UIVoyagersGateTips` | VoyagersGateWindow | VoyagersGateEnter |
| `UIWordPuzzle` | WordPuzzleLetterAchieved, WordPuzzleWindowInit | - |
| `UIWorldBoss` | RankReward, WorldBossInfo, WorldBossInfoUpdate, WorldBossRankingRewardsInfo, WorldBossRewardsInfo, WorldBossRewardsTierUpdate | - |
| `UIWorldBoss2025` | PublicWorldBossInfo, PublicWorldBossRaid, PublicWorldBossRank | - |
| `UIXenoResonator` | HangarShipEquipment, HangarShips, InventoryItemPack, InventoryItemRemoved, InventoryItemUpdated, LoginResponse, SynthesisInventory, UserInventoryModule, XenoResonatorConfigResult, XenoResonatorEffectResult, XenoResonatorInventoryResult | Disassembly, HangarList, XenoResonatorConfig, XenoResonatorEffect, XenoResonatorInventory |
<!-- end of table -->
