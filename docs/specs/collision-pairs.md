# Collision: broadphase, shape pairs and collision objects

The game's own rigid-body collision layer. A **collision world** (one
global instance, `physWorld`) holds a list of **collision objects**
("objects" below), a **sweep-and-prune broadphase** ("the space", which
keeps every object's bounding box as sorted interval endpoints on the
three axes and maintains the set of overlapping pairs), a **joint list**
(contact joints between two objects), a **contact pool** and a 16 × 16
table of **pair handlers**, one per pair of shape types, that test two
shapes against each other. This page covers the broadphase, the joint and
contact lists, the ray cast through the broadphase, the debug triangle
list, two pair handlers between boxes and between vertical cylinders, and
the methods of the shape and object classes in this part of the code.
One entry per original function.

## Data

All matrices are row-major and act on row vectors; row 3 is the
translation (see [math.md](math.md)). "Vector" means 4 × f32, 16-byte
aligned.

### Virtual tables

Shapes, objects and pair handlers are classes with virtual tables. A
table is a list of 8-byte slots after an 8-byte header; slot `n` is at
byte 8 + 8·`n` and holds a signed 16-bit "this" adjustment (always 0 here)
and a function address at byte 4 of the slot. "Calls slot `n` of X"
means: call that function with X (plus the adjustment) as its first
argument. Where a slot holds a trivial function, its name in
[trivial.md](trivial.md) is given.

### Shape (the object's geometry; virtual table at byte 0x00)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | virtual table |
| 0x04 | u16 | shape type (0–15; selects the row/column of the pair handler table). Box = 2, vertical cylinder = 9. |
| 0x06 | u16 | material / surface code (copied into joint queries) |
| 0x10.. | | shape parameters, see below |

Shape slots used on this page: 2 size in bytes; 3 copy into a buffer
(`Shape_CopyTo` for box and cylinder); 5 draw for debugging (shape,
matrix, colour); 6 bounding box (shape, matrix, outMin, outMax); 9 extent
along an axis (`Cylinder_GetExtent`).

| Shape | Size | Parameters |
|-------|------|------------|
| box (type 2) | 0x20 | 0x10, 0x14, 0x18: f32 half extents x, y, z |
| vertical cylinder (type 9) | 0x20 | 0x10: f32 radius; 0x14: f32 half height |

### Collision object (base part; virtual table at 0x4C)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | next object in the world's list |
| 0x08 | ptr | the world the object is in (0 = none) |
| 0x0C | ptr | shape (0 = none) |
| 0x10, 0x14, 0x18 | f32 | position (kind 4 copies it from its matrix) |
| 0x20, 0x24 | s32 | broadphase endpoint index of min / max on axis x (−1 when not in the space) |
| 0x28, 0x2C | s32 | same on axis y |
| 0x30, 0x34 | s32 | same on axis z |
| 0x38 | s32 | collision group, 1–32 |
| 0x3C | s32 | user id (what queries report) |
| 0x40 | u8 | debug flag "highlight" (white) |
| 0x41 | u8 | debug flag "hit" (red) |
| 0x42 | u8 | 1 while the object is in the broadphase |
| 0x43 | u8 | set to 1 by the kind-4 constructor |
| 0x44 | s32 | kind, 0–4 (selects the class when a saved list is relocated) |
| 0x48 | s32 | serial number, taken from a global counter by the base constructor (`Body_Init`); used as an index into the space's visit counters |
| 0x4C | ptr | virtual table |

Object slots used on this page: 1 relocate/initialise after loading
(object, argument); 2 size of the saved form; 3 save into a buffer;
4 copy position from matrix; 5 update the broadphase; 6 reset; 8 bounding
box (object, outMin, outMax); 9 debug draw; 10 clone; 12 and 15 fetch a
matrix (object, outMatrix); 14 set position; 22 bounding box used by
point queries.

#### Kind-4 object ("posed object", 0xE0 bytes, virtual table `kind4Class`)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x50 | matrix | the object's transform; row 3 (0x80–0x8C) is the position |
| 0x90 | matrix | the inverse transform; only its translation row (0xC0–0xCC) is maintained by this page, as the negated position |
| 0xD0, 0xD4, 0xD8 | f32 | cleared to 0 by the constructor and by the reset method |

Its slots: 1 `0x896F514` (outside this page), 2 `PosedObject_SavedSize`,
3 `PosedObject_SaveTo`, 4 `PosedObject_SyncPosition`, 5
`PosedObject_UpdateBroadphase`, 6 `PosedObject_Reset`, 7 `Empty_281`,
8 `PosedObject_GetBounds`, 9 `PosedObject_DebugDraw`, 10
`PosedObject_Clone`, 11 `Empty_283`, 14 `PosedObject_SetPosition`,
16 `Empty_286`, 18 `ReturnFloatZero_027`; the others are outside this page.

### Pair handler table

`pairHandlers` is a 16 × 16 table of handler pointers indexed by the two
shape types (entry for types `i`, `j` at byte 0x40·`i` + 4·`j`; the
dispatcher puts the lower type first). A handler is an object whose
virtual table (at byte 0 of the handler) has two slots:

- slot 0: **Overlap** (handler, shapeA, matrixA, rotationA, shapeB,
  matrixB, rotationB) → 1 if the shapes overlap, else 0. The matrices are
  the objects' world transforms (object slot 12); `rotationA`/`rotationB`
  are their inverse transforms (object slot 15).
- slot 1: **Collide**: see "Pair handler call" below; produces contacts.

Handlers specified on this page: box–box (2, 2), box–cylinder (2, 9),
box–point (2, 12), box–wall (2, 13), box–ground (2, 14),
cylinder–cylinder (9, 9) and cylinder–wall (9, 13); see "Pair handlers
covered here" below.

### Collision world (0x180 bytes; `physWorld`)

Fields used on this page:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x08 | ptr | the list cursor used to walk the object list |
| 0x10 | space (0x128 bytes) | the broadphase, see below |
| 0x2C | ptr | = space + 0x1C, the group matrix |
| 0x138 | f32 | gravity (−9.81) |
| 0x13C | ptr | joint array, 0x20 bytes per joint |
| 0x140 | u32 | joints in use |
| 0x144 | u32 | joint capacity |
| 0x15C | ptr | first object |
| 0x160 | u32 | number of objects |
| 0x16C | contact pool | see below |

### Joint (0x20 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00, 0x04, 0x08 | f32 | a vector (x, y, z) |
| 0x0C | f32 | 0.0 when set; reported as the "depth" field of a query |
| 0x10 | ptr | object A (0 = empty) |
| 0x14 | ptr | object B |
| 0x18 | ptr | the first contact record of the joint |
| 0x1C | u32 | number of contact records (0 = no detail) |

`World_AddJoint` fills a joint through `Joint_Set?` (outside this page),
which stores: object A at 0x10, object B at 0x14, the vector's x, y, z at
0x00–0x08, 0.0 at 0x0C, and the two remaining arguments at 0x18 and 0x1C.
The geom-pair dispatcher passes the push-out vector, the address of the
first contact record and the contact count.

### Joint query result (filled by `World_GetJoint`)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | vector | bytes 0x10–0x1F of the joint's first contact (normal, then surface value B) |
| 0x10 | vector | bytes 0x00–0x0F of that contact (point, then surface value A) |
| 0x20 | u32 | object A's shape 0x06 (zero-extended) |
| 0x24 | u32 | object B's shape 0x06 |
| 0x28 | s32 | object A's user id |
| 0x2C | s32 | object B's user id |
| 0x30 | f32 | joint 0x0C |

### Contact pool (0x0C bytes, at world + 0x16C)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | array of 0x20-byte contact records |
| 0x04 | u32 | records in use |
| 0x08 | u32 | capacity (not checked when adding, Q-1501) |

### Space (sweep-and-prune broadphase, 0x128 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00, 0x04, 0x08 | ptr | endpoint arrays for axes x, y, z |
| 0x0C | ptr | pair set (a hash set of object pairs, built by `PairSet_Construct?`, outside this page) |
| 0x10 | s32 | endpoints in use on each axis (2 per object) |
| 0x14 | s32 | endpoint capacity per axis (2 × object capacity) |
| 0x18 | f32 | 100000.0 (set, never read on this page) |
| 0x1C | ptr | group matrix: 32 × u32. Groups `a` and `b` may collide when bit (`b` − 1) of word (`a` − 1) is set (`Groups_Allowed?`). Created with every bit set. |
| 0x20 | ptr[64] | gathered objects (`Sap_GatherAt`) |
| 0x120 | u32 | number of gathered objects |
| 0x124 | ptr | visit counters: one u8 per object serial number, `visitSize` bytes |

Global `visitSize` (u32): object capacity + 256, set by `Sap_Init`.

#### Endpoint (0x10 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32 | coordinate |
| 0x04 | u8 | 0 = the minimum of an interval, 1 = its maximum |
| 0x08 | ptr | the object |
| 0x0C | s32 | open count: for a minimum, the number of other intervals that started below it and are still open there. Maintained by the update rules in the entries. |

Each axis array is kept sorted by coordinate. An object's endpoint
index for axis `a` and end `e` (0 min, 1 max) is at object 0x20 +
4·(2`a` + `e`); every move of an endpoint updates it.

#### Pair record (passed to the pair set)

12 bytes: 0x00 unused, 0x04 first object, 0x08 second object.
`PairSet_Add?` and `PairSet_Remove?` take its address.

### Hit record (0x50 bytes, ray casts)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | vector | normal (see `Sap_RayCast` for which frame) |
| 0x10 | vector | point |
| 0x20 | vector | normal (other frame) |
| 0x30 | vector | point (other frame) |
| 0x40 | f32 | distance along the ray (`t`); the nearest hit wins |
| 0x44, 0x48 | u32 | copied through |
| 0x4C | u32 | sub-part index (used with shape type 10) |

### Debug triangle list

| Name | Type | Meaning |
|------|------|---------|
| debugTris | ptr | array of 0x50-byte records |
| debugTriCount | u32 | records in use |
| debugTriCapacity | u32 | capacity |

Record: 0x00, 0x10, 0x20 three vectors (the corners); 0x30 a vector;
0x40, 0x44, 0x48 three words copied from the caller.

### Loaded object list

A block loaded from data, used by `ObjectList_Relocate`:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | object pointer array; set to block + 0x10 |
| 0x04 | u32 | number of objects |
| 0x08 | u8 | cleared to 0 after relocation |
| 0x10 | u32[] | before relocation: each object's byte offset from the block start |

### Shape type names used on this page

Type 2 box; type 9 vertical cylinder (radius 0x10, half height 0x14; the
tests that involve it work in the horizontal X–Z plane); type 12 point;
type 13 wall (a horizontal polyline); type 14 ground. Types 12–14 are
named from how these handlers use them.

### Pair handler call (slot 1, "Collide")

The geom-pair dispatcher (outside this page) calls slot 1 of a pair handler
with the two shapes in table order ("first", "second"):

| Argument | Meaning |
|----------|---------|
| handler | the handler object (its vtable is at offset 0 of the handler) |
| shape1, mat1, inv1 | first shape data, its geom's world matrix (geom slot 12), its inverse matrix (geom slot 15) |
| pos1 | pointer to a copy of the first geom's vector at geom 0x10 (its position) |
| shape2, mat2, inv2 | the same for the second geom |
| pos2 | the second geom's vector at geom 0x10 (no handler on this part reads it) |
| outNormal | vector the handler writes: the total push-out (normal × depth) |
| outContacts | where the handler stores the address of its first contact record |
| outCount | where the handler stores the number of contact records (u32) |
| world | the world; contact records go to its contact pool at world 0x16C |

Slot 0 ("Overlap") takes (handler, shape1, mat1, inv1, shape2, mat2, inv2)
and returns 0 or 1.

### Contact record (32 bytes, built by the handlers on this part)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | 3 × f32 | contact point |
| 0x0C | f32 | shape1 0x08 × shape2 0x08 (combined surface value A) |
| 0x10 | 3 × f32 | contact normal |
| 0x1C | f32 | shape1 0x0C × shape2 0x0C (combined surface value B) |

Shape data (the object at geom 0x0C) holds two f32 surface values at 0x08
and 0x0C, multiplied pairwise into every contact.

### Box shape class (type 2)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x10, 0x14, 0x18 | f32 | half extents along the box's local x, y, z |

Slots implemented on this page: 6 `Box_GetAABB`, 8 `Box_ProjectRadius`,
9 `Box_GetInterval`, 10 `Box_Scale`. Slot 2 returns the size 0x20
(`Return_0x20_003`), slot 3 is `Shape_CopyTo`; the other slots hold
trivial functions (see [trivial.md](trivial.md): `Empty_288`,
`ReturnZero_103`, `Empty_123`, `Empty_276`, `ReturnZero_104`,
`ReturnFloatZero_026`).

### Wall shape data (type 13)

A flat wall in the horizontal plane, made of points joined by edges.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x30 | ptr | point list: `count` entries of 8 bytes (f32 x, f32 z) |
| 0x34 | u32 | `count`, the number of points; there are `count − 1` edges, edge k joining point k to point k+1 |
| 0x38 | ptr | normal list: 8-byte entries (f32 x, f32 z). Edge k uses entry **k+1**; entry 0 is never read |
| 0x3C | u32 | flags; bit 1 (0x2): "open" wall (each edge stands alone); clear: "closed" (convex area) |

All tests on walls treat points and normals as 3D vectors with y = 0.
A tangent of an edge normal (nx, nz) is (−nz, 0, nx).

### Axis-aligned box geom (kind 3, vtable class with 23+ slots)

A geom whose shape is described by the geom itself, not by shape data.
The pair dispatcher never asks handlers for contacts when either geom is
of kind 3 (it only tests overlap), so these act as trigger volumes.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x10 | vector | centre |
| 0x50 | vector | half extents (x, y, z) |

Object size 0x60 (slot 2, `Return_0x60_001`). Slots on this page: 8
`AabbGeom_GetAABB`, 9 `AabbGeom_DebugDraw`, 12 `AabbGeom_GetMatrix`, 15
`AabbGeom_GetInverseMatrix`. Empty slots: `Empty_290`, `Empty_289`,
`Empty_280`, `Empty_281`, `Empty_283`, `Empty_284`, `Empty_285`,
`Empty_286`; slot 10 `ReturnZero_108`, slot 18 `ReturnFloatZero_027`.

### Box corner numbering

For a box with centre `c`, unit axes `X`, `Y`, `Z` (rows 0, 1, 2 of a
matrix) and half extents `e`, let `a` = `X`·`e.x`, `b` = `Y`·`e.y`,
`d` = `Z`·`e.z` (each `Vec_Scale`). The eight corners are built with
`Vec_Add` / `Vec_Sub` in exactly this grouping **[exact]**:

| Index | Corner |
|-------|--------|
| 0 | ((`c` − `a`) − `b`) + `d` |
| 1 | ((`c` + `a`) − `b`) + `d` |
| 2 | ((`c` − `a`) − `b`) − `d` |
| 3 | ((`c` + `a`) − `b`) − `d` |
| 4 | ((`c` − `a`) + `b`) + `d` |
| 5 | ((`c` + `a`) + `b`) + `d` |
| 6 | ((`c` − `a`) + `b`) − `d` |
| 7 | ((`c` + `a`) + `b`) − `d` |

Edges along X start at corners 0, 2, 4, 6; along Y at 0, 1, 2, 3; along Z
at 2, 3, 6, 7 (but see Q-1530).

### Pair handlers covered here

The pair-handler table (16 × 16 entries, one handler object per pair of
shape types, set up outside this page) holds these handlers for the box
shape (type 2). The dispatcher always passes the shape with the lower type
first, so the box is always the **first** shape below.

| Entry (lower type, higher type) | Handler | Overlap (slot 0) | Collide (slot 1) | Object size |
|------|---------|------------------|------------------|------|
| (2, 9) box – cylinder | box/cylinder | `BoxCylinder_Overlap` | `BoxCylinder_Collide` | 4 bytes (vtable only) |
| (2, 12) box – point | box/point | `BoxPoint_Overlap` | `ReturnZero_105` (never makes a contact) | 4 bytes |
| (2, 13) box – wall | box/wall | `BoxWall_Overlap` | `BoxWall_Collide` | 0x28 bytes, see below |
| (2, 14) box – ground | box/ground | `ReturnOne_061` (always "overlapping") | `BoxGround_Collide` | 4 bytes |

### Shape data fields used here

| Shape | Offset | Type | Meaning |
|-------|--------|------|---------|
| all | 0x04 | u16 | shape type |
| all | 0x08 | f32 | surface value A (multiplied between the two shapes into the contact) |
| all | 0x0C | f32 | surface value B (likewise) |
| box (2) | 0x10, 0x14, 0x18 | f32 | half extents along local x, y, z (the 16 bytes at 0x10 are also read as one vector) |
| cylinder (9) | 0x10 | f32 | radius (the tests here work in the horizontal X–Z plane only) |
| wall (13) | 0x30 | ptr | vertex table: `count` entries of 8 bytes, (x, z) as 2 × f32 |
| wall (13) | 0x34 | u32 | vertex count `count` |
| wall (13) | 0x38 | ptr | edge-normal table: the normal (x, z) of edge `i` (from vertex `i` to vertex `i`+1) is the 2 × f32 at byte 8·`i` + 8 |
| wall (13) | 0x3C | u32 | flags; bit 1 (0x2): "open" wall (see the entries) |

A wall is a horizontal polyline of `count` vertices; its edges are vertex
`i` to `i`+1 for `i` = 0 … `count` − 2 (there is no closing edge back to
vertex 0, see Q-1556). Its vertices are in world coordinates (the wall's
matrices are not used).

### Box/wall handler object (0x28 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | vtable |
| 0x04 | u32[8] | candidate vertex indices gathered by `BoxWall_Overlap` |
| 0x24 | u32 | number of candidates (0 … 8) |

There is one such object for the whole game, so the list is the one left
by the latest `BoxWall_Overlap` call (the dispatcher calls Collide right
after a successful Overlap of the same pair).

### Box edge table (12 entries, data)

Pairs of corner indices (u32, u32), in this order:
(0,1), (2,3), (4,5), (6,7), (0,2), (1,3), (4,6), (5,7), (0,4), (1,5), (2,6), (3,7).

"Box corners (wall order)" used by `BoxWall_Collide`, with `pos` = row 3
of the box matrix and `e0`, `e1`, `e2` = rows 0, 1, 2 each scaled by the
half extent x, y, z:

| Corner | Value | Computed as |
|--------|-------|-------------|
| 0 | pos − e0 − e1 + e2 | ((pos − e0) − e1) + e2 |
| 1 | pos + e0 − e1 + e2 | ((pos + e0) − e1) + e2 |
| 2 | pos − e0 − e1 − e2 | ((pos − e0) − e1) − e2 |
| 3 | pos + e0 − e1 − e2 | ((pos + e0) − e1) − e2 |
| 4 | pos − e0 + e1 + e2 | ((pos − e0) + e1) + e2 |
| 5 | pos + e0 + e1 + e2 | ((pos + e0) + e1) + e2 |
| 6 | pos − e0 + e1 − e2 | ((pos − e0) + e1) − e2 |
| 7 | pos + e0 + e1 − e2 | ((pos + e0) + e1) − e2 |

(All with `Vec_Add` / `Vec_Sub`.)

## Functions

### World_FindObject (world, point, group) -> id

Original: func_0897D314

- **Description:** finds the first object of the world that contains a
  point and may collide with a group.
- **Inputs:** `world`; `point`, vector; `group`, s32 (1–32).
- **Output:** s32: the object's user id (0x3C), or −1.
- **Reads / changes:** the world's object list and its list cursor
  (0x08).
- **Behaviour:**
  1. Put the list cursor on the first object (world 0x15C) with
     `List_SetCursor?`. Read the object count (0x160) once.
  2. Repeat count times: take the object under the cursor
     (`List_Current?`). If `Groups_Allowed?(world 0x2C, object group,
     group)` is non-zero, `Body_BoundsContain(object, point)` is
     non-zero and `Body_ContainsPoint(object, point)` is non-zero,
     return the object's user id (the cursor stays on it). Otherwise
     advance the cursor to the object's `next` (`List_Next?`).
  3. Return −1.

### World_AddJoint (world, objectA, objectB, vector, extra1, extra2)

Original: func_0897D3FC

- **Description:** appends a joint between two objects if there is room.
- **Inputs:** `world`; two objects; `vector`; two words passed through.
- **Output:** none.
- **Behaviour:**
  1. If joints in use (0x140) < capacity (0x144) (unsigned): call
     `Joint_Set?(joint array + 0x20 × in use, objectA, objectB, vector,
     extra1, extra2)` and add 1 to joints in use.
  2. Otherwise do nothing.

### World_GetJoint (world, index, out) -> 0 or 1

Original: func_0897D484

- **Description:** reports one joint.
- **Inputs:** `world`; `index`, u32 (not range-checked); `out`, a joint
  query result.
- **Output:** 0 if the joint's object A is 0, else 1.
- **Behaviour:**
  1. Take joint `index`. If its object A is 0, return 0 (nothing
     written).
  2. Set `out` 0x28 to object A's user id and 0x2C to object B's (B is
     not checked).
  3. If the joint's contact count (0x1C) is 0, return 1 (nothing else
     written).
  4. Copy bytes 0x00–0x0F of the joint's first contact (0x18) to `out`
     0x10, then its bytes 0x10–0x1F to `out` 0x00.
  5. Set `out` 0x20 to object A's shape's 0x06 and 0x24 to object B's
     shape's 0x06 (u16, zero-extended), and `out` 0x30 to joint 0x0C.
     Return 1.

### World_ClearJoints (world)

Original: func_0897D56C

- **Behaviour:**
  1. Set joints in use (0x140) to 0.
  2. `ContactPool_Clear(world + 0x16C)`.

### ObjectList_Relocate (list, argument)

Original: func_0897D58C

- **Description:** turns a loaded block of saved objects into live
  objects: offsets become addresses and each object gets its class.
- **Inputs:** `list`, a loaded object list; `argument`, passed to each
  object's slot 1.
- **Output:** none.
- **Behaviour:**
  1. Set the pointer array (0x00) to `list` + 0x10.
  2. For `i` from 0 while `i` < the count (0x04, re-read every pass,
     unsigned):
     1. Replace entry `i` by `list` + entry `i`. Let `o` be the result.
     2. By `o`'s kind (0x44): 0 or 3, or 5 and above: nothing.
        Kind 1: `Body_Init(o, 0)`, then set its virtual
        table to the kind-1 class (`0x89E9EF0`), store `o` back into
        entry `i`, and call slot 1 of `o` with `argument`.
        Kind 2: the same with the kind-2 class (`0x89EA0B0`).
        Kind 4: the same, also with the **kind-2** class
        **[quirk Q-1500]**.
  3. Set byte 0x08 of `list` to 0.

### DebugTri_Init (capacity)

Original: func_0897D7B4

- **Behaviour:**
  1. `debugTris` = `Heap_Alloc(16, capacity × 80)`;
     `debugTriCapacity` = `capacity`; `debugTriCount` = 0.
  The game calls it with 64 at physics start-up.

### DebugTri_Free ()

Original: func_0897D800

- **Behaviour:**
  1. `Heap_Free(reference to debugTris)`; set capacity and count to 0.

### DebugTri_Clear ()

Original: func_0897D830

- **Behaviour:**
  1. Set `debugTriCount` to 0.

### DebugTri_Add (corners, vector, word1, word2, word3)

Original: func_0897D83C

- **Inputs:** `corners`, three consecutive vectors; `vector`; three
  words.
- **Behaviour:**
  1. If `debugTriCount` < `debugTriCapacity` (unsigned): fill record
     `debugTriCount` with the three corners (0x00, 0x10, 0x20), `vector`
     (0x30) and the three words (0x40, 0x44, 0x48), then add 1 to the
     count. Otherwise do nothing.

### BoxBox_Overlap (handler, boxA, matrixA, rotationA, boxB, matrixB, rotationB) -> 0 or 1

Original: func_0897D9F0

- **Description:** slot 0 of the box–box handler: separating-axis test
  of two oriented boxes.
- **Inputs:** see "Pair handler table"; `a` = boxA's half extents
  (0x10, 0x14, 0x18), `b` = boxB's. `handler` and `rotationB` are unused.
- **Output:** 1 if no separating axis was found, else 0.
- **Behaviour:** **[exact]** all f32; "|x|" is the absolute value; sums
  are done left to right as written.
  1. `R` = `Matrix_Multiply(rotationA, matrixB)`; `S` = `Mat_Abs3(R)`.
  2. `e` = `Mat_RotateVec(S, b)` (B's extents seen from A).
  3. `d` = `Mat_RotateVec(rotationA, matrixB.row3 − matrixA.row3)`
     (`Vec_Sub` then rotate in place).
  4. For each axis `i` = x, y, z in turn: if not (|`d`ᵢ| ≤ `a`ᵢ + `e`ᵢ),
     return 0.
  5. `Rinv` = `Mat_InverseRigid(R)`; `T` = `Mat_Abs3(Rinv)`;
     `d2` = `Mat_RotateVec(Rinv, d)`; `e2` = `Mat_RotateVec(T, a)`.
     For `i` = x, y, z: if not (|`d2`ᵢ| ≤ `b`ᵢ + `e2`ᵢ), return 0.
  6. Nine more tests, in this order; each returns 0 when not
     (left ≤ right). `R[r][c]` and `S[r][c]` are row `r`, column `c`.

     | # | left | right |
     |---|------|-------|
     | 1 | \|d.z·R[0][1] − d.y·R[0][2]\| | ((a.y·S[0][2] + a.z·S[0][1]) + b.y·S[2][0]) + b.z·S[1][0] |
     | 2 | \|d.z·R[1][1] − d.y·R[1][2]\| | ((a.y·S[1][2] + a.z·S[1][1]) + b.x·S[2][0]) + b.z·S[0][0] |
     | 3 | \|d.z·R[2][1] − d.y·R[2][2]\| | ((a.y·S[2][2] + a.z·S[2][1]) + b.x·S[1][0]) + b.y·S[0][0] |
     | 4 | \|d.x·R[0][2] − d.z·R[0][0]\| | ((a.x·S[0][2] + a.z·S[0][0]) + b.y·S[2][1]) + b.z·S[1][1] |
     | 5 | \|d.x·R[1][2] − d.z·R[1][0]\| | ((a.x·S[1][2] + a.z·S[1][0]) + b.x·S[2][1]) + b.z·S[0][1] |
     | 6 | \|d.x·R[2][2] − d.z·R[2][0]\| | ((a.x·S[2][2] + a.z·S[2][0]) + b.x·S[1][1]) + b.y·S[0][1] |
     | 7 | \|d.y·R[0][0] − d.x·R[0][1]\| | ((a.x·S[0][1] + a.y·S[0][0]) + b.y·S[2][2]) + b.z·S[1][2] |
     | 8 | \|d.y·R[1][0] − d.x·R[1][1]\| | ((a.x·S[1][1] + a.y·S[1][0]) + b.x·S[2][2]) + b.z·S[0][2] |
     | 9 | \|d.y·R[2][0] − d.x·R[2][1]\| | ((a.x·S[2][1] + a.y·S[2][0]) + b.x·S[1][2]) + b.y·S[0][2] |

     The `b` terms pair B's extents with `S` entries in this exact
     pattern **[quirk Q-1502]**.
  7. Return 1.

### Sap_Search (space, endpoints, value, low) -> index

Original: func_08982B8C

- **Description:** binary search for where `value` goes in a sorted
  endpoint array.
- **Inputs:** `space`; `endpoints`, one axis array; `value`, f32;
  `low`, u32 start index.
- **Output:** u32 insertion index.
- **Behaviour:** **[exact]** `n` = the space's endpoint count (0x10).
  1. If not (`value` < endpoint[`n` − 1].coordinate), return `n`. (With
     `n` = 0 this reads the 16 bytes before the array; the result is 0
     either way.)
  2. If `value` ≤ endpoint[`low`].coordinate, return `low`.
  3. `high` = `n`. While `high` − `low` ≥ 2 (unsigned): `mid` = (`low` +
     `high`) shifted right by 1 (unsigned). If `value` < endpoint[`mid`]:
     `high` = `mid`. Else if `value` ≤ endpoint[`mid`] (equal): `low` =
     `mid`, `high` = `mid` + 1. Else `low` = `mid`.
  4. Return `high`. (An equal value found in step 3 is placed after the
     equal endpoint, one equal to endpoint[`low`] in step 2 before it.)

### Sap_InsertEndpoints (space, axis, object, min, max)

Original: func_08982C6C

- **Description:** inserts an object's interval [`min`, `max`] into one
  axis array. The caller updates the endpoint count afterwards.
- **Inputs:** `axis` 0–2; `min`, `max`, f32.
- **Behaviour:** **[exact]** `n` = endpoint count (read once), `L` the
  axis array. Moving an endpoint to index `k` always also sets its
  object's endpoint index (axis, end) to `k`.
  1. `i` = `Sap_Search(space, L, min, 0)`; `j` = `Sap_Search(space, L,
     max, i)`.
  2. Move endpoints `n` − 1 down to `j` (from the top) up by two places.
  3. If `i` ≠ `j`: move endpoints `j` − 1 down to `i` up by one place,
     adding 1 to the open count of each before moving it. The new max
     goes at `j` + 1, the new min at `i`. If `i` = `j`: the min goes at
     `i`, the max at `i` + 1.
  4. Write the min endpoint (coordinate `min`, flag 0, the object) and
     the max endpoint (`max`, flag 1, the object).
  5. Max's open count: if its index < `n` + 1, the open count of the
     endpoint just after it plus 1; else 1. Then min's open count: the
     open count of the endpoint just after the min (after step 5's
     write) minus 1.
  6. Set the object's endpoint indices for `axis` to the min's and the
     max's index.

### Sap_RemoveEndpoints (space, axis, minIndex, maxIndex)

Original: func_08982F24

- **Behaviour:** **[exact]** `L` the axis array; indices are u32.
  1. `k` = `minIndex`. While `k` < `maxIndex` − 1: copy endpoint `k` + 1
     to `k`, subtract 1 from its open count, set its object's index to
     `k`; `k` += 1.
  2. While `k` < count − 2 (count re-read each pass): copy endpoint
     `k` + 2 to `k` (open count unchanged), set its object's index to
     `k`; `k` += 1.
  The count itself is not changed here.

### Sap_GetBounds (space, object, outMin, outMax)

Original: func_08983044

- **Behaviour:**
  1. For each axis x, y, z: `outMin` component = coordinate of the
     object's min endpoint on that axis, `outMax` component = of its
     max. Only x, y, z are written.

### Sap_BoundsOverlap (space, objectA, objectB) -> 0 or 1

Original: func_089830D8

- **Behaviour:** **[exact]**
  1. Get both objects' bounds with `Sap_GetBounds`.
  2. Return 0 if `maxA.x` < `minB.x` or not (`minA.x` ≤ `maxB.x`); then
     the same on z, then on y. Otherwise return 1 (touching counts).

### Sap_FixEndpoint (space, index, axis, unused)

Original: func_089831B0

- **Description:** after an endpoint's coordinate changed, moves it to
  its sorted place, adding and removing pairs as intervals start or
  stop overlapping.
- **Inputs:** `index`, u32; `axis` 0–2; the fourth argument is ignored.
- **Behaviour:** **[exact]** `v` = endpoint[`index`].coordinate, read
  once. `E` is the moving endpoint and `O` the endpoint it passes.
  "Pair check" means: the two objects differ, `Groups_Allowed?(group
  matrix, first group, second group)` is non-zero and (only where said)
  `Sap_BoundsOverlap(space, first, second)` is 1.
  1. Downward pass, only if `index` ≠ 0: for `k` = `index` − 1 down to 0:
     stop if not (`v` ≤ endpoint[`k`].coordinate). Otherwise swap
     endpoints `k` and `k` + 1 (`E` now at `k`, `O` at `k` + 1) and set
     both objects' indices. Then:
     - `E` max, `O` max, or `E` min, `O` min: exchange the two open
       counts (each position keeps its count).
     - `E` max, `O` min: if the pair check (without overlap) passes for
       (E's object, O's object), `PairSet_Remove?` that pair. Then
       subtract 1 from both open counts.
     - `E` min, `O` max: if the pair check with overlap passes for
       (E's object, O's object), `PairSet_Add?` that pair. Then add 1 to
       both open counts.
  2. Upward pass, only if `index` < count − 1: for `k` = `index` + 1
     while `k` − 1 < count − 1 (count re-read after each step): stop if
     `v` < endpoint[`k`].coordinate. Otherwise swap endpoints `k` − 1
     and `k` (`O` now at `k` − 1, `E` at `k`) and set both indices. Then:
     - both max or both min: exchange the two open counts.
     - `O` max, `E` min: pair check without overlap on (O's object,
       E's object) → remove the pair; subtract 1 from both counts.
     - `O` min, `E` max: pair check with overlap → add the pair; add 1
       to both counts.
  3. The upward pass starts from the original `index` even when the
     downward pass moved the endpoint **[quirk Q-1503]**.

### Sap_AddPairsForNew (space, axis, minIndex, maxIndex)

Original: func_0898370C

- **Description:** after an object was inserted, adds pairs with every
  object whose interval overlaps its own on this axis and whose boxes
  overlap.
- **Behaviour:** **[exact]** `A` = the object of endpoint `minIndex`.
  "Try" an object `B` means: if `Groups_Allowed?(group matrix, A's
  group, B's group)` and `Sap_BoundsOverlap(space, A, B)`, call
  `PairSet_Add?` with the pair (A, B).
  1. For `k` from `minIndex` + 1 while `k` < `maxIndex` (unsigned): if
     endpoint `k` is a min, try its object.
  2. If `minIndex` ≠ 0: `c` = open count of endpoint `minIndex`. Walk `k`
     = `minIndex` − 1 downwards while `c` ≠ 0: if endpoint `k` is a min
     and its object's max index on this axis > `minIndex` (unsigned),
     try its object and subtract 1 from `c`. (No lower bound check on
     `k`.)

### Sap_GatherAt (space, axis, index, group)

Original: func_089838C8

- **Description:** collects the objects whose interval on `axis`
  contains endpoint position `index`.
- **Behaviour:** **[exact]**
  1. Do nothing if `index` is 0 or `index` ≥ count (unsigned), or if
     endpoint `index`'s open count `c` is 0.
  2. Walk `k` = `index` − 1 downwards while `c` ≠ 0: if endpoint `k` is a
     min and its object's max index on this axis ≥ `index` (unsigned):
     if `Groups_Allowed?(group matrix, object's group, group)` and the
     gathered count < 64: add 1 to the object's visit counter (u8 at
     visit counters + serial number) and append the object to the
     gathered list. Then subtract 1 from `c` (whether or not it was
     gathered).

### Sap_Init (space, capacity, pairCapacity)

Original: func_08983A08

- **Behaviour:**
  1. For each axis: array = `Mem_Alloc(capacity × 32)`.
  2. Endpoint count = 0.
  3. `Mem_Alloc(0x14)`; if it succeeded, `PairSet_Construct?(it,
     pairCapacity)`. Store it (or 0) at 0x0C.
  4. 0x14 = `capacity` × 2; 0x18 = 100000.0.
  5. `Mem_Alloc(0x80)`; if it succeeded, set all 32 words to
     0xFFFFFFFF (`GroupMatrix_Init?`). Store it (or 0) at 0x1C.
  6. Visit counters = `Heap_Alloc(4, capacity + 256)`; `visitSize` =
     `capacity` + 256.

### Sap_Free (space)

Original: func_08983B24

- **Behaviour:**
  1. `Heap_Free` each axis array (by reference, so they become 0).
  2. `PairSet_Destroy?(pair set, 3)` (frees its tables and itself).
  3. `Heap_Free` a copy of the group matrix pointer (the field itself
     keeps the stale address).
  4. `Heap_Free` the visit counters (by reference).

### Sap_Add (space, object) -> 0 or 1

Original: func_08983B9C

- **Behaviour:**
  1. If count ≥ capacity (0x10 vs 0x14, signed), return 0.
  2. Call the object's slot 8 to get its bounds (`min`, `max`).
  3. Set the object's in-space flag (0x42) to 1.
  4. `Sap_InsertEndpoints` on axes 0, 1, 2 with the x, y, z of `min`
     and `max`. Then add 2 to count.
  5. `Sap_AddPairsForNew` on axes 0, 1, 2 with the object's min and max
     indices on that axis (read after all inserts). Return 1.

### Sap_Remove (space, object)

Original: func_08983CA4

- **Behaviour:**
  1. `PairSet_RemoveObject?(pair set, object)`.
  2. `Sap_RemoveEndpoints` on axes 0, 1, 2 with the object's indices
     (each read just before its call).
  3. Subtract 2 from count; clear the in-space flag; set all six
     indices to −1.

### Sap_Update (space, object, min, max)

Original: func_08983D40

- **Description:** moves an object's interval to new bounds.
- **Behaviour:** **[exact]** for axis x, then y, then z:
  1. Set the coordinate of the object's min endpoint (index read now) to
     `min`'s component; `Sap_FixEndpoint(space, that index, axis, 0)`.
  2. Set the coordinate of its max endpoint (index read again, after
     the fix) to `max`'s component; `Sap_FixEndpoint(space, index, axis,
     1)`.

### Sap_PairCount (space) -> count

Original: func_08983E94

- **Output:** the pair set's word at 0x08 (pairs in use).

### Sap_GetPair (space, n) -> pair

Original: func_08983EA0

- **Output:** `PairSet_GetNth?(pair set, n)`: the `n`-th used pair
  record, or 0.

### Sap_RayCast (space, start, end, hit, group, user) -> 0 or 1

Original: func_08983EBC

- **Description:** finds the nearest object hit by the segment from
  `start` to `end`, walking the x and z endpoint arrays from the start
  point (a 2-D walk; y is not used to step).
- **Inputs:** `start`, `end`, vectors; `hit`, a hit record; `group`;
  `user`, passed to the per-object test (the world).
- **Output:** 1 if something was hit (and `hit` filled), else 0.
- **Behaviour:** **[exact]** "Test" an object `g`: set its visit counter
  to 0, call `World_SegmentTestBody(user, g, start, end, temp)` with a local
  hit record; if non-zero and `temp`.t < `best`, keep `temp` as the best
  record, `best` = its t, `bestObject` = `g`, `found` = 1.
  1. Gathered count = 0; `found` = 0; `best` = 100000.0. Clear
     `visitSize` bytes of visit counters (`Lib_MemSet`).
  2. `ix` = `Sap_Search(space, x array, start.x, 0)`; `iz` = the same on
     z with `start.z`.
  3. `Sap_GatherAt(space, 0, ix, group)`, then `Sap_GatherAt(space, 2,
     iz, group)`.
  4. For each gathered object (count re-read): if its visit counter is
     2, test it.
  5. `pos` = `start` (4 floats). `dir` = `Vec_Sub(end, start)`.
     If |dir.x| < 0.0001: dir.x = 0, `invX` = 10000.0, else `invX` =
     1 / dir.x. If |dir.y| < 0.0001: dir.y = 0. Same as x for z
     (`invZ`).
     `sx` = 1 if dir.x > 0, −1 if dir.x < 0, else 0; `sz` likewise.
  6. Loop:
     1. If `sx` > 0: stop if `ix` = count, else `nx` = `ix`. Otherwise
        stop if `ix` = 0, else `nx` = `ix` − 1. Same for z (`nz`).
     2. `tx` = (x endpoint[`nx`].coordinate − pos.x) · `invX`; `tz` = (z
        endpoint[`nz`] − pos.z) · `invZ`.
     3. If `tx` < `tz`: `step` = `Vec_Scale(dir, tx)`; if `sx` > 0: if
        x endpoint[`ix`] is a min, `g` = its object; `ix` += 1. Else:
        `ix` −= 1; if x endpoint[`ix`] is a max, `g` = its object.
        Otherwise the same on z with `tz`, `sz`, `iz`.
     4. If there is a `g` and `Groups_Allowed?(group matrix, g's group,
        group)`: add 1 to its visit counter; if it is now 2, test `g`.
     5. `pos` = `Vec_Add(pos, step)`.
     6. If end.x ≤ start.x: stop if pos.x < end.x. Else stop if not
        (pos.x ≤ end.x). Then the same on z. Otherwise loop.
  7. If not `found`, return 0.
  8. Copy the best record into `hit` (all 0x50 bytes). If
     `bestObject`'s shape is not 0, by its type:
     - 1, 13 or 14: get matrix `M` from the object's slot 15. Make
       `p` = (hit 0x10 x, y, z, 1.0); hit 0x30 = `Mat_TransformVec4(M,
       p)`; `Vec_Normalize` hit 0x00 in place; hit 0x20 =
       `Mat_RotateVec(M, hit 0x00)`.
     - 10: `M` = matrix number (hit 0x4C) of the array at shape + 0x14
       (64 bytes each). hit 0x10 = `Mat_TransformVec4(M, hit 0x30)`;
       `n` = `Vec_Normalize(hit 0x20)`; set hit 0x20's x, y, z to `n`'s
       (w kept); hit 0x00 = `Mat_RotateVec(M, n)`.
     - any other: `M` from the object's slot 12, then as for 10.
  9. Return 1.

### PosedObject_Construct (object, source) -> object

Original: func_0898495C

- **Behaviour:**
  1. `Body_Init(object, 1)`; set the virtual table to the
     kind-4 class.
  2. `Matrix_Identity` at 0x50 and at 0x90; 0xD0, 0xD4, 0xD8 = 0.0.
  3. Copy the shape pointer (0x0C) and group (0x38) from `source`; set
     0x43 to 1 and kind (0x44) to 4. Return `object`.

### PosedObject_UpdateBroadphase (object)

Original: func_089849E8

- **Behaviour:**
  1. Get bounds from the object's slot 8; `Sap_Update((object's world)
     + 0x10, object, min, max)`. (No check that the object is in a
     world.)

### PosedObject_GetBounds (object, outMin, outMax)

Original: func_08984A58

- **Behaviour:**
  1. Call the shape's slot 6 with (shape, object + 0x50, `outMin`,
     `outMax`). (No check for a missing shape.)

### PosedObject_SyncPosition (object)

Original: func_08984A98

- **Behaviour:**
  1. Copy 0x80, 0x84, 0x88 to 0x10, 0x14, 0x18.

### PosedObject_Reset (object)

Original: func_08984AB4

- **Behaviour:**
  1. 0xD0, 0xD4, 0xD8 = 0.0; 0xC0..0xC8 = −(0x80..0x88); 0x10..0x18 =
     0x80..0x88.

### PosedObject_SetPosition (object, position)

Original: func_08984AF8

- **Behaviour:**
  1. 0x80, 0x84, 0x88 = `position` x, y, z; then 0xC0..0xC8 =
     −(0x80..0x88). (0x10..0x18 not updated.)

### PosedObject_Clone (object) -> copy

Original: func_08984B38

- **Behaviour:**
  1. `Heap_Alloc(16, 0xE0)`; if 0, return 0.
  2. `PosedObject_Construct(new, object)`; return it.

### PosedObject_DebugDraw (object)

Original: func_08984B8C

- **Behaviour:**
  1. Colour: 0xFF0000FF if flag 0x41 is set, else 0xFFFFFFFF if flag
     0x40 is set, else 0xFF808080.
  2. Call the shape's slot 5 with (shape, object + 0x50, colour).

### PosedObject_SavedSize (object) -> bytes

Original: func_08984BF0

- **Behaviour:**
  1. If the shape is 0, return 0xE0; else return 0xE0 + the shape's
     slot 2.

### PosedObject_SaveTo (object, dest, base) -> end

Original: func_08984C34

- **Behaviour:**
  1. `Lib_MemCopy(dest, object, 0xE0)`.
  2. If the shape is not 0: dest 0x0C = (dest + 0xE0) − `base` (an
     offset); `end` = the shape's slot 3 with (shape, dest + 0xE0,
     `base`). Else dest 0x0C = 0 and `end` = dest + 0xE0.
  3. Call `Empty_118(dest)`. Return `end`.

### Shape_CopyTo (shape, dest, base) -> end

Original: func_08984CDC

- **Description:** slot 3 of the box and cylinder shapes (and others).
- **Behaviour:**
  1. `n` = the shape's slot 2 (its size). `Lib_MemCopy(dest, shape, n)`;
     return `dest` + `n`. `base` is unused.

### ContactPool_Init (pool, capacity)

Original: func_08984D40

- **Behaviour:**
  1. Array = `Mem_Alloc(capacity × 32)`; in use = 0; capacity =
     `capacity`.

### ContactPool_Free (pool)

Original: func_08984D80

- **Behaviour:**
  1. `Heap_Free(reference to the array)`; capacity = 0; in use = 0.

### ContactPool_Add (pool, record) -> address

Original: func_08984DAC

- **Behaviour:**
  1. Copy the 32 bytes of `record` to slot "in use" of the array, with
     no capacity check **[quirk Q-1501]**.
  2. Add 1 to in use; return the slot's address.

### ContactPool_Clear (pool)

Original: func_08984E1C

- **Behaviour:**
  1. In use = 0.

### Cylinder_GetBounds (cylinder, matrix, outMin, outMax)

Original: func_08984E24

- **Description:** slot 6 of the vertical cylinder.
- **Behaviour:** **[exact]** `p` = row 3 of `matrix`, `r` = radius
  (0x10), `h` = half height (0x14).
  1. `outMax` = (p.x + r, p.y + h, p.z + r); then `outMin` = (p.x − r,
     p.y − h, p.z − r). Only x, y, z written. The rotation is ignored.

### Cylinder_GetExtent (cylinder, a, b, outLow, outHigh)

Original: func_08984E90

- **Description:** slot 9: the shape's extent along a direction.
- **Behaviour:**
  1. `outLow` = −radius, `outHigh` = radius (f32). `a` and `b` unused.

### CylinderCylinder_Overlap (handler, cylA, matrixA, rotationA, cylB, matrixB, rotationB) -> 0 or 1

Original: func_08984EA8

- **Description:** slot 0 of the cylinder–cylinder handler.
- **Behaviour:** **[exact]**
  1. `d` = `Vec_Sub(matrixA.row3, matrixB.row3)`, then `d.y` = 0.
  2. `s` = radiusA + radiusB. Return 1 if `Vec_LengthSq(d)` ≤ `s` · `s`,
     else 0. Heights are not compared **[quirk Q-1504]**.

### Box_GetAABB (shape, mat, outMin, outMax)

Original: func_089809B0

- **Description:** world-space bounding box of an oriented box (box shape
  slot 6).
- **Inputs:** `shape`, box shape data; `mat`, the geom's world matrix;
  `outMin`, `outMax`, vectors.
- **Output:** none.
- **Reads / changes:** half extents at shape 0x10–0x18; rows 0–3 of
  `mat`; writes `outMin`, `outMax`.
- **Behaviour:** **[exact]**
  1. `a` = row 0 of `mat` × half extent x (`Vec_Scale`, w kept); `b` =
     row 1 × half extent y; `c` = row 2 × half extent z.
  2. Replace each of `a`, `b`, `c` by its component-wise absolute value
     (`Vec4_Abs`, all four components).
  3. `a` = `a` + `b` (`Vec_Add`); `outMax` = `a` + `c` (`Vec_Add`). This
     is the half size.
  4. `outMin` = row 3 of `mat` − `outMax` (`Vec_Sub`).
  5. `outMax` = row 3 of `mat` + `outMax` (`Vec_Add`).

### Box_ProjectRadius (shape, mat, axis) -> f32

Original: func_08980AB4

- **Description:** half length of the box's shadow on an axis (box shape
  slot 8).
- **Inputs:** `shape`, box shape data; `mat`, world matrix; `axis`,
  vector (not required to be unit length).
- **Output:** f32 ≥ 0.
- **Behaviour:** **[exact]**
  1. Build `a`, `b`, `c` and take their absolute values exactly as steps
     1–2 of `Box_GetAABB`.
  2. `s` = (`a` + `b`) + `c` (two `Vec_Add`).
  3. Return |`Vec_Dot(s, axis)`|.

### Box_GetInterval (shape, mat, axis, outMin, outMax)

Original: func_08980B90

- **Description:** the interval a shape covers along an axis, centred on
  0 (box shape slot 9).
- **Inputs:** `shape`; `mat`; `axis`; `outMin`, `outMax`, pointers to f32.
- **Output:** none.
- **Behaviour:**
  1. `r` = slot 8 of the shape's own vtable (`Box_ProjectRadius` for a
     box) called with (`shape`, `mat`, `axis`), applying the slot's
     this-adjustment.
  2. Store −`r` in `outMin`, then `r` in `outMax`.

### Box_Scale (shape, factor)

Original: func_08980BE0

- **Description:** scales a box's half extents (box shape slot 10).
- **Inputs:** `shape`; `factor`, f32.
- **Behaviour:**
  1. Half extents x, y, z = each × `factor` (`Vec_Scale` on the vector at
     shape 0x10; its 4th float is kept).

### BoxBox_Collide (handler, shapeA, matA, invA, refA, shapeB, matB, invB, refB, outPush, outRecord, outCount, world) -> 0 or 1

Original: func_0897DEC4

- **Description:** slot 1 (collide) of the box–box pair handler. Finds the
  first contact between two oriented boxes along their relative motion
  (corner-into-face of either box, or edge-against-edge), and if the boxes
  are already touching or interpenetrating, writes one contact record, a
  push-out vector and a count. The caller (outside this page) calls it
  only after the handler's overlap test (`BoxBox_Overlap`) succeeded and
  neither collision object is of kind 3; "first" and "second" are the two
  objects ordered so the lower shape type comes first.
- **Inputs:**
  - `handler`: the handler object; not read.
  - `shapeA`, `shapeB`: box shape data (table above).
  - `matA`, `matB`: each object's world matrix (the object's virtual
    method at vtable offset 0x68): rows 0–2 are the box axes, row 3 the
    centre.
  - `invA`, `invB`: each object's second matrix (vtable offset 0x80), used
    here to take world directions into box space.
  - `refA`, `refB`: vectors, copies of each collision object's field 0x10
    (its reference position; see Open questions).
  - `outPush`: vector, receives the push-out vector (x, y, z used by the
    caller).
  - `outRecord`: receives the address of the new contact record.
  - `outCount`: s32, receives 1.
  - `world`: the world; its contact pool is at offset 0x16C.
- **Output:** s32: 1 when a contact was written, 0 otherwise (nothing is
  written in that case).
- **Reads / changes:** appends one record to the world's contact pool;
  writes `outPush`, `outRecord`, `outCount`.
- **Constants:** `eps` = 0.0001 (f32 0x38D1B717), `margin` = 0.01
  (0x3C23D70A), `far` = 1000000.0, 2.0, 1.0, 0.0.
- **Behaviour:** all arithmetic f32; vectors are combined with the named
  helpers ([math.md](math.md)), whose `w` results never reach the output.
  1. **Motion direction [exact].** `mA` = `Vec_Sub(matA.row3, refA)`,
     `mB` = `Vec_Sub(matB.row3, refB)`, `n` = `Vec_Sub(mB, mA)`;
     `len` = `Vec_NormalizeLength(n, n)`. If `len` < 1.0, replace `n` by
     `Vec_Normalize(Vec_Sub(matA.row3, matB.row3))`.
  2. `dA` = `Mat_RotateVec(invA, n)`, `dB` = `Mat_RotateVec(invB, n)`.
     `eA` = shapeA half extents, `eB` = shapeB half extents (all four
     floats copied).
  3. **Separation test in A's axes [exact].** `R` =
     `Matrix_Multiply(invA, matB)`; `p` = `Mat_RotateVec(Mat_Abs3(R), eB)`;
     `t` = row 3 of `R`. For axis x, then y, then z: only if |`dA`ᵢ| <
     `eps`, require |`t`ᵢ| ≤ (`eA`ᵢ + `p`ᵢ) − `margin`; otherwise return 0.
  4. **Separation test in B's axes [exact].** `S` =
     `Matrix_Multiply(invB, matA)`; `q` = `Mat_RotateVec(Mat_Abs3(S), eA)`;
     `u` = row 3 of `S`. For x, y, z: only if |`dB`ᵢ| < `eps`, require
     |`u`ᵢ| ≤ (`eB`ᵢ + `q`ᵢ) − `margin`; otherwise return 0.
  5. Set `best` = 1000000.0, `bestFace` = 0, `foundA` = 0 (a corner of B
     hit a face of A), `foundB` = 0 (a corner of A hit a face of B),
     `edgeFound` = 0.
  6. **Corners of B against faces of A.** Build B's 8 corners (table)
     with axes = rows 0–2 of `R`, centre `t`, extents `eB`. Choose A's
     three candidate faces from `dA`: x: if `dA.x` ≤ 0, face 1 with plane
     value `px` = `eA.x`, else face 2 with `px` = −`eA.x`; y likewise
     faces 3/4 with `py`; z faces 5/6 with `pz`. For each corner `P`
     (index 0…7) **[exact]**:
     1. Start with all three faces enabled. For axis x: if |`dA.x`| <
        `eps`, disable face x; in addition, unless (`margin` − `eA.x`) <
        `P.x` < (`eA.x` − `margin`), disable faces y and z. Then the same
        for y (disables y; if `P.y` is outside its band, disables x and
        z), then for z.
     2. Face x, if enabled: `s` = (`px` − `P.x`) / `dA.x`; `y'` = `P.y` +
        `s`·`dA.y`; `z'` = `P.z` + `s`·`dA.z`. If −`eA.y` ≤ `y'` ≤
        `eA.y` and −`eA.z` ≤ `z'` ≤ `eA.z` and `s` < `best`: `best` =
        `s`, `foundA` = 1, `bestFace` = face x's number, `bestCorner` = the
        corner index.
     3. Face y, if enabled, the same with `s` = (`py` − `P.y`) / `dA.y`,
        testing `x'` against ±`eA.x` and `z'` against ±`eA.z`.
     4. Face z, if enabled, the same with `s` = (`pz` − `P.z`) / `dA.z`,
        testing `x'` against ±`eA.x` and `y'` against ±`eA.y`.
     There is no check that `s` is positive.
  7. **Corners of A against faces of B.** Build A's 8 corners with axes =
     rows 0–2 of `S`, centre `u`, extents `eA`. Negate `dB` (all three
     components). Choose B's candidate faces exactly as in step 6 but from
     the signs of **`dA`**, not `dB` **[quirk Q-1531]**: `dA.x` ≤ 0 → face
     1, plane `eB.x`, else face 2, plane −`eB.x`; same for 3/4, 5/6. Then
     run the same per-corner procedure as step 6 with the direction −`dB`,
     extents and bands from `eB`; an improvement sets `foundB` = 1 (and
     `best`, `bestFace`, `bestCorner`). `best`, `bestFace` and `bestCorner`
     carry over from step 6.
  8. **World corners.** Build A's corners from `matA` (rows 0–2, centre
     row 3, extents `eA`) and B's corners from `matB` (extents `eB`).
  9. **Edge against edge.** For each axis `i` of A (x, y, z, in that
     order), let `U` = row `i` of `matA` (x, y, z) and `m` =
     `Vec_Normalize(Vec_Cross(n, U))` (computed once per A axis). For each
     axis `j` of B (x, y, z), `V` = row `j` of `matB`. Loop over B edge
     start corners (outer) and A edge start corners (inner), using the
     per-axis start lists (x: 0, 2, 4, 6; y: 0, 1, 2, 3; z: **2, 3, 7**,
     quirk Q-1530). For each pair (`Pb` from B, `Pa` from A) **[exact]**:
     1. `Ray_PlaneParam?(Pb, V, Pa, m)` (see below); if it fails, skip.
        Otherwise `t` is its result; skip unless 0 < `t` < `eB`ⱼ × 2.0.
     2. `Q` = `Pb` + `V`·`t` (`Vec_Scale`, then `Vec_Add`); `W` =
        `Vec_Sub(Q, Pa)`; `C` = `Vec_Cross(W, U)`.
     3. If |`m.x`| > `eps`: `s` = −(`C.x` / `m.x`); else if |`m.y`| >
        `eps`: `s` = −(`C.y` / `m.y`); else `s` = −(`C.z` / `m.z`).
     4. `C` = `W` + `n`·`s`; `k` = `Vec_Dot(C, U)`. Skip unless 0 < `k` <
        `eA`ᵢ × 2.0.
     5. If `s` < `best`: `best` = `s`, `edgeFound` = 1, edge point =
        `Pa` + `C`.

     `Ray_PlaneParam?(origin, dir, point, normal)`: `den` =
     `Vec_Dot(dir, normal)`; fails if −0.000001 ≤ `den` ≤ 0.000001;
     otherwise the result is (`Vec_Dot(point, normal)` −
     `Vec_Dot(origin, normal)`) / `den`.
  10. **Pick the contact [exact].** Let `step` = `Vec_Scale(n, best)`.
      - If `edgeFound`: point = edge point + `step`; normal =
        `Vec_Normalize(n)`.
      - Else if `foundB`: point = A's world corner `bestCorner` + `step`;
        normal by `bestFace` from `matB`'s rows: 1 → +row 0, 2 → −row 0,
        3 → +row 1, 4 → −row 1, 5 → +row 2, 6 → −row 2.
      - Else if `foundA`: point = B's world corner `bestCorner` + `step`;
        normal from `matA`'s rows with the opposite signs: 1 → −row 0,
        2 → +row 0, 3 → −row 1, 4 → +row 1, 5 → −row 2, 6 → +row 2.
      - (A `bestFace` outside 1…6 in either face case sets `best` to 0.0
        and leaves the normal as the last `m` of step 9; it cannot happen
        since a face is always recorded with its flag.)
  11. If `best` > 0.0 (including when nothing was found, `best` still
      1000000.0), return 0.
  12. **Output [exact].** `outPush` = `Vec_Scale(n, −best)`; `g` =
      `Vec_Dot(normal, outPush)`; `outPush` = `Vec_Scale(normal, g)`.
  13. Build the record: point x and z from step 10, point y = `matA`
      row 3 y **[quirk Q-1532]**; 0x0C = shapeA[0x08] × shapeB[0x08];
      normal x, y, z; 0x1C = shapeA[0x0C] × shapeB[0x0C]. Append it with
      `ContactPool_Add(world + 0x16C, record)`; store the returned address
      in `outRecord` and 1 in `outCount`. Return 1.

### BoxCylinder_Overlap (handler, box, boxMatrix, boxInverse, cylinder, cylinderMatrix, cylinderInverse) -> 0 or 1

Original: func_08980C00

- **Description:** tests a box against a cylinder seen from above: the box
  is a rectangle in the X–Z plane, the cylinder a circle.
- **Inputs:** as in "Handler call convention". Uses `box` half extents x
  (`hw`, across) and z (`hl`, along), `boxMatrix` rows 2 and 3, `cylinder`
  radius `r`, `cylinderMatrix` row 3. The rest is unused.
- **Output:** u8 1 when they overlap, else 0.
- **Behaviour:** **[exact]**
  1. `u` = `Vec_Normalize`((row 2.x, 0, row 2.z)) of `boxMatrix` (the
     box's forward direction flattened).
  2. `dx` = cylinder position x − box position x; `dz` = likewise z.
  3. `lat` = `dx`·`u.z` + `dz`·(−`u.x`); `fwd` = `u.x`·`dx` + `u.z`·`dz`
     (each a sum of the two products in that order).
  4. `a` = |`lat`| − `hw`. If `r` < `a`, return 0.
  5. `sum` = 0.0; if `a` > 0, `sum` = 0.0 + `a`·`a`.
  6. `b` = |`fwd`| − `hl`. If `b` > 0: `sum` = `sum` + `b`·`b`, and if
     `sum` > `r`·`r` return 0.
  7. Return 1 if `sum` < `r`·`r`, else 0 (equality counts as no overlap).
- **Quirks:** height is ignored [quirk Q-1554].

### BoxCylinder_Collide (handler, box, boxMatrix, boxInverse, boxPos, cylinder, cylinderMatrix, cylinderInverse, cylinderPos, normalOut, contactOut, countOut, world) -> 0 or 1

Original: func_08980D60

- **Description:** makes the single contact between a box and a cylinder,
  in the X–Z plane.
- **Inputs:** as in "Handler call convention". Uses `box` (half extents
  x `hw`, z `hl`, surface values), `boxMatrix` rows 2 and 3, `cylinder`
  (radius `r`, surface values), `cylinderMatrix` row 3, the three outputs and
  `world`.
- **Output:** 1 with one contact made, else 0 (outputs untouched).
- **Reads / changes:** adds one record to the contact pool of `world`;
  writes `normalOut`, `contactOut`, `countOut`.
- **Behaviour:** **[exact]**
  1. `u` = `Vec_Normalize`((row 2.x, 0, row 2.z)) of `boxMatrix`.
  2. `dx`, `dz`, `lat`, `fwd` as in `BoxCylinder_Overlap` (same order).
  3. **Side faces**, when −`hw` < `lat` < `hw`:
     - if `fwd` > `hl`: normal `n` = (`u.x`, 0, `u.z`); `depth` =
       (`hl` + `r`) − `fwd`; set `fwd` to `hl`;
     - else if `fwd` < −`hl`: `n` = (−`u.x`, 0, −`u.z`); `depth` =
       (`hl` + `r`) + `fwd`; set `fwd` to −`hl`;
     - otherwise return 0 (cylinder centre within the box) [quirk Q-1553].
  4. **End faces**, otherwise when −`hl` < `fwd` < `hl`:
     - if `lat` > `hw`: `n` = (`u.z`, 0, −`u.x`); `depth` = (`hw` + `r`)
       − `lat`; set `lat` to `hw`;
     - else if `lat` < −`hw`: `n` = (−`u.z`, 0, `u.x`); `depth` =
       (`hw` + `r`) + `lat`; set `lat` to −`hw`;
     - otherwise return 0.
  5. **Corner**, otherwise: `cl` = `hw` if `lat` > `hw` else −`hw`; `cf`
     = `hl` if `fwd` > `hl` else −`hl`. `len` =
     `Vec_NormalizeLength`(`m`, (`lat`, 0, `fwd`) − (`cl`, 0, `cf`)) (with
     `Vec_Sub`). `depth` = `r` − `len`. Turn `m` back into world axes:
     `n.x` = `u.z`·`m.x` + `u.x`·`m.z`, `n.z` = (−`u.x`)·`m.x` +
     `u.z`·`m.z`, `n.y` = the normalized y (0). Set `lat` to `cl`, `fwd` to
     `cf`. No check that `depth` is positive.
  6. Contact point `p`: x = (`lat`·`u.z` + `u.x`·`fwd`) + box position x;
     z = (`lat`·(−`u.x`) + `u.z`·`fwd`) + box position z; y = box position y.
  7. `normalOut` = `Vec_Scale`(`n`, −`depth`).
  8. Contact record: point `p`; normal `n`; value at 0x0C = box A ×
     cylinder A; value at 0x1C = box B × cylinder B. Add it with
     `ContactPool_Add(world + 0x16C, record)`, store the returned address in
     `contactOut` and 1 in `countOut`. Return 1.
- **Quirks:** Q-1553, Q-1554.

### BoxPoint_Overlap (handler, box, boxMatrix, boxInverse, point, pointMatrix, pointInverse) -> 0 or 1

Original: func_08981180

- **Description:** whether a point object's position lies inside a box.
- **Inputs:** uses `box` half extents (`ex`, `ey`, `ez`), `boxInverse`
  and row 3 of `pointMatrix`. The rest is unused.
- **Output:** 1 inside (faces included), else 0.
- **Behaviour:** **[exact]**
  1. `q` = `Mat_TransformVec4`(`boxInverse`, row 3 of `pointMatrix`) (all
     four components of the row).
  2. If `q.x` < −`ex` or not `q.x` ≤ `ex`, return 0. Then the same for
     `q.z` with `ez`, then for `q.y` with `ey`, in that order.
  3. Return 1.

The matching Collide slot is the trivial `ReturnZero_105`: a box never
produces a contact with a point object.

### Edge2D_Intersect (unused, a0, a1, b0, dir, sOut) -> t

Original: func_089816B4

- **Description:** where a line from `b0` along `dir` meets the line
  through `a0`, `a1`, in the X–Z plane. Helper of `BoxWall_Collide`.
- **Inputs:** first parameter unused; `a0`, `a1`, `b0`, `dir`: vectors
  (only x and z read); `sOut`: f32 out.
- **Output:** f32 `t` such that `b0` + `t`·`dir` is on the line through
  `a0`, `a1`; −1.0 when the lines are (nearly) parallel. `*sOut` = the
  position along `a0`→`a1` (0 at `a0`, 1 at `a1`); not written in the
  parallel case.
- **Behaviour:** **[exact]**
  1. `ex` = `a1.x` − `a0.x`, `ez` = `a1.z` − `a0.z`.
  2. `den0` = `Vec_Dot`((`ex`, 0, `ez`), (−`dir.z`, 0, `dir.x`)). If
     |`den0`| < 0.00001, return −1.0 [quirk Q-1561].
  3. `*sOut` = ((`b0.x` − `a0.x`)·`dir.z` − (`b0.z` − `a0.z`)·`dir.x`) /
     (`ex`·`dir.z` − `ez`·`dir.x`).
  4. Return ((`a0.x` − `b0.x`)·`ez` − (`a0.z` − `b0.z`)·`ex`) /
     (`dir.x`·`ez` − `dir.z`·`ex`).
  Each bracket is computed as written (products first, then the
  subtraction, then the division).

### BoxGround_Collide (handler, box, boxMatrix, boxInverse, boxPos, ground, groundMatrix, groundInverse, groundPos, normalOut, contactOut, countOut, world) -> 0 or 1

Original: func_08981278

- **Description:** the box's deepest corner below a ground shape gives one
  contact pushing straight up. (The Overlap slot of this pair always says
  "overlapping".)
- **Inputs:** as in "Handler call convention"; uses `box`, `boxMatrix`,
  `ground`, the outputs and `world`.
- **Output:** u8 1 when a corner is at or below the ground, else 0.
- **Reads / changes:** contact pool of `world`; the outputs.
- **Behaviour:** **[exact]**
  1. `e0`, `e1`, `e2` = rows 0, 1, 2 of `boxMatrix` scaled (`Vec_Scale`) by
     half extents x, y, z. Corners, starting from the box position (row 3,
     x y z; w not set) and applying `Vec_Add`/`Vec_Sub` with e0, then e1,
     then e2; the signs of (e0, e1, e2) for corners 0 … 7 ("ground order")
     are (+,−,+), (+,−,−), (−,−,+), (−,−,−), (+,+,+), (+,+,−), (−,+,+),
     (−,+,−).
  2. `best` = 100000.0, `bestCorner` = −1, `found` = 0. A scratch word `w3`
     is set to 0 once.
  3. For each corner `k` = 0 … 7 in order: set scratch word `w1` to −1;
     `h` = `Grid_HeightAt(ground, corner k, groundNormal, w1, w2, w3, 0)`
     (`groundNormal` is one vector reused for every corner). `d` = corner
     `k`.y − `h`. If `d` ≤ 0 and `d` < `best`: `best` = `d`, `bestCorner` =
     `k`, `found` = 1.
  4. If `bestCorner` ≥ 0: raise that corner's y by −`best`; `normalOut` =
     (0, −`best`, 0); contact record: point = that corner, normal =
     `groundNormal` as left by the **last** query (corner 7) [quirk
     Q-1550], 0x0C = box A × ground A, 0x1C = box B × ground B; add it with
     `ContactPool_Add(world + 0x16C, …)`, store the address in
     `contactOut`, 1 in `countOut`.
  5. Return `found`.

### BoxWall_Overlap (handler, box, boxMatrix, boxInverse, wall, wallMatrix, wallInverse) -> 0 or 1

Original: func_089817EC

- **Description:** whether a box touches a wall polyline (seen from
  above). For a closed wall it also gathers, in the handler, up to 8 wall
  vertices that lie inside the box's footprint for `BoxWall_Collide`.
- **Inputs:** as in "Handler call convention". Uses the handler (box/wall
  object), `box` half extents, `boxMatrix` and `wall`.
- **Output:** 1 touching, 0 not.
- **Reads / changes:** the handler's candidate list (closed walls only).
- **Behaviour:** **[exact]**
  1. `r0`, `r1`, `r2` = rows 0, 1, 2 of `boxMatrix`; `e0` = `r0` ×
     half-extent x, `e1` = `r1` × y, `e2` = `r2` × z (`Vec_Scale`).
     `pos` = row 3. `n` = vertex count (u32).
  2. For edge `i`, "edge normal" `N` = (normal x, 0, normal z) from the
     edge-normal table, "edge start" `V` = (vertex `i` x, 0, vertex `i` z),
     `reach` = (|`N`·`e0`| + |`N`·`e1`|) + |`N`·`e2`| (`Vec_Dot`),
     `dist` = `Vec_Dot`(`pos` − `V`, `N`).
  3. **Open wall** (flags bit 1 set): for `i` = 0 while `i` < `n` − 1
     (u32): if `dist` < `reach`, return 1. After the loop return 0.
  4. **Closed wall** (bit 1 clear): set the candidate count to 0 and
     `inside` = 1. For `i` = 0 while `i` < `n` − 1 (u32): if `dist` >
     `reach`, return 0; if `dist` > 0, `inside` = 0. After the loop, if
     `inside` is 1, return 1.
  5. Flattened box axes: `a0` = (`r0.z`, 0, −`r0.x`), `a1` = (`r1.z`, 0,
     −`r1.x`), `a2` = (`r2.z`, 0, −`r2.x`), each through
     `Vec_NormalizeLength`; any whose length was < 0.0001 has x, y, z set to
     0 [quirk Q-1552].
  6. `ext0` = (|`a0`·`e0`| + |`a0`·`e1`|) + |`a0`·`e2`|, likewise `ext1`
     with `a1`, `ext2` with `a2`.
  7. `min0`, `min1`, `min2` = 1000000.0; `max0`, `max1`, `max2` =
     −1000000.0.
  8. For every vertex `j` = 0 … `n` − 1: `d` = (vertex x, 0, vertex z) −
     `pos`; `outside` = 0.
     - `p` = `d`·`a0`: if `p` < `min0`, `min0` = `p`; if `p` > `max0`,
       `max0` = `p`; if |`p`| > `ext0`, `outside` = 1.
     - `p` = `d`·`a1`: same with `min1`, `max1`, `ext1`.
     - `p` = `d`·`a2`: same with `min2`, `max2`, but compared with **`ext1`**
       [quirk Q-1551].
     - If `outside` is 0 and the candidate count < 8, append `j` to the
       candidate list.
  9. `sgn(x)` = 1 if x > 0, −1 if x < 0, else 0. Axis `k` separates when
     `sgn(maxk)` = `sgn(mink)` and |`maxk`| ≥ `extk` and |`mink`| ≥
     `extk` (for axis 2 compared with `ext2` here). If any of the three
     axes separates, return 0; else return 1.
- **Quirks:** Q-1551, Q-1552, Q-1555, Q-1556, Q-1559.

### BoxWall_Collide (handler, box, boxMatrix, boxInverse, boxPos, wall, wallMatrix, wallInverse, wallPos, normalOut, contactOut, countOut, world) -> 0 or 1

Original: func_08982134

- **Description:** the single contact between a box and a wall: the box
  corner pushed furthest through a wall edge, or (closed walls) a wall
  vertex pushed into a box edge.
- **Inputs:** as in "Handler call convention". `boxPos` is the box
  object's position vector; `box`, `boxMatrix`, `wall`, outputs, `world`
  used.
- **Output:** 1 with a contact, else 0.
- **Reads / changes:** the handler's candidate list (read); contact pool;
  outputs.
- **Behaviour:** **[exact]**
  1. Build the 8 corners in "wall order" (table above). `n` = vertex
     count; `last` = `n` − 1 (u32). `best` = −100000.0, `fromVertex` = 0.
  2. Per edge `i`: `N` = (normal x, 0, normal z) of edge `i`, `P0` =
     (vertex `i` x, 0, z), `P1` = (vertex `i`+1 x, 0, z). The edge is
     skipped when `Vec_Dot`(`boxPos` − `P0`, `N`) < 0. A corner `k` "hits"
     the edge with `t` = `Edge2D_Intersect(handler, P0, P1, corner k, N,
     s)` when `t` > 0 and 0 ≤ `s` ≤ 1.
  3. **Open wall** (flags bit 1 set): for `i` = 0 while `i` < `last`
     (u32), for `k` = 0 … 7: if corner `k` hits with `t` > `best`, set
     `best` = `t`, `bestIndex` = `k`, `bestNormal` = `N`. Then go to step 6.
  4. **Closed wall**: `bestDist` = 1000000.0. For `i` = 0 while `i` <
     `last`: `edgeBest` = −1000000.0; for `k` = 0 … 7, if corner `k` hits
     with `t` > `edgeBest`: `edgeBest` = `t`, `edgeNormal` = `N`,
     `edgeCorner` = `k`. If `edgeBest` > 0: `q` = `boxPos` − (box position +
     `edgeNormal` × `edgeBest`) (`Vec_Scale`, `Vec_Add`, `Vec_Sub`); if
     `Vec_LengthSq(q)` < `bestDist`: `bestDist` = that, `best` = `edgeBest`,
     `bestIndex` = `edgeCorner`, `bestNormal` = `edgeNormal`.
  5. Closed wall, vertices: for `j` = 0 while `j` < the handler's
     candidate count (re-read each pass): `v` = candidate `j`; `V` =
     (vertex `v` x, 0, z). Vertex normal `M`: if `v` = 0, minus the normal
     of edge 0; else if `v` = `last`, minus the normal of edge `last` − 1;
     else `Vec_Normalize`(−normal of edge `v`−1 + −normal of edge `v`). The
     vertex is used only if `Vec_Dot`(`boxPos` − `V`, `M`) < 0. Then
     `vBest` = −1000000.0; for each of the 12 box edges (a, b) of the edge
     table in order: `t` = `Edge2D_Intersect(handler, corner a, corner b,
     V, M, s)`; if `t` > 0, 0 ≤ `s` ≤ 1 and `t` > `vBest`: `vBest` = `t`.
     If `best` < `vBest`: `best` = `vBest`, `bestNormal` = `M` × −1.0
     (`Vec_Scale`), `bestIndex` = `v`, `fromVertex` = 1.
  6. If `best` < 0, return 0.
  7. Set `bestNormal.w` to 0. `push` = `bestNormal` × `best`.
     Contact point: if `fromVertex`, (vertex `bestIndex` x, ·, z); else
     corner `bestIndex` + `push`. Its y is then replaced by the box
     position's y [quirk Q-1557].
  8. `normalOut` = `push` (all four components).
  9. Contact record: point; normal = `bestNormal`; 0x0C = box A × wall A;
     0x1C = box B × wall B. `ContactPool_Add(world + 0x16C, …)`; address to
     `contactOut`, 1 to `countOut`. Return 1.
- **Quirks:** Q-1555, Q-1556, Q-1557, Q-1559.

### CylinderCylinder_Collide (handler, shape1, mat1, inv1, pos1, shape2, mat2, inv2, pos2, outNormal, outContacts, outCount, world) -> 1

Original: func_08984F28

- **Description:** contact between two vertical cylinders (slot 1 of the
  type 9 / type 9 pair handler). Called only after
  `CylinderCylinder_Overlap` said they touch.
- **Inputs:** see "Pair handler call". `inv1`, `pos1`, `inv2`, `pos2`
  and `handler` are not read.
- **Output:** always 1 (one contact).
- **Reads / changes:** radii at shape1 0x10 and shape2 0x10; surface
  values at 0x08 and 0x0C of both shapes; translation rows of `mat1` and
  `mat2`; writes `outNormal`, `*outContacts`, `*outCount`; appends one
  record to the world's contact pool.
- **Behaviour:** **[exact]**
  1. `r1` = shape1 radius, `r2` = shape2 radius.
  2. `d` = translation of `mat1` − translation of `mat2` (`Vec_Sub`),
     then set `d.y` to 0.0 [quirk Q-1576].
  3. `len` = `Vec_NormalizeLength(n, d)` (`n` is the unit direction from
     cylinder 2 to cylinder 1; all zero if the centres coincide).
  4. `outNormal` = `n` × ((`r1` + `r2`) − `len`) (`Vec_Scale`; f32
     operations in that order).
  5. Contact point `p` = translation of `mat1` + `n` × `r1` (`Vec_Scale`
     then `Vec_Add`) [quirk Q-1575].
  6. Contact record: point = `p` (x, y, z), value A = shape1 0x08 ×
     shape2 0x08, normal = −`n` (x, y, z each negated), value B = shape1
     0x0C × shape2 0x0C.
  7. Store the address returned by `ContactPool_Add(world + 0x16C,
     record)` in `*outContacts`; store 1 in `*outCount`; return 1.

### CylinderWall_Overlap (handler, shape1, mat1, inv1, shape2, mat2, inv2) -> 0 or 1

Original: func_089850D8

- **Description:** quick test of a vertical cylinder against an wall
  (slot 0 of the type 9 / type 13 pair handler).
- **Inputs:** `shape1`, cylinder (radius at 0x10); `mat1`, its world
  matrix (centre = translation row); `shape2`, wall. Other arguments
  are not read.
- **Output:** u32 0 or 1.
- **Behaviour:** **[exact]** With `c` = translation of `mat1`, `r` =
  radius, and for edge k (k = 0 … `count` − 2, ascending; `count` read
  once; no edges when `count` ≤ 1, unsigned): `a` = (point k x, 0,
  point k z), `n` = (normal k+1 x, 0, normal k+1 z), `dist` =
  `Vec_Dot(c − a, n)` (`Vec_Sub` then `Vec_Dot`).
  1. Open wall (flags bit 1 set): return 1 at the first edge with
     `dist` < `r`; return 0 if there is none [quirk Q-1577].
  2. Closed wall: return 0 at the first edge with `dist` > `r` (not
     `dist` ≤ `r`); return 1 if there is none (also when there are no
     edges).

### CylinderWall_Collide (handler, shape1, mat1, inv1, pos1, shape2, mat2, inv2, pos2, outNormal, outContacts, outCount, world) -> 0 or 1

Original: func_089852A4

- **Description:** contacts between a vertical cylinder and an wall
  (slot 1 of the type 9 / type 13 pair handler): one contact (closed
  wall) or up to two (open wall).
- **Inputs:** see "Pair handler call". `shape1` is the cylinder (radius
  `r` at 0x10), `shape2` the wall. `pos1` is the cylinder's centre
  used for edge tests; `c0` = (translation x of `mat1`, 0, translation z
  of `mat1`) is used for corner tests. `handler`, `inv1`, `mat2`,
  `inv2`, `pos2` are not read.
- **Output:** u32 1 if contacts were produced, else 0.
- **Reads / changes:** as `CylinderCylinder_Collide`, plus the wall
  lists.
- **Behaviour:** **[exact]** `best` and `second` start at −100000.0;
  `bestN` and `secondN` are vectors (initially undefined). Edge k
  (k = 0 … `count` − 2 ascending, `count` read once, unsigned) uses
  `a` = point k, `b` = point k+1, `n` = normal k+1 (all with y = 0),
  `t` = tangent of `n`, `d` = `pos1` − `a`, `dist` = `Vec_Dot(d, n)`,
  `len` = `Vec_Dot(b − a, t)`, `s` = `Vec_Dot(d, t)` (computed in that
  order, `Vec_Sub` for the differences).
  1. **Open wall** (flags bit 1 set). For each edge:
     1. If `dist` < 0, skip the edge.
     2. Compute `t`, `len`, `s`. Skip the edge if `s` < 0, or if not
        (`s` ≤ `len`), or if not (`dist` < `r`).
     3. `pen` = `r` − `dist`. If `pen` > `best`: `second` = `best`,
        `secondN` = `bestN`, `best` = `pen`, `bestN` = `n`. Otherwise,
        if `pen` > `second`: `second` = `pen`, `secondN` = `n`.
  2. **Closed wall** (bit 1 clear).
     1. Corner 0 first: `v` = `c0` − point 0. If `Vec_LengthSq(v)` <
        `r`·`r`: `l` = `Vec_NormalizeLength(v, v)`, `best` = `r` − `l`,
        `bestN` = `v`.
     2. For each edge: if `dist` < 0, skip it. Compute `t`, `len`, `s`.
        If `s` < 0 or not (`s` ≤ `len`) (the centre is beyond the edge's
        ends): corner test on point k+1: `v` = `c0` − `b`; if
        `Vec_LengthSq(v)` < `r`·`r`: `l` = `Vec_NormalizeLength(v, v)`,
        `best` = `r` − `l`, `bestN` = `v`, **without comparing** with
        the previous `best` [quirk Q-1578]. Otherwise (inside the edge's
        span): if not (`dist` < `r`) skip; `pen` = `r` − `dist`; if
        `pen` > `best`: `best` = `pen`, `bestN` = `n`.
     `second` stays −100000.0.
  3. If `best` ≤ 0, return 0 (nothing written).
  4. Set `bestN.w` to 0.0. `m` = `bestN` × `best` (`Vec_Scale`). `p` =
     translation of `mat1` + `m` (`Vec_Add`), then set `p.y` to the
     translation y of `mat1` [quirk Q-1579]. `outNormal` = `m` (all four
     floats).
  5. Record 1: point = `p`, normal = `bestN`, value A and value B as in
     `CylinderCylinder_Collide` (shape1 = cylinder, shape2 = wall).
     `*outContacts` = `ContactPool_Add(world + 0x16C, record 1)`;
     `*outCount` = 1.
  6. If `second` ≤ 0, return 1.
  7. Otherwise: set `secondN.w` to 0.0; `m` = `secondN` × `second`; `p` =
     translation of `mat1` + `m`, then `p.y` = translation y of `mat1`;
     `outNormal` = `outNormal` + `m` (`Vec_Add`). Record 2: point `p`,
     normal `secondN`, values A and B as before; append it with
     `ContactPool_Add` (its result is not kept: the two records are
     consecutive in the pool); `*outCount` = 2; return 1.

### AabbGeom_Construct (geom, centre, halfExtents) -> geom

Original: func_08985A74

- **Description:** constructs a kind 3 (axis-aligned box) geom in place.
- **Inputs:** `geom`, memory of 0x60 bytes; `centre`, vector or none;
  `halfExtents`, vector or none.
- **Output:** `geom`.
- **Behaviour:**
  1. Run the base geom constructor (`Body_Init`) with
     (`geom`, 1).
  2. Set the vtable (geom 0x4C) to the axis-aligned box class.
  3. If `centre` is given, copy its four floats to geom 0x10; otherwise
     set x, y, z at 0x10 to 0.0 (0x1C untouched).
  4. If `halfExtents` is given, copy its four floats to geom 0x50;
     otherwise set x, y, z at 0x50 to 1.0 (0x5C untouched).
  5. Set kind (geom 0x44) to 3; return `geom`.

### AabbGeom_GetAABB (geom, outMin, outMax)

Original: func_08985B6C

- **Description:** slot 8 of the kind 3 class.
- **Behaviour:** **[exact]**
  1. `outMin` = centre − half extents (`Vec_Sub`).
  2. `outMax` = centre + half extents (`Vec_Add`).

### AabbGeom_GetMatrix (geom, out)

Original: func_08985BC4

- **Description:** slot 12 of the kind 3 class: its world matrix (no
  rotation).
- **Behaviour:**
  1. `Matrix_Identity(out)`.
  2. Translation x, y, z (out 0x30, 0x34, 0x38) = centre x, y, z.

### AabbGeom_GetInverseMatrix (geom, out)

Original: func_08985C10

- **Description:** slot 15 of the kind 3 class.
- **Behaviour:**
  1. `Matrix_Identity(out)`.
  2. Translation x, y, z = −centre x, −centre y, −centre z.

### AabbGeom_UpdateBroadphase (geom)

Original: func_08985C68

- **Description:** refreshes the geom's place in its world's broadphase
  after it moved (non-virtual; called by geom code outside this page).
- **Reads / changes:** geom 0x08 (owning world; must be set).
- **Behaviour:**
  1. Call slot 8 of the geom's vtable (with its this-adjustment) with
     two local vectors `lo`, `hi`.
  2. `Sap_Update(world + 0x10, geom, lo, hi)` with world = geom 0x08.

### AabbGeom_DebugDraw (geom)

Original: func_08985CD8

- **Description:** slot 9 of the kind 3 class (the debug-draw slot of
  other geom classes).
- **Behaviour:**
  1. Call slot 12 of the geom's vtable (`AabbGeom_GetMatrix`) into a
     local matrix, and do nothing else [quirk Q-1580].

## Quirks

- **Q-1500** (`ObjectList_Relocate`): objects of kind 4 in a loaded list
  get the kind-2 class, not the kind-4 class the object factory gives them
  (kind 3 and kind 0 objects get no class at all). Reproduce.
- **Q-1501** (`ContactPool_Add`): no check against the pool's capacity; a
  frame with more contacts than the capacity writes past the array.
  Reproduce the order of writes; the engine may assert instead of
  corrupting memory, behind the fix option only.
- **Q-1502** (`BoxBox_Overlap`): the nine cross-axis tests pair B's
  extents with the absolute-rotation entries in the exact pattern of the
  table (it differs from the textbook test), so some separations are
  missed or invented. Reproduce the table exactly.
- **Q-1503** (`Sap_FixEndpoint`): the upward pass starts at the original
  index even when the downward pass already moved the endpoint; with equal
  coordinates it can then swap two unrelated endpoints (and update their
  pairs and open counts). Reproduce.
- **Q-1504** (`CylinderCylinder_Overlap`): only the horizontal distance is
  compared with the radius sum; heights are ignored (the broadphase boxes
  still have to overlap first).
- **Q-1530** (`BoxBox_Collide`, edge loops): wherever the edge loops walk
  the edges along a box's z axis, the original means to visit start
  corners 2, 3, 6, 7 but its skip from 3 to 6 is followed by the loop's own
  increment, so it visits **2, 3, 7** and never corner 6 (the corner
  (c − a + b) − d). This applies to B's z edges (against A's x, y and z
  edges) and to A's z edges (against B's x, y and z edges): edges starting
  at corner 6 are never tested. Reproduce the 2, 3, 7 order exactly.
- **Q-1531** (`BoxBox_Collide`, step 7): when testing A's corners against
  B's faces, the face on each B axis (positive or negative side) is chosen
  from the sign of the motion direction expressed in **A's** box space
  (`dA`), while the ray direction used is −`dB`. When the boxes are not
  aligned this can test the wrong face of B.
- **Q-1532** (`BoxBox_Collide`, step 13): the contact point stored in the
  record has its y replaced by the y of the first box's centre (`matA`
  row 3), whatever the computed contact point's y was. x and z are kept.
- **Q-1550** `BoxGround_Collide`: the contact normal is the ground normal
  returned by the height query for corner 7 (the last one asked), not the
  one under the deepest corner. Keep it.
- **Q-1551** `BoxWall_Overlap`: when gathering candidate vertices, the
  projection on the third flattened box axis is compared with the second
  axis's extent (`ext1`), not its own. The later separation test uses the
  right extent.
- **Q-1552** `BoxWall_Overlap`: a box axis whose X–Z projection is shorter
  than 0.0001 (e.g. the up axis of an upright box) is set to zero; its
  extent is then 0 and all projections are 0, so that axis always counts
  as separating. For an upright box a closed wall therefore only reports
  overlap when the box centre is behind or on every edge line (step 4), and
  no vertex is gathered when `ext1` is 0 (with Q-1551).
- **Q-1553** `BoxCylinder_Collide`: when the cylinder centre is within the
  rectangle (or on the dividing values where neither side nor end case
  applies) it returns 0 although `BoxCylinder_Overlap` reported overlap: no
  contact is made.
- **Q-1554** Box–cylinder tests use the X–Z plane only: heights are ignored,
  the box orientation is its forward row flattened, and the contact point is
  at the box centre's height.
- **Q-1555** Wall loops run while `i` < `count` − 1 in u32: a wall with 0
  vertices would loop about 4 billion times over unrelated memory. Wall
  data always has vertices; the engine may assert.
- **Q-1556** No closing edge: walls are tested as open polylines (edges
  `i`→`i`+1 only) even when not flagged "open".
- **Q-1557** `BoxWall_Collide`: the contact point's height is always the
  box centre's height; a vertex contact uses the wall vertex itself (not
  displaced).
- **Q-1559** `BoxWall_Collide` uses the candidate vertex list left in the
  single shared handler object by the latest `BoxWall_Overlap`; for an
  open wall, or when Overlap returned early (centre inside), the list is
  whatever was last gathered (cleared to 0 entries at the start of every
  closed-wall Overlap; left as is by open-wall Overlaps). It holds at most
  8 vertices; further ones are dropped.
- **Q-1561** `Edge2D_Intersect`: the parallel test uses the unnormalized
  dot product against 0.00001; it returns −1.0 and leaves `*sOut`
  unwritten, so callers must reject `t` ≤ 0 before reading `s` (they do).
- **Q-1575** `CylinderCylinder_Collide`: the contact point is the centre
  of cylinder 1 plus `n`·`r1`, where `n` points from cylinder 2 towards
  cylinder 1, so the point lies on the far side of cylinder 1, not
  between the two. Its y is cylinder 1's centre y. The engine keeps it.
- **Q-1576** `CylinderCylinder_Collide`: the separation direction drops
  y, so the contact never accounts for height (one cylinder above another
  still gets a horizontal push).
- **Q-1577** `CylinderWall_Overlap`, open wall: an edge counts as
  touching whenever the signed distance to its infinite line is below the
  radius, including any negative distance (centre behind the line) and
  any position beyond the edge's ends. So the test is true almost
  everywhere behind any edge; `CylinderWall_Collide` then decides.
- **Q-1578** `CylinderWall_Collide`, closed wall: a corner hit sets
  the depth and normal unconditionally, so a later shallower corner
  overrides an earlier deeper edge or corner.
- **Q-1579** `CylinderWall_Collide`: the contact point is the
  cylinder centre pushed by the depth along the normal (not a point on
  the wall or on the cylinder surface).
- **Q-1580** `AabbGeom_DebugDraw` builds a matrix and discards it: kind 3
  geoms draw nothing in the debug view.

## Open questions

- `physWorld` creation and the object classes of kinds 0–2 (vtables
  `0x89E9EF0`, `0x89EA0B0`) are outside this page; the meaning of object
  slots 1, 12, 15 and 22 is inferred from their use here (12 = world
  matrix, 15 = inverse, per the pair dispatcher).
- What `DebugTri_Add`'s three words mean (perhaps colour and flags) and who draws
  the list.
- The joint vector set by `World_AddJoint` is the push-out vector from the
  handler's Collide; its consumer (the solver) is outside this page.
- Outside functions with provisional names: `Body_Init`,
  `Body_BoundsContain`, `Body_ContainsPoint`, `List_SetCursor?`,
  `List_Current?`, `List_Next?`, `Joint_Set?`, `Groups_Allowed?`,
  `GroupMatrix_Init?`, `PairSet_Construct?`, `PairSet_Destroy?`,
  `PairSet_Add?`, `PairSet_Remove?`, `PairSet_RemoveObject?`,
  `PairSet_GetNth?`, `World_SegmentTestBody`, `Ray_PlaneParam?`,
  `Grid_HeightAt`.
- `refA`/`refB` are copies of each collision object's field 0x10, which
  some object classes fill from their position at update time; whether it
  is the previous-frame position (making `n` the relative motion) should
  be checked.
- `invA`/`invB` come from vtable offset 0x80 and `matA`/`matB` from 0x68;
  the code treats the former as world-to-box and the latter as box-to-world
  (Overlap uses the same pair). Confirm with the object class pages.
- `Ray_PlaneParam?` is outside this batch; its behaviour is
  given inline above.
- Coefficients 0x08 / 0x0C of the shape data are presumably friction and
  restitution; check against their users.
- `Grid_HeightAt` ([shapes.md](shapes.md)): parameters 3–6 (normal out, three scratch
  words, one preset to −1 each call, one to 0 once) and the last argument 0
  are not studied; the name is a guess from use (returns the ground height
  under a point). Shape type 14 is assumed to be a ground/terrain shape.
- Shape type 12 ("point") and 13 ("wall") are named from how these
  handlers use them; their own classes are outside this page.
- Surface values A and B (shape 0x08 / 0x0C) are probably friction and
  bounce; confirm with the contact solver.
- The dispatcher passes each object's 16-byte vector at object offset 0x10
  as "position"; `BoxWall_Collide` is the only handler here that reads it.
- What the two shape surface values at 0x08 and 0x0C are (friction and
  bounce are likely); which shape types 2, 9, 13 are in the data (box,
  vertical cylinder, wall wall).
- `CylinderWall_Collide` mixes `pos1` (geom 0x10) for edge tests and
  the matrix translation for corner tests; check that they are always
  equal for cylinders.
- Outside functions: `Body_Init` ([collision.md](collision.md)).

## Derived from

- The original executable's code for the functions listed (their
  `Original:` lines), the virtual tables at 0x89EA2C0–0x89EA620 and the
  pair-handler set-up and dispatch functions that call them (outside this
  page), read on the research side.
- No tests on the running game yet; see the quirks for what to check.
