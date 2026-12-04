#!/usr/bin/env python3
"""Run the scoped NT finite-observer Gyoto/SIM5 benchmark on a second case.

The frozen benchmark (`benchmark_nt_finite_observer_gyoto_sim5.py`) is imported
unchanged.  This wrapper

1. runs the frozen self-test on the frozen corpus globals (must pass);
2. builds and smoke-tests the external Gyoto/SIM5 harnesses with the frozen
   smoke inputs (toolchain identity, independent of the case);
3. rebinds the case globals (mass, r_out, camera, screen, energy grid, Gyoto
   escape radius / time limit, run ladders) from a predeclared case manifest;
4. runs the benchmark's `full_comparison` with the contract's hard thresholds,
   which are never changed here.

The only gate rewritten for the case is the metadata mass check, which the
frozen benchmark hard-codes to 10 Msun; it is recomputed with the same
relative tolerance (2e-7) against the manifest mass.

Usage (full compare, product identity required like the frozen benchmark):

    python3 scripts/benchmark_hero1_case_gyoto_sim5.py --full-compare \
        --case-manifest docs/realism/hero1_case_manifest_v1.json \
        --out-dir /private/tmp/.../hero1_case \
        --binary .../Blackhole \
        --expected-binary-sha256 ... --expected-metallib-sha256 ... \
        --expected-pair-manifest-sha256 ...
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BENCH_PATH = ROOT / "scripts/benchmark_nt_finite_observer_gyoto_sim5.py"
DEFAULT_MANIFEST = ROOT / "docs/realism/hero1_case_manifest_v1.json"
MANIFEST_SCHEMA = "blackhole-nt-benchmark-case-manifest-v1"
REPORT_SCHEMA = "nt-finite-observer-gyoto-sim5-case-run-v1"
MASS_RELATIVE_TOLERANCE = 2.0e-7  # frozen: 2e-6 absolute at 10 Msun

CASE_GLOBAL_NAMES = (
    "MASS_KG",
    "MDOT_EDD",
    "RADIATIVE_EFFICIENCY",
    "F_COL",
    "R_IN_M",
    "R_OUT_M",
    "RCP_RS",
    "OBSERVER_R_M",
    "OBSERVER_INCLINATION_RAD",
    "OBSERVER_PHI_RAD",
    "CAMERA_R_RS",
    "CAMERA_X_RS",
    "CAMERA_Y_RS",
    "CAMERA_Z_RS",
    "FOV_DEG",
    "MAX_STEPS",
    "KERR_TOL",
    "ENERGY_EDGES_KEV",
    "GYOTO_ESCAPE_R_M",
    "GYOTO_CAPTURE_CERTIFICATE_R_M",
    "GYOTO_COPLANAR_COS_MIN",
    "GYOTO_T_LIMIT_M",
    "FULL_RUNS",
    "HIGH_RESOLUTION_VALIDITY_GUARD",
    "CAPTURE_PROBE",
    "INTEGRATOR_LADDER",
    "PIXEL_LADDER",
)


def load_benchmark() -> Any:
    spec = importlib.util.spec_from_file_location("nt_finite_bench", BENCH_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {BENCH_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def pop_option(argv: list[str], name: str, default: str) -> str:
    if name in argv:
        index = argv.index(name)
        if index + 1 >= len(argv):
            raise SystemExit(f"{name} needs a value")
        value = argv[index + 1]
        del argv[index : index + 2]
        return value
    return default


def run_entry(row: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    out = {key: row[key] for key in keys if key in row}
    if not (
        isinstance(out.get("id"), str)
        and int(out["width"]) >= 1
        and int(out["height"]) >= 1
        and float(out["h"]) > 0.0
    ):
        raise ValueError(f"invalid run entry {row}")
    out["width"] = int(out["width"])
    out["height"] = int(out["height"])
    out["h"] = float(out["h"])
    # Optional separate Gyoto step: the renderer's h is an adaptive-step
    # bound (hMax = 2h, tolerance KERR_TOL) while Gyoto runs a fixed step, so
    # a case may declare its own external step per run.
    out["gyotoStep"] = float(row.get("gyotoStep", out["h"]))
    if not out["gyotoStep"] > 0.0:
        raise ValueError(f"invalid gyotoStep in {row}")
    return out


def case_globals(manifest: dict[str, Any], bench: Any) -> dict[str, Any]:
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("case manifest schema mismatch")
    if manifest.get("declaredBeforeAnyResult") is not True:
        raise ValueError("case manifest is not declared before results")
    physics = manifest["physics"]
    observer = manifest["observer"]
    screen = manifest["screen"]
    renderer = manifest["renderer"]
    spectrum = manifest["spectrum"]
    gyoto = manifest["gyoto"]
    runs = manifest["runs"]

    if physics["radiativeEfficiency"] != "1 - sqrt(8/9)":
        raise ValueError("only the Schwarzschild NT efficiency is admitted")
    if observer["frame"] != "static" or float(screen["rollDegrees"]) != 0.0:
        raise ValueError("only a static observer with roll 0 is admitted")
    r_out = float(physics["rOutM"])
    rcp = float(physics["rcpRs"])
    if r_out != 2.0 * rcp:
        raise ValueError("rOutM must equal 2 rcpRs")
    cam_x, cam_y, cam_z = (float(v) for v in observer["cameraPositionRs"])
    cam_r_rs = math.sqrt(cam_x * cam_x + cam_y * cam_y + cam_z * cam_z)
    observer_r_m = 2.0 * cam_r_rs
    inclination = math.acos(cam_z / cam_r_rs)
    phi = math.atan2(cam_y, cam_x)
    escape = float(gyoto["escapeRadiusM"])
    if abs(escape - (max(observer_r_m, r_out) + 0.01)) > 1.0e-9:
        raise ValueError("Gyoto escape radius must be max(r_obs, r_out) + 0.01 M")
    if float(gyoto["pastTimeLimitM"]) >= 0.0:
        raise ValueError("Gyoto past time limit must be negative")
    edges_spec = spectrum["energyEdgesKeV"]["geomspace"]
    edges = np.geomspace(
        float(edges_spec[0]), float(edges_spec[1]), int(edges_spec[2])
    )

    keys = ("id", "width", "height", "h")
    integrator = [run_entry(row, keys) for row in runs["integratorLadder"]]
    fixture = run_entry(runs["directFixture"], keys)
    pixel = [run_entry(row, keys) for row in runs["pixelLadder"]]
    guard = run_entry(runs["highResolutionValidityGuard"], keys)
    capture = run_entry(
        runs["captureProbe"], ("id", "width", "height", "h", "expectedTerminal")
    )
    capture["expectedTerminal"] = int(capture["expectedTerminal"])
    # full_comparison addresses these two runs by literal id.
    if fixture["id"] != "pixel_fine" or pixel[-1]["id"] != "pixel_convergence_fine":
        raise ValueError("fixture / fine pixel run ids must match the benchmark")
    if len(integrator) != 3 or len(pixel) != 3:
        raise ValueError("ladders must have exactly three rungs")
    if len({row["gyotoStep"] for row in integrator}) != 3:
        raise ValueError("integrator ladder must vary the Gyoto step")
    if len({row["h"] for row in integrator}) != 3 or len(
        {(row["width"], row["height"]) for row in integrator}
    ) != 1:
        raise ValueError("integrator ladder must vary h only")
    if len({row["h"] for row in pixel}) != 1 or len({row["gyotoStep"] for row in pixel}) != 1:
        raise ValueError("pixel ladder must vary resolution only")

    return {
        "MASS_KG": float(physics["massSolar"]) * bench.SOLAR_MASS_KG,
        "MDOT_EDD": float(physics["mdotEdd"]),
        "RADIATIVE_EFFICIENCY": 1.0 - math.sqrt(8.0 / 9.0),
        "F_COL": float(physics["colorFactor"]),
        "R_IN_M": float(physics["rInM"]),
        "R_OUT_M": r_out,
        "RCP_RS": rcp,
        "OBSERVER_R_M": observer_r_m,
        "OBSERVER_INCLINATION_RAD": inclination,
        "OBSERVER_PHI_RAD": phi,
        "CAMERA_R_RS": cam_r_rs,
        "CAMERA_X_RS": cam_x,
        "CAMERA_Y_RS": cam_y,
        "CAMERA_Z_RS": cam_z,
        "FOV_DEG": float(screen["fovDegrees"]),
        "MAX_STEPS": int(renderer["maxSteps"]),
        "KERR_TOL": float(renderer["kerrTolerance"]),
        "ENERGY_EDGES_KEV": edges,
        "GYOTO_ESCAPE_R_M": escape,
        "GYOTO_CAPTURE_CERTIFICATE_R_M": float(gyoto["captureCertificateRadiusM"]),
        "GYOTO_COPLANAR_COS_MIN": float(gyoto["coplanarCosineMinimum"]),
        "GYOTO_T_LIMIT_M": float(gyoto["pastTimeLimitM"]),
        "FULL_RUNS": tuple(integrator + [fixture] + pixel),
        "HIGH_RESOLUTION_VALIDITY_GUARD": guard,
        "CAPTURE_PROBE": capture,
        "INTEGRATOR_LADDER": tuple(row["id"] for row in integrator),
        "PIXEL_LADDER": tuple(row["id"] for row in pixel),
    }


def jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    return value


def install_case(bench: Any, values: dict[str, Any], prepared: dict[str, Any]) -> dict[str, int]:
    for name in CASE_GLOBAL_NAMES:
        if not hasattr(bench, name):
            raise RuntimeError(f"benchmark has no global {name}")
        setattr(bench, name, values[name])

    frozen_metadata_contract = bench.metadata_contract
    mass_solar = values["MASS_KG"] / bench.SOLAR_MASS_KG

    def case_metadata_contract(metadata: Any, **kwargs: Any) -> dict[str, bool]:
        gates = frozen_metadata_contract(metadata, **kwargs)
        observed = float(metadata.get("observerMassSolar", math.nan))
        gates["physical_source_controls_exact"] = (
            abs(observed / mass_solar - 1.0) <= MASS_RELATIVE_TOLERANCE
            and abs(float(metadata.get("diskMdotEdd", math.nan)) - bench.MDOT_EDD)
            <= 2.0e-8
            and abs(
                float(metadata.get("diskRadiativeEfficiency", math.nan))
                - bench.RADIATIVE_EFFICIENCY
            )
            <= 2.0e-8
            and abs(float(metadata.get("diskColorFactor", math.nan)) - bench.F_COL)
            <= 2.0e-7
        )
        return gates

    frozen_run_external_scene = bench.run_external_scene
    gyoto_steps = {
        str(row["id"]): float(row["gyotoStep"])
        for row in (*values["FULL_RUNS"], values["CAPTURE_PROBE"])
    }

    def case_run_external_scene(*, production: Any, **kwargs: Any) -> dict[str, Any]:
        external_production = dict(production)
        external_production["hM"] = gyoto_steps[str(production["id"])]
        return frozen_run_external_scene(production=external_production, **kwargs)

    calls = {"preparation": 0}

    def cached_preparation(args: Any, out_dir: Path) -> dict[str, Any]:
        calls["preparation"] += 1
        return prepared

    bench.metadata_contract = case_metadata_contract
    bench.preparation = cached_preparation
    bench.run_external_scene = case_run_external_scene
    return calls


def main() -> int:
    argv = sys.argv[1:]
    manifest_path = Path(
        pop_option(argv, "--case-manifest", str(DEFAULT_MANIFEST))
    ).resolve()
    if "--full-compare" not in argv:
        raise SystemExit("this wrapper only supports --full-compare")
    bench = load_benchmark()
    sys.argv = [str(BENCH_PATH), *argv]
    args = bench.parse_args()

    snapshots = {
        "benchmark": bench.stable_source_snapshot(BENCH_PATH),
        "wrapper": bench.stable_source_snapshot(Path(__file__).resolve()),
        "caseManifest": bench.stable_source_snapshot(manifest_path),
        "contract": bench.stable_source_snapshot(bench.CONTRACT_PATH),
    }
    manifest = json.loads(snapshots["caseManifest"]["bytes"])
    contract = bench.load_contract(snapshots["contract"]["bytes"])
    out_dir = bench.create_fresh_private_output_directory(args.out_dir)

    # 1. frozen self-test on the untouched frozen corpus globals
    fixtures = bench.self_test(contract)
    thresholds_frozen = (
        contract.get("hardThresholds") == bench.EXPECTED_HARD_THRESHOLDS
    )
    values = case_globals(manifest, bench)
    full: dict[str, Any] = {"executed": False, "passed": False}
    prepared: dict[str, Any] = {"passed": False}
    failure: dict[str, str] | None = None
    calls = {"preparation": 0}
    if fixtures["passed"] and thresholds_frozen:
        try:
            # 2. external toolchain with the frozen smoke inputs
            prepared = bench.preparation(args, out_dir)
            if not prepared["passed"]:
                raise RuntimeError("external preparation failed")
            # 3. rebind the case, 4. full comparison
            calls = install_case(bench, values, prepared)
            full = {"executed": True, **bench.full_comparison(args, out_dir, contract)}
        except Exception as error:  # report, never hide
            failure = {"type": type(error).__name__, "message": str(error)}
            full = {"executed": False, "passed": False, "failure": failure}

    integrity_failures = []
    end_identity: dict[str, Any] = {}
    for role, snapshot in snapshots.items():
        stable, current = bench.source_snapshot_stable(snapshot)
        end_identity[role] = current
        if not stable:
            integrity_failures.append(f"{role} changed during execution")
    if full.get("executed") and calls["preparation"] != 1:
        integrity_failures.append("cached preparation was not used exactly once")

    passed = (
        not integrity_failures
        and fixtures["passed"]
        and thresholds_frozen
        and full.get("passed") is True
    )
    if integrity_failures:
        status = "BLOCKED-VALIDATOR-INTEGRITY"
    elif not fixtures["passed"] or not thresholds_frozen:
        status = "BLOCKED-FROZEN-SELF-TEST"
    elif passed:
        status = "PASS-SCOPED-CASE-NO-PROMOTION"
    elif full.get("executed") and not full.get(
        "productionHighResolutionValidityGuard", {}
    ).get("passed", True):
        status = "BLOCKED-HIGH-RES-PRODUCTION-VALIDITY"
    elif full.get("executed") and full.get("convergencePassed") is False:
        status = "BLOCKED-CONVERGENCE"
    else:
        status = "FAIL-FULL-COMPARISON"

    def identity(snapshot: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in snapshot.items() if key != "bytes"}

    report = {
        "schema": REPORT_SCHEMA,
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "caseId": manifest.get("caseId"),
        "status": status,
        "passed": passed,
        "productionRendererSpectrumCompared": False,
        "productionCollisionDerivedSpectrumCompared": bool(full.get("executed")),
        "normalizationFitted": False,
        "scientificPromotionPassed": False,
        "caseManifest": {
            "path": str(manifest_path),
            "sha256": snapshots["caseManifest"]["sha256"],
            "canonicalSHA256": bench.canonical_sha256(manifest),
            "startIdentity": identity(snapshots["caseManifest"]),
            "endIdentity": end_identity["caseManifest"],
        },
        "caseGlobals": jsonable(values),
        "contractThresholdsUnchanged": thresholds_frozen,
        "contract": {
            "path": str(bench.CONTRACT_PATH),
            "sha256": snapshots["contract"]["sha256"],
            "canonicalSHA256": bench.canonical_sha256(contract),
        },
        "rewrittenGates": {
            "metadata.physical_source_controls_exact":
                f"mass compared to the manifest with relative tolerance {MASS_RELATIVE_TOLERANCE}",
            "external.step":
                "Gyoto fixed step taken from each run's gyotoStep (defaults to the renderer h)",
        },
        "frozenSelfTest": fixtures,
        "externalPreparation": prepared,
        "fullComparison": full,
        "integrityFailures": integrity_failures,
        "provenance": {
            "benchmarkSHA256": snapshots["benchmark"]["sha256"],
            "wrapperSHA256": snapshots["wrapper"]["sha256"],
            "invocation": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
            "host": bench.host_provenance(args),
        },
        "failure": failure,
    }
    report_path = out_dir / "nt_finite_observer_case_benchmark.json"
    publication = bench.atomic_json(report_path, report)
    summary = {
        "caseId": manifest.get("caseId"),
        "status": status,
        "passed": passed,
        "report": str(report_path),
        "reportSHA256": publication["sha256"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
