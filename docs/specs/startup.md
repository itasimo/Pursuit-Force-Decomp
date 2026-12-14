# Startup, shutdown and the services around the frame

The subsystems `Game_Run` ([game-loop.md](game-loop.md)) starts before
the first frame and stops after the last one, plus the small services the
states call every frame. This page covers:

- system start-up and shut-down (`Sys_Startup`, `Sys_Shutdown`), the game
  data set-up (`SharedData_Load`, `SharedData_Unload`) and the splash screen;
- the per-frame helpers every state calls at the start and end of its frame
  (`Frame_Start`, `Frame_Present`): frame timing, the full-screen fade and
  input;
- the generic resource loaders (`Res_LoadFile` and the texture, model,
  table and collision loaders built on it), the five fonts, the localised
  text tables and the full-motion movies;
- the input action table (bindings, edge detection, key repeat) and the
  controller-diagram data of the options screen;
- the shared UI textures (controller pictures, the arrow) and two drawing
  helpers;
- the score meter with its event messages (probably the game's "Justice"
  meter) and the slow motion it triggers;
- a pool of effects attached to objects.

One entry per original function. Calls to functions whose entries live on
other pages use their names; a name ending in `?` is provisional until its
own entry is written.

### Names given here to `Game_Run`'s provisional calls

| Provisional name in game-loop.md | Function on this page |
|---|---|
| `Args_Init?` | `Sys_Startup` (it ignores the arguments) |
| `Startup_FillRecord?` | `Splash_Show` (it ignores the record) |
| `Startup_A?` | `SharedData_Load` |
| `Startup_C?` | `Controls_Init` |
| `Startup_D?` | `Input_Reset` |
| `Channel_Init?` (0 to 4) | `Font_Load` |
| `Startup_E?` | `Ui_Init` |
| `Shutdown_B?` | `Ui_Shutdown` |
| `Shutdown_C?` | `Fonts_Unload` |
| `Shutdown_D?` | `Controls_Shutdown` (does nothing) |
| `Shutdown_F?` | `SharedData_Unload` |
| `Shutdown_G?` | `Sys_Shutdown` |

`Sys_Init?`, `Startup_B?`, `Startup_F?`, `Startup_G?`, `Shutdown_A?` and
`Shutdown_E?` are not on this page. `StaticData_Context?` is
`Archive_GetMain` ([files.md](files.md)); `Bundle_Close` is `Heap_Free`;
`Frame_Prepare?` is `Heap_DebugHook`, which does nothing.

## Data

All integers are little-endian. "Rect" below means one screen rectangle
given by two corner vertices, the way the PSP's sprite primitive draws it.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---|---|
| graphics command lists, vertex memory taken from a per-frame pool | the engine's own 2D drawing; only the rectangles, colours, texture coordinates and blending described here matter |
| enabling blending with "source alpha, one minus source alpha" | ordinary alpha blending |
| waiting for vertical blank, swapping display buffers | presenting the frame |
| the PSP's real-time clock in microseconds | any monotonic clock in microseconds |
| system parameter "date format" | the engine may return 0 (year-month-day) or the user's preference |
| power / UMD callbacks, PSP modules | nothing to do on PC |
| `MOVIES/<name>.pmf` played by the PSP's movie library | the engine plays the same file (format in [../formats/movies.md](../formats/movies.md)) |

### Vertex layouts used by the drawing helpers

Untextured rect corner (12 bytes):

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u32 | colour, 0xAABBGGRR |
| 0x04 | s16 | x (screen pixels) |
| 0x06 | s16 | y |
| 0x08 | s16 | z |

Textured vertex (16 bytes):

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u16 | u (texels) |
| 0x02 | u16 | v |
| 0x04 | u32 | colour, 0xAABBGGRR |
| 0x08 | s16 | x |
| 0x0A | s16 | y |
| 0x0C | s16 | z |

Float-to-integer conversions on this page truncate toward zero and keep
the low 16 bits when stored in an s16 or u16.

### Frame timing and fade globals

These belong to the timing code (another page); this page reads and writes
them.

| Name | Type | Meaning |
|---|---|---|
| frameRate | f32 | frames per second, = 1 / frameTime |
| frameTime | f32 | seconds the current frame stands for |
| nominalFrameTime | f32 | 1 / 29.97, set once by `Time_SetFrameRate?` at start-up |
| targetFrameTime | f32 | the frame time to use next frame; normally `nominalFrameTime`, longer or shorter in slow motion (see the meter) |
| timeScale | f32 | `targetFrameTime / nominalFrameTime` clamped to [0.75, 1.0], written by `Frame_Start` |
| frameTimer | timer record | microsecond stopwatch restarted at start-up |
| elapsedAtReset | u32 | milliseconds read from `frameTimer` by `Frame_ResetTiming` (0 at start-up). Nothing on this page reads it. |
| fadeTimer | f32 | seconds left in the current fade |
| fadeDuration | f32 | length of the current fade; 0 or less: no fade |
| fadeFromBlack | u8 | 1: the overlay goes from opaque to clear; 0: from clear to opaque |
| fadeHold | u8 | see `Frame_Present` |
| fadeHoldFrames | s32 | frame counter for `fadeHold`; starts at 0 |
| frameCallback | function or none | called by `Frame_Present` after the fade; none at start-up |
| pulseLevel | f32 | 0 to 1 triangle wave, starts at 0 (`Pulse_Update`) |
| pulseStarted | u8 | `Pulse_Update`'s own "step computed" flag, starts at 0 |
| pulseStep | f32 | `Pulse_Update`'s own step |

### System globals set by `Sys_Startup`

| Name | Type | Meaning |
|---|---|---|
| heapKilobytes | s32 | size of the memory the game manages, in KiB: 21994 (0x55EA) in the shipped executable |
| dateFormat | s32 | 0, 1 or 2 from the system's date format setting (2 also on error) |
| mainCamera | pointer | the camera whose aspect `Sys_Startup` sets (created by `Gfx_Init?`) |
| mainRng | random generator | seeded with 0x02345456 |
| mainArchive | pointer | the `ALL.PAK` archive object (0x3C bytes, see [files.md](files.md)) or none; `Archive_GetMain` returns it |
| unusedA, unusedB | s32, s32 | set to 0 at start-up; nothing else reads them |

### Resource loading

`Res_LoadFile` looks in three places in turn: the open static bundle
(`Data\StaticData.stf`, see `Bundle_Open` in [files.md](files.md); its
`bundleLoaded` flag says whether one is open), then `ALL.PAK` through
`mainArchive`, then the loose file. A file found in the bundle is **not**
copied: the returned address points into the bundle's memory, and
`Heap_Free` on it does nothing (no heap block has that address).

### Fonts

Five font files ([../formats/fonts.md](../formats/fonts.md)), kept loaded
from start-up to shut-down:

| Index | File | Spacing written at load |
|---|---|---|
| 0 | `data\fonts\Common.pspppfnt` | −4.5 (and header byte 0x14 set to 1) |
| 1 | `data\fonts\Font_Main_Small.pspppfnt` | −1.0 |
| 2 | `data\fonts\Font_Small.pspppfnt` | −2.0 |
| 3 | `data\fonts\Font_Speech.pspppfnt` | −4.0 |
| 4 | `data\fonts\Font_DigitalNumbers.pspppfnt` | 0.0 |

At load the font header's f32 at 0x08 is set to 1.0 and the f32 at 0x0C to
the spacing above. The table of names is fixed; `fonts[0..4]` hold the
loaded font addresses (none until loaded).

### Region codes and movies

`regionCodes` is a table of string pointers indexed by the global
`regionIndex` (set by start-up code outside this page). Entry 0 is `US`;
entries 1 to 6 are none in the shipped executable.

Movie table (index → name):

| # | Name | Region code in file name | Suffix |
|---|---|---|---|
| 0 | SceneSetter | yes | `.pmf` |
| 1 | Warlords_Intro | yes | `.pmf` |
| 2 | Warlords_Win | no | `_SCEA.pmf` |
| 3 | Capelli_Intro | yes | `.pmf` |
| 4 | Capelli_Win | no | `_SCEA.pmf` |
| 5 | Convicts_Intro | yes | `.pmf` |
| 6 | Convicts_Win | no | `_SCEA.pmf` |
| 7 | Vixen_Intro | yes | `.pmf` |
| 8 | Vixen_Win | no | `_SCEA.pmf` |
| 9 | Killer66_Intro | yes | `.pmf` |
| 10 | Killer66_Win | yes | `_SCEA.pmf` |
| 11 | PursuitForce_SCEA | no | `.pmf` |

With region `US` this gives exactly the twelve files in `USRDIR/MOVIES`
(for example `SceneSetter_US.pmf`, `Warlords_Win_SCEA.pmf`,
`Killer66_Win_US_SCEA.pmf`, `PursuitForce_SCEA.pmf`).

### Text table globals

The loaded text table ([../formats/text.md](../formats/text.md)):

| Name | Type | Meaning |
|---|---|---|
| textFile | pointer | the loaded file, or none |
| textCount | u32 | the file's u32 at 0x08 |
| textOffsets | pointer | file + 0x0C: the u32 at 0x0C (always 0) serves as string 0's offset, followed by the file's offset table |
| textStrings | pointer | `textOffsets` + 4 × `textCount`: the string area |
| textKind | s32 | the kind passed to `Text_Load` |
| textFlag | u8 | set to 0 by `Text_Load`; used elsewhere |
| textGroupNumber | s32 | the number used for kind 4 (`G%d_`); set elsewhere |

### Settings record (fields used here)

`globalSettings?` is a pointer to the game's settings/progress record
(another page). Fields read here:

| Offset | Type | Meaning |
|---|---|---|
| 0x014 | s32 | current mission, counted from 0 |
| 0x334 | u32 | option bits: bit 8 "meter always full", bit 10 "double meter gain for event type 0", bit 11 "double meter loss" (bit numbers counted from 0) |
| 0x34E | u8 | non-zero: alternate button layout |

### Input action table

Twenty actions for one player (player 0). The arrays below have 20 entries
each and are indexed by **action + player** (see Q-104).

| Name | Type | Meaning |
|---|---|---|
| bindings[20] | 12 bytes each | s32 `buttons` (a pad button mask, or −1: none), s32 `stick` (a pad query code, or −1: none), u32 `threshold` |
| actionState[20] | s8 | 0: idle, 1: pressed this frame, 2: held, 4: released this frame |
| actionValue[20] | u8 | the value read this frame (0 to 255) |
| actionFromStick[20] | u8 | 1 if the last non-zero read came through the `stick` code, 0 if through `buttons` |
| anyPressed[1] | u8 | set to 1 when some action went to "pressed" this frame |
| repeatCounter[20] | s32 | frames until the next key repeat |
| repeatDelay, repeatRate | s32, s32 | key repeat timing (frames), set by `Input_SetRepeatTiming` |
| inputSkip | u8 | when set, the next `Input_Update` only clears it |

Pad query codes (`Pad_Query?`, another page): a code below 0x10000 is a
button mask and reads 255 if any of those buttons is down, else 0; 0x10000,
0x20000, 0x40000 and 0x80000 are the analog stick pushed up, down, left
and right, read as a magnitude 0 to 255. Button masks used here (the PSP
pad's): Select 0x1, Start 0x8, Up 0x10, Right 0x20, Down 0x40, Left 0x80,
L 0x100, R 0x200, Triangle 0x1000, Circle 0x2000, Cross 0x4000, Square
0x8000.

Actions 0 to 6 are the menu actions (`Controls_Init`), 7 to 19 the game
actions (`Input_SetGameBindings`).

### Controller diagram data (options screen)

`calloutText[4][2][11]`: s16 text numbers, −1 for none, indexed by control
type (0 driving, 1 on vehicle, 2 on foot, 3 helicopter gun), layout
variant (0, 1) and callout (0 to 10). Stored as 88 consecutive s16 values
in that index order, directly followed in memory by `callouts`.

`callouts[11]`, 0x30 bytes each:

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u8 | number of line segments (1 or 2) |
| 0x04 | s32 | a style number (0, 1 or 2) |
| 0x08 | f32 | text offset x |
| 0x0C | f32 | text offset y |
| 0x10 | f32[4] | segment 1: x1, y1, x2, y2 |
| 0x20 | f32[4] | segment 2 (only when the count is 2) |

The values are given under `Controls_Init`.

### UI globals

| Name | Type | Meaning |
|---|---|---|
| controllerTexture | pointer | `PSPController.pspptx` |
| controllerMaterial | 0x3C-byte record (static) | material showing `controllerTexture` |
| controlTypeTextures[4] | pointers | the four `ControlType_*.pspptx` pictures |
| controlTypeMaterials[4] | pointers | heap materials (0x3C bytes each) showing them |
| arrowTexture | pointer | `ArrowTexture.pspptx` |
| arrowMaterial | pointer | heap material showing it |
| flatMaterial | 0x3C-byte record (static, another page) | the untextured material |

A material is a 0x3C-byte render state record managed by `Material_Init?`,
`Material_SetTexture?`, `Material_Apply?` and `Material_Release?` (another
page).

### Meter record (0x11C bytes)

One record exists (`meters[1]`), probably the game's Justice meter.

| Offset | Type | Meaning |
|---|---|---|
| 0x000 | f32 | value |
| 0x004 | f32 | maximum |
| 0x008 | s32 | current message slot (0 to 15) |
| 0x00C | 16 × 16 bytes | message slots, below |
| 0x10C | f32 | slow-motion blend start (frame time) |
| 0x110 | f32 | slow-motion blend end (frame time) |
| 0x114 | f32 | slow-motion blend position, 0 to 1 |
| 0x118 | u8 | slow motion requested |

Message slot (16 bytes, at 0x0C + 16 × slot):

| Offset | Type | Meaning |
|---|---|---|
| 0x0 | u8 | active |
| 0x1 | u8 | phase, 0 to 4 |
| 0x2 | s8 | event type (−1: none) |
| 0x3 | s8 | repeat count (starts at 1) |
| 0x4 | f32 | phase timer |
| 0x8 | f32 | hold timer |
| 0xC | f32 | accumulated amount |

Event type table `meterEvents[10]` (16 bytes each), filled by
`MeterEvents_Init`:

| Offset | Type | Meaning |
|---|---|---|
| 0x0 | s32 | text number |
| 0x4 | f32 | amount, in percent of the meter's maximum |
| 0x8 | u8 | repeats multiply (count bonus) |
| 0x9 | u8 | multiply by the accumulated amount |
| 0xA | u8 | penalty (subtracts) |
| 0xC | f32 | hold time in seconds |

`meterStartsFull` (u8) is set to 0 by `MeterEvents_Init`; when non-zero,
`Meter_Init` fills the meter.

### Attached effect pool

`fxPool` (pointer) and `fxCount` (u32): an array of `fxCount` records of
0x50 bytes:

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | f32[16] | the effect's own 4×4 matrix (local, or world when not attached) |
| 0x40 | s32 | effect handle in the particle system, −1: none |
| 0x44 | u32 | attachment: high 16 bits 0x2000 = to an entry of `attachTableA`, 0x8000 = to an entry of `attachTableB`, anything else = not attached; low 16 bits = the index |

`attachTableA` is a table of pointers with a count (`attachCountA`); each
pointer leads to a pointer to an object whose world matrix (16 f32) is at
offset 0x20. `attachTableB` is a table of pointers to world matrices, with
no count (`AttachB_GetMatrix?` reads it). Both are on other pages.

## Functions

### Sys_Startup (argumentCount, arguments)

Original: func_08843664

- **Description:** brings up every platform service before any game data
  is loaded: memory, files, graphics, timing, random numbers, audio and the
  `ALL.PAK` archive.
- **Inputs:** the program's argument count and list, **ignored**.
- **Output:** none.
- **Reads / changes:** `heapKilobytes`, `baseFolder` and `errorCallback`
  ([files.md](files.md)), `dateFormat`, `mainCamera`, the fade globals,
  `frameTimer`, `elapsedAtReset`, the timing globals, `mainRng`,
  `unusedA/B`, `mainArchive`, `frameCallback`, `targetFrameTime`, the
  bundle globals.
- **Behaviour:** **[exact]** in this order:
  1. `Heap_Init?(heapKilobytes × 1024 − 0x2000, 0x400, 2)` (size in bytes,
     descriptor count, flags; 32-bit arithmetic).
  2. `File_Init?(32)`.
  3. Copy the empty string into `baseFolder`, filling all 260 bytes with
     zeros.
  4. Set `errorCallback` to `File_ErrorCallback`.
  5. Set `dateFormat` to `Sys_GetDateFormat?()`.
  6. Call `Math_InitTables?`.
  7. `Gfx_Init?(480, 272, 0x20000, 3)`.
  8. `Camera_SetAspect?(mainCamera, 1.7777778)` (the f32 0x3FE38E39).
  9. Set `fadeTimer` and `fadeDuration` to 0.0, `fadeFromBlack` to 1,
     `fadeHold` to 0.
  10. `Gfx_InitVertexPool?(0x40000)`.
  11. Restart `frameTimer` (`Timer_Start?`).
  12. Set `elapsedAtReset` to 0.
  13. `Time_SetFrameRate?(29.97)` (the f32 0x41EFC28F).
  14. Call `Render_SetActive?`, then `Render_InitFlatMaterial?`, then
      `Gfx_InitStates?`.
  15. `Rng_Create?(mainRng, 0x02345456)`, then `Rng_InitPool?()`.
  16. Set `unusedA` and `unusedB` to 0.
  17. `Audio_Init?(256, 32)`, then `Audio_SetVolumeA?(70)`,
      `Audio_SetVolumeB?(100)`, `Audio_SetVolumeC?(70)`.
  18. Call `DebugText_Init?`.
  19. Set `mainArchive` to none and `frameCallback` to none.
  20. Set `targetFrameTime` to `nominalFrameTime`.
  21. Call `Bundle_Reset?` (clears the bundle globals, including
      `bundleLoaded`).
  22. Allocate 0x3C bytes with `Heap_Alloc(4, 0x3C)`. If that gave an
      address, initialise it as an archive object (`Archive_Construct?`).
      Set `mainArchive` to the address (or none).
  23. `Archive_Open?(that same address or none, "ALL.PAK")`.

### Sys_Shutdown ()

Original: func_08843834

- **Description:** the reverse of `Sys_Startup`, run last by `Game_Run`.
- **Reads / changes:** `mainArchive`, `mainRng`, `frameTimer` and the
  services named below.
- **Behaviour:** **[exact]** in this order:
  1. `Archive_Close?(mainArchive)`, then `Archive_Destroy?(mainArchive,
     3)` (reading the global again; flag bit 0 frees the object). The
     global itself is not cleared.
  2. `Bundle_Shutdown?()`, `Audio_Shutdown?()`, `Rng_Destroy?(mainRng)`,
     `Rng_ShutdownPool?()`.
  3. `Gfx_ClearStateFlag?()`, `Render_ReleaseFlatMaterial?()`,
     `Render_SetInactive?()`, `Time_ClearFlag?()`.
  4. `Timer_Stop?(frameTimer)` (does nothing), `File_Shutdown?()`,
     `Gfx_FreeVertexPool?()`, `Gfx_Shutdown?()`, `Math_Shutdown?()`
     (does nothing).
  5. `Heap_DebugHook` with the text `All done` and 0 (does nothing).
  6. `Heap_Shutdown?()`, then `Sys_UnregisterCallbacks?()` (PSP only:
     power and disc callbacks; nothing on PC).

### SharedData_Load ()

Original: func_0884359C

- **Description:** loads and sets up the game's shared data once at start.
- **Behaviour:** **[exact]** calls, in this order: `CaseData_Load?`,
  `Unlocks_Load?`, `SharedVehicleTextures_Load`, `AnimSystem_Init?`,
  `Objects_Init?(8)`, `Effects_LoadTextures?`, `Results_LoadGrades?`,
  `Pickups_Init?`, `Vehicles_LoadShadows?`, `Characters_LoadShadow?`,
  `Pool_Init?(0x1000)`.

### SharedData_Unload ()

Original: func_08843608

- **Behaviour:** **[exact]** calls, in this order: `Pool_Free?`,
  `CaseData_Unload?`, `AnimSystem_Shutdown?`, `Objects_Shutdown?`,
  `Effects_FreeTextures?`, `Results_FreeGrades?`, `Pickups_Shutdown?`,
  `Vehicles_FreeShadows?`, `Characters_FreeShadow?`.

### SharedVehicleTextures_Load ()

Original: func_08843558

- **Description:** loads the texture bank shared by all vehicles.
- **Behaviour:**
  1. `bank` = `Res_LoadFile("data\vehicles\shared.pspptb", none, 0)`.
  2. If `bank` is not none, `TextureBank_Register?(bank, bank)`.

### Splash_Show (record)

Original: func_08846074

- **Description:** shows the splash screen for three frames while start-up
  continues.
- **Inputs:** `record`, an address passed by `Game_Run`; **ignored**.
- **Behaviour:**
  1. `texture` = `Texture_Load("data\frontend\PursuitForceSplashScreen_USA.pspptx", none)`.
  2. Three times:
     1. `Render_BeginFrame(0, 0)`.
     2. Take room for one textured rect (two textured vertices) with
        `Gfx_AllocTexturedRects?(1)`.
     3. First vertex: x 0, y 0, z 0, colour 0xFFFFFFFF. Second: x 480,
        y 272, z 0, colour 0xFFFFFFFF.
     4. If `texture` is not none: first vertex u = v = 0; second vertex
        u = the texture's u16 width (header 0x0C), v = its u16 height
        (header 0x0E). (The original converts each through a float and
        back; the value is unchanged.) Otherwise the texture coordinates
        are left as they were in the pool **[quirk Q-103]**.
     5. `Material_Apply(texture)` (also when none), draw the rect with
        `Gfx_DrawTexturedRects?(vertices, 1, 0xFFFF)`, then
        `Gfx_Flush?(0)` and `Render_EndFrame(1)`.
  3. `Heap_Free(texture)` (through its variable).

### Frame_ResetTiming ()

Original: func_088438F8

- **Description:** resets frame timing and cancels any fade; used when the
  game resumes after a long pause in its frame loop.
- **Behaviour:** **[exact]**
  1. `ms` = `Timer_ElapsedMs?(frameTimer)`.
  2. `Time_SetFrameTime?(nominalFrameTime)`.
  3. `elapsedAtReset` = `ms`.
  4. `fadeTimer` = `fadeDuration` = 0.0; `fadeFromBlack` = 1; `fadeHold`
     = 0.
  5. `targetFrameTime` = `nominalFrameTime`.

### Frame_Start ()

Original: func_08843974

- **Description:** the first thing a state does each frame: starts the
  frame, polls the pad and audio, sets this frame's time step, updates
  the input actions and runs the fade timer.
- **Reads / changes:** `targetFrameTime`, `nominalFrameTime`, `timeScale`,
  `frameTime` (through `Time_SetFrameTime?`), `fadeTimer`,
  `fadeDuration`, `pulseLevel`, the input tables.
- **Behaviour:** **[exact]** in this order:
  1. `Render_BeginFrame(1, 1)`, `DebugText_BeginFrame?()`, `Timer_Update?(frameTimer)`,
     `FrameHook_Update?()`, `Audio_Update?()`, `Pulse_Update()`.
  2. `r` = `targetFrameTime / nominalFrameTime` (f32). If `r` is greater
     than 1.0 (that is, not `r ≤ 1.0`), `r` = 1.0; otherwise if `r` < 0.75,
     `r` = 0.75. Store `r` in `timeScale`.
  3. `Time_SetFrameTime?(targetFrameTime)` (the value read in step 2).
  4. `Pad_Read?()`, then `Input_Update()`.
  5. Fade timer: if `fadeDuration` > 0.0: `t` = `fadeTimer − frameTime`
     (f32, `frameTime` as just set); store `t` in `fadeTimer`; if `t` ≤ 0.0,
     store 0.0 instead.
  6. `FrameParity_Toggle?()`.

### Frame_Present ()

Original: func_08843A84

- **Description:** the last thing a state does each frame: draws the
  frame hooks and the fade overlay, calls the frame callback and presents
  the frame.
- **Reads / changes:** `fadeTimer`, `fadeDuration`, `fadeFromBlack`,
  `fadeHold`, `fadeHoldFrames`, `frameCallback`.
- **Behaviour:** **[exact]**
  1. `Umd_Poll?()` (PSP only), then `FrameHook_Draw?()`.
  2. Let `d` = `fadeDuration`. If `d` ≤ 0.0, go to step 8.
  3. Read `fadeFromBlack`, `t` = `fadeTimer` and `fadeHold`. Alpha `a`
     (f32): if `fadeFromBlack` is non-zero, `a = (t × 255.0) / d`;
     otherwise `a = (1.0 − t / d) × 255.0`.
  4. If `fadeHold` is non-zero: if `t` > 0.0, set `fadeHoldFrames` to 0;
     otherwise add 1 to `fadeHoldFrames` and, if it is now 4 or more
     (signed), clear `fadeHold`. **[quirk Q-101]**
  5. If `a` ≤ 0.0, go to step 8. If `a` > 255.0, `a` = 255.0.
  6. `colour` = (unsigned integer part of `a`) shifted left 24 bits:
     black with alpha `a`.
  7. Draw it over the whole screen:
     1. Take room for one untextured rect (`Gfx_AllocRects?(1)`). First
        corner: x 0, y 0, z −1, `colour`; second corner: x 480, y 272,
        z −1, `colour`.
     2. `Material_Apply?(flatMaterial, 0)`, enable blending
        (`Gfx_SetBlending?(1)`), blend mode "add, source alpha, one minus
        source alpha" (`Gfx_SetBlendMode?(0, 2, 3, 0, 0)`), draw with
        `Gfx_DrawRectsB?(vertices, 1, 0xFFFF)`, then
        `Material_Apply?(flatMaterial, 0)` again.
  8. If `frameCallback` is not none, call it.
  9. `Gfx_Flush?(0)`, then `Render_EndFrame(1)`.

### Pulse_Update ()

Original: func_0884469C

- **Description:** moves `pulseLevel` up and down between 0 and 1, one full
  cycle (up and down) per second, for blinking UI elements.
- **Reads / changes:** `pulseLevel`, `pulseStarted`, `pulseStep`,
  `frameRate`.
- **Behaviour:** **[exact]** let `s` = 2.0 / f32(the integer part of
  `frameRate`) (truncated toward zero, then converted back to f32),
  computed fresh where used.
  1. If `pulseStarted` is 0: `pulseStep` = `s`; `pulseStarted` = 1.
  2. `p` = `pulseStep + pulseLevel` (f32); store it in `pulseLevel`.
  3. If `p` > 1.0: `pulseLevel` = 1.0 and `pulseStep` = −`s`.
  4. Otherwise, if `p` < 0.0: `pulseLevel` = 0.0 and `pulseStep` = `s`.

At 29.97 frames per second the integer part is 29, so a cycle takes 29
frames.

### Res_LoadFile (name, sizeOut, fromEnd) -> data

Original: func_08843D5C

- **Description:** loads a file from the static bundle, `ALL.PAK` or the
  loose files, whichever has it first.
- **Inputs:** `name` (NUL-terminated, backslash separators); `sizeOut`,
  the address of a u32 or none; `fromEnd`, u8 (non-zero: allocate from
  the end of the heap).
- **Output:** the file's data, or 0. Data from the bundle points into the
  bundle (see "Resource loading").
- **Reads / changes:** `bundleLoaded`, `mainArchive` (through
  `Archive_GetMain`), the heap; writes `*sizeOut`.
- **Behaviour:**
  1. Let the local `size` = 0. `archive` = `Archive_GetMain()`.
  2. If `bundleLoaded` is non-zero, `data` = `Bundle_FindFile?(name,
     address of size)`; otherwise `data` = 0.
  3. If `data` is 0: if `archive` is not none, `data` =
     `Archive_LoadFile(archive, name, address of size, flags)` with flags
     5 if `fromEnd` is non-zero, else 1; otherwise `data` =
     `File_Load(name, address of size, fromEnd)`.
  4. If `sizeOut` is not none, store `size` in it (0 if no loader stored
     a size).
  5. Return `data`.

### Texture_Load (name, wasTgaOut) -> texture

Original: func_08843C90

- **Description:** loads a texture: a `.pspptx` file is used in place, a
  `.tga` file is converted into a new texture object.
- **Inputs:** `name`; `wasTgaOut`, the address of a u8 or none.
- **Output:** the texture, or 0 if the file did not load.
- **Behaviour:**
  1. `isTga` = 1 if the last three characters of `name` are `tga` (any
     case; `Str_EndsWith3?`), else 0.
  2. `data` = `Res_LoadFile(name, none, isTga)`. If 0, return 0
     (`*wasTgaOut` is not written).
  3. If `isTga`: `texture` = `Heap_Alloc(16, 0x20)` (not checked);
     `Tga_Convert?(texture, data)`; `Heap_Free(data)` (through a local
     copy).
  4. Otherwise: `texture` = `data`; relocate it in place with
     `Texture_Relocate?(data, data)`: its u32 at 0x00 and its u32 at 0x04
     each get `data` added if they are not 0. **[quirk Q-109]**
  5. If `wasTgaOut` is not none, store `isTga` there. Return `texture`.

### Level3d_Load (name, a, b, c) -> data

Original: func_08843E24

- **Description:** loads a level geometry file (`.pspl3d` or `.ps2l3d`)
  and prepares it in place.
- **Inputs:** `name`; `a`, `b`, `c`, three u8 options passed through.
- **Output:** the data, or 0.
- **Behaviour:**
  1. Call `Archive_GetMain()` (result unused).
  2. If `name` contains `.pspl3d` or, failing that, `.ps2l3d`
     (case-sensitive substring search, `Lib_StrStr?`), go on; otherwise
     return 0.
  3. `data` = `Res_LoadFile(name, none, 0)`. If 0, return 0.
  4. `Level3d_Prepare?(data, b, a, c)` (result unused). Return `data`.

### Model_Load (name, wasPackedOut, a, b, c) -> model

Original: func_08843EE8

- **Description:** loads a model. Packed model files (`f3d`, `skn`,
  `n3d`) are unpacked into a new 0x3C-byte model object; other files are
  fixed up in place.
- **Inputs:** `name`; `wasPackedOut`, address of a u8 or none; `a`, `b`,
  `c`, u8 options.
- **Output:** the model, or 0 if the file did not load.
- **Behaviour:**
  1. Call `Archive_GetMain()` (result unused).
  2. `packed` = 1 if `name` ends (last three characters, any case) in
     `f3d`, else in `skn`, else in `n3d` (tested in that order, stopping
     at the first match); else 0.
  3. `data` = `Res_LoadFile(name, none, packed)`. If 0, return 0.
  4. If `packed`:
     1. Set up a local reader over `data` with `Reader_Open?(reader, data,
        0)` (it owns the data).
     2. `model` = `Heap_Alloc(16, 0x3C)` (not checked).
     3. Set the global `compileMaterials` ([models.md](models.md)) (u8) to `c`.
     4. `Model_Unpack(model, reader, b, a)`.
     5. `Reader_Close?(reader)`, which frees `data`.
  5. Otherwise: `model` = `data`; `Model_Fixup(data, data, data, b, a)`.
  6. If `wasPackedOut` is not none, store `packed`. Return `model`.

### Table_Load (name) -> table

Original: func_08844048

- **Description:** loads a configuration table: a compiled `.inp` tree
  ([../formats/inp.md](../formats/inp.md)) used in place, or a text
  `.ini` file parsed into a new object.
- **Inputs:** `name`.
- **Output:** the table, or 0.
- **Behaviour:**
  1. `data` = `Res_LoadFile(name, address of a local size, 1)`. If 0,
     return 0.
  2. If `name` ends in `ini` (any case):
     1. `table` = `Heap_AllocFromEnd(4, 8)`.
     2. If not 0, `Ini_Parse(table, data, size)`.
     3. `Heap_Free(data)` (through its variable). Return `table` (0 if the
        allocation failed).
  3. Otherwise: `d` = `Ini_Self(data)` (returns its argument), then
     `Ini_Prepare(d)` (which sets the file's byte 0x00 to 1, adds the
     file's address to its u32 at 0x04 and relocates the tree). Return
     `data`.

### Collision_Load (name) -> collision

Original: func_0884410C

- **Description:** loads a collision file (`.pph`) and prepares it in
  place.
- **Output:** the prepared data, or 0.
- **Behaviour:**
  1. `data` = `Res_LoadFile(name, none, 0)`. If 0, return 0.
  2. `c` = `Collision_Prepare?(data, data)` (returns `data`).
  3. `Collision_SetPartFlags?(c, 0x200000)` (for each of the u32 count
     at `c` + 0x04 parts listed by the array at the u32 `c` + 0x00, it
     sets the part's u32 at 0x3C to the value).
  4. Return `c`.

### Movie_Play (index, option) -> played

Original: func_08844160

- **Description:** builds the file name of one of the twelve movies and
  plays it.
- **Inputs:** `index`, u8; `option`, passed to the player.
- **Output:** u8: 1 if `index` is below 12, else 0 (nothing played).
- **Behaviour:**
  1. If `index` ≥ 12, return 0.
  2. `region` = `Region_GetCode(regionIndex)`.
  3. In a 64-byte buffer, format `MOVIES/` + the movie's name, followed by
     `_` + `region` when the movie table says "region code: yes"
     (`Lib_SPrintf?` with `MOVIES/%s` or `MOVIES/%s_%s`).
  4. Append `_SCEA.pmf` if `index` is 2, 4, 6, 8 or 10, otherwise `.pmf`
     (`Lib_StrCat`).
  5. `Movie_PlayFile?(buffer, option)` (blocks until the movie ends;
     result ignored). Return 1.

The path uses a forward slash and no `Data` prefix: it is relative to the
`USRDIR` folder.

### Region_GetCode (index) -> code

Original: func_08845DF0

- **Behaviour:** return `regionCodes[index]` (no range check).

### Font_Load (index)

Original: func_08844298

- **Description:** loads one of the five fonts and sets its spacing.
- **Inputs:** `index`, u32 (0 to 4).
- **Reads / changes:** `fonts[index]`, the font header.
- **Behaviour:**
  1. `font` = `Res_LoadFile(font name [index], none, 0)` (the name table
     is read before any range check).
  2. `Font_Relocate?(font, font)`, even when `font` is 0
     **[quirk Q-100]**.
  3. If `index` < 5 (unsigned), store `font` in `fonts[index]`.
  4. If `font` is not 0 and `index` < 5: set the header f32 at 0x08 to
     1.0 and the f32 at 0x0C to the index's spacing (table under "Fonts");
     for index 0 also set the header byte at 0x14 to 1. Each store reads
     `fonts[index]` again.

### Fonts_Unload ()

Original: func_08844438

- **Behaviour:** **[exact]** for the fonts in the order 3, 2, 1, 0, 4:
  if `fonts[i]` is not none, call `Font_Release?(fonts[i])`, then
  `Heap_Free(fonts[i])` through the global (which sets it to none).

### Font_Get (index) -> font

Original: func_08844510

- **Inputs:** `index`, u8.
- **Behaviour:** return `fonts[index]` if `index` < 5, else 0.

### Text_Load (kind)

Original: func_08845BD0

- **Description:** loads the localised text table of one group.
- **Inputs:** `kind`, u32: 0 extra, 1 front end, 2 `FE`, 3 `CS`, 4
  general, 5 mission.
- **Reads / changes:** the text table globals, `regionIndex`,
  `textGroupNumber`, `globalSettings?` field 0x14.
- **Behaviour:**
  1. `Text_Unload()`.
  2. Start the path (a 256-byte buffer) with `Data\Text\`.
  3. Append the group prefix: kind 0 `X_`, 1 `FEC_`, 2 `FE_`, 3 `CS_`,
     4 `G<n>_` with n = `textGroupNumber`, 5 `M<n>_` with n = the
     current mission + 1 (decimal, signed). The numbered prefixes are
     formatted (`Lib_SPrintf?` with `G%d_` / `M%d_`) into an 8-byte
     buffer first **[quirk Q-107]**. Any other kind (unsigned ≥ 6): no
     prefix.
  4. Append `regionCodes[regionIndex]`, then `.dat`.
  5. `file` = `Archive_LoadFile(Archive_GetMain(), path, address of a
     local size, 1)` (from `ALL.PAK` only; neither the bundle nor loose
     files are tried).
  6. **[exact]** `textFile` = `file`; `textCount` = the u32 at `file` +
     0x08; `textOffsets` = `file` + 0x0C; `textStrings` = `textOffsets`
     + 4 × `textCount`. No check that `file` is not 0
     **[quirk Q-106]**.
  7. `textKind` = `kind`; `textFlag` = 0.

### Text_Unload ()

Original: func_08845DB8

- **Behaviour:** if `textFile` is not none, `Heap_Free(textFile)` through
  the global. Then set `textFile` to none.

### Ui_Init ()

Original: func_0884458C

- **Description:** loads the textures shared by the menus.
- **Behaviour:** **[exact]**
  1. `controllerTexture` = none; `Ui_LoadControlTextures()`.
  2. `arrowTexture` = `Texture_Load("data\frontend\Shared\ArrowTexture.pspptx", none)`.
  3. `m` = `Heap_Alloc(16, 0x3C)`; if not 0, zero its 15 u32 words.
     `arrowMaterial` = `m` (0 if the allocation failed).
  4. `Material_Init?(arrowMaterial)`, then
     `Material_SetTexture?(arrowMaterial, arrowTexture)`.

### Ui_Shutdown ()

Original: func_08844650

- **Behaviour:** **[exact]**
  1. `Ui_ReleaseControlTextures()`.
  2. `arrowTexture` = none (the texture is not freed; **[quirk Q-110]**).
  3. `Material_Release?(arrowMaterial)`; `Heap_Free` it through a local
     copy; `arrowMaterial` = none.

### Ui_LoadControlTextures ()

Original: func_08844780

- **Behaviour:** **[exact]**
  1. `Material_Init?(controllerMaterial)`.
  2. `controllerTexture` = `Texture_Load("data\FrontEnd\Options\PSPController.pspptx", none)`;
     `Material_SetTexture?(controllerMaterial, controllerTexture)`.
  3. `controlTypeTextures[0..3]` = `Texture_Load` of, in order,
     `data\frontend\Options\ControlType_Driving.pspptx`,
     `…\ControlType_OnVehicle.pspptx`, `…\ControlType_OnFoot.pspptx`,
     `…\ControlType_HeliGun.pspptx` (same folder, wasTgaOut none).
  4. For `i` = 0 to 3: `m` = `Heap_Alloc(16, 0x3C)`, zeroed (15 words) if
     not 0; `controlTypeMaterials[i]` = `m`; `Material_Init?(m)`;
     `Material_SetTexture?(controlTypeMaterials[i], controlTypeTextures[i])`.

### Ui_ReleaseControlTextures ()

Original: func_088448D0

- **Behaviour:** **[exact]**
  1. If `controllerTexture` is not none, set it to none (not freed;
     **[quirk Q-110]**).
  2. `Material_Release?(controllerMaterial)`.
  3. Set `controlTypeTextures[0..3]` to none (not freed).
  4. For `i` = 0 to 3: `Material_Release?(controlTypeMaterials[i])`;
     `Heap_Free` it through a local copy; `controlTypeMaterials[i]` = none.

### Ui_DrawRect (topLeft, bottomRight, colour)

Original: func_08844978

- **Description:** draws a flat-coloured screen rectangle.
- **Inputs:** `topLeft`, `bottomRight`: addresses of two f32 pairs (x,
  y); `colour`, u32.
- **Behaviour:**
  1. Take room for one untextured rect (`Gfx_AllocRects?(1)`).
  2. First corner: x = int(`topLeft.x`), y = int(`topLeft.y`), z = −1.
     Second corner: x = int(`bottomRight.x`), y = int(`bottomRight.y`),
     z = −1. Both colours = `colour`.
  3. `Material_Apply?(flatMaterial, 0)`, then
     `Gfx_DrawRectsA?(vertices, 1, 0xFFFF)`.

### Ui_DrawArrow (direction, position, colour, scale)

Original: func_08844A5C

- **Description:** draws the menu arrow centred on a point, pointing one
  of four ways.
- **Inputs:** `direction`, s32 (0 to 3); `position`, address of an f32
  pair; `colour`, u32; `scale`, f32.
- **Behaviour:**
  1. Take room for four textured vertices
     (`Gfx_AllocVertices16?(4)`), before anything else.
  2. If `direction` is negative or 4 or more, skip to step 4 without
     writing the vertices **[quirk Q-102]**.
  3. **[exact]** With `L` = `scale × 32.0` and `S` = `scale × 16.0`
     (f32), and `px`, `py` read again from `position` for each vertex,
     write the four vertices in order (z = −1 and `colour` on each; x and
     y truncated to s16):

     | direction | x half-size | y half-size | u,v of vertices 1–4 |
     |---|---|---|---|
     | 0 | `L` | `S` | (0,0) (0,32) (64,0) (64,32) |
     | 1 | `S` | `L` | (0,32) (64,32) (0,0) (64,0) |
     | 2 | `L` | `S` | (0,32) (0,0) (64,32) (64,0) |
     | 3 | `S` | `L` | (64,0) (0,0) (64,32) (0,32) |

     The positions are always, in order: (px − w, py − h), (px − w,
     py + h), (px + w, py − h), (px + w, py + h), with `w` and `h` the
     half-sizes of the row, each coordinate computed as one f32 addition
     or subtraction.
  4. `Material_Apply?(arrowMaterial, 0)`, then
     `Gfx_DrawTexturedQuad?(vertices, 4, 0xFFFF)`.

### Controls_Init ()

Original: func_088455EC

- **Description:** sets the menu bindings, the game bindings and the
  options screen's controller diagram data.
- **Behaviour:** **[exact]**
  1. For player 0 only, set bindings with `Input_SetBinding(action, 0,
     buttons, stick, threshold)`:
     - 0: Up (0x10), stick up (0x10000), 220
     - 1: Down (0x40), stick down (0x20000), 220
     - 2: Left (0x80), stick left (0x40000), 220
     - 3: Right (0x20), stick right (0x80000), 220
     - 5: Square (0x8000), −1, 0
     - If `Sys_ConfirmIsCross?()` is non-zero: 4: Cross (0x4000), −1, 0;
       6: Circle (0x2000), Triangle (0x1000), 0 **[quirk Q-112]**.
       Otherwise: 4: Circle (0x2000), −1, 0; 6: Cross (0x4000), −1, 0.
  2. `Input_SetGameBindings()`.
  3. `inputSkip` = 0.
  4. Fill 0x160 bytes from the start of `calloutText` with 0xFF
     (`Lib_MemSet`) **[quirk Q-105]**, then store these values
     (−1 = left at 0xFFFF):

     | type, variant | callouts 0–10 |
     |---|---|
     | 0, 0 | 78 19 67 26 0 3 59 72 77 77 29 |
     | 0, 1 | 3 0 67 26 19 78 59 72 77 77 29 |
     | 1, 0 | 78 19 67 26 −1 2 59 −1 7 7 −1 |
     | 1, 1 | 2 −1 67 26 19 78 59 −1 7 7 −1 |
     | 2, 0 | 78 20 67 −1 75 13 59 −1 80 80 −1 |
     | 2, 1 | 13 75 67 −1 20 78 59 −1 80 80 −1 |
     | 3, 0 | −1 19 67 −1 −1 −1 59 −1 1 1 −1 |
     | 3, 1 | −1 −1 67 −1 19 −1 59 −1 1 1 −1 |

  5. Set the callouts (count, style, text x, text y, then segment
     coordinates x1 y1 x2 y2):

     | # | count | style | text | segment 1 | segment 2 |
     |---|---|---|---|---|---|
     | 0 | 1 | 1 | 0, −15 | 59 28 59 18 | |
     | 1 | 1 | 1 | 0, −15 | 199 28 199 18 | |
     | 2 | 1 | 0 | 2, −10 | 200 48 230 40 | |
     | 3 | 1 | 0 | 2, −8 | 212 60 235 60 | |
     | 4 | 1 | 0 | 2, −8 | 200 72 230 80 | |
     | 5 | 2 | 0 | 2, −8 | 186 61 186 75 | 186 75 225 100 |
     | 6 | 1 | 0 | 0, −2 | 180 98 180 112 | |
     | 7 | 1 | 2 | 0, −2 | 169 98 169 112 | |
     | 8 | 1 | 2 | 0, −2 | 57 85 57 112 | |
     | 9 | 1 | 2 | −2, −8 | 45 60 24 60 | |
     | 10 | 1 | 2 | −2, −8 | 57 70 25 85 | |

  6. For each callout 0 to 10 and each of its segments (count read as u8,
     compared signed): subtract 128.0 from x1 and x2 and 64.0 from y1 and
     y2 (f32), so the coordinates become relative to the centre of the
     256 × 128 controller picture.

### Controls_GetCalloutText (type, variant, unused, callout) -> text

Original: func_08845530

- **Inputs:** `type`, `variant`, `callout`: u8; the third argument is
  ignored.
- **Output:** s32: `calloutText[type][variant][callout]` sign-extended, or
  −1 if `type` ≥ 4, `variant` ≥ 2 or `callout` ≥ 11.

### Controls_GetCallout (index) -> callout

Original: func_088455A0

- **Inputs:** `index`, u8.
- **Output:** the address of `callouts[index]` (no range check).

### Controls_Shutdown ()

Original: func_08844FEC

- **Behaviour:** does nothing.

### Input_SetBinding (action, player, buttons, stick, threshold)

Original: func_08844FC0

- **Behaviour:** write `buttons`, `stick` and `threshold` into
  `bindings[action + player]` **[quirk Q-104]**.

### Input_SetGameBindings ()

Original: func_08844FF4

- **Description:** binds the in-game actions 7 to 19 for player 0, using
  the alternate layout setting.
- **Behaviour:** **[exact]** calls `Input_SetBinding(action, 0, buttons,
  stick, threshold)` in this order:
  1. 9: Left (0x80), stick left (0x40000), 60.
  2. 10: Right (0x20), stick right (0x80000), 60.
  3. 7: Up (0x10), stick up (0x10000), 60.
  4. 8: Down (0x40), stick down (0x20000), 60.
  5. 17: Down (0x40), −1, 0.
  6. 11: Triangle (0x1000), −1, 0.
  7. 13: Circle (0x2000), −1, 0.
  8. If `globalSettings?` byte 0x34E is 0: 14: Cross, 12: Square, 16: L,
     15: R. Otherwise: 15: Cross, 16: Square, 12: L, 14: R. (Each with
     −1, 0, in the order written.)
  9. 18: Start (0x8), −1, 0; then 19: Select (0x1), −1, 0.

### Input_Reset ()

Original: func_0884521C

- **Behaviour:** for player 0: `anyPressed[0]` = 0; for each `i` from 0 to
  19: `actionValue[i]`, `actionState[i]`, `repeatCounter[i]` and
  `actionFromStick[i]` = 0.

### Input_Update ()

Original: func_088452AC

- **Description:** reads every bound action and works out its edge
  state for this frame.
- **Behaviour:** **[exact]**
  1. If `Sys_InputBlocked?()` is non-zero (a short period after the
     system resumes), call `Input_Reset()` and return.
  2. If `inputSkip` is non-zero, clear it and return.
  3. For player 0: `anyPressed[0]` = 0. Then for each action `i` from 0
     to 19, with `b` = `bindings[i]`:
     1. `v` = 0. If `b.buttons` ≠ −1 and `Pad_Query?(b.buttons)` is
        non-zero: `v` = 255, `actionFromStick[i]` = 0.
     2. If `b.stick` ≠ −1: `r` = `Pad_Query?(b.stick)`; if
        `b.threshold` < `r` (unsigned): `v` = (`v` OR `r`) AND 0xFF,
        `actionFromStick[i]` = 1.
     3. `old` = `actionValue[i]` (before this frame). New state: if `v`
        ≠ 0: 1 (and `anyPressed[0]` = 1) if `old` is 0, else 2. If `v` is
        0: 4 if `old` ≠ 0, else 0.
     4. `actionValue[i]` = `v`; `actionState[i]` = the new state.

### Input_Repeat (action, player) -> fire

Original: func_088454A0

- **Description:** key repeat for menu navigation: fires on the press,
  then again after `repeatDelay` frames and every `repeatRate` frames
  while held.
- **Output:** 1 to act this frame, 0 otherwise.
- **Behaviour:** with `k` = `action + player` and the state read as a
  signed byte:
  1. State 1: `repeatCounter[k]` = `repeatDelay`; return 1.
  2. State 2: subtract 1 from `repeatCounter[k]` and store it; if the
     result is greater than 0 (signed), return 0; otherwise
     `repeatCounter[k]` = `repeatRate` and return 1.
  3. Any other state: `repeatCounter[k]` = `repeatDelay`; return 0.

### Input_SetRepeatTiming (n)

Original: func_088455C0

- **Behaviour:** `repeatDelay` = 13 × `n`, `repeatRate` = 3 × `n`
  (s32, wrapping).

### Meter_Init (meter, maximum)

Original: func_088461C8

- **Inputs:** `meter`, a meter record; `maximum`, f32.
- **Behaviour:**
  1. `value` = 0.0.
  2. If option bit 8 is set (`Settings_HasOption?(globalSettings?, 8)`
     returns 1) or `meterStartsFull` is non-zero: `value` = `maximum` and
     the record's maximum = `maximum`. Otherwise only the maximum =
     `maximum`.
  3. Blend position (0x114) = 0.0; blend start (0x10C) and blend end
     (0x110) = `nominalFrameTime`; slow motion (0x118) = 0; current slot
     = 0.
  4. Every slot: active 0, phase 0, type −1, count 1, the three floats
     0.0.

### Meter_IsFull (meter) -> full

Original: func_08846288

- **Output:** u8: 0 if `value` < `maximum` (f32), else 1 (also 1 if
  either is NaN).

### Meter_Empty (meter)

Original: func_088462AC

- **Behaviour:** unless option bit 8 is set, `value` = 0.0.

### Meter_AddEvent (meter, type, amount)

Original: func_088462EC

- **Description:** records a scoring event; its message is queued and its
  effect on the meter applied later by `Meter_Update`.
- **Inputs:** `type`, s32 (0 to 9); `amount`, f32 (used by types with
  "multiply by the accumulated amount").
- **Behaviour:** **[exact]** let `E` = `meterEvents[type]`, `c` = the
  current slot number (read once).
  1. If option bit 8 is set, return. If `type` < 0 or ≥ 10, return.
  2. If slot `c` is active, its type equals `type` and `E` repeats
     multiply (byte 0x8 non-zero): if its phase is neither 0 nor 1, set
     the phase to 0 and its phase timer and hold timer to 0.0. Add 1 to
     its count (s8). Return.
  3. For `k` from 0 to 15, slot `s` = (`c` + `k`) AND 15:
     1. If `s` is not active: make it active, phase 0, type `type`,
        accumulated amount = `amount`. Return.
     2. Otherwise set its hold timer to `meterEvents[its type]`'s hold
        time **[quirk Q-108]**. If its type equals `type`: if `E`'s byte
        0x8 is 1, add 1 to its count; otherwise, if `E`'s byte 0x9 is
        non-zero, add `amount` to its accumulated amount; then return.
        If its type differs, go on with the next `k`.
  4. (All 16 slots active with other types: the event is dropped.)

### Meter_SetSlowMotion (meter, on)

Original: func_08846474

- **Inputs:** `on`, u8.
- **Behaviour:** **[exact]** if `on` equals the record's slow-motion byte,
  do nothing. Otherwise, with `p` = blend position:
  1. Blend start = ((1.0 − `p`) × blend start) + (`p` × blend end) (the
     frame time reached so far).
  2. Blend position = 0.0; blend end = `nominalFrameTime`; if `on` is
     non-zero, blend end = blend end × 0.2 (f32 0x3E4CCCCD).
  3. Slow-motion byte = `on`.

### Meter_Update (meter)

Original: func_088464E8

- **Description:** once per frame: clamps the value, drives the slow
  motion when the meter is full, and advances the current message slot.
- **Behaviour:** **[exact]** (`dt` = `frameTime`; 0.2 is the f32
  0x3E4CCCCD)
  1. If `value` > `maximum` (not `value ≤ maximum`), `value` = `maximum`.
  2. If `value` equals `maximum` (read again): `targetFrameTime` =
     ((1.0 − `p`) × blend start) + (`p` × blend end) with `p` the blend
     position; then blend position = `p` (read again) + `nominalFrameTime`
     × 4.0; if that is greater than 1.0, blend position = 1.0. Otherwise
     `targetFrameTime` = `nominalFrameTime`.
  3. Take the current slot. If it is not active or its phase is 5 or more,
     return. By phase:
     - 0: phase timer += `dt`; if it is now greater than 0.2: phase timer
       = 0.0, phase = 1.
     - 1: phase timer += `dt`; if greater than 0.2: phase timer = 0.0,
       phase = 2, and apply the event (below).
     - 2: hold timer += `dt`; if greater than the event's hold time: hold
       timer = the hold time, phase = 3.
     - 3: phase timer += `dt`; if greater than 0.2: phase timer = 0.0,
       phase = 4.
     - 4: phase timer += `dt`; if greater than 0.2: reset the slot
       (active 0, phase 0, type −1, count 1, floats 0.0), add 1 to the
       current slot number, and if it is now 16 or more (unsigned) set it
       to 0.
  4. Applying event `E` = `meterEvents[slot type]` (type read as s8):
     1. `x` = (`E.amount` × `maximum`) × 0.01 (f32 0x3C23D70A).
     2. If option bit 10 is set and the slot type is 0: `x` = `x` × 2.0.
     3. If option bit 11 is set and `E` byte 0xA is 1: `x` = `x` × 2.0.
     4. If `E` byte 0x8 is 1: `x` = `x` × ((f32(count − 1) × 0.7) + 1.0),
        with count as s8 and 0.7 the f32 0x3F333333. Otherwise, if `E`
        byte 0x9 is 1: `x` = `x` × the slot's accumulated amount.
     5. If `E` byte 0xA is non-zero: `value` = `value − x`, then if
        `value` < 0.0, `value` = 0.0. Otherwise `value` = `value + x`, then
        if `value` > `maximum` (re-read), `value` = `maximum`.

### MeterEvents_Init ()

Original: func_0884699C

- **Behaviour:** `meterStartsFull` = 0, then fill `meterEvents`:

  | # | text | amount % | 0x8 | 0x9 | 0xA | hold s |
  |---|---|---|---|---|---|---|
  | 0 | 105 | 6.0 | 1 | 0 | 0 | 1.5 |
  | 1 | 103 | 12.5 | 1 | 0 | 0 | 3.0 |
  | 2 | 104 | 22.5 | 1 | 0 | 0 | 3.0 |
  | 3 | 104 | 45.0 | 1 | 0 | 0 | 3.0 |
  | 4 | 102 | 10.0 | 1 | 0 | 0 | 2.0 |
  | 5 | 101 | 20.0 | 1 | 0 | 0 | 2.0 |
  | 6 | 107 | 30.0 | 0 | 1 | 1 | 1.0 |
  | 7 | 100 | 2.0 | 1 | 0 | 1 | 1.0 |
  | 8 | 99 | 12.0 | 1 | 0 | 1 | 1.0 |
  | 9 | 98 | 25.0 | 1 | 0 | 1 | 1.0 |

### Meter_Nothing ()

Original: func_08846B70

- **Behaviour:** does nothing.

### Meters_InitAll ()

Original: func_08846B78

- **Behaviour:** for the one meter record: `Meter_Init(meter, 100.0)`.

### Meters_UpdateAll ()

Original: func_08846BDC

- **Behaviour:** for the one meter record: `Meter_Update(meter)`.

### AttachedFx_InitPool (count)

Original: func_08846FB0

- **Behaviour:**
  1. `fxPool` = `Heap_Alloc(16, count × 0x50)` (u32, not checked);
     `fxCount` = `count`.
  2. For `i` from 0 while `i` < `fxCount` (unsigned, re-read each pass):
     record `i`'s handle (0x40) = −1.

### AttachedFx_OnFinished (record)

Original: func_08846FA4

- **Description:** given to the particle system as the "effect ended"
  callback.
- **Behaviour:** set the record's handle (0x40) to −1.

### AttachedFx_GetWorldMatrix (record, out)

Original: func_08846C84

- **Description:** the effect's world matrix: its own matrix, or its own
  matrix combined with the matrix of what it is attached to.
- **Inputs:** `out`, room for 16 f32.
- **Behaviour:** let `kind` = the attachment word AND 0xFFFF0000, compared
  as a signed 32-bit value, and `index` = the word AND 0xFFFF.
  1. If `kind` is 0x20000000: the parent matrix is the 16 f32 at offset
     0x20 of the object reached through `attachTableA[index]` (if `index`
     < `attachCountA`, unsigned; otherwise through an absent entry,
     **[quirk Q-111]**).
  2. Else if `kind` is 0x80000000: the parent matrix is
     `AttachB_GetMatrix?(index)`.
  3. Otherwise: copy the record's 16 f32 to `out` and return.
  4. Copy the parent matrix (16 f32) to a local, then call
     `Matrix_Multiply?(out, local, the record's matrix)` (another page).

### AttachedFx_UpdateTransform (record)

Original: func_08846C2C

- **Behaviour:**
  1. `m` = `AttachedFx_GetWorldMatrix(record)` into a local.
  2. `Particles_SetTransform?(1, record handle, m, a zero 3-vector)`.

## Quirks

- **Q-100, a missing font is used anyway.** `Font_Load` passes whatever
  `Res_LoadFile` returned to `Font_Relocate?`, which reads through it. With
  a missing font the original reads near address 0 and crashes. The engine
  stops with a fatal error there (the shipped data always has the five
  fonts).
- **Q-101, the fade-hold frame counter.** `fadeHold` is only counted
  while a fade is running (`fadeDuration` > 0), the counter is reset only
  while `fadeTimer` is still above 0, and it is cleared only after four
  frames at 0. The alpha does not depend on `fadeHold`; other code reads
  it. Keep the counting exactly as specified (including a counter left
  over from an earlier fade).
- **Q-102, arrow with a bad direction.** `Ui_DrawArrow` takes the vertex
  memory and draws four vertices even when `direction` is outside 0 to 3,
  without writing them: whatever was left in the frame's vertex pool is
  drawn. That garbage cannot be reproduced; the engine takes the vertex
  memory (so later allocations line up) and draws nothing, an accepted
  difference. No caller is known to pass such a direction.
- **Q-103, splash without its texture.** If the splash texture fails to
  load, the texture coordinates are not written and the null texture is
  bound; the shipped data always has the file.
- **Q-104, action index = action + player.** The binding and state arrays
  hold 20 entries and are indexed by action plus player number, not
  player × 20 + action. Only player 0 exists, so nothing overlaps.
- **Q-105, the callout table fill spills over.** `Controls_Init` fills
  0x160 bytes with 0xFF starting at `calloutText`, which is only 0xB0
  bytes long; the rest covers the first 0xB0 bytes of `callouts`. The
  fields of `callouts` 0 to 3 that are not written afterwards (padding
  bytes 1–3, the unused second segment of callouts 0, 1 and 2, and words
  0x20–0x2F of callout 3 up to offset 0xB0) are left as 0xFF bytes. Only
  matters if something reads unused fields.
- **Q-106, text tables are not checked.** `Text_Load` reads the string
  count of the loaded file without checking that it loaded. Kinds 2 (`FE_`)
  and 3 (`CS_`) have no files in the shipped data (`Data\Text` holds only
  `X_`, `FEC_`, `G1/G2_` and `M1–M38_` tables), so loading them would crash
  the original; to check whether they are ever requested.
- **Q-107, 8-byte prefix buffer.** `G%d_` and `M%d_` are formatted into
  an 8-byte buffer: a number of 6 or more digits overruns it. Real values
  are small; the engine must at least not crash.
- **Q-108, adding an event fast-forwards queued messages.** While
  `Meter_AddEvent` looks for a free slot, every active slot it passes gets
  its hold timer set to its event's full hold time, so a message still in
  phase 2 ends at its next update. This includes the slot it finally adds
  to (same type).
- **Q-109, in-place relocation of bundle files.** A `.pspptx` (and the
  `.inp`, collision and model files) found in the static bundle is
  relocated inside the bundle's memory every time it is loaded: a second
  load of the same file would add the base address twice. A `.tga` found
  there is converted and the `Heap_Free` of its data does nothing. To
  verify whether any file is loaded twice from the bundle.
- **Q-110, UI textures are forgotten, not freed.**
  `Ui_ReleaseControlTextures` and `Ui_Shutdown` clear the texture
  pointers without freeing the textures (only the materials are freed).
  The memory stays allocated until the heap goes away.
- **Q-111, attached effect with a bad index.** With attachment kind
  0x2000 and an index not below the table count, the original reads
  through address 0 (crash). The engine treats it as a fatal error.
- **Q-112, Triangle also means "back".** With confirm on Cross, menu
  action 6 is bound to Circle and, through the stick slot, Triangle (a
  button code there works because `Pad_Query?` accepts button masks); a
  Triangle press also sets `actionFromStick[6]` to 1. With confirm on
  Circle, Triangle does nothing in menus.

## Open questions

- All `?` functions: their own pages (graphics, audio, pad, timing,
  particles, models, the per-state code).
- `Sys_ConfirmIsCross?` reads a byte kept by the platform layer; which
  system setting fills it (probably the "enter button" assignment) is to
  be confirmed.
- `regionIndex` is set by `Startup_B?`; only index 0 has a code. With any
  other index, `Movie_Play` and `Text_Load` would format a missing string.
- The meter: confirm it is the Justice meter, which event types are which
  actions (texts 98–107), and that the full meter's slow motion is what
  `Meter_SetSlowMotion` and `Meter_Update` produce.
- `meterStartsFull` is only ever cleared in this code; something else may
  write it through a pointer.
- `frameCallback` is set by one other function (to find out what it
  draws).
- `FrameHook_Update?` / `FrameHook_Draw?` are large per-frame functions
  (another page); their names are guesses.

## Derived from

The functions named on each entry, plus: the strings in the executable
(file names, movie names, `MOVIES/%s_%s`, `G%d_`, `All done`); the
contents of `USRDIR/MOVIES`, `Data/Text` and `Data/Fonts` in the game's
data; the constant tables written by `Controls_Init` and
`MeterEvents_Init`, extracted by replaying their stores. The callers of
these functions were read only to name them.

To check on the running game: the fade (alpha ramp and the four-frame
hold), the menu key repeat timing, the arrow orientations, the slow
motion when the meter fills, and the splash screen's three frames.
