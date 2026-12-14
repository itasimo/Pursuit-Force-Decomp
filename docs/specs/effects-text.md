# Landscape streaming, lists, particle effects, text drawing, timing, glows

A stretch of the original that holds several small subsystems next to each
other:

- **Landscape streaming** (`WorldStream_…`, `Section_Setup`; the rest of
  the streamer is on [contacts.md](contacts.md)): the level's landscape is cut
  into rectangular sections that are read from disc into one of two
  buffers as the player moves (the record `landscapeStream` of
  [states.md](states.md)).
- **Intrusive lists** (`List_…`, `ListNode_…`): the doubly linked list used
  by the physics world ([water.md](water.md), `World_AddBody` and friends).
- **Particle effects** (`Effect_…`, `Emitter_…`): an effect instance
  attached to a matrix drives one particle emitter per node of an effect
  definition, switching on and off on a timer.
- **Text drawing** (`Font_…`): measuring, wrapping and drawing strings with
  a bitmap font ([../formats/fonts.md](../formats/fonts.md); faces are on
  [ini-glow-font.md](ini-glow-font.md)), drawing numbers and race times.
- **Frame timing** (`Time_…`) setters, and the time splitter.
- **Geometry tests**: segment against box, ray against plane and triangle,
  2D segment crossing.
- **Glow rendering** (`Glow_Render`, `Glows_…`): the per-frame list of
  glow billboards ([ini-glow-font.md](ini-glow-font.md) builds them).
- `IniPair_Init` (config pairs, [ini-glow-font.md](ini-glow-font.md)).

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

All integers are little-endian; "none" is the pointer value 0. Vectors
are 4 floats (x, y, z, w) unless said otherwise. `frameTime` and
`frameRate` are the timing globals of [startup.md](startup.md).
`Rng_PoolFloat?(state)` (outside this page) returns the next f32 of a
256-entry table of random numbers in [0, 1) and advances the u32 `state`
(the index wraps to 0..255); every draw on this page uses one shared
state word, `particleRng`.

### Landscape streamer (`landscapeStream`)

The first 0x9AC bytes are a copy of the start of the landscape file (the
**header**); the rest is run-time state.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x000 | s32 | sectionCount | number of sections |
| 0x010 | ptr | commonBuffer | the common data's buffer (`WorldStream_LoadCommon`); freed by `WorldStream_Close` |
| 0x014 | ptr | commonData | the common section header (`WorldStream_LoadCommon`) |
| 0x028 | section[] | sections | 0x24 bytes each, up to 64 |
| 0x928 | record | lightRig | passed to `Lighting_Apply` |
| 0x9AC | ptr[2] | slotSection | per buffer: the section record it holds, or none |
| 0x9B4 | u32 | bufferSize | size of the buffer memory (set outside this page) |
| 0x9B8 | ptr | bufferMemory | the two buffers' memory (heap), or none |
| 0x9BC | s32[2] | slotState | per buffer: 0 empty, 1 loading, 2 to drop, 3 loaded |
| 0x9C4 | ptr[2] | slotGrid | per buffer: the loaded section's glow grid (its header field 0x28), or none |
| 0x9CC | s32[2] | slotIndex | per buffer: index of the section it holds, −1 none |
| 0x9D4 | 0x18 bytes | fileInfo | file record: from an archive, word 0 = first sector and word 1 = size; from a loose file, a copy of the file slot ([files.md](files.md)), so word 1 = size in sectors |
| 0x9EC | s32 | fileSlot | file slot used for reading, −1 none |
| 0x9F0 | u32 | baseSector | sector of the file's start within the slot (0 for a loose file) |
| 0x9F4 | u8 | fromArchive | 1 when the file is inside an archive (the slot is not ours to close) |
| 0x9F5 | u8 | — | cleared by `WorldStream_Open` |
| 0x9F8, 0x9FC | s32 | — | set to −1 by `WorldStream_Open` |

#### Section (0x24 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | offset of the section's data in the file (bytes; read in whole sectors) |
| 0x04 | u32 | size in bytes |
| 0x08 | u32 | offset of the section header within the data |
| 0x0C | ptr | where the data was read to, or none |
| 0x10 | ptr | the section header once loaded, or none |
| 0x14, 0x18 | f32 | minimum x, minimum z of the section's rectangle |
| 0x1C, 0x20 | f32 | maximum x, maximum z |

#### Section header (in the loaded data)

All pointers are offsets from the start of the data until
`Section_Setup` adds the data's address.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | texture pointer array |
| 0x04 | s32 | texture count |
| 0x08 | ptr | material pointer array |
| 0x0C | s32 | material count |
| 0x10 | ptr | mesh pointer array |
| 0x14 | ptr | mesh kind array (u8 each) |
| 0x18 | s32 | mesh count |
| 0x1C | ptr | array of pointers to model sets |
| 0x20 | s32 | model set count |
| 0x24 | ptr | animation data, or none |
| 0x28 | ptr | glow grid, or none (its word 0x60 receives the section index) |

#### Landscape globals

| Name | Type | Meaning |
|------|------|---------|
| streamingEnabled | u8 | set by `WorldStream_Open`; `WorldStream_Update` does nothing but the final step while it is 0 |
| sectionsRelocated | s32 | counts `Section_Setup` calls; set to 0 by `WorldStream_Open` |
| loadingMaterials | u8 | 0x10 while `Section_Setup` loads materials, else 0 |

### List (0x10 bytes) and node (8 bytes)

| List offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | first node |
| 0x04 | ptr | last node |
| 0x08 | ptr | cursor |
| 0x0C | s32 | node count |

| Node offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | next node |
| 0x04 | ptr | previous node |

The node is the start of the object kept in the list (a body).

### Particle effects

**Effect definition** (`effectDefs`, a pointer to an array of pointers,
indexed by definition number; outside this page). Field 0x50 points to a
**node list**: word 0x00 = pointer to an array of node pointers, word 0x04
= node count (u32). A node holds a 4×4 matrix at 0x00 (its translation
row at 0x30) and a size vector at 0x50; field 0x80 points to the node's
**emitter settings** (or none). Node fields used by `Emitter_Emit`:

| Node offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32[16] | the node matrix |
| 0x40 | f32[4] | emission direction |
| 0x50 | f32[4] | emission box size |
| 0x60 | f32[3] | ellipsoid coefficients (see `Emitter_Emit`) |
| 0x74, 0x78 | f32 | spread angles (fractions of π) about two axes |
| 0x7C | f32 | emitter lifetime in seconds; 3600.0 = unlimited |
| 0x80 | ptr | emitter settings |
| 0x88 | s32 | emission shape: 1 = ellipsoid |
| 0x90 | u8 | 0 = node does not emit |

| Settings offset | Type | Meaning |
|--------|------|---------|
| 0x0C | f32 | particles per second |
| 0x10 | f32 | speed |
| 0x14 | f32 | speed variation (fraction) |
| 0x34 | f32 | share of the effect's velocity inherited |
| 0x38 | f32 | variation of that share |
| 0x3C, 0x40, 0x44 | u32 | three words an effect may override (`overrideOn`) |
| 0x60 | u32 | bit 0: disabled; bit 3: emit in world space |
| 0x68 | s32 | negative: the effect may end without waiting for live particles |
| 0x94 | s32 | particle type passed to `Particles_Spawn` |

**Emitter record** (0x30 bytes; one per node of an effect):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32[3] | emission centre |
| 0x10 | f32[4] | emission box size |
| 0x20 | f32 | particle accumulator (particles owed) |
| 0x24 | f32 | age in seconds |
| 0x28 | ptr | the definition node |
| 0x2C | u8 | in use (meaningful in the shared pool) |

**Shared emitter pool** `emitterPool`: 128 records (0x1800 bytes),
created by `Effects_CreatePool`.

**Effect instance** (0xD0 bytes):

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | f32[16] | matrix | where the effect is |
| 0x40 | f32[3] | velocity | inherited by particles |
| 0x50 | f32[3] | boxScale | per-axis scale applied by box fitting (1.0 otherwise) |
| 0x60 | f32[3] | boxSize | target box size for box fitting |
| 0x70 | s32 | defIndex | definition number |
| 0x74 | s32 | handle | −1: none (the effect is free) |
| 0x78 | s32 | id | passed to particles |
| 0x7C | s32 | — | from the start parameters |
| 0x80 | u32 | recordCount | number of emitter records |
| 0x84 | ptr | records | the emitter records, or none |
| 0x88 | f32 | rateScale | emission rate factor (volume ratio after box fitting) |
| 0x8C | f32 | spawnScale | passed to particles; 1.0 |
| 0x90 | f32 | rangeSq | square of the start parameter "range" |
| 0x94 | f32 | onTime | seconds the effect stays on; ≥ 3600 = always on |
| 0x98 | f32 | offTime | seconds it stays off |
| 0x9C | f32 | onVariation | |
| 0xA0 | f32 | offVariation | |
| 0xA4 | f32 | phaseLength | length of the current phase |
| 0xA8 | f32 | phaseTime | time spent in it |
| 0xAC | u16 | — | top byte of the start flags |
| 0xAE | u8 | overrideOn | when set, `override` replaces settings words 0x3C–0x44 while emitting |
| 0xB0 | function | onStop | called with `onStopArg` when the effect stops |
| 0xB4 | word | onStopArg | |
| 0xB8 | u8 | pooled | records come from the shared pool |
| 0xB9 | u8 | started | |
| 0xBA | u8 | active | |
| 0xBB | u8 | fitToBox | |
| 0xBC | u8 | localFrame | transform emission by the matrix |
| 0xBD | u8 | — | from a start argument |
| 0xBE | u8 | on | current phase: 1 on, 0 off |
| 0xBF | u8 | alwaysOn | |
| 0xC0 | u32[3] | override | |
| 0xCC | word | tag | stored in `emitterTag` while emitting |

**Start parameters** (0x70 bytes, passed to `Effect_Start`): 0x00 matrix
(64 bytes), 0x40 definition number, 0x44 handle, 0x48 word (to 0x7C), 0x4C
range, 0x50 onTime, 0x54 offTime, 0x58 onVariation, 0x5C offVariation,
0x60 box size (3 f32), 0x6C flags (bit 0 active, bit 1 fit to box, bit 4
local frame, bits 24–31 kept in 0xAC).

Effect globals: `effectDefs`; `particleRng`; `emitterTag` (s32);
`effectHook` (function or none, called with the effect by
`Effect_Notify`).

### Fonts

A loaded font file ([../formats/fonts.md](../formats/fonts.md)) is used in
place; the fields this page reads:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | texture set |
| 0x04 | ptr | font info (gives the faces, `FontSet_Get(info, style)`) |
| 0x08 | f32 | scale (set to 1.0 by `Font_Load`) |
| 0x0C | f32 | baseline offset factor (`Font_Load` sets it per font) |
| 0x10 | f32 | shadow offset |
| 0x15 | u8 | italic allowed |
| 0x16 | u8 | shadow on |

Face fields ([ini-glow-font.md](ini-glow-font.md)) used here: u32 0x24
space width, u32 0x28 line height, s32 0x2C gap after each glyph. A glyph
record holds f32 u0 (0x00), v0 (0x04), u1 (0x08), v1 (0x0C) in [0, 1] and
its atlas page (u8 0x14). `FontFace_GetMaterial(face, page)` gives the
page material; the material's word 0 is its texture, whose u16 0x0C and
0x0E are the width and height in pixels. "texW(page)" below means that
width read through the material of `page`.

Conversions: "unsigned float" of a u32 means the value as an unsigned
number (≥ 2³¹ stays positive); "signed float" means as s32.

Characters are bytes. In all functions, `#` (0x23) is invisible and has no
width. Text is drawn in screen pixels (480 × 272) with textured screen
vertices ([audio-draw.md](audio-draw.md)); positions and texture
coordinates are truncated toward zero to s16.

### Glow list

| Name | Type | Meaning |
|------|------|---------|
| glows | ptr | `capacity` glow billboards of 0x50 bytes |
| capacity | u32 | |
| glowCount | u32 | billboards added this frame |
| glowMaterial | material (0x40 bytes) | |
| glowMaterialMirror | material | used for reflections |
| glowWaterLevel | f32 | copied into every new glow |
| glowGrowth, glowNear, glowFar | f32 | size growth and distance range (set elsewhere) |

Glow billboard (0x50 bytes): 0x00–0x2F a billboard record
([audio-draw.md](audio-draw.md): centre, half width 0x10, half height 0x14,
u0 v0 u1 v1, angle 0x28, colour 0x2C) with w (0x0C) = 1.0; 0x30 direction
(normalised); 0x3C u16 kind; 0x3E u16 intensity; 0x40 f32 water level.

### Time globals

| Name | Type | Meaning |
|------|------|---------|
| frameRate, frameTime, nominalFrameTime | f32 | [startup.md](startup.md) |
| rateFactor | f32 | frame-length factor: (50 / rate) × 0.6, or frameTime × 30.000002 |
| rateFactorInv | f32 | (rate / 50) × 1.6667, or 1 / rateFactor |
| fixedRate | u8 | set by `Time_SetFrameRate`, cleared by `Time_ClearFixedRate` |

## Functions

### WorldStream_SectionContains (streamer, section, point) -> inside

Original: func_0898A3E4

- **Description:** whether a point lies in a section's rectangle (x and z).
- **Inputs:** `streamer` (not used); `section`; `point`, a vector.
- **Output:** u8 (as a word) 1 inside, 0 outside.
- **Behaviour:** **[exact]** return 1 when `point.x` is not below minimum x,
  `point.x` < maximum x, `point.z` is not below minimum z and `point.z` <
  maximum z; else 0. (A NaN coordinate counts as inside for the minimum
  tests and outside for the maximum tests.)

### WorldStream_Close (streamer)

Original: func_0898A450

- **Description:** waits for reading to finish and frees the streamer's
  file and memory.
- **Behaviour:**
  1. Repeat: if `FileQueue_Service()` returns non-zero, stop; else
     `File_WaitAll(0)`.
  2. If `fileSlot` ≥ 0 and `fromArchive` is 0: `File_Close(fileSlot)`,
     then `fileSlot` = −1.
  3. If `commonBuffer` is not none, `Heap_Free(address of commonBuffer)`.
  4. If `bufferMemory` is not none, `Heap_Free(address of
     bufferMemory)`. Set `bufferMemory` to none.
  5. `slotSection` both none; `slotIndex` both −1; `slotGrid` both none;
     `slotState` both 0.

### WorldStream_Update (streamer, point, keep)

Original: func_0898A50C

- **Description:** each frame: chooses the two sections nearest the point,
  starts reading those not in memory, and tells the game which cell of
  the loaded grids the point is in.
- **Inputs:** `point`, a vector; `keep`, u8 (passed to
  `WorldStream_ChooseSections`).
- **Behaviour:** **[exact]**
  1. `first` = −1, `second` = −1.
  2. For buffer b = 0, 1: if `slotState[b]` is 2: set it to 0,
     `slotGrid[b]` to none, `slotIndex[b]` to −1.
  3. If `streamingEnabled` is 0, go to step 8.
  4. `WorldStream_ChooseSections(streamer, point, address of first, address
     of second, keep)`.
  5. If `first` ≠ −1 and `first` is neither `slotIndex[0]` nor
     `slotIndex[1]` (read now): if `second` is −1 or `second` ≠
     `slotIndex[0]`, `WorldStream_Request(streamer, first, 0)`;
     otherwise, if `second` ≠ `slotIndex[1]`,
     `WorldStream_Request(streamer, first, 1)`.
  6. If `second` ≠ −1 and `second` is neither `slotIndex[0]` nor
     `slotIndex[1]` (read again): if `first` ≠ `slotIndex[0]`,
     `WorldStream_Request(streamer, second, 0)`; otherwise, if
     `first` ≠ `slotIndex[1]`, `WorldStream_Request(streamer,
     second, 1)`.
  7. For buffer b = 0, 1: if `slotGrid[b]` is not none: `cell` =
     `Grid_CellAt?(slotGrid[b], point.x, point.z)`; if `cell` ≠ −1,
     `Pvs_Select(slotIndex[b], cell)` and stop this loop.
  8. `WorldStream_AnimatePass(streamer)`.

### WorldStream_Draw (streamer)

Original: func_0898A6D4

- **Behaviour:** `WorldStream_DrawPass(streamer)` (outside this page),
  passing the streamer through unchanged.

### Section_Setup (header, base, banks, sectionIndex)

Original: func_0898A6F0

- **Description:** turns the offsets of a freshly read section into
  addresses and loads its textures, materials, meshes, model sets,
  animation and glow grid.
- **Inputs:** `header`, the section header; `base`, the address the data
  was read to (added to every offset); `banks`, a record of shared
  resources or none; `sectionIndex`, u32.
- **Reads / changes:** the header, `loadingMaterials`,
  `sectionsRelocated`.
- **Behaviour:** **[exact]**
  1. If `banks` is not none, take `texBank` = its word 0x00, `meshBank` =
     word 0x08, `setBankA` = word 0x10, `gridBank` = word 0x1C,
     `setBankB` = word 0x24; else all five are 0.
  2. If the texture array is not 0: add `base` to it; for i from 0 while
     i < texture count (re-read each pass, signed): if entry i is not 0,
     add `base` to it and `Texture_Relocate(entry, base)`.
  3. If the material array is not 0: `loadingMaterials` = 0x10; add
     `base`; for each entry as in step 2: add `base`,
     `Material_Load(entry, base, texBank)`. Then `loadingMaterials` = 0.
  4. If the mesh kind array is not 0, add `base` to it (the mesh array
     pointer is read before this).
  5. If the mesh array is not 0: add `base`; for each entry i (count
     re-read): if not 0, add `base`, then by kind byte i: 1, 3 or 4:
     `Mesh_Load(entry, base, meshBank)`; 2: `PatchMesh_Relocate(entry,
     base, meshBank)`; anything else: nothing more.
  6. If the model set array is not 0: add `base`; for each entry (count
     re-read): if not 0, add `base`, `Frame_Load(entry, base,
     setBankA, setBankB)`.
  7. If the glow grid is not 0: add `base`; `Grid_Relocate?(grid, base,
     gridBank)`; set the grid's word 0x60 to `sectionIndex`;
     `GlowBuckets_DrawChunk(grid, sectionIndex)`.
  8. If the animation data is not 0: add `base`; `Anim_Relocate(anim,
     base)`.
  9. `sectionsRelocated` + 1.

### WorldStream_ChooseSections (streamer, point, outFirst, outSecond, keep)

Original: func_0898AA38

- **Description:** picks the section the point is in (or the nearest) and
  the best second section to have in memory.
- **Inputs:** `point`, a vector (x and z used); `outFirst`, `outSecond`,
  addresses of s32; `keep`, u8.
- **Output:** writes the two section indices (−1 = none).
- **Behaviour:** **[exact]** Distances are `Vec_LengthSq` of a vector
  (cx − `point.x`, 0, cz − `point.z`, 0) where (cx, cz) is a section's
  centre, cx = (min x + max x) × 0.5, cz = (min z + max z) × 0.5; a
  section containing the point (`WorldStream_SectionContains`) has distance
  0 and dot product 0 instead.
  1. `first` = −1, `second` = −1, `d1` = 0.0, `d2` = 0.0, `found` = 0.
  2. For buffer b = 0, 1: if `slotSection[b]` is not none and contains
     the point: `first` = `slotIndex[b]`, `second` = −1, `d1` = `d2` = 0,
     `found` = 1, stop.
  3. If `keep` is 0 and `found`:
     1. Take the centre of section `first`; `toCentre` = (cx − `point.x`,
        0, cz − `point.z`). `ex` = (max x − min x) × 0.125, `ez` = (max z −
        min z) × 0.125.
     2. If −`ex` < `toCentre.x` < `ex` and −`ez` < `toCentre.z` < `ez`
        (strict; written as "x < ex and not x ≤ −ex"): write
        `slotIndex[0]` to `outFirst` and `slotIndex[1]` to `outSecond`
        and return **[quirk Q-1700]**.
     3. `behind` = 0. For each section i (index order, count re-read),
        skipping i = `first`: compute its distance `d` and `dot` =
        `Vec_Dot(toCentre, (cx − point.x, 0, cz − point.z))`. If `second`
        is −1, or `d` < `d2` and (`behind` is 0 or `dot` ≤ 0): `second` =
        i, `d2` = `d`. Then if `dot` ≤ 0, `behind` = 1.
     4. Go to step 5.
  4. Otherwise (keep set, or nothing found): for each section i, skipping
     i equal to the current `first` or `second`: compute `d`. Then:
     if `first` is −1: `first` = i, `d1` = `d`; else if `second` is −1:
     `second` = i, `d2` = `d`; else if `d1` < `d2`: if `d` < `d1`, move
     (`first`, `d1`) to (`second`, `d2`) and set `first` = i, `d1` = `d`;
     else if `d` < `d2`, `second` = i, `d2` = `d`. Else (`d1` ≥ `d2`): if
     `d` < `d2`, move (`second`, `d2`) to (`first`, `d1`) and set
     `second` = i, `d2` = `d`; else if `d` < `d1`, `first` = i, `d1` =
     `d`.
  5. If `d1` < `d2` or `second` is −1: write `first`, `second`. Otherwise
     write `second` to `outFirst` and `first` to `outSecond` (equal
     distances put `second` first, **[quirk Q-1701]**).

### WorldStream_Open (streamer, name, archive)

Original: func_0898AF94

- **Description:** opens the landscape file (inside an archive or loose),
  reads its header into the streamer and resets the streaming state.
- **Inputs:** `name`, the file name; `archive`, an archive or none.
- **Reads / changes:** the streamer, `streamingEnabled`,
  `sectionsRelocated`.
- **Behaviour:** **[exact]**
  1. `streamingEnabled` = 1.
  2. If `archive` is not none: `fileSlot` = the archive's slot (its word
     0x18); `Archive_GetEntryInfo(archive, name, address of fileInfo)`;
     replace fileInfo word 1 (`size`) by the sector count `(size + 0x7FF
     + t) >> 11` (arithmetic shift) where `t` = ((`size` + 0x7FF) >> 11)
     shifted right logically by 21 (0 for any real size), i.e. the size
     rounded up to whole sectors; `baseSector` = fileInfo word 0;
     `fromArchive` = 1.
  3. Otherwise: `fileSlot` = `File_Open(name)`; `File_GetInfo(fileSlot,
     address of fileInfo)`; `baseSector` = 0; `fromArchive` = 0.
  4. If `fileSlot` (re-read) is negative, go to step 9.
  5. `buf` = `Heap_Alloc(64, 0x1000)`. Read: `File_ReadSectorsAsync(fileSlot,
     baseSector, 2, buf)`; if the slot's `lastError` is not 0 and
     `File_HandleError(fileSlot)` returns non-zero, read again. Then
     `File_WaitAll(0)`; again, if `lastError` is not 0 and
     `File_HandleError` returns non-zero, go back to the read.
  6. `Lib_MemCopy(streamer, buf, 0x9AC)`; `Heap_Free(address of buf)`.
  7. Set `slotSection` both none, `bufferMemory` none, `bufferSize` 0,
     `slotState` both 0, `slotGrid` both none, `slotIndex` both −1, words
     0x9F8 and 0x9FC −1, byte 0x9F5 0, `commonBuffer` and `commonData` none. For
     each section (count read once), set its data and header pointers
     (0x0C, 0x10) to none.
  8. `Lighting_Apply(streamer + 0x928, 0)`;
     `WorldStream_LoadCommon(streamer)`; `WorldStream_AllocBuffer(streamer)`
     (both outside this page).
  9. `sectionsRelocated` = 0.

### ListNode_Link (node, prev, next)

Original: func_0898B1C8

- **Behaviour:** node.prev = `prev`; node.next = `next`; if `prev` is not
  none, prev.next = `node`; if `next` is not none, next.prev = `node`.

### ListNode_Unlink (node)

Original: func_0898B1EC

- **Behaviour:** if node.prev is not none, prev.next = node.next. If
  node.next is not none, next.prev = node.prev. Then node.next and
  node.prev = none. (The list's first, last and cursor are not touched.)

### List_Init (list) -> list

Original: func_0898B21C

- **Behaviour:** set all four words to 0; return `list`.

### List_Destroy (list, flags)

Original: func_0898B234

- **Behaviour:**
  1. If `list` is none, return.
  2. From the first node: take its next, `ListNode_Unlink(node)`, go on
     with that next, until none. First, last, cursor and count are left
     as they were.
  3. If `flags` bit 0 is set, `Heap_Free` the list itself (through a
     local holding its address).

### List_PushFront (list, node)

Original: func_0898B2A4

- **Behaviour:** `ListNode_Link(node, none, first)`; first = `node`; if
  last is none, last = first; count + 1.

### List_PushBack (list, node)

Original: func_0898B304

- **Behaviour:** `ListNode_Link(node, last, none)`; last = `node`; if
  first is none, first = last; count + 1.

### List_InsertAfter (list, node)

Original: func_0898B364

- **Behaviour:** `ListNode_Link(node, cursor, cursor.next)`; if cursor
  (re-read) equals last, last = `node`; count + 1.

### List_InsertBefore (list, node)

Original: func_0898B3C0

- **Behaviour:** `ListNode_Link(node, cursor.prev, cursor)`; count + 1.
  The list's first node is not updated, even when the cursor was the first
  node (see the open question on [water.md](water.md)).

### List_Current (list) -> node

Original: func_0898B3FC

- **Behaviour:** return the cursor.

### List_Remove (list, node)

Original: func_0898B404

- **Behaviour:** cursor = `node`; `List_RemoveCursor(list)`.

### List_RemoveCursor (list)

Original: func_0898B420

- **Behaviour:** `c` = cursor. If `c` equals last, last = last.prev. If
  `c` equals first, first = first.next. `ListNode_Unlink(c)`; count − 1.
  The cursor still points at the removed node (whose links are now none).

### List_First (list)

Original: func_0898B47C

- **Behaviour:** cursor = first. Nothing is returned.

### List_Next (list)

Original: func_0898B488

- **Behaviour:** cursor = cursor.next.

### List_SetCursor (list, node)

Original: func_0898B498

- **Behaviour:** cursor = `node`.

### Effects_CreatePool ()

Original: func_0898B4A0

- **Behaviour:** `emitterPool` = `Mem_Alloc(0x1800)`; for each of the 128
  records, clear its in-use byte (0x2C), re-reading `emitterPool` each
  time (no check that the allocation succeeded).

### Effects_FreePool ()

Original: func_0898B4EC

- **Behaviour:** `Heap_Free(address of emitterPool)`.

### Effect_Stop (effect)

Original: func_0898B50C

- **Description:** stops an effect and gives back its emitter records.
- **Behaviour:**
  1. `Effect_SetActive(effect, 0)`.
  2. If `records` is not none: if `pooled` is 0, `Heap_Free(address of
     records)`; else clear the in-use byte of each record (i below
     `recordCount`, re-read, unsigned) and set `records` to none.
  3. `handle` = −1; `recordCount` = 0.

### Effect_Reset (effect)

Original: func_0898B5A4

- **Behaviour:** **[exact]**
  1. `velocity` = (0, 0, 0).
  2. If `handle` is −1: `Effect_SetActive(effect, 0)`.
  3. Else: `Effect_SetActive(effect, 1)`; `r` =
     `Rng_PoolFloat?(particleRng)`; `phaseTime` = 0.0; `phaseLength` =
     `onTime` × (1.0 − `r` × `onVariation`) (`onTime` read before the
     draw). For each record (count re-read, unsigned): accumulator = 1.0,
     age = 0.0.
  4. `Effect_Notify(effect)`; `overrideOn` = 0; `override` = 0, 0, 0.

### Effect_EmitBurst (effect)

Original: func_0898B698

- **Description:** emits once from every emitter of an active effect and
  stops it if nothing was emitted.
- **Behaviour:** **[exact]**
  1. If `active` is 0, return.
  2. `emitterTag` = `tag`. `any` = 0.
  3. For each record (i below `recordCount`, re-read, unsigned):
     accumulator = 1.0; age = 0.0; if the record's node's settings word
     0x60 bit 0 is clear: `any` = `any` or (`Emitter_Emit(record, matrix,
     velocity, boxScale, fitToBox, localFrame, id, pooled, spawnScale,
     rateScale, none, none)` ≠ 0).
  4. `Effect_SetActive(effect, any)`; `emitterTag` = 1.

### Effect_Notify (effect)

Original: func_0898B7CC

- **Behaviour:** if `effectHook` is not none, call it with `effect`.

### Effect_Release (effect)

Original: func_0898B7F8

- **Behaviour:** `active` = 0; `onStop` = none (not called).

### Effect_SetActive (effect, on)

Original: func_0898B804

- **Inputs:** `on`, u8.
- **Behaviour:** if `active` is 1 and `on` is 0: `active` = 0, then if
  `onStop` is not none call `onStop(onStopArg)`. Otherwise `active` = `on`.

### Effect_SetOn (effect, on)

Original: func_0898B854

- **Inputs:** `on`, u8.
- **Behaviour:** if `on` differs from the `on` field: store it, then
  `Effect_Notify(effect)`.

### Effect_Start (effect, id, params, velocity, pooled, flagBD, onStop, onStopArg, tag) -> ok

Original: func_0898B880

- **Description:** starts an effect from start parameters: one emitter
  record per node of the definition.
- **Inputs:** `params`, start parameters; `velocity`, a vector; `pooled`,
  `flagBD`, u8.
- **Output:** 1 started, 0 failed.
- **Behaviour:** **[exact]**
  1. `def` = `effectDefs[params.defIndex]`. If none: `onStop` =
     `onStopArg` = none, `records` = none, return 0 (nothing else set).
  2. Copy the 64-byte matrix. `onStop`, `onStopArg`, byte 0xBD =
     `flagBD`, `pooled`, `id` stored. `spawnScale` = `rateScale` = 1.0;
     `velocity` = the given x, y, z; `boxScale` = (1, 1, 1).
  3. `defIndex`, `handle`, word 0x7C from the parameters; `rangeSq` =
     range × range; `boxSize` copied; `started` = 1; `active` = flags & 1;
     `fitToBox` = (flags & 2 ≠ 0); `localFrame` = (flags & 0x10 ≠ 0); u16
     0xAC = flags >> 24; `onTime`, `offTime`, `onVariation`,
     `offVariation` copied; `on` = 1; `alwaysOn` = 1 if `onTime` is not
     below 3600.0, else 0; `overrideOn` = 0; `override` = 0, 0, 0.
  4. `r` = `Rng_PoolFloat?(particleRng)`; `phaseTime` = 0.0;
     `phaseLength` = `onTime` × (1.0 − `r` × `onVariation`).
  5. `list` = def word 0x50; `tag` stored; `recordCount` = list count.
  6. If `pooled`: `alwaysOn` = 1; `records` = none; for start s from 0
     while s < 128 − `recordCount` (unsigned): if none of the pool records
     s … s + `recordCount` − 1 has in-use byte 1, `records` = record s
     and stop **[quirk Q-1702]**. Otherwise `records` =
     `Mem_Alloc(recordCount × 0x30)`.
  7. If `records` is none: `Effect_SetActive(effect, 0)`; return 0.
  8. For each record i (count re-read): node = list node i; record.node =
     node; accumulator = 1.0; age = 0.0; in use = 1; centre = node
     translation (0x30, 0x34, 0x38); box size = node 0x50, 0x54, 0x58.
  9. If `fitToBox`, fit to the box as follows, then return 1.
     **Box fitting** **[exact]**: `min` = (3.4028235e38 ×3), `max` =
     (−3.4028235e38 ×3). For each node: h = size × 0.5 per axis; lo =
     translation − h, hi = translation + h; each `min` axis takes lo if lo
     < min; each `max` axis takes hi unless hi ≤ max. Extents `e` = max −
     min; `boxScale` = `boxSize` / `e` per axis. Centre `c` = (max + min) ×
     0.5. For each record: centre = (node translation − `c`) × `boxScale` +
     `c` per axis; box size = node size × `boxScale` per axis (x, y, z).
     `rateScale` = (sx × sy) × sz.
  10. Return 1.

### Effect_Rebuild (effect, tag) -> ok

Original: func_0898C178

- **Description:** rebuilds an effect's records from its definition
  (keeping the other settings).
- **Behaviour:** **[exact]**
  1. `def` = `effectDefs[defIndex]`; if none, return 0.
  2. `r` = `Rng_PoolFloat?`; `phaseLength` = `onTime` × (1.0 − `r` ×
     `onVariation`) (`phaseTime` is not reset).
  3. `recordCount` = list count; `tag` stored; `records` =
     `Mem_Alloc(recordCount × 0x30)` whatever `pooled` says and without
     freeing or checking anything **[quirk Q-1703]**.
  4. Initialise the records as step 8 of `Effect_Start`; if `fitToBox`,
     box fitting as there (`rateScale` is left as it was otherwise).
  5. Return 1.

### Effect_Update (effect)

Original: func_0898C824

- **Description:** per frame: runs the on/off timer and emits from every
  emitter; stops the effect when nothing is left to do.
- **Behaviour:** **[exact]**
  1. If `active` is 0, return.
  2. `I` = identity matrix (`Matrix_Identity`; a second identity is also
     built and not used); `zero` = (0, 0, 0). `emitterTag` = `tag`.
  3. If `alwaysOn` is 0: if `phaseTime` > `phaseLength` (that is, not
     `phaseTime` ≤ `phaseLength`): if `on` is 1: `on` = 0, `r` = draw,
     `phaseLength` = `offTime` × (1.0 − `r` × `offVariation`); else `on` =
     1, `r` = draw, `phaseLength` = `onTime` × (1.0 − `r` ×
     `onVariation`); then `Effect_Notify(effect)` and `phaseTime` = 0.0.
     In both cases `phaseTime` += `frameTime`.
  4. If `on` is 0, return (`emitterTag` keeps the tag,
     **[quirk Q-1704]**).
  5. `any` = 0. For each record i (count re-read): skip it if `records`
     is none, its node is none, the node's settings are none, or settings
     bit 0 is set. If `overrideOn`: save settings words 0x3C–0x44 and
     replace them with `override`. If settings bit 3 is set:
     `Emitter_Emit(record, I, zero, boxScale, fitToBox, localFrame, id,
     pooled, spawnScale, rateScale, none, none)`; else the same with the
     effect's matrix and `velocity`. `any` = `any` or result. If
     `overrideOn`, restore the three words. Then, if (`any` is 0 and bit 3
     is set) or settings word 0x68 ≥ 0: if `Particles_HasAttached(pooled,
     id)` is non-zero, `any` = 1.
  6. If `any` is 0: `Effect_Notify(effect)`; `Effect_SetActive(effect,
     0)`.
  7. `emitterTag` = 1.

### Emitter_Emit (record, matrix, baseVelocity, unused, keepCentre, transform, spawnId, spawnFlag, spawnScale, rateScale, accumOverride, ageOverride) -> alive

Original: func_0898CB54

- **Description:** emits the particles one emitter owes and advances its
  accumulator and age.
- **Inputs:** `matrix`, a 4×4 matrix; `baseVelocity`, a vector; the 4th
  argument is ignored **[quirk Q-1705]**; `keepCentre`, `transform`,
  `spawnFlag`, u8; `spawnId`, a word; `spawnScale`, `rateScale`, f32;
  `accumOverride`, `ageOverride`, addresses of f32 or none.
- **Output:** 1 still alive, 0 the emitter's lifetime is over.
- **Behaviour:** **[exact]** `node` = record.node; `set` = node.settings;
  `up` = (0, 1, 0).
  1. If node byte 0x90 is 0 or `set` is none, return 1.
  2. `acc` = the record's accumulator and `age` its age; if both overrides
     are not none, use those addresses instead.
  3. If `acc` < 1.0, go to step 6 with `a` = `acc`.
  4. If not (`age` ≤ node lifetime) and the lifetime is not exactly
     3600.0, return 0.
  5. `M` = a copy of the node matrix (64 bytes, taken now). Repeat with a
     counter k from 0 while k < trunc(`acc`) (unsigned compare; `acc` is
     re-read and truncated again after every particle):
     1. If `keepCentre` is 0: record centre = `M` translation; record box
        size (4 words) = node 0x50–0x5C.
     2. Up to 50 tries, stopping at the first accepted: o.x = size.x ×
        (2r − 1) × 0.5, then o.y, o.z the same with size.y, size.z (r a
        new draw for each, in that order; product order (size × (r×2 −
        1)) × 0.5). If node shape is 1, accept when (o.x·o.x·c0 +
        o.x·o.y·c1) + o.x·o.z·c2 ≤ 1.0, with (c0, c1, c2) node 0x60
        **[quirk Q-1706]**; any other shape accepts at once. After 50
        rejections the last `o` is used.
     3. If `freeHead` (the first free particle,
        [particles.md](particles.md)) is none, no particle: go to 5.6.
     4. Position: `P` = `Mat_RotateVec(M, o)` + record centre. If
        `transform`: `P` = `Mat_RotateVec(matrix, P)`. `P` += `matrix`
        translation (0x30, 0x34, 0x38).
     5. Direction `D` = node 0x40. If node 0x74 > 0 or node 0x78 > 0:
        `d` = `Vec_Dot(up, D)`; axis `A` = (1, 0, 0) if `d` > 0.999 or `d`
        < −0.999, else `Vec_Normalize(Vec_Cross(up, D))`; `B` =
        `Vec_Normalize(Vec_Cross(A, D))`; angle1 = (node 0x74 × π) × (2r −
        1); angle2 = (node 0x78 × π) × (2r − 1) (two draws, in that order);
        `D` = `Mat_RotateVec(Mat_RotationAxis(B, angle2),
        Mat_RotateVec(Mat_RotationAxis(A, angle1), D))`.
     6. `V` = `Mat_RotateVec(M, D)`; if `transform`, `V` =
        `Mat_RotateVec(matrix, V)`. `V` = `V` × (speed × (1 − r × speed
        variation)) (`Vec_Scale`). `W` = `baseVelocity` × (inherit + var ×
        (2r − 1)). `V` = `V` + `W` (`Vec_Add`). `Particles_Spawn(set type,
        P, V, set, spawnId, spawnFlag, spawnScale)`.
        (When step 5.3 skipped the particle, none of the draws of 5.4–5.6
        happen.)
     7. Take k + 1.
     Afterwards `a` = `acc` − float(last truncation), stored in `acc`.
  6. `acc` = `a` + (rate × `rateScale`) × `frameTime`; `age` += `frameTime`
     (re-read). If not `acc` < 3600.0, `acc` −= 3600.0. If not `age` <
     3600.0, `age` = 3600.0. Return 1.

### Font_BeginBlend ()

Original: func_0898D3A4

- **Behaviour:** `Render_SetBlend(1)`; `Render_SetBlendFunc(0, 2, 3, 0, 0)`.

### Font_EndBlend ()

Original: func_0898D3D8

- **Behaviour:** `Render_SetBlend(0)`.

### Font_Release (font)

Original: func_0898D3F4

- **Behaviour:** `FontSet_Free(font.info)`; `Heap_Free(address of
  font.info)`; `TextureSet_Free?(font.textures)`; `Heap_Free(font)`, that
  is, the font's first word (`textures`) is the pointer freed and cleared
  **[quirk Q-1707]**.

### Font_Relocate (font, base)

Original: func_0898D434

- **Behaviour:** if `font.textures` is not 0: add `base`,
  `TextureSet_Load?(textures, base)`. If `font.info` is not 0: add `base`,
  `FontSet_Relocate(info, base, textures)`.

### Font_DrawText (font, style, position, colour, align, italic, shadow, text, scale, maxWidth) -> bottom

Original: func_0898D498

- **Description:** draws one line of text in one colour.
- **Behaviour:** return `Font_DrawGradient(font, style, position, colour,
  colour, align, italic, shadow, scale, maxWidth, text)`.

### Font_DrawGradient (font, style, position, topColour, bottomColour, align, italic, shadow, scale, maxWidth, text) -> bottom

Original: func_0898D4C8

- **Behaviour:** `p` = (position.x, position.y, 65535.0); return
  `Font_DrawText3D(font, style, p, topColour, bottomColour, align, italic,
  shadow, scale, maxWidth, text)` (italic and shadow as u8).

### Font_DrawWrapped (font, style, position, topColour, bottomColour, align, italic, shadow, scale, maxWidth, lineStart, text, draw) -> height

Original: func_0898D514

- **Description:** draws text broken into lines of at most `maxWidth`
  pixels, breaking after spaces, hyphens and `#`.
- **Inputs:** `position`, address of 3 f32 (updated); `lineStart`, f32
  (negative: do not move to a line start); `draw`, u8 (0 = measure only).
- **Output:** f32, the height used.
- **Behaviour:** **[exact]** `face` = `FontSet_Get(font.info,
  style)`; `step` = `scale` × font scale; `len` = `Lib_StrLength(text)`;
  `cur` = copy of `position`; `i` = 0.
  1. If `len` > 0, repeat:
     1. While `text[i]` is a space and `i` < `len`: `i` + 1.
     2. `limit` = `maxWidth` if `lineStart` < 0, else `maxWidth` −
        (`cur.x` − `lineStart`).
     3. `n` = `Font_FitChars(font, style, text + i, scale, limit)`. Copy
        `n` bytes from `text + i` into a 256-byte buffer
        (`Lib_StrNCopy`); put a 0 after them.
     4. `back` = 0. If `n` < `Lib_StrLength(text + i)` and `n` ≠ 0: going
        backwards from buffer[n − 1], while the byte is not space, `-` or
        `#` and `back` < `n`: `back` + 1 (one byte further back each
        time). If `back` = `n`, `back` = 0. `n` −= `back`; put a 0 at
        buffer[n].
     5. If `n` ≠ 0 and `draw`: `Font_DrawText3D(font, style, cur,
        topColour, bottomColour, align, italic, shadow, scale, −1.0,
        buffer)`.
     6. `cur.y` += unsigned float(line height) × `step`. `i` += `n`.
        `more` = `i` < `len`.
     7. If `lineStart` ≥ 0: `cur.x` = `lineStart` if `more`, else `cur.x`
        + `Font_Measure(font, style, buffer)` × `scale`.
     8. Stop when not `more`. (A line where `n` is 0 never advances `i`:
        the loop does not end, **[quirk Q-1708]**.)
  2. If `lineStart` ≥ 0 and not `cur.y` ≤ `position.y`: `cur.y` −=
     unsigned float(line height) × `step`.
  3. Write `cur` (x, y, z) back to `position`; return `cur.y` −
     `position.y` (the original y).

### Font_Measure (font, style, text) -> width

Original: func_0898D88C

- **Output:** f32, the text's width in pixels at scale 1.
- **Behaviour:** **[exact]** `w` = 0.0; for each byte i (count from
  `Lib_StrLength`, unsigned): `#`: nothing; space: `w` += unsigned
  float(space width); other: `g` = `FontFace_GetGlyph(face, byte)`; if
  none, `w` += unsigned float(space width); else `w` += texW(page 0) ×
  (u1 − u0), then `w` += signed float(gap), then if i ≠ 0, `w` += float(
  `FontFace_Kerning(face, text[i − 1], text[i])`) (bytes passed signed).
  Return `w` × font scale.

### Font_FitChars (font, style, text, scale, limit) -> count

Original: func_0898DA34

- **Output:** how many leading bytes fit before the width reaches
  `limit`.
- **Behaviour:** **[exact]** `s` = `scale` × font scale; `w` = 0.0; `i` =
  0. While `i` < length: byte `#`: `i` + 1 (no test). Space or unknown
  glyph: `w` = unsigned float(space width) × `s` + `w`. Glyph: `w` = (`s` ×
  (texW(page 0) × (u1 − u0))) + (signed float(gap) × `s`) + `w` (sum of
  the two products first). Then if `w` < `limit`, `i` + 1 and continue;
  otherwise stop. Return `i`. (No kerning.)

### Font_SetClip (x0, y0, x1, y1)

Original: func_0898DBE8

- **Behaviour:** `Gu_Scissor(trunc(x0), trunc(y0), trunc(x1 − x0),
  trunc(y1 − y0))`; `Gu_Enable(2)`.

### Font_ResetClip ()

Original: func_0898DC30

- **Behaviour:** `Gu_Scissor(0, 0, 480, 272)`; `Gu_Enable(2)`.

### Font_DrawSprites (font, style, position, colour, align, text, scale) -> bottom

Original: func_0898DC60

- **Description:** draws text as screen sprites (two vertices per glyph).
- **Inputs:** `position`, 2 f32; `colour`, u32; `align`, s32 (1 centre,
  2 right, else left).
- **Output:** f32, the y below the last line.
- **Behaviour:** **[exact]** `s` = `scale` × font scale.
  1. Start x0, y0: align 1: x0 = position.x − (`Font_Measure(font, style,
     text)` × `scale`) × 0.5; align 2: x0 = position.x − `Font_Measure` ×
     `scale`; else x0 = position.x. y0 = position.y + `s` × font field
     0x0C.
  2. `len` = `Lib_StrLength(text)`; `face` = `FontSet_Get`. For page
     p = 0 to 3: `x`, `y` = x0, y0; `mat` = `FontFace_GetMaterial(face,
     p)`; if none, next page. `count` = number of bytes that are not
     space, newline (0x0A), tab (9) or CR (0x0D), have a glyph, and whose
     glyph page is p (the glyph is looked up before the byte is
     tested). If 0, next page.
  3. `Material_Apply(mat, 0)`; `Font_BeginBlend()`; `main` =
     `Gfx_AllocSpriteVertices?(count)`; if font byte 0x16 is set,
     `shadow` = another `Gfx_AllocSpriteVertices?(count)`.
  4. For each byte i: space: `x` += unsigned float(space width) × `s`;
     newline: `x` = x0, `y` += unsigned float(line height) × `s`; CR, tab,
     `#`: nothing. Otherwise `g` = glyph; if none, `x` += unsigned
     float(space width) × `s`. Else: `w` = ((u1 − u0) × texW(mat)) × `s`;
     `h` = ((v1 − v0) × texH(mat)) × `s`; `c` = `colour`. If i ≠ 0: `x` +=
     float(`FontFace_Kerning(face, previous byte, byte)`) × `s` (bytes
     passed as unsigned), and if the byte is 0xA5, `c` = `c` | 0x00FFFFFF
     **[quirk Q-1709]**. If the glyph's page is p: write a sprite: vertex
     1 = (u0 × texW, v0 × texH, `c`, `x`, `y`, z 0xFFFF), vertex 2 = (u1 ×
     texW, v1 × texH, `c`, `x` + `w`, `y` + `h`, 0xFFFF) (texture
     coordinates written only when the material has a texture); if
     shadow, the same into `shadow` at (`x` + d, `y` + d) with d = font
     shadow offset × `s` and colour `c` & 0xFF000000. Then (page match or
     not) `x` += `w`, `x` += signed float(gap) × `s`.
  5. If shadow: `Gfx_DrawSprites(shadow, count, 0xFFFF)`. Then
     `Gfx_DrawSprites(main, count, 0xFFFF)`; `Font_EndBlend()`.
  6. Return `y` + unsigned float(line height) × `s`, where `y` is the
     value left by the pass for page 3: it is reset to y0 at the start of
     every page pass, so it is y0 whenever page 3 has no material or no
     glyphs **[quirk Q-1715]**.

### Font_DrawText3D (font, style, position, topColour, bottomColour, align, italic, shadow, scale, maxWidth, text) -> bottom

Original: func_0898E374

- **Description:** the main text drawer: a gradient quad per glyph, with
  optional italic shear, drop shadow and squeezing to a maximum width.
- **Inputs:** `position`, 3 f32 (z used as depth; not changed); `italic`,
  `shadow`, u8; `maxWidth`, f32 (≤ 0: no limit).
- **Output:** f32, the y below the last line.
- **Behaviour:** **[exact]**
  1. `shear` = 6.0 if `italic` and font byte 0x15 are both non-zero, else
     0.0. `vs` = `scale` × font scale; `hs` = `vs`. `tw` =
     `Font_Measure(font, style, text)` × `scale`. `base` = `vs` × font
     field 0x0C (with this `vs`). If `maxWidth` > 0 and `maxWidth` < `tw`:
     `hs` = `vs` × (`maxWidth` / `tw`).
  2. x0 = position.x; align 1: x0 −= ((`tw` / `vs`) × `hs`) × 0.5; align 2:
     x0 −= (`tw` / `vs`) × `hs`. y0 = position.y + `base`.
  3. `sh` = `shear` × `hs`. For page p = 0 to 3: `x`, `y` = x0, y0; `mat` =
     the page material, skip the page if none; `count` as in
     `Font_DrawSprites`; skip if 0. `Material_Apply(mat, 0)`;
     `Font_BeginBlend()`.
  4. For each byte i: space: `x` += unsigned float(space width) × `hs`;
     newline: `x` = x0, `y` += unsigned float(line height) × `vs`; CR, tab,
     `#`: nothing. Otherwise glyph `g`; if none, `x` += unsigned float(space
     width) × `hs`. Else: `w` = (u1 − u0) × texW(mat); `h` = (v1 − v0) ×
     texH(mat). If i ≠ 0, `x` += float(kerning of the previous and this
     byte, both signed) × `hs`. If the glyph's page is p:
     1. Corners: A = (`x` + `sh`, `y`), B = (`x` + `hs`·`w` + `sh`, `y`), C =
        (`x` + `hs`·`w`, `y` + `h`·`vs`), D = (`x`, `y` + `h`·`vs`); depth =
        position.z (read each time). (B.x is (`x` + `hs`·`w`) + `sh`.)
     2. If font byte 0x16 is set or `shadow` is 8: allocate 4 textured
        screen vertices (`Gfx_AllocStripVertices?(4)`); offset `dx` =
        shadow offset × `hs`, `dy` = shadow offset × `vs`; strip A, B, D,
        C moved by (`dx`, `dy`), UVs (u0, v0), (u1, v0), (u0, v1), (u1,
        v1) times texW/texH, colours `topColour` & 0xFF000000 for A and B,
        `bottomColour` & 0xFF000000 for D and C;
        `Gfx_DrawTexturedStrip(vertices, 4)`.
     3. The glyph itself: 4 vertices, strip A, B, D, C, same UVs,
        `topColour` for A and B, `bottomColour` for D and C;
        `Gfx_DrawTexturedStrip(vertices, 4)`.
     Then (page match or not): `x` += (texW(page 0) × (u1 − u0)) × `hs`
     **[quirk Q-1710]**, then `x` += signed float(gap) × `hs`.
  5. After the bytes: `Font_EndBlend()`.
  6. Return `y` + unsigned float(line height) × `vs`, with `y` as left by
     the pass for page 3 (y0 when that page is skipped, **[quirk
     Q-1715]**).

### Font_DrawNumber (font, style, position, colour, align, italic, shadow, value, scale, commas, digits)

Original: func_0898ED68

- **Description:** draws an integer digit by digit (each digit centred in
  a fixed cell), optionally with thousands separators.
- **Inputs:** `position`, 2 f32; `align`, s32 (0 left, 1 centred);
  `italic`, `shadow`, `commas`, `digits`, u8; `value`, s32.
- **Behaviour:** **[exact]**
  1. Digits 1 to 8: digit 1 = `value` mod 10 (signed remainder); digit k
     (k ≥ 2) = trunc(float(`value`) / 10^(k−1)) mod 10, the power built as
     1.0 × 10 × 10… in f32. `n` = `digits`; if `digits` is 1, `n` = the
     largest k whose digit is > 0 (1 when none).
  2. `s` = `scale` × font scale. `cw` (cell) = ((u1 − u0) × texW + 1.0) ×
     `s` for the glyph of `8`, `kw` = the same for `,`; each 0.0 when the
     glyph is missing (texW read through the glyph's own page).
  3. Left (align 0): for k = `n` down to 1: text = `"%d"` of digit k;
     `Font_DrawText(font, style, cursor, colour, 1, italic, shadow, text,
     scale, −1.0)`; `cursor.x` += `cw`; if `commas` and k − 1 > 0 and (k −
     1) mod 3 = 0: `cursor.x` −= `kw` × 0.5, draw `","` the same way,
     `cursor.x` += `kw`.
  4. Centred (align 1): `t` = 0; for j = 0 to `n` − 1: if `commas` and j >
     0 and j mod 3 = 0, `t` = `t` − `kw` × 0.5 + `kw` × 1.25; `t` += `cw`.
     `cursor.x` −= `t` × 0.5. Then as left, but after a comma `cursor.x` +=
     `kw` × 1.25.
  5. Other `align` values draw nothing **[quirk Q-1711]**. `n` above 8
     reads digits that were never computed **[quirk Q-1712]**.

### Font_DrawTime (font, style, position, colour, align, italic, shadow, minutes, seconds, hundredths, showHundredths, jitter, scale)

Original: func_0898F240

- **Description:** draws `mm:ss` and optionally `.hh` in smaller digits.
- **Inputs:** `minutes`, `seconds`, `hundredths`, `showHundredths`,
  `jitter`, `italic`, `shadow`, u8; `align`, s32 (1 centred, 2 right,
  else left).
- **Behaviour:** **[exact]** `s` = `scale` × font scale.
  1. `d` = ((u1 − u0) × texW + 1.0) × `s` for glyph `5`, and `gh` = (v1 −
     v0) × texH × `s`; `c` = the same width formula for glyph `.`. Missing
     glyphs give 0.0. `W` = (`c` + `d`) + `d`.
  2. `x` = position.x, `y` = position.y. Align 1: `x` = (`x` − `d`) − `W` ×
     0.5, and if `showHundredths`, `x` −= 0.35 × `W` (0.7 × 0.5 computed
     first). Align 2: `x` = (`x` − 2`d`) − `W`, and if `showHundredths`,
     `x` −= 0.7 × `W`.
  3. Draw, each with `Font_DrawText(font, style, cursor, colour, 0,
     italic, shadow, text, scale, −1.0)` and text from `"%d"` (or the
     literal string): `minutes` / 10; `x` += `d`; `minutes` mod 10; `x` +=
     `d`; `":"`; `x` += `c`; `seconds` / 10; `x` += `d`; `seconds` mod 10;
     `x` += `d`.
  4. If `showHundredths`: `y` += `gh` × 0.275; if font byte 0x14 is set,
     `y` −= `s` × 2.0. With scale 0.7 × `scale`: `"."`; `x` += `c` × 0.7;
     `hundredths` / 10; `x` += `d` × 0.7; last digit: if `jitter`, `v` =
     float(`hundredths`) + (r × 2.0 − 1.0) (one draw), converted to an
     unsigned integer (values ≥ 2³¹ via subtracting 2³¹) and taken mod 10
     **[quirk Q-1713]**; else `hundredths` mod 10.

### Time_SetFrameRate (rate)

Original: func_0898F928

- **Behaviour:** **[exact]** `frameRate` = `rate`; `fixedRate` = 1;
  `frameTime` = `nominalFrameTime` = 1.0 / `rate`; `rateFactor` = (50.0 /
  `rate`) × 0.6; `rateFactorInv` = (`rate` / 50.0) × 1.6667 (f32
  0x3FD5566D).

### Time_ClearFixedRate ()

Original: func_0898F99C

- **Behaviour:** `fixedRate` = 0.

### Time_SetFrameTime (t)

Original: func_0898F9A8

- **Behaviour:** **[exact]** `a` = `t` × 30.000002 (f32 0x41F00001);
  `frameTime` = `t`; `rateFactor` = `a`; `rateFactorInv` = 1.0 / `a`;
  `frameRate` = 1.0 / `t`.

### Time_Split (hundredthsTotal, outHours, outMinutes, outSeconds, outHundredths) -> packed

Original: func_0898F9EC

- **Inputs:** u32 count of hundredths of a second; four addresses of u8,
  each may be none.
- **Output:** u32 = hours << 24 | minutes << 16 | seconds << 8 |
  hundredths.
- **Behaviour:** (unsigned arithmetic) `S` = total / 100; `M` = `S` / 60;
  hours = (`M` / 60) mod 60; minutes = `M` mod 60; seconds = `S` mod 60;
  hundredths = total mod 100. Store each (low byte) where the address is
  not none; return the packed word.

### Box_SegmentOverlaps (halfSize, p0, p1) -> overlaps

Original: func_0898FAB4

- **Description:** separating-axis test of a segment against a box
  centred at the origin.
- **Inputs:** `halfSize` (e) and two points, 4 f32 each.
- **Output:** 1 overlap, 0 not.
- **Behaviour:** **[exact]** `m` = p0 + p1 (`Vec_Add`); `D` = p1 − p0
  (`Vec_Sub`); `A` = `Vec4_Abs(m)`, `B` = `Vec4_Abs(D)`. Return 0 at the
  first failing test, in this order:
  1. `A.x` ≤ `B.x` + e.x × 2; 2. `A.z` ≤ `B.z` + e.z × 2; 3. `A.y` ≤ `B.y` +
     e.y × 2.
  4. |`D.y`·p0.z − `D.z`·p0.y| ≤ `B.y`·e.z + `B.z`·e.y.
  5. |`D.z`·p0.x − `D.x`·p0.z| ≤ `B.z`·e.x + `B.x`·e.z.
  6. |`D.x`·p0.y − `D.y`·p0.x| ≤ `B.x`·e.y + `B.y`·e.x.
  Return 1.

### Plane_RayParam (origin, dir, planePoint, normal, outT) -> hit

Original: func_0898FD18

- **Behaviour:** **[exact]** `dn` = `Vec_Dot(dir, normal)`. If −1e−6 ≤
  `dn` ≤ 1e−6 (f32 0x358637BD), return 0. Else `t` =
  (`Vec_Dot(planePoint, normal)` − `Vec_Dot(origin, normal)`) / `dn`;
  store in `outT`; return 1.

### Triangle_RayHit (triangle, origin, dir, outT, oneSided) -> hit

Original: func_0898FDE4

- **Inputs:** `triangle`, three vectors at 0x00, 0x10, 0x20; `oneSided`,
  u8.
- **Behaviour:** **[exact]** `e1` = v1 − v0, `e2` = v2 − v0 (`Vec_Sub`);
  `n` = `Vec_Cross(e1, e2)`; `a` = −`Vec_Dot(dir, n)`; `w` = origin − v0;
  `q` = `Vec_Dot(w, n)`; `c` = `Vec_Cross(w, dir)`; `u` = `Vec_Dot(e2,
  c)`; `v` = −`Vec_Dot(e1, c)` (these are computed only when reached).
  1. One-sided: return 0 if `a` < 1e−6, if `q` < 0, if `a` < `q`, if `v` <
     0, if `u` < 0, or unless `u` + `v` ≤ `a`. Else `outT` = `q` / `a`,
     return 1.
  2. Two-sided: return 0 if −1e−6 < `a` < 1e−6 (precisely: not `a` ≤
     −1e−6 and `a` < 1e−6). If `a` ≤ 0: require `q` ≤ 0 and `a` ≤ `q`;
     else require `q` ≥ 0 and `q` ≤ `a`. Then if `a` < 0: require `v` ≤
     0, `u` ≤ 0 and not (`u` + `v` < `a`); else require `v` ≥ 0, `u` ≥ 0
     and `u` + `v` ≤ `a`. On success `outT` = `q` / `a`, return 1; else
     0.

### Segments2D_Cross (a, b, c, d, outT, outS) -> hit

Original: func_08990148

- **Description:** crossing of segment a→b with segment c→d in 2D (the
  first two floats of each point).
- **Behaviour:** **[exact]** `p` = b − a. `den` = `p.x`·(d.y − c.y) +
  `p.y`·(c.x − d.x); if `den` = 0.0, return 0. `s` = ((a.x − c.x)·`p.y` −
  (a.y − c.y)·`p.x`) / ((d.x − c.x)·`p.y` − (d.y − c.y)·`p.x`); return 0
  if `s` < 0 or not `s` ≤ 1. `t` = ((c.x − a.x)·(d.y − c.y) − (c.y −
  a.y)·(d.x − c.x)) / (`p.x`·(d.y − c.y) − `p.y`·(d.x − c.x)); return 0
  if `t` < 0 or not `t` ≤ 1. `outT` = `t`, `outS` = `s`; return 1.

### SegmentsXZ_Cross (a, b, c, d, outT, outS) -> hit

Original: func_08990278

- **Behaviour:** return `Segments2D_Cross` on the (x, z) pairs of the
  four points (copied into locals), with `outT` and `outS` passed through.

### Glow_DrawOne (glow, growth, near, far)

Original: func_089902E0

- **Description:** draws one glow billboard, faded by its direction and
  grown with distance from the camera.
- **Behaviour:** **[exact]**
  1. `I` = float(intensity u16); `hw`, `hh` = the glow's half width and
     height.
  2. If kind is 1 or 2, `mainView` is not none and its camera (field
     0xF0) is not none: `v` = glow centre − camera position (camera
     0x80, x, y, z); `dist` = `Vec_NormalizeLength(v, v)`. If `dist` >
     `near`: `k` = `growth` + 1.0 when `dist` > `far`, else (`growth` ×
     (`dist` − `near`)) / (`far` − `near`) + 1.0; `hw` ×= `k`, `hh` ×= `k`.
     `dot` = `Vec_Dot(direction, v)`. If `dot` < 0: `I` = −(`dot` × `I`);
     else if `dot` = 0: `I` = 0; else if kind is 2: `I` = `dot` × `I`;
     else `I` = 0.
  3. If `I` ≤ 0, return.
  4. `b` = one billboard from `Gfx_AllocBillboards?(1)`; copy the glow's
     first 0x30 bytes; colour = (colour & 0x00FFFFFF) | (unsigned
     integer of `I` << 24) **[quirk Q-1714]**; half width `hw`, half
     height `hh`; `Gfx_DrawBillboards(b, 1)`.

### Glows_Init (capacity, texture)

Original: func_08990598

- **Behaviour:** `capacity` stored; `glowCount` = 0; `glows` =
  `Heap_Alloc(16, capacity × 0x50)`. For `glowMaterial` then
  `glowMaterialMirror`: `Material_Init`, `Material_SetTexture(…,
  texture)`. Then for each in the same order: `Material_SetBlendFunc(…, 0,
  2, 10, 0, 0x00FFFFFF)` and set its byte 0x11 to 1.

### Glows_Shutdown ()

Original: func_08990680

- **Behaviour:** `Material_Release(glowMaterial)`,
  `Material_Release(glowMaterialMirror)`; if `glows` is not none,
  `Heap_Free(address of glows)`; `capacity` = 0; `glowCount` = 0.

### Glow_Render (kind, position, direction, colour, intensity, size, unused) -> glow

Original: func_089906D4

- **Description:** adds a glow to this frame's list.
- **Inputs:** `kind`, `intensity`, u16 (stored); `size`, f32; the last
  f32 argument is not read.
- **Output:** the new entry, or 0 when the list is full.
- **Behaviour:** if `glowCount` < `capacity` (unsigned): entry =
  `glows` + 0x50 × `glowCount`; `Vec_Normalize(entry + 0x30,
  direction)`; kind, intensity; centre = position (x, y, z); half width =
  half height = `size`; w = 1.0; u0 = v0 = 0.004; u1 = v1 = 0.996; angle
  0.0; colour; water level = `glowWaterLevel`; `glowCount` + 1. Return the
  entry (0 if full).

### Glows_Draw (reflection)

Original: func_089907FC

- **Inputs:** `reflection`, u8.
- **Behaviour:** **[exact]**
  1. If `glowCount` is 0, return.
  2. Remember `depthWrite` and `fogOn`. `Render_SetDepthWrite(0)`;
     `Render_SetFog(0)`. `View_GetFog?(mainView, &a, &b, &c)`;
     `View_SetFog?(mainView, a + 0.6, b, c)`.
  3. `Render_SetDepthFunc(1)` if `reflection`, else 7.
     `Material_Apply(…, 0)` with `glowMaterialMirror` if `reflection`, else
     `glowMaterial`.
     `Gfx_SetWorldMatrix?(identity, 1, 1.0)`.
  4. For each glow i (count re-read): if `reflection`: save its x, y, z,
     w, half height and intensity; set y = level − (y − level) − 3.5
     (`level` = its water level), w = 1.0, half height = 5.0, intensity =
     255; `Glow_DrawOne(glow, glowGrowth, glowNear, glowFar)`; restore the
     saved values. Else `Glow_DrawOne` directly.
  5. `Render_SetDepthFunc(7)`; `Render_SetDepthWrite(saved)`;
     `Render_SetFog(saved)`; `View_SetFog?(mainView, a, b, c)`.

### Glows_Clear ()

Original: func_08990B08

- **Behaviour:** `glowCount` = 0.

### IniPair_Init (pair, key, value) -> pair

Original: func_08990B14

- **Behaviour:** next = 0; key copy = `Mem_AllocFromEnd(Lib_StrLength(key)
  + 1)`; value copy = `Mem_AllocFromEnd(Lib_StrLength(value) + 1)` (both
  allocated before copying); `Lib_StrCopy` each; return `pair`. No
  allocation check.

## Quirks

- **Q-1700, landscape keeps both buffers near a section's centre.** When
  the point is inside a loaded section and within 1/8 of its size of its
  centre (x and z), `WorldStream_ChooseSections` returns the two buffers'
  sections (buffer 0 then buffer 1), whichever holds the current one, so
  nothing new is read.
- **Q-1701, ties favour the second.** The final ordering puts `second`
  first whenever `d1` is not strictly smaller, including equal distances
  (for example two sections both containing the point).
- **Q-1702, last pool position never used.** `Effect_Start` tries pool
  starts 0 to 127 − count only; a run ending at the pool's last record is
  never found.
- **Q-1703, rebuild leaks and ignores the pool.** `Effect_Rebuild`
  allocates new records from the heap without freeing or releasing the old
  ones, even for a pooled effect, and does not check the allocation.
- **Q-1704, stale effect tag.** `Effect_Update` returns while the effect
  is off without setting `emitterTag` back to 1.
- **Q-1705, ignored argument.** `Emitter_Emit` never reads its 4th
  argument (callers pass the effect's box scale).
- **Q-1706, wrong ellipsoid test.** The ellipsoid acceptance uses
  x·x·c0 + x·y·c1 + x·z·c2 instead of x²·c0 + y²·c1 + z²·c2. After 50
  rejections the last offset is used anyway.
- **Q-1707, font release frees through the texture-set word.**
  `Font_Release` passes the font record itself as the reference, so the
  texture-set pointer (word 0) is freed and cleared; the font block itself
  is freed by the caller (`Fonts_Unload`).
- **Q-1708, wrap loop hang.** In `Font_DrawWrapped`, if not even one byte
  fits (`n` = 0) while text remains, `i` never advances and the loop does
  not end. A line of 256 or more bytes overflows the 256-byte buffer.
- **Q-1709, white 0xA5.** `Font_DrawSprites` draws byte 0xA5 with the
  colour's RGB forced to white (alpha kept), except as the first byte.
- **Q-1710, advance from page 0.** `Font_DrawText3D` advances by the glyph
  width measured with page 0's texture width, while the quad uses the
  glyph's own page; fonts whose pages differ in width space glyphs of the
  other pages as if they were on page 0.
- **Q-1711, number alignment.** `Font_DrawNumber` draws nothing for
  `align` ≥ 2, and centred numbers advance 1.25 separator widths after a
  comma where left-aligned ones advance 1.0.
- **Q-1712, more than 8 digits.** `digits` above 8 reads digit slots that
  were never written (stack contents in the original); the engine should
  treat them as undefined and the game never asks for it.
- **Q-1713, jittered last digit.** With `jitter`, the last hundredths digit
  is `hundredths` + (r × 2 − 1), truncated toward zero, taken as an
  unsigned 32-bit integer, mod 10: (`hundredths` − 1) mod 10 when r <
  0.5, else `hundredths` mod 10. For `hundredths` 0, a value in (−1, 0)
  truncates to 0, and exactly −1.0 (r = 0) gives 0xFFFFFFFF, so 5.
- **Q-1715, text bottom from page 3.** `Font_DrawText3D` and
  `Font_DrawSprites` return the y after the pass for atlas page 3; the
  pen is reset at the start of every page pass, so for fonts with fewer
  than 4 pages (all 8-bit fonts) newlines in the text do not move the
  returned bottom.
- **Q-1714, glow alpha overflow.** The glow alpha is the unsigned integer
  of `I` shifted left by 24; an intensity of 256 or more wraps (only the
  low 8 bits survive).

## Open questions

- Outside this page, already specified elsewhere: `WorldStream_Request`,
  `WorldStream_AnimatePass`, `WorldStream_DrawPass`,
  `WorldStream_LoadCommon`, `WorldStream_AllocBuffer` (contacts.md);
  `Pvs_Select`, `Particles_Spawn`, `Particles_HasAttached`
  (particles.md); `FontSet_Get`, `FontSet_Free`, `FontSet_Relocate`,
  `Archive_GetEntryInfo`. Still provisional: `Grid_CellAt?`,
  `Grid_Relocate?`, `Frame_Load`, `Lighting_Apply`, `Rng_PoolFloat?`,
  `TextureSet_Load?`, `TextureSet_Free?`, `Gfx_AllocSpriteVertices?`,
  `Gfx_AllocStripVertices?`, `Gfx_AllocBillboards?`, `View_GetFog?`,
  `View_SetFog?`, `Gfx_SetWorldMatrix?`.
- `effectHook`: `Effect_Notify` calls the word as a function when it is
  not 0. [particles.md](particles.md) lists the same global as
  `emitterSerial`, a counter reset to 0; if anything ever stores a
  non-zero non-function value there, the original would jump to it. To
  reconcile.
- What the effect start flag 0xBD, word 0x7C and u16 0xAC are for; who
  sets `overrideOn`.
- The meaning of `rateFactor` / `rateFactorInv` and `fixedRate` (users are
  elsewhere).
- `WorldStream_ChooseSections`'s "behind" rule (dot product with the vector
  to the current section's centre) is as read; its intent is a guess.
- `Font_DrawSprites` passes kerning bytes unsigned, the other text
  functions signed; only matters for codes ≥ 0x80 with kerning entries.

## Derived from

The functions named on each entry; the float constants decoded from their
bit patterns (0.6 = 0x3F19999A, 1.6667 = 0x3FD5566D, 30.000002 =
0x41F00001, 0.004 = 0x3B83126F, 0.996 = 0x3F7EF9DB, 0.275 = 0x3E8CCCCD, 0.7
= 0x3F333333, 0.999 = 0x3F7FBE77, 1e−6 = 0x358637BD); the strings `%d`,
`,`, `:` and `.`; the font format page; the callers in
[states.md](states.md) and [startup.md](startup.md) for the argument
meanings of `Font_DrawText` and `Font_DrawTime`.
