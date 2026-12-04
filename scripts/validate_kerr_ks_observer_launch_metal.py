#!/usr/bin/env python3
"""Actual Apple-Metal gate for the validation-only KS observer launch.

The GPU consumes an already constructed Cartesian ingoing Kerr--Schild
observer event/tetrad, validates it, and performs the zero-aperture launch.
Every valid readback lane is compared with an independent binary64 evaluation
of the exact float32 ABI input.  This is deliberately PASS-SCOPED evidence:
it neither constructs/transports a worldline nor changes renderer dispatch.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_source_files

import argparse
import copy
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import validate_kerr_ks_observer_launch_reference as reference
from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
PAIR_INPUTS = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
CONTRACT = ROOT / "docs" / "realism" / "kerr_ks_observer_launch_contract_v1.md"
CPU_ORACLE = ROOT / "scripts" / "validate_kerr_ks_observer_launch_reference.py"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_observer_launch_metal")

KERNEL = "kerrKSObserverLaunchProbeV1"
ENABLE = "BH_ENABLE_KS_OBSERVER_LAUNCH_PROBE"
INPUT = struct.Struct("<8I56f")
OUTPUT = struct.Struct("<4I60f4I12f")
INPUT_BYTES = 256
OUTPUT_BYTES = 320
VERSION = 1
OBSERVER_VERSION = 2
OBSERVER_BYTES = 128
FLOAT32_EPSILON = 2.0**-23
FLOAT32_MIN_NORMAL = 2.0**-126

# Declared before dispatch.  These are operation-count budgets, not fitted
# multiples of an observed maximum.  The kernel's acceptance tolerances are
# additionally bounded by 1e-4 and cannot be widened by an input record.
INPUT_TOLERANCES = (6.0e-5, 8.0e-5, 6.0e-5, 2.0e-6)
CAPS: Mapping[str, float] = {
    "eventExact": 0.0,
    "directionScaled": 96.0 * FLOAT32_EPSILON,
    "metricScaled": 128.0 * FLOAT32_EPSILON,
    "launchScaled": 256.0 * FLOAT32_EPSILON,
    "diagnosticScaled": 512.0 * FLOAT32_EPSILON,
    "gramAbsolute": 6.0e-5,
    "normalizedNull": 512.0 * FLOAT32_EPSILON,
    "normalizedObserverEnergy": 256.0 * FLOAT32_EPSILON,
    "normalizedRaiseLower": 256.0 * FLOAT32_EPSILON,
    "diagnosticSelfConsistency": 512.0 * FLOAT32_EPSILON,
    "metricInverseIdentity": 256.0 * FLOAT32_EPSILON,
    "affineHomogeneity": 384.0 * FLOAT32_EPSILON,
}

MUTANTS: Mapping[str, str] = {
    "euclidean_tetrad": "BH_KS_OBSERVER_LAUNCH_MUTATE_EUCLIDEAN_TETRAD",
    "future_ray": "BH_KS_OBSERVER_LAUNCH_MUTATE_FUTURE_RAY",
    "inverse_lower": "BH_KS_OBSERVER_LAUNCH_MUTATE_INVERSE_LOWER",
    "absolute_pt": "BH_KS_OBSERVER_LAUNCH_MUTATE_ABS_PT",
    "positive_pt_floor": "BH_KS_OBSERVER_LAUNCH_MUTATE_POSITIVE_PT_FLOOR",
    "event_time_zero": "BH_KS_OBSERVER_LAUNCH_MUTATE_EVENT_T_ZERO",
    "absolute_spin": "BH_KS_OBSERVER_LAUNCH_MUTATE_ABSOLUTE_SPIN",
    "reverse_direction": "BH_KS_OBSERVER_LAUNCH_MUTATE_REVERSE_DIRECTION",
    "postlaunch_rescale": "BH_KS_OBSERVER_LAUNCH_MUTATE_POSTLAUNCH_RESCALE",
    "wrong_pphi": "BH_KS_OBSERVER_LAUNCH_MUTATE_PPHI_PLUS",
    "force_unit_omega": "BH_KS_OBSERVER_LAUNCH_MUTATE_FORCE_UNIT_OMEGA",
    "ignore_observer_motion": "BH_KS_OBSERVER_LAUNCH_MUTATE_IGNORE_OBSERVER_MOTION",
}


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8)); exit(2)
}
guard CommandLine.arguments.count == 8 else {
    die("usage: runner METALLIB INPUT OUTPUT INPUT_COUNT ROW_COUNT DISPATCH_COUNT EXPECT_KERNEL")
}
guard let inputCount = Int(CommandLine.arguments[4]), inputCount > 0,
      let rowCountInt = Int(CommandLine.arguments[5]), rowCountInt >= 0,
      let dispatchCount = Int(CommandLine.arguments[6]), dispatchCount > 0,
      let expectKernel = Int(CommandLine.arguments[7]),
      rowCountInt <= inputCount else { die("invalid counts") }
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
guard input.count == inputCount * 256 else { die("input stride is not 256 bytes") }
guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
let constants = MTLFunctionConstantValues()
var metric: Int32 = 1
var physics: UInt32 = 0, visible: UInt32 = 0, debugOff: UInt32 = 1
var weight: UInt32 = 0, emission: UInt32 = 0, covariant: UInt32 = 0
constants.setConstantValue(&metric, type: .int, index: 0)
constants.setConstantValue(&physics, type: .uint, index: 1)
constants.setConstantValue(&visible, type: .uint, index: 2)
constants.setConstantValue(&debugOff, type: .uint, index: 3)
constants.setConstantValue(&weight, type: .uint, index: 4)
constants.setConstantValue(&emission, type: .uint, index: 5)
constants.setConstantValue(&covariant, type: .uint, index: 6)
let function = try? library.makeFunction(name: "kerrKSObserverLaunchProbeV1",
                                         constantValues: constants)
if expectKernel == 0 {
    if function != nil { die("observer kernel unexpectedly present") }
    let summary: [String: Any] = ["kernelAbsent": true, "device": device.name]
    let data = try JSONSerialization.data(withJSONObject: summary, options: [.sortedKeys])
    FileHandle.standardOutput.write(data); FileHandle.standardOutput.write(Data("\n".utf8)); exit(0)
}
guard let function else { die("observer launch probe kernel absent") }
let pipeline = try device.makeComputePipelineState(function: function)
let outputSlots = max(inputCount, dispatchCount)
let sentinel: UInt8 = 0xA5
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(bytes: bytes, length: bytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(length: outputSlots * 320, options: .storageModeShared),
      let command = queue.makeCommandBuffer(), let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), Int32(sentinel), outputSlots * 320)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(inputBuffer, offset: 0, index: 0)
encoder.setBuffer(outputBuffer, offset: 0, index: 1)
var rowCount = UInt32(rowCountInt)
encoder.setBytes(&rowCount, length: MemoryLayout<UInt32>.stride, index: 2)
let width = min(dispatchCount, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(MTLSize(width: dispatchCount, height: 1, depth: 1),
                        threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
encoder.endEncoding(); command.commit(); command.waitUntilCompleted()
guard command.status == .completed else { die("Metal command failed: \(String(describing: command.error))") }
try Data(bytes: outputBuffer.contents(), count: outputSlots * 320).write(
    to: URL(fileURLWithPath: CommandLine.arguments[3]))
let summary: [String: Any] = ["device": device.name, "registryID": String(device.registryID),
    "inputCount": inputCount, "rowCount": rowCountInt, "dispatchCount": dispatchCount,
    "outputSlots": outputSlots, "sentinel": Int(sentinel),
    "threadExecutionWidth": pipeline.threadExecutionWidth]
let data = try JSONSerialization.data(withJSONObject: summary, options: [.sortedKeys])
FileHandle.standardOutput.write(data); FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def f32s(values: Iterable[float]) -> tuple[float, ...]:
    return tuple(f32(value) for value in values)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def max_abs(values: Iterable[float]) -> float:
    return max((abs(value) for value in values), default=0.0)


def scaled_error(actual: Sequence[float], expected: Sequence[float], scale: float | None = None) -> float:
    denominator = scale if scale is not None else max(max_abs(expected), FLOAT32_MIN_NORMAL)
    return max_abs(actual[index] - expected[index] for index in range(len(expected))) / max(
        denominator, FLOAT32_MIN_NORMAL
    )


def determinant4(matrix: Sequence[Sequence[float]]) -> float:
    return reference.determinant4(matrix)


def source_aggregate() -> dict[str, Any]:
    prefix = "$(SRCROOT)/"
    entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    relative = [line[len(prefix):] for line in entries if line.startswith(prefix)]
    if len(relative) != len(entries) or relative != sorted(set(relative)):
        raise ValidationError("noncanonical renderer source list")
    digest = hashlib.sha256()
    members: list[dict[str, Any]] = []
    for item in relative:
        path = ROOT / item
        file_hash = sha256(path)
        size = path.stat().st_size
        digest.update(item.encode() + b"\0" + file_hash.encode() + b"\0" + str(size).encode() + b"\n")
        members.append({"path": item, "sha256": file_hash, "byteCount": size})
    return {"sourceAggregateSHA256": digest.hexdigest(), "members": members,
            "sourceListSHA256": sha256(PAIR_INPUTS)}


def run(command: Sequence[str], *, log: Path,
        environment: Mapping[str, str] | None = None,
        expect_success: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    xcode = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode.is_dir():
        env["DEVELOPER_DIR"] = str(xcode)
    if environment:
        env.update(environment)
    completed = subprocess.run(list(command), cwd=ROOT, env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    log.write_text(completed.stdout, encoding="utf-8")
    if expect_success and completed.returncode != 0:
        raise ValidationError(f"command failed ({completed.returncode}): {' '.join(command)}\n{completed.stdout}")
    return completed


def matrix_rows(geometry: reference.Geometry) -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(row) for row in geometry.metric)


def packed_oracle(row: Mapping[str, Any]) -> dict[str, Any]:
    """Independent binary64 equations evaluated at exact packed float32 inputs."""
    event = tuple(row["event"])
    u = tuple(row["u"])
    right = tuple(row["right"])
    up = tuple(row["up"])
    back = tuple(row["back"])
    a, mass = row["spacetime"][0], row["spacetime"][1]
    xi, eta, focal, omega = row["pinhole"]
    geometry = reference.ks_geometry(event, mass, a)
    raw = (xi, eta, -focal)
    raw_norm = math.sqrt(math.fsum(value * value for value in raw))
    n = tuple(value / raw_norm for value in raw)
    spatial = tuple(n[0] * right[i] + n[1] * up[i] + n[2] * back[i] for i in range(4))
    q = tuple(omega * (-u[i] + spatial[i]) for i in range(4))
    p = reference.mat_vec(geometry.metric, q)
    raised = reference.mat_vec(geometry.inverse, p)
    tetrad = reference.Tetrad(u, right, up, back)
    gram = reference.tetrad_gram_error(geometry, tetrad)
    handedness = reference.tetrad_handedness(geometry, tetrad)
    u_norm = reference.bilinear(geometry.metric, u, u)
    q_observer = math.fsum(p[i] * u[i] for i in range(4))
    q_null = math.fsum(p[i] * q[i] for i in range(4))
    two_h = math.fsum(p[i] * raised[i] for i in range(4))
    p_phi = event[1] * p[2] - event[2] * p[1]
    reconstructed = tuple(reference.bilinear(geometry.metric, q, axis) / omega
                          for axis in (right, up, back))
    raise_lower = max_abs(raised[i] - q[i] for i in range(4))
    return {"geometry": geometry, "n": n, "q": q, "p": p, "raised": raised,
            "uNorm": u_norm, "gram": gram, "handedness": handedness,
            "qObserver": q_observer, "qNull": q_null, "twoH": two_h,
            "pPhi": p_phi, "pT": p[0], "reconstructed": reconstructed,
            "raiseLower": raise_lower}


def direction_to_pinhole(n: Sequence[float]) -> tuple[float, float, float]:
    if not n[2] < -1.0e-8:
        raise ValidationError(f"direction is outside the forward pinhole hemisphere: {n}")
    focal = 1.0
    return n[0] / (-n[2]), n[1] / (-n[2]), focal


def row_from_reference(record: Mapping[str, Any], *, omega: float = 1.0,
                       affine_group: str | None = None,
                       source: str = "cpuCanonical") -> dict[str, Any]:
    right = tuple(record["rightKS"])
    up = tuple(record["upKS"])
    back = tuple(record["backKS"])
    n = tuple(record["nLocal"])
    # A proper 180-degree camera rotation around up maps behind-camera signed
    # p_T witnesses into the frozen forward pinhole hemisphere without
    # changing the physical launched direction or tetrad handedness.
    rotated = False
    if n[2] >= 0.0:
        right = tuple(-value for value in right)
        back = tuple(-value for value in back)
        n = (-n[0], n[1], -n[2])
        rotated = True
    xi, eta, focal = direction_to_pinhole(n)
    mass = float(record["mass"])
    spin = float(record["spin"])
    row = {
        "id": str(record["id"]), "domain": str(record["region"]),
        "mode": str(record["mode"]), "source": source,
        "event": tuple(record["eventKS"]), "u": tuple(record["uKS"]),
        "right": right, "up": up, "back": back,
        "scales": (1.0e6, spin / mass, mass, mass),
        "diagnostics": (0.125 * float(record["eventKS"][0]), 0.0, 0.0, 1.0),
        "pinhole": (xi, eta, focal, omega),
        "spacetime": (spin, mass, float(record["eventKS"][0]), 0.0),
        "tolerances": INPUT_TOLERANCES, "expected": (0.0, 0.0, 0.0, 0.0),
        "reserved0": (0.0, 0.0, 0.0, 0.0),
        "reserved1": (0.0, 0.0, 0.0, 0.0),
        "reserved2": (0.0, 0.0, 0.0, 0.0),
        "header": (VERSION, INPUT_BYTES, 0, 0),
        "observerHeader": (OBSERVER_VERSION, OBSERVER_BYTES, 0, 0),
        "originalPT": float(record["pT"]), "rotatedCamera": rotated,
        "forcePTZero": str(record["id"]).endswith("_zero"),
        "directionAdaptedForBinary32": False,
        "affineGroup": affine_group, "omega": omega,
    }
    return finalize_valid_row(row)


def round_row_fields(row: dict[str, Any]) -> None:
    for key in ("event", "u", "right", "up", "back", "scales", "diagnostics",
                "pinhole", "spacetime", "tolerances", "expected", "reserved0",
                "reserved1", "reserved2"):
        row[key] = f32s(row[key])


def finalize_valid_row(row: dict[str, Any]) -> dict[str, Any]:
    row = copy.deepcopy(row)
    round_row_fields(row)
    geometry = reference.ks_geometry(row["event"], row["spacetime"][1], row["spacetime"][0])
    tetrad = reference.Tetrad(tuple(row["u"]), tuple(row["right"]),
                              tuple(row["up"]), tuple(row["back"]))
    row["diagnostics"] = f32s((row["diagnostics"][0],
        abs(reference.bilinear(geometry.metric, tetrad.u, tetrad.u) + 1.0),
        reference.tetrad_gram_error(geometry, tetrad),
        reference.tetrad_handedness(geometry, tetrad)))
    oracle = packed_oracle(row)
    original_pt = float(row.get("originalPT", oracle["pT"]))
    expected_sign = 0.0 if (row.get("forcePTZero", False) or
                            abs(original_pt) <= reference.THRESHOLDS["signedPtZeroAbs"]) \
        else math.copysign(1.0, oracle["pT"])
    row["expected"] = f32s((expected_sign, oracle["pPhi"], 0.0, 0.0))
    row["oracle"] = packed_oracle(row)
    row["expectedStatus"] = 0
    return row


def custom_record(identifier: str, region: str, mass: float, chi: float,
                  radius: float, theta: float, phi: float,
                  mode: str = "normal", beta: Sequence[float] = (0.0, 0.0, 0.0),
                  direction: Sequence[float] = (0.21, -0.31, -0.9260129588726067)) -> dict[str, Any]:
    spin = mass * chi
    event = reference.spherical_ks_event(141.0 + radius, radius, theta, phi, spin)
    record, _ = reference.fixture_record(
        identifier, region, mode, mass, spin, event,
        reference.normalize3(direction), beta=beta
    )
    return record


def build_valid_rows() -> list[dict[str, Any]]:
    cpu_records, _, _, _ = reference.build_fixtures()
    rows = [row_from_reference(record) for record in cpu_records]

    # Near-horizon (outside by 2e-4 M) supplied-state launches for every
    # signed spin family.  These are not worldline-crossing claims.
    for index, chi in enumerate((-1.0, -0.9, 0.0, 0.9, 1.0)):
        mass = 1.0
        spin = mass * chi
        r_plus = mass + math.sqrt(max(0.0, mass * mass - spin * spin))
        record = custom_record(
            f"nearHorizon_chi{chi:+.1f}", "nearHorizonExterior",
            mass, chi, r_plus + 2.0e-4 * mass, 1.13,
            -0.44 + 0.07 * index, mode="mixedBoost",
            beta=(0.17, -0.09, 0.12)
        )
        rows.append(row_from_reference(record, source="metalAuxiliary"))

    # M != 1 separates Kerr length a from dimensionless chi=a/M.
    mass = 2.5
    for chi in (-0.9, 0.9):
        spin = mass * chi
        r_plus = mass + math.sqrt(mass * mass - spin * spin)
        levels = (
            ("massScaledExterior", r_plus + 0.41 * mass),
            ("massScaledNearHorizon", r_plus + 2.0e-4 * mass),
            ("massScaledExactHorizon", r_plus),
            ("massScaledInterior", 0.72 * r_plus),
        )
        for level_index, (region, radius) in enumerate(levels):
            record = custom_record(
                f"mass2p5_chi{chi:+.1f}_{region}", region, mass, chi,
                radius, 0.93 + 0.06 * level_index, -0.51,
                mode="mixedBoost" if level_index % 2 else "normal",
                beta=(0.11, 0.07, -0.05)
            )
            rows.append(row_from_reference(record, source="metalAuxiliary"))

    # Observer-energy affine groups include negative/zero/positive p_T,
    # mixed motion, and circular motion.  The physical tetrad/event/direction
    # is identical within a group; only qObs changes.
    identifiers = (
        "signedPt_a-0.9_negative",
        "signedPt_a+0.9_zero",
        "signedPt_a+1.0_positive",
        "mixed_a+0.9_horizonExact",
        "circular_a-0.9_orientation-1",
    )
    by_id = {record["id"]: record for record in cpu_records}
    for identifier in identifiers:
        for omega in (2.0**-4, 1.0, 3.0, 2.0**8):
            rows.append(row_from_reference(
                by_id[identifier], omega=omega,
                affine_group=f"omega::{identifier}", source="affineAuxiliary"
            ))
    return rows


def invalid_row(base: Mapping[str, Any], identifier: str, status: int,
                **changes: Any) -> dict[str, Any]:
    row = copy.deepcopy(dict(base))
    row["id"] = identifier
    row["domain"] = "malformed"
    row["source"] = "runtimeFailClosedControl"
    row["expectedStatus"] = status
    row["oracle"] = None
    row.update(changes)
    return row


def build_invalid_rows(valid: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    base = valid[0]
    bad_u = list(base["u"]); bad_u[1] = f32(bad_u[1] + 0.05)
    left_back = tuple(-value for value in base["back"])
    past_u = tuple(-value for value in base["u"])
    past_right = tuple(-value for value in base["right"])
    direction_overflow = struct.unpack("<f", b"\xff\xff\x7f\x7f")[0]
    rows = [
        invalid_row(base, "invalid-header-version", 1,
                    headerOverride=(2, INPUT_BYTES, None, 0)),
        invalid_row(base, "invalid-header-size", 1,
                    headerOverride=(VERSION, INPUT_BYTES - 16, None, 0)),
        invalid_row(base, "invalid-header-row-id", 1,
                    headerOverride=(VERSION, INPUT_BYTES, "next", 0)),
        invalid_row(base, "invalid-header-unknown-flags", 1,
                    headerOverride=(VERSION, INPUT_BYTES, None, 1)),
        invalid_row(base, "invalid-observer-version", 2,
                    observerHeader=(3, OBSERVER_BYTES, 0, 0)),
        invalid_row(base, "invalid-observer-size", 2,
                    observerHeader=(OBSERVER_VERSION, OBSERVER_BYTES - 16, 0, 0)),
        invalid_row(base, "invalid-observer-flags", 2,
                    observerHeader=(OBSERVER_VERSION, OBSERVER_BYTES, 1, 0)),
        invalid_row(base, "invalid-observer-reserved", 2,
                    observerHeader=(OBSERVER_VERSION, OBSERVER_BYTES, 0, 1)),
        invalid_row(base, "invalid-event-nan", 3,
                    event=(math.nan, *base["event"][1:])),
        invalid_row(base, "invalid-tetrad-infinity", 3,
                    up=(math.inf, *base["up"][1:])),
        invalid_row(base, "invalid-pinhole-nan", 3,
                    pinhole=(math.nan, *base["pinhole"][1:])),
        invalid_row(base, "invalid-mass-zero", 3,
                    spacetime=(base["spacetime"][0], 0.0, base["spacetime"][2], 0.0)),
        invalid_row(base, "invalid-superextremal", 3,
                    spacetime=(1.01, 1.0, base["spacetime"][2], 0.0)),
        invalid_row(base, "invalid-spin-ratio-cross-field", 3,
                    scales=(base["scales"][0], f32(base["scales"][1] + 0.1),
                            base["scales"][2], base["scales"][3])),
        invalid_row(base, "invalid-rg-tg-nonpositive", 3,
                    scales=(base["scales"][0], base["scales"][1], 0.0, -1.0)),
        invalid_row(base, "invalid-diagnostic-nan", 3,
                    diagnostics=(base["diagnostics"][0], math.nan,
                                 base["diagnostics"][2], base["diagnostics"][3])),
        invalid_row(base, "invalid-diagnostic-fabricated", 3,
                    diagnostics=(base["diagnostics"][0], 9.0e-5,
                                 base["diagnostics"][2], base["diagnostics"][3])),
        invalid_row(base, "invalid-reserved0", 3, reserved0=(1.0, 0.0, 0.0, 0.0)),
        invalid_row(base, "invalid-reserved1", 3, reserved1=(0.0, -1.0, 0.0, 0.0)),
        invalid_row(base, "invalid-spacetime-reserved", 3,
                    spacetime=(*base["spacetime"][:3], 1.0)),
        invalid_row(base, "invalid-expected-reserved", 8,
                    expected=(base["expected"][0], base["expected"][1], 1.0, 0.0)),
        invalid_row(base, "invalid-expected-nan", 8,
                    expected=(base["expected"][0], math.nan, 0.0, 0.0),
                    expectedNonselection=True, expectedBaseID=base["id"]),
        invalid_row(base, "invalid-expected-event-time", 8,
                    spacetime=(base["spacetime"][0], base["spacetime"][1],
                               f32(base["spacetime"][2] + 1.0), 0.0),
                    expectedNonselection=True, expectedBaseID=base["id"]),
        invalid_row(base, "invalid-expected-sign-domain", 8,
                    expected=(2.0, base["expected"][1], 0.0, 0.0),
                    expectedNonselection=True, expectedBaseID=base["id"]),
        invalid_row(base, "invalid-omega-zero", 3,
                    pinhole=(*base["pinhole"][:3], 0.0)),
        invalid_row(base, "invalid-focal-zero", 3,
                    pinhole=(base["pinhole"][0], base["pinhole"][1], 0.0, base["pinhole"][3])),
        invalid_row(base, "invalid-tolerance-zero", 3,
                    tolerances=(0.0, *base["tolerances"][1:])),
        invalid_row(base, "invalid-tolerance-over-hard-cap", 3,
                    tolerances=(1.01e-4, *base["tolerances"][1:])),
        invalid_row(base, "invalid-ring-branch", 4,
                    event=(base["event"][0], 0.1, 0.1, 0.0),
                    spacetime=(0.9, 1.0, base["event"][0], 0.0),
                    scales=(base["scales"][0], 0.9, 1.0, 1.0)),
        invalid_row(base, "combined-nonorthonormal-tetrad-and-wrong-expected", 5,
                    u=tuple(bad_u),
                    expected=(-base["expected"][0],
                              f32(base["expected"][1] + 1.0), 0.0, 0.0)),
        invalid_row(base, "combined-left-handed-tetrad-and-wrong-expected", 5,
                    back=left_back,
                    expected=(-base["expected"][0],
                              f32(base["expected"][1] + 1.0), 0.0, 0.0)),
        invalid_row(base, "invalid-past-oriented-tetrad", 5, u=past_u, right=past_right),
        invalid_row(base, "invalid-overflow-direction", 6,
                    pinhole=(direction_overflow, direction_overflow,
                             direction_overflow, 1.0)),
        invalid_row(base, "invalid-expected-pt-sign", 8,
                    expected=(-base["expected"][0] if base["expected"][0] else 1.0,
                              base["expected"][1], 0.0, 0.0),
                    expectedNonselection=True, expectedBaseID=base["id"]),
        invalid_row(base, "invalid-expected-pphi", 8,
                    expected=(base["expected"][0], f32(base["expected"][1] + 1.0), 0.0, 0.0),
                    expectedNonselection=True, expectedBaseID=base["id"]),
        # Combined faults assert deterministic earliest-stage ordering.
        invalid_row(base, "combined-bad-header-and-nan-event", 1,
                    headerOverride=(VERSION + 1, INPUT_BYTES, None, 0),
                    event=(math.nan, *base["event"][1:]),
                    u=(math.nan, *base["u"][1:]),
                    expected=(2.0, math.nan, 1.0, 1.0)),
        invalid_row(base, "combined-bad-observer-header-and-nan-event", 2,
                    observerHeader=(OBSERVER_VERSION + 1, OBSERVER_BYTES, 0, 0),
                    event=(math.nan, *base["event"][1:]),
                    pinhole=(math.nan, math.inf, -1.0, -1.0),
                    expected=(2.0, math.nan, 1.0, 1.0)),
        invalid_row(base, "combined-huge-tolerance-and-bad-frame", 3,
                    tolerances=(0.5, 0.5, 0.5, 0.5), u=tuple(bad_u)),
        invalid_row(base, "combined-reserved-and-invalid-geometry", 3,
                    reserved2=(0.0, 0.0, 0.0, 1.0),
                    event=(base["event"][0], 0.1, 0.1, 0.0),
                    expected=(2.0, math.nan, 1.0, 1.0)),
    ]
    return rows


def build_fixture() -> list[dict[str, Any]]:
    valid = build_valid_rows()
    return valid + build_invalid_rows(valid)


def pack_header(row: Mapping[str, Any], index: int) -> tuple[int, int, int, int]:
    override = row.get("headerOverride")
    if override is None:
        return VERSION, INPUT_BYTES, index, 0
    version, byte_size, row_id, flags = override
    if row_id is None:
        row_id = index
    elif row_id == "next":
        row_id = index + 1
    return int(version), int(byte_size), int(row_id), int(flags)


def write_fixture(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    chunks = []
    for index, row in enumerate(rows):
        integers = (*pack_header(row, index), *tuple(int(value) for value in row["observerHeader"]))
        floats: list[float] = []
        for key in ("event", "u", "right", "up", "back", "scales", "diagnostics",
                    "pinhole", "spacetime", "tolerances", "expected", "reserved0",
                    "reserved1", "reserved2"):
            floats.extend(float(value) for value in row[key])
        chunks.append(INPUT.pack(*integers, *floats))
    path.write_bytes(b"".join(chunks))


def decode_output(path: Path, count: int) -> tuple[list[dict[str, Any]], bytes]:
    data = path.read_bytes()
    if len(data) < count * OUTPUT_BYTES:
        raise ValidationError("short Metal readback")
    decoded: list[dict[str, Any]] = []
    for index in range(count):
        values = OUTPUT.unpack_from(data, index * OUTPUT_BYTES)
        header = tuple(values[:4])
        floats = values[4:64]
        groups = [tuple(floats[offset:offset + 4]) for offset in range(0, 60, 4)]
        decoded.append({
            "header": header, "status": header[3],
            "event": groups[0], "q": groups[1], "p": groups[2],
            "n": groups[3], "observerChecks": groups[4],
            "rayChecks": groups[5], "metric": tuple(groups[6:10]),
            "inverse": tuple(groups[10:14]), "directionChecks": groups[14],
            "contractFlags": tuple(values[64:68]),
            "reserved": tuple(values[68:80]),
        })
    return decoded, data[count * OUTPUT_BYTES:]


def compile_runner(out: Path) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "observer_launch_runner.swift"
    binary = out / "observer_launch_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    arm64 = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], text=True,
                           capture_output=True, check=False).stdout.strip()
    architecture = "arm64" if arm64 == "1" else "x86_64"
    prefix, environment = swift_compile_prefix()
    command = prefix + ["-O", "-target", f"{architecture}-apple-macosx14.0", str(source),
                        "-framework", "Foundation", "-framework", "Metal", "-o", str(binary)]
    run(command, log=out / "swift_compile.log", environment=environment)
    file_description = run(["/usr/bin/file", str(binary)], log=out / "runner_file.log").stdout.strip()
    lipo = run(["/usr/bin/lipo", "-archs", str(binary)], log=out / "runner_lipo.log").stdout.strip().split()
    return binary, command, {
        "source": str(source), "sourceSHA256": sha256(source),
        "binary": str(binary), "binarySHA256": sha256(binary),
        "hardwareArm64Capability": arm64, "targetArchitecture": architecture,
        "fileDescription": file_description, "lipoArchitectures": lipo,
    }


def compile_library(out: Path, label: str, mutation: str | None = None,
                    enabled: bool = True) -> tuple[Path, Path, list[str], list[str]]:
    air = out / f"observer_{label}.air"
    library = out / f"observer_{label}.metallib"
    command = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math"]
    if enabled:
        command.append(f"-D{ENABLE}=1")
    if mutation is not None:
        command.append(f"-D{mutation}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, log=out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)]
    run(link, log=out / f"metallib_{label}.log")
    return air, library, command, link


def dispatch(runner: Path, library: Path, inputs: Path, output: Path,
             input_count: int, row_count: int, dispatch_count: int,
             log: Path, expect_kernel: bool = True) -> tuple[list[dict[str, Any]], bytes, dict[str, Any], list[str]]:
    command = [str(runner), str(library), str(inputs), str(output), str(input_count),
               str(row_count), str(dispatch_count), "1" if expect_kernel else "0"]
    completed = run(command, log=log)
    device = json.loads(completed.stdout.strip().splitlines()[-1])
    if not expect_kernel:
        return [], b"", device, command
    decoded, tail = decode_output(output, input_count)
    return decoded, tail, device, command


def extract_braced_function(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for offset in range(opening, len(source)):
        if source[offset] == "{":
            depth += 1
        elif source[offset] == "}":
            depth -= 1
            if depth == 0:
                return source[start:offset + 1]
    raise ValidationError(f"unterminated source function: {signature}")


def preprocessor_guard_end(source: str, start: int) -> int:
    import re
    depth = 0
    directive = re.compile(r"^[ \t]*#[ \t]*(if|ifdef|ifndef|endif)\b", re.MULTILINE)
    for match in directive.finditer(source, start):
        kind = match.group(1)
        if kind in {"if", "ifdef", "ifndef"}:
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return match.start()
        if depth < 0:
            break
    raise ValidationError("unterminated observer probe preprocessor guard")


def preprocessed_normal_path(out: Path) -> tuple[dict[str, Any], list[str]]:
    destination = out / "observer_normal.preprocessed.metal"
    command = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
               f"-D{ENABLE}=1", "-I", str(ROOT / "Blackhole"), "-E",
               str(INTEGRAL), "-o", str(destination)]
    run(command, log=out / "preprocess_normal.log")
    source = destination.read_text(encoding="utf-8")
    kernel = extract_braced_function(source, f"kernel void {KERNEL}(")
    q_start = kernel.index("float4 qKS =")
    p_start = kernel.index("float4 pKS =", q_start)
    launch_expression = kernel[q_start:p_start]
    pre_canonical_prefix = kernel[:p_start]
    forbidden = {
        "absPtAssignment": "pKS.x = abs" in kernel,
        "positivePtFloor": "pKS.x = max" in kernel,
        "postLaunchSpatialRescale": "qKS.yzw *=" in kernel,
        "carterReference": "carter" in kernel.lower(),
        "expectedControlsLaunch": "input.expected" in launch_expression,
        "expectedAppearsBeforeCanonicalLaunchIsComplete": "input.expected" in pre_canonical_prefix,
        "nullShellProjectionCall": any(token in kernel.lower() for token in (
            "project_null", "null_project", "project_to_null")),
    }
    return {
        "path": str(destination), "sha256": sha256(destination),
        "kernelBodySHA256": hashlib.sha256(kernel.encode()).hexdigest(),
        "kernelBodyByteCount": len(kernel.encode()),
        "launchExpressionSHA256": hashlib.sha256(launch_expression.encode()).hexdigest(),
        "forbiddenNormalPathFindings": forbidden,
        "normalPathFreeOfForbiddenOperations": not any(forbidden.values()),
    }, command


def air_callgraph_attestation(air: Path) -> dict[str, Any]:
    result = subprocess.run(["strings", str(air)], cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if result.returncode != 0:
        raise ValidationError(f"AIR metadata extraction failed: {result.stdout}")
    text = result.stdout
    candidates: list[str] = []
    offset = 0
    while True:
        start = text.find(KERNEL, offset)
        if start < 0:
            break
        candidate = text[start:start + 14000]
        next_kernel = candidate.find("renderBHWorldlineLinearGlobal")
        if next_kernel > 0:
            candidate = candidate[:next_kernel]
        if "kerr_ks_cartesian_geometry" in candidate:
            candidates.append(candidate)
        offset = start + len(KERNEL)
    if not candidates:
        # Some compiler revisions inline every helper and retain only the
        # kernel metadata.  Keep that distinction explicit instead of
        # fabricating a call graph.
        return {"airPath": str(air), "airSHA256": sha256(air),
                "kernelMetadataFound": KERNEL in text,
                "helperCallGraphFound": False, "scientificEvidence": False,
                "limitation": "compiler metadata did not retain helper names"}
    callgraph = min(candidates, key=len)
    helpers = (
        "kerr_ks_cartesian_geometry", "kerr_ks_cartesian_metric",
        "kerr_ks_cartesian_metric_finite", "kerr_ks_observer_metric_dot_v1",
        "kerr_ks_observer_lower_v1", "kerr_ks_observer_raise_v1",
        "kerr_ks_observer_sum_abs_products_v1",
    )
    helper_presence = {name: name in callgraph for name in helpers}
    return {
        "airPath": str(air), "airSHA256": sha256(air),
        "kernelMetadataFound": True, "helperCallGraphFound": True,
        "callGraphSHA256": hashlib.sha256(callgraph.encode()).hexdigest(),
        "callGraphByteCount": len(callgraph.encode()),
        "geometryPrimitivePresent": "kerr_ks_cartesian_geometry" in callgraph,
        "helperPresence": helper_presence,
        "carterPresent": "carter" in callgraph.lower(),
        "blShiftPresent": "kerr_ks_bl_shift" in callgraph,
        "scientificEvidence": all(helper_presence.values()) and
                              "carter" not in callgraph.lower(),
    }


def mat_vec(rows: Sequence[Sequence[float]], vector: Sequence[float]) -> tuple[float, ...]:
    return tuple(math.fsum(rows[i][j] * vector[j] for j in range(4)) for i in range(4))


def finite_output(actual: Mapping[str, Any]) -> bool:
    fields: list[float] = []
    for key in ("event", "q", "p", "n", "observerChecks", "rayChecks", "directionChecks", "reserved"):
        fields.extend(float(value) for value in actual[key])
    for key in ("metric", "inverse"):
        for row in actual[key]:
            fields.extend(float(value) for value in row)
    return all(math.isfinite(value) for value in fields)


def verify(readback: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any], dict[str, bool]]:
    if len(readback) != len(rows):
        raise ValidationError(f"readback cardinality {len(readback)} != fixture cardinality {len(rows)}")
    maxima = {
        "directionScaled": 0.0, "metricScaled": 0.0,
        "launchScaled": 0.0, "diagnosticScaled": 0.0,
        "gramAbsolute": 0.0, "normalizedNull": 0.0,
        "normalizedObserverEnergy": 0.0, "normalizedRaiseLower": 0.0,
        "diagnosticSelfConsistency": 0.0, "metricInverseIdentity": 0.0,
        "eventDifference": 0.0,
    }
    valid_count = 0
    invalid_count = 0
    raw_lane_match = True
    status_match = True
    headers_match = True
    reserved_zero = True
    flags_marker_match = True
    all_finite = True
    valid_details: list[dict[str, Any]] = []
    for index, (actual, row) in enumerate(zip(readback, rows)):
        expected_status = int(row["expectedStatus"])
        headers_match &= actual["header"][:3] == (VERSION, OUTPUT_BYTES, index)
        status_match &= int(actual["status"]) == expected_status
        reserved_zero &= all(value == 0.0 for value in actual["reserved"])
        all_finite &= finite_output(actual)
        if expected_status != 0:
            invalid_count += 1
            continue
        valid_count += 1
        oracle = row["oracle"]
        omega = float(row["pinhole"][3])
        omega2 = omega * omega
        event_difference = max_abs(actual["event"][i] - row["event"][i] for i in range(4))
        maxima["eventDifference"] = max(maxima["eventDifference"], event_difference)
        q_error = scaled_error(actual["q"], oracle["q"], max(max_abs(oracle["q"]), omega * FLOAT32_MIN_NORMAL))
        p_error = scaled_error(actual["p"], oracle["p"], max(max_abs(oracle["p"]), omega * FLOAT32_MIN_NORMAL))
        n_error = max(scaled_error(actual["n"][:3], oracle["n"], 1.0),
                      abs(actual["n"][3] - 1.0))
        metric_error = max(
            scaled_error(actual["metric"][r], oracle["geometry"].metric[r],
                         max(max_abs(oracle["geometry"].metric[r]), FLOAT32_MIN_NORMAL))
            for r in range(4)
        )
        inverse_error = max(
            scaled_error(actual["inverse"][r], oracle["geometry"].inverse[r],
                         max(max_abs(oracle["geometry"].inverse[r]), FLOAT32_MIN_NORMAL))
            for r in range(4)
        )
        observer_expected = (oracle["uNorm"], oracle["gram"], oracle["handedness"], oracle["qObserver"])
        tetrad_diagnostic_error = max_abs(
            actual["observerChecks"][i] - observer_expected[i] for i in range(3)
        )
        q_observer_oracle_error = abs(actual["observerChecks"][3] - oracle["qObserver"]) / max(
            omega, FLOAT32_MIN_NORMAL
        )
        ray_expected = (oracle["qNull"], oracle["twoH"], oracle["pPhi"], oracle["pT"])
        ray_errors = (
            abs(actual["rayChecks"][0] - ray_expected[0]) / max(omega2, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][1] - ray_expected[1]) / max(omega2, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][2] - ray_expected[2]) / max(omega, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][3] - ray_expected[3]) / max(omega, FLOAT32_MIN_NORMAL),
        )
        direction_expected = (*oracle["reconstructed"], oracle["raiseLower"])
        direction_error = max(
            max_abs(actual["directionChecks"][i] - direction_expected[i] for i in range(3)),
            abs(actual["directionChecks"][3] - direction_expected[3]) / max(omega, FLOAT32_MIN_NORMAL),
        )
        launch_error = max(q_error, p_error, *ray_errors)
        diagnostics_error = max(tetrad_diagnostic_error, q_observer_oracle_error,
                                direction_error)
        maxima["directionScaled"] = max(maxima["directionScaled"], n_error, direction_error)
        maxima["metricScaled"] = max(maxima["metricScaled"], metric_error, inverse_error)
        maxima["launchScaled"] = max(maxima["launchScaled"], launch_error)
        maxima["diagnosticScaled"] = max(maxima["diagnosticScaled"], diagnostics_error)
        maxima["gramAbsolute"] = max(maxima["gramAbsolute"],
                                      abs(actual["observerChecks"][0] + 1.0),
                                      abs(actual["observerChecks"][1]),
                                      abs(actual["observerChecks"][2] - 1.0))
        metric = actual["metric"]
        inverse = actual["inverse"]
        q = actual["q"]
        p = actual["p"]
        raised = mat_vec(inverse, p)
        q_observer_raw = math.fsum(p[i] * row["u"][i] for i in range(4))
        q_null_raw = math.fsum(p[i] * q[i] for i in range(4))
        two_h_raw = math.fsum(p[i] * raised[i] for i in range(4))
        p_phi_raw = row["event"][1] * p[2] - row["event"][2] * p[1]
        reconstructed_raw = tuple(
            math.fsum(q[mu] * math.fsum(metric[mu][nu] * axis[nu] for nu in range(4))
                      for mu in range(4)) / omega
            for axis in (row["right"], row["up"], row["back"])
        )
        raise_lower_raw = max_abs(raised[i] - q[i] for i in range(4))
        self_consistency = max(
            abs(actual["observerChecks"][3] - q_observer_raw) / max(omega, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][0] - q_null_raw) / max(omega2, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][1] - two_h_raw) / max(omega2, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][2] - p_phi_raw) / max(omega, FLOAT32_MIN_NORMAL),
            abs(actual["rayChecks"][3] - p[0]) / max(omega, FLOAT32_MIN_NORMAL),
            max_abs(actual["directionChecks"][i] - reconstructed_raw[i] for i in range(3)),
            abs(actual["directionChecks"][3] - raise_lower_raw) / max(omega, FLOAT32_MIN_NORMAL),
            abs(actual["n"][3] - math.sqrt(math.fsum(value * value for value in actual["n"][:3]))),
        )
        identity_error = max_abs(
            math.fsum(metric[mu][alpha] * inverse[alpha][nu] for alpha in range(4)) -
            (1.0 if mu == nu else 0.0)
            for mu in range(4) for nu in range(4)
        )
        q_null_scale = max(math.fsum(abs(p[i] * q[i]) for i in range(4)),
                           omega2, FLOAT32_MIN_NORMAL)
        h_scale = max(math.fsum(abs(p[i] * raised[i]) for i in range(4)),
                      omega2, FLOAT32_MIN_NORMAL)
        normalized_null = max(abs(actual["rayChecks"][0]) / q_null_scale,
                              abs(actual["rayChecks"][1]) / h_scale)
        normalized_energy = abs(actual["observerChecks"][3] / omega - 1.0)
        normalized_raise = max_abs(raised[i] - q[i] for i in range(4)) / max(
            max(max_abs(raised), max_abs(q)), FLOAT32_MIN_NORMAL
        )
        maxima["normalizedNull"] = max(maxima["normalizedNull"], normalized_null)
        maxima["normalizedObserverEnergy"] = max(maxima["normalizedObserverEnergy"], normalized_energy)
        maxima["normalizedRaiseLower"] = max(maxima["normalizedRaiseLower"], normalized_raise)
        maxima["diagnosticSelfConsistency"] = max(maxima["diagnosticSelfConsistency"], self_consistency)
        maxima["metricInverseIdentity"] = max(maxima["metricInverseIdentity"], identity_error)
        flags_marker_match &= actual["contractFlags"] == (1, 1, 1, 1)
        lane_pass = (
            event_difference == 0.0 and n_error <= CAPS["directionScaled"] and
            metric_error <= CAPS["metricScaled"] and inverse_error <= CAPS["metricScaled"] and
            launch_error <= CAPS["launchScaled"] and diagnostics_error <= CAPS["diagnosticScaled"] and
            maxima["gramAbsolute"] <= CAPS["gramAbsolute"] and
            normalized_null <= CAPS["normalizedNull"] and
            normalized_energy <= CAPS["normalizedObserverEnergy"] and
            normalized_raise <= CAPS["normalizedRaiseLower"] and
            self_consistency <= CAPS["diagnosticSelfConsistency"] and
            identity_error <= CAPS["metricInverseIdentity"]
        )
        raw_lane_match &= lane_pass
        valid_details.append({"index": index, "id": row["id"], "omega": omega,
                              "status": actual["status"], "pT": actual["rayChecks"][3],
                              "pPhi": actual["rayChecks"][2], "qObs": actual["observerChecks"][3],
                              "normalizedNull": normalized_null,
                              "lanePass": lane_pass})
    checks = {
        "fixedABIHeadersMatch": headers_match,
        "statusesMatchIncludingCombinedFaultOrder": status_match,
        "allOutputReservedLanesAreZero": reserved_zero,
        "allDecodedOutputLanesAreFinite": all_finite,
        "everyValidRawLaneMatchesPackedInputBinary64Oracle": raw_lane_match,
        "contractFlagsHaveExpectedInformationalMarkers": flags_marker_match,
        "eventTimeIsCopiedBitExactly": maxima["eventDifference"] == 0.0,
        "metricAndInverseMeetDeclaredBudget": maxima["metricScaled"] <= CAPS["metricScaled"],
        "launchAndCanonicalCovectorMeetDeclaredBudget": maxima["launchScaled"] <= CAPS["launchScaled"],
        "tetradAndDirectionDiagnosticsMeetDeclaredBudget": (
            maxima["diagnosticScaled"] <= CAPS["diagnosticScaled"] and
            maxima["gramAbsolute"] <= CAPS["gramAbsolute"]),
        "nullAndHamiltonianAreScaleHomogeneous": maxima["normalizedNull"] <= CAPS["normalizedNull"],
        "observerEnergyIsPositiveAndNormalized": maxima["normalizedObserverEnergy"] <= CAPS["normalizedObserverEnergy"],
        "raiseLowerIsScaleHomogeneous": maxima["normalizedRaiseLower"] <= CAPS["normalizedRaiseLower"],
        "rawReadbackDiagnosticsAreSelfConsistent":
            maxima["diagnosticSelfConsistency"] <= CAPS["diagnosticSelfConsistency"],
        "rawMetricTimesInverseIsIdentity":
            maxima["metricInverseIdentity"] <= CAPS["metricInverseIdentity"],
    }
    return {"maxima": maxima, "validCount": valid_count, "invalidCount": invalid_count,
            "validDetails": valid_details}, checks


def analyze_affine(rows: Sequence[Mapping[str, Any]],
                   readback: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        group = row.get("affineGroup")
        if group and row["expectedStatus"] == 0:
            groups.setdefault(str(group), []).append(index)
    maximum = 0.0
    input_tetrad_invariant = True
    observer_event_invariant = True
    records: list[dict[str, Any]] = []
    for name, indices in groups.items():
        indices.sort(key=lambda index: float(rows[index]["pinhole"][3]))
        baseline_index = min(indices, key=lambda index: abs(float(rows[index]["pinhole"][3]) - 1.0))
        baseline_row = rows[baseline_index]
        baseline = readback[baseline_index]
        for index in indices:
            for key in ("event", "u", "right", "up", "back"):
                input_tetrad_invariant &= tuple(rows[index][key]) == tuple(baseline_row[key])
            observer_event_invariant &= tuple(readback[index]["event"]) == tuple(baseline["event"])
        normalized: list[dict[str, Any]] = []
        for index in indices:
            omega = float(rows[index]["pinhole"][3])
            actual = readback[index]
            q_normalized = tuple(value / omega for value in actual["q"])
            p_normalized = tuple(value / omega for value in actual["p"])
            raised_normalized = mat_vec(actual["inverse"], p_normalized)
            null_scale = max(math.fsum(abs(p_normalized[i] * q_normalized[i]) for i in range(4)),
                             1.0, FLOAT32_MIN_NORMAL)
            h_scale = max(math.fsum(abs(p_normalized[i] * raised_normalized[i]) for i in range(4)),
                          1.0, FLOAT32_MIN_NORMAL)
            p_t_term_scale = max(math.fsum(abs(actual["metric"][0][i] * q_normalized[i])
                                           for i in range(4)), 1.0, FLOAT32_MIN_NORMAL)
            p_phi_term_scale = max(
                abs(rows[index]["event"][1] * p_normalized[2]) +
                abs(rows[index]["event"][2] * p_normalized[1]), FLOAT32_MIN_NORMAL)
            normalized.append({
                "index": index, "omega": omega,
                "q": q_normalized, "p": p_normalized,
                "qObs": actual["observerChecks"][3] / omega,
                "pPhi": actual["rayChecks"][2] / omega,
                "pT": actual["rayChecks"][3] / omega,
                "qNull": actual["rayChecks"][0] / (omega * omega * null_scale),
                "twoH": actual["rayChecks"][1] / (omega * omega * h_scale),
                "pTTermScale": p_t_term_scale,
                "pPhiTermScale": p_phi_term_scale,
                "n": actual["n"][:3],
            })
        base = next(item for item in normalized if item["index"] == baseline_index)
        group_maximum = 0.0
        for item in normalized:
            group_maximum = max(
                group_maximum,
                scaled_error(item["q"], base["q"]),
                scaled_error(item["p"], base["p"]),
                abs(item["qObs"] - base["qObs"]),
                abs(item["pPhi"] - base["pPhi"]) /
                    base["pPhiTermScale"],
                abs(item["pT"] - base["pT"]) /
                    base["pTTermScale"],
                abs(item["qNull"] - base["qNull"]),
                abs(item["twoH"] - base["twoH"]),
                scaled_error(item["n"], base["n"], 1.0),
            )
        maximum = max(maximum, group_maximum)
        records.append({"group": name, "indices": indices,
                        "omegas": [item["omega"] for item in normalized],
                        "normalizedSpreadMaximum": group_maximum})
    return {"groupCount": len(groups), "records": records,
            "normalizedSpreadMaximum": maximum,
            "inputEventAndTetradBitInvariant": input_tetrad_invariant,
            "outputEventBitInvariant": observer_event_invariant,
            "passed": len(groups) == 5 and input_tetrad_invariant and
                      observer_event_invariant and maximum <= CAPS["affineHomogeneity"]}


def horizon_diagnostics(rows: Sequence[Mapping[str, Any]],
                        readback: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if row["expectedStatus"] != 0 or "horizon" not in str(row["domain"]).lower():
            continue
        a, mass = row["spacetime"][0], row["spacetime"][1]
        geometry = row["oracle"]["geometry"]
        r_plus = mass + math.sqrt(max(0.0, mass * mass - a * a))
        delta = geometry.r * geometry.r - 2.0 * mass * geometry.r + a * a
        records.append({
            "index": index, "id": row["id"], "domain": row["domain"],
            "aOverM": a / mass, "mass": mass,
            "packedRecoveredRadius": geometry.r, "analyticRPlusAtPackedAM": r_plus,
            "radiusErrorOverM": abs(geometry.r - r_plus) / mass,
            "absDeltaOverM2": abs(delta) / (mass * mass),
            "metalStatus": readback[index]["status"],
        })
    exact_generated = [item for item in records
                       if "exacthorizon" in item["domain"].lower() or
                       "horizonexact" in item["domain"].lower() or
                       "horizonexact" in item["id"].lower()]
    return {
        "wording": "float32-rounded analytic-horizon-generated supplied states; not exact-Delta Metal events unless the reported residual is zero",
        "records": records,
        "analyticHorizonGeneratedCount": len(exact_generated),
        "analyticHorizonGeneratedRadiusErrorOverMMaximum": max(
            (item["radiusErrorOverM"] for item in exact_generated), default=0.0),
        "analyticHorizonGeneratedAbsDeltaOverM2Maximum": max(
            (item["absDeltaOverM2"] for item in exact_generated), default=0.0),
    }


def expected_assertion_nonselection_audit(
    rows: Sequence[Mapping[str, Any]],
    readback: Sequence[Mapping[str, Any]],
    raw: bytes,
) -> dict[str, Any]:
    valid_by_id = {str(row["id"]): index for index, row in enumerate(rows)
                   if row["expectedStatus"] == 0}
    controls: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not row.get("expectedNonselection"):
            continue
        base_index = valid_by_id[str(row["expectedBaseID"])]
        payload = raw[index * OUTPUT_BYTES + 16:(index + 1) * OUTPUT_BYTES]
        base_payload = raw[base_index * OUTPUT_BYTES + 16:(base_index + 1) * OUTPUT_BYTES]
        controls.append({
            "index": index, "id": row["id"], "baseIndex": base_index,
            "baseID": row["expectedBaseID"], "status": readback[index]["status"],
            "payloadBytesCompared": OUTPUT_BYTES - 16,
            "payloadByteIdentical": payload == base_payload,
            "payloadSHA256": hashlib.sha256(payload).hexdigest(),
            "basePayloadSHA256": hashlib.sha256(base_payload).hexdigest(),
            "finitePayload": finite_output(readback[index]),
        })
    combined_expected = {
        "combined-nonorthonormal-tetrad-and-wrong-expected": 5,
        "combined-left-handed-tetrad-and-wrong-expected": 5,
        "combined-bad-header-and-nan-event": 1,
        "combined-bad-observer-header-and-nan-event": 2,
        "combined-reserved-and-invalid-geometry": 3,
    }
    combined = []
    for identifier, expected_status in combined_expected.items():
        index = next(i for i, row in enumerate(rows) if row["id"] == identifier)
        combined.append({"index": index, "id": identifier,
                         "expectedStatus": expected_status,
                         "observedStatus": readback[index]["status"]})
    passed = (
        len(controls) == 5 and
        all(item["status"] == 8 and item["payloadByteIdentical"] and
            item["finitePayload"] for item in controls) and
        all(item["expectedStatus"] == item["observedStatus"] for item in combined)
    )
    return {
        "passed": passed,
        "meaning": (
            "expected pT sign, pPhi, event T, and malformed expected lanes are assertion-only: "
            "they may change status but not the 304-byte event/ray/metric/diagnostic payload"
        ),
        "controls": controls, "combinedStageOrdering": combined,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    source_before = source_aggregate()
    provenance_paths = (
        Path(__file__).resolve(), CPU_ORACLE, CONTRACT, GR_MATH,
        *trace_source_files(VOLUME_RT),
    )
    provenance_before = {str(path): sha256(path) for path in provenance_paths}
    volume_source = read_source(VOLUME_RT)
    kernel_position = volume_source.find(f"kernel void {KERNEL}(")
    guard_position = volume_source.rfind(f"#if defined({ENABLE})", 0, kernel_position)
    guard_end = preprocessor_guard_end(volume_source, guard_position) if guard_position >= 0 else -1
    lexical_guard = kernel_position >= 0 and guard_position >= 0 and kernel_position < guard_end
    raw_kernel = extract_braced_function(volume_source, f"kernel void {KERNEL}(")
    raw_p_start = raw_kernel.index("float4 pKS =")
    raw_precanonical = raw_kernel[:raw_p_start]
    guarded_block = volume_source[guard_position:guard_end] if lexical_guard else ""
    project_text = (ROOT / "Blackhole.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    production_scan_paths = {
        ROOT / member["path"] for member in source_before["members"]
        if (ROOT / member["path"]).suffix in {".swift", ".metal", ".metalh", ".sh"}
    }
    production_scan_paths.update(
        path for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file() and path.suffix in {".swift", ".metal", ".metalh", ".sh"}
    )
    production_scan_paths.add(ROOT / "Blackhole.xcodeproj" / "project.pbxproj")
    unexpected_references: list[str] = []
    for path in sorted(production_scan_paths):
        if path.resolve() in {
            VOLUME_RT.resolve(),
            (VOLUME_RT.parent / "Validation/ks_observer_launch.metalh").resolve(),
        }:
            continue
        text = path.read_text(encoding="utf-8")
        if KERNEL in text or ENABLE in text:
            unexpected_references.append(str(path.relative_to(ROOT)))
    source_contract = {
        "singleKernelDefinition": volume_source.count(f"kernel void {KERNEL}(") == 1,
        "kernelLexicallyInsideOptInGuard": lexical_guard,
        "fixedInputOutputObserverABINamesPresent": all(token in volume_source for token in (
            "KerrKSObserverStateV2", "KerrKSObserverLaunchProbeInputV1",
            "KerrKSObserverLaunchProbeOutputV1")),
        "countGuardPrecedesInputRead": volume_source.find("if (gid >= count) return;", kernel_position) <
                                      volume_source.find("inputs[gid]", kernel_position),
        "productionDispatchAndProjectFlagsAbsent": not unexpected_references and
                                                   KERNEL not in project_text and ENABLE not in project_text,
        "existingProductionObserverABIUntouchedByProbeBlock":
            "struct ObserverStateV1" not in guarded_block,
        "hardToleranceCapAtMost1eMinus4":
            "KerrKSObserverLaunchToleranceMaximumV1 = 1.0e-4" in volume_source,
        "expectedLanesAppearOnlyAfterCanonicalLaunchForComparison":
            "input.expected" not in raw_precanonical and
            raw_kernel.find("float4 pKS =") < raw_kernel.find("input.expected"),
        "expectedEventTimeDoesNotControlCanonicalLaunch":
            raw_precanonical.count("expectedT") == 1 and
            raw_kernel.find("abs(out.eventKS.x - expectedT)") > raw_p_start,
    }
    if not all(source_contract.values()):
        raise ValidationError(f"source contract failed: {source_contract}")

    rows = build_fixture()
    valid_count = sum(row["expectedStatus"] == 0 for row in rows)
    invalid_count = len(rows) - valid_count
    inputs = out / "observer_fixture_float32.bin"
    write_fixture(inputs, rows)
    runner, swift_command, runner_evidence = compile_runner(out)
    preprocessed, preprocess_command = preprocessed_normal_path(out)

    air_normal, library_normal, metal_normal, link_normal = compile_library(out, "normal")
    air_default, library_default, metal_default, link_default = compile_library(
        out, "default", enabled=False
    )
    libraries: dict[str, Path] = {"normal": library_normal, "default": library_default}
    compilation: dict[str, Any] = {
        "normal": {"metal": metal_normal, "link": link_normal},
        "default": {"metal": metal_default, "link": link_default},
    }
    for label, macro in MUTANTS.items():
        _, library, metal, link = compile_library(out, label, mutation=macro)
        libraries[label] = library
        compilation[label] = {"metal": metal, "link": link, "macro": macro}

    readback, guard_tail, normal_device, normal_command = dispatch(
        runner, library_normal, inputs, out / "normal.bin", len(rows), len(rows),
        len(rows) + 7, out / "run_normal.log"
    )
    repeat, repeat_tail, repeat_device, repeat_command = dispatch(
        runner, library_normal, inputs, out / "normal_repeat.bin", len(rows), len(rows),
        len(rows) + 7, out / "run_normal_repeat.log"
    )
    _, _, default_device, default_command = dispatch(
        runner, library_default, inputs, out / "default_absence.bin", len(rows), len(rows),
        1, out / "run_default_absence.log", expect_kernel=False
    )
    _, _, under_device, under_command = dispatch(
        runner, library_normal, inputs, out / "count_underrun.bin", len(rows), len(rows) - 3,
        len(rows) + 5, out / "run_count_underrun.log"
    )
    normal_metrics, normal_checks = verify(readback, rows)
    repeat_metrics, repeat_checks = verify(repeat, rows)

    mutant_results: dict[str, Any] = {}
    mutant_commands: dict[str, Any] = {}
    for label in MUTANTS:
        mutant_readback, _, device, command = dispatch(
            runner, libraries[label], inputs, out / f"{label}.bin", len(rows), len(rows),
            len(rows), out / f"run_{label}.log"
        )
        metrics, checks = verify(mutant_readback, rows)
        would_pass = all(checks.values())
        noninformational_checks = {
            key: value for key, value in checks.items()
            if key != "contractFlagsHaveExpectedInformationalMarkers"
        }
        noninformational_failed = sorted(
            key for key, value in noninformational_checks.items() if not value
        )
        mutant_results[label] = {"wouldPassNormalGate": would_pass,
                                 "wouldPassNonInformationalGate":
                                     all(noninformational_checks.values()),
                                 "nonInformationalFailedChecks": noninformational_failed,
                                 "checks": checks, "metrics": metrics["maxima"],
                                 "device": device}
        mutant_commands[label] = command

    normal_bytes = (out / "normal.bin").read_bytes()
    repeat_bytes = (out / "normal_repeat.bin").read_bytes()
    sentinel = bytes([0xA5])
    overdispatch_guard = guard_tail == sentinel * (7 * OUTPUT_BYTES)
    repeat_guard = repeat_tail == sentinel * (7 * OUTPUT_BYTES)
    under_bytes = (out / "count_underrun.bin").read_bytes()
    processed_prefix = (len(rows) - 3) * OUTPUT_BYTES
    underdispatch_guard = (
        under_bytes[:processed_prefix] == normal_bytes[:processed_prefix] and
        under_bytes[processed_prefix:] == sentinel * (len(under_bytes) - processed_prefix)
    )
    expected_nonselection = expected_assertion_nonselection_audit(
        rows, readback, normal_bytes
    )

    tampered = bytearray(normal_bytes)
    first_qt = struct.unpack_from("<f", tampered, 32)[0]
    struct.pack_into("<f", tampered, 32,
                     f32(first_qt + 1.0e-2 * max(abs(first_qt), 1.0)))
    tampered_path = out / "tampered.bin"
    tampered_path.write_bytes(tampered)
    tampered_readback, _ = decode_output(tampered_path, len(rows))
    _, tampered_checks = verify(tampered_readback, rows)

    affine = analyze_affine(rows, readback)
    horizons = horizon_diagnostics(rows, readback)
    valid_rows = [row for row in rows if row["expectedStatus"] == 0]
    p_t_classes = {int(row["expected"][0]) for row in valid_rows}
    spins = {round(row["spacetime"][0] / row["spacetime"][1], 7) for row in valid_rows}
    coverage = {
        "validFixtureCount": valid_count, "malformedFixtureCount": invalid_count,
        "observerModes": sorted({row["mode"] for row in valid_rows}),
        "dimensionlessSpins": sorted(spins),
        "signedExtremalSpinsPresent": {-1.0, 1.0}.issubset(spins),
        "nonUnitMassPresent": any(row["spacetime"][1] != 1.0 for row in valid_rows),
        "negativeZeroPositivePT": p_t_classes == {-1, 0, 1},
        "positiveObserverEnergy": all(actual["observerChecks"][3] > 0.0
                                      for actual, row in zip(readback, rows)
                                      if row["expectedStatus"] == 0),
        "exactCartesianAxesPresent": any(row["domain"] == "horizonExactAxis" for row in valid_rows),
        "interiorSuppliedStatesPresent": any("interior" in row["domain"].lower() for row in valid_rows),
        "nearHorizonSuppliedStatesPresent": any("nearhorizon" in row["domain"].lower() for row in valid_rows),
        "nonzeroEventTimes": all(row["event"][0] != 0.0 for row in valid_rows),
        "omegaValues": sorted({row["pinhole"][3] for row in valid_rows}),
    }
    coverage_pass = all(value for key, value in coverage.items()
                        if isinstance(value, bool)) and coverage["negativeZeroPositivePT"]

    callgraph = air_callgraph_attestation(air_normal)
    source_after = source_aggregate()
    provenance_after = {str(path): sha256(path) for path in provenance_paths}
    safe_precise = all("-fno-fast-math" in entry["metal"] and "-ffast-math" not in entry["metal"]
                       for entry in compilation.values())
    native_arm64 = (runner_evidence["hardwareArm64Capability"] == "1" and
                    runner_evidence["targetArchitecture"] == "arm64" and
                    runner_evidence["lipoArchitectures"] == ["arm64"] and
                    "arm64" in runner_evidence["fileDescription"])

    checks = {
        **normal_checks,
        "repeatAlsoPassesEveryRawLaneGate": all(repeat_checks.values()),
        "readbackAndGuardTailAreByteDeterministic": normal_bytes == repeat_bytes and
                                                    overdispatch_guard and repeat_guard,
        "countOverdispatchReturnsBeforeInputOrOutputAccess": overdispatch_guard,
        "countUnderrunLeavesEveryNonrowSentinelUntouched": underdispatch_guard,
        "defaultMetallibDoesNotExposeProbeKernel": bool(default_device.get("kernelAbsent")),
        "allCompiledMutantsRejectedByNonInformationalEvidence": all(
            not item["wouldPassNonInformationalGate"]
            for item in mutant_results.values()),
        "expectedAssertionsDoNotSelectOrRepairLaunch": expected_nonselection["passed"],
        "tamperedRawReadbackIsRejected": not all(tampered_checks.values()),
        "observerEnergyAffineGroupsPass": affine["passed"],
        "coverageIncludesSignedExtremalAxisHorizonInteriorAndNonUnitMass": coverage_pass,
        "everyAcceptedNonzeroEventTimeIsCopiedBitExactly": all(
            row["event"][0] != 0.0 and actual["event"][0] == row["event"][0]
            for actual, row in zip(readback, rows) if row["expectedStatus"] == 0),
        "safePreciseMetalCompilation": safe_precise,
        "actualNativeArm64AppleMetalRunner": native_arm64,
        "normalPreprocessedPathHasNoSignRepairProjectionOrCarter":
            preprocessed["normalPathFreeOfForbiddenOperations"],
        "normalAIRCallGraphSupportsNoCarterOrBLRepairClaim": callgraph["scientificEvidence"],
        "probeAbsentFromProductionDispatch": source_contract["productionDispatchAndProjectFlagsAbsent"],
        "sourceAggregateStableDuringRun":
            source_before["sourceAggregateSHA256"] == source_after["sourceAggregateSHA256"],
        "oracleContractAndMetalSourcesStableDuringRun": provenance_before == provenance_after,
    }
    passed = all(checks.values())

    artifact_paths = [inputs, out / "normal.bin", out / "normal_repeat.bin",
                      out / "count_underrun.bin", tampered_path, air_normal,
                      *libraries.values()]
    artifacts = {path.name: {"path": str(path), "sha256": sha256(path),
                            "byteCount": path.stat().st_size}
                 for path in artifact_paths if path.exists()}
    report = {
        "schema": "kerrKSObserverLaunchMetalValidationV1",
        "status": "PASS-SCOPED" if passed else "FAIL", "passed": passed,
        "scientificPromotionPassed": False, "productionCutoverProven": False,
        "geodesicHorizonCrossingWorldline": "NOT-PROVEN",
        "slowLight": "NOT-TESTED", "finiteAperture": "NOT-TESTED",
        "sensorPhysics": "NOT-TESTED",
        "scope": "actual native Apple-Metal binary32 validation of a supplied Cartesian-KS observer event/tetrad and zero-aperture canonical launch",
        "claimBoundary": (
            "ObserverStateV2 is consumed and validated, not constructed or transported. "
            "Axis/extremal/horizon/interior coverage proves supplied-state launch algebra only."
        ),
        "fixedABI": {"input": "KerrKSObserverLaunchProbeInputV1", "inputBytes": INPUT_BYTES,
                     "observer": "KerrKSObserverStateV2", "observerBytes": OBSERVER_BYTES,
                     "output": "KerrKSObserverLaunchProbeOutputV1", "outputBytes": OUTPUT_BYTES,
                     "countBufferBytes": 4},
        "sourceContract": source_contract, "checks": checks,
        "metrics": normal_metrics, "affineObserverEnergy": affine,
        "expectedAssertionNonselection": expected_nonselection,
        "coverage": coverage, "packedHorizonDiagnostics": horizons,
        "malformedControls": [{"index": index, "id": row["id"],
                               "expectedStatus": row["expectedStatus"],
                               "observedStatus": readback[index]["status"]}
                              for index, row in enumerate(rows) if row["expectedStatus"] != 0],
        "mutantResults": mutant_results,
        "tolerances": {"input": INPUT_TOLERANCES, "hardInputMaximum": 1.0e-4,
                       "hostCaps": dict(CAPS), "float32Epsilon": FLOAT32_EPSILON,
                       "meaning": (
                           "null/H use max(sum-absolute contraction terms, omegaObs^2); pT uses max(covariant time-row term scale, omegaObs); "
                           "qObs, pPhi and raise/lower use homogeneous ray scales; "
                           "event time is an observer-event coordinate and uses its own relative scale"
                       )},
        "oracle": {"implementation": str(CPU_ORACLE), "sha256": sha256(CPU_ORACLE),
                   "method": "binary64 contract equations evaluated after every ABI field is rounded to float32",
                   "originalCPUReferenceDistinct": True,
                   "antiTautology": "oracle imports the independent CPU reference and never parses/translates Metal source"},
        "contractFlagsInterpretation": (
            "informational ABI markers only; scientific evidence comes from raw-lane oracle comparison, "
            "preprocessed normal-path inspection, AIR metadata, and compiled mutants"
        ),
        "preprocessedNormalPath": preprocessed, "airCallGraphAttestation": callgraph,
        "runner": runner_evidence,
        "devices": {"normal": normal_device, "repeat": repeat_device,
                    "default": default_device, "countUnderrun": under_device},
        "commands": {"swift": swift_command, "preprocess": preprocess_command,
                     "compilation": compilation,
                     "dispatch": {"normal": normal_command, "repeat": repeat_command,
                                  "default": default_command, "countUnderrun": under_command,
                                  "mutants": mutant_commands}},
        "sourceAggregateBefore": source_before, "sourceAggregateAfter": source_after,
        "provenanceBefore": provenance_before, "provenanceAfter": provenance_after,
        "artifacts": artifacts,
        "limitations": [
            "The probe validates but does not construct ObserverStateV2; worldline integration and tetrad transport remain unproven.",
            "Analytic exact-horizon source events generally become nearby float32 events; packed r-rPlus and Delta residuals are reported without an exact-horizon Metal claim.",
            "massSolar, r_g, and t_g are finite-positive consumed metadata; their dimensional consistency is not established by KS-OBS-1b.",
            "The probe is zero-aperture and fast-light launch algebra only; shutter, slow-light source time, aperture, diffraction, and sensor response are outside scope.",
            "Actual execution is on the reported Apple GPU; cross-device binary32 portability remains untested.",
            "No external worldline/tetrad-transport or pbrt flat-camera comparison is promoted by this report.",
        ],
    }
    report_path = out / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                           encoding="utf-8")
    print(json.dumps({"report": str(report_path), "sha256": sha256(report_path),
                      "status": report["status"], "fixtureCount": len(rows),
                      "validFixtureCount": valid_count,
                      "mutantCount": len(MUTANTS)}, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
