#!/usr/bin/env python3
"""Benchmark production slow-light disk events against pinned Gyoto.

This is a narrow, fail-closed external-code benchmark for the production
``observerSlowLightRayReadbackV1`` diagnostic.  It does not compare a beauty
image or infer emission time from brightness.  For every production-admitted
thin-disk hit in a frozen three-case raster it:

* reads the signed coordinate-time offset and BL emission event written by the
  production Metal integrator;
* reconstructs the exact screen direction and packed observer tetrad consumed
  by that ray;
* launches the corresponding future-directed photon in pinned Gyoto and
  integrates it toward the past;
* finds the first equatorial crossing inside the same Page--Thorne annulus;
* compares signed ``Delta t``, ``t_emit``, ``r``, ``theta``, and wrapped
  ``phi`` after independent production and Gyoto refinement checks.

The renderer must be an immutable product created by
``scripts/freeze_renderer_product.py``.  The benchmark deliberately has no
option for changing its corpus or tolerances at run time.  Passing this script
supports only scoped emission-event agreement for the admitted stationary,
razor-thin analytic source.  It never promotes arbitrary slow-light transfer,
volume/GRMHD sources, image flux, polarization, returning radiation, or the
full renderer to paper-grade status.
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
import struct
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
BASE_GYOTO_BENCHMARK = ROOT / "scripts" / "benchmark_observer_gyoto.py"
DEFAULT_OUT = Path("/private/tmp/bh_observer_slow_light_gyoto")

WIDTH = 24
HEIGHT = 16
FOV_DEGREES = 42.0
CAMERA_RS = (0.0, -18.0, 5.5)
ROLL_DEGREES = 0.0
OUTER_RADIUS_RS = 14.0
OUTER_RADIUS_M = 2.0 * OUTER_RADIUS_RS
BLACK_HOLE_MASS_KG = 1.0e35
OBSERVER_START_PROPER_SECONDS = 2.0
MAX_STEPS = 12_000
KERR_SUBSTEPS = 4
KERR_TOLERANCE = 1.0e-5

# These levels and thresholds are part of the frozen benchmark definition.
# Do not adjust them after inspecting a product result.
PRODUCTION_STEPS_M = (0.02, 0.01)
GYOTO_STEPS = (0.04, 0.02, 0.01)
MINIMUM_DISK_HITS_PER_CASE = 8

TOLERANCES = {
    "timing_closure_scaled": 5.0e-5,
    "schedule_t_obs_scaled": 4.0e-5,
    "packed_initial_null_abs": 2.0e-3,
    "packed_initial_frequency_abs": 2.0e-3,
    "production_refinement_delta_t_abs_M": 2.0e-2,
    "production_refinement_r_abs_M": 1.0e-2,
    "production_refinement_theta_abs_rad": 5.0e-6,
    "production_refinement_phi_wrapped_abs_rad": 2.0e-3,
    "external_delta_t_abs_M": 5.0e-2,
    "external_t_emit_abs_M": 5.0e-2,
    "external_r_abs_M": 3.0e-2,
    "external_theta_abs_rad": 5.0e-6,
    "external_phi_wrapped_abs_rad": 5.0e-3,
    "gyoto_constant_relative_drift": 2.0e-8,
    "gyoto_refinement_ratio_slack": 1.10,
    "gyoto_refinement_roundoff_plateau": 2.0e-10,
}

TERMINAL_NAMES = {
    0: "unset",
    1: "diskHit",
    2: "horizonCapture",
    3: "outerEscape",
    4: "invalidState",
    5: "stepLimit",
    6: "adaptiveRejectLimit",
}
PHYSICAL_TERMINALS = {1, 2, 3}


@dataclass(frozen=True)
class BenchmarkCase:
    name: str
    metric: str
    spin: float


CASES = (
    BenchmarkCase("schwarzschild_a0", "schwarzschild", 0.0),
    BenchmarkCase("kerr_ap0p7", "kerr", +0.7),
    BenchmarkCase("kerr_am0p7", "kerr", -0.7),
)


HARNESS_SOURCE = r'''
#include <GyotoKerrBL.h>
#include <GyotoPhoton.h>
#include <GyotoSmartPointer.h>
#include <GyotoUtils.h>
#include <GyotoWorldline.h>

#include <cmath>
#include <cstddef>
#include <iomanip>
#include <iostream>
#include <limits>
#include <string>

namespace {

bool finite4(double const value[4]) {
  for (int i = 0; i < 4; ++i)
    if (!std::isfinite(value[i])) return false;
  return true;
}

void constants(Gyoto::Metric::KerrBL const& metric,
               Gyoto::state_t const& state,
               double& energy, double& angular_momentum,
               double& null_value) {
  double position[4] = {state[0], state[1], state[2], state[3]};
  double tangent[4] = {state[4], state[5], state[6], state[7]};
  double g[4][4];
  metric.gmunu(g, position);
  double covariant[4] = {0.0, 0.0, 0.0, 0.0};
  for (int mu = 0; mu < 4; ++mu)
    for (int nu = 0; nu < 4; ++nu)
      covariant[mu] += g[mu][nu] * tangent[nu];
  energy = -covariant[0];
  angular_momentum = covariant[3];
  null_value = metric.ScalarProd(position, tangent, tangent);
}

bool bracketed(double left, double right) {
  if (!(std::isfinite(left) && std::isfinite(right))) return false;
  double const tolerance = 2.0e-13;
  return std::abs(left) <= tolerance || std::abs(right) <= tolerance ||
         std::signbit(left) != std::signbit(right);
}

}  // namespace

int main() {
  // The benchmark records and gates null/E/L drift explicitly at the selected
  // event.  Suppress Gyoto's per-step norm warning stream, which otherwise
  // duplicates that evidence millions of times for fixed-step refinement.
  Gyoto::verbose(GYOTO_QUIET_VERBOSITY);
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  std::cout << std::scientific << std::setprecision(17);

  std::string run_id;
  double spin, r_inner, r_outer, t_limit, step;
  while (std::cin >> run_id >> spin >> r_inner >> r_outer >> t_limit >> step) {
    double event[4], observer[4], right[4], up[4], back[4], n_los[3];
    for (double& value : event) std::cin >> value;
    for (double& value : observer) std::cin >> value;
    for (double& value : right) std::cin >> value;
    for (double& value : up) std::cin >> value;
    for (double& value : back) std::cin >> value;
    for (double& value : n_los) std::cin >> value;
    if (!std::cin) return 41;

    int status = -1;
    std::size_t stored = 0;
    std::size_t crossings = 0;
    double hit_t = 0.0, hit_r = 0.0, hit_theta = 0.0, hit_phi = 0.0;
    double initial_null = 0.0, initial_frequency = 0.0;
    double hit_null = 0.0, initial_energy = 0.0, hit_energy = 0.0;
    double initial_lz = 0.0, hit_lz = 0.0;

    try {
      bool valid = std::isfinite(spin) && std::abs(spin) < 1.0 &&
                   std::isfinite(r_inner) && std::isfinite(r_outer) &&
                   r_inner > 0.0 && r_outer > r_inner &&
                   std::isfinite(t_limit) && t_limit < event[0] &&
                   std::isfinite(step) && step > 0.0 &&
                   finite4(event) && finite4(observer) &&
                   finite4(right) && finite4(up) && finite4(back);
      double n_norm = 0.0;
      for (double value : n_los) {
        valid = valid && std::isfinite(value);
        n_norm += value * value;
      }
      valid = valid && std::abs(n_norm - 1.0) <= 2.0e-5;
      if (!valid) {
        std::cout << run_id << " -2 0 0"
                  << " 0 0 0 0 0 0 0 0 0 0 0\n";
        continue;
      }

      Gyoto::SmartPointer<Gyoto::Metric::KerrBL> metric(
          new Gyoto::Metric::KerrBL());
      metric->spin(spin);

      // Production evolves q=-k toward the past.  Gyoto stores the
      // future-directed k and integrates it with dir=-1, hence
      // k = u_obs - n^i e_(i), exactly matching the production convention.
      double k[4];
      for (int mu = 0; mu < 4; ++mu) {
        k[mu] = observer[mu] - n_los[0] * right[mu]
                              - n_los[1] * up[mu]
                              - n_los[2] * back[mu];
      }
      initial_null = metric->ScalarProd(event, k, k);
      initial_frequency = -metric->ScalarProd(event, k, observer);

      double initial[8];
      for (int mu = 0; mu < 4; ++mu) {
        initial[mu] = event[mu];
        initial[mu + 4] = k[mu];
      }

      Gyoto::Photon line;
      line.integrator("runge_kutta_fehlberg78");
      line.integ31(false);
      line.adaptive(false);
      line.delta(step);
      line.maxiter(1000000);
      line.normTol(1.0e-12);
      line.setInitialCondition(metric, initial, -1);
      line.xFill(t_limit, false);

      std::size_t const initial_index = line.getI0();
      std::size_t const minimum_index = line.getImin();
      stored = initial_index >= minimum_index
                   ? initial_index - minimum_index + 1
                   : 0;
      if (stored < 2) {
        status = 0;
      } else {
        Gyoto::state_t initial_state(8);
        line.getCoord(initial_index, initial_state);
        constants(*metric, initial_state, initial_energy, initial_lz,
                  initial_null);

        status = 0;
        for (std::size_t index = initial_index; index > minimum_index;
             --index) {
          Gyoto::state_t left(8), right_state(8);
          line.getCoord(index, left);
          line.getCoord(index - 1, right_state);
          double f_left = left[2] - 0.5 * M_PI;
          double f_right = right_state[2] - 0.5 * M_PI;
          if (!bracketed(f_left, f_right)) continue;
          ++crossings;

          double time_left = left[0];
          double time_right = right_state[0];
          if (time_left < time_right) {
            std::swap(time_left, time_right);
            std::swap(f_left, f_right);
          }
          Gyoto::state_t root(8);
          if (std::abs(f_left) <= 2.0e-13) {
            root = left;
          } else if (std::abs(f_right) <= 2.0e-13) {
            root = right_state;
          } else {
            for (int iteration = 0; iteration < 80; ++iteration) {
              double const midpoint = 0.5 * (time_left + time_right);
              line.getCoord(midpoint, root, false);
              double const f_mid = root[2] - 0.5 * M_PI;
              if (std::abs(f_mid) <= 2.0e-14 ||
                  std::abs(time_left - time_right) <=
                      2.0e-13 * std::max(1.0, std::abs(midpoint))) {
                time_left = midpoint;
                time_right = midpoint;
                break;
              }
              if (std::signbit(f_left) != std::signbit(f_mid)) {
                time_right = midpoint;
                f_right = f_mid;
              } else {
                time_left = midpoint;
                f_left = f_mid;
              }
            }
            line.getCoord(0.5 * (time_left + time_right), root, false);
          }

          if (std::isfinite(root[1]) && root[1] > r_inner &&
              root[1] < r_outer) {
            status = 1;
            hit_t = root[0];
            hit_r = root[1];
            hit_theta = root[2];
            hit_phi = root[3];
            constants(*metric, root, hit_energy, hit_lz, hit_null);
            break;
          }
        }
      }
    } catch (std::exception const&) {
      status = -1;
    } catch (...) {
      status = -1;
    }

    std::cout << run_id << ' ' << status << ' ' << stored << ' '
              << crossings << ' ' << hit_t << ' ' << hit_r << ' '
              << hit_theta << ' ' << hit_phi << ' ' << initial_null << ' '
              << initial_frequency << ' ' << hit_null << ' '
              << initial_energy << ' ' << hit_energy << ' '
              << initial_lz << ' ' << hit_lz << '\n';
  }
  return 0;
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--binary",
        type=Path,
        help="frozen renderer executable (adjacent product/freeze manifests required)",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--gyoto-root",
        type=Path,
        default=Path("/private/tmp/gyoto-cedb8e5e77f2"),
    )
    parser.add_argument(
        "--gyoto-build",
        type=Path,
        default=Path("/private/tmp/gyoto-build-reference"),
    )
    parser.add_argument(
        "--gyoto-prefix",
        type=Path,
        default=Path("/private/tmp/gyoto-install-reference"),
    )
    parser.add_argument(
        "--xerces-prefix",
        type=Path,
        default=Path("/private/tmp/xerces-install-gyoto"),
    )
    parser.add_argument(
        "--eigen-root",
        type=Path,
        default=Path("/private/tmp/eigen-3.4.0-gyoto"),
    )
    parser.add_argument(
        "--boost-root",
        type=Path,
        default=Path("/private/tmp/boost_1_85_0"),
    )
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument("--product-timeout", type=float, default=600.0)
    parser.add_argument(
        "--expected-binary-sha256",
        help="optional predeclared lowercase SHA-256 in addition to the freeze manifest",
    )
    parser.add_argument(
        "--expected-metallib-sha256",
        help="optional predeclared lowercase SHA-256 in addition to the freeze manifest",
    )
    parser.add_argument(
        "--prepare-gyoto-only",
        action="store_true",
        help="compile and provenance-check the pinned Gyoto harness; do not execute a renderer",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="exercise binary parser/convention helpers only; no Gyoto or renderer",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return sha256_bytes(payload)


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"invalid JSON {path}: {error}") from error
    if not isinstance(value, dict):
        raise RuntimeError(f"JSON object required: {path}")
    return value


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def normalize3_f32(values: Sequence[float]) -> tuple[float, float, float]:
    lanes = [f32(value) for value in values]
    squared = f32(
        f32(f32(lanes[0] * lanes[0]) + f32(lanes[1] * lanes[1]))
        + f32(lanes[2] * lanes[2])
    )
    norm = f32(math.sqrt(squared))
    if not (norm > 0.0 and math.isfinite(norm)):
        raise ValueError("cannot normalize screen direction")
    return tuple(f32(value / norm) for value in lanes)  # type: ignore[return-value]


def screen_direction(pixel_x: int, pixel_y: int) -> tuple[float, float, float]:
    x = f32(f32(float(pixel_x) + 0.5) - f32(float(WIDTH) * 0.5))
    y = f32(f32(float(pixel_y) + 0.5) - f32(float(HEIGHT) * 0.5))
    distance = f32(
        float(WIDTH) / (2.0 * math.tan(FOV_DEGREES * math.pi / 360.0))
    )
    return normalize3_f32((x, y, -distance))


def wrapped_abs(left: float, right: float) -> float:
    return abs(math.atan2(math.sin(left - right), math.cos(left - right)))


def scaled_abs(left: float, right: float) -> float:
    return abs(left - right) / max(abs(left), abs(right), 1.0)


def kerr_isco_m(spin: float) -> float:
    a = min(max(spin, -0.999), 0.999)
    a2 = a * a
    z1 = 1.0 + (max(1.0 - a2, 0.0) ** (1.0 / 3.0)) * (
        (1.0 + a) ** (1.0 / 3.0) + (1.0 - a) ** (1.0 / 3.0)
    )
    z2 = math.sqrt(max(3.0 * a2 + z1 * z1, 0.0))
    sign = 1.0 if a >= 0.0 else -1.0
    return 3.0 + z2 - sign * math.sqrt(
        max((3.0 - z1) * (3.0 + z1 + 2.0 * z2), 0.0)
    )


def snapshot(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    stat = path.stat()
    return {
        "path": str(path),
        "bytes": stat.st_size,
        "sha256": sha256_file(path),
    }


def assert_snapshot(expected: dict[str, Any], context: str) -> None:
    actual = snapshot(Path(expected["path"]))
    if actual != expected:
        raise RuntimeError(
            f"immutable artifact changed during {context}: "
            f"expected={expected}, actual={actual}"
        )


def run_logged(
    command: Sequence[str | Path],
    *,
    stdout_path: Path,
    stderr_path: Path,
    timeout: float,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        [str(value) for value in command],
        cwd=str(ROOT),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    stderr_path.write_text(completed.stderr, encoding="utf-8")
    return completed


def validate_sha_option(value: str | None, label: str) -> None:
    if value is None:
        return
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
        raise ValueError(f"{label} must be a lowercase SHA-256")


def parse_sha256sums(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        tokens = line.split()
        if len(tokens) != 2:
            raise RuntimeError(f"{path}:{line_number}: malformed SHA256SUMS line")
        digest, name = tokens
        validate_sha_option(digest, f"{path}:{line_number}")
        if name in result:
            raise RuntimeError(f"{path}: duplicate checksum entry {name}")
        result[name] = digest
    return result


def verify_frozen_product(args: argparse.Namespace) -> dict[str, Any]:
    if args.binary is None:
        raise ValueError("--binary is required unless --self-test or --prepare-gyoto-only is used")
    binary = args.binary.expanduser().resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"renderer missing or not executable: {binary}")
    directory = binary.parent
    metallib = directory / "default.metallib"
    pair_path = directory / "renderer_product_pair_v1.json"
    freeze_path = directory / "renderer_product_manifest.json"
    sums_path = directory / "SHA256SUMS"
    for path in (metallib, pair_path, freeze_path, sums_path):
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(
                f"frozen renderer product is incomplete; missing {path}"
            )

    binary_hash = sha256_file(binary)
    metallib_hash = sha256_file(metallib)
    pair_hash = sha256_file(pair_path)
    freeze_hash = sha256_file(freeze_path)
    validate_sha_option(args.expected_binary_sha256, "--expected-binary-sha256")
    validate_sha_option(args.expected_metallib_sha256, "--expected-metallib-sha256")
    if args.expected_binary_sha256 and args.expected_binary_sha256 != binary_hash:
        raise RuntimeError("predeclared renderer SHA-256 mismatch")
    if args.expected_metallib_sha256 and args.expected_metallib_sha256 != metallib_hash:
        raise RuntimeError("predeclared metallib SHA-256 mismatch")

    sums = parse_sha256sums(sums_path)
    required_sums = {
        binary.name: binary_hash,
        "default.metallib": metallib_hash,
        "renderer_product_pair_v1.json": pair_hash,
        "renderer_product_manifest.json": freeze_hash,
    }
    if sums != required_sums:
        raise RuntimeError(
            f"frozen renderer SHA256SUMS mismatch: expected={required_sums}, observed={sums}"
        )

    pair = load_json(pair_path)
    expected_pair = {
        "schema": "blackhole-renderer-product-pair-v1",
        "executableFileName": binary.name,
        "executableSHA256": binary_hash,
        "metalLibraryFileName": "default.metallib",
        "metalLibrarySHA256": metallib_hash,
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
    }
    mismatches = {
        key: {"expected": expected, "observed": pair.get(key)}
        for key, expected in expected_pair.items()
        if pair.get(key) != expected
    }
    if mismatches:
        raise RuntimeError(f"renderer product-pair mismatch: {mismatches}")
    if not isinstance(pair.get("sourceFileCount"), int) or pair["sourceFileCount"] <= 0:
        raise RuntimeError("renderer product-pair source file count is invalid")
    validate_sha_option(pair.get("sourceAggregateSHA256"), "pair source aggregate")

    freeze = load_json(freeze_path)
    if freeze.get("schema") != "blackhole-frozen-renderer-product-v1":
        raise RuntimeError("renderer freeze-manifest schema mismatch")
    if freeze.get("status") != "FROZEN":
        raise RuntimeError("renderer product is not marked FROZEN")
    freeze_product = freeze.get("product")
    freeze_sources = freeze.get("sources")
    if not isinstance(freeze_product, dict) or not isinstance(freeze_sources, dict):
        raise RuntimeError("renderer freeze manifest lacks product/source ledgers")
    expected_freeze = {
        "binarySHA256": binary_hash,
        "metallibSHA256": metallib_hash,
        "pairManifestSHA256": pair_hash,
    }
    if any(freeze_product.get(key) != value for key, value in expected_freeze.items()):
        raise RuntimeError("renderer freeze manifest product hashes do not match bytes")
    if (
        freeze_sources.get("selection") != pair["sourceSelection"]
        or freeze_sources.get("count") != pair["sourceFileCount"]
        or freeze_sources.get("aggregateSHA256") != pair["sourceAggregateSHA256"]
    ):
        raise RuntimeError("renderer freeze source ledger differs from pair manifest")
    files = freeze_sources.get("files")
    if not isinstance(files, list) or len(files) != pair["sourceFileCount"]:
        raise RuntimeError("renderer frozen source ledger row count mismatch")
    if canonical_sha256(files) == "":
        raise AssertionError("unreachable")

    abi = subprocess.run(
        [str(binary), "--validate-packed-abi"],
        cwd=str(ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
        check=False,
    )
    if abi.returncode != 0 or "validation passed" not in abi.stdout.lower():
        raise RuntimeError("renderer packed ABI preflight failed:\n" + abi.stdout[-4000:])
    contract_query = subprocess.run(
        [str(binary), "--print-build-contract"],
        cwd=str(ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=10,
        check=False,
    )
    if contract_query.returncode != 0:
        raise RuntimeError("renderer build-contract query failed:\n" + contract_query.stdout)
    try:
        contract = json.loads(contract_query.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"renderer build contract is invalid JSON: {error}") from error
    expected_contract = {
        "schema": "blackhole-renderer-build-contract-v3",
        "packedABIValidated": True,
        "productPairManifestSHA256": pair_hash,
        "executableSHA256": binary_hash,
        "metalLibrarySHA256": metallib_hash,
        "metalMathMode": "safe-precise",
        "sourceSelection": pair["sourceSelection"],
        "sourceFileCount": pair["sourceFileCount"],
        "sourceAggregateSHA256": pair["sourceAggregateSHA256"],
    }
    contract_mismatches = {
        key: {"expected": expected, "observed": contract.get(key)}
        for key, expected in expected_contract.items()
        if contract.get(key) != expected
    }
    if contract_mismatches:
        raise RuntimeError(f"renderer build-contract mismatch: {contract_mismatches}")

    artifacts = {
        "binary": snapshot(binary),
        "metallib": snapshot(metallib),
        "pairManifest": snapshot(pair_path),
        "freezeManifest": snapshot(freeze_path),
        "sha256sums": snapshot(sums_path),
    }
    return {
        "binary": str(binary),
        "metallib": str(metallib),
        "pairManifest": pair,
        "pairManifestSHA256": pair_hash,
        "freezeManifest": freeze,
        "freezeManifestSHA256": freeze_hash,
        "buildContract": contract,
        "packedABIOutput": abi.stdout.strip(),
        "artifacts": artifacts,
    }


def assert_product_immutable(product: dict[str, Any], context: str) -> None:
    for artifact in product["artifacts"].values():
        assert_snapshot(artifact, context)


def compile_harness(
    args: argparse.Namespace, base: Any, out_dir: Path
) -> tuple[Path, list[str], Path, Path, Path]:
    source = out_dir / "gyoto_observer_slow_light_harness.cpp"
    source.write_text(HARNESS_SOURCE, encoding="utf-8")
    binary = out_dir / "gyoto_observer_slow_light_harness"
    core = base.find_core_library(args.gyoto_build, args.gyoto_prefix)
    kerr_object = (
        args.gyoto_build / "lib" / ".libs" / "libgyoto_stdplug_la-KerrBL.o"
    )
    required = (
        args.gyoto_root / "include" / "GyotoKerrBL.h",
        args.gyoto_root / "include" / "GyotoPhoton.h",
        args.gyoto_build / "include" / "GyotoConfig.h",
        args.eigen_root / "Eigen" / "Dense",
        args.boost_root / "boost" / "array.hpp",
        args.xerces_prefix / "include" / "xercesc" / "util" / "PlatformUtils.hpp",
        kerr_object,
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("missing pinned Gyoto build artifacts: " + ", ".join(missing))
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
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    (out_dir / "gyoto_harness_compile.stdout").write_text(
        completed.stdout, encoding="utf-8"
    )
    (out_dir / "gyoto_harness_compile.stderr").write_text(
        completed.stderr, encoding="utf-8"
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Gyoto slow-light harness compile failed\ncommand: "
            + shlex.join(command)
            + "\nstdout:\n"
            + completed.stdout[-4000:]
            + "\nstderr:\n"
            + completed.stderr[-4000:]
        )
    return binary, command, core, kerr_object, source


def renderer_command(
    binary: Path,
    case: BenchmarkCase,
    step_m: float,
    case_dir: Path,
) -> tuple[list[str], dict[str, Path]]:
    files = {
        "image": case_dir / "preview.png",
        "collisions": case_dir / "collisions.bin",
        # Direct-HDR worldline renders deliberately elide the collision file.
        # RenderOutputs preserves the established image-stem metadata name.
        "metadata": case_dir / "preview.collisions.bin.json",
        "schedule": case_dir / "observer_schedule.json",
        "slowLight": case_dir / "slow_light_rays.bin",
        "slowLightSidecar": case_dir / "slow_light_rays.bin.json",
        "stdout": case_dir / "renderer.stdout",
        "stderr": case_dir / "renderer.stderr",
    }
    command = [
        str(binary),
        "--width",
        str(WIDTH),
        "--height",
        str(HEIGHT),
        "--metric",
        case.metric,
        "--spin",
        f"{case.spin:.17g}",
        "--camX",
        f"{CAMERA_RS[0]:.17g}",
        "--camY",
        f"{CAMERA_RS[1]:.17g}",
        "--camZ",
        f"{CAMERA_RS[2]:.17g}",
        "--fov",
        f"{FOV_DEGREES:.17g}",
        "--roll",
        f"{ROLL_DEGREES:.17g}",
        "--rcp",
        f"{OUTER_RADIUS_RS:.17g}",
        "--bh-mass",
        f"{BLACK_HOLE_MASS_KG:.17g}",
        "--observer-worldline",
        "static",
        "--observer-start-proper-seconds",
        f"{OBSERVER_START_PROPER_SECONDS:.17g}",
        "--observer-shutter",
        "global",
        "--observer-shutter-proper-seconds",
        "0",
        "--observer-shutter-samples",
        "1",
        "--observer-transport-step-m",
        "0.05",
        "--observer-source-timing",
        "slow-light",
        "--observer-worldline-readback",
        str(files["schedule"]),
        "--observer-slow-light-readback",
        str(files["slowLight"]),
        "--presentation-mode",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
        "--background",
        "off",
        "--disk-mode",
        "thin",
        "--disk-model",
        "flow",
        "--teff-model",
        "nt",
        "--disk-mdot-edd",
        "0.1",
        "--disk-radiative-efficiency",
        "0.1",
        "--disk-orbital-boost",
        "1",
        "--disk-orbital-boost-inner",
        "1",
        "--disk-orbital-boost-outer",
        "1",
        "--disk-radial-drift",
        "0",
        "--disk-radial-drift-inner",
        "0",
        "--disk-radial-drift-outer",
        "0",
        "--disk-turbulence",
        "0",
        "--disk-turbulence-inner",
        "0",
        "--disk-turbulence-outer",
        "0",
        "--disk-returning-rad",
        "0",
        "--disk-precision-texture",
        "0",
        "--disk-precision-clouds",
        "off",
        "--disk-cloud-coverage",
        "0",
        "--disk-cloud-optical-depth",
        "0",
        "--disk-cloud-porosity",
        "0",
        "--disk-cloud-shadow",
        "0",
        "--ray-bundle",
        "off",
        "--motion-blur-samples",
        "1",
        "--taa-samples",
        "1",
        "--trace-hdr-direct",
        "on",
        "--maxSteps",
        str(MAX_STEPS),
        "--h",
        f"{step_m:.17g}",
        "--kerr-substeps",
        str(KERR_SUBSTEPS),
        "--kerr-tol",
        f"{KERR_TOLERANCE:.17g}",
        "--collisions-out",
        str(files["collisions"]),
        "--output",
        str(files["image"]),
    ]
    return command, files


def decode_records(data: bytes, width: int, height: int) -> list[dict[str, Any]]:
    stride = 48
    expected_count = width * height
    if len(data) != expected_count * stride:
        raise RuntimeError(
            f"slow-light readback size {len(data)} != {expected_count * stride}"
        )
    records: list[dict[str, Any]] = []
    for index in range(expected_count):
        values = struct.unpack_from("<8f4I", data, index * stride)
        timing = list(values[0:4])
        hit = list(values[4:8])
        indices = list(values[8:12])
        expected_x = index % width
        expected_y = index // width
        if indices[:3] != [expected_x, expected_y, 0]:
            raise RuntimeError(
                f"slow-light record {index} index mismatch: {indices[:3]}"
            )
        terminal = indices[3]
        if terminal not in PHYSICAL_TERMINALS:
            raise RuntimeError(
                f"slow-light record {index} unresolved terminal {terminal}"
            )
        if not math.isfinite(timing[0]):
            raise RuntimeError(f"slow-light record {index} non-finite t_obs")
        if terminal == 1:
            if not all(math.isfinite(value) for value in timing + hit):
                raise RuntimeError(f"slow-light hit {index} contains non-finite values")
            if not (
                timing[1] < 0.0
                and timing[3] > 0.0
                and hit[0] > 0.0
                and hit[3] > 0.0
            ):
                raise RuntimeError(f"slow-light hit {index} violates signed/source lanes")
            closure = scaled_abs(timing[2], timing[0] + timing[1])
            if closure > TOLERANCES["timing_closure_scaled"]:
                raise RuntimeError(
                    f"slow-light hit {index} timing closure {closure} exceeds tolerance"
                )
            if abs(hit[1] - 0.5 * math.pi) > 2.0e-6:
                raise RuntimeError(f"slow-light hit {index} is not equatorial")
        else:
            if timing[1:] != [0.0, 0.0, 1.0] or hit != [0.0] * 4:
                raise RuntimeError(
                    f"slow-light non-source record {index} carries source data"
                )
        records.append(
            {
                "pixelX": expected_x,
                "pixelY": expected_y,
                "sampleInRow": 0,
                "terminalStatus": terminal,
                "terminalName": TERMINAL_NAMES[terminal],
                "timing": timing,
                "hit": hit,
            }
        )
    return records


def terminal_counts(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {name: 0 for name in TERMINAL_NAMES.values()}
    for record in records:
        counts[record["terminalName"]] += 1
    return counts


def validate_product_output(
    case: BenchmarkCase,
    step_m: float,
    files: dict[str, Path],
    product: dict[str, Any],
    command: Sequence[str],
    return_code: int,
) -> dict[str, Any]:
    if return_code != 0:
        raise RuntimeError(
            f"renderer failed for {case.name} h={step_m}; see {files['stdout']}"
        )
    for key in ("image", "metadata", "schedule", "slowLight", "slowLightSidecar"):
        if not files[key].is_file():
            raise FileNotFoundError(f"renderer did not create {key}: {files[key]}")

    data = files["slowLight"].read_bytes()
    records = decode_records(data, WIDTH, HEIGHT)
    counts = terminal_counts(records)
    binary_hash = sha256_bytes(data)
    schedule = load_json(files["schedule"])
    sidecar = load_json(files["slowLightSidecar"])
    metadata = load_json(files["metadata"])
    expected_pair_hash = product["pairManifestSHA256"]
    expected_metallib_hash = product["artifacts"]["metallib"]["sha256"]

    if (
        schedule.get("schema") != "observerWorldlineMetalReadbackV1"
        or schedule.get("status") != "PASS"
        or schedule.get("sourceTiming") != "slow-light"
        or schedule.get("slowLightClaimAllowed") is not True
        or schedule.get("slowLightScientificPromotionAllowed") is not False
        or schedule.get("slowLightPeriodicFixtureEnabled") is not False
        or schedule.get("slowLightReadbackSHA256") != binary_hash
        or schedule.get("slowLightReadbackSchema")
        != "observerSlowLightRayReadbackV1"
        or schedule.get("slowLightReadbackStrideBytes") != 48
    ):
        raise RuntimeError(f"{case.name} schedule readback contract mismatch")
    schedule_pair = schedule.get("rendererProductPair")
    if not isinstance(schedule_pair, dict) or (
        schedule_pair.get("manifestSHA256") != expected_pair_hash
        or schedule_pair.get("metalLibrarySHA256") != expected_metallib_hash
    ):
        raise RuntimeError(f"{case.name} schedule product identity mismatch")
    events = schedule.get("events")
    if not isinstance(events, list) or len(events) != 1:
        raise RuntimeError(f"{case.name} expected one global-shutter event")
    event = events[0]
    required_vectors = (
        "eventBL",
        "velocityBL",
        "rightBL",
        "upBL",
        "backBL",
        "timing",
    )
    if not isinstance(event, dict) or any(
        not isinstance(event.get(name), list)
        or len(event[name]) != 4
        or not all(math.isfinite(float(value)) for value in event[name])
        for name in required_vectors
    ):
        raise RuntimeError(f"{case.name} malformed observer event")
    t_obs = float(event["eventBL"][0])
    maximum_t_obs_error = max(
        scaled_abs(float(record["timing"][0]), t_obs) for record in records
    )
    if maximum_t_obs_error > TOLERANCES["schedule_t_obs_scaled"]:
        raise RuntimeError(f"{case.name} per-ray t_obs differs from schedule")

    expected_numeric_counts = {
        str(status): counts[name] for status, name in TERMINAL_NAMES.items() if counts[name]
    }
    dimensions = sidecar.get("dimensions")
    if (
        sidecar.get("schema") != "observerSlowLightRayReadbackV1"
        or sidecar.get("version") != 1
        or sidecar.get("status") != "PASS"
        or sidecar.get("byteOrder") != "little-endian"
        or sidecar.get("recordCount") != WIDTH * HEIGHT
        or sidecar.get("recordStrideBytes") != 48
        or sidecar.get("binarySHA256") != binary_hash
        or sidecar.get("coordinateTimeUnit") != "M"
        or sidecar.get("periodicFixtureEnabled") is not False
        or sidecar.get("scientificPromotion") is not False
        or sidecar.get("fullRendererScientificPromotionAllowed") is not False
        or sidecar.get("terminalCounts") != expected_numeric_counts
        or not isinstance(dimensions, dict)
        or dimensions.get("width") != WIDTH
        or dimensions.get("height") != HEIGHT
        or dimensions.get("samplesPerRow") != 1
    ):
        raise RuntimeError(f"{case.name} slow-light sidecar contract mismatch")
    sidecar_pair = sidecar.get("rendererProductPair")
    if not isinstance(sidecar_pair, dict) or (
        sidecar_pair.get("manifestSHA256") != expected_pair_hash
        or sidecar_pair.get("metalLibrarySHA256") != expected_metallib_hash
        or sidecar_pair.get("sourceAggregateSHA256")
        != product["pairManifest"]["sourceAggregateSHA256"]
    ):
        raise RuntimeError(f"{case.name} slow-light sidecar product identity mismatch")

    worldline_counts = metadata.get("observerWorldlineTerminalCounts")
    if not isinstance(worldline_counts, dict):
        raise RuntimeError(f"{case.name} metadata lacks worldline terminal ledger")
    normalized_worldline_counts = {
        name: int(worldline_counts.get(name, 0)) for name in TERMINAL_NAMES.values()
    }
    source_contract_ok = (
        metadata.get("version") is not None
        and metadata.get("metalMathMode") == "safe-precise"
        and metadata.get("productPairManifestSHA256") == expected_pair_hash
        and metadata.get("metalLibrarySHA256") == expected_metallib_hash
        and metadata.get("rendererSourceAggregateSHA256")
        == product["pairManifest"]["sourceAggregateSHA256"]
        and metadata.get("metric") == case.metric
        and abs(float(metadata.get("spin", math.nan)) - case.spin) <= 1.0e-12
        and abs(float(metadata.get("h", math.nan)) - step_m) <= 1.0e-12
        and metadata.get("diskPhysicsModeID") == 0
        and metadata.get("metalFunctionConstantPhysicsMode") == 0
        and metadata.get("thinSurfaceGeometry") == "equatorial_zero_thickness_v1"
        and metadata.get("diskVolumeEnabled") is False
        and metadata.get("diskAtlasEnabled") is False
        and metadata.get("visibleMode") is False
        and abs(float(metadata.get("diskReturningRad", math.nan))) <= 1.0e-12
        and abs(float(metadata.get("diskPrecisionTexture", math.nan))) <= 1.0e-12
        and metadata.get("diskPrecisionClouds") is False
        and metadata.get("proceduralDiskTurbulenceEnabled") is False
        and metadata.get("proceduralPrecisionTextureEnabled") is False
        and metadata.get("proceduralCloudEnabled") is False
        and metadata.get("proceduralPCDEnabled") is False
        and metadata.get("rayBundleSSAA") is False
        and metadata.get("rayBundleJacobian") is False
        and metadata.get("backgroundMode") == "off"
        and metadata.get("realismProfile") == "physical"
        and metadata.get("observerWorldlineEnabled") is True
        and metadata.get("observerWorldlineMode") == "static"
        and metadata.get("observerShutterMode") == "global"
        and metadata.get("observerSourceTiming") == "slow-light"
        and metadata.get("observerShutterSamplesPerRow") == 1
        and metadata.get("observerSlowLightClaimAllowed") is True
        and metadata.get("observerSlowLightPeriodicFixtureEnabled") is False
        and metadata.get("observerSlowLightScientificPromotionAllowed") is False
        and metadata.get("observerSlowLightReadbackSHA256") == binary_hash
        and metadata.get("observerWorldlineTerminalLedgerComplete") is True
        and metadata.get("rayTerminalLedgerComplete") is True
        and int(metadata.get("rayTerminalConsistencyFailures", -1)) == 0
        and metadata.get("rayTerminalDiagnosticExemption") == "none"
        and normalized_worldline_counts == counts
        and sum(counts[name] for name in ("diskHit", "horizonCapture", "outerEscape"))
        == WIDTH * HEIGHT
        and all(counts[name] == 0 for name in (
            "unset", "invalidState", "stepLimit", "adaptiveRejectLimit"
        ))
    )
    if not source_contract_ok:
        raise RuntimeError(f"{case.name} metadata/source/terminal contract mismatch")

    return {
        "case": case.name,
        "metric": case.metric,
        "spin": case.spin,
        "productionStepM": step_m,
        "command": list(command),
        "returnCode": return_code,
        "files": {
            key: snapshot(path)
            for key, path in files.items()
            if path.is_file()
        },
        "event": event,
        "scheduleSHA256": schedule.get("scheduleSHA256"),
        "terminalCounts": counts,
        "diskHitCount": counts["diskHit"],
        "maximumScheduleTObsScaledError": maximum_t_obs_error,
        "metadataContractPassed": source_contract_ok,
        "records": records,
    }


def run_product_corpus(
    args: argparse.Namespace,
    product: dict[str, Any],
    out_dir: Path,
) -> dict[str, dict[float, dict[str, Any]]]:
    binary = Path(product["binary"])
    results: dict[str, dict[float, dict[str, Any]]] = {}
    for case in CASES:
        results[case.name] = {}
        for step_m in PRODUCTION_STEPS_M:
            level = "coarse" if step_m == PRODUCTION_STEPS_M[0] else "fine"
            case_dir = out_dir / "production" / case.name / level
            case_dir.mkdir(parents=True, exist_ok=False)
            assert_product_immutable(product, f"{case.name}/{level} preflight")
            command, files = renderer_command(binary, case, step_m, case_dir)
            completed = run_logged(
                command,
                stdout_path=files["stdout"],
                stderr_path=files["stderr"],
                timeout=args.product_timeout,
            )
            assert_product_immutable(product, f"{case.name}/{level} postflight")
            results[case.name][step_m] = validate_product_output(
                case, step_m, files, product, command, completed.returncode
            )
    return results


def key_for_record(record: dict[str, Any]) -> tuple[int, int, int]:
    return (
        int(record["pixelX"]),
        int(record["pixelY"]),
        int(record["sampleInRow"]),
    )


def compare_production_refinement(
    product_results: dict[str, dict[float, dict[str, Any]]]
) -> dict[str, Any]:
    by_case: dict[str, Any] = {}
    for case in CASES:
        coarse = product_results[case.name][PRODUCTION_STEPS_M[0]]
        fine = product_results[case.name][PRODUCTION_STEPS_M[1]]
        coarse_map = {key_for_record(row): row for row in coarse["records"]}
        fine_map = {key_for_record(row): row for row in fine["records"]}
        if set(coarse_map) != set(fine_map):
            raise RuntimeError(f"{case.name} product refinement key mismatch")
        status_mismatches = 0
        maxima = {
            "deltaTAbsM": 0.0,
            "tEmitAbsM": 0.0,
            "rAbsM": 0.0,
            "thetaAbsRad": 0.0,
            "phiWrappedAbsRad": 0.0,
        }
        common_hits = 0
        for key in sorted(fine_map):
            left = coarse_map[key]
            right = fine_map[key]
            if left["terminalStatus"] != right["terminalStatus"]:
                status_mismatches += 1
                continue
            if right["terminalStatus"] != 1:
                continue
            common_hits += 1
            maxima["deltaTAbsM"] = max(
                maxima["deltaTAbsM"],
                abs(left["timing"][1] - right["timing"][1]),
            )
            maxima["tEmitAbsM"] = max(
                maxima["tEmitAbsM"],
                abs(left["timing"][2] - right["timing"][2]),
            )
            maxima["rAbsM"] = max(
                maxima["rAbsM"], abs(left["hit"][0] - right["hit"][0])
            )
            maxima["thetaAbsRad"] = max(
                maxima["thetaAbsRad"], abs(left["hit"][1] - right["hit"][1])
            )
            maxima["phiWrappedAbsRad"] = max(
                maxima["phiWrappedAbsRad"],
                wrapped_abs(left["hit"][2], right["hit"][2]),
            )
        passed = (
            status_mismatches == 0
            and common_hits >= MINIMUM_DISK_HITS_PER_CASE
            and maxima["deltaTAbsM"]
            <= TOLERANCES["production_refinement_delta_t_abs_M"]
            and maxima["rAbsM"] <= TOLERANCES["production_refinement_r_abs_M"]
            and maxima["thetaAbsRad"]
            <= TOLERANCES["production_refinement_theta_abs_rad"]
            and maxima["phiWrappedAbsRad"]
            <= TOLERANCES["production_refinement_phi_wrapped_abs_rad"]
        )
        by_case[case.name] = {
            "statusMismatchCount": status_mismatches,
            "commonDiskHitCount": common_hits,
            "maxima": maxima,
            "passed": passed,
        }
    return {
        "coarseStepM": PRODUCTION_STEPS_M[0],
        "fineStepM": PRODUCTION_STEPS_M[1],
        "cases": by_case,
        "passed": all(value["passed"] for value in by_case.values()),
    }


def serialize_gyoto_row(
    run_id: str,
    case: BenchmarkCase,
    event: dict[str, Any],
    record: dict[str, Any],
    step: float,
) -> str:
    t_obs = float(event["eventBL"][0])
    signed_delay = float(record["timing"][1])
    if not signed_delay < 0.0:
        raise ValueError("Gyoto corpus requires a negative production delay")
    # This bound is not an endpoint oracle: it merely guarantees that Gyoto is
    # integrated well past the production event before independently selecting
    # the first admissible equatorial crossing.
    # Stop shortly after the alleged event instead of driving every disk ray
    # onward toward the horizon.  The >=2M margin is forty times the frozen
    # endpoint tolerance, so a materially different external event still
    # fails as a missing hit rather than being clipped into agreement.
    past_span = abs(signed_delay) + max(2.0, 0.05 * abs(signed_delay))
    t_limit = t_obs - past_span
    values: list[float] = [
        case.spin,
        kerr_isco_m(case.spin),
        OUTER_RADIUS_M,
        t_limit,
        step,
    ]
    for name in ("eventBL", "velocityBL", "rightBL", "upBL", "backBL"):
        values.extend(float(value) for value in event[name])
    values.extend(screen_direction(record["pixelX"], record["pixelY"]))
    return run_id + " " + " ".join(f"{value:.17g}" for value in values)


def build_gyoto_corpus(
    product_results: dict[str, dict[float, dict[str, Any]]]
) -> tuple[str, dict[str, dict[str, Any]]]:
    lines: list[str] = []
    lookup: dict[str, dict[str, Any]] = {}
    fine_step = PRODUCTION_STEPS_M[1]
    for case in CASES:
        result = product_results[case.name][fine_step]
        event = result["event"]
        hits = [row for row in result["records"] if row["terminalStatus"] == 1]
        if len(hits) < MINIMUM_DISK_HITS_PER_CASE:
            raise RuntimeError(
                f"{case.name} has only {len(hits)} fine production disk hits"
            )
        for record in hits:
            ray_id = (
                f"{case.name}__x{record['pixelX']:03d}"
                f"_y{record['pixelY']:03d}_s0"
            )
            for level, step in enumerate(GYOTO_STEPS):
                run_id = f"{ray_id}__g{level}"
                if run_id in lookup:
                    raise AssertionError("duplicate Gyoto run ID")
                lookup[run_id] = {
                    "case": case,
                    "event": event,
                    "record": record,
                    "rayID": ray_id,
                    "level": level,
                    "step": step,
                }
                lines.append(
                    serialize_gyoto_row(run_id, case, event, record, step)
                )
    return "\n".join(lines) + "\n", lookup


def parse_gyoto_output(
    output: str, lookup: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    parsed: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(output.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if len(tokens) != 15:
            raise RuntimeError(
                f"Gyoto harness line {line_number}: expected 15 tokens, got {len(tokens)}"
            )
        run_id = tokens[0]
        if run_id not in lookup or run_id in parsed:
            raise RuntimeError(f"Gyoto harness unexpected/duplicate run ID {run_id}")
        values = [float(token) for token in tokens[1:]]
        if not all(math.isfinite(value) for value in values):
            raise RuntimeError(f"Gyoto harness non-finite row {run_id}")
        parsed[run_id] = {
            "status": int(values[0]),
            "storedNodes": int(values[1]),
            "equatorialCrossingsExamined": int(values[2]),
            "tHitM": values[3],
            "rHitM": values[4],
            "thetaHitRad": values[5],
            "phiHitRad": values[6],
            "initialNull": values[7],
            "initialFrequency": values[8],
            "hitNull": values[9],
            "initialEnergy": values[10],
            "hitEnergy": values[11],
            "initialAngularMomentum": values[12],
            "hitAngularMomentum": values[13],
        }
    if set(parsed) != set(lookup):
        missing = sorted(set(lookup) - set(parsed))
        raise RuntimeError(f"Gyoto harness omitted {len(missing)} runs: {missing[:5]}")
    return parsed


def relative_drift(initial: float, final: float) -> float:
    return abs(final - initial) / max(abs(initial), abs(final), 1.0)


def compare_external(
    parsed: dict[str, dict[str, Any]],
    lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    grouped: dict[str, dict[int, tuple[dict[str, Any], dict[str, Any]]]] = {}
    for run_id, external in parsed.items():
        source = lookup[run_id]
        grouped.setdefault(source["rayID"], {})[source["level"]] = (
            source,
            external,
        )

    case_rows: dict[str, list[dict[str, Any]]] = {case.name: [] for case in CASES}
    global_maxima = {
        "initialNullAbs": 0.0,
        "initialFrequencyAbs": 0.0,
        "constantRelativeDrift": 0.0,
        "deltaTAbsM": 0.0,
        "tEmitAbsM": 0.0,
        "rAbsM": 0.0,
        "thetaAbsRad": 0.0,
        "phiWrappedAbsRad": 0.0,
    }
    missing_hit_count = 0
    refinement_failures = 0

    for ray_id, levels in sorted(grouped.items()):
        if set(levels) != set(range(len(GYOTO_STEPS))):
            raise RuntimeError(f"{ray_id}: incomplete Gyoto refinement levels")
        source = levels[0][0]
        outputs = [levels[index][1] for index in range(len(GYOTO_STEPS))]
        statuses = [row["status"] for row in outputs]
        if any(status != 1 for status in statuses):
            missing_hit_count += 1
            case_rows[source["case"].name].append(
                {
                    "rayID": ray_id,
                    "pixel": [
                        source["record"]["pixelX"],
                        source["record"]["pixelY"],
                    ],
                    "gyotoStatuses": statuses,
                    "passed": False,
                    "failure": "Gyoto did not find the production-admitted annulus hit at every refinement level",
                }
            )
            continue

        coarse_medium = {
            "t": abs(outputs[0]["tHitM"] - outputs[1]["tHitM"]),
            "r": abs(outputs[0]["rHitM"] - outputs[1]["rHitM"]),
            "theta": abs(outputs[0]["thetaHitRad"] - outputs[1]["thetaHitRad"]),
            "phi": wrapped_abs(outputs[0]["phiHitRad"], outputs[1]["phiHitRad"]),
        }
        medium_fine = {
            "t": abs(outputs[1]["tHitM"] - outputs[2]["tHitM"]),
            "r": abs(outputs[1]["rHitM"] - outputs[2]["rHitM"]),
            "theta": abs(outputs[1]["thetaHitRad"] - outputs[2]["thetaHitRad"]),
            "phi": wrapped_abs(outputs[1]["phiHitRad"], outputs[2]["phiHitRad"]),
        }
        refinement_passed = all(
            medium_fine[name]
            <= max(
                TOLERANCES["gyoto_refinement_ratio_slack"]
                * coarse_medium[name],
                TOLERANCES["gyoto_refinement_roundoff_plateau"],
            )
            for name in coarse_medium
        )
        if not refinement_passed:
            refinement_failures += 1

        fine = outputs[-1]
        record = source["record"]
        event = source["event"]
        product_delta = float(record["timing"][1])
        product_t_emit = float(record["timing"][2])
        gyoto_delta = fine["tHitM"] - float(event["eventBL"][0])
        errors = {
            "initialNullAbs": abs(fine["initialNull"]),
            "initialFrequencyAbs": abs(fine["initialFrequency"] - 1.0),
            "constantRelativeDrift": max(
                relative_drift(fine["initialEnergy"], fine["hitEnergy"]),
                relative_drift(
                    fine["initialAngularMomentum"],
                    fine["hitAngularMomentum"],
                ),
            ),
            "deltaTAbsM": abs(product_delta - gyoto_delta),
            "tEmitAbsM": abs(product_t_emit - fine["tHitM"]),
            "rAbsM": abs(float(record["hit"][0]) - fine["rHitM"]),
            "thetaAbsRad": abs(
                float(record["hit"][1]) - fine["thetaHitRad"]
            ),
            "phiWrappedAbsRad": wrapped_abs(
                float(record["hit"][2]), fine["phiHitRad"]
            ),
        }
        for name, value in errors.items():
            global_maxima[name] = max(global_maxima[name], value)
        tolerance_passed = (
            errors["initialNullAbs"]
            <= TOLERANCES["packed_initial_null_abs"]
            and errors["initialFrequencyAbs"]
            <= TOLERANCES["packed_initial_frequency_abs"]
            and errors["constantRelativeDrift"]
            <= TOLERANCES["gyoto_constant_relative_drift"]
            and errors["deltaTAbsM"]
            <= TOLERANCES["external_delta_t_abs_M"]
            and errors["tEmitAbsM"]
            <= TOLERANCES["external_t_emit_abs_M"]
            and errors["rAbsM"] <= TOLERANCES["external_r_abs_M"]
            and errors["thetaAbsRad"]
            <= TOLERANCES["external_theta_abs_rad"]
            and errors["phiWrappedAbsRad"]
            <= TOLERANCES["external_phi_wrapped_abs_rad"]
        )
        case_rows[source["case"].name].append(
            {
                "rayID": ray_id,
                "pixel": [record["pixelX"], record["pixelY"]],
                "nLOS": list(screen_direction(record["pixelX"], record["pixelY"])),
                "production": {
                    "tObsM": record["timing"][0],
                    "signedDeltaTRayM": product_delta,
                    "tEmitM": product_t_emit,
                    "rHitM": record["hit"][0],
                    "thetaHitRad": record["hit"][1],
                    "phiHitRad": record["hit"][2],
                },
                "gyotoFine": fine,
                "gyotoSignedDeltaTRayM": gyoto_delta,
                "gyotoRefinement": {
                    "steps": list(GYOTO_STEPS),
                    "coarseToMedium": coarse_medium,
                    "mediumToFine": medium_fine,
                    "passed": refinement_passed,
                },
                "errors": errors,
                "passed": refinement_passed and tolerance_passed,
            }
        )

    case_summary: dict[str, Any] = {}
    for case in CASES:
        rows = case_rows[case.name]
        case_summary[case.name] = {
            "productionHitCount": len(rows),
            "passedRayCount": sum(bool(row.get("passed")) for row in rows),
            "failedRayCount": sum(not bool(row.get("passed")) for row in rows),
            "passed": (
                len(rows) >= MINIMUM_DISK_HITS_PER_CASE
                and all(bool(row.get("passed")) for row in rows)
            ),
            "rays": rows,
        }
    passed = (
        missing_hit_count == 0
        and refinement_failures == 0
        and all(value["passed"] for value in case_summary.values())
    )
    return {
        "cases": case_summary,
        "maxima": global_maxima,
        "missingGyotoHitCount": missing_hit_count,
        "gyotoRefinementFailureCount": refinement_failures,
        "passed": passed,
    }


def make_reproducibility_manifest(
    args: argparse.Namespace,
    base: Any,
    harness_binary: Path,
    compile_command: Sequence[str],
    core: Path,
    kerr_object: Path,
    harness_source: Path,
    corpus_path: Path,
) -> dict[str, Any]:
    manifest = base.reproducibility_manifest(
        args,
        harness_binary,
        compile_command,
        core,
        kerr_object,
        corpus_path,
    )
    manifest["project"]["baseGyotoBenchmarkScript"] = str(
        BASE_GYOTO_BENCHMARK
    )
    manifest["project"]["baseGyotoBenchmarkScriptSHA256"] = sha256_file(
        BASE_GYOTO_BENCHMARK
    )
    manifest["project"]["benchmarkScript"] = str(Path(__file__).resolve())
    manifest["project"]["benchmarkScriptSha256"] = sha256_file(
        Path(__file__).resolve()
    )
    manifest["harness"]["source"] = str(harness_source)
    manifest["harness"]["sourceSHA256"] = sha256_file(harness_source)
    manifest["harness"]["embeddedSourceSHA256"] = sha256_bytes(
        HARNESS_SOURCE.encode("utf-8")
    )
    manifest["harness"]["publicAPIScope"] = [
        "Gyoto::Metric::KerrBL",
        "Gyoto::Photon/Worldline::setInitialCondition(dir=-1)",
        "Gyoto::Worldline::xFill/getCoord",
        "Gyoto::Metric::ScalarProd/gmunu",
    ]
    return manifest


def gate(name: str, actual: Any, expected: Any, passed: bool) -> dict[str, Any]:
    return {
        "name": name,
        "actual": actual,
        "expected": expected,
        "passed": bool(passed),
    }


def build_gates(
    product_results: dict[str, dict[float, dict[str, Any]]],
    production_refinement: dict[str, Any],
    external: dict[str, Any],
) -> list[dict[str, Any]]:
    fine_step = PRODUCTION_STEPS_M[1]
    minimum_hits = min(
        product_results[case.name][fine_step]["diskHitCount"] for case in CASES
    )
    source_contracts = all(
        product_results[case.name][step]["metadataContractPassed"]
        for case in CASES
        for step in PRODUCTION_STEPS_M
    )
    terminal_failures = sum(
        sum(
            result["terminalCounts"][name]
            for name in ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
        )
        for levels in product_results.values()
        for result in levels.values()
    )
    signed_cases = {
        product_results[case.name][fine_step]["spin"] for case in CASES
    }
    return [
        gate("frozen_corpus_case_count", len(CASES), 3, len(CASES) == 3),
        gate(
            "signed_spin_coverage",
            sorted(signed_cases),
            [-0.7, 0.0, 0.7],
            signed_cases == {-0.7, 0.0, 0.7},
        ),
        gate(
            "production_source_contracts",
            source_contracts,
            True,
            source_contracts,
        ),
        gate(
            "production_unresolved_terminals",
            terminal_failures,
            0,
            terminal_failures == 0,
        ),
        gate(
            "minimum_fine_disk_hits_per_case",
            minimum_hits,
            f">={MINIMUM_DISK_HITS_PER_CASE}",
            minimum_hits >= MINIMUM_DISK_HITS_PER_CASE,
        ),
        gate(
            "production_step_halving",
            production_refinement["passed"],
            True,
            production_refinement["passed"],
        ),
        gate(
            "gyoto_all_production_hits_recovered",
            external["missingGyotoHitCount"],
            0,
            external["missingGyotoHitCount"] == 0,
        ),
        gate(
            "gyoto_three_level_refinement",
            external["gyotoRefinementFailureCount"],
            0,
            external["gyotoRefinementFailureCount"] == 0,
        ),
        gate(
            "external_event_coordinate_tolerances",
            external["passed"],
            True,
            external["passed"],
        ),
    ]


def write_markdown(report: dict[str, Any], path: Path) -> None:
    status = "PASS" if report["scopedBenchmarkPassed"] else "FAIL"
    lines = [
        "# Production slow-light / Gyoto emission-event benchmark",
        "",
        f"Scoped result: **{status}**",
        "",
        "This result is intentionally not a full scientific-renderer promotion.",
        f"`scientificPromotionPassed={str(report['scientificPromotionPassed']).lower()}`.",
        "",
        "## Scope",
        "",
        report["claimBoundary"]["allowedClaim"],
        "",
        "Forbidden extrapolation: " + report["claimBoundary"]["forbiddenClaim"],
        "",
        "## Gates",
        "",
        "| Gate | Actual | Expected | Result |",
        "|---|---:|---:|---:|",
    ]
    for row in report["gates"]:
        lines.append(
            f"| {row['name']} | `{row['actual']}` | `{row['expected']}` | "
            f"{'PASS' if row['passed'] else 'FAIL'} |"
        )
    lines.extend(
        [
            "",
            "## Maximum external errors",
            "",
            "| Quantity | Maximum |",
            "|---|---:|",
        ]
    )
    for name, value in report["externalComparison"]["maxima"].items():
        lines.append(f"| {name} | {value:.9e} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def self_test() -> None:
    timing0 = (3.0, -2.0, 1.0, 1.0)
    hit0 = (8.0, f32(0.5 * math.pi), 0.25, 1.2)
    timing1 = (3.0, 0.0, 0.0, 1.0)
    hit1 = (0.0, 0.0, 0.0, 0.0)
    payload = struct.pack("<8f4I", *(timing0 + hit0), 0, 0, 0, 1)
    payload += struct.pack("<8f4I", *(timing1 + hit1), 1, 0, 0, 3)
    rows = decode_records(payload, 2, 1)
    if rows[0]["terminalName"] != "diskHit" or rows[1]["terminalName"] != "outerEscape":
        raise AssertionError("readback terminal parser self-test failed")
    for x in range(WIDTH):
        for y in range(HEIGHT):
            direction = screen_direction(x, y)
            if abs(math.sqrt(sum(value * value for value in direction)) - 1.0) > 2.0e-6:
                raise AssertionError("screen direction normalization self-test failed")
    if not (kerr_isco_m(+0.7) < kerr_isco_m(0.0) < kerr_isco_m(-0.7)):
        raise AssertionError("signed ISCO convention self-test failed")
    if wrapped_abs(math.pi - 0.1, -math.pi + 0.1) > 0.2000000001:
        raise AssertionError("wrapped azimuth self-test failed")


def prepare_gyoto_only(
    args: argparse.Namespace, base: Any, out_dir: Path
) -> dict[str, Any]:
    harness_binary, command, core, kerr_object, harness_source = compile_harness(
        args, base, out_dir
    )
    corpus = out_dir / "gyoto_prepare_only_corpus.txt"
    corpus.write_text(
        "# no renderer executed; harness compile/provenance preparation only\n",
        encoding="utf-8",
    )
    manifest = make_reproducibility_manifest(
        args,
        base,
        harness_binary,
        command,
        core,
        kerr_object,
        harness_source,
        corpus,
    )
    report = {
        "schema": "gargantua.observer-slow-light-gyoto-preparation.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PREPARED",
        "rendererExecuted": False,
        "gyotoTrajectoryExecuted": False,
        "scientificPromotionPassed": False,
        "manifest": manifest,
    }
    write_json(out_dir / "observer_slow_light_gyoto_preparation.json", report)
    return report


def run_benchmark(args: argparse.Namespace) -> dict[str, Any]:
    args.out_dir = args.out_dir.expanduser().resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = load_module(BASE_GYOTO_BENCHMARK, "observer_event_gyoto_base")

    harness_binary, compile_command, core, kerr_object, harness_source = (
        compile_harness(args, base, args.out_dir)
    )
    product = verify_frozen_product(args)
    assert_product_immutable(product, "full benchmark preflight")

    product_results = run_product_corpus(args, product, args.out_dir)
    production_refinement = compare_production_refinement(product_results)
    corpus_text, lookup = build_gyoto_corpus(product_results)
    corpus_path = args.out_dir / "observer_slow_light_gyoto_corpus.txt"
    corpus_path.write_text(corpus_text, encoding="utf-8")

    gyoto_stdout = args.out_dir / "gyoto_harness.stdout"
    gyoto_stderr = args.out_dir / "gyoto_harness.stderr"
    completed = run_logged(
        [harness_binary],
        stdout_path=gyoto_stdout,
        stderr_path=gyoto_stderr,
        timeout=max(args.product_timeout, 900.0),
        input_text=corpus_text,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Gyoto harness failed ({completed.returncode}); see {gyoto_stderr}"
        )
    parsed = parse_gyoto_output(completed.stdout, lookup)
    external = compare_external(parsed, lookup)
    assert_product_immutable(product, "full benchmark postflight")

    manifest = make_reproducibility_manifest(
        args,
        base,
        harness_binary,
        compile_command,
        core,
        kerr_object,
        harness_source,
        corpus_path,
    )
    manifest["rendererProduct"] = product
    manifest["runtime"] = {
        "python": sys.version,
        "pythonExecutable": sys.executable,
        "platform": platform.platform(),
    }
    gates = build_gates(product_results, production_refinement, external)
    scoped_passed = all(row["passed"] for row in gates)

    # Keep the main report compact enough to audit.  Raw production records are
    # already hash-bound binary artifacts; include only their per-level summary.
    product_summary: dict[str, Any] = {}
    for case in CASES:
        product_summary[case.name] = {}
        for step in PRODUCTION_STEPS_M:
            result = product_results[case.name][step]
            product_summary[case.name][str(step)] = {
                key: value
                for key, value in result.items()
                if key != "records"
            }

    report = {
        "schema": "gargantua.observer-slow-light-gyoto-benchmark.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "claimBoundary": {
            "externalGyotoCodeExecuted": True,
            "productionSwiftMetalExecuted": True,
            "signedCoordinateTimeCompared": True,
            "firstAdmissibleThinDiskEventCompared": True,
            "productionHitMaskCompletenessCompared": False,
            "imageRadianceCompared": False,
            "allowedClaim": (
                "Scoped external agreement of production-admitted signed "
                "slow-light emission time and first Page--Thorne razor-thin "
                "disk-hit BL event for the frozen Schwarzschild and signed-"
                "Kerr raster corpus."
            ),
            "forbiddenClaim": (
                "No promotion of arbitrary source time dependence, missed-hit "
                "completeness, returning radiation, volume/GRMHD transfer, "
                "flux/spectrum/polarization, camera interpretation, horizon "
                "terminals, or full-renderer scientific correctness."
            ),
        },
        "conventions": {
            "units": "G=c=M=1",
            "signature": "(-,+,+,+)",
            "coordinates": "Boyer-Lindquist (t,r,theta,phi)",
            "screenDirection": (
                "n_LOS=normalize(float32(x+0.5-W/2, y+0.5-H/2, "
                "-float32(W/(2*tan(FOV/2)))))"
            ),
            "productionBackwardTangent": "q=-u_obs+n_right*right+n_up*up+n_back*back",
            "gyotoFuturePhoton": "k=-q=u_obs-n_right*right-n_up*up-n_back*back",
            "gyotoIntegrationDirection": -1,
            "signedTime": (
                "Delta t_ray=t_hit-t_obs<0; t_emit=t_obs+Delta t_ray; "
                "absolute value is forbidden"
            ),
            "diskSupport": (
                "strict r_ISCO(spin)<r<2*rcp in M; first equatorial "
                "crossing inside support"
            ),
            "phiComparison": "atan2(sin(delta_phi),cos(delta_phi)) absolute value",
        },
        "frozenCorpus": {
            "width": WIDTH,
            "height": HEIGHT,
            "fovDegrees": FOV_DEGREES,
            "cameraRs": list(CAMERA_RS),
            "rollDegrees": ROLL_DEGREES,
            "outerRadiusRs": OUTER_RADIUS_RS,
            "outerRadiusM": OUTER_RADIUS_M,
            "blackHoleMassKg": BLACK_HOLE_MASS_KG,
            "observerStartProperSeconds": OBSERVER_START_PROPER_SECONDS,
            "productionStepsM": list(PRODUCTION_STEPS_M),
            "gyotoSteps": list(GYOTO_STEPS),
            "cases": [
                {
                    "name": case.name,
                    "metric": case.metric,
                    "spin": case.spin,
                    "innerRadiusM": kerr_isco_m(case.spin),
                }
                for case in CASES
            ],
            "corpusSHA256": sha256_file(corpus_path),
            "corpusRowCount": len(lookup),
            "selection": (
                "all fine-production diskHit records; no post-hoc ray "
                "selection or threshold adjustment"
            ),
            "externalIntegrationBound": (
                "t_limit=t_emit_product-max(2M,0.05*abs(product Delta t)); "
                "bound only, never used as the Gyoto event coordinate"
            ),
        },
        "tolerances": TOLERANCES,
        "productRuns": product_summary,
        "productionRefinement": production_refinement,
        "externalComparison": external,
        "gates": gates,
        "scopedBenchmarkPassed": scoped_passed,
        # A scoped endpoint benchmark cannot logically promote the entire code.
        "scientificPromotionPassed": False,
        "manifest": manifest,
    }
    report_path = args.out_dir / "observer_slow_light_gyoto_benchmark.json"
    write_json(report_path, report)
    write_markdown(
        report, args.out_dir / "observer_slow_light_gyoto_benchmark.md"
    )
    return report


def main() -> int:
    args = parse_args()
    if args.self_test:
        self_test()
        if not args.quiet:
            print("[PASS] slow-light Gyoto benchmark helper self-test")
        return 0

    args.out_dir = args.out_dir.expanduser().resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    try:
        base = load_module(BASE_GYOTO_BENCHMARK, "observer_event_gyoto_base")
        if args.prepare_gyoto_only:
            report = prepare_gyoto_only(args, base, args.out_dir)
            if not args.quiet:
                print(
                    "[PREPARED] pinned Gyoto slow-light harness; "
                    "renderer was not executed"
                )
                print(
                    "  report:",
                    args.out_dir
                    / "observer_slow_light_gyoto_preparation.json",
                )
            return 0
        if args.binary is None:
            raise ValueError(
                "--binary is required for the full benchmark; use "
                "--prepare-gyoto-only to avoid renderer execution"
            )
        report = run_benchmark(args)
    except Exception as error:
        failure = {
            "schema": "gargantua.observer-slow-light-gyoto-failure.v1",
            "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "status": "FAIL_CLOSED",
            "errorType": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
            "scientificPromotionPassed": False,
        }
        write_json(
            args.out_dir / "observer_slow_light_gyoto_failure.json", failure
        )
        print(f"[FAIL-CLOSED] {error}", file=sys.stderr)
        return 2

    if not args.quiet:
        status = "PASS" if report["scopedBenchmarkPassed"] else "FAIL"
        print(
            f"[{status}] production slow-light / pinned Gyoto event benchmark"
        )
        print(
            "  report:",
            args.out_dir / "observer_slow_light_gyoto_benchmark.json",
        )
        print(
            "  scientificPromotionPassed=false "
            "(scope intentionally remains narrow)"
        )
        for row in report["gates"]:
            print(
                f"  [{'PASS' if row['passed'] else 'FAIL'}] "
                f"{row['name']}: {row['actual']} expected {row['expected']}"
            )
    return 0 if report["scopedBenchmarkPassed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
