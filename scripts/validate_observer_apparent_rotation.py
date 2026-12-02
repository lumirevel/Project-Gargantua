#!/usr/bin/env python3
"""Validate host-only apparent-rotation diagnostics for moving observers.

The authoritative observable is the full rest-space SO(3) matrix

    R_ij = g(C_i, E_j),

where C is an instantaneous coordinate-seed triad and E is the transported
camera triad at the same event and for the same observer four-velocity.  This
validator checks the algebra independently, executes the production Metal
worldline path, compares exact circular-orbit holonomies, measures transport
refinement, and proves that opt-in diagnostics do not change rendered bytes.

It does not promote slow light, horizon-crossing camera charts, a physical
accretion solution, or an image-level Kerr benchmark.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_observer_apparent_rotation")
G_SI = 6.67430e-11
C_SI = 299_792_458.0
MASS_KG = 1.0e30
TG_SECONDS = G_SI * MASS_KG / C_SI**3
RADIUS_M = 24.0
WIDTH = 8
HEIGHT = 4
MATRIX_TOLERANCE = 3.0e-6
HOST_SO3_TOLERANCE = 1.0e-8
PACKED_SO3_TOLERANCE = 3.0e-6


Vector4 = tuple[float, float, float, float]
Matrix4 = tuple[tuple[float, float, float, float], ...]
Matrix3 = tuple[float, float, float, float, float, float, float, float, float]


@dataclass(frozen=True)
class OrbitCase:
    name: str
    metric: str
    spin: float
    direction: int


ORBIT_CASES = (
    OrbitCase("schwarzschild_r24_splus", "schwarzschild", 0.0, +1),
    OrbitCase("schwarzschild_r24_sminus", "schwarzschild", 0.0, -1),
    OrbitCase("kerr_ap0p7_r24_splus", "kerr", +0.7, +1),
    OrbitCase("kerr_ap0p7_r24_sminus", "kerr", +0.7, -1),
    OrbitCase("kerr_am0p7_r24_splus", "kerr", -0.7, +1),
    OrbitCase("kerr_am0p7_r24_sminus", "kerr", -0.7, -1),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--derived-data",
        type=Path,
        default=Path("/private/tmp/BlackholeDD_observer_apparent_rotation"),
    )
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument(
        "--gyoto-report",
        type=Path,
        help="required current-product observer_worldline_gyoto_benchmark.json",
    )
    parser.add_argument(
        "--motion4d-report",
        type=Path,
        help="required current-product observer_worldline_motion4d_benchmark.json",
    )
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def run(
    command: list[str],
    *,
    log: Path,
    timeout: float = 300.0,
) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}); see {log}\n"
            f"{completed.stdout[-4000:]}"
        )
    return completed


def run_expected_failure(
    command: list[str],
    *,
    log: Path,
    timeout: float = 60.0,
) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode == 0:
        raise RuntimeError(f"command unexpectedly succeeded; see {log}")
    return completed


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def current_source_aggregate() -> tuple[int, str]:
    entries = (ROOT / "scripts/renderer_product_pair_inputs.xcfilelist").read_text(
        encoding="utf-8"
    ).splitlines()
    if not entries or entries != sorted(set(entries)):
        raise ValueError("renderer product-pair source list is empty, duplicated, or unsorted")
    ledger = bytearray()
    prefix = "$(SRCROOT)/"
    for entry in entries:
        if not entry.startswith(prefix):
            raise ValueError(f"unsupported product-pair source entry: {entry}")
        relative = entry[len(prefix):]
        path = ROOT / relative
        data = path.read_bytes()
        ledger.extend(relative.encode("utf-8"))
        ledger.extend(b"\0")
        ledger.extend(hashlib.sha256(data).hexdigest().encode("ascii"))
        ledger.extend(b"\0")
        ledger.extend(str(len(data)).encode("ascii"))
        ledger.extend(b"\n")
    return len(entries), hashlib.sha256(ledger).hexdigest()


def validate_product_pair(binary: Path) -> dict[str, Any]:
    product_dir = binary.parent
    metallib = product_dir / "default.metallib"
    manifest_path = product_dir / "renderer_product_pair_v1.json"
    manifest = load_json(manifest_path)
    source_count, source_aggregate = current_source_aggregate()
    checks = {
        "schema": manifest.get("schema") == "blackhole-renderer-product-pair-v1",
        "safe_precise_math": manifest.get("metalMathMode") == "safe-precise",
        "executable_hash": manifest.get("executableSHA256") == sha256_file(binary),
        "metallib_hash": manifest.get("metalLibrarySHA256") == sha256_file(metallib),
        "current_source_count": manifest.get("sourceFileCount") == source_count,
        "current_source_aggregate":
            manifest.get("sourceAggregateSHA256") == source_aggregate,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "metalLibrary": str(metallib),
        "metalLibrarySHA256": sha256_file(metallib),
        "manifest": str(manifest_path),
        "manifestSHA256": sha256_file(manifest_path),
        "sourceFileCount": source_count,
        "sourceAggregateSHA256": source_aggregate,
    }


def build_binary(args: argparse.Namespace) -> Path:
    binary = args.binary or args.derived_data / "Build/Products/Release/Blackhole"
    if not args.no_build:
        run(
            [
                "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
                "-configuration", "Release", "-derivedDataPath", str(args.derived_data),
                "CODE_SIGNING_ALLOWED=NO", "build",
            ],
            log=args.out_dir / "build.log",
            timeout=900.0,
        )
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer is missing: {binary}")
    run([str(binary), "--validate-packed-abi"], log=args.out_dir / "abi.log")
    return binary


def dot4(g: Matrix4, a: Sequence[float], b: Sequence[float]) -> float:
    return sum(g[i][j] * float(a[i]) * float(b[j]) for i in range(4) for j in range(4))


def metric(family: str, spin: float, r: float, theta: float) -> Matrix4:
    sine = math.sin(theta)
    cosine = math.cos(theta)
    if family == "schwarzschild":
        f = 1.0 - 2.0 / r
        return (
            (-f, 0.0, 0.0, 0.0),
            (0.0, 1.0 / f, 0.0, 0.0),
            (0.0, 0.0, r * r, 0.0),
            (0.0, 0.0, 0.0, r * r * sine * sine),
        )
    sigma = r * r + spin * spin * cosine * cosine
    delta = r * r - 2.0 * r + spin * spin
    aa = (r * r + spin * spin) ** 2 - spin * spin * delta * sine * sine
    return (
        (-(1.0 - 2.0 * r / sigma), 0.0, 0.0, -2.0 * spin * r * sine * sine / sigma),
        (0.0, sigma / delta, 0.0, 0.0),
        (0.0, 0.0, sigma, 0.0),
        (-2.0 * spin * r * sine * sine / sigma, 0.0, 0.0, aa * sine * sine / sigma),
    )


def normalize_spatial(g: Matrix4, value: Sequence[float]) -> Vector4:
    norm2 = dot4(g, value, value)
    if not math.isfinite(norm2) or norm2 <= 1.0e-20:
        raise ValueError("degenerate spatial vector")
    scale = 1.0 / math.sqrt(norm2)
    return tuple(scale * float(component) for component in value)  # type: ignore[return-value]


def reference_triad(
    g: Matrix4,
    u: Sequence[float],
    roll_radians: float,
) -> tuple[Vector4, Vector4, Vector4]:
    radial = (0.0, 1.0 / math.sqrt(g[1][1]), 0.0, 0.0)
    up = (0.0, 0.0, -1.0 / math.sqrt(g[2][2]), 0.0)
    seed = (0.0, 0.0, 0.0, 1.0)
    projection = dot4(g, seed, u)
    right = normalize_spatial(
        g, tuple(seed[i] + projection * float(u[i]) for i in range(4))
    )
    cosine = math.cos(roll_radians)
    sine = math.sin(roll_radians)
    rolled_right = tuple(cosine * right[i] + sine * up[i] for i in range(4))
    rolled_up = tuple(-sine * right[i] + cosine * up[i] for i in range(4))
    return rolled_right, rolled_up, radial  # type: ignore[return-value]


def rotation_from_event(
    family: str,
    spin: float,
    event: dict[str, Any],
    roll_radians: float,
    *,
    euclidean: bool = False,
) -> Matrix3:
    x = tuple(float(value) for value in event["eventBL"])
    u = tuple(float(value) for value in event["velocityBL"])
    transported = tuple(
        tuple(float(value) for value in event[key])
        for key in ("rightBL", "upBL", "backBL")
    )
    g = metric(family, spin, x[1], x[2])
    reference = reference_triad(g, u, roll_radians)
    values: list[float] = []
    for row in range(3):
        for column in range(3):
            if euclidean:
                values.append(sum(reference[row][mu] * transported[column][mu] for mu in range(4)))
            else:
                values.append(dot4(g, reference[row], transported[column]))
    return tuple(values)  # type: ignore[return-value]


def determinant3(r: Sequence[float]) -> float:
    return (
        r[0] * (r[4] * r[8] - r[5] * r[7])
        - r[1] * (r[3] * r[8] - r[5] * r[6])
        + r[2] * (r[3] * r[7] - r[4] * r[6])
    )


def so3_residual(r: Sequence[float]) -> float:
    residual = abs(determinant3(r) - 1.0)
    for i in range(3):
        for j in range(3):
            value = sum(r[3 * k + i] * r[3 * k + j] for k in range(3))
            residual = max(residual, abs(value - (1.0 if i == j else 0.0)))
    return residual


def safe_acos(value: float, *, tolerance: float = 1.0e-8) -> float:
    if not math.isfinite(value) or value < -1.0 - tolerance or value > 1.0 + tolerance:
        raise ValueError(f"acos input outside tolerated unit interval: {value}")
    return math.acos(max(-1.0, min(1.0, value)))


def dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(a[i]) * float(b[i]) for i in range(3))


def cross3(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def add3(a: Sequence[float], b: Sequence[float], scale: float = 1.0) -> tuple[float, float, float]:
    return tuple(float(a[i]) + scale * float(b[i]) for i in range(3))  # type: ignore[return-value]


def normalize3(value: Sequence[float]) -> tuple[float, float, float]:
    norm = math.sqrt(dot3(value, value))
    if not math.isfinite(norm) or norm <= 1.0e-12:
        raise ValueError("degenerate 3-vector")
    return tuple(float(component) / norm for component in value)  # type: ignore[return-value]


def derived_angles(
    r: Sequence[float], attitude_error_estimate: float = 0.0
) -> dict[str, Any]:
    if so3_residual(r) > HOST_SO3_TOLERANCE or determinant3(r) <= 0.0:
        raise ValueError("matrix is not a proper SO(3) frame comparison")
    if not math.isfinite(attitude_error_estimate) or attitude_error_estimate < 0.0:
        raise ValueError("invalid attitude-error estimate")
    principal = safe_acos(0.5 * (r[0] + r[4] + r[8] - 1.0))
    back = normalize3((r[2], r[5], r[8]))
    reference_back = (0.0, 0.0, 1.0)
    cosine = dot3(reference_back, back)
    view = safe_acos(cosine)
    antipodal_chord = math.sqrt(max(0.0, 2.0 * (1.0 + cosine)))
    minimum_antipodal_chord = max(1.0e-8, 32.0 * attitude_error_estimate)
    if antipodal_chord <= minimum_antipodal_chord:
        roll = None
        roll_uncertainty = None
        reason = "antipodal-back-axis-shortest-swing-is-below-32x-attitude-error"
    else:
        swing_vector = cross3(reference_back, back)

        def swung(axis: Sequence[float]) -> tuple[float, float, float]:
            first = cross3(swing_vector, axis)
            second = cross3(swing_vector, first)
            return add3(add3(axis, first), second, 1.0 / (1.0 + cosine))

        swing_right = normalize3(swung((1.0, 0.0, 0.0)))
        swing_up = normalize3(swung((0.0, 1.0, 0.0)))
        transported_up = (r[1], r[4], r[7])
        transported_up = add3(transported_up, back, -dot3(transported_up, back))
        transported_up = normalize3(transported_up)
        roll = math.atan2(-dot3(transported_up, swing_right), dot3(transported_up, swing_up))
        roll_uncertainty = min(
            math.pi,
            math.asin(min(1.0, attitude_error_estimate))
            + 2.0 * math.asin(min(
                1.0, attitude_error_estimate / antipodal_chord
            )),
        )
        reason = None
    return {
        "principal": principal,
        "view": view,
        "roll": roll,
        "rollUncertainty": roll_uncertainty,
        "rollUndefinedReason": reason,
        "antipodalChord": antipodal_chord,
        "minimumAntipodalChord": minimum_antipodal_chord,
    }


def disk_normal_from_rotation(
    r: Sequence[float], roll_radians: float
) -> dict[str, float]:
    normal_reference = (math.sin(roll_radians), math.cos(roll_radians), 0.0)
    components = tuple(
        sum(normal_reference[i] * r[3 * i + column] for i in range(3))
        for column in range(3)
    )
    projected_norm = math.hypot(components[0], components[1])
    if projected_norm <= 1.0e-12:
        raise ValueError("disk-normal screen projection is degenerate")
    return {
        "positionAngle": math.atan2(components[0], components[1]),
        "projectionNorm": projected_norm,
    }


def rotation_about_up(angle: float) -> Matrix3:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (cosine, 0.0, sine, 0.0, 1.0, 0.0, -sine, 0.0, cosine)


def rotation_about_back_renderer_roll(angle: float) -> Matrix3:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (cosine, -sine, 0.0, sine, cosine, 0.0, 0.0, 0.0, 1.0)


def matrix_max_delta(a: Sequence[float], b: Sequence[float]) -> float:
    return max(abs(float(a[i]) - float(b[i])) for i in range(9))


def wrapped_angle_error(a: float, b: float) -> float:
    return abs(math.atan2(math.sin(a - b), math.cos(a - b)))


def rotation_distance(a: Sequence[float], b: Sequence[float]) -> float:
    relative = [0.0] * 9
    for i in range(3):
        for j in range(3):
            relative[3 * i + j] = sum(
                a[3 * k + i] * b[3 * k + j] for k in range(3)
            )
    # atan2(skew, trace) remains conditioned for near-identical rotations;
    # acos(trace) loses all differences below roughly sqrt(machine epsilon).
    sine_vector = (
        0.5 * (relative[7] - relative[5]),
        0.5 * (relative[2] - relative[6]),
        0.5 * (relative[3] - relative[1]),
    )
    sine = math.sqrt(dot3(sine_vector, sine_vector))
    cosine = 0.5 * (relative[0] + relative[4] + relative[8] - 1.0)
    return math.atan2(sine, cosine)


def orbit_mode(spin: float, direction: int) -> str:
    aligned = +1 if spin >= 0.0 else -1
    return "circular-prograde" if direction == aligned else "circular-retrograde"


def orbit_quantities(spin: float, direction: int) -> tuple[float, float]:
    d = math.sqrt(
        1.0 - 3.0 / RADIUS_M
        + 2.0 * direction * spin / RADIUS_M**1.5
    )
    proper_period_m = 2.0 * math.pi * RADIUS_M**1.5 * d
    holonomy = direction * 2.0 * math.pi * (1.0 - d)
    return proper_period_m, holonomy


def metadata_path(image: Path) -> Path:
    return Path(str(image.with_suffix("")) + ".collisions.bin.json")


def terminal_ledger_ok(meta: dict[str, Any], samples: int) -> bool:
    ledger = meta.get("observerWorldlineTerminalCounts", {})
    expected = WIDTH * HEIGHT * samples
    accepted = sum(int(ledger.get(key, 0)) for key in (
        "diskHit", "horizonCapture", "outerEscape"
    ))
    return (
        meta.get("observerWorldlineTerminalLedgerComplete") is True
        and accepted == expected
        and all(int(ledger.get(key, -1)) == 0 for key in (
            "unset", "invalidState", "stepLimit", "adaptiveRejectLimit"
        ))
    )


def render_case(
    binary: Path,
    out_dir: Path,
    name: str,
    *,
    metric_name: str,
    spin: float,
    mode: str,
    tau_open_m: float,
    duration_m: float = 0.0,
    shutter_samples: int = 1,
    transport_step_m: float = 0.05,
    roll_degrees: float = 0.0,
    readback: bool = True,
    raw_radiance: bool = False,
) -> dict[str, Any]:
    case_dir = out_dir / name
    case_dir.mkdir(parents=True, exist_ok=True)
    image = case_dir / "render.png"
    readback_path = case_dir / "worldline_readback.json"
    raw_path = case_dir / "radiance.f32x4"
    command = [
        str(binary),
        "--width", str(WIDTH), "--height", str(HEIGHT),
        "--metric", metric_name, "--spin", f"{spin:.17g}",
        "--bh-mass", f"{MASS_KG:.17g}",
        "--camX", "12", "--camY", "0", "--camZ", "0",
        "--fov", "15", "--roll", f"{roll_degrees:.17g}",
        "--observer-worldline", mode,
        "--observer-start-proper-seconds", f"{tau_open_m * TG_SECONDS:.17g}",
        "--observer-shutter", "global",
        "--observer-shutter-proper-seconds", f"{duration_m * TG_SECONDS:.17g}",
        "--observer-shutter-samples", str(shutter_samples),
        "--observer-transport-step-m", f"{transport_step_m:.17g}",
        "--presentation-mode", "scientific", "--look", "linear",
        "--realism-profile", "physical", "--background", "off",
        "--disk-mode", "thin", "--output", str(image),
        "--maxSteps", "6400",
        "--h", "0.02" if metric_name == "kerr" else "0.04",
        "--kerr-tol", "1e-4",
    ]
    if readback:
        command += ["--observer-worldline-readback", str(readback_path)]
    if raw_radiance:
        command += ["--observer-worldline-radiance-out", str(raw_path)]
    completed = run(command, log=case_dir / "render.log")
    meta = load_json(metadata_path(image))
    result: dict[str, Any] = {
        "name": name,
        "command": command,
        "image": image,
        "imageSHA256": sha256_file(image),
        "metadata": meta,
        "metadataPath": metadata_path(image),
        "log": case_dir / "render.log",
        "logText": completed.stdout,
    }
    if readback:
        result["readback"] = load_json(readback_path)
        result["readbackPath"] = readback_path
        result["readbackSHA256"] = sha256_file(readback_path)
    if raw_radiance:
        result["rawPath"] = raw_path
        result["rawSHA256"] = sha256_file(raw_path)
    return result


def analyze_production_case(
    case: OrbitCase,
    run_result: dict[str, Any],
    expected_holonomy: float,
) -> dict[str, Any]:
    readback = run_result["readback"]
    diagnostics = readback.get("apparentRotationEvents", [])
    events = readback.get("events", [])
    if len(diagnostics) != 1 or len(events) != 1:
        raise ValueError(f"{case.name}: expected one event and one rotation diagnostic")
    diagnostic = diagnostics[0]
    host_r = tuple(float(value) for value in diagnostic[
        "transportedAxesInReferenceBasisRowMajor"
    ])
    packed_r = rotation_from_event(case.metric, case.spin, events[0], 0.0)
    euclidean_r = rotation_from_event(
        case.metric, case.spin, events[0], 0.0, euclidean=True
    )
    expected_r = rotation_about_up(expected_holonomy)
    transport_error = float(diagnostic["transportRefinementLocalTetradError"])
    packed_error = float(diagnostic["packedAttitudeRestSpaceError"])
    attitude_error_estimate = float(diagnostic["combinedAttitudeErrorEstimate"])
    angles = derived_angles(host_r, attitude_error_estimate)
    holonomy = math.atan2(host_r[2], host_r[8])
    independent_determinant = determinant3(host_r)
    independent_so3_residual = so3_residual(host_r)
    host_disk_pa = diagnostic.get("equatorialDiskNormalPositionAngleRadians")
    independent_disk = disk_normal_from_rotation(host_r, 0.0)
    summary = readback["apparentRotation"]
    expected_disk_uncertainty = math.asin(min(
        1.0,
        attitude_error_estimate / independent_disk["projectionNorm"],
    ))
    exported_roll = diagnostic.get("signedImageRollRadians")
    exported_roll_uncertainty = diagnostic.get(
        "signedImageRollEstimatedNumericalUncertaintyRadians"
    )
    exported_roll_matches = (
        (angles["roll"] is None and exported_roll is None)
        or (
            angles["roll"] is not None
            and exported_roll is not None
            and wrapped_angle_error(
                float(exported_roll), float(angles["roll"])
            ) <= 2.0e-12
        )
    )
    checks = {
        "metadata_schema_v16_scientific_admission":
            run_result["metadata"].get("version")
            == "dense_pruned_v16_scientific_admission",
        "terminal_ledger_complete": terminal_ledger_ok(run_result["metadata"], 1),
        "readback_status": readback.get("status") == "PASS",
        "full_event_diagnostic_present": len(diagnostics) == len(events) == 1,
        "summary_matches_normal_metadata":
            readback.get("apparentRotation")
            == run_result["metadata"].get("observerApparentRotation"),
        "host_matrix_is_so3": independent_so3_residual <= HOST_SO3_TOLERANCE,
        "exported_determinant_matches_matrix":
            abs(float(diagnostic["determinant"]) - independent_determinant) <= 2.0e-12,
        "exported_so3_residual_matches_matrix":
            abs(float(diagnostic["so3Residual"]) - independent_so3_residual) <= 2.0e-12,
        "exported_principal_angle_matches_matrix": abs(
            float(diagnostic["principalRelativeRotationAngleRadians"])
            - float(angles["principal"])
        ) <= 2.0e-12,
        "exported_view_misalignment_matches_matrix": abs(
            float(diagnostic["viewMisalignmentRadians"])
            - float(angles["view"])
        ) <= 2.0e-12,
        "exported_roll_and_undefined_reason_match_matrix":
            exported_roll_matches
            and diagnostic.get("signedImageRollUndefinedReason")
                == angles["rollUndefinedReason"],
        "event_error_components_are_independently_reproducible":
            transport_error >= 0.0
            and packed_error >= 0.0
            and abs(attitude_error_estimate - max(
                transport_error, packed_error
            )) <= 1.0e-18
            and abs(
                transport_error
                - float(readback["transportStepHalvingMaxLocalTetradError"])
            ) <= 1.0e-18
            and abs(
                packed_error
                - float(summary["maximumPackedAttitudeRestSpaceError"])
            ) <= 1.0e-18,
        "exported_roll_uncertainty_matches_conditioning":
            (
                angles["rollUncertainty"] is None
                and exported_roll_uncertainty is None
            )
            or (
                angles["rollUncertainty"] is not None
                and exported_roll_uncertainty is not None
                and abs(
                    float(exported_roll_uncertainty)
                    - float(angles["rollUncertainty"])
                ) <= 2.0e-12
            ),
        "packed_matrix_is_so3": so3_residual(packed_r) <= PACKED_SO3_TOLERANCE,
        "host_matrix_matches_packed_readback":
            matrix_max_delta(host_r, packed_r) <= MATRIX_TOLERANCE,
        "analytic_full_matrix": matrix_max_delta(host_r, expected_r) <= MATRIX_TOLERANCE,
        "analytic_signed_holonomy":
            wrapped_angle_error(holonomy, expected_holonomy) <= MATRIX_TOLERANCE,
        "view_is_holonomy_magnitude":
            abs(float(angles["view"]) - abs(expected_holonomy)) <= MATRIX_TOLERANCE,
        "swing_twist_roll_is_zero":
            angles["roll"] is not None and abs(float(angles["roll"])) <= MATRIX_TOLERANCE,
        "disk_normal_pa_is_zero":
            host_disk_pa is not None
            and abs(float(host_disk_pa)) <= MATRIX_TOLERANCE
            and abs(independent_disk["positionAngle"]) <= MATRIX_TOLERANCE,
        "exported_disk_normal_fields_match_matrix_and_conditioning":
            host_disk_pa is not None
            and wrapped_angle_error(
                float(host_disk_pa), independent_disk["positionAngle"]
            ) <= 2.0e-12
            and abs(
                float(diagnostic["diskNormalProjectionNorm"])
                - independent_disk["projectionNorm"]
            ) <= 2.0e-12
            and abs(
                float(diagnostic[
                    "diskNormalPositionAngleEstimatedNumericalUncertaintyRadians"
                ]) - expected_disk_uncertainty
            ) <= 2.0e-12
            and diagnostic.get("diskNormalUndefinedReason") is None,
        "spin_is_schedule_invariant":
            readback["apparentRotation"].get(
                "blackHoleSpinParameterHeldConstantBySchedule"
            ) is True,
        "source_mutation_is_forbidden_and_digest_absence_disclosed":
            readback["apparentRotation"].get(
                "observerScheduleMutationOfIntrinsicSourceParametersAllowed"
            ) is False
            and readback["apparentRotation"].get(
                "intrinsicSourceIdentityDigestAvailable"
            ) is False,
        "diagnostic_is_outside_packed_abi":
            readback["apparentRotation"].get("storedOutsidePackedObserverABI") is True,
    }
    return {
        "case": case.name,
        "metric": case.metric,
        "spin": case.spin,
        "directionSignPhi": case.direction,
        "worldlineMode": orbit_mode(case.spin, case.direction),
        "properTimeM": diagnostic.get("properTimeM"),
        "expectedHolonomyRadians": expected_holonomy,
        "measuredHolonomyRadians": holonomy,
        "wrappedHolonomyErrorRadians": wrapped_angle_error(holonomy, expected_holonomy),
        "hostToAnalyticMatrixMaxAbs": matrix_max_delta(host_r, expected_r),
        "hostToPackedMatrixMaxAbs": matrix_max_delta(host_r, packed_r),
        "hostSO3Residual": independent_so3_residual,
        "packedSO3Residual": so3_residual(packed_r),
        "euclideanDotCorruptionMatrix": list(euclidean_r),
        "euclideanDotCorruptionSO3Residual": so3_residual(euclidean_r),
        "hostMatrix": list(host_r),
        "packedMatrix": list(packed_r),
        "checks": checks,
        "passed": all(checks.values()),
        "artifacts": {
            "image": str(run_result["image"]),
            "imageSHA256": run_result["imageSHA256"],
            "metadata": str(run_result["metadataPath"]),
            "readback": str(run_result["readbackPath"]),
            "readbackSHA256": run_result["readbackSHA256"],
        },
    }


def analyze_multi_event_diagnostics(run_result: dict[str, Any]) -> dict[str, Any]:
    """Reconstruct every event and every summary/checkpoint selection.

    This is intentionally separate from the one-event analytic-orbit fixtures:
    a global maximum cannot stand in for the per-event conditioning errors in
    a rolling or multi-sample acquisition.
    """
    readback = run_result["readback"]
    events = readback.get("apparentRotationEvents", [])
    summary = readback.get("apparentRotation", {})
    if not isinstance(events, list) or not events:
        return {"passed": False, "checks": {"events_present": False}}

    reconstructed: list[dict[str, Any]] = []
    for event in events:
        matrix = tuple(float(value) for value in event[
            "transportedAxesInReferenceBasisRowMajor"
        ])
        transport = float(event["transportRefinementLocalTetradError"])
        packed = float(event["packedAttitudeRestSpaceError"])
        combined = float(event["combinedAttitudeErrorEstimate"])
        angles = derived_angles(matrix, combined)
        disk = disk_normal_from_rotation(matrix, 0.0)
        disk_uncertainty = math.asin(min(
            1.0, combined / disk["projectionNorm"]
        ))
        roll = event.get("signedImageRollRadians")
        roll_uncertainty = event.get(
            "signedImageRollEstimatedNumericalUncertaintyRadians"
        )
        event_checks = {
            "matrix_is_so3": so3_residual(matrix) <= HOST_SO3_TOLERANCE,
            "combined_error_is_event_local_max":
                abs(combined - max(transport, packed)) <= 1.0e-18,
            "principal_matches": abs(
                float(event["principalRelativeRotationAngleRadians"])
                - float(angles["principal"])
            ) <= 2.0e-12,
            "view_matches": abs(
                float(event["viewMisalignmentRadians"])
                - float(angles["view"])
            ) <= 2.0e-12,
            "roll_contract_matches": (
                angles["roll"] is None and roll is None
                or angles["roll"] is not None and roll is not None
                and wrapped_angle_error(
                    float(roll), float(angles["roll"])
                ) <= 2.0e-12
            ) and event.get("signedImageRollUndefinedReason")
                == angles["rollUndefinedReason"],
            "roll_uncertainty_matches": (
                angles["rollUncertainty"] is None
                and roll_uncertainty is None
                or angles["rollUncertainty"] is not None
                and roll_uncertainty is not None
                and abs(
                    float(roll_uncertainty)
                    - float(angles["rollUncertainty"])
                ) <= 2.0e-12
            ),
            "disk_position_angle_matches":
                event.get("equatorialDiskNormalPositionAngleRadians") is not None
                and wrapped_angle_error(
                    float(event["equatorialDiskNormalPositionAngleRadians"]),
                    disk["positionAngle"],
                ) <= 2.0e-12,
            "disk_projection_and_uncertainty_match":
                abs(
                    float(event["diskNormalProjectionNorm"])
                    - disk["projectionNorm"]
                ) <= 2.0e-12
                and abs(
                    float(event[
                        "diskNormalPositionAngleEstimatedNumericalUncertaintyRadians"
                    ]) - disk_uncertainty
                ) <= 2.0e-12,
        }
        reconstructed.append({
            "eventIndex": int(event["eventIndex"]),
            "properTimeM": float(event["properTimeM"]),
            "transport": transport,
            "packed": packed,
            "combined": combined,
            "determinant": determinant3(matrix),
            "so3Residual": so3_residual(matrix),
            "principal": float(angles["principal"]),
            "view": float(angles["view"]),
            "roll": None if roll is None else float(roll),
            "diskDefined": event.get(
                "equatorialDiskNormalPositionAngleRadians"
            ) is not None,
            "checks": event_checks,
        })

    order = sorted(
        range(len(events)),
        key=lambda index: (
            float(events[index]["properTimeM"]),
            int(events[index]["eventIndex"]),
        ),
    )
    scheduled = {order[0], order[len(order) // 2], order[-1]}

    def first_max_index(key: str, *, absolute: bool = False) -> int:
        best = 0
        best_value = -math.inf
        for index, item in enumerate(reconstructed):
            raw = item[key]
            if raw is None:
                continue
            value = abs(float(raw)) if absolute else float(raw)
            if value > best_value:
                best = index
                best_value = value
        return best

    expected_checkpoint_indices = set(scheduled)
    expected_checkpoint_indices.add(first_max_index("so3Residual"))
    expected_checkpoint_indices.add(first_max_index("principal"))
    expected_checkpoint_indices.add(first_max_index("view"))
    if any(item["roll"] is not None for item in reconstructed):
        expected_checkpoint_indices.add(first_max_index("roll", absolute=True))
    expected_checkpoint_indices_ordered = [
        int(events[index]["eventIndex"])
        for index in sorted(
            expected_checkpoint_indices,
            key=lambda index: (
                float(events[index]["properTimeM"]),
                int(events[index]["eventIndex"]),
            ),
        )
    ]
    checkpoints = summary.get("checkpoints", [])
    actual_checkpoint_indices = [
        int(checkpoint["eventIndex"]) for checkpoint in checkpoints
    ]
    by_event_index = {int(event["eventIndex"]): event for event in events}

    defined_rolls = [
        abs(float(item["roll"])) for item in reconstructed
        if item["roll"] is not None
    ]
    checks = {
        "multiple_events_were_exercised": len(events) >= 8,
        "all_event_fields_reconstruct": all(
            all(item["checks"].values()) for item in reconstructed
        ),
        "event_transport_max_matches_readback": abs(
            max(item["transport"] for item in reconstructed)
            - float(readback["transportStepHalvingMaxLocalTetradError"])
        ) <= 1.0e-18,
        "event_packed_max_matches_summary": abs(
            max(item["packed"] for item in reconstructed)
            - float(summary["maximumPackedAttitudeRestSpaceError"])
        ) <= 1.0e-18,
        "determinant_extrema_match_summary": abs(
            min(item["determinant"] for item in reconstructed)
            - float(summary["minimumDeterminant"])
        ) <= 2.0e-12 and abs(
            max(item["determinant"] for item in reconstructed)
            - float(summary["maximumDeterminant"])
        ) <= 2.0e-12,
        "angle_extrema_match_summary": abs(
            max(item["principal"] for item in reconstructed)
            - float(summary["maximumPrincipalRelativeRotationAngleRadians"])
        ) <= 2.0e-12 and abs(
            max(item["view"] for item in reconstructed)
            - float(summary["maximumViewMisalignmentRadians"])
        ) <= 2.0e-12,
        "roll_extrema_and_counts_match_summary":
            int(summary["signedImageRollDefinedEvents"]) == len(defined_rolls)
            and int(summary["signedImageRollUndefinedEvents"])
                == len(events) - len(defined_rolls)
            and (
                not defined_rolls
                and summary.get("maximumAbsoluteSignedImageRollRadians") is None
                or defined_rolls
                and abs(
                    max(defined_rolls)
                    - float(summary["maximumAbsoluteSignedImageRollRadians"])
                ) <= 2.0e-12
            ),
        "disk_counts_match_summary":
            int(summary["diskNormalDefinedEvents"])
                == sum(bool(item["diskDefined"]) for item in reconstructed)
            and int(summary["diskNormalUndefinedEvents"])
                == sum(not bool(item["diskDefined"]) for item in reconstructed),
        "checkpoint_indices_are_independently_reconstructed_and_sorted":
            actual_checkpoint_indices == expected_checkpoint_indices_ordered,
        "checkpoint_payloads_are_exact_event_copies": all(
            checkpoint == by_event_index.get(int(checkpoint["eventIndex"]))
            for checkpoint in checkpoints
        ),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "eventCount": len(events),
        "expectedCheckpointEventIndices": expected_checkpoint_indices_ordered,
        "actualCheckpointEventIndices": actual_checkpoint_indices,
        "events": reconstructed,
    }


def algebra_and_mutation_checks() -> dict[str, Any]:
    identity = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    roll_angle = 0.37
    roll_matrix = rotation_about_back_renderer_roll(roll_angle)
    roll_derived = derived_angles(roll_matrix)
    thomas_angle = -0.5 * math.pi
    thomas_matrix = rotation_about_up(thomas_angle)
    thomas_derived = derived_angles(thomas_matrix)
    antipodal = rotation_about_up(math.pi)
    antipodal_derived = derived_angles(antipodal)
    conditioning_error = 1.0e-5
    unresolved_near_antipodal = derived_angles(
        rotation_about_up(math.pi - 16.0 * conditioning_error),
        conditioning_error,
    )
    resolved_near_antipodal = derived_angles(
        rotation_about_up(math.pi - 64.0 * conditioning_error),
        conditioning_error,
    )
    out_of_range_rejected = False
    try:
        safe_acos(1.0 + 1.0e-4)
    except ValueError:
        out_of_range_rejected = True
    tiny_roundoff_clamped = abs(safe_acos(1.0 + 5.0e-9)) <= 1.0e-15

    negative = rotation_about_up(-0.44593112911682503)
    transposed = tuple(negative[3 * j + i] for i in range(3) for j in range(3))
    absolute_angle = rotation_about_up(abs(-0.44593112911682503))
    swapped_row = list(negative)
    swapped_row[0:3], swapped_row[3:6] = swapped_row[3:6], swapped_row[0:3]
    expected = negative

    def optional_contract(value: float | None, reason: str | None) -> bool:
        return (
            (value is not None and math.isfinite(value) and reason is None)
            or (value is None and isinstance(reason, str) and bool(reason))
        )

    checks = {
        "minkowski_identity_matrix":
            so3_residual(identity) == 0.0
            and derived_angles(identity)["principal"] == 0.0
            and derived_angles(identity)["view"] == 0.0,
        "renderer_positive_roll_sign":
            roll_derived["roll"] is not None
            and abs(float(roll_derived["roll"]) - roll_angle) <= 2.0e-15,
        "thomas_sign_fixture":
            abs(math.atan2(thomas_matrix[2], thomas_matrix[8]) - thomas_angle) <= 2.0e-15
            and abs(float(thomas_derived["view"]) - abs(thomas_angle)) <= 2.0e-15,
        "antipodal_roll_is_null_with_reason":
            antipodal_derived["roll"] is None
            and optional_contract(None, antipodal_derived["rollUndefinedReason"]),
        "undefined_to_zero_mutation_rejected":
            not optional_contract(0.0, antipodal_derived["rollUndefinedReason"]),
        "near_antipodal_roll_is_error_conditioned_and_fail_closed":
            unresolved_near_antipodal["roll"] is None
            and unresolved_near_antipodal["rollUncertainty"] is None
            and optional_contract(
                None, unresolved_near_antipodal["rollUndefinedReason"]
            ),
        "resolved_near_antipodal_roll_has_declared_uncertainty":
            resolved_near_antipodal["roll"] is not None
            and resolved_near_antipodal["rollUncertainty"] is not None
            and math.isfinite(float(resolved_near_antipodal["rollUncertainty"]))
            and float(resolved_near_antipodal["rollUncertainty"]) > 0.0,
        "large_acos_domain_error_rejected": out_of_range_rejected,
        "roundoff_sized_acos_overshoot_clamped": tiny_roundoff_clamped,
        "transpose_mutation_detected_by_signed_matrix_gate":
            matrix_max_delta(transposed, expected) > 0.1,
        "absolute_angle_mutation_detected": matrix_max_delta(absolute_angle, expected) > 0.1,
        "axis_swap_mutation_detected_by_orientation_gate":
            determinant3(swapped_row) < 0.0 and so3_residual(swapped_row) > 1.0,
    }
    return {
        "checks": checks,
        "passed": all(checks.values()),
        "fixtures": {
            "minkowskiIdentity": list(identity),
            "rendererRollRadians": roll_angle,
            "thomasCounterClockwiseRadians": thomas_angle,
            "antipodalRollUndefinedReason": antipodal_derived["rollUndefinedReason"],
            "conditioningError": conditioning_error,
            "unresolvedNearAntipodal": unresolved_near_antipodal,
            "resolvedNearAntipodal": resolved_near_antipodal,
        },
    }


def validate_source_isolation() -> dict[str, Any]:
    packed = (ROOT / "Blackhole/Sources/Core/ABI/PackedParams.swift").read_text(encoding="utf-8")
    metal_text = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in (ROOT / "Blackhole").rglob("*.metal")
    )
    metal_headers = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in (ROOT / "Blackhole").rglob("*.metalh")
    )
    symbol = "observerApparentRotation"
    checks = {
        "not_in_packed_params": symbol not in packed,
        "not_in_metal_sources": symbol not in metal_text and symbol not in metal_headers,
        "no_new_metal_abi_symbol": "ObserverApparentRotation" not in metal_text + metal_headers,
    }
    return {"checks": checks, "passed": all(checks.values())}


def scalar_reference(out_dir: Path) -> dict[str, Any]:
    scalar_dir = out_dir / "scalar_reference"
    run(
        [
            sys.executable,
            str(ROOT / "scripts/validate_observer_worldline_reference.py"),
            "--out-dir", str(scalar_dir),
        ],
        log=out_dir / "scalar_reference.log",
    )
    path = scalar_dir / "observer_worldline_reference_metrics.json"
    report = load_json(path)
    analytic = report.get("analyticTransport", {})
    checks = report.get("checks", {})
    passed = (
        report.get("passed") is True
        and checks.get("thomas_precession_exact") is True
        and checks.get("schwarzschild_de_sitter_precession_exact") is True
    )
    return {
        "passed": passed,
        "path": str(path),
        "sha256": sha256_file(path),
        "thomas": analytic.get("thomas"),
        "schwarzschildDeSitter": analytic.get("schwarzschildDeSitter"),
    }


def _file_matches(path_value: Any, expected_sha256: Any) -> bool:
    if not isinstance(path_value, str) or not isinstance(expected_sha256, str):
        return False
    path = Path(path_value)
    return path.is_file() and sha256_file(path) == expected_sha256


def _git_value(root: Path, *arguments: str) -> str | None:
    if not (root / ".git").exists():
        return None
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        text=True, capture_output=True, check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def _git_archive_sha256(root: Path) -> str | None:
    if not (root / ".git").exists():
        return None
    process = subprocess.Popen(
        ["git", "-C", str(root), "archive", "--format=tar", "HEAD"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    digest = hashlib.sha256()
    for block in iter(lambda: process.stdout.read(1 << 20), b""):
        digest.update(block)
    _, stderr = process.communicate()
    return digest.hexdigest() if process.returncode == 0 and not stderr else None


def _all_manifest_files_match(
    root: Path, manifest: dict[str, Any]
) -> bool:
    return bool(manifest) and all(
        isinstance(relative, str)
        and isinstance(expected, str)
        and _file_matches(str(root / relative), expected)
        for relative, expected in manifest.items()
    )


def readback_memory_bound(binary: Path, out_dir: Path) -> dict[str, Any]:
    accepted_readback = out_dir / "accepted_readback_size_probe.json"
    accepted_image = out_dir / "accepted_readback_size_probe.png"
    accepted_command = [
        str(binary),
        "--width", "1", "--height", "8",
        "--metric", "schwarzschild", "--spin", "0",
        "--bh-mass", f"{MASS_KG:.17g}",
        "--camX", "12", "--camY", "0", "--camZ", "0",
        "--observer-worldline", "static",
        "--observer-shutter", "rolling",
        "--observer-shutter-proper-seconds", "1e-6",
        "--observer-shutter-samples", "16",
        "--observer-row-delay-proper-seconds", "1e-9",
        "--observer-worldline-readback", str(accepted_readback),
        "--presentation-mode", "scientific", "--look", "linear",
        "--realism-profile", "physical", "--background", "off",
        "--disk-mode", "thin", "--output", str(accepted_image),
    ]
    run(accepted_command, log=out_dir / "accepted_readback_size_probe.log")
    accepted = load_json(accepted_readback)
    accepted_size = accepted_readback.stat().st_size
    accepted_events = len(accepted.get("events", []))

    readback = out_dir / "oversized_readback_must_not_exist.json"
    readback.unlink(missing_ok=True)
    image = out_dir / "oversized_readback_must_not_render.png"
    command = [
        str(binary),
        "--width", "1", "--height", "513",
        "--metric", "schwarzschild", "--spin", "0",
        "--bh-mass", f"{MASS_KG:.17g}",
        "--camX", "12", "--camY", "0", "--camZ", "0",
        "--observer-worldline", "static",
        "--observer-shutter", "rolling",
        "--observer-shutter-proper-seconds", "1e-6",
        "--observer-shutter-samples", "16",
        "--observer-row-delay-proper-seconds", "1e-9",
        "--observer-worldline-readback", str(readback),
        "--presentation-mode", "scientific", "--look", "linear",
        "--realism-profile", "physical", "--background", "off",
        "--disk-mode", "thin", "--output", str(image),
    ]
    completed = run_expected_failure(
        command, log=out_dir / "oversized_readback_rejection.log"
    )
    checks = {
        "successful_probe_records_declared_hard_limits":
            accepted.get("serializedJSONHardLimitBytes") == 32 * 1024 * 1024
            and accepted.get("diagnosticReadbackEventCap") == 8_192,
        "successful_probe_actual_serialized_bytes_are_bounded":
            accepted_events == 128
            and accepted_size <= 32 * 1024 * 1024
            and accepted_size / accepted_events <= 4_096,
        "exit_code_is_cli_rejection": completed.returncode == 2,
        "event_cap_is_reported": "limited to 8192 events" in completed.stdout,
        "estimated_json_ceiling_is_reported":
            "estimated JSON ceiling 32 MiB" in completed.stdout
            and "4096 bytes/event" in completed.stdout,
        "serialized_hard_limit_is_present_in_production_source":
            "serialized JSON exceeds the 32 MiB hard limit" in (
                ROOT / "Blackhole/Sources/Render/Core/RenderSetup.swift"
            ).read_text(encoding="utf-8"),
        "no_readback_was_written": not readback.exists(),
        "no_render_was_written": not image.exists(),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "acceptedProbeEvents": accepted_events,
        "acceptedProbeSerializedBytes": accepted_size,
        "acceptedProbeBytesPerEvent": accepted_size / max(accepted_events, 1),
        "requestedEvents": 513 * 16,
        "declaredEventCap": 8_192,
        "declaredEstimatedJSONCeilingMiB": 32,
        "returnCode": completed.returncode,
    }


def external_gyoto(
    path: Path | None, current_product: dict[str, Any]
) -> dict[str, Any]:
    if path is None:
        return {
            "provided": False,
            "passed": False,
            "status": "NOT-EVALUATED",
            "note": "required: pass --gyoto-report to bind fresh external evidence",
        }
    report = load_json(path)
    production = report.get("productionComparison", {})
    manifest = report.get("manifest", {})
    project = manifest.get("project", {})
    gyoto = manifest.get("gyoto", {})
    harness = manifest.get("harness", {})
    compile_command = harness.get("compileCommand", [])
    gyoto_roots = [
        Path(argument[2:]).parent
        for argument in compile_command
        if isinstance(argument, str) and argument.startswith("-I")
        and (Path(argument[2:]).parent / ".git").exists()
    ]
    gyoto_root = gyoto_roots[0] if gyoto_roots else Path("/__missing_gyoto__")
    expected_commit = "cedb8e5e77f2ae7e39cdec131e49ce9a71897f99"
    expected_tree = "861a634ec627ff97361254a761e58814391d3357"
    readback_path = Path(str(production.get("readback", "")))
    readback = load_json(readback_path) if readback_path.is_file() else {}
    pair = readback.get("rendererProductPair", {})
    gates = {
        "report_passed":
            report.get("passed") is True and report.get("status") == "PASS-SCOPED",
        "production_attitude_gate_passed":
            production.get("passed") is True
            and production.get("gates", {}).get(
                "production_attitude_matches_gyoto"
            ) is True,
        "production_readback_hash_is_self_consistent":
            readback_path.is_file()
            and production.get("readbackSha256") == sha256_file(readback_path)
            and project.get("productionReadbackSha256")
                == sha256_file(readback_path),
        "readback_is_bound_to_current_product_manifest":
            pair.get("policy") == "adjacent-sha256-manifest-v1"
            and pair.get("manifestSHA256") == current_product["manifestSHA256"]
            and pair.get("metalLibrarySHA256")
                == current_product["metalLibrarySHA256"],
        "gyoto_source_is_pinned_and_clean":
            gyoto.get("commit") == expected_commit
            and gyoto.get("trackedWorktreeClean") is True,
        "gyoto_live_source_tree_is_pinned_and_clean":
            _git_value(gyoto_root, "rev-parse", "HEAD") == expected_commit
            and _git_value(gyoto_root, "rev-parse", "HEAD^{tree}")
                == expected_tree
            and _git_value(
                gyoto_root, "status", "--porcelain", "--untracked-files=no"
            ) == "",
        "gyoto_live_archive_and_relevant_source_hashes_match":
            _git_archive_sha256(gyoto_root)
                == gyoto.get("localUncompressedGitArchiveTarSha256")
            and _file_matches(
                str(gyoto_root / "lib/KerrBL.C"),
                gyoto.get("kerrBLSourceSha256"),
            )
            and _file_matches(
                str(gyoto_root / "include/GyotoKerrBL.h"),
                gyoto.get("kerrBLHeaderSha256"),
            ),
        "gyoto_harness_and_core_binary_hashes_match_files":
            _file_matches(harness.get("source"), harness.get("sourceSha256"))
            and _file_matches(harness.get("binary"), harness.get("binarySha256"))
            and _file_matches(
                harness.get("coreLibrary"), harness.get("coreLibrarySha256")
            )
            and _file_matches(
                harness.get("kerrObject"), harness.get("kerrObjectSha256")
            ),
        "benchmark_and_reference_script_hashes_match_current_source":
            project.get("trajectoryBenchmarkScriptSha256")
                == sha256_file(ROOT / "scripts/benchmark_observer_worldline_gyoto.py")
            and project.get("eventBenchmarkReuseScriptSha256")
                == sha256_file(ROOT / "scripts/benchmark_observer_gyoto.py")
            and project.get("worldlineReferenceScriptSha256")
                == sha256_file(ROOT / "scripts/validate_observer_worldline_reference.py"),
    }
    passed = all(gates.values()) and (
        report.get("passed") is True
    )
    return {
        "provided": True,
        "passed": passed,
        "gates": gates,
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "status": report.get("status"),
        "productionComparison": production,
        "externalCases": report.get("cases"),
        "claimBoundary": report.get("claimBoundary"),
    }


def external_motion4d(
    path: Path | None, current_product: dict[str, Any]
) -> dict[str, Any]:
    if path is None:
        return {
            "provided": False,
            "passed": False,
            "status": "NOT-EVALUATED",
            "note": "required: pass --motion4d-report to bind production Fermi-Walker evidence",
        }
    report = load_json(path)
    production = report.get("production", {})
    project = report.get("project", {})
    static_manifest = report.get("staticManifest", {})
    static_external = static_manifest.get("external", {})
    external_manifest_path = Path(str(report.get("externalBuildManifest", "")))
    external_manifest = (
        load_json(external_manifest_path)
        if external_manifest_path.is_file() else {}
    )
    external_source = external_manifest.get("source", {})
    external_harness = external_manifest.get("harness", {})
    external_motion4d = external_manifest.get("motion4d", {})
    external_gsl = external_manifest.get("gsl", {})
    source_root = Path(str(external_source.get("source", "/__missing_motion4d__")))
    clone_root = Path(str(external_source.get("clone", "/__missing_motion4d_clone__")))
    expected_commit = "77c9b0787ef9bfeffbba144e57e6c2a45e2c99c7"
    expected_tree = "34662da5326d26736a627d6065e4100739a54061"
    expected_archive = "425f406bdc46fa73a37f37049fa0771a568d4eb39ae5a104cae8685af1f36757"
    cases = report.get("cases", [])
    by_name = {
        case.get("name"): case for case in cases if isinstance(case, dict)
    }
    accelerated_names = (
        "schwarz_accelerated_omega0p004_fermi_walker",
        "kerr_p0p7_accelerated_omega0p004_fermi_walker",
    )
    accelerated = [by_name.get(name, {}) for name in accelerated_names]
    readback_pairs: list[dict[str, Any]] = []
    readback_hashes_ok = True
    for case in cases:
        readback_path = Path(str(case.get("productionReadback", "")))
        if not readback_path.is_file():
            readback_hashes_ok = False
            continue
        readback_hashes_ok = readback_hashes_ok and (
            sha256_file(readback_path) == case.get("productionReadbackSha256")
        )
        readback_pairs.append(
            load_json(readback_path).get("rendererProductPair", {})
        )
    gates = {
        "report_passed":
            report.get("passed") is True and report.get("status") == "PASS-SCOPED",
        "current_binary_and_metallib_are_bound":
            production.get("binary", {}).get("sha256")
                == current_product["binarySHA256"]
            and production.get("metallib", {}).get("sha256")
                == current_product["metalLibrarySHA256"],
        "all_production_readback_hashes_match":
            readback_hashes_ok and len(readback_pairs) == len(cases) > 0,
        "all_readbacks_bind_current_product_manifest":
            bool(readback_pairs)
            and all(
                pair.get("policy") == "adjacent-sha256-manifest-v1"
                and pair.get("manifestSHA256") == current_product["manifestSHA256"]
                and pair.get("metalLibrarySHA256")
                    == current_product["metalLibrarySHA256"]
                for pair in readback_pairs
            ),
        "schwarzschild_and_kerr_accelerated_fermi_walker_match_motion4d":
            all(
                case.get("passed") is True
                and case.get("transport") == "fermi-walker"
                and case.get("gates", {}).get(
                    "production_attitude_matches_motion4d"
                ) is True
                and case.get("gates", {}).get(
                    "production_covariant_acceleration_matches_motion4d_get_a_tau"
                ) is True
                for case in accelerated
            ),
        "motion4d_source_commit_is_pinned":
            report.get("independence", {}).get("pinnedCommit")
                == expected_commit
            and static_external.get("commit") == expected_commit
            and static_external.get("tree") == expected_tree
            and static_external.get("gitArchiveSha256") == expected_archive,
        "external_build_manifest_is_hash_bound":
            external_manifest_path.is_file()
            and sha256_file(external_manifest_path)
                == report.get("externalBuildManifestSha256")
            and external_manifest.get("schema")
                == "gargantua.motion4d-external-build.v1",
        "motion4d_live_clone_and_archive_are_pinned":
            _git_value(clone_root, "rev-parse", "HEAD") == expected_commit
            and _git_value(clone_root, "rev-parse", "HEAD^{tree}")
                == expected_tree
            and _git_value(
                clone_root, "status", "--porcelain", "--untracked-files=no"
            ) == ""
            and external_source.get("archiveSha256") == expected_archive
            and _file_matches(
                external_source.get("archive"), expected_archive
            ),
        "motion4d_extracted_relevant_sources_match_hardcoded_manifest":
            external_source.get("commit") == expected_commit
            and external_source.get("tree") == expected_tree
            and external_source.get("relevantSourceSha256")
                == static_external.get("relevantSourceSha256")
            and _all_manifest_files_match(
                source_root, static_external.get("relevantSourceSha256", {})
            ),
        "motion4d_harness_library_and_dependencies_match_files":
            _file_matches(
                external_harness.get("source"),
                external_harness.get("sourceSha256"),
            )
            and _file_matches(
                external_harness.get("binary"),
                external_harness.get("binarySha256"),
            )
            and _file_matches(
                external_motion4d.get("library"),
                external_motion4d.get("librarySha256"),
            )
            and _file_matches(
                external_gsl.get("sourceArchive"),
                external_gsl.get("sourceSha256"),
            )
            and _file_matches(
                external_gsl.get("library"),
                external_gsl.get("librarySha256"),
            )
            and _file_matches(
                external_gsl.get("cblasLibrary"),
                external_gsl.get("cblasLibrarySha256"),
            ),
        "motion4d_benchmark_and_harness_sources_match_current_tree":
            project.get("benchmarkScriptSha256")
                == sha256_file(ROOT / "scripts/benchmark_observer_worldline_motion4d.py")
            and project.get("harnessSourceSha256")
                == sha256_file(ROOT / "scripts/motion4d_worldline_harness.cpp")
            and static_manifest.get("adapter", {}).get("sha256")
                == sha256_file(ROOT / "scripts/motion4d_worldline_harness.cpp"),
    }
    return {
        "provided": True,
        "passed": all(gates.values()),
        "gates": gates,
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "status": report.get("status"),
        "acceleratedCases": accelerated,
        "promotion": report.get("promotion"),
        "knownBlockers": report.get("knownBlockers"),
    }


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    try:
        binary = build_binary(args)
    except RuntimeError as error:
        detail = str(error)
        host_markers = (
            "DARWIN_USER_CACHE_DIR",
            "DVTFilePathFSEvents: Failed to start fs event stream",
            "Unable to reach MTLCompilerService",
            "Connection init failed at lookup with error 141",
        )
        host_blocked = (
            "command failed (-6)" in detail
            and any(marker in detail for marker in host_markers)
        )
        if not host_blocked:
            raise
        report = {
            "schema": "observer_apparent_rotation_validation_v1",
            "status": "BLOCKED-HOST-INFRASTRUCTURE",
            "passed": False,
            "scientificPromotion": False,
            "ticket": "OBS-APPARENT-ROT-1",
            "codeValidationExecuted": False,
            "blocker": {
                "kind": "macos-user-session-service-unavailable",
                "detail": detail,
                "recovery": (
                    "log out and back in or reboot macOS, then rerun the exact "
                    "validator; do not treat this report as physics evidence"
                ),
            },
        }
        report_path = (
            args.out_dir / "observer_apparent_rotation_validation.json"
        )
        write_json(report_path, report)
        print(json.dumps({
            "status": report["status"],
            "report": str(report_path),
            "sha256": sha256_file(report_path),
            "codeValidationExecuted": False,
        }, indent=2, sort_keys=True))
        return 2
    product = validate_product_pair(binary)
    algebra = algebra_and_mutation_checks()
    isolation = validate_source_isolation()
    scalar = scalar_reference(args.out_dir)
    readback_bound = readback_memory_bound(binary, args.out_dir)

    # Configured roll belongs to both the transported and instantaneous
    # reference frames.  At tau=0 it must not create fictitious holonomy, while
    # the physical disk normal retains its screen position angle.
    roll_degrees = 23.0
    identity_run = render_case(
        binary, args.out_dir, "configured_roll_identity",
        metric_name="schwarzschild", spin=0.0,
        mode="circular-prograde", tau_open_m=0.0,
        roll_degrees=roll_degrees,
    )
    identity_event = identity_run["readback"]["apparentRotationEvents"][0]
    identity_r = tuple(float(value) for value in identity_event[
        "transportedAxesInReferenceBasisRowMajor"
    ])
    identity_expected: Matrix3 = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    identity_checks = {
        "relative_rotation_is_identity": matrix_max_delta(identity_r, identity_expected) <= 2.0e-12,
        "no_fictitious_view_rotation":
            abs(float(identity_event["viewMisalignmentRadians"])) <= 2.0e-12,
        "configured_roll_sets_disk_normal_pa": abs(
            float(identity_event["equatorialDiskNormalPositionAngleRadians"])
            - math.radians(roll_degrees)
        ) <= 2.0e-12,
        "terminal_ledger_complete": terminal_ledger_ok(identity_run["metadata"], 1),
    }
    identity_report = {
        "passed": all(identity_checks.values()),
        "checks": identity_checks,
        "configuredRollDegrees": roll_degrees,
        "event": identity_event,
    }

    multi_event_run = render_case(
        binary, args.out_dir, "multi_event_local_error_reconstruction",
        metric_name="kerr", spin=0.7,
        mode="accelerated", tau_open_m=0.25,
        duration_m=4.0, shutter_samples=8,
        transport_step_m=0.05,
    )
    multi_event_report = analyze_multi_event_diagnostics(multi_event_run)
    multi_event_report["terminalLedgerComplete"] = terminal_ledger_ok(
        multi_event_run["metadata"], 8
    )
    multi_event_report["passed"] = (
        multi_event_report["passed"]
        and multi_event_report["terminalLedgerComplete"]
    )

    orbit_reports: dict[str, Any] = {}
    orbit_runs: dict[str, dict[str, Any]] = {}
    for case in ORBIT_CASES:
        period_m, holonomy = orbit_quantities(case.spin, case.direction)
        result = render_case(
            binary, args.out_dir, case.name,
            metric_name=case.metric,
            spin=case.spin,
            mode=orbit_mode(case.spin, case.direction),
            tau_open_m=period_m,
            transport_step_m=0.05,
        )
        orbit_runs[case.name] = result
        orbit_reports[case.name] = analyze_production_case(case, result, holonomy)

    # Three requested maximum steps correspond to refined production steps
    # h/2 = 0.10, 0.05, 0.025 M.  Compare the same endpoint matrix directly.
    convergence_runs: dict[float, dict[str, Any]] = {}
    schwarzschild_plus = ORBIT_CASES[0]
    period_m, _ = orbit_quantities(0.0, +1)
    for step in (0.20, 0.10):
        convergence_runs[step] = render_case(
            binary, args.out_dir, f"transport_h{step:.2f}".replace(".", "p"),
            metric_name="schwarzschild", spin=0.0,
            mode="circular-prograde", tau_open_m=period_m,
            transport_step_m=step,
        )
    convergence_runs[0.05] = orbit_runs[schwarzschild_plus.name]

    def host_matrix(result: dict[str, Any]) -> Matrix3:
        event = result["readback"]["apparentRotationEvents"][0]
        return tuple(float(value) for value in event[
            "transportedAxesInReferenceBasisRowMajor"
        ])  # type: ignore[return-value]

    coarse_delta = rotation_distance(host_matrix(convergence_runs[0.20]), host_matrix(convergence_runs[0.10]))
    fine_delta = rotation_distance(host_matrix(convergence_runs[0.10]), host_matrix(convergence_runs[0.05]))
    coarse_component_delta = matrix_max_delta(
        host_matrix(convergence_runs[0.20]), host_matrix(convergence_runs[0.10])
    )
    fine_component_delta = matrix_max_delta(
        host_matrix(convergence_runs[0.10]), host_matrix(convergence_runs[0.05])
    )
    plateau = max(coarse_component_delta, fine_component_delta) <= 1.0e-10
    convergence_checks = {
        "all_internal_step_halving_gates_pass": all(
            float(result["metadata"].get(
                "observerWorldlineTransportRefinementMax", math.inf
            )) <= 2.0e-6
            for result in convergence_runs.values()
        ),
        "same_terminal_ledger": len({
            json.dumps(result["metadata"].get("observerWorldlineTerminalCounts"), sort_keys=True)
            for result in convergence_runs.values()
        }) == 1,
        "matrix_refines_or_is_at_roundoff_plateau": plateau or (
            fine_component_delta <= coarse_component_delta
            and coarse_component_delta / max(fine_component_delta, 1.0e-300) >= 6.0
        ),
    }
    convergence_report = {
        "passed": all(convergence_checks.values()),
        "checks": convergence_checks,
        "requestedMaximumStepM": [0.20, 0.10, 0.05],
        "uploadedRefinedMaximumStepM": [0.10, 0.05, 0.025],
        "coarseToMediumSO3DistanceRadians": coarse_delta,
        "mediumToFineSO3DistanceRadians": fine_delta,
        "coarseToMediumMatrixMaxAbs": coarse_component_delta,
        "mediumToFineMatrixMaxAbs": fine_component_delta,
        "roundoffPlateau": plateau,
        "observedRatio": None if plateau else (
            coarse_component_delta / max(fine_component_delta, 1.0e-300)
        ),
        "note": "No formal order is claimed when both deltas are below the declared plateau.",
    }

    # Diagnostic readback compiles an extra Metal kernel and performs an
    # opt-in synchronization, but it must not modify the schedule, primary
    # trace, physical radiance, or presentation bytes.
    invariant_off = render_case(
        binary, args.out_dir, "readback_invariance_off",
        metric_name="schwarzschild", spin=0.0,
        mode="circular-prograde", tau_open_m=2.0,
        readback=False, raw_radiance=True,
    )
    invariant_on = render_case(
        binary, args.out_dir, "readback_invariance_on",
        metric_name="schwarzschild", spin=0.0,
        mode="circular-prograde", tau_open_m=2.0,
        readback=True, raw_radiance=True,
    )
    invariance_checks = {
        "raw_radiance_byte_identical": invariant_off["rawSHA256"] == invariant_on["rawSHA256"],
        "png_byte_identical": invariant_off["imageSHA256"] == invariant_on["imageSHA256"],
        "terminal_ledger_identical":
            invariant_off["metadata"].get("observerWorldlineTerminalCounts")
            == invariant_on["metadata"].get("observerWorldlineTerminalCounts"),
        "normal_metadata_rotation_summary_identical":
            invariant_off["metadata"].get("observerApparentRotation")
            == invariant_on["metadata"].get("observerApparentRotation"),
        "direct_worldline_collision_buffer_is_explicitly_elided":
            "collision buffer elided" in invariant_off["logText"]
            and "collision buffer elided" in invariant_on["logText"],
    }
    invariance_report = {
        "passed": all(invariance_checks.values()),
        "checks": invariance_checks,
        "readbackOff": {
            "imageSHA256": invariant_off["imageSHA256"],
            "rawRadianceSHA256": invariant_off["rawSHA256"],
        },
        "readbackOn": {
            "imageSHA256": invariant_on["imageSHA256"],
            "rawRadianceSHA256": invariant_on["rawSHA256"],
            "readbackSHA256": invariant_on["readbackSHA256"],
        },
        "collisionBufferScope": "not allocated by the direct-HDR observer-worldline trace; terminal ledgers are compared instead",
    }

    euclidean_mutation_detected = all(
        float(report["euclideanDotCorruptionSO3Residual"]) > 1.0e-3
        for report in orbit_reports.values()
    )
    mutation_checks = dict(algebra["checks"])
    mutation_checks["euclidean_coordinate_dot_mutation_detected"] = euclidean_mutation_detected
    mutations = {
        "passed": all(mutation_checks.values()),
        "checks": mutation_checks,
        "note": "transpose and abs-angle mutations remain SO(3), so signed analytic matrix comparison—not Gram residual alone—must reject them",
    }

    gyoto = external_gyoto(args.gyoto_report, product)
    motion4d = external_motion4d(args.motion4d_report, product)
    top_checks = {
        "release_product_pair_is_current_and_safe": product["passed"],
        "independent_algebra_and_mutations": mutations["passed"],
        "host_fields_are_isolated_from_packed_and_metal_abi": isolation["passed"],
        "scalar_thomas_and_schwarzschild_reference": scalar["passed"],
        "configured_roll_identity": identity_report["passed"],
        "multi_event_local_error_and_checkpoint_reconstruction":
            multi_event_report["passed"],
        "all_schwarzschild_and_signed_kerr_orbits": all(
            report["passed"] for report in orbit_reports.values()
        ),
        "transport_matrix_refinement": convergence_report["passed"],
        "readback_has_exactly_zero_render_effect": invariance_report["passed"],
        "diagnostic_readback_memory_is_bounded": readback_bound["passed"],
        "required_external_gyoto_evidence":
            gyoto["provided"] and gyoto["passed"],
        "required_external_motion4d_fermi_walker_evidence":
            motion4d["provided"] and motion4d["passed"],
    }
    passed = all(top_checks.values())
    report = {
        "schema": "observer_apparent_rotation_validation_v1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "scientificPromotion": False,
        "ticket": "OBS-APPARENT-ROT-1",
        "generatedAtUTC": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(),
        "platform": {
            "python": platform.python_version(),
            "machine": platform.machine(),
            "system": platform.platform(),
        },
        "checks": top_checks,
        "product": product,
        "algebraAndMutations": mutations,
        "sourceIsolation": isolation,
        "scalarReference": scalar,
        "configuredRollIdentity": identity_report,
        "productionCircularOrbitCases": orbit_reports,
        "transportConvergence": convergence_report,
        "readbackRenderInvariance": invariance_report,
        "diagnosticReadbackMemoryBound": readback_bound,
        "multiEventLocalErrorReconstruction": multi_event_report,
        "externalGyoto": gyoto,
        "externalMotion4D": motion4d,
        "scopeLimitations": [
            "R is observer-attitude holonomy relative to a declared local coordinate-seed gauge, not rotation of the black-hole spacetime.",
            "The principal SO(3) angle is in [0,pi] and is not an accumulated precession counter.",
            "Equatorial -partial_theta is reported as disk +z normal and is not silently re-labelled as a signed Kerr spin vector.",
            "Fast-light freezes the admitted intrinsic source across shutter events; a canonical intrinsic-source identity digest is not yet implemented and metadata says so.",
            "No slow-light source evolution, horizon-regular observer crossing, or image-level external Kerr comparison is promoted by this gate.",
        ],
    }
    report_path = args.out_dir / "observer_apparent_rotation_validation.json"
    write_json(report_path, report)
    print(json.dumps({
        "status": report["status"],
        "report": str(report_path),
        "sha256": sha256_file(report_path),
        "checks": top_checks,
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
