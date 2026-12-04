#!/usr/bin/env python3
"""Validate RT-COV-1b Kerr dense output on the production Metal helper.

The strict covariant volume lane samples an accepted Kerr DP5(4) step at
interior affine locations.  Linear interpolation of canonical endpoint states
does not remain on the null Hamiltonian surface, so this gate compares the
exact production cubic-Hermite helper with a direct fractional DP5(4) trial.

The validator snapshots the complete current ``integral.metal`` translation
unit, compiles it with safe/precise floating-point flags, dispatches a frozen
strong-field/retrograde/raw-phi corpus on Metal, and executes a compile-time
linear-chord mutation plus invalid-input cases.  It uses only Python's standard
library.  Its claim is deliberately narrow: dense-output mechanics and the
shared local covariant-state evaluation, not an independent geodesic-code,
absolute-flux, or image-level validation.
"""

from __future__ import annotations

from metal_trace_source import read_source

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
from typing import Any, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole/integral.metal"
METAL_ROOT = ROOT / "Blackhole/Metal"
VOLUME_RT = METAL_ROOT / "volume_rt.metal"
GRMHD = METAL_ROOT / "VolumeTransport/grmhd.metal"
DEFAULT_OUT = Path("/private/tmp/bh_rt_covariant_dense_output")

KERNEL = "rtCovariantKerrDenseOutputProbeV1"
SELECTOR_KERNEL = "rtCovariantKerrDenseSelectorProbeV1"
INPUT_VERSION = 1
INPUT_SIZE = 96
OUTPUT_VERSION = 1
OUTPUT_SIZE = 224
SELECTOR_OUTPUT_VERSION = 1
SELECTOR_OUTPUT_SIZE = 144
SELECTOR_EXECUTION_MARKER = 0x44534C31
INPUT_FLAG_VALID = 1
INPUT = struct.Struct("<4I20f")
OUTPUT = struct.Struct("<8I48f")
SELECTOR_OUTPUT = struct.Struct("<12I24f")
PROBE_MACRO = "BH_ENABLE_RT_COVARIANT_DENSE_OUTPUT_PROBE"
MUTATION_MACRO = "BH_RT_COVARIANT_DENSE_MUTATE_LINEAR"
DISABLE_CARTER_MACRO = "BH_RT_COVARIANT_DENSE_MUTATE_DISABLE_CARTER"
PERTURB_CARTER_Q_MACRO = "BH_RT_COVARIANT_DENSE_MUTATE_CARTER_Q"
DIRECT_ERROR_MACRO = "BH_RT_COVARIANT_DENSE_MUTATE_DIRECT_ERROR"
DIAGNOSTIC_CARTER_MACRO = "BH_ENABLE_RT_COVARIANT_DENSE_CARTER_DIAGNOSTIC"
STRICT_NULL_TOLERANCE = 8.0e-5
SELECTOR_EMBEDDED_TOLERANCE = 1.0e-5


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 8 else {
    die("usage: runner METALLIB KERNEL INPUT OUTPUT COUNT INPUT_STRIDE OUTPUT_STRIDE")
}
guard let count = Int(CommandLine.arguments[5]), count > 0,
      let inputStride = Int(CommandLine.arguments[6]), inputStride > 0,
      let outputStride = Int(CommandLine.arguments[7]), outputStride > 0 else {
    die("invalid row count")
}
let kernelName = CommandLine.arguments[2]
let inputURL = URL(fileURLWithPath: CommandLine.arguments[3])
let outputURL = URL(fileURLWithPath: CommandLine.arguments[4])
let input = try Data(contentsOf: inputURL)
guard input.count == count * inputStride else {
    die("input ABI mismatch: \(input.count) != \(count * inputStride)")
}
guard let device = MTLCreateSystemDefaultDevice(),
      let queue = device.makeCommandQueue() else {
    die("Metal device unavailable")
}
let library = try device.makeLibrary(
    URL: URL(fileURLWithPath: CommandLine.arguments[1])
)
guard let function = library.makeFunction(
    name: kernelName
) else {
    die("\(kernelName) is absent")
}
let pipeline = try device.makeComputePipelineState(function: function)
let bytes = [UInt8](input)
guard let inputBuffer = device.makeBuffer(
          bytes: bytes, length: bytes.count, options: .storageModeShared
      ),
      let outputBuffer = device.makeBuffer(
          length: count * outputStride, options: .storageModeShared
      ),
      let command = queue.makeCommandBuffer(),
      let encoder = command.makeComputeCommandEncoder() else {
    die("Metal allocation failed")
}
memset(outputBuffer.contents(), 0, count * outputStride)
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
try Data(bytes: outputBuffer.contents(), count: count * outputStride).write(to: outputURL)
let payload: [String: Any] = [
    "device": device.name,
    "registryID": String(device.registryID),
    "rows": count,
    "kernel": kernelName,
    "inputStride": inputStride,
    "outputStride": outputStride,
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
    """A hard ABI, compilation, runtime, or provenance failure."""


@dataclass(frozen=True)
class Fixture:
    name: str
    r: float
    theta: float
    spin: float
    q_t: float
    q_phi: float
    p_r: float
    p_theta: float
    phi: float
    h_geom: float
    fraction: float
    beta: tuple[float, float, float]
    q_obs: float = 1.0
    nu_obs_hz: float = 2.30e11
    null_tolerance: float = 1.0e-3
    # Selector-only launch invariant.  None keeps ordinary synthetic rows on
    # the historical local-state fallback; captured production witnesses must
    # provide the actual launch Carter Q so the probe executes the same gates
    # as the renderer.
    carter_q: float | None = None
    header_version: int = INPUT_VERSION
    header_size: int = INPUT_SIZE
    header_flag: int = INPUT_FLAG_VALID


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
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


def git_output(arguments: Sequence[str]) -> str:
    completed = subprocess.run(
        ["git", *arguments], cwd=ROOT, text=True, capture_output=True
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def run(
    command: Sequence[str], *, cwd: Path, log: Path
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
    if completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def source_manifest() -> dict[str, Any]:
    paths = [INTEGRAL, *sorted(path for path in METAL_ROOT.rglob("*") if path.is_file())]
    rows = [
        {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in paths
    ]
    return {"files": rows, "aggregateSha256": canonical_sha256(rows)}


def snapshot_sources(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    repository = source_manifest()
    snapshot_root = out_dir / "source_snapshot"
    snapshot = snapshot_root / "Blackhole"
    snapshot.mkdir(parents=True, exist_ok=True)
    shutil.copy2(INTEGRAL, snapshot / "integral.metal")
    shutil.copytree(METAL_ROOT, snapshot / "Metal")
    rows = [
        {
            "path": str(path.relative_to(snapshot_root)),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(snapshot.rglob("*"))
        if path.is_file()
    ]
    repository_map = {
        row["path"]: (row["sha256"], row["bytes"])
        for row in repository["files"]
    }
    snapshot_map = {
        row["path"]: (row["sha256"], row["bytes"])
        for row in rows
    }
    return snapshot, {
        "repository": repository,
        "files": rows,
        "snapshotAggregateSha256": canonical_sha256(rows),
        "contentMatchesRepositoryAtSnapshot": snapshot_map == repository_map,
        "integralSha256": sha256_file(snapshot / "integral.metal"),
        "volumeRTSha256": sha256_file(snapshot / "Metal/volume_rt.metal"),
        "grmhdSha256": sha256_file(snapshot / "Metal/VolumeTransport/grmhd.metal"),
    }


def build_physical_fixtures() -> list[Fixture]:
    # Canonical momenta are frozen binary32-conditioned null roots.  The
    # kernel independently recomputes endpoint RHS and full/fractional DP5.
    bases = [
        ("repro_strong", 2.65, 1.12448275, 0.70, 0.97696543,
         3.82377911, -3.09554839, 0.75, 0.0, (0.08, 0.12, -0.04)),
        ("prograde_inner", 2.05, 1.35, 0.90, 1.0,
         2.10, -6.85724020, -0.35, 1.10, (0.12, 0.18, 0.03)),
        ("retrograde_inner", 2.45, 1.0, -0.80, 1.0,
         -1.40, -4.06663942, 0.55, -2.40, (-0.08, -0.16, 0.05)),
        ("moderate", 6.0, 1.20, 0.60, 1.0,
         2.0, -1.43989289, 0.30, 0.70, (0.04, 0.20, -0.02)),
        ("phi_unwrapped", 3.20, 1.45, 0.80, 1.0,
         2.70, -2.38894343, -0.20, 6.2825, (0.06, 0.14, 0.01)),
        ("outer", 12.0, 0.90, -0.50, 1.0,
         0.80, -1.19432223, 0.40, -5.90, (-0.03, 0.10, 0.02)),
    ]
    rows: list[Fixture] = []
    for values in bases:
        name, r, theta, spin, q_t, q_phi, p_r, p_theta, phi, beta = values
        for h_geom in (0.02, 0.01, 0.005):
            rows.append(
                Fixture(
                    name=f"{name}_h{h_geom:g}",
                    r=r,
                    theta=theta,
                    spin=spin,
                    q_t=q_t,
                    q_phi=q_phi,
                    p_r=p_r,
                    p_theta=p_theta,
                    phi=phi,
                    h_geom=h_geom,
                    fraction=0.5,
                    beta=beta,
                )
            )
    return rows


def build_reason7_invariant_fixtures() -> list[Fixture]:
    """Exact production witnesses that require separated invariants.

    These are not synthetic off-shell rows.  They are the accepted parent
    states captured before three frozen v10 16x16 reason-7 failures at a=0.5
    and the v11c h/M=0.005 floor witness at a=0.7.  Hermite and fractional
    DP5 both exceed the unchanged 8e-5 local null cap; the
    invariant-conditioned representation must pass all of its independent
    gates or fail closed.
    """
    rows = (
        (
            "reason7_pixel_8_8",
            1.866763949394226,
            0.7515170574188232,
            0.9989995956420898,
            0.3654642105102539,
            -3058.134033203125,
            1.6563353538513184,
            2.763207197189331,
            0.5,
        ),
        (
            "reason7_pixel_9_8",
            1.8668640851974487,
            2.3246848583221436,
            0.9989995956420898,
            1.0963857173919678,
            -2942.3046875,
            3.6402900218963623,
            14.194537162780762,
            0.5,
        ),
        (
            "reason7_pixel_8_9",
            1.8671320676803589,
            2.281466484069824,
            0.9989995956420898,
            0.36546188592910767,
            -2039.477294921875,
            3.90771746635437,
            15.263021469116211,
            0.5,
        ),
        (
            "reason7_floor_h0005_pixel_11_9",
            1.7152408361434937,
            1.8758385181427002,
            0.9501322507858276,
            5.084379196166992,
            -4343.37646484375,
            -0.00243054935708642,
            2.5230419635772705,
            0.7,
        ),
    )
    return [
        Fixture(
            name=name,
            r=r,
            theta=theta,
            spin=spin,
            q_t=q_t,
            q_phi=q_phi,
            p_r=p_r,
            p_theta=p_theta,
            phi=0.0,
            h_geom=6.24999984211172e-06,
            fraction=0.5,
            beta=(0.0, 0.0, 0.0),
            q_obs=1.0,
            nu_obs_hz=2.30e11,
            null_tolerance=STRICT_NULL_TOLERANCE,
            carter_q=carter_q,
        )
        for (
            name, r, theta, q_t, q_phi, p_r, p_theta, carter_q, spin
        ) in rows
    ]


def build_invalid_fixtures(base: Fixture) -> list[Fixture]:
    return [
        replace(base, name="bad-header", header_version=2),
        replace(base, name="bad-size", header_size=92),
        replace(base, name="bad-flag", header_flag=0),
        replace(base, name="zero-h", h_geom=0.0),
        replace(base, name="zero-f", fraction=0.0),
        replace(base, name="unit-spin", spin=1.0),
        replace(base, name="bad-null-tol", null_tolerance=2.0e-3),
        replace(base, name="superluminal-beta", beta=(1.01, 0.0, 0.0)),
        replace(base, name="off-null-canonical", p_r=base.p_r * 1.05),
    ]


def pack_fixture(row_id: int, fixture: Fixture) -> bytes:
    return INPUT.pack(
        fixture.header_version,
        fixture.header_size,
        row_id,
        fixture.header_flag,
        0.0,
        fixture.r,
        fixture.theta,
        fixture.phi,
        fixture.p_r,
        fixture.p_theta,
        fixture.spin,
        fixture.h_geom,
        fixture.q_t,
        fixture.q_phi,
        fixture.q_obs,
        fixture.nu_obs_hz,
        *fixture.beta,
        fixture.null_tolerance,
        fixture.fraction,
        0.0,
        0.0,
        0.0,
    )


def pack_selector_fixture(row_id: int, fixture: Fixture) -> bytes:
    has_launch_carter_q = fixture.carter_q is not None
    launch_carter_q = float(fixture.carter_q or 0.0)
    return INPUT.pack(
        fixture.header_version,
        fixture.header_size,
        row_id,
        fixture.header_flag,
        0.0,
        fixture.r,
        fixture.theta,
        fixture.phi,
        fixture.p_r,
        fixture.p_theta,
        fixture.spin,
        fixture.h_geom,
        fixture.q_t,
        fixture.q_phi,
        fixture.q_obs,
        fixture.nu_obs_hz,
        *fixture.beta,
        fixture.null_tolerance,
        fixture.fraction,
        SELECTOR_EMBEDDED_TOLERANCE,
        launch_carter_q,
        1.0 if has_launch_carter_q else 0.0,
    )


def decode_output(raw: bytes, offset: int) -> dict[str, Any]:
    values = OUTPUT.unpack_from(raw, offset)
    integers = list(values[:8])
    floats = list(values[8:])
    names = (
        "endpoint",
        "hermiteX",
        "hermitePNull",
        "directX",
        "directPNull",
        "linearX",
        "linearPNull",
        "hermiteLocal",
        "directLocal",
        "linearLocal",
        "stateError",
        "localError",
    )
    row: dict[str, Any] = {
        "header": integers[:4],
        "status": integers[4:8],
    }
    for index, name in enumerate(names):
        row[name] = floats[4 * index : 4 * index + 4]
    return row


def decode_selector_output(raw: bytes, offset: int) -> dict[str, Any]:
    values = SELECTOR_OUTPUT.unpack_from(raw, offset)
    integers = list(values[:12])
    floats = list(values[12:])
    names = (
        "endpoint",
        "methodNull",
        "selectedPNull",
        "replayPNull",
        "diagnostics0",
        "diagnostics1",
    )
    row: dict[str, Any] = {
        "header": integers[:4],
        "selection": integers[4:8],
        "replay": integers[8:12],
    }
    for index, name in enumerate(names):
        row[name] = floats[4 * index : 4 * index + 4]
    return row


def write_fixture_artifacts(
    out_dir: Path,
    physical: Sequence[Fixture],
    invalid: Sequence[Fixture],
) -> tuple[Path, Path, Path, Path]:
    physical_input = out_dir / "physical_inputs.bin"
    invalid_input = out_dir / "invalid_inputs.bin"
    physical_input.write_bytes(
        b"".join(pack_fixture(index, row) for index, row in enumerate(physical))
    )
    invalid_input.write_bytes(
        b"".join(pack_fixture(index, row) for index, row in enumerate(invalid))
    )
    physical_json = out_dir / "physical_rows.json"
    invalid_json = out_dir / "invalid_rows.json"
    physical_json.write_text(
        json.dumps(
            [fixture.__dict__ for fixture in physical],
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )
    invalid_json.write_text(
        json.dumps(
            [fixture.__dict__ for fixture in invalid],
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )
    return physical_input, invalid_input, physical_json, invalid_json


def compile_metallib(
    snapshot: Path,
    out_dir: Path,
    label: str,
    *,
    macros: Sequence[str] = (),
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
        f"-D{PROBE_MACRO}=1",
    ]
    command.extend(f"-D{macro}=1" for macro in macros)
    command.extend(
        ["-I", str(snapshot), "-c", str(snapshot / "integral.metal"), "-o", str(air)]
    )
    compiled = run(command, cwd=out_dir, log=build / f"{label}_metal.log")
    link = [
        "xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(metallib)
    ]
    linked = run(link, cwd=out_dir, log=build / f"{label}_metallib.log")
    return {
        "label": label,
        "mutationMacros": list(macros),
        "safePrecise": True,
        "compileCommand": command,
        "compileReturnCode": compiled.returncode,
        "linkCommand": link,
        "linkReturnCode": linked.returncode,
        "air": str(air),
        "airSha256": sha256_file(air),
        "metallib": str(metallib),
        "metallibSha256": sha256_file(metallib),
    }


def build_runner(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    source = out_dir / "rt_covariant_dense_output_runner.swift"
    binary = out_dir / "rt_covariant_dense_output_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    sdk_result = run(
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
    completed = run(command, cwd=out_dir, log=out_dir / "swift_compile.log")
    return binary, {
        "source": str(source),
        "sourceSha256": sha256_file(source),
        "binary": str(binary),
        "binarySha256": sha256_file(binary),
        "sdk": sdk,
        "command": command,
        "returnCode": completed.returncode,
    }


def dispatch(
    runner: Path,
    metallib: Path,
    input_path: Path,
    output_path: Path,
    count: int,
    label: str,
    out_dir: Path,
    *,
    kernel: str = KERNEL,
    output_size: int = OUTPUT_SIZE,
    decoder: Any = decode_output,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    command = [
        str(runner), str(metallib), kernel, str(input_path),
        str(output_path), str(count), str(INPUT_SIZE), str(output_size),
    ]
    completed = run(command, cwd=out_dir, log=out_dir / f"dispatch_{label}.log")
    raw = output_path.read_bytes()
    if len(raw) != count * output_size:
        raise ValidationError(
            f"{label}: output bytes {len(raw)} != {count * output_size}"
        )
    try:
        runtime = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise ValidationError(f"{label}: runner returned invalid JSON") from error
    return [
        decoder(raw, index * output_size) for index in range(count)
    ], {
        "command": command,
        "returnCode": completed.returncode,
        "runtime": runtime,
        "output": str(output_path),
        "outputSha256": sha256_file(output_path),
        "outputBytes": len(raw),
    }


def max_field(rows: Sequence[Mapping[str, Any]], field: str, component: int) -> float:
    return max(abs(row[field][component]) for row in rows)


def max_candidate_difference(
    normal: Sequence[Mapping[str, Any]], mutant: Sequence[Mapping[str, Any]]
) -> float:
    differences: list[float] = []
    for reference, changed in zip(normal, mutant):
        differences.extend(
            abs(changed["hermiteX"][index] - reference["linearX"][index])
            for index in range(4)
        )
        differences.extend(
            abs(changed["hermitePNull"][index] - reference["linearPNull"][index])
            for index in range(4)
        )
        differences.extend(
            abs(changed["hermiteLocal"][index] - reference["linearLocal"][index])
            for index in range(4)
        )
    return max(differences)


def analyze(
    fixtures: Sequence[Fixture],
    normal: Sequence[Mapping[str, Any]],
    mutant: Sequence[Mapping[str, Any]],
    invalid_fixtures: Sequence[Fixture],
    invalid: Sequence[Mapping[str, Any]],
    normal_build: Mapping[str, Any],
    mutant_build: Mapping[str, Any],
    source_text: str,
) -> dict[str, Any]:
    if not (len(fixtures) == len(normal) == len(mutant)):
        raise ValidationError("physical output row count mismatch")
    if len(invalid_fixtures) != len(invalid):
        raise ValidationError("invalid output row count mismatch")

    maxima = {
        "hermiteVsDirectState": {
            "absR": max_field(normal, "stateError", 0),
            "absTheta": max_field(normal, "stateError", 1),
            "wrappedAbsPhi": max_field(normal, "stateError", 2),
            "absPr": max_field(normal, "stateError", 3),
        },
        "hermiteVsDirectLocal": {
            "absPtheta": max_field(normal, "localError", 0),
            "absQFluid": max_field(normal, "localError", 1),
            "absG": max_field(normal, "localError", 2),
            "relativeNuEmit": max_field(normal, "localError", 3),
        },
        "hermiteNull": {
            "BL": max_field(normal, "hermitePNull", 2),
            "KS": max_field(normal, "hermitePNull", 3),
        },
        "directNull": {
            "BL": max_field(normal, "directPNull", 2),
            "KS": max_field(normal, "directPNull", 3),
        },
        "linearNull": {
            "BL": max_field(normal, "linearPNull", 2),
            "KS": max_field(normal, "linearPNull", 3),
        },
        "linearMutantNull": {
            "BL": max_field(mutant, "hermitePNull", 2),
            "KS": max_field(mutant, "hermitePNull", 3),
        },
        "linearMutantStateError": {
            "absR": max_field(mutant, "stateError", 0),
            "absTheta": max_field(mutant, "stateError", 1),
            "wrappedAbsPhi": max_field(mutant, "stateError", 2),
            "absPr": max_field(mutant, "stateError", 3),
        },
        "linearMutantLocalError": {
            "absPtheta": max_field(mutant, "localError", 0),
            "absQFluid": max_field(mutant, "localError", 1),
            "absG": max_field(mutant, "localError", 2),
            "relativeNuEmit": max_field(mutant, "localError", 3),
        },
    }

    by_name = {fixture.name: index for index, fixture in enumerate(fixtures)}
    witness_index = by_name["repro_strong_h0.02"]
    witness_normal = normal[witness_index]
    witness_mutant = mutant[witness_index]
    runtime_witness = {
        "fixture": fixtures[witness_index].name,
        "strictNullTolerance": STRICT_NULL_TOLERANCE,
        "hermiteBLNull": witness_normal["hermitePNull"][2],
        "hermiteKSNull": witness_normal["hermitePNull"][3],
        "linearBLNull": witness_normal["linearPNull"][2],
        "linearKSNull": witness_normal["linearPNull"][3],
        "mutantCandidateBLNull": witness_mutant["hermitePNull"][2],
    }

    phi_indices = [
        index for index, fixture in enumerate(fixtures)
        if fixture.name.startswith("phi_unwrapped_")
    ]
    phi_witness = {
        "rows": sum(normal[index]["directX"][3] > 2.0 * math.pi for index in phi_indices),
        "maxRawDirectPhi": max(normal[index]["directX"][3] for index in phi_indices),
        "maxRawHermitePhi": max(normal[index]["hermiteX"][3] for index in phi_indices),
        "maxWrappedError": max(normal[index]["stateError"][2] for index in phi_indices),
    }

    ladders: list[dict[str, Any]] = []
    for base in ("repro_strong", "prograde_inner", "retrograde_inner",
                 "moderate", "phi_unwrapped", "outer"):
        values = [
            normal[by_name[f"{base}_h{h:g}"]]["linearPNull"][2]
            for h in (0.02, 0.01, 0.005)
        ]
        ladders.append({
            "base": base,
            "blNull": values,
            "ratios": [
                values[0] / max(values[1], 1.0e-30),
                values[1] / max(values[2], 1.0e-30),
            ],
        })

    invalid_rows = [
        {
            "name": fixture.name,
            "headerValid": row["header"][3],
            "status": row["status"],
        }
        for fixture, row in zip(invalid_fixtures, invalid)
    ]
    mutation_candidate_error = max_candidate_difference(normal, mutant)
    all_physical_valid = all(
        row["header"][:2] == [OUTPUT_VERSION, OUTPUT_SIZE]
        and row["header"][2] == index
        and row["header"][3] == 1
        and row["status"] == [0, 0, 0, 0]
        for index, row in enumerate(normal)
    )
    all_invalid_fail_closed = all(
        row["header"][3] == 0 for row in invalid
    )
    h_ladder = sorted({fixture.h_geom for fixture in fixtures}) == [0.005, 0.01, 0.02]
    selected_second_order = all(
        3.0 <= ratio <= 5.5
        for ladder in ladders
        if ladder["base"] != "outer"
        for ratio in ladder["ratios"]
    )
    checks = {
        "inputABI96Bytes": INPUT.size == INPUT_SIZE,
        "outputABI224Bytes": OUTPUT.size == OUTPUT_SIZE,
        "allPhysicalRowsValid": all_physical_valid,
        "hermiteStateVsFractionalDP5Bounded": (
            maxima["hermiteVsDirectState"]["absR"] <= 2.0e-6
            and maxima["hermiteVsDirectState"]["absTheta"] <= 3.0e-7
            and maxima["hermiteVsDirectState"]["wrappedAbsPhi"] <= 2.0e-6
            and maxima["hermiteVsDirectState"]["absPr"] <= 1.0e-5
        ),
        "hermiteLocalTransferVsFractionalDP5Bounded": (
            maxima["hermiteVsDirectLocal"]["absPtheta"] <= 1.0e-6
            and maxima["hermiteVsDirectLocal"]["absQFluid"] <= 1.0e-5
            and maxima["hermiteVsDirectLocal"]["absG"] <= 1.0e-6
            and maxima["hermiteVsDirectLocal"]["relativeNuEmit"] <= 2.0e-6
        ),
        "hermiteBLAndKSNullBounded": (
            maxima["hermiteNull"]["BL"] <= 2.0e-6
            and maxima["hermiteNull"]["KS"] <= 2.0e-6
        ),
        "directBLAndKSNullBounded": (
            maxima["directNull"]["BL"] <= 1.0e-6
            and maxima["directNull"]["KS"] <= 1.0e-6
        ),
        "invalidAndIllConditionedRowsFailClosed": all_invalid_fail_closed,
        "linearChordMutationDetected": (
            mutation_candidate_error <= 1.0e-7
            and runtime_witness["linearBLNull"] > STRICT_NULL_TOLERANCE
            and runtime_witness["hermiteBLNull"] < STRICT_NULL_TOLERANCE
            and maxima["linearMutantNull"]["BL"] > 100.0 * maxima["hermiteNull"]["BL"]
        ),
        "mutantMetallibDistinct": (
            normal_build["metallibSha256"] != mutant_build["metallibSha256"]
        ),
        "threeLevelHLadderPresent": h_ladder,
        "linearChordSecondOrderWitness": selected_second_order,
        "rawPhiUnwrappedAndWrappedErrorBounded": (
            phi_witness["rows"] >= 1
            and phi_witness["maxRawHermitePhi"] > 2.0 * math.pi
            and phi_witness["maxWrappedError"] <= 2.0e-6
        ),
        "runtimeRegressionWitnessRecovered": (
            runtime_witness["linearBLNull"] > STRICT_NULL_TOLERANCE
            and runtime_witness["hermiteBLNull"] < STRICT_NULL_TOLERANCE
            and abs(
                runtime_witness["mutantCandidateBLNull"]
                - runtime_witness["linearBLNull"]
            ) <= 1.0e-7
        ),
        "linearMutationIsCompileTimeOnly": (
            f"defined({MUTATION_MACRO})" in source_text
            and f"({MUTATION_MACRO})" in source_text
        ),
        "productionUsesSharedDenseHelper": (
            source_text.count("rt_covariant_kerr_hermite_state_v1(") >= 3
        ),
        "productionUsesAcceptedRawEndpoints": (
            "prevState, trial, a, rayConstants" in source_text
            and "hUsed * massLen, candidateObsDir" in source_text
            and "rawWorldPos = conv(rawRadiusMeters, trial.theta, trial.phi)" in source_text
        ),
        "sourceIndependentDensePreflightBeforeTextureSampling": (
            "Validate every dense canonical node before consulting texture support"
            in source_text
            and source_text.index(
                "Validate every dense canonical node before consulting texture support"
            ) < source_text.index(
                "uint nativeStatus = rt_covariant_native_harm_sample_v1("
            )
        ),
        "denseCanonicalRetryIsTransactionalAndTolerancePreserving": all(
            token in source_text
            for token in (
                "RTCovariantSegmentFailureDenseCanonical = 7u",
                "RTCovariantSegmentFailureEndpointCanonical = 18u",
                "float nullTolerance = rt_covariant_kerr_null_tolerance_v1(P)",
                "return 1.5e-3;",
                "scaledNullResidual > trace_kerr_geodesic_scaled_null_cap_v1()",
                "endpointNull0 > geodesicEndpointNullCap",
                "endpointNull1 > geodesicEndpointNullCap",
                "CollisionInfo candidateInfo = info",
                "hStep = max(hMin, 0.5 * hUsed)",
                "volumeFailureReason ==",
                "RTCovariantSegmentFailureDenseCanonical &&",
                "info = candidateInfo",
            )
        ),
        "denseRepresentationsAreSourceIndependentAndSelectionStable": all(
            token in source_text
            for token in (
                "rt_covariant_kerr_dense_candidate_v1(",
                "rt_covariant_kerr_select_dense_state_v1(",
                "RTCovariantDenseMethodFractionalDP5",
                "RTCovariantDenseMethodCarterSeparated",
                "rt_covariant_kerr_carter_separated_state_v1(",
                "diagnostics.directEmbeddedError <= embeddedTolerance",
                "diagnostics.qInvariantRelativeDrift >",
                "diagnostics.radialPotentialRelativeDrift >",
                "diagnostics.separatedCorrection >",
                "float denseErrorTolerance = max(P.kerrTol, 1.0e-6)",
                "uint directDenseMask = 0u",
                "uint invariantSeparatedDenseMask = 0u",
                "directDenseMask |= (1u << uint(i))",
                "invariantSeparatedDenseMask |= (1u << uint(i))",
                "selectionDiagnostics.separatedCorrection",
                "A.invariantSeparatedDenseSamples +=",
            )
        ) and source_text.index("uint directDenseMask = 0u") < source_text.index(
            "uint nativeStatus = rt_covariant_native_harm_sample_v1("
        ),
        "metricTermL1NullNormalization": (
            "float qScale = max(abs(qTermT) + abs(qTermTPhi) + abs(qTermR)" in source_text
            and "float qKSScale = max(abs(qKSTermT) + abs(qKSTermTR)" in source_text
        ),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "maxima": maxima,
        "runtimeRegressionWitness": runtime_witness,
        "phiUnwrapWitness": phi_witness,
        "linearChordSecondOrderWitness": ladders,
        "invalidRows": invalid_rows,
        "mutationCandidateMaxAbsDifferenceFromNormalLinear": mutation_candidate_error,
    }


def artifact(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def tool_identity(out_dir: Path) -> dict[str, Any]:
    commands = {
        "metal": ["xcrun", "-sdk", "macosx", "metal", "--version"],
        "metallib": ["xcrun", "-sdk", "macosx", "metallib", "--version"],
        "swiftc": ["xcrun", "swiftc", "--version"],
    }
    result: dict[str, Any] = {}
    for name, command in commands.items():
        completed = run(command, cwd=out_dir, log=out_dir / f"tool_{name}.log")
        result[name] = {
            "command": command,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }
    return result


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.expanduser().resolve()
    if out_dir == Path("/private/tmp") or Path("/private/tmp") not in out_dir.parents:
        raise ValidationError("--out-dir must be a child of /private/tmp")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    if INPUT.size != INPUT_SIZE or OUTPUT.size != OUTPUT_SIZE:
        raise ValidationError(
            f"host ABI mismatch: input={INPUT.size}, output={OUTPUT.size}"
        )
    for required in (INTEGRAL, METAL_ROOT, VOLUME_RT, GRMHD):
        if not required.exists():
            raise ValidationError(f"required source is absent: {required}")

    snapshot, snapshot_manifest = snapshot_sources(out_dir)
    snapshot_volume = snapshot / "Metal/volume_rt.metal"
    source_text = read_source(snapshot_volume)
    physical = build_physical_fixtures()
    invalid = build_invalid_fixtures(physical[0])
    physical_input, invalid_input, physical_json, invalid_json = (
        write_fixture_artifacts(out_dir, physical, invalid)
    )
    runner, runner_provenance = build_runner(out_dir)
    normal_build = compile_metallib(
        snapshot, out_dir, "normal", macros=(DIAGNOSTIC_CARTER_MACRO,)
    )
    mutant_build = compile_metallib(
        snapshot, out_dir, "linear_mutant",
        macros=(DIAGNOSTIC_CARTER_MACRO, MUTATION_MACRO),
    )
    carter_disabled_build = compile_metallib(
        snapshot, out_dir, "carter_disabled",
        macros=(DIAGNOSTIC_CARTER_MACRO, DISABLE_CARTER_MACRO),
    )
    carter_q_build = compile_metallib(
        snapshot, out_dir, "carter_q_perturbed",
        macros=(DIAGNOSTIC_CARTER_MACRO, PERTURB_CARTER_Q_MACRO),
    )
    direct_error_build = compile_metallib(
        snapshot, out_dir, "direct_error",
        macros=(DIAGNOSTIC_CARTER_MACRO, DIRECT_ERROR_MACRO),
    )

    normal_output = out_dir / "normal.bin"
    mutant_output = out_dir / "linear_mutant.bin"
    invalid_output = out_dir / "invalid.bin"
    normal_rows, normal_dispatch = dispatch(
        runner, Path(normal_build["metallib"]), physical_input,
        normal_output, len(physical), "normal", out_dir
    )
    mutant_rows, mutant_dispatch = dispatch(
        runner, Path(mutant_build["metallib"]), physical_input,
        mutant_output, len(physical), "linear_mutant", out_dir
    )
    invalid_rows, invalid_dispatch = dispatch(
        runner, Path(normal_build["metallib"]), invalid_input,
        invalid_output, len(invalid), "invalid", out_dir
    )

    ordinary_selector_fixtures = [
        replace(row, null_tolerance=STRICT_NULL_TOLERANCE)
        for row in physical
    ]
    reason7_selector_fixtures = build_reason7_invariant_fixtures()
    selector_fixtures = (
        ordinary_selector_fixtures + reason7_selector_fixtures
    )
    selector_input = out_dir / "selector_inputs.bin"
    selector_input.write_bytes(b"".join(
        pack_selector_fixture(index, row)
        for index, row in enumerate(selector_fixtures)
    ))
    selector_dispatches: dict[str, Any] = {}
    selector_rows_by_label: dict[str, list[dict[str, Any]]] = {}
    selector_builds = {
        "normal": normal_build,
        "carterDisabled": carter_disabled_build,
        "carterQPerturbed": carter_q_build,
        "directError": direct_error_build,
    }
    for label, build in selector_builds.items():
        output = out_dir / f"selector_{label}.bin"
        rows, dispatched = dispatch(
            runner, Path(build["metallib"]), selector_input, output,
            len(selector_fixtures), f"selector_{label}", out_dir,
            kernel=SELECTOR_KERNEL,
            output_size=SELECTOR_OUTPUT_SIZE,
            decoder=decode_selector_output,
        )
        selector_rows_by_label[label] = rows
        selector_dispatches[label] = dispatched

    analysis = analyze(
        physical, normal_rows, mutant_rows, invalid, invalid_rows,
        normal_build, mutant_build, source_text
    )
    source_after = source_manifest()
    source_stable = (
        source_after["aggregateSha256"]
        == snapshot_manifest["repository"]["aggregateSha256"]
    )
    checks = dict(analysis["checks"])
    selector_normal = selector_rows_by_label["normal"]
    selector_marker_count = sum(
        row["selection"][2] == SELECTOR_EXECUTION_MARKER
        for row in selector_normal
    )
    selector_carter_count = sum(
        row["selection"][3] == 1 and row["selection"][1] == 2
        for row in selector_normal
    )
    selector_direct_count = sum(
        row["selection"][3] == 1 and row["selection"][1] == 1
        for row in selector_normal
    )
    selector_valid_count = sum(row["selection"][3] == 1 for row in selector_normal)
    ordinary_selector_count = len(ordinary_selector_fixtures)
    reason7_normal = selector_normal[ordinary_selector_count:]
    reason7_carter_disabled = selector_rows_by_label[
        "carterDisabled"
    ][ordinary_selector_count:]
    reason7_carter_q_perturbed = selector_rows_by_label[
        "carterQPerturbed"
    ][ordinary_selector_count:]
    reason7_direct_error = selector_rows_by_label[
        "directError"
    ][ordinary_selector_count:]
    ordinary_carter_mutations_isolated = (
        selector_normal[:ordinary_selector_count]
        == selector_rows_by_label["carterDisabled"][:ordinary_selector_count]
        == selector_rows_by_label["carterQPerturbed"][:ordinary_selector_count]
    )
    checks.update({
        "fullCurrentIntegralMetalCompiled": normal_build["compileReturnCode"] == 0,
        "safePreciseFlags": (
            "-fno-fast-math" in normal_build["compileCommand"]
            and "-ffp-contract=off" in normal_build["compileCommand"]
        ),
        "actualMetalDispatchCompleted": (
            normal_dispatch["returnCode"] == 0
            and mutant_dispatch["returnCode"] == 0
            and invalid_dispatch["returnCode"] == 0
            and all(item["returnCode"] == 0 for item in selector_dispatches.values())
        ),
        "compiledSnapshotMatchesRepository": snapshot_manifest[
            "contentMatchesRepositoryAtSnapshot"
        ],
        "sourceSnapshotStableThroughRun": source_stable,
        "productionRendererExecutedByThisProbeIsFalse": True,
        "independentExternalGeodesicCodeExecutedIsFalse": True,
        "sharedStrictSelectorExecutedAtRuntime": (
            selector_marker_count == len(selector_normal)
        ),
        "invariantSeparatedSelectedOnlyForFrozenReason7Witnesses": (
            selector_carter_count == len(reason7_selector_fixtures)
            and all(
                row["selection"][3] == 1
                and row["selection"][1] == 2
                and row["selectedPNull"][2] <= STRICT_NULL_TOLERANCE
                and row["selectedPNull"][3] <= STRICT_NULL_TOLERANCE
                and 0.0 < row["diagnostics0"][2]
                <= row["diagnostics0"][3]
                and row["diagnostics1"][0] <= row["diagnostics0"][3]
                and row["diagnostics1"][1] <= row["diagnostics0"][3]
                for row in reason7_normal
            )
            and all(
                row["selection"][1] != 2
                for row in selector_normal[:ordinary_selector_count]
            )
        ),
        "invariantMutationsCannotAffectOrdinarySelection": (
            ordinary_carter_mutations_isolated
        ),
        "invariantDisableMutationFailsReason7Closed": all(
            row["selection"][3] == 0
            for row in reason7_carter_disabled
        ),
        "invariantQMutationFailsReason7Closed": all(
            row["selection"][3] == 0
            for row in reason7_carter_q_perturbed
        ),
        "directEmbeddedErrorMutationFailsReason7Closed": all(
            row["selection"][3] == 0
            for row in reason7_direct_error
        ),
        "strictSelectorReplayIsBitExact": all(
            row["selection"][3] == 0 or
            (row["replay"][0] == 1 and row["replay"][3] == 1)
            for row in selector_normal
        ),
    })
    passed = all(checks.values())
    status = (
        "PASS-SCOPED-RT-COV-1B-DENSE-METAL"
        if passed else "FAIL-RT-COV-1B-DENSE-METAL"
    )

    tracked_diff = subprocess.run(
        [
            "git", "diff", "--binary", "HEAD", "--",
            "Blackhole/integral.metal", "Blackhole/Metal",
            "scripts/validate_rt_covariant_dense_output.py",
        ],
        cwd=ROOT,
        capture_output=True,
    ).stdout
    report: dict[str, Any] = {
        "schema": "rtCovariantKerrDenseOutputMetalReportV2",
        "status": status,
        "passed": passed,
        "scope": {
            "claim": (
                "dense-output mechanics and local covariant-state equality only; "
                "not absolute flux or external-code promotion"
            ),
            "comparison": (
                "Metal cubic Hermite dense state versus direct fractional "
                "production DP5(4) trial, plus exact captured reason-7 nodes "
                "using the independently gated Kerr invariant representation"
            ),
            "productionHelperExecutedByProbe": (
                selector_marker_count == len(selector_normal)
            ),
            "productionRendererExecutedByThisProbe": False,
            "independentExternalGeodesicCodeExecuted": False,
            "strictProductionCarterReconstructionEnabled": True,
        },
        "corpus": {
            "baseCases": 6,
            "physicalRows": len(physical),
            "invalidRows": len(invalid),
            "capturedReason7Rows": len(reason7_selector_fixtures),
            "hGeom": [0.02, 0.01, 0.005],
            "fraction": 0.5,
            "includesRetrograde": True,
            "includesRawPhiCrossing": True,
            "includesRuntimeRegressionLikeStrongField": True,
        },
        "checks": checks,
        "maxima": analysis["maxima"],
        "runtimeRegressionWitness": analysis["runtimeRegressionWitness"],
        "phiUnwrapWitness": analysis["phiUnwrapWitness"],
        "linearChordSecondOrderWitness": analysis[
            "linearChordSecondOrderWitness"
        ],
        "invalidRows": analysis["invalidRows"],
        "mutationCandidateMaxAbsDifferenceFromNormalLinear": analysis[
            "mutationCandidateMaxAbsDifferenceFromNormalLinear"
        ],
        "strictSelector": {
            "runtimeRows": len(selector_normal),
            "helperExecutionMarkerCount": selector_marker_count,
            "validCount": selector_valid_count,
            "hermiteSelectedCount": (
                selector_valid_count
                - selector_direct_count
                - selector_carter_count
            ),
            "directDP5SelectedCount": selector_direct_count,
            "actualCarterSelectedCount": selector_carter_count,
            "ordinaryRowsInvariantMutationOutputsBitExact": (
                ordinary_carter_mutations_isolated
            ),
            "capturedReason7Rows": [
                {
                    "name": fixture.name,
                    "selection": row["selection"],
                    "selectedPNull": row["selectedPNull"],
                    "diagnostics0": row["diagnostics0"],
                    "diagnostics1": row["diagnostics1"],
                }
                for fixture, row in zip(
                    reason7_selector_fixtures, reason7_normal
                )
            ],
            "directEmbeddedErrorMutationExercised": selector_direct_count > 0,
            "unresolvedRows": [
                {
                    "name": fixture.name,
                    "failureReason": row["selection"][0],
                    "selectedMethod": row["selection"][1],
                    "methodNull": row["methodNull"],
                    "diagnostics0": row["diagnostics0"],
                }
                for fixture, row in zip(selector_fixtures, selector_normal)
                if row["selection"][3] == 0
            ],
        },
        "source": {
            "files": snapshot_manifest["files"],
            "snapshotAggregateSha256": snapshot_manifest[
                "snapshotAggregateSha256"
            ],
            "integralSha256": snapshot_manifest["integralSha256"],
            "volumeRTSha256": snapshot_manifest["volumeRTSha256"],
            "grmhdSha256": snapshot_manifest["grmhdSha256"],
        },
        "provenance": {
            "createdUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "command": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
            "projectRoot": str(ROOT),
            "gitCommit": git_output(["rev-parse", "HEAD"]),
            "gitBranch": git_output(["branch", "--show-current"]),
            "validator": str(Path(__file__).resolve()),
            "validatorSha256": sha256_file(Path(__file__).resolve()),
            "scopedTrackedDiffSha256": sha256_bytes(tracked_diff),
            "normalBuild": normal_build,
            "linearMutantBuild": mutant_build,
            "carterDisabledBuild": carter_disabled_build,
            "carterQPerturbedBuild": carter_q_build,
            "directEmbeddedErrorBuild": direct_error_build,
            "runner": runner_provenance,
            "dispatch": {
                "normal": normal_dispatch,
                "linearMutant": mutant_dispatch,
                "invalid": invalid_dispatch,
                "strictSelector": selector_dispatches,
            },
            "toolchains": tool_identity(out_dir),
            "runtime": {
                "python": sys.version,
                "platform": platform.platform(),
                "machine": platform.machine(),
            },
        },
    }

    evidence_paths = [
        physical_input,
        invalid_input,
        selector_input,
        physical_json,
        invalid_json,
        normal_output,
        mutant_output,
        invalid_output,
        *(Path(item["output"]) for item in selector_dispatches.values()),
        Path(normal_build["air"]),
        Path(normal_build["metallib"]),
        Path(mutant_build["air"]),
        Path(mutant_build["metallib"]),
        Path(carter_disabled_build["air"]),
        Path(carter_disabled_build["metallib"]),
        Path(carter_q_build["air"]),
        Path(carter_q_build["metallib"]),
        Path(direct_error_build["air"]),
        Path(direct_error_build["metallib"]),
        Path(runner_provenance["source"]),
        Path(runner_provenance["binary"]),
    ]
    report["artifacts"] = {
        path.name: {"sha256": sha256_file(path), "bytes": path.stat().st_size}
        for path in evidence_paths
    }
    report_path = out_dir / "rt_covariant_dense_output_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "schema": "rtCovariantKerrDenseOutputMetalManifestV2",
        "status": status,
        "passed": passed,
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "sourceSnapshotAggregateSha256": snapshot_manifest[
            "snapshotAggregateSha256"
        ],
        "integralSha256": snapshot_manifest["integralSha256"],
        "volumeRTSha256": snapshot_manifest["volumeRTSha256"],
        "normalMetallibSha256": normal_build["metallibSha256"],
        "linearMutantMetallibSha256": mutant_build["metallibSha256"],
        "normalOutputSha256": normal_dispatch["outputSha256"],
        "linearMutantOutputSha256": mutant_dispatch["outputSha256"],
        "invalidOutputSha256": invalid_dispatch["outputSha256"],
        "strictSelectorNormalOutputSha256": selector_dispatches[
            "normal"
        ]["outputSha256"],
        "scopeClaims": report["scope"],
        "artifacts": [artifact(path) for path in evidence_paths],
    }
    manifest_path = out_dir / "rt_covariant_dense_output_manifest.json"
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
        "sourceSnapshotAggregateSha256": snapshot_manifest[
            "snapshotAggregateSha256"
        ],
        "normalMetallibSha256": normal_build["metallibSha256"],
        "linearMutantMetallibSha256": mutant_build["metallibSha256"],
        "maxima": analysis["maxima"],
        "failedChecks": [name for name, value in checks.items() if not value],
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
