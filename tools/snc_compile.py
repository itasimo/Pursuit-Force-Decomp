#!/usr/bin/env python3
"""Compile src/**/*.c with SN Systems pspsnc (the game's compiler family) into
build/nm/src/*.c.o for `make nonmatching`.

pspsnc is a Windows program, so this runs on the host; the Docker image then
only assembles and links. SNC is used even though the C is not yet meant to be
byte-identical: it keeps the stack 16-byte aligned like the game (the game's
VFPU code relies on that) and uses exactly the game's calling convention.

Only sources newer than their object (or than any header) are recompiled.
Usage: snc_compile.py [--all]
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNC = os.path.join(ROOT, "tools", "compilers", "pspsnc_1.2.7503.0", "pspsnc.exe")
FLAGS = ["-O2", "-c", "-I", "include", "-I", "src"]


def newest_header():
    t = 0
    for d in ("include", "src"):
        for dp, _, fs in os.walk(os.path.join(ROOT, d)):
            t = max([t] + [os.path.getmtime(os.path.join(dp, f)) for f in fs if f.endswith(".h")])
    return t


def main(argv):
    if not os.path.exists(SNC):
        print(f"missing {SNC}: download pspsnc_1.2.7503.0.tar.gz from the decompme/compilers "
              "GitHub releases and unpack it into tools/compilers/ (see README)")
        return 1
    hdr = newest_header()
    fails = done = 0
    for dp, _, fs in os.walk(os.path.join(ROOT, "src")):
        for f in sorted(fs):
            if not f.endswith(".c"):
                continue
            src = os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/")
            obj = os.path.join(ROOT, "build", "nm", src + ".o")
            if "--all" not in argv and os.path.exists(obj) and \
                    os.path.getmtime(obj) >= max(os.path.getmtime(os.path.join(ROOT, src)), hdr):
                continue
            os.makedirs(os.path.dirname(obj), exist_ok=True)
            r = subprocess.run([SNC] + FLAGS + [src, "-o", obj], cwd=ROOT, stdin=subprocess.DEVNULL, timeout=300)
            done += 1
            if r.returncode:
                fails += 1
                if os.path.exists(obj):
                    os.remove(obj)
    print(f"pspsnc: {done} file(s) compiled, {fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
