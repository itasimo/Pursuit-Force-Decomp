#!/usr/bin/env python3
"""Apply (or undo) the relocations of a PSP PRX, as the PSP module loader does.

Why: the game's executable is a relocatable module linked at address 0, so in
the raw file every address is a small number (0x70, 0x1A4...). A disassembler
cannot tell those from ordinary constants and invents bogus labels. Moving
the module to a realistic load address first (0x08800000, the start of PSP
user memory) makes real addresses stand out (0x0880xxxx).

The base has zero low 16 bits and the move is fully reversible: the build
links the code at the relocated address, then `--undo` turns the result back
into the original bytes, which is what is finally compared with the SHA-1 of
the original file.

Relocation format (ELF section type 0x700000A0, entries are Elf32_Rel):
  r_offset  offset inside the program segment chosen by `ofsbase`
  r_info    bits 0-7 type, 8-15 ofsbase, 16-23 addrbase (program header
            indices); the stored value is relative to segment `addrbase`
  types: 2 R_MIPS_32, 4 R_MIPS_26, 5 R_MIPS_HI16, 6 R_MIPS_LO16.
A HI16 is paired with the first LO16 that follows it in the table, like the
PSP loader (and PPSSPP) do.

Usage: prxreloc.py IN OUT [--base 0x08800000] [--undo]
"""
import argparse
import struct
import sys

DEFAULT_BASE = 0x08800000
R_MIPS_32, R_MIPS_26, R_MIPS_HI16, R_MIPS_LO16 = 2, 4, 5, 6
SHT_PRXREL = 0x700000A0


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def parse(buf):
    phoff, shoff = struct.unpack_from("<II", buf, 28)
    phentsize, phnum, shentsize, shnum = struct.unpack_from("<HHHH", buf, 42)
    segs = []
    for i in range(phnum):
        _t, off, vaddr, _pa, filesz, _ms, _fl, _al = struct.unpack_from("<8I", buf, phoff + i * phentsize)
        segs.append((off, vaddr, filesz))
    rels = []
    for i in range(shnum):
        _n, typ, _f, _a, off, size = struct.unpack_from("<6I", buf, shoff + i * shentsize)
        if typ == SHT_PRXREL:
            for j in range(0, size, 8):
                r_off, info = struct.unpack_from("<II", buf, off + j)
                rels.append((r_off, info & 0xFF, (info >> 8) & 0xFF, (info >> 16) & 0xFF))
    return segs, rels


def relocate(buf, base=DEFAULT_BASE, undo=False):
    """Return a copy of buf with all relocations applied (or undone)."""
    buf = bytearray(buf)
    segs, rels = parse(buf)
    sign = -1 if undo else 1

    def fpos(ofsbase, r_off):
        off, vaddr, filesz = segs[ofsbase]
        if r_off >= filesz:
            raise ValueError(f"relocation at 0x{r_off:X} outside segment {ofsbase}")
        return off + r_off

    def rd(p):
        return struct.unpack_from("<I", buf, p)[0]

    def wr(p, v):
        struct.pack_into("<I", buf, p, v & 0xFFFFFFFF)

    # Values a HI16 needs from its paired LO16 must be read before that LO16 is
    # rewritten, so first resolve every pair against the input bytes.
    lo_for_hi = {}
    for i, (r_off, typ, ofs, adr) in enumerate(rels):
        if typ == R_MIPS_HI16:
            for j in range(i + 1, len(rels)):
                if rels[j][1] == R_MIPS_LO16:
                    lo_for_hi[i] = rd(fpos(rels[j][2], rels[j][0])) & 0xFFFF
                    break
            else:
                raise ValueError(f"HI16 at 0x{r_off:X} has no following LO16")

    for i, (r_off, typ, ofs, adr) in enumerate(rels):
        p = fpos(ofs, r_off)
        delta = sign * (base + segs[adr][1])
        op = rd(p)
        if typ == R_MIPS_32:
            wr(p, op + delta)
        elif typ == R_MIPS_26:
            target = ((op & 0x03FFFFFF) << 2) + delta
            wr(p, (op & 0xFC000000) | ((target >> 2) & 0x03FFFFFF))
        elif typ == R_MIPS_HI16:
            full = ((op & 0xFFFF) << 16) + s16(lo_for_hi[i]) + delta
            wr(p, (op & 0xFFFF0000) | (((full + 0x8000) >> 16) & 0xFFFF))
        elif typ == R_MIPS_LO16:
            wr(p, (op & 0xFFFF0000) | ((op + delta) & 0xFFFF))
        elif typ != 0:
            raise ValueError(f"unsupported relocation type {typ} at 0x{r_off:X}")
    return bytes(buf)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=DEFAULT_BASE)
    ap.add_argument("--undo", action="store_true", help="turn a relocated file back into the original")
    a = ap.parse_args(argv)
    with open(a.src, "rb") as f:
        data = f.read()
    with open(a.dst, "wb") as f:
        f.write(relocate(data, a.base, a.undo))


if __name__ == "__main__":
    main(sys.argv[1:])
