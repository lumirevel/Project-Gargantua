#!/usr/bin/env python3
"""Dispatch the production native-HARM sampler and compare it to binary64.

This is the activation gate for ``grmhd_native_harm_dual_float4_v1``.  It
compiles the repository's complete Metal translation unit, uploads the exact
SHA-bound format-2 products as two RGBA32Float 3-D textures, dispatches
``grmhdNativeRuntimeProbeV2``, and compares direct raw-primitive plus
multidirection transport readback with the independent FMKS/HARM
post-interpolation closure oracle.

Passing remains deliberately scoped: it validates fast-light scalar primitive
sampling and closure, not an image, polarized transfer, or scientific
promotion of the whole renderer.
"""

from __future__ import annotations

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
from typing import Any, Mapping, Sequence

import numpy as np

from validate_grmhd_native_runtime_sampling import (
    close_interpolated_primitives,
    component_metrics,
    fmks_theta_derivatives,
    kerr_outer_horizon,
    ks_bl_phi_shift,
    load_native_dump,
    map_query_to_native,
    native_corner_preclosure,
    native_geometry,
    normalized_l2,
    sample_native_primitives,
    scalar_relative_metrics,
    sha256_file,
    vector_metrics,
)
from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
CONTRACT = ROOT / "docs" / "realism" / "native_hdf5_runtime_sampling_contract_v1.json"
RENDERER_SOURCE_LIST = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
DEFAULT_OUT = Path("/private/tmp/bh_grmhd_native_runtime_metal")
KERNEL = "grmhdNativeRuntimeProbeV2"
FORMAT = "grmhd_native_harm_dual_float4_v1"
NATIVE_GRID = struct.Struct("<8I24f")
PROBE_INPUT = struct.Struct("<4f")
PROBE_OUTPUT = struct.Struct("<4I48f")
PROBE_OUTPUT_VERSION = 2
PROBE_OUTPUT_STRIDE = PROBE_OUTPUT.size
NATIVE_REQUIRED_FLAGS = 0xFF
PRIMITIVE_NAMES = ("RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3")
TRANSPORT_DIRECTIONS = ("radial", "tangential", "polar", "nearB")

MUTATIONS: dict[str, str] = {
    "theta_over_pi": "BH_GRMHD_NATIVE_MUTATE_THETA_OVER_PI",
    "reverse_phi_shift": "BH_GRMHD_NATIVE_MUTATE_REVERSE_PHI_SHIFT",
    "omit_x3_half_cell": "BH_GRMHD_NATIVE_MUTATE_OMIT_X3_HALF_CELL",
    "axis_transpose": "BH_GRMHD_NATIVE_MUTATE_AXIS_TRANSPOSE",
    "channel_swap": "BH_GRMHD_NATIVE_MUTATE_CHANNEL_SWAP",
}


def renderer_source_aggregate() -> dict[str, Any]:
    """Mirror write_renderer_product_pair_manifest.sh's byte-exact ledger."""
    entries = RENDERER_SOURCE_LIST.read_text(encoding="utf-8").splitlines()
    if not entries or any(not entry for entry in entries):
        raise ValidationError("renderer product-pair source list is empty or contains blanks")
    relative_paths: list[str] = []
    prefix = "$(SRCROOT)/"
    for entry in entries:
        if not entry.startswith(prefix):
            raise ValidationError(f"invalid renderer source-list entry: {entry!r}")
        relative = entry[len(prefix):]
        if not relative or relative.startswith("../") or "/../" in relative:
            raise ValidationError(f"renderer source-list entry escapes root: {entry!r}")
        relative_paths.append(relative)
    if relative_paths != sorted(set(relative_paths)):
        raise ValidationError("renderer source-list entries must be unique and bytewise sorted")
    digest = hashlib.sha256()
    for relative in relative_paths:
        path = ROOT / relative
        if not path.is_file() or path.is_symlink():
            raise ValidationError(f"renderer product source is missing/non-regular: {path}")
        ledger_row = (
            relative.encode("utf-8") + b"\0" +
            sha256_file(path).encode("ascii") + b"\0" +
            str(path.stat().st_size).encode("ascii") + b"\n"
        )
        digest.update(ledger_row)
    return {
        "schema": "rendererProductPairSourceAggregateV1",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
        "sourceFileCount": len(relative_paths),
        "sourceAggregateSHA256": digest.hexdigest(),
        "sourceListPath": str(RENDERER_SOURCE_LIST),
        "sourceListSHA256": sha256_file(RENDERER_SOURCE_LIST),
    }


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 11 else {
    die("usage: runner METALLIB NATIVE INPUT OUTPUT VOL0 VOL1 WIDTH HEIGHT DEPTH COUNT")
}
let metallibURL = URL(fileURLWithPath: CommandLine.arguments[1])
let native = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[3]))
let outputURL = URL(fileURLWithPath: CommandLine.arguments[4])
let vol0 = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[5]))
let vol1 = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[6]))
guard let width = Int(CommandLine.arguments[7]),
      let height = Int(CommandLine.arguments[8]),
      let depth = Int(CommandLine.arguments[9]),
      let count = Int(CommandLine.arguments[10]),
      width >= 4, height >= 2, depth >= 2, count > 0 else {
    die("invalid dimensions/count")
}
guard native.count == 128 else { die("GRMHDNativeGridV1 ABI mismatch") }
guard input.count == count * 16 else { die("probe input ABI mismatch") }
let volumeBytes = width * height * depth * 16
guard vol0.count == volumeBytes, vol1.count == volumeBytes else {
    die("volume byte count mismatch")
}
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else { die("Metal device unavailable") }
let library = try device.makeLibrary(URL: metallibURL)
guard let function = library.makeFunction(name: "grmhdNativeRuntimeProbeV2") else {
    die("grmhdNativeRuntimeProbeV2 is absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let outputStride = 208

func makeVolume(_ data: Data) -> MTLTexture {
    let descriptor = MTLTextureDescriptor()
    descriptor.textureType = .type3D
    descriptor.pixelFormat = .rgba32Float
    descriptor.width = width
    descriptor.height = height
    descriptor.depth = depth
    descriptor.mipmapLevelCount = 1
    descriptor.usage = [.shaderRead]
    descriptor.storageMode = .shared
    guard let texture = device.makeTexture(descriptor: descriptor) else {
        die("3-D texture allocation failed")
    }
    data.withUnsafeBytes { raw in
        guard let base = raw.baseAddress else { die("empty volume") }
        texture.replace(
            region: MTLRegionMake3D(0, 0, 0, width, height, depth),
            mipmapLevel: 0,
            slice: 0,
            withBytes: base,
            bytesPerRow: width * 16,
            bytesPerImage: width * height * 16
        )
    }
    return texture
}

let texture0 = makeVolume(vol0)
let texture1 = makeVolume(vol1)
let nativeBytes = [UInt8](native)
let inputBytes = [UInt8](input)
guard let nativeBuffer = device.makeBuffer(
          bytes: nativeBytes, length: nativeBytes.count, options: .storageModeShared),
      let inputBuffer = device.makeBuffer(
          bytes: inputBytes, length: inputBytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(
          length: count * outputStride, options: .storageModeShared),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal buffer/command allocation failed")
}
memset(outputBuffer.contents(), 0, count * outputStride)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(nativeBuffer, offset: 0, index: 0)
encoder.setBuffer(inputBuffer, offset: 0, index: 1)
encoder.setBuffer(outputBuffer, offset: 0, index: 2)
encoder.setTexture(texture0, index: 0)
encoder.setTexture(texture1, index: 1)
let groupWidth = min(count, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(
    MTLSize(width: count, height: 1, depth: 1),
    threadsPerThreadgroup: MTLSize(width: groupWidth, height: 1, depth: 1)
)
encoder.endEncoding()
command.commit()
command.waitUntilCompleted()
guard command.status == .completed else {
    die("Metal command failed: \(String(describing: command.error))")
}
try Data(bytes: outputBuffer.contents(), count: count * outputStride).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rows": count,
    "nativeGridStride": 128,
    "inputStride": 16,
    "outputStride": outputStride,
    "texture": ["width": width, "height": height, "depth": depth],
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    pass


def run(
    command: Sequence[str], cwd: Path, log: Path,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command), cwd=cwd, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False, env=env,
    )
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"log={log}\n{completed.stdout[-4000:]}"
        )
    return completed


def resolve_product_path(meta_path: Path, raw: Any, fallback: str) -> Path:
    value = str(raw or fallback)
    path = Path(value)
    return path.resolve() if path.is_absolute() else (meta_path.parent / path).resolve()


def validate_product(meta_path: Path, source_path: Path) -> tuple[dict[str, Any], Path, Path]:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("format") != FORMAT:
        raise ValidationError(f"format-2 product required; got {meta.get('format')!r}")
    grid = meta.get("nativeRuntimeGridV1")
    if not isinstance(grid, Mapping) or grid.get("schema") != "GRMHDNativeGridV1":
        raise ValidationError("nativeRuntimeGridV1 is absent or invalid")
    if not all((
        grid.get("version") == 1,
        grid.get("byteSize") == 128,
        grid.get("primitiveFirstClosure") is True,
        grid.get("sourceFieldsFaithful") is True,
        grid.get("fastLight") is True,
        grid.get("memoryOrder") == ["x1", "x2", "x3", "channel"],
        grid.get("nativeShape") == [grid.get("n1"), grid.get("n2"), grid.get("n3")],
        grid.get("metalExtent") == {
            "width": grid.get("n3"), "height": grid.get("n2"),
            "depth": grid.get("n1"),
        },
        grid.get("scalarEncoding") == "little-endian-float32-no-log",
        all(grid.get(key) is False for key in (
            "logEncoded", "floorsApplied", "clampsApplied",
            "smoothingApplied", "cropped", "resampled",
        )),
        grid.get("uniformSingleLevel") is True,
        grid.get("periodicX3") is True,
        grid.get("chart") == "FMKS",
        grid.get("baseCoordinates") == "SPHERICAL_KS",
        list(grid.get("primitiveOrder", [])) == [
            "RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"
        ],
    )):
        raise ValidationError("format-2 native-grid contract is not fully admitted")
    storage = meta.get("nativeStoragePolicyV1", {})
    if not all((
        meta.get("memoryOrder") == grid.get("memoryOrder"),
        meta.get("nativeShape") == grid.get("nativeShape"),
        meta.get("metalExtent") == grid.get("metalExtent"),
        storage.get("schema") == "grmhdNativeStoragePolicyV1",
        storage.get("scalarEncoding") == "little-endian-float32-no-log",
        all(storage.get(key) is False for key in (
            "logEncoded", "floorsApplied", "clampsApplied",
            "smoothingApplied", "cropped", "resampled",
        )),
    )):
        raise ValidationError("format-2 storage-transform provenance is incomplete")
    source_meta = Path(str(meta.get("source", ""))).resolve()
    if source_meta != source_path.resolve():
        raise ValidationError(f"sidecar/source path mismatch: {source_meta} != {source_path}")
    source_sha = meta.get("sourceSHA256")
    source_provenance = meta.get("sourceProvenanceV1", {})
    producer = meta.get("producerProvenanceV1", {})
    if source_sha != sha256_file(source_path):
        raise ValidationError("sidecar/source SHA mismatch")
    if not all((
        source_provenance.get("schema") == "grmhdNativeHDF5SourceProvenanceV1",
        source_provenance.get("sourcePath") == str(source_path),
        source_provenance.get("sourceSHA256") == source_sha,
        source_provenance.get("sourceByteCount") == source_path.stat().st_size,
        source_provenance.get("primitiveDatasetPath") == "prims",
        source_provenance.get("primitiveDatasetDType") in {"<f4", ">f4", "=f4"},
        source_provenance.get("primitiveNamesDatasetPath") == "header/prim_names",
        producer.get("schema") == "grmhdNativeProductProducerV1",
        producer.get("writeMode") == "x1-slab-temporary-hash-verify-atomic-replace-metadata-last",
    )):
        raise ValidationError("source dataset/atomic producer provenance is incomplete")
    for label in ("builder", "contract"):
        path = Path(str(producer.get(f"{label}Path", "")))
        if (not path.is_file() or
                producer.get(f"{label}SHA256") != sha256_file(path)):
            raise ValidationError(f"stale format-2 {label} provenance")
    vol0 = resolve_product_path(meta_path, meta.get("vol0"), "vol0.bin")
    vol1 = resolve_product_path(meta_path, meta.get("vol1"), "vol1.bin")
    provenance = meta.get("volumeProvenanceV1", {})
    for path, key in ((vol0, "vol0SHA256"), (vol1, "vol1SHA256")):
        if not path.is_file() or provenance.get(key) != sha256_file(path):
            raise ValidationError(f"missing or stale hash-bound product: {path}")
    n1, n2, n3 = (int(grid[key]) for key in ("n1", "n2", "n3"))
    if (int(meta["width"]), int(meta["height"]), int(meta["depth"])) != (n3, n2, n1):
        raise ValidationError("HDF5 C-order to Metal width/height/depth mapping is wrong")
    expected = n1 * n2 * n3 * 16
    if vol0.stat().st_size != expected or vol1.stat().st_size != expected:
        raise ValidationError("format-2 volume byte count is invalid")
    return meta, vol0, vol1


def native_grid_bytes(meta: Mapping[str, Any]) -> bytes:
    n = meta["nativeRuntimeGridV1"]
    values = (
        1, 128, NATIVE_REQUIRED_FLAGS, 1,
        int(n["n1"]), int(n["n2"]), int(n["n3"]), 1,
        float(n["startx1"]), float(n["startx2"]), float(n["startx3"]), float(n["sourceSpin"]),
        float(n["dx1"]), float(n["dx2"]), float(n["dx3"]), float(n["rToRs"]),
        float(n["hslope"]), float(n["mksSmooth"]), float(n["polyAlpha"]), float(n["polyXt"]),
        float(n["gammaFluid"]), float(n["rLow"]), float(n["rHigh"]), float(n["betaCritical"]),
        float(n["gammaElectron"]), float(n["gammaIon"]), float(n["protonToElectronMassRatio"]), float(n["polyNorm"]),
        float(n["x1CenterMin"]), float(n["x1CenterMax"]), float(n["x2CenterMin"]), float(n["x2CenterMax"]),
    )
    payload = NATIVE_GRID.pack(*values)
    if len(payload) != 128:
        raise AssertionError("native grid ABI is not 128 bytes")
    return payload


def make_queries(dump: Any, count: int) -> np.ndarray:
    if count < 32:
        raise ValidationError("at least 32 queries are required")
    rng = np.random.default_rng(0x47524D48)
    center0 = dump.config.startx1 + 0.5 * dump.config.dx1
    exterior_x1 = math.log(kerr_outer_horizon(dump.spin) * (1.0 + 2.0e-4))
    q1_low = max(0.18, (exterior_x1 - center0) / dump.config.dx1 + 0.05)
    q1_high = dump.config.n1 - 1.18
    if not q1_high > q1_low:
        raise ValidationError("native grid has no exterior off-node radial query support")
    q1 = rng.uniform(q1_low, q1_high, count)
    q2 = rng.uniform(0.18, dump.config.n2 - 1.18, count)
    q3 = rng.uniform(-0.35, dump.config.n3 + 0.35, count)
    # Explicitly exercise both sides of the periodic x3 seam.
    q3[:8] = np.asarray([-0.31, -0.03, 0.03, 0.31, dump.config.n3 - 0.31,
                        dump.config.n3 - 0.03, dump.config.n3 + 0.03,
                        dump.config.n3 + 0.31])
    x1 = dump.config.startx1 + (q1 + 0.5) * dump.config.dx1
    x2 = dump.config.startx2 + (q2 + 0.5) * dump.config.dx2
    x3 = dump.config.startx3 + (q3 + 0.5) * dump.config.dx3
    theta = fmks_theta_derivatives(x1, x2, dump.config)[0]
    radius = np.exp(x1)
    phi_bl = x3 - ks_bl_phi_shift(radius, dump.spin)
    queries = np.stack([radius, theta, phi_bl, np.zeros(count)], axis=-1).astype("<f4")
    if np.any(~np.isfinite(queries)):
        raise ValidationError("generated nonfinite query")
    return queries


def cpu_reference(dump: Any, queries: np.ndarray, meta: Mapping[str, Any]) -> dict[str, np.ndarray]:
    # The GPU receives binary32 queries.  Convert those exact values to
    # binary64 before invoking the independent oracle.
    radius = queries[:, 0].astype(np.float64)
    theta = queries[:, 1].astype(np.float64)
    phi = queries[:, 2].astype(np.float64)
    plan = map_query_to_native(dump, radius, theta, phi, "BL")
    primitive = sample_native_primitives(dump, plan)
    n = meta["nativeRuntimeGridV1"]
    closed = close_interpolated_primitives(
        dump, plan, primitive, float(n["rLow"]), float(n["rHigh"]),
    )
    geometry = native_geometry(
        np.asarray(plan["x1"], dtype=np.float64),
        np.asarray(plan["x2"], dtype=np.float64),
        dump.spin,
        dump.config,
    )
    ks_cov = np.asarray(geometry["ksCov"])
    ks_con = np.asarray(geometry["ksCon"])
    lapse = 1.0 / np.sqrt(-ks_con[:, 0, 0])
    normal = -lapse[:, None] * ks_con[:, :, 0]
    e_r = np.zeros_like(normal)
    e_r[:, 1] = 1.0 / np.sqrt(ks_cov[:, 1, 1])
    e_theta = np.zeros_like(normal)
    e_theta[:, 2] = 1.0 / np.sqrt(ks_cov[:, 2, 2])
    phi_norm = np.sqrt(
        ks_cov[:, 3, 3]
        - ks_cov[:, 1, 3] * ks_cov[:, 1, 3] / ks_cov[:, 1, 1]
    )
    e_phi = np.zeros_like(normal)
    e_phi[:, 1] = -(ks_cov[:, 1, 3] / ks_cov[:, 1, 1]) / phi_norm
    e_phi[:, 3] = 1.0 / phi_norm

    u_ks = np.asarray(closed["uKS"])
    b_ks = np.asarray(closed["bKS"])
    b_squared = np.einsum(
        "...m,...mn,...n->...", b_ks, ks_cov, b_ks, optimize=True
    )
    if np.any(~np.isfinite(b_squared)) or np.any(b_squared <= 0.0):
        raise ValidationError("binary64 native transport requires nonzero magnetic field")
    b_magnitude = np.sqrt(b_squared)
    b_hat = b_ks / b_magnitude[:, None]

    # Construct a robust deterministic direction perpendicular to both u and
    # b in the fluid rest space.  The candidate with the largest projected
    # norm avoids a coordinate-axis degeneracy without fixture-specific logic.
    candidates = np.stack([e_r, e_theta, e_phi], axis=1)
    candidate_u = np.einsum(
        "...am,...mn,...n->...a", candidates, ks_cov, u_ks, optimize=True
    )
    perpendiculars = candidates + candidate_u[..., None] * u_ks[:, None, :]
    candidate_b = np.einsum(
        "...am,...mn,...n->...a", perpendiculars, ks_cov, b_hat, optimize=True
    )
    perpendiculars -= candidate_b[..., None] * b_hat[:, None, :]
    perpendicular_norm2 = np.einsum(
        "...am,...mn,...an->...a",
        perpendiculars, ks_cov, perpendiculars, optimize=True,
    )
    selected = np.argmax(perpendicular_norm2, axis=1)
    row = np.arange(perpendiculars.shape[0])
    selected_norm2 = perpendicular_norm2[row, selected]
    if np.any(~np.isfinite(selected_norm2)) or np.any(selected_norm2 <= 1.0e-12):
        raise ValidationError("binary64 near-B transverse direction is degenerate")
    perpendicular = perpendiculars[row, selected] / np.sqrt(selected_norm2)[:, None]
    near_b_sin = 1.0 / 4.0
    near_b_cos = math.sqrt(1.0 - near_b_sin * near_b_sin)
    near_b_direction = near_b_cos * b_hat + near_b_sin * perpendicular
    near_b_null = u_ks + near_b_direction

    future_null = np.stack(
        [normal + e_r, normal + e_phi, normal + e_theta, near_b_null], axis=1
    )
    null_residual = np.abs(np.einsum(
        "...am,...mn,...an->...a",
        future_null, ks_cov, future_null, optimize=True,
    ))
    q_cov = -np.einsum(
        "...mn,...an->...am", ks_cov, future_null, optimize=True
    )
    q_fluid = np.einsum("...am,...m->...a", q_cov, u_ks, optimize=True)
    pitch_numerator = np.abs(np.einsum(
        "...am,...m->...a", q_cov, b_ks, optimize=True
    ))
    cos_pitch = pitch_numerator / (q_fluid * b_magnitude[:, None])
    if (np.any(q_fluid <= 0.0) or np.any(~np.isfinite(cos_pitch)) or
            np.any(cos_pitch > 1.0 + 1.0e-10)):
        raise ValidationError("binary64 multidirection native transport probe is invalid")
    sin_pitch = np.sqrt(
        np.maximum(1.0 - np.minimum(cos_pitch, 1.0) ** 2, 0.0)
    )
    transport = np.stack(
        [q_fluid, 1.0 / q_fluid, sin_pitch,
         np.broadcast_to(b_magnitude[:, None], q_fluid.shape)], axis=-1,
    )
    return {
        "primitives": np.asarray(primitive),
        "rho": np.asarray(closed["rho"]),
        "thetae": np.asarray(closed["thetae"]),
        "beta": np.asarray(closed["beta"]),
        "b": np.asarray(closed["b"]),
        "b2": b_squared,
        "uKS": u_ks,
        "bKS": b_ks,
        "transportDirections": transport,
        "transportDirectionNullResidual": null_residual,
        "x1": np.asarray(plan["x1"]),
        "x2": np.asarray(plan["x2"]),
    }


def encode_inputs(queries: np.ndarray, path: Path) -> None:
    path.write_bytes(b"".join(PROBE_INPUT.pack(*(float(v) for v in row)) for row in queries))


def decode_outputs(path: Path, count: int) -> dict[str, np.ndarray]:
    raw = path.read_bytes()
    if len(raw) != count * PROBE_OUTPUT.size:
        raise ValidationError("Metal probe output ABI mismatch")
    header = np.empty((count, 4), dtype=np.uint32)
    values = np.empty((count, 48), dtype=np.float64)
    for index in range(count):
        row = PROBE_OUTPUT.unpack_from(raw, index * PROBE_OUTPUT.size)
        header[index] = row[:4]
        values[index] = row[4:]
    return {
        "header": header,
        "rho": values[:, 0], "thetae": values[:, 1],
        "x1": values[:, 2], "x2": values[:, 3],
        "beta": values[:, 4:7], "b2": values[:, 7],
        "b": values[:, 8:11], "residual": values[:, 12:15],
        "uKS": values[:, 16:20], "bKS": values[:, 20:24],
        "primitives": np.concatenate(
            [values[:, 24:28], values[:, 28:32]], axis=-1
        ),
        "transportDirections": np.stack(
            [values[:, 32:36], values[:, 36:40],
             values[:, 40:44], values[:, 44:48]], axis=1,
        ),
    }


def scaled_component_metrics(actual: np.ndarray, reference: np.ndarray) -> dict[str, Any]:
    lhs = np.asarray(actual, dtype=np.float64)
    rhs = np.asarray(reference, dtype=np.float64)
    scaled = np.abs(lhs - rhs) / np.maximum(np.abs(rhs), 1.0)
    return {
        "maximumScaledAbsolute": float(np.max(scaled)),
        "componentMaximumScaledAbsolute": [
            float(np.max(scaled[..., index])) for index in range(scaled.shape[-1])
        ],
        "normalizedL2": normalized_l2(lhs, rhs),
    }


def compile_metallib(out: Path, label: str, mutation: str | None) -> tuple[Path, list[str], list[str]]:
    air = out / f"native_runtime_{label}.air"
    metallib = out / f"native_runtime_{label}.metallib"
    command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
        "-DBH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE=1",
    ]
    if mutation is not None:
        command.append(f"-D{MUTATIONS[mutation]}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, ROOT, out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(metallib)]
    run(link, ROOT, out / f"metallib_{label}.log")
    return metallib, command, link


def dispatch(
    runner: Path, metallib: Path, native: Path, inputs: Path,
    output: Path, vol0: Path, vol1: Path, dims: tuple[int, int, int],
    count: int, log: Path,
) -> tuple[dict[str, np.ndarray], list[str], dict[str, Any]]:
    width, height, depth = dims
    command = [str(runner), str(metallib), str(native), str(inputs), str(output),
               str(vol0), str(vol1), str(width), str(height), str(depth), str(count)]
    completed = run(command, ROOT, log)
    return decode_outputs(output, count), command, json.loads(completed.stdout)


def mutation_separation(actual: Mapping[str, np.ndarray], mutated: Mapping[str, np.ndarray]) -> dict[str, Any]:
    good = (actual["header"][:, 1] == 0) & (mutated["header"][:, 1] == 0)
    status_change = float(np.mean(actual["header"][:, 1] != mutated["header"][:, 1]))
    if np.any(good):
        fields_a = np.concatenate([
            actual["primitives"],
            actual["rho"][:, None], actual["thetae"][:, None],
            actual["beta"], actual["b"],
            actual["transportDirections"].reshape(actual["rho"].shape[0], -1),
        ], axis=-1)[good]
        fields_b = np.concatenate([
            mutated["primitives"],
            mutated["rho"][:, None], mutated["thetae"][:, None],
            mutated["beta"], mutated["b"],
            mutated["transportDirections"].reshape(mutated["rho"].shape[0], -1),
        ], axis=-1)[good]
        delta = normalized_l2(fields_b, fields_a)
        maximum = float(np.max(np.abs(fields_b - fields_a)))
    else:
        delta, maximum = math.inf, math.inf
    return {
        "bothValidCount": int(np.count_nonzero(good)),
        "statusChangeFraction": status_change,
        "normalizedL2": float(delta),
        "maximumAbsolute": maximum,
        "detected": bool(status_change > 0.0 or delta > 2.0e-4),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--meta", type=Path, required=True)
    parser.add_argument(
        "--source-kind", choices=("synthetic", "public", "external"),
        default="external",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--queries", type=int, default=192)
    parser.add_argument("--skip-mutations", action="store_true")
    parser.add_argument(
        "--attest-meta", action="store_true",
        help="atomically bind this PASS report into the format-2 sidecar",
    )
    return parser.parse_args()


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
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise


def main() -> None:
    args = parse_args()
    if args.attest_meta and args.skip_mutations:
        raise SystemExit("--attest-meta requires all compiled Metal mutations")
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    source = args.source.resolve()
    meta_path = args.meta.resolve()
    if not source.is_file() or not meta_path.is_file():
        raise SystemExit("source HDF5 and format-2 sidecar are required")
    source_aggregate_before = renderer_source_aggregate()
    meta, vol0, vol1 = validate_product(meta_path, source)
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    tolerance = contract["tolerances"]
    primitive_tolerance = tolerance.get(
        "actualMetalPrimitiveScaledMaxAbsByChannel", {}
    )
    if (PROBE_OUTPUT_STRIDE != 208 or
            tuple(primitive_tolerance) != PRIMITIVE_NAMES or
            any(not (float(primitive_tolerance[name]) > 0.0)
                for name in PRIMITIVE_NAMES)):
        raise ValidationError("probe V2 ABI or primitive tolerance contract is invalid")
    dump = load_native_dump(source, args.source_kind)
    n = meta["nativeRuntimeGridV1"]
    if dump.shape != (int(n["n1"]), int(n["n2"]), int(n["n3"])):
        raise ValidationError("source HDF5/grid sidecar shape mismatch")

    native_path = out / "native_grid_v1.bin"
    input_path = out / "queries.bin"
    native_path.write_bytes(native_grid_bytes(meta))
    queries = make_queries(dump, args.queries)
    encode_inputs(queries, input_path)
    reference = cpu_reference(dump, queries, meta)
    oracle_plan = map_query_to_native(
        dump,
        queries[:, 0].astype(np.float64),
        queries[:, 1].astype(np.float64),
        queries[:, 2].astype(np.float64),
        "BL",
    )
    corner_closed = native_corner_preclosure(
        dump, oracle_plan, float(n["rLow"]), float(n["rHigh"])
    )

    runner_source = out / "native_runtime_runner.swift"
    runner = out / "native_runtime_runner"
    runner_source.write_text(SWIFT_RUNNER, encoding="utf-8")
    swift_prefix, swift_environment = swift_compile_prefix()
    swift_command = swift_prefix + [
        "-O", "-framework", "Foundation",
        "-framework", "Metal", str(runner_source), "-o", str(runner),
    ]
    run(swift_command, ROOT, out / "swift_compile.log", env=swift_environment)

    normal_lib, metal_command, link_command = compile_metallib(out, "normal", None)
    dims = (int(meta["width"]), int(meta["height"]), int(meta["depth"]))
    actual, runner_command, device = dispatch(
        runner, normal_lib, native_path, input_path, out / "normal.bin",
        vol0, vol1, dims, args.queries, out / "run_normal.log",
    )
    status = actual["header"][:, 1]
    headers_valid = bool(np.all(actual["header"][:, 0] == PROBE_OUTPUT_VERSION) and
                         np.all(actual["header"][:, 2] == np.arange(args.queries)) and
                         np.all(actual["header"][:, 3] == 1) and np.all(status == 0))
    finite = bool(all(np.all(np.isfinite(actual[key])) for key in
                      ("rho", "thetae", "x1", "x2", "beta", "b", "b2",
                       "residual", "uKS", "bKS", "primitives",
                       "transportDirections")))
    primitive_metrics = scaled_component_metrics(
        actual["primitives"], reference["primitives"]
    )
    transport_metrics = {
        direction: component_metrics(
            actual["transportDirections"][:, index, :],
            reference["transportDirections"][:, index, :],
        )
        for index, direction in enumerate(TRANSPORT_DIRECTIONS)
    }
    metrics: dict[str, Any] = {
        "rawInterpolatedPrimitives": {
            **primitive_metrics,
            "channelOrder": list(PRIMITIVE_NAMES),
            "channelMaximumScaledAbsolute": dict(zip(
                PRIMITIVE_NAMES,
                primitive_metrics["componentMaximumScaledAbsolute"],
            )),
        },
        "rho": scalar_relative_metrics(actual["rho"], reference["rho"]),
        "thetae": scalar_relative_metrics(actual["thetae"], reference["thetae"]),
        "beta": vector_metrics(actual["beta"], reference["beta"]),
        "b": vector_metrics(actual["b"], reference["b"]),
        "bSquared": scalar_relative_metrics(actual["b2"], reference["b2"]),
        "uKS": scaled_component_metrics(actual["uKS"], reference["uKS"]),
        "bKS": scaled_component_metrics(actual["bKS"], reference["bKS"]),
        "nativeTransportByDirection": transport_metrics,
        "binary64DirectionNullResidualMaximum": dict(zip(
            TRANSPORT_DIRECTIONS,
            [float(np.max(reference["transportDirectionNullResidual"][:, index]))
             for index in range(len(TRANSPORT_DIRECTIONS))],
        )),
        "nativeX12": component_metrics(
            np.stack([actual["x1"], actual["x2"]], axis=-1),
            np.stack([reference["x1"], reference["x2"]], axis=-1),
        ),
        "metalInvariantResidualMaximum": {
            "uNorm": float(np.max(actual["residual"][:, 0])),
            "uDotB": float(np.max(actual["residual"][:, 1])),
            "bFrame": float(np.max(actual["residual"][:, 2])),
        },
        "validStatusCount": int(np.count_nonzero(status == 0)),
        "probeABI": {
            "kernel": KERNEL,
            "version": PROBE_OUTPUT_VERSION,
            "outputStrideBytes": PROBE_OUTPUT_STRIDE,
            "runnerReportedOutputStrideBytes": int(device.get("outputStride", -1)),
        },
    }
    checks: dict[str, bool] = {
        "actualMetalReadbackHeadersValid": headers_valid,
        "actualMetalReadbackFinite": finite,
        "diagnosticProbeV2StrideMatches": int(device.get("outputStride", -1)) == PROBE_OUTPUT_STRIDE,
        "rhoMatchesBinary64Oracle": metrics["rho"]["maximumRelative"] <= float(tolerance["actualMetalScalarRelativeMax"]),
        "thetaeMatchesBinary64Oracle": metrics["thetae"]["maximumRelative"] <= float(tolerance["actualMetalScalarRelativeMax"]),
        "betaMatchesBinary64Oracle": metrics["beta"]["maximumAbsolute"] <= float(tolerance["actualMetalBetaMaxAbs"]),
        "bMatchesBinary64Oracle": metrics["b"]["maximumAbsolute"] <= float(tolerance["actualMetalBMaxAbs"]),
        "bSquaredMatchesBinary64Oracle": metrics["bSquared"]["maximumRelative"] <= float(tolerance["actualMetalBSquaredRelativeMax"]),
        "uKSMatchesBinary64Oracle": metrics["uKS"]["maximumScaledAbsolute"] <= float(tolerance["actualMetalFourVectorScaledMaxAbs"]),
        "bKSMatchesBinary64Oracle": metrics["bKS"]["maximumScaledAbsolute"] <= float(tolerance["actualMetalFourVectorScaledMaxAbs"]),
        "binary64TransportDirectionsAreNull": bool(
            np.max(reference["transportDirectionNullResidual"]) <= 1.0e-10
        ),
        "nativeCoordinateMappingMatches": metrics["nativeX12"]["maximumAbsolute"] <= float(tolerance["actualMetalNativeCoordinateMaxAbs"]),
        "metalClosureInvariantsWithinTolerance": bool(np.max(actual["residual"]) <= float(tolerance["actualMetalInvariantResidualMax"])),
    }
    for index, name in enumerate(PRIMITIVE_NAMES):
        checks[f"rawInterpolatedPrimitive{name}MatchesBinary64Oracle"] = (
            primitive_metrics["componentMaximumScaledAbsolute"][index]
            <= float(primitive_tolerance[name])
        )
    for direction in TRANSPORT_DIRECTIONS:
        checks[f"nativeTransport{direction[0].upper() + direction[1:]}MatchesBinary64Oracle"] = (
            transport_metrics[direction]["maximumAbsolute"]
            <= float(tolerance["actualMetalNativeTransportMaxAbs"])
        )
    closure_order_mutations = {
        "close_vectors_before_interpolation": normalized_l2(
            np.concatenate([corner_closed["beta"], corner_closed["b"]], axis=-1),
            np.concatenate([reference["beta"], reference["b"]], axis=-1),
        ),
        "close_thetae_before_interpolation": normalized_l2(
            corner_closed["thetae"], reference["thetae"]
        ),
    }
    checks["oracleMutationDetected_close_vectors_before_interpolation"] = (
        closure_order_mutations["close_vectors_before_interpolation"] > 1.0e-8
    )
    checks["oracleMutationDetected_close_thetae_before_interpolation"] = (
        closure_order_mutations["close_thetae_before_interpolation"] > 1.0e-8
    )

    mutation_metrics: dict[str, Any] = {}
    mutation_commands: dict[str, Any] = {}
    if not args.skip_mutations:
        for mutation in MUTATIONS:
            library, compile_command, mutation_link = compile_metallib(out, mutation, mutation)
            mutated, command, _ = dispatch(
                runner, library, native_path, input_path, out / f"{mutation}.bin",
                vol0, vol1, dims, args.queries, out / f"run_{mutation}.log",
            )
            witness = mutation_separation(actual, mutated)
            mutation_metrics[mutation] = witness
            mutation_commands[mutation] = {
                "metalCompile": compile_command, "metallib": mutation_link, "run": command,
            }
            checks[f"metalMutationDetected_{mutation}"] = bool(witness["detected"])

    source_aggregate_after = renderer_source_aggregate()
    if source_aggregate_after != source_aggregate_before:
        raise ValidationError(
            "renderer product-pair sources changed during actual-Metal validation"
        )

    failures = sorted(key for key, passed in checks.items() if not passed)
    report = {
        "schema": "grmhdNativeRuntimeMetalValidationV1",
        "status": "PASS-SCOPED" if not failures else "FAIL-RUN",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "runtimePrimitiveFirstOrderingProven": not failures,
        "runtimeNumericAgreementWithinDeclaredBinary32Tolerance": not failures,
        "runtimeMathematicalExactness": False,
        "queryCount": int(args.queries),
        "scope": (
            "actual Apple-GPU readback of the production format-2 FMKS/HARM primitive "
            "sampler, all eight raw common-trilinear primitive results, post-interpolation "
            "four-vector closure, EHT R-beta electron closure, and radial/tangential/"
            "polar/near-B covariant scalar transport invariants"
        ),
        "diagnosticProbeABI": {
            "kernel": KERNEL,
            "version": PROBE_OUTPUT_VERSION,
            "inputStrideBytes": PROBE_INPUT.size,
            "outputStrideBytes": PROBE_OUTPUT_STRIDE,
            "productionPackedParamsChanged": False,
        },
        "checks": checks,
        "failures": failures,
        "metrics": metrics,
        "fixedTolerancePolicy": {
            "source": str(CONTRACT),
            "sourceSHA256": sha256_file(CONTRACT),
            "values": {key: tolerance[key] for key in (
                "actualMetalScalarRelativeMax", "actualMetalBetaMaxAbs",
                "actualMetalBMaxAbs", "actualMetalBSquaredRelativeMax",
                "actualMetalPrimitiveScaledMaxAbsByChannel",
                "actualMetalFourVectorScaledMaxAbs",
                "actualMetalNativeTransportMaxAbs",
                "actualMetalNativeCoordinateMaxAbs", "actualMetalInvariantResidualMax",
            )},
            "rule": "one predeclared table for analytic, public-positive-spin, and analytic-negative-spin corpora; no per-fixture relaxation",
        },
        "metalMutationWitnesses": mutation_metrics,
        "closureOrderMutationWitnesses": closure_order_mutations,
        "device": device,
        "product": {
            "sourceKind": args.source_kind,
            "source": str(source), "sourceSHA256": sha256_file(source),
            "sourceSpin": float(dump.spin),
            "metadata": str(meta_path), "metadataSHA256": sha256_file(meta_path),
            "vol0": str(vol0), "vol0SHA256": sha256_file(vol0),
            "vol1": str(vol1), "vol1SHA256": sha256_file(vol1),
            "dimensions": {"widthX3": dims[0], "heightX2": dims[1], "depthX1": dims[2]},
        },
        "rendererProductPairSource": source_aggregate_after,
        "artifacts": {
            "integralMetal": {"path": str(INTEGRAL), "sha256": sha256_file(INTEGRAL)},
            "volumeRTMetal": {
                "path": str(ROOT / "Blackhole" / "Metal" / "volume_rt.metal"),
                "sha256": sha256_file(ROOT / "Blackhole" / "Metal" / "volume_rt.metal"),
            },
            "grMathMetal": {
                "path": str(ROOT / "Blackhole" / "Metal" / "gr_math.metal"),
                "sha256": sha256_file(ROOT / "Blackhole" / "Metal" / "gr_math.metal"),
            },
            "validator": {
                "path": str(Path(__file__).resolve()),
                "sha256": sha256_file(Path(__file__).resolve()),
            },
            "binary64Oracle": {
                "path": str(ROOT / "scripts" / "validate_grmhd_native_runtime_sampling.py"),
                "sha256": sha256_file(ROOT / "scripts" / "validate_grmhd_native_runtime_sampling.py"),
            },
            "contract": {"path": str(CONTRACT), "sha256": sha256_file(CONTRACT)},
            "normalMetallib": {"path": str(normal_lib), "sha256": sha256_file(normal_lib)},
            "runner": {"path": str(runner), "sha256": sha256_file(runner)},
            "nativeGrid": {"path": str(native_path), "sha256": sha256_file(native_path)},
            "queries": {
                "path": str(input_path), "sha256": sha256_file(input_path),
                "byteCount": int(input_path.stat().st_size),
            },
        },
        "commands": {
            "swiftCompile": swift_command, "metalCompile": metal_command,
            "metallib": link_command, "run": runner_command, "mutations": mutation_commands,
        },
        "environment": {"platform": platform.platform(), "python": sys.version},
        "limitations": [
            "The gate covers one frozen fast-light snapshot and scalar primitive sampling only.",
            "It does not validate image integration, polarized transfer, Faraday terms, slow-light interpolation, or absolute flux.",
            "The four deterministic null directions validate local contractions and invariant pitch response, not arbitrary production-ray phase-space coverage.",
            "The five compiled Metal mutations witness sensitivity to FMKS inversion, signed KS/BL azimuth, texel-center convention, axis order, and channel order.",
            "Binary32 agreement is bounded by the declared tolerance contract and is not mathematical exactness.",
        ],
    }
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    if args.attest_meta and not failures:
        report_sha = sha256_file(report_path)
        attested_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fidelity = attested_meta.get("sourceFidelity")
        if not isinstance(fidelity, dict):
            raise ValidationError("format-2 sidecar lacks sourceFidelity")
        # Retain the legacy key as an explicit denial.  Structural ordering and
        # measured binary32 agreement are separate claims; neither implies
        # mathematical equality with the binary64 oracle.
        fidelity["sampledPrimitiveFieldRepresentationExact"] = False
        fidelity["runtimePrimitiveFirstOrderingProven"] = True
        fidelity["runtimeNumericAgreementWithinDeclaredBinary32Tolerance"] = True
        fidelity["runtimeMathematicalExactness"] = False
        fidelity["sampledPrimitiveFieldRepresentation"] = (
            "actual-metal-validated-common-float-trilinear-native-primitives-then-harm-and-eht-rbeta-closure-within-declared-binary32-tolerance"
        )
        attested_meta["runtimeMetalValidationV1"] = {
            "schema": "grmhdNativeRuntimeMetalAttestationV1",
            "reportPath": str(report_path),
            "reportByteCount": int(report_path.stat().st_size),
            "reportSHA256": report_sha,
            "validationSchema": report["schema"],
            "actualMetalReadbackPassed": True,
            "diagnosticProbeKernel": KERNEL,
            "diagnosticProbeVersion": PROBE_OUTPUT_VERSION,
            "diagnosticProbeOutputStrideBytes": PROBE_OUTPUT_STRIDE,
            "directRawEightPrimitiveReadbackPassed": True,
            "multidirectionTransportReadbackPassed": True,
            "runtimePrimitiveFirstOrderingProven": True,
            "runtimeNumericAgreementWithinDeclaredBinary32Tolerance": True,
            "runtimeMathematicalExactness": False,
            "requiredMutationNames": sorted(MUTATIONS),
            "queryCount": int(args.queries),
            "rendererSourceFileCount": int(
                source_aggregate_after["sourceFileCount"]
            ),
            "rendererSourceAggregateSHA256": str(
                source_aggregate_after["sourceAggregateSHA256"]
            ),
            "scientificPromotionPassed": False,
        }
        atomic_json(meta_path, attested_meta)
        report["attestation"] = {
            "metadata": str(meta_path),
            "metadataSHA256AfterAttestation": sha256_file(meta_path),
            "reportSHA256": report_sha,
        }
    print(json.dumps({key: value for key, value in report.items() if key != "commands"}, indent=2, sort_keys=True, allow_nan=False))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
