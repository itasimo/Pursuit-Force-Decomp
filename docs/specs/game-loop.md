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
| 0x0C | – | | unused |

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
| S1 | LevelSetup? | S1_Enter | S1_Update | S1_Draw | default | S1_LateUpdate |
| S2 | | own | own | own | default | own |
| S3 | | own | own | own | own (empty) | own |
| S4 | | default | own | default | default | own |
| S5 | InMission? | own | own | own | own (empty) | own |
| S6 | | own | own | own | own | own (empty) |
| S7 | | own | own | own | own (empty) | own |
| S8 | MissionResult? | own | own | own | own (empty) | own (empty) |
| S9 | FrontendStart | S9_Enter | S9_Update | S9_Draw | default | S9_LateUpdate |
| S10 | Frontend? | default | own | own | default | default |
| S11 | FrontendEnd | default | own | default | default | default |

"default" is one of the shared empty methods (`State_Default*`); "own" has
an entry on the state's page (to be written). Names with `?` are guesses
from the messages and files each state uses: S1 creates the level's object
handlers, S5 uses the mission handler and music streams, S8 plays the win or
lose music, S9 prints "Begin frontend" and S11 "End frontend".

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

```
Sys_EarlyInit?()
Platform_EnableVectorUnit(current thread)             (PSP only; the PC has nothing to do)
Debug_Print(line 1) … Debug_Print(line 10)            [exact: order]
return Game_Run(argumentCount, arguments)
```

The ten lines, exactly as printed (each ends with a line break; the first
also starts with one and the last has an extra one):

```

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

```
Sys_Init?()
Args_Init?(argumentCount, arguments)
Startup_FillRecord?(local record)
context = StaticData_Context?()
staticData = Bundle_Open("Data\StaticData.stf", context)     (kept for the whole run)
Startup_A?()
Startup_B?()
Startup_C?()
Startup_D?()
Channel_Init?(0)
Channel_Init?(1)
Channel_Init?(2)
Channel_Init?(3)
Channel_Init?(4)
Startup_E?()
Startup_F?()
Startup_G?()
StateMachine_Init(S0 Boot, S4)
gameStartedFlag? = 1
GameData_Load("Data\GameData.inp")
Missions_Load("Data\Missions.inp")
Race_Load("Data\Race.inp")
Frame_Prepare?(0, 0)
Frame_Begin?(0)
while StateMachine_StepFrame() != 0:
    Platform_RunCallbacks()                                   (PSP: power and exit events)
Frame_Prepare?(0, 0)
Shutdown_A?()
Shutdown_B?()
Shutdown_C?()
Shutdown_D?()
Shutdown_E?()
Shutdown_F?()
Bundle_Close(staticData)
Shutdown_G?()
return 0
```

**[exact]**: every call, in this order. Paths are written with
backslashes, as in the original; the file system page says how they map.

### StateMachine_Init (first, returnTo)

Original: func_088F5828

```
StateMachine_SetCurrent(first)
StateMachine_SetPending(first)
returnState = returnTo
```

Because `current` and `pending` start out equal, `first.Enter()` is never
called. Boot's Enter is the empty default, so nothing is lost.

### StateMachine_StepFrame () -> 1 to keep running, 0 to end

Original: func_088F5868

```
current.busy = 1
current.Update()
current.Draw()
current.LateUpdate()
current.busy = 0
i = 0
while i < current.extraTicks:                            [quirk Q-005] (signed)
    current.Update()
    current.LateUpdate()
    i = i + 1
if pending != current or restartFlag != 0:
    restartFlag = 0
    current.Exit()
    previous = current
    current = pending
    if current is none: return 0
    current.Enter()
return 1
```

**[exact]**: the whole procedure. Every use of `current` reads the global
again, so a method that changes `current` directly changes which state the
following calls go to. `extraTicks` is read again for every pass of the
loop. The switch happens at the end of the frame: a state that sets
`pending` in Update still gets its Draw and LateUpdate that frame.

### StateMachine_SetCurrent (state)

Original: func_088F59EC

```
current = state
```

### StateMachine_SetPending (state)

Original: func_088F59F8

```
pending = state
```

### States_Construct ()

Original: func_088F5A04

Runs before the program starts (a static constructor). For each of the 12
states, in the order of the table above:

```
state.busy = 1
state.extraTicks = 0
state.methods = that state's method table
```

### State_DefaultEnter, State_DefaultUpdate, State_DefaultDraw, State_DefaultExit, State_DefaultLateUpdate

Original: func_089CD184
Original: func_089CD18C
Original: func_089CD194
Original: func_089CD19C
Original: func_089CD1A4

Five separate functions, each doing nothing.

### Boot_LateUpdate ()

Original: func_088F5B5C

```
StateMachine_SetPending(S9 FrontendStart)
```

### S1_Update, S1_Draw

Original: func_088F5B7C
Original: func_088F5B84

Each does nothing.

### S1_LateUpdate ()

Original: func_088F5B8C

```
StateMachine_SetPending(S5)
```

### S1_Enter ()

Original: func_088F5BAC

```
Gfx_SetupVramLayout?()
job = Loader_GetPending?()
if job exists: Loader_Run?(job)
Gfx_SetDisplayParameter?(globalSettings?.field at 0x340)
returnState = S4
Level_Begin?(S4)
levelPhase? = 0
levelFlag? = 1
Audio_Phase?(1)
Audio_PhaseNext?()
Audio_WaitReady?()
Gfx_AfterSetup?()
```

**[exact]**: order. The provisional names follow what each call visibly
touches (video memory addresses, a loader job, audio); their own entries
settle them.

### S9_Update, S9_Draw

Original: func_08968878
Original: func_08968880

Each does nothing.

### S9_LateUpdate ()

Original: func_08968888

```
StateMachine_SetPending(S10)
```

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
