#!/usr/bin/env python3
"""Compare production precise-Release Metal Kerr rays with pinned grtrans.

The corpus and all tolerances below are declared before any new external event
is parsed.  grtrans/geokerr is executed unmodified at the pinned revision.  The
project side dispatches ``traceKerrReferenceCorpusV2`` from the Xcode-produced
Release ``default.metallib``; it does not use a CPU mirror of the production
integrator. Pinned geokerr alone propagates infinity to the predeclared first
valid ``standard=1, uout=1e-3`` checkpoint. Metal and geokerr are compared from
that common finite canonical state to direct first-equatorial crossings at
``a=0.9, mu=0.5``. This never promotes infinity-to-checkpoint propagation,
images, spectra, critical curves, signed spin, polar cameras, or GRRT.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_production_grtrans_ray_equality")
DEFAULT_DERIVED_ON = Path("/private/tmp/BlackholeDD_geo2_hook_on")
DEFAULT_DERIVED_OFF = Path("/private/tmp/BlackholeDD_geo2_hook_off")
DEFAULT_REFERENCE = Path("/private/tmp/grtrans_external_c76cb11/source")
REFERENCE_KERNEL_MACRO = "BH_ENABLE_KERR_REFERENCE_KERNEL"
REFERENCE_KERNEL_NAME = "traceKerrReferenceCorpusV2"
REFERENCE_HOOK_FUNCTION_NAMES = sorted((
    "traceKerrRayConstantsPhase1AdapterV1",
    REFERENCE_KERNEL_NAME,
    "traceKerrSignedLaunchV1V3",
))

_EXT_PATH = ROOT / "scripts" / "benchmark_grtrans_external_probe.py"
_EXT_SPEC = importlib.util.spec_from_file_location("grtrans_probe", _EXT_PATH)
if _EXT_SPEC is None or _EXT_SPEC.loader is None:
    raise RuntimeError(f"cannot import {_EXT_PATH}")
ext = importlib.util.module_from_spec(_EXT_SPEC)
_EXT_SPEC.loader.exec_module(ext)


# Predeclared corpus rule (do not edit in response to benchmark output):
#   1. retain frozen selected pixel 89;
#   2. add the exact +/-8.4375 M midpoint in each quadrant of the frozen
#      16x16 [-15,15]^2 screen.
# The four controls have impact parameter 11.9324 M and lie outside the
# deliberately conservative 4 <= hypot(alpha,beta) <= 7 separatrix audit band.
CORPUS: tuple[tuple[int, float, float, str], ...] = (
    (89, -4.6875, 0.9375, "frozen-selected"),
    (52, -8.4375, -8.4375, "outer-quadrant"),
    (61, -8.4375, 8.4375, "outer-quadrant"),
    (196, 8.4375, -8.4375, "outer-quadrant"),
    (205, 8.4375, 8.4375, "outer-quadrant"),
)
SEPARATRIX_IMPACT_BAND_M = (4.0, 7.0)

# Three predeclared production refinements.  The initial step is allowed to
# grow by the production controller to 2h.  The 40000 accepted-step limit and
# 12x rejection guard are production limits, not benchmark-specific repairs.
LEVELS: tuple[tuple[str, float, float], ...] = (
    ("coarse", 4.0, 1.0e-4),
    ("medium", 2.0, 2.5e-5),
    ("fine", 1.0, 6.25e-6),
)
MAX_STEPS = 40000
CHECKPOINT_UOUT = 1.0e-3
CHECKPOINT_NUP = 4096

# Ordinary-render hook-isolation fixtures.  The Schwarzschild smoke keeps a
# large rcp=100 source support, so the production terminal surface is
# 3*rcp=300 r_s=600 M.  With h=0.02 the controller's declared h_max is 0.04 M;
# the predecessor 3,200-step envelope can span only 128 M and therefore cannot
# prove outer escape.  The 16,000-step envelope spans at most 640 M and is
# audited at runtime below.  Kerr retains the frozen 3,200 public-step command
# (12,800 accepted steps through kerrSubsteps=4); no comparison-ray or external
# grtrans setting is changed here.
NORMAL_RCP_RS = 100.0
NORMAL_ESCAPE_MULT = 3.0
NORMAL_H_M = 0.02
NORMAL_MAX_STEPS = {"kerr": 3200, "schwarzschild": 16000}
NORMAL_SCHWARZSCHILD_LOW_BUDGET_STEPS = 3200

# Frozen before execution; this script never relaxes these values.
TOL = {
    "metal_lz_abs": 2.5e-6,
    "metal_q_abs": 1.5e-5,
    "metal_initial_momentum_abs": 2.0e-5,
    "external_screen_constant_abs": 1.0e-12,
    "external_scaled_null": 1.0e-12,
    "event_r_relative": 2.0e-5,
    "event_theta_abs": 2.0e-5,
    "event_wrapped_phi_abs": 2.0e-5,
    "event_k_relative": 2.0e-4,
    "max_scaled_null": 5.0e-5,
    "max_carter_drift_abs": 5.0e-4,
    "selected_frozen_event_abs": 1.0e-12,
    "float_convergence_floor_ulps": 32.0,
}

INPUT_STRUCT = struct.Struct("<4I4f4f4f4f4I")
OUTPUT_BYTES = 176
UINT4 = struct.Struct("<4I")
FLOAT4 = struct.Struct("<4f")

SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 6 else {
    die("usage: runner METALLIB PARAMS INPUT OUTPUT COUNT")
}
let metallibURL = URL(fileURLWithPath: CommandLine.arguments[1])
let paramsURL = URL(fileURLWithPath: CommandLine.arguments[2])
let inputURL = URL(fileURLWithPath: CommandLine.arguments[3])
let outputURL = URL(fileURLWithPath: CommandLine.arguments[4])
guard let count = Int(CommandLine.arguments[5]), count > 0 else { die("invalid count") }
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }

do {
    let library = try device.makeLibrary(URL: metallibURL)
    let constants = MTLFunctionConstantValues()
    var metric: Int32 = 1
    var physics: UInt32 = 0
    var visible: UInt32 = 0
    var debugOff: UInt32 = 0
    var weight: UInt32 = 0
    var emission: UInt32 = 0
    constants.setConstantValue(&metric, type: .int, index: 0)
    constants.setConstantValue(&physics, type: .uint, index: 1)
    constants.setConstantValue(&visible, type: .uint, index: 2)
    constants.setConstantValue(&debugOff, type: .uint, index: 3)
    constants.setConstantValue(&weight, type: .uint, index: 4)
    constants.setConstantValue(&emission, type: .uint, index: 5)
    let function = try library.makeFunction(
        name: "traceKerrReferenceCorpusV2", constantValues: constants
    )
    let pipeline = try device.makeComputePipelineState(function: function)
    let params = try Data(contentsOf: paramsURL)
    let inputs = try Data(contentsOf: inputURL)
    guard params.count == 768 else { die("PackedParams byte count \(params.count) != 768") }
    guard inputs.count == count * 96 else { die("input byte count mismatch") }
    guard let paramsBuffer = device.makeBuffer(bytes: [UInt8](params), length: params.count),
          let inputBuffer = device.makeBuffer(bytes: [UInt8](inputs), length: inputs.count),
          let outputBuffer = device.makeBuffer(length: count * 176, options: .storageModeShared),
          let queue = device.makeCommandQueue(),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else { die("Metal allocation failed") }
    memset(outputBuffer.contents(), 0, count * 176)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(paramsBuffer, offset: 0, index: 0)
    encoder.setBuffer(inputBuffer, offset: 0, index: 1)
    encoder.setBuffer(outputBuffer, offset: 0, index: 2)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(width: min(count, pipeline.maxTotalThreadsPerThreadgroup), height: 1, depth: 1)
    )
    encoder.endEncoding()
    command.commit()
    command.waitUntilCompleted()
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    let output = Data(bytes: outputBuffer.contents(), count: count * 176)
    try output.write(to: outputURL)
} catch {
    die("runner failed: \(error)")
}
'''

SWIFT_LIBRARY_PROBE = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 4 else {
    die("usage: probe OFF_METALLIB ON_METALLIB REFERENCE_FUNCTION")
}
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }
do {
    let offLibrary = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    let onLibrary = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[2]))
    let referenceName = CommandLine.arguments[3]
    let offNames = Set(offLibrary.functionNames)
    let onNames = Set(onLibrary.functionNames)
    let payload: [String: Any] = [
        "schema": "metal_library_reference_hook_probe_v1",
        "referenceFunction": referenceName,
        "offContainsReference": offNames.contains(referenceName),
        "onContainsReference": onNames.contains(referenceName),
        "onlyInOff": Array(offNames.subtracting(onNames)).sorted(),
        "onlyInOn": Array(onNames.subtracting(offNames)).sorted(),
        "offFunctionNames": Array(offNames).sorted(),
        "onFunctionNames": Array(onNames).sorted(),
    ]
    let data = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
} catch {
    die("library probe failed: \(error)")
}
'''


class Blocked(RuntimeError):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-on", type=Path, default=DEFAULT_DERIVED_ON)
    parser.add_argument("--derived-off", type=Path, default=DEFAULT_DERIVED_OFF)
    parser.add_argument(
        "--prebuilt-off-binary", type=Path,
        help="Bind the hook-off half of the comparison to this existing Release executable.",
    )
    parser.add_argument(
        "--prebuilt-off-metallib", type=Path,
        help="Bind the hook-off half of the comparison to this existing Release default.metallib.",
    )
    parser.add_argument(
        "--prebuilt-off-manifest", type=Path,
        help="Frozen sibling-product provenance manifest for a prebuilt hook-off pair.",
    )
    parser.add_argument(
        "--continue-after-schwarzschild-smoke-failure", action="store_true",
        help=(
            "Deprecated compatibility flag. The low-budget Schwarzschild "
            "failure is now always recorded as a negative control before the "
            "16,000-step production smoke."
        ),
    )
    parser.add_argument("--reference-root", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument(
        "--reuse-external", action="store_true",
        help="development parser reuse only; the fresh-execution hard gate will fail",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def run(
    command: Sequence[str], *, cwd: Path = ROOT, check: bool = True,
    quiet: bool = False, env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command), cwd=str(cwd), text=True, capture_output=True,
        check=False, env=env,
    )
    if not quiet or completed.returncode != 0:
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
    if check and completed.returncode != 0:
        raise Blocked(
            f"command exited {completed.returncode}: {' '.join(command)}"
        )
    return completed


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def renderer_product_pair_source_state() -> dict[str, Any]:
    """Recompute the authoritative adjacent-product source ledger.

    The build manifest deliberately stores one aggregate instead of duplicating
    all source rows beside every executable.  Reconstruct the exact xcfilelist
    contract here so a prebuilt scientific product cannot be accepted after a
    source was added, removed, reordered, or modified.
    """

    file_list = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"
    entries = file_list.read_text(encoding="utf-8").splitlines()
    prefix = "$(SRCROOT)/"
    if (
        not entries or
        any(not entry.startswith(prefix) for entry in entries) or
        entries != sorted(entries) or
        len(entries) != len(set(entries))
    ):
        raise Blocked("renderer product-pair xcfilelist is malformed")
    relative_paths = [entry[len(prefix):] for entry in entries]
    expected_paths = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    expected_paths.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file() and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    if relative_paths != sorted(expected_paths):
        raise Blocked("renderer product-pair xcfilelist does not match current sources")

    aggregate = hashlib.sha256()
    rows: list[dict[str, Any]] = []
    for relative in relative_paths:
        path = ROOT / relative
        if path.is_symlink() or not path.is_file():
            raise Blocked(f"renderer product-pair source is missing or non-regular: {relative}")
        digest = sha256_file(path)
        size = path.stat().st_size
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\n")
        rows.append({"path": relative, "sha256": digest, "bytes": size})
    return {
        "fileCount": len(rows),
        "aggregateSha256": aggregate.hexdigest(),
        "files": rows,
    }


def source_hashes() -> dict[str, Any]:
    """Freeze every source that can affect either Release product.

    The project has a deliberately dirty worktree, so a commit id alone is not
    an adequate build identity.  xcuserdata and generated products are excluded;
    all Metal, Swift, and project build inputs plus this benchmark are hashed.
    """

    paths = sorted(
        {
            *ROOT.glob("Blackhole/Metal/**/*.metal"),
            *ROOT.glob("Blackhole/Metal/**/*.metalh"),
            *ROOT.glob("Blackhole/Sources/**/*.swift"),
            ROOT / "Blackhole.xcodeproj/project.pbxproj",
            Path(__file__).resolve(),
        },
        key=lambda path: str(path.relative_to(ROOT)),
    )
    per_file = {
        str(path.relative_to(ROOT)): sha256_file(path)
        for path in paths if path.is_file()
    }
    return {
        "gitHead": run(["git", "rev-parse", "HEAD"], quiet=True).stdout.strip(),
        "fileCount": len(per_file),
        "files": per_file,
        "aggregateSha256": sha256_bytes(canonical_bytes(per_file)),
    }


def observer_radius_m() -> float:
    # Exact geokerr finite truncation used by the frozen existing probe.
    abmax = max(15.0**2, 15.0**2) ** 2 + max(15.0**2, 15.0**2) ** 2
    return 1.0 / min(1.0e-4, 1.0 / (100.0 * abmax))


def external_input(pixel: int, *, checkpoint: bool = False) -> str:
    text = ext.INPUTS_GEO
    text = text.replace(" i1=89,", f" i1={pixel},")
    text = text.replace(" i2=89,", f" i2={pixel},")
    if checkpoint:
        text = text.replace(" standard=2,", " standard=1,")
        text = text.replace(" uout=0.01,", f" uout={CHECKPOINT_UOUT:.12g},")
        text = text.replace(" nn=16,16,1,", f" nn=16,16,{CHECKPOINT_NUP},")
    return text


def write_external_fixtures(external_dir: Path) -> dict[str, str]:
    external_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for pixel, _, _, _ in CORPUS:
        input_path = external_dir / f"inputs_{pixel:04d}.in"
        input_path.write_text(external_input(pixel), encoding="utf-8")
        hashes[input_path.name] = sha256_file(input_path)
        checkpoint_path = external_dir / f"c{pixel:04d}.in"
        checkpoint_path.write_text(
            external_input(pixel, checkpoint=True), encoding="utf-8"
        )
        hashes[checkpoint_path.name] = sha256_file(checkpoint_path)
        for repeat in ("a", "b"):
            files_path = external_dir / f"files_{pixel:04d}_{repeat}.in"
            files_path.write_text(
                "&files\n"
                # The pinned Fortran interface stores these names in
                # character(len=20). Run from /evidence/external and keep both
                # relative names below that immutable ABI limit.
                f" ifile='inputs_{pixel:04d}.in',\n"
                f" ofile='ray_{pixel:04d}_{repeat}.out',\n"
                "/\n",
                encoding="utf-8",
            )
            hashes[files_path.name] = sha256_file(files_path)
            checkpoint_files_path = external_dir / f"cf{pixel:04d}{repeat}.in"
            checkpoint_files_path.write_text(
                "&files\n"
                f" ifile='c{pixel:04d}.in',\n"
                f" ofile='co{pixel:04d}{repeat}.out',\n"
                "/\n",
                encoding="utf-8",
            )
            hashes[checkpoint_files_path.name] = sha256_file(checkpoint_files_path)
    return hashes


def parse_checkpoint(path: Path) -> dict[str, Any]:
    """Parse the first valid standard=1 geokerr sample as a canonical q=-k state."""
    values = [
        float(token.replace("D", "E").replace("d", "e"))
        for token in path.read_text(encoding="utf-8", errors="replace").split()
    ]
    if len(values) < 11:
        raise Blocked(f"checkpoint header is truncated: {path}")
    npts = int(values[0])
    if npts < 2 or len(values) < 11 + 11 * npts:
        raise Blocked(f"checkpoint arrays are truncated: {path}")
    first = [values[11 + component * npts] for component in range(11)]
    affine, t, radius, theta, phi, kt, kr, kth, kphi, tpr, tpm = first
    alpha, beta, spin, mu = values[2], values[3], values[9], values[10]
    sin_theta, cos_theta = math.sin(theta), math.cos(theta)
    sigma = radius * radius + spin * spin * cos_theta * cos_theta
    delta = radius * radius - 2.0 * radius + spin * spin
    gtt = -(1.0 - 2.0 * radius / sigma)
    gtphi = -2.0 * spin * radius * sin_theta * sin_theta / sigma
    grr = sigma / delta
    gtheta = sigma
    gphiphi = sin_theta * sin_theta * (
        radius * radius + spin * spin +
        2.0 * spin * spin * radius * sin_theta * sin_theta / sigma
    )
    p_t = gtt * kt + gtphi * kphi
    p_r = grr * kr
    p_theta = gtheta * kth
    p_phi = gtphi * kt + gphiphi * kphi
    energy = -p_t
    if not energy > 0.0:
        raise Blocked(f"checkpoint future photon energy is not positive: {path}")
    lz = p_phi / energy
    q = (p_theta / energy) ** 2 + cos_theta * cos_theta * (
        lz * lz / (sin_theta * sin_theta) - spin * spin
    )
    null_terms = [
        gtt * kt * kt, 2.0 * gtphi * kt * kphi, grr * kr * kr,
        gtheta * kth * kth, gphiphi * kphi * kphi,
    ]
    return {
        "rawPath": str(path), "rawSha256": sha256_file(path), "npts": npts,
        "selectionRule": "first valid standard=1 output at fixed uout=1e-3",
        "checkpointUout": CHECKPOINT_UOUT, "checkpointNup": CHECKPOINT_NUP,
        "alphaBetaM": [alpha, beta], "spin": spin, "mu": mu,
        "initialBL": [t, radius, theta, phi],
        "futureKContravariantBL": [kt, kr, kth, kphi],
        "canonicalProjectBackwardQOverE": [-p_r / energy, -p_theta / energy],
        "energyMinusPt": energy, "lzOverE": lz, "carterQOverE2": q,
        "scaledNullResidual": abs(math.fsum(null_terms)) /
        math.fsum(abs(value) for value in null_terms),
        "turningPointFlagsTprTpm": [tpr, tpm], "affineValue": affine,
    }


def external_container_script() -> str:
    lines = [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "export DEBIAN_FRONTEND=noninteractive",
        "apt-get update > /evidence/external/apt.log 2>&1",
        "apt-get install -y --no-install-recommends gfortran=4:9.3.0-1ubuntu2 gfortran-9=9.4.0-1ubuntu1~20.04.2 libcfitsio-dev=3.470-3 libcfitsio8=3.470-3 make=4.2.1-1.2 >> /evidence/external/apt.log 2>&1",
        "cd /evidence/external",
        "dpkg-query -W -f='${Package} ${Version} ${Architecture}\\n' gfortran gfortran-9 libcfitsio-dev libcfitsio8 libgfortran5 make > packages.txt",
        "gfortran-9 --version > gfortran_version.txt",
        "sha256sum \"$(readlink -f \"$(command -v gfortran-9)\")\" > compiler_sha256.txt",
        "sha256sum /src/grtrans > binary_sha256.txt",
    ]
    for pixel, _, _, _ in CORPUS:
        for repeat in ("a", "b"):
            prefix = f"ray_{pixel:04d}_{repeat}.out"
            lines += [
                f"cp files_{pixel:04d}_{repeat}.in files.in",
                f"OMP_NUM_THREADS=1 /src/grtrans > stdout_{pixel:04d}_{repeat}.log 2>&1",
                f"mv geodebug.out geodebug_{pixel:04d}_{repeat}.txt",
                f"count=$(find . -maxdepth 1 -type f -name '{prefix}*' | wc -l)",
                f"test \"$count\" -eq 1",
                f"candidate=$(find . -maxdepth 1 -type f -name '{prefix}*')",
                f"mv -- \"$candidate\" raw_{pixel:04d}_{repeat}.bin",
                f"cp cf{pixel:04d}{repeat}.in files.in",
                f"OMP_NUM_THREADS=1 /src/grtrans > checkpoint_stdout_{pixel:04d}_{repeat}.log 2>&1",
                f"mv geodebug.out checkpoint_geodebug_{pixel:04d}_{repeat}.txt",
                f"count=$(find . -maxdepth 1 -type f -name 'co{pixel:04d}{repeat}.out*' | wc -l)",
                f"test \"$count\" -eq 1",
                f"candidate=$(find . -maxdepth 1 -type f -name 'co{pixel:04d}{repeat}.out*')",
                f"mv -- \"$candidate\" checkpoint_raw_{pixel:04d}_{repeat}.bin",
            ]
    return "\n".join(lines) + "\n"


def execute_external(
    docker: str, reference_root: Path, out_dir: Path, reuse: bool,
) -> dict[str, Any]:
    reference = ext.ensure_reference(reference_root)
    binary = reference_root / "grtrans"
    bootstrap: dict[str, Any] | None = None
    if not binary.is_file():
        bootstrap_dir = out_dir / "external_bootstrap"
        bootstrap_dir.mkdir(parents=True, exist_ok=True)
        ext.clean_known_outputs(bootstrap_dir)
        generated_hashes = ext.prepare_reference_files(reference_root, bootstrap_dir)
        container = ext.execute_container(docker, reference_root, bootstrap_dir)
        reference = ext.ensure_reference(reference_root)
        bootstrap = {
            "performed": True,
            "generatedFixtureHashes": generated_hashes,
            "container": container,
            "binarySha256": sha256_file(binary) if binary.is_file() else None,
        }
    if not binary.is_file() or sha256_file(binary) != ext.EXPECTED_HASHES["grtrans_binary"]:
        raise Blocked("pinned grtrans binary missing or hash mismatch")
    external_dir = out_dir / "external"
    fixture_hashes = write_external_fixtures(external_dir)
    script = external_dir / "run_external.sh"
    script.write_text(external_container_script(), encoding="utf-8")
    script.chmod(0o755)
    fixture_hashes[script.name] = sha256_file(script)

    expected = [
        external_dir / f"geodebug_{pixel:04d}_{repeat}.txt"
        for pixel, _, _, _ in CORPUS for repeat in ("a", "b")
    ] + [
        external_dir / f"checkpoint_geodebug_{pixel:04d}_{repeat}.txt"
        for pixel, _, _, _ in CORPUS for repeat in ("a", "b")
    ] + [
        external_dir / "packages.txt",
        external_dir / "gfortran_version.txt",
        external_dir / "compiler_sha256.txt",
        external_dir / "binary_sha256.txt",
    ]
    docker_version = run([docker, "version"], quiet=True).stdout
    inspect = json.loads(
        run([docker, "image", "inspect", ext.BASE_IMAGE], quiet=True).stdout
    )[0]
    if inspect.get("Id") != ext.BASE_IMAGE_ID:
        raise Blocked("container image ID mismatch")
    command = [
        docker, "run", "--rm", "--platform", ext.CONTAINER_PLATFORM,
        "-v", f"{reference_root.resolve()}:/src:ro",
        "-v", f"{out_dir.resolve()}:/evidence",
        ext.BASE_IMAGE, "/evidence/external/run_external.sh",
    ]
    corpus_executed = False
    if not reuse or not all(path.is_file() for path in expected):
        run([docker, "pull", "--platform", ext.CONTAINER_PLATFORM, ext.BASE_IMAGE])
        inspect = json.loads(
            run([docker, "image", "inspect", ext.BASE_IMAGE], quiet=True).stdout
        )[0]
        if inspect.get("Id") != ext.BASE_IMAGE_ID:
            raise Blocked("container image ID mismatch")
        completed = run(command, check=False)
        (external_dir / "docker_stdout.log").write_text(completed.stdout, encoding="utf-8")
        (external_dir / "docker_stderr.log").write_text(completed.stderr, encoding="utf-8")
        if completed.returncode != 0:
            raise Blocked("pinned grtrans corpus container failed")
        corpus_executed = True

    rows: list[dict[str, Any]] = []
    repeat_exact = True
    for pixel, alpha, beta, role in CORPUS:
        pair: list[dict[str, Any]] = []
        checkpoint_pair: list[dict[str, Any]] = []
        for repeat in ("a", "b"):
            prefix = ext.parse_geodesic_prefix(
                external_dir / f"geodebug_{pixel:04d}_{repeat}.txt"
            )
            if prefix["npts"] != 1:
                raise Blocked(f"ray {pixel} did not yield exactly one grtrans event")
            pair.append({
                "pixelOneBased": pixel,
                "alphaBetaM": prefix["alphaBetaM"],
                "suSm": prefix["suSm"],
                "spin": prefix["spinAOverM"],
                "mu": prefix["observerMuCosI"],
                "eventBL": prefix["eventBL"],
                "futureK": prefix["futureDirectedKContravariantBL"],
                "energy": prefix["energyMinusPt"],
                "lzOverE": prefix["lzOverE"],
                "qOverE2": prefix["carterQOverE2"],
                "scaledNull": prefix["scaledNullResidual"],
            })
            checkpoint_pair.append(parse_checkpoint(
                external_dir /
                f"checkpoint_geodebug_{pixel:04d}_{repeat}.txt"
            ))
        exact = canonical_bytes(pair[0]) == canonical_bytes(pair[1])
        checkpoint_stable = all(
            checkpoint_pair[0][key] == checkpoint_pair[1][key]
            for key in (
                "npts", "alphaBetaM", "spin", "mu", "initialBL",
                "futureKContravariantBL", "canonicalProjectBackwardQOverE",
                "energyMinusPt", "lzOverE", "carterQOverE2",
                "scaledNullResidual", "turningPointFlagsTprTpm", "affineValue",
            )
        )
        repeat_exact = repeat_exact and exact and checkpoint_stable
        record = dict(pair[0])
        record.update({
            "role": role,
            "predeclaredAlphaBetaM": [alpha, beta],
            "impactM": math.hypot(alpha, beta),
            "insidePredeclaredSeparatrixBand": (
                SEPARATRIX_IMPACT_BAND_M[0] <= math.hypot(alpha, beta)
                <= SEPARATRIX_IMPACT_BAND_M[1]
            ),
            "repeatStablePrefixByteExact": exact,
            "checkpoint": checkpoint_pair[0],
            "checkpointRepeatStablePhysicalPrefixExact": checkpoint_stable,
            "checkpointRawHashes": {
                repeat: sha256_file(
                    external_dir /
                    f"checkpoint_geodebug_{pixel:04d}_{repeat}.txt"
                ) for repeat in ("a", "b")
            },
            "stableRecordSha256": sha256_bytes(canonical_bytes(pair[0])),
            "rawHashesProvenanceOnly": {
                repeat: sha256_file(external_dir / f"raw_{pixel:04d}_{repeat}.bin")
                for repeat in ("a", "b")
            },
        })
        rows.append(record)

    return {
        "reference": reference,
        "bootstrap": bootstrap or {"performed": False},
        "binaryPath": str(binary),
        "binarySha256": sha256_file(binary),
        "baseImage": ext.BASE_IMAGE,
        "baseImageId": ext.BASE_IMAGE_ID,
        "baseImageRepoDigests": inspect.get("RepoDigests", []),
        "dockerVersion": docker_version.strip(),
        "dockerVersionSha256": sha256_bytes(docker_version.encode()),
        "containerPlatform": ext.CONTAINER_PLATFORM,
        "containerRunCommand": command,
        "sourceMountMode": "read-only",
        "corpusExecutedThisInvocation": corpus_executed,
        "fixtureHashes": fixture_hashes,
        "packageManifestPath": str(external_dir / "packages.txt"),
        "packageManifestSha256": sha256_file(external_dir / "packages.txt"),
        "packages": ext.parse_packages(external_dir / "packages.txt"),
        "compilerVersion": (external_dir / "gfortran_version.txt").read_text(
            encoding="utf-8", errors="replace"
        ).strip(),
        "compilerVersionSha256": sha256_file(external_dir / "gfortran_version.txt"),
        "compilerBinarySha256Record": (external_dir / "compiler_sha256.txt").read_text(
            encoding="utf-8", errors="replace"
        ).strip(),
        "compilerBinarySha256RecordSha256": sha256_file(
            external_dir / "compiler_sha256.txt"
        ),
        "repeatStablePrefixesByteExact": repeat_exact,
        "rows": rows,
    }


def build_release(
    derived: Path, *, enable_hook: bool, quiet: bool, log_path: Path,
) -> dict[str, Any]:
    if not derived.resolve().is_relative_to(Path("/private/tmp")):
        raise Blocked("GEO-2 derived-data roots must remain under /private/tmp")
    overrides = ["CODE_SIGNING_ALLOWED=NO", "MTL_FAST_MATH=NO"]
    if enable_hook:
        overrides.append(
            f"MTL_PREPROCESSOR_DEFINITIONS=$(inherited) {REFERENCE_KERNEL_MACRO}=1"
        )
    command = [
        "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived), "clean", "build",
        *overrides,
    ]
    completed = run(command, quiet=quiet)
    log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8")
    binary = derived / "Build/Products/Release/Blackhole"
    metallib = derived / "Build/Products/Release/default.metallib"
    if not binary.is_file() or not metallib.is_file():
        raise Blocked(f"Release products missing under {derived}")
    abi = run([str(binary), "--validate-packed-abi"], quiet=quiet)
    settings_command = [
        "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived),
        "-showBuildSettings", *overrides,
    ]
    settings = run(settings_command, quiet=True).stdout
    metal_compiler_path = Path(
        run(["xcrun", "--find", "metal"], quiet=True).stdout.strip()
    )
    return {
        "command": command,
        "settingsCommand": settings_command,
        "binary": binary,
        "metallib": metallib,
        "binarySha256": sha256_file(binary),
        "metallibSha256": sha256_file(metallib),
        "buildLogPath": str(log_path),
        "buildLogSha256": sha256_file(log_path),
        "abiStdout": abi.stdout.strip(),
        "abiStdoutSha256": sha256_bytes(abi.stdout.encode()),
        "effectiveBuildSettingsSha256": sha256_bytes(settings.encode()),
        "fastMathNo": "MTL_FAST_MATH = NO" in settings,
        "preprocessorDefinitionPresent": (
            f"{REFERENCE_KERNEL_MACRO}=1" in settings
        ),
        "hookEnabled": enable_hook,
        "metalCompilerPath": str(metal_compiler_path),
        "metalCompilerSha256": sha256_file(metal_compiler_path),
        "xcodeVersion": run(["xcodebuild", "-version"], quiet=True).stdout.strip(),
        "sdkPath": run(
            ["xcrun", "--sdk", "macosx", "--show-sdk-path"], quiet=True
        ).stdout.strip(),
    }


def inspect_prebuilt_hook_off(
    binary: Path, metallib: Path, derived: Path, *, quiet: bool, binding_path: Path,
    frozen_manifest: Path | None,
) -> dict[str, Any]:
    """Bind a previously fresh hook-off Release product without rebuilding it."""
    binary = binary.resolve()
    metallib = metallib.resolve()
    derived = derived.resolve()
    expected_root = derived / "Build/Products/Release"
    if not derived.is_relative_to(Path("/private/tmp")):
        raise Blocked("prebuilt hook-off derived-data root must remain under /private/tmp")
    if frozen_manifest is None and (
        binary.parent != expected_root or metallib.parent != expected_root
    ):
        raise Blocked("prebuilt hook-off products must belong to the declared derived-data root")
    if not binary.is_file() or not metallib.is_file():
        raise Blocked("prebuilt hook-off Release products are missing")
    frozen: dict[str, Any] | None = None
    frozen_manifest_sha: str | None = None
    frozen_product_matches = True
    frozen_sources_match = True
    frozen_metal_sources_match = True
    if frozen_manifest is not None:
        frozen_manifest = frozen_manifest.resolve()
        if (
            frozen_manifest.parent != binary.parent or
            metallib.parent != binary.parent or
            binary.name != "Blackhole" or metallib.name != "default.metallib"
        ):
            raise Blocked("frozen manifest and sibling products must share one directory")
        frozen = json.loads(frozen_manifest.read_text(encoding="utf-8"))
        frozen_manifest_sha = sha256_file(frozen_manifest)
        source_differences: list[dict[str, Any]] = []
        if frozen.get("schema") == "blackhole-renderer-product-pair-v1":
            source_state = renderer_product_pair_source_state()
            frozen_product_matches = (
                frozen.get("executableFileName") == binary.name and
                frozen.get("metalLibraryFileName") == metallib.name and
                frozen.get("executableSHA256") == sha256_file(binary) and
                frozen.get("metalLibrarySHA256") == sha256_file(metallib) and
                frozen.get("productPairPolicy") == "adjacent-sha256-manifest-v1" and
                frozen.get("sourceSelection") == "renderer-product-pair-xcfilelist-v1"
            )
            frozen_sources_match = (
                frozen.get("sourceFileCount") == source_state["fileCount"] and
                frozen.get("sourceAggregateSHA256") == source_state["aggregateSha256"]
            )
            if not frozen_sources_match:
                source_differences.append({
                    "selection": "renderer-product-pair-xcfilelist-v1",
                    "manifestFileCount": frozen.get("sourceFileCount"),
                    "currentFileCount": source_state["fileCount"],
                    "manifestAggregateSha256": frozen.get("sourceAggregateSHA256"),
                    "currentAggregateSha256": source_state["aggregateSha256"],
                })
            # The same aggregate covers the project file and every Metal input;
            # there is no weaker partial-success interpretation for this schema.
            frozen_metal_sources_match = frozen_sources_match
        else:
            product = frozen.get("product", {})
            frozen_product_matches = (
                frozen.get("schema") == "blackhole-frozen-renderer-product-v1" and
                frozen.get("status") == "FROZEN" and
                product.get("binarySHA256") == sha256_file(binary) and
                product.get("metallibSHA256") == sha256_file(metallib) and
                product.get("binaryBytes") == binary.stat().st_size and
                product.get("metallibBytes") == metallib.stat().st_size
            )
            source_rows = frozen.get("sources", {}).get("files", [])
            for row in source_rows:
                path_value = row.get("path") if isinstance(row, dict) else None
                current = ROOT / path_value if isinstance(path_value, str) else None
                current_hash = (
                    sha256_file(current) if current is not None and current.is_file() else None
                )
                current_bytes = (
                    current.stat().st_size if current is not None and current.is_file() else None
                )
                if (
                    current is None or current_hash != row.get("sha256") or
                    current_bytes != row.get("bytes")
                ):
                    source_differences.append({
                        "path": path_value,
                        "manifestSha256": row.get("sha256") if isinstance(row, dict) else None,
                        "currentSha256": current_hash,
                        "manifestBytes": row.get("bytes") if isinstance(row, dict) else None,
                        "currentBytes": current_bytes,
                    })
            frozen_sources_match = bool(source_rows) and not source_differences
            frozen_metal_sources_match = not any(
                isinstance(row.get("path"), str) and
                (
                    row["path"].startswith("Blackhole/Metal/") or
                    row["path"] == "Blackhole.xcodeproj/project.pbxproj"
                )
                for row in source_differences
            )
        if not frozen_product_matches:
            raise Blocked("frozen product manifest does not match its sibling products")
    abi = run([str(binary), "--validate-packed-abi"], quiet=quiet)
    settings_command = [
        "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived),
        "-showBuildSettings", "CODE_SIGNING_ALLOWED=NO",
    ]
    settings = run(settings_command, quiet=True).stdout
    production = source_hashes()
    benchmark_rel = str(Path(__file__).resolve().relative_to(ROOT))
    production_files = {
        name: digest for name, digest in production["files"].items()
        if name != benchmark_rel
    }
    production_aggregate = sha256_bytes(canonical_bytes(production_files))
    newest_binary_input = max(
        ((ROOT / name).stat().st_mtime, name) for name in production_files
    )
    metallib_inputs = {
        name: digest for name, digest in production_files.items()
        if name.startswith("Blackhole/Metal/") or
        name == "Blackhole.xcodeproj/project.pbxproj"
    }
    newest_metallib_input = max(
        ((ROOT / name).stat().st_mtime, name) for name in metallib_inputs
    )
    binary_stat = binary.stat()
    metallib_stat = metallib.stat()
    binding = {
        "schema": "prebuilt_hook_off_release_binding_v1",
        "derivedDataRoot": str(derived),
        "binary": str(binary),
        "binarySha256": sha256_file(binary),
        "binaryMtimeUnix": binary_stat.st_mtime,
        "metallib": str(metallib),
        "metallibSha256": sha256_file(metallib),
        "metallibMtimeUnix": metallib_stat.st_mtime,
        "productionSourceFileCount": len(production_files),
        "productionSourceAggregateSha256": production_aggregate,
        "newestBinaryBuildInput": newest_binary_input[1],
        "newestBinaryBuildInputMtimeUnix": newest_binary_input[0],
        "newestMetallibBuildInput": newest_metallib_input[1],
        "newestMetallibBuildInputMtimeUnix": newest_metallib_input[0],
        "binaryNewerThanProductionSources": binary_stat.st_mtime >= newest_binary_input[0],
        "metallibNewerThanMetalSources": metallib_stat.st_mtime >= newest_metallib_input[0],
        "effectiveBuildSettingsSha256": sha256_bytes(settings.encode()),
        "fastMathNo": "MTL_FAST_MATH = NO" in settings,
        "frozenManifest": str(frozen_manifest) if frozen_manifest else None,
        "frozenManifestSha256": frozen_manifest_sha,
        "frozenManifestProductMatches": frozen_product_matches,
        "frozenManifestSourcesMatchCurrent": frozen_sources_match,
        "frozenManifestMetalSourcesMatchCurrent": frozen_metal_sources_match,
        "frozenManifestSourceDifferences": source_differences if frozen_manifest else [],
    }
    binding_path.write_text(
        json.dumps(binding, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    metal_compiler_path = Path(run(["xcrun", "--find", "metal"], quiet=True).stdout.strip())
    return {
        "command": ["inspect-prebuilt-hook-off", str(binary), str(metallib)],
        "settingsCommand": settings_command,
        "binary": binary,
        "metallib": metallib,
        "binarySha256": binding["binarySha256"],
        "metallibSha256": binding["metallibSha256"],
        "buildLogPath": str(binding_path),
        "buildLogSha256": sha256_file(binding_path),
        "abiStdout": abi.stdout.strip(),
        "abiStdoutSha256": sha256_bytes(abi.stdout.encode()),
        "effectiveBuildSettingsSha256": binding["effectiveBuildSettingsSha256"],
        "fastMathNo": binding["fastMathNo"],
        "preprocessorDefinitionPresent": False,
        "hookEnabled": False,
        "prebuiltProduct": True,
        "prebuiltBinding": binding,
        "frozenManifest": str(frozen_manifest) if frozen_manifest else None,
        "frozenManifestSha256": frozen_manifest_sha,
        "metalCompilerPath": str(metal_compiler_path),
        "metalCompilerSha256": sha256_file(metal_compiler_path),
        "xcodeVersion": run(["xcodebuild", "-version"], quiet=True).stdout.strip(),
        "sdkPath": run(
            ["xcrun", "--sdk", "macosx", "--show-sdk-path"], quiet=True
        ).stdout.strip(),
    }


def normal_command(
    binary: Path,
    metric: str,
    *,
    max_steps_override: int | None = None,
) -> list[str]:
    if metric not in NORMAL_MAX_STEPS:
        raise ValueError(f"unsupported normal-render metric: {metric}")
    max_steps = (
        NORMAL_MAX_STEPS[metric]
        if max_steps_override is None
        else max_steps_override
    )
    command = [
        str(binary), "--width", "8", "--height", "6", "--preset", "fast",
        "--metric", metric, "--spin", "0.9",
        "--camX", "10", "--camY", "0", "--camZ", "3",
        "--fov", "45", "--roll", "0", "--observer-frame", "zamo",
        "--disk-physics", "thin", "--teff-model", "nt",
        "--rcp", str(int(NORMAL_RCP_RS)),
        "--kerr-escape-mult", str(NORMAL_ESCAPE_MULT),
        "--presentation-mode", "scientific", "--look", "linear",
        "--background", "off", "--debug",
        "--output", "image.png",
        "--dump-packed-params", "packed_params.bin",
        "--maxSteps", str(max_steps), "--h", str(NORMAL_H_M),
        "--kerr-tol", "0.0001",
    ]
    return command


def command_value(command: list[str], flag: str) -> str:
    index = command.index(flag)
    if index + 1 >= len(command):
        raise ValueError(f"missing value after {flag}")
    return command[index + 1]


def normal_budget_envelope(metric: str, command: list[str]) -> dict[str, Any]:
    max_steps = int(command_value(command, "--maxSteps"))
    h_m = float(command_value(command, "--h"))
    rcp_rs = float(command_value(command, "--rcp"))
    escape_multiple = float(command_value(command, "--kerr-escape-mult"))
    escape_radius_m = escape_multiple * rcp_rs * 2.0
    accepted_step_multiplier = 4 if metric == "kerr" else 1
    accepted_step_budget = max_steps * accepted_step_multiplier
    nominal_max_affine_span_m = accepted_step_budget * (2.0 * h_m)
    return {
        "metric": metric,
        "publicMaxSteps": max_steps,
        "acceptedStepMultiplier": accepted_step_multiplier,
        "acceptedStepBudget": accepted_step_budget,
        "requestedHM": h_m,
        "controllerHMaxM": 2.0 * h_m,
        "rcpRs": rcp_rs,
        "escapeMultiple": escape_multiple,
        "configuredEscapeRadiusM": escape_radius_m,
        "nominalMaxAffineSpanM": nominal_max_affine_span_m,
        "nominalSpanOverConfiguredEscapeRadius": (
            nominal_max_affine_span_m / escape_radius_m
        ),
        "runtimeTerminalClassificationRequired": True,
    }


def collision_terminal_summary(path: Path) -> dict[str, Any]:
    blob = path.read_bytes()
    stride = 64
    if len(blob) != 8 * 6 * stride:
        raise Blocked(f"ordinary collision byte count is not 8*6*64: {path}")
    statuses: dict[str, int] = {}
    hits = 0
    for offset in range(0, len(blob), stride):
        hit = struct.unpack_from("<I", blob, offset)[0]
        status = struct.unpack_from("<I", blob, offset + 12)[0]
        hits += int(hit != 0)
        statuses[str(status)] = statuses.get(str(status), 0) + 1
    return {
        "records": len(blob) // stride,
        "strideBytes": stride,
        "hits": hits,
        "terminalCounts": statuses,
        "noUnsetTerminal": "0" not in statuses,
        "physicalTerminalsOnly": set(statuses).issubset({"1", "2", "3"}),
    }


def run_normal(
    build: dict[str, Any], base: Path, quiet: bool, metric: str,
) -> dict[str, Any]:
    base.mkdir(parents=True, exist_ok=True)
    command = normal_command(build["binary"], metric)
    completed = run(command, cwd=base, quiet=quiet)
    paths = {
        # This invokes the Swift executable directly, not run_pipeline.sh.
        # The executable's authoritative collision sink is derived from the
        # image stem; --collisions-out is a shell-orchestrator option.
        "collisions": base / "image.collisions.bin",
        "metadata": base / "image.collisions.bin.json",
        "image": base / "image.png",
        "packedParams": base / "packed_params.bin",
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise Blocked(f"normal smoke outputs missing: {missing}")
    if paths["packedParams"].stat().st_size != 768:
        raise Blocked("PackedParams dump is not 768 bytes")
    return {
        "command": command, "metric": metric,
        "stdoutSha256": sha256_bytes(completed.stdout.encode()),
        "paths": {name: str(path) for name, path in paths.items()},
        "sha256": {name: sha256_file(path) for name, path in paths.items()},
        "collisionSummary": collision_terminal_summary(paths["collisions"]),
    }


def run_schwarzschild_budget_negative_control(
    build: dict[str, Any], base: Path, quiet: bool,
) -> dict[str, Any]:
    """Prove that the predecessor envelope still fails closed as status 5."""
    base.mkdir(parents=True, exist_ok=True)
    command = normal_command(
        build["binary"], "schwarzschild",
        max_steps_override=NORMAL_SCHWARZSCHILD_LOW_BUDGET_STEPS,
    )
    completed = run(command, cwd=base, check=False, quiet=quiet)
    stdout_path = base / "stdout.log"
    stderr_path = base / "stderr.log"
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    stderr_path.write_text(completed.stderr, encoding="utf-8")
    if completed.returncode == 0:
        raise Blocked(
            "Schwarzschild low-budget negative control unexpectedly passed"
        )
    packed = base / "packed_params.bin"
    if not packed.is_file() or packed.stat().st_size != 768:
        raise Blocked("failed Schwarzschild smoke did not preserve its PackedParams")
    failure_counts = {
        name: int(match.group(1)) if (match := re.search(
            rf'"{re.escape(name)}"\s*:\s*(\d+)', completed.stderr
        )) else None
        for name in (
            "unset", "invalid", "stepLimit", "adaptiveReject",
            "consistencyFailures",
        )
    }
    return {
        "command": command,
        "metric": "schwarzschild",
        "expectedFailure": True,
        "exitCode": completed.returncode,
        "stepLimitFailureObserved": "stepLimit" in completed.stderr,
        "failureCounts": failure_counts,
        "budgetEnvelope": normal_budget_envelope("schwarzschild", command),
        "paths": {
            "stdout": str(stdout_path),
            "stderr": str(stderr_path),
            "packedParams": str(packed),
        },
        "sha256": {
            "stdout": sha256_file(stdout_path),
            "stderr": sha256_file(stderr_path),
            "packedParams": sha256_file(packed),
        },
    }


def compare_normal_outputs(
    hook_off: dict[str, Any],
    hook_on: dict[str, Any],
    build_off: dict[str, Any],
    build_on: dict[str, Any],
) -> dict[str, bool]:
    """Compare ordinary renders while preserving execution provenance.

    Enabling the opt-in reference kernel intentionally changes the metallib
    bytes and build path.  Those two provenance fields therefore must not be
    byte-equal.  Every physics/interpreter metadata field must remain equal,
    while each side must independently identify the exact metallib that its
    executable loaded.
    """
    off_metadata_path = Path(hook_off["paths"]["metadata"])
    on_metadata_path = Path(hook_on["paths"]["metadata"])
    off_metadata = json.loads(off_metadata_path.read_text(encoding="utf-8"))
    on_metadata = json.loads(on_metadata_path.read_text(encoding="utf-8"))
    execution_fields = {
        "metalLibraryPath",
        "metalLibrarySHA256",
        "productPairManifestSHA256",
    }
    off_physics = {
        key: value for key, value in off_metadata.items()
        if key not in execution_fields
    }
    on_physics = {
        key: value for key, value in on_metadata.items()
        if key not in execution_fields
    }

    def provenance_exact(
        metadata: dict[str, Any], build: dict[str, Any],
    ) -> bool:
        recorded_path = metadata.get("metalLibraryPath")
        manifest_path = Path(build["binary"]).parent / "renderer_product_pair_v1.json"
        if not manifest_path.is_file():
            return False
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source_state = renderer_product_pair_source_state()
        return (
            isinstance(recorded_path, str) and
            Path(recorded_path).resolve() == Path(build["metallib"]).resolve() and
            metadata.get("metalLibrarySHA256") == build["metallibSha256"] and
            metadata.get("metalLibraryLoadPolicy") == "executable-adjacent-v1" and
            metadata.get("productPairManifestSHA256") == sha256_file(manifest_path) and
            manifest.get("schema") == "blackhole-renderer-product-pair-v1" and
            manifest.get("executableFileName") == Path(build["binary"]).name and
            manifest.get("executableSHA256") == build["binarySha256"] and
            manifest.get("metalLibraryFileName") == Path(build["metallib"]).name and
            manifest.get("metalLibrarySHA256") == build["metallibSha256"] and
            manifest.get("metalMathMode") == "safe-precise" and
            manifest.get("sourceFileCount") == source_state["fileCount"] and
            manifest.get("sourceAggregateSHA256") == source_state["aggregateSha256"]
        )

    return {
        "collisions": (
            hook_off["sha256"]["collisions"] == hook_on["sha256"]["collisions"]
        ),
        "image": hook_off["sha256"]["image"] == hook_on["sha256"]["image"],
        "packedParams": (
            hook_off["sha256"]["packedParams"] ==
            hook_on["sha256"]["packedParams"]
        ),
        "metadataPhysicsAndInterpreter": off_physics == on_physics,
        "metadataExecutionProvenance": (
            provenance_exact(off_metadata, build_off) and
            provenance_exact(on_metadata, build_on) and
            build_off["metallibSha256"] != build_on["metallibSha256"]
        ),
    }


def compile_runner(out_dir: Path) -> dict[str, Any]:
    source = out_dir / "metal_reference_runner.swift"
    binary = out_dir / "metal_reference_runner"
    probe_source = out_dir / "metal_library_probe.swift"
    probe_binary = out_dir / "metal_library_probe"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    probe_source.write_text(SWIFT_LIBRARY_PROBE, encoding="utf-8")
    command = [
        "xcrun", "swiftc", "-O", "-framework", "Foundation", "-framework", "Metal",
        str(source), "-o", str(binary),
    ]
    completed = run(command)
    probe_command = [
        "xcrun", "swiftc", "-O", "-framework", "Foundation", "-framework", "Metal",
        str(probe_source), "-o", str(probe_binary),
    ]
    probe_completed = run(probe_command)
    compiler_path = Path(run(["xcrun", "--find", "swiftc"], quiet=True).stdout.strip())
    return {
        "source": source, "binary": binary, "command": command,
        "probeSource": probe_source, "probeBinary": probe_binary,
        "probeCommand": probe_command,
        "sourceSha256": sha256_file(source),
        "binarySha256": sha256_file(binary),
        "probeSourceSha256": sha256_file(probe_source),
        "probeBinarySha256": sha256_file(probe_binary),
        "compilerStdoutSha256": sha256_bytes(completed.stdout.encode()),
        "probeCompilerStdoutSha256": sha256_bytes(probe_completed.stdout.encode()),
        "compilerPath": str(compiler_path),
        "compilerSha256": sha256_file(compiler_path),
        "swiftVersion": run(["xcrun", "swiftc", "--version"]).stdout.strip(),
    }


def run_library_probe(
    runner: dict[str, Any], build_off: dict[str, Any], build_on: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    completed = run([
        str(runner["probeBinary"]), str(build_off["metallib"]),
        str(build_on["metallib"]), REFERENCE_KERNEL_NAME,
    ])
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise Blocked("Metal library probe did not emit valid JSON") from exc
    output = out_dir / "metal_library_probe.json"
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    expected_delta = (
        not payload["offContainsReference"] and
        payload["onContainsReference"] and
        payload["onlyInOff"] == [] and
        payload["onlyInOn"] == REFERENCE_HOOK_FUNCTION_NAMES
    )
    return {
        "path": str(output),
        "sha256": sha256_file(output),
        "payload": payload,
        "exactOptInFunctionTableDelta": expected_delta,
    }


def binary64_initial(alpha: float, beta: float) -> dict[str, float]:
    a = 0.9
    mu = 0.5
    r = observer_radius_m()
    theta = math.acos(mu)
    sin2 = math.sin(theta) ** 2
    cos2 = math.cos(theta) ** 2
    lz = -alpha * math.sqrt(1.0 - mu * mu)
    q = beta * beta + mu * mu * (alpha * alpha - a * a)
    ptheta2 = q - cos2 * (lz * lz / sin2 - a * a)
    ptheta = math.copysign(math.sqrt(max(ptheta2, 0.0)), beta if beta else 1.0)
    sigma = r * r + a * a * cos2
    delta = r * r - 2.0 * r + a * a
    aa = (r * r + a * a) ** 2 - a * a * delta * sin2
    gtt = -aa / (sigma * delta)
    gtphi = -(2.0 * a * r) / (sigma * delta)
    gphiphi = (delta - a * a * sin2) / (sigma * delta * sin2)
    grr = delta / sigma
    gtheta = 1.0 / sigma
    qphi = -lz
    rest = gtt + 2.0 * gtphi * qphi + gphiphi * qphi * qphi + gtheta * ptheta * ptheta
    pr = -math.sqrt(max(-rest / grr, 0.0))
    raw = rest + grr * pr * pr
    return {"energy": 1.0, "lzOverE": lz, "qOverE2": q,
            "prOverE": pr, "pthetaOverE": ptheta, "rawNull": raw}


def write_inputs(
    out_dir: Path, external: dict[str, Any],
) -> tuple[Path, list[dict[str, Any]]]:
    path = out_dir / "metal_inputs.bin"
    records: list[dict[str, Any]] = []
    payload = bytearray()
    external_by_pixel = {row["pixelOneBased"]: row for row in external["rows"]}
    for level_index, (level, h, tolerance) in enumerate(LEVELS):
        for pixel, alpha, beta, role in CORPUS:
            record_id = pixel * 10 + level_index
            checkpoint = external_by_pixel[pixel]["checkpoint"]
            initial = checkpoint["initialBL"]
            q_pr, q_ptheta = checkpoint["canonicalProjectBackwardQOverE"]
            max_affine = 1.10 * initial[1]
            payload += INPUT_STRUCT.pack(
                2, INPUT_STRUCT.size, record_id, 1,
                *initial,
                checkpoint["spin"], checkpoint["lzOverE"],
                checkpoint["carterQOverE2"], 0.5 * math.pi,
                q_pr, q_ptheta, 0.0, 0.0,
                h, tolerance, 1.0001 * initial[1], max_affine,
                MAX_STEPS, 0, 0, 0,
            )
            records.append({
                "recordId": record_id, "level": level, "h": h,
                "tolerance": tolerance, "pixelOneBased": pixel,
                "alpha": alpha, "beta": beta, "role": role,
                "binary64Initial": {
                    "energy": 1.0,
                    "lzOverE": checkpoint["lzOverE"],
                    "qOverE2": checkpoint["carterQOverE2"],
                    "prOverE": q_pr,
                    "pthetaOverE": q_ptheta,
                    "rawNull": checkpoint["scaledNullResidual"],
                },
                "checkpoint": checkpoint,
            })
    path.write_bytes(payload)
    if INPUT_STRUCT.size != 96 or len(payload) != 96 * len(records):
        raise Blocked("input ABI packing mismatch")
    return path, records


def read_output_record(blob: bytes, index: int) -> dict[str, Any]:
    base = index * OUTPUT_BYTES
    data = blob[base : base + OUTPUT_BYTES]
    if len(data) != OUTPUT_BYTES:
        raise Blocked("truncated Metal output")
    offset = 0
    header = UINT4.unpack_from(data, offset); offset += 16
    names = (
        "constants", "initialState0", "initialState1", "invariantDiagnostics",
        "eventBL", "eventFutureK", "eventCanonical",
    )
    values: dict[str, Any] = {"header": list(header)}
    for name in names:
        values[name] = list(FLOAT4.unpack_from(data, offset)); offset += 16
    values["counts"] = list(UINT4.unpack_from(data, offset)); offset += 16
    values["integration"] = list(FLOAT4.unpack_from(data, offset)); offset += 16
    values["terminalState"] = list(FLOAT4.unpack_from(data, offset)); offset += 16
    if offset != OUTPUT_BYTES:
        raise Blocked("output ABI parser mismatch")
    return values


def wrap_delta(a: float, b: float) -> float:
    return abs(math.atan2(math.sin(a - b), math.cos(a - b)))


def relative_error(actual: float, expected: float) -> float:
    return abs(actual - expected) / max(abs(expected), 1.0e-12)


def vector_relative_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    return max(relative_error(x, y) for x, y in zip(actual, expected))


def endpoint_delta_score(
    left: dict[str, Any], right: dict[str, Any], reference: dict[str, Any],
) -> float:
    left_event = left["metal"]["eventBL"]
    right_event = right["metal"]["eventBL"]
    left_k = left["metal"]["eventFutureK"]
    right_k = right["metal"]["eventFutureK"]
    reference_r = max(abs(reference["eventBL"]["rM"]), 1.0e-12)
    k_delta = max(
        abs(a - b) / max(abs(expected), 1.0e-12)
        for a, b, expected in zip(left_k, right_k, reference["futureK"])
    )
    return max(
        abs(left_event[1] - right_event[1]) / reference_r / TOL["event_r_relative"],
        abs(left_event[2] - right_event[2]) / TOL["event_theta_abs"],
        wrap_delta(left_event[3], right_event[3]) / TOL["event_wrapped_phi_abs"],
        k_delta / TOL["event_k_relative"],
    )


def endpoint_float_floor_score(row: dict[str, Any]) -> float:
    eps = 2.0 ** -23
    ulps = TOL["float_convergence_floor_ulps"]
    reference = row["reference"]
    event = row["metal"]["eventBL"]
    event_k = row["metal"]["eventFutureK"]
    reference_r = max(abs(reference["eventBL"]["rM"]), 1.0e-12)
    k_floors = [
        ulps * eps * max(abs(value), 1.0) /
        max(abs(expected), 1.0e-12) / TOL["event_k_relative"]
        for value, expected in zip(event_k, reference["futureK"])
    ]
    return max(
        ulps * eps * max(abs(event[1]), 1.0) /
        reference_r / TOL["event_r_relative"],
        ulps * eps * max(abs(event[2]), 1.0) / TOL["event_theta_abs"],
        ulps * eps * max(abs(event[3]), 1.0) / TOL["event_wrapped_phi_abs"],
        *k_floors,
    )


def compare_rows(
    records: list[dict[str, Any]], metal_rows: list[dict[str, Any]],
    external: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    ext_by_pixel = {row["pixelOneBased"]: row for row in external["rows"]}
    comparisons: list[dict[str, Any]] = []
    for record, metal in zip(records, metal_rows):
        oracle = record["binary64Initial"]
        ref = ext_by_pixel[record["pixelOneBased"]]
        constants = metal["constants"]
        initial1 = metal["initialState1"]
        event = metal["eventBL"]
        event_k = metal["eventFutureK"]
        r_rel = relative_error(event[1], ref["eventBL"]["rM"])
        theta_abs = abs(event[2] - ref["eventBL"]["thetaRad"])
        phi_abs = wrap_delta(event[3], ref["eventBL"]["phiRad"])
        k_rel = vector_relative_error(event_k, ref["futureK"])
        comparison = {
            **record,
            "metal": metal,
            "reference": ref,
            "terminalExact": metal["header"][3] == 1,
            "metalInputErrors": {
                "lzAbs": abs(constants[1] - oracle["lzOverE"]),
                "qAbs": abs(constants[2] - oracle["qOverE2"]),
                "prAbs": abs(initial1[0] - oracle["prOverE"]),
                "pthetaAbs": abs(initial1[1] - oracle["pthetaOverE"]),
            },
            "eventErrors": {
                "rRelative": r_rel, "thetaAbs": theta_abs,
                "wrappedPhiAbs": phi_abs, "futureKMaxRelative": k_rel,
            },
            "eventNormalizedScore": max(
                r_rel / TOL["event_r_relative"],
                theta_abs / TOL["event_theta_abs"],
                phi_abs / TOL["event_wrapped_phi_abs"],
                k_rel / TOL["event_k_relative"],
            ),
            "outsideSeparatrixBand": not ref["insidePredeclaredSeparatrixBand"],
        }
        comparisons.append(comparison)

    levels_by_pixel: dict[int, list[dict[str, Any]]] = {}
    for row in comparisons:
        levels_by_pixel.setdefault(row["pixelOneBased"], []).append(row)
    convergence: dict[int, bool] = {}
    for pixel, rows in levels_by_pixel.items():
        rows.sort(key=lambda row: [name for name, _, _ in LEVELS].index(row["level"]))
        coarse_medium = endpoint_delta_score(rows[0], rows[1], rows[-1]["reference"])
        medium_fine = endpoint_delta_score(rows[1], rows[2], rows[-1]["reference"])
        float_floor = endpoint_float_floor_score(rows[-1])
        convergence[pixel] = (
            medium_fine < coarse_medium or
            (coarse_medium <= float_floor and medium_fine <= float_floor)
        )
        for row in rows:
            row["compositeRefinement"] = {
                "coarseMediumNormalizedDelta": coarse_medium,
                "mediumFineNormalizedDelta": medium_fine,
                "binary32FloorNormalized": float_floor,
                "strictDecreaseOrBothAtFloatFloor": convergence[pixel],
                "changesStepAndToleranceTogether": True,
                "observedOrderClaimAllowed": False,
            }

    fine = [row for row in comparisons if row["level"] == "fine"]
    fine_outside = [row for row in fine if row["outsideSeparatrixBand"]]
    outside = [row for row in comparisons if row["outsideSeparatrixBand"]]
    gates = {
        "metal_output_abi_exact": all(
            row["metal"]["header"][:3] == [2, OUTPUT_BYTES, row["recordId"]]
            for row in comparisons
        ),
        "all_values_finite": all(
            math.isfinite(value)
            for row in comparisons
            for name in ("constants", "initialState0", "initialState1", "invariantDiagnostics",
                         "eventBL", "eventFutureK", "eventCanonical", "integration", "terminalState")
            for value in row["metal"][name]
        ),
        "terminal_exact_outside_separatrix": all(
            row["terminalExact"] for row in outside
        ),
        "screen_constants_binary64": all(
            row["metalInputErrors"]["lzAbs"] <= TOL["metal_lz_abs"] and
            row["metalInputErrors"]["qAbs"] <= TOL["metal_q_abs"] and
            row["metalInputErrors"]["prAbs"] <= TOL["metal_initial_momentum_abs"] and
            row["metalInputErrors"]["pthetaAbs"] <= TOL["metal_initial_momentum_abs"]
            for row in comparisons
        ),
        "fine_event_coordinates_outside_separatrix": all(
            row["eventErrors"]["rRelative"] <= TOL["event_r_relative"] and
            row["eventErrors"]["thetaAbs"] <= TOL["event_theta_abs"] and
            row["eventErrors"]["wrappedPhiAbs"] <= TOL["event_wrapped_phi_abs"]
            for row in fine_outside
        ),
        "fine_event_future_k_outside_separatrix": all(
            row["eventErrors"]["futureKMaxRelative"] <= TOL["event_k_relative"]
            for row in fine_outside
        ),
        "external_event_null": all(
            row["reference"]["scaledNull"] <= TOL["external_scaled_null"]
            for row in comparisons
        ),
        "production_null_and_carter_drift": all(
            row["metal"]["invariantDiagnostics"][0] <= TOL["max_scaled_null"] and
            row["metal"]["invariantDiagnostics"][1] <= TOL["max_scaled_null"] and
            row["metal"]["invariantDiagnostics"][2] <= TOL["max_carter_drift_abs"] and
            abs(row["metal"]["eventCanonical"][2] - row["metal"]["constants"][2]) <=
            TOL["max_carter_drift_abs"]
            for row in comparisons
        ),
        "three_level_composite_refinement_outside_separatrix": all(
            convergence[row["pixelOneBased"]] for row in fine_outside
        ),
    }
    return comparisons, gates


def selected_frozen_gate(external: dict[str, Any]) -> dict[str, Any]:
    selected = next(row for row in external["rows"] if row["pixelOneBased"] == 89)
    expected = {
        "rM": 3.7421350801672313,
        "thetaRad": 0.5 * math.pi,
        "phiRad": -3.6743494112834645,
        "lzOverE": 4.059494080239556,
        "qOverE2": 6.1695703125,
    }
    errors = {
        "rAbs": abs(selected["eventBL"]["rM"] - expected["rM"]),
        "thetaAbs": abs(selected["eventBL"]["thetaRad"] - expected["thetaRad"]),
        "phiAbs": abs(selected["eventBL"]["phiRad"] - expected["phiRad"]),
        "lzAbs": abs(selected["lzOverE"] - expected["lzOverE"]),
        "qAbs": abs(selected["qOverE2"] - expected["qOverE2"]),
    }
    return {
        "expected": expected, "errors": errors,
        "dependencyOnPriorTemporaryEvidence": False,
        "expectedValuesFrozenInBenchmarkSource": True,
        "eventExact": max(errors.values()) <= TOL["selected_frozen_event_abs"],
    }


def artifact_hashes(paths: Sequence[Path], base: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            try:
                key = str(path.relative_to(base))
            except ValueError:
                key = str(path)
            result[key] = sha256_file(path)
    return result


def write_report(metrics: dict[str, Any], path: Path) -> None:
    lines = [
        "# Production Metal vs pinned grtrans Kerr ray equality",
        "", f"Result: **{metrics['status']}**", "",
        "This is a direct dispatch from the precise Release default.metallib.",
        "Pinned geokerr propagates infinity to the fixed first-valid standard=1,",
        "uout=1e-3 checkpoint; production Metal begins at that unrepaired canonical",
        "state. Infinity-to-checkpoint propagation is explicitly outside this claim.",
        "It records five predeclared a=0.9 first-equatorial rays. Exact terminal,",
        "endpoint, and composite-refinement gates apply to the four rays outside the",
        "predeclared separatrix band; the frozen interior ray remains diagnostic.",
        "This is not",
        "whole-image, signed-spin, polar-camera, critical-curve, spectrum, or GRRT promotion.",
        "", "## Hard gates", "",
    ]
    lines += [f"- `{name}`: `{passed}`" for name, passed in metrics["hardGates"].items()]
    schwarz_budget = metrics["normalRenderBudgetEnvelopes"]["schwarzschild"]
    low_budget = metrics["normalSchwarzschildLowBudgetNegativeControl"]
    lines += [
        "", "## Ordinary-render terminal envelope", "",
        (
            f"- Schwarzschild production smoke: maxSteps="
            f"{schwarz_budget['publicMaxSteps']}, nominal affine ceiling="
            f"{schwarz_budget['nominalMaxAffineSpanM']:.0f} M, configured "
            f"escape radius={schwarz_budget['configuredEscapeRadiusM']:.0f} M."
        ),
        (
            "- Predecessor 3,200-step negative control: "
            f"exit={low_budget['exitCode']}, failures="
            f"{low_budget['failureCounts']}."
        ),
        "", "## Finest endpoint errors", "",
    ]
    for row in metrics["comparisons"]:
        if row["level"] != "fine":
            continue
        e = row["eventErrors"]
        lines.append(
            f"- pixel {row['pixelOneBased']}: r_rel={e['rRelative']:.6e}, "
            f"theta={e['thetaAbs']:.6e}, phi={e['wrappedPhiAbs']:.6e}, "
            f"k_rel={e['futureKMaxRelative']:.6e}"
        )
    lines += [
        "", "## Preserved far-field failure", "",
        "The predecessor r=10,125,000 M direct-screen run remains FAIL-SCOPED:",
        "all 15 Metal records terminated InvalidState (status 4) with zero accepted",
        "steps. Binary32 Boyer-Lindquist RHS intermediates overflow at that radius;",
        "shrinking h cannot cure a non-finite derivative. Evidence:",
        "`/private/tmp/bh_production_grtrans_ray_equality_final_v2_20260720`",
        "", "Scientific promotion remains false. The separatrix band, signed spin,",
        "exact-polar mapping, higher-order crossings, and independent Gyoto corpus remain open.", "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    external = execute_external(
        args.docker, args.reference_root.resolve(), out_dir, args.reuse_external
    )
    selected_frozen = selected_frozen_gate(external)

    if args.no_build:
        raise Blocked("--no-build is not accepted for the dual hook-on/off evidence run")
    if (args.prebuilt_off_binary is None) != (args.prebuilt_off_metallib is None):
        raise Blocked("--prebuilt-off-binary and --prebuilt-off-metallib must be supplied together")
    if args.prebuilt_off_manifest is not None and args.prebuilt_off_binary is None:
        raise Blocked("--prebuilt-off-manifest requires the prebuilt binary/metallib pair")
    before_hashes = source_hashes()
    if args.prebuilt_off_binary is not None:
        build_off = inspect_prebuilt_hook_off(
            args.prebuilt_off_binary, args.prebuilt_off_metallib,
            args.derived_off, quiet=args.quiet,
            binding_path=out_dir / "prebuilt_hook_off_binding.json",
            frozen_manifest=args.prebuilt_off_manifest,
        )
    else:
        build_off = build_release(
            args.derived_off.resolve(), enable_hook=False, quiet=args.quiet,
            log_path=out_dir / "release_hook_off_build.log",
        )
    normal_off = run_normal(
        build_off, out_dir / "normal_hook_off", args.quiet, "kerr"
    )
    normal_schwarzschild_low_budget = run_schwarzschild_budget_negative_control(
        build_off, out_dir / "normal_schwarzschild_low_budget_negative", args.quiet
    )
    normal_schwarzschild_off = run_normal(
        build_off, out_dir / "normal_schwarzschild_hook_off",
        args.quiet, "schwarzschild"
    )
    build_on = build_release(
        args.derived_on.resolve(), enable_hook=True, quiet=args.quiet,
        log_path=out_dir / "release_hook_on_build.log",
    )
    normal_on = run_normal(
        build_on, out_dir / "normal_hook_on", args.quiet, "kerr"
    )
    normal_schwarzschild_on = run_normal(
        build_on, out_dir / "normal_schwarzschild_hook_on",
        args.quiet, "schwarzschild"
    )

    runner = compile_runner(out_dir)
    library_probe = run_library_probe(runner, build_off, build_on, out_dir)
    input_path, input_records = write_inputs(out_dir, external)
    output_path = out_dir / "metal_outputs.bin"
    run([
        str(runner["binary"]), str(build_on["metallib"]),
        normal_on["paths"]["packedParams"], str(input_path), str(output_path),
        str(len(input_records)),
    ])
    output_blob = output_path.read_bytes()
    if len(output_blob) != len(input_records) * OUTPUT_BYTES:
        raise Blocked("Metal output byte count mismatch")
    metal_rows = [read_output_record(output_blob, index) for index in range(len(input_records))]
    comparisons, comparison_gates = compare_rows(input_records, metal_rows, external)

    after_hashes = source_hashes()
    source_stable = before_hashes == after_hashes
    prebuilt_product_stable = (
        not build_off.get("prebuiltProduct", False) or
        (
            sha256_file(Path(build_off["binary"])) == build_off["binarySha256"] and
            sha256_file(Path(build_off["metallib"])) == build_off["metallibSha256"] and
            (
                build_off.get("frozenManifest") is None or
                sha256_file(Path(build_off["frozenManifest"])) ==
                build_off.get("frozenManifestSha256")
            )
        )
    )
    normal_exact = compare_normal_outputs(
        normal_off, normal_on, build_off, build_on
    )
    normal_schwarzschild_exact = compare_normal_outputs(
        normal_schwarzschild_off, normal_schwarzschild_on,
        build_off, build_on
    )
    normal_kerr_budget = normal_budget_envelope("kerr", normal_off["command"])
    normal_schwarzschild_budget = normal_budget_envelope(
        "schwarzschild", normal_schwarzschild_off["command"]
    )
    external_constant_gate = all(
        row["lzScreenAbsError"] <= TOL["external_screen_constant_abs"] and
        row["qScreenAbsError"] <= TOL["external_screen_constant_abs"]
        for row in (
            ext.parse_geodesic_prefix(
                out_dir / "external" / f"geodebug_{pixel:04d}_a.txt"
            )
            for pixel, _, _, _ in CORPUS
        )
    )
    external_screen_gate = all(
        abs(row["alphaBetaM"][0] - alpha) <= TOL["external_screen_constant_abs"] and
        abs(row["alphaBetaM"][1] - beta) <= TOL["external_screen_constant_abs"] and
        abs(row["spin"] - 0.9) <= TOL["external_screen_constant_abs"] and
        abs(row["mu"] - 0.5) <= TOL["external_screen_constant_abs"]
        for row, (_, alpha, beta, _) in zip(external["rows"], CORPUS)
    )
    checkpoint_gate = all(
        row["checkpoint"]["npts"] >= CHECKPOINT_NUP and
        row["checkpoint"]["checkpointNup"] == CHECKPOINT_NUP and
        row["checkpoint"]["checkpointUout"] == CHECKPOINT_UOUT and
        row["checkpoint"]["selectionRule"] ==
        "first valid standard=1 output at fixed uout=1e-3" and
        row["checkpointRepeatStablePhysicalPrefixExact"] and
        row["checkpoint"]["scaledNullResidual"] <= TOL["external_scaled_null"] and
        abs(row["checkpoint"]["lzOverE"] - row["lzOverE"]) <=
        TOL["external_screen_constant_abs"] and
        abs(row["checkpoint"]["carterQOverE2"] - row["qOverE2"]) <=
        TOL["external_screen_constant_abs"]
        for row in external["rows"]
    )
    package_gate = all(
        external["packages"].get(name, {}).get("version") == version and
        external["packages"].get(name, {}).get("architecture") == "arm64"
        for name, version in ext.EXPECTED_PACKAGES.items()
    )
    hard_gates: dict[str, bool] = {
        "source_hashes_stable_during_run": source_stable,
        "pinned_grtrans_commit_archive_binary": (
            external["reference"]["commit"] == ext.GRTRANS_COMMIT and
            external["reference"]["gitArchiveSha256"] == ext.GRTRANS_GIT_ARCHIVE_SHA256 and
            external["binarySha256"] == ext.EXPECTED_HASHES["grtrans_binary"]
        ),
        "external_source_mounted_read_only_and_clean": (
            external["sourceMountMode"] == "read-only" and
            not external["reference"]["trackedSourceModified"]
        ),
        "external_corpus_executed_this_invocation": external["corpusExecutedThisInvocation"],
        "external_repeat_stable_prefixes_byte_exact": external["repeatStablePrefixesByteExact"],
        "external_container_packages_exact": package_gate,
        "external_predeclared_screen_rows_exact": external_screen_gate,
        "external_predeclared_finite_checkpoint_exact": checkpoint_gate,
        "external_screen_constants_binary64": external_constant_gate,
        "selected_external_event_matches_source_frozen_values": selected_frozen["eventExact"],
        "precise_release_fast_math_off": build_off["fastMathNo"] and build_on["fastMathNo"],
        "prebuilt_hook_off_fresh_when_supplied": (
            not build_off.get("prebuiltProduct", False) or
            (
                build_off["prebuiltBinding"]["binaryNewerThanProductionSources"] and
                build_off["prebuiltBinding"]["metallibNewerThanMetalSources"]
            )
        ),
        "prebuilt_hook_off_product_hashes_stable_during_run": prebuilt_product_stable,
        "frozen_manifest_product_and_sources_exact_when_supplied": (
            build_off.get("frozenManifest") is None or
            (
                build_off["prebuiltBinding"]["frozenManifestProductMatches"] and
                build_off["prebuiltBinding"]["frozenManifestSourcesMatchCurrent"]
            )
        ),
        "frozen_manifest_metal_sources_exact_when_supplied": (
            build_off.get("frozenManifest") is None or
            build_off["prebuiltBinding"]["frozenManifestMetalSourcesMatchCurrent"]
        ),
        "reference_kernel_is_explicit_opt_in_only": (
            not build_off["preprocessorDefinitionPresent"] and
            build_on["preprocessorDefinitionPresent"] and
            library_probe["exactOptInFunctionTableDelta"]
        ),
        "packed_abi_passed_both_builds": (
            "passed" in build_off["abiStdout"].lower() and
            "passed" in build_on["abiStdout"].lower()
        ),
        "normal_collision_metadata_image_params_exact_hook_off_on": (
            all(normal_exact.values()) and
            normal_off["collisionSummary"] == normal_on["collisionSummary"] and
            normal_off["collisionSummary"]["noUnsetTerminal"] and
            normal_off["collisionSummary"]["physicalTerminalsOnly"]
        ),
        "normal_kerr_budget_command_remains_3200": (
            normal_kerr_budget["publicMaxSteps"] == NORMAL_MAX_STEPS["kerr"]
            and normal_kerr_budget["requestedHM"] == NORMAL_H_M
        ),
        "normal_schwarzschild_budget_encloses_configured_escape_radius": (
            normal_schwarzschild_budget["publicMaxSteps"] ==
            NORMAL_MAX_STEPS["schwarzschild"]
            and normal_schwarzschild_budget["configuredEscapeRadiusM"] == 600.0
            and normal_schwarzschild_budget["nominalMaxAffineSpanM"] == 640.0
            and normal_schwarzschild_budget[
                "nominalSpanOverConfiguredEscapeRadius"
            ] > 1.0
        ),
        "normal_schwarzschild_low_budget_negative_control_fails_closed": (
            normal_schwarzschild_low_budget["expectedFailure"]
            and normal_schwarzschild_low_budget["exitCode"] != 0
            and normal_schwarzschild_low_budget["stepLimitFailureObserved"]
            and normal_schwarzschild_low_budget["failureCounts"] == {
                "unset": 0,
                "invalid": 0,
                "stepLimit": 8,
                "adaptiveReject": 0,
                "consistencyFailures": 0,
            }
            and normal_schwarzschild_low_budget["budgetEnvelope"][
                "publicMaxSteps"
            ] == NORMAL_SCHWARZSCHILD_LOW_BUDGET_STEPS
            and normal_schwarzschild_low_budget["budgetEnvelope"][
                "nominalMaxAffineSpanM"
            ] == 128.0
            and normal_schwarzschild_low_budget["budgetEnvelope"][
                "nominalSpanOverConfiguredEscapeRadius"
            ] < 1.0
        ),
        "normal_schwarzschild_collision_metadata_image_params_exact_hook_off_on": (
            bool(normal_schwarzschild_exact) and
            all(normal_schwarzschild_exact.values()) and
            normal_schwarzschild_off["collisionSummary"] ==
            normal_schwarzschild_on["collisionSummary"] and
            normal_schwarzschild_off["collisionSummary"]["noUnsetTerminal"] and
            normal_schwarzschild_off["collisionSummary"]["physicalTerminalsOnly"]
        ),
        **comparison_gates,
    }
    passed = all(hard_gates.values())

    metrics: dict[str, Any] = {
        "schema": "production_grtrans_ray_equality_v3",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-SCOPED" if passed else "FAIL-SCOPED",
        "passed": passed,
        "scope": "Five predeclared Kerr a=0.9, mu=0.5 finite-checkpoint-to-first-equatorial rays; precise Release Metal vs pinned grtrans/geokerr",
        "corpusRule": {
            "pixelsOneBased": [pixel for pixel, _, _, _ in CORPUS],
            "rows": [list(row) for row in CORPUS],
            "separatrixImpactBandM": list(SEPARATRIX_IMPACT_BAND_M),
            "postSelectionAllowed": False,
        },
        "tolerancesFrozenBeforeExecution": TOL,
        "levels": [dict(name=name, hM=h, tolerance=tol) for name, h, tol in LEVELS],
        "sourceHashesBefore": before_hashes,
        "sourceHashesAfter": after_hashes,
        "external": external,
        "selectedFrozenGate": selected_frozen,
        "buildHookOff": {k: str(v) if isinstance(v, Path) else v for k, v in build_off.items()},
        "buildHookOn": {k: str(v) if isinstance(v, Path) else v for k, v in build_on.items()},
        "normalHookOff": normal_off,
        "normalHookOn": normal_on,
        "normalExact": normal_exact,
        "normalSchwarzschildHookOff": normal_schwarzschild_off,
        "normalSchwarzschildHookOn": normal_schwarzschild_on,
        "normalSchwarzschildExact": normal_schwarzschild_exact,
        "normalSchwarzschildLowBudgetNegativeControl": (
            normal_schwarzschild_low_budget
        ),
        "normalRenderBudgetEnvelopes": {
            "kerr": normal_kerr_budget,
            "schwarzschild": normal_schwarzschild_budget,
            "deprecatedContinueAfterFailureFlagWasSet": (
                args.continue_after_schwarzschild_smoke_failure
            ),
        },
        "libraryProbe": library_probe,
        "runner": {k: str(v) if isinstance(v, Path) else v for k, v in runner.items()},
        "inputABI": {"schema": "KerrReferenceRayInputV2", "bytes": INPUT_STRUCT.size,
                     "path": str(input_path), "sha256": sha256_file(input_path)},
        "outputABI": {"schema": "KerrReferenceRayOutputV2", "bytes": OUTPUT_BYTES,
                      "path": str(output_path), "sha256": sha256_file(output_path)},
        "comparisons": comparisons,
        "hardGates": hard_gates,
        "claims": {
            "externalGrtransExecutableExecuted": True,
            "productionPreciseReleaseMetallibDispatched": True,
            "productionMetalRayCompared": True,
            "normalRendererDispatchUnchangedProved": (
                library_probe["exactOptInFunctionTableDelta"] and
                all(normal_exact.values()) and
                bool(normal_schwarzschild_exact) and
                all(normal_schwarzschild_exact.values())
            ),
            "defaultReleaseContainsReferenceKernel": library_probe["payload"]["offContainsReference"],
            "optInReleaseContainsReferenceKernel": library_probe["payload"]["onContainsReference"],
            "normalRendererOutputByteIdenticalHookOffOn": (
                all(normal_exact.values()) and
                bool(normal_schwarzschild_exact) and
                all(normal_schwarzschild_exact.values())
            ),
            "projectRendererImageEquality": False,
            "projectRendererSpectrumEquality": False,
            "criticalCurveCompared": False,
            "higherOrderCrossingsCompared": False,
            "signedSpinCompared": False,
            "exactPolarCameraCompared": False,
            "scientificPromotionPassed": False,
        },
        "scientificPromotionPassed": False,
        "diagnostics": {
            "terminalExactEntireCorpusAllLevels": all(
                row["terminalExact"] for row in comparisons
            ),
            "selectedRayInsidePredeclaredSeparatrixBand": True,
            "selectedRayDirectEqualityIsNotPromotionGate": True,
            "predecessorFarFieldFailure": {
                "status": "FAIL-SCOPED",
                "evidencePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v2_20260720",
                "metricsSha256": "1a9d2e092c844ccb0fc0401726b1123b28ee73b0e6df7e43f3eb3385653d2ec4",
                "allMetalRaysStatus": 4,
                "acceptedStepsAll": 0,
                "observerRadiusM": 10125000.0,
                "cause": "binary32 asymptotic Boyer-Lindquist RHS overflow: (Sigma*Delta)^2 and quotient terms are non-finite; step shrinking cannot repair it",
                "preservedNotReplaced": True,
            },
            "predecessorFiniteCheckpointFailure": {
                "status": "FAIL-SCOPED",
                "evidencePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v3_20260720",
                "metricsSha256": "ece32c9795e96fb5ae3385fb8f7e51588f99cf427d60225cf37163266954bc8f",
                "failedGate": "fine_event_coordinates_outside_separatrix",
                "pixelOneBased": 61,
                "thetaAbs": 2.233584853605919e-5,
                "wrappedPhiAbs": 2.0637716134497954e-5,
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootCompileFailure": {
                "status": "FAIL-PERFORMANCE",
                "evidencePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v4_20260720",
                "samplePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v4_20260720/schwarzschild_off_metal_jit_sample.txt",
                "sampleSha256": "2c143402902adbf25931d6d860153b707d20386fc5be05906318c1b91452e54c",
                "location": "RenderSetup.prepare -> newComputePipelineState -> MTLCompiler compileFunctionRequest",
                "rayDispatchStarted": False,
                "mitigation": "clang loop unroll disabled; numerical loop policy unchanged",
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootCompileFailureV4b": {
                "status": "FAIL-PERFORMANCE",
                "evidencePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v4b_20260720",
                "samplePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v4b_20260720/schwarzschild_off_2m26_sample.txt",
                "sampleSha256": "ef333e252342bd84e5973c2bc9728135f2120442559405e6b1eb2ad819f0f6c3",
                "terminatedAfterSeconds": 331.0,
                "location": "RenderSetup.prepare -> newComputePipelineState -> MTLCompiler compileFunctionRequest",
                "rayDispatchStarted": False,
                "mitigation": "replace nextafter with exact ordered-positive-float bit adjacency and use a runtime safeguarded root loop",
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootBitAdjacencyTimeout": {
                "status": "FAIL-PERFORMANCE",
                "evidencePath": "/private/tmp/bh_geo2_surface_root_bits_timeout_repro",
                "logPath": "/private/tmp/bh_geo2_surface_root_bits_timeout_repro/surface_root_bits_quick_timeout.log",
                "logSha256": "73ecfcf183dbb5522f116d75c3e76d7410051cf7fb49ad7def1c84d5c78467d6",
                "timeoutSeconds": 30.02,
                "exitCode": 124,
                "rayDispatchStarted": False,
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootMax14Timeout": {
                "status": "FAIL-PERFORMANCE",
                "evidencePath": "/private/tmp/bh_geo2_surface_root_max14_quick_v2_20260720",
                "buildLogPath": "/private/tmp/bh_geo2_surface_root_max14_quick_v2_20260720/release_build.log",
                "buildLogSha256": "90481e2121748fbb5dc182b38fc01b02fa4169072c64cc89094944cb828c66b2",
                "runLogPath": "/private/tmp/bh_geo2_surface_root_max14_quick_v2_20260720/schwarzschild/run_time_and_stderr.log",
                "runLogSha256": "8aa7f0ee1c732613b1b7dd243aeebbf041ff8ed6ceb770c1c6a8afb9bd5c109e",
                "timeoutSeconds": 30.01,
                "rayDispatchStarted": False,
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootMax12Timeout": {
                "status": "FAIL-PERFORMANCE",
                "evidencePath": "/private/tmp/bh_geo2_surface_root_max12_quick_20260720",
                "buildLogPath": "/private/tmp/bh_geo2_surface_root_max12_quick_20260720/release_build.log",
                "buildLogSha256": "ac8120a1a4e332431facbecfabfa2aaec0e0dee5823e05fc8a494b815fa08329",
                "runLogPath": "/private/tmp/bh_geo2_surface_root_max12_quick_20260720/schwarzschild/run_time_and_stderr.log",
                "runLogSha256": "50d0014a145a46cca40c9e1f910ddf1c64b785fdee5fc6a8c7a59afbf8e16a69",
                "timeoutSeconds": 30.68,
                "exitCode": 124,
                "rayDispatchStarted": False,
                "preservedNotReplaced": True,
            },
            "predecessorSurfaceRootStaleCandidateFailureV5": {
                "status": "FAIL-SCOPED",
                "evidencePath": "/private/tmp/bh_production_grtrans_ray_equality_final_v5_20260720",
                "metricsSha256": "dc8050ab7ed791b30f726c5414dd1f4513d4692923bef249f25ef9841ac67092",
                "failedGates": [
                    "terminal_exact_outside_separatrix",
                    "fine_event_coordinates_outside_separatrix",
                    "fine_event_future_k_outside_separatrix",
                    "production_null_and_carter_drift",
                ],
                "cause": "the minimum-residual probe from an early contraction could lie outside the final bracket and was rejected instead of evaluating a final in-bracket event",
                "preservedNotReplaced": True,
            },
            "surfaceRootPolicy": {
                "currentMidpointContractions": 5,
                "currentFinalSecantEvaluations": 1,
                "currentMaxSameOriginDP45Evaluations": 6,
                "currentExactArithmeticBracketFractionUpperBoundBeforeFinalProposal": 2.0 ** -5,
                "algorithm": "five same-origin DP45 midpoint contractions followed by one same-origin DP45 secant evaluation inside the contracted bracket",
                "higherEvaluationCandidatesPromotionAllowed": False,
                "staleCandidatePromotionAllowed": False,
                "returnedEventMustRemainInsideFinalBracket": True,
                "eventResidualTolerance": 4.0e-6,
                "embeddedErrorGate": "max(parentTolerance, 1e-6)",
                "scaledNullGate": "max(8*embeddedErrorGate, 5e-5)",
                "eventOwnership": "half-open affine interval (left,right]; an emitting-annulus launch point fails closed on the host and in the root solver",
                "unresolvedParentStepPolicy": "retry the uncommitted parent step at h/2; terminal InvalidState only when the retry reaches hMin",
                "annulusSupportGate": "final bracket endpoints and returned event must agree, with finite strict same-sign Hamiltonian dr/dlambda at those three states",
                "radialCertificateStatus": "conservative three-state turning ambiguity rejection; not an interval proof of the complete between-probe radial excursion",
                "nextSolverRequirement": "replace the three-state radial-rate gate with a radial-potential or interval enclosure and add a certified earliest-event ordering gate",
                "thetaProjectionApplied": False,
                "referenceMatchedCorrectionApplied": False,
                "compilerUnrollDisabled": True,
            },
            "infinityToCheckpointComparedByProductionMetal": False,
        },
        "residualRisks": [
            "Infinity-to-checkpoint propagation is external-only and is not compared against production Metal.",
            "The corpus is one positive spin and one inclination, with direct first-equatorial events only.",
            "The frozen selected ray lies inside the conservative separatrix audit band; four outer controls lie outside it.",
            "No shadow critical curve, higher-order crossing, negative spin, exact-polar camera, or finite moving observer is compared.",
            "No image, spectrum, emissivity, absorption, polarization, or GRMHD transfer equality is claimed.",
        ],
    }
    metrics_path = out_dir / "production_grtrans_ray_equality_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path = out_dir / "PRODUCTION_GRTRANS_RAY_EQUALITY_REPORT.md"
    write_report(metrics, report_path)
    manifest_paths = [
        Path(__file__).resolve(), input_path, output_path,
        build_off["binary"], build_off["metallib"],
        build_on["binary"], build_on["metallib"],
        Path(build_off["buildLogPath"]), Path(build_on["buildLogPath"]),
        runner["source"], runner["binary"], runner["probeSource"],
        runner["probeBinary"], Path(library_probe["path"]), metrics_path, report_path,
    ] + [Path(path) for path in normal_off["paths"].values()] + [
        Path(path) for path in normal_on["paths"].values()
    ] + [Path(path) for path in normal_schwarzschild_off["paths"].values()] + [
        Path(path) for path in normal_schwarzschild_on["paths"].values()
    ] + [
        path for path in (out_dir / "external").iterdir() if path.is_file()
    ] + [Path(external["binaryPath"])]
    manifest = {
        "schema": "production_grtrans_ray_equality_manifest_v1",
        "generatedAtUTC": metrics["generatedAtUTC"],
        "status": metrics["status"],
        "artifactSha256": artifact_hashes(manifest_paths, out_dir),
        "metricsSha256": sha256_file(metrics_path),
        "reportSha256": sha256_file(report_path),
        "scientificPromotionPassed": False,
    }
    manifest_path = out_dir / "production_grtrans_ray_equality_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not args.quiet:
        print(f"production Metal vs grtrans: {metrics['status']}")
        print(f"metrics: {metrics_path}")
        print(f"manifest: {manifest_path}")
        print(f"report: {report_path}")
    if not passed:
        failed = [name for name, ok in hard_gates.items() if not ok]
        raise SystemExit("failed scoped gates: " + ", ".join(failed))


if __name__ == "__main__":
    try:
        main()
    except Blocked as exc:
        print(f"production grtrans ray equality blocked: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
