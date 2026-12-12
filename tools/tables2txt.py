#!/usr/bin/env python3
"""Dump Pursuit Force's small binary data tables as CSV.

  LeaderBoard.dat    default high-score tables: 20-byte entries
                     (u8 empty, u8 0, u8 a, u8 b, u32 c, u32 score, char name[8]);
                     6 entries per board, 93 boards. empty = 1 marks unused
                     entries (slot 5 of every board, all of boards 61 and 92);
                     they are skipped. The meaning of a, b, c is not known yet
                     (c is 5 in most entries, not all). See docs/formats/tables.md.
  Results.dat        62 x u32 score targets (meaning per index not known yet)
  VehicleStats.dat   rows of 4 floats in 0..1 (vehicle-select stat bars);
                     some all-zero rows separate vehicle classes, others are unused
Plain-text lists (CommonStaticDataList*.dat, CommonMissionStuff.dat) are copied.

Usage: tables2txt.py USRDIR/Data -o OUTDIR
"""
import os
import shutil
import struct
import sys


def main(argv):
    if "-o" not in argv:
        print(__doc__)
        return 1
    i = argv.index("-o")
    data, out = argv[0] if i else argv[i + 2], argv[i + 1]
    os.makedirs(out, exist_ok=True)

    b = open(os.path.join(data, "LeaderBoard.dat"), "rb").read()
    with open(os.path.join(out, "LeaderBoard.csv"), "w", newline="\n") as f:
        f.write("board,slot,a,b,c,score,name\n")
        for k in range(len(b) // 20):
            e = b[k * 20:k * 20 + 20]
            if e[0]:  # unused entry (separator / empty board)
                continue
            c, score = struct.unpack_from("<II", e, 4)
            name = e[12:20].split(b"\0")[0].decode("latin-1")
            f.write(f"{k // 6},{k % 6},{e[2]},{e[3]},{c},{score},{name}\n")

    b = open(os.path.join(data, "Results.dat"), "rb").read()
    with open(os.path.join(out, "Results.csv"), "w", newline="\n") as f:
        f.write("index,value\n")
        for k, v in enumerate(struct.unpack("<%dI" % (len(b) // 4), b)):
            f.write(f"{k},{v}\n")

    b = open(os.path.join(data, "Frontend", "VehicleSelect", "VehicleStats.dat"), "rb").read()
    with open(os.path.join(out, "VehicleStats.csv"), "w", newline="\n") as f:
        f.write("row,stat0,stat1,stat2,stat3\n")
        for k in range(len(b) // 16):
            f.write(f"{k}," + ",".join("%.4f" % v for v in struct.unpack_from("<4f", b, k * 16)) + "\n")

    for name in os.listdir(data):
        if name.startswith(("CommonStaticDataList", "CommonMissionStuff")):
            shutil.copy(os.path.join(data, name), os.path.join(out, name[:-4] + ".txt"))
    print(f"tables -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
