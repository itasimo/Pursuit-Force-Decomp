# Graphics library tail, compound shapes and physics front end

This page covers one contiguous stretch of the original, which holds three
unrelated groups of functions:

1. **The end of the graphics library** (continues [gu.md](gu.md)): the
   internal `GuList_…` parts of `Gu_Color`, `Gu_FrontFace`, `Gu_ShadeModel`,
   `Gu_Light`, `Gu_LightColor`, `Gu_TexMode` and `Gu_Scissor`; the graphics
   engine's signal and finish handlers; the library's context reset; the
   stall-address update; and the library's debug-text overlay. The
   vocabulary (command words, "append a word", list context, float24, the
   library state `gu`) is the one defined on [gu.md](gu.md).
2. **Compound collision shapes and bone-attached shape sets**: a collision
   shape made of child shapes, each with its own local transform, and the
   small structure in `Data\Characters\FullCharacter.pph` that moves those
   child shapes with a character's bones.
3. **The physics front end**: the game-facing wrappers around the single
   physics world (create, reset, step, ray/shape queries) and around rigid
   bodies (add to / remove from the world, matrices, velocities, forces).

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

### Graphics library: callback block

A global block of 0x30 bytes, given to the graphics engine as the argument
of both handlers when `Gu_Init` installs them ([states.md](states.md)).

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | function or none | signalCallback | called by `Gu_SignalHandler` (set by `Gu_SetCallback`, gu.md) |
| 0x04 | function or none | finishCallback | called by `Gu_FinishHandler` |
| 0x08 | 16 × u16 | signalHistory | the last 16 signal ids, ring buffer |
| 0x28 | s32 | signalCount | number of signals received; never reset (not even by `Gu_ResetContext`) |
| 0x2C | s32 | eventFlag | the library's event flag (PSP only); bit 0x1 is set on every signal |

### Graphics library: list context fields written by `Gu_ResetContext`

In addition to the fields listed on [gu.md](gu.md), `Gu_ResetContext`
writes these (no function on either page reads them):

| Offset | Reset value |
|--------|-------------|
| 0x00 | 4 |
| 0x10 | 100 |
| 0x14 | 0 |
| 0x38, 0x3C, 0x40, 0x44 | 0 |

### Debug-text overlay

The PSP graphics library can print 8 × 8-pixel characters straight into the
frame buffer. Text is queued in one of two buffers and drawn by
`GuDebug_Flush`. **Nothing in this game queues any text** (no function
writes queue entries), so every flush finds an empty queue and draws
nothing. PC: these functions may be implemented as described (they keep
only bookkeeping) or left empty with no visible difference.

| Name | Type | Meaning |
|------|------|---------|
| dbgBuffer | u32 | 0 or 1: the queue in use; toggled by `GuDebug_Flip` |
| dbgCount[2] | u32 each | number of queued characters per queue |
| dbgQueue[2] | 16 KiB each | queued characters, 16 bytes each (below) |
| dbgVramBase | u32 | start of video memory (set by `GuDebug_Init`) |
| dbgPixelFormat | s32 | from `GuDebug_SetDisplay` |
| dbgWidth, dbgHeight | s32 | from `GuDebug_SetDisplay` |
| dbgDrawBuffer | u32 | video memory offset, from `GuDebug_SetDrawTarget` |
| dbgFrameWidth | s32 | stride in pixels, from `GuDebug_SetDrawTarget` |
| font | 8 bytes per character | 8 rows, one byte per row; bit k of a row is column k (bit 0 = leftmost). The standard PSP SDK debug font, stored in the executable. |

Queue entry (16 bytes): 0x00 s32 x, 0x04 s32 y (top-left pixel), 0x08 u32
colour (already in the frame buffer's pixel format), 0x0C s8 character
code, 0x0D–0x0F unused.

### Compound shape

A collision shape whose children are other collision shapes. All collision
shapes share a header; the parts this page uses:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | classTable | the shape's method table (below) |
| 0x04 | u16 | type | shape type; 10 for a compound (2 is a box, 9 seen in `FullCharacter.pph`) |
| 0x06 | u16 | — | cleared by the shape base-class destructor |
| 0x08 | f32 | surfaceA | 0.3 in every shape in the data; set by `Body_SetSurface` |
| 0x0C | f32 | surfaceB | 0.3 in every shape in the data; set by `Body_SetSurface` |
| 0x10 | ptr | children | compound: array of `count` child-shape pointers. Other shapes: a vector (box: half-extents x, y, z), set by `Body_SetShapeExtents` |
| 0x14 | ptr | transforms | compound: `count` matrices (16 f32 each, 64 bytes), each child's transform relative to the compound |
| 0x18 | ptr | inverses | compound: `count` matrices, the rigid inverse of each transform |
| 0x1C | u32 | count | compound: number of children |

The header (the first 0x20 bytes) is copied as is when saving.

**Method table.** Each shape class has a table of methods. Slot k is
"method k"; each slot holds the function and a signed 16-bit adjustment
added to the object address before the call (0 for every slot of the
classes on this page). The slots used here:

| Slot | Role (all shape classes) | Compound class holds |
|------|--------------------------|----------------------|
| 1 | destroy (flags: bit 0 = also free the object's memory) | `CompoundShape_Destroy` |
| 2 | relocate after loading (base) | `CompoundShape_Relocate` |
| 3 | saved size in bytes | `CompoundShape_SavedSize` |
| 4 | save (dest, base) → end | `CompoundShape_Save` |
| 5 | — | `ReturnZero_103` |
| 6 | (transform, value), meaning unknown | `CompoundShape_Method6` |
| 7 | bounds (transform, minOut, maxOut) | `CompoundShape_GetBounds` |
| 8 | — | `Empty_276` |
| 9 | — | `ReturnFloatZero_025` |
| 11 | (value f32), meaning unknown | `Empty_277` |
| 12 | — | `ReturnZero_104` |
| 13 | — | `ReturnFloatZero_026` |
| 14 | — | none (empty slot) |
| 17, 18 | — | `ReturnZero_106`, `ReturnZero_107` |
| 19–23 | — | `Empty_278` … `Empty_282` |
| 25 | — | `ReturnZero_108` |
| 26, 28, 29, 31, 32 | — | `Empty_283` … `Empty_287` |
| 33 | — | `ReturnFloatZero_027` |

Slots 10, 15, 16, 24, 27, 30 and 34–37 hold functions outside this page.
The compound class derives from a shape base class, which derives from a
root class; their tables are switched in by `CompoundShape_Destroy`.

### Bone-attached shape set

Loaded from `FullCharacter.pph` (below). It places the children of one
compound shape on the bones of a character's skeleton.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr (file offset before relocation) | bones | `count` u32 bone numbers |
| 0x04 | u32 | count | number of attached children |
| 0x08 | ptr (file offset before relocation) | offsets | `count` vectors (4 f32, 16 bytes): each child's position in its bone's space |
| 0x0C | ptr (file offset before relocation) | compound | the compound shape whose children are moved |

In the shipped file: 10 children on bones 1, 9, 5, 17, 14, 13, 10, 6, 18,
15.

The skeleton passed to `BoneShapes_Update` has at 0x04 a pointer to its
bones, 0x110 bytes each; each bone's world matrix (16 f32) is at bone
offset 0xC0.

### `.pph` files (physics data)

Seen: `Data\Characters\FullCharacter.pph` (2560 bytes),
`Data\Objects\StandardBox.pph`. Layout of `FullCharacter.pph` as far as
this page needs it (offsets from the file start, little-endian):

| Offset | Content |
|--------|---------|
| 0x00 | u32 offset of rigid body A (0x10) |
| 0x04 | u32 offset of rigid body B (0x820) |
| 0x08 | u32 offset of the bone-attached shape set (0x920) |
| 0x10 | rigid body A (0x180 bytes) followed by its compound shape at 0x190 (10 box children) |
| 0x820 | rigid body B, its shape at 0x900 |
| 0x920 | bone-attached shape set, then its bone list and offsets |

Pointers inside the file (class tables, the body's shape pointer) hold
stale values from the tool that wrote the file; relocation replaces them.
A compound in a file is laid out exactly as `CompoundShape_Save` writes it.
The caller (outside this page) relocates the set with `BoneShapes_Relocate`
and the two bodies with a body relocation function outside this page.

### Rigid body (0x180 bytes)

Only the fields used on this page. A body's method table pointer is at
0x4C (not at 0).

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x08 | u32 | inWorld | non-zero while the body is in the world (maintained by the world, outside this page) |
| 0x0C | ptr | shape | the body's collision shape, or none |
| 0x38 | u32 | value38 | set by `Body_SetValue38`; meaning unknown |
| 0x3C | u32 | collisionFlags | set by `Body_SetCollisionFlags`; callers pass values with bit 30 set |
| 0x4C | ptr | classTable | the body's method table |
| 0x90 | 16 f32 | transform | the body's world matrix (row-major, row vectors; row 3 = position) |
| 0xD0 | 16 f32 | matrixB | a second matrix (in the files: the inverse of `transform`) |
| 0x110 | 4 f32 | velocity | linear velocity (by its use; inferred) |
| 0x120 | 4 f32 | angularVelocity | angular velocity (inferred) |
| 0x130 | 3 f32 | force | force accumulator (added to by `Body_AddForce`) |
| 0x140 | 3 f32 | torque | torque accumulator (added to by `Body_AddTorque`) |
| 0x160 | f32 | mass | 1.0 in `FullCharacter.pph` (inferred meaning) |
| 0x178 | u32 | value178 | set by `Body_SetValue178`; meaning unknown |
| 0x17C | u32 | value17C | set by `Body_SetValue17C`; meaning unknown |

Body method slots called on this page (table slot = offset ÷ 8): 1
(destroy, flags 3), 7, 8, 11 (returns a body; the game uses it to make a
second copy of a loaded body), 19.

### Body list

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | array of body pointers |
| 0x04 | u32 | count |

### Physics globals

| Name | Type | Meaning |
|------|------|---------|
| world | ptr | the physics world (0x180 bytes), created by `Physics_Init` |
| world + 0x138 | f32 | gravity, −9.81 |
| world + 0x164, + 0x168 | u32, u32 | set by `Physics_SetWorldHooks` |
| closestHit | 0x50 bytes | best hit found by the current query; its f32 at 0x40 is the hit distance (or fraction) |
| hitFound | u8 | set to 1 when `closestHit` is replaced |
| origin | 4 f32 | current physics origin (see `Physics_Reset`) |
| physFlagA, physFlagB, physFlagC | u8 each | set to 1 by `Physics_Reset`; read elsewhere |
| physValue | f32 | set to 0.7 by `Physics_Reset`; read elsewhere |
| physCounter | u32 | cleared by `Physics_ClearState` |
| physByte | u8 | cleared by `Physics_ClearState` |

Constants: 100000.0 (0x47C35000) and −100000.0 for "no bounds yet";
−9.81 (0xC11CF5C3) gravity; 0.7 (0x3F333333).

## Functions

### GuList_Material (list, components, colour)

Original: func_0896C2F0

- **Description:** internal part of `Gu_Color`: sets material colours.
- **Inputs:** `list`, list context; `components`, u32 bit set (bit 0
  ambient, bit 1 diffuse, bit 2 specular); `colour`, u32 0xAABBGGRR.
- **Output:** none.
- **Behaviour:** [exact] Let `rgb` = `colour` AND 0xFFFFFF.
  1. If bit 0 is set: append `0x55000000 | rgb` (material ambient colour),
     then `0x58000000 | (colour >> 24)` (material ambient alpha).
  2. If bit 1 is set: append `0x56000000 | rgb` (material diffuse).
  3. If bit 2 is set: append `0x57000000 | rgb` (material specular).
- **PC:** set those material colours (and the ambient alpha).

### GuList_FrontFace (list, order)

Original: func_0896C380

- **Inputs:** `order`, s32: 0 = clockwise, non-zero = counter-clockwise.
- **Behaviour:** append `0x9B000001` if `order` is 0, `0x9B000000`
  otherwise (command 0x9B: which winding is front-facing for culling).

### GuList_Light (list, index, type, components, position)

Original: func_0896C3AC

- **Inputs:** `index`, s32 light 0–3; `type`, s32 (0 directional,
  1 point, 2 spot); `components`, s32 (standard PSP values: 2 diffuse,
  6 diffuse and specular, 8 "powered diffuse"); `position`, 3 f32.
- **Behaviour:** [exact]
  1. `kind` = 2 if `components` is 8; otherwise 1 if `components` is 6;
     otherwise 0.
  2. Append, in this order: `((0x63 + 3 × index) << 24) |
     float24(position.x)`, `((0x64 + 3 × index) << 24) |
     float24(position.y)`, `((0x65 + 3 × index) << 24) |
     float24(position.z)` (light position x, y, z), then
     `((0x5F + index) << 24) | (type << 8) | kind` (light type). The
     command number is kept to 8 bits by the shift; `type` is not masked
     **[quirk Q-603]**.
- **PC:** light `index`: position (or direction for type 0), type and
  kind.

### GuList_LightColor (list, index, component, colour)

Original: func_0896C44C
Original: func_0896C520

- **Inputs:** `index`, s32; `component`, u32; `colour`, u32.
- **Behaviour:** [exact] Let `rgb` = `colour` AND 0xFFFFFF and `n` =
  3 × `index`. By `component`:
  - 1: append `((0x8F + n) << 24) | rgb` (light ambient colour).
  - 2: append `((0x90 + n) << 24) | rgb` (light diffuse colour).
  - 3: append the ambient word, then the diffuse word.
  - 4: append `((0x91 + n) << 24) | rgb` (light specular colour).
  - 6: append the diffuse word, then the specular word.
  - 0, 5 or any value above 6 (unsigned): nothing.

### GuList_TexMode (list, format, maxLevel, a, swizzle)

Original: func_0896C568

- **Inputs:** all s32: texture pixel format, highest mipmap level, a
  third value (standard: "multi-CLUT", 0 in practice), swizzle flag.
- **Behaviour:** [exact] Append `0xC2000000 | (maxLevel << 16) | (a << 8)
  | swizzle`, then `0xC3000000 | format`, then `0xCB000000` (texture
  flush). Nothing is masked **[quirk Q-603]**. No library state changes.

### GuList_Scissor (list, x, y, width, height)

Original: func_0896C5AC

- **Inputs:** all s32.
- **Reads / changes:** the context's `scissorOn`, `scissorX0`, `Y0`,
  `X1`, `Y1`.
- **Behaviour:** [exact] Let `x1` = x + width − 1 and `y1` = y + height − 1
  (32-bit).
  1. Store `scissorX0` = x, `scissorY0` = y, `scissorX1` = x1,
     `scissorY1` = y1.
  2. If `scissorOn` is non-zero, append `0xD4000000 | (y << 10) | x`,
     `0xD5000000 | (y1 << 10) | x1`, `0x15000000`, `0x16000000 | (y1 <<
     10) | x1` (scissor start and end, drawing region start and end).
     Values are not masked **[quirk Q-603]**.

### GuList_ShadeModel (list, mode)

Original: func_0896C62C

- **Behaviour:** append `0x50000001` if `mode` is non-zero (smooth),
  `0x50000000` if it is 0 (flat).

### Gu_SignalHandler (id, block)

Original: func_0896C658

- **Description:** called by the graphics engine when a list reaches a
  signal command. PSP only; the PC engine calls the same logic if it
  emulates signals (the game installs no signal callback of its own that
  is known to matter).
- **Inputs:** `id`, the signal's 16-bit value; `block`, the callback block.
- **Behaviour:** [exact]
  1. Let `v` = `id` AND 0xFFFF. Store `v` in `signalHistory[signalCount
     mod 16]` (signed remainder) and add 1 to `signalCount`.
  2. If `signalCallback` is set, call it with `v`.
  3. Set bit 0x1 of the event flag (PSP: wakes a waiting `Gu_Term`/sync).

### Gu_FinishHandler (id, block)

Original: func_0896C6D8

- **Behaviour:** if `finishCallback` is set, call it with `id` AND 0xFFFF.
  Nothing else.

### Gu_ResetContext ()

Original: func_0896C708

- **Description:** writes the library's reset values (called by
  `Gu_Init`).
- **Behaviour:**
  1. Library state: `displayWidth` 480, `currentContext` −1,
     `defaultsSent` 0, `frameWidth` 480, `drawBuffer`, `displayBuffer`,
     `depthBuffer`, `depthWidth` 0, `displayOn` 0, `callMode` 0, `current`
     none, `stateMask` 0, `pixelFormat` 1, `displayHeight` 272.
     (`initialised`, `vramBase` and the queue ids are not touched.)
  2. For each of the 5 contexts: field 0x00 = 4, `noStall` 0, field 0x10
     = 100, field 0x14 = 0, `pixelFormat` 1, `width` 480, `height` 272,
     `scissorOn` and the four scissor values 0, `depthNear` 0,
     `depthFar` 1, `depthOffset` 0, fields 0x38–0x44 0, `clearColour` 0,
     `clearStencil` 0, `clearDepth` 0xFFFF, `colourDoubling` 0,
     `texAlpha` 0, `texFunction` 0, `texProjMapMode` 0, `texMapMode` 0,
     `parent` −1.
  3. Set `signalCallback` and `finishCallback` to none.

### Gu_UpdateStall () -> result

Original: func_0896C814

- **Description:** tells the graphics engine how far the immediate list
  has been written.
- **Output:** s32: 0, or the negative error of the update.
- **Behaviour:**
  1. If `currentContext` is not 0, return 0.
  2. If the current context's `noStall` is non-zero, return 0.
  3. Set the stall address of the queued list `listId0` to the current
     context's `cursor`. A negative result is returned; otherwise 0.
- **PSP only.** **PC:** return 0 (or flush the recorded words so far).

### GuDebug_Flush ()

Original: func_0896C86C

- **Description:** draws the queued debug characters of the current queue
  into the frame buffer and empties the queue. In this game the queue is
  always empty, so nothing is drawn.
- **Reads / changes:** the overlay globals; frame buffer pixels.
- **Behaviour:**
  1. Let `n` = `dbgCount[dbgBuffer]`. If 0, return (nothing else changes).
  2. Read the overlay settings once (pixel format, width, height, draw
     buffer, frame width, video memory base).
  3. For each of the `n` entries in order: skip it unless `y + 7 <
     dbgHeight`, `x + 7 < dbgWidth`, `y ≥ 0` and `x ≥ 0` (signed). For
     each of the 8 rows r and 8 columns c of the character's font glyph
     (code read as a signed byte), if bit c of row r is set, write the
     colour at pixel (x + c, y + r) of the draw buffer (address = base +
     draw buffer + (x + c + (y + r) × frameWidth) × pixel size): format 3
     writes all 32 bits, any other format writes the low 16 bits. Clear
     bits leave the pixel unchanged.
  4. Set `dbgCount[dbgBuffer]` to 0.
- **PC:** nothing (the queue is never filled).

### GuDebug_Init ()

Original: func_0896CA84

- **Description:** called by `Gu_Init` after `Gu_ResetContext`
  ([states.md](states.md) calls it `GuDebug_Init`).
- **Behaviour:** record the start of video memory in `dbgVramBase`; set
  `dbgBuffer` to 0.

### GuDebug_Flip ()

Original: func_0896CAB0

- **Behaviour:** `dbgBuffer` becomes 1 if it was 0, else 0.

### GuDebug_SetDisplay (pixelFormat, width, height)

Original: func_0896CAC4

- **Behaviour:** store the three values in `dbgPixelFormat`, `dbgWidth`,
  `dbgHeight`.

### GuDebug_SetDrawTarget (pixelFormat, drawBuffer, frameWidth)

Original: func_0896CAE0

- **Behaviour:** store `drawBuffer` and `frameWidth`. The pixel format
  argument is ignored **[quirk Q-1100]**.

### BoneShapes_Relocate (set, base)

Original: func_0896CAF4

- **Description:** turns the file offsets of a loaded bone-attached shape
  set into addresses.
- **Inputs:** `set`; `base`, u32 address of the file's first byte.
- **Behaviour:** add `base` (u32 wrap) to `compound`, then to `bones`,
  then to `offsets`. The compound itself is not relocated here.

### BoneShapes_Update (set, skeleton)

Original: func_0896CB1C

- **Description:** moves each child of the set's compound shape to its
  bone's current position and orientation.
- **Inputs:** `set`; `skeleton` (see the Data section).
- **Reads / changes:** the compound's `transforms` and `inverses`.
- **Behaviour:** For `i` from 0 while `i < count` (count re-read each
  pass, unsigned): [exact]
  1. Copy the bone matrix (offset 0xC0 of bone number `bones[i]`) into a
     local matrix `M`.
  2. `Mat_RotateVec(t, M, offsets[i])` (the offset rotated into world
     orientation).
  3. `Vec_Add(M row 3, M row 3, t)` (position += t; row 3's w gets the
     value described by Q-900).
  4. Set `M[3][3]` to 1.0.
  5. `CompoundShape_SetChildTransform(compound, i, M)`.

### BoneShapes_GetTransform (set, index) -> matrix

Original: func_0896CCE0

- **Output:** the address of `compound.transforms[index]` (no bounds
  check).

### BoneShapes_SetChildValue (set, value)

Original: func_0896CCF4

- **Inputs:** `value`, f32.
- **Behaviour:** for `i` from 0 while `i < set.count` (re-read each pass):
  call method 11 of `compound.children[i]` with `value`. Uses the set's
  count, not the compound's.

### CompoundShape_Destroy (shape, flags)

Original: func_0896CD84

- **Description:** compound class method 1.
- **Inputs:** `shape` (may be none); `flags`, u32.
- **Behaviour:**
  1. If `shape` is none, return.
  2. Set its class table to the compound class's table.
  3. For `i` from 0 while `i < count` (re-read): if `children[i]` is not
     none, call its method 1 with flags 3 (destroy and free).
  4. `Heap_Free` on `children`, then `transforms`, then `inverses`
     (each clears the field if it was a heap block) **[quirk Q-1107]**.
  5. Set `count` to 0. Set the class table to the shape base class's,
     set the u16 at 0x06 to 0, then set the class table to the root
     class's.
  6. If `flags` bit 0 is set, `Heap_Free` the shape itself.

### CompoundShape_Relocate (shape, base)

Original: func_0896CE80

- **Description:** compound class method 2: fixes a compound loaded from
  a file.
- **Behaviour:**
  1. Add `base` to `children`, `transforms` and `inverses` (in that
     order).
  2. For `i` from 0 while `i < count` (re-read): add `base` to
     `children[i]`, then `Shape_Relocate(children[i], base)` (installs the
     child's class table by its type and calls its method 2).

### CompoundShape_SetChildTransform (shape, index, matrix)

Original: func_0896CF30

- **Behaviour:**
  1. Copy the 16 floats of `matrix` into `transforms[index]`.
  2. `Mat_InverseRigid(inverses[index], matrix)`.

### CompoundShape_GetBounds (shape, transform, minOut, maxOut)

Original: func_0896D020

- **Description:** compound class method 7: the axis-aligned bounds of
  all children.
- **Inputs:** `transform` is **not used** **[quirk Q-1101]**; `minOut`,
  `maxOut`: vectors.
- **Behaviour:** [exact]
  1. Set `maxOut` x, y, z to −100000.0, then `minOut` x, y, z to
     +100000.0 (w untouched).
  2. For `i` from 0 while `i < count` (re-read): call method 7 of
     `children[i]` with (`transforms[i]`, local `cmin`, local `cmax`);
     then `Vec_Max(maxOut, maxOut, cmax)`, then `Vec_Min(minOut, minOut,
     cmin)` (w components: Q-900).
  3. With no children the bounds stay inverted **[quirk Q-1102]**.

### CompoundShape_Method6 (shape, transform, value)

Original: func_0896D13C

- **Description:** compound class method 6 (role unknown).
- **Behaviour:** for `i` from 0 while `i < count` (re-read): call method 6
  of `children[i]` with (`transforms[i]`, `value`). `transform` is not
  used **[quirk Q-1101]**.

### CompoundShape_SavedSize (shape) -> bytes

Original: func_0896D1E0

- **Description:** compound class method 3.
- **Output:** u32 number of bytes `CompoundShape_Save` writes.
- **Behaviour:** [exact] With `n` = `count`: start from 0x20 + 4n; if `n`
  is not a multiple of 4, add 4 × (4 − n mod 4); add 64n twice; then for
  each child in order add its method 3 result.

### CompoundShape_Save (shape, dest, base) -> end

Original: func_0896D298

- **Description:** compound class method 4: writes the compound in the
  file layout, pointers stored as offsets from `base`.
- **Output:** the address just after what was written.
- **Behaviour:** [exact] (`count` is re-read from `shape` at every use.)
  1. `Lib_MemCopy(dest, shape, 0x20)`.
  2. Let `table` = dest + 0x20. Store `table − base` at dest + 0x10.
  3. `p` = `table` + 4 × count, plus 4 × (4 − count mod 4) if count is not
     a multiple of 4. Store `p − base` at dest + 0x14; copy 64 × count
     bytes from `transforms` to `p`; `p` += 64 × count.
  4. Store `p − base` at dest + 0x18; copy 64 × count bytes from
     `inverses`; `p` += 64 × count.
  5. For each child `i`: store `p − base` at `table[i]`; `p` = the result
     of the child's method 4 with (`p`, `base`).
  6. Return `p`. The copied class table pointer and child pointers are
     left as they were in memory; relocation replaces them on load.

### Physics_Init ()

Original: func_0896D3DC

- **Behaviour:**
  1. `Coll_CreatePairHandlers()`, `Coll_CreateSegmentHandlers()`, `DebugTri_Init(64)`.
  2. `w` = `Mem_Alloc(0x180)`. If not 0, `World_Construct(w, 1216, 131,
     32, 64)`.
  3. Store `w` in `world` and set `world`'s gravity (0x138) to −9.81
     **[quirk Q-1104]**.

### Physics_Shutdown ()

Original: func_0896D460

- **Behaviour:** `World_Destroy(world, 3)` (destroy and free), then
  `DebugTri_Free()`, `Coll_FreeSegmentHandlers()`,
  `Coll_FreePairHandlers()`. `world` keeps its old value **[quirk Q-1105]**.

### Physics_ClearState ()

Original: func_0896D49C

- **Behaviour:** set `physCounter` (u32) to 0 and `physByte` (u8) to 0.

### Physics_Reset ()

Original: func_0896D4B8

- **Behaviour:** [exact]
  1. `World_Clear(world)` (removes every body, resets the world's lists).
  2. A local vector with x, y, z = 0.0 and an **unset w**;
     `Coll_SetOffset(local)`; then copy all 4 floats of the local into
     `origin` **[quirk Q-1103]**.
  3. Set `physFlagA`, `physFlagB`, `physFlagC` to 1, `hitFound` to 0 and
     `physValue` to 0.7.

### Physics_Step (dt)

Original: func_0896D568

- **Inputs:** `dt`, f32.
- **Behaviour:** `World_Step(world, dt)`.

### Body_Clone (body) -> body

Original: func_0896D588

- **Behaviour:** call the body's method 11 (no other argument) and return
  its result. The game uses the result as a new body copied from `body`
  (name inferred from that use).

### Physics_CastClosest (a, b, c, d, flag)

Original: func_0896D5B4

- **Inputs:** four values passed through; `flag`, low 8 bits used.
- **Behaviour:** `World_CastClosest(world, a, b, c, d, flag AND 0xFF)`
  (which clears `hitFound`, sets `closestHit`'s distance to 100000.0 and
  runs the query; outside this page).

### Shape_QueryAtOrigin (object, a, b, c, unused, isShape)

Original: func_0896D5E8

- **Inputs:** `object`: a shape if `isShape` (low 8 bits) is non-zero,
  otherwise a body whose shape is used; `a`, `b`, `c` passed through; the
  fifth argument is ignored.
- **Behaviour:**
  1. `shape` = `object` if `isShape` AND 0xFF is non-zero, else
     `object.shape`.
  2. Two local matrices, each set with `Matrix_Identity`.
  3. `Ray_ShapeDispatch(shape, identity 1, identity 2, a, b, c)`.

### Physics_KeepClosestHit (hit)

Original: func_0896D680

- **Description:** hit callback of the queries: keeps the nearest hit.
- **Inputs:** `hit`, a 0x50-byte hit record.
- **Behaviour:** [exact] If `hit` distance (f32 at 0x40) < `closestHit`
  distance (strictly), copy the 0x50 bytes of `hit` into `closestHit`
  and set `hitFound` to 1 **[quirk Q-1106]**.

### Physics_SetWorldHooks (a, b)

Original: func_0896D6E4

- **Behaviour:** store `a` at `world` + 0x164 and `b` at `world` + 0x168.

### Body_AddToWorld (body)

Original: func_0896D6F8

- **Behaviour:** if `body.inWorld` is 0, `World_AddBody(world, body)`.

### Body_RemoveFromWorld (body)

Original: func_0896D72C

- **Behaviour:** if `body.inWorld` is non-zero, `World_RemoveBody(world,
  body)`.

### Body_Delete (body)

Original: func_0896D760

- **Behaviour:** if `body` is not none, call its method 1 with flags 3
  (destroy and free).

### Body_CallMethod7 (body)

Original: func_0896D798

- **Behaviour:** call the body's method 7 with no other argument (role
  unknown).

### Body_CallMethod8 (body)

Original: func_0896D7C4

- **Behaviour:** call the body's method 8 with no other argument.

### BodyList_AddToWorld (list)

Original: func_0896D7F0

- **Behaviour:** for `i` from 0 while `i < list.count` (re-read):
  `Body_AddToWorld(list.bodies[i])`.

### BodyList_RemoveFromWorld (list)

Original: func_0896D858

- **Behaviour:** the same with `Body_RemoveFromWorld`.

### BodyList_Get (list, index) -> body

Original: func_0896D8C0

- **Output:** `list.bodies[index]` (no bounds check).

### Body_SetValue38 (body, value)

Original: func_0896D8D4

- **Behaviour:** store `value` (u32) at body offset 0x38.

### Body_SetShapeExtents (body, vector)

Original: func_0896D8DC

- **Behaviour:** copy the 4 floats of `vector` to offsets 0x10–0x1C of
  `body.shape` (a box's half-extents). The shape is not checked
  **[quirk Q-1108]**.

### Body_SetCollisionFlags (body, flags)

Original: func_0896D918

- **Behaviour:** store `flags` (u32) in `body.collisionFlags`.

### BodyList_SetCollisionFlags (list, flags)

Original: func_0896D920

- **Behaviour:** for `i` from 0 while `i < list.count` (re-read): store
  `flags` in `list.bodies[i].collisionFlags`.

### Body_GetMass (body) -> f32

Original: func_0896D960

- **Output:** the f32 at body offset 0x160.

### Body_CallMethod19 (body)

Original: func_0896D968

- **Behaviour:** call the body's method 19 with no other argument.

### Body_SetTransform (body, matrix)

Original: func_0896D994

- **Behaviour:** copy the 16 floats of `matrix` into `body.transform`.

### Body_GetTransform (body, out)

Original: func_0896DA5C

- **Behaviour:** copy `body.transform` (16 floats) to `out`.

### Body_GetMatrixB (body, out)

Original: func_0896DB24

- **Behaviour:** copy `body.matrixB` (16 floats at 0xD0) to `out`.

### Body_TransformAddress (body) -> address

Original: func_0896DBEC

- **Output:** the address of `body.transform`.

### Body_SetVelocity (body, v)

Original: func_0896DBF4

- **Behaviour:** copy the 4 floats of `v` into `body.velocity`.

### Body_SetAngularVelocity (body, v)

Original: func_0896DC2C

- **Behaviour:** copy the 4 floats of `v` into `body.angularVelocity`.

### Body_GetVelocity (body, out)

Original: func_0896DC64

- **Behaviour:** copy `body.velocity` (4 floats) to `out`.

### Body_VelocityAddress (body) -> address

Original: func_0896DC9C

- **Output:** the address of `body.velocity`.

### Body_GetAngularVelocity (body, out)

Original: func_0896DCA4

- **Behaviour:** copy `body.angularVelocity` (4 floats) to `out`.

### Body_SetSurface (body, a, b)

Original: func_0896DCDC

- **Inputs:** `a`, `b`: f32.
- **Behaviour:** if `body.shape` is not none, store `a` in its
  `surfaceA` (0x08) and `b` in its `surfaceB` (0x0C).

### Body_AddForce (body, v)

Original: func_0896DD00

- **Behaviour:** `DynBody_AddForce(body, v)`: adds `v` x, y, z to the
  body's force (0x130–0x138), each as one f32 addition.

### Body_AddTorque (body, v)

Original: func_0896DD1C

- **Behaviour:** `DynBody_AddTorque(body, v)`: adds `v` x, y, z to the
  body's torque (0x140–0x148).

### Body_SetValue178 (body, value)

Original: func_0896DD38

- **Behaviour:** store `value` (u32) at body offset 0x178.

### Body_SetValue17C (body, value)

Original: func_0896DD40

- **Behaviour:** store `value` (u32) at body offset 0x17C.

## Quirks

- **Q-1100, debug overlay draw target ignores its pixel format.**
  `GuDebug_SetDrawTarget` keeps only the buffer and stride; the flush uses
  the pixel format given to `GuDebug_SetDisplay`. No visible effect in
  this game (nothing is ever queued).
- **Q-1101, compound methods ignore the compound's transform.**
  `CompoundShape_GetBounds` and `CompoundShape_Method6` pass each child
  only its own transform relative to the compound; the transform the
  caller passes is not used. Bounds therefore come out in the compound's
  own space, whatever transform is requested. The engine does the same.
- **Q-1102, empty compound bounds.** A compound with no children returns
  min = (100000, 100000, 100000) and max = (−100000, −100000, −100000).
- **Q-1103, reset origin has an undefined w.** `Physics_Reset` passes a
  vector whose fourth float is never set and copies that value into
  `origin.w`. Nothing known reads it; the engine may use 0.0.
- **Q-1104, failed world allocation.** If the 0x180-byte allocation
  fails, `world` becomes 0 and the gravity is written to address 0x138
  (crash on the PSP). Cannot happen in practice; the engine may stop
  with an error.
- **Q-1105, world pointer left after shutdown.** `Physics_Shutdown` frees
  the world but leaves `world` pointing to it. Any physics call after
  shutdown and before the next `Physics_Init` uses freed memory. The
  engine should keep the old (now invalid) state only if a caller is
  found that depends on it; none is known.
- **Q-1106, closest hit uses strict less-than.** Among hits at exactly
  the same distance the first one reported is kept, and no hit at a
  distance of 100000.0 or more is ever recorded.
- **Q-1107, destroying a loaded compound frees nothing.** A compound
  loaded from a file has its arrays inside the file's memory; `Heap_Free`
  finds no heap block for those addresses and does nothing (the fields
  are not even cleared). Only compounds built at run time free their
  arrays.
- **Q-1108, `Body_SetShapeExtents` does not check the shape.** A body
  without a shape makes it write to addresses 0x10–0x1C (crash on the
  PSP), whereas `Body_SetSurface` checks.

## Open questions

- Functions outside this page, provisional names: `Shape_Relocate`
  (installs a shape's class table from its type, then calls method 2),
  `Coll_CreatePairHandlers`, `Coll_CreateSegmentHandlers`, `DebugTri_Init` and their
  `…_Shutdown?` counterparts (physics sub-systems created before the
  world), `World_Construct`, `World_Destroy`, `World_Step`,
  `World_Clear`, `World_AddBody`, `World_RemoveBody`,
  `World_CastClosest`, `Coll_SetOffset`, `Ray_ShapeDispatch`,
  `DynBody_AddForce`, `DynBody_AddTorque`.
- What the four world-constructor numbers (1216, 131, 32, 64) size.
- The roles of body methods 7, 8, 11, 19, shape methods 6 and 11, the
  body fields 0x38, 0x178, 0x17C, the two shape surface values (friction
  and restitution are likely), `world` + 0x164/0x168, and the physics
  flags set by `Physics_Reset`.
- The meanings of 0x110/0x120 (velocity, angular velocity) and 0x160
  (mass) are inferred from names and data values only.
- The rest of the `.pph` format (body fields, shape type 9) belongs in a
  `docs/formats` page.
- `BoneShapes_SetChildValue` uses the set's count while the compound has
  its own; in the shipped file both are 10.

## Verify on the running game

- After loading a level with characters, the compound's child transforms
  follow the bones (`BoneShapes_Update`): e.g. dump body A's compound
  transforms in PPSSPP and compare with the bone matrices.
- Nothing is ever drawn by the debug overlay (dbgCount stays 0).

## Derived from

The functions named on each entry; the method tables of the compound
class and its two base classes; the callers in `Gu_Init` and the
character physics loader; the jump table of `GuList_LightColor`; the files
`Data\Characters\FullCharacter.pph` and `Data\Objects\StandardBox.pph`;
the public documentation of the PSP graphics engine's command set.
