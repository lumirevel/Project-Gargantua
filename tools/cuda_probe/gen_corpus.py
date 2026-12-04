#!/usr/bin/env python3
"""Write a screen-grid corpus for traceKerrReferenceCorpusV2.

Each ray starts at a distant observer (r0, inclination acos(mu)) with
Bardeen screen coordinates (alpha, beta) on an N x N grid; initial momenta
are computed in binary64 exactly as scripts/benchmark_production_grtrans_
ray_equality.py::binary64_initial does, then packed into the 96-byte
KerrReferenceRayInputV2 ABI.
"""
from __future__ import annotations

import argparse
import math
import struct
from pathlib import Path

INPUT_STRUCT = struct.Struct("<4I4f4f4f4f4I")
assert INPUT_STRUCT.size == 96


def initial(alpha: float, beta: float, a: float, mu: float, r: float):
    theta = math.acos(mu)
    sin2 = math.sin(theta) ** 2
    cos2 = math.cos(theta) ** 2
    lz = -alpha * math.sqrt(1.0 - mu * mu)
    q = beta * beta + mu * mu * (alpha * alpha - a * a)
    ptheta2 = q - cos2 * (lz * lz / sin2 - a * a)
    ptheta = math.copysign(math.sqrt(max(ptheta2, 0.0)), beta if beta else 1.0)
    sigma = r * r + a * a * cos2
    delta = r * r - 2.0 * r + a * a
    aa = (r * r + a * a) ** 2 - a * a * delta * sin2
    gtt = -aa / (sigma * delta)
    gtphi = -(2.0 * a * r) / (sigma * delta)
    gphiphi = (delta - a * a * sin2) / (sigma * delta * sin2)
    grr = delta / sigma
    gtheta = 1.0 / sigma
    qphi = -lz
    rest = gtt + 2.0 * gtphi * qphi + gphiphi * qphi * qphi + gtheta * ptheta * ptheta
    pr = -math.sqrt(max(-rest / grr, 0.0))
    return theta, lz, q, pr, ptheta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=256, help="grid is n x n rays")
    ap.add_argument("--extent", type=float, default=15.0, help="|alpha|,|beta| <= extent (M)")
    ap.add_argument("--spin", type=float, default=0.9)
    ap.add_argument("--mu", type=float, default=0.5, help="cos(observer inclination)")
    ap.add_argument("--r0", type=float, default=1000.0, help="observer radius (M)")
    ap.add_argument("--h", type=float, default=2.0, help="initial step (M)")
    ap.add_argument("--tol", type=float, default=2.5e-5)
    ap.add_argument("--max-steps", type=int, default=40000)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    n, e = args.n, args.extent
    payload = bytearray()
    for j in range(n):
        beta = e - (j + 0.5) * (2.0 * e / n)
        for i in range(n):
            alpha = -e + (i + 0.5) * (2.0 * e / n)
            theta, lz, q, pr, ptheta = initial(alpha, beta, args.spin, args.mu, args.r0)
            payload += INPUT_STRUCT.pack(
                2, 96, j * n + i, 1,
                0.0, args.r0, theta, 0.0,
                args.spin, lz, q, 0.5 * math.pi,
                pr, ptheta, 0.0, 0.0,
                args.h, args.tol, 1.0001 * args.r0, 3.0 * args.r0,
                args.max_steps, 0, 0, 0,
            )
    args.out.write_bytes(payload)
    print(f"wrote {n * n} rays ({len(payload)} bytes) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
