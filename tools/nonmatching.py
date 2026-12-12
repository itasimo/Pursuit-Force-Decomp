#!/usr/bin/env python3
"""Prepare the NON_MATCHING build: game assembly + decompiled C, relinked as a
normal relocatable PRX.

What it does:
  1. copies asm/ to OUT/asm/ without the code of every function that a C
     object now defines (names from `psp-nm`, given in --c-funcs); with
     --keep-holes they become zero-filled holes of the same size instead, so
     every original address stays the same;
  2. rewrites symbols whose value lies outside the module (splat named some
     plain constants, e.g. D_20 = 0x20, func_0 = 0) back into numbers, so the
     linker does not emit relocations for them;
  3. writes OUT/EBOOT.ld, a PSPSDK-style PRX linker script (base 0) that puts
     every split object into its original output section (.text,
     .sceStub.text.*, .lib.ent, ..., .rodata, .data, .bss), puts the C code
     and data in new sections after .bss, and defines the addresses splat did not label (call targets and
     data inside a labelled object) as "containing label + offset" so they
     move with it.
  4. rewrites relocated values the split printed as numbers (pointers in
     data, some lui/load pairs) as "label + offset", using the original
     relocation table, so the new PRX relocates them too.
The Makefile then assembles, links with `psp-ld -q` and runs `psp-prxgen`.

Usage: nonmatching.py --c-funcs FILE --out DIR [--keep-holes] [C_OBJ ...]
"""
import bisect
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asm_compat  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE, END = 0x08800000, 0x08A30000  # module range in the relocated split

# split segment (output section of build/EBOOT.ld) -> PRX section name
SECTION = {
    "seg_text": ".text", "seg_lib_ent_top": ".lib.ent.top", "seg_lib_ent": ".lib.ent",
    "seg_lib_ent_btm": ".lib.ent.btm", "seg_lib_stub_top": ".lib.stub.top",
    "seg_lib_stub": ".lib.stub", "seg_lib_stub_btm": ".lib.stub.btm",
    "seg_rodata_sceModuleInfo": ".rodata.sceModuleInfo",
    "seg_rodata_sceResident": ".rodata.sceResident", "seg_rodata_sceNid": ".rodata.sceNid",
    "seg_rodata": ".rodata", "seg_data": ".data", "seg_ctors": ".ctors", "seg_dtors": ".dtors",
    "seg_cplinit": ".cplinit", "seg_psp_lib_markimport_": ".psp_lib_markimport_",
    "seg_psp_lib_mark_": ".psp_lib_mark_", "seg_linkonce_d": ".linkonce.d",
}
ALIGN = {".text": 16, ".rodata": 64, ".data": 16, ".cplinit": 8}
LABEL_ADDR = re.compile(r"^[gd]label (\S+)\n(?:.*\n)*?\s+/\* (?:[0-9A-F]+ )?(08[89A][0-9A-F]{5})\b", re.M)
FUNC_BLOCK = re.compile(r"^(?:nonmatching (\S+), \S+\n\n)?glabel (\S+)\n.*?^endlabel \2\n", re.S | re.M)
NO_SUBST = ("glabel", "dlabel", "jlabel", "ehlabel", "alabel", "nonmatching", "endlabel", "enddlabel", ".size")


def read_symfile(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*(\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+);", line)
        if m:
            out[m.group(1)] = int(m.group(2), 0)
    return out


def parse_ld():
    """Ordered (segment, [(object, input section)]) from splat's linker script."""
    segs, cur = [], None
    for line in open(os.path.join(ROOT, "build", "EBOOT.ld"), encoding="utf-8"):
        m = re.match(r"\s+\.(\w+)\s.*:", line)
        if m:
            cur = (m.group(1), [])
            segs.append(cur)
            continue
        m = re.match(r"\s+(build/\S+\.o)\((\.\w+)\);", line)
        if m and cur:
            cur[1].append((m.group(1), m.group(2)))
    return segs


INSN = re.compile(r"^(\s*/\* [0-9A-F]+ [0-9A-F]{8} [0-9A-F]{8} \*/\s+).*$", re.M)


def hollow_functions(text, names, keep_holes=False):
    """Remove the given functions' code (the C version defines them).

    Every other label inside stays, at the place the code was. By default the
    code is dropped, so everything after it moves up: safe because every
    reference to module code and data is a symbol (relocation_fixes), and the
    PSP has too little spare memory for both the old code size and the C.
    keep_holes leaves zero-filled holes of the same size instead, so every
    original address stays the same."""
    removed, alt = set(), []
    if not names:
        return text, removed, alt

    def repl(m):
        name = m.group(2)
        if name not in names:
            return m.group(0)
        removed.add(name)
        body = m.group(0)
        alt.extend(re.findall(r"^alabel (\S+)", body, re.M))
        body = re.sub(r"^(nonmatching|glabel|endlabel) .*\n", "", body, flags=re.M)
        if keep_holes:
            return INSN.sub(lambda i: i.group(1) + ".word 0", body)
        return INSN.sub("", body)

    return FUNC_BLOCK.sub(repl, text), removed, alt


LINE_AT = re.compile(r"^(\s*/\* [0-9A-F]+ ([0-9A-F]{8})(?: [0-9A-F]{8})? \*/\s+)(.*)$")


def relocation_fixes(symexpr):
    """vram -> replacement for every value the original relocation table
    relocates but the split printed as a plain number. Without a symbol the
    rebuilt PRX would have no relocation there and the value would stay
    wrong once the PSP loads the module at its real address."""
    import prxreloc
    raw = open(os.path.join(ROOT, "baserom", "EBOOT.BIN"), "rb").read()
    segs, rels = prxreloc.parse(raw)
    img = prxreloc.relocate(bytearray(raw), BASE)

    def word(va):
        for off, vaddr, size in segs:
            if vaddr <= va - BASE < vaddr + size:
                return int.from_bytes(img[off + va - BASE - vaddr:][:4], "little")
        raise ValueError(hex(va))

    fixes, hi = {}, None
    for i, (off, typ, ob, _ab) in enumerate(rels):
        va = BASE + segs[ob][1] + off
        w = word(va)
        if typ == 2:
            fixes[va] = ("word", symexpr(w))
        elif typ == 5:
            hi = w & 0xFFFF
            lo = next((word(BASE + segs[o][1] + f) for f, t, o, _ in rels[i + 1:] if t == 6), 0)
            target = ((hi << 16) + ((lo & 0xFFFF) ^ 0x8000) - 0x8000) & 0xFFFFFFFF
            fixes[va] = ("hi", symexpr(target))
        elif typ == 6 and hi is not None:
            target = ((hi << 16) + ((w & 0xFFFF) ^ 0x8000) - 0x8000) & 0xFFFFFFFF
            fixes[va] = ("lo", symexpr(target), w & 0xFFFF)
    return fixes


def apply_fixes(text, fixes):
    out, skip = [], 0
    lines = text.split("\n")
    for line in lines:
        if skip:
            skip -= 1
            continue
        m = LINE_AT.match(line)
        fx = m and fixes.get(int(m.group(2), 16))
        if not fx:
            out.append(line)
            continue
        head, body = m.group(1), m.group(3)
        if fx[0] == "word":
            if body.startswith(".word 0x"):
                line = head + ".word " + fx[1]
            elif body.startswith(".byte"):
                line, skip = head + ".word " + fx[1], 3   # pointer printed as 4 bytes
        elif fx[0] == "hi" and "%hi(" not in body:
            line = re.sub(r"\(0x[0-9A-Fa-f]+ >> 16\)|0x[0-9A-Fa-f]+$", f"%hi({fx[1]})", line)
        elif fx[0] == "lo" and "%lo(" not in body:
            imm = fx[2] - 0x10000 if fx[2] & 0x8000 else fx[2]
            pat = r"-0x%X\b" % -imm if imm < 0 else r"(?<![-\w])0x%X\b" % imm
            pat = r"\(0x[0-9A-Fa-f]+ & 0xFFFF\)|" + pat
            line, n = re.subn(pat, f"%lo({fx[1]})", line[len(head):], count=1)
            line = head + line if n else m.group(0)
        out.append(line)
    return "\n".join(out)


def original_sections():
    """{section name: address} from the original PRX's section headers."""
    import struct
    b = open(os.path.join(ROOT, "baserom", "EBOOT.BIN"), "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x2E)
    secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
    strtab = secs[shstrndx][4]
    out = {}
    for sec in secs:
        name = b[strtab + sec[0]:b.index(b"\0", strtab + sec[0])].decode()
        if sec[3] or name == ".bss":
            out[name] = sec[3]
    return out


def prepared_asm():
    """({path: asm text}, const_sub, inside, labels) with relocated values symbolized.

    const_sub(text) writes splat's symbols for plain numbers (D_20, func_0, ...)
    back as numbers. Shared with tools/m2c_auto.py so drafts see the same asm."""
    consts, inside = {}, {}
    for f in ("undefined_syms_auto.txt", "undefined_funcs_auto.txt"):
        for k, v in read_symfile(os.path.join(ROOT, "config", f)).items():
            (inside if BASE <= v < END else consts)[k] = v
    const_re = re.compile(r"\b(" + "|".join(map(re.escape, sorted(consts, key=len, reverse=True))) + r")\b")

    texts = {}
    for dirpath, _, files in os.walk(os.path.join(ROOT, "asm")):
        for fn in files:
            if fn.endswith(".s"):
                src = os.path.join(dirpath, fn)
                texts[os.path.relpath(src, ROOT)] = open(src, encoding="utf-8").read()
    labels = sorted((int(m.group(2), 16), m.group(1)) for t in texts.values() for m in LABEL_ADDR.finditer(t))
    starts = [a for a, _ in labels]

    def symexpr(value):
        i = bisect.bisect_right(starts, value) - 1
        addr, name = labels[i]
        return name if addr == value else f"{name} + 0x{value - addr:X}"

    fixes = relocation_fixes(symexpr)
    texts = {rel: apply_fixes(t, fixes) for rel, t in texts.items()}

    def const_sub(text):
        return "".join(l if l.lstrip().startswith(NO_SUBST) else const_re.sub(lambda m: hex(consts[m.group(1)]), l)
                       for l in text.splitlines(keepends=True))

    return texts, const_sub, inside, labels


def main(argv):
    if "--c-funcs" not in argv or "--out" not in argv:
        print(__doc__)
        return 2
    cfile = argv[argv.index("--c-funcs") + 1]
    out = argv[argv.index("--out") + 1]
    c_objs = [a for a in argv if a.endswith(".o")]
    c_funcs = set(open(cfile).read().split()) if os.path.exists(cfile) else set()

    texts, const_sub, inside, labels = prepared_asm()
    starts = [a for a, _ in labels]

    removed_all = set()
    for rel, text in texts.items():
        text, removed, alt = hollow_functions(text, c_funcs, "--keep-holes" in argv)
        removed_all |= removed
        if alt:
            print("error: functions with a second entry point cannot be replaced yet:", " ".join(alt))
            return 1
        lines = const_sub(text).splitlines(keepends=True)
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(asm_compat.convert(lines))
    missing = c_funcs - removed_all
    if missing:
        print("note: defined in C but not in the asm (new helpers?):", " ".join(sorted(missing)))

    lines = ['OUTPUT_FORMAT("elf32-littlemips")', "OUTPUT_ARCH(mips:allegrex)", "ENTRY(entrypoint)",
             "SECTIONS", "{", "  . = 0;"]
    sections, bss = {}, []
    for seg, objs in parse_ld():
        objs = [(o.replace("build/asm/", f"{out}/asm/"), s) for o, s in objs]
        if seg.endswith("_bss"):
            bss += objs
            continue
        name = SECTION.get(seg)
        if seg.startswith("seg_sceStub_text_"):
            name = ".sceStub.text." + seg[len("seg_sceStub_text_"):]
        if name:
            sections.setdefault(name, []).extend(objs)
    # Code removed for C moves everything after it. Start each section at the
    # same offset within a 4 KB page as in the original, so every object keeps
    # its original alignment (cache-line / DMA buffers need more than the
    # section's nominal alignment; without this the game broke depending on
    # how much code had moved).
    orig = original_sections()

    def page_pad(name):
        return f"  . = . + ((0x{orig[name]:X} - .) & 0xFFF);" if name in orig else None

    for name, objs in sections.items():
        body = " ".join(f"{o}({s})" for o, s in objs)
        lines += filter(None, [page_pad(name)])
        lines.append(f"  {name} ALIGN({ALIGN.get(name, 4)}) : {{ {body} }}")
    body = " ".join(f"{o}({s})" for o, s in bss)
    lines += filter(None, [page_pad(".bss")])
    lines.append(f"  .bss ALIGN(64) : {{ {body} }}")
    # decompiled code and its data come after everything original, so no
    # original address changes
    for name, pat in ((".c.text", "(.text .text.*)"), (".c.rodata", "(.rodata .rodata.* .rodata1)"),
                      (".c.data", "(.data .data.* .sdata .sdata.*)"),
                      (".c.bss", "(.bss .bss.* .sbss .sbss.* COMMON)")):
        lines.append(f"  {name} ALIGN(16) : {{ {' '.join(o + pat for o in c_objs)} }}")
    lines.append("  /DISCARD/ : { *(.comment) *(.pdr) *(.MIPS.abiflags) *(.reginfo) *(.gnu.attributes) *(.mdebug.*) }")
    lines.append("}")
    for name, addr in sorted(inside.items(), key=lambda kv: kv[1]):
        i = bisect.bisect_right(starts, addr) - 1
        base_addr, base_name = labels[i]
        if base_name in removed_all:
            print(f"error: {name} points inside {base_name}, which is now C; keep that function in asm")
            return 1
        lines.append(f"{name} = {base_name} + 0x{addr - base_addr:X};")
    with open(os.path.join(out, "EBOOT.ld"), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"non-matching: {len(removed_all)} function(s) from C, {len(c_objs)} C object(s), "
          f"{len(inside)} unlabelled address(es) tied to their label")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
