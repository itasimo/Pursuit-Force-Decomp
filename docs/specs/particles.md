# Particles, scene lighting, visibility grids and the PAK loader

This page covers one stretch of the original's code. Most of it is the
**particle handler**: the pool of 512 particles, the emitters that spawn
them, and how particles are updated and drawn. The same stretch also holds
some smaller helpers that sit next to it:

- applying and loading the **scene light set** of a model (`Lighting_*`);
- the **potentially visible set** loaded from a level's `land.psppvs`
  (`Pvs_*`);
- the **visibility grid** that sorts a model's root nodes into cells and
  culls cells against the view (`Grid_*`, `Cell_*`);
- building, packing and relocating a model's **node list**
  (`NodeList_*`);
- the **PAK archive** object: open, close, hash table set-up, entry
  lookup (`Archive_*`; the lookup helpers are on [files.md](files.md));
- **palette views and palette sets** used to recolour palette textures
  (`PaletteView_*`, `PaletteSet_*`).

One entry per original function. *When* the game calls these belongs to
the pages of their callers ([states.md](states.md) calls the particle
handler each frame).

## Data

All integers are little-endian. "Vector" means four f32 (x, y, z, w),
16 bytes. "Matrix" means 16 f32, row-major, acting on row vectors (rows
0–2 rotation/scale, row 3 translation), as on [math.md](math.md).

### Functions used from other pages

| Name used here | What it does (as far as this page needs) |
|----------------|-------------------------------------------|
| `Heap_Alloc`, `Heap_Free`, `Lib_MemCopy`, `Lib_MemSet`, `Lib_StrCaseCmp`, `Lib_Printf`, `File_Open`, `File_Close`, `File_ReadSectors`, `File_GetInfo`, `File_WaitAll`, `Archive_FindEntry`, `Archive_EntryName`, `Archive_HashName` | see [files.md](files.md) |
| `Mem_Alloc(n)` | `Heap_Alloc(4, n)` ([system.md](system.md)) |
| `Lighting_Enable`, `Lights_SetAmbient`, `Lights_SetSlot`, `Lights_Apply`, `Light_SetDiffuse`, `Light_SetSpecular`, `Light_SetEnabled`, `Light_SetSpecularOn`, `Light_SetSeparateSpecular`, `Light_SetDirection`, `Light_Construct`, `Render_SetFogNear`, `Render_SetFogFar`, `Render_SetFogColour`, `Render_SetFog`, `Render_SetBlend`, `Render_SetDepthWrite`, `Render_SetDepthFunc`, `Render_SetClipPlanes`, `Material_Init`, `Material_Release`, `Material_Apply`, `Material_SetTexture`, `Material_SetBlendFunc` | see [system.md](system.md) |
| `Material_FreeList`, `Matrix_Identity`, `Matrix_Multiply`, `Gfx_DrawQuads3D`, `Gfx_DrawBillboards` | see [audio-draw.md](audio-draw.md) (billboard record layout there) |
| `Mat_TransformVec4`, `Mat_RotateVec`, `Mat_RotationAxis`, `Vec_Add`, `Vec_Sub`, `Vec_Scale`, `Vec_Cross`, `Vec_Normalize`, `Vec_Dot`, `Vec_LengthSq` | see [math.md](math.md) |
| `Mesh_Draw`, `MeshSet_Get` | see [meshes.md](meshes.md) |
| `PatchSet_Get` | see [math.md](math.md) |
| `Texture_BitsPerPixel` | see [platform.md](platform.md) |
| `Gfx_SetWorldMatrix?(m, cameraRelative, scale)` | sets the model matrix (as on [audio-draw.md](audio-draw.md)) |
| `Rng_PoolFloat?(rng)` | next float in [0, 1) from the shared 256-entry random pool, using `rng`'s own cursor (a u32): if cursor + 1 ≥ 256 the cursor is first reduced to its low 8 bits; the result is pool[cursor], then the cursor goes up by 1 |
| `Gfx_AllocQuadVertices?(out, count)` | takes room for `count` quads (0x60 bytes each: four float vertices) from the frame's vertex memory and stores its address in `*out` |
| `View_BoxVisible?(view, min, max, 0, 0, 0.0)` | tests the axis-aligned box `min`–`max` against the view; the result's bit 0x8 means the box is (at least partly) visible |
| `Lib_ConstructArray?(array, count, size, constructor)` | C++ array construction: calls `constructor` on each of `count` elements of `size` bytes |
| `Chunk_Find?(file, type)` | finds the chunk of a loaded effect file with the given type; returns its 16-byte chunk header (0x00: data offset from the file base, 0x08: type, 0x0C: version) or none |
| `Reader_Open?(reader, chunk)`, `Reader_Close?(reader, 0)` | a 12-byte record reader over a chunk: `Reader_Open?` makes the chunk itself the record; closing with 0 frees nothing |
| `LightRec_*?(reader, i)` | read fields of a light chunk (layout below) |
| `NodeRec_*?(reader, i)` | read fields of node record `i` of a node chunk (layout below) |
| `Frame_Init(node, matrix, parent, id, childCount, kind, flag)`, `Frame_SetFadeFar(node, f)`, `Frame_SetFadeStart(node, f)` | set up a scene node object (0xA0 bytes); `Frame_Init` also creates its child table (field 0x9C, capacity byte 0x92), bounds block (field 0x98, 0x80 bytes) and extra block (field 0x94, 0x20 bytes) as its kind needs. `Frame_SetFadeFar` stores into the bounds block's 0x80 and sets/clears a node flag; `Frame_SetFadeStart` stores into the bounds block's 0x84; both do nothing without a bounds block. |
| `Frame_StoredSize(node)`, `Frame_Store(node, dest, base) -> end`, `Frame_Load(node, delta, arg, 0)` | per-node packing helpers of the model code |
| `Reloc_Register?(object, offset)` | records (object, offset) in the packing relocation table if it has room |
| `Grid_AddNode?(grid, node, cell)`, `Grid_CellIndex?(grid, cx, cz)`, `Grid_CellOf?(grid, x, z, cxOut, czOut)`, `Grid_CellPtr?(grid, index)`, `Grid_CellAtXZ?(grid, cx, cz)` | visibility grid helpers (see the grid entries for what this page relies on) |
| `Effect_Release`, `Effect_Stop`, `Effect_Reset`, `Effect_EmitBurst`, `Effect_Update`, `Effect_Rebuild(e, 1)`, `Effect_Start(e, index, params, a, 1, b, c, d, e2) -> ok`, `Emitter_Emit(...)` | methods of the 0xD0-byte emitter record (outside this page) |
| `EffectLib_Release?(lib)`, `EffectLib_Bind?(lib, lib)`, `EffectLib_RegisterBuckets?(lib)` | effect library helpers; `EffectLib_RegisterBuckets?` calls `Particles_AddBucket` for the library's textures |

### PAK archive object (0x3C bytes)

[files.md](files.md) lists the fields its functions use. The full object:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u32 | count | number of entries |
| 0x04 | ptr | memory | heap block holding the header, entry table and name table |
| 0x08 | ptr | entries | `memory` + 0x8C |
| 0x0C | ptr | names | `entries` + 16 × `count` |
| 0x10 | u32 | baseSector | sector of the archive's start in its file |
| 0x14 | ptr | parent | the archive this one is nested in, or none |
| 0x18 | s32 | slot | file slot |
| 0x1C | ptr | buckets | `bucketCount` s32 entry indices, −1 = empty |
| 0x20 | u32 | bucketCount | |
| 0x24 | 0x18 bytes | fileInfo | copy of the file slot record (`File_GetInfo`); its word at 0x0C (object offset 0x30) is the slot's number |

An **entry info** record (filled by `Archive_GetEntryInfo`): 0x00 u32
absolute start sector, 0x04 u32 size in bytes, 0x08 not written, 0x0C u32
the archive's object word 0x30.

`archiveBuffer`: a static 2048-byte buffer the loader reads the first
sector into.

### Scene lighting

| Name | Type | Meaning |
|------|------|---------|
| sceneLights | 4 light objects of 0x30 bytes | constructed before the program starts (`SceneLights_Construct`) |
| lightingApplied | u8 | 1 after `Lighting_Apply`, 0 after `Lighting_Forget`; nothing else reads it |
| sunSpecular | 3 × u8 | red, green, blue of the light set's specular colour, written by `Lighting_Apply`; no reader found |
| unusedLight | light object | constructed before the program starts (`UnusedLight_Construct`); nothing reads it |

**Light set** (0x84 bytes, built by `Lighting_Load`, also the "light
set" records of [game-data.md](game-data.md)):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | count: number of entries (entry 0 = ambient, entries 1… = lights) |
| 0x04 + 0x18·k | entry k | k = 0…3, 0x18 bytes each: |
| … +0x00 | u8 | on |
| … +0x04 | f32[3] | direction |
| … +0x10 | — | not used |
| … +0x14 | u32 | colour 0xAABBGGRR (entry 0: ambient colour) |
| 0x64 | f32[4] | copied from the chunk; not read on this page |
| 0x74 | u32 | fog colour; 0 = no fog |
| 0x78, 0x7C | f32 | fog near, fog far |
| 0x80 | u32 | specular colour of light 1 (0xFFFFFFFF when the chunk has fewer than 5 entries) |

**Light chunk** (read through `Reader_Open?`; the reader's record is the
chunk itself):

| Offset | Type | Accessor | Meaning |
|--------|------|----------|---------|
| 0x00 | u32 | (read directly) | count of light records |
| 0x04, 0x08, 0x0C, 0x10 | f32 | `LightRec_ValueA?`, `LightRec_ValueB?`, `LightRec_ValueC?`, `LightRec_ValueD?` | copied to light set 0x64…0x70 |
| 0x14 | u8 | `LightRec_FogOn?` | fog switch |
| 0x15, 0x16, 0x17 | u8 | `LightRec_FogColour?` | returns 0xFF000000 + (byte 0x17 << 16) + (byte 0x16 << 8) + byte 0x15 |
| 0x18, 0x1C | f32 | `LightRec_FogNear?`, `LightRec_FogFar?` | |
| 0x20 + 0x20·i | record i | | 0x00/0x04/0x08 f32 red, green, blue (`LightRec_Red?`, `_Green?`, `_Blue?`); 0x0C/0x10/0x14 f32 direction (`LightRec_DirX?`, `_DirY?`, `_DirZ?`); 0x18 u8 on (`LightRec_On?`) |

### Potentially visible set (PVS)

The level loader (outside this page) loads `land.psppvs` and calls
`Pvs_Load`; it sets `pvsEnabled` to 1 when the file was found and 0
otherwise.

| Name | Type | Meaning |
|------|------|---------|
| pvsFile | ptr | the loaded file, or none |
| pvsCount | u32 | number of entries |
| pvsEntries | ptr | `pvsFile` + 0x10 |
| pvsCurrent | ptr | the entry chosen by `Pvs_Select`, or none |
| pvsHeaderA, B, C | u32 | file words 0x04, 0x08, 0x0C; never read |
| pvsEnabled | u8 | written by the level loader; read by `Pvs_Current` |

File: 0x00 u32 count, 0x04–0x0F three u32 (above), then `count` entries of
12 bytes sorted by key:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s16 | key A (the grid/area number) |
| 0x02 | s16 | key B (the cell number) |
| 0x04 | u16 | number of visible cells listed |
| 0x06 | — | |
| 0x08 | u32 → ptr | offset from the file start of the list; turned into an address by `Pvs_Load`. The list holds pairs (s16 grid id, s16 cell index), 4 bytes each. |

### Visibility grid (0x64 bytes) and cells (0x30 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00, 0x04 | f32 | originX, originZ | world position of cell (0, 0)'s corner |
| 0x08, 0x0C | s32 | cols, rows | |
| 0x10 | f32 | cellSize | |
| 0x14 | ptr | cells | cols × rows pointers to cells, or none per cell |
| 0x18, 0x1C, 0x20 | ptr, s32, s32 | cellPool, cellPoolSize, cellPoolUsed | cell records (0x30 bytes each) |
| 0x24, 0x28, 0x2C | ptr, s32, s32 | nodeLinks, size, used | 8-byte records |
| 0x30, 0x34, 0x38 | ptr, s32, s32 | outsideNodes, size, used | node pointers |
| 0x3C–0x50 | f32 ×6 | — | set to 0.0 by `Grid_Init` |
| 0x54, 0x58, 0x5C | ptr, s32, s32 | visible, visibleCount, visibleCapacity | cells found visible by `Grid_Cull` |
| 0x60 | s32 | id | −1 after `Grid_Init`; matched against PVS grid ids |

Cell (0x30 bytes): 0x00 min vector, 0x10 max vector, 0x20 u32, 0x24 u8
visible, 0x25 u8 boundsValid, 0x2C u32.

| Name | Type | Meaning |
|------|------|---------|
| gridCameraPos | vector | camera position copied by `Grid_Cull` |
| mainView | ptr | the main view ([states.md](states.md)); field 0xE8 (f32) is its draw distance, field 0xF0 its camera, whose position vector is at camera + 0x80 |

### Node chunk records (0x90 bytes, at chunk + 0x10 + 0x90·i)

| Offset | Type | Accessor | Meaning |
|--------|------|----------|---------|
| 0x00 | matrix | `NodeRec_Matrix?` (returns the address) | local matrix |
| 0x40 | s32 | `NodeRec_Parent?` | parent node index, −1 = root |
| 0x44 | s32 | `NodeRec_Type?` | 1, 4, 5, 7 or other |
| 0x48 | s32 | `NodeRec_Id?` | passed to `Frame_Init` |
| 0x4C/0x50, 0x54/0x58, 0x5C/0x60 | f32 pairs | `NodeRec_RangeX?`, `_RangeY?`, `_RangeZ?` | box: x0/x1, y0/y1, z0/z1 |
| 0x64 | s32 | `NodeRec_ChildCount?` | |
| 0x68 + 4·k | s32 | `NodeRec_Child?(i, k)` | object index of child k, −1 = none |
| 0x78 | s32 | `NodeRec_Group?` | visibility grid number, negative = none |
| 0x7C | s32 | `NodeRec_Cell?` | cell index in that grid, negative = outside |
| 0x80, 0x82, 0x84, 0x86 | u16 | `NodeRec_Word80?` … `NodeRec_Word86?` | copied to the extra block; bit 0 of 0x86 is `Frame_Init`'s flag |
| 0x88, 0x8C | f32 | `NodeRec_ValueB?` (0x88), `NodeRec_ValueA?` (0x8C) | |

Node list (0x10 bytes): 0x00 u32 count, 0x04 ptr to `count` node
pointers (when packed: an offset), 0x08–0x0F not used here.

### Palette views and sets

Palette view (8 bytes): 0x00 s16 `is256` (1: 256 entries, 0: 16),
0x02 u16 `flags` (bit 0: the colours are borrowed, do not free), 0x04 ptr
`colours` (u32 entries). Palette set (8 bytes): 0x00 ptr `items`
(palette views, 8 bytes each), 0x04 u32 `count`. Texture fields used:
0x04 palette pointer, 0x1B `stateDirty` ([platform.md](platform.md)).

### Particle handler globals

| Name | Type | Meaning |
|------|------|---------|
| libCapacity | u32 | size of `libTable` |
| libTable | ptr | `libCapacity` effect-library pointers (none = empty) |
| dynCount | s32 | number of dynamic emitters |
| dynEmitters | ptr | `dynCount` emitter records (0xD0 bytes) |
| bucketCount | u32 | |
| buckets | ptr | `bucketCount` buckets (0x10 bytes, below) |
| bucketsUsed | u32 | buckets registered; counted only |
| pool | ptr | 512 particles (0xA0 bytes each, 0x14000 bytes) |
| freeHead | ptr | first free particle (linked by particle field 0x74) |
| freeCount | u32 | number of free particles |
| material | ptr | the material (0x3C bytes) the particles are drawn with |
| staticSets[8], staticCounts[8], staticOwned[8] | ptr, u32, u8 | loaded static emitter sets |
| current, currentCount | ptr, u32 | the selected static set |
| streamingOn | u8 | set by mission code (outside); enables `Particles_StreamStatic` |
| effectNotifyHook | function or none | cleared by `Particles_Create`; `Effect_Notify` ([effects-text.md](effects-text.md)) calls it when set |
| timeStep | f32 | `frameTime` at `Particles_Create` time; the time step of particle lifetimes |
| emitterTag | u32 | set by the emitter code before it spawns; copied into each new particle |
| particleRng | random cursor | the cursor `Rng_PoolFloat?` uses for particles |
| quadBufferSprites | static billboard records | room for the billboards of one bucket |
| frameRate, frameTime | f32 | see [startup.md](startup.md) |

Bucket (0x10 bytes): 0x00 ptr texture (none = unused bucket), 0x04 ptr
head of its particle list, 0x08 s32 key (1 = additive blending; −1 after
create).

Emitter record (0xD0 bytes) fields used on this page: 0x00 matrix
(rotation rows 0–2, translation 0x30–0x38), 0x40 f32[3] position, 0x70
s32 saved state, 0x74 s32 state (−1 = inactive), 0x84 ptr sub-emitter
table (0x30 bytes per entry), 0x90 f32 activation distance squared, 0xAE
u8, 0xB9 u8 wants-to-emit, 0xBA u8 active, 0xBD u8 held, 0xC0/0xC4/0xC8
s32 parameters.

Effect library fields used: 0x54 u32 (bit 0: has resources to release),
0x58 s32 slot number.

**Particle definition** (field 0x70 of a particle; part of an effect
library):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00, 0x04 | f32 | lifetime (s), lifetime variance |
| 0x08 | f32 | fraction of the lifetime spent going from start to mid values |
| 0x18, 0x1C, 0x20 | f32 | size at start, mid, end |
| 0x24 | f32 | size variance |
| 0x28, 0x2C | f32 | spin, spin variance |
| 0x30 | f32 | start angle range (degrees) |
| 0x3C, 0x40, 0x44 | 4 × u8 each | start, mid, end colour (bytes R, G, B, A) |
| 0x48, 0x4C | f32 | brightness variance, alpha variance |
| 0x50 | ptr | mesh to draw instead of a sprite, or none |
| 0x59, 0x5A | u8 | texture frame columns, rows |
| 0x5B | u8 | orientation: 0 camera-facing sprite, 1 along the velocity, other: along the axis at 0x6C |
| 0x5C | f32 | total animation time (flag 0x4) |
| 0x60 | u32 | flags: 0x2 spin either way, 0x4 random start frame / looping frames, 0x8 attached to the emitter (local coordinates) |
| 0x64 | f32 | gravity factor |
| 0x68 | s32 | sub-emitter index (low 16 bits used as s16 by `Particle_Update`), negative = none |
| 0x6C, 0x70, 0x74 | f32 | fixed axis |
| 0x78 | f32 | velocity stretch (orientation 1) |
| 0x7C | f32 | drag |
| 0x84, 0x88 | f32 | u of the first frame's left and right edge |
| 0x8C, 0x90 | f32 | v of the first frame's top and bottom edge |

**Particle** (0xA0 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | vector | position |
| 0x10 | vector | velocity |
| 0x20, 0x24 | f32 | angle (radians), spin per frame |
| 0x28, 0x2C | f32 | lifetime, time left |
| 0x30, 0x34, 0x38, 0x3C | f32 | size, mid size, end size, size rate |
| 0x40–0x4C | f32 ×4 | rate of red, green, blue, alpha |
| 0x50–0x5C | f32 ×4 | red, green, blue, alpha |
| 0x60–0x63, 0x64–0x67 | u8 ×4 each | mid colour, end colour (R, G, B, A) |
| 0x68, 0x6C | f32 | texture u, v of the current frame |
| 0x70 | ptr | definition |
| 0x74 | ptr | next free particle |
| 0x78 | f32 | frame timer |
| 0x7C | s32 | emitter index |
| 0x80, 0x84 | ptr | previous, next particle in its bucket |
| 0x88, 0x8C | f32 | 1.0, 0.0 (passed to the sub-emitter) |
| 0x90 | f32 | frame duration |
| 0x94 | s32 | phase: 0 start→mid, 1 mid→end, 2 end |
| 0x98 | u32 | tag (render pass mask bits) |
| 0x9C | u8 | 1 = its emitter is dynamic, 0 = static |
| 0x9D | u8 | alive |

## Functions

### NodeList_Pack (list, dest, base) -> end

Original: func_08996BCC

- **Description:** writes a node list and its nodes into a packed memory
  image (used when the model code saves a model image).
- **Inputs:** `list`, a node list; `dest`, where to write; `base`, the
  image start (offsets are relative to it).
- **Output:** the address just past what was written.
- **Reads / changes:** writes at `dest`; the relocation table.
- **Behaviour:**
  1. Copy the 16-byte list header to `dest` (`Lib_MemCopy`). Set the
     copy's pointer field (0x04) to (`dest` + 0x10) − `base`.
  2. `end` = `dest` + 0x10 + 4 × `count`; if `end` is not a multiple of
     16, round it up to the next one.
  3. `offset` = `end` − `base` − 0xA0 (u32). For each index `i` from 0
     while below the list's count (u32, re-read): add
     `Frame_StoredSize(node i)` to `offset`; `Reloc_Register?(node i, offset)`;
     store `offset` in pointer slot `i` of the copy (at `dest` + 0x10 +
     4·i).
  4. For each index from 0 while below the count (re-read):
     `end` = `Frame_Store(node i, end, base)`.
  5. Return `end`.

### NodeList_Relocate (list, delta, arg)

Original: func_08996D00

- **Description:** turns a loaded node list's offsets into addresses.
- **Inputs:** `list`; `delta`, the value added to every offset; `arg`
  passed on.
- **Behaviour:**
  1. If the list's pointer field is 0, do nothing.
  2. Add `delta` to the pointer field. For each index `i` from 0 while
     below the count (u32, re-read): add `delta` to node pointer `i`,
     then `Frame_Load(node i, delta, arg, 0)`.

### NodeList_Build (list, chunk, meshes, patches, grids, extra)

Original: func_08996DB0

- **Description:** builds a model's node hierarchy from its node chunk,
  links each node to its meshes or patches, fills the visibility grids.
- **Inputs:** `list`, a node list to fill; `chunk`, the node chunk;
  `meshes`, a mesh set or none; `patches`, a patch set or none; `grids`,
  the model's grid set (0x00 s32 count, 0x04 pointer to grid pointers)
  or none; `extra`, a pointer stored in each node's extra block.
- **Reads / changes:** the list, the new nodes, the grids; heap.
- **Behaviour:** **[exact]** call order:
  1. `Reader_Open?(reader, chunk)`. `list.count` = the chunk's u32 at 0.
     `list.nodes` = `Heap_Alloc(16, count × 4)` (not cleared).
  2. For each node index `i` from 0 while below `list.count` (u32,
     re-read):
     1. `p` = `NodeRec_Parent?(i)`. Parent node = `list.nodes[p]` if
        `p` ≠ −1, else none. (No check that `p` < `i`; see Q-2013.)
     2. `type` = `NodeRec_Type?(i)`; `kind` = 2 for type 4, 1 for type 1,
        4 for type 7, 3 for type 5, else 0.
     3. Copy the 16 floats of `NodeRec_Matrix?(i)` into a local matrix.
        `n` = `NodeRec_ChildCount?(i)`.
     4. `list.nodes[i]` = `Heap_Alloc(16, 0xA0)`. `Frame_Init(node,
        local matrix, parent node, NodeRec_Id?(i), n, kind,
        NodeRec_Word86?(i) AND 1)`.
     5. If `n` > 0: for `k` from 0 while `k` < `n` (signed):
        `idx` = `NodeRec_Child?(i, k)`. If `idx` = −1 the object is none.
        Otherwise: for type 1, 7 or 5, the object is `MeshSet_Get(meshes,
        idx)` if `meshes` is set, else none; for type 4,
        `PatchSet_Get(patches, idx)` if `patches` is set, else none; any
        other type: none. Then, only if `k` is below the node's u8 at
        0x92, store the object in the node's child table slot `k`.
     6. If the node's bounds block (field 0x98) is set: read
        `NodeRec_RangeX?`, `_RangeY?`, `_RangeZ?` into (x0, x1), (y0, y1),
        (z0, z1); write eight vectors into the block, w = 1.0 each, in
        this order: (x0,y0,z0), (x1,y0,z0), (x1,y1,z0), (x0,y1,z0),
        (x0,y0,z1), (x1,y0,z1), (x1,y1,z1), (x0,y1,z1). Then
        `Frame_SetFadeFar(node, NodeRec_ValueA?(i))` and
        `Frame_SetFadeStart(node, NodeRec_ValueB?(i))`.
     7. If the node's extra block (field 0x94) is set: 0x00 = `extra`;
        u16 0x04, 0x06, 0x08, 0x0A = `NodeRec_Word80?`, `82?`, `84?`,
        `86?`; u16 0x0C = 0; u16 0x0E = the value just stored at 0x06;
        f32 0x10 = float of the u16 at 0x08; f32 0x14 = 1.0; u16 0x18 =
        0. Then again `Frame_SetFadeFar(node, NodeRec_ValueA?(i))` and
        `Frame_SetFadeStart(node, NodeRec_ValueB?(i))`.
  3. If `grids` is set, for each grid number `g` from 0 while below
     `grids.count` (signed, re-read):
     1. `cells` = cols × rows of grid `g` (s32 product). `marks` =
        `Mem_Alloc(cells)`; set its `cells` bytes to 0.
     2. `inCells` = 0, `outside` = 0. For each node record `i` (count
        re-read from the chunk): if `NodeRec_Parent?(i)` = −1 and
        `NodeRec_Group?(i)` = `g`: if `NodeRec_Cell?(i)` ≥ 0, add 1 to
        `inCells` and set `marks[NodeRec_Cell?(i)]` to 1; else add 1 to
        `outside`.
     3. `used` = number of non-zero bytes among the `cells` marks.
        `Heap_Free(address of marks)`.
     4. `Grid_Setup(grid g, used, inCells, outside, 0x80)`.
  4. If `grids` is set, for each node `i` from 0 while below
     `list.count`: if the node's word at 0x80 is 0: `g` =
     `NodeRec_Group?(i)`, `c` = `NodeRec_Cell?(i)`; if `g` ≥ 0,
     `Grid_AddNode?(grid g, node, c)`.
  5. `Reader_Close?(reader, 0)`.

### Lighting_Forget (slot)

Original: func_089975F0

- **Behaviour:**
  1. Set the u32 at `slot` to 0 and `lightingApplied` to 0.

### Lighting_Apply (set, unused) -> nothing

Original: func_08997600

- **Description:** makes a light set the active scene lighting (the
  `Lighting_Apply` of [game-data.md](game-data.md)).
- **Inputs:** `set`, a light set; the second argument is not used.
- **Reads / changes:** `sceneLights`, the light slots, `sunSpecular`,
  fog state, `lightingApplied`.
- **Behaviour:** **[exact]** call order:
  1. `Lighting_Enable(1)`.
  2. If entry 0's `on` byte is non-zero, `Lights_SetAmbient(entry 0
     colour)`, else `Lights_SetAmbient(0)`.
  3. `slot` = 0. For `k` from 1 while `k` < `set.count` (u32, re-read):
     the light object is `sceneLights[slot]` (no bound check):
     1. If entry `k`'s `on` is non-zero: `Light_SetDiffuse(light, entry
        k colour)`. If `k` = 1: `Light_SetSpecularOn(light, 1)`,
        `Light_SetSeparateSpecular(light, 1)`, `Light_SetSpecular(light,
        0x00FFFFFF)`, and store the low three bytes of (`set` word 0x80
        AND 0xFFFFFF) into `sunSpecular` (red = bits 0–7, green 8–15,
        blue 16–23). Then `Light_SetDirection(light, entry k direction)`
        and `Light_SetEnabled(light, 1)`. The light to give the slot is
        `light`.
     2. Otherwise the light to give is none.
     3. `Lights_SetSlot(slot, that light)`; add 1 to `slot`.
  4. If `set` word 0x74 is non-zero: `Render_SetFogNear(f32 0x78)`,
     `Render_SetFogFar(f32 0x7C)`, `Render_SetFogColour(word 0x74)`,
     `Render_SetFog(1)`. Otherwise `Render_SetFog(0)`.
  5. `Lights_Apply()`; `lightingApplied` = 1.

### Lighting_Load (set, chunk)

Original: func_08997808

- **Description:** fills a light set from a model's light chunk.
- **Behaviour:** **[exact]** (all float arithmetic f32):
  1. `Reader_Open?(reader, chunk)`. `set.count` = chunk count.
  2. "Byte of `c`" below means: `x` = `c` × 255.0 if `c` < 1.0, else
     255.0; truncate `x` toward zero to s32 and keep its low 8 bits.
     A colour is 0xFF000000 + (byte of blue << 16) + (byte of green <<
     8) + byte of red.
  3. If `set.count` ≥ 5 (unsigned): `set` word 0x80 = the colour of
     light record 4 (`LightRec_Red?(4)`, `_Green?(4)`, `_Blue?(4)`, read in
     that order); `set.count` = 4. **[quirk Q-2012]** Otherwise word 0x80
     = 0xFFFFFFFF.
  4. For `i` from 0 while below `set.count` (re-read): read red, green,
     blue of record `i` (in that order), store the colour in entry `i`
     colour; entry `i` direction = `LightRec_DirX?(i)`, `_DirY?(i)`,
     `_DirZ?(i)`; entry `i` `on` = `LightRec_On?(i)`.
  5. Words 0x64, 0x68, 0x6C, 0x70 = `LightRec_ValueA?`, `LightRec_ValueB?`, `LightRec_ValueC?`, `LightRec_ValueD?`.
  6. If `LightRec_FogOn?` is non-zero: 0x74 = `LightRec_FogColour?`,
     0x78 = `LightRec_FogNear?`, 0x7C = `LightRec_FogFar?`. Otherwise
     0x74 = 0, 0x78 = 0.0, 0x7C = 0.0.
  7. `Reader_Close?(reader, 0)`.

### SceneLights_Construct ()

Original: func_08997B34

- **Description:** a static constructor run before the program starts.
- **Behaviour:** `Lib_ConstructArray?(sceneLights, 4, 0x30,
  Light_Construct)`.

### Pvs_Load (file)

Original: func_08997B64

- **Behaviour:**
  1. `pvsHeaderA`, `B`, `C` = file words 0x04, 0x08, 0x0C. `pvsCurrent`
     = none. `pvsFile` = `file`; `pvsEntries` = `file` + 0x10; `pvsCount`
     = file word 0x00.
  2. For each entry from 0 while below `pvsCount` (u32, re-read): add
     the address of `file` to its word at 0x08.

### Pvs_Unload (freeFile)

Original: func_08997BF4

- **Inputs:** `freeFile`, u8.
- **Behaviour:**
  1. If `pvsFile` is set: if `freeFile` is non-zero,
     `Heap_Free(address of pvsFile)`; otherwise set `pvsFile` to none.
  2. `pvsCount` = 0, `pvsEntries` = none. `pvsCurrent` is **not**
     cleared **[quirk Q-2017]**.

### Pvs_Find (a, b) -> entry

Original: func_08997C48

- **Description:** binary search of the PVS entries for key (a, b).
- **Inputs:** `a`, `b`: s32.
- **Output:** the entry, or 0.
- **Behaviour:** **[exact]**
  1. If `a` or `b` is negative, or `pvsEntries` is none, or `pvsCount`
     is 0, return 0.
  2. `key` = (`a` << 16) + `b` (u32). `hi` = `pvsCount` − 1, `lo` = 0,
     `mid` = `hi` / 2 (signed, truncated toward zero).
  3. Loop: stop if `mid` = `lo` or `mid` = `hi`. Otherwise `k` = (entry
     `mid`'s s16 A << 16) + entry `mid`'s s16 B sign-extended (u32
     wrap-around). If `k` < `key` (unsigned): `lo` = `mid`; else if `key`
     < `k`: `hi` = `mid`; else stop. After a move, `mid` = (`hi` + `lo`)
     / 2 (signed, truncated).
  4. Return entry `mid` if its A (sign-extended) equals `a` and its B
     (sign-extended) equals `b`; otherwise 0. **[quirk Q-2000]**

### Pvs_Select (a, b)

Original: func_08997D40

- **Behaviour:** `pvsCurrent` = `Pvs_Find(a, b)` (0 stays 0).

### Pvs_Current () -> entry

Original: func_08997D74

- **Behaviour:** return `pvsCurrent` if `pvsEnabled` is non-zero, else 0.

### Archive_BucketCount (n) -> count

Original: func_08997F84

- **Description:** hash table size for `n` archive entries.
- **Behaviour:** **[exact]** `v` = 4 × `n` (u32). Return `v` itself if
  `v` ≥ 10001; else 9973 if `v` ≥ 5001; 4999 if `v` ≥ 2001; 1999 if
  `v` ≥ 1001; 997 if `v` ≥ 501; 499 if `v` ≥ 201; otherwise 241. (All
  comparisons unsigned. `ALL.PAK`, 1626 entries, gets 9973.)

### Archive_Construct (archive) -> archive

Original: func_0899800C

- **Behaviour:** set `count` to 0; return `archive`.

### Archive_Destruct (archive, flags)

Original: func_08998018

- **Description:** C++ destructor. Frees nothing the archive holds.
- **Behaviour:** if `archive` is set and `flags` bit 0 is set, free the
  object itself (`Heap_Free` on a local copy of the pointer).

### Archive_Open (archive, name)

Original: func_08998048

- **Behaviour:** `Archive_OpenIn(archive, none, name)`.

### Archive_Close (archive)

Original: func_08998068

- **Behaviour:**
  1. `Heap_Free(address of buckets)`, then `Heap_Free(address of
     memory)`.
  2. If `parent` is none, `File_Close(slot)`.

### Archive_GetEntryInfo (archive, name, info)

Original: func_0899825C

- **Behaviour:**
  1. `i` = `Archive_FindEntry(archive, name)`.
  2. If `i` ≥ 0: `info` 0x00 = entry `i` start sector + `baseSector`;
     `info` 0x04 = entry `i` size. Otherwise both 0.
  3. Either way `info` 0x0C = the archive's word at 0x30. `info` 0x08 is
     not written.

### Archive_OpenIn (archive, parent, name)

Original: func_089984D4

- **Description:** opens a PAK archive (format on
  [../formats/archives.md](../formats/archives.md)) either as a file or
  as an entry of another archive, and builds its hash table.
- **Behaviour:** **[exact]** order:
  1. `archive.parent` = `parent`.
  2. If `parent` is set: `slot` = `parent.slot`. For `i` from 0 while
     below `parent.count` (re-read): if `Lib_StrCaseCmp(name,
     Archive_EntryName(parent, i))` is 0, `baseSector` = entry `i` start
     sector + `parent.baseSector`, and stop. If no name matches,
     `baseSector` keeps its old value. (The game always passes none.)
  3. Otherwise `baseSector` = 0; `slot` = `File_Open(name)`;
     `File_WaitAll(0)`.
  4. `File_GetInfo(slot, archive + 0x24)`.
     `File_ReadSectors(slot, baseSector, 1, archiveBuffer)`.
  5. The magic word is compared with `"\x02PAK"` but the result is not
     used **[quirk Q-2002]**. `count` = buffer word 0x04.
  6. `size` = 16 × `count` + buffer word 0x08 + 0x8C (u32). If `size` >
     0x800: `size` = ((`size` >> 11) + 1) << 11 (one sector more than
     needed when already a multiple of 0x800).
  7. `memory` = `Heap_Alloc(0x40, size)`; `entries` = `memory` + 0x8C;
     `names` = `entries` + 16 × `count`.
  8. If `size` ≤ 0x800, copy `size` bytes from `archiveBuffer` into
     `memory`. Otherwise copy 0x800 bytes, then
     `File_ReadSectors(slot, baseSector + 1, (size − 0x800) >> 11,
     memory + 0x800)`.
  9. `bucketCount` = `Archive_BucketCount(count)`; `buckets` =
     `Mem_Alloc(bucketCount × 4)`; fill those bytes with 0xFF (all −1).
  10. `warned` = 0. For each entry `i` from 0 while below `count`
      (re-read):
      1. `h` = `Archive_HashName(Archive_EntryName(archive, i))`.
         `b` = `h` mod `bucketCount` (unsigned). If bucket `b` is −1,
         store `i` there. Otherwise `q` = `h` / `bucketCount`
         (unsigned), and repeat `b` = (`b` × `q`) mod `bucketCount`
         (product mod 2^32) until bucket `b` is −1; store `i` there.
         **[quirk Q-2001]**
      2. Replace the entry's start (the PAK byte offset, s32) with it
         divided by 2048, signed, truncated toward zero.
      3. If `warned` is 0: `end` = the new start + (size + 0x7FF) / 2048
         (signed, truncated). If `end` > 0x440F0 (signed): if the start
         < 0x440F0, print with `Lib_Printf`: `"\n"`, a line of 51 `*`
         plus `"\n"`, `"*** PakFile WARNING!\n"`, `"*** File \"%s\"
         crosses layer change!\n"` (the entry's name), the `*` line,
         `"\n"`. Then `warned` = 1 (whether printed or not).

### PaletteView_Init (view, texture)

Original: func_08998874

- **Behaviour:** `colours` = the texture's palette pointer; `is256` = 1
  if `Texture_BitsPerPixel(texture)` = 8, else 0; `flags` = 1
  (borrowed).

### PaletteView_Release (view)

Original: func_089988C0

- **Behaviour:** if `flags` bit 0 is clear, `Heap_Free(address of
  colours)`.

### PaletteView_SetEntry (view, index, colour)

Original: func_089988EC

- **Behaviour:** store `colour` (u32) in `colours[index]` (no check).

### PaletteSet_Free (set)

Original: func_08998900

- **Behaviour:**
  1. If `items` is set: `PaletteView_Release` on each item from 0 while
     below `count` (re-read), then `Heap_Free(address of items)`.
  2. `count` = 0.

### PaletteSet_Relocate (set, base)

Original: func_08998978

- **Behaviour:** add `base` to `items`; then for each item from 0 while
  below `count` (re-read) add `base` to its `colours`.

### PaletteSet_Apply (set, texture, index)

Original: func_089989C8

- **Behaviour:** the texture's palette pointer = item `index`'s
  `colours`; the texture's `stateDirty` = 1.

### Particle_Init (particle, position, velocity, definition, emitter, dynamic, brightness)

Original: func_089989E8

- **Description:** sets up a particle taken from the free list.
- **Inputs:** `position`, `velocity`: vectors; `definition`; `emitter`,
  s32 index; `dynamic`, u8; `brightness`, f32.
- **Reads / changes:** the particle; `particleRng` (up to 9 draws);
  `frameRate`, `frameTime`, `emitterTag`.
- **Behaviour:** **[exact]**: f32 arithmetic in the order written; `r`
  is `Rng_PoolFloat?(particleRng)`, drawn exactly where named; `d` is the
  definition.
  1. prev = next = free link = 0; alive = 1; definition, `dynamic`,
     `emitter` stored; copy the 4 floats of `position` and of
     `velocity`.
  2. Draw `r1`. `life` = `d`.0x00 × (1.0 − `r1` × `d`.0x04). Lifetime =
     time left = `life`.
  3. `frames` = float(cols × rows) (s32 product). Frame duration = frame
     timer = `d`.0x5C / `frames` if flags has 0x4, else `life` /
     `frames`.
  4. 0x88 = 1.0, 0x8C = 0.0, phase = 0.
  5. `inv` = 1.0 / ((`d`.0x08 × `life`) × `frameRate`).
  6. Draw `r2`. With `k` = 1.0 − `r2` × `d`.0x24 (computed afresh for
     each): size = `d`.0x18 × `k`; mid size = `d`.0x1C × `k`; size rate
     = (mid size − size) × `inv`; end size = `d`.0x20 × `k`.
  7. Draw `r3`. Angle = ((`r3` × 2.0 − 1.0) × `d`.0x30) × 0.017453292.
  8. Draw `r4`. If flags has 0x2, draw `r5`; if (`r5` × 2.0 − 1.0) <
     0.0, spin = `d`.0x28 × (`r4` × `d`.0x2C + (−1.0)). In every other
     case spin = `d`.0x28 × (1.0 − `r4` × `d`.0x2C). Then spin = spin ×
     `frameTime`.
  9. Colour floats red, green, blue, alpha = float of the start colour
     bytes (as unsigned). Mid and end colour bytes = the definition's
     bytes.
  10. Draw `r6`; `t` = −`r6`; `f` = `t` × `d`.0x48. **[quirk Q-2014]**
      For red, green, blue: if `t` < 0.0, each float `x` becomes (`x` +
      `x` × `f`) × `brightness`, and each mid/end byte `m` becomes
      trunc((float(`m`) + float(`m`) × `f`) × `brightness`) (low 8 bits
      kept); otherwise `x` becomes (`x` + (255.0 − `x`) × `f`) ×
      `brightness` and `m` becomes trunc((float(`m`) + float(255 − `m`)
      × `f`) × `brightness`). Alpha is not touched here. **[quirk
      Q-2015]**
  11. Draw `r7`; `m` = 1.0 − `r7` × `d`.0x4C. Mid alpha byte =
      trunc(float(byte) × `m`); alpha float = alpha × `m`; end alpha byte
      = trunc(float(byte) × `m`).
  12. Each of the four colour floats that is not ≤ 255.0 becomes 255.0.
      (The original also tests each byte for ≥ 256, which never holds.)
  13. Rates: blue = (float(mid blue) − blue) × `inv`; green = (float(mid
      green) − green) × `inv`; alpha = (float(mid alpha) − alpha) ×
      `inv`; red = (float(mid red) − red) × `inv`.
  14. If (cols ≥ 2 or rows ≥ 2) and flags has 0x4: `du` = `d`.0x88 −
      `d`.0x84, `dv` = `d`.0x90 − `d`.0x8C; draw `r8`: u = `du` ×
      float(trunc(float(cols − 1) × (`r8` + 0.5))); draw `r9`: v = `dv` ×
      float(trunc(float(rows − 1) × (`r9` + 0.5))). **[quirk Q-2016]**
      Otherwise u = `d`.0x84, v = `d`.0x8C.
  15. Tag = `emitterTag`.

### Particle_Update (particle, dt)

Original: func_08999330

- **Description:** one frame of a live particle: lifetime, texture
  animation, colour/size phases, rotation, motion, sub-emitter.
- **Inputs:** `dt`, f32 (the handler passes `timeStep`).
- **Behaviour:** **[exact]** (f32; `d` = definition):
  1. If the particle is not alive, return.
  2. Time left −= `dt`; frame timer −= `dt`.
  3. Texture animation, if cols ≥ 2 or rows ≥ 2, and the frame timer <
     0.0: frame timer = frame duration; `du` = `d`.0x88 − `d`.0x84;
     `old` = u; u = `old` + `du`. If (u + `du`) is not ≤ 1.0: u =
     `d`.0x84; `dv` = `d`.0x90 − `d`.0x8C; v = v + `dv`; if (v + `dv`) is
     not ≤ 1.0: if flags has 0x4, v = `d`.0x8C; otherwise u = `old` and v
     = v − `dv` (the animation stays on its last frame).
  4. If time left < 0.0 and lifetime < 3600.0: alive = 0 and go to step
     10 (lifetimes of 3600 s or more never end).
  5. Phase change. `new` = phase. For each channel in this order — size
     (rate 0x3C, value 0x30, targets mid size / end size), alpha (0x4C,
     0x5C, mid/end alpha byte), red (0x40, 0x50, mid/end red), green
     (0x44, 0x54, …), blue (0x48, 0x58, …) — with byte targets converted
     to float: if the rate < 0.0: if phase = 0 and value < mid target,
     `new` = 1; else if phase = 1 and value < end target, `new` = 2. If
     the rate is not ≤ 0.0 (positive or NaN): if phase = 0 and value is
     not ≤ mid target, `new` = 1; else if phase = 1 and value is not ≤
     end target, `new` = 2. A rate of exactly 0 tests nothing.
  6. If `new` ≠ phase:
     - `new` = 1: size = mid size; alpha, red, green, blue = float of
       the mid bytes. `inv` = 1.0 / (((1.0 − `d`.0x08) × lifetime) ×
       `frameRate`). Size rate = (end size − mid size) × `inv`; alpha
       rate = (float(end alpha) − float(mid alpha)) × `inv`; then blue,
       green, red rates likewise (end minus mid, × `inv`).
     - `new` = 2: size = end size; alpha, red, green, blue = float of the
       end bytes. Rates unchanged **[quirk Q-2007]**.
     Then phase = `new`.
  7. Rotation: angle = angle + spin; `a` = angle × 0.15915494; angle =
     (`a` − float(trunc(`a`))) × 6.2831855.
  8. Motion: velocity y −= (`d`.0x64 × 9.81) × `frameTime`. `tmp` = the
     velocity (4 floats); `Vec_Scale(velocity, tmp, 1.0 − `d`.0x7C ×
     `frameTime`)`; `Vec_Scale(tmp, velocity, frameTime)`;
     `Vec_Add(position, position, tmp)`. **[quirk Q-2008]**
  9. red += red rate, green += green rate, blue += blue rate, alpha +=
     alpha rate, size += size rate.
  10. Sub-emitter (also reached by a particle that just died): `s` =
      `d`.0x68 taken as s16. If `s` ≥ 0 and `e` =
      `Particles_GetEmitter(dynamic, emitter)` is set: `m` = identity
      matrix; its translation = the particle position (x, y, z); if
      flags has 0x8, add the emitter's translation (0x30) to it.
      `Emitter_Emit(e.subEmitters + 0x30 × s, m, address of velocity,
      address of (1.0, 1.0, 1.0), 0, 0, 1.0, 1.0, address of 0x88,
      address of 0x8C, emitter, dynamic)`.

### Particles_Create (libs, emitters, buckets)

Original: func_08999D54

- **Description:** sets up the particle handler (the `Particles_Create` of
  [states.md](states.md); the front end calls it with 32, 32, 32).
- **Behaviour:** **[exact]** order:
  1. `libCapacity` = `libs`, `dynCount` = `emitters`, `bucketCount` =
     `buckets`.
  2. `libTable` = `Mem_Alloc(libs × 4)`; `dynEmitters` =
     `Heap_Alloc(16, emitters × 0xD0)`; `buckets` = `Heap_Alloc(16,
     buckets × 16)`; `bucketsUsed` = 0. Each bucket: texture none, head
     none, key −1.
  3. `pool` = `Heap_Alloc(16, 0x14000)`; `freeHead` = none; `freeCount`
     = 512 **[quirk Q-2010]**. Each particle: alive 0, next none, prev
     none.
  4. Each `libTable` entry (count re-read) = none. The 8 static set
     slots: pointer none, count 0, owned 0. `currentCount` = 0, `current`
     = none.
  5. `Effect_Release` on each dynamic emitter (index below
     `dynCount`, signed).
  6. `streamingOn` = 0; `effectNotifyHook` = none; `timeStep` = `frameTime`.
  7. `material` = `Heap_Alloc(16, 0x3C)`; if not 0, zero its 0x3C
     bytes. `Material_Init(material)` (also when 0); material byte 0x11
     = 1; `Material_FreeList(material)`.

### Particles_Reset ()

Original: func_0899A050

- **Behaviour:** `Particles_StopAll()`. (The `Particles_Reset` of
  [states.md](states.md).)

### Particles_Destroy ()

Original: func_0899A06C

- **Behaviour:** **[exact]** order:
  1. `Material_Release(material)`; free the material through a local
     copy of the pointer: `material` keeps its old value
     **[quirk Q-2011]**.
  2. `Heap_Free(address of buckets)`; `bucketCount` = 0.
     `Heap_Free(address of pool)`; `freeCount` = 0.
  3. `Particles_ReleaseEmitters()`.
  4. `Heap_Free(address of libTable)`, `Heap_Free(address of
     dynEmitters)`. `freeHead` = none; `streamingOn` = 0.
  `libCapacity` and `dynCount` are not reset.

### Particles_Update ()

Original: func_0899A100

- **Description:** per-frame update (`Particles_Update` of
  [states.md](states.md)).
- **Behaviour:** **[exact]**
  1. Unlink dead particles: for each bucket (index below `bucketCount`,
     re-read), walk its list from the head; for each particle `p` (its
     next noted first) that is not alive: if `p.prev` is none, the
     bucket head = `p.next`, else `p.prev.next` = `p.next`; if `p.next`
     is set, `p.next.prev` = `p.prev`; `p.next` = `p.prev` = none.
  2. `freeCount` = 0, `freeHead` = none. For each of the 512 particles
     in pool order: if alive, `Particle_Update(p, timeStep)`; otherwise
     push it on the free list (`p` free link = `freeHead`, `freeHead` =
     `p`) and add 1 to `freeCount`. A particle that dies during this
     pass stays linked until the next frame.
  3. `Particles_UpdateEmitters()`.

### Particles_Spawn (bucket, position, velocity, definition, emitter, dynamic, brightness)

Original: func_0899A268

- **Behaviour:**
  1. If `freeHead` is none or `freeCount` is 0, do nothing.
  2. `p` = `freeHead`; note its free link. `Particle_Init(p, position,
     velocity, definition, emitter, dynamic AND 0xFF, brightness)`.
  3. Bucket `bucket` (no range check): if its head is set, head.prev =
     `p` and `p.next` = head. Head = `p`.
  4. `freeHead` = the noted link; `freeCount` −= 1.

### Particles_KillAll ()

Original: func_0899A350

- **Behaviour:** alive = 0 on all 512 particles (lists untouched).

### Particles_HasAttached (dynamic, emitter) -> 0 or 1

Original: func_0899A384

- **Behaviour:** walk every bucket's list (buckets below `bucketCount`,
  re-read); return 1 at the first particle that is alive, whose dynamic
  byte equals `dynamic` (u8), whose emitter index equals `emitter`, and
  whose definition has flag 0x8 or a sub-emitter index (s32 at 0x68) ≥
  0. Otherwise return 0.

### Particles_KillAttached (dynamic, emitter)

Original: func_0899A434

- **Behaviour:** as `Particles_HasAttached`, but every matching
  particle gets alive = 0 and the walk goes on.

### Particles_AddBucket (texture, key) -> index

Original: func_0899A4E4

- **Behaviour:** find the first bucket whose texture is none (below
  `bucketCount`); set texture = `texture`, key = `key`, head = none; add
  1 to `bucketsUsed`; return its index. If none is free return 0
  **[quirk Q-2009]**.

### EffectLibs_Clear (free)

Original: func_0899A564

- **Inputs:** `free`, u8.
- **Behaviour:** for each `libTable` slot below `libCapacity`
  (re-read): if set: if the library's word 0x54 bit 0 is set,
  `EffectLib_Release?(lib)`; then if `free` is non-zero
  `Heap_Free(address of the slot)`, else the slot = none.

### EffectLibs_Find (id) -> slot

Original: func_0899A628

- **Behaviour:** return the first slot below `libCapacity` holding a
  library whose 0x58 equals `id`; else 0xFFFFFFFF.

### EffectLibs_AddIfAny (lib, slot) -> 0 or 1

Original: func_0899A688

- **Behaviour:** if `lib` is set, `EffectLibs_Add(lib, slot)` and return
  1; else return 0.

### EffectLibs_Add (lib, slot) -> slot

Original: func_0899A6C8

- **Behaviour:** if `slot` < `libCapacity` (unsigned): slot = `lib`;
  `EffectLib_Bind?(lib, lib)`; `EffectLib_RegisterBuckets?(lib)`;
  `lib`.0x58 = `slot`; return `slot`. Otherwise return 0xFFFFFFFF.

### Particles_ReleaseEmitters ()

Original: func_0899A768

- **Behaviour:** `Particles_FreeStaticSets()`, then
  `Particles_StopDynamicEmitters()`.

### Particles_UpdateEmitters ()

Original: func_0899A78C

- **Behaviour:** **[exact]**: `f` below is `freeCount` converted to
  f32 as an unsigned value, re-read each time.
  1. For each dynamic emitter (index below `dynCount`, unsigned,
     re-read): if active (0xBA) and not held (0xBD = 0) and 0xB9 is
     non-zero: if `f` ≤ 102.4, stop this loop and go to step 2;
     otherwise `Effect_Update(e)`, and if `e` is no longer active
     afterwards, `Effect_Stop(e)`.
  2. For each emitter of the current static set (below `currentCount`,
     re-read): if state (0x74) ≥ 0 and 0xB9 is non-zero: if `f` ≤ 102.4,
     return; otherwise `Effect_Update(e)`.

### Particles_GetEmitter (dynamic, index) -> emitter

Original: func_0899A95C

- **Behaviour:** `e` = `dynEmitters[index]` if `dynamic` (u8) is
  non-zero, else `current[index]` (no range check). Return `e` if its
  state (0x74) ≠ −1, else 0.

### Particles_UpdateEmitter (dynamic, index)

Original: func_0899A9D0

- **Behaviour:** the emitter as in `Particles_GetEmitter` (no state
  check); if active (0xBA), `Effect_Update(e)`.

### Particles_BurstEmitter (dynamic, index)

Original: func_0899AA48

- **Behaviour:** the same, calling `Effect_EmitBurst(e)`.

### Particles_SetEmitterMatrix (dynamic, index, matrix, position) -> 0 or 1

Original: func_0899AAC0

- **Behaviour:** if `index` < the count (`dynCount` or `currentCount`,
  unsigned) and the emitter is active: copy the 16 floats of `matrix`
  into the emitter's 0x00, the 3 floats of `position` into 0x40, return
  1. Otherwise return 0.

### Particles_StopDynamicEmitters ()

Original: func_0899AC00

- **Behaviour:** `Effect_Stop` on each active dynamic emitter (index
  below `dynCount`, signed, re-read).

### Particles_SetEmitterParams (dynamic, index, a, b, c)

Original: func_0899AC80

- **Behaviour:** if `index` < the count (unsigned): the emitter's 0xC0,
  0xC4, 0xC8 = `a`, `b`, `c`; byte 0xAE = 1.

### Particles_LoadStaticSet (slotA, slotB, file)

Original: func_0899AD20

- **Description:** loads the position-bound effects of a mission from a
  loaded effect file into two static set slots: `slotA` points into the
  file, `slotB` is a heap copy.
- **Behaviour:** **[exact]**
  1. `chunk` = `Chunk_Find?(file, 0x34)`. If it is set and its version
     (0x0C) is not 1, `Lib_Printf("Particle_Handler::ProcessPosEffects:
     Incorrect Version!\n")` and treat it as none.
  2. If none: `staticCounts[slotA]` = 0, `staticSets[slotA]` = none,
     `staticCounts[slotB]` = 0, `staticSets[slotB]` = none; return.
  3. `data` = (the file's base address, its first word) + chunk offset.
     `staticSets[slotA]` = `data` + `data` word 0; `staticCounts[slotA]`
     = `data` word 4; `staticOwned[slotA]` = 0.
  4. `staticSets[slotB]` = `Heap_Alloc(16, n × 0xD0)` (with `n` = `data`
     word 4); copy `n` × 0xD0 bytes from `staticSets[slotA]`;
     `staticCounts[slotB]` = `n`; `staticOwned[slotB]` = 1.
  5. For each index below `n` (re-read): `Effect_Rebuild(set A entry,
     1)` then `Effect_Rebuild(set B entry, 1)`.

### Particles_SelectStaticSet (n)

Original: func_0899AED0

- **Behaviour:** `currentCount` = `staticCounts[n]`; `current` =
  `staticSets[n]`.

### Particles_StreamStatic ()

Original: func_0899AF08

- **Description:** switches static emitters on and off by distance from
  the camera (`Particles_StreamStatic` of [states.md](states.md)).
- **Behaviour:** **[exact]**
  1. If `streamingOn` is 0, return. `c` = `mainView` camera position.
  2. For each index `i` below `currentCount` (re-read), emitter `e`:
     `d` = `e` translation (0x30–0x38) − `c` (x, y, z).
     - If `e` state = −1: if (`d.x`² + `d.y`²) + `d.z`² < `e`.0x90,
       `Particles_ActivateStatic(i)`.
     - Otherwise if `Vec_LengthSq(d)` is not ≤ `e`.0x90,
       `Particles_DeactivateStatic(i)`.

### Particles_ActivateStatic (index)

Original: func_0899B088

- **Behaviour:** `e` = `current[index]`; state = saved state (0x70);
  `Effect_Reset(e)`.

### Particles_DeactivateStatic (index)

Original: func_0899B0C8

- **Behaviour:** `e` = `current[index]`; state = −1; `Effect_Reset(e)`.

### Particles_StopAll ()

Original: func_0899B108

- **Behaviour:** `Particles_DeactivateStatic(i)` for each `i` below
  `currentCount` (re-read); `Effect_Stop` on each active dynamic
  emitter; `Particles_KillAll()`.

### Particles_FreeStaticSets ()

Original: func_0899B1C4

- **Behaviour:** for each of the 8 slots whose pointer is set:
  `Effect_Stop` on each of its emitters (count re-read); if
  `staticOwned` = 1, `Heap_Free(address of the slot)` and owned = 0,
  else the pointer = none; count = 0. Then `current` = none,
  `currentCount` = 0.

### Particles_StartEmitter (libId, matrix, a, b, c, d, e) -> index

Original: func_0899B2C4

- **Behaviour:** for each dynamic emitter `i` (signed, below `dynCount`,
  re-read) that is not active:
  1. `slot` = `EffectLibs_Find(libId)`; if 0xFFFFFFFF, go on to the next
     emitter.
  2. Build a 0x70-byte parameter block: 0x00 the 16 floats of `matrix`;
     0x40 `libId`; 0x44 `slot`; 0x48 0; 0x4C 500.0; 0x50 3600.0; 0x54
     0.0; 0x58 1.0; 0x5C 1.0; 0x60, 0x64, 0x68 1.0; 0x6C 0x11.
  3. Return `i` if `Effect_Start(emitter i, i, block, a, 1, b AND 0xFF,
     c, d, e)` is non-zero, else −1.
  If no emitter is tried, return −1.

### Particles_StopEmitter (dynamic, index)

Original: func_0899B43C

- **Behaviour:** if `index` < the count (unsigned): if the emitter is
  active, `Effect_Stop(e)`; then `Particles_KillAttached(dynamic AND
  0xFF, index)`.

### Particles_Render (passMask)

Original: func_0899B528

- **Description:** draws all live particles whose tag shares a bit
  with `passMask`, bucket by bucket (`Particles_Render` of
  [states.md](states.md)).
- **Behaviour:** **[exact]** (`up` = (0, 1, 0), `side` = (1, 0, 0)):
  1. `Gfx_AllocQuadVertices?(address of quads, 512)`.
     `Material_Apply(defaultMaterial)`; `Render_SetBlend(1)`;
     `Render_SetDepthWrite(0)`; `Render_SetClipPlanes(1)`;
     `Render_SetDepthFunc(7)`; `Material_SetBlendFunc(material, 0, 2, 3,
     0, 0)`; `additive` = 0. `Gfx_SetWorldMatrix?(identity, 1, 1.0)`.
  2. For each bucket (below `bucketCount`, re-read) whose head is set:
     1. If its key is 1 and `additive` is 0:
        `Material_SetBlendFunc(material, 0, 2, 10, 0, −1)`, `additive` =
        1. If its key is not 1 and `additive` is 1:
        `Material_SetBlendFunc(material, 0, 2, 3, 0, 0)`, `additive` = 0.
     2. If its texture is set: `Material_SetTexture(material, texture)`,
        `Material_Apply(material)`.
     3. `sprites` = 0, `quadCount` = 0. For each particle `p` in the
        list that is alive and whose tag AND `passMask` is non-zero:
        `e` = `Particles_GetEmitter(p.dynamic, p.emitter)`; `d` = its
        definition; "local" means flags has 0x8 and `e` is set; `pos` =
        `p` position (x, y, z).
        - **Mesh** (`d`.0x50 set): `M` = identity. `D` = the velocity if
          orientation = 1, else the axis (0x6C, 0x70, 0x74);
          `Vec_Normalize(D, D)`. If angle ≠ 0.0, `M` =
          `Mat_RotationAxis(D, angle)`. If local: `pos` =
          `Mat_RotateVec(e, pos)` then + `e` translation. `M` row 3 =
          `pos`. `S` = identity with S[0][0], S[1][1], S[2][2] = size;
          `M` = `Matrix_Multiply(M, S)` **[quirk Q-2004]**.
          `Mesh_Draw(d.0x50, M, 0, 1)`.
        - **Sprite** (orientation 0): fill billboard record `sprites` of
          `quadBufferSprites`: half width = half height = size; u0 = u,
          v0 = v, u1 = u + (`d`.0x88 − `d`.0x84), v1 = v + (`d`.0x90 −
          `d`.0x8C); angle; colour = `C` (below). Position: if flags has
          0x8: only if `e` is set, `Mat_RotateVec(e, pos)` + `e`
          translation, w = 1.0 **[quirk Q-2006]**; otherwise `pos`, w =
          1.0. `sprites` += 1.
        - **Quad** (other orientations), into quad `quadCount` of
          `quads` (four vertices of 0x18 bytes: u, v, colour, x, y, z):
          1. `D` = velocity (orientation 1) or the axis;
             `Vec_Normalize(D, D)`. `t` = `Vec_Dot(up, D)`. If `t` ≤
             −0.999 or not < 0.999: `A` = `Vec_Cross(D, side)`; else `A`
             = `Vec_Cross(up, D)`. `R` = `Vec_Normalize(A)`.
          2. `U` = `D` (orientation 1) or `Vec_Normalize(Vec_Cross(D,
             R))`. `R` = `Vec_Scale(R, size)`, `U` = `Vec_Scale(U,
             size)`.
          3. If angle ≠ 0.0: `Mr` = `Mat_RotationAxis(D, angle)`; `R` =
             `Mat_RotateVec(Mr, R)`; `U` = `Mat_RotateVec(Mr, U)`.
          4. `k` = `d`.0x78 for orientation 1, else 0.0. `st` =
             `Vec_Scale(velocity, frameTime × k)` (only used if `k` >
             0.0).
          5. Vertex 0: (`pos` − `R`) + `U` (+ `st` if `k` > 0.0); uv =
             (v, v + `dv`) **[quirk Q-2003]**. Vertex 1: (`pos` + `R`) +
             `U` (+ `st`); uv = (u + `du`, v + `dv`). Vertex 2: (`pos` −
             `R`) − `U`; uv = (u, v). Vertex 3: (`pos` + `R`) − `U`; uv =
             (u + `du`, v). All colours `C`.
          6. If local: each vertex position = `Mat_RotateVec(e,
             position)` + `e` translation.
          7. `quadCount` += 1.
        - `C` = (clamp(trunc alpha) << 24) | (clamp(trunc blue) << 16) |
          (clamp(trunc green) << 8) | clamp(trunc red), each value
          truncated to s32 then limited to 0…255.
     4. Draw the quads in groups of 8: `Gfx_DrawQuads3D(quads + 0x300 ×
        group, min(8, remaining))` **[quirk Q-2005]**, then the sprites:
        `Gfx_DrawBillboards(quadBufferSprites + 0x180 × group, min(8,
        remaining))`.
  3. `Render_SetDepthFunc(7)`, `Render_SetDepthWrite(1)`,
     `Render_SetClipPlanes(0)`, `Render_SetBlend(0)`.

### UnusedLight_Construct ()

Original: func_0899CA08

- **Behaviour:** a static constructor: `Light_Construct(unusedLight)`.

### Cell_Reset (cell)

Original: func_0899CA28

- **Behaviour:** 0x20 = 0, visible = 0, boundsValid = 0, 0x2C = 0.

### Cell_AddPoints (cell, points, count, matrix)

Original: func_0899CA3C

- **Description:** grows a cell's box to contain points.
- **Inputs:** `points`, `count` (s32) vectors; `matrix` or none.
- **Behaviour:** **[exact]** for each point: `q` = `Mat_TransformVec4(
  matrix, point)` if `matrix` is set, else the point. If `boundsValid`
  is 0: min = max = `q` (all 4 floats); `boundsValid` = 1. Otherwise for
  x, y, z separately: if `q` < min, min = `q`; else if `q` is not ≤ max,
  max = `q`.

### Grid_Init (grid, x, z, cols, rows, cellSize)

Original: func_0899CC34

- **Behaviour:** store originX, originZ, cols, rows, cellSize; cellPool
  fields (0x18–0x20) = 0; 0x3C–0x50 = 0.0; cells = none; id = −1.

### Grid_Setup (grid, cellCount, nodeCount, outsideCount, visibleCapacity)

Original: func_0899CC80

- **Behaviour:** **[exact]** order:
  1. If `cells` is set, `Heap_Free(address of cells)`. If `cellPool` is
     set, `Heap_Free(address of cellPool)`.
  2. If `nodeCount` ≤ 0 (signed): set 0x14 and 0x18–0x38 and 0x54–0x5C
     to 0; return.
  3. If `cellCount` > 0: `cellPool` = `Heap_Alloc(4, cellCount × 0x30)`,
     size = `cellCount`, used = 0; else all three 0.
  4. `nodeLinks` = `Mem_Alloc(nodeCount × 8)`, size `nodeCount`, used 0.
  5. If `outsideCount` > 0: `outsideNodes` = `Mem_Alloc(outsideCount ×
     4)`, size, used 0; else all three 0.
  6. `cells` = `Mem_Alloc(cols × rows × 4)`; set each of the cols × rows
     pointers (re-computed each pass) to none.
  7. If `visibleCapacity` > 0: `visible` = `Heap_Alloc(4, capacity ×
     0x30)` (more than the pointers need), capacity stored, count 0;
     else all three 0.

### Grid_Clear (grid)

Original: func_0899CE7C

- **Behaviour:** origin = 0.0, cols = rows = 0, cellSize = 0.0; free
  (`Heap_Free` on the field's address, then 0) `cells`, `nodeLinks`
  (size, used = 0), `cellPool` (size, used = 0), `outsideNodes` (size,
  used = 0), `visible` (count, capacity = 0), in that order.

### Grid_Cull (grid, camera)

Original: func_0899CF48

- **Description:** finds the cells near the camera that the view can
  see, then drops those the PVS says are hidden.
- **Behaviour:** **[exact]**
  1. If `camera` is none, return. `gridCameraPos` = the camera position
     (4 floats at camera + 0x80).
  2. `Grid_CellOf?(grid, pos.x, pos.z, cx, cz)`; `Grid_CellPtr?(grid,
     Grid_CellIndex?(grid, cx, cz))` (result unused).
  3. `r` = trunc(`mainView`.0xE8 / cellSize) + 1. `visibleCount` = 0.
  4. For `x` from `cx` − `r` to `cx` + `r` and, inside, `z` from `cz` −
     `r` to `cz` + `r` (inclusive, signed): `c` = `Grid_CellAtXZ?(grid,
     x, z)`; if set and `View_BoxVisible?(mainView, c.min, c.max, 0, 0,
     0.0)` has bit 0x8: `c.visible` = 1 and, if `visibleCount` <
     `visibleCapacity`, append `c` to `visible`.
  5. `pvs` = `Pvs_Current()`. If set and its cell count (u16) > 0: for
     `i` from 0 while < `visibleCount` (re-read): keep cell `i` if some
     pair `k` (k below the u16 count, re-read) has grid id equal to
     `grid.id` and `Grid_CellPtr?(grid, pair cell index)` = cell `i`.
     Otherwise remove it: `visibleCount` −= 1, cell `i` = the last cell,
     and look at index `i` again.

## Quirks

- **Q-2000 (`Pvs_Find`), the last PVS entry is never found.** The
  search stops as soon as the middle index reaches either bound and then
  only checks the middle entry, so the entry at index `pvsCount` − 1 can
  only be found when it is the only entry. Its cell then counts as
  having no PVS entry. Entries are compared with key B sign-extended, so
  negative B values would also break the ordering.
- **Q-2001 (`Archive_OpenIn`), collision probing can loop for ever.**
  Insertion moves to bucket (`b` × (`h` / `bucketCount`)) mod
  `bucketCount` until it finds an empty one, with no limit. If `h` <
  `bucketCount` the next bucket is 0; if the quotient is 1 it stays
  put; a cycle that never reaches an empty bucket hangs the loader. The
  shipped archives load, so their names avoid this; modified archives
  may not.
- **Q-2002 (`Archive_OpenIn`), magic not checked; extra sector.** A file
  that is not a PAK is used anyway. A header+tables size that is an
  exact multiple of 0x800 (above 0x800) reads one sector more than
  needed.
- **Q-2003 (`Particles_Render`), quad vertex 0 takes v as its u.** The
  first vertex of every oriented quad gets texture u = the particle's v
  instead of u. Visible only when u and v differ (animated or offset
  frames).
- **Q-2004 (`Particles_Render`), mesh particles: position scaled by the
  size.** The translation is put into the matrix before it is
  multiplied by the size scale, so the mesh is drawn at position × size
  (from the world origin). To verify in game.
- **Q-2005 (`Particles_Render`), quad buffer shared by all buckets.**
  The 512 quads are taken once per call and every bucket writes from
  the start of the buffer, while `Gfx_DrawQuads3D` draws from that
  memory (and shifts it in place by the camera origin). Earlier buckets'
  quads may show the later buckets' data when the frame is drawn. To
  verify in game.
- **Q-2006 (`Particles_Render`), attached sprites without an emitter.**
  A sprite particle with flag 0x8 whose emitter is gone keeps whatever
  position the billboard slot held before.
- **Q-2007 (`Particle_Update`), rates keep running in the last phase.**
  Reaching the end values sets them but leaves the mid→end rates in
  place, so size and colour go on changing past the end values until
  the particle dies (colours are clamped only when drawn).
- **Q-2008 (`Particle_Update`), two clocks.** Lifetimes and frame timers
  use `timeStep` (the frame time when the handler was created) while
  motion, gravity, drag and spin use the current `frameTime`.
- **Q-2009 (`Particles_AddBucket`), full table returns bucket 0.** When
  no bucket is free the result is 0, so the texture's particles go into
  bucket 0 and are drawn with its texture. Buckets are never released.
- **Q-2010 (`Particles_Create`), no free list until the first update.**
  `freeCount` starts at 512 but `freeHead` is none, so `Particles_Spawn`
  does nothing until `Particles_Update` has built the list.
- **Q-2011 (`Particles_Destroy`), stale material pointer.** `material`
  still points at the freed record afterwards.
- **Q-2012 (`Lighting_Load`), five or more lights.** The fifth light's
  colour becomes light 1's specular colour and every light after the
  fourth entry is dropped. Colour components below 0.0 wrap (−0.5 gives
  byte 0x81).
- **Q-2013 (`NodeList_Build`), parent after child.** A parent index not
  smaller than the node's own index reads a node pointer not yet set
  (heap contents).
- **Q-2014 (`Particle_Init`), brightness variance only darkens.** The
  random term is negated before use, so the brightening branch runs
  only when the random value is exactly 0.0 (and then changes nothing
  but the `brightness` scale).
- **Q-2015 (`Particle_Init`), colour bytes wrap.** Mid and end colour
  bytes are stored as the low 8 bits of the truncated result, so a
  `brightness` above 1.0 can wrap bright colours to dark ones; the
  ≥ 256 tests that follow can never fire.
- **Q-2016 (`Particle_Init`), random start frame overshoots.** The frame
  index is trunc((n − 1) × (r + 0.5)), which ranges up to about 1.5 ×
  (n − 1), and the frame offset is not added to the first frame's u/v,
  so random start frames can lie beyond the frame grid.
- **Q-2017 (`Pvs_Unload`), current entry kept.** `pvsCurrent` still
  points into the freed file; `Pvs_Current` returns it while
  `pvsEnabled` is set.

## Open questions

- Outside functions named here provisionally: `Rng_PoolFloat?`,
  `Gfx_AllocQuadVertices?`, `View_BoxVisible?`, `Lib_ConstructArray?`,
  `Chunk_Find?`, `Reader_Open?`, `Reader_Close?`, the `LightRec_*?` and
  `NodeRec_*?` accessors, `Frame_Init`, `Frame_SetFadeFar`,
  `Frame_SetFadeStart`, `Frame_StoredSize`, `Frame_Store`, `Frame_Load`,
  `Reloc_Register?`, the `Grid_*?` helpers, the `Emitter_*?` methods,
  the `EffectLib_*?` helpers, `Gfx_SetWorldMatrix?`.
- What `View_BoxVisible?`'s other result bits mean, and the emitter record
  as a whole (0xD0 bytes), belong to the emitter and view pages.
- Who reads `sunSpecular` (written as three bytes; maybe read as part of
  a word)?
- The node object's field 0x80 tested by `NodeList_Build` is taken to
  be its parent (root nodes have 0); to confirm with `Frame_Init`.
- Q-2004 and Q-2005: to check whether shipped effects use mesh
  particles with a size other than 1.0, or quad particles in more than
  one bucket in the same frame.

## Derived from

The functions named on each entry; the strings in the executable (the
PAK warning and the particle handler's version message); the callers of
these functions (model loader, level loader, mission handler, frontend
loader) read only to name arguments; [../formats/archives.md](../formats/archives.md)
for the PAK header.
