# Platform layer: system services, timers, textures and video memory

The code at the end of the game's own code area that sits between the game
and the PSP: system set-up and shutdown, the power, exit and disc (UMD)
event handlers, the "volatile" extra memory block, system settings
(language, date format, confirm button), the clock, a microsecond timer,
and the texture helpers that talk to the PSP's graphics chip (the GE): the
texture object, the `.tga` texture loader, texture state commands, the
video memory (VRAM) texture pool and screen copies. One entry per original
function. *When* they are called belongs to the pages of their callers.

Each entry says which parts are **PSP-only** (the PC engine replaces them
with its own platform code and keeps only the observable result) and which
are **game behaviour** (the engine reproduces them exactly). As a rule of
thumb: callbacks, volatile memory, power locks and GE command words are
PSP-only; the TGA decoding rules, palette maths, timer arithmetic, the
vertex-format stride rules and every value handed back to game code are game
behaviour.

## Data

All integers little-endian. "Debug print" means `Lib_Printf`
([files.md](files.md)); its output only reaches the debug console.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Meaning, and what the PC engine does |
|---------------|---------------------------------------|
| exit / power / UMD callbacks | the OS tells the game it must quit, that the console suspends or resumes, or that the disc changed. PC: a quit request (window closed) runs the exit handler's effects; suspend/resume and disc events never happen (see each entry). |
| volatile memory lock / unlock | an extra 4 MB block the game may use while it holds a lock; it loses the lock (and the contents) on suspend. PC: a plain fixed block allocated once, never lost. |
| power lock / unlock | forbids suspending (used around saving). PC: only the flag is kept. |
| vertical blank count | a counter that goes up 60 times a second with the display refresh. PC: the engine's frame counter at 60 Hz. |
| real-time clock "current tick" | microseconds since a fixed epoch, 64-bit. PC: a monotonic microsecond clock; only its low 32 bits are used. |
| system parameters | console settings (language, date format, which button confirms). PC: engine settings, with the defaults given below. |
| FPU control register | rounding mode and floating-point exception enables. PC: nothing (round-to-nearest, no traps is the default). |
| GE command words | 32-bit commands appended to the current display list: top 8 bits the command, low 24 bits its argument. PC: the renderer sets the equivalent state. The words are listed so that the meaning of every texture field is exact. |
| VRAM | 2 MB of video memory starting at the address the GE reports (`vramBase`). PC: the renderer owns its own surfaces; the layout below only matters where game code sees the addresses. |

GE commands used on this page (argument bits as the GE defines them):

| Cmd | Name | Argument used here |
|-----|------|--------------------|
| 0x1E | texture enable | 1 on, 0 off |
| 0xA0 | texture 0 address | low 24 bits of the pixel address |
| 0xA8 | texture 0 buffer width | bits 16–19: address bits 24–27; bits 0–15: buffer width in pixels |
| 0xB0 / 0xB1 | palette address | low 24 bits / bits 24–27 at bits 16–19 |
| 0xB8 | texture 0 size | bits 8–11: log2 height; bits 0–3: log2 width |
| 0xC0 | texture mapping mode | low bits: mode |
| 0xC1 | texture shade sources | 0x000100 here |
| 0xC2 | texture mode | 0x000001 here: swizzled, no extra mip levels, one palette |
| 0xC3 | texture pixel format | the format number |
| 0xC4 | palette load | number of 8-entry blocks: 0x20 (256 entries) or 0x02 (16) |
| 0xC5 | palette mode | 0x00FF00 + palette entry format: shift 0, mask 0xFF, start 0 |
| 0xC6 | texture filter | bits 8–15: magnification; bits 0–7: minification |
| 0xC7 | texture wrap | bits 8–15: V mode; bits 0–7: U mode |
| 0xC8 | texture level mode | bits 16–23: bias; bits 0–1: mode |
| 0xC9 | texture function | bit 16: colour doubling; bit 8: use texture alpha; bits 0–2: function |
| 0xCB | texture cache flush | 0 |

Pixel format numbers (texture field 0x12): 0 = RGB 5:6:5, 1 = RGBA 5:5:5:1,
2 = RGBA 4:4:4:4, 3 = RGBA 8:8:8:8, 4 = 4-bit palette index, 5 = 8-bit
palette index, 6 = 16-bit index, 7 = 32-bit index. A 32-bit pixel is stored
as the word `A<<24 | B<<16 | G<<8 | R`.

**Swizzled layout.** Texture pixels are stored the way the GE reads them
fastest: the image (row length `rowBytes` bytes) is cut into bands of 8
rows; each band is cut into blocks 16 bytes wide; a band is stored block by
block from left to right, each block as its 8 rows of 16 bytes one after
the other. `Texture_Swizzle` produces it. The PC renderer must undo it (or
never do it) when uploading, but game data that reaches the GPU has this
layout, including the quirks of `Texture_Swizzle`.

### Texture object (0x20 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | pixels | swizzled pixel data (level 0, then the mip levels), or none |
| 0x04 | ptr | palette | palette (32-bit entries), or none |
| 0x08 | u32 | — | not used on this page |
| 0x0C | u16 | width | in pixels |
| 0x0E | u16 | height | in pixels |
| 0x10 | u16 | bufferWidth | 1 << floorLog2(width) |
| 0x12 | u8 | format | pixel format number (default 3) |
| 0x13 | u8 | paletteFormat | palette entry format (default 3 = 8:8:8:8) |
| 0x14 | u8 | function | texture function (default 0 = modulate) |
| 0x15 | u8 | — | default 1; not used on this page |
| 0x16 | u8 | wrapU | default 0 (repeat) |
| 0x17 | u8 | wrapV | default 0 |
| 0x18 | u8 | mapMode | default 0 |
| 0x19 | u8 | bitsPerPixel | 4, 8, 16, 24 or 32 (default 32); decides the data sizes below |
| 0x1A | u8 | levelBias | default 0 |
| 0x1B | u8 | stateDirty | set to 1 when pointers change (VRAM pool), cleared by `Texture_EmitState` |
| 0x1C | u8 | minFilter | default 7 (linear, mipmaps linear) |
| 0x1D | u8 | magFilter | default 1 (linear) |
| 0x1E | u8 | mipLevels | extra mip levels stored after level 0: 0 or 3 |
| 0x1F | u8 | levelMode | default 0 |

**Data sizes by `bitsPerPixel`** (used by `Texture_SerializedSize` and
`Texture_Serialize`; `w`, `h` are `width`, `height` as unsigned 16-bit
values, products in s32):

| bitsPerPixel | pixel bytes | palette bytes |
|--------------|-------------|---------------|
| 4 | (w × h) / 2 (signed division, rounds toward 0) | 0x40 |
| 8 | w × h | 0x400 |
| 16 | w × h × 2 | 0 |
| 24 | w × h × 3 | 0 |
| 32 | w × h × 4 | 0 |
| anything else | 0 | 0 |

### Texture globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| texturingAllowed | u8 | 1 | when 0, `Texture_EmitState` only switches texturing off. Written outside this page. |
| textureDefaultsSet | u8 | 0 | set by `Gfx_SetTextureDefaults`, cleared by `Gfx_ClearTextureDefaultsFlag`; read outside this page |
| drawBufferOffset | u32 | 0 | offset in VRAM of one of the two frame buffers: 0 or 0x88000. Maintained by the display code (outside this page). The "other" buffer is the one at 0x88000 when this is 0, else at 0. |
| fastScreenCopy | u8 | – | when set, `Screen_CopyToCapture` copies with the GE instead of the CPU. Outside this page. |

### VRAM layout

| VRAM offset | Size | Use |
|-------------|------|-----|
| 0x000000 | 0x88000 | frame buffer (512 × 272 × 4 bytes) |
| 0x088000 | 0x88000 | frame buffer |
| 0x110000 | 0x44000 | depth buffer (512 × 272 × 2) |
| 0x154000 | 0x10000 | capture texture (`Gfx_CaptureScreenRegion`); the full-screen copies write 0x88000 bytes here, see Q-507 |
| 0x164000 | 0x9B000 | texture pool, up to 0x1FF000 |

### VRAM texture pool

| Name | Type | Meaning |
|------|------|---------|
| vramBase | u32 | VRAM start address |
| poolStart | u32 | vramBase + 0x164000 |
| poolEnd | u32 | vramBase + 0x1FF000 |
| poolNext | u32 | next free address in the pool |
| poolCount | u32 | entries in use, at most 512 |
| poolEntries | 512 × 0x14 bytes | see below |

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the texture object |
| 0x04 | ptr | its pixel pointer before it was moved into VRAM |
| 0x08 | ptr | its palette pointer before |
| 0x0C | u32 | pixel bytes reserved |
| 0x10 | u32 | palette bytes reserved |

### System globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| exitCallback, powerCallback, umdCallback | s32 | | the three PSP callback ids (PSP-only) |
| umdEvent | s32 | | the event `File_HandleError` waits on ([files.md](files.md)) |
| umdPresent, umdReady | u8 | 0 | read by `Umd_IsReady`. On PC both are 1. |
| umdChanged | u8 | 0 | set when the disc reports "changed media"; not read on this page |
| lastPowerInfo | u32 | 0 | power flags of the previous power event |
| powerBusy | u8 | 0 | re-entrancy guard of the power handler |
| suspended | u8 | 0 | 1 between "suspending" and "resume complete" |
| crossConfirms | u8 | 1 | 1: the × button confirms (USA default); 0: ○ confirms |
| powerLocked | u8 | 0 | 1 while `Power_Lock` holds the lock |
| delayActive | u8 | 0 | a post-event delay is running |
| delayStart | u32 | 0 | vertical blank count when it started |
| delayFrames | u32 | 0 | its length in vertical blanks |
| resumedFlag | u8 | 0 | set to 1 by `Volatile_Restore`; read outside this page |
| volatileBase | u32 | 0 | start of the locked volatile block, 0 when not locked |
| volatileSize | u32 | 0 | its size in bytes |

**Volatile allocations** (table of 4, 0x10 bytes each, kept sorted by
address with used entries first):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | address of the allocation; 0 = entry unused |
| 0x04 | u32 | size, a multiple of 64 |
| 0x08 | function | called as `callback(address, user, releasing)` when the block is lost (1) or restored (0); may be none |
| 0x0C | u32 | user value passed to it |

### Timer (0x0C bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | low 32 bits of the clock (microseconds) at the last update |
| 0x04 | u32 | elapsed microseconds (resettable) |
| 0x08 | u32 | total microseconds since `Timer_Start` |

### Vertex format (0x0C bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | bytes per vertex |
| 0x04 | u32 | the format flags it was built from |
| 0x08 | u32 | the GE vertex type word |

## Functions

### System_Init ()

Original: func_089B4508

- **Description:** platform set-up; the first call of `Game_Run`
  (`Sys_Init?` on [game-loop.md](game-loop.md)).
- **Reads / changes:** the volatile table, the callback ids, `umdEvent`,
  `lastPowerInfo`, `umdPresent`, `umdReady`, `umdChanged`, `suspended`,
  `crossConfirms`.
- **Behaviour:** in this order **[exact]**:
  1. (PSP-only) Set the controller to analog sampling mode and the default
     sampling cycle.
  2. (PSP-only) Read the FPU control register, clear bits 0x00000F81
     (rounding-mode bit 0 and the five exception-enable bits), write it
     back. PC: nothing.
  3. Clear all four volatile allocation entries (every word 0).
  4. (PSP-only) Create the callbacks "Exit" (`ExitCallback`),
     "SystemCallback" (`PowerCallback`) and "UMDCallback" (`UmdCallback`),
     keep their ids, and register them as the exit callback, power callback
     slot 0 and the disc callback.
  5. Set `lastPowerInfo` to 0 and `umdPresent`, `umdReady`, `umdChanged` to 0.
  6. Create the event `umdEvent` ("UMDEvent", all bits clear).
  7. Call `Volatile_Lock`, then set `suspended` to 0.
  8. Read the system setting "confirm button". Set `crossConfirms` to 1,
     then to 0 only if the read succeeded **and** the value is 0 (○
     confirms). PC: an engine setting; default 1.

### System_Shutdown ()

Original: func_089B4680

- **Description:** undoes `System_Init` at shutdown. PSP-only.
- **Behaviour:** delete `umdEvent`; unregister power callback slot 0;
  delete the power callback; unregister the disc callback; delete the disc
  callback. The exit callback is left registered. PC: nothing.

### ExitCallback (arg1, arg2, arg3) -> 0

Original: func_089B44C4

- **Description:** called by the OS when the user quits from the home menu.
- **Behaviour:**
  1. Debug print `ExitCallback()` and a line break (format `%s()\n`).
  2. Remove the vertical-blank interrupt handler (`VBlank_SetHandler?`
     with no handler).
  3. End the program at once (PSP: exit to the system menu).
  4. (Not reached.) Return 0.

PC: when the user closes the window, the engine does steps 1–3 (stop its
vertical-blank hook, exit immediately). Nothing is saved or shut down.

### PowerCallback (count, powerInfo, arg) -> 0

Original: func_089B4150

- **Description:** PSP power events: power switch, suspend, resume.
  PSP-only as a whole; the engine only needs the effects listed for PC.
- **Inputs:** `count` s32; `powerInfo` u32 flags.
- **Behaviour:** **[exact]**:
  1. If bit 31 of `powerInfo` (power switch moved) is set: `delayStart` =
     current vertical blank count, `delayFrames` = 120, `delayActive` = 1.
     This happens even when step 2 returns early.
  2. If `powerBusy` is non-zero, return 0.
  3. `powerBusy` = 1. Let `newBits` = `powerInfo` AND NOT `lastPowerInfo`;
     then `lastPowerInfo` = `powerInfo`.
  4. Debug print `Callback %d 0x%08x ` with `count`, `powerInfo`.
  5. The first that applies:
     - `newBits` has 0x10000 (suspending): print `[SUSPENDING]\n`; call
       `Volatile_Release`, then `Volatile_Unlock`; `suspended` = 1.
     - has 0x20000 (resuming): print `[RESUMING]\n`.
     - has 0x40000 (resume complete): `suspended` = 0; call `Volatile_Lock`,
       then `Volatile_Restore`; print `[RESUME_COMP]\n`; `delayStart` =
       vertical blank count, `delayFrames` = 10, `delayActive` = 1.
     - otherwise: print `[0x%08x]\n` with `newBits`, then `\n`.
  6. `powerBusy` = 0; return 0.

PC: never called (no suspend). The engine may start the 120-frame delay
when the machine wakes from sleep, but need not.

### UmdCallback (count, status, arg) -> 0

Original: func_089B42D0

- **Description:** disc status changes; keeps `umdPresent`/`umdReady` and
  the `umdEvent` bit up to date. PSP-only; on PC the flags are always 1.
- **Behaviour:** **[exact]**:
  1. Debug print `notified count [%x]\n` (`count`) and
     `***** MEDIA STATUS *****\n`.
  2. Let `bits` = `status` AND 0x3F. If `status` has any bit outside 0x3F:
     print `UMDCallback: Unknown status (%x)\n` (`status`) and go to step 4
     (no flag changes, even for known bits).
  3. Otherwise, while `bits` is non-zero, test in this order; for each set
     bit print its message with the current `bits` (before clearing),
     clear the bit, and set the flags:
     - 0x01: `UMDCallback: Ejected (%x)\n`; `umdPresent` = 0, `umdReady` = 0.
     - 0x02: `UMDCallback: Inserted (%x)\n`; `umdPresent` = 1.
     - 0x08: `UMDCallback: Device NOT ready(%x)\n`; `umdReady` = 0.
     - 0x10: `UMDCallback: Device ready (%x)\n`; `umdReady` = 1.
     - 0x04: `UMDCallback: Changed media (%x)\n`; `umdChanged` = 1.
     - 0x20: `UMDCallback: Readable (%x)\n`; `umdReady` = 1.
  4. If `umdPresent` and `umdReady` are both non-zero, set bit 0x1 of
     `umdEvent`; otherwise clear all its bits. Return 0.

### System_CrossConfirms () -> 0 or 1

Original: func_089B4840

- **Behaviour:** return `crossConfirms` (u8).

### System_GetLanguage () -> language

Original: func_089B46D0

- **Description:** the game's language number from the console language.
- **Output:** s32, from this table (console language → result). If the
  setting cannot be read, 0.

| Console | 0 Japanese | 1 English | 2 French | 3 Spanish | 4 German | 5 Italian | 6 Dutch | 7 Portuguese | 8 Russian | 9 Korean | 10 or more |
|---------|---|---|---|---|---|---|---|---|---|---|---|
| Result | 6 | 0 | 1 | 3 | 2 | 4 | 7 | 7 | 7 | 5 | 7 |

PC: the engine's language setting feeds the same table (default English →
0).

### System_GetDateFormat () -> format

Original: func_089B47DC

- **Output:** s32: the console date format: 0 (year-month-day), 1
  (month-day-year) or 2 (day-month-year). 2 if the setting cannot be read
  or has any other value. PC: a setting; for the USA version default 1.

### System_GetLocalTime (out)

Original: func_089B4784

- **Inputs:** `out`, six s32.
- **Behaviour:** read the local date and time and store year, month (1–12),
  day, hour, minute, second into `out[0]`…`out[5]` (each from an unsigned
  16-bit value).

### Volatile_Lock ()

Original: func_089B484C

- **Description:** takes the volatile memory block. PSP-only mechanism; on
  PC the block is a fixed allocation and this only sets `volatileBase`
  and `volatileSize` (4 MB) the first time.
- **Behaviour:**
  1. If `suspended` is non-zero or `volatileBase` is non-zero, return.
  2. Lock the volatile block, writing its address to `volatileBase` and
     size to `volatileSize` (the result is not checked).
  3. Debug print `[VolatileMemory:Lock]\n`, then
     `Address 0x%lx Size %d bytes (%dk)\n` with the address, the size and
     size >> 10.

### Volatile_Unlock ()

Original: func_089B48C4

- **Behaviour:** if `suspended` is 0 and `volatileBase` is non-zero:
  write back the data cache (PSP-only), debug print
  `[VolatileMemory:Unlock]\n`, unlock the block, set `volatileBase` to 0.

### Volatile_Release ()

Original: func_089B491C

- **Description:** tells every volatile user its memory is about to be lost.
- **Behaviour:** if `suspended` is 0 and `volatileBase` is non-zero: debug
  print `[VolatileMemory:Release]\n`; then for entries 0 to 3 in order, if
  the entry's address and callback are both non-zero, call
  `callback(address, user, 1)`.

### Volatile_Restore ()

Original: func_089B49B0

- **Behaviour:** if `suspended` is 0 and `volatileBase` is non-zero: debug
  print `[VolatileMemory:Restore]\n`; set `resumedFlag` to 1; then for
  entries 0 to 3, if address and callback are non-zero, call
  `callback(address, user, 0)`.

### Volatile_Alloc (size, callback, user) -> address

Original: func_089B4A50

- **Description:** first-fit allocation of part of the volatile block.
  Game behaviour (the addresses are used by game code); on PC the block
  is a fixed 4 MB allocation.
- **Inputs:** `size` u32; `callback`; `user` u32.
- **Output:** the address, or 0.
- **Behaviour:** **[exact]**:
  1. Round `size` up to a multiple of 64 (`(size + 63)` with the low 6 bits
     cleared, u32).
  2. If `volatileBase` is 0: debug print
     `System::VolatileAlloc() - Error, volatile memory is not locked!!!\n`
     and return 0.
  3. Let `candidate` = `volatileBase`. For entries `i` = 0 to 3:
     - if the entry's address is 0, choose `i`, stop;
     - else if `candidate + size` < the entry's address (unsigned, strict),
       choose `i`, stop;
     - else `candidate` = the entry's address + its size.
     If no entry was chosen, return 0.
  4. If `i` < 3, move entries `i`…2 up by one (entry 2 to 3 first, down to
     `i` to `i`+1); the old entry 3 is overwritten **[quirk Q-501]**.
  5. Entry `i` = (`candidate`, `size`, `callback`, `user`). Return
     `candidate`. There is no check against `volatileSize`
     **[quirk Q-500]**.

### Volatile_FindEntry (address) -> index

Original: func_089B410C

- **Output:** s32: the first entry 0–3 whose address equals `address`, or
  −1. (Address 0 matches an unused entry.)

### Volatile_Free (reference)

Original: func_089B4B58

- **Inputs:** `reference`, the address of a variable holding an
  allocation's address.
- **Behaviour:**
  1. `i` = `Volatile_FindEntry(*reference)`.
  2. If `i` ≥ 0: move entries `i`+1…3 down by one (if `i` < 3), then set
     all four words of entry 3 to 0.
  3. Set `*reference` to 0 (also when nothing was found).

### Power_Lock ()

Original: func_089B4C04

- **Behaviour:** if `powerLocked` is 0: forbid suspending (PSP-only) and
  set `powerLocked` to 1.

### Power_Unlock ()

Original: func_089B4C40

- **Behaviour:** if `powerLocked` is non-zero: allow suspending again
  (PSP-only) and set `powerLocked` to 0.

### PowerDelay_IsActive () -> 0 or 1

Original: func_089B4C78

- **Description:** after a power switch or resume, game code waits a few
  frames; this says whether the wait is still running.
- **Output:** u32 1 while waiting, else 0.
- **Behaviour:** **[exact]**:
  1. If `delayActive` is 0, return 0.
  2. `elapsed` = vertical blank count − `delayStart` (u32, wraps).
  3. Debug print `[delay] %d (%d)\n` with `elapsed`, `delayFrames`.
  4. If `delayFrames` < `elapsed` (unsigned): debug print
     `[delay] Done and reset.\n`; set `delayStart`, `delayFrames` to 0 and
     `delayActive` to 0; return 0.
  5. Return 1.

### List_Contains (list, count, value) -> 0 or 1

Original: func_089B4D24

- **Output:** 1 if one of the first `count` (u32) words of `list` equals
  `value`, else 0.

### List_IndexOf (unused, list, count, value) -> index

Original: func_089B51CC

- **Output:** u32: the index of the first of the first `count` words of
  `list` equal to `value`; **0** if none (same as a match at index 0).

### Math_FloorLog2 (x) -> n

Original: func_089B4D6C

- **Output:** u32: for `x` (u32) > 0 the position of its highest set bit
  (floor of log2); 0 for `x` = 0.

### Texture_Swizzle (texture, buffer, rowBytes, rows)

Original: func_089B4D94

- **Description:** converts a linear image in place to the swizzled
  layout (see Data). `texture` is not used.
- **Inputs:** `buffer`; `rowBytes`, `rows` u32.
- **Behaviour:** **[exact]** **[quirk Q-502]**:
  1. `blocks` = `rowBytes` >> 4; `bands` = `rows` >> 3. Keep a write
     position `out`, starting at `buffer`.
  2. For each band (`bands` times):
     1. Copy `rowBytes` × 8 bytes starting at `out` into a 16 384-byte
        scratch buffer.
     2. For each block `b` from 0 to `blocks` − 1, for each of the 8 rows
        `r`: copy 16 bytes from scratch offset `r` × `rowBytes` + `b` × 16
        to `out`, and advance `out` by 16.
  3. Rows beyond the last full band of 8 are left as they are.

### Texture_CopyRows4 (texture, dest, src, width, rows, unused)

Original: func_089B4EE8

- **Description:** copies a 4-bit image upside down, then swizzles it.
- **Behaviour:**
  1. `rowBytes` = `width` >> 1 (u32).
  2. For `r` = 0 to `rows` − 1: copy `rowBytes` bytes from `src` +
     `r` × `rowBytes` to `dest` + (`rows` − 1 − `r`) × `rowBytes`.
  3. `Texture_Swizzle(texture, dest, rowBytes, rows)`.

### Texture_CopyRows8 (texture, dest, src, width, rows, srcStride)

Original: func_089B4F80

- **Behaviour:**
  1. For `r` = 0 to `rows` − 1: copy `width` bytes from `src` +
     `r` × `srcStride` to `dest` + (`rows` − 1 − `r`) × `width`.
  2. `Texture_Swizzle(texture, dest, width, rows)`.

### Texture_CopyRowsRgb (texture, dest, src, width, rows, bytesPerPixel, srcStride)

Original: func_089B5020

- **Description:** converts TGA true-colour rows (stored blue, green, red
  [, alpha]) to 32-bit pixels, flipping the image vertically, then
  swizzles.
- **Inputs:** `src` points at the start of the **last** row to read (the
  first written); `width`, `rows` u32; `bytesPerPixel` 3 or 4; `srcStride`
  in pixels.
- **Behaviour:** **[exact]**:
  1. For each of `rows` rows, for each of `width` pixels: read bytes `b0`,
     `b1`, `b2` (and `b3` if `bytesPerPixel` is 4); write the u32
     `b3<<24 | b0<<16 | b1<<8 | b2` (with `b3` = 0xFF when there are only 3
     bytes) to `dest`, and advance `dest` by 4. After each row move the
     source back by (`srcStride` + `width`) × `bytesPerPixel` bytes from
     where reading stopped, i.e. to the row `srcStride` pixels before the
     one just read.
  2. `Texture_Swizzle(texture, firstDest, width × 4, rows)`.

### Texture_CollectIndices (texture, colorMap, list, entryBits, width, height) -> count

Original: func_089B5108

- **Description:** lists the distinct palette indices a colour-mapped TGA
  uses.
- **Behaviour:**
  1. Pixel indices start at `colorMap` + 0x300 if `entryBits` is 24, + 0x400
     if 32, else at `colorMap` (the colour map is assumed to hold 256
     entries) **[quirk Q-504]**.
  2. For each of the `width` × `height` (u32 product) index bytes in order:
     if `List_Contains(list, count, index)` is 0, append it (as a u32) to
     `list` and add 1 to `count` (starts at 0).
  3. Return `count`.

### Texture_EmitState (texture, list) -> list end

Original: func_089B5214

- **Description:** writes the GE commands that select `texture` into a
  display list. PC: the renderer binds the texture with the same settings;
  the meanings are in the GE command table in Data.
- **Output:** the address after the last word written.
- **Behaviour:** **[exact]**:
  1. If `texturingAllowed` is 0 or `pixels` is none: write `0x1E000000`
     (texturing off), set `stateDirty` to 0 and return.
  2. Write, in order:
     1. `0xCB000000` (flush).
     2. `0xC2000001` (swizzled, level 0 only: mip levels stored in the data
        are never used).
     3. `0xC3000000 | format`.
     4. `0xA0000000 | (pixels AND 0xFFFFFF)`.
     5. `0xA8000000 | ((pixels >> 24) AND 0xF) << 16 | bufferWidth`.
     6. `0xB8000000 | (floorLog2(height) AND 0xFFFF) << 8 |
        (floorLog2(width) AND 0xFFFF)` (`Math_FloorLog2`, height first): a
        size that is not a power of two is rounded down **[quirk Q-503]**.
  3. If `palette` is not none: write `0xC500FF00 | paletteFormat`,
     `0xB0000000 | (palette AND 0xFFFFFF)`,
     `0xB1000000 | ((palette >> 24) AND 0xF) << 16`, then `0xC4000020` if
     `format` is 5 (256 entries), else `0xC4000002` (16 entries).
  4. Write `0xC9010100 | function` (texture alpha used, **colour doubling
     always on**: the texture colour is multiplied by twice the vertex
     colour, so a vertex colour of 0x80 means ×1).
  5. Write `0xC7000000 | wrapV << 8 | wrapU`, `0xC0000000 | mapMode`,
     `0xC1000100`, `0xC6000000 | magFilter << 8 | minFilter`,
     `0xC8000000 | levelBias << 16 | levelMode`, `0x1E000001`
     (texturing on).
  6. Set `stateDirty` to 0; return the end.

### Texture_Apply (texture)

Original: func_089B545C

- **Behaviour:** get the current display-list position (`Gu_ListPosition?`
  with none), run `Texture_EmitState` there, and make the returned end the
  new position (`Gu_SetListPosition?`).

### Gfx_SetTextureDefaults ()

Original: func_089B5498

- **Description:** resets the GE texture state. PSP-only (PC: the renderer's
  equivalents) except the flag.
- **Behaviour:** in order: texture filter (min 7, mag 1); texture function
  (modulate, use alpha); wrap (repeat, repeat); level mode (0, bias 0.0);
  mapping mode (0, 0, 1); projection mapping mode 0; texture offset
  (0.0, 0.0); texture scale (1.0, 1.0); environment colour 0x808080. Then
  set `textureDefaultsSet` to 1.

### Gfx_ClearTextureDefaultsFlag ()

Original: func_089B5534

- **Behaviour:** set `textureDefaultsSet` to 0.

### Gfx_EnableTexturing ()

Original: func_089B5540

- **Behaviour:** append `0x1E000001` (texturing on) at the current
  display-list position and advance it by 4.

### Gfx_SetTextureMatrix (matrix)

Original: func_089B5570

- **Behaviour:** load `matrix` as the GE texture-generation matrix
  (`Gu_SetMatrix?` with type 3). PC: the renderer's texture matrix.

### Texture_SetDefaults (texture)

Original: func_089B5590

- **Behaviour:** set the fields to the defaults in the texture object
  table: width, height, bufferWidth 0; format 3; paletteFormat 3; function
  0; field 0x15 = 1; wrapU, wrapV 0; minFilter 7; magFilter 1; mapMode 0;
  bitsPerPixel 32; mipLevels 0; levelMode 0; levelBias 0; pixels and
  palette none; stateDirty 0. Field 0x08 is not touched.

### Texture_Init (texture, width, height, format, pixels, palette)

Original: func_089B55F0

- **Behaviour:**
  1. `Texture_SetDefaults(texture)`.
  2. Store `width` and `height` (low 16 bits); `bufferWidth` = 1 <<
     `Math_FloorLog2(width)` of the stored width; `format` (low 8 bits);
     `pixels`; `palette`. `bitsPerPixel` stays 32.

### Texture_LoadTga (texture, tga)

Original: func_089B5678

- **Behaviour:** `Texture_SetDefaults(texture)`, then
  `Texture_FromTga(texture, tga)`.

### Texture_FromTga (texture, tga)

Original: func_089B6390

- **Description:** builds a texture from a `.tga` file in memory: 32- or
  24-bit true colour, or 8-bit colour-mapped (stored as 8-bit, or 4-bit
  when it uses at most 16 colours). A file whose height is 1.5 × its width
  holds a square image plus three mip levels. Game behaviour.
- **Inputs:** `tga`, the whole file (header as in the TGA standard: byte 0
  ID length, 1 colour-map type, 2 image type, 7 colour-map entry bits,
  12 width s16, 14 height s16, 16 pixel depth; data from 18 + ID length).
  All header bytes are read as **signed** 8-bit values.
- **Reads / changes:** the texture's fields; heap allocations.
- **Behaviour:** **[exact]** let `W` = width, `H` = height (s16),
  `data` = `tga` + 18 + ID length.
  1. If (float)`H` equals (float)`W` × 1.5 (single precision), `mipLevels`
     = 3, else 0.
  2. **True colour** (image type 2 and colour-map type 0):
     1. `bitsPerPixel` = 32, `format` = 3, `palette` = none.
     2. `width` = `W`; `height` = `W` if mipmapped, else `H`. Let `rows` be
        that height. `size` = `rows` × `W` × 4.
     3. `bpp` = 4 if the pixel depth is 32, else 3 (any other depth is read
        as 24-bit) **[quirk Q-505]**. `last` = `data` + `W` × (`H` − 1) ×
        `bpp` (the file's last row, which is the top of the image).
     4. Allocate `size` plus, for each mip level, the previous amount
        divided by 4 (u32 shift: `size`/4, `size`/16, `size`/64) with
        `Heap_Alloc(16, total)` into `pixels`.
     5. `Texture_CopyRowsRgb(texture, pixels, last, W, rows, bpp, W)`.
     6. For mip level `k` = 1 to `mipLevels`, with `s` = `W` >> `k`: copy
        with `Texture_CopyRowsRgb(texture, dest, src, s, s, bpp, W)` where
        `dest` starts at `pixels` + `size` and advances by
        (previous `s`)² × 4, and `src` starts at `data` + `W` × (`W`/2 − 1)
        × `bpp` and advances by the previous `s` × `bpp`. (Mip levels lie
        side by side, top-aligned, in the bottom `W`/2 rows of the image.)
  3. **Colour-mapped** (image type 1 and colour-map type 1):
     1. `bitsPerPixel` = 8, `format` = 5. `width` = `W`; `height` and
        `rows` = `W` if mipmapped, else `H`.
     2. `count` = `Texture_CollectIndices(texture, data, list, entryBits,
        W, H)` with a 256-word scratch `list`. If `count` ≤ 16:
        `bitsPerPixel` = 4, `format` = 4.
     3. `palette` = `Heap_Alloc(16, 0x400)` if `bitsPerPixel` is 8, else
        `Heap_Alloc(16, 0x40)`.
     4. Palette, 8-bit: only if the entry bits are 24 or 32: for entries 0
        to 255, read blue, green, red (and alpha if 32 bits, else 0xFF) from
        the colour map in order and store `A<<24 | B<<16 | G<<8 | R`; the
        image data starts after the 256 entries. If the entry bits are
        anything else, **return now** (no pixels, `bufferWidth` stays 0)
        **[quirk Q-504]**.
     5. Palette, 4-bit: if the entry bits are 24 or 32: for `i` = 0 to
        `count` − 1, palette entry `i` = colour-map entry `list[i]`
        (converted as above); image data starts at `data` + 256 ×
        (entryBits / 8). Otherwise the palette is left uninitialised and
        the image data is taken to start at `data`.
     6. `base` = image data + `W` × (`rows` / 2) if mipmapped, else image
        data (skips the mip strip at the start of the file).
     7. 8-bit: allocate `W` × `rows` plus the mip shares (as in 2.4) with
        `Heap_Alloc(16, …)` into `pixels`;
        `Texture_CopyRows8(texture, pixels, base, W, rows, W)`. Then for
        mip levels `k` = 1…`mipLevels` with `s` = `W` >> `k`:
        `Texture_CopyRows8(texture, dest, src, s, s, W)`, `dest` starting
        at `pixels` + `W` × `rows` and advancing by `s`², `src` starting at
        the image data and advancing by ((`s` × `W`) >> 1) + `s`.
     8. 4-bit: `pixels` = `Heap_Alloc(16, (W >> 1) × rows)` (no room for mip
        levels, which are not built although `mipLevels` stays 3); a
        temporary buffer of (`W` × `rows`) >> 1 bytes (`Heap_AllocAligned4?`);
        for each pair of index bytes `p0`, `p1` from `base` (pairs while the
        pair's first offset < `W` × `rows`): byte = (`List_IndexOf(p1)` AND
        0xF) << 4 | (`List_IndexOf(p0)` AND 0xF) (`List_IndexOf` searches
        16 words of `list`); then `Texture_CopyRows4(texture, pixels, temp,
        W, rows, W)` and `Heap_Free` the temporary buffer.
  4. **Anything else:** `width` = `height` = 0.
  5. If `width` > 0: `bufferWidth` = 1 << `Math_FloorLog2(width)`.

### Gfx_CaptureScreenRegion (texture, width, height, x, y, scaledWidth, scaledHeight)

Original: func_089B56B4

- **Description:** draws the top-left `width` × `height` pixels of the
  current frame buffer, stretched to the rectangle (`x`, `y`,
  `scaledWidth`, `scaledHeight`), into the 32-bit texture at VRAM 0x154000,
  and sets up `texture` to show it. PSP render-to-texture; the PC engine
  does the same with its own render target. `width`, `height` s32; the rest
  float.
- **Behaviour:** **[exact]** in order:
  1. Source frame buffer: VRAM + 0x88000 if `drawBufferOffset` is 0 (and
     the draw buffer is restored to 0x88000 at step 6), else VRAM + 0
     (restored to 0).
  2. `Texture_Init(texture, width, height, 3, VRAM + 0x154000, none)`.
     Draw into VRAM offset 0x154000, format 8:8:8:8, buffer width `width`.
  3. Select the global texture `screenTexture?` (`Texture_Bind?`). Blend
     add with fixed factors 0xFFFFFF and 0 (plain copy). Texture: 8:8:8:8,
     no mips, linear (not swizzled), image 512 × 272, buffer width 512, at
     the source frame buffer. Function modulate with alpha; wrap repeat;
     mapping mode (0, 0, 1). Disable blending; enable 2-D texturing and
     fragment colour doubling; disable alpha test.
  4. Get room for 2 sprite vertices (`Gfx_AllocVertices?(1)`); depth test
     function 1, depth writes off (`Gfx_SetDepthFunc?(1)`,
     `Gfx_SetDepthWrite?(0)`).
  5. Vertex 0: u = 0, v = 0, x = trunc(`x` + 0.5), y = trunc(`y` + 0.5),
     colour 0xFFFFFFFF. Vertex 1: u = `width`, v = `height` (each converted
     u32 → float → int), x = trunc((`scaledWidth` + `x`) + 0.5),
     y = trunc((`scaledHeight` + `y`) + 0.5), colour 0xFFFFFFFF. Draw it
     (`Gfx_DrawSprites?(vertices, 1, −1)`).
  6. Depth function 7, depth writes on. Draw buffer back to the frame buffer
     of step 1, width 512. Blend add, source alpha / one minus source alpha.
     Texture 8:8:8:8, no mips, linear; function modulate without alpha;
     image `width` × `height`, buffer width `width`, at VRAM 0x154000.
     Enable blending.

### Screen_CopyToCapture ()

Original: func_089B59B4

- **Description:** copies the frame buffer at `drawBufferOffset` to VRAM
  0x154000 **[quirk Q-507]**.
- **Behaviour:** wait for texture transfers (GE texture sync). If
  `fastScreenCopy` is set: GE block copy, format 8:8:8:8, 480 × 272 pixels,
  source and destination line width 512. Otherwise copy 0x88000 bytes with
  `Lib_MemCopy`.

### Screen_CopyOtherToCapture ()

Original: func_089B5A74

- **Behaviour:** GE texture sync, then GE block copy (8:8:8:8, 480 × 272,
  line width 512) from the frame buffer that is **not** at
  `drawBufferOffset` to VRAM 0x154000 **[quirk Q-507]**.

### Screen_CopyToOtherBuffer ()

Original: func_089B5B14

- **Behaviour:** GE texture sync, then GE block copy (8:8:8:8, 480 × 272,
  line width 512) from the frame buffer at `drawBufferOffset` to the other
  one.

### Texture_Free (texture)

Original: func_089B5BA4

- **Behaviour:** if `pixels` is set, `Heap_Free` it (which clears the
  field); then if `palette` is set, `Heap_Free` it.

### Texture_BitsPerPixel (texture) -> bits

Original: func_089B5BE8

- **Output:** from `format`: 0, 1, 2 → 16; 3 → 32; 4 → 4; 5 → 8; 6 → 16;
  7 or more → 32.

### Texture_AdjustPalette (texture, hueShift, saturationScale, valueScale, contrast)

Original: func_089B5C34

- **Description:** recolours a palette texture in place: hue shift,
  saturation and brightness scaling, then a contrast change around a
  weighted grey. Game behaviour. All float arithmetic single precision.
- **Behaviour:** **[exact]**:
  1. If `palette` is none, return. If `Texture_BitsPerPixel` is neither 4
     nor 8, return.
  2. For `i` = 0 while `i` < 1 << `Texture_BitsPerPixel(texture)` (signed,
     re-evaluated every pass), with entry `e` = palette word `i`:
     1. `r` = (e AND 0xFF) / 255, `g` = ((e >> 8) AND 0xFF) / 255,
        `b` = ((e >> 16) AND 0xFF) / 255.
     2. `RgbToHsv?(r, g, b)` → `h`, `s`, `v`. Then `h` = `h` + `hueShift`;
        `s` = `s` × `saturationScale`; `v` = `valueScale` × `v`.
        `HsvToRgb?(h, s, v)` → `r`, `g`, `b`.
     3. `r`, `g`, `b` each × 255. `grey` = (`r` × 0.30952382 + `g` ×
        0.52380955) + `b` × 0.16666667 (constants 13/42, 11/21, 1/6 as
        floats).
     4. If `contrast` < 1: each channel `c` = (`contrast` × `c`) +
        ((1 − `contrast`) × `grey`). Else if `contrast` ≤ 1: unchanged.
        Else (greater, or NaN): `c` = (`c` + (`contrast` − 1) × `grey`) −
        (`contrast` − 1) × 128.
     5. Clamp each channel: if not (`c` ≤ 255) then 255 (NaN gives 255);
        else if `c` < 0 then 0. Truncate to integers.
     6. Palette word `i` = (`e` AND 0xFF000000) | b << 16 | g << 8 | r
        (the alpha byte read again from memory).

### Vram_InitLayout ()

Original: func_089B5FF0

- **Description:** first call of `S1_Enter` (formerly `Gfx_SetupVramLayout?` on
  [game-loop.md](game-loop.md)): empties the VRAM texture pool.
- **Behaviour:** `vramBase` = VRAM start; `poolStart` = `vramBase` +
  0x164000; `poolEnd` = `vramBase` + 0x1FF000; `poolNext` = `poolStart`;
  `poolCount` = 0. Entries are not cleared.

### VramPool_Add (texture)

Original: func_089B617C

- **Description:** reserves VRAM for a texture and points it there. The data
  is copied later by `VramPool_Upload`. On PC the pool is bookkeeping only;
  the pointers it hands out must still behave as described.
- **Behaviour:** **[exact]** **[quirk Q-506]**:
  1. If `poolCount` ≥ 512 (unsigned), return.
  2. `pixelBytes` = 0 if `pixels` is none, else ((`bufferWidth` ×
     `height`) × `bitsPerPixel`) >> 3 (s32 products, arithmetic shift).
  3. `paletteBytes` = 0 if `palette` is none; else 0x400 if
     `bitsPerPixel` is 8, 0x40 if 4, and otherwise the palette **address
     itself**.
  4. If `poolNext` + `pixelBytes` + `paletteBytes` < `poolEnd` (u32,
     strict): add entry (`texture`, `pixels`, `palette`, `pixelBytes`,
     `paletteBytes`) as entry `poolCount` and add 1; `pixels` =
     `poolNext`; `poolNext` += `pixelBytes`; `palette` = `poolNext`;
     `poolNext` += `paletteBytes`; `stateDirty` = 1. Otherwise do nothing.

### VramPool_Upload ()

Original: func_089B6054

- **Description:** last call of `S1_Enter` (formerly `Gfx_AfterSetup?` on
  [game-loop.md](game-loop.md)): copies every pooled texture's data into
  VRAM.
- **Behaviour:** for each entry `i` while `i` < `poolCount` (re-read each
  pass): if the entry's texture is set: if the texture's `pixels` is set,
  `Lib_MemCopy(pixels, entry's old pixels, pixelBytes)`; then (reading the
  texture again) if its `palette` is set,
  `Lib_MemCopy(palette, entry's old palette, paletteBytes)`.

### VramPool_Clear ()

Original: func_089B6104

- **Description:** gives every pooled texture its main-memory pointers back
  and empties the pool.
- **Behaviour:** for each entry while `i` < `poolCount` (re-read): if the
  texture is set, its `pixels` = the old pixels, `stateDirty` = 1, its
  `palette` = the old palette. Then `poolCount` = 0, `poolNext` =
  `poolStart`.

### Texture_SerializedSize (texture) -> bytes

Original: func_089B627C

- **Output:** s32: 0x20 + pixel bytes + palette bytes from the data-size
  table (by `bitsPerPixel`; uses `width`, not `bufferWidth`; mip levels not
  counted).

### Texture_Relocate (texture, delta)

Original: func_089B6364

- **Behaviour:** read `pixels` and `palette`; add `delta` (u32) to each one
  that is not none.

### Texture_Serialize (texture, out, base) -> end

Original: func_089B6B38

- **Description:** writes a texture into a block being saved, with its
  pointers turned into offsets from `base`.
- **Behaviour:** **[exact]**:
  1. Copy the 0x20-byte object to `out`; `Reloc_Register?(texture, out −
     base)`.
  2. Sizes from the data-size table (by `bitsPerPixel`). `p` = `out` + 0x20.
  3. If `palette` is set and its size is non-zero: copy the palette to `p`,
     `Reloc_Register?(palette, p − base)`, advance `p`.
  4. If `pixels` is set: copy the pixel bytes to `p` (level 0 only),
     `Reloc_Register?(pixels, p − base)`, advance `p`.
  5. If `palette` is set: `out`'s palette field = `Reloc_Lookup?(palette)`.
     If `pixels` is set: `out`'s pixels field = `Reloc_Lookup?(pixels)`.
     (`Reloc_Lookup?` gives the first registration of that address, or 0.)
  6. Return `p`.

### Timer_Start (timer)

Original: func_089B6D04

- **Behaviour:** word 0 = low 32 bits of the microsecond clock; words 1 and
  2 = 0.

### Timer_Nop (timer)

Original: func_089B6D44

- **Behaviour:** nothing.

### Timer_Update (timer)

Original: func_089B6D4C

- **Behaviour:** `now` = low 32 bits of the clock; `d` = `now` − word 0
  (u32, wraps); word 0 = `now`; word 2 += `d`; word 1 += `d` (both u32).

### Timer_UpdateAndSet (timer, value)

Original: func_089B6DA4

- **Behaviour:** `Timer_Update(timer)`, then word 1 = `value`.

### Timer_ElapsedMs (timer) -> ms

Original: func_089B6DD8

- **Output:** s32 milliseconds.
- **Behaviour:** **[exact]** `Timer_Update(timer)`; convert word 1 (u32) to
  single-precision float (unsigned conversion), multiply by 0.001f
  (0x3A83126F), truncate toward zero **[quirk Q-508]**.

### Timer_Reset (timer)

Original: func_089B6E30

- **Behaviour:** `Timer_UpdateAndSet(timer, 0)`.

### VertexFormat_Init (out, flags)

Original: func_089B6E4C

- **Description:** turns the game's vertex format flags into a vertex size
  and a GE vertex type. Game behaviour (mesh data depends on the sizes).
- **Behaviour:** **[exact]** start with `size` = 0, `type` = 0;
  `align4(x)` rounds up to a multiple of 4, `align2` to 2. Store `flags` in
  `out` word 1. **[quirk Q-509]**
  1. Weights: `n` = flags AND 0xF. If `n` > 0: flag 0x80000 → `type` |=
     0x600, `size` = align4(`size`) + 4`n`; else 0x40000 → 0x400, align2 +
     2`n`; else 0x200, + `n`. Then `type` |= (min(`n`, 8) − 1) << 14.
  2. Texture coordinates (always): flag 0x4000000 → `type` |= 3, align4,
     + 8; else 0x2000000 → 2, align2, + 4; else 1, + 2.
  3. Colour, if any of 0xF00000: 0x800000 → 0x1C, align4, + 4; else
     0x400000 → 0x14, align2, + 2; else 0x200000 → 0x18, align2, + 2; else
     0x10, align2, + 2.
  4. Normal, if any of 0x38000000: 0x20000000 → 0x60, align4, + 12; else
     0x10000000 → 0x40, align2, + 6; else 0x20, + 3.
  5. Position: 0x80000000 → 0x180, align4, + 12; else 0x40000000 → 0x100,
     align2, + 6; else nothing.
  6. `type` |= 0x1000 if flag 0x400, else 0x800 (index size 16 / 8 bits).
  7. `size` = align4(`size`) if any of flags 0x4000000, 0x800000,
     0x20000000, 0x80000000, else align2(`size`).
  8. `m` = (flags >> 4) AND 0xF. If `m` ≥ 2: `type` |= (min(`m`, 8) − 1)
     << 18 and `size` = `size` × `m`.
  9. `out` word 0 = `size`, word 2 = `type`.

## Quirks

- **Q-500, volatile allocation ignores the block's end.**
  `Volatile_Alloc` never compares against `volatileSize`, so an allocation
  can run past the end of the volatile block. An unused entry is taken
  without any size check at all.
- **Q-501, a full volatile table loses an entry.** When all four entries
  are in use but the request fits in a gap before entry 0, 1 or 2, the
  entries are shifted up and the old entry 3 is overwritten: that
  allocation is forgotten (never released, never told about suspend) while
  its memory may be handed out again.
- **Q-502, swizzle limits.** `Texture_Swizzle` copies each 8-row band into
  a 16 384-byte scratch buffer: a row longer than 2048 bytes (a 32-bit
  texture wider than 512 pixels) overruns it (on the PSP, the stack). When
  `rowBytes` is not a multiple of 16, the bytes past the last whole block
  of each band are not written, the write position falls behind the band
  boundary, and every later band is read from the wrong place. Rows past the
  last multiple of 8 stay linear. The engine must produce the same bytes
  (minus the overrun, which no shipped texture triggers: to verify).
- **Q-503, non-power-of-two sizes.** `Texture_EmitState` sends
  floor(log2) of the width and height, so a 100-pixel-wide texture is
  sampled as 64 wide, with `bufferWidth` 64 as the line length.
- **Q-504, colour-mapped TGA assumptions.** The colour map is always
  assumed to hold 256 entries (the header's first-entry and length fields
  are ignored). With colour-map entries other than 24 or 32 bits, an 8-bit
  image ends up with an allocated but unfilled palette, no pixels and
  `bufferWidth` 0; a 4-bit image gets an uninitialised palette and reads its
  indices from the colour map's start. 4-bit images keep `mipLevels` = 3
  for mip-layout files but no mip data is built. When `W` × `rows` is odd,
  the 4-bit packing writes one byte past its temporary buffer.
- **Q-505, TGA depth.** Any true-colour depth other than 32 is read as
  24-bit (16-bit files would be misread).
- **Q-506, VRAM pool sizes.** `VramPool_Add` reserves `bufferWidth` ×
  `height` pixels (less than the data when the width is not a power of
  two, and no mip levels), uses the palette's address as its size for
  bit depths other than 4 and 8, and gives a texture without pixels or
  without a palette a non-null pointer into VRAM.
- **Q-507, screen copies overwrite the texture pool.** The full-screen
  copies to VRAM 0x154000 write 512 × 271 × 4 + 480 × 4 bytes, up to offset
  0x1DBF80, across the texture pool that starts at 0x164000. `S1_Enter`
  copies first and calls `VramPool_Upload` last, which repairs the pool;
  any copy made later corrupts pooled textures until the next upload. On
  PC: keep the capture surface and the pool separate only if no game
  behaviour depends on the corruption (to verify on the original).
- **Q-508, timer precision.** `Timer_ElapsedMs` converts microseconds to a
  float first: above 2^24 µs (about 16.8 s) the value is rounded to 24
  significant bits before the × 0.001, so the result can be off by a few
  milliseconds.
- **Q-509, vertex format edge cases.** Float weights do not force 4-byte
  alignment of the vertex size; there is no 8-bit position (neither
  position flag: no position); weight counts above 8 and morph counts above
  8 are told to the GE as 8, but the size is multiplied by the full morph
  count.

## Open questions

- Functions outside this page, provisional names: `VBlank_SetHandler?`,
  `Gu_ListPosition?`, `Gu_SetListPosition?`, `Gu_SetMatrix?`,
  `Texture_Bind?`, `screenTexture?` (the global texture it binds in
  `Gfx_CaptureScreenRegion`), `Gfx_AllocVertices?`, `Gfx_SetDepthFunc?`,
  `Gfx_SetDepthWrite?`, `Gfx_DrawSprites?`, `RgbToHsv?`, `HsvToRgb?`,
  `Reloc_Register?`, `Reloc_Lookup?`, `Heap_AllocAligned4?` (`Heap_Alloc`
  with alignment 4).
  The GE wrapper calls (filter, wrap, blend, copy image…) are the PSP
  graphics library and belong to the rendering page.
- [game-loop.md](game-loop.md) `S1_Enter` step 7: the calls after the flag
  byte are a screen copy helper (reaches `Screen_CopyToCapture`), another
  helper, a helper that reaches `Screen_CopyToOtherBuffer`, and
  `VramPool_Upload`; the `Audio_*?` names there look wrong.
- Which frame buffer `drawBufferOffset` names (the one drawn into or the
  one shown): the display page should settle it.
- The game's language numbers (0 English, 1 French, 2 German, 3 Spanish,
  4 Italian, 5 and 6 probably Korean/Japanese, 7 fallback): the text page
  should name them.
- Who writes `texturingAllowed`, `fastScreenCopy` and reads
  `textureDefaultsSet`, `resumedFlag`, `umdChanged`.
- The volatile users and their callbacks (callers of `Volatile_Alloc`).

## Derived from

The functions named on each entry, the debug strings they print, their jump
tables (language, pixel format, data sizes, vertex weights), the initial
values of their globals in the executable's data, and the public
documentation of the PSP graphics chip's command set and of the TGA file
format.
