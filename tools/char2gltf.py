#!/usr/bin/env python3
"""Export Pursuit Force characters as rigged, animated glTF 2.0 (.glb).

Usage: char2gltf.py CHARACTER.chpsp [ANIMS.anp ...] -o OUT.glb
       char2gltf.py --all CHARACTERS_DIR -o OUTDIR
           every character (with its own animations) -> OUTDIR/characters,
           every shared animation set (Male1_*) -> OUTDIR/animations

The .glb contains the LOD0 mesh in bind pose, its skeleton and skin weights,
and every animation of the given .anp files. Opens in Blender (File > Import >
glTF 2.0) and any glTF viewer.

File formats (little-endian)
----------------------------
Skeleton (inside each .chpsp LOD chunk): N consecutive 0x110-byte bone records
  +0x00  4x4 inverse bind matrix (model space -> bone space)
  +0x80  4x4 local bind matrix (bone -> parent)
  +0xC0  4x4 model-space bind matrix (bone -> model, the inverse of +0x00)
  +0x100 u32 pointer to the parent record, i32 parent index (-1 = root)
  Matrices are row-major with v' = v * M (translation in the last row); the
  same 16 floats read column-major are the glTF matrix.
  Human characters have 21 bones: 0 root, 1 hips, 2 spine, 3 chest,
  4-7 / 8-11 the two arms (clavicle, upper arm, forearm, hand), 12 neck,
  13 head, 14-16 / 17-19 the two legs (thigh, shin, foot), 20 attachment.
  (Bone names are not stored in the game; these are descriptive.)

Skinned mesh (vertex type 0x1C321): 8 u8 weights (sum 128), u8 UV, s8 normal,
  s16 position. The mesh descriptor lists 16-byte draw entries, then the bone
  palette: u8[n] (padded to 4) mapping weight slot -> bone index, a u32
  pointer and u32 n. The f32 at descriptor+12 is the mesh scale (positions
  are stored in -1..1; the trooper's scale is 1.8885, making him 1.89 tall).

.anp animation pack:
  0x00 "\\xF0\\xF0\\xF0\\xF0", u32 animation count A
  0x10 A x 32 bytes: u32 offset, u32 track count, u32 offset, u32 0,
                     f32 length in frames, then 12 bytes not used here
                     (often 0xCC filler or stale pointers)
  animation: track count x 16 bytes (u32 key offset, u32 key count,
             u32 key format, u32 0), one track per bone, in bone order
  key (16 bytes): 8 x u16 in a custom float format (1 sign bit, 6 exponent
             bits with bias 31, 9 mantissa bits; exponent 0 = zero):
             rotation quaternion x, y, z, w (local, same convention as
             glTF), translation x, y, z (local, skeleton units), time (frames)
  key format 1 (only Convicts_Boss_Ball.anp and Vehicles/Animation/
             YakuzaBossTruck.anp): 32-byte keys, the same 8 values as f32
  Playback rate is not stored in these files; 30 frames per second is assumed.
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import psp3d2obj as M  # noqa: E402

FPS = 30.0


# ---------------------------------------------------------------- skeleton

def find_skeleton(buf, lo, hi):
    """Return (record offset, bone count) of the skeleton in [lo, hi)."""
    n = len(buf) // 4
    f = struct.unpack_from(f"<{n}f", buf)
    for o in range(lo, hi - 0x110, 4):
        k = o // 4
        if not (M._is_matrix(f, k) and M._is_matrix(f, k + 32) and M._is_matrix(f, k + 48)):
            continue
        if struct.unpack_from("<i", buf, o + 0x104)[0] != -1:
            continue
        count = 1
        while o + 0x110 * (count + 1) <= hi:
            r = o + 0x110 * count
            parent = struct.unpack_from("<i", buf, r + 0x104)[0]
            if not (0 <= parent < count and M._is_matrix(f, r // 4) and M._is_matrix(f, r // 4 + 32)):
                break
            count += 1
        if count > 1:
            return o, count
    return None, 0


def read_bones(buf, start, count):
    bones = []
    for i in range(count):
        r = start + 0x110 * i
        bones.append(dict(inv_bind=struct.unpack_from("<16f", buf, r),
                          local=struct.unpack_from("<16f", buf, r + 0x80),
                          parent=struct.unpack_from("<i", buf, r + 0x104)[0]))
    return bones


def mat_to_trs(m):
    """Row-major v*M matrix -> glTF translation, (x, y, z, w) rotation, scale."""
    t = list(m[12:15])
    R = [[m[c * 4 + r] for c in range(3)] for r in range(3)]  # column-vector form
    scale = []
    for c in range(3):  # some bones (e.g. coat bones) carry a slight scale
        ln = math.sqrt(sum(R[r][c] ** 2 for r in range(3))) or 1.0
        scale.append(ln)
        for r in range(3):
            R[r][c] /= ln
    tr = R[0][0] + R[1][1] + R[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1) * 2
        q = [(R[2][1] - R[1][2]) / s, (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s, 0.25 * s]
    else:
        i = max(range(3), key=lambda k: R[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1 + R[i][i] - R[j][j] - R[k][k])) * 2
        q = [0.0, 0.0, 0.0, 0.0]
        q[i] = 0.25 * s
        q[j] = (R[j][i] + R[i][j]) / s
        q[k] = (R[k][i] + R[i][k]) / s
        q[3] = (R[k][j] - R[j][k]) / s
    ln = math.sqrt(sum(x * x for x in q)) or 1.0
    return t, [x / ln for x in q], scale


# -------------------------------------------------------------- skinned mesh

def palette_and_scale(buf, grp, cb, n_bones, w, starts):
    """Find the bone palette and mesh scale for a skinned draw group."""
    rel = grp[0]["vt_at"] - cb
    for k in range(3, len(w)):
        if w[k] != rel:
            continue
        entry = k * 4 - 12
        lst = entry
        while lst - 16 >= cb and (w[(lst - 16) // 4 + 3] in starts):
            lst -= 16
        end = entry + 16
        while end + 16 <= len(buf) and w[end // 4 + 3] in starts:
            end += 16
        for plen in (4, 8, 12, 16):
            if end + plen + 8 > len(buf):
                break
            cnt = w[(end + plen + 4) // 4]
            if 0 < cnt <= plen and (cnt + 3) // 4 * 4 == plen:
                pal = list(buf[end:end + cnt])
                if all(p < n_bones for p in pal):
                    scale = 1.0
                    for d in range(cb, len(buf) - 16, 4):  # descriptor -> list
                        if w[d // 4] == lst - cb:
                            (s,) = struct.unpack_from("<f", buf, d + 12)
                            if math.isfinite(s) and 0.01 < s < 100:
                                scale = s
                                break
                    return pal, scale
    return None, 1.0


def build_mesh(buf, draws, offsets, chunk_lo, chunk_hi, n_bones):
    n = len(buf) // 4
    w = struct.unpack_from(f"<{n}I", buf)
    starts = {g[0]["vt_at"] - chunk_lo for g in draws}
    P, Nn, UV, J, W, F = [], [], [], [], [], []
    stats = dict(groups=0, no_palette=0)
    for grp, offs in zip(draws, offsets):
        if not (chunk_lo <= grp[0]["at"] < chunk_hi) or offs is None or "w" not in grp[0]["lay"]:
            continue
        pal, scale = palette_and_scale(buf, grp, chunk_lo, n_bones, w, starts)
        if pal is None:
            stats["no_palette"] += 1
            continue
        stats["groups"] += 1
        base = len(P)
        Vg, Ng, idx = [], [], []
        for d, off in zip(grp, offs):
            first = len(Vg)
            wo, _wf, nw = d["lay"]["w"]
            for k in range(d["count"]):
                o = off + k * d["size"]
                p, uv, nm = M.read_vertex(buf, o, d["lay"])
                ws = list(buf[o + wo:o + wo + nw])
                infl = sorted(((ws[s] / 128.0, pal[s]) for s in range(min(nw, len(pal))) if ws[s]),
                              reverse=True)[:8]
                tot = sum(x for x, _ in infl) or 1.0
                infl = [(x / tot, b) for x, b in infl] + [(0.0, 0)] * (8 - len(infl))
                Vg.append([c * scale for c in p])
                Ng.append(nm or [0.0, 1.0, 0.0])
                P.append(Vg[-1]); Nn.append(Ng[-1]); UV.append(uv or [0.0, 0.0])
                J.append([b for _, b in infl]); W.append([x for x, _ in infl])
            idx += M.strip_tris(list(range(first, first + d["count"])), d["ptype"])
        st = {"flipped_tris": 0}
        from collections import Counter
        idx = M.orient(idx, Vg, Ng, Counter())
        F += [(a + base, b + base, c + base) for a, b, c in idx]
    return P, Nn, UV, J, W, F, stats


# ---------------------------------------------------------------- animation

def f16(u):
    e = (u >> 9) & 0x3F
    if e == 0:
        return 0.0
    return (-1.0 if u & 0x8000 else 1.0) * (1 + (u & 0x1FF) / 512.0) * 2.0 ** (e - 31)


def read_anp(path):
    buf = open(path, "rb").read()
    if buf[:4] != b"\xf0\xf0\xf0\xf0":
        raise ValueError("not an .anp file")
    (count,) = struct.unpack_from("<I", buf, 4)
    anims = []
    for i in range(count):
        off, ntracks, _off2, _z, length = struct.unpack_from("<IIIIf", buf, 0x10 + 32 * i)
        tracks = []
        for t in range(ntracks):
            ko, kc, full = struct.unpack_from("<III", buf, off + 16 * t)
            keys = []
            for k in range(kc):
                if full == 1:   # 32-byte keys of plain f32 (2 files: Convicts_Boss_Ball, YakuzaBossTruck)
                    v = struct.unpack_from("<8f", buf, ko + 32 * k)
                else:           # 16-byte keys of the custom 16-bit float
                    v = [f16(x) for x in struct.unpack_from("<8H", buf, ko + 16 * k)]
                keys.append((v[7], list(v[0:4]), list(v[4:7])))
            tracks.append(keys)
        anims.append(dict(length=length, tracks=tracks))
    return anims


# --------------------------------------------------------------------- glTF

class GLB:
    def __init__(self):
        self.bin = bytearray()
        self.views, self.accs = [], []

    def add(self, data, comp, typ, count, target=None, minmax=None):
        while len(self.bin) % 4:
            self.bin += b"\0"
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            view["target"] = target
        self.bin += data
        self.views.append(view)
        acc = {"bufferView": len(self.views) - 1, "componentType": comp, "count": count, "type": typ}
        if minmax:
            acc["min"], acc["max"] = minmax
        self.accs.append(acc)
        return len(self.accs) - 1


def vec_minmax(rows):
    return ([min(r[i] for r in rows) for i in range(len(rows[0]))],
            [max(r[i] for r in rows) for i in range(len(rows[0]))])


def export(chpsp, anps, out):
    buf = M.load(chpsp)
    bases = M.chunk_bases(buf)
    lo, hi = bases[0], (bases[1] if len(bases) > 1 else len(buf))
    sk, nb = find_skeleton(buf, lo, hi)
    if sk is None:
        raise ValueError("no skeleton found")
    bones = read_bones(buf, sk, nb)
    draws = M.find_draws(buf)
    offsets = M.resolve_offsets(buf, draws)
    P, N, UV, J, W, F, stats = build_mesh(buf, draws, offsets, lo, hi, nb)
    if not F:
        raise ValueError(f"no skinned geometry ({stats})")

    g = GLB()
    FLOAT, USHORT, UINT = 5126, 5123, 5125
    pos = g.add(struct.pack(f"<{len(P) * 3}f", *[c for p in P for c in p]), FLOAT, "VEC3", len(P),
                34962, vec_minmax(P))
    nrm = []
    for v in N:
        ln = math.sqrt(sum(c * c for c in v)) or 1.0
        nrm.append([c / ln for c in v])
    nor = g.add(struct.pack(f"<{len(nrm) * 3}f", *[c for p in nrm for c in p]), FLOAT, "VEC3", len(nrm), 34962)
    tex = g.add(struct.pack(f"<{len(UV) * 2}f", *[c for p in UV for c in p[:2]]), FLOAT, "VEC2", len(UV), 34962)
    j0 = g.add(struct.pack(f"<{len(J) * 4}H", *[b for j in J for b in j[:4]]), USHORT, "VEC4", len(J), 34962)
    w0 = g.add(struct.pack(f"<{len(W) * 4}f", *[x for w in W for x in w[:4]]), FLOAT, "VEC4", len(W), 34962)
    j1 = g.add(struct.pack(f"<{len(J) * 4}H", *[b for j in J for b in j[4:8]]), USHORT, "VEC4", len(J), 34962)
    w1 = g.add(struct.pack(f"<{len(W) * 4}f", *[x for w in W for x in w[4:8]]), FLOAT, "VEC4", len(W), 34962)
    ind = g.add(struct.pack(f"<{len(F) * 3}I", *[i for t in F for i in t]), UINT, "SCALAR", len(F) * 3, 34963)
    ibm = g.add(struct.pack(f"<{nb * 16}f", *[x for b in bones for x in b["inv_bind"]]), FLOAT, "MAT4", nb)

    nodes = []
    for i, b in enumerate(bones):
        t, r, sc = mat_to_trs(b["local"])
        node = {"name": f"bone{i:02d}", "translation": t, "rotation": r}
        if any(abs(x - 1) > 1e-4 for x in sc):
            node["scale"] = sc
        nodes.append(node)
    for i, b in enumerate(bones):
        if b["parent"] >= 0:
            nodes[b["parent"]].setdefault("children", []).append(i)
    mesh_node = len(nodes)
    name = os.path.splitext(os.path.basename(chpsp))[0]
    nodes.append({"name": name, "mesh": 0, "skin": 0})
    roots = [i for i, b in enumerate(bones) if b["parent"] < 0]

    # Tracks map to bones by index. Animations with more tracks than bones
    # also move props (extra tracks -> extra nodes "track21", ...); those with
    # fewer tracks than bones animate an object, not the body ("object_track0"...).
    extra = {}

    def target(bi, ntracks):
        key = ("extra" if ntracks >= nb else "object", bi)
        if ntracks >= nb and bi < nb:
            return bi
        if key not in extra:
            nodes.append({"name": (f"track{bi}" if key[0] == "extra" else f"object_track{bi}")})
            extra[key] = len(nodes) - 1
        return extra[key]

    anims, skipped = [], 0
    for path in anps:
        stem = os.path.splitext(os.path.basename(path))[0]
        for ai, a in enumerate(read_anp(path)):
            samplers, channels = [], []
            for ti, keys in enumerate(a["tracks"]):
                bi = target(ti, len(a["tracks"]))
                ks, last = [], None
                for k in keys:  # glTF needs strictly increasing times
                    if last is None or k[0] > last:
                        ks.append(k)
                        last = k[0]
                if not ks:
                    continue
                times = [k[0] / FPS for k in ks]
                ta = g.add(struct.pack(f"<{len(times)}f", *times), FLOAT, "SCALAR", len(times),
                           minmax=([min(times)], [max(times)]))
                ra = g.add(struct.pack(f"<{len(ks) * 4}f", *[c for k in ks for c in k[1]]), FLOAT, "VEC4", len(ks))
                tr = g.add(struct.pack(f"<{len(ks) * 3}f", *[c for k in ks for c in k[2]]), FLOAT, "VEC3", len(ks))
                for acc, path_ in ((ra, "rotation"), (tr, "translation")):
                    samplers.append({"input": ta, "output": acc, "interpolation": "LINEAR"})
                    channels.append({"sampler": len(samplers) - 1, "target": {"node": bi, "path": path_}})
            if channels:
                anims.append({"name": f"{stem}_{ai:03d}", "samplers": samplers, "channels": channels})

    gltf = {
        "asset": {"version": "2.0", "generator": "Pursuit-Force-Decomp char2gltf.py"},
        "scene": 0,
        "scenes": [{"nodes": roots + [mesh_node] + sorted(extra.values())}],
        "nodes": nodes,
        "meshes": [{"name": name, "primitives": [{
            "attributes": {"POSITION": pos, "NORMAL": nor, "TEXCOORD_0": tex,
                           "JOINTS_0": j0, "WEIGHTS_0": w0, "JOINTS_1": j1, "WEIGHTS_1": w1},
            "indices": ind}]}],
        "skins": [{"joints": list(range(nb)), "inverseBindMatrices": ibm, "skeleton": roots[0]}],
        "accessors": g.accs, "bufferViews": g.views,
        "buffers": [{"byteLength": len(g.bin)}],
    }
    if anims:
        gltf["animations"] = anims
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binp = bytes(g.bin) + b"\0" * (-len(g.bin) % 4)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "wb") as fo:
        fo.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binp)))
        fo.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        fo.write(struct.pack("<II", len(binp), 0x004E4942) + binp)
    return dict(bones=nb, verts=len(P), tris=len(F), anims=len(anims), anims_skipped=skipped, **stats)


# The game's animation packs are named after the gang ("Vixens", "Killer66")
# while the models use other names; Killer66 is the Yakuza gang (verified:
# Killer66_Boss.anp has 26 tracks, Yakuza_Boss.chpsp has 26 bones).
ANP_OWNER = {"Vixens_Boss": "Vixen_Boss", "Vixens_Lieutenant": "Vixen_Lieutenant",
             "Killer66_Boss": "Yakuza_Boss", "Killer66_Lieutenant": "Yakuza_Lieutenant",
             "Convicts_Boss_Ball": "Convicts_Boss"}
# Shared human animation sets are viewed on this body.
VIEW_BODY = "Police_Trooper"


def export_all(chardir, outdir):
    import glob
    owned = {}
    for a in sorted(glob.glob(os.path.join(chardir, "*.anp"))):
        n = os.path.splitext(os.path.basename(a))[0]
        owner = ANP_OWNER.get(n, n)
        if os.path.exists(os.path.join(chardir, owner + ".chpsp")):
            owned.setdefault(owner, []).append(a)
    for c in sorted(glob.glob(os.path.join(chardir, "*.chpsp"))):
        n = os.path.splitext(os.path.basename(c))[0]
        print(n, export(c, owned.get(n, []), os.path.join(outdir, "characters", n + ".glb")))
    shared = [a for a in sorted(glob.glob(os.path.join(chardir, "*.anp")))
              if a not in [x for v in owned.values() for x in v]]
    for a in shared:
        n = os.path.splitext(os.path.basename(a))[0]
        print(n, export(os.path.join(chardir, VIEW_BODY + ".chpsp"), [a],
                        os.path.join(outdir, "animations", n + ".glb")))


def main(argv):
    if "--all" in argv:
        i = argv.index("-o")
        export_all(argv[argv.index("--all") + 1], argv[i + 1])
        return 0
    if "-o" not in argv or len(argv) < 3:
        print(__doc__)
        return 1
    i = argv.index("-o")
    out, inputs = argv[i + 1], argv[:i] + argv[i + 2:]
    chars = [p for p in inputs if p.lower().endswith(".chpsp")]
    anps = [p for p in inputs if p.lower().endswith(".anp")]
    if len(chars) != 1:
        print("give exactly one .chpsp")
        return 1
    print(chars[0], export(chars[0], anps, out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
