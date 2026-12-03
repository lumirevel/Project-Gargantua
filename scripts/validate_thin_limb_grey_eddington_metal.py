#!/usr/bin/env python3
"""Thin limb law gates L1/L2 (docs/realism/thin_limb_grey_eddington_mono_v1.md).

Compiles ``Blackhole/integral.metal`` with ``BH_ENABLE_THIN_LIMB_PROBE``
(validation-only kernel ``thinLimbGreyEddingtonProbeV1``), which evaluates
the production ``comp_thin_limb_grey_planck_lambda_v1`` (6-node
Gauss-Laguerre) for (lambda, T, mu) rows.

Reference (binary64): the grey-Eddington emergent monochromatic intensity
    I_lambda(mu) = int_0^inf B_lambda(T (3/4 (mu x + 2/3))^{1/4}) e^{-x} dx
on composite 40-point Gauss-Legendre over [0, 2] (40 panels) and [2, 80]
(156 panels).

L1: |I_gpu / I_ref - 1| <= 5e-4 (quadrature alone <= 1.0e-4).
L2: sum_i w_i s_i^4 = 0.5 + 0.75 mu within 2e-6 relative (bolometric law).

``--mutation bolometric`` (B_lambda(T) (0.5 + 0.75 mu), the old law) must
FAIL L1.  Pure Python (no NumPy).  Writes a JSON report to --out-dir.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_kerr_ks_slab_events_metal as slab  # noqa: E402

ROOT = slab.ROOT
INTEGRAL = slab.INTEGRAL
DEFAULT_OUT = Path("/private/tmp/bh_thin_limb_grey_eddington")
ENABLE_MACRO = "BH_ENABLE_THIN_LIMB_PROBE"
MUTATIONS = {"bolometric": "BH_THIN_LIMB_MUTATE_BOLOMETRIC"}
KERNEL = "thinLimbGreyEddingtonProbeV1"
IN_BYTES = 32
OUT_BYTES = 32
MARKER = 0x544C4D42
TOL_L1 = 5.0e-4
TOL_L2 = 2.0e-6

LAMS_NM = (380.0, 450.0, 550.0, 650.0, 750.0)
TEMPS = (1.0e3, 3.0e3, 1.0e4, 3.0e4, 1.0e5, 1.0e6)
MUS = (0.0, 0.05, 0.3, 0.7, 1.0)

H = 6.62607015e-34
C = 2.99792458e8
K = 1.380649e-23


def planck(lam: float, t: float) -> float:
    x = H * C / (lam * K * t)
    return 2.0 * H * C * C / lam ** 5 / math.expm1(x)


def gauss_legendre(n: int):
    nodes, weights = [], []
    for i in range(1, n + 1):
        x = math.cos(math.pi * (i - 0.25) / (n + 0.5))
        for _ in range(100):
            p0, p1 = 1.0, x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1.0)
            dx = p1 / dp
            x -= dx
            if abs(dx) < 1e-16:
                break
        nodes.append(x)
        weights.append(2.0 / ((1.0 - x * x) * dp * dp))
    return nodes, weights


GL_X, GL_W = gauss_legendre(40)
EDGES = [2.0 * i / 40 for i in range(41)] + [2.0 + 78.0 * i / 156 for i in range(1, 157)]


def scale(y: float) -> float:
    return (0.75 * (y + 2.0 / 3.0)) ** 0.25


def reference(lam: float, t: float, mu: float) -> float:
    if mu == 0.0:
        return planck(lam, t * scale(0.0))
    tot = 0.0
    for a, b in zip(EDGES[:-1], EDGES[1:]):
        h, m = 0.5 * (b - a), 0.5 * (a + b)
        tot += h * sum(w * planck(lam, t * scale(mu * (h * x + m))) * math.exp(-(h * x + m))
                       for x, w in zip(GL_X, GL_W))
    return tot


def make_rows():
    return [(slab.f32(lam), slab.f32(t), slab.f32(mu))
            for lam in LAMS_NM for t in TEMPS for mu in MUS]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--mutation", choices=sorted(MUTATIONS))
    args = ap.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    rows = make_rows()
    blob = b"".join(struct.pack("<4I4f", i, 0, 0, 0, *r, 0.0) for i, r in enumerate(rows))
    (out / "inputs.bin").write_bytes(blob)
    src, exe = out / "tl_runner.swift", out / "tl_runner"
    src.write_text(slab.RUNNER_SWIFT.replace("__IN__", str(IN_BYTES))
                   .replace("__OUT__", str(OUT_BYTES)).replace("__KERNEL__", KERNEL))
    slab.run(["xcrun", "swiftc", "-O", str(src), "-o", str(exe)], out / "swiftc.log")
    label = args.mutation or "sound"
    air, lib = out / f"tl_{label}.air", out / f"tl_{label}.metallib"
    cmd = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
           f"-D{ENABLE_MACRO}=1"]
    if args.mutation:
        cmd.append(f"-D{MUTATIONS[args.mutation]}=1")
    cmd += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    slab.run(cmd, out / f"metal_{label}.log")
    slab.run(["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(lib)],
             out / f"metallib_{label}.log")
    p = slab.run([str(exe), str(lib), str(out / "inputs.bin"), str(out / "outputs.bin"),
                  str(len(rows))], out / "dispatch.log")
    dispatch = json.loads(p.stdout.strip().splitlines()[-1])
    data = (out / "outputs.bin").read_bytes()

    problems: list[str] = []
    worst = {"L1": 0.0, "L2": 0.0}
    for i, (lam, t, mu) in enumerate(rows):
        rec = struct.unpack_from("<4I4f", data, i * OUT_BYTES)
        marker, rid = rec[0], rec[1]
        i_gpu, b_gpu, bol, lin = rec[4:8]
        tag = f"row {i} (lambda {lam:g} nm, T {t:g}, mu {mu:g})"
        if marker != MARKER or rid != i:
            problems.append(f"{tag}: bad header")
            continue
        ref = reference(lam * 1e-9, t, mu)
        e1 = abs(i_gpu / ref - 1.0)
        worst["L1"] = max(worst["L1"], e1 / TOL_L1)
        if not e1 <= TOL_L1:
            problems.append(f"{tag}: I/I_ref {i_gpu / ref:.7g} (I/B {i_gpu / b_gpu:.5g}, "
                            f"bolometric law {lin:.5g})")
        lin64 = 0.5 + 0.75 * mu
        e2 = abs(bol / lin64 - 1.0)
        worst["L2"] = max(worst["L2"], e2 / TOL_L2)
        if not e2 <= TOL_L2:
            problems.append(f"{tag}: sum w s^4 {bol:.9g} vs {lin64:.9g}")

    report = {
        "gate": "thin limb grey-Eddington L1/L2",
        "mutation": args.mutation,
        "rows": len(rows),
        "worstOverTolerance": worst,
        "problems": len(problems),
        "firstProblems": problems[:12],
        "dispatch": dispatch,
        "seconds": round(time.time() - t0, 2),
        "pass": not problems,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("mutation", "rows", "worstOverTolerance",
                                             "problems", "pass")}))
    for line in problems[:6]:
        print("  " + line)
    return 0 if not problems else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except slab.ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
