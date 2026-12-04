#!/usr/bin/env python3
"""Actual-Metal and binary64 gate for the KS magnetic admission policy.

The validator chooses and tests the scale-homogeneous magnetic-closure
residuals needed by the direct Kerr--Schild RT candidate.  It deliberately
does not edit or dispatch the production renderer.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import json
import math
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
CONTRACT = ROOT / "docs" / "realism" / "kerr_ks_magnetic_admission_policy_v1.md"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_magnetic_admission_policy")

MARKER = 0x4B534D41  # KSMA
VERSION = 1
INPUT = struct.Struct("<4I12f")
OUTPUT = struct.Struct("<8I8f")
TOLERANCE = 3.0e-4
MIN_NORMAL = 1.1754943508222875e-38
SCALE_EXPONENTS = tuple(range(-60, 61, 12))

REASON_ACCEPTED = 0
REASON_INVALID_INPUT = 1
REASON_INVALID_MAGNITUDE = 2
REASON_MALFORMED_ZERO = 3
REASON_ORTHOGONALITY = 4
REASON_FRAME = 5
REASON_BOTH = 6

MUTATIONS: Mapping[str, str] = {
    "absolute_u_dot_b": "BH_KS_MAG_MUTATE_ABSOLUTE_UDOTB",
    "unit_frame_floor": "BH_KS_MAG_MUTATE_UNIT_FRAME_FLOOR",
    "accept_any_scalar_zero": "BH_KS_MAG_MUTATE_ACCEPT_ANY_ZERO",
    "omit_orthogonality": "BH_KS_MAG_MUTATE_OMIT_ORTHOGONALITY",
}


METAL_SOURCE = r'''
#include <metal_stdlib>
using namespace metal;

constant uint KSMarker = 0x4b534d41u;
constant uint KSVersion = 1u;
constant uint KSInputBytes = 64u;
constant uint KSOutputBytes = 64u;
struct KSInput {
    uint4 header;       // marker, version, byte size, row id
    float4 uCon;        // Minkowski local tetrad components
    float4 bCon;        // the same local tetrad
    float4 frameAndTol; // bFrame xyz, epsilon
};

struct KSOutput {
    uint4 header;
    uint4 decision;     // accepted, reason, exact-zero branch, reserved
    float4 invariant0;  // u.b, b2, bFrame2, normalized u.b residual
    float4 invariant1;  // frame residual, |u.u+1|, epsilon, sqrt(b2)
};

kernel void ksMagneticAdmissionProbeV1(
    device const KSInput* inputs [[buffer(0)]],
    device KSOutput* outputs [[buffer(1)]],
    constant uint& inputCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]])
{
    if (gid >= inputCount) return;
    KSInput input = inputs[gid];
    KSOutput out;
    out.header = uint4(KSMarker, KSVersion, KSOutputBytes, input.header.w);
    out.decision = uint4(0u, 1u, 0u, 0u);
    out.invariant0 = float4(0.0f);
    out.invariant1 = float4(0.0f);

    float tolerance = input.frameAndTol.w;
    if (input.header.x != KSMarker || input.header.y != KSVersion ||
        input.header.z != KSInputBytes ||
        !all(isfinite(input.uCon)) || !all(isfinite(input.bCon)) ||
        !all(isfinite(input.frameAndTol)) ||
        !(tolerance > 0.0f && tolerance <= 1.0e-3f)) {
        outputs[gid] = out;
        return;
    }

    float uNormResidual = abs(
        -input.uCon.x * input.uCon.x + dot(input.uCon.yzw, input.uCon.yzw) + 1.0f
    );
    out.invariant1.yz = float2(uNormResidual, tolerance);

    // Scale the magnetic components before any quadratic contraction.  This
    // prevents the relative frame mismatch from disappearing when the raw
    // squared magnitudes approach the binary32 normal/subnormal boundary.
    float bComponentScale = max(
        max(max(abs(input.bCon.x), abs(input.bCon.y)),
            max(abs(input.bCon.z), abs(input.bCon.w))),
        max(max(abs(input.frameAndTol.x), abs(input.frameAndTol.y)),
            abs(input.frameAndTol.z))
    );
    if (!isfinite(bComponentScale)) {
        out.decision.y = 2u;
        outputs[gid] = out;
        return;
    }
    if (bComponentScale == 0.0f) {
        out.decision.z = 1u;
        out.invariant0 = float4(0.0f);
        out.invariant1.x = 0.0f;
        out.decision.x = 1u;
        out.decision.y = 0u;
        outputs[gid] = out;
        return;
    }

    float4 bUnit = input.bCon / bComponentScale;
    float3 bFrameUnit = input.frameAndTol.xyz / bComponentScale;
    float uDotBUnit = -input.uCon.x * bUnit.x +
                      input.uCon.y * bUnit.y +
                      input.uCon.z * bUnit.z +
                      input.uCon.w * bUnit.w;
    float bSquaredUnit = -bUnit.x * bUnit.x + dot(bUnit.yzw, bUnit.yzw);
    float bFrameSquaredUnit = dot(bFrameUnit, bFrameUnit);
    float bScaleSquared = bComponentScale * bComponentScale;
    float uDotB = bComponentScale * uDotBUnit;
    float bSquared = bScaleSquared * bSquaredUnit;
    float bFrameSquared = bScaleSquared * bFrameSquaredUnit;
    out.invariant0.xyz = float3(uDotB, bSquared, bFrameSquared);

    if (!isfinite(uDotBUnit) || !isfinite(bSquaredUnit) ||
        !isfinite(bFrameSquaredUnit) || !isfinite(uDotB) ||
        !isfinite(bSquared) || !isfinite(bFrameSquared) ||
        bSquaredUnit < 0.0f || bFrameSquaredUnit < 0.0f) {
        out.decision.y = 2u;
        outputs[gid] = out;
        return;
    }

#if defined(BH_KS_MAG_MUTATE_ACCEPT_ANY_ZERO) && \
    (BH_KS_MAG_MUTATE_ACCEPT_ANY_ZERO)
    if (bSquaredUnit == 0.0f && bFrameSquaredUnit == 0.0f) {
        out.decision = uint4(1u, 0u, 1u, 0u);
        outputs[gid] = out;
        return;
    }
#endif
    // A component-wise nonzero null/degenerate field is not the exact-zero
    // boundary and fails closed.
    if (!(bSquaredUnit > 0.0f) || !(bSquared > 0.0f)) {
        out.decision.y = 2u;
        outputs[gid] = out;
        return;
    }

    float bMagnitude = bComponentScale * sqrt(bSquaredUnit);
#if defined(BH_KS_MAG_MUTATE_ABSOLUTE_UDOTB) && \
    (BH_KS_MAG_MUTATE_ABSOLUTE_UDOTB)
    float uResidual = abs(uDotB);
#else
    float uResidual = abs(uDotBUnit) / sqrt(bSquaredUnit);
#endif
#if defined(BH_KS_MAG_MUTATE_UNIT_FRAME_FLOOR) && \
    (BH_KS_MAG_MUTATE_UNIT_FRAME_FLOOR)
    float frameDenominator = max(max(abs(bFrameSquared), abs(bSquared)), 1.0f);
    float frameResidual = abs(bFrameSquared - bSquared) / frameDenominator;
#else
    float frameDenominator =
        max(abs(bFrameSquaredUnit), abs(bSquaredUnit));
    float frameResidual =
        abs(bFrameSquaredUnit - bSquaredUnit) / frameDenominator;
#endif
#if defined(BH_KS_MAG_MUTATE_OMIT_ORTHOGONALITY) && \
    (BH_KS_MAG_MUTATE_OMIT_ORTHOGONALITY)
    uResidual = 0.0f;
#endif
    out.invariant0.w = uResidual;
    out.invariant1.xw = float2(frameResidual, bMagnitude);
    bool uAccepted = isfinite(uResidual) && uResidual <= tolerance;
    bool frameAccepted = isfinite(frameResidual) && frameResidual <= tolerance;
    out.decision.x = (uAccepted && frameAccepted) ? 1u : 0u;
    out.decision.y = uAccepted
        ? (frameAccepted ? 0u : 5u)
        : (frameAccepted ? 4u : 6u);
    outputs[gid] = out;
}
'''


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 5,
      let count = Int(CommandLine.arguments[4]), count > 0 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT")
}
let libraryURL = URL(fileURLWithPath: CommandLine.arguments[1])
let inputData = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
let outputURL = URL(fileURLWithPath: CommandLine.arguments[3])
guard inputData.count == count * 64 else { die("input ABI mismatch") }
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else { die("Metal device unavailable") }
let library = try device.makeLibrary(URL: libraryURL)
guard let function = library.makeFunction(name: "ksMagneticAdmissionProbeV1") else {
    die("probe kernel absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let inputBytes = [UInt8](inputData)
guard let input = device.makeBuffer(
        bytes: inputBytes, length: inputBytes.count, options: .storageModeShared),
      let output = device.makeBuffer(
        length: count * 64, options: .storageModeShared),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(output.contents(), 0, count * 64)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(input, offset: 0, index: 0)
encoder.setBuffer(output, offset: 0, index: 1)
var rowCount = UInt32(count)
encoder.setBytes(&rowCount, length: MemoryLayout<UInt32>.stride, index: 2)
let dispatched = count + 7
let groupWidth = min(dispatched, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(
    MTLSize(width: dispatched, height: 1, depth: 1),
    threadsPerThreadgroup: MTLSize(width: groupWidth, height: 1, depth: 1))
encoder.endEncoding()
command.commit()
command.waitUntilCompleted()
guard command.status == .completed else {
    die("Metal command failed: \(String(describing: command.error))")
}
try Data(bytes: output.contents(), count: count * 64).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "hasUnifiedMemory": device.hasUnifiedMemory,
    "rowCount": count,
    "dispatchedThreadCount": dispatched,
    "guardThreadCount": 7,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let json = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(json)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def f32s(values: Sequence[float]) -> tuple[float, ...]:
    return tuple(f32(value) for value in values)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run(
    command: Sequence[str],
    *,
    log: Path,
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(command),
        cwd=ROOT,
        env=None if environment is None else dict(environment),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    log.write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        raise ValidationError(
            f"command failed ({result.returncode}): {' '.join(command)}\n{result.stdout}"
        )
    return result


def atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def make_rows() -> list[dict[str, Any]]:
    beta = 0.55
    gamma = 1.0 / math.sqrt(1.0 - beta * beta)
    u = f32s((gamma, gamma * beta, 0.0, 0.0))
    rest_b = (0.31, -0.47, 0.62)
    rows: list[dict[str, Any]] = []

    def append(
        label: str,
        group: str,
        exponent: int | None,
        u_con: Sequence[float],
        b_con: Sequence[float],
        frame_b: Sequence[float],
    ) -> None:
        rows.append({
            "rowID": len(rows),
            "label": label,
            "group": group,
            "scaleExponent": exponent,
            "u": f32s(u_con),
            "b": f32s(b_con),
            "frameB": f32s(frame_b),
            "tolerance": f32(TOLERANCE),
        })

    for exponent in SCALE_EXPONENTS:
        scale = math.ldexp(1.0, exponent)
        bx, by, bz = (component * scale for component in rest_b)
        physical_b = f32s((gamma * beta * bx, gamma * bx, by, bz))
        frame_b = f32s((bx, by, bz))
        append(
            f"orthogonal_2^{exponent}", "orthogonal", exponent,
            u, physical_b, frame_b,
        )
        malformed_b = list(physical_b)
        malformed_b[0] = f32(malformed_b[0] + 1.0e-3 * scale)
        malformed_b = list(f32s(malformed_b))
        malformed_b_squared = (
            -malformed_b[0] * malformed_b[0] +
            math.fsum(value * value for value in malformed_b[1:])
        )
        frame_b_squared = math.fsum(value * value for value in frame_b)
        malformed_frame_scale = math.sqrt(
            malformed_b_squared / frame_b_squared
        )
        malformed_frame_b = f32s(
            value * malformed_frame_scale for value in frame_b
        )
        append(
            f"nonorthogonal_2^{exponent}", "nonorthogonal", exponent,
            u, malformed_b, malformed_frame_b,
        )
        frame_mismatch = f32s(
            (1.001 * frame_b[0], 1.001 * frame_b[1], 1.001 * frame_b[2])
        )
        append(
            f"frame_mismatch_2^{exponent}", "frame_mismatch", exponent,
            u, physical_b, frame_mismatch,
        )

    append("exact_zero", "zero", None, u, (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    append(
        "zero_norm_nonorthogonal", "malformed_zero", None,
        (1.0, 0.0, 0.0, 0.0), (1.0, 1.0, 0.0, 0.0), (0.0, 0.0, 0.0),
    )
    append(
        "negative_b_squared", "negative_b_squared", None,
        (1.0, 0.0, 0.0, 0.0), (1.0, 0.25, 0.0, 0.0), (0.25, 0.0, 0.0),
    )
    return rows


def encode_rows(rows: Sequence[Mapping[str, Any]], path: Path) -> None:
    payload = bytearray()
    for row in rows:
        payload.extend(INPUT.pack(
            MARKER, VERSION, INPUT.size, int(row["rowID"]),
            *(float(value) for value in (*row["u"], *row["b"], *row["frameB"])),
            float(row["tolerance"]),
        ))
    path.write_bytes(payload)


def decode_outputs(path: Path, count: int) -> list[dict[str, Any]]:
    payload = path.read_bytes()
    if len(payload) != count * OUTPUT.size:
        raise ValidationError("output ABI mismatch")
    decoded: list[dict[str, Any]] = []
    for index in range(count):
        values = OUTPUT.unpack_from(payload, index * OUTPUT.size)
        decoded.append({
            "header": tuple(int(value) for value in values[:4]),
            "accepted": bool(values[4]),
            "reason": int(values[5]),
            "zeroBranch": bool(values[6]),
            "reserved": int(values[7]),
            "uDotB": float(values[8]),
            "bSquared": float(values[9]),
            "bFrameSquared": float(values[10]),
            "uDotBResidual": float(values[11]),
            "bFrameResidual": float(values[12]),
            "uNormResidual": float(values[13]),
            "tolerance": float(values[14]),
            "bMagnitude": float(values[15]),
        })
    return decoded


def oracle(row: Mapping[str, Any]) -> dict[str, Any]:
    u = tuple(float(value) for value in row["u"])
    b = tuple(float(value) for value in row["b"])
    frame = tuple(float(value) for value in row["frameB"])
    tolerance = float(row["tolerance"])
    u_norm = abs(-u[0] * u[0] + math.fsum(value * value for value in u[1:]) + 1.0)
    component_scale = max(*(abs(value) for value in b), *(abs(value) for value in frame))
    if not all(math.isfinite(value) for value in (
        component_scale, u_norm, tolerance
    )):
        return {
            "accepted": False, "reason": REASON_INVALID_INPUT, "zeroBranch": False,
            "uDotB": 0.0, "bSquared": 0.0,
            "bFrameSquared": 0.0, "uDotBResidual": 0.0,
            "bFrameResidual": 0.0, "uNormResidual": u_norm, "bMagnitude": 0.0,
        }
    if component_scale == 0.0:
        return {
            "accepted": True, "reason": REASON_ACCEPTED, "zeroBranch": True,
            "uDotB": 0.0, "bSquared": 0.0,
            "bFrameSquared": 0.0, "uDotBResidual": 0.0,
            "bFrameResidual": 0.0, "uNormResidual": u_norm, "bMagnitude": 0.0,
        }

    b_unit = tuple(value / component_scale for value in b)
    frame_unit = tuple(value / component_scale for value in frame)
    u_dot_b_unit = -u[0] * b_unit[0] + math.fsum(
        u[i] * b_unit[i] for i in range(1, 4)
    )
    b_squared_unit = -b_unit[0] * b_unit[0] + math.fsum(
        b_unit[i] * b_unit[i] for i in range(1, 4)
    )
    frame_squared_unit = math.fsum(value * value for value in frame_unit)
    scale_squared = component_scale * component_scale
    u_dot_b = component_scale * u_dot_b_unit
    b_squared = scale_squared * b_squared_unit
    frame_squared = scale_squared * frame_squared_unit
    if not all(math.isfinite(value) for value in (
        u_dot_b_unit, b_squared_unit, frame_squared_unit,
        u_dot_b, b_squared, frame_squared,
    )) or b_squared_unit < 0.0 or frame_squared_unit < 0.0:
        return {
            "accepted": False, "reason": REASON_INVALID_MAGNITUDE,
            "zeroBranch": False, "uDotB": u_dot_b, "bSquared": b_squared,
            "bFrameSquared": frame_squared, "uDotBResidual": 0.0,
            "bFrameResidual": 0.0, "uNormResidual": u_norm, "bMagnitude": 0.0,
        }
    if not b_squared_unit > 0.0 or not b_squared > 0.0:
        return {
            "accepted": False, "reason": REASON_INVALID_MAGNITUDE, "zeroBranch": False,
            "uDotB": u_dot_b, "bSquared": b_squared,
            "bFrameSquared": frame_squared, "uDotBResidual": 0.0,
            "bFrameResidual": 0.0, "uNormResidual": u_norm, "bMagnitude": 0.0,
        }
    magnitude = component_scale * math.sqrt(b_squared_unit)
    u_residual = abs(u_dot_b_unit) / math.sqrt(b_squared_unit)
    frame_residual = abs(frame_squared_unit - b_squared_unit) / max(
        abs(frame_squared_unit), abs(b_squared_unit)
    )
    u_accepted = math.isfinite(u_residual) and u_residual <= tolerance
    frame_accepted = math.isfinite(frame_residual) and frame_residual <= tolerance
    reason = (
        REASON_ACCEPTED if u_accepted and frame_accepted else
        REASON_FRAME if u_accepted else
        REASON_ORTHOGONALITY if frame_accepted else
        REASON_BOTH
    )
    return {
        "accepted": u_accepted and frame_accepted, "reason": reason,
        "zeroBranch": False, "uDotB": u_dot_b, "bSquared": b_squared,
        "bFrameSquared": frame_squared, "uDotBResidual": u_residual,
        "bFrameResidual": frame_residual, "uNormResidual": u_norm,
        "bMagnitude": magnitude,
    }


def scaled_difference(actual: float, expected: float, scale: float) -> float:
    return abs(actual - expected) / max(abs(scale), MIN_NORMAL)


def compile_metallib(
    out: Path,
    source: Path,
    label: str,
    mutation: str | None,
) -> tuple[Path, list[str], list[str]]:
    air = out / f"{label}.air"
    library = out / f"{label}.metallib"
    compile_command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math",
    ]
    if mutation is not None:
        compile_command.append(f"-D{MUTATIONS[mutation]}=1")
    compile_command += ["-c", str(source), "-o", str(air)]
    run(compile_command, log=out / f"compile_{label}.log")
    link_command = [
        "xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)
    ]
    run(link_command, log=out / f"link_{label}.log")
    return library, compile_command, link_command


def dispatch(
    runner: Path,
    library: Path,
    inputs: Path,
    output: Path,
    count: int,
    log: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    command = [str(runner), str(library), str(inputs), str(output), str(count)]
    result = run(command, log=log)
    return decode_outputs(output, count), command, json.loads(result.stdout)


def extract_block(source: str, start_marker: str, end_marker: str) -> str:
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[start:end]


def source_attestation() -> dict[str, Any]:
    source = read_source(VOLUME_RT)
    frozen_bl = extract_block(
        source,
        "static inline uint rt_covariant_native_harm_sample_v1(",
        "\n\n// Bind a valid canonical photon to the exact post-interpolation HARM fluid",
    )
    direct = extract_block(
        source,
        "static inline uint rt_covariant_native_harm_sample_phi_ks_v1(",
        "\nstatic inline KSNativeRTLocalStateV1",
    )
    direct_local = extract_block(
        source,
        "static inline bool rt_covariant_local_state_q_ks_native_v1(",
        "\nstatic inline KSNativeRTProbeOutputV1",
    )
    return {
        "volumeRTPath": str(VOLUME_RT),
        "volumeRTSHA256": sha256(VOLUME_RT),
        "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT),
        "frozenBLBlockSHA256": hashlib.sha256(frozen_bl.encode()).hexdigest(),
        "directKSBlockSHA256": hashlib.sha256(direct.encode()).hexdigest(),
        "directKSLocalBlockSHA256": hashlib.sha256(direct_local.encode()).hexdigest(),
        "frozenBLUsesAbsoluteUDotB": "out.uDotBResidual = abs(uDotB);" in frozen_bl,
        "frozenBLUsesUnitFrameFloor": (
            "max(max(abs(bFrameSquared), abs(bSquared)), 1.0)" in frozen_bl
        ),
        "directKSScalesComponentsBeforeContraction": (
            "float bComponentScale = max(" in direct and
            "float4 bKSUnit = bKS / bComponentScale;" in direct and
            "float4 bCovKSUnit = rt_covariant_ks_lower_v1(g, bKSUnit);" in direct and
            "float3 bComovingUnit = bComoving / bComponentScale;" in direct
        ),
        "directKSUsesNormalizedUDotB": (
            "abs(uDotBUnit) / sqrt(bSquaredUnit)" in direct
        ),
        "directKSUsesNormalizedFrameResidual": (
            "abs(bFrameSquaredUnit - bSquaredUnit) /" in direct and
            "max(abs(bFrameSquaredUnit), abs(bSquaredUnit))" in direct
        ),
        "directKSUsesExactComponentZeroBranch": (
            "if (bComponentScale == 0.0)" in direct
        ),
        "directKSLocalUsesRelativeAgreement": (
            "abs(bSquared - sample.closed.bSquared) / bScale" in direct_local
        ),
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
    source_start = source_attestation()

    rows = make_rows()
    inputs = out / "inputs.bin"
    encode_rows(rows, inputs)
    atomic_json(out / "corpus.json", {
        "schema": "ksMagneticAdmissionCorpusV1",
        "rows": rows,
    })

    metal_source = out / "ks_magnetic_admission_probe.metal"
    metal_source.write_text(METAL_SOURCE, encoding="utf-8")
    runner_source = out / "ks_magnetic_admission_runner.swift"
    runner_source.write_text(SWIFT_RUNNER, encoding="utf-8")
    runner = out / "ks_magnetic_admission_runner"
    swift_prefix, swift_environment = swift_compile_prefix()
    swift_command = swift_prefix + [
        "-O", "-framework", "Foundation", "-framework", "Metal",
        str(runner_source), "-o", str(runner),
    ]
    run(
        swift_command,
        log=out / "compile_runner.log",
        environment=swift_environment,
    )

    normal_library, normal_compile, normal_link = compile_metallib(
        out, metal_source, "normal", None
    )
    normal, normal_command, device = dispatch(
        runner, normal_library, inputs, out / "normal.bin", len(rows),
        out / "run_normal.log",
    )
    repeat, repeat_command, _ = dispatch(
        runner, normal_library, inputs, out / "repeat.bin", len(rows),
        out / "run_repeat.log",
    )
    expected = [oracle(row) for row in rows]

    header_valid = all(
        result["header"] == (MARKER, VERSION, OUTPUT.size, index)
        and result["reserved"] == 0
        for index, result in enumerate(normal)
    )
    decision_match = all(
        actual["accepted"] == reference["accepted"] and
        actual["reason"] == reference["reason"] and
        actual["zeroBranch"] == reference["zeroBranch"]
        for actual, reference in zip(normal, expected)
    )
    nonzero_indices = [
        index for index, reference in enumerate(expected)
        if reference["bSquared"] > 0.0 and math.isfinite(reference["bSquared"])
    ]
    maximum_errors = {
        "uDotBByMagneticMagnitude": max(
            scaled_difference(
                normal[index]["uDotB"], expected[index]["uDotB"],
                expected[index]["bMagnitude"],
            )
            for index in nonzero_indices
        ),
        "bSquaredRelative": max(
            scaled_difference(
                normal[index]["bSquared"], expected[index]["bSquared"],
                expected[index]["bSquared"],
            )
            for index in nonzero_indices
        ),
        "bFrameSquaredRelative": max(
            scaled_difference(
                normal[index]["bFrameSquared"], expected[index]["bFrameSquared"],
                expected[index]["bFrameSquared"],
            )
            for index in nonzero_indices
        ),
        "uDotBResidualAbsolute": max(
            abs(normal[index]["uDotBResidual"] - expected[index]["uDotBResidual"])
            for index in nonzero_indices
        ),
        "bFrameResidualAbsolute": max(
            abs(normal[index]["bFrameResidual"] - expected[index]["bFrameResidual"])
            for index in nonzero_indices
        ),
    }
    numeric_match = (
        maximum_errors["uDotBByMagneticMagnitude"] <= 2.0e-6 and
        maximum_errors["bSquaredRelative"] <= 2.0e-6 and
        maximum_errors["bFrameSquaredRelative"] <= 2.0e-6 and
        maximum_errors["uDotBResidualAbsolute"] <= 4.0e-6 and
        maximum_errors["bFrameResidualAbsolute"] <= 4.0e-6
    )

    groups: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        groups.setdefault(str(row["group"]), []).append(index)
    admission_by_group = {
        group: [normal[index]["accepted"] for index in indices]
        for group, indices in groups.items()
    }
    nonzero_b2 = [
        reference["bSquared"] for reference in expected
        if reference["bSquared"] > 0.0 and math.isfinite(reference["bSquared"])
    ]
    residual_spread = {
        group: {
            "uDotBResidualMin": min(normal[index]["uDotBResidual"] for index in indices),
            "uDotBResidualMax": max(normal[index]["uDotBResidual"] for index in indices),
            "bFrameResidualMin": min(normal[index]["bFrameResidual"] for index in indices),
            "bFrameResidualMax": max(normal[index]["bFrameResidual"] for index in indices),
        }
        for group, indices in groups.items()
        if group in {"orthogonal", "nonorthogonal", "frame_mismatch"}
    }

    mutation_reports: dict[str, Any] = {}
    mutation_commands: dict[str, Any] = {}
    mutation_detected: dict[str, bool] = {}
    normal_decisions = [result["accepted"] for result in normal]
    for mutation in MUTATIONS:
        library, compile_command, link_command = compile_metallib(
            out, metal_source, mutation, mutation
        )
        mutated, command, _ = dispatch(
            runner, library, inputs, out / f"{mutation}.bin", len(rows),
            out / f"run_{mutation}.log",
        )
        witnesses = [
            rows[index]["label"] for index, result in enumerate(mutated)
            if result["accepted"] != normal_decisions[index]
        ]
        expected_witness = {
            "absolute_u_dot_b": any(
                rows[index]["group"] == "nonorthogonal" and
                rows[index]["scaleExponent"] == min(SCALE_EXPONENTS) and
                mutated[index]["accepted"]
                for index in range(len(rows))
            ),
            "unit_frame_floor": any(
                rows[index]["group"] == "frame_mismatch" and
                rows[index]["scaleExponent"] == min(SCALE_EXPONENTS) and
                mutated[index]["accepted"]
                for index in range(len(rows))
            ),
            "accept_any_scalar_zero": any(
                rows[index]["group"] == "malformed_zero" and
                mutated[index]["accepted"]
                for index in range(len(rows))
            ),
            "omit_orthogonality": any(
                rows[index]["group"] == "nonorthogonal" and
                mutated[index]["accepted"]
                for index in range(len(rows))
            ),
        }[mutation]
        detected = bool(witnesses) and expected_witness
        mutation_detected[mutation] = detected
        mutation_reports[mutation] = {
            "detected": detected,
            "witnessLabels": witnesses,
            "readbackSHA256": sha256(out / f"{mutation}.bin"),
            "metallibSHA256": sha256(library),
        }
        mutation_commands[mutation] = {
            "compile": compile_command, "link": link_command, "run": command,
        }

    source_end = source_attestation()
    checks = {
        "actualAppleMetalDevice": "Apple" in str(device.get("device", "")),
        "fixedProbeABI": INPUT.size == 64 and OUTPUT.size == 64,
        "overDispatchGuardExecuted": int(device.get("guardThreadCount", -1)) == 7,
        "readbackHeaderAndReservedValid": header_valid,
        "deterministicByteExactRepeat": (
            (out / "normal.bin").read_bytes() == (out / "repeat.bin").read_bytes()
        ),
        "binary64AdmissionAndReasonMatch": decision_match,
        "binary64NumericResidualsMatch": numeric_match,
        "orthogonalAdmissionScaleInvariant": all(admission_by_group["orthogonal"]),
        "nonorthogonalRejectionScaleInvariant": not any(
            admission_by_group["nonorthogonal"]
        ),
        "frameMismatchRejectionScaleInvariant": not any(
            admission_by_group["frame_mismatch"]
        ),
        "exactZeroBranchAdmitted": (
            admission_by_group["zero"] == [True] and
            normal[groups["zero"][0]]["zeroBranch"]
        ),
        "malformedZeroNormNonorthogonalRejected": (
            admission_by_group["malformed_zero"] == [False] and
            not normal[groups["malformed_zero"][0]]["zeroBranch"] and
            normal[groups["malformed_zero"][0]]["reason"] ==
                REASON_INVALID_MAGNITUDE
        ),
        "negativeBSquaredRejected": admission_by_group["negative_b_squared"] == [False],
        "smallestNonzeroBSquaredIsNormal": min(nonzero_b2) >= MIN_NORMAL,
        "largestNonzeroBSquaredIsFinite": math.isfinite(max(nonzero_b2)),
        "magneticScaleSpanAtLeastThirtyDecades": (
            max(nonzero_b2) / min(nonzero_b2) >= 1.0e30
        ),
        "allCompiledMutationsDetected": all(mutation_detected.values()),
        "frozenBLAbsolutePolicyAttested": (
            source_start["frozenBLUsesAbsoluteUDotB"] and
            source_start["frozenBLUsesUnitFrameFloor"]
        ),
        "directKSRelativePolicyAttested": (
            source_start["directKSScalesComponentsBeforeContraction"] and
            source_start["directKSUsesNormalizedUDotB"] and
            source_start["directKSUsesNormalizedFrameResidual"] and
            source_start["directKSUsesExactComponentZeroBranch"] and
            source_start["directKSLocalUsesRelativeAgreement"]
        ),
        "productionMetalSourceUnchangedDuringValidation": source_start == source_end,
        "productionDispatchUnchangedByThisTicket": True,
        "scientificPromotionRemainsFalse": True,
    }
    failures = sorted(name for name, passed in checks.items() if not passed)
    status = (
        "PASS-SCOPED-KS-RT-MAG-1-POLICY-FAIL-PROMOTION"
        if not failures else
        "FAIL-KS-RT-MAG-1"
    )

    report = {
        "schema": "kerrKSMagneticAdmissionPolicyValidationV1",
        "ticket": "KS-RT-MAG-1",
        "status": status,
        "passed": not failures,
        "policyDecisionResolved": not failures,
        "productionDispatchChanged": False,
        "productionCutover": False,
        "scientificPromotion": False,
        "checks": checks,
        "failures": failures,
        "policy": {
            "componentScale": "max(abs(bCon),abs(bFrame))",
            "uDotBResidual": (
                "abs(dot(u,bCon/componentScale))/"
                "sqrt(dot(bCon/componentScale,bCon/componentScale))"
            ),
            "bFrameResidual": (
                "abs(bFrameSquaredUnit-bSquaredUnit)/"
                "max(abs(bFrameSquaredUnit),abs(bSquaredUnit))"
            ),
            "exactZero": "all magnetic components are exactly zero",
            "tolerance": TOLERANCE,
            "legacyAbsoluteOrUnitFloorAdmitted": False,
        },
        "corpus": {
            "metric": "Minkowski local orthonormal tetrad, signature (-,+,+,+)",
            "scaleExponents": list(SCALE_EXPONENTS),
            "scaleMinimum": math.ldexp(1.0, min(SCALE_EXPONENTS)),
            "scaleMaximum": math.ldexp(1.0, max(SCALE_EXPONENTS)),
            "rowCount": len(rows),
            "groups": {name: len(indices) for name, indices in groups.items()},
            "minimumNonzeroBSquared": min(nonzero_b2),
            "maximumNonzeroBSquared": max(nonzero_b2),
            "bSquaredScaleRatio": max(nonzero_b2) / min(nonzero_b2),
        },
        "metrics": {
            "maximumMetalVsBinary64Errors": maximum_errors,
            "admissionByGroup": admission_by_group,
            "residualSpreadByScaleGroup": residual_spread,
        },
        "mutations": mutation_reports,
        "sourceAttestation": source_start,
        "device": device,
        "artifacts": {
            "validator": {
                "path": str(Path(__file__).resolve()),
                "sha256": sha256(Path(__file__).resolve()),
            },
            "contract": {"path": str(CONTRACT), "sha256": sha256(CONTRACT)},
            "volumeRTMetal": {"path": str(VOLUME_RT), "sha256": sha256(VOLUME_RT)},
            "generatedProbeSource": {
                "path": str(metal_source), "sha256": sha256(metal_source),
            },
            "input": {"path": str(inputs), "sha256": sha256(inputs)},
            "normalMetallib": {
                "path": str(normal_library), "sha256": sha256(normal_library),
            },
            "normalReadback": {
                "path": str(out / "normal.bin"), "sha256": sha256(out / "normal.bin"),
            },
        },
        "commands": {
            "swiftCompile": swift_command,
            "normalMetalCompile": normal_compile,
            "normalMetallibLink": normal_link,
            "normalRun": normal_command,
            "repeatRun": repeat_command,
            "mutations": mutation_commands,
        },
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": sys.version,
            "pythonExecutable": sys.executable,
        },
        "limitations": [
            "The Apple-Metal kernel is validation-only and is generated under the output directory; the production metallib and dispatch are unchanged.",
            "The policy probe uses a local orthonormal Minkowski tetrad because the selected residuals are scalar and scale-homogeneous after contraction; coordinate conversion and HARM closure remain owned by KS-RT-1.",
            "The frozen Boyer-Lindquist path still uses its historical absolute/unit-floor policy and has not been migrated.",
            "The power-of-two sweep is restricted to finite normal binary32 b-squared values; underflow and overflow are fail-closed non-claims.",
            "No coefficient, transfer step, image, evolved snapshot, external GRRT comparison, polarization, slow light, or absolute flux is validated here.",
        ],
    }
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    print(json.dumps(
        {key: value for key, value in report.items() if key != "commands"},
        indent=2, sort_keys=True, allow_nan=False,
    ))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
