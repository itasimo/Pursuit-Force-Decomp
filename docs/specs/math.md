# Vector maths, save dialog and patch meshes

Three small subsystems that sit next to each other in the original:

1. **Vector and matrix maths**: 4×4 matrices, 3- and 4-component
   vectors, rotations, sine/cosine (both computed directly and through a
   table built at startup), arc cosine and a quadratic solver. Most of
   these run on the PSP's vector unit; the entries give the exact arithmetic
   and say where the vector unit's own approximations matter.
2. **Save dialog** (`SaveUtil_…`): the object behind the memory card
   screens of [game-data.md](game-data.md) (`MemoryCard_…`). It fills the
   PSP's save-data utility parameter block and drives the system save/load
   dialog. **PSP-only as a whole**: the PC engine replaces the system
   dialog and the storage, but must hand back the same status values to
   the game (see `SaveUtil_Update`). Also a decimal text to float parser
   (`Lib_StrToFloat`) that happens to sit here.
3. **Patch meshes**: meshes made of 4×4 Bézier patches (16 control points
   each), grouped by material into batches with a pre-built display list.
   Built at run time from a source mesh, relocated when loaded from a file,
   drawn and freed.

One entry per original function. *When* they are called belongs to the
pages of their callers.

## Data

All integers little-endian; "f32" is an IEEE single. All arithmetic on
this page is f32 unless an entry says otherwise.

### Vectors and matrices

| Kind | Layout |
|------|--------|
| vector | 4 × f32 (x, y, z, w), 16 bytes, **16-byte aligned**. "3-component" functions use x, y, z; what they do with w is said in each entry. |
| 2D vector | 2 × f32 (x, y), only 8 bytes read and written |
| matrix | 16 × f32, 64 bytes, 16-byte aligned, **row-major**: element `m[r][c]` at byte 16·r + 4·c. Row 3 holds the translation. Matrices transform **row vectors**: `v' = v · m` (as stated in [../formats/models.md](../formats/models.md)). |

Every function on this page reads all its inputs before writing its
output, so the output may be the same memory as an input.

"Row `r` of `m`" means the four floats at byte 16·r.

### Vector unit notes

The original computes most of these with the PSP's vector unit (VFPU).
Where an entry says **vector-unit sine** of an angle `a` (radians), the
original computes `q` = `a` × 0.63661975 (the f32 constant 2/π, f32
product) and takes the unit's sine of `q` quarter turns; likewise for the
cosine. **vector-unit arcsine** returns asin(x) × 2/π. **vector-unit
reciprocal** is the unit's approximation of 1/x. Square roots, products,
sums and dot products are ordinary f32 operations, sums done in the
order written. See Q-901 for how exact the approximations are.

### Trigonometry tables (built by `Math_InitTables`)

| Name | Type | Meaning |
|------|------|---------|
| acosTable | f32[8193] | `acosTable[i]` = acosf(float(i) × 2⁻¹³) for i = 0…8192 (C library `acosf`, f32) |
| cosTable | f32[8193] | `cosTable[i]` = cosf((float(i) × 6.2831855) × 2⁻¹³) for i = 0…8192 (C library `cosf`; product grouped as written, f32) |

The two tables are adjacent in memory: `cosTable` starts right after the
last entry of `acosTable` (this matters for Q-903). `cosTable` is read by
`CosTable_Lookup?` (outside this page, called by `Math_CosTable`);
`acosTable` is read outside this page.

### Save dialog object (0x650 bytes)

Bytes 0x000–0x5FF are the **parameter block of the PSP save-data utility**
(PSP-only; the field names are the utility's). Bytes 0x600–0x64F are the
game's own fields. `SaveUtil_Construct` sets up the game fields once;
`SaveUtil_SetText` fills the texts and images; `SaveUtil_Start` clears and
fills the parameter block and starts the system dialog.

Game fields:

| Offset | Type | Name | Meaning |
|--------|------|------|---------|
| 0x600 | ptr | gameName | product code text (`UCUS98640` in the game) |
| 0x604 | s32 | parentalLevel | 5 in the game |
| 0x608 | ptr | titleText | save title |
| 0x60C | ptr | subtitleText | save subtitle |
| 0x610 | ptr | detailText | save details |
| 0x614, 0x618 | ptr, u32 | iconData, iconSize | save icon image (PNG data in memory) |
| 0x61C, 0x620 | ptr, u32 | icon1Data, icon1Size | animated icon (0 in the game) |
| 0x624, 0x628 | ptr, u32 | backData, backSize | background image |
| 0x62C, 0x630 | ptr, u32 | soundData, soundSize | sound (0 in the game) |
| 0x634 | s32 | slot | the number put into the save name (`kind` of the callers) |
| 0x638 | ptr | dataBuffer | the save data in memory (`argA` of the callers) |
| 0x63C | u32 | dataSize | its size (`argB` of the callers) |
| 0x640, 0x644 | ptr, u32 | newIconData, newIconSize | icon of the "new save" entry |
| 0x648 | ptr | newTitle | title of the "new save" entry |
| 0x64C | s32 | language | the game's language number |

Parameter block fields written on this page:

| Offset | Type | Utility field | Written by |
|--------|------|---------------|------------|
| 0x000 | u32 | size of the block (0x600) | `SaveUtil_Start` |
| 0x004 | s32 | language (PSP numbering) | `SaveUtil_Start` |
| 0x008 | s32 | confirm button setting | `SaveUtil_Start` |
| 0x00C, 0x010, 0x014, 0x018 | s32 | priorities of the utility's graphics, access, font and sound threads | `SaveUtil_Start` |
| 0x01C | s32 | result (written by the utility; negative = error code) | read by `SaveUtil_Update` |
| 0x030 | s32 | dialog mode (table below) | setup functions |
| 0x038 | s32 | overwrite allowed | save and load setup |
| 0x03C | char[13] | game name | setup functions |
| 0x04C | char[20] | save name | setup functions |
| 0x060 | ptr | save name list | setup functions |
| 0x064 | char[13] | file name | save and load setup |
| 0x074, 0x078, 0x07C | ptr, u32, u32 | data buffer, buffer size, data size | save and load setup |
| 0x080 | char[0x80] | save title | `SaveUtil_SetupSave` |
| 0x100 | char[0x80] | save subtitle | `SaveUtil_SetupSave` |
| 0x180 | char[0x400] | details | `SaveUtil_SetupSave` |
| 0x580 | u8 | parental level | `SaveUtil_SetupSave` |
| 0x584 + 0x10·k | ptr, u32, u32 | file data k (k = 0 icon, 1 animated icon, 2 background, 3 sound): buffer, buffer size, size | `SaveUtil_SetupSave` |
| 0x5C4 | ptr | "new save" record | `SaveUtil_SetupSave` |
| 0x5DC | u8[16] | encryption key | `SaveUtil_Start` |

Dialog modes (PSP numbering) chosen by the game's request mode:

| Request mode | Setup function | Dialog mode | Name source |
|--------------|----------------|-------------|-------------|
| 0 | `SaveUtil_SetupSave` | 1 (automatic save) | save name |
| 1 | `SaveUtil_SetupSave` | 5 (save with a list) | name list, "new save" record B |
| 2 | `SaveUtil_SetupSave` | 3 (save) | save name, "new save" record A |
| 3 | `SaveUtil_SetupLoad` | 0 (automatic load) | save name |
| 4 | `SaveUtil_SetupLoad` | 4 (load with a list) | name list |
| 5 | `SaveUtil_SetupLoad` | 2 (load) | save name |
| 6 | `SaveUtil_SetupDelete` | 7 (delete from a list) | name list |

Static data used by the setup functions:

| Name | Type | Meaning |
|------|------|---------|
| nameList | 6 × char[20] | the save names `0000` … `0004`; the sixth entry starts with a 0 byte (end of list) |
| newSaveA, newSaveB | 0x14 bytes each | "new save" records: buffer (ptr), buffer size, size (u32 ×2), one unused word, then the title (ptr) at 0x10 |
| saveKey | u8[16] | `6E 0B 70 0D 72 0F 74 01 66 03 68 05 6A 07 6C 09`: the key the utility encrypts save files with. Only needed to read or write saves compatible with the original. |

The save name format is `%04d` (four decimal digits, zero-padded).

### Save dialog status values

`SaveUtil_Update` returns (callers in [game-data.md](game-data.md) test
6, 7 and 8):

| Value | Meaning |
|-------|---------|
| 6 | still running |
| 7 | finished, utility result 0 (or any other non-negative result except 1 and 2) |
| 8 | finished, utility result 1 |
| 0 | finished with utility result 2; or the utility reported an error when starting or updating; or the dialog is not running; or an error code with no category |
| 1–5 | finished with an error, by category (`SaveUtil_ErrorStatus`) |

### Patch meshes

**Patch set** (8 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x0 | u32 | count |
| 0x4 | ptr | array of `count` pointers to patch meshes (in a file: offsets) |

**Patch mesh** (0x1C bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u16 | batchCount |
| 0x02 | u16 | vertexCount (of the source mesh it was built from) |
| 0x04 | ptr | batches: `batchCount` batch records (in a file: offset) |
| 0x08 | f32 | scale, given to the model matrix when drawn |
| 0x0C | 3 × u32 | vertex format record: vertex size in bytes, format flags, GE vertex type (filled by `VertexFormat_Init`, [platform.md](platform.md)) |
| 0x18 | u32 | not used on this page |

**Patch batch** (0x10 bytes), all patches of one material:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x0 | ptr | material ([system.md](system.md)), or 0. In a file: 0xFF000000 + index into a material table, an offset, or 0 |
| 0x4 | u16 | patchCount |
| 0x6 | u16 | not used |
| 0x8 | ptr | array of `patchCount` pointers, each to a buffer of 16 control-point vertices in the mesh's vertex format |
| 0xC | ptr | the batch's display list, or 0 |

**Batch display list** (3 × `patchCount` + 3 words; command words as in
[gu.md](gu.md)):

1. 0x37000000 (patch primitive: triangles).
2. 0x12000000 OR (the mesh's GE vertex type with bits 11 and 12, the index
   format, cleared): vertex type, not indexed.
3. For each patch `i`: 0x10000000 OR (((buffer `i` >> 24) AND 0xF) << 16)
   (BASE); 0x01000000 OR (buffer `i` AND 0xFFFFFF) (vertex address);
   0x05000404 (draw a 4 × 4 Bézier patch).
4. 0x0B000000 (return).

**Source data** given to `PatchMesh_Build` (built by its caller):
vertices of 0x44 bytes each (only read by `Vertex_Pack?`, outside this
page), and polygons of 0x28 bytes:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s32 | material index into the material set, −1 for none |
| 0x04 | u32 | flags; for polygon 0: bit 0x1000 = 16-bit positions, bit 0x2000 = 8-bit texture coordinates (see `PatchMesh_Build`) |
| 0x08 | s16[16] | vertex indices of the 16 control points |

**Material set** (given to `PatchMesh_Build`): u32 count at 0x0, pointer
to an array of `count` material pointers at 0x4.

## Functions

### Mat_TransformVec4 (out, m, v)

Original: func_089AC7EC

- **Description:** transforms a 4-component row vector by a matrix.
- **Inputs:** `out`, vector; `m`, matrix; `v`, vector.
- **Output:** none (writes `out`).
- **Reads / changes:** `m`, `v`; writes the 4 floats of `out`.
- **Behaviour:** **[exact]**
  1. For each column `i` = 0…3: `out[i]` = ((`v.x`·`m[0][i]` +
     `v.y`·`m[1][i]`) + `v.z`·`m[2][i]`) + `v.w`·`m[3][i]`.

### Mat_RotateVec (out, m, v)

Original: func_089AC810

- **Description:** transforms x, y, z by the upper-left 3×3 of a matrix
  (no translation); w is copied.
- **Inputs:** `out`, vector; `m`, matrix (rows 0–2 read); `v`, vector.
- **Output:** none.
- **Behaviour:** **[exact]**
  1. For `i` = 0…2: `out[i]` = (`v.x`·`m[0][i]` + `v.y`·`m[1][i]`) +
     `v.z`·`m[2][i]`.
  2. `out.w` = `v.w`.

### Mat_Transpose (out, m)

Original: func_089AC834

- **Behaviour:**
  1. `out[r][c]` = `m[c][r]` for all 16 elements (all of `m` is read
     first).

### Mat_InverseRigid (out, m)

Original: func_089AC85C

- **Description:** inverts a rotation-plus-translation matrix by
  transposing the rotation.
- **Inputs:** `m`, matrix whose upper-left 3×3 `R` is a rotation and whose
  row 3 is the translation `t` (x, y, z).
- **Behaviour:** **[exact]**
  1. Rows 0–2 of `out`: `out[r][c]` = `m[c][r]` for `r`, `c` < 3, and
     `out[r][3]` = 0.0.
  2. Row 3: for `i` = 0…2, `out[3][i]` = −((`m[i][0]`·`t.x` +
     `m[i][1]`·`t.y`) + `m[i][2]`·`t.z`) (the dot product of row `i` with
     the translation, negated); `out[3][3]` = `m[3][3]`.

### Mat_RotationX (out, angle)

Original: func_089AC890

- **Inputs:** `angle`, f32 radians.
- **Behaviour:**
  1. `s`, `c` = vector-unit sine and cosine of `angle` **[quirk Q-901]**.
  2. `out` = identity, except `out[1][1]` = `c`, `out[1][2]` = −`s`,
     `out[2][1]` = `s`, `out[2][2]` = `c`.

### Mat_RotationY (out, angle)

Original: func_089AC8CC

- **Behaviour:**
  1. `s`, `c` as in `Mat_RotationX`.
  2. `out` = identity, except `out[0][0]` = `c`, `out[0][2]` = −`s`,
     `out[2][0]` = `s`, `out[2][2]` = `c`.

### Mat_RotationZ (out, angle)

Original: func_089AC908

- **Behaviour:**
  1. `s`, `c` as in `Mat_RotationX`.
  2. `out` = identity, except `out[0][0]` = `c`, `out[0][1]` = −`s`,
     `out[1][0]` = `s`, `out[1][1]` = `c`.

### Mat_RotationAxis (out, axis, angle)

Original: func_089AC944

- **Description:** rotation matrix about an axis (expected unit length;
  not normalised here).
- **Inputs:** `axis`, vector (x, y, z used); `angle`, f32 radians.
- **Behaviour:** **[exact]**
  1. `c`, `s` = vector-unit cosine and sine of `angle`; `k` = 1.0 − `c`.
  2. Write `a` = (`axis.x`, `axis.y`, `axis.z`). For rows `r` and columns
     `j` in 0…2: `out[r][j]` = (`a[j]` × `k`) × `a[r]`.
  3. Add `c` to `out[0][0]`, `out[1][1]`, `out[2][2]`.
  4. With `p` = (`a.x`·`s`, `a.y`·`s`, `a.z`·`s`): `out[0][1]` −= `p.z`;
     `out[0][2]` += `p.y`; `out[1][0]` += `p.z`; `out[1][2]` −= `p.x`;
     `out[2][0]` −= `p.y`; `out[2][1]` += `p.x`.
  5. `out[r][3]` = 0.0 for `r` < 3; row 3 = (0, 0, 0, 1).

### Mat_RotationXYZ (out, ax, ay, az)

Original: func_089AC9C0

- **Inputs:** three f32 angles in radians.
- **Behaviour:** **[exact]**
  1. Build `X` as `Mat_RotationX(ax)`, `Y` as `Mat_RotationY(ay)`, `Z` as
     `Mat_RotationZ(az)` (each with its own vector-unit sine and cosine).
  2. `T` = `X` · `Y`, then `out` = `T` · `Z` (ordinary row-major matrix
     products; each element is the sum over `k` = 0…3 in that order, f32).
     So a row vector is rotated about X first, then Y, then Z.

### Mat_Abs3 (out, m)

Original: func_089ACA4C

- **Behaviour:**
  1. For rows 0–2: `out[r][c]` = |`m[r][c]`| for `c` < 3, and
     `out[r][3]` = `m[r][3]` (not changed). Row 3 of `out` is not written.

### Vec2_Normalize (out, v)

Original: func_089ACA78

- **Inputs:** `out`, `v`: 2D vectors.
- **Behaviour:** **[exact]**
  1. `len` = sqrt(`v.x`·`v.x` + `v.y`·`v.y`) (f32 square root).
  2. If `len` equals 0.0: `out.x` = `out.y` = 0.0; return.
  3. `inv` = 1.0 / `len` (f32 division). `out.x` = `v.x`·`inv`, then
     `out.y` = `v.y`·`inv` (`v.y` read after `out.x` is written).

### Vec2_Normalize2 (out, v)

Original: func_089ACAD4

- **Behaviour:** identical to `Vec2_Normalize` (a second copy in the
  original).

### Vec_Add (out, a, b)

Original: func_089ACB30

- **Behaviour:**
  1. `out.xyz` = `a.xyz` + `b.xyz` (per component).
  2. `out.w` gets an unrelated value **[quirk Q-900]**.

### Vec_Sub (out, a, b)

Original: func_089ACB48

- **Behaviour:**
  1. `out.xyz` = `a.xyz` − `b.xyz`. `out.w`: **[quirk Q-900]**.

### Vec_Scale (out, v, s)

Original: func_089ACB60

- **Behaviour:**
  1. `out.xyz` = `v.xyz` × `s`; `out.w` = `v.w`.

### Vec_DivScalar (out, v, s)

Original: func_089ACB7C

- **Behaviour:**
  1. `r` = vector-unit reciprocal of `s` **[quirk Q-901]**.
  2. `out.xyz` = `v.xyz` × `r`; `out.w` = `v.w`.

### Vec_Cross (out, a, b)

Original: func_089ACB9C

- **Behaviour:** **[exact]**
  1. `out.x` = `a.y`·`b.z` − `a.z`·`b.y`; `out.y` = `a.z`·`b.x` −
     `a.x`·`b.z`; `out.z` = `a.x`·`b.y` − `a.y`·`b.x`; `out.w` = 0.0.

### Vec_Length (v) -> length

Original: func_089ACBB8

- **Output:** f32 sqrt((`v.x`·`v.x` + `v.y`·`v.y`) + `v.z`·`v.z`).

### Vec_LengthSq (v) -> lengthSq

Original: func_089ACBD4

- **Output:** f32 (`v.x`·`v.x` + `v.y`·`v.y`) + `v.z`·`v.z`. Three
  components only.

### Vec_Normalize (out, v)

Original: func_089ACBEC

- **Behaviour:**
  1. `len` = `Vec_Length(v)` (same arithmetic).
  2. If `len` is 0.0: `out.xyz` = 0. Otherwise `out.xyz` = `v.xyz` × the
     vector-unit reciprocal of `len` **[quirk Q-901]**.
  3. `out.w`: **[quirk Q-900]**.

### Vec_NormalizeLength (out, v) -> length

Original: func_089ACC18

- **Behaviour:** as `Vec_Normalize`; also returns `len` (f32).

### Vec_Dot (a, b) -> dot

Original: func_089ACC4C

- **Output:** f32 (`a.x`·`b.x` + `a.y`·`b.y`) + `a.z`·`b.z`.

### Vec4_Abs (out, v)

Original: func_089ACC68

- **Behaviour:** all four components: `out[i]` = |`v[i]`|.

### Vec_Lerp (out, a, b, t)

Original: func_089ACC7C

- **Inputs:** `t`, f32.
- **Behaviour:** **[exact]**
  1. `u` = 1.0 − `t`.
  2. `out.xyz` = `a.xyz`·`u` + `b.xyz`·`t` (both products first, then the
     sum); `out.w` = `a.w`.

### Vec_Max (out, a, b)

Original: func_089ACCA8

- **Behaviour:** `out.xyz` = per-component maximum of `a` and `b`;
  `out.w`: **[quirk Q-900]**.

### Vec_Min (out, a, b)

Original: func_089ACCC0

- **Behaviour:** `out.xyz` = per-component minimum; `out.w`: **[quirk
  Q-900]**.

### Math_Sin (angle) -> f32

Original: func_089ACCD8

- **Output:** the vector-unit sine of `angle` (radians) **[quirk Q-901]**.

### Math_SinTable (angle) -> f32

Original: func_089ACCFC

- **Behaviour:** **[exact]**
  1. Return `Math_CosTable(angle − 1.5707964)` (f32 subtraction).

### Math_Cos (angle) -> f32

Original: func_089ACD24

- **Output:** the vector-unit cosine of `angle` **[quirk Q-901]**.

### Math_CosTable (angle) -> f32

Original: func_089ACD48

- **Description:** cosine from `cosTable` with linear interpolation.
- **Behaviour:** **[exact]**
  1. If `angle` < 0.0, `x` = −`angle`, else `x` = `angle` (a NaN is not
     negated). `x` = `x` × 0.15915494 (the f32 for 1/2π).
  2. `n` = `x` truncated towards zero to s32; `f` = `x` − float(`n`).
  3. Return `CosTable_Lookup?(f × 8191.0)`. **[quirk Q-902]** **[quirk
     Q-903]** (`CosTable_Lookup?`, outside this page, splits its argument
     into a whole part `j` and a fraction and interpolates between
     `cosTable[j]` and `cosTable[j + 1]`.)

### Math_Acos (x) -> f32

Original: func_089ACDB4

- **Behaviour:** **[exact]**
  1. Clamp `x` to [−1.0, 1.0].
  2. `q` = vector-unit arcsine of `x` (asin(x) × 2/π) **[quirk Q-901]**.
  3. Return (1.0 − `q`) × 1.5707964.

### Math_SolveQuadratic (rootA, rootB, a, b, c) -> 0 or 1

Original: func_089ACDE0

- **Description:** real roots of a·x² + b·x + c = 0.
- **Inputs:** `rootA`, `rootB`: addresses of f32 results; `a`, `b`, `c`:
  f32.
- **Output:** 1 if roots were written, 0 if none.
- **Behaviour:** **[exact]**
  1. `d` = `b`·`b` − (`a`·4.0)·`c`.
  2. If `d` ≤ 0.0:
     1. If `d` equals 0.0: `r` = (−`b`) / (`a`·2.0) (a true division);
        write `r` to both `rootA` and `rootB`; return 1.
     2. Otherwise return 0 (nothing written).
  3. Otherwise (also when `d` is NaN **[quirk Q-908]**): `inv` = 1.0 /
     (`a`·2.0); `m` = −(`b`·`inv`); `s` = sqrt(`d`)·`inv`; `rootA` = `m` +
     `s`; `rootB` = `m` − `s`; return 1. There is no test for `a` = 0.

### Math_InitTables ()

Original: func_089ACE94

- **Description:** builds `acosTable` and `cosTable` at startup
  (`Math_InitTables?` in [startup.md](startup.md)).
- **Behaviour:** **[exact]**
  1. For `i` = 0 to 8192: `acosTable[i]` = `Lib_Acosf?(float(i) ×
     0.00012207031)` (the f32 2⁻¹³).
  2. For `i` = 0 to 8192: `cosTable[i]` = `Lib_Cosf?((float(i) ×
     6.2831855) × 0.00012207031)`.

### Math_Shutdown ()

Original: func_089ACF48

- **Behaviour:** does nothing.

### SaveUtil_SetupDelete (dialog)

Original: func_089ACF50

- **Description:** prepares the parameter block for the "delete a save"
  dialog. PSP-only.
- **Behaviour:**
  1. Copy at most 13 bytes of `gameName` into the block's game name
     (`Lib_StrNCopy?`, zero-padding the rest).
  2. For `i` = 0…4, `Lib_Sprintf?(nameList[i], "%04d", i)`; set the first
     byte of `nameList[5]` to 0.
  3. Save name list (0x060) = `nameList`; dialog mode (0x030) = 7.

### SaveUtil_ReportError (dialog, code)

Original: func_089AD018

- **Behaviour:** does nothing (a switch over the error codes 0x80110001 …
  0x80110006 whose cases are all empty: debug messages removed). Returns
  no meaningful value.

### SaveUtil_ErrorStatus (dialog, code) -> 0 to 5

Original: func_089AD094

- **Description:** turns a negative utility result into the game's error
  category.
- **Inputs:** `code`, s32 (compared as signed).
- **Output:** per the table below; 0 for every other code.
- **Behaviour:**

  | Code | Status | | Code | Status | | Code | Status |
  |------|--------|-|------|--------|-|------|--------|
  | 0x80110301 | 1 | | 0x80110341 | 1 | | 0x80110381 | 1 |
  | 0x80110302 | 3 | | | | | 0x80110382 | 4 |
  | 0x80110305 | 3 | | | | | 0x80110383 | 5 |
  | 0x80110306 | 3 | | | | | 0x80110384 | 4 |
  | 0x80110307 | 2 | | | | | 0x80110385 | 4 |
  | 0x80110308 | 3 | | | | | 0x80110388 | 4 |
  | 0x8011030B | 3 | | | | | 0x8011038B | 4 |

  (In the PSP's codes, 0x801103xx with 0x0x are load errors, 0x4x delete
  errors and 0x8x save errors; low digit 1 means no memory card, 0x307 no
  data, 0x383 not enough space.)

### SaveUtil_Construct (dialog, gameName, parentalLevel, language) -> dialog

Original: func_089AD218

- **Behaviour:**
  1. Store `gameName` (0x600), `parentalLevel` (0x604), `language`
     (0x64C).
  2. Set to 0: the words 0x608–0x630 (11 words), 0x634, 0x640, 0x644,
     0x648. The parameter block, 0x638 and 0x63C are not touched.
  3. Return `dialog`.

### SaveUtil_Destroy (dialog, flags)

Original: func_089AD268

- **Behaviour:**
  1. If `dialog` is not 0 and bit 0 of `flags` is set:
     `Heap_Free(address of a local copy of dialog)` (the caller's pointer is
     not cleared).

### SaveUtil_Finish ()

Original: func_089AD298

- **Behaviour:** `Volatile_Lock()`, then `Volatile_Restore()`
  ([platform.md](platform.md)): takes back the memory lent to the system
  dialog. PSP-only.

### SaveUtil_SetText (dialog, title, subtitle, details, icon, iconSize, icon1, icon1Size, back, backSize, sound, soundSize, newIcon, newIconSize, newTitle)

Original: func_089AD2BC

- **Behaviour:**
  1. Store the 14 values, in order, into 0x608, 0x60C, 0x610, 0x614,
     0x618, 0x61C, 0x620, 0x624, 0x628, 0x62C, 0x630, 0x640, 0x644, 0x648.

### SaveUtil_Update (dialog) -> status

Original: func_089AD314

- **Description:** polls the system dialog once per frame.
- **Output:** a status value (Data, "Save dialog status values").
- **Behaviour:** (PC: the engine's own dialog returns the same values.)
  1. Ask the utility for its state.
  2. State 1 (starting) or 4 (closing): return 6.
  3. State 2 (visible): `Gu_Sync(0, 0)`; update the dialog (one frame).
     If the update reports an error `e`: `SaveUtil_ReportError(dialog,
     e)`, return 0. Otherwise return 6.
  4. State 3 (finished): start closing the dialog, keeping its error `e`.
     Then, with `res` = the block's result (0x01C):
     1. If `res` < 0: return `SaveUtil_ErrorStatus(dialog, res)`.
     2. If `e` is not 0: `SaveUtil_ReportError(dialog, e)`, return 0.
     3. If `res` is 1: return 8. If `res` is 2: return 0. Otherwise return
        7.
  5. Any other state (0, or 5 and above): return 0.

### MemoryStick_Inserted () -> 0 or 1

Original: func_089AD43C

- **Behaviour:** ask the memory card device (`fatms0:`) whether a card is
  inserted (device control 0x02425823, 4-byte answer). Return 1 if the
  call succeeded and the answer is 1, else 0. PC: always 1.

### SaveUtil_SetupSave (dialog, fileName, mode)

Original: func_089AD4B8

- **Description:** fills the parameter block for request modes 0–2.
  PSP-only.
- **Behaviour:**
  1. Overwrite flag (0x038) = 1. Copy at most 13 bytes of `gameName`
     into the game name (`Lib_StrNCopy?`).
  2. By `mode`:
     - 0: dialog mode 1; save name = `Lib_Sprintf?("%04d", slot)`.
     - 1: dialog mode 5; fill `nameList` as in `SaveUtil_SetupDelete` and
       set the name list (0x060) to it; fill `newSaveB` (buffer =
       `newIconData`, buffer size and size = `newIconSize`, title =
       `newTitle`) and set 0x5C4 to it.
     - 2: dialog mode 3; save name as for 0; fill `newSaveA` the same way
       and set 0x5C4 to it.
     - anything else: nothing.
  3. Copy at most 13 bytes of `fileName` into the file name.
  4. Data buffer = `dataBuffer`; buffer size and data size = `dataSize`.
  5. Copy at most 0x80, 0x80 and 0x400 bytes of `titleText`,
     `subtitleText`, `detailText` into the title, subtitle and details.
  6. Parental level byte = low byte of `parentalLevel`.
  7. File data 0–3 = (`iconData`, `iconSize`, `iconSize`), (`icon1Data`,
     `icon1Size` ×2), (`backData`, `backSize` ×2), (`soundData`,
     `soundSize` ×2).

### SaveUtil_SetupLoad (dialog, fileName, mode)

Original: func_089AD6F4

- **Description:** fills the parameter block for request modes 3–5.
  PSP-only.
- **Behaviour:**
  1. Overwrite flag = 1; game name as in `SaveUtil_SetupSave`.
  2. By `mode`: 3 → dialog mode 0 and save name `%04d` of `slot`; 4 →
     dialog mode 4 and the name list (filled as in `SaveUtil_SetupDelete`);
     5 → dialog mode 2 and the save name; anything else: nothing.
  3. Copy `fileName` into the file name **without a length limit**
     (`Lib_StrCopy`) **[quirk Q-905]**.
  4. Data buffer = `dataBuffer`, buffer size = `dataSize` (data size not
     set).
  5. Clear bytes 0x080–0x583 (`Lib_MemSet`), then set to 0 the buffer and
     buffer size of file data 0, 1 and 2.

### SaveUtil_Start (dialog, mode, fileName, slot, dataBuffer, dataSize)

Original: func_089AD880

- **Description:** fills the parameter block and opens the system dialog
  (`SaveDialog_Start?` of game-data.md). PSP-only; the PC engine opens its
  own save screen for `mode` instead and later reports through
  `SaveUtil_Update`.
- **Inputs:** `mode`, the request mode 0–6; the rest as named.
- **Behaviour:**
  1. Clear bytes 0x000–0x5FF. Copy `saveKey` to 0x5DC.
  2. Block size = 0x600.
  3. Language: from the game's `language` 0, 1, 2, 3, 4, 5, 6 → PSP
     language 1, 2, 4, 3, 5, 9, 0. For 7 and above (unsigned): the
     system's language setting, or 0 if it cannot be read.
  4. Confirm button = the system's confirm-button setting (the read is
     not checked).
  5. Thread priorities = 0x11, 0x13, 0x12, 0x10.
  6. `slot` (0x634), `dataBuffer` (0x638), `dataSize` (0x63C) = the
     arguments.
  7. Mode 0–2: `SaveUtil_SetupSave(dialog, fileName, mode)`; 3–5:
     `SaveUtil_SetupLoad(dialog, fileName, mode)`; 6:
     `SaveUtil_SetupDelete(dialog)`; 7 and above (unsigned): nothing.
  8. `Volatile_Release()`, `Volatile_Unlock()`.
  9. Start the system dialog with the block; if that reports an error `e`,
     `SaveUtil_ReportError(dialog, e)`.

### Lib_StrToFloat (text) -> f32

Original: func_089ADA98

- **Description:** decimal text to float, used for values read from text
  data (`Lib_StrToFloat` in [states.md](states.md)).
- **Inputs:** `text`, NUL-terminated.
- **Output:** f32.
- **Behaviour:** **[exact]** **[quirk Q-904]** Keep `whole` = 0.0,
  `fraction` = 0.0, `sign` = 1.0, `scale` = 10.0, a phase (start,
  integer, fraction) beginning at start, and a position `i` = 0. The
  result is `sign` × (`fraction` + `whole`) (sum first). Repeat:
  1. If `i` ≥ `Lib_StrLength(text)` (unsigned; recomputed each time),
     return the result.
  2. Let `ch` be byte `i` as a signed value.
  3. Phase start: `-` → `sign` = −1.0, phase integer, next byte. `+` →
     phase integer, next byte. `.` → phase fraction, next byte. A digit →
     phase integer and handle this same byte as in the integer phase.
     Space (0x20) → next byte. Anything else → return the result.
  4. Phase integer: a digit `d` → `whole` = `whole` × 10.0 + float(`d`),
     next byte. `.` → phase fraction, next byte. Space → next byte.
     Anything else → return the result.
  5. Phase fraction: a digit `d` → `fraction` = `fraction` + float(`d`) /
     `scale`, then `scale` = `scale` × 10.0, next byte. Anything else
     (including a space) → return the result.

### PatchBatch_Init (batch, material, patchCount, vertexCount, format)

Original: func_089ADCBC

- **Inputs:** `material` or 0; `patchCount`; `vertexCount` (not used);
  `format`, the mesh's vertex format record.
- **Behaviour:**
  1. If `material` is not 0, store it at 0x0; otherwise 0x0 is left as it
     was **[quirk Q-907]**.
  2. `patchCount` (u16) = `patchCount`; array (0x8) =
     `Mem_Alloc(patchCount × 4)` (the stored u16 read back).
  3. For each `i` < `patchCount` (re-read each pass): array[`i`] =
     `Heap_Alloc(4, format.size × 16)`.
  4. Display list (0xC) = 0.

### PatchBatch_Free (batch)

Original: func_089ADD68

- **Behaviour:**
  1. If the array (0x8) is not 0: `Heap_Free(address of array[i])` for
     each `i` < `patchCount`, then `Heap_Free(address of the array
     field)`.
  2. If the display list (0xC) is not 0: `Heap_Free(address of the list
     field)`.
  3. The material and the batch record itself are not freed.

### PatchBatch_Draw (batch, unused, unused)

Original: func_089ADDF0

- **Behaviour:**
  1. If the material is 0, return.
  2. `p` = `Gu_ListPosition(0)`; `p` = `Material_Emit(material, p, 0)`
     ([system.md](system.md)).
  3. If the display list is not 0, write 0x10000000 OR (((list >> 24) AND
     0xF) << 16) and 0x0A000000 OR (list AND 0xFFFFFF): call it.
  4. `Gu_SetListPosition(p)`.

### PatchBatch_BuildList (batch, format, unused)

Original: func_089ADE88

- **Behaviour:**
  1. `list` = `Heap_Alloc(16, PatchBatch_ListSize(batch))`.
  2. Write the batch display list (Data) using `format`'s GE vertex type
     and the batch's buffers, in order.
  3. Display list (0xC) = `list`.

### PatchBatch_FixList (batch)

Original: func_089ADF80

- **Description:** after relocation, rewrites the BASE and vertex address
  words of the display list from the (relocated) buffer pointers.
- **Behaviour:**
  1. For each patch `i` < `patchCount`: the words at list + 8 + 12·`i` and
     list + 12 + 12·`i` are set as in step 3 of the batch display list.
     The patch words and the rest are not touched.

### PatchBatch_ListSize (batch) -> bytes

Original: func_089AE014

- **Output:** (3 × `patchCount` + 3) × 4.

### Patches_UseMaterial (mesh, polygons, polygonCount, material) -> 0 or 1

Original: func_089AE02C

- **Behaviour:** 1 if any of the first `polygonCount` (unsigned) polygons
  has a material index (word 0x0) equal to `material`, else 0. `mesh` is
  not used.

### PatchMesh_Build (mesh, vertices, polygons, polygonCount, vertexCount, materials, flags)

Original: func_089AE06C

- **Description:** turns a source mesh into a patch mesh with one batch per
  material that is used.
- **Inputs:** `mesh`, a 0x1C-byte record to fill; `vertices` (0x44 bytes
  each), `polygons` (0x28 bytes each) and their counts; `materials`, a
  material set; `flags`, the mesh flags (bit 0x20000: vertex colours).
- **Behaviour:** **[exact]** (order of allocations)
  1. `pf` = word 0x04 of polygon 0 (read even when `polygonCount` is 0)
     **[quirk Q-906]**.
  2. Format flags = 0x40000400 if `pf` has bit 0x1000, else 0x80000400;
     OR 0x01000000 if `pf` has bit 0x2000, else OR 0x04000000; OR 0x200000
     if `flags` has bit 0x20000. `VertexFormat_Init(mesh + 0xC, format
     flags)`.
  3. `packed` = `Mem_Alloc(vertexCount × vertex size)` (u32 product). For
     `i` = 0 … `vertexCount` − 1: `Vertex_Pack?(format, packed, i, 0,
     vertices + 0x44·i)`.
  4. `used` = the number of material indices `m` in 0 … `materials.count`
     − 1 for which `Patches_UseMaterial(mesh, polygons, polygonCount, m)`
     is 1.
  5. Batches = `Mem_Alloc(used × 16)`; `batchCount` = `used`;
     `vertexCount` (u16) = `vertexCount`; scale = 1.0.
  6. `k` = 0. For each `m` in 0 … `materials.count` − 1 (count re-read
     each pass) with `Patches_UseMaterial` true:
     1. `n` = the number of polygons with material `m`.
     2. `PatchBatch_Init(batch k, materials.list[m], n, the mesh's
        vertexCount, format)`.
     3. `j` = 0; for each polygon (in order) with material `m`:
        `PatchBatch_SetPatch?(batch k, j, polygon + 8, format, packed)`;
        `j` += 1.
     4. `PatchBatch_BuildList(batch k, format, flags)`; `k` += 1.
  7. If `packed` is not 0, `Heap_Free(address of packed)`.

### PatchMesh_Free (mesh)

Original: func_089AE36C

- **Behaviour:** `PatchBatch_Free` on each of the `batchCount` batches,
  then `Heap_Free(address of the batches field)`. The mesh record is not
  freed.

### PatchMesh_Draw (mesh, matrix, flags, nearPass)

Original: func_089AE3D8

- **Inputs:** `matrix`, a model matrix or 0; `flags` (bit 0x20000 = unlit,
  bit 0x4000 = no face culling); `nearPass`, u8.
- **Reads / changes:** `currentCamera` ([system.md](system.md)) and its
  three projection values (near plane, a second value, far plane).
- **Behaviour:** **[exact]**
  1. At `Gu_ListPosition(0)` write: 0x17000000 OR (1 if bit 0x20000 is
     clear, else 0) (lighting); 0x1C000001 (clip planes on); 0x1D000000 OR
     (1 if bit 0x4000 is clear, else 0) (face culling); 0x26000001 (patch
     face culling on). `Gu_SetListPosition` after them.
  2. If `matrix` is not 0: `Render_SetModelMatrix?(matrix, 1, mesh.scale)`.
  3. `cam` = `currentCamera`; read its three values `n`, `v`, `f`
     (`Camera_GetPlanes?`).
  4. If `nearPass` is not 0 and `n` > 3.0:
     1. `Camera_SetPlanes?(cam, 2.0, 5.1, 5.1)`; `Gu_DepthRange(0x8000,
        0x31E0)`.
     2. `PatchBatch_Draw` for every batch, in order.
     3. `Camera_SetPlanes?(cam, n, v, f)`; `Gu_DepthRange(0x7FFF, 0)`.
  5. `PatchBatch_Draw` for every batch, in order.
  6. Write 0x17000000, 0x1C000000, 0x1D000000, 0x26000000 (all four off).

### PatchMesh_Relocate (mesh, base, materialTable)

Original: func_089AE5E8

- **Description:** converts a patch mesh loaded from a file from offsets
  to addresses.
- **Behaviour:**
  1. If the batches field is 0, return. Otherwise add `base` to it.
  2. For each batch (`batchCount` re-read each pass):
     1. Material word `w`: if its top byte is 0xFF, then if
        `materialTable` is not 0, replace it with `materialTable[w AND
        0xFFFFFF]` (else leave it). Otherwise, if `w` is not 0, add `base`.
     2. If the array field is not 0: add `base` to it, then add `base` to
        each non-zero element `i` < `patchCount`.
     3. If the display list field is not 0: add `base`, then
        `PatchBatch_FixList(batch)`.
  3. The vertex format record and scale are used as stored.

### PatchSet_Free (set)

Original: func_089AE75C

- **Behaviour:**
  1. For each `i` < `count`: `PatchMesh_Free(set.list[i])`, then
     `Heap_Free(address of set.list[i])`.
  2. If the list is not 0, `Heap_Free(address of the list field)`.
  3. `count` = 0.

### PatchSet_Get (set, index) -> mesh

Original: func_089AE7E8

- **Output:** `set.list[index]` if `index` < `count` (unsigned), else 0.

### PatchSet_Relocate (set, base, materialTable)

Original: func_089AE818

- **Behaviour:**
  1. If the list field is 0, return. Otherwise add `base` to it.
  2. For each `i` < `count`: add `base` to `set.list[i]` (even if 0), then
     `PatchMesh_Relocate(set.list[i], base, materialTable)`.

## Quirks

- **Q-900, stale fourth component.** `Vec_Add`, `Vec_Sub`,
  `Vec_Normalize`, `Vec_NormalizeLength`, `Vec_Max` and `Vec_Min` compute
  x, y, z but store four floats; the fourth (w) gets whatever the vector
  unit last held in that place, which depends on earlier, unrelated code.
  It cannot be reproduced. The engine leaves `out.w` unchanged (as if
  only three floats were written); callers are expected to ignore w.
- **Q-901, vector-unit precision.** Sine, cosine, arcsine and the
  reciprocal come from the PSP vector unit, whose results differ from
  correctly rounded `sinf`, `cosf`, `asinf` and `1/x` in the last bits
  (the reciprocal is a table-based approximation). Bit-exact models of
  the unit's sine, cosine and reciprocal exist in public emulators. The
  engine may use the standard functions unless a difference is found to
  matter (replays, physics divergence).
- **Q-902, cosine table scale.** `Math_CosTable` multiplies the fraction
  of a turn by 8191, while the table steps are 1/8192 of a turn, so the
  table cosine of an angle `a` is about cos(a × 8191/8192): up to 1/8192
  of a turn (0.044°) off near a full turn. `Math_SinTable` inherits this.
- **Q-903, huge arguments.** In `Math_CosTable`, when |angle| /2π is 2³¹
  or more, the truncation saturates (the PSP gives 0x7FFFFFFF) and the
  fraction is no longer in [0, 1), so the table is read out of range. For
  |angle| /2π between 2²⁴ and 2³¹ the fraction is 0 and the result is 1.0.
  A NaN gives NaN. The engine reproduces the 1.0 case; the out-of-range
  case does not happen in practice.
- **Q-904, text to float.** `Lib_StrToFloat` skips spaces anywhere before
  the fraction (`"1 2"` gives 12.0, `"- 5"` gives −5.0), knows no
  exponent, stops at a second `.`, and accumulates in f32 (whole part ×
  10 per digit, fraction digit / 10ᵏ), so results can differ from a
  correctly rounded conversion in the last bits.
- **Q-905, load file name not bounded.** `SaveUtil_SetupLoad` copies the
  file name into its 13-byte field without a limit, so a name of 13 or
  more characters runs into the following fields. The game's names are
  short. PSP-only.
- **Q-906, vertex format from polygon 0.** `PatchMesh_Build` takes the
  position and texture-coordinate sizes from the flags of the first
  polygon only, and reads that polygon even when there are none.
- **Q-907, batch material not cleared.** `PatchBatch_Init` stores the
  material only when it is not 0, leaving the field as the allocator
  left it otherwise; `PatchBatch_Draw` would then emit from a garbage
  pointer. It does not happen when every used material index has a
  material.
- **Q-908, quadratic solver edge cases.** A NaN discriminant takes the
  "two roots" path (both roots NaN, result 1), and `a` = 0 is not tested
  (division by zero gives infinities or NaN).

## Open questions

- Functions called here but outside this page, named provisionally:
  `CosTable_Lookup?` (the interpolating table read used by
  `Math_CosTable`), `Lib_Acosf?`, `Lib_Cosf?` (C library `acosf`,
  `cosf`), `Lib_StrNCopy?` (C `strncpy`), `Lib_Sprintf?`, `Vertex_Pack?`
  (writes vertex `i` of the source into a packed buffer in a vertex
  format), `PatchBatch_SetPatch?` (fills one patch's 16 control points),
  `Render_SetModelMatrix?(matrix, flag, scale)`, `Camera_GetPlanes?`,
  `Camera_SetPlanes?` (the latter rebuilds the projection).
- Names: [game-data.md](game-data.md) calls these functions
  `SaveDialog_Construct?`, `SaveDialog_SetText?`, `SaveDialog_Start?`,
  `SaveDialog_Update?`, `SaveDialog_Finish?`, `SaveDialog_Destroy?`; they
  are `SaveUtil_…` here because [states.md](states.md) already has a
  state handler named `SaveDialog_Update`.
- What the stale w of Q-900 is in practice, and whether any caller reads
  it.
- Whether the precision of Q-901 matters anywhere (for example in
  replays of recorded inputs).
- What the utility result 2 means (status 0 is returned for it, the same
  as for "nothing happened").
- What the patch meshes are used for in the game, and the meaning of the
  camera values (2.0, 5.1, 5.1) used by the near pass of
  `PatchMesh_Draw`.

## Derived from

The functions named on each entry; the save-data parameter block layout
and error codes of the PSP SDK (public headers); the vector unit's
instruction behaviour as modelled by a public PSP emulator (used to read
matrix element order); the model matrix convention of
[../formats/models.md](../formats/models.md); the format string, device
name, key bytes and jump tables in the executable's data; the callers of
`PatchMesh_Build` and `SaveUtil_Start`, read only for argument meanings.
