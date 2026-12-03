#!/usr/bin/env python3
"""Compare renderer-reachable outgoing-KS primary rays with pinned Blacklight.

This benchmark consumes an *already rendered* CollisionInfo64 terminal map and
its JSON metadata.  It never launches the renderer.  TerminalV2 records the
exact binary32 ``(X^mu,P_mu)`` launch state consumed by the production GPU.
A deterministic subset of those states is independently reconstructed from
the observer contract as a launch audit, but pristine Blacklight is always
initialized from the production readback itself in the candidate's exact

    physical outgoing KS -> T'=-U, a'=-a

relabeling, and integrated with the metric/RHS functions compiled directly
from pristine, hash-pinned Blacklight source.

This establishes an exact same-canonical-state launch comparison at binary32
precision.  It still cannot promote the integrator: Blacklight uses the same
initial state but a harness-owned fixed-step controller, while the production
event certificate covers only its represented binary32 cubic-Hermite segment,
not the unknown continuum geodesic.

The Blacklight harness owns only fixed-step DP5 orchestration, checkpoint
serialization, and radial event bisection.  Radius, metric, Hamiltonian RHS,
and every DP5 node derivative come from linked Blacklight code.  No null-shell
projection or Carter-momentum reconstruction is used.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import struct
import sys
from types import ModuleType
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
BASE_SCRIPT = ROOT / "scripts" / "benchmark_kerr_ks_blacklight.py"
DEFAULT_OUT_DIR = Path("/private/tmp/bh_kerr_ks_primary_candidate_blacklight")
DEFAULT_ARCHIVE = Path("/private/tmp/bh_rt_ext_scout/blacklight.tar.gz")

PAIR_NAME = "renderer_product_pair_v1.json"
FROZEN_NAME = "renderer_product_manifest.json"
SUMS_NAME = "SHA256SUMS"
COLLISION64 = struct.Struct("<IffI4f4f4f")

TERMINAL_NAMES = {
    0: "unset",
    1: "diskHit",
    2: "horizonCapture",
    3: "outerEscape",
    4: "invalidState",
    5: "stepLimit",
    6: "adaptiveRejectLimit",
}
PHYSICAL_TERMINALS = {2, 3}

CANDIDATE_CHART = "physical-outgoing-cartesian-KS-via-Tprime=-U,aprime=-a"
CANDIDATE_KERNEL = "renderBHKSCartesianPrimaryCandidateGlobal"
CANDIDATE_SCHEMA = "KSPrimaryCandidateTerminalV2"
CANDIDATE_EVENT_POLICY = (
    "outward-binary32-interval-Hermite-control-hull-Kerr-radius-and-"
    "surface-derivative-monotone-dyadic-depth20-constant-storage-"
    "horizon-escape-v1;"
    "fresh-K-aware-direct-fractional-DP5-refine32;"
    "retry-half-step-on-ambiguous;not-continuum-certified"
)
CANDIDATE_CERTIFICATE_SCOPE = (
    "represented-binary32-cubic-Hermite-position-interpolant-only;"
    "not-continuum-geodesic"
)
CANDIDATE_FAST_NO_EVENT_PROOF = (
    "outward-binary32-interval-Hermite-control-AABB-Kerr-radius-and-"
    "surface-hull-v1"
)
CANDIDATE_EVENT_FALLBACK = (
    "global-strict-surface-derivative-interval-single-dyadic-child-"
    "depth20-v1"
)

# Fixed before observing comparison results.  The camera-state bounds allow
# binary32 reconstruction noise; Blacklight integration bounds are binary64.
THRESHOLDS: dict[str, float] = {
    "cameraDirectionLInf": 3.0e-6,
    "initialStateReconstructionScaledAbs": 3.0e-6,
    "initialPtReadbackScaledAbs": 8.0e-6,
    "initialTwoHNormalized": 3.0e-5,
    "productionHorizonRadiusAbsM": 2.0e-5,
    "productionEscapeRadiusRelative": 1.2e-6,
    "productionInvariantCapSlack": 2.0e-7,
    "productionEmbeddedErrorLimit": 1.000002,
    "externalEventRadiusAbsM": 2.0e-10,
    "externalMaxTwoHDriftNormalized": 2.0e-9,
    "externalMaxPtDriftScaled": 2.0e-13,
    "externalMaxPphiDriftScaled": 2.0e-8,
    "stepHalvingEventLambdaAbs": 2.0e-6,
}

# This block is inserted into the already audited pinned-Blacklight harness.
# It deliberately contains no Kerr metric or Hamiltonian formula.
PRIMARY_COMMAND_SOURCE = r'''
    } else if (command == "PRIMARY") {
      double r_plus = 0.0;
      double r_escape = 0.0;
      double h = 0.0;
      int max_steps = 0;
      int checkpoint_stride = 0;
      if (!(input >> r_plus >> r_escape >> h >> max_steps
                  >> checkpoint_stride)
          || !(r_plus > 0.0) || !(r_escape > r_plus)
          || !(h > 0.0) || max_steps <= 0 || checkpoint_stride <= 0)
        throw std::runtime_error("bad PRIMARY");
      const State initial = read_state(input);
      State state = initial;
      const double initial_pt = initial[4];
      const double initial_pphi = p_phi(initial);
      const double initial_two_h = two_h(geodesic, initial);
      double initial_momentum_scale = 0.0;
      for (int component = 4; component < 8; ++component)
        initial_momentum_scale +=
            initial[static_cast<std::size_t>(component)]
            * initial[static_cast<std::size_t>(component)];
      if (!(initial_momentum_scale > 0.0)
          || !std::isfinite(initial_momentum_scale)
          || !std::isfinite(initial_two_h))
        throw std::runtime_error("invalid PRIMARY launch invariant");
      double lambda = 0.0;
      double max_two_h_normalized = 0.0;
      double max_pt_drift_scaled = 0.0;
      double max_pphi_drift_scaled = 0.0;
      int checkpoint_count = 0;

      auto update_invariants = [&](const State &sample) {
        max_two_h_normalized = std::max(
            max_two_h_normalized,
            std::abs(two_h(geodesic, sample) - initial_two_h)
                / initial_momentum_scale);
        max_pt_drift_scaled = std::max(
            max_pt_drift_scaled, std::abs(sample[4] - initial_pt)
                / (1.0 + std::abs(initial_pt)));
        max_pphi_drift_scaled = std::max(
            max_pphi_drift_scaled,
            std::abs(p_phi(sample) - initial_pphi)
                / (1.0 + std::abs(initial_pphi)));
      };
      auto emit_checkpoint = [&](int index, const State &sample) {
        output << "PCHECK\t" << id << '\t' << index << '\t' << lambda
            << '\t' << radius(geodesic, sample)
            << '\t' << two_h(geodesic, sample)
            << '\t' << sample[4] << '\t' << p_phi(sample);
        write_state(output, sample);
        output << '\n';
        ++checkpoint_count;
      };

      update_invariants(state);
      emit_checkpoint(0, state);
      bool found = false;
      int terminal_class = 0;
      int terminal_step = 0;
      double root_lambda = 0.0;
      double root_radius_residual = 0.0;
      State terminal_state = state;

      for (int step_index = 0; step_index < max_steps; ++step_index) {
        const State next = dp5(geodesic, state, h);
        update_invariants(next);
        const double radius_state = radius(geodesic, state);
        const double radius_next = radius(geodesic, next);
        const bool crosses_horizon =
            radius_state > r_plus && radius_next <= r_plus;
        const bool crosses_escape =
            radius_state < r_escape && radius_next >= r_escape;

        if (crosses_horizon || crosses_escape) {
          found = true;
          terminal_class = crosses_horizon ? 2 : 3;
          terminal_step = step_index + 1;
          const double target = crosses_horizon ? r_plus : r_escape;
          double lo = 0.0;
          double hi = h;
          for (int iteration = 0; iteration < 80
               && hi - lo > 1.0e-13; ++iteration) {
            const double mid = 0.5 * (lo + hi);
            const State middle = dp5(geodesic, state, mid);
            const double f_mid = radius(geodesic, middle) - target;
            if ((crosses_horizon && f_mid > 0.0)
                || (crosses_escape && f_mid < 0.0))
              lo = mid;
            else
              hi = mid;
          }
          const double root_fraction = 0.5 * (lo + hi);
          terminal_state = dp5(geodesic, state, root_fraction);
          root_lambda = lambda + root_fraction;
          root_radius_residual =
              std::abs(radius(geodesic, terminal_state) - target);
          update_invariants(terminal_state);
          lambda = root_lambda;
          emit_checkpoint(terminal_step, terminal_state);
          break;
        }

        state = next;
        lambda += h;
        if ((step_index + 1) % checkpoint_stride == 0)
          emit_checkpoint(step_index + 1, state);
      }

      if (!found) {
        terminal_state = state;
        root_lambda = lambda;
        emit_checkpoint(max_steps, terminal_state);
      }
      output << "PTERM\t" << id << '\t' << (found ? 1 : 0)
          << '\t' << terminal_class << '\t' << terminal_step
          << '\t' << root_lambda
          << '\t' << radius(geodesic, terminal_state)
          << '\t' << root_radius_residual
          << '\t' << two_h(geodesic, terminal_state)
          << '\t' << terminal_state[4]
          << '\t' << p_phi(terminal_state)
          << '\t' << max_two_h_normalized
          << '\t' << max_pt_drift_scaled
          << '\t' << max_pphi_drift_scaled
          << '\t' << checkpoint_count;
      write_state(output, terminal_state);
      output << '\n';
'''


class BenchmarkBlocked(RuntimeError):
    """Actual source-backed comparison could not be established."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--binary",
        type=Path,
        required=True,
        help="Blackhole executable inside a frozen Release product directory",
    )
    parser.add_argument(
        "--collisions",
        type=Path,
        required=True,
        help="CollisionInfo64 terminal map produced by that frozen executable",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        help="render metadata JSON; defaults to <collisions>.json",
    )
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--image", help="override the pinned Blacklight image name")
    parser.add_argument("--max-rays", type=int, default=16)
    parser.add_argument("--fixed-step", type=float, default=0.01)
    parser.add_argument("--max-steps", type=int, default=50000)
    parser.add_argument("--checkpoint-stride", type=int, default=128)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BenchmarkBlocked(f"could not load JSON {path}: {error}") from error
    if not isinstance(payload, dict):
        raise BenchmarkBlocked(f"JSON root is not an object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def load_base() -> ModuleType:
    if not BASE_SCRIPT.is_file():
        raise BenchmarkBlocked(f"missing base Blacklight benchmark: {BASE_SCRIPT}")
    spec = importlib.util.spec_from_file_location("bh_blacklight_base", BASE_SCRIPT)
    if spec is None or spec.loader is None:
        raise BenchmarkBlocked("could not load base Blacklight benchmark")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    required = (
        "inspect_image",
        "package_inventory",
        "safe_extract",
        "verify_sources",
        "build_blacklight",
        "symbol_attestation",
        "docker_mount",
        "run",
        "HARNESS_SOURCE",
        "BLACKLIGHT_IMAGE",
        "BLACKLIGHT_IMAGE_ID",
        "BLACKLIGHT_COMMIT",
        "BLACKLIGHT_ARCHIVE_SHA256",
        "BLACKLIGHT_EXECUTABLE_SHA256",
        "PINNED_SOURCE_HASHES",
        "EXPECTED_PACKAGES",
    )
    missing = [name for name in required if not hasattr(module, name)]
    if missing:
        raise BenchmarkBlocked(f"base Blacklight API is missing: {missing}")
    return module


def parse_sums(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if match is None or match.group(2) in rows:
            raise BenchmarkBlocked(f"malformed frozen checksum row: {line!r}")
        rows[match.group(2)] = match.group(1)
    return rows


def verify_product(binary_arg: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    binary = binary_arg.expanduser().resolve()
    directory = binary.parent
    metallib = directory / "default.metallib"
    pair_path = directory / PAIR_NAME
    frozen_path = directory / FROZEN_NAME
    sums_path = directory / SUMS_NAME
    required = (binary, metallib, pair_path, frozen_path, sums_path)
    if binary.name != "Blackhole":
        raise BenchmarkBlocked("--binary must name Blackhole")
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise BenchmarkBlocked(f"frozen product is incomplete: {missing}")

    pair = load_json(pair_path)
    frozen = load_json(frozen_path)
    sums = parse_sums(sums_path)
    observed = {
        "Blackhole": sha256(binary),
        "default.metallib": sha256(metallib),
        PAIR_NAME: sha256(pair_path),
        FROZEN_NAME: sha256(frozen_path),
    }
    if sums != observed:
        raise BenchmarkBlocked(
            f"frozen SHA256SUMS mismatch: observed={observed!r}, sums={sums!r}"
        )
    if frozen.get("schema") != "blackhole-frozen-renderer-product-v1":
        raise BenchmarkBlocked("unexpected frozen-product schema")
    product = frozen.get("product")
    if not isinstance(product, dict):
        raise BenchmarkBlocked("frozen manifest has no product object")
    expected_product = {
        "binarySHA256": observed["Blackhole"],
        "metallibSHA256": observed["default.metallib"],
        "pairManifestSHA256": observed[PAIR_NAME],
    }
    if any(product.get(key) != value for key, value in expected_product.items()):
        raise BenchmarkBlocked("frozen product hash binding is inconsistent")
    if (
        pair.get("schema") != "blackhole-renderer-product-pair-v1"
        or pair.get("executableSHA256") != observed["Blackhole"]
        or pair.get("metalLibrarySHA256") != observed["default.metallib"]
        or pair.get("metalMathMode") != "safe-precise"
    ):
        raise BenchmarkBlocked("renderer product-pair contract mismatch")
    if metadata.get("productPairManifestSHA256") != observed[PAIR_NAME]:
        raise BenchmarkBlocked(
            "render metadata is not bound to the supplied frozen pair manifest"
        )
    if metadata.get("metalLibrarySHA256") != observed["default.metallib"]:
        raise BenchmarkBlocked(
            "render metadata is not bound to the supplied frozen metallib"
        )
    if metadata.get("rendererSourceAggregateSHA256") != pair.get(
        "sourceAggregateSHA256"
    ):
        raise BenchmarkBlocked(
            "render metadata source aggregate differs from frozen product"
        )
    return {
        "directory": str(directory),
        "binary": str(binary),
        "binarySHA256": observed["Blackhole"],
        "metallib": str(metallib),
        "metallibSHA256": observed["default.metallib"],
        "pairManifest": str(pair_path),
        "pairManifestSHA256": observed[PAIR_NAME],
        "frozenManifest": str(frozen_path),
        "frozenManifestSHA256": observed[FROZEN_NAME],
        "productID": frozen.get("productID"),
        "sourceAggregateSHA256": pair.get("sourceAggregateSHA256"),
        "sourceFileCount": pair.get("sourceFileCount"),
        "metalMathMode": pair.get("metalMathMode"),
    }


def require_number(payload: dict[str, Any], key: str) -> float:
    value = payload.get(key)
    if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise BenchmarkBlocked(f"metadata {key!r} is not a finite number")
    return float(value)


def require_vector(
    payload: dict[str, Any], key: str, length: int = 4
) -> tuple[float, ...]:
    value = payload.get(key)
    if (
        not isinstance(value, list)
        or len(value) != length
        or any(
            not isinstance(item, (int, float))
            or not math.isfinite(float(item))
            for item in value
        )
    ):
        raise BenchmarkBlocked(f"metadata {key!r} is not a finite {length}-vector")
    return tuple(float(item) for item in value)


def verify_candidate_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    width = int(require_number(metadata, "width"))
    height = int(require_number(metadata, "height"))
    requested_spin = require_number(metadata, "spin")
    packed_spin = require_number(metadata, "observerSpinScale")
    if width <= 0 or height <= 0:
        raise BenchmarkBlocked("render dimensions are not positive")
    if (
        not abs(packed_spin) < 1.0
        or abs(packed_spin - requested_spin)
        > 64.0 * 1.1920928955078125e-7 * max(1.0, abs(requested_spin))
    ):
        raise BenchmarkBlocked(
            "packed observer spin is inconsistent with requested render spin"
        )
    requirements = {
        "metric": metadata.get("metric") == "kerr",
        "candidateEnabled": metadata.get("ksPrimaryCandidateEnabled") is True,
        "integrator": metadata.get("geodesicIntegrator")
        == "cartesian-ks-candidate",
        "coordinateChart": metadata.get("ksPrimaryCandidateCoordinateChart")
        == CANDIDATE_CHART,
        "diagnosticSchema": metadata.get("ksPrimaryCandidateDiagnosticSchema")
        == CANDIDATE_SCHEMA,
        "exactInitialCanonicalStateReadback": metadata.get(
            "ksPrimaryCandidateExactInitialCanonicalStateReadback"
        )
        is True,
        "collisionKernel": metadata.get("metalCollisionTraceKernelName")
        == CANDIDATE_KERNEL,
        "executionKernel": metadata.get("metalTraceExecutionKernelName")
        == CANDIDATE_KERNEL,
        "eventPolicy": metadata.get("ksPrimaryCandidateEventPolicy")
        == CANDIDATE_EVENT_POLICY,
        "eventCertificateContract": (
            metadata.get("ksPrimaryCandidateEventCertificateScope")
            == CANDIDATE_CERTIFICATE_SCOPE
            and int(metadata.get(
                "ksPrimaryCandidateEventCertificateEnabledMask", -1
            )) == 3
            and metadata.get(
                "ksPrimaryCandidateEventCertificateFastNoEventProof"
            ) == CANDIDATE_FAST_NO_EVENT_PROOF
            and metadata.get(
                "ksPrimaryCandidateEventCertificateFallback"
            ) == CANDIDATE_EVENT_FALLBACK
            and metadata.get(
                "ksPrimaryCandidateEventCertificateConstantStorage"
            ) is True
            and int(metadata.get(
                "ksPrimaryCandidateEventCertificateTargetDepth", -1
            )) == 20
            and int(metadata.get(
                "ksPrimaryCandidateEventCertificateMaximumDepth", -1
            )) == 20
            and int(metadata.get(
                "ksPrimaryCandidateEventCertificateNodeBudget", -1
            )) == 0
            and int(metadata.get(
                "ksPrimaryCandidateEventCertificateStackBudget", -1
            )) == 0
            and int(metadata.get(
                "ksPrimaryCandidateEventDirectRefinementIterations", -1
            )) == 32
        ),
        "safePrecise": metadata.get("metalMathMode") == "safe-precise",
        "collision64": int(require_number(metadata, "collisionStride")) == 64,
        "fullResolutionCollisionMap": int(
            require_number(metadata, "outputWidth")
        )
        == width
        and int(require_number(metadata, "outputHeight")) == height
        and int(require_number(metadata, "downsample")) == 1
        and int(require_number(metadata, "rayTerminalExpectedRays"))
        == width * height,
        "sourceFree": metadata.get("diskAtlasEnabled") is False
        and metadata.get("diskVolumeEnabled") is False
        and int(require_number(metadata, "diskRTSteps")) == 0,
        "noRayBundle": metadata.get("rayBundleSSAA") is False
        and metadata.get("rayBundleJacobian") is False,
        "singleCenteredSample": int(require_number(metadata, "motionBlurSamples"))
        == 1,
        "staticObservationEvent": metadata.get("observerWorldlineEnabled") is False,
        "noScientificPromotion": metadata.get(
            "ksPrimaryCandidateScientificPromotionAllowed"
        )
        is False,
    }
    failed = [name for name, value in requirements.items() if not value]
    if failed:
        raise BenchmarkBlocked(f"candidate metadata contract failed: {failed}")
    return {
        "checks": requirements,
        "width": width,
        "height": height,
        # Metal evolves PackedParams.spin and ObserverStateV1.scales.y, both
        # binary32.  The requested CLI spin may retain a different binary64
        # spelling in metadata, so external integration must use this packed
        # value.
        "spin": packed_spin,
        "requestedSpin": requested_spin,
        "eventBL": require_vector(metadata, "observerEventBL"),
        "uBL": require_vector(metadata, "observerFourVelocityBL"),
        "rightBL": require_vector(metadata, "observerTetradRightBL"),
        "upBL": require_vector(metadata, "observerTetradUpBL"),
        "backBL": require_vector(metadata, "observerTetradBackBL"),
    }


def read_collisions(
    path: Path, width: int, height: int
) -> list[dict[str, Any]]:
    if not path.is_file():
        raise BenchmarkBlocked(f"collision map is missing: {path}")
    payload = path.read_bytes()
    expected = width * height * COLLISION64.size
    if len(payload) != expected:
        raise BenchmarkBlocked(
            f"collision size {len(payload)} != expected {expected}"
        )
    rows: list[dict[str, Any]] = []
    for index in range(width * height):
        fields = COLLISION64.unpack_from(payload, index * COLLISION64.size)
        floats = tuple(float(value) for value in fields[1:3] + fields[4:])
        if not all(math.isfinite(value) for value in floats):
            raise BenchmarkBlocked(f"collision {index} contains a non-finite value")
        terminal = int(fields[3])
        if terminal not in TERMINAL_NAMES:
            raise BenchmarkBlocked(f"collision {index} has terminal {terminal}")
        rows.append(
            {
                "index": index,
                "x": index % width,
                "y": index // width,
                "hit": int(fields[0]),
                "ct": float(fields[1]),
                "T": float(fields[2]),
                "terminal": terminal,
                "vDisk": tuple(float(value) for value in fields[4:8]),
                "direct": tuple(float(value) for value in fields[8:12]),
                "noise": float(fields[12]),
                "emitR": float(fields[13]),
                "emitPhi": float(fields[14]),
                "emitZ": float(fields[15]),
            }
        )
    return rows


def terminal_counts(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {name: 0 for name in TERMINAL_NAMES.values()}
    for row in rows:
        counts[TERMINAL_NAMES[row["terminal"]]] += 1
    return counts


def select_pixels(
    rows: list[dict[str, Any]], width: int, height: int, maximum: int
) -> list[dict[str, Any]]:
    if maximum < 2:
        raise BenchmarkBlocked("--max-rays must be at least 2")
    by_index = {row["index"]: row for row in rows}
    candidates: list[int] = []

    def add(index: int) -> None:
        row = by_index.get(index)
        if (
            row is not None
            and row["terminal"] in PHYSICAL_TERMINALS
            and row["hit"] == 0
            and index not in candidates
        ):
            candidates.append(index)

    # First bind representative rays to intuitive image locations.
    for x, y in (
        (width // 2, height // 2),
        ((width - 1) // 2, (height - 1) // 2),
        (0, 0),
        (width - 1, 0),
        (0, height - 1),
        (width - 1, height - 1),
        (width // 4, height // 2),
        (3 * width // 4, height // 2),
    ):
        add(y * width + x)

    # Shadow/escape adjacency is more discriminating than arbitrary corners.
    for row in rows:
        index = row["index"]
        x, y = row["x"], row["y"]
        for neighbor in (
            index + 1 if x + 1 < width else -1,
            index + width if y + 1 < height else -1,
        ):
            other = by_index.get(neighbor)
            if (
                other is not None
                and row["terminal"] in PHYSICAL_TERMINALS
                and other["terminal"] in PHYSICAL_TERMINALS
                and row["terminal"] != other["terminal"]
            ):
                add(index)
                add(neighbor)
                if len(candidates) >= maximum:
                    break
        if len(candidates) >= maximum:
            break

    # Guarantee both terminal classes when the image contains them.
    for terminal in sorted(PHYSICAL_TERMINALS):
        members = [row for row in rows if row["terminal"] == terminal]
        if members:
            for position in (0, len(members) // 2, len(members) - 1):
                add(members[position]["index"])
                if len(candidates) >= maximum:
                    break

    if len(candidates) < 2:
        raise BenchmarkBlocked("terminal map has fewer than two physical rays")
    return [by_index[index] for index in candidates[:maximum]]


def cross(left: Sequence[float], right: Sequence[float]) -> tuple[float, ...]:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def dot(left: Sequence[float], right: Sequence[float]) -> float:
    return sum(float(a) * float(b) for a, b in zip(left, right))


def normalize(vector: Sequence[float]) -> tuple[float, ...]:
    length = math.sqrt(dot(vector, vector))
    if not (length > 0.0 and math.isfinite(length)):
        raise BenchmarkBlocked(f"cannot normalize vector {vector!r}")
    return tuple(float(value) / length for value in vector)


def add_scaled(
    base: Sequence[float], terms: Sequence[tuple[float, Sequence[float]]]
) -> tuple[float, ...]:
    return tuple(
        float(base[index])
        + sum(scale * float(vector[index]) for scale, vector in terms)
        for index in range(len(base))
    )


def camera_basis(metadata: dict[str, Any], width: int) -> dict[str, Any]:
    rg = require_number(metadata, "observerRgMeters")
    cam = (
        2.0 * rg * require_number(metadata, "camX"),
        2.0 * rg * require_number(metadata, "camY"),
        2.0 * rg * require_number(metadata, "camZ"),
    )
    z = normalize(cam)
    vup = (0.0, 1.0, 0.0) if abs(z[2]) > 0.999 else (0.0, 0.0, 1.0)
    plane_x0 = normalize(cross(vup, z))
    plane_y0 = normalize(cross(z, plane_x0))
    roll = math.radians(require_number(metadata, "roll"))
    plane_x = add_scaled(
        (0.0, 0.0, 0.0),
        ((math.cos(roll), plane_x0), (math.sin(roll), plane_y0)),
    )
    plane_y = normalize(cross(z, plane_x))
    fov = require_number(metadata, "fov")
    d = float(width) / (2.0 * math.tan(math.radians(fov) * 0.5))
    return {
        "z": z,
        "planeX": plane_x,
        "planeY": plane_y,
        "d": d,
    }


def camera_ray(
    row: dict[str, Any], width: int, height: int, basis: dict[str, Any]
) -> dict[str, Any]:
    pixel_x = (float(row["x"]) + 0.5) - float(width) * 0.5
    pixel_y = (float(row["y"]) + 0.5) - float(height) * 0.5
    expected_dir = normalize(
        add_scaled(
            (0.0, 0.0, 0.0),
            (
                (pixel_x, basis["planeX"]),
                (pixel_y, basis["planeY"]),
                (-basis["d"], basis["z"]),
            ),
        )
    )
    n_local = normalize(
        (
            dot(expected_dir, basis["planeX"]),
            dot(expected_dir, basis["planeY"]),
            dot(expected_dir, basis["z"]),
        )
    )
    return {
        "pixelPlane": (pixel_x, pixel_y),
        "expectedDir": expected_dir,
        "nLocal": n_local,
    }


def atanh_stable(x: float) -> float:
    if not (abs(x) < 1.0):
        raise BenchmarkBlocked(f"atanh input outside unit interval: {x}")
    if abs(x) < 0.125:
        x2 = x * x
        return x * (
            1.0
            + x2
            * (
                1.0 / 3.0
                + x2
                * (1.0 / 5.0 + x2 * (1.0 / 7.0 + x2 * (1.0 / 9.0)))
            )
        )
    return math.atanh(x)


def outgoing_shift(r: float, physical_spin: float) -> dict[str, float]:
    root = math.sqrt((1.0 - physical_spin) * (1.0 + physical_spin))
    r_plus = 1.0 + root
    r_minus = 1.0 - root
    d_plus = r - r_plus
    d_minus = r - r_minus
    if not (d_plus > 0.0 and d_minus > 0.0):
        raise BenchmarkBlocked("observer is not exterior to both KS horizons")
    delta = d_plus * d_minus
    atanh_x = atanh_stable(root / (r - 1.0))
    log_product = math.log(d_plus) + math.log(d_minus)
    log_ratio = -2.0 * atanh_x
    return {
        "time": log_product + log_ratio / root,
        "phi": physical_spin * log_ratio / (2.0 * root),
        "timeDerivative": 2.0 * r / delta,
        "phiDerivative": physical_spin / delta,
        "rPlus": r_plus,
    }


def spatial_chart(
    r: float, theta: float, phi: float, integration_spin: float
) -> dict[str, Any]:
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sin_phi = math.sin(phi)
    cos_phi = math.cos(phi)
    x = sin_theta * (r * cos_phi - integration_spin * sin_phi)
    y = sin_theta * (r * sin_phi + integration_spin * cos_phi)
    z = r * cos_theta
    return {
        "xyz": (x, y, z),
        "dR": (
            sin_theta * cos_phi,
            sin_theta * sin_phi,
            cos_theta,
        ),
        "dTheta": (
            cos_theta * (r * cos_phi - integration_spin * sin_phi),
            cos_theta * (r * sin_phi + integration_spin * cos_phi),
            -r * sin_theta,
        ),
        "dPhi": (-y, x, 0.0),
    }


def transform_bl_vector(
    vector: Sequence[float],
    shift: dict[str, float],
    chart: dict[str, Any],
) -> tuple[float, ...]:
    time_component = -vector[0] + shift["timeDerivative"] * vector[1]
    phi_component = vector[3] - shift["phiDerivative"] * vector[1]
    spatial = add_scaled(
        (0.0, 0.0, 0.0),
        (
            (vector[1], chart["dR"]),
            (vector[2], chart["dTheta"]),
            (phi_component, chart["dPhi"]),
        ),
    )
    return (time_component, *spatial)


def ks_geometry(
    xyz: Sequence[float], integration_spin: float
) -> dict[str, Any]:
    x, y, z = (float(value) for value in xyz)
    a2 = integration_spin * integration_spin
    b = x * x + y * y + z * z - a2
    discriminant = math.sqrt(max(b * b + 4.0 * a2 * z * z, 0.0))
    r2 = 0.5 * (b + discriminant)
    if not (r2 > 0.0):
        raise BenchmarkBlocked("invalid reconstructed Cartesian-KS radius")
    r = math.sqrt(r2)
    s = r2 + a2
    denominator = r2 * r2 + a2 * z * z
    f = 2.0 * r * r2 / denominator
    n = (
        (r * x + integration_spin * y) / s,
        (r * y - integration_spin * x) / s,
        z / r,
    )
    return {"r": r, "f": f, "n": n}


def lower(metric_geometry: dict[str, Any], vector: Sequence[float]) -> tuple[float, ...]:
    f = metric_geometry["f"]
    n = metric_geometry["n"]
    l_dot_v = vector[0] + dot(n, vector[1:])
    return (
        -vector[0] + f * l_dot_v,
        vector[1] + f * n[0] * l_dot_v,
        vector[2] + f * n[1] * l_dot_v,
        vector[3] + f * n[2] * l_dot_v,
    )


def raise_covector(
    metric_geometry: dict[str, Any], covector: Sequence[float]
) -> tuple[float, ...]:
    f = metric_geometry["f"]
    n = metric_geometry["n"]
    l_dot_p = -covector[0] + dot(n, covector[1:])
    return (
        -covector[0] + f * l_dot_p,
        covector[1] - f * n[0] * l_dot_p,
        covector[2] - f * n[1] * l_dot_p,
        covector[3] - f * n[2] * l_dot_p,
    )


def two_h(state: Sequence[float], spin: float) -> float:
    geometry = ks_geometry(state[1:4], spin)
    spatial = state[5:8]
    l_dot_p = -state[4] + dot(geometry["n"], spatial)
    return (
        -state[4] * state[4]
        + dot(spatial, spatial)
        - geometry["f"] * l_dot_p * l_dot_p
    )


def p_phi(state: Sequence[float]) -> float:
    return state[1] * state[6] - state[2] * state[5]


def reconstruct_state(
    row: dict[str, Any],
    metadata_contract: dict[str, Any],
    metadata: dict[str, Any],
    basis: dict[str, Any],
) -> dict[str, Any]:
    physical_spin = metadata_contract["spin"]
    integration_spin = -physical_spin
    event = metadata_contract["eventBL"]
    shift = outgoing_shift(event[1], physical_spin)
    phi_out = event[3] - shift["phi"]
    chart = spatial_chart(event[1], event[2], phi_out, integration_spin)
    observer = {
        "u": transform_bl_vector(metadata_contract["uBL"], shift, chart),
        "right": transform_bl_vector(
            metadata_contract["rightBL"], shift, chart
        ),
        "up": transform_bl_vector(metadata_contract["upBL"], shift, chart),
        "back": transform_bl_vector(metadata_contract["backBL"], shift, chart),
    }
    event_prime = (-event[0] + shift["time"], *chart["xyz"])
    ray = camera_ray(
        row, metadata_contract["width"], metadata_contract["height"], basis
    )
    n_local = ray["nLocal"]
    q = add_scaled(
        tuple(-value for value in observer["u"]),
        (
            (n_local[0], observer["right"]),
            (n_local[1], observer["up"]),
            (n_local[2], observer["back"]),
        ),
    )
    geometry = ks_geometry(event_prime[1:], integration_spin)
    reconstructed_p = lower(geometry, q)
    readback_x = tuple(float(value) for value in row["vDisk"])
    readback_p = tuple(float(value) for value in row["direct"])
    state = (*readback_x, *readback_p)
    reconstructed_state = (*event_prime, *reconstructed_p)
    state_scale = max(
        max(abs(value) for value in state),
        max(abs(value) for value in reconstructed_state),
        1.0,
    )
    state_reconstruction_residual = max(
        abs(observed - expected)
        for observed, expected in zip(state, reconstructed_state)
    ) / state_scale
    pt_residual = abs(reconstructed_p[0] - readback_p[0]) / max(
        abs(readback_p[0]), 1.0e-30
    )
    readback_geometry = ks_geometry(readback_x[1:], integration_spin)
    readback_q = raise_covector(readback_geometry, readback_p)
    q_scale = max(
        max(abs(value) for value in readback_q),
        max(abs(value) for value in q),
        1.0,
    )
    direction_residual = max(
        abs(observed - expected)
        for observed, expected in zip(readback_q, q)
    ) / q_scale
    momentum_scale = sum(value * value for value in readback_p)
    initial_two_h = two_h(state, integration_spin)
    return {
        "state": state,
        "integrationSpin": integration_spin,
        "physicalSpin": physical_spin,
        "rPlus": shift["rPlus"],
        "ray": ray,
        "reconstructedP": reconstructed_p,
        "readbackX": readback_x,
        "readbackP": readback_p,
        "readbackQ": readback_q,
        "directionLInf": direction_residual,
        "stateReconstructionScaledAbs": state_reconstruction_residual,
        "ptReadback": readback_p[0],
        "ptReadbackScaledAbs": pt_residual,
        "initialTwoH": initial_two_h,
        "initialTwoHNormalized": abs(initial_two_h) / momentum_scale,
        "initialPphi": p_phi(state),
        "missingReadbackComponents": [],
        "exactCanonicalStateReadbackPresent": True,
    }


def escape_radius(metadata: dict[str, Any], observer_r: float) -> float:
    # P.rs=2M and P.re=2*rcp*M in this renderer.
    source_outer = max(2.0 * require_number(metadata, "rcp"), 2.0)
    # Multiplier capped at re + max(2 rs, re/2), as in the Metal tracer.
    configured = min(
        max(require_number(metadata, "kerrEscapeMult"), 1.0) * source_outer,
        source_outer + max(4.0, 0.5 * source_outer),
    )
    observer_margin = max(4.0, 0.125 * observer_r)
    return max(configured, observer_r + observer_margin)


def custom_harness_source(base: ModuleType) -> str:
    anchor = '''    } else {
      throw std::runtime_error("unknown command");
'''
    source = str(base.HARNESS_SOURCE)
    if source.count(anchor) != 1:
        raise BenchmarkBlocked("base harness command anchor changed")
    result = source.replace(anchor, PRIMARY_COMMAND_SOURCE + anchor)
    forbidden = (
        "r2 * r2 + a2 * z * z",
        "(r * x + bh_a * y)",
        "renormal",
        "carter",
    )
    if any(token.lower() in PRIMARY_COMMAND_SOURCE.lower() for token in forbidden):
        raise BenchmarkBlocked("PRIMARY harness acquired a forbidden physics formula")
    return result


def compile_custom_harness(
    base: ModuleType,
    source: Path,
    out_dir: Path,
    image: str,
) -> tuple[Path, list[str], dict[str, Any], str]:
    harness_source_text = custom_harness_source(base)
    source_path = out_dir / "blacklight_ks_primary_harness.cpp"
    source_path.write_text(harness_source_text, encoding="utf-8")
    response = out_dir / "blacklight_sources.rsp"
    if not response.is_file():
        raise BenchmarkBlocked("base build did not create source response file")
    harness = out_dir / "blacklight_ks_primary_harness"
    command = [
        "docker",
        "run",
        "--rm",
        *base.docker_mount(source, "/src", read_only=True),
        *base.docker_mount(out_dir, "/evidence"),
        image,
        "g++",
        "-std=c++17",
        "-fopenmp",
        "-O3",
        "-fno-math-errno",
        "-fno-signed-zeros",
        "-fno-trapping-math",
        "-I/src",
        f"/evidence/{source_path.name}",
        "@/evidence/blacklight_sources.rsp",
        "-o",
        f"/evidence/{harness.name}",
    ]
    base.run(command, log_path=out_dir / "primary_harness_build.log")
    if not harness.is_file():
        raise BenchmarkBlocked("custom Blacklight harness was not produced")
    symbols = base.symbol_attestation(source, out_dir, image, harness)
    return harness, command, symbols, harness_source_text


def format_float(value: float) -> str:
    if not math.isfinite(value):
        raise BenchmarkBlocked(f"refusing to serialize non-finite value {value}")
    return format(float(value), ".17g")


def prepare_input(
    selected: list[dict[str, Any]],
    reconstructions: dict[int, dict[str, Any]],
    r_escape: float,
    path: Path,
    step: float,
    max_steps: int,
    checkpoint_stride: int,
) -> dict[str, dict[str, Any]]:
    if not (step > 0.0 and math.isfinite(step)):
        raise BenchmarkBlocked("--fixed-step must be finite and positive")
    if max_steps <= 0 or checkpoint_stride <= 0:
        raise BenchmarkBlocked("--max-steps and --checkpoint-stride must be positive")
    specifications: dict[str, dict[str, Any]] = {}
    lines: list[str] = []
    for row in selected:
        reconstruction = reconstructions[row["index"]]
        for label, local_step in (("coarse", step), ("fine", 0.5 * step)):
            identifier = f"pixel-{row['x']}-{row['y']}-{label}"
            specifications[identifier] = {
                "pixelIndex": row["index"],
                "variant": label,
                "step": local_step,
                "productionTerminal": row["terminal"],
            }
            fields = [
                "PRIMARY",
                identifier,
                format_float(reconstruction["integrationSpin"]),
                format_float(reconstruction["rPlus"]),
                format_float(r_escape),
                format_float(local_step),
                str(max_steps * (2 if label == "fine" else 1)),
                str(checkpoint_stride),
            ]
            fields.extend(format_float(value) for value in reconstruction["state"])
            lines.append("\t".join(fields))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return specifications


def execute_harness(
    base: ModuleType,
    source: Path,
    out_dir: Path,
    image: str,
    harness: Path,
    input_path: Path,
) -> tuple[Path, list[str]]:
    output = out_dir / "blacklight_ks_primary_output.tsv"
    command = [
        "docker",
        "run",
        "--rm",
        *base.docker_mount(source, "/src", read_only=True),
        *base.docker_mount(out_dir, "/evidence"),
        image,
        f"/evidence/{harness.name}",
        "/src/input/example_formula.input",
        f"/evidence/{input_path.name}",
        f"/evidence/{output.name}",
    ]
    base.run(command, log_path=out_dir / "primary_harness_run.log")
    if not output.is_file() or output.stat().st_size == 0:
        raise BenchmarkBlocked("custom Blacklight harness emitted no output")
    return output, command


def finite_tokens(
    fields: Sequence[str], *, line: int, identifier: str
) -> list[float]:
    values: list[float] = []
    for index, field in enumerate(fields):
        try:
            value = float(field)
        except ValueError as error:
            raise BenchmarkBlocked(
                f"invalid numeric field {index} for {identifier} on line {line}"
            ) from error
        if not math.isfinite(value):
            raise BenchmarkBlocked(
                f"non-finite field {index} for {identifier} on line {line}"
            )
        values.append(value)
    return values


def parse_output(
    path: Path, specifications: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    checkpoints: dict[str, list[dict[str, Any]]] = {}
    terminals: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        fields = line.split("\t")
        if len(fields) < 3:
            raise BenchmarkBlocked(f"truncated harness output line {line_number}")
        kind, identifier = fields[0], fields[1]
        if identifier not in specifications:
            # The custom input contains PRIMARY only, so any other identifier
            # is an unexpected harness/data-flow result.
            raise BenchmarkBlocked(f"unexpected output identifier {identifier!r}")
        if kind == "PCHECK":
            values = finite_tokens(fields[2:], line=line_number, identifier=identifier)
            if len(values) != 14 or not values[0].is_integer():
                raise BenchmarkBlocked(f"malformed PCHECK {identifier}")
            checkpoints.setdefault(identifier, []).append(
                {
                    "index": int(values[0]),
                    "lambda": values[1],
                    "radius": values[2],
                    "twoH": values[3],
                    "pT": values[4],
                    "pPhi": values[5],
                    "state": tuple(values[6:14]),
                }
            )
        elif kind == "PTERM":
            values = finite_tokens(fields[2:], line=line_number, identifier=identifier)
            if (
                len(values) != 21
                or not values[0].is_integer()
                or not values[1].is_integer()
                or not values[2].is_integer()
                or not values[12].is_integer()
            ):
                raise BenchmarkBlocked(f"malformed PTERM {identifier}")
            if identifier in terminals:
                raise BenchmarkBlocked(f"duplicate PTERM {identifier}")
            terminals[identifier] = {
                "found": int(values[0]) == 1,
                "terminal": int(values[1]),
                "terminalStep": int(values[2]),
                "lambda": values[3],
                "radius": values[4],
                "radiusResidual": values[5],
                "twoH": values[6],
                "pT": values[7],
                "pPhi": values[8],
                "maxTwoHDriftNormalized": values[9],
                "maxPtDriftScaled": values[10],
                "maxPphiDriftScaled": values[11],
                "checkpointCount": int(values[12]),
                "state": tuple(values[13:21]),
            }
        else:
            raise BenchmarkBlocked(f"unexpected harness output kind {kind!r}")
    missing = sorted(set(specifications) - set(terminals))
    if missing:
        raise BenchmarkBlocked(f"missing PTERM rows: {missing}")
    for identifier, terminal in terminals.items():
        observed = checkpoints.get(identifier, [])
        if len(observed) != terminal["checkpointCount"] or len(observed) < 2:
            raise BenchmarkBlocked(
                f"checkpoint ledger mismatch for {identifier}: "
                f"{len(observed)} != {terminal['checkpointCount']}"
            )
    return {"checkpoints": checkpoints, "terminals": terminals}


def compare(
    selected: list[dict[str, Any]],
    reconstructions: dict[int, dict[str, Any]],
    specifications: dict[str, dict[str, Any]],
    parsed: dict[str, Any],
    r_escape: float,
    production_hamiltonian_cap: float,
    production_killing_cap: float,
    production_killing_tensor_cap: float,
) -> tuple[list[dict[str, Any]], dict[str, bool], dict[str, float]]:
    rows_by_index = {row["index"]: row for row in selected}
    comparison_rows: list[dict[str, Any]] = []
    maxima = {
        "cameraDirectionLInf": 0.0,
        "initialStateReconstructionScaledAbs": 0.0,
        "initialPtReadbackScaledAbs": 0.0,
        "initialTwoHNormalized": 0.0,
        "productionHorizonRadiusAbsM": 0.0,
        "productionEscapeRadiusRelative": 0.0,
        "productionMaxHamiltonianTelemetry": 0.0,
        "productionMaxKillingDriftTelemetry": 0.0,
        "productionMaxKillingTensorDriftTelemetry": 0.0,
        "productionMaxEmbeddedError": 0.0,
        "externalEventRadiusAbsM": 0.0,
        "externalMaxTwoHDriftNormalized": 0.0,
        "externalMaxPtDriftScaled": 0.0,
        "externalMaxPphiDriftScaled": 0.0,
        "stepHalvingEventLambdaAbs": 0.0,
    }
    classification_match = True
    checkpoint_finite = True
    step_halving_classification = True

    by_pixel: dict[int, dict[str, dict[str, Any]]] = {}
    for identifier, specification in specifications.items():
        terminal = parsed["terminals"][identifier]
        by_pixel.setdefault(specification["pixelIndex"], {})[
            specification["variant"]
        ] = terminal
        classification_match &= (
            terminal["found"]
            and terminal["terminal"] == specification["productionTerminal"]
        )
        maxima["externalEventRadiusAbsM"] = max(
            maxima["externalEventRadiusAbsM"], terminal["radiusResidual"]
        )
        maxima["externalMaxTwoHDriftNormalized"] = max(
            maxima["externalMaxTwoHDriftNormalized"],
            terminal["maxTwoHDriftNormalized"],
        )
        maxima["externalMaxPtDriftScaled"] = max(
            maxima["externalMaxPtDriftScaled"],
            terminal["maxPtDriftScaled"],
        )
        maxima["externalMaxPphiDriftScaled"] = max(
            maxima["externalMaxPphiDriftScaled"],
            terminal["maxPphiDriftScaled"],
        )
        for checkpoint in parsed["checkpoints"][identifier]:
            checkpoint_finite &= all(
                math.isfinite(float(value))
                for value in (
                    checkpoint["lambda"],
                    checkpoint["radius"],
                    checkpoint["twoH"],
                    checkpoint["pT"],
                    checkpoint["pPhi"],
                    *checkpoint["state"],
                )
            )

    for index, variants in sorted(by_pixel.items()):
        if set(variants) != {"coarse", "fine"}:
            raise BenchmarkBlocked(f"pixel {index} lacks step-halving pair")
        coarse = variants["coarse"]
        fine = variants["fine"]
        step_halving_classification &= (
            coarse["found"]
            and fine["found"]
            and coarse["terminal"] == fine["terminal"]
        )
        lambda_difference = abs(coarse["lambda"] - fine["lambda"])
        maxima["stepHalvingEventLambdaAbs"] = max(
            maxima["stepHalvingEventLambdaAbs"], lambda_difference
        )

        production = rows_by_index[index]
        reconstruction = reconstructions[index]
        maxima["cameraDirectionLInf"] = max(
            maxima["cameraDirectionLInf"],
            reconstruction["directionLInf"],
        )
        maxima["initialStateReconstructionScaledAbs"] = max(
            maxima["initialStateReconstructionScaledAbs"],
            reconstruction["stateReconstructionScaledAbs"],
        )
        maxima["initialPtReadbackScaledAbs"] = max(
            maxima["initialPtReadbackScaledAbs"],
            reconstruction["ptReadbackScaledAbs"],
        )
        maxima["initialTwoHNormalized"] = max(
            maxima["initialTwoHNormalized"],
            reconstruction["initialTwoHNormalized"],
        )
        horizon_residual = (
            abs(production["ct"] - reconstruction["rPlus"])
            if production["terminal"] == 2
            else 0.0
        )
        escape_residual = (
            abs(production["ct"] / r_escape - 1.0)
            if production["terminal"] == 3
            else 0.0
        )
        maxima["productionHorizonRadiusAbsM"] = max(
            maxima["productionHorizonRadiusAbsM"], horizon_residual
        )
        maxima["productionEscapeRadiusRelative"] = max(
            maxima["productionEscapeRadiusRelative"], escape_residual
        )
        maxima["productionMaxHamiltonianTelemetry"] = max(
            maxima["productionMaxHamiltonianTelemetry"], production["T"]
        )
        maxima["productionMaxKillingDriftTelemetry"] = max(
            maxima["productionMaxKillingDriftTelemetry"], production["noise"]
        )
        maxima["productionMaxKillingTensorDriftTelemetry"] = max(
            maxima["productionMaxKillingTensorDriftTelemetry"],
            production["emitR"],
        )
        maxima["productionMaxEmbeddedError"] = max(
            maxima["productionMaxEmbeddedError"], production["emitPhi"]
        )
        comparison_rows.append(
            {
                "pixel": {
                    "index": index,
                    "x": production["x"],
                    "y": production["y"],
                },
                "production": {
                    "terminal": TERMINAL_NAMES[production["terminal"]],
                    "terminalCode": production["terminal"],
                    "finalRadiusM": production["ct"],
                    "maxHamiltonianTelemetry": production["T"],
                    "maxKillingDriftTelemetry": production["noise"],
                    "maxKillingTensorDriftTelemetry":
                        production["emitR"],
                    "maxEmbeddedError": production["emitPhi"],
                    "affineSpanM": production["emitZ"],
                    "horizonRadiusResidualM": horizon_residual,
                    "escapeRadiusRelativeResidual": escape_residual,
                },
                "initialCondition": {
                    "level": "exact-production-binary32-X-and-P-readback",
                    "exactCanonicalStateReadbackPresent": True,
                    "missingReadbackComponents": reconstruction[
                        "missingReadbackComponents"
                    ],
                    "stateUsedByBlacklight": reconstruction["state"],
                    "cameraDirectionLInf":
                        reconstruction["directionLInf"],
                    "initialStateReconstructionScaledAbs":
                        reconstruction["stateReconstructionScaledAbs"],
                    "initialPtReadbackScaledAbs": reconstruction[
                        "ptReadbackScaledAbs"
                    ],
                    "initialTwoHNormalized": reconstruction[
                        "initialTwoHNormalized"
                    ],
                    "initialPphi": reconstruction["initialPphi"],
                },
                "blacklight": {
                    "coarse": coarse,
                    "fine": fine,
                    "stepHalvingEventLambdaAbs": lambda_difference,
                },
            }
        )

    checks = {
        "cameraDirectionReconstructionWithinBound": maxima[
            "cameraDirectionLInf"
        ]
        <= THRESHOLDS["cameraDirectionLInf"],
        "initialStateReconstructionWithinBound": maxima[
            "initialStateReconstructionScaledAbs"
        ]
        <= THRESHOLDS["initialStateReconstructionScaledAbs"],
        "initialPtReconstructionAgreesWithProductionReadback": maxima[
            "initialPtReadbackScaledAbs"
        ]
        <= THRESHOLDS["initialPtReadbackScaledAbs"],
        "reconstructedInitialStateIsApproximatelyNull": maxima[
            "initialTwoHNormalized"
        ]
        <= THRESHOLDS["initialTwoHNormalized"],
        "productionHorizonEventRadiusWithinBound": maxima[
            "productionHorizonRadiusAbsM"
        ]
        <= THRESHOLDS["productionHorizonRadiusAbsM"],
        "productionEscapeEventRadiusWithinBound": maxima[
            "productionEscapeRadiusRelative"
        ]
        <= THRESHOLDS["productionEscapeRadiusRelative"],
        "productionHamiltonianTelemetryWithinDeclaredCap": maxima[
            "productionMaxHamiltonianTelemetry"
        ]
        <= production_hamiltonian_cap
        + THRESHOLDS["productionInvariantCapSlack"],
        "productionKillingTelemetryWithinDeclaredCap": maxima[
            "productionMaxKillingDriftTelemetry"
        ]
        <= production_killing_cap + THRESHOLDS["productionInvariantCapSlack"],
        "productionKillingTensorTelemetryWithinDeclaredCap": maxima[
            "productionMaxKillingTensorDriftTelemetry"
        ]
        <= production_killing_tensor_cap
        + THRESHOLDS["productionInvariantCapSlack"],
        "productionEmbeddedErrorAccepted": maxima[
            "productionMaxEmbeddedError"
        ]
        <= THRESHOLDS["productionEmbeddedErrorLimit"],
        "blacklightTerminalClassMatchesProduction": classification_match,
        "blacklightStepHalvingTerminalClassStable": step_halving_classification,
        "blacklightEventRadiusWithinBound": maxima["externalEventRadiusAbsM"]
        <= THRESHOLDS["externalEventRadiusAbsM"],
        "blacklightHamiltonianDriftWithinBound": maxima[
            "externalMaxTwoHDriftNormalized"
        ]
        <= THRESHOLDS["externalMaxTwoHDriftNormalized"],
        "blacklightPtInvariantWithinBound": maxima["externalMaxPtDriftScaled"]
        <= THRESHOLDS["externalMaxPtDriftScaled"],
        "blacklightPphiInvariantWithinBound": maxima[
            "externalMaxPphiDriftScaled"
        ]
        <= THRESHOLDS["externalMaxPphiDriftScaled"],
        "blacklightEventLambdaStepHalvingWithinBound": maxima[
            "stepHalvingEventLambdaAbs"
        ]
        <= THRESHOLDS["stepHalvingEventLambdaAbs"],
        "blacklightCheckpointLedgerFinite": checkpoint_finite,
    }
    return comparison_rows, checks, maxima


def failure_report(out_dir: Path, error: Exception) -> Path:
    path = out_dir / "kerr_ks_primary_blacklight_report.json"
    write_json(
        path,
        {
            "schema": "bh-kerr-ks-primary-blacklight-v2",
            "status": "BLOCKED",
            "passed": False,
            "scientificPromotion": "FAIL-PROMOTION",
            "exactSameCanonicalStateComparison": False,
            "blocker": f"{type(error).__name__}: {error}",
            "validator": {
                "path": str(SCRIPT),
                "sha256": sha256(SCRIPT),
            },
        },
    )
    return path


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "kerr_ks_primary_blacklight_report.json"
    metadata_path = (
        args.metadata.expanduser().resolve()
        if args.metadata is not None
        else Path(str(args.collisions.expanduser().resolve()) + ".json")
    )
    try:
        base = load_base()
        image_name = args.image or base.BLACKLIGHT_IMAGE
        metadata = load_json(metadata_path)
        product = verify_product(args.binary, metadata)
        metadata_contract = verify_candidate_metadata(metadata)
        collisions_path = args.collisions.expanduser().resolve()
        collisions = read_collisions(
            collisions_path,
            metadata_contract["width"],
            metadata_contract["height"],
        )
        observed_counts = terminal_counts(collisions)
        if observed_counts != metadata.get("rayTerminalCounts"):
            raise BenchmarkBlocked(
                "collision terminal counts differ from render metadata"
            )
        if any(
            row["hit"] != 0 or row["terminal"] not in PHYSICAL_TERMINALS
            for row in collisions
        ):
            raise BenchmarkBlocked(
                "candidate terminal map is not a complete source-free physical ledger"
            )
        selected = select_pixels(
            collisions,
            metadata_contract["width"],
            metadata_contract["height"],
            args.max_rays,
        )
        basis = camera_basis(metadata, metadata_contract["width"])
        reconstructions = {
            row["index"]: reconstruct_state(
                row, metadata_contract, metadata, basis
            )
            for row in selected
        }
        r_escape = escape_radius(metadata, metadata_contract["eventBL"][1])

        image = base.inspect_image(image_name)
        inventory_path = out_dir / "container_packages.txt"
        inventory = base.package_inventory(image_name, inventory_path)
        source = base.safe_extract(args.archive, out_dir / "source")
        source_hashes_before = base.verify_sources(source)
        pristine_binary, _, base_build_commands = base.build_blacklight(
            source, out_dir, image_name
        )
        source_hashes_after = base.verify_sources(source)
        if source_hashes_before != source_hashes_after:
            raise BenchmarkBlocked("pinned Blacklight source changed during build")
        harness, harness_build_command, symbols, harness_text = (
            compile_custom_harness(base, source, out_dir, image_name)
        )
        input_path = out_dir / "blacklight_ks_primary_inputs.tsv"
        specifications = prepare_input(
            selected,
            reconstructions,
            r_escape,
            input_path,
            args.fixed_step,
            args.max_steps,
            args.checkpoint_stride,
        )
        output_path, run_command = execute_harness(
            base, source, out_dir, image_name, harness, input_path
        )
        parsed = parse_output(output_path, specifications)
        comparison, comparison_checks, maxima = compare(
            selected,
            reconstructions,
            specifications,
            parsed,
            r_escape,
            require_number(metadata, "ksPrimaryCandidateHamiltonianCap"),
            require_number(metadata, "ksPrimaryCandidateKillingCap"),
            require_number(metadata, "ksPrimaryCandidateKillingTensorCap"),
        )

        provenance_checks = {
            "blacklightArchiveHashPinned": sha256(args.archive)
            == base.BLACKLIGHT_ARCHIVE_SHA256,
            "blacklightSourcesPinned": source_hashes_after
            == base.PINNED_SOURCE_HASHES,
            "blacklightExecutablePinned": sha256(pristine_binary)
            == base.BLACKLIGHT_EXECUTABLE_SHA256,
            "blacklightImagePinned": image.get("id")
            == getattr(base, "BLACKLIGHT_IMAGE_ID"),
            "blacklightPackagesPinned": inventory == base.EXPECTED_PACKAGES,
            "actualBlacklightSymbolsLinked": not symbols["missingSymbols"],
            "actualBlacklightCallSitesAttested": not symbols["missingCallSites"],
            "primaryHarnessContainsNoMetricOrRhsTranscription": all(
                token.lower() not in PRIMARY_COMMAND_SOURCE.lower()
                for token in (
                    "r2 * r2 + a2 * z * z",
                    "(r * x + bh_a * y)",
                    "ContravariantGeodesicMetricDerivative(double",
                )
            ),
            "nullShellProjectionAbsent": "renormal"
            not in PRIMARY_COMMAND_SOURCE.lower(),
            "carterReconstructionAbsent": "carter"
            not in PRIMARY_COMMAND_SOURCE.lower(),
        }
        scoped_checks = {
            **metadata_contract["checks"],
            **provenance_checks,
            **comparison_checks,
        }
        scoped_passed = all(scoped_checks.values())

        # These gates are intentionally separate from scoped_passed.  Exact
        # launch-state readback is now present, while controller and event
        # completeness remain unpromoted.
        promotion_checks = {
            "completeInitialCanonicalStateReadbackPresent": True,
            "exactSameCanonicalStateCompared": True,
            "productionAdaptiveControllerReplicatedExternally": False,
            "productionHermiteEventCertificateImplemented": True,
            "productionHermiteEventCertificateReachabilityProven": False,
            "productionContinuumGeodesicEventEnclosureProven": False,
        }
        report = {
            "schema": "bh-kerr-ks-primary-blacklight-v2",
            "status": "PASS-SCOPED" if scoped_passed else "FAIL-SCOPED",
            "passed": scoped_passed,
            "scientificPromotion": "FAIL-PROMOTION",
            "exactSameCanonicalStateComparison": True,
            "comparisonLevel": "exact-production-binary32-canonical-state-v2",
            "scope": {
                "validated": (
                    "Selected renderer-reachable source-free camera rays, "
                    "initialized from exact production binary32 X/P readback, "
                    "are integrated through actual pinned "
                    "Blacklight Cartesian-KS metric/RHS code. Terminal class, "
                    "radial event location, fixed-step convergence, checkpoints, "
                    "Hamiltonian drift, and Killing-vector drift are compared."
                ),
                "notValidated": (
                    "Metal adaptive-step equality, interval-certified event "
                    "completeness, "
                    "disk/source events, radiative transfer, images, or full "
                    "scientific promotion."
                ),
                "initialConditionBoundary": {
                    "productionReadbackPresent": [
                        "initial X^mu in v_disk",
                        "initial P_mu in direct_world",
                    ],
                    "productionReadbackMissing": [],
                    "effect": (
                        "Blacklight consumes the exact float components emitted "
                        "by the production kernel; metadata reconstruction is "
                        "an independent launch audit only."
                    ),
                },
                "blacklightOwnedOperations": [
                    "Cartesian KS radial coordinate",
                    "covariant/contravariant metric used by Hamiltonian evaluation",
                    "canonical Hamiltonian RHS at every DP5 node",
                ],
                "harnessOwnedOperations": [
                    "fixed-step Dormand-Prince 5 orchestration",
                    "checkpoint serialization",
                    "first sampled radial crossing selection",
                    "radial event bisection within the crossing step",
                ],
                "validatorOwnedOperations": [
                    "camera-basis reconstruction from frozen metadata",
                    "BL tetrad to outgoing Cartesian-KS launch reconstruction",
                    "metric lowering of the reconstructed launch tangent",
                    "comparison of reconstruction with exact production X/P",
                    "deterministic production-pixel selection and comparisons",
                ],
                "outgoingRelabel": "Tprime=-U, integrationSpin=-physicalSpin",
                "fullUpstreamExecutableExecuted": False,
                "actualBlacklightSourceFunctionsExecuted": True,
                "nullShellProjectionUsed": False,
                "carterMomentumReconstructionUsed": False,
            },
            "thresholds": THRESHOLDS,
            "checks": scoped_checks,
            "promotionChecks": promotion_checks,
            "metrics": maxima,
            "selection": {
                "count": len(selected),
                "pixels": [
                    {
                        "index": row["index"],
                        "x": row["x"],
                        "y": row["y"],
                        "terminal": TERMINAL_NAMES[row["terminal"]],
                    }
                    for row in selected
                ],
                "policy": (
                    "center/corners, horizon-escape adjacency, then stratified "
                    "terminal representatives; deterministic cap"
                ),
            },
            "render": {
                "metadata": str(metadata_path),
                "metadataSHA256": sha256(metadata_path),
                "collisions": str(collisions_path),
                "collisionsSHA256": sha256(collisions_path),
                "terminalCounts": observed_counts,
                "escapeRadiusM": r_escape,
                "requestedSpin": metadata_contract["requestedSpin"],
                "packedIntegrationPhysicalSpin": metadata_contract["spin"],
                "product": product,
            },
            "comparison": comparison,
            "provenance": {
                "blacklight": {
                    "commit": base.BLACKLIGHT_COMMIT,
                    "archive": str(args.archive),
                    "archiveSHA256": sha256(args.archive),
                    "sourceHashes": source_hashes_after,
                    "executableSHA256": sha256(pristine_binary),
                    "image": image,
                    "packageInventory": inventory,
                    "packageInventorySHA256": sha256(inventory_path),
                },
                "baseBenchmark": {
                    "path": str(BASE_SCRIPT),
                    "sha256": sha256(BASE_SCRIPT),
                },
                "harness": {
                    "sourceSHA256": sha256_text(harness_text),
                    "primaryCommandSHA256": sha256_text(PRIMARY_COMMAND_SOURCE),
                    "executableSHA256": sha256(harness),
                    "symbolAttestation": symbols,
                    "containsBlacklightMetricOrRhsTranscription": False,
                },
                "commands": {
                    "baseBuild": base_build_commands,
                    "primaryHarnessBuild": harness_build_command,
                    "run": run_command,
                },
                "artifacts": {
                    "input": input_path.name,
                    "inputSHA256": sha256(input_path),
                    "output": output_path.name,
                    "outputSHA256": sha256(output_path),
                    "primaryHarnessBuildLogSHA256": sha256(
                        out_dir / "primary_harness_build.log"
                    ),
                    "primaryHarnessRunLogSHA256": sha256(
                        out_dir / "primary_harness_run.log"
                    ),
                },
                "validator": {
                    "path": str(SCRIPT),
                    "sha256": sha256(SCRIPT),
                },
            },
        }
        write_json(report_path, report)
    except Exception as error:
        report_path = failure_report(out_dir, error)
        report = load_json(report_path)

    report_hash = sha256(report_path)
    hash_path = out_dir / "kerr_ks_primary_blacklight_report.sha256"
    hash_path.write_text(
        f"{report_hash}  {report_path.name}\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "scientificPromotion": report["scientificPromotion"],
                "exactSameCanonicalStateComparison": report.get(
                    "exactSameCanonicalStateComparison", False
                ),
                "report": str(report_path),
                "sha256": report_hash,
                "failedChecks": [
                    key
                    for key, value in report.get("checks", {}).items()
                    if not value
                ],
                "promotionBlockers": [
                    key
                    for key, value in report.get("promotionChecks", {}).items()
                    if not value
                ],
                "blocker": report.get("blocker"),
                "metrics": report.get("metrics"),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
