#!/usr/bin/env python3
"""Compare OBS-REF-1 observer events and screen rays with pinned Gyoto.

This is a scoped external-code benchmark.  It compiles a small C++ harness
against an already configured/built, pristine checkout of Gyoto and invokes
Gyoto's public ``Metric::KerrBL`` methods directly:

* ``gmunu``
* ``zamoVelocity`` and ``circularVelocity``
* ``observerTetrad``
* ``ScalarProd``
* ``setParticleProperties`` / ``Worldline::getCst``

The comparator maps Gyoto's screen-axis convention to the OBS-REF-1 camera
convention explicitly.  It does not copy Gyoto equations into Python and does
not call this result a production-Metal or integrated-geodesic comparison.

The default paths describe the temporary native library-only build prepared by
OBS-EXT-0.  The script deliberately does not install system packages.  If the
build is absent, it exits with the exact expected artifacts instead of
silently substituting internal formulas.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_SCRIPT = ROOT / "scripts" / "validate_observer_scalar_reference.py"
GYOTO_URL = "https://github.com/gyoto/Gyoto.git"
GYOTO_COMMIT = "cedb8e5e77f2ae7e39cdec131e49ce9a71897f99"
MATRIX_GYOTO_SOURCE_ARCHIVE_SHA256 = "5e099dc96d58dec5960abbf653f1415adac86098bc327c027be445ac9581e543"
DEFAULT_OUT = Path("/private/tmp/bh_observer_gyoto")
DEFAULT_GYOTO_ROOT = Path("/private/tmp/gyoto-cedb8e5e77f2")
DEFAULT_GYOTO_BUILD = Path("/private/tmp/gyoto-build-reference")
DEFAULT_GYOTO_PREFIX = Path("/private/tmp/gyoto-install-reference")
DEFAULT_XERCES_PREFIX = Path("/private/tmp/xerces-install-gyoto")
DEFAULT_EIGEN_ROOT = Path("/private/tmp/eigen-3.4.0-gyoto")
DEFAULT_BOOST_ROOT = Path("/private/tmp/boost_1_85_0")

SPINS = (-0.99, -0.9, 0.0, 0.9, 0.99)
FRAME_RADII = (2.5, 4.0, 10.0, 30.0)
FRAME_THETAS = (1.0e-5, 0.3, 0.5 * math.pi, math.pi - 0.3, math.pi - 1.0e-5)
ORBIT_RADII = (6.5, 10.0, 30.0)
RAY_DIRECTIONS = (
    (0.0, 0.0, -1.0),
    (0.2, -0.1, -1.0),
    (-0.7, 0.4, -1.3),
)

TOLERANCES = {
    "metric_scaled_abs": 2.0e-13,
    "four_velocity_scaled_abs": 3.0e-13,
    "tetrad_scaled_abs": 5.0e-13,
    "photon_scaled_abs": 8.0e-13,
    "normalization_abs": 2.0e-12,
    "frequency_relative": 2.0e-12,
    "constant_scaled_abs": 3.0e-12,
    "handedness_abs": 2.0e-12,
}

HARNESS_SOURCE = r'''
#include <GyotoKerrBL.h>
#include <GyotoPhoton.h>
#include <GyotoWorldline.h>

#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  std::cout << std::scientific << std::setprecision(17);

  std::string mode;
  double a, r, theta, n1, n2, n3;
  while (std::cin >> mode >> a >> r >> theta >> n1 >> n2 >> n3) {
    Gyoto::Metric::KerrBL metric;
    metric.spin(a);
    double pos[4] = {0.0, r, theta, 0.0};
    double g[4][4];
    metric.gmunu(g, pos);

    double u[4] = {0.0, 0.0, 0.0, 0.0};
    if (mode == "S") {
      if (!(g[0][0] < 0.0)) return 21;
      u[0] = 1.0 / std::sqrt(-g[0][0]);
    } else if (mode == "Z") {
      metric.zamoVelocity(pos, u);
    } else if (mode == "C+") {
      metric.circularVelocity(pos, u, +1.0);
    } else if (mode == "C-") {
      metric.circularVelocity(pos, u, -1.0);
    } else {
      return 22;
    }

    double screen1[4], screen2[4], screen3[4];
    metric.observerTetrad(pos, u, screen1, screen2, screen3);

    // Gyoto KerrBL returns (screen1,screen2,screen3)=
    // (-e_phi,-e_theta,-e_r) for the t/phi observers in this corpus.
    // OBS-REF-1 uses (right,up,back)=(+e_phi,-e_theta,+e_r).
    double right[4], up[4], back[4], k[4], q[4];
    for (int mu = 0; mu < 4; ++mu) {
      right[mu] = -screen1[mu];
      up[mu] = screen2[mu];
      back[mu] = -screen3[mu];
      k[mu] = u[mu] - n1 * right[mu] - n2 * up[mu] - n3 * back[mu];
      q[mu] = -k[mu];
    }

    double kcov[4] = {0.0, 0.0, 0.0, 0.0};
    for (int mu = 0; mu < 4; ++mu)
      for (int nu = 0; nu < 4; ++nu)
        kcov[mu] += g[mu][nu] * k[nu];

    double coord[8];
    for (int mu = 0; mu < 4; ++mu) {
      coord[mu] = pos[mu];
      coord[mu + 4] = k[mu];
    }
    Gyoto::Photon line;
    metric.setParticleProperties(&line, coord);
    double const *cst = line.getCst();
    if (cst == nullptr) return 23;

    std::cout << mode << ' ' << a << ' ' << r << ' ' << theta
              << ' ' << n1 << ' ' << n2 << ' ' << n3;
    for (int mu = 0; mu < 4; ++mu)
      for (int nu = 0; nu < 4; ++nu) std::cout << ' ' << g[mu][nu];
    for (double value : u) std::cout << ' ' << value;
    for (double value : screen1) std::cout << ' ' << value;
    for (double value : screen2) std::cout << ' ' << value;
    for (double value : screen3) std::cout << ' ' << value;
    for (double value : k) std::cout << ' ' << value;
    for (double value : q) std::cout << ' ' << value;
    std::cout << ' ' << metric.ScalarProd(pos, k, k)
              << ' ' << -metric.ScalarProd(pos, k, u)
              << ' ' << -kcov[0]
              << ' ' << kcov[3];
    for (int i = 0; i < 5; ++i) std::cout << ' ' << cst[i];
    std::cout << '\n';
  }
  return 0;
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--gyoto-root", type=Path, default=DEFAULT_GYOTO_ROOT)
    parser.add_argument("--gyoto-build", type=Path, default=DEFAULT_GYOTO_BUILD)
    parser.add_argument("--gyoto-prefix", type=Path, default=DEFAULT_GYOTO_PREFIX)
    parser.add_argument("--xerces-prefix", type=Path, default=DEFAULT_XERCES_PREFIX)
    parser.add_argument("--eigen-root", type=Path, default=DEFAULT_EIGEN_ROOT)
    parser.add_argument("--boost-root", type=Path, default=DEFAULT_BOOST_ROOT)
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def run(
    cmd: Sequence[str],
    *,
    cwd: Path | None = None,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd),
        cwd=str(cwd or ROOT),
        input=input_text,
        text=True,
        capture_output=True,
        check=check,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def load_reference() -> Any:
    spec = importlib.util.spec_from_file_location("observer_scalar_reference", REFERENCE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {REFERENCE_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def normalize3(vector: Sequence[float]) -> tuple[float, float, float]:
    norm = math.sqrt(math.fsum(value * value for value in vector))
    return tuple(value / norm for value in vector)  # type: ignore[return-value]


def corpus_rows() -> list[dict[str, Any]]:
    directions = [normalize3(direction) for direction in RAY_DIRECTIONS]
    rows: list[dict[str, Any]] = []
    for spin in SPINS:
        for radius in FRAME_RADII:
            for theta in FRAME_THETAS:
                for mode in ("S", "Z"):
                    for ray_index, direction in enumerate(directions):
                        rows.append(
                            {
                                "mode": mode,
                                "spin": spin,
                                "r": radius,
                                "theta": theta,
                                "nLOS": direction,
                                "rayIndex": ray_index,
                            }
                        )
        for radius in ORBIT_RADII:
            for mode in ("C+", "C-"):
                for ray_index, direction in enumerate(directions):
                    rows.append(
                        {
                            "mode": mode,
                            "spin": spin,
                            "r": radius,
                            "theta": 0.5 * math.pi,
                            "nLOS": direction,
                            "rayIndex": ray_index,
                        }
                    )
    return rows


def serialize_corpus(rows: Sequence[dict[str, Any]]) -> str:
    lines = []
    for row in rows:
        n = row["nLOS"]
        lines.append(
            f"{row['mode']} {row['spin']:.17g} {row['r']:.17g} {row['theta']:.17g} "
            f"{n[0]:.17g} {n[1]:.17g} {n[2]:.17g}"
        )
    return "\n".join(lines) + "\n"


def find_core_library(build: Path, prefix: Path) -> Path:
    candidates = sorted((prefix / "lib").glob("libgyoto-*.dylib"))
    candidates = [path for path in candidates if "stdplug" not in path.name and not path.is_symlink()]
    if not candidates:
        candidates = sorted((build / "lib" / ".libs").glob("libgyoto-*.dylib"))
        candidates = [path for path in candidates if "stdplug" not in path.name and not path.is_symlink()]
    if not candidates:
        raise RuntimeError(
            "Gyoto core library missing. Expected a configured build containing "
            "libgyoto-*.dylib; OBS-EXT-0 used `make "
            "libgyoto-unreleased-nompi-nounits-nofits.la` in the build/lib directory."
        )
    return candidates[0]


def compile_harness(args: argparse.Namespace, out_dir: Path) -> tuple[Path, list[str], Path, Path]:
    source = out_dir / "gyoto_observer_harness.cpp"
    source.write_text(HARNESS_SOURCE, encoding="utf-8")
    binary = out_dir / "gyoto_observer_harness"
    core = find_core_library(args.gyoto_build, args.gyoto_prefix)
    kerr_object = args.gyoto_build / "lib" / ".libs" / "libgyoto_stdplug_la-KerrBL.o"
    if not kerr_object.exists():
        raise RuntimeError(
            f"Gyoto KerrBL object missing: {kerr_object}. The pristine stdplug source must at least compile KerrBL.C."
        )
    required_headers = [
        args.gyoto_root / "include" / "GyotoKerrBL.h",
        args.gyoto_build / "include" / "GyotoConfig.h",
        args.eigen_root / "Eigen" / "Dense",
        args.boost_root / "boost" / "array.hpp",
        args.xerces_prefix / "include" / "xercesc" / "util" / "PlatformUtils.hpp",
    ]
    missing = [str(path) for path in required_headers if not path.exists()]
    if missing:
        raise RuntimeError("missing Gyoto build dependency artifacts: " + ", ".join(missing))
    command = [
        args.clangxx,
        "-std=c++17",
        "-O2",
        "-DGYOTO_NO_DEPRECATED",
        "-D_THREAD_SAFE",
        "-pthread",
        f"-I{args.gyoto_root / 'include'}",
        f"-I{args.gyoto_build / 'include'}",
        f"-I{args.eigen_root}",
        f"-I{args.boost_root}",
        f"-I{args.xerces_prefix / 'include'}",
        str(source),
        str(kerr_object),
        str(core),
        f"-L{args.xerces_prefix / 'lib'}",
        "-lxerces-c",
        f"-Wl,-rpath,{args.gyoto_prefix / 'lib'}",
        f"-Wl,-rpath,{args.xerces_prefix / 'lib'}",
        "-ldl",
        "-o",
        str(binary),
    ]
    completed = run(command, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            "Gyoto harness compile failed\ncommand: "
            + shlex.join(command)
            + "\nstdout:\n"
            + completed.stdout[-4000:]
            + "\nstderr:\n"
            + completed.stderr[-4000:]
        )
    return binary, command, core, kerr_object


def parse_output(output: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(output.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if len(tokens) != 56:
            raise RuntimeError(f"Gyoto harness line {line_number}: expected 56 tokens, got {len(tokens)}")
        mode = tokens[0]
        values = [float(token) for token in tokens[1:]]
        cursor = 0

        def take(count: int) -> list[float]:
            nonlocal cursor
            result = values[cursor : cursor + count]
            cursor += count
            return result

        spin, radius, theta, n1, n2, n3 = take(6)
        metric = take(16)
        u = take(4)
        screen1 = take(4)
        screen2 = take(4)
        screen3 = take(4)
        k = take(4)
        q = take(4)
        null, frequency, energy, angular_momentum = take(4)
        constants = take(5)
        if cursor != len(values):
            raise RuntimeError("internal parser cursor mismatch")
        rows.append(
            {
                "mode": mode,
                "spin": spin,
                "r": radius,
                "theta": theta,
                "nLOS": [n1, n2, n3],
                "metric": [metric[index : index + 4] for index in range(0, 16, 4)],
                "u": u,
                "screenRaw": [screen1, screen2, screen3],
                "tetradMapped": [u, [-x for x in screen1], screen2, [-x for x in screen3]],
                "k": k,
                "q": q,
                "null": null,
                "frequency": frequency,
                "energy": energy,
                "angularMomentum": angular_momentum,
                "constants": constants,
            }
        )
    return rows


def scaled_max_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    if len(actual) != len(expected):
        raise ValueError("vector length mismatch")
    return max(
        abs(actual[index] - expected[index]) / max(1.0, abs(expected[index]))
        for index in range(len(actual))
    )


def flatten(matrix: Sequence[Sequence[float]]) -> list[float]:
    return [value for row in matrix for value in row]


def reference_for_case(ref: Any, row: dict[str, Any]) -> tuple[Any, Any, Any]:
    spin = row["spin"]
    radius = row["r"]
    theta = row["theta"]
    mode = row["mode"]
    if mode in {"S", "Z"}:
        metric = ref.kerr_bl_metric(spin, radius, theta)
        observer = ref.static_observer(metric) if mode == "S" else ref.zamo_observer(metric)
    else:
        orbit = "prograde" if ((spin >= 0.0 and mode == "C+") or (spin < 0.0 and mode == "C-")) else "retrograde"
        metric, observer = ref.circular_observer(spin, radius, orbit)
        expected_sign = 1.0 if mode == "C+" else -1.0
        if math.copysign(1.0, observer.omega_coordinate) != expected_sign:
            raise RuntimeError("signed circular-orbit convention mapping failed")
    tetrad = ref.camera_tetrad(metric, observer)
    return metric, observer, tetrad


def compare_cases(ref: Any, corpus: Sequence[dict[str, Any]], gyoto: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(corpus) != len(gyoto):
        raise RuntimeError(f"corpus/output row count mismatch: {len(corpus)} != {len(gyoto)}")
    rows: list[dict[str, Any]] = []
    for case_index, (input_row, external) in enumerate(zip(corpus, gyoto)):
        metric, observer, tetrad = reference_for_case(ref, input_row)
        n = input_row["nLOS"]
        k_local = (1.0, -n[0], -n[1], -n[2])
        k_ref = ref.tetrad_to_coordinate(tetrad, k_local)
        q_ref = tuple(-value for value in k_ref)
        k_cov = ref.covariant(metric.g, k_ref)
        energy = -k_cov[0]
        angular_momentum = k_cov[3]
        ptheta = k_cov[2]
        sine = math.sin(metric.theta)
        cosine = math.cos(metric.theta)
        carter_q = ptheta * ptheta + cosine * cosine * (
            angular_momentum * angular_momentum / (sine * sine) - metric.a * metric.a * energy * energy
        )
        orientation = ref.tetrad_orientation(metric.g, external["tetradMapped"])
        errors = {
            "metricScaledAbs": scaled_max_error(flatten(external["metric"]), flatten(metric.g)),
            "uScaledAbs": scaled_max_error(external["u"], observer.u),
            "tetradScaledAbs": scaled_max_error(flatten(external["tetradMapped"]), flatten(tetrad)),
            "kScaledAbs": scaled_max_error(external["k"], k_ref),
            "qScaledAbs": scaled_max_error(external["q"], q_ref),
            "qPlusKMaxAbs": max(abs(external["q"][i] + external["k"][i]) for i in range(4)),
            "nullAbs": abs(external["null"]),
            "frequencyRelative": abs(external["frequency"] - 1.0),
            "energyScaledAbs": abs(external["energy"] - energy) / max(1.0, abs(energy)),
            "angularMomentumScaledAbs": abs(external["angularMomentum"] - angular_momentum) / max(1.0, abs(angular_momentum)),
            "gyotoConstantEnergyScaledAbs": abs(external["constants"][1] - energy) / max(1.0, abs(energy)),
            "gyotoConstantAngularMomentumScaledAbs": abs(external["constants"][2] - angular_momentum) / max(1.0, abs(angular_momentum)),
            "gyotoCarterScaledAbs": abs(external["constants"][3] - carter_q) / max(1.0, abs(carter_q)),
            "gyotoPhotonMassAbs": abs(external["constants"][0]),
            "handednessAbs": abs(orientation - 1.0),
        }
        rows.append(
            {
                "caseIndex": case_index,
                "mode": input_row["mode"],
                "spin": input_row["spin"],
                "rM": input_row["r"],
                "thetaRad": input_row["theta"],
                "rayIndex": input_row["rayIndex"],
                "nLOS": list(n),
                "errors": errors,
                "gyoto": external,
                "reference": {
                    "u": list(observer.u),
                    "tetrad": [list(axis) for axis in tetrad],
                    "k": list(k_ref),
                    "q": list(q_ref),
                    "energy": energy,
                    "angularMomentum": angular_momentum,
                    "carterQ": carter_q,
                },
            }
        )
    return rows


def summarize(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    error_names = list(rows[0]["errors"])
    maxima = {name: max(row["errors"][name] for row in rows) for name in error_names}
    mode_counts: dict[str, int] = {}
    for row in rows:
        mode_counts[row["mode"]] = mode_counts.get(row["mode"], 0) + 1
    return {"caseCount": len(rows), "modeCounts": mode_counts, "maxima": maxima}


def gates(summary: dict[str, Any]) -> list[dict[str, Any]]:
    maxima = summary["maxima"]
    specs = [
        ("metric", maxima["metricScaledAbs"], TOLERANCES["metric_scaled_abs"]),
        ("four_velocity", maxima["uScaledAbs"], TOLERANCES["four_velocity_scaled_abs"]),
        ("mapped_tetrad", maxima["tetradScaledAbs"], TOLERANCES["tetrad_scaled_abs"]),
        ("photon_k", maxima["kScaledAbs"], TOLERANCES["photon_scaled_abs"]),
        ("backward_q", maxima["qScaledAbs"], TOLERANCES["photon_scaled_abs"]),
        ("q_equals_minus_k", maxima["qPlusKMaxAbs"], 0.0),
        ("null", maxima["nullAbs"], TOLERANCES["normalization_abs"]),
        ("frequency", maxima["frequencyRelative"], TOLERANCES["frequency_relative"]),
        ("energy", maxima["energyScaledAbs"], TOLERANCES["constant_scaled_abs"]),
        ("angular_momentum", maxima["angularMomentumScaledAbs"], TOLERANCES["constant_scaled_abs"]),
        ("gyoto_constant_energy", maxima["gyotoConstantEnergyScaledAbs"], TOLERANCES["constant_scaled_abs"]),
        ("gyoto_constant_angular_momentum", maxima["gyotoConstantAngularMomentumScaledAbs"], TOLERANCES["constant_scaled_abs"]),
        ("gyoto_carter_q", maxima["gyotoCarterScaledAbs"], TOLERANCES["constant_scaled_abs"]),
        ("gyoto_photon_mass", maxima["gyotoPhotonMassAbs"], TOLERANCES["normalization_abs"]),
        ("mapped_handedness", maxima["handednessAbs"], TOLERANCES["handedness_abs"]),
    ]
    return [
        {"name": name, "actual": actual, "operation": "<=", "expected": expected, "passed": actual <= expected}
        for name, actual, expected in specs
    ]


def command_output(cmd: Sequence[str], cwd: Path | None = None) -> str:
    completed = run(cmd, cwd=cwd, check=False)
    return (completed.stdout + completed.stderr).strip()


def git_archive_sha(root: Path) -> str:
    completed = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD"],
        cwd=str(root),
        capture_output=True,
        check=True,
    )
    return sha256_bytes(completed.stdout)


def reproducibility_manifest(
    args: argparse.Namespace,
    binary: Path,
    compile_command: Sequence[str],
    core: Path,
    kerr_object: Path,
    corpus_path: Path,
) -> dict[str, Any]:
    commit = run(["git", "rev-parse", "HEAD"], cwd=args.gyoto_root).stdout.strip()
    if commit != GYOTO_COMMIT:
        raise RuntimeError(f"Gyoto commit {commit} != pinned {GYOTO_COMMIT}")
    remote = run(["git", "remote", "get-url", "origin"], cwd=args.gyoto_root).stdout.strip()
    tracked_status = run(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=args.gyoto_root
    ).stdout.strip()
    if tracked_status:
        raise RuntimeError("Gyoto tracked worktree is not pristine:\n" + tracked_status)
    project_head = run(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    project_diff = subprocess.run(["git", "diff", "--binary"], cwd=str(ROOT), capture_output=True, check=True).stdout
    config_command = command_output(["./config.status", "--config"], args.gyoto_build)
    return {
        "project": {
            "root": str(ROOT),
            "head": project_head,
            "dirty": bool(run(["git", "status", "--porcelain"], cwd=ROOT).stdout.strip()),
            "trackedDiffSha256": sha256_bytes(project_diff),
            "benchmarkScript": str(Path(__file__).resolve()),
            "benchmarkScriptSha256": sha256_file(Path(__file__).resolve()),
            "obsRefScriptSha256": sha256_file(REFERENCE_SCRIPT),
        },
        "gyoto": {
            "officialRemote": GYOTO_URL,
            "checkoutRemote": remote,
            "commit": commit,
            "trackedWorktreeClean": True,
            "localUncompressedGitArchiveTarSha256": git_archive_sha(args.gyoto_root),
            "matrixStoredSourceArchiveSha256": MATRIX_GYOTO_SOURCE_ARCHIVE_SHA256,
            "archiveHashConvention": (
                "the local value hashes `git archive --format=tar HEAD`; the matrix value identifies its separately stored source-archive container"
            ),
            "kerrBLSourceSha256": sha256_file(args.gyoto_root / "lib" / "KerrBL.C"),
            "kerrBLHeaderSha256": sha256_file(args.gyoto_root / "include" / "GyotoKerrBL.h"),
            "installGuideSha256": sha256_file(args.gyoto_root / "INSTALL.Gyoto.md"),
            "configureCommand": config_command,
            "buildFeatures": "library-only; Python/MPI/Yorick/UDUNITS/CFITSIO/2F1 disabled; Xerces/Eigen/Boost enabled",
            "coreBuildCommand": "make libgyoto-unreleased-nompi-nounits-nofits.la (from BUILD/lib)",
            "kerrObjectBuildCommand": "make -j4 (from BUILD; official KerrBL object completed before unrelated stdplug failure)",
            "fullBuildCompleted": False,
            "fullBuildBlocker": (
                "Apple Clang/libc++ rejects pinned lib/StochasticThinDisk.C:240: "
                "no member named std::cyl_bessel_j; Gyoto INSTALL.Gyoto.md discourages Clang/LLVM"
            ),
            "cliBuilt": False,
            "cliBlocker": "CFITSIO intentionally absent; Gyoto configure requires both Xerces-C and CFITSIO for the executable",
        },
        "toolchain": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "compiler": command_output([args.clangxx, "--version"]),
            "compilerPath": args.clangxx,
            "coreFile": command_output(["file", str(core)]),
            "coreDependencies": command_output(["otool", "-L", str(core)]),
        },
        "dependencies": {
            "eigen": {
                "officialRemote": "https://gitlab.com/libeigen/eigen.git",
                "tag": "3.4.0",
                "root": str(args.eigen_root),
                "commit": command_output(["git", "rev-parse", "HEAD"], args.eigen_root),
            },
            "boost": {
                "officialArchive": "https://archives.boost.io/release/1.85.0/source/boost_1_85_0.tar.bz2",
                "version": "1.85.0",
                "root": str(args.boost_root),
                "versionHeaderSha256": sha256_file(args.boost_root / "boost" / "version.hpp"),
                "archiveSha256": (
                    sha256_file(Path("/private/tmp/boost_1_85_0.tar.bz2"))
                    if Path("/private/tmp/boost_1_85_0.tar.bz2").exists()
                    else None
                ),
            },
            "xerces": {
                "officialArchive": "https://dlcdn.apache.org/xerces/c/3/sources/xerces-c-3.3.0.tar.gz",
                "version": "3.3.0",
                "prefix": str(args.xerces_prefix),
                "librarySha256": sha256_file(args.xerces_prefix / "lib" / "libxerces-c-3.3.dylib"),
                "archiveSha256": (
                    sha256_file(Path("/private/tmp/xerces-c-3.3.0.tar.gz"))
                    if Path("/private/tmp/xerces-c-3.3.0.tar.gz").exists()
                    else None
                ),
            },
        },
        "harness": {
            "compileCommand": list(compile_command),
            "binary": str(binary),
            "binarySha256": sha256_file(binary),
            "kerrObject": str(kerr_object),
            "kerrObjectSha256": sha256_file(kerr_object),
            "coreLibrary": str(core),
            "coreLibrarySha256": sha256_file(core),
            "corpus": str(corpus_path),
            "corpusSha256": sha256_file(corpus_path),
        },
    }


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    ref = load_reference()
    corpus = corpus_rows()
    corpus_text = serialize_corpus(corpus)
    corpus_path = args.out_dir / "observer_event_corpus.txt"
    corpus_path.write_text(corpus_text, encoding="utf-8")

    binary, compile_command, core, kerr_object = compile_harness(args, args.out_dir)
    completed = run([str(binary)], input_text=corpus_text, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            f"Gyoto harness returned {completed.returncode}\nstdout tail:\n{completed.stdout[-4000:]}"
            f"\nstderr tail:\n{completed.stderr[-4000:]}"
        )
    external_rows = parse_output(completed.stdout)
    compared = compare_cases(ref, corpus, external_rows)
    summary = summarize(compared)
    gate_rows = gates(summary)
    manifest = reproducibility_manifest(args, binary, compile_command, core, kerr_object, corpus_path)

    report = {
        "schema": "gargantua.observer-gyoto-benchmark.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "claimBoundary": {
            "externalGyotoCodeExecuted": True,
            "gyotoPublicKerrBLApi": True,
            "productionSwiftMetalExecuted": False,
            "integratedGeodesicCompared": False,
            "terminalEventCompared": False,
            "gyotoCliOrPythonApi": False,
            "libraryOnlyBuild": True,
            "compilerQualification": "Apple Clang build; Gyoto INSTALL.Gyoto.md says Clang/LLVM is discouraged",
            "allowedClaim": "scoped external agreement for finite Kerr BL event metric, observer velocity, mapped screen tetrad, local null ray, frequency, E/Lz/Q",
            "forbiddenClaim": "Gyoto trajectory/end-point agreement, moving-worldline agreement, or production observer promotion",
        },
        "conventions": {
            "units": "G=c=M=1",
            "signature": "(-,+,+,+)",
            "coordinateOrder": ["t", "r", "theta", "phi"],
            "obsRefAxes": ["right=+e_phi", "up=-e_theta", "back=+e_r"],
            "gyotoRawScreenAxesForCorpus": ["screen1=-e_phi", "screen2=-e_theta", "screen3=-e_r"],
            "mapping": ["right=-screen1", "up=screen2", "back=-screen3"],
            "photon": "future-directed k=(1,-n_LOS) in OBS-REF mapped tetrad",
            "backwardTangent": "q=-k",
        },
        "grid": {
            "spins": list(SPINS),
            "frameRadiiM": list(FRAME_RADII),
            "frameThetaRad": list(FRAME_THETAS),
            "orbitRadiiM": list(ORBIT_RADII),
            "rayDirections": [list(normalize3(direction)) for direction in RAY_DIRECTIONS],
        },
        "tolerances": TOLERANCES,
        "summary": summary,
        "gates": gate_rows,
        "passed": all(row["passed"] for row in gate_rows),
        "manifest": manifest,
        "cases": compared,
    }
    report_path = args.out_dir / "observer_gyoto_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    raw_path = args.out_dir / "gyoto_harness_stdout.txt"
    raw_path.write_text(completed.stdout, encoding="utf-8")

    if not args.quiet:
        status = "PASS" if report["passed"] else "FAIL"
        print(f"[{status}] pinned Gyoto observer benchmark: {report_path}")
        print(f"  Gyoto commit: {GYOTO_COMMIT}")
        print(f"  cases: {summary['caseCount']} {summary['modeCounts']}")
        for gate in gate_rows:
            marker = "PASS" if gate["passed"] else "FAIL"
            print(f"  [{marker}] {gate['name']}: {gate['actual']:.6e} <= {gate['expected']:.6e}")
        print("  scope: external KerrBL event/tetrad/null initial-condition only; no trajectory or production Metal")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
