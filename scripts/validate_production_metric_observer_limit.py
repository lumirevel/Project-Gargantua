#!/usr/bin/env python3
"""Exercise finite-observer metric limits in the production Metal renderer.

Unlike the scalar geodesic checks, this gate renders the actual shader path and
reads its float raw-g diagnostic.  It checks the exact Kerr a=0 identity at an
inclined and an axial observer, the two-sided a->0 limit on the non-zero-spin
Hamiltonian path, and axial symmetry for a genuinely spinning hole.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    for candidate in (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ):
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        if subprocess.run([candidate, "-c", "import numpy"], capture_output=True).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--height", type=int, default=36)
    parser.add_argument("--quality", choices=("preview", "hq"), default="preview")
    parser.add_argument("--out-dir", default="/private/tmp/bh_production_metric_observer_limit")
    parser.add_argument("--derived-data", default="")
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def run(command: list[str], env: dict[str, str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=str(ROOT), env=env, check=True)


def render_command(
    args: argparse.Namespace,
    case_dir: Path,
    source_model: str,
    metric: str,
    spin: float,
    camera: tuple[float, float, float],
) -> list[str]:
    command = [
        "bash",
        str(RUN_PIPELINE),
        "--source-model",
        source_model,
        "--quality",
        args.quality,
        "--presentation",
        "scientific",
        "--look",
        "linear",
        "--metric",
        metric,
        "--spin",
        f"{spin:.9g}",
        "--camX",
        f"{camera[0]:.12g}",
        "--camY",
        f"{camera[1]:.12g}",
        "--camZ",
        f"{camera[2]:.12g}",
        "--fov",
        "40",
        "--width",
        str(args.width),
        "--height",
        str(args.height),
    ]
    if source_model == "volumetric-visible-disk-v1":
        command += [
            "--collisions-out", str(case_dir / "collisions.bin"),
            "--output", str(case_dir / "preview.png"),
        ]
    else:
        command += [
            "--realism-debug", "raw-g",
            "--linear32-intermediate",
            "--linear32-out", str(case_dir / "raw_g.f32"),
            "--output", str(case_dir / "preview.png"),
        ]
    return command


def read_linear(path: Path, width: int, height: int, quality: str) -> np.ndarray:
    scale = 2 if quality == "hq" else 1
    render_width = width * scale
    render_height = height * scale
    values = np.fromfile(path, dtype="<f4")
    expected = render_width * render_height * 4
    if values.size != expected:
        raise ValueError(f"{path}: got {values.size} float values; expected {expected}")
    return values.reshape(render_height, render_width, 4)


def read_collision_raw_g(path: Path, width: int, height: int, quality: str) -> np.ndarray:
    """Map the 64-byte CollisionInfo ABI to the same diagnostic image shape."""
    scale = 2 if quality == "hq" else 1
    render_width = width * scale
    render_height = height * scale
    dtype = np.dtype(
        {
            "names": ("hit", "g"),
            "formats": ("<u4", "<f4"),
            "offsets": (0, 16),
            "itemsize": 64,
        }
    )
    records = np.fromfile(path, dtype=dtype)
    expected = render_width * render_height
    if records.size != expected:
        raise ValueError(f"{path}: got {records.size} CollisionInfo records; expected {expected}")
    hit = records["hit"].reshape(render_height, render_width) != 0
    g = records["g"].reshape(render_height, render_width)
    image = np.zeros((render_height, render_width, 4), dtype=np.float32)
    image[..., 0] = g
    image[..., 1] = g
    image[..., 2] = g
    image[..., 3] = np.where(hit, 2.0, 0.0)
    return image


def hit_mask(image: np.ndarray) -> np.ndarray:
    # Collision debug output encodes hit records with alpha greater than one.
    return image[..., 3] > 1.0


def comparison(a: np.ndarray, b: np.ndarray) -> dict[str, float | int | None]:
    mask_a = hit_mask(a)
    mask_b = hit_mask(b)
    both = mask_a & mask_b
    union = mask_a | mask_b
    if np.any(both):
        delta = a[..., 0][both] - b[..., 0][both]
        reference = np.maximum(np.abs(a[..., 0][both]), 1.0e-8)
        rmse: float | None = float(np.sqrt(np.mean(delta * delta)))
        relative_rmse: float | None = float(np.sqrt(np.mean((delta / reference) ** 2)))
        max_abs: float | None = float(np.max(np.abs(delta)))
    else:
        rmse = relative_rmse = max_abs = None
    return {
        "a_hits": int(np.count_nonzero(mask_a)),
        "b_hits": int(np.count_nonzero(mask_b)),
        "overlap_hits": int(np.count_nonzero(both)),
        "mask_iou": float(np.count_nonzero(both) / max(np.count_nonzero(union), 1)),
        "mask_disagreement_fraction": float(np.mean(mask_a != mask_b)),
        "raw_g_rmse": rmse,
        "raw_g_relative_rmse": relative_rmse,
        "raw_g_max_abs": max_abs,
    }


def one_pixel_boundary_band(mask: np.ndarray) -> np.ndarray:
    """Return the mask boundary dilated by one pixel without scipy."""
    boundary = np.zeros_like(mask, dtype=bool)
    boundary[1:, :] |= mask[1:, :] != mask[:-1, :]
    boundary[:-1, :] |= mask[:-1, :] != mask[1:, :]
    boundary[:, 1:] |= mask[:, 1:] != mask[:, :-1]
    boundary[:, :-1] |= mask[:, :-1] != mask[:, 1:]
    band = boundary.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            y_src = slice(max(0, -dy), mask.shape[0] - max(0, dy))
            x_src = slice(max(0, -dx), mask.shape[1] - max(0, dx))
            y_dst = slice(max(0, dy), mask.shape[0] - max(0, -dy))
            x_dst = slice(max(0, dx), mask.shape[1] - max(0, -dx))
            band[y_dst, x_dst] |= boundary[y_src, x_src]
    return band


def mask_limit_localization(a: np.ndarray, b: np.ndarray) -> dict[str, int | bool]:
    """Distinguish an O(a) source-edge shift from a bulk chart mismatch."""
    mask_a = hit_mask(a)
    mask_b = hit_mask(b)
    changed = mask_a != mask_b
    allowed = one_pixel_boundary_band(mask_a) | one_pixel_boundary_band(mask_b)
    return {
        "changedPixels": int(np.count_nonzero(changed)),
        "changedPixelsOutsideOnePixelBoundaryBand": int(np.count_nonzero(changed & ~allowed)),
        "allChangesLocalizedToSourceBoundary": bool(np.all(~changed | allowed)),
    }


def axial_symmetry(image: np.ndarray) -> dict[str, dict[str, float | int | None]]:
    variants = {
        "left_right": image[:, ::-1],
        "up_down": image[::-1, :],
        "rotation_180": image[::-1, ::-1],
    }
    return {name: comparison(image, reflected) for name, reflected in variants.items()}


def finite_stats(image: np.ndarray) -> dict[str, float | int | bool]:
    mask = hit_mask(image)
    hit_values = image[..., 0][mask]
    return {
        "hit_count": int(np.count_nonzero(mask)),
        "hit_fraction": float(np.mean(mask)),
        "all_channels_finite": bool(np.all(np.isfinite(image))),
        "raw_g_finite_fraction": float(np.mean(np.isfinite(hit_values))) if hit_values.size else 0.0,
        "raw_g_min": float(np.min(hit_values)) if hit_values.size else math.nan,
        "raw_g_max": float(np.max(hit_values)) if hit_values.size else math.nan,
    }


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    derived_data = args.derived_data or env.get("BH_DERIVED_DATA_PATH") or str(out_dir / "DerivedData")
    env["BH_DERIVED_DATA_PATH"] = derived_data
    env.setdefault("BH_ETA_HISTORY", str(out_dir / "eta_history.json"))
    env.setdefault("BH_PYTHON", sys.executable)

    inclined = (0.0, -18.0, 5.5)
    axial = (0.0, 0.0, 18.0)
    cases = {
        "inclined_schwarzschild": ("static-transfer-reference-v1", "schwarzschild", 0.0, inclined),
        "inclined_kerr_a0": ("static-transfer-reference-v1", "kerr", 0.0, inclined),
        "inclined_kerr_small_positive": ("static-transfer-reference-v1", "kerr", 1.0e-4, inclined),
        "inclined_kerr_small_negative": ("static-transfer-reference-v1", "kerr", -1.0e-4, inclined),
        "inclined_kerr_positive": ("static-transfer-reference-v1", "kerr", 0.6, inclined),
        "inclined_kerr_negative": ("static-transfer-reference-v1", "kerr", -0.6, inclined),
        "inclined_volume_schwarzschild": ("volumetric-visible-disk-v1", "schwarzschild", 0.0, inclined),
        "inclined_volume_kerr_a0": ("volumetric-visible-disk-v1", "kerr", 0.0, inclined),
        "axial_schwarzschild": ("static-transfer-reference-v1", "schwarzschild", 0.0, axial),
        "axial_kerr_a0": ("static-transfer-reference-v1", "kerr", 0.0, axial),
        "axial_kerr_spinning": ("static-transfer-reference-v1", "kerr", 0.6, axial),
    }

    commands: dict[str, list[str]] = {}
    first = True
    for name, (source_model, metric, spin, camera) in cases.items():
        case_dir = out_dir / name
        case_dir.mkdir(parents=True, exist_ok=True)
        command = render_command(args, case_dir, source_model, metric, spin, camera)
        if args.no_build or not first:
            command.append("--no-build")
        commands[name] = command
        run(command, env)
        (case_dir / "command.json").write_text(json.dumps(command, indent=2), encoding="utf-8")
        first = False

    images = {}
    for name, (source_model, _, _, _) in cases.items():
        if source_model == "volumetric-visible-disk-v1":
            images[name] = read_collision_raw_g(
                out_dir / name / "collisions.bin", args.width, args.height, args.quality
            )
        else:
            images[name] = read_linear(
                out_dir / name / "raw_g.f32", args.width, args.height, args.quality
            )
    stats = {name: finite_stats(image) for name, image in images.items()}
    comparisons = {
        "inclined_schwarzschild_vs_kerr_a0": comparison(
            images["inclined_schwarzschild"], images["inclined_kerr_a0"]
        ),
        "axial_schwarzschild_vs_kerr_a0": comparison(
            images["axial_schwarzschild"], images["axial_kerr_a0"]
        ),
        "inclined_volume_schwarzschild_vs_kerr_a0": comparison(
            images["inclined_volume_schwarzschild"], images["inclined_volume_kerr_a0"]
        ),
        "kerr_a0_vs_small_positive": comparison(
            images["inclined_kerr_a0"], images["inclined_kerr_small_positive"]
        ),
        "kerr_a0_vs_small_negative": comparison(
            images["inclined_kerr_a0"], images["inclined_kerr_small_negative"]
        ),
        "small_positive_vs_small_negative": comparison(
            images["inclined_kerr_small_positive"], images["inclined_kerr_small_negative"]
        ),
    }
    small_spin_mask_localization = {
        "positive": mask_limit_localization(
            images["inclined_kerr_a0"], images["inclined_kerr_small_positive"]
        ),
        "negative": mask_limit_localization(
            images["inclined_kerr_a0"], images["inclined_kerr_small_negative"]
        ),
    }
    symmetry = {
        "axial_kerr_a0": axial_symmetry(images["axial_kerr_a0"]),
        "axial_kerr_spinning": axial_symmetry(images["axial_kerr_spinning"]),
    }

    exact_limits = (
        comparisons["inclined_schwarzschild_vs_kerr_a0"],
        comparisons["axial_schwarzschild_vs_kerr_a0"],
    )
    volume_exact_limit = comparisons["inclined_volume_schwarzschild_vs_kerr_a0"]
    small_spin = (
        comparisons["kerr_a0_vs_small_positive"],
        comparisons["kerr_a0_vs_small_negative"],
    )
    symmetry_rows = [row for case in symmetry.values() for row in case.values()]
    signed_spin_rows = (stats["inclined_kerr_positive"], stats["inclined_kerr_negative"])
    gates = {
        "all_renders_have_hits": all(row["hit_fraction"] > 0.01 for row in stats.values()),
        "all_renders_finite": all(
            row["all_channels_finite"] and row["raw_g_finite_fraction"] == 1.0 for row in stats.values()
        ),
        "exact_a0_hit_masks_identical": all(row["mask_disagreement_fraction"] == 0.0 for row in exact_limits),
        "exact_a0_raw_g_agrees": all(
            row["raw_g_relative_rmse"] is not None
            and row["raw_g_relative_rmse"] < 1.0e-5
            and row["raw_g_max_abs"] is not None
            and row["raw_g_max_abs"] < 2.0e-5
            for row in exact_limits
        ),
        "exact_a0_volume_hit_masks_identical": volume_exact_limit["mask_disagreement_fraction"] == 0.0,
        "exact_a0_volume_raw_g_agrees": (
            volume_exact_limit["raw_g_relative_rmse"] is not None
            and volume_exact_limit["raw_g_relative_rmse"] < 1.0e-5
            and volume_exact_limit["raw_g_rmse"] is not None
            and volume_exact_limit["raw_g_rmse"] < 3.0e-6
            and volume_exact_limit["raw_g_max_abs"] is not None
            and volume_exact_limit["raw_g_max_abs"] < 3.0e-5
        ),
        "nonzero_kerr_two_sided_a_to_zero": all(
            row["mask_disagreement_fraction"] <= 1.0e-3
            and row["raw_g_rmse"] is not None
            and row["raw_g_rmse"] < 5.0e-5
            and row["raw_g_max_abs"] is not None
            and row["raw_g_max_abs"] < 5.0e-4
            for row in small_spin
        ) and all(
            row["allChangesLocalizedToSourceBoundary"]
            and row["changedPixelsOutsideOnePixelBoundaryBand"] == 0
            for row in small_spin_mask_localization.values()
        ),
        "substantial_signed_spin_paths_are_finite": all(
            row["hit_fraction"] > 0.01
            and row["all_channels_finite"]
            and row["raw_g_finite_fraction"] == 1.0
            for row in signed_spin_rows
        ),
        "axial_masks_are_symmetric": all(row["mask_disagreement_fraction"] == 0.0 for row in symmetry_rows),
        "axial_raw_g_is_symmetric": all(
            row["raw_g_rmse"] is not None and row["raw_g_rmse"] < 2.0e-5 for row in symmetry_rows
        ),
    }

    report: dict[str, Any] = {
        "phase": "GEO-PROD-1 / OBS-TETRAD-1 production Metal metric-observer limits",
        "passed": all(gates.values()),
        "quality": args.quality,
        "requested_output_size": [args.width, args.height],
        "derived_data": derived_data,
        "cases": stats,
        "comparisons": comparisons,
        "smallSpinMaskLocalization": small_spin_mask_localization,
        "axial_symmetry": symmetry,
        "gates": gates,
        "outputs": {
            name: {
                "linearRawG": (
                    None
                    if source_model == "volumetric-visible-disk-v1"
                    else str(out_dir / name / "raw_g.f32")
                ),
                "collision64": (
                    str(out_dir / name / "collisions.bin")
                    if source_model == "volumetric-visible-disk-v1"
                    else None
                ),
            }
            for name, (source_model, _, _, _) in cases.items()
        },
        "scope": [
            "This executes the production Release Metal renderer rather than a Python reimplementation.",
            "It validates finite static/ZAMO observer limits only; moving-observer worldlines remain a separate gate.",
            "The exact Kerr a=0 implementation intentionally uses the mathematically identical regular Schwarzschild chart.",
            "The a=0 identity is gated on both surface and volumetric transfer so chart selection and momentum representation cannot diverge downstream.",
            "The +/-1e-4 cases exercise the non-zero-spin Kerr Hamiltonian and gate its two-sided a->0 convergence. A finite nonzero spin shifts the ISCO/source edge by O(a), so a sub-per-mille mask change is accepted only when every changed pixel lies inside an independently computed one-pixel source-boundary band; exact a=0 masks remain byte-identical.",
            "The +/-0.6 cases exercise both substantial signed-spin production paths; they are not parity-compared because the signed prograde/retrograde ISCO changes the source support.",
        ],
    }
    report_path = out_dir / "production_metric_observer_limit_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
