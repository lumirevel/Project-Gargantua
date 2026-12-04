#!/usr/bin/env python3
"""GRMHD host-side physical-unit equations and scale-bridge metadata validation."""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
PRIMITIVE_VALIDATOR_PATH = ROOT / "scripts" / "validate_grmhd_primitive_vectors.py"
PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
METAL_GRMHD = ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "grmhd.metal"
METAL_GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
METAL_VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _close(actual: float, expected: float, rel: float = 2.0e-12) -> bool:
    return math.isfinite(actual) and math.isclose(actual, expected, rel_tol=rel, abs_tol=0.0)


def _value(args: list[str], option: str) -> str:
    index = args.index(option)
    return args[index + 1]


def _emit_pipeline_command(out_dir: Path, fixture: Path, extra: list[str]) -> tuple[int, list[str], str]:
    command_path = out_dir / ("pipeline_" + str(abs(hash(tuple(extra)))) + ".cmd")
    env = os.environ.copy()
    env.update(
        {
            "BH_PRINT_GRMHD_PREPROCESS_CMD": str(command_path),
            "BH_CACHE_ROOT": str(out_dir / "cache"),
            "BH_PYTHON": sys.executable,
        }
    )
    proc = subprocess.run(
        [
            "bash",
            str(PIPELINE),
            "--source-model",
            "grmhd-temperature-flow-diagnostic",
            "--presentation",
            "scientific",
            "--disk-hdf5",
            str(fixture),
            *extra,
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    command = command_path.read_text(encoding="utf-8").splitlines() if command_path.exists() else []
    return proc.returncode, command, proc.stderr


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_physical_units")
    parser.add_argument(
        "--real-snapshot",
        default=str(ROOT / "data" / "grmhd" / "SANE_a0_torus.out0.05010.h5"),
    )
    parser.add_argument("--require-real", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    builder = _load(BUILDER_PATH, "build_grmhd_volumes_units")
    primitive = _load(PRIMITIVE_VALIDATOR_PATH, "validate_grmhd_primitive_vectors_units")
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}

    closure = {
        "schema": "ehtRBetaElectronClosureV1",
        "model": "eht-r-beta-v1",
        "resolvedModel": "eht-r-beta-v1",
        "appliedModel": "eht-r-beta-v1",
        "type": "exact_eht_rbeta_electron_temperature",
        "uToThetae": None,
        "betaConvention": "beta=p_gas/p_mag",
        "pressureDefinition": "p_gas=(gammaFluid-1)*u",
        "magneticPressureDefinition": "p_mag=0.5*b_mu_b^mu",
        "magneticInvariantSource": "b_mu_b^mu",
        "exactPrimitiveVectors": True,
        "sourceFieldsFaithful": True,
        "floorsApplied": False,
        "ceilingsApplied": False,
        "invalidCellPolicy": "fail-closed",
        "gammaFluid": 4.0 / 3.0,
        "gammaElectron": 4.0 / 3.0,
        "gammaIon": 5.0 / 3.0,
        "betaCritical": 1.0,
        "protonMassG": 1.67262192369e-24,
        "electronMassG": 9.1093837015e-28,
        "rLow": 1.0,
        "rHigh": 20.0,
    }

    def units(mass_kg: float, mdot_kg_s: float | None, mdot_edd: float | None = None) -> dict[str, Any]:
        return builder._physical_units_v1(
            requested_mode="calibrated",
            black_hole_mass_kg=mass_kg,
            target_mdot_kg_s=mdot_kg_s,
            target_mdot_edd=mdot_edd,
            eddington_efficiency=0.1,
            mdot_code=0.02,
            mdot_code_provenance="validation fixture: time-averaged inward horizon mass flux",
            composition_model="fully-ionized-h-he",
            hydrogen_mass_fraction=1.0,
            electron_model="eht-r-beta-v1",
            electron_r_low=1.0,
            electron_r_high=20.0,
            u_to_thetae=None,
            adiabatic_gamma=4.0 / 3.0,
            electron_inputs_explicit=True,
            thetae_prescription=closure,
            synthetic_b=False,
        )

    base = units(1.0e38, 1.0e20)
    mass10 = units(1.0e39, 1.0e20)
    mdot100 = units(1.0e38, 1.0e22)
    b = base["derived"]
    m = mass10["derived"]
    d = mdot100["derived"]
    checks["rg_scales_linearly_with_mass"] = _close(
        m["gravitationalRadiusCm"] / b["gravitationalRadiusCm"], 10.0
    )
    checks["tg_scales_linearly_with_mass"] = _close(
        m["gravitationalTimeS"] / b["gravitationalTimeS"], 10.0
    )
    checks["rho0_scales_as_physical_mdot_over_mass_squared"] = (
        _close(m["densityScaleGPerCm3"] / b["densityScaleGPerCm3"], 1.0e-2)
        and _close(d["densityScaleGPerCm3"] / b["densityScaleGPerCm3"], 100.0)
    )
    checks["b0_scales_as_sqrt_physical_mdot_over_mass"] = (
        _close(m["magneticScaleGauss"] / b["magneticScaleGauss"], 0.1)
        and _close(d["magneticScaleGauss"] / b["magneticScaleGauss"], 10.0)
    )

    edd_base = units(1.0e38, None, 0.1)
    edd_mass10 = units(1.0e39, None, 0.1)
    eb = edd_base["derived"]
    em = edd_mass10["derived"]
    checks["eddington_ratio_mass_scaling_is_explicitly_distinct"] = (
        _close(em["physicalMdotGPerS"] / eb["physicalMdotGPerS"], 10.0)
        and _close(em["densityScaleGPerCm3"] / eb["densityScaleGPerCm3"], 0.1)
        and _close(em["magneticScaleGauss"] / eb["magneticScaleGauss"], math.sqrt(0.1))
    )

    # Independent absolute recomputation from published constants, not builder outputs.
    g = 6.67430e-8
    c = 2.99792458e10
    mp = 1.67262192369e-24
    mass_g = 1.0e38 * 1.0e3
    rg = g * mass_g / (c * c)
    rho0 = 1.0e20 * 1.0e3 / (0.02 * rg * rg * c)
    b0 = c * math.sqrt(4.0 * math.pi * rho0)
    mu_e = 1.0
    ne0 = rho0 / (mu_e * mp)
    checks["absolute_cgs_formula_recomputed_independently"] = all(
        (
            _close(b["gravitationalRadiusCm"], rg),
            _close(b["densityScaleGPerCm3"], rho0),
            _close(b["magneticScaleGauss"], b0),
            _close(b["electronNumberScalePerCm3"], ne0),
        )
    )
    details["scalingCases"] = {"base": base, "mass10": mass10, "mdot100": mdot100}
    checks["mdot_basis_metadata_flag_contract_is_explicit"] = all(
        case["inputs"]["normalizationBasis"] == "mdot-derived"
        and case["rendererNormalizationBasisFlag"] == (1 << 8)
        and case["rendererNormalizationBasisABI"]
        == "GRMHDPhysicalUnitsV1.header.flags.bits8-10/exactly-one-v1"
        and case["rendererUnavailableQuantityEncoding"] == "exact-binary32-zero-v1"
        for case in (base, mass10, mdot100, edd_base, edd_mass10)
    )

    direct_kwargs = {
        "requested_mode": "calibrated",
        "black_hole_mass_kg": 1.0e38,
        "target_mdot_kg_s": None,
        "target_mdot_edd": None,
        "eddington_efficiency": None,
        "mdot_code": None,
        "mdot_code_provenance": "",
        "composition_model": "fully-ionized-h-he",
        "hydrogen_mass_fraction": 1.0,
        "electron_model": "eht-r-beta-v1",
        "electron_r_low": 1.0,
        "electron_r_high": 20.0,
        "u_to_thetae": None,
        "adiabatic_gamma": 4.0 / 3.0,
        "electron_inputs_explicit": True,
        "thetae_prescription": closure,
        "synthetic_b": False,
    }
    direct_rho0 = 2.5e-18
    direct_density = builder._physical_units_v1(
        **direct_kwargs,
        direct_density_scale_g_cm3=direct_rho0,
    )
    direct_mass_unit_value = direct_density["derived"]["massUnitG"]
    direct_mass = builder._physical_units_v1(
        **direct_kwargs,
        mass_unit_g=direct_mass_unit_value,
    )
    direct_null_fields = (
        "eddingtonMdotGPerS",
        "physicalMdotGPerS",
        "physicalMdotKgPerS",
        "physicalMdotEddRatio",
    )
    checks["direct_rho0_and_m_unit_bases_are_reciprocal"] = (
        direct_density["calibrated"] is True
        and direct_mass["calibrated"] is True
        and _close(direct_density["derived"]["densityScaleGPerCm3"], direct_rho0)
        and _close(direct_mass["derived"]["densityScaleGPerCm3"], direct_rho0)
        and _close(direct_mass["derived"]["massUnitG"], direct_mass_unit_value)
        and direct_density["inputs"]["targetKind"] == "direct-density-scale"
        and direct_mass["inputs"]["targetKind"] == "direct-mass-unit"
        and direct_density["inputs"]["normalizationBasis"] == "direct-density-scale"
        and direct_mass["inputs"]["normalizationBasis"] == "direct-mass-unit"
        and direct_density["rendererNormalizationBasisFlag"] == (1 << 9)
        and direct_mass["rendererNormalizationBasisFlag"] == (1 << 10)
        and direct_density["rendererUnavailableQuantityEncoding"] == "exact-binary32-zero-v1"
        and direct_mass["rendererUnavailableQuantityEncoding"] == "exact-binary32-zero-v1"
    )
    checks["direct_basis_has_no_mdot_or_promotion_claim"] = all(
        case["inputs"][key] is None
        for case in (direct_density, direct_mass)
        for key in ("targetMdotKgPerS", "targetMdotEdd", "radiativeEfficiencyEta", "mdotCode")
    ) and all(
        case["derived"][key] is None
        for case in (direct_density, direct_mass)
        for key in direct_null_fields
    ) and all(
        case["absoluteMdotClaimAllowed"] is False
        and case["absoluteFluxClaimAllowed"] is False
        and case["scientificPromotionAllowed"] is False
        for case in (direct_density, direct_mass)
    )
    mixed_direct = builder._physical_units_v1(
        **{**direct_kwargs, "target_mdot_kg_s": 1.0e20},
        direct_density_scale_g_cm3=direct_rho0,
    )
    checks["mixed_direct_and_mdot_basis_cannot_calibrate"] = (
        mixed_direct["calibrated"] is False
        and any("cannot be mixed" in item for item in mixed_direct["missingRequiredInputs"])
    )
    details["directNormalizationCases"] = {
        "rho0": direct_density,
        "massUnit": direct_mass,
        "mixedRejected": mixed_direct,
    }

    auto = builder._physical_units_v1(
        requested_mode="auto",
        black_hole_mass_kg=1.0e38,
        target_mdot_kg_s=None,
        target_mdot_edd=None,
        eddington_efficiency=None,
        mdot_code=None,
        mdot_code_provenance="",
        composition_model="auto",
        hydrogen_mass_fraction=None,
        electron_model="auto",
        electron_r_low=1.0,
        electron_r_high=20.0,
        u_to_thetae=1.0,
        adiabatic_gamma=4.0 / 3.0,
        electron_inputs_explicit=False,
        thetae_prescription={},
        synthetic_b=False,
    )
    checks["auto_mode_is_un_calibrated_without_user_burden"] = (
        auto["calibrated"] is False
        and auto["derived"]["gravitationalRadiusCm"] is not None
        and bool(auto["missingRequiredInputs"])
        and auto["absoluteFluxClaimAllowed"] is False
    )

    fixture = out_dir / "synthetic_fmks.h5"
    primitive._write_fixture(fixture)
    calibrated_extra = [
        "--primitive-vector-mode",
        "exact",
        "--physical-units",
        "calibrated",
        "--black-hole-mass-kg",
        "1e38",
        "--target-mdot-kg-s",
        "1e20",
        "--eddington-efficiency",
        "0.1",
        "--mdot-code",
        "0.02",
        "--mdot-code-provenance",
        "validation fixture time-averaged inward horizon mass flux",
        "--composition",
        "fully-ionized-h-he",
        "--hydrogen-mass-fraction",
        "1.0",
        "--electron-model",
        "eht-r-beta-v1",
        "--electron-r-low",
        "1",
        "--electron-r-high",
        "20",
        "--adiabatic-gamma",
        "1.3333333333333333",
    ]
    calibrated_meta = primitive._run_builder(fixture, out_dir / "calibrated_fixture", calibrated_extra)
    pu = calibrated_meta["physicalUnitsV1"]
    checks["calibrated_fixture_metadata_contract"] = (
        pu["schema"] == "physicalUnitsV1"
        and pu["calibrated"] is True
        and pu["missingRequiredInputs"] == []
        and pu["rendererConsumesPhysicalUnits"] is False
        and pu["rendererConsumesPhysicalUnitScaleBridge"] is True
        and pu["rendererScaleBridgeABI"] == "GRMHDPhysicalUnitsV1/96-byte/buffer5"
        and pu["rendererNormalizationBasisFlag"] == (1 << 8)
        and pu["inputs"]["normalizationBasis"] == "mdot-derived"
        and pu["rendererUnavailableQuantityEncoding"] == "exact-binary32-zero-v1"
        and pu["absoluteFluxClaimAllowed"] is False
        and calibrated_meta["volumeProvenanceV1"]["algorithm"] == "sha256"
        and len(calibrated_meta["volumeProvenanceV1"]["vol0SHA256"]) == 64
        and len(calibrated_meta["volumeProvenanceV1"]["vol1SHA256"]) == 64
        and "horizon mass flux" in pu["inputs"]["mdotCodeProvenance"]
        and calibrated_meta["thetaePrescription"]["schema"] == "ehtRBetaElectronClosureV1"
        and calibrated_meta["thetaePrescription"]["resolvedModel"] == "eht-r-beta-v1"
        and calibrated_meta["thetaePrescription"]["uToThetae"] is None
    )
    try:
        primitive._run_builder(
            fixture,
            out_dir / "missing_mdot_code_reject",
            [value for value in calibrated_extra if value not in {"--mdot-code", "0.02"}],
        )
        missing_rejected = False
    except RuntimeError as exc:
        missing_rejected = "--mdot-code" in str(exc)
    checks["calibrated_request_without_mdot_code_hard_rejected"] = missing_rejected

    direct_builder_common = [
        "--primitive-vector-mode",
        "exact",
        "--physical-units",
        "calibrated",
        "--black-hole-mass-kg",
        "1e38",
        "--composition",
        "fully-ionized-h-he",
        "--hydrogen-mass-fraction",
        "1.0",
        "--electron-model",
        "eht-r-beta-v1",
        "--electron-r-low",
        "1",
        "--electron-r-high",
        "20",
        "--adiabatic-gamma",
        "1.3333333333333333",
    ]
    direct_rho_meta = primitive._run_builder(
        fixture,
        out_dir / "direct_rho_fixture",
        [*direct_builder_common, "--rho0-g-cm3", f"{direct_rho0:.17g}"],
    )
    direct_mass_meta = primitive._run_builder(
        fixture,
        out_dir / "direct_mass_fixture",
        [*direct_builder_common, "--m-unit-g", f"{direct_mass_unit_value:.17g}"],
    )
    checks["builder_emits_strict_direct_normalization_sidecars"] = all(
        meta["physicalUnitsV1"]["calibrated"] is True
        and meta["physicalUnitsV1"]["absoluteMdotClaimAllowed"] is False
        and meta["physicalUnitsV1"]["scientificPromotionAllowed"] is False
        and meta["physicalUnitsV1"]["rendererNormalizationBasisFlag"]
        == ((1 << 9) if meta is direct_rho_meta else (1 << 10))
        and meta["sourceFidelity"]["sampledPrimitiveFieldRepresentationExact"] is False
        and all(meta["physicalUnitsV1"]["derived"][key] is None for key in direct_null_fields)
        for meta in (direct_rho_meta, direct_mass_meta)
    )
    try:
        primitive._run_builder(
            fixture,
            out_dir / "mixed_direct_builder_reject",
            [
                *direct_builder_common,
                "--rho0-g-cm3",
                f"{direct_rho0:.17g}",
                "--target-mdot-kg-s",
                "1e20",
            ],
        )
        mixed_builder_rejected = False
    except RuntimeError as exc:
        mixed_builder_rejected = "cannot be mixed" in str(exc)
    checks["builder_hard_rejects_mixed_direct_and_mdot_inputs"] = mixed_builder_rejected

    def without_option(command: list[str], option: str) -> list[str]:
        reduced = list(command)
        index = reduced.index(option)
        del reduced[index:index + 2]
        return reduced

    required_rejections = []
    for label, command, expected in (
        (
            "mass",
            without_option(direct_builder_common, "--black-hole-mass-kg")
            + ["--rho0-g-cm3", f"{direct_rho0:.17g}"],
            "--black-hole-mass-kg",
        ),
        (
            "composition",
            without_option(direct_builder_common, "--composition")
            + ["--rho0-g-cm3", f"{direct_rho0:.17g}"],
            "--composition fully-ionized-h-he",
        ),
        (
            "electron closure",
            without_option(direct_builder_common, "--electron-model")
            + ["--rho0-g-cm3", f"{direct_rho0:.17g}"],
            "explicit --electron-model eht-r-beta-v1",
        ),
    ):
        try:
            primitive._run_builder(fixture, out_dir / f"missing_direct_{label}", command)
            required_rejections.append(False)
        except RuntimeError as exc:
            required_rejections.append(expected in str(exc))
    checks["direct_builder_requires_mass_composition_and_electron_closure"] = all(required_rejections)

    invalid_direct_rejections = []
    for index, (option, value) in enumerate((
        ("--rho0-g-cm3", "0"),
        ("--rho0-g-cm3", "nan"),
        ("--m-unit-g", "-1"),
        ("--m-unit-g", "inf"),
    )):
        try:
            primitive._run_builder(
                fixture,
                out_dir / f"invalid_direct_{index}",
                [*direct_builder_common, option, value],
            )
            invalid_direct_rejections.append(False)
        except RuntimeError as exc:
            invalid_direct_rejections.append("must be finite and > 0" in str(exc))
    checks["direct_builder_rejects_nonpositive_and_nonfinite_scales"] = all(invalid_direct_rejections)

    try:
        primitive._run_builder(
            fixture,
            out_dir / "two_direct_bases_reject",
            [
                *direct_builder_common,
                "--rho0-g-cm3",
                f"{direct_rho0:.17g}",
                "--m-unit-g",
                f"{direct_mass_unit_value:.17g}",
            ],
        )
        two_direct_rejected = False
    except RuntimeError as exc:
        two_direct_rejected = "provide only one" in str(exc)
    checks["builder_requires_exactly_one_direct_scale"] = two_direct_rejected

    try:
        primitive._run_builder(
            fixture,
            out_dir / "direct_mdot_auxiliary_reject",
            [
                *direct_builder_common,
                "--rho0-g-cm3",
                f"{direct_rho0:.17g}",
                "--mdot-code",
                "0.02",
            ],
        )
        direct_auxiliary_rejected = False
    except RuntimeError as exc:
        direct_auxiliary_rejected = "cannot be mixed with mdot_code" in str(exc)
    checks["builder_rejects_mdot_auxiliaries_on_direct_basis"] = direct_auxiliary_rejected

    real_snapshot = Path(args.real_snapshot).expanduser().resolve()
    if real_snapshot.is_file():
        real_meta = primitive._run_builder(
            real_snapshot,
            out_dir / "real_snapshot_auto",
            [
                "--primitive-vector-mode", "exact",
                "--black-hole-mass-kg", "1e38",
                # The default public fixture is Schwarzschild; sample the
                # explicit output grid strictly outside r_+/r_s=1.
                "--r-min", "1.001",
            ],
        )
        real_units = real_meta["physicalUnitsV1"]
        checks["real_snapshot_auto_metadata_is_safe_un_calibrated"] = (
            real_units["calibrated"] is False
            and real_units["derived"]["gravitationalRadiusCm"] is not None
            and "positive supplied/measured mdotCode" in real_units["missingRequiredInputs"]
            and real_units["absoluteFluxClaimAllowed"] is False
            and real_meta["sourceContract"]["scientificMetadataComplete"] is True
        )
        details["realSnapshot"] = {
            "path": str(real_snapshot),
            "sourceContract": real_meta["sourceContract"],
            "physicalUnitsV1": real_units,
        }
    else:
        checks["real_snapshot_auto_metadata_is_safe_un_calibrated"] = not args.require_real
        details["realSnapshot"] = {"path": str(real_snapshot), "available": False}

    empty_h5 = out_dir / "pipeline_command_fixture.h5"
    empty_h5.touch()
    auto_rc, auto_cmd, auto_err = _emit_pipeline_command(out_dir, empty_h5, [])
    checks["pipeline_auto_wires_authoritative_mass_without_physical_claim"] = (
        auto_rc == 0
        and _value(auto_cmd, "--physical-units") == "auto"
        and float(_value(auto_cmd, "--black-hole-mass-kg")) == 1.0e35
    )
    reject_rc, reject_cmd, reject_err = _emit_pipeline_command(
        out_dir, empty_h5, ["--disk-grmhd-units", "calibrated"]
    )
    checks["pipeline_incomplete_calibrated_request_hard_rejected"] = (
        reject_rc == 2
        and not reject_cmd
        and "calibrated GRMHD physical units require" in reject_err
    )
    pipeline_extra = [
        "--disk-grmhd-units",
        "calibrated",
        "--bh-mass",
        "1e38",
        "--mdot",
        "1e20",
        "--eta",
        "0.1",
        "--disk-grmhd-mdot-code",
        "0.02",
        "--disk-grmhd-mdot-code-provenance",
        "validation fixture time-averaged inward horizon mass flux",
        "--disk-grmhd-composition",
        "fully-ionized-h-he",
        "--disk-grmhd-hydrogen-mass-fraction",
        "1.0",
        "--disk-grmhd-electron-model",
        "eht-r-beta-v1",
        "--disk-grmhd-electron-r-low",
        "1",
        "--disk-grmhd-electron-r-high",
        "20",
    ]
    cal_rc, cal_cmd, cal_err = _emit_pipeline_command(out_dir, empty_h5, pipeline_extra)
    checks["pipeline_calibrated_contract_reaches_builder"] = (
        cal_rc == 0
        and _value(cal_cmd, "--physical-units") == "calibrated"
        and float(_value(cal_cmd, "--black-hole-mass-kg")) == 1.0e38
        and float(_value(cal_cmd, "--target-mdot-kg-s")) == 1.0e20
        and float(_value(cal_cmd, "--eddington-efficiency")) == 0.1
        and float(_value(cal_cmd, "--mdot-code")) == 0.02
        and "horizon mass flux" in _value(cal_cmd, "--mdot-code-provenance")
        and _value(cal_cmd, "--composition") == "fully-ionized-h-he"
        and _value(cal_cmd, "--electron-model") == "eht-r-beta-v1"
        and "--u-to-thetae" not in cal_cmd
    )
    direct_pipeline_extra = [
        "--disk-grmhd-units",
        "calibrated",
        "--bh-mass",
        "1e38",
        "--disk-grmhd-rho0-g-cm3",
        f"{direct_rho0:.17g}",
        "--disk-grmhd-composition",
        "fully-ionized-h-he",
        "--disk-grmhd-hydrogen-mass-fraction",
        "1.0",
        "--disk-grmhd-electron-model",
        "eht-r-beta-v1",
        "--disk-grmhd-electron-r-low",
        "1",
        "--disk-grmhd-electron-r-high",
        "20",
    ]
    direct_rc, direct_cmd, direct_err = _emit_pipeline_command(
        out_dir, empty_h5, direct_pipeline_extra
    )
    checks["pipeline_direct_rho0_contract_reaches_builder_without_mdot"] = (
        direct_rc == 0
        and float(_value(direct_cmd, "--rho0-g-cm3")) == direct_rho0
        and "--target-mdot-kg-s" not in direct_cmd
        and "--target-mdot-edd" not in direct_cmd
        and "--eddington-efficiency" not in direct_cmd
        and "--mdot-code" not in direct_cmd
        and "--mdot-code-provenance" not in direct_cmd
    )
    direct_mass_pipeline_extra = list(direct_pipeline_extra)
    rho_option_index = direct_mass_pipeline_extra.index("--disk-grmhd-rho0-g-cm3")
    direct_mass_pipeline_extra[rho_option_index:rho_option_index + 2] = [
        "--disk-grmhd-m-unit-g",
        f"{direct_mass_unit_value:.17g}",
    ]
    direct_mass_rc, direct_mass_cmd, direct_mass_err = _emit_pipeline_command(
        out_dir, empty_h5, direct_mass_pipeline_extra
    )
    checks["pipeline_direct_m_unit_contract_reaches_builder_without_mdot"] = (
        direct_mass_rc == 0
        and float(_value(direct_mass_cmd, "--m-unit-g")) == direct_mass_unit_value
        and "--rho0-g-cm3" not in direct_mass_cmd
        and "--target-mdot-kg-s" not in direct_mass_cmd
        and "--target-mdot-edd" not in direct_mass_cmd
        and "--eddington-efficiency" not in direct_mass_cmd
        and "--mdot-code" not in direct_mass_cmd
    )
    direct_mixed_rc, direct_mixed_cmd, direct_mixed_err = _emit_pipeline_command(
        out_dir,
        empty_h5,
        [*direct_pipeline_extra, "--mdot", "1e20"],
    )
    checks["pipeline_rejects_mixed_direct_and_mdot_before_builder"] = (
        direct_mixed_rc == 2
        and not direct_mixed_cmd
        and "calibrated GRMHD physical units require" in direct_mixed_err
    )
    details["pipelineCommands"] = {
        "auto": {"returnCode": auto_rc, "stderr": auto_err, "command": auto_cmd},
        "rejectedIncomplete": {"returnCode": reject_rc, "stderr": reject_err},
        "calibrated": {"returnCode": cal_rc, "stderr": cal_err, "command": cal_cmd},
        "directRho0": {"returnCode": direct_rc, "stderr": direct_err, "command": direct_cmd},
        "directMassUnit": {
            "returnCode": direct_mass_rc,
            "stderr": direct_mass_err,
            "command": direct_mass_cmd,
        },
        "directMixedRejected": {"returnCode": direct_mixed_rc, "stderr": direct_mixed_err},
    }

    metal = METAL_GRMHD.read_text(encoding="utf-8")
    gr_math = METAL_GR_MATH.read_text(encoding="utf-8")
    volume_rt = read_source(METAL_VOLUME_RT)
    blockers = pu["blockers"]
    checks["production_scale_bridge_and_diagnostic_fallback_are_distinct"] = (
        "grmhd_density_cgs_from_code(rhoCode, U)" in metal
        and "? U.scales0.z : 1.0e8" in gr_math
        and "dsCoordinateRg" in volume_rt
        and "dsGRMHDPhysicalM" in volume_rt
        and "constant float GRMHD_LEGACY_COMPTON_SURROGATE_PATH_M = 0.5;" in metal
        and "return !grmhd_physical_units_calibration_claimed(U);" in metal
        and "segmentPathM" not in metal
        and "float rhoRef = 1.0e-9" in metal
        and "float jNorm" in metal
        and len(blockers) >= 4
        and pu["renderClassification"] == "diagnostic-code-unit-surrogate"
        and pu["absoluteFluxClaimAllowed"] is False
        and "GRMHDUnitsNormalizationBasisMask" in gr_math
        and "U.scales1.z == 0.0" in gr_math
        and "grmhd_physical_units_calibration_claimed" in volume_rt
    )

    passed = all(checks.values())
    report = {
        "status": "PASS" if passed else "FAIL",
        "scope": (
            "physicalUnitsV1 Mdot-derived and direct rho0/M_unit host equations, mutually exclusive CLI plumbing, "
            "SHA-256 volume provenance, and the production density/composition/segment-length scale-bridge contract; "
            "emissivity/Faraday/electron-distribution physics, absolute Mdot for direct bases, absolute flux, and general "
            "scientific promotion remain excluded"
        ),
        "checks": checks,
        "details": details,
    }
    report_path = out_dir / "grmhd_physical_units_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"GRMHD physical units: {report['status']}")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'} {name}")
    print(f"evidence: {report_path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
