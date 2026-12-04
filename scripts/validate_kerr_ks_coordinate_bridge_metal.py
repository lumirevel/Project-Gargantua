#!/usr/bin/env python3
"""Actual Apple-Metal gate for the validation-only KS-GEO-3 chart bridge.

The Metal binary32 readback is compared with the independent binary64 module
``validate_kerr_ks_coordinate_bridge_reference`` after the fixed ABI input has
been rounded to float32.  Passing remains PASS-SCOPED: the renderer does not
dispatch through these primitives.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import validate_kerr_ks_coordinate_bridge_reference as reference
from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
PAIR_INPUTS = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_coordinate_bridge_metal")
MARKER = 0x4B534342
VERSION = 1
SOURCE_BL = 1
INPUT = struct.Struct("<4I28f")
OUTPUT = struct.Struct("<8I72f")
KERNEL = "kerrKSCoordinateBridgeProbeV1"
ENABLE = "BH_ENABLE_KS_COORDINATE_BRIDGE_PROBE"
MUTATE_BL = "BH_KS_COORDINATE_BRIDGE_MUTATE_BL_COVECTOR"
MUTATE_CART = "BH_KS_COORDINATE_BRIDGE_MUTATE_CARTESIAN_A_SIGN"

FLOAT32_EPSILON = 2.0 ** -23
# Declared before the strengthened dispatch.  These are operation/conditioning
# budgets, not observed-maximum multipliers: 64 eps covers the short
# safe-precise chart expressions. Homogeneous P/dX fields add eps*kappa per
# row; reported residuals use a separate additive 128 eps reduction reserve
# plus an explicit factor-two first-order polar/BL term 2 eps*kappa.
# Hamiltonian and contraction reductions receive explicit 256/1024-operation
# envelopes. The affine homogeneity cap is independent of field amplitude
# because every sweep factor is an exact power of two.
TOLERANCES: Mapping[str, float] = {
    "coordinateScaled": 64.0 * FLOAT32_EPSILON,
    "homogeneousFieldBase": 64.0 * FLOAT32_EPSILON,
    "homogeneousFieldConditionMultiplier": FLOAT32_EPSILON,
    "shiftScaled": 64.0 * FLOAT32_EPSILON,
    "hamiltonianTermScaled": 256.0 * FLOAT32_EPSILON,
    "contractionHomogeneous": 1024.0 * FLOAT32_EPSILON,
    "identityHomogeneous": 64.0 * FLOAT32_EPSILON,
    "geometryScaled": 64.0 * FLOAT32_EPSILON,
    "reportedResidualBase": 128.0 * FLOAT32_EPSILON,
    "reportedResidualConditionMultiplier": 2.0 * FLOAT32_EPSILON,
    "affineHomogeneity": 32.0 * FLOAT32_EPSILON,
    "affineNormalizedNull": 256.0 * FLOAT32_EPSILON,
}


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}
guard CommandLine.arguments.count == 5 else { die("usage: runner METALLIB INPUT OUTPUT COUNT") }
guard let count = Int(CommandLine.arguments[4]), count > 0 else { die("invalid count") }
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
guard input.count == count * 128 else { die("input stride is not 128 bytes") }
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
guard let function = try? library.makeFunction(name: "kerrKSCoordinateBridgeProbeV1", constantValues: constants) else {
    die("bridge probe kernel absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(bytes: bytes, length: bytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(length: count * 320, options: .storageModeShared),
      let command = queue.makeCommandBuffer(), let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), 0, count * 320)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(inputBuffer, offset: 0, index: 0)
encoder.setBuffer(outputBuffer, offset: 0, index: 1)
var rowCount = UInt32(count)
encoder.setBytes(&rowCount, length: MemoryLayout<UInt32>.stride, index: 2)
let width = min(count, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(MTLSize(width: count, height: 1, depth: 1),
                        threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
encoder.endEncoding()
command.commit()
command.waitUntilCompleted()
guard command.status == .completed else { die("Metal command failed: \(String(describing: command.error))") }
try Data(bytes: outputBuffer.contents(), count: count * 320).write(
    to: URL(fileURLWithPath: CommandLine.arguments[3]))
let summary: [String: Any] = ["device": device.name, "registryID": String(device.registryID),
    "rowCount": count, "inputStrideBytes": 128, "outputStrideBytes": 320,
    "threadExecutionWidth": pipeline.threadExecutionWidth]
let data = try JSONSerialization.data(withJSONObject: summary, options: [.sortedKeys])
FileHandle.standardOutput.write(data); FileHandle.standardOutput.write(Data("\n".utf8))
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


def run(command: Sequence[str], *, log: Path, environment: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    xcode = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode.is_dir():
        env["DEVELOPER_DIR"] = str(xcode)
    if environment:
        env.update(environment)
    completed = subprocess.run(list(command), cwd=ROOT, env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise ValidationError(f"command failed ({completed.returncode}): {' '.join(command)}\n{completed.stdout}")
    return completed


def source_aggregate() -> dict[str, Any]:
    prefix = "$(SRCROOT)/"
    entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    relative = [line[len(prefix):] for line in entries if line.startswith(prefix)]
    if len(relative) != len(entries) or relative != sorted(set(relative)):
        raise ValidationError("noncanonical renderer source list")
    digest = hashlib.sha256()
    members = []
    for item in relative:
        path = ROOT / item
        file_hash = sha256(path)
        size = path.stat().st_size
        digest.update(item.encode() + b"\0" + file_hash.encode() + b"\0" + str(size).encode() + b"\n")
        members.append({"path": item, "sha256": file_hash, "byteCount": size})
    return {"sourceAggregateSHA256": digest.hexdigest(), "members": members,
            "sourceListSHA256": sha256(PAIR_INPUTS)}


def custom_null_source(chart: str, spin: float, domain: str, branch: int) -> dict[str, Any]:
    # Fixture geometry is generated at the exact binary32 ABI parameters, not
    # at a nearby Python literal that is rounded only after r_+ is evaluated.
    a, mass = f32(spin), f32(1.0)
    if abs(a) == mass:
        r_plus = mass
    else:
        r_plus, _, _ = reference.horizon(a, mass)
    if domain == "bl-representable-exterior":
        # BL is not horizon regular.  Keep the actual binary32 BL roundtrip on
        # a declared representable exterior surface; the direct
        # spherical-KS fixture below owns the horizon-regular coverage.
        r, theta = max(3.0 * mass, r_plus + 0.5 * mass), 1.19
    elif domain == "bl-conditioning-stress":
        r, theta = r_plus + 2.5e-3, 1.19
    elif domain == "horizon-regular":
        r, theta = max(r_plus - 0.035, 0.35), 1.37
    elif domain in {"exact-horizon", "exact-extremal-horizon"}:
        r, theta = r_plus, 1.27
    elif domain == "exact-extremal-exterior":
        r, theta = 2.25 * mass, 0.91
    elif domain == "near-axis":
        r, theta = 4.7, 2.5e-4
    else:
        r, theta = 7.2, 1.03
    xs = (0.31, r, theta, -2.41 + 0.11 * branch)
    dxs = (0.27, -0.16, 0.19, 0.23)
    xc, _, _, _ = reference.spherical_to_cartesian(xs, (0.0, 0.0, 0.0, 0.0), dxs, a, mass)
    spatial = (0.63, -0.39, 0.52)
    pt = reference.null_p_t(xc, spatial, a, mass, branch)
    ps = reference.p_cart_to_spherical(xc, (pt, *spatial), a, mass)
    if chart == "spherical-ks":
        row = {"chart": chart, "x": xs, "p": ps, "dx": dxs}
    else:
        xb, pb, dxb = reference.spherical_to_bl(xs, ps, dxs, a, mass)
        row = {"chart": chart, "x": xb, "p": pb, "dx": dxb}
    return {**row, "spin": a / mass, "a": a, "mass": mass, "domain": domain,
            "null": True, "branch": branch}


def rounded_row(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "a": f32(row["a"]), "mass": f32(row["mass"]),
            "x": f32s(row["x"]), "p": f32s(row["p"]), "dx": f32s(row["dx"])}


def affine_scaled_row(row: dict[str, Any], scale: float, group: str) -> dict[str, Any]:
    return {**row, "p": f32s(tuple(scale * value for value in row["p"])),
            "domain": "affine-rescaling", "affineGroup": group,
            "affineScale": scale, "null": True}


def make_fixture() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    p_t_cycle = (-1.0, 0.0, 1.0)
    for index, spin in enumerate(reference.SPINS):
        rows.extend((
            rounded_row(reference.make_arbitrary_source("boyer-lindquist", spin, p_t_cycle[index % 3], index % 4)),
            rounded_row(reference.make_arbitrary_source("spherical-ks", spin, p_t_cycle[(index + 1) % 3], (index + 1) % 4)),
            rounded_row(custom_null_source("boyer-lindquist", spin, "exterior", -1)),
            rounded_row(custom_null_source("boyer-lindquist", spin, "bl-representable-exterior", 1)),
            rounded_row(custom_null_source("spherical-ks", spin, "near-axis", -1)),
            rounded_row(custom_null_source("spherical-ks", spin, "horizon-regular", 1)),
            rounded_row(custom_null_source("spherical-ks", spin, "exact-horizon", -1)),
        ))
    for spin in (-1.0, 1.0):
        rows.extend((
            rounded_row(custom_null_source("spherical-ks", spin,
                                           "exact-extremal-horizon", -1)),
            rounded_row(custom_null_source("spherical-ks", spin,
                                           "exact-extremal-exterior", 1)),
        ))
    affine_seeds = (
        ("horizon-plus0998", rounded_row(custom_null_source(
            "spherical-ks", 0.998, "exact-horizon", -1))),
        ("axis-plus05", rounded_row(custom_null_source(
            "spherical-ks", 0.5, "near-axis", 1))),
        ("bl-plus09", rounded_row(custom_null_source(
            "boyer-lindquist", 0.9, "bl-representable-exterior", -1))),
        ("extremal-minus1", rounded_row(custom_null_source(
            "spherical-ks", -1.0, "exact-extremal-horizon", 1))),
    )
    for group, seed in affine_seeds:
        for scale in (2.0 ** -8, 1.0, 2.0 ** 8):
            rows.append(affine_scaled_row(seed, scale, group))
    # Runtime fail-closed controls.  They are packed through the same ABI but
    # are not passed to the binary64 valid-state oracle.
    base = rounded_row(reference.make_arbitrary_source("spherical-ks", 0.5, 0.0, 0))
    close_negative = rounded_row(custom_null_source(
        "boyer-lindquist", 0.998, "bl-conditioning-stress", 1
    ))
    close_positive = rounded_row(custom_null_source(
        "boyer-lindquist", -0.998, "bl-conditioning-stress", -1
    ))
    adversarial_a = f32(0.998)
    adversarial_r_plus, _, _ = reference.horizon(adversarial_a, 1.0)
    adversarial_r = float32_steps_above(adversarial_r_plus, 8)
    shift_only_stress = {
        **base, "chart": "boyer-lindquist", "spin": adversarial_a,
        "a": adversarial_a, "mass": 1.0,
        "domain": "bl-shift-input-conditioning-stress",
        "x": (0.0, adversarial_r, 1.0, 0.2),
        # These lanes deliberately remove p/dX cancellation, so only the
        # r-rPlus shift-input conditioning can trigger status 8.
        "p": (0.0, 0.3, -0.2, 0.0),
        "dx": (0.0, 0.0, 0.1, 0.2),
        "expectedStatus": 8,
    }
    rows.extend((
        {**base, "domain": "invalid-exact-axis", "x": (base["x"][0], base["x"][1], 0.0, base["x"][3]), "expectedStatus": 4},
        {**base, "domain": "invalid-theta-branch", "x": (base["x"][0], base["x"][1], f32(2.0 * math.pi + 0.4), base["x"][3]), "expectedStatus": 4},
        {**rounded_row(reference.make_arbitrary_source("boyer-lindquist", 0.5, 1.0, 1)),
         "domain": "invalid-bl-interior", "x": (0.0, 1.0, 1.0, 0.2), "expectedStatus": 3},
        {**rounded_row(reference.make_arbitrary_source("boyer-lindquist", 0.998, -1.0, 2)),
         "domain": "invalid-extremal-bl", "a": 1.0, "expectedStatus": 3},
        {**base, "domain": "invalid-reserved-nonzero", "reserved0": (1.0, 0.0, 0.0, 0.0), "expectedStatus": 2},
        {**base, "domain": "invalid-reserved1-nonzero", "reserved1": (0.0, -1.0, 0.0, 0.0), "expectedStatus": 2},
        {**base, "domain": "invalid-reserved2-nonzero", "reserved2": (0.0, 0.0, 2.0, 0.0), "expectedStatus": 2},
        {**base, "domain": "invalid-parameters-w", "parametersW": 1.0, "expectedStatus": 2},
        {**base, "domain": "invalid-nan-position", "x": (math.nan, *base["x"][1:]), "expectedStatus": 2},
        {**base, "domain": "invalid-infinite-covector", "p": (base["p"][0], math.inf, *base["p"][2:]), "expectedStatus": 2},
        {**base, "domain": "invalid-header-marker", "headerMarker": MARKER ^ 1, "expectedStatus": 1},
        {**base, "domain": "invalid-header-version", "headerVersion": VERSION + 1, "expectedStatus": 1},
        {**base, "domain": "invalid-header-index", "headerIndexOffset": 1, "expectedStatus": 1},
        {**base, "domain": "invalid-header-unknown-flag", "headerFlags": 0x80000000, "expectedStatus": 1},
        {**close_negative, "expectedStatus": 8},
        {**close_positive, "expectedStatus": 8},
        shift_only_stress,
    ))
    return rows


def float32_ulp(value: float) -> float:
    value = f32(value)
    if not math.isfinite(value):
        return math.inf
    bits = struct.unpack("<I", struct.pack("<f", value))[0]
    if bits == 0:
        return f32(2.0 ** -149)
    next_value = struct.unpack("<f", struct.pack("<I", bits + 1))[0]
    return float(next_value - value)


def float32_steps_above(value: float, steps: int) -> float:
    base = f32(value)
    bits = struct.unpack("<I", struct.pack("<f", base))[0]
    return struct.unpack("<f", struct.pack("<I", bits + steps))[0]


def exact_horizon_diagnostics(fixtures: list[dict[str, Any]],
                              outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for index, row in enumerate(fixtures):
        if row["domain"] not in {"exact-horizon", "exact-extremal-horizon"}:
            continue
        mass, a = row["mass"], row["a"]
        r_plus = mass if abs(a) == mass else reference.horizon(a, mass)[0]
        ulp = float32_ulp(f32(r_plus))
        records.append({
            "fixtureIndex": index,
            "spin": a / mass,
            "domain": row["domain"],
            "analyticHorizonAtFloat32Parameters": r_plus,
            "sourceRadius": row["x"][1],
            "sourceRadiusErrorM": row["x"][1] - r_plus,
            "sourceRadiusErrorFloat32ULP": (row["x"][1] - r_plus) / ulp,
            "cartesianRecoveredRadius": outputs[index]["geometry"][0],
            "cartesianRecoveryErrorFloat32ULP": (
                outputs[index]["geometry"][0] - row["x"][1]
            ) / ulp,
            "status": list(outputs[index]["status"]),
            "exactExtremalParameters": abs(a) == mass and row["x"][1] == mass,
        })
    return records


def bl_conditioning_diagnostic(row: dict[str, Any]) -> dict[str, Any]:
    shift = reference.bl_shift(row["x"][1], row["a"], row["mass"])
    fp, gp = shift[2], shift[3]
    radial_a, radial_b = fp * row["p"][0], gp * row["p"][3]
    radial_result = row["p"][1] - radial_a - radial_b
    time_term = fp * row["dx"][1]
    time_result = row["dx"][0] + time_term
    phi_term = gp * row["dx"][1]
    phi_result = row["dx"][3] + phi_term
    def homogeneous_condition(numerator: float, result: float) -> float:
        if numerator == 0.0:
            return 1.0
        if result == 0.0:
            return math.inf
        return numerator / abs(result)
    condition = max(
        homogeneous_condition(abs(row["p"][1]) + abs(radial_a) + abs(radial_b), radial_result),
        homogeneous_condition(abs(row["dx"][0]) + abs(time_term), time_result),
        homogeneous_condition(abs(row["dx"][3]) + abs(phi_term), phi_result),
    )
    r_plus, _, _ = reference.horizon(row["a"], row["mass"])
    clearance = row["x"][1] - r_plus
    shift_input_condition = ((abs(row["x"][1]) + abs(r_plus)) / abs(clearance)
                             if clearance != 0.0 else math.inf)
    condition = max(condition, shift_input_condition)
    ulp = float32_ulp(f32(r_plus))
    return {
        "spin": row["a"] / row["mass"], "domain": row["domain"],
        "r": row["x"][1], "rPlusBinary64AtFloat32Parameters": r_plus,
        "clearanceM": clearance / row["mass"],
        "clearanceInFloat32ULPAtHorizon": clearance / ulp,
        "conditionNumberEstimate": condition,
        "shiftInputConditionEstimate": shift_input_condition,
        "eightOperationRelativeRoundoffEstimate": 8.0 * (2.0 ** -23) * condition,
        "admissionCeiling": 2.0 ** -10,
    }


def oracle(row: dict[str, Any]) -> dict[str, tuple[float, ...]]:
    x, p, dx, a, mass = row["x"], row["p"], row["dx"], row["a"], row["mass"]
    if row["chart"] == "boyer-lindquist":
        xs, ps, dxs, shift = reference.bl_to_spherical(x, p, dx, a, mass)
        hs, scale_source = reference.two_h_bl(x, p, a, mass)
    else:
        xs, ps, dxs, shift = x, p, dx, (0.0, 0.0, 0.0, 0.0)
        hs, scale_source = reference.two_h_spherical(x, p, a, mass)
    xc, pc, dxc, chart = reference.spherical_to_cartesian(xs, ps, dxs, a, mass)
    xsr, psr, dxsr, _ = reference.cartesian_to_spherical(xc, pc, dxc, a, mass)
    if row["chart"] == "boyer-lindquist":
        xr, pr, dxr = reference.spherical_to_bl(xsr, psr, dxsr, a, mass)
    else:
        xr, pr, dxr = xsr, psr, dxsr
    h_sph, scale_sph = reference.two_h_spherical(xs, ps, a, mass)
    h_cart, scale_cart = reference.two_h_cart(xc, pc, a, mass)
    contractions = (reference.dot(p, dx), reference.dot(ps, dxs), reference.dot(pc, dxc))
    cscale = max(*(abs(value) for value in contractions), 1.0)
    cspread = max(abs(contractions[0] - contractions[1]), abs(contractions[0] - contractions[2])) / cscale
    pphi = xc[1] * pc[2] - xc[2] * pc[1]
    hscale = max(scale_source, scale_sph, scale_cart, 1.0)
    hspread = max(abs(hs - h_sph), abs(h_sph - h_cart)) / hscale
    f, _ = reference.cart_geometry(xc, a, mass)
    return {
        "sourceX": tuple(x), "sourceP": tuple(p), "sourceDX": tuple(dx),
        "sphericalX": tuple(xs), "sphericalP": tuple(ps), "sphericalDX": tuple(dxs),
        "cartesianX": tuple(xc), "cartesianP": tuple(pc), "cartesianDX": tuple(dxc),
        "roundtripX": tuple(xr), "roundtripP": tuple(pr), "roundtripDX": tuple(dxr),
        "shifts": tuple(shift), "hamiltonians": (hs, h_sph, h_cart, scale_source),
        "contractions": (*contractions, cspread), "identities": (p[0], pc[0], p[3], pphi),
        "geometry": (reference.cartesian_radius(xc[1:], a), f, xsr[2], chart["rho2"]),
        "residuals": (reference.scaled_max(x, xr, True), reference.scaled_max(p, pr),
                      reference.scaled_max(dx, dxr), hspread),
    }


def write_fixture(path: Path, rows: list[dict[str, Any]]) -> None:
    payload = bytearray()
    for index, row in enumerate(rows):
        flags = row.get("headerFlags", SOURCE_BL if row["chart"] == "boyer-lindquist" else 0)
        reserved = (*row.get("reserved0", (0.0,) * 4), *row.get("reserved1", (0.0,) * 4),
                    *row.get("reserved2", (0.0,) * 4))
        payload += INPUT.pack(row.get("headerMarker", MARKER), row.get("headerVersion", VERSION),
                              index + row.get("headerIndexOffset", 0), flags,
                              *row["x"], *row["p"], *row["dx"],
                              row["a"], row["mass"], f32(0.03), row.get("parametersW", 0.0), *reserved)
    path.write_bytes(payload)


FIELD_NAMES = ("sourceX", "sourceP", "sourceDX", "sphericalX", "sphericalP", "sphericalDX",
               "cartesianX", "cartesianP", "cartesianDX", "roundtripX", "roundtripP", "roundtripDX",
               "shifts", "hamiltonians", "contractions", "identities", "geometry", "residuals")


def decode(path: Path, count: int) -> list[dict[str, Any]]:
    data = path.read_bytes()
    if len(data) != count * OUTPUT.size:
        raise ValidationError("unexpected output stride")
    rows = []
    for index in range(count):
        values = OUTPUT.unpack_from(data, index * OUTPUT.size)
        row: dict[str, Any] = {"header": values[:4], "status": values[4:8]}
        floats = values[8:]
        for field_index, name in enumerate(FIELD_NAMES):
            row[name] = tuple(floats[4 * field_index:4 * field_index + 4])
        rows.append(row)
    return rows


def scaled_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    return max(abs(a - b) / max(abs(b), 1.0) for a, b in zip(actual, expected))


def homogeneous_field_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    scale = max(max(abs(value) for value in expected), 2.0 ** -126)
    return max(abs(a - b) for a, b in zip(actual, expected)) / scale


def fixture_condition_number(row: dict[str, Any]) -> float:
    polar = 1.0 / max(abs(math.sin(row["x"][2])), 2.0 ** -126)
    condition = max(1.0, polar)
    if row["chart"] == "boyer-lindquist":
        condition = max(condition, bl_conditioning_diagnostic(row)["conditionNumberEstimate"])
    return condition


def affine_sweep_metrics(outputs: list[dict[str, Any]],
                         fixtures: list[dict[str, Any]],
                         references: list[dict[str, tuple[float, ...]] | None]) -> dict[str, Any]:
    groups = sorted({str(row["affineGroup"]) for row in fixtures if "affineGroup" in row})
    homogeneity_maximum = 0.0
    normalized_null_maximum = 0.0
    scale_sets: dict[str, list[float]] = {}
    group_rows: dict[str, list[int]] = {}
    no_underflow_or_overflow = True
    for group in groups:
        indices = [index for index, row in enumerate(fixtures)
                   if row.get("affineGroup") == group]
        group_rows[group] = indices
        scales = sorted(float(fixtures[index]["affineScale"]) for index in indices)
        scale_sets[group] = scales
        base_index = next(index for index in indices
                          if float(fixtures[index]["affineScale"]) == 1.0)
        base = outputs[base_index]
        base_reference = references[base_index]
        assert base_reference is not None
        # The unscaled seed has term scale >1 by construction, so its fourth
        # Hamiltonian lane is the physical sum(abs(terms)), not the unit floor.
        base_term_scale = float(base_reference["hamiltonians"][3])
        no_underflow_or_overflow = no_underflow_or_overflow and base_term_scale > 1.0
        for index in indices:
            scale = float(fixtures[index]["affineScale"])
            output = outputs[index]
            no_underflow_or_overflow = no_underflow_or_overflow and all(
                math.isfinite(value) for name in FIELD_NAMES for value in output[name]
            ) and any(value != 0.0 for value in fixtures[index]["p"])
            for field in ("sphericalP", "cartesianP", "roundtripP"):
                normalized = tuple(value / scale for value in output[field])
                homogeneity_maximum = max(
                    homogeneity_maximum,
                    homogeneous_field_error(normalized, base[field]),
                )
            contraction_scale = max(
                max(abs(value) for value in base["contractions"][:3]),
                2.0 ** -126,
            )
            homogeneity_maximum = max(
                homogeneity_maximum,
                max(abs(output["contractions"][lane] / scale -
                        base["contractions"][lane]) for lane in range(3)) /
                    contraction_scale,
            )
            homogeneity_maximum = max(
                homogeneity_maximum,
                max(abs(output["hamiltonians"][lane] / (scale * scale) -
                        base["hamiltonians"][lane]) for lane in range(3)) /
                    base_term_scale,
            )
            normalized_null_maximum = max(
                normalized_null_maximum,
                max(abs(output["hamiltonians"][lane])
                    for lane in range(3)) /
                    (base_term_scale * scale * scale),
            )
    return {
        "groupCount": len(groups),
        "groups": group_rows,
        "scaleSets": scale_sets,
        "homogeneityMaximum": homogeneity_maximum,
        "normalizedNullMaximum": normalized_null_maximum,
        "noUnderflowOrOverflow": no_underflow_or_overflow,
    }


def verify(outputs: list[dict[str, Any]], fixtures: list[dict[str, Any]], references: list[dict[str, tuple[float, ...]] | None]) -> tuple[dict[str, Any], dict[str, bool]]:
    valid_indices = [i for i, row in enumerate(fixtures) if "expectedStatus" not in row]
    invalid_indices = [i for i, row in enumerate(fixtures) if "expectedStatus" in row]
    legacy_errors: dict[str, float] = {name: 0.0 for name in FIELD_NAMES}
    budget_metrics = {
        "coordinateScaledMaximum": 0.0,
        "covectorHomogeneousMaximum": 0.0,
        "differentialHomogeneousMaximum": 0.0,
        "shiftScaledMaximum": 0.0,
        "hamiltonianTermScaledMaximum": 0.0,
        "contractionHomogeneousMaximum": 0.0,
        "identityHomogeneousMaximum": 0.0,
        "geometryScaledMaximum": 0.0,
        "reportedResidualToConditionBudgetMaximum": 0.0,
        "homogeneousFieldToConditionBudgetMaximum": 0.0,
        "maximumFixtureCondition": 0.0,
        "exactZeroComponentNormalizedMaximum": 0.0,
    }
    headers = 0
    statuses = 0
    finite_rows = 0
    max_reported = 0.0
    p_t_exact = True
    for index in valid_indices:
        output, expected = outputs[index], references[index]
        assert expected is not None
        expected_flags = SOURCE_BL if fixtures[index]["chart"] == "boyer-lindquist" else 0
        expected_chart = 1 if expected_flags == SOURCE_BL else 0
        headers += output["header"] == (MARKER, VERSION, index, expected_flags)
        statuses += (output["status"][0] == 0 and output["status"][1] == 15 and
                     output["status"][2] == expected_chart and output["status"][3] == 1)
        numeric = [value for name in FIELD_NAMES for value in output[name]]
        finite_rows += all(math.isfinite(value) for value in numeric)
        for name in FIELD_NAMES:
            legacy_errors[name] = max(
                legacy_errors[name], scaled_error(output[name], expected[name])
            )
        condition = fixture_condition_number(fixtures[index])
        budget_metrics["maximumFixtureCondition"] = max(
            budget_metrics["maximumFixtureCondition"], condition
        )
        homogeneous_cap = max(
            TOLERANCES["homogeneousFieldBase"],
            TOLERANCES["homogeneousFieldConditionMultiplier"] * condition,
        )
        # Fixed reduction budget plus a factor-two first-order chart
        # propagation allowance.  Addition is intentional: even a
        # well-conditioned row still pays the reduction cost, while polar/BL
        # conditioning cannot consume that fixed reserve.
        residual_cap = (
            TOLERANCES["reportedResidualBase"] +
            TOLERANCES["reportedResidualConditionMultiplier"] * condition
        )
        for field in ("sourceX", "sphericalX", "cartesianX", "roundtripX"):
            budget_metrics["coordinateScaledMaximum"] = max(
                budget_metrics["coordinateScaledMaximum"],
                scaled_error(output[field], expected[field]),
            )
        for field in ("sourceP", "sphericalP", "cartesianP", "roundtripP"):
            error = homogeneous_field_error(output[field], expected[field])
            budget_metrics["covectorHomogeneousMaximum"] = max(
                budget_metrics["covectorHomogeneousMaximum"], error
            )
            budget_metrics["homogeneousFieldToConditionBudgetMaximum"] = max(
                budget_metrics["homogeneousFieldToConditionBudgetMaximum"],
                error / homogeneous_cap,
            )
            scale = max(max(abs(value) for value in expected[field]), 2.0 ** -126)
            for actual_value, expected_value in zip(output[field], expected[field]):
                if expected_value == 0.0:
                    budget_metrics["exactZeroComponentNormalizedMaximum"] = max(
                        budget_metrics["exactZeroComponentNormalizedMaximum"],
                        abs(actual_value) / scale,
                    )
        for field in ("sourceDX", "sphericalDX", "cartesianDX", "roundtripDX"):
            error = homogeneous_field_error(output[field], expected[field])
            budget_metrics["differentialHomogeneousMaximum"] = max(
                budget_metrics["differentialHomogeneousMaximum"], error
            )
            budget_metrics["homogeneousFieldToConditionBudgetMaximum"] = max(
                budget_metrics["homogeneousFieldToConditionBudgetMaximum"],
                error / homogeneous_cap,
            )
        budget_metrics["shiftScaledMaximum"] = max(
            budget_metrics["shiftScaledMaximum"],
            scaled_error(output["shifts"], expected["shifts"]),
        )
        term_scale = max(abs(expected["hamiltonians"][3]), 2.0 ** -126)
        h_error = max(
            max(abs(output["hamiltonians"][lane] -
                    expected["hamiltonians"][lane]) for lane in range(3)) /
                term_scale,
            abs(output["hamiltonians"][3] - expected["hamiltonians"][3]) /
                term_scale,
        )
        budget_metrics["hamiltonianTermScaledMaximum"] = max(
            budget_metrics["hamiltonianTermScaledMaximum"], h_error
        )
        contraction_scale = max(
            max(abs(value) for value in expected["contractions"][:3]),
            2.0 ** -126,
        )
        contraction_error = max(
            max(abs(output["contractions"][lane] -
                    expected["contractions"][lane]) for lane in range(3)) /
                contraction_scale,
            abs(output["contractions"][3] - expected["contractions"][3]),
        )
        budget_metrics["contractionHomogeneousMaximum"] = max(
            budget_metrics["contractionHomogeneousMaximum"], contraction_error
        )
        budget_metrics["identityHomogeneousMaximum"] = max(
            budget_metrics["identityHomogeneousMaximum"],
            homogeneous_field_error(output["identities"], expected["identities"]),
        )
        budget_metrics["geometryScaledMaximum"] = max(
            budget_metrics["geometryScaledMaximum"],
            scaled_error(output["geometry"], expected["geometry"]),
        )
        reported = max(*output["residuals"], output["contractions"][3])
        budget_metrics["reportedResidualToConditionBudgetMaximum"] = max(
            budget_metrics["reportedResidualToConditionBudgetMaximum"],
            reported / residual_cap,
        )
        max_reported = max(max_reported, *output["residuals"], output["contractions"][3])
        p_t_exact = p_t_exact and output["identities"][0] == output["identities"][1] == fixtures[index]["p"][0]
    invalid_correct = sum(outputs[i]["status"][0] == fixtures[i]["expectedStatus"] for i in invalid_indices)
    invalid_headers = sum(outputs[i]["header"][:3] == (MARKER, VERSION, i) for i in invalid_indices)
    invalid_finite = sum(all(math.isfinite(value) for name in FIELD_NAMES for value in outputs[i][name])
                         for i in invalid_indices)
    affine = affine_sweep_metrics(outputs, fixtures, references)
    utilization = {
        "coordinate": budget_metrics["coordinateScaledMaximum"] /
            TOLERANCES["coordinateScaled"],
        "homogeneousCovectorOrDifferential":
            budget_metrics["homogeneousFieldToConditionBudgetMaximum"],
        "shift": budget_metrics["shiftScaledMaximum"] /
            TOLERANCES["shiftScaled"],
        "hamiltonian": budget_metrics["hamiltonianTermScaledMaximum"] /
            TOLERANCES["hamiltonianTermScaled"],
        "contraction": budget_metrics["contractionHomogeneousMaximum"] /
            TOLERANCES["contractionHomogeneous"],
        "identity": budget_metrics["identityHomogeneousMaximum"] /
            TOLERANCES["identityHomogeneous"],
        "geometry": budget_metrics["geometryScaledMaximum"] /
            TOLERANCES["geometryScaled"],
        "reportedResidual":
            budget_metrics["reportedResidualToConditionBudgetMaximum"],
        "affineHomogeneity": affine["homogeneityMaximum"] /
            TOLERANCES["affineHomogeneity"],
        "affineNormalizedNull": affine["normalizedNullMaximum"] /
            TOLERANCES["affineNormalizedNull"],
    }
    metrics = {"rowCount": len(fixtures), "validRowCount": len(valid_indices),
               "invalidRowCount": len(invalid_indices), "validHeaderCount": headers,
               "validStatusCount": statuses, "finiteValidRowCount": finite_rows,
               "invalidExpectedStatusCount": invalid_correct,
               "invalidCanonicalOutputHeaderCount": invalid_headers,
               "finiteInvalidRowCount": invalid_finite,
               "legacyUnitFloorFieldScaledMaximaDiagnosticOnly": legacy_errors,
               "roundoffBudgetMetrics": budget_metrics,
               "roundoffBudgetUtilization": utilization,
               "affineRescaling": affine,
               "reportedInvariantResidualMaximum": max_reported,
               "pTBitIdentity": p_t_exact}
    checks = {
        "actualKernelHeaderAndIndexValid": headers == len(valid_indices),
        "allValidRowsCompleteAllFourStages": statuses == len(valid_indices),
        "allValidOutputsFinite": finite_rows == len(valid_indices),
        "allMalformedInputsFailClosedWithExpectedReason": invalid_correct == len(invalid_indices),
        "malformedInputsReturnCanonicalFiniteDiagnosticRecords": (
            invalid_headers == len(invalid_indices) and invalid_finite == len(invalid_indices)),
        "coordinatesMatchBinary64OracleWithin64EpsilonBudget": (
            budget_metrics["coordinateScaledMaximum"] <= TOLERANCES["coordinateScaled"]),
        "homogeneousCovectorAndDifferentialFieldsMeetConditionBudget": (
            budget_metrics["homogeneousFieldToConditionBudgetMaximum"] <= 1.0),
        "exactZeroComponentsMeetHomogeneousAbsoluteBudget": (
            budget_metrics["exactZeroComponentNormalizedMaximum"] <=
            TOLERANCES["homogeneousFieldBase"]),
        "BLShiftsMatchBinary64OracleWithin64EpsilonBudget": (
            budget_metrics["shiftScaledMaximum"] <= TOLERANCES["shiftScaled"]),
        "HamiltoniansMeet256EpsilonTermScaledBudget": (
            budget_metrics["hamiltonianTermScaledMaximum"] <=
            TOLERANCES["hamiltonianTermScaled"]),
        "oneFormContractionsMeet1024EpsilonHomogeneousBudget": (
            budget_metrics["contractionHomogeneousMaximum"] <=
            TOLERANCES["contractionHomogeneous"]),
        "pTAndPPhiMeet64EpsilonHomogeneousBudget": (
            budget_metrics["identityHomogeneousMaximum"] <=
            TOLERANCES["identityHomogeneous"]),
        "geometryMeets64EpsilonBudget": (
            budget_metrics["geometryScaledMaximum"] <= TOLERANCES["geometryScaled"]),
        "reportedResidualsMeetPerFixtureConditionBudget": (
            budget_metrics["reportedResidualToConditionBudgetMaximum"] <= 1.0),
        "affineSweepPContractionAndHamiltonianHomogeneity": (
            affine["groupCount"] == 4 and
            all(scales == [2.0 ** -8, 1.0, 2.0 ** 8]
                for scales in affine["scaleSets"].values()) and
            affine["homogeneityMaximum"] <= TOLERANCES["affineHomogeneity"]),
        "affineSweepNormalizedNullResidualBounded": (
            affine["normalizedNullMaximum"] <= TOLERANCES["affineNormalizedNull"]),
        "affineSweepHasNoUnderflowOrOverflow": affine["noUnderflowOrOverflow"],
        "pTIsPreservedBitExactlyWithoutSignForcing": p_t_exact,
    }
    return metrics, checks


def compile_runner(out: Path) -> tuple[Path, list[str], dict[str, Any]]:
    source = out / "bridge_runner.swift"
    binary = out / "bridge_runner"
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
    return binary, command, {"source": str(source), "sourceSHA256": sha256(source), "binary": str(binary),
                             "binarySHA256": sha256(binary), "hardwareArm64Capability": arm64,
                             "targetArchitecture": architecture, "fileDescription": file_description,
                             "lipoArchitectures": lipo}


def compile_library(out: Path, label: str, macro: str | None) -> tuple[Path, list[str], list[str]]:
    air, library = out / f"bridge_{label}.air", out / f"bridge_{label}.metallib"
    command = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
               f"-D{ENABLE}=1"]
    if macro:
        command.append(f"-D{macro}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, log=out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)]
    run(link, log=out / f"metallib_{label}.log")
    return library, command, link


def dispatch(runner: Path, library: Path, inputs: Path, output: Path, count: int, log: Path) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    command = [str(runner), str(library), str(inputs), str(output), str(count)]
    completed = run(command, log=log)
    device = json.loads(completed.stdout.strip().splitlines()[-1])
    return decode(output, count), device, command


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    source_before = source_aggregate()
    gr_source = GR_MATH.read_text(encoding="utf-8")
    volume_source = read_source(VOLUME_RT)
    source_text = gr_source + volume_source
    kernel_position = volume_source.find(f"kernel void {KERNEL}(")
    guard_position = volume_source.rfind(f"#if defined({ENABLE})", 0, kernel_position)
    guarded_prefix = volume_source[guard_position:kernel_position] if guard_position >= 0 else ""
    guarded_kernel = (kernel_position >= 0 and guard_position >= 0 and
                      "#endif" not in guarded_prefix and
                      f"({ENABLE})" in guarded_prefix)
    pair_entries = [member["path"] for member in source_before["members"]]
    dispatch_tokens = (KERNEL, ENABLE)
    unexpected_dispatch_references = []
    for relative in pair_entries:
        path = ROOT / relative
        if path.suffix not in {".swift", ".metal", ".metalh"}:
            continue
        text_value = path.read_text(encoding="utf-8")
        if any(token in text_value for token in dispatch_tokens) and relative not in {
            "Blackhole/Metal/volume_rt.metal",
            "Blackhole/Metal/Validation/ks_coordinate_bridge.metalh",
        }:
            unexpected_dispatch_references.append(relative)
    project_text = (ROOT / "Blackhole.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    production_dispatch_absent = (not unexpected_dispatch_references and
                                  not any(token in project_text for token in dispatch_tokens))
    validator_paths = (Path(__file__).resolve(), Path(reference.__file__).resolve())
    validator_hashes_before = {str(path): sha256(path) for path in validator_paths}
    source_contract = {"bridgeFunctionsPresent": all(token in source_text for token in (
        "kerr_ks_bl_to_spherical", "kerr_ks_spherical_to_cartesian", "kerr_ks_cartesian_to_spherical",
        "kerr_ks_spherical_to_bl")), "probeKernelPresent": KERNEL in source_text,
        "probeKernelLexicallyInsideOptInGuard": guarded_kernel,
        "singleProbeDefinition": volume_source.count(f"kernel void {KERNEL}(") == 1,
        "mutantsPresent": MUTATE_BL in source_text and MUTATE_CART in source_text,
        "fixedABIPresent": "KerrKSCoordinateBridgeInputV1" in source_text and "KerrKSCoordinateBridgeOutputV1" in source_text,
        "canonicalThetaFailsClosed": "theta > 0.0 && theta < M_PI" in source_text,
        "reservedInputLanesMustBeZero": all(token in source_text for token in (
            "any(input.reserved0 != float4(0.0))", "any(input.reserved1 != float4(0.0))",
            "any(input.reserved2 != float4(0.0))")),
        "BLConditioningAdmissionPresent": "KerrKSBLBridgeMaxEstimatedRelativeRoundoff" in source_text,
        "termScaleUsesMaxSumAbsWithoutUnitOffset": source_text.count("termScale = max(termScale, 1.0);") >= 2,
        "probeAbsentFromProductionSourceGraphAndBuildFlags": production_dispatch_absent,
        "probeNamesAbsentFromOtherMetalTranslationUnits": all(
            KERNEL not in path.read_text(encoding="utf-8") and
            ENABLE not in path.read_text(encoding="utf-8")
            for path in (ROOT / "Blackhole" / "Metal").rglob("*.metal")
            if path.resolve() != VOLUME_RT.resolve())}
    if not all(source_contract.values()):
        raise ValidationError(f"source contract failed: {source_contract}")
    fixtures = make_fixture()
    references = [None if "expectedStatus" in row else oracle(row) for row in fixtures]
    inputs = out / "fixture_float32.bin"
    write_fixture(inputs, fixtures)
    runner, swift_command, runner_evidence = compile_runner(out)
    libraries = {}
    commands = {}
    for label, macro in (("normal", None), ("mutate_bl_covector", MUTATE_BL), ("mutate_cartesian_sign", MUTATE_CART)):
        library, compile_command, link_command = compile_library(out, label, macro)
        libraries[label] = library
        commands[label] = {"compile": compile_command, "link": link_command}
    readbacks = {}
    devices = {}
    run_commands = {}
    for label, library in libraries.items():
        readbacks[label], devices[label], run_commands[label] = dispatch(
            runner, library, inputs, out / f"{label}.bin", len(fixtures), out / f"run_{label}.log")
    repeat, repeat_device, repeat_command = dispatch(
        runner, libraries["normal"], inputs, out / "normal_repeat.bin", len(fixtures), out / "run_normal_repeat.log")
    normal_metrics, normal_checks = verify(readbacks["normal"], fixtures, references)
    repeat_metrics, repeat_checks = verify(repeat, fixtures, references)
    mutant_results = {}
    for label in ("mutate_bl_covector", "mutate_cartesian_sign"):
        metrics, checks = verify(readbacks[label], fixtures, references)
        mutant_results[label] = {"metrics": metrics, "wouldPassNormalGate": all(checks.values()), "checks": checks}
    tampered_path = out / "tampered.bin"
    tampered = bytearray((out / "normal.bin").read_bytes())
    tampered[0] ^= 1
    tampered_path.write_bytes(tampered)
    _, tampered_checks = verify(decode(tampered_path, len(fixtures)), fixtures, references)
    source_after = source_aggregate()
    validator_hashes_after = {str(path): sha256(path) for path in validator_paths}
    conditioning = [bl_conditioning_diagnostic(row) for row in fixtures
                    if row["chart"] == "boyer-lindquist" and
                    row["domain"] in {"bl-representable-exterior", "bl-conditioning-stress",
                                      "bl-shift-input-conditioning-stress"}]
    horizon_records = exact_horizon_diagnostics(fixtures, readbacks["normal"])
    normal_bytes = (out / "normal.bin").read_bytes()
    repeat_bytes = (out / "normal_repeat.bin").read_bytes()
    safe_precise = all("-fno-fast-math" in commands[label]["compile"] and "-ffast-math" not in commands[label]["compile"] for label in commands)
    hardware_native = (runner_evidence["hardwareArm64Capability"] == "1" and
                       runner_evidence["targetArchitecture"] == "arm64" and
                       runner_evidence["lipoArchitectures"] == ["arm64"] and
                       "arm64" in runner_evidence["fileDescription"])
    required_spin_set = {f32(spin) for spin in reference.SPINS}
    near_axis_spin_set = {row["a"] for row in fixtures
                          if row["domain"] == "near-axis" and "expectedStatus" not in row}
    horizon_regular_spin_set = {row["a"] for row in fixtures
                                if row["domain"] == "horizon-regular" and "expectedStatus" not in row}
    malformed_runtime_domains = {
        "invalid-reserved-nonzero": 2, "invalid-reserved1-nonzero": 2,
        "invalid-reserved2-nonzero": 2, "invalid-parameters-w": 2,
        "invalid-theta-branch": 4, "invalid-nan-position": 2,
        "invalid-infinite-covector": 2, "invalid-header-marker": 1,
        "invalid-header-version": 1, "invalid-header-index": 1,
        "invalid-header-unknown-flag": 1,
    }
    malformed_runtime_ok = all(
        any(row["domain"] == domain and readbacks["normal"][index]["status"][0] == expected
            for index, row in enumerate(fixtures))
        for domain, expected in malformed_runtime_domains.items()
    )
    extremal_rows = [(index, row) for index, row in enumerate(fixtures)
                     if row["domain"] in {"exact-extremal-horizon",
                                          "exact-extremal-exterior"}]
    extremal_records = [{
        "fixtureIndex": index,
        "spin": row["a"] / row["mass"],
        "domain": row["domain"],
        "sourceRadius": row["x"][1],
        "status": list(readbacks["normal"][index]["status"]),
        "cartesianX": list(readbacks["normal"][index]["cartesianX"]),
    } for index, row in extremal_rows]
    exact_horizon_ok = (
        len(horizon_records) == len(reference.SPINS) + 2 and
        all(abs(record["sourceRadiusErrorFloat32ULP"]) <= 0.5 and
            abs(record["cartesianRecoveryErrorFloat32ULP"]) <= 2.0 and
            record["status"] == [0, 15, 0, 1]
            for record in horizon_records)
    )
    exact_extremal_ok = (
        {row["a"] for _, row in extremal_rows} == {-1.0, 1.0} and
        {row["domain"] for _, row in extremal_rows} == {
            "exact-extremal-horizon", "exact-extremal-exterior"} and
        all(row["chart"] == "spherical-ks" and
            readbacks["normal"][index]["status"] == (0, 15, 0, 1)
            for index, row in extremal_rows)
    )
    checks = {**normal_checks,
              "normalRepeatAlsoPasses": all(repeat_checks.values()),
              "readbackIsByteDeterministic": normal_bytes == repeat_bytes,
              "bothCompiledMutantsAreRejected": all(not result["wouldPassNormalGate"] for result in mutant_results.values()),
              "tamperedReadbackIsRejected": not all(tampered_checks.values()),
              "safePreciseMetalCompilation": safe_precise,
              "actualNativeArm64MetalRunner": hardware_native,
              "sourceAggregateStableDuringRun": source_before["sourceAggregateSHA256"] == source_after["sourceAggregateSHA256"],
              "validatorImplementationsStableDuringRun": validator_hashes_before == validator_hashes_after,
              "signedSpinNearAxisNearHorizonCoverage": (
                  near_axis_spin_set == required_spin_set and
                  horizon_regular_spin_set == required_spin_set),
              "pTNegativeZeroPositiveCoverage": {-1.0, 0.0, 1.0}.issubset({row["p"][0] for row in fixtures if "expectedStatus" not in row}),
              "malformedHeaderFlagsFiniteParametersAndAllReservedLanesRejected": malformed_runtime_ok,
              "BLConditioningStressFailsClosedSeparately": all(
                  readbacks["normal"][index]["status"][0] == 8
                  for index, row in enumerate(fixtures)
                  if row["domain"] in {"bl-conditioning-stress",
                                       "bl-shift-input-conditioning-stress"}),
              "BLRepresentableExteriorAndHorizonRegularSKSCoverageSeparated": (
                  {row["domain"] for row in fixtures} >= {"bl-representable-exterior", "horizon-regular"}),
              "directKSNearestFloat32ExactHorizonMapsToCartesian": exact_horizon_ok,
              "directKSExactExtremalPlusMinusMFixturesPass": exact_extremal_ok,
              "fixedABIReadbackLengthAndFiniteParsingProven": (
                  len(normal_bytes) == len(fixtures) * OUTPUT.size and
                  normal_metrics["finiteValidRowCount"] == normal_metrics["validRowCount"]),
              "probeAbsentFromProductionDispatch": source_contract["probeAbsentFromProductionSourceGraphAndBuildFlags"],
              }
    passed = all(checks.values())
    artifacts = {path.name: {"path": str(path), "sha256": sha256(path), "byteCount": path.stat().st_size}
                 for path in (inputs, out / "normal.bin", out / "normal_repeat.bin", out / "mutate_bl_covector.bin",
                              out / "mutate_cartesian_sign.bin", *libraries.values())}
    report = {"schema": "kerrKSCoordinateBridgeMetalValidationV2", "probeABI": "KerrKSCoordinateBridgeInput/OutputV1",
              "status": "PASS-SCOPED" if passed else "FAIL",
              "passed": passed, "scientificPromotionPassed": False, "productionCutoverProven": False,
              "scope": "actual native-arm64 Apple Metal binary32 coordinate/canonical-covector bridge probe",
              "sourceContract": source_contract, "fixtureCount": len(fixtures), "validFixtureCount": sum("expectedStatus" not in row for row in fixtures),
              "spins": list(reference.SPINS), "tolerances": dict(TOLERANCES), "metrics": normal_metrics,
              "mutantResults": mutant_results, "checks": checks, "devices": devices,
              "exactHorizonAndExtremal": {
                  "meaning": "r is the nearest binary32 value to analytic r_+ evaluated at the exact binary32 a,M ABI; extremal +/-M has exactly r_+=M",
                  "records": horizon_records,
                  "extremalHorizonAndExteriorRecords": extremal_records,
              },
              "roundoffBudgetContract": {
                  "float32Epsilon": FLOAT32_EPSILON,
                  "caps": dict(TOLERANCES),
                  "derivation": [
                      "64 eps base covers the short safe-precise chart/Jacobian expressions and zero-component absolute lanes",
                      "homogeneous P and dX use max(64 eps, eps*kappa) with per-fixture polar and admitted BL chart conditioning",
                      "2H is compared as error divided by common sum(abs(metric terms)); 256 eps covers transformed state plus quadratic reduction",
                      "one-form contractions use global homogeneous field scale and a 1024 eps reduction envelope",
                      "reported roundtrip/contraction diagnostic uses 128 eps + 2 eps*kappa: fixed reduction budget plus factor-two first-order chart propagation safety; affine physics is additionally checked with floor-free homogeneous ratios",
                      "affine factors are exact powers of two; normalized P, contraction, and 2H homogeneity use 32 eps while normalized null uses 256 eps",
                  ],
                  "portableMarginStatement": "declared binary32 safe-precise operation/conditioning budget; not fitted as a multiple of the observed maximum; cross-GPU execution remains required before a cross-device claim",
                  "observed": normal_metrics["roundoffBudgetMetrics"],
                  "budgetUtilization": normal_metrics["roundoffBudgetUtilization"],
                  "maximumBudgetUtilization": max(
                      normal_metrics["roundoffBudgetUtilization"].values()),
                  "minimumObservedHeadroomFactor": 1.0 / max(
                      normal_metrics["roundoffBudgetUtilization"].values()),
              },
              "blBinary32Conditioning": {
                  "policy": "heuristic screen eight*FLT_EPSILON*condition <= 2^-10; not a certified forward-error bound; failures return status 8 without repair",
                  "records": conditioning,
                  "termScaleDefinition": "max(sum(abs(metric contraction terms)), 1); the former additive +1 offset was removed before this evidence run",
              },
              "repeatDevice": repeat_device, "runner": runner_evidence, "commands": {"swift": swift_command,
                  "metal": commands, "dispatch": run_commands, "repeat": repeat_command},
              "sourceAggregateBefore": source_before, "sourceAggregateAfter": source_after,
              "validatorProvenance": {"before": validator_hashes_before, "after": validator_hashes_after},
              "productionDispatchScan": {"pairEntriesScanned": pair_entries,
                  "unexpectedReferences": unexpected_dispatch_references,
                  "projectBuildFlagsContainProbeMacro": any(token in project_text for token in dispatch_tokens)},
              "artifacts": artifacts,
              "limitations": ["Probe is opt-in and production dispatch is unchanged.",
                  "BL conversion remains exterior-only; direct spherical/Cartesian KS fixtures exercise horizon-regular points.",
                  "Tolerance values are declared operation/conditioning caps; observed maxima are reported separately and are not physical-model uncertainty.",
                  "Actual execution is Apple M1 Pro safe-precise binary32; cross-GPU portability is not yet evidenced.",
                  "This is not external GRRT promotion."]}
    report_path = out / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(report_path), "sha256": sha256(report_path), "status": report["status"]}, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
