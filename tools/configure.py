#!/usr/bin/env python3
"""Check the base executable and generate the splat config for the code decomp.

The game's executable (PSP_GAME/SYSDIR/EBOOT.BIN) is encrypted ("~PSP"
header). Decompiling needs the decrypted ELF/PRX, which every contributor
creates from their own copy of the game (see README, "Setup"), saved as
baserom/EBOOT.BIN.

What this script does:
  1. refuses an encrypted file and explains how to get the decrypted one
  2. reads the ELF header and section table, prints them, and looks for
     compiler identification strings (GCC / SN Systems)
  3. records the SHA-1 of the base executable in config/EBOOT.sha1; the
     build is "matching" when the rebuilt file has exactly this SHA-1
  4. writes config/EBOOT.yaml for splat. Every byte of the file is covered by
     a segment (ELF header, code/data sections, section tables...), so linking
     the split pieces back together reproduces the original file byte for byte.

Usage: configure.py [baserom/EBOOT.BIN] [--root PROJECT_DIR]
"""
import hashlib
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prxreloc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHT_PROGBITS, SHT_NOBITS = 1, 8
SHF_WRITE, SHF_ALLOC, SHF_EXEC = 1, 2, 4
PRX_TYPE = 0xFFA0
# A PRX is linked at address 0; it is disassembled relocated to this base
# (see prxreloc.py) so that addresses cannot be mistaken for small constants.
BASE = 0


def die(msg):
    print(msg)
    sys.exit(1)


def read_elf(buf):
    if buf[:4] == b"~PSP":
        die("baserom/EBOOT.BIN is still encrypted (~PSP header).\n"
            "Create a decrypted dump from your own copy of the game, e.g. with PPSSPP:\n"
            "  Settings > Tools > Developer tools > 'Dump decrypted EBOOT.BIN on game boot',\n"
            "  start the game, then copy PSP/SYSTEM/DUMP/<GAME ID>.BIN to baserom/EBOOT.BIN")
    if buf[:4] != b"\x7fELF" or buf[4] != 1 or buf[5] != 1:
        die("baserom/EBOOT.BIN is not a 32-bit little-endian ELF")
    e_type, e_machine = struct.unpack_from("<HH", buf, 16)
    if e_machine != 8:
        die(f"not a MIPS ELF (e_machine={e_machine})")
    e_entry, e_phoff, e_shoff = struct.unpack_from("<III", buf, 24)
    e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<6H", buf, 40)
    secs = []
    for i in range(e_shnum):
        name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from(
            "<10I", buf, e_shoff + i * e_shentsize)
        secs.append(dict(idx=i, name_off=name, type=typ, flags=flags, addr=addr, off=off,
                         size=size, align=align))
    if e_shstrndx < len(secs):
        st = secs[e_shstrndx]
        tab = buf[st["off"]:st["off"] + st["size"]]
        for s in secs:
            end = tab.find(b"\0", s["name_off"])
            s["name"] = tab[s["name_off"]:end].decode("latin-1") if s["name_off"] < len(tab) else ""
    return dict(type=e_type, entry=e_entry, phoff=e_phoff, phnum=e_phnum, phentsize=e_phentsize,
                shoff=e_shoff, shnum=e_shnum, shentsize=e_shentsize, sections=secs)


def compiler_hints(buf):
    hints = set()
    for m in re.finditer(rb"GCC: \([^)]*\) [0-9][0-9.]*[^\0]{0,40}", buf):
        hints.add(m.group().decode("latin-1", "replace").strip())
    for pat in (rb"SN Systems[^\0]{0,60}", rb"ProDG[^\0]{0,40}", rb"snc[ _-]?[0-9][^\0]{0,20}"):
        for m in re.finditer(pat, buf, re.I):
            hints.add(m.group().decode("latin-1", "replace").strip())
    return sorted(hints)[:10]


def subsegment_type(s):
    if s["type"] == SHT_NOBITS:
        return "bss"
    if s["flags"] & SHF_EXEC:
        return "asm"
    if s["flags"] & SHF_WRITE:
        return "data"
    return "rodata"


def build_yaml(path_rel, sha1, elf, size):
    alloc = [s for s in elf["sections"] if s["flags"] & SHF_ALLOC and s["type"] in (SHT_PROGBITS, SHT_NOBITS)
             and (s["size"] or s["type"] == SHT_NOBITS)]
    alloc.sort(key=lambda s: (s["off"], s["type"] == SHT_NOBITS))
    lines = [
        "name: Pursuit Force (USA)",
        f"sha1: {sha1}",
        "options:",
        "  basename: EBOOT",
        "  base_path: ..",
        f"  target_path: {path_rel}",
        "  platform: psp",
        "  compiler: GCC          # game code looks like SN Systems pspsnc (or-moves); SDK objects GCC 3.3.3, SDK 2.5",
        "  asm_path: asm",
        "  src_path: src",
        "  build_path: build",
        "  asset_path: bin",
        "  ld_script_path: build/EBOOT.ld",
        "  symbol_addrs_path: [config/symbol_addrs.txt, config/symbol_addrs_imports.txt]",
        "  undefined_funcs_auto_path: config/undefined_funcs_auto.txt",
        "  undefined_syms_auto_path: config/undefined_syms_auto.txt",
        "  find_file_boundaries: true",
        "  create_undefined_funcs_auto: true",
        "  create_undefined_syms_auto: true",
        "  ld_bss_is_noload: true",
        "  # no extra alignment/padding in the linker script: the rebuild must be byte-identical",
        "  emit_subalign: false",
        "  add_set_gp_64: false",
        "  ld_discard_section: false   # lld refuses to discard .shstrtab",
        "  ld_align_section_vram_end: false",
        "  ld_align_segment_vram_end: false",
        "  string_encoding: ASCII",
        "  # header for generated .s files; no GNU-only directives (works with llvm-mc and GNU as)",
        '  asm_inc_header: ".include \\"macro.inc\\"\\n\\n.set noat\\n.set noreorder\\n\\n"',
        "segments:",
    ]
    filed = [s for s in alloc if s["type"] != SHT_NOBITS]
    bss = [s for s in alloc if s["type"] == SHT_NOBITS]
    if not filed:
        die("no loadable sections found")
    lines.append(f"  - [0x0, bin, elf_header]")
    # One segment per section: splat orders sections inside a segment by kind
    # (.text, .data, .rodata) rather than by file position, and maps addresses
    # linearly. Bytes between sections are kept verbatim as a blob of the same
    # kind as the section before them (never "pad", which would write zeros).
    gapkind = {"asm": "textbin", "rodata": "rodatabin", "data": "databin"}
    end = filed[0]["off"]
    for i, s in enumerate(filed):
        kind = subsegment_type(s)
        # "seg_" prefix: output sections must not be named like input sections
        # (.text/.data/.got), or the linker merges stray/synthetic sections into them
        name = "seg_" + ((s.get("name") or f"sec{s['idx']}").strip(".").replace(".", "_") or "sec")
        lines += [f"  - name: {name}", "    type: code", f"    start: 0x{s['off']:X}",
                  f"    vram: 0x{s['addr'] + BASE:X}", "    align: 1   # no padding after the segment"]
        sec_end = s["off"] + s["size"]
        nxt = filed[i + 1]["off"] if i + 1 < len(filed) else sec_end
        # the disassembler drops a trailing partial word: round the section up to
        # 4 bytes when the bytes after it are padding before the next section
        sec_end = max(sec_end, min((sec_end + 3) & ~3, nxt))
        last = i + 1 == len(filed)
        lines += ["    subsegments:", f"      - [0x{s['off']:X}, {kind}, {name}]"]
        if nxt > sec_end:
            lines.append(f"      - [0x{sec_end:X}, {gapkind[kind]}, {name}_gap]")
        end = max(sec_end, nxt)
    # .bss gets its own segment so it is placed at its exact original address
    # (it is usually aligned past the end of the last data section)
    for b in bss:
        bname = (b.get("name") or "bss").strip(".")
        lines += [f"  - name: seg_{bname}", "    type: code", f"    start: 0x{end:X}",
                  f"    vram: 0x{b['addr'] + BASE:X}", f"    bss_size: 0x{b['size']:X}", "    align: 1",
                  "    subsegments:",
                  f"      - {{ start: 0x{end:X}, type: bss, vram: 0x{b['addr'] + BASE:X}, name: {bname} }}"]
    # everything after the loaded image: symbol/string tables, section header table
    lines.append(f"  - [0x{end:X}, bin, elf_tail]")
    lines.append(f"  - [0x{size:X}]")
    return "\n".join(lines) + "\n"


def import_symbols(buf, elf, base):
    """Name the PSP system-call stubs from .lib.stub, using config/psp_nids.txt."""
    nidfile = os.path.join(ROOT, "config", "psp_nids.txt")
    names = {}
    if os.path.exists(nidfile):
        for line in open(nidfile):
            parts = line.split("//")[0].split()
            if len(parts) == 2:
                names[int(parts[0], 16)] = parts[1]
    secs = {s.get("name"): s for s in elf["sections"]}

    def at(addr, n=4):  # read bytes at an (unrelocated) address
        for s in elf["sections"]:
            if s["type"] == SHT_PROGBITS and s["addr"] <= addr < s["addr"] + s["size"] and s["flags"] & SHF_ALLOC:
                return buf[s["off"] + addr - s["addr"]:][:n]
        raise ValueError(hex(addr))

    out = []
    st = secs.get(".lib.stub")
    if not st:
        return out
    for o in range(st["off"], st["off"] + st["size"], 0x14):
        libp, _ver, _attr, _esz, _nvar, nfunc, nidp, stubp = struct.unpack_from("<IHHBBHII", buf, o)
        lib = at(libp, 64).split(b"\0")[0].decode()
        for k in range(nfunc):
            nid = struct.unpack("<I", at(nidp + 4 * k))[0]
            name = names.get(nid, f"{lib}_{nid:08X}")
            out.append(f"{name} = 0x{stubp + 8 * k + base:08X}; // type:func // {lib} NID 0x{nid:08X}")
    return out


def main(argv):
    global ROOT
    if "--root" in argv:  # project directory (default: this repository)
        i = argv.index("--root")
        ROOT = os.path.abspath(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    path = argv[0] if argv else os.path.join(ROOT, "baserom", "EBOOT.BIN")
    if not os.path.exists(path):
        die(f"{path} not found. See README, 'Setup'.")
    buf = open(path, "rb").read()
    elf = read_elf(buf)
    sha1 = hashlib.sha1(buf).hexdigest()
    kind = {2: "ELF executable", PRX_TYPE: "PSP PRX (relocatable module)"}.get(elf["type"], hex(elf["type"]))
    print(f"{path}: {len(buf)} bytes, {kind}, entry 0x{elf['entry']:X}, SHA-1 {sha1}")
    for s in elf["sections"]:
        if s["type"]:
            print(f"  [{s['idx']:2d}] {s.get('name', ''):24s} type {s['type']:#x} flags {s['flags']:#x} "
                  f"addr 0x{s['addr']:08X} off 0x{s['off']:06X} size 0x{s['size']:06X}")
    hints = compiler_hints(buf)
    print("compiler hints:", hints or "none found (check the .comment section / string table by hand)")
    cfg = os.path.join(ROOT, "config")
    os.makedirs(cfg, exist_ok=True)
    open(os.path.join(cfg, "EBOOT.sha1"), "w", newline="\n").write(f"{sha1}  build/EBOOT.BIN\n")
    global BASE
    split_path, split_buf = path, buf
    if elf["type"] == PRX_TYPE:
        # split (and rebuild) the relocated module; the build undoes the
        # relocation at the end and compares with the original SHA-1
        BASE = prxreloc.DEFAULT_BASE
        split_buf = prxreloc.relocate(buf, BASE)
        if prxreloc.relocate(split_buf, BASE, undo=True) != buf:
            die("internal error: relocating the PRX is not reversible")
        split_path = os.path.splitext(path)[0] + ".reloc.elf"
        open(split_path, "wb").write(split_buf)
        print(f"relocated to 0x{BASE:08X}: {split_path}")
    rel = os.path.relpath(split_path, ROOT).replace(os.sep, "/")
    open(os.path.join(cfg, "EBOOT.yaml"), "w").write(
        build_yaml(rel, hashlib.sha1(split_buf).hexdigest(), elf, len(buf)))
    sym = os.path.join(cfg, "symbol_addrs.txt")
    if not os.path.exists(sym) or "entrypoint" in open(sym).read().split("\n", 2)[1]:
        open(sym, "w").write(f"// name = address; // type:func  (add symbols here as functions get identified)\n"
                             f"entrypoint = 0x{elf['entry'] + BASE:08X}; // type:func\n")
    imports = import_symbols(buf, elf, BASE)
    with open(os.path.join(cfg, "symbol_addrs_imports.txt"), "w") as f:
        f.write("// generated by configure.py from .lib.stub + config/psp_nids.txt\n" + "\n".join(imports) + "\n")
    print(f"wrote config/EBOOT.yaml, config/EBOOT.sha1, config/symbol_addrs.txt, "
          f"config/symbol_addrs_imports.txt ({len(imports)} imports)")


if __name__ == "__main__":
    main(sys.argv[1:])
