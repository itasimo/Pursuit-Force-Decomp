#!/usr/bin/env python3
"""Convert Pursuit Force .inp game-data files to readable text.

The .inp files are compiled config scripts: a tree of named groups, each with
key = value string pairs (missions, unlocks, races, attack patterns, cases,
surfaces...). Format (little-endian, all pointers are file offsets):

  0x00 u8   1            version (the next 3 bytes are leftover garbage)
  0x04 u32  offset of the root group (always 8)
  group node (5 x u32): parent, next sibling, name, first child, first pair
  pair  node (3 x u32): next pair, key, value
  strings: NUL-terminated, padded to 4 bytes with leftover bytes

Values are stored as text exactly as written by the designers ("true", "0.4",
"Freeway01"...).

Usage: inp2txt.py IN.inp [IN.inp ...] -o OUTDIR
"""
import os
import struct
import sys


def parse(buf):
    def u(o):
        if o < 0 or o + 4 > len(buf):
            raise ValueError(f"pointer 0x{o:X} outside the file")
        return struct.unpack_from("<I", buf, o)[0]

    def s(o):
        if not o:
            return ""
        if o >= len(buf):
            raise ValueError(f"string pointer 0x{o:X} outside the file")
        return buf[o:buf.index(b"\0", o)].decode("latin-1")

    if buf[0] != 1 or u(4) != 8:
        raise ValueError("not an .inp file")
    lines, seen = [], set()

    def group(p, depth):
        while p:
            if p in seen:
                raise ValueError(f"loop at 0x{p:X}")
            seen.add(p)
            _parent, nxt, name, child, pair = (u(p + 4 * i) for i in range(5))
            pad = "    " * depth
            lines.append(f"{pad}{s(name)} {{")
            while pair:
                n, k, v = u(pair), u(pair + 4), u(pair + 8)
                lines.append(f"{pad}    {s(k)} = {s(v)}")
                pair = n
            group(child, depth + 1)
            lines.append(pad + "}")
            p = nxt

    group(u(4), 0)
    return lines


def main(argv):
    if "-o" not in argv:
        print(__doc__)
        return 1
    i = argv.index("-o")
    outdir, srcs = argv[i + 1], argv[:i] + argv[i + 2:]
    os.makedirs(outdir, exist_ok=True)
    fails = 0
    for src in srcs:
        try:
            lines = parse(open(src, "rb").read())
        except (ValueError, struct.error) as e:
            print(f"{src}: {e}")
            fails += 1
            continue
        name = os.path.splitext(os.path.basename(src))[0] + ".txt"
        with open(os.path.join(outdir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    print(f"{len(srcs) - fails} of {len(srcs)} .inp files -> {outdir}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
