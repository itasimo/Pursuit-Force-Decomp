#!/usr/bin/env python3
"""Make splat/spimdisasm output assemble with the build's assembler.

A few PSP (Allegrex/VFPU) instructions are printed by the disassembler in a
syntax the assembler rejects, e.g. `vpfxd 1,M,M,M`. Such lines are replaced by
`.word` with the instruction's exact original encoding, which spimdisasm prints
in every line's comment:   /* 1E0CE0 089DE060 0000BD27 */  addiu ...
                              rom    vram     bytes (file order, little-endian)

Usage: asm_compat.py IN.s OUT.s
"""
import re
import sys

# mnemonics emitted as raw words (add more here if an assembler rejects them)
RAW = {"vpfxd"}

LINE = re.compile(r"^(\s*/\* [0-9A-F]+ [0-9A-F]+ ([0-9A-F]{8}) \*/\s+)([a-z][a-z0-9.]*)\b(.*)$")


def convert(lines):
    for line in lines:
        m = LINE.match(line)
        if m and m.group(3) in RAW:
            b = bytes.fromhex(m.group(2))
            word = int.from_bytes(b, "little")
            yield f"{m.group(1)}.word 0x{word:08X} /* {m.group(3)}{m.group(4)} */\n"
        else:
            yield line


def main(src, dst):
    with open(src, encoding="utf-8") as f:
        lines = f.readlines()
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(convert(lines))


if __name__ == "__main__":
    main(*sys.argv[1:3])
