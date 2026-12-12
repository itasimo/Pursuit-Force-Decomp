# `.inp` compiled config trees

Tool: `tools/inp2txt.py`

## Purpose and location

These are compiled designer config scripts. Each is a tree of named groups, and each group holds a list of `key = value` string pairs. There are 15 files under `USRDIR/Data/`, for example:

- `Missions.inp`, `MissionUnlocks.inp`, `Race.inp`, `RaceUnlocks.inp`, `RankUnlocks.inp`
- `CaseData.inp`, `AttackPattern.inp`, `Surfaces.inp`, `TimeTrial.inp`, `GameData.inp`
- `Frontend/VehicleSelect/VehicleStats.inp`

## General

- Little-endian.
- No compression.
- Every pointer is an absolute file offset. A pointer of 0 means none: no next node, no child, or no pairs. A string pointer of 0 becomes `""` in the tool.
- All values are stored as text: `"true"`, `"0.4"`, `"Freeway01"` and so on. There are no typed values.
- Checked on all 15 files:
  - Nodes and strings start on 4-byte boundaries.
  - File sizes are multiples of 4.
  - Nodes and strings are interleaved, not in separate sections.

## Header

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 1 | u8 | Version, 1. The tool checks it. |
| 0x01 | 3 | — | Not used. Contents vary: `23 23 23` (`###`) in 11 files, otherwise leftover text. |
| 0x04 | 4 | u32 | Offset of the root group, always 8. The tool checks it. |

## Group node (20 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Parent group. The tool reads it but does not use it. Checked: it always matches the actual parent, and is 0 for the root. |
| 0x04 | 4 | u32 | Next sibling group |
| 0x08 | 4 | u32 | Name string |
| 0x0C | 4 | u32 | First child group |
| 0x10 | 4 | u32 | First key/value pair |

## Pair node (12 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Next pair in the same group |
| 0x04 | 4 | u32 | Key string |
| 0x08 | 4 | u32 | Value string |

## Strings

- NUL-terminated 8-bit strings. The tool decodes them as Latin-1.
- Each is padded to a 4-byte boundary. The padding bytes are not zeroed: they are `#` (0x23) or leftover text.

## Traversal

1. Start at the group at offset 8. In all 15 files the root has no siblings.
2. For each group:
   1. Follow its pair list to the end (singly linked through `next`).
   2. Recurse into its first child, then that child's siblings.
   3. Move on to the next sibling.
3. The tool raises an error if a group is visited twice (a loop) or a pointer is outside the file.

Keys do not have to be unique within a group. For example, `Race.inp` repeats `Route` several times.

The file stores pairs and child groups as two separate lists. Their relative order in the original source text cannot be recovered; the tool prints pairs first.

## Worked example (`Race.inp`, checked with Python)

```
0000  01 23 23 23 08 00 00 00  00 00 00 00 00 00 00 00   .###............
0010  1C 00 00 00 24 00 00 00  00 00 00 00 4D 61 69 6E   ....$.......Main
0020  00 23 23 23 08 00 00 00  00 00 00 00 38 00 00 00   .###........8...
0030  00 00 00 00 40 00 00 00  52 6F 75 74 65 73 00 52   ....@...Routes.R
0040  4C 00 00 00 58 00 00 00  60 00 00 00 ...
```

| Node | Fields | Meaning |
|---|---|---|
| Root group at 0x08 | parent 0, next 0, name 0x1C, child 0x24, pairs 0 | Name 0x1C = `Main` |
| Group at 0x24 | parent 0x08, next 0, name 0x38, child 0, pairs 0x40 | Name 0x38 = `Routes` |
| Pair at 0x40 | next 0x4C, key 0x58, value 0x60 | `Route = Freeway02` |

The tool prints:

```
Main {
    Routes {
        Route = Freeway02
        ...
```

## Unknown / not understood

- Bytes 0x01–0x03 of the header: apparently garbage, not used.
- The parent pointer is redundant for reading. It is not known whether the game uses it.
- The order in which the compiler placed nodes and strings is not documented. It is not needed for reading.
