# Characters (`.chpsp`)

Skinned character models: up to three LODs, each with its own skeleton copy,
skinned meshes with 8 weights per vertex and per-draw bone palettes.

- Location: `PSP_GAME/USRDIR/Data/Characters/*.chpsp` (64 files).
- Readers: `tools/char2gltf.py` (skeleton + skin + animation, LOD0 only, to glTF),
  `tools/psp3d2obj.py` (geometry only, every LOD, to OBJ). General model
  structure (GE display lists, chunk tags, vertex tables, scene-graph nodes) is
  shared with the other model formats and is documented separately; this page
  covers what is specific to characters.
- Animations: separate `.anp` files, see [animations.md](animations.md).

Endianness: little-endian. All data is 4-byte aligned. The file is a memory
image: "pointers" inside a chunk are offsets relative to that chunk's start
(chunk base), not to the file start.

## File layout

```
0x00         file header (0x30 bytes)
chunk[0]     LOD0  (always at 0x30)
chunk[1]     LOD1  (optional)
chunk[2]     LOD2  (optional)
```

### File header

| Off  | Size | Type     | Meaning |
|------|------|----------|---------|
| 0x00 | 8    | char[8]  | magic `"CHPSP\0\0\0"` |
| 0x08 | 4    | u32      | 1 in all files (unknown) |
| 0x0C | 4    | u32      | 0 |
| 0x10 | 16   | u32[4]   | file offsets of the LOD chunks, 0 = unused (first is always 0x30) |
| 0x20 | 4    | f32      | unknown; values seen 20 .. 3000 (e.g. 100.0 Police_Trooper, 2700.0 Yakuza_Boss) |
| 0x24 | 4    | u32      | number of LOD chunks (1 or 3) |
| 0x28 | 4    | u32      | 0 |
| 0x2C | 4    | u32      | unknown; byte 0x2D is 1 in all `Civilian_Female_*` files, 0 elsewhere |

Verified on all 64 files: the non-zero offsets at 0x10 equal the chunk bases
the tools find by scanning, and 0x24 equals their count. Note: the tools do
**not** read this header; they find chunks by scanning for the chunk tag
(`psp3d2obj.chunk_bases`).

### Chunk

Each chunk begins with a 0x30-byte chunk header, followed at +0x30 by the
16-byte tag `CC CC CC CC CC CC CC CC 00 00 00 00 45 45 45 45` ("EEEE").
A chunk base is therefore `tag_position - 0x30`.

| Off  | Size | Type | Meaning |
|------|------|------|---------|
| 0x00 | 4    | u32  | 0 |
| 0x04 | 4    | u32  | unknown; always `[+0x08] - 0x188` (157 chunks) or `- 0x1F8` (5 chunks) |
| 0x08 | 4    | u32  | chunk-relative offset of a small record located 0x10 bytes before the skeleton (verified: all 162 chunks of all 64 files) |
| 0x0C..0x2F | | | unknown (e.g. +0x18, +0x1C hold further offsets; not used by the tools) |

The tools locate the skeleton by pattern search (below), not via +0x08.

LOD chunks reuse identical meshes from LOD0 and keep LOD0-relative offsets
for them (see `psp3d2obj.resolve_offsets` docstring); the OBJ exporter tries
every chunk base for skinned tables and validates by weight sums.

## Skeleton

Located inside each chunk as N consecutive 0x110-byte bone records.
`char2gltf.find_skeleton` scans the LOD0 chunk for a record whose three
matrices at +0x00, +0x80, +0xC0 look like affine 4x4 matrices and whose parent
index is -1, then extends while the next record has `0 <= parent < index`.

| Off   | Size | Type     | Meaning |
|-------|------|----------|---------|
| 0x000 | 64   | f32[16]  | inverse bind matrix (model space -> bone space) |
| 0x040 | 64   | f32[16]  | all ±0.0 in every bone of every file checked (unknown, unused) |
| 0x080 | 64   | f32[16]  | local bind matrix (bone -> parent) |
| 0x0C0 | 64   | f32[16]  | model-space bind matrix (see note) |
| 0x100 | 4    | u32      | chunk-relative offset of the parent bone record (0 for the root) |
| 0x104 | 4    | i32      | parent bone index, -1 = root |
| 0x108 | 8    |          | zero in all files checked |

Matrices are row-major for row vectors: `v' = v * M`, translation in
elements 12..14, element 15 = 1. The same 16 floats read column-major are a
glTF matrix. `char2gltf.mat_to_trs` decomposes +0x80 into glTF TRS; some bones
(e.g. coat bones) carry a slight non-unit scale.

Note on +0xC0: the char2gltf docstring calls it "a copy used at runtime" of
+0x80. On Police_Trooper this holds only for bones whose parent chain is
identity; for all 21 bones `M(+0xC0) * M(+0x00) = I` was verified, i.e. +0xC0 is
the model-space bind matrix (inverse of +0x00). The tools never read +0xC0
except as a matrix-shape check.

Verified: Police_Trooper bone 1 has `+0x100 = 0x5A20`, which is the
chunk-relative offset of bone 0 (skeleton at file 0x5A50, chunk base 0x30).

### Bone counts and hierarchy

Bone names are not stored. Bone counts in LOD0 (all 64 files): 62 have 21
bones, `Agent` has 22, `Yakuza_Boss` has 26. Every LOD chunk has a skeleton
with the same bone count.

Human 21-bone layout (descriptive names from char2gltf; parent indices
verified on Police_Trooper and Yakuza_Boss):

| Index | Role (descriptive) | Parent |
|-------|--------------------|--------|
| 0     | root               | -1 |
| 1     | hips               | 0 |
| 2     | spine              | 1 |
| 3     | chest              | 2 |
| 4-7   | arm A: clavicle, upper arm, forearm, hand | 3, 4, 5, 6 |
| 8-11  | arm B: clavicle, upper arm, forearm, hand | 3, 8, 9, 10 |
| 12    | neck               | 3 |
| 13    | head               | 12 |
| 14-16 | leg A: thigh, shin, foot | 1, 14, 15 |
| 17-19 | leg B: thigh, shin, foot | 1, 17, 18 |
| 20    | attachment         | 0 |

Yakuza_Boss adds bones 21-25 with parents `1, 1, 22, 1, 24`.

## Skinned mesh

All character draws use GE vertex type `0x1C321` (decoded by
`psp3d2obj.decode_vtype`), vertex size 20 bytes:

| Off | Size | Type   | Meaning |
|-----|------|--------|---------|
| 0   | 8    | u8[8]  | bone weights, sum ≈ 128 (= 1.0; the tools accept 120..136) |
| 8   | 2    | u8[2]  | UV, value / 128 |
| 10  | 3    | s8[3]  | normal, value / 128 |
| 13  | 1    |        | padding (alignment of s16) |
| 14  | 6    | s16[3] | position, value / 32768 (range -1..1), multiplied by the mesh scale |

Weight slot `s` refers to bone `palette[s]` of the draw's bone palette.
char2gltf drops zero weights, sorts, keeps up to 8 influences and renormalises.

Primitives are triangle strips/lists per GE PRIM command; vertex data is
located through the chunk's `(u32 vertex_count, u32 offset)` tables (shared
model mechanism, see the models documentation).

### Mesh descriptor, draw entries, bone palette

Layout as found by `char2gltf.palette_and_scale` (all offsets chunk-relative),
verified on Police_Trooper LOD0:

```
draw entry list   n x 16 bytes
bone palette      u8[cnt], zero-padded to a multiple of 4 (max 8 entries seen)
                  u32  offset of the palette itself (not checked by the tool)
                  u32  cnt
mesh descriptor   (immediately follows in the example)
```

Draw entry (16 bytes):

| Off | Type | Meaning |
|-----|------|---------|
| 0   | u32  | unknown (material?) |
| 4   | u32  | offset of the (count, offset) vertex table |
| 8   | u16  | strip count |
| 10  | u16  | unknown |
| 12  | u32  | offset of the display list (the VERTEXTYPE command) |

Skinned mesh descriptor:

| Off | Type | Meaning |
|-----|------|---------|
| 0   | u32  | offset of the draw entry list |
| 4   | u16  | entry count |
| 6   | u16  | unknown |
| 8   | u32  | unknown (0x121 in the example) |
| 12  | f32  | mesh scale (Police_Trooper: 1.8885 -> about 1.89 units tall) |

The tool finds the descriptor as the first word in the chunk equal to the
entry list offset and accepts the f32 at +12 if finite and in (0.01, 100);
otherwise scale = 1.0.

Discrepancy: `psp3d2obj.node_transforms` documents rigid-mesh descriptors
with the scale at +8 (`u32 list, u16 count, u16, f32 scale`). For the skinned
descriptor above +8 is not a float and the scale is at +12. Whether these are
two descriptor kinds is not established.

### Worked example (Police_Trooper.chpsp, verified)

- Header: chunks at 0x30, 0x11030, 0x1D030; LOD count 3; f32 at 0x20 = 100.0.
- LOD0 skeleton at file 0x5A50 (chunk +0x5A20), 21 bones; chunk +0x08 = 0x5A10.
- First skinned group: entry list at chunk +0x98E0 (1 entry:
  `90590000 1C960000 2300 0000 34970000` -> table 0x961C, 35 strips, display
  list 0x9734); palette `06 07 05 04 0E 01 02 03`, then `F0980000 08000000`;
  descriptor at +0x9900 = `E0980000 01000000 21010000` + f32 1.8885.
- First vertex: weights `7F 00 ...` (bone 6 = 127/128), UV `78 2B`,
  normal `00 82 F5`, pad, position `70D8 AE58 E5FA`.

## Relationships

- Animations: `<Name>.anp` next to `<Name>.chpsp` belongs to it; some packs use
  gang names (mapping in [animations.md](animations.md)). Shared `Male1_*.anp`
  sets drive the 21-bone human skeleton; tracks map to bones by index.
- Textures are not covered by these tools for characters.
- Other files in the folder (`*.PHY`, `FullCharacter.pph`) are not read by
  these tools.

## Unknown / not understood

- Header: u32 at 0x08, f32 at 0x20, flag word at 0x2C.
- Chunk header beyond +0x08; the 16-byte record before the skeleton
  (starts with u32 2, or 3 in 5 chunks).
- Bone record +0x40 (64 bytes of ±0) and +0x108.
- Draw entry +0 and +10; descriptor +6 and +8.
- How LOD switching is driven (the f32 at 0x20 might be related; unverified).
- Meaning of the extra bones in Agent (22) and Yakuza_Boss (26).
- Materials/texture binding for characters.
