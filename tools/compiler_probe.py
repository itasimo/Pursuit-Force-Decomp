#!/usr/bin/env python3
"""Compare a compiled function against the game's version of it.

Disassembles FUNC from an ELF object (any of the PSP compilers' output) and
diffs it instruction by instruction against the function of the same address
in asm/seg_text.s. Branch/jump targets and relocated immediates (jal, lui,
%lo) are masked, so only real code differences count.

Usage: compiler_probe.py OBJ SYMBOL GAMEFUNC   e.g.  t1.o Update__3MgrFv func_0880000C
       compiler_probe.py OBJ --list            list function symbols in OBJ
Exit status 0 when the function matches.
"""
import difflib
import os
import re
import struct
import sys

import rabbitizer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rabbitizer.config.misc_omit0XOnSmallImm = False


def elf_symbols(path):
    b = open(path, "rb").read()
    if b[:4] != b"\x7fELF":
        raise ValueError(f"{path}: not an ELF object")
    shoff, = struct.unpack_from("<I", b, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x2E)
    secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
    shstr = secs[shstrndx][4]
    name = lambda off, base: b[base + off:b.index(b"\0", base + off)].decode()
    out = {}
    for s in secs:
        if s[1] != 2:  # SHT_SYMTAB
            continue
        strtab = secs[s[6]][4]
        for k in range(s[5] // 16):
            st_name, value, size, info, _, shndx = struct.unpack_from("<IIIBBH", b, s[4] + 16 * k)
            if info & 0xF != 2 or not 0 < shndx < shnum:  # STT_FUNC
                continue
            sec = secs[shndx]
            data = b[sec[4] + value:sec[4] + value + size]
            out[name(st_name, strtab)] = (name(sec[0], secs[shstrndx][4]), data)
    return out


def disasm(data):
    lines = []
    for i in range(0, len(data) - 3, 4):
        w, = struct.unpack_from("<I", data, i)
        ins = rabbitizer.Instruction(w, vram=i, category=rabbitizer.InstrCategory.R4000ALLEGREX)
        lines.append(normalize(ins.disassemble()))
    return lines


def normalize(text):
    t = re.sub(r"\s+", " ", text.strip())
    op = t.split(" ")[0]
    if op in ("jal", "j"):
        return op + " <target>"
    if op.startswith("b"):  # branch: mask the target
        t = re.sub(r"(, |^\S+ )[^,]+$", r"\1<label>", t)
    t = re.sub(r"^lui (\$\w+), .*$", r"lui \1, <hi>", t)
    t = re.sub(r"%\w+\([^)]*\)", "<lo>", t)
    return t


def game_func(name):
    text = open(os.path.join(ROOT, "asm", "seg_text.s"), encoding="utf-8").read()
    m = re.search(rf"^glabel {re.escape(name)}\n(.*?)^endlabel", text, re.S | re.M)
    if not m:
        raise ValueError(f"{name} not found in asm/seg_text.s")
    words = re.findall(r"/\* \w+ \w+ ([0-9A-F]{8}) \*/", m.group(1))
    data = b"".join(bytes.fromhex(w) for w in words)
    return disasm(data)


def main(argv):
    if len(argv) == 2 and argv[1] == "--list":
        for n, (sec, d) in elf_symbols(argv[0]).items():
            print(f"{n}  ({sec}, {len(d) // 4} instructions)")
        return 0
    if len(argv) != 3:
        print(__doc__)
        return 2
    obj, sym, gname = argv
    syms = elf_symbols(obj)
    if sym not in syms:
        print(f"{sym} not in {obj}; functions: {', '.join(syms)}")
        return 2
    mine, game = disasm(syms[sym][1]), game_func(gname)
    if mine == game:
        print(f"MATCH: {gname} ({len(game)} instructions)")
        return 0
    same = sum(1 for a, b in zip(mine, game) if a == b)
    print(f"DIFFERENT: {len(mine)} vs {len(game)} instructions, {same} identical in place")
    for line in difflib.unified_diff(game, mine, "game", "compiled", lineterm="", n=2):
        print(line)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
