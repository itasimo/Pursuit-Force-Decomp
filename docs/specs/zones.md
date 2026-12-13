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

```
zone.objects = none
zone.objectCount = 0
```

### Zone_Activate (zone)

Original: func_0880000C

```
zone.active = 1
for i = 0 .. zone.objectCount - 1:                       [exact: index order]
    object = zone.objects[i]
    if object.IsOn() == 0:                               (object method, slot 0x10)
        object.SetState(1)                               (object method, slot 0x08)
```

`IsOn` and `SetState` are virtual methods of each object kind (object page).
`zone.objectCount` is read again before every pass, so a change made by a
method call during the loop takes effect.

### Zone_Deactivate (zone)

Original: func_088000C0

```
zone.active = 0
for i = 0 .. zone.objectCount - 1:                       [exact: index order]
    zone.objects[i].SetState(0)                          [quirk Q-004]
```

### Zone_Contains (zone, position, queryMask) -> 0/1

Original: func_08800144

```
if zone.disabled != 0: return 0
if zone.mask != 0 and (zone.mask AND queryMask) == 0: return 0
if zone.followEntity >= 0:                               (signed comparison)
    p = Entity_GetPosition(zone.followEntity)            [quirk Q-003]
    d = Vec_Sub(p, zone.centre)
else:
    d = Vec_Sub(position, zone.centre)
return 1 if Vec_LengthSq(d) <= zone.radiusSq else 0      [exact: <= on floats]
```

`Vec_Sub` and `Vec_LengthSq` are the vector helpers (math page), which
define precision and the number of components.

### Zones_Reset ()

Original: func_08800200

```
zoneTable = none
zoneCount = 0
zoneAux = 0
```

### Zones_Idle ()

Original: func_0880021C

Does nothing. It exists as a function and is called (see its callers); the
engine keeps an empty function so the calling code mirrors the original.

### Zones_Load (level)

Original: func_08800224

```
chunk = Level_FindChunk(level, 0x22)
if chunk exists and chunk.version != 1: chunk = none
if chunk is none: return                                 [quirk Q-002]
base = level data start + chunk.offset
zoneCount = u32 at base + 0x00
zoneTable = the records at base + 0x10
for i = 0 .. zoneCount - 1:                              [exact: order]
    zone = zoneTable[i]
    refs = base + zone.objects                           (file offset → address)
    zone.objects = refs
    for j = 0 .. zone.objectCount - 1:
        r = refs[j]
        if bit 31 of r is set:
            refs[j] = Entity_Get(r AND 0x7FFFFFFF)
        else:
            refs[j] = address of level object (r AND 0x7FFFFFFF)
```

The original converts the data in place (offsets and references become
addresses), so loading the same chunk twice would corrupt it. The engine may
keep resolved data separately, as long as the results seen by every other
function are the same.

### Zones_Unload ()

Original: func_088003A4

```
if zoneCount == 0: return
for i = 0 .. zoneCount - 1:
    Zone_ClearObjects(zoneTable[i])
zoneCount = 0
```

`zoneTable` itself is left pointing at the old records (they belong to the
level data). Only `zoneCount` says the table is empty.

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
