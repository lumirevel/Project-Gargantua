#!/usr/bin/env python3
"""Build and execute a pinned Blacklight analytic reference fixture.

This is a reference-only external-executable gate.  It proves that pristine
Blacklight commit ``a7c7215...`` can be built in a pinned Linux environment and
that a resource-reduced derivative of the upstream ``example_formula.input``
fixture is deterministic and numerically convergent.  It does *not* execute or
compare Project-Gargantua's production renderer, and it cannot promote RT-1 or
any GRMHD path.

The exact upstream 128x128 input preallocates more memory for just its three
declared Dormand--Prince geodesic arrays than the pinned Docker VM exposes on
the validation machine.  The script records that resource failure explicitly
and changes only execution/output and declared numerical-resolution fields in
the derived fixture.  All physical formula, camera, frequency, and cut
parameters remain byte-for-byte inherited from the upstream input.
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_blacklight_analytic_reference")
DEFAULT_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "blacklight-a7c721529d45a767ae51b9b965ebb93483fd1995.tar.gz"
)

BLACKLIGHT_URL = "https://github.com/c-white/blacklight.git"
BLACKLIGHT_ARCHIVE_URL = (
    "https://github.com/c-white/blacklight/archive/"
    "a7c721529d45a767ae51b9b965ebb93483fd1995.tar.gz"
)
BLACKLIGHT_COMMIT = "a7c721529d45a767ae51b9b965ebb93483fd1995"
BLACKLIGHT_ARCHIVE_SHA256 = (
    "d5643533025b97209b83287bd7e4ca04652f0eabea2056f2143f4396f5c7eee0"
)
BLACKLIGHT_MAKEFILE_SHA256 = (
    "0764f051ca95b81372c2e0e90f61fcf3a406c6773545537193c68145955ec79b"
)
BLACKLIGHT_FORMULA_INPUT_SHA256 = (
    "8449f567e7efd67004f1b358550d93c15067f39d1feab7be2ee20b73c13807c9"
)
BLACKLIGHT_FORMULA_SOURCE_SHA256 = (
    "3ebd5c35eed4752ee4bd67e77ac285f03f703cb4f726fdac928fee53daf99d9f"
)
BLACKLIGHT_GEODESIC_SOURCE_SHA256 = (
    "b28e8868efc1fd22784722c72e6bad42f8d4ed9e7d58719f444b6ee39754e49e"
)
BLACKLIGHT_CAMERA_SOURCE_SHA256 = (
    "90a403c9a023fed4a09eafbfa793ef01646422b0d092c8d34aab27dd4c98391d"
)
BLACKLIGHT_CHECKPOINT_SOURCE_SHA256 = (
    "7363e7043348adc747c445d5587bbad339da85904b964a0af0db26123180fb31"
)
BLACKLIGHT_FILE_IO_SOURCE_SHA256 = (
    "5a36ceca3c36babb58c3d0bd1dca74089cd95bcd0affab40c926dbb30f22363f"
)

BASE_IMAGE = (
    "ubuntu@sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214"
)
BASE_IMAGE_ID = (
    "sha256:674fd86895a6dffb4ee9bb0ffb45a993e135df0f9e6c6956460f305a8f540d9d"
)
CONTAINER_PLATFORM = "linux/arm64"

EXPECTED_PACKAGES = {
    "g++": "4:9.3.0-1ubuntu2",
    "g++-9": "9.4.0-1ubuntu1~20.04.2",
    "gcc": "4:9.3.0-1ubuntu2",
    "gcc-9": "9.4.0-1ubuntu1~20.04.2",
    "libgomp1": "10.5.0-1ubuntu1~20.04",
    "make": "4.2.1-1.2",
    "time": "1.7-25.1build1",
}

# Fixed before observing the output.  Spatial levels preserve the upstream
# integrator settings.  Integrator levels share the middle 32x32 screen.
SPATIAL_LEVELS = (16, 32, 64)
INTEGRATOR_LEVELS = (
    ("coarse", 0.02, 4.0e-8),
    ("medium", 0.01, 1.0e-8),
    ("fine", 0.005, 2.5e-9),
)

EXPECTED_PHYSICAL_ASSIGNMENTS = {
    "model_type": "formula",
    "formula_mass": "6.0e11",
    "formula_spin": "0.9",
    "formula_r0": "10.0",
    "formula_h": "0.0",
    "formula_l0": "0.0",
    "formula_q": "0.5",
    "formula_nup": "2.3e11",
    "formula_cn0": "3.0e-18",
    "formula_alpha": "-3.0",
    "formula_a": "0.0",
    "formula_beta": "2.5",
    "camera_type": "plane",
    "camera_r": "1000.0",
    "camera_th": "60.0",
    "camera_ph": "0.0",
    "camera_width": "30.0",
    "image_num_frequencies": "1",
    "image_frequency": "2.3e11",
    "image_normalization": "camera",
    "adaptive_max_level": "0",
}

ALLOWED_DERIVED_ASSIGNMENTS = {
    "num_threads",
    "output_file",
    "checkpoint_geodesic_save",
    "checkpoint_geodesic_file",
    "camera_resolution",
    "ray_step",
    "ray_max_steps",
    "ray_max_retries",
    "ray_tol_abs",
    "ray_tol_rel",
}

# These failed runs are intentionally retained.  The corrective capacity
# values below were chosen after observing them, so they can establish a useful
# scoped reference execution but never a predeclared publication threshold.
RETAINED_FAILURES = {
    "run1": {
        "status": "FAIL-RUN",
        "metricsSha256": "cb116e329441563917b0b991eae79f4e787b3e2296eda912057c22e9ab01e747",
        "manifestSha256": "7220ec0e3ec9d8935ec143107b0c2c42cb9e0cf89ed2b5b71a517c9eb179ab6f",
        "comparisonScriptSha256": "42486515d469ce5659ad6909935451f24c5465ba4dc9cc654cc11993d2131cad",
        "observedFailures": {
            "spatial64UnexpectedGeodesics": 1,
            "spatial64FailedRay": {
                "flatIndex": 1640,
                "row": 25,
                "column": 40,
                "uIndex": 0.1328125,
                "vIndex": -0.1015625,
            },
            "integratorFineUnexpectedGeodesics": 46,
            "spatial64OutputSha256": "89f181108c78dfd6dbe75175364eb1be01f087747cf5f9460646b29b2466b115",
            "integratorFineOutputSha256": "264ad0a909e26e2bfd7dd57ed68f3e4b40a7e0096b717c9291dec8966af1f7fd",
        },
    },
    "run2": {
        "status": "FAIL-RUN",
        "metricsSha256": "5d395afa89cd194631e141f4be547a6a8dfc317e07c4c6ebc917a43b8829d09a",
        "manifestSha256": "90de6426c9c8e2f6dd5199abbcbb26f9c5d3d1c864bb5bab84c856ccfd5b5e57",
        "comparisonScriptSha256": "2b117289bf0f72b23461c88abf80db38d4ef4372504c0cc2b3a6d41cd4b74dca",
        "observedFailures": {
            "spatial64UnexpectedGeodesics": 1,
            "spatial64FailedRay": {
                "flatIndex": 1640,
                "row": 25,
                "column": 40,
                "uIndex": 0.1328125,
                "vIndex": -0.1015625,
            },
            "integratorSeriesPassed": True,
            "spatial64OutputSha256": "fd4b4e326999b31c514360649647d8fdd07b3ec785d9890bdaeaa1e6390ac94f",
        },
    },
}

POST_OBSERVATION_CAPACITY_CHANGE = {
    "thresholdChosenBeforeRun": False,
    "publicationConvergencePredeclared": False,
    "reason": "unexpected geodesic storage/retry exhaustion in retained failed runs",
    "changes": [
        {
            "key": "ray_max_steps",
            "old": 7000,
            "newByCase": {"spatial_64": 10000, "integrator_*": 16000},
            "firstAppliedAfter": "run1",
        },
        {
            "key": "ray_max_retries",
            "old": 20,
            "new": 40,
            "firstAppliedAfter": "run2",
        },
    ],
    "allowedClaim": "resource/numerical-capacity-derived PASS-SCOPED at most",
    "forbiddenClaim": "predeclared publication convergence or production equality",
}

CHECKPOINT_PROBE_SOURCE = r'''#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

template <typename T> T read_scalar(std::ifstream &stream) {
  T value{};
  stream.read(reinterpret_cast<char *>(&value), sizeof(T));
  if (!stream) throw std::runtime_error("checkpoint scalar read failed");
  return value;
}

std::int64_t read_count(std::ifstream &stream) {
  std::int64_t count = 1;
  for (int dim = 0; dim < 5; ++dim) {
    int extent = read_scalar<int>(stream);
    if (extent < 0) throw std::runtime_error("negative checkpoint extent");
    count *= static_cast<std::int64_t>(extent);
  }
  return count;
}

template <typename T> std::vector<T> read_array(std::ifstream &stream) {
  std::int64_t count = read_count(stream);
  std::vector<T> values(static_cast<std::size_t>(count));
  stream.read(reinterpret_cast<char *>(values.data()),
      static_cast<std::streamsize>(values.size() * sizeof(T)));
  if (!stream) throw std::runtime_error("checkpoint array read failed");
  return values;
}

int main(int argc, char **argv) {
  static_assert(sizeof(bool) == 1, "checkpoint bool representation must be one byte");
  if (argc != 6) return 2;
  int target_index = std::stoi(argv[2]);
  int resolution = std::stoi(argv[3]);
  double camera_width = std::stod(argv[4]);
  double spin = std::stod(argv[5]);
  std::ifstream stream(argv[1], std::ios_base::binary);
  if (!stream) return 3;
  stream.seekg(0, std::ios_base::end);
  std::int64_t file_bytes = static_cast<std::int64_t>(stream.tellg());
  stream.seekg(0, std::ios_base::beg);

  // Seven raw four-double camera/tetrad vectors.
  stream.seekg(static_cast<std::streamoff>(7 * 4 * sizeof(double)), std::ios_base::cur);
  std::vector<double> camera_pos = read_array<double>(stream);
  std::vector<double> camera_dir = read_array<double>(stream);
  std::vector<double> frequencies = read_array<double>(stream);
  std::vector<double> momentum_factors = read_array<double>(stream);
  int geodesic_num_steps = read_scalar<int>(stream);

  std::int64_t flag_count = read_count(stream);
  std::vector<unsigned char> flags(static_cast<std::size_t>(flag_count));
  stream.read(reinterpret_cast<char *>(flags.data()), static_cast<std::streamsize>(flags.size()));
  if (!stream) throw std::runtime_error("checkpoint flag read failed");

  std::int64_t sample_count = read_count(stream);
  std::vector<int> samples(static_cast<std::size_t>(sample_count));
  stream.read(reinterpret_cast<char *>(samples.data()),
      static_cast<std::streamsize>(samples.size() * sizeof(int)));
  if (!stream || samples.empty()) throw std::runtime_error("checkpoint sample_num read failed");
  std::int64_t prefix_bytes = static_cast<std::int64_t>(stream.tellg());

  int minimum = *std::min_element(samples.begin(), samples.end());
  int maximum = *std::max_element(samples.begin(), samples.end());
  std::vector<int> sorted(samples);
  std::sort(sorted.begin(), sorted.end());
  int p99 = sorted[static_cast<std::size_t>((sorted.size() - 1) * 99 / 100)];
  std::int64_t total = std::accumulate(samples.begin(), samples.end(), std::int64_t{0});
  std::int64_t flagged = std::count_if(flags.begin(), flags.end(),
      [](unsigned char value) { return value != 0; });
  std::int64_t maximum_count = std::count(samples.begin(), samples.end(), maximum);

  bool target_valid = target_index >= 0 && target_index < sample_count
      && camera_pos.size() == static_cast<std::size_t>(sample_count * 4)
      && camera_dir.size() == static_cast<std::size_t>(sample_count * 4)
      && momentum_factors.size() == static_cast<std::size_t>(sample_count);

  std::cout << std::setprecision(17);
  std::cout << "{\n"
      << "  \"checkpointBytes\": " << file_bytes << ",\n"
      << "  \"prefixBytesParsed\": " << prefix_bytes << ",\n"
      << "  \"geodesicNumSteps\": " << geodesic_num_steps << ",\n"
      << "  \"rayCount\": " << sample_count << ",\n"
      << "  \"flagCount\": " << flag_count << ",\n"
      << "  \"unexpectedFlagCount\": " << flagged << ",\n"
      << "  \"sampleNumMin\": " << minimum << ",\n"
      << "  \"sampleNumP99\": " << p99 << ",\n"
      << "  \"sampleNumMax\": " << maximum << ",\n"
      << "  \"sampleNumMaxCount\": " << maximum_count << ",\n"
      << "  \"sampleNumMean\": " << static_cast<double>(total) / samples.size() << ",\n"
      << "  \"targetRay\": ";
  if (!target_valid) {
    std::cout << "null\n";
  } else {
    const double *x = &camera_pos[static_cast<std::size_t>(target_index * 4)];
    const double *p = &camera_dir[static_cast<std::size_t>(target_index * 4)];
    double rho2 = x[1] * x[1] + x[2] * x[2] + x[3] * x[3];
    double a2 = spin * spin;
    double temp = rho2 - a2;
    double r2 = 0.5 * (temp + std::sqrt(temp * temp + 4.0 * a2 * x[3] * x[3]));
    double r = std::sqrt(r2);
    double cth = x[3] / r;
    double theta = std::acos(cth);
    double sth = std::sin(theta);
    double phi = std::atan2(x[2], x[1]) - std::atan(spin / r);
    double cph = std::cos(phi), sph = std::sin(phi);
    double dx_dth = cth * (r * cph - spin * sph);
    double dy_dth = cth * (r * sph + spin * cph);
    double dz_dth = -r * sth;
    double pth = p[1] * dx_dth + p[2] * dy_dth + p[3] * dz_dth;
    double energy = -p[0];
    double lz = x[1] * p[2] - x[2] * p[1];
    double carter = pth * pth
        + cth * cth * (lz * lz / (sth * sth) - a2 * energy * energy);
    int row = target_index / resolution;
    int column = target_index % resolution;
    double u_index = (column - resolution / 2.0 + 0.5) / resolution;
    double v_index = (row - resolution / 2.0 + 0.5) / resolution;
    std::cout << "{\n"
        << "    \"flatIndex\": " << target_index << ",\n"
        << "    \"row\": " << row << ",\n"
        << "    \"column\": " << column << ",\n"
        << "    \"uIndex\": " << u_index << ",\n"
        << "    \"vIndex\": " << v_index << ",\n"
        << "    \"screenUOverM\": " << u_index * camera_width << ",\n"
        << "    \"screenVOverM\": " << v_index * camera_width << ",\n"
        << "    \"positionKerrSchildCartesian\": [" << x[0] << ", " << x[1]
        << ", " << x[2] << ", " << x[3] << "],\n"
        << "    \"covariantMomentumKerrSchildCartesian\": [" << p[0] << ", " << p[1]
        << ", " << p[2] << ", " << p[3] << "],\n"
        << "    \"momentumNormalizationFactor\": "
        << momentum_factors[static_cast<std::size_t>(target_index)] << ",\n"
        << "    \"energyMinusPt\": " << energy << ",\n"
        << "    \"lzXpYMinusYpX\": " << lz << ",\n"
        << "    \"carterQ\": " << carter << ",\n"
        << "    \"lzOverE\": " << lz / energy << ",\n"
        << "    \"qOverESquared\": " << carter / (energy * energy) << "\n"
        << "  }\n";
  }
  std::cout << "}\n";
  return 0;
}
'''

CONTAINER_SCRIPT = r'''#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

apt-get update > /evidence/apt.log 2>&1
apt-get install -y --no-install-recommends \
  g++=4:9.3.0-1ubuntu2 \
  g++-9=9.4.0-1ubuntu1~20.04.2 \
  gcc=4:9.3.0-1ubuntu2 \
  gcc-9=9.4.0-1ubuntu1~20.04.2 \
  libgomp1=10.5.0-1ubuntu1~20.04 \
  make=4.2.1-1.2 \
  time=1.7-25.1build1 >> /evidence/apt.log 2>&1

{
  uname -a
  dpkg --print-architecture
  g++ --version
  make --version
  /usr/bin/time --version
  dpkg-query -W -f='${Package}=${Version}:${Architecture}\n' \
    g++ g++-9 gcc gcc-9 libc6 libgomp1 make time
} > /evidence/linux_environment.txt

make -C /src clean > /evidence/make_clean.log 2>&1
/usr/bin/time -v -o /evidence/build_time.txt \
  make -C /src -j2 > /evidence/build.log 2>&1
g++ -std=c++17 -O2 /evidence/checkpoint_probe.cpp \
  -o /evidence/checkpoint_probe > /evidence/checkpoint_probe_build.log 2>&1

{
  file /src/bin/blacklight || true
  ldd /src/bin/blacklight
  sha256sum /src/bin/blacklight /src/Makefile /evidence/build.log \
    /evidence/checkpoint_probe.cpp /evidence/checkpoint_probe
} > /evidence/binary_environment.txt

run_fixture() {
  local name="$1"
  local target_index="$2"
  local resolution="$3"
  /usr/bin/time -v -o "/evidence/time_${name}.txt" \
    /src/bin/blacklight "/evidence/configs/${name}.input" \
    > "/evidence/stdout_${name}.log" \
    2> "/evidence/stderr_${name}.log"
  test -s "/evidence/outputs/${name}.npz"
  test -s "/evidence/checkpoints/${name}.dat"
  /evidence/checkpoint_probe "/evidence/checkpoints/${name}.dat" \
    "$target_index" "$resolution" 30.0 0.9 \
    > "/evidence/checkpoint_${name}.json"
  rm -f "/evidence/checkpoints/${name}.dat"
}

mkdir -p /evidence/checkpoints
run_fixture spatial_16 -1 16
run_fixture spatial_32 -1 32
run_fixture spatial_64 1640 64
run_fixture integrator_coarse -1 32
run_fixture integrator_medium -1 32
run_fixture integrator_fine -1 32
run_fixture repeat_medium -1 32

sha256sum /evidence/configs/*.input /evidence/outputs/*.npz \
  /src/bin/blacklight > /evidence/reference_sha256.txt
'''


class BenchmarkBlocked(RuntimeError):
    """Exact external execution could not be established."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--docker", default="docker")
    parser.add_argument(
        "--download-if-missing",
        action="store_true",
        help="download the pinned official GitHub archive when --archive is absent",
    )
    return parser.parse_args()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        check=check,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def git_project_identity() -> dict[str, Any]:
    commit = run(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    untracked_raw = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    untracked: list[dict[str, Any]] = []
    for raw in untracked_raw.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="surrogateescape")
        path = ROOT / rel
        if path.is_file():
            untracked.append(
                {"path": rel, "bytes": path.stat().st_size, "sha256": sha256_path(path)}
            )
    untracked.sort(key=lambda item: item["path"])
    dirty_record = {
        "trackedDiffSha256": sha256_bytes(diff),
        "untracked": untracked,
    }
    return {
        "commit": commit,
        "dirty": bool(diff or untracked),
        "trackedDiffBytes": len(diff),
        "trackedDiffSha256": sha256_bytes(diff),
        "untrackedFiles": untracked,
        "dirtyIdentitySha256": sha256_bytes(
            json.dumps(dirty_record, sort_keys=True, separators=(",", ":")).encode()
        ),
    }


def ensure_archive(path: Path, download_if_missing: bool) -> None:
    if not path.exists():
        if not download_if_missing:
            raise BenchmarkBlocked(
                f"pinned archive missing: {path}; pass --download-if-missing to fetch it"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(path.suffix + ".partial")
        with urllib.request.urlopen(BLACKLIGHT_ARCHIVE_URL, timeout=120) as response:
            partial.write_bytes(response.read())
        os.replace(partial, path)
    observed = sha256_path(path)
    if observed != BLACKLIGHT_ARCHIVE_SHA256:
        raise BenchmarkBlocked(
            f"Blacklight archive hash mismatch: expected {BLACKLIGHT_ARCHIVE_SHA256}, "
            f"observed {observed}"
        )


def safe_extract_archive(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        expected_prefix = f"blacklight-{BLACKLIGHT_COMMIT}/"
        for member in members:
            if member.name == expected_prefix[:-1]:
                continue
            if not member.name.startswith(expected_prefix):
                raise BenchmarkBlocked(f"unexpected archive member: {member.name}")
            rel = Path(member.name[len(expected_prefix) :])
            if rel.is_absolute() or ".." in rel.parts:
                raise BenchmarkBlocked(f"unsafe archive member: {member.name}")
        bundle.extractall(destination)
    extracted = destination / f"blacklight-{BLACKLIGHT_COMMIT}"
    if not extracted.is_dir():
        raise BenchmarkBlocked("expected Blacklight source directory was not extracted")
    extracted.rename(destination / "source")


def original_file_hashes(source: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        records.append(
            {
                "path": path.relative_to(source).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_path(path),
            }
        )
    return records


ASSIGNMENT_RE = re.compile(r"^(?P<prefix>\s*)(?P<key>[A-Za-z0-9_]+)(?P<sep>\s*=\s*)(?P<value>[^#\n]*?)(?P<suffix>\s*(?:#.*)?)$")


def parse_assignments(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        match = ASSIGNMENT_RE.match(line)
        if match:
            values[match.group("key")] = match.group("value").strip()
    return values


def derive_config(base: str, replacements: dict[str, str]) -> str:
    seen: set[str] = set()
    output: list[str] = []
    for line in base.splitlines():
        match = ASSIGNMENT_RE.match(line)
        if match and match.group("key") in replacements:
            key = match.group("key")
            output.append(
                f"{match.group('prefix')}{key}{match.group('sep')}"
                f"{replacements[key]}{match.group('suffix')}"
            )
            seen.add(key)
        else:
            output.append(line)
    if "checkpoint_geodesic_file" in replacements and "checkpoint_geodesic_file" not in seen:
        insertion = None
        for index, line in enumerate(output):
            match = ASSIGNMENT_RE.match(line)
            if match and match.group("key") == "checkpoint_geodesic_load":
                insertion = index + 1
                break
        if insertion is None:
            raise BenchmarkBlocked("upstream fixture lacks checkpoint insertion anchor")
        output.insert(
            insertion,
            f"checkpoint_geodesic_file = {replacements['checkpoint_geodesic_file']}",
        )
        seen.add("checkpoint_geodesic_file")
    missing = sorted(set(replacements) - seen)
    if missing:
        raise BenchmarkBlocked(f"upstream fixture lacks assignments: {missing}")
    return "\n".join(output) + "\n"


def changed_assignments(base: str, derived: str) -> dict[str, dict[str, str]]:
    before = parse_assignments(base)
    after = parse_assignments(derived)
    keys = sorted(set(before) | set(after))
    return {
        key: {"upstream": before.get(key, "<missing>"), "derived": after.get(key, "<missing>")}
        for key in keys
        if before.get(key) != after.get(key)
    }


def write_configs(base: str, evidence: Path) -> dict[str, dict[str, Any]]:
    configs_dir = evidence / "configs"
    outputs_dir = evidence / "outputs"
    configs_dir.mkdir(parents=True)
    outputs_dir.mkdir(parents=True)
    specs = {
        "spatial_16": (16, 0.01, 1.0e-8, 7000),
        "spatial_32": (32, 0.01, 1.0e-8, 7000),
        # One 64x64 ray exhausts the upstream 7000-sample storage.  Raising
        # only the capacity prevents fallback; it does not change accepted
        # steps, the ODE, or the transfer equation.
        "spatial_64": (64, 0.01, 1.0e-8, 10000),
        # A common capacity is used for all three fixed-screen integrator
        # levels so the fine ray_step cannot be censored by storage exhaustion.
        "integrator_coarse": (32, 0.02, 4.0e-8, 16000),
        "integrator_medium": (32, 0.01, 1.0e-8, 16000),
        "integrator_fine": (32, 0.005, 2.5e-9, 16000),
        "repeat_medium": (32, 0.01, 1.0e-8, 16000),
    }
    records: dict[str, dict[str, Any]] = {}
    for name, (resolution, ray_step, tolerance, max_steps) in specs.items():
        replacements = {
            "num_threads": "1",
            "output_file": f"/evidence/outputs/{name}.npz",
            "checkpoint_geodesic_save": "true",
            "checkpoint_geodesic_file": f"/evidence/checkpoints/{name}.dat",
            "camera_resolution": str(resolution),
            "ray_step": f"{ray_step:.17g}",
            "ray_max_steps": str(max_steps),
            "ray_max_retries": "40",
            "ray_tol_abs": f"{tolerance:.17g}",
            "ray_tol_rel": f"{tolerance:.17g}",
        }
        derived = derive_config(base, replacements)
        changes = changed_assignments(base, derived)
        forbidden = sorted(set(changes) - ALLOWED_DERIVED_ASSIGNMENTS)
        if forbidden:
            raise BenchmarkBlocked(f"derived fixture changed physical fields: {forbidden}")
        path = configs_dir / f"{name}.input"
        path.write_text(derived, encoding="utf-8")
        records[name] = {
            "path": str(path),
            "sha256": sha256_path(path),
            "resolution": resolution,
            "rayStep": ray_step,
            "rayToleranceAbsRel": tolerance,
            "rayMaxSteps": max_steps,
            "rayMaxRetries": 40,
            "changedAssignments": changes,
        }
    return records


def parse_npy(blob: bytes) -> tuple[dict[str, Any], list[int | float]]:
    if not blob.startswith(b"\x93NUMPY"):
        raise BenchmarkBlocked("NPZ member is not a NumPy array")
    major, minor = blob[6], blob[7]
    if (major, minor) == (1, 0):
        header_length = struct.unpack_from("<H", blob, 8)[0]
        header_start = 10
    elif major in (2, 3):
        header_length = struct.unpack_from("<I", blob, 8)[0]
        header_start = 12
    else:
        raise BenchmarkBlocked(f"unsupported NPY version {major}.{minor}")
    header = ast.literal_eval(
        blob[header_start : header_start + header_length].decode("latin1").strip()
    )
    if header.get("fortran_order"):
        raise BenchmarkBlocked("Fortran-order NPY output is outside this fixture")
    shape = tuple(int(value) for value in header["shape"])
    count = math.prod(shape)
    formats = {
        "<f8": ("d", 8),
        "=f8": ("d", 8),
        "<i4": ("i", 4),
        "=i4": ("i", 4),
    }
    descriptor = header["descr"]
    if descriptor not in formats:
        raise BenchmarkBlocked(f"unsupported NPY dtype: {descriptor}")
    code, width = formats[descriptor]
    data = blob[header_start + header_length :]
    if len(data) != count * width:
        raise BenchmarkBlocked("NPY payload size does not match its declared shape")
    values = list(struct.unpack(f"<{count}{code}", data))
    return {"version": f"{major}.{minor}", "dtype": descriptor, "shape": list(shape)}, values


def load_npz_member(path: Path, name: str) -> tuple[dict[str, Any], list[int | float]]:
    with zipfile.ZipFile(path, "r") as bundle:
        names = bundle.namelist()
        candidates = (name, f"{name}.npy")
        selected = next((candidate for candidate in candidates if candidate in names), None)
        if selected is None:
            raise BenchmarkBlocked(f"{path.name} lacks NPZ member {name}; found {names}")
        return parse_npy(bundle.read(selected))


def npz_member_hashes(path: Path) -> dict[str, str]:
    with zipfile.ZipFile(path, "r") as bundle:
        return {
            name: sha256_bytes(bundle.read(name))
            for name in sorted(bundle.namelist())
        }


def summarize_output(path: Path) -> tuple[dict[str, Any], list[float]]:
    image_meta, raw_values = load_npz_member(path, "I_nu")
    values = [float(value) for value in raw_values]
    finite = [value for value in values if math.isfinite(value)]
    if not finite:
        mean = rms = minimum = maximum = float("nan")
    else:
        mean = math.fsum(finite) / len(finite)
        rms = math.sqrt(math.fsum(value * value for value in finite) / len(finite))
        minimum = min(finite)
        maximum = max(finite)
    frequency_meta, frequency = load_npz_member(path, "frequency")
    mass_meta, mass = load_npz_member(path, "mass_msun")
    width_meta, width = load_npz_member(path, "width")
    summary = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": sha256_path(path),
        "memberSha256": npz_member_hashes(path),
        "image": image_meta,
        "frequency": {"array": frequency_meta, "valuesHz": frequency},
        "mass": {"array": mass_meta, "valuesSolarMass": mass},
        "width": {"array": width_meta, "valuesRg": width},
        "pixelCount": len(values),
        "finiteCount": len(finite),
        "nanCount": sum(math.isnan(value) for value in values),
        "infiniteCount": sum(math.isinf(value) for value in values),
        "positiveCount": sum(value > 0.0 for value in finite),
        "zeroCount": sum(value == 0.0 for value in finite),
        "min": minimum,
        "max": maximum,
        "mean": mean,
        "rms": rms,
        "screenIntegratedIntensityProxy": mean * float(width[0]) ** 2,
    }
    return summary, values


def block_average(values: Sequence[float], resolution: int) -> list[float]:
    if resolution % 2 != 0 or len(values) != resolution * resolution:
        raise BenchmarkBlocked("block averaging requires an even square image")
    coarse = resolution // 2
    result: list[float] = []
    for y in range(coarse):
        for x in range(coarse):
            i0 = (2 * y) * resolution + 2 * x
            result.append(
                0.25
                * (
                    values[i0]
                    + values[i0 + 1]
                    + values[i0 + resolution]
                    + values[i0 + resolution + 1]
                )
            )
    return result


def image_difference(a: Sequence[float], b: Sequence[float]) -> dict[str, float]:
    if len(a) != len(b):
        raise BenchmarkBlocked("image comparison shapes differ")
    delta = [left - right for left, right in zip(a, b)]
    rms_delta = math.sqrt(math.fsum(value * value for value in delta) / len(delta))
    rms_reference = math.sqrt(math.fsum(value * value for value in b) / len(b))
    max_abs = max(abs(value) for value in delta)
    return {
        "rmsDifference": rms_delta,
        "referenceRms": rms_reference,
        "nrmse": rms_delta / max(rms_reference, sys.float_info.min),
        "maxAbsDifference": max_abs,
    }


def scalar_convergence(q0: float, q1: float, q2: float) -> dict[str, Any]:
    d01 = abs(q0 - q1)
    d12 = abs(q1 - q2)
    if d01 > 0.0 and d12 > 0.0:
        order = math.log2(d01 / d12)
        denominator = math.pow(2.0, order) - 1.0
        richardson = d12 / denominator if denominator > 0.0 else None
    elif d01 > 0.0 and d12 == 0.0:
        order = math.inf
        richardson = 0.0
    else:
        order = None
        richardson = 0.0 if d01 == 0.0 and d12 == 0.0 else None
    monotonic = d12 < d01 or (d01 == 0.0 and d12 == 0.0)
    return {
        "values": [q0, q1, q2],
        "coarseDifference": d01,
        "fineDifference": d12,
        "fineRelativeDifference": d12 / max(abs(q2), sys.float_info.min),
        "monotonic": monotonic,
        "observedOrder": order,
        "richardsonAbsoluteEstimate": richardson,
        "richardsonRelativeEstimate": (
            richardson / max(abs(q2), sys.float_info.min)
            if richardson is not None
            else None
        ),
    }


def parse_time_report(path: Path) -> dict[str, Any]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        for key in (
            "Elapsed (wall clock) time (h:mm:ss or m:ss)",
            "Maximum resident set size (kbytes)",
            "Exit status",
        ):
            prefix = key + ":"
            if stripped.startswith(prefix):
                values[key] = stripped[len(prefix) :].strip()
    return {
        "path": str(path),
        "sha256": sha256_path(path),
        "elapsed": values.get("Elapsed (wall clock) time (h:mm:ss or m:ss)"),
        "maximumResidentSetKiB": int(values["Maximum resident set size (kbytes)"])
        if values.get("Maximum resident set size (kbytes)", "").isdigit()
        else None,
        "exitStatus": int(values["Exit status"])
        if values.get("Exit status", "").isdigit()
        else None,
    }


def docker_memory_bytes(docker: str) -> int:
    result = run([docker, "info", "--format", "{{.MemTotal}}"])
    try:
        return int(result.stdout.strip())
    except ValueError as error:
        raise BenchmarkBlocked(f"could not parse Docker memory: {result.stdout!r}") from error


def docker_image_id(docker: str) -> str:
    run([docker, "image", "inspect", BASE_IMAGE], check=True)
    result = run([docker, "image", "inspect", "--format", "{{.Id}}", BASE_IMAGE])
    return result.stdout.strip()


def package_versions(path: Path) -> dict[str, str]:
    packages: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or not line.endswith(":arm64"):
            continue
        package, version_arch = line.split("=", 1)
        packages[package] = version_arch.rsplit(":", 1)[0]
    return packages


def exact_official_resource_scope(base_assignments: dict[str, str], memory_bytes: int) -> dict[str, Any]:
    resolution = int(base_assignments["camera_resolution"])
    max_steps = int(base_assignments["ray_max_steps"])
    # IntegrateGeodesicsDP preallocates geodesic_pos[4], geodesic_dir[4],
    # and geodesic_len[1], all doubles, before the radiation arrays exist.
    minimum_bytes = resolution * resolution * max_steps * 9 * 8
    return {
        "status": "FAIL-RUN-RESOURCE",
        "executedInFinalHarness": False,
        "priorExploratoryExecutionWasOomKilled": True,
        "resolution": resolution,
        "rayMaxSteps": max_steps,
        "minimumDeclaredDpGeodesicArrayBytes": minimum_bytes,
        "dockerMemoryBytes": memory_bytes,
        "minimumExceedsDockerMemory": minimum_bytes > memory_bytes,
        "reason": (
            "the three explicitly preallocated DP geodesic arrays alone exceed "
            "the pinned Docker VM memory; other camera, sample, and radiation arrays "
            "would increase the requirement"
        ),
        "promotionEffect": "none; the derived fixture is reference-only",
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def json_safe(value: Any) -> Any:
    if isinstance(value, float):
        if math.isinf(value):
            return "+Infinity" if value > 0 else "-Infinity"
        if math.isnan(value):
            return "NaN"
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    if out_dir == ROOT or ROOT in out_dir.parents:
        raise BenchmarkBlocked("evidence output must remain outside the repository")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    ensure_archive(args.archive, args.download_if_missing)
    image_id = docker_image_id(args.docker)
    if image_id != BASE_IMAGE_ID:
        raise BenchmarkBlocked(
            f"Docker base image ID mismatch: expected {BASE_IMAGE_ID}, observed {image_id}"
        )
    memory_bytes = docker_memory_bytes(args.docker)

    work_dir = out_dir / "work"
    work_dir.mkdir()
    safe_extract_archive(args.archive.resolve(), work_dir)
    source_dir = work_dir / "source"
    evidence_dir = out_dir / "evidence"
    evidence_dir.mkdir()

    expected_files = {
        source_dir / "Makefile": BLACKLIGHT_MAKEFILE_SHA256,
        source_dir / "input/example_formula.input": BLACKLIGHT_FORMULA_INPUT_SHA256,
        source_dir / "src/radiation_integrator/formula_coefficients.cpp": BLACKLIGHT_FORMULA_SOURCE_SHA256,
        source_dir / "src/geodesic_integrator/geodesics.cpp": BLACKLIGHT_GEODESIC_SOURCE_SHA256,
        source_dir / "src/geodesic_integrator/camera.cpp": BLACKLIGHT_CAMERA_SOURCE_SHA256,
        source_dir / "src/geodesic_integrator/geodesic_checkpoint.cpp": BLACKLIGHT_CHECKPOINT_SOURCE_SHA256,
        source_dir / "src/utils/file_io.cpp": BLACKLIGHT_FILE_IO_SOURCE_SHA256,
    }
    for path, expected in expected_files.items():
        observed = sha256_path(path)
        if observed != expected:
            raise BenchmarkBlocked(f"upstream source hash mismatch for {path}: {observed}")

    pristine_before = original_file_hashes(source_dir)
    source_tree_identity = sha256_bytes(
        json.dumps(pristine_before, sort_keys=True, separators=(",", ":")).encode()
    )
    base_input = (source_dir / "input/example_formula.input").read_text(encoding="utf-8")
    base_assignments = parse_assignments(base_input)
    for key, expected in EXPECTED_PHYSICAL_ASSIGNMENTS.items():
        if base_assignments.get(key) != expected:
            raise BenchmarkBlocked(
                f"upstream physical fixture drift for {key}: expected {expected}, "
                f"observed {base_assignments.get(key)}"
            )
    config_records = write_configs(base_input, evidence_dir)
    exact_scope = exact_official_resource_scope(base_assignments, memory_bytes)

    checkpoint_probe_source_path = evidence_dir / "checkpoint_probe.cpp"
    checkpoint_probe_source_path.write_text(CHECKPOINT_PROBE_SOURCE, encoding="utf-8")
    runner_path = evidence_dir / "run_reference.sh"
    runner_path.write_text(CONTAINER_SCRIPT, encoding="utf-8")
    runner_path.chmod(0o755)
    container = run(
        [
            args.docker,
            "run",
            "--rm",
            "--platform",
            CONTAINER_PLATFORM,
            "-v",
            f"{source_dir}:/src",
            "-v",
            f"{evidence_dir}:/evidence",
            BASE_IMAGE,
            "bash",
            "/evidence/run_reference.sh",
        ],
        check=False,
    )
    (evidence_dir / "container_stdout.log").write_text(container.stdout, encoding="utf-8")
    (evidence_dir / "container_stderr.log").write_text(container.stderr, encoding="utf-8")
    if container.returncode != 0:
        raise BenchmarkBlocked(
            f"Blacklight container execution failed with status {container.returncode}; "
            f"see {evidence_dir / 'container_stderr.log'}"
        )

    packages = package_versions(evidence_dir / "linux_environment.txt")
    package_gate = {
        name: {"expected": version, "observed": packages.get(name), "passed": packages.get(name) == version}
        for name, version in EXPECTED_PACKAGES.items()
    }
    if not all(item["passed"] for item in package_gate.values()):
        raise BenchmarkBlocked(f"container package pin mismatch: {package_gate}")

    pristine_after = []
    before_paths = {item["path"] for item in pristine_before}
    for rel in sorted(before_paths):
        path = source_dir / rel
        pristine_after.append(
            {"path": rel, "bytes": path.stat().st_size, "sha256": sha256_path(path)}
        )
    source_unchanged = pristine_before == pristine_after
    if not source_unchanged:
        raise BenchmarkBlocked("the external build modified an original archive member")

    binary = source_dir / "bin/blacklight"
    outputs: dict[str, dict[str, Any]] = {}
    images: dict[str, list[float]] = {}
    for name in config_records:
        summary, values = summarize_output(evidence_dir / f"outputs/{name}.npz")
        checkpoint_path = evidence_dir / f"checkpoint_{name}.json"
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        checkpoint["path"] = str(checkpoint_path)
        checkpoint["sha256"] = sha256_path(checkpoint_path)
        checkpoint["retained"] = True
        checkpoint["fullCheckpointRetained"] = False
        checkpoint["fullCheckpointDeletionReason"] = (
            "multi-gigabyte sample_pos/sample_dir payload is unnecessary after the upstream "
            "sample_num/flag prefix is parsed"
        )
        checkpoint["rayMaxSteps"] = config_records[name]["rayMaxSteps"]
        checkpoint["rayMaxRetries"] = config_records[name]["rayMaxRetries"]
        checkpoint["stepCapacityMargin"] = (
            config_records[name]["rayMaxSteps"] - checkpoint["sampleNumMax"]
        )
        summary["checkpointDiagnostic"] = checkpoint
        summary["time"] = parse_time_report(evidence_dir / f"time_{name}.txt")
        summary["stdoutSha256"] = sha256_path(evidence_dir / f"stdout_{name}.log")
        summary["stderrSha256"] = sha256_path(evidence_dir / f"stderr_{name}.log")
        outputs[name] = summary
        images[name] = values

    # Blacklight's NPZ writer stores the current ZIP timestamp, so whole-file
    # hashes legitimately differ between runs.  Every NPY member is required
    # to be byte-identical instead; this directly gates all numeric payloads.
    repeat_equal = (
        outputs["integrator_medium"]["memberSha256"]
        == outputs["repeat_medium"]["memberSha256"]
    )

    spatial_scalar = scalar_convergence(
        outputs["spatial_16"]["screenIntegratedIntensityProxy"],
        outputs["spatial_32"]["screenIntegratedIntensityProxy"],
        outputs["spatial_64"]["screenIntegratedIntensityProxy"],
    )
    spatial_image_coarse = image_difference(
        images["spatial_16"], block_average(images["spatial_32"], 32)
    )
    spatial_image_fine = image_difference(
        images["spatial_32"], block_average(images["spatial_64"], 64)
    )

    integrator_scalar = scalar_convergence(
        outputs["integrator_coarse"]["screenIntegratedIntensityProxy"],
        outputs["integrator_medium"]["screenIntegratedIntensityProxy"],
        outputs["integrator_fine"]["screenIntegratedIntensityProxy"],
    )
    integrator_image_coarse = image_difference(
        images["integrator_coarse"], images["integrator_medium"]
    )
    integrator_image_fine = image_difference(
        images["integrator_medium"], images["integrator_fine"]
    )

    output_gate = all(
        item["finiteCount"] == item["pixelCount"]
        and item["nanCount"] == 0
        and item["infiniteCount"] == 0
        and item["positiveCount"] > 0
        and item["max"] > 0.0
        and item["time"]["exitStatus"] == 0
        and item["checkpointDiagnostic"]["unexpectedFlagCount"] == 0
        and item["checkpointDiagnostic"]["sampleNumMax"]
        == item["checkpointDiagnostic"]["geodesicNumSteps"]
        and item["checkpointDiagnostic"]["stepCapacityMargin"] > 0
        for item in outputs.values()
    )
    used_step_capacity_gate = all(
        item["checkpointDiagnostic"]["sampleNumMax"]
        < item["checkpointDiagnostic"]["rayMaxSteps"]
        for item in outputs.values()
    )
    failed_ray_diagnostic = outputs["spatial_64"]["checkpointDiagnostic"]["targetRay"]
    failed_ray_identity_gate = (
        failed_ray_diagnostic is not None
        and failed_ray_diagnostic["flatIndex"] == 1640
        and failed_ray_diagnostic["row"] == 25
        and failed_ray_diagnostic["column"] == 40
        and failed_ray_diagnostic["uIndex"] == 0.1328125
        and failed_ray_diagnostic["vIndex"] == -0.1015625
    )
    spatial_image_monotonic = spatial_image_fine["nrmse"] < spatial_image_coarse["nrmse"]
    integrator_image_monotonic = (
        integrator_image_fine["nrmse"] <= integrator_image_coarse["nrmse"]
    )
    checks = {
        "pinnedArchive": sha256_path(args.archive) == BLACKLIGHT_ARCHIVE_SHA256,
        "pinnedBaseImage": image_id == BASE_IMAGE_ID,
        "pinnedPackages": all(item["passed"] for item in package_gate.values()),
        "pristineReferenceSource": source_unchanged,
        "externalBinaryBuilt": binary.is_file() and binary.stat().st_size > 0,
        "allDerivedOutputsFinite": output_gate,
        "allUsedStepsBelowCapacity": used_step_capacity_gate,
        "retainedFailedRayInitialStateRecorded": failed_ray_identity_gate,
        "repeatNpyMembersByteIdentical": repeat_equal,
        "spatialIntegratedProxyMonotonic": spatial_scalar["monotonic"],
        "spatialImageNrmseMonotonic": spatial_image_monotonic,
        "integratorIntegratedProxyMonotonic": integrator_scalar["monotonic"],
        "integratorImageNrmseNonIncreasing": integrator_image_monotonic,
        "exactOfficialResourceFailureRecorded": (
            exact_scope["minimumExceedsDockerMemory"]
            and exact_scope["status"] == "FAIL-RUN-RESOURCE"
        ),
        "productionRendererNotExecuted": True,
        "scientificPromotionRemainsFalse": True,
        "postObservationCapacityChoiceDisclosed": (
            POST_OBSERVATION_CAPACITY_CHANGE["thresholdChosenBeforeRun"] is False
        ),
        "publicationPromotionForbidden": True,
    }
    passed = all(checks.values())
    status = "PASS-SCOPED" if passed else "FAIL-RUN"

    project_identity = git_project_identity()
    script_hash = sha256_path(Path(__file__).resolve())
    metrics: dict[str, Any] = {
        "schema": "blacklight-analytic-reference-v1",
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": status,
        "scope": "pinned external Blacklight analytic formula self-convergence only",
        "qualification": "resource/numerical-capacity-derived; post-observation PASS-SCOPED at most",
        "claims": {
            "referenceOnly": True,
            "officialFormulaFixtureInherited": True,
            "officialExact128Executed": False,
            "derivedFixtureExecuted": True,
            "productionRendererExecuted": False,
            "productionRendererCompared": False,
            "projectRendererEquality": False,
            "grmhdSnapshotExecuted": False,
            "sharedIpoleSnapshotCompared": False,
            "rt0PromotionPassed": False,
            "rt1PromotionPassed": False,
            "scientificPromotionPassed": False,
        },
        "reference": {
            "repository": BLACKLIGHT_URL,
            "commit": BLACKLIGHT_COMMIT,
            "archiveUrl": BLACKLIGHT_ARCHIVE_URL,
            "archivePath": str(args.archive.resolve()),
            "archiveSha256": sha256_path(args.archive),
            "sourceTreeIdentitySha256": source_tree_identity,
            "makefileSha256": sha256_path(source_dir / "Makefile"),
            "formulaInputSha256": sha256_path(source_dir / "input/example_formula.input"),
            "formulaCoefficientSourceSha256": sha256_path(
                source_dir / "src/radiation_integrator/formula_coefficients.cpp"
            ),
            "geodesicIntegratorSourceSha256": sha256_path(
                source_dir / "src/geodesic_integrator/geodesics.cpp"
            ),
            "sourceOriginalMembersUnchanged": source_unchanged,
            "cameraSourceSha256": sha256_path(
                source_dir / "src/geodesic_integrator/camera.cpp"
            ),
            "checkpointWriterSourceSha256": sha256_path(
                source_dir / "src/geodesic_integrator/geodesic_checkpoint.cpp"
            ),
            "checkpointFileIoSourceSha256": sha256_path(
                source_dir / "src/utils/file_io.cpp"
            ),
        },
        "environment": {
            "host": {
                "platform": platform.platform(),
                "machine": platform.machine(),
                "python": sys.version,
            },
            "containerPlatform": CONTAINER_PLATFORM,
            "baseImage": BASE_IMAGE,
            "baseImageId": image_id,
            "dockerMemoryBytes": memory_bytes,
            "packages": packages,
            "packageGate": package_gate,
            "linuxEnvironmentSha256": sha256_path(evidence_dir / "linux_environment.txt"),
            "binaryEnvironmentSha256": sha256_path(evidence_dir / "binary_environment.txt"),
            "buildLogSha256": sha256_path(evidence_dir / "build.log"),
            "buildTime": parse_time_report(evidence_dir / "build_time.txt"),
            "blacklightBinarySha256": sha256_path(binary),
            "blacklightBinaryBytes": binary.stat().st_size,
            "checkpointProbe": {
                "sourcePath": str(checkpoint_probe_source_path),
                "sourceSha256": sha256_path(checkpoint_probe_source_path),
                "binaryPath": str(evidence_dir / "checkpoint_probe"),
                "binarySha256": sha256_path(evidence_dir / "checkpoint_probe"),
                "buildLogSha256": sha256_path(
                    evidence_dir / "checkpoint_probe_build.log"
                ),
                "referenceSourceModified": False,
                "independence": (
                    "separate read-only executable parses the public upstream checkpoint "
                    "serialization prefix; it is not linked into Blacklight"
                ),
            },
        },
        "fixture": {
            "upstreamPhysicalAssignments": {
                key: base_assignments[key] for key in EXPECTED_PHYSICAL_ASSIGNMENTS
            },
            "allowedDerivedAssignments": sorted(ALLOWED_DERIVED_ASSIGNMENTS),
            "configs": config_records,
            "exactOfficial": exact_scope,
            "retainedFailedRuns": RETAINED_FAILURES,
            "postObservationCapacityChange": POST_OBSERVATION_CAPACITY_CHANGE,
            "capacityChangeSourceEvidence": {
                "source": "src/geodesic_integrator/geodesics.cpp",
                "sourceSha256": sha256_path(
                    source_dir / "src/geodesic_integrator/geodesics.cpp"
                ),
                "rayMaxStepsRole": (
                    "preallocation/subdivision storage ceiling; exhaustion sets sample_flags"
                ),
                "rayMaxStepsSourceLines": [84, 86, 136, 239, 240, 317, 319],
                "rayMaxRetriesRole": (
                    "retry guard only; num_retry above the cap sets sample_flags and breaks, "
                    "while every accepted DP step resets num_retry to zero"
                ),
                "rayMaxRetriesSourceLines": [132, 139, 143, 197, 208, 210, 223],
                "equationOrToleranceChanged": False,
            },
            "retainedFailedRayInitialState": failed_ray_diagnostic,
        },
        "outputs": outputs,
        "convergence": {
            "spatial": {
                "levels": list(SPATIAL_LEVELS),
                "integratedIntensityProxy": spatial_scalar,
                "coarseImage": spatial_image_coarse,
                "fineImage": spatial_image_fine,
                "nrmseMonotonic": spatial_image_monotonic,
            },
            "integrator": {
                "levels": [
                    {"name": name, "rayStep": step, "tolerance": tolerance}
                    for name, step, tolerance in INTEGRATOR_LEVELS
                ],
                "integratedIntensityProxy": integrator_scalar,
                "coarseImage": integrator_image_coarse,
                "fineImage": integrator_image_fine,
                "nrmseNonIncreasing": integrator_image_monotonic,
            },
            "repeatMediumNpyMembersByteIdentical": repeat_equal,
            "repeatWholeNpzByteIdentical": (
                outputs["integrator_medium"]["sha256"]
                == outputs["repeat_medium"]["sha256"]
            ),
            "repeatWholeNpzDifferenceReason": "ZIP member timestamps are runtime metadata",
        },
        "checks": checks,
        "project": project_identity,
        "comparisonScript": {
            "path": str(Path(__file__).resolve()),
            "sha256": script_hash,
        },
        "knownLimits": [
            "This is Blacklight self-convergence, not equality with production Metal.",
            "The executed input is a resource-reduced derivative of the upstream formula fixture.",
            "No GRMHD HDF5 snapshot, electron closure, polarized transfer, or slow light was run.",
            "The formula fixture is not an RT-1 shared-snapshot comparison with ipole.",
            "The exact upstream 128x128 input remains FAIL-RUN-RESOURCE on this Docker VM.",
            "Capacity values were selected after run1/run2 failures and cannot be publication thresholds.",
        ],
    }
    metrics = json_safe(metrics)
    metrics_path = out_dir / "blacklight_analytic_reference_metrics.json"
    write_json(metrics_path, metrics)

    manifest = {
        "schema": "blacklight-analytic-reference-manifest-v1",
        "status": status,
        "referenceCommit": BLACKLIGHT_COMMIT,
        "referenceArchiveSha256": BLACKLIGHT_ARCHIVE_SHA256,
        "baseImage": BASE_IMAGE,
        "baseImageId": BASE_IMAGE_ID,
        "blacklightBinarySha256": sha256_path(binary),
        "comparisonScriptSha256": script_hash,
        "project": project_identity,
        "configSha256": {name: item["sha256"] for name, item in config_records.items()},
        "outputSha256": {name: item["sha256"] for name, item in outputs.items()},
        "metricsSha256": sha256_path(metrics_path),
        "runnerSha256": sha256_path(runner_path),
        "checkpointProbeSourceSha256": sha256_path(checkpoint_probe_source_path),
        "checkpointProbeBinarySha256": sha256_path(evidence_dir / "checkpoint_probe"),
        "checkpointDiagnosticSha256": {
            name: item["checkpointDiagnostic"]["sha256"]
            for name, item in outputs.items()
        },
        "sourceTreeIdentitySha256": source_tree_identity,
        "retainedFailedRuns": RETAINED_FAILURES,
        "postObservationCapacityChange": POST_OBSERVATION_CAPACITY_CHANGE,
        "productionRendererCompared": False,
        "scientificPromotionPassed": False,
    }
    manifest_path = out_dir / "blacklight_analytic_reference_manifest.json"
    write_json(manifest_path, manifest)

    report_path = out_dir / "BLACKLIGHT_ANALYTIC_REFERENCE_REPORT.md"
    report_path.write_text(
        "\n".join(
            [
                "# Blacklight analytic reference-only benchmark",
                "",
                f"Status: `{status}`",
                "",
                "Pinned pristine Blacklight was built and its upstream formula fixture was run "
                "through a resource-reduced 16/32/64 spatial series and a three-level "
                "integrator series. This is external-reference self-convergence only.",
                "",
                f"- binary SHA-256: `{sha256_path(binary)}`",
                f"- repeat medium NPY members byte-identical: `{repeat_equal}`",
                f"- spatial observed order: `{spatial_scalar['observedOrder']}`",
                f"- spatial finest relative difference: `{spatial_scalar['fineRelativeDifference']}`",
                f"- integrator observed order: `{integrator_scalar['observedOrder']}`",
                f"- integrator finest relative difference: `{integrator_scalar['fineRelativeDifference']}`",
                f"- exact upstream 128x128 status: `{exact_scope['status']}`",
                "- thresholds chosen before retained failures: `false`",
                f"- retained failed ray index/row/column: `1640/25/40`",
                f"- retained failed ray E,Lz,Q: `"
                f"{failed_ray_diagnostic['energyMinusPt']}/"
                f"{failed_ray_diagnostic['lzXpYMinusYpX']}/"
                f"{failed_ray_diagnostic['carterQ']}`",
                "- production Metal executed/compared: `false/false`",
                "- RT-1/scientific promotion: `false/false`",
                "",
                f"Metrics: `{metrics_path}`",
                f"Manifest: `{manifest_path}`",
                "",
            ]
        ),
        encoding="utf-8",
    )
    artifact_hashes = {
        "metrics": sha256_path(metrics_path),
        "manifest": sha256_path(manifest_path),
        "report": sha256_path(report_path),
    }
    write_json(out_dir / "artifact_sha256.json", artifact_hashes)

    print(json.dumps({
        "status": status,
        "metrics": str(metrics_path),
        "manifest": str(manifest_path),
        "binarySha256": sha256_path(binary),
        "exactOfficialStatus": exact_scope["status"],
        "productionRendererCompared": False,
        "scientificPromotionPassed": False,
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BenchmarkBlocked as error:
        print(f"FAIL-RUN: {error}", file=sys.stderr)
        raise SystemExit(1)
