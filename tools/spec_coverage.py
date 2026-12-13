#!/usr/bin/env python3
"""How much of the original code the clean-room specs cover.

Every spec entry names the original function it describes on an
"Original: func_XXXXXXXX" line, and each page's "Derived from" section may
list more (single functions or ranges written func_A–func_B). This counts them against every function of
the split executable (asm/seg_text.s) and prints the coverage, optionally
with the functions not covered yet.

For the research side only: the engine's implementers never need this.

Usage: spec_coverage.py [--missing] [--by-page]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPECS = os.path.join(ROOT, "docs", "specs")
ASM = os.path.join(ROOT, "asm", "seg_text.s")


def all_functions():
    names = re.findall(r"^glabel (func_[0-9A-F]{8})$", open(ASM, encoding="utf-8").read(), re.M)
    return sorted(set(names), key=lambda n: int(n[5:], 16))


def covered(funcs):
    """{page: set of functions} from each page's "Derived from" section."""
    addrs = [int(f[5:], 16) for f in funcs]
    out = {}
    for page in sorted(os.listdir(SPECS)):
        if not page.endswith(".md"):
            continue
        text = open(os.path.join(SPECS, page), encoding="utf-8").read()
        m = re.search(r"^## Derived from\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
        # per-function entries: "Original: func_XXXXXXXX" lines anywhere on the page
        sec = (m.group(1) if m else "") + "\n" + "\n".join(
            re.findall(r"^\s*(?:\*\*)?Original:?(?:\*\*)?:?\s*(.*)$", text, re.M))
        got = set()
        for a, b in re.findall(r"func_([0-9A-F]{8})(?:[`\s]*[–-][`\s]*func_([0-9A-F]{8}))?", sec):
            lo = int(a, 16)
            hi = int(b, 16) if b else lo
            got.update(f for f, x in zip(funcs, addrs) if lo <= x <= hi)
        out[page] = got
    return out


def main(argv):
    if not os.path.exists(ASM):
        print("asm/seg_text.s missing: run `make setup` first")
        return 1
    funcs = all_functions()
    pages = covered(funcs)
    done = set().union(*pages.values()) if pages else set()
    print(f"{len(done)} of {len(funcs)} functions covered by specs ({100 * len(done) / len(funcs):.1f}%)")
    if "--by-page" in argv:
        for page, got in pages.items():
            print(f"  {page}: {len(got)}")
    if "--missing" in argv:
        for f in funcs:
            if f not in done:
                print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
