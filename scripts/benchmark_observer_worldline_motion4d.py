#!/usr/bin/env python3
"""OBS-1: reproduce the second external transported-worldline family with Motion4D.

The script fetches a pinned, pristine Motion4D commit and pinned GSL source
into ``/private/tmp``, builds the external library without copying it into this
repository, compiles ``scripts/motion4d_worldline_harness.cpp``, generates five
production observer-worldline readbacks from one immutable Release
binary/metallib pair, and compares identical proper-time events.

Motion4D itself owns the metric connection, timelike geodesic integration,
parallel transport, prescribed-worldline acceleration, and Fermi--Walker
transport.  The adapter supplies only common initial data and sample times.

This is deliberately PASS-SCOPED evidence.  It does not promote arbitrary
worldlines, horizon-regular free fall, slow light, volume/GRMHD timing,
ray-bundle timing, or the exact-coplanar transfer prescription.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
HARNESS_SOURCE = ROOT / "scripts" / "motion4d_worldline_harness.cpp"

MOTION4D_REPOSITORY = "https://github.com/tauzero7/Motion4D.git"
MOTION4D_COMMIT = "77c9b0787ef9bfeffbba144e57e6c2a45e2c99c7"
MOTION4D_TREE = "34662da5326d26736a627d6065e4100739a54061"
MOTION4D_GIT_ARCHIVE_SHA256 = "425f406bdc46fa73a37f37049fa0771a568d4eb39ae5a104cae8685af1f36757"

GSL_VERSION = "2.8"
GSL_URL = f"https://ftpmirror.gnu.org/gnu/gsl/gsl-{GSL_VERSION}.tar.gz"
GSL_SOURCE_SHA256 = "6a99eeed15632c6354895b1dd542ed5a855c0f15d9ad1326c6fe2b2c9e423190"
CMAKE_VERSION = "3.31.6"

# Reference artifacts from the frozen macOS 27 / Apple clang 21 / ARM64 run.
# Source and dependency archive checksums are universal gates.  Compiled bytes
# are recorded for provenance and become mandatory only with
# --require-reference-library-sha256 because compiler/SDK load commands are
# platform dependent.
REFERENCE_LIBRARY_SHA256 = "29c8e8896fa48c5b88e8ad38d65edd2bcd6da8a22332a1df1a1d9ebc765e065b"
REFERENCE_GSL_LIBRARY_SHA256 = "7546706cea6019c38c24fdd8a146d134408740b651887a6208bf6138fb0e38d1"
REFERENCE_GSL_CBLAS_SHA256 = "b275f94270f5c0e11ba33fcf1dabdd11d9bd2fb3d0a1575b1598fa9d90d54659"
REFERENCE_CMAKE_BINARY_SHA256 = "cb2cbe87f7a7914bec020cf4afcda9c0e64ded2c69ed70a75cd46a2b45674c80"

MOTION4D_RELEVANT_SOURCE_SHA256: dict[str, str] = {
    "CMakeLists.txt": "20a7fea7f33ba5e2f2eaba1096a326547629b9bad7b80c69f858ac56e0304c4d",
    "README.md": "4c5a62498df2b9389be12ea6267669faf95d277700270b3b19801decdf9209c5",
    "src/motion/m4dGeodesic.h": "fd2a5261fe1e0dfaa357a95650e8cab9a20bf0741b35470bfa0c8cfc0b21ec21",
    "src/motion/m4dGeodesic.cpp": "053c3b8df01c7f8ae1ece8b509538165fc31fbf993b70ce82b10a9fcf54499f2",
    "src/motion/m4dGeodesicRK4.h": "a96d2222f919594a686758f633df08b877e5540b2804a457bf74072b00f7ec6c",
    "src/motion/m4dGeodesicRK4.cpp": "c06e64c59bcdfc094997fb7ee66a167eaf6a67f113e1edf30f6c711ea5afa240",
    "src/motion/m4dFermiWalker.h": "4ea37df9d2d27ab8036e4c896f6a4e9ac76a630e0a0a77005e8a987472c899e3",
    "src/motion/m4dFermiWalker.cpp": "19ee75168659fbe34fcbd75498fbf399321b9f0c17a44f116aed62614bcc2190",
    "src/motion/m4dMotion.h": "f11a0a7a7cca1ff8535e1093950ceeb59e55f68aa55e33520a53673fd8c08c54",
    "src/motion/m4dMotion.cpp": "6bafd19c7e69a7a680d6ffec45444e2220ff17820d7158ad60db67898db3ce49",
    "src/metric/m4dMetricSchwarzschild.h": "47ae5672ca6ad8a21e339bbe8a9764f6f3f8eff45b70bbad79b4a948adc77e71",
    "src/metric/m4dMetricSchwarzschild.cpp": "d5eb7d26339e0a1ff99b960414ea70dca5bc9b110e2d1a76332e7a060c330420",
    "src/metric/m4dMetricKerrBL.h": "9a1f47b0fc23bfb114e85abbcd666888b2bb9c8fa5a102785696ebcb39ac06d3",
    "src/metric/m4dMetricKerrBL.cpp": "2246463bd3ffaf8699536bb0e87a5036abc783fc32e814391be7868bfa851ac0",
    "test/testCircular/testCircular.cpp": "195251d149e284203ed62b497587362df6eb34f8709576aa8dac3b49023dc0f5",
    "test/testFWworldline/testFWworldline.cpp": "469cb19193f70aada128ad0620168de765d1b672e292cb362093505513005057",
    "test/calcParallel/calcParallel.cpp": "c921ac9de1342c8fca3c39f519d64c19d7dfb0e14484f99ec1987e35d2ed4bc5",
    "test/calcParallel/kerr_timelike.ini": "2b7772618690162635c61b1c7770750fd70740a7debfb643975db672c3d814a0",
}

TRANSPORT_STEPS_M = (0.01, 0.001, 0.0001)
DE_SITTER_STEPS_M = (0.04, 0.02, 0.01)

TOLERANCES: dict[str, float] = {
    "production_event_abs": 5.0e-7,
    "production_velocity_abs": 5.0e-7,
    "production_acceleration_abs": 5.0e-7,
    "production_attitude_abs": 5.0e-7,
    "external_medium_fine_component_abs": 5.0e-10,
    "external_finest_gram_abs": 2.0e-10,
    "schwarzschild_de_sitter_angle_abs_rad": 2.0e-9,
    "negative_control_minimum_attitude_abs": 1.0e-3,
    "native_parallel_angle_abs_deg": 1.0e-2,
    "native_fermi_walker_angle_abs_deg": 2.0e-1,
}


@dataclass(frozen=True)
class ExternalPaths:
    root: Path
    clone: Path
    archive: Path
    source: Path
    build: Path
    deps: Path
    gsl_archive: Path
    gsl_source: Path
    gsl_build: Path
    gsl_install: Path
    cmake_venv: Path
    harness_binary: Path


@dataclass(frozen=True)
class ProductionCase:
    name: str
    metric: str
    spin: float
    mode: str
    transport: str
    omega: float
    width: int
    height: int
    samples: int
    tau_open_s: float
    shutter_s: float
    shutter: str
    row_delay_s: float


def production_cases() -> tuple[ProductionCase, ...]:
    orbital = 24.0**1.5
    return (
        ProductionCase(
            "schwarz_rolling_circular_parallel", "schwarzschild", 0.0,
            "circular-prograde", "parallel", 1.0 / orbital,
            32, 18, 4, 0.02, 0.05, "rolling", 0.001,
        ),
        ProductionCase(
            "schwarz_accelerated_omega0p004_fermi_walker", "schwarzschild", 0.0,
            "accelerated", "fermi-walker", 0.004,
            16, 10, 8, 0.02, 0.05, "global", 0.0,
        ),
        ProductionCase(
            "kerr_p0p7_circular_aligned_parallel", "kerr", 0.7,
            "circular-prograde", "parallel", 1.0 / (orbital + 0.7),
            16, 10, 8, 0.02, 0.05, "global", 0.0,
        ),
        ProductionCase(
            "kerr_m0p7_circular_aligned_parallel", "kerr", -0.7,
            "circular-prograde", "parallel", -1.0 / (orbital + 0.7),
            16, 10, 8, 0.02, 0.05, "global", 0.0,
        ),
        ProductionCase(
            "kerr_p0p7_accelerated_omega0p004_fermi_walker", "kerr", 0.7,
            "accelerated", "fermi-walker", 0.004,
            16, 10, 8, 0.02, 0.05, "global", 0.0,
        ),
    )


def parse_args() -> argparse.Namespace:
    # `platform.machine()` reports the interpreter architecture.  A Rosetta
    # Python therefore says x86_64 on an arm64 host and silently builds an
    # incompatible external reference.  Resolve the kernel architecture first;
    # `--arch` remains available for an intentional cross-build.
    try:
        machine = subprocess.run(
            ["/usr/bin/uname", "-m"],
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip().lower()
    except (OSError, subprocess.SubprocessError):
        machine = platform.machine().lower()
    default_arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir", type=Path,
        default=Path(f"/private/tmp/bh_motion4d_worldline_{MOTION4D_COMMIT[:12]}"),
        help="external source/dependency/build root; must resolve under /private/tmp",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=Path("/private/tmp/bh_observer_worldline_motion4d"),
        help="validation evidence directory",
    )
    parser.add_argument("--binary", type=Path, help="immutable current Release Blackhole binary")
    parser.add_argument("--metallib", type=Path, help="defaults to default.metallib beside --binary")
    parser.add_argument("--expected-binary-sha256", help="optional predeclared immutable product digest")
    parser.add_argument("--expected-metallib-sha256", help="optional predeclared immutable metallib digest")
    parser.add_argument("--arch", choices=("arm64", "x86_64"), default=default_arch)
    parser.add_argument("--clang", default="/usr/bin/clang")
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument("--cmake", type=Path, help=f"optional CMake {CMAKE_VERSION} executable")
    parser.add_argument("--jobs", type=int, default=max(1, min(8, os.cpu_count() or 1)))
    parser.add_argument("--product-timeout", type=float, default=240.0)
    parser.add_argument("--native-timeout", type=float, default=300.0)
    parser.add_argument("--offline", action="store_true", help="forbid downloads/fetches and reuse verified files")
    parser.add_argument("--rebuild-external", action="store_true", help="recreate generated external source/build trees")
    parser.add_argument(
        "--require-reference-library-sha256", action="store_true",
        help="require the platform-specific reference libm4d.dylib digest",
    )
    parser.add_argument(
        "--prepare-only", action="store_true",
        help="fetch/build and run native smoke gates, but do not execute the renderer",
    )
    parser.add_argument(
        "--static-manifest", action="store_true",
        help="print pins, checksums, corpus, tolerances, and build recipe without building",
    )
    parser.add_argument("--manifest-out", type=Path, help="write --static-manifest JSON here instead of stdout")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def file_snapshot(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "sha256": sha256(path),
        "size": stat.st_size,
        "mtimeNs": stat.st_mtime_ns,
        "device": stat.st_dev,
        "inode": stat.st_ino,
    }


def static_manifest() -> dict[str, Any]:
    cases = production_cases()
    manifest: dict[str, Any] = {
        "schema": "gargantua.observer-worldline-motion4d-static-manifest.v1",
        "scope": "second independent external transported-worldline family; PASS-SCOPED only",
        "external": {
            "project": "Motion4D",
            "repository": MOTION4D_REPOSITORY,
            "commit": MOTION4D_COMMIT,
            "tree": MOTION4D_TREE,
            "gitArchiveSha256": MOTION4D_GIT_ARCHIVE_SHA256,
            "relevantSourceSha256": MOTION4D_RELEVANT_SOURCE_SHA256,
            "transportEntryPoints": [
                "m4d::GeodesicRK4::nextStepPar",
                "m4d::FermiWalker::nextStepWL",
                "m4d::FermiWalker::get_a_tau",
            ],
        },
        "dependencies": {
            "gsl": {"version": GSL_VERSION, "url": GSL_URL, "sourceSha256": GSL_SOURCE_SHA256},
            "cmake": {"version": CMAKE_VERSION},
        },
        "referenceCompiledArtifacts": {
            "platform": "macOS 27 / Apple clang 21 / arm64",
            "libm4dDylibSha256": REFERENCE_LIBRARY_SHA256,
            "libgslDylibSha256": REFERENCE_GSL_LIBRARY_SHA256,
            "libgslCblasDylibSha256": REFERENCE_GSL_CBLAS_SHA256,
            "cmakeBinarySha256": REFERENCE_CMAKE_BINARY_SHA256,
            "note": "compiled hashes are platform-specific; source/archive hashes are universal gates",
        },
        "adapter": {
            "path": str(HARNESS_SOURCE.relative_to(ROOT)),
            "sha256": sha256(HARNESS_SOURCE) if HARNESS_SOURCE.is_file() else None,
            "ownsTransportEquation": False,
            "commonInputsOnly": [
                "Boyer-Lindquist initial event", "mass/spin/radius", "coordinate angular velocity",
                "initial metric-orthonormal screen triad", "production proper-time samples",
            ],
        },
        "corpus": [
            {
                "name": case.name,
                "metric": case.metric,
                "spin": case.spin,
                "mode": case.mode,
                "transport": case.transport,
                "coordinateOmegaMInverse": case.omega,
                "image": [case.width, case.height],
                "samples": case.samples,
                "shutter": case.shutter,
            }
            for case in cases
        ],
        "refinement": {
            "eventComparisonMaxStepM": list(TRANSPORT_STEPS_M),
            "completeOrbitMaxStepM": list(DE_SITTER_STEPS_M),
            "noReorthonormalization": True,
        },
        "tolerances": TOLERANCES,
        "negativeControls": [
            "0.05-rad initial-yaw mutation must exceed the attitude mismatch floor",
            "non-timelike circular request must return nonzero and report 'not timelike'",
            "native sub-ISCO demonstration input r=5M must reject before integration",
        ],
        "productBinding": {
            "binaryAndMetallibHashedBeforeAndAfterEveryCase": True,
            "binaryAndMetallibFileIdentityMustRemainStable": True,
            "optionalPredeclaredDigests": ["--expected-binary-sha256", "--expected-metallib-sha256"],
            "packedAbiCheckedBeforeAndAfterCorpus": True,
        },
        "buildRecipe": [
            f"git fetch --depth 1 {MOTION4D_REPOSITORY} {MOTION4D_COMMIT}",
            f"git archive --format=tar --prefix=motion4d-source/ {MOTION4D_COMMIT}  # sha256 {MOTION4D_GIT_ARCHIVE_SHA256}",
            f"download {GSL_URL}  # sha256 {GSL_SOURCE_SHA256}",
            "configure/build/install GSL with Apple clang and the selected architecture",
            "cmake -DCOMPILE_TEST_PRGS=ON -DCOMPILE_ALL_METRICS=OFF -DGSL_DIR=<prefix> -DGSL_LIB_DIR=<prefix>/lib",
            "compile scripts/motion4d_worldline_harness.cpp against the resulting libm4d/GSL libraries",
            "run upstream circular/Fermi-Walker demonstrations, adapter refinement, production comparison, and negative gates",
        ],
        "promotion": {
            "allowedOnPass": "external transported-worldline family 2/2 for the declared circular corpus",
            "broadOBS1Promotion": False,
            "status": "FAIL-PROMOTION",
        },
    }
    return manifest


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json_object(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def resolved_tool(command: str) -> str:
    candidate = Path(command).expanduser()
    if candidate.is_absolute():
        return str(candidate.resolve())
    located = shutil.which(command)
    return str(Path(located).resolve()) if located else command


def reusable_build(
    marker: Path,
    recipe: dict[str, Any],
    artifacts: dict[str, Path],
) -> bool:
    payload = read_json_object(marker)
    if payload is None or payload.get("recipe") != recipe:
        return False
    recorded = payload.get("artifacts")
    if not isinstance(recorded, dict):
        return False
    for name, path in artifacts.items():
        expected = recorded.get(name)
        if not path.is_file() or not isinstance(expected, dict):
            return False
        if expected.get("path") != str(path.resolve()) or expected.get("sha256") != sha256(path):
            return False
    return True


def command_output(command: Sequence[str | Path], *, cwd: Path = ROOT) -> str:
    completed = subprocess.run(
        [str(item) for item in command], cwd=str(cwd), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if completed.returncode != 0:
        return f"unavailable (exit {completed.returncode}): {completed.stderr.strip()}"
    return completed.stdout.rstrip()


def run(
    command: Sequence[str | Path],
    *,
    cwd: Path = ROOT,
    timeout: float | None = None,
    check: bool = True,
    quiet: bool = False,
    commands: list[list[str]] | None = None,
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    cmd = [str(item) for item in command]
    if commands is not None:
        commands.append(cmd)
    if not quiet:
        print("+", shlex.join(cmd), flush=True)
    completed = subprocess.run(
        cmd, cwd=str(cwd), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, check=False, env=environment,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {shlex.join(cmd)}\n"
            f"stdout:\n{completed.stdout[-4000:]}\nstderr:\n{completed.stderr[-4000:]}"
        )
    return completed


def run_logged(
    command: Sequence[str | Path],
    *,
    stdout_path: Path,
    stderr_path: Path,
    cwd: Path = ROOT,
    timeout: float | None = None,
    quiet: bool = False,
    commands: list[list[str]] | None = None,
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = run(
        command, cwd=cwd, timeout=timeout, check=False, quiet=quiet,
        commands=commands, environment=environment,
    )
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    stderr_path.write_text(completed.stderr, encoding="utf-8")
    return completed


def ensure_private_tmp(path: Path, label: str) -> Path:
    resolved = path.expanduser().resolve()
    private_tmp = Path("/private/tmp").resolve()
    try:
        common = Path(os.path.commonpath((str(resolved), str(private_tmp))))
    except ValueError as error:
        raise ValueError(f"{label} must resolve under /private/tmp: {path}") from error
    if common != private_tmp or resolved == private_tmp:
        raise ValueError(f"{label} must be a dedicated directory under /private/tmp: {resolved}")
    return resolved


def make_paths(root: Path) -> ExternalPaths:
    deps = root / "deps"
    return ExternalPaths(
        root=root,
        clone=root / "motion4d-pinned-clone",
        archive=root / f"motion4d-{MOTION4D_COMMIT[:12]}.tar",
        source=root / "motion4d-source",
        build=root / "motion4d-build",
        deps=deps,
        gsl_archive=deps / f"gsl-{GSL_VERSION}.tar.gz",
        gsl_source=deps / "gsl-source",
        gsl_build=deps / "gsl-build",
        gsl_install=deps / "gsl-install",
        cmake_venv=deps / f"cmake-{CMAKE_VERSION}-venv",
        harness_binary=root / "bin" / "motion4d_worldline_harness",
    )


def remove_generated_external(paths: ExternalPaths) -> None:
    for path in (paths.source, paths.build, paths.gsl_source, paths.gsl_build, paths.gsl_install, paths.harness_binary.parent):
        if path.exists():
            shutil.rmtree(path)


def atomic_download(
    url: str,
    destination: Path,
    expected_sha256: str,
    *,
    offline: bool,
    quiet: bool,
    commands: list[list[str]],
) -> None:
    if destination.is_file() and sha256(destination) == expected_sha256:
        return
    if offline:
        raise FileNotFoundError(f"offline mode lacks verified download: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    if temporary.exists():
        temporary.unlink()
    run(
        ["curl", "--fail", "--location", "--proto", "=https", "--tlsv1.2", url, "-o", temporary],
        quiet=quiet, commands=commands,
    )
    actual = sha256(temporary)
    if actual != expected_sha256:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"download checksum mismatch for {url}: {actual} != {expected_sha256}")
    temporary.replace(destination)


def verify_relevant_source(source: Path) -> dict[str, str]:
    actual: dict[str, str] = {}
    for relative, expected in MOTION4D_RELEVANT_SOURCE_SHA256.items():
        path = source / relative
        if not path.is_file():
            raise FileNotFoundError(f"pinned Motion4D source missing: {path}")
        digest = sha256(path)
        actual[relative] = digest
        if digest != expected:
            raise RuntimeError(f"Motion4D source checksum mismatch: {relative}: {digest} != {expected}")
    return actual


def ensure_motion4d_source(
    paths: ExternalPaths,
    *,
    offline: bool,
    quiet: bool,
    commands: list[list[str]],
) -> dict[str, Any]:
    if not paths.clone.exists():
        if offline:
            raise FileNotFoundError(f"offline mode lacks pinned Motion4D clone: {paths.clone}")
        paths.clone.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "init", paths.clone], quiet=quiet, commands=commands)
        run(["git", "-C", paths.clone, "remote", "add", "origin", MOTION4D_REPOSITORY], quiet=quiet, commands=commands)
        run(
            ["git", "-C", paths.clone, "fetch", "--depth", "1", "origin", MOTION4D_COMMIT],
            quiet=quiet, commands=commands,
        )
        run(["git", "-C", paths.clone, "checkout", "--detach", MOTION4D_COMMIT], quiet=quiet, commands=commands)
    if not (paths.clone / ".git").is_dir():
        raise RuntimeError(f"Motion4D clone path is not a Git worktree: {paths.clone}")
    remote = command_output(["git", "-C", paths.clone, "remote", "get-url", "origin"])
    if remote != MOTION4D_REPOSITORY:
        raise RuntimeError(f"unexpected Motion4D remote: {remote}")
    commit = command_output(["git", "-C", paths.clone, "rev-parse", "HEAD"])
    tree = command_output(["git", "-C", paths.clone, "rev-parse", "HEAD^{tree}"])
    status = command_output(["git", "-C", paths.clone, "status", "--porcelain=v1"])
    if commit != MOTION4D_COMMIT or tree != MOTION4D_TREE or status:
        raise RuntimeError(
            f"pinned Motion4D clone provenance failed: commit={commit}, tree={tree}, status={status!r}"
        )
    verify_relevant_source(paths.clone)

    if not paths.archive.is_file() or sha256(paths.archive) != MOTION4D_GIT_ARCHIVE_SHA256:
        temporary = paths.archive.with_name(paths.archive.name + ".tmp")
        temporary.unlink(missing_ok=True)
        run(
            ["git", "-C", paths.clone, "archive", "--format=tar", "--prefix=motion4d-source/", "-o", temporary, MOTION4D_COMMIT],
            quiet=quiet, commands=commands,
        )
        actual = sha256(temporary)
        if actual != MOTION4D_GIT_ARCHIVE_SHA256:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(f"Motion4D git archive checksum mismatch: {actual}")
        temporary.replace(paths.archive)

    source_valid = paths.source.is_dir()
    if source_valid:
        try:
            verify_relevant_source(paths.source)
        except (FileNotFoundError, RuntimeError):
            source_valid = False
    if not source_valid:
        if paths.source.exists():
            shutil.rmtree(paths.source)
        run(["tar", "-xf", paths.archive, "-C", paths.root], quiet=quiet, commands=commands)
    relevant = verify_relevant_source(paths.source)
    return {
        "repository": MOTION4D_REPOSITORY,
        "commit": commit,
        "tree": tree,
        "clone": str(paths.clone),
        "cloneStatusPorcelain": status,
        "archive": str(paths.archive),
        "archiveSha256": sha256(paths.archive),
        "source": str(paths.source),
        "relevantSourceSha256": relevant,
    }


def ensure_cmake(
    args: argparse.Namespace,
    paths: ExternalPaths,
    commands: list[list[str]],
) -> Path:
    if args.cmake is not None:
        cmake = args.cmake.expanduser().resolve()
        if not cmake.is_file():
            raise FileNotFoundError(cmake)
    else:
        cmake = paths.cmake_venv / "bin" / "cmake"
        if not cmake.is_file():
            if args.offline:
                raise FileNotFoundError(f"offline mode lacks pinned CMake: {cmake}")
            paths.cmake_venv.parent.mkdir(parents=True, exist_ok=True)
            run([sys.executable, "-m", "venv", paths.cmake_venv], quiet=args.quiet, commands=commands)
            run(
                [paths.cmake_venv / "bin" / "python", "-m", "pip", "install", "--disable-pip-version-check", f"cmake=={CMAKE_VERSION}"],
                quiet=args.quiet, commands=commands,
            )
    version = command_output([cmake, "--version"])
    first_line = version.splitlines()[0] if version else ""
    if first_line != f"cmake version {CMAKE_VERSION}":
        raise RuntimeError(f"expected CMake {CMAKE_VERSION}, got {first_line!r}")
    return cmake


def ensure_gsl(
    args: argparse.Namespace,
    paths: ExternalPaths,
    commands: list[list[str]],
) -> dict[str, Any]:
    atomic_download(
        GSL_URL, paths.gsl_archive, GSL_SOURCE_SHA256,
        offline=args.offline, quiet=args.quiet, commands=commands,
    )
    gsl_library = paths.gsl_install / "lib" / "libgsl.28.dylib"
    cblas_library = paths.gsl_install / "lib" / "libgslcblas.0.dylib"
    marker = paths.gsl_install / ".gargantua-gsl-build.json"
    recipe = {
        "schema": "gargantua.gsl-build-recipe.v1",
        "version": GSL_VERSION,
        "sourceSha256": GSL_SOURCE_SHA256,
        "arch": args.arch,
        "cc": resolved_tool(args.clang),
        "cxx": resolved_tool(args.clangxx),
        "ccVersion": command_output([args.clang, "--version"]),
        "cxxVersion": command_output([args.clangxx, "--version"]),
        "cflags": f"-O2 -arch {args.arch}",
        "cxxflags": f"-O2 -arch {args.arch}",
        "configure": [f"--prefix={paths.gsl_install}"],
    }
    artifacts = {"libgsl": gsl_library, "libgslcblas": cblas_library}
    reused = reusable_build(marker, recipe, artifacts)
    if not reused:
        for path in (paths.gsl_source, paths.gsl_build, paths.gsl_install):
            if path.exists():
                shutil.rmtree(path)
        paths.gsl_source.mkdir(parents=True, exist_ok=True)
        paths.gsl_build.mkdir(parents=True, exist_ok=True)
        run(
            ["tar", "-xzf", paths.gsl_archive, "--strip-components=1", "-C", paths.gsl_source],
            quiet=args.quiet, commands=commands,
        )
        environment = os.environ.copy()
        environment.update(
            CC=args.clang,
            CXX=args.clangxx,
            CFLAGS=f"-O2 -arch {args.arch}",
            CXXFLAGS=f"-O2 -arch {args.arch}",
        )
        run(
            [paths.gsl_source / "configure", f"--prefix={paths.gsl_install}"],
            cwd=paths.gsl_build, quiet=args.quiet, commands=commands, environment=environment,
        )
        run(["make", f"-j{args.jobs}"], cwd=paths.gsl_build, quiet=args.quiet, commands=commands, environment=environment)
        run(["make", "install"], cwd=paths.gsl_build, quiet=args.quiet, commands=commands, environment=environment)
    if not gsl_library.is_file() or not cblas_library.is_file():
        raise FileNotFoundError("pinned GSL build did not produce expected dylibs")
    if not reused:
        write_json(marker, {
            "recipe": recipe,
            "artifacts": {name: file_snapshot(path) for name, path in artifacts.items()},
        })
    return {
        "version": GSL_VERSION,
        "sourceArchive": str(paths.gsl_archive),
        "sourceSha256": sha256(paths.gsl_archive),
        "install": str(paths.gsl_install),
        "library": str(gsl_library),
        "librarySha256": sha256(gsl_library),
        "referenceLibrarySha256": REFERENCE_GSL_LIBRARY_SHA256,
        "referenceLibraryMatch": sha256(gsl_library) == REFERENCE_GSL_LIBRARY_SHA256,
        "cblasLibrary": str(cblas_library),
        "cblasLibrarySha256": sha256(cblas_library),
        "referenceCblasLibrarySha256": REFERENCE_GSL_CBLAS_SHA256,
        "referenceCblasLibraryMatch": sha256(cblas_library) == REFERENCE_GSL_CBLAS_SHA256,
        "buildRecipeMarker": str(marker),
        "buildRecipeMarkerSha256": sha256(marker),
        "reusedVerifiedBuild": reused,
    }


def build_motion4d(
    args: argparse.Namespace,
    paths: ExternalPaths,
    cmake: Path,
    gsl: dict[str, Any],
    commands: list[list[str]],
) -> dict[str, Any]:
    library = paths.source / "lib" / "libm4d.dylib"
    circular = paths.source / "test" / "testCircular" / "m4dTestCircular"
    fermi_walker = paths.source / "test" / "testFWworldline" / "m4dTestFWworldline"
    marker = paths.build / "gargantua-motion4d-build.json"
    recipe = {
        "schema": "gargantua.motion4d-build-recipe.v1",
        "repository": MOTION4D_REPOSITORY,
        "commit": MOTION4D_COMMIT,
        "tree": MOTION4D_TREE,
        "archiveSha256": MOTION4D_GIT_ARCHIVE_SHA256,
        "relevantSourceSha256": MOTION4D_RELEVANT_SOURCE_SHA256,
        "arch": args.arch,
        "cc": resolved_tool(args.clang),
        "cxx": resolved_tool(args.clangxx),
        "ccVersion": command_output([args.clang, "--version"]),
        "cxxVersion": command_output([args.clangxx, "--version"]),
        "cmake": str(cmake.resolve()),
        "cmakeSha256": sha256(cmake),
        "cmakeVersion": command_output([cmake, "--version"]).splitlines()[0],
        "gslLibrarySha256": gsl["librarySha256"],
        "gslCblasSha256": gsl["cblasLibrarySha256"],
        "configureFlags": [
            "CMAKE_BUILD_TYPE=Release",
            f"CMAKE_OSX_ARCHITECTURES={args.arch}",
            "CMAKE_CXX_STANDARD=11",
            "COMPILE_TEST_PRGS=ON",
            "COMPILE_ALL_METRICS=OFF",
        ],
    }
    artifacts = {
        "libm4d": library,
        "m4dTestCircular": circular,
        "m4dTestFermiWalker": fermi_walker,
    }
    reused = reusable_build(marker, recipe, artifacts)
    if not reused:
        # A missing/mismatched marker is not trusted. Re-extract the pinned
        # archive so no stale unlisted source file can influence the rebuild.
        for path in (paths.source, paths.build):
            if path.exists():
                shutil.rmtree(path)
        run(["tar", "-xf", paths.archive, "-C", paths.root], quiet=args.quiet, commands=commands)
        verify_relevant_source(paths.source)
        paths.build.mkdir(parents=True, exist_ok=True)
        configure = [
            cmake,
            "-S", paths.source,
            "-B", paths.build,
            "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_OSX_ARCHITECTURES={args.arch}",
            f"-DCMAKE_C_COMPILER={args.clang}",
            f"-DCMAKE_CXX_COMPILER={args.clangxx}",
            "-DCMAKE_CXX_STANDARD=11",
            "-DCOMPILE_TEST_PRGS=ON",
            "-DCOMPILE_ALL_METRICS=OFF",
            f"-DGSL_DIR={paths.gsl_install}",
            f"-DGSL_LIB_DIR={paths.gsl_install / 'lib'}",
        ]
        run(configure, quiet=args.quiet, commands=commands)
        run([cmake, "--build", paths.build, "--config", "Release", "--parallel", str(args.jobs)], quiet=args.quiet, commands=commands)
    if not all(path.is_file() for path in (library, circular, fermi_walker)):
        raise FileNotFoundError("Motion4D build did not produce required library/test executables")
    verify_relevant_source(paths.source)
    if not reused:
        write_json(marker, {
            "recipe": recipe,
            "artifacts": {name: file_snapshot(path) for name, path in artifacts.items()},
        })
    library_digest = sha256(library)
    if args.require_reference_library_sha256 and library_digest != REFERENCE_LIBRARY_SHA256:
        raise RuntimeError(
            f"libm4d reference digest mismatch: {library_digest} != {REFERENCE_LIBRARY_SHA256}"
        )
    return {
        "library": str(library),
        "librarySha256": library_digest,
        "referenceLibrarySha256": REFERENCE_LIBRARY_SHA256,
        "referenceLibraryMatch": library_digest == REFERENCE_LIBRARY_SHA256,
        "referenceLibraryRequired": args.require_reference_library_sha256,
        "buildRecipeMarker": str(marker),
        "buildRecipeMarkerSha256": sha256(marker),
        "reusedVerifiedBuild": reused,
        "testCircular": str(circular),
        "testFermiWalker": str(fermi_walker),
        "file": command_output(["file", library]),
        "linkage": command_output(["otool", "-L", library]),
    }


def parse_angle(pattern: str, text: str, label: str) -> float:
    match = re.search(pattern, text)
    if match is None:
        raise RuntimeError(f"Motion4D native {label} output has no reported angle")
    value = float(match.group(1))
    if not math.isfinite(value):
        raise RuntimeError(f"Motion4D native {label} angle is non-finite")
    return value


def run_native_smoke(
    args: argparse.Namespace,
    paths: ExternalPaths,
    motion4d: dict[str, Any],
    out_dir: Path,
    commands: list[list[str]],
) -> dict[str, Any]:
    native = out_dir / "native"
    native.mkdir(parents=True, exist_ok=True)
    circular = run_logged(
        [motion4d["testCircular"], "6"],
        stdout_path=native / "m4dTestCircular_r6.stdout",
        stderr_path=native / "m4dTestCircular_r6.stderr",
        timeout=args.native_timeout, quiet=args.quiet, commands=commands,
    )
    # The upstream successful demonstration unconditionally returns 1.
    if circular.returncode != 1:
        raise RuntimeError(f"Motion4D circular demonstration returned {circular.returncode}, expected upstream code 1")
    circular_angle = parse_angle(
        r"Geodesic precession of e_1 after one orbit:\s*([-+0-9.eE]+)\s*deg",
        circular.stderr, "parallel",
    )

    fw = run_logged(
        [motion4d["testFermiWalker"]],
        stdout_path=native / "m4dTestFWworldline.stdout",
        stderr_path=native / "m4dTestFWworldline.stderr",
        timeout=args.native_timeout, quiet=args.quiet, commands=commands,
    )
    if fw.returncode != 1:
        raise RuntimeError(f"Motion4D Fermi-Walker demonstration returned {fw.returncode}, expected upstream code 1")
    fw_angle = parse_angle(r"angle:\s*([-+0-9.eE]+)", fw.stderr, "Fermi-Walker")

    negative = run_logged(
        [motion4d["testCircular"], "5"],
        stdout_path=native / "m4dTestCircular_r5_negative.stdout",
        stderr_path=native / "m4dTestCircular_r5_negative.stderr",
        timeout=args.native_timeout, quiet=args.quiet, commands=commands,
    )
    if negative.returncode == 0 or "Radius must be greater" not in negative.stderr:
        raise RuntimeError("Motion4D sub-ISCO native negative control did not reject")

    expected = 360.0 * (1.0 - math.sqrt(1.0 - 3.0 / 6.0))
    gates = {
        "parallel_demo_completed": len(circular.stdout.splitlines()) > 60_000,
        "parallel_demo_angle": abs(circular_angle - expected) <= TOLERANCES["native_parallel_angle_abs_deg"],
        "fermi_walker_demo_completed": len(fw.stdout.splitlines()) > 6_000,
        "fermi_walker_demo_angle": abs(fw_angle - expected) <= TOLERANCES["native_fermi_walker_angle_abs_deg"],
        "sub_isco_rejected": negative.returncode != 0 and "Radius must be greater" in negative.stderr,
    }
    return {
        "semantics": "upstream demonstrations/smoke gates; CTest has no registered assertion tests and successful mains return 1",
        "analyticSchwarzschildAngleDeg": expected,
        "parallel": {
            "returnCode": circular.returncode,
            "records": len(circular.stdout.splitlines()),
            "reportedAngleDeg": circular_angle,
            "absoluteErrorDeg": abs(circular_angle - expected),
            "stdoutSha256": sha256(native / "m4dTestCircular_r6.stdout"),
            "stderrSha256": sha256(native / "m4dTestCircular_r6.stderr"),
        },
        "fermiWalker": {
            "returnCode": fw.returncode,
            "records": len(fw.stdout.splitlines()),
            "reportedAngleDeg": fw_angle,
            "absoluteErrorDeg": abs(fw_angle - expected),
            "stdoutSha256": sha256(native / "m4dTestFWworldline.stdout"),
            "stderrSha256": sha256(native / "m4dTestFWworldline.stderr"),
        },
        "negativeSubISCO": {
            "returnCode": negative.returncode,
            "rejectedBeforeIntegration": "Radius must be greater" in negative.stderr,
        },
        "gates": gates,
        "passed": all(gates.values()),
    }


def compile_harness(
    args: argparse.Namespace,
    paths: ExternalPaths,
    motion4d: dict[str, Any],
    gsl: dict[str, Any],
    commands: list[list[str]],
) -> dict[str, Any]:
    if not HARNESS_SOURCE.is_file():
        raise FileNotFoundError(HARNESS_SOURCE)
    paths.harness_binary.parent.mkdir(parents=True, exist_ok=True)
    command = [
        args.clangxx,
        "-std=gnu++11", "-O3", "-DNDEBUG", "-arch", args.arch,
        f"-I{paths.source / 'src'}",
        f"-I{paths.gsl_install / 'include'}",
        HARNESS_SOURCE,
        f"-L{paths.source / 'lib'}",
        f"-Wl,-rpath,{paths.source / 'lib'}",
        "-lm4d",
        f"-L{paths.gsl_install / 'lib'}",
        f"-Wl,-rpath,{paths.gsl_install / 'lib'}",
        "-lgsl", "-lgslcblas",
        "-o", paths.harness_binary,
    ]
    run(command, quiet=args.quiet, commands=commands)
    if not paths.harness_binary.is_file():
        raise FileNotFoundError(paths.harness_binary)
    return {
        "source": str(HARNESS_SOURCE),
        "sourceSha256": sha256(HARNESS_SOURCE),
        "binary": str(paths.harness_binary),
        "binarySha256": sha256(paths.harness_binary),
        "command": [str(item) for item in command],
        "file": command_output(["file", paths.harness_binary]),
        "linkage": command_output(["otool", "-L", paths.harness_binary]),
        "linkedMotion4dSha256": motion4d["librarySha256"],
        "linkedGslSha256": gsl["librarySha256"],
        "linkedGslCblasSha256": gsl["cblasLibrarySha256"],
    }


def load_production_validator() -> Any:
    source = ROOT / "scripts" / "validate_production_observer_worldline.py"
    spec = importlib.util.spec_from_file_location("motion4d_production_worldline_validator", source)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {source}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def assert_frozen_artifact(expected: dict[str, Any], path: Path, context: str) -> dict[str, Any]:
    actual = file_snapshot(path)
    if actual != expected:
        raise RuntimeError(
            f"{context}: immutable artifact changed during corpus\n"
            f"expected={json.dumps(expected, sort_keys=True)}\n"
            f"actual={json.dumps(actual, sort_keys=True)}"
        )
    return actual


def generate_production_readbacks(
    args: argparse.Namespace,
    out_dir: Path,
    commands: list[list[str]],
) -> dict[str, Any]:
    if args.binary is None:
        raise ValueError("full comparison requires --binary; use --prepare-only or --static-manifest otherwise")
    binary = args.binary.expanduser().resolve()
    metallib = (args.metallib or binary.with_name("default.metallib")).expanduser().resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer missing or not executable: {binary}")
    if not metallib.is_file():
        raise FileNotFoundError(f"metallib missing: {metallib}")
    frozen_binary = file_snapshot(binary)
    frozen_metallib = file_snapshot(metallib)
    if args.expected_binary_sha256 and frozen_binary["sha256"] != args.expected_binary_sha256:
        raise RuntimeError(
            f"predeclared binary digest mismatch: {frozen_binary['sha256']} != {args.expected_binary_sha256}"
        )
    if args.expected_metallib_sha256 and frozen_metallib["sha256"] != args.expected_metallib_sha256:
        raise RuntimeError(
            f"predeclared metallib digest mismatch: {frozen_metallib['sha256']} != {args.expected_metallib_sha256}"
        )

    production_dir = out_dir / "production"
    production_dir.mkdir(parents=True, exist_ok=True)
    abi_before = run_logged(
        [binary, "--validate-packed-abi"],
        stdout_path=production_dir / "packed_abi_before.stdout",
        stderr_path=production_dir / "packed_abi_before.stderr",
        timeout=args.product_timeout, quiet=args.quiet, commands=commands,
    )
    if abi_before.returncode != 0 or "validation passed" not in abi_before.stdout:
        raise RuntimeError("production packed-ABI preflight failed")
    assert_frozen_artifact(frozen_binary, binary, "packed-ABI preflight binary")
    assert_frozen_artifact(frozen_metallib, metallib, "packed-ABI preflight metallib")

    validator = load_production_validator()
    case_reports: list[dict[str, Any]] = []
    for case in production_cases():
        binary_before = assert_frozen_artifact(frozen_binary, binary, f"{case.name} binary before")
        metallib_before = assert_frozen_artifact(frozen_metallib, metallib, f"{case.name} metallib before")
        case_dir = production_dir / case.name
        case_dir.mkdir(parents=True, exist_ok=True)
        image = case_dir / "render.png"
        readback = case_dir / "readback.json"
        command = validator.base_command(
            binary, image,
            width=case.width, height=case.height,
            metric=case.metric, spin=case.spin, cam_x=12.0,
            samples=case.samples, tau_open_s=case.tau_open_s,
            shutter_s=case.shutter_s, shutter=case.shutter,
            row_delay_s=case.row_delay_s,
        )
        command[command.index("circular-prograde")] = case.mode
        if case.mode == "accelerated":
            command += ["--observer-worldline-omega", f"{case.omega:.17g}"]
        command += ["--observer-worldline-readback", str(readback)]
        completed = run_logged(
            command,
            stdout_path=case_dir / "renderer.stdout",
            stderr_path=case_dir / "renderer.stderr",
            timeout=args.product_timeout, quiet=args.quiet, commands=commands,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"production case {case.name} failed ({completed.returncode}); "
                f"see {case_dir / 'renderer.stdout'} and {case_dir / 'renderer.stderr'}"
            )
        if not readback.is_file():
            raise FileNotFoundError(f"production readback missing: {readback}")
        report = json.loads(readback.read_text(encoding="utf-8"))
        if report.get("schema") != "observerWorldlineMetalReadbackV1" or report.get("status") != "PASS":
            raise RuntimeError(f"production case {case.name} returned invalid readback")
        binary_after = assert_frozen_artifact(frozen_binary, binary, f"{case.name} binary after")
        metallib_after = assert_frozen_artifact(frozen_metallib, metallib, f"{case.name} metallib after")
        case_reports.append({
            "name": case.name,
            "metric": case.metric,
            "spin": case.spin,
            "mode": case.mode,
            "transport": case.transport,
            "coordinateOmegaMInverse": case.omega,
            "command": command,
            "returnCode": completed.returncode,
            "readback": str(readback),
            "readbackSha256": sha256(readback),
            "eventCount": len(report["events"]),
            "scheduleSha256": report["scheduleSHA256"],
            "transportProductionSteps": report["transportProductionSteps"],
            "transportValidationSteps": report["transportValidationSteps"],
            "transportStepHalvingMaxLocalTetradError": report["transportStepHalvingMaxLocalTetradError"],
            "binaryBefore": binary_before,
            "binaryAfter": binary_after,
            "metallibBefore": metallib_before,
            "metallibAfter": metallib_after,
        })
    abi_after = run_logged(
        [binary, "--validate-packed-abi"],
        stdout_path=production_dir / "packed_abi_after.stdout",
        stderr_path=production_dir / "packed_abi_after.stderr",
        timeout=args.product_timeout, quiet=args.quiet, commands=commands,
    )
    if abi_after.returncode != 0 or "validation passed" not in abi_after.stdout:
        raise RuntimeError("production packed-ABI postflight failed")
    final_binary = assert_frozen_artifact(frozen_binary, binary, "production corpus binary postflight")
    final_metallib = assert_frozen_artifact(frozen_metallib, metallib, "production corpus metallib postflight")
    manifest = {
        "schema": "gargantua.motion4d-production-readbacks.v1",
        "binary": frozen_binary,
        "metallib": frozen_metallib,
        "predeclaredBinarySha256": args.expected_binary_sha256,
        "predeclaredMetallibSha256": args.expected_metallib_sha256,
        "packedAbiBefore": {
            "returnCode": abi_before.returncode,
            "stdoutSha256": sha256(production_dir / "packed_abi_before.stdout"),
        },
        "packedAbiAfter": {
            "returnCode": abi_after.returncode,
            "stdoutSha256": sha256(production_dir / "packed_abi_after.stdout"),
        },
        "cases": case_reports,
        "finalBinary": final_binary,
        "finalMetallib": final_metallib,
        "hashAndFileIdentityStable": True,
    }
    write_json(production_dir / "production_readback_manifest.json", manifest)
    return manifest


def wrapped_abs(left: float, right: float) -> float:
    return abs(math.atan2(math.sin(left - right), math.cos(left - right)))


def vector(row: dict[str, str], prefix: str) -> list[float]:
    return [float(row[f"{prefix}{mu}"]) for mu in range(4)]


def run_harness(
    args: argparse.Namespace,
    binary: Path,
    out_dir: Path,
    case_name: str,
    mode: str,
    spin: float,
    omega: float,
    step: float,
    times: list[float],
    commands: list[list[str]],
    mutation: float = 0.0,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    command = [
        binary, mode, f"{spin:.17g}", "24", f"{omega:.17g}", f"{step:.17g}",
        ",".join(f"{tau:.17g}" for tau in times), f"{mutation:.17g}",
    ]
    label = f"{case_name}_h{step:.8g}_mutation{mutation:.8g}".replace(".", "p").replace("-", "m")
    raw_dir = out_dir / "external_runs"
    completed = run_logged(
        command,
        stdout_path=raw_dir / f"{label}.tsv",
        stderr_path=raw_dir / f"{label}.stderr",
        timeout=args.native_timeout, quiet=args.quiet, commands=commands,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"Motion4D adapter failed ({completed.returncode}): {completed.stderr[-3000:]}")
    rows = list(csv.DictReader(completed.stdout.splitlines(), delimiter="\t"))
    if len(rows) != len(times):
        raise RuntimeError(f"{case_name}: expected {len(times)} external rows, got {len(rows)}")
    stdout_path = raw_dir / f"{label}.tsv"
    stderr_path = raw_dir / f"{label}.stderr"
    return rows, {
        "command": [str(item) for item in command],
        "returnCode": completed.returncode,
        "stdout": str(stdout_path),
        "stdoutSha256": sha256(stdout_path),
        "stderr": str(stderr_path),
        "stderrSha256": sha256(stderr_path),
    }


def compare_case(
    args: argparse.Namespace,
    harness_binary: Path,
    out_dir: Path,
    case: ProductionCase,
    production_case: dict[str, Any],
    commands: list[list[str]],
) -> dict[str, Any]:
    readback = Path(production_case["readback"])
    production = json.loads(readback.read_text(encoding="utf-8"))
    events = production.get("events")
    if production.get("schema") != "observerWorldlineMetalReadbackV1" or not isinstance(events, list) or not events:
        raise RuntimeError(f"{readback}: unsupported or empty production readback")
    times = [float(event["timing"][0]) for event in events]
    sorted_times = sorted(set(times))
    levels: list[list[dict[str, str]]] = []
    run_manifests: list[dict[str, Any]] = []
    for step in TRANSPORT_STEPS_M:
        sorted_rows, run_manifest = run_harness(
            args, harness_binary, out_dir, case.name, case.transport,
            case.spin, case.omega, step, sorted_times, commands,
        )
        by_time = {float(row["properTimeM"]): row for row in sorted_rows}
        levels.append([by_time[tau] for tau in times])
        run_manifests.append(run_manifest)

    finest = levels[-1]
    maxima = {
        "eventAbs": 0.0,
        "eventPhiWrappedAbsRad": 0.0,
        "fourVelocityAbs": 0.0,
        "covariantAccelerationAbs": 0.0,
        "attitudeAbs": 0.0,
        "externalMediumFineComponentAbs": 0.0,
        "externalFinestGramAbs": 0.0,
    }
    rows: list[dict[str, Any]] = []
    for index, (event, external) in enumerate(zip(events, finest)):
        external_x = vector(external, "x")
        external_u = vector(external, "u")
        external_a = vector(external, "a")
        external_axes = [vector(external, prefix) for prefix in ("right", "up", "back")]
        event_abs = max(abs(float(event["eventBL"][mu]) - external_x[mu]) for mu in range(3))
        phi_abs = wrapped_abs(float(event["eventBL"][3]), external_x[3])
        velocity_abs = max(abs(float(event["velocityBL"][mu]) - external_u[mu]) for mu in range(4))
        acceleration_abs = max(abs(float(event["accelerationBL"][mu]) - external_a[mu]) for mu in range(4))
        attitude_abs = max(
            abs(float(event[key][mu]) - external_axes[axis][mu])
            for axis, key in enumerate(("rightBL", "upBL", "backBL")) for mu in range(4)
        )
        refinement = max(
            abs(float(levels[-2][index][f"{prefix}{mu}"]) - float(levels[-1][index][f"{prefix}{mu}"]))
            for prefix in ("x", "u", "right", "up", "back") for mu in range(4)
        )
        gram = abs(float(external["gramMaxAbs"]))
        maxima["eventAbs"] = max(maxima["eventAbs"], event_abs)
        maxima["eventPhiWrappedAbsRad"] = max(maxima["eventPhiWrappedAbsRad"], phi_abs)
        maxima["fourVelocityAbs"] = max(maxima["fourVelocityAbs"], velocity_abs)
        maxima["covariantAccelerationAbs"] = max(maxima["covariantAccelerationAbs"], acceleration_abs)
        maxima["attitudeAbs"] = max(maxima["attitudeAbs"], attitude_abs)
        maxima["externalMediumFineComponentAbs"] = max(
            maxima["externalMediumFineComponentAbs"], refinement,
        )
        maxima["externalFinestGramAbs"] = max(maxima["externalFinestGramAbs"], gram)
        rows.append({
            "eventIndex": index,
            "properTimeM": times[index],
            "eventAbs": event_abs,
            "eventPhiWrappedAbsRad": phi_abs,
            "fourVelocityAbs": velocity_abs,
            "covariantAccelerationAbs": acceleration_abs,
            "attitudeAbs": attitude_abs,
            "externalMediumFineComponentAbs": refinement,
            "externalFinestGramAbs": gram,
        })
    acceleration_gate = (
        "production_covariant_acceleration_matches_motion4d_get_a_tau"
        if case.transport == "fermi-walker"
        else "production_declared_geodesic_acceleration_is_zero"
    )
    gates = {
        "production_event_matches_motion4d": max(maxima["eventAbs"], maxima["eventPhiWrappedAbsRad"])
        <= TOLERANCES["production_event_abs"],
        "production_four_velocity_matches_motion4d": maxima["fourVelocityAbs"]
        <= TOLERANCES["production_velocity_abs"],
        acceleration_gate: maxima["covariantAccelerationAbs"]
        <= TOLERANCES["production_acceleration_abs"],
        "production_attitude_matches_motion4d": maxima["attitudeAbs"]
        <= TOLERANCES["production_attitude_abs"],
        "motion4d_medium_to_fine_refinement": maxima["externalMediumFineComponentAbs"]
        <= TOLERANCES["external_medium_fine_component_abs"],
        "motion4d_finest_tetrad_gram": maxima["externalFinestGramAbs"]
        <= TOLERANCES["external_finest_gram_abs"],
    }
    return {
        "name": case.name,
        "transport": case.transport,
        "spin": case.spin,
        "radiusM": 24.0,
        "coordinateOmegaMInverse": case.omega,
        "accelerationSource": (
            "Motion4D FermiWalker::get_a_tau from its metric connection and supplied x(tau),u(tau)"
            if case.transport == "fermi-walker"
            else "zero by the shared geodesic declaration; not a separate external acceleration observable"
        ),
        "productionReadback": str(readback),
        "productionReadbackSha256": sha256(readback),
        "eventCount": len(events),
        "motion4dMaxStepsM": list(TRANSPORT_STEPS_M),
        "maxima": maxima,
        "gates": gates,
        "passed": all(gates.values()),
        "runs": run_manifests,
        "events": rows,
    }


def de_sitter_check(
    args: argparse.Namespace,
    harness_binary: Path,
    out_dir: Path,
    commands: list[list[str]],
) -> dict[str, Any]:
    radius = 24.0
    omega = radius**-1.5
    u_time = 1.0 / math.sqrt(1.0 - 3.0 / radius)
    proper_period = 2.0 * math.pi / (omega * u_time)
    levels: list[list[dict[str, str]]] = []
    runs: list[dict[str, Any]] = []
    for step in DE_SITTER_STEPS_M:
        rows, run_manifest = run_harness(
            args, harness_binary, out_dir, "schwarz_complete_orbit_desitter",
            "parallel", 0.0, omega, step, [0.0, proper_period], commands,
        )
        levels.append(rows)
        runs.append(run_manifest)
    angles = [
        math.atan2(float(rows[-1]["backDotLockedRight"]), float(rows[-1]["backDotLockedBack"]))
        for rows in levels
    ]
    expected = 2.0 * math.pi * (1.0 - math.sqrt(1.0 - 3.0 / radius))
    errors = [wrapped_abs(angle, expected) for angle in angles]
    coarse_medium = wrapped_abs(angles[-3], angles[-2])
    medium_fine = wrapped_abs(angles[-2], angles[-1])
    gates = {
        "motion4d_matches_analytic_schwarzschild_de_sitter": errors[-1]
        <= TOLERANCES["schwarzschild_de_sitter_angle_abs_rad"],
        "complete_orbit_angle_refines_or_roundoff_plateaus": medium_fine
        <= max(coarse_medium, 1.0e-11),
        "complete_orbit_gram": float(levels[-1][-1]["gramMaxAbs"])
        <= TOLERANCES["external_finest_gram_abs"],
    }
    return {
        "case": "Schwarzschild circular prograde r=24M complete proper orbit",
        "properPeriodM": proper_period,
        "formula": "2*pi*(1-sqrt(1-3M/r))",
        "expectedAngleRad": expected,
        "maxStepsM": list(DE_SITTER_STEPS_M),
        "measuredAnglesRad": angles,
        "wrappedErrorsRad": errors,
        "coarseMediumAngleDeltaRad": coarse_medium,
        "mediumFineAngleDeltaRad": medium_fine,
        "runs": runs,
        "gates": gates,
        "passed": all(gates.values()),
    }


def negative_controls(
    args: argparse.Namespace,
    harness_binary: Path,
    out_dir: Path,
    baseline: ProductionCase,
    production_case: dict[str, Any],
    commands: list[list[str]],
) -> dict[str, Any]:
    production = json.loads(Path(production_case["readback"]).read_text(encoding="utf-8"))
    events = production["events"]
    times = [float(event["timing"][0]) for event in events]
    sorted_times = sorted(set(times))
    sorted_mutated, run_manifest = run_harness(
        args, harness_binary, out_dir, "negative_initial_yaw", baseline.transport,
        baseline.spin, baseline.omega, TRANSPORT_STEPS_M[-1], sorted_times,
        commands, mutation=0.05,
    )
    by_time = {float(row["properTimeM"]): row for row in sorted_mutated}
    mutated = [by_time[tau] for tau in times]
    attitude_abs = max(
        abs(float(event[key][mu]) - float(mutated[index][f"{axis}{mu}"]))
        for index, event in enumerate(events)
        for key, axis in (("rightBL", "right"), ("upBL", "up"), ("backBL", "back"))
        for mu in range(4)
    )
    invalid_command = [harness_binary, "fermi-walker", "0", "24", "1", "0.01", "0.1", "0"]
    invalid = run_logged(
        invalid_command,
        stdout_path=out_dir / "external_runs" / "negative_nontimelike.stdout",
        stderr_path=out_dir / "external_runs" / "negative_nontimelike.stderr",
        timeout=args.native_timeout, quiet=args.quiet, commands=commands,
    )
    gates = {
        "initial_attitude_mutation_is_detected": attitude_abs
        >= TOLERANCES["negative_control_minimum_attitude_abs"],
        "nontimelike_worldline_fails_closed": invalid.returncode != 0
        and "not timelike" in invalid.stderr,
    }
    return {
        "initialYawMutationRad": 0.05,
        "mutatedMaximumProductionAttitudeAbs": attitude_abs,
        "mutatedRun": run_manifest,
        "nontimelikeCommand": [str(item) for item in invalid_command],
        "nontimelikeReturnCode": invalid.returncode,
        "nontimelikeStderrSha256": sha256(out_dir / "external_runs" / "negative_nontimelike.stderr"),
        "gates": gates,
        "passed": all(gates.values()),
    }


def hidden_reorthonormalization_audit(paths: ExternalPaths) -> dict[str, Any]:
    harness_text = HARNESS_SOURCE.read_text(encoding="utf-8")
    geodesic_text = (paths.source / "src/motion/m4dGeodesicRK4.cpp").read_text(encoding="utf-8")
    fermi_text = (paths.source / "src/motion/m4dFermiWalker.cpp").read_text(encoding="utf-8")
    next_parallel = geodesic_text.split("bool GeodesicRK4::nextStepPar", 1)[1].split(
        "bool GeodesicRK4::nextStepSachsJacobi", 1
    )[0]
    next_fw = fermi_text.split("enum_break_condition FermiWalker::nextStepWL", 1)[1].split(
        "bool FermiWalker::calcDerivs", 1
    )[0]
    audit = {
        "harnessCallsGramSchmidtOrth": "gramSchmidtOrth(" in harness_text,
        "nextStepParCallsGramSchmidtOrth": "gramSchmidtOrth(" in next_parallel,
        "nextStepWLCallsGramSchmidtOrth": "gramSchmidtOrth(" in next_fw,
    }
    audit["passed"] = not any(audit.values())
    return audit


def write_summary(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# OBS-1 Motion4D transported-worldline benchmark",
        "",
        f"Status: **{report['status']} / FAIL-PROMOTION**",
        "",
        "Pinned Motion4D's public geodesic/parallel and Fermi--Walker entry points were executed directly. No project worldline oracle or Gyoto implementation was imported.",
        "",
        "| case | events | x | u | a | attitude | Gram | pass |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for case in report["cases"]:
        maxima = case["maxima"]
        lines.append(
            f"| {case['name']} | {case['eventCount']} | "
            f"{max(maxima['eventAbs'], maxima['eventPhiWrappedAbsRad']):.3e} | "
            f"{maxima['fourVelocityAbs']:.3e} | {maxima['covariantAccelerationAbs']:.3e} | "
            f"{maxima['attitudeAbs']:.3e} | {maxima['externalFinestGramAbs']:.3e} | "
            f"{'PASS' if case['passed'] else 'FAIL'} |"
        )
    de_sitter = report["completeOrbitAnalyticCheck"]
    lines += [
        "",
        f"Complete-orbit Schwarzschild de-Sitter angle error: {de_sitter['wrappedErrorsRad'][-1]:.3e} rad.",
        "",
        "The initial-yaw mutation was detected and a non-timelike circular request failed closed.",
        "",
        "This is external transported-worldline family 2/2 only when PASS-SCOPED; broad OBS-1 promotion remains false.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def evidence_ledger(out_dir: Path) -> tuple[Path, str]:
    ledger = out_dir / "checksums.sha256"
    excluded = {ledger.resolve()}
    files = sorted(
        path for path in out_dir.rglob("*")
        if path.is_file() and path.resolve() not in excluded
        and path.suffix not in (".png", ".pyc")
    )
    lines = [f"{sha256(path)}  {path}" for path in files]
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ledger, sha256(ledger)


def main() -> int:
    args = parse_args()
    if args.static_manifest:
        manifest = static_manifest()
        payload = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        if args.manifest_out is not None:
            args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
            args.manifest_out.write_text(payload, encoding="utf-8")
        else:
            print(payload, end="")
        return 0
    if platform.system() != "Darwin":
        raise RuntimeError("full Motion4D production benchmark currently supports macOS only")
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    work_dir = ensure_private_tmp(args.work_dir, "--work-dir")
    out_dir = ensure_private_tmp(args.out_dir, "--out-dir")
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = make_paths(work_dir)
    if args.rebuild_external:
        remove_generated_external(paths)
    commands: list[list[str]] = []

    source_manifest = ensure_motion4d_source(
        paths, offline=args.offline, quiet=args.quiet, commands=commands,
    )
    cmake = ensure_cmake(args, paths, commands)
    gsl_manifest = ensure_gsl(args, paths, commands)
    motion4d_manifest = build_motion4d(args, paths, cmake, gsl_manifest, commands)
    native_smoke = run_native_smoke(args, paths, motion4d_manifest, out_dir, commands)
    if not native_smoke["passed"]:
        raise RuntimeError("Motion4D native smoke gates failed")
    harness_manifest = compile_harness(args, paths, motion4d_manifest, gsl_manifest, commands)
    external_build = {
        "schema": "gargantua.motion4d-external-build.v1",
        "source": source_manifest,
        "cmake": {
            "path": str(cmake),
            "version": command_output([cmake, "--version"]).splitlines()[0],
            "sha256": sha256(cmake),
            "referenceSha256": REFERENCE_CMAKE_BINARY_SHA256,
            "referenceMatch": sha256(cmake) == REFERENCE_CMAKE_BINARY_SHA256,
        },
        "gsl": gsl_manifest,
        "motion4d": motion4d_manifest,
        "nativeSmoke": native_smoke,
        "harness": harness_manifest,
        "toolchain": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "archFlag": args.arch,
            "clang": command_output([args.clang, "--version"]),
            "clangxx": command_output([args.clangxx, "--version"]),
            "sdk": command_output(["xcrun", "--show-sdk-path"]),
        },
        "commands": commands,
    }
    write_json(out_dir / "motion4d_external_build_manifest.json", external_build)
    if args.prepare_only:
        result = {
            "status": "PASS-PREPARE",
            "manifest": str(out_dir / "motion4d_external_build_manifest.json"),
            "manifestSha256": sha256(out_dir / "motion4d_external_build_manifest.json"),
            "harness": harness_manifest["binary"],
            "harnessSha256": harness_manifest["binarySha256"],
            "fullRunRequired": True,
        }
        print(json.dumps(result, indent=2))
        return 0

    production_manifest = generate_production_readbacks(args, out_dir, commands)
    by_name = {case["name"]: case for case in production_manifest["cases"]}
    cases = [
        compare_case(args, paths.harness_binary, out_dir, case, by_name[case.name], commands)
        for case in production_cases()
    ]
    de_sitter = de_sitter_check(args, paths.harness_binary, out_dir, commands)
    negatives = negative_controls(
        args, paths.harness_binary, out_dir, production_cases()[0],
        by_name[production_cases()[0].name], commands,
    )
    reorth = hidden_reorthonormalization_audit(paths)
    final_harness = file_snapshot(paths.harness_binary)
    if final_harness["sha256"] != harness_manifest["binarySha256"]:
        raise RuntimeError("Motion4D adapter binary changed during comparison")
    scoped_pass = (
        native_smoke["passed"]
        and all(case["passed"] for case in cases)
        and de_sitter["passed"]
        and negatives["passed"]
        and reorth["passed"]
        and production_manifest["hashAndFileIdentityStable"]
    )
    report = {
        "schema": "gargantua.observer-worldline-motion4d-benchmark.v1",
        "status": "PASS-SCOPED" if scoped_pass else "FAIL-RUN",
        "passed": scoped_pass,
        "project": {
            "benchmarkScript": str(Path(__file__).resolve()),
            "benchmarkScriptSha256": sha256(Path(__file__).resolve()),
            "harnessSource": str(HARNESS_SOURCE.resolve()),
            "harnessSourceSha256": sha256(HARNESS_SOURCE),
        },
        "staticManifest": static_manifest(),
        "externalBuildManifest": str(out_dir / "motion4d_external_build_manifest.json"),
        "externalBuildManifestSha256": sha256(out_dir / "motion4d_external_build_manifest.json"),
        "production": production_manifest,
        "cases": cases,
        "completeOrbitAnalyticCheck": de_sitter,
        "negativeControls": negatives,
        "independence": {
            "externalProject": "Motion4D",
            "pinnedCommit": MOTION4D_COMMIT,
            "projectReferenceOracleImported": False,
            "gyotoCodeOrDerivationReused": False,
            "transportEquationImplementedInHarness": False,
            "hiddenReorthonormalizationAudit": reorth,
        },
        "promotion": {
            "observerWorldlineExternalFamilyOrdinal": 2 if scoped_pass else None,
            "externalTransportedWorldlineFamilyCount": 2 if scoped_pass else 1,
            "broadOBS1Promotion": False,
            "status": "FAIL-PROMOTION",
            "allowedClaim": (
                "Current production circular Schwarzschild/signed-Kerr parallel transport and "
                "Schwarzschild/Kerr accelerated-circular Fermi-Walker schedules agree with the "
                "pinned Motion4D native transport implementation at identical proper times."
            ) if scoped_pass else "No second external-family claim is allowed.",
            "forbiddenClaim": (
                "arbitrary moving-camera equality, horizon-regular freefall, slow-light, "
                "volume/GRMHD/ray-bundle timing, exact-coplanar transfer, or broad OBS-1 promotion"
            ),
        },
        "knownBlockers": [
            "Motion4D comparison covers circular Boyer-Lindquist worldlines only.",
            "Production horizon-regular freefall is not compared here.",
            "Slow-light, volume/GRMHD, ray-bundle timing, and exact-coplanar transfer remain outside scope.",
            "Upstream Motion4D registers zero CTest tests; its native examples are smoke evidence only.",
        ],
        "commands": commands,
    }
    report_path = out_dir / "observer_worldline_motion4d_benchmark.json"
    write_json(report_path, report)
    summary_path = out_dir / "observer_worldline_motion4d_summary.md"
    write_summary(report, summary_path)
    ledger_path, ledger_sha = evidence_ledger(out_dir)
    result = {
        "status": report["status"],
        "report": str(report_path),
        "reportSha256": sha256(report_path),
        "summary": str(summary_path),
        "summarySha256": sha256(summary_path),
        "checksums": str(ledger_path),
        "checksumsSha256": ledger_sha,
    }
    print(json.dumps(result, indent=2))
    return 0 if scoped_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
