# Contact solving, mesh trees, pair sets, cameras and world streaming

This page covers one contiguous stretch of the original, which holds
several groups of functions:

1. **Collision leftovers** (continues [collision-pairs.md](collision-pairs.md)
   and [collision.md](collision.md)): the save method shared by trigger
   bodies, the **shape trigger** body class (a kind-3 body that uses a
   shape), the **group matrix** helpers and the **pair set** (the hash set
   of overlapping body pairs used by the broadphase).
2. **Mesh tree shape** (shape type 7): a collision shape holding a binary
   tree of axis-split boxes whose leaves are triangle meshes, with its
   classes (tree, inner node, leaf), and its ray handler.
3. **Contact solving**: `Contact_Process`, run on every joint (contact)
   of the world each step, and the two impulse solvers it uses (body
   against a static body, body against a body).
4. **Ray handlers** for boxes (type 2) and compound shapes (type 10).
5. **Keyed tracks**: small containers of keyed data loaded from files
   (point tracks, animation sets, a sorted key table).
6. **Camera placement**: look-at and set-from-matrix for a camera record.
7. **World streaming**: loading the common part and the streamed sections
   of a level into two buffer slots, and the per-frame passes over them.

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

All matrices are row-major and act on row vectors; row 3 is the
translation (see [math.md](math.md)). "Vector" means 4 × f32, 16-byte
aligned. The vector helpers (`Vec_Add`, `Vec_Sub`, `Vec_Scale`,
`Vec_Cross`, `Vec_Dot`, `Vec_Normalize`, `Vec_Length`, `Vec4_Abs`,
`Vec_Lerp`, `Mat_RotateVec`, `Mat_TransformVec4`, `Mat_InverseRigid`) and
`Matrix_Multiply` ([audio-draw.md](audio-draw.md)) are used with their
exact arithmetic, including the unrelated `w` that `Vec_Add`, `Vec_Sub`
and `Vec_Normalize` leave (quirk Q-900). Every float operation is single
precision.

### Method tables

As on [shapes.md](shapes.md): a method table has an 8-byte header, then
8 bytes per method (an s16 "this" adjustment, always 0 here, and the
function at entry + 4). "Method 0xNN" means the entry at table offset
0xNN (slot `n` of [collision-pairs.md](collision-pairs.md) is method
0x08 + 8·`n`). Shapes, tree nodes and handlers keep their table at byte
0; bodies at byte 0x4C.

Body methods used on this page (all body classes):

| Method | Meaning |
|--------|---------|
| 0x38 | world bounds (shape, matrix, minOut, maxOut) — *shape* method |
| 0x78 | set position (body, position vector) |
| 0x90 | get position (body, out vector): writes x, y, z only |
| 0x98 | inverse mass (body) → f32 (0.0 for static bodies) |

Shape methods used: 0x08 destroy (flags), 0x10 relocate (base), 0x18
saved size → u32, 0x20 save (dest, base) → end, 0x28 "is a leaf" → u32
(tree nodes only), 0x30 debug draw (matrix, colour), 0x38 world bounds
(matrix, minOut, maxOut).

### Body fields used (see [collision.md](collision.md), [shapes.md](shapes.md))

| Offset | Type | Meaning |
|--------|------|---------|
| 0x0C | ptr | shape |
| 0x38 | s32 | collision group |
| 0x3C | s32 | id |
| 0x43 | u8 | shapeNotOwned |
| 0x44 | s32 | kind: 1 dynamic, 2 static, 3 trigger, 4 posed object |
| 0x50 | matrix | dynamic body: inverse inertia in body space |
| 0x90 | matrix | dynamic body: world matrix |
| 0xD0 | matrix | dynamic body: inverse world matrix |
| 0x110 | vector | dynamic body: linear velocity |
| 0x120 | vector | dynamic body: angular velocity |
| 0x168 | u8 | dynamic body: active |
| 0x169 | u8 | dynamic body: driven (position set from outside) |
| 0x178 | function or none | **contact report hook**: called by the solvers as hook(id, velocity, angularVelocity, otherId, normal); its result is ignored |
| 0x17C | function or none | **contact filter hook**: called by `Contact_Process` as hook(id, group, otherGroup, address of the contact normal) → u32; 0 means "ignore this contact" |

(0x178 and 0x17C are the values set by `Body_SetValue178` /
`Body_SetValue17C` in [physics.md](physics.md).)

### Joint (0x20 bytes) and contact record (0x20 bytes)

The joint is the record of [collision-pairs.md](collision-pairs.md)
("Joint"): 0x00–0x08 push-out vector x, y, z; 0x0C f32 (set to 0.0 by
`Joint_Set`, then to the impulse by the solvers); 0x10 body A; 0x14 body
B; 0x18 address of the first contact record; 0x1C contact count. The
solvers use **only the first contact record**.

Contact record (see [shapes.md](shapes.md)): 0x00 contact point
(x, y, z), 0x0C f32 friction (product of the two shapes'), 0x10 contact
normal (x, y, z), 0x1C f32 restitution (product).

### Shape trigger (kind-3 body, 0xF0 bytes)

A trigger body whose volume is a shape (the other kind-3 body is the
axis-aligned box of [collision-pairs.md](collision-pairs.md)).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00–0x4C | | body base part |
| 0x60 | matrix | the shape's world matrix |
| 0xA0 | matrix | its inverse |
| 0xE0–0xEF | | not used on this page |

Class (`shapeTriggerClass`): method 0x08 outside this page, 0x10
`Body_RelocateShape`, 0x18 `Return_0x60_001`, 0x20 `Trigger_SaveTo`, 0x28
`Empty_290`, 0x30 `Empty_289`, 0x38 `Empty_280`, 0x40 `Empty_281`, 0x48
`ShapeTrigger_GetBounds`, 0x50 `ShapeTrigger_DebugDraw`, 0x58
`ShapeTrigger_Clone`, 0x60 `Empty_283`, 0x78 `Empty_285`, 0x98
`ReturnFloatZero_027`, 0xA0–0xB8 the base methods (`Body_ProbeGround`,
`Body_SegmentHitsBounds`, `Body_SegmentTerrain`, `Body_GetBounds`); the
others (getting and setting the matrices at 0x60 and 0xA0) are outside
this page. `Trigger_SaveTo` is also method 0x20 of the box trigger class.

### Group matrix

32 × u32 (0x80 bytes). Groups are numbered 1–32. Groups `a` and `b` may
collide when bit (`b` − 1) of word (`a` − 1) is set. Shift amounts use the
low 5 bits only (so group 33 behaves as group 1, and group 0 as group 32).

### Pair set (0x14 bytes)

A hash set of unordered body pairs with a fixed capacity.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | buckets: `capacity` × s32, the index of the first entry of the bucket's chain, −1 when empty |
| 0x04 | ptr | entries: `capacity` × 12 bytes (below) |
| 0x08 | u32 | count: entries in use |
| 0x0C | u32 | capacity |
| 0x10 | u32 | peak count (see `PairSet_Add`) |

Entry (12 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s16 | next entry in the chain, −1 for none |
| 0x02 | s16 | previous entry in the chain, −1 for the first |
| 0x04 | ptr | first body (the lower address); 0 = entry free |
| 0x08 | ptr | second body (the higher address) |

A **pair record** given to the set is 12 bytes: 0x00 not used, 0x04 one
body, 0x08 the other.

**Bucket of a pair.** With `a` the lower and `b` the higher body address
(u32): bucket = ((`a` >> 4) × (`a` >> 4) + (`b` >> 4)) mod capacity, all
u32 with wrap-around (low 32 bits of the product), unsigned remainder.
The bucket only decides chain membership; what any function on this page
returns does not depend on it (entries are always taken at the lowest
free index), so an engine with 64-bit addresses may hash body identities
any way it likes.

### Mesh tree shape (type 7, header 0x40 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | method table (`meshTreeClass`) |
| 0x04 | u16 | type (7) |
| 0x06 | u16 | cleared by the destructor |
| 0x08, 0x0C | f32 | surface values (friction, restitution) |
| 0x10 | vector | `lo`: the minimum corner of the root box (shape space) |
| 0x20 | vector | `hi`: the maximum corner |
| 0x30 | ptr | the root node (a file offset before relocation) |
| 0x34–0x3F | | copied when saving, otherwise unused |

`meshTreeClass`: 0x08 `MeshTree_Destroy`, 0x10 `MeshTree_Relocate`, 0x18
`MeshTree_SavedSize`, 0x20 `MeshTree_Save`, 0x28 `ReturnZero_103`, 0x30
`MeshTree_DebugDraw`, 0x38 `MeshTree_GetBounds`, 0x40 `Empty_276`, 0x48
`ReturnFloatZero_025`, 0x50 a function outside this page, 0x58
`Empty_277`, 0x60 `ReturnZero_104`, 0x68 `MeshTree_GetRadius`.

The destructors switch in, in turn, the **shape base class** (method 0x20
`Shape_CopyTo`, 0x68 `ReturnFloatZero_026`) and the **root class** (0x08
a destructor outside this page, 0x10 `Empty_274`, 0x18 `ReturnZero_101`,
0x20 `ReturnZero_102`, 0x28 `ReturnZero_103`, 0x30 `Empty_275`).

#### Tree node, inner (0x10 bytes, `meshNodeClass`)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | method table. In saved data: 0 (marks an inner node) |
| 0x04 | ptr | left child (lower half), or 0 |
| 0x08 | ptr | right child (upper half), or 0 |
| 0x0C | u32 | split axis: 1 = x, 2 = y, 3 = z. The node's box is split in two halves at its middle along that axis |

`meshNodeClass` (6 methods): 0x08 `MeshNode_Destroy`, 0x10
`MeshNode_Relocate`, 0x18 `MeshNode_SavedSize`, 0x20 `MeshNode_Save`,
0x28 `ReturnZero_103` (not a leaf), 0x30 `MeshNode_DebugDraw`.

A node's box is not stored: the root's box is the shape's (`lo`, `hi`)
and every child's box is the parent's half.

#### Tree leaf: triangle mesh (header 0x40 bytes, `meshLeafClass`)

The triangle mesh of [shapes.md](shapes.md) ("triangle mesh"), as stored
in a tree.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | method table. In saved data: 1 (marks a leaf; any non-zero value does) |
| 0x10 | vector | a corner `P` (see `MeshLeaf_GetBounds`) |
| 0x20 | vector | a corner `Q` |
| 0x30 | ptr | vertices: 3 × f32 each (12 bytes) |
| 0x34 | u32 | vertex count |
| 0x38 | ptr | triangles: 8 bytes each: three u16 vertex indices, then a u16 material |
| 0x3C | u32 | triangle count |

`meshLeafClass`: 0x08 `MeshLeaf_Destroy`, 0x10 `MeshLeaf_Relocate`, 0x18
`MeshLeaf_SavedSize`, 0x20 `MeshLeaf_Save`, 0x28 `ReturnOne_121` (a
leaf), 0x30 `Empty_127`, 0x38 `MeshLeaf_GetBounds`, 0x40 `Empty_276`,
0x48 `ReturnFloatZero_025`, 0x50 the same function as the tree's, 0x58
`Empty_277`, 0x60 `ReturnZero_104`, 0x68 `ReturnFloatZero_026`.

**Saved layout** (what `Save` writes, what `Relocate` expects): a tree is
the 0x40-byte header followed by its root node; an inner node is its 16
bytes followed by its left subtree, then its right subtree; a leaf is its
0x40-byte header, then the vertices padded to a multiple of 16 bytes,
then the triangles padded to a multiple of 16. Pointers hold offsets from
the start of the loaded block (`base`).

### Ray hit record and ray handlers

As on [shapes.md](shapes.md) ("Ray handlers", "Ray hit record"): a
handler has method 0x08 "test" (handler, shape, matrix, inverse, start,
end) → 0 or non-zero and method 0x10 "hit" (…, hit) → 0 or 1.
`Ray_ShapeDispatch` calls the test first and the hit only when it passed.

| Shape type | test | hit |
|------------|------|-----|
| 2 (box) | `RayBox_Test` | `RayBox_Hit` |
| 7 (mesh tree) | `MeshTree_RayTest` | `MeshTree_RayHit` |
| 10 (compound) | `ReturnOne_062` | `CompoundRay_Hit` |

Two globals pass the ray from the mesh tree's test to its hit:
`treeRayStart`, `treeRayEnd` (vectors).

Hit record fields written here: 0x20 normal (shape space), 0x30 point,
0x40 distance (or ray parameter, see each entry), 0x44 triangle number,
0x4C sub-part (child index, material, or mesh).

### Point track (0x20 bytes) and point track set

A point track holds `keyCount` keys; each key has a time and
`pointCount` vectors.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | times: `keyCount` × f32, increasing |
| 0x04 | ptr | points: vectors (16 bytes), key-major: point `p` of key `k` is number `k`·`pointCount` + `p` |
| 0x0C | u32 | pointCount |
| 0x10 | u32 | keyCount |

A **set** (point track set or animation set) is:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the elements, 0x20 bytes each (point tracks, or animations of [anim-audio.md](anim-audio.md) padded to 0x20 bytes) |
| 0x04 | u32 | element count |
| 0x08 | u8 | 1: the set and its parts were allocated (built in memory); 0: the set is a loaded file (set by the relocate functions) |
| 0x10 | | in a file: the elements start here |

### Key table

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | keys: 8 bytes each, f32 time first, increasing |
| 0x08 | u32 | key count (at least 1) |

### Camera record (fields used here)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | matrix | view matrix: the rigid inverse of the camera matrix |
| 0x40 | matrix | camera matrix: rows 0–2 right, up, forward; row 3 the eye position |
| 0x80 | 3 × f32 | eye position |
| 0x90 | 3 × f32 | target point |
| 0x9C | f32 | set to 1.0 by `Camera_SetMatrix` |

Globals `cameraEye` and `cameraEyeCopy` (vectors) receive the eye
position (with w) whenever a camera is placed; they are read by drawing
code elsewhere.

### World stream (at least 0x9F4 bytes)

A level's streamed world: a **common part** always loaded, and
**sections** loaded on request into one of two **slots** of a shared
buffer. All parts are read from one file in whole 2048-byte sectors.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s32 | section count |
| 0x04 | part (0x24 bytes) | the common part |
| 0x28 + 0x24·`i` | part | section `i` |
| 0x9AC + 4·`s` | ptr | slot `s` (0 or 1): the part being loaded / loaded |
| 0x9B4 | u32 | size of the shared buffer |
| 0x9B8 | ptr | the shared buffer |
| 0x9BC + 4·`s` | u32 | slot state: 0 idle, 1 loading, 3 loaded, 2 released |
| 0x9C4 + 4·`s` | u32 | slot value: the loaded section data's word 0x28 |
| 0x9CC + 4·`s` | s32 | slot's section number |
| 0x9EC | s32 | file slot of the open file ([files.md](files.md)) |
| 0x9F0 | u32 | first sector of the stream inside the file |

Part (0x24 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | byte offset of the part in the stream; rounded **up** to whole sectors when reading |
| 0x04 | u32 | size in bytes |
| 0x08 | u32 | offset of the part's data inside its loaded bytes |
| 0x0C | ptr | where its bytes are loaded |
| 0x10 | ptr | its data (loaded bytes + 0x08), 0 when not loaded |

The common part's data (stream + 0x14) holds at 0x1C a pointer to a list
of scene-node pointers and at 0x20 its length (s32). Section data holds
at 0x28 a "scene set" pointer (or 0) used by the frame passes.

Globals `streamSlotSize` (largest section size rounded up to sectors) and
`commonSize` (common part size rounded up) are written here; nothing on
this page reads them.

## Functions

### Trigger_SaveTo (trigger, dest, base) -> end

Original: func_08985D10

- **Description:** method 0x20 (save) of both trigger body classes.
- **Inputs:** `trigger`; `dest`, buffer; `base` (not used).
- **Output:** `dest` + 0x60.
- **Reads / changes:** writes 0x60 bytes at `dest`.
- **Behaviour:**
  1. Copy the first 0x60 bytes of `trigger` to `dest` (`Lib_MemCopy`).
  2. Call `Empty_118(dest)`.
  3. Return `dest` + 0x60. For a shape trigger the shape is not saved and
     its pointer is copied as an address **[quirk Q-1607]**.

### ShapeTrigger_Init (trigger, shape) -> trigger

Original: func_08985D58

- **Description:** constructs a shape trigger in place.
- **Inputs:** `trigger`, 0xF0 bytes; `shape`.
- **Output:** `trigger`.
- **Behaviour:**
  1. `Body_Init(trigger, 0)`: only the class and serial number are set;
     group, id, flags and links keep whatever the memory held.
  2. Set kind to 3, the class to `shapeTriggerClass`, the shape to
     `shape`. The matrices at 0x60 and 0xA0 are not set. Return `trigger`.

### ShapeTrigger_GetBounds (trigger, minOut, maxOut)

Original: func_08985DA8

- **Description:** method 0x48 of the shape trigger.
- **Behaviour:**
  1. Call the shape's method 0x38 with (shape, `trigger` + 0x60,
     `minOut`, `maxOut`).

### ShapeTrigger_DebugDraw (trigger)

Original: func_08985DE8

- **Behaviour:**
  1. Call the shape's method 0x30 with (shape, `trigger` + 0x60,
     0xFF808080).

### ShapeTrigger_Clone (trigger) -> copy

Original: func_08985E24

- **Description:** method 0x58: a new shape trigger sharing the shape.
- **Output:** the new trigger, or 0.
- **Behaviour:**
  1. `copy` = `Heap_Alloc(16, 0xF0)`. If not 0,
     `ShapeTrigger_Init(copy, trigger's shape)`.
  2. Set `copy`'s shapeNotOwned (0x43) to 1 and its group (0x38) to
     `trigger`'s group, **also when `copy` is 0** **[quirk Q-1601]**.
  3. Return `copy`. The matrices are not copied.

### GroupMatrix_Init (matrix) -> matrix

Original: func_08985E8C

- **Behaviour:**
  1. Set the 32 words to 0xFFFFFFFF (every pair may collide). Return
     `matrix`.

### GroupTable_Disable (matrix, a, b)

Original: func_08985EB4

- **Description:** forbids collisions between groups `a` and `b`.
- **Behaviour:** **[exact]**
  1. Clear bit (`b` − 1) of word (`a` − 1).
  2. Then clear bit (`a` − 1) of word (`b` − 1) (re-read after step 1).

### Groups_Allowed (matrix, a, b) -> 0 or 1

Original: func_08985EFC

- **Output:** 1 if bit (`b` − 1) of word (`a` − 1) is set, else 0.

### MeshTree_Destroy (tree, flags)

Original: func_08985F24

- **Inputs:** `tree` or 0; `flags`, bit 0 = free the memory.
- **Behaviour:**
  1. If `tree` is 0, do nothing.
  2. Set its class to `meshTreeClass`. If the root is not 0, call the
     root's method 0x08 with flags 3 (destroy and free).
  3. Set the class to the shape base class, clear 0x06, set the class to
     the root class.
  4. If `flags` bit 0: `Heap_Free` through a local copy of `tree`.

### MeshTree_Relocate (tree, base)

Original: func_08985FC8

- **Behaviour:**
  1. Add `base` to the root pointer, **without checking for 0**.
  2. If the root's first word is 0, set its class to `meshNodeClass`,
     otherwise to `meshLeafClass`.
  3. Call the root's method 0x10 with `base`.

### MeshTree_GetBounds (tree, matrix, minOut, maxOut)

Original: func_08986074

- **Description:** world bounding box of the tree's root box under a
  matrix.
- **Behaviour:** **[exact]**
  1. `h` = `Vec_Scale(Vec_Sub(hi, lo), 0.5)`.
  2. `c` = `Vec_Sub(h, hi)` (minus the box centre);
     `c` = `Mat_RotateVec(matrix, c)`.
  3. `a` = `Vec_Scale(matrix row 0, h.x)`, `b` = `Vec_Scale(row 1, h.y)`,
     `d` = `Vec_Scale(row 2, h.z)`; each replaced by `Vec4_Abs` of itself.
  4. `a` = `Vec_Add(a, b)`; `maxOut` = `Vec_Add(a, d)`.
  5. `minOut` = `Vec_Sub(row 3, maxOut)`; `maxOut` = `Vec_Add(row 3,
     maxOut)`; `maxOut` = `Vec_Sub(maxOut, c)`; `minOut` =
     `Vec_Sub(minOut, c)`.

### MeshTree_DebugDraw (tree, matrix, colour)

Original: func_089861E0

- **Behaviour:**
  1. Call the root's method 0x30 with (`matrix`, `colour`) (no check for
     a missing root).

### MeshTree_GetRadius (tree) -> f32

Original: func_08986210

- **Description:** method 0x68: radius of a sphere around the shape's
  origin containing the root box.
- **Behaviour:**
  1. For each of x, y, z: take |`lo`| if |`lo`| > |`hi`| on that axis,
     else |`hi`| (when equal, |`hi`|).
  2. Return `Vec_Length` of those three values.

### MeshTree_SavedSize (tree) -> u32

Original: func_089862C0

- **Output:** the root's method 0x18 result + 0x40.

### MeshTree_Save (tree, dest, base) -> end

Original: func_089862F4

- **Behaviour:**
  1. Copy the 0x40-byte header to `dest`.
  2. Set `dest`'s root to (`dest` + 0x40) − `base`.
  3. Return the root's method 0x20 with (`dest` + 0x40, `base`).

### MeshNode_Destroy (node, flags)

Original: func_08986368

- **Behaviour:**
  1. If `node` is 0, do nothing.
  2. Set the class to `meshNodeClass`. If the left child is not 0, call
     its method 0x08 with 3; then the same for the right child.
  3. Set the class to the root class. If `flags` bit 0: `Heap_Free`
     through a local copy of `node`.

### MeshNode_Relocate (node, base)

Original: func_08986430

- **Behaviour:**
  1. If the left child is not 0: add `base` to it; give it
     `meshNodeClass` if its first word is 0, else `meshLeafClass`; call
     its method 0x10 with `base`.
  2. The same for the right child.

### MeshNode_SavedSize (node) -> u32

Original: func_08986598

- **Output:** 0x10, plus the left child's method 0x18 result if there is
  a left child, plus the right child's if there is a right child.

### MeshNode_Save (node, dest, base) -> end

Original: func_08986614

- **Behaviour:**
  1. Copy the node's 16 bytes to `dest`; `p` = `dest` + 0x10.
  2. If there is a left child: `dest`'s left = `p` − `base`; `p` = the
     left child's method 0x20 with (`p`, `base`).
  3. If there is a right child: `dest`'s right = `p` − `base`; `p` = the
     right child's method 0x20 with (`p`, `base`).
  4. Set `dest`'s first word to 0 and return `p`.

### MeshNode_DebugDraw (node, matrix, colour)

Original: func_089866CC

- **Behaviour:**
  1. Call the left child's method 0x30 (`matrix`, `colour`) if there is
     one, then the right child's.

### StaticContact_Solve (joint)

Original: func_08986758

- **Description:** applies the collision impulse, friction and spin
  damping to a dynamic body (A) touching a static body (B), using the
  joint's first contact record.
- **Reads / changes:** A's velocity and angular velocity, joint 0x0C;
  calls A's contact report hook.
- **Behaviour:** **[exact]** `rec` = joint 0x18 (not checked for 0,
  [quirk Q-1608]).
  1. `pos` = A's method 0x90.
  2. `M` = `Matrix_Multiply(A 0x50, A 0xD0)`; set its row 3 (all four)
     and the w column of rows 0–2 to 0.0. `M` = `Matrix_Multiply(A 0x90,
     M)`; clear the same seven elements again.
  3. `im` = A's method 0x98. `v` = A's velocity, `w` = A's angular
     velocity (4 floats each). `n` = `rec` 0x10 (4 floats), `p` = `rec`
     0x00 (4 floats).
  4. `r` = `Vec_Sub(p, pos)`; `u` = `Vec_Add(Vec_Cross(w, r), v)`;
     `vn` = `Vec_Dot(n, u)`.
  5. If `vn` < 0.0:
     1. `num` = −((`rec` 0x1C + 1.0) × `vn`).
     2. `t` = `Vec_Cross(r, n)`; `t` = `Mat_RotateVec(M, t)`; `t` =
        `Vec_Cross(t, r)`; `j` = `num` / (`Vec_Dot(t, n)` + `im`).
     3. `J` = `Vec_Scale(n, j)`. `v` = `Vec_Add(v, Vec_Scale(J, im))`.
        `w` = `Vec_Add(w, Mat_RotateVec(M, Vec_Cross(r, J)))`.
     4. Joint 0x0C = `j`.
     5. `mu` = `rec` 0x0C. `T` = `Vec_Sub(v, Vec_Scale(n, Vec_Dot(v,
        n)))`; `T` = `Vec_Scale(T, mu)`; `v` = `Vec_Sub(v, T)`.
     6. `w` = `Vec_Sub(w, Vec_Scale(n, mu × Vec_Dot(w, n)))`.
  6. If A's contact report hook is set, call it with (A's id, `v`, `w`,
     B's id, `n`).
  7. Store `v` and `w` (4 floats each) back into A (also when step 5 was
     skipped).

### Joint_Set (joint, a, b, vector, extra1, extra2)

Original: func_08986B98

- **Behaviour:**
  1. Joint 0x10 = `a`, 0x14 = `b`; 0x00–0x08 = `vector` x, y, z; 0x0C =
     0.0; 0x18 = `extra1`; 0x1C = `extra2`.

### BodyContact_Solve (joint)

Original: func_08986BCC

- **Description:** the collision impulse between two dynamic bodies A and
  B, from the joint's first contact record.
- **Reads / changes:** both bodies' velocities and angular velocities,
  joint 0x0C; both contact report hooks.
- **Behaviour:** **[exact]** `rec` = joint 0x18.
  1. `posA` = A's method 0x90; `posB` = B's method 0x90.
  2. `MA` from A exactly as `M` in `StaticContact_Solve` step 2; then
     `MB` likewise from B.
  3. `imA` = A's method 0x98, then `imB` = B's method 0x98.
  4. `vA`, `wA`, `vB`, `wB` = the four velocity vectors (4 floats each);
     `n` = `rec` 0x10, `p` = `rec` 0x00.
  5. `rA` = `Vec_Sub(p, posA)`; `rB` = `Vec_Sub(p, posB)`;
     `uA` = `Vec_Add(Vec_Cross(wA, rA), vA)`; `uB` =
     `Vec_Add(Vec_Cross(wB, rB), vB)`; `vn` = `Vec_Dot(n, Vec_Sub(uA,
     uB))`.
  6. If `vn` < 0.0:
     1. `num` = `vn` × −1.25 **[quirk Q-1604]**.
     2. `kA` = `Vec_Dot(Vec_Cross(Mat_RotateVec(MA, Vec_Cross(rA, n)),
        rA), n)`; then `kB` likewise with `MB`, `rB`.
     3. `j` = `num` / ((`imA` + `imB`) + (`kA` + `kB`)); `J` =
        `Vec_Scale(n, j)`.
     4. `vA` = `Vec_Add(vA, Vec_Scale(J, imA))`; `vB` = `Vec_Sub(vB,
        Vec_Scale(J, imB))`; `wA` = `Vec_Add(wA, Mat_RotateVec(MA,
        Vec_Cross(rA, J)))`; `wB` = `Vec_Sub(wB, Mat_RotateVec(MB,
        Vec_Cross(rB, J)))`, in this order.
     5. Joint 0x0C = `j`. No friction is applied.
  7. If A's report hook is set: call it with (A's id, `vA`, `wA`, B's id,
     `n`). Then if B's is set: (B's id, `vB`, `wB`, A's id, `n`) (same
     `n`, not reversed).
  8. Store `vA`, `wA`, `vB`, `wB` back.

### Contact_Process (joint)

Original: func_08987224

- **Description:** resolves one joint of the world's joint list (called
  for every joint by `World_ProcessContacts`): separates the bodies and,
  for dynamic bodies, applies impulses.
- **Reads / changes:** the bodies' positions, velocities and active
  flags; the joint's body fields; may print a debug message.
- **Behaviour:** `A` = joint 0x10, `B` = joint 0x14, `vec` = the joint's
  vector. "Move X by `d`" means: `q` = X's method 0x90; `q` =
  `Vec_Add(q, d)` (or `Vec_Sub` when said); call X's method 0x78 with `q`.
  "Filter of X against Y" means: 1 if X's contact filter hook is unset,
  otherwise the hook's result for (X's id, X's group, Y's group, `rec` +
  0x10) where `rec` = joint 0x18.
  1. If A's kind or B's kind is 3, do nothing.
  2. If A's or B's kind is 4:
     - both 4: `qA` = A's position, `qB` = B's position (method 0x90,
       A first); `qA` = `qA` + `vec`·0.5; `qB` = `qB` − `vec`·0.5 (each
       half computed with `Vec_Scale` just before use); set A's, then
       B's position;
     - only A: move A by `vec`;
     - only B: move B by `vec` with `Vec_Sub`.
     Then stop.
  3. If A's kind is not 1: print "Physics - Unhandled interaction 2!!!!"
     (newline-terminated, through `Lib_Printf`) and stop.
  4. If B's kind is 1:
     - A driven (0x169 ≠ 0) and B not: if the filter of B against A is
       non-zero, move B by `vec` (added) **[quirk Q-1600]**;
     - A not driven and B driven: if the filter of A against B is
       non-zero, move A by `vec`;
     - otherwise: `BodyContact_Solve(joint)`; `imA` = A's method 0x98,
       `imB` = B's; `s` = 1.0 / (`imA` + `imB`); `wA` = `imA` × `s`, `wB`
       = `imB` × `s`; `qA` = A's position, `qB` = B's position; `qA` =
       `qA` + `vec`·`wA`; `qB` = `qB` − `vec`·`wB`; set A's then B's
       position; set both bodies' active flag (0x168) to 1.
     Stop.
  5. If B's kind is 2: if the filter of A against B is non-zero:
     `StaticContact_Solve(joint)`, then move A by `vec`. Otherwise set
     joint 0x10 and 0x14 to 0. Stop.
  6. Otherwise print "Physics - Unhandled interaction 1!!!!".

### MeshLeaf_Destroy (leaf, flags)

Original: func_089877F8

- **Behaviour:**
  1. If `leaf` is 0, do nothing.
  2. Set the class to `meshLeafClass`. `Heap_Free(address of the vertex
     pointer)`, then `Heap_Free(address of the triangle pointer)`.
  3. Set the class to the shape base class, clear 0x06, set the root
     class. If `flags` bit 0: `Heap_Free` through a local copy of `leaf`.

### MeshLeaf_Relocate (leaf, base)

Original: func_08987884

- **Behaviour:**
  1. Add `base` to the vertex pointer and to the triangle pointer (no
     check for 0).

### MeshLeaf_GetBounds (leaf, matrix, minOut, maxOut)

Original: func_089878A0

- **Behaviour:** **[exact]**
  1. `minOut` x, y, z = `Q` x, y, z + `matrix` row 3 x, y, z.
  2. `maxOut` x, y, z = `P` x, y, z + row 3 x, y, z. The rotation is
     ignored and w is not written **[quirk Q-1612]**.

### MeshLeaf_TriangleNormal (leaf, triangle, out)

Original: func_0898790C

- **Behaviour:** **[exact]**
  1. Read the three vertex indices of triangle `triangle` (u32). Build
     `v0`, `v1`, `v2` from the 12-byte vertices (w not set).
  2. `out` = `Vec_Normalize(Vec_Cross(Vec_Sub(v1, v0), Vec_Sub(v2,
     v0)))`.

### MeshLeaf_TriangleMaterial (leaf, triangle) -> u16

Original: func_08987A88

- **Output:** the triangle's fourth u16 (material), zero-extended.

### MeshLeaf_SavedSize (leaf) -> u32

Original: func_08987AA4

- **Behaviour:** **[exact]**
  1. `s` = 12 × vertex count + 0x40; round up to a multiple of 16 (if the
     low 4 bits are not 0, clear them and add 16).
  2. `s` = `s` + 8 × triangle count; round up the same way; return `s`.

### MeshLeaf_Save (leaf, dest, base) -> end

Original: func_08987AF4

- **Behaviour:**
  1. Copy the 0x40-byte header to `dest`. `p` = `dest` + 0x40; `dest`'s
     vertex pointer = `p` − `base`.
  2. Copy 12 × vertex count bytes of vertices to `p`; `p` = `p` + that
     size rounded up to 16 (padding bytes not written). `dest`'s triangle
     pointer = `p` − `base`.
  3. Copy 8 × triangle count bytes of triangles to `p`; `p` = `p` + that
     size rounded up to 16.
  4. Set `dest`'s first word to 1 and return `p`.

### PairSet_FindFree (set) -> index

Original: func_08987BD4

- **Output:** s32: the lowest entry index whose first body is 0, or −1.

### PairSet_Construct (set, capacity) -> set

Original: func_08987C34

- **Behaviour:**
  1. count = 0, capacity = `capacity`, peak = 0.
  2. entries = `Mem_Alloc(12 × capacity)`; then buckets =
     `Mem_Alloc(4 × capacity)` (not checked).
  3. For every `i` below capacity: bucket `i` = −1; entry `i`: next = −1,
     previous = −1, both bodies 0. Return `set`.

### PairSet_Destroy (set, flags)

Original: func_08987CF8

- **Behaviour:**
  1. If `set` is 0, do nothing.
  2. `Heap_Free(address of buckets)`, `Heap_Free(address of entries)`.
  3. If `flags` bit 0: `Heap_Free` through a local copy of `set`.

### PairSet_Add (set, pair)

Original: func_08987D50

- **Description:** inserts a pair if it is not already in the set.
- **Inputs:** `pair`, a pair record; **it is modified** (see step 3).
- **Behaviour:** **[exact]**
  1. If peak < count (unsigned), peak = count (before adding, [quirk
     Q-1611]).
  2. If count ≥ capacity (unsigned), return.
  3. If `pair` 0x08 < `pair` 0x04 (unsigned), swap the two words in the
     record. Let `a` = `pair` 0x04, `b` = `pair` 0x08 (read again).
  4. `h` = the bucket of (`a`, `b`). If bucket `h` is −1: `i` =
     `PairSet_FindFree`; bucket `h` = `i`; `prev` = −1.
  5. Otherwise walk the chain from bucket `h`: if an entry has bodies
     (`a`, `b`), return. Stop at the entry whose next is −1; `i` =
     `PairSet_FindFree`; that last entry's next = `i` (as s16); `prev` =
     the last entry's index.
  6. Copy the 12 bytes of `pair` into entry `i`, then set its next to −1
     and its previous to `prev`. Add 1 to count.

### PairSet_Remove (set, pair)

Original: func_08987F0C

- **Inputs:** `pair`, a pair record (modified as in `PairSet_Add` step 3);
  may be an entry of the set itself.
- **Behaviour:** **[exact]**
  1. Order the record as in `PairSet_Add` step 3; `h` = its bucket.
  2. `i` = bucket `h`; while `i` ≥ 0: `next` = entry `i`'s next (s16).
     If entry `i`'s bodies equal the record's (0x04 and 0x08, read from
     the record on each comparison):
     1. `prev` = entry `i`'s previous. If `prev` ≥ 0, entry `prev`'s next
        = `next`; otherwise bucket `h` = `next` (sign-extended).
     2. If `next` ≥ 0, entry `next`'s previous = `prev`.
     3. Entry `i`: bodies 0 and 0, next −1, previous −1. Subtract 1 from
        count. Return.
     Otherwise `i` = `next`.

### PairSet_GetNth (set, n) -> entry

Original: func_08988084

- **Output:** the address of the `n`-th used entry (counting from 0 in
  index order), or 0.

### PairSet_RemoveObject (set, body)

Original: func_089880EC

- **Behaviour:**
  1. For each entry index `i` below capacity (re-read each pass): if the
     entry's first body is not 0 and either body is `body`, call
     `PairSet_Remove(set, the entry itself)`.

### RayBox_Test (handler, box, matrix, inverse, start, end) -> 0 or 1

Original: func_08988170

- **Behaviour:**
  1. `S` = `Mat_TransformVec4(inverse, (start x, y, z, 1.0))`; `E`
     likewise from `end`.
  2. Return `Box_SegmentOverlaps(copy of the box's half extents (0x10,
     4 floats), S, E)`.

### RayBox_Hit (handler, box, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08988258

- **Description:** where a segment enters a box, in box space.
- **Behaviour:** **[exact]** `e` = half extents (box 0x10); `S`, `E` as
  in `RayBox_Test`; `D` = `Vec_Sub(E, S)`; `found` = 0. "Face test on
  axis k with sign σ" means: `t` = (σ·`e`k − `S`k) / `D`k (computed as
  (−`e`k − `S`k) / `D`k or (`e`k − `S`k) / `D`k); if `t` < 0.0 the test
  fails; otherwise `T` = `Vec_Scale(D, t)`, `P` = `Vec_Add(S, T)`, and
  `found` = (|`P` on the first other axis| < its extent and |`P` on the
  second other axis| < its extent) (strict); the normal is σ on axis k.
  1. x: if `D`x > 0.0001, face test x with σ = −1 (others y, z); else if
     `D`x < −0.0001, σ = +1.
  2. If not found, z: the same with `D`z (others x, y).
  3. If not found, y: the same with `D`y (others x, z).
  4. A failed or unfound test leaves the previous candidate's values; only
     `found` matters. If not `found`, return 0.
  5. `hit` 0x40 = `Vec_Length(T)`; `hit` 0x30 = (`P` x, y, z, 1.0); `hit`
     0x20 = (normal x, y, z, 1.0). Return 1.
  6. The segment end is not a limit **[quirk Q-1602]**.

### CompoundRay_Hit (handler, compound, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_08988834

- **Description:** nearest hit among a compound shape's children.
- **Behaviour:** **[exact]**
  1. Copy `start` and `end` (4 floats each). `best` = 100000.0; `found`
     = 0. `matrix` and `inverse` are not used.
  2. For `i` from 0 while `i` < child count (re-read each pass):
     `r` = `Ray_ShapeDispatch(child i, transform i, inverse i, start copy,
     end copy, local hit)`. If `r` ≠ 0: `found` = 1 **[quirk Q-1603]**;
     if local hit 0x40 < `best`: `best` = it, keep local hit 0x20–0x2F
     (4 floats) and 0x30–0x38 (3 floats), `bestIndex` = `i`.
  3. If `found`: `hit` 0x40 = `best`; `hit` 0x30–0x38 = the kept point,
     0x3C = 1.0; `hit` 0x20–0x2C = the kept normal; `hit` 0x4C =
     `bestIndex`.
  4. Return `found`.

### MeshTree_RayWalk (handler, node, lo, hi, start, end, hit) -> 0 or 1

Original: func_08988A30

- **Description:** walks the tree front to back along the split axes and
  returns the first leaf hit.
- **Inputs:** `node` with box (`lo`, `hi`); `start`, `end` in tree space;
  `handler` only passed on.
- **Behaviour:** **[exact]**
  1. If the node's method 0x28 returns non-zero (a leaf): return
     `Coll_SegmentVsMesh(node, 0, 0, start, end, hit)`.
  2. `h` = `Vec_Scale(Vec_Sub(hi, lo), 0.5)`. Left box = (`lo`, `hi`'),
     right box = (`lo`', `hi`) where, on the split axis `k` (1–3 → x–z),
     `m` = (`lo`k + `hi`k) × 0.5, `h`k is halved again (× 0.5), `hi`'k =
     `lo`'k = `m` (other components as `hi` / `lo`). `rev` = (`start`k >
     `end`k). For any other axis value nothing is split and `rev` counts
     as true **[quirk Q-1610]**.
  3. `cL` = `Vec_Add(lo, h)`; `SL` = `Vec_Sub(start, cL)`, `EL` =
     `Vec_Sub(end, cL)`. `cR` = `Vec_Add(lo', h)`; `SR`, `ER` likewise.
  4. "Try child X" means: if X is not 0 and `Box_SegmentOverlaps(h, SX,
     EX)` is non-zero, call `MeshTree_RayWalk(handler, X, X's box, copy of
     start, copy of end, local hit)`; if that returns non-zero, copy all
     0x50 bytes of the local hit to `hit` **[quirk Q-1605]** and return 1.
  5. If not `rev`: try left, then right; else right, then left. Return
     0 if neither hit.

### MeshTree_RayTest (handler, tree, matrix, inverse, start, end) -> 0 or 1

Original: func_089890DC

- **Behaviour:** **[exact]**
  1. `S` = `Mat_TransformVec4(inverse, (start xyz, 1.0))`, `E` likewise;
     store them (4 floats) in `treeRayStart`, `treeRayEnd`.
  2. `h` = `Vec_Scale(Vec_Sub(hi, lo), 0.5)`; `c` = `Vec_Sub(h, hi)`;
     `S` = `Vec_Add(S, c)`; `E` = `Vec_Add(E, c)`.
  3. Return `Box_SegmentOverlaps(h, S, E)`.

### MeshTree_RayHit (handler, tree, matrix, inverse, start, end, hit) -> 0 or 1

Original: func_089892D0

- **Behaviour:** **[exact]**
  1. If the root is 0, return 0.
  2. `r` = `MeshTree_RayWalk(handler, root, copy of lo, copy of hi,
     treeRayStart, treeRayEnd, local hit)`. If 0, return 0.
  3. `V` = `Vec_Scale(Vec_Sub(end, start), local hit 0x40)` (world-space
     direction); `hit` 0x30 = `Vec_Add(treeRayStart, V)`; `hit` 0x3C =
     1.0; `hit` 0x40 = `Vec_Length(V)` **[quirk Q-1606]**.
  4. `MeshLeaf_TriangleNormal(local hit 0x4C, local hit 0x44, hit +
     0x20)`; `hit` 0x2C = 1.0; `hit` 0x4C =
     `MeshLeaf_TriangleMaterial(local hit 0x4C, local hit 0x44)`. Return 1.

### PointTrack_Free (track)

Original: func_08989440

- **Behaviour:** `Heap_Free(address of times)`, then `Heap_Free(address
  of points)`.

### PointTrack_FindKey (track, time, keyOut, fractionOut)

Original: func_0898946C

- **Inputs:** `time`, f32; `keyOut` (u32), `fractionOut` (f32).
- **Behaviour:** **[exact]**
  1. If `time` ≤ times[0]: `keyOut` = 0, `fractionOut` = 0.0.
  2. Else if not (`time` < times[keyCount − 1]): `keyOut` = keyCount − 1,
     `fractionOut` = 0.0.
  3. Else find the first `i` (from 0) with not (times[`i`] ≤ `time`):
     `keyOut` = `i` − 1; `fractionOut` = (`time` − times[`i`−1]) /
     (times[`i`] − times[`i`−1]).

### PointTrack_Sample (track, point, key, out, fraction)

Original: func_08989538

- **Behaviour:**
  1. `a` = point number `key`·pointCount + `point` (4 floats copied).
  2. If `fraction` ≤ 0.0: `out` = `a` (4 floats).
  3. Otherwise `b` = point number (`key` + 1)·pointCount + `point`;
     `Vec_Lerp(out, a, b, fraction)`.

### PointTrack_Relocate (track, base)

Original: func_08989648

- **Behaviour:** add `base` to times if not 0 and to points if not 0.

### PointTrackSet_Free (set)

Original: func_08989674

- **Behaviour:**
  1. For each element (count re-read): `PointTrack_Free`.
  2. `Heap_Free(set)` (the set's first word is the reference: frees the
     element array and clears it).

### PointTrackSet_Relocate (set)

Original: func_089896E0

- **Behaviour:**
  1. Elements = `set` + 0x10.
  2. For each element (count re-read): `PointTrack_Relocate(element,
     set)`.
  3. Set byte 0x08 to 0.

### PointTrackSet_Get (set, index) -> track

Original: func_08989754

- **Output:** elements + 0x20 × `index` (no check).

### AnimSet_Free (set)

Original: func_08989764

- **Behaviour:** as `PointTrackSet_Free` with `Anim_Free` per element.

### AnimSet_Relocate (set)

Original: func_089897D0

- **Behaviour:** as `PointTrackSet_Relocate` with `Anim_Relocate(element,
  set)`.

### AnimSet_Get (set, index) -> animation

Original: func_08989844

- **Output:** elements + 0x20 × `index`.

### KeyTable_Find (table, time) -> index

Original: func_08989854

- **Description:** binary search for the key at or before `time`.
- **Behaviour:** **[exact]** `n` = key count.
  1. If not (`time` < key[`n`−1].time), return `n` − 1.
  2. If `time` ≤ key[0].time, return 0.
  3. `lo` = 0, `hi` = `n`. While `hi` − `lo` ≥ 2 (unsigned): `m` = (`lo`
     + `hi`) >> 1 (u32); if `time` < key[`m`].time: `hi` = `m`; else if
     `time` ≤ key[`m`].time (equal): `lo` = `m`, `hi` = `m` + 1; else
     `lo` = `m`. Return `lo`.

### Camera_LookAtDefault (camera)

Original: func_08989940

- **Behaviour:** `Camera_LookAt(camera, (0, 0, 0), (0, 0, 1), (0, 1, 0))`
  (w components unspecified).

### Camera_LookAt (camera, eye, target, up)

Original: func_0898999C

- **Behaviour:** **[exact]**
  1. `f` = `Vec_Normalize(Vec_Sub(target, eye))`.
  2. `r` = `Vec_Normalize(Vec_Cross(up, f))`; `u` = `Vec_Cross(f, r)`.
  3. Camera matrix (0x40): row 0 = (`r`, 0.0), row 1 = (`u`, 0.0), row 2
     = (`f`, 0.0), row 3 = (`eye` x, y, z, 1.0).
  4. 0x80 = `eye` x, y, z; 0x90 = `target` x, y, z (0x8C, 0x9C
     untouched).
  5. View matrix (0x00) = `Mat_InverseRigid(camera matrix)`.
  6. `cameraEye` = camera matrix row 3 (4 floats); `cameraEyeCopy` = the
     same.
  7. `L` = a copy of the view matrix with row 3 x, y, z set to 0.0;
     `Render_SetViewMatrix?(L)`.

### Camera_SetMatrix (camera, matrix)

Original: func_08989C48

- **Behaviour:** **[exact]**
  1. Camera matrix = `matrix` (16 floats); 0x80 = `matrix` row 3 x, y, z.
  2. View matrix = `Mat_InverseRigid(matrix)`.
  3. `cameraEye` = `matrix` row 3 (4 floats); `cameraEyeCopy` = camera
     matrix row 3 (4 floats).
  4. `L` = copy of `matrix` with row 3 x, y, z = 0.0;
     `Render_SetViewMatrix?(Mat_InverseRigid(L))`.
  5. 0x90 x, y, z = row 3 + row 2 (per component); 0x9C = 1.0.

### WorldStream_OnSectionLoaded (stream, slot)

Original: func_08989F00

- **Description:** completion callback of a section read.
- **Behaviour:**
  1. `p` = section number (0x9CC + 4·`slot`)'s part. `p` data = `p`
     buffer + `p` 0x08.
  2. `Section_Setup(data, buffer, common data (stream 0x14), section
     number)`.
  3. Slot state = 3; slot value = data's word 0x28.

### WorldStream_AnimatePass (stream)

Original: func_08989F78

- **Behaviour:**
  1. If the common data is not 0 and its node list (0x1C) is not 0: for
     `i` from 0 while `i` < its count (0x20, s32, re-read):
     `Frame_UpdateTree(node i, 0)`.
  2. For each section `i` below the section count (s32, re-read): if its
     data is not 0 and the data's word 0x28 is not 0:
     `SceneSet_Animate?(that word)`.

### WorldStream_DrawPass (stream)

Original: func_0898A040

- **Behaviour:** as `WorldStream_AnimatePass` with
  `Frame_DrawTree(node, 0)` and `SceneSet_Draw?(word)`.

### WorldStream_AllocBuffer (stream)

Original: func_0898A108

- **Behaviour:** **[exact]**
  1. `big` = `second` = 0. For each section (s32 count): `s` = its size;
     if `big` < `s` (unsigned): `second` = `big`, `big` = `s`; else if
     `second` < `s`: `second` = `s`.
  2. Round both up to whole sectors in signed 32-bit: trunc((x + 0x7FF) /
     2048) × 2048. `streamSlotSize` = rounded `big`.
  3. `total` = rounded `big` + rounded `second` + 0x800. If `total` > 0
     (signed): buffer = `Heap_Alloc(64, total)`, buffer size = `total`.

### WorldStream_LoadCommon (stream)

Original: func_0898A1E4

- **Behaviour:**
  1. `n` = (common size + 0x7FF) >> 11 (u32); `commonSize` = `n` × 2048.
     If that is 0: common data = 0; stop.
  2. Common buffer = `Heap_Alloc(64, n × 2048)`.
  3. `File_ReadSectors(file slot, first sector + ((common offset + 0x7FF)
     >> 11), n, buffer)` (waits).
  4. Common data = buffer + common 0x08; `Section_Setup(data, buffer, 0,
     −1)`.

### WorldStream_Request (stream, section, slot)

Original: func_0898A298

- **Description:** starts loading a section into a slot, or releases the
  slot if it is busy.
- **Behaviour:**
  1. If the slot's state is not 0: `WorldStream_Release(stream, slot)`;
     stop.
  2. `p` = section `section`'s part; `n` = (size + 0x7FF) >> 11; if `n` ×
     2048 is 0, stop. `first` = first sector + ((offset + 0x7FF) >> 11).
  3. `p` buffer = buffer (slot 0), or buffer + buffer size − `n`·2048
     (slot ≠ 0).
  4. If `FileQueue_AddRead(file slot, first, n, p buffer,
     WorldStream_OnSectionLoaded, stream, slot)` returns non-zero: slot
     part = `p`, state = 1, value = 0, section number = `section`.

### WorldStream_Release (stream, slot)

Original: func_0898A3A4

- **Behaviour:**
  1. If the slot's state is 3: the slot's section data = 0; state = 2.
     Otherwise nothing.

## Quirks

- **Q-1600** `Contact_Process`: when A is driven and B is not, B is moved
  by `+vec` (the push-out vector meant for A), i.e. towards A, instead of
  away. Reproduce.
- **Q-1601** `ShapeTrigger_Clone`: when the allocation fails, the
  original still writes 1 to address 0x43 and the group to address 0x38
  (a crash on most systems). The engine may return 0 without writing,
  behind the fix option only; with the option off, assert.
- **Q-1602** `RayBox_Hit`: the hit parameter has no upper limit, so a
  box beyond the segment's end still reports a hit (the reported distance
  is then longer than the segment); only faces facing the ray are tested,
  in the order x, z, y, and a hit exactly on a face edge is missed
  (strict comparisons). A segment starting inside the box reports no hit.
- **Q-1603** `CompoundRay_Hit`: `found` is set by any child hit, even one
  whose distance is not below the best so far; if the first hitting child
  reports a distance ≥ 100000.0 the hit record receives an unset index,
  normal and point. Engine: use 0 for those.
- **Q-1604** `BodyContact_Solve`: the restitution is always 0.25 (factor
  −1.25) and no friction is applied; the contact record's friction and
  restitution are ignored between two dynamic bodies (unlike against
  static bodies).
- **Q-1605** `MeshTree_RayWalk`: the whole 0x50-byte local hit record is
  copied up, but the leaf test writes only 0x40, 0x44 and 0x4C; the other
  fields of the caller's record get unset values. Engine: zeros.
- **Q-1606** `MeshTree_RayHit`: the hit point is the tree-space start
  plus the **world-space** direction × t, and the distance is world
  length; both are right only when the tree's matrix is a pure
  translation of zero (identity). The hit also depends on `treeRayStart`
  / `treeRayEnd` left by the latest `MeshTree_RayTest`.
- **Q-1607** `Trigger_SaveTo` on a shape trigger saves only the first
  0x60 bytes: the shape is not saved and the shape field holds a live
  address, which relocation would then offset.
- **Q-1608** The solvers read the joint's contact record without checking
  it. Joints made by `Coll_TestPair` for bodies without a shape have no
  record (address 0); between two dynamic bodies or a dynamic and a
  static body that reads address 0. The engine may treat a missing record
  as normal (0, 0, 0), point (0, 0, 0), friction and restitution 0.
- **Q-1610** `MeshTree_RayWalk`: a split axis other than 1–3 leaves both
  child boxes equal to the parent's (with `h` not halved) and visits the
  right child first.
- **Q-1611** `PairSet_Add`: the peak is updated with the count before the
  pair is added, so it lags one addition behind.
- **Q-1612** `MeshLeaf_GetBounds` ignores the matrix rotation and takes
  the minimum from 0x20 and the maximum from 0x10 (the tree header uses
  0x10 as the minimum).

## Open questions

- Outside functions with provisional names: `Box_SegmentOverlaps`
  (segment against a centred box given by half extents),
  `Render_SetViewMatrix?`, `Section_Setup`, `Frame_UpdateTree`,
  `Frame_DrawTree`, `SceneSet_Animate?`, `SceneSet_Draw?`.
- `WorldStream_Request` on a slot in state 1 or 2 does nothing; who sets
  a released slot (state 2) back to 0 is outside this page.
- Whether `Heap_Free` of the leaf arrays in loaded data (pointers inside
  the file block) does anything depends on `Heap_FindBlock`; it finds no
  block and leaves them.
- Method 0x50 of the tree and leaf classes (a function writing 0.0 to two
  outputs) is outside this page.
- `CompoundRay_Hit` ignores the compound's own matrices: correct only if
  the child transforms are world transforms (as set by
  `BoneShapes_Update`, [physics.md](physics.md)).
- Meaning of the leaf header's `P` and `Q` corners (Q-1612) should be
  checked against the data.

## Derived from

- The original executable's code for the functions listed (their
  `Original:` lines), the class tables at 0x89EA578–0x89EA858, the ray
  handler table set-up, and the callers of these functions, read on the
  research side.
- No tests on the running game yet.
