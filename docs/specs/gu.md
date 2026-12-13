# Graphics library (display-list builder)

The original links the PSP SDK's graphics library: a set of small functions
that append **command words** to a **display list** in memory, which the
PSP's graphics engine (the "GE") then executes. Every rendering state the
game sets (blending, depth test, matrices, textures, fog, lights…) goes
through these functions, and the game also writes some command words itself
and stores compiled ones in its data files
([platform.md](platform.md), `Texture_EmitState`). This page gives, for each
library function in the address range it covers, the exact words it writes,
their bit layout and the library state it keeps.

The PC renderer does not build PSP display lists, but it must end up in
the same rendering state, in the same order, as the GE would after
executing these words. So each entry says:

- **PSP:** what is PSP hardware bookkeeping (list memory, the GE queue,
  video memory addresses, the LCD), which the PC engine replaces;
- **PC:** what the renderer must reproduce (the state change and its exact
  value).

A practical approach is to have the engine's renderer interpret the same
command words (the game's compiled material lists contain them anyway): then
these functions can be implemented exactly as described, appending words to
a list, and one interpreter turns words into renderer state.

Other pages call these functions by the names `Gu_…?`; the names below are
the same without the question mark. `Gu_Init` and `Gu_Start` are on
[states.md](states.md).

## Data

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| display list (a memory buffer of 32-bit command words) | the frame's command list; one word = one state change or draw |
| context 0 ("immediate") list, queued to the GE while it is being written; "updating the stall address" | the GE executes the words of the immediate list as they are written. PC: execute (or record) the words in order; when exactly they run does not matter as long as the order is kept and `Gu_Sync` waits for them |
| contexts 1–4 (lists built for later: "call" lists and "send" lists) | sub-lists that are recorded now and executed when called |
| video memory addresses (frame, display and depth buffers, transfer source/destination) | render targets and textures. Offsets are relative to the start of video memory (`vramBase`); the PC engine maps them to its own surfaces |
| `sceDisplaySetMode`, `sceDisplaySetFrameBuf` | choose the shown picture (present). PC: present the buffer named |
| GE list sync, draw sync, signal/finish callbacks, event flag, interrupt disabling | waiting for the GPU; not game behaviour beyond "wait until done" |
| the 24-bit float format of the GE | see "Float parameters" below: the PC renderer should apply the same truncation |

### Library state (`gu`)

One global block. Offsets are listed because the game's own code never
reads it directly; the engine may keep these as ordinary variables.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u32 | initialised | non-zero after `Gu_Init`; cleared by `Gu_Term` |
| 0x04 | u32 | defaultsSent | set when the first list is started (`Gu_Start`) |
| 0x08 | u32 | displayOn | value last given to `Gu_Display` (0 at reset) |
| 0x0C | s32 | currentContext | index (0–4) of the open list being written; −1: none |
| 0x10 | u32 | callMode | 0 at reset; nothing in the game changes it (see `Gu_CallList`) |
| 0x14 | u32 | vramBase | start of video memory, recorded by `Gu_Init` |
| 0x18 | s32 | listId0 | GE queue id of the context 0 list (PSP only) |
| 0x1C | s32 | listId1 | a second GE queue id (PSP only; only `Gu_Sync` mode 4 uses it) |
| 0x20 | s32 | geCallbackId | GE callback registration (PSP only) |
| 0x24 | s32 | pixelFormat | frame buffer pixel format (table below); reset 1 |
| 0x28 | s32 | frameWidth | frame buffer width in pixels (stride); reset 480 |
| 0x2C | u32 | drawBuffer | video memory offset of the buffer being drawn; reset 0 |
| 0x30 | u32 | displayBuffer | video memory offset of the buffer shown; reset 0 |
| 0x34 | u32 | depthBuffer | video memory offset of the depth buffer; reset 0 |
| 0x38 | s32 | depthWidth | depth buffer width (stride); reset 0 |
| 0x3C | s32 | displayWidth | reset 480 |
| 0x40 | s32 | displayHeight | reset 272 |
| 0x44 | u32 | stateMask | bit n set by `Gu_Enable(n)`, cleared by `Gu_Disable(n)`; never read in this game |
| 0x48 | ptr | current | the context being written (none when no list is open) |
| 0x4C | 5 × 0xFC | contexts | the five list contexts (next table) |

Two more globals just before the block: `signalCallback` and
`finishCallback` (function pointers, set by `Gu_SetCallback`), and the
event flag id used by `Gu_Term`.

The reset values are written by `Gu_ResetContext?` (called by `Gu_Init`).

### List context (0xFC bytes, 5 of them)

Only the fields used on this page are listed.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x04 | ptr | start | first word of the list |
| 0x08 | ptr | cursor | where the next word goes ("list position") |
| 0x0C | u32 | size | list buffer size in bytes |
| 0x18 | s32 | pixelFormat | copy of the frame buffer format; reset 1 |
| 0x1C | s32 | width | display width; reset 480 |
| 0x20 | s32 | height | display height; reset 272 |
| 0x24 | s32 | scissorOn | 1 while the scissor test is enabled; reset 0 |
| 0x28 | s32 | scissorX0 | scissor rectangle, inclusive corners (written by `Gu_Scissor`) |
| 0x2C | s32 | scissorY0 | |
| 0x30 | s32 | scissorX1 | |
| 0x34 | s32 | scissorY1 | |
| 0x48 | u32 | clearColour | RGB only (alpha bits always 0), see `Gu_ClearColor`; reset 0 |
| 0x4C | u32 | clearStencil | reset 0 |
| 0x50 | u32 | clearDepth | reset 0xFFFF |
| 0x54 | s32 | depthNear | reset 0 |
| 0x58 | s32 | depthFar | reset 1 |
| 0x5C | s32 | depthOffset | reset 0; nothing on this page changes it |
| 0x60 | u32 | colourDoubling | 1 while state 21 is enabled; reset 0 |
| 0x64 | u32 | texFunction | reset 0 |
| 0x68 | u32 | texAlpha | reset 0 |
| 0x6C | u32 | texProjMapMode | reset 0 |
| 0x70 | u32 | texMapMode | reset 0 |
| 0x74 | u32 | noStall | reset 0, never set in this game; while non-zero `Gu_FinishId` fails and the stall address is not updated |
| 0xF8 | s32 | parent | context that was current when this one was opened; −1: none |

Context kinds (from `Gu_Start` and `Gu_FinishId`): 0 = immediate list
(executed by the GE as it is written), 1 and 3 = lists to be called from
another list (they end with a return), 2 and 4 = lists to be sent to the GE
on their own (they end with finish and end).

### Command words

Every command is one 32-bit word: bits 24–31 are the command number, bits
0–23 its argument. The table lists the commands this page writes. "addr"
arguments are the low 24 bits of an address; the top 4 bits of an address
(bits 24–27) travel separately in a BASE command or in bits 16–19 of a
companion command.

| Cmd | Name | Argument layout |
|-----|------|-----------------|
| 0x01 | vertex address | addr (low 24 bits), with the last BASE |
| 0x02 | index address | addr, with the last BASE |
| 0x04 | draw primitive | bits 16–18 primitive type, bits 0–15 vertex count |
| 0x05 | draw Bézier patch | bits 8–15 v count, bits 0–7 u count |
| 0x08 | jump | addr, with the last BASE |
| 0x0A | call list | addr, with the last BASE |
| 0x0B | return from called list | 0 |
| 0x0C | end | 0, or low 16 bits of an address after a signal |
| 0x0E | signal | bits 16–23 behaviour (0x11 call, 0x12 return), bits 0–15 data |
| 0x0F | finish | id (16 bits) |
| 0x10 | BASE | bits 16–19 = bits 24–27 of the next address |
| 0x12 | vertex type | 24-bit vertex format (table below) |
| 0x15 | drawing region start | 0 |
| 0x16 | drawing region end | bits 10–19 y, bits 0–9 x (inclusive) |
| 0x17–0x28, 0x38, 0x51 | enable/disable states | 1 on, 0 off (see `GuList_SetState`) |
| 0x2A | bone matrix index | index × 12 |
| 0x2B | bone matrix data | float24 |
| 0x36 | patch division | bits 8–15 v, bits 0–7 u |
| 0x3A / 0x3B | world matrix index / data | index (0) / float24 |
| 0x3C / 0x3D | view matrix index / data | index (0) / float24 |
| 0x3E / 0x3F | projection matrix index / data | index (0) / float24 |
| 0x40 / 0x41 | texture matrix index / data | index (0) / float24 |
| 0x42, 0x43, 0x44 | viewport scale x, y, z | float24 |
| 0x45, 0x46, 0x47 | viewport centre x, y, z | float24 |
| 0x48, 0x49 | texture scale u, v | float24 |
| 0x4A, 0x4B | texture offset u, v | float24 |
| 0x4C, 0x4D | screen offset x, y | value × 16 (4 fractional bits) |
| 0x53 | material colour source | bits 0–2: 1 ambient, 2 diffuse, 4 specular from the vertex colour |
| 0x5B | specular power | float24 |
| 0x5C, 0x5D | ambient colour (RGB), ambient alpha | 24-bit colour / 8-bit alpha |
| 0x5E | light mode | bit 0: 1 = separate specular colour |
| 0x9C, 0x9D | frame buffer address, width | addr / bits 16–19 high address bits, bits 0–15 width |
| 0x9E, 0x9F | depth buffer address, width | same layout |
| 0xA0+n, 0xA8+n | texture level n address, buffer width | same layout |
| 0xB2, 0xB3 | transfer source address, width | same layout |
| 0xB4, 0xB5 | transfer destination address, width | same layout |
| 0xB8+n | texture level n size | bits 8–15 log2 height, bits 0–7 log2 width |
| 0xC0 | texture mapping mode | bits 8–9 projection mode, bits 0–1 mapping mode |
| 0xC1 | shade-mapping lights | bits 8–15 v light, bits 0–7 u light |
| 0xC6 | texture filter | bits 8–15 magnification, bits 0–7 minification |
| 0xC7 | texture wrap | bits 8–15 v, bits 0–7 u |
| 0xC8 | texture level mode | bits 16–23 bias × 16 (signed 8 bits), bits 0–15 mode |
| 0xC9 | texture function | bit 16 colour doubling, bits 8–15 alpha used, bits 0–7 function |
| 0xCA | texture environment colour | 24-bit colour |
| 0xCB | texture flush | 0 |
| 0xCC | texture sync | 0 |
| 0xCD | fog end | float24 |
| 0xCE | fog scale (1 ÷ (end − start)) | float24 |
| 0xCF | fog colour | 24-bit colour |
| 0xD2 | frame buffer pixel format | format |
| 0xD3 | clear mode | bit 0 on; bit 8 colour, bit 9 stencil/alpha, bit 10 depth |
| 0xD4, 0xD5 | scissor start, end | bits 10–19 y, bits 0–9 x (inclusive) |
| 0xD6, 0xD7 | depth minimum, maximum | 16-bit depth |
| 0xDB | alpha test | bits 16–23 mask, bits 8–15 reference, bits 0–7 function |
| 0xDC | stencil test | bits 16–23 mask, bits 8–15 reference, bits 0–7 function |
| 0xDD | stencil operations | bits 16–23 on depth pass, bits 8–15 on depth fail, bits 0–7 on stencil fail |
| 0xDE | depth test function | function |
| 0xDF | blend mode | bits 8–11 operation, bits 4–7 destination factor, bits 0–3 source factor |
| 0xE0, 0xE1 | blend fixed colour A, B | 24-bit colours |
| 0xE2–0xE5 | dither matrix rows 0–3 | four 4-bit signed entries, entry 0 in bits 0–3 |
| 0xE7 | depth write mask | 1 = depth writes off |
| 0xE8, 0xE9 | colour write mask (RGB), alpha write mask | bits set are **not** written |
| 0xEA | transfer start | bit 0: 1 = 32-bit pixels |
| 0xEB, 0xEC | transfer source, destination position | bits 10–19 y, bits 0–9 x |
| 0xEE | transfer size | bits 10–19 height − 1, bits 0–9 width − 1 |
| 0xFF | (no operation) | written once by `Gu_BoneMatrix` |

Where an entry says a value is "not masked", the argument is OR-ed into the
word as is, so an out-of-range value spills into neighbouring fields or even
the command byte **[quirk Q-603]**. The engine builds the same words.

#### Float parameters (float24)

Commands that carry a float keep the top 24 bits of its IEEE single
encoding (sign, 8-bit exponent, top 15 mantissa bits): the low 8 bits of
the mantissa are **dropped, not rounded** **[quirk Q-605]**. This is the
precision the GE works with; the PC renderer should truncate the same way
before using such a value, so that, for example, a fog end of 1000.3 is used
as 1000.25 exactly as on the PSP.

#### Value tables (standard PSP numbering)

| Pixel format | Meaning |
|--------------|---------|
| 0 | 16-bit 5:6:5, no alpha |
| 1 | 16-bit 5:5:5:1 |
| 2 | 16-bit 4:4:4:4 |
| 3 | 32-bit 8:8:8:8 |

| Primitive | 0 points, 1 lines, 2 line strip, 3 triangles, 4 triangle strip, 5 triangle fan, 6 sprites (axis-aligned rectangles from 2 corners) |
|---|---|

| Vertex type bit(s) | Meaning |
|--------------------|---------|
| 0–1 | texture coordinates: 0 none, 1 8-bit, 2 16-bit, 3 float |
| 2–4 | colour: 0 none, 4 5650, 5 5551, 6 4444, 7 8888 |
| 5–6 | normal: 0 none, 1 8-bit, 2 16-bit, 3 float |
| 7–8 | position: 1 8-bit, 2 16-bit, 3 float |
| 9–10 | weights: 0 none, 1 8-bit, 2 16-bit, 3 float |
| 11–12 | index: 0 none, 1 8-bit, 2 16-bit |
| 14–16 | weight count − 1 |
| 18–20 | morph count − 1 |
| 23 | 2D ("through") mode: positions are screen pixels, no transform or lighting |

| Matrix type (`Gu_SetMatrix`) | 0 projection (4 × 4), 1 view, 2 world, 3 texture generation (4 × 3) |
|---|---|

Clear flags (`Gu_Clear`): bit 0 colour, bit 1 stencil (and alpha), bit 2
depth, bit 4 "fast" (cover the whole buffer in strips; see `GuList_ClearFast`).

Comparison functions: 0 never, 1 always, 2 equal, 3 not equal, 4 less,
5 less or equal, 6 greater, 7 greater or equal. Stencil operations: 0 keep,
1 zero, 2 replace, 3 invert, 4 increment, 5 decrement. Blend operations:
0 add, 1 subtract, 2 reverse subtract, 3 minimum, 4 maximum, 5 absolute
difference. Blend factors: 0 the other colour (destination colour for the
source factor, source colour for the destination factor), 1 one minus the
other colour, 2 source alpha, 3 one minus source alpha, 4 destination alpha,
5 one minus destination alpha, 6 2 × source alpha, 7 one minus 2 × source
alpha, 8 2 × destination alpha, 9 one minus 2 × destination alpha, 10 the
fixed colour. Texture functions: 0 modulate, 1 decal, 2 blend, 3 replace,
4 add; alpha used: 0 RGB only, 1 RGBA. Texture filters: 0 nearest, 1 linear,
4 nearest with nearest mipmap, 5 linear with nearest mipmap, 6 nearest with
linear mipmap, 7 linear with linear mipmap. Wrap: 0 repeat, 1 clamp.

## Functions

"Append a word" always means: store the word at the current context's
`cursor` and advance `cursor` by 4. None of the appending functions checks
the list size, and all of them require an open list (`current` set); with
none open they would write through an empty pointer (PSP: crash). The game
never does that.

### Gu_FinishId (id) -> result

Original: func_0896A17C

- **Description:** close the list being written and return to the list
  that was current before it.
- **Inputs:** `id`, u32; only its low 16 bits are used (the finish id the
  GE reports to the finish callback).
- **Output:** s32: the size in bytes of the closed list, or a negative error
  code: 0x80000021 if the context's `noStall` is set, 0x80000107 if
  `currentContext` is not 0–4 (unsigned test), or the error of the stall
  update.
- **Reads / changes:** `current`, `currentContext`, `callMode`, the
  context's `cursor`, `start`, `noStall`, `parent`.
- **Behaviour:**
  1. If the current context's `noStall` is non-zero, return 0x80000021
     (never happens in this game). The current context is read before any
     check, so this needs an open list.
  2. If `currentContext` (unsigned) is 5 or more, return 0x80000107.
  3. By kind:
     - **0** (immediate): append `0x0F000000 | (id AND 0xFFFF)` (finish),
       then `0x0C000000` (end). Update the stall address
       (`Gu_UpdateStall?`); if that returns a negative value, return it
       **without closing the context** **[quirk Q-613]**.
     - **1 or 3** (called lists): if `callMode` is 1, append `0x0E120000`
       (signal "return") and `0x0C000000`; otherwise append `0x0B000000`
       (return). `callMode` is always 0 in this game, so the word is the
       return. No stall update.
     - **2 or 4** (sent lists): append the finish and end words as for 0;
       no stall update.
  4. Size = `cursor` − `start` of the closing context (bytes, including
     the words just written).
  5. With interrupts disabled: take the closing context's `parent`, set the
     closing context's `parent` to −1, set `currentContext` to that parent,
     and `current` to that parent's context (none if the parent is
     negative).
  6. Return the size.
- **PSP:** the stall update and the interrupt guard. **PC:** close the
  recorded list; the finish word marks the end of the frame's immediate
  list, the return word the end of a callable sub-list.

### Gu_CallList (list) -> result

Original: func_0896A320

- **Description:** make the current list call another, already built,
  list.
- **Inputs:** `list`, u32 address of the called list.
- **Output:** s32: 0, or (call mode only) a negative stall-update error.
- **Behaviour:**
  1. If `callMode` is 1: append `0x0E110000 | ((list >> 16) AND 0xFFF)`
     (signal "call" with the high address bits) and
     `0x0C000000 | (list AND 0xFFFF)`, then update the stall address and
     return its result if negative, else 0. Never taken in this game.
  2. Otherwise: append `0x10000000 | ((list >> 24) AND 0xF) << 16` (BASE)
     and `0x0A000000 | (list AND 0xFFFFFF)` (call). Return 0.
- **PC:** execute the called sub-list at this point of the list, then
  continue after this word.

### Gu_DispBufferEx (pixelFormat, width, height, displayBuffer, frameWidth)

Original: func_0896A3E0

- **Description:** internal part of `Gu_DispBuffer`: records the shown
  buffer and sets the LCD mode.
- **Inputs:** all s32/u32: pixel format, display size in pixels, video
  memory offset of the shown buffer, frame width (stride).
- **Output:** none useful.
- **Behaviour:**
  1. `GuDebug_SetDisplay?(pixelFormat, width, height)` (the library's
     debug-text overlay; the game prints no debug text, see Open questions).
  2. Store `width` in `displayWidth`, `height` in `displayHeight`,
     `displayBuffer` in `displayBuffer`; if `frameWidth` (the field) is 0
     store the argument there; store `pixelFormat` in `pixelFormat` and
     `frameWidth` (the argument) in `frameWidth` (so it is always stored).
  3. Set the LCD mode: mode 0, `displayWidth` × `displayHeight`.
  4. If `displayOn` is exactly 1: show the buffer at `vramBase` +
     `displayBuffer`, with `frameWidth` and `pixelFormat`, from the next
     vertical blank.
- **PSP only.** **PC:** remember which buffer is shown; present it.

### Gu_DrawBuffer (pixelFormat, drawBuffer, frameWidth)

Original: func_0896A4A4

- **Description:** set the buffer being drawn into, and its pixel format.
- **Inputs:** `pixelFormat` (s32), `drawBuffer` (u32 video memory offset),
  `frameWidth` (s32 stride in pixels).
- **Behaviour:**
  1. `GuDebug_SetDrawTarget?(pixelFormat, drawBuffer, frameWidth)`.
  2. Append `0xD2000000 | pixelFormat`, `0x9C000000 | (drawBuffer AND
     0xFFFFFF)`, `0x9D000000 | ((drawBuffer >> 24) AND 0xF) << 16 |
     frameWidth` (format and width not masked).
  3. For each of the 5 contexts: set its `width` to `displayWidth`,
     `height` to `displayHeight`, `pixelFormat` to the argument.
  4. Store `pixelFormat`, `drawBuffer`, `frameWidth` in the library state.
  5. If `depthBuffer` is 0 and `displayHeight` is non-zero: set
     `depthBuffer` to `drawBuffer` + `displayHeight` × `frameWidth` × 4
     (32-bit wrap), whatever the pixel format **[quirk Q-611]**. No command
     is written for it.
  6. If `depthWidth` is 0, set it to `frameWidth`.
- **PC:** draw target = the surface at that offset; pixel format decides
  the clear's alpha handling (`Gu_Clear`) and the precision of the target
  (16-bit formats: the PC may render in 32 bits).

### Gu_SetDither (matrix)

Original: func_0896A5AC

- **Description:** set the 4 × 4 dither matrix.
- **Inputs:** `matrix`: 16 s32 values, row by row.
- **Behaviour:** for rows 0–3, append `0xE2000000 + row << 24` (i.e.
  0xE2, 0xE3, 0xE4, 0xE5) OR-ed with entry 0 AND 0xF, (entry 1 AND 0xF)
  << 4, (entry 2 AND 0xF) << 8, (entry 3 AND 0xF) << 12.
- **PC:** only matters for 16-bit targets with dithering enabled (state 6).
  The PC renderer may ignore dithering (the game's frame buffer format
  decides; see [system.md](system.md)).

### Gu_PatchDivision (u, v)

Original: func_0896A6D8

- **Behaviour:** append `0x36000000 | v << 8 | u` (not masked).
- **PC:** number of subdivisions of the next Bézier patches
  (`Gu_DrawBezier`) in u and v.

### Gu_ColorMaterial (components)

Original: func_0896A704

- **Behaviour:** append `0x53000000 | (components AND 7)`.
- **PC:** which material colours (1 ambient, 2 diffuse, 4 specular) are
  taken from the vertex colour instead of the material colour.

### Gu_Specular (power)

Original: func_0896A72C

- **Inputs:** `power`, f32.
- **Behaviour:** append `0x5B000000 |` float24 of `power`.
- **PC:** specular exponent.

### Gu_TexScale (u, v)

Original: func_0896A758

- **Inputs:** `u`, `v`, f32.
- **Behaviour:** append `0x48000000 |` float24(u), then
  `0x49000000 |` float24(v).
- **PC:** texture coordinate scale (applied before the offset).

### Gu_Term () -> result

Original: func_0896A79C

- **Behaviour:** if `initialised` is 0, return 0x80000001. Otherwise delete
  the library's event flag, remove its GE callback, set `initialised` to 0
  and return 0.
- **PSP only.** **PC:** shut the renderer down (or nothing).

### Gu_Finish () -> result

Original: func_0896A7F8

- **Behaviour:** return `Gu_FinishId(0)`.

### Gu_ListPosition (remaining) -> position

Original: func_0896A814

- **Description:** where the next word of the current list goes.
- **Inputs:** `remaining`: pointer to an s32, or none.
- **Output:** the current context's `cursor`.
- **Behaviour:** if `remaining` is given, store into it the context's `size`
  − (`cursor` − `start`) (bytes still free). Return `cursor`.
- **PC:** the engine's list writer position (the game writes raw words
  there; see [platform.md](platform.md)).

### Gu_SetListPosition (position)

Original: func_0896A850

- **Behaviour:** set the current context's `cursor` to `position`.

### Gu_SetCallback (which, function) -> previous

Original: func_0896A860

- **Behaviour:** if `which` is 1, replace `signalCallback`; if 4, replace
  `finishCallback`; return the function it replaced. Any other value
  changes nothing and returns 0 (none).
- **PC:** the finish callback is called when the GE reaches a finish word
  (its id passed); the engine calls it when it has executed the list.

### Gu_Sync (mode, what) -> result

Original: func_0896A89C

- **Behaviour:** mode 0: wait for (`what` = 0) or ask about (`what` = 1)
  the completion of all drawing, return that result; mode 3: the same for
  the list `listId0`; mode 4: for `listId1`; modes 1, 2 and any other value
  (unsigned ≥ 5): return 0.
- **PC:** mode 0 with `what` 0 (the game's use): make sure everything
  recorded so far has been executed; return 0.

### Gu_Display (on) -> previous

Original: func_0896A908

- **Behaviour:** if `on` is non-zero, show the buffer at `vramBase` +
  `displayBuffer` (width `frameWidth`, format `pixelFormat`) from the next
  vertical blank; otherwise show nothing (all zero). Store `on` in
  `displayOn` and return the previous `displayOn`.
- **PSP only.** **PC:** screen on/off.

### Gu_DispBuffer (width, height, displayBuffer, frameWidth)

Original: func_0896A974

- **Behaviour:**
  1. `Gu_DispBufferEx(pixelFormat, width, height, displayBuffer,
     frameWidth)` with the library's current `pixelFormat`.
  2. For each of the 5 contexts: `pixelFormat`, `width`, `height` =
     the library's `pixelFormat`, `displayWidth`, `displayHeight`.
- Note: the pixel format used is the one set by the last `Gu_DrawBuffer`,
  so the order of the two calls matters.

### Gu_SwapBuffers () -> drawBuffer

Original: func_0896A9E8

- **Description:** show the frame just drawn and draw the next one into
  the other buffer.
- **Output:** the new `drawBuffer` (u32 video memory offset).
- **Behaviour:**
  1. `GuDebug_Flush?()` (draws pending debug text; there never is any).
  2. Exchange `drawBuffer` and `displayBuffer`.
  3. If `displayOn` is exactly 1: show the new `displayBuffer` (at
     `vramBase` + it, `frameWidth`, `pixelFormat`) from the next vertical
     blank.
  4. `GuDebug_Flip?()`, `GuDebug_SetDrawTarget?(pixelFormat, drawBuffer,
     frameWidth)`.
  5. Return `drawBuffer`.
- **No command word is written** **[quirk Q-608]**: the GE keeps drawing
  into the old buffer until a list writes the frame buffer commands again
  (`Gu_Start` for context 0 does, at the start of every frame).
- **PC:** present the buffer that was drawn; the next frame (from the next
  `Gu_Start`) draws into the other one.

### Gu_DrawBufferList (pixelFormat, drawBuffer, frameWidth)

Original: func_0896AA6C

- **Behaviour:** append the same three words as `Gu_DrawBuffer` step 2,
  and change nothing else (no library state).
- **PC:** switch the render target for the following draws of this list
  (the game uses it for drawing into textures, see
  [platform.md](platform.md)).

### Gu_DepthBuffer (depthBuffer, depthWidth)

Original: func_0896AAC8

- **Behaviour:** append `0x9E000000 | (depthBuffer AND 0xFFFFFF)`, then
  `0x9F000000 | ((depthBuffer >> 24) AND 0xF) << 16 | depthWidth` (not
  masked). Store `depthWidth` and `depthBuffer` in the library state.
- **PC:** the depth surface.

### Gu_Enable (state)

Original: func_0896AB24

- **Behaviour:** `GuList_SetState(current, state, 1)`, then set bit
  (`state` AND 31) of `stateMask` **[quirk Q-609]**.

### Gu_Disable (state)

Original: func_0896AB7C

- **Behaviour:** `GuList_SetState(current, state, 0)`, then clear bit
  (`state` AND 31) of `stateMask`.

### Gu_SetMatrix (type, matrix)

Original: func_0896ABD8

- **Behaviour:** `GuList_SetMatrix(current, type, matrix)`.

### Gu_DrawArray (primitive, vertexType, count, indices, vertices) -> result

Original: func_0896AC04

- **Behaviour:** `GuList_DrawArray(current, primitive, vertexType, count,
  indices, vertices)`, then return `Gu_UpdateStall?()` (0, or a negative
  PSP error).
- **PC:** the draw; result 0.

### Gu_DrawBezier (vertexType, uCount, vCount, indices, vertices) -> result

Original: func_0896AC54

- **Behaviour:** `GuList_DrawBezier(current, vertexType, uCount, vCount,
  indices, vertices)`, then return `Gu_UpdateStall?()`.

### Gu_CopyImage (pixelFormat, srcX, srcY, width, height, srcWidth, src, dstX, dstY, dstWidth, dst)

Original: func_0896ACA4

- **Behaviour:** `GuList_CopyImage(current, …)` with the same eleven
  arguments in the same order. No stall update.

### Gu_ClearColor (colour)

Original: func_0896AD38

- **Behaviour:** store `colour` AND 0xFFFFFF in the current context's
  `clearColour`. The alpha byte is **discarded** **[quirk Q-600]**.
- **PC:** state only; used by the next `Gu_Clear`.

### Gu_ClearStencil (stencil)

Original: func_0896AD54

- **Behaviour:** store `stencil` (u32, not masked) in the current context's
  `clearStencil`.

### Gu_ClearDepth (depth)

Original: func_0896AD64

- **Behaviour:** store `depth` (u32) in the current context's `clearDepth`
  (only its low 16 bits are used by the clear).

### Gu_Clear (flags)

Original: func_0896AD74

- **Description:** clear the colour, stencil and/or depth of the draw
  buffer by drawing rectangles in the GE's clear mode.
- **Inputs:** `flags`, u32: bit 0 colour, bit 1 stencil, bit 2 depth,
  bit 4 fast; other bits ignored.
- **Behaviour:** with the current context `c`, colour flag = bit 0,
  stencil flag = bit 1, depth flag = bit 2:
  1. If bit 4 is set: `GuList_ClearFast(c, c.pixelFormat, c.clearColour,
     c.clearStencil, c.clearDepth, colour flag, stencil flag, depth flag)`.
  2. Otherwise: `GuList_ClearRect(c, c.pixelFormat, c.scissorX0,
     c.scissorY0, c.scissorX1 − c.scissorX0 + 1, c.scissorY1 − c.scissorY0
     + 1, c.clearColour, c.clearStencil, c.clearDepth, colour flag,
     stencil flag, depth flag)`.

### Gu_Viewport (centreX, centreY, width, height)

Original: func_0896AE2C

- **Behaviour:** `GuList_Viewport(current, centreX, centreY, width,
  height)`.

### Gu_DepthRange (near, far)

Original: func_0896AE6C

- **Behaviour:** store `near` and `far` (s32) in the current context's
  `depthNear` and `depthFar`, then `GuList_DepthRange(current, near, far,
  depthOffset)` with the context's `depthOffset` (always 0 in this game).

### Gu_Offset (x, y)

Original: func_0896AEAC

- **Behaviour:** append `0x4C000000 | x << 4`, then `0x4D000000 | y << 4`
  (not masked).
- **PC:** the drawing-space position of the frame buffer's top-left pixel
  (the GE draws in a 4096 × 4096 space; a vertex at drawing position
  (X, Y) after the viewport lands on pixel (X − x, Y − y)).

### Gu_Ambient (colour)

Original: func_0896AEE8

- **Behaviour:** append `0x5C000000 | (colour AND 0xFFFFFF)`, then
  `0x5D000000 | colour >> 24`.
- **PC:** global ambient light colour (RGB) and alpha (colours are
  0xAABBGGRR: red in the low byte).

### Gu_Color (colour)

Original: func_0896AF2C

- **Behaviour:** `GuList_Material?(current, 7, colour)`: the material's
  ambient, diffuse and specular colour all set to `colour`.

### Gu_FrontFace (order)

Original: func_0896AF58

- **Behaviour:** `GuList_FrontFace?(current, order)` (cull command 0x9B).

### Gu_ShadeModel (mode)

Original: func_0896AF80

- **Behaviour:** `GuList_ShadeModel?(current, mode)` (command 0x50:
  0 flat, 1 smooth).

### Gu_Light (index, type, components, position)

Original: func_0896AFA8

- **Behaviour:** `GuList_Light?(current, index, type, components,
  position)`.

### Gu_LightMode (mode)

Original: func_0896AFE4

- **Behaviour:** append `0x5E000000 | (mode AND 1)`.
- **PC:** 1 = the specular part is added after texturing (separate specular
  colour); 0 = single colour.

### Gu_LightColor (index, component, colour)

Original: func_0896B00C

- **Behaviour:** `GuList_LightColor?(current, index, component, colour)`.

### Gu_TexMode (format, maxLevel, a, swizzle)

Original: func_0896B040

- **Behaviour:** `GuList_TexMode?(current, …)` with its four arguments in
  order (commands 0xC2, 0xC3 and a texture flush 0xCB).

### Gu_TexFilter (minFilter, magFilter)

Original: func_0896B07C

- **Behaviour:** append `0xC6000000 | magFilter << 8 | minFilter` (not
  masked).

### Gu_TexFunc (function, alphaUsed)

Original: func_0896B0A8

- **Behaviour:** store `alphaUsed` in the context's `texAlpha` and
  `function` in `texFunction`; append `0xC9000000 | colourDoubling << 16
  | alphaUsed << 8 | function` with the context's `colourDoubling` (not
  masked).
- **PC:** texture function and whether the texture's alpha is used; the
  colour doubling bit (state 21) is part of the same word.

### Gu_TexEnvColor (colour)

Original: func_0896B0E8

- **Behaviour:** append `0xCA000000 | (colour AND 0xFFFFFF)`.
- **PC:** the constant colour of texture function 2 (blend).

### Gu_TexWrap (u, v)

Original: func_0896B118

- **Behaviour:** append `0xC7000000 | v << 8 | u` (not masked).

### Gu_TexLevelMode (mode, bias)

Original: func_0896B144

- **Behaviour:** `GuList_TexLevelMode(current, mode, bias)`.

### Gu_TexMapMode (mode, lightU, lightV)

Original: func_0896B16C

- **Behaviour:**
  1. Store `mode` AND 3 in the context's `texMapMode`.
  2. Append `0xC0000000 | texProjMapMode << 8 | (mode AND 3)` with the
     context's `texProjMapMode`.
  3. Append `0xC1000000 | lightV << 8 | lightU` (not masked).
- **PC:** texture coordinate source: 0 from the vertex (with scale and
  offset), 1 texture matrix projection, 2 environment (shade) mapping from
  lights `lightU`, `lightV`.

### Gu_TexProjMapMode (mode)

Original: func_0896B1BC

- **Behaviour:** store `mode` AND 3 in `texProjMapMode`; append
  `0xC0000000 | (mode AND 3) << 8 | texMapMode`.
- **PC:** the input of the texture matrix in mapping mode 1: 0 position,
  1 texture coordinates, 2 normalised normal, 3 normal.

### Gu_TexSync ()

Original: func_0896B1F4

- **Behaviour:** append `0xCC000000`.
- **PSP only** (waits for texture transfers). **PC:** nothing.

### Gu_TexImage (level, width, height, bufferWidth, address)

Original: func_0896B214

- **Behaviour:** `GuList_TexImage(current, level, width, height,
  bufferWidth, address)`.

### Gu_TexOffset (u, v)

Original: func_0896B25C

- **Inputs:** `u`, `v`, f32.
- **Behaviour:** append `0x4A000000 |` float24(u), then `0x4B000000 |`
  float24(v).

### Gu_Fog (start, end, colour)

Original: func_0896B2A0

- **Inputs:** `start`, `end` f32, `colour` u32.
- **Behaviour:** `GuList_Fog(current, colour, start, end)`.

### Gu_AlphaFunc (function, reference, mask)

Original: func_0896B2C8

- **Behaviour:** append `0xDB000000 | (mask AND 0xFF) << 16 | (reference
  AND 0xFF) << 8 | function` (`function` not masked).
- **PC:** a fragment passes when (its alpha AND mask) compares to
  (reference AND mask) with `function` true.

### Gu_DepthFunc (function)

Original: func_0896B304

- **Behaviour:** append `0xDE000000 | function`.
- **PC:** a fragment passes when its depth compares to the stored depth
  with `function` (PSP depth values: 16-bit, as produced by the depth
  range).

### Gu_DepthMask (mask)

Original: func_0896B328

- **Behaviour:** append `0xE7000000 | mask`. 1 = depth writes off.

### Gu_PixelMask (mask)

Original: func_0896B34C

- **Behaviour:** append `0xE8000000 | (mask AND 0xFFFFFF)`, then
  `0xE9000000 | mask >> 24`.
- **PC:** bits set in `mask` are protected: those colour bits (low 24)
  and alpha bits (high 8) of the target are not written.

### Gu_Scissor (x, y, width, height)

Original: func_0896B390

- **Behaviour:** `GuList_Scissor?(current, x, y, width, height)`. That
  function (outside this page) stores `scissorX0` = x, `scissorY0` = y,
  `scissorX1` = x + width − 1, `scissorY1` = y + height − 1 and writes the
  scissor and region commands only while `scissorOn` is 1.

### Gu_StencilFunc (function, reference, mask)

Original: func_0896B3CC

- **Behaviour:** append `0xDC000000 | mask << 16 | reference << 8 |
  function` (not masked).

### Gu_StencilOp (onFail, onDepthFail, onPass)

Original: func_0896B400

- **Behaviour:** append `0xDD000000 | onPass << 16 | onDepthFail << 8 |
  onFail` (not masked).

### Gu_BlendFunc (operation, srcFactor, dstFactor, fixedA, fixedB)

Original: func_0896B434

- **Behaviour:** append `0xDF000000 | operation << 8 | dstFactor << 4 |
  srcFactor` (not masked), then `0xE0000000 | (fixedA AND 0xFFFFFF)`, then
  `0xE1000000 | (fixedB AND 0xFFFFFF)`.
- **PC:** result = operation(source × source factor, destination ×
  destination factor); factor 10 uses `fixedA` (source) or `fixedB`
  (destination).

### Gu_BoneMatrix (index, matrix)

Original: func_0896B494

- **Inputs:** `index` (u32), `matrix`: 16 f32, 4 rows of 4.
- **Behaviour:**
  1. Append `0xFF000000` (a no-op word) **[quirk Q-610]**.
  2. Append `0x2A000000 | index × 12` (not masked).
  3. For each row 0–3, for components 0, 1, 2 (the 4th component of each
     row is skipped): append `0x2B000000 |` float24(value). 12 data words.
- **PC:** skinning matrix `index` (a 4 × 3 matrix; rows are the x axis,
  y axis, z axis and translation).

### GuList_DrawArray (list, primitive, vertexType, count, indices, vertices)

Original: func_0896B55C

- **Description:** write a draw command with its vertex format and
  addresses.
- **Inputs:** `list`: a context; `primitive` (0–6); `vertexType` (u32);
  `count` (u32 vertex count); `indices`, `vertices`: addresses or none.
- **Behaviour:** [exact] in this order:
  1. If `vertexType` is non-zero: append `0x12000000 | (vertexType AND
     0xFFFFFF)`.
  2. If `indices` is given: append `0x10000000 | ((indices >> 24) AND 0xF)
     << 16`, then `0x02000000 | (indices AND 0xFFFFFF)`.
  3. If `vertices` is given: append `0x10000000 | ((vertices >> 24) AND
     0xF) << 16`, then `0x01000000 | (vertices AND 0xFFFFFF)`.
  4. Append `0x04000000 | (primitive AND 7) << 16 | count` (`count` not
     masked).
- **PC:** vertex type 0 keeps the previous format; no vertices (or
  indices) keeps the previous address, and the GE then continues from where
  the previous draw stopped reading **[quirk Q-614]**.

### GuList_DrawBezier (list, vertexType, uCount, vCount, indices, vertices)

Original: func_0896B630

- **Behaviour:** steps 1–3 as `GuList_DrawArray`, then append
  `0x05000000 | vCount << 8 | uCount` (not masked).
- **PC:** a Bézier patch of `uCount` × `vCount` control points, divided as
  set by `Gu_PatchDivision`.

### GuList_CopyImage (list, pixelFormat, srcX, srcY, width, height, srcWidth, src, dstX, dstY, dstWidth, dst)

Original: func_0896B700

- **Description:** a block copy between two images in memory, executed by
  the GE in list order.
- **Behaviour:** append, in this order (nothing masked except the
  addresses):
  1. `0xB2000000 | (src AND 0xFFFFFF)`
  2. `0xB3000000 | ((src >> 24) AND 0xF) << 16 | srcWidth`
  3. `0xEB000000 | srcY << 10 | srcX`
  4. `0xB4000000 | (dst AND 0xFFFFFF)`
  5. `0xB5000000 | ((dst >> 24) AND 0xF) << 16 | dstWidth`
  6. `0xEC000000 | dstY << 10 | dstX`
  7. `0xEE000000 | (height − 1) << 10 | (width − 1)`
  8. `0xEA000000 | 1` if `pixelFormat` is 3, else `0xEA000000` (16-bit
     pixels).
- **PC:** copy `width` × `height` pixels (4 bytes each for format 3, else
  2) from the image at `src` (row stride `srcWidth` pixels) starting at
  (`srcX`, `srcY`) to the image at `dst` (stride `dstWidth`) at
  (`dstX`, `dstY`), after the draws written before it and before those
  written after it.

### GuList_ClearFast (list, pixelFormat, colour, stencil, depth, colourFlag, stencilFlag, depthFlag)

Original: func_0896B7F4

- **Description:** clear by drawing vertical strips across a 512 × 272
  area.
- **Behaviour:** [exact]
  1. Clear colour value: for format 3, `colour | stencil << 24`; format 1,
     `colour | stencil << 31`; format 2, `colour | stencil << 28` (32-bit
     shifts, higher bits lost); format 0 or anything else, `colour`
     unchanged **[quirk Q-600]**.
  2. Strip width and count: format 3 → 32 vertices (16 strips of 32
     pixels); any other format → 16 vertices (8 strips of 64 pixels).
  3. Reserve the vertex block inside the list: let `after` = `cursor` + 8
     + 12 × vertex count (0xC8 or 0x188 bytes). Append `0x10000000 |
     ((after >> 24) AND 0xF) << 16` and `0x08000000 | (after AND
     0xFFFFFF)` (jump over the block), then fill the block and set `cursor`
     to `after`.
  4. Vertex i (from 0), 12 bytes each: u32 clear colour value at +0; u16 x
     at +4 = (i ÷ 2 + i mod 2) × strip width; u16 y at +6 = (i mod 2) ×
     272; u16 depth at +8 (low 16 bits of `depth`); bytes +10, +11 left as
     they were. So the pairs are the corners (0, 0)–(w, 272), (w, 0)–(2w,
     272)… up to x = 512.
  5. Append `0xD3000001 | depthFlag << 10 | stencilFlag << 9 | colourFlag
     << 8` (clear mode on).
  6. `GuList_DrawArray(list, 6 (sprites), 0x1280011C, vertex count, none,
     block)`: the written type is 0x80011C (2D mode, 16-bit positions,
     8888 colour).
  7. Append `0xD3000000` (clear mode off).
- **PC:** in the GE's clear mode the rectangles' colour, alpha and depth
  are written as selected by the flags, with no depth test, blending or
  texturing; the scissor rectangle and drawing region still limit them.
  So: fill [0, 512) × [0, 272) of the target, clipped to the scissor if
  enabled and to the target; colour bits get RGB from `colour` (if the
  colour flag), the alpha/stencil channel gets the stencil-derived value
  (if the stencil flag), depth gets the 16-bit depth (if the depth flag).
  The vertex type and addresses stay changed afterwards **[quirk Q-602]**.

### GuList_ClearRect (list, pixelFormat, x, y, width, height, colour, stencil, depth, colourFlag, stencilFlag, depthFlag)

Original: func_0896B9E0

- **Description:** clear by drawing one rectangle.
- **Behaviour:** [exact]
  1. Clear colour value as `GuList_ClearFast` step 1.
  2. Let `after` = `cursor` + 0x20. Append the BASE and jump words for
     `after` (as in `GuList_ClearFast` step 3); the 2 vertices fill the 24
     bytes after them; set `cursor` to `after`.
  3. Vertex 0: colour value, x = `x`, y = `y`, depth; vertex 1: colour
     value, x = `x` + `width`, y = `y` + `height`, depth (all u16, low 16
     bits; same 12-byte layout).
  4. Append the clear mode word as `GuList_ClearFast` step 5.
  5. `GuList_DrawArray(list, 6, 0x1280011C, 2, none, the vertices)`.
  6. Append `0xD3000000`.
- **PC:** fill the rectangle [x, x + width) × [y, y + height) in clear
  mode as above. Called with the stored scissor rectangle even when the
  scissor test is off **[quirk Q-601]**.

### GuList_Viewport (list, centreX, centreY, width, height)

Original: func_0896BB3C

- **Behaviour:** [exact] append in this order:
  1. `0x42000000 |` float24(float(`width` ÷ 2)), with ÷ the signed integer
     division truncating toward zero **[quirk Q-606]**;
  2. `0x43000000 |` float24(float(−`height` ÷ 2)) (negated first, then
     halved);
  3. `0x45000000 |` float24(float(`centreX`));
  4. `0x46000000 |` float24(float(`centreY`)).
- **PC:** a vertex with clip-space x, y (after the divide by w) lands at
  drawing position (centreX + x × scaleX, centreY + y × scaleY), scaleY
  negative (y up). The z scale and centre come from the depth range.

### GuList_DepthRange (list, near, far, offset)

Original: func_0896BBDC

- **Behaviour:** [exact]
  1. `mid` = (`near` + `far`) ÷ 2 (32-bit signed sum, division truncating
     toward zero) **[quirk Q-606]**.
  2. Append `0x44000000 |` float24(float(`mid`) − float(`near`)) (single
     precision subtraction).
  3. Append `0x47000000 |` float24(float(`mid`) + float(`offset`)).
  4. If `near` < `far` (signed): append `0xD6000000 | near`, then
     `0xD7000000 | far`; otherwise `0xD6000000 | far`, then `0xD7000000 |
     near` (not masked).
- **PC:** depth = centreZ + z × scaleZ, then fragments whose depth is
  outside [minimum, maximum] are discarded.

### GuList_TexLevelMode (list, mode, bias)

Original: func_0896BC80

- **Inputs:** `mode` (u32), `bias` (f32).
- **Behaviour:** [exact] `b` = `bias` × 16.0 (single precision), truncated
  toward zero to an integer, then clamped to −128..127 **[quirk Q-612]**.
  Append `0xC8000000 | (b AND 0xFF) << 16 | mode` (`mode` not masked).
- **PC:** mipmap level selection: mode 0 automatic + bias, 1 constant
  level = bias, 2 by slope; `b` / 16 is the bias in levels.

### GuList_TexImage (list, level, width, height, bufferWidth, address)

Original: func_0896BCD0

- **Behaviour:** [exact] append:
  1. `(0xA0 + level) << 24 | (address AND 0xFFFFFF)`
  2. `(0xA8 + level) << 24 | ((address >> 24) AND 0xF) << 16 |
     bufferWidth`
  3. `(0xB8 + level) << 24 | log2(height) << 8 | log2(width)`, where
     log2(n) is the position of the highest set bit (31 − leading zeros),
     so non-powers of two round down, and 0 gives −1 (all bits set)
     **[quirk Q-604]**.
  4. `0xCB000000` (texture flush).
  `level`, `bufferWidth` are not masked.
- **PC:** texture level `level` is the image at `address`, row stride
  `bufferWidth` pixels, size 2^log2(width) × 2^log2(height); the flush
  means the renderer must not reuse cached texture data for it.

### GuList_Fog (list, colour, start, end)

Original: func_0896BD54

- **Behaviour:** [exact]
  1. `d` = `end` − `start` (single precision). If `d` > 0 or `d` < 0,
     `scale` = 1.0 ÷ `d`; otherwise (zero, or not a number) `scale` = 0
     **[quirk Q-607]**.
  2. Append `0xCF000000 | (colour AND 0xFFFFFF)`, then `0xCD000000 |`
     float24(`end`), then `0xCE000000 |` float24(`scale`).
- **PC:** fog factor = clamp((view-space z + end) × scale, 0, 1), with
  view-space z negative in front of the camera; 1 = no fog, 0 = all fog
  colour. Use the truncated values.

### GuList_SetState (list, state, on)

Original: func_0896BDE0

- **Description:** write the enable/disable word of one state.
- **Inputs:** `state` u32, `on` 1 or 0 (written as is).
- **Behaviour:** if `state` (unsigned) is 22 or more, write nothing.
  Otherwise:

  | State | Meaning | Word |
  |-------|---------|------|
  | 0 | alpha test | `0x22000000 \| on` |
  | 1 | depth test | `0x23000000 \| on` |
  | 2 | scissor test | see below |
  | 3 | stencil test | `0x24000000 \| on` |
  | 4 | blending | `0x21000000 \| on` |
  | 5 | face culling | `0x1D000000 \| on` |
  | 6 | dithering | `0x20000000 \| on` |
  | 7 | fog | `0x1F000000 \| on` |
  | 8 | clip planes (depth clamp) | `0x1C000000 \| on` |
  | 9 | texturing | `0x1E000000 \| on` |
  | 10 | lighting | `0x17000000 \| on` |
  | 11–14 | lights 0–3 | `0x18000000`–`0x1B000000 \| on` |
  | 15 | line smoothing | `0x25000000 \| on` |
  | 16 | patch face culling | `0x26000000 \| on` |
  | 17 | colour test | `0x27000000 \| on` |
  | 18 | logic operation | `0x28000000 \| on` |
  | 19 | reverse normals | `0x51000000 \| on` |
  | 20 | patch facing | `0x38000000 \| on` |
  | 21 | colour doubling | see below |

  **Scissor (2), on:** with the context's stored rectangle, append
  `0xD4000000 | scissorY0 << 10 | scissorX0`, set `scissorOn` to 1, then
  append `0xD5000000 | scissorY1 << 10 | scissorX1`, `0x15000000`,
  `0x16000000 | scissorY1 << 10 | scissorX1`.
  **Scissor, off:** set `scissorOn` to 0; append `0xD4000000`, then
  `0xD5000000 | (height − 1) << 10 | (width − 1)` with the context's
  display `width` and `height`, `0x15000000`, `0x16000000 | (height − 1)
  << 10 | (width − 1)`. Nothing is masked.
  **Colour doubling (21):** set `colourDoubling` to 1 if `on` is non-zero,
  else 0; append the texture function word `0xC9000000 | colourDoubling
  << 16 | texAlpha << 8 | texFunction`.
- **PC:** each word switches the named renderer state. Scissor off means
  the scissor is the whole display (and the drawing region follows the
  scissor in both cases). Colour doubling multiplies the textured fragment
  colour by 2 (clamped), the game keeps it on ([system.md](system.md)).

### GuList_SetMatrix (list, type, matrix)

Original: func_0896BFEC

- **Inputs:** `type` s32; `matrix`: 16 f32, 4 rows of 4.
- **Behaviour:** [exact]
  - type 0 (projection): append `0x3E000000`, then for all 16 values in
    order `0x3F000000 |` float24(value).
  - type 1 (view): `0x3C000000`, then for rows 0–3, components 0–2,
    `0x3D000000 |` float24(value) (12 words; the 4th component of each row
    is skipped) **[quirk Q-610]**.
  - type 2 (world): the same with `0x3A000000` / `0x3B000000`.
  - type 3 (texture generation): the same with `0x40000000` /
    `0x41000000`.
  - any other type: nothing.
- **PC:** load the matrix (rows are the images of the x, y, z axes and the
  translation, as row vectors: position × matrix); with the float24
  truncation for exactness.

## Quirks

- **Q-600, the clear colour has no alpha; alpha comes from the stencil.**
  `Gu_ClearColor` keeps only the RGB bits. When clearing, the alpha bits of
  the clear colour are the clear stencil shifted into the format's alpha:
  8 bits (format 3, `stencil << 24`), 1 bit (format 1, `stencil << 31`, so
  only bit 0 of the stencil counts), 4 bits (format 2, `stencil << 28`),
  none for format 0. With the game's `Gu_ClearColor(0xFF000000)` and
  stencil 0, cleared pixels have alpha 0, not 0xFF. The engine clears
  alpha to the stencil-derived value, which matters for any blending that
  reads destination alpha.
- **Q-601, what a clear covers.** A normal clear draws exactly the stored
  scissor rectangle (inclusive corners, so x0..x1 + 1 exclusive), even
  when the scissor test is off; a fast clear (flag 0x10) covers 512 × 272
  from (0, 0) in strips, regardless of the scissor rectangle stored, but
  still clipped by the scissor test if it is on. Pixels 480–511 of each
  row (the buffer's padding) are cleared too in the fast case.
- **Q-602, a clear changes the vertex state.** The clear writes its own
  vertex type (0x80011C), BASE and vertex address. A later draw that
  passes vertex type 0 or no vertex address inherits them.
- **Q-603, unmasked fields.** Many arguments are OR-ed into the word
  without masking (draw counts, patch counts and division, offsets,
  stencil, blend and depth functions, texture filter, wrap, level mode,
  buffer widths, pixel formats, copy coordinates, bone index, depth
  minimum/maximum). Out-of-range values change neighbouring fields or the
  command itself. The game's values are in range as far as known; the
  engine must build the same words anyway.
- **Q-604, texture sizes are rounded down to powers of two; 0 breaks the
  word.** `GuList_TexImage` uses the highest set bit of the width and
  height. A size of 0 gives −1, whose bits cover the whole word: the word
  becomes a 0xFF (no-op) command, so the texture size stays what it was.
  The level number is not masked either (level 8 would write a buffer
  width command instead of an address).
- **Q-605, float parameters keep 24 bits.** Every float written (matrices,
  viewport, depth range, texture scale/offset, fog, specular) loses the low
  8 bits of its mantissa by truncation (toward zero in magnitude).
- **Q-606, integer halving.** The viewport scale is `width ÷ 2` and
  `−height ÷ 2` in integers (an odd size loses half a pixel), and the depth
  range centre is `(near + far) ÷ 2` in integers, with the scale computed
  as centre − near rather than (far − near) ÷ 2.
- **Q-607, fog with no distance.** When the fog end equals the start (or
  the difference is not a number), the fog scale is 0 instead of a
  division by zero, so the fog factor is 0 at every depth: everything is
  fully fogged while fog is enabled (verify on the PSP).
- **Q-608, swapping buffers writes no command.** `Gu_SwapBuffers` only
  changes the library's bookkeeping and the shown buffer. Drawing commands
  already in the list (or written after the swap in the same list) keep
  going to the old buffer; the new draw buffer is used from the next
  `Gu_Start` (context 0), which writes the frame buffer commands.
- **Q-609, enabling a state number above 21.** Nothing is written, but
  bit (state AND 31) of the state mask changes (state 32 sets bit 0). No
  visible effect: nothing reads the mask.
- **Q-610, matrix shapes.** View, world, texture and bone matrices are sent
  as 4 × 3 (the 4th value of each row is never sent, so it is effectively
  0, 0, 0, 1); only the projection matrix is 4 × 4. The bone matrix is
  preceded by a 0xFF000000 word, which the GE ignores.
- **Q-611, default depth buffer.** `Gu_DrawBuffer` sets an unset depth
  buffer to `drawBuffer + displayHeight × frameWidth × 4`, whatever the
  pixel format, and writes no command. The game sets the depth buffer
  explicitly afterwards, so there is no visible effect.
- **Q-612, mipmap bias range.** The bias is ×16, truncated toward zero and
  clamped to −128..127 (−8.0 to 7.9375 levels). For |bias| ≥ 2^27 the
  truncation overflows; the PSP's result there is untested (not used by
  the game).
- **Q-613, failed finish leaves the list open.** If updating the stall
  address fails in `Gu_FinishId` (context 0), the error is returned and the
  context is not closed. PSP only.
- **Q-614, draws without a vertex address continue.** When a draw passes
  no vertex (or index) address, no address command is written and the GE
  reads on from where the previous draw stopped (the GE advances its vertex
  and index addresses as it reads). An engine that interprets words must
  keep this running address.

## Open questions

- Functions outside this page, provisional names: `Gu_UpdateStall?`
  (tells the GE how far the immediate list is written; PSP only),
  `Gu_ResetContext?` (writes the reset values in the tables above),
  `GuList_Material?`, `GuList_FrontFace?`, `GuList_ShadeModel?`,
  `GuList_Light?`, `GuList_LightColor?`, `GuList_TexMode?`,
  `GuList_Scissor?` (the internal parts of the corresponding `Gu_…`
  wrappers), `GuDebug_SetDisplay?`, `GuDebug_SetDrawTarget?`,
  `GuDebug_Flush?`, `GuDebug_Flip?` (the library's debug-text overlay: the
  character queue is never filled in this game, so the flush draws
  nothing; PC: nothing).
- (Fixed in system.md.) [system.md](system.md) listed `Gu_Scissor?(x0, y0, x1, y1)` with
  exclusive corners; the function takes (x, y, width, height) and stores
  inclusive corners. The values the game passes give the same result
  either way only when x = y = 0.
- Which callers rely on Q-602 / Q-614 (draws with vertex type 0 or no
  vertex address). A search of the callers of `Gu_DrawArray` would settle
  it.
- Q-607: the exact GE fog formula when the scale is 0.
- The roles of the context fields at 0x00, 0x10, 0x14 and 0x38–0x44 (reset
  to 4, 100, 0 and 0); none of the functions on this page uses them.

## Verify on the running game

- After the start-up clear (colour 0xFF000000, stencil 0), the frame
  buffer's alpha is 0 (Q-600), e.g. with a PPSSPP frame dump.
- A fast clear clears columns 480–511 too (Q-601).
- Fog with equal start and end (if any level uses it) (Q-607).

## Derived from

The functions named on each entry and the jump tables of `Gu_FinishId`,
`Gu_Sync` and `GuList_SetState`; the reset values written by the library's
context reset; the constants 16.0 and 1.0 in the executable's data; the
public documentation of the PSP graphics engine's command set (as used by
open-source PSP SDKs and emulators).
