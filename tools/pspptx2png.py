#!/usr/bin/env python3
"""Convert Pursuit Force .pspptx textures to PNG.

Format (little-endian, 32-byte header):
  0x00 u32  offset of pixel data
  0x04 u32  offset of palette (0 if none)
  0x08 u32  padding/tag (0xCCCCCCCC or 0xBCBCBCBC; 0 in some embedded headers)
  0x0C u16  width
  0x0E u16  height
  0x10 u16  buffer width (row pitch in pixels)
  0x12 u8   pixel format, same numbering as the PSP GE:
              3 = RGBA8888, 4 = 4-bit indexed, 5 = 8-bit indexed
  0x13 u8   palette colour format (always 3 = RGBA8888)
  0x14..    unknown (look like GE CLUT load parameters)

Palette entries are RGBA8888. Pixel data is always swizzled in the standard
PSP layout (16-byte x 8-row blocks); --linear skips unswizzling for debugging.

Usage: pspptx2png.py [--linear] IN [IN ...] -o OUTDIR
       pspptx2png.py [--linear] IN.pspptx OUT.png
       pspptx2png.py --scan FILE|FOLDER [...] -o OUTDIR
           extract textures embedded in models, vehicles, levels and .stf
           mission bundles (named FILE_texNNN_OFFSET.png; folders keep layout)
"""
import os
import struct
import sys
import zlib

BPP = {3: 32, 4: 4, 5: 8}


def write_png(path, w, h, rgba):
    raw = b"".join(b"\x00" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def unswizzle(data, row_bytes, rows):
    """Undo PSP swizzle: data is stored as 16-byte x 8-row blocks."""
    out = bytearray(len(data))
    bw = row_bytes // 16
    src = 0
    for by in range(0, rows, 8):
        for bx in range(bw):
            for r in range(8):
                y = by + r
                if y >= rows:
                    src += 16
                    continue
                dst = y * row_bytes + bx * 16
                out[dst:dst + 16] = data[src:src + 16]
                src += 16
    return bytes(out)


def decode(buf, swizzled=True, hdr=0, base=0):
    """Decode the texture whose 32-byte header is at buf[hdr]; its pixel and
    palette offsets are relative to buf[base] (0 for a .pspptx file)."""
    pix_off, pal_off, _tag, w, h, pitch, fmt, pal_fmt = struct.unpack_from("<IIIHHHBB", buf, hdr)
    pix_off += base
    pal_off += base
    if fmt not in BPP:
        raise ValueError(f"unsupported pixel format {fmt}")
    bpp = BPP[fmt]
    row_bytes = pitch * bpp // 8
    data = buf[pix_off:pix_off + row_bytes * h]
    if swizzled:
        data = unswizzle(data, row_bytes, h)

    if fmt == 3:
        rows = [data[y * row_bytes:y * row_bytes + w * 4] for y in range(h)]
        return w, h, b"".join(rows)

    ncol = 16 if fmt == 4 else 256
    pal = [buf[pal_off + i * 4:pal_off + i * 4 + 4] for i in range(ncol)]
    out = bytearray()
    for y in range(h):
        row = data[y * row_bytes:(y + 1) * row_bytes]
        for x in range(w):
            if fmt == 4:
                b = row[x >> 1]
                idx = (b >> 4) if (x & 1) else (b & 0xF)
            else:
                idx = row[x]
            out += pal[idx]
    return w, h, bytes(out)


POW2 = (8, 16, 32, 64, 128, 256, 512)
TAGS = (0, 0xCCCCCCCC, 0xBCBCBCBC)


def find_embedded(buf, bases):
    """Find texture headers embedded in model/level/mission files.

    Same 32-byte header as a .pspptx file. In .stf bundles a texture is laid
    out like a standalone file (offsets relative to its header); inside model
    chunks the offsets are relative to the chunk (bases = chunk starts).
    Yields (header offset, base)."""
    for h in range(0, len(buf) - 32, 4):
        pix, pal, tag, w, hh, pitch, fmt, pf = struct.unpack_from("<IIIHHHBB", buf, h)
        if fmt not in BPP or pf != 3 or tag not in TAGS or w not in POW2 or hh not in POW2:
            continue
        if not (w <= pitch <= 1024) or pix % 16:
            continue
        size = pitch * BPP[fmt] // 8 * hh
        palsize = 0 if fmt == 3 else (64 if fmt == 4 else 1024)
        if pal == 0x20 and pix == 0x20 + palsize and h + pix + size <= len(buf):
            yield h, h  # standalone layout, header-relative
            continue
        cb = max((b for b in bases if b <= h), default=0)
        ce = min((b for b in bases if b > h), default=len(buf))
        if cb + pix + size <= ce and (fmt == 3 or cb + pal + palsize <= ce) and (fmt == 3 or pal):
            if not (cb + pix <= h < cb + pix + size):  # header can't sit inside its own pixels
                yield h, cb


def roughness(w, h, rgba):
    """Mean colour difference between horizontal neighbours (sampled rows).
    Real textures are smooth (< ~35); data decoded from a wrong offset is noise."""
    tot = n = 0
    for y in range(0, h, max(1, h // 32)):
        row = rgba[y * w * 4:(y + 1) * w * 4]
        for x in range(0, (w - 1) * 4, 4 * max(1, w // 64)):
            tot += abs(row[x] - row[x + 4]) + abs(row[x + 1] - row[x + 5]) + abs(row[x + 2] - row[x + 6])
            n += 3
    return tot / max(n, 1)


NOISE = 35


def scan_file(path, outdir, rel):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import psp3d2obj
    buf = psp3d2obj.load(path)
    bases = psp3d2obj.chunk_bases(buf)
    n = 0
    skipped = 0
    for h, base in find_embedded(buf, bases):
        try:
            w, hh, rgba = decode(buf, True, h, base)
        except Exception:
            continue
        # Headers in character LOD chunks point into LOD0's pixels with
        # LOD0-relative offsets; decoded here they are noise (and would only
        # duplicate LOD0's textures anyway), so noisy results are skipped.
        if len(rgba) != w * hh * 4 or roughness(w, hh, rgba) >= NOISE:
            skipped += 1
            continue
        dst = os.path.join(outdir, f"{rel}_tex{n:03d}_{h:06x}.png")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        write_png(dst, w, hh, rgba)
        n += 1
    scan_file.skipped = getattr(scan_file, "skipped", 0) + skipped
    return n


def convert(src, dst, swizzled=True):
    with open(src, "rb") as f:
        buf = f.read()
    w, h, rgba = decode(buf, swizzled)
    write_png(dst, w, h, rgba)


def main(argv):
    if "--scan" in argv:
        argv = [a for a in argv if a != "--scan"]
        i = argv.index("-o")
        outdir, inputs = argv[i + 1], argv[:i] + argv[i + 2:]
        exts = (".pspp3d", ".chpsp", ".pspl3d", ".psppve", ".pob", ".pspchunk", ".stf")
        total = 0
        for inp in inputs:
            files = ([(os.path.join(d, f), os.path.relpath(os.path.join(d, f), inp))
                      for d, _, fs in sorted(os.walk(inp)) for f in sorted(fs) if f.lower().endswith(exts)]
                     if os.path.isdir(inp) else [(inp, os.path.basename(inp))])
            for path, rel in files:
                k = scan_file(path, outdir, rel)
                total += k
                print(f"{k:4d} textures  {rel}")
        print(f"{total} embedded textures written to {outdir} "
              f"({getattr(scan_file, 'skipped', 0)} noisy LOD-copy headers skipped)")
        return 0
    swz = "--linear" not in argv
    argv = [a for a in argv if a != "--linear"]
    if "-o" in argv:
        i = argv.index("-o")
        outdir = argv[i + 1]
        inputs = argv[:i] + argv[i + 2:]
        os.makedirs(outdir, exist_ok=True)
        for p in inputs:
            dst = os.path.join(outdir, os.path.splitext(os.path.basename(p))[0] + ".png")
            convert(p, dst, swz)
    elif len(argv) == 2:
        convert(argv[0], argv[1], swz)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
