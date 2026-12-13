# Textures: `.pspptx` and embedded textures

Tool: `tools/pspptx2png.py` (standalone files, and `--scan` for textures embedded in other files).

Sources of truth, in order: the tool's code; checks run against the game files (marked
"verified"); the tool's docstring. Unknowns are listed at the end.

## Where the files live

Standalone `.pspptx` files (488 in the USA release) live under `USRDIR/Data/`, mostly in
`Frontend/` (360), `OSD/` (76), `Effects/` (27), `Loading/`, `Vehicles/`, `Characters/`,
`MemoryCard/` and `Data/PSP.pspptx`.

The same 32-byte texture header also appears **embedded** inside model files (`.pspp3d`,
`.psppve`, `.pob`, `.pspl3d`, `.chpsp`, `land.pspchunk`) and inside `.stf` mission bundles
(see [stf.md](stf.md)).

## Container vs hardware

| Part | Origin |
|---|---|
| 32-byte header, offsets, tag word | Bigbig custom container |
| Pixel format numbers (3/4/5), palette format (3), swizzled pixel layout, RGBA8888 palette entries | Standard PSP GE (same values as `GE_TFMT_*` / `GE_CMODE_*` in PPSSPP `GPU/ge_constants.h`) |

## Layout of a `.pspptx` file

Little-endian. All offsets are relative to the start of the header (the file start for a
standalone file).

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Offset of pixel data |
| 0x04 | 4 | u32 | Offset of palette (0 if none) |
| 0x08 | 4 | u32 | Fill/tag word. Standalone files: `0xCCCCCCCC` or `0xBCBCBCBC`. Embedded headers may also have `0`. Not used for decoding. |
| 0x0C | 2 | u16 | Width in pixels |
| 0x0E | 2 | u16 | Height in pixels |
| 0x10 | 2 | u16 | Buffer width (row pitch) in pixels |
| 0x12 | 1 | u8 | Pixel format (GE numbering): 3 = RGBA8888 (32 bpp), 4 = CLUT4 (4 bpp indexed), 5 = CLUT8 (8 bpp indexed). Others are rejected. |
| 0x13 | 1 | u8 | Palette colour format: always 3 (RGBA8888) |
| 0x14 | 12 | ? | Unknown, not read by the tool (see Unknowns) |
| 0x20 | ... | | Palette (if any), then pixel data |

Observed layout of all 488 standalone files (verified):

| Format | Count | Palette offset | Pixel offset | File size |
|---|---|---|---|---|
| 5 (CLUT8) | 348 | 0x20 (256 x 4 = 0x400 bytes) | 0x420 | exactly 0x420 + pitch*h |
| 4 (CLUT4) | 133 | 0x20 (16 x 4 = 0x40 bytes) | 0x60 | exactly 0x60 + pitch*h/2 |
| 3 (RGBA8888) | 7 | 0 | 0x20 | exactly 0x20 + pitch*h*4 |

In every standalone file pitch == width. All dimensions are powers of two: the smallest seen is
32x16, the most common 64x64 and the largest 512x512.

### Derived sizes

```
bpp        = {3: 32, 4: 4, 5: 8}[format]
row_bytes  = pitch * bpp / 8
pixel_size = row_bytes * height
palette    = 16 entries (format 4) or 256 entries (format 5), 4 bytes each
```

### Palette

Each entry is 4 bytes in memory order R, G, B, A (the GE's ABGR8888 as a little-endian u32).
The tool copies the bytes directly into RGBA output; alpha is not rescaled.

### Indexed pixels

- CLUT8: one byte per pixel = palette index.
- CLUT4: two pixels per byte; the **low nibble is the left (even x) pixel**, the high nibble the
  right (odd x) pixel.

### Swizzle (standard PSP layout)

Pixel data is always stored swizzled (the tool's `--linear` switch only exists for debugging).
The image, viewed as `height` rows of `row_bytes` bytes, is cut into blocks of **16 bytes x 8
rows**. Blocks are stored one after another, left to right, then top to bottom (block rows of 8
lines). Inside a block, the 8 rows of 16 bytes are stored consecutively.

```
for by in 0, 8, 16, ... < height:          # block row
  for bx in 0 .. row_bytes/16 - 1:         # block column
    for r in 0..7:                         # row inside block
      linear[(by+r)*row_bytes + bx*16 : +16] = swizzled[src : src+16]; src += 16
```

Rows past `height` inside the last block row are skipped (the source still advances).
The block is 16 bytes wide regardless of format, so it covers 4 pixels at 32 bpp, 16 at 8 bpp
and 32 at 4 bpp. Only the first `width` pixels of each row are written to the PNG.

## Embedded textures (`--scan`)

Embedded textures use the same 32-byte header. They differ only in what the two offsets are
relative to. `find_embedded()` scans every 4-byte-aligned position for a plausible header:

- format in {3,4,5}, palette format == 3, tag word in {0, `0xCCCCCCCC`, `0xBCBCBCBC`}
- width and height in {8, 16, 32, 64, 128, 256, 512}; `width <= pitch <= 1024`
- pixel offset a multiple of 16

Two placements are recognised:

1. **Standalone layout** (header-relative offsets): palette offset == 0x20 and pixel offset
   == 0x20 + palette size, and the pixels fit in the file. This is how a `.pspptx` stored in a
   `.stf` bundle looks (it is a whole file copied into the bundle, see [stf.md](stf.md)).
2. **Chunk-relative layout** (inside model chunks): offsets are relative to the start of the
   containing model chunk (chunk starts come from `psp3d2obj.chunk_bases()`, see
   [models.md](models.md#chunks)). The pixel and palette ranges must fit inside that chunk, an
   indexed format must have a non-zero palette offset, and the header must not lie inside its
   own pixel data.

Example (verified): in `Data/Effects/GunFlashAssaultRifle.pspp3d` the chunk starts at 0 and a
header at 0x1440 reads

```
40 04 00 00  40 00 00 00  00 00 00 00  40 00 40 00  40 00 05 03 ...
pix=0x440    pal=0x40     tag=0        64 x 64      pitch 64, CLUT8, pal fmt 3
```

so the palette is at chunk+0x40 and the pixels at chunk+0x440.

Note: in a `.pspp3d`/`.pspl3d` chunk the header at chunk+0x04 points to a list of these
texture headers (see [models.md](models.md#chunk-header-observed)); the scanner does not use it.

### Noise filter

Some headers (in character LOD chunks) carry offsets relative to a different chunk (LOD0) and
decode to garbage. After decoding, the scanner computes the mean colour difference between
horizontal neighbours on sampled rows; results with a value >= 35 are discarded as noise. This
is a heuristic, not a format property.

Output names: `FILE_texNNN_OFFSET.png` (OFFSET = header offset in the, possibly
decompressed, file, hex). `.stf` files are gunzipped first (via `psp3d2obj.load`).

## Unknown / not understood

- **0x14..0x1F** (12 bytes). Not read by the tool. The docstring says they "look like GE CLUT
  load parameters", which is a guess. Observed values in the 488 standalone files (verified):
  - 0x14 u32: `0x00000100`, or `0x01010100` in 8 CLUT4 files
  - 0x18 u32: `0x800` (CLUT8), `0x400` (CLUT4), `0x2000` (RGBA8888), and `0x401` in the 8 files
    above. So byte 0x19 equals the bits per pixel in every file.
  - 0x1C u32: always `0x00000107`
- The meaning of the tag word (`0xCC..`, `0xBC..` or 0). It looks like fill bytes from the
  exporter; nothing depends on it.
- Pixel formats 0-2 (16-bit GE formats) and DXT formats are not handled. None were seen in the
  standalone files. The embedded-texture scan cannot find them because it only accepts formats 3/4/5.
- Mipmaps: no mip levels are read. No header field is known to give a mip count.
- If `row_bytes < 16` (for example a 4 bpp texture 8 px wide), the unswizzle loop has zero block
  columns and the output is blank. Such textures were not seen.
- Palette format is assumed to be RGBA8888. Other values are not checked by `decode()`, and the
  scanner rejects them.
