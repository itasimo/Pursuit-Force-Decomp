#!/usr/bin/env python3
"""Print game functions from asm/seg_text.s in a compact form for decompiling.

Usage: showfunc.py FUNC [FUNC ...]      e.g. showfunc.py func_08800144
       showfunc.py --after FUNC N       the N functions that follow FUNC
       showfunc.py --callers FUNC       functions that call FUNC (jal)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = re.compile(r"^glabel (\S+)\n(.*?)^endlabel \1\n", re.S | re.M)
INSN = re.compile(r"^\s*/\* [0-9A-F]+ ([0-9A-F]{8}) [0-9A-F]{8} \*/\s+(.*)$")


def functions():
    text = open(os.path.join(ROOT, "asm", "seg_text.s"), encoding="utf-8").read()
    return [(m.group(1), m.group(2)) for m in BLOCK.finditer(text)]


def compact(name, body):
    out = [f"{name}:"]
    for line in body.splitlines():
        m = INSN.match(line)
        if m:
            out.append(f"  {m.group(1)[-5:]}  {re.sub(r' +', ' ', m.group(2).strip())}")
        elif line.strip().startswith((".L", "jlabel", "alabel")):
            out.append(" " + line.strip().replace("jlabel ", "") + (":" if not line.strip().endswith(":") else ""))
    return "\n".join(out)


def main(argv):
    funcs = functions()
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--after":
        names = [n for n, _ in funcs]
        i = names.index(argv[1])
        sel = funcs[i + 1:i + 1 + int(argv[2])]
    elif argv[0] == "--callers":
        sel = [(n, b) for n, b in funcs if re.search(rf"\bjal\s+{re.escape(argv[1])}\b", b)]
        print(" ".join(n for n, _ in sel))
        return 0
    else:
        want = set(argv)
        sel = [(n, b) for n, b in funcs if n in want]
    for n, b in sel:
        print(compact(n, b))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
