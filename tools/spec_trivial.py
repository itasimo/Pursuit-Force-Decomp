#!/usr/bin/env python3
"""Write docs/specs/trivial.md: one entry for every original function that
does nothing, or only returns a fixed number.

Research-side tool (it reads asm/seg_text.s). These functions are mostly
default methods of C++ classes (an empty Update, an IsActive that is always
1, a type id). Their names here are generic and numbered in address order;
the pages of the classes that use them refer to them by these names.
Functions already covered by another page are skipped.

Usage: python tools/spec_trivial.py
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "specs", "trivial.md")

HEADER = """# Trivial functions

Functions of the original that do nothing, or only return a fixed number.
Most are default methods of the game's object classes (an empty update, a
flag that is always 1, a type number). Each still gets its own entry, so
every method slot of every class can name the function it holds. The names
are generic and numbered in the original's order; class pages refer to them
by these names.

All entries share these rules:

- **Inputs:** whatever the caller passes; none are used.
- **Reads / changes:** nothing.
- A function listed as returning nothing leaves the result register as it
  was. No caller found so far reads a result from one of them; if one is
  found, its page says what value it sees.
- "Returns the integer k" means a 32-bit result; "returns the float 0.0"
  means a single-precision +0.0.

## Functions
"""

FOOTER = """
## Quirks

None.

## Derived from

The functions named on each entry, found mechanically by
`tools/spec_trivial.py` (two-instruction functions whose only effect is the
return value).
"""


def covered():
    names = set()
    for p in glob.glob(os.path.join(ROOT, "docs", "specs", "*.md")):
        if os.path.abspath(p) == OUT:
            continue
        names |= set(re.findall(r"Original:\s*(func_[0-9A-F]{8})", open(p, encoding="utf-8").read()))
    return names


def classify(ins):
    """(kind, value) for a trivial body, or None."""
    if len(ins) != 2 or ins[0] != "jr $ra":
        return None
    d = ins[1]
    if d == "nop":
        return ("empty", None)
    if d == "or $v0, $zero, $zero":
        return ("int", 0)
    if d == "mtc1 $zero, $f0":
        return ("float0", None)
    m = re.fullmatch(r"ori \$v0, \$zero, (0x[0-9A-F]+|\d+)", d)
    if m:
        return ("int", int(m.group(1), 0))
    m = re.fullmatch(r"addiu \$v0, \$zero, (-?0x[0-9A-F]+|-?\d+)", d)
    if m:
        return ("int", int(m.group(1), 0))
    return None


def main():
    text = open(os.path.join(ROOT, "asm", "seg_text.s"), encoding="utf-8").read()
    skip = covered()
    counters = {}
    entries = []
    for m in re.finditer(r"glabel (func_[0-9A-F]{8})\n(.*?)endlabel", text, re.S):
        name = m.group(1)
        if name in skip:
            continue
        ins = [re.sub(r"\s+", " ", l.split("*/")[-1].strip()) for l in m.group(2).splitlines()
               if re.search(r"/\* [0-9A-F]+ [0-9A-F]{8} ", l)]
        c = classify(ins)
        if not c:
            continue
        kind, value = c
        if kind == "empty":
            base, behaviour = "Empty", "Does nothing and returns nothing."
        elif kind == "float0":
            base, behaviour = "ReturnFloatZero", "Returns the float 0.0."
        elif value == 0:
            base, behaviour = "ReturnZero", "Returns the integer 0."
        elif value == 1:
            base, behaviour = "ReturnOne", "Returns the integer 1."
        elif value == -1:
            base, behaviour = "ReturnMinusOne", "Returns the integer −1."
        else:
            base, behaviour = f"Return_{value:#X}".replace("0X", "0x"), f"Returns the integer {value:#x} ({value})."
        counters[base] = counters.get(base, 0) + 1
        entries.append(f"### {base}_{counters[base]:03d} ()\n\nOriginal: {name}\n\n- **Behaviour:** {behaviour}\n")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(HEADER + "\n" + "\n".join(entries) + FOOTER)
    print(f"{len(entries)} entries written to {os.path.relpath(OUT, ROOT)}")
    for k, v in sorted(counters.items(), key=lambda kv: -kv[1])[:8]:
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
