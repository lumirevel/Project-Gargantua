#!/usr/bin/env python3
"""Gate the shared M_BH contract and scale-free geodesic image limit."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        shutil.which("python3") or "",
    ]
    current = Path(sys.executable).resolve()
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == current:
            continue
        if subprocess.run(
            [candidate, "-c", "import numpy"],
            capture_output=True,
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
G = 6.67430e-11
C = 299_792_458.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=32)
    parser.add_argument("--height", type=int, default=18)
    parser.add_argument("--out-dir", default="/private/tmp/bh_black_hole_mass_scaling")
    parser.add_argument("--derived-data", default="")
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def render_command(args: argparse.Namespace, mass: float, case_dir: Path) -> list[str]:
    return [
        "bash",
        str(RUN_PIPELINE),
        "--source-model",
        "static-transfer-reference-v1",
        "--quality",
        "preview",
        "--presentation",
        "scientific",
        "--look",
        "linear",
        "--metric",
        "schwarzschild",
        "--spin",
        "0",
        "--bh-mass",
        f"{mass:.12g}",
        "--camX",
        "0",
        "--camY",
        "-18",
        "--camZ",
        "5.5",
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--realism-debug",
        "raw-g",
        "--linear32-intermediate",
        "--linear32-out",
        str(case_dir / "raw_g.f32"),
        "--output",
        str(case_dir / "preview.png"),
    ]


def read_linear(path: Path, width: int, height: int) -> np.ndarray:
    values = np.fromfile(path, dtype="<f4")
    expected = width * height * 4
    if values.size != expected:
        raise ValueError(f"{path}: got {values.size} floats, expected {expected}")
    return values.reshape(height, width, 4)


def compare(reference: np.ndarray, candidate: np.ndarray) -> dict[str, float | int | bool | None]:
    ref_hit = reference[..., 3] > 1.0
    candidate_hit = candidate[..., 3] > 1.0
    overlap = ref_hit & candidate_hit
    delta = reference - candidate
    g_delta = reference[..., 0][overlap] - candidate[..., 0][overlap]
    return {
        "candidate_hits": int(np.count_nonzero(candidate_hit)),
        "mask_disagreement_fraction": float(np.mean(ref_hit != candidate_hit)),
        "all_channels_finite": bool(np.all(np.isfinite(candidate))),
        "rgba_max_abs": float(np.max(np.abs(delta))),
        "rgba_rmse": float(np.sqrt(np.mean(delta * delta))),
        "raw_g_rmse_overlap": float(np.sqrt(np.mean(g_delta * g_delta))) if g_delta.size else None,
        "raw_g_max_abs_overlap": float(np.max(np.abs(g_delta))) if g_delta.size else None,
    }


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    masses = (2.0e31, 1.0e35, 1.0e40)
    reference_mass = 1.0e35

    env = os.environ.copy()
    derived_data = args.derived_data or env.get("BH_DERIVED_DATA_PATH") or str(out_dir / "DerivedData")
    env["BH_DERIVED_DATA_PATH"] = derived_data
    env.setdefault("BH_ETA_HISTORY", str(out_dir / "eta_history.json"))
    env.setdefault("BH_PYTHON", sys.executable)

    commands: dict[str, list[str]] = {}
    first = True
    for mass in masses:
        name = f"mass_{mass:.0e}"
        case_dir = out_dir / name
        case_dir.mkdir(parents=True, exist_ok=True)
        command = render_command(args, mass, case_dir)
        if args.no_build or not first:
            command.append("--no-build")
        print("+", " ".join(command), flush=True)
        subprocess.run(command, cwd=str(ROOT), env=env, check=True)
        commands[name] = command
        first = False

    images = {
        mass: read_linear(out_dir / f"mass_{mass:.0e}" / "raw_g.f32", args.width, args.height)
        for mass in masses
    }
    comparisons = {
        f"mass_{mass:.0e}": compare(images[reference_mass], image)
        for mass, image in images.items()
    }
    scales = {
        f"mass_{mass:.0e}": {
            "mass_kg": mass,
            "r_g_m": G * mass / (C * C),
            "r_s_m": 2.0 * G * mass / (C * C),
            "t_g_s": G * mass / (C**3),
        }
        for mass in masses
    }

    params_source = (ROOT / "Blackhole/Sources/Params/ParamsBuilder.swift").read_text(encoding="utf-8")
    metric_source = (ROOT / "Blackhole/Metal/gr_math.metal").read_text(encoding="utf-8")
    runtime_source = (ROOT / "Blackhole/Sources/Params/ParamsBuilderRuntime.swift").read_text(encoding="utf-8")
    non_reference = [row for name, row in comparisons.items() if name != "mass_1e+35"]
    gates = {
        "one_authoritative_mass_in_builder": "let M: Double = visibleBhMassArg" in params_source,
        # The canonical state and affine step are dimensionless in M.  The
        # position bridge alone converts t/M to seconds with t_g=r_s/(2c),
        # so changing M cannot alter the dimensionless ray path.
        "schwarzschild_step_uses_t_g": all(
            token in metric_source for token in (
                "coordinates are in geometrized M=GM/c^2 units",
                "float massLen = 0.5 * P.rs",
                "massLen / max(P.c, 1.0e-12)",
            )
        ),
        "h_is_documented_as_geometrized": "--h is a dimensionless affine step" in metric_source
        and "--h is Delta lambda / M" in runtime_source,
        "all_mass_renders_have_same_hit_mask": all(row["mask_disagreement_fraction"] == 0.0 for row in non_reference),
        "all_mass_renders_are_finite": all(row["all_channels_finite"] for row in comparisons.values()),
        "dimensionless_raw_g_is_scale_invariant": all(
            row["raw_g_rmse_overlap"] is not None
            and row["raw_g_rmse_overlap"] < 1.0e-6
            and row["raw_g_max_abs_overlap"] is not None
            and row["raw_g_max_abs_overlap"] < 1.0e-5
            for row in non_reference
        ),
    }
    report: dict[str, Any] = {
        "phase": "UNIT-MASS-1 authoritative black-hole mass and geometrized step scaling",
        "passed": all(gates.values()),
        "reference_mass_kg": reference_mass,
        "mass_scales": scales,
        "comparisons": comparisons,
        "gates": gates,
        "derived_data": derived_data,
        "scope": [
            "The camera and disk radii are held fixed in r_s units while M_BH spans stellar to supermassive scales.",
            "A scale-free static geodesic/raw-g image must therefore be invariant; dimensional time and length metadata scale with M_BH.",
            "This does not validate an absolute disk spectrum, whose temperature and luminosity also depend on Mdot and distance.",
        ],
    }
    report_path = out_dir / "black_hole_mass_scaling_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
