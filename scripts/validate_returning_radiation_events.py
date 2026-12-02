#!/usr/bin/env python3
"""Validate fail-closed returning-radiation invariant and event handling.

This is an internal numerical contract gate. The independent trajectory
comparison remains ``benchmark_returning_radiation_sim5.py``; passing this file
alone does not promote returning radiation to a scientific production model.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"
DISK_ORBIT = ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"
OUT = Path("/private/tmp/bh_returning_radiation_events")


def source_contract(text: str) -> dict[str, bool]:
    raw_audit = text.find("let rawDelta = rawNext.r * rawNext.r")
    terminal_search = text.find("var terminalKind: OutcomeKind?")
    projection = text.find("var next = rawNext")
    return {
        "noBiasedHorizonExcision": "horizonStop" not in text
        and "rHorizon * 1.001" not in text,
        "rawAuditPrecedesEventAndProjection": (
            raw_audit >= 0
            and terminal_search > raw_audit
            and projection > terminal_search
        ),
        "rawHamiltonianAudited": (
            "hamiltonian(rawNext.r, rawNext.theta, rawPr," in text
        ),
        "rawCarterAudited": (
            "carterConstant(rawNext.theta, rawNext.polarVelocity," in text
        ),
        "bracketedHorizonEvent": (
            "step: h, target: rHorizon" in text
            and "terminalRadius = rHorizon" in text
        ),
        "bracketedDiskEvent": "step: h, target: Double.pi / 2.0" in text,
        "bracketedEscapeEvent": "step: h, target: escapeStop" in text,
        "cubicLandingRadius": (
            "let rLand = minoHermitePosition(previous.r, previous.radialVelocity,"
            in text
        ),
        "noLinearLandingFraction": (
            "let frac = abs(d0) / max(abs(d0) + abs(d1)" not in text
        ),
        "projectionIsExplicitlyGated": (
            "if correction > 1e-4" in text
            and projection > text.find("if correction > 1e-4")
        ),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source_text = SOURCE.read_text(encoding="utf-8")
    static_checks = source_contract(source_text)

    # Each mutation represents one of the prior silent-failure modes. The
    # contract detector must reject it, proving the source checks are active.
    mutations = {
        "biased-horizon": source_text.replace(
            "let escapeStop = max(rOut * 1.35, r0 * 1.35)",
            "let horizonStop = rHorizon * 1.001\n"
            "        let escapeStop = max(rOut * 1.35, r0 * 1.35)",
            1,
        ),
        "post-projection-audit": source_text.replace(
            "let rawDelta = rawNext.r * rawNext.r",
            "var next = rawNext\n"
            "            let rawDelta = rawNext.r * rawNext.r",
            1,
        ),
        "linear-landing": source_text.replace(
            "let rLand = minoHermitePosition(previous.r, previous.radialVelocity,",
            "let frac = abs(d0) / max(abs(d0) + abs(d1), 1e-12)\n"
            "                let rLand = minoHermitePosition(previous.r, previous.radialVelocity,",
            1,
        ),
    }
    mutation_rejected = {
        name: not all(source_contract(mutated).values())
        for name, mutated in mutations.items()
    }

    harness = OUT / "main.swift"
    binary = OUT / "validate_events"
    harness.write_text(
        r'''
import Foundation

func jsonBool(_ value: Bool) -> String { value ? "true" : "false" }

let linearRoot = ReturningRadiation.minoHermiteRoot(
    2.0, -1.0, 1.0, -1.0, step: 1.0, target: 1.5)
let curvedT = 0.37
let curvedTarget = 3.0 - 2.0 * curvedT + 0.5 * curvedT * curvedT
let curvedRoot = ReturningRadiation.minoHermiteRoot(
    3.0, -2.0, 1.5, -1.0, step: 1.0, target: curvedTarget)
let unbracketed = ReturningRadiation.minoHermiteRoot(
    2.0, -1.0, 1.0, -1.0, step: 1.0, target: 3.0)

var capturedFound = false
var exactHorizonRadius = false
var capturedInvariantPassed = false
var capturedSpin = 0.0
var capturedEmissionRadius = 0.0
outer: for spin in [0.0, 0.9, 0.99] {
    let risco = diskKerrISCOM(spin)
    for factor in [1.02, 1.1, 1.5] {
        let radius = risco * factor
        let emitter = ReturningRadiation.EmitterFrame(r: radius, a: spin)
        for alpha in [0.7, 1.1, 1.35] {
            for beta in stride(from: 0.0, to: 2.0 * Double.pi, by: 0.35) {
                let momentum = emitter.photon(
                    alpha: alpha, beta: beta,
                    cosA: cos(alpha), sinA: sin(alpha), up: true)
                let horizon = ReturningRadiation.horizonRadius(spin)
                let outcome = ReturningRadiation.integrate(
                    a: spin, rHorizon: horizon,
                    rIn: risco, rOut: 40.0, r0: radius,
                    E: momentum.E, L: momentum.L,
                    pr0: momentum.pr, ptheta0: momentum.ptheta, up: true)
                if String(describing: outcome.kind) == "captured" {
                    capturedFound = true
                    exactHorizonRadius = outcome.rLand.bitPattern == horizon.bitPattern
                    capturedInvariantPassed =
                        outcome.maxHamiltonianResidual.isFinite
                        && outcome.maxHamiltonianResidual < 1.0e-6
                        && outcome.maxCarterDrift.isFinite
                        && outcome.maxCarterDrift < 1.0e-5
                        && outcome.maxConstraintCorrection.isFinite
                        && outcome.maxConstraintCorrection < 1.0e-4
                    capturedSpin = spin
                    capturedEmissionRadius = radius
                    break outer
                }
            }
        }
    }
}

let linearError = abs((linearRoot ?? -1.0) - 0.5)
let curvedError = abs((curvedRoot ?? -1.0) - curvedT)
print("""
{"linearRootError":\(linearError),"curvedRootError":\(curvedError),"unbracketedRejected":\(jsonBool(unbracketed == nil)),"capturedFound":\(jsonBool(capturedFound)),"exactHorizonRadius":\(jsonBool(exactHorizonRadius)),"capturedInvariantPassed":\(jsonBool(capturedInvariantPassed)),"capturedSpin":\(capturedSpin),"capturedEmissionRadius":\(capturedEmissionRadius)}
""")
''',
        encoding="utf-8",
    )
    swift_prefix, swift_env = swift_compile_prefix()
    subprocess.run(
        swift_prefix
        + [str(SOURCE), str(DISK_ORBIT), str(harness), "-O", "-o", str(binary)],
        cwd=ROOT,
        env=swift_env,
        check=True,
    )
    completed = subprocess.run(
        [str(binary)],
        cwd=ROOT,
        env=swift_env,
        check=True,
        text=True,
        capture_output=True,
    )
    runtime = json.loads(completed.stdout)
    runtime_checks = {
        "linearDenseRootAccurate": runtime["linearRootError"] < 1.0e-12,
        "curvedDenseRootAccurate": runtime["curvedRootError"] < 1.0e-12,
        "unbracketedRootRejected": runtime["unbracketedRejected"],
        "capturedRayFound": runtime["capturedFound"],
        "captureAtExactHorizon": runtime["exactHorizonRadius"],
        "capturedRayInvariantGatePassed": runtime["capturedInvariantPassed"],
    }
    report = {
        "executed": True,
        "passed": (
            all(static_checks.values())
            and all(mutation_rejected.values())
            and all(runtime_checks.values())
        ),
        "staticChecks": static_checks,
        "mutationControlsRejected": mutation_rejected,
        "runtime": runtime,
        "runtimeChecks": runtime_checks,
        "scope": (
            "Internal pre-projection invariant ordering and bracketed dense-output "
            "event contract. External trajectory agreement is a separate SIM5 gate."
        ),
    }
    report_path = OUT / "event_validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
