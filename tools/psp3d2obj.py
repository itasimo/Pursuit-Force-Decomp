#!/usr/bin/env python3
"""Extract geometry from Pursuit Force PSP model files to Wavefront OBJ.

Works on .pspp3d (props/weapons/frontend), .psppve (vehicles), .pob (world
objects), .chpsp (characters), .pspl3d (frontend scenes), land.pspchunk
(level terrain, split into tiles) and .stf (gzip "STuF" mission bundles:
mission props, set pieces and characters).

How it works
------------
The files are memory images built by the original toolchain and contain raw
PSP GE (GPU) display lists. A draw looks like:

    0x12 VERTEXTYPE  vtype         (vertex layout bits, see decode_vtype)
    0x10 BASE        hi8 << 16     \\
    0x01 VADDR       lo24          |  repeated per strip
    0x04 PRIM        type<<16|cnt  /

VADDR is a stale pointer into the exporter's memory and is ignored. Files are
made of chunks (one per .pspp3d, one per LOD in .chpsp, many in .pspl3d,
one per terrain section); offsets inside a chunk are chunk-relative. Where a
chunk starts is found per format, see chunk_bases. A chunk stores, per draw group, a table of
(u32 vertex_count, u32 offset) pairs whose counts match the PRIM counts, so
vertex data is at  chunk_base + offset  (see resolve_offsets).

Triangles are oriented by the stored vertex normals (nothing from the
original is dropped except zero-area strip joins; line primitives, used in
terrain, are written as OBJ lines), and each .chpsp LOD goes to its own file
(MODEL.chpsp.obj = LOD0, MODEL.chpsp_lod1.obj, ...).

Rigid parts are placed by their scene-graph node (mesh scale x world matrix,
see node_transforms); parts in a node's alternate slots (damaged panels,
spinning wheels, ...) go to MODEL_alt.obj. Skinned character meshes are
written in bind pose at their stored size (about 1 unit tall); char2gltf.py
exports them with their skeleton at real size.

Usage: psp3d2obj.py MODEL|FOLDER [...] -o OUTDIR   (folders are walked, layout kept)
       psp3d2obj.py MODEL OUT.obj
"""
import gzip
import math
import os
import re
import struct
import sys
from collections import Counter

# GE component formats: size in bytes, struct code, normaliser
FMT = {
    1: (1, "b", 128.0),      # s8  (u8 for UVs/weights)
    2: (2, "h", 32768.0),    # s16 (u16 for UVs/weights)
    3: (4, "f", 1.0),        # float
}
UVFMT = {1: (1, "B", 128.0), 2: (2, "H", 32768.0), 3: (4, "f", 1.0)}
COLSIZE = {4: 2, 5: 2, 6: 2, 7: 4}
PRIM_NAMES = {0: "points", 1: "lines", 2: "line_strip", 3: "triangles",
              4: "triangle_strip", 5: "triangle_fan", 6: "sprites"}


def align(x, a):
    return (x + a - 1) & ~(a - 1)


def decode_vtype(vt):
    """Return (layout dict, vertex size) following the GE vertex order:
    weights, texcoord, colour, normal, position."""
    tc, col, nrm, pos = vt & 3, (vt >> 2) & 7, (vt >> 5) & 3, (vt >> 7) & 3
    wt, idx = (vt >> 9) & 3, (vt >> 11) & 3
    nw = ((vt >> 14) & 7) + 1
    morph = ((vt >> 18) & 7) + 1
    # indexed draws (idx) and morphing are not used by this game's models
    if pos == 0 or (col and col < 4) or morph != 1 or idx:
        return None, 0
    off, maxa, lay = 0, 1, {"idx": idx, "vt": vt}
    if wt:
        s = UVFMT[wt][0]
        off = align(off, s); lay["w"] = (off, wt, nw); off += s * nw; maxa = max(maxa, s)
    if tc:
        s = UVFMT[tc][0]
        off = align(off, s); lay["uv"] = (off, tc); off += s * 2; maxa = max(maxa, s)
    if col:
        s = COLSIZE[col]
        off = align(off, s); lay["c"] = (off, col); off += s; maxa = max(maxa, s)
    if nrm:
        s = FMT[nrm][0]
        off = align(off, s); lay["n"] = (off, nrm); off += s * 3; maxa = max(maxa, s)
    s = FMT[pos][0]
    off = align(off, s); lay["p"] = (off, pos); off += s * 3; maxa = max(maxa, s)
    return lay, align(off, maxa)


def read_vertex(buf, o, lay):
    po, pf = lay["p"]
    s, c, d = FMT[pf]
    p = [v / d for v in struct.unpack_from("<3" + c, buf, o + po)]
    uv = n = None
    if "uv" in lay:
        to, tf = lay["uv"]
        s, c, d = UVFMT[tf]
        uv = [v / d for v in struct.unpack_from("<2" + c, buf, o + to)]
    if "n" in lay:
        no, nf = lay["n"]
        s, c, d = FMT[nf]
        n = [v / d for v in struct.unpack_from("<3" + c, buf, o + no)]
    return p, uv, n


def find_draws(buf):
    """Yield display-list draws: dicts with vtype, prim type, count, ptr, iptr."""
    n = len(buf) // 4
    w = struct.unpack_from(f"<{n}I", buf)
    draws = []
    i = 0
    while i < n:
        if w[i] >> 24 == 0x12:
            vt = w[i] & 0xFFFFFF
            lay, size = decode_vtype(vt)
            j, base, ptr, got = i + 1, 0, None, []
            while lay and j < n:
                cmd, arg = w[j] >> 24, w[j] & 0xFFFFFF
                if cmd == 0x10:
                    base = (arg & 0xFF0000) << 8
                elif cmd == 0x01:
                    ptr = base | arg
                elif cmd == 0x04:
                    ptype, cnt = (arg >> 16) & 7, arg & 0xFFFF
                    if cnt == 0 or ptr is None:
                        break
                    got.append(dict(vt=vt, lay=lay, size=size, ptype=ptype,
                                    count=cnt, ptr=ptr, at=j * 4, vt_at=i * 4))
                else:
                    break
                j += 1
            # a real draw is VTYPE, BASE, VADDR, PRIM...; require that shape
            if got and w[i + 1] >> 24 == 0x10:
                draws.append(got)
                i = j
                continue
        i += 1
    return draws


def land_sections(buf):
    """Level terrain (land.pspchunk): u32 tile count, then 0x24-byte section
    records (u32 start, u32 unknown (always size + 0x2C), u32 size, u32 0,
    u32 end, f32[4] bounds as (min, min, max, max), probably X/Z, or 0xCC fill). Section 0 is shared data, the rest are terrain tiles.
    Pointers inside a section are relative to its start. Returns [(start, end)]."""
    out, p = [], 4
    while p + 0x24 <= len(buf):
        s, a, sz, _z, e = struct.unpack_from("<IIIII", buf, p)
        if not (s and e == s + sz and e <= len(buf) and a >= sz):
            break
        out.append((s, e))
        p += 0x24
    return out if len(out) >= 2 else []


def chunk_bases(buf):
    """Start offsets of the model chunks. Offsets inside a chunk are relative to it.
      - terrain (land.pspchunk): its section table (land_sections)
      - .pspp3d / .chpsp / .pspl3d: 0x30 bytes before each 8-byte 0xCC tag
        followed by 0 and "EEEE" (.pspp3d: one chunk at 0; .chpsp: one per LOD,
        also listed in the file header, which is not read here; .pspl3d: many,
        also listed in a table at the end of the file)
      - vehicle blocks (.psppve, also inside .stf): their 0xB0 header
      - otherwise (e.g. .pob): one chunk at 0"""
    land = land_sections(buf)
    if land:
        return [s for s, _e in land]
    # the tag is followed by 00000000 "EEEE"; requiring that avoids false hits
    # on 0xCC bytes inside texture data
    tag = b"\xcc" * 8 + b"\0\0\0\0EEEE"
    bases = []
    p = buf.find(tag)
    while p != -1:
        if p % 4 == 0 and p >= 0x30:
            bases.append(p - 0x30)
        p = buf.find(tag, p + 8)
    # vehicle blocks (.psppve, also embedded in .stf bundles) have no 0xCC tag:
    # they start with u32 0xB0, u32, u32 size, u32 0xFFFFFFFF, then 0xBC fill
    for m in re.finditer(rb"\xb0\0\0\0.{8}\xff\xff\xff\xff\xbc\xbc\xbc\xbc", buf, re.S):
        if m.start() % 4 == 0:
            bases.append(m.start())
    return sorted(set(bases)) or [0]


def find_tables(w, counts, lo, hi):
    """Word indices k in [lo, hi) where (count, offset) pairs matching counts start."""
    out = []
    for k in range(lo, hi - 2 * len(counts) + 1):
        if w[k] == counts[0] and all(w[k + 2 * i] == c for i, c in enumerate(counts)):
            out.append(k)
    return out


def _plausible(buf, grp, offs):
    """Positions must be finite and of sane magnitude (catches wrong offsets)."""
    for d, o in zip(grp, offs):
        for k in range(d["count"]):
            p = read_vertex(buf, o + k * d["size"], d["lay"])[0]
            if not all(math.isfinite(c) and abs(c) < 1e5 for c in p):
                return False
            if "w" in d["lay"] and not weights_ok(buf, o + k * d["size"], d):
                return False
    return True


def resolve_offsets(buf, draws):
    """For each draw group return the file offset of each strip's vertices.

    The VADDR pointers in the display lists are stale (they point into the
    exporter's memory), so they are ignored. Instead, each chunk stores a table
    of (u32 vertex_count, u32 chunk_relative_offset) pairs, one per strip, whose
    counts match the PRIM counts exactly.

    Normally the table and the vertices live in the same chunk as the display
    list. But character LOD chunks reuse identical meshes from LOD0 and keep
    LOD0-relative offsets, so for skinned meshes (where we can verify the data:
    bone weights must sum to 1.0) every table/chunk-base combination is tried."""
    n = len(buf) // 4
    w = struct.unpack_from(f"<{n}I", buf)
    bases = chunk_bases(buf)
    # Authoritative path: mesh descriptors list 16-byte draw entries
    #   (u32 material?, u32 table, u16 strip count, u16, u32 display list)
    # so the table for a display list is known exactly. All chunk-relative.
    entry_table = {}
    for k in range(n - 3):
        if w[k + 3] and w[k + 2] & 0xFFFF and w[k + 1]:
            entry_table.setdefault(w[k + 3], []).append((k * 4, w[k + 1]))
    result = []
    used, last_table = set(), {}
    for grp in draws:
        cn = [d["count"] for d in grp]
        size = grp[0]["size"]
        cb = max((b for b in bases if b <= grp[0]["vt_at"]), default=0)
        exact = None
        for pos, tab in entry_table.get(grp[0]["vt_at"] - cb, []):
            t = cb + tab
            if (pos - cb) // 4 * 4 == pos - cb and struct.unpack_from("<H", buf, pos + 8)[0] == len(cn) \
                    and 0 <= t and t + 8 * len(cn) <= len(buf) \
                    and all(w[t // 4 + 2 * i] == c for i, c in enumerate(cn)):
                offs = [cb + w[t // 4 + 2 * i + 1] for i in range(len(cn))]
                if all(0 <= o and o + c * size <= len(buf) for o, c in zip(offs, cn)):
                    if "w" not in grp[0]["lay"] or all(
                            weights_ok(buf, o + j * size, grp[0]) for o, c in zip(offs, cn) for j in range(c)):
                        exact = offs
                        break
        if not exact:
            # Second choice: a table directly in front of the VTYPE command.
            # The vertex block ends exactly where that table starts, which
            # gives the base its offsets are relative to (works for nested
            # blocks that have no chunk tag).
            t = grp[0]["vt_at"] - 8 * len(cn)
            if t >= 0 and all(w[t // 4 + 2 * i] == c for i, c in enumerate(cn)):
                rel = [w[t // 4 + 2 * i + 1] for i in range(len(cn))]
                base = t - (rel[-1] + cn[-1] * size)
                offs = [base + r for r in rel]
                if base >= 0 and all(0 <= o and o + c * size <= t for o, c in zip(offs, cn)) \
                        and _plausible(buf, grp, offs):
                    exact = offs
        if exact:
            result.append(exact)
            continue
        dl = grp[0]["at"]
        cb = max((b for b in bases if b <= dl), default=0)
        ce = min((b for b in bases if b > dl), default=len(buf))

        def offsets(k, base, end):
            offs = [base + w[k + 2 * i + 1] for i in range(len(cn))]
            if all(base <= o and o + c * size <= end for o, c in zip(offs, cn)):
                return offs
            return None

        # Tables in the display list's own chunk. Small groups (e.g. one quad)
        # match many tables, so pick in this order:
        #  1. the table ending exactly at this VTYPE command (the usual layout)
        #  2. the next unused table after the one the previous group used in
        #     this chunk (tables are stored in display-list order)
        #  3. any other unused table, then any table at all
        own = find_tables(w, cn, cb // 4, min(ce // 4, n))
        vt_at = grp[0]["vt_at"]
        prev = last_table.get(cb, -1)
        own.sort(key=lambda k: (k * 4 + 8 * len(cn) != vt_at,
                                not (k > prev and k not in used),
                                k in used,
                                k))
        choice = None
        if "w" not in grp[0]["lay"]:
            for k in own:
                choice = offsets(k, cb, ce)
                if choice:
                    used.add(k)
                    last_table[cb] = k
                    break
        else:
            others = [k for k in find_tables(w, cn, 0, n) if k not in own]
            order = [cb] + [b for b in bases if b != cb]
            for k in own + others:
                for base in order:
                    end = min((b for b in bases if b > base), default=len(buf))
                    offs = offsets(k, base, end) or offsets(k, base, len(buf))
                    if offs and all(weights_ok(buf, o + j * size, grp[0])
                                    for o, c in zip(offs, cn) for j in range(c)):
                        choice = offs
                        if k in own:
                            used.add(k)
                            last_table[cb] = k
                        break
                if choice:
                    break
        result.append(choice)
    return result


def weights_ok(buf, off, d):
    """Skinned vertices: 8-bit bone weights sum to ~128 (1.0). Used as a check."""
    wo, wf, nw = d["lay"]["w"]
    if wf != 1:
        return True
    return 120 <= sum(buf[off + wo:off + wo + nw]) <= 136


def strip_tris(idx, ptype):
    if ptype == 3:
        return [tuple(idx[k:k + 3]) for k in range(0, len(idx) - 2, 3)]
    if ptype == 4:
        out = []
        for k in range(len(idx) - 2):
            a, b, c = idx[k], idx[k + 1], idx[k + 2]
            if k & 1:
                a, b = b, a
            if a != b and b != c and a != c:
                out.append((a, b, c))
        return out
    if ptype == 5:
        return [(idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1)]
    return []


def orient(F, V, N, stats):
    """Make every triangle face the way its stored vertex normals point.

    The game's strips don't all start on the same parity and the PSP renders
    them with culling off, so plain strip winding leaves a mix of front- and
    back-facing triangles (holes / speckled surfaces in a viewer with
    backface culling). The vertex normals in the file are the ground truth."""
    out = []
    for a, b, c in F:
        if N[a] is not None:
            u = [V[b][i] - V[a][i] for i in range(3)]
            w = [V[c][i] - V[a][i] for i in range(3)]
            fn = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            vn = [N[a][i] + N[b][i] + N[c][i] for i in range(3)]
            if sum(x * y for x, y in zip(fn, vn)) < 0:
                a, b = b, a
                stats["flipped_tris"] += 1
        out.append((a, b, c))
    return out


def weld(V, UV, N, F):
    """Merge vertices that are identical in position, UV and normal. Each strip
    carries its own copy of shared vertices; without welding, viewers see a
    hard seam along every strip boundary."""
    index, nV, nUV, nN, remap = {}, [], [], [], []
    for p, uv, n in zip(V, UV, N):
        key = (tuple(p), tuple(uv) if uv else None, tuple(n) if n else None)
        if key not in index:
            index[key] = len(nV)
            nV.append(p); nUV.append(uv); nN.append(n)
        remap.append(index[key])
    nF = [(remap[a], remap[b], remap[c]) for a, b, c in F]
    return nV, nUV, nN, [t for t in nF if len(set(t)) == 3]


def _is_matrix(f, k):
    M = f[k:k + 16]
    return (len(M) == 16 and all(math.isfinite(x) for x in M) and abs(M[15] - 1) < 1e-4
            and max(abs(M[3]), abs(M[7]), abs(M[11])) < 1e-4
            and all(0.01 < math.sqrt(M[r] ** 2 + M[r + 1] ** 2 + M[r + 2] ** 2) < 100 for r in (0, 4, 8)))


def node_transforms(buf, draws, bases):
    """Map draw groups to scene-graph nodes: {group index: (scale, world, slot)}.

    Node layout (fields read up to +0x9C; nodes are 0xA0 bytes apart, plus
    16 bytes in front of each):
      -0x10  u32[4]  mesh slots: pointers to mesh descriptors. Slot 0 is the
                     normal look; slots 1-3 are alternates (e.g. damaged body
                     panels, spinning-wheel versions)
      +0x00  4x4 local matrix          +0x40  4x4 world (bind) matrix
             (row-major, translation in the last row: v' = v * M)
      +0x80  parent, sibling, child    +0x98 bounding box   +0x9C -> slots
    Mesh descriptor (rigid meshes; skinned .chpsp descriptors have the vertex
    type at +8 and the scale at +12, see char2gltf.py):
    u32 entry list, u16 entry count, u16, f32 scale (16-bit
    positions only reach -1..1; scale restores real size - verified: a node's
    bounding box equals its mesh extent x scale). Entry (16 bytes): u32,
    u32 vertex table, u16 strip count, u16, u32 display list start.
    All pointers are relative to the chunk that contains them."""
    n = len(buf) // 4
    w = struct.unpack_from(f"<{n}I", buf)
    f = struct.unpack_from(f"<{n}f", buf)
    group_at = {g[0]["vt_at"]: gi for gi, g in enumerate(draws)}
    out = {}
    for k in range(4, n - 0x2C):
        if not (_is_matrix(f, k) and _is_matrix(f, k + 16)):
            continue
        node = k * 4
        cb = max((b for b in bases if b <= node), default=0)
        if w[k + 0x9C // 4] not in (0, node - 0x10 - cb):
            continue  # +0x9C must point at this node's own slots (or be empty)
        world = f[k + 16:k + 32]
        for slot in range(4):
            d = cb + w[k - 4 + slot]
            if w[k - 4 + slot] == 0 or not (0 <= d <= len(buf) - 12) or d % 4:
                continue
            lst, cnt = cb + w[d // 4], struct.unpack_from("<H", buf, d + 4)[0]
            (scale,) = struct.unpack_from("<f", buf, d + 8)
            if not (0 < cnt < 256 and 0 <= lst <= len(buf) - 16 * cnt and lst % 4 == 0):
                continue
            if not (math.isfinite(scale) and 0.001 < scale < 10000):
                scale = 1.0
            for e in range(cnt):
                gi = group_at.get(cb + w[lst // 4 + 4 * e + 3])
                if gi is not None and "w" not in draws[gi][0]["lay"] and gi not in out:
                    out[gi] = (scale, world, slot)
    return out


def apply_transform(V, N, F, scale, M):
    """v' = (v * scale) * M (row vector). Normals use the 3x3 part."""
    def xf(p, t):
        x, y, z = p
        return (x * M[0] + y * M[4] + z * M[8] + t * M[12],
                x * M[1] + y * M[5] + z * M[9] + t * M[13],
                x * M[2] + y * M[6] + z * M[10] + t * M[14])
    V = [xf((p[0] * scale, p[1] * scale, p[2] * scale), 1) for p in V]
    N = [xf(n, 0) if n is not None else None for n in N]
    det = (M[0] * (M[5] * M[10] - M[6] * M[9]) - M[1] * (M[4] * M[10] - M[6] * M[8])
           + M[2] * (M[4] * M[9] - M[5] * M[8]))
    if det < 0:  # mirrored part: keep triangles facing outward
        F = [(b, a, c) for a, b, c in F]
    return V, N, F


def load(path):
    """Read a model file; .stf mission bundles are gzip-compressed "STuF" files."""
    buf = open(path, "rb").read()
    if buf[:2] == b"\x1f\x8b":
        buf = gzip.decompress(buf)
    return buf


def extract(path):
    """Return (meshes, stats). stats counts groups that were skipped or failed checks."""
    buf = load(path)
    draws = find_draws(buf)
    offsets = resolve_offsets(buf, draws)
    bases = chunk_bases(buf)
    xforms = node_transforms(buf, draws, bases)
    meshes, stats = [], Counter()
    for gi, (grp, offs) in enumerate(zip(draws, offsets)):
        if offs is None:
            stats["no_table"] += 1
            continue
        V, UV, N, F, L = [], [], [], [], []
        bad_weights = 0
        for d, off in zip(grp, offs):
            first = len(V)
            for k in range(d["count"]):
                o = off + k * d["size"]
                if "w" in d["lay"] and not weights_ok(buf, o, d):
                    bad_weights += 1
                p, uv, nm = read_vertex(buf, o, d["lay"])
                V.append(p); UV.append(uv); N.append(nm)
            idx = list(range(first, first + d["count"]))
            if d["ptype"] == 1:      # lines
                L += [idx[k:k + 2] for k in range(0, len(idx) - 1, 2)]
            elif d["ptype"] == 2:    # line strip
                L.append(idx)
            elif d["ptype"] in (0, 6):
                stats["points_or_sprites_skipped"] += 1
            F += strip_tris(idx, d["ptype"])
        if bad_weights:
            stats["bad_weights"] += 1
        if not all(math.isfinite(c) and abs(c) < 1e5 for p in V for c in p):
            stats["dropped_bad_data"] += 1  # never write garbage geometry
            continue
        chunk = max(sum(1 for b in bases if b <= grp[0]["at"]) - 1, 0)
        F = orient(F, V, N, stats)
        slot = 0
        if gi in xforms:
            V, N, F = apply_transform(V, N, F, *xforms[gi][:2])
            slot = xforms[gi][2]
            stats["placed_by_node"] += 1
        # lines keep their own copy of the (placed) vertices: weld renumbers
        lines = [[V[i] for i in line] for line in L]
        if lines:
            stats["line_groups"] += 1
        # Duplicate triangles are kept: they exist in the original data.
        V, UV, N, F = weld(V, UV, N, F)
        if F or lines:
            stats["ok"] += 1
            meshes.append(dict(V=V, UV=UV, N=N, F=F, lines=lines, vt=grp[0]["vt"], at=grp[0]["at"],
                               chunk=chunk, slot=slot))
    return meshes, stats


def write_obj(path, meshes):
    with open(path, "w") as f:
        f.write(f"# extracted by psp3d2obj.py\n")
        base = 1
        for mi, m in enumerate(meshes):
            # chunkNN = LOD level in .chpsp (00 = highest detail), sub-model in .pspl3d
            f.write(f"o chunk{m['chunk']:02d}_mesh{mi:03d}_vt{m['vt']:x}"
                    + (f"_alt{m['slot']}" if m.get("slot") else "") + "\n")
            for p in m["V"]:
                f.write("v %.7g %.7g %.7g\n" % tuple(p))
            has_uv = bool(m["V"]) and m["UV"][0] is not None
            has_n = bool(m["V"]) and m["N"][0] is not None
            if has_uv:
                for uv in m["UV"]:
                    f.write("vt %.6g %.6g\n" % (uv[0], 1 - uv[1]))
            if has_n:
                for n in m["N"]:
                    ln = math.sqrt(sum(x * x for x in n)) or 1.0
                    f.write("vn %.4g %.4g %.4g\n" % tuple(x / ln for x in n))
            for tri in m["F"]:
                a, b, c = (x + base for x in tri)
                if has_uv and has_n:
                    f.write(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n")
                elif has_uv:
                    f.write(f"f {a}/{a} {b}/{b} {c}/{c}\n")
                elif has_n:
                    f.write(f"f {a}//{a} {b}//{b} {c}//{c}\n")
                else:
                    f.write(f"f {a} {b} {c}\n")
            base += len(m["V"])
            for line in m.get("lines", ()):
                for p in line:
                    f.write("v %.7g %.7g %.7g\n" % tuple(p))
                f.write("l " + " ".join(str(base + k) for k in range(len(line))) + "\n")
                base += len(line)


MODEL_EXTS = (".pspp3d", ".chpsp", ".pspl3d", ".psppve", ".pob", ".pspchunk", ".stf")


def main(argv):
    if "-o" in argv:
        i = argv.index("-o")
        outdir, inputs = argv[i + 1], argv[:i] + argv[i + 2:]
        os.makedirs(outdir, exist_ok=True)
        jobs = []
        for p in inputs:
            if os.path.isdir(p):  # walk a folder, mirroring its layout in OUTDIR
                for d, _, fs in sorted(os.walk(p)):
                    for f in sorted(fs):
                        if f.lower().endswith(MODEL_EXTS):
                            src = os.path.join(d, f)
                            jobs.append((src, os.path.join(outdir, os.path.relpath(src, p) + ".obj")))
            else:
                jobs.append((p, os.path.join(outdir, os.path.basename(p) + ".obj")))
    elif len(argv) == 2:
        jobs = [tuple(argv)]
    else:
        print(__doc__)
        return 1
    for src, dst in jobs:
        meshes, stats = extract(src)
        extra = "".join(f", {k}={v}" for k, v in sorted(stats.items()) if k != "ok")
        if not meshes:
            print(f"FAIL {src}: no geometry found{extra}")
            continue
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        if src.lower().endswith(".chpsp"):
            # character chunks are LODs of the same model: one file per LOD,
            # otherwise the overlapping copies z-fight in a viewer
            stem = dst[:-4] if dst.lower().endswith(".obj") else dst
            for lod in sorted({m["chunk"] for m in meshes}):
                write_obj(dst if lod == 0 else f"{stem}_lod{lod}.obj",
                          [m for m in meshes if m["chunk"] == lod])
        else:
            # slot 0 = the normal look; alternate versions (damage etc.) go to
            # MODEL_alt.obj so they don't overlap the main model
            main = [m for m in meshes if not m.get("slot")]
            alt = [m for m in meshes if m.get("slot")]
            write_obj(dst, main or meshes)
            if alt and main:
                stem = dst[:-4] if dst.lower().endswith(".obj") else dst
                write_obj(f"{stem}_alt.obj", alt)
        print(f"ok   {src}: {len(meshes)} meshes, "
              f"{sum(len(m['V']) for m in meshes)} verts, {sum(len(m['F']) for m in meshes)} tris{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
