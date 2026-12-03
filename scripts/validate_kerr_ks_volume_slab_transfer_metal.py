#!/usr/bin/env python3
"""KS-VOL-3 gate G2: isothermal slab transfer against the analytic answer.

Compiles ``Blackhole/integral.metal`` with
``BH_ENABLE_KS_VOL_SLAB_TRANSFER_PROBE`` (validation-only kernel
``kerrKSVolumeSlabTransferProbeV1``).  The kernel marches a straight ray
through a static isothermal plane-parallel slab in flat space (Gaussian
density, |z| <= 4H, vertical optical depth tau_perp) at mu = cos(i), using
the production sub-step rule ``kerr_ks_volume_substep_v1`` and the
production accumulation ``kerr_ks_volume_accumulate_v1`` of the KS volume
march (docs/realism/kerr_ks_volume_clouds_v1.md, ticket KS-VOL-3).

Exact answer (binary64 here):
    I / B = 1 - exp(-tau / mu),  tau = tau_perp erf(2 sqrt 2),
except that the march stops at T_fg < 1e-4 (then I / B >= 1 - 1e-4).

Gate: |I / (B (1 - e^{-tau/mu})) - 1| <= 1e-3 in X, Y and Z, and the residual
transmittance matches e^{-tau/mu} within 1e-3 relative (or both < 1e-4).
The geometric part of the march (slab events on the Hermite surrogate,
fresh DP5 states) is covered by KS-VOL-1 and the full-frame gates.

``--mutation tfg-after`` (weights use the updated foreground transmittance)
must FAIL.  Pure Python (no NumPy).  Writes a JSON report to --out-dir.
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
DEFAULT_OUT = Path("/private/tmp/bh_ks_volume_slab_transfer")
ENABLE_MACRO = "BH_ENABLE_KS_VOL_SLAB_TRANSFER_PROBE"
MUTATIONS = {"tfg-after": "BH_KS_VOL_MUTATE_TFG_AFTER"}
KERNEL = "kerrKSVolumeSlabTransferProbeV1"
IN_BYTES = 32
OUT_BYTES = 48
MARKER = 0x4B535654
TOL = 1.0e-3
ABSORBED = 1.0e-4

TAUS = (1.0e-3, 0.1, 1.0, 10.0, 1.0e3, 1.0e4)
MUS = (1.0, 0.5, 0.2, 0.05)
TEMPS = (3000.0, 1.0e4, 1.0e5)
HEIGHTS = (0.05, 1.0, 30.0)


def make_rows():
    rows = []
    for tau in TAUS:
        for mu in MUS:
            for t in TEMPS:
                for h in HEIGHTS:
                    rows.append((slab.f32(tau), slab.f32(mu), slab.f32(t), slab.f32(h)))
    return rows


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
    blob = b"".join(struct.pack("<4I4f", i, 0, 0, 0, *r) for i, r in enumerate(rows))
    (out / "inputs.bin").write_bytes(blob)
    src, exe = out / "vt_runner.swift", out / "vt_runner"
    src.write_text(slab.RUNNER_SWIFT.replace("__IN__", str(IN_BYTES))
                   .replace("__OUT__", str(OUT_BYTES)).replace("__KERNEL__", KERNEL))
    slab.run(["xcrun", "swiftc", "-O", str(src), "-o", str(exe)], out / "swiftc.log")
    label = args.mutation or "sound"
    air, lib = out / f"vt_{label}.air", out / f"vt_{label}.metallib"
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
    worst = {"intensity": 0.0, "transmittance": 0.0}
    max_samples = 0
    absorbed_rows = 0
    erf4 = math.erf(2.0 * math.sqrt(2.0))
    for i, (tau_perp, mu, temp, h) in enumerate(rows):
        rec = struct.unpack_from("<4I4f4f", data, i * OUT_BYTES)
        marker, rid, samples, absorbed = rec[0:4]
        xyz, t_fg = rec[4:7], rec[7]
        bxyz, tau_got = rec[8:11], rec[11]
        tag = f"row {i} (tau {tau_perp:g}, mu {mu:g}, T {temp:g}, H {h:g})"
        if marker != MARKER or rid != i:
            problems.append(f"{tag}: bad header")
            continue
        max_samples = max(max_samples, samples)
        absorbed_rows += int(absorbed)
        tau_exact = tau_perp * erf4 / mu
        t_exact = math.exp(-tau_exact)
        frac = -math.expm1(-tau_exact)
        for c in range(3):
            if not bxyz[c] > 0.0:
                continue
            ratio = xyz[c] / (bxyz[c] * frac)
            err = abs(ratio - 1.0)
            if absorbed:
                # Truncated at T_fg < 1e-4: I / B in [1 - T_fg_stop - TOL, 1].
                err = max(0.0, abs(xyz[c] / bxyz[c] - frac) - ABSORBED)
            worst["intensity"] = max(worst["intensity"], err / TOL)
            if err > TOL:
                problems.append(f"{tag}: channel {c} I/B {xyz[c] / bxyz[c]:.7g} "
                                f"vs {frac:.7g} (err {err:.3g})")
        if absorbed:
            if not t_fg < ABSORBED:
                problems.append(f"{tag}: absorbed with T_fg {t_fg:g}")
        else:
            terr = abs(t_fg - t_exact) / max(t_exact, 1e-30)
            if t_exact < ABSORBED and t_fg < 2 * ABSORBED:
                terr = 0.0
            worst["transmittance"] = max(worst["transmittance"], terr / TOL)
            if terr > TOL:
                problems.append(f"{tag}: T_fg {t_fg:.7g} vs {t_exact:.7g}")

    report = {
        "gate": "KS-VOL-3 G2 isothermal slab",
        "mutation": args.mutation,
        "rows": len(rows),
        "absorbedRows": absorbed_rows,
        "maxSamples": max_samples,
        "worstOverTolerance": worst,
        "problems": len(problems),
        "firstProblems": problems[:12],
        "dispatch": dispatch,
        "seconds": round(time.time() - t0, 2),
        "pass": not problems,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("mutation", "rows", "absorbedRows", "maxSamples",
                                             "worstOverTolerance", "problems", "pass")}))
    for line in problems[:6]:
        print("  " + line)
    return 0 if not problems else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except slab.ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
