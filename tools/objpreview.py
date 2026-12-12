#!/usr/bin/env python3
"""Render an OBJ to a PNG preview (3 flat-shaded views), no dependencies.

Handy for checking extractor output without a 3D program.

Usage: objpreview.py [--cull] IN.obj OUT.png [size]

--cull hides back-facing triangles (counter-clockwise = front, as in OBJ),
like most 3D viewers do, so winding errors show up as holes.
"""
import math
import struct
import sys
import zlib


def load(path):
    V, F = [], []
    for line in open(path):
        if line.startswith("v "):
            V.append(tuple(map(float, line.split()[1:4])))
        elif line.startswith("f "):
            F.append(tuple(int(t.split("/")[0]) - 1 for t in line.split()[1:4]))
    return V, F


def rotate(v, yaw, pitch):
    x, y, z = v
    c, s = math.cos(yaw), math.sin(yaw)
    x, z = c * x + s * z, -s * x + c * z
    c, s = math.cos(pitch), math.sin(pitch)
    return x, c * y - s * z, s * y + c * z


def render(V, F, S, yaw, pitch, cull=False):
    img = bytearray(b"\x30\x30\x38" * S * S)
    zbuf = [1e30] * (S * S)
    R = [rotate(v, yaw, pitch) for v in V]
    xs, ys = [r[0] for r in R], [r[1] for r in R]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    sc = 0.9 * S / max(max(xs) - min(xs), max(ys) - min(ys), 1e-9)
    P = [((r[0] - cx) * sc + S / 2, S / 2 - (r[1] - cy) * sc, r[2]) for r in R]
    for a, b, c in F:
        A, B, C = R[a], R[b], R[c]
        u = [B[i] - A[i] for i in range(3)]
        w = [C[i] - A[i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        if cull and n[2] >= 0:  # camera looks along +z; front faces have n.z < 0
            continue
        ln = math.sqrt(sum(t * t for t in n)) or 1
        shade = int(60 + 190 * min(1, abs(n[0] * 0.4 + n[1] * 0.6 - n[2] * 0.7) / ln))
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P[a], P[b], P[c]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            continue
        for y in range(max(0, int(min(y0, y1, y2))), min(S, int(max(y0, y1, y2)) + 1)):
            for x in range(max(0, int(min(x0, x1, x2))), min(S, int(max(x0, x1, x2)) + 1)):
                l0 = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / den
                l1 = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / den
                l2 = 1 - l0 - l1
                if l0 < 0 or l1 < 0 or l2 < 0:
                    continue
                z = l0 * z0 + l1 * z1 + l2 * z2
                k = y * S + x
                if z < zbuf[k]:
                    zbuf[k] = z
                    img[k * 3:k * 3 + 3] = bytes((shade, shade, min(255, shade + 20)))
    return img


def main(argv):
    cull = "--cull" in argv
    argv = [a for a in argv if a != "--cull"]
    if len(argv) < 2:
        print(__doc__)
        return 1
    V, F = load(argv[0])
    S = int(argv[2]) if len(argv) > 2 else 200
    views = [render(V, F, S, a, b, cull) for a, b in ((0.6, 0.4), (math.pi / 2, 0), (0, math.pi / 2))]
    rows = b"".join(b"\0" + b"".join(v[y * S * 3:(y + 1) * S * 3] for v in views) for y in range(S))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    with open(argv[1], "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", S * 3, S, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
