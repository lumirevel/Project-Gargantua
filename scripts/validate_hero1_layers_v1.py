#!/usr/bin/env python3
"""HERO-1 layer gates H-L1 and H-L2 (docs/realism/16_hero1_scene_contract_v1.md).

Layer 1 (science) is the NT thin annulus, `thin-disk-visible-reference`.
Layer 2 (film) is `mri-eddy-thin-disk-v1`: the same NT record times a
mean-preserving fluctuation.  The film route is only allowed to differ from
layer 1 by that fluctuation.

H-L1  the film route resolves the same physics configuration as layer 1:
      every key of the render physics metadata must match, except the keys
      that name the fluctuation itself (realism profile, disk time,
      turbulence) and the trace-kernel execution keys, and the limb law must be the admitted
      `bolometric-linear-v1` on both.
H-L2  with sigma = 0 the film route reproduces the layer-1 raw linear32
      radiance: identical terminal maps and max relative difference
      <= 1e-5 on disk-hit pixels (channel floor 1e-6 of the frame maximum).

Control: the same film route without the explicit limb law (the
run_pipeline.sh source-model default) must FAIL H-L1 and H-L2; otherwise
the gates would not detect the defect they exist for.

Usage:
  BH_DERIVED_DATA_PATH=<dd> scripts/validate_hero1_layers_v1.py \
      --repo <checkout> --out-dir /private/tmp/hero1_layers
Renders and the report stay under --out-dir (outside the repository).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

# Canonical HERO-1 scene (contract v1, "The scene").  Layer-1 values only;
# the film look (roll, starfield, glare, tone) is interpreter-side.
SCENE = [
    "--metric", "schwarzschild", "--spin", "0", "--observer-frame", "static",
    "--bh-mass", "1.98847e40",                      # 1e10 Msun; --bh-mass is in kg
    "--mdot-edd", "0.1", "--eta", "0.057190958417936644", "--fcol", "1",
    "--rcp", "150", "--maxSteps", "20000",
    "--camX", "60", "--camZ", "5", "--fov", "30", "--roll", "0",
    "--background", "off",
    "--presentation-mode", "camera-rendered", "--look", "linear",
    "--exposure-mode", "fixed", "--exposure", "1e-12",
]
LIMB = ["--thin-limb-law", "bolometric-linear-v1"]
LAYER1 = ["--source-model", "thin-disk-visible-reference"] + LIMB
FILM_BASE = ["--source-model", "mri-eddy-thin-disk-v1", "--disk-time", "40"]

# Metadata keys allowed to differ: they name the fluctuation layer.
FLUCTUATION_KEYS = {"realismProfile", "diskFlowTime", "diskTurbulence",
                    "diskTurbulenceInner", "diskTurbulenceOuter",
                    # H-L4 layer statement, present only on the film route
                    "thinSourceLayerLedger"}
# Execution-path keys: the NT route traces with the 32-byte lite collision
# kernel, the film route with the 64-byte classic kernel.  They are not
# physics; H-L2 checks that both paths give the same radiance.
EXECUTION_KEYS = {"collisionStride", "metalTraceExecutionKernelName",
                  "rayTerminalAccountingScope"}
REL_TOL = 1.0e-5
CHANNEL_FLOOR = 1.0e-6
TERMINAL_DISK = 2.0


def render(repo: Path, out: Path, name: str, args: list[str], w: int, h: int) -> dict:
    png = out / f"{name}.png"
    hdr = out / f"{name}.hdr.f32"
    cmd = [str(repo / "Blackhole" / "run_pipeline.sh"), "--no-build", *SCENE, *args,
           "--width", str(w), "--height", str(h),
           "--hdr-intermediate", "--hdr-out", str(hdr), "--output", str(png)]
    log = out / f"{name}.log"
    with log.open("w") as f:
        rc = subprocess.run(cmd, cwd=repo, stdout=f, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise SystemExit(f"{name}: render failed (exit {rc}), see {log}")
    meta = json.loads(Path(str(hdr) + ".json").read_text())
    data = np.fromfile(hdr, "<f4").reshape(h, w, 4)
    return {"name": name, "meta": meta, "hdr": data,
            "hdrSha256": hashlib.sha256(hdr.read_bytes()).hexdigest()}


def gate_l1(a: dict, b: dict) -> dict:
    ka, kb = set(a["meta"]), set(b["meta"])
    diffs = sorted(k for k in (ka | kb) - FLUCTUATION_KEYS - EXECUTION_KEYS
                   if a["meta"].get(k) != b["meta"].get(k))
    limb = {a["name"]: a["meta"].get("thinLimbLaw"), b["name"]: b["meta"].get("thinLimbLaw")}
    ok = not diffs and all(v == "bolometric-linear-v1" for v in limb.values())
    return {"pass": ok, "differingKeys": diffs, "thinLimbLaw": limb}


def gate_l2(a: dict, b: dict) -> dict:
    ta, tb = a["hdr"][..., 3], b["hdr"][..., 3]
    terminals_equal = bool(np.array_equal(ta, tb))
    disk = (ta == TERMINAL_DISK) & (tb == TERMINAL_DISK)
    ra, rb = a["hdr"][..., :3][disk], b["hdr"][..., :3][disk]
    if ra.size == 0:
        return {"pass": False, "reason": "no common disk pixels"}
    floor = CHANNEL_FLOOR * float(np.abs(ra).max())
    rel = np.abs(ra - rb) / np.maximum(np.abs(ra), floor)
    max_rel = float(rel.max())
    return {"pass": terminals_equal and max_rel <= REL_TOL,
            "terminalsEqual": terminals_equal, "diskPixels": int(disk.sum()),
            "maxRelative": max_rel, "p99Relative": float(np.percentile(rel, 99)),
            "tolerance": REL_TOL}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("/private/tmp/hero1_layers"))
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    a = ap.parse_args()
    if not os.environ.get("BH_DERIVED_DATA_PATH"):
        raise SystemExit("set BH_DERIVED_DATA_PATH to an isolated build")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    W, H = a.width, a.height
    layer1 = render(a.repo, a.out_dir, "layer1_sigma0", LAYER1, W, H)
    film = render(a.repo, a.out_dir, "film_sigma0",
                  FILM_BASE + ["--disk-turbulence", "0"] + LIMB, W, H)
    control = render(a.repo, a.out_dir, "control_film_default_limb",
                     FILM_BASE + ["--disk-turbulence", "0"], W, H)

    l1, l2 = gate_l1(layer1, film), gate_l2(layer1, film)
    c1, c2 = gate_l1(layer1, control), gate_l2(layer1, control)
    control_detected = (not c1["pass"]) and (not c2["pass"])
    verdict = l1["pass"] and l2["pass"] and control_detected
    report = {
        "schema": "hero1-layer-gates-v1",
        "contract": "docs/realism/16_hero1_scene_contract_v1.md",
        "scene": SCENE, "layer1": LAYER1, "film": FILM_BASE + LIMB,
        "resolution": [W, H],
        "H-L1": l1, "H-L2": l2,
        "control": {"args": "film route without --thin-limb-law (pipeline default)",
                    "H-L1": c1, "H-L2": c2, "detected": control_detected},
        "hdrSha256": {r["name"]: r["hdrSha256"] for r in (layer1, film, control)},
        "verdict": "PASS" if verdict else "FAIL",
    }
    (a.out_dir / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({"verdict": report["verdict"],
                      "H-L1": l1["pass"], "H-L2": l2["pass"],
                      "H-L2 maxRelative": l2.get("maxRelative"),
                      "control detected": control_detected,
                      "control differing keys": c1["differingKeys"]}, indent=1))
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
