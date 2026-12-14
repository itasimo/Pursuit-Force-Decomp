# Water shape and collision world

This page covers one contiguous stretch of the original holding two groups
of functions:

1. **The water shape** (collision shape type 15, called "positioned
   terrain" on [collision.md](collision.md)): a strip of simulated
   water laid along the level, made of *sections*, which the game builds
   and drops around the viewer as the viewer moves. Its surface is a
   "virtual pipes" height-field simulation: cells hold a water height, pipes
   between neighbouring cells hold a flow. The shape answers height
   queries (the boats ride on it), draws itself, and can be saved into and
   relocated inside a loaded block. Its debug messages call it `WATER`.
2. **The collision world** (the 0x180-byte world object of
   [physics.md](physics.md) and [collision.md](collision.md)):
   adding and removing bodies, the per-frame step, ground probes and the
   segment test used by ray casts.

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

All floats are IEEE single precision. Vectors are 4 floats; matrices are
4×4 floats, row-major, translation in bytes 0x30–0x3F (see
[math.md](math.md)). Class tables: each slot is 8 bytes, a signed 16-bit
`this` adjustment then the function; every adjustment used here is 0
(same convention as [collision.md](collision.md)). "Slot 0xNN" is the
byte offset in the table; physics.md numbers the same slots as offset ÷ 8.

### Water globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| waterTextures | 18 u32 (texture pointers) | 0 | the water's animation frames, filled by `Water_SetTextures`; read by the water drawing code. Called `surfaceTextures` on [shapes.md](shapes.md), whose "surface pieces" and "quads" are this page's rows and flat strips |
| waterTextureCount | u32 | 0 | number of entries in `waterTextures` |
| waterTextureFrame | u32 | 0 | the current frame, advanced by `Surface_NextFrame` (outside this page) |
| waterBuffers | 2 pointers | 0, 0 | two work buffers of 0x40000 bytes (alignment 16), used by the drawing code |
| waterBufferIndex | u32 | 0 | which buffer is current; flipped every frame by `WaterBuf_Flip` |
| waterBufferSize | u32 | 0 | 0x40000 once the buffers exist |
| waterBufferUsed | u32 | 0 | bytes used in the current buffer; reset every frame |
| waterDamping | f32 | 1.0 | multiplies every cell height each update (set by `Water_Update`: 0.95 or 1.0) |
| currentOffset | vec4 | 0 | the viewer position relative to `worldOrigin` (set by `Coll_SetOffset`) |
| previousOffset | vec4 | 0 | the value of `currentOffset` before the last `Coll_SetOffset` |
| worldOrigin | vec4 | 0 | set by `Coll_SetOrigin` (collision.md) |
| terrainOptionA | u8 | 0 | passed to the water drawing code |
| terrainOptionB | u8 | 1 | water on: when 0 the water shape answers no queries, does not update and does not draw |
| terrainOptionC | u8 | 1 | simulation on: when 0 no rows are built or dropped (see the entries) |
| lastOptionC | u8 | 1 | `terrainOptionC` as last seen by the water shape |
| terrainTolerance | f32 | 1.5 | amplitude of the random heights given to new cells |
| terrainHitFlag | u8 | 0 | set to 1 by `Water_Relocate` |
| lastQueryLine, lastQueryColumn | s32, s32 | −1, −1 | set by `Water_HeightAt` (see there) |
| lastQueryRow | pointer | 0 | the row record used by the last successful `Water_HeightAt` |
| randomState | u32 | | the state word of the table random generator used by `WaterGrid_RandomizeRow` (`Rand_TableFloat?`, outside this page) |

The names `terrainOption…`, `terrainTolerance` and `terrainHitFlag` are
those of collision.md (where their setters are).

### Water shape object (0x60 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | classTable | `waterClass` (below) |
| 0x04 | u16 | type | 15 |
| 0x06 | u16 | — | cleared by the shape base-class destructor |
| 0x10 | ptr | sections | `sectionCount` section records (32 bytes each) |
| 0x14 | u8 | mainActive | 1 while the main grid has rows |
| 0x15 | u8 | branchActive | 1 while the branch grid has rows |
| 0x18 | s32 | sectionCount | all sections (main and branch) |
| 0x1C | s32 | mainCount | the main strip's sections are 0 … `mainCount` − 1 |
| 0x20 | s32 | lastZ | viewer section along the main strip at the last update |
| 0x24 | s32 | lastX | viewer column (in units of 12) at the last update |
| 0x28 | ptr | mainGrid | grid record (below) of the main strip |
| 0x2C | ptr | branchGrid | grid record of the branch |
| 0x30 | s32 | branchBase | section index of the branch's first section |
| 0x34 | s32 | branchCount | number of branch sections |
| 0x38 | s32 | branchOrigin | the branch's first column, in units of 12 |
| 0x3C | f32 | meanLevel | mean cell height after the last update; subtracted from every cell at the next |
| 0x40 | s32 | mainLo | lowest main section wanted at the last update |
| 0x44 | s32 | mainHi | highest main section wanted |
| 0x48 | ptr | strips | flat-strip records (16 bytes each) for the drawing code |
| 0x4C | s32 | stripCount | records filled this update |
| 0x50 | s32 | stripCapacity | room in `strips` |
| 0x54 | s32 | branchSection | the main section where the branch starts (flag 2), or −1 |

### Section record (32 bytes)

The water is a strip of sections along z (the *main* strip, sections 0 …
`mainCount` − 1) and optionally one *branch* running along x (sections
`branchBase` … `branchBase` + `branchCount` − 1). Distances: one section is
12 units long and holds 3 lines of cells; a cell is 4 × 4 units.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x08 | s32 | lo | first cell column of the section (units of 4) |
| 0x0C | s32 | hi | last cell column (inclusive) |
| 0x10 | u32 | flags | 0x1 simulated (main strip); 0x2 the branch starts here; 0x4 junction (next to the branch); 0x8 junction direction |
| 0x14 | s32 | row | the grid row slot holding the section, or −1 when not built. For a section with flag 0x2 it holds instead the branch's first section index (copied to `branchBase`) |
| 0x18 | 3 × s8 | lineStart | per line (0–2): first cell updated, relative to `lo` |
| 0x1B | u8 | — | not used here |
| 0x1C | 3 × s8 | lineEnd | per line: last cell updated (inclusive) |
| 0x1F | u8 | built | 1 once the section's row has been built |

### Grid record (0x50 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | rows | `rowCount` row records (64 bytes each), a ring |
| 0x04 | s32 | rowCount | |
| 0x08 | s32 | firstRow | slot of the first (lowest) row |
| 0x0C | s32 | lastRow | slot of the last (highest) row |
| 0x10 | ptr | cells | the cell pool (16-byte cells) |
| 0x14 | s32 | cellCapacity | |
| 0x18 | s32 | cellStart | start of the used area (front) |
| 0x1C | s32 | cellEnd | end of the used area (back, exclusive) |
| 0x20 | s32 | cellLowStart | start of the lower part when the used area wraps |
| 0x24 | s32 | cellHighEnd | end of the upper part when the used area wraps |
| 0x28 | s32 | cellsUsed | |
| 0x2C | ptr | pipes | the pipe pool (16-byte pipes) |
| 0x30 … 0x44 | | | the same six fields for the pipe pool |
| 0x48, 0x4C | | — | not used here |

**Pools.** Each pool is a ring: the used area runs from `start` up to
`end` when it does not wrap (`start` ≤ `end`); when it wraps, it is
[`start`, `highEnd`) followed by [`lowStart`, `end`). Rows are allocated
at the back (`end`) when appended and at the front (`start`) when
prepended. The pipe allocators clear the two cell links of every pipe they
skip, so the flow update (which walks the whole used area) ignores them.

### Row record (64 bytes)

A row is the storage of one built section: 4 lines of cells, line 0 lowest
z. Line 3 of a row is the same memory as line 0 of the next row when the
two were built against each other, so each row owns lines 0–2 and the cell
update walks those three.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 + 4k | ptr | cells of line k (k = 0–3), indexed so that index 0 is column `lo` |
| 0x10 + 4k | ptr | the x pipes of line k: pipe j sits between cells j − 1 and j |
| 0x20 + 4k | ptr | the z pipes k = 0–4: pipe row k sits between line k − 1 and line k |
| 0x34 | s16 | width: cells per line in the section's own range (`hi` − `lo` + 1) |
| 0x36 | s16 | the section index owning the row, or −1 when the slot is free |
| 0x38 | s32 | originA: main grid: the section's `lo` (x origin in cells); branch grid: 3 × (index + `branchOrigin`) + 3 |
| 0x3C | s32 | originB: main grid: 3 × section index (z origin in lines); branch grid: the section's `lo` |

Lines 0 and 3 may be wider than lines 1–2 (they cover the union of the
section's range and the neighbour's), and extend to negative indices.

**Cell (16 bytes):** 0x00 f32 height; 0x04 f32 pressure; 0x08 f32 sum of
the two x flows; 0x0C f32 sum of the two z flows.

**Pipe (16 bytes):** 0x00 f32 flow; 0x04 f32 conductance (1.0 inside, 0.0
on borders); 0x08 ptr cell A; 0x0C ptr cell B (either may be none). Flow is
positive from A to B.

**Rest state.** A new cell has height 0.0 and pressure 12.2625
(= (0 + 5) × 9.81 × 0.25, the cell update's formula).

### Flat-strip record (16 bytes)

Filled by `Water_Update` for sections that are in view but not simulated.

| Offset | Main strip (kind 2) | Branch (kind 1) |
|--------|---------------------|-----------------|
| 0x00 | f32 x start (`lo` × 4) | f32 x (column × 12) |
| 0x04 | f32 z (section × 12) | f32 z start (`lo` × 4) |
| 0x08 | f32 length ((`hi` − `lo`) × 4) | f32 length |
| 0x0C | s32 kind | s32 kind |

### Water class table (`waterClass`)

| Slot | Entry |
|------|-------|
| 0x08 | `Water_Destroy` |
| 0x10 | `Water_Relocate` |
| 0x18 | `Water_SavedSize` |
| 0x20 | `Water_Save` |
| 0x28 | `ReturnZero_103` |
| 0x30 | `Water_Draw` |
| 0x38 | `Water_GetBounds` |
| 0x40 | `Water_DrawProjected` |
| 0x48 | `ReturnFloatZero_025` |
| 0x50 | `Shape_ZeroTwoOutputs?` (writes 0.0 to its fourth and fifth arguments) |
| 0x58 | `Empty_277` |
| 0x60 | `ReturnZero_104` |
| 0x68 | `ReturnFloatZero_026` |

The shape base class and root class tables are those of physics.md.

### Collision world (0x180 bytes)

Fields used here (others on physics.md and collision.md). The world is
itself a list header.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | first body in the list |
| 0x04 | ptr | last body |
| 0x08 | ptr | list cursor |
| 0x0C | u32 | number of bodies in the list |
| 0x10 | … | the broad phase (`Sap_…` functions, collision-pairs.md); the world's 0x2C is its group table |
| 0x138 | f32 | gravity (−9.81) |
| 0x13C | ptr | contact records (32 bytes each) |
| 0x140 | u32 | contacts in use |
| 0x144 | u32 | contact capacity |
| 0x148 | u32 | terrainCount: bodies whose shape is type 14 or 15 |
| 0x14C | ptr | firstWater: first body with a type-15 shape, or none |
| 0x150 | u32 | waterCount |
| 0x154 | ptr | firstStatic: first kind-2 body, or none |
| 0x158 | u32 | staticCount |
| 0x15C | ptr | firstDynamic: first other body, or none |
| 0x160 | u32 | dynamicCount |
| 0x164 | function or none | hook called by `World_SegmentTestBody` for bodies with a shape |
| 0x168 | function or none | hook called for kind-3 bodies without a shape |
| 0x16C | … | the contact pool (`ContactPool_…`) |
| 0x17C | f32 | waterLevel: y of the last water body added |

Body fields (collision.md): 0x00 next, 0x04 previous, 0x08 world,
0x0C shape, 0x38 group, 0x3C id, 0x44 kind, 0x4C class table. Body class
slots used here: 0x28 step (dt, gravity), 0x30 transform changed, 0x50
per-frame update, 0x60 broadcast, 0x68 get transform (out matrix), 0xA0
probe ground (point, record) → bool, 0xA8 segment touches bounds (a, b) →
bool.

The ground record (0x50 bytes) is the one of collision.md (0x14 height,
0x48 body, 0x4C hint).

## Functions

### Water_SetTextures (list, count)

Original: func_089771A4

- **Description:** installs the water's animation frames and creates the
  two work buffers if needed.
- **Inputs:** `list`, address of `count` u32 entries, or none; `count`,
  s32.
- **Output:** none.
- **Reads / changes:** `waterTextures`, `waterTextureCount`,
  `waterBuffers`, `waterBufferSize`, `waterBufferUsed`; the heap.
- **Behaviour:**
  1. If `list` is not none and `count` > 0 (signed): copy entries 0 …
     `count` − 1 of `list` into `waterTextures` and set
     `waterTextureCount` to `count`. There is no limit on `count`: more
     than 18 entries would overwrite whatever follows the table (not
     expected from the game's callers).
     Otherwise set `waterTextureCount` to 0.
  2. If `waterBuffers[0]` is none, set it to `Heap_Alloc(16, 0x40000)`.
  3. If `waterBuffers[1]` is none, set it to `Heap_Alloc(16, 0x40000)`.
  4. Set `waterBufferSize` to 0x40000 and `waterBufferUsed` to 0.

### Water_ClearTextures ()

Original: func_0897727C

- **Description:** forgets the frames and frees the work buffers.
- **Behaviour:**
  1. For each index below `waterTextureCount` (unsigned): if the entry is
     not 0, set it to 0.
  2. Set `waterTextureCount` to 0.
  3. If `waterBuffers[0]` is not none: `Heap_Free(&waterBuffers[0])`, then
     set it to none. The same for `waterBuffers[1]`.
  4. Set `waterBufferSize` and `waterBufferUsed` to 0.

### WaterBuf_Flip ()

Original: func_08977328

- **Description:** called by `Frame_Start` every frame: switches work
  buffer.
- **Behaviour:**
  1. Set `waterBufferUsed` to 0.
  2. Set `waterBufferIndex` to 1 if it was 0, else to 0.

### WaterGrid_AllocCellsBack (grid, n) -> cells

Original: func_08977344

- **Description:** takes `n` cells at the back of the cell pool.
- **Inputs:** `grid`; `n`, s32.
- **Output:** address of the first cell taken.
- **Behaviour:** **[exact]**
  1. Add `n` to `cellsUsed`. If `cellsUsed` > `cellCapacity` (signed):
     print `WATER (cells) - FATAL, %d\n` with `cellsUsed` and stop for
     ever **[quirk Q-1400]**.
  2. If `cellEnd` + `n` > `cellCapacity`: set `cellHighEnd` to `cellEnd`,
     the start index to 0 and `cellEnd` to `n`. Otherwise the start index
     is `cellEnd`; add `n` to `cellEnd`.
  3. Return `cells` + 16 × start index.

### WaterGrid_FreeCellsBack (grid, n)

Original: func_089773C8

- **Behaviour:**
  1. Subtract `n` from `cellsUsed` and from `cellEnd`.
  2. If `cellEnd` is now negative: set `cellEnd` to `cellStart` +
     `cellsUsed`, `cellLowStart` to 0 and `cellHighEnd` to
     `cellCapacity`.

### WaterGrid_AllocCellsFront (grid, n) -> cells

Original: func_08977408

- **Behaviour:** **[exact]**
  1. Add `n` to `cellsUsed`; if it is > `cellCapacity`, print
     `WATER (cells) - FATAL, %d\n` and stop for ever **[quirk Q-1400]**.
  2. If `cellStart` − `n` < 0: set `cellLowStart` to `cellStart` and
     `cellStart` to `cellCapacity` − `n`. Otherwise subtract `n` from
     `cellStart`.
  3. Return `cells` + 16 × `cellStart`.

### WaterGrid_FreeCellsFront (grid, n)

Original: func_0897748C

- **Behaviour:**
  1. Subtract `n` from `cellsUsed`; add `n` to `cellStart`.
  2. If `cellStart` ≥ `cellCapacity`: set `cellLowStart` to 0,
     `cellStart` to `cellEnd` − `cellsUsed` and `cellHighEnd` to
     `cellCapacity`.

### WaterGrid_AllocPipesBack (grid, n) -> pipes

Original: func_089774D4

- **Description:** as `WaterGrid_AllocCellsBack` for the pipe pool.
- **Behaviour:** **[exact]**
  1. Add `n` to `pipesUsed`; if it is > `pipeCapacity`, print
     `WATER (pipes) - FATAL, %d\n` with `pipesUsed` and stop for ever
     **[quirk Q-1400]**.
  2. If `pipeEnd` + `n` > `pipeCapacity`: for every pipe from `pipeEnd`
     up to `pipeCapacity` − 1 set cell A and cell B to none (the capacity is
     re-read each pass); set `pipeHighEnd` to `pipeEnd`, the start index
     to 0 and `pipeEnd` to `n`. Otherwise the start is `pipeEnd`; add `n`.
  3. Return `pipes` + 16 × start.

### WaterGrid_FreePipesBack (grid, n)

Original: func_0897759C

- **Behaviour:** as `WaterGrid_FreeCellsBack` on the pipe fields.

### WaterGrid_AllocPipesFront (grid, n) -> pipes

Original: func_089775DC

- **Behaviour:** **[exact]**
  1. Add `n` to `pipesUsed`; overflow as in `WaterGrid_AllocPipesBack`.
  2. If `pipeStart` − `n` < 0: for every pipe from 0 up to `pipeStart` − 1
     set both cell links to none; set `pipeLowStart` to `pipeStart` and
     `pipeStart` to `pipeCapacity` − `n`. Otherwise subtract `n`.
  3. Return `pipes` + 16 × `pipeStart`.

### WaterGrid_FreePipesFront (grid, n)

Original: func_089776A4

- **Behaviour:** as `WaterGrid_FreeCellsFront` on the pipe fields.

### WaterGrid_Reset (grid)

Original: func_089776EC

- **Description:** empties both pools and frees every row slot (the
  storage is not cleared).
- **Behaviour:**
  1. Cell pool: start 0, end 0, lowStart 0, highEnd `cellCapacity`, used
     0. Pipe pool: the same with `pipeCapacity`.
  2. Set `firstRow` and `lastRow` to 0.
  3. For each row slot below `rowCount`: set its owner (0x36) to −1.

### WaterGrid_FreeBuffers (grid)

Original: func_08977764

- **Behaviour:**
  1. `Heap_Free(&grid.cells)`, `Heap_Free(&grid.pipes)`,
     `Heap_Free(&grid.rows)`, in that order.

### WaterGrid_Relocate (grid, base)

Original: func_0897779C

- **Behaviour:**
  1. Add `base` to `rows`, `cells` and `pipes`. The pointers inside row
     records and pipes are not touched (see the open questions).

### WaterGrid_RemoveLastRow (grid, section, lo, hi, nextLo, nextHi)

Original: func_089777C4

- **Description:** drops the row at `lastRow`, which was built by
  `WaterGrid_AppendRow` with these ranges.
- **Inputs:** `section` (not used); `lo`, `hi`, the section's range;
  `nextLo`, `nextHi`, the range line 3 was built with.
- **Behaviour:** **[exact]**
  1. The row is slot `lastRow`. Set its owner to −1.
  2. For j from 0 while j < the row's width (re-read each pass): z pipe 1,
     entry j: set cell B to none and conductance to 0.0 (this restores the
     neighbour's line-3 border).
  3. `w3` = width, plus (`lo` − `nextLo`) if `nextLo` < `lo`, plus
     (`nextHi` − `hi`) if `hi` < `nextHi`.
  4. `WaterGrid_FreeCellsBack(grid, 2 × width + w3)`.
  5. `WaterGrid_FreePipesBack(grid, (2 × width + w3 + 3) + (width + 2 ×
     w3))`.
  6. Subtract 1 from `lastRow`; if negative, set it to `rowCount` − 1.

### WaterGrid_RemoveFirstRow (grid, section, lo, hi, prevLo, prevHi)

Original: func_089778B0

- **Description:** drops the row at `firstRow`, built by
  `WaterGrid_PrependRow`.
- **Behaviour:** **[exact]**
  1. The row is slot `firstRow`. Set its owner to −1.
  2. For each j below the width: z pipe 3, entry j: set cell A to none and
     conductance to 0.0.
  3. `w0` = width plus the extensions of (`prevLo`, `prevHi`) beyond
     (`lo`, `hi`), as in the previous entry.
  4. `WaterGrid_FreeCellsFront(grid, 2 × width + w0)`, then
     `WaterGrid_FreePipesFront(grid, (2 × width + w0 + 3) + (width + 2 ×
     w0))`.
  5. Add 1 to `firstRow`; if it equals `rowCount`, set it to 0.

### WaterGrid_Empty (grid, section)

Original: func_08977998

- **Behaviour:**
  1. Set the owner of row slot `firstRow` to −1 (only that slot).
  2. Set `firstRow` and `lastRow` to 0 and reset both pools as in
     `WaterGrid_Reset` step 1. `section` is not used.

### WaterGrid_ClearAll (grid, sections)

Original: func_089779EC

- **Description:** unbuilds every section that owns a row of the grid.
- **Inputs:** `sections`, the water shape's section array.
- **Behaviour:**
  1. For each row slot below `rowCount`: if its owner is not −1, set that
     section's `built` to 0 and its `row` to −1, then set the owner to −1.
  2. Set `firstRow` and `lastRow` to 0 and reset both pools.

### WaterGrid_RemoveLoneRow (grid, section, lo, hi, lo0, hi0, lo3, hi3, fromFirst)

Original: func_08977A94

- **Description:** drops a row built by `WaterGrid_AddLoneRow`.
- **Inputs:** `fromFirst`, u8 (the ninth argument); the ranges the row was
  built with: section (`lo`, `hi`), line 0 (`lo0`, `hi0`), line 3
  (`lo3`, `hi3`). `section` is not used.
- **Behaviour:** **[exact]**
  1. The row is slot `firstRow` if `fromFirst` is non-zero, else slot
     `lastRow`. Set its owner to −1.
  2. `w0` = width plus the extensions of (`lo0`, `hi0`); `w3` likewise for
     (`lo3`, `hi3`); `total` = 2 × width + `w3` + `w0`.
  3. `WaterGrid_FreeCellsFront(grid, total)`, then
     `WaterGrid_FreePipesFront(grid, (total + 4) + (2 × w3 + width) + 2 ×
     w0)`. Both free from the front whichever end the row is at **[quirk
     Q-1401]**.
  4. If `firstRow` ≠ `lastRow`: if `fromFirst`, add 1 to `firstRow`
     (wrapping to 0 at `rowCount`); otherwise subtract 1 from `lastRow`
     (wrapping to `rowCount` − 1). If they are equal nothing changes.

### WaterGrid_UpdatePipes (grid, dt)

Original: func_08977BBC

- **Description:** accelerates every pipe's flow by the pressure
  difference of its two cells.
- **Inputs:** `dt`, f32.
- **Behaviour:**
  1. If `pipeEnd` ≥ `pipeStart`: walk pipes `pipeStart` … `pipeEnd` − 1.
     Otherwise walk `pipeLowStart` … `pipeEnd` − 1, then `pipeStart` …
     `pipeHighEnd` − 1. The end of each range is re-read every pass.
  2. For each pipe whose cell A and cell B are both set: **[exact]** flow
     = flow + ((A.pressure − B.pressure) × `dt`) × conductance.

### WaterGrid_UpdateCells (grid, sections, sum, dt, level) -> count

Original: func_08977D2C

- **Description:** moves water between cells by the pipe flows, applies
  damping and the level correction, and recomputes pressure.
- **Inputs:** `sections`; `sum`, address of an f32 accumulator; `dt` and
  `level`, f32.
- **Output:** s32, the number of cells updated.
- **Reads / changes:** cells; `*sum`; reads `waterDamping`.
- **Behaviour:**
  1. `total` = 0.0, `count` = 0.
  2. For each row slot from 0 below `rowCount`, whose owner `s` is not −1:
     for line k = 0, 1, 2: for i from `sections[s].lineStart[k]` while i ≤
     `lineEnd[k]` (signed bytes, the end re-read each pass): with `c` =
     cell i of line k, `p0`, `p1` = x pipes i and i + 1 of line k, `q0` =
     z pipe k entry i, `q1` = z pipe k + 1 entry i: **[exact]**
     1. Set `c`'s x-flow sum to `p0.flow` + `p1.flow` and z-flow sum to
        `q0.flow` + `q1.flow`.
     2. `h` = `c.height` + ((((`p0.flow` − `p1.flow`) + `q0.flow`) −
        `q1.flow`) × `dt`) × 5.05 × 0.0625.
     3. `h` = `h` × `waterDamping`; then `h` = `h` − `level`; store `h`.
     4. `c.pressure` = ((`h` + 5.0) × 9.81) × 0.25.
     5. `total` = `total` + `h`; `count` + 1.
  3. Add `total` to `*sum` (`*sum` + `total`). Return `count`.

### WaterGrid_SavedSize (grid) -> bytes

Original: func_08977EB4

- **Output:** 0x50 + 64 × `rowCount` + 16 × `cellCapacity` + 16 ×
  `pipeCapacity`.

### WaterGrid_Save (grid, dest, base) -> end

Original: func_08977EDC

- **Description:** copies the grid record and its three arrays into a
  block, storing offsets from `base` in place of the pointers.
- **Behaviour:**
  1. Copy the 0x50-byte record to `dest` (`Lib_MemCopy`). Set dest's
     `rows` to (`dest` + 0x50) − `base`.
  2. Copy 64 × `rowCount` bytes of rows there. Set dest's `cells` to the
     position after them, minus `base`; copy 16 × `cellCapacity` bytes.
     Set dest's `pipes` likewise; copy 16 × `pipeCapacity` bytes.
  3. Return the address after the pipes.

### WaterGrid_RandomizeRow (grid, slot, section, kFrom, kTo, amplitude)

Original: func_08977FA4

- **Description:** gives the updated cells of some lines random heights.
- **Behaviour:**
  1. For line k from `kFrom` to `kTo` inclusive: for i from
     `section.lineStart[k]` to `section.lineEnd[k]` (end re-read):
     **[exact]** cell i of line k of row `slot` gets height
     (`Rand_TableFloat?(randomState)` − 0.5) × `amplitude`. One random
     draw per cell in this order.

### WaterGrid_ZeroJunctionLow (mainGrid, mainSlot, branchGrid, branchSlot, offset)

Original: func_0897809C

- **Behaviour:**
  1. For k = 0, 1, 2: set to 0.0 the height of cell `offset` + k of line 0
     of the main row, and of the last cell (width − 1) of line 3 − k of
     the branch row. Only line 0 of the main row is used for all three k.

### WaterGrid_ZeroJunctionHigh (mainGrid, mainSlot, branchGrid, branchSlot, offset)

Original: func_08978108

- **Behaviour:**
  1. For k = 0, 1, 2: set to 0.0 the height of cell `offset` + k of line 3
     of the main row and of cell 0 of line 3 − k of the branch row.

### WaterGrid_AddLoneRow (grid, owner, originA, originB, lo, hi, lo0, hi0, lo3, hi3, high, reset) -> slot

Original: func_08978164

- **Description:** builds a row whose lines 0 and 3 are both its own
  (borders on both sides).
- **Inputs:** `owner`, s16 section index; `originA`, `originB` for 0x38 /
  0x3C; the section's range `lo`–`hi`; line 0's neighbour range
  `lo0`–`hi0`; line 3's `lo3`–`hi3`; `high`, `reset`, u8.
- **Output:** the row slot used.
- **Behaviour:** **[exact]**
  1. Choose the slot: if `reset`: slot 0, and set `firstRow` and `lastRow`
     to 0. Else if `firstRow` = `lastRow`: slot `firstRow`, nothing moves.
     Else if `high`: slot `lastRow`, then add 1 to `lastRow` (0 at
     `rowCount`). Else slot `firstRow`, then subtract 1 from `firstRow`
     (`rowCount` − 1 below 0). **[quirk Q-1402]**
  2. Set the row's owner. `W` = `hi` − `lo` + 1; `W3` = max(`hi`, `hi3`) −
     min(`lo`, `lo3`) + 1; `W0` = max(`hi`, `hi0`) − min(`lo`, `lo0`) + 1.
  3. Cells: `c` = `WaterGrid_AllocCellsBack(grid, W0 + 2W + W3)`; line 0 at
     `c`, line 1 at `c` + 16·`W0`, line 2 at line 1 + 16·`W`, line 3 at
     line 2 + 16·`W`.
  4. X pipes: `p` = `WaterGrid_AllocPipesBack(grid, (W0 + 2W + W3) + 4)`;
     line 0 at `p`, line 1 at `p` + 16·`W0` + 16, line 2 at line 1 +
     16·`W` + 16, line 3 at line 2 + 16·`W` + 16.
  5. Z pipes: `q` = `WaterGrid_AllocPipesBack(grid, 2W0 + W + 2W3)`; z0 at
     `q`, z1 at `q` + 16·`W0`, z2 at z1 + 16·`W0`, z3 at z2 + 16·`W`, z4 at
     z3 + 16·`W3`.
  6. If `lo0` < `lo`, add 16 × (`lo` − `lo0`) to line 0, x-pipe line 0,
     z0 and z1. If `lo3` < `lo`, add 16 × (`lo` − `lo3`) to line 3, x-pipe
     line 3, z3 and z4. Set width = `W`, 0x38 = `originA`, 0x3C =
     `originB`.
  7. For j = 0 … `W` − 1 (width re-read): cells j of lines 0–3 get height
     0.0 and pressure 12.2625; x pipes j of lines 0–3 get flow 0.0,
     conductance 1.0, A = cell j − 1, B = cell j of the same line; z pipes
     j of rows 0–4 get flow 0.0; conductance 0.0 for z0 and z4, 1.0 for z1–
     z3; z0.A = none, zk.A = cell j of line k − 1 (k = 1–4); zk.B = cell j
     of line k (k = 0–3), z4.B = none.
  8. Lines 1 and 2 ends: x pipe `W` of lines 1 and 2: conductance 0.0,
     flow 0.0, A = cell `W` − 1, B = none. X pipe 0 of lines 1 and 2:
     conductance 0.0, flow 0.0, A = none.
  9. Line 3 left extension: with `d` = `lo3` − `lo`, for i = `d` … −1:
     line-3 cell i: height 0.0, pressure 12.2625; x pipe i of line 3:
     conductance 1.0, flow 0.0, A = cell i − 1, B = cell i; z3 entry i: A =
     none, B = line-3 cell i, flow 0.0, conductance 1.0; z4 entry i: A =
     line-3 cell i, B = none, flow 0.0, conductance 0.0. Then x pipe
     min(`d`, 0) of line 3: A = none, conductance 0.0.
  10. Line 3 right extension: for i = 0 … (`hi3` − `hi`) − 1, at index
      `W` + i: the same as step 9 but z3 conductance 0.0. Then at index
      `e` = `W` + max(`hi3` − `hi`, 0): x pipe `e` of line 3: conductance
      0.0, flow 0.0, A = cell `e` − 1, B = none.
  11. Line 0 extensions: steps 9–10 with `lo0`, `hi0`, line 0, x-pipe line
      0, z0 in the role of z3 (A = none, B = line-0 cell, conductance 1.0
      left / 0.0 right) and z1 in the role of z4 (A = line-0 cell, B =
      none, conductance 0.0).
  12. Return the slot.

### WaterGrid_AppendRow (grid, owner, originA, originB, lo, hi, prevLo, unused, lo3, hi3) -> slot

Original: func_08978CB0

- **Description:** builds a row after the last row; its line 0 is the
  last row's line 3.
- **Inputs:** `prevLo`, the `lo` the last row was built with; the eighth
  argument is not used; others as in `WaterGrid_AddLoneRow`.
- **Output:** the new `lastRow`.
- **Behaviour:** **[exact]**
  1. `prev` = row `lastRow`. Add 1 to `lastRow` (0 at `rowCount`); the new
     row is slot `lastRow`. Set its owner.
  2. `W` and `W3` as before. Cells = `WaterGrid_AllocCellsBack(grid, 2W +
     W3)`: line 1 at the start, line 2 at + 16·`W`, line 3 at line 2 +
     16·`W`.
  3. X pipes = `WaterGrid_AllocPipesBack(grid, 2W + W3 + 3)`: line 1 at the
     start, line 2 at + 16·`W` + 16, line 3 at line 2 + 16·`W` + 16.
  4. Z pipes = `WaterGrid_AllocPipesBack(grid, W + 2W3)`: z2 at the start,
     z3 at + 16·`W`, z4 at z3 + 16·`W3`.
  5. With `o` = 16 × (`lo` − `prevLo`) (signed): line 0 = prev line 3 + `o`;
     x-pipe line 0 = prev x-pipe line 3 + `o`; z0 = prev z3 + `o`; z1 =
     prev z4 + `o`.
  6. If `lo3` < `lo`: add 16 × (`lo` − `lo3`) to line 3, x-pipe line 3, z3,
     z4. Set width, 0x38, 0x3C.
  7. For j below `W`: lines 1–3 cells: height 0.0, pressure 12.2625; x
     pipes of lines 1–3: flow 0.0, conductance 1.0, A = cell j − 1, B =
     cell j; z2, z3, z4 flow 0.0 (z1's flow is kept); conductance 1.0 for
     z1, z2, z3 and 0.0 for z4; z2.A, z3.A, z4.A = cell j of lines 1, 2, 3;
     z1.B, z2.B, z3.B = cell j of lines 1, 2, 3; z4.B = none.
  8. Ends of lines 1 and 2 as in `WaterGrid_AddLoneRow` step 8.
  9. Line 3 extensions as in `WaterGrid_AddLoneRow` steps 9–10.
  10. Return `lastRow`.

### WaterGrid_PrependRow (grid, owner, originA, originB, lo, hi, lo0, hi0, nextLo) -> slot

Original: func_089793EC

- **Description:** builds a row before the first row; its line 3 is the
  first row's line 0.
- **Inputs:** `nextLo`, the `lo` the first row was built with (ninth
  argument); others as before.
- **Output:** the new `firstRow`.
- **Behaviour:** **[exact]**
  1. `next` = row `firstRow`. Subtract 1 from `firstRow` (`rowCount` − 1
     below 0); the new row is slot `firstRow`. Set its owner.
  2. `W`, `W0` as before. Cells = `WaterGrid_AllocCellsFront(grid, W0 +
     2W)`: line 0 at the start, line 1 at + 16·`W0`, line 2 at line 1 +
     16·`W`.
  3. X pipes = `WaterGrid_AllocPipesFront(grid, W0 + 2W + 3)`: line 0 at
     the start, line 1 at + 16·`W0` + 16, line 2 at line 1 + 16·`W` + 16.
  4. Z pipes = `WaterGrid_AllocPipesFront(grid, 2W0 + W)`: z0, z1 at +
     16·`W0`, z2 at z1 + 16·`W0`.
  5. With `o` = 16 × (`lo` − `nextLo`): line 3 = next line 0 + `o`; x-pipe
     line 3 = next x-pipe line 0 + `o`; z3 = next z0 + `o`; z4 = next z1 +
     `o`.
  6. If `lo0` < `lo`: add 16 × (`lo` − `lo0`) to line 0, x-pipe line 0, z0,
     z1. Set width, 0x38, 0x3C.
  7. For j below `W`: lines 0–2 cells reset; x pipes of lines 0–2 as in
     the other builders; z0, z1, z2 flow 0.0 (z3's flow is kept);
     conductance 0.0 for z0, 1.0 for z1, z2, z3; z0.A = none, z1.A, z2.A,
     z3.A = cell j of lines 0, 1, 2; z0.B, z1.B, z2.B = cell j of lines 0,
     1, 2.
  8. Ends of lines 1 and 2 as before.
  9. Line 0 left extension (i = `lo0` − `lo` … −1): line-0 cell reset;
     x pipe i of line 0: conductance 1.0, flow 0.0, A = cell i − 1, B =
     cell i; z1 entry i: A = line-0 cell i, B = none, flow 0.0,
     conductance 1.0; z0 entry i: A = none, B = line-0 cell i, flow 0.0,
     conductance 0.0. Then x pipe min(`lo0` − `lo`, 0) of line 0: A = none,
     conductance 0.0.
  10. Right extension (`hi0` − `hi` cells at index `W` + i): as step 9 but
      z1 conductance 0.0. Closing x pipe at `W` + max(`hi0` − `hi`, 0):
      conductance 0.0, flow 0.0, A = previous cell, B = none.
  11. Return `firstRow`.

### Water_BuildFirstSection (water, i, n, section, grid, extra)

Original: func_08979B34

- **Description:** builds the first row of an empty grid.
- **Inputs:** `i`, the index along the grid (main: the section index;
  branch: index within the branch); `n`, the grid's section count;
  `section`, the section index; `grid`; `extra`, s32 (branch: 3 × (`i` +
  `branchOrigin`)).
- **Behaviour:**
  1. `s` = section record, (`lo`, `hi`) its range; `prev`, `next` the
     records just before and after it.
  2. Main grid (`grid` is `mainGrid`): line-0 range = `s`'s range if `i` is
     0, else `prev`'s; line-3 range = `s`'s if `i` = `n` − 1 and `i` ≠ 0,
     else `next`'s. (When `i` is 0 line 3 is always `next`'s.) `originA` =
     `lo`, `originB` = 3 × `i`.
  3. Branch grid: line-0 range = `s`'s if `i` is 0, else `next`'s;
     line-3 range = `prev`'s if `i` is 0; otherwise `s`'s if `i` = `n` − 1,
     else `prev`'s. `originA` = `extra` + 3, `originB` = `lo`.
  4. If `terrainOptionC` is non-zero: `slot` =
     `WaterGrid_AddLoneRow(grid, section, originA, originB, lo, hi,
     line-0 range, line-3 range, high 0, reset 1)`; set `s.row` to `slot`;
     `WaterGrid_RandomizeRow(grid, slot, s, 0, 2, terrainTolerance)`.
  5. Set `s.built` to 1 (also when the option is off).

### Water_BuildSectionAppend (water, i, n, section, grid, extra)

Original: func_08979CD0

- **Description:** builds a section's row against the grid's last row.
- **Behaviour:**
  1. Choose ranges as in `Water_BuildFirstSection` steps 1–3, except
     that on the branch grid the tests are swapped: line-0 range = `s`'s if
     `i` = `n` − 1, else `next`'s; line-3 range = `prev`'s if `i` = `n` −
     1; otherwise `s`'s if `i` is 0, else `prev`'s.
  2. If `terrainOptionC`: `slot` = `WaterGrid_AppendRow(grid, section,
     originA, originB, lo, hi, line-0 lo, line-0 hi, line-3 lo, line-3
     hi)`; `s.row` = `slot`; `WaterGrid_RandomizeRow(grid, slot, s, 0, 2,
     terrainTolerance)`.
  3. Set `s.built` to 1.

### Water_BuildSectionPrepend (water, i, n, section, grid, extra)

Original: func_08979E5C

- **Behaviour:** as `Water_BuildSectionAppend` (same range choice), but
  the row is made with `WaterGrid_PrependRow(grid, section, originA,
  originB, lo, hi, line-0 lo, line-0 hi, line-3 lo)` and randomized for
  lines 1 to 2 only.

### Water_BuildJunctionAppend (water, section)

Original: func_08979FE8

- **Description:** builds a junction section (flag 0x4) of the main grid
  at the high end.
- **Behaviour:**
  1. If `terrainOptionC` is non-zero, with `s`, `prev`, `next` as before
     and `k` = 3 × `section`:
     - If `s.flags` has 0x8: `slot` = `WaterGrid_AddLoneRow(mainGrid,
       section, lo, k, lo, hi, line 0 (`lo`, `hi`), line 3 = `next`'s,
       high 1, reset 0)`.
     - Otherwise `slot` = `WaterGrid_AppendRow(mainGrid, section, lo, k,
       lo, hi, prevLo = prev.lo, prev.hi, line 3 (`lo`, `hi`))`.
     - `WaterGrid_RandomizeRow(mainGrid, slot, s, 0, 2,
       terrainTolerance)`; `s.row` = `slot`.
  2. Set `s.built` to 1.

### Water_BuildJunctionPrepend (water, section)

Original: func_0897A148

- **Behaviour:**
  1. If `terrainOptionC`:
     - flag 0x8 set: `slot` = `WaterGrid_PrependRow(mainGrid, section, lo,
       3 × section, lo, hi, line 0 (`lo`, `hi`), nextLo = next.lo)`;
       randomize lines 0–2.
     - otherwise: `slot` = `WaterGrid_AddLoneRow(mainGrid, section, lo, 3 ×
       section, lo, hi, line 0 = `prev`'s, line 3 (`lo`, `hi`), high 1,
       reset 0)`; randomize lines 1–2.
     - `s.row` = `slot`.
  2. Set `s.built` to 1.

### Water_DropSectionLast (water, i, n, section, grid)

Original: func_0897A2A4

- **Behaviour:**
  1. Line-3 range: main grid: `s`'s if `i` = `n` − 1, else `next`'s; branch
     grid: `s`'s if `i` is 0, else `prev`'s.
  2. If `terrainOptionC`: `WaterGrid_RemoveLastRow(grid, section, lo, hi,
     line-3 lo, line-3 hi)`.
  3. Set `s.row` to −1 and `s.built` to 0.

### Water_DropSectionFirst (water, i, n, section, grid)

Original: func_0897A380

- **Behaviour:**
  1. Line-0 range: main grid: `s`'s if `i` is 0, else `prev`'s; branch
     grid: `s`'s if `i` = `n` − 1, else `next`'s.
  2. If `terrainOptionC`: `WaterGrid_RemoveFirstRow(grid, section, lo, hi,
     line-0 lo, line-0 hi)`.
  3. Set `s.row` to −1 and `s.built` to 0.

### Water_DropAllSections (water, section, grid)

Original: func_0897A46C

- **Behaviour:**
  1. If `terrainOptionC`: `WaterGrid_Empty(grid, section)`.
  2. Set the section's `row` to −1 and `built` to 0.

### Water_DropJunctionLast (water, section)

Original: func_0897A4D0

- **Behaviour:**
  1. If `terrainOptionC`: if the flags have 0x8:
     `WaterGrid_RemoveLoneRow(mainGrid, section, lo, hi, (lo, hi), next's
     range, fromFirst 1)`; otherwise `WaterGrid_RemoveLastRow(mainGrid,
     section, lo, hi, lo, hi)`.
  2. Set `row` to −1 and `built` to 0.

### Water_DropJunctionFirst (water, section)

Original: func_0897A574

- **Behaviour:**
  1. If `terrainOptionC`: flag 0x8: `WaterGrid_RemoveFirstRow(mainGrid,
     section, lo, hi, lo, hi)`; otherwise `WaterGrid_RemoveLoneRow(mainGrid,
     section, lo, hi, prev's range, (lo, hi), fromFirst 1)`.
  2. Set `row` to −1 and `built` to 0.

### Water_Reset (water)

Original: func_0897A618

- **Description:** forgets all simulation state (called when the body is
  added to the world, and by `Water_Update` on a jump).
- **Behaviour:**
  1. For each section below `sectionCount` (re-read): set `built` to 0;
     unless its flags have 0x2, set `row` to −1.
  2. `WaterGrid_Reset(mainGrid)`, `WaterGrid_Reset(branchGrid)`.
  3. Set `lastZ`, `lastX`, `mainLo`, `mainHi`, `mainActive`,
     `branchActive`, `stripCount` to 0, `meanLevel` to 0.0,
     `branchSection` to −1, `lastQueryLine` and `lastQueryColumn` to −1,
     and `lastOptionC` to `terrainOptionC`.

### Water_Destroy (water, flags)

Original: func_0897A6EC

- **Behaviour:**
  1. If `water` is none, return.
  2. Set the class table to `waterClass`. `WaterGrid_FreeBuffers(mainGrid)`,
     `Heap_Free(&mainGrid)`, `WaterGrid_FreeBuffers(branchGrid)`,
     `Heap_Free(&branchGrid)`, `Heap_Free(&sections)`, `Heap_Free(&strips)`.
  3. Set the class table to the shape base class table, clear the u16 at
     0x06, set the class table to the root class table.
  4. If `flags` bit 0 is set, free the object itself (`Heap_Free` on a
     local copy of its address).

A water shape loaded from a file lives inside the file's block, so these
frees find no heap block and do nothing (as physics.md Q-1107).

### Water_Relocate (water, base)

Original: func_0897A79C

- **Behaviour:**
  1. Add `base` to `sections` and to `mainGrid`; `WaterGrid_Relocate(
     mainGrid, base)`. Add `base` to `branchGrid`;
     `WaterGrid_Relocate(branchGrid, base)`. Add `base` to `strips`.
  2. Set `terrainHitFlag` to 1.

### Water_HeightAt (water, point, unused, unused, result) -> height

Original: func_0897A814

- **Description:** the water surface height under a point (bilinear
  between four cells).
- **Inputs:** `point`, vec4 in the shape's space; `result`, address of an
  s32 (fifth argument).
- **Output:** f32 height, or −10000.0 with `*result` = −1 when there is no
  simulated water there; `*result` = 1 on success.
- **Reads / changes:** `lastQueryLine`, `lastQueryColumn`, `lastQueryRow`.
- **Behaviour:** **[exact]** (truncation toward zero for every float to
  integer conversion)
  1. Set `lastQueryLine` and `lastQueryColumn` to −1 and `lastQueryRow` to
     none. If `terrainOptionB` is 0 or `point.z` < 0.0: fail.
  2. `fz` = `point.z` × (1/12) (the single-precision constant 0x3DAAAAAB);
     `iz` = trunc(`fz`). If `iz` < 0 or `iz` ≥ `mainCount`: fail. `s` =
     section `iz`.
  3. Main grid: if `s.flags` has 0x1 and `s.row` ≠ −1: `fx` = `point.x` ×
     0.25, `ix` = trunc(`fx`), `row` = main row `s.row`, `col` = `ix` −
     `row.originA`, `tx` = `fx` − float(`ix`). If 0 ≤ `col` < width:
     1. `fl` = (`fz` − float(`iz`)) × 3.0; `line` = trunc(`fl`).
     2. `a` = h(`line`, `col`); `b` = h(`line`, `col` + 1); `c` =
        h(`line` + 1, `col`); `d` = h(`line` + 1, `col` + 1) (cell heights).
     3. `u` = `a` + (`b` − `a`) × `tx`; `v` = `c` + (`d` − `c`) × `tx`.
     4. Set `lastQueryLine` to `col`, `lastQueryColumn` to `line`,
        `lastQueryRow` to `row`; `*result` = 1; return `u` + (`v` − `u`) ×
        (`fl` − float(`line`)).
  4. Otherwise, if `s.flags` has 0x1: fail. Else (branch): `fx` =
     `point.x` × (1/12), `ix` = trunc(`fx`), `bi` = `ix` − `branchOrigin`.
     If `bi` < 0 or `bi` ≥ `branchCount`: fail. `t` = section `bi` +
     `branchBase`. If `branchActive` is 0 or `t.row` = −1: fail. `fz2` =
     `point.z` × 0.25, `iz2` = trunc(`fz2`), `row` = branch row `t.row`,
     `col` = `iz2` − `row.originB`, `tz` = `fz2` − float(`iz2`). If `col` <
     0 or ≥ width: fail.
     1. `fl` = (`fx` − float(`ix`)) × 3.0; `li` = trunc(`fl`); `line` = 2 −
        `li`.
     2. `u` = h(`line`, `col`) + (h(`line`, `col` + 1) − h(`line`, `col`)) ×
        `tz`; `v` likewise on line `line` + 1.
     3. `*result` = 1; `lastQueryLine` = `line`, `lastQueryColumn` =
        `col`, `lastQueryRow` = `row` **[quirk Q-1403]**; return `v` + (`u`
        − `v`) × (`fl` − float(`li`)).
  5. Fail: `*result` = −1, return −10000.0.

### Water_GetBounds (water, transform, minOut, maxOut)

Original: func_0897AB90

- **Description:** the box around the simulated area (shape slot 0x38).
- **Behaviour:** **[exact]**
  1. `minOut` = (`currentOffset.x` − 36, `transform`[0x34] − 5,
     `currentOffset.z` − 36); `maxOut` = (`currentOffset.x` + 36,
     `transform`[0x34] + 1, `currentOffset.z` + 36). The w components are
     not written.

### Water_Draw (water, transform)

Original: func_0897ABFC

- **Behaviour:**
  1. If `terrainOptionB` is 0, return.
  2. `Surface_BeginDraw()`.
  3. Copy `transform` (16 floats) and add `worldOrigin` x, y, z to its
     translation (`m`[12] + x and so on).
  4. If `mainActive`: `Surface_DrawAll(copy, mainGrid, sections, strips,
     stripCount, terrainOptionA)`.
  5. If `branchActive`: `Surface_DrawAll(copy, branchGrid, sections, none,
     0, terrainOptionA)`.
  6. `Surface_EndDraw()`.

### Water_DrawProjected (water, context, p, q, unused, position, direction, extra)

Original: func_0897AD90

- **Description:** draws the water again with a texture projected from
  above (shape slot 0x40), limited to a box around `position`.
- **Inputs:** `p`, `q`, f32 (the first two float arguments);
  `position`, `direction`, vec4 addresses; `context` and `extra` passed
  through.
- **Behaviour:** **[exact]**
  1. If `terrainOptionB` is 0, return.
  2. With `dx`, `dy` = `direction.x`, `direction.y`; `rx` = `position.x` −
     `projCentre.x`, `rz` = `position.z` − `projCentre.z` (`projCentre`, a
     global vector set outside this page): build the matrix `m`: `m`[0] =
     `p`·`dx`, `m`[1] = `q`·`dy`, `m`[8] = `p`·`dy`, `m`[9] = −(`q`·`dx`),
     `m`[12] = (0.5 − (`p`·`dx`)·`rx`) − (`p`·`dy`)·`rz`, `m`[13] = (0.5 −
     (−(`q`·`dx`))·`rz`) − `rx`·(`q`·`dy`), `m`[14] = `m`[15] = 1.0, all
     others 0.0.
  3. `ex` = |(1/`p`)·`dx`| + |(1/`q`)·`dy`|; `ez` = |(1/`p`)·`dy`| +
     |(1/`q`)·`dx`|. Box min = (`position.x` − `ex`, `position.z` − `ez`),
     max = (`position.x` + `ex`, `position.z` + `ez`).
  4. `Gfx_SetTextureMatrix(m)`; `Render_SetDepthWrite(0)`.
  5. If `mainActive`: `Surface_DrawInRect(context, mainGrid,
     sections, strips, stripCount, min, max, extra)`. If `branchActive`:
     the same with `branchGrid`, none, 0.
  6. `Render_SetDepthWrite(1)`; append the word 0x17000000 (lighting off)
     at `Gu_ListPosition(none)` and `Gu_SetListPosition` after it.

### Water_SavedSize (water) -> bytes

Original: func_0897AF78

- **Output:** (0x60 + 32 × `sectionCount`) + `WaterGrid_SavedSize(mainGrid)`
  + `WaterGrid_SavedSize(branchGrid)` + 16 × `stripCapacity`, rounded up
  to a multiple of 16.

### Water_Save (water, dest, base) -> end

Original: func_0897AFE8

- **Behaviour:**
  1. Copy the 0x60-byte object to `dest`. Set dest's `sections` to (`dest`
     + 0x60) − `base` and copy 32 × `sectionCount` bytes there.
  2. Set dest's `mainGrid` to the next position − `base`;
     `WaterGrid_Save(mainGrid, there, base)` returns `e1`. Set dest's
     `branchGrid` to `e1` − `base`; `WaterGrid_Save(branchGrid, e1, base)`
     returns `e2`.
  3. Set dest's `strips` to `e2` − `base` but copy nothing there **[quirk
     Q-1404]**. Return `e2` + 16 × `stripCapacity` rounded up to 16.

### Coll_SetOffset (v)

Original: func_0897B0C0

- **Behaviour:**
  1. Copy `currentOffset` (4 floats) to `previousOffset`.
  2. `currentOffset` = `Vec_Sub(v, worldOrigin)` (w: as `Vec_Sub`).

### Water_Update (water, transform, dt)

Original: func_0897B124

- **Description:** once per frame (called through the water body's step):
  builds and drops sections around the viewer, records flat strips, runs
  the simulation and joins the branch to the main strip.
- **Inputs:** `transform`, the water body's matrix (x at 0x30, z at 0x38);
  `dt`, f32.
- **Reads / changes:** the whole water object, both grids, the section
  records, `waterDamping`, `lastOptionC`.
- **Behaviour:**
  1. If `terrainOptionB` is 0, return. Call `Surface_NextFrame()`.
  2. Viewer cell: `dz` = `currentOffset.z` − `transform.z`; `cz` =
     trunc(`dz` / 12.0) if `dz` ≥ 0.0, else trunc(`dz` / 12.0 + (−1.0)).
     `zLo` = `cz` − 3, `zHi` = `cz` + 3. The same with x gives `cx`, `xLo`,
     `xHi`. **[exact]**
  3. If `terrainOptionC` ≠ `lastOptionC`, or `cx` < −3: `Water_Reset`.
     Then set `lastOptionC` to `terrainOptionC`.
  4. Junction scan: `oldLo` = `mainLo`, `oldHi` = `mainHi`; a list of up
     to 4 junctions (index and direction byte), `jHigh` = `jLow` = −1. For
     t from `zLo` − 15 to `zHi` + 15 inclusive, with 0 ≤ t < `mainCount`
     and flags having 0x4: append (t, 1 if flags has 0x8 else 0) to the
     list **[quirk Q-1405]**; if also `zLo` ≤ t ≤ `zHi`, set `jHigh` = t
     when flag 0x8 is set, else `jLow` = t.
  5. If both are found and `jLow` ≥ `jHigh`: `jHigh` = −1.
  6. `nearHigh` = 1 if `jHigh` ≠ −1 and 3·`xLo` < its `hi` and its `lo` <
     3·`xHi`; then `branchSection` = −1. `nearLow` likewise for `jLow`.
  7. If `branchSection` is −1: for t from `zLo` to `zHi` with 0 ≤ t <
     `mainCount` and flags having 0x2 (the last one found wins): set
     `branchSection` = t, `branchOrigin` = `lo` / 3, `branchBase` = its
     `row` field, `branchCount` = `hi` / 3 − `lo` / 3 (signed divisions,
     truncating).
  8. Wanted range `lo` = `zLo`, `hi` = `zHi`, then: if `nearHigh` and
     `nearLow`: unchanged. If only `nearHigh`: if `jLow` ≠ −1, `lo` =
     `jLow` + 1. If only `nearLow`: if `jHigh` ≠ −1, `hi` = `jHigh` − 1.
     If neither: if `branchSection` ≠ −1, `lo` = `hi` = `branchSection`.
  9. If `mainActive` is 0: the start is `lo` if 0 ≤ `lo` < `mainCount`,
     else `hi` if valid, else none. With a start `t`: `oldLo` = `oldHi` =
     `t`; if `t`'s flags have 0x1, `Water_BuildFirstSection(water, t,
     mainCount, t, mainGrid, −1)`; set `mainActive` to 1 (even without
     flag 0x1).
  10. Set `mainLo` = `lo`, `mainHi` = `hi`, `stripCount` = 0.
  11. If `mainActive` (as read before step 9's build, or set by it):
      1. For t = `oldLo` while t < `lo`: if section t is built (the flag is
         read before the range test; out-of-range t does nothing): if t =
         `mainCount` − 1: `Water_DropAllSections(water, t, mainGrid)`,
         `mainActive` = 0; else if 0 ≤ t < `mainCount` − 1:
         `Water_DropJunctionFirst(water, t)` if flag 0x4, else
         `Water_DropSectionFirst(water, t, mainCount, t, mainGrid)`.
      2. For t = `oldHi` while t > `hi` (down): if built: if t = 0:
         `Water_DropAllSections(water, 0, mainGrid)`, `mainActive` = 0;
         else if 0 < t < `mainCount`: `Water_DropJunctionLast(water, t)`
         if flag 0x4, else `Water_DropSectionLast(water, t, mainCount, t,
         mainGrid)`.
      3. For t = `oldLo` − 1 down to `lo`: if 0 ≤ t < `mainCount`, not
         built and flag 0x1: `Water_BuildJunctionPrepend(water, t)` if flag
         0x4, else `Water_BuildSectionPrepend(water, t, mainCount, t,
         mainGrid, −1)`.
      4. For t = `oldHi` + 1 up to `hi`: the same with
         `Water_BuildJunctionAppend` / `Water_BuildSectionAppend`.
  12. If `branchSection` is −1: if `branchActive`,
      `WaterGrid_ClearAll(branchGrid, sections)` and `branchActive` = 0.
      Go to step 14.
  13. Branch (indices relative to `branchOrigin`): `bLo` = `xLo` −
      `branchOrigin`, `bHi` = `xHi` − `branchOrigin`, `bOldLo` = (`lastX` −
      3) − `branchOrigin`, `bOldHi` = (`lastX` + 3) − `branchOrigin`. If
      `terrainOptionC` is 0, go to step 14.
      1. If `branchActive` is 0: start at `bLo` if 0 ≤ `bLo` <
         `branchCount`, else `bHi` if valid. With a start `b`: `bOldLo` =
         `bOldHi` = `b`; `Water_BuildFirstSection(water, b, branchCount, b
         + branchBase, branchGrid, 3 × (b + branchOrigin))`; mark that
         section built; `branchActive` = 1.
      2. If `branchActive`: for b = `bOldLo` while b < `bLo`: section `b` +
         `branchBase` built: if b = `branchCount` − 1:
         `Water_DropAllSections`, `branchActive` = 0; else if 0 ≤ b <
         `branchCount` − 1: `Water_DropSectionLast(water, b, branchCount, b
         + branchBase, branchGrid)`.
      3. For b = `bOldHi` while b > `bHi` (down): built: b = 0 → drop all,
         `branchActive` = 0; 0 < b < `branchCount` →
         `Water_DropSectionFirst(water, b, branchCount, b + branchBase,
         branchGrid)`.
      4. For b = `bOldLo` − 1 down to `bLo`: valid and not built →
         `Water_BuildSectionAppend(water, b, branchCount, b + branchBase,
         branchGrid, 3 × (b + branchOrigin))`.
      5. For b = `bOldHi` + 1 up to `bHi`: → `Water_BuildSectionPrepend`
         with the same arguments.
  14. Flat strips, main strip: for t from `zLo` − 15 while t < `zHi` + 15
      (exclusive): if 0 ≤ t < `mainCount`, flag 0x1 and `row` = −1, and
      `stripCount` < `stripCapacity`: write a kind-2 record (x =
      float(`lo`) × 4.0, z = float(t) × 12.0, length = float(`hi`) × 4.0 −
      float(`lo`) × 4.0) and add 1 to `stripCount`.
  15. Flat strips, branch: for each list entry in order (stop at the first
      −1): the neighbour section is entry − 1 if its direction byte is 1,
      else entry + 1; its `row` field is a branch base `B`. Skip it if `B`
      equals the base handled by the previous entry. Else with `o` =
      neighbour `lo` / 3 and `cnt` = `hi` / 3 − `o`: for b from `xLo` − `o`
      − 15 while b < `xHi` − `o` + 15: if 0 ≤ b < `cnt` and section `b` +
      `B` has `row` = −1 and there is room: write a kind-1 record (x =
      float(b + `o`) × 12.0, z = float(`lo`) × 4.0, length = float(`hi`) ×
      4.0 − float(`lo`) × 4.0).
  16. Set `lastZ` = `cz`, `lastX` = `cx`. If neither grid is active,
      return. If `terrainOptionC` is 0, return.
  17. `waterDamping` = 0.95 if `Vec_LengthSq(previousOffset −
      currentOffset)` < 0.04, else 1.0.
  18. `WaterGrid_UpdatePipes(mainGrid, dt)`, `WaterGrid_UpdatePipes(
      branchGrid, dt)`. `sum` = 0.0; `n1` = `WaterGrid_UpdateCells(mainGrid,
      sections, &sum, dt, meanLevel)`; `n2` = the same for `branchGrid`.
      `meanLevel` = `sum` / float(`n1` + `n2`, as unsigned) **[quirk
      Q-1406]**.
  19. If `branchSection` is −1, return. Otherwise join the grids: for b
      from `bLo` to `bHi`, with `x3` = 3 × (b + `branchOrigin`), if 0 ≤ b
      < `branchCount` and section b + `branchBase` is built: if `nearLow`
      and section `jLow` is built and `jLow.lo` ≤ `x3` < `jLow.hi`:
      `WaterGrid_ZeroJunctionHigh(mainGrid, jLow.row, branchGrid, that
      section's row, x3 − jLow.lo)`; then if `nearHigh` and `jHigh` is
      built and `jHigh.lo` ≤ `x3` < `jHigh.hi`:
      `WaterGrid_ZeroJunctionLow(mainGrid, jHigh.row, branchGrid, row, x3 −
      jHigh.lo)`.

### World_StepBodies (world, dt)

Original: func_0897C1B8

- **Behaviour:**
  1. Walk the dynamic bodies: set the cursor to `firstDynamic`; for i
     below `dynamicCount` (re-read, unsigned): body = cursor; call slot
     0x28 (body, `dt`, gravity); call slot 0x30 (body); cursor = next.
  2. Then the same over the water bodies (`firstWater`, `waterCount`).

### World_TestPairs (world)

Original: func_0897C2F4

- **Behaviour:**
  1. `Empty_124(broad phase)`. For i from 0 while i <
     `Sap_PairCount(broad phase)` (asked again each pass): `a` =
     `Sap_GetPair(…, i)`'s word 0x04; `b` = a second `Sap_GetPair(…, i)`'s
     word 0x08; `Coll_TestPair(a, b)`.

### World_ProcessContacts (world)

Original: func_0897C378

- **Behaviour:**
  1. For i below the contact count (re-read): `Contact_Process?(contacts +
     32 × i)`.

### World_Construct (world, a, b, contactCapacity, poolSize) -> world

Original: func_0897C3DC

- **Behaviour:**
  1. `List_Init?(world)`; gravity field = 0.0; `Sap_Init(broad phase, a,
     b)`.
  2. Contact count 0, capacity `contactCapacity`, contacts =
     `Heap_Alloc(16, 32 × contactCapacity)`.
  3. `ContactPool_Init(world + 0x16C, poolSize)`.
  4. Set 0x164, 0x168, 0x148 … 0x160 to 0 and `waterLevel` to 0.0. Return
     `world`.

### World_Destroy (world, flags)

Original: func_0897C4A0

- **Behaviour:**
  1. If `world` is none, return. `Sap_Free(broad phase)`;
     `Heap_Free(&contacts)`; `ContactPool_Free(world + 0x16C)`;
     `List_Destroy?(world, 2)`.
  2. If `flags` bit 0: free `world` itself.

### World_Step (world, dt)

Original: func_0897C50C

- **Behaviour:**
  1. `ContactPool_Clear(world + 0x16C)`; `World_StepBodies(world, dt)`;
     `World_TestPairs(world)`; `World_ProcessContacts(world)`.

### World_RemoveBody (world, body)

Original: func_0897C55C

- **Behaviour:**
  1. If `body.world` is none, return.
  2. Shape type 14: `terrainCount` − 1. Shape type 15: `terrainCount` − 1,
     `waterCount` − 1; if `firstWater` is the body, it becomes none when
     `waterCount` is now 0, else the body's next.
  3. No shape or another type: if `kind` ≠ 2: `dynamicCount` − 1; if
     `firstDynamic` is the body it becomes the body's next (no zero test).
     Kind 2: `staticCount` − 1; `firstStatic` as for water.
  4. `Sap_Remove(broad phase, body)`; `List_Remove?(world, body)`; set
     `body.world` to none.

### World_Clear (world)

Original: func_0897C694

- **Behaviour:**
  1. `n` = the list's body count, read once. Repeat `n` times: cursor =
     first; `World_RemoveBody(world, cursor)`.
  2. `Empty_124(broad phase)`; contact count = 0; `ContactPool_Clear(world
     + 0x16C)`.

### World_AddBody (world, body)

Original: func_0897C718

- **Description:** adds a body, keeping the list grouped: terrain first,
  then water, statics and dynamics.
- **Behaviour:**
  1. If `body.world` is set, return.
  2. Shape type 14: `List_PushFront?`; `terrainCount` + 1.
  3. Shape type 15: if `firstWater` exists, insert after it (cursor =
     `firstWater`, `List_InsertAfter?`). Else if `firstDynamic` exists,
     insert before it (`List_InsertBefore?`) and set `firstWater` to the
     body; else `List_PushBack?` and set `firstWater`. Then
     `Water_Reset(shape)`; call the body's slot 0x68 (get transform) and
     set `waterLevel` to the matrix's y translation (0x34); `terrainCount`
     + 1, `waterCount` + 1.
  4. Otherwise kind 2: insert after `firstStatic` if it exists; else
     before `firstDynamic` and set `firstStatic`; else push back and set
     `firstStatic`; `staticCount` + 1.
  5. Otherwise: if `firstDynamic` is none, set it to the body;
     `List_PushBack?`; `dynamicCount` + 1.
  6. Set `body.world` to `world`; `Sap_Add(broad phase, body)`.

### World_UpdateBodies (world)

Original: func_0897C918

- **Behaviour:** for each water body (from `firstWater`, `waterCount`
  re-read): call slot 0x50 (body).

### World_BroadcastBodies (world, a, b, c, d, f1, f2)

Original: func_0897C99C

- **Behaviour:** for each water body: call slot 0x60 (body, a, b, c, d,
  f1, f2) — four word arguments and two floats passed through.

### World_ProbeGround (world, point, record, mask) -> found

Original: func_0897CA80

- **Description:** ground under a point: the hinted body first, else the
  closest of the terrain bodies.
- **Output:** u8 1 when something was found.
- **Behaviour:**
  1. Copy `point`. A work record's hint (0x4C) = `record.hint`.
  2. `h` = `record.body`. If set, its group passes `Mask_Test?(group
     table, h.group, mask)`, `Body_BoundsContainXZ(h, point)` and slot
     0xA0 (h, point, work) returns non-zero: copy the work record (0x50
     bytes) to `record`; return 1.
  3. `best` = 100000.0, best height −100000.0, `found` = 0. Cursor =
     first; for i below `terrainCount` (re-read): if the body passes the
     mask and `Body_BoundsContainXZ`: work hint = −1; if slot 0xA0 returns
     non-zero: `found` = 1; `d` = |`point.y` − work height|; if `d` <
     `best`: `best` = `d`, keep a copy of the work record. Next.
  4. Write the kept record to `record`, height from the best height (−
     100000.0 if none) **[quirk Q-1407]**. Return `found`.

### World_ProbeGroundAlt (world, point, record, mask, mode) -> found

Original: func_0897CDD8

- **Behaviour:** as step 3–4 of `World_ProbeGround` (no hint), but the
  choice depends on `mode`: 0: smallest |`point.y` − height| (strict <);
  1: highest height (replace when height > best height, which starts at
  −100000.0); otherwise: lowest height (replace when height < a value
  starting at 100000.0). Same **[quirk Q-1407]**.

### World_CastClosest (world, a, b, c, d) -> result

Original: func_0897D1C8

- **Behaviour:**
  1. `hitFound` = 0; `closestHit` distance (0x40) = 100000.0
     (physics.md globals).
  2. Return `Sap_RayCast(broad phase, a, b, c, d, world)`.

### World_SegmentTestBody (world, body, a, b, hit) -> result

Original: func_0897D208

- **Behaviour:**
  1. If slot 0xA8 (body, a, b) returns 0, return 0.
  2. With a shape: if `Body_SegmentTest(body, a, b, hit)` is 0, return 0;
     else return hook 0x164(`hit`) if set, else 1.
  3. Without a shape: if `kind` is 3: `hit`[0x48] = `body.id`; return
     hook 0x168(`hit`, a, b) if set, else 1. Otherwise return 0.

## Quirks

- **Q-1400, pool overflow stops the game.** If a row needs more cells or
  pipes than the pool holds, the allocator prints `WATER (cells) - FATAL,
  %d` / `WATER (pipes) - FATAL, %d` with the used count and then loops
  for ever (the game freezes). The engine prints the same and stops.
- **Q-1401, lone rows are freed from the front.** `WaterGrid_RemoveLoneRow`
  gives its cells and pipes back with the front-freeing functions even
  when the row is the last row. The pools' bookkeeping then no longer
  matches where rows really are; the engine does the same.
- **Q-1402, lone rows overwrite a slot.** `WaterGrid_AddLoneRow` uses slot
  `lastRow` (or `firstRow`) as it stands and only then moves the index,
  while the other builders move first. Except right after a reset, the
  new row takes the slot of the current last (or first) row, whose owner
  is replaced. Reproduce as specified.
- **Q-1403, last query cell order differs.** On the main grid
  `lastQueryLine` receives the column and `lastQueryColumn` the line; on
  the branch it is the other way round. Readers (outside this page) get
  these values as stored.
- **Q-1404, saved strips are not copied.** `Water_Save` reserves room for
  the flat-strip records and points to it, but leaves the bytes as they
  were in the destination.
- **Q-1405, junction list overflow.** The list has room for 4 entries. A
  fifth junction section within 15 sections of the viewer would write past
  it (over the direction bytes and the work vector in the original). The
  shipped levels are expected to have fewer; the engine stops collecting
  at 4 and reports it (to verify on the data).
- **Q-1406, mean level of nothing.** If both cell updates return 0 cells
  while a grid is active, `meanLevel` becomes 0/0 (NaN) and every cell
  height becomes NaN at the next update. The engine does the same.
- **Q-1407, probe records from nowhere.** When no body is hit, the ground
  probes still write the whole 0x50-byte record from their best copy,
  which was never set except its height (−100000.0); the original writes
  leftover stack and register contents. Callers only use the height and
  the return value; the engine leaves the record's other fields unchanged.

## Open questions

- Outside this page (provisional names): `Rand_TableFloat?` (returns the
  next float from a 256-entry table and advances its state word),
  `Surface_NextFrame`, `Surface_BeginDraw`, `Surface_EndDraw`,
  `Surface_DrawAll`, `Surface_DrawInRect`, `Shape_ZeroTwoOutputs?`,
  `Contact_Process?`, `Mask_Test?` (bit `mask` − 1 of the group table word
  for `group`), the world list helpers `List_Init?`, `List_Destroy?`,
  `List_PushFront?`, `List_PushBack?`, `List_InsertAfter?`,
  `List_InsertBefore?`, `List_Remove?`, and the cursor helpers used by the
  walks above (current, first, next, set).
- `List_InsertBefore?` does not update the list's first body. If the first
  dynamic body is also the first body in the list when the first water or
  static body is added, the new body may be unreachable from the head.
  To check against that helper's page.
- `World_ProbeGround` checks only the first `terrainCount` bodies of the
  list; that holds only if every water body precedes the statics. If a
  level adds a static body before its first water body, water bodies may
  be missed.
- Saved grids keep the absolute addresses inside row records and pipes;
  only the top pointers are relocated. Presumably water is saved empty
  (every row free); to confirm with a level file.
- The exact meaning of the range choice in `Water_Update` step 8 (only
  `nearHigh` moves `lo` past `jLow`) is as read; whether it is intended
  is unknown.
- What `transform` is when the water body calls `Water_Update` (the body's
  matrix is assumed) and who calls `World_BroadcastBodies`.

## Verify on the running game

- Boat levels: the wave pattern appears around the boat and follows it;
  water far away is drawn flat (flat strips).
- Standing still damps waves (`waterDamping` 0.95).
- Whether any level reaches the FATAL messages (Q-1400) or has more than 4
  junctions (Q-1405).

## Derived from

The functions named on each entry; the water class table; the initial
values of the globals in the executable's data (1.0, 1.5, option bytes 0,
1, 1, 1); the strings `WATER (cells) - FATAL, %d` and `WATER (pipes) -
FATAL, %d`; the callers on collision.md and physics.md (shape type 15,
world fields).
