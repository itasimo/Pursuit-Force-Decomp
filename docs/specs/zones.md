# Zones

A level can define **zones**: spheres in the world that switch groups of
level objects on and off. A zone that follows an entity moves with it. This
page has one entry per original function of the zone system. *When* the
game calls them during play belongs to the pages of their callers.

## Data

### Zone chunk

Zones come from the level's chunk of **type 0x22** (see
`Level_FindChunk`, level page). Its layout, as offsets from the chunk start:

| Offset | Size | Meaning |
|--------|------|---------|
| 0x00 | 4 | number of zones `N` (unsigned) |
| 0x04 | 12 | unused by the zone code |
| 0x10 | N × 0x30 | the zone records |

### Zone record (0x30 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | float[4] | centre | x, y, z, w |
| 0x10 | s32 | disabled | non-zero: the zone never contains anything |
| 0x14 | float | radiusSq | radius squared |
| 0x18 | u32 | mask | 0: any query; otherwise only queries sharing a bit |
| 0x1C | u32 | objects | in the file: offset of the object references from the chunk start; after loading: the address of the resolved list |
| 0x20 | u32 | objectCount | number of object references |
| 0x24 | s32 | followEntity | entity number, or −1 for a fixed centre |
| 0x28 | u8 | active | set by `Zone_Activate`/`Zone_Deactivate` |
| 0x29 | 7 bytes | | padding |

### Object reference (u32)

| Bits | Meaning |
|------|---------|
| 31 | 1: entity, 0: level object |
| 0–30 | entity number (bit 31 set) or level-object index (bit 31 clear) |

A level object is an element of the level's object array, 0xA0 bytes each
(level page).

### Zone system globals

| Name | Meaning |
|------|---------|
| zoneTable | the loaded zone records, or none |
| zoneCount | number of zones in `zoneTable` (u32) |
| zoneAux | a third value reset with the table; no function on this page reads it |

## Functions

### Zone_ClearObjects (zone)

Original: func_08800000

- **Description:** empties a zone's object list.
- **Inputs:** `zone`, a zone record.
- **Output:** none.
- **Reads / changes:** writes `zone.objects` and `zone.objectCount`.
- **Behaviour:**
  1. Set `zone.objects` to none (null).
  2. Set `zone.objectCount` to 0.

### Zone_Activate (zone)

Original: func_0880000C

- **Description:** marks a zone active and switches on each of its objects
  that is currently off.
- **Inputs:** `zone`, a zone record.
- **Output:** none.
- **Reads / changes:** writes `zone.active`; reads `zone.objects` and
  `zone.objectCount`; calls two methods on each object.
- **Behaviour:**
  1. Set `zone.active` to 1.
  2. Go through the object list by index, from 0 upwards, while the index is
     below `zone.objectCount` (an unsigned comparison). **[exact]** The count
     is read again before every pass, so a change made by a method call
     during the loop takes effect.
  3. For each object, call its `IsOn` method (object method slot 0x10). If
     it returns 0, call its `SetState` method (slot 0x08) with 1. If it
     returns anything else, do nothing for that object.

`IsOn` and `SetState` are virtual methods of each object kind (object page).

### Zone_Deactivate (zone)

Original: func_088000C0

- **Description:** marks a zone inactive and tells every one of its objects
  to switch off.
- **Inputs:** `zone`, a zone record.
- **Output:** none.
- **Reads / changes:** writes `zone.active`; reads `zone.objects` and
  `zone.objectCount`.
- **Behaviour:**
  1. Set `zone.active` to 0.
  2. Go through the object list by index as in `Zone_Activate`, step 2.
  3. For each object, call its `SetState` method with 0, without first
     checking whether it is on. **[quirk Q-004]**

### Zone_Contains (zone, position, queryMask) -> 0 or 1

Original: func_08800144

- **Description:** tells whether a point is inside a zone, for a query that
  carries a mask of bits.
- **Inputs:** `zone`, a zone record; `position`, a world position (a vector
  of 4 floats); `queryMask`, a u32.
- **Output:** 1 if inside, else 0.
- **Reads / changes:** reads the zone's fields and, for a followed zone, the
  entity's position. Changes nothing.
- **Behaviour:**
  1. If `zone.disabled` is non-zero, the result is 0.
  2. If `zone.mask` is non-zero and has no bit in common with `queryMask`,
     the result is 0.
  3. Choose the point to measure from. If `zone.followEntity` is 0 or more
     (a signed comparison, so −1 means "none"), take the position of that
     entity (`Entity_GetPosition`), ignoring `position`. **[quirk Q-003]**
     Otherwise take `position`.
  4. Compute the difference between that point and `zone.centre` with the
     vector subtraction helper, and its squared length with the squared
     length helper (math page; they fix the precision and the number of
     components).
  5. The result is 1 if the squared length is less than **or equal to**
     `zone.radiusSq` **[exact]**, else 0.

### Zones_Reset ()

Original: func_08800200

- **Description:** forgets any loaded zones.
- **Inputs / output:** none.
- **Reads / changes:** writes `zoneTable`, `zoneCount`, `zoneAux`.
- **Behaviour:**
  1. Set `zoneTable` to none, `zoneCount` to 0 and `zoneAux` to 0.

### Zones_Idle ()

Original: func_0880021C

- **Description:** does nothing.
- **Behaviour:** none. It exists in the original and is called, so the
  engine keeps an empty function where the callers expect it.

### Zones_Load (level)

Original: func_08800224

- **Description:** finds the level's zone chunk and prepares its zones for
  use, turning the file's offsets and references into direct references.
- **Inputs:** `level`, the loaded level.
- **Output:** none.
- **Reads / changes:** reads the level's chunk directory; writes `zoneTable`
  and `zoneCount`; rewrites each zone's `objects` field and each object
  reference in the chunk data.
- **Behaviour:**
  1. Look up the chunk of type 0x22 (`Level_FindChunk`, level page).
  2. If there is no such chunk, or its version is not 1, stop here without
     changing anything else. **[quirk Q-002]**
  3. The chunk data starts at the level data plus the chunk's offset. Set
     `zoneCount` to the u32 at its start and `zoneTable` to the records that
     begin 0x10 bytes in.
  4. For each zone, in table order **[exact]**:
     1. The zone's `objects` field holds an offset from the chunk data
        start. Replace it with the location it points to (the start of
        that zone's reference list).
     2. For each of the zone's `objectCount` references, in order: if bit 31
        is set, replace the reference with the entity whose number is in the
        lower 31 bits (`Entity_Get`); otherwise, replace it with the level
        object whose index is in the lower 31 bits (the level's object
        array, 0xA0 bytes per object).

The original rewrites the data in place, so loading the same chunk twice
would corrupt it. The engine may keep the resolved references separately, as
long as every other function sees the same results.

### Zones_Unload ()

Original: func_088003A4

- **Description:** empties every zone's object list and marks the table
  empty.
- **Inputs / output:** none.
- **Reads / changes:** reads `zoneTable`; writes each zone's list fields and
  `zoneCount`.
- **Behaviour:**
  1. If `zoneCount` is 0, stop.
  2. Otherwise, for each zone from first to last, call `Zone_ClearObjects`.
  3. Set `zoneCount` to 0. `zoneTable` keeps pointing at the old records (they
     belong to the level data); only `zoneCount` says the table is empty.

## Quirks

- **Q-002, load keeps a stale table.** `Zones_Load` on a level without a
  valid zone chunk returns without touching `zoneTable`/`zoneCount`, so the
  previous level's zones stay until `Zones_Unload` or `Zones_Reset` runs.
- **Q-003, followed zones ignore the position asked about.** When a zone
  follows an entity, `Zone_Contains` measures from the *entity's* position
  to the zone's stored centre; the `position` argument is ignored, and the
  stored centre doesn't move.
- **Q-004, deactivate isn't symmetric.** `Zone_Activate` switches on only
  objects that report off; `Zone_Deactivate` calls `SetState(0)` on every
  object, including ones already off.

## Open questions

- Number of components in `Vec_LengthSq` (3 or 4): math page.
- `Level_FindChunk`, `Entity_Get`, `Entity_GetPosition`: level and entity
  pages.

## Derived from

The functions named on each entry. The chunk layout comes from that code and
hasn't been checked against level files yet.
