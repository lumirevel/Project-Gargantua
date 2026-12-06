#!/usr/bin/env python3
"""Execute the KS-GEO-4A0 event certificate helpers on actual Apple Metal.

The dedicated macro-only probe encloses binary32 cubic-Hermite coefficients
with outward-widened intervals, enumerates all equatorial roots, proves oblate
annulus support, and orders horizon/escape/disk candidates.  Production-radial
rows call the same fast-root-free/global-monotone wrapper and K-aware direct
fractional-DP5 commit helper used by the default-off renderer candidate.

Passing is scoped shared-helper evidence only.  The probe does not prove live
renderer dispatch, continuum-geodesic enclosure, or scientific promotion.
"""

from __future__ import annotations

from metal_trace_source import trace_source_files

import argparse
from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import struct
import subprocess
import sys
from typing import Any, Iterable, Mapping, Sequence

import validate_kerr_ks_cartesian_reference as ksref
import validate_kerr_ks_thin_event_reference as exact
from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
CONTRACT = ROOT / "docs" / "realism" / "kerr_ks_thin_event_certificate_v1.md"
EXACT_VALIDATOR = ROOT / "scripts" / "validate_kerr_ks_thin_event_reference.py"
KS_REFERENCE = ROOT / "scripts" / "validate_kerr_ks_cartesian_reference.py"
SWIFT_TOOLCHAIN = ROOT / "scripts" / "swift_toolchain.py"
REGRESSION_SCRIPTS = (
    ROOT / "scripts" / "validate_kerr_ks_trajectory_metal.py",
    ROOT / "scripts" / "validate_kerr_ks_coordinate_bridge_metal.py",
    ROOT / "scripts" / "validate_kerr_ks_observer_launch_metal.py",
)
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_hermite_event_metal")

ENABLE_MACRO = "BH_ENABLE_KS_CERTIFIED_EVENT_PROBE"
KERNEL = "kerrKSCertifiedThinEventProbeV1"
INPUT_BYTES = 192
OUTPUT_BYTES = 368
MARKER = 0x4B534345
VERSION = 1
PROPERTY_KERNEL = "kerrKSIntervalPropertyProbeV1"
PROPERTY_INPUT_BYTES = 128
PROPERTY_OUTPUT_BYTES = 64
PROPERTY_MARKER = 0x4B534950
PROPERTY_VERSION = 1
PROPERTY_SEED = 0x4B534345
PROPERTY_ROWS = 12_000
PIPELINE_CREATION_LIMIT_SECONDS = 120.0
DISPATCH_PER_REPEAT_LIMIT_SECONDS = 10.0

STATUS_INVALID = 0
STATUS_NONE = 1
STATUS_EVENT = 2
STATUS_AMBIGUOUS = 3
EVENT_NONE = 0
EVENT_HORIZON = 1
EVENT_ESCAPE = 2
EVENT_DISK = 3

FLAG_VALID = 1 << 0
FLAG_EXPLICIT = 1 << 1
FLAG_HORIZON = 1 << 2
FLAG_ESCAPE = 1 << 3
FLAG_DISK = 1 << 4
FLAG_DIRECT = 1 << 5
FLAG_FRACTION_ERROR_PROBE = 1 << 6
FLAG_FRACTION_H_PROBE = 1 << 7
FLAG_KILLING_PROBE = 1 << 8
FLAG_PRODUCTION_RADIAL = 1 << 9

MUTATIONS: dict[str, str] = {
    "no_outward_widen": "BH_KS_CERT_EVENT_MUTATE_NO_OUTWARD_WIDEN",
    "spherical_radius": "BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS",
    "cylindrical_disk_radius": (
        "BH_KS_CERT_EVENT_MUTATE_CYLINDRICAL_DISK_RADIUS"
    ),
    "right_first": "BH_KS_CERT_EVENT_MUTATE_RIGHT_FIRST",
    "fixed_priority": "BH_KS_CERT_EVENT_MUTATE_FIXED_PRIORITY",
    "wrong_sign_variation": (
        "BH_KS_CERT_EVENT_MUTATE_WRONG_SIGN_VARIATION"
    ),
    "tangent_as_miss": "BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS",
    "skip_derivative": (
        "BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION"
    ),
    "interpolated_commit": (
        "BH_KS_CERT_EVENT_MUTATE_INTERPOLATED_COMMIT"
    ),
    "parent_error_bypass": (
        "BH_KS_CERT_EVENT_MUTATE_PARENT_ERROR_BYPASS"
    ),
    "parent_h_bypass": "BH_KS_CERT_EVENT_MUTATE_PARENT_H_BYPASS",
    "fraction_error_bypass": (
        "BH_KS_CERT_EVENT_MUTATE_FRACTION_ERROR_BYPASS"
    ),
    "fraction_h_bypass": (
        "BH_KS_CERT_EVENT_MUTATE_FRACTION_H_BYPASS"
    ),
    "killing_drift_bypass": (
        "BH_KS_CERT_EVENT_MUTATE_KILLING_DRIFT_BYPASS"
    ),
    "residual_bypass": "BH_KS_CERT_EVENT_MUTATE_RESIDUAL_BYPASS",
    "monotone_skip_derivative": (
        "BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION"
    ),
}

MUTATION_WITNESSES: dict[str, dict[str, Any]] = {
    "no_outward_widen": {
        "probe": "property",
        "id": "property_2_0002",
        "assertion": "exact-fraction-not-contained",
        "failurePrefixes": ("exact-fraction-not-contained",),
    },
    "spherical_radius": {
        "probe": "event",
        "id": "signed_oblate_positive",
        "assertion": "oblate-fixed-surface-semantics",
        "failurePrefixes": (
            "status:", "kind:", "disk-root-count", "selected-bracket",
            "disk-bracket-",
        ),
    },
    "cylindrical_disk_radius": {
        "probe": "event",
        "id": "signed_oblate_positive",
        "assertion": "oblate-annulus-support-semantics",
        "failurePrefixes": (
            "status:", "kind:", "disk-root-count", "selected-bracket",
            "disk-bracket-",
        ),
    },
    "right_first": {
        "probe": "event",
        "id": "disk_three_roots",
        "assertion": "left-first-root-enumeration",
        "failurePrefixes": (
            "status:", "disk-root-count", "selected-bracket",
            "disk-bracket-", "disk-order-",
        ),
    },
    "fixed_priority": {
        "probe": "event",
        "id": "disk_before_horizon",
        "assertion": "strict-affine-earliest-event-ordering",
        "failurePrefixes": ("status:", "kind:", "selected-bracket"),
    },
    "wrong_sign_variation": {
        "probe": "event",
        "id": "disk_three_roots",
        "assertion": "bernstein-sign-variation",
        "failurePrefixes": (
            "status:", "disk-root-count", "selected-bracket",
            "disk-bracket-",
        ),
    },
    "tangent_as_miss": {
        "probe": "event",
        "id": "control_disk_tangent_only",
        "assertion": "unresolved-tangent-remains-ambiguous",
        "failurePrefixes": ("status:",),
    },
    "skip_derivative": {
        "probe": "event",
        "id": "disk_tangent",
        "assertion": "strict-endpoint-derivative-orientation",
        "failurePrefixes": ("status:", "disk-root-count"),
    },
    "interpolated_commit": {
        "probe": "event",
        "id": "physical_disk_a+0.0",
        "assertion": "fresh-direct-fractional-dp5-commit",
        "failurePrefixes": (
            "status-not-event", "kind-not-disk", "event-residual",
            "disk-support", "float-enclosure",
            "fresh-direct-commit-evidence",
        ),
    },
    "parent_error_bypass": {
        "probe": "event",
        "id": "control_parent_error_gate",
        "assertion": "parent-error-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "parent_h_bypass": {
        "probe": "event",
        "id": "control_parent_h_gate",
        "assertion": "parent-homogeneous-null-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "fraction_error_bypass": {
        "probe": "event",
        "id": "control_fraction_error_gate_probe",
        "assertion": "fraction-error-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "fraction_h_bypass": {
        "probe": "event",
        "id": "control_fraction_h_gate_probe",
        "assertion": "fraction-homogeneous-null-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "killing_drift_bypass": {
        "probe": "event",
        "id": "control_killing_gate_probe",
        "assertion": "fraction-killing-drift-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "residual_bypass": {
        "probe": "event",
        "id": "control_fractional_residual_gate",
        "assertion": "fractional-event-residual-gate",
        "failurePrefixes": ("status:", "reason-mask:"),
    },
    "monotone_skip_derivative": {
        "probe": "event",
        "id": "production_radial_hidden_double_horizon",
        "assertion": "production-monotone-fallback-rejects-hidden-double-root",
        "failurePrefixes": ("status:", "reason-mask:", "production-branch:"),
    },
}

KIND_NAME = {
    EVENT_NONE: None,
    EVENT_HORIZON: exact.HORIZON,
    EVENT_ESCAPE: exact.ESCAPE,
    EVENT_DISK: exact.DISK,
}
STATUS_NAME = {
    STATUS_INVALID: exact.INVALID,
    STATUS_NONE: exact.NONE,
    STATUS_EVENT: exact.EVENT,
    STATUS_AMBIGUOUS: exact.AMBIGUOUS,
}

CORE_MUTATIONS = (
    "no_outward_widen",
    "spherical_radius",
    "cylindrical_disk_radius",
    "right_first",
    "fixed_priority",
    "tangent_as_miss",
    "skip_derivative",
    "interpolated_commit",
    "parent_h_bypass",
)

SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count >= 5 &&
      CommandLine.arguments.count <= 7 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT [EXPECT_KERNEL] [REPEAT_COUNT]")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else {
    die("invalid row count")
}
let expectKernel = CommandLine.arguments.count == 5 ||
                   CommandLine.arguments[5] != "0"
let repeatCount: Int
if CommandLine.arguments.count == 7 {
    guard let parsed = Int(CommandLine.arguments[6]), parsed > 0 else {
        die("invalid repeat count")
    }
    repeatCount = parsed
} else {
    repeatCount = 1
}
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
guard input.count == count * 192 else { die("input stride is not 192 bytes") }
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else { die("Metal device unavailable") }
let libraryStart = Date()
let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
let librarySeconds = Date().timeIntervalSince(libraryStart)
let functionStart = Date()
let function = library.makeFunction(
    name: "kerrKSCertifiedThinEventProbeV1"
)
let functionSeconds = Date().timeIntervalSince(functionStart)
if !expectKernel {
    let propertyLookupStart = Date()
    let propertyFunction = library.makeFunction(
        name: "kerrKSIntervalPropertyProbeV1"
    )
    let propertyLookupSeconds = Date().timeIntervalSince(
        propertyLookupStart
    )
    if function != nil || propertyFunction != nil {
        die("validation probe kernel unexpectedly present")
    }
    let payload: [String: Any] = [
        "device": device.name,
        "kernelAbsent": true,
        "propertyKernelAbsent": true,
        "rowCount": count,
        "repeatCount": repeatCount,
        "libraryLoadSeconds": librarySeconds,
        "eventFunctionLookupSeconds": functionSeconds,
        "propertyFunctionLookupSeconds": propertyLookupSeconds
    ]
    let summary = try JSONSerialization.data(
        withJSONObject: payload, options: [.sortedKeys]
    )
    FileHandle.standardOutput.write(summary)
    FileHandle.standardOutput.write(Data("\n".utf8))
    exit(0)
}
guard let function else { die("kerrKSCertifiedThinEventProbeV1 is absent") }
let pipelineStart = Date()
let pipeline = try device.makeComputePipelineState(function: function)
let pipelineSeconds = Date().timeIntervalSince(pipelineStart)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: bytes, length: bytes.count,
          options: .storageModeShared) else {
    die("Metal input buffer allocation failed")
}
var outputPayload = Data()
var dispatchSecondsPerRepeat: [Double] = []
var dispatchSeconds = 0.0
for _ in 0..<repeatCount {
    guard let outputBuffer = device.makeBuffer(
              length: count * 368, options: .storageModeShared),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else {
        die("Metal output buffer or command allocation failed")
    }
    memset(outputBuffer.contents(), 0, count * 368)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(inputBuffer, offset: 0, index: 0)
    encoder.setBuffer(outputBuffer, offset: 0, index: 1)
    var rowCount = UInt32(count)
    encoder.setBytes(
        &rowCount, length: MemoryLayout<UInt32>.stride, index: 2
    )
    let width = min(count, pipeline.maxTotalThreadsPerThreadgroup)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(
            width: width, height: 1, depth: 1
        )
    )
    encoder.endEncoding()
    let dispatchStart = Date()
    command.commit()
    command.waitUntilCompleted()
    let elapsed = Date().timeIntervalSince(dispatchStart)
    dispatchSeconds += elapsed
    dispatchSecondsPerRepeat.append(elapsed)
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    outputPayload.append(
        Data(bytes: outputBuffer.contents(), count: count * 368)
    )
}
try outputPayload.write(
    to: URL(fileURLWithPath: CommandLine.arguments[3])
)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rowCount": count,
    "repeatCount": repeatCount,
    "inputStrideBytes": 192,
    "outputStrideBytes": 368,
    "outputByteCount": outputPayload.count,
    "libraryLoadSeconds": librarySeconds,
    "functionLookupSeconds": functionSeconds,
    "pipelineCreationSeconds": pipelineSeconds,
    "dispatchCompletionSeconds": dispatchSeconds,
    "dispatchCompletionSecondsPerRepeat": dispatchSecondsPerRepeat,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''

PROPERTY_SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 5 ||
      CommandLine.arguments.count == 6 else {
    die("usage: property-runner METALLIB INPUT OUTPUT COUNT [REPEAT_COUNT]")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else {
    die("invalid row count")
}
let repeatCount: Int
if CommandLine.arguments.count == 6 {
    guard let parsed = Int(CommandLine.arguments[5]), parsed > 0 else {
        die("invalid repeat count")
    }
    repeatCount = parsed
} else {
    repeatCount = 1
}
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
guard input.count == count * 128 else {
    die("property input stride is not 128 bytes")
}
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let libraryStart = Date()
let library = try device.makeLibrary(
    URL: URL(fileURLWithPath: CommandLine.arguments[1])
)
let librarySeconds = Date().timeIntervalSince(libraryStart)
let functionStart = Date()
guard let function = library.makeFunction(
    name: "kerrKSIntervalPropertyProbeV1"
) else {
    die("kerrKSIntervalPropertyProbeV1 is absent")
}
let functionSeconds = Date().timeIntervalSince(functionStart)
let pipelineStart = Date()
let pipeline = try device.makeComputePipelineState(function: function)
let pipelineSeconds = Date().timeIntervalSince(pipelineStart)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: bytes, length: bytes.count,
          options: .storageModeShared) else {
    die("Metal input buffer allocation failed")
}
var outputPayload = Data()
var dispatchSecondsPerRepeat: [Double] = []
var dispatchSeconds = 0.0
for _ in 0..<repeatCount {
    guard let outputBuffer = device.makeBuffer(
              length: count * 64, options: .storageModeShared),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else {
        die("Metal output buffer or command allocation failed")
    }
    memset(outputBuffer.contents(), 0, count * 64)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(inputBuffer, offset: 0, index: 0)
    encoder.setBuffer(outputBuffer, offset: 0, index: 1)
    var rowCount = UInt32(count)
    encoder.setBytes(
        &rowCount, length: MemoryLayout<UInt32>.stride, index: 2
    )
    let width = min(count, pipeline.maxTotalThreadsPerThreadgroup)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(
            width: width, height: 1, depth: 1
        )
    )
    encoder.endEncoding()
    let dispatchStart = Date()
    command.commit()
    command.waitUntilCompleted()
    let elapsed = Date().timeIntervalSince(dispatchStart)
    dispatchSeconds += elapsed
    dispatchSecondsPerRepeat.append(elapsed)
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    outputPayload.append(
        Data(bytes: outputBuffer.contents(), count: count * 64)
    )
}
try outputPayload.write(
    to: URL(fileURLWithPath: CommandLine.arguments[3])
)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rowCount": count,
    "repeatCount": repeatCount,
    "inputStrideBytes": 128,
    "outputStrideBytes": 64,
    "outputByteCount": outputPayload.count,
    "libraryLoadSeconds": librarySeconds,
    "functionLookupSeconds": functionSeconds,
    "pipelineCreationSeconds": pipelineSeconds,
    "dispatchCompletionSeconds": dispatchSeconds,
    "dispatchCompletionSecondsPerRepeat": dispatchSecondsPerRepeat,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(
    withJSONObject: payload, options: [.sortedKeys]
)
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProbeFixture:
    identifier: str
    category: str
    flags: int
    x0: tuple[float, float, float, float]
    p0: tuple[float, float, float, float]
    x1: tuple[float, float, float, float]
    dx0: tuple[float, float, float, float]
    dx1: tuple[float, float, float, float]
    spacetime: tuple[float, float, float, float]
    disk: tuple[float, float, float, float]
    adaptive: tuple[float, float, float, float]
    tolerances: tuple[float, float, float, float]
    budgets: tuple[int, int, int, int]
    exact_result: Mapping[str, Any] | None
    admitted: bool


@dataclass(frozen=True)
class PropertyFixture:
    identifier: str
    operation: int
    x_hermite: tuple[float, float, float, float]
    y_hermite: tuple[float, float, float, float]
    z_hermite: tuple[float, float, float, float]
    parameters: tuple[float, float, float, float]
    coefficient: int
    depth: int
    numerator: int
    ratio: tuple[int, int]
    oracle: Fraction
    expectation: str
    tags: tuple[str, ...]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--repeat", type=int, default=8)
    parser.add_argument(
        "--mutations", choices=("all", "core", "none"), default="all"
    )
    return parser.parse_args()


def f32(value: int | float | Fraction) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def fraction32(value: float) -> Fraction:
    return Fraction.from_float(f32(value))


def random_normal_f32(
    generator: random.Random,
    minimum_exponent: int = -12,
    maximum_exponent: int = 12,
) -> float:
    sign = -1.0 if generator.getrandbits(1) else 1.0
    exponent = generator.randint(minimum_exponent, maximum_exponent)
    return f32(sign * math.ldexp(1.0 + generator.random(), exponent))


def property_polynomial(
    values: Sequence[float],
) -> tuple[Fraction, ...]:
    return exact.radial.hermite_polynomial(
        *(fraction32(value) for value in values)
    )


def property_fixed_polynomial(
    x_values: Sequence[float],
    y_values: Sequence[float],
    z_values: Sequence[float],
    spin: float,
    radius: float,
) -> tuple[Fraction, ...]:
    position = (
        property_polynomial(x_values),
        property_polynomial(y_values),
        property_polynomial(z_values),
    )
    return exact.radial.fixed_r_polynomial(
        position, fraction32(spin), fraction32(radius)
    )


def property_oracle(
    operation: int,
    x_values: Sequence[float],
    y_values: Sequence[float],
    z_values: Sequence[float],
    parameters: Sequence[float],
    coefficient: int,
    depth: int,
    numerator: int,
    ratio: tuple[int, int],
) -> Fraction:
    if operation == 0:
        return fraction32(parameters[2]) + fraction32(parameters[3])
    if operation == 1:
        return fraction32(parameters[2]) * fraction32(parameters[3])
    if operation == 2:
        return (
            Fraction(ratio[0], ratio[1])
            if ratio[1] else Fraction(0)
        )
    x_power = property_polynomial(x_values)
    if operation == 3:
        return x_power[coefficient]
    if operation in (4, 5):
        node = exact.power_to_bernstein(x_power, 3)
        if operation == 5:
            for level in range(depth):
                left, right = exact.split_bernstein(node)
                shift = depth - level - 1
                node = right if ((numerator >> shift) & 1) else left
        return node[coefficient]
    fixed = property_fixed_polynomial(
        x_values, y_values, z_values, parameters[0], parameters[1]
    )
    if operation == 6:
        return (
            fixed[coefficient]
            if coefficient < len(fixed) else Fraction(0)
        )
    if operation == 7:
        derivative = exact.poly_derivative(fixed)
        return (
            derivative[coefficient]
            if coefficient < len(derivative) else Fraction(0)
        )
    point = Fraction(numerator, 1 << depth)
    if operation == 8:
        return exact.poly_eval(x_power, point)
    if operation == 9:
        return exact.poly_eval(fixed, point)
    raise ValidationError(f"unknown property operation: {operation}")


def make_property_fixtures() -> list[PropertyFixture]:
    generator = random.Random(PROPERTY_SEED)
    fixtures: list[PropertyFixture] = []
    rows_per_operation = PROPERTY_ROWS // 10
    depth_choices = (0, 1, 2, 5, 10, 18, 30, 42, 48)
    for operation in range(10):
        for local_index in range(rows_per_operation):
            x_values = tuple(
                random_normal_f32(generator) for _ in range(4)
            )
            y_values = tuple(
                random_normal_f32(generator) for _ in range(4)
            )
            z_values = tuple(
                random_normal_f32(generator) for _ in range(4)
            )
            spin = f32(generator.uniform(-0.998, 0.998))
            radius = f32(generator.uniform(0.5, 8.0))
            operand_a = random_normal_f32(generator)
            operand_b = random_normal_f32(generator)
            parameters = (spin, radius, operand_a, operand_b)
            coefficient = (
                generator.randrange(4)
                if operation <= 5 or operation == 8
                else generator.randrange(7 if operation in (6, 9) else 6)
            )
            depth = generator.choice(depth_choices)
            numerator = generator.getrandbits(depth) if depth else 0
            denominator = generator.randint(1, 100_000)
            ratio = (generator.randint(0, denominator), denominator)
            expectation = "must-succeed"
            tags: list[str] = ["deterministic", f"op-{operation}"]

            # Deterministic, per-operation boundary strata.  These are not a
            # substitute for the analytic bound; they are the actual-device
            # gate for normal-floor, cancellation, and overflow behavior.
            if 10 <= local_index < 50:
                offset = local_index - 10
                tiny = f32(
                    math.ldexp(1.0 + offset * math.ldexp(1.0, -23), -126)
                )
                x_values = (tiny, -tiny, tiny, -tiny)
                y_values = (-tiny, tiny, -tiny, tiny)
                z_values = (tiny, tiny, -tiny, -tiny)
                tags += ["normal-floor-stratum", "flt-min-boundary"]
                if operation == 0:
                    parameters = (spin, radius, tiny, tiny)
                elif operation == 1:
                    multiplier = f32(0.5 if offset & 1 else 1.0)
                    parameters = (spin, radius, tiny, multiplier)
                    if offset & 1:
                        expectation = "must-fail"
                        tags += ["ftz", "subnormal-product", "fail-closed"]
                elif operation == 2:
                    ratio = (offset + 1, 1 << 24)
                elif operation >= 3:
                    expectation = "may-fail-closed"
                    tags += [
                        "ftz", "subnormal-product",
                        "boundary-may-fail-closed",
                    ]
                    if operation in (8, 9):
                        depth, numerator = 1, 1
            elif 50 <= local_index < 90:
                exponent = -60 + ((local_index - 50) * 3) % 121
                scale = f32(math.ldexp(1.0, exponent))
                x_values = (scale, -scale, scale, -scale)
                y_values = (-scale, scale, -scale, scale)
                z_values = (scale, scale, -scale, -scale)
                parameters = (spin, radius, scale, -scale)
                tags += ["cancellation", "power-of-two-cancellation-stratum"]
                if operation >= 6:
                    expectation = "may-fail-closed"
                    tags += ["boundary-may-fail-closed"]
            elif 90 <= local_index < 130:
                offset = local_index - 90
                maximum = f32(3.402823466e38)
                quarter = f32(maximum * 0.25)
                tags += ["near-flt-max-stratum"]
                if operation == 0:
                    parameters = (
                        spin, radius,
                        maximum if offset & 1 else quarter,
                        maximum if offset & 1 else quarter,
                    )
                    if offset & 1:
                        expectation = "must-fail"
                        tags += ["overflow", "fail-closed"]
                elif operation == 1:
                    parameters = (
                        spin, radius, maximum,
                        f32(2.0 if offset & 1 else 0.5),
                    )
                    if offset & 1:
                        expectation = "must-fail"
                        tags += ["overflow", "fail-closed"]
                elif operation == 2:
                    denominator = (
                        (1 << 24) + 1 if offset & 1 else (1 << 24)
                    )
                    ratio = (offset + 1, denominator)
                    if offset & 1:
                        expectation = "must-fail"
                        tags += [
                            "inexact-integer-conversion", "fail-closed"
                        ]
                elif operation == 8:
                    x_values = (maximum, maximum, maximum, maximum)
                    expectation = "may-fail-closed"
                    tags += ["boundary-may-fail-closed"]
                else:
                    x_values = (maximum, maximum, maximum, maximum)
                    y_values = (quarter, -quarter, quarter, -quarter)
                    z_values = (-quarter, quarter, -quarter, quarter)
                    expectation = "must-fail"
                    tags += ["overflow", "fail-closed"]

            if operation == 0 and local_index == 0:
                parameters = (
                    spin, radius, f32(3.402823466e38),
                    f32(3.402823466e38),
                )
                expectation = "must-fail"
                tags += ["overflow", "fail-closed"]
            elif operation == 0 and local_index == 1:
                parameters = (
                    spin, radius, f32(16_777_216.0),
                    f32(-16_777_215.0),
                )
                tags += ["cancellation"]
            elif operation == 0 and local_index == 2:
                parameters = (spin, radius, f32(1.0), f32(-1.0))
                tags += ["exact-cancellation", "exact-zero"]
            elif operation == 0 and local_index == 3:
                parameters = (
                    spin, radius, f32(math.ldexp(1.0, -126)),
                    f32(-math.ldexp(1.0, -126)),
                )
                tags += ["flt-min", "exact-cancellation"]
            elif operation == 1 and local_index == 0:
                parameters = (
                    spin, radius, f32(3.402823466e38), f32(2.0)
                )
                expectation = "must-fail"
                tags += ["overflow", "fail-closed"]
            elif operation == 1 and local_index == 1:
                parameters = (
                    spin, radius, f32(math.ldexp(1.0, -126)), f32(0.5)
                )
                expectation = "must-fail"
                tags += ["ftz", "subnormal-product", "fail-closed"]
            elif operation == 1 and local_index == 2:
                parameters = (
                    spin, radius, f32(math.ldexp(1.0, -126)), f32(1.0)
                )
                tags += ["flt-min", "near-zero"]
            elif operation == 2 and local_index == 0:
                ratio = (0, 0)
                expectation = "must-fail"
                tags += ["zero-denominator", "fail-closed"]
            elif operation == 2 and local_index == 1:
                ratio = (1, (1 << 24) + 1)
                expectation = "must-fail"
                tags += ["inexact-integer-conversion", "fail-closed"]
            elif operation == 2 and local_index == 2:
                ratio = (1, 3)
                tags += [
                    "mutation-no-outward-widen-witness",
                    "nonterminating-binary-ratio",
                ]
            elif operation == 8 and local_index == 0:
                x_values = (1.0, -1.0, 0.0, 0.0)
                depth, numerator = 42, 1 << 41
                tags += ["exact-zero", "midpoint", "depth-42"]
            elif operation == 8 and local_index == 1:
                x_values = (
                    1.0, -1.0, 0.0, f32(math.ldexp(1.0, -20))
                )
                depth, numerator = 42, 1 << 41
                tags += ["near-zero", "midpoint", "cancellation"]
            elif operation == 8 and local_index == 2:
                x_values = (1.0, 0.0, -1.0, -1.0)
                depth, numerator = 48, 1 << 48
                tags += [
                    "exact-zero", "right-endpoint", "depth-48",
                    "direct-fast-s1",
                ]
            elif operation == 8 and local_index == 3:
                x_values = (0.0, 1.0, 1.0, 1.0)
                depth, numerator = 48, 0
                tags += [
                    "exact-zero", "left-endpoint", "depth-48",
                    "direct-fast-s0",
                ]
            elif operation == 8 and local_index == 4:
                x_values = (2.0, 10.0, 8.0, 8.0)
                depth, numerator = 42, (1 << 41) + 12_345
                tags += [
                    "exact-linear-interior", "depth-42",
                    "nontrivial-dyadic",
                ]
            elif operation == 8 and local_index == 5:
                x_values = (
                    2.0, 10.0, 8.0,
                    f32(8.0 + math.ldexp(1.0, -20)),
                )
                depth, numerator = 42, (1 << 41) + 12_345
                tags += [
                    "exact-linear-near-miss",
                    "one-ulp-derivative-near-miss", "depth-42",
                    "nontrivial-dyadic",
                ]
            elif operation == 9 and local_index == 0:
                x_values = (2.0, 0.0, -2.0, -2.0)
                y_values = (0.0, 0.0, 0.0, 0.0)
                z_values = (0.0, 0.0, 0.0, 0.0)
                parameters = (0.0, 1.0, operand_a, operand_b)
                depth, numerator = 42, 1 << 41
                tags += ["exact-zero", "fixed-surface", "midpoint"]
            elif operation == 9 and local_index == 1:
                x_values = (2.0, 0.0, -2.0, -2.0)
                y_values = (0.0, 0.0, 0.0, 0.0)
                z_values = (0.0, 0.0, 0.0, 0.0)
                parameters = (0.5, 1.0, operand_a, operand_b)
                depth, numerator = 42, 1 << 41
                tags += ["nonzero-kerr", "exact-zero-provenance-negative"]

            oracle = property_oracle(
                operation, x_values, y_values, z_values, parameters,
                coefficient, depth, numerator, ratio,
            )
            fixtures.append(PropertyFixture(
                identifier=f"property_{operation}_{local_index:04d}",
                operation=operation,
                x_hermite=tuple(f32(value) for value in x_values),
                y_hermite=tuple(f32(value) for value in y_values),
                z_hermite=tuple(f32(value) for value in z_values),
                parameters=tuple(f32(value) for value in parameters),
                coefficient=coefficient,
                depth=depth,
                numerator=numerator,
                ratio=ratio,
                oracle=oracle,
                expectation=expectation,
                tags=tuple(tags),
            ))
    if len(fixtures) != PROPERTY_ROWS:
        raise ValidationError("property corpus size drift")
    return fixtures


def pack_property_fixture(fixture: PropertyFixture, row_id: int) -> bytes:
    chunks = [
        struct.pack(
            "<4I", PROPERTY_VERSION, PROPERTY_INPUT_BYTES,
            row_id, fixture.operation,
        ),
        struct.pack("<4f", *fixture.x_hermite),
        struct.pack("<4f", *fixture.y_hermite),
        struct.pack("<4f", *fixture.z_hermite),
        struct.pack("<4f", *fixture.parameters),
        struct.pack(
            "<4I", fixture.coefficient, fixture.depth,
            fixture.numerator & 0xFFFFFFFF,
            (fixture.numerator >> 32) & 0xFFFFFFFF,
        ),
        struct.pack("<4I", fixture.ratio[0], fixture.ratio[1], 0, 0),
        struct.pack("<4f", 0.0, 0.0, 0.0, 0.0),
    ]
    payload = b"".join(chunks)
    if len(payload) != PROPERTY_INPUT_BYTES:
        raise ValidationError(f"property input stride drift: {len(payload)}")
    return payload


def write_property_inputs(
    path: Path, fixtures: Sequence[PropertyFixture]
) -> None:
    path.write_bytes(b"".join(
        pack_property_fixture(fixture, index)
        for index, fixture in enumerate(fixtures)
    ))


def decode_property_payload(
    payload: bytes, count: int
) -> list[dict[str, Any]]:
    if len(payload) != count * PROPERTY_OUTPUT_BYTES:
        raise ValidationError("property output byte count mismatch")
    rows: list[dict[str, Any]] = []
    for row_id in range(count):
        chunk = payload[
            row_id * PROPERTY_OUTPUT_BYTES:
            (row_id + 1) * PROPERTY_OUTPUT_BYTES
        ]
        rows.append({
            "header": list(struct.unpack("<4I", chunk[:16])),
            "bounds": list(struct.unpack("<4f", chunk[16:32])),
            "diagnostics": list(struct.unpack("<4f", chunk[32:48])),
            "metadata": list(struct.unpack("<4I", chunk[48:64])),
        })
    return rows


def decode_property_outputs(
    path: Path, count: int
) -> list[dict[str, Any]]:
    return decode_property_payload(path.read_bytes(), count)


def compare_property_rows(
    fixtures: Sequence[PropertyFixture],
    actual: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, bool], dict[str, Any]]:
    failure_samples: list[dict[str, Any]] = []
    total_failures = 0
    success_count = 0
    exact_zero_claims = 0
    false_exact_zero = 0
    required_exact_zero_witnesses = 0
    admitted_exact_zero_witnesses = 0
    negative_exact_zero_controls = 0
    rejected_negative_exact_zero_controls = 0
    direct_fast_witnesses: dict[str, dict[str, Any]] = {}
    exact_linear_witnesses: dict[str, dict[str, Any]] = {}
    per_operation = {str(operation): 0 for operation in range(10)}
    per_operation_pass = {str(operation): 0 for operation in range(10)}
    per_operation_must_succeed = {
        str(operation): 0 for operation in range(10)
    }
    tag_counts: dict[str, int] = {}
    for index, (fixture, gpu) in enumerate(zip(fixtures, actual)):
        row_failures: list[str] = []
        header = [int(value) for value in gpu["header"]]
        if header[:3] != [PROPERTY_MARKER, PROPERTY_VERSION, index]:
            row_failures.append("header")
        status = header[3]
        success = (status & 1) != 0
        exact_zero_claimed = (status & (1 << 1)) != 0
        per_operation[str(fixture.operation)] += 1
        for tag in fixture.tags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
        if fixture.expectation == "must-succeed":
            per_operation_must_succeed[str(fixture.operation)] += 1
        if (
            fixture.expectation == "may-fail-closed" and
            "boundary-may-fail-closed" not in fixture.tags
        ):
            row_failures.append("unscoped-may-fail-closed")
        if fixture.expectation == "must-succeed" and not success:
            row_failures.append("unexpected-fail-closed")
        if fixture.expectation == "must-fail" and success:
            row_failures.append("expected-fail-closed")
        if success:
            success_count += 1
            if any(
                not math.isfinite(float(value))
                for value in gpu["bounds"]
            ):
                row_failures.append("nonfinite-enclosure")
            else:
                bounds = [
                    fraction32(float(value)) for value in gpu["bounds"]
                ]
                lower = bounds[0] + bounds[1]
                upper = bounds[2] + bounds[3]
                if lower > upper:
                    row_failures.append("reversed-enclosure")
                if not (lower <= fixture.oracle <= upper):
                    row_failures.append("exact-fraction-not-contained")
        if (
            "exact-zero" in fixture.tags and
            fixture.operation in (8, 9)
        ):
            required_exact_zero_witnesses += 1
            if exact_zero_claimed:
                admitted_exact_zero_witnesses += 1
        if "exact-zero-provenance-negative" in fixture.tags:
            negative_exact_zero_controls += 1
            if not exact_zero_claimed:
                rejected_negative_exact_zero_controls += 1
        for witness_tag in ("direct-fast-s0", "direct-fast-s1"):
            if witness_tag in fixture.tags:
                direct_fast_witnesses[witness_tag] = {
                    "id": fixture.identifier,
                    "success": success,
                    "exactZeroClaimed": exact_zero_claimed,
                    "oracleZero": fixture.oracle == 0,
                }
        for witness_tag in (
            "exact-linear-interior", "exact-linear-near-miss",
        ):
            if witness_tag in fixture.tags:
                exact_linear_witnesses[witness_tag] = {
                    "id": fixture.identifier,
                    "success": success,
                    "shortcutProven": (status & (1 << 4)) != 0,
                    "oracle": str(fixture.oracle),
                    "bounds": list(gpu["bounds"]),
                }
        if exact_zero_claimed:
            exact_zero_claims += 1
            if fixture.oracle != 0:
                false_exact_zero += 1
                row_failures.append("false-exact-zero-provenance")
        if (status & (1 << 2)) != 0 and fixture.oracle != 0:
            row_failures.append("false-exact-interval-zero")
        if row_failures:
            total_failures += 1
            if len(failure_samples) < 100:
                failure_samples.append({
                    "id": fixture.identifier,
                    "operation": fixture.operation,
                    "expectation": fixture.expectation,
                    "tags": list(fixture.tags),
                    "oracle": str(fixture.oracle),
                    "status": status,
                    "bounds": gpu["bounds"],
                    "failures": row_failures,
                })
        else:
            per_operation_pass[str(fixture.operation)] += 1
    checks = {
        "propertyCorpusAtLeast10000": len(fixtures) >= 10_000,
        "propertyRowCountExact": len(fixtures) == len(actual),
        "propertyAllRowsPass": total_failures == 0,
        "propertyEveryOperationCovered": all(
            count >= 1000 for count in per_operation.values()
        ),
        "propertyNormalMustSucceedCorpus": all(
            count >= 1000
            for count in per_operation_must_succeed.values()
        ),
        "propertyNormalFloorStratified": (
            tag_counts.get("normal-floor-stratum", 0) >= 400
        ),
        "propertyCancellationCovered": (
            tag_counts.get("cancellation", 0) >= 400
        ),
        "propertyNearFLTMaxStratified": (
            tag_counts.get("near-flt-max-stratum", 0) >= 400
        ),
        "propertyFTZCovered": tag_counts.get("ftz", 0) >= 100,
        "propertyOverflowCovered": tag_counts.get("overflow", 0) >= 100,
        "propertyExactZeroImplication": false_exact_zero == 0,
        "propertyExactZeroPositiveWitnesses": (
            required_exact_zero_witnesses >= 3 and
            admitted_exact_zero_witnesses ==
                required_exact_zero_witnesses
        ),
        "propertyExactZeroNegativeControls": (
            negative_exact_zero_controls >= 1 and
            rejected_negative_exact_zero_controls ==
                negative_exact_zero_controls
        ),
        "propertyDirectFastEndpointWitnesses": all(
            tag in direct_fast_witnesses and
            direct_fast_witnesses[tag]["success"] and
            direct_fast_witnesses[tag]["exactZeroClaimed"] and
            direct_fast_witnesses[tag]["oracleZero"]
            for tag in ("direct-fast-s0", "direct-fast-s1")
        ),
        "propertyExactLinearInteriorWitness": (
            "exact-linear-interior" in exact_linear_witnesses and
            exact_linear_witnesses[
                "exact-linear-interior"
            ]["success"] and
            exact_linear_witnesses[
                "exact-linear-interior"
            ]["shortcutProven"]
        ),
        "propertyExactLinearNearMissControl": (
            "exact-linear-near-miss" in exact_linear_witnesses and
            exact_linear_witnesses[
                "exact-linear-near-miss"
            ]["success"] and
            not exact_linear_witnesses[
                "exact-linear-near-miss"
            ]["shortcutProven"]
        ),
    }
    summary = {
        "rowCount": len(fixtures),
        "successCount": success_count,
        "failClosedCount": len(fixtures) - success_count,
        "exactZeroProvenanceClaims": exact_zero_claims,
        "falseExactZeroClaims": false_exact_zero,
        "requiredExactZeroWitnesses": required_exact_zero_witnesses,
        "admittedExactZeroWitnesses": admitted_exact_zero_witnesses,
        "negativeExactZeroControls": negative_exact_zero_controls,
        "rejectedNegativeExactZeroControls": (
            rejected_negative_exact_zero_controls
        ),
        "directFastEndpointWitnesses": direct_fast_witnesses,
        "exactLinearWitnesses": exact_linear_witnesses,
        "perOperation": per_operation,
        "perOperationPassed": per_operation_pass,
        "perOperationMustSucceed": per_operation_must_succeed,
        "tagCounts": tag_counts,
        "failureCount": total_failures,
        "failureSamples": failure_samples,
    }
    return checks, summary


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(
            json.dumps(
                value, indent=2, sort_keys=True, allow_nan=False
            ) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def run(
    command: Sequence[str],
    *,
    log: Path,
    environment: Mapping[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    effective_environment = os.environ.copy()
    xcode = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode.is_dir():
        effective_environment["DEVELOPER_DIR"] = str(xcode)
    if environment is not None:
        effective_environment.update(environment)
    completed = subprocess.run(
        list(command), cwd=ROOT, env=effective_environment,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        check=False,
    )
    log.write_text(completed.stdout, encoding="utf-8")
    if check and completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stdout}"
        )
    return completed


def round_exact_fixture(fixture: exact.ThinFixture) -> exact.ThinFixture:
    qf = lambda value: Fraction.from_float(f32(value))
    return replace(
        fixture,
        position0=tuple(qf(value) for value in fixture.position0),
        position1=tuple(qf(value) for value in fixture.position1),
        derivative0=tuple(qf(value) for value in fixture.derivative0),
        derivative1=tuple(qf(value) for value in fixture.derivative1),
        spin=qf(fixture.spin),
        horizon_radius=qf(fixture.horizon_radius),
        escape_radius=qf(fixture.escape_radius),
        disk_inner=qf(fixture.disk_inner),
        disk_outer=qf(fixture.disk_outer),
    )


def geometry_flags(fixture: exact.ThinFixture) -> int:
    flags = FLAG_VALID | FLAG_EXPLICIT
    if fixture.enable_horizon:
        flags |= FLAG_HORIZON
    if fixture.enable_escape:
        flags |= FLAG_ESCAPE
    if fixture.enable_disk:
        flags |= FLAG_DISK
    return flags


def make_geometry_fixtures() -> list[ProbeFixture]:
    admitted_ids = {
        "disk_three_roots",
        "first_disk_root_off_support",
        "disk_before_horizon",
        "horizon_before_disk",
        "escape_before_disk",
        "signed_oblate_positive",
        "signed_oblate_negative",
        "disk_root_outside_annulus",
        "right_endpoint_disk",
    }
    fixtures: list[ProbeFixture] = []
    for source in exact.make_fixtures():
        rounded = round_exact_fixture(source)
        oracle = exact.certify_fixture(rounded)
        fixtures.append(ProbeFixture(
            identifier=rounded.identifier,
            category="geometry",
            flags=geometry_flags(rounded),
            x0=(0.0, *(f32(value) for value in rounded.position0)),
            p0=(0.0, 0.0, 0.0, 0.0),
            x1=(0.0, *(f32(value) for value in rounded.position1)),
            dx0=(0.0, *(f32(value) for value in rounded.derivative0)),
            dx1=(0.0, *(f32(value) for value in rounded.derivative1)),
            spacetime=(
                f32(rounded.spin), 1.0,
                f32(rounded.horizon_radius),
                f32(rounded.escape_radius),
            ),
            disk=(
                f32(rounded.disk_inner), f32(rounded.disk_outer), 0.0, 0.0
            ),
            adaptive=(0.01, 1.0e-5, 1.0e-5, 1.0e-5),
            tolerances=(1.5e-3, 2.0e-3, 2.0e-5, 0.0),
            budgets=(42, 48, 60000, 32),
            exact_result=oracle,
            admitted=rounded.identifier in admitted_ids,
        ))
    return fixtures


def null_state(
    radius: float,
    theta: float,
    phi: float,
    spin: float,
    direction: Sequence[float],
) -> tuple[float, ...]:
    x, y, z = ksref.spheroidal_to_cartesian(
        radius, theta, phi, spin
    )
    geometry = ksref.ks_geometry(x, y, z, spin)
    spatial = ksref.normalize3(direction)
    p_t = ksref.analytic_null_pt(
        geometry.factor, geometry.l_cov[1:4], spatial, -1
    )
    return (0.0, x, y, z, p_t, *spatial)


def make_physical_fixtures() -> list[ProbeFixture]:
    fixtures: list[ProbeFixture] = []
    for index, spin in enumerate((0.0, 0.5, -0.5)):
        radius = 5.0
        theta = math.pi / 2.0 - 8.0e-4
        phi = 0.23 + 0.11 * index
        x, y, z = ksref.spheroidal_to_cartesian(
            radius, theta, phi, spin
        )
        state = null_state(
            radius, theta, phi, spin, (0.0, 0.0, -1.0)
        )
        r_plus = 1.0 + math.sqrt(1.0 - spin * spin)
        fixtures.append(ProbeFixture(
            identifier=f"physical_disk_a{spin:+.1f}",
            category="physical",
            flags=(
                FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE |
                FLAG_DISK | FLAG_DIRECT
            ),
            x0=tuple(f32(value) for value in state[:4]),
            p0=tuple(f32(value) for value in state[4:]),
            x1=(0.0, 0.0, 0.0, 0.0),
            dx0=(0.0, 0.0, 0.0, 0.0),
            dx1=(0.0, 0.0, 0.0, 0.0),
            spacetime=(f32(spin), 1.0, f32(r_plus), 9.0),
            disk=(4.0, 6.0, 0.0, 0.0),
            adaptive=(0.012, 2.0e-6, 2.0e-6, 2.0e-5),
            tolerances=(1.5e-3, 2.0e-3, 8.0e-5, 0.0),
            budgets=(42, 48, 60000, 32),
            exact_result=None,
            admitted=True,
        ))
    return fixtures


def make_production_radial_fixtures() -> list[ProbeFixture]:
    """Rows for the exact fast/fallback pair called by the primary candidate.

    These are explicit binary32 Hermite segments.  Simple monotone rows use
    the exact-rational all-root oracle for the represented float bit patterns.
    Non-monotone and initial-surface controls deliberately expect the narrower
    production policy to fail closed even when the general all-root oracle
    could resolve them.
    """

    rows: list[ProbeFixture] = []

    def append_row(
        identifier: str,
        *,
        x0: float,
        x1: float,
        dx0: float,
        dx1: float,
        spin: float = 0.0,
        horizon: float = 2.0,
        escape: float = 10.0,
        branch: str,
        admitted: bool,
        expected_override: tuple[str, str | None] | None = None,
    ) -> None:
        q = lambda value: Fraction.from_float(f32(value))
        rounded = exact.ThinFixture(
            identifier=identifier,
            position0=(q(x0), Fraction(0), Fraction(0)),
            position1=(q(x1), Fraction(0), Fraction(0)),
            derivative0=(q(dx0), Fraction(0), Fraction(0)),
            derivative1=(q(dx1), Fraction(0), Fraction(0)),
            spin=q(spin),
            horizon_radius=q(horizon),
            escape_radius=q(escape),
            disk_inner=Fraction(1),
            disk_outer=Fraction(2),
            enable_horizon=True,
            enable_escape=True,
            enable_disk=False,
            expected_status=exact.NONE,
            expected_kind=None,
        )
        oracle = exact.certify_fixture(rounded)
        if expected_override is not None:
            oracle = {
                "status": expected_override[0],
                "kind": expected_override[1],
                "reason": "production-policy-fail-closed",
                "candidates": [],
                "diskRootCount": 0,
            }
        oracle["_productionBranch"] = branch
        rows.append(ProbeFixture(
            identifier=identifier,
            category="production-radial",
            flags=(
                FLAG_VALID | FLAG_EXPLICIT | FLAG_HORIZON |
                FLAG_ESCAPE | FLAG_PRODUCTION_RADIAL
            ),
            x0=(0.0, f32(x0), 0.0, 0.0),
            p0=(0.0, 0.0, 0.0, 0.0),
            x1=(0.0, f32(x1), 0.0, 0.0),
            dx0=(0.0, f32(dx0), 0.0, 0.0),
            dx1=(0.0, f32(dx1), 0.0, 0.0),
            spacetime=(
                f32(spin), 1.0, f32(horizon), f32(escape)
            ),
            disk=(1.0, 2.0, 0.0, 0.0),
            adaptive=(0.01, 1.0e-5, 1.0e-5, 1.0e-5),
            tolerances=(1.5e-3, 2.0e-3, 2.0e-5, 0.0),
            budgets=(42, 48, 60000, 32),
            exact_result=oracle,
            admitted=admitted,
        ))

    append_row(
        "production_radial_fast_root_free",
        x0=5.0, x1=5.25, dx0=0.25, dx1=0.25,
        branch="fast", admitted=True,
    )
    append_row(
        "production_radial_horizon_linear",
        x0=2.3, x1=1.8, dx0=-0.5, dx1=-0.5,
        branch="fallback", admitted=True,
    )
    append_row(
        "production_radial_escape_linear",
        x0=9.7, x1=10.2, dx0=0.5, dx1=0.5,
        branch="fallback", admitted=True,
    )
    append_row(
        "production_radial_horizon_right_endpoint",
        x0=2.25, x1=2.0, dx0=-0.25, dx1=-0.25,
        branch="fallback", admitted=False,
        # The lightweight renderer path deliberately has no exact-zero
        # provenance for an interval evaluation that merely overlaps zero at
        # the represented right endpoint.  The full validation certificate
        # retains its separate exact-endpoint ownership witnesses; production
        # must fail closed here instead of promoting a rounded zero to proof.
        expected_override=(exact.AMBIGUOUS, None),
    )
    append_row(
        "production_radial_hidden_double_horizon",
        x0=2.5, x1=2.5, dx0=-4.0, dx1=4.0,
        branch="fallback", admitted=False,
        expected_override=(exact.AMBIGUOUS, None),
    )
    append_row(
        "production_radial_tangent_horizon",
        x0=2.5, x1=2.5, dx0=-2.0, dx1=2.0,
        branch="fallback", admitted=False,
        expected_override=(exact.AMBIGUOUS, None),
    )
    append_row(
        "production_radial_initial_horizon_surface",
        x0=2.0, x1=1.8, dx0=-0.2, dx1=-0.2,
        branch="fallback", admitted=False,
        expected_override=(exact.AMBIGUOUS, None),
    )
    for spin in (-0.998, 0.998):
        horizon = 1.0 + math.sqrt(1.0 - spin * spin)
        horizon_x = math.sqrt(horizon * horizon + spin * spin)
        append_row(
            f"production_radial_signed_horizon_a{spin:+.3f}",
            x0=horizon_x + 0.2,
            x1=horizon_x - 0.2,
            dx0=-0.4,
            dx1=-0.4,
            spin=spin,
            horizon=horizon,
            escape=20.0,
            branch="fallback",
            admitted=True,
        )

    def state_radius(state: Sequence[float], spin: float) -> float:
        return ksref.ks_geometry(
            state[1], state[2], state[3], spin
        ).r

    def outward_state(spin: float, index: int) -> tuple[float, ...]:
        radius0 = max(
            4.8, 1.0 + math.sqrt(1.0 - spin * spin) + 2.0
        )
        x, y, z = ksref.spheroidal_to_cartesian(
            radius0, 0.91, 0.37 + 0.11 * index, spin
        )
        geometry = ksref.ks_geometry(x, y, z, spin)
        radial = geometry.l_cov[1:4]
        tangent = ksref.perpendicular_unit(radial, index)
        spatial = ksref.normalize3(
            ksref.add3(radial, ksref.scale3(0.08, tangent))
        )
        p_t = ksref.analytic_null_pt(
            geometry.factor, radial, spatial, -1
        )
        return (0.0, x, y, z, p_t, *spatial)

    def crossing_parent(
        state: tuple[float, ...],
        spin: float,
        surface: float,
        step: float,
        *,
        inward: bool,
    ) -> tuple[float, ...]:
        current = state
        for _ in range(10_000):
            following = ksref.dp5_step(current, step, spin)
            current_residual = state_radius(current, spin) - surface
            following_residual = state_radius(following, spin) - surface
            crossed = (
                current_residual > 0.0 and following_residual <= 0.0
                if inward else
                current_residual < 0.0 and following_residual >= 0.0
            )
            if crossed:
                return current
            current = following
        raise ValidationError("failed to construct radial event parent")

    for index, spin in enumerate((-0.998, 0.0, 0.998)):
        horizon = 1.0 + math.sqrt(1.0 - spin * spin)
        step = 0.002
        capture_parent = crossing_parent(
            ksref.horizon_event_fixture(spin),
            spin, horizon, step, inward=True,
        )
        rows.append(ProbeFixture(
            identifier=f"production_radial_direct_horizon_a{spin:+.3f}",
            category="production-radial-physical",
            flags=(
                FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE |
                FLAG_DIRECT | FLAG_PRODUCTION_RADIAL
            ),
            x0=tuple(f32(value) for value in capture_parent[:4]),
            p0=tuple(f32(value) for value in capture_parent[4:]),
            x1=(0.0, 0.0, 0.0, 0.0),
            dx0=(0.0, 0.0, 0.0, 0.0),
            dx1=(0.0, 0.0, 0.0, 0.0),
            spacetime=(f32(spin), 1.0, f32(horizon), 20.0),
            disk=(1.0, 2.0, 0.0, 0.0),
            adaptive=(step, 2.0e-6, 2.0e-6, 2.0e-5),
            tolerances=(2.0e-4, 2.0e-4, 2.0e-5, 0.0),
            budgets=(42, 48, 60000, 32),
            exact_result={
                "status": exact.EVENT,
                "kind": exact.HORIZON,
                "_productionBranch": "fallback",
            },
            admitted=True,
        ))

        escaping = outward_state(spin, index)
        escape_radius = state_radius(escaping, spin) + 0.5
        escape_parent = crossing_parent(
            escaping, spin, escape_radius, step, inward=False,
        )
        rows.append(ProbeFixture(
            identifier=f"production_radial_direct_escape_a{spin:+.3f}",
            category="production-radial-physical",
            flags=(
                FLAG_VALID | FLAG_HORIZON | FLAG_ESCAPE |
                FLAG_DIRECT | FLAG_PRODUCTION_RADIAL
            ),
            x0=tuple(f32(value) for value in escape_parent[:4]),
            p0=tuple(f32(value) for value in escape_parent[4:]),
            x1=(0.0, 0.0, 0.0, 0.0),
            dx0=(0.0, 0.0, 0.0, 0.0),
            dx1=(0.0, 0.0, 0.0, 0.0),
            spacetime=(
                f32(spin), 1.0, f32(horizon),
                f32(escape_radius),
            ),
            disk=(1.0, 2.0, 0.0, 0.0),
            adaptive=(step, 2.0e-6, 2.0e-6, 2.0e-5),
            tolerances=(2.0e-4, 2.0e-4, 2.0e-5, 0.0),
            budgets=(42, 48, 60000, 32),
            exact_result={
                "status": exact.EVENT,
                "kind": exact.ESCAPE,
                "_productionBranch": "fallback",
            },
            admitted=True,
        ))
    return rows


def make_control_fixtures(
    geometry: Sequence[ProbeFixture],
    physical: Sequence[ProbeFixture],
) -> list[ProbeFixture]:
    base = next(
        fixture for fixture in geometry
        if fixture.identifier == "disk_three_roots"
    )
    tangent_base = next(
        fixture for fixture in geometry
        if fixture.identifier == "disk_tangent"
    )
    physical_base = physical[0]
    smallest_subnormal = f32(math.ldexp(1.0, -149))
    off_null_p = list(physical_base.p0)
    off_null_p[0] = f32(off_null_p[0] * 1.02)

    def expected(
        status: str,
        reason: str,
        *,
        kind: str | None = None,
        reason_mask: int | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "_controlExpected": True,
            "status": status,
            "kind": kind,
            "reason": reason,
        }
        if reason_mask is not None:
            result["reasonMask"] = reason_mask
        return result

    return [
        replace(
            tangent_base,
            identifier="control_disk_tangent_only",
            category="control",
            flags=FLAG_VALID | FLAG_EXPLICIT | FLAG_DISK,
            budgets=(42, 47, 60000, 48),
            admitted=False,
        ),
        replace(
            base,
            identifier="control_nonfinite_input",
            category="control",
            x0=(base.x0[0], math.nan, base.x0[2], base.x0[3]),
            exact_result=expected(exact.INVALID, "nonfinite-input"),
            admitted=False,
        ),
        replace(
            base,
            identifier="control_ftz_subnormal",
            category="control",
            x0=(base.x0[0], base.x0[1], base.x0[2],
                smallest_subnormal),
            x1=(base.x1[0], base.x1[1], base.x1[2],
                -smallest_subnormal),
            dx0=(0.0, 0.0, 0.0, 0.0),
            dx1=(0.0, 0.0, 0.0, 0.0),
            exact_result=expected(exact.INVALID, "ftz-fails-closed"),
            admitted=False,
        ),
        replace(
            base,
            identifier="control_invalid_maximum_depth",
            category="control",
            budgets=(42, 49, 60000, 32),
            exact_result=expected(exact.INVALID, "maximum-depth-bound"),
            admitted=False,
        ),
        replace(
            base,
            identifier="control_node_budget_exhaustion",
            category="control",
            budgets=(42, 48, 1, 32),
            exact_result=expected(exact.AMBIGUOUS, "node-budget"),
            admitted=False,
        ),
        replace(
            base,
            identifier="control_stack_budget_exhaustion",
            category="control",
            budgets=(42, 48, 60000, 1),
            exact_result=expected(exact.AMBIGUOUS, "stack-budget"),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_parent_error_gate",
            category="control",
            flags=physical_base.flags & ~FLAG_DIRECT,
            adaptive=(1.0, 1.0e-12, 1.0e-12, 1.0e-12),
            exact_result=expected(
                exact.INVALID, "parent-error-gate",
                reason_mask=1 << 20,
            ),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_parent_h_gate",
            category="control",
            flags=physical_base.flags & ~FLAG_DIRECT,
            p0=tuple(off_null_p),
            exact_result=expected(
                exact.INVALID, "parent-homogeneous-null-gate",
                reason_mask=1 << 21,
            ),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_fraction_error_gate_probe",
            category="control",
            flags=FLAG_VALID | FLAG_FRACTION_ERROR_PROBE,
            adaptive=(1.0, 1.0e-12, 1.0e-12, 1.0e-12),
            exact_result=expected(
                exact.INVALID, "fraction-error-gate-probe",
                reason_mask=1 << 16,
            ),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_fraction_h_gate_probe",
            category="control",
            flags=FLAG_VALID | FLAG_FRACTION_H_PROBE,
            p0=tuple(off_null_p),
            exact_result=expected(
                exact.INVALID, "fraction-h-gate-probe",
                reason_mask=1 << 17,
            ),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_killing_gate_probe",
            category="control",
            flags=FLAG_VALID | FLAG_KILLING_PROBE,
            x1=(0.01, 0.0, 0.0, 0.0),
            exact_result=expected(
                exact.INVALID, "fraction-killing-gate-probe",
                reason_mask=1 << 18,
            ),
            admitted=False,
        ),
        replace(
            physical_base,
            identifier="control_fractional_residual_gate",
            category="control",
            tolerances=(
                physical_base.tolerances[0],
                physical_base.tolerances[1],
                1.0e-12, 0.0,
            ),
            exact_result=expected(
                exact.AMBIGUOUS, "fractional-residual-gate",
                kind=exact.DISK, reason_mask=1 << 12,
            ),
            admitted=False,
        ),
    ]


def pack_fixture(fixture: ProbeFixture, row_id: int) -> bytes:
    chunks = [
        struct.pack("<4I", VERSION, INPUT_BYTES, row_id, fixture.flags),
        struct.pack("<4f", *fixture.x0),
        struct.pack("<4f", *fixture.p0),
        struct.pack("<4f", *fixture.x1),
        struct.pack("<4f", *fixture.dx0),
        struct.pack("<4f", *fixture.dx1),
        struct.pack("<4f", *fixture.spacetime),
        struct.pack("<4f", *fixture.disk),
        struct.pack("<4f", *fixture.adaptive),
        struct.pack("<4f", *fixture.tolerances),
        struct.pack("<4I", *fixture.budgets),
        struct.pack("<4f", 0.0, 0.0, 0.0, 0.0),
    ]
    payload = b"".join(chunks)
    if len(payload) != INPUT_BYTES:
        raise ValidationError(f"input stride drift: {len(payload)}")
    return payload


def write_inputs(path: Path, fixtures: Sequence[ProbeFixture]) -> None:
    path.write_bytes(b"".join(
        pack_fixture(fixture, index)
        for index, fixture in enumerate(fixtures)
    ))


def unpack_bracket(
    numerators: Sequence[int], depth: int
) -> dict[str, Any]:
    lo = int(numerators[0]) | (int(numerators[1]) << 32)
    hi = int(numerators[2]) | (int(numerators[3]) << 32)
    return {
        "loNumerator": lo,
        "hiNumerator": hi,
        "depth": int(depth),
        "lo": lo / float(1 << depth) if depth <= 63 else math.nan,
        "hi": hi / float(1 << depth) if depth <= 63 else math.nan,
    }


def decode_output_payload(
    payload: bytes, count: int
) -> list[dict[str, Any]]:
    if len(payload) != count * OUTPUT_BYTES:
        raise ValidationError("output byte count mismatch")
    rows: list[dict[str, Any]] = []
    for row_id in range(count):
        chunk = payload[
            row_id * OUTPUT_BYTES:(row_id + 1) * OUTPUT_BYTES
        ]
        uints = struct.unpack("<40I", chunk[:160])
        floats = struct.unpack("<52f", chunk[160:])
        header = uints[0:4]
        result = uints[4:8]
        counts = uints[8:12]
        depths = uints[12:16]
        numerator_blocks = [
            uints[offset:offset + 4]
            for offset in range(16, 40, 4)
        ]
        float_blocks = [
            floats[offset:offset + 4]
            for offset in range(0, 52, 4)
        ]
        rows.append({
            "header": list(header),
            "status": int(result[0]),
            "eventKind": int(result[1]),
            "candidateMask": int(result[2]),
            "reasonMask": int(result[3]),
            "proofCounts": list(counts),
            "depths": list(depths),
            "horizonDyadic": unpack_bracket(numerator_blocks[0], depths[0]),
            "escapeDyadic": unpack_bracket(numerator_blocks[1], depths[1]),
            "selectedDyadic": unpack_bracket(numerator_blocks[2], depths[2]),
            "horizonBracket": list(float_blocks[0]),
            "escapeBracket": list(float_blocks[1]),
            "selectedBracket": list(float_blocks[2]),
            "diskBrackets": [list(float_blocks[3 + index])
                             for index in range(3)],
            "diskDyadics": [
                unpack_bracket(
                    numerator_blocks[3 + index],
                    max(0, int(round(float_blocks[3 + index][3]))),
                )
                for index in range(3)
            ],
            "floatEnclosure": list(float_blocks[6]),
            "eventX": list(float_blocks[7]),
            "eventP": list(float_blocks[8]),
            "errors": list(float_blocks[9]),
            "killing": list(float_blocks[10]),
            "initial": list(float_blocks[11]),
            "reserved": list(float_blocks[12]),
        })
    return rows


def decode_outputs(path: Path, count: int) -> list[dict[str, Any]]:
    return decode_output_payload(path.read_bytes(), count)


def compile_runner(out: Path) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "kerr_ks_thin_event_runner.swift"
    binary = out / "kerr_ks_thin_event_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    arm64 = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
        text=True, capture_output=True, check=False,
    ).stdout.strip()
    architecture = (
        "arm64"
        if arm64 == "1" or platform.machine() == "arm64"
        else "x86_64"
    )
    prefix, environment = swift_compile_prefix()
    module_cache = out / "swift-module-cache"
    module_cache.mkdir(parents=True, exist_ok=True)
    environment["CLANG_MODULE_CACHE_PATH"] = str(module_cache)
    command = prefix + [
        "-O", "-target", f"{architecture}-apple-macosx14.0",
        "-module-cache-path", str(module_cache),
        str(source), "-framework", "Foundation", "-framework", "Metal",
        "-o", str(binary),
    ]
    run(
        command, log=out / "swift_compile.log",
        environment=environment,
    )
    file_description = run(
        ["/usr/bin/file", str(binary)], log=out / "runner_file.log"
    ).stdout.strip()
    architectures = run(
        ["/usr/bin/lipo", "-archs", str(binary)],
        log=out / "runner_lipo.log",
    ).stdout.strip().split()
    return binary, command, {
        "source": str(source),
        "sourceSHA256": sha256_file(source),
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "hardwareArm64Capability": arm64,
        "targetArchitecture": architecture,
        "fileDescription": file_description,
        "lipoArchitectures": architectures,
    }


def compile_property_runner(
    out: Path,
) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "kerr_ks_interval_property_runner.swift"
    binary = out / "kerr_ks_interval_property_runner"
    source.write_text(PROPERTY_SWIFT_RUNNER, encoding="utf-8")
    arm64 = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
        text=True, capture_output=True, check=False,
    ).stdout.strip()
    architecture = (
        "arm64"
        if arm64 == "1" or platform.machine() == "arm64"
        else "x86_64"
    )
    prefix, environment = swift_compile_prefix()
    module_cache = out / "swift-property-module-cache"
    module_cache.mkdir(parents=True, exist_ok=True)
    environment["CLANG_MODULE_CACHE_PATH"] = str(module_cache)
    command = prefix + [
        "-O", "-target", f"{architecture}-apple-macosx14.0",
        "-module-cache-path", str(module_cache),
        str(source), "-framework", "Foundation", "-framework", "Metal",
        "-o", str(binary),
    ]
    run(
        command, log=out / "swift_property_compile.log",
        environment=environment,
    )
    file_description = run(
        ["/usr/bin/file", str(binary)],
        log=out / "property_runner_file.log",
    ).stdout.strip()
    architectures = run(
        ["/usr/bin/lipo", "-archs", str(binary)],
        log=out / "property_runner_lipo.log",
    ).stdout.strip().split()
    return binary, command, {
        "source": str(source),
        "sourceSHA256": sha256_file(source),
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "hardwareArm64Capability": arm64,
        "targetArchitecture": architecture,
        "fileDescription": file_description,
        "lipoArchitectures": architectures,
    }


def compile_metallib(
    out: Path,
    label: str,
    mutation: str | None = None,
    *,
    enabled: bool = True,
) -> tuple[Path, list[str], list[str]]:
    air = out / f"thin_event_{label}.air"
    library = out / f"thin_event_{label}.metallib"
    command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math",
    ]
    if enabled:
        command.append(f"-D{ENABLE_MACRO}=1")
    if mutation is not None:
        command.append(f"-D{MUTATIONS[mutation]}=1")
    command += [
        "-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL),
        "-o", str(air),
    ]
    run(command, log=out / f"metal_{label}.log")
    link = [
        "xcrun", "-sdk", "macosx", "metallib",
        str(air), "-o", str(library),
    ]
    run(link, log=out / f"metallib_{label}.log")
    return library, command, link


def dispatch(
    runner: Path,
    library: Path,
    inputs: Path,
    output: Path,
    count: int,
    log: Path,
    *,
    expect_kernel: bool = True,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    command = [
        str(runner), str(library), str(inputs), str(output), str(count),
        "1" if expect_kernel else "0",
    ]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    if not expect_kernel:
        return [], command, summary
    return decode_outputs(output, count), command, summary


def dispatch_repeated(
    runner: Path,
    library: Path,
    inputs: Path,
    output: Path,
    count: int,
    repeats: int,
    log: Path,
) -> tuple[list[list[dict[str, Any]]], list[str], dict[str, Any]]:
    if repeats <= 0:
        raise ValidationError("event repeat count must be positive")
    command = [
        str(runner), str(library), str(inputs), str(output), str(count),
        "1", str(repeats),
    ]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    payload = output.read_bytes()
    batch_bytes = count * OUTPUT_BYTES
    if len(payload) != repeats * batch_bytes:
        raise ValidationError("repeated event output byte count mismatch")
    batches = [
        decode_output_payload(
            payload[index * batch_bytes:(index + 1) * batch_bytes],
            count,
        )
        for index in range(repeats)
    ]
    return batches, command, summary


def dispatch_property(
    runner: Path,
    library: Path,
    inputs: Path,
    output: Path,
    count: int,
    log: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    command = [
        str(runner), str(library), str(inputs), str(output), str(count)
    ]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    return decode_property_outputs(output, count), command, summary


def dispatch_property_repeated(
    runner: Path,
    library: Path,
    inputs: Path,
    output: Path,
    count: int,
    repeats: int,
    log: Path,
) -> tuple[list[list[dict[str, Any]]], list[str], dict[str, Any]]:
    if repeats <= 0:
        raise ValidationError("property repeat count must be positive")
    command = [
        str(runner), str(library), str(inputs), str(output), str(count),
        str(repeats),
    ]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    payload = output.read_bytes()
    batch_bytes = count * PROPERTY_OUTPUT_BYTES
    if len(payload) != repeats * batch_bytes:
        raise ValidationError("repeated property output byte count mismatch")
    batches = [
        decode_property_payload(
            payload[index * batch_bytes:(index + 1) * batch_bytes],
            count,
        )
        for index in range(repeats)
    ]
    return batches, command, summary


def bracket_fraction(
    bracket: Mapping[str, Any],
) -> tuple[Fraction, Fraction] | None:
    depth = int(bracket["depth"])
    lo = int(bracket["loNumerator"])
    hi = int(bracket["hiNumerator"])
    if depth < 0 or depth > 63 or hi < lo:
        return None
    denominator = 1 << depth
    return Fraction(lo, denominator), Fraction(hi, denominator)


def brackets_overlap(
    gpu: Mapping[str, Any], reference: exact.RootBracket,
) -> bool:
    interval = bracket_fraction(gpu)
    if interval is None:
        return False
    return interval[0] <= reference.hi and reference.lo <= interval[1]


def finite_nested(value: Any) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, Mapping):
        return all(finite_nested(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return all(finite_nested(item) for item in value)
    return True


def compare_geometry_row(
    fixture: ProbeFixture,
    gpu: Mapping[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    failures: list[str] = []
    oracle = fixture.exact_result
    if oracle is None:
        return False, ["missing-exact-oracle"], {}
    expected_status = str(oracle["status"])
    actual_status = STATUS_NAME.get(int(gpu["status"]), "unknown")
    expected_kind = oracle.get("kind")
    actual_kind = KIND_NAME.get(int(gpu["eventKind"]), "unknown")
    if actual_status != expected_status:
        failures.append(
            f"status:{actual_status}!={expected_status}"
        )
    if actual_kind != expected_kind:
        failures.append(f"kind:{actual_kind}!={expected_kind}")
    if int(gpu["proofCounts"][3]) != int(oracle.get("diskRootCount", 0)):
        failures.append("disk-root-count")
    if int(gpu["proofCounts"][1]) > fixture.budgets[1]:
        failures.append("maximum-depth")
    required_mask = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 5) | \
                    (1 << 6) | (1 << 7)
    if (int(gpu["header"][3]) & required_mask) != required_mask:
        failures.append("validation-mask")
    if expected_status in (exact.EVENT, exact.NONE):
        if (int(gpu["header"][3]) & (1 << 3)) == 0:
            failures.append("resolved-mask")
    if expected_status == exact.EVENT:
        selected = oracle.get("selected")
        if not isinstance(selected, exact.RootBracket):
            failures.append("missing-selected-reference")
        elif not brackets_overlap(gpu["selectedDyadic"], selected):
            failures.append("selected-bracket")
        if (int(gpu["header"][3]) & (1 << 4)) == 0:
            failures.append("event-mask")

    reference_disk = (
        oracle.get("proofs", {}).get(exact.DISK, {}).get("roots", [])
    )
    gpu_disk = gpu["diskDyadics"]
    for index, root in enumerate(reference_disk[:3]):
        if not brackets_overlap(gpu_disk[index], root):
            failures.append(f"disk-bracket-{index}")
    for index in range(1, min(len(reference_disk), 3)):
        previous = bracket_fraction(gpu_disk[index - 1])
        current = bracket_fraction(gpu_disk[index])
        if previous is None or current is None or previous[1] > current[0]:
            failures.append(f"disk-order-{index}")

    return not failures, failures, {
        "expectedStatus": expected_status,
        "actualStatus": actual_status,
        "expectedKind": expected_kind,
        "actualKind": actual_kind,
        "expectedDiskRootCount": int(oracle.get("diskRootCount", 0)),
        "actualDiskRootCount": int(gpu["proofCounts"][3]),
    }


def compare_physical_row(
    fixture: ProbeFixture,
    gpu: Mapping[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    failures: list[str] = []
    if int(gpu["status"]) != STATUS_EVENT:
        failures.append("status-not-event")
    if int(gpu["eventKind"]) != EVENT_DISK:
        failures.append("kind-not-disk")
    required_mask = sum(1 << bit for bit in range(8))
    if (int(gpu["header"][3]) & required_mask) != required_mask:
        failures.append("validation-mask")
    direct_endpoint_evidence = (
        int(gpu["header"][3]) & (1 << 8)
    ) != 0
    if not direct_endpoint_evidence:
        failures.append("direct-fractional-endpoint-evidence")
    fresh_direct_commit_evidence = (
        int(gpu["header"][3]) & (1 << 9)
    ) != 0
    if not fresh_direct_commit_evidence:
        failures.append("fresh-direct-commit-evidence")
    if not (0.0 <= float(gpu["errors"][0]) <= 1.0):
        failures.append("parent-error")
    if not (0.0 <= float(gpu["errors"][1]) <= 1.0):
        failures.append("fraction-error")
    if not (0.0 <= float(gpu["errors"][2]) <= fixture.tolerances[0]):
        failures.append("hamiltonian")
    momentum_scale = max(
        abs(float(gpu["initial"][1])),
        abs(float(gpu["initial"][2])),
        math.sqrt(math.fsum(value * value for value in fixture.p0)),
        math.ldexp(1.0, -126),
    )
    killing_cap = fixture.tolerances[1] * momentum_scale
    if abs(float(gpu["killing"][0])) > killing_cap:
        failures.append("pt-drift")
    if abs(float(gpu["killing"][1])) > killing_cap:
        failures.append("pphi-drift")
    if abs(float(gpu["errors"][3])) > fixture.tolerances[2]:
        failures.append("event-residual")
    enclosure = gpu["floatEnclosure"]
    if not (
        0.0 <= float(enclosure[0]) <= float(enclosure[3])
        <= float(enclosure[1]) <= 1.0
    ):
        failures.append("float-enclosure")
    event_x = gpu["eventX"]
    try:
        event_radius = ksref.ks_geometry(
            float(event_x[1]), float(event_x[2]), float(event_x[3]),
            fixture.spacetime[0],
        ).r
    except (ValueError, ZeroDivisionError):
        event_radius = math.nan
    if not (
        math.isfinite(event_radius) and
        fixture.disk[0] < event_radius < fixture.disk[1]
    ):
        failures.append("disk-support")
    if abs(float(event_x[3])) > fixture.tolerances[2]:
        failures.append("disk-plane-residual")
    return not failures, failures, {
        "status": STATUS_NAME.get(int(gpu["status"]), "unknown"),
        "kind": KIND_NAME.get(int(gpu["eventKind"]), "unknown"),
        "eventRadius": event_radius if math.isfinite(event_radius) else None,
        "parentError": float(gpu["errors"][0]),
        "fractionalError": float(gpu["errors"][1]),
        "homogeneousHamiltonian": float(gpu["errors"][2]),
        "eventResidual": float(gpu["errors"][3]),
        "directFractionalEndpointEvidence": direct_endpoint_evidence,
        "freshDirectCommitEvidence": fresh_direct_commit_evidence,
    }


def compare_production_radial_row(
    fixture: ProbeFixture,
    gpu: Mapping[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    failures: list[str] = []
    oracle = fixture.exact_result
    if oracle is None:
        return False, ["missing-exact-oracle"], {}
    expected_status = str(oracle["status"])
    actual_status = STATUS_NAME.get(int(gpu["status"]), "unknown")
    expected_kind = oracle.get("kind")
    actual_kind = KIND_NAME.get(int(gpu["eventKind"]), "unknown")
    if actual_status != expected_status:
        failures.append(f"status:{actual_status}!={expected_status}")
    if actual_kind != expected_kind:
        failures.append(f"kind:{actual_kind}!={expected_kind}")
    expected_branch = str(oracle["_productionBranch"])
    reason_mask = int(gpu["reasonMask"])
    actual_branch = (
        "fast" if (reason_mask & (1 << 28)) != 0 else
        "fallback" if (reason_mask & (1 << 29)) != 0 else
        "missing"
    )
    if actual_branch != expected_branch:
        failures.append(
            f"production-branch:{actual_branch}!={expected_branch}"
        )
    if expected_branch == "fast" and (reason_mask & (1 << 29)) != 0:
        failures.append("production-branch:both")
    if expected_branch == "fallback" and (reason_mask & (1 << 28)) != 0:
        failures.append("production-branch:both")
    if expected_status == exact.AMBIGUOUS and (
        reason_mask & (1 << 7)
    ) == 0:
        failures.append("reason-mask:missing-monotone-ambiguity")
    if int(gpu["proofCounts"][3]) != 0:
        failures.append("disk-root-count")
    if int(gpu["proofCounts"][1]) > fixture.budgets[1]:
        failures.append("maximum-depth")
    required_mask = (
        (1 << 0) | (1 << 1) | (1 << 2) |
        (1 << 5) | (1 << 6) | (1 << 7)
    )
    if (int(gpu["header"][3]) & required_mask) != required_mask:
        failures.append("validation-mask")
    if expected_status in (exact.EVENT, exact.NONE) and (
        int(gpu["header"][3]) & (1 << 3)
    ) == 0:
        failures.append("resolved-mask")
    if expected_status == exact.EVENT:
        selected = oracle.get("selected")
        if not isinstance(selected, exact.RootBracket):
            failures.append("missing-selected-reference")
        elif not brackets_overlap(gpu["selectedDyadic"], selected):
            failures.append("selected-bracket")
        if (int(gpu["header"][3]) & (1 << 4)) == 0:
            failures.append("event-mask")
    expected_candidate_mask = (
        1 if expected_kind == exact.HORIZON else
        2 if expected_kind == exact.ESCAPE else 0
    )
    if int(gpu["candidateMask"]) != expected_candidate_mask:
        failures.append("candidate-mask")
    return not failures, failures, {
        "expectedStatus": expected_status,
        "actualStatus": actual_status,
        "expectedKind": expected_kind,
        "actualKind": actual_kind,
        "expectedBranch": expected_branch,
        "actualBranch": actual_branch,
        "reasonMask": reason_mask,
        "maximumDepthVisited": int(gpu["proofCounts"][1]),
    }


def compare_production_radial_physical_row(
    fixture: ProbeFixture,
    gpu: Mapping[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    failures: list[str] = []
    expected = fixture.exact_result or {}
    expected_kind = expected.get("kind")
    actual_status = STATUS_NAME.get(int(gpu["status"]), "unknown")
    actual_kind = KIND_NAME.get(int(gpu["eventKind"]), "unknown")
    if actual_status != exact.EVENT:
        failures.append(f"status:{actual_status}!={exact.EVENT}")
    if actual_kind != expected_kind:
        failures.append(f"kind:{actual_kind}!={expected_kind}")
    reason_mask = int(gpu["reasonMask"])
    actual_branch = (
        "fast" if (reason_mask & (1 << 28)) != 0 else
        "fallback" if (reason_mask & (1 << 29)) != 0 else
        "missing"
    )
    if actual_branch != expected.get("_productionBranch"):
        failures.append(
            "production-branch:"
            f"{actual_branch}!={expected.get('_productionBranch')}"
        )
    required_mask = sum(1 << bit for bit in range(10))
    if (int(gpu["header"][3]) & required_mask) != required_mask:
        failures.append("validation-mask")
    if not (0.0 <= float(gpu["errors"][0]) <= 1.0):
        failures.append("parent-error")
    if not (0.0 <= float(gpu["errors"][1]) <= 1.0):
        failures.append("fraction-error")
    if not (0.0 <= float(gpu["errors"][2]) <= fixture.tolerances[0]):
        failures.append("hamiltonian")
    if not (0.0 <= float(gpu["killing"][0]) <= fixture.tolerances[0]):
        failures.append("pt-drift")
    if not (0.0 <= float(gpu["killing"][1]) <= fixture.tolerances[0]):
        failures.append("pphi-drift")
    if not (
        0.0 <= float(gpu["reserved"][0]) <= fixture.tolerances[0]
    ):
        failures.append("killing-tensor-drift")
    if abs(float(gpu["errors"][3])) > fixture.tolerances[2]:
        failures.append("event-residual")
    enclosure = gpu["floatEnclosure"]
    if not (
        0.0 <= float(enclosure[0]) <= float(enclosure[3])
        <= float(enclosure[1]) <= 1.0
    ):
        failures.append("float-enclosure")
    event_x = gpu["eventX"]
    try:
        event_radius = ksref.ks_geometry(
            float(event_x[1]), float(event_x[2]), float(event_x[3]),
            fixture.spacetime[0],
        ).r
    except (ValueError, ZeroDivisionError):
        event_radius = math.nan
    surface = (
        fixture.spacetime[2]
        if expected_kind == exact.HORIZON
        else fixture.spacetime[3]
    )
    if not (
        math.isfinite(event_radius) and
        abs(event_radius - surface) <= fixture.tolerances[2]
    ):
        failures.append("event-radius")
    expected_candidate_mask = (
        1 if expected_kind == exact.HORIZON else 2
    )
    if int(gpu["candidateMask"]) != expected_candidate_mask:
        failures.append("candidate-mask")
    return not failures, failures, {
        "status": actual_status,
        "expectedKind": expected_kind,
        "actualKind": actual_kind,
        "productionBranch": actual_branch,
        "eventRadius": event_radius if math.isfinite(event_radius) else None,
        "surfaceRadius": surface,
        "parentError": float(gpu["errors"][0]),
        "fractionalError": float(gpu["errors"][1]),
        "normalizedHamiltonian": float(gpu["errors"][2]),
        "eventResidual": float(gpu["errors"][3]),
        "normalizedPTDrift": float(gpu["killing"][0]),
        "normalizedPPhiDrift": float(gpu["killing"][1]),
        "normalizedKillingTensorDrift": float(gpu["reserved"][0]),
    }


def compare_control_row(
    fixture: ProbeFixture,
    gpu: Mapping[str, Any],
) -> tuple[bool, list[str], dict[str, Any]]:
    failures: list[str] = []
    expected = fixture.exact_result or {}
    expected_status = str(expected.get("status", exact.INVALID))
    actual_status = STATUS_NAME.get(int(gpu["status"]), "unknown")
    expected_kind = expected.get("kind")
    actual_kind = KIND_NAME.get(int(gpu["eventKind"]), "unknown")
    if actual_status != expected_status:
        failures.append(f"status:{actual_status}!={expected_status}")
    if actual_kind != expected_kind:
        failures.append(f"kind:{actual_kind}!={expected_kind}")
    expected_reason_mask = expected.get("reasonMask")
    if (
        expected_reason_mask is not None and
        int(gpu["reasonMask"]) != int(expected_reason_mask)
    ):
        failures.append(
            f"reason-mask:{int(gpu['reasonMask'])}!="
            f"{int(expected_reason_mask)}"
        )
    return not failures, failures, {
        "expectedStatus": expected_status,
        "actualStatus": actual_status,
        "expectedKind": expected_kind,
        "actualKind": actual_kind,
        "controlReason": expected.get("reason"),
        "expectedReasonMask": expected_reason_mask,
        "reasonMask": int(gpu["reasonMask"]),
        "validationMask": int(gpu["header"][3]),
    }


def compare_rows(
    fixtures: Sequence[ProbeFixture],
    actual: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    rows: list[dict[str, Any]] = []
    checks: dict[str, bool] = {}
    for index, (fixture, gpu) in enumerate(zip(fixtures, actual)):
        failures: list[str] = []
        if list(gpu["header"][:3]) != [MARKER, VERSION, index]:
            failures.append("header")
        if not finite_nested(gpu):
            failures.append("nonfinite-output")
        if fixture.category == "physical":
            passed, semantic_failures, comparison = compare_physical_row(
                fixture, gpu
            )
        elif fixture.category == "production-radial":
            passed, semantic_failures, comparison = (
                compare_production_radial_row(fixture, gpu)
            )
        elif fixture.category == "production-radial-physical":
            passed, semantic_failures, comparison = (
                compare_production_radial_physical_row(fixture, gpu)
            )
        elif fixture.category == "control":
            passed, semantic_failures, comparison = compare_control_row(
                fixture, gpu
            )
        else:
            passed, semantic_failures, comparison = compare_geometry_row(
                fixture, gpu
            )
        failures.extend(semantic_failures)
        passed = passed and not failures
        checks[f"row_{fixture.identifier}"] = passed
        rows.append({
            "id": fixture.identifier,
            "category": fixture.category,
            "admitted": fixture.admitted,
            "passed": passed,
            "failures": failures,
            "comparison": comparison,
            "gpu": dict(gpu),
        })
    if len(fixtures) != len(actual):
        checks["rowCount"] = False
    return rows, checks


def selected_mutations(mode: str) -> tuple[str, ...]:
    if mode == "none":
        return ()
    if mode == "core":
        return CORE_MUTATIONS
    return tuple(MUTATIONS)


def source_snapshot() -> dict[str, Any]:
    paths = (
        INTEGRAL, *trace_source_files(GR_MATH), *trace_source_files(VOLUME_RT),
        CONTRACT, EXACT_VALIDATOR,
        KS_REFERENCE, SWIFT_TOOLCHAIN, *REGRESSION_SCRIPTS, SCRIPT,
    )
    return {
        str(path.relative_to(ROOT)): {
            "sha256": sha256_file(path),
            "byteCount": path.stat().st_size,
        }
        for path in paths
    }


def run_regression(
    script_name: str, out: Path,
) -> dict[str, Any]:
    script = ROOT / "scripts" / script_name
    target = out / script.stem
    command = [
        sys.executable, "-B", str(script), "--out-dir", str(target)
    ]
    completed = run(
        command, log=out / f"{script.stem}.log", check=False
    )
    report_path = target / "validation.json"
    report: dict[str, Any] = {}
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            report = {}
    passed = completed.returncode == 0 and bool(report.get("passed", False))
    return {
        "passed": passed,
        "returnCode": completed.returncode,
        "command": command,
        "report": str(report_path),
        "reportSHA256": (
            sha256_file(report_path) if report_path.is_file() else None
        ),
        "status": report.get("status"),
    }


def main() -> int:
    args = parse_args()
    out = args.out_dir.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValidationError("output directory must remain outside repository")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    source_before = source_snapshot()

    exact_out = out / "exact_reference"
    exact_command = [
        sys.executable, "-B", str(EXACT_VALIDATOR),
        "--out-dir", str(exact_out),
    ]
    exact_completed = run(
        exact_command, log=out / "exact_reference.log", check=False
    )
    exact_report_path = exact_out / "validation.json"
    exact_report = (
        json.loads(exact_report_path.read_text(encoding="utf-8"))
        if exact_report_path.is_file() else {}
    )

    geometry_fixtures = make_geometry_fixtures()
    physical_fixtures = make_physical_fixtures()
    production_radial_fixtures = make_production_radial_fixtures()
    control_fixtures = make_control_fixtures(
        geometry_fixtures, physical_fixtures
    )
    fixtures = (
        geometry_fixtures + physical_fixtures +
        production_radial_fixtures + control_fixtures
    )
    input_path = out / "inputs_float32.bin"
    write_inputs(input_path, fixtures)
    property_fixtures = make_property_fixtures()
    property_input_path = out / "interval_property_inputs_float32.bin"
    write_property_inputs(property_input_path, property_fixtures)
    property_manifest_path = out / "interval_property_manifest.json"
    property_manifest = {
        "schema": "kerrKSIntervalPropertyManifestV1",
        "seed": PROPERTY_SEED,
        "rowCount": len(property_fixtures),
        "inputSHA256": sha256_file(property_input_path),
        "rows": [
            {
                "id": fixture.identifier,
                "operation": fixture.operation,
                "oracle": str(fixture.oracle),
                "expectation": fixture.expectation,
                "tags": list(fixture.tags),
            }
            for fixture in property_fixtures
        ],
    }
    property_manifest["contentDigest"] = canonical_sha256(
        property_manifest
    )
    atomic_json(property_manifest_path, property_manifest)
    metal_version = run(
        ["xcrun", "-sdk", "macosx", "metal", "--version"],
        log=out / "metal_version.log",
    ).stdout.strip()
    runner, swift_command, runner_evidence = compile_runner(out)
    property_runner, property_swift_command, property_runner_evidence = (
        compile_property_runner(out)
    )
    normal_library, normal_compile, normal_link = compile_metallib(
        out, "normal"
    )
    disabled_library, disabled_compile, disabled_link = compile_metallib(
        out, "macro_off", enabled=False
    )
    _, disabled_run, disabled_device = dispatch(
        runner, disabled_library, input_path, out / "macro_off.bin",
        len(fixtures), out / "run_macro_off.log", expect_kernel=False,
    )

    normal_repeated_path = out / "normal_repeated.bin"
    normal_batches, normal_run, device = dispatch_repeated(
        runner, normal_library, input_path, normal_repeated_path,
        len(fixtures), args.repeat + 1, out / "run_normal_repeated.log",
    )
    normal = normal_batches[0]
    normal_payload = normal_repeated_path.read_bytes()
    normal_batch_bytes = len(fixtures) * OUTPUT_BYTES
    normal_path = out / "normal.bin"
    normal_path.write_bytes(normal_payload[:normal_batch_bytes])
    repeat_paths: list[Path] = []
    repeated_semantics = True
    for repetition, repeated in enumerate(normal_batches[1:]):
        repeat_path = out / f"normal_repeat_{repetition:02d}.bin"
        start = (repetition + 1) * normal_batch_bytes
        repeat_path.write_bytes(
            normal_payload[start:start + normal_batch_bytes]
        )
        repeat_paths.append(repeat_path)
        repeated_semantics &= all(
            compare_rows(fixtures, repeated)[1].values()
        )

    property_repeated_path = out / "interval_property_repeated.bin"
    property_batches, property_normal_run, property_device = (
        dispatch_property_repeated(
            property_runner, normal_library, property_input_path,
            property_repeated_path, len(property_fixtures), 2,
            out / "run_interval_property_repeated.log",
        )
    )
    property_rows, property_repeat_rows = property_batches
    property_payload = property_repeated_path.read_bytes()
    property_batch_bytes = (
        len(property_fixtures) * PROPERTY_OUTPUT_BYTES
    )
    property_normal_path = out / "interval_property_normal.bin"
    property_normal_path.write_bytes(
        property_payload[:property_batch_bytes]
    )
    property_checks, property_summary = compare_property_rows(
        property_fixtures, property_rows
    )
    property_repeat_path = out / "interval_property_repeat.bin"
    property_repeat_path.write_bytes(
        property_payload[property_batch_bytes:]
    )
    property_repeat_checks, _ = compare_property_rows(
        property_fixtures, property_repeat_rows
    )
    property_deterministic = (
        property_normal_path.read_bytes() ==
        property_repeat_path.read_bytes()
    )
    rows, row_checks = compare_rows(fixtures, normal)
    deterministic = all(
        path.read_bytes() == normal_path.read_bytes()
        for path in repeat_paths
    )

    mutation_reports: dict[str, Any] = {}
    mutation_commands: dict[str, Any] = {}
    for name in selected_mutations(args.mutations):
        witness_spec = MUTATION_WITNESSES[name]
        if witness_spec["probe"] == "event":
            witness_fixture_index = next(
                index for index, fixture in enumerate(fixtures)
                if fixture.identifier == witness_spec["id"]
            )
        else:
            # The property probe below owns detection for this mutation.  Keep
            # one deterministic event row to prove that the compiled library
            # is dispatchable without paying for an unrelated full event
            # corpus under deliberately pathological traversal mutations.
            witness_fixture_index = 0
        mutation_fixtures = [fixtures[witness_fixture_index]]
        mutation_input = out / f"inputs_mutation_{name}.bin"
        write_inputs(mutation_input, mutation_fixtures)
        normal_witness_output = out / f"normal_witness_{name}.bin"
        _, normal_witness_run, normal_witness_device = dispatch(
            runner, normal_library, mutation_input,
            normal_witness_output, len(mutation_fixtures),
            out / f"run_normal_witness_{name}.log",
        )
        normal_witness_payload = normal_witness_output.read_bytes()
        library, compile_command, link_command = compile_metallib(
            out, f"mutation_{name}", name
        )
        output = out / f"mutation_{name}.bin"
        mutated, run_command, mutation_device = dispatch(
            runner, library, mutation_input, output,
            len(mutation_fixtures),
            out / f"run_mutation_{name}.log",
        )
        mutated_rows, mutated_checks = compare_rows(
            mutation_fixtures, mutated
        )
        rejected = [
            row["id"] for row in mutated_rows if not row["passed"]
        ]
        changed = [
            mutation_fixtures[index].identifier
            for index in range(len(mutation_fixtures))
            if output.read_bytes()[
                index * OUTPUT_BYTES:(index + 1) * OUTPUT_BYTES
            ] != normal_witness_payload[
                index * OUTPUT_BYTES:(index + 1) * OUTPUT_BYTES
            ]
        ]
        property_mutation: dict[str, Any] | None = None
        property_rejected = False
        property_witness_failures: list[str] = []
        property_witness_changed = False
        if name == "no_outward_widen":
            property_output = out / (
                "interval_property_mutation_no_outward_widen.bin"
            )
            property_mutated, property_command, property_mutation_device = (
                dispatch_property(
                    property_runner, library, property_input_path,
                    property_output, len(property_fixtures),
                    out / (
                        "run_interval_property_mutation_"
                        "no_outward_widen.log"
                    ),
                )
            )
            mutation_property_checks, mutation_property_summary = (
                compare_property_rows(
                    property_fixtures, property_mutated
                )
            )
            property_rejected = not all(
                mutation_property_checks.values()
            )
            witness_index = next(
                index for index, fixture in enumerate(property_fixtures)
                if fixture.identifier == witness_spec["id"]
            )
            witness_fixture = property_fixtures[witness_index]
            witness_gpu = property_mutated[witness_index]
            witness_status = int(witness_gpu["header"][3])
            if (witness_status & 1) == 0:
                property_witness_failures.append(
                    "unexpected-fail-closed"
                )
            else:
                witness_bounds = [
                    fraction32(float(value))
                    for value in witness_gpu["bounds"]
                ]
                witness_lower = witness_bounds[0] + witness_bounds[1]
                witness_upper = witness_bounds[2] + witness_bounds[3]
                if not (
                    witness_lower <= witness_fixture.oracle <=
                    witness_upper
                ):
                    property_witness_failures.append(
                        "exact-fraction-not-contained"
                    )
            property_witness_changed = (
                property_output.read_bytes()[
                    witness_index * PROPERTY_OUTPUT_BYTES:
                    (witness_index + 1) * PROPERTY_OUTPUT_BYTES
                ] != property_normal_path.read_bytes()[
                    witness_index * PROPERTY_OUTPUT_BYTES:
                    (witness_index + 1) * PROPERTY_OUTPUT_BYTES
                ]
            )
            property_mutation = {
                "rejected": property_rejected,
                "checks": mutation_property_checks,
                "summary": mutation_property_summary,
                "canonicalWitnessFailures": property_witness_failures,
                "canonicalWitnessChanged": property_witness_changed,
                "readback": str(property_output),
                "readbackSHA256": sha256_file(property_output),
                "run": property_command,
                "device": property_mutation_device,
            }
        failure_prefixes = tuple(witness_spec["failurePrefixes"])
        if witness_spec["probe"] == "property":
            observed_witness_failures = property_witness_failures
            witness_changed = property_witness_changed
        else:
            witness_row = next(
                row for row in mutated_rows
                if row["id"] == witness_spec["id"]
            )
            observed_witness_failures = list(witness_row["failures"])
            witness_changed = witness_spec["id"] in changed
        matched_witness_failures = [
            failure for failure in observed_witness_failures
            if any(
                failure.startswith(prefix)
                for prefix in failure_prefixes
            )
        ]
        detected = bool(witness_changed and matched_witness_failures)
        mutation_reports[name] = {
            "detected": detected,
            "canonicalWitness": {
                "probe": witness_spec["probe"],
                "id": witness_spec["id"],
                "expectedAssertion": witness_spec["assertion"],
                "expectedFailurePrefixes": list(failure_prefixes),
                "changed": witness_changed,
                "observedFailures": observed_witness_failures,
                "matchedFailures": matched_witness_failures,
            },
            "changedRows": changed,
            "rejectedRows": rejected,
            "allSemanticChecks": all(mutated_checks.values()),
            "eventCorpusPolicy": "canonical-witness-only-v1",
            "eventFixtureCount": len(mutation_fixtures),
            "eventInput": str(mutation_input),
            "eventInputSHA256": sha256_file(mutation_input),
            "normalWitnessReadback": str(normal_witness_output),
            "normalWitnessReadbackSHA256": sha256_file(
                normal_witness_output
            ),
            "normalWitnessDevice": normal_witness_device,
            "metallib": str(library),
            "metallibSHA256": sha256_file(library),
            "readback": str(output),
            "readbackSHA256": sha256_file(output),
            "device": mutation_device,
            "propertyWitness": property_mutation,
        }
        mutation_commands[name] = {
            "compile": compile_command,
            "link": link_command,
            "run": run_command,
            "normalWitnessRun": normal_witness_run,
        }

    tampered_path = out / "tampered.bin"
    tampered = bytearray(normal_path.read_bytes())
    tampered[0] ^= 1
    tampered_path.write_bytes(tampered)
    _, tampered_checks = compare_rows(
        fixtures, decode_outputs(tampered_path, len(fixtures))
    )

    regressions = {
        "trajectory": run_regression(
            "validate_kerr_ks_trajectory_metal.py", out
        ),
        "coordinateBridge": run_regression(
            "validate_kerr_ks_coordinate_bridge_metal.py", out
        ),
        "observerLaunch": run_regression(
            "validate_kerr_ks_observer_launch_metal.py", out
        ),
    }
    source_after = source_snapshot()
    chosen_mutations = selected_mutations(args.mutations)
    checks: dict[str, bool] = {
        **row_checks,
        **property_checks,
        "exactReferencePassed": (
            exact_completed.returncode == 0 and
            bool(exact_report.get("passed", False))
        ),
        "normalRepeatByteExact": deterministic,
        "normalRepeatSemanticsPass": repeated_semantics,
        "propertyRepeatByteExact": property_deterministic,
        "propertyRepeatSemanticsPass": all(
            property_repeat_checks.values()
        ),
        "repeatCountAtLeastEight": args.repeat >= 8,
        "batchedPipelineReuse": (
            int(device.get("repeatCount", -1)) == args.repeat + 1 and
            int(property_device.get("repeatCount", -1)) == 2
        ),
        "pipelineCreationBounded": all(
            math.isfinite(float(summary.get(
                "pipelineCreationSeconds", math.inf
            ))) and
            float(summary.get(
                "pipelineCreationSeconds", math.inf
            )) <= PIPELINE_CREATION_LIMIT_SECONDS
            for summary in (
                [device, property_device] +
                [
                    report["device"]
                    for report in mutation_reports.values()
                ] +
                [
                    report["normalWitnessDevice"]
                    for report in mutation_reports.values()
                ] +
                [
                    report["propertyWitness"]["device"]
                    for report in mutation_reports.values()
                    if report["propertyWitness"] is not None
                ]
            )
        ),
        "dispatchPerRepeatBounded": all(
            isinstance(summary.get(
                "dispatchCompletionSecondsPerRepeat"
            ), list) and
            bool(summary["dispatchCompletionSecondsPerRepeat"]) and
            all(
                math.isfinite(float(seconds)) and
                float(seconds) <= DISPATCH_PER_REPEAT_LIMIT_SECONDS
                for seconds in summary[
                    "dispatchCompletionSecondsPerRepeat"
                ]
            )
            for summary in (
                [device, property_device] +
                [
                    report["device"]
                    for report in mutation_reports.values()
                ] +
                [
                    report["normalWitnessDevice"]
                    for report in mutation_reports.values()
                ] +
                [
                    report["propertyWitness"]["device"]
                    for report in mutation_reports.values()
                    if report["propertyWitness"] is not None
                ]
            )
        ),
        "directFractionalEndpointBranchEvidence": all(
            fixture.category != "physical" or
            (int(gpu["header"][3]) & (1 << 8)) != 0
            for fixture, gpu in zip(fixtures, normal)
        ),
        "freshDirectCommitBranchEvidence": all(
            fixture.category != "physical" or
            (int(gpu["header"][3]) & (1 << 9)) != 0
            for fixture, gpu in zip(fixtures, normal)
        ),
        "compiledMutationCoverageRequested": bool(chosen_mutations),
        "allCompiledMutationCoverage": (
            chosen_mutations == tuple(MUTATIONS)
        ),
        "compiledMutationWitnessMapComplete": (
            tuple(MUTATION_WITNESSES) == tuple(MUTATIONS)
        ),
        "compiledMutationsDetected": (
            bool(chosen_mutations) and
            all(row["detected"] for row in mutation_reports.values())
        ),
        "macroOffKernelsAbsent": (
            bool(disabled_device.get("kernelAbsent")) and
            bool(disabled_device.get("propertyKernelAbsent"))
        ),
        "safePreciseCompile": all(
            "-fno-fast-math" in command and "-ffast-math" not in command
            for command in (
                [normal_compile, disabled_compile] +
                [row["compile"] for row in mutation_commands.values()]
            )
        ),
        "actualAppleSiliconRunner": (
            runner_evidence["hardwareArm64Capability"] == "1" and
            runner_evidence["targetArchitecture"] == "arm64" and
            runner_evidence["lipoArchitectures"] == ["arm64"]
        ),
        "actualMetalABIReported": (
            int(device.get("rowCount", -1)) == len(fixtures) and
            int(device.get("inputStrideBytes", -1)) == INPUT_BYTES and
            int(device.get("outputStrideBytes", -1)) == OUTPUT_BYTES
        ),
        "actualMetalPropertyABIReported": (
            int(property_device.get("rowCount", -1)) ==
                len(property_fixtures) and
            int(property_device.get("inputStrideBytes", -1)) ==
                PROPERTY_INPUT_BYTES and
            int(property_device.get("outputStrideBytes", -1)) ==
                PROPERTY_OUTPUT_BYTES
        ),
        "tamperedReadbackRejected": not all(tampered_checks.values()),
        "predecessorRegressionsPass": all(
            row["passed"] for row in regressions.values()
        ),
        "sourceStableDuringRun": source_before == source_after,
        "productionPromotionNotClaimed": True,
    }
    failures = sorted(name for name, passed in checks.items() if not passed)
    report: dict[str, Any] = {
        "schema": "kerrKSThinEventActualMetalValidationV1",
        "status": "PASS-SCOPED" if not failures else "FAIL-RUN",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "productionCutoverProven": False,
        "scope": (
            "validation-only Apple-GPU safe-precise binary32 interval "
            "certificate for horizon, escape, and razor-thin equatorial "
            "events of one declared Cartesian-KS cubic-Hermite parent segment"
        ),
        "checks": checks,
        "failures": failures,
        "fixtureCount": len(fixtures),
        "propertyCorpus": property_summary,
        "fixtureCoverage": {
            "geometryRows": sum(
                fixture.category == "geometry" for fixture in fixtures
            ),
            "physicalRows": sum(
                fixture.category == "physical" for fixture in fixtures
            ),
            "controlRows": sum(
                fixture.category == "control" for fixture in fixtures
            ),
            "labels": [fixture.identifier for fixture in fixtures],
            "signedPhysicalSpins": sorted({
                fixture.spacetime[0] for fixture in fixtures
                if fixture.category == "physical"
            }),
        },
        "rows": rows,
        "exactReference": {
            "command": exact_command,
            "returnCode": exact_completed.returncode,
            "report": str(exact_report_path),
            "reportSHA256": (
                sha256_file(exact_report_path)
                if exact_report_path.is_file() else None
            ),
            "status": exact_report.get("status"),
        },
        "compiledMutationWitnesses": mutation_reports,
        "predecessorRegressions": regressions,
        "diagnosticProbeABI": {
            "kernel": KERNEL,
            "macro": ENABLE_MACRO,
            "version": VERSION,
            "inputStrideBytes": INPUT_BYTES,
            "outputStrideBytes": OUTPUT_BYTES,
            "productionPackedABIChanged": False,
            "rendererDispatchChanged": False,
        },
        "intervalPropertyProbeABI": {
            "kernel": PROPERTY_KERNEL,
            "macro": ENABLE_MACRO,
            "version": PROPERTY_VERSION,
            "inputStrideBytes": PROPERTY_INPUT_BYTES,
            "outputStrideBytes": PROPERTY_OUTPUT_BYTES,
            "rowCount": len(property_fixtures),
            "seed": PROPERTY_SEED,
        },
        "compiler": {
            "metalVersion": metal_version,
            "mathMode": "safe-precise",
        },
        "device": device,
        "propertyDevice": property_device,
        "sourceSnapshotStart": source_before,
        "sourceSnapshotEnd": source_after,
        "artifacts": {
            "runner": runner_evidence,
            "propertyRunner": property_runner_evidence,
            "inputs": {
                "path": str(input_path),
                "sha256": sha256_file(input_path),
            },
            "propertyInputs": {
                "path": str(property_input_path),
                "sha256": sha256_file(property_input_path),
            },
            "propertyManifest": {
                "path": str(property_manifest_path),
                "sha256": sha256_file(property_manifest_path),
                "contentDigest": property_manifest["contentDigest"],
            },
            "normalMetallib": {
                "path": str(normal_library),
                "sha256": sha256_file(normal_library),
            },
            "normalReadback": {
                "path": str(normal_path),
                "sha256": sha256_file(normal_path),
            },
            "normalBatchedReadback": {
                "path": str(normal_repeated_path),
                "sha256": sha256_file(normal_repeated_path),
            },
            "propertyNormalReadback": {
                "path": str(property_normal_path),
                "sha256": sha256_file(property_normal_path),
            },
            "propertyRepeatReadback": {
                "path": str(property_repeat_path),
                "sha256": sha256_file(property_repeat_path),
            },
            "propertyBatchedReadback": {
                "path": str(property_repeated_path),
                "sha256": sha256_file(property_repeated_path),
            },
            "repeatReadbacks": [
                {"path": str(path), "sha256": sha256_file(path)}
                for path in repeat_paths
            ],
            "tamperedReadback": {
                "path": str(tampered_path),
                "sha256": sha256_file(tampered_path),
            },
        },
        "commands": {
            "swiftCompile": swift_command,
            "propertySwiftCompile": property_swift_command,
            "normalCompile": normal_compile,
            "normalLink": normal_link,
            "normalRun": normal_run,
            "propertyNormalRun": property_normal_run,
            "propertyRepeatRun": property_normal_run,
            "repeatRuns": [normal_run],
            "macroOffCompile": disabled_compile,
            "macroOffLink": disabled_link,
            "macroOffRun": disabled_run,
            "mutations": mutation_commands,
        },
        "limitations": [
            "The certificate covers the declared binary32 cubic-Hermite "
            "interpolant, not the unknown continuum geodesic.",
            "The diagnostic kernel is macro-only. Its production-radial rows "
            "reuse renderer helpers but do not prove live renderer dispatch "
            "or host-side reachability.",
            "A scoped pass cannot promote any scientific renderer mode.",
        ],
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
        },
        "reportContentDigestExcludingSelf": "",
    }
    report["reportContentDigestExcludingSelf"] = canonical_sha256(report)
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    summary = {
        "passed": report["passed"],
        "status": report["status"],
        "checksPassed": sum(checks.values()),
        "checksTotal": len(checks),
        "fixtureCount": len(fixtures),
        "failureCount": len(failures),
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValidationError as error:
        print(f"validation error: {error}", file=sys.stderr)
        raise SystemExit(2)
