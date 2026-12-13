#!/usr/bin/env python3
"""Machine-decompile every game function m2c can handle into build/nm/auto/.

The non-matching build links these objects in place of the asm, so the whole
game runs from C. Nothing here is committed: it is regenerated from the
asm, and hand-cleaned functions in src/ always win over drafts.

Pipeline:
 1. Take asm/seg_text.s exactly as the non-matching build sees it: every value
    the original relocation table relocates is a symbol (tools/nonmatching.py),
    otherwise the C would contain absolute addresses the PSP never relocates.
 2. Run m2c once over all functions (EABI target: args in $a0-$t3, $f12-$f19)
    so prototypes are inferred from callers and callees together.
 3. Keep functions m2c translated without errors, rewrite their stack variables
    as views into one 16-byte aligned buffer laid out like the original frame
    (m2c splits structs on the stack into unrelated variables; the game passes
    their address around and VFPU code expects 16-byte alignment).
 4. Compile each with pspsnc and accept it only when the object calls the same
    functions (same counts) and touches the same globals as the original.

Usage: m2c_auto.py [--regen] [--jobs N] [FUNC ...]
  --regen   rerun m2c even if the asm did not change (takes ~4 minutes)
  FUNC      only (re)build these functions
"""
import collections
import concurrent.futures
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m2c_func  # noqa: E402
import nonmatching  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# overridable to try pipeline changes without touching the build's drafts
WORK = os.environ.get("M2C_WORK") or os.path.join(ROOT, "build", "m2c")
AUTO = os.environ.get("M2C_AUTO") or os.path.join(ROOT, "build", "nm", "auto")
SNC = os.path.join(ROOT, "tools", "compilers", "pspsnc_1.2.7503.0", "pspsnc.exe")
SNC_FLAGS = ["-O2", "-c", "-I", "include", "-I", "src", "-I", os.path.relpath(AUTO, ROOT)]

DEF_RE = re.compile(r"^(?!static\b|extern\b)[A-Za-z_][^;\n]*?\b(\w+)\(([^;\n]*)\) \{$", re.M)
SPVAR_RE = re.compile(r"^    ([A-Za-z_][\w ]*?(?: ?\*+)?) ?\b(sp([0-9A-F]+))((?:\[[^\]]*\])?);\n", re.M)
ABS_ADDR = re.compile(r"\b0x0?8[89A][0-9A-Fa-f]{5}\b")


# ---------------------------------------------------------------- inputs

def prepared_functions():
    """[(name, asm body)] of seg_text with relocated values symbolized, plus
    the names that must stay asm (other code jumps into their middle)."""
    texts, const_sub, inside, labels = nonmatching.prepared_asm()
    rel = next(r for r in texts if r.replace(os.sep, "/").endswith("asm/seg_text.s"))
    text = const_sub(texts[rel])
    funcs = [(m.group(1), m.group(2)) for m in m2c_func.BLOCK.finditer(text)]

    owner = {}
    for name, body in funcs:
        for lab in re.findall(r"^\s*(?:jlabel )?(\.?L[0-9A-F]{8}|jtbl_\w+|\w+):?\s*$", body, re.M):
            owner[lab.rstrip(":")] = name
        for lab in re.findall(r"^(?:jlabel|alabel|ehlabel) (\S+)", body, re.M):
            owner[lab] = name
    keep_asm = set()
    for name, body in funcs:
        if re.search(r"^alabel ", body, re.M):
            keep_asm.add(name)
    # labels referenced from somewhere other than their own function
    for path, t in texts.items():
        for m in re.finditer(r"^glabel (\S+)\n(.*?)^endlabel \1\n", t, re.S | re.M):
            for ref in set(re.findall(r"\.L[0-9A-F]{8}\b", m.group(2))):
                if ref in owner and owner[ref] != m.group(1):
                    keep_asm.add(owner[ref])
        for ref in set(re.findall(r"^\s*/\*.*\*/\s+\.word (\.L[0-9A-F]{8})\b", t, re.M)):
            pass  # jump tables: their function is rejected by m2c anyway
    # addresses the linker script ties to "label + offset" inside a function
    starts = [a for a, _ in labels]
    import bisect
    for addr in inside.values():
        i = bisect.bisect_right(starts, addr) - 1
        keep_asm.add(labels[i][1])
    return funcs, keep_asm


def src_functions():
    names = set()
    for dp, _, fs in os.walk(os.path.join(ROOT, "src")):
        for f in fs:
            if f.endswith(".c"):
                t = open(os.path.join(dp, f), encoding="utf-8").read()
                names |= set(m.group(1) for m in DEF_RE.finditer(t))
                names |= set(re.findall(r"^\w[^;\n]*\b(func_[0-9A-F]{8})\([^;]*\)\s*\n\{", t, re.M))
    return names


def run_m2c(funcs, force, extra_ctx="", tag="all"):
    os.makedirs(WORK, exist_ok=True)
    asm = m2c_func.macros() + "".join(m2c_func.convert(n, b) for n, b in funcs)
    ctx = m2c_func.context() + "\n" + extra_ctx
    key = hashlib.sha1((asm + ctx).encode()).hexdigest()
    out = os.path.join(WORK, tag + ".c")
    stamp = os.path.join(WORK, tag + ".key")
    if not force and os.path.exists(out) and os.path.exists(stamp) and open(stamp).read() == key:
        return open(out, encoding="utf-8").read()
    open(os.path.join(WORK, "all.s"), "w", encoding="utf-8").write(asm)
    open(os.path.join(WORK, tag + "_ctx.c"), "w", encoding="utf-8").write(ctx)
    print(f"running m2c ({tag}) over", len(funcs), "functions (a few minutes)...", flush=True)
    with open(out, "w", encoding="utf-8") as f:
        subprocess.run(m2c_func.find_m2c() + ["-t", "mipsee-gcc-c", "--context", os.path.join(WORK, tag + "_ctx.c"),
                                              "--valid-syntax", "--deterministic-vars", os.path.join(WORK, "all.s")],
                       stdout=f, stderr=subprocess.DEVNULL)
    open(stamp, "w").write(key)
    return open(out, encoding="utf-8").read()


def split_output(text):
    """(globals header, {name: function source})"""
    defs = list(DEF_RE.finditer(text))
    header = text[:defs[0].start()] if defs else text
    header = re.sub(r"/\*.*?\*/", "", header, flags=re.S)   # warnings / failures
    # keep declarations only (m2c also prints assembler-macro warnings here)
    header = "\n".join(l for l in header.splitlines() if l.rstrip().endswith(";"))
    funcs = {}
    for m in defs:
        end = text.index("\n}\n", m.start()) + 3
        funcs[m.group(1)] = text[m.start():end]
    return header, funcs


PROTO_RE = re.compile(r"^(.*?\b)(\w+)\((.*)\);(?:\s*/\*.*\*/)?$")


def signatures(drafts):
    """{name: (return type text, [parameter types])} from m2c's definitions:
    what each function really reads, unlike the prototypes guessed from callers."""
    sig = {}
    for name, src in drafts.items():
        if "M2C_ERROR" in src:
            continue   # e.g. VFPU code: m2c may miss parameters it reads
        m = re.match(r"^(.*?\b)(\w+)\((.*)\) \{$", src.split("\n", 1)[0])
        if m:
            ps = [] if m.group(3) in ("", "void") else split_args(m.group(3))
            sig[name] = (m.group(1), [re.sub(r"\s*\b\w+$", "", p).strip() or p for p in ps])
    return sig


IMPORTS = {}
PROTOS = {}
PASS_THROUGH = set()   # functions handing argument registers on to an indirect call
# a float taken from an indirect call's integer result ($v0 instead of $f0)
INDIRECT_FLOAT = re.compile(r"M2C_BITWISE\(f(?:32|64), (?!func_)(?:\w+|M2C_FIELD\([^;]*?\))\(")
INT_ARGS = ["$a0", "$a1", "$a2", "$a3", "$t0", "$t1", "$t2", "$t3"]
FLT_ARGS = [f"$f{i}" for i in range(12, 20)]
NO_DEST = re.compile(r"^(s[bhw]|swc1|swl|swr|sv\.|svl\.|svr\.|b|j|c\.|mt(hi|lo|c1)|ctc1|mult|div|madd|msub|teq|sync|cache)")


def insns(body):
    """[(op, [operands])] of a function's asm text; labels become ("label", [name])."""
    out = []
    for line in body.splitlines():
        line = re.sub(r"/\*.*?\*/", "", line).strip()
        if not line:
            continue
        m = re.match(r"^(?:jlabel|alabel)\s+(\S+)|^(\.?\w+):$", line)
        if m:
            out.append(("label", [m.group(1) or m.group(2)]))
            continue
        if line.startswith(("glabel", "endlabel", "ehlabel", "nonmatching", ".")):
            continue
        op, _, rest = line.partition(" ")
        out.append((op, [o.strip() for o in rest.split(",")] if rest.strip() else []))
    return out


def falls_through(body):
    """True if execution can run off the end of the function into the next one
    (a fragment sharing its tail with the following function). A C draft would
    return there instead."""
    ops = [(op, a) for op, a in insns(body) if op != "label"]
    if len(ops) < 2:
        return True
    op, a = ops[-2]  # the last instruction is the delay slot of the final jump
    if op in ("jr", "j", "b"):
        return False
    if op in ("beq", "beql") and a[:2] == ["$zero", "$zero"]:
        return False
    if op in ("jal", "jalr"):  # call to a function that never returns (exit, abort)
        return False
    return True


def regs_in(operand):
    return re.findall(r"\$\w+", operand)


def arity(sig_entry):
    """(integer argument registers used, float argument registers used).
    A 64-bit integer takes an even-aligned register pair."""
    ints = flts = 0
    for t in sig_entry[1]:
        if "*" not in t and re.search(r"\b(f32|float)\b", t):
            flts += 1
        elif "*" not in t and re.search(r"\b(s64|u64|f64|double|long long)\b", t):
            ints += (ints & 1) + 2
        else:
            ints += 1
    return min(ints, 8), flts


def interface(funcs, sig):
    """What the asm needs from each function's C signature:
    {name: (int args read, float args read, returns value)}.
    Args: registers read at entry before written (including ones handed
    straight on to a call). Return: some caller reads $v0/$f0 after the call
    ("f" when a caller reads $f0: the value is a float).

    An indirect call (jalr) may read any argument register, so a register
    that reaches one unchanged is a parameter if some caller sets it before
    the call (a wrapper handing its arguments on to a virtual method)."""
    code = {name: insns(body) for name, body in funcs}
    returns = collections.defaultdict(bool)
    set_by_callers = collections.defaultdict(set)
    for name, ins in code.items():
        for i, (op, ops) in enumerate(ins):
            if op != "jal" or not ops:
                continue
            # argument registers this caller writes just before the call
            back = ins[max(0, i - 12):i] + ins[i + 1:i + 2]   # + delay slot
            stop = max([k for k, (o, _) in enumerate(back[:-1])
                        if o == "label" or o.startswith(("b", "j"))], default=-1)
            for o, a in back[stop + 1:]:
                if o != "label" and a and not NO_DEST.match(o):
                    set_by_callers[ops[0]].update(r for r in regs_in(a[0]) if r in INT_ARGS + FLT_ARGS)
            window = ins[i + 2:i + 10]
            for k, (op2, ops2) in enumerate(window):
                if op2 == "label" or op2 in ("jal", "jalr", "j"):
                    break
                if op2.startswith("b") and k + 1 < len(window) and window[k + 1][0] != "label":
                    # a branch's delay slot runs before it; check it too
                    d_op, d_ops = window[k + 1]
                    d_dest = None if NO_DEST.match(d_op) or not d_ops else d_ops[0]
                    d_src = [r for n, o in enumerate(d_ops) if not (d_dest and n == 0) for r in regs_in(o)]
                    if "$v0" in d_src or "$f0" in d_src:
                        returns[ops[0]] = "f" if "$f0" in d_src else (returns[ops[0]] or True)
                        break
                dest = None if NO_DEST.match(op2) or not ops2 else ops2[0]
                srcs = [r for k, o in enumerate(ops2) if not (dest and k == 0) for r in regs_in(o)]
                if dest and "(" in dest:
                    srcs += regs_in(dest)
                if "$v0" in srcs or "$f0" in srcs:
                    returns[ops[0]] = "f" if "$f0" in srcs else (returns[ops[0]] or True)
                    break
                if dest in ("$v0", "$f0") or op2.startswith("b"):
                    break
    need = {}
    for name, ins in code.items():
        live = entry_live(ins, sig)
        if any(op == "jalr" for op, _ in ins):
            through = entry_live(ins, sig, jalr_args=True) - live
            live |= through & set_by_callers[name]
            # m2c guesses an indirect call's arguments from the registers set
            # before it, and gets ones handed through from entry wrong
            if through & (set_by_callers[name] | {"$a1", "$a2", "$a3"}):
                PASS_THROUGH.add(name)
        ni = max([INT_ARGS.index(r) + 1 for r in live if r in INT_ARGS], default=0)
        nf = max([FLT_ARGS.index(r) + 1 for r in live if r in FLT_ARGS], default=0)
        need[name] = (ni, nf, returns[name])
    return need


CALL_CLOBBER = INT_ARGS + ["$v0", "$v1", "$t4", "$t5", "$t6", "$t7", "$t8", "$t9", "$at"] + \
    [f"$f{i}" for i in range(20)]


def entry_live(ins, sig, jalr_args=False):
    """Registers live on entry: read on some path before being written
    (backward liveness over basic blocks). A call reads its callee's argument
    registers (when the signature is known) and clobbers the caller-saved ones;
    with jalr_args an indirect call reads every argument register."""
    def uses_defs(op, ops):
        if op in ("jal", "j") and ops:
            ni, nf = arity(sig[ops[0]]) if ops[0] in sig else (0, 0)
            return INT_ARGS[:ni] + FLT_ARGS[:nf], (CALL_CLOBBER if op == "jal" else [])
        if op == "jalr":
            return regs_in(ops[-1]) + (INT_ARGS + FLT_ARGS if jalr_args else []), CALL_CLOBBER
        dest = None if NO_DEST.match(op) or not ops else ops[0]
        srcs = [r for k, o in enumerate(ops) if not (dest is not None and k == 0) for r in regs_in(o)]
        if dest is not None and "(" in dest:
            srcs += regs_in(dest)
            dest = None
        return srcs, (regs_in(dest) if dest is not None else [])

    # split into blocks: (steps, successor labels / "next" / "all")
    blocks, labels, cur, cur_labels = [], {}, [], []
    i = 0

    def close(succ):
        nonlocal cur
        blocks.append((cur, succ))
        cur = []

    while i < len(ins):
        op, ops = ins[i]
        if op == "label":
            if cur:
                close(["next"])
            labels[ops[0]] = len(blocks)
            i += 1
            continue
        is_branch = (op.startswith("b") and op != "break") or op in ("j", "jr")
        if op == "jal" or op == "jalr" or is_branch:
            delay = ins[i + 1] if i + 1 < len(ins) and ins[i + 1][0] != "label" else None
            if is_branch:
                cur.append((op, ops))          # the branch reads its operands first
                if delay:
                    cur.append(delay)
            else:
                if delay:
                    cur.append(delay)          # the delay slot runs before the callee
                cur.append((op, ops))
            i += 2 if delay else 1
            if is_branch:
                if op == "jr":
                    close([] if ops and ops[0] in ("$ra", "$31") else ["all"])
                elif op == "j":
                    close([ops[0]] if ops and ops[0].startswith((".", "jtbl")) else [])
                elif op == "b":
                    close([ops[-1]])
                else:
                    close([ops[-1], "next"])
            continue
        cur.append((op, ops))
        i += 1
    if cur:
        close([])

    n = len(blocks)
    succ = []
    for b, (_, ss) in enumerate(blocks):
        out = set()
        for t in ss:
            if t == "next":
                if b + 1 < n:
                    out.add(b + 1)
            elif t == "all":
                out.update(range(n))
            elif t in labels and labels[t] < n:
                out.add(labels[t])
        succ.append(out)
    use, defs = [], []
    for steps, _ in blocks:
        u, d = set(), set()
        for op, ops in steps:
            su, sd = uses_defs(op, ops)
            u.update(r for r in su if r not in d)
            d.update(sd)
        use.append(u)
        defs.append(d)
    live_in = [set() for _ in range(n)]
    changed = True
    while changed:
        changed = False
        for b in reversed(range(n)):
            out = set().union(*(live_in[x] for x in succ[b])) if succ[b] else set()
            new = use[b] | (out - defs[b])
            if new != live_in[b]:
                live_in[b] = new
                changed = True
    return live_in[0] if n else set()


def signature_ok(name, need, sig):
    if name not in sig:
        return "no signature"
    ni, nf, ret = need
    hi, hf = arity(sig[name])
    if ret and re.match(r"\s*(static\s+)?void\b(?!\s*\*)", sig[name][0]):
        return "returns void but callers use the result"
    if ret == "f" and not re.match(r"\s*(static\s+)?(f32|float)\b(?!\s*\*)", sig[name][0]):
        return "callers read a float result"
    if hi < ni or hf < nf:
        return f"takes {hi}+{hf}f args, asm reads {ni}+{nf}f"
    return None


def import_signatures():
    """{name: (ret, [param types])} from include/psp_imports.h; variadic
    ones are left out (their calls can't be padded or trimmed)."""
    sig = {}
    path = os.path.join(ROOT, "include", "psp_imports.h")
    for m in re.finditer(r"^(.*?\b)(\w+)\((.*)\);$", open(path, encoding="utf-8").read(), re.M):
        ps = [] if m.group(3) == "void" else [p.strip() for p in m.group(3).split(",")]
        if "..." not in ps:
            sig[m.group(2)] = (m.group(1), ps)
    return sig


PLAIN = {"s8", "u8", "s16", "u16", "s32", "u32", "f32"}


def plain(t):
    t = t.strip()
    if "*" in t:
        return "void *"
    t = re.sub(r"\b(static|const|volatile)\b", "", t).strip()
    return t if t in PLAIN else "s32"


def prototypes(funcs, sig, need, declared):
    """Prototypes for game functions, for m2c's second pass: without them m2c
    guesses each call's arguments from the registers the caller sets, which
    drops pass-through ones (an unchanged $a0 `this`) and shifts the rest.
    Parameters come from the function's own first-pass definition, widened
    to what its asm reads at entry; the return is non-void if callers use it."""
    out = {}
    for name, _ in funcs:
        if name in declared or name in IMPORTS:
            continue
        ni, nf, ret_used = need.get(name, (0, 0, False))
        if name in sig:
            ret, ps = sig[name]
            if "..." in ps:
                continue
            # parameters arrive as whole registers; a narrow type would make
            # the C truncate values the asm uses in full (a pointer typed u16)
            ps = [{"s8": "s32", "s16": "s32", "u8": "u32", "u16": "u32"}.get(plain(p), plain(p)) for p in ps]
            ret = plain(ret) if not re.match(r"\s*(static\s+)?void\b(?!\s*\*)", ret) else "void"
        else:
            if not (ni or nf or ret_used):
                continue
            ret, ps = "void", []
        if ret_used == "f":
            ret = "f32"
        elif ret == "void" and ret_used:
            ret = "s32"
        hi, hf = arity((ret, ps))
        ps += ["s32"] * max(0, ni - hi) + ["f32"] * max(0, nf - hf)
        out[name] = f"{ret}{'' if ret.endswith('*') else ' '}{name}({', '.join(ps) or 'void'});"
    return out


MEM_TYPES = {"lb": (1, "s8"), "lbu": (1, "u8"), "sb": (1, None), "lh": (2, "s16"), "lhu": (2, "u16"),
             "sh": (2, None), "lwc1": (4, "f32"), "swc1": (4, "f32"), "lw": (4, "s32"), "sw": (4, None)}


def global_types(funcs):
    """{global: C type} for globals every access of which uses one width.

    m2c declares globals it can't type as M2C_UNK (s32), and indexes them
    with plain pointer arithmetic: `*(&D_x + i * 2)` then loads 4 bytes where
    the game loads a halfword (lh) or a byte. The asm shows the width: follow
    each global's address (lui/addiu %lo, plus added offsets) to the loads
    and stores that use it, within straight-line code."""
    seen = collections.defaultdict(set)
    for _, body in funcs:
        addr = {}
        for op, a in insns(body):
            if op == "label" or op in ("jal", "jalr"):
                addr = {}
                continue
            m = re.search(r"%lo\((D_[0-9A-F]{8})\)", ",".join(a))
            if op in MEM_TYPES and len(a) == 2:
                base = regs_in(a[1])
                g = m.group(1) if m else (addr.get(base[0]) if base else None)
                if g:
                    seen[g].add(MEM_TYPES[op])
                if not op.startswith("s"):
                    addr.pop(a[0], None)
                continue
            dest = None if NO_DEST.match(op) or not a else a[0]
            if dest is None:
                continue
            if op == "addiu" and m:
                addr[dest] = m.group(1)
            elif op in ("addu", "addiu", "or") and any(addr.get(r) for r in regs_in(",".join(a[1:]))):
                gs = {addr[r] for r in regs_in(",".join(a[1:])) if r in addr}
                if len(gs) == 1 and not (op == "or" and "$zero" not in a[1:]):
                    addr[dest] = gs.pop()
                else:
                    addr.pop(dest, None)
            else:
                addr.pop(dest, None)
    out = {}
    for g, uses in seen.items():
        widths = {w for w, _ in uses}
        kinds = {t for _, t in uses if t}
        if len(widths) != 1 or len(kinds) > 1:
            continue
        t = kinds.pop() if kinds else {1: "s8", 2: "s16", 4: "s32"}[widths.pop()]
        if t != "s32":
            out[g] = t
    return out


def globals_header(header, sig, gtypes=None):
    """m2c's declarations, with function prototypes taken from the definitions.

    Functions m2c could not draft keep its guess; without float parameters
    they get an open `f()` declaration instead (ints and pointers pass the same
    either way, and a guess may have too many or too few parameters). Each
    draft defines DEF_<name> to skip its own declaration."""
    out = []
    for line in (l.strip() for l in header.splitlines()):
        m = PROTO_RE.match(line)
        if not m or (line.startswith("extern ") and "(" not in line):
            g = re.match(r"extern M2C_UNK (D_[0-9A-F]{8});$", line)
            if g and gtypes and g.group(1) in gtypes:
                line = f"extern {gtypes[g.group(1)]} {g.group(1)};"
            out.append(line)
            continue
        ret, name, params = m.group(1), m.group(2), m.group(3)
        if name in ("fabsf", "sqrtf") or name in IMPORTS or name in PROTOS:
            continue
        if name in sig:
            ret, ps = sig[name]
            params = ", ".join(ps) or "void"
        elif "..." not in params and not re.search(r"\b(f32|f64|float|double)\b(?!\s*\*)", params):
            params = ""
        out.append(f"#ifndef DEF_{name}\n{ret}{name}({params});\n#endif")
    return "\n".join(out)


def split_args(text):
    """Split at top-level commas."""
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def fix_calls(code, sig, skip):
    """Make every call pass exactly the parameters its callee's definition has:
    m2c lists whatever argument registers happened to be set (extra ones the
    callee never reads) and may miss some. Extra arguments are dropped
    (if one contained a call, the call check rejects the draft), missing
    ones become 0, except for PSP imports: m2c had their prototypes, so a
    missing argument there means a lost value. Returns None if a call cannot
    be parsed or lost an import argument."""
    out, i = [], 0
    call = re.compile(r"\b(\w+)\(")
    while True:
        m = call.search(code, i)
        if not m:
            out.append(code[i:])
            return "".join(out)
        name = m.group(1)
        if name not in sig or name == skip:
            out.append(code[i:m.end()])
            i = m.end()
            continue
        depth, j = 1, m.end()
        while depth and j < len(code):
            depth += {"(": 1, ")": -1}.get(code[j], 0)
            j += 1
        if depth:
            return None
        args = split_args(code[m.end():j - 1])
        fixed = fix_calls(", ".join(args), sig, None) if args else ""
        if fixed is None:
            return None
        args = split_args(fixed) if fixed else []
        n = len(sig[name][1])
        if name in IMPORTS and len(args) < n:
            return None   # m2c knew the prototype and still lost an argument
        args = (args + ["0"] * n)[:n]
        out.append(code[i:m.start()] + f"{name}({', '.join(args)})")
        i = j


# ---------------------------------------------------------------- transform

def frame_size(body):
    m = re.search(r"addiu\s+\$sp, \$sp, -(0x[0-9A-Fa-f]+|\d+)", body)
    return int(m.group(1), 0) if m else 0


SPIN_RE = re.compile(r"(do \{\s*\} while \()([^;]*)(\);)|(while \()([^{;]*)(\) \{\s*\})")


def volatile_spins(src):
    """Globals in the condition of an empty loop are written by another
    thread: read them as volatile, or the compiler reads them only once and
    the loop never ends."""
    def fix(m):
        g = [x for x in m.groups()]
        i = 0 if g[0] else 3
        cond = re.sub(r"\b(D_[0-9A-F]{8})\b", r"M2C_VOLATILE(\1)", g[i + 1])
        return g[i] + cond + g[i + 2]
    return SPIN_RE.sub(fix, src)


def transform(src, frame):
    """None if the draft is unusable, else the source with stack variables
    mapped onto an aligned copy of the original frame."""
    if "M2C_ERROR" in src or "M2C_UNALIGNED" in src or "M2C_STRUCT_COPY" in src or "// Error:" in src:
        return None
    if ABS_ADDR.search(src):
        return None   # an in-module address m2c printed as a number
    src = volatile_spins(src)
    decls = list(SPVAR_RE.finditer(src))
    if not decls:
        return src
    views = {}
    for m in decls:
        typ, var, off, arr = m.group(1).strip(), m.group(2), int(m.group(3), 16), m.group(4)
        if off >= frame:
            return None   # caller's stack (args past the 8th): not handled yet
        views[var] = f"((({typ} *)&m2c_sp[0x{off:X}]))" if arr else f"(*({typ} *)&m2c_sp[0x{off:X}])"
    body = SPVAR_RE.sub("", src)
    body = re.sub(r"\bsp[0-9A-F]+\b", lambda m: views.get(m.group(0), m.group(0)), body)
    if re.search(r"\bsp[0-9A-F]+\b", body):
        return None
    brace = body.index("{\n") + 2
    size = (frame + 15) & ~15
    return body[:brace] + f"    u8 m2c_sp[0x{size:X}] __attribute__((aligned(16)));\n" + body[brace:]


# ---------------------------------------------------------------- checking

def elf_info(path):
    """{func: (offset, size)}, [(offset, reloc type, symbol)] for .text."""
    b = open(path, "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x2E)
    secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
    strz = lambda base, off: b[base + off:b.index(b"\0", base + off)].decode()
    shstr = secs[shstrndx][4]
    names = [strz(shstr, s[0]) for s in secs]
    text_idx = names.index(".text") if ".text" in names else -1
    syms, funcs = [], {}
    for s in secs:
        if s[1] == 2:
            strtab = secs[s[6]][4]
            for k in range(s[5] // 16):
                st_name, value, size, info, _, shndx = struct.unpack_from("<IIIBBH", b, s[4] + 16 * k)
                nm = strz(strtab, st_name)
                if info & 0xF == 3 and shndx < shnum:   # section symbol
                    nm = names[shndx]
                syms.append(nm)
                if info & 0xF == 2 and shndx == text_idx:
                    funcs[nm] = (value, size)
    relocs = []
    for i, s in enumerate(secs):
        if s[1] == 9 and s[7] == text_idx:   # SHT_REL for .text
            for k in range(s[5] // 8):
                off, info = struct.unpack_from("<II", b, s[4] + 8 * k)
                relocs.append((off, info & 0xFF, syms[info >> 8]))
    return funcs, relocs


def fingerprint_asm(body):
    calls = collections.Counter(re.findall(r"\bjal\s+(\w+)", body))
    calls.update(re.findall(r"^\s*/\*.*\*/\s+j\s+(func_\w+|[a-z_]\w*)\s*$", body, re.M))
    globs = set(re.findall(r"%(?:hi|lo)\((\w+)", body))
    return calls, globs, len(re.findall(r"\bjalr\b", body))


def fingerprint_obj(path, name):
    funcs, relocs = elf_info(path)
    if name not in funcs:
        return None
    start, size = funcs[name]
    rs = [(o, t, s) for o, t, s in relocs if start <= o < start + size]
    calls = collections.Counter(s for o, t, s in rs if t == 4)   # R_MIPS_26: jal / j
    globs = set(s for o, t, s in rs if t in (5, 6) and not s.startswith("."))
    return calls, globs, self_increments(path, start, size, {o for o, t, s in rs})


LIKELY = re.compile(r"\s(beql|bnel|beqzl|bnezl|blezl|bgtzl|bltzl|bgezl|bc1tl|bc1fl)\s")
SELF_INC = re.compile(r"addiu\s+\$(\w+), \$(\w+), (-?0x[0-9A-Fa-f]+|-?\d+)\s*$", re.M)


def self_increments(path, start, size, reloc_offsets):
    """Counter of the constants k in `addiu r, r, k` (r not $sp) in the object's code."""
    data = open(path, "rb").read()
    sh = text_section(data)
    out = collections.Counter()
    if sh is None:
        return out
    base = sh + start
    for i in range(0, size, 4):
        if start + i in reloc_offsets:
            continue
        w = int.from_bytes(data[base + i:base + i + 4], "little")
        rs, rt, imm = (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
        if w >> 26 == 9 and rs == rt and rs != 29 and imm:
            out[imm - 0x10000 if imm & 0x8000 else imm] += 1
    return out


def text_section(data):
    """File offset of the .text section of a little-endian ELF32 object."""
    import struct
    shoff, = struct.unpack_from("<I", data, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    def sec(i):
        return struct.unpack_from("<IIIIII", data, shoff + i * shentsize)
    stroff = sec(shstrndx)[4]
    for i in range(shnum):
        name, _, _, _, off, _ = sec(i)
        if data[stroff + name:stroff + name + 6] == b".text\0":
            return off
    return None


def lost_updates(asm_body, obj_incs):
    """m2c drops register updates in some loops built with branch-likely
    instructions (seen in strcmp, func_089C4C14: both pointer increments
    vanished, so the loop never advanced). Flag a draft whose object has fewer
    `addiu r, r, k` than the original for some k, when the original uses
    branch-likely. Some flagged drafts are fine (the compiler folded the add
    into an offset); rejecting them only keeps them in assembly."""
    if not LIKELY.search(asm_body):
        return None
    asm_incs = collections.Counter()
    for r1, r2, k in SELF_INC.findall(asm_body):
        if r1 == r2 and r1 != "sp":
            asm_incs[int(k, 0)] += 1
    missing = {k: v - obj_incs.get(k, 0) for k, v in asm_incs.items() if v > obj_incs.get(k, 0)}
    return missing or None


def check(name, asm_body, obj):
    fo = fingerprint_obj(obj, name)
    if fo is None:
        return "function missing from object"
    ca, ga, _ = fingerprint_asm(asm_body)
    co, go, incs = fo
    if ca != co:
        return f"calls differ: asm {dict(ca - co)} vs C {dict(co - ca)}"
    if ga != go:
        return f"globals differ: asm-only {sorted(ga - go)[:4]} C-only {sorted(go - ga)[:4]}"
    lost = lost_updates(asm_body, incs)
    if lost:
        return f"lost updates: missing addiu r, r, k for k in {lost}"
    return None


# ---------------------------------------------------------------- main

def compile_one(name):
    src = os.path.relpath(os.path.join(AUTO, name + ".c"), ROOT)
    obj = os.path.join(AUTO, name + ".o")
    r = subprocess.run([SNC] + SNC_FLAGS + [src, "-o", obj], cwd=ROOT, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=300)
    return name, r.returncode, (r.stdout + r.stderr).strip()


def excluded():
    """Drafts known to break the game (found by testing), from tools/m2c_exclude.txt.

    One function per line, optionally followed by a comment; # starts a comment line."""
    path = os.path.join(ROOT, "tools", "m2c_exclude.txt")
    if not os.path.exists(path):
        return set()
    return set(re.findall(r"^\s*(func_[0-9A-F]{8})\b", open(path, encoding="utf-8").read(), re.M))


def main(argv):
    jobs = 8
    if "--jobs" in argv:
        jobs = int(argv[argv.index("--jobs") + 1])
        argv = [a for a in argv if a not in ("--jobs", str(jobs))]
    force = "--regen" in argv
    only = set(a for a in argv if not a.startswith("--"))

    funcs, keep_asm = prepared_functions()
    asm_of = dict(funcs)
    IMPORTS.update(import_signatures())
    # pass 1 learns each function's signature, pass 2 decompiles with them
    _, drafts1 = split_output(run_m2c(funcs, force))
    sig1 = signatures(drafts1)
    sig1.update(IMPORTS)
    declared = set(re.findall(r"\b(func_[0-9A-F]{8})\s*\(", m2c_func.context()))
    PROTOS.update(prototypes(funcs, sig1, interface(funcs, sig1), declared))
    protos_text = "\n".join(PROTOS.values())
    os.makedirs(AUTO, exist_ok=True)
    with open(os.path.join(AUTO, "m2c_protos.h"), "w", encoding="utf-8", newline="\n") as f:
        f.write("#ifndef M2C_PROTOS_H\n#define M2C_PROTOS_H\n" + protos_text + "\n#endif\n")
    header, drafts = split_output(run_m2c(funcs, force, protos_text, "all2"))
    sig = signatures(drafts)
    sig.update(IMPORTS)
    need = interface(funcs, sig)
    in_src = src_functions()
    excl = excluded()
    os.makedirs(AUTO, exist_ok=True)
    hdr = "#ifndef M2C_GLOBALS_H\n#define M2C_GLOBALS_H\n" + globals_header(header, sig, global_types(funcs)) + "\n#endif\n"
    with open(os.path.join(AUTO, "m2c_globals.h"), "w", encoding="utf-8", newline="\n") as f:
        f.write(hdr)
    # part of every draft's text, so a header change recompiles everything
    hdr_key = hashlib.sha1((hdr + protos_text + open(os.path.join(ROOT, "include", "m2c_macros.h")).read()).encode()).hexdigest()[:12]

    stats = collections.Counter()
    todo = []
    sig_log = open(os.path.join(WORK, "signatures.txt"), "w", encoding="utf-8")
    for name, _ in funcs:
        if only and name not in only:
            continue
        reason = None
        if name in in_src:
            reason = "in src/"
        elif name in excl:
            reason = "excluded (tools/m2c_exclude.txt)"
        elif name in keep_asm:
            reason = "entered from other code"
        elif name not in drafts:
            reason = "m2c failed"
        elif falls_through(asm_of[name]):
            reason = "falls through"
        elif name in PASS_THROUGH:
            reason = "passes arguments to an indirect call"   # m2c can't see them
        elif INDIRECT_FLOAT.search(drafts[name]):
            reason = "float from an indirect call"
        elif signature_ok(name, need[name], sig):
            reason = "wrong signature"
            print(f"  {name}: {signature_ok(name, need[name], sig)}", file=sig_log)
        else:
            code = transform(drafts[name], frame_size(asm_of[name]))
            if code is not None:
                head, _, rest = code.partition("\n")
                rest = fix_calls(rest, sig, None)
                code = None if rest is None else head + "\n" + rest
            if code is None:
                reason = "draft unusable"
        if reason:
            stats[reason] += 1
            for ext in (".c", ".o"):
                p = os.path.join(AUTO, name + ext)
                if os.path.exists(p):
                    os.remove(p)
            continue
        text = (f'#define DEF_{name}\n#include "m2c_macros.h"\n#include "psp_imports.h"\n#include "functions.h"\n#include "m2c_protos.h"\n#include "m2c_globals.h"\n\n'
                f"/* draft by m2c from asm/seg_text.s; not reviewed (headers {hdr_key}) */\n{code}")
        path = os.path.join(AUTO, name + ".c")
        obj = os.path.join(AUTO, name + ".o")
        if os.path.exists(obj) and os.path.exists(path) and open(path, encoding="utf-8").read() == text:
            stats["unchanged"] += 1
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        todo.append(name)

    log = open(os.path.join(WORK, "report.txt"), "w", encoding="utf-8")
    if todo:
        if not os.path.exists(SNC):
            print("missing", SNC)
            return 1
        print(f"compiling {len(todo)} draft(s) with pspsnc ({jobs} at a time)...", flush=True)
        with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
            for name, rc, out in ex.map(compile_one, todo):
                obj = os.path.join(AUTO, name + ".o")
                why = f"compile error: {out.splitlines()[0] if out else rc}" if rc else check(name, asm_of[name], obj)
                if why:
                    stats["rejected: " + why.split(":")[0]] += 1
                    log.write(f"{name}: {why}\n")
                    if os.path.exists(obj):
                        os.remove(obj)
                else:
                    stats["accepted"] += 1
    total = len([f for f in os.listdir(AUTO) if f.endswith(".o")])
    for k, v in sorted(stats.items()):
        print(f"  {k}: {v}")
    print(f"{total} function(s) in build/nm/auto (details: build/m2c/report.txt)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
