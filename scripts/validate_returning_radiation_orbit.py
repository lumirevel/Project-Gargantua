#!/usr/bin/env python3
"""Compile the real Swift orbit frame and gate u_mu u^mu = -1 on a spin/radius grid."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_orbit")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    harness = OUT / "main.swift"
    binary = OUT / "validate_orbit"
    harness.write_text(
        r'''
import Foundation

let spins: [Double] = [-0.998, -0.9, 0.0, 0.9, 0.998]
var maxResidual = 0.0
var rows: [String] = []
for spin in spins {
    let risco = diskKerrISCOM(spin)
    let radii = [risco * 1.0001, risco * 1.25, max(10.0, risco * 1.5), 30.0, 100.0]
    for radius in radii {
        let orbit = ReturningRadiation.OrbitFrame(r: radius, a: spin)
        let residual = abs(orbit.normalizationResidual(r: radius, a: spin))
        let area = ReturningRadiation.properAnnulusArea(r: radius, a: spin, dlnr: 0.01)
        guard orbit.ut.isFinite, orbit.uphi.isFinite, orbit.omega.isFinite,
              area.isFinite, area > 0.0, residual < 1.0e-10 else {
            fputs("orbit validation failed spin=\(spin) r=\(radius) residual=\(residual) area=\(area)\n", stderr)
            exit(1)
        }
        maxResidual = max(maxResidual, residual)
        rows.append("{\"spin\":\(spin),\"r\":\(radius),\"residual\":\(residual),\"ut\":\(orbit.ut)}")
    }
}
print("{\"passed\":true,\"maxResidual\":\(maxResidual),\"samples\":[\(rows.joined(separator: ","))]}")
''',
        encoding="utf-8",
    )
    swift_prefix, swift_env = swift_compile_prefix()
    compile_command = swift_prefix + [
        str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
        str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
        str(harness),
        "-o",
        str(binary),
    ]
    subprocess.run(compile_command, cwd=ROOT, env=swift_env, check=True)
    completed = subprocess.run([str(binary)], cwd=ROOT, check=True, text=True, capture_output=True)
    report = json.loads(completed.stdout)
    report["compileCommand"] = compile_command
    report_path = OUT / "orbit_validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "maxResidual": report["maxResidual"], "sampleCount": len(report["samples"])}, indent=2))
    print(f"report={report_path}")


if __name__ == "__main__":
    main()
