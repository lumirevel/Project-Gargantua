#!/usr/bin/env python3
"""Independently validate the RT-COV-1b local applicability/exclusion policy.

This gate does not validate a rendered image.  It freezes the distinction
between invalid plasma state, the common sigma source cut, the published
Dexter hot-electron coefficient domain, and a coefficient evaluation.  It also
audits the production/debug wiring, compiles the Metal translation unit, and
requires targeted source mutations to be rejected.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import datetime as dt
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path("/private/tmp/bh_rt_covariant_hot_domain_policy")
PATHS = {
    "integral": ROOT / "Blackhole/integral.metal",
    "grmhd": ROOT / "Blackhole/Metal/VolumeTransport/grmhd.metal",
    "volume": ROOT / "Blackhole/Metal/volume_rt.metal",
    "commit": ROOT / "Blackhole/Metal/VolumeTransport/commit.metal",
    "compose": ROOT / "Blackhole/Metal/Compose/helpers.metalh",
    "policy": ROOT / "Blackhole/Sources/Params/ParamsBuilderPolicy.swift",
    "setup": ROOT / "Blackhole/Sources/Render/Core/RenderSetup.swift",
    "outputs": ROOT / "Blackhole/Sources/Render/Core/RenderOutputs.swift",
    "cli": ROOT / "Blackhole/Sources/App/CLI.swift",
    "metalCollision": ROOT / "Blackhole/Metal/gr_math.metal",
    "swiftCollision": ROOT / "Blackhole/Sources/Core/ABI/PackedParams.swift",
}

EE_CGS = 4.80320680e-10
CL_CGS = 2.99792458e10
ME_CGS = 9.1093826e-28
THETAE_MIN_EXCLUSIVE = 3.0
NU_OVER_NUC_MIN_EXCLUSIVE = 1.0
SIGMA_MAX_INCLUSIVE = 1.0


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def braced_block(source: str, token: str) -> str:
    cursor = 0
    while True:
        start = source.find(token, cursor)
        if start < 0:
            return ""
        brace = source.find("{", start + len(token))
        semicolon = source.find(";", start + len(token))
        if brace >= 0 and (semicolon < 0 or brace < semicolon):
            break
        cursor = start + len(token)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    return ""


def nu_critical_hz(magnetic_gauss: float, theta_e: float, sin_pitch: float) -> float:
    return (
        3.0
        * EE_CGS
        * magnetic_gauss
        * sin_pitch
        * theta_e
        * theta_e
        / (4.0 * math.pi * ME_CGS * CL_CGS)
    )


def classify(
    *,
    rho_code: float,
    sigma: float,
    density_cm3: float,
    magnetic_gauss: float,
    theta_e: float,
    sin_pitch: float,
    frequency_hz: float,
) -> str:
    values = (
        rho_code,
        sigma,
        density_cm3,
        magnetic_gauss,
        theta_e,
        sin_pitch,
        frequency_hz,
    )
    if not all(math.isfinite(value) for value in values):
        return "invalid"
    if (
        rho_code <= 0.0
        or sigma < 0.0
        or density_cm3 < 0.0
        or magnetic_gauss < 0.0
        or theta_e <= 0.0
        or sin_pitch < 0.0
        or sin_pitch > 1.0
        or frequency_hz <= 0.0
    ):
        return "invalid"
    if sigma > SIGMA_MAX_INCLUSIVE:
        return "magnetization-excluded"
    if density_cm3 == 0.0 or magnetic_gauss == 0.0 or sin_pitch == 0.0:
        return "evaluated-zero-boundary"
    if not theta_e > THETAE_MIN_EXCLUSIVE:
        return "coefficient-domain-excluded"
    nu_c = nu_critical_hz(magnetic_gauss, theta_e, sin_pitch)
    if not math.isfinite(nu_c) or nu_c <= 0.0:
        return "invalid"
    if not frequency_hz > NU_OVER_NUC_MIN_EXCLUSIVE * nu_c:
        return "coefficient-domain-excluded"
    return "evaluated"


def semantic_boundary_gate() -> dict[str, Any]:
    base = {
        "rho_code": 1.0,
        "sigma": 0.5,
        "density_cm3": 1.0e8,
        "magnetic_gauss": 30.0,
        "theta_e": 10.0,
        "sin_pitch": 0.7,
        "frequency_hz": 2.3e11,
    }
    nu_c = nu_critical_hz(
        base["magnetic_gauss"], base["theta_e"], base["sin_pitch"]
    )
    cases = {
        "finite_hot_evaluated": (base, "evaluated"),
        "theta_exactly_three_excluded": (
            {**base, "theta_e": 3.0},
            "coefficient-domain-excluded",
        ),
        "theta_nextafter_above_three_evaluated": (
            {**base, "theta_e": math.nextafter(3.0, math.inf)},
            "evaluated",
        ),
        "frequency_exactly_nuc_excluded": (
            {**base, "frequency_hz": nu_c},
            "coefficient-domain-excluded",
        ),
        "frequency_nextafter_above_nuc_evaluated": (
            {**base, "frequency_hz": math.nextafter(nu_c, math.inf)},
            "evaluated",
        ),
        "sigma_exactly_one_not_magnetization_excluded": (
            {**base, "sigma": 1.0, "theta_e": 3.0},
            "coefficient-domain-excluded",
        ),
        "sigma_nextafter_above_one_precedes_cold_domain": (
            {
                **base,
                "sigma": math.nextafter(1.0, math.inf),
                "theta_e": 3.0,
            },
            "magnetization-excluded",
        ),
        "zero_field_is_valid_exact_zero_before_hot_gate": (
            {**base, "magnetic_gauss": 0.0, "theta_e": 0.5},
            "evaluated-zero-boundary",
        ),
        "negative_temperature_invalid": (
            {**base, "theta_e": -1.0},
            "invalid",
        ),
        "nonfinite_temperature_invalid": (
            {**base, "theta_e": math.nan},
            "invalid",
        ),
    }
    rows = []
    for name, (inputs, expected) in cases.items():
        actual = classify(**inputs)
        rows.append(
            {
                "name": name,
                "expected": expected,
                "actual": actual,
                "passed": actual == expected,
            }
        )
    return {
        "passed": all(row["passed"] for row in rows),
        "nuCriticalWitnessHz": nu_c,
        "rows": rows,
    }


def collision_layout_gate(metal: str, swift: str) -> dict[str, Any]:
    metal_block = braced_block(metal, "struct CollisionInfo")
    swift_block = braced_block(swift, "struct CollisionInfo")
    common_fields = (
        "hit",
        "ct",
        "T",
        "terminalStatus",
        "v_disk",
        "direct_world",
        "noise",
        "emit_r_norm",
        "emit_phi",
        "emit_z_norm",
    )
    no_new_ledger_fields = all(
        token not in metal_block + swift_block
        for token in (
            "coefficientDomainExcluded",
            "magnetizationExcluded",
            "temp4Scaled",
            "tempScaleK",
        )
    )
    stride_assertion = "MemoryLayout<CollisionInfo>.stride == 64" in swift
    passed = (
        bool(metal_block)
        and bool(swift_block)
        and all(field in metal_block and field in swift_block for field in common_fields)
        and no_new_ledger_fields
        and stride_assertion
    )
    return {
        "passed": passed,
        "stableFields": list(common_fields),
        "ledgerFieldsAbsentFromABI": no_new_ledger_fields,
        "swiftStrideAssertion64": stride_assertion,
        "metalBlockSha256": sha256_bytes(metal_block.encode()),
        "swiftBlockSha256": sha256_bytes(swift_block.encode()),
    }


def source_audit(sources: Mapping[str, str]) -> dict[str, bool]:
    grmhd = sources["grmhd"]
    volume = sources["volume"]
    commit = sources["commit"]
    helper = braced_block(
        grmhd,
        "static inline uint disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1",
    )
    segment = braced_block(
        volume, "static inline bool volume_integrate_kerr_covariant_segment_v1"
    )
    sigma_index = segment.find("sigma > RTCovariantGRMHDSigmaMaximumInclusiveV1")
    coefficient_index = segment.find(
        "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1("
    )
    checks = {
        "tri_state_constants": all(
            token in grmhd
            for token in (
                "RTCovariantThermalCoefficientInvalidV1 = 0u",
                "RTCovariantThermalCoefficientEvaluatedV1 = 1u",
                "RTCovariantThermalCoefficientDomainExcludedV1 = 2u",
            )
        ),
        "strict_theta_threshold_three": (
            "RTCovariantDexterThetaeMinimumExclusiveV1 = 3.0" in grmhd
            and "thetae > RTCovariantDexterThetaeMinimumExclusiveV1" in helper
        ),
        "strict_frequency_threshold_one": (
            "RTCovariantDexterNuOverNuCriticalMinimumExclusiveV1 = 1.0" in grmhd
            and "float logPhysicalNuRatio = precise::log(nuHz) - logNuCritical" in helper
            and "logPhysicalNuRatio > precise::log(" in helper
            and "RTCovariantDexterNuOverNuCriticalMinimumExclusiveV1" in helper
        ),
        "physical_nuc_separate_from_pinned_floor": all(
            token in helper
            for token in (
                "float nuCriticalHz",
                "float synchDenominatorMass = fourPi * electronMassG",
                "float synchDenominator = synchDenominatorMass * speedLightCmS",
                "float nuS = nuCriticalHz + 1.0",
                "float logPhysicalNuRatio = precise::log(nuHz) - logNuCritical",
            )
        ),
        "two_domain_exclusion_returns": (
            helper.count("return RTCovariantThermalCoefficientDomainExcludedV1;")
            == 2
        ),
        "analytic_zero_boundary_precedes_hot_gate_and_is_not_excluded": (
            "neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0" in helper
            and helper.find("neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0")
            < helper.find("thetae > RTCovariantDexterThetaeMinimumExclusiveV1")
            and helper.find(
                "return RTCovariantThermalCoefficientEvaluatedV1;",
                helper.find("neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0"),
            )
            < helper.find("thetae > RTCovariantDexterThetaeMinimumExclusiveV1")
        ),
        "no_theta_clamp_in_helper_or_strict_segment": (
            "clamp(thetae" not in helper
            and "max(thetae" not in helper
            and "precise::exp(vol0.y)" in segment
            and "precise::exp(clamp(vol0.y" not in segment
        ),
        "sigma_cut_inclusive_and_precedes_coefficient": (
            "RTCovariantGRMHDSigmaMaximumInclusiveV1 = 1.0" in grmhd
            and sigma_index >= 0
            and coefficient_index > sigma_index
        ),
        "disjoint_thread_local_ledgers": all(
            token in volume
            for token in (
                "float coefficientDomainExcludedPathRs;",
                "float magnetizationExcludedPathRs;",
                "uint  coefficientDomainExcludedSamples;",
                "uint  magnetizationExcludedSamples;",
                "A.coefficientDomainExcludedSamples += 1u;",
                "A.magnetizationExcludedSamples += 1u;",
            )
        ),
        "debug_ledger_payload_fixed": all(
            token in commit
            for token in (
                "info.emit_r_norm = float(volumeA.coefficientDomainExcludedSamples)",
                "info.emit_phi = max(volumeA.coefficientDomainExcludedPathRs, 0.0)",
                "info.emit_r_norm = float(volumeA.magnetizationExcludedSamples)",
                "info.emit_phi = max(volumeA.magnetizationExcludedPathRs, 0.0)",
                "info.emit_z_norm = max(volumeA.pathRs, 0.0)",
            )
        ),
        "debug_ids_66_67_are_explicitly_admitted": all(
            token in volume
            for token in (
                "P.diskGrmhdDebugView == 66u",
                "P.diskGrmhdDebugView == 67u",
            )
        ) and all(
            token in sources["policy"]
            for token in ("diskGrmhdDebugID = 66", "diskGrmhdDebugID = 67")
        ),
        "compose_maps_debug_ids": all(
            token in sources["compose"] for token in ("analysisMode == 76u", "analysisMode == 77u")
        ),
        "host_uses_finite_positive_unclamped_field": all(
            token in sources["setup"] + sources["outputs"]
            for token in (
                "grmhdFinitePositiveThetaeField",
                "grmhdThetaeMinimum > 0.0",
                "hot-electron-domain-benchmark-only-not-full-snapshot-paper-grade",
            )
        ),
        "metadata_freezes_domain_and_debug_payload": all(
            token in sources["setup"] + sources["outputs"] + sources["cli"]
            for token in (
                "Theta_e>3-strict-after-local-interpolation",
                "nu_emit/nu_c>1-strict",
                "excludedSampleCount",
                "excludedPathRs",
                "totalValidSamplePathRs",
                "fit-not-evaluated-successful-zero-not-excluded",
            )
        ),
        "full_snapshot_promotion_is_false": (
            "grmhdFullSnapshotPaperGradeClaimAllowed: false" in sources["outputs"]
            and '"fullSnapshotPaperGradeClaimAllowed": false' in sources["setup"]
        ),
    }
    return checks


def mutation_gate(sources: Mapping[str, str]) -> dict[str, Any]:
    mutations = {
        "lower_theta_threshold_to_one": (
            "grmhd",
            "RTCovariantDexterThetaeMinimumExclusiveV1 = 3.0",
            "RTCovariantDexterThetaeMinimumExclusiveV1 = 1.0",
            "strict_theta_threshold_three",
        ),
        "make_frequency_boundary_inclusive": (
            "grmhd",
            "logPhysicalNuRatio > precise::log(",
            "logPhysicalNuRatio >= precise::log(",
            "strict_frequency_threshold_one",
        ),
        "clamp_theta_in_strict_segment": (
            "volume",
            "precise::exp(vol0.y)",
            "precise::exp(clamp(vol0.y, 0.0, 20.0))",
            "no_theta_clamp_in_helper_or_strict_segment",
        ),
        "turn_one_domain_exclusion_into_invalid": (
            "grmhd",
            "return RTCovariantThermalCoefficientDomainExcludedV1;",
            "return RTCovariantThermalCoefficientInvalidV1;",
            "two_domain_exclusion_returns",
        ),
        "reverse_sigma_cut": (
            "volume",
            "sigma > RTCovariantGRMHDSigmaMaximumInclusiveV1",
            "sigma < RTCovariantGRMHDSigmaMaximumInclusiveV1",
            "sigma_cut_inclusive_and_precedes_coefficient",
        ),
        "erase_excluded_sample_count_payload": (
            "commit",
            "info.emit_r_norm = float(volumeA.coefficientDomainExcludedSamples)",
            "info.emit_r_norm = 0.0",
            "debug_ledger_payload_fixed",
        ),
    }
    rows = []
    for name, (key, old, new, expected_failed_check) in mutations.items():
        if old not in sources[key]:
            rows.append(
                {
                    "name": name,
                    "passed": False,
                    "reason": "mutation target absent",
                }
            )
            continue
        mutated = dict(sources)
        mutated[key] = mutated[key].replace(old, new, 1)
        checks = source_audit(mutated)
        rows.append(
            {
                "name": name,
                "expectedFailedCheck": expected_failed_check,
                "observed": checks[expected_failed_check],
                "passed": checks[expected_failed_check] is False,
            }
        )
    return {"passed": all(row["passed"] for row in rows), "rows": rows}


def compile_metal(out_dir: Path) -> dict[str, Any]:
    air = out_dir / "integral.air"
    command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metal",
        "-c",
        str(PATHS["integral"]),
        "-o",
        str(air),
    ]
    completed = subprocess.run(
        command, cwd=ROOT, text=True, capture_output=True, check=False
    )
    return {
        "passed": completed.returncode == 0 and air.is_file(),
        "command": command,
        "returnCode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "air": str(air),
        "airSha256": sha256_file(air) if air.is_file() else None,
    }


def main() -> int:
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)
    missing = [str(path) for path in PATHS.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing source files: " + ", ".join(missing))
    sources = {key: read_source(path) for key, path in PATHS.items()}
    source_checks = source_audit(sources)
    semantic = semantic_boundary_gate()
    mutations = mutation_gate(sources)
    collision = collision_layout_gate(
        sources["metalCollision"], sources["swiftCollision"]
    )
    metal = compile_metal(OUT_DIR)
    passed = all(source_checks.values()) and all(
        (semantic["passed"], mutations["passed"], collision["passed"], metal["passed"])
    )
    report = {
        "schemaVersion": "gargantua-rt-covariant-hot-domain-policy-v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-SCOPED-RT-COV-1B-HOT-DOMAIN-POLICY" if passed else "FAIL",
        "passed": passed,
        "scientificPromotion": False,
        "fullSnapshotPaperGradeClaimAllowed": False,
        "scope": "local-unpolarized-thermal-coefficient-applicability-and-exclusion-ledgers",
        "classificationPrecedence": [
            "invalid",
            "magnetization-excluded(sigma>1)",
            "analytic-exact-zero-boundary(ne=0-or-B=0-or-sinPitch=0;fit-not-evaluated;not-excluded)",
            "coefficient-domain-excluded(Theta_e<=3-or-nu_emit<=nu_c)",
            "fit-evaluated",
        ],
        "coefficientDomain": {
            "thetaE": "Theta_e>3-strict",
            "frequency": "nu_emit/nu_c>1-strict",
            "nuCriticalDefinition": "nu_c=(3/2)*(e*B/(2*pi*m_e*c))*sin(theta_B)*Theta_e^2",
            "pinnedImplementationEvaluation": "nu_s=nu_c+1-Hz",
            "outsideDomain": "j_nu=alpha_nu=0;not-invalid",
            "analyticExactZeroBoundary": "fit-not-evaluated;successful-zero;not-counted-as-exclusion",
        },
        "references": {
            "paper": {
                "title": "A public code for general relativistic, polarised radiative transfer around spinning black holes",
                "author": "Jason Dexter",
                "arxiv": "https://arxiv.org/abs/1602.03184",
                "scopeEvidence": "Appendix-A fit comparison states the parameters of interest Theta_e>3 and nu/nu_c>1; the derivation is ultrarelativistic.",
            },
            "pinnedIpole": {
                "repository": "https://github.com/AFD-Illinois/ipole",
                "commit": "7f7a482cf91125aeeeb9c431485bba680e8941d7",
                "member": "src/symphony/maxwell_juettner_fits.c",
                "memberSha256": "63325439441c8f4be1997a148777b7d7a63ac406e3c3da14f8712ef0fe5c02e6",
            },
        },
        "sourceChecks": source_checks,
        "semanticBoundaryGate": semantic,
        "mutationGate": mutations,
        "collisionInfoABI": collision,
        "metalCompile": metal,
        "sources": {
            key: {
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256_file(path),
                **({"fragmentSha256": trace_fragment_hashes(path)}
                   if path.name == "volume_rt.metal" else {}),
            }
            for key, path in PATHS.items()
        },
    }
    report_path = OUT_DIR / "rt_covariant_hot_domain_policy_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "passed": passed,
                "report": str(report_path),
                "sourceChecks": f"{sum(source_checks.values())}/{len(source_checks)}",
                "boundaryRows": len(semantic["rows"]),
                "mutationRows": len(mutations["rows"]),
                "metalCompiled": metal["passed"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
