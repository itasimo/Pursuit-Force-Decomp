# Bitmap fonts (`.pspppfnt`)

Tools: `tools/font2png.py`, which uses `find_embedded` and `decode` from `tools/pspptx2png.py` for the atlas textures.

## Purpose and location

`USRDIR/Data/Fonts/*.pspppfnt`, 40 files. Each file holds glyph atlas texture(s), a glyph table and a character map.

| Fonts | Codes | Atlas pages | Name string |
|---|---|---|---|
| `Common`, `Font_Small`, `Font_Main_Small`, `Font_Speech`, `Font_DigitalNumbers` | 256 (8-bit) | 1 | `Common`, `Small`, `Small2`, `Speech`, `DigitalNumbers` |
| `Font_JP_*` (FE, M1–M30, Race, TT) and `Font_Korean` | 0x10000 | 2–4 | `Unicode` |

## General

- Little-endian.
- No compression.
- All pointers are absolute file offsets. This includes the pixel and palette offsets in the embedded texture headers: checked on `Common` and `Font_JP_M10`.

## File header

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | T, offset of the texture list |
| 0x04 | 4 | u32 | O. The font info block starts at O − 0x20. |
| 0x08 | 4 | f32 | 1.0. Docstring: "scale / spacing". |
| 0x0C | 4 | f32 | 0.0 |
| 0x10 | 4 | f32 | 1.5 |
| 0x14 | 0x0C | — | Not used by the tool. Observed: `00 01 00 CC` followed by `45` x8. |
| 0x20 | — | — | Atlas page 0 palette and pixels, in observed files (see below) |

The three floats are 1.0, 0.0 and 1.5 in all 40 files.

## Observed overall layout

Observed on `Common` and `Font_JP_M10`. The tool does not depend on it.

```
0x00   file header
0x20   page 0 palette (RGBA8888 x16 for 4-bit)
0x60   page 0 swizzled pixels
...    page 0 texture header (32 bytes)
...    [page k palette, pixels, header] for further pages
T      texture list
T+0x10 glyph records
...    kerning table (optional)
...    character map
...    font name string, padded
...    unknown 20 bytes
O-0x20 font info block (0x28 bytes, ends at end of file)
```

## Texture list (at T)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| T+0x00 | 4 | u32 | Page count |
| T+0x04 | 4 | u32 | Pointer to an array of `count` u32 pointers, one per page, each pointing to a 32-byte texture header |
| T+0x08 | 8 | — | Zero in the files checked |

font2png reads this list and decodes each page with base 0 (all offsets are file offsets).

Each texture header is the standard 32-byte `.pspptx` header described in `pspptx2png.py`:

- pixel offset, palette offset, tag, width, height, pitch, format and palette format;
- pixels are swizzled in PSP 16-byte x 8-row blocks.

Formats seen in the fonts:

- 4 = 4-bit indexed: all 8-bit fonts except `Font_Speech`, and all pages except the last in the JP/Korean fonts;
- 5 = 8-bit indexed: `Font_Speech`, and the last page of every JP/Korean font.

Page sizes seen: 512x512, 512x256, 256x256, 256x128, 128x64.

## Font info block (at O − 0x20, 0x28 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| +0x00 | 4 | u32 | ncodes, the number of character map entries: 0x100 or 0x10000 |
| +0x04 | 4 | u32 | Pointer to the glyph records. Always T + 0x10 in the files checked. |
| +0x08 | 4 | u32 | Pointer to the kerning table, or 0. Non-zero only in `Common`, `Font_Main_Small` and `Font_Speech`. |
| +0x0C | 16 | u32[4] | 0 |
| +0x1C | 4 | u32 | Pointer to the character map (ncodes x u16) |
| +0x20 | 4 | u32 | 1. This is the u32 that O points to. Meaning unknown. |
| +0x24 | 4 | u32 | Docstring: "end". Always equals `charmap + 2*ncodes` in the files checked. It points at the NUL-terminated font name (e.g. `Common`, `Unicode`). |

## Kerning table

An array of 4-byte entries. Each glyph owns a run of them, given by its
kerning count and first index (glyph fields 0x10 and 0x12):

| Offset | Size | Type | Meaning |
|--------|------|------|---------|
| 0x00 | 1 | u8 | Code of the character that follows |
| 0x01 | 1 | s8 | Adjustment added between the two characters |
| 0x02 | 2 | – | Not read by the game |

(How the game uses it: `FontFace_Kerning`,
[../specs/ini-glow-font.md](../specs/ini-glow-font.md).)

## Glyph count

There is no explicit count field. The tool computes it as `(next − glyphs) / 24`, where `next` is the smallest of the kerning table pointer and `charmap` that lies after `glyphs`. Examples: `Common` has 154 glyphs; `Font_JP_FE` has 935.

## Glyph record (24 bytes)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | f32 | u0, left texture coordinate (0..1) |
| 0x04 | 4 | f32 | v0, top |
| 0x08 | 4 | f32 | u1, right |
| 0x0C | 4 | f32 | v1, bottom |
| 0x10 | 2 | u16 | Number of kerning entries for this glyph. |
| 0x12 | 2 | u16 | Index of this glyph's first kerning entry. |
| 0x14 | 4 | u32 | Atlas page index |

To get pixel coordinates, the tool multiplies u and v by the page width and height and rounds.

The kerning count and index are 0 in every glyph of the JP/Korean fonts, `Font_Small` and `Font_DigitalNumbers`. They are non-zero in `Common`, `Font_Main_Small` and `Font_Speech` (count up to 24, index up to 351).

## Character map

- `ncodes` u16 entries. Entry c is the glyph index for character code c.
- 0xFFFF means unmapped; the tool skips any index ≥ glyph count.
- For the 256-code fonts, the code is a byte of the game's 8-bit text encoding (see `text.md`).
- For the 0x10000-code fonts, the code is a UTF-16 code unit (Unicode), as in the `_U` string tables. Verified on `Font_JP_M10`: codes 0x30 (`0`), 0x41 (`A`) and U+3042 (hiragana a) map to exactly those glyphs in the atlas. Further evidence:
  - the font name string is `Unicode`;
  - `Font_JP_FE` maps e.g. 0x0041 (`A`) and U+3042 (hiragana a);
  - all but 2 of the 926 distinct characters in `FEC_JP_U.dat` (0x20 and 0x23) have a glyph.

## Worked example (`Common.pspppfnt`, checked with Python)

```
00000000  84 00 01 00 74 13 01 00  00 00 80 3F 00 00 00 00
00000010  00 00 C0 3F 00 01 00 CC  45 45 45 45 45 45 45 45
```

1. T = 0x10084 and O = 0x11374, so the info block is at 0x11354. The file is 0x1137C bytes long, so the block ends exactly at the end of the file.
2. Texture list at 0x10084: count 1, list at 0x10080. That list holds one header pointer, 0x10060. The header there is a 512x256 4-bit texture with palette at 0x20 and pixels at 0x60. The pixels take 512*256/2 = 0x10000 bytes and end at 0x10060, the header.
3. Info block: ncodes 0x100, glyphs 0x10094, extra 0x10F04, charmap 0x11120, then 1, then 0x11320. At 0x11320 is the string `Common`.
4. Glyph count = (0x10F04 − 0x10094) / 24 = 154.

## Unknown / not understood

- Header 0x08–0x13 (three floats): the exact meaning is unknown.
- Header 0x14–0x1F: unknown.
- The info block's +0x20 field, always 1.
- The 20 bytes between the 32-byte name field and the info block, e.g. `9A 00 00 00 07 00 00 00 26 00 00 00 FE FF FF FF 87 00 00 00` in `Common`.

## Fixed tool issue: first atlas page of the JP/Korean fonts

font2png now reads the texture list (see above) and decodes every page with file-relative offsets. Before that it found the pages by scanning, which went wrong as described below; rendering page 0 of `Font_JP_M10` both ways confirmed it (scan: noise; texture list: the glyph atlas).

`find_embedded` treats a header as standalone (offsets relative to the header itself) when its palette offset is 0x20, its pixel offset is 0x20 + palette size, and the data fits inside the file.

- In `Common`, page 0's header (pal 0x20, pix 0x60) fails the fit check, so it falls back to base 0, which is correct.
- In all 34 JP/Korean fonts, page 0's header at 0x20060 passes the fit check. It is decoded with base 0x20060, i.e. pixels at 0x200C0.

The file-relative reading is the consistent one:

- Page 0's pixels at 0x60 end exactly at the header (0x20060).
- In `Font_JP_M10`, the next page's palette starts at 0x20080, and its header uses file-relative offsets (pal 0x20080, pix 0x20480).

So the scan decoded page 0 of these fonts from the wrong bytes.
