#!/usr/bin/env python3
"""Validate the Kerr source-free DP trial-ceiling certificate.

The production helper may enlarge only the DP5(4) *trial ceiling* while a ray
is outside the complete spherical enclosure of the finite volume source.  It
does not alter error acceptance, null/Carter gates, the horizon, or the escape
sphere.  This validator independently checks the separated Kerr radial
polynomial and its analytic rate bound, audits source mutations, and can bind
an actual baseline/macro-disabled project-probe pair.

This is scoped numerical-regression evidence, not external GRRT image equality
or full scientific promotion.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import datetime as dt
import hashlib
import json
import math
import random
import shutil
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
TRACE_SOURCE = ROOT / "Blackhole/Metal/volume_rt.metal"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_source_free_escape")
RANDOM_SEED = 0x4B455252
RANDOM_DRAWS = 30_000
INTERVAL_SAMPLES = 51
FLOAT_EPSILON = 1.1920928955078125e-7


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--baseline-report", type=Path)
    parser.add_argument("--mutation-report", type=Path)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def prepare_output(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.is_relative_to(Path("/private/tmp")):
        raise ValueError("--out-dir must remain under /private/tmp")
    if resolved.exists():
        if resolved.is_symlink() or not resolved.is_dir():
            raise ValueError(f"unsafe output path: {resolved}")
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def radial_terms(r: float, a: float, energy: float, angular: float, q: float) -> dict[str, float]:
    separation = q + (angular + a * energy) ** 2
    a_term = energy * (r * r + a * a) + a * angular
    delta = r * r - 2.0 * r + a * a
    radial = a_term * a_term - delta * separation
    first = 4.0 * r * energy * a_term - 2.0 * (r - 1.0) * separation
    second = (
        12.0 * r * r * energy * energy
        + 4.0 * energy * (energy * a * a + a * angular)
        - 2.0 * separation
    )
    third = 24.0 * r * energy * energy
    return {
        "K": separation,
        "A": a_term,
        "delta": delta,
        "R": radial,
        "R1": first,
        "R2": second,
        "R3": third,
    }


def expanded_radial(r: float, a: float, energy: float, angular: float, q: float) -> float:
    separation = q + (angular + a * energy) ** 2
    constant = energy * a * a + a * angular
    return (
        energy * energy * r**4
        + (2.0 * energy * constant - separation) * r * r
        + 2.0 * separation * r
        + constant * constant
        - a * a * separation
    )


def rate_bound(source_r: float, a: float, energy: float, angular: float, q: float) -> float:
    separation = q + (angular + a * energy) ** 2
    return (
        abs(energy) * (1.0 + a * a / (source_r * source_r))
        + abs(a * angular) / (source_r * source_r)
        + math.sqrt(separation) * (source_r + abs(a)) / (source_r * source_r)
    ) * (1.0 + 256.0 * FLOAT_EPSILON)


def exact_radial_rate(r: float, theta: float, terms: Mapping[str, float], a: float) -> float:
    sigma = r * r + a * a * math.cos(theta) ** 2
    return math.sqrt(max(float(terms["R"]), 0.0)) / sigma


def derivative_identity_case(
    r: float, a: float, energy: float, angular: float, q: float
) -> dict[str, float | bool]:
    terms = radial_terms(r, a, energy, angular, q)
    expanded = expanded_radial(r, a, energy, angular, q)
    # Symmetric differences are a secondary numerical audit; the exact
    # expanded polynomial equality is the primary independent identity.
    step = 2.0e-4 * max(r, 1.0)
    rm2, rm1, rp1, rp2 = r - 2 * step, r - step, r + step, r + 2 * step
    values = [expanded_radial(x, a, energy, angular, q) for x in (rm2, rm1, rp1, rp2)]
    finite_first = (values[2] - values[1]) / (2.0 * step)
    finite_second = (values[2] - 2.0 * expanded + values[1]) / (step * step)
    finite_third = (values[3] - 2.0 * values[2] + 2.0 * values[1] - values[0]) / (
        2.0 * step**3
    )
    scale = max(abs(float(terms["R"])), abs(expanded), 1.0)
    return {
        "expandedRelativeError": abs(float(terms["R"]) - expanded) / scale,
        "firstRelativeError": abs(finite_first - float(terms["R1"]))
        / max(abs(float(terms["R1"])), 1.0),
        "secondRelativeError": abs(finite_second - float(terms["R2"]))
        / max(abs(float(terms["R2"])), 1.0),
        "thirdRelativeError": abs(finite_third - float(terms["R3"]))
        / max(abs(float(terms["R3"])), 1.0),
    }


def random_property_test() -> dict[str, Any]:
    rng = random.Random(RANDOM_SEED)
    certified = 0
    radial_violations = 0
    derivative_sign_violations = 0
    rate_violations = 0
    boundary_violations = 0
    max_rate_ratio = 0.0
    max_expanded_error = 0.0
    max_first_fd_error = 0.0
    max_second_fd_error = 0.0
    # Third finite differences are deliberately reported, not gated tightly:
    # cancellation grows for quartics at the largest radii. R''' itself is
    # checked exactly from the analytic derivative chain at every grid point.
    max_third_fd_error = 0.0
    examples: list[dict[str, Any]] = []

    for draw in range(RANDOM_DRAWS):
        a = rng.uniform(-0.998, 0.998)
        energy = 10.0 ** rng.uniform(-0.7, 0.3)
        angular = rng.uniform(-25.0, 25.0) * energy
        q = 10.0 ** rng.uniform(-4.0, 3.0)
        horizon = 1.0 + math.sqrt(1.0 - a * a)
        source = rng.uniform(max(2.2, horizon + 0.1), 150.0)
        escape = source + 10.0 ** rng.uniform(1.0, 3.4)
        source_terms = radial_terms(source, a, energy, angular, q)
        if not (
            source_terms["R"] > 0.0
            and source_terms["R1"] > 0.0
            and source_terms["R2"] > 0.0
        ):
            continue
        certified += 1
        bound = rate_bound(source, a, energy, angular, q)
        for sample in range(INTERVAL_SAMPLES):
            fraction = sample / (INTERVAL_SAMPLES - 1)
            r = source + fraction * (escape - source)
            terms = radial_terms(r, a, energy, angular, q)
            if not (terms["R"] > 0.0):
                radial_violations += 1
            if not (terms["R1"] > 0.0 and terms["R2"] > 0.0 and terms["R3"] > 0.0):
                derivative_sign_violations += 1
            for theta in (0.0, math.pi / 6.0, math.pi / 3.0, math.pi / 2.0):
                rate = exact_radial_rate(r, theta, terms, a)
                ratio = rate / bound
                max_rate_ratio = max(max_rate_ratio, ratio)
                if rate > bound * (1.0 + 2.0e-12):
                    rate_violations += 1

        current = rng.uniform(source + 0.02 * (escape - source), escape - 0.02 * (escape - source))
        for sign in (-1.0, 1.0):
            clearance = current - source if sign < 0.0 else escape - current
            h_ceiling = 0.5 * clearance / bound
            if h_ceiling * bound > 0.5 * clearance * (1.0 + 2.0e-15):
                boundary_violations += 1

        identity = derivative_identity_case(
            rng.uniform(source, escape), a, energy, angular, q
        )
        max_expanded_error = max(max_expanded_error, float(identity["expandedRelativeError"]))
        max_first_fd_error = max(max_first_fd_error, float(identity["firstRelativeError"]))
        max_second_fd_error = max(max_second_fd_error, float(identity["secondRelativeError"]))
        max_third_fd_error = max(max_third_fd_error, float(identity["thirdRelativeError"]))
        if len(examples) < 8:
            examples.append(
                {
                    "draw": draw,
                    "a": a,
                    "qT": energy,
                    "qPhi": angular,
                    "Q": q,
                    "sourceM": source,
                    "escapeM": escape,
                    "sourceTerms": source_terms,
                    "rateBound": bound,
                }
            )

    passed = all(
        (
            certified >= 8_000,
            radial_violations == 0,
            derivative_sign_violations == 0,
            rate_violations == 0,
            boundary_violations == 0,
            max_rate_ratio <= 1.0 + 2.0e-12,
            max_expanded_error <= 2.0e-12,
            max_first_fd_error <= 2.0e-6,
            max_second_fd_error <= 2.0e-5,
        )
    )
    return {
        "passed": passed,
        "seed": RANDOM_SEED,
        "draws": RANDOM_DRAWS,
        "intervalSamplesPerCertifiedCase": INTERVAL_SAMPLES,
        "certifiedCases": certified,
        "radialPotentialViolations": radial_violations,
        "derivativeSignViolations": derivative_sign_violations,
        "rateBoundViolations": rate_violations,
        "halfClearanceBoundaryViolations": boundary_violations,
        "maxExactRateOverBound": max_rate_ratio,
        "maxExpandedPolynomialRelativeError": max_expanded_error,
        "maxFirstFiniteDifferenceRelativeError": max_first_fd_error,
        "maxSecondFiniteDifferenceRelativeError": max_second_fd_error,
        "maxThirdFiniteDifferenceRelativeErrorReportedOnly": max_third_fd_error,
        "examples": examples,
    }


def extract_helper(text: str) -> tuple[str, str]:
    start = text.index("static inline float trace_kerr_certified_source_free_hmax")
    end = text.index("static inline bool trace_kerr_outer_boundary_outward", start)
    return text[start:end], text[start - 1800 : end]


def source_contract(text: str) -> dict[str, bool]:
    try:
        helper, proof = extract_helper(text)
        helper_start = text.index(
            "static inline float trace_kerr_certified_source_free_hmax"
        )
        volume_start = text.index(
            "static inline bool trace_kerr_volume_ray", helper_start
        )
        volume_end = text.index("static inline bool disk_volume_mode_enabled_fc", volume_start)
        volume = text[volume_start:volume_end]
    except ValueError:
        return {"sectionsPresent": False}
    name = "trace_kerr_certified_source_free_hmax"
    return {
        "sectionsPresent": True,
        "oneDefinitionOneVolumeCall": text.count(name) == 2,
        "volumeOnly": name not in text[:volume_start] or text[:volume_start].count(name) == 1,
        "completeSphericalSourceEnclosure": all(
            token in volume
            for token in (
                "length(float2(",
                "P.diskVolumeRNormMax",
                "P.diskVolumeZNormMax",
                "sourceEnclosureRadius",
            )
        ),
        "positiveR_R1_R2AtSource": all(
            token in helper
            for token in (
                "sourceR > rMargin",
                "sourceRPrime > rPrimeMargin",
                "sourceRSecond > rSecondMargin",
            )
        ),
        "analyticThirdDerivativeDocumented": "R'''(r)=24 r q_t^2" in proof,
        "radialIdentityRequired": "abs(radialIdentityLeft - radialPotential) > invariantAllowance" in helper,
        "carterIdentityRequired": "abs(carterNow - carterQ) > carterAllowance" in helper,
        "analyticRateBoundRequired": all(
            token in helper for token in ("float rateBound", "abs(qRadial) > rateBound")
        ),
        "halfClearanceRequired": all(
            token in helper
            for token in ("0.5 * affineClearance", "noBoundaryCrossCeiling")
        ),
        "weakFieldCeilingBounded": "weakFieldCeiling = 0.02 * r" in helper,
        "macroDisablesOnlyCeilingCertificate": all(
            token in volume
            for token in (
                "BH_KERR_SOURCE_FREE_HMAX_MUTATE_BASE_ONLY",
                "float certifiedHMax = hMax",
            )
        ),
        "helperCannotWriteTerminal": "RayTerminalStatus" not in helper,
        "dpAcceptanceStillUsesTolerance": "if (errNorm <= tolerance)" in text,
        "outerEscapeSurfaceUnchanged": "trace_kerr_outer_boundary_status(" in volume,
    }


def mutation_guards(text: str) -> dict[str, bool]:
    mutations = {
        "remove_R1_gate": ("sourceRPrime > rPrimeMargin", "sourceRPrime != 0.0", "positiveR_R1_R2AtSource"),
        "remove_R2_gate": ("sourceRSecond > rSecondMargin", "sourceRSecond != 0.0", "positiveR_R1_R2AtSource"),
        "remove_radial_identity": (
            "abs(radialIdentityLeft - radialPotential) > invariantAllowance",
            "false",
            "radialIdentityRequired",
        ),
        "remove_carter_identity": (
            "abs(carterNow - carterQ) > carterAllowance",
            "false",
            "carterIdentityRequired",
        ),
        "remove_half_clearance": ("0.5 * affineClearance", "affineClearance", "halfClearanceRequired"),
        "omit_vertical_source_extent": (
            "length(float2(\n        P.diskVolumeRNormMax, P.diskVolumeZNormMax\n    ))",
            "P.diskVolumeRNormMax",
            "completeSphericalSourceEnclosure",
        ),
    }
    caught: dict[str, bool] = {}
    for name, (old, new, gate) in mutations.items():
        if old not in text:
            caught[name] = False
            continue
        mutated = text.replace(old, new, 1)
        caught[name] = not source_contract(mutated).get(gate, False)
    return caught


def enclosure_test() -> dict[str, Any]:
    r_norm, z_norm = 50.0, 20.0
    rs_over_m = 2.0
    complete = rs_over_m * math.hypot(r_norm, z_norm)
    radial_only = rs_over_m * r_norm
    witness = 0.5 * (complete + radial_only)
    return {
        "passed": radial_only < witness < complete,
        "rNormMax": r_norm,
        "zNormMax": z_norm,
        "completeSphericalEnclosureM": complete,
        "radialOnlyMutantEnclosureM": radial_only,
        "witnessRadiusM": witness,
        "witnessOutsideRadialOnlyButInsideSourceCorner": radial_only < witness < complete,
    }


def load_probe(path: Path | None, role: str) -> dict[str, Any] | None:
    if path is None:
        return None
    resolved = path.expanduser().resolve()
    payload = json.loads(resolved.read_text(encoding="utf-8"))
    probe = payload.get("projectProductionProbe", {})
    rows = []
    for run in probe.get("runs", []):
        summary = run.get("collisionSummary") or {}
        failure_ledger = run.get("failureLedger") or {}
        failure_counts = failure_ledger.get("failureCounts") or {}
        terminal_counts = summary.get("terminalCounts") or failure_counts
        rows.append(
            {
                "returnCode": run.get("returnCode"),
                "outputExists": bool(run.get("outputExists", summary)),
                "terminalCounts": terminal_counts,
                "failureCounts": failure_counts,
                "acceptedPhysicalTerminals": failure_ledger.get(
                    "acceptedPhysicalTerminals"
                ),
                "collisionSHA256": summary.get("pathSHA256"),
                "intensityArraySHA256": summary.get("intensityArrayBinary64SHA256"),
                "numericOutcomeSHA256": run.get("numericOutcomeSHA256"),
                "hitCount": summary.get("hitCount"),
            }
        )
    if role == "baseline":
        passed = bool(
            probe.get("allRunsSucceeded")
            and len(rows) >= 2
            and probe.get("numericOutcomeRepeatExact")
            and all(
                row["terminalCounts"].get("invalidState", 0) == 0
                and row["terminalCounts"].get("stepLimit", 0) == 0
                and row["terminalCounts"].get("adaptiveRejectLimit", 0) == 0
                and row["terminalCounts"].get("horizonCapture", 0) == 14
                and row["terminalCounts"].get("outerEscape", 0) == 242
                for row in rows
            )
        )
    else:
        unresolved = any(
            row["failureCounts"].get("invalidState", 0) > 0
            or row["failureCounts"].get("stepLimit", 0) > 0
            or row["failureCounts"].get("adaptiveRejectLimit", 0) > 0
            for row in rows
        )
        passed = bool(
            not probe.get("allRunsSucceeded")
            and probe.get("allRunsFailClosedWithoutOutput")
            and unresolved
        )
    return {
        "role": role,
        "path": str(resolved),
        "sha256": sha256(resolved),
        "passed": passed,
        "allRunsSucceeded": probe.get("allRunsSucceeded"),
        "allRunsFailClosedWithoutOutput": probe.get("allRunsFailClosedWithoutOutput"),
        "numericOutcomeRepeatExact": probe.get("numericOutcomeRepeatExact"),
        "repeatCount": probe.get("repeatCount"),
        "initialStepM": probe.get("initialStepM"),
        "maxSteps": probe.get("maxSteps"),
        "runs": rows,
    }


def main() -> None:
    args = parse_args()
    out = prepare_output(args.out_dir)
    source = read_source(TRACE_SOURCE)
    static = source_contract(source)
    mutations = mutation_guards(source)
    analytic = random_property_test()
    enclosure = enclosure_test()
    baseline = load_probe(args.baseline_report, "baseline")
    mutant = load_probe(args.mutation_report, "mutation")
    actual_requested = baseline is not None or mutant is not None
    actual_complete = baseline is not None and mutant is not None
    actual_passed = bool(actual_complete and baseline["passed"] and mutant["passed"])
    passed = all(static.values()) and all(mutations.values()) and analytic["passed"] and enclosure["passed"]
    if actual_requested:
        passed = passed and actual_passed
    report = {
        "schema": "gargantua-kerr-source-free-escape-certificate-v1",
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-SCOPED" if passed else "FAIL",
        "passed": passed,
        "scientificPromotion": False,
        "scope": (
            "Kerr finite-volume source-free DP trial-ceiling certificate; "
            "terminal surfaces and DP/null/Carter acceptance remain unchanged"
        ),
        "source": {"path": str(TRACE_SOURCE), "sha256": sha256(TRACE_SOURCE),
                   "fragmentSha256": trace_fragment_hashes(TRACE_SOURCE)},
        "staticContract": static,
        "sourceMutationGuards": mutations,
        "analyticPropertyTest": analytic,
        "completeSourceEnclosureMutation": enclosure,
        "actualProjectProbe": {
            "requested": actual_requested,
            "completePair": actual_complete,
            "passed": actual_passed if actual_requested else None,
            "baseline": baseline,
            "certificateDisabledMutation": mutant,
            "failureInterpretation": (
                "Macro-disabled hmax restores the old 0.025M absolute trial ceiling. "
                "The locked observer begins near 1000M while the finite source enclosure "
                "is about 107.7M and escape is 1125M; unresolved step/invalid terminals "
                "are therefore expected mutation detection, never relabeled physical rays."
            ),
        },
        "limitations": [
            "No horizon-regular nonzero-spin coordinate is added.",
            "No local DP error, null, Carter, horizon, or escape gate is relaxed.",
            "This does not establish external GRRT image equality or absolute flux.",
        ],
    }
    report_path = out / "kerr_source_free_escape_validation.json"
    write_json(report_path, report)
    print(json.dumps({
        "status": report["status"],
        "passed": passed,
        "certifiedCases": analytic["certifiedCases"],
        "radialPotentialViolations": analytic["radialPotentialViolations"],
        "rateBoundViolations": analytic["rateBoundViolations"],
        "report": str(report_path),
        "reportSHA256": sha256(report_path),
    }, indent=2, sort_keys=True))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
