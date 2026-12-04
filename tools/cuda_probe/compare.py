#!/usr/bin/env python3
"""Compare two KerrReferenceRayOutputV2 files (e.g. Metal vs CPU/CUDA port).

Reports terminal-status agreement and, for rays both sides end on the disk,
the event-position differences.  Floating-point evaluation order differs
between compilers, so bitwise identity is not expected; chaotic rays near the
photon shell may legitimately change terminal status.
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
from collections import Counter
from pathlib import Path

REC = 176
STATUS = {0: "unset", 1: "disk", 2: "horizon", 3: "escape", 4: "invalid",
          5: "stepLimit", 6: "rejectLimit"}


def load(path: Path):
    blob = path.read_bytes()
    if len(blob) % REC:
        sys.exit(f"{path}: size {len(blob)} not a multiple of {REC}")
    rows = []
    for off in range(0, len(blob), REC):
        header = struct.unpack_from("<4I", blob, off)
        event = struct.unpack_from("<4f", blob, off + 80)
        counts = struct.unpack_from("<4I", blob, off + 128)
        terminal = struct.unpack_from("<4f", blob, off + 160)
        rows.append((header[3], event, counts, terminal, blob[off:off + REC]))
    return rows


def wrap(d: float) -> float:
    return abs((d + math.pi) % (2 * math.pi) - math.pi)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", type=Path)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--r-rel-tol", type=float, default=1e-3)
    args = ap.parse_args()
    a, b = load(args.reference), load(args.candidate)
    if len(a) != len(b):
        sys.exit(f"record counts differ: {len(a)} vs {len(b)}")
    n = len(a)
    identical = sum(x[4] == y[4] for x, y in zip(a, b))
    same_status = sum(x[0] == y[0] for x, y in zip(a, b))
    print(f"rays: {n}")
    print(f"bit-identical records: {identical} ({100.0 * identical / n:.2f}%)")
    print(f"same terminal status:  {same_status} ({100.0 * same_status / n:.2f}%)")
    print("reference status counts:", dict(Counter(STATUS.get(x[0], x[0]) for x in a)))
    print("candidate status counts:", dict(Counter(STATUS.get(y[0], y[0]) for y in b)))
    flips = Counter((STATUS.get(x[0], x[0]), STATUS.get(y[0], y[0]))
                    for x, y in zip(a, b) if x[0] != y[0])
    if flips:
        print("status flips (reference -> candidate):", dict(flips))
    dr, dth, dph = [], [], []
    for x, y in zip(a, b):
        if x[0] == 1 and y[0] == 1:
            dr.append(abs(y[1][1] - x[1][1]) / max(abs(x[1][1]), 1e-30))
            dth.append(abs(y[1][2] - x[1][2]))
            dph.append(wrap(y[1][3] - x[1][3]))
    if dr:
        dr.sort(); dth.sort(); dph.sort()
        q = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
        print(f"disk-hit pairs: {len(dr)}")
        for name, v in (("event r rel", dr), ("event theta abs", dth), ("event phi abs", dph)):
            print(f"  {name:16s} median {q(v, 0.5):.3e}  p99 {q(v, 0.99):.3e}  max {v[-1]:.3e}")
        bad = sum(v > args.r_rel_tol for v in dr)
        print(f"  disk hits with r rel diff > {args.r_rel_tol:g}: {bad}")
    steps_a = sum(x[2][0] for x in a)
    steps_b = sum(y[2][0] for y in b)
    print(f"accepted steps total: reference {steps_a}, candidate {steps_b} "
          f"({100.0 * (steps_b - steps_a) / max(steps_a, 1):+.3f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
