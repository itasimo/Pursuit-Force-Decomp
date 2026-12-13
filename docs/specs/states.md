# Game states

The methods of the game states S2 to S11 (see the state table in
[game-loop.md](game-loop.md#the-12-states)) and the code that sits next to
them: drawing the game world, the surface table, the frontend's loading
screen, the unlock lists built when the frontend starts, the results
panel's summary page, and a few PSP SDK library routines that happen to
live in the same address range. One entry per original function.

Most state methods are short call sequences into other subsystems. Those
calls are listed in order and **the order is exact** throughout this page
(every subsystem keeps its own state, so swapping two calls can change the
result). Functions that have no entry yet carry a provisional name ending in
`?`; the names follow the subsystem each one visibly belongs to (the files
and strings its neighbours use) and the role it plays here. Several of them
are known to do nothing in the shipped game; they are marked "(empty)" where
they are called, and still have to be called in their place once they get
their own entries.

## Proposed state names

| # | Name used here | Why |
|---|----------------|-----|
| S1 | LevelLoad | prepares a level, then goes to S5 (game-loop page) |
| S2 | InGame | updates every gameplay subsystem and draws the world; pausing goes to S3 |
| S3 | Paused | runs the in-game menu over a paused game; returns to the previous state |
| S4 | LevelUnload | frees every level subsystem, then goes to S9 |
| S5 | LevelStart | black screen while the level's music and subsystems start; waits for the landscape to finish streaming, then goes to S2 |
| S6 | SaveDialog? | pauses audio, keeps the frame running and draws nothing of its own: on the PSP the system's save-data dialog draws itself. Entered from the results screen, it leads to S8 |
| S7 | MissionMessage? | shows the mission handler's message over the frozen game world (drawn with S2's draw code); entered when the mission handler has a message, or from the pause menu |
| S8 | MissionResult | plays `Music\Win.at3` or `Music\Lose.at3` and runs the results menu |
| S9 | FrontendStart | (game-loop page) loads the frontend |
| S10 | Frontend | runs the frontend menus |
| S11 | FrontendEnd | frees the frontend, then goes to S1 |

The entries below use these names (`InGame_Update` is S2's Update, and so
on).

## Data

### State object

The 16-byte state object is described on the game-loop page. One more field
is used on this page:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u8 | busy | 1 while the main pass of the frame methods runs, 0 otherwise (game-loop page). `InGame_Update` and `World_Draw` test it. |
| 0x0C | u8 | resumeBlock | used only by S3 (Paused): cleared on entry, loaded from `pauseHold` when the player presses the pause button |

### State machine globals used here

`current`, `pending`, `previous` and `returnState` are the game-loop page's
globals. States switch with `StateMachine_SetPending`. "Switch back" below
always means `StateMachine_SetPending(previous)`, with `previous` read at
that moment.

### Frame timing and screen globals

| Name | Type | Meaning |
|------|------|---------|
| frameTime | f32 | the time step of this frame |
| baseFrameTime | f32 | the nominal time step |
| scaledFrameTime | f32 | the time step the gameplay uses; several entries reset it to `baseFrameTime` |
| effectTimer, effectLength | f32, f32 | a pair of timers: `Frame_BeginUpdate?` counts `effectTimer` down while `effectLength` is above 0. `InGame_Enter` sets both to 0.0, `MissionResult_Enter` to 0.3 |
| frameFlagA | u8 | set to 0 by `InGame_Enter`, to 1 by `MissionResult_Enter` |
| resultShown | u8 | set to 0 by `InGame_Enter`, to 1 by `MissionResult_Enter`; while it is non-zero the pause menu cannot be closed (see `Paused_LateUpdate`) |
| mainView | pointer | the main view (camera and screen) object. Offset 0xE0: clear colour (u32, set by `View_SetClearColour?`). Offset 0xD4: screen width (u32). Offset 0xF0: pointer to an object whose bytes 0x80–0x8F are a 4-float position used while a cutscene plays |
| presentFlag | u8 | a byte read by `Gfx_Present?`; `LevelUnload_Update` sets it to 0 |

### Game globals used here

| Name | Type | Meaning |
|------|------|---------|
| settings | pointer | the global settings and progress record (also used by S1_Enter on the game-loop page). Fields used here: 0x08 (data passed to the hot-lap save), 0x11 (u8, the player's rank), 0x14 (s32, the current mission number), 0x18 + 12 × (6 × case + mission) (per-mission records, see `Progress_GetMission?`), 0x2F4 (unlock set, "unlocked"), 0x310 (unlock set, "ever granted"), 0x334 (u32), 0x340 (music volume), 0x344 (effects volume), 0x348 (speech volume) |
| gameMode | s32 | 0, 1 or 2; 2 is the time-trial (hot-lap) mode |
| missionWon | u8 | non-zero when the mission just played was won |
| levelEnded | u8 | non-zero when the level was entered to show its result (S5 then plays the win/lose music instead of the level music) |
| levelEndKind | s32 | 1 when that result should play music |
| musicArchive | pointer | the archive the music streams are read from |
| player | pointer | the player object. Offset 0xF4: the player's character index (written by `LevelStart_Enter`) |
| controls | record | offset 0x12: a byte; bit 0 is the pause button "pressed this frame" bit (signed byte, only bit 0 tested) |
| cutsceneSkip | u8 | set to 1 to ask the playing cutscene to stop |
| cutsceneBlock | u8 | while non-zero (or a cutscene plays) `InGame_LateUpdate` skips the late updates of four subsystems |
| pauseMenu, resultsMenu | pointers | the in-game pause menu and the results menu objects |
| currentMenu, nextMenu | pointers | the menu the game-menu system runs now and the one it should open |
| missionMessage | s32 | index of the mission handler's active message, −1 when none |
| missionMessageObject | pointer | the mission handler's message object; offset 0x19 is a byte "still showing" |
| pauseHold | u8 | copied into the Paused state's `resumeBlock` when the player presses pause (0 in the shipped data: never written outside its initial value, to verify) |
| showMessageOnResume | u8 | when non-zero, leaving the pause menu goes to S7 instead of back |
| hotlapPending | u8 | 1 while a hot-lap save is waiting for the player's answer |
| hotlapAsked | u8 | 1 once the hot-lap save question has been handled for this level |
| dialogState, dialogChoice | s32, s32 | state of the save dialog (7: saving a hot lap, 9: error shown, 0: none) and its selected option |
| dialogTimer | f32 | the save dialog's timer |
| landscapeStream | record | the landscape record; offsets 0x9BC and 0x9C0 are two s32 streaming states (1 and 2 mean "busy") |
| frontendEntry | u8 | how the frontend was entered; 15 means "after a mission" |
| currentCase, currentCaseMission | s32, s32 | the case (gang, 0–4) and the mission within it |
| movieSkippable | u8 | selects the second argument of `Movie_Play?` (60 when non-zero, −1 otherwise) |
| pendingResultScreen | s32 | −1 when no case-result screen is pending |
| quickFrontendLoad | u8 | when non-zero, the next frontend load uses load kind 2 (no loading screen drawn); cleared by `FrontendStart_Enter` |
| loadKind | s32 | which loader `Loading_Run?` runs: 0 the level loader, 1 or 2 the frontend loader (`Frontend_Load`). Only kind 1 draws the frontend loading screen |
| sharedRecord? | record | a global record used by many gameplay subsystems (passed around by address); its meaning belongs to their pages. `LevelStart_Enter` zeroes its first word |
| frontendLight | 0x18-byte object | a light constructed before the program starts (`States_ConstructLight`); nothing else in the game refers to it |

### Text lookup

Several entries "look up text string N". This means: if N is less than the
number of strings in the loaded text table ([../formats/text.md](../formats/text.md),
string numbers as defined there; the comparison is unsigned 32-bit), the
string N; otherwise the empty string. The count is read again at every
lookup. `fontMain` is the loaded font used with it.

`Font_DrawText?(font, 0, position, colour, a, b, 8, text, scale, −1.0)`
draws one text; its two flag arguments `a` and `b` and the value 8 are passed
exactly as listed in each entry (their meaning belongs to the font page).
Colours are 32-bit values written as `0xAABBGGRR` numbers exactly as the
original passes them. Positions are two f32 (x, y) in screen pixels
(480 × 272).

### Unlock set (0x1C bytes)

Seven u32 words of bit flags, one bit per item:

| Offset | Bits | Meaning |
|--------|------|---------|
| 0x00 | 64 (two words, bit n of the pair is bit n mod 32 of word n / 32) | vehicles, by vehicle ID |
| 0x08 | 32 | routes (missions), by mission number |
| 0x0C | 32 | routes, second set (races; set together with 0x08) |
| 0x10 | 32 | cheats, by cheat number − 1 |
| 0x14 | 32 | gallery images, by image number − 1 |
| 0x18 | 32 | gallery movies, by movie index |

`UnlockSet_Or?`, `UnlockSet_Xor?` and `UnlockSet_And?` combine two sets word
by word into a third.

| Name | Type | Meaning |
|------|------|---------|
| newUnlocks | unlock set | items granted since the frontend last showed them |
| rankUnlocks | 6 unlock sets (0xA8 bytes) | what each rank grants (rank 0 to 5), loaded from `Data\RankUnlocks.inp` |
| gallerySource | 42 entries of 8 bytes | where each gallery item is unlocked from: entries 0–29 images, 30–41 movies. Entry: u8 kind (0xFF: unknown, 0: mission, 1: race, 2: rank) at 0x00, s32 value (the mission, race or rank number) at 0x04 |
| unlockAnnounce | u8 | when non-zero, the next unlock list starts with a rank announcement |

### Unlock list node (12 bytes)

A singly linked list of the things the frontend announces as newly
unlocked.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | pointer | next | next node, or none |
| 0x04 | s32 | kind | 0 rank, 1 vehicle, 2 cheat, 3 route, 4 race, 5 image |
| 0x08 | s32 | index | the item's number in its kind |

| Name | Type | Meaning |
|------|------|---------|
| unlockHead | pointer | the first node, or none |
| unlockCursor | pointer | while the list is built: the last node; afterwards: the node being read |

### Movie names

The 32-entry table `movieNames` used by `Movies_IndexFromName`: 0
`SceneSetter`, 1 `Warlords_Intro`, 2 `Warlords_Win`, 3 `Capelli_Intro`,
4 `Capelli_Win`, 5 `Convicts_Intro`, 6 `Convicts_Win`, 7 `Vixen_Intro`,
8 `Vixen_Win`, 9 `Killer66_Intro`, 10 `Killer66_Win`, 11 `Credits`, and
entries 12 to 31 are empty strings.

### Rank names

`RANK_TROOPER`, `RANK_SERGEANT`, `RANK_LIEUTENANT`, `RANK_CAPTAIN`,
`RANK_MAJOR`, `RANK_COMMANDER` (ranks 0 to 5).

### Surface tables (10 surfaces each)

| Name | Type | Filled by |
|------|------|-----------|
| sideFriction | f32[10] | `SidewaysFriction` |
| sideFrictionAlt | f32[10] | copied from `sideFriction` by `Surfaces_Load` |
| forwardFriction | f32[10] | `ForwardFrictionMult` |
| speedReduction | f32[10] | `SpeedReduction` |
| wetFactor | f32[10] | `WetFactor` |
| surfaceFlag | u8[10] | constants, see `Surfaces_Load` |
| surfaceSoundA, surfaceSoundB, surfaceSoundC, surfaceSoundD, surfaceSoundE | s32[10] each | constants, see `Surfaces_Load` |

### Platform heap (PSP SDK)

| Name | Type | Meaning |
|------|------|---------|
| heapBlock | s32 | the system memory block holding the C library heap, 0 when none |
| heapBase, heapTop, heapEnd | u32 | start, current end of used space, and end of that block |
| heapSizeKiB | u32 | the program's requested heap size in KiB: 21994 |

## Functions

### InGame_Enter (state)

Original: func_088F5F60

- **Description:** S2's Enter: gameplay starts or resumes.
- **Inputs:** `state`, the S2 state object (not used).
- **Reads / changes:** `frameFlagA`, `effectTimer`, `effectLength`,
  `resultShown`.
- **Behaviour:** **[exact]** order:
  1. Set `frameFlagA` to 0, `effectLength` to 0.0, `effectTimer` to 0.0 and
     `resultShown` to 0.
  2. `View_SetClearColour?(mainView, 0xFF000000)`.
  3. `Heap_DebugHook(0, 0)` (does nothing).
  4. `Audio_ResumeAll?()`.

### InGame_Update (state)

Original: func_088F5C38

- **Description:** S2's Update: one gameplay tick of every subsystem.
- **Inputs:** `state`, the S2 state object.
- **Reads / changes:** `frameTime`, `scaledFrameTime`, `baseFrameTime`,
  `gameMode`; everything the called subsystems change.
- **Behaviour:** **[exact]** the calls in this order:
  1. If the state's `busy` byte is non-zero, call `Frame_BeginUpdate?()`.
     **[quirk Q-400]**
  2. `Clock_Advance?(frameTime)`, `FrameFlag_Clear?()`,
     `Vehicles_PreUpdate?()`, `Weapons_PreUpdate?()`,
     `Environment_Tick?()` (empty), `Players_Update?()`,
     `AttackPatterns_Update?()`.
  3. If `Cutscene_IsPlaying?()` is false, call `AttackPatterns_Tick?()`.
  4. `Cutscene_Update?()`.
  5. Ask `Cutscene_IsPlaying?()` again: if false, call `Timers_Update?()`;
     if true, set `scaledFrameTime` to `baseFrameTime`.
  6. `GameMode_Update?()`, `MissionHandler_Update?()` (empty),
     `Environment_Update?()`, `Vehicles_Update?()`, `Characters_Update?()`,
     `Objects_Update?()`, `Weapons_Update?()`, `Hud_UpdateA?()` (empty).
  7. Ask `Cutscene_IsPlaying?()` a third time to get the listener position
     (4 floats): if true, copy the 4 floats at bytes 0x80–0x8F of the object
     `mainView` points to at offset 0xF0; if false, call
     `Players_GetPosition?(0, position)`.
  8. `Sound3D_SetListener?(position)`, `Sound3D_Update?(frameTime)`
     (`frameTime` read again), `Hud_UpdateB?()`, `Vehicles_UpdateB?()`,
     `Characters_UpdateLate?()`, `Objects_UpdateB?()`,
     `GameMode_UpdateB?()`, `Weapons_UpdateB?()`, `Hud_Update?()`.
  9. If `gameMode` is 2, call `Ghost_Update?()`.
  10. `Misc_Update?()`, `Player_Update?()`, `GameMode_UpdateC?()`,
      `Vehicles_UpdateC?()`, `Objects_UpdateC?()`, `Effects_Update?()`,
      `Scene_Update?()`, `Weapons_UpdateC?()`,
      `Landscape_UpdateTrafficLights?()`, `AI_Update?()`,
      `Sound3D_LateUpdate?()`.

### InGame_Draw (state)

Original: func_088F5E54

- **Behaviour:** call `World_Draw(state, 0)`.

### InGame_LateUpdate (state)

Original: func_088F5E70

- **Description:** S2's LateUpdate: late subsystem work, and the pause
  button.
- **Inputs:** `state` (not used).
- **Reads / changes:** `cutsceneBlock`, `controls`, `gameMode`,
  `missionMessage`, `cutsceneSkip`, `nextMenu`, `pauseMenu`.
- **Behaviour:** **[exact]**:
  1. `Players_LateUpdate?()`.
  2. If `Cutscene_IsPlaying?()` is false and `cutsceneBlock` is 0, call
     `Characters_LateUpdate?()`, `Vehicles_LateUpdate?()`,
     `Objects_LateUpdate?()`, `Scene_LateUpdate?()`.
  3. If `GameMode_IsFinished?()` is non-zero, stop here.
  4. The pause button counts when bit 0 of the controls byte at 0x12 is set
     and either `gameMode` is not 0 or `missionMessage` is −1. If it does
     not count, stop.
  5. If `Cutscene_IsPlaying?()` is true, set `cutsceneSkip` to 1 (the
     button skips the cutscene). Otherwise set `nextMenu` to `pauseMenu`
     and switch to S3 (Paused).

### World_Draw (state, noOverlay)

Original: func_088F5FBC

- **Description:** draws the game world for one frame. Used by S2 (InGame),
  S7 (MissionMessage?) and six of the game-menu screens.
- **Inputs:** `state`, a state object (only its `busy` byte is read);
  `noOverlay`, u8: when non-zero the game mode's overlay is not drawn.
- **Reads / changes:** `player`, `mainView`; the graphics state.
- **Behaviour:** **[exact]** order:
  1. `second` = (`Player_UsesSecondPass?(player)` is non-zero). If `second`,
     the first pass is 1 and the second pass 2; otherwise the first pass is
     −1 and the second pass 0.
  2. `Render_BeginScene?()`, `Gfx_SetLighting?(1)`, `Gfx_SetupFrame?()`,
     `Render_SetupCamera?()`, `Gfx_SetLighting?(1)`, `Landscape_Draw?()`,
     `Effects_DrawA?()`, `Vehicles_Draw?()`, `Characters_Draw?()`,
     `Objects_Draw?()`, `Effects_DrawB?()` (empty),
     `Characters_DrawB?()`, `Weapons_Draw?()`, `Effects_DrawC?()` (empty),
     `Vehicles_DrawC?()`, `Ghost_Draw?()`, `Characters_DrawC?()`,
     `Sound3D_Draw?()`, `Vehicles_DrawB?()`, `Render_EndScene?()`,
     `Environment_Draw?()` (empty), `Players_Draw?()`,
     `GameMode_Draw?()`, `Landscape_DrawLate?()`.
  3. Switch lighting off by appending the single graphics command
     "lighting enable = 0" to the display list (on the PSP: the word
     0x17000000 written at the list's current position, which then moves
     on by 4 bytes). It does not go through `Gfx_SetLighting?`, so that
     function's remembered setting stays 1.
  4. `Scene_Render?(first pass)`, `Effects_DrawD?()`,
     `Effects_DrawPass?(first pass)`, `Hud_Draw?()`, `Effects_DrawE?()`.
  5. If `second`: `View_SetFog?(mainView, 0.5, 500.0, 4096.0)`, clear the
     depth buffer (`Gu_Clear?(4)`), `Scene_Render?(second pass)`,
     `Effects_DrawPass?(second pass)`.
  6. `Vehicles_DrawLate?()`.
  7. If `second`: `View_SetFog?(mainView, 5.0, 500.0, 4096.0)`.
  8. `Cutscene_Draw?()`.
  9. If `noOverlay` is 0, call `GameMode_DrawOverlay?()`.
  10. If the `busy` byte of `state` is non-zero, call `Frame_EndDraw?()`.
      **[quirk Q-400]**

### States_ConstructLight ()

Original: func_088F61D0

- **Description:** a static constructor run before the program starts
  (listed right after `States_Construct`).
- **Behaviour:** `Light_Construct?(frontendLight)`. Nothing reads the
  light afterwards; the engine may construct it or not.

### Paused_Enter (state)

Original: func_088F62E0

- **Inputs:** `state`, the S3 state object.
- **Behaviour:** **[exact]**:
  1. `Audio_PauseAll?()`, then `Weapons_Pause?()`.
  2. Set `scaledFrameTime` to `baseFrameTime`.
  3. Call the pause menu's "open" method with the argument 0: the method in
     slot 0x68 of the method table found at offset 0x18 of the `pauseMenu`
     object (slot layout as on the game-loop page: the slot's first half is
     a signed 16-bit adjustment added to the object address, the second the
     function).
  4. Set the state's `resumeBlock` (byte 0x0C) to 0.

### Paused_Update (state)

Original: func_088F61F0

- **Behaviour:** `Frame_BeginUpdate?()`, then `GameMenus_Update?()`.

### Paused_Draw (state)

Original: func_088F6214

- **Behaviour:** `GameMenus_Draw?()`, then `Frame_EndDraw?()`. The game
  world is not drawn.

### Paused_LateUpdate (state)

Original: func_088F6238

- **Description:** leaves the pause menu when the pause button is pressed.
- **Inputs:** `state`, the S3 state object.
- **Reads / changes:** `resultShown`, `controls`, `pauseHold`,
  `showMessageOnResume`, `currentMenu`, `previous`.
- **Behaviour:** **[exact]**:
  1. Call `Save_IsBusy?()`. If its result is non-zero or `resultShown` is
     non-zero, stop.
  2. If bit 0 of the controls byte at 0x12 is clear, stop.
  3. Call `GameMenus_OnResume?()` (empty).
  4. Copy `pauseHold` into the state's `resumeBlock`, then read
     `resumeBlock` back. If it is non-zero, stop.
  5. If `showMessageOnResume` is non-zero, switch to S7; otherwise switch
     back (to `previous`).
  6. Set `currentMenu` to none.

### Paused_Exit (state)

Original: func_088F6344

- **Behaviour:** does nothing.

### LevelUnload_Update (state)

Original: func_088F6AA4

- **Description:** S4's Update: frees the level. S4 has no Enter, Draw or
  Exit of its own; this runs once, then S4's LateUpdate leaves.
- **Behaviour:** **[exact]** order:
  1. `Gfx_Reset?()`, `View_SetClearColour?(mainView, 0)`.
  2. Set `presentFlag` to 0.
  3. Two blank frames: `Frame_BeginUpdate?()`, `Frame_EndDraw?()`,
     `Frame_BeginUpdate?()`, `Frame_EndDraw?()`.
  4. `Sound_Flush?()`.
  5. `MissionHandler_Unload?()`, `Results_Unload?()`,
     `GameMode_UnloadA?()`, `Ghost_Unload?()` (empty),
     `Environment_Unload?()` (empty), `Effects_Unload?()`,
     `Scene_Destroy?()`, `Cutscene_Unload?()`, `AttackPatterns_Unload?()`,
     `Objects_Unload?()`, `Vehicles_Unload?()`, `Characters_Unload?()`,
     `Misc_Unload?()`, `Weapons_UnloadB?()`, `AI_Unload?()`,
     `Surfaces_Unload()`, `Weapons_Unload?()`, `Player_Unload?()`,
     `AI_UnloadA?()`, `AI_UnloadB?()`, `Timers_Unload?()` (empty),
     `Players_Unload?()`, `Zones_Idle()` (empty), `Landscape_UnloadA?()`
     (empty), `Hud_Unload?()`, `Sound3D_Unload?()` (empty),
     `GameMenus_Create?()`, `GameMode_UnloadB?()`, `GameMode_Unload?()`.

### LevelUnload_LateUpdate (state)

Original: func_088F6BE8

- **Behaviour:** switch to S9 (FrontendStart).

### LevelStart_Enter (state)

Original: func_088F65DC

- **Description:** S5's Enter: starts every level subsystem and the level
  music, and starts the hot-lap save question in time-trial mode.
- **Reads / changes:** see the steps.
- **Behaviour:** **[exact]** order:
  1. `Power_Lock?()` (PSP: keep the console from sleeping; the PC engine
     does nothing).
  2. If `Stream_IsPlaying?(0)`, call `Stream_Stop?(0, 1)`. Then
     `Stream_Close?(0)`.
  3. Set the first 32-bit word of `sharedRecord?` to 0, then
     `currentMenu` to none, `nextMenu` to none.
  4. `Timers_Reset?()`, `Environment_Start?()` (empty), `Results_Reset?()`,
     `MissionHandler_Reset?()`, `Cutscene_Stop?()`, `Sound3D_Start?()`,
     `Hud_Start?()`, `Player_Start?()`, `Landscape_Start?()`,
     `Players_Start?()`, `GameMode_Start?()`, `AI_Start?()`,
     `Weapons_Start?()`, `Landscape_StartB?()`.
  5. `Audio_SetMusicVolume?(settings[0x340])`.
  6. Music:
     - If `levelEnded` is non-zero: only if `levelEndKind` is 1, open the
       win or lose music: if `missionWon` is 0,
       `Stream_Open?("Music\Lose.at3", musicArchive, 0, 0, 0)`, otherwise
       `Stream_Open?("Music\Win.at3", musicArchive, 0, 0, 0)`; then
       `Stream_Start?(0)`.
     - Otherwise: build the level's music path with
       `Music_GetLevelTrackPath?(buffer)` (a local buffer of 64 bytes),
       `Stream_Open?(buffer, musicArchive, 1, 0, 0)`, and if `gameMode` is
       not 2, `Stream_Start?(0)` (in time trial the music starts later, in
       `LevelStart_LateUpdate`).
  7. Store `Players_GetCharacterIndex?(0)` at offset 0xF4 of the `player`
     object, then call `Ghost_Start?()`.
  8. `Effects_Start?()`, `Scene_Reset?()`, `Players_LateUpdate?()`,
     `AttackPatterns_Start?()`, `AttackPatterns_Tick?()`,
     `Vehicles_LateUpdate?()`, `Characters_LateUpdate?()`,
     `Scene_LateUpdate?()`, `Objects_LateUpdate?()`.
  9. Hot-lap save: only if `levelEnded` is 0, `settings[0x334]` (u32) is
     less than 32, `gameMode` is 2 and `hotlapAsked` is 0:
     1. If `Save_CheckStorage?()` returns 1:
        1. Set `hotlapPending` to 1.
        2. Format the file name `HOTLAP%02d.BIN` with
           `settings[0x14] + 1` (s32) into a local buffer.
        3. Set `dialogState` to 7, `dialogChoice` to 0, `dialogTimer` to
           0.0.
        4. Call `Save_WriteHotlap?(name, address of settings + 0x08,
           settings[0x14] + 5, Ghost_GetData?(), Ghost_GetDataSize?())`,
           the two `Ghost_` calls made in that order after the mission
           number is read.
     2. Otherwise set `hotlapAsked` to 1.
  10. `Frame_ResetTiming?()`, `Sound_Flush?()`, `Power_Unlock?()`.

### LevelStart_Update (state)

Original: func_088F634C

- **Description:** S5's Update: keeps the landscape streaming around the
  player and answers the hot-lap save question.
- **Behaviour:** **[exact]**:
  1. `Frame_BeginUpdate?()`.
  2. `Landscape_StreamAround?(address of byte 0x10 of
     Characters_Get?(Players_GetCharacterIndex?(0)), 1)`.
  3. If `gameMode` is not 2 or `hotlapPending` is not 1, stop.
  4. If `hotlapAsked` is non-zero: if `dialogState` is 0, set
     `hotlapPending` to 0. Stop.
  5. Otherwise `answer` = `Save_RunDialog?(3)` (s32) and:
     - answer 7: set `dialogState` and `dialogChoice` to 0,
       `hotlapPending` to 0, `hotlapAsked` to 1, then call
       `Ghost_SaveDeclined?()`.
     - answer 6: nothing.
     - answers 1, 2 and 8: set `hotlapAsked` to 1, `hotlapPending` to 0,
       `dialogState` and `dialogChoice` to 0.
     - answers 3, 4, 5 and any other value (below 1 or above 8): set
       `hotlapAsked` to 1, `dialogState` to 9, `dialogChoice` to 8 and
       `dialogTimer` to 0.0 (an error message is shown).

### LevelStart_Draw (state)

Original: func_088F649C

- **Description:** S5's Draw: a black screen.
- **Behaviour:**
  1. Take room for 2 rectangle vertices from the display list
     (`Gfx_AllocRectVertices?(1)`): each vertex is a u32 colour then three
     s16 x, y, z.
  2. Fill them: (0, 0, −1) and (480, 272, −1), both with colour 0xFF000000.
  3. `Gfx_DrawRects?(vertices, 1, 0xFFFF)`.
  4. `Frame_EndDraw?()`.

### LevelStart_LateUpdate (state)

Original: func_088F6510

- **Description:** leaves S5 for S2 once the landscape has finished
  streaming.
- **Behaviour:** **[exact]**:
  1. If `gameMode` is 2:
     1. If `hotlapPending` is 1, stop (stay in S5).
     2. If `levelEnded` is 0 and `Stream_IsPlaying?(0)` is false, call
        `Stream_Start?(0)`.
  2. If `landscapeStream[0x9BC]` is 1 or 2, stop. If
     `landscapeStream[0x9C0]` is 1 or 2, stop.
  3. Switch to S2 (InGame).

### LevelStart_Exit (state)

Original: func_088F690C

- **Behaviour:** does nothing.

### SaveDialog_Enter (state)

Original: func_088F6D3C

- **Behaviour:** `Audio_PauseAll?()`.

### SaveDialog_Update (state)

Original: func_088F6CF4

- **Behaviour:** `Frame_BeginUpdate?()`, then `Results_Update?()`.

### SaveDialog_Draw (state)

Original: func_088F6D18

- **Behaviour:** `Frame_EndDraw?()` only.

### SaveDialog_LateUpdate (state)

Original: func_088F6D34

- **Behaviour:** does nothing. S6 is left by code on the results screen.

### SaveDialog_Exit (state)

Original: func_088F6D58

- **Behaviour:** `Audio_ResumeAll?()`.

### MissionMessage_Enter (state)

Original: func_088F6CC0

- **Behaviour:** `Audio_PauseAll?()`, then set `scaledFrameTime` to
  `baseFrameTime`.

### MissionMessage_Update (state)

Original: func_088F6C08

- **Behaviour:** `Frame_BeginUpdate?()`, then
  `MissionHandler_UpdateMessage?()`.

### MissionMessage_Draw (state)

Original: func_088F6C2C

- **Behaviour:** **[exact]**:
  1. `World_Draw(S2's state object, 0)`. S2's `busy` byte is 0 here (S2 is
     not running), so `World_Draw` does not end the frame. **[quirk Q-400]**
  2. `MissionHandler_DrawMessage?()`.
  3. `Frame_EndDraw?()`.

### MissionMessage_LateUpdate (state)

Original: func_088F6C60

- **Behaviour:** **[exact]**:
  1. If `MissionHandler_MessageDone?()` returns non-zero, go to step 3.
  2. If `missionMessageObject` is set and its byte 0x19 is non-zero, stop.
  3. Switch back (to `previous`) and set `currentMenu` to none.

### MissionMessage_Exit (state)

Original: func_088F6CEC

- **Behaviour:** does nothing.

### MissionResult_Enter (state)

Original: func_088F697C

- **Description:** S8's Enter: freezes the game and plays the win or lose
  music.
- **Behaviour:** **[exact]**:
  1. `Power_Lock?()`. **[quirk Q-409]**
  2. Set `frameFlagA` and `resultShown` to 1.
  3. Set `currentMenu` to `resultsMenu`.
  4. Set `effectLength` to 0.3, then `effectTimer` to 0.3.
  5. If `Stream_IsPlaying?(0)`, `Stream_Stop?(0, 1)`. Then
     `Stream_Close?(0)`.
  6. `Audio_SetMusicVolume?(settings[0x340])`.
  7. If `missionWon` is 0, `Stream_Open?("Music\Lose.at3", musicArchive,
     0, 0, 0)`; otherwise `Stream_Open?("Music\Win.at3", musicArchive, 0,
     0, 0)`. Then `Stream_Start?(0)`.
  8. `Audio_SetEffectsVolume?(settings[0x344])`,
     `Audio_SetSpeechVolume?(settings[0x348])`.
  9. `Sound_Flush?()`.

### MissionResult_Update (state)

Original: func_088F6914

- **Behaviour:** `Frame_BeginUpdate?()`, `Results_Update?()`,
  `Weapons_PreUpdate?()`, `GameMenus_Update?()`.

### MissionResult_Draw (state)

Original: func_088F6948

- **Behaviour:** `GameMode_DrawOverlay?()`, `GameMenus_Draw?()`,
  `Frame_EndDraw?()`.

### MissionResult_LateUpdate (state)

Original: func_088F6974

- **Behaviour:** does nothing. S8 is left by the results menu.

### MissionResult_Exit (state)

Original: func_088F6A9C

- **Behaviour:** does nothing.

### FrontendStart_Enter (state)

Original: func_089688A8

- **Description:** S9's Enter: plays a gang's "beaten" movie after its last
  mission is won, prepares the frontend's result screens, and loads the
  frontend.
- **Reads / changes:** `returnState`, `frontendEntry`, `settings`,
  `missionWon`, `currentCase`, `currentCaseMission`, `movieSkippable`,
  `pendingResultScreen`, `quickFrontendLoad`, `loadKind`,
  `scaledFrameTime`.
- **Behaviour:** **[exact]** order:
  1. `Heap_DebugHook("Begin frontend", 0)` (does nothing; the text is a
     debug message).
  2. Set `returnState` to S11 (FrontendEnd).
  3. If `frontendEntry` is 15, the mission table entry of mission
     `settings[0x14]` has a non-zero byte at offset 8 (the missions table,
     12 bytes per mission), `missionWon` is non-zero, and
     `Progress_GetMission?(settings, currentCase, currentCaseMission, none,
     none, none)` returns non-zero:
     1. `limit` = 60 if `movieSkippable` is non-zero, else −1.
     2. By `currentCase` (unsigned): 0 → `Movie_Play?(4, limit)`
        (Capelli_Win); 1 → `Movie_Play?(2, limit)` (Warlords_Win);
        2 → `Movie_Play?(6, limit)`; 3 → `Movie_Play?(8, limit)`;
        4 → `Movie_Play?(10, limit)`; 5 or more → no movie.
     3. Then (also when there was no movie) draw two empty frames: twice
        `Gfx_BeginFrame?(1, 1)`, `Gfx_EndFrame?(0)` (empty),
        `Gfx_Present?(1)`.
     If any of the first four conditions fails, nothing of step 3 happens.
  4. Read `frontendEntry` again. If it is non-zero, or
     `pendingResultScreen` is not −1: `Text_Load?(1)`,
     `CaseResult_LoadTexture?()`, `GangSelect_LoadTexture?()`.
  5. Set `loadKind` to 1 if `quickFrontendLoad` is 0, otherwise to 2. Then
     set `quickFrontendLoad` to 0.
  6. `Loading_Begin?()`, `Loading_Run?()` (which runs `Frontend_Load` for
     kinds 1 and 2), `Loading_End?()` (which runs `Frontend_LoadFinish` for
     kinds 1 and 2).
  7. Set `scaledFrameTime` to `baseFrameTime`.

### Frontend_Update (state)

Original: func_08968ADC

- **Behaviour:** `Frame_BeginUpdate?()`, then `FrontendMenus_Update?()`.

### Frontend_Draw (state)

Original: func_08968B00

- **Behaviour:** `FrontendMenus_Draw?()`, then `Frame_EndDraw?()`.

### FrontendEnd_Update (state)

Original: func_08968B24

- **Description:** S11's Update: frees the frontend and goes to the level
  loader.
- **Behaviour:** **[exact]** order: `FrontendMenus_Destroy?()`,
  `Frontend_UnloadModels?()`, `Frontend_UnloadExtra?()`,
  `Scene_Destroy?()`, `Unlocks_FreeList()`, `Leaderboard_Unload?()`,
  `Frontend_UnloadSounds?()`, `Text_Unload?()`, switch to S1
  (LevelLoad), `Heap_DebugHook("End frontend", 0)`.

### Frontend_Load ()

Original: func_0896855C

- **Description:** the frontend's loader (run by `Loading_Run?` while the
  loading screen shows).
- **Behaviour:** **[exact]** order: `Leaderboard_Load?()`,
  `Frontend_LoadSounds?()`, `Unlocks_Prepare()`, `Scene_Create?(32, 32,
  32)`, `Frontend_LoadExtra?()`, `Frontend_LoadModels?()`,
  `FrontendMenus_Create?()`, `Frontend_SetLayout?(4)`.

### Frontend_LoadFinish ()

Original: func_089685B8

- **Behaviour:** `Heap_DebugHook(0, 0)`, then
  `View_SetClearColour?(mainView, 0)` twice.

### Frontend_DrawLoadingScreen ()

Original: func_089685FC

- **Description:** draws the frontend loading screen (the picture
  `data\loading\frontendload.pspptx` with the word from text string 28
  under it) into both display buffers. Called by the loading code for load
  kind 1.
- **Behaviour:** **[exact]**:
  1. `texture` = `Texture_Load?("data\loading\frontendload.pspptx", 0)`.
  2. Prepare a sprite: `Sprite_Init?(sprite)`,
     `Sprite_SetTexture?(sprite, texture)`.
  3. Do twice:
     1. `Gfx_BeginFrame?(0, 1)`.
     2. Take room for one sprite (2 vertices of 16 bytes: u16 u, u16 v,
        u32 colour, s16 x, s16 y, s16 z, 2 bytes unused) with
        `Gfx_AllocSpriteVertices?(1)`.
     3. First vertex: x, y, z = 0, colour 0xFFFFFFFF; if `texture` is set,
        u = v = 0. Second vertex: x = 480, y = 272, z = 0, colour
        0xFFFFFFFF; if `texture` is set, u and v are the texture's width
        and height (u16 at offsets 0x0C and 0x0E of the texture).
        **[quirk Q-408]**
     4. `Sprite_Bind?(sprite, 0)`, `Gfx_DrawSprites?(vertices, 1, 0xFFFF)`.
     5. Text position: x = (screen width at `mainView` + 0xD4, read as u32
        and converted to f32) × 0.5, y = 242.0. Look up text string 28.
        `Font_DrawText?(fontMain, 0, position, 0xFFD0D0D0, 1, 0, 8, text,
        0.65, −1.0)`.
     6. `Gfx_EndFrame?(0)` (empty), `Gfx_Present?(1)`.
  4. `Texture_Release?(texture)`, `Heap_Free(texture variable)`,
     `Sprite_Release?(sprite)`.

### Unlocks_Append ()

Original: func_08968B94

- **Description:** adds an empty node at the end of the unlock list.
- **Behaviour:**
  1. `node` = `Mem_New?(12)`.
  2. If `unlockHead` is none, set it to `node`; otherwise set the `next` of
     the node `unlockCursor` points to to `node`.
  3. Set `unlockCursor` to `node` and `node.next` to none. `kind` and
     `index` are left as allocated; the callers set them through
     `unlockCursor`.

### Unlocks_BuildList ()

Original: func_08968BDC

- **Description:** turns `newUnlocks` into the list of announcements and
  adds the new items to the player's unlocked set.
- **Behaviour:** **[exact]** order. "Add (k, i)" means: `Unlocks_Append()`,
  then set the new node's `kind` to k and `index` to i.
  1. If `unlockAnnounce` is non-zero: set it to 0 and add (0,
     `settings[0x11]` as u8).
  2. If the cheats word (0x10) is non-zero: for i from 0 to 31, add (2, i)
     for each set bit i.
  3. If the routes word (0x08) is non-zero: for i from 0 to 31, add (3, i)
     for each set bit.
  4. If either vehicle word (0x00, 0x04) is non-zero: for i from 0 to 63,
     add (1, i) for each set vehicle bit (`UnlockSet_TestVehicle?`).
  5. If the races word (0x0C) is non-zero: for i from 0 to 31, first call
     `Races_IndexFromMission?(i)`; if it returns a value from 0 to 14 and
     bit i is set, add (4, i).
  6. If the images word (0x14) is non-zero: for i from 0 to 31, add (5, i)
     for each set bit.
  7. Set the unlock set at `settings` + 0x2F4 to `UnlockSet_Or?(that set,
     newUnlocks)`.
  8. Clear `newUnlocks` (`Lib_MemSet(newUnlocks, 0, 0x1C)`).

Movies (word 0x18) are never announced.

### Unlocks_SetSource (set, kind, value)

Original: func_08968F14

- **Description:** records where the gallery items in `set` are unlocked
  from.
- **Inputs:** `set`, an unlock set; `kind`, u8; `value`, s32.
- **Behaviour:**
  1. If the images word (0x14) is non-zero: for i from 0 to 29, for each set
     bit i, set `gallerySource[i]` to (`kind`, `value`).
  2. If the movies word (0x18) is non-zero: for i from 0 to 11, for each set
     bit i, set `gallerySource[30 + i]` to (`kind`, `value`).
  **[quirk Q-405]**

### Unlocks_Load ()

Original: func_08968FF4

- **Description:** reads the three unlock files at start-up. Called once
  by the game's start-up code.
- **Behaviour:** **[exact]**:
  1. Clear `rankUnlocks` (0xA8 bytes of 0). Set all 42 `gallerySource`
     entries to kind 0xFF, value 0.
  2. `Data\MissionUnlocks.inp` ([../formats/inp.md](../formats/inp.md)):
     `tree` = `Ini_Load?(name)`. If loaded: for each child group of the
     root group (first child, then its siblings): `m` =
     `Missions_IndexFromName?(group name)`; if `m` is not negative, for
     each child group of that group: clear a local unlock set, fill it with
     `Unlocks_ParseGroup(child, set)`, then `Unlocks_SetSource(set, 0, m)`.
     Then `Ini_Free?(tree, 3)`.
  3. `Data\RaceUnlocks.inp`: if loaded, for each child group of the root
     group: `m` = `Missions_IndexFromName?(group name)`; if `m` is not
     negative, `r` = `Races_IndexFromMission?(m)`; if `r` is not negative,
     clear a local set, `Unlocks_ParseGroup(the group itself, set)`,
     `Unlocks_SetSource(set, 1, r)`. Then `Ini_Free?(tree, 3)`.
  4. `Data\RankUnlocks.inp`: if loaded, for rank 0 to 5:
     `group` = `Ini_FindGroup?(tree, rank name)`; if found,
     `Unlocks_ParseGroup(group, rankUnlocks[rank])` and
     `Unlocks_SetSource(rankUnlocks[rank], 2, rank)`. The tree is not freed.
     **[quirk Q-403]**

### Unlocks_Prepare ()

Original: func_08969218

- **Behaviour:** set `unlockHead` to none (without freeing an old list),
  call `Unlocks_BuildList()`, then set `unlockCursor` to `unlockHead`.

### Unlocks_FreeList ()

Original: func_0896924C

- **Behaviour:** starting at `unlockHead`, for each node: remember its
  `next`, free the node (`Heap_Free` on a local copy of the pointer), go on
  with the remembered `next`. `unlockHead` and `unlockCursor` are not
  changed. **[quirk Q-406]**

### Unlocks_Next () -> more

Original: func_0896929C

- **Output:** u8-sized boolean: 1 if there is a next node.
- **Behaviour:** set `unlockCursor` to its node's `next`; return 1 if it is
  now set, else 0. (`unlockCursor` must not be none when called.)

### Unlocks_GrantRank (rank, announce)

Original: func_089692B4

- **Description:** grants what rank `rank` unlocks. Called by the frontend
  menus.
- **Inputs:** `rank`, u8 (0–5); `announce`, u8.
- **Behaviour:** **[exact]**, all sets copied by value:
  1. `grant` = `rankUnlocks[rank]`.
  2. `fresh` = `UnlockSet_And?(grant, UnlockSet_Xor?(settings unlocked set
     at 0x2F4, grant))`: the items of `grant` not yet unlocked.
  3. If `announce` is non-zero: `newUnlocks` = `UnlockSet_Or?(newUnlocks,
     fresh)`.
  4. The set at `settings` + 0x2F4 = `UnlockSet_Or?(it, fresh)`.
  5. The set at `settings` + 0x310 = `UnlockSet_Or?(it, fresh)`.

### Unlocks_ParseGroup (group, set)

Original: func_089694CC

- **Description:** adds the items listed in one `.inp` group to an unlock
  set.
- **Inputs:** `group`, a group node; `set`, the unlock set to change.
- **Behaviour:** for each key/value pair of the group, in list order, by
  key (compared case-sensitively with `Lib_StrCompare`, first match wins):
  - `Vehicle`: `id` = `Vehicle_GetIDFromName(value)`; if 0 ≤ id < 64, set
    vehicle bit `id` (`UnlockSet_SetVehicle?`).
  - `Route`: `m` = `Missions_IndexFromName?(value)`; if 0 ≤ m < 32, set
    bit m of word 0x08 and then of word 0x0C.
  - `Cheat`: `n` = `Lib_StrToInt?(value)` − 1; if 0 ≤ n < 32, set bit n of
    word 0x10.
  - `Image`: `n` = `Lib_StrToInt?(value)` − 1; if 0 ≤ n < 32, set bit n of
    word 0x14.
  - `Movie`: `n` = `Movies_IndexFromName(value)`; if 0 ≤ n < 32, set bit n
    of word 0x18.
  - any other key: ignored.

### Movies_IndexFromName (name) -> index

Original: func_0896971C

- **Output:** s32, the index in `movieNames`, or −1.
- **Behaviour:** for i from 0 to 31, compare `name` with `movieNames[i]`
  ignoring case (`Lib_StrCaseCmp`); return the first i that matches. If none
  does, format the debug message
  `ase_Handler::GetMovieIndexForString() : ID not found for name: <name>`
  into a local buffer (discarded; the engine may log it) and return −1.
  **[quirk Q-404]**

### Surfaces_Parse (tree)

Original: func_088F6D74

- **Description:** reads the per-surface physics values from the
  `Surfaces.inp` tree.
- **Inputs:** `tree`, a loaded `.inp` tree (the pointer at its offset 4 is
  the root group).
- **Behaviour:** **[exact]**:
  1. `surface` = −1. `group` = the root group; if none, stop.
  2. For each group visited: for each key/value pair, in order:
     1. If the key equals `Name` (ignoring case), add 1 to `surface`.
     2. If `surface` is not negative: if the key equals `SidewaysFriction`
        (ignoring case), set `sideFriction[surface]` to the value parsed as
        a float (`Lib_StrToFloat?`); likewise `ForwardFrictionMult` →
        `forwardFriction`, `SpeedReduction` → `speedReduction`,
        `WetFactor` → `wetFactor`. Each key is tested in that order.
  3. The next group is the group's next sibling if it has one, otherwise
     its first child; stop when there is none.
  There is no bound check: an 11th `Name` writes past the 10-entry tables.

### Surfaces_Unload ()

Original: func_088F6F54

- **Behaviour:** does nothing (called by `LevelUnload_Update`).

### Surfaces_Load ()

Original: func_088F6F5C

- **Description:** loads the surface table for a level (called by the level
  loader).
- **Behaviour:** **[exact]**:
  1. `Surfaces_Parse(Ini_Load?("Data\Surfaces.inp"))`. **[quirk Q-402]**
  2. Copy `sideFriction` into `sideFrictionAlt`, except that entry 6 gets
     `sideFriction[1]`. **[quirk Q-401]**
  3. `surfaceFlag` = 0, 1, 1, 1, 1, 1, 0, 1, 1, 0 (entries 0 to 9).
  4. Fill the constant tables (entries 0 to 9; entry 2 depends on the
     mission, below):

     | Table | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
     |-------|---|---|---|---|---|---|---|---|---|---|
     | surfaceSoundA | −1 | 68 | * | 58 | 60 | 64 | −1 | 66 | 66 | 62 |
     | surfaceSoundB | 28 | 77 | * | 23 | 24 | 26 | 28 | 27 | 27 | 25 |
     | surfaceSoundC | 35 | 77 | * | 30 | 31 | 33 | 35 | 34 | 34 | 32 |
     | surfaceSoundD | 75 | 77 | −1 | −1 | 78 | 76 | 79 | 81 | 81 | 77 |
     | surfaceSoundE | 70 | 72 | −1 | −1 | 73 | 71 | 70 | 74 | 74 | 72 |

     Entry 2 of tables A, B, C: if `settings[0x14]` (the mission) is 13,
     14, 15, 16 or 17: 89, 26, 33; otherwise 56, 22, 29.

### ResultsPanel_DrawSummary (panel)

Original: func_088F5380

- **Description:** draws the summary page of the results screen (the
  method in slot 0x28 of the results panel's method table).
- **Inputs:** `panel`, the results panel object: u8 page kind at 0x0C,
  u8 values at 0x14, 0x15, 0x16, u8 flag at 0x1E, method table at 0x08.
- **Behaviour:** **[exact]**, positions as (x, y):
  1. If the page kind is 2, 7 or 8, stop.
  2. `ResultsPanel_DrawFrame?(panel)`.
  3. Text string 153 at (10.0, 5.0): `Font_DrawText?(fontMain, 0, pos,
     0xFFFFFFFF, 0, 1, 8, text, 0.6, −1.0)`.
  4. `ResultsPanel_DrawDate?(panel)`.
  5. `Missions_GetCaseAndNumber?(settings[0x14], case, number)` (two
     s32 results). The case gives a text string: 0 → 146, 1 → 141,
     2 → 151, 3 → 143, 4 → 142, 5 or more → 0 (unsigned compare).
     **[quirk Q-407]** Draw it at (40.0, 35.0) with colour 0xFF44DDFC,
     a = 0, b = 1, scale 0.6.
  6. Format `"%s %d"` with text string 149 and `number + 1` into a local
     buffer; draw it at (50.0, 60.0), colour 0xFFBBF4FF, a = 0, b = 1,
     scale 0.7.
  7. If the flag at 0x1E is 0:
     1. Text string 133 at (155.0, 98.0), colour 0xFFFFFFFF, a = 1, b = 0,
        scale 0.7.
     2. `Font_DrawTime?(fontMain, 0, (104.0, 130.0), 0xFFBBF4FF, 0, 0, 8,
        byte 0x16, byte 0x15, byte 0x14, 1, 0, scale 1.0)`.
     Otherwise: text string 96 at (160.0, 105.0), colour 0xFFFFFFFF,
     a = 1, b = 1, scale 0.8.
  8. Call the panel's method in slot 0x30 (no arguments besides the
     object). If it returns non-zero:
     `ResultsPanel_DrawBox?(panel, 0xFF, 40.0, 190.0, 227.0, 70.0)`, then
     `ResultsPanel_DrawTrophy?(panel)`. Otherwise
     `ResultsPanel_DrawBox?(panel, 0xFF, 40.0, 174.0, 227.0, 87.0)`.

### Platform_ModuleStop () -> 0

Original: func_08969AFC

- **Description:** PSP SDK C library: run when the program module is
  stopped. Calls the heap release routine (`Platform_FreeHeap`) and returns
  0. The PC engine has nothing to do here.

### Platform_Exit (status)

Original: func_08969B2C

- **Description:** PSP SDK C library `_exit`. The check that it is called
  from the main thread depends on a routine not linked into the game, so it
  is always skipped; what runs is "stop and unload this program" with exit
  status 1. `status` is ignored. The PC engine ends the process.

### Platform_Sbrk (increment) -> address

Original: func_08969BEC

- **Description:** PSP SDK C library heap growth for `malloc`.
- **Inputs:** `increment`, s32.
- **Output:** the old end of the used space, or −1 (u32 0xFFFFFFFF).
- **Behaviour:**
  1. On the first call (while `heapBase` is 0): the size is `heapSizeKiB` ×
     1024 bytes (64 KiB if that value were 0). Ask the system for a block
     of that size named `UserSbrk` (user memory, low addresses, 4 KiB
     aligned) and store the result in `heapBlock` (even when it is an
     error). If it succeeded (result > 0): `heapBase` = `heapTop` = the
     block's address, `heapEnd` = address + size. A failed attempt is
     tried again on the next call.
  2. If `heapBase` is 0, return −1.
  3. `new` = `heapTop` + `increment` (u32, wrapping). If `new` < `heapBase`
     or `new` > `heapEnd` (unsigned), return −1.
  4. Return the old `heapTop` and set `heapTop` to `new`.
  The PC engine uses its own C library; nothing here is game behaviour.

### Platform_FreeHeap ()

Original: func_08969D88

- **Description:** PSP SDK: if `heapBlock` is non-zero, free that system
  block and set `heapBlock` to 0. `heapBase`, `heapTop` and `heapEnd` keep
  their values. PSP only.

### Gu_Init () -> result

Original: func_08969DC4

- **Description:** the PSP graphics library's start-up (called once by the
  renderer's set-up). PSP only: the PC engine sets up its renderer instead
  and returns 0.
- **Behaviour on the PSP**, for reference:
  1. If already initialised, return 0x80000020.
  2. Record the video memory address, reset the library's context
     (`Gu_ResetContext?`, `Gu_SetupVram?`).
  3. Create the event flag `SceGuSignal` (initial value 1); on failure
     return its error code.
  4. Install the graphics engine's signal and finish handlers; on failure
     delete the event flag and return the error.
  5. Queue the library's start-up display list and wait for it to finish;
     on failure delete the event flag, remove the handlers and return the
     error.
  6. Mark the library initialised and return 0.

### Gu_Start (context, list, size) -> result

Original: func_08969EF8

- **Description:** the PSP graphics library's "start a display list"
  (called by the renderer when a frame begins). PSP only; the PC renderer
  replaces it. What callers can observe:
  1. If the library is not initialised, return 0x80000001.
  2. If display list context `context` is already open, close the
     "current list" pointer and return 0x80000021.
  3. Otherwise open it on `list` with `size` (contexts 3 and 4 use the
     address as given; others use its uncached alias and, when the given
     address was cached, flush that cache line and pad the list with zero
     words to a 64-byte boundary), and make it current.
  4. For context 0, queue the list with the graphics engine; on failure
     return the error.
  5. The first time any list is started, send the library's default render
     state (texture sizes 16 × 16, a fixed set of states and two scale
     values).
  6. For context 0 with a frame buffer set, write the three commands that
     select the frame buffer's pixel format, address and width.
  7. Return 0.

## Quirks

- **Q-400, the `busy` byte decides the frame's begin and end.**
  `InGame_Update` calls `Frame_BeginUpdate?` only when the state object's
  `busy` byte is non-zero, and `World_Draw` calls `Frame_EndDraw?` only
  when the `busy` byte of the state object *passed to it* is non-zero.
  So: (a) an extra tick (game-loop page, Q-005; `busy` is 0 there) would
  skip the frame begin; (b) `MissionMessage_Draw` passes S2's object, whose
  `busy` is 0 because S2 is not running, so `World_Draw` leaves the frame
  open and `MissionMessage_Draw` ends it itself after drawing the message.
  If S2's `busy` were 1 (S2 never run since start-up, when every state's
  `busy` is 1) the frame would be ended twice. Keep both tests exactly.
- **Q-401, one surface copies another's friction.** `Surfaces_Load` fills
  `sideFrictionAlt` from `sideFriction`, but entry 6 receives entry 1's
  value instead of its own. Surface 6 therefore has, in the second table,
  the sideways friction of surface 1.
- **Q-402, the surface tree is never freed.** `Surfaces_Load` neither checks
  that `Data\Surfaces.inp` loaded (`Surfaces_Parse` would read the root
  pointer through a null tree) nor frees the tree; every level load keeps
  one more copy on the heap.
- **Q-403, the rank unlock tree is never freed.** `Unlocks_Load` frees the
  trees of `MissionUnlocks.inp` and `RaceUnlocks.inp` but not that of
  `RankUnlocks.inp`; it stays on the heap for the whole run.
- **Q-404, empty movie names match.** `movieNames` entries 12–31 are empty
  strings, so a `Movie` value that is empty resolves to 12 (not −1) and
  sets bit 12 of the movies word. No item 12 exists, and
  `Unlocks_SetSource` ignores bits above 11, so it has no visible effect.
- **Q-405, items past the gallery are dropped silently.**
  `Unlocks_SetSource` only looks at image bits 0–29 and movie bits 0–11,
  although `Unlocks_ParseGroup` accepts bits up to 31: image numbers 31
  and 32 (bits 30, 31) and movie indices 12–31 get no source.
- **Q-406, the freed unlock list is still pointed to.** `Unlocks_FreeList`
  leaves `unlockHead` and `unlockCursor` pointing at freed nodes. Nothing
  reads them before `Unlocks_Prepare` resets the head, so there is no
  visible effect; the engine keeps the same order of operations.
- **Q-407, cases 5 and above show text string 0.**
  `ResultsPanel_DrawSummary` maps the case number to a text string; any
  case outside 0–4 uses string 0 (if the table has one) instead of
  nothing.
- **Q-408, missing loading picture leaves texture coordinates unset.**
  `Frontend_DrawLoadingScreen` fills the sprite's u and v only when the
  texture loaded; otherwise they keep whatever was in the display list
  memory. Not reachable in practice (a missing file hangs the file layer,
  Q-007). The engine may use 0 there.
- **Q-409, the result screen keeps the console awake.**
  `MissionResult_Enter` takes the PSP power lock and nothing in S8 releases
  it (the next `LevelStart_Enter` does). PSP only; no effect on PC.

## Open questions

- Every name ending in `?` (their entries belong to other pages). The ones
  noted "(empty)" are known to do nothing in the shipped game.
- What S6 really is: the guess "save dialog" rests on its methods (audio
  paused, nothing drawn) and on being entered from the results screen
  before S8.
- What S7 shows exactly, and what sets `showMessageOnResume` and
  `pauseHold` (both stay 0 unless code outside this page writes them).
- `settings[0x340]` is passed to `Audio_SetMusicVolume?` here; the
  game-loop page's `S1_Enter` passes the same field to
  `Gfx_SetDisplayParameter?`, which may be the same music-volume setter.
- The meaning of `settings[0x334]` (S5 asks to save a hot lap only while
  it is below 32), and of byte 8 of a mission table entry (`FrontendStart_Enter`
  requires it to play the gang's movie; probably "last mission of the
  case").
- `Movie_Play?`'s second argument (60 or −1).
- The meaning of the font functions' flag arguments.
- `frameFlagA` and `effectTimer`/`effectLength`: what they drive.

## Verify on the running game

- Pausing: pressing Start in a mission opens the pause menu; pressing it
  again closes it; while the win/lose screen is up it does not.
- Pressing Start during an in-game cutscene skips it instead of pausing.
- After winning the last mission of a case, the gang's "beaten" movie plays
  when the frontend starts (Warlords for case 1, Capelli for case 0, and so
  on), and the two black frames follow.
- Time trial: the music starts only after the hot-lap save question; the
  error branch (answers 3–5) shows a message.
- The frontend loading screen shows `frontendload` with the "loading" text
  centred at y = 242.
- Surface 6 sideways friction (Q-401): compare driving on that surface with
  surface 1.

## Derived from

The functions named on each entry; the state method tables (built by
`States_Construct`); the strings `Begin frontend`, `End frontend`,
`Music\Win.at3`, `Music\Lose.at3`, `HOTLAP%02d.BIN`, `%s %d`,
`Data\Surfaces.inp`, the surface keys, the three unlock file names and
their keys, the movie and rank name tables, `UserSbrk` and `SceGuSignal`
read from the executable's data; the `.inp` and text formats in
`docs/formats/`.
