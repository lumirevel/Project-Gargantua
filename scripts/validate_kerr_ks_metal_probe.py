#!/usr/bin/env python3
"""Validate the opt-in Cartesian Kerr-Schild primitive on an actual Apple GPU.

This is deliberately a diagnostic, PASS-SCOPED gate.  It compares the
repository Metal primitive with an independent binary64 Cartesian
Kerr-Schild oracle after every fixture value has first been rounded to the
binary32 buffer ABI.  Passing does not prove that the production ray tracer
uses this chart and is not a production-cutover attestation.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
PAIR_INPUTS = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_metal_probe")

KERNEL = "kerrKSCartesianPrimitiveProbeV1"
ENABLE_MACRO = "BH_ENABLE_KS_CARTESIAN_PRIMITIVE_PROBE"
MUTATION_MACRO = "BH_KS_METAL_PROBE_MUTATE_RHS"
PROBE_MARKER = 0x4B534B53  # ASCII-ish fixed bits "KSKS"
PROBE_VERSION = 1
FINITE_MASK = 0x7F
INPUT = struct.Struct("<16f")
OUTPUT = struct.Struct("<4I60f")

# Fixed before dispatch.  These are scaled absolute error bounds against the
# binary64 oracle evaluated at exact binary32 inputs, except for the explicit
# identity closure, which is an unscaled residual.  They are intentionally one
# table for all spins, p_T signs, and spatial domains.
TOLERANCES: Mapping[str, float] = {
    "metricScaledMax": 5.0e-5,
    "inverseMetricScaledMax": 5.0e-5,
    "productScaledMax": 8.0e-5,
    "metricInverseIdentityMaxAbs": 1.2e-4,
    "twoHamiltonianScaledMax": 1.2e-4,
    "rhsScaledMax": 3.5e-4,
    "recoveredRadiusScaledMax": 5.0e-5,
    "kerrSchildFScaledMax": 5.0e-5,
    "lDotPScaledMax": 8.0e-5,
    "oracleFiniteDifferenceRhsScaledMax": 2.0e-6,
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
guard input.count == count * 64 else { die("input stride is not 64 bytes") }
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
    name: "kerrKSCartesianPrimitiveProbeV1", constantValues: constants
) else { die("kerrKSCartesianPrimitiveProbeV1 is absent") }
let pipeline = try device.makeComputePipelineState(function: function)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: bytes, length: bytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(
          length: count * 256, options: .storageModeShared),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal buffer or command allocation failed")
}
memset(outputBuffer.contents(), 0, count * 256)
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
try Data(bytes: outputBuffer.contents(), count: count * 256).write(
    to: URL(fileURLWithPath: CommandLine.arguments[3])
)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rowCount": count,
    "inputStrideBytes": 64,
    "outputStrideBytes": 256,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def run(
    command: Sequence[str], *, cwd: Path = ROOT, log: Path,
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
    rows: list[dict[str, Any]] = []
    digest = hashlib.sha256()
    for item in relative:
        path = ROOT / item
        if not path.is_file() or path.is_symlink():
            raise ValidationError(f"source aggregate member is missing: {path}")
        file_hash = sha256_file(path)
        size = path.stat().st_size
        digest.update(
            item.encode("utf-8") + b"\0" + file_hash.encode("ascii") +
            b"\0" + str(size).encode("ascii") + b"\n"
        )
        rows.append({"path": item, "sha256": file_hash, "byteCount": size})
    return {
        "schema": "rendererProductPairSourceAggregateV1",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
        "sourceFileCount": len(rows),
        "sourceAggregateSHA256": digest.hexdigest(),
        "sourceList": str(PAIR_INPUTS),
        "sourceListSHA256": sha256_file(PAIR_INPUTS),
        "members": rows,
    }


def matmul(lhs: Sequence[float], rhs: Sequence[float]) -> list[float]:
    return [
        sum(lhs[4 * row + inner] * rhs[4 * inner + col] for inner in range(4))
        for row in range(4) for col in range(4)
    ]


def matvec(matrix: Sequence[float], vector: Sequence[float]) -> list[float]:
    return [
        sum(matrix[4 * row + col] * vector[col] for col in range(4))
        for row in range(4)
    ]


def outer(lhs: Sequence[float], rhs: Sequence[float]) -> list[float]:
    return [lhs[row] * rhs[col] for row in range(4) for col in range(4)]


def ks_geometry(
    x: float, y: float, z: float, spin: float, mass: float,
) -> dict[str, Any]:
    """Binary64 ingoing Cartesian Kerr-Schild metric and spatial derivatives."""
    rho2 = x * x + y * y + z * z
    a2 = spin * spin
    aa = rho2 - a2
    discriminant = math.hypot(aa, 2.0 * spin * z)
    if aa >= 0.0:
        r2 = 0.5 * (aa + discriminant)
    else:
        # Stable positive root of u^2-aa*u-a^2*z^2=0.  This is algebraically
        # equivalent to the direct root but does not subtract two nearly equal
        # binary64 values in the dedicated cancellation-root fixtures.
        r2 = 2.0 * (spin * z) ** 2 / (discriminant - aa)
    if not (r2 > 0.0 and discriminant > 0.0):
        raise ValidationError("oracle fixture reached the Kerr ring/branch singularity")
    radius = math.sqrt(r2)
    denominator = r2 + a2
    d_r2 = [
        x * (1.0 + aa / discriminant),
        y * (1.0 + aa / discriminant),
        z * (1.0 + (rho2 + a2) / discriminant),
    ]
    d_r = [0.5 * value / radius for value in d_r2]
    d_denominator = list(d_r2)
    d_big = [
        2.0 * r2 * d_r2[i] + (2.0 * a2 * z if i == 2 else 0.0)
        for i in range(3)
    ]
    big = r2 * r2 + a2 * z * z
    h = mass * radius * radius * radius / big
    d_h = [
        mass * (
            3.0 * radius * radius * d_r[i] * big -
            radius * radius * radius * d_big[i]
        ) / (big * big)
        for i in range(3)
    ]

    l_cov = [
        1.0,
        (radius * x + spin * y) / denominator,
        (radius * y - spin * x) / denominator,
        z / radius,
    ]
    d_l: list[list[float]] = []
    for axis in range(3):
        dx = 1.0 if axis == 0 else 0.0
        dy = 1.0 if axis == 1 else 0.0
        dz = 1.0 if axis == 2 else 0.0
        numerator_x = radius * x + spin * y
        numerator_y = radius * y - spin * x
        d_num_x = d_r[axis] * x + radius * dx + spin * dy
        d_num_y = d_r[axis] * y + radius * dy - spin * dx
        d_l.append([
            0.0,
            (d_num_x * denominator - numerator_x * d_denominator[axis]) /
            (denominator * denominator),
            (d_num_y * denominator - numerator_y * d_denominator[axis]) /
            (denominator * denominator),
            dz / radius - z * d_r[axis] / r2,
        ])

    eta_cov = [-1.0, 0.0, 0.0, 0.0,
               0.0, 1.0, 0.0, 0.0,
               0.0, 0.0, 1.0, 0.0,
               0.0, 0.0, 0.0, 1.0]
    l_contra = [-1.0, l_cov[1], l_cov[2], l_cov[3]]
    metric = [
        eta_cov[i] + 2.0 * h * outer(l_cov, l_cov)[i] for i in range(16)
    ]
    inverse = [
        eta_cov[i] - 2.0 * h * outer(l_contra, l_contra)[i]
        for i in range(16)
    ]
    inverse_derivatives: list[list[float]] = []
    for axis in range(3):
        dl_contra = list(d_l[axis])
        derivative: list[float] = []
        for row in range(4):
            for col in range(4):
                derivative.append(-2.0 * (
                    d_h[axis] * l_contra[row] * l_contra[col] +
                    h * dl_contra[row] * l_contra[col] +
                    h * l_contra[row] * dl_contra[col]
                ))
        inverse_derivatives.append(derivative)
    return {
        "radius": radius,
        "h": h,
        "lCov": l_cov,
        "metric": metric,
        "inverse": inverse,
        "inverseDerivatives": inverse_derivatives,
    }


def oracle(row: Sequence[float]) -> dict[str, Any]:
    _, x, y, z = row[0:4]
    momentum = list(row[4:8])
    spin, mass = row[8:10]
    geometry = ks_geometry(x, y, z, spin, mass)
    inverse = geometry["inverse"]
    dx = matvec(inverse, momentum)
    dp = [0.0]
    for derivative in geometry["inverseDerivatives"]:
        contraction = sum(
            momentum[mu] * derivative[4 * mu + nu] * momentum[nu]
            for mu in range(4) for nu in range(4)
        )
        dp.append(-0.5 * contraction)
    two_hamiltonian = sum(
        momentum[mu] * inverse[4 * mu + nu] * momentum[nu]
        for mu in range(4) for nu in range(4)
    )
    l_dot_p = -momentum[0] + sum(
        geometry["lCov"][index] * momentum[index]
        for index in range(1, 4)
    )
    return {
        "metric": geometry["metric"],
        "inverse": inverse,
        "product": matmul(geometry["metric"], inverse),
        "rhs": dx + dp,
        "twoHamiltonian": two_hamiltonian,
        "radiusRecovered": geometry["radius"],
        "kerrSchildF": 2.0 * geometry["h"],
        "lDotP": l_dot_p,
    }


def finite_difference_rhs(row: Sequence[float]) -> list[float]:
    momentum = list(row[4:8])
    center = oracle(row)
    dx = matvec(center["inverse"], momentum)
    dp = [0.0]
    for coordinate in (1, 2, 3):
        scale = max(1.0, abs(row[coordinate]))
        step = 2.0e-5 * scale
        plus = list(row)
        minus = list(row)
        plus[coordinate] += step
        minus[coordinate] -= step
        plus_h = oracle(plus)["twoHamiltonian"]
        minus_h = oracle(minus)["twoHamiltonian"]
        dp.append(-0.5 * (plus_h - minus_h) / (2.0 * step))
    return dx + dp


def oblate_xyz(radius: float, theta: float, phi: float, spin: float) -> tuple[float, float, float]:
    cylindrical = math.sqrt(radius * radius + spin * spin) * math.sin(theta)
    return cylindrical * math.cos(phi), cylindrical * math.sin(phi), radius * math.cos(theta)


def make_fixture() -> tuple[list[tuple[float, ...]], list[dict[str, Any]]]:
    rows: list[tuple[float, ...]] = []
    labels: list[dict[str, Any]] = []
    spins = (0.0, -0.5, 0.5, -0.9, 0.9, -0.998, 0.998)
    p_t_values = (1.0, 0.0, -1.0)
    for spin in spins:
        horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        domains = (
            ("equator", 6.0, math.pi / 2.0, 0.37, (0.37, -0.41, 0.23)),
            ("near-axis", 4.5, 1.0e-3, -0.91, (0.31, -0.27, 0.53)),
            ("near-horizon", horizon * (1.0 + 2.0 ** -11), 1.13, 2.17,
             (0.71, -0.19, 0.29)),
        )
        for domain, radius, theta, phi, spatial_momentum in domains:
            x, y, z = oblate_xyz(radius, theta, phi, spin)
            for p_t in p_t_values:
                raw = (
                    -0.125, x, y, z,
                    p_t, *spatial_momentum,
                    spin, 1.0,
                    0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                )
                rounded = tuple(f32(value) for value in raw)
                rows.append(rounded)
                labels.append({
                    "spin": rounded[8],
                    "domain": domain,
                    "pT": rounded[4],
                    "nominalRadius": radius,
                    "outerHorizonRadius": horizon,
                })
        if abs(spin) > 0.997:
            # This local point is inside the outer horizon but away from the
            # ring.  It exists only to exercise the stable B<0 radius root;
            # it is not represented as a production camera/ray claim.
            domain = "cancellation-root"
            radius, theta, phi = 0.18, 0.62, -1.27
            spatial_momentum = (0.19, 0.61, -0.37)
            x, y, z = oblate_xyz(radius, theta, phi, spin)
            for p_t in p_t_values:
                raw = (
                    0.25, x, y, z,
                    p_t, *spatial_momentum,
                    spin, 1.0,
                    0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                )
                rounded = tuple(f32(value) for value in raw)
                rows.append(rounded)
                labels.append({
                    "spin": rounded[8],
                    "domain": domain,
                    "pT": rounded[4],
                    "nominalRadius": radius,
                    "outerHorizonRadius": horizon,
                    "localDiagnosticInsideOuterHorizon": True,
                })
    return rows, labels


def write_fixture(path: Path, rows: Sequence[Sequence[float]]) -> None:
    payload = bytearray()
    for row in rows:
        if len(row) != 16 or any(not math.isfinite(value) for value in row):
            raise ValidationError("fixture row violates the finite 16-float ABI")
        payload += INPUT.pack(*row)
    path.write_bytes(payload)


def decode(path: Path, count: int) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    if len(raw) != count * OUTPUT.size:
        raise ValidationError(
            f"output ABI mismatch: {len(raw)} bytes for {count} rows"
        )
    result: list[dict[str, Any]] = []
    for index in range(count):
        values = OUTPUT.unpack_from(raw, index * OUTPUT.size)
        floats = list(values[4:])
        result.append({
            "header": list(values[:4]),
            "metric": floats[0:16],
            "inverse": floats[16:32],
            "product": floats[32:48],
            "rhs": floats[48:56],
            "twoHamiltonian": floats[56],
            "recoveredRadius": floats[57],
            "kerrSchildF": floats[58],
            "lDotP": floats[59],
        })
    return result


def maximum_absolute(lhs: Iterable[float], rhs: Iterable[float]) -> float:
    return max(abs(a - b) for a, b in zip(lhs, rhs))


def maximum_scaled(lhs: Iterable[float], rhs: Iterable[float]) -> float:
    return max(abs(a - b) / max(1.0, abs(b)) for a, b in zip(lhs, rhs))


def verify(
    actual: Sequence[Mapping[str, Any]],
    references: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, bool], list[dict[str, Any]]]:
    identity = [1.0 if row == col else 0.0 for row in range(4) for col in range(4)]
    row_metrics: list[dict[str, Any]] = []
    for index, (gpu, cpu) in enumerate(zip(actual, references)):
        numeric = (
            list(gpu["metric"]) + list(gpu["inverse"]) +
            list(gpu["product"]) + list(gpu["rhs"]) +
            [float(gpu["twoHamiltonian"]), float(gpu["recoveredRadius"]),
             float(gpu["kerrSchildF"]), float(gpu["lDotP"])]
        )
        row_metrics.append({
            "index": index,
            "headerValid": gpu["header"] == [PROBE_MARKER, PROBE_VERSION, index, FINITE_MASK],
            "allNumericFinite": all(math.isfinite(float(value)) for value in numeric),
            "metricScaled": maximum_scaled(gpu["metric"], cpu["metric"]),
            "inverseMetricScaled": maximum_scaled(gpu["inverse"], cpu["inverse"]),
            "productScaled": maximum_scaled(gpu["product"], cpu["product"]),
            "identityMaxAbs": maximum_absolute(gpu["product"], identity),
            "twoHamiltonianScaled": maximum_scaled(
                [float(gpu["twoHamiltonian"])], [float(cpu["twoHamiltonian"])]
            ),
            "rhsScaled": maximum_scaled(gpu["rhs"], cpu["rhs"]),
            "recoveredRadiusScaled": maximum_scaled(
                [float(gpu["recoveredRadius"])], [float(cpu["radiusRecovered"])]
            ),
            "kerrSchildFScaled": maximum_scaled(
                [float(gpu["kerrSchildF"])], [float(cpu["kerrSchildF"])]
            ),
            "lDotPScaled": maximum_scaled(
                [float(gpu["lDotP"])], [float(cpu["lDotP"])]
            ),
        })
    metrics = {
        "rowCount": len(row_metrics),
        "validHeaderCount": sum(row["headerValid"] for row in row_metrics),
        "finiteRowCount": sum(row["allNumericFinite"] for row in row_metrics),
        "metricScaledMaximum": max(row["metricScaled"] for row in row_metrics),
        "inverseMetricScaledMaximum": max(row["inverseMetricScaled"] for row in row_metrics),
        "productScaledMaximum": max(row["productScaled"] for row in row_metrics),
        "metricInverseIdentityMaximumAbsolute": max(row["identityMaxAbs"] for row in row_metrics),
        "twoHamiltonianScaledMaximum": max(row["twoHamiltonianScaled"] for row in row_metrics),
        "rhsScaledMaximum": max(row["rhsScaled"] for row in row_metrics),
        "recoveredRadiusScaledMaximum": max(row["recoveredRadiusScaled"] for row in row_metrics),
        "kerrSchildFScaledMaximum": max(row["kerrSchildFScaled"] for row in row_metrics),
        "lDotPScaledMaximum": max(row["lDotPScaled"] for row in row_metrics),
    }
    checks = {
        "actualKernelMarkerAndIndexValid": metrics["validHeaderCount"] == len(row_metrics),
        "allMetalOutputsFinite": metrics["finiteRowCount"] == len(row_metrics),
        "metricMatchesBinary64Oracle": metrics["metricScaledMaximum"] <= TOLERANCES["metricScaledMax"],
        "inverseMetricMatchesBinary64Oracle": metrics["inverseMetricScaledMaximum"] <= TOLERANCES["inverseMetricScaledMax"],
        "metricInverseProductMatchesBinary64Oracle": metrics["productScaledMaximum"] <= TOLERANCES["productScaledMax"],
        "metricInverseClosesIdentity": metrics["metricInverseIdentityMaximumAbsolute"] <= TOLERANCES["metricInverseIdentityMaxAbs"],
        "twoHamiltonianMatchesBinary64Oracle": metrics["twoHamiltonianScaledMaximum"] <= TOLERANCES["twoHamiltonianScaledMax"],
        "hamiltonianRhsMatchesBinary64Oracle": metrics["rhsScaledMaximum"] <= TOLERANCES["rhsScaledMax"],
        "recoveredRadiusMatchesBinary64Oracle": metrics["recoveredRadiusScaledMaximum"] <= TOLERANCES["recoveredRadiusScaledMax"],
        "kerrSchildFMatchesBinary64Oracle": metrics["kerrSchildFScaledMaximum"] <= TOLERANCES["kerrSchildFScaledMax"],
        "lDotPMatchesBinary64Oracle": metrics["lDotPScaledMaximum"] <= TOLERANCES["lDotPScaledMax"],
    }
    return metrics, checks, row_metrics


def compile_runner(out: Path) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "kerr_ks_probe_runner.swift"
    binary = out / "kerr_ks_probe_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    arm64_capability = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
        text=True, capture_output=True, check=False,
    ).stdout.strip()
    target_architecture = "arm64" if arm64_capability == "1" else "x86_64"
    target = f"{target_architecture}-apple-macosx14.0"
    prefix, environment = swift_compile_prefix()
    command = prefix + [
        "-O", "-target", target,
        str(source), "-framework", "Foundation", "-framework", "Metal",
        "-o", str(binary),
    ]
    run(command, log=out / "swift_compile.log", environment=environment)
    file_description = run(
        ["/usr/bin/file", str(binary)], log=out / "runner_file.log"
    ).stdout.strip()
    lipo_architectures = run(
        ["/usr/bin/lipo", "-archs", str(binary)], log=out / "runner_lipo.log"
    ).stdout.strip().split()
    return binary, command, {
        "source": str(source), "sourceSHA256": sha256_file(source),
        "binary": str(binary), "binarySHA256": sha256_file(binary),
        "hardwareArm64Capability": arm64_capability,
        "targetArchitecture": target_architecture,
        "fileDescription": file_description,
        "lipoArchitectures": lipo_architectures,
    }


def compile_metallib(
    out: Path, label: str, mutation: bool,
) -> tuple[Path, list[str], list[str]]:
    air = out / f"kerr_ks_{label}.air"
    library = out / f"kerr_ks_{label}.metallib"
    command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math", f"-D{ENABLE_MACRO}=1",
    ]
    if mutation:
        command.append(f"-D{MUTATION_MACRO}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, log=out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)]
    run(link, log=out / f"metallib_{label}.log")
    return library, command, link


def dispatch(
    runner: Path, library: Path, inputs: Path, output: Path, count: int,
    log: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    command = [str(runner), str(library), str(inputs), str(output), str(count)]
    completed = run(command, log=log)
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    return decode(output, count), command, summary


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
    probe_sources = gr_source + "\n" + volume_source
    source_contract = {
        "primitiveLocatedInGRMath": all(
            token in gr_source for token in (
                "kerr_ks_cartesian_radius", "kerr_ks_cartesian_geometry",
                "kerr_ks_cartesian_metric", "kerr_ks_cartesian_two_hamiltonian",
                "kerr_ks_cartesian_rhs",
            )
        ),
        "diagnosticKernelPresent": KERNEL in probe_sources,
        "kernelOptInGuardPresent": ENABLE_MACRO in probe_sources,
        "compiledMutationGuardPresent": MUTATION_MACRO in probe_sources,
        "inputAndOutputStridesFixed": all(
            token in probe_sources
            for token in (
                "KerrKSCartesianProbeInputV1", "KerrKSCartesianProbeOutputV1"
            )
        ),
    }
    if not all(source_contract.values()):
        raise ValidationError(f"Kerr-Schild probe source contract failed: {source_contract}")

    rows, labels = make_fixture()
    inputs = out / "fixture_float32.bin"
    write_fixture(inputs, rows)
    references = [oracle(row) for row in rows]

    finite_difference_rows: list[float] = []
    for row, reference in zip(rows, references):
        finite_difference_rows.append(maximum_scaled(
            finite_difference_rhs(row), reference["rhs"]
        ))
    finite_difference_maximum = max(finite_difference_rows)

    metal_version = run(
        ["xcrun", "-sdk", "macosx", "metal", "--version"],
        log=out / "metal_version.log",
    ).stdout.strip()
    metallib_version = run(
        ["xcrun", "-sdk", "macosx", "metallib", "--version"],
        log=out / "metallib_version.log",
    ).stdout.strip()
    runner, swift_command, runner_artifacts = compile_runner(out)
    normal_library, normal_compile, normal_link = compile_metallib(out, "normal", False)
    mutation_library, mutation_compile, mutation_link = compile_metallib(out, "mutated", True)

    normal_path = out / "normal.bin"
    normal, normal_run, device = dispatch(
        runner, normal_library, inputs, normal_path, len(rows), out / "run_normal.log"
    )
    repeat_path = out / "normal_repeat.bin"
    repeated, repeat_run, repeat_device = dispatch(
        runner, normal_library, inputs, repeat_path, len(rows), out / "run_normal_repeat.log"
    )
    mutation_path = out / "mutated.bin"
    mutated, mutation_run, mutation_device = dispatch(
        runner, mutation_library, inputs, mutation_path, len(rows), out / "run_mutated.log"
    )

    metrics, numeric_checks, row_metrics = verify(normal, references)
    repeated_metrics, repeated_checks, _ = verify(repeated, references)
    mutation_metrics, mutation_checks, _ = verify(mutated, references)

    tampered_path = out / "tampered_readback.bin"
    tampered_bytes = bytearray(normal_path.read_bytes())
    tampered_bytes[0] ^= 0x01
    tampered_path.write_bytes(tampered_bytes)
    tampered_metrics, tampered_checks, _ = verify(decode(tampered_path, len(rows)), references)

    source_after = source_aggregate()
    spins = sorted({float(label["spin"]) for label in labels})
    domains = sorted({str(label["domain"]) for label in labels})
    p_t_values = sorted({float(label["pT"]) for label in labels})
    safe_precise = all(
        "-fno-fast-math" in command and "-ffast-math" not in command
        for command in (normal_compile, mutation_compile)
    )
    checks: dict[str, bool] = {
        **numeric_checks,
        "binary64OracleAnalyticRhsMatchesFiniteDifference": (
            finite_difference_maximum <= TOLERANCES["oracleFiniteDifferenceRhsScaledMax"]
        ),
        "fixtureCoversRequiredSignedSpinSet": spins == [-0.9980000257492065, -0.8999999761581421, -0.5, 0.0, 0.5, 0.8999999761581421, 0.9980000257492065],
        "fixtureCoversEquatorNearAxisNearHorizon": {
            "equator", "near-axis", "near-horizon"
        }.issubset(domains),
        "fixtureExercisesStableNegativeBRadiusRoot": (
            sum(label["domain"] == "cancellation-root" for label in labels) == 6
        ),
        "fixtureCoversPositiveZeroNegativePT": p_t_values == [-1.0, 0.0, 1.0],
        "fixtureInputsAreExactBinary32BeforeOracle": inputs.stat().st_size == len(rows) * INPUT.size,
        "actualMetalRunnerReportedABI": (
            int(device.get("rowCount", -1)) == len(rows) and
            int(device.get("inputStrideBytes", -1)) == INPUT.size and
            int(device.get("outputStrideBytes", -1)) == OUTPUT.size
        ),
        "runnerIsNativeAppleSiliconArm64": (
            runner_artifacts["hardwareArm64Capability"] == "1" and
            runner_artifacts["targetArchitecture"] == "arm64" and
            runner_artifacts["lipoArchitectures"] == ["arm64"] and
            "arm64" in str(runner_artifacts["fileDescription"])
        ),
        "normalDispatchIsByteDeterministic": normal_path.read_bytes() == repeat_path.read_bytes(),
        "normalRepeatAlsoPasses": all(repeated_checks.values()),
        "compiledRhsMutationChangesReadback": normal_path.read_bytes() != mutation_path.read_bytes(),
        "compiledRhsMutationIsRejectedByOracleGate": not all(mutation_checks.values()),
        "tamperedReadbackHashChanges": sha256_file(normal_path) != sha256_file(tampered_path),
        "tamperedReadbackIsRejectedByHeaderGate": not all(tampered_checks.values()),
        "safePreciseMetalCompileRequested": safe_precise,
        "rendererSourceAggregateStableDuringValidation": source_before == source_after,
        "sourceContractComplete": all(source_contract.values()),
        "productionCutoverNotClaimed": True,
    }
    failures = sorted(name for name, passed in checks.items() if not passed)
    report = {
        "schema": "kerrKSActualMetalProbeValidationV1",
        "status": "PASS-SCOPED" if not failures else "FAIL-RUN",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "productionCutoverProven": False,
        "scope": (
            "actual Apple-GPU binary32 readback of an opt-in Cartesian ingoing "
            "Kerr-Schild metric/inverse/Hamiltonian-RHS primitive against an "
            "independent binary64 oracle evaluated at exact float32 ABI inputs"
        ),
        "checks": checks,
        "failures": failures,
        "fixedTolerancePolicy": {
            "values": dict(TOLERANCES),
            "normalization": "abs(gpu-cpu)/max(1,abs(cpu)); identity is unscaled max abs",
            "declaredBeforeDispatch": True,
            "oneTableForAllDomains": True,
        },
        "fixture": {
            "rowCount": len(rows),
            "spinsAfterFloat32Rounding": spins,
            "domains": domains,
            "pTValues": p_t_values,
            "coverageDesign": (
                "base 7 signed-spin values x 3 required spatial domains x 3 p_T signs, "
                "plus signed a=+/-0.998 cancellation-root points x 3 p_T signs"
            ),
            "inputSemantics": "xKS=(t,x,y,z), pCov=(p_T,p_x,p_y,p_z), a, M, six zero reserved floats",
            "covectorDomain": (
                "arbitrary finite covectors chosen to exercise Hamiltonian algebra; "
                "they are not asserted to be null rays, and 2H is compared rather than forced to zero"
            ),
            "labels": labels,
        },
        "metrics": metrics,
        "oracleSelfCheck": {
            "method": "centered binary64 finite difference of 2H for dp_i versus analytic metric derivative",
            "maximumScaledRhsDifference": finite_difference_maximum,
            "perRowMaximumScaledRhsDifference": finite_difference_rows,
        },
        "negativeControls": {
            "compiledMutation": {
                "macro": MUTATION_MACRO,
                "metrics": mutation_metrics,
                "checksThatStillPass": sorted(name for name, passed in mutation_checks.items() if passed),
                "checksRejected": sorted(name for name, passed in mutation_checks.items() if not passed),
            },
            "readbackBitTamper": {
                "byteOffset": 0,
                "xorMask": 1,
                "metrics": tampered_metrics,
                "checksRejected": sorted(name for name, passed in tampered_checks.items() if not passed),
            },
        },
        "diagnosticProbeABI": {
            "kernel": KERNEL,
            "version": PROBE_VERSION,
            "markerHex": f"0x{PROBE_MARKER:08x}",
            "finiteMaskHex": f"0x{FINITE_MASK:08x}",
            "inputStrideBytes": INPUT.size,
            "outputStrideBytes": OUTPUT.size,
            "productionPackedABIChanged": False,
        },
        "sourceContract": source_contract,
        "rendererProductPairSource": {
            key: value for key, value in source_after.items() if key != "members"
        },
        "sourceMembers": source_after["members"],
        "device": device,
        "repeatDevice": repeat_device,
        "mutationDevice": mutation_device,
        "compiler": {
            "metalMathMode": "safe-precise",
            "metalVersion": metal_version,
            "metallibVersion": metallib_version,
            "normalCompileFlags": normal_compile,
            "mutationCompileFlags": mutation_compile,
        },
        "artifacts": {
            "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256_file(Path(__file__).resolve())},
            "integralMetal": {"path": str(INTEGRAL), "sha256": sha256_file(INTEGRAL)},
            "grMathMetal": {"path": str(GR_MATH), "sha256": sha256_file(GR_MATH)},
            "volumeRTMetal": {"path": str(VOLUME_RT), "sha256": sha256_file(VOLUME_RT)},
            "runner": runner_artifacts,
            "fixture": {"path": str(inputs), "sha256": sha256_file(inputs)},
            "normalMetallib": {"path": str(normal_library), "sha256": sha256_file(normal_library)},
            "mutationMetallib": {"path": str(mutation_library), "sha256": sha256_file(mutation_library)},
            "normalReadback": {"path": str(normal_path), "sha256": sha256_file(normal_path)},
            "repeatReadback": {"path": str(repeat_path), "sha256": sha256_file(repeat_path)},
            "mutationReadback": {"path": str(mutation_path), "sha256": sha256_file(mutation_path)},
            "tamperedReadback": {"path": str(tampered_path), "sha256": sha256_file(tampered_path)},
        },
        "commands": {
            "swiftCompile": swift_command,
            "normalMetalCompile": normal_compile,
            "normalMetallibLink": normal_link,
            "mutationMetalCompile": mutation_compile,
            "mutationMetallibLink": mutation_link,
            "normalRun": normal_run,
            "repeatRun": repeat_run,
            "mutationRun": mutation_run,
        },
        "rowMetrics": row_metrics,
        "limitations": [
            "The kernel is opt-in diagnostic code and this report proves no production call-chain use or cutover.",
            "The fixture contains arbitrary finite covectors, including p_T=0, and validates local Hamiltonian algebra rather than a null-ray launch contract.",
            "The fixture validates one Hamiltonian RHS evaluation, not integrated trajectory convergence or terminal classification.",
            "Agreement is bounded binary32 agreement, not mathematical exactness and not an external-code benchmark.",
            "No radiative transfer, disk model, observer tetrad, sensor, slow-light, or horizon-crossing image is validated here.",
        ],
        "environment": {"platform": platform.platform(), "python": sys.version},
        "reportContentDigestExcludingSelf": "",
    }
    report["reportContentDigestExcludingSelf"] = canonical_sha256(report)
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    print(json.dumps({
        "status": report["status"],
        "rowCount": len(rows),
        "device": device.get("device"),
        "maximumIdentityResidual": metrics["metricInverseIdentityMaximumAbsolute"],
        "maximumRhsScaledError": metrics["rhsScaledMaximum"],
        "failures": failures,
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
    }, indent=2, sort_keys=True))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(2)
