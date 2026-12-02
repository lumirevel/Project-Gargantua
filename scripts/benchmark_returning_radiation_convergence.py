#!/usr/bin/env python3
"""Benchmark quadrature convergence and the Cunningham spin trend.

The Cunningham (1976) values below are effective luminosity efficiencies with
returning radiation, not returned-power fractions. They are therefore used
only as an independent monotonic spin-trend check, never as equality targets.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_convergence")
CUNNINGHAM_EFFECTIVE_EFFICIENCY = {0.0: 0.0049, 0.9: 0.0365, 0.9981: 0.2421}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    harness = OUT / "main.swift"
    binary = OUT / "benchmark"
    harness.write_text(
        r'''
import Foundation

let spins: [Double] = [0.0, 0.9, 0.9981]
let grids: [(String, Int, Int, Int)] = [
    ("coarse", 24, 6, 8),
    ("production", 48, 10, 14),
    ("dense", 72, 14, 20),
]
var rows: [String] = []
for grid in grids {
    for spin in spins {
        let risco = diskKerrISCOM(spin)
        let config = ReturningRadiation.Config(
            spin: spin, rInner: risco, rOuter: 40.0, strength: 1.0,
            bounces: 1, radialSamples: 16, emitterSamples: grid.1,
            polarSamples: grid.2, azimuthSamples: grid.3)
        let result = ReturningRadiation.compute(config: config) { radius in
            ReturningRadiation.ntFluxShape(radius, rms: risco, a: spin)
        }
        rows.append("{\"grid\":\"\(grid.0)\",\"spin\":\(spin),\"returningFraction\":\(result.returningFraction),\"returnedIncidentPowerFraction\":\(result.returnedIncidentPowerFraction),\"capturedFraction\":\(result.capturedFraction),\"invalidFraction\":\(result.invalidFraction),\"maxHamiltonianResidual\":\(result.maxHamiltonianResidual),\"maxCarterDrift\":\(result.maxCarterDrift)}")
    }
}
print("[\(rows.joined(separator: ","))]")
''',
        encoding="utf-8",
    )
    swift_prefix, swift_env = swift_compile_prefix()
    subprocess.run(
        swift_prefix + [
            str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
            str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
            str(harness),
            "-O",
            "-o",
            str(binary),
        ],
        cwd=ROOT,
        env=swift_env,
        check=True,
    )
    completed = subprocess.run([str(binary)], cwd=ROOT, check=True, text=True, capture_output=True)
    rows = json.loads(completed.stdout)
    indexed = {(row["grid"], row["spin"]): row for row in rows}
    comparisons = []
    for spin in CUNNINGHAM_EFFECTIVE_EFFICIENCY:
        production = indexed[("production", spin)]
        dense = indexed[("dense", spin)]
        comparisons.append({
            "spin": spin,
            "productionVsDenseReturningRelativeError": abs(
                production["returningFraction"] - dense["returningFraction"]
            ) / max(abs(dense["returningFraction"]), 1.0e-15),
            "productionVsDenseIncidentPowerRelativeError": abs(
                production["returnedIncidentPowerFraction"] - dense["returnedIncidentPowerFraction"]
            ) / max(abs(dense["returnedIncidentPowerFraction"]), 1.0e-15),
            "cunninghamEffectiveEfficiency": CUNNINGHAM_EFFECTIVE_EFFICIENCY[spin],
        })
    production_rows = [indexed[("production", spin)] for spin in CUNNINGHAM_EFFECTIVE_EFFICIENCY]
    monotonic = all(
        production_rows[i]["returnedIncidentPowerFraction"]
        < production_rows[i + 1]["returnedIncidentPowerFraction"]
        for i in range(len(production_rows) - 1)
    )
    invariant_passed = all(
        row["invalidFraction"] == 0.0
        and row["maxHamiltonianResidual"] < 1.0e-6
        and row["maxCarterDrift"] < 1.0e-5
        for row in rows
    )
    convergence_passed = all(
        row["productionVsDenseReturningRelativeError"] < 0.15
        and row["productionVsDenseIncidentPowerRelativeError"] < 0.15
        for row in comparisons
    )
    report = {
        "executed": True,
        "invariantPassed": invariant_passed,
        "productionVsDensePassed": convergence_passed,
        "cunninghamSpinTrendPassed": monotonic,
        "benchmarkPassed": invariant_passed and convergence_passed and monotonic,
        "comparisons": comparisons,
        "rows": rows,
        "referenceScope": "Cunningham Table 6 efficiencies are trend-only; they are not the same observable as returned incident power.",
    }
    report_path = OUT / "convergence.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["benchmarkPassed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
