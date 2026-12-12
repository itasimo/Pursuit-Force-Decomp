#!/usr/bin/env python3
"""Write include/psp_imports.h: prototypes for every PSP system function the
game imports, taken from the PSPSDK headers and reduced to the project's
basic types (s32, u32, s64, f32, pointers).

Without them m2c and the C drafts only see `s32 f();`, so m2c leaves out
arguments it can't see being used (64-bit offsets, pass-through arguments).

Needs build/m2c/pspsdk.i, the preprocessed SDK headers:

    docker run --rm -v "$PWD:/src" pursuitforce-decomp sh -c 'cd /usr/local/pspdev/psp/sdk/include &&
      for h in psp*.h; do echo "#include <$h>"; done > /tmp/all.c &&
      psp-gcc -E -P -I. /tmp/all.c -o /src/build/m2c/pspsdk.i'

(pspgu.h, pspgum.h and pspdebug.h can be left out.)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK = os.path.join(ROOT, "build", "m2c", "pspsdk.i")
IMPORTS = os.path.join(ROOT, "config", "symbol_addrs_imports.txt")
OUT = os.path.join(ROOT, "include", "psp_imports.h")

BASIC = {
    "void": "void", "char": "s8", "signed char": "s8", "unsigned char": "u8",
    "short": "s16", "short int": "s16", "unsigned short": "u16", "unsigned short int": "u16",
    "int": "s32", "signed int": "s32", "signed": "s32", "unsigned int": "u32", "unsigned": "u32",
    "long": "s32", "long int": "s32", "unsigned long": "u32", "unsigned long int": "u32",
    "long long": "s64", "long long int": "s64", "unsigned long long": "u64",
    "unsigned long long int": "u64", "float": "f32", "double": "f64", "_Bool": "s32",
}


# imports this SDK version doesn't declare
MANUAL = {
    "sceKernelGetModuleId": "s32 sceKernelGetModuleId(void);",
    "sceKernelSetCompilerVersion": "s32 sceKernelSetCompilerVersion(s32);",
    "sceKernelPrintf": "s32 sceKernelPrintf(void *, ...);",
    "sceKernelPowerTick": "s32 sceKernelPowerTick(s32);",
    "sceKernelPowerLock": "s32 sceKernelPowerLock(s32);",
    "sceKernelPowerUnlock": "s32 sceKernelPowerUnlock(s32);",
    "sceMpegAvcDecodeFlush": "s32 sceMpegAvcDecodeFlush(void *);",
}


def _norm(t):
    """Canonical word order: 'long unsigned int' -> 'unsigned long int'."""
    w = t.split()
    sign = [x for x in w if x in ("signed", "unsigned")]
    rest = [x for x in w if x not in ("signed", "unsigned")]
    return " ".join(sign + rest)


def typedefs(text):
    """{name: resolved basic type, or None when it is a struct/union/function}."""
    td = {}
    for m in re.finditer(r"\btypedef\s+([^;{}()]+?)\s+(\w+)\s*;", text):
        td[m.group(2)] = m.group(1).strip()
    for m in re.finditer(r"\btypedef\s+(?:struct|union|enum)\s*\w*\s*\{.*?\}\s*(\w+)\s*;", text, re.S):
        td[m.group(1)] = "enum" if re.search(r"typedef\s+enum", m.group(0)) else "struct"
    for m in re.finditer(r"\btypedef\s+[^;]*?\(\s*\*\s*(\w+)\s*\)\s*\(", text):
        td[m.group(1)] = "funcptr"
    return td


def basic(t, td, depth=0):
    """Basic type for C type text t (no declarator name)."""
    t = re.sub(r"\b(const|volatile|struct|union|enum|extern|static|inline|__inline__)\b", " ", t)
    stars = t.count("*")
    t = _norm(" ".join(t.replace("*", " ").split()))
    if stars:
        return "void *"
    if t in BASIC:
        return BASIC[t]
    if t in td and depth < 10:
        r = td[t]
        if r == "enum":
            return "s32"
        if r in ("struct", "funcptr"):
            return "void *" if r == "funcptr" else None
        return basic(r, td, depth + 1)
    return None


def param_type(p, td):
    p = p.strip()
    if p == "...":
        return "..."
    if re.search(r"\(\s*\*", p):          # function pointer parameter
        return "void *"
    if "[" in p:                            # array parameter decays to a pointer
        return "void *"
    m = re.match(r"^(.*?)(\w+)$", p)
    words = p.replace("*", " ").split()
    # drop a trailing parameter name (anything that is not a type word)
    if m and len(words) > 1 and words[-1] not in BASIC and words[-1] not in td and \
            words[-1] not in ("int", "char", "short", "long", "unsigned", "signed", "float", "double"):
        p = m.group(1)
    return basic(p, td)


def main():
    if not os.path.exists(SDK):
        print("missing", SDK, "- see the docstring")
        return 1
    text = open(SDK, encoding="utf-8", errors="replace").read()
    td = typedefs(text)
    names = re.findall(r"^(\w+) = 0x", open(IMPORTS).read(), re.M)
    out, missing = [], []
    for name in names:
        if name in MANUAL:
            out.append(MANUAL[name])
            continue
        m = re.search(r"(?:^|[;}\n])\s*([\w\s\*]+?)\b" + name + r"\s*\(([^)]*(?:\([^)]*\)[^)]*)*)\)\s*(?:__attribute__\s*\(\(.*?\)\))?\s*;",
                      text)
        if not m:
            missing.append(name)
            continue
        ret = basic(m.group(1), td)
        params = [] if m.group(2).strip() in ("", "void") else re.split(r",(?![^(]*\))", m.group(2))
        ptypes = [param_type(p, td) for p in params]
        if ret is None or None in ptypes:
            missing.append(name)
            continue
        out.append(f"{ret}{'' if ret.endswith('*') else ' '}{name}({', '.join(ptypes) or 'void'});")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("/* PSP system functions the game imports; generated by tools/import_protos.py\n"
                " * from the PSPSDK headers. Imports not found there are left undeclared. */\n"
                "#ifndef PSP_IMPORTS_H\n#define PSP_IMPORTS_H\n\n#include \"common.h\"\n\n"
                + "\n".join(out) + "\n\n#endif\n")
    print(f"{len(out)} prototype(s) -> {os.path.relpath(OUT, ROOT)}; not found: {' '.join(missing) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
