#!/usr/bin/env python3
"""Fail closed on GRMHD local-source dependence on the RT integrator step.

The local comoving coefficients j'_nu and alpha'_nu are material/source
properties at the sampled state. An integrator subdivision length may multiply
those coefficients in the transfer update, but it must not alter them.

There is not yet a column-aware Compton solver in the production GRMHD path.
Consequently, a claimed physical calibration must use a unit Compton boost.
The historical fixed-0.5-m visible proxy is permitted only in the explicitly
uncalibrated/code-unit surrogate path.
"""
from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "grmhd": ROOT / "Blackhole/Metal/VolumeTransport/grmhd.metal",
    "volume_rt": ROOT / "Blackhole/Metal/volume_rt.metal",
}
OUT = Path("/private/tmp/bh_grmhd_compton_subdivision_invariance.json")
SUBDIVISIONS = (1, 2, 4, 8)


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
    raise ValueError(f"unterminated function body: {signature}")


def call_text(source: str, callee: str) -> str:
    start = source.find(f"{callee}(")
    if start < 0:
        raise ValueError(f"missing call: {callee}")
    opening = source.find("(", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "(":
            depth += 1
        elif source[index] == ")":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValueError(f"unterminated call: {callee}")


def block_text(source: str, marker: str) -> str:
    start = source.find(marker)
    if start < 0:
        raise ValueError(f"missing block marker: {marker}")
    brace = source.find("{", start)
    if brace < 0:
        raise ValueError(f"missing block body: {marker}")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValueError(f"unterminated block: {marker}")


def without_comments(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


def evaluate_static(texts: dict[str, str]) -> tuple[list[str], dict[str, bool], float | None]:
    failures: list[str] = []
    checks: dict[str, bool] = {}
    grmhd = texts["grmhd"]
    volume = texts["volume_rt"]

    try:
        components = without_comments(
            function_text(
                grmhd,
                "static inline GrmhdRtComponents disk_visible_rt_components",
            )
        )
        coeffs = without_comments(
            function_text(grmhd, "static inline void disk_visible_rt_coeffs")
        )
        surrogate_gate = without_comments(
            function_text(
                grmhd,
                "static inline bool disk_grmhd_legacy_compton_surrogate_enabled",
            )
        )
        compton_block = without_comments(
            block_text(
                components,
                "if (disk_grmhd_legacy_compton_surrogate_enabled(U)",
            )
        )
        production_call = without_comments(
            call_text(volume, "disk_visible_rt_components")
        )
    except ValueError as error:
        return [str(error)], {"static_structure_parseable": False}, None

    checks["local_component_has_no_segment_path"] = "segmentPathM" not in components
    checks["coefficient_wrapper_has_no_segment_path"] = "segmentPathM" not in coeffs
    checks["grmhd_source_has_no_segment_path_token"] = "segmentPathM" not in grmhd
    checks["production_call_does_not_pass_substep"] = (
        "dsGRMHDPhysicalM" not in production_call
    )
    checks["surrogate_gate_is_fail_closed_on_claim"] = bool(
        re.search(
            r"return\s+!\s*grmhd_physical_units_calibration_claimed\s*\(\s*U\s*\)\s*;",
            surrogate_gate,
        )
    )
    checks["surrogate_gate_does_not_test_only_valid_calibration"] = (
        "grmhd_physical_units_calibrated" not in surrogate_gate
    )
    checks["compton_factor_is_inside_surrogate_gate"] = (
        "disk_compton_spectral_factor(" in compton_block
        and components.count("disk_compton_spectral_factor(") == 1
    )
    checks["surrogate_path_is_used_only_inside_gate"] = (
        "GRMHD_LEGACY_COMPTON_SURROGATE_PATH_M" in compton_block
        and grmhd.count("GRMHD_LEGACY_COMPTON_SURROGATE_PATH_M") == 2
    )

    path_match = re.search(
        r"constant\s+float\s+GRMHD_LEGACY_COMPTON_SURROGATE_PATH_M"
        r"\s*=\s*([0-9eE.+-]+)\s*;",
        grmhd,
    )
    surrogate_path_m: float | None = None
    if path_match:
        surrogate_path_m = float(path_match.group(1))
    checks["legacy_surrogate_path_is_explicit_and_finite"] = (
        surrogate_path_m is not None
        and math.isfinite(surrogate_path_m)
        and surrogate_path_m > 0.0
    )

    for label, passed in checks.items():
        if not passed:
            failures.append(f"static contract failed: {label}")
    return failures, checks, surrogate_path_m


def clamp(value: float, lower: float, upper: float) -> float:
    return min(max(value, lower), upper)


def compton_spectral_factor(
    nu: float,
    nu_seed: float,
    thetae_dim: float,
    tau_es: float,
) -> float:
    """Mirror disk_compton_spectral_factor without changing its model."""
    y = 4.0 * max(thetae_dim, 1.0e-6) * max(tau_es, tau_es * tau_es)
    if not y > 1.0e-5:
        return 1.0
    y_eff = clamp(y, 1.0e-4, 3.0)
    alpha_c = clamp(-1.5 + math.sqrt(2.25 + 4.0 / y_eff), 0.45, 4.0)
    nu_safe = max(nu, 1.0e9)
    nu_s = max(nu_seed, 1.0e9)
    ratio = max(nu_safe / nu_s, 1.0)
    nu_cut = 3.0 * max(thetae_dim, 1.0e-6) * 1.236e20
    nu_cut = clamp(nu_cut, 1.0e13, 1.0e18)
    cutoff = math.exp(-max((nu_safe - nu_s) / nu_cut, 0.0))
    tail_amplitude = clamp(y / (1.0 + y), 0.0, 0.55)
    tail_shape = ratio ** (-alpha_c) * cutoff
    return clamp(1.0 + tail_amplitude * tail_shape, 1.0, 1.55)


def boosted_emissivity(
    base_j: float,
    thin_gate: float,
    a_base: float,
    path_m: float,
    kappa_es: float,
    kappa_total: float,
    nu: float,
    nu_seed: float,
    thetae: float,
) -> float:
    tau_es = clamp(
        a_base * path_m * kappa_es / max(kappa_total, 1.0e-30),
        0.0,
        2.0,
    )
    factor = compton_spectral_factor(nu, nu_seed, thetae, tau_es)
    boost = 1.0 + (max(factor, 1.0) - 1.0) * (0.40 * thin_gate)
    return base_j * boost


def invariant(values: list[float], tolerance: float = 2.0e-13) -> bool:
    scale = max(max(abs(value) for value in values), 1.0)
    return max(values) - min(values) <= tolerance * scale


def evaluate_numeric(surrogate_path_m: float | None) -> tuple[list[str], dict[str, Any]]:
    failures: list[str] = []
    if surrogate_path_m is None:
        return ["numeric contract cannot run without parsed surrogate path"], {}

    # One fixed local fluid/radiation state. Only the integrator subdivision
    # changes. Values are selected to keep the historical negative control away
    # from clamps so a ds-dependent implementation is observably non-invariant.
    state = {
        "baseJ": 7.25,
        "alpha": 0.19,
        "thinGate": 0.82,
        "aBase": 1.0,
        "kappaEs": 0.34,
        "kappaTotal": 0.40,
        "nu": 8.0e14,
        "nuSeed": 4.0e14,
        "thetae": 0.20,
        "totalPathM": 2.0,
    }

    calibrated_rows: list[dict[str, float | int]] = []
    claimed_invalid_rows: list[dict[str, float | int]] = []
    surrogate_rows: list[dict[str, float | int]] = []
    old_bad_rows: list[dict[str, float | int]] = []
    for subdivisions in SUBDIVISIONS:
        ds_m = state["totalPathM"] / subdivisions

        # Production policy: every calibration claim disables this unsupported
        # local proxy. A malformed claim is rejected by the caller and also
        # remains fail-closed to boost=1 if this helper is evaluated.
        calibrated_rows.append(
            {
                "N": subdivisions,
                "dsM": ds_m,
                "jPrimeNu": state["baseJ"],
                "alphaPrimeNu": state["alpha"],
                "boost": 1.0,
            }
        )
        claimed_invalid_rows.append(
            {
                "N": subdivisions,
                "dsM": ds_m,
                "jPrimeNu": state["baseJ"],
                "alphaPrimeNu": state["alpha"],
                "boost": 1.0,
            }
        )

        surrogate_j = boosted_emissivity(
            state["baseJ"],
            state["thinGate"],
            state["aBase"],
            surrogate_path_m,
            state["kappaEs"],
            state["kappaTotal"],
            state["nu"],
            state["nuSeed"],
            state["thetae"],
        )
        surrogate_rows.append(
            {
                "N": subdivisions,
                "dsM": ds_m,
                "jPrimeNu": surrogate_j,
                "alphaPrimeNu": state["alpha"],
                "surrogatePathM": surrogate_path_m,
            }
        )

        # Negative control mirrors the removed defect: use the integrator ds as
        # a local optical-depth estimate. The validator must reject this series.
        old_bad_j = boosted_emissivity(
            state["baseJ"],
            state["thinGate"],
            state["aBase"],
            ds_m,
            state["kappaEs"],
            state["kappaTotal"],
            state["nu"],
            state["nuSeed"],
            state["thetae"],
        )
        old_bad_rows.append(
            {
                "N": subdivisions,
                "dsM": ds_m,
                "jPrimeNu": old_bad_j,
                "alphaPrimeNu": state["alpha"],
            }
        )

    numeric_contracts = {
        "calibrated": calibrated_rows,
        "calibrationClaimedButInvalid": claimed_invalid_rows,
        "uncalibratedSurrogate": surrogate_rows,
        "removedDsDependentNegativeControl": old_bad_rows,
    }
    for label, rows in (
        ("calibrated", calibrated_rows),
        ("calibration-claimed-invalid", claimed_invalid_rows),
        ("uncalibrated-surrogate", surrogate_rows),
    ):
        for coefficient in ("jPrimeNu", "alphaPrimeNu"):
            values = [float(row[coefficient]) for row in rows]
            if not invariant(values):
                failures.append(
                    f"{label} {coefficient} changes under N={list(SUBDIVISIONS)}"
                )

    old_bad_values = [float(row["jPrimeNu"]) for row in old_bad_rows]
    negative_detected = not invariant(old_bad_values)
    if not negative_detected:
        failures.append("numeric negative control did not detect ds-dependent emissivity")
    numeric_contracts["negativeControlDetected"] = negative_detected
    numeric_contracts["oldBadRelativeSpread"] = (
        (max(old_bad_values) - min(old_bad_values))
        / max(abs(old_bad_values[0]), 1.0e-30)
    )
    numeric_contracts["state"] = state
    return failures, numeric_contracts


def static_negative_controls(texts: dict[str, str]) -> list[dict[str, Any]]:
    controls: list[dict[str, Any]] = []

    mutations = (
        (
            "surrogate_gate_opened_for_calibrated_claim",
            "grmhd",
            "return !grmhd_physical_units_calibration_claimed(U);",
            "return true;",
            "surrogate_gate_is_fail_closed_on_claim",
        ),
        (
            "integrator_step_reintroduced_into_local_source",
            "grmhd",
            "float nuComov,\n                                                           constant Params& P,",
            "float nuComov,\n                                                           float segmentPathM,\n                                                           constant Params& P,",
            "local_component_has_no_segment_path",
        ),
        (
            "production_call_passes_integrator_step",
            "volume_rt",
            "nuComov, P, U",
            "nuComov, dsGRMHDPhysicalM, P, U",
            "production_call_does_not_pass_substep",
        ),
    )
    for name, target, old, new, expected_check in mutations:
        mutated = dict(texts)
        if old not in mutated[target]:
            controls.append(
                {
                    "name": name,
                    "detected": False,
                    "reason": "mutation anchor missing",
                }
            )
            continue
        mutated[target] = mutated[target].replace(old, new, 1)
        failures, checks, _ = evaluate_static(mutated)
        controls.append(
            {
                "name": name,
                "detected": not checks.get(expected_check, True),
                "expectedFailedCheck": expected_check,
                "failures": failures,
            }
        )
    return controls


def main() -> int:
    texts = {name: read_source(path) for name, path in SOURCES.items()}
    static_failures, static_checks, surrogate_path_m = evaluate_static(texts)
    numeric_failures, numeric = evaluate_numeric(surrogate_path_m)
    negative_controls = static_negative_controls(texts)
    negative_control_failures = [
        f"static negative control was not detected: {control['name']}"
        for control in negative_controls
        if not control["detected"]
    ]
    failures = static_failures + numeric_failures + negative_control_failures

    report = {
        "schemaVersion": 1,
        "validator": "grmhd-compton-subdivision-invariance",
        "passed": not failures,
        "contract": {
            "subdivisions": list(SUBDIVISIONS),
            "localCoefficients": "j'_nu and alpha'_nu do not consume integrator ds",
            "calibrationClaimed": "unsupported local Compton boost is exactly 1",
            "uncalibrated": (
                "historical fixed-column visible proxy is isolated as a surrogate"
            ),
        },
        "staticChecks": static_checks,
        "numeric": numeric,
        "negativeControls": negative_controls,
        "failures": failures,
        "sources": {
            name: {
                "path": str(path),
                "sha256": sha256(path),
                **({"fragmentSha256": trace_fragment_hashes(path)}
                   if path.name == "volume_rt.metal" else {}),
            }
            for name, path in SOURCES.items()
        },
        "scientificPromotion": False,
        "limitations": [
            "This gate does not implement or validate a column-aware Compton solver.",
            "The uncalibrated fixed-path branch remains a phenomenological visible surrogate.",
            "The numeric mirror tests this local contract; Metal compilation is a separate gate.",
        ],
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
