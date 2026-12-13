# Meshes, skins, patches, shadow volumes and quaternions

The model parts that `Model_Unpack?` (called by `Model_Load`,
[startup.md](startup.md)) builds out of a packed model file, and the code
that saves, reloads, measures and draws them:

- **meshes** (rigid triangle-strip meshes with optional morph targets),
  grouped in a **mesh set**;
- **skin meshes** (strip meshes whose vertices carry 8 bone weights),
  grouped in a **skin-mesh set**;
- **skins** (an older triangle-list skinned format), grouped in a **skin
  set**;
- **patch sets** (4 × 4 control-point surfaces; this page has the loader
  and the control-grid preparation, the rest is on the page of
  `PatchGroup_Build?`);
- the **shadow-volume** pass that draws queued meshes into the stencil
  buffer and darkens the shadowed pixels;
- the **quaternion and transform** helpers that sit in the same code area
  (quaternion ↔ matrix, multiply, spherical interpolation).

One entry per original function; *when* they are called belongs to the
pages of their callers.

What is **game behaviour** here: every number that ends up in vertex data
(scales, colours, the patch grid rotation and UV recentring), the order of
strips, submeshes and bones, the saved layout, the drawing state each draw
leaves behind and all quaternion arithmetic. What is **PSP-only**: the GE
command words themselves. They are listed because they say exactly which
render state is set (lighting, culling, clip planes, stencil, blending,
bone matrices, morph weights); the PC renderer sets the equivalent state.

## Data

All integers are little-endian. "Heap_Alloc(16, n)" etc. are the heap
functions of [files.md](files.md) and [system.md](system.md)
(`Mem_Alloc`, `Mem_AllocFromEnd`, `Heap_Free(reference)`, which frees the
block whose address is stored at `reference` and clears that word).
"align4(p)" means: if `p` is not a multiple of 4, `p` − (`p` mod 4) + 4;
align16 likewise with 16.

### Display-list words used on this page

A word is the command in bits 24–31 and the argument in bits 0–23 (see
[system.md](system.md#display-list-words-written-directly) and
[platform.md](platform.md#data)). "Float24(x)" is the bit pattern of the
float32 `x` shifted right by 8 (the GE's 24-bit float: the low 8 mantissa
bits are dropped, no rounding).

| Command | Argument here | Meaning |
|---------|---------------|---------|
| 0x01 | address bits 0–23 | vertex address |
| 0x04 | count OR type << 16 | draw `count` vertices; type 2 line strip, 4 triangle strip |
| 0x0A | address bits 0–23 | call a list |
| 0x0B | 0 | return from a called list |
| 0x10 | address bits 24–27 at bits 16–19 | base for the next address |
| 0x12 | vertex type | vertex format word (bits 11–12, the index format, cleared) |
| 0x17 | 0/1 | lighting |
| 0x1C | 0/1 | clip planes |
| 0x1D | 0/1 | back-face culling |
| 0x1E | 0/1 | texturing |
| 0x21 | 0/1 | blending |
| 0x22 | 0/1 | alpha test |
| 0x23 | 0/1 | depth test |
| 0x24 | 0/1 | stencil test |
| 0x2A | 0 | next bone matrix is bone 0 |
| 0x2B | Float24 | one bone matrix value (12 per bone, auto-advancing) |
| 0x2C, 0x2D | Float24 | morph weights 0 and 1 |
| 0x55, 0x56, 0x57 | colour | material ambient, diffuse, specular colour |
| 0x58 | alpha | material ambient alpha |
| 0xDC | func OR ref << 8 OR mask << 16 | stencil function |
| 0xDF | src OR dst << 4 OR op << 8 | blend function (10 = fixed colour) |
| 0xE0, 0xE1 | colour | blend fixed colours A and B |
| 0xE7 | 0/1 | depth mask (1 = depth writes off) |

"Base + call words for address `a`" means the two words 0x10000000 OR
((`a` >> 24) AND 0xF) << 16 and 0x0A000000 OR (`a` AND 0xFFFFFF).
"Base + vertex-address words" is the same with 0x01000000 in place of
0x0A000000.

### Graphics library calls (outside this page, provisional names)

| Call | Effect |
|------|--------|
| `Gu_ListPosition()` / `Gu_SetListPosition(p)` | where the next word of the current list goes ([platform.md](platform.md)) |
| `Gu_Enable(s)` / `Gu_Disable(s)` | states: 4 blending, 5 back-face culling, 9 texturing, 10 lighting |
| `Gu_BlendFunc?(op, src, dst, fixA, fixB)` | blend function ([system.md](system.md)) |
| `Gu_StencilFunc?(f, ref, mask)` / `Gu_StencilOp?(fail, zfail, zpass)` | stencil test; ops 0 keep, 4 increment, 5 decrement |
| `Gu_FrontFace(v)` | writes 0x9B000000 OR (1 if `v` is 0, else 0) |
| `Gu_Color(c)` | material colour for all components |
| `Gu_BoneMatrix(index, m)` | bone matrix `index` = the 12 values of rows 0–3, columns 0–2 of the 4×4 float matrix `m` |
| `Gu_DrawArray?(prim, vtype, count, indices, vertices)` | draw (prim 3 = triangle list) |
| `Gfx_SetWorldMatrix?(m, cameraRelative, scale)` | the model matrix, its 3×3 part scaled by `scale` |
| `Gfx_AllocRectVertices?(out, n)` / `Gfx_DrawRects?(v, n, z)` | 2D rectangles (the names used in [states.md](states.md)) |
| `VertexFormat_Write?(format, buffer, index, morph, vertex)` | packs one generic vertex (below) into vertex `index` of morph target `morph` of `buffer`, in the layout of `format` |
| `VertexFormat_Read?(format, buffer, index, morph, vertex)` | the reverse: unpacks it into a generic vertex |
| `Vec3_Add?`, `Vec3_Sub?(out, a, b)` (= `a` − `b`), `Vec3_Scale?(out, v, s)`, `Vec3_Cross?(out, a, b)`, `Vec3_Length?(v)`, `Vec3_Normalize?(out, v)` (zero vector if the length is 0) | the vector helpers of the neighbouring page (VFPU, 3 components; they store 4 floats) |
| `Reader_Open?`, `Reader_Close?` | the packed-file reader of `Model_Load` ([startup.md](startup.md)); the reader's first word is the address of the chunk data |
| `Reloc_Register?(address, offset)`, `Reloc_Lookup?(address)` | the save-time pointer table of [platform.md](platform.md) |

`VertexFormat_Init` is on [platform.md](platform.md); the format object
(0x0C bytes: stride, flags, GE vertex type) is described there.

### Generic vertex (0x44 bytes)

The unpacked form every builder fills and `VertexFormat_Write?` packs.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32 × 8 | bone weights |
| 0x20 | f32 × 3 | position |
| 0x2C | f32 × 3 | normal |
| 0x38 | u32 | colour, A << 24 OR B << 16 OR G << 8 OR R |
| 0x3C | f32 × 2 | texture U, V |

**Colour channels.** Where an entry says "channel × k", the byte is
truncate-toward-zero(float32(channel × k)) AND 0xFF, with k = 255.0 or
128.0.

### Material table

Builders receive a table `{u32 count; ptr entries}`; `entries` is an
array of `count` material addresses (some may be 0). The relocating
loaders receive a plain array of material addresses. Material fields used:
0x00 (texture), 0x11 (flags byte; bit 0 set here) — see
[system.md](system.md#materials).

### Mesh (0x20 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | submeshes | array of submeshes (0x10 each) |
| 0x04 | u16 | submeshCount | |
| 0x06 | u16 | vertexCount | vertices per morph target |
| 0x08 | f32 | scale | positions are stored divided by it |
| 0x0C | f32 | morph | weight of morph target 0 (target 1 gets 1 − morph); 1.0 after building |
| 0x10 | 0x0C | format | vertex format (stride at 0x10, flags at 0x14, GE type at 0x18) |
| 0x1C | — | — | not used |

The morph-target count is (format flags >> 4) AND 0xF.

### Submesh (0x10 bytes; skin meshes use the same layout)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | material | material, or 0. In saved data: 0xFF000000 + index, or an offset |
| 0x04 | ptr | strips | array of strips (8 bytes each) |
| 0x08 | u16 | stripCount | |
| 0x0C | ptr | list | the compiled display list, or 0 |

Strip (8 bytes): u32 `count` (vertices) at 0x00, ptr `data` at 0x04 (its
own copy of the vertices, already in the mesh's vertex format, all morph
targets interleaved as `VertexFormat_Write?` lays them out).

### Mesh set and skin-mesh set (16 bytes allocated)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | count |
| 0x04 | ptr | array of `count` mesh (or skin-mesh) addresses |
| 0x08 | 8 bytes | not used (copied by `MeshSet_Save`) |

### Skin mesh (0x28 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | bones | u8 array: skeleton bone index of each palette entry |
| 0x04 | u8 | boneCount | |
| 0x08 | ptr | submeshes | as for meshes |
| 0x0C | u32 | submeshCount | |
| 0x10 | u32 | vertexCount | |
| 0x14 | f32 | scale | |
| 0x18 | 0x0C | format | vertex format |

### Skin set and skin (0x24 bytes)

Skin set: u32 `count` at 0x00, ptr `skins` (an array of 0x24-byte skins,
not pointers) at 0x04.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | vertices | packed vertex data |
| 0x04 | ptr | batches | array of 12-byte batches |
| 0x08 | ptr | bones | u8 array of skeleton bone indices |
| 0x0C | u16 | vertexCount | |
| 0x0E | u8 | boneCount | |
| 0x0F | u8 | batchCount | |
| 0x10 | 0x0C | format | vertex format (GE type at 0x18) |
| 0x20 | f32 | scale | |

Batch (12 bytes): ptr `material` at 0x00, u16 `indexCount` at 0x04, ptr
`indices` (u16 array) at 0x08.

### Skeleton (fields used)

The skeleton passed to the skinned draws has at 0x04 the address of its
bone records, 0x110 bytes each ([../formats/characters.md](../formats/characters.md)).
`SkinMesh_Draw` uses the 4×4 float matrix at byte 0x40 of a bone record,
`Skin_Draw` the one at byte 0xC0.

### Packed source records (read through accessors outside this page)

The builders read the packed model chunk through small accessor functions
of the packed-model page; each returns a field or the address of a record.
Only the fields used here are listed. "v[k]" is float number `k` of a
source vertex.

| Record | Fields used |
|--------|-------------|
| mesh record (`MeshRec_*?`) | flags; three (min, max) bound pairs; vertices per morph; morph count; vertex `i` (vertices of all morphs in a row); face-group count; group `i` |
| mesh vertex | v[0..2] position, v[3..5] normal, v[6..9] R, G, B, A (0..1), v[10..11] U, V |
| face group | word 0 material index (−1 = none), word 1 vertex count, word 2 flags, then `count` u32 vertex indices |
| patch record (`PatchRec_*?`) | flags; three bound pairs; vertex count; vertex `i` (0x30 bytes); patch count; patch `j` |
| patch vertex | v[0..2] position, v[4..7] R, G, B, A, v[8..9] U, V |
| patch | word 0 material index (−1 none), word 1 flags, words 2–17: the 16 control-vertex indices |
| skin record (`SkinRec_*?`) | word 0 vertex count, word 1 triangle count, word 7 bone count, bytes from 0x20: the bone list; vertex `i` (0x58 bytes); triangle `i` (16 bytes: three vertex indices, material index) |
| skin vertex | v[0..2] position, v[3..5] normal, v[10..11] U, V, v[14..] bone weights |
| skin-mesh record (`SkinMeshRec_*?`) | three bound pairs; vertex count; vertex `i`; group count; group `i` (as face groups); the skin info (byte count at 0x14, bone list from 0x18) |
| skin-mesh vertex | as a mesh vertex, plus v[14..21] the 8 bone weights |

### Globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| lastMorphWeight | f32 | −1.0 | the morph weight last sent by `Mesh_Draw`/`Mesh_DrawGlow` |
| shadowCollecting | u8 | 0 | 1 between `ShadowVolumes_Begin` and `ShadowVolumes_Flush` |
| shadowCount | s32 | 0 | entries in `shadowQueue` |
| shadowQueue | 32 × 0x50 bytes | | 0x00: the 4×4 matrix (copied); 0x40: the mesh |
| mirrorFaces? | u8 | 0 | swaps the front-face order of the two shadow passes (written outside this page) |

Read from other pages: `materialsOn`, `defaultMaterial`?, `ambientAlpha`
([system.md](system.md)), `depthWrite` ([system.md](system.md)), the
screen width and height ([system.md](system.md), 480 × 272).

### Quaternion, transform

A quaternion is 4 floats (x, y, z, w). A transform is a quaternion
followed by a position: 0x1C bytes (`Transform_BlendArray` uses 0x20-byte
elements and blends 4 position floats). Matrices are 4×4 floats stored row
by row; a position is the row at 0x30 (row-vector convention).

**VFPU operations.** Functions marked VFPU compute on the PSP's vector
unit. Its square root, reciprocal, arc sine and sine are approximations;
its dot products and matrix products may round differently from a chain of
float32 operations. The engine uses its `vfpu` module for these
([fidelity.md](fidelity.md#floating-point)). `vasin(x)` returns
arcsin(x) / (π/2) (quarter turns); `vsin(x)` returns sin(x · π/2).

## Functions

### Quat_ToMatrix (q, out)

Original: func_089AF3BC

- **Description:** the rotation matrix of a quaternion. VFPU.
- **Inputs:** `q`, quaternion (x, y, z, w); `out`, 16 floats.
- **Behaviour:** **[exact]** write the rows below; each entry is a
  four-term sum computed by the VFPU's matrix product, the terms in the
  order given:
  1. Row 0: (w·w − z·z − y·y + x·x, w·z + z·w + y·x + x·y,
     −w·y + z·x − y·w + x·z, `e`).
  2. Row 1: (−z·w − w·z + x·y + y·x, −z·z + w·w − x·x + y·y,
     z·y + w·x + x·w + y·z, `e`).
  3. Row 2: (y·w + x·z + w·y + z·x, y·z − x·w − w·x + z·y,
     −y·y − x·x + w·w + z·z, `e`).
  4. Row 3: (0, 0, 0, 1).
  `e` is the fourth column: mathematically 0 (terms that cancel pairwise);
  the original's product unit is expected to give exactly 0 (to verify).
  The matrix is not normalised: a quaternion of length L gives entries
  scaled by L².

### Quat_Multiply (out, a, b)

Original: func_089AF418

- **Description:** quaternion product `a` ⊗ `b` (Hamilton).
- **Behaviour:** **[exact]**, float32, left to right, in this order:
  1. `out.w` = ((a.w·b.w − a.x·b.x) − a.y·b.y) − a.z·b.z. Stored now.
  2. `out.x` = ((a.w·b.x + a.x·b.w) + a.y·b.z) − a.z·b.y, reading `a`
     and `b` again.
  3. `out.y` = ((a.w·b.y + a.y·b.w) + a.z·b.x) − a.x·b.z.
  4. `out.z` = ((a.w·b.z + a.z·b.w) + a.x·b.y) − a.y·b.x.
  **[quirk Q-1000]**

### Quat_Slerp (out, a, b, t)

Original: func_089AF51C

- **Description:** spherical interpolation between two quaternions along
  the shorter arc, renormalised. VFPU.
- **Inputs:** `a`, `b`, quaternions; `t`, f32.
- **Behaviour:** **[exact]**:
  1. `d` = dot(a, b) (4 components, VFPU). `s` = sign of `d` (−1, 0 or
     1).
  2. If `s` is 0, `out` = `a` and stop. **[quirk Q-1001]**
  3. `c` = |`d`| clamped to [0, 1]; `θ` = 1 − vasin(`c`) (the angle in
     quarter turns). If `θ` < 0.000001, `out` = `a` and stop.
  4. `w0` = vsin((1 − `t`)·`θ`) · r, `w1` = `s` · (vsin(`t`·`θ`) · r),
     where r = VFPU reciprocal of vsin(`θ`), and 1 − `t` is computed
     first.
  5. `q` = `a`·`w0` + `b`·`w1` (4 components). `n` = VFPU square root of
     dot(q, q). If `n` is 0, `out` = (0, 0, 0, 0); otherwise `out` = `q`
     · (VFPU reciprocal of `n`).

### Transform_SetIdentity (t)

Original: func_089AF5C8

- **Behaviour:** write the quaternion (0, 0, 0, 1) and the position
  (0, 0, 0): seven floats.

### Transform_FromMatrix (out, m)

Original: func_089AF5F4

- **Behaviour:** `Quat_FromMatrix(out, m)`; then `out`'s position
  (floats 4–6) = the matrix's position row (floats 12–14).

### Transform_ToMatrix (t, out)

Original: func_089AF640

- **Behaviour:** `Quat_ToMatrix(t, out)`; then floats 12–14 of `out` =
  `t`'s position (row 3 becomes (x, y, z, 1)).

### Transform_BlendArray (out, a, b, count, t)

Original: func_089AF68C

- **Description:** blends two arrays of `count` 0x20-byte transforms
  (pose blending). VFPU.
- **Inputs:** `out`, `a`, `b`, arrays; `count`, u32; `t`, f32.
- **Behaviour:** **[exact]** compute `u` = 1 − `t` once. For each `i`
  from 0 while `i` < `count` (unsigned):
  1. The quaternion of `out[i]` is `Quat_Slerp(a[i], b[i], t)`, done in
     place exactly as that entry says (same early exits, same
     arithmetic; `(1 − t)` is the `u` computed once).
  2. Its 4 position floats (0x10–0x1C) = `a[i]`·`u` + `b[i]`·`t`, each
     component one multiply-add as written (both products rounded, then
     the sum). This is done even when step 1 exited early.

### Quat_FromMatrix (out, m)

Original: func_089AF78C

- **Description:** the quaternion of a rotation matrix (rows as in
  `Quat_ToMatrix`; mRC is row R, column C).
- **Behaviour:** **[exact]**, FPU float32 (true square root and
  division):
  1. `tr` = ((m00 + m11) + m22) + 1.0.
  2. If `tr` > 0.001: `s` = sqrt(`tr`) × 0.5; `w` = `s` (stored first);
     `f` = 0.25 / `s`; `x` = (m12 − m21) × `f`; `y` = (m20 − m02) ×
     `f`; `z` = (m01 − m10) × `f`. Done.
  3. Otherwise, if m00 > m11 and m00 > m22: `s` = sqrt(((m00 + 1.0) −
     m11) − m22) × 2.0; `x` = `s` × 0.25; `y` = (m01 + m10) / `s`; `z` =
     (m20 + m02) / `s`; `w` = (m12 − m21) / `s`.
  4. Otherwise, if m11 > m22: `s` = sqrt(((m11 + 1.0) − m00) − m22) ×
     2.0; `x` = (m01 + m10) / `s`; `y` = `s` × 0.25; `z` = (m12 + m21) /
     `s`; `w` = (m20 − m02) / `s`.
  5. Otherwise: `s` = sqrt(((m22 + 1.0) − m00) − m11) × 2.0; `x` = (m20 +
     m02) / `s`; `y` = (m12 + m21) / `s`; `z` = `s` × 0.25; `w` = (m01 −
     m10) / `s`.
  The comparisons in steps 3 and 4 are strict "greater than" (ties go to
  the later case).

### Patch_PrepareControlGrid (group, patchIndex, indices, format, vertexData)

Original: func_089AE8C4

- **Description:** gathers the 16 control vertices of one patch, turns
  the grid so that its long edges run the same way, recentres its texture
  coordinates and writes the result into the patch's own buffer.
- **Inputs:** `group`, the patch group of `PatchGroup_Build?` (its u32 at
  0x08 is the address of an array of per-patch buffer addresses);
  `patchIndex`; `indices`, 16 u16 vertex indices; `format`, the vertex
  format; `vertexData`, the group's packed vertices.
- **Behaviour:** **[exact]**:
  1. For `k` = 0 to 15: `VertexFormat_Read?(format, vertexData,
     indices[k], 0, cp[k])` into a local grid of 16 generic vertices; cp[r
     × 4 + c] is row `r`, column `c`.
  2. Edge lengths (each one `Vec3_Length?(Vec3_Sub?(next, current))` of
     positions, VFPU), summed from 0.0 in order k = 0, 1, 2:
     `rowFirst` += |cp[k+1] − cp[k]|; `colFirst` += |cp[4k+4] − cp[4k]|;
     `rowLast` += |cp[13+k] − cp[12+k]|; `colLast` += |cp[4k+7] −
     cp[4k+3]|. Within one k the four sums are updated in that order.
  3. If (`rowFirst` < `colFirst` and `rowLast` < `colFirst`) or
     (`rowFirst` < `colLast` and `rowLast` < `colLast`), turn the grid: copy
     it, then new cp[r × 4 + c] = old cp[c × 4 + (3 − r)].
  4. Texture range: start with `uMin` = `uMax` = U of cp[0] and `vMin` =
     `vMax` = V of cp[0]; for k = 1 to 15: if U < `uMin`, `uMin` = U;
     otherwise if U > `uMax`, `uMax` = U. Same for V.
  5. `du` = float(truncate((`uMax` + `uMin`) × 0.5)), `dv` likewise
     (truncation toward zero to an integer, then back to float). Subtract
     `du` from every U and `dv` from every V.
  6. For `k` = 0 to 15: `VertexFormat_Write?(format, buffers[patchIndex],
     k, 0, cp[k])`.

### PatchSet_Unpack (set, source, materials, flags)

Original: func_089AED80

- **Description:** builds a patch set from its packed chunk (chunk type
  0x23 of `Model_Unpack?`).
- **Inputs:** `set`, 16 bytes (u32 count, ptr items); `source`, the chunk;
  `materials`, the material table; `flags`, u32 (bit 1: passed on as
  `tint`).
- **Behaviour:** **[exact]**:
  1. `Reader_Open?(reader, source)`. `set.count` = the chunk's first u32;
     `set.items` = `Mem_Alloc(count × 4)`.
  2. `tint` = 1 if `flags` AND 2, else 0. `m` = 0.0 (set once, before
     the loop). **[quirk Q-1002]**
  3. For each record `r` from 0 while `r` < `set.count` (re-read each
     time):
     1. `rf` = the record's flags. Read its six bound values (x min, x
        max, y min, y max, z min, z max). For each in that order: if |v|
        > `m`, `m` = |v|.
     2. If `m` ≤ 1.0, `m` = 1.0. Then if `m` > 512.0: `m` = 1.0 and clear
        bit 0x1000 of `rf`. Otherwise, if `rf` has any of 0x0C000000: `m`
        = 512.0 and set 0x1000. Then, if `rf` lacks 0x1000, `m` = 1.0.
        `m` is this record's scale.
     3. `n` = vertex count; `verts` = `Mem_AllocFromEnd(n × 0x44)`. For
        each vertex `i`: position = v[0..2] if `m` = 1.0, else each
        divided by `m`; U, V = v[8], v[9]; normal = (0.5, 0.5, 0.5);
        colour: A = v[7] × 255; R, G, B = v[4], v[5], v[6] × `k`, with `k`
        = 128.0 if `rf` has 0x20000 and not 0x400000, else 255.0. The
        weights are not written.
     4. `p` = patch count; `patches` = `Mem_AllocFromEnd(p × 0x28)`. For
        each patch `j`: copy word 0 (material index) and word 1 (flags) to
        0x00 and 0x04, and the 16 indices as u16 to 0x08 onward. If the
        material index is not −1 and `materials.entries[index]` is not 0:
        `bits` = 1 if the patch flags have 0x80000, else 0; if they lack
        0x20000 or have 0x400000: `bits` |= 1 and
        `Material_SetBlendFunc(material, 0, 2, 3, 0xFFFFFF, 0xFFFFFF)`.
        Then the material's flags byte |= `bits`.
     5. `item` = `Mem_Alloc(0x1C)` → `set.items[r]`.
        `PatchGroup_Build?(item, verts, patches, p, n, materials, rf,
        tint)`; then `item`'s f32 at 0x08 = `m`.
     6. `Heap_Free(&verts)`, `Heap_Free(&patches)`.
  4. `Reader_Close?(reader, 0)`.

### SkinSet_Free (set)

Original: func_089AF970

- **Behaviour:** for each skin (`count` re-read each time) call
  `Skin_Free`; if `skins` is set, `Heap_Free(&set.skins)`; `count` = 0.
  **[quirk Q-1006]**

### SkinSet_Unpack (set, source, materials)

Original: func_089AF9EC

- **Description:** builds a skin set from chunk type 9.
- **Behaviour:**
  1. `Reader_Open?(reader, source)`; `set.count` = the chunk's first u32.
  2. Debug print `Num Skins: %d\n` with the count.
  3. `set.skins` = `Mem_Alloc(count × 0x24)`. For each `i`:
     `Skin_Build(&skins[i], SkinRec?(reader, i), materials)`.
  4. `Reader_Close?(reader, 0)`.

### SkinSet_Draw (set, skeleton, matrix)

Original: func_089AFACC

- **Behaviour:** if `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1,
  1.0)`. Then `Skin_Draw(&skins[i], skeleton, 0)` for each skin in order.

### Skin_CountMaterials (skin, record) -> count

Original: func_089AFB5C

- **Description:** the number of distinct material indices among the
  record's triangles. `skin` is not used.
- **Output:** u8.
- **Behaviour:** keep a list (32 slots, see Q-1005) and a u8 count `n` =
  0. For each triangle in order: if its material index (u32) is not among
  the first `n` list entries, append it and `n` = (`n` + 1) AND 0xFF.
  Return `n`.

### Skin_CountTriangles (skin, record, material) -> count

Original: func_089AFC18

- **Inputs:** `material`, u8. **Output:** u16.
- **Behaviour:** count the triangles whose material index equals
  `material`; return the count AND 0xFFFF. `skin` is not used.

### Skin_Free (skin)

Original: func_089AFC9C

- **Behaviour:** nothing. **[quirk Q-1006]**

### Skin_Draw (skin, skeleton, matrix)

Original: func_089AFCA4

- **Behaviour:** **[exact]**:
  1. If `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1, 1.0)`.
  2. For `k` from 0 while `k` < `boneCount` (re-read each time): `m` =
     the matrix at 0xC0 of bone record `bones[k]`. If `scale` = 1.0,
     `Gu_BoneMatrix(k, m)`. Otherwise build a copy whose rows 0–2 have
     their first three values multiplied by `scale` (fourth values and row
     3 unchanged) and send that.
  3. `Gu_Enable(10)` (lighting).
  4. For each batch `b` (`batchCount` re-read): `Material_Apply(material)`,
     then `Gu_DrawArray?(3, format GE type, indexCount, indices,
     vertices)`. **[quirk Q-1003]**

### Skin_Build (skin, record, materials)

Original: func_089AFE78

- **Behaviour:** **[exact]**:
  1. `vertexCount` = record word 0 (u16). `batchCount` =
     `Skin_CountMaterials(skin, record)`. `boneCount` = record word 7
     (u8); `bones` = `Heap_Alloc(16, boneCount)`, filled from the record's
     byte list at 0x20.
  2. `VertexFormat_Init(format, 0x49020808 if vertexCount < 256 else
     0x49020408)`. `vertices` = `Heap_Alloc(16, stride × vertexCount)`.
  3. `m` = 0.0; for each vertex, for v[0], v[1], v[2]: if |v| > `m`, `m`
     = |v|. `scale` = 1.0 if `m` ≤ 1.0, else `m`.
  4. For each vertex `i`: generic vertex with position v[0..2] (divided by
     `scale` unless `scale` ≤ 1.0), normal v[3..5], colour 0xFFFFFFFF,
     U, V = v[10], v[11]; the 8 weights 0.0, then weight[`j`] = v[14 + `j`]
     for `j` < `boneCount` **[quirk Q-1005]**;
     `VertexFormat_Write?(format, vertices, i, 0, vertex)`.
  5. `batches` = `Heap_Alloc(16, batchCount × 12)`. For each batch `b`:
     `indexCount` = 3 × `Skin_CountTriangles(skin, record, b)` (u16);
     `indices` = `Heap_Alloc(16, indexCount × 2)`; `material` =
     `materials.entries[b]` **[quirk Q-1004]**; then for each triangle
     whose material index is `b`, append its three vertex indices as u16.

### ShadowVolumes_Begin ()

Original: func_089B02C4

- **Behaviour:** `shadowCount` = 0; `shadowCollecting` = 1.

### ShadowVolumes_Flush ()

Original: func_089B02DC

- **Description:** draws every queued shadow volume into the stencil
  buffer (depth-fail method) and darkens the stencilled pixels with one
  half-transparent black screen rectangle.
- **Behaviour:** **[exact]** order:
  1. If `shadowCollecting` is 0 or `shadowCount` ≤ 0, go to step 9.
  2. `saved` = `depthWrite`. `front`, `back` = 0, 1 if `mirrorFaces?` is
     0, else 1, 0. `Render_SetDepthWrite(0)`;
     `Material_Apply(defaultMaterial?)`; `materialsOn` = 0;
     `Gu_BlendFunc?(0, 10, 10, 0, 0xFFFFFF)` (colour unchanged).
  3. Write: 0x21000001, 0x23000001, 0x17000000, 0x1E000000, 0x22000000,
     0x1D000001, 0x24000001, 0xDC0F0101 (stencil: always, ref 1, mask
     0x0F).
  4. For each queue entry in order: `Gu_StencilOp?(0, 4, 0)`;
     `Gu_FrontFace(back)`; `Mesh_Draw(mesh, matrix, 0x60000, 1)`;
     `Gu_StencilOp?(0, 5, 0)`; `Gu_FrontFace(front)`; `Mesh_Draw(mesh,
     matrix, 0x60000, 1)`.
  5. `Gu_Disable(5)`; `Gu_StencilOp?(0, 0, 0)`; `Gu_StencilFunc?(3, 0,
     0x0F)` (not equal to 0); `materialsOn` = 1;
     `Material_Apply(defaultMaterial?)`.
  6. `Gfx_AllocRectVertices?(&v, 1)`. Corner 0: x 0, y 0, z 0xFFFF.
     Corner 1: x = screen width, y = screen height (each converted as an
     unsigned 32-bit value to float, truncated, stored as 16 bits), z
     0xFFFF. `Gu_BlendFunc?(0, 2, 3, 0, 0)`; `Gu_Disable(9)`;
     `Gu_Disable(10)`; `Gu_Color(0xFFFFFFFF)`; both corners' colour =
     0x80000000; `Gu_Enable(4)`; `Gfx_DrawRects?(v, 1, 0xFFFF)`;
     `Gu_Disable(4)`.
  7. Write 0x22000001, 0x24000000.
  8. `Render_SetDepthWrite(saved)`.
  9. `shadowCollecting` = 0.

### ShadowVolume_Add (mesh, matrix, flags, option)

Original: func_089B0648

- **Behaviour:**
  1. If `shadowCollecting` is 0: `Mesh_Draw(mesh, matrix, flags,
     option)` and return.
  2. If `mesh` is 0 or `shadowCount` ≥ 32, do nothing. **[quirk Q-1011]**
  3. Otherwise copy the 16 floats of `matrix` and `mesh` into entry
     `shadowCount`, then `shadowCount` += 1.

### Submesh_Init (sub, material, stripCount)

Original: func_089B0784

- **Behaviour:** if `material` is not 0, store it (otherwise the field is
  left as it was). `stripCount` = `stripCount` (u16); `strips` =
  `Mem_Alloc(stripCount × 8)`, every strip set to (0, 0); `list` = 0.

### Submesh_Free (sub)

Original: func_089B0804

- **Behaviour:** if `strips` is set: for each strip, if `data` is set
  `Heap_Free(&strip.data)`; `count` = 0. Then `Heap_Free(&strips)`. Then,
  if `list` is set, `Heap_Free(&list)`. The material is left alone.

### Submesh_SetStrip (sub, index, count, indices, format, vertexData)

Original: func_089B08A8

- **Behaviour:** strip `index`: `count` = `count`; `data` =
  `Heap_Alloc(16, count × stride)`; for `i` < `count` (signed): copy
  `stride` bytes from vertex `indices[i]` of `vertexData` (u32 indices) to
  position `i` of `data`.

### Submesh_Draw (sub, format, flags, option)

Original: func_089B0998

- **Behaviour:** only `sub` is used. If `material` is 0, nothing.
  Otherwise `p` = `Material_Emit(material, Gu_ListPosition(), 0)`; if
  `list` is set, write base + call words for `list`;
  `Gu_SetListPosition(p)`. **[quirk Q-1012]**

### Submesh_DrawGlow (sub, format, flags, option, level)

Original: func_089B0A30

- **Description:** draws a submesh additively, tinted grey by `level`.
- **Inputs:** `level`, u8. `format`, `flags`, `option` are not used.
- **Behaviour:** **[exact]**:
  1. `g` = (((`level` >> 1) × `ambientAlpha`) >> 8) AND 0xFF; `grey` =
     `g` << 16 OR `g` << 8 OR `g`.
  2. If `material` is 0, nothing more. **[quirk Q-1012]**
  3. `p` = `Material_Emit(material, Gu_ListPosition(), 0)`; write
     0x55FFFFFF, 0x580000FF, 0x56FFFFFF, 0x57FFFFFF, 0xDF0000AA (both
     factors fixed), 0xE0000000 OR `grey`, 0xE1FFFFFF; if `list` is set,
     base + call words for it. `Gu_SetListPosition(p)`.

### Submesh_BuildList (sub, format, flags)

Original: func_089B0B84

- **Behaviour:** **[exact]**
  1. `list` = `Heap_Alloc(16, Submesh_ListSize(sub))`.
  2. Word 0: 0x12000000 OR (the format's GE type AND NOT 0x1800).
  3. For each strip: base + vertex-address words for `data`, then
     0x04000000 OR `count` OR (0x20000 if ((`flags` AND 0x70000000) >>
     28) = 4, else 0x40000).
  4. Then 0x0B000000. Store `list` in the submesh.

### Submesh_RelocateList (sub)

Original: func_089B0CB0

- **Behaviour:** rewrites, for each strip `i`, the base and
  vertex-address words at word positions 1 + 3`i` and 2 + 3`i` of `list`
  for the strip's current `data` address (the primitive words are left).

### Submesh_ListSize (sub) -> bytes

Original: func_089B0D40

- **Behaviour:** return (3 × `stripCount` + 3) × 4. **[quirk Q-1012]**

### Groups_UseMaterial (unused, groups, count, material) -> 0 or 1

Original: func_089B0D58

- **Behaviour:** 1 if any of the first `count` (unsigned) 16-byte face
  groups has word 0 equal to `material`, else 0.

### Mesh_Build (mesh, vertices, groups, groupCount, vertexCount, morphCount, materials, flags)

Original: func_089B0D98

- **Description:** turns generic vertices and face groups into a mesh:
  one submesh per used material, one strip per face group.
- **Inputs:** `vertices`, `morphCount` × `vertexCount` generic vertices
  (target by target); `groups`, 16-byte face groups (word 0 material
  index, word 2 vertex count, word 3 address of u32 indices).
- **Behaviour:** **[exact]**:
  1. `used` = number of material indices `k` < `materials.count` for which
     `Groups_UseMaterial(mesh, groups, groupCount, k)`.
  2. Vertex flags: 0x800 if `vertexCount` < 256 (unsigned) else 0x400;
     OR 0x40000000 if `flags` has 0x1000 else 0x80000000; OR 0x01000000 if
     `flags` has 0x2000 else 0x04000000; OR 0x200000 if `flags` has
     0x20000 else 0x08000000; OR `morphCount` << 4.
     `VertexFormat_Init(mesh.format, that)`.
  3. `submeshes` = `Mem_Alloc(used × 16)`; `vertexCount` = `vertexCount`;
     `temp` = `Mem_AllocFromEnd(vertexCount × stride)`; `submeshCount` =
     `used`.
  4. For `m` < `morphCount`, for `v` < `vertexCount`:
     `VertexFormat_Write?(format, temp, v, m, vertices[m × vertexCount +
     v])`.
  5. `scale` = 1.0, `morph` = 1.0.
  6. `s` = 0. For each `k` < `materials.count` that the groups use:
     `Submesh_Init(submeshes[s], materials.entries[k], n)` where `n` =
     groups with material `k`; then for those groups in order,
     `Submesh_SetStrip(submeshes[s], j, count, indices, format, temp)` with
     `j` = 0, 1, …; `Submesh_BuildList(submeshes[s], format, flags)`; `s`
     += 1.
  7. `Heap_Free(&temp)`.

### Mesh_Free (mesh)

Original: func_089B10C8

- **Behaviour:** `Submesh_Free` on each submesh, then
  `Heap_Free(mesh)` (the word at 0x00: frees the submesh array). The mesh
  block itself is freed by the caller.

### Mesh_Draw (mesh, matrix, flags, option)

Original: func_089B1134

- **Behaviour:** **[exact]**:
  1. `light` = 1 if `flags` lacks 0x20000. `cull` = 0 if (`flags` AND
     0x70000000) = 0x40000000 or `flags` has 0x4000, else 1.
  2. At the list position: if the morph count is not 0 and `morph` ≠
     `lastMorphWeight`: write 0x2C000000 OR Float24(`morph`), 0x2D000000
     OR Float24(1.0 − `morph`); `lastMorphWeight` = `morph`.
     **[quirk Q-1013]**
  3. Write 0x17000000 OR `light`, 0x1C000001, 0x1D000000 OR `cull`; set
     the list position.
  4. If `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1, scale)`.
  5. `Submesh_Draw(submesh, format, flags, option)` for each submesh.
  6. Write 0x17000000, 0x1C000000, 0x1D000000.

### Mesh_DrawGlow (mesh, matrix, flags, option, level)

Original: func_089B12FC

- **Inputs:** `option`, `level`, u8.
- **Behaviour:** **[exact]**:
  1. `clip` = 1 if `flags` has 0x40000 and `option` ≠ 0, else 0. `cull`
     as in `Mesh_Draw`. `saved` = `depthWrite`.
  2. Write 0xE7000001; the morph words exactly as `Mesh_Draw` step 2;
     0x17000000, 0x1C000000 OR `clip`, 0x1D000000 OR `cull`.
  3. If `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1, scale)`.
  4. `Submesh_DrawGlow(submesh, format, flags, option, level)` for each.
  5. Write 0x1C000000, 0x1D000000, 0xE7000000 OR (1 if `saved` is 0,
     else 0).

### Mesh_GetBoundsCentre (mesh, out)

Original: func_089B14FC

- **Behaviour:** **[exact]**:
  1. `min` = (100000, 100000, 100000), `max` = (−100000, −100000,
     −100000).
  2. For each submesh, strip and vertex `i` < `count`:
     `VertexFormat_Read?(format, data, i, 0, v)`; `p` = v.position ×
     `scale` (each component); per component: `min` = `p` unless `min` <
     `p`; `max` = `p` if `max` ≤ `p`.
  3. `out` = `Vec3_Scale?(Vec3_Add?(min, max), 0.5)`.

### Mesh_GetBoundsSize (mesh, out)

Original: func_089B1744

- **Behaviour:** steps 1–2 of `Mesh_GetBoundsCentre`, then `out` =
  `Vec3_Sub?(min, max)`. **[quirk Q-1007]**

### Mesh_SavedSize (mesh) -> bytes

Original: func_089B1970

- **Behaviour:** **[exact]** `s` = 0.
  1. For each submesh with `strips` set, each strip: `s` += `count` ×
     stride, then `s` = align4(`s`).
  2. For each submesh with `strips` set: `s` += `stripCount` × 8.
  3. For each submesh with `list` set: `s` += `Submesh_ListSize`.
  4. `s` += `submeshCount` × 16; `s` = align16(`s`). Return `s` + 0x20.

### Mesh_Load (mesh, base, materials)

Original: func_089B1AE4

- **Description:** turns a saved mesh's offsets back into addresses.
- **Behaviour:** if `submeshes` is 0, return. Otherwise `submeshes` +=
  `base`; for each submesh: if `material` has top byte 0xFF, replace it
  with `materials[material AND 0xFFFFFF]` when `materials` is not 0
  (otherwise leave it); else if it is not 0, add `base`. If `strips` is
  not 0, add `base`, and add `base` to each non-zero strip `data`. If
  `list` is not 0, add `base` and `Submesh_RelocateList(submesh)`.

### MeshSet_Free (set)

Original: func_089B1C60

- **Behaviour:** for each mesh: `Mesh_Free(mesh)`, then
  `Heap_Free(&items[i])`. Then if `items` is set, `Heap_Free(&items)`;
  `count` = 0.

### MeshSet_Get (set, index) -> mesh

Original: func_089B1CEC

- **Behaviour:** `items[index]` if `index` < `count` (unsigned), else 0.

### MeshSet_SavedSize (set) -> bytes

Original: func_089B1D1C

- **Behaviour:** `s` = 0x10 + the sum of `Mesh_SavedSize` of each mesh +
  `count` × 4; if `count` mod 4 ≠ 0, `s` += (4 − `count` mod 4) × 4.

### MeshSet_Save (set, out, base) -> end

Original: func_089B1DB8

- **Behaviour:** **[exact]**:
  1. Copy the 16 set bytes to `out`; `p` = `out` + 0x10.
  2. If `items` is set and `count` > 0: for each mesh, `p` =
     `Mesh_Save(mesh, p, base)`. Then at `p` write, for each `i`,
     `Reloc_Lookup?(items[i])`; `Reloc_Register?(items, p − base)`; `p` +=
     `count` × 4; `p` = align16(`p`).
  3. If `items` is set, the copy's `items` = `Reloc_Lookup?(items)`.
     Return `p`.

### MeshSet_Load (set, base, materials)

Original: func_089B1EF8

- **Behaviour:** if `items` is 0, nothing. Otherwise `items` += `base`;
  for each `i`: `items[i]` += `base`; `Mesh_Load(items[i], base,
  materials)`.

### Mesh_GetAverageNormal (mesh, out)

Original: func_089B1FA4

- **Behaviour:** **[exact]**:
  1. `sum` = (0, 0, 0).
  2. For each submesh and strip, for `i` from 2 while `i` < `count`: read
     vertices `i` − 2, `i` − 1, `i` (`VertexFormat_Read?`, morph 0); their
     positions × `scale` are `A`, `B`, `C`. `n` =
     `Vec3_Normalize?(Vec3_Cross?(C − A, B − A))`; `sum` = `sum` + `n`.
     **[quirk Q-1008]**
  3. `out` = `Vec3_Normalize?(sum)`.

### Mesh_Save (mesh, out, base) -> end

Original: func_089B2224

- **Description:** writes the mesh and everything it owns into one block
  at `out`; addresses become offsets from `base`.
- **Behaviour:** **[exact]**, `p` = `out`:
  1. For each submesh with `strips` set, each strip:
     `Reloc_Register?(data, p − base)`; copy `count` × stride bytes; `p`
     += that; `p` = align4(`p`).
  2. For each submesh with `strips` set: `Reloc_Register?(strips, p −
     base)`; copy `stripCount` × 8 bytes; in the copy, each strip whose
     `data` is set gets `Reloc_Lookup?(data)`; `p` += `stripCount` × 8.
  3. For each submesh with `list` set: `Reloc_Register?(list, p − base)`;
     copy `Submesh_ListSize` bytes; `p` += that.
  4. `Reloc_Register?(submeshes, p − base)` (even if 0). For each
     submesh: copy its 16 bytes; in the copy replace a set `material`,
     `strips`, `list` with `Reloc_Lookup?` of it; `p` += 16.
  5. `p` = align16(`p`); copy the 0x20-byte mesh; `Reloc_Register?(mesh,
     p − base)`; if `submeshes` is set the copy's field =
     `Reloc_Lookup?(submeshes)`. Return `p` + 0x20.
  The lists are copied unchanged (absolute addresses); `Mesh_Load` fixes
  them.

### MeshSet_Unpack (set, source, materials, flags)

Original: func_089B255C

- **Description:** builds a mesh set from chunk type 7.
- **Inputs:** `flags`: bits 0 and 1 are passed to `Mesh_Build` as two
  extra values it never reads.
- **Behaviour:** **[exact]**:
  1. `Reader_Open?(reader, source)`; `set.count` = the chunk's first u32.
     If 0: `Reader_Close?(reader, 0)` and return (`items` is not
     written).
  2. `set.items` = `Mem_Alloc(count × 4)`. `m` = 0.0 once.
     **[quirk Q-1002]**
  3. For each record `r`:
     1. `textured` = 1 if group 0's material index is not −1,
        `materials.entries[index]` is not 0 and that material's texture is
        not 0.
     2. `rf` = record flags; the scale `m` exactly as in `PatchSet_Unpack`
        step 3.1–3.2.
     3. `n` = vertices per morph, `t` = morph count; `verts` =
        `Mem_AllocFromEnd(t × n × 0x44)`. For each source vertex in order:
        position = v[0..2] (÷ `m` unless `m` = 1.0); normal = v[3..5];
        colour A = v[9] × 255, R, G, B = v[6], v[7], v[8] × `k`, `k` =
        128.0 only if `textured`, `rf` has 0x20000 and `rf` lacks 0x400000,
        else 255.0; U, V = v[10], v[11].
     4. `g` = group count; `groups` = `Mem_AllocFromEnd(g × 16)`. For each
        group: word 0 = material index, word 1 = source flags, word 2 =
        count, word 3 = `Mem_AllocFromEnd(count × 4)` filled with the
        indices. Material adjustment exactly as `PatchSet_Unpack` step
        3.4, using the group's flags.
     5. `mesh` = `Mem_Alloc(0x20)` → `items[r]`; `Mesh_Build(mesh, verts,
        groups, g, n, t, materials, rf)`; `scale` = `m`.
     6. `Heap_Free(&verts)`; `Heap_Free` of each group's indices; then
        `Heap_Free(&groups)`.
  4. `Reader_Close?(reader, 0)`.

### SkinMeshSet_Free (set)

Original: func_089B2D00

- **Behaviour:** for each item: `SkinMesh_Free(item)`,
  `Heap_Free(&items[i])`. Then if `items` is set, `Heap_Free(&items)`;
  `count` = 0.

### SkinMeshSet_Draw (set, skeleton, matrix, option)

Original: func_089B2D8C

- **Behaviour:** if `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1,
  1.0)`. Then `SkinMesh_Draw(item, skeleton, 0, option)` for each item.

### SkinMeshSet_Load (set, base, materials)

Original: func_089B2E30

- **Behaviour:** as `MeshSet_Load`, with `SkinMesh_Load`.

### SkinMeshSet_Unpack (set, source, materials)

Original: func_089B2EDC

- **Behaviour:** **[exact]**:
  1. `Reader_Open?(reader, source)`; `set.count` = the first u32;
     `set.items` = `Mem_Alloc(count × 4)`.
  2. One scale for the whole set: `m` = 0.0; for every record, its six
     bound values in order: if |v| > `m`, `m` = |v|. If `m` ≤ 1.0, `m` =
     1.0.
  3. For each record `r`:
     1. `n` = vertex count; `verts` = `Mem_AllocFromEnd(n × 0x44)`. For
        each vertex: position v[0..2] (÷ `m` unless `m` = 1.0), normal
        v[3..5], colour A, B, G, R = v[9], v[8], v[7], v[6] × 255, U, V =
        v[10], v[11], weights[0..7] = v[14..21].
     2. `g` = group count; `groups` as in `MeshSet_Unpack` step 3.4, but
        the material adjustment is: if the index is not −1, set the flags
        byte of `materials.entries[index]` to 0 (no check for 0).
        **[quirk Q-1010]**
     3. Call the record's "word 3" accessor (`SkinMeshRec_Unknown?`) and
        ignore the result.
     4. `mesh` = `Heap_Alloc(16, 0x28)` → `items[r]`.
        `SkinMesh_Build(mesh, verts, skinInfo, groups, g, n, materials,
        0)`; `scale` = `m`.
     5. Free `verts`, each group's indices, `groups`.
  4. `Reader_Close?(reader, 0)`.

### SkinSubmesh_Init (sub, material, stripCount)

Original: func_089B34BC

- **Behaviour:** identical to `Submesh_Init`.

### SkinSubmesh_Free (sub)

Original: func_089B353C

- **Behaviour:** identical to `Submesh_Free`.

### SkinSubmesh_SetStrip (sub, index, count, indices, format, vertexData)

Original: func_089B35E0

- **Behaviour:** identical to `Submesh_SetStrip`.

### SkinSubmesh_Draw (sub, option)

Original: func_089B36D0

- **Behaviour:** identical to `Submesh_Draw` (`option` unused).

### SkinSubmesh_ListSize (sub) -> bytes

Original: func_089B3768

- **Behaviour:** return (3 × `stripCount` + 2) × 4.

### SkinSubmesh_BuildList (sub, format)

Original: func_089B3780

- **Behaviour:** as `Submesh_BuildList`, but the list is
  `SkinSubmesh_ListSize` bytes and every primitive word is 0x04040000 OR
  `count` (triangle strip).

### SkinSubmesh_RelocateList (sub)

Original: func_089B3878

- **Behaviour:** identical to `Submesh_RelocateList`.

### SkinGroups_UseMaterial (unused, groups, count, material) -> 0 or 1

Original: func_089B3908

- **Behaviour:** identical to `Groups_UseMaterial`.

### SkinMesh_Build (mesh, vertices, skinInfo, groups, groupCount, vertexCount, materials, coloured)

Original: func_089B3948

- **Inputs:** `coloured`, u8 (the only caller passes 0).
- **Behaviour:** **[exact]**:
  1. `boneCount` = `skinInfo` word at 0x14 (u8); `bones` =
     `Heap_Alloc(16, boneCount)`, copied from `skinInfo` + 0x18.
  2. `used` = 0. For each `k` < `materials.count`: if the entry is not 0,
     `Material_SetBlendFunc(entry, 0, 2, 3, 0xFFFFFF, 0xFFFFFF)` and, if
     `SkinGroups_UseMaterial(mesh, groups, groupCount, k)`, `used` += 1.
  3. Flags: 0x41020808 if the mesh's `vertexCount` field (not yet set:
     **[quirk Q-1009]**) is < 256, else 0x41020408; OR 0x200000 if
     `coloured`, else 0x08000000. `VertexFormat_Init(format, flags)`.
  4. `submeshes` = `Mem_Alloc(used × 16)`; `submeshCount` = `used`;
     `temp` = `Mem_AllocFromEnd(vertexCount × stride)`; `vertexCount`
     field = `vertexCount`.
  5. `VertexFormat_Write?(format, temp, v, 0, vertices[v])` for each `v`.
  6. `scale` = 1.0.
  7. For each `k` < `materials.count` used by the groups (null entries
     included, **[quirk Q-1010]**): `SkinSubmesh_Init`,
     `SkinSubmesh_SetStrip` per group, `SkinSubmesh_BuildList(sub,
     format)`, as in `Mesh_Build` step 6.
  8. `Heap_Free(&temp)`.

### SkinMesh_Free (mesh)

Original: func_089B3C94

- **Behaviour:** `Heap_Free(mesh)` (frees `bones`); `SkinSubmesh_Free`
  on each submesh; `Heap_Free(&submeshes)`.

### SkinMesh_Draw (mesh, skeleton, matrix, option)

Original: func_089B3D04

- **Behaviour:** **[exact]**:
  1. Write 0x17000001, 0x1C000000, 0x1D000001.
  2. If `matrix` is not 0, `Gfx_SetWorldMatrix?(matrix, 1, 1.0)`.
  3. Write 0x2A000000; then for each `k` < `boneCount`: `m` = the matrix
     at 0x40 of bone record `bones[k]`; for rows 0, 1, 2, columns 0, 1, 2:
     0x2B000000 OR Float24(m[row][col] × `scale`) (VFPU product), then for
     row 3, columns 0–2: 0x2B000000 OR Float24(m[3][col]) (not scaled).
  4. `SkinSubmesh_Draw(submesh, option)` for each submesh.
  5. Write 0x17000000, 0x1D000000.

### SkinMesh_Load (mesh, base, materials)

Original: func_089B3F7C

- **Behaviour:** if `submeshes` is not 0, relocate exactly as
  `Mesh_Load` (with `SkinSubmesh_RelocateList`). Then, in all cases, if
  `bones` is not 0, `bones` += `base`.

## Quirks

- **Q-1000, quaternion product writes w first.** `Quat_Multiply` stores
  `w` before computing `x`, `y`, `z`; if `out` is the same quaternion as
  `a` or `b`, those three use the new `w`. The engine computes in the
  same order and reads the inputs again after the first store.
- **Q-1001, slerp of perpendicular quaternions.** When dot(a, b) is
  exactly ±0, `Quat_Slerp` (and the quaternion part of
  `Transform_BlendArray`) returns `a` for every `t`, without the
  normalisation.
- **Q-1002, scale maximum carried between records.** `PatchSet_Unpack`
  and `MeshSet_Unpack` set their running maximum to 0 once, before the
  record loop; each record starts from the previous record's final scale
  (1.0, 512.0 or the previous maximum). It changes the result only for a
  record whose flags have 0x1000 and none of 0x0C000000, whose own bounds
  are smaller than an earlier such record's scale: it gets that larger
  scale.
- **Q-1003, skin index size.** `Skin_Build` stores u16 indices, but for a
  skin with fewer than 256 vertices the format flags (no 0x400) make the
  GE type say 8-bit indices, and `Skin_Draw` passes that type unchanged:
  the indices are read as bytes (low byte, 0, next low byte, …). Whether
  any shipped model has chunk-9 skins is to verify.
- **Q-1004, skin batch numbering.** Batch `b` takes material table entry
  `b` and the triangles whose material index equals `b`, not the `b`-th
  distinct index counted by `Skin_CountMaterials`. Triangles with an index
  ≥ the distinct count are never drawn.
- **Q-1005, skin limits.** `Skin_CountMaterials` keeps its distinct
  indices in a 32-slot list with no bound (a 33rd distinct index
  overwrites other local data). `Skin_Build` writes `boneCount` weights:
  above 8 they overwrite the vertex position, then normal and colour.
- **Q-1006, skins are never freed.** `Skin_Free` does nothing, so
  `SkinSet_Free` leaks every skin's vertices, bones, batches and index
  arrays.
- **Q-1007, bounds "size" is negative.** `Mesh_GetBoundsSize` returns
  min − max (each component ≤ 0); for a mesh without vertices it is
  (200000, 200000, 200000).
- **Q-1008, strip winding ignored.** `Mesh_GetAverageNormal` uses the same
  vertex order for every triangle of a strip, so every second triangle
  contributes a normal facing the other way; for flat strips the sum
  cancels and the result can be the zero vector.
- **Q-1009, skin mesh reads its vertex count early.** `SkinMesh_Build`
  picks the index flag from the mesh's vertex count before setting it (a
  fresh heap block). Only the index bits of the GE type depend on it and
  the lists clear them: no visible effect. The engine may use any value
  but must store the resulting GE type unchanged.
- **Q-1010, null material slots in skin meshes.** `SkinMesh_Build` counts
  a material only if its table entry is not 0 but builds a submesh for
  every used index: a face group pointing at a null entry makes it write
  past the submesh array. `SkinMeshSet_Unpack` writes the flags byte of
  the entry without checking for 0. No shipped data is expected to do
  this (to verify).
- **Q-1011, shadow queue limit.** Shadow volumes after the 32nd in one
  frame are dropped silently.
- **Q-1012, submeshes without material are invisible.** All submesh draw
  functions skip a submesh whose material is 0, even if it has a list.
  `Submesh_ListSize` reserves one word more than the list uses (it is
  saved and copied with the list).
- **Q-1013, morph weight cache.** `lastMorphWeight` is compared by float
  equality and never reset (not between frames or lists); another mesh's
  draw with the same weight sends nothing.

## Open questions

- Functions outside this page, provisional names: `Model_Unpack?` (the
  caller of the four `*_Unpack` functions), `PatchGroup_Build?`,
  `Gfx_SetWorldMatrix?`, `VertexFormat_Write?`, `VertexFormat_Read?`,
  `Gu_BoneMatrix`, `Gu_DrawArray?`, `Gu_FrontFace`, `Gu_StencilOp?`,
  `Gu_StencilFunc?`, `Gu_BlendFunc?`, `Gu_Enable`, `Gu_Disable`,
  `Gu_Color`, the `Vec3_*?` helpers, the packed-record accessors
  (`MeshRec_*?`, `PatchRec_*?`, `SkinRec?`, `SkinMeshRec_*?`), and
  `defaultMaterial?`, `mirrorFaces?`.
- The `Vec3_*?` helpers store 4 floats; the fourth value written to
  `out` by `Mesh_GetBoundsCentre`, `Mesh_GetBoundsSize` and
  `Mesh_GetAverageNormal` is whatever their page says.
- The meaning of the record flag bits (0x1000 compressed positions,
  0x2000 small UVs, 0x20000 vertex colours without normals, 0x400000,
  0x80000, 0x0C000000) should be named by the model format page.
- Which callers draw with `Mesh_DrawGlow` and the shadow functions, and
  what sets `mirrorFaces?`.
- `Quat_ToMatrix`: whether the VFPU product gives exactly 0 in the fourth
  column and how its sums round, to be measured.

## Derived from

The functions named on each entry, the debug string `Num Skins: %d\n`,
the initial values of `lastMorphWeight` (−1.0) and the shadow globals in
the executable's data, the caller `Model_Unpack?` (which chunk type feeds
which unpacker), and the public documentation of the PSP graphics chip's
command set and of the VFPU instruction set.
