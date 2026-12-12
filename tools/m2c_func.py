#!/usr/bin/env python3
"""Draft C for game functions with m2c (https://github.com/matt-kempster/m2c).

Usage: m2c_func.py FUNC [FUNC ...] [-- extra m2c args]

The function is cut out of asm/seg_text.s, rewritten into plain GNU as syntax
m2c understands (glabel/jlabel -> labels) and decompiled with the MIPS GCC
target, using include/common.h + include/functions.h + src/*.h as context.
The output is only a draft: check every line against the asm (VFPU code and
SNC's calling quirks are not understood by m2c).
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = re.compile(r"^glabel (\S+)\n(.*?)^endlabel \1\n", re.S | re.M)


def find_m2c():
    """m2c through tools/m2c_run.py (byte-wise pointer arithmetic, see there)."""
    return [sys.executable, os.path.join(ROOT, "tools", "m2c_run.py")]


def convert(name, body):
    out = [".set noat", ".set noreorder", ".section .text", f"glabel {name}"]
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith(("jlabel ", "alabel ")):
            out.append(f"glabel {s.split()[1]}")
        elif s.startswith(("ehlabel ", "nonmatching", "endlabel")):
            continue
        else:
            out.append(line)
    text = "\n".join(out) + "\n"
    # %hi/%lo of a plain number (a constant splat had named): m2c wants symbols
    text = re.sub(r"%hi\((0x[0-9A-Fa-f]+)\)", lambda m: hex(((int(m.group(1), 16) + 0x8000) >> 16) & 0xFFFF), text)
    text = re.sub(r"%lo\((0x[0-9A-Fa-f]+)\)",
                  lambda m: str(((int(m.group(1), 16) & 0xFFFF) ^ 0x8000) - 0x8000), text)
    # m2c's EABI target aliases $31 to $ra and refuses input naming it both
    # ways; cfc1/ctc1 must say $31 (FCSR), so call $ra $31 everywhere.
    text = text.replace("$ra", "$31")
    # PSP EABI passes args 5-8 in $t0-$t3, which m2c's EABI target calls $a4-$a7.
    return re.sub(r"\$t([0-3])\b", lambda m: "$a" + str(4 + int(m.group(1))), text)


def strip_pp(text):
    """m2c's C parser takes no preprocessor lines: drop them (with continuations)."""
    out, cont = [], False
    for line in text.splitlines():
        if cont or line.lstrip().startswith("#"):
            cont = line.rstrip().endswith("\\")
            continue
        out.append(line)
    return "\n".join(out)


def context():
    parts = []
    for path in [os.path.join(ROOT, "include", "common.h"),
                 os.path.join(ROOT, "include", "psp_imports.h"),
                 os.path.join(ROOT, "include", "functions.h")] + \
            sorted(glob.glob(os.path.join(ROOT, "src", "*.h"))):
        if os.path.exists(path):
            text = open(path, encoding="utf-8").read()
            text = strip_pp(text)
            parts.append(text)
    return "\n".join(parts)


def main(argv):
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    if not argv:
        print(__doc__)
        return 2
    text = open(os.path.join(ROOT, "asm", "seg_text.s"), encoding="utf-8").read()
    funcs = {m.group(1): m.group(2) for m in BLOCK.finditer(text)}
    with tempfile.TemporaryDirectory() as tmp:
        ctx = os.path.join(tmp, "ctx.c")
        open(ctx, "w", encoding="utf-8").write(context())
        rc = 0
        for name in argv:
            if name not in funcs:
                print(f"// {name}: not found in asm/seg_text.s")
                rc = 1
                continue
            asm = os.path.join(tmp, name + ".s")
            open(asm, "w", encoding="utf-8").write(macros() + convert(name, funcs[name]))
            cmd = find_m2c() + ["-t", "mipsee-gcc-c", "--context", ctx,
                                "--valid-syntax", "--deterministic-vars", *extra, asm]
            r = subprocess.run(cmd, capture_output=True, text=True)
            sys.stdout.write(r.stdout)
            if r.returncode:
                sys.stdout.write(f"// m2c failed on {name}:\n// " + r.stderr.strip().replace("\n", "\n// ") + "\n")
                rc = 1
            print()
    return rc


def macros():
    return ".macro glabel label\n.global \\label\n\\label:\n.endm\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
