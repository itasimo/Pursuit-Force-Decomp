#!/usr/bin/env python3
"""Extract Pursuit Force .PAK archives (ALL.PAK, MusicPSP.pak).

Python port of "Pursuit Force.bms" (QuickBMS script by Dave, 2019), with the
same layout:
  0x00 "\\x02PAK"
  0x04 u32  entry count N
  0x8C      N x 16-byte entries: u32 offset, u32 size, u32 unknown, u32 name offset
  then      NUL-terminated names (relative to the end of the entry table),
            using backslashes, e.g. "Data\\Sounds\\Speech\\M1_US.VDB"

The PAK can be read directly from inside a .zip (no need to unpack the
1.3 GB ALL.PAK first): entries are read in offset order in a single pass.

Usage: pak_extract.py ARCHIVE.PAK OUTDIR [--skip-existing] [--list]
       pak_extract.py GAME.zip OUTDIR --member PATH/IN/ZIP/ALL.PAK [--skip-existing] [--list]

--skip-existing  leave files that already exist in OUTDIR untouched (default: also
                 never overwrites, but reports files whose size differs)
"""
import os
import struct
import sys
import zipfile


def read_index(f):
    head = f.read(0x8C)
    if head[:4] != b"\x02PAK":
        raise ValueError("not a PAK archive")
    (n,) = struct.unpack_from("<I", head, 4)
    table = f.read(n * 16)
    ents = [struct.unpack_from("<IIII", table, k * 16) for k in range(n)]
    blob = f.read(max(e[3] for e in ents) + 512)
    out = []
    for off, size, _unk, name_off in ents:
        end = blob.index(b"\0", name_off)
        out.append((blob[name_off:end].decode("latin-1").replace("\\", "/"), off, size))
    return out, 0x8C + n * 16 + len(blob)


def safe_path(name):
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or ".." in parts or ":" in parts[0]:
        raise ValueError(f"unsafe entry name {name!r}")
    return os.path.join(*parts)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, outdir = argv[0], argv[1]
    member = argv[argv.index("--member") + 1] if "--member" in argv else None
    skip_existing = "--skip-existing" in argv
    if member:
        f = zipfile.ZipFile(src).open(member)
    else:
        f = open(src, "rb")
    entries, pos = read_index(f)
    if "--list" in argv:
        for name, off, size in entries:
            print(f"{size:10d}  {name}")
        return 0
    written = skipped = differ = 0
    for name, off, size in sorted(entries, key=lambda e: e[1]):
        dst = os.path.join(outdir, safe_path(name))
        if os.path.exists(dst):
            if os.path.getsize(dst) != size:
                differ += 1
                print(f"differs, kept existing: {name}")
            skipped += 1
            continue
        if member:
            # zip members are read forward only; reopen if we are past this entry
            # (the name table read can run past the first file, e.g. MusicPSP.pak)
            if off < pos:
                f = zipfile.ZipFile(src).open(member)
                pos = 0
            f.read(off - pos)
        else:
            f.seek(off)
        data = f.read(size)
        pos = off + size
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as o:
            o.write(data)
        written += 1
    print(f"{len(entries)} entries: wrote {written}, already present {skipped}"
          + (f" ({differ} with a different size, not overwritten)" if differ else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
