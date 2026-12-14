# Collision: bodies, shapes, pair tests and world queries

The game's collision system keeps a **collision world** (one global object)
holding **bodies**. A body is placed in the world, belongs to a collision
group, and usually carries a **shape** (the geometry tested against). This
page covers the part of the system that sits around the world object: the
thin "service" functions the rest of the game calls (ground height queries,
group masks, contact lists, terrain options), the body base class and its
methods, the relocation of collision data loaded from files, the tables of
**pair handlers** (shape type × shape type tests) and **segment handlers**
(segment × shape type tests), and the methods of the "pyramid" shape
(shape type 3). The world object's own functions, the broad phase, the
handlers themselves and the terrain code are on other pages; they are named
here with provisional names ending in `?`.

One entry per original function. *When* the game calls them belongs to the
pages of their callers.

## Data

All floats are IEEE single precision; vectors are 4 floats (x, y, z, w);
matrices are 4×4 floats, row-major, acting on row vectors, with the
translation in the last row (bytes 0x30–0x3F). See [math.md](math.md).

### Class tables (virtual methods)

Bodies, shapes and handlers are objects with a class table. Each slot of a
class table is 8 bytes: a signed 16-bit adjustment added to the object's
address to form the `this` passed to the method, then the method's address.
In every class used on this page the adjustment is 0. "Call slot N of X"
means: take X's class table, call the method in the slot at byte offset N,
passing X first. A body keeps its class table pointer at byte 0x4C; shapes
and handlers keep it at byte 0.

### The collision world (global)

One global points at the world object (created outside this page). Fields
used here:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x2C | ptr | the group table: one u32 bit mask per group; bit `j−1` of the word for group `i` says whether groups `i` and `j` collide (groups are numbered from 1) |
| 0x138 | f32 | a world value read by `Coll_GetWorldValue138` (written outside this page) |
| 0x13C | ptr | the contact list: 32-byte records |
| 0x140 | u32 | number of contacts in the list |
| 0x144 | u32 | capacity of the contact list |
| 0x17C | f32 | a world value read by `Coll_GetWorldValue17C` (written outside this page) |

### Body (base class)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | link0 | world list link (cleared by `Body_ResetLinks`) |
| 0x04 | ptr | link1 | world list link (cleared by `Body_ResetLinks`) |
| 0x08 | ptr | world | the world the body is in, or 0 |
| 0x0C | ptr | shape | the body's shape, or 0. In data loaded from a file it is an offset from the start of the loaded block until relocated. |
| 0x10 | vec4 | position | |
| 0x20–0x34 | 6 × s32 | endpoints | the body's entries in the broad phase's sorted lists: min x, max x, min y, max y, min z, max z; −1 when not registered |
| 0x38 | s32 | group | collision group (1-based) |
| 0x3C | s32 | id | the body's id, reported by queries; −1 = none |
| 0x40 | u8 | — | cleared at construction |
| 0x41 | u8 | touched | set to 1 by `Body_ContainsPoint` on a hit |
| 0x42 | u8 | — | cleared at construction |
| 0x43 | u8 | shapeNotOwned | 1: the body does not delete its shape when destroyed |
| 0x44 | s32 | kind | body class: 1 dynamic, 2 static, 3 trigger, 4 a fourth class (see below) |
| 0x48 | s32 | serial | a number from a running counter, given at construction |
| 0x4C | ptr | classTable | |

Kinds and their class tables: kind 1 "dynamic" (the base layout plus a
second matrix block at 0x50, a transform matrix at 0x90, its inverse at
0xD0, physics state up to 0x180 bytes; byte 0x168 "simulating", byte 0x169
a mode flag, both read by the dynamic body's step method); kind 2 "static"
(transform matrix at 0x50, 0xD0 bytes); kind 3 "trigger" (0x60 bytes: a box
with position at 0x10 and half-size at 0x50; or 0xF0 bytes with a shape);
kind 4 (class table only known by address).

Body class table slots used on this page:

| Slot | Method |
|------|--------|
| 0x08 | destroy (this, flags); base: `Body_Destroy` |
| 0x10 | relocate (this, base); every class: `Body_RelocateShape` |
| 0x18 | saved size (this) → bytes |
| 0x20 | save copy (this, destination, base) |
| 0x30 | transform changed (this) |
| 0x48 | get bounds for the broad phase (this, min, max) |
| 0x50 | per-frame update (this) |
| 0x60 | the method broadcast by `Coll_BroadcastBodies` |
| 0x68 | get transform matrix (this, out matrix) |
| 0x80 | get inverse transform matrix (this, out matrix) |
| 0xA0 | probe ground (this, point, out ground record) → bool; base: `Body_ProbeGround` |
| 0xA8 | segment touches bounds (this, a, b) → bool; base: `Body_SegmentHitsBounds` |
| 0xB0 | segment against terrain (this, a, b); base: `Body_SegmentTerrain` |
| 0xB8 | get bounding box (this, min, max); base: `Body_GetBounds` |

A global **serial counter** (u32, set to 0 by the collision start-up code
outside this page) numbers bodies as they are constructed.

### Shape

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | class table |
| 0x04 | u16 | shape type, 1–15 |
| 0x06 | u16 | a value copied into contact records (material) |
| 0x10.. | | type-specific |

Shape class table slots used here: 0x08 destroy (this, flags), 0x10
relocate (this, base), 0x18 saved size, 0x20 save copy. The pyramid's
methods are listed at `Pyramid_GetBounds` and after.

Shape types that have a class (set by `Shape_Relocate`): 1, 2, 3 (pyramid),
7, 9, 10, 13, 14 (world-space terrain), 15 (positioned terrain). Types 4, 5,
6, 8, 11 and 12 have none; type 12 is used only as "a point" by
`Body_ContainsPoint`.

**Pyramid (type 3)** fields: 0x10 vec4 face normal `n` (in the shape's
space), 0x20 f32 base half-width `r` (along local x and z), 0x24 f32 height
`h` (along local y; the base is at y = 0, the apex at y = `h`).

### Ground record (0x50 bytes)

Filled by ground probes.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | vec4 | ground normal |
| 0x10 | f32 | x of the probed point |
| 0x14 | f32 | ground height (y) |
| 0x18 | f32 | z of the probed point |
| 0x40 | f32 | depth: point y − ground height |
| 0x44 | u32 | packed hit: low 16 bits `lo`, high 16 bits `hi` (terrain cell / triangle numbers) |
| 0x48 | ptr/s32 | the body hit (in/out: seeded by the caller) |
| 0x4C | s32 | a search hint (in/out: the caller passes the previous value, the terrain code updates it) |

### Handler tables

| Name | Type | Meaning |
|------|------|---------|
| pairHandlers | ptr[16][16] | pair handler for shape types (row, column), row ≤ column; 0 = no test |
| segmentHandlers | ptr[16] | segment handler for each shape type; 0 = none |
| meshSegmentHandler | ptr | the single handler used by `Coll_SegmentVsMesh` |

A pair handler's class table: slot 0x08 overlap test, slot 0x10 contact
generation. A segment handler's: slot 0x08 quick test, slot 0x10 detailed
test filling a hit record.

Pair handlers created by `Coll_CreatePairHandlers` (all 4-byte objects
holding only a class table, except (2, 13), 0x28 bytes): (1,1), (1,2),
(1,3), (1,12), (1,13), (1,14), (2,2), (2,9), (2,12), (2,13), (2,14),
(3,12), (9,9), (9,13). Segment handlers: types 1, 2, 3, 7, 10, 13, 14.

### Terrain options (globals)

| Name | Type | Default | Set by |
|------|------|---------|--------|
| worldOrigin | vec4 | from start-up | `Coll_SetOrigin` |
| terrainOptionA | u8 | 0 | `Coll_SetTerrainOptionA` |
| terrainOptionB | u8 | 1 (start-up) | `Coll_SetTerrainOptionB` |
| terrainOptionC | u8 | 1 (start-up) | `Coll_SetTerrainOptionC` |
| terrainTolerance | f32 | 0 | `Coll_SetTerrainTolerance` |
| terrainHitFlag | u8 | 0 | written by the terrain query code; read by `Coll_TerrainHitFlag` |

All are read by the terrain query code (outside this page).

## Functions

### Body_SetSimulating (body)

Original: func_0896DD48

- **Description:** marks a dynamic body as taking part in the simulation.
- **Inputs:** `body`, a dynamic body.
- **Output:** none.
- **Reads / changes:** byte 0x168 of the body.
- **Behaviour:**
  1. Set byte 0x168 to 1.

### Body_ClearSimulating (body)

Original: func_0896DD54

- **Description:** takes a dynamic body out of the simulation.
- **Inputs:** `body`, a dynamic body.
- **Output:** none.
- **Reads / changes:** byte 0x168.
- **Behaviour:**
  1. Set byte 0x168 to 0.

### Body_IsSimulating (body) -> flag

Original: func_0896DD5C

- **Description:** reads the simulating flag.
- **Inputs:** `body`, a dynamic body.
- **Output:** u8, byte 0x168 (zero-extended).
- **Reads / changes:** reads byte 0x168.
- **Behaviour:**
  1. Return byte 0x168.

### Body_SetModeFlag (body, value)

Original: func_0896DD64

- **Description:** sets the dynamic body's mode flag at 0x169.
- **Inputs:** `body`; `value`, only its low 8 bits are used.
- **Output:** none.
- **Reads / changes:** byte 0x169.
- **Behaviour:**
  1. Store the low 8 bits of `value` at byte 0x169.

### DynBody_SetTransform (body, matrix)

Original: func_0896DD70

- **Description:** sets a dynamic body's transform, updates its inverse and
  tells the body it moved.
- **Inputs:** `body`, a dynamic body; `matrix`, 16 floats.
- **Output:** none.
- **Reads / changes:** the matrix at 0x90 and the inverse at 0xD0.
- **Behaviour:**
  1. Copy the 16 floats of `matrix` to 0x90–0xCF of the body.
  2. Call `DynBody_RefreshInverse(body)`, which sets the matrix at 0xD0 to
     `Mat_InverseRigid` of the matrix at 0x90.
  3. Call slot 0x30 of the body (transform changed).

### Body_SetMatrix50 (body, matrix)

Original: func_0896DE74

- **Description:** copies a 4×4 block into the body at 0x50 (for a static
  body its transform; for a dynamic body its second matrix block).
- **Inputs:** `body`; `matrix`, 16 floats.
- **Output:** none.
- **Reads / changes:** bytes 0x50–0x8F of the body.
- **Behaviour:**
  1. Copy the 16 floats to 0x50–0x8F. Nothing else.

### Body_GetMatrix50 (body, out)

Original: func_0896DF3C

- **Description:** the reverse of `Body_SetMatrix50`.
- **Inputs:** `body`; `out`, room for 16 floats.
- **Output:** none (writes `out`).
- **Reads / changes:** reads 0x50–0x8F.
- **Behaviour:**
  1. Copy the 16 floats at 0x50 into `out`.

### Body_SetVectorD0 (body, v)

Original: func_0896E004

- **Description:** copies a 4-float vector into the body at 0xD0 (the first
  row of the block there).
- **Inputs:** `body`; `v`, 4 floats.
- **Output:** none.
- **Reads / changes:** 0xD0–0xDF.
- **Behaviour:**
  1. Copy the 4 floats to 0xD0–0xDF.

### Coll_UpdateBodies ()

Original: func_0896E03C

- **Description:** runs the per-frame update of every body in the world.
- **Inputs:** none.
- **Output:** none.
- **Reads / changes:** the world global; whatever the bodies' updates do.
- **Behaviour:**
  1. Call `World_UpdateBodies(world)`, which calls slot 0x50 of each body
     in the world's body list, in list order.

### Coll_BroadcastBodies (a, b, c, d)

Original: func_0896E05C

- **Description:** calls one method (slot 0x60) on every body of the world
  with the same arguments.
- **Inputs:** four arguments passed through unchanged (their meaning
  belongs to the slot 0x60 methods); two float arguments, also passed
  through unchanged.
- **Output:** none.
- **Reads / changes:** the world global.
- **Behaviour:**
  1. Call `World_BroadcastBodies(world, a, b, c, d)` (same float
     arguments), which calls slot 0x60 of each body in list order with
     these arguments.

### Coll_GroundHeight (point, hint, body) -> height

Original: func_0896E08C

- **Description:** the height of the ground under a point, searching every
  collision group.
- **Inputs:** `point`, vec4; `hint`, address of an s32 search hint, or 0;
  `body`, address of a word receiving the body hit (used only when `hint`
  is not 0).
- **Output:** f32, the ground height, or −100000.0 when nothing is found.
- **Reads / changes:** `*hint`, `*body`.
- **Behaviour:**
  1. Prepare a ground record. If `hint` is not 0, seed its hint (0x4C) with
     `*hint` and its body (0x48) with `*body`. If `hint` is 0, seed them
     with −1 and 0, and from here on use two local words in place of
     `*hint` and `*body` (so `body` is ignored) **[quirk Q-1206]**.
  2. Call `World_ProbeGround(world, point, record, group mask 0xF)`.
  3. If it returns non-zero: store the record's hint into `*hint` and its
     body into `*body`; return the record's height (0x14).
  4. Otherwise store −1 into `*hint` and 0 into `*body`; return −100000.0.

### Coll_GroundHeightEx (point, normal, hint, body, hi, lo) -> height

Original: func_0896E134

- **Description:** like `Coll_GroundHeight`, also giving the ground normal
  and the packed hit numbers.
- **Inputs:** `point`, vec4; `normal`, vec4 written; `hint`, `body` as in
  `Coll_GroundHeight` (`body` used only when `hint` is not 0); `hi`, `lo`,
  addresses of u32s or 0.
- **Output:** f32 height, or −100000.0.
- **Reads / changes:** `*normal`, `*hint`, `*body`, `*hi`, `*lo`.
- **Behaviour:**
  1. Seed the record as in `Coll_GroundHeight` step 1.
  2. Call `World_ProbeGround(world, point, record, 0xF)`.
  3. On a hit: copy the record's normal (4 floats) to `normal`; store the
     record's hint and body into `*hint` and `*body`; if `hi` is not 0
     store the packed hit shifted right by 16 (unsigned) into `*hi`; if
     `lo` is not 0 store its low 16 bits into `*lo`; return the record's
     height.
  4. On a miss: set `normal` x, y, z to 0.0, 1.0, 0.0 (w unchanged); store
     −1 into `*hint`, 0 into `*body`; leave `*hi` and `*lo` unchanged;
     return −100000.0 **[quirk Q-1206]**.

### Coll_GroundHeightAlt (point, normal, option) -> height

Original: func_0896E268

- **Description:** a ground height query through the world's second probe
  function, giving the normal.
- **Inputs:** `point`, vec4; `normal`, vec4 written; `option`, passed
  through to the probe (meaning on the world's page).
- **Output:** f32 height, or −100000.0.
- **Reads / changes:** `*normal`.
- **Behaviour:**
  1. Prepare a ground record with hint −1 and body 0.
  2. Call `World_ProbeGroundAlt(world, point, record, 0xF, option)`.
  3. On a hit copy the record's normal (4 floats) to `normal` and return the
     record's height.
  4. On a miss set `normal` x, y, z to 0.0, 1.0, 0.0 (w unchanged) and
     return −100000.0.

### Coll_FindBodyAt (point, group) -> id

Original: func_0896E314

- **Description:** finds a body whose shape contains a point.
- **Inputs:** `point`, vec4; `group`, the querying group.
- **Output:** s32, the id of the first such body, or −1.
- **Reads / changes:** see `World_FindObject`.
- **Behaviour:**
  1. Return `World_FindObject(world, point, group)`. That function walks
     the world's trigger list and, for each body whose group collides with
     `group`, for which `Body_BoundsContain` and then `Body_ContainsPoint`
     are true, returns the body's id; −1 when none.

### Coll_CreateTrigger (shape, halfSize) -> body

Original: func_0896E33C

- **Description:** creates a trigger body: a plain box when no shape is
  given, otherwise a body using the given shape.
- **Inputs:** `shape`, a shape or 0; `halfSize`, vec4 address or 0 (used
  only when `shape` is 0).
- **Output:** the new body, or 0 if memory ran out.
- **Reads / changes:** the heap.
- **Behaviour:**
  1. If `shape` is 0: allocate 0x60 bytes with `Heap_Alloc(16, 0x60)`. If
     that gives 0 return 0. Otherwise construct a box trigger in it with
     `AabbGeom_Construct(body, no position, halfSize)` (position (0, 0, 0),
     half-size copied from `halfSize` or (1, 1, 1) when 0; kind 3) and
     return it.
  2. Otherwise: allocate 0xF0 bytes with `Heap_Alloc(16, 0xF0)`. If that
     gives 0 return 0. Otherwise construct a shape trigger with
     `ShapeTrigger_Init?(body, shape)` (kind 3, shape set) and return it.

### Body_PlaceAndRefresh (body, position, vector50)

Original: func_0896E3E8

- **Description:** moves a trigger body and updates its place in the broad
  phase.
- **Inputs:** `body`; `position`, vec4 address or 0; `vector50`, vec4
  address or 0 (for a box trigger, its half-size).
- **Output:** none.
- **Reads / changes:** body 0x10–0x1F, 0x50–0x5F; the broad phase.
- **Behaviour:**
  1. If `position` is not 0, copy its 4 floats to 0x10.
  2. If `vector50` is not 0, copy its 4 floats to 0x50.
  3. Call `AabbGeom_UpdateBroadphase(body)` (gets the body's box through its slot
     0x48 and re-registers it with the broad phase), even when both were 0.

### Body_Place (body, position, vector50)

Original: func_0896E47C

- **Description:** steps 1–2 of `Body_PlaceAndRefresh` without the
  broad-phase update.
- **Inputs, Reads / changes:** as `Body_PlaceAndRefresh`, without the broad
  phase.
- **Output:** none.
- **Behaviour:**
  1. If `position` is not 0, copy its 4 floats to 0x10.
  2. If `vector50` is not 0, copy its 4 floats to 0x50.

### Body_GetVector50 (body, out)

Original: func_0896E4FC

- **Description:** reads the vector at 0x50 (a box trigger's half-size).
- **Inputs:** `body`; `out`, vec4.
- **Output:** none (writes `out`).
- **Reads / changes:** reads 0x50–0x5F.
- **Behaviour:**
  1. Copy the 4 floats at 0x50 to `out`.

### Shape_Delete (shape)

Original: func_0896E534

- **Description:** destroys a shape and frees its memory.
- **Inputs:** `shape`, or 0.
- **Output:** none.
- **Reads / changes:** the shape; the heap.
- **Behaviour:**
  1. If `shape` is 0, do nothing.
  2. Otherwise call slot 0x08 of the shape with flags 3 (destroy and free).

### Coll_ContactCount () -> count

Original: func_0896E56C

- **Description:** the number of contacts the world recorded.
- **Inputs:** none.
- **Output:** u32, world field 0x140.
- **Reads / changes:** reads the world global and its 0x140.
- **Behaviour:**
  1. Return the world's contact count.

### Coll_GetContact (index, out) -> found

Original: func_0896E57C

- **Description:** reads one recorded contact.
- **Inputs:** `index`, u32; `out`, a contact description to fill.
- **Output:** the result of `World_GetJoint` (1 if the contact's first
  body is set, else 0).
- **Reads / changes:** see `World_GetJoint`.
- **Behaviour:**
  1. Return `World_GetJoint(world, index, out)`.

### Coll_ClearContacts ()

Original: func_0896E5A4

- **Description:** empties the world's contact list.
- **Inputs:** none.
- **Output:** none.
- **Reads / changes:** see `World_ClearJoints` (sets the contact count to
  0 and resets a second list at world 0x16C).
- **Behaviour:**
  1. Call `World_ClearJoints(world)`.

### Coll_DisableGroupPair (groupA, groupB)

Original: func_0896E5C4

- **Description:** makes two collision groups stop colliding with each
  other (both directions).
- **Inputs:** `groupA`, `groupB`, s32, 1-based group numbers.
- **Output:** none.
- **Reads / changes:** the world's group table.
- **Behaviour:**
  1. Call `GroupTable_Disable?(group table, groupA, groupB)`: in the word
     for `groupA` clear bit `groupB − 1`, then in the word for `groupB`
     clear bit `groupA − 1`.

### Coll_GetWorldValue138 () -> value

Original: func_0896E5F0

- **Description:** reads the world's float at 0x138.
- **Inputs:** none.
- **Output:** f32.
- **Reads / changes:** world 0x138.
- **Behaviour:**
  1. Return the world's float at 0x138.

### Coll_SetWorldPosition (v)

Original: func_0896E600

- **Description:** sets the current world offset used by the terrain code
  relative to `worldOrigin`.
- **Inputs:** `v`, vec4.
- **Output:** none.
- **Reads / changes:** see `Coll_SetOffset`.
- **Behaviour:**
  1. Call `Coll_SetOffset(v)`: it saves the current offset as the previous
     offset, then sets the current offset to `v − worldOrigin`
     (`Vec_Sub`).

### Coll_SetOrigin (v)

Original: func_0896E61C

- **Description:** sets `worldOrigin`.
- **Inputs:** `v`, vec4.
- **Output:** none.
- **Reads / changes:** `worldOrigin`.
- **Behaviour:**
  1. Copy the 4 floats of `v` to `worldOrigin`.

### Coll_SetTerrainOptionA (value)

Original: func_0896E658

- **Behaviour:**
  1. Store the low 8 bits of `value` in `terrainOptionA`.
- **Inputs:** `value`. **Output:** none. **Reads / changes:**
  `terrainOptionA`.
- **Description:** a terrain query switch (its effect belongs to the
  terrain page).

### Coll_SetMeshList (list, count)

Original: func_0896E668

- **Description:** hands the terrain code its list of collision meshes.
- **Inputs:** `list`, address of `count` pointers; `count`, s32.
- **Output:** none.
- **Reads / changes:** see `Water_SetTextures`.
- **Behaviour:**
  1. Call `Water_SetTextures(list, count)` (it copies the pointers into
     its own table, or sets the count to 0 if `list` is 0 or `count` ≤ 0,
     and allocates its work buffers if not yet allocated).

### Coll_ClearMeshList ()

Original: func_0896E684

- **Description:** forgets the terrain mesh list and frees the work buffers.
- **Inputs:** none. **Output:** none.
- **Reads / changes:** see `Water_ClearTextures`.
- **Behaviour:**
  1. Call `Water_ClearTextures()`.

### Coll_TerrainHitFlag () -> flag

Original: func_0896E6A0

- **Description:** reads `terrainHitFlag`.
- **Inputs:** none.
- **Output:** u8 (zero-extended).
- **Reads / changes:** reads `terrainHitFlag`.
- **Behaviour:**
  1. Return `terrainHitFlag`.

### Coll_SetTerrainOptionB (value)

Original: func_0896E6AC

- **Description:** sets `terrainOptionB`.
- **Inputs:** `value`, low 8 bits used. **Output:** none.
- **Reads / changes:** `terrainOptionB`.
- **Behaviour:**
  1. Store the low 8 bits of `value` in `terrainOptionB`.

### Coll_SetTerrainOptionC (value)

Original: func_0896E6BC

- **Description:** sets `terrainOptionC`.
- **Inputs:** `value`, low 8 bits used. **Output:** none.
- **Reads / changes:** `terrainOptionC`.
- **Behaviour:**
  1. Store the low 8 bits of `value` in `terrainOptionC`.

### Coll_GetWorldValue17C () -> value

Original: func_0896E6CC

- **Description:** reads the world's float at 0x17C.
- **Inputs:** none. **Output:** f32.
- **Reads / changes:** world 0x17C.
- **Behaviour:**
  1. Return the world's float at 0x17C.

### Coll_SetTerrainTolerance (value)

Original: func_0896E6DC

- **Description:** sets `terrainTolerance`, a float read alongside
  `terrainOptionC` by the terrain code.
- **Inputs:** `value`, f32. **Output:** none.
- **Reads / changes:** `terrainTolerance`.
- **Behaviour:**
  1. Store `value` in `terrainTolerance`.

### Coll_RelocateWorld (block, base) -> block

Original: func_0896E6E8

- **Description:** turns a collision world image loaded from a file into a
  live world (offsets to pointers, class tables set).
- **Inputs:** `block`, the loaded world image; `base`, the address the
  offsets inside it are relative to.
- **Output:** `block`.
- **Reads / changes:** the whole image (see `ObjectList_Relocate`).
- **Behaviour:**
  1. Call `ObjectList_Relocate(block, base)`. That function makes the body
     table pointer absolute, then for each body makes its pointer absolute
     and constructs it in place by kind exactly as `Body_Relocate` does.
  2. Return `block`.

### Body_Relocate (body, base)

Original: func_0896E710

- **Description:** turns a body loaded from a file into a live object of
  its class, by its `kind`.
- **Inputs:** `body` (never 0 in practice); `base`, the address offsets in
  the data are relative to.
- **Output:** none.
- **Reads / changes:** the body's class table, `serial`, `kind`, shape;
  the serial counter.
- **Behaviour:**
  1. Read `kind` (0x44) as unsigned.
  2. If `kind` is 0 or 5 or more, do nothing **[quirk Q-1204]**.
  3. Otherwise call `Body_Init(body, 0)` (only sets the base class table and
     takes a serial number), then set the class table: kind 1 → dynamic,
     2 → static, 3 → trigger (and store 3 in `kind` again), 4 → the fourth
     class.
  4. Call slot 0x10 of the body (relocate) with `base`; for every class this
     is `Body_RelocateShape`.

### Shape_RelocateEntry (shape, base)

Original: func_0896E894

- **Description:** public entry to `Shape_Relocate`.
- **Inputs:** `shape`; `base`.
- **Output:** none.
- **Reads / changes:** see `Shape_Relocate`.
- **Behaviour:**
  1. Call `Shape_Relocate(shape, base)`.

### Body_SavedSize (body) -> bytes

Original: func_0896E8B0

- **Description:** the number of bytes the body (and its shape) takes when
  saved.
- **Inputs:** `body`. **Output:** the method's result.
- **Reads / changes:** none itself.
- **Behaviour:**
  1. Return slot 0x18 of the body.

### Body_SaveCopy (body, destination, base) -> result

Original: func_0896E8DC

- **Description:** writes a relocatable copy of the body to `destination`.
- **Inputs:** `body`; `destination`; `base`.
- **Output:** the method's result.
- **Behaviour:**
  1. Return slot 0x20 of the body with (`destination`, `base`).

### Shape_SavedSize (shape) -> bytes

Original: func_0896E908

- **Description:** as `Body_SavedSize`, for an object whose class table is
  at offset 0 (a shape).
- **Behaviour:**
  1. Return slot 0x18 of the shape.

### Shape_SaveCopy (shape, destination, base) -> result

Original: func_0896E934

- **Description:** as `Body_SaveCopy` for a shape.
- **Behaviour:**
  1. Return slot 0x20 of the shape with (`destination`, `base`).

### Coll_CreatePairHandlers ()

Original: func_0896E960

- **Description:** builds the table of pair handlers.
- **Inputs:** none. **Output:** none.
- **Reads / changes:** `pairHandlers`; the heap.
- **Behaviour:**
  1. Set all 256 entries of `pairHandlers` to 0.
  2. For each of the following, in this order, allocate the handler with
     `Heap_Alloc(16, size)` (size 4, except 0x28 for (2, 13)); if the
     allocation succeeded store its class table in its first word; store
     the address (or 0) in the entry: (1,1), (1,2), (1,3), (1,14), (1,13),
     (2,2), (2,14), (2,13), (2,9), (9,9), (9,13), (1,12), (2,12), (3,12).
     Each handler has its own class (overlap and contact methods for that
     pair of shape types; on the handlers' page).

### Coll_FreePairHandlers ()

Original: func_0896ECF8

- **Description:** frees the pair handlers.
- **Inputs:** none. **Output:** none.
- **Reads / changes:** the heap.
- **Behaviour:**
  1. For each row 0–15, and within it each column 0–15: if the entry is not
     0, free it with `Heap_Free` through a local copy of the pointer. The
     table entries are **not** cleared and no destructor is called
     **[quirk Q-1200]**.

### Coll_TestPair (bodyA, bodyB)

Original: func_0896ED90

- **Description:** the narrow-phase test of two bodies the broad phase found
  overlapping; records a contact when they touch.
- **Inputs:** `bodyA`, `bodyB`.
- **Output:** none.
- **Reads / changes:** the world's contact list (through
  `World_AddJoint`).
- **Behaviour:**
  1. If either body has no shape, call `World_AddJoint(bodyA's world,
     bodyA, bodyB, (0, 0, 0, unspecified w), 0, 0)` and stop
     **[quirk Q-1203]**.
  2. Get each body's transform (slot 0x68) and inverse (slot 0x80): A's
     transform, B's transform, A's inverse, B's inverse, in that order.
  3. **[exact]** Order the pair by shape type: if B's type is lower than
     A's (unsigned), "first" is B and "second" is A; otherwise (also when
     equal) "first" is A and "second" is B. The handler is
     `pairHandlers[first type][second type]`. Each side's position (0x10,
     4 floats) is copied.
  4. If the handler is 0, stop.
  5. Call the handler's slot 0x08 (overlap) with (first shape, first
     transform, first inverse, second shape, second transform, second
     inverse). If it returns 0, stop.
  6. If first's `kind` is 3 or second's `kind` is 3 (a trigger), stop.
  7. Call the handler's slot 0x10 (contact) with (first shape, first
     transform, first inverse, first position, second shape, second
     transform, second inverse, second position, contact vector out, value
     out 1, value out 2, bodyA's world). If it returns 0, stop.
  8. Call `World_AddJoint(bodyA's world, first, second, contact vector,
     value 1, value 2)`. (That function appends a 32-byte record if the
     count is below the capacity, and does nothing otherwise.)

### Body_ContainsPoint (body, point) -> bool

Original: func_0896F0E8

- **Description:** whether a point is inside the body's shape.
- **Inputs:** `body` (with a shape); `point`, x, y, z used.
- **Output:** 1 inside, 0 not.
- **Reads / changes:** sets `touched` (0x41) to 1 on a hit.
- **Behaviour:**
  1. Take `pairHandlers[shape type][12]` (shape against a point). If it is
     0 return 0.
  2. Get the body's transform (slot 0x68) and inverse (slot 0x80).
  3. Build a 4×4 "point matrix" whose last row is (point.x, point.y,
     point.z, 1.0); its other rows are left unspecified **[quirk Q-1209]**.
  4. Call the handler's slot 0x08 with (shape, transform, inverse, no shape
     (0), the point matrix, no inverse (0)). If it returns 0, return 0.
  5. Set `touched` to 1 and return 1.

### Body_Init (body, full) -> body

Original: func_0896F200

- **Description:** base constructor of a body.
- **Inputs:** `body`; `full`, low 8 bits used: non-zero to clear the fields.
- **Output:** `body`.
- **Reads / changes:** the body; the serial counter.
- **Behaviour:**
  1. Set the class table to the base body class.
  2. If `full` is non-zero: set `group` to 0, `id` to −1, bytes 0x40 and
     0x41 to 0, `shape` to 0, `world` to 0, bytes 0x42 and 0x43 to 0.
  3. Set `serial` to the serial counter, then add 1 to the counter.
  4. Return `body`.

### Body_Destroy (body, flags)

Original: func_0896F254

- **Description:** base destructor (slot 0x08 of the base class and called
  by the subclasses' destructors).
- **Inputs:** `body` or 0; `flags`, bit 0 = free the memory.
- **Output:** none.
- **Reads / changes:** the shape; the heap.
- **Behaviour:**
  1. If `body` is 0, do nothing.
  2. Set the class table to the base body class.
  3. If `shapeNotOwned` (0x43) is 0 and `shape` is not 0, call slot 0x08 of
     the shape with flags 3.
  4. If bit 0 of `flags` is set, free the body with `Heap_Free` (through a
     local copy of the pointer).

### Shape_Relocate (shape, base)

Original: func_0896F2DC

- **Description:** gives a loaded shape the class of its type and lets it
  relocate its own data.
- **Inputs:** `shape`; `base`.
- **Output:** none.
- **Reads / changes:** the shape.
- **Behaviour:**
  1. Read the type (u16 at 0x04). For types 1, 2, 3, 7, 9, 10, 13, 14, 15:
     set the shape's class table to that type's class, then call slot 0x10
     of the shape with `base`.
  2. For any other type (0, 4, 5, 6, 8, 11, 12, or above 15) do nothing
     **[quirk Q-1205]**.

### Body_RelocateShape (body, base)

Original: func_0896F514

- **Description:** slot 0x10 of every body class: makes the shape pointer
  absolute and relocates the shape.
- **Inputs:** `body`; `base`.
- **Output:** none.
- **Reads / changes:** `shape`; the shape.
- **Behaviour:**
  1. If `shape` is 0, do nothing.
  2. Otherwise set `shape` to `shape + base` and call
     `Shape_Relocate(shape, base)`.

### Body_ResetLinks (body)

Original: func_0896F550

- **Description:** clears the run-time links of a body copy (used when a
  body is saved).
- **Inputs:** `body`.
- **Output:** none.
- **Reads / changes:** the body.
- **Behaviour:**
  1. Set the six endpoint indices (0x20–0x34) to −1, `link0` and `link1` to
     0, `serial` to −1 and `shape` to 0.

### Body_BoundsContain (body, point) -> bool

Original: func_0896F588

- **Description:** whether a point lies in the body's bounding box.
- **Inputs:** `body`; `point`.
- **Output:** 1 or 0.
- **Reads / changes:** none.
- **Behaviour:** **[exact]**
  1. Get the box with slot 0xB8 (min, max).
  2. Test x, then z, then y; for each axis fail (return 0) if
     `max < p` or if not `min ≤ p` (so a NaN coordinate fails).
  3. Return 1.

### Body_BoundsContainXZ (body, point) -> bool

Original: func_0896F658

- **Description:** as `Body_BoundsContain`, ignoring height.
- **Behaviour:** **[exact]**
  1. Get the box with slot 0xB8.
  2. Test x, then z, as in `Body_BoundsContain`; return 1 if both pass.

### Body_ProbeGround (body, point, record) -> bool

Original: func_0896F6FC

- **Description:** slot 0xA0 of the base class: finds the ground height of
  a terrain body (shape type 14 or 15) under a point.
- **Inputs:** `body`; `point`, vec4; `record`, a ground record whose hint
  (0x4C) is the caller's hint.
- **Output:** 1 if the terrain reported a cell, else 0.
- **Reads / changes:** the record.
- **Behaviour:**
  1. If the body has no shape, or its type is neither 14 nor 15, return 0.
  2. Type 15 (positioned terrain):
     1. Get the transform (slot 0x68). Let `t` be its last row.
     2. `local` = `point − t` (`Vec_Sub`).
     3. Let `hint` = the record's hint. Call `Water_HeightAt(shape,
        local, normal out, address of hint, address of lo, address of hi,
        1)`; it returns a height `hl`.
     4. **[exact]** `height` = `hl + t.y`.
  3. Type 14 (world-space terrain):
     1. Get the transform (slot 0x68) but do not use it.
     2. Call `Grid_HeightAt(shape, point (copied unchanged), normal out,
        address of hint, address of lo, address of hi, 1)`; `height` is its
        result.
  4. Fill the record: normal (4 floats) at 0x00; 0x10 = point.x, 0x14 =
     `height`, 0x18 = point.z; 0x40 = `point.y − height`; 0x44 = `lo` OR
     (`hi` shifted left 16); 0x48 = `body`; 0x4C = `hint`.
  5. Return 1 if `lo` is not −1 (0xFFFFFFFF), else 0.

### Body_SegmentHitsBounds (body, a, b) -> bool

Original: func_0896F940

- **Description:** slot 0xA8 of the base class: whether segment a–b
  touches the body's bounding box (separating axis test).
- **Inputs:** `body`; `a`, `b`, vec4.
- **Output:** 1 or 0.
- **Reads / changes:** none.
- **Behaviour:** **[exact]** (all `Vec_` helpers from math.md)
  1. Get the box (slot 0xB8): `min`, `max`.
  2. `c` = `(min + max) × 0.5`. `a'` = `a − c`; `b'` = `b − c`.
  3. `m` = `a' + b'`; `d` = `b' − a'`; `M` = |`m`|, `D` = |`d`| per
     component (`Vec4_Abs`).
  4. `e` = `max − min` per component. For x, then z, then y: fail unless
     `M ≤ D + e` (the sum computed as `D + e`).
  5. Halve `e` (`Vec_Scale` by 0.5).
  6. Fail unless |`d.y·a'.z − d.z·a'.y`| ≤ `D.y·e.z + D.z·e.y`.
  7. Fail unless |`d.z·a'.x − d.x·a'.z`| ≤ `D.z·e.x + D.x·e.z`.
  8. Return 1 if |`d.x·a'.y − d.y·a'.x`| ≤ `D.x·e.y + D.y·e.x`, else 0.
  Each product is computed in single precision and the two products then
  subtracted (or added) in the order written. Any NaN fails.

### Body_SegmentTerrain (body, a, b) -> result

Original: func_0896FC10

- **Description:** slot 0xB0 of the base class: segment query against a
  world-space terrain shape.
- **Inputs:** `body`; `a`, `b`, vec4.
- **Output:** the result of `Grid_DebugDrawAt` when it is called;
  otherwise unspecified **[quirk Q-1202]**.
- **Reads / changes:** none itself.
- **Behaviour:**
  1. If the body has no shape or its type is not 14, return (no defined
     result).
  2. Get the transform (slot 0x68); compute `a − t` and `b − t` (`t` its
     last row) into locals that are not used afterwards **[quirk Q-1202]**.
  3. Return `Grid_DebugDrawAt(shape, a, b)` with the original `a`
     and `b`.

### Body_GetBounds (body, min, max)

Original: func_0896FCB8

- **Description:** slot 0xB8 of the base class: the body's box as stored in
  the broad phase.
- **Inputs:** `body` (registered in a world); `min`, `max`, vec4 (x, y, z
  written).
- **Output:** none.
- **Behaviour:**
  1. Call `Sap_GetBounds(world's broad phase (world + 0x10), body,
     min, max)`: each of the six values is read from the broad phase's
     sorted endpoint list of its axis at the body's endpoint index.

### Pyramid_GetBounds (shape, matrix, min, max)

Original: func_0896FCE4

- **Description:** pyramid class slot 0x38: the world box of the pyramid
  placed by `matrix`.
- **Inputs:** `shape`, a pyramid; `matrix`; `min`, `max`, vec4 out.
- **Output:** none.
- **Behaviour:** **[exact]**
  1. `X` = row 0 × `r`; `Y` = row 1 × `h`; `Z` = row 2 × `r` (`Vec_Scale`).
  2. `X` = |`X`|, `Z` = |`Z`| (`Vec4_Abs`); `Y` keeps its signs.
  3. `hi` = `X + Z`; `lo` = −`hi` (x, y, z).
  4. For x, then y, then z: if `Y` < `lo` set `lo` to `Y`; otherwise, if
     not `Y` ≤ `hi`, set `hi` to `Y`.
  5. `min` = row 3 + `lo`; `max` = row 3 + `hi` (`Vec_Add`).

### Pyramid_HalfExtentAlong (shape, matrix, axis) -> half

Original: func_0896FE7C

- **Description:** pyramid slot 0x48: half the width of the pyramid's
  projection onto an axis.
- **Inputs:** `shape`; `matrix`; `axis`, vec4.
- **Output:** f32.
- **Behaviour:** **[exact]**
  1. Call the shape's slot 0x50 (`Pyramid_ProjectOnAxis`) with (`matrix`,
     `axis`, address of `lo`, address of `hi`).
  2. Return `(hi − lo) × 0.5`.

### Pyramid_ProjectOnAxis (shape, matrix, axis, lo, hi)

Original: func_0896FEC8

- **Description:** pyramid slot 0x50: the interval of the pyramid on an
  axis, relative to its origin.
- **Inputs:** `shape`; `matrix`; `axis`; `lo`, `hi`, f32 addresses.
- **Output:** none.
- **Behaviour:** **[exact]**
  1. `X` = |row 0 × `r`|, `Y` = row 1 × `h`, `Z` = |row 2 × `r`|.
  2. `s` = |`Vec_Dot(X + Z, axis)`| **[quirk Q-1201]**; `high` = `s`,
     `low` = −`s`.
  3. `y` = `Vec_Dot(Y, axis)`. If `high` < `y` set `high` to `y`;
     otherwise, if not `low` ≤ `y`, set `low` to `y`.
  4. Store `low` in `*lo` and `high` in `*hi`.

### Pyramid_LocalExtentAlong (shape, direction, lo, hi)

Original: func_0896FFF8

- **Description:** pyramid slot 0x70: the interval of the untransformed
  pyramid on a direction.
- **Inputs:** `shape`; `direction`, vec4; `lo`, `hi`, f32 addresses.
- **Output:** none.
- **Behaviour:** **[exact]**
  1. `high` = `r·|d.x| + r·|d.z|`; `low` = −`high`.
  2. `y` = `h·d.y`. If `high` < `y` set `high` to `y`; otherwise, if not
     `low` ≤ `y`, set `low` to `y`.
  3. Store `low` in `*lo`, `high` in `*hi`.

### PyramidPoint_Overlap (handler, shape, matrix, inverse, shape2, pointMatrix, inverse2) -> bool

Original: func_0897005C

- **Description:** overlap method of the (3, 12) pair handler: whether a
  point is inside a pyramid.
- **Inputs:** `shape`, the pyramid; `inverse`, its inverse transform;
  `pointMatrix`, whose last row is the point. The others are unused.
- **Output:** 1 inside, 0 outside.
- **Behaviour:** **[exact]**
  1. `p` = `Mat_TransformVec4(inverse, last row of pointMatrix)`.
  2. If `p.y` < 0 return 0.
  3. `q` = (|`p.x`|, `p.y − h`, |`p.z`|).
  4. If `Vec_Dot(q, n)` is not ≤ 0, return 0.
  5. `n'` = (0, `n.y`, `n.x`) **[quirk Q-1207]**. Return 1 if
     `Vec_Dot(q, n')` ≤ 0, else 0.

### Coll_CreateSegmentHandlers ()

Original: func_08970174

- **Description:** builds the segment handler table and the mesh segment
  handler.
- **Inputs:** none. **Output:** none.
- **Reads / changes:** `segmentHandlers`, `meshSegmentHandler`; the heap.
- **Behaviour:**
  1. Set the 16 entries to 0.
  2. Allocate each handler with `Heap_Alloc(16, size)` and, if that
     succeeded, store its class table; store the address (or 0), in this
     order: type 1, type 2, type 3, type 7 (size 4 each), type 14 (size 8),
     type 13, type 10 (size 4).
  3. Allocate the mesh segment handler (size 4) the same way and store it
     in `meshSegmentHandler`.

### Coll_FreeSegmentHandlers ()

Original: func_08970388

- **Description:** frees the segment handlers.
- **Behaviour:**
  1. For each of the 16 entries that is not 0, free it with `Heap_Free`
     through a local copy.
  2. Free `meshSegmentHandler` the same way (even if 0; `Heap_Free` of 0 is
     allowed). No pointer is cleared **[quirk Q-1200]**.

### Body_SegmentTest (body, a, b, hit) -> bool

Original: func_08970400

- **Description:** tests segment a–b against the body's shape with the
  segment handler of its type.
- **Inputs:** `body` (with a shape); `a`, `b`, vec4; `hit`, a hit record.
- **Output:** the detailed test's result, or 0.
- **Reads / changes:** `hit`.
- **Behaviour:**
  1. Get the transform (slot 0x68) and inverse (slot 0x80).
  2. Take `segmentHandlers[shape type]`; if 0 return 0.
  3. Call its slot 0x08 with (shape, transform, inverse, `a`, `b`). If 0,
     return 0.
  4. Store the body's `id` at 0x48 of `hit`.
  5. Return its slot 0x10 with (shape, transform, inverse, `a`, `b`,
     `hit`).

### Coll_SegmentVsMesh (mesh, unused1, unused2, a, b, hit) -> result

Original: func_08970540

- **Description:** segment query against a triangle mesh through the mesh
  segment handler.
- **Inputs:** `mesh`; two arguments that are ignored **[quirk Q-1208]**;
  `a`, `b`, vec4; `hit`.
- **Output:** the result of `RayMesh_HitDirect`.
- **Behaviour:**
  1. Return `RayMesh_HitDirect(meshSegmentHandler, mesh, a, b, hit)`.

## Quirks

- **Q-1200, handler tables are freed but not cleared.**
  `Coll_FreePairHandlers` and `Coll_FreeSegmentHandlers` free each handler
  through a local copy of its pointer, so the tables keep pointing at freed
  memory, and no handler destructor runs. Recreating the tables (the create
  functions zero them first) is safe; using them in between is not.
- **Q-1201, pyramid projection uses the absolute value of a sum.**
  `Pyramid_ProjectOnAxis` takes |(|X| + |Z|)·axis| rather than the
  correct |X·axis| + |Z·axis|. With axis components of mixed signs the
  interval is too small. It also ignores the matrix translation.
- **Q-1202, terrain segment method.** `Body_SegmentTerrain` computes the
  segment in the body's frame and then passes the world-space ends; and when
  the shape is missing or not type 14 its result is whatever the result
  register held (undefined). The engine should return 0 there.
- **Q-1203, shapeless bodies always touch.** In `Coll_TestPair`, if either
  body has no shape a contact is recorded at once with vector (0, 0, 0) and
  an unspecified fourth component (engine: 0) and values 0, 0, without the
  trigger check.
- **Q-1204, body kinds 0 and ≥ 5 are not relocated.** `Body_Relocate` leaves
  them untouched: no class table, shape still an offset.
- **Q-1205, some shape types are not relocated.** `Shape_Relocate` does
  nothing for types 4, 5, 6, 8, 11, 12 and others: no class table and the
  shape's own offsets stay unresolved.
- **Q-1206, ground query defaults.** `Coll_GroundHeight(Ex)` ignore the
  `body` address when `hint` is 0; on a miss `Coll_GroundHeightEx` leaves
  the normal's w and `*hi`, `*lo` unchanged.
- **Q-1207, pyramid point test reuses the x slope for z.** The second face
  test uses (0, n.y, n.x): the pyramid is assumed to have the same slope on
  x and z faces, and n.z is not used there.
- **Q-1208, ignored arguments.** `Coll_SegmentVsMesh` drops its second and
  third arguments.
- **Q-1209, partly built point matrix.** `Body_ContainsPoint` passes a
  matrix with only its last row set; the handlers only read that row
  (verified for (3, 12)); the engine may fill the rest with identity.

## Open questions

- Callees outside this page, with provisional names: `DynBody_RefreshInverse`,
  `World_UpdateBodies`, `World_BroadcastBodies`, `World_ProbeGround`,
  `World_ProbeGroundAlt` (and its `option`), `World_FindObject`,
  `World_GetJoint`, `World_ClearJoints`, `ObjectList_Relocate`,
  `World_AddJoint`, `GroupTable_Disable?`, `Coll_SetOffset`,
  `Water_SetTextures`, `Water_ClearTextures`, `AabbGeom_Construct`,
  `ShapeTrigger_Init?`, `AabbGeom_UpdateBroadphase`, `Water_HeightAt`,
  `Grid_HeightAt`, `Grid_DebugDrawAt`, `Sap_GetBounds`,
  `RayMesh_HitDirect`.
- What the world floats at 0x138 and 0x17C, the dynamic body's flag 0x169
  and the terrain options A–C mean (their readers are on other pages).
- The real geometry of shape types 1, 2, 7, 9, 10, 13 (sphere, box,
  capsule…?) and of kind 4 bodies.
- Whether anything uses the result of slot 0xB0 when the shape is not
  type 14 (Q-1202).

## Derived from

The functions named on each entry, the class tables they install (read
from the executable's data to map slots to methods), the shape-type jump
table of `Shape_Relocate`, the world functions that call these entries (read
only to name the fields used), and the collision start-up function (default
values of the terrain options and counters).
