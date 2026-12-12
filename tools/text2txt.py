#!/usr/bin/env python3
"""Convert Pursuit Force text tables (Data/Text/*.dat) to UTF-8 text.

Format (little-endian):
  0x00 u32  2           (version)
  0x04 u32  0x29
  0x08 u32  N           number of strings
  0x0C u32  0
  0x10 u32  offsets of strings 1..N-1 (string 0 is at offset 0), in bytes,
            relative to the string area
  0x10 + 4*(N-1)        string area: NUL-terminated strings
Files ending in _U (EN_U, JP_U, KO_U) hold UTF-16LE strings; the others are
8-bit (Latin-1 plus a few glyph codes, e.g. 0xA4 for a button icon).

File names: <group>_<language>.dat, group FEC = front end, G1/G2 = general,
M1..M38 = missions, X = extra; languages EN US FR GE IT SP, EN_U JP_U KO_U.

Output: one line per string, "index<TAB>text", with newlines written as \\n.

Usage: text2txt.py TEXT_DIR -o OUTDIR
"""
import os
import struct
import sys


def read_table(buf, wide):
    ver, _x, n, _z = struct.unpack_from("<4I", buf, 0)
    if ver != 2 or n == 0:
        raise ValueError("not a text table")
    offs = [0] + list(struct.unpack_from("<%dI" % (n - 1), buf, 16))
    base = 16 + 4 * (n - 1)
    out = []
    for o in offs:
        p = base + o
        if wide:
            e = p
            while e + 1 < len(buf) and buf[e:e + 2] != b"\0\0":
                e += 2
            out.append(buf[p:e].decode("utf-16le", "replace"))
        else:
            e = buf.find(b"\0", p)
            out.append(buf[p:e if e >= 0 else len(buf)].decode("latin-1"))
    return out


def main(argv):
    if "-o" not in argv or len(argv) < 3:
        print(__doc__)
        return 1
    i = argv.index("-o")
    outdir = argv[i + 1]
    srcs = argv[:i] + argv[i + 2:]
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for src in srcs:
        names = sorted(os.listdir(src)) if os.path.isdir(src) else [os.path.basename(src)]
        root = src if os.path.isdir(src) else os.path.dirname(src)
        for name in names:
            if not name.lower().endswith(".dat"):
                continue
            buf = open(os.path.join(root, name), "rb").read()
            try:
                strings = read_table(buf, name[:-4].upper().endswith("_U"))
            except (ValueError, struct.error):
                print(f"skip {name}: not a text table")
                continue
            with open(os.path.join(outdir, name[:-4] + ".txt"), "w", encoding="utf-8", newline="\n") as f:
                for k, s in enumerate(strings):
                    f.write(f"{k}\t" + s.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n") + "\n")
            n += 1
    print(f"{n} text tables -> {outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
