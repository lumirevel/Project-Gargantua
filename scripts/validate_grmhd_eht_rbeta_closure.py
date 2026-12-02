#!/usr/bin/env python3
"""Focused, independent validation of the scientific EHT R-beta v1 lane."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import shutil
from pathlib import Path
from typing import Any, Callable

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
PRIMITIVE_VALIDATOR = ROOT / "scripts" / "validate_grmhd_primitive_vectors.py"
DEFAULT_PUBLIC = ROOT / "data" / "grmhd" / "SANE_a0_torus.out0.05010.h5"

MP_CODATA_G = 1.67262192369e-24
ME_CODATA_G = 9.1093837015e-28
MP_IPOLE_G = 1.67262171e-24
ME_IPOLE_G = 9.1093826e-28
GAMMA_E = 4.0 / 3.0
GAMMA_I = 5.0 / 3.0


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def close(actual: float, expected: float, rel: float = 2.0e-14) -> bool:
    return math.isfinite(actual) and math.isfinite(expected) and math.isclose(
        actual, expected, rel_tol=rel, abs_tol=2.0e-14
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def independent_weight(beta: float, beta_critical: float = 1.0) -> float:
    """Overflow-safe scalar oracle, independently written from the builder."""
    if beta < 0.0 or beta_critical <= 0.0:
        raise ValueError("invalid beta")
    scale = max(beta, beta_critical)
    if scale == 0.0:
        return 0.0
    q_beta = beta / scale
    q_critical = beta_critical / scale
    return q_beta * q_beta / (q_beta * q_beta + q_critical * q_critical)


def independent_oracle(
    rho: float,
    u: float,
    b_squared: float,
    gamma_fluid: float,
    r_low: float = 1.0,
    r_high: float = 20.0,
    beta_critical: float = 1.0,
) -> tuple[float, float]:
    p_gas = (gamma_fluid - 1.0) * u
    p_mag = 0.5 * b_squared
    if not all(math.isfinite(value) for value in (rho, u, p_gas, p_mag)):
        raise ValueError("non-finite oracle input")
    if rho <= 0.0 or u <= 0.0 or p_mag < 0.0:
        raise ValueError("non-positive oracle primitive")
    if p_mag == 0.0:
        weight = 1.0
    else:
        weight = independent_weight(p_gas / p_mag, beta_critical)
    ratio = r_low * (1.0 - weight) + r_high * weight
    thetae = (
        (MP_CODATA_G / ME_CODATA_G)
        * (GAMMA_E - 1.0)
        * (GAMMA_I - 1.0)
        / ((GAMMA_I - 1.0) + (GAMMA_E - 1.0) * ratio)
        * (u / rho)
    )
    return ratio, thetae


def replace_option(args: list[str], option: str, value: str) -> list[str]:
    result = list(args)
    index = result.index(option)
    result[index + 1] = value
    return result


def expect_builder_reject(
    primitive: Any,
    source: Path,
    destination: Path,
    args: list[str],
    expected_fragment: str,
) -> tuple[bool, str]:
    try:
        primitive._run_builder(source, destination, args)
    except RuntimeError as exc:
        message = str(exc)
        return expected_fragment in message, message
    return False, "builder unexpectedly succeeded"


def mutate_hdf5(source: Path, destination: Path, mutation: Callable[[h5py.File], None]) -> None:
    shutil.copy2(source, destination)
    with h5py.File(destination, "r+") as h5:
        mutation(h5)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_eht_rbeta_v1")
    parser.add_argument("--public-snapshot", default=str(DEFAULT_PUBLIC))
    parser.add_argument("--skip-public", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    builder = load_module(BUILDER, "eht_rbeta_builder")
    primitive = load_module(PRIMITIVE_VALIDATOR, "eht_rbeta_primitive_fixture")
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}

    # Published independent binary64 targets supplied with the pinned formula
    # audit.  These cover low, unity, and high beta plus a non-default betaCrit
    # and the public Illinois gamma value (1.333333, not silently rounded).
    vectors = [
        ("low_beta", 2.0, 0.6, 4.0, 4.0 / 3.0, 1.0, 1.188118811881188, 115.18721740213673),
        ("beta_one", 2.0, 0.6, 0.4, 4.0 / 3.0, 1.0, 10.5, 29.37844277504002),
        ("high_beta", 2.0, 0.6, 0.04, 4.0 / 3.0, 1.0, 19.81188118811881, 16.83626146322652),
        ("beta_critical_two", 2.0, 0.6, 0.2, 4.0 / 3.0, 2.0, 10.5, 29.37844277504002),
        ("illinois_gamma", 1.25, 0.875, 0.7, 1.333333, 1.0, 8.786876054821034, 79.43645993988854),
    ]
    vector_results: dict[str, Any] = {}
    vector_passes: list[bool] = []
    for name, rho, u, b_squared, gamma_fluid, beta_critical, expected_r, expected_thetae in vectors:
        oracle_r, oracle_thetae = independent_oracle(
            rho, u, b_squared, gamma_fluid, beta_critical=beta_critical
        )
        thetae, stats = builder._thetae_from_eht_rbeta_v1(
            np.asarray([u], dtype=np.float64),
            np.asarray([rho], dtype=np.float64),
            np.asarray([math.sqrt(b_squared)], dtype=np.float64),
            np.asarray([0.0], dtype=np.float64),
            np.asarray([0.0], dtype=np.float64),
            gamma_fluid,
            1.0,
            20.0,
            beta_critical,
        )
        actual_r = float(stats["rRatioMedian"])
        actual_thetae = float(thetae[0])
        passed = all(
            (
                close(oracle_r, expected_r),
                close(oracle_thetae, expected_thetae),
                close(actual_r, oracle_r),
                close(actual_thetae, oracle_thetae),
            )
        )
        vector_passes.append(passed)
        vector_results[name] = {
            "inputs": {
                "rho": rho,
                "u": u,
                "bMuBmu": b_squared,
                "gammaFluid": gamma_fluid,
                "betaCritical": beta_critical,
            },
            "expected": {"R": expected_r, "Thetae": expected_thetae},
            "independentOracle": {"R": oracle_r, "Thetae": oracle_thetae},
            "builder": {"R": actual_r, "Thetae": actual_thetae},
            "passed": passed,
        }
    checks["independent_binary64_exact_closure_vectors_match"] = all(vector_passes)
    checks["beta_zero_unity_and_overflow_safe_high_limits"] = all(
        (
            close(1.0 + 19.0 * independent_weight(0.0), 1.0),
            close(1.0 + 19.0 * independent_weight(1.0), 10.5),
            close(1.0 + 19.0 * independent_weight(1.0e300), 20.0),
        )
    )
    details["binary64Vectors"] = vector_results

    codata_ratio = MP_CODATA_G / ME_CODATA_G
    ipole_legacy_ratio = MP_IPOLE_G / ME_IPOLE_G
    ratio_relative_delta = abs(codata_ratio - ipole_legacy_ratio) / ipole_legacy_ratio
    checks["codata_mass_ratio_and_pinned_ipole_legacy_delta_recorded"] = (
        close(codata_ratio, 1836.1526734400013, rel=2.0e-15)
        and 0.0 < ratio_relative_delta < 1.0e-8
    )
    details["massRatio"] = {
        "codata2018": codata_ratio,
        "pinnedIPOLELegacyConstants": ipole_legacy_ratio,
        "relativeDelta": ratio_relative_delta,
        "ipoleConstants": {"protonMassG": MP_IPOLE_G, "electronMassG": ME_IPOLE_G},
    }

    invalid_exact_inputs = []
    for label, rho, u, b in (
        ("rho_zero", 0.0, 0.6, 1.0),
        ("u_zero_p_and_pmag_zero", 2.0, 0.0, 0.0),
        ("rho_nan", math.nan, 0.6, 1.0),
        ("u_infinite", 2.0, math.inf, 1.0),
    ):
        try:
            builder._thetae_from_eht_rbeta_v1(
                np.asarray([u]), np.asarray([rho]), np.asarray([b]),
                np.asarray([0.0]), np.asarray([0.0]), 4.0 / 3.0, 1.0, 20.0,
            )
            invalid_exact_inputs.append(False)
        except ValueError:
            invalid_exact_inputs.append(True)
    checks["nonpositive_nonfinite_and_zero_pressure_inputs_fail_closed"] = all(invalid_exact_inputs)
    try:
        builder._validate_eht_rbeta_resampling(
            np.asarray([1.0, 0.0]), np.asarray([2.0, 2.0])
        )
        floor_rejected = False
    except ValueError as exc:
        floor_rejected = "forbid boundary floors" in str(exc)
    checks["exact_resampling_boundary_floor_fails_closed"] = floor_rejected

    fixture = out_dir / "synthetic_fmks_gamma.h5"
    primitive._write_fixture(fixture)
    with h5py.File(fixture, "r+") as h5:
        header = h5["header"]
        header.create_dataset("gam", data=1.333333)
        header.create_dataset("gamma", data=1.333333)
        header.create_dataset("gam_e", data=4.0 / 3.0)
        header.create_dataset("gam_p", data=5.0 / 3.0)

    exact_common = [
        "--primitive-vector-mode", "exact",
        "--source-fidelity-policy", "source-faithful",
        "--physical-units", "calibrated",
        "--black-hole-mass-kg", "1e38",
        "--rho0-g-cm3", "2.5e-18",
        "--composition", "fully-ionized-h-he",
        "--hydrogen-mass-fraction", "1.0",
        "--electron-model", "eht-r-beta-v1",
        "--electron-r-low", "1",
        "--electron-r-high", "20",
    ]
    meta = primitive._run_builder(fixture, out_dir / "exact_success", exact_common)
    closure = meta["physicalUnitsV1"]["inputs"]["electronClosure"]
    resampling = meta["ehtRBetaResamplingValidationV1"]
    checks["hdf5_gamma_autoload_and_exact_sidecar_contract"] = all(
        (
            meta["physicalUnitsV1"]["calibrated"] is True,
            closure["schema"] == "ehtRBetaElectronClosureV1",
            closure["model"] == "eht-r-beta-v1",
            closure["gammaFluid"] == 1.333333,
            closure["gammaFluidDatasetPaths"] == ["header/gam", "header/gamma"],
            closure["gammaFluidSource"] == "hdf5:header/gam,header/gamma",
            closure["uToThetae"] is None,
            closure["magneticInvariantSource"] == "b_mu_b^mu",
            closure["floorsApplied"] is False,
            closure["ceilingsApplied"] is False,
            closure["referencePins"]["ipole"]["fileSHA256"]
            == "2b6765ee3bfd439ec24a090dd27a79ad109f30540d1d84acc319906cfb26ff7c",
            closure["referencePins"]["blacklight"]["fileSHA256"]
            == "849396e42e9f748ccde1b23b93a5c41807c70ecc63f6885405207c1ac568088c",
            resampling["policy"] == "finite-positive-fail-closed-no-floor",
            resampling["rhoFloorApplied"] is False,
            resampling["thetaeFloorApplied"] is False,
        )
    )
    details["exactSidecar"] = closure
    details["resampling"] = resampling

    missing_gamma = out_dir / "synthetic_fmks_missing_gamma.h5"
    primitive._write_fixture(missing_gamma)
    passed, message = expect_builder_reject(
        primitive, missing_gamma, out_dir / "reject_missing_gamma", exact_common,
        "requires HDF5 header/gam or header/gamma",
    )
    checks["missing_source_gamma_without_cli_fails_closed"] = passed
    details["missingGammaError"] = message

    inconsistent_gamma = out_dir / "synthetic_fmks_inconsistent_gamma.h5"
    mutate_hdf5(
        fixture, inconsistent_gamma,
        lambda h5: h5["header/gamma"].__setitem__((), 1.4),
    )
    checks["inconsistent_hdf5_gamma_fails_closed"] = expect_builder_reject(
        primitive, inconsistent_gamma, out_dir / "reject_inconsistent_gamma", exact_common,
        "inconsistent fluid adiabatic gamma metadata",
    )[0]
    checks["cli_and_hdf5_gamma_mismatch_fails_closed"] = expect_builder_reject(
        primitive, fixture, out_dir / "reject_cli_gamma_mismatch",
        [*exact_common, "--adiabatic-gamma", "1.3333333333333333"],
        "conflicts with HDF5 fluid gamma metadata",
    )[0]
    bad_gamma_e = out_dir / "synthetic_fmks_bad_gamma_e.h5"
    mutate_hdf5(fixture, bad_gamma_e, lambda h5: h5["header/gam_e"].__setitem__((), 1.4))
    checks["fixed_gamma_e_metadata_mismatch_fails_closed"] = expect_builder_reject(
        primitive, bad_gamma_e, out_dir / "reject_gamma_e", exact_common,
        "fixes gamma_e=4/3",
    )[0]
    checks["exact_plus_u_to_thetae_fails_closed"] = expect_builder_reject(
        primitive, fixture, out_dir / "reject_u_to_thetae",
        [*exact_common, "--u-to-thetae", "1"], "forbids --u-to-thetae",
    )[0]
    checks["nonexact_primitive_vectors_fail_closed"] = expect_builder_reject(
        primitive, fixture, out_dir / "reject_nonexact_vectors",
        replace_option(exact_common, "--primitive-vector-mode", "diagnostic"),
        "requires source-faithful exact HARM",
    )[0]
    legacy_args = replace_option(exact_common, "--electron-model", "r-beta")
    legacy_args.extend(["--u-to-thetae", "1"])
    checks["legacy_r_beta_calibrated_hard_rejected"] = expect_builder_reject(
        primitive, fixture, out_dir / "reject_legacy_calibrated", legacy_args,
        "explicit --electron-model eht-r-beta-v1",
    )[0]
    checks["x_not_one_calibrated_hard_rejected"] = expect_builder_reject(
        primitive, fixture, out_dir / "reject_x_not_one",
        replace_option(exact_common, "--hydrogen-mass-fraction", "0.7"),
        "--hydrogen-mass-fraction 1.0",
    )[0]

    generic = out_dir / "generic_missing_b.h5"
    with h5py.File(generic, "w") as h5:
        r = np.linspace(2.0, 6.0, 5)
        theta = np.linspace(0.3, math.pi - 0.3, 6)
        phi = np.linspace(0.0, 2.0 * math.pi, 8, endpoint=False)
        shape = (r.size, theta.size, phi.size)
        h5.create_dataset("r", data=r)
        h5.create_dataset("theta", data=theta)
        h5.create_dataset("phi", data=phi)
        h5.create_dataset("rho", data=np.ones(shape))
        h5.create_dataset("u", data=np.full(shape, 0.2))
        header = h5.create_group("header")
        header.create_dataset("gam", data=4.0 / 3.0)
    checks["synthetic_b_exact_closure_fails_closed"] = expect_builder_reject(
        primitive, generic, out_dir / "reject_synthetic_b",
        [*exact_common, "--allow-synthetic-b"],
        "requires imported, non-synthetic HARM B primitives",
    )[0]

    public = Path(args.public_snapshot).expanduser().resolve()
    if args.skip_public or not public.is_file():
        checks["public_illinois_snapshot_exact_closure_coarse"] = args.skip_public
        details["publicSnapshot"] = {
            "path": str(public),
            "skipped": args.skip_public,
            "available": public.is_file(),
            "reason": "explicit --skip-public" if args.skip_public else "required public snapshot is missing",
        }
    else:
        public_meta = primitive._run_builder(
            public,
            out_dir / "public_illinois",
            [
                *exact_common,
                # This public fixture is Schwarzschild.  The strict KS->BL
                # azimuth contract admits only the exterior, so do not reuse
                # primitive._run_builder's historical r_min/r_s=1 horizon
                # boundary as a coefficient-closure sample.
                "--r-min", "1.001",
                "--r-max", "100",
                "--z-max", "20",
            ],
        )
        public_vol0 = np.fromfile(out_dir / "public_illinois" / "vol0.bin", dtype=np.float32).reshape(-1, 4)
        public_thetae = np.exp(public_vol0[:, 1].astype(np.float64))
        below_one_fraction = float(np.mean(public_thetae < 1.0))
        at_or_below_three_fraction = float(np.mean(public_thetae <= 3.0))
        finite_positive_input = bool(
            np.all(np.isfinite(public_thetae)) and np.all(public_thetae > 0.0)
        )
        public_closure = public_meta["thetaePrescription"]
        checks["public_illinois_snapshot_exact_closure_coarse"] = all(
            (
                public_meta["physicalUnitsV1"]["calibrated"] is True,
                public_closure["model"] == "eht-r-beta-v1",
                public_closure["gammaFluid"] == 1.333333,
                public_closure["gammaFluidDatasetPaths"] == ["header/gam", "header/gamma"],
                public_closure["stats"]["thetaeBelowOneFraction"] > 0.0,
                below_one_fraction > 0.0,
                finite_positive_input,
                at_or_below_three_fraction > 0.0,
            )
        )
        details["publicSnapshot"] = {
            "path": str(public),
            "sha256": sha256_file(public),
            "formulaProvenance": public_closure["referencePins"],
            "nativeClosureStats": public_closure["stats"],
            "coarseVolumeThetae": {
                "minimum": float(np.min(public_thetae)),
                "median": float(np.median(public_thetae)),
                "maximum": float(np.max(public_thetae)),
                "fractionBelowOne": below_one_fraction,
                "fractionAtOrBelowThree": at_or_below_three_fraction,
            },
            "finitePositiveInputEligible": finite_positive_input,
            "hotDomainRuntimeExclusionRequired": at_or_below_three_fraction > 0.0,
            "fullSnapshotPaperGrade": False,
            "coefficientDomainPolicy": (
                "retain every finite positive Theta_e without clamps; after the disjoint local "
                "sigma<=1 source cut, evaluate Dexter only for strict Theta_e>3 and "
                "nu_emit/nu_c>1; otherwise set j_nu=alpha_nu=0 and report the "
                "coefficient-domain exclusion ledger without marking the sample invalid; "
                "the analytic ne=0, B=0, or sinPitch=0 boundary instead returns successful "
                "exact zero without evaluating the fit or entering an exclusion ledger"
            ),
            "promotionBlocker": (
                "this closure validation alone does not validate the downstream thermal "
                "coefficient implementation, covariant transfer, or absolute flux"
            ),
        }

    report = {
        "schema": "grmhdEHTRBetaClosureValidationV1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "details": details,
        "claim": (
            "Validates the pinned X=1 EHT R-beta electron-temperature closure and fail-closed "
            "builder/metadata contract; it does not promote current Metal emissivity or absolute flux."
        ),
    }
    report_path = out_dir / "grmhd_eht_rbeta_closure_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"GRMHD EHT R-beta v1: {report['status']}")
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'} {name}")
    print(f"evidence: {report_path}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
