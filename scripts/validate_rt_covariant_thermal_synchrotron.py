#!/usr/bin/env python3
"""Validate the RT-COV-1b thermal-synchrotron coefficient reference.

This gate has two deliberately separate halves.

1. It cryptographically binds the same pinned IPOLE archive used by
   ``validate_covariant_transfer_reference.py``.  It extracts the exact,
   unmodified Symphony ``maxwell_juettner_dexter_I`` and ``I_I`` functions,
   compiles them in a C99 harness that contains only IPOLE's exact parameter
   struct and the three constants those functions use, and executes a frozen
   physical ``(n_e, B, Theta_e, pitch, nu_emit)`` grid without GSL.
2. It prepares independent binary64 log-emissivity, log-Planck,
   Kirchhoff-alpha, invalid-input, binary32 representation-boundary,
   wrong-``nu_emit``, and literature-domain oracles required by the RT-COV-1b
   Metal coefficient probe.  The pinned
   Dexter fit is evaluated only for ``Theta_e > 3`` and physical
   ``nu_emit/nu_c > 1``.  Other finite plasma samples are explicitly excluded
   with exact zero coefficients rather than reclassified as invalid.  The
   analytic ``n_e=0``, ``B=0``, or ``sin(theta_B)=0`` synchrotron boundary is
   a separate successful exact-zero result: the fit is not evaluated and the
   sample is not charged to either exclusion ledger.

The Metal helper/kernel ABI is a hard promotion boundary.  Until a named
kernel is present and this validator compiles and executes it, the top-level
result is PARTIAL/FAIL, even when every external IPOLE and binary64 gate passes.
No production-render or absolute-flux claim is made here.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import datetime as dt
import hashlib
import itertools
import json
import math
import os
import platform
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tarfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_VALIDATOR = ROOT / "scripts/validate_covariant_transfer_reference.py"
INTEGRAL_METAL = ROOT / "Blackhole/integral.metal"
VOLUME_RT_METAL = ROOT / "Blackhole/Metal/volume_rt.metal"
DEFAULT_OUT = Path("/private/tmp/bh_rt_covariant_thermal_synchrotron")
DEFAULT_IPOLE_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "ipole-7f7a482cf91125aeeeb9c431485bba680e8941d7.tar.gz"
)

IPOLE_URL = "https://github.com/AFD-Illinois/ipole"
IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
IPOLE_ARCHIVE_SHA256 = (
    "ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527"
)
IPOLE_MAXWELL_MEMBER_SHA256 = (
    "63325439441c8f4be1997a148777b7d7a63ac406e3c3da14f8712ef0fe5c02e6"
)
IPOLE_PARAMS_MEMBER_SHA256 = (
    "f89b656a453a3c9b889cabd8297b1b0ad8e63fd9f5490a0a416494fa6cd419bb"
)
IPOLE_CONSTANTS_MEMBER_SHA256 = (
    "c22778d2278f55509c0462b9352d83da6b4fa6bcdebd95aeda29d600fcbe11b1"
)
IPOLE_DEXTER_I_SHA256 = (
    "3173b627fc6b906118dd80956bbbe4a507805caa0aa936f91d41ad473d064695"
)
IPOLE_I_I_SHA256 = (
    "82ca70c64c544c1969581a9b1693d58d9e700db60f4dcdf2f72dd574ce14e448"
)
IPOLE_PARAMETERS_STRUCT_SHA256 = (
    "b0301ced39d14f6b85e4b309b6a1a53e7e618c81ff89cc7ddbfc2cb85ae5cbc1"
)
IPOLE_REQUIRED_MACROS_SHA256 = (
    "e4de61724f8f596020dd7d8d1d8733f5f8d5f68fcf1f69003c554eb982a04c0c"
)

MAXWELL_MEMBER_SUFFIX = "/src/symphony/maxwell_juettner_fits.c"
PARAMS_MEMBER_SUFFIX = "/src/symphony/params.h"
CONSTANTS_MEMBER_SUFFIX = "/src/constants.h"

DEXTER_SIGNATURE = "double maxwell_juettner_dexter_I(struct parameters *params)"
I_I_SIGNATURE = "double I_I(double x)"

# IPOLE's pinned Gaussian-cgs constants.  The C harness obtains these from the
# archive itself; these Python values are a separately implemented binary64
# oracle and are checked against the extracted macro text before use.
EE_CGS = 4.80320680e-10
CL_CGS = 2.99792458e10
ME_CGS = 9.1093826e-28
HPL_CGS = 6.6260693e-27

FLOAT32_MIN_NORMAL = 1.1754943508222875e-38
FLOAT32_MIN_SUBNORMAL = 1.401298464324817e-45
FLOAT32_MAX = 3.4028234663852886e38
LOG_FLOAT32_MIN_NORMAL = math.log(FLOAT32_MIN_NORMAL)
LOG_FLOAT32_MIN_SUBNORMAL = math.log(FLOAT32_MIN_SUBNORMAL)
LOG_FLOAT32_MAX = math.log(FLOAT32_MAX)

METAL_KERNEL = "rtCovariantThermalSynchrotronProbeV1"
METAL_INPUT_VERSION = 1
METAL_INPUT_SIZE = 48
METAL_OUTPUT_VERSION = 1
METAL_OUTPUT_SIZE = 32
METAL_INPUT_FLAG_VALID = 1
METAL_INPUT = struct.Struct("<4I8f")
METAL_OUTPUT = struct.Struct("<4I4f")
METAL_COEFFICIENT_REL_TOL = 5.0e-5
# The probe-only source diagnostic is a quotient of two independently rounded
# coefficients, so its first-order relative bound is the sum of their bounds.
# Production RT-COV-1b consumes j and alpha directly and never consumes this
# diagnostic quotient.
METAL_SOURCE_REL_TOL = 2.1 * METAL_COEFFICIENT_REL_TOL
METAL_STATUS_INVALID = 0
METAL_STATUS_EVALUATED = 1
METAL_STATUS_DOMAIN_EXCLUDED = 2
DEXTER_THETAE_MINIMUM_EXCLUSIVE = 3.0
DEXTER_NU_OVER_NU_CRITICAL_MINIMUM_EXCLUSIVE = 1.0

# Frozen unsafe-direct witness from the independent verifier.  These are the
# outputs of the deleted final-coefficients-only predicate for the exact
# ``subnormal-intermediate-adversarial-center`` float32 input.
UNSAFE_DIRECT_COUNTEREXAMPLE_J = 4.8482381e-31
UNSAFE_DIRECT_COUNTEREXAMPLE_ALPHA = 3.5623859e-37
UNSAFE_PLANCK_PARTIAL_COUNTEREXAMPLE_ALPHA = 1.2604932096e10

NE_GRID_CM3 = (1.0e3, 1.0e8)
B_GRID_GAUSS = (1.0, 30.0, 1.0e3)
THETAE_GRID = (0.3, 3.0, 30.0)
PITCH_GRID_RAD = (0.1, 0.7, math.pi / 2.0)
NU_GRID_HZ = (1.0e9, 2.3e11, 1.0e13)


SWIFT_METAL_RUNNER = r'''import Foundation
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
guard input.count == count * 48 else {
    die("input ABI mismatch: \(input.count) != \(count * 48)")
}
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let library = try device.makeLibrary(
    URL: URL(fileURLWithPath: CommandLine.arguments[1])
)
guard let function = library.makeFunction(
    name: "rtCovariantThermalSynchrotronProbeV1"
) else {
    die("rtCovariantThermalSynchrotronProbeV1 is absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let inputBytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: inputBytes, length: inputBytes.count, options: .storageModeShared
      ),
      let outputBuffer = device.makeBuffer(
          length: count * 32, options: .storageModeShared
      ),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), 0, count * 32)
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
try Data(bytes: outputBuffer.contents(), count: count * 32).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rows": count,
    "inputStride": 48,
    "outputStride": 32,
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
    """A hard reference, provenance, compilation, or output failure."""


@dataclass(frozen=True)
class PhysicalCase:
    name: str
    electron_density_cm3: float
    magnetic_field_gauss: float
    theta_e: float
    pitch_rad: float
    frequency_hz: float


@dataclass(frozen=True)
class MetalFixture:
    name: str
    electron_density_cm3: float
    magnetic_field_gauss: float
    theta_e: float
    sin_pitch: float
    frequency_hz: float
    expected_status: int
    tags: tuple[str, ...] = ()
    header_version: int = METAL_INPUT_VERSION
    header_size: int = METAL_INPUT_SIZE
    header_flag: int = METAL_INPUT_FLAG_VALID
    spectral_reserved: tuple[float, float, float] = (0.0, 0.0, 0.0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--ipole-archive", type=Path, default=DEFAULT_IPOLE_ARCHIVE)
    parser.add_argument("--compiler", default="")
    parser.add_argument(
        "--metal-kernel",
        default=METAL_KERNEL,
        help=(
            "Frozen RT-COV-1b coefficient probe kernel name. An empty value "
            "only inspects candidate symbols and can never pass Metal."
        ),
    )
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


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def relative_error(actual: float, expected: float) -> float:
    if actual == expected:
        return 0.0
    return abs(actual - expected) / max(abs(actual), abs(expected), 1.0e-300)


def finite_positive(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a real scalar")
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValidationError(f"{name} must be finite and strictly positive")
    return number


def validate_case(case: PhysicalCase) -> None:
    ne = float(case.electron_density_cm3)
    magnetic = float(case.magnetic_field_gauss)
    theta_e = float(case.theta_e)
    pitch = float(case.pitch_rad)
    frequency = float(case.frequency_hz)
    if not math.isfinite(ne) or ne < 0.0:
        raise ValidationError("electron density must be finite and nonnegative")
    if not math.isfinite(magnetic) or magnetic < 0.0:
        raise ValidationError("magnetic-field magnitude must be finite and nonnegative")
    finite_positive("theta_e", theta_e)
    if not math.isfinite(pitch) or pitch < 0.0 or pitch > math.pi:
        raise ValidationError("pitch must be finite and inside [0, pi]")
    finite_positive("frequency_hz", frequency)


def extract_single_member(
    archive: tarfile.TarFile, suffix: str
) -> tuple[str, bytes]:
    members = [
        member
        for member in archive.getmembers()
        if member.isfile() and member.name.endswith(suffix)
    ]
    if len(members) != 1:
        raise ValidationError(
            f"expected exactly one IPOLE member ending {suffix!r}, found {len(members)}"
        )
    handle = archive.extractfile(members[0])
    if handle is None:
        raise ValidationError(f"cannot read pinned IPOLE member {members[0].name}")
    return members[0].name, handle.read()


def extract_function_definition(source: str, signature: str) -> str:
    """Extract a definition, deliberately skipping an earlier prototype."""

    starts = [match.start() for match in re.finditer(re.escape(signature), source)]
    definition_start = -1
    for start in starts:
        tail = source[start + len(signature) :]
        if tail.lstrip().startswith("{"):
            definition_start = start
            break
    if definition_start < 0:
        raise ValidationError(f"IPOLE function definition not found: {signature}")
    brace = source.find("{", definition_start + len(signature))
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[definition_start : index + 1]
    raise ValidationError(f"unterminated IPOLE function definition: {signature}")


def extract_struct_definition(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise ValidationError(f"IPOLE struct definition not found: {signature}")
    brace = source.find("{", start + len(signature))
    if brace < 0:
        raise ValidationError(f"IPOLE struct opening brace not found: {signature}")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                end = index + 1
                while end < len(source) and source[end].isspace():
                    end += 1
                if end >= len(source) or source[end] != ";":
                    raise ValidationError("IPOLE parameters struct lacks trailing semicolon")
                return source[start : end + 1]
    raise ValidationError(f"unterminated IPOLE struct definition: {signature}")


def extract_braced_block_after_token(source: str, token: str) -> str:
    start = source.find(token)
    if start < 0:
        raise ValidationError(f"source token not found: {token}")
    brace = source.find("{", start + len(token))
    if brace < 0:
        raise ValidationError(f"source block opening brace not found: {token}")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValidationError(f"unterminated source block: {token}")


def extract_macro_lines(source: str, names: Sequence[str]) -> str:
    lines: list[str] = []
    for name in names:
        match = re.search(rf"^#define\s+{re.escape(name)}\b.*$", source, re.MULTILINE)
        if match is None:
            raise ValidationError(f"IPOLE constant macro missing: {name}")
        lines.append(match.group(0))
    return "\n".join(lines)


def load_reference_pin() -> dict[str, Any]:
    if not REFERENCE_VALIDATOR.is_file():
        raise ValidationError(f"reference validator absent: {REFERENCE_VALIDATOR}")
    namespace = runpy.run_path(
        str(REFERENCE_VALIDATOR), run_name="gargantua_covariant_reference_pin"
    )
    observed = {
        "commit": namespace.get("IPOLE_COMMIT"),
        "archiveSha256": namespace.get("IPOLE_ARCHIVE_SHA256"),
        "url": namespace.get("IPOLE_URL"),
    }
    expected = {
        "commit": IPOLE_COMMIT,
        "archiveSha256": IPOLE_ARCHIVE_SHA256,
        "url": IPOLE_URL,
    }
    if observed != expected:
        raise ValidationError(
            "thermal coefficient pin diverges from "
            f"validate_covariant_transfer_reference.py: {observed!r} != {expected!r}"
        )
    return {
        **observed,
        "validatorPath": str(REFERENCE_VALIDATOR.relative_to(ROOT)),
        "validatorSha256": sha256_file(REFERENCE_VALIDATOR),
    }


def read_pinned_ipole(archive_path: Path) -> dict[str, Any]:
    reference_pin = load_reference_pin()
    if not archive_path.is_file():
        raise ValidationError(
            f"pinned IPOLE archive absent: {archive_path}; no source substitution allowed"
        )
    before_hash = sha256_file(archive_path)
    if before_hash != IPOLE_ARCHIVE_SHA256:
        raise ValidationError(
            f"IPOLE archive SHA-256 {before_hash} != frozen {IPOLE_ARCHIVE_SHA256}"
        )
    with tarfile.open(archive_path, "r:gz") as archive:
        maxwell_member, maxwell_bytes = extract_single_member(
            archive, MAXWELL_MEMBER_SUFFIX
        )
        params_member, params_bytes = extract_single_member(archive, PARAMS_MEMBER_SUFFIX)
        constants_member, constants_bytes = extract_single_member(
            archive, CONSTANTS_MEMBER_SUFFIX
        )
    after_hash = sha256_file(archive_path)
    if after_hash != before_hash:
        raise ValidationError("pinned IPOLE archive changed while being read")

    member_hashes = {
        "maxwellJuettnerFits": sha256_bytes(maxwell_bytes),
        "paramsHeader": sha256_bytes(params_bytes),
        "constantsHeader": sha256_bytes(constants_bytes),
    }
    expected_member_hashes = {
        "maxwellJuettnerFits": IPOLE_MAXWELL_MEMBER_SHA256,
        "paramsHeader": IPOLE_PARAMS_MEMBER_SHA256,
        "constantsHeader": IPOLE_CONSTANTS_MEMBER_SHA256,
    }
    if member_hashes != expected_member_hashes:
        raise ValidationError(
            f"pinned IPOLE member hashes changed: {member_hashes!r}"
        )

    maxwell_source = maxwell_bytes.decode("utf-8")
    params_source = params_bytes.decode("utf-8")
    constants_source = constants_bytes.decode("utf-8")
    dexter_function = extract_function_definition(maxwell_source, DEXTER_SIGNATURE)
    ii_function = extract_function_definition(maxwell_source, I_I_SIGNATURE)
    parameters_struct = extract_struct_definition(params_source, "struct parameters")
    required_macros = extract_macro_lines(constants_source, ("EE", "CL", "ME"))

    extracted_hashes = {
        "maxwellJuettnerDexterI": sha256_bytes(dexter_function.encode("utf-8")),
        "I_I": sha256_bytes(ii_function.encode("utf-8")),
        "parametersStruct": sha256_bytes(parameters_struct.encode("utf-8")),
        "requiredMacroText": sha256_bytes(required_macros.encode("utf-8")),
    }
    expected_extracted_hashes = {
        "maxwellJuettnerDexterI": IPOLE_DEXTER_I_SHA256,
        "I_I": IPOLE_I_I_SHA256,
        "parametersStruct": IPOLE_PARAMETERS_STRUCT_SHA256,
        "requiredMacroText": IPOLE_REQUIRED_MACROS_SHA256,
    }
    if extracted_hashes != expected_extracted_hashes:
        raise ValidationError(
            f"pinned IPOLE extracted definitions changed: {extracted_hashes!r}"
        )

    numeric_macros: dict[str, float] = {}
    for name in ("EE", "CL", "ME"):
        match = re.search(
            rf"^#define\s+{name}\s+\(([-+0-9.eE]+)",
            required_macros,
            re.MULTILINE,
        )
        if match is None:
            raise ValidationError(f"cannot parse pinned IPOLE constant {name}")
        numeric_macros[name] = float(match.group(1))
    expected_numeric = {"EE": EE_CGS, "CL": CL_CGS, "ME": ME_CGS}
    if numeric_macros != expected_numeric:
        raise ValidationError(
            f"Python oracle constants differ from pinned IPOLE macros: {numeric_macros!r}"
        )

    return {
        "referencePin": reference_pin,
        "archivePath": str(archive_path.resolve()),
        "archiveSha256Before": before_hash,
        "archiveSha256After": after_hash,
        "archiveStable": before_hash == after_hash,
        "members": {
            "maxwellJuettnerFits": maxwell_member,
            "paramsHeader": params_member,
            "constantsHeader": constants_member,
        },
        "memberSha256": member_hashes,
        "extractedSha256": extracted_hashes,
        "dexterFunction": dexter_function,
        "iiFunction": ii_function,
        "parametersStruct": parameters_struct,
        "requiredMacros": required_macros,
        "numericMacros": numeric_macros,
    }


def build_grid() -> list[PhysicalCase]:
    cases: list[PhysicalCase] = []
    for index, values in enumerate(
        itertools.product(
            NE_GRID_CM3,
            B_GRID_GAUSS,
            THETAE_GRID,
            PITCH_GRID_RAD,
            NU_GRID_HZ,
        )
    ):
        ne, magnetic, theta_e, pitch, frequency = values
        cases.append(
            PhysicalCase(
                name=f"physical-{index:03d}",
                electron_density_cm3=ne,
                magnetic_field_gauss=magnetic,
                theta_e=theta_e,
                pitch_rad=pitch,
                frequency_hz=frequency,
            )
        )
    if len(cases) != 162:
        raise ValidationError(f"frozen physical grid changed size: {len(cases)}")
    for case in cases:
        validate_case(case)
    return cases


def dexter_binary64_components(
    ne: float,
    magnetic: float,
    theta_e: float,
    sin_pitch: float,
    frequency: float,
) -> dict[str, Any]:
    for name, value in (
        ("electron density", ne),
        ("magnetic field", magnetic),
        ("theta_e", theta_e),
        ("sin pitch", sin_pitch),
        ("frequency", frequency),
    ):
        if not math.isfinite(value):
            raise ValidationError(f"{name} is nonfinite")
    if ne < 0.0 or magnetic < 0.0 or theta_e <= 0.0:
        raise ValidationError("invalid plasma domain for binary64 coefficient oracle")
    if sin_pitch < 0.0 or sin_pitch > 1.0 or frequency <= 0.0:
        raise ValidationError("invalid pitch/frequency domain for binary64 oracle")
    if ne == 0.0 or magnetic == 0.0 or sin_pitch == 0.0:
        return {
            "analyticZeroBoundary": True,
            "nuSynchHz": 0.0,
            "x": 0.0,
            "I_I": 0.0,
            "jNuCgs": 0.0,
            "planckBnuCgs": 0.0,
            "alphaNuCmInv": 0.0,
            "planckExponent": 0.0,
            "log10JNu": -sys.float_info.max,
            "log10AlphaNu": -sys.float_info.max,
            "logJNu": -sys.float_info.max,
            "logPlanckBnu": -sys.float_info.max,
            "logAlphaNu": -sys.float_info.max,
        }
    nu_s = (
        3.0
        * EE_CGS
        * magnetic
        * sin_pitch
        / (4.0 * math.pi * ME_CGS * CL_CGS)
        * theta_e
        * theta_e
        + 1.0
    )
    x = frequency / nu_s
    if not math.isfinite(x) or x <= 0.0:
        raise ValidationError(f"invalid Dexter x: {x}")
    x_one_third = x ** (1.0 / 3.0)
    if not math.isfinite(x_one_third) or x_one_third <= 0.0:
        raise ValidationError(f"invalid Dexter cube root: {x_one_third}")
    log_inv_x_one_third = -math.log(x_one_third)
    log_shape_terms = (
        0.0,
        math.log(1.92) + log_inv_x_one_third,
        math.log(0.9977) + 2.0 * log_inv_x_one_third,
    )
    log_shape_max = max(log_shape_terms)
    log_shape = log_shape_max + math.log(
        sum(math.exp(term - log_shape_max) for term in log_shape_terms)
    )
    log_i_i = (
        math.log(2.5651) + log_shape - 1.8899 * x_one_third
    )
    x_minus_one_third = 1.0 / x_one_third
    direct_shape = (
        1.0
        + 1.92 * x_minus_one_third
        + 0.9977 * x_minus_one_third * x_minus_one_third
    )
    i_i = (
        2.5651
        * direct_shape
        * math.exp(-1.8899 * x_one_third)
    )
    shape_weights = tuple(
        math.exp(term - log_shape) for term in log_shape_terms
    )
    relative_condition_i = abs(
        -shape_weights[1] / 3.0
        -2.0 * shape_weights[2] / 3.0
        -1.8899 * x_one_third / 3.0
    )
    log_emissivity = (
        math.log(ne)
        + 2.0 * math.log(EE_CGS)
        + math.log(frequency)
        - math.log(2.0)
        - 0.5 * math.log(3.0)
        - math.log(CL_CGS)
        - 2.0 * math.log(theta_e)
        + log_i_i
    )

    # Independent log-Planck evaluation. Theta_e = k_B T_e/(m_e c^2), so
    # the exponential needs no separately rounded Boltzmann constant.  Keep
    # every positive factor separated; forming nu^3 or exp(planck_x) first
    # would make the oracle repeat the binary32 failure under test.
    planck_x = HPL_CGS * frequency / (ME_CGS * CL_CGS**2 * theta_e)
    if not math.isfinite(planck_x) or planck_x <= 0.0:
        raise ValidationError(f"invalid Planck exponent: {planck_x}")
    if planck_x < 40.0:
        log_inv_expm1 = -math.log(math.expm1(planck_x))
    else:
        exp_minus = math.exp(-planck_x) if planck_x < 746.0 else 0.0
        log_inv_expm1 = -planck_x - math.log1p(-exp_minus)
    log_planck_bnu = (
        math.log(2.0)
        + math.log(HPL_CGS)
        + 3.0 * math.log(frequency)
        - 2.0 * math.log(CL_CGS)
        + log_inv_expm1
    )
    log_alpha = log_emissivity - log_planck_bnu

    def binary64_value(log_value: float) -> float:
        if log_value > math.log(sys.float_info.max):
            return math.inf
        if log_value < math.log(sys.float_info.min) - math.log(2.0):
            return 0.0
        return math.exp(log_value)

    direct_prefactor = (
        ne
        * EE_CGS
        * EE_CGS
        * frequency
        / (2.0 * math.sqrt(3.0) * CL_CGS * theta_e * theta_e)
    )
    emissivity = direct_prefactor * i_i
    planck_bnu = (
        2.0
        * HPL_CGS
        * frequency**3
        / (CL_CGS**2 * math.expm1(planck_x))
        if planck_x < 700.0
        else binary64_value(log_planck_bnu)
    )
    alpha = (
        emissivity / planck_bnu
        if emissivity > 0.0 and planck_bnu > 0.0
        else binary64_value(log_alpha)
    )
    return {
        "analyticZeroBoundary": False,
        "nuSynchHz": nu_s,
        "x": x,
        "I_I": i_i,
        "jNuCgs": emissivity,
        "planckBnuCgs": planck_bnu,
        "alphaNuCmInv": alpha,
        "planckExponent": planck_x,
        "relativeConditionI": relative_condition_i,
        "log10JNu": log_emissivity / math.log(10.0),
        "log10AlphaNu": log_alpha / math.log(10.0),
        "logJNu": log_emissivity,
        "logPlanckBnu": log_planck_bnu,
        "logAlphaNu": log_alpha,
    }


def dexter_binary64_oracle(case: PhysicalCase) -> dict[str, Any]:
    validate_case(case)
    return dexter_binary64_components(
        case.electron_density_cm3,
        case.magnetic_field_gauss,
        case.theta_e,
        math.sin(case.pitch_rad),
        case.frequency_hz,
    )


def compiler_identity(compiler: str) -> dict[str, str]:
    completed = subprocess.run(
        [compiler, "--version"], text=True, capture_output=True, check=True
    )
    return {
        "path": str(Path(compiler).resolve()),
        "version": completed.stdout.strip(),
    }


def dynamic_libraries(binary: Path) -> dict[str, Any]:
    if shutil.which("otool"):
        command = ["otool", "-L", str(binary)]
    elif shutil.which("ldd"):
        command = ["ldd", str(binary)]
    else:
        return {"command": [], "returnCode": None, "stdout": "unavailable"}
    completed = subprocess.run(command, text=True, capture_output=True)
    return {
        "command": command,
        "returnCode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def build_harness_source(ipole: Mapping[str, Any]) -> str:
    return f'''#include <math.h>
#include <stdio.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846264338327950288
#endif

{ipole["requiredMacros"]}

{ipole["parametersStruct"]}

double I_I(double x);

{ipole["dexterFunction"]}

{ipole["iiFunction"]}

int main(void) {{
  char name[80];
  double ne, magnetic_field, theta_e, pitch, frequency;
  while (scanf("%79s %lf %lf %lf %lf %lf", name, &ne, &magnetic_field,
               &theta_e, &pitch, &frequency) == 6) {{
    struct parameters params;
    memset(&params, 0, sizeof(params));
    params.electron_density = ne;
    params.magnetic_field = magnetic_field;
    params.theta_e = theta_e;
    params.observer_angle = pitch;
    params.nu = frequency;
    double nu_s = 3.0 * EE * magnetic_field * sin(pitch)
                / 4.0 / M_PI / ME / CL * theta_e * theta_e + 1.0;
    double x = frequency / nu_s;
    double i_i = I_I(x);
    double j_nu = maxwell_juettner_dexter_I(&params);
    printf("%s %.17g %.17g %.17g %.17g\\n", name, nu_s, x, i_i, j_nu);
  }}
  return 0;
}}
'''


def run_ipole_harness(
    ipole: Mapping[str, Any],
    cases: Sequence[PhysicalCase],
    out_dir: Path,
    requested_compiler: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    compiler = requested_compiler or shutil.which("clang") or shutil.which("cc") or ""
    if not compiler:
        raise ValidationError("no C99 compiler found for IPOLE Symphony harness")
    compiler_info = compiler_identity(compiler)
    harness_source = build_harness_source(ipole)
    c_path = out_dir / "ipole_symphony_thermal_harness.c"
    binary = out_dir / "ipole_symphony_thermal_harness"
    input_path = out_dir / "ipole_symphony_thermal_grid.txt"
    output_path = out_dir / "ipole_symphony_thermal_output.txt"
    c_path.write_text(harness_source, encoding="utf-8")

    # Re-extract the two embedded definitions. This proves harness generation
    # did not alter either external function before compilation.
    embedded_dexter = extract_function_definition(harness_source, DEXTER_SIGNATURE)
    embedded_ii = extract_function_definition(harness_source, I_I_SIGNATURE)
    embedded_hashes = {
        "maxwellJuettnerDexterI": sha256_bytes(embedded_dexter.encode("utf-8")),
        "I_I": sha256_bytes(embedded_ii.encode("utf-8")),
    }
    expected_hashes = {
        "maxwellJuettnerDexterI": IPOLE_DEXTER_I_SHA256,
        "I_I": IPOLE_I_I_SHA256,
    }
    if embedded_hashes != expected_hashes:
        raise ValidationError("generated harness changed an extracted IPOLE function")

    compile_command = [
        compiler,
        "-std=c99",
        "-O2",
        "-fno-fast-math",
        "-ffp-contract=off",
        "-fno-builtin-pow",
        "-fno-builtin-exp",
        str(c_path),
        "-lm",
        "-o",
        str(binary),
    ]
    compiled = subprocess.run(compile_command, text=True, capture_output=True)
    if compiled.returncode != 0:
        raise ValidationError(
            "pinned IPOLE Symphony harness compilation failed:\n" + compiled.stderr
        )

    input_text = "".join(
        f"{case.name} {case.electron_density_cm3:.17g} "
        f"{case.magnetic_field_gauss:.17g} {case.theta_e:.17g} "
        f"{case.pitch_rad:.17g} {case.frequency_hz:.17g}\n"
        for case in cases
    )
    input_path.write_text(input_text, encoding="utf-8")
    executed = subprocess.run(
        [str(binary)], input=input_text, text=True, capture_output=True
    )
    output_path.write_text(executed.stdout, encoding="utf-8")
    if executed.returncode != 0:
        raise ValidationError(
            "pinned IPOLE Symphony harness execution failed:\n" + executed.stderr
        )

    parsed: dict[str, tuple[float, float, float, float]] = {}
    for line in executed.stdout.splitlines():
        fields = line.split()
        if len(fields) != 5:
            raise ValidationError(f"unexpected IPOLE harness output: {line!r}")
        if fields[0] in parsed:
            raise ValidationError(f"duplicate IPOLE harness row: {fields[0]}")
        parsed[fields[0]] = tuple(float(value) for value in fields[1:])  # type: ignore[assignment]
    if set(parsed) != {case.name for case in cases}:
        raise ValidationError("IPOLE harness did not return the complete frozen grid")

    rows: list[dict[str, Any]] = []
    for case in cases:
        oracle = dexter_binary64_oracle(case)
        nu_s, x, i_i, emissivity = parsed[case.name]
        for label, value in (
            ("nu_s", nu_s),
            ("x", x),
            ("I_I", i_i),
            ("j_nu", emissivity),
        ):
            if not math.isfinite(value) or value < 0.0:
                raise ValidationError(
                    f"nonfinite/negative IPOLE {label} for {case.name}: {value}"
                )
        rows.append(
            {
                "case": asdict(case),
                "ipole": {
                    "nuSynchHz": nu_s,
                    "x": x,
                    "I_I": i_i,
                    "jNuCgs": emissivity,
                },
                "binary64Oracle": oracle,
                "relativeError": {
                    "nuSynch": relative_error(nu_s, oracle["nuSynchHz"]),
                    "x": relative_error(x, oracle["x"]),
                    "I_I": relative_error(i_i, oracle["I_I"]),
                    "jNu": relative_error(emissivity, oracle["jNuCgs"]),
                },
                "conditionNormalizedError": {
                    "I_I": relative_error(i_i, oracle["I_I"])
                    / (
                        sys.float_info.epsilon
                        * max(1.0, oracle["relativeConditionI"])
                    ),
                    "jNu": relative_error(emissivity, oracle["jNuCgs"])
                    / (
                        sys.float_info.epsilon
                        * max(1.0, oracle["relativeConditionI"])
                    ),
                },
                "binary32Classification": binary32_classification(oracle),
            }
        )

    maxima = {
        key: max(row["relativeError"][key] for row in rows)
        for key in ("nuSynch", "x", "I_I", "jNu")
    }
    condition_normalized_maxima = {
        key: max(row["conditionNormalizedError"][key] for row in rows)
        for key in ("I_I", "jNu")
    }
    zero_rows = sum(row["binary64Oracle"]["jNuCgs"] == 0.0 for row in rows)
    external_passed = (
        len(rows) == 162
        and maxima["nuSynch"] <= 2.0e-15
        and maxima["x"] <= 2.0e-15
        and maxima["I_I"] <= 1.0e-11
        and maxima["jNu"] <= 1.0e-11
        and condition_normalized_maxima["I_I"] <= 32.0
        and condition_normalized_maxima["jNu"] <= 32.0
    )

    libraries = dynamic_libraries(binary)
    gsl_text = "\n".join(
        [
            harness_source,
            " ".join(compile_command),
            str(libraries.get("stdout", "")),
            str(libraries.get("stderr", "")),
        ]
    ).lower()
    no_gsl = "gsl" not in gsl_text
    external_passed = external_passed and no_gsl
    result = {
        "passed": external_passed,
        "externalIpoleCodeExecuted": True,
        "compiledUnmodifiedFunctions": True,
        "gslUsed": not no_gsl,
        "fullIpoleExecutableBuiltOrExecuted": False,
        "polarizedTransferExecuted": False,
        "productionRendererExecuted": False,
        "gridShape": [
            len(NE_GRID_CM3),
            len(B_GRID_GAUSS),
            len(THETAE_GRID),
            len(PITCH_GRID_RAD),
            len(NU_GRID_HZ),
        ],
        "gridRows": len(rows),
        "doubleUnderflowZeroRows": zero_rows,
        "maxRelativeError": maxima,
        "maxConditionNormalizedError": condition_normalized_maxima,
        "rows": rows,
    }
    provenance = {
        "compiler": compiler_info,
        "compileCommand": compile_command,
        "compileReturnCode": compiled.returncode,
        "compileStdout": compiled.stdout,
        "compileStderr": compiled.stderr,
        "executionReturnCode": executed.returncode,
        "executionStderr": executed.stderr,
        "harnessSourcePath": str(c_path),
        "harnessSourceSha256": sha256_file(c_path),
        "embeddedFunctionSha256": embedded_hashes,
        "binaryPath": str(binary),
        "binarySha256": sha256_file(binary),
        "inputPath": str(input_path),
        "inputSha256": sha256_file(input_path),
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "dynamicLibraries": libraries,
        "caseMatrixSha256": canonical_sha256([asdict(case) for case in cases]),
    }
    return result, provenance


def float32_round(value: float) -> float:
    if not math.isfinite(value) or abs(value) > FLOAT32_MAX:
        return math.copysign(math.inf, value)
    return struct.unpack("<f", struct.pack("<f", value))[0]


def float32_neighbor(value: float, direction: int) -> float:
    """Return the adjacent positive finite binary32 value."""

    rounded = float32_round(value)
    if not math.isfinite(rounded) or rounded <= 0.0 or direction not in (-1, 1):
        raise ValidationError("float32 neighbor requires positive finite input and +/-1")
    bits = struct.unpack("<I", struct.pack("<f", rounded))[0]
    neighbor_bits = bits + direction
    return struct.unpack("<f", struct.pack("<I", neighbor_bits))[0]


def binary32_classification(oracle: Mapping[str, Any]) -> dict[str, Any]:
    if bool(oracle.get("analyticZeroBoundary", False)):
        return {
            "coefficientClass": "analytic-zero-boundary",
            "jNuFloat32": 0.0,
            "alphaNuFloat32": 0.0,
            "jNuUnderflowsToZero": False,
            "alphaNuUnderflowsToZero": False,
            "jNuSubnormal": False,
            "alphaNuSubnormal": False,
            "jNuRepresentableNormal": False,
            "alphaNuRepresentableNormal": False,
            "jNuOverflow": False,
            "alphaNuOverflow": False,
            "metalStrictEligible": True,
        }

    log_j = float(oracle["logJNu"])
    log_alpha = float(oracle["logAlphaNu"])
    j_overflow = log_j > LOG_FLOAT32_MAX
    alpha_overflow = log_alpha > LOG_FLOAT32_MAX
    j_normal = LOG_FLOAT32_MIN_NORMAL <= log_j <= LOG_FLOAT32_MAX
    alpha_normal = LOG_FLOAT32_MIN_NORMAL <= log_alpha <= LOG_FLOAT32_MAX
    j_subnormal = LOG_FLOAT32_MIN_SUBNORMAL <= log_j < LOG_FLOAT32_MIN_NORMAL
    alpha_subnormal = (
        LOG_FLOAT32_MIN_SUBNORMAL <= log_alpha < LOG_FLOAT32_MIN_NORMAL
    )
    # The production scalar-transfer ABI deliberately does not carry positive
    # subnormals.  A coefficient below FLT_MIN is represented as exact zero,
    # independently of the other coefficient.  This policy is stricter and
    # deterministic across Apple GPU denormal modes.
    j32 = float32_round(math.exp(log_j)) if j_normal else 0.0
    alpha32 = float32_round(math.exp(log_alpha)) if alpha_normal else 0.0
    if j_overflow or alpha_overflow:
        coefficient_class = "overflow-invalid"
    elif not j_normal and not alpha_normal:
        coefficient_class = "both-zero-tail"
    elif not j_normal:
        coefficient_class = "pure-absorption-tail"
    elif not alpha_normal:
        coefficient_class = "pure-emission-tail"
    else:
        coefficient_class = "both-normal"
    return {
        "coefficientClass": coefficient_class,
        "jNuFloat32": j32,
        "alphaNuFloat32": alpha32,
        "jNuUnderflowsToZero": log_j < LOG_FLOAT32_MIN_NORMAL,
        "alphaNuUnderflowsToZero": log_alpha < LOG_FLOAT32_MIN_NORMAL,
        "jNuSubnormal": j_subnormal,
        "alphaNuSubnormal": alpha_subnormal,
        "jNuRepresentableNormal": j_normal,
        "alphaNuRepresentableNormal": alpha_normal,
        "jNuOverflow": j_overflow,
        "alphaNuOverflow": alpha_overflow,
        "metalStrictEligible": not j_overflow and not alpha_overflow,
    }


def validate_planck_kirchhoff(cases: Sequence[PhysicalCase]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    max_closure = 0.0
    max_rj_error = 0.0
    for case in cases:
        oracle = dexter_binary64_oracle(case)
        emissivity = oracle["jNuCgs"]
        planck = oracle["planckBnuCgs"]
        alpha = oracle["alphaNuCmInv"]
        closure = (
            relative_error(alpha * planck, emissivity)
            if emissivity > 0.0
            else 0.0
        )
        # B_nu -> 2 kT nu^2/c^2 = 2 m_e Theta_e nu^2 in cgs.
        rayleigh_jeans = 2.0 * ME_CGS * case.theta_e * case.frequency_hz**2
        rj_error = relative_error(planck, rayleigh_jeans)
        max_closure = max(max_closure, closure)
        max_rj_error = max(max_rj_error, rj_error)
        rows.append(
            {
                "name": case.name,
                "planckBnuCgs": planck,
                "alphaNuCmInv": alpha,
                "kirchhoffRelativeError": closure,
                "rayleighJeansRelativeError": rj_error,
            }
        )

    # Independent linear-density and pitch-reflection identities.
    base = PhysicalCase("scaling-base", 1.0e6, 30.0, 10.0, 0.43, 2.3e11)
    dense = replace(base, name="scaling-density", electron_density_cm3=1.0e9)
    reflected = replace(base, name="scaling-pitch", pitch_rad=math.pi - base.pitch_rad)
    base_o = dexter_binary64_oracle(base)
    dense_o = dexter_binary64_oracle(dense)
    reflected_o = dexter_binary64_oracle(reflected)
    density_ratio = dense.electron_density_cm3 / base.electron_density_cm3
    density_j_error = relative_error(
        dense_o["jNuCgs"] / base_o["jNuCgs"], density_ratio
    )
    density_alpha_error = relative_error(
        dense_o["alphaNuCmInv"] / base_o["alphaNuCmInv"], density_ratio
    )
    pitch_j_error = relative_error(reflected_o["jNuCgs"], base_o["jNuCgs"])
    pitch_alpha_error = relative_error(
        reflected_o["alphaNuCmInv"], base_o["alphaNuCmInv"]
    )
    passed = (
        max_closure <= 3.0e-15
        and max_rj_error <= 1.0e-6
        and density_j_error <= 3.0e-15
        and density_alpha_error <= 3.0e-15
        and pitch_j_error <= 3.0e-14
        and pitch_alpha_error <= 3.0e-14
    )
    return {
        "passed": passed,
        "planckImplementation": "binary64 math.expm1; independent of IPOLE Bnu_inv",
        "kirchhoffEquation": "alpha_nu = j_nu / B_nu(Theta_e)",
        "maxKirchhoffClosureRelativeError": max_closure,
        "maxRayleighJeansRelativeError": max_rj_error,
        "densityScaling": {
            "expectedRatio": density_ratio,
            "jNuRelativeError": density_j_error,
            "alphaNuRelativeError": density_alpha_error,
        },
        "pitchReflection": {
            "jNuRelativeError": pitch_j_error,
            "alphaNuRelativeError": pitch_alpha_error,
        },
        "rows": rows,
    }


def validate_invalid_inputs() -> dict[str, Any]:
    base = PhysicalCase("invalid-base", 1.0e6, 30.0, 10.0, 0.7, 2.3e11)
    mutations: list[tuple[str, str, PhysicalCase]] = [
        (
            "negative_density",
            "electron_density_cm3=-1",
            replace(base, electron_density_cm3=-1.0),
        ),
        (
            "negative_magnetic_field",
            "magnetic_field_gauss=-1",
            replace(base, magnetic_field_gauss=-1.0),
        ),
        ("zero_theta_e", "theta_e=0", replace(base, theta_e=0.0)),
        ("negative_theta_e", "theta_e=-1", replace(base, theta_e=-1.0)),
        ("pitch_below_domain", "pitch_rad=-0.01", replace(base, pitch_rad=-0.01)),
        (
            "pitch_above_domain",
            "pitch_rad=pi+0.01",
            replace(base, pitch_rad=math.pi + 0.01),
        ),
        ("zero_frequency", "frequency_hz=0", replace(base, frequency_hz=0.0)),
        (
            "negative_frequency",
            "frequency_hz=-1",
            replace(base, frequency_hz=-1.0),
        ),
        (
            "nonfinite_density",
            "electron_density_cm3=NaN",
            replace(base, electron_density_cm3=math.nan),
        ),
        (
            "nonfinite_magnetic_field",
            "magnetic_field_gauss=+Inf",
            replace(base, magnetic_field_gauss=math.inf),
        ),
        ("nonfinite_pitch", "pitch_rad=NaN", replace(base, pitch_rad=math.nan)),
        (
            "nonfinite_frequency",
            "frequency_hz=+Inf",
            replace(base, frequency_hz=math.inf),
        ),
    ]
    rows: list[dict[str, Any]] = []
    for name, mutation, case in mutations:
        rejected = False
        reason = ""
        try:
            validate_case(case)
        except ValidationError as exc:
            rejected = True
            reason = str(exc)
        rows.append(
            {
                "name": name,
                "mutation": mutation,
                "rejected": rejected,
                "reason": reason,
            }
        )
    return {"passed": all(row["rejected"] for row in rows), "cases": rows}


def build_underflow_policy_fixtures() -> list[MetalFixture]:
    """Build deterministic cases on both sides of each FLT_MIN boundary."""

    def targeted(
        name: str,
        magnetic: float,
        theta_e: float,
        sin_pitch: float,
        frequency_ratio: float,
        coefficient: str,
        log_offset: float,
        expected_class: str,
    ) -> MetalFixture:
        nu_critical = dexter_nu_critical_hz(magnetic, theta_e, sin_pitch)
        frequency = nu_critical * frequency_ratio
        unit_oracle = dexter_binary64_components(
            1.0, magnetic, theta_e, sin_pitch, frequency
        )
        base_log = float(
            unit_oracle["logJNu" if coefficient == "j" else "logAlphaNu"]
        )
        density = math.exp(LOG_FLOAT32_MIN_NORMAL + log_offset - base_log)
        provisional = MetalFixture(
            name=name,
            electron_density_cm3=density,
            magnetic_field_gauss=magnetic,
            theta_e=theta_e,
            sin_pitch=sin_pitch,
            frequency_hz=frequency,
            expected_status=METAL_STATUS_EVALUATED,
            tags=(
                "underflow-policy",
                "underflow-boundary",
                f"{coefficient}-boundary",
                expected_class,
            ),
        )
        rounded_oracle = dexter_binary64_components(
            *metal_fixture_values(provisional)
        )
        actual_class = binary32_classification(rounded_oracle)["coefficientClass"]
        if actual_class != expected_class:
            raise ValidationError(
                f"targeted underflow fixture {name} drifted: "
                f"{actual_class} != {expected_class}"
            )
        return provisional

    # For the j boundary alpha is safely normal; for the alpha boundary j is
    # safely normal.  A factor-four log offset is close enough to exercise the
    # boundary while remaining robust to binary32 transcendental rounding.
    fixtures = [
        targeted(
            "j-underflow-below",
            1.0e-12,
            3.1,
            0.01,
            1.01,
            "j",
            -math.log(4.0),
            "pure-absorption-tail",
        ),
        targeted(
            "j-underflow-above",
            1.0e-12,
            3.1,
            0.01,
            1.01,
            "j",
            math.log(4.0),
            "both-normal",
        ),
        targeted(
            "alpha-underflow-below",
            1.0e-6,
            1.0e6,
            0.01,
            2.0,
            "alpha",
            -math.log(4.0),
            "pure-emission-tail",
        ),
        targeted(
            "alpha-underflow-above",
            1.0e-6,
            1.0e6,
            0.01,
            2.0,
            "alpha",
            math.log(4.0),
            "both-normal",
        ),
    ]

    both_zero_nu_critical = dexter_nu_critical_hz(1.0e-12, 3.1, 0.01)
    fixtures.append(
        MetalFixture(
            "both-coefficients-zero-tail",
            1.0e-6,
            1.0e-12,
            3.1,
            0.01,
            both_zero_nu_critical * 1.0e12,
            METAL_STATUS_EVALUATED,
            ("underflow-policy", "both-zero-tail"),
        )
    )
    return fixtures


def validate_underflow_contract(cases: Sequence[PhysicalCase]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for case in cases:
        oracle = dexter_binary64_oracle(case)
        classification = binary32_classification(oracle)
        if (
            classification["jNuUnderflowsToZero"]
            or classification["alphaNuUnderflowsToZero"]
            or classification["jNuSubnormal"]
            or classification["alphaNuSubnormal"]
        ):
            rows.append(
                {
                    "case": asdict(case),
                    "jNuCgs": oracle["jNuCgs"],
                    "alphaNuCmInv": oracle["alphaNuCmInv"],
                    "log10JNu": oracle["log10JNu"],
                    "log10AlphaNu": oracle["log10AlphaNu"],
                    **classification,
                }
            )
    targeted_rows: list[dict[str, Any]] = []
    for fixture in build_underflow_policy_fixtures():
        rounded = metal_fixture_values(fixture)
        oracle = dexter_binary64_components(*rounded)
        classification = binary32_classification(oracle)
        targeted_rows.append(
            {
                "name": fixture.name,
                "tags": list(fixture.tags),
                "roundedInput": list(rounded),
                "log10JNu": oracle["log10JNu"],
                "log10AlphaNu": oracle["log10AlphaNu"],
                "distanceFromJNormalBoundaryNaturalLog": (
                    oracle["logJNu"] - LOG_FLOAT32_MIN_NORMAL
                ),
                "distanceFromAlphaNormalBoundaryNaturalLog": (
                    oracle["logAlphaNu"] - LOG_FLOAT32_MIN_NORMAL
                ),
                **classification,
            }
        )
    targeted_classes = {
        row["coefficientClass"] for row in targeted_rows
    }
    boundary_sides = {
        tag
        for row in targeted_rows
        for tag in row["tags"]
        if tag in {"j-boundary", "alpha-boundary"}
    }
    required_classes = {
        "both-normal",
        "pure-absorption-tail",
        "pure-emission-tail",
        "both-zero-tail",
    }
    return {
        "passed": (
            required_classes.issubset(targeted_classes)
            and boundary_sides == {"j-boundary", "alpha-boundary"}
            and len(targeted_rows) == 5
        ),
        "strictMetalPolicy": (
            "each positive coefficient below FLT_MIN is represented as exact zero "
            "independently; a sample is a valid zero tail only when neither "
            "coefficient overflows"
        ),
        "metalMutationExpected": (
            "reject-underflow-or-zero-both-when-only-one-underflows-must-be-detected"
        ),
        "physicalGridRepresentationBoundaryRows": len(rows),
        "requiredClasses": sorted(required_classes),
        "targetedClasses": sorted(targeted_classes),
        "targetedCases": targeted_rows,
        "physicalGridCases": rows,
    }


def validate_nu_emit_mutation() -> dict[str, Any]:
    fixtures = [
        ("redshift-half", 1.0e7, 30.0, 10.0, 0.7, 2.3e11, 0.5),
        ("blueshift-two", 1.0e8, 100.0, 30.0, 1.2, 2.3e11, 2.0),
        ("redshift-quarter", 1.0e6, 1.0e3, 3.0, 0.4, 1.0e12, 0.25),
        ("visible-redshift", 1.0e9, 100.0, 10.0, 1.0, 1.0e14, 0.5),
    ]
    rows: list[dict[str, Any]] = []
    for name, ne, magnetic, theta_e, pitch, nu_obs, g_factor in fixtures:
        nu_emit = nu_obs / g_factor
        correct_case = PhysicalCase(
            name, ne, magnetic, theta_e, pitch, nu_emit
        )
        mutant_case = replace(
            correct_case, name=name + "-mutant-nu-observer", frequency_hz=nu_obs
        )
        correct = dexter_binary64_oracle(correct_case)
        mutant = dexter_binary64_oracle(mutant_case)
        j_error = relative_error(mutant["jNuCgs"], correct["jNuCgs"])
        alpha_error = relative_error(
            mutant["alphaNuCmInv"], correct["alphaNuCmInv"]
        )
        rows.append(
            {
                "name": name,
                "nuObserverHz": nu_obs,
                "g": g_factor,
                "nuEmitHz": nu_emit,
                "correctJNuCgs": correct["jNuCgs"],
                "mutantObserverFrequencyJNuCgs": mutant["jNuCgs"],
                "correctAlphaNuCmInv": correct["alphaNuCmInv"],
                "mutantObserverFrequencyAlphaNuCmInv": mutant["alphaNuCmInv"],
                "jNuRelativeSeparation": j_error,
                "alphaNuRelativeSeparation": alpha_error,
                "mutationDetected": max(j_error, alpha_error) >= 5.0e-2,
            }
        )
    return {
        "passed": all(row["mutationDetected"] for row in rows),
        "requiredFrequency": "nu_emit = nu_observer / g",
        "mutation": "evaluate-coefficients-at-nu-observer",
        "cases": rows,
    }


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    log: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command), cwd=str(cwd), text=True, capture_output=True
    )
    log.write_text(
        "command: "
        + " ".join(command)
        + f"\nreturnCode: {completed.returncode}\nstdout:\n{completed.stdout}"
        + f"\nstderr:\n{completed.stderr}",
        encoding="utf-8",
    )
    if check and completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            + completed.stderr
        )
    return completed


def metal_source_manifest() -> dict[str, Any]:
    metal_root = ROOT / "Blackhole/Metal"
    paths = [
        INTEGRAL_METAL,
        *sorted(path for path in metal_root.rglob("*") if path.is_file()),
    ]
    rows = [
        {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in paths
    ]
    return {"files": rows, "aggregateSha256": canonical_sha256(rows)}


def snapshot_metal_sources(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    before = metal_source_manifest()
    snapshot = out_dir / "source_snapshot/Blackhole"
    snapshot.mkdir(parents=True, exist_ok=True)
    shutil.copy2(INTEGRAL_METAL, snapshot / "integral.metal")
    shutil.copytree(ROOT / "Blackhole/Metal", snapshot / "Metal")
    rows = [
        {
            "path": str(path.relative_to(out_dir / "source_snapshot")),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(snapshot.rglob("*"))
        if path.is_file()
    ]
    repository_map = {
        row["path"]: (row["sha256"], row["bytes"]) for row in before["files"]
    }
    snapshot_map = {
        row["path"]: (row["sha256"], row["bytes"]) for row in rows
    }
    return snapshot, {
        "repository": before,
        "snapshotFiles": rows,
        "snapshotAggregateSha256": canonical_sha256(rows),
        "contentMatchesRepositoryAtSnapshot": snapshot_map == repository_map,
        "integralSha256": sha256_file(snapshot / "integral.metal"),
        "volumeRTSha256": sha256_file(snapshot / "Metal/volume_rt.metal"),
        "grmhdTransportSha256": sha256_file(
            snapshot / "Metal/VolumeTransport/grmhd.metal"
        ),
    }


def compile_probe_metallib(
    snapshot: Path,
    out_dir: Path,
    requested_kernel: str,
    build_directory_name: str = "metal_build",
) -> dict[str, Any]:
    if requested_kernel != METAL_KERNEL:
        raise ValidationError(
            f"unfrozen Metal kernel {requested_kernel!r}; expected {METAL_KERNEL!r}"
        )
    if not re.fullmatch(r"[A-Za-z0-9_-]+", build_directory_name):
        raise ValidationError("invalid Metal build-directory name")
    build_dir = out_dir / build_directory_name
    build_dir.mkdir(parents=True, exist_ok=True)
    air = build_dir / "thermal_synchrotron_probe.air"
    metallib = build_dir / "thermal_synchrotron_probe.metallib"
    compile_command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metal",
        "-std=metal3.1",
        "-fno-fast-math",
        "-ffp-contract=off",
        "-DBH_ENABLE_RT_COVARIANT_TRANSFER_PROBE=1",
        "-I",
        str(snapshot),
        "-c",
        str(snapshot / "integral.metal"),
        "-o",
        str(air),
    ]
    compiled = run_command(
        compile_command,
        cwd=out_dir,
        log=build_dir / "metal_compile.log",
    )
    link_command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metallib",
        str(air),
        "-o",
        str(metallib),
    ]
    linked = run_command(
        link_command,
        cwd=out_dir,
        log=build_dir / "metallib_link.log",
    )
    return {
        "safePrecise": True,
        "compileCommand": compile_command,
        "compileReturnCode": compiled.returncode,
        "linkCommand": link_command,
        "linkReturnCode": linked.returncode,
        "air": str(air),
        "airSha256": sha256_file(air),
        "metallib": str(metallib),
        "metallibSha256": sha256_file(metallib),
    }


def build_metal_runner(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    source = out_dir / "rt_covariant_thermal_synchrotron_runner.swift"
    binary = out_dir / "rt_covariant_thermal_synchrotron_runner"
    source.write_text(SWIFT_METAL_RUNNER, encoding="utf-8")
    sdk_result = run_command(
        ["xcrun", "--sdk", "macosx", "--show-sdk-path"],
        cwd=out_dir,
        log=out_dir / "swift_sdk.log",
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
    compiled = run_command(
        command, cwd=out_dir, log=out_dir / "swift_compile.log"
    )
    return binary, {
        "source": str(source),
        "sourceSha256": sha256_file(source),
        "binary": str(binary),
        "binarySha256": sha256_file(binary),
        "sdk": sdk,
        "command": command,
        "returnCode": compiled.returncode,
    }


def metal_fixture_values(fixture: MetalFixture) -> tuple[float, float, float, float, float]:
    return (
        float32_round(fixture.electron_density_cm3),
        float32_round(fixture.magnetic_field_gauss),
        float32_round(fixture.theta_e),
        float32_round(fixture.sin_pitch),
        float32_round(fixture.frequency_hz),
    )


def dexter_nu_critical_hz(
    magnetic: float, theta_e: float, sin_pitch: float
) -> float:
    """Literature-domain nu_c, deliberately excluding IPOLE's +1 Hz floor."""

    return (
        3.0
        * EE_CGS
        * magnetic
        * sin_pitch
        * theta_e
        * theta_e
        / (4.0 * math.pi * ME_CGS * CL_CGS)
    )


def dexter_planck_exponent(
    theta_e: float, frequency: float
) -> float:
    """Dimensionless h*nu/(m_e*c^2*Theta_e) before binary32 recovery."""

    return HPL_CGS * frequency / (ME_CGS * CL_CGS * CL_CGS * theta_e)


def metal_expected_status(
    ne: float, magnetic: float, theta_e: float, sin_pitch: float, frequency: float
) -> int:
    if not all(math.isfinite(value) for value in (ne, magnetic, theta_e, sin_pitch, frequency)):
        return METAL_STATUS_INVALID
    if ne < 0.0 or magnetic < 0.0 or theta_e <= 0.0:
        return METAL_STATUS_INVALID
    if sin_pitch < 0.0 or sin_pitch > 1.0 or frequency <= 0.0:
        return METAL_STATUS_INVALID
    if ne == 0.0 or magnetic == 0.0 or sin_pitch == 0.0:
        return METAL_STATUS_EVALUATED
    if not theta_e > DEXTER_THETAE_MINIMUM_EXCLUSIVE:
        return METAL_STATUS_DOMAIN_EXCLUDED
    nu_critical = dexter_nu_critical_hz(magnetic, theta_e, sin_pitch)
    if not math.isfinite(nu_critical) or nu_critical <= 0.0:
        return METAL_STATUS_INVALID
    if not (
        frequency
        > DEXTER_NU_OVER_NU_CRITICAL_MINIMUM_EXCLUSIVE * nu_critical
    ):
        return METAL_STATUS_DOMAIN_EXCLUDED
    oracle = dexter_binary64_components(ne, magnetic, theta_e, sin_pitch, frequency)
    classification = binary32_classification(oracle)
    return (
        METAL_STATUS_INVALID
        if classification["jNuOverflow"] or classification["alphaNuOverflow"]
        else METAL_STATUS_EVALUATED
    )


def build_metal_fixtures(cases: Sequence[PhysicalCase]) -> list[MetalFixture]:
    fixtures: list[MetalFixture] = []
    for case in cases:
        sin_pitch = math.sin(case.pitch_rad)
        values = tuple(
            float32_round(value)
            for value in (
                case.electron_density_cm3,
                case.magnetic_field_gauss,
                case.theta_e,
                sin_pitch,
                case.frequency_hz,
            )
        )
        expected = metal_expected_status(*values)
        tags = ["physical-grid"]
        if expected == METAL_STATUS_DOMAIN_EXCLUDED:
            tags.append("coefficient-domain-excluded")
        elif expected == METAL_STATUS_INVALID:
            tags.append("fail-closed-overflow-or-unresolved")
        else:
            rounded_oracle = dexter_binary64_components(*values)
            coefficient_class = binary32_classification(rounded_oracle)[
                "coefficientClass"
            ]
            tags.extend(("resolved-policy", coefficient_class))
            if coefficient_class == "both-normal":
                tags.extend(("resolved-positive", "resolved-normal"))
        fixtures.append(
            MetalFixture(
                name="metal-" + case.name,
                electron_density_cm3=case.electron_density_cm3,
                magnetic_field_gauss=case.magnetic_field_gauss,
                theta_e=case.theta_e,
                sin_pitch=sin_pitch,
                frequency_hz=case.frequency_hz,
                expected_status=expected,
                tags=tuple(tags),
            )
        )

    boundary = (
        MetalFixture("zero-density", 0.0, 30.0, 10.0, 0.7, 2.3e11, METAL_STATUS_EVALUATED, ("zero-boundary",)),
        MetalFixture("zero-field", 1.0e6, 0.0, 10.0, 0.7, 2.3e11, METAL_STATUS_EVALUATED, ("zero-boundary",)),
        MetalFixture("zero-pitch", 1.0e6, 30.0, 10.0, 0.0, 2.3e11, METAL_STATUS_EVALUATED, ("zero-boundary",)),
    )
    fixtures.extend(boundary)
    fixtures.extend(build_underflow_policy_fixtures())

    # Exact float32-shaped counterexample found by the independent verifier:
    # the Dexter exponential is subnormal, but a large prefactor amplifies its
    # quantization error back into normal final j/alpha.  The old predicate,
    # which inspected only final coefficients, was wrong by about 90.8%.
    adversarial_base = dict(
        electron_density_cm3=1.2496916482780014e29,
        magnetic_field_gauss=184950.5,
        theta_e=5.33671999,
        sin_pitch=0.00322829885,
    )
    adversarial_frequency = 1.1831144546828288e16
    for suffix, scale in (
        ("below", 1.0 - 2.0**-10),
        ("center", 1.0),
        ("above", 1.0 + 2.0**-10),
    ):
        fixture = MetalFixture(
            f"subnormal-intermediate-adversarial-{suffix}",
            **adversarial_base,
            frequency_hz=adversarial_frequency * scale,
            expected_status=METAL_STATUS_EVALUATED,
            tags=(
                "intermediate-subnormal-adversarial",
                "adversarial-exponential-tail",
                "resolved-policy",
                "both-normal",
                "resolved-normal",
                f"adversarial-{suffix}",
            ),
        )
        if metal_expected_status(
            *metal_fixture_values(fixture)
        ) != METAL_STATUS_EVALUATED:
            raise ValidationError(
                f"subnormal-intermediate fixture is unresolved: {fixture.name}"
            )
        fixtures.append(fixture)

    # Independent verifier's second exact float32 witness: the left-hand
    # Planck partial product `(2*h*nu)*(nu/c)^2` is subnormal, but multiplying
    # by the large Rayleigh-Jeans inverse restores a normal B_nu.  Inspecting
    # only B_nu/final alpha preserves about 48.8% error.
    planck_partial_base = dict(
        electron_density_cm3=8.798732816482304e15,
        magnetic_field_gauss=1.4022707439664828e-9,
        theta_e=3.5476932525634766,
        sin_pitch=0.03700690343976021,
    )
    planck_partial_frequency = 3.6513471603393555
    for suffix, scale in (
        ("below", 1.0 - 2.0**-10),
        ("center", 1.0),
        ("above", 1.0 + 2.0**-10),
    ):
        fixture = MetalFixture(
            f"subnormal-planck-partial-adversarial-{suffix}",
            **planck_partial_base,
            frequency_hz=planck_partial_frequency * scale,
            expected_status=METAL_STATUS_EVALUATED,
            tags=(
                "intermediate-subnormal-adversarial",
                "adversarial-planck-partial",
                "resolved-policy",
                "both-normal",
                "resolved-normal",
                f"adversarial-{suffix}",
            ),
        )
        if metal_expected_status(
            *metal_fixture_values(fixture)
        ) != METAL_STATUS_EVALUATED:
            raise ValidationError(
                f"subnormal-Planck fixture is unresolved: {fixture.name}"
            )
        fixtures.append(fixture)

    # Combined-parameter transition candidate from an independent two-million
    # row source-shaped float32 search.  Unlike the single-frequency neighbors
    # above, every input moves together by one representable ULP.
    combined_values = (
        1.2499289944174304e29,
        184914.484375,
        5.337949275970459,
        0.0032292280811816454,
        1.1827807357239296e16,
    )
    for suffix, direction in (("below", -1), ("center", 0), ("above", 1)):
        values = (
            tuple(float32_neighbor(value, direction) for value in combined_values)
            if direction
            else tuple(float32_round(value) for value in combined_values)
        )
        fixture = MetalFixture(
            f"combined-log-transition-adversarial-{suffix}",
            *values,
            expected_status=METAL_STATUS_EVALUATED,
            tags=(
                "intermediate-subnormal-adversarial",
                "adversarial-combined-log-transition",
                "resolved-policy",
                "both-normal",
                "resolved-normal",
                f"adversarial-{suffix}",
            ),
        )
        if metal_expected_status(
            *metal_fixture_values(fixture)
        ) != METAL_STATUS_EVALUATED:
            raise ValidationError(
                f"combined log-transition fixture is unresolved: {fixture.name}"
            )
        fixtures.append(fixture)

    # Extreme but currently admitted hot-domain pure-absorption transition
    # from the independent broad float32 search.  This is a frozen numerical
    # stress row, not a universal all-finite-float parity claim.
    extreme_values = (
        4.5144457616608236e-11,
        4.0410046454537764e23,
        4124.64599609375,
        7.84693042872058e-17,
        1.4291272784003908e26,
    )
    for suffix, direction in (("below", -1), ("center", 0), ("above", 1)):
        values = (
            tuple(float32_neighbor(value, direction) for value in extreme_values)
            if direction
            else tuple(float32_round(value) for value in extreme_values)
        )
        fixture = MetalFixture(
            f"extreme-log-pure-absorption-adversarial-{suffix}",
            *values,
            expected_status=METAL_STATUS_EVALUATED,
            tags=(
                "intermediate-subnormal-adversarial",
                "adversarial-extreme-log-pure-absorption",
                "resolved-policy",
                "pure-absorption-tail",
                f"adversarial-{suffix}",
            ),
        )
        if metal_expected_status(
            *metal_fixture_values(fixture)
        ) != METAL_STATUS_EVALUATED:
            raise ValidationError(
                f"extreme log fixture is unresolved: {fixture.name}"
            )
        fixtures.append(fixture)

    # Broad-float32 extrapolation witnesses from an independent 500k-row
    # property search.  The old nu_c operation tree formed a subnormal
    # e*B*sin(theta) partial and later amplified its quantization by Theta_e^2.
    # Freeze the exact binary32 centers and simultaneous one-ULP neighbors.
    # These rows remain far outside the pinned production snapshot
    # (Theta_e <= 36.681 there), so they are a dedicated numerical regression
    # gate rather than a universal all-finite-float physical-accuracy claim.
    broad_extrapolation_values = (
        (9.726138758074731e35, 0.005892085377126932, 603167195136.0,
         9.395613603989159e-28, 348000.78125),
        (4.625148989640686e34, 5.537245454922861e-18, 603577057280.0,
         1.0639483949892101e-13, 21999.77734375),
        (1.2476430854671482e24, 1.0305471173522096e-25, 854477307904.0,
         6.932239921297878e-05, 82520.703125),
        (2.503765652652106e28, 0.00010483582445885986, 604629303296.0,
         6.120434032534783e-26, 88468.6875),
    )
    for index, values in enumerate(broad_extrapolation_values, start=1):
        for suffix, direction in (("below", -1), ("center", 0), ("above", 1)):
            rounded = (
                tuple(float32_neighbor(value, direction) for value in values)
                if direction
                else tuple(float32_round(value) for value in values)
            )
            fixture = MetalFixture(
                f"broad-float32-range-order-regression-{index}-{suffix}",
                *rounded,
                expected_status=METAL_STATUS_EVALUATED,
                tags=(
                    "broad-extrapolation-diagnostic",
                    "nucritical-range-order-regression",
                    "outside-pinned-production-envelope",
                    f"adversarial-{suffix}",
                ),
            )
            if (
                metal_expected_status(*metal_fixture_values(fixture))
                != METAL_STATUS_EVALUATED
            ):
                raise ValidationError(
                    f"broad extrapolation regression is unresolved: {fixture.name}"
                )
            fixtures.append(fixture)

    # A positive h*nu/(m_e*c^2*Theta_e) below FLT_MIN must not be materialized
    # through exp(log x): the Rayleigh-Jeans log branch can retain -log(x) and
    # use zero only for its unrepresentably small O(x) polynomial correction.
    # Pin a comfortably subnormal row and a normal-range control without an
    # arbitrary Theta_e ceiling.
    for name, planck_factor, expected_status, tags in (
        (
            "subnormal-planck-exponent-log-sentinel",
            0.5,
            METAL_STATUS_EVALUATED,
            ("planck-exponent-representability", "planck-exponent-subnormal"),
        ),
        (
            "normal-planck-exponent-control",
            2.0,
            METAL_STATUS_EVALUATED,
            (
                "planck-exponent-representability",
                "planck-exponent-normal-control",
                "resolved-positive",
            ),
        ),
    ):
        theta_e = 10.0
        frequency = (
            planck_factor
            * FLOAT32_MIN_NORMAL
            * ME_CGS
            * CL_CGS
            * CL_CGS
            * theta_e
            / HPL_CGS
        )
        fixture = MetalFixture(
            name,
            1.0,
            1.0e-28,
            theta_e,
            1.0,
            frequency,
            expected_status,
            tags,
        )
        if metal_expected_status(*metal_fixture_values(fixture)) != expected_status:
            raise ValidationError(
                f"Planck-exponent representability fixture changed: {name}"
            )
        fixtures.append(fixture)

    # A finite positive hot-domain sample whose Kirchhoff alpha exceeds the
    # binary32 ABI must fail closed.  This is separate from NaN/Inf input
    # rejection and from a valid two-coefficient zero tail.
    overflow_frequency = (
        dexter_nu_critical_hz(1.0e6, 1.0e6, 0.7) * 1.0e4
    )
    overflow_fixture = MetalFixture(
        "finite-positive-alpha-overflow",
        1.0e6,
        1.0e6,
        1.0e6,
        0.7,
        overflow_frequency,
        METAL_STATUS_INVALID,
        ("coefficient-overflow", "finite-positive-overflow-input"),
    )
    if metal_expected_status(
        *metal_fixture_values(overflow_fixture)
    ) != METAL_STATUS_INVALID:
        raise ValidationError("finite positive overflow fixture no longer overflows")
    fixtures.append(overflow_fixture)

    invalid_base = dict(
        electron_density_cm3=1.0e6,
        magnetic_field_gauss=30.0,
        theta_e=10.0,
        sin_pitch=0.7,
        frequency_hz=2.3e11,
        expected_status=METAL_STATUS_INVALID,
        tags=("invalid-input",),
    )
    fixtures.extend(
        [
            MetalFixture("invalid-header-version", **invalid_base, header_version=2),
            MetalFixture("invalid-header-size", **invalid_base, header_size=52),
            MetalFixture("invalid-header-flag", **invalid_base, header_flag=0),
            MetalFixture(
                "invalid-reserved", **invalid_base, spectral_reserved=(1.0, 0.0, 0.0)
            ),
            MetalFixture("negative-density", **{**invalid_base, "electron_density_cm3": -1.0}),
            MetalFixture("negative-field", **{**invalid_base, "magnetic_field_gauss": -1.0}),
            MetalFixture("negative-sin-pitch", **{**invalid_base, "sin_pitch": -0.01}),
            MetalFixture("sin-pitch-above-one", **{**invalid_base, "sin_pitch": 1.01}),
            MetalFixture("zero-frequency", **{**invalid_base, "frequency_hz": 0.0}),
            MetalFixture("negative-frequency", **{**invalid_base, "frequency_hz": -1.0}),
            MetalFixture("nan-density", **{**invalid_base, "electron_density_cm3": math.nan}),
            MetalFixture("inf-field", **{**invalid_base, "magnetic_field_gauss": math.inf}),
            MetalFixture("nan-sin-pitch", **{**invalid_base, "sin_pitch": math.nan}),
            MetalFixture("inf-frequency", **{**invalid_base, "frequency_hz": math.inf}),
        ]
    )

    domain_base = dict(
        electron_density_cm3=1.0e8,
        magnetic_field_gauss=30.0,
        sin_pitch=0.7,
        frequency_hz=2.3e11,
        expected_status=METAL_STATUS_DOMAIN_EXCLUDED,
        tags=("coefficient-domain-excluded",),
    )
    nu_critical = dexter_nu_critical_hz(30.0, 10.0, 0.7)
    fixtures.extend(
        [
            MetalFixture("theta-below-hot-domain", **domain_base, theta_e=0.999),
            MetalFixture("theta-equals-three", **domain_base, theta_e=3.0),
            MetalFixture(
                "nu-below-critical",
                **{
                    **domain_base,
                    "theta_e": 10.0,
                    "frequency_hz": 0.5 * nu_critical,
                },
            ),
            MetalFixture(
                "nu-above-critical",
                1.0e8,
                30.0,
                10.0,
                0.7,
                2.0 * nu_critical,
                METAL_STATUS_EVALUATED,
                ("domain-boundary-above", "resolved-positive"),
            ),
        ]
    )

    nu_mutations = (
        ("nu-pair-half", 1.0e7, 30.0, 10.0, math.sin(0.7), 2.3e11, 0.5),
        ("nu-pair-two", 1.0e8, 10.0, 30.0, math.sin(1.2), 2.3e11, 2.0),
        ("nu-pair-quarter", 1.0e6, 1.0e3, 4.0, math.sin(0.4), 1.0e12, 0.25),
        ("nu-pair-visible", 1.0e9, 100.0, 10.0, math.sin(1.0), 1.0e14, 0.5),
    )
    for pair, ne, magnetic, theta_e, sin_pitch, nu_obs, g_factor in nu_mutations:
        correct = MetalFixture(
            pair + "-emit",
            ne,
            magnetic,
            theta_e,
            sin_pitch,
            nu_obs / g_factor,
            METAL_STATUS_EVALUATED,
            ("nu-emit-correct", pair),
        )
        mutant = replace(
            correct,
            name=pair + "-observer-mutant",
            frequency_hz=nu_obs,
            tags=("nu-observer-mutant", pair),
        )
        for fixture in (correct, mutant):
            if metal_expected_status(*metal_fixture_values(fixture)) != METAL_STATUS_EVALUATED:
                raise ValidationError(f"nu_emit mutation fixture is unresolved: {fixture.name}")
            fixtures.append(fixture)
    return fixtures


def pack_metal_fixture(row: int, fixture: MetalFixture) -> bytes:
    reserved = fixture.spectral_reserved
    return METAL_INPUT.pack(
        fixture.header_version,
        fixture.header_size,
        row,
        fixture.header_flag,
        fixture.electron_density_cm3,
        fixture.magnetic_field_gauss,
        fixture.theta_e,
        fixture.sin_pitch,
        fixture.frequency_hz,
        reserved[0],
        reserved[1],
        reserved[2],
    )


def decode_metal_input(raw: bytes, offset: int) -> dict[str, Any]:
    values = METAL_INPUT.unpack_from(raw, offset)
    return {
        "header": values[:4],
        "plasma": values[4:8],
        "spectral": values[8:12],
    }


def decode_metal_output(raw: bytes, offset: int) -> dict[str, Any]:
    values = METAL_OUTPUT.unpack_from(raw, offset)
    return {"header": values[:4], "coefficients": values[4:8]}


def metal_binary64_reference(
    fixture: MetalFixture, decoded: Mapping[str, Any]
) -> dict[str, Any]:
    header = decoded["header"]
    ne, magnetic, theta_e, sin_pitch = decoded["plasma"]
    frequency, reserved0, reserved1, reserved2 = decoded["spectral"]
    header_ok = (
        header[0] == METAL_INPUT_VERSION
        and header[1] == METAL_INPUT_SIZE
        and header[3] == METAL_INPUT_FLAG_VALID
    )
    finite = all(
        math.isfinite(value)
        for value in (
            ne,
            magnetic,
            theta_e,
            sin_pitch,
            frequency,
            reserved0,
            reserved1,
            reserved2,
        )
    )
    reserved_ok = reserved0 == 0.0 and reserved1 == 0.0 and reserved2 == 0.0
    basic_domain = (
        finite
        and ne >= 0.0
        and magnetic >= 0.0
        and theta_e > 0.0
        and 0.0 <= sin_pitch <= 1.0
        and frequency > 0.0
    )
    if not header_ok or not reserved_ok or not basic_domain:
        return {
            "status": METAL_STATUS_INVALID,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
        }
    if ne == 0.0 or magnetic == 0.0 or sin_pitch == 0.0:
        return {
            "status": METAL_STATUS_EVALUATED,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
        }
    if not theta_e > DEXTER_THETAE_MINIMUM_EXCLUSIVE:
        return {
            "status": METAL_STATUS_DOMAIN_EXCLUDED,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
        }
    nu_critical = dexter_nu_critical_hz(magnetic, theta_e, sin_pitch)
    if not math.isfinite(nu_critical) or nu_critical <= 0.0:
        return {
            "status": METAL_STATUS_INVALID,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
        }
    if not frequency > nu_critical:
        return {
            "status": METAL_STATUS_DOMAIN_EXCLUDED,
            "nuCriticalHz": nu_critical,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
        }
    oracle = dexter_binary64_components(ne, magnetic, theta_e, sin_pitch, frequency)
    classification = binary32_classification(oracle)
    if classification["jNuOverflow"] or classification["alphaNuOverflow"]:
        return {
            "status": METAL_STATUS_INVALID,
            "coefficients": [0.0, 0.0, 0.0, 0.0],
            "overflowLog10": {
                "jNu": oracle["log10JNu"],
                "alphaNu": oracle["log10AlphaNu"],
            },
        }
    j_expected = (
        math.exp(oracle["logJNu"])
        if classification["jNuRepresentableNormal"]
        else 0.0
    )
    alpha_expected = (
        math.exp(oracle["logAlphaNu"])
        if classification["alphaNuRepresentableNormal"]
        else 0.0
    )
    log_source = oracle["logJNu"] - oracle["logAlphaNu"]
    source_expected = (
        math.exp(log_source)
        if (
            alpha_expected > 0.0
            and LOG_FLOAT32_MIN_NORMAL <= log_source <= LOG_FLOAT32_MAX
        )
        else 0.0
    )
    return {
        "status": METAL_STATUS_EVALUATED,
        "nuCriticalHz": nu_critical,
        "coefficients": [
            j_expected,
            alpha_expected,
            source_expected,
            0.0,
        ],
        "oracle": oracle,
        "binary32Classification": classification,
    }


def dispatch_metal_probe(
    runner: Path,
    metallib: Path,
    input_path: Path,
    output_path: Path,
    row_count: int,
    out_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    command = [
        str(runner),
        str(metallib),
        str(input_path),
        str(output_path),
        str(row_count),
    ]
    completed = run_command(
        command, cwd=out_dir, log=out_dir / "metal_dispatch.log"
    )
    raw = output_path.read_bytes()
    if len(raw) != row_count * METAL_OUTPUT_SIZE:
        raise ValidationError(
            f"Metal output bytes {len(raw)} != {row_count * METAL_OUTPUT_SIZE}"
        )
    rows = [
        decode_metal_output(raw, index * METAL_OUTPUT_SIZE)
        for index in range(row_count)
    ]
    try:
        runtime = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ValidationError("Metal runner returned invalid JSON") from exc
    return rows, {
        "command": command,
        "returnCode": completed.returncode,
        "runtime": runtime,
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "outputBytes": len(raw),
    }


def compare_metal_rows(
    fixtures: Sequence[MetalFixture],
    decoded_inputs: Sequence[Mapping[str, Any]],
    references: Sequence[Mapping[str, Any]],
    outputs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if not (
        len(fixtures) == len(decoded_inputs) == len(references) == len(outputs)
    ):
        raise ValidationError("Metal comparison row counts differ")
    rows: list[dict[str, Any]] = []
    max_errors = {"jNu": 0.0, "alphaNu": 0.0, "source": 0.0}
    header_passed = True
    status_passed = True
    non_evaluated_zero_passed = True
    finite_passed = True
    for index, (fixture, decoded, reference, output) in enumerate(
        zip(fixtures, decoded_inputs, references, outputs)
    ):
        header = output["header"]
        coefficients = output["coefficients"]
        header_ok = (
            header[0] == METAL_OUTPUT_VERSION
            and header[1] == METAL_OUTPUT_SIZE
            and header[2] == index
        )
        actual_status = int(header[3])
        expected_status = int(reference["status"])
        # The independent unpacked-input oracle and the fixture constructor
        # must agree before the GPU is scored.
        if expected_status != fixture.expected_status:
            raise ValidationError(
                f"fixture/reference status mismatch for {fixture.name}: "
                f"{fixture.expected_status} != {expected_status}"
            )
        finite = all(math.isfinite(value) for value in coefficients)
        errors = {"jNu": 0.0, "alphaNu": 0.0, "source": 0.0}
        implementation_parity_scored = (
            "broad-extrapolation-diagnostic" not in fixture.tags
        )
        if (
            expected_status == METAL_STATUS_EVALUATED
            and actual_status == METAL_STATUS_EVALUATED
        ):
            expected = reference["coefficients"]
            errors = {
                "jNu": relative_error(coefficients[0], expected[0]),
                "alphaNu": relative_error(coefficients[1], expected[1]),
                "source": relative_error(coefficients[2], expected[2]),
            }
            if implementation_parity_scored:
                for key, error in errors.items():
                    max_errors[key] = max(max_errors[key], error)
        non_evaluated_zero = (
            expected_status == METAL_STATUS_EVALUATED
            or tuple(coefficients) == (0.0, 0.0, 0.0, 0.0)
        )
        header_passed = header_passed and header_ok
        status_passed = status_passed and (actual_status == expected_status)
        non_evaluated_zero_passed = (
            non_evaluated_zero_passed and non_evaluated_zero
        )
        finite_passed = finite_passed and finite
        rows.append(
            {
                "row": index,
                "name": fixture.name,
                "tags": list(fixture.tags),
                "expectedStatus": expected_status,
                "actualStatus": actual_status,
                "header": list(header),
                "coefficients": list(coefficients),
                "relativeError": errors,
                "implementationParityScored": implementation_parity_scored,
                "headerPassed": header_ok,
                "nonEvaluatedOutputZero": non_evaluated_zero,
            }
        )

    resolved_rows = [
        row for row in rows
        if row["expectedStatus"] == METAL_STATUS_EVALUATED
    ]
    excluded_rows = [
        row for row in rows
        if row["expectedStatus"] == METAL_STATUS_DOMAIN_EXCLUDED
    ]
    invalid_rows = [
        row for row in rows if row["expectedStatus"] == METAL_STATUS_INVALID
    ]
    positive_rows = [
        row
        for row in resolved_rows
        if "resolved-positive" in row["tags"]
        or "nu-emit-correct" in row["tags"]
        or "nu-observer-mutant" in row["tags"]
    ]
    analytic_zero_boundary_rows = [
        row for row in resolved_rows if "zero-boundary" in row["tags"]
    ]
    fit_evaluated_rows = [
        row for row in resolved_rows if "zero-boundary" not in row["tags"]
    ]
    broad_extrapolation_rows = [
        row
        for row in resolved_rows
        if "broad-extrapolation-diagnostic" in row["tags"]
    ]
    scored_rows = [
        row for row in resolved_rows if row["implementationParityScored"]
    ]
    coefficient_tolerance = METAL_COEFFICIENT_REL_TOL
    errors_passed = (
        max_errors["jNu"] <= coefficient_tolerance
        and max_errors["alphaNu"] <= coefficient_tolerance
        and max_errors["source"] <= METAL_SOURCE_REL_TOL
    )
    passed = all(
        (
            header_passed,
            status_passed,
            non_evaluated_zero_passed,
            finite_passed,
            errors_passed,
            bool(resolved_rows),
            bool(positive_rows),
        )
    )
    return {
        "passed": passed,
        "rowCount": len(rows),
        "evaluatedRows": len(resolved_rows),
        "fitEvaluatedRows": len(fit_evaluated_rows),
        "analyticExactZeroBoundaryRows": len(analytic_zero_boundary_rows),
        "domainExcludedRows": len(excluded_rows),
        "invalidRows": len(invalid_rows),
        "positiveResolvedRows": len(positive_rows),
        "implementationParityScoredRows": len(scored_rows),
        "broadExtrapolationDiagnosticRows": broad_extrapolation_rows,
        "universalFiniteFloatParityClaimAllowed": False,
        "implementationParityScope": (
            "frozen-row-corpus-and-pinned-production-snapshot-envelope; "
            "not-all-finite-binary32-Dexter-inputs"
        ),
        "headerPassed": header_passed,
        "statusPassed": status_passed,
        "nonEvaluatedOutputZeroPassed": non_evaluated_zero_passed,
        "finiteOutputPassed": finite_passed,
        "coefficientTolerance": coefficient_tolerance,
        "sourceFunctionTolerance": METAL_SOURCE_REL_TOL,
        "sourceFunctionToleranceBasis": (
            "2.1*(per-coefficient-relative-tolerance); first-order quotient "
            "conditioning |delta(j/alpha)| <= |delta_j|+|delta_alpha| plus "
            "one binary32 rounding allowance"
        ),
        "sourceFunctionMutationThreshold": METAL_SOURCE_REL_TOL,
        "sourceFunctionIsProbeDiagnosticOnly": True,
        "maxRelativeError": max_errors,
        "coefficientErrorsPassed": errors_passed,
        "rows": rows,
    }


def validate_nucritical_range_order_mutation(
    snapshot: Path,
    out_dir: Path,
    requested_kernel: str,
    runner: Path,
    input_path: Path,
    fixtures: Sequence[MetalFixture],
    references: Sequence[Mapping[str, Any]],
    baseline_outputs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compile the precise old separated-log choice and require a witness."""

    indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "nucritical-range-order-regression" in fixture.tags
    ]
    if len(indices) != 12:
        raise ValidationError("nu_c range-order mutation requires 12 frozen rows")

    mutant_snapshot = out_dir / "nucritical_range_order_mutant_source/Blackhole"
    shutil.copytree(snapshot, mutant_snapshot)
    mutant_path = mutant_snapshot / "Metal/VolumeTransport/grmhd.metal"
    source = mutant_path.read_text(encoding="utf-8")
    needle = (
        "float logNuCritical = nuCriticalRangeStableConditioned\n"
        "        ? precise::log(nuCriticalHzRangeStable)\n"
        "        : logNuCriticalSeparated;"
    )
    replacement = "float logNuCritical = logNuCriticalSeparated;"
    occurrence_count = source.count(needle)
    if occurrence_count != 1:
        raise ValidationError(
            "nu_c range-order mutation target count changed: "
            f"{occurrence_count}"
        )
    mutant_path.write_text(source.replace(needle, replacement), encoding="utf-8")

    build = compile_probe_metallib(
        mutant_snapshot,
        out_dir,
        requested_kernel,
        build_directory_name="metal_build_nucritical_range_order_mutant",
    )
    output_path = out_dir / "nucritical_range_order_mutant_outputs.bin"
    outputs, dispatch = dispatch_metal_probe(
        runner,
        Path(build["metallib"]),
        input_path,
        output_path,
        len(fixtures),
        out_dir,
    )

    def coefficient_error(actual: float, expected: float) -> float:
        if expected > 0.0:
            return relative_error(actual, expected)
        return 0.0 if actual == 0.0 else math.inf

    rows: list[dict[str, Any]] = []
    for index in indices:
        expected = references[index]["coefficients"]
        baseline = baseline_outputs[index]["coefficients"]
        mutant = outputs[index]["coefficients"]
        baseline_error = max(
            coefficient_error(baseline[0], expected[0]),
            coefficient_error(baseline[1], expected[1]),
        )
        mutant_error = max(
            coefficient_error(mutant[0], expected[0]),
            coefficient_error(mutant[1], expected[1]),
        )
        rows.append(
            {
                "name": fixtures[index].name,
                "baselineMaximumCoefficientRelativeError": baseline_error,
                "mutantMaximumCoefficientRelativeError": mutant_error,
                "baselineWithinTolerance": (
                    baseline_error <= METAL_COEFFICIENT_REL_TOL
                ),
                "mutantExceedsTolerance": (
                    mutant_error > METAL_COEFFICIENT_REL_TOL
                ),
                "mutantStatus": int(outputs[index]["header"][3]),
            }
        )
    baseline_passed = all(row["baselineWithinTolerance"] for row in rows)
    witnesses = [row for row in rows if row["mutantExceedsTolerance"]]
    statuses_preserved = all(
        row["mutantStatus"] == METAL_STATUS_EVALUATED for row in rows
    )
    detected = (
        baseline_passed
        and bool(witnesses)
        and statuses_preserved
        and build["compileReturnCode"] == 0
        and build["linkReturnCode"] == 0
        and dispatch["returnCode"] == 0
    )
    return {
        "passed": detected,
        "mutation": (
            "force-logNuCriticalSeparated-when-range-stable-product-is-conditioned"
        ),
        "replacementCount": occurrence_count,
        "sourcePath": str(mutant_path),
        "sourceSha256": sha256_file(mutant_path),
        "build": build,
        "dispatch": dispatch,
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "baselineRowsWithinTolerance": baseline_passed,
        "mutantStatusesPreserved": statuses_preserved,
        "witnessCount": len(witnesses),
        "maximumMutantCoefficientRelativeError": max(
            row["mutantMaximumCoefficientRelativeError"] for row in rows
        ),
        "rows": rows,
    }


def direct_metal_ipole_comparison(
    external: Mapping[str, Any], metal: Mapping[str, Any]
) -> dict[str, Any]:
    external_by_name = {
        row["case"]["name"]: row for row in external["rows"]
    }
    rows: list[dict[str, Any]] = []
    for metal_row in metal["comparison"]["rows"]:
        name = metal_row["name"]
        if (
            not name.startswith("metal-physical-")
            or metal_row["actualStatus"] != METAL_STATUS_EVALUATED
            or "resolved-normal" not in metal_row["tags"]
        ):
            continue
        external_name = name[len("metal-") :]
        if external_name not in external_by_name:
            raise ValidationError(f"Metal row lacks external IPOLE peer: {name}")
        ipole_j = external_by_name[external_name]["ipole"]["jNuCgs"]
        metal_j = metal_row["coefficients"][0]
        rows.append(
            {
                "metalFixture": name,
                "ipoleFixture": external_name,
                "metalJNuCgs": metal_j,
                "ipoleJNuCgs": ipole_j,
                "relativeError": relative_error(metal_j, ipole_j),
            }
        )
    max_error = max((row["relativeError"] for row in rows), default=math.inf)
    return {
        "passed": bool(rows) and max_error <= METAL_COEFFICIENT_REL_TOL,
        "commonResolvedRows": len(rows),
        "relativeTolerance": METAL_COEFFICIENT_REL_TOL,
        "maxRelativeError": max_error,
        "rows": rows,
    }


def metal_semantic_checks(
    fixtures: Sequence[MetalFixture],
    references: Sequence[Mapping[str, Any]],
    outputs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    underflow_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "underflow-policy" in fixture.tags
    ]
    overflow_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "coefficient-overflow" in fixture.tags
    ]
    invalid_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "invalid-input" in fixture.tags
    ]
    excluded_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "coefficient-domain-excluded" in fixture.tags
    ]
    boundary_indices = [
        index for index, fixture in enumerate(fixtures) if "zero-boundary" in fixture.tags
    ]
    adversarial_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "intermediate-subnormal-adversarial" in fixture.tags
    ]
    nucritical_range_order_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "nucritical-range-order-regression" in fixture.tags
    ]
    planck_representability_indices = [
        index
        for index, fixture in enumerate(fixtures)
        if "planck-exponent-representability" in fixture.tags
    ]
    underflow_policy_rows: list[dict[str, Any]] = []
    for index in underflow_indices:
        classification = references[index]["binary32Classification"]
        coefficient_class = classification["coefficientClass"]
        coefficients = outputs[index]["coefficients"]
        expected_pattern = {
            "both-normal": coefficients[0] > 0.0 and coefficients[1] > 0.0,
            "pure-absorption-tail": (
                coefficients[0] == 0.0 and coefficients[1] > 0.0
            ),
            "pure-emission-tail": (
                coefficients[0] > 0.0 and coefficients[1] == 0.0
            ),
            "both-zero-tail": (
                coefficients[0] == 0.0 and coefficients[1] == 0.0
            ),
        }.get(coefficient_class, False)
        zero_source_when_one_sided = (
            coefficients[2] == 0.0
            if coefficient_class
            in {"pure-absorption-tail", "pure-emission-tail", "both-zero-tail"}
            else True
        )
        row_passed = (
            outputs[index]["header"][3] == METAL_STATUS_EVALUATED
            and expected_pattern
            and zero_source_when_one_sided
        )
        underflow_policy_rows.append(
            {
                "name": fixtures[index].name,
                "class": coefficient_class,
                "coefficients": list(coefficients),
                "evaluated": (
                    outputs[index]["header"][3] == METAL_STATUS_EVALUATED
                ),
                "expectedIndependentZeroPattern": expected_pattern,
                "zeroSourceWhenOneSided": zero_source_when_one_sided,
                "passed": row_passed,
            }
        )
    underflow_policy_passed = bool(underflow_policy_rows) and all(
        row["passed"] for row in underflow_policy_rows
    )
    underflow_classes = {row["class"] for row in underflow_policy_rows}
    underflow_class_coverage = {
        "both-normal",
        "pure-absorption-tail",
        "pure-emission-tail",
        "both-zero-tail",
    }.issubset(underflow_classes)
    overflow_rejected = bool(overflow_indices) and all(
        outputs[index]["header"][3] == METAL_STATUS_INVALID
        and tuple(outputs[index]["coefficients"]) == (0.0, 0.0, 0.0, 0.0)
        for index in overflow_indices
    )
    invalid_rejected = bool(invalid_indices) and all(
        outputs[index]["header"][3] == METAL_STATUS_INVALID
        for index in invalid_indices
    )
    domain_excluded_zero = bool(excluded_indices) and all(
        outputs[index]["header"][3] == METAL_STATUS_DOMAIN_EXCLUDED
        and tuple(outputs[index]["coefficients"]) == (0.0, 0.0, 0.0, 0.0)
        for index in excluded_indices
    )
    boundaries_valid_zero = bool(boundary_indices) and all(
        outputs[index]["header"][3] == METAL_STATUS_EVALUATED
        and tuple(outputs[index]["coefficients"]) == (0.0, 0.0, 0.0, 0.0)
        for index in boundary_indices
    )

    adversarial_rows: list[dict[str, Any]] = []
    for index in adversarial_indices:
        actual = outputs[index]["coefficients"]
        expected = references[index]["coefficients"]
        row_errors = {
            "jNu": relative_error(actual[0], expected[0]),
            "alphaNu": relative_error(actual[1], expected[1]),
        }
        adversarial_rows.append(
            {
                "name": fixtures[index].name,
                "actualJNu": actual[0],
                "expectedLogOracleJNu": expected[0],
                "actualAlphaNu": actual[1],
                "expectedLogOracleAlphaNu": expected[1],
                "relativeError": row_errors,
                "matchesLogOracle": max(row_errors.values())
                <= METAL_COEFFICIENT_REL_TOL,
            }
        )
    exponential_center = next(
        (
            row
            for row in adversarial_rows
            if row["name"] == "subnormal-intermediate-adversarial-center"
        ),
        None,
    )
    planck_partial_center = next(
        (
            row
            for row in adversarial_rows
            if row["name"] == "subnormal-planck-partial-adversarial-center"
        ),
        None,
    )
    combined_transition_rows = [
        row
        for row in adversarial_rows
        if row["name"].startswith("combined-log-transition-adversarial-")
    ]
    combined_transition_neighborhood_passed = (
        len(combined_transition_rows) == 3
        and all(row["matchesLogOracle"] for row in combined_transition_rows)
    )
    extreme_log_rows = [
        row
        for row in adversarial_rows
        if row["name"].startswith("extreme-log-pure-absorption-adversarial-")
    ]
    extreme_log_neighborhood_passed = (
        len(extreme_log_rows) == 3
        and all(row["matchesLogOracle"] for row in extreme_log_rows)
    )
    unsafe_exponential_direct_mutation_detected = bool(
        exponential_center
        and exponential_center["matchesLogOracle"]
        and relative_error(
            exponential_center["actualJNu"], UNSAFE_DIRECT_COUNTEREXAMPLE_J
        )
        >= 0.25
        and relative_error(
            exponential_center["actualAlphaNu"],
            UNSAFE_DIRECT_COUNTEREXAMPLE_ALPHA,
        )
        >= 0.25
    )
    unsafe_planck_partial_mutation_detected = bool(
        planck_partial_center
        and planck_partial_center["matchesLogOracle"]
        and relative_error(
            planck_partial_center["actualAlphaNu"],
            UNSAFE_PLANCK_PARTIAL_COUNTEREXAMPLE_ALPHA,
        )
        >= 0.25
    )
    adversarial_neighborhood_passed = (
        len(adversarial_rows) == 12
        and all(row["matchesLogOracle"] for row in adversarial_rows)
        and unsafe_exponential_direct_mutation_detected
        and unsafe_planck_partial_mutation_detected
        and combined_transition_neighborhood_passed
        and extreme_log_neighborhood_passed
    )

    nucritical_range_order_rows: list[dict[str, Any]] = []
    for index in nucritical_range_order_indices:
        actual = outputs[index]["coefficients"]
        expected = references[index]["coefficients"]
        coefficient_errors = {
            "jNu": (
                relative_error(actual[0], expected[0])
                if expected[0] > 0.0
                else (0.0 if actual[0] == 0.0 else math.inf)
            ),
            "alphaNu": (
                relative_error(actual[1], expected[1])
                if expected[1] > 0.0
                else (0.0 if actual[1] == 0.0 else math.inf)
            ),
        }
        row_passed = (
            outputs[index]["header"][3] == METAL_STATUS_EVALUATED
            and max(coefficient_errors.values()) <= METAL_COEFFICIENT_REL_TOL
        )
        nucritical_range_order_rows.append(
            {
                "name": fixtures[index].name,
                "actualJNu": actual[0],
                "expectedLogOracleJNu": expected[0],
                "actualAlphaNu": actual[1],
                "expectedLogOracleAlphaNu": expected[1],
                "relativeError": coefficient_errors,
                "passed": row_passed,
            }
        )
    nucritical_range_order_regression_passed = (
        len(nucritical_range_order_rows) == 12
        and all(row["passed"] for row in nucritical_range_order_rows)
    )
    planck_representability_rows = [
        {
            "name": fixtures[index].name,
            "expectedStatus": int(references[index]["status"]),
            "actualStatus": int(outputs[index]["header"][3]),
            "coefficients": list(outputs[index]["coefficients"]),
        }
        for index in planck_representability_indices
    ]
    planck_subnormal_row = next(
        (
            row
            for row in planck_representability_rows
            if row["name"] == "subnormal-planck-exponent-log-sentinel"
        ),
        None,
    )
    planck_normal_row = next(
        (
            row
            for row in planck_representability_rows
            if row["name"] == "normal-planck-exponent-control"
        ),
        None,
    )
    planck_exponent_representability_passed = bool(
        len(planck_representability_rows) == 2
        and planck_subnormal_row
        and planck_subnormal_row["expectedStatus"] == METAL_STATUS_EVALUATED
        and planck_subnormal_row["actualStatus"] == METAL_STATUS_EVALUATED
        and planck_subnormal_row["coefficients"][0] > 0.0
        and planck_subnormal_row["coefficients"][1] > 0.0
        and planck_normal_row
        and planck_normal_row["expectedStatus"] == METAL_STATUS_EVALUATED
        and planck_normal_row["actualStatus"] == METAL_STATUS_EVALUATED
        and planck_normal_row["coefficients"][0] > 0.0
        and planck_normal_row["coefficients"][1] > 0.0
    )

    pair_names = sorted(
        {
            tag
            for fixture in fixtures
            for tag in fixture.tags
            if tag.startswith("nu-pair-")
        }
    )
    pair_rows: list[dict[str, Any]] = []
    for pair in pair_names:
        emit_index = next(
            index
            for index, fixture in enumerate(fixtures)
            if pair in fixture.tags and "nu-emit-correct" in fixture.tags
        )
        mutant_index = next(
            index
            for index, fixture in enumerate(fixtures)
            if pair in fixture.tags and "nu-observer-mutant" in fixture.tags
        )
        emit_j = outputs[emit_index]["coefficients"][0]
        mutant_j = outputs[mutant_index]["coefficients"][0]
        separation = relative_error(mutant_j, emit_j)
        each_matches_own_reference = (
            relative_error(emit_j, references[emit_index]["coefficients"][0])
            <= METAL_COEFFICIENT_REL_TOL
            and relative_error(
                mutant_j, references[mutant_index]["coefficients"][0]
            )
            <= METAL_COEFFICIENT_REL_TOL
        )
        pair_rows.append(
            {
                "pair": pair,
                "emitFixture": fixtures[emit_index].name,
                "observerFrequencyMutationFixture": fixtures[mutant_index].name,
                "metalJNuRelativeSeparation": separation,
                "eachMatchesOwnBinary64Reference": each_matches_own_reference,
                "mutationDetected": separation >= 5.0e-2 and each_matches_own_reference,
            }
        )
    nu_emit_mutation_detected = bool(pair_rows) and all(
        row["mutationDetected"] for row in pair_rows
    )
    one_sided_rows = [
        row
        for row in underflow_policy_rows
        if row["class"] in {"pure-absorption-tail", "pure-emission-tail"}
    ]
    mutation_checks = {
        "rejectEveryUnderflowInsteadOfEvaluatingTailDetected": (
            bool(one_sided_rows)
            and all(row["evaluated"] for row in one_sided_rows)
        ),
        "zeroBothWhenOnlyOneCoefficientUnderflowsDetected": (
            bool(one_sided_rows)
            and all(row["expectedIndependentZeroPattern"] for row in one_sided_rows)
        ),
        "acceptFiniteCoefficientOverflowDetected": overflow_rejected,
        "acceptNaNOrInfInputDetected": invalid_rejected,
        "finalCoefficientsOnlyDirectPredicateDetected": (
            unsafe_exponential_direct_mutation_detected
        ),
        "ungatedPlanckPartialProductDetected": (
            unsafe_planck_partial_mutation_detected
        ),
    }
    return {
        "passed": all(
            (
                underflow_policy_passed,
                underflow_class_coverage,
                overflow_rejected,
                invalid_rejected,
                domain_excluded_zero,
                boundaries_valid_zero,
                adversarial_neighborhood_passed,
                nucritical_range_order_regression_passed,
                planck_exponent_representability_passed,
                nu_emit_mutation_detected,
                all(mutation_checks.values()),
            )
        ),
        "underflowRows": len(underflow_indices),
        "underflowPolicyPassed": underflow_policy_passed,
        "underflowClassCoverage": underflow_class_coverage,
        "underflowClasses": sorted(underflow_classes),
        "underflowPolicyRows": underflow_policy_rows,
        "overflowRows": len(overflow_indices),
        "finitePositiveOverflowRejected": overflow_rejected,
        "invalidRows": len(invalid_indices),
        "invalidRejected": invalid_rejected,
        "coefficientDomainExcludedRows": len(excluded_indices),
        "coefficientDomainExcludedAndZero": domain_excluded_zero,
        "zeroBoundariesValidAndZero": boundaries_valid_zero,
        "subnormalIntermediateAdversarialRows": adversarial_rows,
        "subnormalIntermediateNeighborhoodPassed": (
            adversarial_neighborhood_passed
        ),
        "combinedLogTransitionNeighborhoodPassed": (
            combined_transition_neighborhood_passed
        ),
        "extremeLogPureAbsorptionNeighborhoodPassed": (
            extreme_log_neighborhood_passed
        ),
        "nuCriticalRangeOrderRows": nucritical_range_order_rows,
        "nuCriticalRangeOrderRegressionPassed": (
            nucritical_range_order_regression_passed
        ),
        "planckExponentRepresentabilityRows": planck_representability_rows,
        "planckExponentRepresentabilityPassed": (
            planck_exponent_representability_passed
        ),
        "unsafeDirectCounterexample": {
            "jNu": UNSAFE_DIRECT_COUNTEREXAMPLE_J,
            "alphaNu": UNSAFE_DIRECT_COUNTEREXAMPLE_ALPHA,
        },
        "unsafeDirectFinalOnlyPredicateMutationDetected": (
            unsafe_exponential_direct_mutation_detected
        ),
        "unsafePlanckPartialCounterexample": {
            "alphaNu": UNSAFE_PLANCK_PARTIAL_COUNTEREXAMPLE_ALPHA,
        },
        "unsafeUngatedPlanckPartialMutationDetected": (
            unsafe_planck_partial_mutation_detected
        ),
        "nuEmitMutationDetected": nu_emit_mutation_detected,
        "nuEmitMutationCases": pair_rows,
        "mutationChecks": mutation_checks,
    }


def audit_production_nu_emit_binding(volume_source: str) -> dict[str, Any]:
    helper = "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1"
    production_pattern = re.compile(
        re.escape(helper)
        + r"\s*\(\s*neCm3\s*,\s*bGauss\s*,\s*thetae\s*,\s*"
        + r"sinPitch\s*,\s*local\.nuEmit\s*,",
        re.MULTILINE,
    )
    correct_matches = len(production_pattern.findall(volume_source))
    mutated = volume_source.replace("sinPitch, local.nuEmit,", "sinPitch, P.diskNuObsHz,", 1)
    mutated_matches = len(production_pattern.findall(mutated))
    return {
        "passed": correct_matches == 1 and mutated_matches == 0,
        "requiredCall": "physical coefficient helper(..., local.nuEmit, ...)",
        "productionMatches": correct_matches,
        "observerFrequencyStaticMutationMatches": mutated_matches,
        "observerFrequencyStaticMutationDetected": mutated_matches == 0,
    }


def inspect_metal_surface(requested_kernel: str) -> dict[str, Any]:
    if not INTEGRAL_METAL.is_file() or not VOLUME_RT_METAL.is_file():
        raise ValidationError("Metal translation unit or volume_rt.metal is absent")
    volume_source = read_source(VOLUME_RT_METAL)
    grmhd_path = ROOT / "Blackhole/Metal/VolumeTransport/grmhd.metal"
    if not grmhd_path.is_file():
        raise ValidationError("GRMHD volume transport source is absent")
    grmhd_source = grmhd_path.read_text(encoding="utf-8")
    kernel_candidates = sorted(
        set(
            re.findall(
                r"\bkernel\s+void\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
                volume_source,
            )
        )
    )
    relevant_kernels = [
        name
        for name in kernel_candidates
        if "covariant" in name.lower()
        or "synch" in name.lower()
        or "coefficient" in name.lower()
    ]
    helper_candidates = sorted(
        set(
            re.findall(
                r"\b(disk_grmhd_[A-Za-z0-9_]*(?:synch|coeff)[A-Za-z0-9_]*)\s*\(",
                grmhd_source,
                flags=re.IGNORECASE,
            )
        )
    )
    requested_present = bool(requested_kernel) and requested_kernel in kernel_candidates
    kernel_block = (
        extract_braced_block_after_token(
            volume_source, "kernel void rtCovariantThermalSynchrotronProbeV1"
        )
        if METAL_KERNEL in kernel_candidates
        else ""
    )
    helper_token = (
        "static inline uint "
        "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1"
    )
    helper_block = (
        extract_braced_block_after_token(grmhd_source, helper_token)
        if "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1" in helper_candidates
        else ""
    )
    abi_checks = {
        "inputVersion": "RTCovariantThermalSynchProbeInputV1Version = 1u" in volume_source,
        "inputSize": "RTCovariantThermalSynchProbeInputV1ByteSize = 48u" in volume_source,
        "outputVersion": "RTCovariantThermalSynchProbeOutputV1Version = 1u" in volume_source,
        "outputSize": "RTCovariantThermalSynchProbeOutputV1ByteSize = 32u" in volume_source,
        "kernelCallsPhysicalHelper": (
            "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(" in kernel_block
        ),
        "physicalHelperPresent": bool(helper_block),
        "helperUsesTriStateResult": all(
            token in helper_block
            for token in (
                "RTCovariantThermalCoefficientInvalidV1",
                "RTCovariantThermalCoefficientEvaluatedV1",
                "RTCovariantThermalCoefficientDomainExcludedV1",
            )
        ),
        "helperAnalyticZeroBoundarySkipsFitWithoutExclusion": (
            "neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0" in helper_block
            and helper_block.find(
                "neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0"
            )
            < helper_block.find("thetae > RTCovariantDexterThetaeMinimumExclusiveV1")
            and helper_block.find(
                "return RTCovariantThermalCoefficientEvaluatedV1;",
                helper_block.find(
                    "neCm3 == 0.0 || bGauss == 0.0 || sinPitch == 0.0"
                ),
            )
            < helper_block.find("thetae > RTCovariantDexterThetaeMinimumExclusiveV1")
        ),
        "helperHotThetaDomainIsStrict": (
            "thetae > RTCovariantDexterThetaeMinimumExclusiveV1" in helper_block
            and "RTCovariantDexterThetaeMinimumExclusiveV1 = 3.0" in grmhd_source
        ),
        "helperHotFrequencyDomainUsesPhysicalNuCritical": all(
            token in helper_block
            for token in (
                "float logNuCritical",
                "float logPhysicalNuRatio = precise::log(nuHz) - logNuCritical",
                "logPhysicalNuRatio > precise::log(",
                "RTCovariantDexterNuOverNuCriticalMinimumExclusiveV1",
                "float logNuS",
                "float x13Log",
            )
        ),
        "helperDoesNotClampThetaE": (
            "clamp(thetae" not in helper_block
            and "max(thetae" not in helper_block
        ),
        "helperConsumesNoRendererGain": (
            "diskGrmhdEmissionScale" not in helper_block
            and "diskGrmhdAbsorptionScale" not in helper_block
        ),
        "helperDirectPathRequiresConditionedIntermediates": all(
            token in helper_block
            for token in (
                "directIntermediatesConditioned",
                "fitExponential >= minimumNormal",
                "jPrefactor >= minimumNormal",
                "planckNumerator >= minimumNormal",
                "invExpm1 >= minimumNormal",
                "planckSpectralPrefactor >= minimumNormal",
                "bNu >= minimumNormal",
            )
        ),
        "helperRangeStableNuCriticalAvoidsAmplifiedSubnormal": all(
            token in helper_block
            for token in (
                "float nuCriticalScale",
                "float nuCriticalScaledField",
                "float nuCriticalScaledPitch",
                "float nuCriticalScaledTheta",
                "float nuCriticalHzRangeStable",
                "bool nuCriticalRangeStableConditioned",
                "float logNuCriticalSeparated",
                "float logNuCritical = nuCriticalRangeStableConditioned",
                "? precise::log(nuCriticalHzRangeStable)",
                ": logNuCriticalSeparated",
            )
        ),
        "helperLogFallbackAvoidsDirectRangeLoss": all(
            token in helper_block
            for token in (
                "float logNuCritical",
                "float logPlanckX",
                "synchFrequencyArithmeticConditioned",
                "float x13ForCoefficient",
                ": -logX13",
                "1.8899 * x13ForCoefficient",
                "-logPlanckX + precise::log(24.0)",
                "float planckEnergyScale",
                "bool planckXBelowNormal",
                "planckXBelowNormal ? 0.0 : precise::exp(logPlanckX)",
                "float emissivityScale",
                "float absorptionScale",
            )
        ),
    }
    nu_emit_binding = audit_production_nu_emit_binding(volume_source)
    surface_passed = (
        requested_kernel == METAL_KERNEL
        and requested_present
        and all(abi_checks.values())
        and nu_emit_binding["passed"]
    )
    blocker = None if surface_passed else "Metal coefficient symbol/ABI/source binding mismatch"
    return {
        "requestedKernel": requested_kernel or None,
        "requestedKernelPresent": requested_present,
        "candidateKernels": relevant_kernels,
        "candidateCoefficientHelpers": helper_candidates,
        "integralMetalPath": str(INTEGRAL_METAL.relative_to(ROOT)),
        "integralMetalSha256": sha256_file(INTEGRAL_METAL),
        "volumeRTMetalPath": str(VOLUME_RT_METAL.relative_to(ROOT)),
        "volumeRTMetalSha256": sha256_file(VOLUME_RT_METAL),
        "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT_METAL),
        "grmhdTransportPath": str(grmhd_path.relative_to(ROOT)),
        "grmhdTransportSha256": sha256_file(grmhd_path),
        "kernelBlockSha256": sha256_bytes(kernel_block.encode("utf-8")),
        "physicalHelperBlockSha256": sha256_bytes(helper_block.encode("utf-8")),
        "abiChecks": abi_checks,
        "productionNuEmitBinding": nu_emit_binding,
        "surfacePassed": surface_passed,
        "compiled": False,
        "executed": False,
        "passed": False,
        "blocker": blocker,
        "requiredFutureMutations": [
            "evaluate-at-nu-observer-instead-of-nu-emit",
            "reject-representable-one-sided-coefficient-tail",
            "zero-both-coefficients-when-only-one-is-below-FLT_MIN",
            "accept-finite-positive-coefficient-overflow",
            "trust-final-normal-coefficients-after-subnormal-Dexter-exponential",
            "omit-twoHNu-times-nuOverCSquared-partial-product-gate",
            "force-separated-log-nu-critical-despite-conditioned-range-stable-product",
            "accept-invalid-physical-input",
            "replace-strict-Theta_e>3-with-global-Theta_e>=1",
            "remove-nu_emit/nu_c>1-domain-exclusion",
            "classify-literature-domain-exclusion-as-invalid",
        ],
    }


def run_metal_probe(
    requested_kernel: str,
    physical_cases: Sequence[PhysicalCase],
    out_dir: Path,
) -> dict[str, Any]:
    surface = inspect_metal_surface(requested_kernel)
    if not surface["surfacePassed"]:
        return surface
    if METAL_INPUT.size != METAL_INPUT_SIZE or METAL_OUTPUT.size != METAL_OUTPUT_SIZE:
        raise ValidationError(
            f"host Metal ABI mismatch: {METAL_INPUT.size}/{METAL_OUTPUT.size}"
        )
    snapshot, snapshot_manifest = snapshot_metal_sources(out_dir)
    if not snapshot_manifest["contentMatchesRepositoryAtSnapshot"]:
        raise ValidationError("Metal source snapshot differs from repository capture")

    fixtures = build_metal_fixtures(physical_cases)
    input_bytes = b"".join(
        pack_metal_fixture(index, fixture)
        for index, fixture in enumerate(fixtures)
    )
    input_path = out_dir / "rt_covariant_thermal_synchrotron_inputs.bin"
    output_path = out_dir / "rt_covariant_thermal_synchrotron_outputs.bin"
    input_path.write_bytes(input_bytes)
    decoded_inputs = [
        decode_metal_input(input_bytes, index * METAL_INPUT_SIZE)
        for index in range(len(fixtures))
    ]
    references = [
        metal_binary64_reference(fixture, decoded)
        for fixture, decoded in zip(fixtures, decoded_inputs)
    ]
    fixture_rows = [
        {
            "row": index,
            "name": fixture.name,
            "tags": list(fixture.tags),
            "expectedStatus": fixture.expected_status,
        }
        for index, fixture in enumerate(fixtures)
    ]
    fixture_path = out_dir / "rt_covariant_thermal_synchrotron_fixture_manifest.json"
    write_json(fixture_path, fixture_rows)

    runner, runner_provenance = build_metal_runner(out_dir)
    build = compile_probe_metallib(snapshot, out_dir, requested_kernel)
    outputs, dispatch = dispatch_metal_probe(
        runner,
        Path(build["metallib"]),
        input_path,
        output_path,
        len(fixtures),
        out_dir,
    )
    comparison = compare_metal_rows(fixtures, decoded_inputs, references, outputs)
    semantics = metal_semantic_checks(fixtures, references, outputs)
    nucritical_range_order_mutation = validate_nucritical_range_order_mutation(
        snapshot,
        out_dir,
        requested_kernel,
        runner,
        input_path,
        fixtures,
        references,
        outputs,
    )
    source_after = metal_source_manifest()
    repository_stable = source_after == snapshot_manifest["repository"]
    passed = all(
        (
            comparison["passed"],
            semantics["passed"],
            nucritical_range_order_mutation["passed"],
            repository_stable,
            build["compileReturnCode"] == 0,
            build["linkReturnCode"] == 0,
            dispatch["returnCode"] == 0,
        )
    )
    return {
        **surface,
        "compiled": build["compileReturnCode"] == 0 and build["linkReturnCode"] == 0,
        "executed": dispatch["returnCode"] == 0,
        "passed": passed,
        "blocker": None if passed else "Metal compile/readback/semantic/provenance gate failed",
        "inputVersion": METAL_INPUT_VERSION,
        "inputStride": METAL_INPUT_SIZE,
        "outputVersion": METAL_OUTPUT_VERSION,
        "outputStride": METAL_OUTPUT_SIZE,
        "fixtureRows": len(fixtures),
        "fixtureManifest": str(fixture_path),
        "fixtureManifestSha256": sha256_file(fixture_path),
        "inputPath": str(input_path),
        "inputSha256": sha256_file(input_path),
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "runner": runner_provenance,
        "build": build,
        "dispatch": dispatch,
        "comparison": comparison,
        "semanticChecks": semantics,
        "nuCriticalRangeOrderMutation": nucritical_range_order_mutation,
        "sourceSnapshot": snapshot_manifest,
        "repositorySourceStableThroughExecution": repository_stable,
        "repositorySourceAfter": source_after,
    }


def git_output(arguments: Sequence[str]) -> str:
    completed = subprocess.run(
        ["git", *arguments], cwd=str(ROOT), text=True, capture_output=True
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def artifact_record(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def write_markdown_report(path: Path, metrics: Mapping[str, Any]) -> None:
    external = metrics["externalIpoleSymphony"]
    planck = metrics["binary64PlanckKirchhoff"]
    metal = metrics["metalProbe"]
    lines = [
        "# RT-COV-1b Hot-Domain Thermal Synchrotron Coefficient Report",
        "",
        f"Result: **{metrics['status']}**",
        "",
        (
            "The pinned IPOLE Symphony functions and the source-bound Metal "
            "coefficient probe were executed on the same frozen coefficient domain."
            if metal["executed"]
            else "The pinned IPOLE Symphony reference executed, but the required Metal probe did not."
        ),
        "",
        "## Completed reference gates",
        "",
        f"- pinned IPOLE archive/function provenance: `{metrics['sourceProvenancePassed']}`",
        f"- unmodified `maxwell_juettner_dexter_I` and `I_I` executed: `{external['externalIpoleCodeExecuted']}`",
        f"- GSL used: `{external['gslUsed']}`",
        f"- frozen physical grid rows: `{external['gridRows']}`",
        f"- maximum emissivity relative error: `{external['maxRelativeError']['jNu']:.6e}`",
        f"- independent Planck/Kirchhoff gate: `{planck['passed']}`",
        f"- invalid-input gate: `{metrics['invalidInputs']['passed']}`",
        (
            f"- coefficient-domain excluded rows/zero: "
            f"`{metal['semanticChecks']['coefficientDomainExcludedRows']}` / "
            f"`{metal['semanticChecks']['coefficientDomainExcludedAndZero']}`"
            if metal["executed"]
            else "- coefficient-domain exclusion: `NOT EXECUTED`"
        ),
        (
            f"- analytic exact-zero boundaries (fit not evaluated; not excluded): "
            f"`{metal['comparison']['analyticExactZeroBoundaryRows']}` / "
            f"`{metal['semanticChecks']['zeroBoundariesValidAndZero']}`"
            if metal["executed"]
            else "- analytic exact-zero boundaries: `NOT EXECUTED`"
        ),
        f"- binary32 underflow fixtures prepared: `{metrics['underflowContract']['passed']}`",
        (
            f"- Metal representation-boundary rows/classes passed: "
            f"`{metal['semanticChecks']['underflowRows']}` / "
            f"`{metal['semanticChecks']['underflowPolicyPassed']}` / "
            f"`{metal['semanticChecks']['underflowClasses']}`"
            if metal["executed"]
            else "- Metal representation-boundary rows: `NOT EXECUTED`"
        ),
        (
            f"- finite positive coefficient overflow rejected: "
            f"`{metal['semanticChecks']['finitePositiveOverflowRejected']}`"
            if metal["executed"]
            else "- finite positive coefficient overflow: `NOT EXECUTED`"
        ),
        f"- wrong-nu_emit mutation detectable: `{metrics['nuEmitMutation']['passed']}`",
        (
            "- nu_c amplified-subnormal range-order rows/mutation: "
            f"`{len(metal['semanticChecks']['nuCriticalRangeOrderRows'])}` / "
            f"`{metal['semanticChecks']['nuCriticalRangeOrderRegressionPassed']}` / "
            f"`{metal['nuCriticalRangeOrderMutation']['passed']}`"
            if metal["executed"]
            else "- nu_c range-order regression/mutation: `NOT EXECUTED`"
        ),
        "",
        "## Blocking Metal gate",
        "",
        f"- requested kernel: `{metal['requestedKernel']}`",
        f"- compiled: `{metal['compiled']}`",
        f"- executed: `{metal['executed']}`",
        f"- passed: `{metal['passed']}`",
        f"- blocker: {metal['blocker']}",
        (
            f"- Metal maximum j/alpha/source relative errors: "
            f"`{metal['comparison']['maxRelativeError']}`"
            if metal["executed"]
            else "- Metal coefficient comparison: `NOT EXECUTED`"
        ),
        (
            f"- direct Metal versus pinned IPOLE common rows/max error: "
            f"`{metal['directIpoleComparison']['commonResolvedRows']}` / "
            f"`{metal['directIpoleComparison']['maxRelativeError']:.6e}`"
            if metal["executed"]
            else "- direct Metal versus pinned IPOLE comparison: `NOT EXECUTED`"
        ),
        "",
        "## Scope boundary",
        "",
        "This run does not validate a production renderer, a GRMHD image, polarized",
        "transfer, Faraday coefficients, or absolute observed flux. The direct Dexter",
        "Stokes-I fit is an external hot-electron coefficient reference only. Its declared",
        "literature domain is strict Theta_e>3 and nu_emit/nu_c>1, with nu_c excluding",
        "the pinned implementation's +1 Hz numerical floor. Scientific promotion remains",
        "false outside this scalar hot-domain coefficient subdomain. The analytic ne=0,",
        "B=0, or sin(theta_B)=0 boundary returns successful exact zero without invoking",
        "the fit and is not counted as a coefficient or magnetization exclusion. A passing probe",
        "does not prove production ray/image convergence or external snapshot equality.",
        "The FLT_MIN rule is a coefficient-representation contract only. A one-sided",
        "helper result can still fail closed later if the scalar transfer forms a positive",
        "emission increment below its own representable range; these targeted rows are not",
        "claimed as production-transfer successes. The locked common-camera recovery uses",
        "the separately checked both-zero coefficient tail, so it enters the scalar step as",
        "exact j=alpha=0 rather than relying on a lost positive increment.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    private_tmp = Path("/private/tmp").resolve()
    if not out_dir.is_relative_to(private_tmp):
        raise ValidationError("--out-dir must remain under /private/tmp")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ipole = read_pinned_ipole(args.ipole_archive.resolve())
    cases = build_grid()
    external, harness_provenance = run_ipole_harness(
        ipole, cases, out_dir, args.compiler
    )
    planck_kirchhoff = validate_planck_kirchhoff(cases)
    invalid_inputs = validate_invalid_inputs()
    underflow = validate_underflow_contract(cases)
    nu_emit_mutation = validate_nu_emit_mutation()
    metal = run_metal_probe(args.metal_kernel, cases, out_dir)
    if metal["executed"]:
        direct_ipole = direct_metal_ipole_comparison(external, metal)
        metal["directIpoleComparison"] = direct_ipole
        metal["passed"] = bool(metal["passed"] and direct_ipole["passed"])
        if not direct_ipole["passed"]:
            metal["blocker"] = "direct Metal-versus-pinned-IPOLE coefficient gate failed"

    final_archive_hash = sha256_file(args.ipole_archive.resolve())
    ipole["archiveSha256Final"] = final_archive_hash
    ipole["archiveStableThroughExecution"] = (
        final_archive_hash == ipole["archiveSha256Before"] == IPOLE_ARCHIVE_SHA256
    )

    source_provenance_passed = bool(
        ipole["archiveStable"]
        and ipole["archiveStableThroughExecution"]
        and ipole["referencePin"]["commit"] == IPOLE_COMMIT
        and ipole["referencePin"]["archiveSha256"] == IPOLE_ARCHIVE_SHA256
        and ipole["extractedSha256"]["maxwellJuettnerDexterI"]
        == IPOLE_DEXTER_I_SHA256
        and ipole["extractedSha256"]["I_I"] == IPOLE_I_I_SHA256
    )
    external_scope_passed = all(
        (
            source_provenance_passed,
            external["passed"],
            planck_kirchhoff["passed"],
            invalid_inputs["passed"],
            underflow["passed"],
            nu_emit_mutation["passed"],
        )
    )
    passed = external_scope_passed and metal["passed"]
    status = (
        "PASS-SCOPED-RT-COV-1B-HOT-DOMAIN-THERMAL-COEFFICIENT-METAL"
        if passed
        else (
            "FAIL-RT-COV-1B-THERMAL-COEFFICIENT-METAL"
            if metal["executed"]
            else "PARTIAL-EXTERNAL-ORACLE-ONLY-METAL-NOT-EXECUTED"
        )
    )
    blockers = [] if metal["passed"] else [metal["blocker"]]

    metrics = {
        "schemaVersion": "gargantua-rt-covariant-thermal-synchrotron-v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": status,
        "passed": passed,
        "externalScopePassed": external_scope_passed,
        "sourceProvenancePassed": source_provenance_passed,
        "scientificPromotion": False,
        "productionRenderActivated": False,
        "absoluteFluxClaimAllowed": False,
        "coefficientModel": "pinned-ipole-symphony-dexter-thermal-stokes-I",
        "coefficientApplicability": "hot-electron-domain-benchmark-only",
        "coefficientDomain": {
            "thetaE": "Theta_e>3-strict",
            "frequency": "nu_emit/nu_c>1-strict",
            "nuCriticalDefinition": (
                "nu_c=(3/2)*(e*B/(2*pi*m_e*c))*sin(theta_B)*Theta_e^2"
            ),
            "pinnedEvaluationFrequency": "nu_s=nu_c+1-Hz",
            "outsideDomain": "j_nu=alpha_nu=0;coefficient-domain-excluded-not-invalid",
            "analyticExactZeroBoundary": (
                "n_e=0-or-B=0-or-sin(theta_B)=0;fit-not-evaluated;"
                "successful-zero;not-counted-as-exclusion"
            ),
        },
        "coefficientFrame": "local-fluid-comoving-orthonormal",
        "frequencySemantics": "evaluate-at-nu_emit=nu_observer/g",
        "coefficientRepresentationPolicy": {
            "normalFloor": "FLT_MIN-per-coefficient",
            "belowNormal": "exact-zero-independently-for-j_nu-and-alpha_nu",
            "overflow": "fail-closed-no-clamp",
            "subnormalPlanckExponent": (
                "retain-log-leading-term-and-use-zero-only-for-unrepresentable-"
                "small-x-polynomial-correction"
            ),
            "scope": "coefficient-helper-only-not-production-transfer-success",
            "downstreamScalarUnderflow": "remains-fail-closed",
            "commonCameraWitness": "both-zero-tail-j=alpha=0",
            "implementationParityToleranceScope": (
                "fixed-frozen-row-corpus-and-pinned-production-snapshot-envelope"
            ),
            "universalFiniteFloatParityClaimAllowed": False,
            "broadFloat32Extrapolation": (
                "four-frozen-centers-plus-simultaneous-one-ULP-neighbors-are-"
                "coefficient-gated;universal-all-finite-float-claim-remains-false"
            ),
        },
        "physicalFitSystematic": {
            "dexterAppendixAStatement": (
                "I_I analytic fit approximately one-percent for all x; comparison "
                "with full Symphony coefficients approximately twenty-percent for "
                "parameters of interest Theta_e>3 and nu/nu_c,D>1"
            ),
            "separateFromBinary32ImplementationParity": True,
        },
        "units": {
            "electronDensity": "cm^-3",
            "magneticField": "gauss",
            "thetaE": "dimensionless kT_e/(m_e c^2)",
            "pitch": "radian",
            "frequency": "Hz",
            "jNu": "erg s^-1 cm^-3 sr^-1 Hz^-1",
            "alphaNu": "cm^-1",
        },
        "sourceProvenance": {
            key: value
            for key, value in ipole.items()
            if key
            not in {
                "dexterFunction",
                "iiFunction",
                "parametersStruct",
                "requiredMacros",
            }
        },
        "externalIpoleSymphony": external,
        "harnessProvenance": harness_provenance,
        "binary64PlanckKirchhoff": planck_kirchhoff,
        "invalidInputs": invalid_inputs,
        "underflowContract": underflow,
        "nuEmitMutation": nu_emit_mutation,
        "metalProbe": metal,
        "blockers": blockers,
        "scopeClaims": {
            "pinnedExternalFunctionsCompiledAndExecuted": True,
            "fullIpoleExecutableBuiltOrExecuted": False,
            "gslUsed": external["gslUsed"],
            "metalCoefficientProbeCompiled": metal["compiled"],
            "metalCoefficientProbeExecuted": metal["executed"],
            "metalCoefficientProbePassed": metal["passed"],
            "productionRendererExecuted": False,
            "grmhdSnapshotOrImageExecuted": False,
            "polarizationOrFaradayValidated": False,
        },
    }

    metrics_path = out_dir / "rt_covariant_thermal_synchrotron_report.json"
    write_json(metrics_path, metrics)
    markdown_path = out_dir / "RT_COV_1B_THERMAL_SYNCHROTRON_REPORT.md"
    write_markdown_report(markdown_path, metrics)

    script_path = Path(__file__).resolve()
    diff = subprocess.run(
        ["git", "diff", "--binary", "--", str(script_path.relative_to(ROOT))],
        cwd=str(ROOT),
        capture_output=True,
    )
    artifacts = [
        artifact_record(metrics_path),
        artifact_record(markdown_path),
        artifact_record(Path(harness_provenance["harnessSourcePath"])),
        artifact_record(Path(harness_provenance["binaryPath"])),
        artifact_record(Path(harness_provenance["inputPath"])),
        artifact_record(Path(harness_provenance["outputPath"])),
    ]
    if metal["executed"]:
        artifacts.extend(
            [
                artifact_record(Path(metal["inputPath"])),
                artifact_record(Path(metal["outputPath"])),
                artifact_record(Path(metal["fixtureManifest"])),
                artifact_record(Path(metal["runner"]["source"])),
                artifact_record(Path(metal["runner"]["binary"])),
                artifact_record(Path(metal["build"]["air"])),
                artifact_record(Path(metal["build"]["metallib"])),
                artifact_record(
                    Path(metal["nuCriticalRangeOrderMutation"]["sourcePath"])
                ),
                artifact_record(
                    Path(metal["nuCriticalRangeOrderMutation"]["outputPath"])
                ),
                artifact_record(
                    Path(
                        metal["nuCriticalRangeOrderMutation"]["build"]["air"]
                    )
                ),
                artifact_record(
                    Path(
                        metal["nuCriticalRangeOrderMutation"]["build"]["metallib"]
                    )
                ),
            ]
        )
    manifest = {
        "schemaVersion": "gargantua-rt-covariant-thermal-synchrotron-artifacts-v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": status,
        "passed": passed,
        "project": {
            "root": str(ROOT),
            "gitHead": git_output(["rev-parse", "HEAD"]),
            "gitStatusSha256": sha256_bytes(
                git_output(["status", "--short"]).encode("utf-8")
            ),
            "validatorPath": str(script_path.relative_to(ROOT)),
            "validatorSha256": sha256_file(script_path),
            "validatorDiffSha256": sha256_bytes(diff.stdout),
            "referenceValidatorPath": str(REFERENCE_VALIDATOR.relative_to(ROOT)),
            "referenceValidatorSha256": sha256_file(REFERENCE_VALIDATOR),
        },
        "runtime": {
            "python": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cwd": os.getcwd(),
        },
        "ipole": {
            "url": IPOLE_URL,
            "commit": IPOLE_COMMIT,
            "archivePath": ipole["archivePath"],
            "archiveSha256": ipole["archiveSha256Final"],
            "archiveStableThroughExecution": ipole["archiveStableThroughExecution"],
            "members": ipole["members"],
            "memberSha256": ipole["memberSha256"],
            "extractedSha256": ipole["extractedSha256"],
        },
        "metal": metal,
        "artifacts": artifacts,
        "artifactSetSha256": canonical_sha256(artifacts),
        "scopeClaims": metrics["scopeClaims"],
    }
    manifest_path = out_dir / "rt_covariant_thermal_synchrotron_manifest.json"
    write_json(manifest_path, manifest)

    summary = {
        "status": status,
        "passed": passed,
        "externalScopePassed": external_scope_passed,
        "externalIpoleRows": external["gridRows"],
        "externalIpoleJNuMaxRelativeError": external["maxRelativeError"]["jNu"],
        "metalKernel": metal["requestedKernel"],
        "metalProbeExecuted": metal["executed"],
        "metalProbePassed": metal["passed"],
        "blockers": blockers,
        "metrics": str(metrics_path),
        "manifest": str(manifest_path),
        "markdown": str(markdown_path),
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
