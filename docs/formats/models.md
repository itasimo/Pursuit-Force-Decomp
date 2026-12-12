# Models: `.pspp3d`, `.psppve`, `.pob`, `.pspl3d`, `land.pspchunk` (and models inside `.stf`)

Tool: `tools/psp3d2obj.py` (geometry to Wavefront OBJ). Characters (`.chpsp`) are documented
separately. They are mentioned here only where the tool treats them specially.

Sources of truth, in order: the tool's code; checks run against the game files (marked
"verified" / "observed"); the tool's docstrings. The tool locates most structures with
**heuristic scans**, not by walking a parsed header. This document states which structures
are parsed and which are only searched for.

## Where the files live

| Ext | Location (under `USRDIR/Data/`) | Content |
|---|---|---|
| `.pspp3d` | `Frontend/` (86), `Weapons/` (27), `Effects/` (18), `OSD/`, `Vehicles/` | Props, weapons, effects, frontend items. One chunk. |
| `.psppve` | `Vehicles/` (56) | Vehicles. One block with a 0xB0-type header, no chunk tag. |
| `.pob` | `Objects/` (28) | World objects. No recognised header. |
| `.pspl3d` | `Frontend/` (5) | Frontend scenes. File header + many chunks. |
| `land.pspchunk` | `missionspp/<Level>/` (31) | Level terrain, split into tiles (sections). |
| `.stf` | `missionspp/<Level>/{Mission,Race,TimeTrial}.stf`, `Data/StaticData.stf` | Gzip archives containing copies of the above (see [stf.md](stf.md)). |

## Container vs hardware

The files are memory images written by Bigbig's exporter: a custom structure of chunks, lists,
scene-graph nodes and mesh descriptors with chunk-relative pointers. That structure points at
**raw PSP GE display lists and vertex buffers**, in the standard hardware format. For the GE
side this document uses PPSSPP `GPU/ge_constants.h` names (`GE_CMD_VADDR`, `GE_CMD_PRIM`,
`GE_CMD_BASE`, `GE_CMD_VERTEXTYPE`, `GE_VTYPE_*`, `GE_PRIM_*`) and does not re-describe the
hardware.

| Bigbig container (custom) | PSP GE (hardware) |
|---|---|
| Chunk boundaries, chunk header lists, `0xCC`/`0xBC`/`'EEEE'` fill | Display-list command words (`cmd << 24 \| arg24`) |
| Scene-graph nodes (matrices, slots, bbox pointer) | `VERTEXTYPE` word bits, vertex component formats and order |
| Mesh descriptors (entry list, scale) and 16-byte draw entries | `PRIM` types and counts, `BASE`/`VADDR` addressing |
| Per-strip `(count, offset)` vertex tables | Texture formats and swizzle (see [textures.md](textures.md)) |
| Terrain section table, `.pspl3d` chunk table, `.psppve` block header | |

All data is little-endian. Pointers inside a chunk are **relative to the chunk start**. Every
structure seen is 4-byte aligned. Unused space is filled with `0xCC`, `0xBC` or `0x45`
(`'E'`) bytes.

---

## 1. Chunks

A *chunk* is the unit that chunk-relative pointers are measured from. `chunk_bases()` finds them:

1. **Terrain**: if `land_sections()` recognises a section table, the chunk bases are the section
   starts (see [section 5](#5-landpspchunk-terrain)).
2. **Tagged chunks**: every 4-byte-aligned occurrence of
   `CC CC CC CC CC CC CC CC 00 00 00 00 45 45 45 45` (8 x `0xCC`, u32 0, `"EEEE"`) at file
   offset >= 0x30 marks a chunk starting **0x30 bytes before the tag**. The trailing
   `00000000 "EEEE"` is required to avoid false hits on `0xCC` bytes in texture data.
3. **Vehicle blocks** (no tag): every 4-byte-aligned match of
   `B0 00 00 00 ?? ?? ?? ?? ?? ?? ?? ?? FF FF FF FF BC BC BC BC` starts a chunk (u32 0xB0, u32,
   u32 size, u32 0xFFFFFFFF, `0xBC` fill).
4. If nothing matches, the whole file is one chunk at offset 0.

Bases from rules 2 and 3 are merged and sorted. A structure belongs to the nearest base at or
before it.

### Chunk header (observed)

The tool reads only the tag. The fields below are **not used by the tool**. They were checked
against all 143 `.pspp3d` chunks and all 314 `.pspl3d` chunks, and the structure checks
held in every chunk (verified):

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | 0 in all checked chunks |
| 0x04 | 4 | u32 | Pointer to the **texture list** header (elements are embedded texture headers, see [textures.md](textures.md#embedded-textures---scan)) |
| 0x08 | 4 | u32 | Pointer to a list header whose elements are the records referenced by draw-entry word 0 (probably **materials**; see below) |
| 0x0C | 4 | u32 | Pointer to the **node list** header (elements pass the tool's node-matrix test) |
| 0x10 | 4 | u32 | Pointer to the **mesh descriptor list** header (node slots point at these) |
| 0x14 | 0x1C | | 0 in the example file; not checked further |
| 0x30 | 8 | | `CC` x 8 tag |
| 0x38 | 4 | u32 | 0 |
| 0x3C | 4 | | `"EEEE"` |

A **list header** is `u32 count, u32 pointer-to-array`, and the array holds `count` u32
chunk-relative pointers. A header pointer of 0 means an empty list.

---

## 2. Scene graph: nodes, mesh descriptors, draw entries

These are located by scanning (`node_transforms()`, `resolve_offsets()`), not by following the
chunk header.

### Node

The tool's test for a node at chunk offset `N` (4-aligned): two consecutive valid 4x4 float
matrices at N and N+0x40, where "valid" means finite values, `M[15] == 1`, `M[3]`, `M[7]` and
`M[11]` close to 0, and each of the first three rows with a length between 0.01 and 100. In
addition, `N+0x9C` must be 0 or point to `N-0x10`.

| Offset | Size | Type | Meaning |
|---|---|---|---|
| -0x10 | 16 | u32[4] | **Mesh slots**: pointers to mesh descriptors. Slot 0 = normal look; slots 1-3 = alternates (damaged panels, spinning-wheel versions, ...). Unused slots hold 0 or fill (`0x45454545`); the tool skips values that are 0, not 4-aligned or out of range. |
| 0x00 | 64 | f32[16] | Local matrix |
| 0x40 | 64 | f32[16] | World (bind) matrix. The tool uses this one. |
| 0x80 | 12 | u32[3] | Parent, sibling, child (per docstring; 0 = none, as observed in the example) |
| 0x8C | 12 | | Unknown |
| 0x98 | 4 | u32 | Pointer to the bounding box. In the example file it points to 8 corner points stored as f32[4] (x, y, z, 1). |
| 0x9C | 4 | u32 | Pointer back to this node's slot array (`N - 0x10`), or 0 |

Matrices are row-major, with the translation in the last row (`M[12..14]`). They transform
row vectors: `v' = v * M`.

Node size: the tool reads nothing past +0x9C (an earlier comment said 0xB0 bytes). In the example
file the u32 array of the chunk's node list starts at node+0xA0, and the smallest distance
between nodes seen in `.pspp3d`/`.pspl3d` is 0xA0, so the node record itself seems to be 0xA0
bytes (observed).

### Mesh descriptor (pointed to by a slot)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Pointer to the draw-entry array |
| 0x04 | 2 | u16 | Entry count (the tool accepts 1..255) |
| 0x06 | 2 | u16 | Unknown |
| 0x08 | 4 | f32 | **Scale** for 16-bit positions (accepted range 0.001..10000, otherwise 1.0). Positions in s16 format only reach -1..1, and the scale restores the real size. The docstring notes this was verified: node bbox = mesh extent x scale. |
| 0x0C.. | | | Unknown (the example file has `1.0, 10, 0x41200810, 0x919`) |

### Draw entry (16 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Pointer to a record in the chunk header's +0x08 list (material?). In all checked `.pspp3d`/`.pspl3d` chunks it was in that list (verified). That record's first u32 is 0 or a pointer to one of the chunk's texture headers. The rest of the record is not decoded. |
| 0x04 | 4 | u32 | Pointer to the **vertex table** (below) |
| 0x08 | 2 | u16 | Strip count (= number of `PRIM` commands in the display list) |
| 0x0A | 2 | u16 | Unknown |
| 0x0C | 4 | u32 | Pointer to the display list (its first word is the `VERTEXTYPE` command; verified for all checked entries) |

`resolve_offsets()` collects candidate entries by scanning every word position for
`w[k+1] != 0`, `low16(w[k+2]) != 0` and `w[k+3] != 0`, keyed by w[k+3]. An entry is accepted
for a draw group when its display-list pointer equals the group's chunk-relative `VERTEXTYPE`
position, the u16 strip count matches, and the table counts match.

### Vertex table

One 8-byte record per strip, in display-list order:

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Vertex count (equals that strip's `PRIM` count) |
| 0x04 | 4 | u32 | Offset of the strip's vertices, relative to the chunk |

In the usual layout the table ends exactly where the display list's `VERTEXTYPE` word starts,
and the vertex data comes before the table.

---

## 3. GE display lists (hardware format)

### Finding draws (`find_draws`)

The whole buffer is scanned as u32 words. A draw group is:

```
0x12 VERTEXTYPE  vtype (24 bits)
0x10 BASE        bits 16..23 = address bits 24..31      \
0x01 VADDR       low 24 address bits                    |  repeated once per strip
0x04 PRIM        bits 16..18 = primitive type,          |
                 bits 0..15 = vertex count              /
```

- A group is kept only if the word after `VERTEXTYPE` is a `BASE` and at least one `PRIM` was
  collected.
- Collection stops at the first other command, a `PRIM` with count 0, or a `PRIM` before any
  `VADDR`.
- The address is `((BASE.arg & 0xFF0000) << 8) | VADDR.arg`, as on the GE.
- In the files seen, the list ends with `RET` (`0x0B000000`).

**VADDR is not used.** The addresses are stale pointers from the exporter's memory (for example
`0x034D1590` in the example below). In the example file, VADDR minus the real chunk offset is
the same constant for every strip (observed). The real vertex positions come from the vertex
tables (section 4).

Commands not interpreted by the tool: `IADDR` (0x02), bone matrix commands
(`BONEMATRIXNUMBER`/`BONEMATRIXDATA`), texture/material/state commands. Chunks contain other
short GE lists (state/material setup, ending in `RET`), and the tool ignores them.

### VERTEXTYPE bits (`decode_vtype`, standard GE)

| Bits | Field | Values used by the tool |
|---|---|---|
| 0-1 | texcoord format | 0 none, 1 u8, 2 u16, 3 f32 |
| 2-4 | colour format | 0 none, 4 BGR565, 5 ABGR5551, 6 ABGR4444 (2 bytes), 7 ABGR8888 (4 bytes). 1-3 rejected. |
| 5-6 | normal format | 0 none, 1 s8, 2 s16, 3 f32 |
| 7-8 | position format | 1 s8, 2 s16, 3 f32 (0 rejected) |
| 9-10 | weight format | 0 none, 1 u8, 2 u16, 3 f32 |
| 11-12 | index format | must be 0 (indexed draws are rejected) |
| 14-16 | weight count - 1 | |
| 18-20 | morph count - 1 | must be 0 (morphing is rejected) |
| 23 | through mode | not checked |

### Vertex layout

Components are stored in GE order: **weights, texcoord, colour, normal, position**. Each
component is aligned to its own element size, and the total stride is padded to the largest
element size. The tool reads:

| Component | Read as | Normalisation |
|---|---|---|
| Position | s8 / s16 / f32 x 3 | /128, /32768, /1 |
| Normal | s8 / s16 / f32 x 3 | /128, /32768, /1 (written normalised to OBJ) |
| Texcoord | u8 / u16 / f32 x 2 | /128, /32768, /1 (OBJ V = 1 - v) |
| Colour | skipped (size only) | - |
| Weights | u8 x N, used only as a check: the sum must be 120..136 (about 1.0 = 128) | - |

16-bit positions are then multiplied by the mesh descriptor scale (section 6).

Vertex types seen (verified on samples: 12 files each of `.pspp3d`/`.psppve`/`.pob`, all
`.pspl3d`, one `land.pspchunk`, one `.stf`):

| vtype | Layout | Stride | Seen in |
|---|---|---|---|
| `0x119` | uv u8, col 4444, pos s16 | 10 | pspp3d, pspl3d, stf |
| `0x11B` | uv f32, col 4444, pos s16 | 16 | pspp3d, pspl3d, land |
| `0x121` | uv u8, nrm s8, pos s16 | 12 | psppve, pob, pspl3d, stf |
| `0x123` | uv f32, nrm s8, pos s16 | 20 | psppve, pob, stf |
| `0x1A3` | uv f32, nrm s8, pos f32 | 24 | pob, pspl3d, land, stf |
| `0x19B` | uv f32, col 4444, pos f32 | 24 | land, stf |
| `0x199` | uv u8, col 4444, pos f32 | 16 | land |
| `0x1C321` | 8 x u8 weights, uv u8, nrm s8, pos s16 | 20 | chpsp, stf (skinned characters) |

### Primitive types

`PRIM` type 4 (triangle strip) is almost the only type used. `land.pspchunk` also has a few
type 2 (line strip) prims, which produce no triangles. `strip_tris()` converts:

- **3 triangles**: consecutive triples.
- **4 triangle strip**: triangle k = (k, k+1, k+2), with the first two swapped on odd k. Triangles
  with a repeated index (degenerate strip joins) are dropped.
- **5 triangle fan**: (0, k, k+1).
- Lines (1) and line strips (2): no triangles; written as OBJ lines (`l` elements) with their own copy of the placed vertices.
- Points (0) and sprites (6): not exported (counted as `points_or_sprites_skipped`; none seen).

Each strip has its own copy of its vertices (draws are non-indexed). After conversion:

- `orient()` flips every triangle whose face normal points against the sum of its stored vertex
  normals. Strip parity is inconsistent and the PSP renders with culling off, so this keeps
  every face pointing outward.
- `weld()` merges vertices with identical position, UV and normal.
- Duplicate triangles are kept.

---

## 4. Resolving vertex data (`resolve_offsets`)

For each draw group (one `VERTEXTYPE` and its strips), the tool tries in order:

1. **Draw entry** (authoritative). A 16-byte entry whose display-list pointer is this group's
   chunk-relative `VERTEXTYPE` offset, whose strip count matches, and whose table counts match
   the `PRIM` counts. Offsets are `chunk_base + table[i].offset`. For skinned vertices all
   weights must also pass the check.
2. **Table directly before `VERTEXTYPE`**, at `vt_at - 8*strips`. The vertex block is assumed to
   end exactly where the table starts, which gives the base:
   `base = table_start - (last.offset + last.count*stride)`. The decoded positions must be
   finite with |x| < 1e5. This handles nested blocks without a chunk tag.
3. **Search** for tables in the same chunk whose counts match, ranked in this order: the table
   ending at `VERTEXTYPE`; the next unused table after the one used by the previous group in
   this chunk (tables are stored in display-list order); any unused table; any table. Skinned
   groups also try tables and bases in every other chunk, and accept the first combination whose
   weights all pass. This is needed because character LOD chunks reuse LOD0 meshes with
   LOD0-relative offsets.

Groups with no table are counted as `no_table` and skipped. Groups with non-finite or huge
positions are dropped (`dropped_bad_data`).

---

## 5. `land.pspchunk` (terrain)

Parsed by `land_sections()`:

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Tile count. Verified: equals the number of section records - 1 in all 31 files. |
| 0x04 | 0x24 x n | record[] | Section records (below), read until one fails the checks |

Section record (0x24 bytes):

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Section start (file offset). Observed: 0x800-aligned. |
| 0x04 | 4 | u32 | Called "root offset" in the docstring. The tool only requires it to be >= size. Observed: always size + 0x2C (all 281 records). Meaning unverified. |
| 0x08 | 4 | u32 | Section size |
| 0x0C | 4 | u32 | 0 (always, observed) |
| 0x10 | 4 | u32 | Section end, = start + size (checked) |
| 0x14 | 16 | f32[4] | Tile bounds. Section 0 has `0xCC` fill here. Observed: `f[0] <= f[2]` and `f[1] <= f[3]` in all 250 tile records, consistent with (minX, minZ, maxX, maxZ); the docstring calls them "XZ bounds". |

The record list is followed by `0xCCCCCCCC` fill. A record is valid while `start != 0`,
`end == start + size`, `end <= file size` and `root >= size`. At least 2 records are needed for
a terrain file to be recognised.

- **Section 0** holds shared data.
- **Sections 1..n** are terrain tiles.
- Each section is a chunk: pointers inside it are relative to the section start.
- Sections start with `0x45` fill and have **no** `0xCC` chunk tag (observed).
- The OBJ output names meshes `chunkNN_...`, where NN is the section index.

## 6. Placement by nodes and `_alt` parts

`node_transforms()` maps draw groups to nodes. For each node found and each of its 4 slots:
slot -> mesh descriptor -> entries -> each entry's display-list pointer -> draw group. The first
node and slot that reach a group win. Skinned groups (with weights) are never placed.

A placed group is transformed by `v' = (v * scale) * World` (row vector, `World` = node +0x40).
Normals use only the 3x3 part. If `det(World) < 0` (a mirrored part), triangle winding is
reversed.

Groups reached through slot 1-3 are **alternate parts**. For every format except `.chpsp`,
they are written to `MODEL_alt.obj` (object name suffix `_altN`), so they do not overlap the
normal model in `MODEL.obj`. If a file has only alternate parts, they all go to `MODEL.obj`.
Groups that no node reaches stay in model space, unscaled.

## 7. LODs and chunk numbering

- `.chpsp`: the tool writes each chunk as a separate LOD file (`MODEL.chpsp.obj` = LOD0,
  `MODEL.chpsp_lod1.obj`, ...). See the character format docs.
- Other formats are not split by LOD. The chunk index only appears in the OBJ object name
  `chunkNN_meshMMM_vtXXX[_altN]`, where NN is the sub-model (`.pspl3d`), the tile (`land`) or
  the embedded file (`.stf`). No LOD structure is known for non-character models.

---

## 8. Per-extension notes

### `.pspp3d`
One tagged chunk at offset 0 (tag at 0x30; verified for all 143 files). It uses the chunk
header lists described above. The node, descriptor and entry path places meshes.

### `.pspl3d` (frontend scenes)
File header (observed, not used by the tool; verified on all 5 files):

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | 1 (unknown) |
| 0x04 | 4 | u32 | Chunk count (22 or 73) |
| 0x08 | 4 | u32 | Offset of the chunk offset table: `count` x u32 absolute chunk offsets, at the end of the file |
| 0x0C | 4 | u32 | 0, except `0x945200` in `_JAPAN` (unknown) |

The first chunk is at 0x10. The table matches the tool's tag-scan bases exactly, and the table
ends at EOF. Each chunk is a `.pspp3d`-style chunk (one sub-model).

### `.psppve` (vehicles)
Block header, no `0xCC` tag (recognised by chunk rule 3):

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | `0xB0` (perhaps the header size; unverified) |
| 0x04 | 4 | u32 | Unknown (varies per file, e.g. 0x10B0 in `ArmyJeep`) |
| 0x08 | 4 | u32 | Size. Equals file length - 0x10 in 48 of 56 files. The 8 `Civ*`/`Truck` files have 0x1C40 extra bytes after size + 0x10 (unknown content). |
| 0x0C | 4 | u32 | `0xFFFFFFFF` |
| 0x10.. | | | `0xBC` / `0xFF` fill, then data |

The whole file is one chunk at 0, so pointers are relative to the file start. Nodes with slots
1-3 hold alternate parts. For example, `ArmyJeep.psppve` gives 56 meshes: 44 in slot 0, 10 in
slot 1 and 2 in slot 2, all placed by nodes.

### `.pob` (world objects)
No header recognised. The file starts with `0xBC` fill, so the tool falls back to one chunk at 0.
In the checked sample (`Barrier01.pob`), the mesh was resolved but no node was found, so it is
output unplaced.

### `.stf` mission bundles
After gunzip, embedded `.pspp3d`/`.pspl3d` copies are found by their tags and `.psppve` copies by
their 0xB0 block header. Embedded `.pob` copies have no marker, so they get no chunk base of
their own. Strategy 2 of section 4 is the one that works without a base. The bundle directory ([stf.md](stf.md)) would give exact
file boundaries, but the tool does not use it.

---

## 9. Worked example: `Data/Effects/GunFlashAssaultRifle.pspp3d` (verified)

File size 0x19D4. One chunk at 0. Tag at 0x30.

- Header: `+04 = 0x1464` -> list (1, 0x1460) -> [0x1440] = a 64x64 CLUT8 texture header.
  `+08 = 0x15B0` -> (2, 0x15A8) -> [0x1530, 0x156C]. `+0C = 0x19C4` -> (1, 0x19C0) -> [0x1920]
  = the node. `+10 = 0x1870` -> (1, 0x1864) -> [0x1844] = the mesh descriptor.
- Node at 0x1920: slots at 0x1910 = `[0x1844, 'EEEE', 'EEEE', 'EEEE']`. Local and world
  matrices are near-identity (translation about (0.0005, 0.0013, 0)). Parent, sibling and child
  are 0. bbox -> 0x1880 (8 corners, x = ±0.2834). +0x9C -> 0x1910.
- Mesh descriptor at 0x1844: entries -> 0x1834, count 1, scale 1.0.
- Entry at 0x1834: `0x156C` (material?, whose first word is 0x1440, the texture),
  table `0x1760`, 10 strips, display list `0x17B0`.
- Table at 0x1760: `(5, 0x15C0) (5, 0x1600) (4, 0x1640) ... (3, 0x1740)`. It ends at 0x17B0.
- Display list at 0x17B0:
  ```
  12000119  VERTEXTYPE uv u8 | col 4444 | pos s16 (stride 10)
  10030000  BASE  -> addr hi 0x03
  014D1590  VADDR -> 0x034D1590 (stale; real data at chunk+0x15C0)
  04040005  PRIM  triangle strip, 5 vertices
  ...       (10 strips)
  0B000000  RET
  ```
- First vertex at 0x15C0: `80 40 | 88 F8 | BC DB 23 12 00 00` -> uv (1.0, 0.5), colour
  0xF888, position (-9284, 4643, 0) / 32768 = (-0.2833, 0.1417, 0).
- Result: 36 vertices, 35 after welding, 16 triangles (strips of 5, 5, 4, 4 and 6 x 3
  vertices). One mesh, placed by the node.

---

## Unknown / not understood

- **Materials**: entry word 0 points into the chunk header's +0x08 list. Only the first word of
  those records is understood (a texture header pointer or 0). Colours, blend modes, UV
  scale/offset and the mapping to the separate GE state lists are not decoded. The OBJ output
  has no materials or texture references.
- Chunk header fields 0x00 and 0x14..0x2F. The chunk header itself is not used by the tool.
- Node +0x8C..+0x97, and the exact node size (observed nodes are 0xA0 apart; see above).
- Mesh descriptor +0x06 and +0x0C onward. Draw entry +0x0A.
- Bounding-box record: only the 8-corner layout was seen in one file.
- Skinned meshes: bone matrices, skeleton and bone indices are not decoded. Skinned geometry is
  output in bind pose at its stored (about unit) size.
- `land.pspchunk`: meaning of the "root offset" field (always size + 0x2C) and the content of
  section 0. Which axes the bounds use is inferred, not proven.
- `.psppve`: header +0x04, and the 0x1C40-byte trailer in the 8 civilian/truck files.
- `.pob`: no header is known. The leading `0xBC` fill and the following words are not understood.
- `.pspl3d` header word 0 (=1) and word 3.
- Colour vertex components are skipped, so vertex colours are lost.
- `VERTEXTYPE` through-mode (bit 23) is not checked. Indexed and morph draws are rejected
  (none seen).
- Line-strip prims in terrain (type 2): exported as OBJ lines (`l`), present in all 31 levels. What they are used for is unknown.
- Resolution of draw groups is heuristic (table matching). Small groups, such as a single quad,
  can match several tables. The ordering rules in section 4 pick one, but a wrong pick is
  possible where no draw entry or adjacent table exists.
