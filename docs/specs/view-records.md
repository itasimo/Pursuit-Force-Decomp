# Packed records, texture sets, track building, vertex packing and the view

This page covers a run of small engine modules that sit next to each other
in the original:

- the **record accessors** of packed model/level chunks: node records,
  the light chunk, visibility-grid records, a 0x5C-byte light-definition
  record and mesh records (the callers are on
  [particles.md](particles.md), [models.md](models.md) and
  [meshes.md](meshes.md));
- **texture sets**: a counted table of textures, unpacked from a chunk,
  saved, relocated, freed, and one global set shared by every model;
- the two animation-track functions missing from
  [anim-audio.md](anim-audio.md): `AnimTrack_Build` and
  `AnimTrack_SampleFloatMatrix`;
- `VertexFormat_Write` and `VertexFormat_Read`, which pack and unpack one
  vertex in a vertex format (format object in [platform.md](platform.md));
- the **view** (the "camera record" of [system.md](system.md), the
  `mainView` of [states.md](states.md)): projection, ranges, the
  combined view matrix, box tests and projection of points to the screen;
  and `Gfx_SetWorldMatrix`, which sends a model matrix.

One entry per original function; *when* the game calls them belongs to
the pages of their callers.

## Data

All integers are little-endian. Every float operation on this page is
IEEE single precision ([fidelity.md](fidelity.md)). Matrices are 4 × 4
f32, row-major, acting on row vectors (see [math.md](math.md)): element
`m[r][c]` is at byte `r × 0x10 + c × 4`.

### Record reader

The accessors take a **reader** (12 bytes, opened by `Reader_Open` and
closed by `Reader_Close`, outside this page). The only field used here is
its first word: the address of the chunk data ("the chunk" below). Indexes
are u32; the address arithmetic wraps at 32 bits. No accessor checks an
index against a count.

### Node chunk (records of 0x90 bytes at chunk + 0x10 + 0x90 × i)

The full layout is on [particles.md](particles.md#node-chunk-records-0x90-bytes-at-chunk--0x10--0x90i).
Fields read by entries on this page:

| Offset | Type | Accessor |
|--------|------|----------|
| 0x78 | s32 | `NodeRec_Group` |
| 0x7C | s32 | `NodeRec_Cell` |
| 0x80, 0x82, 0x84, 0x86 | u16 | `NodeRec_Word80`, `NodeRec_Word82`, `NodeRec_Word84`, `NodeRec_Word86` |
| 0x88 | f32 | `NodeRec_ValueB` |
| 0x8C | f32 | `NodeRec_ValueA` |

### Light chunk

The layout is on [particles.md](particles.md) ("Light chunk"). Header
fields at chunk + 0x04 … 0x1C; light record `i` at chunk + 0x20 + 0x20 × i.

### Grid chunk (records of 0x14 bytes at chunk + 0x10 + 0x14 × i)

Read by the builder of the model's grid set (`GridSet_Build`, outside
this page), which passes the five values to `Grid_Init`
([particles.md](particles.md)).

| Offset | Type | Accessor | Meaning |
|--------|------|----------|---------|
| 0x00 | f32 | `GridRec_OriginX` | grid origin x |
| 0x04 | f32 | `GridRec_OriginZ` | grid origin z |
| 0x08 | u32 | `GridRec_Cols` | columns |
| 0x0C | u32 | `GridRec_Rows` | rows |
| 0x10 | f32 | `GridRec_CellSize` | cell size |

### Light-definition chunk (records of 0x5C bytes at chunk + 0x10 + 0x5C × i)

Read by a level loader outside this page, which only takes each record's
address (`LightDefRec_Get`). Its builder reads a type at record + 0x40
(0 to 3) and vectors at 0x10, 0x20 and 0x30; the rest belongs to that
page.

### Mesh chunk (variable-size records from chunk + 0x10)

Records follow each other; each starts with its own size, so record `i`
is found by starting at chunk + 0x10 and, `i` times, adding the u32 at
the current record's offset 0x00 (the counter is compared unsigned).

| Offset | Type | Accessor | Meaning |
|--------|------|----------|---------|
| 0x00 | u32 | — | size of this record in bytes |
| 0x04 | u32 | `MeshRec_VertsPerMorph` | vertices per morph target |
| 0x08 | u32 | `MeshRec_GroupCount` | face groups |
| 0x0C | u32 | `MeshRec_MorphCount` | morph targets |
| 0x10 | u32 | `MeshRec_Flags` | flags (meaning on [meshes.md](meshes.md)) |
| 0x14 | — | — | not read here |
| 0x18, 0x1C | f32 | `MeshRec_RangeX` | x min, x max |
| 0x20, 0x24 | f32 | `MeshRec_RangeY` | y min, y max |
| 0x28, 0x2C | f32 | `MeshRec_RangeZ` | z min, z max |
| 0x30 | 0x38 bytes each | `MeshRec_Vertex` | vertices: VertsPerMorph × MorphCount of them, all morphs in a row (fields on [meshes.md](meshes.md)) |
| after the vertices | variable | `MeshRec_Group` | face groups; group `j` is 0x0C + 4 × (its u32 at +0x04) bytes long |

### Texture set (16 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u32 | count | number of textures |
| 0x04 | ptr | items | array of `count` texture addresses (each a 0x20-byte texture, [platform.md](platform.md)), or 0. In saved data: an offset |
| 0x08 | 8 bytes | — | not used here (copied by `TextureSet_Store`) |

**Saved form** (written by `TextureSet_Store`, read back by
`TextureSet_Load`): the 16-byte set; then the item table (`count` u32
offsets), padded with unwritten entries up to a multiple of 4 entries;
then each texture as `Texture_Serialize` writes it; the whole padded up to
a multiple of 16 bytes.

**Texture chunk** (input of `TextureSet_Unpack`): u32 count at 0x00; the
TGA image of record `i` is found with `TextureSetRec_Tga(reader, i)` (outside
this page).

| Global | Type | Initial | Meaning |
|--------|------|---------|---------|
| globalTextureSet | ptr | 0 | the shared texture set (the vehicle textures loaded at startup), set by `TextureSet_LoadGlobal` |

### Animation

The animation, track, key and curve layouts are on
[anim-audio.md](anim-audio.md#animation). The 16-bit packed float is
described there too; `AnimTrack_Build` is the encoder.

**Source key (0x44 bytes)**, the input of `AnimTrack_Build`:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32 | time in frames |
| 0x04 | matrix (0x40 bytes) | the bone matrix: rotation in rows 0–2, translation x, y, z at 0x34, 0x38, 0x3C (row 3) |

### Generic vertex

The 0x44-byte generic vertex that `VertexFormat_Write` packs and
`VertexFormat_Read` fills is on [meshes.md](meshes.md#generic-vertex-0x44-bytes):
0x00 eight f32 weights, 0x20 f32 position x, y, z, 0x2C f32 normal x, y,
z, 0x38 u32 colour (A << 24 | B << 16 | G << 8 | R), 0x3C f32 U, 0x40 f32
V.

### Vertex format (0x0C bytes)

As on [platform.md](platform.md) (`VertexFormat_Init`): word 0 `stride`
(bytes per vertex, all morph targets together), word 1 `flags`, word 2
the GE vertex type. Flag bits used here:

| Bits | Meaning |
|------|---------|
| 0x0000000F | weight count `n` (compared signed) |
| 0x000000F0 | morph target count `m` |
| 0x00040000 / 0x00080000 | weights 16-bit / float (neither: 8-bit) |
| 0x02000000 / 0x04000000 | texture coordinates 16-bit / float (neither: 8-bit); always present |
| 0x00F00000 | colour present; 0x800000 32-bit, else 0x400000 5551, else 0x200000 4444, else 565 |
| 0x38000000 | normal present; 0x20000000 float, else 0x10000000 16-bit, else 8-bit |
| 0x80000000 / 0x40000000 | position float / 16-bit (neither: no position) |

Within one morph target, the fields come in this order: weights, texture
coordinates, colour, normal, position. "Align to 2/4" means: if the
current address is not a multiple of 2 (4), move it up to the next
multiple. Morph target `k` of vertex `index` starts at
`buffer + index × stride + (stride × k) / m` (u32 product and quotient;
the division is skipped when `k` is 0).

### View (camera record)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | matrix | projection | built by `View_BuildProjection` |
| 0x40 | matrix | viewProjection | `Matrix_Multiply(projection, camera matrix)`, by `View_UpdateMatrix` |
| 0x80–0xBF | — | — | not used on this page |
| 0xC0 | f32 | fov | vertical field of view, radians |
| 0xC4 | f32 | halfFov | `fov` × 0.5 |
| 0xC8 | f32 | aspect | width / height |
| 0xCC, 0xD0 | s32 | viewportX, viewportY | 0, 0 after `View_Init` |
| 0xD4, 0xD8 | u32 | width, height | viewport size |
| 0xDC | u32 | clearDepth | depth written by screen clears ([system.md](system.md)); set by `View_BuildProjection` |
| 0xE0 | u32 | clearColour | 0xAABBGGRR |
| 0xE4 | f32 | near | near clip distance |
| 0xE8 | f32 | drawDistance | default distance limit of `View_TestBox` (the "draw distance" of other pages) |
| 0xEC | f32 | far | far clip distance |
| 0xF0 | ptr | camera | an object whose first 0x40 bytes are a matrix (its position vector is at 0x80, see [states.md](states.md)), or 0 |

Globals read: `screenWidth`, `screenHeight` ([system.md](system.md)),
`cameraOrigin` and `frontFaceFlag` ([audio-draw.md](audio-draw.md)).

### Vector-unit arithmetic

`View_BuildProjection` uses the PSP vector unit's sine, cosine and
division; `View_TestBox` and `Gfx_SetWorldMatrix` use its matrix product,
transform and scale. Where an entry says "vector unit", the engine uses
the `vfpu` module ([fidelity.md](fidelity.md)). The vector unit's sine
and cosine take their angle in quarter turns (an angle `a` in radians is
passed as `a × (2/π)`, with 2/π the unit's single-precision constant).

## Functions

### NodeRec_Group (reader, i) -> s32

Original: func_0899ED3C

- **Description:** visibility grid number of node record `i`.
- **Inputs:** `reader`; `i`, u32.
- **Output:** s32 at record + 0x78 (negative: none).
- **Behaviour:** 1. Return the s32 at chunk + 0x10 + 0x90 × `i` + 0x78.

### NodeRec_Cell (reader, i) -> s32

Original: func_0899ED5C

- **Output:** s32 at record + 0x7C (cell index; negative: outside).
- **Behaviour:** 1. Return the s32 at chunk + 0x10 + 0x90 × `i` + 0x7C.

### NodeRec_Word80 (reader, i) -> u16

Original: func_0899ED7C

- **Output:** the u16 at record + 0x80, zero-extended.
- **Behaviour:** 1. Return the u16 at chunk + 0x10 + 0x90 × `i` + 0x80.

### NodeRec_Word82 (reader, i) -> u16

Original: func_0899ED9C

- **Behaviour:** 1. Return the u16 at chunk + 0x10 + 0x90 × `i` + 0x82,
  zero-extended.

### NodeRec_Word84 (reader, i) -> u16

Original: func_0899EDBC

- **Behaviour:** 1. Return the u16 at chunk + 0x10 + 0x90 × `i` + 0x84,
  zero-extended.

### NodeRec_Word86 (reader, i) -> u16

Original: func_0899EDDC

- **Behaviour:** 1. Return the u16 at chunk + 0x10 + 0x90 × `i` + 0x86,
  zero-extended (bit 0 is the node flag passed to `Frame_Init`).

### NodeRec_ValueA (reader, i) -> f32

Original: func_0899EDFC

- **Behaviour:** 1. Return the f32 at chunk + 0x10 + 0x90 × `i` + 0x8C.

### NodeRec_ValueB (reader, i) -> f32

Original: func_0899EE1C

- **Behaviour:** 1. Return the f32 at chunk + 0x10 + 0x90 × `i` + 0x88.

### LightRec_Red (reader, i) -> f32

Original: func_0899EE3C

- **Description:** red of light record `i` of the light chunk.
- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x00.

### LightRec_Green (reader, i) -> f32

Original: func_0899EE54

- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x04.

### LightRec_Blue (reader, i) -> f32

Original: func_0899EE6C

- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x08.

### LightRec_DirX (reader, i) -> f32

Original: func_0899EE84

- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x0C.

### LightRec_DirY (reader, i) -> f32

Original: func_0899EE9C

- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x10.

### LightRec_DirZ (reader, i) -> f32

Original: func_0899EEB4

- **Behaviour:** 1. Return the f32 at chunk + 0x20 + 0x20 × `i` + 0x14.

### LightRec_On (reader, i) -> u8

Original: func_0899EECC

- **Behaviour:** 1. Return the byte at chunk + 0x20 + 0x20 × `i` + 0x18,
  zero-extended.

### LightRec_ValueA (reader) -> f32

Original: func_0899EEE4

- **Behaviour:** 1. Return the f32 at chunk + 0x04.

### LightRec_ValueB (reader) -> f32

Original: func_0899EEF0

- **Behaviour:** 1. Return the f32 at chunk + 0x08.

### LightRec_ValueC (reader) -> f32

Original: func_0899EEFC

- **Behaviour:** 1. Return the f32 at chunk + 0x0C.

### LightRec_ValueD (reader) -> f32

Original: func_0899EF08

- **Behaviour:** 1. Return the f32 at chunk + 0x10.

### LightRec_FogOn (reader) -> u8

Original: func_0899EF14

- **Behaviour:** 1. Return the byte at chunk + 0x14, zero-extended.

### LightRec_FogColour (reader) -> u32

Original: func_0899EF20

- **Description:** the fog colour as an opaque 0xAABBGGRR word.
- **Behaviour:** 1. Return 0xFF000000 OR (byte at chunk + 0x17) << 16 OR
  (byte at chunk + 0x16) << 8 OR (byte at chunk + 0x15).

### LightRec_FogNear (reader) -> f32

Original: func_0899EF4C

- **Behaviour:** 1. Return the f32 at chunk + 0x18.

### LightRec_FogFar (reader) -> f32

Original: func_0899EF58

- **Behaviour:** 1. Return the f32 at chunk + 0x1C.

### GridRec_OriginX (reader, i) -> f32

Original: func_0899EF64

- **Behaviour:** 1. Return the f32 at chunk + 0x10 + 0x14 × `i` + 0x00.

### GridRec_OriginZ (reader, i) -> f32

Original: func_0899EF84

- **Behaviour:** 1. Return the f32 at chunk + 0x10 + 0x14 × `i` + 0x04.

### GridRec_Cols (reader, i) -> u32

Original: func_0899EFA4

- **Behaviour:** 1. Return the u32 at chunk + 0x10 + 0x14 × `i` + 0x08.

### GridRec_Rows (reader, i) -> u32

Original: func_0899EFC4

- **Behaviour:** 1. Return the u32 at chunk + 0x10 + 0x14 × `i` + 0x0C.

### GridRec_CellSize (reader, i) -> f32

Original: func_0899EFE4

- **Behaviour:** 1. Return the f32 at chunk + 0x10 + 0x14 × `i` + 0x10.

### LightDefRec_Get (reader, i) -> address

Original: func_0899F004

- **Description:** address of record `i` of a light-definition chunk.
- **Output:** chunk + 0x10 + 0x5C × `i` (u32 arithmetic).
- **Behaviour:** 1. Return that address.

### MeshRec_RangeX (reader, i, minOut, maxOut)

Original: func_0899F024

- **Description:** the x bounds of mesh record `i`.
- **Inputs:** `reader`; `i`, u32; `minOut`, `maxOut`, addresses of f32.
- **Output:** none.
- **Behaviour:**
  1. Find record `i` (see "Mesh chunk"); `*minOut` = its f32 at 0x18.
  2. Find record `i` again from the start; `*maxOut` = its f32 at 0x1C.

### MeshRec_RangeY (reader, i, minOut, maxOut)

Original: func_0899F090

- **Behaviour:** as `MeshRec_RangeX` with offsets 0x20 (min) and 0x24
  (max).

### MeshRec_RangeZ (reader, i, minOut, maxOut)

Original: func_0899F0FC

- **Behaviour:** as `MeshRec_RangeX` with offsets 0x28 (min) and 0x2C
  (max).

### MeshRec_Flags (reader, i) -> u32

Original: func_0899F168

- **Behaviour:** 1. Find record `i`; return its u32 at 0x10.

### MeshRec_VertsPerMorph (reader, i) -> u32

Original: func_0899F19C

- **Behaviour:** 1. Find record `i`; return its u32 at 0x04.

### MeshRec_GroupCount (reader, i) -> u32

Original: func_0899F1D0

- **Behaviour:** 1. Find record `i`; return its u32 at 0x08.

### MeshRec_MorphCount (reader, i) -> u32

Original: func_0899F204

- **Behaviour:** 1. Find record `i`; return its u32 at 0x0C.

### MeshRec_Vertex (reader, i, k) -> address

Original: func_0899F238

- **Description:** address of source vertex `k` of mesh record `i`.
- **Inputs:** `k`, u32 (counting the vertices of all morph targets in a
  row).
- **Behaviour:** 1. Find record `i`; return record + 0x30 + 0x38 × `k`
  (u32 arithmetic).

### MeshRec_Group (reader, i, j) -> address

Original: func_0899F27C

- **Description:** address of face group `j` of mesh record `i`.
- **Inputs:** `j`, u32.
- **Behaviour:** **[exact]**
  1. Find record `i`. `p` = record + 0x30 + 0x38 × (u32 at 0x04 × u32 at
     0x0C) (low 32 bits of the product).
  2. `j` times (counter compared unsigned): `p` = `p` + 0x0C + 4 × (the
     u32 at `p` + 0x04).
  3. Return `p`.

### TextureSet_Free (set)

Original: func_0899F300

- **Description:** frees every texture of a set and its table.
- **Inputs:** `set`, a texture set.
- **Output:** none.
- **Reads / changes:** the set; frees heap memory.
- **Behaviour:** **[exact]** order:
  1. If `items` is not 0: for each `i` from 0 while `i` < `count`
     (unsigned, re-read each pass): `Texture_Free(items[i])`, then
     `Heap_Free(address of items[i])`. Then `Heap_Free(address of
     items)`.
  2. `count` = 0 (also when `items` was 0).

### TextureSet_Unpack (set, chunk)

Original: func_0899F388

- **Description:** builds a texture set from a texture chunk, loading
  each TGA image.
- **Inputs:** `set`, a texture set to fill; `chunk`, the chunk data.
- **Output:** none.
- **Reads / changes:** the set; allocates heap memory.
- **Behaviour:** **[exact]** order:
  1. `Reader_Open(reader, chunk)`. `count` = the chunk's u32 at 0x00.
     `items` = `Mem_Alloc(count × 4)` (not checked).
  2. For each `i` from 0 while `i` < `count` (unsigned, re-read):
     `items[i]` = `Mem_Alloc(0x20)` (not checked); then
     `Texture_LoadTga(items[i], TextureSetRec_Tga(reader, i))`.
  3. `Reader_Close(reader, 0)`.

### TextureSet_StoredSize (set) -> u32

Original: func_0899F464

- **Description:** bytes `TextureSet_Store` will write for the set.
- **Output:** u32 size, a multiple of 16.
- **Behaviour:** **[exact]**
  1. `n` = `count` (read once here). `size` = `n` × 4 + 0x10. If `n`
     AND 3 is not 0, add (4 − (`n` AND 3)) × 4.
  2. For each `i` from 0 while `i` < `count` (unsigned, re-read): add
     `Texture_SerializedSize(items[i])`.
  3. If `size` AND 0xF is not 0: `size` = `size` − (`size` AND 0xF) +
     0x10. Return `size`.

### TextureSet_Store (set, out, base) -> end

Original: func_0899F510

- **Description:** writes the set in its saved form at `out`, pointers as
  offsets from `base`.
- **Inputs:** `set`; `out`, destination address; `base`, start of the
  block being saved.
- **Output:** the address after the written data (16-aligned).
- **Reads / changes:** writes memory at `out`; the relocation table
  (through `Texture_Serialize`).
- **Behaviour:** **[exact]** order:
  1. `Lib_MemCopy(out, set, 0x10)`. `table` = `out` + 0x10. Store
     `table` − `base` in `out`'s `items` field.
  2. `n` = `count`; `p` = `table` + `n` × 4; if `n` AND 3 is not 0, add
     (4 − (`n` AND 3)) × 4 to `p`. The padding entries are not written.
  3. For each `i` from 0 while `i` < `count` (unsigned, re-read):
     `p` = `Texture_Serialize(items[i], p, base)`; then `table[i]` =
     `Reloc_Lookup(items[i])` (the saved offset of that texture).
  4. Round `p` up as in `TextureSet_StoredSize` step 3 and return it.

### TextureSet_Load (set, base)

Original: func_0899F610

- **Description:** turns a saved set's offsets back into addresses after
  the block was loaded at `base`.
- **Inputs:** `set` (inside the loaded block); `base`, u32.
- **Output:** none.
- **Behaviour:** **[exact]**
  1. If `items` is 0, do nothing.
  2. Otherwise `items` += `base`; then for each `i` from 0 while `i` <
     `count` (unsigned, re-read): `items[i]` += `base`;
     `Texture_Relocate(items[i], base)`.

### TextureSet_LoadGlobal (set, base)

Original: func_0899F6AC

- **Description:** makes a loaded set the global texture set and
  relocates it.
- **Reads / changes:** `globalTextureSet`.
- **Behaviour:** 1. `globalTextureSet` = `set`. 2. `TextureSet_Load(set,
  base)`.

### TextureSet_GetGlobalItem (index) -> texture

Original: func_0899F6CC

- **Inputs:** `index`, u32.
- **Output:** the texture address, or 0.
- **Behaviour:**
  1. If `globalTextureSet` is 0, return 0.
  2. If `index` < its `count` (unsigned), return `items[index]`; else 0.

### TextureSet_FindGlobal (texture) -> s32

Original: func_0899F710

- **Description:** index of a texture in the global set.
- **Inputs:** `texture`, an address (0 allowed).
- **Output:** s32 index, or −1.
- **Behaviour:** **[exact]**
  1. If `globalTextureSet` is 0, return −1.
  2. `n` = its `count` (read once). For each `i` from 0 while `i` < `n`
     (unsigned): `t` = `items[i]` if `i` < `count` (re-read), else 0; if
     `t` equals `texture`, return `i`.
  3. Return −1.

### TextureSet_GetGlobal () -> set

Original: func_0899F788

- **Behaviour:** 1. Return `globalTextureSet`.

### TextureSet_AddToVramPool (set)

Original: func_0899F794

- **Description:** registers every texture of a set with the VRAM pool.
- **Behaviour:**
  1. For each `i` from 0 while `i` < `count` (unsigned, re-read): `t` =
     `items[i]` if `i` < `count`, else 0; if `t` is not 0,
     `VramPool_Add(t)` ([platform.md](platform.md)).

### AnimTrack_Build (track, keyStorage, source, keyCount, format, curveStorage, curveSource)

Original: func_0899F818

- **Description:** fills one animation track from source keys, encoding
  them as packed or float keys, and copies its curve.
- **Inputs:** `track`, a track record (0x10 bytes); `keyStorage`, where
  the keys go; `source`, the first source key (0x44 bytes each);
  `keyCount`, u32; `format`, u32 (0: packed keys); `curveStorage`,
  `curveSource`, addresses or 0.
- **Output:** none.
- **Reads / changes:** the track, the key storage, the curve storage.
- **Behaviour:** **[exact]** order:
  1. `track.format` = `format`; `track.keys` = `keyStorage`;
     `track.keyCount` = `keyCount`.
  2. For each key `i` from 0 while `i` < `keyCount` (unsigned), with `s`
     = `source` + 0x44 × `i`:
     - **Packed** (`format` 0), destination `d` = `track.keys` + 0x10 ×
       `i`: write, in this order, `pack(s.translationX)` to `d` + 0x08,
       `pack(s.translationY)` to + 0x0A, `pack(s.translationZ)` to + 0x0C,
       `pack(s.time)` to + 0x0E. Then `Quat_FromMatrix(q, s + 0x04)` into
       a local quaternion and write `pack(q.x)`, `pack(q.y)`, `pack(q.z)`,
       `pack(q.w)` to + 0x00, + 0x02, + 0x04, + 0x06.
     - **Float** (any other `format`), destination `d` = `track.keys` +
       0x20 × `i`: copy translation x, y, z to `d` + 0x10, 0x14, 0x18 and
       the time to `d` + 0x1C; then `Quat_FromMatrix(d, s + 0x04)` (the
       quaternion lands at `d` + 0x00).
  3. If `curveStorage` and `curveSource` are both not 0: `track.curve` =
     `curveStorage`; `Lib_MemCopy(curveStorage, curveSource,
     track.keyCount × 8)`. Otherwise `track.curve` = 0.
- **pack(v)** (16-bit packed float, the inverse of the decoding on
  [anim-audio.md](anim-audio.md)) **[quirk Q-2200]**:
  1. If `v` = 0.0 (this includes −0.0), the result is 0.
  2. Otherwise, with `bits` the IEEE pattern of `v`: `e` = ((`bits` >>
     23) AND 0xFF) − 127 + 31 (signed); if `e` < 0, `e` = 0; if `e` ≥ 64,
     `e` = 63. The result is (sign bit of `v`) << 15 OR `e` << 9 OR
     ((`bits` AND 0x7FFFFF) >> 14), taken as u16. The mantissa is
     truncated, not rounded.

### AnimTrack_SampleFloatMatrix (anim, matrixOut, track, time)

Original: func_0899FE4C

- **Description:** samples a track of float keys straight into a bone
  matrix.
- **Inputs:** `anim`; `matrixOut`, 0x40 bytes; `track`, u32 index into
  `anim.tracks`; `time`, f32.
- **Output:** none.
- **Reads / changes:** writes `matrixOut` (rotation rows through
  `Quat_ToMatrix`, and offsets 0x30, 0x34, 0x38).
- **Behaviour:**
  1. Walk the keys (float keys, 0x20 bytes) of the track from the first,
     remembering the previous key (none at the start), while the index is
     below `keyCount` (unsigned, read once): if **not** (key time ≤
     `time`), stop (also on a NaN `time`); if key time = `time`,
     `Quat_ToMatrix(key, matrixOut)` and copy the key's translation x, y,
     z to `matrixOut` + 0x30, 0x34, 0x38; return. Otherwise the key
     becomes the previous key.
  2. `cur` = the key the walk stopped at, or the last key after a full
     walk; `prev` = the previous key (after a full walk, both are the
     last key).
  3. If `prev` is the same as `cur`: build the matrix from `cur` as in
     step 1 and return.
  4. **[exact]** Otherwise `f` = (`time` − `prev.time`) / (`cur.time` −
     `prev.time`). Copy `prev`'s rotation and translation into a local
     key `L`. `Quat_Slerp(L rotation, prev rotation, cur rotation, f)`.
     Then for x, y, z: `t` = `L.t` + ((`cur.t` − `prev.t`) × `f`), all
     three computed before anything is stored. `Quat_ToMatrix(L,
     matrixOut)`, then store the three `t` at 0x30, 0x34, 0x38.
  5. A time before the first key, or a track with no keys, reads its
     previous key from address 0, as in the other samplers
     **[quirk Q-701]**.

### VertexFormat_Write (format, buffer, index, morph, vertex)

Original: func_089B7368

- **Description:** packs a generic vertex into morph target `morph` of
  vertex `index` of a vertex buffer, in the layout of `format`.
- **Inputs:** `format`, a vertex format; `buffer`, address; `index`, s32;
  `morph`, u32; `vertex`, a generic vertex.
- **Output:** none.
- **Reads / changes:** writes the buffer.
- **Behaviour:** **[exact]** `p` starts at the morph target's address
  (see "Vertex format"; quirk Q-2202 for `m` = 0). Conversions "× k, s16"
  mean truncate-toward-zero(f32(`value` × k)) and store its low 16 bits;
  "× k, s8" the same with the low 8 bits. Then:
  1. **Weights**, if `n` > 0 (signed): float: align to 4, store the first
     `n` weights as f32; 16-bit: align to 2, each × 32767.0, s16; 8-bit:
     no alignment, each × 127.0, s8.
  2. **Texture coordinates** (always): float: align to 4, store U then V
     as f32 (no clamping). 16-bit: clamp U, then V, to [0, 1] as follows:
     if not (value ≤ 1.0) it becomes 1.0 (also NaN); else if value < 0.0
     it becomes 0.0. Align to 2, store U × 32768.0 and V × 32768.0, s16
     (1.0 gives 0x8000). 8-bit: same clamping, no alignment, × 128.0, s8
     (1.0 gives 0x80).
  3. **Colour**, if any of 0xF00000, with `c` the vertex colour and R, G,
     B, A its bytes: 32-bit: align to 4, store `c`. 5551: align to 2,
     store u16 (A >> 7) << 15 | (B >> 3) << 10 | (G >> 3) << 5 | (R >>
     3). 4444: align to 2, store (A >> 4) << 12 | (B >> 4) << 8 | (G >>
     4) << 4 | (R >> 4). 565: align to 2, store (B >> 3) << 11 | (G >> 2)
     << 5 | (R >> 3).
  4. **Normal**, if any of 0x38000000: float: align to 4, store x, y, z.
     16-bit: align to 2, x, y, z × 32767.0, s16. 8-bit: no alignment, ×
     127.0, s8.
  5. **Position**: float (0x80000000): align to 4, store x, y, z. Else
     16-bit (0x40000000): align to 2, x, y, z × 32767.0, s16. Else
     nothing.

### VertexFormat_Read (format, buffer, index, morph, vertex)

Original: func_089B7A3C

- **Description:** the reverse of `VertexFormat_Write`: unpacks morph
  target `morph` of vertex `index` into a generic vertex.
- **Inputs:** as `VertexFormat_Write`; `vertex` is written.
- **Output:** none.
- **Behaviour:** **[exact]** same start address, field order and
  alignment as `VertexFormat_Write`. Integer → float conversions are
  exact (single precision), then:
  1. **Weights** (`n` > 0): float: copy `n` f32. 16-bit: each u16 (read
     unsigned) / 32767.0. 8-bit: each u8 / 127.0. Weights beyond `n` are
     not written.
  2. **Texture coordinates**: float: copy U, V. 16-bit: each u16 ×
     (1/32768) (exactly 2^−15). 8-bit: each u8 × (1/128).
  3. **Colour** (if any of 0xF00000), written as a 32-bit word to the
     vertex colour: 32-bit: copy. 5551, from u16 `w`: A = ((`w` >> 15)
     AND 1) << 7, B = ((`w` >> 10) AND 0x1F) << 3, G = ((`w` >> 5) AND
     0x1F) << 3, R = (`w` AND 0x1F) << 3. 4444: A = ((`w` >> 12) AND 0xF)
     << 4, B = ((`w` >> 8) AND 0xF) << 4, G = ((`w` >> 4) AND 0xF) << 4,
     R = (`w` AND 0xF) << 4. 565: A = 0xFF, B = ((`w` >> 11) AND 0x1F) <<
     3, G = ((`w` >> 5) AND 0x3F) << 2, R = (`w` AND 0x1F) << 3. The word
     is A << 24 | B << 16 | G << 8 | R. **[quirk Q-2201]** If no colour
     flag is set the vertex colour is left unchanged.
  4. **Normal** (if any of 0x38000000): float: copy x, y, z. 16-bit: each
     s16 (signed) / 32767.0. 8-bit: each s8 (signed) / 127.0.
  5. **Position**: float: copy x, y, z. 16-bit: each s16 / 32767.0.
     Neither flag: left unchanged.

### View_BuildProjection (view)

Original: func_089B80D8

- **Description:** rebuilds the projection matrix from the view's field
  of view, aspect and clip distances, sends it to the GE, sets the clear
  depth, and refreshes the combined matrix.
- **Inputs:** `view`.
- **Output:** none.
- **Reads / changes:** `halfFov`, `aspect`, `near`, `far`, `camera`;
  writes `projection`, `clearDepth`, and (through `View_UpdateMatrix`)
  `viewProjection`; graphics state.
- **Behaviour:** **[exact]** with the vector unit:
  1. `a` = `halfFov` × (2/π) (the angle in quarter turns). `s` =
     sin(`a`), `c` = cos(`a`) (vector unit). `k` = `c` / `s`.
  2. `projection` = identity, then: [0][0] = `k` / `aspect`; [1][1] =
     `k`; [2][3] = −1.0; `d` = `far` − `near`; [2][2] = −(`far` / `d`);
     [3][2] = [2][2] × `near`; [3][3] = 0.0. Every other element is 0.0.
     Store the 16 floats at offset 0x00.
  3. Transform the row vector (0, 0, `far`, 1) by `projection` (vector
     unit) and take `z` = result.z / result.w. **[quirk Q-2203]**
  4. `Gu_SetMatrix(0, projection)` (0 = projection matrix).
  5. Convert `z` to u32: if `z` < 2^31 (2147483648.0), truncate toward
     zero to s32; otherwise truncate (`z` − 2^31) and add 0x80000000 (a
     NaN takes this second path). Shift the result left by 4 (u32) and
     store it in `clearDepth`.
  6. If `camera` is not 0, `View_UpdateMatrix(view)`.

On PC the projection is handed to the renderer instead of the GE; the
GE's depth convention (see `Render_SetCamera` on [system.md](system.md))
decides what `clearDepth` means.

### View_Init (view)

Original: func_089B81FC

- **Description:** sets a view to the defaults and builds its projection.
- **Reads / changes:** all fields from 0xC0 to 0xF0; `screenWidth`,
  `screenHeight` (read).
- **Behaviour:**
  1. `viewportX` = 0, `viewportY` = 0, `width` = `screenWidth`, `height`
     = `screenHeight`.
  2. `fov` = 0.7853982 (f32 0x3F490FDB); `halfFov` = `fov` × 0.5;
     `camera` = 0; `aspect` = 1.7777778 (0x3FE38E39); `near` = 5.0;
     `drawDistance` = 500.0; `far` = 4096.0; `clearColour` =
     0xFF000000.
  3. `View_BuildProjection(view)`.

### View_TestBox (view, points, count, matrix, distanceOut, distance) -> flags

Original: func_089B829C

- **Description:** transforms a set of points to clip space and tells
  whether they can be on screen, how near they are, and a few detail
  hints.
- **Inputs:** `view`; `points`, `count` (u32) 4-float vectors (16 bytes
  each; their w is used as given); `matrix`, a model matrix or 0;
  `distanceOut`, address of an f32 or 0; `distance`, f32 (≤ 0.0: use
  the view's `drawDistance`).
- **Output:** u32 flags: 0x8 at least partly inside; 0x10 some point is
  in front of the near plane (behind the camera); 0x20, 0x40, 0x80 depth
  hints; 0x100 no point is beyond the far limit.
- **Reads / changes:** `viewProjection`, `near`, `drawDistance`; writes
  `*distanceOut`.
- **Behaviour:** **[exact]**
  1. `far` = `distance`; if `distance` ≤ 0.0, `far` = `drawDistance`.
     `nearest` = 10000.0; `any` = 0; `all` = 0xFFFFFFFF; `result` = 0.
  2. `M` = `matrix` × `viewProjection` (vector unit matrix product, same
     convention as `Matrix_Multiply`) if `matrix` is not 0, else
     `viewProjection`.
  3. For each point `i` from 0 while `i` < `count` (unsigned): (x, y, z,
     w) = point × `M` (vector unit).
     1. If `w` = 0.0 (±0): `any` |= 0xFF; `all` &= 0xFF; next point.
        **[quirk Q-2204]**
     2. Depth hints: if not (`z` ≤ −100.0), `result` |= 0x20; else if not
        (`z` ≤ −150.0), `result` |= 0x40; else if not (`z` ≤ −200.0),
        `result` |= 0x80.
     3. If −`z` < `nearest`, `nearest` = −`z`.
     4. `r` = −1.0 / `w`. `zz` = −((`z` + `near`) / (`far` − `near`)).
        `sx` = `x` × `r`; `sy` = `y` × `r`.
     5. `code` = 0. If `zz` < 0.0: `code` = 0x10 and `sx`, `sy` are
        negated. Else if not (`zz` ≤ 1.0): `code` = 0x20.
     6. If `sx` < −1.0, `code` |= 1; else if not (`sx` ≤ 1.0), `code` |=
        2. If `sy` < −1.0, `code` |= 4; else if not (`sy` ≤ 1.0), `code`
        |= 8.
     7. `any` |= `code`; `all` &= `code`.
  4. If `all` is 0: `result` |= 0x8; if `any` AND 0x10, `result` |= 0x10;
     if `any` AND 0x20 is 0, `result` |= 0x100.
  5. If `distanceOut` is not 0, `*distanceOut` = `nearest`. Return
     `result`. With `count` 0 the result is 0 and the distance 10000.0.

### View_BoxVisible (view, min, max, matrix, distanceOut, distance) -> flags

Original: func_089B8500

- **Description:** `View_TestBox` on the eight corners of an axis-aligned
  box.
- **Inputs:** `min`, `max`: 3-float vectors; the rest as
  `View_TestBox`.
- **Output:** the result of `View_TestBox`.
- **Behaviour:**
  1. Build eight points (x, y, z, 1.0), in this order: (minX, minY, minZ),
     (maxX, minY, minZ), (minX, maxY, minZ), (maxX, maxY, minZ), (minX,
     minY, maxZ), (maxX, minY, maxZ), (minX, maxY, maxZ), (maxX, maxY,
     maxZ).
  2. Return `View_TestBox(view, points, 8, matrix, distanceOut,
     distance)`.

### View_SetRanges (view, near, drawDistance, far)

Original: func_089B85C0

- **Description:** sets the near clip distance, the draw distance and the
  far clip distance, then rebuilds the projection.
- **Inputs:** three f32.
- **Behaviour:** 1. Store `near`, `drawDistance`, `far`. 2.
  `View_BuildProjection(view)`.

### View_GetRanges (view, nearOut, drawDistanceOut, farOut)

Original: func_089B85E4

- **Behaviour:** 1. `*nearOut` = `near`; `*drawDistanceOut` =
  `drawDistance`; `*farOut` = `far`.

### View_SetCamera (view, camera)

Original: func_089B8600

- **Behaviour:** 1. `view.camera` = `camera`. 2.
  `View_UpdateMatrix(view)`.

### View_SetClearColour (view, colour)

Original: func_089B861C

- **Inputs:** `colour`, u32 0xAABBGGRR.
- **Behaviour:** 1. `clearColour` = `colour`.

### View_SetFov (view, fov)

Original: func_089B8624

- **Inputs:** `fov`, f32 radians.
- **Behaviour:** 1. `view.fov` = `fov`; `halfFov` = `fov` × 0.5. 2.
  `View_BuildProjection(view)`.

### View_SetAspect (view, aspect)

Original: func_089B8650

- **Behaviour:** 1. `view.aspect` = `aspect`. 2.
  `View_BuildProjection(view)`.

### View_UpdateMatrix (view)

Original: func_089B866C

- **Description:** recomputes the combined matrix from the projection
  and the camera.
- **Behaviour:** 1. If `camera` is not 0:
  `Matrix_Multiply(viewProjection, projection, camera)` (the camera's
  first 0x40 bytes as a matrix). Otherwise nothing.

### View_ProjectPoint (view, point, out)

Original: func_089B869C

- **Description:** projects a world point to screen pixels and a depth
  value.
- **Inputs:** `point`, 3-float vector; `out`, 3 floats.
- **Output:** none (writes `out`).
- **Reads / changes:** `viewProjection`, `width`, `height`,
  `frontFaceFlag`.
- **Behaviour:** **[exact]**
  1. `t` = `Mat_TransformVec4(viewProjection, (point.x, point.y,
     point.z, 1.0))`.
  2. `s` = −1.0 / `t.w`. `Vec_Scale(t, t, s)` (x, y, z only).
  3. `hw` = `width` >> 1, `hh` = `height` >> 1 (u32, read once), as
     floats. `x` = `t.x` × `hw`; `y` = `t.y` × `hh`.
  4. If `frontFaceFlag` (u8) is not 0, `x` = −`x`.
  5. `x` = `x` + `hw`; `y` = `y` + `hh`.
  6. `out[0]` = `x`; `out[1]` = float(`height`, read again, unsigned) −
     `y`; `out[2]` = (`s` × 2.0) × 65536.0.

### Gfx_SetWorldMatrix (matrix, cameraRelative, scale)

Original: func_089B8820

- **Description:** sends a model matrix to the GE, scaled and optionally
  moved relative to the camera origin.
- **Inputs:** `matrix`; `cameraRelative`, u8 (only the low 8 bits of the
  argument count); `scale`, f32.
- **Output:** none.
- **Reads / changes:** `cameraOrigin`; graphics state.
- **Behaviour:** **[exact]** into a local matrix `L`:
  1. For rows 0–2 and columns 0–2: `L[r][c]` = `matrix[r][c]` × `scale`.
  2. Column 3 (`L[0..3][3]`) = `matrix[0..3][3]` unchanged.
  3. Row 3, columns 0–2: if `cameraRelative` is not 0, `matrix[3][c]` −
     `cameraOrigin`[c]; else `matrix[3][c]`.
  4. `Gu_SetMatrix(2, L)` (2 = model matrix).

## Quirks

- **Q-2200 (`AnimTrack_Build`), packed key encoding.** Values are packed
  by truncating the mantissa to its top 9 bits (no rounding) and clamping
  the exponent: any non-zero value below 2^−31 in magnitude (including
  denormals) is stored with exponent 0, which decodes to ±(1 + m/512) ×
  2^−31 (never 0); magnitudes from 2^33 up, infinities and NaNs are stored
  with exponent 63 and keep their top mantissa bits. Only ±0.0 encodes to
  0, and −0.0 loses its sign.
- **Q-2201 (`VertexFormat_Read`), colour expansion.** Short colour formats
  are widened by a plain shift, without copying the top bits down: 5551
  alpha 1 becomes 0x80 (not 0xFF), a 5-bit 31 becomes 0xF8, a 4-bit 15
  becomes 0xF0. Packing and unpacking an opaque white 5551 colour gives
  0x80F8F8F8.
- **Q-2202 (`VertexFormat_Write`, `VertexFormat_Read`), morph offset.**
  For `morph` not 0 the offset is (`stride` × `morph`) / `m` with `m` from
  the flags; a format with a morph count of 0 divides by zero (the PSP
  gives an undefined quotient, see [fidelity.md](fidelity.md)). Game data
  never asks for a morph target of a single-target format (to verify).
- **Q-2203 (`View_BuildProjection`), clear depth.** The far-plane point
  is projected at +`far`, on the side the camera does not look at, so
  `z` = (`far` + `near`) / (`far` − `near`) (just above 1.0 for the usual
  ranges), and the clear depth is that value truncated and multiplied by
  16: 16 for the defaults (near 5, far 4096). The engine keeps this value.
- **Q-2204 (`View_TestBox`), points with w = 0.** A point whose clip w is
  ±0 marks every outcode in `any` (so the result gets 0x10 and never
  0x100 when the box is visible) but does not clear any bit of `all`, and
  adds no depth hint or distance. Also, the screen coordinates are
  scaled by −1/w (not 1/w) and negated again only for points with
  `zz` < 0; the outcodes 1/2 and 4/8 are therefore swapped compared with
  a plain x/w test. Only "all points share an outcode" matters for 0x8,
  so this rarely changes the result, but the engine keeps it.

## Open questions

- Provisional names of functions outside this page: `Reader_Open`,
  `Reader_Close`, `TextureSetRec_Tga` (returns the TGA image of record `i`
  of a texture chunk), `GridSet_Build` (the grid-set builder).
- What the light-definition record (`LightDefRec_Get`) holds beyond the
  fields named above belongs to its loader's page.
- `View_UpdateMatrix` multiplies the projection by the camera matrix in
  that order; whether the camera object stores a view matrix laid out for
  this order should be confirmed together with the camera page.
- Exact meaning of the depth hints 0x20/0x40/0x80 for their users
  ([models.md](models.md)).
- The vector unit's sine, cosine and division used by
  `View_BuildProjection` must be matched bit for bit (fidelity.md).

## Derived from

The functions named on each entry; their callers (model and level
loaders, `MeshSet_Unpack`, `Anim_Build`, `Render_Init`,
`Render_SetCamera`, `Material_Save`, `SharedVehicleTextures_Load`,
`S1_Enter`) read only to name arguments; [anim-audio.md](anim-audio.md),
[meshes.md](meshes.md), [platform.md](platform.md) and
[particles.md](particles.md) for the layouts already described there.
