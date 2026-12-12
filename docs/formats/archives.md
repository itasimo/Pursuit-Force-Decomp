# PAK archives (`ALL.PAK`, `MusicPSP.pak`)

Tool: `tools/pak_extract.py` (Python port of the QuickBMS script `Pursuit Force.bms`, Dave, 2019).

## Purpose and location

Uncompressed file containers in `PSP_GAME/USRDIR/`:

| Archive | Entries | Size | Content |
|---|---|---|---|
| `ALL.PAK` | 1626 (0x65A) | 1 321 682 294 bytes | Paths under `Data\...` |
| `MusicPSP.pak` | 44 (0x2C) | 27 743 744 bytes | `Music\*.at3` (the same tracks as the loose `Music/` folder) |

Entry counts and sizes were checked against a full copy of the game.

## General

- Little-endian.
- No compression or encryption. The tool copies `size` bytes from `offset` unchanged.
- All offsets are absolute file offsets, except name offsets (see below).
- In both archives, every data offset is a multiple of 0x800 (2048). Checked on real files; the tool does not depend on it.

## Layout

```
0x0000            header (0x8C bytes)
0x008C            entry table, N x 16 bytes
0x008C + 16*N     name table (NUL-terminated strings)
...               zero padding
first data offset file data, each entry at its own 0x800-aligned offset
```

### Header (0x8C bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | char[4] | Magic `"\x02PAK"` (`02 50 41 4B`). The tool checks it. |
| 0x04 | 4 | u32 | N, the number of entries |
| 0x08 | 4 | u32 | Not read by the tool. In both archives it equals the name table size rounded up to 4 (ALL.PAK: 0xEEE4 for 0xEEE2 bytes of names; MusicPSP.pak: 0x46C for 0x469). |
| 0x0C | 0x80 | — | Not read by the tool. Starts with a NUL-terminated Windows build path (`C:\Workdir\Game03_SCEA\...`), followed by bytes that look like leftover memory. |

### Entry (16 bytes, N of them, starting at 0x8C)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Data offset (absolute) |
| 0x04 | 4 | u32 | Data size in bytes |
| 0x08 | 4 | u32 | Unknown. The tool ignores it. It is 0x0012F740 in every entry of both archives. |
| 0x0C | 4 | u32 | Name offset, relative to the start of the name table (`0x8C + 16*N`) |

### Name table

- Starts right after the entry table at `0x8C + 16*N`.
- NUL-terminated 8-bit strings. The tool decodes them as Latin-1.
- Paths use backslashes, e.g. `Data\Sounds\Speech\M1_US.VDB`. The tool converts them to `/`. It rejects empty names, `..` components and drive letters.
- The table has no count or size field of its own; each entry points into it. The tool reads `max(name offset) + 512` bytes, which is enough to cover the longest last name.

## Ordering (observed in both archives)

- In index order, name offsets and data offsets both increase.
- Names are not alphabetically sorted. For example, `MusicPSP.pak` starts with `M9_Briefing_US.at3` and then `M10_...`.
- The last entry ends exactly at the end of the file.
- Space between the name table and the first file, and between files, is zero padding up to the next 0x800 boundary.
- One large gap: `ALL.PAK` has about 0x18F12E95 bytes not referenced by any entry, starting at 0x20BED16B. The sampled regions inside it are all zeros.

## Worked example (`ALL.PAK`, checked with Python)

```
00000000  02 50 41 4B 5A 06 00 00  E4 EE 00 00 43 3A 5C 57   .PAKZ.......C:\W
```

- N = 0x65A = 1626. The entry table is at 0x8C; the name table is at 0x8C + 1626*16 = 0x662C.
- Entry 0 is `(0x15800, 0xCF4, 0x12F740, 0x0)`. Its name is at 0x662C + 0: `Data\CommonStaticDataList_JAPAN.dat`. Its data is the 0xCF4 bytes at 0x15800, the first 0x800 boundary after the name table, which ends at 0x1550E.

## Streaming note

The tool can read a PAK member directly from a `.zip`. It does this by extracting in ascending offset order in a single forward pass. If the name-table read has already moved past the first file, it reopens the member. This happens with `MusicPSP.pak`: it reads up to 0x34C + 0x44C + 512, which is past the first file at 0x800.

## Unknown / not understood

- Header 0x08: probably the name table size padded to 4. This is inferred from both archives; neither tool uses it.
- Header 0x0C–0x8B: build path plus apparently uninitialised bytes. Not parsed.
- Entry field 0x08: constant 0x0012F740, meaning unknown (`MISC1` in the BMS script, `_unk` in the tool).
- The ~400 MB unreferenced zero region in `ALL.PAK`.
