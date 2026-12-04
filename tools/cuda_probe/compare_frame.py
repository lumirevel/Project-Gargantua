#!/usr/bin/env python3
"""Compare a ported frame (collisions.bin + linear.bin) with the Metal capture.

collisions.bin: CollisionInfo (64 B): hit, ct, T, terminalStatus, v_disk(4f),
direct_world(4f), noise, emit_r_norm, emit_phi, emit_z_norm.
linear.bin: float4 per pixel: linear RGB radiance and a w lane that encodes
the sky (-3), a final source sample (2) or the raw cloud value.
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
from collections import Counter
from pathlib import Path


def records(path: Path, size: int, fmt: str):
    blob = path.read_bytes()
    if len(blob) % size:
        sys.exit(f"{path}: {len(blob)} bytes is not a multiple of {size}")
    s = struct.Struct(fmt)
    return [s.unpack_from(blob, off) for off in range(0, len(blob), size)]


def quant(values, ps=(0.5, 0.99, 1.0)):
    if not values:
        return "n/a"
    v = sorted(values)
    return "  ".join(f"p{int(p * 100)} {v[min(len(v) - 1, int(p * len(v)))]:.3e}" for p in ps)


def rel(a: float, b: float) -> float:
    if a == b:
        return 0.0
    return abs(a - b) / max(abs(a), abs(b), 1e-30)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", type=Path, help="Metal capture directory")
    ap.add_argument("candidate", type=Path, help="ported output directory")
    args = ap.parse_args()

    fmt_c = "<IffI4f4f4f"
    ca = records(args.reference / "collisions.bin", 64, fmt_c)
    cb = records(args.candidate / "collisions.bin", 64, fmt_c)
    if len(ca) != len(cb):
        sys.exit(f"pixel counts differ: {len(ca)} vs {len(cb)}")
    n = len(ca)
    print(f"pixels: {n}")
    same_bytes = sum(a == b for a, b in zip(ca, cb))
    same_term = sum(a[3] == b[3] for a, b in zip(ca, cb))
    print(f"collision records bit-identical: {same_bytes} ({100 * same_bytes / n:.2f}%)")
    print(f"terminal status equal:           {same_term} ({100 * same_term / n:.3f}%)")
    flips = Counter((a[3], b[3]) for a, b in zip(ca, cb) if a[3] != b[3])
    if flips:
        print(f"  status flips (metal -> port): {dict(flips)}")
    print("  metal status counts:", dict(Counter(a[3] for a in ca)))
    both_hit = [(a, b) for a, b in zip(ca, cb) if a[0] and b[0]]
    print(f"both disk hit: {len(both_hit)}")
    print(f"  T rel diff        {quant([rel(a[2], b[2]) for a, b in both_hit])}")
    print(f"  emit r rel diff   {quant([rel(a[13], b[13]) for a, b in both_hit])}")
    gvals = [max(rel(a[4 + k], b[4 + k]) for k in range(3)) for a, b in both_hit]
    print(f"  v_disk rel diff   {quant(gvals)}")
    print(f"  noise rel diff    {quant([rel(a[12], b[12]) for a, b in both_hit])}")

    la = records(args.reference / "linear.bin", 16, "<4f")
    lb = records(args.candidate / "linear.bin", 16, "<4f")
    same_lin = sum(a == b for a, b in zip(la, lb))
    print(f"linear pixels bit-identical: {same_lin} ({100 * same_lin / n:.2f}%)")
    w_class = lambda w: "sky" if w == -3.0 else ("final" if w == 2.0 else "cloud")
    wmis = sum(w_class(a[3]) != w_class(b[3]) for a, b in zip(la, lb))
    print(f"w-lane class mismatches: {wmis}")
    lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
    src = [(a, b) for a, b in zip(la, lb) if w_class(a[3]) != "sky" and w_class(b[3]) != "sky"]
    print(f"source pixels: {len(src)}")
    print(f"  luminance rel diff  {quant([rel(lum(a), lum(b)) for a, b in src])}")
    tot_a = sum(lum(a) for a, _ in src)
    tot_b = sum(lum(b) for _, b in src)
    print(f"  total luminance rel diff {rel(tot_a, tot_b):.3e}")
    sky = [(a, b) for a, b in zip(la, lb) if w_class(a[3]) == "sky" and w_class(b[3]) == "sky"]
    print(f"sky pixels: {len(sky)}  escape-direction max abs diff "
          f"{max((max(abs(a[k] - b[k]) for k in range(3)) for a, b in sky), default=0):.3e}")
    nonfinite = sum(not all(math.isfinite(x) for x in b) for b in lb)
    print(f"non-finite port pixels: {nonfinite}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
