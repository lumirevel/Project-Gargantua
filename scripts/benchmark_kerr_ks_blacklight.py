#!/usr/bin/env python3
"""Execute pinned Blacklight Cartesian-KS code on the KS-GEO-1 corpus.

This is an actual-code external comparator, not a transcription of Blacklight
formulae into Python.  A pristine, hash-pinned Blacklight archive is built in
its pinned Linux image.  A small C++ harness separately compiles the pristine
Blacklight source units and calls these upstream methods for every supplied
canonical state:

* ``RadialGeodesicCoordinate``;
* ``CovariantGeodesicMetric``;
* ``ContravariantGeodesicMetric``;
* ``ContravariantGeodesicMetricDerivative``; and
* ``GeodesicSubstepWithoutDistance``.

The harness owns only fixed-step Dormand--Prince orchestration and horizon
event bisection.  It does not contain a Kerr metric or Hamiltonian RHS.  This
separation is necessary because pristine Blacklight's top-level camera
integrator does not accept arbitrary canonical nodes and renormalizes spatial
momentum after each accepted step.  That upstream projection is incompatible
with the project's no-null-shell-projection KS-GEO-1 contract.

A passing result is therefore ``PASS-SCOPED`` external metric/RHS/trajectory
evidence while scientific promotion remains ``FAIL-PROMOTION``.  The script
never turns a missing archive, container, compiled symbol, or upstream API
limitation into a synthetic pass.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from types import ModuleType
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
CPU_REFERENCE = ROOT / "scripts" / "validate_kerr_ks_cartesian_reference.py"
DEFAULT_ARCHIVE = Path("/private/tmp/bh_rt_ext_scout/blacklight.tar.gz")
DEFAULT_OUT_DIR = Path("/private/tmp/bh_kerr_ks_blacklight")

BLACKLIGHT_COMMIT = "a7c721529d45a767ae51b9b965ebb93483fd1995"
BLACKLIGHT_ARCHIVE_SHA256 = (
    "d5643533025b97209b83287bd7e4ca04652f0eabea2056f2143f4396f5c7eee0"
)
BLACKLIGHT_EXECUTABLE_SHA256 = (
    "2a8637bfbee075da3540bcd6f4d012502ece761014f259f23895d99d2fd6c0bc"
)
BLACKLIGHT_IMAGE = "blacklight-probe-env:a7c721"
BLACKLIGHT_IMAGE_ID = (
    "sha256:388c574685896bff29791f3801cf134499412097b66be7c68698ec3a88897238"
)

PINNED_SOURCE_HASHES = {
    "Makefile": "0764f051ca95b81372c2e0e90f61fcf3a406c6773545537193c68145955ec79b",
    "input/example_formula.input": (
        "8449f567e7efd67004f1b358550d93c15067f39d1feab7be2ee20b73c13807c9"
    ),
    "src/blacklight.cpp": (
        "dd7b97fa6452ac430f52fe0aa46381390ea966061cf1693e0b973a13d139f4ff"
    ),
    "src/geodesic_integrator/geodesic_integrator.hpp": (
        "c8525c44d62bf76ad1c45efb47a76c71548b17faacd661db3d939b1409b1cb9a"
    ),
    "src/geodesic_integrator/geodesic_integrator.cpp": (
        "ecd7c95e5975fcb6b5fb62eff8788264b0033aaf23636c1bff7782bab209c29f"
    ),
    "src/geodesic_integrator/geodesic_geometry.cpp": (
        "789a6ec2c6122019a99c99398ae21026721634eee18db0549a54b487326afb81"
    ),
    "src/geodesic_integrator/geodesics.cpp": (
        "b28e8868efc1fd22784722c72e6bad42f8d4ed9e7d58719f444b6ee39754e49e"
    ),
    "src/input_reader/input_reader.cpp": (
        "32f37e265d85402e7994467235a997d1e7e7c0904d21e1ae0861afe19f639fcd"
    ),
    "src/input_reader/enum_readers.cpp": (
        "32c7b2c49003a1fb708133f4af524c903536430db86f140102937a40e5c3a369"
    ),
}

EXPECTED_PACKAGES = {
    "g++": "4:9.3.0-1ubuntu2",
    "g++-9": "9.4.0-1ubuntu1~20.04.2",
    "gcc": "4:9.3.0-1ubuntu2",
    "gcc-9": "9.4.0-1ubuntu1~20.04.2",
    "libgomp1": "10.5.0-1ubuntu1~20.04",
    "make": "4.2.1-1.2",
}

# Fixed before executing this comparator.  These bounds are deliberately much
# wider than binary64 roundoff but still narrow enough to expose a sign/chart,
# derivative, or integrator mismatch.
THRESHOLDS: dict[str, float] = {
    "radiusScaledAbs": 3.0e-13,
    "metricScaledAbs": 8.0e-13,
    "inverseMetricScaledAbs": 8.0e-13,
    "inverseDerivativeScaledAbs": 4.0e-12,
    "rhsScaledAbs": 4.0e-12,
    "trajectoryCheckpointStateScaledAbs": 2.0e-9,
    "trajectoryCheckpointRadiusScaledAbs": 2.0e-10,
    "trajectoryCheckpointTwoHAbs": 5.0e-10,
    "trajectoryCheckpointPphiScaledAbs": 2.0e-9,
    "horizonRootLambdaAbs": 2.0e-9,
    "horizonRootRadiusAbs": 2.0e-10,
    "horizonBracketWidth": 2.0e-12,
    "horizonRootTwoHAbs": 5.0e-10,
    "horizonRootPtScaledDrift": 5.0e-14,
    "horizonRootPphiScaledDrift": 2.0e-9,
}


HARNESS_SOURCE = r'''// Actual-code adapter for pristine Blacklight a7c7215.
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

#include "src/input_reader/input_reader.hpp"
#include "src/geodesic_integrator/geodesic_integrator.hpp"

using State = std::array<double, 8>;

State rhs(GeodesicIntegrator &g, const State &state) {
  double y[8];
  double k[8];
  for (int i = 0; i < 8; ++i) y[i] = state[static_cast<std::size_t>(i)];
  // This is the actual linked Blacklight Hamiltonian node function.
  g.GeodesicSubstepWithoutDistance(y, k);
  State result{};
  for (int i = 0; i < 8; ++i) result[static_cast<std::size_t>(i)] = k[i];
  return result;
}

State stage(const State &base, double h,
    std::initializer_list<std::pair<double, const State *>> terms) {
  State result = base;
  for (int i = 0; i < 8; ++i) {
    double sum = 0.0;
    for (const auto &term : terms)
      sum += term.first * (*term.second)[static_cast<std::size_t>(i)];
    result[static_cast<std::size_t>(i)] += h * sum;
  }
  return result;
}

State dp5(GeodesicIntegrator &g, const State &y, double h) {
  const State k1 = rhs(g, y);
  const State k2 = rhs(g, stage(y, h, {{1.0/5.0, &k1}}));
  const State k3 = rhs(g, stage(y, h,
      {{3.0/40.0, &k1}, {9.0/40.0, &k2}}));
  const State k4 = rhs(g, stage(y, h,
      {{44.0/45.0, &k1}, {-56.0/15.0, &k2}, {32.0/9.0, &k3}}));
  const State k5 = rhs(g, stage(y, h,
      {{19372.0/6561.0, &k1}, {-25360.0/2187.0, &k2},
       {64448.0/6561.0, &k3}, {-212.0/729.0, &k4}}));
  const State k6 = rhs(g, stage(y, h,
      {{9017.0/3168.0, &k1}, {-355.0/33.0, &k2},
       {46732.0/5247.0, &k3}, {49.0/176.0, &k4},
       {-5103.0/18656.0, &k5}}));
  return stage(y, h,
      {{35.0/384.0, &k1}, {500.0/1113.0, &k3},
       {125.0/192.0, &k4}, {-2187.0/6784.0, &k5},
       {11.0/84.0, &k6}});
}

double radius(GeodesicIntegrator &g, const State &state) {
  return g.RadialGeodesicCoordinate(state[1], state[2], state[3]);
}

double two_h(GeodesicIntegrator &g, const State &state) {
  double inverse[4][4];
  g.ContravariantGeodesicMetric(state[1], state[2], state[3], inverse);
  double result = 0.0;
  for (int mu = 0; mu < 4; ++mu)
    for (int nu = 0; nu < 4; ++nu)
      result += inverse[mu][nu] * state[static_cast<std::size_t>(4 + mu)]
          * state[static_cast<std::size_t>(4 + nu)];
  return result;
}

double p_phi(const State &state) {
  return state[1] * state[6] - state[2] * state[5];
}

void write_state(std::ofstream &output, const State &state) {
  for (double value : state) output << '\t' << value;
}

State read_state(std::ifstream &input) {
  State state{};
  for (double &value : state)
    if (!(input >> value)) throw std::runtime_error("truncated state");
  return state;
}

int main(int argc, char **argv) {
  if (argc != 4) return 2;
  InputReader input_reader(argv[1]);
  input_reader.Read();
  GeodesicIntegrator geodesic(&input_reader);
  geodesic.bh_m = 1.0;
  geodesic.ray_flat = false;

  std::ifstream input(argv[2]);
  std::ofstream output(argv[3]);
  if (!input || !output) return 3;
  output << std::setprecision(17) << std::scientific;

  std::string command;
  while (input >> command) {
    std::string id;
    double spin = 0.0;
    if (!(input >> id >> spin)) throw std::runtime_error("truncated command");
    geodesic.bh_a = spin;

    if (command == "NODE") {
      const State state = read_state(input);
      double covariant[4][4];
      double inverse[4][4];
      double derivative[3][4][4];
      geodesic.CovariantGeodesicMetric(
          state[1], state[2], state[3], covariant);
      geodesic.ContravariantGeodesicMetric(
          state[1], state[2], state[3], inverse);
      geodesic.ContravariantGeodesicMetricDerivative(
          state[1], state[2], state[3], derivative);
      const State k = rhs(geodesic, state);
      output << "NODE\t" << id << '\t' << radius(geodesic, state);
      for (int mu = 0; mu < 4; ++mu)
        for (int nu = 0; nu < 4; ++nu) output << '\t' << covariant[mu][nu];
      for (int mu = 0; mu < 4; ++mu)
        for (int nu = 0; nu < 4; ++nu) output << '\t' << inverse[mu][nu];
      for (int axis = 0; axis < 3; ++axis)
        for (int mu = 0; mu < 4; ++mu)
          for (int nu = 0; nu < 4; ++nu) output << '\t' << derivative[axis][mu][nu];
      write_state(output, k);
      output << '\n';
    } else if (command == "TRAJ") {
      double span = 0.0;
      int steps = 0;
      if (!(input >> span >> steps) || steps <= 0) throw std::runtime_error("bad TRAJ");
      State state = read_state(input);
      const double h = span / static_cast<double>(steps);
      for (int index = 0; index <= steps; ++index) {
        output << "CHECK\t" << id << '\t' << index << '\t'
            << index * h << '\t' << radius(geodesic, state) << '\t'
            << two_h(geodesic, state) << '\t' << p_phi(state);
        write_state(output, state);
        output << '\n';
        if (index < steps) state = dp5(geodesic, state, h);
      }
    } else if (command == "EVENT") {
      double h = 0.0;
      int max_steps = 0;
      if (!(input >> h >> max_steps) || h <= 0.0 || max_steps <= 0)
        throw std::runtime_error("bad EVENT");
      const State initial_state = read_state(input);
      State state = initial_state;
      const double r_plus = 1.0 + std::sqrt(1.0 - spin * spin);
      double lambda = 0.0;
      double f_state = radius(geodesic, state) - r_plus;
      bool found = false;
      double initial_lo = 0.0, initial_hi = 0.0;
      double initial_f_lo = 0.0, initial_f_hi = 0.0;
      State fixed_left{};
      double fixed_lambda = 0.0;
      State right{};
      for (int step_index = 0; step_index < max_steps; ++step_index) {
        const State next = dp5(geodesic, state, h);
        const double f_next = radius(geodesic, next) - r_plus;
        if (f_state > 0.0 && f_next <= 0.0) {
          found = true;
          initial_lo = lambda;
          initial_hi = lambda + h;
          initial_f_lo = f_state;
          initial_f_hi = f_next;
          fixed_left = state;
          fixed_lambda = lambda;
          right = next;
          break;
        }
        state = next;
        f_state = f_next;
        lambda += h;
      }
      if (!found) {
        output << "EVENT\t" << id << "\t0\n";
        continue;
      }

      double lo = initial_lo;
      double hi = initial_hi;
      double f_lo = initial_f_lo;
      double f_hi = initial_f_hi;
      State left = fixed_left;
      for (int iteration = 0; iteration < 80 && hi - lo > 1.0e-12; ++iteration) {
        const double mid = 0.5 * (lo + hi);
        const State middle = dp5(geodesic, fixed_left, mid - fixed_lambda);
        const double f_mid = radius(geodesic, middle) - r_plus;
        if (f_mid > 0.0) {
          lo = mid;
          f_lo = f_mid;
          left = middle;
        } else {
          hi = mid;
          f_hi = f_mid;
          right = middle;
        }
      }
      const double root_lambda = 0.5 * (lo + hi);
      const State root = dp5(geodesic, fixed_left, root_lambda - fixed_lambda);
      const double root_radius = std::abs(radius(geodesic, root) - r_plus);
      output << "EVENT\t" << id << "\t1\t"
          << initial_lo << '\t' << initial_hi << '\t'
          << initial_f_lo << '\t' << initial_f_hi << '\t'
          << lo << '\t' << hi << '\t' << f_lo << '\t' << f_hi << '\t'
          << root_lambda << '\t' << root_radius << '\t'
          << two_h(geodesic, root) << '\t' << p_phi(root);
      write_state(output, root);
      output << '\n';
    } else {
      throw std::runtime_error("unknown command");
    }
  }
  return 0;
}
'''


class BenchmarkBlocked(RuntimeError):
    """Raised when actual pinned Blacklight execution cannot be established."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--image", default=BLACKLIGHT_IMAGE)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run(
    command: Sequence[str],
    *,
    log_path: Path | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if log_path is not None:
        log_path.write_text(
            "COMMAND\n"
            + json.dumps(list(command), indent=2)
            + "\nSTDOUT\n"
            + completed.stdout
            + "\nSTDERR\n"
            + completed.stderr,
            encoding="utf-8",
        )
    if check and completed.returncode != 0:
        raise BenchmarkBlocked(
            f"command failed ({completed.returncode}): {command!r}; "
            f"stdout={completed.stdout[-1000:]!r}; stderr={completed.stderr[-1000:]!r}"
        )
    return completed


def load_cpu_reference() -> ModuleType:
    if not CPU_REFERENCE.is_file():
        raise BenchmarkBlocked(f"missing CPU oracle: {CPU_REFERENCE}")
    spec = importlib.util.spec_from_file_location("bh_ks_cpu_reference", CPU_REFERENCE)
    if spec is None or spec.loader is None:
        raise BenchmarkBlocked("could not load CPU oracle module specification")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    required = (
        "make_fixtures",
        "ks_geometry",
        "hamiltonian_rhs",
        "dp5_step",
        "horizon_event_fixture",
        "two_hamiltonian",
        "p_phi",
    )
    missing = [name for name in required if not hasattr(module, name)]
    if missing:
        raise BenchmarkBlocked(f"CPU oracle API missing: {missing}")
    return module


def safe_extract(archive: Path, destination: Path) -> Path:
    if not archive.is_file():
        raise BenchmarkBlocked(f"pinned Blacklight archive is missing: {archive}")
    observed = sha256(archive)
    if observed != BLACKLIGHT_ARCHIVE_SHA256:
        raise BenchmarkBlocked(
            f"Blacklight archive hash mismatch: {observed} != {BLACKLIGHT_ARCHIVE_SHA256}"
        )
    if destination.exists():
        raise BenchmarkBlocked(
            f"refusing to overwrite existing extraction directory: {destination}"
        )
    destination.mkdir(parents=True)
    expected_prefix = f"blacklight-{BLACKLIGHT_COMMIT}/"
    with tarfile.open(archive, "r:gz") as handle:
        members = handle.getmembers()
        if not members or any(
            member.name != expected_prefix.rstrip("/")
            and not member.name.startswith(expected_prefix)
            for member in members
        ):
            raise BenchmarkBlocked("archive contains a member outside the pinned prefix")
        handle.extractall(destination, filter="data")
    source = destination / f"blacklight-{BLACKLIGHT_COMMIT}"
    if not source.is_dir():
        raise BenchmarkBlocked("pinned source root was not extracted")
    return source


def verify_sources(source: Path) -> dict[str, str]:
    observed: dict[str, str] = {}
    for relative, expected in PINNED_SOURCE_HASHES.items():
        path = source / relative
        if not path.is_file():
            raise BenchmarkBlocked(f"missing pinned source member: {relative}")
        value = sha256(path)
        observed[relative] = value
        if value != expected:
            raise BenchmarkBlocked(
                f"pinned source hash mismatch for {relative}: {value} != {expected}"
            )
    return observed


def inspect_image(image: str) -> dict[str, Any]:
    completed = run(["docker", "image", "inspect", image])
    try:
        payload = json.loads(completed.stdout)[0]
    except (json.JSONDecodeError, IndexError, KeyError) as error:
        raise BenchmarkBlocked(f"invalid docker image inspection: {error}") from error
    if payload.get("Id") != BLACKLIGHT_IMAGE_ID:
        raise BenchmarkBlocked(
            f"Blacklight image ID mismatch: {payload.get('Id')} != {BLACKLIGHT_IMAGE_ID}"
        )
    if payload.get("Architecture") != "arm64" or payload.get("Os") != "linux":
        raise BenchmarkBlocked("pinned image is not linux/arm64")
    return {
        "name": image,
        "id": payload.get("Id"),
        "architecture": payload.get("Architecture"),
        "os": payload.get("Os"),
    }


def package_inventory(image: str, output: Path) -> dict[str, str]:
    names = sorted(EXPECTED_PACKAGES)
    query = "${binary:Package}\t${Version}\\n"
    completed = run(
        ["docker", "run", "--rm", image, "dpkg-query", "-W", f"-f={query}", *names]
    )
    output.write_text(completed.stdout, encoding="utf-8")
    inventory: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) == 2:
            # dpkg includes the architecture qualifier for Multi-Arch
            # packages (for example libgomp1:arm64) but not for native-only
            # compiler metapackages.  The pin is package+version; architecture
            # is independently fixed by the inspected linux/arm64 image.
            inventory[fields[0].split(":", 1)[0]] = fields[1]
    if inventory != EXPECTED_PACKAGES:
        raise BenchmarkBlocked(
            f"pinned package inventory mismatch: {inventory!r} != {EXPECTED_PACKAGES!r}"
        )
    return inventory


def docker_mount(path: Path, target: str, read_only: bool = False) -> list[str]:
    suffix = ":ro" if read_only else ""
    return ["-v", f"{path.resolve()}:{target}{suffix}"]


def build_blacklight(
    source: Path, out_dir: Path, image: str
) -> tuple[Path, Path, list[list[str]]]:
    commands: list[list[str]] = []
    build_command = [
        "docker",
        "run",
        "--rm",
        *docker_mount(source, "/src"),
        image,
        "make",
        "-C",
        "/src",
        "-j2",
    ]
    commands.append(build_command)
    run(build_command, log_path=out_dir / "blacklight_build.log")
    binary = source / "bin" / "blacklight"
    if not binary.is_file():
        raise BenchmarkBlocked("Blacklight build did not produce bin/blacklight")
    binary_hash = sha256(binary)
    if binary_hash != BLACKLIGHT_EXECUTABLE_SHA256:
        raise BenchmarkBlocked(
            f"Blacklight executable hash mismatch: {binary_hash} != "
            f"{BLACKLIGHT_EXECUTABLE_SHA256}"
        )

    harness_source = out_dir / "blacklight_ks_harness.cpp"
    harness_source.write_text(HARNESS_SOURCE, encoding="utf-8")
    sources = sorted(
        path
        for path in (source / "src").rglob("*.cpp")
        if path.relative_to(source).as_posix() != "src/blacklight.cpp"
    )
    if not sources:
        raise BenchmarkBlocked("Blacklight archive contains no linkable source units")
    response = out_dir / "blacklight_sources.rsp"
    response.write_text(
        "\n".join(f"/src/{path.relative_to(source).as_posix()}" for path in sources)
        + "\n",
        encoding="utf-8",
    )
    harness = out_dir / "blacklight_ks_harness"
    compile_command = [
        "docker",
        "run",
        "--rm",
        *docker_mount(source, "/src", read_only=True),
        *docker_mount(out_dir, "/evidence"),
        image,
        "g++",
        "-std=c++17",
        "-fopenmp",
        "-O3",
        "-fno-math-errno",
        "-fno-signed-zeros",
        "-fno-trapping-math",
        "-I/src",
        "/evidence/blacklight_ks_harness.cpp",
        "@/evidence/blacklight_sources.rsp",
        "-o",
        "/evidence/blacklight_ks_harness",
    ]
    commands.append(compile_command)
    run(compile_command, log_path=out_dir / "harness_build.log")
    if not harness.is_file():
        raise BenchmarkBlocked("actual-code harness build produced no executable")
    return binary, harness, commands


def symbol_attestation(
    source: Path, out_dir: Path, image: str, harness: Path
) -> dict[str, Any]:
    command = [
        "docker",
        "run",
        "--rm",
        *docker_mount(source, "/src", read_only=True),
        *docker_mount(out_dir, "/evidence", read_only=True),
        image,
        "nm",
        "-C",
        f"/evidence/{harness.name}",
    ]
    completed = run(command)
    output = out_dir / "harness_symbols.txt"
    output.write_text(completed.stdout, encoding="utf-8")
    required = (
        "GeodesicIntegrator::RadialGeodesicCoordinate",
        "GeodesicIntegrator::CovariantGeodesicMetric",
        "GeodesicIntegrator::ContravariantGeodesicMetric(",
        "GeodesicIntegrator::ContravariantGeodesicMetricDerivative",
        "GeodesicIntegrator::GeodesicSubstepWithoutDistance",
    )
    missing = [symbol for symbol in required if symbol not in completed.stdout]
    if missing:
        raise BenchmarkBlocked(f"linked Blacklight symbol attestation failed: {missing}")

    disassembly_command = [
        "docker",
        "run",
        "--rm",
        *docker_mount(source, "/src", read_only=True),
        *docker_mount(out_dir, "/evidence", read_only=True),
        image,
        "objdump",
        "-d",
        "-C",
        f"/evidence/{harness.name}",
    ]
    disassembly_completed = run(disassembly_command)
    disassembly_output = out_dir / "harness_disassembly.txt"
    disassembly_output.write_text(disassembly_completed.stdout, encoding="utf-8")

    # Merely finding an upstream symbol in a linked executable does not prove
    # that the adapter called it.  Bind direct ARM branch/call sites from the
    # small harness-owned functions to the exact demangled Blacklight targets.
    call_site_requirements = {
        "main": (
            "GeodesicIntegrator::CovariantGeodesicMetric(double, double, double, double (*) [4])",
            "GeodesicIntegrator::ContravariantGeodesicMetric(double, double, double, double (*) [4])",
            "GeodesicIntegrator::ContravariantGeodesicMetricDerivative(double, double, double, double (*) [4][4])",
        ),
        "rhs(GeodesicIntegrator&, std::array<double, 8ul> const&)": (
            "GeodesicIntegrator::GeodesicSubstepWithoutDistance(double*, double*)",
        ),
        "radius(GeodesicIntegrator&, std::array<double, 8ul> const&)": (
            "GeodesicIntegrator::RadialGeodesicCoordinate(double, double, double)",
        ),
        "two_h(GeodesicIntegrator&, std::array<double, 8ul> const&)": (
            "GeodesicIntegrator::ContravariantGeodesicMetric(double, double, double, double (*) [4])",
        ),
    }
    function_header = re.compile(r"^[0-9a-f]+ <(.+)>:$", re.MULTILINE)
    function_blocks: dict[str, str] = {}
    matches = list(function_header.finditer(disassembly_completed.stdout))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(
            disassembly_completed.stdout
        )
        function_blocks[match.group(1)] = disassembly_completed.stdout[start:end]

    call_site_counts: dict[str, int] = {}
    missing_call_sites: list[str] = []
    for caller, targets in call_site_requirements.items():
        block = function_blocks.get(caller)
        if block is None:
            missing_call_sites.append(f"missing caller block: {caller}")
            continue
        branch_lines = [
            line
            for line in block.splitlines()
            if re.search(r"\s(?:bl|b)\s+[0-9a-f]+\s+<", line)
        ]
        for target in targets:
            count = sum(f"<{target}>" in line for line in branch_lines)
            call_site_counts[f"{caller} -> {target}"] = count
            if count <= 0:
                missing_call_sites.append(f"{caller} -> {target}")
    if missing_call_sites:
        raise BenchmarkBlocked(
            f"linked Blacklight call-site attestation failed: {missing_call_sites}"
        )
    return {
        "command": command,
        "requiredSymbols": list(required),
        "missingSymbols": missing,
        "symbolOutputSha256": sha256(output),
        "disassemblyCommand": disassembly_command,
        "disassemblyOutputSha256": sha256(disassembly_output),
        "callSiteRequirements": {
            caller: list(targets)
            for caller, targets in call_site_requirements.items()
        },
        "callSiteCounts": call_site_counts,
        "missingCallSites": missing_call_sites,
    }


def format_float(value: float) -> str:
    return format(float(value), ".17g")


def prepare_inputs(reference: ModuleType, path: Path) -> dict[str, Any]:
    fixtures = reference.make_fixtures()
    lines: list[str] = []
    node_ids: list[str] = []
    trajectory: dict[str, dict[str, Any]] = {}
    event: dict[str, dict[str, Any]] = {}
    for fixture in fixtures:
        node_ids.append(fixture.identifier)
        fields = ["NODE", fixture.identifier, format_float(fixture.spin)]
        fields.extend(format_float(value) for value in fixture.state)
        lines.append("\t".join(fields))
    for spin in reference.SPINS:
        fixture = next(
            item
            for item in fixtures
            if item.spin == spin
            and item.region == "exterior"
            and item.pt_class == "negative"
        )
        identifier = f"trajectory-a{spin:+.3f}"
        trajectory[identifier] = {"spin": spin, "span": 1.6, "steps": 16, "state": fixture.state}
        fields = [identifier, format_float(spin), format_float(1.6), "16"]
        fields.extend(format_float(value) for value in fixture.state)
        lines.append("TRAJ\t" + "\t".join(fields))
    for spin in reference.SPINS:
        identifier = f"horizon-a{spin:+.3f}"
        state = reference.horizon_event_fixture(spin)
        event[identifier] = {"spin": spin, "step": 0.071, "maxSteps": 80, "state": state}
        fields = [identifier, format_float(spin), format_float(0.071), "80"]
        fields.extend(format_float(value) for value in state)
        lines.append("EVENT\t" + "\t".join(fields))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "fixtures": fixtures,
        "nodeIds": node_ids,
        "trajectory": trajectory,
        "event": event,
        "inputSha256": sha256(path),
    }


def execute_harness(
    source: Path,
    out_dir: Path,
    image: str,
    harness: Path,
    fixture_input: Path,
) -> tuple[Path, list[str]]:
    output = out_dir / "blacklight_ks_output.tsv"
    command = [
        "docker",
        "run",
        "--rm",
        *docker_mount(source, "/src", read_only=True),
        *docker_mount(out_dir, "/evidence"),
        image,
        f"/evidence/{harness.name}",
        "/src/input/example_formula.input",
        f"/evidence/{fixture_input.name}",
        f"/evidence/{output.name}",
    ]
    run(command, log_path=out_dir / "harness_run.log")
    if not output.is_file() or output.stat().st_size == 0:
        raise BenchmarkBlocked("actual Blacklight harness emitted no output")
    return output, command


def parse_output(path: Path) -> dict[str, Any]:
    def finite_values(
        tokens: Sequence[str], *, line_number: int, identifier: str, kind: str
    ) -> list[float]:
        values: list[float] = []
        for field_offset, token in enumerate(tokens):
            try:
                value = float(token)
            except ValueError as error:
                raise BenchmarkBlocked(
                    f"invalid numeric token in {kind} {identifier} line "
                    f"{line_number}, numeric field {field_offset}: {token!r}"
                ) from error
            if not math.isfinite(value):
                raise BenchmarkBlocked(
                    f"non-finite numeric token in {kind} {identifier} line "
                    f"{line_number}, numeric field {field_offset}: {token!r}"
                )
            values.append(value)
        return values

    nodes: dict[str, dict[str, Any]] = {}
    checkpoints: dict[str, list[dict[str, Any]]] = {}
    events: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        fields = line.split("\t")
        if len(fields) < 3:
            raise BenchmarkBlocked(f"truncated harness output line {line_number}")
        kind, identifier = fields[0], fields[1]
        if kind == "NODE":
            values = finite_values(
                fields[2:], line_number=line_number, identifier=identifier, kind=kind
            )
            if len(values) != 89:
                raise BenchmarkBlocked(
                    f"NODE {identifier} has {len(values)} values, expected 89"
                )
            if identifier in nodes:
                raise BenchmarkBlocked(f"duplicate NODE output: {identifier}")
            nodes[identifier] = {
                "radius": values[0],
                "metric": values[1:17],
                "inverse": values[17:33],
                "derivative": values[33:81],
                "rhs": values[81:89],
            }
        elif kind == "CHECK":
            values = finite_values(
                fields[2:], line_number=line_number, identifier=identifier, kind=kind
            )
            if len(values) != 13:
                raise BenchmarkBlocked(
                    f"CHECK {identifier} has {len(values)} values, expected 13"
                )
            if not values[0].is_integer():
                raise BenchmarkBlocked(
                    f"CHECK {identifier} has non-integral index {values[0]!r}"
                )
            checkpoints.setdefault(identifier, []).append(
                {
                    "index": int(values[0]),
                    "lambda": values[1],
                    "radius": values[2],
                    "twoH": values[3],
                    "pPhi": values[4],
                    "state": tuple(values[5:13]),
                }
            )
        elif kind == "EVENT":
            if fields[2] not in ("0", "1"):
                raise BenchmarkBlocked(
                    f"EVENT {identifier} has invalid found flag {fields[2]!r}"
                )
            if identifier in events:
                raise BenchmarkBlocked(f"duplicate EVENT output: {identifier}")
            found = fields[2] == "1"
            if not found:
                if len(fields) != 3:
                    raise BenchmarkBlocked(
                        f"EVENT {identifier} not-found row has trailing fields"
                    )
                events[identifier] = {"found": False}
                continue
            values = finite_values(
                fields[3:], line_number=line_number, identifier=identifier, kind=kind
            )
            if len(values) != 20:
                raise BenchmarkBlocked(
                    f"EVENT {identifier} has {len(values)} values, expected 20"
                )
            events[identifier] = {
                "found": True,
                "initialLo": values[0],
                "initialHi": values[1],
                "initialFLo": values[2],
                "initialFHi": values[3],
                "finalLo": values[4],
                "finalHi": values[5],
                "finalFLo": values[6],
                "finalFHi": values[7],
                "rootLambda": values[8],
                "rootRadiusAbs": values[9],
                "rootTwoH": values[10],
                "rootPphi": values[11],
                "rootState": tuple(values[12:20]),
            }
        else:
            raise BenchmarkBlocked(f"unknown harness output kind {kind!r}")
    return {"nodes": nodes, "checkpoints": checkpoints, "events": events}


def verify_nonfinite_output_tamper_rejected(
    output: Path, out_dir: Path
) -> dict[str, Any]:
    """Prove that a non-leading NaN in an otherwise valid TSV fails closed."""

    lines = output.read_text(encoding="utf-8").splitlines()
    selected_line = -1
    selected_field = -1
    original_token = ""
    for line_index, line in enumerate(lines):
        fields = line.split("\t")
        # NODE layout is kind, id, radius, then metric values.  Field 4 is a
        # deliberately non-leading metric component, reproducing the Python
        # max(NaN) blind spot that this control is designed to prevent.
        if fields[0] == "NODE" and len(fields) > 4:
            selected_line = line_index
            selected_field = 4
            original_token = fields[selected_field]
            fields[selected_field] = "nan"
            lines[line_index] = "\t".join(fields)
            break
    if selected_line < 0:
        raise BenchmarkBlocked("could not construct non-finite output negative control")

    mutant = out_dir / "blacklight_ks_output_nonfinite_mutant.tsv"
    mutant.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        parse_output(mutant)
    except BenchmarkBlocked as error:
        rejection = str(error)
        if "non-finite numeric token" not in rejection:
            raise BenchmarkBlocked(
                "non-finite output control was rejected for the wrong reason: "
                f"{rejection}"
            ) from error
        return {
            "artifact": mutant.name,
            "artifactSha256": sha256(mutant),
            "mutatedLineOneBased": selected_line + 1,
            "mutatedFieldZeroBased": selected_field,
            "originalToken": original_token,
            "mutantToken": "nan",
            "rejected": True,
            "rejection": rejection,
        }
    raise BenchmarkBlocked("non-finite output negative control was accepted")


def flatten(matrix: Sequence[Sequence[float]]) -> list[float]:
    return [float(value) for row in matrix for value in row]


def expected_inverse_derivative(geometry: Any) -> list[float]:
    values: list[float] = []
    for axis in range(3):
        dl = (0.0, *geometry.grad_n[axis])
        for mu in range(4):
            for nu in range(4):
                values.append(
                    -(
                        geometry.grad_factor[axis]
                        * geometry.l_con[mu]
                        * geometry.l_con[nu]
                        + geometry.factor * dl[mu] * geometry.l_con[nu]
                        + geometry.factor * geometry.l_con[mu] * dl[nu]
                    )
                )
    return values


def scaled_difference(observed: Sequence[float], expected: Sequence[float]) -> float:
    if len(observed) != len(expected):
        raise BenchmarkBlocked("comparison length mismatch")
    if not all(math.isfinite(float(value)) for value in (*observed, *expected)):
        raise BenchmarkBlocked("comparison contains a non-finite numeric value")
    return max(
        abs(float(observed[index]) - float(expected[index]))
        / (1.0 + abs(float(expected[index])))
        for index in range(len(expected))
    )


def cpu_event(reference: ModuleType, spin: float) -> dict[str, Any]:
    r_plus = 1.0 + math.sqrt(1.0 - spin * spin)
    initial = reference.horizon_event_fixture(spin)
    state = initial
    h = 0.071
    lam = 0.0
    f_state = reference.ks_geometry(state[1], state[2], state[3], spin).r - r_plus
    bracket: tuple[float, Any, float, Any, float, float] | None = None
    for _ in range(80):
        next_state = reference.dp5_step(state, h, spin)
        f_next = reference.ks_geometry(
            next_state[1], next_state[2], next_state[3], spin
        ).r - r_plus
        if f_state > 0.0 and f_next <= 0.0:
            bracket = (lam, state, lam + h, next_state, f_state, f_next)
            break
        state = next_state
        f_state = f_next
        lam += h
    if bracket is None:
        return {"found": False}
    lo, fixed_left, hi, _, f_lo, f_hi = bracket
    fixed_lambda = lo
    initial_bracket = (lo, hi, f_lo, f_hi)
    for _ in range(80):
        if hi - lo <= 1.0e-12:
            break
        mid = 0.5 * (lo + hi)
        middle = reference.dp5_step(fixed_left, mid - fixed_lambda, spin)
        f_mid = reference.ks_geometry(middle[1], middle[2], middle[3], spin).r - r_plus
        if f_mid > 0.0:
            lo, f_lo = mid, f_mid
        else:
            hi, f_hi = mid, f_mid
    root_lambda = 0.5 * (lo + hi)
    root = reference.dp5_step(fixed_left, root_lambda - fixed_lambda, spin)
    return {
        "found": True,
        "initialBracket": initial_bracket,
        "finalLo": lo,
        "finalHi": hi,
        "finalFLo": f_lo,
        "finalFHi": f_hi,
        "rootLambda": root_lambda,
        "rootState": root,
        "rootRadiusAbs": abs(
            reference.ks_geometry(root[1], root[2], root[3], spin).r - r_plus
        ),
    }


def compare_results(
    reference: ModuleType, prepared: dict[str, Any], parsed: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, bool]]:
    node_rows: list[dict[str, Any]] = []
    for fixture in prepared["fixtures"]:
        observed = parsed["nodes"].get(fixture.identifier)
        if observed is None:
            raise BenchmarkBlocked(f"missing NODE output: {fixture.identifier}")
        geometry = reference.ks_geometry(
            fixture.state[1], fixture.state[2], fixture.state[3], fixture.spin
        )
        expected_rhs = reference.hamiltonian_rhs(fixture.state, fixture.spin)
        node_rows.append(
            {
                "id": fixture.identifier,
                "spin": fixture.spin,
                "region": fixture.region,
                "pTClass": fixture.pt_class,
                "radiusScaledAbs": abs(observed["radius"] - geometry.r)
                / (1.0 + abs(geometry.r)),
                "metricScaledAbs": scaled_difference(
                    observed["metric"], flatten(geometry.metric)
                ),
                "inverseMetricScaledAbs": scaled_difference(
                    observed["inverse"], flatten(geometry.inverse)
                ),
                "inverseDerivativeScaledAbs": scaled_difference(
                    observed["derivative"], expected_inverse_derivative(geometry)
                ),
                "rhsScaledAbs": scaled_difference(observed["rhs"], expected_rhs),
            }
        )

    trajectory_rows: list[dict[str, Any]] = []
    for identifier, spec in prepared["trajectory"].items():
        observed_rows = parsed["checkpoints"].get(identifier, [])
        if len(observed_rows) != spec["steps"] + 1:
            raise BenchmarkBlocked(
                f"trajectory {identifier} emitted {len(observed_rows)} checkpoints"
            )
        expected_state = spec["state"]
        h = spec["span"] / spec["steps"]
        for index, observed in enumerate(observed_rows):
            if observed["index"] != index:
                raise BenchmarkBlocked(f"trajectory {identifier} checkpoint order mismatch")
            expected_radius = reference.ks_geometry(
                expected_state[1], expected_state[2], expected_state[3], spec["spin"]
            ).r
            expected_two_h = reference.two_hamiltonian(expected_state, spec["spin"])
            expected_pphi = reference.p_phi(expected_state)
            trajectory_rows.append(
                {
                    "id": identifier,
                    "spin": spec["spin"],
                    "index": index,
                    "lambda": observed["lambda"],
                    "stateScaledAbs": scaled_difference(
                        observed["state"], expected_state
                    ),
                    "radiusScaledAbs": abs(observed["radius"] - expected_radius)
                    / (1.0 + abs(expected_radius)),
                    "twoHAbs": abs(observed["twoH"] - expected_two_h),
                    "pPhiScaledAbs": abs(observed["pPhi"] - expected_pphi)
                    / (1.0 + abs(expected_pphi)),
                }
            )
            if index < spec["steps"]:
                expected_state = reference.dp5_step(expected_state, h, spec["spin"])

    event_rows: list[dict[str, Any]] = []
    for identifier, spec in prepared["event"].items():
        observed = parsed["events"].get(identifier)
        if observed is None:
            raise BenchmarkBlocked(f"missing EVENT output: {identifier}")
        expected = cpu_event(reference, spec["spin"])
        initial_pphi = reference.p_phi(spec["state"])
        event_rows.append(
            {
                "id": identifier,
                "spin": spec["spin"],
                "blacklightFound": observed["found"],
                "cpuFound": expected["found"],
                "initialBracketOppositeSigns": bool(
                    observed.get("found")
                    and observed["initialFLo"] > 0.0
                    and observed["initialFHi"] <= 0.0
                ),
                "finalBracketOppositeSigns": bool(
                    observed.get("found")
                    and observed["finalFLo"] >= 0.0
                    and observed["finalFHi"] <= 0.0
                ),
                "rootLambdaAbs": abs(observed.get("rootLambda", math.inf) - expected.get("rootLambda", -math.inf)),
                "rootRadiusAbs": observed.get("rootRadiusAbs", math.inf),
                "bracketWidth": observed.get("finalHi", math.inf)
                - observed.get("finalLo", -math.inf),
                "rootTwoHAbs": abs(observed.get("rootTwoH", math.inf)),
                "rootPtScaledDrift": abs(
                    observed.get("rootState", (math.inf,) * 8)[4] - spec["state"][4]
                )
                / (1.0 + abs(spec["state"][4])),
                "rootPphiScaledDrift": abs(
                    observed.get("rootPphi", math.inf) - initial_pphi
                )
                / (1.0 + abs(initial_pphi)),
            }
        )

    def max_key(rows: Sequence[dict[str, Any]], key: str) -> float:
        return max(float(row[key]) for row in rows)

    metrics = {
        "nodeCount": len(node_rows),
        "trajectoryCheckpointCount": len(trajectory_rows),
        "horizonEventCount": len(event_rows),
        "maxRadiusScaledAbs": max_key(node_rows, "radiusScaledAbs"),
        "maxMetricScaledAbs": max_key(node_rows, "metricScaledAbs"),
        "maxInverseMetricScaledAbs": max_key(node_rows, "inverseMetricScaledAbs"),
        "maxInverseDerivativeScaledAbs": max_key(
            node_rows, "inverseDerivativeScaledAbs"
        ),
        "maxRhsScaledAbs": max_key(node_rows, "rhsScaledAbs"),
        "maxTrajectoryStateScaledAbs": max_key(trajectory_rows, "stateScaledAbs"),
        "maxTrajectoryRadiusScaledAbs": max_key(trajectory_rows, "radiusScaledAbs"),
        "maxTrajectoryTwoHAbs": max_key(trajectory_rows, "twoHAbs"),
        "maxTrajectoryPphiScaledAbs": max_key(trajectory_rows, "pPhiScaledAbs"),
        "maxHorizonRootLambdaAbs": max_key(event_rows, "rootLambdaAbs"),
        "maxHorizonRootRadiusAbs": max_key(event_rows, "rootRadiusAbs"),
        "maxHorizonBracketWidth": max_key(event_rows, "bracketWidth"),
        "maxHorizonRootTwoHAbs": max_key(event_rows, "rootTwoHAbs"),
        "maxHorizonRootPtScaledDrift": max_key(event_rows, "rootPtScaledDrift"),
        "maxHorizonRootPphiScaledDrift": max_key(
            event_rows, "rootPphiScaledDrift"
        ),
    }
    checks = {
        "allNodeFixturesExecuted": metrics["nodeCount"] == 62,
        "allTrajectoryCheckpointsExecuted": metrics["trajectoryCheckpointCount"] == 119,
        "allSignedSpinHorizonEventsExecuted": metrics["horizonEventCount"] == 7,
        "radiusAgreement": metrics["maxRadiusScaledAbs"]
        <= THRESHOLDS["radiusScaledAbs"],
        "metricAgreement": metrics["maxMetricScaledAbs"]
        <= THRESHOLDS["metricScaledAbs"],
        "inverseMetricAgreement": metrics["maxInverseMetricScaledAbs"]
        <= THRESHOLDS["inverseMetricScaledAbs"],
        "inverseDerivativeAgreement": metrics["maxInverseDerivativeScaledAbs"]
        <= THRESHOLDS["inverseDerivativeScaledAbs"],
        "rhsAgreement": metrics["maxRhsScaledAbs"] <= THRESHOLDS["rhsScaledAbs"],
        "trajectoryStateAgreement": metrics["maxTrajectoryStateScaledAbs"]
        <= THRESHOLDS["trajectoryCheckpointStateScaledAbs"],
        "trajectoryRadiusAgreement": metrics["maxTrajectoryRadiusScaledAbs"]
        <= THRESHOLDS["trajectoryCheckpointRadiusScaledAbs"],
        "trajectoryHamiltonianAgreement": metrics["maxTrajectoryTwoHAbs"]
        <= THRESHOLDS["trajectoryCheckpointTwoHAbs"],
        "trajectoryKillingPphiAgreement": metrics["maxTrajectoryPphiScaledAbs"]
        <= THRESHOLDS["trajectoryCheckpointPphiScaledAbs"],
        "allHorizonEventsFound": all(
            row["blacklightFound"] and row["cpuFound"] for row in event_rows
        ),
        "allHorizonInitialBracketsValid": all(
            row["initialBracketOppositeSigns"] for row in event_rows
        ),
        "allHorizonFinalBracketsValid": all(
            row["finalBracketOppositeSigns"] for row in event_rows
        ),
        "horizonRootLambdaAgreement": metrics["maxHorizonRootLambdaAbs"]
        <= THRESHOLDS["horizonRootLambdaAbs"],
        "horizonRootRadiusAgreement": metrics["maxHorizonRootRadiusAbs"]
        <= THRESHOLDS["horizonRootRadiusAbs"],
        "horizonBracketWidthAgreement": metrics["maxHorizonBracketWidth"]
        <= THRESHOLDS["horizonBracketWidth"],
        "horizonHamiltonianWithinThreshold": metrics["maxHorizonRootTwoHAbs"]
        <= THRESHOLDS["horizonRootTwoHAbs"],
        "horizonKillingPtConserved": metrics["maxHorizonRootPtScaledDrift"]
        <= THRESHOLDS["horizonRootPtScaledDrift"],
        "horizonKillingPphiConserved": metrics["maxHorizonRootPphiScaledDrift"]
        <= THRESHOLDS["horizonRootPphiScaledDrift"],
    }
    details = {"nodes": node_rows, "trajectoryCheckpoints": trajectory_rows, "events": event_rows}
    return {"metrics": metrics, "details": details}, checks


def write_failure_report(out_dir: Path, error: Exception) -> Path:
    report = {
        "schema": "bh-kerr-ks-blacklight-v1",
        "status": "BLOCKED",
        "passed": False,
        "scientificPromotion": "FAIL-PROMOTION",
        "blocker": str(error),
        "actualBlacklightCodeExecuted": False,
        "fakeSelfReferenceAllowed": False,
        "minimumRequiredApi": {
            "node": (
                "A callable accepting (M,a,T,x,y,z,p_T,p_x,p_y,p_z) and "
                "returning r, g_mu_nu, g^mu_nu, partial_i g^mu_nu, and canonical RHS."
            ),
            "trajectory": (
                "An arbitrary-canonical-state trajectory entry point that can disable "
                "post-step momentum renormalization and emit affine checkpoints plus "
                "a bracketed r-r_+ horizon event."
            ),
            "minimalUpstreamPatch": (
                "Add a public GeodesicIntegrator test constructor taking M,a,ray_flat, "
                "plus a no-renormalization IntegrateCanonicalNode/Step API.  Preserve "
                "the existing camera path unchanged."
            ),
        },
    }
    path = out_dir / "kerr_ks_blacklight_report.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def main() -> int:
    args = parse_args()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "kerr_ks_blacklight_report.json"
    try:
        image = inspect_image(args.image)
        inventory_path = out_dir / "container_packages.txt"
        inventory = package_inventory(args.image, inventory_path)
        source = safe_extract(args.archive, out_dir / "source")
        source_hashes_before = verify_sources(source)
        binary, harness, build_commands = build_blacklight(source, out_dir, args.image)
        source_hashes_after = verify_sources(source)
        if source_hashes_before != source_hashes_after:
            raise BenchmarkBlocked("pinned source changed during build")
        symbols = symbol_attestation(source, out_dir, args.image, harness)
        reference = load_cpu_reference()
        fixture_input = out_dir / "blacklight_ks_inputs.tsv"
        prepared = prepare_inputs(reference, fixture_input)
        output, run_command = execute_harness(
            source, out_dir, args.image, harness, fixture_input
        )
        parsed = parse_output(output)
        nonfinite_control = verify_nonfinite_output_tamper_rejected(output, out_dir)
        comparison, checks = compare_results(reference, prepared, parsed)
        checks = {
            "archiveHashPinned": sha256(args.archive) == BLACKLIGHT_ARCHIVE_SHA256,
            "sourceMembersPinned": source_hashes_after == PINNED_SOURCE_HASHES,
            "containerImagePinned": image["id"] == BLACKLIGHT_IMAGE_ID,
            "containerPackagesPinned": inventory == EXPECTED_PACKAGES,
            "pristineExecutablePinned": sha256(binary) == BLACKLIGHT_EXECUTABLE_SHA256,
            "actualBlacklightSymbolsLinked": not symbols["missingSymbols"],
            "actualBlacklightCallSitesAttested": not symbols["missingCallSites"],
            "nonfiniteOutputTamperRejected": nonfinite_control["rejected"],
            "harnessContainsNoKerrMetricFormula": all(
                token not in HARNESS_SOURCE
                for token in (
                    "r2 * r2 + a2 * z * z",
                    "(r * x + bh_a * y)",
                    "ContravariantGeodesicMetricDerivative(double",
                )
            ),
            "nullShellProjectionAbsentFromHarness": "renormal" not in HARNESS_SOURCE.lower(),
            "carterReconstructionAbsentFromHarness": "carter" not in HARNESS_SOURCE.lower(),
            **checks,
        }
        passed = all(checks.values())
        report = {
            "schema": "bh-kerr-ks-blacklight-v1",
            "status": "PASS-SCOPED" if passed else "FAIL-SCOPED",
            "passed": passed,
            "scientificPromotion": "FAIL-PROMOTION",
            "scope": {
                "validated": (
                    "Actual compiled pristine Blacklight Cartesian Kerr-Schild radius, "
                    "metric, inverse, inverse derivative, canonical Hamiltonian RHS, "
                    "fixed-DP5 checkpoints, and numerical horizon crossings compared "
                    "with the independent KS-GEO-1 CPU oracle."
                ),
                "notValidated": (
                    "Blacklight top-level camera integrator equality, project Metal, "
                    "adaptive policy, escape/capture terminal ledgers, radiative "
                    "transfer, images, or broad scientific promotion."
                ),
                "actualBlacklightCodeExecuted": True,
                "actualBlacklightSourceFunctionsExecuted": True,
                "fullUpstreamExecutableExecuted": False,
                "fullUpstreamIntegratorExecutedOnSameCanonicalStates": False,
                "reasonFullIntegratorNotUsed": (
                    "Pristine IntegrateGeodesicsDP accepts camera-generated rays, uses "
                    "negative adaptive affine steps, renormalizes spatial momentum onto "
                    "the null shell after each accepted step, and terminates at a "
                    "configurable r_terminate rather than exporting an exact r_+ event."
                ),
                "harnessOwnedOperations": [
                    "standard fixed-step Dormand-Prince 5 orchestration",
                    "checkpoint serialization",
                    "r-r_plus sign bracket and bisection",
                ],
                "blacklightOwnedOperations": [
                    "Cartesian KS radial coordinate",
                    "covariant and contravariant metric",
                    "analytic inverse-metric spatial derivatives",
                    "canonical Hamiltonian RHS",
                ],
                "nullShellProjectionUsed": False,
                "carterMomentumReconstructionUsed": False,
                "fakeSelfReferenceAllowed": False,
            },
            "thresholds": THRESHOLDS,
            "checks": checks,
            "negativeControls": {
                "nonfiniteOutputTamper": nonfinite_control,
            },
            "comparison": comparison,
            "provenance": {
                "blacklight": {
                    "commit": BLACKLIGHT_COMMIT,
                    "archive": str(args.archive),
                    "archiveSha256": sha256(args.archive),
                    "sourceHashes": source_hashes_after,
                    "executableSha256": sha256(binary),
                    "image": image,
                    "packageInventory": inventory,
                    "packageInventorySha256": sha256(inventory_path),
                },
                "cpuReference": {
                    "path": str(CPU_REFERENCE),
                    "sha256": sha256(CPU_REFERENCE),
                },
                "harness": {
                    "sourceSha256": sha256_text(HARNESS_SOURCE),
                    "executableSha256": sha256(harness),
                    "symbolAttestation": symbols,
                    "containsBlacklightMetricOrRhsTranscription": False,
                },
                "commands": {
                    "build": build_commands,
                    "run": run_command,
                },
                "artifacts": {
                    "nodeInputs": fixture_input.name,
                    "nodeInputsSha256": sha256(fixture_input),
                    "blacklightOutput": output.name,
                    "blacklightOutputSha256": sha256(output),
                    "nonfiniteOutputMutant": nonfinite_control["artifact"],
                    "nonfiniteOutputMutantSha256": nonfinite_control[
                        "artifactSha256"
                    ],
                    "harnessDisassemblySha256": symbols[
                        "disassemblyOutputSha256"
                    ],
                    "buildLogSha256": sha256(out_dir / "blacklight_build.log"),
                    "harnessBuildLogSha256": sha256(out_dir / "harness_build.log"),
                    "harnessRunLogSha256": sha256(out_dir / "harness_run.log"),
                },
                "validator": SCRIPT.name,
                "validatorSha256": sha256(SCRIPT),
            },
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    except Exception as error:
        report_path = write_failure_report(out_dir, error)
        report = json.loads(report_path.read_text(encoding="utf-8"))

    report_hash = sha256(report_path)
    hash_path = out_dir / "kerr_ks_blacklight_report.sha256"
    hash_path.write_text(
        f"{report_hash}  {report_path.name}\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "scientificPromotion": report["scientificPromotion"],
                "report": str(report_path),
                "sha256": report_hash,
                "failedChecks": [
                    key for key, value in report.get("checks", {}).items() if not value
                ],
                "blocker": report.get("blocker"),
                "metrics": report.get("comparison", {}).get("metrics"),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
