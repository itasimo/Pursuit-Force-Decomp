# Game data, mission table, save session and traffic lights

This page covers one stretch of the original's code that holds several
small, related systems:

- the **light sets** of a level (`lights.plt`) and switching between them;
- **traffic lights**: light groups that step through timed phases, and the
  junctions and junction lists that own them;
- the **game settings** loaded at startup from `Data\GameData.inp`, and the
  **mission table** whose flags are loaded from `Data\Missions.inp` and
  `Data\Race.inp` (format of `.inp` files:
  [../formats/inp.md](../formats/inp.md));
- the two **session records** (the progress the player has saved and the
  one being played) with their leaderboard tables, the default leaderboard
  `Data\LeaderBoard.dat` and the score thresholds `Data\Results.dat`;
- the **memory card** (save/load dialog) front end: building the save
  description, starting the dialog, polling it, and the small yes/no prompt
  used around it.

`Game_Run` ([game-loop.md](game-loop.md)) calls `GameData_Load`,
`Missions_Load` and `Race_Load` in that order at startup (step 10), and
`Session_Init`, `GameSettings_SetDefaults`, `MemoryCard_Init`,
`MemoryCard_Shutdown` and `Session_Free` at other points of its start-up and
shutdown sequence. One entry per original function; *when* other callers
use them belongs to their own pages.

## Data

All integers are little-endian. "Case-insensitive equal" always means
`Lib_StrCaseCmp` ([files.md](files.md)) returns 0.

### Functions used from other pages

| Name used here | What it does (as far as this page needs) |
|----------------|-------------------------------------------|
| `Data_LoadFile?(name, sizeOut, fromEnd)` | loads a whole file (from `ALL.PAK` or loose) into heap memory; returns its address or 0; writes the size to `sizeOut` when given. `fromEnd` 1 allocates from the end of the heap. |
| `Inp_Load?(name)` | loads an `.inp` file into a tree whose node pointers are addresses; returns the tree or 0 |
| `Inp_FindGroup?(tree, name)` | searches the tree (depth first) for a group whose name is case-insensitive equal to `name`; returns the group node or 0. Group and pair nodes have the layout of [../formats/inp.md](../formats/inp.md) (group 0x10: first pair; pair 0x00: next, 0x04: key, 0x08: value). |
| `Lighting_Apply?(set, 0)` | makes a light set (one 0x84-byte record) the active scene lighting |
| `Timer_Update?`, `Timer_ElapsedMs?`, `Timer_Reset?`, `Timer_Destroy?` | a stopwatch object that starts each junction (see below). `Timer_ElapsedMs?` updates the stopwatch and returns the elapsed time in milliseconds (s32). |
| `Session_Reset?(session)` | fills a session record with the new-game values (see the session table) |
| `Session_OptionsDiffer?(a, b)` | non-zero when the option fields of two sessions differ |
| `Session_GetMissionGrade?(session, area, number, 0, 0, 0)` | the grade byte (s8) of one mission slot of a session |
| `LeaderTable_Init?(table)` | clears one leaderboard table (6 entries of 0x14 bytes) |
| `LeaderTable_Merge?(dest, kind, source)` | merges the entries of one leaderboard table into another |
| `System_GetLanguage?()` | the game's language number derived from the system language: 0 for English (and when the system call fails) |
| `Lib_Sprintf?(dest, format, …)`, `Lib_Atoi?(text)` | C library formatted printing to memory and decimal text to integer (base 10, `strtol` rules) |
| `Lib_StrCaseCmp`, `Lib_StrCopy`, `Lib_StrCat`, `Lib_StrLength`, `Lib_MemSet`, `Lib_MemCopy`, `Lib_Printf`, `Heap_Alloc`, `Heap_Free` | see [files.md](files.md) |
| `SaveDialog_Construct?`, `SaveDialog_SetText?`, `SaveDialog_Start?`, `SaveDialog_Update?`, `SaveDialog_Finish?`, `SaveDialog_Destroy?` | the save/load dialog object (0x650 bytes), a wrapper of the PSP save-data utility. The PC engine replaces it with its own save/load screen and storage. `SaveDialog_Update?` returns 6 while the dialog is still running and another value when it has finished. |
| `MemoryStick_Inserted?()` | 1 when a memory card is present, else 0 (PC: always 1) |
| `Texture_Load?(name, 0)`, `Sprite_Init?`, `Sprite_Setup?`, `Sprite_SetTexture?`, `Sprite_Destroy?` | texture and 2D sprite helpers |
| `Sfx_Play?(sound, 0x1000, 0x1000, 0, 0)` | plays a front-end sound effect |

### Game states referred to

Some memory card functions look at the current game state (`current` in
[game-loop.md](game-loop.md)). They compare it with these states (numbers
from the state table there): **S10** (`Frontend?`), and the group
**{S2, S3, S8, S6}**, called "in-game states" below.

### Light sets

| Name | Type | Meaning |
|------|------|---------|
| lightSlots | 6 pointers | slot 0: the built-in default light set; slots 1–5: light sets from the level's `lights.plt` (see `LightSets_Load`) |
| currentLightSlot | s32 | slot number last applied. In memory it is the word right after `lightSlots` (a 7th slot). |
| lightFile | pointer | the loaded `lights.plt`, or 0. In memory it is the word after `currentLightSlot` (an 8th slot). |

`lights.plt` layout, as far as this page reads it:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | number of light sets |
| 0x04 | 12 bytes | not read here |
| 0x10 | 0x84 bytes × count | the light sets |

### Traffic light group (0x10 bytes)

One set of lamps that change together.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u32 | timer | milliseconds spent in the current phase |
| 0x04 | pointer | phases | phase table, 8 bytes per phase |
| 0x08 | pointer | lamps | lamp table, 12 bytes per lamp triple (heap memory) |
| 0x0C | u8 | phaseCount | number of phases |
| 0x0D | u8 | lampCount | number of lamp triples |
| 0x0E | u8 | phase | current phase number |

Phase (8 bytes): 0x00 u32 `signal` (0–3, see below), 0x04 u32 `duration`
in milliseconds.

Lamp triple (12 bytes): three object pointers, called `first`, `second`
and `third` below (in the order red, amber, green as far as the signal
values suggest). Each lamp is switched on or off through **bit 16
(0x10000) of the u32 at offset 0x8C of the object** ("lit bit" below).

| Signal | first | second | third |
|--------|-------|--------|-------|
| 0 | set | clear | clear |
| 1 | set | set | clear |
| 2 | clear | set | clear |
| 3 | clear | clear | set |
| any other | clear | clear | clear |

### Junction (0x1C bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | 12 bytes | stopwatch | the stopwatch object (`Timer_*?`) |
| 0x0C | pointer | groups | the junction's light groups, 0x10 bytes each (heap memory) |
| 0x10 | u32 | groupCount | number of groups |
| 0x14 | s32 | lastTime | stopwatch milliseconds at the last update |
| 0x18 | u8 | running | 1 after `Junction_Start`, 0 after `Junction_Stop` |

### Junction list (8 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | pointer | the junctions, 0x1C bytes each (heap memory), or 0 |
| 0x04 | u32 | number of junctions |

### Game settings (globals)

| Name | Type | Set by | Meaning |
|------|------|--------|---------|
| attractMode | u8 | `Attract_Mode` | 1: the game runs in attract (demo) mode |
| settingB | u8 | — | cleared by `GameSettings_SetDefaults`; meaning unknown |
| gameMode | s32 | `Game_Mode` | game mode number |
| settingC | s32 | — | set to 1 by `GameSettings_SetDefaults`; meaning unknown |
| deleteParameter | s32 | — | passed to the save dialog by `MemoryCard_StartDelete`; cleared by `GameSettings_SetDefaults` |
| missionValue | s32 | mission selection | byte 0x0A of the current mission's table entry |
| settingD | s32 | — | cleared by `GameSettings_SetDefaults` |
| startVehicle | s32 | `StartVehicle` | starting vehicle number |
| settingE | s32 | — | cleared by `GameSettings_SetDefaults` |
| generateTraffic | u8 | `Generate_Traffic` | 1: spawn traffic |
| settingF–settingI | 4 × u8 | — | cleared by `GameSettings_SetDefaults` |
| settingsBlock | 28 bytes | — | cleared by `GameSettings_SetDefaults` |
| languageFlag | s32 | `Session_Init` | 0 when the system language is English, −1 otherwise (Q-210) |

The `.inp` keys in the shipped `Data\GameData.inp` (group `GameData`):
`Mission_Directory = FreeWay`, `Generate_Traffic = true`,
`Attract_Mode = false`, `Game_Mode = 0`. The file also has an empty group
`Missions`, which nothing reads.

### Areas

Five areas, numbered in this order (an internal table of names and mission
counts):

| Area | Name | Missions | Name text id (save details) |
|------|------|----------|------|
| 0 | `Freeway` | 6 | 0x92 |
| 1 | `City` | 7 | 0x8D |
| 2 | `Snow` | 6 | 0x97 |
| 3 | `Desert` | 5 | 0x8F |
| 4 | `Coastal` | 6 | 0x8E |

The mission counts are u8. A sixth byte after them holds 30 (the total);
nothing on this page reads it. A mission's name is the area name followed
by its number in two digits (`Lib_Sprintf?` format `%02d`), counted from 1:
`City07`.

### Mission table (31 entries of 12 bytes)

A static table, in this order:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | pointer | name | mission name |
| 0x04 | u8 | inMissions | 1 when `Data\Missions.inp` lists the mission (`Missions_Load`) |
| 0x05 | u8 | isRoute | 1 when `Data\Race.inp` lists it as a route (`Race_Load`) |
| 0x06–0x09 | 4 × u8 | — | not used on this page |
| 0x0A | u8 | value | copied into `missionValue` when the mission is selected |
| 0x0B | u8 | — | not used on this page |

Initial contents (bytes 0x04–0x0B in decimal):

| # | Name | 0x04 | 0x05 | 0x06 | 0x07 | 0x08 | 0x09 | 0x0A | 0x0B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | `Freeway01` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| 1 | `Freeway02` | 1 | 1 | 3 | 1 | 0 | 0 | 0 | 1 |
| 2 | `Freeway03` | 1 | 0 | 1 | 1 | 0 | 0 | 1 | 1 |
| 3 | `Freeway04` | 1 | 0 | 5 | 0 | 1 | 0 | 4 | 1 |
| 4 | `Freeway05` | 1 | 0 | 3 | 0 | 0 | 0 | 2 | 2 |
| 5 | `Freeway06` | 1 | 0 | 0 | 0 | 0 | 0 | 4 | 1 |
| 6 | `City01` | 1 | 1 | 4 | 0 | 0 | 0 | 3 | 1 |
| 7 | `City02` | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 1 |
| 8 | `City03` | 1 | 0 | 2 | 0 | 0 | 1 | 0 | 1 |
| 9 | `City04` | 1 | 0 | 1 | 1 | 0 | 0 | 2 | 1 |
| 10 | `City05` | 1 | 1 | 5 | 1 | 1 | 0 | 1 | 1 |
| 11 | `City06` | 1 | 1 | 1 | 0 | 0 | 0 | 4 | 1 |
| 12 | `City07` | 1 | 0 | 5 | 0 | 1 | 0 | 0 | 1 |
| 13 | `Desert01` | 1 | 1 | 4 | 1 | 0 | 0 | 1 | 1 |
| 14 | `Desert02` | 1 | 0 | 2 | 0 | 0 | 1 | 1 | 1 |
| 15 | `Desert03` | 1 | 0 | 1 | 1 | 0 | 0 | 3 | 1 |
| 16 | `Desert04` | 1 | 1 | 5 | 0 | 1 | 0 | 2 | 1 |
| 17 | `Desert05` | 1 | 1 | 3 | 0 | 0 | 0 | 4 | 1 |
| 18 | `Coastal01` | 1 | 1 | 3 | 0 | 0 | 0 | 1 | 1 |
| 19 | `Coastal02` | 1 | 0 | 3 | 1 | 0 | 0 | 3 | 1 |
| 20 | `Coastal03` | 1 | 1 | 2 | 0 | 0 | 1 | 3 | 1 |
| 21 | `Coastal04` | 1 | 1 | 2 | 0 | 0 | 1 | 2 | 1 |
| 22 | `Coastal05` | 1 | 0 | 4 | 0 | 0 | 0 | 2 | 1 |
| 23 | `Coastal06` | 1 | 1 | 4 | 0 | 0 | 0 | 4 | 1 |
| 24 | `Snow01` | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 1 |
| 25 | `Snow02` | 1 | 1 | 0 | 0 | 0 | 0 | 2 | 1 |
| 26 | `Snow03` | 1 | 1 | 4 | 0 | 0 | 0 | 0 | 1 |
| 27 | `Snow04` | 1 | 0 | 0 | 1 | 0 | 0 | 3 | 1 |
| 28 | `Snow05` | 1 | 1 | 2 | 0 | 0 | 1 | 4 | 1 |
| 29 | `Snow06` | 1 | 0 | 5 | 0 | 1 | 0 | 3 | 1 |
| 30 | `Elite01` | 1 | 0 | 0 | 0 | 0 | 0 | 4 | 1 |

Bytes 0x04 and 0x05 are cleared by the loaders before they read their
files, so their initial values never matter (they equal what the shipped
files set). The shipped `Data\Missions.inp` (group `Missions`) lists all
31 missions under `Mission` and has `DefaultMission = Freeway03`, so the
current mission becomes 2. It also has `DefaultMode`, `DefaultVehicle`
and `DisableGlobalAccel` keys, which `Missions_Load` ignores. The shipped
`Data\Race.inp` (group `Routes`) lists 15 `Route`s: exactly the missions
with a 1 at 0x05 above.

`Elite01` belongs to no area: it is never found by the area/number
functions.

### Session records

The game keeps two session records: **saved** (what was last loaded from
or saved to the memory card) and **working** (the one being played).
`Session_Init` gives each one 0x2EE8 bytes of heap memory:

| Offset in the buffer | Size | Content |
|--------|------|---------|
| 0x0000 | 0x350 | the session record |
| 0x0350 | 0x2B98 | its leaderboard tables |

| Name | Meaning |
|------|---------|
| savedBuffer, savedSession, savedTables, savedSize | the buffer, the record (same address), the tables (buffer + 0x350), and 0x2EE8 |
| workBuffer, workSession, workTables, workSize | the same for the working copy |
| sessionFlagX | u8, cleared by `Session_Init`; meaning unknown |

Session record fields used on this page (the rest belongs to the
session page):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u8 | a flag; `Session_Init` sets it to 1 in both records; `Session_SetFlag0` writes it |
| 0x04 | s32 | 7 after `Session_Reset?` (see `Session_SavedIsFresh`) |
| 0x08 | text | player name, `Player` after reset |
| 0x11 | u8 | rank 0–5 (`Rank_TextId`); 0 after reset |
| 0x14 | s32 | current mission (index in the mission table); 7 after reset |
| 0x18 | 30 × 12 bytes | mission grade slots, `(area × 6 + number)`; read through `Session_GetMissionGrade?` |
| 0x180 | 31 × 12 bytes | one record per mission table entry; bytes 0x04 and 0x05 of each are read by `Session_CompletionPercent` (`Session_Reset?` sets byte 0x05 to 1) |
| 0x304 | u32 | bits 0–4: one bit per area |
| 0x33E–0x34E | | option fields compared by `Session_OptionsDiffer?` |

#### Leaderboard tables (0x2B98 bytes)

Three tables of 31 entries (one per mission) of 0x78 bytes; each entry is
6 leaderboard rows of 0x14 bytes. The tables are numbered by **kind**:

| Kind | Offset | |
|------|--------|-|
| 0 | 0x0000 | |
| 2 | 0x0E88 | |
| 1 | 0x1D10 | |

`Data\LeaderBoard.dat` is exactly one such block of 0x2B98 bytes (the
default leaderboards).

### Score thresholds (`Data\Results.dat`)

| Name | Type | Meaning |
|------|------|---------|
| lowerThresholds | 31 × u32 | per mission; file offset 0x00 |
| (gap) | u32 | file offset 0x7C; not used |
| upperThresholds | 31 × u32 | per mission; file offset 0x80 (see Q-207) |
| leaderboardFile | pointer | the loaded `Data\LeaderBoard.dat`, or 0 |

The two tables sit 0x80 bytes apart in memory, so the file (0xF8 bytes) is
copied over both in one piece: the word at file offset 0x7C lands in the
gap, and `upperThresholds[30]` is not in the file and stays 0.

### Text lookups

The front-end text (see [../formats/text.md](../formats/text.md)) is held
in three globals set by the text loader: `textCount` (u32), `textOffsets`
(u32 per string) and `textBase`. **"Text n"** below means: if `n` is below
`textCount` (unsigned), the string at `textBase + textOffsets[n]`;
otherwise the empty string. The count is read again for every lookup.

### Memory card globals

| Name | Type | Meaning |
|------|------|---------|
| saveDialog | pointer | the save dialog object, or 0 |
| ejectFlag | u8 | set to 1 by `MemoryCard_Callback` when the card is removed |
| cardState | u8 | written by `MemoryCard_SetState` |
| dialogFinished | u8 | 1 once a dialog run has ended; blocks new requests |
| dialogRunning | u8 | 1 while a dialog runs |
| flag18224 | u8 | cleared by `MemoryCard_Init`; meaning unknown |
| pendingKind | s32 | 0: nothing pending; 6, 7 or 8: the kind of the last request (`MemoryCard_Request`) |
| result | s32 | a result code other code writes; 7, 8 and 9 are tested here |
| resultTimer | f32 | seconds since the request |
| promptChoice | u8 | 0 or 1, toggled by `MemoryCard_PromptInput` |
| promptCursor | s32 | 0, 1 or 2 in a three-way prompt |
| saveTitle | 16 bytes | text, empty after init (argument 0 of the dialog requests) |
| saveSubject | 16 bytes | text, empty after init |
| saveArgA, saveArgB, saveKind | 3 × s32 | 0 after init; passed to the dialog |
| requestMode | s32 | the last mode given to `MemoryCard_Request`; 7 after a dialog finishes |
| callbackId | s32 | the platform callback for card insert/eject |
| bgImage, bgImageSize | ptr, u32 | `data\memorycard\OS_MemoryCardBG.png` |
| iconImage, iconImageSize | ptr, u32 | `data\memorycard\OS_MemoryCardIcon_USA.png` |
| ghostImage, ghostImageSize | ptr, u32 | `data\memorycard\OS_MemoryCardIcon_ghost_USA.png` |
| emptyImage, emptyImageSize | ptr, u32 | `data\memorycard\OS_MemoryCardIcon_empty_USA.png` |
| cardIconTexture | pointer | `Data\MemoryCard\MemCardIcon.pspptx` |
| cardIconSprite | pointer | a 0x3C-byte sprite showing it |
| frameSeconds | f32 | the frame time in seconds (a field of a global timing record, owned elsewhere) |
| inputPressed | bytes | the pad's "pressed this frame" bytes (owned by the input page); bit 0 of bytes 0, 1 and 4 is read |
| promptMoveSound | s32 | sound number (owned elsewhere) |

Text buffers (static, written by `Text_ToUtf8` and `Lib_Sprintf?`):

| Name | Size | Use |
|------|------|-----|
| scratch | 0x81 | formatting area |
| dialogTitle | 0x40 | save title |
| dialogSubtitle | 0x40 | second line |
| dialogDetails | 0x80 | details text |
| dialogName | (to the end of the block) | save name |

## Functions

### LightSets_Load (path) -> file

Original: func_0884F584

- **Description:** loads a `lights.plt` file and points the light slots at
  the light sets inside it.
- **Inputs:** `path`, the full file name.
- **Output:** the loaded file (address), or 0.
- **Reads / changes:** writes `lightSlots` (and beyond, see the quirk).
- **Behaviour:**
  1. Load the file with `Data_LoadFile?(path, none, 0)`. If that gives 0,
     return 0.
  2. Read the count (u32 at offset 0) once.
  3. **[exact]** For each index `i` from 0 while `i` is below the count
     (unsigned): the light set `i` is at file offset 0x10 + 0x84 × `i`. Store
     its address in slot 4 if `i` is 0, otherwise in slot `i`
     **[quirk Q-200]**. Slots are counted from `lightSlots`; there is no
     limit, so `i` = 6 writes `currentLightSlot` and `i` = 7 writes
     `lightFile`.
  4. Return the file.

### LightSets_Setup (folder)

Original: func_0884F5F4

- **Description:** resets the light slots and loads the level's light sets.
- **Inputs:** `folder`, text ending with the level's folder separator.
- **Reads / changes:** `lightSlots`, `lightFile`.
- **Behaviour:**
  1. Set the 6 slots to 0.
  2. Copy `folder` into a 256-byte local buffer and append `lights.plt`.
  3. Set slot 0 to the built-in default light set.
  4. Call `LightSets_Load` with the buffer and store its result in
     `lightFile`.

### LightSets_Forget ()

Original: func_0884F674

- **Description:** sets `lightFile` to 0. The file is not freed here and
  the slots keep pointing into it.

### LightSets_ApplyDefault ()

Original: func_0884F680

- **Behaviour:**
  1. Call `Lighting_Apply?(slot 0, 0)`.
  2. Set `currentLightSlot` to 0.

### LightSets_Select (slot)

Original: func_0884F6AC

- **Inputs:** `slot`, s32.
- **Behaviour:**
  1. If `slot` equals `currentLightSlot`, do nothing.
  2. Read slot `slot` (no range check). If it is 0, do nothing.
  3. Otherwise call `Lighting_Apply?(that light set, 0)` and set
     `currentLightSlot` to `slot`.

### TrafficLight_SetPhase (group, phase)

Original: func_0884F708

- **Description:** makes `phase` the group's current phase and switches
  every lamp to match its signal.
- **Inputs:** `group`, a traffic light group; `phase`, u8.
- **Reads / changes:** the group's `phase`; the lit bit of every lamp
  object.
- **Behaviour:**
  1. Set the group's `phase` to `phase`.
  2. For each lamp triple index from 0 while it is below `lampCount`
     (re-read on every pass): read the signal of phase number `phase`
     (re-read from the group), then set or clear the lit bit of the
     triple's first, second and third object, in that order, as given by
     the signal table above. Each change reads the object's word at 0x8C,
     sets or clears bit 16 and writes it back; the other bits are kept.

### TrafficLight_Free (group)

Original: func_0884F8D8

- **Behaviour:**
  1. Free the lamp table with `Heap_Free` (on the group's `lamps` field).
  2. Set `lamps` to 0 and `lampCount` to 0.

### TrafficLight_Reset (group)

Original: func_0884F908

- **Behaviour:**
  1. Set `phase` to 0 and `timer` to 0.
  2. Call `TrafficLight_SetPhase(group, phase)` (that is, 0).

### TrafficLight_Advance (group, elapsed)

Original: func_0884F92C

- **Description:** adds elapsed time and moves to the next phase when the
  current one is over.
- **Inputs:** `group`; `elapsed`, u32 milliseconds.
- **Behaviour:** **[exact]**
  1. Add `elapsed` to `timer` (u32, wrapping) and store it. If the new
     value is below the old one (unsigned; the sum wrapped), print
     `Traffic Light Timer loop error!` with `Lib_Printf` and continue.
  2. Let `duration` be the duration of the current phase. If `timer` is
     below `duration` (unsigned), stop.
  3. Subtract `duration` from `timer`. Set `phase` to `phase` + 1 (u8). If
     it now equals `phaseCount`, set it to 0.
  4. Call `TrafficLight_SetPhase(group, phase)`.

  At most one phase change happens per call, however large `elapsed` is
  **[quirk Q-202]**.

### Junction_Free (junction)

Original: func_0884F9C4

- **Behaviour:**
  1. If `groups` is not 0: call `TrafficLight_Free` on each group, index 0
     while below `groupCount` (re-read every pass); then free the group
     table with `Heap_Free` and set `groups` to 0.
  2. Set `groupCount` to 0 (also when `groups` was 0).
  3. Call `Timer_Destroy?` on the junction (does nothing).

### Junction_Reset (junction)

Original: func_0884FA48

- **Behaviour:**
  1. Call `TrafficLight_Reset` on each group, index 0 while below
     `groupCount` (re-read every pass).
  2. Call `Timer_Reset?` on the junction's stopwatch.

### Junction_Update (junction)

Original: func_0884FAB4

- **Description:** advances every light group by the time since the last
  update. It does not look at `running`.
- **Behaviour:** **[exact]**
  1. Call `Timer_Update?` on the stopwatch, then `now` =
     `Timer_ElapsedMs?` (which updates it again).
  2. For each group, index 0 while below `groupCount` (re-read):
     `TrafficLight_Advance(group, now − lastTime)` (u32 difference).
  3. Set `lastTime` to `now`.

### Junction_Start (junction)

Original: func_0884FB40

- **Behaviour:**
  1. `Junction_Reset(junction)`.
  2. Set `lastTime` to `Timer_ElapsedMs?` of the stopwatch.
  3. Set `running` to 1.

### Junction_Stop (junction)

Original: func_0884FB78

- **Behaviour:** set `running` to 0.

### Junctions_Init (list)

Original: func_0884FB80

- **Behaviour:** set the list's pointer and count to 0.

### Junctions_Free (list)

Original: func_0884FB8C

- **Behaviour:**
  1. If the pointer is not 0: call `Junction_Free` on each junction (index
     0 while below the count, re-read; junctions are 0x1C bytes apart), then
     free the junction array with `Heap_Free` on the list's pointer field.
  2. Set the pointer and the count to 0.

### Junctions_UpdateAll (list)

Original: func_0884FC08

- **Behaviour:** call `Junction_Update` on each junction, index 0 while
  below the count (re-read every pass).

### Junctions_StartAll (list)

Original: func_0884FC6C

- **Behaviour:** call `Junction_Start` on each junction, in order (count
  re-read every pass).

### Junctions_StopAll (list)

Original: func_0884FCD0

- **Behaviour:** call `Junction_Stop` on each junction, in order (count
  re-read every pass).

### LanguageFlag_FromLanguage (language) -> flag

Original: func_0884FD30

- **Inputs:** `language`, s32.
- **Output:** 0 if `language` is 0, otherwise −1.

### Session_Init ()

Original: func_0884FD4C

- **Description:** creates the saved and working session buffers, clears
  the leaderboard tables and thresholds, and sets `languageFlag`.
- **Behaviour:** **[exact]** in this order:
  1. Set `savedSize` to 0x2EE8. Allocate `savedBuffer` with
     `Heap_Alloc(4, 0x2EE8)` (no check for failure). Set `savedSession` to
     it and `savedTables` to it + 0x350.
  2. `LeaderTables_Init(savedTables)`.
  3. `Results_Init()`.
  4. Set `workSize` to 0x2EE8. Allocate `workBuffer` the same way and set
     `workSession` and `workTables` (+ 0x350).
  5. `LeaderTables_Init(workTables)`.
  6. `Session_Reset?(savedSession)`, then set its byte 0x00 to 1.
  7. `Session_Reset?(workSession)`, then set its byte 0x00 to 1.
  8. Set `languageFlag` to `LanguageFlag_FromLanguage(System_GetLanguage?())`
     **[quirk Q-210]**.
  9. Set `sessionFlagX` to 0.

### Session_Free ()

Original: func_0884FE30

- **Behaviour:** `Heap_Free` on `savedBuffer`, then on `workBuffer` (each
  becomes 0). The other pointers into them are not cleared.

### GameSettings_SetDefaults ()

Original: func_0884FE5C

- **Behaviour:** in this order:
  1. `attractMode` = 0, `settingB` = 0, `gameMode` = 0, `settingC` = 1.
  2. `missionValue` = byte 0x0A of mission table entry
     `workSession.currentMission` (no range check).
  3. `settingD` = 0, `startVehicle` = 0, `settingE` = 0.
  4. `generateTraffic` = 1; `settingF`–`settingI` = 0.
  5. `deleteParameter` = 0.
  6. Clear the 28-byte `settingsBlock` with `Lib_MemSet`.

### Mission_RefreshValue ()

Original: func_0884FF20

- **Behaviour:** set `missionValue` to byte 0x0A of mission table entry
  `workSession.currentMission` (no range check).

### GameData_Load (name)

Original: func_0884FF54

- **Description:** reads the game settings from `Data\GameData.inp`.
- **Inputs:** `name`, the file name (`Game_Run` passes
  `Data\GameData.inp`).
- **Reads / changes:** `attractMode`, `gameMode`, `startVehicle`,
  `generateTraffic`, and through `Mission_SelectByName` the current mission
  and `missionValue`.
- **Behaviour:**
  1. `tree` = `Inp_Load?(name)`. If 0, return.
  2. `group` = `Inp_FindGroup?(tree, "GameData")`. If 0, return. Take the
     group's first pair; if there is none, return.
  3. For each pair, in list order, compare its key (case-insensitive) with
     these names in this order and act on the first that matches:
     1. `Mission_Directory`: `Mission_SelectByName(value)`.
     2. `Generate_Traffic`: `generateTraffic` = 1 if the value is
        case-insensitive equal to `true`, else 0.
     3. `Attract_Mode`: `attractMode` = the same test.
     4. `Game_Mode`: `gameMode` = `Lib_Atoi?(value)`.
     5. `StartVehicle`: `startVehicle` = `Lib_Atoi?(value)`.
     6. `Cheat`: nothing **[quirk Q-204]**.
     Any other key is ignored.
  4. The tree is not freed **[quirk Q-203]**.

With the shipped file, `Mission_Directory = FreeWay` matches no mission
name, so it changes nothing **[quirk Q-204]**.

### Missions_Load (name)

Original: func_08850128

- **Inputs:** `name` (`Game_Run` passes `Data\Missions.inp`).
- **Behaviour:**
  1. Set `inMissions` (byte 0x04) of all 31 mission table entries to 0.
  2. Load the tree and find group `Missions` as in `GameData_Load` (stop if
     the tree, the group or its first pair is missing).
  3. For each pair in order:
     1. Key case-insensitive equal to `Mission`: `i` =
        `Mission_FindIndex(value)`; if `i` ≥ 0, set entry `i`'s `inMissions`
        to 1.
     2. Otherwise, key equal to `DefaultMission`: `i` =
        `Mission_FindIndex(value)`; if `i` ≥ 0 and `workSession` is not 0,
        set `workSession.currentMission` to `i` and call
        `Mission_RefreshValue`.
     Other keys are ignored.
  4. The tree is not freed **[quirk Q-203]**.

### Race_Load (name)

Original: func_08850268

- **Inputs:** `name` (`Game_Run` passes `Data\Race.inp`).
- **Behaviour:**
  1. Set `isRoute` (byte 0x05) of all 31 entries to 0.
  2. Load the tree and find group `Routes` (stop as above).
  3. For each pair whose key is case-insensitive equal to `Route`: `i` =
     `Mission_FindIndex(value)`; if `i` ≥ 0, set entry `i`'s `isRoute` to 1.
  4. The tree is not freed **[quirk Q-203]**.

### Session_SavedIsFresh () -> 0 or 1

Original: func_08850348

- **Output:** 1 if the s32 at offset 0x04 of `savedSession` is 7, else 0.

### Session_SetFlag0 (value)

Original: func_08850374

- **Behaviour:** write the low 8 bits of `value` to byte 0x00 of
  `workSession`.

### Session_SaveWorking ()

Original: func_08850388

- **Behaviour:** copy 0x350 bytes from `workSession` to `savedSession`
  (`Lib_MemCopy`).

### Session_RestoreSaved ()

Original: func_088503B4

- **Behaviour:** copy 0x350 bytes from `savedSession` to `workSession`.

### LeaderTables_SaveWorking ()

Original: func_088503E0

- **Behaviour:** `LeaderTables_Merge(savedTables, workTables)`.

### LeaderTables_RestoreSaved ()

Original: func_08850408

- **Behaviour:** `LeaderTables_Merge(workTables, savedTables)`.

### Session_ResetWorking ()

Original: func_08850430

- **Behaviour:** `Session_Reset?(workSession)`.

### Session_OptionsChanged () -> 0 or 1

Original: func_08850450

- **Output:** 1 if `Session_OptionsDiffer?(workSession, savedSession)` is
  non-zero, else 0.

### LanguageFlag_Get () -> flag

Original: func_0885048C

- **Output:** `languageFlag`.

### Rank_TextId (rank) -> text id

Original: func_08850498

- **Inputs:** `rank`, u32.
- **Output:** s32: rank 0 → 0x4F, 1 → 0x46, 2 → 0x1B, 3 → 0x05, 4 → 0x1E,
  5 → 0x08; any other value (unsigned 6 or more) → −1.

### Mission_SelectByAreaNumber (area, number)

Original: func_0885050C

- **Description:** makes the mission with this area and number the current
  one.
- **Inputs:** `area`, s32 (no range check); `number`, s32 counted from 0.
- **Behaviour:**
  1. Build the name: area `area`'s name, then `number` + 1 formatted with
     `%02d` (into a small local buffer).
  2. For each mission table index 0–30: if the built name is
     case-insensitive equal to the entry's name, set
     `workSession.currentMission` to the index and stop.
  3. If none matches, nothing changes. `missionValue` is not updated.

### Mission_GetAreaAndNumber (mission, areaOut, numberOut)

Original: func_088505D0

- **Inputs:** `mission`, s32 index (no range check); two s32 outputs.
- **Behaviour:** **[exact]**
  1. For each area 0–4, and for `n` from 1 while `n` is below that area's
     mission count + 1 (signed): build the area name followed by `n` in
     `%02d`; if it is case-insensitive equal to the mission's name, write
     the area to `areaOut` and `n − 1` to `numberOut` and return.
  2. If nothing matches (for example `Elite01`), the outputs are not
     written.

### Mission_FindIndex (name) -> index

Original: func_08850724

- **Output:** the first mission table index 0–30 whose name is
  case-insensitive equal to `name`, or −1.

### Mission_IndexOfAreaNumber (area, number) -> index

Original: func_08850798

- **Output:** builds the name as in `Mission_SelectByAreaNumber` and
  returns the first matching index, or **0** when there is none
  **[quirk Q-205]**.

### Mission_SelectByName (name)

Original: func_08850860

- **Behaviour:** find the first index 0–30 whose name is case-insensitive
  equal to `name`. If found, set `workSession.currentMission` to it and
  `missionValue` to its byte 0x0A. Otherwise nothing changes.

### Mission_CurrentName () -> name

Original: func_088508E4

- **Output:** the name of mission table entry
  `workSession.currentMission` (no range check).

### Session_AreaBits () -> bits

Original: func_08850910

- **Output:** the sum of 2^`i` for each area `i` 0–4 whose bit `i` is set
  in the u32 at offset 0x304 of `workSession`; that is, that word's low 5
  bits.

### Area_FindIndex (name) -> area

Original: func_0885098C

- **Output:** the first area 0–4 whose name is case-insensitive equal to
  `name`, or −1.

### Leaderboard_Load ()

Original: func_08850A00

- **Behaviour:** `LeaderboardFile_Load(savedTables)`.

### Leaderboard_Unload ()

Original: func_08850A20

- **Behaviour:** `LeaderboardFile_Free(savedTables)`.

### Session_CompletionPercent () -> percent

Original: func_08850A40

- **Description:** the completion percentage shown in the save details.
- **Output:** u32.
- **Behaviour:** **[exact]**
  1. `points` = 0.
  2. For each area 0–4 and each number 0–5 (30 slots, area outer):
     `g` = `Session_GetMissionGrade?(workSession, area, number, 0, 0, 0)`
     as a signed byte. Add 1 if `g` is 1, 2 if `g` is 2, 3 if `g` is 3;
     nothing for any other value.
  3. For each of the 31 per-mission records at offset 0x180 of
     `workSession`: add 1 if its byte 0x05 is 0 **and** its byte 0x04 is 0.
  4. Return `points × 100 / 105`, an unsigned 32-bit division rounding
     down.

### LeaderTables_Init (tables)

Original: func_08850B70

- **Behaviour:** call `LeaderTable_Init?` on the 31 entries of the kind 0
  table, then the 31 of the kind 1 table (offset 0x1D10), then the 31 of
  the kind 2 table (offset 0xE88), each in index order.

### Results_Init ()

Original: func_08850C04

- **Behaviour:**
  1. Clear `lowerThresholds` and `upperThresholds` (0x7C bytes each).
  2. `Results_Load()`.
  3. Set `leaderboardFile` to 0.

### LeaderTables_Kind0 (tables, index) -> entry

Original: func_08850C50

- **Output:** `tables` + 0x78 × (`index` as u8).

### LeaderTables_Kind2 (tables, index) -> entry

Original: func_08850C68

- **Output:** `tables` + 0xE88 + 0x78 × (`index` as u8).

### LeaderTables_Kind1 (tables, index) -> entry

Original: func_08850C84

- **Output:** `tables` + 0x1D10 + 0x78 × (`index` as u8).

### LeaderTables_Get (tables, kind, index) -> entry

Original: func_08850CA0

- **Inputs:** `kind` and `index` are used as u8.
- **Output:** kind 0 → `LeaderTables_Kind0`, 1 → `LeaderTables_Kind1`, 2 →
  `LeaderTables_Kind2` (each with `tables`, `index`); any other kind → 0.

### LeaderTables_Merge (dest, source)

Original: func_08850D2C

- **Behaviour:** **[exact]** in this order:
  1. For each index 0–30: `LeaderTable_Merge?(dest kind-0 entry, 0, source
     kind-0 entry)`.
  2. For each index 0–30: the same with the kind 1 entries and kind 1.
  3. For each index 0–30: the same with the kind 2 entries and kind 2.

### LeaderboardFile_CopyTo (dest)

Original: func_08850E08

- **Behaviour:** if `leaderboardFile` is not 0, copy 0x2B98 bytes from it to
  `dest`.

### LeaderboardFile_Load (unused)

Original: func_08850E34

- **Behaviour:** set `leaderboardFile` to
  `Data_LoadFile?("Data\LeaderBoard.dat", none, 1)`. The argument is not
  used. An earlier file is not freed.

### LeaderboardFile_Free (unused)

Original: func_08850E64

- **Behaviour:** `Heap_Free` on `leaderboardFile` (it becomes 0).

### Results_Load ()

Original: func_08850E84

- **Behaviour:**
  1. `file` = `Data_LoadFile?("Data\Results.dat", none, 1)`. If 0, return.
  2. Copy 0xF8 bytes from it to `lowerThresholds` (running on into the gap
     and `upperThresholds`, see the data section) **[quirk Q-207]**.
  3. The file is not freed **[quirk Q-203]**.

### Results_Grade (score, mission) -> 1, 2 or 3

Original: func_08850ECC

- **Inputs:** `score`, u32; `mission`, used as u8.
- **Output:** 1 if `score` < `lowerThresholds[mission]`; otherwise 2 if
  `score` < `upperThresholds[mission]`; otherwise 3 (unsigned
  comparisons). See Q-207.

### MemoryCard_StartLoad (title, subject, kind, argA, argB, mode)

Original: func_08850F20

- **Description:** starts the save dialog without a description (used for
  request modes 3–5).
- **Behaviour:**
  1. `SaveDialog_Start?(saveDialog, mode, title, kind, argA, argB)`.
     `subject` is not used.
  2. Set `dialogFinished` to 0 and `dialogRunning` to 1.

### MemoryCard_StartSave (title, subject, kind, argA, argB, mode)

Original: func_08850F68

- **Description:** builds the save's title, subtitle, details and name
  texts, passes them and the images to the dialog, and starts it (request
  modes 0–2).
- **Inputs:** `title`, `subject` (text); `kind`, u32; `argA`, `argB`;
  `mode`.
- **Behaviour:** **[exact]** in this order:
  1. `Text_ToUtf8(dialogTitle, text 0x41)`.
  2. If `kind` < 5 (unsigned), the **progress** form:
     1. `Text_ToUtf8(dialogName, text 0x12)`.
     2. `Lib_Sprintf?(scratch, "%s: %s", text 0x40, subject)`;
        `Text_ToUtf8(dialogSubtitle, scratch)`.
     3. Fetch text 0x42; `id` = `Rank_TextId(workSession byte 0x11)`;
        fetch text `id` (unsigned test, so −1 gives the empty string);
        fetch text 0x51; `p` = `Session_CompletionPercent()`.
     4. `Lib_Sprintf?(scratch, "%s: %s\n\r%s: %d%%", text 0x42, text id,
        text 0x51, p)`; `Text_ToUtf8(dialogDetails, scratch)`.
     5. `SaveDialog_SetText?(saveDialog, dialogTitle, dialogSubtitle,
        dialogDetails, iconImage, iconImageSize, 0, 0, bgImage,
        bgImageSize, 0, 0, emptyImage, emptyImageSize, dialogName)`.
  3. Otherwise the **mission** form:
     1. `Text_ToUtf8(dialogName, text 0x11)`.
     2. `Lib_Sprintf?(scratch, "%s: %s", text 0x17, subject)`;
        `Text_ToUtf8(dialogSubtitle, scratch)`.
     3. `Mission_GetAreaAndNumber(workSession.currentMission, area,
        number)` with two local variables that are **not initialised**.
     4. If `area` < 5 (unsigned): `Lib_Sprintf?(scratch, "%s\n\r%s %d",
        area name text (table above), text 0x45, number + 1)`. Otherwise
        `scratch` keeps the subtitle text **[quirk Q-208]**.
     5. `Text_ToUtf8(dialogDetails, scratch)`.
     6. `SaveDialog_SetText?` as in the progress form, but with
        `ghostImage`, `ghostImageSize` in place of the icon.
  4. `SaveDialog_Start?(saveDialog, mode, title, kind, argA, argB)` (the
     dialog pointer read again).
  5. Set `dialogFinished` to 0 and `dialogRunning` to 1.

### MemoryCard_StartDelete ()

Original: func_0885161C

- **Behaviour:**
  1. `SaveDialog_Start?(saveDialog, 6, "", deleteParameter, 0, 0)`.
  2. Set `dialogFinished` to 0 and `dialogRunning` to 1.

### Text_ToUtf8 (dest, source)

Original: func_0885166C

- **Description:** converts 8-bit (Latin-1) text to UTF-8 for the save
  dialog.
- **Behaviour:** **[exact]**
  1. `n` = `Lib_StrLength(source)`; if `n` > 128 (signed), use 128.
  2. For each of the first `n` bytes `c` of `source`: if `c` < 0x80, write
     it; otherwise write 0xC0 + (`c` >> 6) and then 0x80 + (`c` & 0x3F).
  3. Write a terminating 0. The output can be up to 257 bytes
     **[quirk Q-209]**.

### MemoryCard_Init ()

Original: func_08851730

- **Behaviour:** in this order:
  1. If `saveDialog` is 0: `lang` = `System_GetLanguage?()`; allocate 0x650
     bytes with `Heap_Alloc(4, …)`; if that worked, call
     `SaveDialog_Construct?(it, "UCUS98640", 5, lang)`. Set `saveDialog` to
     the allocation (0 if it failed).
  2. Set `ejectFlag`, `cardState`, `dialogRunning`, `dialogFinished`,
     `flag18224` to 0; `pendingKind` and `result` to 0; `promptChoice` to
     0; `promptCursor` to 0.
  3. Make `saveTitle` and `saveSubject` empty strings; set `saveArgA`,
     `saveArgB`, `saveKind` to 0 and `resultTimer` to 0.0.
  4. Load, each with `Data_LoadFile?(name, address of the size global, 0)`:
     the background image, the icon, the ghost icon and the empty icon (in
     that order; names in the data table).
  5. Platform part (PSP only; the PC engine watches card presence its own
     way): create a callback named `CallbackEvent` running
     `MemoryCard_Callback`, store it in `callbackId`, and register it with
     the memory card device `fatms0:` for insert/eject notifications.
  6. `cardIconTexture` = `Texture_Load?("Data\MemoryCard\MemCardIcon.pspptx", 0)`.
  7. `cardIconSprite` = `Heap_Alloc(16, 0x3C)`; `Sprite_Init?(it)`; set its
     byte 0x11 to 1 and its s32 at 0x04 to −1 (reading the global again
     each time); `Sprite_Setup?(it, 0, 2, 10, 0, 0x00FFFFFF)`;
     `Sprite_SetTexture?(it, cardIconTexture)`.

### MemoryCard_Shutdown ()

Original: func_08851984

- **Behaviour:**
  1. Platform part: unregister `callbackId` from `fatms0:` and delete the
     callback.
  2. If `saveDialog` is not 0: `SaveDialog_Destroy?(saveDialog, 3)` (frees
     it). `saveDialog` is left unchanged **[quirk Q-212]**.
  3. Set `iconImage`, `ghostImage`, `bgImage`, `emptyImage` and
     `cardIconTexture` to 0 without freeing them.
  4. `Sprite_Destroy?(cardIconSprite)`, then `Heap_Free` on a local copy of
     the pointer; `cardIconSprite` itself keeps its value.

### MemoryCard_UpdateResult ()

Original: func_08851A34

- **Description:** once per frame, ends the result message of a request
  with a sound.
- **Behaviour:** **[exact]**
  1. If `pendingKind` is 0, return.
  2. `resultTimer` = `frameSeconds` + `resultTimer` (f32).
  3. If `result` is 8, `resultTimer` is not below 1.0, and bit 0 of
     `inputPressed[4]` is set: play the close sound (below), set
     `pendingKind` to 0 and `resultTimer` to 0.0.
  4. If `result` (read again) is 7 and `resultTimer` is not below 4.0:
     play the close sound, set `pendingKind` to 0 and `resultTimer` to 0.0.

  The close sound: if the current state is S10, `Sfx_Play?(3, …)`; then,
  if the current state (read again) is one of the in-game states,
  `Sfx_Play?(1, …)`.

### MemoryCard_Callback (count, event, data) -> 0

Original: func_08851C14

- **Behaviour:** if `event` is 2 (card removed), set `ejectFlag` to 1.
  Return 0. (Platform callback; on PC the engine calls it when the save
  medium goes away, if ever.)

### MemoryCard_Request (mode) -> status

Original: func_08851C34

- **Description:** starts a dialog request, or polls the running one.
- **Inputs:** `mode`, u32 0–6.
- **Output:** 6 while nothing finished (busy or nothing to do); the
  dialog's status when it has just finished.
- **Behaviour:**
  1. Set `requestMode` to `mode`.
  2. If `dialogRunning` is set: `s` = `SaveDialog_Update?(saveDialog)`. If
     `s` is 6, return 6. Otherwise set `dialogRunning` to 0,
     `dialogFinished` to 1, `requestMode` to 7; call
     `SaveDialog_Finish?()`; print `SaveLoad complete` (newline) with
     `Lib_Printf`; return `s`.
  3. If `dialogFinished` is set, or `mode` is 7 or more (unsigned), return 6.
  4. Mode 0, 1 or 2: `MemoryCard_StartSave(saveTitle, saveSubject,
     saveKind, saveArgA, saveArgB, mode)`; then `pendingKind` = 6.
     Mode 3, 4 or 5: `MemoryCard_StartLoad` with the same arguments;
     `pendingKind` = 7. Mode 6: `MemoryCard_StartDelete()`; `pendingKind`
     = 8. In each case then set `result` to 0 and `resultTimer` to 0.0.
  5. Return 6.

### MemoryCard_IsInserted () -> 0 or 1

Original: func_08851DCC

- **Output:** `MemoryStick_Inserted?()`.

### MemoryCard_SetState (state)

Original: func_08851DEC

- **Inputs:** `state`, used as u8.
- **Behaviour:** if `state` is 1, clear `ejectFlag`. Set `cardState` to
  `state`.

### MemoryCard_PromptInput () -> choice

Original: func_08851E10

- **Description:** handles the pad for the yes/no (or three-way) prompt
  around memory card operations.
- **Output:** s8: −1 while undecided; 0 or 1 when confirmed.
- **Behaviour:**
  1. If bit 0 of `inputPressed[4]` is set (confirm):
     1. `c` = `promptChoice`; set `result` to 0.
     2. If `c` or `promptCursor` is non-zero: if the current state is S10,
        `Sfx_Play?(3, …)`; if it is an in-game state, `Sfx_Play?(2, …)`.
        Otherwise: S10 → `Sfx_Play?(3, …)`; in-game → `Sfx_Play?(1, …)`.
     3. Set `promptChoice` to 0. Return 1 if `promptCursor` is non-zero,
        else `c`.
  2. Else, if bit 0 of `inputPressed[0]` or of `inputPressed[1]` is set
     (move):
     1. If the current state is S10, `Sfx_Play?(2, …)`; if it is an in-game
        state, `Sfx_Play?(promptMoveSound, …)`.
     2. Toggle `promptChoice` (1 if it was 0, else 0).
     3. If `result` is 9: add 1 to `promptCursor` if bit 0 of
        `inputPressed[1]` is set, then subtract 1 if bit 0 of
        `inputPressed[0]` is set; if it is then negative set it to 2; if it
        is 3 or more set it to 0.
  3. Return −1.

## Quirks

- **Q-200 (`LightSets_Load`).** Light set 0 of `lights.plt` is stored in
  slot 4, not slot 0 (slot 0 keeps the built-in default); sets 1–5 go to
  slots 1–5, so a file with 5 or more sets overwrites set 0 in slot 4 with
  set 4. There is no limit: a 7th set overwrites `currentLightSlot` and an
  8th `lightFile` (the latter is then overwritten again by
  `LightSets_Setup`).
- **Q-202 (`TrafficLight_Advance`).** Only one phase change per call; when
  more time has passed than the phase lasts, the rest carries over in
  `timer` and the next phase may end on the very next update. A wrapped
  timer only prints a message.
- **Q-203 (`GameData_Load`, `Missions_Load`, `Race_Load`,
  `Results_Load`).** The loaded `.inp` trees and the `Results.dat` file are
  never freed. They stay allocated for the whole run, which shapes the
  heap (the engine allocates and keeps them the same way).
- **Q-204 (`GameData_Load`).** The `Cheat` key is recognised but does
  nothing. The shipped `Mission_Directory = FreeWay` names no mission, so
  it has no effect.
- **Q-205 (`Mission_IndexOfAreaNumber`).** A name that matches no mission
  gives index 0 (`Freeway01`) instead of −1.
- **Q-207 (`Results_Load`, `Results_Grade`).** The two threshold tables are
  read as one block; `upperThresholds[30]` (`Elite01`) is not in the file
  and is 0. In the shipped `Results.dat` every upper threshold is below
  its lower threshold, so `Results_Grade` returns only 1 or 3, never 2.
- **Q-208 (`MemoryCard_StartSave`).** In the mission form the area and
  number are read from uninitialised locals when the current mission is in
  no area (`Elite01`): the details then repeat the subtitle text, or (if
  the stale value happens to be below 5) show an arbitrary area. The
  engine treats the locals as starting at 5 (details = subtitle).
- **Q-209 (`Text_ToUtf8`).** Up to 128 input bytes can become 256 output
  bytes plus the terminator, more than the 0x40-byte title and subtitle
  buffers hold. Shipped texts are short enough; the engine must not
  overrun (cap at the buffer).
- **Q-210 (`Session_Init`).** `languageFlag` is 0 only for an English
  system language and −1 for every other language; the text loader uses it
  as an index into its one-entry language suffix table (`US`), see the
  text page.
- **Q-212 (`MemoryCard_Shutdown`).** The dialog and the icon sprite are
  freed but their pointers are left set; the four images and the icon
  texture are only forgotten, not freed. It runs at shutdown, so nothing
  uses them afterwards.

## Open questions

- Which byte of the input record is which button (`inputPressed[0]`,
  `[1]`, `[4]`): presumably up, down and confirm.
- The meaning of `missionValue` (mission byte 0x0A, values 0–5) and of
  bytes 0x06–0x09 and 0x0B of the mission table.
- Whether the lamp bit 0x10000 means "lit" or "hidden"; the signal order
  (red, red+amber, amber, green) is inferred.
- How many light sets the shipped `lights.plt` files hold (Q-200 matters
  from 5).
- Where `result` (7, 8, 9) and `saveKind`, `saveArgA`, `saveArgB` are set;
  what the dialog modes 0–6 mean to the save utility wrapper.
- The highest possible `Session_CompletionPercent`: 30 grade slots give up
  to 90 points and the per-mission records up to 31, so more than 105
  points (over 100%) may be possible.
- The provisional names (`Data_LoadFile?`, `Inp_Load?`, `Inp_FindGroup?`,
  `Lighting_Apply?`, `Timer_*?`, `Session_Reset?`,
  `Session_OptionsDiffer?`, `Session_GetMissionGrade?`,
  `LeaderTable_Init?`, `LeaderTable_Merge?`, `System_GetLanguage?`,
  `Lib_Sprintf?`, `Lib_Atoi?`, `SaveDialog_*?`, `MemoryStick_Inserted?`,
  `Texture_Load?`, `Sprite_*?`, `Sfx_Play?`) belong to pages not written
  yet.

## Derived from

The functions named on each entry; the static tables in the executable
(mission table, area names and counts, key and file name strings, the
dialog's jump table of request modes, the language mapping of
`System_GetLanguage?`); the shipped `Data\GameData.inp`, `Missions.inp`
and `Race.inp` (read with `tools/inp2txt.py`), `Data\Results.dat` (62
u32 values, compared in Python) and the size of `Data\LeaderBoard.dat`
(0x2B98 bytes). The text loader was read only to see how `languageFlag`
and the text globals are used.
