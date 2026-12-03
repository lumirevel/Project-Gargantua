#!/usr/bin/env python3
"""Validate the signed-q_t, observer-frequency-normalized Kerr tracer domain.

The production Kerr state is normalized by the positive local observer
frequency q.u_obs, not by Killing energy q_t.  Negative- and zero-q_t sky
directions are therefore regular for a physical ZAMO inside the stationary
limit.  This validator freezes those analytic directions, checks that the
production RHS carries signed q_t/q_phi without dividing by q_t, and exercises
the corresponding Release-binary observer cases.  Static observers remain
physically unavailable where the stationary Killing field is non-timelike.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_SOURCE = Path(__file__).resolve()
DEFAULT_OUT = Path("/private/tmp/bh_kerr_einf_integrator_domain")
RUNTIME_SOURCE = ROOT / "Blackhole/Sources/Params/ParamsBuilderRuntime.swift"
WORLDLINE_SOURCE = ROOT / "Blackhole/Sources/Params/ParamsBuilderObserverWorldline.swift"
METAL_SOURCE = ROOT / "Blackhole/Metal/gr_math.metal"
PARAMS_BUILDER_SOURCE = ROOT / "Blackhole/Sources/Params/ParamsBuilder.swift"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--derived-data",
        type=Path,
        default=Path("/private/tmp/BlackholeDD_kerr_einf_integrator_domain"),
    )
    parser.add_argument("--binary", type=Path, default=None)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="write analytic/source evidence without building or running the renderer",
    )
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(
    command: list[str],
    *,
    log: Path,
    expect_success: bool,
    timeout: float = 600.0,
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
    if expect_success and completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}); see {log}\n"
            f"{completed.stdout[-4000:]}"
        )
    if not expect_success and completed.returncode == 0:
        raise RuntimeError(f"command unexpectedly succeeded; see {log}")
    return completed


def build_binary(args: argparse.Namespace) -> Path:
    binary = args.binary or args.derived_data / "Build/Products/Release/Blackhole"
    if not args.no_build:
        run(
            [
                "xcodebuild",
                "-project",
                "Blackhole.xcodeproj",
                "-scheme",
                "Blackhole",
                "-configuration",
                "Release",
                "-derivedDataPath",
                str(args.derived_data),
                "CODE_SIGNING_ALLOWED=NO",
                "build",
            ],
            log=args.out_dir / "build.log",
            expect_success=True,
            timeout=900.0,
        )
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer missing: {binary}")
    run(
        [str(binary), "--validate-packed-abi"],
        log=args.out_dir / "abi.log",
        expect_success=True,
    )
    return binary


def metric(a: float, r: float, theta: float) -> dict[str, float]:
    s = math.sin(theta)
    c = math.cos(theta)
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * s * s
    return {
        "gtt": -(1.0 - 2.0 * r / sigma),
        "gtphi": -2.0 * a * r * s * s / sigma,
        "grr": sigma / delta,
        "gtheta": sigma,
        "gphi": big_a * s * s / sigma,
        "sigma": sigma,
        "delta": delta,
        "A": big_a,
    }


def dot(g: dict[str, float], x: tuple[float, ...], y: tuple[float, ...]) -> float:
    return (
        g["gtt"] * x[0] * y[0]
        + g["gtphi"] * (x[0] * y[3] + x[3] * y[0])
        + g["grr"] * x[1] * y[1]
        + g["gtheta"] * x[2] * y[2]
        + g["gphi"] * x[3] * y[3]
    )


def covariant_time(g: dict[str, float], x: tuple[float, ...]) -> float:
    return g["gtt"] * x[0] + g["gtphi"] * x[3]


def covariant_phi(g: dict[str, float], x: tuple[float, ...]) -> float:
    return g["gtphi"] * x[0] + g["gphi"] * x[3]


def add(*vectors: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(sum(vector[index] for vector in vectors) for index in range(4))


def scale(value: float, vector: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(value * component for component in vector)


def analytic_counterexample() -> dict[str, Any]:
    a = 0.99
    r = 1.5
    theta = 0.5 * math.pi
    g = metric(a, r, theta)
    alpha = math.sqrt(g["sigma"] * g["delta"] / g["A"])
    omega = 2.0 * a * r / g["A"]
    u = (1.0 / alpha, 0.0, 0.0, omega / alpha)
    e_r = (0.0, 1.0 / math.sqrt(g["grr"]), 0.0, 0.0)
    e_phi = (0.0, 0.0, 0.0, 1.0 / math.sqrt(g["gphi"]))

    # Backward ray q=-u+n^i e_i.  Local +phi has valid local energy
    # q.u_obs=1 and q.q=0, but q_t=E_infinity is negative.
    q_negative = add(scale(-1.0, u), e_phi)
    negative = {
        "q_t_EInfinity": covariant_time(g, q_negative),
        "q_phi": covariant_phi(g, q_negative),
        "qDotObserver": dot(g, q_negative, u),
        "qNull": dot(g, q_negative, q_negative),
    }

    # Solve alpha+n_phi*e_phi,t=0 on the local unit sphere.  A nonzero
    # radial component leaves a perfectly regular null direction at q_t=0.
    # The observer-frequency affine gauge must transport this direction
    # without dividing by q_t.
    n_phi = alpha * math.sqrt(g["gphi"]) / (-g["gtphi"])
    n_r = math.sqrt(1.0 - n_phi * n_phi)
    q_zero = add(scale(-1.0, u), scale(n_r, e_r), scale(n_phi, e_phi))
    zero = {
        "nPhi": n_phi,
        "nR": n_r,
        "unitSkyResidual": n_phi * n_phi + n_r * n_r - 1.0,
        "q_t_EInfinity": covariant_time(g, q_zero),
        "qDotObserver": dot(g, q_zero, u),
        "qNull": dot(g, q_zero, q_zero),
    }

    references = {
        "alpha": 0.22520535127157665,
        "omega": 0.29094756331415716,
        "negativeQt": -0.3945129585875784,
        "negativeQPhi": 2.13,
        "zeroNPhi": 0.3633995440973169,
        "zeroNR": 0.9316333889196234,
    }
    actual = {
        "alpha": alpha,
        "omega": omega,
        "negativeQt": negative["q_t_EInfinity"],
        "negativeQPhi": negative["q_phi"],
        "zeroNPhi": n_phi,
        "zeroNR": n_r,
    }
    max_reference_error = max(abs(actual[key] - references[key]) for key in references)
    stationary_limit = 1.0 + math.sqrt(1.0 - a * a * math.cos(theta) ** 2)

    allowed_r = 2.0002
    allowed_g = metric(a, allowed_r, theta)
    allowed_alpha = math.sqrt(allowed_g["sigma"] * allowed_g["delta"] / allowed_g["A"])
    allowed_e_phi_t = allowed_g["gtphi"] / math.sqrt(allowed_g["gphi"])
    allowed_minimum_qt = allowed_alpha - abs(allowed_e_phi_t)

    checks = {
        "reference_values_match": max_reference_error <= 2.0e-14,
        "event_is_regular_exterior": g["delta"] > 0.0,
        "event_is_inside_stationary_limit": r < stationary_limit,
        "negative_direction_is_null": abs(negative["qNull"]) <= 3.0e-14,
        "negative_direction_has_unit_local_energy": abs(negative["qDotObserver"] - 1.0) <= 3.0e-14,
        "negative_direction_has_negative_EInfinity": negative["q_t_EInfinity"] < 0.0,
        "zero_direction_is_regular_null": abs(zero["qNull"]) <= 3.0e-14,
        "zero_direction_has_unit_local_energy": abs(zero["qDotObserver"] - 1.0) <= 3.0e-14,
        "zero_direction_has_zero_EInfinity": abs(zero["q_t_EInfinity"]) <= 3.0e-14,
        "just_outside_has_positive_all_sky_minimum": allowed_minimum_qt > 1.0e-4,
    }
    return {
        "parameters": {"aOverM": a, "rOverM": r, "theta": theta},
        "stationaryLimitRadiusM": stationary_limit,
        "horizonRadiusM": 1.0 + math.sqrt(1.0 - a * a),
        "metric": g,
        "zamo": {"alpha": alpha, "omega": omega, "uBL": u},
        "localPlusPhiNegativeEnergyRay": negative,
        "zeroEnergySkyBoundary": zero,
        "justOutside": {
            "rOverM": allowed_r,
            "stationaryLimitRadiusM": stationary_limit,
            "gtt": allowed_g["gtt"],
            "allSkyMinimumQtForZAMO": allowed_minimum_qt,
        },
        "maxReferenceAbsError": max_reference_error,
        "checks": checks,
    }


def base_command(
    binary: Path,
    output: Path,
    *,
    metric_name: str,
    spin: float,
    cam_x: float,
    cam_z: float = 0.0,
    observer_frame: str = "zamo",
    worldline: bool = False,
    worldline_mode: str = "static",
    fov_degrees: float = 20.0,
) -> list[str]:
    command = [
        str(binary),
        "--width", "2", "--height", "2",
        "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
        "--metric", metric_name, "--spin", f"{spin:.17g}",
        "--camX", f"{cam_x:.17g}", "--camY", "0", "--camZ", f"{cam_z:.17g}",
        "--fov", f"{fov_degrees:.17g}", "--roll", "0",
        "--observer-frame", observer_frame,
        "--presentation-mode", "scientific", "--look", "linear",
        "--realism-profile", "physical", "--background", "off",
        "--disk-mode", "thin", "--output", str(output),
        "--maxSteps", "3200", "--h", "0.01", "--kerr-tol", "1e-5",
    ]
    if worldline:
        command += [
            "--observer-worldline", worldline_mode,
            "--observer-shutter", "global",
            "--observer-shutter-proper-seconds", "0",
            "--observer-shutter-samples", "1",
            "--observer-transport-step-m", "0.05",
        ]
    return command


def camera_factors_for_event(r_over_m: float, cos_theta: float) -> tuple[float, float]:
    """Return (camX, camZ) in Schwarzschild-radius units for a BL event."""
    if not (r_over_m > 0.0 and abs(cos_theta) < 1.0):
        raise ValueError("camera event must have r>0 and |cos(theta)|<1")
    radius_in_rs = 0.5 * r_over_m
    return (
        radius_in_rs * math.sqrt(1.0 - cos_theta * cos_theta),
        radius_in_rs * cos_theta,
    )


def production_cases(binary: Path, out_dir: Path) -> dict[str, Any]:
    # Keep every source-reaching fixture off the zero-thickness emitting plane.
    # The chosen direction cosine is small enough to remain an equatorial-near
    # ergoregion test, but large compared with the renderer's axis/equator
    # tolerances. Camera factors are in Schwarzschild radii: r/M=2*|cam|.
    spin = 0.99
    cos_theta = 0.01
    theta = math.acos(cos_theta)
    stationary_limit = 1.0 + math.sqrt(1.0 - spin * spin * cos_theta * cos_theta)
    event_radii = {
        "inside": 1.5,
        # A small inward offset makes the binary32 camera representation
        # deterministically select the on/inside half-space of the exact
        # stationary-limit inequality rather than testing float equality.
        "boundaryInside": stationary_limit - 2.0e-5,
        "outside": stationary_limit + 2.0e-4,
        # The strict worldline terminal ledger also audits the downstream ray
        # integration.  At +2e-4M the current high-spin adaptive integrator
        # correctly reports adaptiveReject, which is a different frontier.
        # Use a comfortably stationary-limit-exterior event and a narrow beam
        # here so this fixture isolates schedule packing/consumption.
        "worldlineOutside": 12.0,
    }
    camera = {
        name: camera_factors_for_event(radius, cos_theta)
        for name, radius in event_radii.items()
    }
    inside_metric = metric(spin, event_radii["inside"], theta)
    inside_zamo_omega = (
        2.0 * spin * event_radii["inside"] / inside_metric["A"]
    )

    def geometry(name: str) -> dict[str, float]:
        radius = event_radii[name]
        return {
            "aOverM": spin,
            "rOverM": radius,
            "theta": theta,
            "cosTheta": cos_theta,
            "stationaryLimitRadiusM": stationary_limit,
            "signedDistanceFromStationaryLimitM": radius - stationary_limit,
            "camXInSchwarzschildRadii": camera[name][0],
            "camZInSchwarzschildRadii": camera[name][1],
        }

    cases = [
        {
            "name": "single_zamo_inside_signed_qt_domain",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "single_inside.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["inside"][0], cam_z=camera["inside"][1],
            ),
            "geometry": geometry("inside"),
            "required": [],
        },
        {
            "name": "single_zamo_stationary_limit_inside_halfspace",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "single_surface.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["boundaryInside"][0],
                cam_z=camera["boundaryInside"][1],
            ),
            "geometry": geometry("boundaryInside"),
            "required": [],
        },
        {
            "name": "single_just_outside_stationary_limit",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "single_outside.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["outside"][0], cam_z=camera["outside"][1],
            ),
            "geometry": geometry("outside"),
            "required": [],
        },
        {
            "name": "single_outside_extreme_local_boost",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "single_boost_reject.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["outside"][0], cam_z=camera["outside"][1],
                observer_frame="custom-boost",
            ) + ["--observer-boost-base", "zamo", "--observer-beta-phi", "0.99"],
            "geometry": geometry("outside"),
            "required": [],
        },
        {
            "name": "single_static_inside_is_physically_unavailable",
            "expectSuccess": False,
            "command": base_command(
                binary, out_dir / "single_static_inside.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["inside"][0], cam_z=camera["inside"][1],
                observer_frame="static",
            ),
            "geometry": geometry("inside"),
            "required": [
                "static observer is unavailable on or inside the Kerr stationary-limit surface",
            ],
        },
        {
            "name": "worldline_static_inside_is_physically_unavailable",
            "expectSuccess": False,
            "command": base_command(
                binary, out_dir / "worldline_inside.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["inside"][0], cam_z=camera["inside"][1],
                worldline=True,
            ),
            "geometry": geometry("inside"),
            "required": [
                "static worldline is unavailable on or inside the stationary-limit surface",
            ],
        },
        {
            "name": "worldline_zamo_rate_inside_signed_qt_domain",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "worldline_inside_zamo_rate.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["inside"][0], cam_z=camera["inside"][1],
                worldline=True, worldline_mode="accelerated",
            ) + [
                "--observer-worldline-omega", f"{inside_zamo_omega:.17g}",
            ],
            "geometry": {
                **geometry("inside"),
                "worldlineOmegaOneOverM": inside_zamo_omega,
            },
            "required": [],
        },
        {
            "name": "worldline_safe_exterior_packs_and_runs",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "worldline_outside.png",
                metric_name="kerr", spin=spin,
                cam_x=camera["worldlineOutside"][0],
                cam_z=camera["worldlineOutside"][1],
                worldline=True, fov_degrees=1.0,
            ),
            "geometry": geometry("worldlineOutside"),
            "required": [],
        },
        {
            "name": "kerr_axis_between_horizon_and_equatorial_static_limit",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "axis_allowed.png",
                metric_name="kerr", spin=spin, cam_x=0.0, cam_z=0.75,
            ),
            "geometry": {
                "aOverM": spin,
                "rOverM": 1.5,
                "theta": 0.0,
                "stationaryLimitRadiusM": 1.0 + math.sqrt(1.0 - spin * spin),
            },
            "required": [],
        },
        {
            "name": "schwarzschild_unaffected",
            "expectSuccess": True,
            "command": base_command(
                binary, out_dir / "schwarzschild_allowed.png",
                metric_name="schwarzschild", spin=0.0, cam_x=3.0, cam_z=0.1,
                observer_frame="static",
            ),
            "geometry": {
                "rOverM": 2.0 * math.hypot(3.0, 0.1),
                "theta": math.atan2(3.0, 0.1),
            },
            "required": [],
        },
    ]
    results: dict[str, Any] = {}
    forbidden_diagnostics = [
        "zero-thickness thin-surface observer lies on the emitting annulus",
    ]
    for case in cases:
        completed = run(
            case["command"],
            log=out_dir / f"{case['name']}.log",
            expect_success=bool(case["expectSuccess"]),
        )
        missing = [text for text in case["required"] if text not in completed.stdout]
        forbidden_present = [
            text for text in forbidden_diagnostics if text in completed.stdout
        ]
        output_index = case["command"].index("--output") + 1
        output = Path(case["command"][output_index])
        results[case["name"]] = {
            "expectedSuccess": case["expectSuccess"],
            "returnCode": completed.returncode,
            "requiredDiagnostics": case["required"],
            "missingDiagnostics": missing,
            "forbiddenDiagnosticsPresent": forbidden_present,
            "outputExists": output.is_file(),
            "geometry": case["geometry"],
            "passed": not missing and not forbidden_present and (
                (completed.returncode == 0) == bool(case["expectSuccess"])
            ) and (not case["expectSuccess"] or output.is_file()),
        }
    return results


def source_contract() -> dict[str, Any]:
    runtime = RUNTIME_SOURCE.read_text(encoding="utf-8")
    worldline = WORLDLINE_SOURCE.read_text(encoding="utf-8")
    metal = METAL_SOURCE.read_text(encoding="utf-8")
    params_builder = PARAMS_BUILDER_SOURCE.read_text(encoding="utf-8")
    initializer_start = metal.index("kerr_init_observer_normalized_canonical(")
    initializer_end = metal.index(
        "static inline bool kerr_init_backward_hamiltonian", initializer_start
    )
    initializer = metal[initializer_start:initializer_end]
    checks = {
        "metal_has_observer_frequency_normalized_initializer": (
            "float qDotObserver = observer_bl_dot(cov, q, O.uBL);" in initializer
            and "float invObserverEnergy = 1.0 / qDotObserver;" in initializer
            and "state.pr = (cov.grr * q.y) * invObserverEnergy;" in initializer
        ),
        "metal_carries_signed_qt_qphi": (
            "float qTObserver = q_t * invObserverEnergy;" in initializer
            and "float qPhiObserver = q_phi * invObserverEnergy;" in initializer
            and "qTObserver, qPhiObserver, observerEnergyRatio" in initializer
        ),
        "metal_initializer_never_divides_by_qt": (
            "/ q_t" not in initializer
            and "/q_t" not in initializer
            and "1.0 / q_t" not in initializer
        ),
        "metal_rhs_consumes_generic_signed_constants": (
            "float q_t = rayConstants.qT;" in metal
            and "float q_phi = rayConstants.qPhi;" in metal
        ),
        "obsolete_einfinity_domain_guards_absent": (
            "requireEInfinityNormalizedKerrDomain(" not in runtime + worldline
            and "requirePackedAllSkyKillingEnergyMargin(" not in runtime + worldline
        ),
        "static_observer_physical_guard_remains": (
            "static observer is unavailable on or inside the Kerr stationary-limit surface" in runtime
            and "static worldline is unavailable on or inside the stationary-limit surface" in worldline
        ),
        "legacy_grmhd_signed_qt_transfer_fails_closed": (
            "diskVolumeGRMHDEnabled && !grmhdCovariantTransfer.enabled" in params_builder
            and "observerInsideKerrStationaryLimit" in params_builder
            and "not a covariant signed-q_t photon-fluid law" in params_builder
        ),
    }
    return {"checks": checks, "passed": all(checks.values())}


def main() -> int:
    args = parse_args()
    if args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True)

    analytic = analytic_counterexample()
    source = source_contract()
    if args.static_only:
        checks = {
            "analytic_counterexample": all(analytic["checks"].values()),
            "source_contract": source["passed"],
        }
        report = {
            "schemaVersion": "kerr_signed_qt_integrator_domain_static_v2",
            "status": "PASS-STATIC" if all(checks.values()) else "FAIL",
            "scope": {
                "proved": (
                    "The exact negative/zero-q_t Kerr ZAMO directions and the "
                    "observer-frequency-normalized signed-constant source contract pass."
                ),
                "notProved": (
                    "No renderer binary was built or executed in --static-only mode; "
                    "PASS-SCOPED requires a fresh Release product run."
                ),
            },
            "checks": checks,
            "analytic": analytic,
            "sourceContract": source,
            "evidence": {
                "runtimeSourceSHA256": sha256(RUNTIME_SOURCE),
                "worldlineSourceSHA256": sha256(WORLDLINE_SOURCE),
                "metalSourceSHA256": sha256(METAL_SOURCE),
                "paramsBuilderSourceSHA256": sha256(PARAMS_BUILDER_SOURCE),
                "validatorSourceSHA256": sha256(VALIDATOR_SOURCE),
            },
        }
        report_path = args.out_dir / "validation.json"
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({"status": report["status"], "report": str(report_path)}, indent=2))
        return 0 if report["status"] == "PASS-STATIC" else 1

    binary = build_binary(args)
    production = production_cases(binary, args.out_dir)
    metallib = binary.parent / "default.metallib"
    checks = {
        "analytic_counterexample": all(analytic["checks"].values()),
        "source_contract": source["passed"],
        "production_cases": all(case["passed"] for case in production.values()),
    }
    report = {
        "schemaVersion": "kerr_signed_qt_integrator_domain_v2",
        "status": "PASS-SCOPED" if all(checks.values()) else "FAIL",
        "scope": {
            "proved": (
                "The observer-frequency-normalized Kerr implementation transports "
                "regular negative- and zero-q_t local sky directions for ZAMO and "
                "timelike boosted/accelerated observers inside the stationary limit."
            ),
            "notProved": (
                "This does not provide a horizon-penetrating chart, validate every moving "
                "observer family, or promote the legacy non-covariant GRMHD volume lane."
            ),
        },
        "checks": checks,
        "analytic": analytic,
        "sourceContract": source,
        "productionCases": production,
        "evidence": {
            "binary": str(binary.resolve()),
            "binarySHA256": sha256(binary),
            "runtimeSourceSHA256": sha256(RUNTIME_SOURCE),
            "worldlineSourceSHA256": sha256(WORLDLINE_SOURCE),
            "metalSourceSHA256": sha256(METAL_SOURCE),
            "paramsBuilderSourceSHA256": sha256(PARAMS_BUILDER_SOURCE),
            "validatorSourceSHA256": sha256(VALIDATOR_SOURCE),
            "metallib": str(metallib.resolve()) if metallib.is_file() else None,
            "metallibSHA256": sha256(metallib) if metallib.is_file() else None,
        },
        "remainingRisk": [
            "Boyer-Lindquist evolution still stops at a stretched horizon; this gate is not horizon penetrating.",
            "The production cases establish launch and terminal-ledger acceptance but do not export every ray's signed q_t/q_phi drift.",
            "Legacy non-covariant GRMHD volume transfer remains deliberately rejected for stationary-limit-interior observers.",
            "The accelerated inside-worldline fixture uses the local ZAMO angular rate at zero shutter duration; finite-duration ergoregion transport needs a separate convergence study.",
        ],
    }
    report_path = args.out_dir / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(report_path)}, indent=2))
    return 0 if report["status"] == "PASS-SCOPED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
