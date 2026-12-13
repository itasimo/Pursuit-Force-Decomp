# Zones

A level can define **zones**: spheres in the world that switch groups of
level objects on and off. A zone that follows an entity moves with it. This
page specifies how zones are loaded from a level and what the operations on
them do. *When* the game tests and switches zones during play is part of the
level update spec (not written yet).

## Data

Zones come from the level's chunk of **type 0x22**. The level's chunk
directory (to be specified with the level format) maps a chunk type to an
offset from the start of the level data, plus a version number. Only
**version 1** is accepted. With any other version, or no such chunk, the level
has no zones.

Zone chunk layout (offsets from the chunk start):

| Offset | Size | Meaning |
|--------|------|---------|
| 0x00 | 4 | number of zones `N` (unsigned) |
| 0x04 | 12 | unused by the zone code |
| 0x10 | N × 0x30 | the zone records |

Zone record (0x30 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | float[4] | centre (x, y, z, w); see the open questions for w |
| 0x10 | s32 | disabled: non-zero means the zone never contains anything |
| 0x14 | float | radius squared |
| 0x18 | u32 | mask: 0 means any; otherwise the zone only responds to queries that share at least one bit with it |
| 0x1C | u32 | offset of the zone's object references, **from the chunk start** |
| 0x20 | u32 | number of object references |
| 0x24 | s32 | followed entity number, or −1 for a fixed centre |
| 0x28 | u8 | active flag (written at run time) |
| 0x29 | 7 bytes | padding |

Object reference (u32, at the offset given in the record, one after
another):

| Bits | Meaning |
|------|---------|
| 31 | 1: entity, 0: level object |
| 0–30 | entity number (bit 31 set) or level-object index (bit 31 clear) |

## Loading

```
load zones (level):
    chunk = level chunk of type 0x22
    if there is no such chunk, or its version is not 1:
        leave the zone table as it was          [quirk Q-002]
        stop
    zones = the N records of the chunk
    for each zone in zones, in order:
        for each of its object references, in order:
            if bit 31 is set: resolve it to entity (reference AND 0x7FFFFFFF)
            else:             resolve it to level object (reference AND 0x7FFFFFFF)
        zone.objects = the resolved list
```

The game resolves references in place, so each reference is resolved only
once per load. The engine may build a separate list.

## Unloading

```
unload zones:
    if the zone table is empty: stop
    for each zone: zone.objects = empty, its count = 0
    the zone table becomes empty
```

A separate reset empties the table without touching any zone. When it runs
belongs to the level update spec.

## Contains

```
zone contains (zone, position, query mask) -> yes/no:
    if zone.disabled is non-zero: no
    if zone.mask != 0 and (zone.mask AND query mask) == 0: no
    if zone.followed entity >= 0:
        centre point = that entity's current position     [quirk Q-003]
    else:
        centre point = position
    d = centre point - zone.centre                        [exact: per component, float]
    yes if squared length of d <= zone.radius squared     [exact: <=, boundary inclusive]
```

## Activate and deactivate

```
activate (zone):
    zone.active = 1
    for each object of the zone, in order:
        if the object is not switched on: switch it on

deactivate (zone):                                        [quirk Q-004]
    zone.active = 0
    for each object of the zone, in order:
        switch it off
```

"Switched on", "switch on" and "switch off" are each object's own on/off
behaviour (the object spec, not written yet, defines them per object kind).

## Quirks

- **Q-002, load keeps a stale table.** Loading a level without a valid zone
  chunk doesn't clear the zone table. Zones from the previous level stay in
  the table until "unload zones" runs.
- **Q-003, followed zones ignore the position asked about.** When a zone
  follows an entity, "contains" measures from the *entity's* position to the
  zone's stored centre. The position passed in is ignored. The stored centre
  doesn't move with the entity.
- **Q-004, deactivate isn't symmetric.** Activate switches on only objects
  that are off. Deactivate tells every object to switch off, including ones
  already off, so an object's switch-off behaviour can run twice.

## Open questions

- Whether "squared length" uses 3 or 4 components (does the w of both
  points count?). It needs a test on the original with a non-zero w.
- What "the level's chunk directory" looks like on disk; that belongs to the
  level format page.

## Derived from

The research side studied `func_08800000`–`func_088003A4` (the zone module at
the start of the game code) and the vector helpers it calls. The chunk layout
comes from that code and hasn't been checked against level files yet.
