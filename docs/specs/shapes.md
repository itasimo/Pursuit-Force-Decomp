# Collision shapes, ray casts, rigid bodies and surface patches

This page covers one stretch of the game's physics code and the drawing
code that follows it:

- the **ray-cast dispatcher** and the per-shape ray handlers (triangle
  mesh, square pyramid, sphere, grid mesh, wall);
- the **rigid body** class (movement integration, forces, bounds, debug
  drawing, cloning and saving) and the **static collision object** class;
- the **shape-pair handlers** for a sphere against a box, a point, a
  pyramid, another sphere, a grid mesh and a wall (overlap tests and
  contact generation);
- the **grid mesh** and **wall** shape classes (height query, triangle
  access, saving, relocation, destruction);
- the **surface patch** drawing helpers (Bezier patches drawn from height
  rows).

One entry per original function. The shape constructors, the handler
tables' set-up, the broadphase and the code that calls the pair handlers
are on neighbouring pages (see the open questions).

Vectors are 4 floats (x, y, z, w) and matrices are 4×4 row-major acting on
row vectors, as in [math.md](math.md). "Vector" in an input means the
address of 4 floats; the helpers named there (`Vec_Sub`, `Vec_Dot`,
`Mat_TransformVec4`…) are used with their exact arithmetic, including the
unrelated `w` that `Vec_Add`, `Vec_Sub` and `Vec_Normalize` leave
(quirk Q-900).

## Data

### Method tables

Every class here has a method table. Each method takes 8 bytes: an s16
"this adjustment" at the entry's offset (always 0 in these tables; it is
added to the object address passed as the first input), two unused bytes,
and the function at entry offset + 4. "Method 0x38" means the entry at
table offset 0x38. Shapes keep their table pointer at offset 0x00; bodies
and static objects at offset 0x4C. Handler objects (below) are just a
table pointer at offset 0x00.

### Shape header (common to every shape)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | method table |
| 0x04 | u16 | type: index into `rayHandlers` |
| 0x06 | u16 | cleared by the destructors |
| 0x08 | f32 | friction (multiplied pairwise into contacts) |
| 0x0C | f32 | restitution (multiplied pairwise into contacts) |

Shape methods used on this page:

| Method | Meaning | Inputs after the shape |
|--------|---------|------------------------|
| 0x18 | saved size in bytes | none → u32 |
| 0x20 | save into a buffer | dest, base → end address |
| 0x30 | debug draw | matrix, colour (u32) |
| 0x38 | world bounds | matrix (may be none), minOut, maxOut |
| 0x40 | shape query (meaning unknown; empty for the shapes here) | matrix and four pass-through values |
| 0x50 | extent (sphere) | two ignored inputs, minOut, maxOut (f32) |
| 0x70 | projection on an axis (pyramid) | axis, minOut, maxOut (f32) |

### Shape types used here

| Shape | Fields after the header |
|-------|------------------------|
| sphere | 0x10 f32 radius. Method table: `Sphere_GetBounds` at 0x38, `Sphere_Extent` at 0x50, `Empty_120` at 0x30, `Return_0x20_002` at 0x18 (size 0x20). |
| box | 0x10 vector: half extents |
| square pyramid | 0x10 vector: the normal of one side face (see `RayPyramid_Hit`); 0x20 f32 `half`: half the side of the square base, which lies in the plane y = 0 centred on the origin; 0x24 f32 `height`: the apex is at (0, height, 0) |
| triangle mesh | 0x30 ptr vertices (3 f32 each, 12 bytes); 0x38 ptr u16 vertex indices; 0x3C u32 triangle count |
| grid mesh | see below |
| wall | see below |

#### Grid mesh shape (header 0x50 bytes)

A triangle mesh with a two-dimensional cell grid over x and z, used for
the ground. Coarse cells are 64 × 64 units; a cell can be split into 4 × 4
cells of 16, and those again into 4 × 4 cells of 4 (three levels).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x10, 0x14, 0x18 | u32 ×3 | number of cell words of level 0, 1, 2 (`levelCount[0..2]`) |
| 0x1C | ptr | cell words (u32), all levels one after another |
| 0x20 | u32 | triangle count |
| 0x24 | ptr | triangles, 8 bytes each: three u16 vertex indices, then a u16 material |
| 0x28 | u32 | vertex count |
| 0x2C | ptr | vertices, 16 bytes each: x, y, z (f32), then a u32 `shade` value |
| 0x30 | u32 | `width`: coarse cells along x |
| 0x34 | u32 | `depth`: coarse cells along z |
| 0x38 | 3 × f32 | minimum corner |
| 0x44 | 3 × f32 | maximum corner |

A **cell word**: bits 24–31 are `count`, bits 0–23 are `offset`.
`count` 0: empty. `count` 0xFF: the cell is split; its 16 sub-cells are
the cell words starting at index (start of the next level) + `offset`,
row by row (sub-cell (sx, sz) at + sx + 4·sz). Otherwise the cell holds
`count` triangles, triangle numbers `offset` … `offset + count − 1`.

Level 0 cell (cx, cz) is word cx + cz × `width`. The start of level L+1
within the word table is `levelCount[0] + … + levelCount[L]`, built up
while descending (see `RayGrid_Walk`, `Grid_HeightAt`).

Method table (`gridMeshMethods`): 0x08 `Grid_Destroy`, 0x10
`Grid_Relocate`, 0x18 `Grid_SaveSize`, 0x20 `Grid_Save`, 0x28
`ReturnZero_103`, 0x30 `Empty_121`, 0x38 `Grid_GetBounds`, 0x40
`Empty_276`, 0x48 `ReturnFloatZero_025`, then library defaults.

#### Wall shape (header 0x40 bytes)

A vertical wall following a polyline in the x–z plane.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x10 | vector | copied to `maxOut` by `Wall_GetBounds` |
| 0x20 | vector | copied to `minOut` by `Wall_GetBounds` |
| 0x30 | ptr | points: `n` pairs (x, z) of f32, 8 bytes each |
| 0x34 | u32 | `n`, number of points |
| 0x38 | ptr | normals: `n` + 1 pairs (x, z) of f32. Entry 0 is the start cap, entry `n` the end cap, entry i (1 … n−1) belongs to the edge from point i−1 to point i |
| 0x3C | u32 | flags; bit 1 (0x2): "inside is the outside" (see the wall entries) |

"Point i as a vector" means (x, 0, z) and "normal i as a vector" means
(x, 0, z), both with w not set.

Method table (`wallMethods`): 0x08 `Wall_Destroy`, 0x10 `Wall_Relocate`,
0x18 `Wall_SaveSize`, 0x20 `Wall_Save`, 0x28 `ReturnZero_103`, 0x30
`Empty_122`, 0x38 `Wall_GetBounds`, 0x40 `Empty_276`, 0x48
`ReturnFloatZero_025`, then library defaults.

### Ray handlers

The ray cast works per shape type. `rayHandlers` is a table of 16
handler-object pointers (0 = no handler) indexed by the shape type; it is
filled by start-up code elsewhere. A handler object's method table has
two methods:

- method 0x08 "test": inputs (handler, shape, matrix, inverse, start,
  end) → 0 or non-zero;
- method 0x10 "hit": inputs (handler, shape, matrix, inverse, start, end,
  hit) → 0 or 1.

`matrix` is the shape's world matrix, `inverse` its inverse, `start` and
`end` the ray's end points (vectors, world space), `hit` a ray hit record.

| Shape | test (0x08) | hit (0x10) |
|-------|-------------|------------|
| triangle mesh | `ReturnOne_058` | `RayMesh_Hit` |
| square pyramid | `RayPyramid_Test` | `RayPyramid_Hit` |
| sphere | `RaySphere_Test` | `RaySphere_Hit` |
| grid mesh | `ReturnOne_059` | `RayGrid_Hit` |
| wall | `RayWall_Test` | `RayWall_Hit` |

`meshHandler` (a pointer) is passed as the handler to `RayMesh_HitDirect`
by its caller.

#### Ray hit record (0x50 bytes)

The handlers do not fill it the same way; each entry says what it writes.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | vector | normal (world): sphere, grid mesh, wall |
| 0x10 | vector | hit point (world): sphere, grid mesh, wall, pyramid base |
| 0x20 | vector | normal (shape space): pyramid sides |
| 0x30 | vector | hit point (shape space): mesh, pyramid sides |
| 0x40 | f32 | distance (or ray parameter for the mesh) |
| 0x44 | s32 | triangle number (mesh) |
| 0x48 | u32 | kept by `RayGrid_Hit` |
| 0x4C | u32 | the shape (mesh) or the triangle number (grid mesh) |

#### Sphere ray scratch

Three f32 globals written by `RaySphere_Test` and read by
`RaySphere_Hit`: `sphereDisc`, `sphereB`, `sphereA`. Initial value 0.

#### Back-face flag

`cullBackFaces`, u8, initial value 1, passed by the mesh handlers to
`Triangle_RayHit` as its last input.

### Rigid body (0x180 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x08 | ptr | the world it belongs to; its broadphase is at the world's offset 0x10 |
| 0x0C | ptr | the shape, or 0 |
| 0x10 | 3 × f32 | position at the previous update |
| 0x38 | u32 | copied by `DynBody_InitCopy` (meaning unknown) |
| 0x40 | u8 | debug-draw flag (white) |
| 0x41 | u8 | debug-draw flag (red) |
| 0x43 | u8 | set to 1 by `DynBody_InitCopy` |
| 0x44 | u32 | set to 1 by `DynBody_InitCopy` |
| 0x4C | ptr | method table (`bodyMethods`) |
| 0x50 | 4×4 f32 | inverse inertia (in body space); element at 0x8C cleared by `DynBody_Integrate` |
| 0x90 | 4×4 f32 | world matrix: rows at 0x90, 0xA0, 0xB0 (rotation), position at 0xC0 |
| 0xD0 | 4×4 f32 | inverse of the world matrix |
| 0x110 | 3 × f32 | linear velocity |
| 0x120 | 3 × f32 | angular velocity |
| 0x130 | 3 × f32 | accumulated force |
| 0x140 | 3 × f32 | accumulated torque |
| 0x150 | vector | copied by `DynBody_InitCopy` (meaning unknown) |
| 0x160 | f32 | copied by `DynBody_InitCopy` (probably the mass) |
| 0x164 | f32 | inverse mass |
| 0x168 | u8 | active: 0 means `DynBody_Integrate` does nothing |
| 0x169 | u8 | driven: the position is set from outside and the velocity derived from it |
| 0x16C | u32 | contact list (cleared every update; contacts are added with `ContactPool_Add` at this address) |
| 0x170 | f32 | linear damping per second |
| 0x174 | f32 | angular damping per second |
| 0x178, 0x17C | u32 | copied by `DynBody_InitCopy` |

`bodyMethods` (only the slots of this page and their neighbours): 0x08
destructor (elsewhere), 0x10 base method (elsewhere), 0x18
`DynBody_SaveSize`, 0x20 `DynBody_Save`, 0x28 `DynBody_Integrate`, 0x30
`DynBody_UpdateBroadphase`, 0x38 `DynBody_ClearMotion`, 0x40
`DynBody_SyncFromMatrix`, 0x48 `DynBody_GetBounds`, 0x50 `DynBody_DebugDraw`, 0x58
`DynBody_Clone`, 0x78 `DynBody_SetPosition`, 0x88 `Empty_286`; slots 0xA0–0xB8
hold base-class methods (elsewhere).

### Static collision object (0xD0 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x08 | ptr | the world (broadphase at its offset 0x10) |
| 0x0C | ptr | the shape, or 0 |
| 0x4C | ptr | method table (`staticMethods`) |
| 0x50 | 4×4 f32 | world matrix |

`staticMethods`: 0x18 `Static_SaveSize`, 0x20 `Static_Save`, 0x28
`Static_Register`, 0x30 `Static_UpdateBroadphase`, 0x38 `Empty_280`, 0x40
`Empty_281`, 0x48 `Static_GetBounds`, 0x50 `Static_DebugDraw`, 0x58
`ReturnZero_108`, 0x60 `Static_ShapeQuery`; others elsewhere.

### Shape-pair handlers

A pair handler is an object with two methods for one pair of shape types
(the first is always a sphere here):

- method 0x08 "overlap test": (handler, shapeA, matrixA, inverseA,
  shapeB, matrixB, inverseB) → 0 or 1;
- method 0x10 "contacts": (handler, shapeA, matrixA, inverseA,
  previousA, shapeB, matrixB, inverseB, previousB, offsetOut, contactOut,
  countOut, body) → 0 or 1. `previousA`/`previousB` are the shapes'
  positions (vectors) before the move, `offsetOut` a vector, `contactOut`
  and `countOut` addresses of u32, `body` the rigid body whose contact
  list receives the contact.

| Pair | test (0x08) | contacts (0x10) |
|------|-------------|-----------------|
| sphere – box | `SphereBox_Test` | `ReturnZero_105` |
| sphere – point | `SpherePoint_Test` | `ReturnZero_105` |
| sphere – pyramid | `SpherePyramid_Test` | `ReturnZero_105` |
| sphere – sphere | `SphereSphere_Test` | `SphereSphere_Contact` |
| sphere – grid mesh | `ReturnOne_060` | `SphereGrid_Contact` |
| sphere – wall | `SphereWall_Test` | `ReturnZero_068` |

#### Contact record (0x20 bytes, built on the stack and passed to `ContactPool_Add`)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | 3 × f32 | contact point |
| 0x0C | f32 | friction A × friction B |
| 0x10 | 3 × f32 | contact normal |
| 0x1C | f32 | restitution A × restitution B |

### Surface patches

Drawing data for the surface strips (see the open questions for what they
are in the game):

| Name | Type | Meaning |
|------|------|---------|
| `scratchBuffers` | 2 × ptr | two vertex scratch buffers (double-buffered by frame), initial 0 |
| `scratchIndex` | u32 | which of the two is in use, initial 0 |
| `scratchLimit` | u32 | bytes available, initial 0 |
| `scratchUsed` | u32 | bytes handed out this frame, initial 0 |
| `surfaceFrame` | u32 | current animation frame, initial 0 |
| `surfaceFrameCount` | u32 | number of frames, initial 0 (set elsewhere) |
| `surfaceTextures` | 18 × ptr | one texture per frame |
| `surfaceMaterial` | 0x3C bytes | the material applied while drawing |

These globals other than `surfaceFrame` are set by code elsewhere.

**Patch vertex** (0x18 bytes, the GE format used by `Gfx_DrawBezier3D`):
u (f32) at 0x00, v (f32) at 0x04, colour (u32 ABGR) at 0x08, x, y, z
(f32) at 0x0C, 0x10, 0x14.

**Quad list entry** (16 bytes): x offset (f32), z offset (f32), `length`
(f32), `orientation` (s32; 1 = along x… see `Surface_DrawQuad`).

**Surface piece** (0x40 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | 4 × ptr | four height rows; heights are f32 at a stride of 16 bytes |
| 0x34 | s16 | `n`: points per row |
| 0x36 | s16 | type (index into the type table), −1 = not drawn |
| 0x38 | s32 | position in cells along x |
| 0x3C | s32 | position in cells along z |

**Piece list**: 0x00 pointer to the pieces, 0x04 s32 count, 0x08 s32
index of the first piece, 0x0C s32 index of the last piece. **Type
table**: 0x20 bytes per type; the u32 flags at 0x10 (bit 0:
orientation).

## Functions

### Ray_ShapeDispatch (shape, matrix, inverse, start, end, hit) -> result

Original: func_08970570

- **Description:** casts a ray against one shape through the handler of
  its type.
- **Inputs:** `shape`; `matrix`, `inverse`: matrices; `start`, `end`:
  vectors; `hit`: ray hit record.
- **Output:** u32: the handler's hit result, or 0.
- **Reads / changes:** `rayHandlers`; whatever the handler changes.
- **Behaviour:**
  1. Take the handler `rayHandlers[shape.type]` (type read as u16).
  2. If it is 0, return 0.
  3. Call its method 0x08 with (handler, shape, matrix, inverse, start,
     end). If that returns 0, return 0.
  4. Call its method 0x10 with (handler, shape, matrix, inverse, start,
     end, hit) and return its result.

### RayMesh_Hit (handler, shape, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08970668

- **Description:** nearest hit of a ray on a triangle mesh, in shape
  space.
- **Inputs:** as a ray handler's method 0x10; `handler` and `matrix` are
  not used.
- **Output:** u32 1 on a hit, 0 otherwise.
- **Reads / changes:** the mesh; `cullBackFaces`; writes `hit` on a hit.
- **Behaviour:**
  1. `S` = `Mat_TransformVec4(inverse, (start.x, start.y, start.z, 1.0))`;
     `E` likewise from `end`. `D` = `Vec_Sub(E, S)`.
  2. `best` = 100000.0; `found` = −1.
  3. For each triangle `i` from 0 to count − 1 (u32 comparison), reading
     three u16 indices `a`, `b`, `c` from the index list at 6 bytes per
     triangle: build the triangle (vertex a, vertex c, vertex b) — note
     the order — as three vectors from the 12-byte vertices (w not set),
     and call `Triangle_RayHit(triangle, S, D, &t, cullBackFaces)`. If it
     returns non-zero and `t` < `best`, set `best` to `t` and `found` to
     `i`.
  4. If `found` is −1, return 0.
  5. `hit[0x30]` = `Vec_Add(S, Vec_Scale(D, best))`; `hit[0x3C]` = 1.0;
     `hit[0x44]` = `found`; `hit[0x4C]` = `shape`; `hit[0x40]` = `best`
     (the ray parameter, not a distance). Return 1. **[quirk Q-1301]**

### RayMesh_HitDirect (handler, shape, start, end, hit) -> 0 or 1

Original: func_089708F4

- **Description:** nearest ray hit on a triangle mesh with the ray
  already in shape space; records only which triangle and where along the
  ray.
- **Inputs:** `handler` (not used); `shape`, a triangle mesh; `start`,
  `end`: vectors (all four components copied); `hit`.
- **Output:** u32 1 on a hit, 0 otherwise.
- **Reads / changes:** the mesh; `cullBackFaces`; writes `hit[0x40]`,
  `hit[0x44]`, `hit[0x4C]` on a hit.
- **Behaviour:**
  1. `D` = `Vec_Sub(end, start)` (on copies).
  2. `best` = 100000.0; `found` = −1.
  3. For each triangle `i` from 0 to count − 1 (u32): read three u16
     indices `a`, `b`, `c`, build (vertex a, vertex c, vertex b) and call
     `Triangle_RayHit(triangle, start, D, &t, cullBackFaces)`; on non-zero
     with `t` < `best`, set `best` = `t`, `found` = `i`. The index list
     is stepped **8 bytes per triangle**, not 6 **[quirk Q-1300]**.
  4. If `found` is −1, return 0. Otherwise `hit[0x44]` = `found`,
     `hit[0x4C]` = `shape`, `hit[0x40]` = `best`; return 1. No hit point
     is written.

### RayPyramid_Test (handler, shape, matrix, inverse, start, end) -> 0 or 1

Original: func_08970B74

- **Description:** quick rejection of a ray against a square pyramid with
  separating axes.
- **Inputs:** as a ray handler's method 0x08.
- **Output:** u32 1 if the ray may hit, 0 if it surely misses.
- **Reads / changes:** the shape; calls its method 0x70.
- **Behaviour:** **[exact]** Let `half` = shape+0x20, `height` = shape+0x24.
  1. `S` = `Mat_TransformVec4(inverse, (start.xyz, 1.0))`, `E` likewise
     from `end`. `D` = `Vec_Sub(E, S)`; `C` = `Vec_Sub(E, S)` (the same
     value again) **[quirk Q-1302]**.
  2. If `S.y + E.y` < −|`S.y − E.y`| (both ends below the base plane),
     return 0.
  3. `A` = copy of the vector at shape+0x10. `k` = (`A.x` × `half`) ×
     2.0.
  4. Four plane tests, each "return 0 unless `Vec_Dot(C, A)` ≤
     |`Vec_Dot(D, A)`| + `k`" (k is not recomputed):
     1. with `A` as copied;
     2. after setting `A.x` to −`A.x`;
     3. after setting `A.z` to the current `A.x` and then `A.x` to 0;
     4. after setting `A.z` to −`A.z`.
  5. Six axis tests, each: normalise the axis `N` (`Vec_Normalize`, in
     place), call the shape's method 0x70 (shape, `N`, &min, &max), take
     `p` = `Vec_Dot(N, S)`, return 0 if `p` < min or if not (`p` ≤ max):
     1. `N` = (0, −`D.x`, `D.y`);
     2. `N` = (−`D.y`, `D.x`, 0);
     3. `N` = `Vec_Cross(D, (half, height, half))`;
     4. `N` = `Vec_Cross(D, (−half, height, half))`;
     5. `N` = `Vec_Cross(D, (−half, height, −half))`;
     6. `N` = `Vec_Cross(D, (half, height, −half))`.
  6. Return 1.

### RayPyramid_Hit (handler, shape, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08971174

- **Description:** hit of a ray on a square pyramid: its base, then its
  four side faces.
- **Inputs:** as a ray handler's method 0x10 (`handler` not used).
- **Output:** u32 1 on a hit, 0 otherwise.
- **Reads / changes:** the shape; writes `hit` on a hit.
- **Behaviour:** **[exact]** `half` = shape+0x20, `height` = shape+0x24.
  1. `S` = `Mat_TransformVec4(inverse, (start.xyz, 1.0))`, `E` likewise;
     `D` = `Vec_Sub(E, S)`.
  2. Base: if `D.y` > 0.0001: `t` = −`S.y` / `D.y`. If `t` ≥ 0: `P` =
     `Vec_Scale(D, t)`, `Q` = `Vec_Add(S, P)`. If |`Q.x`| < `half` and
     |`Q.z`| < `half`: `hit[0x40]` = `Vec_Length(P)`; set `Q.w` to 1.0;
     `hit[0x10]` = `Mat_TransformVec4(matrix, Q)`; return 1 (no normal is
     written) **[quirk Q-1301]**.
  3. Corners (w not set): apex `T` = (0, height, 0); `B1` = (half, 0,
     half), `B2` = (−half, 0, half), `B3` = (−half, 0, −half), `B4` =
     (half, 0, −half).
  4. `N` = copy of the vector at shape+0x10. Try the faces in order,
     stopping at the first hit; a face is only tried when `Vec_Dot(N, D)`
     < 0, and is tried with `Triangle_RayHit(face, S, D, &t, 1)`:
     1. face (`T`, `B2`, `B1`) with `N` as copied;
     2. set `N.x` to −`N.x`; face (`T`, `B4`, `B3`);
     3. set `N.z` to `N.x` and `N.x` to 0; face (`T`, `B3`, `B2`);
     4. set `N.z` to −`N.z`; face (`T`, `B1`, `B4`).
  5. With no hit, return 0. On a hit: `P` = `Vec_Scale(D, t)`;
     `hit[0x30]` = `Vec_Add(S, P)` (shape space); `hit[0x3C]` = 1.0;
     `hit[0x40]` = `Vec_Length(P)`; `hit[0x20..0x28]` = `N.xyz` at that
     moment; `hit[0x2C]` = 1.0. Return 1.

### RaySphere_Test (handler, shape, matrix, inverse, start, end) -> 0 or 1

Original: func_089717B8

- **Description:** whether the ray's line meets a sphere centred on the
  matrix's position; keeps the quadratic's terms for `RaySphere_Hit`.
- **Inputs:** as a ray handler's method 0x08 (`handler`, `inverse` not
  used).
- **Output:** u32 1 if the line meets the sphere, else 0.
- **Reads / changes:** writes `sphereDisc`, `sphereB`, `sphereA` when it
  returns 1.
- **Behaviour:** **[exact]** `r` = shape radius, `c` = matrix row 3
  (offset 0x30).
  1. `s` = `Vec_Sub(start, c)`, `e` = `Vec_Sub(end, c)`, `d` =
     `Vec_Sub(e, s)`.
  2. `cc` = `Vec_Dot(s, s)`; `a` = `Vec_Dot(d, d)`; `b` = `Vec_Dot(s,
     d)`.
  3. `disc` = `b`·`b` − `a`·(`cc` − `r`·`r`).
  4. If `disc` < 0 return 0. Otherwise store `disc`, `b`, `a` in
     `sphereDisc`, `sphereB`, `sphereA` and return 1.

### RaySphere_Hit (handler, shape, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_0897191C

- **Description:** the entry point of a ray into a sphere, from the
  values `RaySphere_Test` kept.
- **Inputs:** as a ray handler's method 0x10.
- **Output:** u32 1 on a hit, else 0.
- **Reads / changes:** `sphereDisc`, `sphereB`, `sphereA`; writes `hit`.
- **Behaviour:** **[exact]**
  1. `q` = sqrt(`sphereDisc`); `inv` = 1.0 / `sphereA`; `t1` = (−`q` −
     `sphereB`) × `inv`; `t2` = (`q` − `sphereB`) × `inv`.
  2. If not (`t1` ≤ 1.0), return 0. If `t2` < 0, return 0.
  3. `t` = `t1`, or 0 if `t1` ≤ 0.
  4. `P` = `Vec_Scale(Vec_Sub(end, start), t)`; `hit[0x10]` =
     `Vec_Add(start, P)`; `hit[0x00]` = `Vec_Sub(hit[0x10], matrix row
     3)` (not normalised).
  5. `hit[0x40]` = sqrt(`sphereA`) × `t1` — the unclamped `t1`, negative
     when the ray starts inside **[quirk Q-1303]**. Return 1.

### RayGrid_CellTriangles (context, shape, start, dir, first, count, hit) -> 0 or 1

Original: func_08971A58

- **Description:** nearest hit among the triangles of one grid cell.
- **Inputs:** `context` (not used); `shape`, a grid mesh; `start`,
  `dir`: vectors; `first`, `count`: u32 triangle numbers; `hit`: record.
- **Output:** u32 1 if any triangle was hit, else 0.
- **Reads / changes:** writes `hit` on a hit.
- **Behaviour:** **[exact]**
  1. `best` = 1000000.0; `found` = 0.
  2. For `i` = 0 … `count` − 1 (u32): triangle number `k` = `first` +
     `i`; build (vertex a, vertex b, vertex c) from its three indices
     (x, y, z of the 16-byte vertices, w not set) and call
     `Triangle_RayHit(triangle, start, dir, &t, 1)`. If non-zero and `t` <
     `best`: `best` = `t`, `hit[0x4C]` = `k`, `found` = 1.
  3. If `found` is 0, return 0.
  4. `P` = `Vec_Scale(dir, best)`; `hit[0x10]` = `Vec_Add(start, P)`;
     `hit[0x40]` = `Vec_Length(P)`.
  5. `hit[0x00]` = `Vec_Cross(b − a, c − a)` (not normalised) of the
     **last triangle tested**, not of the nearest one **[quirk Q-1304]**.
     Return 1.

### RayGrid_Walk (context, shape, start, end, dir, invDir, pos, level, cellX, cellZ, size, invSize, cx, cz, index, base, width, depth, hit) -> 0 or 1

Original: func_08971C88

- **Description:** walks the cells of one grid level along a ray (2D, in
  x and z), descending into split cells, until a triangle is hit.
- **Inputs:** `context`: the grid handler object (its u32 at offset 0x04
  holds the end cell, see `RayGrid_Hit`); `shape`; `start`, `end`,
  `dir`: vectors; `invDir`: 3 f32; `pos`: vector, the walk position
  relative to this level's origin (only x and z used; copied); `level`,
  u32; `cellX`, `cellZ` (f32): the current cell's lower x and z
  boundary relative to the origin; `size` (f32) the cell size; `invSize`
  (f32) its inverse; `cx`, `cz` (u32) the cell; `index` (u32) its word
  index; `base` (u32) start of this level's words; `width`, `depth`
  (u32); `hit` record.
- **Output:** u32 1 on a hit (record written), 0 otherwise.
- **Reads / changes:** the grid; writes `hit` on a hit.
- **Behaviour:** **[exact]** All conversions from float to unsigned
  integer below work like this: a value below 2147483648.0 is truncated
  toward zero as a signed 32-bit value (so negatives become large
  unsigned numbers); a larger one has 2147483648.0 subtracted, is
  truncated and gets 0x80000000 added. "As float" of an unsigned value
  converts it as signed and adds 4294967296.0 when it was negative.
  1. `P` = copy of `pos`; `sub` = `size` × 0.25; `subInv` = `invSize` ×
     4.0.
  2. Loop:
     1. Read the cell word `index`.
     2. If `count` is 0xFF: `Q` = copy of `P`; `Q.x` −= (`cx` as float)
        × `size`; `Q.z` −= (`cz` as float) × `size`. `sx` =
        truncate(`Q.x` × `subInv`) and `sz` = truncate(`Q.z` ×
        `subInv`) as signed integers; if `sx` ≥ 4 as unsigned, `sx` =
        3; same for `sz`. `newBase` = `base` + `levelCount[level]`. Call
        `RayGrid_Walk(context, shape, start, end, dir, invDir, Q, level
        + 1, (sx as float) × sub, (sz as float) × sub, sub, subInv, sx,
        sz, newBase + offset + sx + 4·sz, newBase, 4, 4, local)`. If it
        returns non-zero, copy the 0x50-byte local record to `hit` and
        return 1.
     3. Else if `count` is not 0: if `RayGrid_CellTriangles(context,
        shape, start, dir, offset, count, local)` returns non-zero, copy
        the local record to `hit` and return 1.
     4. If `index` equals `context[0x04]`, return 0. This is compared at
        every level, though the end cell is a level-0 index
        **[quirk Q-1305]**.
     5. `sx` = +1, −1 or 0 as `dir.x` > 0, < 0 or neither; `sz` likewise
        for `dir.z`.
     6. `nx` = `cellX` + `size` if `sx` > 0, else `cellX`; `tx` = (`nx` −
        `P.x`) × `invDir.x`. `nz` = `cellZ` + `size` if `sz` > 0, else
        `cellZ`; `tz` = (`nz` − `P.z`) × `invDir.z`.
     7. If `tx` < `tz`: `step` = `Vec_Scale(dir, tx)`; if `sx` > 0:
        `cx` += 1, `index` += 1, `cellX` = `nx`; otherwise `cellX` −=
        `size`, `cx` −= 1, `index` −= 1. `inside` = (`cx` < `width`,
        unsigned).
     8. Otherwise: `step` = `Vec_Scale(dir, tz)`; `inside` = (`cx` <
        `width`); if `sz` > 0: `index` += `width`, `cz` += 1, `cellZ` =
        `nz`; otherwise `cellZ` −= `size`, `index` −= `width`, `cz` −= 1.
     9. `P` = `Vec_Add(P, step)`.
     10. If not `inside`, return 0. If not (`cz` < `depth`, unsigned),
         return 0. Otherwise repeat the loop.

### RayGrid_Hit (handler, shape, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08972224

- **Description:** ray cast against a grid mesh (in world space): moves
  the start onto the mesh's bounding box if needed, then walks the grid.
- **Inputs:** as a ray handler's method 0x10 (`matrix`, `inverse` not
  used). `handler` is used as the walk context.
- **Output:** u32 the walk's result (1 on a hit), or 0.
- **Reads / changes:** `handler[0x04]`; writes `hit` (keeping its word at
  0x48) on a hit; may print a message.
- **Behaviour:** **[exact]**
  1. `S` = copy of `start`, `E` = copy of `end` (4 components).
  2. Get the bounds: shape method 0x38 (shape, none, &min, &max).
  3. If `S.x` < `min.x`, or `S.z` < `min.z`, or not (`S.x` ≤ `max.x`), or
     not (`S.z` ≤ `max.z`):
     1. `half` = `Vec_Scale(Vec_Sub(max, min), 0.5)`; `centre` =
        `Vec_Scale(Vec_Add(max, min), 0.5)`.
     2. Build on the stack a box shape whose half extents (offset 0x10)
        are `half` (its type and other fields are left unset), a handler
        object whose method table is the box ray handler's, an identity
        matrix with row 3 = (`centre.xyz`, 1), and an identity matrix with
        row 3 = (−`centre.xyz`, 1).
     3. Call `RayBox_Hit(handlerObject, box, matrix, inverseMatrix, S,
        E, local)`, ignoring its result, then set `S` =
        `Vec_Add(centre, local[0x30])` **[quirk Q-1306]**. (The box's
        method table is then reset to the base shape table and its u16 at
        0x06 cleared; nothing reads them.)
  4. `D` = `Vec_Sub(E, S)`. For each of x, y, z: if |`D.c`| < 0.0001, set
     `D.c` to 0 and `inv.c` to 10000.0; otherwise `inv.c` = 1.0 / `D.c`.
  5. End cell: `ex` = unsigned(( `E.x` − `min.x`) × (1/64)), `ez` =
     unsigned((`E.z` − `min.z`) × (1/64)) (conversion as in
     `RayGrid_Walk`); `handler[0x04]` = `ex` + `ez` × `width` (u32).
  6. Start: `rel.x` = `S.x` − `min.x`, `rel.z` = `S.z` − `min.z` (`rel.y`,
     `rel.w` not set); `cx` = unsigned(`rel.x` × (1/64)), `cz` =
     unsigned(`rel.z` × (1/64)).
  7. If `cx` < `width` and `cz` < `depth` (unsigned): call
     `RayGrid_Walk(handler, shape, S, E, D, inv, rel, 0, (cx as float) ×
     64, (cz as float) × 64, 64.0, 1/64, cx, cz, cx + cz × width, 0,
     width, depth, local)`. If it returns 0, return 0. Otherwise copy the
     0x50-byte local record into `hit` but keep `hit[0x48]` as it was,
     and return the walk's result.
  8. Otherwise print `Ray cast starting out of bounding box!` and a line
     break (`Lib_Printf`) and return 0.

### RayWall_Test (handler, shape, matrix, inverse, start, end) -> 0 or 1

Original: func_089727E0

- **Description:** quick test whether a segment can cross a wall.
- **Inputs:** as a ray handler's method 0x08 (`handler`, `matrix`,
  `inverse` not used; the wall is in world space).
- **Output:** u32 0 or 1.
- **Behaviour:** **[exact]** `S`, `E` = copies of `start`, `end`; `n` =
  the point count.
  1. If flags bit 1 is set: for each edge `i` = 0 … `n` − 2 (u32): with
     `N` = normal `i` + 1 and `P` = point `i` (as vectors), if not
     (`Vec_Dot(Vec_Sub(S, P), N)` ≤ 0) return 1; if not
     (`Vec_Dot(Vec_Sub(E, P), N)` ≤ 0) return 1. After the loop return 0.
  2. Otherwise: for each edge `i` = 0 … `n` − 2: if both
     `Vec_Dot(Vec_Sub(S, P), N)` > 0 and `Vec_Dot(Vec_Sub(E, P), N)` > 0
     (each tested as "not ≤ 0", the second only when the first holds),
     return 0.
  3. `d` = `Vec_Sub(E, S)`; `M` = (`d.z`, 0, −`d.x`). `prev` = 0. For
     each point `j` = 0 … `n` − 1: `cur` = `Vec_Dot(Vec_Sub(S, point j),
     M)`; if `prev` × `cur` < 0 return 1; `prev` = `cur`. Return 0.

### RayWall_Hit (handler, shape, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08972B64

- **Description:** first wall edge a segment crosses from the front.
- **Inputs:** as a ray handler's method 0x10 (`handler`, `matrix`,
  `inverse` not used).
- **Output:** u32 1 on a hit, else 0.
- **Reads / changes:** writes `hit` on a hit.
- **Behaviour:** **[exact]**
  1. `S`, `E` = copies of `start`, `end`; `D` = `Vec_Sub(E, S)`; `A` =
     point 0 (as a vector, w not set).
  2. For `i` = 0 … `n` − 2 (u32): `N` = normal `i` + 1, `B` = point `i` +
     1. If `Vec_Dot(N, D)` < 0 and `SegmentsXZ_Cross(S, E, A, B, &t, &u)`
     returns non-zero: `D` = `Vec_Scale(D, t)`; `hit[0x10]` =
     `Vec_Add(S, D)`; `hit[0x40]` = `Vec_Length(D)`; `hit[0x00]` = `N`
     (all 16 bytes; its w was never set); return 1. Then `A` = `B` (16
     bytes).
  3. Return 0.

### DynBody_RefreshInverse (body)

Original: func_08972DB8

- **Behaviour:** `Mat_InverseRigid(body+0xD0, body+0x90)`.

### DynBody_InitCopy (dest, source) -> dest

Original: func_08972DD8

- **Description:** makes `dest` a new rigid body with the settings of
  `source` (copy constructor).
- **Inputs:** `dest`: 0x180 bytes of memory; `source`: a rigid body.
- **Output:** `dest`.
- **Behaviour:**
  1. `Body_Init(dest, 1)`; set `dest`'s method table (0x4C) to
     `bodyMethods`.
  2. Copy from `source`: the f32 at 0x160 and 0x164; the 64 bytes at
     0x50.
  3. Set the velocities (0x110–0x118, 0x120–0x128) to 0.0 and 0x16C to 0.
  4. Copy the u8 at 0x168 and 0x169, the shape pointer at 0x0C (the shape
     is shared, not copied), the 16 bytes at 0x150, the f32 at 0x170 and
     0x174, the u32 at 0x38.
  5. Set force and torque (0x130–0x138, 0x140–0x148) to 0.0; the u8 at
     0x43 to 1; the u32 at 0x44 to 1.
  6. Copy the u32 at 0x178 and 0x17C. Return `dest`.

### DynBody_UpdateBroadphase (body)

Original: func_08972FB8

- **Behaviour:**
  1. Call the body's own method 0x48 (body, &min, &max) (normally
     `DynBody_GetBounds`).
  2. `Sap_Update(world + 0x10, body, &min, &max)`, `world` being
     the pointer at body+0x08.

### DynBody_GetBounds (body, minOut, maxOut)

Original: func_08973028

- **Behaviour:** call the shape's method 0x38 (shape, body+0x90, minOut,
  maxOut). The shape must exist.

### DynBody_ClearMotion (body)

Original: func_08973068

- **Behaviour:** set to 0.0 the force (0x130–0x138), the torque
  (0x140–0x148), the linear velocity (0x110–0x118) and the angular
  velocity (0x120–0x128), in that order; then the u32 at 0x16C to 0.

### DynBody_SyncFromMatrix (body)

Original: func_089730A4

- **Behaviour:** `DynBody_RefreshInverse(body)`; then copy the position
  (0xC0–0xC8) to the previous position (0x10–0x18).

### DynBody_SetPosition (body, position)

Original: func_089730E0

- **Behaviour:** copy `position.xyz` to 0xC0–0xC8, then
  `DynBody_RefreshInverse(body)`.

### DynBody_AddForce (body, force)

Original: func_08973110

- **Behaviour:** add `force.xyz` to 0x130–0x138, component by component.

### DynBody_AddTorque (body, torque)

Original: func_08973144

- **Behaviour:** add `torque.xyz` to 0x140–0x148.

### DynBody_Clone (body) -> copy

Original: func_08973178

- **Output:** the new body, or 0.
- **Behaviour:** `p` = `Heap_Alloc(0x10, 0x180)`; if 0 return 0;
  otherwise return `DynBody_InitCopy(p, body)`.

### DynBody_DebugDraw (body)

Original: func_089731CC

- **Behaviour:** colour = 0xFF0000FF if the u8 at 0x41 is non-zero,
  else 0xFFFFFFFF if the u8 at 0x40 is non-zero, else 0xFF808080. Call the
  shape's method 0x30 (shape, body+0x90, colour).

### DynBody_SaveSize (body) -> bytes

Original: func_08973230

- **Output:** u32 0x180 + the shape's method 0x18 result, or 0x180 when
  there is no shape.

### DynBody_Save (body, dest, base) -> end

Original: func_08973274

- **Description:** writes the body and its shape into a save buffer.
- **Inputs:** `dest`: where to write; `base`: the buffer start that
  offsets are relative to.
- **Output:** the address after what was written.
- **Behaviour:**
  1. `Lib_MemCopy(dest, body, 0x180)`.
  2. If the body has a shape: `dest[0x0C]` = (`dest` + 0x180) − `base`;
     `end` = shape method 0x20 (shape, `dest` + 0x180, `base`).
     Otherwise `dest[0x0C]` = 0 and `end` = `dest` + 0x180.
  3. `Empty_118(dest)`. Return `end`.

### DynBody_Integrate (body, dt, gravity)

Original: func_08973314

- **Description:** one physics step of a rigid body.
- **Inputs:** `body`; `dt`, `gravity`: f32.
- **Reads / changes:** the body's motion fields, matrices, accumulators.
- **Behaviour:** **[exact]**
  1. If the u8 at 0x168 is 0, return. Set 0x16C to 0.
  2. If the u8 at 0x169 is non-zero (driven body): `v` = `Vec_Sub(prev
     position (0x10), position (0xC0))`; linear velocity =
     `Vec_DivScalar(v, dt)` — previous minus current, so the opposite of
     the real velocity **[quirk Q-1307]**; angular velocity = 0; previous
     position = position. Go to step 10.
  3. Previous position = position; the f32 at 0x8C = 0.
  4. `a` = `Vec_Scale(force, dt × invMass)`. Velocity: `x` = `x` + `a.x`;
     `y` = (`a.y` + `gravity` × `dt`) + `y`; `z` = `z` + `a.z`. Each
     component whose absolute value is below 0.003 is set to 0.
  5. Position += velocity × `dt` (per component: `p` + `v`·`dt`).
     Velocity = `Vec_Scale(velocity, 1.0 − linearDamping × dt)`.
  6. `T` = torque; `T` = `Mat_RotateVec(inverse (0xD0), T)`; then
     `Mat_RotateVec(inverse inertia (0x50), T)`; then
     `Mat_RotateVec(world (0x90), T)` (each in place).
  7. Angular velocity `w` += `T` × `dt` per component; each component
     below 0.001 in absolute value is set to 0; then `w` =
     `Vec_Scale(w, 1.0 − angularDamping × dt)`.
  8. `r` = `w` × `dt` (per component). For each rotation row in order
     (0x90, 0xA0, 0xB0): row.xyz += `Vec_Cross(r, row)`.
  9. Re-orthonormalise: `B` = `Vec_Normalize(row 1)`; `C` =
     `Vec_Normalize(Vec_Cross(row 0, B))`; `A` =
     `Vec_Normalize(Vec_Cross(B, C))`; rows 0, 1, 2 (xyz only) = `A`,
     `B`, `C`.
  10. `DynBody_RefreshInverse(body)`; set force and torque to 0.

### SphereBox_Test (handler, sphere, matrixA, inverseA, box, matrixB, inverseB) -> 0 or 1

Original: func_089737EC

- **Behaviour:** **[exact]** `r` = radius, `h` = box half extents.
  1. `c` = `Mat_TransformVec4(inverseB, matrixA row 3)` (sphere centre in
     box space). `d` = 0.
  2. `dx` = |`c.x`| − `h.x`. If `r` < `dx` return 0. If `dx` > 0, `d` =
     0 + `dx`·`dx`.
  3. `r2` = `r`·`r`. `dy` = |`c.y`| − `h.y`; if `dy` > 0: `d` += `dy`·`dy`;
     if not (`d` ≤ `r2`) return 0.
  4. `dz` = |`c.z`| − `h.z`; if `dz` > 0: `d` += `dz`·`dz`; if not (`d` ≤
     `r2`) return 0.
  5. Return 1 if `d` < `r2`, else 0.

### Sphere_GetBounds (sphere, matrix, minOut, maxOut)

Original: func_08973968

- **Behaviour:** with `c` = matrix row 3 and `r` the radius (read again
  for each component): `maxOut.xyz` = `c` + `r`, then `minOut.xyz` = `c`
  − `r`.

### Sphere_Extent (sphere, unused1, unused2, minOut, maxOut)

Original: func_089739D4

- **Behaviour:** `*minOut` = −radius; `*maxOut` = radius.

### SpherePoint_Test (handler, sphere, matrixA, inverseA, other, matrixB, inverseB) -> 0 or 1

Original: func_089739EC

- **Behaviour:** return 1 if `Vec_LengthSq(Vec_Sub(matrixB row 3,
  matrixA row 3))` ≤ radius × radius, else 0. The other shape is not
  read.

### SpherePyramid_Test (handler, sphere, matrixA, inverseA, pyramid, matrixB, inverseB) -> 0 or 1

Original: func_08973A6C

- **Behaviour:** **[exact]** `r` = radius; `half`, `height` as for
  `RayPyramid_Test`.
  1. `c` = `Mat_TransformVec4(inverseB, matrixA row 3)`. If `c.y` < −`r`,
     return 0.
  2. Replace `c.x` and `c.z` by their absolute values. `Q` = (`c.x`, `c.y`
     − `height`, `c.z`). `N` = the vector at pyramid+0x10.
  3. `d1` = `Vec_Dot(Q, N)`; if not (`d1` ≤ `r`) return 0. `out1` = (`d1`
     > 0).
  4. `N2` = (0, `N.y`, `N.x`); `d2` = `Vec_Dot(Q, N2)`; if not (`d2` ≤
     `r`) return 0. `out2` = (`d2` > 0).
  5. `r2` = `r`·`r`. If `Q.y` > 0 and not (`Vec_LengthSq(Q)` ≤ `r2`),
     return 0.
  6. If `c.y` < 0 (below the base):
     1. If `c.x` < `half` and `c.z` > `half`: return 1 if
        `Vec_LengthSq((0, c.y, c.z − half))` ≤ `r2`, else 0.
     2. Else if `c.x` > `half` and `c.z` < `half`: same with (`c.x` −
        `half`, `c.y`, 0).
     3. Else: return 1 if `c.x` ≤ `half` or `c.z` ≤ `half`; otherwise
        test (`c.x` − `half`, `c.y`, `c.z` − `half`) the same way.
  7. Otherwise: if not `out1` or not `out2`, return 1. Else `E` =
     `Vec_Normalize((half, −height, half))`; `p` = `Vec_Dot(E, Q)`;
     return 1 if `Vec_LengthSq(Vec_Sub(Q, Vec_Scale(E, p)))` ≤ `r2`,
     else 0.

### SphereSphere_Test (handler, sphereA, matrixA, inverseA, sphereB, matrixB, inverseB) -> 0 or 1

Original: func_08973DD4

- **Behaviour:** return 1 if `Vec_LengthSq(Vec_Sub(matrixA row 3,
  matrixB row 3))` ≤ (rA + rB)², else 0 (the sum is squared as
  (`rA` + `rB`) × (`rA` + `rB`)).

### SphereSphere_Contact (handler, sphereA, matrixA, inverseA, previousA, sphereB, matrixB, inverseB, previousB, offsetOut, contactOut, countOut, body) -> 0 or 1

Original: func_08973E50

- **Description:** contact between two spheres, using their movement
  this step.
- **Output:** u32 1 if a contact was added, else 0.
- **Reads / changes:** writes `offsetOut`, `*contactOut`, `*countOut`;
  adds a contact to `body`'s list.
- **Behaviour:** **[exact]**
  1. `pA` = matrixA row 3, `pB` = matrixB row 3 (xyz). `mA` =
     `Vec_Sub(pA, previousA)`; `mB` = `Vec_Sub(pB, previousB)`; `rel` =
     `Vec_Sub(mB, mA)`; `sep` = `Vec_Sub(pA, pB)`. `rA`, `rB` = radii.
  2. `a` = `Vec_Dot(rel, rel)`. If `a` < 0.01 (nearly no relative
     movement):
     1. `len` = `Vec_NormalizeLength(sep, sep)` (in place).
     2. `offsetOut` = `Vec_Scale(sep, (−rA − rB) + len)`.
     3. The contact point and normal are built from a 16-byte stack
        vector this function never writes **[quirk Q-1308]**: point =
        `Vec_Add(pA, Vec_Scale(V, rA))`, normal = −`V`.
     4. Go to step 5.
  3. Otherwise: `b` = `Vec_Dot(rel, sep)`; if `b` < 0 return 0. `c` =
     `Vec_Dot(sep, sep)` − (`rA` + `rB`)². If
     `Math_SolveQuadratic(&t1, &t2, a, b × −2.0, c)` returns 0, return 0.
     `t` = the smaller of `t1`, `t2` (`t1` if `t1` < `t2`). If `t` > 0
     return 0.
  4. `offsetOut` = `Vec_Scale(rel, t)`; `N` =
     `Vec_Normalize(Vec_Sub(Vec_Add(pB, offsetOut), pA))`; point =
     `Vec_Add(pA, Vec_Scale(N, rA))`; normal = −`N`.
  5. Contact record: point (and its w), normal, friction product
     `sphereA[0x08]` × `sphereB[0x08]`, restitution product. `*contactOut`
     = `ContactPool_Add(body + 0x16C, record)`; `*countOut` = 1; return 1.

### SphereGrid_Contact (handler, sphere, matrixA, inverseA, previousA, grid, matrixB, inverseB, previousB, offsetOut, contactOut, countOut, body) -> 0 or 1

Original: func_0897429C

- **Behaviour:** **[exact]**
  1. `Q` = (`c.x`, `c.y` − radius, `c.z`) with `c` = matrixA row 3.
  2. `tri` = −1, `shade` = 0. `H` = `Grid_HeightAt(grid, Q, N, &tri,
     &material, &shade)`.
  3. `d` = `Q.y` − `H`. If `d` > 0 return 0.
  4. `Q.y` = `H`; `offsetOut.xyz` = (0, −`d`, 0).
  5. Contact record: point `Q`, normal `N`, friction and restitution
     products. `*contactOut` = `ContactPool_Add(body + 0x16C, record)`;
     `*countOut` = 1; return 1.

### SphereWall_Test (handler, sphere, matrixA, inverseA, wall, matrixB, inverseB) -> 0 or 1

Original: func_08974450

- **Behaviour:** **[exact]** `c` = matrixA row 3, `r` = radius, `n` =
  point count. `side(N, P)` = `Vec_Dot(Vec_Sub(c, P), N)`.
  1. If not (`side(normal 0, point 0)` ≤ `r`) return 0.
  2. If not (`side(normal n, point n − 1)` ≤ `r`) return 0.
  3. If flags bit 1 is set: for `i` = 0 … `n` − 2 (u32), if `side(normal
     i + 1, point i)` < `r` return 1; then return 0.
  4. Otherwise: for `i` = 0 … `n` − 2, if not (`side(normal i + 1, point
     i)` ≤ `r`) return 0; then return 1.

### Static_GetBounds (object, minOut, maxOut)

Original: func_08974708

- **Behaviour:** the shape's method 0x38 (shape, object+0x50, minOut,
  maxOut).

### Static_Register (object)

Original: func_08974748

- **Behaviour:** `Water_Update(shape, object+0x50)`.

### Static_UpdateBroadphase (object)

Original: func_08974768

- **Behaviour:** as `DynBody_UpdateBroadphase` (own method 0x48, then
  `Sap_Update(world + 0x10, object, &min, &max)`).

### Static_DebugDraw (object)

Original: func_089747D8

- **Behaviour:** the shape's method 0x30 (shape, object+0x50,
  0x80808080).

### Static_ShapeQuery (object, a, b, c, d) -> result

Original: func_08974814

- **Behaviour:** return the shape's method 0x40 (shape, object+0x50, a,
  b, c, d).

### Static_SaveSize (object) -> bytes

Original: func_0897485C

- **Output:** 0xD0 + the shape's method 0x18, or 0xD0 without a shape.

### Static_Save (object, dest, base) -> end

Original: func_089748A0

- **Behaviour:**
  1. `Lib_MemCopy(dest, object, 0xD0)`; `Body_ResetLinks(dest)`.
  2. If the object has a shape: `dest[0x0C]` = (`dest` + 0xD0) − `base`;
     `end` = shape method 0x20 (shape, `dest` + 0xD0, `base`). Otherwise
     `end` = `dest` + 0xD0 (the copied 0 stays at 0x0C).
  3. `Empty_118(dest)`; return `end`.

### Grid_PointInTriangleXZ (grid, point, triangle) -> 0 or 1

Original: func_08974940

- **Description:** whether a point lies inside a triangle seen from
  above (x–z plane), edges included.
- **Inputs:** `triangle`: the address of its three u16 indices.
- **Behaviour:** **[exact]** With `A`, `B`, `C` the vertices and (`px`,
  `pz`) the point:
  1. `s1` = (`B.z` − `A.z`)·(`px` − `B.x`) + (`A.x` − `B.x`)·(`pz` −
     `B.z`); if `s1` < 0 return 0.
  2. `s2` = (`C.z` − `B.z`)·(`px` − `C.x`) + (`B.x` − `C.x`)·(`pz` −
     `C.z`); if `s2` < 0 return 0.
  3. `s3` = (`A.z` − `C.z`)·(`px` − `A.x`) + (`C.x` − `A.x`)·(`pz` −
     `A.z`); return 0 if `s3` < 0, else 1.

### Grid_Destroy (grid, flags)

Original: func_08974A30

- **Behaviour:** if `grid` is 0, do nothing. Set its method table to
  `gridMeshMethods`; for each of the pointers at 0x1C, 0x24, 0x2C that is
  non-zero, `Heap_Free` it. Set the method table to the intermediate
  shape table, clear the u16 at 0x06, set the method table to the base
  shape table. If `flags` bit 0 is set, `Heap_Free` the grid itself.

### Grid_Relocate (grid, base)

Original: func_08974AE8

- **Behaviour:** add `base` to the pointers at 0x1C, 0x24 and 0x2C.

### Grid_GetTriangle (grid, number, cornersOut, normalOut, materialOut, shadeOut)

Original: func_08974B10

- **Description:** a triangle's corners and, on request, its normal,
  material and shade.
- **Inputs:** `cornersOut`: three vectors (16 bytes apart, xyz written);
  `normalOut`, `materialOut` (u32), `shadeOut` (u32): may each be 0.
- **Behaviour:** **[exact]**
  1. Read corners `A`, `B`, `C`.
  2. If `materialOut`: store the material's low 8 bits.
  3. If `shadeOut`: `s` = truncate(((shade A as float) + (shade B as
     float)) + (shade C as float)) — the sum, not the average
     **[quirk Q-1309]** (unsigned-to-float conversion as in
     `RayGrid_Walk`); store `s`; if `s` ≥ 256 (unsigned), store 255
     instead.
  4. If `normalOut`: `normalOut` = `Vec_Normalize(Vec_Cross(B − A, C −
     A))`.
  5. Write `A`, `B`, `C` (xyz) to the three corner vectors.

### Grid_DebugDrawAt (grid, a, b)

Original: func_08974D2C

- **Description:** draws the triangles of the grid cell under the middle
  of two points (debug).
- **Behaviour:** **[exact]**
  1. `DebugTri_Clear()`. `m` = `Vec_Scale(Vec_Add(a, b), 0.5)`; `lx`
     = `m.x` − `min.x`; `lz` = `m.z` − `min.z`. Cell sizes 64, 16, 4.
  2. `cx` = unsigned(`lx` × (1/64)), `cz` likewise (conversion as in
     `RayGrid_Walk`); `index` =
     `cx` + `cz` × `width`; `base` = 0.
  3. Repeat 3 times (level `L` = 0, 1, 2):
     1. Read word `index`. If `count` is 0xFF: `base` +=
        `levelCount[L]`; `lx` −= (`cx` as float) × size[L]; `lz` −= (`cz`
        as float) × size[L]; `cx` = unsigned(`lx` × 1/size[L+1]), `cz`
        likewise; `index` = `base` + `offset` + `cx` + 4·`cz`.
     2. Else if `count` is 0: return.
     3. Else: for each triangle `offset` + `i` (`i` < `count`):
        `Grid_GetTriangle(grid, offset + i, corners, normal, 0, 0)` and
        `DebugTri_Add(corners, normal, 0, 0, 0)`. The loop then
        goes on with the same `index`, so the same triangles are drawn
        again for each remaining level **[quirk Q-1310]**.

### Grid_GetBounds (grid, matrix, minOut, maxOut)

Original: func_0897506C

- **Behaviour:** `maxOut.xyz` = the maximum corner (0x44); `minOut.xyz`
  = the minimum corner (0x38). `matrix` is ignored.

### Grid_SaveSize (grid) -> bytes

Original: func_089750A8

- **Behaviour:** (`levelCount[0]` + `levelCount[1]` + `levelCount[2]`) ×
  4 + 0x50 + triangles × 8 (+ 8 more if the triangle count is odd) +
  vertices × 16, rounded up to a multiple of 16 (u32).

### Grid_Save (grid, dest, base) -> end

Original: func_0897511C

- **Behaviour:**
  1. Copy the 0x50-byte header to `dest`; `p` = `dest` + 0x50.
  2. `dest[0x2C]` = `p` − `base`; copy vertices × 16 bytes; advance `p`.
  3. `dest[0x24]` = `p` − `base`; copy triangles × 8 bytes; advance `p`
     by that size, plus 8 if the count is odd (the padding is not
     written).
  4. `dest[0x1C]` = `p` − `base`; copy the cell words (sum of the level
     counts × 4 bytes). Round that size up to a multiple of 16 and return
     `p` + the rounded size.

### Grid_HeightAt (grid, point, normalOut, triangleInOut, materialOut, shadeOut, unused) -> height

Original: func_0897523C

- **Description:** ground height under a point, with the ground's normal,
  material and shade, remembering the triangle for the next call.
- **Inputs:** `point`: vector (x and z used, y for choosing between
  overlapping triangles); `normalOut`: vector or 0; `triangleInOut`: s32
  or 0 (−1 = none); `materialOut`, `shadeOut`: u32 or 0; a seventh input
  is not used.
- **Output:** f32 the height.
- **Behaviour:** **[exact]** A missing `normalOut`, `triangleInOut` or
  `materialOut` is replaced by a local (the triangle local holds −1). A
  missing `shadeOut` is only replaced in step 2.
  1. If `*triangleInOut` is not −1 and `Grid_PointInTriangleXZ(grid,
     point, that triangle)`:
     1. `*materialOut` = its material (u16).
     2. Shade plane: corners with y replaced by (shade as float):
        `A'`, `B'`, `C'`; `n` = `Vec_Normalize(Vec_Cross(B' − A', C' −
        A'))`; `s` = truncate(((`Vec_Dot(n, A')` − `n.x`·`point.x`) −
        `n.z`·`point.z`) / `n.y`); store `s` at `shadeOut` (which must
        exist — a missing one is written at address 0 on the PSP); if
        `s` ≥ 256 unsigned, store 255.
     3. `normalOut` = `Vec_Normalize(Vec_Cross(B − A, C − A))` with the
        real corners; return ((`Vec_Dot(N, A)` − `N.x`·`point.x`) −
        `N.z`·`point.z`) / `N.y`.
  2. Otherwise search the cells. Replace a missing `shadeOut` by a
     local. `lx` = `point.x` − `min.x`, `lz` = `point.z` − `min.z`; `cx`,
     `cz` = unsigned(`lx` × 1/64), unsigned(`lz` × 1/64); `index` = `cx`
     + `cz` × `width`; `base` = 0. No range check is made
     **[quirk Q-1311]**.
  3. For level `L` = 0, 1, 2:
     1. Read word `index`. If `count` is 0xFF: `base` +=
        `levelCount[L]`; `lx` −= (`cx` as float) × size[L]; `lz` −=
        (`cz` as float) × size[L]; `cx` = unsigned(`lx` × 1/size[L+1]);
        `cz` likewise; `index` = `base` + `offset` + `cx` + 4·`cz`;
        next level.
     2. If `count` is 0: `normalOut.xyz` = (0, 1, 0); `*materialOut` =
        −1; return 0.0.
     3. Otherwise `bestDiff` = 100000.0, `best` = −1. For each triangle
        `k` = `offset` + `i` (`i` < `count`) that contains the point
        (`Grid_PointInTriangleXZ`): `*materialOut` = its material;
        `*triangleInOut` = `k`; compute and store the shade as in step
        1.2 but **without** the 255 clamp (the clamped value is
        discarded) **[quirk Q-1312]**; compute `normalOut` and the height
        `h` as in step 1.3. If |`point.y` − `h`| < `bestDiff`: remember
        `bestDiff`, `best` = `k`, the 4 floats of `normalOut`, `h` and
        the stored shade.
     4. If `best` is not −1: write back the remembered normal (4
        floats), `*triangleInOut` = `best`, `*shadeOut` = the remembered
        shade, and return the remembered height. `*materialOut` keeps the
        material of the **last** containing triangle **[quirk Q-1312]**.
     5. Otherwise go on to the next level with the same `index` (the
        same search repeats).
  4. After three levels: `normalOut.xyz` = (0, 1, 0); `*materialOut` =
     −1; return 0.0.

### Wall_Destroy (wall, flags)

Original: func_08975E00

- **Behaviour:** if `wall` is 0, do nothing. Method table =
  `wallMethods`; `Heap_Free` the pointer at 0x30 and the one at 0x38
  (always called). Then as `Grid_Destroy` (intermediate table, clear
  0x06, base table, free the object if `flags` bit 0).

### Wall_Relocate (wall, base)

Original: func_08975E8C

- **Behaviour:** add `base` to the pointers at 0x30 and 0x38.

### Wall_GetBounds (wall, matrix, minOut, maxOut)

Original: func_08975EA8

- **Behaviour:** copy the 16 bytes at 0x20 to `minOut` and the 16 bytes
  at 0x10 to `maxOut`.

### Wall_SaveSize (wall) -> bytes

Original: func_08975F1C

- **Behaviour:** 0x40 + `n` × 8 + (`n` × 8 + 8), rounded up to a
  multiple of 16.

### Wall_Save (wall, dest, base) -> end

Original: func_08975F4C

- **Behaviour:** copy the 0x40 header; `dest[0x30]` = (`dest` + 0x40) −
  `base`; copy the points (`n` × 8); `dest[0x38]` = next − `base`; copy
  the normals (`n` × 8 + 8). Return the end address rounded up to a
  multiple of 16 (if its low 4 bits are not 0: clear them and add 16).

### Surface_AllocVertices (count, size) -> address

Original: func_08976008

- **Output:** an address in the current scratch buffer, or 0.
- **Behaviour:** `n` = `count` × `size` (low 32 bits). If `scratchUsed` +
  `n` > `scratchLimit` (unsigned), return 0. Otherwise return
  `scratchBuffers[scratchIndex]` + `scratchUsed` and add `n` to
  `scratchUsed`.

### Surface_LerpVertex (out, a, b, t)

Original: func_08976060

- **Behaviour:** **[exact]** `s` = 1.0 − `t`. For x, y, z, then u, v:
  `out.c` = `a.c`·`s` + `b.c`·`t`. `out.colour` = `a.colour`.

### Surface_DrawQuad (orientation, colour, x, y, z, length)

Original: func_089760F0

- **Description:** draws a flat textured rectangle 12 units wide as one
  4 × 4 Bezier patch.
- **Behaviour:** **[exact]**
  1. `V` = `Surface_AllocVertices(16, 0x18)`; if 0 return.
  2. Corner vertices (all with `colour`): `V0` at (`x`, `y`, `z`),
     uv (0, 0). `L` = `length` × (1/12) (the constant 0.083333336).
  3. If `orientation` is 1: `Gu_PatchDivision(16, 4)`; `V3` at (`x` + 12,
     `y`, `z`), uv (1, 0); `V12` at (`x`, `y`, `z` + `length`), uv (0,
     `L`); `V15` at (`x` + 12, `y`, `z` + `length`), uv (1, `L`).
     Otherwise: `Gu_PatchDivision(4, 16)`; `V3` at (`x`, `y`, `z` + 12),
     uv (0, 1); `V12` at (`x` + `length`, `y`, `z`), uv (`L`, 0); `V15`
     at (`x` + `length`, `y`, `z` + 12), uv (`L`, 1).
  4. With `t1` = 0.33 and `t2` = 0.66 (`Surface_LerpVertex`, in this
     order): V1 = (V0, V3, t1); V2 = (V0, V3, t2); V13 = (V12, V15, t1);
     V14 = (V12, V15, t2); V4 = (V0, V12, t1); V8 = (V0, V12, t2); V7 =
     (V3, V15, t1); V11 = (V3, V15, t2); V5 = (V4, V7, t1); V6 = (V4,
     V7, t2); V9 = (V8, V11, t1); V10 = (V8, V11, t2).
  5. `Gfx_DrawBezier3D(V, 4, 4)`.

### Surface_NextFrame ()

Original: func_089763C8

- **Behaviour:** `surfaceFrame` += 1; if it is not below
  `surfaceFrameCount` (unsigned), set it to 0.

### Surface_BeginDraw ()

Original: func_089763F8

- **Behaviour:**
  1. `Material_Apply(surfaceMaterial, 0)`; `Gfx_Nothing(mainView + 0x40,
     0, 1)`.
  2. `dir` = `Vec_Normalize(Vec_Sub(camera[0x90], camera[0x80]))` with
     `camera` = mainView's pointer at 0xF0.
  3. `Material_Apply(surfaceMaterial, 0)` again;
     `Texture_Apply(surfaceTextures[surfaceFrame])`; `Gu_TexScale(1.0,
     1.0)`.
  4. `Lights_SetupSingle((dir.x, 0.1, dir.z))`.
  5. `Render_SetBlendFunc(0, 6, 3, 0xFFFFFF, 0xFFFFFF)`.
  6. Write the word 0x53000007 to the display list (`Gu_ListPosition(0)`,
     store, `Gu_SetListPosition` past it).
  7. `Render_SetAlphaTest(7, 0, 0xFF)`.
  8. Write 0x1C000001, 0x38000001, 0x21000001.

### Surface_EndDraw ()

Original: func_08976558

- **Behaviour:** `Lights_Restore()`; `Render_SetAlphaTest(6, 0, 0xFF)`;
  write 0x21000001; `Gu_TexScale(1.0, 1.0)`.

### Surface_DrawPiece (piece, camera, flags, colour, flatFirst, flatLast, x, y, z, unused1, unused2)

Original: func_089765B0

- **Description:** draws one surface piece: four rows of `n` heights
  turned into one Bezier patch of (2n − 1) × 7 control points.
- **Inputs:** `camera`: vector; `flags`: bit 0 orientation; `colour`:
  u32, 0 = fade by distance; `flatFirst`, `flatLast`: u8 (low byte used);
  `x`, `y`, `z`: f32 origin; two further f32 inputs are not used.
- **Behaviour:** **[exact]** `n` = the piece's s16 count; `W` = 2·`n` −
  1.
  1. `px` = `x` + (s32 at 0x38 as float) × 4; `pz` = `z` + (s32 at 0x3C as
     float) × 4.
  2. `V` = `Surface_AllocVertices(7 × W, 0x18)`; if 0 return.
  3. Step values. If `flags` bit 0: `px` += `n`·4; column step (`dx`,
     `dz`, `du`, `dv`) = (4, 0, 1/3, 0); start uv (`u`, `v`) = (`n`/3,
     0); half-steps: `hx1` = 2, `hz1` = 0, `hu1` = 1/6, `hv1` = 0 (mid
     column); `cx` = −2, `cu` = −1/6 (centre). Otherwise: `pz` += `n`·4;
     column step (0, 4, 0, 1/3); start uv (0, `n`/3); `hx1` = 0, `hz1` =
     2, `hu1` = 0, `hv1` = 1/6; `cx` = 2, `cu` = 1/6. Here 1/3 is
     0.33333334, `n`/3 is (`n` as float) × 0.33333334, and each half-step
     is the step × 0.5.
  4. For row `r` = 0 … 3 (its heights from the pointer `r` at the piece's
     start), with a row phase `rp` starting at 0:
     1. Go back to the row's start: `px` −= `dx`·`n`; `pz` −= `dz`·`n`;
        `u` −= `du`·`n`; `v` −= `dv`·`n`.
     2. `flat` = (`r` = 0 and `flatFirst`) or (`r` = 3 and `flatLast`).
        Column phase `cp` = 0.
     3. For column `c` = 0 … `n` − 1, main vertex index `m` = 2r·W + 2c:
        1. `h` = `y` if `flat` (or `c` ≥ `n`), else `y` + height `c` of
           the row.
        2. Colour: `colour` if non-zero; otherwise `d` =
           `Vec_LengthSq((px, h, pz) − camera)`; alpha = 255 if not (`d` <
           400), else (1 − `d`·0.0025)·180 + (`d`·0.0025)·255 (computed as
           `k` = `d` × 0.0025, ((1 − `k`) × 180) + (`k` × 255)); colour =
           0x00FFFFFF OR (unsigned(alpha) << 24).
        3. Vertex `m`: position (`px`, `h`, `pz`), colour, uv (`u`, `v`).
        4. If `c` > 0, vertex `m` − 1 (between columns): y = `h` if `cp`
           = 0; the y of vertex `m` − 2 if `cp` = 1; (`h` + that y) × 0.5
           if `cp` = 2. Position x = `px` − `hx1`, z = `pz` − `hz1`; uv =
           (`u` − `hu1`, `v` − `hv1`); colour as the main vertex.
        5. If `r` > 0, vertex `m` − W (between rows): y = `h`, the y of
           vertex `m` − 2W, or their average × 0.5, by `rp` (0, 1, 2).
           Position (`px` + `hz1`, ·, `pz` − `hx1`); uv (`u` + `hv1`, `v` −
           `hu1`). If also `c` > 0, vertex `m` − W − 1 (centre): y = the y
           of vertex `m` − 1 if `rp` = 0, of vertex `m` − 2W − 1 if `rp` =
           1, their sum × 0.5 if `rp` = 2; position (`px` + `cx`, ·, `pz` −
           2.0); uv (`u` + `cu`, `v` − 0.16666667).
        6. `cp` = `cp` + 1, back to 0 at 3. `px` += `dx`; `pz` += `dz`;
           `u` += `du`; `v` += `dv`.
     4. `rp` = `rp` + 1, back to 0 at 3. Next row: `px` −= `dz`; `pz` +=
        `dx`; `u` −= `dv`; `v` += `du`.
  5. `Gfx_DrawBezier3D(V, W, 7)`.

### Surface_DrawAll (origin, pieces, types, quads, quadCount, dim)

Original: func_08976C40

- **Inputs:** `origin`: an object whose position is at 0x30–0x38;
  `quadCount`: s32; `dim`: u8.
- **Behaviour:**
  1. `cam` = the 16 bytes at camera+0x80 (camera = mainView's pointer at
     0xF0). `colour` = 0xD0484848 if `dim`, else 0xFF484848.
  2. Write 0x17000000 (lighting off).
  3. For each quad `i` < `quadCount` (signed): `Surface_DrawQuad(quad
     orientation, colour, origin.x + quad.x, origin.y, origin.z + quad.z,
     quad.length)`.
  4. Write 0x17000001; `Gu_PatchDivision(4, 4)`.
  5. For each piece `j` < the list count (signed) whose type is not −1:
     `Surface_DrawPiece(piece, cam, types[type].flags, 0, j = first, j =
     last, origin.x, origin.y, origin.z, −100000.0, 100000.0)`.

### Surface_DrawInRect (origin, pieces, types, quads, quadCount, rectA, rectB, colour)

Original: func_08976E50

- **Inputs:** `rectA`, `rectB`: two (x, z) f32 pairs; `colour`: u32.
- **Behaviour:** **[exact]**
  1. `cam` as in `Surface_DrawAll`. Write 0x17000000.
  2. For each quad (signed count): `x0` = origin.x + quad.x, `z0` =
     origin.z + quad.z; if orientation is 1: `x1` = `x0` + 12, `z1` = `z0`
     + `length`; else `x1` = `x0` + `length`, `z1` = `z0` + 12. Draw it
     (`Surface_DrawQuad(orientation, colour, x0, origin.y, z0, length)`)
     only if not (`rectA.x` < `x0`), not (`rectA.z` < `z0`), `rectB.x` ≤
     `x1` and `rectB.z` ≤ `z1`.
  3. `Gu_PatchDivision(4, 4)`.
  4. For each piece `j` with type not −1: `f` = its type's flags; `px` =
     origin.x + (s32 0x38 as float) × 4; `pz` = origin.z + (s32 0x3C as
     float) × 4. If `f` bit 0: skip unless not (`rectA.z` < `pz`) and
     `rectB.z` ≤ `pz` + 12. Otherwise: skip unless not (`rectA.x` <
     `px`) and `rectB.x` ≤ `px` − 12. Then `Surface_DrawPiece(piece, cam,
     f, colour, j = first, j = last, origin.x, origin.y, origin.z, …)`
     (the two unused inputs get rectB and rectA coordinates).
  5. Write 0x17000000.

## Quirks

- **Q-1300 (`RayMesh_HitDirect`).** Steps through the triangle index list
  8 bytes per triangle while `RayMesh_Hit` steps 6 bytes over the same
  kind of shape. With 6-byte data, triangles after the first are read
  misaligned and the loop reads past the end of the list (by 2 bytes per
  triangle). The engine reproduces the 8-byte stride (and must make the
  out-of-range reads safe).
- **Q-1301 (ray hit records).** The handlers fill the record
  inconsistently: the mesh stores the ray parameter at 0x40 and a
  shape-space point at 0x30; the pyramid base stores a world point at
  0x10 and no normal; the pyramid sides a shape-space point and normal at
  0x30/0x20; spheres, grid meshes and walls a world point at 0x10 and a
  normal at 0x00. Callers see exactly this.
- **Q-1302 (`RayPyramid_Test`).** Computes `end − start` twice, so the
  plane tests compare a value with its own absolute value plus a margin;
  the axis tests project only the start point.
- **Q-1303 (`RaySphere_Hit`).** The distance at 0x40 uses the unclamped
  entry parameter, negative when the ray starts inside the sphere, while
  the hit point uses the clamped one.
- **Q-1304 (`RayGrid_CellTriangles`).** The normal is computed from the
  last triangle tested in the cell, not from the nearest one that was hit.
- **Q-1305 (`RayGrid_Walk`).** Sub-cell indices are compared with the
  level-0 end cell index; a match stops the sub-level walk early.
- **Q-1306 (`RayGrid_Hit`).** When the ray starts outside the mesh's box,
  the start is moved to the box hit point without checking whether the
  box was hit; on a miss the point is whatever the record held (unknown
  stack contents).
- **Q-1307 (`DynBody_Integrate`).** A driven body's velocity is set to
  (previous position − current position) / dt: the opposite of its real
  velocity.
- **Q-1308 (`SphereSphere_Contact`).** For spheres that do not move
  relative to each other, the contact point and normal come from a stack
  vector that the function never writes; its value is left over from
  earlier calls.
- **Q-1309 (`Grid_GetTriangle`).** The shade is the sum of the three
  vertex values (clamped to 255), not their average.
- **Q-1310 (`Grid_DebugDrawAt`).** After drawing a leaf cell's triangles,
  the loop continues with the same cell, so they are drawn once per
  remaining level (up to three times).
- **Q-1311 (`Grid_HeightAt`).** No range check of the cell coordinates:
  a point outside the grid reads cell words outside the table. When no
  triangle of a leaf cell contains the point, the same search is repeated
  for the remaining levels before giving up.
- **Q-1312 (`Grid_HeightAt`).** In the cell search, the shade is stored
  without the 255 clamp (the clamped value is computed and dropped), and
  the material left in `materialOut` is that of the last triangle
  containing the point, not of the chosen one.

## Open questions

- Functions outside this page, named provisionally: `Triangle_RayHit`
  (ray against one triangle; writes only the ray parameter),
  `RayBox_Hit` (the box ray handler's hit method), `SegmentsXZ_Cross`
  (segment against a wall edge), `ContactPool_Add`, `Sap_Update`,
  `Body_Init` (base constructor of bodies), `Body_ResetLinks`,
  `Water_Update`, `DebugTri_Clear`, `DebugTri_Add`.
- Q-1300: which stride does the real triangle-mesh data use? If it is 8
  bytes, `RayMesh_Hit` is the one that misreads. Check with a mesh shape
  from the game data.
- Q-1308: the leftover stack vector cannot be predicted; the engine needs
  a decision (for example a zero vector) and a test on the original of
  two resting spheres touching.
- `Wall_GetBounds` copies 0x20 to the minimum and 0x10 to the maximum;
  whether the wall constructor stores them that way round is not
  checked.
- `Surface_DrawInRect` draws a quad only when it contains the rectangle
  (by the comparisons as read); it may be the intended "visible window"
  test with the rectangle corners named the other way.
- What the surface pieces are in the game (water, ground decals?): the
  drawing code alone does not say. The callers (on the following page)
  and the textures in `surfaceTextures` should tell.
- The meaning of the body fields 0x38, 0x150, 0x160, 0x178, 0x17C and of
  the shape method 0x40 is unknown.

## Derived from

The functions named on each entry; the method tables of the body, static
object, sphere, grid mesh, wall and handler classes in the data section;
the initial values of the globals listed above. Nothing was tested on the
running game yet.
