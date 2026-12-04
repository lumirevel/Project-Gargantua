#!/usr/bin/env python3
"""Actual-Metal, independent-binary64 gate for the direct KS RT bridge.

This gate builds a deterministic synthetic HARM/FMKS HDF5 snapshot, exposes
its eight primitive channels through the exact format-2 pair of RGBA32Float
3-D textures, and dispatches the opt-in ``kerrKSNativeRTProbeV1`` kernel.  The
readback is compared with independent binary64 coordinate, interpolation,
HARM four-vector, invariant, frequency, and scalar-transfer calculations.

Passing is deliberately ``PASS-SCOPED``.  The kernel is validation-only and
does not cut production over from the frozen Boyer-Lindquist RT path.  This
script therefore proves neither a production image nor polarized/slow-light
GRRT nor whole-renderer scientific promotion.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_source_files

import argparse
from dataclasses import replace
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


def _reexec_with_hdf5_runtime() -> None:
    """Select an already-installed HDF5 Python without installing anything."""
    if os.environ.get("BH_H5PY_REEXEC") == "1":
        return
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        sys.executable,
        str(Path.home() / "opt/anaconda3/bin/python3"),
        str(Path.home() / "anaconda3/bin/python3"),
        str(Path.home() / "miniconda3/bin/python3"),
        "/opt/anaconda3/bin/python3",
    ]
    seen: set[str] = set()
    for raw in candidates:
        if not raw:
            continue
        candidate = str(Path(raw).expanduser())
        if candidate in seen or not Path(candidate).is_file():
            continue
        seen.add(candidate)
        probe = subprocess.run(
            [candidate, "-c", "import h5py,numpy"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if probe.returncode != 0:
            continue
        if Path(candidate).resolve() == Path(sys.executable).resolve():
            return
        environment = os.environ.copy()
        environment["BH_H5PY_REEXEC"] = "1"
        os.execve(candidate, [candidate, str(Path(__file__).resolve()), *sys.argv[1:]], environment)
    raise SystemExit(
        "No existing Python runtime with NumPy+h5py was found. Set BH_PYTHON to an "
        "already-installed validation interpreter; this validator will not install packages."
    )


_reexec_with_hdf5_runtime()

import h5py
import numpy as np

import validate_kerr_ks_coordinate_bridge_reference as chart_reference
from swift_toolchain import swift_compile_prefix
from validate_grmhd_native_postinterpolation_closure import (
    FMKSConfig,
    fmks_theta_derivatives,
)
from validate_grmhd_native_runtime_sampling import (
    NativeDump,
    close_interpolated_primitives,
    load_native_dump,
    map_query_to_native,
    sample_native_primitives,
)


ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
CONTRACT_DOC = ROOT / "docs" / "realism" / "kerr_ks_native_rt_contract_v1.md"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_native_rt_metal")

KERNEL = "kerrKSNativeRTProbeV1"
ENABLE = "BH_ENABLE_KS_NATIVE_RT_PROBE"
MARKER = 0x4B535254
VERSION = 1
INPUT_FLAG_VALID = 1
INPUT_FLAG_PHI_WINDING = 2

UNITS = struct.Struct("<4I12f8I")
NATIVE_GRID = struct.Struct("<8I24f")
PROBE_INPUT = struct.Struct("<8I16f")
PROBE_OUTPUT = struct.Struct("<16I64f")

STATUS_VALID = 0
STATUS_INVALID_HEADER = 1
STATUS_INVALID_CONTRACT = 2
STATUS_OUTSIDE_SUPPORT = 5
STATUS_INVALID_RAY = 7
STATUS_INVALID_FLUID = 8
STATUS_DOMAIN_EXCLUDED = 10
STATUS_SIGMA_EXCLUDED = 13
NATIVE_VALID = 0
NATIVE_OUTSIDE = 1
COEFFICIENT_EVALUATED = 1

PRIMITIVE_NAMES = ("RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3")
MUTATIONS: Mapping[str, str] = {
    "phi_as_bl": "BH_KS_NATIVE_RT_MUTATE_PHI_AS_BL",
    "cart_q_as_spherical": "BH_KS_NATIVE_RT_MUTATE_CART_Q_AS_SPHERICAL",
    "abs_qt": "BH_KS_NATIVE_RT_MUTATE_ABS_QT",
    "euclidean_qfluid": "BH_KS_NATIVE_RT_MUTATE_EUCLIDEAN_QFLUID",
    "source_qobs": "BH_KS_NATIVE_RT_MUTATE_SOURCE_QOBS",
    "euclidean_path": "BH_RT_COVARIANT_MUTATE_EUCLIDEAN_PATH",
    "skip_cart_null_gate": "BH_KS_NATIVE_RT_MUTATE_SKIP_CART_NULL_GATE",
}

# Fixed before dispatch.  These are one binary32 operation/conditioning budget
# for every admitted row, not observed-error multipliers or per-fixture tuning.
TOLERANCES: Mapping[str, float] = {
    "coordinateScaled": 4.0e-5,
    "canonicalCovectorScaled": 8.0e-5,
    "nativeCoordinateAbsolute": 5.0e-5,
    "primitiveScaled": 8.0e-5,
    "fourVectorScaled": 3.0e-4,
    "scalarRelative": 4.0e-4,
    "invariantResidual": 3.0e-4,
    "chartIdentityResidual": 3.0e-4,
    "affineInvariantRelative": 5.0e-4,
    "transferRelative": 8.0e-4,
}

FROZEN_BL_HASHES: Mapping[str, tuple[str, str, str]] = {
    "sampler": (
        "static inline uint rt_covariant_native_harm_sample_v1(",
        "\n\n// Bind a valid canonical photon to the exact post-interpolation HARM fluid",
        "2a5c8e60f0c4dd84bfffc55befb389ec50ba0b4d623d0d4364b46b67876ebd67",
    ),
    "localState": (
        "static inline bool rt_covariant_local_state_v1(",
        "\n\n// The HDF5 exact-vector contract stores b in the fluid-comoving,",
        "1e6011798641d5559999373b83e7235d045bf62c0fa3d3658aebc8b83c1afddb",
    ),
}


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--assert-absent" {
    guard let device = MTLCreateSystemDefaultDevice() else { die("Metal device unavailable") }
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[2]))
    if library.makeFunction(name: "kerrKSNativeRTProbeV1") != nil {
        die("validation-only kernel leaked into the default metallib")
    }
    let payload: [String: Any] = ["device": device.name, "kernelAbsent": true]
    let data = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
    FileHandle.standardOutput.write(data); FileHandle.standardOutput.write(Data("\n".utf8))
    exit(0)
}

guard CommandLine.arguments.count == 12 else {
    die("usage: runner METALLIB UNITS NATIVE INPUT OUTPUT VOL0 VOL1 WIDTH HEIGHT DEPTH COUNT")
}
guard let width = Int(CommandLine.arguments[8]),
      let height = Int(CommandLine.arguments[9]),
      let depth = Int(CommandLine.arguments[10]),
      let count = Int(CommandLine.arguments[11]),
      width >= 4, height >= 2, depth >= 2, count > 0 else { die("invalid dimensions/count") }
let units = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
let native = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[3]))
let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[4]))
let outputURL = URL(fileURLWithPath: CommandLine.arguments[5])
let vol0 = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[6]))
let vol1 = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[7]))
guard units.count == 96 else { die("GRMHDPhysicalUnitsV1 ABI mismatch") }
guard native.count == 128 else { die("GRMHDNativeGridV1 ABI mismatch") }
guard input.count == count * 96 else { die("KS native RT input ABI mismatch") }
let volumeBytes = width * height * depth * 16
guard vol0.count == volumeBytes && vol1.count == volumeBytes else { die("volume ABI mismatch") }
guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
guard let function = library.makeFunction(name: "kerrKSNativeRTProbeV1") else {
    die("kerrKSNativeRTProbeV1 is absent")
}
let pipeline = try device.makeComputePipelineState(function: function)

func makeVolume(_ data: Data) -> MTLTexture {
    let descriptor = MTLTextureDescriptor()
    descriptor.textureType = .type3D
    descriptor.pixelFormat = .rgba32Float
    descriptor.width = width; descriptor.height = height; descriptor.depth = depth
    descriptor.mipmapLevelCount = 1; descriptor.usage = [.shaderRead]
    descriptor.storageMode = .shared
    guard let texture = device.makeTexture(descriptor: descriptor) else { die("texture allocation failed") }
    data.withUnsafeBytes { raw in
        guard let base = raw.baseAddress else { die("empty volume") }
        texture.replace(region: MTLRegionMake3D(0, 0, 0, width, height, depth),
                        mipmapLevel: 0, slice: 0, withBytes: base,
                        bytesPerRow: width * 16, bytesPerImage: width * height * 16)
    }
    return texture
}

let texture0 = makeVolume(vol0), texture1 = makeVolume(vol1)
let unitBytes = [UInt8](units), nativeBytes = [UInt8](native), inputBytes = [UInt8](input)
guard let unitBuffer = device.makeBuffer(bytes: unitBytes, length: unitBytes.count, options: .storageModeShared),
      let nativeBuffer = device.makeBuffer(bytes: nativeBytes, length: nativeBytes.count, options: .storageModeShared),
      let inputBuffer = device.makeBuffer(bytes: inputBytes, length: inputBytes.count, options: .storageModeShared),
      let outputBuffer = device.makeBuffer(length: count * 320, options: .storageModeShared),
      let command = queue.makeCommandBuffer(), let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), 0, count * 320)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(unitBuffer, offset: 0, index: 0)
encoder.setBuffer(nativeBuffer, offset: 0, index: 1)
encoder.setBuffer(inputBuffer, offset: 0, index: 2)
encoder.setBuffer(outputBuffer, offset: 0, index: 3)
var rowCount = UInt32(count)
encoder.setBytes(&rowCount, length: MemoryLayout<UInt32>.stride, index: 4)
encoder.setTexture(texture0, index: 0); encoder.setTexture(texture1, index: 1)
let dispatched = count + 7
let groupWidth = min(dispatched, pipeline.maxTotalThreadsPerThreadgroup)
encoder.dispatchThreads(MTLSize(width: dispatched, height: 1, depth: 1),
                        threadsPerThreadgroup: MTLSize(width: groupWidth, height: 1, depth: 1))
encoder.endEncoding(); command.commit(); command.waitUntilCompleted()
guard command.status == .completed else { die("Metal command failed: \(String(describing: command.error))") }
try Data(bytes: outputBuffer.contents(), count: count * 320).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name, "registryID": String(device.registryID), "hasUnifiedMemory": device.hasUnifiedMemory,
    "rowCount": count, "dispatchedThreadCount": dispatched, "guardThreadCount": 7,
    "inputStrideBytes": 96, "outputStrideBytes": 320,
    "texture": ["width": width, "height": height, "depth": depth],
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary); FileHandle.standardOutput.write(Data("\n".utf8))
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


def validation_source_snapshot() -> dict[str, dict[str, Any]]:
    paths = {
        "validator": Path(__file__).resolve(),
        "volumeRTMetal": VOLUME_RT,
        "grMathMetal": GR_MATH,
        "integralMetal": INTEGRAL,
        "contract": CONTRACT_DOC,
        **{str(path.relative_to(ROOT)): path for path in trace_source_files(VOLUME_RT)[1:]},
    }
    snapshot: dict[str, dict[str, Any]] = {}
    for label, path in paths.items():
        resolved = path.resolve()
        if not resolved.is_file() or resolved.is_symlink():
            raise ValidationError(f"validation source is missing/non-regular: {resolved}")
        snapshot[label] = {
            "path": str(resolved),
            "byteCount": int(resolved.stat().st_size),
            "sha256": sha256(resolved),
        }
    return snapshot


def run(
    command: Sequence[str], *, log: Path, environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    xcode = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode.is_dir():
        env["DEVELOPER_DIR"] = str(xcode)
    if environment:
        env.update(environment)
    result = subprocess.run(
        list(command), cwd=ROOT, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    log.write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        raise ValidationError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"log={log}\n{result.stdout[-6000:]}"
        )
    return result


def json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(json_ready(payload), stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
    temporary.replace(path)


def json_scalar(value: Any) -> Any:
    """Keep malformed binary test lanes auditable without nonstandard JSON."""
    if isinstance(value, (float, np.floating)) and not math.isfinite(float(value)):
        return {"nonFiniteFloat32": "nan" if math.isnan(float(value)) else
                ("+infinity" if float(value) > 0.0 else "-infinity")}
    return value.item() if isinstance(value, np.generic) else value


def metric_ks(r: float, theta: float, a: float) -> np.ndarray:
    s, c = math.sin(theta), math.cos(theta)
    sigma = r * r + a * a * c * c
    ff = 2.0 * r / sigma
    s2 = s * s
    return np.asarray([
        [-1.0 + ff, ff, 0.0, -a * ff * s2],
        [ff, 1.0 + ff, 0.0, -a * s2 * (1.0 + ff)],
        [0.0, 0.0, sigma, 0.0],
        [-a * ff * s2, -a * s2 * (1.0 + ff), 0.0,
         s2 * (sigma + a * a * s2 * (1.0 + ff))],
    ], dtype=np.float64)


def metric_inner(g: np.ndarray, x: np.ndarray, y: np.ndarray) -> float:
    return float(x @ g @ y)


def rest_tetrad(g: np.ndarray, u: np.ndarray) -> np.ndarray:
    candidates = (
        np.asarray((0.0, 1.0, 0.0, 0.0)),
        np.asarray((0.0, 0.0, 1.0, 0.0)),
        np.asarray((0.0, 0.0, 0.0, 1.0)),
        np.asarray((1.0, 0.0, 0.0, 0.0)),
        np.asarray((0.0, 1.0, 0.0, 1.0)),
    )
    axes: list[np.ndarray] = []
    for candidate in candidates:
        value = candidate + metric_inner(g, candidate, u) * u
        for axis in axes:
            value -= metric_inner(g, value, axis) * axis
        norm2 = metric_inner(g, value, value)
        if math.isfinite(norm2) and norm2 > 1.0e-12:
            axes.append(value / math.sqrt(norm2))
        if len(axes) == 3:
            break
    if len(axes) != 3:
        raise ValidationError("failed to construct a fluid-rest tetrad")
    frame = np.stack(axes)
    residual = max(
        abs(metric_inner(g, frame[i], frame[j]) - (1.0 if i == j else 0.0))
        for i in range(3) for j in range(3)
    )
    if residual > 2.0e-10:
        raise ValidationError(f"binary64 rest tetrad residual is {residual}")
    return frame


def source_bytes() -> bytes:
    # Direct-rho0 calibrated basis, runtime-native primitives, and no derived
    # vector bit.  Unavailable Mdot lanes are exact zero by contract.
    flags = 1 | 2 | 4 | 8 | 32 | 64 | 512 | 2048
    values = (
        1, 96, flags, 1,
        1000.0, 3.33564095e-6, 1.0e-18, 30.0,
        1.0e6, 10.0, 0.0, 0.0,
        1.0, 0.0, 0.0, 1.0,
        0x01234567, 0x89ABCDEF, 0x13579BDF, 0x2468ACE0,
        0x0BADF00D, 0xC001D00D, 0x55AA55AA, 0xAA55AA55,
    )
    return UNITS.pack(*values)


def write_synthetic_hdf5(path: Path) -> None:
    spin = f32(0.6)
    r_plus = 1.0 + math.sqrt(1.0 - spin * spin)
    n1, n2, n3 = 12, 12, 16
    first_radius, last_radius = r_plus + 2.0e-3, 8.0
    dx1 = f32((math.log(last_radius) - math.log(first_radius)) / (n1 - 1))
    startx1 = f32(math.log(first_radius) - 0.5 * dx1)
    startx2, dx2 = f32(0.0), f32(1.0 / n2)
    startx3 = f32(0.217)
    # The source HDF5 contract records an exact binary64 2pi span.  The fixed
    # Metal ABI necessarily rounds this value later; the CPU oracle is then
    # explicitly rebuilt from that ABI-rounded grid before comparison.
    dx3 = 2.0 * math.pi / n3
    cfg = FMKSConfig(
        n1=n1, n2=n2, n3=n3,
        startx1=startx1, startx2=startx2, startx3=startx3,
        dx1=dx1, dx2=dx2, dx3=dx3,
        hslope=f32(0.3), mks_smooth=f32(0.5),
        poly_alpha=f32(14.0), poly_xt=f32(0.82),
    )
    x1 = cfg.startx1 + (np.arange(n1, dtype=np.float64) + 0.5) * cfg.dx1
    x2 = cfg.startx2 + (np.arange(n2, dtype=np.float64) + 0.5) * cfg.dx2
    x3 = cfg.startx3 + (np.arange(n3, dtype=np.float64) + 0.5) * cfg.dx3
    xx1, xx2, xx3 = np.meshgrid(x1, x2, x3, indexing="ij")
    xn = (xx1 - np.mean(x1)) / np.ptp(x1)
    yn = 2.0 * xx2 - 1.0
    primitives = np.empty((n1, n2, n3, 8), dtype="<f4")
    primitives[..., 0] = 1.25 + 0.11 * xn + 0.07 * yn + 0.16 * np.cos(xx3 + 0.2 * xx1)
    primitives[..., 1] = 0.39 + 0.035 * xn - 0.02 * yn + 0.045 * np.sin(2.0 * xx3)
    primitives[..., 2] = -0.022 + 0.012 * np.sin(xx3 + 0.3 * xx2)
    primitives[..., 3] = 0.009 * yn + 0.006 * np.cos(2.0 * xx3)
    primitives[..., 4] = 0.035 + 0.012 * np.cos(xx3 - 0.2 * xx1)
    primitives[..., 5] = 0.025 + 0.009 * np.sin(xx3 + 0.4 * yn)
    primitives[..., 6] = -0.018 + 0.007 * np.cos(2.0 * xx3 - 0.2 * xx1)
    primitives[..., 7] = 0.022 + 0.008 * np.sin(xx3 + 0.5 * xn)
    # Isolated high-magnetization cells provide an explicit sigma-policy row;
    # all ordinary closure/observer rows are outside this compact support.
    primitives[8:11, 8:11, 10:13, 5] = 1.9
    primitives[8:11, 8:11, 10:13, 6] = -1.4
    primitives[8:11, 8:11, 10:13, 7] = 1.7
    if np.any(primitives[..., :2] <= 0.0) or np.any(~np.isfinite(primitives)):
        raise AssertionError("invalid synthetic primitive fixture")
    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=primitives)
        header = h5.create_group("header")
        header.create_dataset("version", data=np.bytes_("KHARMA-KS-RT-1-SYNTHETIC"))
        header.create_dataset("prim_names", data=np.asarray(PRIMITIVE_NAMES, dtype="S8"))
        for key, value in (("n1", n1), ("n2", n2), ("n3", n3), ("ng", 0), ("numlevel", 1)):
            header.create_dataset(key, data=value)
        header.create_dataset("base", data=np.bytes_("SPHERICAL_KS"))
        header.create_dataset("metric", data=np.bytes_("FMKS"))
        header.create_dataset("a", data=np.float32(spin))
        header.create_dataset("gam", data=np.float32(4.0 / 3.0))
        geom = header.create_group("geom")
        for key, value in (
            ("startx1", cfg.startx1), ("startx2", cfg.startx2), ("startx3", cfg.startx3),
            ("dx1", cfg.dx1), ("dx2", cfg.dx2), ("dx3", cfg.dx3),
        ):
            geom.create_dataset(
                key, data=(np.float64(value) if key == "dx3" else np.float32(value))
            )
        fmks = geom.create_group("fmks")
        for key, value in (
            ("a", spin), ("hslope", cfg.hslope), ("mks_smooth", cfg.mks_smooth),
            ("poly_alpha", cfg.poly_alpha), ("poly_xt", cfg.poly_xt),
        ):
            fmks.create_dataset(key, data=np.float32(value))


def poly_norm(cfg: FMKSConfig) -> float:
    return f32(0.5 * math.pi / (
        1.0 + (1.0 / (cfg.poly_alpha + 1.0)) / cfg.poly_xt ** cfg.poly_alpha
    ))


def native_grid_bytes(dump: NativeDump) -> bytes:
    cfg = dump.config
    support = (
        f32(cfg.startx1 + 0.5 * cfg.dx1),
        f32(cfg.startx1 + (cfg.n1 - 0.5) * cfg.dx1),
        f32(cfg.startx2 + 0.5 * cfg.dx2),
        f32(cfg.startx2 + (cfg.n2 - 0.5) * cfg.dx2),
    )
    values = (
        1, 128, 0xFF, 1, cfg.n1, cfg.n2, cfg.n3, 1,
        cfg.startx1, cfg.startx2, cfg.startx3, dump.spin,
        cfg.dx1, cfg.dx2, cfg.dx3, 2.0,
        cfg.hslope, cfg.mks_smooth, cfg.poly_alpha, cfg.poly_xt,
        dump.gamma_fluid, 1.0, 10.0, 1.0,
        4.0 / 3.0, 5.0 / 3.0, 1.67262192369e-24 / 9.1093837015e-28, poly_norm(cfg),
        *support,
    )
    return NATIVE_GRID.pack(*values)


def write_format2_textures(dump: NativeDump, vol0: Path, vol1: Path) -> None:
    np.ascontiguousarray(dump.primitives[..., :4], dtype="<f4").tofile(vol0)
    np.ascontiguousarray(dump.primitives[..., 4:8], dtype="<f4").tofile(vol1)


def sample_closed(dump: NativeDump, spherical_x: Sequence[float], winding: int = 0) -> dict[str, Any]:
    radius = np.asarray([spherical_x[1]], dtype=np.float64)
    theta = np.asarray([spherical_x[2]], dtype=np.float64)
    phi = np.asarray([spherical_x[3] + winding * 2.0 * math.pi], dtype=np.float64)
    plan = map_query_to_native(dump, radius, theta, phi, "KS")
    primitive = sample_native_primitives(dump, plan)
    closed = close_interpolated_primitives(dump, plan, primitive, 1.0, 10.0)
    return {
        "plan": plan,
        "primitive": primitive[0],
        "u": np.asarray(closed["uKS"])[0],
        "b": np.asarray(closed["bKS"])[0],
        "rho": float(np.asarray(closed["rho"])[0]),
        "thetae": float(np.asarray(closed["thetae"])[0]),
    }


def cartesian_position(dump: NativeDump, x1: float, x2: float, x3: float) -> tuple[float, ...]:
    theta = float(fmks_theta_derivatives(np.asarray(x1), np.asarray(x2), dump.config)[0])
    spherical = (0.31, math.exp(x1), theta, x3)
    cartesian, _, _, _ = chart_reference.spherical_to_cartesian(
        spherical, (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), dump.spin, 1.0,
    )
    return f32s(cartesian)


def decoded_spherical(
    dump: NativeDump,
    position: Sequence[float],
    covector: Sequence[float] | None = None,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    p = (0.0, 0.0, 0.0, 0.0) if covector is None else tuple(covector)
    xs, ps, _, _ = chart_reference.cartesian_to_spherical(
        tuple(position), p, (0.13, -0.17, 0.19, 0.23), dump.spin, 1.0,
    )
    return tuple(xs), tuple(ps)


def position_source(dump: NativeDump, position: Sequence[float]) -> tuple[tuple[float, ...], dict[str, Any], np.ndarray]:
    xs, _ = decoded_spherical(dump, position)
    closed = sample_closed(dump, xs)
    g = metric_ks(xs[1], xs[2], dump.spin)
    return xs, closed, rest_tetrad(g, np.asarray(closed["u"], dtype=np.float64))


def q_cartesian(
    dump: NativeDump, position: Sequence[float], coefficients: Sequence[float],
) -> tuple[float, ...]:
    xs, closed, frame = position_source(dump, position)
    coeff = np.asarray(coefficients, dtype=np.float64)
    coeff /= np.linalg.norm(coeff)
    u = np.asarray(closed["u"], dtype=np.float64)
    g = metric_ks(xs[1], xs[2], dump.spin)
    q_con = -u + coeff @ frame
    q_cov = g @ q_con
    if abs(metric_inner(g, q_con, q_con)) > 2.0e-10 or not (float(q_cov @ u) > 0.0):
        raise ValidationError("constructed backward ray is not a positive-q.u null ray")
    _, p_cart, _, _ = chart_reference.spherical_to_cartesian(
        xs, tuple(q_cov), (0.0, 0.0, 0.0, 0.0), dump.spin, 1.0,
    )
    return f32s(p_cart)


def ergosphere_directions(dump: NativeDump, position: Sequence[float]) -> dict[str, tuple[float, ...]]:
    xs, closed, frame = position_source(dump, position)
    g = metric_ks(xs[1], xs[2], dump.spin)
    u = np.asarray(closed["u"], dtype=np.float64)
    u_cov = g @ u
    a_vector = np.asarray([(g @ axis)[0] for axis in frame])
    magnitude = float(np.linalg.norm(a_vector))
    if not magnitude > 0.0:
        raise ValidationError("ergosphere time-covector direction is degenerate")
    ahat = a_vector / magnitude
    minimum, maximum = -ahat, ahat
    target = float(u_cov[0]) / magnitude
    if abs(target) >= 1.0:
        raise ValidationError(
            f"near-horizon fixture does not span q_t=0 (target={target:.6g})"
        )
    trial = np.asarray((1.0, 0.0, 0.0))
    if abs(float(trial @ ahat)) > 0.8:
        trial = np.asarray((0.0, 1.0, 0.0))
    perpendicular = trial - float(trial @ ahat) * ahat
    perpendicular /= np.linalg.norm(perpendicular)
    zero = target * ahat + math.sqrt(1.0 - target * target) * perpendicular
    result = {
        "negative_qt": tuple(minimum), "positive_qt": tuple(maximum),
        "near_zero_qt": tuple(zero),
        "generic": tuple(np.asarray((0.31, -0.72, 0.62)) / np.linalg.norm((0.31, -0.72, 0.62))),
    }
    signs = {}
    for label, coefficients in result.items():
        p_cart = q_cartesian(dump, position, coefficients)
        _, p_spherical = decoded_spherical(dump, position, p_cart)
        signs[label] = p_spherical[0]
    if not (signs["negative_qt"] < 0.0 < signs["positive_qt"]):
        raise ValidationError(f"signed q_t witnesses were lost after binary32 packing: {signs}")
    if abs(signs["near_zero_qt"]) > 2.0e-5:
        raise ValidationError(f"near-zero q_t witness is too large: {signs['near_zero_qt']}")
    return result


def make_rows(dump: NativeDump) -> list[dict[str, Any]]:
    cfg = dump.config
    x1_min = cfg.startx1 + 0.5 * cfg.dx1
    x1_max = cfg.startx1 + (cfg.n1 - 0.5) * cfg.dx1
    span = x1_max - x1_min
    positions = {
        "near_horizon": cartesian_position(dump, x1_min + 0.012 * span, 0.5, cfg.startx3 + 0.02 * cfg.dx3),
        "middle": cartesian_position(dump, x1_min + 0.39 * span, 0.31, cfg.startx3 + 4.37 * cfg.dx3),
        "seam": cartesian_position(dump, x1_min + 0.67 * span, 0.69, cfg.startx3 + 15.98 * cfg.dx3),
        "outer": cartesian_position(dump, x1_min + 0.86 * span, 0.43, cfg.startx3 + 8.23 * cfg.dx3),
        "sigma": cartesian_position(
            dump,
            cfg.startx1 + (9.0 + 0.5) * cfg.dx1,
            cfg.startx2 + (9.0 + 0.5) * cfg.dx2,
            cfg.startx3 + (11.0 + 0.5) * cfg.dx3,
        ),
    }
    directions = ergosphere_directions(dump, positions["near_horizon"])
    generic = (0.31, -0.72, 0.62)
    rows: list[dict[str, Any]] = []

    def append(
        label: str, position: Sequence[float], p: Sequence[float], *,
        q_obs: float = 1.0, nu_obs: float = 6.9e11, d_affine: float = 1.0e-3,
        flags: int = INPUT_FLAG_VALID, winding: int = 0,
        expected_status: int = STATUS_VALID, group: str | None = None,
    ) -> dict[str, Any]:
        row = {
            "label": label, "rowID": len(rows), "X": f32s(position), "P": f32s(p),
            "controls": f32s((q_obs, nu_obs, d_affine, 1.0e-4)),
            "flags": flags, "reserved": f32s((float(winding), 0.0, 0.0, 0.0)),
            "winding": winding, "expectedStatus": expected_status, "group": group,
            "expectedClassification": (
                [1, 0, 0, 0] if expected_status == STATUS_VALID else
                [1, 1, 0, 0] if expected_status == STATUS_OUTSIDE_SUPPORT else
                [1, 0, 1, 0] if expected_status == STATUS_DOMAIN_EXCLUDED else
                [1, 0, 0, 1] if expected_status == STATUS_SIGMA_EXCLUDED else
                [0, 0, 0, 0]
            ),
        }
        rows.append(row)
        return row

    q_obs_values = (0.7, 1.1, 1.7, 2.3)
    for (label, coefficients), q_obs in zip(directions.items(), q_obs_values):
        append(
            f"observer_{label}", positions["near_horizon"],
            q_cartesian(dump, positions["near_horizon"], coefficients),
            q_obs=q_obs, group="observer_independence",
        )

    base_p = q_cartesian(dump, positions["middle"], generic)
    for scale in (2.0 ** -4, 1.0, 2.0 ** 4):
        append(
            f"affine_{scale:g}", positions["middle"],
            tuple(scale * value for value in base_p),
            q_obs=1.3 * scale, d_affine=1.0e-3 / scale,
            group="affine_gauge",
        )

    seam_p = q_cartesian(dump, positions["seam"], (-0.42, 0.81, 0.41))
    for winding in (0, -1, 1):
        append(
            f"phi_winding_{winding:+d}", positions["seam"], seam_p,
            flags=INPUT_FLAG_VALID | (INPUT_FLAG_PHI_WINDING if winding else 0),
            winding=winding, group="phi_winding",
        )

    append(
        "outer_generic", positions["outer"],
        q_cartesian(dump, positions["outer"], (0.62, 0.27, -0.74)),
    )

    append(
        "coefficient_domain_excluded", positions["outer"],
        q_cartesian(dump, positions["outer"], (0.62, 0.27, -0.74)),
        nu_obs=1.0e3, expected_status=STATUS_DOMAIN_EXCLUDED,
    )
    append(
        "sigma_source_excluded", positions["sigma"],
        q_cartesian(dump, positions["sigma"], (0.44, -0.21, 0.87)),
        expected_status=STATUS_SIGMA_EXCLUDED,
    )

    outside_x1 = x1_max + 0.12
    outside_position = cartesian_position(dump, outside_x1, 0.5, cfg.startx3 + 2.1 * cfg.dx3)
    spatial = (0.37, -0.29, 0.41)
    p_t = chart_reference.null_p_t(outside_position, spatial, dump.spin, 1.0, 1)
    append(
        "outside_support", outside_position, (p_t, *spatial),
        expected_status=STATUS_OUTSIDE_SUPPORT,
    )
    outside_nonnull = [p_t, *spatial]
    outside_nonnull[0] = f32(outside_nonnull[0] + 0.125)
    append(
        "combined_outside_support_nonnull", outside_position, outside_nonnull,
        expected_status=STATUS_INVALID_RAY,
    )

    valid_seed = rows[5]
    append(
        "tamper_bad_marker", valid_seed["X"], valid_seed["P"],
        expected_status=STATUS_INVALID_HEADER,
    )
    rows[-1]["marker"] = 0xDEADBEEF
    nan_p = list(valid_seed["P"]); nan_p[2] = math.nan
    append(
        "tamper_nan_covector", valid_seed["X"], nan_p,
        expected_status=STATUS_INVALID_HEADER,
    )
    append(
        "tamper_unknown_flag", valid_seed["X"], valid_seed["P"],
        flags=INPUT_FLAG_VALID | 4, expected_status=STATUS_INVALID_HEADER,
    )
    append(
        "tamper_reserved_winding_without_flag", valid_seed["X"], valid_seed["P"],
        expected_status=STATUS_INVALID_HEADER,
    )
    rows[-1]["reserved"] = f32s((1.0, 0.0, 0.0, 0.0))
    append(
        "tamper_fractional_winding", valid_seed["X"], valid_seed["P"],
        flags=INPUT_FLAG_VALID | INPUT_FLAG_PHI_WINDING,
        expected_status=STATUS_INVALID_HEADER,
    )
    rows[-1]["reserved"] = f32s((0.5, 0.0, 0.0, 0.0))
    append(
        "tamper_invalid_qobs", valid_seed["X"], valid_seed["P"],
        q_obs=0.0, expected_status=STATUS_INVALID_CONTRACT,
    )
    nonnull = list(valid_seed["P"])
    nonnull[0] = f32(nonnull[0] + 0.125)
    append(
        "tamper_nonnull_covector", valid_seed["X"], nonnull,
        expected_status=STATUS_INVALID_RAY,
    )
    append(
        "tamper_sign_flip", valid_seed["X"], tuple(-value for value in valid_seed["P"]),
        q_obs=valid_seed["controls"][0], nu_obs=valid_seed["controls"][1],
        d_affine=valid_seed["controls"][2], expected_status=STATUS_INVALID_FLUID,
    )
    return rows


def encode_rows(rows: Sequence[Mapping[str, Any]], path: Path) -> None:
    payload = bytearray()
    for row in rows:
        payload.extend(PROBE_INPUT.pack(
            int(row.get("marker", MARKER)), VERSION, PROBE_INPUT.size, int(row["flags"]),
            int(row["rowID"]), 0, 0, 0,
            *(float(value) for value in (*row["X"], *row["P"], *row["controls"], *row["reserved"])),
        ))
    path.write_bytes(bytes(payload))


def decode_outputs(path: Path, count: int) -> dict[str, np.ndarray]:
    raw = path.read_bytes()
    if len(raw) != count * PROBE_OUTPUT.size:
        raise ValidationError("KS native RT output ABI mismatch")
    integers = np.empty((count, 16), dtype=np.uint32)
    values = np.empty((count, 64), dtype=np.float64)
    for index in range(count):
        unpacked = PROBE_OUTPUT.unpack_from(raw, index * PROBE_OUTPUT.size)
        integers[index] = unpacked[:16]
        values[index] = unpacked[16:]
    return {
        "raw": np.frombuffer(raw, dtype=np.uint8).reshape(count, PROBE_OUTPUT.size).copy(),
        "header": integers[:, 0:4], "status": integers[:, 4:8],
        "stages": integers[:, 8:12], "classification": integers[:, 12:16],
        "spherical": values[:, 0:4], "qKS": values[:, 4:8], "native": values[:, 8:12],
        "primitive0": values[:, 12:16], "primitive1": values[:, 16:20],
        "uKS": values[:, 20:24], "bKS": values[:, 24:28],
        "invariants0": values[:, 28:32], "invariants1": values[:, 32:36],
        "frequency": values[:, 36:40], "units": values[:, 40:44],
        "coefficients": values[:, 44:48], "transfer": values[:, 48:52],
        "source": values[:, 52:56], "chart": values[:, 56:60],
        "reserved": values[:, 60:64],
    }


def scaled_error(actual: np.ndarray, expected: np.ndarray) -> float:
    return float(np.max(np.abs(actual - expected) / np.maximum(np.abs(expected), 1.0)))


def relative_error(actual: np.ndarray, expected: np.ndarray, floor: float = 1.0e-30) -> float:
    return float(np.max(np.abs(actual - expected) / np.maximum(np.abs(expected), floor)))


def angle_scaled_error(actual: np.ndarray, expected: np.ndarray) -> float:
    delta = np.arctan2(np.sin(actual - expected), np.cos(actual - expected))
    return float(np.max(np.abs(delta) / np.maximum(np.abs(expected), 1.0)))


def cpu_oracle(dump: NativeDump, row: Mapping[str, Any]) -> dict[str, Any]:
    xs, q_ks, _, _ = chart_reference.cartesian_to_spherical(
        tuple(row["X"]), tuple(row["P"]), (0.13, -0.17, 0.19, 0.23), dump.spin, 1.0,
    )
    winding = int(row["winding"])
    closed = sample_closed(dump, xs, winding)
    g = metric_ks(xs[1], xs[2], dump.spin)
    u, b, q = np.asarray(closed["u"]), np.asarray(closed["b"]), np.asarray(q_ks)
    u_norm = metric_inner(g, u, u)
    u_dot_b = metric_inner(g, u, b)
    b2 = metric_inner(g, b, b)
    q_fluid = float(q @ u)
    q_obs, nu_obs, d_affine_geom, _ = row["controls"]
    gg = q_obs / q_fluid
    nu_emit = nu_obs * q_fluid / q_obs
    cos_pitch = abs(float(q @ b)) / (q_fluid * math.sqrt(b2)) if b2 > 0.0 else 1.0
    sin_pitch = math.sqrt(max(1.0 - min(cos_pitch, 1.0) ** 2, 0.0)) if b2 > 0.0 else 0.0
    cart_h, cart_scale = chart_reference.two_h_cart(row["X"], row["P"], dump.spin, 1.0)
    spherical_h, spherical_scale_floor = chart_reference.two_h_spherical(xs, q_ks, dump.spin, 1.0)
    r, theta = xs[1], xs[2]
    sigma = r * r + dump.spin * dump.spin * math.cos(theta) ** 2
    delta = r * r - 2.0 * r + dump.spin * dump.spin
    terms = (
        -(1.0 + 2.0 * r / sigma) * q[0] ** 2,
        2.0 * (2.0 * r / sigma) * q[0] * q[1],
        delta / sigma * q[1] ** 2,
        2.0 * dump.spin / sigma * q[1] * q[3],
        q[2] ** 2 / sigma,
        q[3] ** 2 / (sigma * math.sin(theta) ** 2),
    )
    q_scale = math.fsum(abs(value) for value in terms)
    plan = closed["plan"]
    native = np.asarray([
        float(np.asarray(plan["x1"])[0]), float(np.asarray(plan["x2"])[0]),
        float(np.asarray(plan["x3"])[0]),
        (float(np.asarray(plan["x3"])[0]) - dump.config.startx3) /
        (dump.config.n3 * dump.config.dx3),
    ])
    return {
        "spherical": np.asarray(xs), "qKS": q, "native": native,
        "primitive0": closed["primitive"][:4], "primitive1": closed["primitive"][4:],
        "uKS": u, "bKS": b,
        "invariants0": np.asarray([cart_h, spherical_h, abs(u_norm + 1.0),
                                    abs(u_dot_b) / math.sqrt(b2) if b2 > 0.0 else 0.0]),
        "invariants1": np.asarray([b2, 0.0, sin_pitch, q[3]]),
        "frequency": np.asarray([q_obs, q_fluid, gg, nu_emit]),
        "units": np.asarray([closed["rho"] * 1.0e6, math.sqrt(b2) * 30.0,
                             b2 / closed["rho"], d_affine_geom * 1000.0]),
        "source": np.asarray([closed["rho"], closed["thetae"], b2, q_scale]),
        "cartScaledNull": abs(cart_h) / cart_scale,
        "sphericalScaledNull": abs(spherical_h) / spherical_scale_floor,
    }


def scalar_step_from_readback(actual: Mapping[str, np.ndarray], index: int) -> np.ndarray:
    alpha_m = float(actual["coefficients"][index, 3])
    j_m = float(actual["coefficients"][index, 2])
    q_fluid = float(actual["frequency"][index, 1])
    gg = float(actual["frequency"][index, 2])
    d_affine_m = float(actual["units"][index, 3])
    d_l = q_fluid * d_affine_m
    tau = alpha_m * d_l
    one_minus = -math.expm1(-tau) if tau < 80.0 else 1.0
    phi1 = one_minus / tau if tau > 0.0 else 1.0
    direct = j_m * d_l * phi1
    source = (j_m / alpha_m) * one_minus if alpha_m > 0.0 else direct
    emitted = source if tau >= 1.0e-3 and math.isfinite(source) else direct
    return np.asarray([d_l, tau, math.exp(-tau) if tau < 80.0 else 0.0, gg ** 3 * emitted])


def compile_metallib(out: Path, label: str, mutation: str | None, enabled: bool = True) -> tuple[Path, list[str], list[str]]:
    air, library = out / f"ks_native_rt_{label}.air", out / f"ks_native_rt_{label}.metallib"
    command = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math"]
    if enabled:
        command.append(f"-D{ENABLE}=1")
    if mutation is not None:
        command.append(f"-D{MUTATIONS[mutation]}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(command, log=out / f"metal_{label}.log")
    link = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(library)]
    run(link, log=out / f"metallib_{label}.log")
    return library, command, link


def air_callgraph_attestation(air: Path) -> dict[str, Any]:
    result = subprocess.run(
        ["strings", str(air)], cwd=ROOT, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )
    if result.returncode != 0:
        raise ValidationError(f"AIR metadata extraction failed for {air}: {result.stdout}")
    text = result.stdout
    candidates: list[str] = []
    offset = 0
    while True:
        start = text.find(KERNEL, offset)
        if start < 0:
            break
        candidate = text[start:start + 12000]
        if "rt_covariant_native_harm_sample_phi_ks_v1" in candidate:
            end = candidate.find("renderBHWorldlineLinearGlobal")
            candidates.append(candidate[:end if end > 0 else len(candidate)])
        offset = start + len(KERNEL)
    if not candidates:
        raise ValidationError("kernel-specific AIR call-graph metadata was not found")
    callgraph = min(candidates, key=len)
    return {
        "airPath": str(air), "airSHA256": sha256(air),
        "callGraphSHA256": hashlib.sha256(callgraph.encode("utf-8")).hexdigest(),
        "callGraphByteCount": len(callgraph.encode("utf-8")),
        "directSamplerPresent": "rt_covariant_native_harm_sample_phi_ks_v1" in callgraph,
        "directLocalStatePresent": "rt_covariant_local_state_q_ks_native_v1" in callgraph,
        "cartesianBridgePresent": "kerr_ks_cartesian_to_spherical" in callgraph,
        "legacyBLShiftPresent": "rt_native_bl_to_ks_phi_shift_v1" in callgraph,
        "legacyBLLocalStatePresent": "rt_covariant_local_state_v1" in callgraph,
        "carterPresent": "carter" in callgraph.lower(),
    }


def preprocessed_direct_path(
    out: Path, label: str, mutation: str | None,
) -> tuple[dict[str, Any], list[str]]:
    destination = out / f"ks_native_rt_{label}.preprocessed.metal"
    command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        f"-D{ENABLE}=1",
    ]
    if mutation is not None:
        command.append(f"-D{MUTATIONS[mutation]}=1")
    command += ["-I", str(ROOT / "Blackhole"), "-E", str(INTEGRAL), "-o", str(destination)]
    run(command, log=out / f"preprocess_{label}.log")
    source = destination.read_text(encoding="utf-8")
    sampler_start = source.index("static inline uint rt_covariant_native_harm_sample_phi_ks_v1(")
    sampler_end = source.index("\nstatic inline KSNativeRTLocalStateV1", sampler_start)
    sampler = source[sampler_start:sampler_end]
    local_start = source.index("static inline bool rt_covariant_local_state_q_ks_native_v1(")
    local_end = source.index("\nstatic inline KSNativeRTProbeOutputV1", local_start)
    local = source[local_start:local_end]
    evidence = {
        "path": str(destination), "sha256": sha256(destination),
        "samplerBodySHA256": hashlib.sha256(sampler.encode("utf-8")).hexdigest(),
        "localBodySHA256": hashlib.sha256(local.encode("utf-8")).hexdigest(),
        "samplerContainsBLShift": "rt_native_bl_to_ks_phi_shift_v1" in sampler,
        "localContainsLegacyBLBinder": "rt_covariant_local_state_v1(" in local,
        "localContainsDeltaInverse": "/ metric.delta" in local or "/metric.delta" in local,
        "localContainsCarter": "carter" in local.lower(),
    }
    return evidence, command


def dispatch(
    runner: Path, library: Path, units: Path, native: Path, inputs: Path,
    output: Path, vol0: Path, vol1: Path, dims: tuple[int, int, int], count: int,
    log: Path,
) -> tuple[dict[str, np.ndarray], list[str], dict[str, Any]]:
    command = [
        str(runner), str(library), str(units), str(native), str(inputs), str(output),
        str(vol0), str(vol1), *(str(value) for value in dims), str(count),
    ]
    result = run(command, log=log)
    return decode_outputs(output, count), command, json.loads(result.stdout)


def frozen_bl_hashes() -> dict[str, Any]:
    source = read_source(VOLUME_RT)
    result: dict[str, Any] = {}
    for label, (start_marker, end_marker, expected) in FROZEN_BL_HASHES.items():
        start = source.index(start_marker)
        end = source.index(end_marker, start)
        payload = source[start:end].encode("utf-8")
        actual = hashlib.sha256(payload).hexdigest()
        result[label] = {
            "sha256": actual, "expectedSHA256": expected,
            "byteCount": len(payload), "unchanged": actual == expected,
        }
    return result


def static_contract_checks() -> dict[str, bool]:
    source = read_source(VOLUME_RT)
    block_start = source.index("#if defined(BH_ENABLE_KS_NATIVE_RT_PROBE)")
    block = source[block_start:]
    sampler_start = block.index("rt_covariant_native_harm_sample_phi_ks_v1")
    sampler_end = block.index("static inline KSNativeRTLocalStateV1", sampler_start)
    sampler = block[sampler_start:sampler_end]
    mutation_start = sampler.index("#if defined(BH_KS_NATIVE_RT_MUTATE_PHI_AS_BL)")
    mutation_end = sampler.index("#endif", mutation_start) + len("#endif")
    normal_sampler = sampler[:mutation_start] + sampler[mutation_end:]
    local_start = block.index("rt_covariant_local_state_q_ks_native_v1")
    local_end = block.index("static inline KSNativeRTProbeOutputV1", local_start)
    local = block[local_start:local_end]
    kernel_start = block.index("kernel void kerrKSNativeRTProbeV1")
    kernel = block[kernel_start:]
    return {
        "optInCompileGuardPresent": f"defined({ENABLE})" in block[:160],
        "directSamplerNormalPathHasNoBLShift": "rt_native_bl_to_ks_phi_shift_v1" not in normal_sampler,
        "phiAsBLMutationSourceCallsForbiddenShift": (
            "BH_KS_NATIVE_RT_MUTATE_PHI_AS_BL" in sampler and
            "rt_native_bl_to_ks_phi_shift_v1" in sampler[mutation_start:mutation_end]
        ),
        "directLocalPathHasNoBLBinder": "rt_covariant_local_state_v1(" not in local,
        "directLocalPathHasNoDeltaInverse": "/ metric.delta" not in local and "/metric.delta" not in local,
        "directLocalPathHasNoCarterReconstruction": "carter" not in local.lower(),
        "fixedProbeABIEncoded": all(token in block for token in (
            "KSNativeRTProbeInputBytesV1 = 96u", "KSNativeRTProbeOutputBytesV1 = 320u",
        )),
        "inputCountGuardPrecedesRead": block.index("if (gid >= inputCount) return") < block.index("inputs[gid]"),
        "cartesianNullGatePrecedesNativeSampling": (
            block.index("!cartNullAdmitted") <
            block.index("rt_covariant_native_harm_sample_phi_ks_v1(",
                        block.index("kernel void kerrKSNativeRTProbeV1"))
        ),
        "phiWindingUsesUnsnappedOrdinaryAddition": (
            "spherical.X.w + 2.0 * M_PI * phiWinding" in kernel and
            "samplePhiKS = spherical.X.w" in kernel and
            "round(samplePhiKS" not in kernel and
            "floor(samplePhiKS" not in kernel and
            "fmod(samplePhiKS" not in kernel
        ),
    }


def group_indices(rows: Sequence[Mapping[str, Any]], name: str) -> list[int]:
    return [index for index, row in enumerate(rows) if row.get("group") == name]


def exact_source_equal(actual: Mapping[str, np.ndarray], indices: Sequence[int]) -> bool:
    fields = ("primitive0", "primitive1", "uKS", "bKS")
    base = indices[0]
    return all(np.array_equal(actual[field][indices], np.broadcast_to(actual[field][base], actual[field][indices].shape))
               for field in fields) and np.array_equal(
        actual["source"][indices, :3], np.broadcast_to(actual["source"][base, :3], actual["source"][indices, :3].shape)
    )


def source_group_scaled_error(actual: Mapping[str, np.ndarray], indices: Sequence[int]) -> float:
    base = indices[0]
    maxima = []
    for field in ("primitive0", "primitive1", "uKS", "bKS"):
        reference = np.broadcast_to(actual[field][base], actual[field][indices].shape)
        maxima.append(scaled_error(actual[field][indices], reference))
    source_reference = np.broadcast_to(
        actual["source"][base, :3], actual["source"][indices, :3].shape
    )
    maxima.append(scaled_error(actual["source"][indices, :3], source_reference))
    return max(maxima)


def mutation_witness(
    name: str, normal: Mapping[str, np.ndarray], mutated: Mapping[str, np.ndarray],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    changed = np.any(normal["raw"] != mutated["raw"], axis=1)
    status_changed = normal["status"][:, 0] != mutated["status"][:, 0]
    field_map = {
        "phi_as_bl": ("primitive0", np.arange(len(rows))),
        "cart_q_as_spherical": ("qKS", np.arange(len(rows))),
        "abs_qt": ("frequency", np.flatnonzero(normal["qKS"][:, 0] < 0.0)),
        "euclidean_qfluid": ("frequency", np.arange(len(rows))),
        "source_qobs": ("source", np.asarray(group_indices(rows, "observer_independence"))),
        "euclidean_path": ("transfer", np.asarray(group_indices(rows, "affine_gauge"))),
        "skip_cart_null_gate": (
            "classification",
            np.asarray([
                index for index, row in enumerate(rows)
                if row["label"] == "combined_outside_support_nonnull"
            ]),
        ),
    }
    field, indices = field_map[name]
    indices = np.asarray(indices, dtype=np.int64)
    if indices.size:
        delta = np.abs(
            normal[field][indices].astype(np.float64) -
            mutated[field][indices].astype(np.float64)
        )
        maximum = float(np.max(delta))
        intended_changed = bool(np.any(delta > 0.0) or np.any(status_changed[indices]))
    else:
        maximum, intended_changed = 0.0, False
    return {
        "changedRowCount": int(np.count_nonzero(changed)),
        "statusChangedRowCount": int(np.count_nonzero(status_changed)),
        "intendedWitnessRowCount": int(indices.size),
        "intendedField": field, "intendedMaximumAbsoluteDifference": maximum,
        "detected": bool(intended_changed),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--skip-mutations", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    source_snapshot_start = validation_source_snapshot()
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)

    source_path = out / "synthetic_ks_rt_format2_source.h5"
    write_synthetic_hdf5(source_path)
    source_dump = load_native_dump(source_path, "synthetic")
    # All CPU comparisons consume the same fixed binary32 coordinate ABI as
    # Metal.  The source HDF5 retains its exact binary64 2pi/n3 declaration.
    abi_config = replace(
        source_dump.config,
        dx3=f32(f32(2.0 * math.pi) / source_dump.config.n3),
    )
    dump = replace(source_dump, config=abi_config)
    units_path, native_path = out / "physical_units_v1.bin", out / "native_grid_v1.bin"
    vol0, vol1 = out / "vol0.bin", out / "vol1.bin"
    units_path.write_bytes(source_bytes()); native_path.write_bytes(native_grid_bytes(dump))
    write_format2_textures(dump, vol0, vol1)

    rows = make_rows(dump)
    input_path = out / "probe_inputs.bin"
    encode_rows(rows, input_path)
    row_manifest = [
        {key: json_scalar(value) for key, value in row.items()
         if key not in {"X", "P", "controls", "reserved"}}
        | {
            "X": [json_scalar(value) for value in row["X"]],
            "P": [json_scalar(value) for value in row["P"]],
            "controls": [json_scalar(value) for value in row["controls"]],
            "reserved": [json_scalar(value) for value in row["reserved"]],
        }
        for row in rows
    ]
    atomic_json(out / "row_manifest.json", {"rows": row_manifest})

    runner_source, runner = out / "ks_native_rt_runner.swift", out / "ks_native_rt_runner"
    runner_source.write_text(SWIFT_RUNNER, encoding="utf-8")
    swift_prefix, swift_env = swift_compile_prefix()
    swift_command = swift_prefix + [
        "-O", "-framework", "Foundation", "-framework", "Metal",
        str(runner_source), "-o", str(runner),
    ]
    run(swift_command, log=out / "swift_compile.log", environment=swift_env)

    default_library, default_compile, default_link = compile_metallib(out, "default", None, enabled=False)
    absent_command = [str(runner), "--assert-absent", str(default_library)]
    absent_result = run(absent_command, log=out / "run_default_absence.log")
    absent_device = json.loads(absent_result.stdout)

    normal_library, normal_compile, normal_link = compile_metallib(out, "normal", None)
    normal_callgraph = air_callgraph_attestation(out / "ks_native_rt_normal.air")
    normal_preprocessed, normal_preprocess_command = preprocessed_direct_path(
        out, "normal", None
    )
    dims = (dump.config.n3, dump.config.n2, dump.config.n1)
    normal, normal_command, device = dispatch(
        runner, normal_library, units_path, native_path, input_path,
        out / "normal.bin", vol0, vol1, dims, len(rows), out / "run_normal.log",
    )
    repeat, repeat_command, _ = dispatch(
        runner, normal_library, units_path, native_path, input_path,
        out / "normal_repeat.bin", vol0, vol1, dims, len(rows), out / "run_normal_repeat.log",
    )

    intended_valid = [i for i, row in enumerate(rows) if row["expectedStatus"] == STATUS_VALID]
    expected_status = np.asarray([row["expectedStatus"] for row in rows], dtype=np.uint32)
    expected_classification = np.asarray(
        [row["expectedClassification"] for row in rows], dtype=np.uint32
    )
    actual_status = normal["status"][:, 0]
    oracles = {index: cpu_oracle(dump, rows[index]) for index in intended_valid}

    def stack(field: str) -> tuple[np.ndarray, np.ndarray]:
        return normal[field][intended_valid], np.stack([oracles[index][field] for index in intended_valid])

    coordinate_actual, coordinate_expected = stack("spherical")
    coordinate_nonphi = scaled_error(coordinate_actual[:, :3], coordinate_expected[:, :3])
    coordinate_phi = angle_scaled_error(coordinate_actual[:, 3], coordinate_expected[:, 3])
    q_actual, q_expected = stack("qKS")
    native_actual, native_expected = stack("native")
    p0_actual, p0_expected = stack("primitive0")
    p1_actual, p1_expected = stack("primitive1")
    u_actual, u_expected = stack("uKS")
    b_actual, b_expected = stack("bKS")
    invariants0_actual, invariants0_expected = stack("invariants0")
    invariants1_actual, invariants1_expected = stack("invariants1")
    frequency_actual, frequency_expected = stack("frequency")
    source_actual, source_expected = stack("source")
    units_actual, units_expected = stack("units")
    transfer_expected = np.stack([scalar_step_from_readback(normal, index) for index in intended_valid])
    transfer_actual = normal["transfer"][intended_valid]

    primitive_metric = max(scaled_error(p0_actual, p0_expected), scaled_error(p1_actual, p1_expected))
    metrics: dict[str, Any] = {
        "coordinateNonPhiScaledMaximum": coordinate_nonphi,
        "coordinatePhiScaledMaximum": coordinate_phi,
        "canonicalCovectorScaledMaximum": scaled_error(q_actual, q_expected),
        "nativeCoordinateAbsoluteMaximum": float(np.max(np.abs(native_actual - native_expected))),
        "primitiveScaledMaximum": primitive_metric,
        "uKSScaledMaximum": scaled_error(u_actual, u_expected),
        "bKSScaledMaximum": scaled_error(b_actual, b_expected),
        "hamiltonianAbsoluteMaximum": float(np.max(np.abs(
            invariants0_actual[:, :2] - invariants0_expected[:, :2]
        ))),
        "bSquaredScaledMaximum": scaled_error(
            invariants1_actual[:, 0], invariants1_expected[:, 0]
        ),
        "sinPitchAbsoluteMaximum": float(np.max(np.abs(
            invariants1_actual[:, 2] - invariants1_expected[:, 2]
        ))),
        "pPhiScaledMaximum": scaled_error(
            invariants1_actual[:, 3], invariants1_expected[:, 3]
        ),
        "frequencyRelativeMaximum": relative_error(frequency_actual, frequency_expected),
        "sourceRelativeMaximum": relative_error(source_actual, source_expected),
        "unitsRelativeMaximum": relative_error(units_actual, units_expected),
        "transferRelativeMaximum": relative_error(transfer_actual, transfer_expected, 1.0e-38),
        "metalClosureResidualMaximum": float(np.max(normal["invariants0"][intended_valid, 2:4])),
        "metalChartIdentityResidualMaximum": float(np.max(normal["chart"][intended_valid])),
        "metalNullResidualMaximum": float(np.max(normal["chart"][intended_valid, :2])),
        "signedQT": {
            rows[index]["label"]: float(normal["qKS"][index, 0])
            for index in group_indices(rows, "observer_independence")
        },
    }

    observer_indices = group_indices(rows, "observer_independence")
    affine_indices = group_indices(rows, "affine_gauge")
    winding_indices = group_indices(rows, "phi_winding")
    winding_source_error = source_group_scaled_error(normal, winding_indices)
    winding_source_bitwise = exact_source_equal(normal, winding_indices)
    affine_base = affine_indices[1]
    affine_invariants = np.concatenate([
        normal["frequency"][affine_indices, 2:4],
        normal["invariants1"][affine_indices, 2:3],
        normal["coefficients"][affine_indices],
        normal["transfer"][affine_indices],
    ], axis=1)
    affine_reference = np.broadcast_to(affine_invariants[1], affine_invariants.shape)
    affine_error = relative_error(affine_invariants, affine_reference, 1.0e-38)

    checks: dict[str, bool] = {
        **static_contract_checks(),
        "frozenBLSamplerByteIdentical": frozen_bl_hashes()["sampler"]["unchanged"],
        "frozenBLLocalStateByteIdentical": frozen_bl_hashes()["localState"]["unchanged"],
        "defaultMetallibExcludesProbeKernel": bool(absent_device.get("kernelAbsent")),
        "normalPreprocessedDirectPathExcludesForbiddenBLAndCarterHelpers": bool(
            not normal_preprocessed["samplerContainsBLShift"] and
            not normal_preprocessed["localContainsLegacyBLBinder"] and
            not normal_preprocessed["localContainsDeltaInverse"] and
            not normal_preprocessed["localContainsCarter"]
        ),
        "actualAppleMetalDevice": "Apple" in str(device.get("device", "")),
        "actualMetalReadbackHeaderValid": bool(
            np.all(normal["header"][:, 0] == MARKER) and
            np.all(normal["header"][:, 1] == VERSION) and
            np.all(normal["header"][:, 2] == PROBE_OUTPUT.size) and
            np.all(normal["header"][:, 3] == np.arange(len(rows)))
        ),
        "overallStatusMatchesDeclaredCorpus": bool(np.array_equal(actual_status, expected_status)),
        "classificationLanesMatchDeclaredCorpus": bool(
            np.array_equal(normal["classification"], expected_classification)
        ),
        "outsideSupportSeparatedFromInvalid": bool(
            actual_status[[i for i, row in enumerate(rows) if row["label"] == "outside_support"][0]] == STATUS_OUTSIDE_SUPPORT and
            normal["status"][[i for i, row in enumerate(rows) if row["label"] == "outside_support"][0], 1] == NATIVE_OUTSIDE
        ),
        "combinedOutsideAndNonNullFailsBeforeSourceClassification": bool(any(
            row["label"] == "combined_outside_support_nonnull" and
            actual_status[index] == STATUS_INVALID_RAY and
            np.array_equal(normal["classification"][index], (0, 0, 0, 0)) and
            normal["stages"][index, 0] == 0
            for index, row in enumerate(rows)
        )),
        "coefficientDomainExclusionClassified": bool(any(
            row["label"] == "coefficient_domain_excluded" and
            actual_status[index] == STATUS_DOMAIN_EXCLUDED and
            np.array_equal(normal["classification"][index], (1, 0, 1, 0))
            for index, row in enumerate(rows)
        )),
        "sigmaExclusionClassified": bool(any(
            row["label"] == "sigma_source_excluded" and
            actual_status[index] == STATUS_SIGMA_EXCLUDED and
            np.array_equal(normal["classification"][index], (1, 0, 0, 1))
            for index, row in enumerate(rows)
        )),
        "allOutputLanesFinite": bool(all(np.all(np.isfinite(normal[field])) for field in (
            "spherical", "qKS", "native", "primitive0", "primitive1", "uKS", "bKS",
            "invariants0", "invariants1", "frequency", "units", "coefficients",
            "transfer", "source", "chart", "reserved",
        ))),
        "deterministicByteExactRepeat": bool(np.array_equal(normal["raw"], repeat["raw"])),
        "overDispatchCountGuardCompleted": int(device.get("guardThreadCount", -1)) == 7,
        "coordinatesMatchBinary64": max(coordinate_nonphi, coordinate_phi) <= TOLERANCES["coordinateScaled"],
        "canonicalCovectorMatchesBinary64": metrics["canonicalCovectorScaledMaximum"] <= TOLERANCES["canonicalCovectorScaled"],
        "nativeCoordinatesMatchBinary64": metrics["nativeCoordinateAbsoluteMaximum"] <= TOLERANCES["nativeCoordinateAbsolute"],
        "primitiveFirstInterpolationMatchesBinary64": primitive_metric <= TOLERANCES["primitiveScaled"],
        "authoritativeUKSMatchesBinary64": metrics["uKSScaledMaximum"] <= TOLERANCES["fourVectorScaled"],
        "authoritativeBKSMatchesBinary64": metrics["bKSScaledMaximum"] <= TOLERANCES["fourVectorScaled"],
        "cartesianAndKSNullHamiltoniansMatchBinary64": metrics["hamiltonianAbsoluteMaximum"] <= TOLERANCES["invariantResidual"],
        "bSquaredMatchesBinary64": metrics["bSquaredScaledMaximum"] <= TOLERANCES["fourVectorScaled"],
        "covariantPitchMatchesBinary64": metrics["sinPitchAbsoluteMaximum"] <= TOLERANCES["scalarRelative"],
        "canonicalPPhiMatchesBinary64": metrics["pPhiScaledMaximum"] <= TOLERANCES["canonicalCovectorScaled"],
        "frequencyContractionsMatchBinary64": metrics["frequencyRelativeMaximum"] <= TOLERANCES["scalarRelative"],
        "sourceClosureMatchesBinary64": metrics["sourceRelativeMaximum"] <= TOLERANCES["scalarRelative"],
        "physicalUnitsMatchBinary64": metrics["unitsRelativeMaximum"] <= TOLERANCES["scalarRelative"],
        "closureResidualsWithinContract": metrics["metalClosureResidualMaximum"] <= TOLERANCES["invariantResidual"],
        "chartIdentitiesWithinContract": metrics["metalChartIdentityResidualMaximum"] <= TOLERANCES["chartIdentityResidual"],
        "scalarTransferMatchesIndependentAlgebra": metrics["transferRelativeMaximum"] <= TOLERANCES["transferRelative"],
        "intrinsicSourceObserverIndependentBitwise": exact_source_equal(normal, observer_indices),
        "phiWindingSourcePeriodicWithinBinary32Tolerance": (
            winding_source_error <= TOLERANCES["primitiveScaled"]
        ),
        "affineGaugeSourceBitwise": exact_source_equal(normal, affine_indices),
        "affineGaugeTransferInvariant": affine_error <= TOLERANCES["affineInvariantRelative"],
        "signedAndNearZeroQTRepresented": bool(
            normal["qKS"][observer_indices[0], 0] < 0.0 < normal["qKS"][observer_indices[1], 0] and
            abs(normal["qKS"][observer_indices[2], 0]) <= 2.0e-5
        ),
        "nearHorizonDirectKSRowValid": actual_status[observer_indices[0]] == STATUS_VALID,
        "coefficientHelperEvaluatedForValidRows": bool(
            np.all(normal["status"][intended_valid, 3] == COEFFICIENT_EVALUATED)
        ),
        "validClassificationDoesNotConflateEmission": bool(
            np.all(normal["classification"][intended_valid, 0] == 1) and
            np.all(normal["classification"][intended_valid, 1:] == 0)
        ),
    }
    metrics["affineGaugeInvariantRelativeMaximum"] = affine_error
    metrics["phiWindingSourceScaledMaximum"] = winding_source_error
    metrics["phiWindingSourceBitwiseEqual"] = winding_source_bitwise

    mutation_reports: dict[str, Any] = {}
    mutation_commands: dict[str, Any] = {}
    mutation_callgraphs: dict[str, Any] = {}
    mutation_preprocessed: dict[str, Any] = {}
    if not args.skip_mutations:
        for name in MUTATIONS:
            library, compile_command, link_command = compile_metallib(out, name, name)
            callgraph = air_callgraph_attestation(out / f"ks_native_rt_{name}.air")
            mutated, command, _ = dispatch(
                runner, library, units_path, native_path, input_path,
                out / f"mutation_{name}.bin", vol0, vol1, dims, len(rows),
                out / f"run_mutation_{name}.log",
            )
            witness = mutation_witness(name, normal, mutated, rows)
            mutation_reports[name] = witness
            mutation_callgraphs[name] = callgraph
            mutation_commands[name] = {
                "metalCompile": compile_command, "metallib": link_command, "run": command,
            }
            checks[f"mutationDetected_{name}"] = bool(witness["detected"])
            if name == "phi_as_bl":
                preprocessed, preprocess_command = preprocessed_direct_path(
                    out, name, name
                )
                mutation_preprocessed[name] = preprocessed
                mutation_commands[name]["preprocess"] = preprocess_command
                checks["phiAsBLMutantPreprocessedPathContainsForbiddenShift"] = bool(
                    preprocessed["samplerContainsBLShift"]
                )
                witness["standaloneForbiddenShiftAIRSymbolPresent"] = bool(
                    callgraph["legacyBLShiftPresent"]
                )
                witness["AIRSymbolCaveat"] = (
                    "the static shift helper may be inlined; detection is gated by the "
                    "compiled numerical witness plus the guarded source call, not by a "
                    "required standalone AIR symbol"
                )
    else:
        checks["allRequiredMutationsExecuted"] = False

    source_snapshot_end = validation_source_snapshot()
    for label in source_snapshot_start:
        checks[f"sourceStableDuringValidation_{label}"] = bool(
            source_snapshot_start[label] == source_snapshot_end[label]
        )
    checks["allValidationSourcesStableDuringExecution"] = bool(
        source_snapshot_start == source_snapshot_end
    )

    bl_hashes = frozen_bl_hashes()
    failures = sorted(key for key, passed in checks.items() if not passed)
    report: dict[str, Any] = {
        "schema": "kerrKSNativeRTMetalValidationV1",
        "status": "PASS-SCOPED" if not failures else "FAIL-PROMOTION",
        "passed": not failures,
        "productionCutover": False,
        "scientificPromotion": False,
        "publicIllinoisFixtureUsed": False,
        "scope": (
            "actual Apple-Metal validation-only Cartesian-KS to spherical-KS bridge, direct phiKS "
            "format-2 primitive-first sampler, authoritative HARM uKS/bKS contractions, unpolarized "
            "fast-light scalar coefficient invocation, and one local transfer step"
        ),
        "checks": checks, "failures": failures, "metrics": metrics,
        "fixedTolerancePolicy": {
            "values": dict(TOLERANCES),
            "rule": "one predeclared binary32 budget for every valid synthetic row; no per-row relaxation",
        },
        "probeABI": {
            "kernel": KERNEL, "enableMacro": ENABLE, "version": VERSION,
            "inputStrideBytes": PROBE_INPUT.size, "outputStrideBytes": PROBE_OUTPUT.size,
            "productionPackedParamsChanged": False, "productionDispatchChanged": False,
        },
        "corpus": {
            "sourceKind": "deterministic-synthetic-HARM-FMKS-HDF5-to-format2",
            "fixtureSpin": float(dump.spin),
            "signedSpinSweepExecuted": False,
            "rowCount": len(rows), "validRowCount": len(intended_valid),
            "nearHorizonOffsetM": float(
                normal["spherical"][observer_indices[0], 1] -
                (1.0 + math.sqrt(1.0 - dump.spin * dump.spin))
            ),
            "sourceHDF5": str(source_path), "sourceHDF5SHA256": sha256(source_path),
            "sourceDx3Binary64": float(source_dump.config.dx3),
            "metalDx3Binary32": float(dump.config.dx3),
            "dx3ABIRoundingAbsolute": abs(
                float(source_dump.config.dx3) - float(dump.config.dx3)
            ),
            "vol0SHA256": sha256(vol0), "vol1SHA256": sha256(vol1),
            "memoryOrder": ["x1", "x2", "x3", "channel"],
            "metalExtent": {"widthX3": dims[0], "heightX2": dims[1], "depthX1": dims[2]},
        },
        "mutationWitnesses": mutation_reports,
        "validationSourceProvenance": {
            "schema": "ksNativeRTValidationSourceSnapshotV1",
            "capturedBeforeArtifactConstruction": True,
            "start": source_snapshot_start,
            "end": source_snapshot_end,
            "exactStartEndMatch": source_snapshot_start == source_snapshot_end,
        },
        "airCallGraphAttestation": {
            "normal": normal_callgraph, "mutations": mutation_callgraphs,
            "extraction": "informational helper-name metadata only; optimizer inlining makes negative absence non-authoritative",
            "positivePresenceUsedAsPassGate": False,
            "negativeAbsenceUsedAsPassGate": False,
        },
        "preprocessedDirectPathAttestation": {
            "normal": normal_preprocessed, "mutations": mutation_preprocessed,
            "negativeAbsenceUsedAsPassGate": True,
        },
        "frozenBLFunctions": bl_hashes,
        "admissionPolicyDifference": {
            "frozenBL": {
                "uDotBResidual": "abs(u_dot_b)",
                "bFrameResidualDenominator": "max(abs(bFrameSquared),abs(bSquared),1)",
            },
            "directKSValidation": {
                "componentScale": "max(abs(bKS),abs(bComoving))",
                "uDotBResidual": (
                    "abs(dot(u,bKS/componentScale))/"
                    "sqrt(dot(bKS/componentScale,bKS/componentScale))"
                ),
                "bFrameResidual": (
                    "abs(bFrameSquaredUnit-bSquaredUnit)/"
                    "max(abs(bFrameSquaredUnit),abs(bSquaredUnit))"
                ),
                "exactZeroBranch": "all magnetic components exactly zero",
            },
            "ordinaryCorpusDirectAdmissionPassed": bool(
                np.all(normal["status"][intended_valid, 1] == NATIVE_VALID)
            ),
            "policyIsBitIdentical": False,
            "selectedPolicyContract": (
                "docs/realism/kerr_ks_magnetic_admission_policy_v1.md"
            ),
            "policyDecisionPending": False,
            "productionCutoverBlockedPendingPolicyIntegrationAndFullCorpus": True,
        },
        "periodicityClaim": {
            "phiKSPlusMinusTwoPiWithinDeclaredBinary32Tolerance": bool(
                winding_source_error <= TOLERANCES["primitiveScaled"]
            ),
            "bitwisePeriodicityProven": winding_source_bitwise,
            "noWindingSnapOrTestBypass": bool(
                checks["phiWindingUsesUnsnappedOrdinaryAddition"]
            ),
        },
        "device": device,
        "artifacts": {
            "integralMetal": {"path": str(INTEGRAL), "sha256": sha256(INTEGRAL)},
            "volumeRTMetal": {"path": str(VOLUME_RT), "sha256": sha256(VOLUME_RT)},
            "grMathMetal": {"path": str(GR_MATH), "sha256": sha256(GR_MATH)},
            "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256(Path(__file__).resolve())},
            "contract": {"path": str(CONTRACT_DOC), "sha256": sha256(CONTRACT_DOC)},
            "normalMetallib": {"path": str(normal_library), "sha256": sha256(normal_library)},
            "input": {"path": str(input_path), "sha256": sha256(input_path)},
            "normalReadback": {"path": str(out / "normal.bin"), "sha256": sha256(out / "normal.bin")},
        },
        "commands": {
            "swiftCompile": swift_command,
            "defaultMetalCompile": default_compile, "defaultMetallib": default_link,
            "defaultAbsence": absent_command,
            "normalMetalCompile": normal_compile, "normalMetallib": normal_link,
            "normalPreprocess": normal_preprocess_command,
            "normalRun": normal_command, "repeatRun": repeat_command,
            "mutations": mutation_commands,
        },
        "environment": {
            "platform": platform.platform(), "machine": platform.machine(),
            "python": sys.version, "pythonExecutable": sys.executable,
            "numpyVersion": np.__version__, "h5pyVersion": h5py.__version__,
            "selectedByExistingRuntimeProbe": True,
        },
        "limitations": [
            "The production Boyer-Lindquist RT dispatch remains active and byte-frozen; this probe is opt-in only.",
            "The deterministic HDF5 is split directly by this synthetic harness into format-2 RGBA32Float textures; it does not exercise the app's production HDF5 loader and is not a public Illinois snapshot.",
            "The combined gate checks coefficient execution/classification and independently rechecks scalar transfer using read-back j/alpha; independent Dexter coefficient equality is owned by the separate thermal-synchrotron benchmark.",
            "The direct KS sampler uses the component-normalized scale-homogeneous magnetic policy selected by KS-RT-MAG-1, while the frozen BL sampler retains its legacy absolute/unit-floor policy. The policy decision is no longer pending, but this validation-only result does not migrate production dispatch; cutover still requires a separate integration ticket and the full signed-spin, event, image, and external-code corpus.",
            "phiKS +/- 2pi source periodicity is bounded by the declared binary32 tolerance; bitwise periodicity is not claimed and no winding snap/bypass is used.",
            "Only subextremal |a|<1 is admitted; the exact extremal horizon is explicitly outside KS-RT-1.",
            "This corpus executes only a=+0.6; it contains no a<=0 fixture and proves no signed-spin sweep.",
            "The gate is fast-light, unpolarized, single-frequency, local-step validation and does not prove slow-light interpolation, Faraday terms, image integration, absolute flux, or event-boundary policy.",
        ],
    }
    report_path = out / "validation.json"
    atomic_json(report_path, report)
    print(json.dumps(json_ready({key: value for key, value in report.items() if key != "commands"}),
                     indent=2, sort_keys=True, allow_nan=False))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
