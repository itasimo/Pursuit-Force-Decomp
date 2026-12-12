#!/usr/bin/env python3
"""Export Pursuit Force bitmap fonts (.pspppfnt) as PNG atlases + glyph tables.

Format (little-endian, pointers are file offsets):
  0x00 u32  offset of the texture list: u32 count, u32 pointer to the list
            of texture-header pointers
  0x04 u32  offset O; the font info block starts at O - 0x20:
              u32 ncodes         size of the character map (256 for 8-bit text)
              u32 glyphs         glyph records
              u32 extra          another table or 0 (probably kerning; not decoded)
              u32 0 x 4
              u32 charmap        ncodes x u16: character code -> glyph index
              u32 1, u32 end
  0x08 f32  1.0, f32 0.0, f32 1.5 (scale / spacing)
  texture list: u32 count, u32 pointer to count pointers to standard 32-byte
            .pspptx headers (swizzled, 4-bit; 8-bit for Font_Speech and the
            last page of the Japanese/Korean fonts), one per atlas page.
            All offsets in them are file offsets.
  glyph record (24 bytes): f32 u0, v0, u1, v1 (texture coordinates 0..1),
            s16 a, s16 b, u32 page (a, b probably offsets/advance; unconfirmed)
Character codes are the game's 8-bit text encoding (see text2txt.py); the
Japanese/Korean fonts (font name "Unicode") map 0x10000 codes, i.e. UTF-16
code units, as in the _U string tables. See docs/formats/fonts.md.

Output per font: <name>_<page>.png and <name>.csv
(code,glyph,page,x0,y0,x1,y1,a,b in atlas pixels).

Usage: font2png.py FONT [FONT ...] -o OUTDIR
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pspptx2png as tex  # noqa: E402


def convert(path, outdir):
    b = open(path, "rb").read()
    name = os.path.splitext(os.path.basename(path))[0]
    pages = []
    tlist = struct.unpack_from("<I", b, 0)[0]
    count, ptrs = struct.unpack_from("<II", b, tlist)
    for hdr in struct.unpack_from("<%dI" % count, b, ptrs):
        # header, pixel and palette offsets are all file offsets
        w, h, rgba = tex.decode(b, True, hdr, 0)
        png = os.path.join(outdir, f"{name}_{len(pages)}.png")
        tex.write_png(png, w, h, rgba)
        pages.append((w, h))
    o = struct.unpack_from("<I", b, 4)[0]
    info = o - 0x20
    ncodes, glyphs, extra = struct.unpack_from("<3I", b, info)
    charmap = struct.unpack_from("<I", b, info + 0x1C)[0]
    nxt = min(p for p in (extra, charmap) if p > glyphs)
    nglyphs = (nxt - glyphs) // 24
    rows = []
    cmap = struct.unpack_from("<%dH" % ncodes, b, charmap) if charmap + 2 * ncodes <= len(b) else ()
    for code, g in enumerate(cmap):
        if g >= nglyphs:
            continue
        u0, v0, u1, v1, a, bb, page = struct.unpack_from("<4fhhI", b, glyphs + 24 * g)
        pw, ph = pages[page] if page < len(pages) else pages[0]
        rows.append(f"{code},{g},{page},{round(u0 * pw)},{round(v0 * ph)},{round(u1 * pw)},{round(v1 * ph)},{a},{bb}")
    with open(os.path.join(outdir, name + ".csv"), "w", newline="\n") as f:
        f.write("code,glyph,page,x0,y0,x1,y1,a,b\n" + "\n".join(rows) + "\n")
    return len(pages), nglyphs


def main(argv):
    if "-o" not in argv:
        print(__doc__)
        return 1
    i = argv.index("-o")
    outdir, srcs = argv[i + 1], argv[:i] + argv[i + 2:]
    os.makedirs(outdir, exist_ok=True)
    fails = 0
    for s in srcs:
        try:
            p, g = convert(s, outdir)
            print(f"{os.path.basename(s)}: {p} atlas page(s), {g} glyphs")
        except (struct.error, ValueError, IndexError) as e:
            print(f"{os.path.basename(s)}: FAILED ({e})")
            fails += 1
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
