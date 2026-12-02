#!/usr/bin/env python3
"""Gate exact/near-axis Schwarzschild thin-surface transfer in production Metal.

The Schwarzschild tracer evolves each ray in its own great-circle plane.  Its
plane azimuth is not the global disk azimuth.  This validator catches an
accidental identification of those two coordinates with a face-on circular
disk, where the photon has zero global ``Lz`` but nonzero ray-plane angular
momentum.

For a static observer at ``r_obs=50M`` and a circular equatorial emitter,

    b = r_obs sin(alpha) / sqrt(1 - 2/r_obs)
    g = sqrt(1 - 3/r_emit) / sqrt(1 - 2/r_obs)
    mu_emit = b sqrt(1 - 3/r_emit) / r_emit.

The script also checks the corresponding static-emitter formula, the
Schwarzschild orbital phase at every recorded equatorial event, exact-axis
symmetry, near-axis continuity, and kinematic independence of hit classes.
It is a scoped L0/L1/L2 gate, not a volume-transfer or Kerr benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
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
COLLISION_DTYPE = np.dtype(
    [
        ("hit", "<u4"),
        ("ct", "<f4"),
        ("temperature", "<f4"),
        ("terminal_status", "<u4"),
        ("v_disk", "<f4", (4,)),
        ("direct_world", "<f4", (4,)),
        ("noise", "<f4"),
        ("emit_r_norm", "<f4"),
        ("emit_phi", "<f4"),
        ("emit_z_norm", "<f4"),
    ]
)
MU_PROJECTION_CEILING = 1.9073486328125e-6


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--derived-data", default="/private/tmp/BlackholeDD_faceon_transfer")
    parser.add_argument("--out-dir", default="/private/tmp/bh_schwarzschild_faceon_transfer")
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def render_command(
    out_dir: Path,
    width: int,
    cam_x_rs: float,
    orbital_boost: float,
    no_build: bool,
) -> list[str]:
    command = [
        "bash",
        str(RUN_PIPELINE),
        "--source-model", "thin-disk-visible-reference",
        "--presentation", "scientific",
        "--quality", "preview",
        "--realism-profile", "physical",
        "--disk-mode", "thin",
        "--disk-model", "flow",
        "--teff-model", "nt",
        "--metric", "schwarzschild",
        "--observer-frame", "static",
        "--width", str(width),
        "--height", str(width),
        "--camX", f"{cam_x_rs:.12g}",
        "--camY", "0",
        "--camZ", "25",
        "--fov", "45",
        "--h", "0.02",
        "--max-steps", "6400",
        "--disk-orbital-boost", f"{orbital_boost:.9g}",
        "--disk-orbital-boost-inner", f"{orbital_boost:.9g}",
        "--disk-orbital-boost-outer", f"{orbital_boost:.9g}",
        "--disk-radial-drift", "0",
        "--disk-radial-drift-inner", "0",
        "--disk-radial-drift-outer", "0",
        "--disk-turbulence", "0",
        "--disk-turbulence-inner", "0",
        "--disk-turbulence-outer", "0",
        "--disk-returning-rad", "0",
        "--disk-precision-texture", "0",
        "--disk-precision-clouds", "off",
        "--disk-cloud-coverage", "0",
        "--disk-cloud-optical-depth", "0",
        "--ray-bundle", "off",
        "--motion-blur-samples", "1",
        "--background", "off",
        "--collisions-out", str(out_dir / "collisions.bin"),
        "--output", str(out_dir / "image.ppm"),
    ]
    if no_build:
        command.append("--no-build")
    return command


def run_case(
    name: str,
    root: Path,
    width: int,
    cam_x_rs: float,
    orbital_boost: float,
    no_build: bool,
    env: dict[str, str],
) -> dict[str, Any]:
    out_dir = root / name
    out_dir.mkdir(parents=True, exist_ok=True)
    command = render_command(out_dir, width, cam_x_rs, orbital_boost, no_build)
    result = subprocess.run(
        command,
        cwd=ROOT,
        env={**env, "BH_ETA_HISTORY": str(out_dir / "eta_history.json")},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (out_dir / "render.log").write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"{name} render failed:\n{result.stdout[-2000:]}")
    collision_path = out_dir / "collisions.bin"
    metadata = json.loads(Path(str(collision_path) + ".json").read_text(encoding="utf-8"))
    records = np.fromfile(collision_path, dtype=COLLISION_DTYPE)
    if records.size != width * width:
        raise RuntimeError(f"{name}: expected {width * width} records, got {records.size}")
    records = records.reshape(width, width)
    hit = records["hit"] == 1
    values, counts = np.unique(records["terminal_status"], return_counts=True)
    return {
        "name": name,
        "command": command,
        "path": collision_path,
        "sha256": sha256(collision_path),
        "metadata": metadata,
        "records": records,
        "hit": hit,
        "terminalCounts": {str(int(k)): int(v) for k, v in zip(values, counts)},
    }


def quantiles(values: np.ndarray) -> dict[str, float]:
    return {
        "max": float(np.max(values)),
        "p99": float(np.quantile(values, 0.99)),
        "median": float(np.median(values)),
    }


def analytic_transfer(case: dict[str, Any], circular: bool, fov_degrees: float) -> dict[str, Any]:
    records = case["records"]
    hit = case["hit"]
    height, width = hit.shape
    iy, ix = np.indices(hit.shape)
    screen_x = ix + 0.5 - 0.5 * width
    screen_y = iy + 0.5 - 0.5 * height
    rho = np.hypot(screen_x, screen_y)
    focal = width / (2.0 * math.tan(math.radians(fov_degrees) / 2.0))
    r_obs_m = 50.0
    w_obs = 1.0 - 2.0 / r_obs_m
    sin_alpha = rho / np.sqrt(rho * rho + focal * focal)
    impact_b = r_obs_m * sin_alpha / math.sqrt(w_obs)
    r_emit_m = 2.0 * records["emit_r_norm"].astype(np.float64)
    if circular:
        emitter_factor = np.sqrt(np.maximum(1.0 - 3.0 / r_emit_m, 0.0))
    else:
        emitter_factor = np.sqrt(np.maximum(1.0 - 2.0 / r_emit_m, 0.0))
    expected_g = emitter_factor / math.sqrt(w_obs)
    expected_mu = impact_b * emitter_factor / r_emit_m
    stored_g = records["v_disk"][..., 0].astype(np.float64)
    stored_mu = -records["direct_world"][..., 3].astype(np.float64) - 1.0
    g_error = np.abs(stored_g[hit] - expected_g[hit])
    mu_error = np.abs(stored_mu[hit] - expected_mu[hit])
    return {
        "impactB": impact_b,
        "rEmitM": r_emit_m,
        "gError": quantiles(g_error),
        "muError": quantiles(mu_error),
        "gMaxAbs": float(np.max(g_error)),
        "muMaxAbs": float(np.max(mu_error)),
    }


def _gauss_integral(
    b: float, u_a: float, u_b: float, nodes: np.ndarray, weights: np.ndarray
) -> float:
    u = 0.5 * (u_b - u_a) * nodes + 0.5 * (u_b + u_a)
    radicand = 1.0 - b * b * u * u + 2.0 * b * b * u * u * u
    if float(np.min(radicand)) <= 0.0:
        return math.nan
    return float(0.5 * (u_b - u_a) * np.sum(weights * b / np.sqrt(radicand)))


def _gauss_to_turning_point(
    b: float, u_a: float, u_turn: float, nodes: np.ndarray, weights: np.ndarray
) -> float:
    # u=u_turn-t^2 removes the square-root singularity at the radial turn.
    extent = math.sqrt(max(u_turn - u_a, 0.0))
    t = 0.5 * extent * (nodes + 1.0)
    u = u_turn - t * t
    radicand = np.maximum(1.0 - b * b * u * u + 2.0 * b * b * u * u * u, 1.0e-30)
    integrand = 2.0 * t * b / np.sqrt(radicand)
    return float(0.5 * extent * np.sum(weights * integrand))


def _odd_half_pi_residual(angle: float) -> tuple[float, int]:
    scale = 0.5 * math.pi
    nearest = max(1, int(round(angle / scale)))
    candidates = [n for n in (nearest - 1, nearest, nearest + 1) if n >= 1 and n % 2 == 1]
    order = min(candidates, key=lambda n: abs(angle - n * scale))
    return abs(angle - order * scale), order


def schwarzschild_event_phase(analytic: dict[str, Any], hit: np.ndarray) -> dict[str, Any]:
    nodes, weights = np.polynomial.legendre.leggauss(128)
    residuals: list[float] = []
    orders: list[int] = []
    branches: list[str] = []
    for b, r_emit in zip(analytic["impactB"][hit], analytic["rEmitM"][hit]):
        u_obs = 1.0 / 50.0
        u_emit = 1.0 / float(r_emit)
        inbound = _gauss_integral(float(b), u_obs, u_emit, nodes, weights)
        candidates: list[tuple[float, int, str]] = []
        if math.isfinite(inbound):
            residual, order = _odd_half_pi_residual(inbound)
            candidates.append((residual, order, "inbound"))

        roots = np.roots([1.0, 0.0, -float(b) ** 2, 2.0 * float(b) ** 2])
        turning = [
            float(root.real)
            for root in roots
            if abs(float(root.imag)) < 1.0e-7 and 2.0 < float(root.real) < 50.0
        ]
        if turning:
            r_turn = max(turning)
            u_turn = 1.0 / r_turn
            if u_emit <= u_turn + 1.0e-10:
                outbound = _gauss_to_turning_point(float(b), u_obs, u_turn, nodes, weights)
                outbound += _gauss_to_turning_point(float(b), u_emit, u_turn, nodes, weights)
                residual, order = _odd_half_pi_residual(outbound)
                candidates.append((residual, order, "outbound"))
        if not candidates:
            residuals.append(math.inf)
            orders.append(0)
            branches.append("invalid")
        else:
            residual, order, branch = min(candidates, key=lambda row: row[0])
            residuals.append(residual)
            orders.append(order)
            branches.append(branch)

    residual_array = np.asarray(residuals, dtype=np.float64)
    labels, label_counts = np.unique(
        np.asarray([f"order{order}_{branch}" for order, branch in zip(orders, branches)]),
        return_counts=True,
    )
    return {
        "phaseResidualRad": quantiles(residual_array),
        "branchOrderCounts": {str(k): int(v) for k, v in zip(labels, label_counts)},
        "allFinite": bool(np.all(np.isfinite(residual_array))),
    }


def compare_kinematics(moving: dict[str, Any], static: dict[str, Any]) -> dict[str, Any]:
    shared_hit = moving["hit"] & static["hit"]
    radius_delta = np.abs(
        moving["records"]["emit_r_norm"][shared_hit]
        - static["records"]["emit_r_norm"][shared_hit]
    )
    return {
        "hitMaskEqual": bool(np.array_equal(moving["hit"], static["hit"])),
        "terminalStatusEqual": bool(
            np.array_equal(
                moving["records"]["terminal_status"],
                static["records"]["terminal_status"],
            )
        ),
        "maxSharedEmissionRadiusDeltaRs": float(np.max(radius_delta)) if radius_delta.size else math.inf,
    }


def main() -> None:
    args = parse_args()
    if args.width < 32:
        raise SystemExit("--width must be >=32")
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["BH_DERIVED_DATA_PATH"] = str(Path(args.derived_data).expanduser().resolve())
    env["BH_PYTHON"] = sys.executable

    specs = (
        ("exact_circular", 0.0, 1.0),
        ("exact_static", 0.0, 0.0),
        ("near_circular", 0.0025, 1.0),
        ("near_static", 0.0025, 0.0),
    )
    cases: dict[str, dict[str, Any]] = {}
    for index, (name, cam_x, boost) in enumerate(specs):
        cases[name] = run_case(
            name,
            out_dir,
            args.width,
            cam_x,
            boost,
            args.no_build or index > 0,
            env,
        )

    exact_circular = cases["exact_circular"]
    exact_static = cases["exact_static"]
    near_circular = cases["near_circular"]
    near_static = cases["near_static"]
    circular_analytic = analytic_transfer(exact_circular, circular=True, fov_degrees=45.0)
    static_analytic = analytic_transfer(exact_static, circular=False, fov_degrees=45.0)
    phase = schwarzschild_event_phase(circular_analytic, exact_circular["hit"])
    exact_kinematics = compare_kinematics(exact_circular, exact_static)
    near_kinematics = compare_kinematics(near_circular, near_static)

    exact_hit = exact_circular["hit"]
    near_hit = near_circular["hit"]
    union = int(np.count_nonzero(exact_hit | near_hit))
    intersection = int(np.count_nonzero(exact_hit & near_hit))
    axis_iou = intersection / max(union, 1)
    rotated_radius = np.rot90(exact_circular["records"]["emit_r_norm"])
    axial_radius_error = np.abs(
        exact_circular["records"]["emit_r_norm"][exact_hit] - rotated_radius[exact_hit]
    )

    case_metrics: dict[str, Any] = {}
    only_physical_terminals = True
    enough_hits = True
    finite_surface = True
    bounded_mu_projection = True
    for name, case in cases.items():
        records = case["records"]
        hit = case["hit"]
        statuses = set(int(v) for v in np.unique(records["terminal_status"]))
        only_physical_terminals &= statuses.issubset({1, 2, 3})
        enough_hits &= 0.45 < float(np.mean(hit)) < 0.90
        mu = -records["direct_world"][..., 3][hit] - 1.0
        mu_correction = records["v_disk"][..., 3][hit].astype(np.float64)
        finite = (
            np.all(np.isfinite(records["v_disk"][..., 0][hit]))
            and np.all(np.isfinite(mu))
            and np.all((mu >= -1.0e-6) & (mu <= 1.00001))
            and np.all(np.isfinite(mu_correction))
        )
        finite_surface &= bool(finite)
        bounded_mu_projection &= bool(
            np.all(mu_correction >= 0.0)
            and np.all(mu_correction <= MU_PROJECTION_CEILING)
        )
        case_metrics[name] = {
            "collisionPath": str(case["path"]),
            "collisionSHA256": case["sha256"],
            "hitCount": int(np.count_nonzero(hit)),
            "hitFraction": float(np.mean(hit)),
            "terminalCounts": case["terminalCounts"],
            "maxAbsEmitZNorm": float(np.max(np.abs(records["emit_z_norm"][hit]))),
            "muRoundoffProjectionCount": int(np.count_nonzero(mu_correction > 0.0)),
            "muRoundoffProjectionMax": float(np.max(mu_correction)),
        }

    gates = {
        "collision_stride_is_64": COLLISION_DTYPE.itemsize == 64,
        "all_cases_have_only_hit_capture_escape": only_physical_terminals,
        "all_cases_have_nontrivial_disk_coverage": enough_hits,
        "all_hit_transfer_fields_are_finite": finite_surface,
        "all_mu_roundoff_projections_are_declared_and_bounded": bounded_mu_projection,
        "exact_hit_and_terminal_classes_ignore_emitter_kinematics": exact_kinematics["hitMaskEqual"]
        and exact_kinematics["terminalStatusEqual"],
        "near_axis_hit_and_terminal_classes_ignore_emitter_kinematics": near_kinematics["hitMaskEqual"]
        and near_kinematics["terminalStatusEqual"],
        "exact_axis_circular_g_matches_analytic": circular_analytic["gMaxAbs"] <= 5.0e-5,
        "exact_axis_circular_mu_matches_analytic": circular_analytic["muMaxAbs"] <= 5.0e-5,
        "exact_axis_static_g_matches_analytic": static_analytic["gMaxAbs"] <= 5.0e-5,
        "exact_axis_static_mu_matches_analytic": static_analytic["muMaxAbs"] <= 5.0e-5,
        "equatorial_event_matches_schwarzschild_orbit_phase": phase["allFinite"]
        and phase["phaseResidualRad"]["max"] <= 1.0e-2
        and phase["phaseResidualRad"]["p99"] <= 2.0e-3,
        "exact_axis_hit_mask_is_fourfold_symmetric": bool(np.array_equal(exact_hit, np.rot90(exact_hit))),
        "exact_axis_emission_radius_is_fourfold_symmetric": float(np.max(axial_radius_error)) <= 1.0e-4,
        "near_axis_limit_is_continuous": axis_iou >= 0.995,
    }
    passed = all(gates.values())
    binary = Path(env["BH_DERIVED_DATA_PATH"]) / "Build/Products/Release/Blackhole"
    report = {
        "benchmark": "SCHW-FACEON-TRANSFER-1",
        "passed": passed,
        "scope": "production Metal exact/near-axis Schwarzschild thin surface only",
        "fullScientificRendererPromotion": False,
        "binary": str(binary),
        "binarySHA256": sha256(binary) if binary.is_file() else None,
        "cases": case_metrics,
        "exactKinematicIndependence": exact_kinematics,
        "nearAxisKinematicIndependence": near_kinematics,
        "circularAnalyticTransfer": {
            key: value for key, value in circular_analytic.items() if key not in {"impactB", "rEmitM"}
        },
        "staticAnalyticTransfer": {
            key: value for key, value in static_analytic.items() if key not in {"impactB", "rEmitM"}
        },
        "schwarzschildEventPhase": phase,
        "exactNearAxisHitIoU": axis_iou,
        "exactAxisMaxRotatedRadiusErrorRs": float(np.max(axial_radius_error)),
        "gates": gates,
        "knownNonScope": [
            "The legacy/phenomenological Schwarzschild volume transfer still needs the same global-frame audit.",
            "Kerr transfer and observer-worldline scheduling are not exercised here.",
            "The odd-half-pi phase gate accepts direct and higher-order equatorial crossings outside the inner hole.",
        ],
    }
    report_path = out_dir / "schwarzschild_faceon_transfer_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(
        json.dumps(
            {
                "benchmark": report["benchmark"],
                "passed": passed,
                "hitCounts": {name: row["hitCount"] for name, row in case_metrics.items()},
                "circularAnalyticMaxAbs": {
                    "g": circular_analytic["gMaxAbs"],
                    "mu": circular_analytic["muMaxAbs"],
                },
                "phaseResidualRad": phase["phaseResidualRad"],
                "exactNearAxisHitIoU": axis_iou,
                "failedGates": [name for name, value in gates.items() if not value],
                "report": str(report_path),
            },
            indent=2,
            sort_keys=True,
        )
    )
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
