# Game loop

How the game starts, runs frame by frame, and shuts down: the backbone every
other system hangs off. One entry per original function. Calls to functions
whose entries live on other pages use their names; a name ending in `?` is
provisional until its own entry is written.

## Data

### State object (16 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u8 | busy | 1 while the frame methods run |
| 0x04 | s32 | extraTicks | extra logic ticks per frame |
| 0x08 | pointer | methods | the state's method table |
| 0x0C | u8 | flag | used by S3 (Paused) only; see [states.md](states.md) |

Method table slots (the original uses its compiler's C++ method-table
layout, where each slot holds an adjustment for `this` and a function):

| Slot | Method |
|------|--------|
| 0x08 | Enter |
| 0x10 | Update |
| 0x18 | Draw |
| 0x20 | Exit |
| 0x28 | LateUpdate |

### State machine globals

| Name | Meaning |
|------|---------|
| current | the state running now |
| pending | the state to switch to at the end of the frame |
| previous | the state before the last switch |
| returnState | a state other code switches back to (set by several states) |
| restartFlag | u8; when set, the current state exits and re-enters |

### The 12 states

Constructed before the program starts (`States_Construct`), in this order:

| # | Name | Enter | Update | Draw | Exit | LateUpdate |
|---|------|-------|--------|------|------|------------|
| S0 | Boot | default | default | default | default | Boot_LateUpdate |
| S1 | LevelSetup | S1_Enter | S1_Update | S1_Draw | default | S1_LateUpdate |
| S2 | InGame | own | own | own | default | own |
| S3 | Paused | own | own | own | own (empty) | own |
| S4 | LevelUnload | default | own | default | default | own |
| S5 | LevelStart | own | own | own | own (empty) | own |
| S6 | SaveDialog? | own | own | own | own | own (empty) |
| S7 | MissionMessage? | own | own | own | own (empty) | own |
| S8 | MissionResult | own | own | own | own (empty) | own (empty) |
| S9 | FrontendStart | S9_Enter | S9_Update | S9_Draw | default | S9_LateUpdate |
| S10 | Frontend | default | own | own | default | default |
| S11 | FrontendEnd | default | own | default | default | default |

"default" is one of the shared empty methods (`State_Default*`); "own" has
an entry on [states.md](states.md). Names with `?` are less certain (see
the open questions there): S6 pauses audio and draws nothing while the PSP
system dialog shows, and S7 shows the mission handler's message over the
frozen world.

## Functions

### Platform_MainThread (argumentBytes, argumentData)

Original: func_08969858

PSP SDK start-up code, run as the program's main thread. It splits the
argument block into at most 20 NUL-separated strings, runs the C runtime's
initialisation, calls `Game_Main(count, strings)` and exits with its result.

The PC engine replaces it with its own `main`, which passes the program's
arguments to `Game_Main` and exits with its result. Nothing else in it is
game behaviour.

### Game_Main (argumentCount, arguments) -> exit code

Original: func_08845F90

- **Description:** the game's main function: early set-up, the build
  banner, then the whole run.
- **Inputs:** the argument count and list.
- **Output:** the result of `Game_Run` (always 0).
- **Behaviour:** **[exact]** order:
  1. Call `Sys_EarlyInit`.
  2. Allow the current thread to use the PSP's vector unit (PSP only; the
     PC engine does nothing here).
  3. Print the ten banner lines below to the debug output, one print per
     line, in order.
  4. Call `Game_Run` with the arguments and return its result.

The ten lines, exactly as printed (each ends with a line break; the first
also starts with one and the last has an extra one):

```text

*****************************************
*** Title        : Pursuit Force
*** Platform     : PSP
*** Product Code : UCUS98640
*** Version      : 1.00
*** Revision     : 14
*** Build Date   : Dec 15 2005 (12:19:36)
*****************************************
*** Copyright (c) 2005 Bigbig Studios ***
*****************************************

```

The version line is the format `%d.%02d` with 1 and 0; the revision is the
number 14. The output goes to the debug console only; the engine may log it.

### Game_Run (argumentCount, arguments) -> 0

Original: func_08845E08

- **Description:** starts every subsystem, runs the frame loop until the
  state machine ends, then shuts everything down.
- **Inputs:** the argument count and list.
- **Output:** always 0.
- **Reads / changes:** keeps a handle to the static data bundle for the
  whole run; sets the "game started" flag.
- **Behaviour:** every step, in exactly this order **[exact]**:
  1. Call `System_Init`.
  2. Call `Sys_Startup` with the argument count and list (it ignores them).
  3. Call `Splash_Show` with a small local record (it ignores it).
  4. Get a context from `Archive_GetMain` and open the bundle
     `Data\StaticData.stf` with it (`Bundle_Open`, file system page). Keep
     the handle until step 15.
  5. Call `SharedData_Load`, `Session_Init`, `Controls_Init`, `Input_Reset`.
  6. Call `Font_Load` five times, with 0, 1, 2, 3 and 4.
  7. Call `Ui_Init`, `MemoryCard_Init`, `GameSettings_SetDefaults`.
  8. Start the state machine (`StateMachine_Init`) with Boot (S0) as the
     first state and S4 as the return state.
  9. Set the "game started" flag to 1.
  10. Load `Data\GameData.inp`, then `Data\Missions.inp`, then
      `Data\Race.inp`.
  11. Call `Heap_DebugHook` with (0, 0), then `Bundle_Release` with 0 (it forgets the static data bundle without freeing it; step 15 frees it).
  12. Run frames: call `StateMachine_StepFrame`; while it returns non-zero,
      let the platform process its events (on the PSP: power and exit
      callbacks) and call it again.
  13. Call `Heap_DebugHook` with (0, 0) again.
  14. Call `MemoryCard_Shutdown`, `Ui_Shutdown`, `Fonts_Unload`,
      `Controls_Shutdown`, `Session_Free`, `SharedData_Unload`, in that order.
  15. Free the static data bundle (`Heap_Free`, file system page).
  16. Call `Sys_Shutdown`.
  17. Return 0.

Paths are written with backslashes, as in the original; the file system
page says how they map.

### StateMachine_Init (first, returnTo)

Original: func_088F5828

- **Description:** sets the starting state and the return state.
- **Inputs:** `first` and `returnTo`, two states.
- **Reads / changes:** writes `current`, `pending`, `returnState`.
- **Behaviour:**
  1. Make `first` the current state (`StateMachine_SetCurrent`).
  2. Make `first` the pending state (`StateMachine_SetPending`).
  3. Set `returnState` to `returnTo`.

Because `current` and `pending` start out equal, the first state's Enter is
never called. Boot's Enter is the empty default, so nothing is lost.

### StateMachine_StepFrame () -> 1 to keep running, 0 to end

Original: func_088F5868

- **Description:** runs one frame of the current state and, at the end of
  the frame, switches state if a switch was requested.
- **Output:** 0 when the game should end, else 1.
- **Reads / changes:** `current`, `pending`, `previous`, `restartFlag`, and
  the current state's `busy` field.
- **Behaviour:** **[exact]** the whole procedure, in this order:
  1. Set the current state's `busy` to 1.
  2. Call the current state's Update, then its Draw, then its LateUpdate.
  3. Set the current state's `busy` to 0.
  4. Run the extra ticks: with a counter starting at 0, while the counter is
     less than the current state's `extraTicks` (a signed comparison, read
     again on every pass), call Update and then LateUpdate, and add 1 to the
     counter. **[quirk Q-005]**
  5. If `pending` differs from `current`, or `restartFlag` is non-zero:
     1. Clear `restartFlag`.
     2. Call the current state's Exit.
     3. Set `previous` to `current`, then `current` to `pending`.
     4. If `current` is now none, return 0.
     5. Call the new current state's Enter.
  6. Return 1.

Every use of "the current state" above reads `current` again, so a method
that changes `current` directly changes which state the following calls go
to. A state that requests a switch during Update still gets its Draw and
LateUpdate that frame.

### StateMachine_SetCurrent (state)

Original: func_088F59EC

- **Behaviour:** set `current` to `state`.

### StateMachine_SetPending (state)

Original: func_088F59F8

- **Behaviour:** set `pending` to `state`. This is how states request a
  switch.

### States_Construct ()

Original: func_088F5A04

- **Description:** prepares the 12 state objects. Runs before the program
  starts (a static constructor).
- **Behaviour:** for each state, in the order of the state table: set `busy`
  to 1, `extraTicks` to 0, and its method table to that state's methods.

### State_DefaultEnter, State_DefaultUpdate, State_DefaultDraw, State_DefaultExit, State_DefaultLateUpdate

Original: func_089CD184
Original: func_089CD18C
Original: func_089CD194
Original: func_089CD19C
Original: func_089CD1A4

- **Behaviour:** five separate functions, each doing nothing.

### Boot_LateUpdate ()

Original: func_088F5B5C

- **Behaviour:** request a switch to S9 (FrontendStart) with
  `StateMachine_SetPending`.

### S1_Update, S1_Draw

Original: func_088F5B7C
Original: func_088F5B84

- **Behaviour:** each does nothing.

### S1_LateUpdate ()

Original: func_088F5B8C

- **Behaviour:** request a switch to S5 with `StateMachine_SetPending`.

### S1_Enter ()

Original: func_088F5BAC

- **Description:** prepares the game for a level when S1 starts.
- **Behaviour:** **[exact]** order:
  1. Call `Vram_InitLayout` (platform page).
  2. Ask `Loader_GetPending?` for a pending loader job; if there is one,
     run it with `Loader_Run?`.
  3. Call `Gfx_SetDisplayParameter?` with the value at offset 0x340 of the
     global settings record (`globalSettings?`).
  4. Set `returnState` to S4.
  5. Call `Level_Begin?` with S4.
  6. Set `levelPhase?` to 0 and `levelFlag?` (a byte) to 1.
  7. Call `Level_ScreenCapture?` with 1 (it leads to `Screen_CopyToCapture`,
     platform page), then `Level_SetupStep?`, then `Level_ScreenCopy?` (it
     leads to `Screen_CopyToOtherBuffer`), then `VramPool_Upload` (platform
     page). `VramPool_Upload` coming last repairs the texture pool that the
     screen copies overwrite (**[quirk Q-507]**).

Names ending in `?` are provisional; their own entries settle them.

### S9_Update, S9_Draw

Original: func_08968878
Original: func_08968880

- **Behaviour:** each does nothing.

### S9_LateUpdate ()

Original: func_08968888

- **Behaviour:** request a switch to S10 with `StateMachine_SetPending`.

`S9_Enter` is specified on the frontend page.

## Quirks

- **Q-005, extra ticks never used.** `StateMachine_StepFrame` runs
  `extraTicks` additional logic-only ticks per frame, but no code found so
  far changes `extraTicks` from 0, so they never run (to verify). Keep the
  loop exactly as specified.

## Open questions

- The `?` calls: their own entries.
- The frame rate and how a frame waits for the display: rendering and timing
  page. The loop itself has no timing; each pass is one frame.

## Derived from

The functions named on each entry, plus the banner strings and data file
names read from the executable's data.
