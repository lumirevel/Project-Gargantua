#!/usr/bin/env python3
"""CAM-0: compare production Metal pinhole rays with pinned pbrt-v4.

The comparison boundary is the observer's local orthonormal rest frame.  pbrt
does not define the curved spacetime observer or any GR transport.  This gate
executes the pinned, unmodified PerspectiveCamera::GenerateRay and
GenerateRayDifferential implementations through a separately linked probe,
then compares them to the existing production ``--observer-ray-diagnostics``
Metal path and to an independent binary64 pinhole construction.

The production comparison is intentionally limited to the pinhole launch that
the renderer actually implements.  A separate frozen pbrt thin-lens corpus is
checked against an independent binary64 paraxial construction, including lens
origin, focal-plane intersection, ray differentials, and pbrt's analytic
camera-importance/PDF terms.  It is reference evidence, not a claim that the
production renderer already launches finite-aperture rays.  Realistic lens
stacks, scene-to-film spectral irradiance, exposure, and noise remain
explicitly unvalidated.
"""

from __future__ import annotations

from metal_trace_source import trace_source_files

import argparse
import hashlib
import json
import math
import os
import platform
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
PBRT_COMMIT = "5f7a606806a4ac7b939131ded9d7a30ebd02416e"
PBRT_REPOSITORY = "https://github.com/mmp/pbrt-v4.git"
PBRT_ARCHIVE_URL = (
    "https://github.com/mmp/pbrt-v4/archive/"
    f"{PBRT_COMMIT}.tar.gz"
)
PBRT_ARCHIVE_SHA256 = "c12c27f6a6022608f177c1769b97f0aef3b47b782faf19d8e596b358480329a7"
PBRT_GIT_ARCHIVE_TAR_SHA256 = "af819239706e7fd03a09a0698f396b79413d1696d6d55bb04443d3ce04307545"
IMATH_COMMIT = "c0396a055a01bc537d32f435aee11a9b7ed6f0b5"
IMATH_GIT_ARCHIVE_TAR_SHA256 = "42b95856f39fd27cb30e26ef0e77ec5ad6b37c83ec9c2571914a7c9f0397daa0"
DEFLATE_COMMIT = "495fee110ebb48a5eb63b75fd67e42b2955871e2"
DEFLATE_GIT_ARCHIVE_TAR_SHA256 = "44628a651cff5b86a9daa2a9c189f65de4e8e3421fe0412d1a27e95d6b6da822"
# OpenEXR's pinned build intentionally changes only symbol visibility in this
# fetched header.  Freeze the resulting bytes so that this is not a hidden
# dirty dependency.
DEFLATE_OPENEXR_PATCHED_HEADER_SHA256 = "689f4d142254ac594a07b3e999569022a19d1753f95584b674a1caa1bbe83db0"
CMAKE_VERSION = "3.31.6"

DEFAULT_SOURCE = Path(f"/private/tmp/bh_cam0_pbrt_{PBRT_COMMIT[:12]}")
DEFAULT_BUILD = Path(f"/private/tmp/bh_cam0_pbrt_build_{PBRT_COMMIT[:12]}_double_arm64")
DEFAULT_ARCHIVE = Path(f"/private/tmp/pbrt-v4-{PBRT_COMMIT}.tar.gz")
DEFAULT_CMAKE_VENV = Path(f"/private/tmp/bh_cam0_cmake_{CMAKE_VERSION}")
DEFAULT_DERIVED_DATA = Path("/private/tmp/BlackholeDD_cam0_pbrt")
DEFAULT_OUT_DIR = Path("/private/tmp/bh_camera_pbrt")

PROBE_SOURCE = ROOT / "scripts" / "pbrt_camera_probe.cpp"
CMAKE_INJECT = ROOT / "scripts" / "pbrt_camera_probe_cmake_inject.cmake"
COLLISION = struct.Struct("<IffI4f4f4f")

# Frozen before running the comparison.  These are stricter than the CAM-0
# matrix's 0.01-pixel footprint cap and retain an explicit float allowance for
# the production Metal path.
TOLERANCES: dict[str, float] = {
    "pbrt_binary64_direction_abs": 5.0e-12,
    "pbrt_binary64_origin_abs": 5.0e-12,
    "pbrt_generate_vs_differential_abs": 5.0e-12,
    "production_float_direction_abs": 1.0e-6,
    "pixel_footprint": 1.0e-2,
    "differential_refinement_ratio_min": 3.9,
    "differential_refinement_ratio_max": 4.1,
    "pbrt_thin_lens_direction_abs": 5.0e-12,
    "pbrt_thin_lens_origin_abs": 5.0e-12,
    "pbrt_thin_lens_focus_abs": 5.0e-12,
    "pbrt_importance_pdf_relative": 5.0e-12,
}


@dataclass(frozen=True)
class CameraCase:
    name: str
    width: int
    height: int
    fov_degrees: float
    roll_degrees: float
    camera: tuple[float, float, float]


@dataclass(frozen=True)
class ThinLensCase:
    name: str
    camera_case: str
    lens_radius: float
    focal_distance: float


# The first three fixtures are a fixed 16:9 camera at factors 1, 4, and 16.
# The remaining fixtures freeze exact-axis/square, portrait, and ultrawide
# convention stress cases.  This declaration is evaluated before any output.
CASES: tuple[CameraCase, ...] = (
    CameraCase("scale_16x9", 16, 9, 58.0, -18.0, (10.0, 0.0, 3.0)),
    CameraCase("scale_64x36", 64, 36, 58.0, -18.0, (10.0, 0.0, 3.0)),
    CameraCase("scale_256x144", 256, 144, 58.0, -18.0, (10.0, 0.0, 3.0)),
    CameraCase("square_exact_axis", 33, 33, 90.0, 0.0, (0.0, 0.0, 10.0)),
    CameraCase("portrait_rolled", 15, 24, 37.0, 63.0, (-7.0, 4.0, 6.0)),
    CameraCase("ultrawide_oblique", 41, 11, 105.0, -127.0, (5.0, -9.0, 2.0)),
)


# These values and lens samples are declared before the reference executable is
# run.  Both cases are paraxial PerspectiveCamera fixtures, not RealisticCamera
# lens-stack fixtures.
THIN_LENS_CASES: tuple[ThinLensCase, ...] = (
    ThinLensCase("thin_lens_oblique", "scale_64x36", 0.37, 7.5),
    ThinLensCase("thin_lens_axis", "square_exact_axis", 0.21, 13.0),
)

THIN_LENS_SAMPLES: tuple[tuple[str, float, float], ...] = (
    ("lens_center", 0.5, 0.5),
    ("lens_northwest", 0.125, 0.875),
    ("lens_east", 0.9, 0.3),
    ("lens_southwest", 0.23, 0.17),
    ("lens_northeast", 0.73, 0.82),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pbrt-source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--pbrt-build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--pbrt-archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument(
        "--pbrt-arch",
        choices=("arm64", "x86_64"),
        default="arm64",
        help="architecture of the external pbrt probe (CAM-0 defaults to Apple Silicon)",
    )
    parser.add_argument("--cmake", type=Path)
    parser.add_argument("--cmake-venv", type=Path, default=DEFAULT_CMAKE_VENV)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED_DATA)
    parser.add_argument("--no-renderer-build", action="store_true")
    parser.add_argument("--jobs", type=int, default=max(1, min(8, os.cpu_count() or 1)))
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def command_uses_path(command: str, path: Path) -> bool:
    """Match the two spellings macOS may use for its temporary directory."""
    value = str(path)
    candidates = {value}
    if value.startswith("/private/"):
        candidates.add(value[len("/private") :])
    elif value.startswith("/tmp/"):
        candidates.add(f"/private{value}")
    return any(candidate in command for candidate in candidates)


def command_sha256(command: Sequence[str | Path], *, cwd: Path = ROOT) -> str:
    process = subprocess.Popen(
        [str(item) for item in command],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    digest = hashlib.sha256()
    for block in iter(lambda: process.stdout.read(1 << 20), b""):
        digest.update(block)
    stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
    returncode = process.wait()
    if returncode != 0:
        raise RuntimeError(f"hash command failed ({returncode}): {stderr.strip()}")
    return digest.hexdigest()


def run(
    command: Sequence[str | Path],
    *,
    cwd: Path = ROOT,
    input_text: str | None = None,
    check: bool = True,
    quiet: bool = False,
    commands: list[list[str]] | None = None,
) -> subprocess.CompletedProcess[str]:
    cmd = [str(item) for item in command]
    if commands is not None:
        commands.append(cmd)
    if not quiet:
        print("+", " ".join(cmd), flush=True)
    completed = subprocess.run(
        cmd,
        cwd=str(cwd),
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )
    if not quiet or completed.returncode != 0:
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"command failed with exit {completed.returncode}: {' '.join(cmd)}"
        )
    return completed


def command_output(command: Sequence[str | Path], *, cwd: Path = ROOT) -> str:
    completed = subprocess.run(
        [str(item) for item in command],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        return f"unavailable (exit {completed.returncode}): {completed.stderr.strip()}"
    # Preserve leading whitespace: ``git submodule status`` uses the first
    # column as a provenance state marker (space means the pinned commit).
    return completed.stdout.rstrip()


def atomic_download(url: str, destination: Path, commands: list[list[str]]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    command = ["curl", "-L", "--fail", "--silent", "--show-error", url, "-o", temporary]
    run(command, commands=commands)
    temporary.replace(destination)


def ensure_cmake(args: argparse.Namespace, commands: list[list[str]]) -> Path:
    if args.cmake is not None:
        cmake = args.cmake.resolve()
        if not cmake.is_file():
            raise FileNotFoundError(f"cmake not found: {cmake}")
        return cmake
    # Default to a private, version-pinned tool even when an unrelated system
    # CMake happens to exist.  ``--cmake`` is the explicit override.
    cmake = args.cmake_venv / "bin" / "cmake"
    if not cmake.is_file():
        run([sys.executable, "-m", "venv", args.cmake_venv], commands=commands)
        python = args.cmake_venv / "bin" / "python"
        run(
            [
                python,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                f"cmake=={CMAKE_VERSION}",
            ],
            commands=commands,
        )
    return cmake.resolve()


def ensure_pbrt_source(args: argparse.Namespace, commands: list[list[str]]) -> Path:
    source = args.pbrt_source.resolve()
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        run(
            ["git", "clone", "--filter=blob:none", "--no-checkout", PBRT_REPOSITORY, source],
            commands=commands,
        )
        run(["git", "-C", source, "checkout", "--detach", PBRT_COMMIT], commands=commands)
    if not (source / ".git").exists():
        raise RuntimeError(f"pbrt source is not a git checkout: {source}")
    head = command_output(["git", "-C", source, "rev-parse", "HEAD"])
    if head != PBRT_COMMIT:
        raise RuntimeError(f"existing pbrt checkout is at {head}, expected {PBRT_COMMIT}")
    # Existing managed checkouts may have been created without submodules.
    run(
        [
            "git", "-C", source, "submodule", "update", "--init", "--recursive",
            "--jobs", str(args.jobs),
        ],
        quiet=args.quiet,
        commands=commands,
    )
    return source


def git_archive_sha256(source: Path) -> str:
    process = subprocess.Popen(
        ["git", "-C", str(source), "archive", "--format=tar", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    digest = hashlib.sha256()
    for block in iter(lambda: process.stdout.read(1 << 20), b""):
        digest.update(block)
    stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
    returncode = process.wait()
    if returncode != 0:
        raise RuntimeError(f"git archive failed: {stderr.strip()}")
    return digest.hexdigest()


def fetched_dependency_manifest(
    source: Path,
    *,
    expected_commit: str,
    expected_archive_sha256: str,
    expected_status: str = "",
    patched_file: Path | None = None,
    expected_patched_sha256: str | None = None,
) -> dict[str, Any]:
    head = command_output(["git", "-C", source, "rev-parse", "HEAD"])
    status = command_output(
        ["git", "-C", source, "status", "--porcelain=v1", "--untracked-files=no"]
    )
    archive_sha = git_archive_sha256(source)
    patched_sha = (
        sha256(patched_file) if patched_file is not None and patched_file.is_file() else None
    )
    passed = (
        head == expected_commit
        and status == expected_status
        and archive_sha == expected_archive_sha256
        and (
            expected_patched_sha256 is None
            or patched_sha == expected_patched_sha256
        )
    )
    return {
        "passed": passed,
        "path": str(source),
        "head": head,
        "expectedHead": expected_commit,
        "trackedStatus": status,
        "expectedTrackedStatus": expected_status,
        "gitArchiveTarSHA256": archive_sha,
        "expectedGitArchiveTarSHA256": expected_archive_sha256,
        "patchedFile": str(patched_file) if patched_file is not None else None,
        "patchedFileSHA256": patched_sha,
        "expectedPatchedFileSHA256": expected_patched_sha256,
    }


def verify_pbrt_source(source: Path) -> dict[str, Any]:
    head = command_output(["git", "-C", source, "rev-parse", "HEAD"])
    status = command_output(
        ["git", "-C", source, "status", "--porcelain=v1", "--untracked-files=no"]
    )
    submodule_text = command_output(
        ["git", "-C", source, "submodule", "status", "--recursive"]
    )
    submodules: list[dict[str, str]] = []
    submodules_pristine = True
    for line in submodule_text.splitlines():
        if not line:
            continue
        state = line[0]
        fields = line[1:].split()
        if len(fields) < 2:
            submodules_pristine = False
            continue
        submodules.append({"state": state, "commit": fields[0], "path": fields[1]})
        submodules_pristine &= state == " "
    archive_sha = git_archive_sha256(source)
    cameras = source / "src" / "pbrt" / "cameras.cpp"
    text = cameras.read_text(encoding="utf-8")
    generate_tokens = (
        "PerspectiveCamera::GenerateRay(" in text
        and "PerspectiveCamera::GenerateRayDifferential(" in text
        and "cameraFromRaster(pFilm)" in text
    )
    return {
        "passed": (
            head == PBRT_COMMIT
            and status == ""
            and submodules_pristine
            and archive_sha == PBRT_GIT_ARCHIVE_TAR_SHA256
            and generate_tokens
        ),
        "head": head,
        "trackedStatus": status,
        "submodulesPristine": submodules_pristine,
        "submodules": submodules,
        "gitArchiveTarSHA256": archive_sha,
        "expectedGitArchiveTarSHA256": PBRT_GIT_ARCHIVE_TAR_SHA256,
        "camerasCpp": str(cameras),
        "camerasCppSHA256": sha256(cameras),
        "generateFunctionTokensPresent": generate_tokens,
    }


def ensure_source_archive(args: argparse.Namespace, commands: list[list[str]]) -> dict[str, Any]:
    archive = args.pbrt_archive.resolve()
    if not archive.is_file() or sha256(archive) != PBRT_ARCHIVE_SHA256:
        atomic_download(PBRT_ARCHIVE_URL, archive, commands)
    actual = sha256(archive)
    return {
        "passed": actual == PBRT_ARCHIVE_SHA256,
        "url": PBRT_ARCHIVE_URL,
        "path": str(archive),
        "sha256": actual,
        "expectedSHA256": PBRT_ARCHIVE_SHA256,
        "bytes": archive.stat().st_size,
    }


def build_pbrt_probe(
    args: argparse.Namespace,
    source: Path,
    cmake: Path,
    commands: list[list[str]],
) -> tuple[Path, dict[str, Any]]:
    build = args.pbrt_build.resolve()
    build.mkdir(parents=True, exist_ok=True)
    configure = [
        cmake,
        "-S",
        source,
        "-B",
        build,
        f"-DCMAKE_PROJECT_INCLUDE={CMAKE_INJECT}",
        f"-DPBRT_CAMERA_PROBE_SOURCE={PROBE_SOURCE}",
        "-DPBRT_FLOAT_AS_DOUBLE=ON",
        "-DPBRT_BUILD_NATIVE_EXECUTABLE=OFF",
        f"-DCMAKE_OSX_ARCHITECTURES={args.pbrt_arch}",
        # Do not let an unrelated Homebrew architecture leak into the pinned
        # reference.  pbrt vendors a pinned OpenEXR submodule, so force that
        # exact dependency for both native arm64 and optional x86_64 runs.
        "-DCMAKE_DISABLE_FIND_PACKAGE_OpenEXR=TRUE",
        "-DOPENEXR_FORCE_INTERNAL_IMATH=ON",
        "-DOPENEXR_FORCE_INTERNAL_DEFLATE=ON",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        "-DCMAKE_C_COMPILER=/usr/bin/clang",
        "-DCMAKE_CXX_COMPILER=/usr/bin/clang++",
    ]
    configured = run(configure, quiet=args.quiet, commands=commands)
    (args.out_dir / "pbrt_cmake_configure.log").write_text(
        configured.stdout + configured.stderr, encoding="utf-8"
    )
    built = run(
        [cmake, "--build", build, "--target", "pbrt_camera_probe", "--parallel", str(args.jobs)],
        quiet=args.quiet,
        commands=commands,
    )
    (args.out_dir / "pbrt_cmake_build.log").write_text(
        built.stdout + built.stderr, encoding="utf-8"
    )
    probe = build / "pbrt_camera_probe"
    if not probe.is_file():
        raise FileNotFoundError(f"pbrt camera probe was not built: {probe}")

    compile_commands_path = build / "compile_commands.json"
    compile_commands = json.loads(compile_commands_path.read_text(encoding="utf-8"))
    camera_entries = [
        row for row in compile_commands if str(row.get("file", "")).endswith("/src/pbrt/cameras.cpp")
    ]
    probe_entries = [
        row for row in compile_commands if Path(str(row.get("file", ""))).resolve() == PROBE_SOURCE.resolve()
    ]
    camera_command = str(camera_entries[0].get("command", "")) if camera_entries else ""
    probe_command = str(probe_entries[0].get("command", "")) if probe_entries else ""
    double_abi = (
        bool(camera_entries)
        and bool(probe_entries)
        and "PBRT_FLOAT_AS_DOUBLE" in camera_command
        and "PBRT_FLOAT_AS_DOUBLE" in probe_command
    )

    symbols = command_output(["nm", "-C", probe])
    generate_symbol = "pbrt::PerspectiveCamera::GenerateRay(" in symbols
    differential_symbol = "pbrt::PerspectiveCamera::GenerateRayDifferential(" in symbols
    importance_symbol = "pbrt::PerspectiveCamera::We(" in symbols
    pdf_importance_symbol = "pbrt::PerspectiveCamera::PDF_We(" in symbols
    link_path = build / "CMakeFiles" / "pbrt_camera_probe.dir" / "link.txt"
    link_text = link_path.read_text(encoding="utf-8") if link_path.is_file() else ""
    links_pbrt_lib = "pbrt_lib" in link_text
    probe_architectures = command_output(["lipo", "-archs", probe]).split()
    architecture_matches = probe_architectures == [args.pbrt_arch]
    imath_source = build / "_deps" / "imath-src"
    deflate_source = build / "_deps" / "deflate-src"
    imath_dependency = fetched_dependency_manifest(
        imath_source,
        expected_commit=IMATH_COMMIT,
        expected_archive_sha256=IMATH_GIT_ARCHIVE_TAR_SHA256,
    )
    deflate_dependency = fetched_dependency_manifest(
        deflate_source,
        expected_commit=DEFLATE_COMMIT,
        expected_archive_sha256=DEFLATE_GIT_ARCHIVE_TAR_SHA256,
        expected_status=" M lib/lib_common.h",
        patched_file=deflate_source / "lib" / "lib_common.h",
        expected_patched_sha256=DEFLATE_OPENEXR_PATCHED_HEADER_SHA256,
    )
    pinned_internal_dependencies = (
        imath_dependency["passed"]
        and deflate_dependency["passed"]
        and command_uses_path(camera_command, imath_source)
        and command_uses_path(camera_command, source / "src" / "ext" / "openexr")
    )
    return probe, {
        "passed": (
            double_abi
            and generate_symbol
            and differential_symbol
            and importance_symbol
            and pdf_importance_symbol
            and links_pbrt_lib
            and architecture_matches
            and pinned_internal_dependencies
        ),
        "probePath": str(probe),
        "probeSHA256": sha256(probe),
        "probeBytes": probe.stat().st_size,
        "probeSource": str(PROBE_SOURCE),
        "probeSourceSHA256": sha256(PROBE_SOURCE),
        "cmakeInject": str(CMAKE_INJECT),
        "cmakeInjectSHA256": sha256(CMAKE_INJECT),
        "compileCommands": str(compile_commands_path),
        "compileCommandsSHA256": sha256(compile_commands_path),
        "cameraCompileEntryCount": len(camera_entries),
        "probeCompileEntryCount": len(probe_entries),
        "cameraAndProbeDoubleABI": double_abi,
        "generateRaySymbolLinked": generate_symbol,
        "generateRayDifferentialSymbolLinked": differential_symbol,
        "importanceSymbolLinked": importance_symbol,
        "pdfImportanceSymbolLinked": pdf_importance_symbol,
        "linksPbrtLib": links_pbrt_lib,
        "requestedArchitecture": args.pbrt_arch,
        "probeArchitectures": probe_architectures,
        "architectureMatches": architecture_matches,
        "pinnedInternalDependenciesUsed": pinned_internal_dependencies,
        "imath": imath_dependency,
        "openexrInternalDeflate": deflate_dependency,
        "linkCommandSHA256": sha256_bytes(link_text.encode("utf-8")),
    }


def ensure_renderer(
    args: argparse.Namespace, commands: list[list[str]]
) -> tuple[Path, list[list[str]]]:
    build_commands: list[list[str]] = []
    if args.binary is not None:
        binary = args.binary.resolve()
    else:
        binary = args.derived_data / "Build" / "Products" / "Release" / "Blackhole"
        if not args.no_renderer_build:
            command: list[str | Path] = [
                "xcodebuild",
                "-project",
                "Blackhole.xcodeproj",
                "-scheme",
                "Blackhole",
                "-configuration",
                "Release",
                "-derivedDataPath",
                args.derived_data,
                "build",
                "CODE_SIGNING_ALLOWED=NO",
            ]
            run(command, quiet=args.quiet, commands=commands)
            build_commands.append([str(item) for item in command])
    if not binary.is_file():
        raise FileNotFoundError(f"production Release renderer not found: {binary}")
    return binary, build_commands


def normalize(v: Sequence[float]) -> tuple[float, float, float]:
    length = math.sqrt(math.fsum(value * value for value in v))
    if not length > 0:
        raise ValueError("cannot normalize zero vector")
    return tuple(value / length for value in v)  # type: ignore[return-value]


def cross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def camera_axes(case: CameraCase) -> tuple[tuple[float, float, float], ...]:
    back = normalize(case.camera)
    vup = (0.0, 1.0, 0.0) if abs(back[2]) > 0.999 else (0.0, 0.0, 1.0)
    right0 = normalize(cross(vup, back))
    up0 = normalize(cross(back, right0))
    roll = math.radians(case.roll_degrees)
    right = normalize(
        tuple(math.cos(roll) * right0[i] + math.sin(roll) * up0[i] for i in range(3))
    )
    up = normalize(cross(back, right))
    return right, up, back


def local_direction(case: CameraCase, film_x: float, film_y: float) -> tuple[float, float, float]:
    d = case.width / (2.0 * math.tan(math.radians(case.fov_degrees) / 2.0))
    return normalize((film_x - case.width / 2.0, film_y - case.height / 2.0, -d))


def world_direction(
    local: Sequence[float], axes: Sequence[Sequence[float]]
) -> tuple[float, float, float]:
    return tuple(math.fsum(local[j] * axes[j][i] for j in range(3)) for i in range(3))  # type: ignore[return-value]


def pbrt_camera_to_blackhole(v: Sequence[float]) -> tuple[float, float, float]:
    return (v[0], -v[1], -v[2])


def pbrt_camera_vector_to_world(
    v: Sequence[float], axes: Sequence[Sequence[float]]
) -> tuple[float, float, float]:
    right, up, back = axes
    return tuple(
        v[0] * right[i] - v[1] * up[i] - v[2] * back[i]
        for i in range(3)
    )  # type: ignore[return-value]


def pbrt_camera_point_to_world(
    v: Sequence[float],
    case: CameraCase,
    axes: Sequence[Sequence[float]],
) -> tuple[float, float, float]:
    delta = pbrt_camera_vector_to_world(v, axes)
    return tuple(case.camera[i] + delta[i] for i in range(3))  # type: ignore[return-value]


def concentric_disk(u: float, v: float) -> tuple[float, float]:
    """Independent Shirley--Chiu square-to-disk construction in binary64."""
    x = 2.0 * u - 1.0
    y = 2.0 * v - 1.0
    if x == 0.0 and y == 0.0:
        return (0.0, 0.0)
    if abs(x) > abs(y):
        radius = x
        theta = (math.pi / 4.0) * (y / x)
    else:
        radius = y
        theta = (math.pi / 2.0) - (math.pi / 4.0) * (x / y)
    return (radius * math.cos(theta), radius * math.sin(theta))


def pbrt_pinhole_camera_direction(
    case: CameraCase, film_x: float, film_y: float
) -> tuple[float, float, float]:
    blackhole_local = local_direction(case, film_x, film_y)
    return (
        blackhole_local[0],
        -blackhole_local[1],
        -blackhole_local[2],
    )


def thin_lens_expected(
    case: CameraCase,
    film_x: float,
    film_y: float,
    lens_u: float,
    lens_v: float,
    lens_radius: float,
    focal_distance: float,
) -> dict[str, tuple[float, ...]]:
    base = pbrt_pinhole_camera_direction(case, film_x, film_y)
    focus_scale = focal_distance / base[2]
    focus = tuple(focus_scale * value for value in base)
    disk = concentric_disk(lens_u, lens_v)
    origin = (lens_radius * disk[0], lens_radius * disk[1], 0.0)
    direction = normalize(tuple(focus[i] - origin[i] for i in range(3)))
    return {"origin": origin, "direction": direction, "focus": focus}


def relative_error(actual: float, expected: float) -> float:
    return abs(actual - expected) / max(abs(expected), 1.0e-300)


def reproject(case: CameraCase, local: Sequence[float]) -> tuple[float, float]:
    if not local[2] < 0:
        return (math.inf, math.inf)
    d = case.width / (2.0 * math.tan(math.radians(case.fov_degrees) / 2.0))
    return (
        case.width / 2.0 + d * local[0] / (-local[2]),
        case.height / 2.0 + d * local[1] / (-local[2]),
    )


def max_abs(a: Sequence[float], b: Sequence[float]) -> float:
    return max((abs(x - y) for x, y in zip(a, b)), default=0.0)


def distance2(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def angle(a: Sequence[float], b: Sequence[float]) -> float:
    cosine = max(-1.0, min(1.0, math.fsum(x * y for x, y in zip(a, b))))
    return math.acos(cosine)


def selected_pixels(case: CameraCase) -> list[tuple[str, int, int]]:
    w, h = case.width, case.height
    declared = [
        ("top_left", 0, 0),
        ("top_right", w - 1, 0),
        ("bottom_left", 0, h - 1),
        ("bottom_right", w - 1, h - 1),
        ("top_edge", w // 2, 0),
        ("bottom_edge", w // 2, h - 1),
        ("left_edge", 0, h // 2),
        ("right_edge", w - 1, h // 2),
        ("center_near", w // 2, h // 2),
        ("center_opposite", max(w // 2 - 1, 0), max(h // 2 - 1, 0)),
        ("right_interior", w - 2, h // 2),
        ("bottom_interior", w // 2, h - 2),
    ]
    return declared


def renderer_command(binary: Path, case: CameraCase, output: Path) -> list[str]:
    return [
        str(binary),
        "--width", str(case.width),
        "--height", str(case.height),
        "--preset", "balanced",
        "--metric", "schwarzschild",
        "--spin", "0",
        "--camX", f"{case.camera[0]:.17g}",
        "--camY", f"{case.camera[1]:.17g}",
        "--camZ", f"{case.camera[2]:.17g}",
        "--fov", f"{case.fov_degrees:.17g}",
        "--roll", f"{case.roll_degrees:.17g}",
        "--observer-frame", "static",
        "--observer-ray-diagnostics",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--debug",
        "--output", str(output),
        "--maxSteps", "10",
        "--h", "0.04",
    ]


def unpack_collision(payload: bytes, index: int) -> dict[str, Any]:
    fields = COLLISION.unpack_from(payload, index * COLLISION.size)
    return {
        "hit": fields[0],
        "ct": fields[1],
        "ratio": fields[2],
        "terminal": fields[3],
        "v": fields[4:8],
        "direct": fields[8:12],
        "extra": fields[12:16],
    }


def run_probe(
    probe: Path,
    case: CameraCase,
    axes: Sequence[Sequence[float]],
    samples: Sequence[tuple[str, int, int, float, float]],
    commands: list[list[str]],
    *,
    lens_radius: float = 0.0,
    focal_distance: float = 10.0,
) -> tuple[bytes, dict[str, Any], dict[str, dict[str, Any]], list[str]]:
    flat = [component for axis in axes for component in axis]
    command = [
        str(probe),
        str(case.width),
        str(case.height),
        f"{case.fov_degrees:.17g}",
        f"{lens_radius:.17g}",
        f"{focal_distance:.17g}",
        *(f"{value:.17g}" for value in case.camera),
        *(f"{value:.17g}" for value in flat),
    ]
    stdin = "".join(
        f"{label} {gx + 0.5:.1f} {gy + 0.5:.1f} {lens_u:.17g} {lens_v:.17g}\n"
        for label, gx, gy, lens_u, lens_v in samples
    )
    first = run(command, input_text=stdin, quiet=True, commands=commands)
    second = run(command, input_text=stdin, quiet=True, commands=commands)
    first_bytes = first.stdout.encode("utf-8")
    repeat_identical = first.stdout == second.stdout
    lines = [json.loads(line) for line in first.stdout.splitlines() if line.strip()]
    if len(lines) != len(samples) + 1:
        raise RuntimeError(f"unexpected pbrt probe row count for {case.name}: {len(lines)}")
    header = lines[0]
    rows = {row["label"]: row for row in lines[1:]}
    return first_bytes, header, rows, command + [f"repeatByteIdentical={repeat_identical}"]


def empty_maxima() -> dict[str, float]:
    return {
        "pbrtAnalyticLocalAbs": 0.0,
        "pbrtAnalyticWorldAbs": 0.0,
        "pbrtDifferentialAnalyticLocalAbs": 0.0,
        "pbrtDifferentialAnalyticWorldAbs": 0.0,
        "pbrtGenerateVsDifferentialBaseAbs": 0.0,
        "pbrtOriginAbs": 0.0,
        "pbrtPixelProjection": 0.0,
        "productionPbrtLocalAbs": 0.0,
        "productionPbrtWorldAbs": 0.0,
        "productionPixelProjection": 0.0,
        "productionDifferentialPbrtLocalAbs": 0.0,
        "productionDifferentialPbrtWorldAbs": 0.0,
        "differentialFootprintPixels": 0.0,
    }


def maximize(maxima: dict[str, float], key: str, value: float) -> None:
    if not math.isfinite(value):
        maxima[key] = math.inf
    else:
        maxima[key] = max(maxima[key], value)


def validate_case(
    case: CameraCase,
    collision_payload: bytes,
    metadata: dict[str, Any],
    probe_header: dict[str, Any],
    probe_rows: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    axes = camera_axes(case)
    pixels = selected_pixels(case)
    maxima = empty_maxima()
    samples: list[dict[str, Any]] = []
    diagnostic_schema = True
    differential_count = 0

    for label, gx, gy in pixels:
        film = (gx + 0.5, gy + 0.5)
        expected_local = local_direction(case, *film)
        expected_world = world_direction(expected_local, axes)
        expected_dx = local_direction(case, film[0] + 1.0, film[1])
        expected_dy = local_direction(case, film[0], film[1] + 1.0)
        expected_world_dx = world_direction(expected_dx, axes)
        expected_world_dy = world_direction(expected_dy, axes)

        pbrt = probe_rows[label]
        pbrt_local = pbrt_camera_to_blackhole(pbrt["cameraDirection"])
        pbrt_dx = pbrt_camera_to_blackhole(pbrt["cameraRxDirection"])
        pbrt_dy = pbrt_camera_to_blackhole(pbrt["cameraRyDirection"])
        pbrt_world = tuple(pbrt["rayDirection"])
        pbrt_world_dx = tuple(pbrt["rxDirection"])
        pbrt_world_dy = tuple(pbrt["ryDirection"])

        production = unpack_collision(collision_payload, gy * case.width + gx)
        production_local = tuple(production["extra"][:3])
        production_world = tuple(production["direct"][:3])
        diagnostic_schema &= (
            production["hit"] == 0
            and production["terminal"] == 0
            and abs(production["v"][3] - 1.0) <= 1.0e-6
            and abs(production["direct"][3]) <= 1.0e-6
            and abs(production["extra"][3] - 1.0) <= 1.0e-6
        )

        pbrt_projection = reproject(case, pbrt_local)
        production_projection = reproject(case, production_local)
        maximize(maxima, "pbrtAnalyticLocalAbs", max_abs(pbrt_local, expected_local))
        maximize(maxima, "pbrtAnalyticWorldAbs", max_abs(pbrt_world, expected_world))
        maximize(
            maxima,
            "pbrtDifferentialAnalyticLocalAbs",
            max(max_abs(pbrt_dx, expected_dx), max_abs(pbrt_dy, expected_dy)),
        )
        maximize(
            maxima,
            "pbrtDifferentialAnalyticWorldAbs",
            max(max_abs(pbrt_world_dx, expected_world_dx), max_abs(pbrt_world_dy, expected_world_dy)),
        )
        maximize(
            maxima,
            "pbrtGenerateVsDifferentialBaseAbs",
            max_abs(pbrt["rayDirection"], pbrt["differentialDirection"]),
        )
        for origin_key in ("rayOrigin", "differentialOrigin", "rxOrigin", "ryOrigin"):
            maximize(maxima, "pbrtOriginAbs", max_abs(pbrt[origin_key], case.camera))
        maximize(maxima, "pbrtPixelProjection", distance2(pbrt_projection, film))
        maximize(maxima, "productionPbrtLocalAbs", max_abs(production_local, pbrt_local))
        maximize(maxima, "productionPbrtWorldAbs", max_abs(production_world, pbrt_world))
        maximize(maxima, "productionPixelProjection", distance2(production_projection, film))

        differential_errors: dict[str, Any] = {}
        for axis_name, nx, ny, pbrt_neighbor_local, pbrt_neighbor_world in (
            ("x", gx + 1, gy, pbrt_dx, pbrt_world_dx),
            ("y", gx, gy + 1, pbrt_dy, pbrt_world_dy),
        ):
            if nx >= case.width or ny >= case.height:
                differential_errors[axis_name] = {"productionNeighborAvailable": False}
                continue
            neighbor = unpack_collision(collision_payload, ny * case.width + nx)
            neighbor_local = tuple(neighbor["extra"][:3])
            neighbor_world = tuple(neighbor["direct"][:3])
            local_error = max_abs(neighbor_local, pbrt_neighbor_local)
            world_error = max_abs(neighbor_world, pbrt_neighbor_world)
            center_pbrt_projection = reproject(case, pbrt_local)
            neighbor_pbrt_projection = reproject(case, pbrt_neighbor_local)
            center_production_projection = reproject(case, production_local)
            neighbor_production_projection = reproject(case, neighbor_local)
            pbrt_delta = (
                neighbor_pbrt_projection[0] - center_pbrt_projection[0],
                neighbor_pbrt_projection[1] - center_pbrt_projection[1],
            )
            production_delta = (
                neighbor_production_projection[0] - center_production_projection[0],
                neighbor_production_projection[1] - center_production_projection[1],
            )
            footprint_error = distance2(production_delta, pbrt_delta)
            maximize(maxima, "productionDifferentialPbrtLocalAbs", local_error)
            maximize(maxima, "productionDifferentialPbrtWorldAbs", world_error)
            maximize(maxima, "differentialFootprintPixels", footprint_error)
            differential_count += 1
            differential_errors[axis_name] = {
                "productionNeighborAvailable": True,
                "localMaxAbs": local_error,
                "worldMaxAbs": world_error,
                "footprintErrorPixels": footprint_error,
                "pbrtFootprintPixels": pbrt_delta,
                "productionFootprintPixels": production_delta,
            }

        samples.append(
            {
                "label": label,
                "pixel": [gx, gy],
                "pFilm": film,
                "expectedLocal": expected_local,
                "pbrtMappedLocal": pbrt_local,
                "productionMetalLocal": production_local,
                "expectedWorld": expected_world,
                "pbrtWorld": pbrt_world,
                "productionMetalWorld": production_world,
                "differentials": differential_errors,
            }
        )

    metadata_schema = (
        metadata.get("width") == case.width
        and metadata.get("height") == case.height
        and metadata.get("metric") == "schwarzschild"
        and metadata.get("observerFrameRequested") == "static"
        and metadata.get("observerFrameResolved") == "static"
        and metadata.get("metalMathMode") == "safe-precise"
        and abs(float(metadata.get("fov", math.inf)) - case.fov_degrees) <= 1.0e-12
        and abs(float(metadata.get("roll", math.inf)) - case.roll_degrees) <= 1.0e-12
    )
    probe_schema = (
        probe_header.get("schema") == "pbrt-camera-probe-v1"
        and probe_header.get("floatBytes") == 8
        and probe_header.get("width") == case.width
        and probe_header.get("height") == case.height
        and probe_header.get("lensRadius") == 0
        and all(bool(row.get("hasDifferentials")) for row in probe_rows.values())
    )
    thresholds_pass = (
        maxima["pbrtAnalyticLocalAbs"] <= TOLERANCES["pbrt_binary64_direction_abs"]
        and maxima["pbrtAnalyticWorldAbs"] <= TOLERANCES["pbrt_binary64_direction_abs"]
        and maxima["pbrtDifferentialAnalyticLocalAbs"] <= TOLERANCES["pbrt_binary64_direction_abs"]
        and maxima["pbrtDifferentialAnalyticWorldAbs"] <= TOLERANCES["pbrt_binary64_direction_abs"]
        and maxima["pbrtGenerateVsDifferentialBaseAbs"]
        <= TOLERANCES["pbrt_generate_vs_differential_abs"]
        and maxima["pbrtOriginAbs"] <= TOLERANCES["pbrt_binary64_origin_abs"]
        and maxima["productionPbrtLocalAbs"] <= TOLERANCES["production_float_direction_abs"]
        and maxima["productionPbrtWorldAbs"] <= TOLERANCES["production_float_direction_abs"]
        and maxima["productionDifferentialPbrtLocalAbs"]
        <= TOLERANCES["production_float_direction_abs"]
        and maxima["productionDifferentialPbrtWorldAbs"]
        <= TOLERANCES["production_float_direction_abs"]
        and maxima["pbrtPixelProjection"] <= TOLERANCES["pixel_footprint"]
        and maxima["productionPixelProjection"] <= TOLERANCES["pixel_footprint"]
        and maxima["differentialFootprintPixels"] <= TOLERANCES["pixel_footprint"]
    )
    return {
        "passed": metadata_schema and probe_schema and diagnostic_schema and thresholds_pass,
        "fixture": {
            "width": case.width,
            "height": case.height,
            "aspect": case.width / case.height,
            "horizontalFovDegrees": case.fov_degrees,
            "rollDegrees": case.roll_degrees,
            "cameraRsFactors": case.camera,
            "rightUpBack": axes,
            "screenWindow": [-1.0, 1.0, -case.height / case.width, case.height / case.width],
            "lensRadius": 0.0,
            "focalDistance": 10.0,
        },
        "metadataSchemaValid": metadata_schema,
        "probeSchemaValid": probe_schema,
        "productionDiagnosticSchemaValid": diagnostic_schema,
        "selectedRayCount": len(pixels),
        "productionDifferentialNeighborCount": differential_count,
        "maxima": maxima,
        "samples": samples,
    }


def thin_lens_probe_samples(
    case: CameraCase,
) -> list[tuple[str, int, int, float, float]]:
    film_sites = (
        ("center", case.width // 2, case.height // 2),
        ("upper_left", 1, 1),
        ("lower_right", case.width - 2, case.height - 2),
    )
    return [
        (f"{site}_{lens_label}", gx, gy, lens_u, lens_v)
        for site, gx, gy in film_sites
        for lens_label, lens_u, lens_v in THIN_LENS_SAMPLES
    ]


def validate_thin_lens_case(
    lens_case: ThinLensCase,
    camera_case: CameraCase,
    probe_header: dict[str, Any],
    probe_rows: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    axes = camera_axes(camera_case)
    samples = thin_lens_probe_samples(camera_case)
    maxima = {
        "cameraOriginAbs": 0.0,
        "worldOriginAbs": 0.0,
        "cameraDirectionAbs": 0.0,
        "worldDirectionAbs": 0.0,
        "generateVsDifferentialBaseAbs": 0.0,
        "differentialOriginAbs": 0.0,
        "differentialDirectionAbs": 0.0,
        "focusCameraAbs": 0.0,
        "focusWorldAbs": 0.0,
        "focusAcrossApertureAbs": 0.0,
        "importanceRasterPixels": 0.0,
        "importanceRelative": 0.0,
        "pdfPositionRelative": 0.0,
        "pdfDirectionRelative": 0.0,
    }
    rows: list[dict[str, Any]] = []
    focus_by_site: dict[str, list[tuple[float, float, float]]] = {}
    nonzero_lens_origins = 0
    screen_area = (
        4.0
        * (camera_case.height / camera_case.width)
        * math.tan(math.radians(camera_case.fov_degrees) / 2.0) ** 2
    )
    lens_area = math.pi * lens_case.lens_radius**2

    for label, gx, gy, lens_u, lens_v in samples:
        film_x = gx + 0.5
        film_y = gy + 0.5
        expected = thin_lens_expected(
            camera_case,
            film_x,
            film_y,
            lens_u,
            lens_v,
            lens_case.lens_radius,
            lens_case.focal_distance,
        )
        expected_dx = thin_lens_expected(
            camera_case,
            film_x + 1.0,
            film_y,
            lens_u,
            lens_v,
            lens_case.lens_radius,
            lens_case.focal_distance,
        )
        expected_dy = thin_lens_expected(
            camera_case,
            film_x,
            film_y + 1.0,
            lens_u,
            lens_v,
            lens_case.lens_radius,
            lens_case.focal_distance,
        )
        row = probe_rows[label]
        camera_origin = tuple(row["cameraOrigin"])
        camera_direction = tuple(row["cameraDirection"])
        world_origin = tuple(row["rayOrigin"])
        world_direction_value = tuple(row["rayDirection"])
        expected_world_origin = pbrt_camera_point_to_world(
            expected["origin"], camera_case, axes
        )
        expected_world_direction = pbrt_camera_vector_to_world(
            expected["direction"], axes
        )
        camera_focus_scale = (
            (lens_case.focal_distance - camera_origin[2]) / camera_direction[2]
        )
        camera_focus = tuple(
            camera_origin[i] + camera_focus_scale * camera_direction[i]
            for i in range(3)
        )
        world_focus = pbrt_camera_point_to_world(camera_focus, camera_case, axes)
        expected_world_focus = pbrt_camera_point_to_world(
            expected["focus"], camera_case, axes
        )
        site = label.split("_lens_", 1)[0]
        focus_by_site.setdefault(site, []).append(camera_focus)
        if math.hypot(camera_origin[0], camera_origin[1]) > 1.0e-12:
            nonzero_lens_origins += 1

        maximize(maxima, "cameraOriginAbs", max_abs(camera_origin, expected["origin"]))
        maximize(maxima, "worldOriginAbs", max_abs(world_origin, expected_world_origin))
        maximize(
            maxima,
            "cameraDirectionAbs",
            max_abs(camera_direction, expected["direction"]),
        )
        maximize(
            maxima,
            "worldDirectionAbs",
            max_abs(world_direction_value, expected_world_direction),
        )
        maximize(
            maxima,
            "generateVsDifferentialBaseAbs",
            max_abs(row["rayDirection"], row["differentialDirection"]),
        )
        for origin_key in (
            "cameraDifferentialOrigin",
            "cameraRxOrigin",
            "cameraRyOrigin",
        ):
            maximize(
                maxima,
                "differentialOriginAbs",
                max_abs(row[origin_key], expected["origin"]),
            )
        maximize(
            maxima,
            "differentialDirectionAbs",
            max(
                max_abs(row["cameraRxDirection"], expected_dx["direction"]),
                max_abs(row["cameraRyDirection"], expected_dy["direction"]),
            ),
        )
        maximize(maxima, "focusCameraAbs", max_abs(camera_focus, expected["focus"]))
        maximize(maxima, "focusWorldAbs", max_abs(world_focus, expected_world_focus))

        cos_theta = expected["direction"][2]
        expected_importance = 1.0 / (
            screen_area * lens_area * cos_theta**4
        )
        expected_pdf_position = 1.0 / lens_area
        expected_pdf_direction = 1.0 / (screen_area * cos_theta**3)
        maximize(
            maxima,
            "importanceRasterPixels",
            distance2(row["importanceRaster"], (film_x, film_y)),
        )
        maximize(
            maxima,
            "importanceRelative",
            relative_error(float(row["importance"]), expected_importance),
        )
        maximize(
            maxima,
            "pdfPositionRelative",
            relative_error(float(row["pdfPosition"]), expected_pdf_position),
        )
        maximize(
            maxima,
            "pdfDirectionRelative",
            relative_error(float(row["pdfDirection"]), expected_pdf_direction),
        )
        rows.append(
            {
                "label": label,
                "pixel": [gx, gy],
                "pFilm": [film_x, film_y],
                "pLens": [lens_u, lens_v],
                "expectedCameraOrigin": expected["origin"],
                "pbrtCameraOrigin": camera_origin,
                "expectedCameraDirection": expected["direction"],
                "pbrtCameraDirection": camera_direction,
                "expectedFocusCamera": expected["focus"],
                "pbrtFocusCamera": camera_focus,
                "importance": float(row["importance"]),
                "expectedImportance": expected_importance,
                "pdfPosition": float(row["pdfPosition"]),
                "expectedPdfPosition": expected_pdf_position,
                "pdfDirection": float(row["pdfDirection"]),
                "expectedPdfDirection": expected_pdf_direction,
            }
        )

    for site_focus in focus_by_site.values():
        first = site_focus[0]
        for focus in site_focus[1:]:
            maximize(maxima, "focusAcrossApertureAbs", max_abs(first, focus))

    schema_passed = (
        probe_header.get("schema") == "pbrt-camera-probe-v1"
        and probe_header.get("floatBytes") == 8
        and probe_header.get("width") == camera_case.width
        and probe_header.get("height") == camera_case.height
        and abs(float(probe_header.get("lensRadius", math.inf)) - lens_case.lens_radius)
        <= 1.0e-15
        and abs(
            float(probe_header.get("focalDistance", math.inf))
            - lens_case.focal_distance
        )
        <= 1.0e-15
        and all(bool(row.get("hasDifferentials")) for row in probe_rows.values())
    )
    geometry_cap = TOLERANCES["pbrt_thin_lens_direction_abs"]
    origin_cap = TOLERANCES["pbrt_thin_lens_origin_abs"]
    focus_cap = TOLERANCES["pbrt_thin_lens_focus_abs"]
    radiometry_cap = TOLERANCES["pbrt_importance_pdf_relative"]
    geometry_passed = (
        maxima["cameraOriginAbs"] <= origin_cap
        and maxima["worldOriginAbs"] <= origin_cap
        and maxima["cameraDirectionAbs"] <= geometry_cap
        and maxima["worldDirectionAbs"] <= geometry_cap
        and maxima["generateVsDifferentialBaseAbs"] <= geometry_cap
        and maxima["differentialOriginAbs"] <= origin_cap
        and maxima["differentialDirectionAbs"] <= geometry_cap
        and maxima["focusCameraAbs"] <= focus_cap
        and maxima["focusWorldAbs"] <= focus_cap
        and maxima["focusAcrossApertureAbs"] <= focus_cap
        and nonzero_lens_origins > 0
    )
    radiometry_passed = (
        maxima["importanceRasterPixels"] <= TOLERANCES["pixel_footprint"]
        and maxima["importanceRelative"] <= radiometry_cap
        and maxima["pdfPositionRelative"] <= radiometry_cap
        and maxima["pdfDirectionRelative"] <= radiometry_cap
    )
    return {
        "passed": schema_passed and geometry_passed and radiometry_passed,
        "schemaPassed": schema_passed,
        "geometryPassed": geometry_passed,
        "radiometricImportancePassed": radiometry_passed,
        "productionFiniteApertureRayCompared": False,
        "fixture": {
            "cameraCase": lens_case.camera_case,
            "width": camera_case.width,
            "height": camera_case.height,
            "horizontalFovDegrees": camera_case.fov_degrees,
            "lensRadius": lens_case.lens_radius,
            "focalDistance": lens_case.focal_distance,
            "screenPlaneAreaAtZ1": screen_area,
            "lensArea": lens_area,
        },
        "sampleCount": len(samples),
        "nonzeroLensOriginCount": nonzero_lens_origins,
        "maxima": maxima,
        "samples": rows,
    }


def find_metallib(binary: Path) -> Path | None:
    for candidate in (
        binary.parent / "default.metallib",
        binary.parent / "Blackhole.metallib",
        binary.parent / "Contents" / "Resources" / "default.metallib",
    ):
        if candidate.is_file():
            return candidate
    return None


def production_build_freshness(binary: Path, metallib: Path | None) -> dict[str, Any]:
    swift_inputs = sorted((ROOT / "Blackhole").rglob("*.swift"))
    metal_inputs = sorted(
        path
        for suffix in ("*.metal", "*.metalh")
        for path in (ROOT / "Blackhole" / "Metal").rglob(suffix)
    )
    project = ROOT / "Blackhole.xcodeproj" / "project.pbxproj"
    if project.is_file():
        swift_inputs.append(project)
        metal_inputs.append(project)

    newest_swift = max(swift_inputs, key=lambda path: path.stat().st_mtime_ns)
    newest_metal = max(metal_inputs, key=lambda path: path.stat().st_mtime_ns)
    binary_ns = binary.stat().st_mtime_ns
    metallib_ns = metallib.stat().st_mtime_ns if metallib else -1
    stale_swift = [str(path) for path in swift_inputs if path.stat().st_mtime_ns > binary_ns]
    stale_metal = [str(path) for path in metal_inputs if path.stat().st_mtime_ns > metallib_ns]
    return {
        "passed": not stale_swift and not stale_metal and metallib is not None,
        "provisionalStaleBuild": bool(stale_swift or stale_metal or metallib is None),
        "binaryMTimeNS": binary_ns,
        "metallibMTimeNS": metallib_ns if metallib else None,
        "newestSwiftOrProjectInput": str(newest_swift),
        "newestSwiftOrProjectInputMTimeNS": newest_swift.stat().st_mtime_ns,
        "newestMetalOrProjectInput": str(newest_metal),
        "newestMetalOrProjectInputMTimeNS": newest_metal.stat().st_mtime_ns,
        "staleSwiftOrProjectInputs": stale_swift,
        "staleMetalOrProjectInputs": stale_metal,
        "swiftInputCount": len(swift_inputs),
        "metalInputCount": len(metal_inputs),
    }


def normal_renderer_command(binary: Path, output: Path) -> list[str]:
    return [
        str(binary),
        "--width", "16",
        "--height", "12",
        "--preset", "balanced",
        "--metric", "schwarzschild",
        "--spin", "0",
        "--camX", "10",
        "--camY", "0",
        "--camZ", "3",
        "--fov", "58",
        "--roll", "-18",
        "--observer-frame", "static",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--background", "off",
        "--maxSteps", "4096",
        "--h", "0.04",
        "--debug",
        "--output", str(output),
    ]


def run_normal_renderer_smoke(
    binary: Path, out_dir: Path, commands: list[list[str]], *, quiet: bool
) -> dict[str, Any]:
    smoke_dir = out_dir / "normal_release_smoke"
    smoke_dir.mkdir(parents=True, exist_ok=True)
    first = smoke_dir / "normal.bin"
    second = smoke_dir / "normal_repeat.bin"
    run(normal_renderer_command(binary, first), quiet=quiet, commands=commands)
    run(normal_renderer_command(binary, second), quiet=quiet, commands=commands)
    first_payload = first.read_bytes()
    second_payload = second.read_bytes()
    expected_size = 16 * 12 * COLLISION.size
    records = [
        unpack_collision(first_payload, index)
        for index in range(16 * 12)
    ] if len(first_payload) == expected_size else []
    status_counts = {
        str(status): sum(int(row["terminal"] == status) for row in records)
        for status in range(7)
    }
    hit_count = sum(int(row["hit"] != 0) for row in records)
    metadata_path = Path(str(first) + ".json")
    metadata = (
        json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata_path.is_file()
        else {}
    )
    images = [first.with_suffix(".png"), second.with_suffix(".png")]
    physical_terminal_count = sum(status_counts[str(value)] for value in (1, 2, 3))
    failure_terminal_count = sum(status_counts[str(value)] for value in (0, 4, 5, 6))
    passed = (
        len(first_payload) == expected_size
        and first_payload == second_payload
        and hit_count > 0
        and physical_terminal_count == 16 * 12
        and failure_terminal_count == 0
        and metadata.get("width") == 16
        and metadata.get("height") == 12
        and metadata.get("collisionStride") == COLLISION.size
        and metadata.get("metalMathMode") == "safe-precise"
        and metadata.get("metric") == "schwarzschild"
        and metadata.get("presentationMode") == "scientific"
        and metadata.get("look") == "linear"
        and all(path.is_file() and path.stat().st_size > 0 for path in images)
    )
    return {
        "passed": passed,
        "purpose": "normal production Release renderer dispatch non-regression; not a physics benchmark",
        "width": 16,
        "height": 12,
        "expectedCollisionBytes": expected_size,
        "actualCollisionBytes": len(first_payload),
        "collisionStride": COLLISION.size,
        "hitCount": hit_count,
        "terminalStatusCounts": status_counts,
        "physicalTerminalCount": physical_terminal_count,
        "failureTerminalCount": failure_terminal_count,
        "repeatCollisionByteIdentical": first_payload == second_payload,
        "collision": str(first),
        "collisionSHA256": sha256(first) if first.is_file() else None,
        "repeatCollision": str(second),
        "repeatCollisionSHA256": sha256(second) if second.is_file() else None,
        "metadata": str(metadata_path),
        "metadataSHA256": sha256(metadata_path) if metadata_path.is_file() else None,
        "images": [str(path) for path in images],
        "imageSHA256": {
            str(path): sha256(path) for path in images if path.is_file()
        },
    }


def project_provenance() -> dict[str, Any]:
    status_payload = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "-z"], cwd=str(ROOT)
    )
    untracked_payload = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=str(ROOT)
    )
    untracked: dict[str, dict[str, Any]] = {}
    for raw in untracked_payload.split(b"\0"):
        if not raw:
            continue
        relative = raw.decode("utf-8")
        path = ROOT / relative
        if path.is_file():
            untracked[relative] = {"sha256": sha256(path), "bytes": path.stat().st_size}
    input_declaration = {
        "cases": [case.__dict__ for case in CASES],
        "thinLensCases": [case.__dict__ for case in THIN_LENS_CASES],
        "thinLensSamples": THIN_LENS_SAMPLES,
        "tolerances": TOLERANCES,
        "axisConvention": {
            "pbrtToBlackholeLocal": ["+x", "-y", "-z"],
            "screenWindow": "[-1,1]x[-H/W,H/W]",
            "pixelCenter": "+0.5",
            "productionLensRadius": 0.0,
            "thinLensReferenceOnly": True,
        },
    }
    declaration_payload = json.dumps(
        input_declaration, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return {
        "head": command_output(["git", "rev-parse", "HEAD"]),
        "branch": command_output(["git", "branch", "--show-current"]),
        "dirty": bool(status_payload),
        "statusPorcelainV1ZSHA256": sha256_bytes(status_payload),
        "trackedBinaryDiffFromHeadSHA256": command_sha256(
            ["git", "diff", "--binary", "HEAD", "--"]
        ),
        "untrackedFiles": untracked,
        "benchmarkScript": str(Path(__file__).resolve()),
        "benchmarkScriptSHA256": sha256(Path(__file__).resolve()),
        "frozenInputDeclarationSHA256": sha256_bytes(declaration_payload),
    }


def main() -> None:
    args = parse_args()
    args.out_dir = args.out_dir.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    commands: list[list[str]] = []

    cmake = ensure_cmake(args, commands)
    source = ensure_pbrt_source(args, commands)
    source_before = verify_pbrt_source(source)
    source_archive = ensure_source_archive(args, commands)
    probe, probe_build = build_pbrt_probe(args, source, cmake, commands)
    source_after = verify_pbrt_source(source)
    binary, renderer_build_commands = ensure_renderer(args, commands)

    abi = run([binary, "--validate-packed-abi"], quiet=args.quiet, commands=commands)
    abi_passed = abi.returncode == 0 and "PackedParams ABI validation passed" in abi.stdout

    case_results: dict[str, Any] = {}
    thin_lens_results: dict[str, Any] = {}
    outputs: dict[str, Any] = {}
    pbrt_repeats: dict[str, bool] = {}
    production_repeat_identical = False
    center_angles: dict[str, dict[str, float]] = {}

    for case_index, case in enumerate(CASES):
        case_dir = args.out_dir / case.name
        case_dir.mkdir(parents=True, exist_ok=True)
        collision = case_dir / "observer_rays.bin"
        render = renderer_command(binary, case, collision)
        run(render, quiet=args.quiet, commands=commands)
        payload = collision.read_bytes()
        expected_size = case.width * case.height * COLLISION.size
        if len(payload) != expected_size:
            raise RuntimeError(f"{collision}: {len(payload)} bytes != {expected_size}")
        metadata_path = Path(str(collision) + ".json")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

        axes = camera_axes(case)
        pixels = selected_pixels(case)
        probe_samples = [
            (label, gx, gy, 0.5, 0.5) for label, gx, gy in pixels
        ]
        pbrt_jsonl, probe_header, probe_rows, probe_command = run_probe(
            probe, case, axes, probe_samples, commands
        )
        pbrt_path = case_dir / "pbrt_camera_rays.jsonl"
        pbrt_path.write_bytes(pbrt_jsonl)
        pbrt_repeats[case.name] = probe_command[-1] == "repeatByteIdentical=True"

        result = validate_case(case, payload, metadata, probe_header, probe_rows)
        case_results[case.name] = result
        center_row = probe_rows["center_near"]
        center_local = pbrt_camera_to_blackhole(center_row["cameraDirection"])
        center_dx = pbrt_camera_to_blackhole(center_row["cameraRxDirection"])
        center_dy = pbrt_camera_to_blackhole(center_row["cameraRyDirection"])
        center_angles[case.name] = {
            "xRadians": angle(center_local, center_dx),
            "yRadians": angle(center_local, center_dy),
        }
        outputs[case.name] = {
            "collision": str(collision),
            "collisionSHA256": sha256(collision),
            "metadata": str(metadata_path),
            "metadataSHA256": sha256(metadata_path),
            "pbrtJSONL": str(pbrt_path),
            "pbrtJSONLSHA256": sha256(pbrt_path),
        }

        if case_index == 0:
            repeat_path = case_dir / "observer_rays_repeat.bin"
            run(renderer_command(binary, case, repeat_path), quiet=args.quiet, commands=commands)
            production_repeat_identical = repeat_path.read_bytes() == payload
            outputs[case.name]["repeatCollision"] = str(repeat_path)
            outputs[case.name]["repeatCollisionSHA256"] = sha256(repeat_path)

    case_by_name = {case.name: case for case in CASES}
    for lens_case in THIN_LENS_CASES:
        camera_case = case_by_name[lens_case.camera_case]
        lens_dir = args.out_dir / lens_case.name
        lens_dir.mkdir(parents=True, exist_ok=True)
        lens_samples = thin_lens_probe_samples(camera_case)
        pbrt_jsonl, probe_header, probe_rows, probe_command = run_probe(
            probe,
            camera_case,
            camera_axes(camera_case),
            lens_samples,
            commands,
            lens_radius=lens_case.lens_radius,
            focal_distance=lens_case.focal_distance,
        )
        pbrt_path = lens_dir / "pbrt_thin_lens_rays.jsonl"
        pbrt_path.write_bytes(pbrt_jsonl)
        pbrt_repeats[lens_case.name] = (
            probe_command[-1] == "repeatByteIdentical=True"
        )
        thin_lens_results[lens_case.name] = validate_thin_lens_case(
            lens_case, camera_case, probe_header, probe_rows
        )
        outputs[lens_case.name] = {
            "pbrtJSONL": str(pbrt_path),
            "pbrtJSONLSHA256": sha256(pbrt_path),
        }

    normal_renderer_smoke = run_normal_renderer_smoke(
        binary, args.out_dir, commands, quiet=args.quiet
    )

    scale_names = ("scale_16x9", "scale_64x36", "scale_256x144")
    refinement: dict[str, Any] = {"levels": []}
    for name in scale_names:
        refinement["levels"].append(
            {
                "case": name,
                "width": case_results[name]["fixture"]["width"],
                **center_angles[name],
            }
        )
    ratios: list[dict[str, float]] = []
    refinement_passed = True
    for coarse, fine in zip(scale_names, scale_names[1:]):
        ratio_x = center_angles[coarse]["xRadians"] / center_angles[fine]["xRadians"]
        ratio_y = center_angles[coarse]["yRadians"] / center_angles[fine]["yRadians"]
        ratios.append({"x": ratio_x, "y": ratio_y})
        refinement_passed &= all(
            TOLERANCES["differential_refinement_ratio_min"]
            <= ratio
            <= TOLERANCES["differential_refinement_ratio_max"]
            for ratio in (ratio_x, ratio_y)
        )
    refinement["ratiosFor4xWidth"] = ratios
    refinement["passed"] = refinement_passed

    metallib = find_metallib(binary)
    build_freshness = production_build_freshness(binary, metallib)
    production_sources = [
        ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilder.swift",
        ROOT / "Blackhole" / "Metal" / "gr_math.metal",
        *trace_source_files(ROOT / "Blackhole/Metal/volume_rt.metal"),
    ]
    production_manifest = {
        "binary": str(binary),
        "binarySHA256": sha256(binary),
        "binaryBytes": binary.stat().st_size,
        "metallib": str(metallib) if metallib else None,
        "metallibSHA256": sha256(metallib) if metallib else None,
        "packedABIPassed": abi_passed,
        "buildCommands": renderer_build_commands,
        "existingObserverDiagnosticUsed": True,
        "productionPatchRequired": False,
        "normalRendererABIOrDispatchChangedByCAM0": False,
        "buildFreshness": build_freshness,
        "sourceInputs": {str(path): sha256(path) for path in production_sources},
    }

    pbrt_runtime_passed = all(pbrt_repeats.values()) and production_repeat_identical
    cases_passed = all(result["passed"] for result in case_results.values())
    thin_lens_passed = all(
        result["passed"] for result in thin_lens_results.values()
    )
    source_passed = source_before["passed"] and source_after["passed"] and source_archive["passed"]
    passed = (
        source_passed
        and probe_build["passed"]
        and production_manifest["packedABIPassed"]
        and build_freshness["passed"]
        and pbrt_runtime_passed
        and refinement_passed
        and cases_passed
        and thin_lens_passed
        and normal_renderer_smoke["passed"]
    )

    metrics = {
        "schema": "BH-CAM-PBRT-1",
        "passed": passed,
        "status": "PASS-SCOPED / FAIL-PROMOTION" if passed else "FAIL-SCOPED",
        "scope": {
            "validated": [
                "flat observer-local pinhole ray origin/direction",
                "explicit horizontal field of view and aspect mapping",
                "raster-y and forward-axis convention mapping",
                "one-pixel GenerateRayDifferential directions",
                "production Release Metal observer-local and coordinate-world diagnostics",
                "pbrt PerspectiveCamera thin-lens origin/direction and focal-plane intersection against an independent binary64 paraxial construction",
                "pbrt PerspectiveCamera importance and position/direction PDFs against their declared analytic geometry",
                "normal precise Release renderer dispatch, output ABI, terminal ledger, and deterministic repeat smoke",
            ],
            "notValidated": [
                "curved-spacetime observer definition by pbrt",
                "production lensRadius>0 ray launch (the current production DOF is a downstream image-space approximation)",
                "pbrt RealisticCamera",
                "scene-to-film absolute spectral irradiance or exposure",
                "sensor QE, CFA, noise, saturation, or ADC",
            ],
            "scientificPromotionPassed": False,
        },
        "axisConvention": {
            "blackhole": "n_LOS=normalize(x*right+y*up-d*back), raster y increases with +up",
            "pbrt": "+x right, +y up, +z forward; raster y increases downward",
            "localMapPbrtToBlackhole": "(x,-y,-z)",
            "worldFromPbrtCameraColumns": "(Blackhole right,-Blackhole up,-Blackhole back)",
            "screenWindow": "[-1,1] x [-height/width,+height/width]",
            "fov": "horizontal degrees; d=width/(2*tan(fov/2))",
            "pixelCenter": "pFilm=(gx+0.5,gy+0.5)",
            "comparisonBoundary": "observer local orthonormal rest frame before GR launch",
        },
        "tolerances": TOLERANCES,
        "frozenCorpus": [case.__dict__ for case in CASES],
        "frozenThinLensCorpus": [case.__dict__ for case in THIN_LENS_CASES],
        "frozenThinLensSamples": THIN_LENS_SAMPLES,
        "pbrt": {
            "repository": PBRT_REPOSITORY,
            "commit": PBRT_COMMIT,
            "sourceBeforeBuild": source_before,
            "sourceAfterBuild": source_after,
            "githubSourceArchive": source_archive,
            "build": probe_build,
            "actualFunctionsExecuted": [
                "pbrt::PerspectiveCamera::GenerateRay",
                "pbrt::PerspectiveCamera::GenerateRayDifferential",
                "pbrt::PerspectiveCamera::We",
                "pbrt::PerspectiveCamera::PDF_We",
            ],
            "probeRepeatByteIdentical": pbrt_repeats,
        },
        "production": production_manifest,
        "productionRepeatCollisionByteIdentical": production_repeat_identical,
        "numericLevels": refinement,
        "cases": case_results,
        "thinLensReferenceCases": thin_lens_results,
        "normalReleaseRendererSmoke": normal_renderer_smoke,
        "outputs": outputs,
        "toolchain": {
            "platform": platform.platform(),
            "python": sys.version,
            "git": command_output(["git", "--version"]),
            "cmake": command_output([cmake, "--version"]).splitlines()[0],
            "clang": command_output(["/usr/bin/clang++", "--version"]),
            "xcode": command_output(["xcodebuild", "-version"]),
        },
        "projectProvenance": project_provenance(),
        "commands": commands,
    }
    report = args.out_dir / "camera_pbrt_benchmark.json"
    report.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": passed,
                "status": metrics["status"],
                "report": str(report),
                "reportSHA256": sha256(report),
                "caseCount": len(case_results),
                "thinLensReferenceCaseCount": len(thin_lens_results),
                "normalReleaseRendererSmokePassed": normal_renderer_smoke["passed"],
                "pbrtProbeSHA256": probe_build["probeSHA256"],
                "productionBinarySHA256": production_manifest["binarySHA256"],
            },
            indent=2,
        )
    )
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
