#!/usr/bin/env python3
"""Run the current Swift returning-radiation kernel and report promotion blockers."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_transfer_audit")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true", help="Use production sampling and the literature spin grid")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    harness = OUT / "main.swift"
    binary = OUT / "audit_transfer"
    swift_source = (
        r'''
import Foundation

let spins: [Double] = __SPINS__
var rows: [String] = []
for spin in spins {
    let risco = diskKerrISCOM(spin)
    let config = ReturningRadiation.Config(
        spin: spin, rInner: risco, rOuter: 40.0, strength: 1.0,
        bounces: 1, radialSamples: 16, emitterSamples: __EMITTERS__,
        polarSamples: __POLAR__, azimuthSamples: __AZIMUTH__)
    let result = ReturningRadiation.compute(config: config) { radius in
        ReturningRadiation.ntFluxShape(radius, rms: risco, a: spin)
    }
    let ledger = result.returningFraction + result.capturedFraction + result.escapedFraction + result.invalidFraction
    let finite = result.enhancement.allSatisfy { $0.isFinite && $0 >= 1.0 }
    rows.append("{\"spin\":\(spin),\"ledger\":\(ledger),\"finite\":\(finite),\"invalidFraction\":\(result.invalidFraction),\"invalidStepLimitFraction\":\(result.invalidStepLimitFraction),\"invalidAdaptiveStepFraction\":\(result.invalidAdaptiveStepFraction),\"invalidForbiddenPotentialFraction\":\(result.invalidForbiddenPotentialFraction),\"invalidProjectionFraction\":\(result.invalidProjectionFraction),\"invalidTransferFraction\":\(result.invalidTransferFraction),\"returningFraction\":\(result.returningFraction),\"returnedIncidentPowerFraction\":\(result.returnedIncidentPowerFraction),\"capturedFraction\":\(result.capturedFraction),\"escapedFraction\":\(result.escapedFraction),\"maxHamiltonianResidual\":\(result.maxHamiltonianResidual),\"maxCarterDrift\":\(result.maxCarterDrift),\"maxConstraintCorrection\":\(result.maxConstraintCorrection)}")
}
print("[\(rows.joined(separator: ","))]")
'''
    )
    swift_source = (swift_source
        .replace("__SPINS__", "[-0.9, 0.0, 0.9, 0.99, 0.9981]" if args.full else "[-0.9, 0.0, 0.9]")
        .replace("__EMITTERS__", "48" if args.full else "24")
        .replace("__POLAR__", "10" if args.full else "6")
        .replace("__AZIMUTH__", "14" if args.full else "8"))
    harness.write_text(
        swift_source,
        encoding="utf-8",
    )
    swift_prefix, swift_env = swift_compile_prefix()
    command = swift_prefix + [
        str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
        str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
        str(harness),
        "-O",
        "-o",
        str(binary),
    ]
    subprocess.run(command, cwd=ROOT, env=swift_env, check=True)
    completed = subprocess.run([str(binary)], cwd=ROOT, check=True, text=True, capture_output=True)
    rows = json.loads(completed.stdout)
    basic_passed = all(row["finite"] and abs(row["ledger"] - 1.0) < 1.0e-9 for row in rows)
    invariant_passed = all(
        row["maxHamiltonianResidual"] < 1.0e-6
        and row["maxCarterDrift"] < 1.0e-5
        and row["maxConstraintCorrection"] < 1.0e-4
        and row["invalidTransferFraction"] == 0.0
        and row["invalidFraction"] < 1.0e-6
        for row in rows
    )
    source = (
        ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"
    ).read_text(encoding="utf-8")
    def transfer_contract(text: str) -> bool:
        return (
            "let g = max(-pu" not in text
            and "guard g.isFinite && g > 0.0 else" in text
            and "invalidByReason[.transfer" in text
            and "incidentCoefficient.isFinite" in text
            and "guard deposited.isFinite && deposited > 0.0 else" in text
        )

    transfer_fail_closed = transfer_contract(source)
    redshift_floor_mutation = source.replace(
        "let g = -pu", "let g = max(-pu, 1e-6)", 1
    )
    redshift_floor_mutation_rejected = (
        redshift_floor_mutation != source
        and not transfer_contract(redshift_floor_mutation)
    )
    report = {
        "executed": True,
        "sampling": "production" if args.full else "fast-audit",
        "basicLedgerPassed": basic_passed,
        "invariantPromotionPassed": invariant_passed,
        "transferFailureIsFailClosed": transfer_fail_closed,
        "redshiftFloorMutationRejected": redshift_floor_mutation_rejected,
        "limitedOptInGatePassed":
            basic_passed and invariant_passed and transfer_fail_closed
            and redshift_floor_mutation_rejected,
        "scientificPromotionPassed": False,
        "externalRadiusResolvedBenchmarkExecutedByThisScript": False,
        "rows": rows,
        "note": "Passing this kernel gate permits explicit experimental LUT packing only. External SIM5 and circular-domain Cunningham gates run separately; plunging-flow applicability, external multi-bounce comparison, and a common-observer energy ledger remain promotion blockers.",
    }
    report_path = OUT / "transfer_audit.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not (
        basic_passed
        and invariant_passed
        and transfer_fail_closed
        and redshift_floor_mutation_rejected
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
