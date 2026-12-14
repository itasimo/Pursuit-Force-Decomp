#!/usr/bin/env python3
"""Replace provisional names (`Name?`) in the specs with the real names of
the functions they stand for, once those functions have their own entry.

Research-side tool. The real names come from the public pages: each
"### Name" heading and the "Original: func_XXXXXXXX" line(s) under it. What
a provisional name stands for comes from the private maps in
research/pseudo/*.md: a `Name?` directly followed by its address
("Gu_Enable? 0896AB24", "Gu_SetMatrix?: func_0896ABD8"), or a line naming
several `Name?` and the same number of addresses
("- Gu_ListPosition? / Gu_SetListPosition?: func_0896A814 / func_0896A850").

Usage:
  python tools/spec_names.py          # report what would change
  python tools/spec_names.py --write  # apply to docs/specs/*.md and research/pseudo/*.md
"""
import collections
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPECS = os.path.join(ROOT, "docs", "specs")
PSEUDO = os.path.join(ROOT, "research", "pseudo")
ADDR = re.compile(r"func_[0-9A-F]{8}")
PROV = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\?")
PAIR = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\?`?\s*[:=(]?\s*(?:func_|0x)?(08[89Aa][0-9A-Fa-f]{5})\b")


def real_names():
    """{func_XXXXXXXX: name} from the public entries."""
    out = {}
    for path in glob.glob(os.path.join(SPECS, "*.md")):
        text = open(path, encoding="utf-8").read()
        for m in re.finditer(r"^### (.+?)\n(.*?)(?=^### |^## |\Z)", text, re.M | re.S):
            # "Name (a, b) -> r" or "A, B, C" (several functions in one entry)
            head = re.sub(r"\s*\(.*$", "", m.group(1)) if "(" in m.group(1) else m.group(1)
            heads = [h.strip() for h in head.split(",")]
            heads = [h for h in heads if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", h)]
            addrs = re.findall(r"^Original:\s*(func_[0-9A-F]{8})", m.group(2), re.M)
            if len(heads) == len(addrs):
                for h, a in zip(heads, addrs):
                    out[a] = h
            elif len(heads) == 1 and len(addrs) == 1:
                out[addrs[0]] = heads[0]
    return out


PAIRED = re.compile(r"((?:`?[A-Za-z_][A-Za-z0-9_]*\??`?\s*/\s*)+`?[A-Za-z_][A-Za-z0-9_]*\??`?)\s*:\s*(func_[0-9A-F]{8}(?:\s*/\s*func_[0-9A-F]{8})+)")
LOCAL = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\??`?\s*[:=(]?\s*(?:func_|0x)?(08[89Aa][0-9A-Fa-f]{5})\b")


def local_map(page):
    """{name: address} from one page's own private file. Here a name may be
    written with or without its "?", because the page's author mapped the
    names it uses itself."""
    out = {}
    path = os.path.join(PSEUDO, page + ".md")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            # "A? / B?: func_1 / func_2" (with or without "?"): pair in order
            pm = PAIRED.search(line)
            if pm:
                names = [x.strip().rstrip("?").strip("`") for x in pm.group(1).split("/")]
                addrs = ADDR.findall(pm.group(2))
                if len(names) == len(addrs):
                    for n, a in zip(names, addrs):
                        out.setdefault(n, a)
                    continue
            for n, a in LOCAL.findall(line):
                if n.startswith("func") or n.startswith("D_"):
                    continue
                out.setdefault(n, "func_" + a.upper())
    return out


def provisional_map():
    """{provisional name: set of addresses} from the private maps."""
    out = collections.defaultdict(set)
    for path in glob.glob(os.path.join(PSEUDO, "*.md")):
        for line in open(path, encoding="utf-8"):
            # "A? / B?: func_1 / func_2"
            provs = PROV.findall(line)
            addrs = ADDR.findall(line)
            if len(provs) > 1 and len(provs) == len(addrs) and re.search(r"\?`?\s*/", line):
                for p, a in zip(provs, addrs):
                    out[p].add(a)
                continue
            # "Name? 08XXXXXX" / "Name?: func_08XXXXXX" / "Name? (0x08XXXXXX)"
            pairs = PAIR.findall(line)
            for p, a in pairs:
                out[p].add("func_" + a.upper())
            if not pairs and len(provs) == 1 and len(addrs) == 1:
                out[provs[0]].add(addrs[0])
    return out


def main(argv):
    write = "--write" in argv
    real = real_names()
    prov = provisional_map()
    rename = {}
    for p, addrs in sorted(prov.items()):
        if len(addrs) != 1:
            print(f"ambiguous: {p}? -> {sorted(addrs)}")
            continue
        a = next(iter(addrs))
        if a in real:
            rename[p] = real[a]
    total = 0
    for path in sorted(glob.glob(os.path.join(SPECS, "*.md")) + glob.glob(os.path.join(PSEUDO, "*.md"))):
        page = os.path.splitext(os.path.basename(path))[0]
        local = local_map(page)

        def resolve(name):
            # the page's own map wins; the global map only for names it doesn't map
            if name in local:
                return real.get(local[name])
            return rename.get(name)

        text = open(path, encoding="utf-8").read()
        changed = sum(1 for m in PROV.finditer(text) if resolve(m.group(1)))
        if changed:
            total += changed
            print(f"{os.path.relpath(path, ROOT)}: {changed}")
            if write:
                new = PROV.sub(lambda m: resolve(m.group(1)) or m.group(0), text)
                open(path, "w", encoding="utf-8", newline="\n").write(new)
    print(f"{len(rename)} provisional names resolved, {total} uses {'replaced' if write else 'to replace'}")
    for p, r in sorted(rename.items())[:40]:
        print(f"  {p}? -> {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
