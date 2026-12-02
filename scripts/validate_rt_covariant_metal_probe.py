#!/usr/bin/env python3
"""Validate the opt-in RT-COV-1a scalar Metal transfer probe.

This gate intentionally compiles the repository's complete current
``Blackhole/integral.metal`` translation unit with the validation-only
``BH_ENABLE_RT_COVARIANT_TRANSFER_PROBE`` switch.  It dispatches packed
144-byte rows through ``rtCovariantScalarTransferProbeV1`` and compares the
208-byte readback with an independent binary64 implementation of the metric,
BL-to-KS covector transformation, normal-frame fluid reconstruction, frequency
shift, affine/comoving path length, and front-to-back scalar transfer.

The probe is not connected to a production render dispatch.  Passing this gate
therefore establishes only the fixed-coefficient, unpolarized RT-COV-1a
segment contract; it does not promote GRMHD coefficients, polarization,
Faraday transport, an image, or an absolute-flux claim.
"""

from __future__ import annotations

import argparse
import datetime as dt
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
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole/integral.metal"
METAL_ROOT = ROOT / "Blackhole/Metal"
REFERENCE_VALIDATOR = ROOT / "scripts/validate_covariant_transfer_reference.py"
DEFAULT_OUT = Path("/private/tmp/bh_rt_covariant_metal_probe")
KERNEL = "rtCovariantScalarTransferProbeV1"

INPUT_VERSION = 1
INPUT_SIZE = 144
OUTPUT_VERSION = 1
OUTPUT_SIZE = 208
INPUT_FLAG_VALID = 1
INPUT = struct.Struct("<4I32f")
OUTPUT = struct.Struct("<8I44f")

STATUS_VALID = 0
STATUS_INVALID_HEADER = 1
STATUS_INVALID_GEOMETRY = 2
STATUS_INVALID_CANONICAL_RAY = 3
STATUS_INVALID_VELOCITY = 4
STATUS_INVALID_FLUID_FRAME = 5
STATUS_INVALID_FREQUENCY = 6
STATUS_INVALID_COEFFICIENTS = 7
STATUS_NONFINITE_OUTPUT = 8

IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
IPOLE_ARCHIVE_SHA256 = (
    "ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527"
)
IPOLE_FUNCTION_SHA256 = (
    "f45804d722947bc49a9751a2490fbd487bb02abe2b056de276c5f72072955100"
)

MUTATIONS: dict[str, str] = {
    "reverse_order": "BH_RT_COVARIANT_MUTATE_REVERSE_ORDER",
    "euclidean_path": "BH_RT_COVARIANT_MUTATE_EUCLIDEAN_PATH",
    "g_one": "BH_RT_COVARIANT_MUTATE_G_ONE",
    "clamp_beta": "BH_RT_COVARIANT_MUTATE_CLAMP_BETA",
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
let inputURL = URL(fileURLWithPath: CommandLine.arguments[2])
let outputURL = URL(fileURLWithPath: CommandLine.arguments[3])
let input = try Data(contentsOf: inputURL)
guard input.count == count * 144 else {
    die("input ABI mismatch: \(input.count) != \(count * 144)")
}
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let library = try device.makeLibrary(
    URL: URL(fileURLWithPath: CommandLine.arguments[1])
)
guard let function = library.makeFunction(name: "rtCovariantScalarTransferProbeV1") else {
    die("rtCovariantScalarTransferProbeV1 is absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let inputBytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: inputBytes, length: inputBytes.count, options: .storageModeShared
      ),
      let outputBuffer = device.makeBuffer(
          length: count * 208, options: .storageModeShared
      ),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), 0, count * 208)
encoder.setComputePipelineState(pipeline)
encoder.setBuffer(inputBuffer, offset: 0, index: 0)
encoder.setBuffer(outputBuffer, offset: 0, index: 1)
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
try Data(bytes: outputBuffer.contents(), count: count * 208).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rows": count,
    "inputStride": 144,
    "outputStride": 208,
    "threadExecutionWidth": pipeline.threadExecutionWidth,
    "maxTotalThreadsPerThreadgroup": pipeline.maxTotalThreadsPerThreadgroup
]
let summary = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
FileHandle.standardOutput.write(summary)
FileHandle.standardOutput.write(Data("\n".utf8))
'''


class ValidationError(RuntimeError):
    """A hard validation or provenance failure."""


@dataclass(frozen=True)
class Fixture:
    name: str
    r: float
    theta: float
    spin: float
    q_obs: float
    q_bl: tuple[float, float, float, float]
    beta_cyl: tuple[float, float, float]
    nu_obs: float
    affine_m: float
    far_boundary_i: float
    slabs: tuple[tuple[float, float, float, float], ...]
    null_tolerance: float = 2.0e-4
    expected_status: int = STATUS_VALID
    tags: tuple[str, ...] = ()
    slab_count_override: float | None = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--keep-build", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    )


def run(
    command: Sequence[str],
    *,
    cwd: Path,
    log: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    completed = subprocess.run(
        list(command), cwd=cwd, env=environment, text=True, capture_output=True
    )
    log.write_text(
        "$ " + " ".join(command) + "\n\nSTDOUT\n" + completed.stdout
        + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )
    if check and completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def git_output(arguments: Sequence[str]) -> str:
    completed = subprocess.run(
        ["git", *arguments], cwd=ROOT, text=True, capture_output=True
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return math.fsum(x * y for x, y in zip(a, b))


def mat_vec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [dot(row, vector) for row in matrix]


def quadratic(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> float:
    return dot(vector, mat_vec(matrix, vector))


def quadratic_term_scale(
    matrix: Sequence[Sequence[float]],
    vector: Sequence[float],
    *,
    floor: float = 1.0,
) -> float:
    """Condition a quadratic-form cancellation by its expanded terms.

    This is the coordinate-basis-independent *definition* used by the Metal
    admission boundary: diagonal terms enter once and symmetric cross terms
    enter as ``(g_ij + g_ji) q_i q_j``.  The quadratic form itself is still
    evaluated independently in binary64 by :func:`quadratic`.
    """

    terms = [
        matrix[index][index] * vector[index] * vector[index]
        for index in range(len(vector))
    ]
    terms.extend(
        (matrix[row][column] + matrix[column][row])
        * vector[row]
        * vector[column]
        for row in range(len(vector))
        for column in range(row + 1, len(vector))
    )
    return max(math.fsum(abs(term) for term in terms), floor)


def invert_matrix(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    size = len(matrix)
    augmented = [
        [float(matrix[row][column]) for column in range(size)]
        + [1.0 if row == column else 0.0 for column in range(size)]
        for row in range(size)
    ]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) <= 1.0e-300:
            raise ValidationError("singular metric in independent matrix inverse")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        scale = augmented[column][column]
        augmented[column] = [value / scale for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            weight = augmented[row][column]
            augmented[row] = [
                value - weight * pivot_value
                for value, pivot_value in zip(augmented[row], augmented[column])
            ]
    return [row[size:] for row in augmented]


def bl_metric(r: float, theta: float, spin: float) -> tuple[list[list[float]], list[list[float]]]:
    sine = math.sin(theta)
    cosine = math.cos(theta)
    sigma = r * r + spin * spin * cosine * cosine
    delta = r * r - 2.0 * r + spin * spin
    area = (r * r + spin * spin) ** 2 - spin * spin * delta * sine * sine
    gtt = -(1.0 - 2.0 * r / sigma)
    gtphi = -2.0 * spin * r * sine * sine / sigma
    grr = sigma / delta
    gtheta = sigma
    gphi = area * sine * sine / sigma
    cov = [
        [gtt, 0.0, 0.0, gtphi],
        [0.0, grr, 0.0, 0.0],
        [0.0, 0.0, gtheta, 0.0],
        [gtphi, 0.0, 0.0, gphi],
    ]
    inv = [
        [-area / (sigma * delta), 0.0, 0.0, -2.0 * spin * r / (sigma * delta)],
        [0.0, delta / sigma, 0.0, 0.0],
        [0.0, 0.0, 1.0 / sigma, 0.0],
        [
            -2.0 * spin * r / (sigma * delta),
            0.0,
            0.0,
            (delta - spin * spin * sine * sine)
            / (sigma * delta * sine * sine),
        ],
    ]
    return cov, inv


def ks_geometry(r: float, theta: float, spin: float) -> dict[str, Any]:
    sine = math.sin(theta)
    cosine = math.cos(theta)
    sine2 = sine * sine
    sigma = r * r + spin * spin * cosine * cosine
    delta = r * r - 2.0 * r + spin * spin
    f = 2.0 * r / sigma
    cov = [
        [-1.0 + f, f, 0.0, -spin * f * sine2],
        [f, 1.0 + f, 0.0, -spin * sine2 * (1.0 + f)],
        [0.0, 0.0, sigma, 0.0],
        [
            -spin * f * sine2,
            -spin * sine2 * (1.0 + f),
            0.0,
            sine2 * (sigma + spin * spin * sine2 * (1.0 + f)),
        ],
    ]
    lapse = 1.0 / math.sqrt(1.0 + f)
    normal = [1.0 / lapse, -lapse * f, 0.0, 0.0]
    gamma_rr = cov[1][1]
    gamma_theta = cov[2][2]
    gamma_rphi = cov[1][3]
    gamma_phi = cov[3][3]
    phi_norm2 = gamma_phi - gamma_rphi * gamma_rphi / gamma_rr
    e_r = [0.0, 1.0 / math.sqrt(gamma_rr), 0.0, 0.0]
    e_theta = [0.0, 0.0, 1.0 / math.sqrt(gamma_theta), 0.0]
    phi_norm = math.sqrt(phi_norm2)
    e_phi = [0.0, -(gamma_rphi / gamma_rr) / phi_norm, 0.0, 1.0 / phi_norm]
    return {
        "cov": cov,
        "inv": invert_matrix(cov),
        "sigma": sigma,
        "delta": delta,
        "f": f,
        "lapse": lapse,
        "normal": normal,
        "axes": [e_r, e_theta, e_phi],
    }


def binary32_qks_admission_residual(
    r: float,
    theta: float,
    spin: float,
    q_bl: Sequence[float],
) -> tuple[list[float], float]:
    """Reproduce only the packed-float BL->KS admission boundary.

    The physical reference elsewhere remains binary64.  This helper quantizes
    the coordinate subtraction because RT-COV-1a explicitly rejects a ray
    when that storage/coordinate transformation loses nullness in binary32.
    The compensated product sum for Delta is modeled as the correctly rounded
    sum of the two exact products of its already-quantized operands.
    """

    r32 = f32(r)
    theta32 = f32(theta)
    spin32 = f32(spin)
    q32 = [f32(value) for value in q_bl]
    r_minus_two = f32(r32 - 2.0)
    delta32 = f32(r32 * r_minus_two + spin32 * spin32)
    two_r_over_delta = f32(f32(2.0 * r32) / delta32)
    spin_over_delta = f32(spin32 / delta32)
    radial = f32(
        f32(q32[1] - f32(two_r_over_delta * q32[0]))
        - f32(spin_over_delta * q32[3])
    )
    q_ks = [q32[0], radial, q32[2], q32[3]]
    geometry = ks_geometry(r32, theta32, spin32)
    q_null_ks = quadratic(geometry["inv"], q_ks)
    q_scale = quadratic_term_scale(geometry["inv"], q_ks)
    scaled = abs(q_null_ks) / q_scale
    return q_ks, scaled


def normalize3(value: Sequence[float]) -> tuple[float, float, float]:
    norm = math.sqrt(dot(value, value))
    if not norm > 0.0:
        raise ValidationError("zero local photon direction")
    return tuple(component / norm for component in value)  # type: ignore[return-value]


def ks_normal_launch_q_bl(
    r: float, theta: float, spin: float, direction: Sequence[float]
) -> tuple[tuple[float, float, float, float], float]:
    geometry = ks_geometry(r, theta, spin)
    local = normalize3(direction)
    q_con = [-component for component in geometry["normal"]]
    for weight, axis in zip(local, geometry["axes"]):
        q_con = [value + weight * basis for value, basis in zip(q_con, axis)]
    q_ks = mat_vec(geometry["cov"], q_con)
    q_obs = dot(q_ks, geometry["normal"])
    delta = geometry["delta"]
    q_bl = (
        q_ks[0],
        q_ks[1] + (2.0 * r / delta) * q_ks[0]
        + (spin / delta) * q_ks[3],
        q_ks[2],
        q_ks[3],
    )
    return q_bl, q_obs


def bl_zamo_launch_q(
    r: float, theta: float, spin: float, direction: Sequence[float]
) -> tuple[tuple[float, float, float, float], float]:
    cov, _ = bl_metric(r, theta, spin)
    sine = math.sin(theta)
    cosine = math.cos(theta)
    sigma = r * r + spin * spin * cosine * cosine
    delta = r * r - 2.0 * r + spin * spin
    area = (r * r + spin * spin) ** 2 - spin * spin * delta * sine * sine
    lapse = math.sqrt(sigma * delta / area)
    omega = 2.0 * spin * r / area
    normal = [1.0 / lapse, 0.0, 0.0, omega / lapse]
    axes = [
        [0.0, math.sqrt(delta / sigma), 0.0, 0.0],
        [0.0, 0.0, 1.0 / math.sqrt(sigma), 0.0],
        [0.0, 0.0, 0.0, math.sqrt(sigma / (area * sine * sine))],
    ]
    local = normalize3(direction)
    q_con = [-component for component in normal]
    for weight, axis in zip(local, axes):
        q_con = [value + weight * basis for value, basis in zip(q_con, axis)]
    q_cov = mat_vec(cov, q_con)
    return tuple(q_cov), dot(q_cov, normal)  # type: ignore[return-value]


def smooth_slabs(count: int) -> tuple[tuple[float, float, float, float], ...]:
    source = 1.7
    rows: list[tuple[float, float, float, float]] = []
    for index in range(count):
        x = (index + 0.5) / count
        alpha = 0.2 + 0.1 * x + x * x
        rows.append((source * alpha, alpha, 1.0 / count, 0.0))
    return tuple(rows)


def build_fixtures() -> list[Fixture]:
    far_r = 1.0e4
    equator = 0.5 * math.pi
    radial_q, q_obs = ks_normal_launch_q_bl(far_r, equator, 0.0, (1.0, 0.0, 0.0))
    diagonal_q, diagonal_q_obs = ks_normal_launch_q_bl(
        18.0, 1.1, 0.55, (0.75, -0.25, 0.6123724357)
    )
    q_neg, q_neg_obs = bl_zamo_launch_q(1.6, equator, 0.9, (0.0, 0.0, 1.0))
    q_pos, q_pos_obs = bl_zamo_launch_q(1.6, equator, 0.9, (0.0, 0.0, -1.0))
    q_neg_spin, q_neg_spin_obs = bl_zamo_launch_q(
        1.6, equator, -0.9, (0.0, 0.0, -1.0)
    )
    large_momentum_q, large_momentum_q_obs = ks_normal_launch_q_bl(
        1.52, 1.17, 0.9, (0.64, 0.76, 0.11)
    )
    zero_qt_r = 1.6
    _, zero_qt_inverse = bl_metric(zero_qt_r, equator, 0.9)
    zero_qt_qr = math.sqrt(-zero_qt_inverse[3][3] / zero_qt_inverse[1][1])
    zero_qt_q = (0.0, zero_qt_qr, 0.0, 1.0)
    zero_qt_sigma = zero_qt_r * zero_qt_r
    zero_qt_delta = zero_qt_r * zero_qt_r - 2.0 * zero_qt_r + 0.9 * 0.9
    zero_qt_area = (zero_qt_r * zero_qt_r + 0.9 * 0.9) ** 2 \
        - 0.9 * 0.9 * zero_qt_delta
    zero_qt_lapse = math.sqrt(zero_qt_sigma * zero_qt_delta / zero_qt_area)
    zero_qt_omega = 2.0 * 0.9 * zero_qt_r / zero_qt_area
    zero_qt_q_obs = zero_qt_omega / zero_qt_lapse
    extreme_positive_q, extreme_positive_q_obs = ks_normal_launch_q_bl(
        1.2, 1.0, 0.998, (0.71, -0.63, 0.3122498999)
    )
    extreme_negative_q, extreme_negative_q_obs = ks_normal_launch_q_bl(
        1.2, 1.0, -0.998, (0.71, -0.63, -0.3122498999)
    )
    near_extreme_q, near_extreme_q_obs = ks_normal_launch_q_bl(
        1.03, 1.2, 0.9999, (0.69, 0.71, 0.1407124728)
    )

    base = dict(
        r=far_r,
        theta=equator,
        spin=0.0,
        q_obs=q_obs,
        q_bl=radial_q,
        beta_cyl=(0.0, 0.0, 0.0),
        nu_obs=2.30e11,
        affine_m=1.0,
        far_boundary_i=0.25,
        null_tolerance=2.0e-4,
        expected_status=STATUS_VALID,
    )
    fixtures = [
        Fixture(
            name="a0_asymptotic_minkowski_vacuum_boundary",
            slabs=((0.0, 0.0, 1.0, 0.0),),
            tags=("a=0", "minkowski-far", "vacuum", "boundary"),
            **base,
        ),
        Fixture(
            name="a0_asymptotic_minkowski_pure_emission",
            slabs=((1.25, 0.0, 1.0, 0.0),),
            tags=("a=0", "minkowski-far", "alpha=0", "pure-emission"),
            **base,
        ),
        Fixture(
            name="special_relativistic_radial_doppler",
            beta_cyl=(0.6, 0.0, 0.0),
            slabs=((0.8, 0.4, 1.0, 0.0),),
            tags=("SR-Doppler",),
            **{key: value for key, value in base.items() if key != "beta_cyl"},
        ),
        Fixture(
            name="sr_doppler_vacuum_comoving_far_boundary",
            beta_cyl=(0.6, 0.0, 0.0),
            far_boundary_i=0.8,
            slabs=((0.0, 0.0, 1.0, 0.0),),
            tags=("SR-Doppler", "vacuum", "comoving-boundary", "g^3"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"beta_cyl", "far_boundary_i"}
            },
        ),
        Fixture(
            name="kerr_ergoregion_negative_q_t",
            r=1.6,
            theta=equator,
            spin=0.9,
            q_obs=q_neg_obs,
            q_bl=q_neg,
            beta_cyl=(0.04, -0.08, 0.03),
            nu_obs=2.30e11,
            affine_m=0.7,
            far_boundary_i=0.12,
            slabs=((0.7, 0.35, 0.4, 0.0), (1.1, 0.8, 0.6, 0.0)),
            tags=("Kerr", "ergoregion", "q_t<0", "a>0"),
        ),
        Fixture(
            name="kerr_ergoregion_positive_q_t",
            r=1.6,
            theta=equator,
            spin=0.9,
            q_obs=q_pos_obs,
            q_bl=q_pos,
            beta_cyl=(-0.05, 0.06, -0.02),
            nu_obs=2.30e11,
            affine_m=0.7,
            far_boundary_i=0.12,
            slabs=((0.7, 0.35, 0.4, 0.0), (1.1, 0.8, 0.6, 0.0)),
            tags=("Kerr", "ergoregion", "q_t>0", "a>0"),
        ),
        Fixture(
            name="negative_spin_ergoregion_negative_q_t",
            r=1.6,
            theta=equator,
            spin=-0.9,
            q_obs=q_neg_spin_obs,
            q_bl=q_neg_spin,
            beta_cyl=(0.02, -0.04, 0.01),
            nu_obs=2.30e11,
            affine_m=0.5,
            far_boundary_i=0.0,
            slabs=((0.6, 0.2, 1.0, 0.0),),
            tags=("Kerr", "ergoregion", "q_t<0", "a<0"),
        ),
        Fixture(
            name="kerr_large_radial_polar_covariant_momentum",
            r=1.52,
            theta=1.17,
            spin=0.9,
            q_obs=large_momentum_q_obs,
            q_bl=large_momentum_q,
            beta_cyl=(0.03, -0.02, 0.04),
            nu_obs=2.30e11,
            affine_m=0.4,
            far_boundary_i=0.05,
            slabs=((0.9, 0.45, 1.0, 0.0),),
            null_tolerance=5.0e-4,
            tags=("Kerr", "large-q_r", "large-q_theta", "all-component-null-scale"),
        ),
        Fixture(
            name="kerr_ergoregion_exact_zero_q_t",
            r=zero_qt_r,
            theta=equator,
            spin=0.9,
            q_obs=zero_qt_q_obs,
            q_bl=zero_qt_q,
            beta_cyl=(0.0, 0.0, 0.0),
            nu_obs=2.30e11,
            affine_m=0.5,
            far_boundary_i=0.1,
            slabs=((0.4, 0.3, 1.0, 0.0),),
            null_tolerance=5.0e-4,
            tags=("Kerr", "ergoregion", "q_t=0-exact", "all-component-null-scale"),
        ),
        Fixture(
            name="extreme_positive_spin_metric_frame",
            r=1.2,
            theta=1.0,
            spin=0.998,
            q_obs=extreme_positive_q_obs,
            q_bl=extreme_positive_q,
            beta_cyl=(0.05, -0.04, 0.02),
            nu_obs=2.30e11,
            affine_m=0.3,
            far_boundary_i=0.0,
            slabs=((0.5, 0.25, 1.0, 0.0),),
            null_tolerance=7.5e-4,
            tags=("Kerr", "a=+0.998", "metric-frame"),
        ),
        Fixture(
            name="extreme_negative_spin_metric_frame",
            r=1.2,
            theta=1.0,
            spin=-0.998,
            q_obs=extreme_negative_q_obs,
            q_bl=extreme_negative_q,
            beta_cyl=(-0.04, 0.05, -0.02),
            nu_obs=2.30e11,
            affine_m=0.3,
            far_boundary_i=0.0,
            slabs=((0.5, 0.25, 1.0, 0.0),),
            null_tolerance=7.5e-4,
            tags=("Kerr", "a=-0.998", "metric-frame"),
        ),
        Fixture(
            name="near_extremal_horizon_conditioning",
            r=1.03,
            theta=1.2,
            spin=0.9999,
            q_obs=near_extreme_q_obs,
            q_bl=near_extreme_q,
            beta_cyl=(0.01, -0.015, 0.02),
            nu_obs=2.30e11,
            affine_m=0.1,
            far_boundary_i=0.0,
            slabs=((0.4, 0.2, 1.0, 0.0),),
            null_tolerance=1.0e-3,
            expected_status=STATUS_INVALID_CANONICAL_RAY,
            tags=(
                "Kerr",
                "a=0.9999",
                "near-horizon",
                "out-of-scope-conditioning-witness",
            ),
        ),
        Fixture(
            name="high_optical_depth",
            slabs=((2300.0, 1000.0, 1.0, 0.0),),
            tags=("high-tau",),
            **base,
        ),
        Fixture(
            name="high_tau_high_j_source_ratio_avoids_float_overflow",
            affine_m=1.0e20,
            far_boundary_i=0.0,
            slabs=((1.0e20, 1.0, 1.0, 0.0),),
            tags=("high-tau", "high-j", "stable-source-ratio"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="noncommutative_near_then_far_slabs",
            affine_m=2.0,
            far_boundary_i=0.0,
            slabs=((1.0, 1.0, 0.5, 0.0), (10.0, 1.0, 0.5, 0.0)),
            tags=("front-to-back", "noncommutative"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="constant_segment_semigroup_n1",
            affine_m=1.9,
            far_boundary_i=0.27,
            slabs=((0.93, 0.41, 1.0, 0.0),),
            tags=("constant-segment", "semigroup", "N=1"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="constant_segment_semigroup_n4",
            affine_m=1.9,
            far_boundary_i=0.27,
            slabs=((0.93, 0.41, 0.25, 0.0),) * 4,
            tags=("constant-segment", "semigroup", "N=4"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="affine_rescale_base",
            r=18.0,
            theta=1.1,
            spin=0.55,
            q_obs=diagonal_q_obs,
            q_bl=diagonal_q,
            beta_cyl=(0.24, -0.13, 0.08),
            nu_obs=3.45e11,
            affine_m=1.4,
            far_boundary_i=0.31,
            slabs=((0.5, 0.2, 0.25, 0.0), (1.4, 0.7, 0.75, 0.0)),
            tags=("affine-rescale-base",),
        ),
        Fixture(
            name="smooth_midpoint_n1",
            affine_m=2.0,
            far_boundary_i=0.2,
            slabs=smooth_slabs(1),
            tags=("refinement", "N=1"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="smooth_midpoint_n2",
            affine_m=2.0,
            far_boundary_i=0.2,
            slabs=smooth_slabs(2),
            tags=("refinement", "N=2"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="smooth_midpoint_n4",
            affine_m=2.0,
            far_boundary_i=0.2,
            slabs=smooth_slabs(4),
            tags=("refinement", "N=4"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i"}
            },
        ),
        Fixture(
            name="invalid_superluminal_beta",
            beta_cyl=(1.01, 0.0, 0.0),
            slabs=((0.5, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_VELOCITY,
            tags=("fail-closed", "superluminal-beta"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"beta_cyl", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_non_null_q",
            q_bl=(radial_q[0], radial_q[1] + 0.25, radial_q[2], radial_q[3]),
            slabs=((0.5, 0.2, 1.0, 0.0),),
            null_tolerance=1.0e-6,
            expected_status=STATUS_INVALID_CANONICAL_RAY,
            tags=("fail-closed", "non-null-q"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"q_bl", "null_tolerance", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_negative_emissivity",
            slabs=((-0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "negative-j"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_negative_absorptivity",
            slabs=((0.1, -0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "negative-alpha"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_future_directed_q_qfluid_nonpositive",
            q_bl=tuple(-value for value in radial_q),
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_FREQUENCY,
            tags=("fail-closed", "qFluid<=0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"q_bl", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_zero_active_slab_fraction",
            slabs=((0.1, 0.2, 0.0, 0.0),),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "zero-fraction"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_slab_fraction_sum_mismatch",
            slabs=((0.1, 0.2, 0.4, 0.0), (0.2, 0.3, 0.4, 0.0)),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "fraction-sum!=1"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_excessive_null_tolerance",
            slabs=((0.1, 0.2, 1.0, 0.0),),
            null_tolerance=1.01e-3,
            expected_status=STATUS_INVALID_CANONICAL_RAY,
            tags=("fail-closed", "null-tolerance>1e-3"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"null_tolerance", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_inflated_qobs_cannot_hide_non_null_q",
            q_obs=1.0e20,
            q_bl=(radial_q[0], radial_q[1] + 0.25, radial_q[2], radial_q[3]),
            slabs=((0.1, 0.2, 1.0, 0.0),),
            null_tolerance=1.0e-6,
            expected_status=STATUS_INVALID_CANONICAL_RAY,
            tags=("fail-closed", "qObs-not-null-scale", "non-null-q"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"q_obs", "q_bl", "null_tolerance", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_huge_slab_count_float",
            slabs=((0.1, 0.2, 1.0, 0.0),),
            slab_count_override=1.0e30,
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "slab-count-conversion"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_negative_slab_count_float",
            slabs=((0.1, 0.2, 1.0, 0.0),),
            slab_count_override=-1.0,
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "negative-slab-count"),
            **{
                key: value
                for key, value in base.items()
                if key != "expected_status"
            },
        ),
        Fixture(
            name="invalid_affine_substep_underflow",
            affine_m=1.0e-30,
            far_boundary_i=0.0,
            slabs=(
                (0.0, 0.0, 1.0e-20, 0.0),
                (0.0, 0.0, 1.0 / 3.0, 0.0),
                (0.0, 0.0, 1.0 / 3.0, 0.0),
                (0.0, 0.0, 1.0 - 2.0 / 3.0 - 1.0e-20, 0.0),
            ),
            expected_status=STATUS_NONFINITE_OUTPUT,
            tags=("fail-closed", "binary32-affine-underflow"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "far_boundary_i", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_zero_qobs",
            q_obs=0.0,
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_GEOMETRY,
            tags=("fail-closed", "qObs=0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"q_obs", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_negative_qobs",
            q_obs=-1.0,
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_GEOMETRY,
            tags=("fail-closed", "qObs<0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"q_obs", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_zero_affine_interval",
            affine_m=0.0,
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "affine=0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_negative_affine_interval",
            affine_m=-1.0,
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_COEFFICIENTS,
            tags=("fail-closed", "affine<0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"affine_m", "expected_status"}
            },
        ),
        Fixture(
            name="invalid_zero_observer_frequency",
            nu_obs=0.0,
            slabs=((0.1, 0.2, 1.0, 0.0),),
            expected_status=STATUS_INVALID_FREQUENCY,
            tags=("fail-closed", "nuObs=0"),
            **{
                key: value
                for key, value in base.items()
                if key not in {"nu_obs", "expected_status"}
            },
        ),
    ]
    scale = 7.0
    affine_base = next(row for row in fixtures if row.name == "affine_rescale_base")
    fixtures.insert(
        9,
        replace(
            affine_base,
            name="affine_rescale_q7_lambda_over7",
            q_obs=affine_base.q_obs * scale,
            q_bl=tuple(value * scale for value in affine_base.q_bl),
            affine_m=affine_base.affine_m / scale,
            tags=("affine-rescale-C=7",),
        ),
    )
    return fixtures


def pack_fixture(row_id: int, fixture: Fixture) -> bytes:
    if not 1 <= len(fixture.slabs) <= 4:
        raise ValidationError(f"{fixture.name}: slab count is outside packed ABI")
    slabs = list(fixture.slabs) + [(0.0, 0.0, 0.0, 0.0)] * (4 - len(fixture.slabs))
    floats: list[float] = [
        fixture.r,
        fixture.theta,
        fixture.spin,
        fixture.q_obs,
        *fixture.q_bl,
        *fixture.beta_cyl,
        fixture.nu_obs,
        fixture.affine_m,
        (
            fixture.slab_count_override
            if fixture.slab_count_override is not None
            else float(len(fixture.slabs))
        ),
        fixture.far_boundary_i,
        fixture.null_tolerance,
    ]
    for slab in slabs:
        floats.extend(slab)
    return INPUT.pack(
        INPUT_VERSION, INPUT_SIZE, row_id, INPUT_FLAG_VALID, *floats
    )


def decode_input(raw: bytes, offset: int) -> dict[str, Any]:
    values = INPUT.unpack_from(raw, offset)
    header = list(values[:4])
    floats = list(values[4:])
    return {
        "header": header,
        "geometry": floats[0:4],
        "qCovBL": floats[4:8],
        "betaAndNu": floats[8:12],
        "controls": floats[12:16],
        "slabs": [floats[16 + 4 * index : 20 + 4 * index] for index in range(4)],
    }


def decode_output(raw: bytes, offset: int) -> dict[str, Any]:
    values = OUTPUT.unpack_from(raw, offset)
    integers = list(values[:8])
    floats = list(values[8:])
    names = [
        "qCovKS",
        "uConKS",
        "frequency",
        "invariants",
        "path",
        "transfer",
        "segmentEmission",
        "segmentTau",
        "segmentTransmission",
        "metric",
        "frame",
    ]
    result: dict[str, Any] = {
        "header": integers[:4],
        "status": integers[4:8],
    }
    for index, name in enumerate(names):
        result[name] = floats[4 * index : 4 * index + 4]
    return result


def metric_dot(metric: Sequence[Sequence[float]], x: Sequence[float], y: Sequence[float]) -> float:
    return dot(x, mat_vec(metric, y))


def independent_reference(input_row: Mapping[str, Any]) -> dict[str, Any]:
    header = input_row["header"]
    r, theta, spin, q_obs = input_row["geometry"]
    q_bl = input_row["qCovBL"]
    beta_r_cyl, beta_phi_cyl, beta_z_cyl, nu_obs = input_row["betaAndNu"]
    affine_m, slab_count_float, far_i, null_tolerance = input_row["controls"]
    result: dict[str, Any] = {
        "valid": False,
        "status": STATUS_INVALID_HEADER,
        "processed": 0,
        "declared": 0,
    }
    finite_header_fields = [
        *input_row["geometry"],
        *q_bl,
        *input_row["betaAndNu"],
        *input_row["controls"],
    ]
    if (
        header[0] != INPUT_VERSION
        or header[1] != INPUT_SIZE
        or header[3] != INPUT_FLAG_VALID
        or not all(math.isfinite(value) for value in finite_header_fields)
    ):
        return result
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
    if not (
        r > horizon
        and 1.0e-5 < theta < math.pi - 1.0e-5
        and abs(spin) < 1.0
        and q_obs > 0.0
    ):
        result["status"] = STATUS_INVALID_GEOMETRY
        return result
    geometry = ks_geometry(r, theta, spin)
    _, inverse_bl = bl_metric(r, theta, spin)
    q_null = quadratic(inverse_bl, q_bl)
    q_scale = quadratic_term_scale(inverse_bl, q_bl)
    scaled_q_null = abs(q_null) / q_scale
    result["scaledQNull"] = scaled_q_null
    if not (
        0.0 < null_tolerance <= f32(1.0e-3)
        and math.isfinite(scaled_q_null)
        and scaled_q_null <= null_tolerance
    ):
        result["status"] = STATUS_INVALID_CANONICAL_RAY
        return result
    delta = geometry["delta"]
    q_ks = [
        q_bl[0],
        q_bl[1] - (2.0 * r / delta) * q_bl[0]
        - (spin / delta) * q_bl[3],
        q_bl[2],
        q_bl[3],
    ]
    q_ks_binary32, scaled_q_null_ks_binary32 = binary32_qks_admission_residual(
        r, theta, spin, q_bl
    )
    scaled_q_null_combined = max(scaled_q_null, scaled_q_null_ks_binary32)
    result["binary32QCovKS"] = q_ks_binary32
    result["binary32ScaledQNullKS"] = scaled_q_null_ks_binary32
    result["scaledQNullCombined"] = scaled_q_null_combined
    if (
        not math.isfinite(scaled_q_null_ks_binary32)
        or scaled_q_null_combined > null_tolerance
    ):
        result.update(
            status=STATUS_INVALID_CANONICAL_RAY,
            qCovKS=q_ks_binary32,
            scaledQNull=scaled_q_null_combined,
        )
        return result
    sine = math.sin(theta)
    cosine = math.cos(theta)
    beta = [
        sine * beta_r_cyl + cosine * beta_z_cyl,
        cosine * beta_r_cyl - sine * beta_z_cyl,
        beta_phi_cyl,
    ]
    beta2 = dot(beta, beta)
    if not math.isfinite(beta2) or beta2 < 0.0 or beta2 >= 1.0:
        result.update(status=STATUS_INVALID_VELOCITY, beta2=beta2, qCovKS=q_ks)
        return result
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    u_ks = [
        gamma
        * (
            geometry["normal"][component]
            + beta[0] * geometry["axes"][0][component]
            + beta[1] * geometry["axes"][1][component]
            + beta[2] * geometry["axes"][2][component]
        )
        for component in range(4)
    ]
    u_residual = abs(metric_dot(geometry["cov"], u_ks, u_ks) + 1.0)
    normal_residual = abs(
        metric_dot(geometry["cov"], geometry["normal"], geometry["normal"])
        + 1.0
    )
    normal_spatial = max(
        abs(metric_dot(geometry["cov"], geometry["normal"], axis))
        for axis in geometry["axes"]
    )
    frame_residual = max(
        abs(
            metric_dot(geometry["cov"], left, right)
            - (1.0 if i == j else 0.0)
        )
        for i, left in enumerate(geometry["axes"])
        for j, right in enumerate(geometry["axes"])
    )
    if (
        not u_ks[0] > 0.0
        or max(u_residual, normal_residual, normal_spatial, frame_residual) > 2.0e-5
    ):
        result["status"] = STATUS_INVALID_FLUID_FRAME
        return result
    q_fluid = dot(q_ks, u_ks)
    g_factor = q_obs / q_fluid
    nu_emit = nu_obs * q_fluid / q_obs
    if not (
        q_fluid > 0.0
        and g_factor > 0.0
        and nu_obs > 0.0
        and nu_emit > 0.0
        and all(math.isfinite(value) for value in (q_fluid, g_factor, nu_emit))
    ):
        result["status"] = STATUS_INVALID_FREQUENCY
        return result
    if not (
        affine_m > 0.0
        and 1.0 <= slab_count_float <= 4.0
        and slab_count_float == math.floor(slab_count_float)
        and far_i >= 0.0
        and math.isfinite(far_i)
    ):
        result.update(status=STATUS_INVALID_COEFFICIENTS, declared=0)
        return result
    slab_count = int(slab_count_float)
    foreground = 0.0
    transmission_before = 1.0
    legacy = 0.0
    total_tau = 0.0
    total_fraction = 0.0
    total_l_com = 0.0
    segment_emission = [0.0] * 4
    segment_tau = [0.0] * 4
    segment_transmission = [0.0] * 4
    g3 = g_factor**3
    for index in range(slab_count):
        emissivity, alpha, fraction, reserved = input_row["slabs"][index]
        if not (
            all(math.isfinite(value) for value in (emissivity, alpha, fraction, reserved))
            and emissivity >= 0.0
            and alpha >= 0.0
            and fraction > 0.0
            and reserved == 0.0
        ):
            result.update(
                status=STATUS_INVALID_COEFFICIENTS,
                processed=index,
                declared=slab_count,
            )
            return result
        d_affine = affine_m * fraction
        d_l_com = q_fluid * d_affine
        d_tau = alpha * d_l_com
        # The Metal contract is explicitly fail-closed when a positive packed
        # interval or optical-depth contribution underflows in binary32.  The
        # physical oracle remains binary64; these quantized values reproduce
        # only that representability admission test.
        d_affine_binary32 = f32(f32(affine_m) * f32(fraction))
        d_l_com_binary32 = f32(f32(q_fluid) * d_affine_binary32)
        d_tau_binary32 = f32(f32(alpha) * d_l_com_binary32)
        if (
            not d_affine_binary32 > 0.0
            or not d_l_com_binary32 > 0.0
            or (alpha > 0.0 and not d_tau_binary32 > 0.0)
        ):
            result.update(
                status=STATUS_NONFINITE_OUTPUT,
                processed=index,
                declared=slab_count,
            )
            return result
        one_minus_t = -math.expm1(-d_tau) if d_tau < 745.0 else 1.0
        phi1 = one_minus_t / d_tau if d_tau > 0.0 else 1.0
        emitted_direct = emissivity * d_l_com * phi1
        emitted_source = (
            (emissivity / alpha) * one_minus_t if alpha > 0.0 else math.inf
        )
        emitted_comoving = (
            emitted_source
            if d_tau >= 1.0e-3 and math.isfinite(emitted_source)
            else emitted_direct
        )
        if not math.isfinite(emitted_comoving) and math.isfinite(emitted_source):
            emitted_comoving = emitted_source
        emitted = g3 * emitted_comoving
        segment_t = math.exp(-d_tau) if d_tau < 80.0 else 0.0
        if not (
            d_l_com >= 0.0
            and d_tau >= 0.0
            and emitted >= 0.0
            and all(math.isfinite(value) for value in (d_l_com, d_tau, emitted, segment_t))
        ):
            result.update(
                status=STATUS_NONFINITE_OUTPUT,
                processed=index,
                declared=slab_count,
            )
            return result
        segment_emission[index] = emitted
        segment_tau[index] = d_tau
        segment_transmission[index] = segment_t
        foreground += transmission_before * emitted
        transmission_before *= segment_t
        legacy = legacy * segment_t + emitted
        total_tau += d_tau
        total_fraction += fraction
        total_l_com += d_l_com
    if not math.isfinite(total_fraction) or abs(total_fraction - 1.0) > 2.0e-5:
        result.update(
            status=STATUS_INVALID_COEFFICIENTS,
            processed=slab_count,
            declared=slab_count,
        )
        return result
    total_l_obs = q_obs * affine_m * total_fraction
    delta_lambda_cm_per_hz = 100.0 * total_l_obs / nu_obs
    far_i_observer = g3 * far_i
    result.update(
        valid=True,
        status=STATUS_VALID,
        processed=slab_count,
        declared=slab_count,
        qCovKS=q_ks,
        uConKS=u_ks,
        frequency=[q_obs, q_fluid, g_factor, nu_emit],
        invariants=[u_residual, scaled_q_null_combined, beta2, total_fraction],
        path=[total_l_obs, total_l_com, total_tau, delta_lambda_cm_per_hz],
        transfer=[
            foreground,
            transmission_before,
            foreground + transmission_before * far_i_observer,
            legacy,
        ],
        segmentEmission=segment_emission,
        segmentTau=segment_tau,
        segmentTransmission=segment_transmission,
        metric=[
            geometry["lapse"],
            geometry["sigma"],
            geometry["delta"],
            geometry["f"],
        ],
        frame=[
            frame_residual,
            normal_residual,
            normal_spatial,
            q_fluid / q_obs,
        ],
        independentQKSNull=quadratic(geometry["inv"], q_ks),
        independentUKSNorm=metric_dot(geometry["cov"], u_ks, u_ks),
    )
    return result


def source_manifest() -> dict[str, Any]:
    paths = [INTEGRAL, *sorted(path for path in METAL_ROOT.rglob("*") if path.is_file())]
    rows = [
        {"path": str(path.relative_to(ROOT)), "sha256": sha256_file(path), "bytes": path.stat().st_size}
        for path in paths
    ]
    return {"files": rows, "aggregateSha256": canonical_sha256(rows)}


def snapshot_sources(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    before = source_manifest()
    snapshot = out_dir / "source_snapshot/Blackhole"
    snapshot.mkdir(parents=True, exist_ok=True)
    shutil.copy2(INTEGRAL, snapshot / "integral.metal")
    shutil.copytree(METAL_ROOT, snapshot / "Metal")
    snapshot_rows = [
        {
            "path": str(path.relative_to(out_dir / "source_snapshot")),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(snapshot.rglob("*"))
        if path.is_file()
    ]
    snapshot_manifest = {
        "repository": before,
        "snapshotFiles": snapshot_rows,
        "snapshotAggregateSha256": canonical_sha256(snapshot_rows),
        "integralSha256": sha256_file(snapshot / "integral.metal"),
        "volumeRTSha256": sha256_file(snapshot / "Metal/volume_rt.metal"),
    }
    repository_by_path = {
        row["path"]: (row["sha256"], row["bytes"])
        for row in before["files"]
    }
    snapshot_by_path = {
        row["path"]: (row["sha256"], row["bytes"])
        for row in snapshot_rows
    }
    snapshot_manifest["contentMatchesRepositoryAtSnapshot"] = (
        snapshot_by_path == repository_by_path
    )
    return snapshot, snapshot_manifest


def compile_metallib(
    snapshot: Path,
    out_dir: Path,
    label: str,
    mutation_macro: str | None = None,
) -> dict[str, Any]:
    build = out_dir / "metal_build"
    build.mkdir(parents=True, exist_ok=True)
    air = build / f"{label}.air"
    metallib = build / f"{label}.metallib"
    command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metal",
        "-std=metal3.1",
        "-fno-fast-math",
        "-ffp-contract=off",
        "-DBH_ENABLE_RT_COVARIANT_TRANSFER_PROBE=1",
    ]
    if mutation_macro:
        command.append(f"-D{mutation_macro}=1")
    command.extend(
        ["-I", str(snapshot), "-c", str(snapshot / "integral.metal"), "-o", str(air)]
    )
    compiled = run(command, cwd=out_dir, log=build / f"{label}_metal.log")
    link_command = [
        "xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(metallib)
    ]
    linked = run(
        link_command, cwd=out_dir, log=build / f"{label}_metallib.log"
    )
    return {
        "label": label,
        "mutationMacro": mutation_macro,
        "safePrecise": True,
        "compileCommand": command,
        "compileReturnCode": compiled.returncode,
        "linkCommand": link_command,
        "linkReturnCode": linked.returncode,
        "air": str(air),
        "airSha256": sha256_file(air),
        "metallib": str(metallib),
        "metallibSha256": sha256_file(metallib),
    }


def build_runner(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    source = out_dir / "rt_covariant_probe_runner.swift"
    binary = out_dir / "rt_covariant_probe_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    sdk_command = ["xcrun", "--sdk", "macosx", "--show-sdk-path"]
    sdk_result = run(
        sdk_command, cwd=out_dir, log=out_dir / "swift_sdk.log"
    )
    sdk = sdk_result.stdout.strip()
    command = [
        "xcrun",
        "swiftc",
        "-O",
        "-sdk",
        sdk,
        "-framework",
        "Foundation",
        "-framework",
        "Metal",
        str(source),
        "-o",
        str(binary),
    ]
    compiled = run(command, cwd=out_dir, log=out_dir / "swift_compile.log")
    return binary, {
        "source": str(source),
        "sourceSha256": sha256_file(source),
        "binary": str(binary),
        "binarySha256": sha256_file(binary),
        "sdk": sdk,
        "command": command,
        "returnCode": compiled.returncode,
    }


def dispatch(
    runner: Path,
    metallib: Path,
    input_path: Path,
    output_path: Path,
    row_count: int,
    label: str,
    out_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    command = [
        str(runner), str(metallib), str(input_path), str(output_path), str(row_count)
    ]
    completed = run(
        command, cwd=out_dir, log=out_dir / f"dispatch_{label}.log"
    )
    raw = output_path.read_bytes()
    if len(raw) != row_count * OUTPUT_SIZE:
        raise ValidationError(
            f"{label}: output bytes {len(raw)} != {row_count * OUTPUT_SIZE}"
        )
    rows = [decode_output(raw, index * OUTPUT_SIZE) for index in range(row_count)]
    try:
        runtime = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise ValidationError(f"{label}: runner returned invalid JSON") from error
    return rows, {
        "command": command,
        "returnCode": completed.returncode,
        "runtime": runtime,
        "output": str(output_path),
        "outputSha256": sha256_file(output_path),
        "outputBytes": len(raw),
    }


def run_reference_preflight(out_dir: Path) -> dict[str, Any]:
    reference_out = out_dir / "fresh_covariant_reference"
    command = [
        sys.executable,
        str(REFERENCE_VALIDATOR),
        "--out-dir",
        str(reference_out),
        "--quiet",
    ]
    completed = run(
        command, cwd=ROOT, log=out_dir / "reference_preflight.log", check=False
    )
    if completed.returncode != 0:
        raise ValidationError("fresh RT-COV-REF-1 preflight failed")
    metrics_path = reference_out / "covariant_transfer_reference_metrics.json"
    manifest_path = reference_out / "covariant_transfer_reference_manifest.json"
    report_path = reference_out / "RT_COV_REF_1_REPORT.md"
    for path in (metrics_path, manifest_path, report_path):
        if not path.is_file():
            raise ValidationError(f"reference preflight artifact is absent: {path}")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    external = manifest.get("externalIpole", {})
    checks = {
        "freshProcessPassed": metrics.get("passed") is True,
        "externalIpoleFunctionExecuted": metrics.get("externalIpoleScalarStep", {}).get(
            "externalIpoleCodeExecuted"
        )
        is True,
        "pinnedCommit": external.get("commit") == IPOLE_COMMIT,
        "pinnedArchiveSha256": external.get("archiveSha256") == IPOLE_ARCHIVE_SHA256,
        "pinnedFunctionSha256": external.get("compiledFunctionSha256")
        == IPOLE_FUNCTION_SHA256,
        "metricsBoundByManifest": manifest.get("metricsSha256")
        == sha256_file(metrics_path),
        "reportBoundByManifest": manifest.get("reportSha256")
        == sha256_file(report_path),
        "validatorBoundByManifest": manifest.get("project", {}).get("validatorSha256")
        == sha256_file(REFERENCE_VALIDATOR),
        "scopeDoesNotClaimProduction": manifest.get("scopeClaims", {}).get(
            "productionRendererExecuted"
        )
        is False,
    }
    if not all(checks.values()):
        raise ValidationError(f"reference provenance binding failed: {checks}")
    return {
        "passed": True,
        "checks": checks,
        "command": command,
        "referenceValidator": str(REFERENCE_VALIDATOR),
        "referenceValidatorSha256": sha256_file(REFERENCE_VALIDATOR),
        "metrics": str(metrics_path),
        "metricsSha256": sha256_file(metrics_path),
        "manifest": str(manifest_path),
        "manifestSha256": sha256_file(manifest_path),
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "ipole": {
            "commit": external["commit"],
            "archiveSha256": external["archiveSha256"],
            "compiledFunctionSha256": external["compiledFunctionSha256"],
            "harnessSourceSha256": external["harnessSourceSha256"],
            "binarySha256": external["binarySha256"],
        },
    }


def numeric_close(actual: float, expected: float) -> tuple[bool, float, float]:
    absolute = abs(actual - expected)
    scale = max(1.0, abs(expected))
    normalized = absolute / scale
    return normalized <= 2.5e-4, absolute, normalized


def compare_normal(
    fixtures: Sequence[Fixture],
    input_rows: Sequence[Mapping[str, Any]],
    expected: Sequence[Mapping[str, Any]],
    actual: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    vector_names = [
        "qCovKS",
        "uConKS",
        "frequency",
        "invariants",
        "path",
        "transfer",
        "segmentEmission",
        "segmentTau",
        "segmentTransmission",
        "metric",
        "frame",
    ]
    rows: list[dict[str, Any]] = []
    max_normalized = 0.0
    max_absolute = 0.0
    independent_u_residual = 0.0
    independent_q_residual = 0.0
    out_of_scope_u_residual = 0.0
    out_of_scope_q_residual = 0.0
    all_passed = True
    for fixture, input_row, reference, observed in zip(
        fixtures, input_rows, expected, actual
    ):
        header_ok = (
            observed["header"][0] == OUTPUT_VERSION
            and observed["header"][1] == OUTPUT_SIZE
            and observed["header"][2] == input_row["header"][2]
        )
        status_ok = observed["status"][0] == fixture.expected_status
        valid_ok = bool(observed["header"][3]) == (
            fixture.expected_status == STATUS_VALID
        )
        finite = all(
            math.isfinite(value)
            for name in vector_names
            for value in observed[name]
        )
        row_max_normalized = 0.0
        row_max_absolute = 0.0
        numeric_ok = True
        scope_admitted = "out-of-scope-conditioning-witness" not in fixture.tags
        q_residual = None
        u_residual = None
        if fixture.expected_status == STATUS_VALID:
            if reference.get("status") != STATUS_VALID:
                raise ValidationError(
                    f"independent reference rejected valid fixture {fixture.name}: {reference}"
                )
            for name in vector_names:
                for observed_value, expected_value in zip(observed[name], reference[name]):
                    close, absolute, normalized = numeric_close(
                        observed_value, expected_value
                    )
                    numeric_ok = numeric_ok and close
                    row_max_absolute = max(row_max_absolute, absolute)
                    row_max_normalized = max(row_max_normalized, normalized)
            r, theta, spin, _ = input_row["geometry"]
            geometry = ks_geometry(r, theta, spin)
            u_residual = abs(
                metric_dot(geometry["cov"], observed["uConKS"], observed["uConKS"])
                + 1.0
            )
            q_norm = quadratic(geometry["inv"], observed["qCovKS"])
            q_scale = quadratic_term_scale(geometry["inv"], observed["qCovKS"])
            q_residual = abs(q_norm) / q_scale
            if scope_admitted:
                independent_u_residual = max(independent_u_residual, u_residual)
                independent_q_residual = max(independent_q_residual, q_residual)
            else:
                out_of_scope_u_residual = max(out_of_scope_u_residual, u_residual)
                out_of_scope_q_residual = max(out_of_scope_q_residual, q_residual)
            numeric_ok = numeric_ok and u_residual <= 3.0e-5
            numeric_ok = numeric_ok and q_residual <= 3.0e-4
        else:
            numeric_ok = reference.get("status") == fixture.expected_status
            if not scope_admitted:
                q_residual = max(
                    abs(float(observed["invariants"][1])),
                    abs(float(reference.get("scaledQNullCombined", 0.0))),
                )
                out_of_scope_q_residual = max(
                    out_of_scope_q_residual, q_residual
                )
        passed = (
            header_ok
            and status_ok
            and valid_ok
            and finite
            and (numeric_ok if scope_admitted else True)
        )
        all_passed = all_passed and passed
        if scope_admitted:
            max_absolute = max(max_absolute, row_max_absolute)
            max_normalized = max(max_normalized, row_max_normalized)
        rows.append(
            {
                "name": fixture.name,
                "tags": list(fixture.tags),
                "scopeAdmitted": scope_admitted,
                "scopeExclusionReason": (
                    None
                    if scope_admitted
                    else "Delta/M^2 below the validation grid's 0.02 conditioning floor"
                ),
                "expectedStatus": fixture.expected_status,
                "actualStatus": observed["status"][0],
                "headerValid": bool(observed["header"][3]),
                "headerPassed": header_ok,
                "statusPassed": status_ok,
                "failClosedValidityPassed": valid_ok,
                "finite": finite,
                "numericPassed": numeric_ok,
                "passed": passed,
                "maxAbsoluteError": row_max_absolute,
                "maxScaleNormalizedError": row_max_normalized,
                "independentUNormResidual": u_residual,
                "independentScaledQNull": q_residual,
                "input": input_row,
                "reference": reference,
                "metal": observed,
            }
        )
    return {
        "passed": all_passed,
        "rows": rows,
        "maxAbsoluteError": max_absolute,
        "maxScaleNormalizedError": max_normalized,
        "maxIndependentUNormResidual": independent_u_residual,
        "maxIndependentScaledQNull": independent_q_residual,
        "outOfScopeStressMaxIndependentUNormResidual": out_of_scope_u_residual,
        "outOfScopeStressMaxIndependentScaledQNull": out_of_scope_q_residual,
        "outOfScopeStressRows": [
            row["name"] for row in rows if not row["scopeAdmitted"]
        ],
        "conditioningAdmission": "Delta/M^2 >= 0.02 for the claimed validation grid",
        "relativeOrScaledTolerance": 2.5e-4,
    }


def named_index(fixtures: Sequence[Fixture], name: str) -> int:
    return next(index for index, fixture in enumerate(fixtures) if fixture.name == name)


def semantic_checks(
    fixtures: Sequence[Fixture],
    references: Sequence[Mapping[str, Any]],
    actual: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    index = {fixture.name: row for row, fixture in enumerate(fixtures)}
    vacuum = actual[index["a0_asymptotic_minkowski_vacuum_boundary"]]
    pure = actual[index["a0_asymptotic_minkowski_pure_emission"]]
    sr = actual[index["special_relativistic_radial_doppler"]]
    sr_boundary = actual[index["sr_doppler_vacuum_comoving_far_boundary"]]
    high = actual[index["high_optical_depth"]]
    high_j = actual[index["high_tau_high_j_source_ratio_avoids_float_overflow"]]
    noncomm = actual[index["noncommutative_near_then_far_slabs"]]
    affine_base = actual[index["affine_rescale_base"]]
    affine_scaled = actual[index["affine_rescale_q7_lambda_over7"]]
    negative_qt = fixtures[index["kerr_ergoregion_negative_q_t"]]
    positive_qt = fixtures[index["kerr_ergoregion_positive_q_t"]]
    negative_spin_qt = fixtures[index["negative_spin_ergoregion_negative_q_t"]]
    zero_qt = fixtures[index["kerr_ergoregion_exact_zero_q_t"]]
    near_extreme = fixtures[index["near_extremal_horizon_conditioning"]]
    near_extreme_actual = actual[index["near_extremal_horizon_conditioning"]]
    near_extreme_delta = (
        near_extreme.r * near_extreme.r
        - 2.0 * near_extreme.r
        + near_extreme.spin * near_extreme.spin
    )
    semigroup_one = actual[index["constant_segment_semigroup_n1"]]
    semigroup_four = actual[index["constant_segment_semigroup_n4"]]

    invariant_components = {
        "g": 2,
        "nuEmit": 3,
    }
    affine_deltas = {
        key: abs(
            affine_base["frequency"][component]
            - affine_scaled["frequency"][component]
        )
        for key, component in invariant_components.items()
    }
    affine_deltas.update(
        {
            f"path{component}": abs(
                affine_base["path"][component] - affine_scaled["path"][component]
            )
            for component in range(4)
        }
    )
    affine_deltas.update(
        {
            f"transfer{component}": abs(
                affine_base["transfer"][component]
                - affine_scaled["transfer"][component]
            )
            for component in range(3)
        }
    )
    affine_scaled_deltas = {
        "g": affine_deltas["g"] / max(abs(affine_base["frequency"][2]), 1.0e-30),
        "nuEmit": affine_deltas["nuEmit"]
        / max(abs(affine_base["frequency"][3]), 1.0e-30),
    }
    for component in range(4):
        affine_scaled_deltas[f"path{component}"] = affine_deltas[f"path{component}"] \
            / max(abs(affine_base["path"][component]), 1.0e-30)
    for component in range(3):
        affine_scaled_deltas[f"transfer{component}"] = affine_deltas[f"transfer{component}"] \
            / max(abs(affine_base["transfer"][component]), 1.0)
    semigroup_deltas = {
        f"transfer{component}": abs(
            semigroup_one["transfer"][component]
            - semigroup_four["transfer"][component]
        )
        for component in range(3)
    }
    semigroup_deltas["tau"] = abs(
        semigroup_one["path"][2] - semigroup_four["path"][2]
    )
    all_future_directed = all(
        row["uConKS"][0] > 0.0
        for fixture, row in zip(fixtures, actual)
        if fixture.expected_status == STATUS_VALID
    )
    refinement_names = [
        "smooth_midpoint_n1",
        "smooth_midpoint_n2",
        "smooth_midpoint_n4",
    ]
    total_l = 2.0
    exact_tau = total_l * (0.2 + 0.05 + 1.0 / 3.0)
    exact_intensity = 1.7 * (1.0 - math.exp(-exact_tau)) + 0.2 * math.exp(-exact_tau)
    refinement_rows = []
    errors = []
    for count, name in zip((1, 2, 4), refinement_names):
        value = actual[index[name]]["transfer"][2]
        error = abs(value - exact_intensity)
        errors.append(error)
        refinement_rows.append(
            {
                "segments": count,
                "metalIntensity": value,
                "exactIntensity": exact_intensity,
                "absoluteError": error,
            }
        )
    orders = [math.log2(errors[i] / errors[i + 1]) for i in range(2)]
    checks = {
        "vacuumPreservesBoundary": abs(vacuum["transfer"][2] - 0.25) <= 2.0e-5,
        "alphaZeroPureEmission": abs(
            pure["transfer"][2]
            - references[index["a0_asymptotic_minkowski_pure_emission"]]["transfer"][2]
        )
        <= 2.0e-5,
        "srDopplerQFluidIsTwo": abs(sr["frequency"][1] - 2.0) <= 3.0e-4,
        "srDopplerGIsHalf": abs(sr["frequency"][2] - 0.5) <= 1.0e-4,
        "srComovingBoundaryTransformsByG3": abs(
            sr_boundary["transfer"][2] - 0.8 * 0.5**3
        )
        <= 3.0e-5,
        "affineReadbackHasCmPerHzUnits": abs(
            sr["path"][3] - 100.0 * sr["path"][0] / 2.30e11
        )
        <= 1.0e-14,
        "highTauSaturates": high["transfer"][1] == 0.0
        and abs(high["transfer"][2] - 2.3) <= 5.0e-4,
        "highTauHighJUsesFiniteSourceRatio": high_j["header"][3] == 1
        and math.isfinite(high_j["transfer"][2])
        and abs(high_j["transfer"][2] - 1.0e20) / 1.0e20 <= 3.0e-4,
        "frontToBackNoncommutative": abs(
            noncomm["transfer"][0] - noncomm["transfer"][3]
        )
        >= 1.0,
        "affineRescalingInvariant": max(affine_scaled_deltas.values()) <= 3.0e-6,
        "constantSegmentSemigroup": max(semigroup_deltas.values()) <= 3.0e-5,
        "positiveSpinErgoregionHasBothQtSigns": negative_qt.q_bl[0] < 0.0
        and positive_qt.q_bl[0] > 0.0,
        "ergoregionExactZeroQt": zero_qt.q_bl[0] == 0.0,
        "negativeSpinPreservedWithNegativeQt": negative_spin_qt.spin < 0.0
        and negative_spin_qt.q_bl[0] < 0.0,
        "allValidFluidsFutureDirected": all_future_directed,
        "conditioningScopeBoundaryExplicit": near_extreme_delta < 0.02
        and "out-of-scope-conditioning-witness" in near_extreme.tags,
        "nearHorizonCoordinateNullLossRejected": (
            near_extreme_actual["status"][0] == STATUS_INVALID_CANONICAL_RAY
            and near_extreme_actual["header"][3] == 0
        ),
        "midpointRefinementMonotone": errors[2] < errors[1] < errors[0],
        "midpointRefinementSecondOrder": all(1.8 <= order <= 2.2 for order in orders),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "affineRescaleAbsoluteDeltas": affine_deltas,
        "affineRescaleScaleNormalizedDeltas": affine_scaled_deltas,
        "constantSegmentSemigroupAbsoluteDeltas": semigroup_deltas,
        "outOfScopeNearExtremalDeltaOverM2": near_extreme_delta,
        "refinement": {
            "rows": refinement_rows,
            "observedOrders": orders,
            "exactOpticalDepth": exact_tau,
        },
        "noncommutativeForegroundMinusLegacy": (
            noncomm["transfer"][0] - noncomm["transfer"][3]
        ),
        "signedQt": {
            negative_qt.name: negative_qt.q_bl[0],
            positive_qt.name: positive_qt.q_bl[0],
            negative_spin_qt.name: negative_spin_qt.q_bl[0],
        },
    }


def mutation_detection(
    label: str,
    fixtures: Sequence[Fixture],
    references: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if label == "reverse_order":
        row_index = named_index(fixtures, "noncommutative_near_then_far_slabs")
        actual = rows[row_index]["transfer"][0]
        expected = references[row_index]["transfer"][0]
        legacy = rows[row_index]["transfer"][3]
        detected = abs(actual - expected) >= 1.0 and abs(actual - legacy) <= 3.0e-4
        witness = {
            "fixture": fixtures[row_index].name,
            "mutatedForeground": actual,
            "referenceForeground": expected,
            "legacyNearToFar": legacy,
        }
    elif label == "euclidean_path":
        row_index = named_index(fixtures, "special_relativistic_radial_doppler")
        actual = rows[row_index]["path"][1]
        expected = references[row_index]["path"][1]
        detected = abs(actual - expected) >= 0.5
        witness = {
            "fixture": fixtures[row_index].name,
            "mutatedComovingPathM": actual,
            "referenceComovingPathM": expected,
        }
    elif label == "g_one":
        row_index = named_index(fixtures, "special_relativistic_radial_doppler")
        actual = rows[row_index]["frequency"][2]
        expected = references[row_index]["frequency"][2]
        detected = abs(actual - expected) >= 0.25
        witness = {
            "fixture": fixtures[row_index].name,
            "mutatedG": actual,
            "referenceG": expected,
        }
    elif label == "clamp_beta":
        row_index = named_index(fixtures, "invalid_superluminal_beta")
        actual_status = rows[row_index]["status"][0]
        expected_status = fixtures[row_index].expected_status
        detected = actual_status != expected_status
        witness = {
            "fixture": fixtures[row_index].name,
            "mutatedStatus": actual_status,
            "referenceStatus": expected_status,
            "mutatedHeaderValid": bool(rows[row_index]["header"][3]),
        }
    else:
        raise ValidationError(f"unknown mutation label: {label}")
    return {"detected": detected, "witness": witness}


def tool_identity(out_dir: Path) -> dict[str, Any]:
    commands = {
        "metal": ["xcrun", "-sdk", "macosx", "metal", "--version"],
        "metallib": ["xcrun", "-sdk", "macosx", "metallib", "--version"],
        "swiftc": ["xcrun", "swiftc", "--version"],
    }
    values: dict[str, Any] = {}
    for name, command in commands.items():
        completed = run(
            command, cwd=out_dir, log=out_dir / f"tool_{name}.log"
        )
        values[name] = {
            "command": command,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }
    return values


def write_markdown(path: Path, report: Mapping[str, Any]) -> None:
    comparison = report["normalMetalVsBinary64"]
    semantic = report["semanticChecks"]
    path.write_text(
        "\n".join(
            [
                "# RT-COV-1a Metal probe",
                "",
                f"Result: **{report['status']}**",
                "",
                "The validation-only kernel was compiled from the complete current integral.metal",
                "translation unit with safe/precise flags and dispatched on Metal. No production",
                "render dispatch or scientific promotion was enabled.",
                "",
                f"- binary64 comparison max scaled error: `{comparison['maxScaleNormalizedError']:.6e}`",
                f"- independent max |u.u+1|: `{comparison['maxIndependentUNormResidual']:.6e}`",
                f"- independent max scaled |q.q|: `{comparison['maxIndependentScaledQNull']:.6e}`",
                f"- refinement orders N=1/2/4: `{semantic['refinement']['observedOrders']}`",
                f"- all four compile/runtime mutants detected: `{report['checks']['allMutantsDetected']}`",
                f"- pinned IPOLE preflight bound: `{report['checks']['pinnedIpoleReferenceBound']}`",
                "",
                "Scope: conditioned exterior, fixed diagnostic coefficient field, scalar",
                "unpolarized covariant segment (N=1,2,4 within the four-slab ABI).",
                "Excluded: production rendering, calibrated GRMHD emissivity, polarization/Faraday,",
                "absolute flux, an image benchmark, and scientific promotion.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.expanduser().resolve()
    tmp_root = Path("/private/tmp").resolve()
    if not out_dir.is_relative_to(tmp_root):
        raise ValidationError("--out-dir must remain under /private/tmp")
    if out_dir.exists() and not args.keep_build:
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if INPUT.size != INPUT_SIZE or OUTPUT.size != OUTPUT_SIZE:
        raise ValidationError(
            f"host ABI mismatch: input={INPUT.size}, output={OUTPUT.size}"
        )
    for required in (INTEGRAL, METAL_ROOT, REFERENCE_VALIDATOR):
        if not required.exists():
            raise ValidationError(f"required current source is absent: {required}")

    reference_preflight = run_reference_preflight(out_dir)
    snapshot, snapshot_manifest = snapshot_sources(out_dir)
    fixtures = build_fixtures()
    input_bytes = b"".join(
        pack_fixture(index, fixture) for index, fixture in enumerate(fixtures)
    )
    input_path = out_dir / "rt_covariant_probe_inputs.bin"
    input_path.write_bytes(input_bytes)
    input_rows = [
        decode_input(input_bytes, index * INPUT_SIZE)
        for index in range(len(fixtures))
    ]
    references = [independent_reference(row) for row in input_rows]
    fixture_manifest = [
        {
            "row": index,
            "name": fixture.name,
            "tags": list(fixture.tags),
            "expectedStatus": fixture.expected_status,
        }
        for index, fixture in enumerate(fixtures)
    ]
    fixture_path = out_dir / "rt_covariant_probe_fixture_manifest.json"
    fixture_path.write_text(
        json.dumps(fixture_manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    runner, runner_provenance = build_runner(out_dir)
    normal_build = compile_metallib(snapshot, out_dir, "normal")
    normal_output_path = out_dir / "rt_covariant_probe_normal.bin"
    normal_rows, normal_dispatch = dispatch(
        runner,
        Path(normal_build["metallib"]),
        input_path,
        normal_output_path,
        len(fixtures),
        "normal",
        out_dir,
    )
    normal_comparison = compare_normal(
        fixtures, input_rows, references, normal_rows
    )
    semantic = semantic_checks(fixtures, references, normal_rows)

    mutation_reports: dict[str, Any] = {}
    mutation_builds: dict[str, Any] = {}
    for label, macro in MUTATIONS.items():
        build = compile_metallib(snapshot, out_dir, label, macro)
        output_path = out_dir / f"rt_covariant_probe_{label}.bin"
        rows, dispatch_evidence = dispatch(
            runner,
            Path(build["metallib"]),
            input_path,
            output_path,
            len(fixtures),
            label,
            out_dir,
        )
        detection = mutation_detection(label, fixtures, references, rows)
        detection["runtimeExecuted"] = dispatch_evidence["returnCode"] == 0
        detection["compileAndLinkSucceeded"] = (
            build["compileReturnCode"] == 0 and build["linkReturnCode"] == 0
        )
        detection["metallibDistinctFromNormal"] = (
            build["metallibSha256"] != normal_build["metallibSha256"]
        )
        detection["dispatch"] = dispatch_evidence
        mutation_reports[label] = detection
        mutation_builds[label] = build

    source_after = source_manifest()
    source_stable = (
        source_after["aggregateSha256"]
        == snapshot_manifest["repository"]["aggregateSha256"]
    )
    all_mutants = all(
        value["detected"]
        and value["runtimeExecuted"]
        and value["compileAndLinkSucceeded"]
        and value["metallibDistinctFromNormal"]
        for value in mutation_reports.values()
    )
    fail_closed_names = [
        "invalid_superluminal_beta",
        "invalid_non_null_q",
        "invalid_negative_emissivity",
        "invalid_negative_absorptivity",
        "invalid_future_directed_q_qfluid_nonpositive",
        "invalid_zero_active_slab_fraction",
        "invalid_slab_fraction_sum_mismatch",
        "invalid_excessive_null_tolerance",
        "invalid_inflated_qobs_cannot_hide_non_null_q",
        "invalid_huge_slab_count_float",
        "invalid_negative_slab_count_float",
        "invalid_affine_substep_underflow",
        "near_extremal_horizon_conditioning",
        "invalid_zero_qobs",
        "invalid_negative_qobs",
        "invalid_zero_affine_interval",
        "invalid_negative_affine_interval",
        "invalid_zero_observer_frequency",
    ]
    row_by_name = {row["name"]: row for row in normal_comparison["rows"]}
    checks = {
        "inputABI144Bytes": INPUT.size == INPUT_SIZE,
        "outputABI208Bytes": OUTPUT.size == OUTPUT_SIZE,
        "fullCurrentIntegralMetalCompiled": normal_build["compileReturnCode"] == 0,
        "safePreciseFlags": "-fno-fast-math" in normal_build["compileCommand"]
        and "-ffp-contract=off" in normal_build["compileCommand"],
        "actualMetalDispatchCompleted": normal_dispatch["returnCode"] == 0,
        "binary64OracleMatched": normal_comparison["passed"],
        "semanticFixtureMatrixPassed": semantic["passed"],
        "allInvalidInputsFailClosed": all(row_by_name[name]["passed"] for name in fail_closed_names),
        "allMutantsDetected": all_mutants,
        "pinnedIpoleReferenceBound": reference_preflight["passed"],
        "compiledSnapshotMatchesRepository": snapshot_manifest[
            "contentMatchesRepositoryAtSnapshot"
        ],
        "sourceSnapshotStableThroughRun": source_stable,
        "productionRenderActivatedIsFalse": True,
        "scientificPromotionIsFalse": True,
    }
    passed = all(checks.values())
    status = "PASS-SCOPED-RT-COV-1A-METAL" if passed else "FAIL-RT-COV-1A-METAL"

    tools = tool_identity(out_dir)
    tracked_diff = subprocess.run(
        [
            "git",
            "diff",
            "--binary",
            "HEAD",
            "--",
            "Blackhole/integral.metal",
            "Blackhole/Metal",
            "scripts/validate_covariant_transfer_reference.py",
            "scripts/validate_rt_covariant_metal_probe.py",
        ],
        cwd=ROOT,
        capture_output=True,
    ).stdout
    report: dict[str, Any] = {
        "schemaVersion": "rt-covariant-metal-probe-v1",
        "status": status,
        "passed": passed,
        "productionRenderActivated": False,
        "scientificPromotion": False,
        "claim": (
            "conditioned exterior, fixed diagnostic coefficient field, "
            "scalar unpolarized covariant segment"
        ),
        "conventions": {
            "metricSignature": "-+++",
            "storedRay": "past-directed q=-k traced observer-to-source",
            "slabOrder": "observer-to-source near-to-far",
            "coefficientFrame": "single local fluid-comoving frame",
            "farBoundaryFrame": "same local fluid-comoving frame and nu_emit as slabs",
            "affineReadbackUnit": "cm Hz^-1",
            "frontToBackForm": "B += T_before E_segment; T *= exp(-delta_tau)",
        },
        "excludedClaims": [
            "production render activation",
            "calibrated GRMHD emissivity or absorptivity",
            "polarization or Faraday transport",
            "absolute flux",
            "image-level scientific validation",
            "full IPOLE executable equivalence",
            "uniform validity for arbitrarily small r-r_plus",
        ],
        "remainingRisks": [
            "RT-COV-1b must bind q.u_observer and per-segment affine increments to the production geodesic state",
            "HDF5 primitive provenance and exact normal-frame beta semantics remain a production activation gate",
            "the a=0.9999 fixture is a finite conditioning witness, not proof for every exterior radius",
            "the probe ABI supports at most four slabs, so smooth midpoint refinement is scoped to N=1,2,4",
        ],
        "kernel": KERNEL,
        "abi": {
            "inputVersion": INPUT_VERSION,
            "inputBytes": INPUT_SIZE,
            "outputVersion": OUTPUT_VERSION,
            "outputBytes": OUTPUT_SIZE,
            "rowCount": len(fixtures),
        },
        "checks": checks,
        "normalMetalVsBinary64": normal_comparison,
        "semanticChecks": semantic,
        "compileRuntimeMutations": mutation_reports,
        "freshPinnedReference": reference_preflight,
        "provenance": {
            "createdUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "command": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
            "projectRoot": str(ROOT),
            "gitCommit": git_output(["rev-parse", "HEAD"]),
            "gitBranch": git_output(["branch", "--show-current"]),
            "scopedTrackedDiffSha256": sha256_bytes(tracked_diff),
            "validator": str(Path(__file__).resolve()),
            "validatorSha256": sha256_file(Path(__file__).resolve()),
            "sourceSnapshot": snapshot_manifest,
            "sourceAfter": source_after,
            "normalBuild": normal_build,
            "mutationBuilds": mutation_builds,
            "runner": runner_provenance,
            "normalDispatch": normal_dispatch,
            "input": {
                "path": str(input_path),
                "sha256": sha256_file(input_path),
                "bytes": input_path.stat().st_size,
            },
            "fixtureManifest": {
                "path": str(fixture_path),
                "sha256": sha256_file(fixture_path),
            },
            "toolchains": tools,
            "runtime": {
                "python": sys.version,
                "platform": platform.platform(),
                "machine": platform.machine(),
            },
        },
    }
    report_path = out_dir / "rt_covariant_metal_probe_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    markdown_path = out_dir / "RT_COV_1A_METAL_REPORT.md"
    write_markdown(markdown_path, report)

    artifact_paths = [
        input_path,
        fixture_path,
        normal_output_path,
        Path(normal_build["air"]),
        Path(normal_build["metallib"]),
        Path(runner_provenance["source"]),
        Path(runner_provenance["binary"]),
        report_path,
        markdown_path,
        Path(reference_preflight["metrics"]),
        Path(reference_preflight["manifest"]),
    ]
    artifact_paths.extend(
        Path(report_value["dispatch"]["output"])
        for report_value in mutation_reports.values()
    )
    artifact_paths.extend(
        Path(build["metallib"]) for build in mutation_builds.values()
    )
    artifacts = [
        {
            "path": str(path),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in artifact_paths
    ]
    manifest = {
        "schemaVersion": "rt-covariant-metal-probe-v1-artifacts",
        "status": status,
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "artifacts": artifacts,
        "artifactSetSha256": canonical_sha256(artifacts),
        "productionRenderActivated": False,
        "scientificPromotion": False,
    }
    manifest_path = out_dir / "rt_covariant_metal_probe_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    summary = {
        "status": status,
        "passed": passed,
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "manifest": str(manifest_path),
        "manifestSha256": sha256_file(manifest_path),
        "normalMetallibSha256": normal_build["metallibSha256"],
        "inputSha256": sha256_file(input_path),
        "maxScaleNormalizedError": normal_comparison["maxScaleNormalizedError"],
        "maxIndependentUNormResidual": normal_comparison["maxIndependentUNormResidual"],
        "maxIndependentScaledQNull": normal_comparison["maxIndependentScaledQNull"],
        "mutantsDetected": {
            name: value["detected"] for name, value in mutation_reports.items()
        },
        "failedChecks": [name for name, value in checks.items() if not value],
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
