#!/usr/bin/env python3
"""Validate radius-resolved returning-radiation reprocessing generations.

This is an internal numerical/contract validator. It does not promote the
experimental model to an external Cunningham/KERRBB-equivalent transfer.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_multibounce")
XCODE = Path("/Applications/Xcode.app/Contents/Developer")
XCODE_SWIFTC = XCODE / "Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc"
XCODE_SDK = XCODE / "Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"

# Re-frozen after RR-EVENT-2 replaced the biased r_+*1.001 capture surface and
# linear landing interpolation with bracketed cubic-Hermite dense output. The
# new event path independently agrees with pinned SIM5 landing radii to
# <2e-7 relative error. These are first-bounce path/landing scalars only; the
# former floor/capped enhancement profile is intentionally not an oracle.
FIRST_BOUNCE_BASELINE = {
    -0.9: {
        "returningFraction": 0.008345873405737452,
        "returnedIncidentPowerFraction": 0.008919931335837919,
        "capturedFraction": 0.002757834398621257,
        "escapedFraction": 0.9888962921956397,
    },
    0.0: {
        "returningFraction": 0.015093260484962706,
        "returnedIncidentPowerFraction": 0.017414804423854516,
        "capturedFraction": 0.010370731358586145,
        "escapedFraction": 0.974536008156449,
    },
    0.9: {
        "returningFraction": 0.07371773244778373,
        "returnedIncidentPowerFraction": 0.08279846147636684,
        "capturedFraction": 0.057838770152388995,
        "escapedFraction": 0.8684434973998298,
    },
}


def swift_toolchain() -> tuple[str, list[str], dict[str, str]]:
    swiftc = str(XCODE_SWIFTC) if XCODE_SWIFTC.exists() else (shutil.which("swiftc") or "swiftc")
    sdk_args: list[str] = []
    env = os.environ.copy()
    if XCODE.exists():
        env["DEVELOPER_DIR"] = str(XCODE)
    if XCODE_SDK.exists():
        # Explicit SDK selection avoids a CommandLineTools/Xcode version split.
        sdk_args = ["-sdk", str(XCODE_SDK)]
        env["SDKROOT"] = str(XCODE_SDK)
    return swiftc, sdk_args, env


def multiply(matrix: list[float], rows: int, columns: int, source: list[float]) -> list[float]:
    return [
        sum(matrix[row * columns + column] * source[column] for column in range(columns))
        for row in range(rows)
    ]


def synthetic_expected(bounces: int) -> dict[str, object]:
    k_emit = [0.10, 0.04, 0.02, 0.12]
    k_out = [0.08, 0.10, 0.04, 0.06]
    epsilon = 0.75
    primary = [2.0, 1.0]
    primary_power = sum(primary)
    source = primary
    deposited = [0.0, 0.0]
    generations = []
    total_incident = 0.0
    total_reprocessed = 0.0
    for bounce in range(1, bounces + 1):
        incident = multiply(k_emit, 2, 2, source)
        output = multiply(k_out, 2, 2, source)
        incident_power = sum(incident)
        reprocessed = [epsilon * value for value in incident]
        generations.append(
            {
                "bounce": bounce,
                "emitted": sum(source) / primary_power,
                "incident": incident_power / primary_power,
                "reprocessed": sum(reprocessed) / primary_power,
            }
        )
        total_incident += incident_power / primary_power
        total_reprocessed += sum(reprocessed) / primary_power
        deposited = [deposited[i] + epsilon * output[i] for i in range(2)]
        source = reprocessed
    return {
        "bounces": bounces,
        "output": deposited,
        "totalIncident": total_incident,
        "totalReprocessed": total_reprocessed,
        "generations": generations,
    }


def relative_error(lhs: float, rhs: float) -> float:
    return abs(lhs - rhs) / max(abs(rhs), 1.0e-30)


def max_abs_nested(lhs: object, rhs: object) -> float:
    if isinstance(lhs, dict) and isinstance(rhs, dict):
        return max((max_abs_nested(lhs[key], rhs[key]) for key in rhs), default=0.0)
    if isinstance(lhs, list) and isinstance(rhs, list):
        return max((max_abs_nested(a, b) for a, b in zip(lhs, rhs)), default=0.0)
    if isinstance(lhs, (int, float)) and isinstance(rhs, (int, float)):
        return abs(float(lhs) - float(rhs))
    return 0.0 if lhs == rhs else math.inf


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    harness = OUT / "main.swift"
    binary = OUT / "validate_multibounce"
    harness.write_text(
        r'''
import Foundation

func doubles(_ values: [Double]) -> String {
    "[" + values.map { String(format: "%.17g", $0) }.joined(separator: ",") + "]"
}

func generations(_ values: [ReturningRadiation.GenerationDiagnostic]) -> String {
    "[" + values.map { g in
        "{\"bounce\":\(g.bounce),\"emitted\":\(g.emittedPowerFraction),\"incident\":\(g.incidentPowerFraction),\"reprocessed\":\(g.reprocessedPowerFraction),\"returnedPath\":\(g.returningPathPowerFraction),\"captured\":\(g.capturedPathPowerFraction),\"escaped\":\(g.escapedPathPowerFraction),\"invalid\":\(g.invalidPathPowerFraction),\"ledgerResidual\":\(g.directionalLedgerResidual),\"radialResidual\":\(g.radialDepositionResidual)}"
    }.joined(separator: ",") + "]"
}

let syntheticKernel = ReturningRadiation.RadialTransferKernel(
    emitterBinCount: 2,
    outputBinCount: 2,
    incidentToEmitters: [0.10, 0.04, 0.02, 0.12],
    incidentToOutput: [0.08, 0.10, 0.04, 0.06],
    returnedPath: [0.20, 0.25],
    capturedPath: [0.10, 0.15],
    escapedPath: [0.70, 0.60],
    invalidPath: [0.0, 0.0])
var syntheticRows: [String] = []
for bounce in 1...4 {
    let value = ReturningRadiation.iterateTransfer(
        kernel: syntheticKernel,
        primarySource: [2.0, 1.0],
        reprocessingFraction: 0.75,
        bounces: bounce)
    syntheticRows.append(
        "{\"bounces\":\(bounce),\"output\":\(doubles(value.reprocessedOutputPower)),\"totalIncident\":\(value.totalIncidentPowerFraction),\"totalReprocessed\":\(value.totalReprocessedPowerFraction),\"generations\":\(generations(value.generations))}")
}

func run(spin: Double, bounces: Int, emitters: Int, polar: Int, azimuth: Int) -> ReturningRadiation.Result {
    let risco = diskKerrISCOM(spin)
    return ReturningRadiation.compute(
        config: ReturningRadiation.Config(
            spin: spin, rInner: risco, rOuter: 40.0, strength: 1.0,
            bounces: bounces, radialSamples: 16, emitterSamples: emitters,
            polarSamples: polar, azimuthSamples: azimuth)) { radius in
        ReturningRadiation.ntFluxShape(radius, rms: risco, a: spin)
    }
}

func actualJSON(spin: Double, label: String, result r: ReturningRadiation.Result) -> String {
    "{\"label\":\"\(label)\",\"spin\":\(spin),\"returningFraction\":\(r.returningFraction),\"returnedIncidentPowerFraction\":\(r.returnedIncidentPowerFraction),\"capturedFraction\":\(r.capturedFraction),\"escapedFraction\":\(r.escapedFraction),\"invalidFraction\":\(r.invalidFraction),\"invalidTransferFraction\":\(r.invalidTransferFraction),\"firstBounceLedgerResidual\":\(r.firstBounceLedgerResidual),\"transferColumnResidual\":\(r.transferColumnResidual),\"controlVolumeEnergyResidual\":\(r.controlVolumeEnergyResidual),\"maxHamiltonianResidual\":\(r.maxHamiltonianResidual),\"maxCarterDrift\":\(r.maxCarterDrift),\"maxConstraintCorrection\":\(r.maxConstraintCorrection),\"primaryPower\":\(r.primaryEmittedPower),\"totalIncident\":\(r.totalReturnedIncidentPowerFraction),\"totalReprocessed\":\(r.totalReprocessedPowerFraction),\"extrapolatedBins\":\(r.extrapolatedEnhancementBinCount),\"enhancement\":\(doubles(r.enhancement)),\"reprocessedFlux\":\(doubles(r.reprocessedFlux)),\"areas\":\(doubles(r.outputControlAreas)),\"generations\":\(generations(r.generations))}"
}

var actualRows: [String] = []
var coarseSpinNine: ReturningRadiation.Result? = nil
for spin in [-0.9, 0.0, 0.9] {
    let result = run(spin: spin, bounces: 1, emitters: 24, polar: 6, azimuth: 8)
    actualRows.append(actualJSON(spin: spin, label: "coarse-one", result: result))
    if spin == 0.9 { coarseSpinNine = result }
}
let multi = run(spin: 0.9, bounces: 4, emitters: 24, polar: 6, azimuth: 8)
actualRows.append(actualJSON(spin: 0.9, label: "coarse-four", result: multi))
let riscoNine = diskKerrISCOM(0.9)
guard let packed = ReturningRadiation.packedProfile(
    metric: 1, spin: 0.9, rsMeters: 2.0,
    rInMeters: riscoNine, rOutMeters: 40.0,
    strength: 1.0, bounces: 4, physicsModeID: 2) else {
    fatalError("four-bounce packed profile rejected")
}
actualRows.append(actualJSON(spin: 0.9, label: "production-four", result: packed.result))

let widths = ReturningRadiation.logControlWidths([2.0, 4.0, 8.0, 16.0])
let belowISCORejected = ReturningRadiation.packedProfile(
    metric: 1, spin: 0.9, rsMeters: 2.0,
    rInMeters: 0.99 * riscoNine, rOutMeters: 40.0,
    strength: 1.0, bounces: 1, physicsModeID: 2
) == nil
let payload = "{\"synthetic\":[\(syntheticRows.joined(separator: ","))],\"actual\":[\(actualRows.joined(separator: ","))],\"packedLUT\":\(doubles(packed.lut.map { Double($0) })),\"controlWidths\":\(doubles(widths)),\"belowISCORejected\":\(belowISCORejected)}"
print(payload)
''',
        encoding="utf-8",
    )

    swiftc, sdk_args, env = swift_toolchain()
    subprocess.run(
        [
            swiftc,
            *sdk_args,
            str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
            str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
            str(harness),
            "-O",
            "-o",
            str(binary),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    completed = subprocess.run(
        [str(binary)], cwd=ROOT, env=env, check=True, text=True, capture_output=True
    )
    payload = json.loads(completed.stdout)

    synthetic_errors = []
    for actual in payload["synthetic"]:
        expected = synthetic_expected(actual["bounces"])
        synthetic_errors.append(
            {"bounces": actual["bounces"], "maxAbsoluteError": max_abs_nested(actual, expected)}
        )
    recurrence_passed = all(row["maxAbsoluteError"] < 2.0e-15 for row in synthetic_errors)

    indexed = {(row["label"], row["spin"]): row for row in payload["actual"]}
    baseline_errors = []
    for spin, expected in FIRST_BOUNCE_BASELINE.items():
        actual = indexed[("coarse-one", spin)]
        fields = {
            key: abs(actual[key] - value)
            for key, value in expected.items()
        }
        baseline_errors.append({"spin": spin, "absoluteErrors": fields})
    one_bounce_regression_passed = all(
        max(row["absoluteErrors"].values()) < 2.0e-14 for row in baseline_errors
    )

    one = indexed[("coarse-one", 0.9)]
    four = indexed[("coarse-four", 0.9)]
    q = one["returnedIncidentPowerFraction"]
    global_factor = sum(q**power for power in range(4))
    old_global_flux = [value * global_factor for value in one["reprocessedFlux"]]
    radial_global_difference = sum(
        abs(radial - global_value)
        for radial, global_value in zip(four["reprocessedFlux"], old_global_flux)
    ) / max(sum(abs(value) for value in four["reprocessedFlux"]), 1.0e-30)
    radial_not_global_passed = radial_global_difference > 1.0e-4

    recurrence_chain_errors = []
    generations = four["generations"]
    for index in range(1, len(generations)):
        recurrence_chain_errors.append(
            abs(generations[index]["emitted"] - generations[index - 1]["reprocessed"])
        )
    recurrence_chain_passed = max(recurrence_chain_errors, default=0.0) < 2.0e-14

    finite_nonnegative_passed = True
    independent_area_residuals = []
    for row in payload["actual"]:
        arrays = [row["enhancement"], row["reprocessedFlux"], row["areas"]]
        finite_nonnegative_passed &= all(
            math.isfinite(value) and value >= 0.0 for values in arrays for value in values
        )
        finite_nonnegative_passed &= all(value >= 1.0 for value in row["enhancement"])
        finite_nonnegative_passed &= all(
            math.isfinite(value) and value >= 0.0
            for generation in row["generations"]
            for key, value in generation.items()
            if key != "bounce"
        )
        reconstructed_fraction = sum(
            flux * area for flux, area in zip(row["reprocessedFlux"], row["areas"])
        ) / max(row["primaryPower"], 1.0e-30)
        independent_area_residuals.append(
            {
                "label": row["label"],
                "spin": row["spin"],
                "absoluteFractionResidual": abs(reconstructed_fraction - row["totalReprocessed"]),
            }
        )

    contract_passed = all(
        row["firstBounceLedgerResidual"] < 1.0e-12
        and row["transferColumnResidual"] < 1.0e-12
        and row["controlVolumeEnergyResidual"] < 1.0e-12
        and row["invalidFraction"] < 1.0e-6
        and row["maxHamiltonianResidual"] < 1.0e-6
        and row["maxCarterDrift"] < 1.0e-5
        and row["maxConstraintCorrection"] < 1.0e-4
        and all(generation["ledgerResidual"] < 1.0e-12 for generation in row["generations"])
        and all(generation["radialResidual"] < 1.0e-12 for generation in row["generations"])
        for row in payload["actual"]
    ) and all(row["absoluteFractionResidual"] < 1.0e-12 for row in independent_area_residuals)

    production = indexed[("production-four", 0.9)]
    convergence = {
        "returningPathRelativeDifference": relative_error(
            one["returningFraction"], production["returningFraction"]
        ),
        "incidentPowerRelativeDifference": relative_error(
            one["returnedIncidentPowerFraction"], production["returnedIncidentPowerFraction"]
        ),
    }
    quadrature_convergence_passed = max(convergence.values()) < 0.08

    widths = payload["controlWidths"]
    width_partition_error = abs(sum(widths) - math.log(16.0 / 2.0))
    control_widths_passed = width_partition_error < 1.0e-14 and all(value > 0.0 for value in widths)
    packed_profile_passed = (
        len(payload["packedLUT"]) == 16
        and all(math.isfinite(value) and value >= 1.0 for value in payload["packedLUT"])
        and len(production["generations"]) == 4
    )

    checks = {
        "oneBounceNumericalRegressionPassed": one_bounce_regression_passed,
        "syntheticOneThroughFourRecurrencePassed": recurrence_passed,
        "actualRecurrenceChainPassed": recurrence_chain_passed,
        "radiusResolvedDiffersFromGlobalClosurePassed": radial_not_global_passed,
        "finiteNonnegativePassed": finite_nonnegative_passed,
        "ledgerInvariantAndControlVolumePassed": contract_passed,
        "quadratureConvergencePassed": quadrature_convergence_passed,
        "controlWidthPartitionPassed": control_widths_passed,
        "fourBouncePackedProfilePassed": packed_profile_passed,
        "belowISCOCircularEmitterRejected": payload["belowISCORejected"] is True,
    }
    report = {
        "executed": True,
        "passed": all(checks.values()),
        "checks": checks,
        "syntheticRecurrenceErrors": synthetic_errors,
        "firstBounceBaselineErrors": baseline_errors,
        "actualRecurrenceChainErrors": recurrence_chain_errors,
        "independentAreaReconstructionResiduals": independent_area_residuals,
        "radiusResolvedVsFormerGlobalRelativeL1Difference": radial_global_difference,
        "quadrature": convergence,
        "controlWidthPartitionError": width_partition_error,
        "actualRows": payload["actual"],
        "scope": (
            "Internal radius-resolved recurrence, first-bounce regression, invariant, "
            "control-volume, and quadrature gates only. Returning radiation remains "
            "experimental/default-off; this is not a new Cunningham/KERRBB promotion claim."
        ),
    }
    report_path = OUT / "multibounce_validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
