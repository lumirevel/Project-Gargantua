#!/usr/bin/env python3
"""Validate opt-in Cartesian Kerr-Schild DP5 trajectories on Apple Metal.

The actual GPU kernel is a validation-only KS-GEO-2 hook.  This harness
rounds every input through its binary32 ABI and compares it with a binary64
mirror comparator.  The Hamiltonian RHS is independently provided, while the
DP5(4) tableau, adaptive controller, and bounded uniform event scan followed
by bisection intentionally mirror the GPU contract.  Event evidence is for
the first crossing detected by that bounded scan; it is not an
interval-certified proof of the earliest root.  Binary32 and binary64 step
partitions may differ, so step-by-step ledger equality is not claimed.

The harness checks internal ledger reconciliation, invariants, local event
provenance, convergence, compiled mutations, and byte determinism.  A pass is
scoped evidence only: the production renderer does not dispatch this kernel
and no cutover is claimed.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
from typing import Any, Iterable, Mapping, Sequence

import validate_kerr_ks_cartesian_reference as ksref
from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
PAIR_INPUTS = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
CPU_REFERENCE = ROOT / "scripts" / "validate_kerr_ks_cartesian_reference.py"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_trajectory_metal")

KERNEL = "kerrKSCartesianTrajectoryProbeV1"
ENABLE_MACRO = "BH_ENABLE_KS_TRAJECTORY_PROBE"
MUTATIONS = {
    "rhs": "BH_KS_TRAJECTORY_PROBE_MUTATE_RHS",
    "root_shortcut": "BH_KS_TRAJECTORY_PROBE_MUTATE_EVENT_ROOT_SHORTCUT",
}
INPUT_VERSION = 1
INPUT_BYTES = 128
OUTPUT_VERSION = 1
OUTPUT_BYTES = 320
OUTPUT_MARKER = 0x4B535452  # ASCII "KSTR"
OUTPUT_VALID_MASK = 0xFF
INPUT = struct.Struct("<4I20f4I4f")
OUTPUT = struct.Struct("<4I24f12I40f")

FLAG_VALID = 1 << 0
FLAG_HORIZON = 1 << 1
FLAG_ESCAPE = 1 << 2
EVENT_NONE = 0
EVENT_HORIZON = 1
EVENT_ESCAPE = 2

# Declared before GPU dispatch.  Scaled state differences use
# abs(gpu-cpu)/max(1,abs(cpu)); invariant thresholds use the normalization
# written into the probe ABI.  The separatrix-like row receives a wider state
# comparison only, never a weaker invariant/event contract.
TOLERANCES: Mapping[str, float] = {
    "endpointScaledMax": 8.0e-4,
    "separatrixEndpointScaledMax": 3.0e-3,
    "parentStateScaledMax": 1.2e-3,
    "parentLocalTrialScaledMax": 5.0e-6,
    "terminalLocalRootScaledMax": 5.0e-7,
    "finalAffineScaledMax": 3.0e-4,
    "eventFractionAbsMax": 2.5e-3,
    "eventRadiusResidualMax": 8.0e-5,
    "invariantReadbackScaledMax": 8.0e-4,
    "gpuMaxNormalizedTwoH": 1.5e-3,
    "gpuMaxAbsPTDrift": 2.0e-6,
    "gpuMaxAbsPPhiDrift": 1.2e-3,
    "minimumConvergenceOrder": 3.2,
    "convergenceFinePairScaledMax": 5.0e-4,
    "mutationMinimumChangedFraction": 0.02,
}


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 5 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else {
    die("invalid row count")
}
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
guard input.count == count * 128 else { die("input stride is not 128 bytes") }
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else { die("Metal device unavailable") }
let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
let constants = MTLFunctionConstantValues()
var metric: Int32 = 1
var physics: UInt32 = 0
var visible: UInt32 = 0
var debugOff: UInt32 = 1
var weight: UInt32 = 0
var emission: UInt32 = 0
constants.setConstantValue(&metric, type: .int, index: 0)
constants.setConstantValue(&physics, type: .uint, index: 1)
constants.setConstantValue(&visible, type: .uint, index: 2)
constants.setConstantValue(&debugOff, type: .uint, index: 3)
constants.setConstantValue(&weight, type: .uint, index: 4)
constants.setConstantValue(&emission, type: .uint, index: 5)
guard let function = try? library.makeFunction(
    name: "kerrKSCartesianTrajectoryProbeV1", constantValues: constants
) else { die("kerrKSCartesianTrajectoryProbeV1 is absent") }
let pipeline = try device.makeComputePipelineState(function: function)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: bytes, length: bytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(
          length: count * 320, options: .storageModeShared),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal buffer or command allocation failed")
}
memset(outputBuffer.contents(), 0, count * 320)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(inputBuffer, offset: 0, index: 0)
encoder.setBuffer(outputBuffer, offset: 0, index: 1)
var rowCount = UInt32(count)
encoder.setBytes(&rowCount, length: MemoryLayout<UInt32>.stride, index: 2)
let width = min(count, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(
    MTLSize(width: count, height: 1, depth: 1),
    threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1)
)
encoder.endEncoding()
command.commit()
command.waitUntilCompleted()
guard command.status == .completed else {
    die("Metal command failed: \(String(describing: command.error))")
}
try Data(bytes: outputBuffer.contents(), count: count * 320).write(
    to: URL(fileURLWithPath: CommandLine.arguments[3])
)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rowCount": count,
    "inputStrideBytes": 128,
    "outputStrideBytes": 320,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


State8 = tuple[float, float, float, float, float, float, float, float]


@dataclass(frozen=True)
class TrajectoryFixture:
    identifier: str
    category: str
    region: str
    pt_class: str
    spin: float
    state: State8
    flags: int
    escape_radius: float
    lambda_end: float
    h0: float
    h_min: float
    h_max: float
    relative_tolerance: float
    absolute_x: float
    absolute_p: float
    event_r_tolerance: float
    max_attempts: int
    max_accepted: int
    root_iterations: int
    event_scan_intervals: int
    convergence_group: str | None = None
    convergence_level: str | None = None
    fractional_null_cap: float = 2.0e-3


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")).hexdigest()


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def run(
    command: Sequence[str], *, log: Path, cwd: Path = ROOT,
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    xcode = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode.is_dir():
        env["DEVELOPER_DIR"] = str(xcode)
    if environment:
        env.update(environment)
    completed = subprocess.run(
        list(command), cwd=cwd, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    log.write_text(
        "$ " + " ".join(command) + "\n\n" + completed.stdout,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"log={log}\n{completed.stdout[-5000:]}"
        )
    return completed


def atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def source_aggregate() -> dict[str, Any]:
    prefix = "$(SRCROOT)/"
    entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    relative = [row[len(prefix):] for row in entries if row.startswith(prefix)]
    if len(relative) != len(entries) or relative != sorted(set(relative)):
        raise ValidationError("renderer product-pair source list is not canonical")
    digest = hashlib.sha256()
    rows: list[dict[str, Any]] = []
    for item in relative:
        path = ROOT / item
        if not path.is_file() or path.is_symlink():
            raise ValidationError(f"source aggregate member is missing: {path}")
        file_hash = sha256_file(path)
        size = path.stat().st_size
        digest.update(item.encode() + b"\0" + file_hash.encode() + b"\0" +
                      str(size).encode() + b"\n")
        rows.append({"path": item, "sha256": file_hash, "byteCount": size})
    return {
        "schema": "rendererProductPairSourceAggregateV1",
        "sourceFileCount": len(rows),
        "sourceAggregateSHA256": digest.hexdigest(),
        "sourceList": str(PAIR_INPUTS),
        "sourceListSHA256": sha256_file(PAIR_INPUTS),
        "members": rows,
    }


def state_add(base: State8, h: float, terms: Sequence[tuple[float, State8]]) -> State8:
    return tuple(
        base[index] + h * math.fsum(weight * row[index] for weight, row in terms)
        for index in range(8)
    )  # type: ignore[return-value]


def dp54_trial(
    state: State8, h: float, spin: float,
    absolute_x: float, absolute_p: float, relative: float,
) -> dict[str, Any]:
    rhs = lambda value: ksref.hamiltonian_rhs(value, spin)
    k1 = rhs(state)
    k2 = rhs(state_add(state, h, ((1.0 / 5.0, k1),)))
    k3 = rhs(state_add(state, h, ((3.0 / 40.0, k1), (9.0 / 40.0, k2))))
    k4 = rhs(state_add(state, h, (
        (44.0 / 45.0, k1), (-56.0 / 15.0, k2), (32.0 / 9.0, k3),
    )))
    k5 = rhs(state_add(state, h, (
        (19372.0 / 6561.0, k1), (-25360.0 / 2187.0, k2),
        (64448.0 / 6561.0, k3), (-212.0 / 729.0, k4),
    )))
    k6 = rhs(state_add(state, h, (
        (9017.0 / 3168.0, k1), (-355.0 / 33.0, k2),
        (46732.0 / 5247.0, k3), (49.0 / 176.0, k4),
        (-5103.0 / 18656.0, k5),
    )))
    state5 = state_add(state, h, (
        (35.0 / 384.0, k1), (500.0 / 1113.0, k3),
        (125.0 / 192.0, k4), (-2187.0 / 6784.0, k5),
        (11.0 / 84.0, k6),
    ))
    k7 = rhs(state5)
    state4 = state_add(state, h, (
        (5179.0 / 57600.0, k1), (7571.0 / 16695.0, k3),
        (393.0 / 640.0, k4), (-92097.0 / 339200.0, k5),
        (187.0 / 2100.0, k6), (1.0 / 40.0, k7),
    ))
    errors = []
    for index in range(8):
        absolute = absolute_x if index < 4 else absolute_p
        scale = absolute + relative * max(abs(state[index]), abs(state5[index]))
        errors.append(abs(state5[index] - state4[index]) / scale)
    return {
        "state5": state5,
        "state4": state4,
        "errorNorm": max(errors),
    }


def radius(state: State8, spin: float) -> float:
    return ksref.ks_geometry(state[1], state[2], state[3], spin).r


def hamiltonian_scale(state: State8, spin: float) -> float:
    geometry = ksref.ks_geometry(state[1], state[2], state[3], spin)
    p = state[4:8]
    q = math.fsum(geometry.l_con[index] * p[index] for index in range(4))
    canonical = math.fsum(value * value for value in p)
    return max(1.0, canonical + abs(geometry.factor * q * q))


def p_phi(state: State8) -> float:
    return state[1] * state[6] - state[2] * state[5]


def event_value(
    state: State8, spin: float, kind: int, horizon: float, escape: float,
) -> float:
    value = radius(state, spin)
    return value - horizon if kind == EVENT_HORIZON else escape - value


def direct_fractional_state(
    left: State8, parent_h: float, fraction: float,
    fixture: TrajectoryFixture,
) -> State8:
    if fraction == 0.0:
        state = left
        error = 0.0
    else:
        trial = dp54_trial(
            left, parent_h * fraction, fixture.spin,
            fixture.absolute_x, fixture.absolute_p,
            fixture.relative_tolerance,
        )
        state = trial["state5"]
        error = float(trial["errorNorm"])
    if not math.isfinite(error) or error > 1.0:
        raise ValidationError(
            f"binary64 fractional event trial exceeds embedded error gate: "
            f"{fixture.identifier} fraction={fraction} error={error}"
        )
    normalized_null = abs(ksref.two_hamiltonian(state, fixture.spin)) / (
        hamiltonian_scale(state, fixture.spin)
    )
    if (not math.isfinite(normalized_null) or
            normalized_null > fixture.fractional_null_cap):
        raise ValidationError(
            f"binary64 fractional event trial exceeds null cap: "
            f"{fixture.identifier} fraction={fraction} null={normalized_null}"
        )
    return state


def event_candidate(
    left: State8, parent_h: float, fixture: TrajectoryFixture, kind: int,
    horizon: float,
) -> tuple[dict[str, Any] | None, int]:
    start_value = event_value(
        left, fixture.spin, kind, horizon, fixture.escape_radius
    )
    if abs(start_value) <= fixture.event_r_tolerance:
        return {
            "kind": kind, "fraction": 0.0, "state": left,
            "residual": start_value, "iterations": 0,
            "bracket": [0.0, 0.0, start_value, start_value],
        }, 0
    previous_fraction = 0.0
    previous_value = start_value
    evaluations = 0
    bracket: tuple[float, float, float, float] | None = None
    # This is deliberately the probe's bounded uniform scan, not an
    # interval-certified root isolator.  The first oriented sign change at a
    # sampled boundary is refined below; two or more crossings wholly inside
    # one unsampled interval are not excluded by this procedure.
    for sample in range(1, fixture.event_scan_intervals + 1):
        fraction = sample / fixture.event_scan_intervals
        state = direct_fractional_state(left, parent_h, fraction, fixture)
        value = event_value(
            state, fixture.spin, kind, horizon, fixture.escape_radius
        )
        evaluations += 1
        oriented_crossing = previous_value > 0.0 and value <= 0.0
        if oriented_crossing:
            bracket = (previous_fraction, fraction, previous_value, value)
            break
        previous_fraction, previous_value = fraction, value
    if bracket is None:
        return None, evaluations

    lo, hi, f_lo, f_hi = bracket
    selected = hi
    selected_state = direct_fractional_state(left, parent_h, selected, fixture)
    evaluations += 1
    iterations = 0
    if abs(f_lo) <= fixture.event_r_tolerance:
        selected = lo
        selected_state = (
            direct_fractional_state(left, parent_h, selected, fixture)
        )
        evaluations += 0 if selected == 0.0 else 1
    elif abs(f_hi) > fixture.event_r_tolerance:
        for _ in range(fixture.root_iterations):
            mid = 0.5 * (lo + hi)
            mid_state = direct_fractional_state(left, parent_h, mid, fixture)
            f_mid = event_value(
                mid_state, fixture.spin, kind, horizon, fixture.escape_radius
            )
            evaluations += 1
            iterations += 1
            selected, selected_state = mid, mid_state
            if abs(f_mid) <= fixture.event_r_tolerance:
                break
            sign_change = f_lo > 0.0 and f_mid <= 0.0
            if sign_change:
                hi, f_hi = mid, f_mid
            else:
                lo, f_lo = mid, f_mid
    # Match the kernel's mandatory final direct fractional DP5 rerun.
    selected_state = (
        direct_fractional_state(left, parent_h, selected, fixture)
    )
    evaluations += 0 if selected == 0.0 else 1
    residual = abs(event_value(
        selected_state, fixture.spin, kind, horizon, fixture.escape_radius
    ))
    return {
        "kind": kind,
        "fraction": selected,
        "state": selected_state,
        "residual": event_value(
            selected_state, fixture.spin, kind, horizon, fixture.escape_radius
        ),
        "iterations": iterations,
        "bracket": [lo, hi, f_lo, f_hi],
    }, evaluations


def adaptive_integrate(fixture: TrajectoryFixture) -> dict[str, Any]:
    state = fixture.state
    initial = state
    spin = fixture.spin
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
    affine = 0.0
    h = min(max(abs(fixture.h0), fixture.h_min), fixture.h_max)
    attempted = accepted = rejected = root_evaluations = 0
    max_error = 0.0
    initial_two_h = ksref.two_hamiltonian(initial, spin)
    h_scale = hamiltonian_scale(initial, spin)
    initial_pt = initial[4]
    initial_pphi = p_phi(initial)
    max_two_h = 0.0
    max_pt = max_pphi = 0.0
    parent_start = state
    parent_trial = state
    parent_start_affine = affine
    parent_h = 0.0
    selected_candidate: dict[str, Any] | None = None
    candidates: dict[int, dict[str, Any] | None] = {
        EVENT_HORIZON: None, EVENT_ESCAPE: None,
    }
    min_accepted = math.inf
    max_accepted = 0.0
    last_accepted = 0.0
    next_suggested = h
    terminal_reason = "lambda-end"

    while affine < fixture.lambda_end:
        if attempted >= fixture.max_attempts:
            terminal_reason = "attempt-budget"
            break
        if accepted >= fixture.max_accepted:
            terminal_reason = "accepted-budget"
            break
        step = min(abs(h), fixture.lambda_end - affine)
        if not step > 0.0:
            break
        attempted += 1
        parent_start = state
        parent_start_affine = affine
        parent_h = step
        trial = dp54_trial(
            state, step, spin, fixture.absolute_x, fixture.absolute_p,
            fixture.relative_tolerance,
        )
        parent_trial = trial["state5"]
        error = float(trial["errorNorm"])
        if error <= 1.0:
            accepted += 1
            max_error = max(max_error, error)
            min_accepted = min(min_accepted, step)
            max_accepted = max(max_accepted, step)
            last_accepted = step
            candidates = {EVENT_HORIZON: None, EVENT_ESCAPE: None}
            if fixture.flags & FLAG_HORIZON:
                candidates[EVENT_HORIZON], evaluations = event_candidate(
                    state, step, fixture, EVENT_HORIZON, horizon
                )
                root_evaluations += evaluations
            if fixture.flags & FLAG_ESCAPE:
                candidates[EVENT_ESCAPE], evaluations = event_candidate(
                    state, step, fixture, EVENT_ESCAPE, horizon
                )
                root_evaluations += evaluations
            available = [row for row in candidates.values() if row is not None]
            if available:
                selected_candidate = min(
                    available, key=lambda row: (row["fraction"], row["kind"])
                )
                state = selected_candidate["state"]
                affine += step * selected_candidate["fraction"]
                terminal_reason = "event"
            else:
                state = trial["state5"]
                affine += step

            two_h = ksref.two_hamiltonian(state, spin)
            current_scale = hamiltonian_scale(state, spin)
            max_two_h = max(
                max_two_h,
                abs(two_h - initial_two_h) / max(h_scale, current_scale),
            )
            max_pt = max(max_pt, abs(state[4] - initial_pt))
            max_pphi = max(max_pphi, abs(p_phi(state) - initial_pphi))
            factor = 5.0 if error == 0.0 else min(
                5.0, max(0.2, 0.9 * error ** -0.2)
            )
            next_suggested = min(fixture.h_max, max(fixture.h_min, step * factor))
            h = next_suggested
            if selected_candidate is not None:
                break
        else:
            rejected += 1
            factor = min(0.5, max(0.1, 0.9 * error ** -0.25))
            next_suggested = min(fixture.h_max, max(fixture.h_min, step * factor))
            h = next_suggested
            if step <= fixture.h_min and h <= fixture.h_min:
                terminal_reason = "h-min-reject"
                break

    final_two_h = ksref.two_hamiltonian(state, spin)
    result = {
        "finalState": state,
        "parentStartState": parent_start,
        "parentTrialState": parent_trial,
        "attempted": attempted,
        "accepted": accepted,
        "rejected": rejected,
        "rootEvaluations": root_evaluations,
        "eventKind": selected_candidate["kind"] if selected_candidate else EVENT_NONE,
        "eventFraction": selected_candidate["fraction"] if selected_candidate else 1.0,
        "eventResidual": selected_candidate["residual"] if selected_candidate else 0.0,
        "eventIterations": selected_candidate["iterations"] if selected_candidate else 0,
        "candidateHorizon": candidates[EVENT_HORIZON],
        "candidateEscape": candidates[EVENT_ESCAPE],
        "finalAffine": affine,
        "parentStartAffine": parent_start_affine,
        "parentH": parent_h,
        "maxNormalizedTwoH": max_two_h,
        "maxAbsPT": max_pt,
        "maxAbsPPhi": max_pphi,
        "maxAcceptedError": max_error,
        "horizonRadius": horizon,
        "escapeRadius": fixture.escape_radius,
        "finalRadius": radius(state, spin),
        "initialInvariants": [initial_two_h, initial_pt, initial_pphi, h_scale],
        "finalInvariants": [final_two_h, state[4], p_phi(state), hamiltonian_scale(state, spin)],
        "eventInvariants": [final_two_h, state[4], p_phi(state), hamiltonian_scale(state, spin)],
        "stepStats": [0.0 if math.isinf(min_accepted) else min_accepted,
                      max_accepted, last_accepted, next_suggested],
        "terminalReason": terminal_reason,
    }
    return result


def outward_fixture_state(spin: float, index: int) -> State8:
    radius0 = max(4.8, 1.0 + math.sqrt(1.0 - spin * spin) + 2.0)
    x, y, z = ksref.spheroidal_to_cartesian(
        radius0, 0.91, 0.37 + 0.11 * index, spin
    )
    geometry = ksref.ks_geometry(x, y, z, spin)
    n = geometry.l_cov[1:4]
    tangent = ksref.perpendicular_unit(n, index)
    spatial = ksref.normalize3(ksref.add3(n, ksref.scale3(0.08, tangent)))
    pt = ksref.analytic_null_pt(geometry.factor, n, spatial, -1)
    return (0.0, x, y, z, pt, *spatial)


def schwarzschild_separatrix_state() -> State8:
    radius0 = 12.0
    critical_b = 3.0 * math.sqrt(3.0)
    factor = 2.0 / radius0
    py = critical_b / radius0
    # p_T=-1, p_z=0. Choose the inward root of H=0 at x=r,y=z=0.
    aa = 1.0 - factor
    bb = -2.0 * factor
    cc = py * py - 1.0 - factor
    px = (-bb - math.sqrt(bb * bb - 4.0 * aa * cc)) / (2.0 * aa)
    return (0.0, radius0, 0.0, 0.0, -1.0, px, py, 0.0)


def make_fixtures() -> list[TrajectoryFixture]:
    fixtures: list[TrajectoryFixture] = []
    base = ksref.make_fixtures()
    for item in base:
        initial_r = radius(item.state, item.spin)
        fixtures.append(TrajectoryFixture(
            identifier=f"reference-short-{item.identifier}",
            category="reference-short",
            region=item.region,
            pt_class=item.pt_class,
            spin=item.spin,
            state=item.state,
            flags=FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE,
            escape_radius=max(20.0, initial_r + 5.0),
            lambda_end=0.12,
            h0=0.04, h_min=2.5e-4, h_max=0.08,
            relative_tolerance=2.0e-5,
            absolute_x=2.0e-6, absolute_p=2.0e-6,
            event_r_tolerance=2.0e-5,
            max_attempts=128, max_accepted=96,
            root_iterations=24, event_scan_intervals=8,
        ))

    for index, spin in enumerate(ksref.SPINS):
        capture = ksref.horizon_event_fixture(spin)
        fixtures.append(TrajectoryFixture(
            identifier=f"capture-a{spin:+.3f}", category="capture",
            region="near-horizon", pt_class="negative", spin=spin,
            state=capture, flags=FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE,
            escape_radius=20.0, lambda_end=3.0,
            h0=0.071, h_min=1.0e-5, h_max=0.071,
            relative_tolerance=8.0e-6, absolute_x=8.0e-7, absolute_p=8.0e-7,
            event_r_tolerance=1.5e-5,
            max_attempts=512, max_accepted=384,
            root_iterations=28, event_scan_intervals=8,
        ))
        escaping = outward_fixture_state(spin, index)
        escape_initial = radius(escaping, spin)
        fixtures.append(TrajectoryFixture(
            identifier=f"escape-a{spin:+.3f}", category="escape",
            region="exterior", pt_class="negative", spin=spin,
            state=escaping, flags=FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE,
            escape_radius=escape_initial + 0.8, lambda_end=3.0,
            h0=0.11, h_min=1.0e-5, h_max=0.11,
            relative_tolerance=8.0e-6, absolute_x=8.0e-7, absolute_p=8.0e-7,
            event_r_tolerance=1.5e-5,
            max_attempts=256, max_accepted=192,
            root_iterations=28, event_scan_intervals=8,
        ))

        exterior = next(
            row for row in base
            if row.spin == spin and row.region == "exterior" and row.pt_class == "negative"
        )
        fixtures.append(TrajectoryFixture(
            identifier=f"no-event-a{spin:+.3f}", category="no-event",
            region="exterior", pt_class="negative", spin=spin,
            state=exterior.state, flags=FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE,
            escape_radius=40.0, lambda_end=0.2,
            h0=0.05, h_min=1.0e-4, h_max=0.08,
            relative_tolerance=1.0e-5, absolute_x=1.0e-6, absolute_p=1.0e-6,
            event_r_tolerance=1.5e-5,
            max_attempts=64, max_accepted=48,
            root_iterations=24, event_scan_intervals=8,
        ))

        for level, divisor in (("h", 1), ("h2", 2), ("h4", 4)):
            step = 6.4 / divisor
            fixtures.append(TrajectoryFixture(
                identifier=f"convergence-a{spin:+.3f}-{level}",
                category="convergence", region="exterior", pt_class="negative",
                spin=spin, state=exterior.state, flags=FLAG_VALID,
                escape_radius=80.0, lambda_end=6.4,
                h0=step, h_min=step, h_max=step,
                relative_tolerance=0.1, absolute_x=0.01, absolute_p=0.01,
                event_r_tolerance=2.0e-5,
                max_attempts=16, max_accepted=8,
                root_iterations=16, event_scan_intervals=4,
                convergence_group=f"a{spin:+.3f}", convergence_level=level,
            ))

    separation = schwarzschild_separatrix_state()
    fixtures.append(TrajectoryFixture(
        identifier="separatrix-like-schwarzschild-bcrit",
        category="separatrix-like", region="exterior", pt_class="negative",
        spin=0.0, state=separation,
        flags=FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE,
        escape_radius=30.0, lambda_end=10.0,
        h0=0.2, h_min=2.0e-5, h_max=0.2,
        relative_tolerance=3.0e-6, absolute_x=3.0e-7, absolute_p=3.0e-7,
        event_r_tolerance=1.0e-5,
        max_attempts=1024, max_accepted=768,
        root_iterations=28, event_scan_intervals=12,
    ))
    rejection_source = next(
        row for row in base
        if row.spin == 0.9 and row.region == "exterior" and row.pt_class == "negative"
    )
    fixtures.append(TrajectoryFixture(
        identifier="adaptive-rejection-a+0.900",
        category="adaptive-rejection", region="exterior", pt_class="negative",
        spin=0.9, state=rejection_source.state, flags=FLAG_VALID,
        escape_radius=80.0, lambda_end=2.4,
        h0=2.0, h_min=1.0e-5, h_max=2.0,
        relative_tolerance=1.0e-8, absolute_x=1.0e-9, absolute_p=1.0e-9,
        event_r_tolerance=1.0e-5,
        max_attempts=512, max_accepted=384,
        root_iterations=16, event_scan_intervals=4,
    ))
    return fixtures


def wrong_direction_outside_escape_fixture() -> TrajectoryFixture:
    """An inward ray outside r_escape; strict initial-domain policy rejects it."""
    spin = 0.0
    radius0 = 6.0
    x, y, z = ksref.spheroidal_to_cartesian(
        radius0, math.pi / 2.0, 0.41, spin
    )
    geometry = ksref.ks_geometry(x, y, z, spin)
    n = geometry.l_cov[1:4]
    tangent = ksref.perpendicular_unit(n, 1)
    spatial = ksref.normalize3(
        ksref.add3(ksref.scale3(-1.0, n), ksref.scale3(0.03, tangent))
    )
    pt = ksref.analytic_null_pt(geometry.factor, n, spatial, -1)
    state: State8 = (0.0, x, y, z, pt, *spatial)
    return TrajectoryFixture(
        identifier="negative-wrong-direction-outside-escape-inward",
        category="wrong-direction-negative", region="outside-escape",
        pt_class="negative", spin=spin, state=state,
        flags=FLAG_VALID | FLAG_ESCAPE,
        escape_radius=5.5, lambda_end=1.0,
        h0=0.1, h_min=1.0e-5, h_max=0.1,
        relative_tolerance=1.0e-5,
        absolute_x=1.0e-6, absolute_p=1.0e-6,
        event_r_tolerance=1.0e-5,
        max_attempts=64, max_accepted=48,
        root_iterations=24, event_scan_intervals=8,
    )


def rounded_fixture(fixture: TrajectoryFixture) -> TrajectoryFixture:
    return TrajectoryFixture(
        **{
            **fixture.__dict__,
            "spin": f32(fixture.spin),
            "state": tuple(f32(value) for value in fixture.state),
            "escape_radius": f32(fixture.escape_radius),
            "lambda_end": f32(fixture.lambda_end),
            "h0": f32(fixture.h0), "h_min": f32(fixture.h_min),
            "h_max": f32(fixture.h_max),
            "relative_tolerance": f32(fixture.relative_tolerance),
            "absolute_x": f32(fixture.absolute_x),
            "absolute_p": f32(fixture.absolute_p),
            "event_r_tolerance": f32(fixture.event_r_tolerance),
            "fractional_null_cap": f32(fixture.fractional_null_cap),
        }
    )


def encode_inputs(path: Path, fixtures: Sequence[TrajectoryFixture]) -> None:
    payload = bytearray()
    for index, fixture in enumerate(fixtures):
        payload += INPUT.pack(
            INPUT_VERSION, INPUT_BYTES, index, fixture.flags,
            *fixture.state[:4], *fixture.state[4:8],
            fixture.spin, 1.0, fixture.escape_radius, fixture.lambda_end,
            fixture.h0, fixture.h_min, fixture.h_max, fixture.relative_tolerance,
            fixture.absolute_x, fixture.absolute_p, fixture.event_r_tolerance,
            fixture.fractional_null_cap,
            fixture.max_attempts, fixture.max_accepted,
            fixture.root_iterations, fixture.event_scan_intervals,
            0.0, 0.0, 0.0, 0.0,
        )
    path.write_bytes(payload)


def decode_outputs(path: Path, count: int) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    if len(raw) != count * OUTPUT.size:
        raise ValidationError(
            f"trajectory output ABI mismatch: {len(raw)} bytes for {count} rows"
        )
    rows: list[dict[str, Any]] = []
    for index in range(count):
        values = OUTPUT.unpack_from(raw, index * OUTPUT.size)
        header = list(values[0:4])
        f0 = list(values[4:28])
        integers = list(values[28:40])
        tail = list(values[40:80])
        rows.append({
            "header": header,
            "finalState": f0[0:8],
            "parentStartState": f0[8:16],
            "parentTrialState": f0[16:24],
            "counts": integers[0:4],
            "eventInfo": integers[4:8],
            "ordering": integers[8:12],
            "affine": tail[0:4],
            "drifts": tail[4:8],
            "surfaces": tail[8:12],
            "candidateFractions": tail[12:16],
            "candidateResiduals": tail[16:20],
            "initialInvariants": tail[20:24],
            "finalInvariants": tail[24:28],
            "eventInvariants": tail[28:32],
            "stepStats": tail[32:36],
            "reserved": tail[36:40],
        })
    return rows


def maximum_scaled(lhs: Iterable[float], rhs: Iterable[float]) -> float:
    return max(abs(a - b) / max(1.0, abs(b)) for a, b in zip(lhs, rhs))


def maximum_absolute(lhs: Iterable[float], rhs: Iterable[float]) -> float:
    return max(abs(a - b) for a, b in zip(lhs, rhs))


def compile_runner(out: Path) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "kerr_ks_trajectory_runner.swift"
    binary = out / "kerr_ks_trajectory_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    arm64 = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
        text=True, capture_output=True, check=False,
    ).stdout.strip()
    architecture = "arm64" if arm64 == "1" else "x86_64"
    prefix, environment = swift_compile_prefix()
    command = prefix + [
        "-O", "-target", f"{architecture}-apple-macosx14.0",
        str(source), "-framework", "Foundation", "-framework", "Metal",
        "-o", str(binary),
    ]
    run(command, log=out / "swift_compile.log", environment=environment)
    file_description = run(
        ["/usr/bin/file", str(binary)], log=out / "runner_file.log"
    ).stdout.strip()
    lipo = run(
        ["/usr/bin/lipo", "-archs", str(binary)], log=out / "runner_lipo.log"
    ).stdout.strip().split()
    return binary, command, {
        "source": str(source), "sourceSHA256": sha256_file(source),
        "binary": str(binary), "binarySHA256": sha256_file(binary),
        "hardwareArm64Capability": arm64, "targetArchitecture": architecture,
        "fileDescription": file_description, "lipoArchitectures": lipo,
    }


def compile_metallib(
    out: Path, label: str, mutation: str | None,
) -> tuple[Path, list[str], list[str]]:
    air = out / f"trajectory_{label}.air"
    library = out / f"trajectory_{label}.metallib"
    command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math", f"-D{ENABLE_MACRO}=1",
    ]
    if mutation is not None:
        command.append(f"-D{MUTATIONS[mutation]}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, log=out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)]
    run(link, log=out / f"metallib_{label}.log")
    return library, command, link


def dispatch(
    runner: Path, library: Path, inputs: Path, output: Path, count: int, log: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    command = [str(runner), str(library), str(inputs), str(output), str(count)]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    return decode_outputs(output, count), command, summary


def compare_rows(
    actual: Sequence[Mapping[str, Any]],
    oracle: Sequence[Mapping[str, Any]],
    fixtures: Sequence[TrajectoryFixture],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, bool]]:
    rows: list[dict[str, Any]] = []
    for index, (gpu, cpu, fixture) in enumerate(zip(actual, oracle, fixtures)):
        endpoint_limit = (
            TOLERANCES["separatrixEndpointScaledMax"]
            if fixture.category == "separatrix-like"
            else TOLERANCES["endpointScaledMax"]
        )
        endpoint = maximum_scaled(gpu["finalState"], cpu["finalState"])
        parent_start = maximum_scaled(
            gpu["parentStartState"], cpu["parentStartState"]
        )
        parent_trial = maximum_scaled(
            gpu["parentTrialState"], cpu["parentTrialState"]
        )
        local_parent_trial = dp54_trial(
            tuple(gpu["parentStartState"]), float(gpu["affine"][2]),
            fixture.spin, fixture.absolute_x, fixture.absolute_p,
            fixture.relative_tolerance,
        )["state5"]
        parent_local_trial = maximum_scaled(
            gpu["parentTrialState"], local_parent_trial
        )
        gpu_event = int(gpu["eventInfo"][0])
        cpu_event = int(cpu["eventKind"])
        final_invariant_expected = [
            ksref.two_hamiltonian(tuple(gpu["finalState"]), fixture.spin),
            gpu["finalState"][4], p_phi(tuple(gpu["finalState"])),
            hamiltonian_scale(tuple(gpu["finalState"]), fixture.spin),
        ]
        invariant_readback = maximum_scaled(
            gpu["finalInvariants"], final_invariant_expected
        )
        initial_invariant_readback = maximum_scaled(
            gpu["initialInvariants"], cpu["initialInvariants"]
        )
        event_invariant_readback = (
            maximum_scaled(gpu["eventInvariants"], final_invariant_expected)
            if cpu_event != EVENT_NONE else 0.0
        )
        event_fraction_error = (
            abs(float(gpu["affine"][3]) - float(cpu["eventFraction"]))
            if cpu_event != EVENT_NONE else 0.0
        )
        terminal_local_root = 0.0
        if cpu_event != EVENT_NONE:
            locally_reintegrated_root = direct_fractional_state(
                tuple(gpu["parentStartState"]), float(gpu["affine"][2]),
                float(gpu["affine"][3]), fixture,
            )
            terminal_local_root = maximum_scaled(
                gpu["finalState"], locally_reintegrated_root
            )
        attempted_count = int(gpu["counts"][0])
        accepted_count = int(gpu["counts"][1])
        rejected_count = int(gpu["counts"][2])
        budget_bounds_valid = (
            attempted_count <= fixture.max_attempts and
            accepted_count <= fixture.max_accepted
        )
        accepted_error_valid = (
            math.isfinite(float(gpu["drifts"][3])) and
            float(gpu["drifts"][3]) <= 1.0 + 2.0e-6
        )
        step_stats_valid = (
            accepted_count > 0 and
            float(gpu["stepStats"][0]) > 0.0 and
            float(gpu["stepStats"][1]) >= float(gpu["stepStats"][0]) and
            float(gpu["stepStats"][1]) <= fixture.h_max * (1.0 + 2.0e-6) and
            float(gpu["stepStats"][2]) > 0.0 and
            fixture.h_min * (1.0 - 2.0e-6) <= float(gpu["stepStats"][3]) <=
                fixture.h_max * (1.0 + 2.0e-6)
        )
        row = {
            "index": index, "id": fixture.identifier,
            "category": fixture.category, "region": fixture.region,
            "spin": fixture.spin, "pTClass": fixture.pt_class,
            "headerValid": gpu["header"] == [
                OUTPUT_MARKER, OUTPUT_VERSION, index, OUTPUT_VALID_MASK
            ],
            "allFinite": all(math.isfinite(float(value)) for field in (
                "finalState", "parentStartState", "parentTrialState", "affine",
                "drifts", "surfaces", "candidateFractions",
                "candidateResiduals", "initialInvariants", "finalInvariants",
                "eventInvariants", "stepStats",
            ) for value in gpu[field]),
            "endpointScaled": endpoint,
            "endpointLimit": endpoint_limit,
            "parentStartScaled": parent_start,
            "parentTrialScaled": parent_trial,
            "parentLocalTrialScaled": parent_local_trial,
            "terminalLocalRootScaled": terminal_local_root,
            "gpuEventKind": gpu_event,
            "cpuEventKind": cpu_event,
            "eventFractionAbsolute": event_fraction_error,
            "eventResidual": abs(float(gpu["surfaces"][3])),
            "eventTolerance": float(gpu["candidateResiduals"][3]),
            "finalAffineScaled": abs(
                float(gpu["affine"][0]) - float(cpu["finalAffine"])
            ) / max(1.0, abs(float(cpu["finalAffine"]))),
            "acceptedDelta": abs(int(gpu["counts"][1]) - int(cpu["accepted"])),
            "rejectedDelta": abs(int(gpu["counts"][2]) - int(cpu["rejected"])),
            "ledgerReconciles": int(gpu["counts"][0]) == (
                int(gpu["counts"][1]) + int(gpu["counts"][2])
            ),
            "budgetBoundsValid": budget_bounds_valid,
            "acceptedErrorValid": accepted_error_valid,
            "stepStatsValid": step_stats_valid,
            "invariantReadbackScaled": invariant_readback,
            "initialInvariantReadbackScaled": initial_invariant_readback,
            "eventInvariantReadbackScaled": event_invariant_readback,
            "maxNormalizedTwoH": float(gpu["drifts"][0]),
            "maxAbsPTDrift": float(gpu["drifts"][1]),
            "maxAbsPPhiDrift": float(gpu["drifts"][2]),
            "eventOrderingValid": (
                gpu["ordering"] == [1, 2, 3, 0] and
                int(gpu["eventInfo"][3]) == 1
                if cpu_event != EVENT_NONE else
                gpu["ordering"] == [0, 0, 0, 0] and
                int(gpu["eventInfo"][3]) == 0
            ),
            "fractionalDiagnosticsValid": (
                abs(float(gpu["reserved"][0]) - fixture.fractional_null_cap)
                    <= 2.0e-7 and
                float(gpu["reserved"][1]) <= 1.0 + 2.0e-6 and
                float(gpu["reserved"][2]) <= fixture.fractional_null_cap + 2.0e-6 and
                float(gpu["reserved"][3]) <= fixture.fractional_null_cap + 2.0e-6
            ),
            "passed": False,
        }
        row["passed"] = bool(
            row["headerValid"] and row["allFinite"] and
            endpoint <= endpoint_limit and
            parent_local_trial <= TOLERANCES["parentLocalTrialScaledMax"] and
            terminal_local_root <= TOLERANCES["terminalLocalRootScaledMax"] and
            gpu_event == cpu_event and
            event_fraction_error <= TOLERANCES["eventFractionAbsMax"] and
            row["finalAffineScaled"] <= TOLERANCES["finalAffineScaledMax"] and
            (cpu_event == EVENT_NONE or row["eventResidual"] <= max(
                TOLERANCES["eventRadiusResidualMax"],
                2.0 * row["eventTolerance"],
            )) and
            row["ledgerReconciles"] and row["budgetBoundsValid"] and
            row["acceptedErrorValid"] and row["stepStatsValid"] and
            invariant_readback <= TOLERANCES["invariantReadbackScaledMax"] and
            initial_invariant_readback <= TOLERANCES["invariantReadbackScaledMax"] and
            event_invariant_readback <= TOLERANCES["invariantReadbackScaledMax"] and
            row["maxNormalizedTwoH"] <= TOLERANCES["gpuMaxNormalizedTwoH"] and
            row["maxAbsPTDrift"] <= TOLERANCES["gpuMaxAbsPTDrift"] and
            row["maxAbsPPhiDrift"] <= TOLERANCES["gpuMaxAbsPPhiDrift"] and
            row["eventOrderingValid"] and row["fractionalDiagnosticsValid"]
        )
        rows.append(row)

    metrics = {
        "rowCount": len(rows),
        "passedRowCount": sum(row["passed"] for row in rows),
        "validHeaderCount": sum(row["headerValid"] for row in rows),
        "finiteRowCount": sum(row["allFinite"] for row in rows),
        "maximumEndpointScaled": max(row["endpointScaled"] for row in rows),
        "maximumParentStartScaled": max(row["parentStartScaled"] for row in rows),
        "maximumParentTrialScaled": max(row["parentTrialScaled"] for row in rows),
        "maximumParentLocalTrialScaled": max(row["parentLocalTrialScaled"] for row in rows),
        "maximumTerminalLocalRootScaled": max(row["terminalLocalRootScaled"] for row in rows),
        "maximumEventFractionAbsolute": max(row["eventFractionAbsolute"] for row in rows),
        "maximumEventResidual": max(row["eventResidual"] for row in rows),
        "maximumAcceptedDelta": max(row["acceptedDelta"] for row in rows),
        "maximumRejectedDelta": max(row["rejectedDelta"] for row in rows),
        "maximumInvariantReadbackScaled": max(row["invariantReadbackScaled"] for row in rows),
        "maximumInitialInvariantReadbackScaled": max(row["initialInvariantReadbackScaled"] for row in rows),
        "maximumEventInvariantReadbackScaled": max(row["eventInvariantReadbackScaled"] for row in rows),
        "maximumFinalAffineScaled": max(row["finalAffineScaled"] for row in rows),
        "maximumNormalizedTwoH": max(row["maxNormalizedTwoH"] for row in rows),
        "maximumAbsPTDrift": max(row["maxAbsPTDrift"] for row in rows),
        "maximumAbsPPhiDrift": max(row["maxAbsPPhiDrift"] for row in rows),
        "gpuEventKindCounts": {
            str(kind): sum(row["gpuEventKind"] == kind for row in rows)
            for kind in (EVENT_NONE, EVENT_HORIZON, EVENT_ESCAPE)
        },
    }
    checks = {
        "allRowsPassBinary64Comparison": metrics["passedRowCount"] == len(rows),
        "allActualKernelMarkersValid": metrics["validHeaderCount"] == len(rows),
        "allReadbackFinite": metrics["finiteRowCount"] == len(rows),
        "allLedgersReconcile": all(row["ledgerReconciles"] for row in rows),
        "allAttemptAndAcceptedBudgetsRespected": all(
            row["budgetBoundsValid"] for row in rows
        ),
        "allAcceptedEmbeddedErrorsWithinUnity": all(
            row["acceptedErrorValid"] for row in rows
        ),
        "allAcceptedStepStatisticsValid": all(
            row["stepStatsValid"] for row in rows
        ),
        "allTerminalOrderingContractsValid": all(row["eventOrderingValid"] for row in rows),
        "allFractionalErrorAndNullDiagnosticsValid": all(
            row["fractionalDiagnosticsValid"] for row in rows
        ),
    }
    return rows, metrics, checks


def convergence_metrics(
    actual: Sequence[Mapping[str, Any]], fixtures: Sequence[TrajectoryFixture],
) -> tuple[list[dict[str, Any]], bool]:
    groups = sorted({row.convergence_group for row in fixtures if row.convergence_group})
    rows: list[dict[str, Any]] = []
    for group in groups:
        indices = {
            fixture.convergence_level: index
            for index, fixture in enumerate(fixtures)
            if fixture.convergence_group == group
        }
        coarse = actual[indices["h"]]["finalState"]
        half = actual[indices["h2"]]["finalState"]
        quarter = actual[indices["h4"]]["finalState"]
        h_h2 = maximum_scaled(coarse, half)
        h2_h4 = maximum_scaled(half, quarter)
        order = math.log(h_h2 / h2_h4, 2.0) if h_h2 > 0.0 and h2_h4 > 0.0 else math.inf
        row = {
            "group": group, "hVsH2Scaled": h_h2,
            "h2VsH4Scaled": h2_h4, "observedOrder": order,
            "passed": order >= TOLERANCES["minimumConvergenceOrder"] and
                      h2_h4 <= TOLERANCES["convergenceFinePairScaledMax"],
        }
        rows.append(row)
    return rows, all(row["passed"] for row in rows)


def mutation_witness(
    normal_path: Path, mutated_path: Path,
    normal_rows: Sequence[Mapping[str, Any]], mutated_rows: Sequence[Mapping[str, Any]],
    oracle: Sequence[Mapping[str, Any]], fixtures: Sequence[TrajectoryFixture],
) -> dict[str, Any]:
    compared, metrics, checks = compare_rows(mutated_rows, oracle, fixtures)
    changed = sum(
        normal_path.read_bytes()[index * OUTPUT_BYTES:(index + 1) * OUTPUT_BYTES] !=
        mutated_path.read_bytes()[index * OUTPUT_BYTES:(index + 1) * OUTPUT_BYTES]
        for index in range(len(fixtures))
    )
    return {
        "changedRowCount": changed,
        "changedFraction": changed / len(fixtures),
        "binary64ComparatorRejectedRowCount": (
            len(fixtures) - metrics["passedRowCount"]
        ),
        "binary64ComparatorGateRejected": not all(checks.values()),
        "metrics": metrics,
        "failedRowIDs": [row["id"] for row in compared if not row["passed"]],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    source_before = source_aggregate()
    gr_source = GR_MATH.read_text(encoding="utf-8")
    volume_source = read_source(VOLUME_RT)
    combined = gr_source + "\n" + volume_source
    source_contract = {
        "dp5PrimitivePresent": "kerr_ks_cartesian_dp5_trial" in gr_source,
        "adaptiveDecisionPresent": "kerr_ks_cartesian_adaptive_decision" in gr_source,
        "trajectoryKernelPresent": KERNEL in combined,
        "optInGuardPresent": ENABLE_MACRO in combined,
        "fixedInputOutputStructsPresent": all(token in combined for token in (
            "KerrKSCartesianTrajectoryInputV1", "KerrKSCartesianTrajectoryOutputV1",
        )),
        "compiledMutationsPresent": all(macro in combined for macro in MUTATIONS.values()),
        "fractionalEmbeddedErrorFailsClosed": (
            "trial.errorNorm > 1.0" in gr_source and
            "kerr_ks_cartesian_direct_fractional_dp5" in gr_source
        ),
        "fractionalNullCapFailsClosed": (
            "normalizedHamiltonianOut <= normalizedHamiltonianCap" in gr_source and
            "fractionalNullCap = input.tolerances.w" in volume_source
        ),
        "initialDomainStrictlyBetweenEnabledSurfaces": all(
            token in volume_source for token in (
                "initialRadius > horizonRadius + eventRadiusTolerance",
                "initialRadius < escapeRadius - eventRadiusTolerance",
            )
        ),
        "terminalSurfacesAreOriented": all(
            token in gr_source for token in (
                "requiredRadialDirection < 0",
                "previousResidual > 0.0 && sampleResidual <= 0.0",
                "previousResidual < 0.0 && sampleResidual >= 0.0",
            )
        ),
        "boundedDetectedCandidatesUseMinimumFractionAndTieFailClosed": all(
            token in volume_source for token in (
                "horizonCandidate.fraction < escapeCandidate.fraction",
                "else if (escapeCandidate.fraction <",
                "horizonCandidate.fraction)",
                "eventEvaluationValid = false",
            )
        ),
        "noProductionSwiftDispatch": KERNEL not in "\n".join(
            path.read_text(encoding="utf-8", errors="replace")
            for path in (ROOT / "Blackhole" / "Sources").rglob("*.swift")
        ),
    }
    if not all(source_contract.values()):
        raise ValidationError(f"trajectory source contract failed: {source_contract}")

    cpu_prerequisite = ksref.build_report()
    if not cpu_prerequisite["passed"]:
        raise ValidationError("Cartesian KS binary64 RHS prerequisite failed")
    cpu_prerequisite_path = out / "cpu_reference_prerequisite.json"
    atomic_json(cpu_prerequisite_path, cpu_prerequisite)

    fixtures = [rounded_fixture(row) for row in make_fixtures()]
    input_path = out / "trajectory_inputs_float32.bin"
    encode_inputs(input_path, fixtures)
    oracle = [adaptive_integrate(row) for row in fixtures]
    wrong_direction = rounded_fixture(wrong_direction_outside_escape_fixture())
    wrong_direction_input = out / "wrong_direction_input.bin"
    encode_inputs(wrong_direction_input, [wrong_direction])
    wrong_geometry = ksref.ks_geometry(
        wrong_direction.state[1], wrong_direction.state[2],
        wrong_direction.state[3], wrong_direction.spin,
    )
    wrong_rhs = ksref.hamiltonian_rhs(
        wrong_direction.state, wrong_direction.spin
    )
    wrong_dr = tuple(
        wrong_geometry.grad_r2[index] / (2.0 * wrong_geometry.r)
        for index in range(3)
    )
    wrong_initial_radial_derivative = math.fsum(
        wrong_dr[index] * wrong_rhs[index + 1] for index in range(3)
    )

    metal_version = run(
        ["xcrun", "-sdk", "macosx", "metal", "--version"],
        log=out / "metal_version.log",
    ).stdout.strip()
    runner, swift_command, runner_artifacts = compile_runner(out)
    normal_library, normal_compile, normal_link = compile_metallib(out, "normal", None)
    mutation_products: dict[str, tuple[Path, list[str], list[str]]] = {
        name: compile_metallib(out, f"mutation_{name}", name) for name in MUTATIONS
    }

    normal_path = out / "normal.bin"
    normal, normal_run, device = dispatch(
        runner, normal_library, input_path, normal_path, len(fixtures),
        out / "run_normal.log",
    )
    repeat_path = out / "normal_repeat.bin"
    repeated, repeat_run, repeat_device = dispatch(
        runner, normal_library, input_path, repeat_path, len(fixtures),
        out / "run_normal_repeat.log",
    )
    rows, metrics, comparison_checks = compare_rows(normal, oracle, fixtures)
    convergence, convergence_passed = convergence_metrics(normal, fixtures)
    wrong_direction_output_path = out / "wrong_direction_output.bin"
    wrong_direction_rows, wrong_direction_run, wrong_direction_device = dispatch(
        runner, normal_library, wrong_direction_input,
        wrong_direction_output_path, 1, out / "run_wrong_direction.log",
    )
    wrong_gpu = wrong_direction_rows[0]
    wrong_direction_rejected = (
        wrong_initial_radial_derivative < 0.0 and
        radius(wrong_direction.state, wrong_direction.spin) >
            wrong_direction.escape_radius and
        wrong_gpu["header"][0:3] == [OUTPUT_MARKER, OUTPUT_VERSION, 0] and
        int(wrong_gpu["header"][3]) != OUTPUT_VALID_MASK and
        wrong_gpu["counts"] == [0, 0, 0, 0] and
        int(wrong_gpu["eventInfo"][0]) == EVENT_NONE and
        int(wrong_gpu["eventInfo"][3]) == 0
    )

    mutation_reports: dict[str, Any] = {}
    mutation_commands: dict[str, Any] = {}
    for name, (library, compile_command, link_command) in mutation_products.items():
        output_path = out / f"mutation_{name}.bin"
        mutated, run_command, mutation_device = dispatch(
            runner, library, input_path, output_path, len(fixtures),
            out / f"run_mutation_{name}.log",
        )
        mutation_reports[name] = {
            **mutation_witness(
                normal_path, output_path, normal, mutated, oracle, fixtures
            ),
            "metallib": str(library), "metallibSHA256": sha256_file(library),
            "readback": str(output_path), "readbackSHA256": sha256_file(output_path),
            "device": mutation_device,
        }
        mutation_commands[name] = {
            "compile": compile_command, "link": link_command, "run": run_command,
        }

    tampered_path = out / "tampered_header.bin"
    tampered = bytearray(normal_path.read_bytes())
    tampered[0] ^= 1
    tampered_path.write_bytes(tampered)
    tampered_rows = decode_outputs(tampered_path, len(fixtures))
    _, _, tampered_checks = compare_rows(tampered_rows, oracle, fixtures)

    source_after = source_aggregate()
    spins = sorted({fixture.spin for fixture in fixtures})
    regions = sorted({fixture.region for fixture in fixtures})
    pt_classes = sorted({fixture.pt_class for fixture in fixtures})
    categories = sorted({fixture.category for fixture in fixtures})
    checks: dict[str, bool] = {
        **comparison_checks,
        "hH2H4ConvergencePasses": convergence_passed,
        "normalRepeatByteDeterministic": normal_path.read_bytes() == repeat_path.read_bytes(),
        "repeatComparisonPasses": all(compare_rows(repeated, oracle, fixtures)[2].values()),
        "signedSpinCoverageComplete": spins == [
            -0.9980000257492065, -0.8999999761581421, -0.5,
            0.0, 0.5, 0.8999999761581421, 0.9980000257492065,
        ],
        "requiredRegionCoverageComplete": {
            "exterior", "near-axis", "near-horizon"
        }.issubset(regions),
        "futurePastZeroPTCoverageComplete": pt_classes == ["negative", "positive", "zero"],
        "captureEscapeNoEventSeparatrixCoverageComplete": {
            "capture", "escape", "no-event", "separatrix-like"
        }.issubset(categories),
        "actualEventKindsCoverHorizonEscapeAndNone": all(
            int(metrics["gpuEventKindCounts"][str(kind)]) > 0
            for kind in (EVENT_NONE, EVENT_HORIZON, EVENT_ESCAPE)
        ),
        "physicalCorpusNeverUsesFixedEventPriority": all(
            int(row["ordering"][3]) == 0 for row in normal
        ),
        "adaptiveRejectionActuallyExercised": any(
            fixture.category == "adaptive-rejection" and
            int(normal[index]["counts"][2]) > 0 and
            int(oracle[index]["rejected"]) > 0
            for index, fixture in enumerate(fixtures)
        ),
        "fixedConvergenceLedgersMatchDeclaredHGrid": all(
            int(normal[index]["counts"][0]) ==
                {"h": 1, "h2": 2, "h4": 4}[str(fixture.convergence_level)] and
            int(normal[index]["counts"][1]) ==
                {"h": 1, "h2": 2, "h4": 4}[str(fixture.convergence_level)] and
            int(normal[index]["counts"][2]) == 0
            for index, fixture in enumerate(fixtures)
            if fixture.category == "convergence"
        ),
        "wrongDirectionOutsideEscapeFailsClosed": wrong_direction_rejected,
        "bothCompiledMutationsChangeAndFail": all(
            report["changedFraction"] >= TOLERANCES["mutationMinimumChangedFraction"] and
            report["binary64ComparatorGateRejected"] and
            report["binary64ComparatorRejectedRowCount"] > 0
            for report in mutation_reports.values()
        ),
        "tamperedReadbackRejected": not all(tampered_checks.values()),
        "safePreciseMetalCompileRequested": all(
            "-fno-fast-math" in command and "-ffast-math" not in command
            for command in [normal_compile] + [row[1] for row in mutation_products.values()]
        ),
        "runnerIsNativeAppleSiliconArm64": (
            runner_artifacts["hardwareArm64Capability"] == "1" and
            runner_artifacts["targetArchitecture"] == "arm64" and
            runner_artifacts["lipoArchitectures"] == ["arm64"]
        ),
        "actualRunnerABIReported": (
            int(device.get("rowCount", -1)) == len(fixtures) and
            int(device.get("inputStrideBytes", -1)) == INPUT_BYTES and
            int(device.get("outputStrideBytes", -1)) == OUTPUT_BYTES
        ),
        "rendererSourceAggregateStable": source_before == source_after,
        "sourceContractComplete": all(source_contract.values()),
        "cpuReferencePrerequisitePassed": bool(cpu_prerequisite["passed"]),
        "productionCutoverNotClaimed": True,
    }
    failures = sorted(name for name, passed in checks.items() if not passed)
    report = {
        "schema": "kerrKSTrajectoryActualMetalValidationV1",
        "status": "PASS-SCOPED" if not failures else "FAIL-RUN",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "productionCutoverProven": False,
        "scope": (
            "actual native-arm64 Apple-GPU binary32 readback of the opt-in "
            "Cartesian ingoing Kerr-Schild DP5(4), adaptive controller, and "
            "bounded-scan first-detected horizon/escape event kernel against "
            "a binary64 mirror comparator with an independently provided "
            "Hamiltonian RHS"
        ),
        "checks": checks,
        "failures": failures,
        "fixedTolerancePolicy": {
            "values": dict(TOLERANCES), "declaredBeforeDispatch": True,
            "noPerSpinRelaxation": True,
        },
        "metrics": metrics,
        "convergence": convergence,
        "comparisonMethod": {
            "gpuPrecision": "binary32",
            "comparatorPrecision": "binary64",
            "hamiltonianRHSIndependentlyProvided": True,
            "dp54TableauMirrorsGPUContract": True,
            "adaptiveControllerMirrorsGPUContract": True,
            "eventScanAndBisectionMirrorGPUContract": True,
            "algorithmicallyIndependentTrajectoryOracle": False,
            "stepPartitionEqualityRequired": False,
            "attemptedAcceptedRejectedCountDeltasAreDiagnosticsOnly": True,
        },
        "eventDetectionEvidence": {
            "classification": "bounded-uniform-scan-first-detected-crossing",
            "fixtureScanIntervals": sorted({
                fixture.event_scan_intervals for fixture in fixtures
            }),
            "kernelMaximumScanIntervals": 64,
            "firstOrientedSampleBracketBisected": True,
            "intervalCertifiedEarliestRoot": False,
            "multipleCrossingsInsideOneUnsampledIntervalExcluded": False,
        },
        "fixtureCoverage": {
            "rowCount": len(fixtures), "spins": spins, "regions": regions,
            "pTClasses": pt_classes, "categories": categories,
            "arbitraryCovectorsUsed": False,
            "zeroPTOnlyWhereAnalyticNullSolutionExists": True,
            "labels": [fixture.__dict__ | {"state": list(fixture.state)} for fixture in fixtures],
        },
        "rows": rows,
        "compiledMutationWitnesses": mutation_reports,
        "wrongDirectionNegativeControl": {
            "id": wrong_direction.identifier,
            "initialRadius": radius(wrong_direction.state, wrong_direction.spin),
            "escapeRadius": wrong_direction.escape_radius,
            "initialDrDlambda": wrong_initial_radial_derivative,
            "header": wrong_gpu["header"], "counts": wrong_gpu["counts"],
            "eventInfo": wrong_gpu["eventInfo"],
            "passed": wrong_direction_rejected,
            "device": wrong_direction_device,
        },
        "sourceContract": source_contract,
        "diagnosticProbeABI": {
            "kernel": KERNEL, "version": OUTPUT_VERSION,
            "inputStrideBytes": INPUT_BYTES, "outputStrideBytes": OUTPUT_BYTES,
            "productionPackedABIChanged": False,
        },
        "device": device,
        "repeatDevice": repeat_device,
        "compiler": {"metalVersion": metal_version, "metalMathMode": "safe-precise"},
        "rendererProductPairSource": {
            key: value for key, value in source_after.items() if key != "members"
        },
        "sourceMembers": source_after["members"],
        "artifacts": {
            "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256_file(Path(__file__).resolve())},
            "cpuReference": {"path": str(CPU_REFERENCE), "sha256": sha256_file(CPU_REFERENCE)},
            "cpuPrerequisiteReport": {"path": str(cpu_prerequisite_path), "sha256": sha256_file(cpu_prerequisite_path)},
            "grMathMetal": {"path": str(GR_MATH), "sha256": sha256_file(GR_MATH)},
            "volumeRTMetal": {"path": str(VOLUME_RT), "sha256": sha256_file(VOLUME_RT)},
            "runner": runner_artifacts,
            "inputs": {"path": str(input_path), "sha256": sha256_file(input_path)},
            "wrongDirectionInput": {"path": str(wrong_direction_input), "sha256": sha256_file(wrong_direction_input)},
            "wrongDirectionOutput": {"path": str(wrong_direction_output_path), "sha256": sha256_file(wrong_direction_output_path)},
            "normalMetallib": {"path": str(normal_library), "sha256": sha256_file(normal_library)},
            "normalReadback": {"path": str(normal_path), "sha256": sha256_file(normal_path)},
            "repeatReadback": {"path": str(repeat_path), "sha256": sha256_file(repeat_path)},
            "tamperedReadback": {"path": str(tampered_path), "sha256": sha256_file(tampered_path)},
        },
        "commands": {
            "swiftCompile": swift_command, "normalCompile": normal_compile,
            "normalLink": normal_link, "normalRun": normal_run,
            "repeatRun": repeat_run,
            "wrongDirectionRun": wrong_direction_run,
            "mutations": mutation_commands,
        },
        "limitations": [
            "The kernel is opt-in validation code and this report does not prove a production renderer call chain or cutover.",
            "Each accepted parent step uses a bounded uniform event scan (4, 8, or 12 intervals in this corpus; kernel maximum 64) and bisects the first oriented sampled bracket. This proves only the first-detected crossing under that bounded scan, not an interval-certified earliest root; multiple crossings wholly inside one unsampled interval are not excluded.",
            "The binary64 comparator intentionally mirrors the GPU DP5(4) tableau, adaptive controller, and event scan/bisection; only the Hamiltonian RHS is independently provided. It is therefore not an algorithmically independent trajectory oracle.",
            "Binary32 and binary64 adaptive step partitions can differ. Attempted, accepted, and rejected count deltas are diagnostics only; step-by-step ledger equality is neither required nor claimed, while each GPU ledger must still reconcile internally and respect its budgets.",
            "The separatrix-like fixture is a finite-duration Schwarzschild critical-impact trajectory, not a proof of global basin-boundary topology.",
            "Strict initial-between-surfaces and oriented causal crossings make a physical same-segment horizon+escape candidate pair unavailable in this corpus; minimum-fraction/tie-fail logic is source-audited, while runtime rows separately exercise both event kinds without a fixed priority.",
            "Binary32 agreement and h/h2/h4 behavior are bounded numerical evidence, not mathematical exactness.",
            "No radiative transfer, accretion model, observer worldline, sensor, slow-light interpolation, or external GR code is validated here.",
        ],
        "environment": {"platform": platform.platform(), "python": sys.version},
        "reportContentDigestExcludingSelf": "",
    }
    report["reportContentDigestExcludingSelf"] = canonical_sha256(report)
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    print(json.dumps({
        "status": report["status"], "rowCount": len(fixtures),
        "device": device.get("device"), "failures": failures,
        "metrics": metrics, "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
    }, indent=2, sort_keys=True, allow_nan=False))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(2)
