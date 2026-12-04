#!/usr/bin/env python3
"""Validate OBS-TETRAD-1 in the production Swift/Metal renderer.

This gate is deliberately different from the Stage-0 scalar reference.  It
launches the Release renderer, asks the actual Metal trace kernel to expose
its initialized ray state through the stable 64-byte CollisionInfo debug ABI,
and compares every pixel with the independent binary64 formulas in
``validate_observer_scalar_reference.py``.

Covered production modes are the backwards-compatible legacy adapters,
explicit Schwarzschild-static and Kerr static/ZAMO frames, signed circular
equatorial observers, an exterior ZAMO inside the Kerr ergoregion whose local
sky contains both signs of q_t, and custom radial/polar/azimuthal local boosts.
Invalid observer domains must terminate on the host before a Metal dispatch.

This is a single-observation-event/tetrad validator.  It makes no claim about
worldline integration, proper-time sampling, or Fermi-Walker transport.  One
additional fixed-resolution ergoregion surface trace is a scoped fail-closed
terminal regression; it is not a long-trajectory or external-code promotion.
"""

from __future__ import annotations

from metal_trace_source import trace_source_files

import argparse
import hashlib
import json
import math
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DERIVED_DATA = Path("/private/tmp/BlackholeDD_obs_tetrad_1")
DEFAULT_OUT_DIR = Path("/private/tmp/bh_production_observer_tetrad")
COLLISION = struct.Struct("<IffI4f4f4f")
SOLAR_MASS_KG = 1.98847e30
G_SI = 6.67430e-11
C_SI = 299_792_458.0

# Reuse the independent binary64 definitions rather than copying production
# formulas into this production integration gate.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_observer_scalar_reference as scalar  # noqa: E402


TOLERANCES: dict[str, float] = {
    "metadata_event_abs": 3.0e-6,
    "metadata_frame_abs": 4.0e-6,
    "metadata_scale_relative": 2.0e-6,
    "packed_u_norm_abs": 6.0e-6,
    "packed_tetrad_gram_abs": 8.0e-6,
    "packed_handedness_abs": 8.0e-6,
    "ray_scalar_abs": 6.0e-5,
    "ray_scalar_relative": 8.0e-5,
    "ray_direction_abs": 5.0e-5,
    "analytic_null_abs": 2.0e-12,
}


@dataclass(frozen=True)
class Case:
    name: str
    metric: str
    spin: float
    camera: tuple[float, float, float]
    observer: str
    boost_base: str | None = None
    beta: tuple[float, float, float] = (0.0, 0.0, 0.0)  # (r, theta, phi)
    mass_kg: float = 1.0e35
    disk_mode: str = "thin"


CASES = (
    Case("schwarzschild_legacy", "schwarzschild", 0.0, (10.0, 0.0, 3.0), "legacy"),
    Case("schwarzschild_static", "schwarzschild", 0.0, (10.0, 0.0, 3.0), "static"),
    Case(
        "schwarzschild_smbh_scale_1e40kg",
        "schwarzschild",
        0.0,
        (10.0, 0.0, 3.0),
        "static",
        mass_kg=1.0e40,
    ),
    Case(
        "schwarzschild_custom_boost",
        "schwarzschild",
        0.0,
        (10.0, 0.0, 3.0),
        "custom-boost",
        "static",
        (0.25, -0.12, 0.18),
    ),
    Case("kerr_legacy", "kerr", 0.9, (10.0, 0.0, 3.0), "legacy"),
    Case("kerr_zamo", "kerr", 0.9, (10.0, 0.0, 3.0), "zamo"),
    # r=1.49734 M is outside r_+=1.43589 M and inside the local stationary
    # limit.  The 58-degree 7x5 screen contains 10 q_t<0 and 25 q_t>0 rays in
    # the independent binary64 oracle.  Finite thickness avoids conflating the
    # observer launch test with the separate exactly-coplanar thin-disk limit.
    Case(
        "kerr_ergoregion_zamo_signed_qt", "kerr", 0.9,
        (0.747, 0.0, 0.05), "zamo", disk_mode="thick",
    ),
    Case("kerr_static", "kerr", 0.9, (10.0, 0.0, 3.0), "static"),
    Case(
        "kerr_custom_boost",
        "kerr",
        0.9,
        (10.0, 0.0, 3.0),
        "custom-boost",
        "zamo",
        (0.25, -0.12, 0.18),
    ),
    # Circular BL observers must be equatorial.  Keep their successful tetrad
    # fixtures outside the balanced preset's emitting annulus (r_cp=9 r_s), so
    # they do not conflict with the separate, intentional zero-thickness
    # observer-on-annulus rejection exercised below.
    Case(
        "kerr_circular_prograde", "kerr", 0.9, (12.0, 0.0, 0.0),
        "circular-prograde", disk_mode="thick",
    ),
    Case(
        "kerr_circular_retrograde", "kerr", 0.9, (12.0, 0.0, 0.0),
        "circular-retrograde", disk_mode="thick",
    ),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=7)
    parser.add_argument("--height", type=int, default=5)
    parser.add_argument("--fov", type=float, default=58.0)
    parser.add_argument("--roll", type=float, default=-18.0)
    parser.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED_DATA)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--quiet-renderer", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run(
    command: list[str],
    *,
    check: bool = True,
    quiet: bool = False,
) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    if not quiet or completed.returncode != 0:
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"command failed with exit {completed.returncode}: {' '.join(command)}"
        )
    return completed


def ensure_binary(args: argparse.Namespace) -> tuple[Path, list[list[str]]]:
    commands: list[list[str]] = []
    if args.binary is not None:
        binary = args.binary.resolve()
    else:
        binary = (
            args.derived_data
            / "Build"
            / "Products"
            / "Release"
            / "Blackhole"
        )
    if not args.no_build:
        command = [
            "xcodebuild",
            "-project",
            "Blackhole.xcodeproj",
            "-scheme",
            "Blackhole",
            "-configuration",
            "Release",
            "-derivedDataPath",
            str(args.derived_data),
            "build",
            "CODE_SIGNING_ALLOWED=NO",
        ]
        commands.append(command)
        run(command, quiet=args.quiet_renderer)
    if not binary.is_file():
        raise FileNotFoundError(f"Release renderer not found: {binary}")
    return binary, commands


def normalize3(v: Sequence[float]) -> tuple[float, float, float]:
    n = math.sqrt(math.fsum(x * x for x in v))
    if not n > 0.0:
        raise ValueError("cannot normalize a zero vector")
    return tuple(x / n for x in v)  # type: ignore[return-value]


def cross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def add4(*vectors: Sequence[float]) -> tuple[float, float, float, float]:
    return tuple(math.fsum(v[i] for v in vectors) for i in range(4))  # type: ignore[return-value]


def scale4(v: Sequence[float], factor: float) -> tuple[float, float, float, float]:
    return tuple(factor * x for x in v)  # type: ignore[return-value]


def camera_axes(
    camera: Sequence[float], roll_deg: float
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    back = normalize3(camera)
    vup = (0.0, 1.0, 0.0) if abs(back[2]) > 0.999 else (0.0, 0.0, 1.0)
    right0 = normalize3(cross(vup, back))
    up0 = normalize3(cross(back, right0))
    roll = math.radians(roll_deg)
    right = normalize3(tuple(math.cos(roll) * right0[i] + math.sin(roll) * up0[i] for i in range(3)))
    up = normalize3(cross(back, right))
    return right, up, back


def boost_tetrad(
    tetrad: Sequence[Sequence[float]],
    beta_camera: Sequence[float],
) -> tuple[tuple[float, float, float, float], ...]:
    u = tuple(tetrad[0])
    axes = [tuple(axis) for axis in tetrad[1:4]]
    beta2 = math.fsum(x * x for x in beta_camera)
    if beta2 == 0.0:
        return (u, axes[0], axes[1], axes[2])
    if not beta2 < 1.0:
        raise ValueError("superluminal reference boost")
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    spatial = add4(*(scale4(axes[i], beta_camera[i]) for i in range(3)))
    boosted_u = scale4(add4(u, spatial), gamma)
    coefficient = (gamma - 1.0) / beta2
    boosted_axes = [
        add4(
            axes[i],
            scale4(spatial, coefficient * beta_camera[i]),
            scale4(u, gamma * beta_camera[i]),
        )
        for i in range(3)
    ]
    return (boosted_u, boosted_axes[0], boosted_axes[1], boosted_axes[2])


def expected_frame(
    case: Case, roll_deg: float
) -> tuple[Any, tuple[float, float, float, float], tuple[tuple[float, float, float, float], ...], str, int]:
    radius_rs = math.sqrt(math.fsum(x * x for x in case.camera))
    r_m = 2.0 * radius_rs
    theta = math.acos(max(-1.0, min(1.0, case.camera[2] / radius_rs)))
    metric = scalar.kerr_bl_metric(case.spin, r_m, theta)

    if case.observer == "legacy":
        resolved = "static" if case.metric != "kerr" or case.spin == 0.0 else "zamo"
    else:
        resolved = case.observer
    mode_ids = {
        "static": 1,
        "zamo": 2,
        "circular-prograde": 3,
        "circular-retrograde": 4,
        "custom-boost": 5,
    }

    if resolved == "static":
        observer = scalar.static_observer(metric)
    elif resolved == "zamo":
        observer = scalar.zamo_observer(metric)
    elif resolved in {"circular-prograde", "circular-retrograde"}:
        orbit = resolved.removeprefix("circular-")
        metric, observer = scalar.circular_observer(case.spin, r_m, orbit)
    elif resolved == "custom-boost":
        base = case.boost_base or ("static" if case.metric != "kerr" else "zamo")
        observer = scalar.static_observer(metric) if base == "static" else scalar.zamo_observer(metric)
    else:
        raise AssertionError(resolved)

    tetrad = tuple(tuple(axis) for axis in scalar.camera_tetrad(metric, observer))
    if resolved == "custom-boost":
        beta_r, beta_theta, beta_phi = case.beta
        # Production CLI components are (e_r,e_theta,e_phi), while the
        # canonical camera axes are (e_phi,-e_theta,e_r).
        tetrad = boost_tetrad(tetrad, (beta_phi, -beta_theta, beta_r))

    u, right, up, back = tetrad
    roll = math.radians(roll_deg)
    rolled_right = add4(scale4(right, math.cos(roll)), scale4(up, math.sin(roll)))
    rolled_up = add4(scale4(right, -math.sin(roll)), scale4(up, math.cos(roll)))
    tetrad = (u, rolled_right, rolled_up, back)
    return metric, u, tetrad, resolved, mode_ids[resolved]


def ray_direction(
    gx: int,
    gy: int,
    width: int,
    height: int,
    fov_deg: float,
    axes: Sequence[Sequence[float]],
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    x = (gx + 0.5) - width * 0.5
    y = (gy + 0.5) - height * 0.5
    d = width / (2.0 * math.tan(math.radians(fov_deg) * 0.5))
    n_local = normalize3((x, y, -d))
    right, up, back = axes
    world = normalize3(
        tuple(x * right[i] + y * up[i] - d * back[i] for i in range(3))
    )
    return n_local, world


def ray_reference(
    case: Case,
    metric: Any,
    u: Sequence[float],
    tetrad: Sequence[Sequence[float]],
    n_local: Sequence[float],
    input_world: Sequence[float],
    world_axes: Sequence[Sequence[float]],
) -> dict[str, Any]:
    q = add4(
        scale4(u, -1.0),
        scale4(tetrad[1], n_local[0]),
        scale4(tetrad[2], n_local[1]),
        scale4(tetrad[3], n_local[2]),
    )
    q_dot_u = scalar.dot(metric.g, q, u)
    q_null = scalar.dot(metric.g, q, q)

    if case.metric == "schwarzschild":
        w = 1.0 - 2.0 / metric.r
        q_hat_t = math.sqrt(w) * q[0]
        energy = q_dot_u / (-q_hat_t)
        spatial_static = (
            q[1] / math.sqrt(w),
            metric.r * q[2],
            metric.r * math.sin(metric.theta) * q[3],
        )
        st, ct = math.sin(metric.theta), math.cos(metric.theta)
        phi = math.atan2(case.camera[1], case.camera[0])
        sp, cp = math.sin(phi), math.cos(phi)
        e_r = (st * cp, st * sp, ct)
        e_theta = (ct * cp, ct * sp, -st)
        e_phi = (-sp, cp, 0.0)
        physical_world = normalize3(
            tuple(
                spatial_static[0] * e_r[i]
                + spatial_static[1] * e_theta[i]
                + spatial_static[2] * e_phi[i]
                for i in range(3)
            )
        )
        physical_local = normalize3(
            tuple(sum(physical_world[j] * world_axes[i][j] for j in range(3)) for i in range(3))
        )
        return {
            "ct": energy,
            "ratio": energy,
            "v": (0.0, 0.0, 0.0, 1.0),
            "direct": physical_world,
            "local": physical_local,
            "qDotU": q_dot_u,
            "qNull": q_null,
        }

    q_cov = scalar.covariant(metric.g, q)
    # Production Kerr Phase 2 uses the complete-local-sky affine chart
    # q_hat=q/(q.u_obs). q_t remains signed and is never used as a divisor.
    observer_scale = q_dot_u
    q_t = q_cov[0] / observer_scale
    q_phi = q_cov[3] / observer_scale
    p_r = q_cov[1] / observer_scale
    p_theta = q_cov[2] / observer_scale
    q_dot_zamo = (q_cov[0] + metric.omega * q_cov[3]) / metric.alpha
    return {
        "ct": 1.0,
        "ratio": observer_scale / q_dot_zamo,
        "v": (q_phi, p_r, p_theta, 2.0),
        "direct": tuple(input_world),
        "directW": q_t,
        "local": tuple(n_local),
        "qDotU": q_dot_u,
        "qNull": q_null,
    }


def renderer_command(
    binary: Path,
    case: Case,
    output: Path,
    args: argparse.Namespace,
) -> list[str]:
    command = [
        str(binary),
        "--width", str(args.width),
        "--height", str(args.height),
        "--preset", "balanced",
        "--disk-mode", case.disk_mode,
        "--metric", case.metric,
        "--spin", f"{case.spin:.17g}",
        "--camX", f"{case.camera[0]:.17g}",
        "--camY", f"{case.camera[1]:.17g}",
        "--camZ", f"{case.camera[2]:.17g}",
        "--fov", f"{args.fov:.17g}",
        "--roll", f"{args.roll:.17g}",
        "--observer-frame", case.observer,
        "--bh-mass", f"{case.mass_kg:.17g}",
        "--observer-ray-diagnostics",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--debug",
        "--output", str(output),
        "--maxSteps", "10",
        "--h", "0.01" if case.metric == "kerr" else "0.04",
    ]
    if case.boost_base is not None:
        command += ["--observer-boost-base", case.boost_base]
    if case.observer == "custom-boost":
        command += [
            "--observer-beta-r", f"{case.beta[0]:.17g}",
            "--observer-beta-theta", f"{case.beta[1]:.17g}",
            "--observer-beta-phi", f"{case.beta[2]:.17g}",
        ]
    return command


def read_records(path: Path, expected: int) -> list[dict[str, Any]]:
    payload = path.read_bytes()
    if len(payload) != expected * COLLISION.size:
        raise ValueError(
            f"{path}: {len(payload)} bytes != {expected} * {COLLISION.size}"
        )
    rows: list[dict[str, Any]] = []
    for fields in COLLISION.iter_unpack(payload):
        rows.append(
            {
                "hit": fields[0],
                "ct": fields[1],
                "ratio": fields[2],
                "terminal": fields[3],
                "v": fields[4:8],
                "direct": fields[8:12],
                "extra": fields[12:16],
            }
        )
    return rows


def max_abs_delta(a: Sequence[float], b: Sequence[float]) -> float:
    return max((abs(x - y) for x, y in zip(a, b)), default=0.0)


def rel_error(actual: float, expected: float) -> float:
    return abs(actual - expected) / max(abs(expected), 1.0e-12)


def validate_case(
    case: Case,
    records: Sequence[dict[str, Any]],
    metadata: dict[str, Any],
    args: argparse.Namespace,
) -> dict[str, Any]:
    metric, u, tetrad, resolved, mode_id = expected_frame(case, args.roll)
    world_axes = camera_axes(case.camera, args.roll)
    expected_event = (
        0.0,
        metric.r,
        metric.theta,
        math.atan2(case.camera[1], case.camera[0]),
    )
    metadata_event_error = max_abs_delta(metadata["observerEventBL"], expected_event)
    metadata_u_error = max_abs_delta(metadata["observerFourVelocityBL"], u)
    metadata_right_error = max_abs_delta(metadata["observerTetradRightBL"], tetrad[1])
    metadata_up_error = max_abs_delta(metadata["observerTetradUpBL"], tetrad[2])
    metadata_back_error = max_abs_delta(metadata["observerTetradBackBL"], tetrad[3])

    packed_tetrad = (
        tuple(metadata["observerFourVelocityBL"]),
        tuple(metadata["observerTetradRightBL"]),
        tuple(metadata["observerTetradUpBL"]),
        tuple(metadata["observerTetradBackBL"]),
    )
    packed_gram = scalar.gram_matrix(metric.g, packed_tetrad)
    packed_gram_error = scalar.gram_error(packed_gram)
    packed_u_norm = abs(scalar.dot(metric.g, packed_tetrad[0], packed_tetrad[0]) + 1.0)
    packed_handedness_error = abs(scalar.tetrad_orientation(metric.g, packed_tetrad) - 1.0)
    mass_kg = float(metadata["visibleBhMass"])
    expected_scales = (
        mass_kg / SOLAR_MASS_KG,
        case.spin if case.metric == "kerr" and case.spin != 0.0 else 0.0,
        G_SI * mass_kg / (C_SI * C_SI),
        G_SI * mass_kg / (C_SI * C_SI * C_SI),
    )
    packed_scales = (
        float(metadata["observerMassSolar"]),
        float(metadata["observerSpinScale"]),
        float(metadata["observerRgMeters"]),
        float(metadata["observerTgSeconds"]),
    )
    scale_relative_errors = tuple(
        abs(actual - expected) / max(abs(expected), 1.0)
        for actual, expected in zip(packed_scales, expected_scales)
    )
    scales_finite = all(math.isfinite(value) for value in packed_scales)

    maxima = {
        "ct_abs": 0.0,
        "ct_relative": 0.0,
        "ratio_abs": 0.0,
        "ratio_relative": 0.0,
        "constants_abs": 0.0,
        "constants_combined_tolerance_ratio": 0.0,
        "direct_abs": 0.0,
        "local_abs": 0.0,
        "analytic_q_dot_u_abs_from_one": 0.0,
        "analytic_q_null_abs": 0.0,
    }
    schema_ok = True
    killing_energy_sign_counts = {
        "actualNegative": 0,
        "actualZero": 0,
        "actualPositive": 0,
        "expectedNegative": 0,
        "expectedZero": 0,
        "expectedPositive": 0,
    }
    center: dict[str, Any] | None = None
    for gy in range(args.height):
        for gx in range(args.width):
            index = gy * args.width + gx
            actual = records[index]
            n_local, input_world = ray_direction(
                gx, gy, args.width, args.height, args.fov, world_axes
            )
            expected = ray_reference(
                case, metric, u, tetrad, n_local, input_world, world_axes
            )
            expected_schema = 1.0 if case.metric == "schwarzschild" else 2.0
            expected_direct_w = 0.0 if case.metric == "schwarzschild" else expected["directW"]
            if case.metric == "kerr":
                actual_sign = "Negative" if actual["direct"][3] < 0.0 else (
                    "Positive" if actual["direct"][3] > 0.0 else "Zero"
                )
                expected_sign = "Negative" if expected_direct_w < 0.0 else (
                    "Positive" if expected_direct_w > 0.0 else "Zero"
                )
                killing_energy_sign_counts[f"actual{actual_sign}"] += 1
                killing_energy_sign_counts[f"expected{expected_sign}"] += 1
            schema_ok &= (
                actual["hit"] == 0
                and actual["terminal"] == 0
                and abs(actual["v"][3] - expected_schema) <= 1.0e-6
                and abs(actual["direct"][3] - expected_direct_w) <= TOLERANCES["ray_scalar_abs"]
                and abs(actual["extra"][3] - mode_id) <= 1.0e-6
            )
            maxima["ct_abs"] = max(maxima["ct_abs"], abs(actual["ct"] - expected["ct"]))
            maxima["ct_relative"] = max(maxima["ct_relative"], rel_error(actual["ct"], expected["ct"]))
            maxima["ratio_abs"] = max(maxima["ratio_abs"], abs(actual["ratio"] - expected["ratio"]))
            maxima["ratio_relative"] = max(maxima["ratio_relative"], rel_error(actual["ratio"], expected["ratio"]))
            maxima["constants_abs"] = max(
                maxima["constants_abs"], max_abs_delta(actual["v"], expected["v"])
            )
            maxima["constants_combined_tolerance_ratio"] = max(
                maxima["constants_combined_tolerance_ratio"],
                max(
                    abs(a - e) / (
                        TOLERANCES["ray_scalar_abs"]
                        + TOLERANCES["ray_scalar_relative"] * abs(e)
                    )
                    for a, e in zip(actual["v"], expected["v"])
                ),
            )
            maxima["direct_abs"] = max(
                maxima["direct_abs"], max_abs_delta(actual["direct"][:3], expected["direct"])
            )
            maxima["local_abs"] = max(
                maxima["local_abs"], max_abs_delta(actual["extra"][:3], expected["local"])
            )
            maxima["analytic_q_dot_u_abs_from_one"] = max(
                maxima["analytic_q_dot_u_abs_from_one"], abs(expected["qDotU"] - 1.0)
            )
            maxima["analytic_q_null_abs"] = max(
                maxima["analytic_q_null_abs"], abs(expected["qNull"])
            )
            if gx == args.width // 2 and gy == args.height // 2:
                center = {
                    "actual": actual,
                    "expected": expected,
                    "screenNLOS": n_local,
                }

    metadata_ok = (
        metadata["observerFrameResolved"] == resolved
        and metadata["observerFrameRequested"] == case.observer
        and metadata["observerABI"].startswith("ObserverStateV1/128-byte/buffer4")
        and "scales=(M_sun,chi,rg_m,tg_s)" in metadata["observerABI"]
        and metadata.get("rayCanonicalNormalization") == (
            "observer-frequency-q/(q.u_obs)-v2"
            if case.metric == "kerr" else "schwarzschild-static-compatible-v1"
        )
        and metadata.get("observerRayDiagnosticEncoding") == (
            "CollisionInfo-v_disk=(q_phi,q_r,q_theta,schema=2),direct_world.w=q_t"
            if case.metric == "kerr"
            else "CollisionInfo-v_disk=(legacy-angular,q_r,q_theta,schema=1)"
        )
        and metadata_event_error <= TOLERANCES["metadata_event_abs"]
        and max(
            metadata_u_error,
            metadata_right_error,
            metadata_up_error,
            metadata_back_error,
        ) <= TOLERANCES["metadata_frame_abs"]
        and packed_u_norm <= TOLERANCES["packed_u_norm_abs"]
        and packed_gram_error <= TOLERANCES["packed_tetrad_gram_abs"]
        and packed_handedness_error <= TOLERANCES["packed_handedness_abs"]
        and scales_finite
        and max(scale_relative_errors) <= TOLERANCES["metadata_scale_relative"]
    )
    rays_ok = (
        schema_ok
        and maxima["ct_abs"] <= TOLERANCES["ray_scalar_abs"]
        and maxima["ct_relative"] <= TOLERANCES["ray_scalar_relative"]
        and maxima["ratio_abs"] <= TOLERANCES["ray_scalar_abs"]
        and maxima["ratio_relative"] <= TOLERANCES["ray_scalar_relative"]
        and maxima["constants_combined_tolerance_ratio"] <= 1.0
        and maxima["direct_abs"] <= TOLERANCES["ray_direction_abs"]
        and maxima["local_abs"] <= TOLERANCES["ray_direction_abs"]
        and maxima["analytic_q_null_abs"] <= TOLERANCES["analytic_null_abs"]
    )
    return {
        "passed": metadata_ok and rays_ok,
        "resolvedMode": resolved,
        "modeID": mode_id,
        "diagnosticDiskMode": case.disk_mode,
        "metadata": {
            "passed": metadata_ok,
            "eventMaxAbsError": metadata_event_error,
            "uMaxAbsError": metadata_u_error,
            "rightMaxAbsError": metadata_right_error,
            "upMaxAbsError": metadata_up_error,
            "backMaxAbsError": metadata_back_error,
            "packedUNormAbs": packed_u_norm,
            "packedGramMaxAbs": packed_gram_error,
            "packedHandednessAbsFromOne": packed_handedness_error,
            "hostReportedUNormResidual": metadata["observerUNormResidual"],
            "hostReportedHandedness": metadata["observerHandedness"],
            "packedScales": packed_scales,
            "expectedScales": expected_scales,
            "scaleRelativeErrors": scale_relative_errors,
            "scalesFinite": scales_finite,
        },
        "rays": {
            "passed": rays_ok,
            "count": len(records),
            "diagnosticSchemaValid": schema_ok,
            "killingEnergySignCounts": killing_energy_sign_counts,
            "maxima": maxima,
            "center": center,
        },
    }


def rejection_commands(binary: Path, out_dir: Path) -> dict[str, list[str]]:
    common = [
        str(binary), "--width", "3", "--height", "3", "--metric", "kerr",
        "--spin", "0.9", "--observer-ray-diagnostics", "--debug", "--maxSteps", "10",
    ]
    return {
        "static_inside_stationary_limit": common + [
            "--camX", "0.85", "--camY", "0", "--camZ", "0",
            "--observer-frame", "static", "--output", str(out_dir / "reject_static.bin"),
        ],
        "circular_off_equator": common + [
            "--camX", "6", "--camY", "0", "--camZ", "1",
            "--observer-frame", "circular-prograde", "--output", str(out_dir / "reject_circular.bin"),
        ],
        "superluminal_custom_boost": common + [
            "--camX", "10", "--camY", "0", "--camZ", "3",
            "--observer-frame", "custom-boost", "--observer-beta-r", "1",
            "--output", str(out_dir / "reject_beta.bin"),
        ],
        "boost_options_without_custom_mode": common + [
            "--camX", "10", "--camY", "0", "--camZ", "3",
            "--observer-frame", "zamo", "--observer-beta-theta", "0.1",
            "--output", str(out_dir / "reject_unused_beta.bin"),
        ],
        "zero_thickness_observer_on_annulus_camz0": common + [
            "--preset", "balanced",
            "--camX", "6", "--camY", "0", "--camZ", "0",
            "--observer-frame", "circular-prograde",
            "--output", str(out_dir / "reject_coplanar_observer.bin"),
        ],
    }


def physical_surface_smoke_commands(binary: Path, out_dir: Path) -> dict[str, list[str]]:
    commands: dict[str, list[str]] = {}
    for name, metric, spin, base in (
        ("schwarzschild_custom_surface", "schwarzschild", "0", "static"),
        ("kerr_custom_surface", "kerr", "0.9", "zamo"),
    ):
        output = out_dir / f"{name}.bin"
        commands[name] = [
            str(binary),
            "--width", "32", "--height", "18", "--preset", "balanced",
            "--metric", metric, "--spin", spin,
            "--camX", "10", "--camY", "0", "--camZ", "3",
            "--observer-frame", "custom-boost",
            "--observer-boost-base", base,
            "--observer-beta-r", "0.25",
            "--observer-beta-theta", "-0.12",
            "--observer-beta-phi", "0.18",
            "--presentation-mode", "scientific", "--look", "linear",
            "--debug", "--output", str(output), "--maxSteps", "1600",
        ]
    return commands


def ergoregion_surface_trace_command(binary: Path, out_dir: Path) -> list[str]:
    """Trace the signed-q_t launch beyond initialization without GRMHD RT."""
    return [
        str(binary),
        "--width", "32", "--height", "18", "--preset", "balanced",
        "--disk-mode", "thick", "--metric", "kerr", "--spin", "0.9",
        "--camX", "0.747", "--camY", "0", "--camZ", "0.05",
        "--fov", "58", "--roll", "-18", "--observer-frame", "zamo",
        "--presentation-mode", "scientific", "--look", "linear",
        "--debug", "--output", str(out_dir / "kerr_ergoregion_surface_trace.bin"),
        "--maxSteps", "6400", "--h", "0.01", "--kerr-tol", "1e-5",
    ]


def main() -> None:
    args = parse_args()
    if args.width < 3 or args.height < 3:
        raise SystemExit("width and height must both be at least 3")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    binary, commands = ensure_binary(args)

    abi_command = [str(binary), "--validate-packed-abi"]
    commands.append(abi_command)
    abi = run(abi_command, quiet=args.quiet_renderer)
    abi_ok = abi.returncode == 0 and "PackedParams ABI validation passed" in abi.stdout

    results: dict[str, Any] = {}
    outputs: dict[str, Any] = {}
    raw_payloads: dict[str, bytes] = {}
    for case in CASES:
        case_dir = args.out_dir / case.name
        case_dir.mkdir(parents=True, exist_ok=True)
        collision_path = case_dir / "observer_rays.bin"
        command = renderer_command(binary, case, collision_path, args)
        commands.append(command)
        run(command, quiet=args.quiet_renderer)
        metadata_path = Path(str(collision_path) + ".json")
        records = read_records(collision_path, args.width * args.height)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        result = validate_case(case, records, metadata, args)
        results[case.name] = result
        raw_payloads[case.name] = collision_path.read_bytes()
        outputs[case.name] = {
            "collision64": str(collision_path),
            "metadata": str(metadata_path),
            "collisionSha256": sha256(collision_path),
        }

    compatibility = {
        "schwarzschildLegacyEqualsExplicitStatic": (
            raw_payloads["schwarzschild_legacy"] == raw_payloads["schwarzschild_static"]
        ),
        "kerrLegacyEqualsExplicitZAMO": (
            raw_payloads["kerr_legacy"] == raw_payloads["kerr_zamo"]
        ),
    }
    schwarz_base = results["schwarzschild_static"]["rays"]["center"]["actual"]
    schwarz_boost = results["schwarzschild_custom_boost"]["rays"]["center"]["actual"]
    kerr_base = results["kerr_zamo"]["rays"]["center"]["actual"]
    kerr_boost = results["kerr_custom_boost"]["rays"]["center"]["actual"]
    compatibility["schwarzschildCustomBoostChangesFrequencyOrDirection"] = (
        abs(schwarz_base["ct"] - schwarz_boost["ct"]) > 1.0e-3
        or max_abs_delta(schwarz_base["direct"][:3], schwarz_boost["direct"][:3]) > 1.0e-3
    )
    compatibility["kerrCustomBoostChangesEnergyOrConstants"] = (
        abs(kerr_base["ct"] - kerr_boost["ct"]) > 1.0e-3
        or max_abs_delta(kerr_base["v"][:3], kerr_boost["v"][:3]) > 1.0e-3
    )
    pro_u_phi = results["kerr_circular_prograde"]["rays"]["center"]["expected"]["qDotU"]
    # Signed-orbit direction is most directly recorded in the packed metadata.
    pro_meta = json.loads(Path(outputs["kerr_circular_prograde"]["metadata"]).read_text(encoding="utf-8"))
    retro_meta = json.loads(Path(outputs["kerr_circular_retrograde"]["metadata"]).read_text(encoding="utf-8"))
    compatibility["signedCircularRootsHaveOppositeCoordinateDirection"] = (
        pro_meta["observerFourVelocityBL"][3] > 0.0
        and retro_meta["observerFourVelocityBL"][3] < 0.0
        and abs(pro_u_phi - 1.0) <= 1.0e-12
    )
    ergoregion_signs = results["kerr_ergoregion_zamo_signed_qt"]["rays"][
        "killingEnergySignCounts"
    ]
    compatibility["ergoregionZAMOCoversBothKillingEnergySigns"] = (
        ergoregion_signs["actualNegative"] > 0
        and ergoregion_signs["actualPositive"] > 0
        and ergoregion_signs["actualNegative"] == ergoregion_signs["expectedNegative"]
        and ergoregion_signs["actualZero"] == ergoregion_signs["expectedZero"]
        and ergoregion_signs["actualPositive"] == ergoregion_signs["expectedPositive"]
    )

    physical_smokes: dict[str, Any] = {}
    physical_smoke_outputs: dict[str, Any] = {}
    for name, command in physical_surface_smoke_commands(binary, args.out_dir).items():
        commands.append(command)
        run(command, quiet=args.quiet_renderer)
        output_index = command.index("--output") + 1
        collision_path = Path(command[output_index])
        rows = read_records(collision_path, 32 * 18)
        hit_rows = [row for row in rows if row["hit"] != 0]
        hit_g = [float(row["v"][0]) for row in hit_rows]
        status_counts = {str(status): 0 for status in range(7)}
        for row in rows:
            status_counts[str(row["terminal"])] = status_counts.get(str(row["terminal"]), 0) + 1
        metadata_path = Path(str(collision_path) + ".json")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        passed = (
            len(hit_rows) > len(rows) // 10
            and all(math.isfinite(value) and value > 0.0 for value in hit_g)
            and all(1 <= int(row["terminal"]) <= 6 for row in rows)
            and all(int(row["terminal"]) == 1 for row in hit_rows)
            and metadata["observerFrameResolved"] == "custom-boost"
            and all(
                math.isfinite(float(metadata[key]))
                for key in (
                    "observerMassSolar",
                    "observerSpinScale",
                    "observerRgMeters",
                    "observerTgSeconds",
                )
            )
        )
        physical_smokes[name] = {
            "passed": passed,
            "recordCount": len(rows),
            "hitCount": len(hit_rows),
            "hitGFinite": all(math.isfinite(value) for value in hit_g),
            "hitGMin": min(hit_g) if hit_g else None,
            "hitGMax": max(hit_g) if hit_g else None,
            "terminalStatusCounts": status_counts,
            "observerBoostBase": metadata["observerBoostBase"],
        }
        physical_smoke_outputs[name] = {
            "collision64": str(collision_path),
            "metadata": str(metadata_path),
            "collisionSha256": sha256(collision_path),
        }

    ergoregion_trace_command = ergoregion_surface_trace_command(binary, args.out_dir)
    commands.append(ergoregion_trace_command)
    run(ergoregion_trace_command, quiet=args.quiet_renderer)
    ergoregion_output = Path(
        ergoregion_trace_command[ergoregion_trace_command.index("--output") + 1]
    )
    ergoregion_records = read_records(ergoregion_output, 32 * 18)
    ergoregion_metadata_path = Path(str(ergoregion_output) + ".json")
    ergoregion_metadata = json.loads(
        ergoregion_metadata_path.read_text(encoding="utf-8")
    )
    ergoregion_status_counts = {
        str(status): sum(int(row["terminal"]) == status for row in ergoregion_records)
        for status in range(7)
    }
    ergoregion_qt = [float(row["direct"][3]) for row in ergoregion_records]
    ergoregion_null = [float(row["v"][2]) for row in ergoregion_records]
    ergoregion_trace = {
        "passed": (
            all(math.isfinite(value) for value in ergoregion_qt + ergoregion_null)
            and any(value < 0.0 for value in ergoregion_qt)
            and any(value > 0.0 for value in ergoregion_qt)
            and all(1 <= int(row["terminal"]) <= 3 for row in ergoregion_records)
            and not any(
                int(row["terminal"]) == 3 and float(row["direct"][3]) <= 0.0
                for row in ergoregion_records
            )
            and ergoregion_metadata.get("rayCanonicalNormalization")
            == "observer-frequency-q/(q.u_obs)-v2"
            and ergoregion_metadata.get("rayTerminalLedgerComplete") is True
            and ergoregion_metadata.get("rayTerminalConsistencyFailures") == 0
            and ergoregion_metadata.get("rayTerminalExpectedRays")
            == len(ergoregion_records)
        ),
        "recordCount": len(ergoregion_records),
        "terminalStatusCounts": ergoregion_status_counts,
        "qTNegativeCount": sum(value < 0.0 for value in ergoregion_qt),
        "qTZeroCount": sum(value == 0.0 for value in ergoregion_qt),
        "qTPositiveCount": sum(value > 0.0 for value in ergoregion_qt),
        "qTMin": min(ergoregion_qt),
        "qTMax": max(ergoregion_qt),
        "nonpositiveQTOuterEscapeCount": sum(
            int(row["terminal"]) == 3 and float(row["direct"][3]) <= 0.0
            for row in ergoregion_records
        ),
        "maxScaledNullResidual": max(ergoregion_null),
        "scientificPromotionPassed": False,
        "promotionBlocker": (
            "The trace is an internal fail-closed regression. Its BL/float32 "
            "near-excision maximum null residual is not an external or "
            "horizon-regular trajectory bound."
        ),
        "collision64": str(ergoregion_output),
        "metadata": str(ergoregion_metadata_path),
        "collisionSha256": sha256(ergoregion_output),
    }

    rejections: dict[str, Any] = {}
    for name, command in rejection_commands(binary, args.out_dir).items():
        commands.append(command)
        completed = run(command, check=False, quiet=True)
        combined = completed.stdout + completed.stderr
        expected_message = (
            "zero-thickness thin-surface observer lies on the emitting annulus"
            if name == "zero_thickness_observer_on_annulus_camz0"
            else "invalid observer state"
        )
        rejections[name] = {
            "passed": completed.returncode == 2 and expected_message in combined,
            "exitCode": completed.returncode,
            "expectedMessage": expected_message,
            "message": combined.strip(),
        }

    gates = {
        "observerStateABIValidated": abi_ok,
        "allProductionCasesMatchBinary64Reference": all(row["passed"] for row in results.values()),
        "legacyAdaptersAreBackwardCompatible": all(
            compatibility[key]
            for key in (
                "schwarzschildLegacyEqualsExplicitStatic",
                "kerrLegacyEqualsExplicitZAMO",
            )
        ),
        "customBoostActuallyChangesPhysicalRayState": (
            compatibility["schwarzschildCustomBoostChangesFrequencyOrDirection"]
            and compatibility["kerrCustomBoostChangesEnergyOrConstants"]
        ),
        "signedCircularObserverDirectionsAreCorrect": compatibility[
            "signedCircularRootsHaveOppositeCoordinateDirection"
        ],
        "ergoregionZAMOLaunchPreservesBothSignsOfQT": compatibility[
            "ergoregionZAMOCoversBothKillingEnergySigns"
        ],
        "ergoregionSurfaceTracePreservesSignedQTAndFailsClosed": (
            ergoregion_trace["passed"]
        ),
        "customBoostSurfaceTransferSmokePasses": all(
            row["passed"] for row in physical_smokes.values()
        ),
        "invalidObserverDomainsAreHardRejected": all(
            row["passed"]
            for name, row in rejections.items()
            if name != "zero_thickness_observer_on_annulus_camz0"
        ),
        "zeroThicknessObserverOnAnnulusFailsClosed": rejections[
            "zero_thickness_observer_on_annulus_camz0"
        ]["passed"],
    }

    source_paths = [
        ROOT / "Blackhole/Sources/Core/ABI/PackedParams.swift",
        ROOT / "Blackhole/Sources/Params/ParamsBuilderRuntime.swift",
        ROOT / "Blackhole/Sources/Render/Core/RenderOutputs.swift",
        ROOT / "Blackhole/Sources/Render/Core/RenderSetup.swift",
        ROOT / "Blackhole/Metal/gr_math.metal",
        ROOT / "Blackhole/Metal/disk_models.metal",
        *trace_source_files(ROOT / "Blackhole/Metal/volume_rt.metal"),
        Path(__file__).resolve(),
        Path(scalar.__file__).resolve(),
    ]
    report = {
        "schema": "bh.production_observer_tetrad_metrics.v1",
        "phase": "OBS-TETRAD-1 production Swift/Metal integration",
        "passed": all(gates.values()),
        "binary": str(binary),
        "binarySha256": sha256(binary),
        "resolution": [args.width, args.height],
        "fovDegrees": args.fov,
        "rollDegrees": args.roll,
        "tolerances": TOLERANCES,
        "gates": gates,
        "cases": results,
        "compatibility": compatibility,
        "physicalSurfaceSmokes": physical_smokes,
        "ergoregionSurfaceTrace": ergoregion_trace,
        "domainRejections": rejections,
        "outputs": outputs,
        "physicalSurfaceOutputs": physical_smoke_outputs,
        "commands": commands,
        "sourceSha256": {str(path.relative_to(ROOT)): sha256(path) for path in source_paths},
        "claimLimits": [
            "This executes the production Release Swift host and Metal trace kernel at one observation event.",
            "The oracle is the independent IEEE-754 binary64 scalar observer/tetrad reference.",
            "It validates q^(a)=(-1,n_LOS), normalized future u, a right-handed metric-orthonormal tetrad, and the observer-energy numerator used by transfer.",
            "The ergoregion ZAMO case is outside r_+ and inside the stationary limit and requires the production diagnostic to preserve both q_t<0 and q_t>0 directions without division by q_t.",
            "The fixed 32x18 thick-surface ergoregion trace is a terminal fail-closed regression only; it explicitly records scientificPromotionPassed=false and does not certify BL/float32 near-horizon invariant convergence.",
            "It does not validate worldline integration, proper-time exposure sampling, Fermi-Walker transport, or external-code image agreement.",
            "Legacy equality here means the default adapter is byte-identical to its explicit static/ZAMO production mode, not historical-binary image parity.",
            "Successful circular observers are equatorial events at 12 r_s, outside the balanced preset's 9 r_s emitting radius; their source-independent ray-initialization diagnostics use finite-thickness mode so the central coplanar ray is defined, while a separate thin-mode camZ=0 event at 6 r_s proves the observer-on-annulus boundary fails closed.",
        ],
    }
    report_path = args.out_dir / "production_observer_tetrad_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "gates": gates}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
