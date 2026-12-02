#!/usr/bin/env python3
"""Stage-0 SI bolometric branch-ledger oracle and production non-promotion gate.

This validator intentionally does not invent a physical hot-skin or corona
spectrum.  Test-only normalized Planck shapes exercise the generic ledger.  A
separate static/runtime audit proves that current profiles 5/6 still use a
visible-luminance proxy and remain fail-closed for absolute-energy promotion.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_bolometric_branch_ledger_stage0")
POLICY_PATH = ROOT / "docs/realism/bolometric_branch_ledger_policy_v1.json"
REFERENCE_DOC_PATH = ROOT / "docs/realism/bolometric_branch_ledger_reference_v1.md"
COMPOSE_PATH = ROOT / "Blackhole/Metal/Compose/helpers.metalh"
SPECTRUM_PATH = ROOT / "Blackhole/Metal/spectrum_visible.metal"
CMF_PATH = ROOT / "Blackhole/Metal/cie_cmf.metalh"
PARAMS_VISUAL_PATH = ROOT / "Blackhole/Sources/Params/ParamsBuilderVisual.swift"
PIPELINE_PATH = ROOT / "Blackhole/run_pipeline.sh"
GUI_MANIFEST_PATH = ROOT / "docs/realism/gui_option_manifest_v1.json"
SOURCE_DOC_PATH = ROOT / "docs/source_models.md"

PLANCK = 6.62607015e-34  # J s, exact in the SI
LIGHT = 299_792_458.0  # m s^-1, exact in the SI
BOLTZMANN = 1.380649e-23  # J K^-1, exact in the SI
SIGMA_SB = 5.670374419e-8  # W m^-2 K^-4, CODATA rounded value used in production
PI = math.pi

EXPECTED_PROFILE_IDS = {
    "canonical-visible-disk-v1": 5,
    "cinematic-physical-disk-v1": 6,
    "physics-constrained-cinematic-disk-v1": 6,
}

EXPECTED_PROFILE_CLASSIFICATIONS = {
    "canonical-visible-disk-v1": "non-bolometric visible-band phenomenological surrogate",
    "cinematic-physical-disk-v1": "non-bolometric cinematic visible surrogate",
    "physics-constrained-cinematic-disk-v1": (
        "non-bolometric physics-informed visible surrogate"
    ),
}

EXPECTED_UNITS = {
    "F_acc": "W m^-2",
    "F_body": "W m^-2",
    "F_skin": "W m^-2",
    "F_corona": "W m^-2",
    "F_advected": "W m^-2",
    "phi_lambda": "m^-1",
    "F_lambda_branch": "W m^-2 m^-1",
    "phi_nu": "Hz^-1",
    "F_nu_branch": "W m^-2 Hz^-1",
}

EXPECTED_EQUATIONS = {
    "cellLedger": "F_acc = F_body + F_skin + F_corona + F_advected",
    "radiatedFlux": "F_rad = (1 - f_advected) F_acc",
    "radiativeFractions": "beta_body + beta_skin + beta_corona = 1",
    "branchFlux": "F_i = beta_i F_rad",
    "normalizedShape": "integral_0^infinity phi_lambda_i d_lambda = 1",
    "branchSpectrum": "F_lambda_i = F_i phi_lambda_i",
    "spectralCoordinateTransform": (
        "F_nu_i = F_lambda_i abs(d_lambda/d_nu) = F_lambda_i lambda^2/c"
    ),
    "frequencyNormalization": "integral_0^infinity phi_nu_i d_nu = 1",
    "angularClosure": "F_lambda_i = 2 pi integral_0^1 I_lambda_i(mu) mu d_mu",
    "symmetricTwoFacePower": "dL_lambda_i = 2 F_lambda_i dA_proper",
}

EXPECTED_PROMOTION_REQUIREMENTS = [
    "A source-owned F_acc tied to the selected NT or independently validated accretion solution.",
    "A declared F_advected supplied by the same local energy equation rather than inferred from visible RGB.",
    "Physically justified body, skin, and corona fractions with non-negative closure at every source cell.",
    "Emitted-frame spectral flux densities normalized over the full declared frequency or wavelength domain.",
    "A flux-normalized angular emission law connecting each branch flux to comoving specific intensity.",
    "GPU or exported per-cell ledgers and annulus-integrated convergence tests bound to the production product.",
    "Independent spectral or energy-ledger comparison for the promoted source family.",
]


class LedgerError(ValueError):
    """A local emitted-frame energy ledger violates its declared contract."""


@dataclass(frozen=True)
class ThermalShape:
    """Test-only normalized spectral shape; not a production plasma model."""

    temperature_k: float
    dilution: float = 1.0

    @property
    def analytic_flux_w_m2(self) -> float:
        return self.dilution * SIGMA_SB * self.temperature_k**4


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_text(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise ValueError(f"missing function signature: {signature}")
    brace = source.find("{", start)
    if brace < 0:
        raise ValueError(f"missing function body: {signature}")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValueError(f"unterminated function: {signature}")


def code_without_comments(source: str) -> str:
    no_blocks = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(line.split("//", 1)[0] for line in no_blocks.splitlines())


def planck_lambda(wavelength_m: float, temperature_k: float) -> float:
    """Planck spectral radiance B_lambda in W m^-2 sr^-1 m^-1."""
    if not wavelength_m > 0.0 or not temperature_k > 0.0:
        raise LedgerError("wavelength and temperature must be positive")
    exponent = PLANCK * LIGHT / (wavelength_m * BOLTZMANN * temperature_k)
    if exponent > 80.0:
        return 0.0
    return (
        2.0
        * PLANCK
        * LIGHT
        * LIGHT
        / (wavelength_m**5 * math.expm1(exponent))
    )


def simpson_log_wavelength(
    integrand: Callable[[float], float],
    wavelength_min_m: float,
    wavelength_max_m: float,
    intervals: int = 32_768,
) -> float:
    """Integrate f(lambda)d(lambda) on a uniform log-lambda grid."""
    if intervals < 2 or intervals % 2 != 0:
        raise LedgerError("Simpson interval count must be positive and even")
    if not 0.0 < wavelength_min_m < wavelength_max_m:
        raise LedgerError("invalid wavelength integration domain")
    y0 = math.log(wavelength_min_m)
    y1 = math.log(wavelength_max_m)
    step = (y1 - y0) / intervals
    total = 0.0
    for index in range(intervals + 1):
        y = y0 + index * step
        wavelength = math.exp(y)
        value = integrand(wavelength) * wavelength
        weight = 1.0 if index in (0, intervals) else (4.0 if index % 2 else 2.0)
        total += weight * value
    return total * step / 3.0


def simpson_log_frequency(
    integrand: Callable[[float], float],
    frequency_min_hz: float,
    frequency_max_hz: float,
    intervals: int = 32_768,
) -> float:
    """Integrate f(nu)d(nu) on a uniform log-frequency grid."""
    if intervals < 2 or intervals % 2 != 0:
        raise LedgerError("Simpson interval count must be positive and even")
    if not 0.0 < frequency_min_hz < frequency_max_hz:
        raise LedgerError("invalid frequency integration domain")
    y0 = math.log(frequency_min_hz)
    y1 = math.log(frequency_max_hz)
    step = (y1 - y0) / intervals
    total = 0.0
    for index in range(intervals + 1):
        y = y0 + index * step
        frequency = math.exp(y)
        value = integrand(frequency) * frequency
        weight = 1.0 if index in (0, intervals) else (4.0 if index % 2 else 2.0)
        total += weight * value
    return total * step / 3.0


def wavelength_bounds(temperature_k: float) -> tuple[float, float]:
    """Planck domain corresponding to dimensionless x in [1e-6, 80]."""
    scale = PLANCK * LIGHT / (BOLTZMANN * temperature_k)
    return scale / 80.0, scale / 1.0e-6


def thermal_phi_lambda(shape: ThermalShape, wavelength_m: float) -> float:
    """Normalized F_lambda shape in m^-1 for the test thermal branch."""
    return (
        PI
        * shape.dilution
        * planck_lambda(wavelength_m, shape.temperature_k)
        / shape.analytic_flux_w_m2
    )


def normalized_thermal_shape_integral(shape: ThermalShape) -> float:
    lo, hi = wavelength_bounds(shape.temperature_k)
    return simpson_log_wavelength(
        lambda wavelength: thermal_phi_lambda(shape, wavelength),
        lo,
        hi,
    )


def normalized_thermal_frequency_shape_integral(shape: ThermalShape) -> float:
    """Integrate the same shape as F_nu using |d lambda / d nu|."""
    wavelength_lo, wavelength_hi = wavelength_bounds(shape.temperature_k)
    frequency_lo = LIGHT / wavelength_hi
    frequency_hi = LIGHT / wavelength_lo

    def phi_nu(frequency_hz: float) -> float:
        wavelength_m = LIGHT / frequency_hz
        jacobian_m_per_hz = LIGHT / (frequency_hz * frequency_hz)
        return thermal_phi_lambda(shape, wavelength_m) * jacobian_m_per_hz

    return simpson_log_frequency(phi_nu, frequency_lo, frequency_hi)


def validate_policy(policy: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    expected_top_level_keys = {
        "schemaVersion",
        "contractId",
        "localFrame",
        "surfaceConvention",
        "quantities",
        "equations",
        "currentProfiles",
        "promotionRequires",
    }
    if set(policy) != expected_top_level_keys:
        failures.append("policy top-level schema differs from the reviewed closed schema")
    if policy.get("schemaVersion") != 1:
        failures.append("policy schemaVersion must be 1")
    if policy.get("contractId") != "thin-visible-bolometric-branch-ledger-v1":
        failures.append("unexpected branch-ledger contractId")
    if policy.get("quantities") != EXPECTED_UNITS:
        failures.append("policy quantity units differ from the frozen SI contract")
    if policy.get("equations") != EXPECTED_EQUATIONS:
        failures.append("policy equations differ from the frozen ledger contract")
    if policy.get("localFrame") != "disk-comoving orthonormal frame":
        failures.append("policy local frame changed")
    if policy.get("surfaceConvention") != (
        "one disk face per unit comoving proper area and emitter proper time"
    ):
        failures.append("policy one-face surface convention changed")
    profiles = policy.get("currentProfiles")
    if not isinstance(profiles, dict):
        return failures + ["policy currentProfiles must be an object"]
    if set(profiles) != set(EXPECTED_PROFILE_IDS):
        failures.append("policy currentProfiles differs from the reviewed profile set")
    for source_id, profile_id in EXPECTED_PROFILE_IDS.items():
        row = profiles.get(source_id)
        if not isinstance(row, dict):
            failures.append(f"missing policy row for {source_id}")
            continue
        expected_row_keys = {
            "realismProfileId",
            "classification",
            "absoluteBolometricEnergyClaimAllowed",
            "scientificPromotionAllowed",
            "scientificPresentationAllowedOnlyWhenLabeledSurrogate",
            "cleanScientificReference",
        }
        if set(row) != expected_row_keys:
            failures.append(f"{source_id}: policy row differs from the reviewed closed schema")
        if row.get("realismProfileId") != profile_id:
            failures.append(f"{source_id}: wrong realismProfileId")
        if row.get("absoluteBolometricEnergyClaimAllowed") is not False:
            failures.append(f"{source_id}: absolute bolometric claim must fail closed")
        if row.get("scientificPromotionAllowed") is not False:
            failures.append(f"{source_id}: scientific promotion must remain false")
        if row.get("scientificPresentationAllowedOnlyWhenLabeledSurrogate") is not True:
            failures.append(f"{source_id}: labeled-surrogate scientific presentation policy missing")
        if row.get("classification") != EXPECTED_PROFILE_CLASSIFICATIONS[source_id]:
            failures.append(f"{source_id}: classification changed")
        if row.get("cleanScientificReference") != "thin-disk-visible-reference":
            failures.append(f"{source_id}: clean scientific reference changed")
    requirements = policy.get("promotionRequires")
    if requirements != EXPECTED_PROMOTION_REQUIREMENTS:
        failures.append("promotionRequires differs from the reviewed fail-closed gate")
    return failures


def make_ledger(
    f_acc_w_m2: float,
    f_advected_fraction: float,
    radiative_fractions: dict[str, float],
) -> dict[str, float]:
    if not math.isfinite(f_acc_w_m2) or f_acc_w_m2 < 0.0:
        raise LedgerError("F_acc must be finite and non-negative")
    if not math.isfinite(f_advected_fraction) or not 0.0 <= f_advected_fraction <= 1.0:
        raise LedgerError("f_advected must be finite and in [0,1]")
    if set(radiative_fractions) != {"body", "skin", "corona"}:
        raise LedgerError("radiative fractions must contain exactly body, skin, corona")
    if any(not math.isfinite(value) or value < 0.0 for value in radiative_fractions.values()):
        raise LedgerError("radiative fractions must be finite and non-negative")
    fraction_sum = math.fsum(radiative_fractions.values())
    if abs(fraction_sum - 1.0) > 2.0e-13:
        raise LedgerError("radiative fractions must sum to one")

    f_advected = f_acc_w_m2 * f_advected_fraction
    f_radiated = f_acc_w_m2 - f_advected
    branches = {
        name: f_radiated * fraction for name, fraction in radiative_fractions.items()
    }
    closure = math.fsum(branches.values()) + f_advected
    tolerance = 8.0 * math.ulp(max(f_acc_w_m2, 1.0))
    if abs(closure - f_acc_w_m2) > tolerance:
        raise LedgerError("cell energy ledger does not close")
    return {
        "F_acc": f_acc_w_m2,
        "F_body": branches["body"],
        "F_skin": branches["skin"],
        "F_corona": branches["corona"],
        "F_advected": f_advected,
        "F_radiated": f_radiated,
        "closure": closure,
    }


def evaluate_ledger_cases() -> tuple[list[dict[str, Any]], dict[str, float]]:
    cases = [
        {
            "name": "body_only_color_corrected",
            "F_acc": SIGMA_SB * 8_400.0**4,
            "f_advected": 0.0,
            "fractions": {"body": 1.0, "skin": 0.0, "corona": 0.0},
            "T_eff": 8_400.0,
            "f_col": 1.7,
            "skin_ratio": 2.0,
            "corona_ratio": 5.0,
        },
        {
            "name": "three_branch_radiative",
            "F_acc": 3.25e13,
            "f_advected": 0.0,
            "fractions": {"body": 0.73, "skin": 0.22, "corona": 0.05},
            "T_eff": 18_000.0,
            "f_col": 1.25,
            "skin_ratio": 2.6,
            "corona_ratio": 4.4,
        },
        {
            "name": "advective_three_branch",
            "F_acc": 7.6e18,
            "f_advected": 0.37,
            "fractions": {"body": 0.61, "skin": 0.29, "corona": 0.10},
            "T_eff": 2.4e6,
            "f_col": 2.0,
            "skin_ratio": 1.8,
            "corona_ratio": 3.9,
        },
        {
            "name": "fully_advected_zero_radiation",
            "F_acc": 9.0e11,
            "f_advected": 1.0,
            "fractions": {"body": 0.80, "skin": 0.15, "corona": 0.05},
            "T_eff": 32_000.0,
            "f_col": 1.4,
            "skin_ratio": 2.1,
            "corona_ratio": 4.8,
        },
    ]
    rows: list[dict[str, Any]] = []
    max_ledger_relative = 0.0
    max_shape_relative = 0.0
    max_frequency_shape_relative = 0.0
    max_spectrum_relative = 0.0
    max_frequency_spectrum_relative = 0.0
    max_color_correction_relative = 0.0

    for case in cases:
        ledger = make_ledger(case["F_acc"], case["f_advected"], case["fractions"])
        ledger_relative = abs(ledger["closure"] - ledger["F_acc"]) / max(ledger["F_acc"], 1.0)
        max_ledger_relative = max(max_ledger_relative, ledger_relative)

        source_color_temperature = case["T_eff"] * case["f_col"]
        shapes = {
            "body": ThermalShape(source_color_temperature, case["f_col"] ** -4),
            # Test fixtures only. These temperatures do not define production
            # hot-skin or corona physics.
            "skin": ThermalShape(source_color_temperature * case["skin_ratio"]),
            "corona": ThermalShape(source_color_temperature * case["corona_ratio"]),
        }
        shape_integrals: dict[str, float] = {}
        frequency_shape_integrals: dict[str, float] = {}
        spectrum_integrals: dict[str, float] = {}
        frequency_spectrum_integrals: dict[str, float] = {}
        spectrum_relative_errors: dict[str, float] = {}
        frequency_spectrum_relative_errors: dict[str, float] = {}
        for branch, shape in shapes.items():
            shape_integral = normalized_thermal_shape_integral(shape)
            shape_integrals[branch] = shape_integral
            shape_error = abs(shape_integral - 1.0)
            max_shape_relative = max(max_shape_relative, shape_error)
            frequency_shape_integral = normalized_thermal_frequency_shape_integral(shape)
            frequency_shape_integrals[branch] = frequency_shape_integral
            frequency_shape_error = abs(frequency_shape_integral - 1.0)
            max_frequency_shape_relative = max(
                max_frequency_shape_relative, frequency_shape_error
            )
            expected_flux = ledger[f"F_{branch}"]
            spectrum_integral = expected_flux * shape_integral
            spectrum_integrals[branch] = spectrum_integral
            relative = abs(spectrum_integral - expected_flux) / max(expected_flux, 1.0)
            spectrum_relative_errors[branch] = relative
            max_spectrum_relative = max(max_spectrum_relative, relative)
            frequency_spectrum_integral = expected_flux * frequency_shape_integral
            frequency_spectrum_integrals[branch] = frequency_spectrum_integral
            frequency_relative = abs(frequency_spectrum_integral - expected_flux) / max(
                expected_flux, 1.0
            )
            frequency_spectrum_relative_errors[branch] = frequency_relative
            max_frequency_spectrum_relative = max(
                max_frequency_spectrum_relative, frequency_relative
            )

        body_shape = shapes["body"]
        color_corrected_flux = body_shape.analytic_flux_w_m2
        expected_body_thermal_flux = SIGMA_SB * case["T_eff"] ** 4
        color_error = abs(color_corrected_flux - expected_body_thermal_flux) / expected_body_thermal_flux
        max_color_correction_relative = max(max_color_correction_relative, color_error)
        rows.append(
            {
                "name": case["name"],
                "units": {
                    "ledger": "W m^-2",
                    "spectralFluxDensity": "W m^-2 m^-1",
                    "frequencySpectralFluxDensity": "W m^-2 Hz^-1",
                    "shape": "m^-1",
                    "frequencyShape": "Hz^-1",
                },
                "input": {key: value for key, value in case.items() if key != "name"},
                "ledger": ledger,
                "ledgerRelativeError": ledger_relative,
                "shapeIntegrals": shape_integrals,
                "frequencyShapeIntegrals": frequency_shape_integrals,
                "spectrumIntegralsWm2": spectrum_integrals,
                "frequencySpectrumIntegralsWm2": frequency_spectrum_integrals,
                "spectrumRelativeErrors": spectrum_relative_errors,
                "frequencySpectrumRelativeErrors": frequency_spectrum_relative_errors,
                "colorCorrectionRelativeError": color_error,
            }
        )
    return rows, {
        "maxCellLedgerRelativeError": max_ledger_relative,
        "maxNormalizedShapeAbsoluteError": max_shape_relative,
        "maxFrequencyNormalizedShapeAbsoluteError": max_frequency_shape_relative,
        "maxBranchSpectrumRelativeError": max_spectrum_relative,
        "maxFrequencyBranchSpectrumRelativeError": max_frequency_spectrum_relative,
        "maxColorCorrectionRelativeError": max_color_correction_relative,
    }


def limb_angular_closure() -> dict[str, Any]:
    # Both production laws must satisfy 2 integral_0^1 mu L(mu)dmu = 1.
    # Simpson also checks the one-face flux-to-intensity conversion and the
    # explicit factor of two needed for a symmetric two-face annulus.
    intervals = 4096
    step = 1.0 / intervals
    test_spectral_flux = 4.25e12
    test_proper_area_m2 = 7.25
    laws: dict[str, Callable[[float], float]] = {
        "linear": lambda mu: 0.5 + 0.75 * mu,
        "scatteringLinearized": lambda mu: (3.0 / 7.0) * (1.0 + 2.0 * mu),
    }
    rows: dict[str, dict[str, float]] = {}
    for name, law in laws.items():
        weighted_terms: list[float] = []
        for index in range(intervals + 1):
            mu = index * step
            value = mu * law(mu)
            weight = 1.0 if index in (0, intervals) else (4.0 if index % 2 else 2.0)
            weighted_terms.append(weight * value)
        total = math.fsum(weighted_terms)
        integral_mu_limb = total * step / 3.0
        normalized = 2.0 * integral_mu_limb
        reconstructed = (
            2.0 * PI * (test_spectral_flux / PI) * integral_mu_limb
        )
        two_face_power = 2.0 * reconstructed * test_proper_area_m2
        expected_two_face_power = 2.0 * test_spectral_flux * test_proper_area_m2
        rows[name] = {
            "twoIntegralMuLimbDmu": normalized,
            "inputOneFaceSpectralFluxWm3": test_spectral_flux,
            "reconstructedOneFaceSpectralFluxWm3": reconstructed,
            "oneFaceRelativeError": abs(reconstructed - test_spectral_flux)
            / test_spectral_flux,
            "properAreaPerFaceM2": test_proper_area_m2,
            "reconstructedSymmetricTwoFacePowerWm": two_face_power,
            "expectedSymmetricTwoFacePowerWm": expected_two_face_power,
            "twoFaceRelativeError": abs(two_face_power - expected_two_face_power)
            / expected_two_face_power,
        }

    # Historical relative shape 0.4+0.6mu integrates to 0.8 and is an explicit
    # negative control for a missing angular-flux normalization.
    legacy_integral = 2.0 * (0.4 / 2.0 + 0.6 / 3.0)
    return {
        "laws": rows,
        "maxOneFaceRelativeError": max(row["oneFaceRelativeError"] for row in rows.values()),
        "maxTwoFaceRelativeError": max(row["twoFaceRelativeError"] for row in rows.values()),
        "legacyUnnormalizedLawIntegral": legacy_integral,
        "legacyUnnormalizedLawDeficit": 1.0 - legacy_integral,
    }


def parse_cmf_table() -> list[tuple[float, float, float]]:
    source = CMF_PATH.read_text(encoding="utf-8")
    array = source.split("constant float3 BH_CIE1931_CMF_5NM[81] = {", 1)[1].split("};", 1)[0]
    rows = [
        tuple(float(value) for value in match)
        for match in re.findall(
            r"float3\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)",
            array,
        )
    ]
    if len(rows) != 81:
        raise ValueError(f"expected 81 CIE rows, found {len(rows)}")
    return rows


def visible_luminance_proxy(temperature_k: float, cmf: list[tuple[float, float, float]]) -> float:
    # Exact default 5 nm sampling and 380--750 nm endpoint used by the current
    # production helper. The factor 683.002 is omitted because only ratios are
    # used below.
    xyz = [0.0, 0.0, 0.0]
    for index in range(75):  # 380 through 750 nm, inclusive
        wavelength_m = (380.0 + 5.0 * index) * 1.0e-9
        radiance_bin = planck_lambda(wavelength_m, temperature_k) * 5.0e-9
        for channel in range(3):
            xyz[channel] += radiance_bin * cmf[index][channel]
    rgb = (
        max(3.2406 * xyz[0] - 1.5372 * xyz[1] - 0.4986 * xyz[2], 0.0),
        max(-0.9689 * xyz[0] + 1.8758 * xyz[1] + 0.0415 * xyz[2], 0.0),
        max(0.0557 * xyz[0] - 0.2040 * xyz[1] + 1.0570 * xyz[2], 0.0),
    )
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def visible_proxy_counterexample() -> dict[str, Any]:
    cmf = parse_cmf_table()
    body_temperature = 18_000.0
    body_visible = visible_luminance_proxy(body_temperature, cmf)
    rows: list[dict[str, float]] = []
    for ratio in (1.58, 2.50, 3.80, 5.00):
        hot_temperature = body_temperature * ratio
        hot_visible = visible_luminance_proxy(hot_temperature, cmf)
        visible_equalizing_scale = body_visible / hot_visible
        bolometric_ratio_after_visible_equalization = visible_equalizing_scale * ratio**4
        rows.append(
            {
                "temperatureRatio": ratio,
                "visibleEqualizingScale": visible_equalizing_scale,
                "bolometricPowerRatioAfterVisibleEqualization": bolometric_ratio_after_visible_equalization,
            }
        )
    return {
        "fixture": "production CIE-1931/linear-RGB proxy at default 5 nm sampling",
        "bodyTemperatureK": body_temperature,
        "rows": rows,
        "maxDistanceFromBolometricUnity": max(
            abs(row["bolometricPowerRatioAfterVisibleEqualization"] - 1.0) for row in rows
        ),
        "interpretation": (
            "Equal emitted-frame visible luminance does not imply equal bolometric power; "
            "these ratios are diagnostics of the current normalization, not a proposed branch model."
        ),
    }


def evaluate_production_sources(
    compose: str,
    spectrum: str,
    params_visual: str,
    pipeline: str,
) -> list[str]:
    failures: list[str] = []
    spectral = code_without_comments(
        function_text(compose, "static inline ThinSpectralEmission comp_thin_spectral_emission")
    )
    hybrid = code_without_comments(
        function_text(compose, "static inline ThinHybridRealismSample comp_thin_hybrid_sample")
    )
    limb = code_without_comments(function_text(spectrum, "static inline float comp_limb_factor"))

    required_spectral = {
        "profile 5/6 branch": "C.realismProfile == 5u || C.realismProfile == 6u",
        "emitted visible body proxy": "bodyEmitLum0 = dot(max(bodyEmitRgb",
        "visible skin normalization": "skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum",
        "visible corona normalization": "coronaSourceNormalization = bodyEmitLum0 / max(coronaEmitLum",
        "fraction renormalization": "fBody /= fNorm",
        "body extra gain": "bodyHeat * sourceScale * fBody",
        "skin extra gain": "fSkin * skinDissipationLift",
        "atlas additive skin outside fractions": "e.skinRgb += comp_visible_blackbody_rgb_from_observed_temp",
    }
    for label, token in required_spectral.items():
        if token not in spectral:
            failures.append(f"thin-spectral path no longer exposes expected non-bolometric signature: {label}")

    required_hybrid = {
        "profile 5 branch": "C.realismProfile == 5u",
        "emitted visible body proxy": "bodyEmitLum0 = dot(max(bodyEmitSpectrum",
        "visible skin normalization": "skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum",
        "visible corona normalization": "coronaSourceNormalization = bodyEmitLum0 / max(coronaEmitLum",
        "fraction renormalization": "fBody /= norm",
        "extra dissipation gain": "localDissipationLift",
        "source amplitude outside fractions": "sourceAmplitude = bodyHeat * 1.08 * localDissipationLift",
    }
    for label, token in required_hybrid.items():
        if token not in hybrid:
            failures.append(f"hybrid profile-5 path no longer exposes expected non-bolometric signature: {label}")

    if any(token in spectral or token in hybrid for token in ("F_advected", "fAdvected")):
        failures.append("profiles 5/6 unexpectedly acquired an unreviewed advected-flux symbol")
    if any(token in spectral or token in hybrid for token in ("F_acc", "fAccBolometric")):
        failures.append("profiles 5/6 unexpectedly acquired an unreviewed F_acc symbol")
    if "return 0.5 + 0.75 * m" not in limb:
        failures.append("production flux-normalized linear limb law changed")
    if "return (3.0 / 7.0) * (1.0 + 2.0 * m)" not in limb:
        failures.append("production flux-normalized scattering limb law changed")

    profile_mapping_tokens = {
        5: 'realismProfileID = 5',
        6: 'realismProfileID = 6',
    }
    for profile_id, token in profile_mapping_tokens.items():
        if token not in params_visual:
            failures.append(f"ParamsBuilder no longer binds realism profile {profile_id}")
    for source_id, profile_name in {
        "canonical-visible-disk-v1": "canonical-visible-disk-v1",
        "cinematic-physical-disk-v1": "physics-constrained-cinematic-disk-v1",
        "physics-constrained-cinematic-disk-v1": "physics-constrained-cinematic-disk-v1",
    }.items():
        case_starts = [
            match.start()
            for match in re.finditer(
                rf"^\s+{re.escape(source_id)}(?:\||\))",
                pipeline,
                flags=re.MULTILINE,
            )
        ]
        if not case_starts:
            failures.append(f"pipeline source route missing: {source_id}")
            continue
        route_token = f'append_swift_default --realism-profile "{profile_name}"'
        if not any(route_token in pipeline[start : start + 5500] for start in case_starts):
            failures.append(f"pipeline source route no longer binds {source_id} to {profile_name}")
    return failures


def evaluate_disclosure(
    policy: dict[str, Any],
    manifest: dict[str, Any],
    source_docs: str,
    help_text: str,
    reference_docs: str,
) -> list[str]:
    failures = validate_policy(policy)
    sources = {
        row.get("id"): row
        for row in manifest.get("sourceModels", [])
        if isinstance(row, dict)
    }
    for source_id in EXPECTED_PROFILE_IDS:
        row = sources.get(source_id)
        if not isinstance(row, dict):
            failures.append(f"GUI manifest missing {source_id}")
            continue
        summary = str(row.get("summary", "")).lower()
        if "non-bolometric" not in summary:
            failures.append(f"GUI manifest does not disclose non-bolometric status for {source_id}")
        if "not" not in summary or not any(word in summary for word in ("scientific", "science")):
            failures.append(f"GUI manifest does not reject a scientific-solution claim for {source_id}")
        if source_id not in help_text:
            failures.append(f"runtime source-model help missing {source_id}")

    help_lower = help_text.lower()
    if help_lower.count("non-bolometric") < 3:
        failures.append("runtime source-model help must disclose all three profile-5/6 public sources")
    for source_id in EXPECTED_PROFILE_IDS:
        public_row = re.search(
            rf"^\| `{re.escape(source_id)}` \|.*$", source_docs, flags=re.MULTILINE
        )
        public_text = public_row.group(0).lower() if public_row else ""
        if "bolometric" not in public_text or "surrogate" not in public_text:
            failures.append(
                f"source registry public row lacks non-bolometric surrogate status: {source_id}"
            )
    for token in (
        "No claim of bolometric energy conservation",
        "body/skin/corona spectra share a bolometric energy",
    ):
        if token not in source_docs:
            failures.append(f"source registry missing disclosure token: {token}")
    for token in (
        "`FAIL-PROMOTION` for absolute-energy claims",
        "F_nu,i = F_lambda,i lambda^2 / c",
        "dL_lambda,i = 2 F_lambda,i dA_proper",
        "It does **not** mean profiles 5/6 conserve physical accretion power.",
    ):
        if token not in reference_docs:
            failures.append(f"reference contract missing fail-closed token: {token}")
    return failures


def run_help() -> str:
    completed = subprocess.run(
        ["bash", "Blackhole/run_pipeline.sh", "--help", "source-models"],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
        timeout=20.0,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"source-model help failed with {completed.returncode}: {completed.stderr.strip()}"
        )
    return completed.stdout


def rejected(action: Callable[[], Any]) -> tuple[bool, str]:
    try:
        action()
    except (LedgerError, ValueError, RuntimeError) as error:
        return True, str(error)
    return False, "mutation was accepted"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    compose = COMPOSE_PATH.read_text(encoding="utf-8")
    spectrum = SPECTRUM_PATH.read_text(encoding="utf-8")
    params_visual = PARAMS_VISUAL_PATH.read_text(encoding="utf-8")
    pipeline = PIPELINE_PATH.read_text(encoding="utf-8")
    manifest = json.loads(GUI_MANIFEST_PATH.read_text(encoding="utf-8"))
    source_docs = SOURCE_DOC_PATH.read_text(encoding="utf-8")
    reference_docs = REFERENCE_DOC_PATH.read_text(encoding="utf-8")
    help_text = run_help()

    ledger_rows, ledger_metrics = evaluate_ledger_cases()
    angular = limb_angular_closure()
    visible_counterexample = visible_proxy_counterexample()
    production_failures = evaluate_production_sources(compose, spectrum, params_visual, pipeline)
    disclosure_failures = evaluate_disclosure(
        policy, manifest, source_docs, help_text, reference_docs
    )

    invalid_ledger_cases: dict[str, tuple[bool, str]] = {
        "fraction_sum": rejected(
            lambda: make_ledger(1.0e12, 0.1, {"body": 0.7, "skin": 0.3, "corona": 0.1})
        ),
        "negative_fraction": rejected(
            lambda: make_ledger(1.0e12, 0.1, {"body": 1.1, "skin": -0.1, "corona": 0.0})
        ),
        "missing_branch": rejected(
            lambda: make_ledger(1.0e12, 0.1, {"body": 0.8, "skin": 0.2})
        ),
        "invalid_advected_fraction": rejected(
            lambda: make_ledger(1.0e12, 1.01, {"body": 0.8, "skin": 0.15, "corona": 0.05})
        ),
        "nonfinite_flux": rejected(
            lambda: make_ledger(math.nan, 0.1, {"body": 0.8, "skin": 0.15, "corona": 0.05})
        ),
    }

    illegal_policy = copy.deepcopy(policy)
    illegal_policy["currentProfiles"]["canonical-visible-disk-v1"][
        "absoluteBolometricEnergyClaimAllowed"
    ] = True
    policy_mutation_rejected = bool(validate_policy(illegal_policy))

    illegal_scientific_policy = copy.deepcopy(policy)
    illegal_scientific_policy["currentProfiles"]["canonical-visible-disk-v1"][
        "scientificPromotionAllowed"
    ] = True
    scientific_policy_mutation_rejected = bool(validate_policy(illegal_scientific_policy))

    mutated_compose = compose.replace(
        "skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum",
        "skinSourceNormalization = 1.0 / max(skinEmitLum",
        1,
    )
    source_mutation_rejected = bool(
        evaluate_production_sources(mutated_compose, spectrum, params_visual, pipeline)
    )
    mutated_help = help_text.replace("Non-bolometric", "Visible", 2).replace(
        "not bolometric", "visually normalized", 1
    )
    help_mutation_rejected = bool(
        evaluate_disclosure(policy, manifest, source_docs, mutated_help, reference_docs)
    )
    mutated_reference_docs = reference_docs.replace(
        "`FAIL-PROMOTION` for absolute-energy claims",
        "`PASS-PROMOTION` for absolute-energy claims",
        1,
    )
    reference_contract_mutation_rejected = bool(
        evaluate_disclosure(
            policy, manifest, source_docs, help_text, mutated_reference_docs
        )
    )

    # f_col^-3 would overproduce the bolometric flux by f_col. This explicit
    # negative control protects the f_col^-4 dilution exponent rather than only
    # checking a self-consistent normalized shape.
    color_control_temperature = 19_000.0
    color_control_factor = 1.7
    wrong_color_flux = (
        color_control_factor ** -3
        * SIGMA_SB
        * (color_control_factor * color_control_temperature) ** 4
    )
    correct_color_flux = SIGMA_SB * color_control_temperature**4
    wrong_color_relative_error = abs(wrong_color_flux - correct_color_flux) / correct_color_flux

    gates = {
        "stage0_cell_ledger_closes": ledger_metrics["maxCellLedgerRelativeError"] <= 2.0e-15,
        "stage0_branch_shapes_integrate_to_one": ledger_metrics[
            "maxNormalizedShapeAbsoluteError"
        ] <= 1.0e-9,
        "stage0_frequency_shapes_integrate_to_one_with_jacobian": ledger_metrics[
            "maxFrequencyNormalizedShapeAbsoluteError"
        ] <= 1.0e-9,
        "stage0_branch_spectra_integrate_to_F_i": ledger_metrics[
            "maxBranchSpectrumRelativeError"
        ] <= 1.0e-9,
        "stage0_frequency_spectra_integrate_to_F_i": ledger_metrics[
            "maxFrequencyBranchSpectrumRelativeError"
        ] <= 1.0e-9,
        "stage0_color_correction_preserves_bolometric_flux": ledger_metrics[
            "maxColorCorrectionRelativeError"
        ] <= 2.0e-15,
        "stage0_flux_normalized_limb_closes_per_face": angular[
            "maxOneFaceRelativeError"
        ]
        <= 2.0e-15,
        "stage0_symmetric_two_face_power_closes": angular["maxTwoFaceRelativeError"]
        <= 2.0e-15,
        "legacy_unnormalized_limb_law_is_rejected": abs(
            angular["legacyUnnormalizedLawDeficit"] - 0.2
        )
        <= 2.0e-15,
        "missing_fcol_minus4_is_rejected": wrong_color_relative_error >= 0.5,
        "visible_equalization_is_demonstrably_not_bolometric": visible_counterexample[
            "maxDistanceFromBolometricUnity"
        ] >= 0.25,
        "production_nonbolometric_signatures_are_bound": not production_failures,
        "scientific_absolute_energy_claim_is_fail_closed": not disclosure_failures,
        "invalid_ledgers_are_rejected": all(result[0] for result in invalid_ledger_cases.values()),
        "illegal_policy_promotion_is_rejected": policy_mutation_rejected,
        "illegal_scientific_policy_promotion_is_rejected": scientific_policy_mutation_rejected,
        "production_signature_mutation_is_rejected": source_mutation_rejected,
        "runtime_help_disclosure_mutation_is_rejected": help_mutation_rejected,
        "reference_contract_promotion_mutation_is_rejected": reference_contract_mutation_rejected,
    }
    audit_passed = all(gates.values())

    tracked = [
        POLICY_PATH,
        REFERENCE_DOC_PATH,
        COMPOSE_PATH,
        SPECTRUM_PATH,
        CMF_PATH,
        PARAMS_VISUAL_PATH,
        PIPELINE_PATH,
        GUI_MANIFEST_PATH,
        SOURCE_DOC_PATH,
        Path(__file__).resolve(),
    ]
    report = {
        "phase": "SRC-ENERGY-0 thin visible bolometric branch-ledger Stage-0",
        "passed": audit_passed,
        "stage0ReferencePassed": all(
            value for key, value in gates.items() if key.startswith("stage0_")
        ),
        "productionAssessment": "FAIL-PROMOTION",
        "productionScientificPromotionPassed": False,
        "absoluteBolometricEnergyClaimAllowed": False,
        "gates": gates,
        "equations": policy["equations"],
        "frame": policy["localFrame"],
        "surfaceConvention": policy["surfaceConvention"],
        "units": policy["quantities"],
        "thresholds": {
            "cellLedgerRelative": 2.0e-15,
            "normalizedShapeAbsolute": 1.0e-9,
            "branchSpectrumRelative": 1.0e-9,
            "frequencyShapeAbsolute": 1.0e-9,
            "frequencyBranchSpectrumRelative": 1.0e-9,
            "colorCorrectionRelative": 2.0e-15,
            "angularClosureRelative": 2.0e-15,
        },
        "metrics": {
            **ledger_metrics,
            "maxOneFaceAngularClosureRelativeError": angular["maxOneFaceRelativeError"],
            "maxTwoFaceAngularClosureRelativeError": angular["maxTwoFaceRelativeError"],
            "wrongFcolMinus3RelativeError": wrong_color_relative_error,
        },
        "ledgerCases": ledger_rows,
        "angularClosure": angular,
        "visibleProxyCounterexample": visible_counterexample,
        "productionAudit": {
            "profileIds": EXPECTED_PROFILE_IDS,
            "failures": production_failures,
            "detectedCurrentProperties": [
                "380--750 nm CIE/linear-RGB emitted-frame luminance normalizes skin and corona to the body proxy",
                "bodyHeat/sourceScale and dissipation lifts remain outside normalized branch fractions",
                "atlas activity can add skin radiance after the three-way fraction normalization",
                "no source-owned F_acc or F_advected is carried by profiles 5/6",
            ],
        },
        "disclosureAudit": {
            "failures": disclosure_failures,
            "runtimeHelpExecuted": True,
            "profiles": policy["currentProfiles"],
        },
        "failClosedNegativeControls": {
            "invalidLedgers": {
                name: {"rejected": result[0], "message": result[1]}
                for name, result in invalid_ledger_cases.items()
            },
            "illegalPolicyPromotionRejected": policy_mutation_rejected,
            "illegalScientificPolicyPromotionRejected": scientific_policy_mutation_rejected,
            "productionSignatureMutationRejected": source_mutation_rejected,
            "runtimeHelpDisclosureMutationRejected": help_mutation_rejected,
            "referenceContractPromotionMutationRejected": reference_contract_mutation_rejected,
            "wrongFcolMinus3RelativeError": wrong_color_relative_error,
        },
        "provenance": {
            str(path.relative_to(ROOT)): {"sha256": sha256(path), "bytes": path.stat().st_size}
            for path in tracked
        },
        "limitations": [
            "The Planck shapes used for skin/corona are test fixtures for normalization only; they are not proposed production plasma spectra.",
            "The validator is a binary64 CPU equation oracle plus source/disclosure audit; no production Metal branch flux is exported or compared.",
            "The JSON is an audit/promotion gate, not a runtime authorization system or self-authenticating image format; scientific presentation remains available only as a labeled surrogate diagnostic.",
            "Current profiles 5/6 remain visible-band phenomenological surrogates and must not support an absolute accretion-power, luminosity, spectrum, exposure, or instrument claim.",
            "Promotion still requires physical dissipation fractions, F_advected, full emitted spectra, per-cell GPU ledgers, annulus convergence, and an independent comparison.",
        ],
    }
    report_path = args.out_dir / "bolometric_branch_ledger_reference.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": audit_passed,
                "stage0ReferencePassed": report["stage0ReferencePassed"],
                "productionAssessment": report["productionAssessment"],
                "productionScientificPromotionPassed": False,
                "gates": gates,
                "metrics": report["metrics"],
                "report": str(report_path),
            },
            indent=2,
            sort_keys=True,
        )
    )
    if not audit_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
