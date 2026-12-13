# Game loop

How the game starts, runs frame by frame, and shuts down. This is the
backbone every other system hangs off. Subsystem pages (file system, memory,
rendering, input, audio, frontend…) specify what each step below does.

## Program flow

```
run game (arguments):
    initialise the C runtime and memory heap            (platform: see below)
    print the build banner to the debug output          (see Banner)
    startup sequence                                    (see Startup)
    while step frame():                                 [exact: one step per pass]
        let the system run its callbacks                (PSP power/exit events)
    shutdown sequence                                   (see Shutdown)
```

The PSP-specific parts (the SDK starting a "user_main" thread, thread
priorities, the firmware's callback processing) have no PC equivalent. The PC
engine replaces them with its window and event handling, and must not change
the order of the game's own steps.

### Banner

At startup the game prints this banner to its debug output. It isn't visible
to players; the engine may log it.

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

(Version is printed with the format `%d.%02d` from the numbers 1 and 0.)

## Startup

The startup sequence runs these steps in this order **[exact]**. Each step is
specified on the page of its subsystem (to be written). The steps that are
already identified:

1. A base-systems step.
2. A step that receives the program arguments (on the PSP, the program path).
3. A step that fills a small temporary record (purpose to be specified).
4. Open `Data\StaticData.stf` (the permanent data bundle, see
   [../formats/stf.md](../formats/stf.md)) and keep a handle to it for the
   whole run.
5. Subsystem initialisation, in order: four steps, then one subsystem's
   set-up run for channels 0, 1, 2, 3 and 4, then three more steps.
6. Set up the state machine (see below): the current state and the pending
   state become **Boot**; the "return" state becomes **S4**.
7. Set a global flag to 1 (meaning to be specified).
8. Load `Data\GameData.inp`, `Data\Missions.inp`, `Data\Race.inp` (see
   [../formats/inp.md](../formats/inp.md)), in that order.
9. Two calls that prepare the first frame.

Paths use backslashes in the original; the engine maps them onto its virtual
file system (milestone 1).

## Shutdown

After the loop ends, the game runs a fixed sequence of shutdown steps (to be
specified with their subsystems), releases the `StaticData.stf` handle near
the end, and returns 0. The step from startup item 9 that takes (0, 0) runs
again first.

## State machine

The game is always in one **state**: boot, frontend, loading, in-game and so
on. There is a fixed set of 12 states, each a small object:

| Field | Meaning |
|-------|---------|
| busy | 1 while the state's per-frame methods run, else 0 |
| extra ticks | number of additional logic ticks per frame (see Step frame) |
| methods | enter, update, draw, exit, late update |

Every state starts with busy = 1 and extra ticks = 0 (set before the program
starts).

Three global references:

- **current**: the state running now.
- **pending**: the state to switch to. A state requests a switch by setting
  `pending`, usually in its late update.
- **previous**: the state that ran before the last switch.

There is also a **return** state reference and a **restart** flag (below).

### Step frame

```
step frame () -> keep running (yes/no):                      [exact: whole procedure]
    current.busy = 1
    current.update()
    current.draw()
    current.late update()
    current.busy = 0
    repeat current.extra ticks times:                       [quirk Q-005]
        current.update()
        current.late update()
    if pending != current or the restart flag is set:
        restart flag = 0
        current.exit()
        previous = current
        current = pending
        if current is none: return no                       (the game ends)
        current.enter()
    return yes
```

Notes:

- The switch happens at the **end** of a frame. A state that sets `pending`
  in its update still gets its draw and late update in that same frame.
- The restart flag makes a state exit and re-enter itself (`pending` ==
  `current`).
- `enter` of the very first state (Boot) is never called, because current
  and pending start out equal. Boot's enter does nothing, so this has no
  effect.

### The states

The states are numbered in the order the game constructs them. Names are
provisional until each state's page is written.

| # | Name | Enter | Update | Draw | Exit | Late update |
|---|------|-------|--------|------|------|-------------|
| S0 | Boot | – | – | – | – | pending = S9 |
| S1 | Level setup? | heavy setup, sets return = S4 | – | – | – | pending = S5 |
| S2 | | yes | yes | yes | – | yes |
| S3 | | yes | yes | yes | – | yes |
| S4 | (return target) | – | yes | – | – | yes |
| S5 | In mission? | yes | yes | yes | – | yes |
| S6 | | yes | yes | yes | yes | – |
| S7 | | yes | yes | yes | – | yes |
| S8 | Mission result? | yes | yes | yes | – | – |
| S9 | Frontend start | sets return = S11, then more set-up | – | – | – | pending = S10 |
| S10 | Frontend? | – | yes | yes | – | – |
| S11 | Frontend end | – | yes | – | – | – |

"–" means the method does nothing. Names with "?" are guesses from the
messages and file names each state uses: S1 creates the level's object
handlers (AI, cameras, characters, cut-scenes…), S5 uses the mission handler
and music streams, S8 plays the win or lose music, S9 prints "Begin frontend"
and S11 "End frontend". Each state's own page will settle its name.

## Quirks

- **Q-005, extra ticks never used.** Every state has an "extra ticks"
  counter, and the frame step runs that many additional logic-only ticks.
  No code ever changes it from 0, so the extra ticks never run (to verify on
  the original). The engine keeps the loop exactly as specified; it isn't
  dead code to delete, because a later spec may find a writer.

## Open questions

- What each startup step does (subsystem pages).
- The frame rate and how a frame waits for the display (rendering/timing
  page). The loop itself has no timing: each pass is one frame.
- Each state's methods (one page per state).

## Derived from

The research side studied the module entry point and main thread
(`func_08969858`), the game's main (`func_08845F90`, `func_08845E08`), the
state machine (`func_088F5828`, `func_088F5868`, `func_088F59EC`,
`func_088F59F8`), the state construction (`func_088F5A04`), the Boot and S1
state methods (`func_088F5B5C`–`func_088F5BAC`), and the default empty
methods (`func_089CD184`–`func_089CD1A4`). The banner strings and data file
names were read from the executable's data.
