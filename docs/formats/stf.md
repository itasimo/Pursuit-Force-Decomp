# `.stf` "STuF" bundles (mission packs)

Tools: `tools/psp3d2obj.py` (`load()`, models) and `tools/pspptx2png.py --scan` (textures).

**Scope of tool knowledge.** The tools only **gunzip** an `.stf` file, then scan the whole
decompressed buffer for model chunks and texture headers, as for any other model file. They do
not parse the bundle header or directory. Everything in the "Layout" section below comes from
inspecting the real files (verified on all 79 bundles). None of it is used by the tools.

## Where the files live

- `USRDIR/Data/missionspp/<Level>/Mission.stf`, `Race.stf`, `TimeTrial.stf` (not every level
  has all three)
- `USRDIR/Data/StaticData.stf`

79 bundles in total. Each one is a single file containing everything one mission (or the static
game data) loads: models, vehicles, characters, textures, animations, effects, sounds, scripts.

## Container vs hardware

The whole bundle format is Bigbig's own container. The files inside are the game's ordinary
asset files, copied byte for byte (see below). Their formats are described in
[models.md](models.md) and [textures.md](textures.md).

## Compression

Every `.stf` on disk is a plain **gzip** stream (`1F 8B`). `psp3d2obj.load()` decompresses any
file that starts with `1F 8B`. No other compression layer was seen.

## Layout (decompressed, little-endian)

```
0x00            header (16 bytes)
0x10            file data, contiguous, each file 16-byte aligned
dir_offset      directory: count x 276-byte entries, ends exactly at EOF
```

### Header

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | char[4] / u32 | Magic: the bytes `"FuTS"`, which is `'STuF'` read as a little-endian u32 |
| 0x04 | 4 | u32 | Directory offset (equals the end of the file data) |
| 0x08 | 4 | u32 | Same value as 0x04 in all 79 bundles. Which field is "data end" and which is "directory offset" is unknown. |
| 0x0C | 4 | u32 | Entry count (90..171 observed) |

### Directory entry (276 = 0x114 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x000 | 260 | char[260] | Original path, NUL-terminated and zero-padded, backslash separators, mixed case (e.g. `Data\Weapons\Rocket.pspp3d`, `DATA\EFFECTS\...`) |
| 0x104 | 4 | u32 | Offset of the file data (from the start of the decompressed bundle) |
| 0x108 | 4 | u32 | Stored size, rounded up to a multiple of 16 |
| 0x10C | 4 | u32 | 0 in all entries |
| 0x110 | 4 | u32 | 0 in all entries |

Properties checked on all 10,966 entries:

- Entries are in offset order. The first is at 0x10.
- Each file starts exactly where the previous one's stored size ends (no gaps). The last one
  ends exactly at the directory offset.
- All offsets and sizes are multiples of 16.
- Where the same path exists as a loose file under `USRDIR`, the stored bytes equal the loose
  file exactly, or the loose file plus fewer than 16 zero bytes of padding (2,622 cases).
- Some entries have no loose counterpart, for example `.msp`, `.plt`, `.psppvs`, and some
  `.pspptx`, `.pspp3d`, `.anp` and `.inp` files. Whether the copies of one path in different
  bundles are identical was not checked.

Entry types across all bundles, by extension (count): `pspptx` 2746, `pspppprt` 1839, `anp` 1500,
`pspp3d` 1013, `inp` 616, `psppve` 596, `eva` 547, `vbf` 547, `chpsp` 480, `pph` 279,
`cam` 234, `vib` 228, `vdb` 78, `msp` 78, `plt` 78, `pob` 60, `psppvs` 33, `pspppfnt` 5,
`png` 4, `dat` 2, `asp` 2, `pspptb` 1. Only the model and texture types are understood by the
tools.

### Example (verified): `Data/missionspp/City01/Mission.stf`

```
00000000  46 75 54 53 D0 56 A4 00 D0 56 A4 00 82 00 00 00   "FuTS", dir 0xA456D0 (x2), 130 entries
00000010  60 00 00 00 20 00 00 00 CC CC CC CC 00 01 80 00   first file = a .pspptx header
          00 01 04 03 ...                                    (256x128, CLUT4)
```

Decompressed size 0xA4E2F8 = 0xA456D0 + 130 x 0x114. Entry 0 is
`Data\Frontend\Options\PSPController.pspptx`, at offset 0x10, size 0x4060 (= 0x60 header and
palette + 128 x 128 bytes of 4-bit pixels).

## How the tools treat a bundle

- **Models** (`psp3d2obj.py`): the decompressed buffer is treated as one file.
  - Embedded `.pspp3d`/`.pspl3d` chunks are found by their `0xCC` tag.
  - Embedded `.psppve` copies are found by their `0xB0` block header (see
    [models.md](models.md#1-chunks)).
  - Because every embedded file starts 16-byte aligned at its directory offset, the bases found
    this way equal the embedded files' start offsets.
  - Embedded `.pob` copies have no marker and get no chunk base of their own.
  - Output: one `Mission.stf.obj`, plus `Mission.stf_alt.obj` for alternate (slot 1-3) parts.
    Object names carry the chunk index, not the original path.
- **Textures** (`pspptx2png.py --scan`): an embedded `.pspptx` is a whole file copy, so its
  offsets are header-relative ("standalone layout" in
  [textures.md](textures.md#embedded-textures---scan)). Textures inside embedded models use
  chunk-relative offsets.
- The directory would give exact file boundaries and names. Using it would replace the
  heuristic chunk detection and let output be named per asset. The tools do not do this yet.

## Unknown / not understood

- Header 0x04 vs 0x08: always equal. Their separate purposes are unknown.
- Directory entry words 0x10C and 0x110: always 0.
- Whether the game reads entries by path, by index or by offset.
- The formats of most entry types (`pspppprt`, `anp`, `inp`, `eva`, `vbf`, `pph`, `cam`, `vib`,
  `vdb`, `msp`, `plt`, `psppvs`, ...): they are not covered by these tools.
